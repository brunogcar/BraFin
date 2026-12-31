"""data_sources/b3/cotahist/query_engine.py -- Query COTAHIST data.

Read-only queries against cotahist.db:
  - query(ticker, date_from, date_to, year, limit) — OHLCV history
  - market_snapshot() — latest-session close + previous close per symbol
    (the WebUI landing page rankings: most traded / gainers / losers;
    quote enrichment for index constituents) [v1.19]
  - quotes_for(symbols) — same quote shape for a GIVEN symbol list, each
    at its OWN last session (portfolio valuation: illiquid papers silent
    for 10+ sessions still get their last traded price) [v1.21]
  - range_52w(symbols) — trailing-52-week high/low per symbol (the
    Painel's Tickers Observados "Máx/Mín 52 sem" columns) [v1.28.3]
  - series_52w(symbols) — trailing-52-week close series per symbol,
    resampled to ≤40 points (the Painel ticker cards' sparklines) [v1.28.3]
  - DB stats (years synced, row counts, date range)
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta

from data_sources.b3.cotahist.catalog import connect, db_path, BDI_SHARE_LIKE

# B3 share-like symbols (PETR4, BOVA11, AAPL34, B3SA3…) — the same shape
# the WebUI ticker validation uses. Filters option series (PETRF274 —
# 3 trailing digits) and malformed codes out of the market-wide snapshot.
# [v1.28.6] Stem digits are legal (B3SA3, A1MD34) — the old letters-only
# stem silently dropped B3SA3 from every quote surface (IBOV Top-10,
# ticker cards, carteira quotes). The shape alone can't tell an option
# from a digit-stem share, so _symbol_ok() adds the old contract back:
# a 3+ consecutive-digit run is an option strike (PETRF274) — rejected.
_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{3,5}\d{1,2}[A-Z]?$")
_OPT_STRIKE_RE = re.compile(r"\d{3}")


def _symbol_ok(t: str) -> bool:
    """Share-like shape: the stem-digit pattern MINUS option series."""
    return bool(_SYMBOL_RE.match(t)) and not _OPT_STRIKE_RE.search(t)


# [v1.28.2] The quotable universe in the WHERE clauses below — the share-like
# BDI set as an SQL IN list ("bdi_code = 2" was the old scope: equities only,
# which silently hid ETFs — BDI 14 — from the landing page's BOVA11/SMAL11/
# IVVB11 KPI row, and would have hidden the BDR rows too).
_BDI_IN = "(" + ",".join(str(c) for c in sorted(BDI_SHARE_LIKE)) + ")"
# [1.0.0.35] THE ONE LADDER (deepseek's honest-notes #1 on the
# 1.0.0.34 reviews — "import it, don't copy it"): the bdi-2-first
# rung order was a literal TUPLE repeated in price_series · price_at
# · series_range. Three copies could drift; the functions now share
# THIS one (a source pin asserts the literal appears exactly once).
_BDI_LADDER = ("AND bdi_code = 2", "")

# [v2.0.20] DIR/REC (direitos e recibos de subscrição) ride the SAME
# symbol as the share in COTAHIST but are NOT the instrument — a
# stub-priced right row (R$ 0,40–0,60 on a share that trades at R$ 38)
# owned the 52-week MIN (the Painel's "Mín 52 sem R$ 0,40" on PETR4)
# and dented the sparkline series. Every share-like universe query
# below excludes them; the spec_code spelling is B3's own ('DIR/REC').
_NOT_DIRREC = ("AND (spec_code IS NULL OR "
                "UPPER(TRIM(spec_code)) NOT LIKE 'DIR/REC%')")


# [v2.1.6] THE INSTRUMENT CLASSIFICATION — minimax 1 + openai 6. The B3
# BDI code is the AUTHORITATIVE instrument class (2 = Ação · 12 = FII
# · 14 = ETF · 34/35/36 = BDR), and cotahist carries it on every row.
# The "ends with 11" suffix heuristic conflated Units with FIIs and
# ETFs (HGBS11/BOVA11 are NOT units — their price × share count is a
# legitimate market cap; KLBN11 IS a unit — bdi 2 + spec UNT — whose
# FRE share count is issuer-wide ON+PN and overstates the cap ~3–5×).
# A TRUE unit = bdi 2 AND spec_code starting "UNT".
# [v2.2.0.10] THE RESOLVED DATA ROOT JOINS THE KEY (the root-isolation
# contract — see _data_root_key just below): the classification reads
# the resolved root's own cotahist DB at fill time, so a data-root
# switch mid-process must never serve the previous root's class under
# the new root's tickers. Key: (resolved data root, ticker).
_INSTRUMENT_CACHE: dict[tuple[str, str], dict] = {}


def _data_root_key() -> str:
    """[v2.2.0.10] The resolved data root as a cache-signature component
    — the same helper shape webui/services/mercado/tickers.py carries (the
    canonical v2.2.0.9 root-isolation pattern). This is a data_sources
    layer: the import stays LOCAL to the try/except (never a webui
    import — that would be a layering violation/circular risk), and a
    resolution failure degrades to "" (the pre-contract behavior —
    every root reading the same bucket — instead of an error).
    """
    try:
        from data_sources._base.catalog import resolve_data_root
        return str(resolve_data_root()[0])
    except Exception:
        return ""


def instrument_class(ticker: str) -> dict:
    """(cached) The BDI-based instrument classification for a ticker.

    Returns {"bdi": int|None, "kind": str|None, "is_unit": bool} —
    bdi/kind None when cotahist has no rows for the ticker (the caller
    decides its own fallback), kind in {"Ação", "FII", "ETF", "BDR"}.
    "is_unit" is True only for a true unit (bdi 2, spec UNT*).
    """
    tk = (ticker or "").strip().upper()
    if not tk:
        return {"bdi": None, "kind": None, "is_unit": False}
    # [v2.2.0.10] the resolved root rides the key (see the cache's
    # block comment) — a root switch is a MISS, never the previous
    # root's class.
    key = (_data_root_key(), tk)
    hit = _INSTRUMENT_CACHE.get(key)
    if hit is not None:
        return hit
    bdi: int | None = None
    is_unit = False
    kind_map = {2: "Ação", 12: "FII", 14: "ETF",
                34: "BDR", 35: "BDR", 36: "BDR"}
    try:
        conn = connect(read_only=True)
        try:
            # [1.0.0.59] the GROUP BY grew spec_code (the user's own
            # shared-db log: "column cotahist.spec_code must appear in
            # the GROUP BY clause" — SQLite tolerates a bare column in
            # an aggregate; PostgreSQL refuses).
            # [1.0.0.60] THE DOMINANT BDI FIRST, THEN THE DOMINANT SPEC
            # INSIDE IT (claude's P2 + openai's P2 + z.ai's P3-7, all
            # three on the 59 reviews): the 59 dominant-PAIR query
            # could let a smaller single-spec bdi (100 rows, one spec)
            # OUTVOTE a larger bdi split across two specs (90+80) and
            # flip the classification — openai RAN the shape on
            # SQLite. The bdi decision now rides the AGGREGATE bdi
            # count; the spec only sorts within the winner. Two
            # queries, deterministic tie-breakers, both portable
            # (no bare column, no SQLite-only aggregate).
            row = conn.execute(
                "SELECT bdi_code, COUNT(*) AS n FROM cotahist"
                " WHERE symbol = ? AND market_type IN (10, 20) "
                + _NOT_DIRREC +
                " GROUP BY bdi_code"
                " ORDER BY n DESC, bdi_code ASC LIMIT 1",
                (tk,)).fetchone()
            if row is not None and row[0] is not None:
                bdi = int(row[0])
                srow = conn.execute(
                    "SELECT spec_code, COUNT(*) AS n FROM cotahist"
                    " WHERE symbol = ? AND market_type IN (10, 20) "
                    + _NOT_DIRREC +
                    " AND bdi_code = ? GROUP BY spec_code"
                    " ORDER BY n DESC, spec_code ASC LIMIT 1",
                    (tk, bdi)).fetchone()
                spec = (str(srow[0] or "").strip().upper()
                        if srow is not None else "")
                is_unit = (bdi == 2 and spec.startswith("UNT"))
        finally:
            conn.close()
    except Exception:
        bdi = None
    out = {"bdi": bdi, "kind": kind_map.get(bdi), "is_unit": is_unit}
    _INSTRUMENT_CACHE[key] = out
    return out


def query(
    ticker: str = "",
    date_from: str = "",
    date_to: str = "",
    year: int = 0,
    limit: int = 100,
    market_type: int = 10,
) -> dict:
    """Query historical OHLCV from COTAHIST.

    Args:
        ticker: Ticker symbol (PETR4). Empty = all tickers.
        date_from: Start date YYYY-MM-DD.
        date_to: End date YYYY-MM-DD.
        year: Filter by year (e.g., 2025). Takes precedence over date_from/date_to.
        limit: Max rows. Default: 100.
        market_type: Filter by market type. 10=lote padrão (default, avoids
                     duplicate rows from fractional market). 0 = all market types.

    Returns:
        Dict with OHLCV rows.
    """
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    try:
        conditions = []
        params: list = []

        if ticker:
            conditions.append("symbol = ?")
            params.append(ticker.strip().upper())

        if year:
            conditions.append("refdate LIKE ?")
            params.append(f"{year}%")
        else:
            if date_from:
                conditions.append("refdate >= ?")
                params.append(date_from)
            if date_to:
                conditions.append("refdate <= ?")
                params.append(date_to)

        # [v1.0.1] Filter by market_type to avoid duplicate rows (lote padrão vs fracionário)
        if market_type > 0:
            conditions.append("market_type = ?")
            params.append(market_type)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        rows = conn.execute(
            f"""SELECT refdate, symbol, corp_name, open, high, low, close,
                      average, volume, trade_count, contracts, isin,
                      market_type, bdi_code, best_bid, best_ask
               FROM cotahist {where}
               ORDER BY refdate DESC, symbol
               LIMIT ?""",
            params + [limit],
        ).fetchall()

        if not rows:
            return {"status": "not_found", "count": 0, "rows": []}

        return {
            "status": "ok",
            "count": len(rows),
            "rows": [dict(r) for r in rows],
        }
    finally:
        conn.close()


# [v1.19 fix 1] The snapshot only needs each symbol's LATEST and PREVIOUS
# session — restricting the window functions to the last few sessions turns
# a whole-history scan (minutes on a multi-year cotahist.db) into an indexed
# sub-second query. 10 sessions is generous headroom: DENSE_RANK s=1/s=2
# within the window are the true latest/previous sessions for every symbol
# that traded in it (only symbols silent for 10+ sessions fall out — none
# of them belong on a landing-page ranking).
_SNAPSHOT_SESSIONS = 10


def market_snapshot() -> dict:
    """Latest-session snapshot for EVERY symbol — close + previous close.

    [WebUI v1.19] Powers the landing page rankings (most traded / maiores
    altas / maiores baixas) and the quote enrichment of the index top-10
    cards (value + variação vs previous close per constituent).

    Scope: lote padrão spot rows (market_type=10, bdi_code IN (2, 12, 14,
    34, 35, 36) — the share-like universe: stocks, units, FIIs, ETFs and
    BDRs, no subscription rights / split receipts / fractional-market
    duplicates, close > 0, share-like symbols only. [v1.28.2] the scope
    used to be bdi_code=2 (equities): the ETFs (BDI 14) never reached the
    quotes map, so the Painel's BOVA11/SMAL11/IVVB11 KPI row rendered
    empty and BDR rows (BDI 34/35/36, once synced) would have met the
    same fate; each symbol row now carries its ``bdi_code`` so the
    callers can slice the universe (the rankings stay equities-only, the
    BDR card scopes by ticker, the ETF row reads the three tickers).

    [v1.19 fix 1] PERF: the window functions originally ran over the WHOLE
    table — every session ever synced, all BDIs — which took minutes on a
    real multi-year cotahist.db (and the landing page fired it repeatedly).
    Now a cheap indexed ``DISTINCT refdate`` query takes the last
    ``_SNAPSHOT_SESSIONS`` sessions and the CTE is restricted to them
    (``refdate >= floor`` rides the idx_cotahist_refdate range scan).

    Returns::

        {
          "status": "ok",
          "session_date": "2026-11-20",       # latest session overall
          "symbols": [
            {"ticker": "PETR4", "name": "PETROBRAS PN N2",
             "bdi_code": 2,                       # 2=equity 12=FII 14=ETF
             "close": 34.5, "prev_close": 38.9,   # None when single-session
             "variation_pct": -11.31,             # None without prev_close
             "volume": 2.1e9, "trade_count": 88000},
            ...
          ]
        }

    "not_synced" when cotahist.db is missing; "not_found" when the table
    is empty. Rankings are the caller's job (presentation, not data).
    """
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    try:
        # Step 1 — the last N sessions overall (reverse index scan on
        # idx_cotahist_refdate; microseconds even on a huge table).
        sessions = [
            r[0] for r in conn.execute(
                "SELECT DISTINCT refdate FROM cotahist "
                "ORDER BY refdate DESC LIMIT ?",
                (_SNAPSHOT_SESSIONS,),
            ).fetchall()
        ]
        if not sessions:
            return {"status": "not_found", "count": 0, "symbols": []}
        floor = min(sessions)

        # Step 2 — the ranked CTE, restricted to the recent window.
        rows = conn.execute(
            f"""
            WITH scoped AS (
              SELECT symbol, corp_name, refdate, bdi_code, close, volume, trade_count
              FROM cotahist
              WHERE market_type = 10 AND bdi_code IN {_BDI_IN}
                AND close IS NOT NULL AND close > 0
                AND refdate >= ?
                {_NOT_DIRREC}
            ),
            deduped AS (
              SELECT symbol, corp_name, refdate, bdi_code, close, volume, trade_count,
                     ROW_NUMBER() OVER (
                       PARTITION BY symbol, refdate
                       ORDER BY volume DESC, trade_count DESC) AS d,
                     DENSE_RANK() OVER (
                       PARTITION BY symbol ORDER BY refdate DESC) AS s
              FROM scoped
            )
            SELECT r1.symbol, r1.corp_name, r1.refdate, r1.bdi_code,
                   r1.close, r1.volume, r1.trade_count,
                   r2.close AS prev_close
            FROM deduped r1
            LEFT JOIN deduped r2
              ON r2.symbol = r1.symbol AND r2.s = 2 AND r2.d = 1
            WHERE r1.d = 1 AND r1.s = 1
            """,
            (floor,),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"status": "not_found", "count": 0, "symbols": []}

    symbols: list[dict] = []
    session_date = ""
    for r in rows:
        ticker = (r["symbol"] or "").strip().upper()
        if not _symbol_ok(ticker):
            continue
        close = float(r["close"])
        prev = float(r["prev_close"]) if r["prev_close"] else None
        variation = ((close / prev) - 1.0) * 100.0 if prev else None
        if r["refdate"] and r["refdate"] > session_date:
            session_date = r["refdate"]
        symbols.append({
            "ticker": ticker,
            "name": (r["corp_name"] or "").strip(),
            "bdi_code": int(r["bdi_code"]) if r["bdi_code"] else None,
            "close": close,
            "prev_close": prev,
            "variation_pct": variation,
            "volume": float(r["volume"]) if r["volume"] else 0.0,
            "trade_count": int(r["trade_count"]) if r["trade_count"] else 0,
        })

    return {
        "status": "ok",
        "session_date": session_date,
        "count": len(symbols),
        "symbols": symbols,
    }


# [v1.21] Portfolio quotes — latest + previous close for a GIVEN symbol
# list. market_snapshot() windows the scan to the last _SNAPSHOT_SESSIONS
# sessions (the landing-page rankings only care about actives); an
# illiquid paper silent for 10+ sessions falls out of that window, which
# is wrong for portfolio valuation (the LAST TRADED price is the honest
# "Valor Hoje"). This variant rides idx_cotahist_symbol instead: the
# filter IS the bound, so per-symbol window functions run over each
# symbol's own history (a few thousand rows each — sub-second for a
# whole portfolio). Same deduped CTE + row shape as market_snapshot().
def quotes_for(symbols: list[str]) -> dict:
    """Latest-session quote per requested symbol (own last session).

    [v1.28.2] Same share-like universe as market_snapshot() (equities,
    FIIs, ETFs, BDRs — bdi_code IN (2, 12, 14, 34, 35, 36)): a portfolio
    can hold any of them, and the old ``bdi_code = 2`` scope left ETF/FII/
    BDR positions quote-less.

    [v1.28.3] Each symbol ALSO carries its own last session's
    HIGH/LOW (``day_high``/``day_low``) — the Painel's ⭐ Tickers
    Observados "Mín (dia) / Máx (dia)" columns. NULL high/low (the
    fixture shape) degrades to None → "—".

    Returns the market_snapshot() symbols shape filtered to ``symbols``
    plus the day range::

        {"status": "ok",
         "symbols": [{"ticker": "POMO4", "name": "MARCOPOLO",
                      "bdi_code": 2,
                      "close": 2.44, "prev_close": 2.40,
                      "open": 2.41,
                      "variation_pct": 1.67,
                      "volume": 1.2e5, "trade_count": 340,
                      "day_high": 2.50, "day_low": 2.38}],
         "session_date": "2026-11-20"}    # latest refdate among the returns

    [v2.0.18] ``open`` joins the row (the ⭐ Tickers Observados
    "Abertura" column — the user's ask); NULL open degrades to None →
    "—" like the other quote fields.

    "not_synced" when cotahist.db is missing. Symbols with no rows are
    simply absent from ``symbols`` (the caller degrades per-ticker).
    Invalid shapes are dropped (the _symbol_ok guard).
    """
    wanted = sorted({(s or "").strip().upper() for s in symbols
                     if _symbol_ok((s or "").strip().upper())})
    if not wanted:
        return {"status": "ok", "session_date": "", "symbols": []}

    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    out: list[dict] = []
    session_date = ""
    try:
        # SQLite's default host-parameter limit is 999 — chunk defensively.
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            rows = conn.execute(
                f"""
                WITH scoped AS (
                  SELECT symbol, corp_name, refdate, bdi_code, close, high, low,
                         open, volume, trade_count
                  FROM cotahist
                  WHERE market_type = 10 AND bdi_code IN {_BDI_IN}
                    AND close IS NOT NULL AND close > 0
                    AND symbol IN ({marks})
                    {_NOT_DIRREC}
                ),
                deduped AS (
                  SELECT symbol, corp_name, refdate, bdi_code, close, high, low,
                         open, volume, trade_count,
                         ROW_NUMBER() OVER (
                           PARTITION BY symbol, refdate
                           ORDER BY volume DESC, trade_count DESC) AS d,
                         DENSE_RANK() OVER (
                           PARTITION BY symbol ORDER BY refdate DESC) AS s
                  FROM scoped
                )
                SELECT r1.symbol, r1.corp_name, r1.refdate, r1.bdi_code,
                       r1.close, r1.volume, r1.trade_count,
                       r1.high AS day_high, r1.low AS day_low,
                       r1.open AS open,
                       r2.close AS prev_close
                FROM deduped r1
                LEFT JOIN deduped r2
                  ON r2.symbol = r1.symbol AND r2.s = 2 AND r2.d = 1
                WHERE r1.d = 1 AND r1.s = 1
                """,
                chunk,
            ).fetchall()
            for r in rows:
                close = float(r["close"])
                prev = float(r["prev_close"]) if r["prev_close"] else None
                variation = ((close / prev) - 1.0) * 100.0 if prev else None
                if r["refdate"] and r["refdate"] > session_date:
                    session_date = r["refdate"]
                out.append({
                    "ticker": (r["symbol"] or "").strip().upper(),
                    "name": (r["corp_name"] or "").strip(),
                    "bdi_code": int(r["bdi_code"]) if r["bdi_code"] else None,
                    "close": close,
                    "prev_close": prev,
                    "variation_pct": variation,
                    "volume": float(r["volume"]) if r["volume"] else 0.0,
                    "trade_count": int(r["trade_count"]) if r["trade_count"] else 0,
                    # [v1.28.3] The OWN session's high/low — the
                    # Painel's ⭐ Tickers Observados "Mín/Máx (dia)"
                    # columns. NULL (the fixture shape) degrades to None
                    # → "—" on the row.
                    "day_high": float(r["day_high"]) if r["day_high"] else None,
                    "day_low": float(r["day_low"]) if r["day_low"] else None,
                    # [v2.0.18] The OWN session's OPEN — the ⭐ table's
                    # "Abertura" column (same NULL-degrades-to-None rule).
                    "open": float(r["open"]) if r["open"] else None,
                })
    finally:
        conn.close()

    return {"status": "ok", "session_date": session_date,
            "count": len(out), "symbols": out}


# [v1.28.3] The Painel's Tickers Observados gained "Máx/Mín 52 sem"
# columns — the trailing-52-week range per watched ticker. The window is
# anchored on the DB's OWN latest refdate (not the wall clock): a stale
# sync still yields the honest 52-week window of the data we have, and
# the query never depends on the machine's date.
_52W_DAYS = 365


def range_52w(symbols: list[str]) -> dict:
    """Trailing-52-week high + low for a GIVEN symbol list.

    Same universe as quotes_for() (lote padrão, share-like BDIs, close >
    0) plus ``high > 0 AND low > 0`` — a spurious zero print would own
    the MIN. Rows with NULL high/low (the fixture shape) are simply not
    aggregated by MAX/MIN.

    Returns::

        {"status": "ok",
         "symbols": [{"ticker": "PETR4", "high_52": 40.10, "low_52": 30.15},
                     ...],
         "window_from": "2025-11-26",   # cutoff actually used
         "ref_date": "2026-11-26"}      # the DB's latest refdate

    "not_synced" when cotahist.db is missing; symbols with no rows in
    the window are simply absent from ``symbols`` (the caller degrades
    per-ticker). Invalid shapes are dropped (the _symbol_ok guard).
    """
    wanted = sorted({(s or "").strip().upper() for s in symbols
                     if _symbol_ok((s or "").strip().upper())})
    if not wanted:
        return {"status": "ok", "symbols": [], "window_from": "",
                "ref_date": ""}

    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    try:
        row = conn.execute(
            "SELECT MAX(refdate) AS latest FROM cotahist "
            "WHERE market_type = 10 AND bdi_code IN " + _BDI_IN
            + " " + _NOT_DIRREC + " "
        ).fetchone()
        latest = (row["latest"] if row else None) or ""
        if not latest:
            return {"status": "not_found", "symbols": [],
                    "window_from": "", "ref_date": ""}
        # latest is YYYY-MM-DD — the arithmetic rides Python's date.
        cutoff = (date.fromisoformat(latest) - timedelta(days=_52W_DAYS)
                  ).isoformat()

        out: list[dict] = []
        # SQLite's default host-parameter limit is 999 — chunk defensively.
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            rows = conn.execute(
                f"""
                SELECT symbol, MAX(high) AS high_52, MIN(low) AS low_52
                FROM cotahist
                WHERE market_type = 10 AND bdi_code IN {_BDI_IN}
                  AND close IS NOT NULL AND close > 0
                  AND high IS NOT NULL AND high > 0
                  AND low IS NOT NULL AND low > 0
                  AND refdate >= ? AND symbol IN ({marks})
                  {_NOT_DIRREC}
                GROUP BY symbol
                """,
                [cutoff, *chunk],
            ).fetchall()
            for r in rows:
                out.append({
                    "ticker": (r["symbol"] or "").strip().upper(),
                    "high_52": float(r["high_52"]) if r["high_52"] else None,
                    "low_52": float(r["low_52"]) if r["low_52"] else None,
                })
    finally:
        conn.close()

    return {"status": "ok", "symbols": out,
            "window_from": cutoff, "ref_date": latest}


# [v1.28.3] The Painel's ticker KPI cards render a SPARKLINE of the
# trailing 52 weeks — the same window range_52w() aggregates, as the close
# SERIES instead of the high/low bounds. The resample cap keeps the payload
# light (12 cards × 40 points ≈ 480 floats — a full daily series would be
# ~3.000) while the line still reads as the year's shape: the stride
# sampling keeps the first point, every Nth close and ALWAYS the last one
# (the last close is the dot the price tag points at — it must be there).
_SERIES_MAX_POINTS = 40


def series_52w(symbols: list[str],
               max_points: int = _SERIES_MAX_POINTS) -> dict:
    """Trailing-52-week CLOSE series per symbol, resampled to max_points.

    Same universe and window anchor as range_52w() (lote padrão,
    share-like BDIs, close > 0, cutoff on the DB's OWN latest refdate —
    a stale sync still yields the honest window of the data we have).
    The series is ASCENDING by date and ends on the symbol's LAST close
    in the window (the sparkline's right edge = the quoted price).

    Returns::

        {"status": "ok",
         "symbols": [{"ticker": "PETR4",
                      "points": [38.10, 37.95, ...],   # ≤ max_points
                      "last": 38.10}, ...],            # points[-1]
         "window_from": "2025-11-26",   # cutoff actually used
         "ref_date": "2026-11-26"}      # the DB's latest refdate

    "not_synced" when cotahist.db is missing; symbols with no rows in
    the window are simply absent from ``symbols`` (the caller degrades
    per-ticker). Invalid shapes are dropped (the _symbol_ok guard).
    """
    wanted = sorted({(s or "").strip().upper() for s in symbols
                     if _symbol_ok((s or "").strip().upper())})
    if not wanted:
        return {"status": "ok", "symbols": [], "window_from": "",
                "ref_date": ""}

    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    def _resample(closes: list[float]) -> list[float]:
        """Stride-sample to ≤ max_points, ALWAYS keeping first + last."""
        n = len(closes)
        if n <= max_points:
            return closes
        step = n / float(max_points)
        # max_points - 1 stride picks + the last close → ≤ max_points
        idxs = {int(i * step) for i in range(max_points - 1)}
        idxs.add(n - 1)          # the sparkline's dot = the last close
        return [closes[i] for i in sorted(idxs)]

    try:
        row = conn.execute(
            "SELECT MAX(refdate) AS latest FROM cotahist "
            "WHERE market_type = 10 AND bdi_code IN " + _BDI_IN
            + " " + _NOT_DIRREC + " "
        ).fetchone()
        latest = (row["latest"] if row else None) or ""
        if not latest:
            return {"status": "not_found", "symbols": [],
                    "window_from": "", "ref_date": ""}
        cutoff = (date.fromisoformat(latest) - timedelta(days=_52W_DAYS)
                  ).isoformat()

        out: list[dict] = []
        # SQLite's default host-parameter limit is 999 — chunk defensively.
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            rows = conn.execute(
                f"""
                SELECT symbol, refdate, close
                FROM cotahist
                WHERE market_type = 10 AND bdi_code IN {_BDI_IN}
                  AND close IS NOT NULL AND close > 0
                  AND refdate >= ? AND symbol IN ({marks})
                  {_NOT_DIRREC}
                ORDER BY symbol, refdate
                """,
                [cutoff, *chunk],
            ).fetchall()
            by_sym: dict[str, list[float]] = {}
            for r in rows:
                by_sym.setdefault((r["symbol"] or "").strip().upper(),
                                   []).append(float(r["close"]))
            for sym, closes in by_sym.items():
                points = _resample(closes)
                out.append({"ticker": sym, "points": points,
                            "last": points[-1]})
    finally:
        conn.close()

    return {"status": "ok", "symbols": out,
            "window_from": cutoff, "ref_date": latest}


# [v2.1.8] THE INDEX DAILY-DRIFT READ — the Índices page's own "the rank
# changes every day the prices move" chart (the user's insight: the
# official composition updates quarterly, but the WEIGHTS drift daily
# with the closes — and so do the rank positions). One chunked query
# walks every constituent's close series since the anchor snapshot.
# No BDI filter: an index member IS the universe here — a member that
# never printed just has no data (the caller lists it honestly); the
# same no-DIR/REC exclusion the share-like universe reads stays.
def daily_closes(symbols: list[str], date_from: str) -> dict:
    """Per-symbol close series from a GIVEN symbol list, one dict each.

    ``{"status": "ok", "symbols": {TICKER: {refdate: close, …}},
    "date_from": …}`` — the series ASCENDING by date (the month-end/
    drift math needs the ORDER). "not_synced" when cotahist is missing;
    symbols with no rows in the window are simply absent (the caller
    degrades per-ticker). Invalid shapes drop at the _symbol_ok guard.
    """
    wanted = sorted({(s or "").strip().upper() for s in symbols
                     if _symbol_ok((s or "").strip().upper())})
    if not wanted or not date_from:
        return {"status": "ok", "symbols": {}, "date_from": date_from or ""}
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    out: dict[str, dict[str, float]] = {}
    try:
        # SQLite's default host-parameter limit is 999 — chunk defensively.
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            rows = conn.execute(
                f"""
                SELECT symbol, refdate, close
                FROM cotahist
                WHERE market_type = 10
                  AND close IS NOT NULL AND close > 0
                  AND refdate >= ?
                  AND symbol IN ({marks})
                  {_NOT_DIRREC}
                ORDER BY symbol, refdate
                """,
                [date_from, *chunk],
            ).fetchall()
            for r in rows:
                out.setdefault((r["symbol"] or "").strip().upper(),
                               {})[str(r["refdate"])] = float(r["close"])
    finally:
        conn.close()
    return {"status": "ok", "symbols": out, "date_from": date_from}


def price_series(symbol: str, date_from: str = "",
                 date_to: str = "") -> list[dict]:
    """[1.0.0.32] THE MONEY-PATH SERIES READ, PROMOTED (z.ai's Q7 #1 on
    the 1.0.0.31 seam audit): the exact per-symbol walk three WebUI
    tools each reimplemented against a private ``_cotahist_db`` import
    (comparison's hist series · backtest's clean prices · the
    screener's old ladder) — copies that silently bypassed every
    seek-shape/universe refinement the engine owns. ONE row per
    session: the ``bdi_code = 2`` (lote padrão) rows preferred, the
    plain ``market_type = 10`` filter as fallback, DIR/REC rows out
    (see _NOT_DIRREC), and a session that still yields several rows
    (ISIN-variant duplicates) resolves to the HIGHEST-VOLUME row.

    Returns ``[{"refdate": "YYYY-MM-DD", "close": float,
    "volume": float}, …]`` ascending by date — empty list on any miss
    (the caller degrades per-ticker, never raises). ``date_from`` /
    ``date_to`` are inclusive ISO bounds (empty = open).
    """
    tk = (symbol or "").strip().upper()
    if not _symbol_ok(tk):
        return []
    try:
        conn = connect(read_only=True)
    except Exception:
        return []
    rows: list = []
    try:
        _bounds = ""
        _params: list = [tk]
        if date_from:
            _bounds += "AND refdate >= ? "
            _params.append(date_from)
        if date_to:
            _bounds += "AND refdate <= ? "
            _params.append(date_to)
        for bdi_filter in _BDI_LADDER:
            rows = conn.execute(
                "SELECT refdate, close, volume, trade_count"
                " FROM cotahist "
                "WHERE symbol = ? AND market_type = 10 "
                "AND close IS NOT NULL AND close > 0 "
                f"{bdi_filter} {_NOT_DIRREC} {_bounds}"
                "ORDER BY refdate ASC",
                _params,
            ).fetchall()
            if rows:
                break
    except Exception:
        rows = []
    finally:
        conn.close()
    if not rows:
        return []
    # one row per date — the highest volume wins (the tools' own
    # dedup, now owned here so the three consumers cannot drift)
    best: dict[str, tuple[float, float, float]] = {}
    for r in rows:
        refdate, close, volume = (r["refdate"], r["close"], r["volume"])
        vol = float(volume or 0.0)
        tc = float(r["trade_count"] or 0.0)
        prev = best.get(refdate)
        # [1.0.0.35] the deterministic tiebreak (openai's P3 on Q5):
        # two rows on the date with IDENTICAL volume used to win by
        # SQLite row order.
        # [1.0.0.36] THE (volume, trade_count, close) LADDER (openai's
        # P3-8 on 1.0.0.35): close-as-tiebreak picked the HIGHER price
        # on an equal-volume pair — an upward selection bias — and
        # the baseline read already used the three-key (volume,
        # trade_count, close) order. All three reads agree now: the
        # most-traded print of the day wins, the busier tape breaks a
        # volume tie, close is the deterministic LAST resort.
        cand = (vol, tc, float(close))
        if prev is None or cand > prev:
            best[refdate] = cand
    return [{"refdate": d, "close": c[2], "volume": c[0]}
            for d, c in sorted(best.items())]


def price_at(symbol: str, date: str) -> dict | None:
    """[1.0.0.34] THE CLEAN-SESSION POINT READ (openai's P2-5 +
    deepseek's P2-1 on the 1.0.0.33 reviews): the close on the latest
    clean session at-or-before ``date`` — the SAME predicate
    price_series() owns (the ``bdi_code = 2``-preferred ladder · the
    DIR/REC exclusion · the per-session highest-volume dedup), as an
    INDEXED POINT LOOKUP instead of a bounded-history materialization
    (the 1.0.0.33 skills delegation made price_at the series' last
    row: every distinct date paid a full-history read + dedup — a
    Trajetória Anual of year-ends walked the whole history ten
    times).

    Returns ``{"refdate": "YYYY-MM-DD", "close": float, "volume":
    float}`` or None on any miss (the caller degrades per-ticker,
    never raises). ``date`` is an inclusive ISO bound (empty = open —
    the last clean session on record)."""
    tk = (symbol or "").strip().upper()
    if not _symbol_ok(tk):
        return None
    _bound = "AND refdate <= ? " if date else ""
    try:
        conn = connect(read_only=True)
    except Exception:
        return None
    try:
        for bdi_filter in _BDI_LADDER:
            # step 1: the latest eligible session at-or-before the
            # bound (indexed: symbol + refdate)
            row = conn.execute(
                "SELECT MAX(refdate) FROM cotahist "
                "WHERE symbol = ? AND market_type = 10 "
                "AND close IS NOT NULL AND close > 0 "
                f"{bdi_filter} {_NOT_DIRREC} {_bound}",
                (tk, date) if date else (tk,),
            ).fetchone()
            _d = str(row[0] or "").strip() if row else ""
            if not _d:
                continue          # try the broader rung
            # step 2: that session's rows — the highest volume wins
            # (the series' own dedup, applied to the point)
            rows = conn.execute(
                "SELECT refdate, close, volume, trade_count"
                " FROM cotahist "
                "WHERE symbol = ? AND refdate = ? "
                "AND market_type = 10 "
                "AND close IS NOT NULL AND close > 0 "
                f"{bdi_filter} {_NOT_DIRREC}",
                (tk, _d),
            ).fetchall()
            if rows:
                # [1.0.0.35] the deterministic tiebreak (openai's P3
                # on Q5): identical volume, different close — the
                # higher close wins, never the row order.
                # [1.0.0.36] THE THREE-KEY LADDER (openai's P3-8):
                # (volume, trade_count, close) — the same order the
                # baseline read and price_series own (an equal-volume
                # pair answers the busier tape, close is the
                # deterministic LAST resort, never a price bias).
                _best = max(rows, key=lambda r: (
                    float(r["volume"] or 0.0),
                    float(r["trade_count"] or 0.0),
                    float(r["close"] or 0.0)))
                return {"refdate": _d, "close": float(_best["close"]),
                        "volume": float(_best["volume"] or 0.0)}
        return None
    except Exception:
        return None
    finally:
        conn.close()


def series_range(symbol: str) -> dict:
    """[1.0.0.32] The symbol's FIRST/LAST clean session dates — the
    backtest form's own range read, promoted with the series family
    (the third private ``_cotahist_db`` import retires with it).
    ``{"first": "YYYY-MM-DD", "last": "YYYY-MM-DD"}``; empty strings
    when the symbol carries no clean rows (the caller answers its own
    honest error).
    [1.0.0.33] openai's P3-9 (the 1.0.0.32 reviews) — THE RANGE RIDES
    THE SERIES' OWN PREDICATE: the old read used the bare
    ``market_type = 10`` filter while price_series owns the
    ``bdi_code = 2``-preferred ladder + the DIR/REC exclusion — a
    DIR/REC-only session could extend the ADVERTISED range without
    ever contributing a price to the backtest (the form's dates and
    the chart's dates disagreed). Same ladder, same exclusion, one
    MIN/MAX: the range now brackets exactly the series the backtest
    walks."""
    tk = (symbol or "").strip().upper()
    if not _symbol_ok(tk):
        return {"first": "", "last": ""}
    try:
        conn = connect(read_only=True)
    except Exception:
        return {"first": "", "last": ""}
    try:
        for bdi_filter in _BDI_LADDER:
            row = conn.execute(
                "SELECT MIN(refdate), MAX(refdate) FROM cotahist "
                "WHERE symbol = ? AND market_type = 10 "
                "AND close IS NOT NULL AND close > 0 "
                f"{bdi_filter} {_NOT_DIRREC}",
                (tk,),
            ).fetchone()
            if row and row[0]:
                return {"first": str(row[0]), "last": str(row[1] or "")}
        return {"first": "", "last": ""}
    except Exception:
        return {"first": "", "last": ""}
    finally:
        conn.close()


def total_volume(symbols: list[str], days: int = 365) -> dict[str, float]:
    """[1.0.0.32] THE LIQUIDITY AGGREGATE (the screener's own read,
    promoted beside the series): Σ cotahist volume per symbol over the
    last ``days`` days — one batch query, index-backed. Symbols with
    no rows in the window read 0.0 (never an error, never absent)."""
    wanted = [(s or "").strip().upper() for s in symbols]
    out = {tk: 0.0 for tk in wanted}
    wanted = [tk for tk in wanted if _symbol_ok(tk)]
    if not wanted:
        return out
    try:
        conn = connect(read_only=True)
    except Exception:
        return out
    try:
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        for i in range(0, len(wanted), 500):
            chunk = wanted[i:i + 500]
            marks = ",".join("?" * len(chunk))
            sql = (f"SELECT symbol, SUM(volume) AS v FROM cotahist "
                   f"WHERE symbol IN ({marks}) AND market_type = 10 "
                   f"AND refdate >= ? {_NOT_DIRREC} GROUP BY symbol")
            for r in conn.execute(sql, [*chunk, cutoff]).fetchall():
                out[(r["symbol"] or "").strip().upper()] = float(
                    r["v"] or 0.0)
    except Exception:
        pass
    finally:
        conn.close()
    return out


def recent_sessions(n: int = 22) -> dict:
    """The last ``n`` MARKET sessions — the session calendar, ASC.

    [WebUI v2.2.1.14] Powers the Carteira resumo's "Resultado (mês) —
    vs 21 pregões atrás" baseline (the roadmap's true-21-market-session
    item): the calendar gives the ONE baseline session every held
    ticker reads against, so a thinly traded paper's "21 pregões" is
    the MARKET's last 21 sessions — never "whenever this one happened
    to print". [v2.2.1.16] deepseek 2 — the scan rides the QUOTE
    UNIVERSE's own scope (market_type=10 · _BDI_IN · no DIR/REC): a
    session is a session of the share-like calendar (the dates ANY
    quotable security printed — mirroring market_snapshot()'s own
    Step-1 scan), never a DIR/REC-stub-only or fractional-only
    refdate that would shift the 21-session window by one.

    Returns ``{"status": "ok", "sessions": ["2026-11-02", ...]}``
    (ASC); "not_synced" when cotahist.db is missing, "not_found" when
    the table is empty — the caller degrades per its own completeness
    contract.
    """
    try:
        wanted = int(n)
    except (TypeError, ValueError):
        return {"status": "error", "sessions": []}
    # [v2.2.1.15] deepseek 8 — n < 1 answers its own empty calendar (the
    # old ``max(1, int(n))`` fetched ONE session for a caller that asked
    # for zero — a harmless but off-contract read).
    if wanted < 1:
        return {"status": "ok", "sessions": []}
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    except sqlite3.Error as e:
        # [v2.2.1.15] deepseek 2 — a locked/corrupt cotahist.db answers
        # its OWN error status instead of raising through the caller
        # (the resumo's blanket net already degrades honestly, but the
        # public contract promises a status dict, never an exception).
        return {"status": "error", "sessions": [], "error": str(e)}
    try:
        # [1.0.0.30] THE PER-BDI GROUP BY — the single DISTINCT over
        # the IN-list built a TEMP B-TREE over EVERY qualifying row
        # (EXPLAIN: "USE TEMP B-TREE FOR DISTINCT") before the LIMIT
        # could stop it: O(table) per call on a full cotahist — the
        # user's THIRD straight slow-💼 report (12.8s → 12.3s → 14.1s)
        # pinned the card's own leg clock on baselines (10.5s), and
        # recent_sessions was the bulk of it (0.92s on a 3.2M-row
        # bench, ~20M real → ~6-8s, EVERY card rebuild the shelf
        # missed). GROUP BY refdate over the same
        # idx_cotahist_mt_bdi_date arm streams the index in refdate
        # order — no temp structure — and the LIMIT stops each arm
        # after n sessions (0.02s on the same bench). The merge is
        # exact: a date inside the global last-n is inside EVERY
        # bdi arm's own last-n that carries it (at most n-1 dates
        # sit above it globally, so no arm's n-window can cut it),
        # and the Python union takes the top n — the same session
        # list the single query answered.
        # [v2.2.1.16] deepseek 2 — the calendar counts sessions a
        # SHARE-LIKE paper printed (the quote universe's own
        # market_type=10 + _BDI_IN + no-DIR/REC scope): a refdate
        # that exists ONLY as a DIR/REC stub or a fractional-only
        # print is NOT a session of the equity calendar — without
        # the scope it shifted the 21-session window by one and the
        # baseline read fell back one phantom session older.
        seen: set[str] = set()
        for _bdi in sorted(BDI_SHARE_LIKE):
            for r in conn.execute(
                "SELECT refdate FROM cotahist"
                " WHERE market_type = 10 AND bdi_code = ?"
                f" {_NOT_DIRREC}"
                " GROUP BY refdate"
                " ORDER BY refdate DESC LIMIT ?",
                (_bdi, wanted),
            ).fetchall():
                seen.add(str(r[0] or ""))
    except sqlite3.Error as e:
        return {"status": "error", "sessions": [], "error": str(e)}
    finally:
        # [v2.2.1.16] openai 8 — a failing close() (locked DB, a torn
        # handle) never raises through the caller and never overrides
        # the status the query already answered: the cleanup itself
        # is guarded, the contract's "a status dict, never an
        # exception" holds on every path.
        try:
            conn.close()
        except Exception:
            pass
    sessions = sorted(d for d in seen if d)[-wanted:]
    if not sessions:
        return {"status": "not_found", "sessions": []}
    return {"status": "ok", "sessions": sessions}


# [v2.2.1.16] THE DATA EX RESOLUTION (the roadmap's "Proventos × DPA engine
# unification" — the ONE calendar read the canonical proventos event model
# rides): a provento's DATA EX is the NEXT B3 session after its DATA COM
# (last_date_prior — the last session a buyer still carries the right), not
# a calendar guess (a Friday data com's ex is MONDAY, a holiday moves it a
# day further). ONE small scan — the same share-like scope recent_sessions
# reads (market_type=10 · _BDI_IN · no DIR/REC) — answers the first
# session ON or AFTER a given date; the proventos normalizer calls it with
# data_com + 1 day to get the session strictly after the data com. None
# when the calendar can't see past the date (a future/unknown session —
# the caller surfaces "—", never an invented date).
def next_session_on_or_after(on_or_after: str) -> str | None:
    """The first market session ON or AFTER ``on_or_after`` — or None.

    A DISTINCT refdate scan over the share-like universe (the same scope
    recent_sessions reads — a refdate that exists only as a DIR/REC stub
    or a fractional-only print is not a session of the equity calendar).
    None (never a raise) when cotahist.db is missing/locked, the date is
    malformed, or no synced session sits on/after the date — the
    future/unknown case the data-ex resolution surfaces as "—".
    """
    d = str(on_or_after or "").strip()[:10]
    if not d:
        return None
    try:
        conn = connect(read_only=True)
    except (FileNotFoundError, sqlite3.Error):
        return None
    try:
        # [1.0.0.24] MIN() replaces the DISTINCT…ORDER BY…LIMIT 1 — the
        # old shape built a temp B-tree over EVERY qualifying row
        # before the LIMIT could stop it (the scan the user's 2.1s
        # 💼 Carteira (resumo) profile caught); MIN() over the new
        # idx_cotahist_mt_bdi_date composite (market_type, bdi_code,
        # refdate — the 1.0.0.24 index belt) is a covering index seek
        # per bdi_code arm, no temp structure at all.
        row = conn.execute(
            f"SELECT MIN(refdate) FROM cotahist"
            f" WHERE market_type = 10 AND bdi_code IN {_BDI_IN}"
            f" {_NOT_DIRREC} AND refdate >= ?",
            (d,),
        ).fetchone()
    except sqlite3.Error:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass
    if not row or not row[0]:
        return None
    return str(row[0])[:10]


# [WebUI v2.2.1.15] THE NO-CUTOFF BASELINE READ (openai's v2.2.1.14
# review #2): the Carteira resumo's mês/ano baselines need each ticker's
# LAST close ON or BEFORE a date — the old read fetched the per-ticker
# series over a today−500-calendar-day window and picked the qualifying
# close in Python, so a paper whose last print was OLDER than the
# window (a >500-day suspension) lost its baseline close even though a
# valid one exists — "last close on or before" carried an arbitrary
# cutoff the contract never promised. This read answers the last
# qualifying row directly, however old it is.
def closes_on_or_before(symbols: list[str], on_or_before: str) -> dict:
    """Each symbol's LAST close ON or BEFORE a date, one row each.

    ``{"status": "ok", "symbols": {TICKER: {"date": …, "close": …}}}``
    (the date is the row the close rode — a date BEFORE the asked one
    tells the caller the paper carried an older close, the flag the
    resumo's "cotação mais antiga" note reads). "not_synced" when
    cotahist.db is missing; symbols with no qualifying row are simply
    absent (the caller degrades per-ticker). Invalid shapes drop at the
    _symbol_ok guard; the same market_type=10 / close>0 / no-DIR-REC
    rules the series reads ride. [v2.2.1.16] openai 1 — the BDI scope
    joins too (``bdi_code IN _BDI_IN``, the quotable universe every
    quote read owns): a BDI 96 fractional-market print on the same
    symbol/date never wins the baseline the current quote universe
    would itself reject — and a same-day duplicate resolves to the
    day's MOST-traded print (the tie-break below), never an arbitrary
    row order.
    """
    wanted = sorted({(s or "").strip().upper() for s in symbols
                     if _symbol_ok((s or "").strip().upper())})
    if not wanted or not on_or_before:
        return {"status": "ok", "symbols": {}, "date": on_or_before or ""}
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    out: dict[str, dict] = {}
    try:
        # [1.0.0.30] THE PER-SYMBOL TWO-SEEK READ — the 1.0.0.23
        # MAX-join answered the inner subquery through
        # idx_cotahist_symbol_date fine, but the OUTER join's planner
        # arm (EXPLAIN: "SEARCH c USING INDEX
        # idx_cotahist_mt_bdi_date") walked the WHOLE market_type×bdi
        # index probing the co-routine per row — O(table) regardless
        # of the asked set (1.5s for 14 symbols on the 3.2M-row
        # bench; the user's full cotahist pays ~2-3s PER baseline
        # read, twice per 💼 card). The per-symbol loop makes the
        # cost answer the QUESTION, not the table: ONE indexed
        # MAX(refdate) seek (idx_cotahist_symbol_date bounds both
        # the symbol and the refdate<= arm) + ONE indexed fetch of
        # that date's rows (a handful — the same-day duplicates the
        # tie-break exists for) per symbol. 0.000s for the same 14
        # on the same bench; a 500-symbol universe stays seeks-bound,
        # never a table walk.
        for sym in wanted:
            mx = conn.execute(
                "SELECT MAX(refdate) FROM cotahist"
                " WHERE symbol = ? AND market_type = 10"
                f" AND bdi_code IN {_BDI_IN}"
                " AND close IS NOT NULL AND close > 0"
                " AND refdate <= ?"
                f" {_NOT_DIRREC}",
                (sym, on_or_before),
            ).fetchone()
            if not mx or not mx[0]:
                continue
            # [v2.2.1.16] the same-day duplicate resolves to the
            # day's MOST-traded print (volume, then trade_count,
            # then close — the lote-padrão row beats the BDI-2
            # fractional stub; the same volume-first preference the
            # quote universe owns), decided in Python over ONLY that
            # date's few rows — never an arbitrary row order.
            day = conn.execute(
                "SELECT refdate, close, volume, trade_count"
                " FROM cotahist"
                " WHERE symbol = ? AND refdate = ?"
                " AND market_type = 10"
                f" AND bdi_code IN {_BDI_IN}"
                " AND close IS NOT NULL AND close > 0"
                f" {_NOT_DIRREC}",
                (sym, str(mx[0])),
            ).fetchall()
            if not day:
                continue
            best = sorted(
                day,
                key=lambda r: ((r["volume"] or 0.0),
                               (r["trade_count"] or 0),
                               (r["close"] or 0.0)),
            )[-1]
            out[sym] = {
                "date": str(best["refdate"]),
                "close": float(best["close"]),
            }
    finally:
        conn.close()
    return {"status": "ok", "symbols": out, "date": on_or_before}

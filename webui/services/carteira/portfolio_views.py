"""webui/services/carteira/portfolio_views.py — allocation & concentration +
the what-if simulator.

[v1.22.3] Roadmap 6. Two read-only views over the same replayed book
(the portfolio service's engine — no numerics forked here):

  - ALLOCATION: market-value weights per SETOR (the CVM sector cached
    in the store's ticker metadata) and per TICKER, the HHI
    concentration index (Σ weight² — the antitrust-familiar number:
    10.000 = one asset, ~1.667 = a perfectly flat 6-asset book), and
    the "maior posição" / "top 3" concentration lines. LONG positions
    feed the weights (a short has no "allocation" — it is a bet
    against; the short book sums into its own exposure line).
  - WHAT-IF: hypothetical trades applied to the CURRENT book without
    a single store write — sells realize against the live PM (the
    engine's own formula) and buys blend into it; the response is the
    before/after KPI pair + per-ticker deltas, with the simulation's
    assumed price replacing the quote for the traded ticker. The
    user's answer to "what happens if I sell half of PETR4 at 35?".
"""
from __future__ import annotations

import math
from typing import Any

from webui.ports import fmt_num

from webui.services.carteira.portfolio import portfolio_service
# [v2.2.1.1] the price-range palette entry ({pill, text, range} —
# the Preço column's own color scheme, the same contract.price_pill
# every MAIN price rides; precomputed server-side, the client only
# renders (homePricePill is the one renderer).
from webui.adapters.contract import price_pill as _price_pill
# [v2.0.18] mistral I-O2 (the v2.0.17 review round) — the SIGNED
# formatter (a positive Lucro riding the client's signedHtml reads
# warning-yellow when the server ships it unsigned — "+R$ 4.000,00"
# reads green; the helper already lives in portfolio.py).
from webui.services.carteira.portfolio import _signed_brl as _p_signed_brl
from webui.services._fmt import brl2 as _brl2
from webui.services._fmt import brl_compact as _vol_br


def _scope_accounts(snap: dict, scope: str) -> list[dict]:
    if scope.startswith("user:"):
        uid = scope[5:]
        return [a for a in snap["accounts"] if a.get("user_id") == uid]
    if scope.startswith("account:"):
        aid = scope[8:]
        return [a for a in snap["accounts"] if a.get("id") == aid]
    return list(snap["accounts"])


def _brl(v: float | None) -> str | None:
    return _brl2(v) if v is not None else None


def _pct_br(v: float | None) -> str | None:
    return fmt_num(v * 100.0, decimals=1) + "%" if v is not None else None


# [1.0.0.66] THE INDEX-MEMBERSHIP MEMO — the .65 review round's
# efficiency finding (the acknowledged-but-unexecuted candidate): the
# Alocação's per-index read called rank_history SIX times per render
# (one fresh connection + the FULL 120-day (ticker, snap_date) pull
# each), while the rows read only the LAST TWO snapshots' members.
# The memo caches exactly that per index, keyed on the index DB's own
# change signal — a sync rewrites the file and busts the key by
# construction, so a warm render pays ZERO index queries. A not-ok
# read (never-synced, window-empty) memoizes under the same stamp —
# the file's identity owns the answer, not the render count.
#
# [1.0.0.67] THE KEY'S OWN THREE LEGS (mistral's F-5 + openai's P2 +
# deepseek's P2-3, all three RAN repros on the .66):
#   · the RESOLVED PATH joins the key — the .66's bare (mtime, size)
#     let two data roots swapping in one process (the settings pane
#     can do that) COLLIDE and serve the other root's members
#     (mistral's root1/root2 repro: same forced mtime_ns, same size,
#     different members);
#   · the mtime reads the WAL SIDECAR too — a same-process sync
#     committing through WAL leaves the main file's stamp untouched
#     until checkpoint, so the .66 memo served pre-sync members over
#     fresh data (openai's finding; the wal_aware_mtime_ns house
#     idiom every walk signature already rides);
#   · EXTERNAL MODE keys on the SERVER's own sync stamp instead —
#     the local file is not what rank_history reads there (the
#     _src_walk_signature house pattern: file twin in file mode,
#     MAX(synced_at) in external mode, a 3s TTL window per the .64
#     z.ai P3-4 lesson).
_IDX_MEMBERSHIP_MEMO: dict[str, tuple[
    tuple, bool, list[str], frozenset[str], frozenset[str]]] = {}
# (stamp time, resolved root, sig) — the TTL window is ROOT-SCOPED:
# a settings-pane root switch inside the window recomputes (the
# path leg must always answer fresh, the 3s window only saves the
# per-render stat/connection rounds inside ONE root)
_IDX_SIG_MEMO: tuple[float, str, tuple | None] = (0.0, "", None)


def _idx_memo_sig() -> tuple | None:
    """The membership memo's own change signal — (resolved path,
    WAL-aware mtime, size, [external] server synced_at).

    [1.0.0.68] THE EXTERNAL BRANCH RIDES FIRST (openai's P2 on the
    .67): the .67 stat'ed the LOCAL file before checking the mode —
    on an external-only box (no local index.db) getsize() raised and
    the whole sig answered None, so the server-stamp branch NEVER ran
    and _idx_membership could never memoize (every render re-paid the
    six rank_history reads). External mode now keys on (resolved
    root, server MAX(synced_at)) without touching the local file;
    file mode keeps the (mtime, size) stamps as always."""
    import os as _os
    import time as _time
    global _IDX_SIG_MEMO
    try:
        from pathlib import Path as _Path
        from data_sources.b3.index.catalog import db_path as _idx_db
        p = _idx_db()
        _root = str(_Path(p).resolve())
    except Exception:
        return None
    now = _time.monotonic()
    _t, _r, _s = _IDX_SIG_MEMO
    if _s is not None and _r == _root and now - _t < 3.0:
        return _s
    sig: tuple | None
    if _os.environ.get(
            "WEBUI_DB_SOURCE", "").strip().lower() == "external":
        # the local stamp is stale by construction here — the
        # server's own newest synced_at owns the story (and the local
        # file may not exist at all: never stat it in this mode)
        try:
            from data_sources.b3.index.catalog import connect \
                as _idx_conn
            c = _idx_conn(read_only=True)
            try:
                row = c.execute(
                    "SELECT MAX(synced_at) AS m FROM sync_state"
                ).fetchone()
                sig = (_root, "srv", str(
                    row["m"] if row is not None else ""))
            finally:
                c.close()
        except Exception:
            sig = (_root, "srv", "")
    else:
        try:
            try:
                from data_sources._base.catalog import wal_aware_mtime_ns
                mtime = wal_aware_mtime_ns(p)
            except Exception:
                mtime = _os.path.getmtime(p)
            sig = (_root, mtime, _os.path.getsize(p), None)
        except Exception:
            sig = None
    _IDX_SIG_MEMO = (now, _root, sig)
    return sig


def _idx_membership(code: str) -> tuple[bool, list[str],
                                        frozenset[str], frozenset[str]]:
    """One index's (ok, dates, last-snapshot members, previous-snapshot
    members) — the exact read the Alocação's rows + changes columns
    own, memoized on the index DB's own change signal."""
    sig = _idx_memo_sig()
    hit = _IDX_MEMBERSHIP_MEMO.get(code)
    if hit is not None and hit[0] == sig:
        return hit[1], hit[2], hit[3], hit[4]
    from data_sources.b3.index.query_engine import rank_history
    hist = rank_history(code, days=120)
    if hist.get("status") != "ok":
        # only a STAMPED file memoizes (a missing/unreadable DB stays
        # uncached — the connect fails fast, the next render retries)
        if sig is not None:
            _IDX_MEMBERSHIP_MEMO[code] = (
                sig, False, [], frozenset(), frozenset())
        return False, [], frozenset(), frozenset()
    dates = list(hist.get("dates") or [])
    rows = hist.get("rows") or []
    members: set[str] = set()
    prev: set[str] = set()
    if dates:
        for row in rows:
            if row.get("snap_date") == dates[-1]:
                members.add(str(row.get("ticker") or ""))
        if len(dates) >= 2:
            for row in rows:
                if row.get("snap_date") == dates[-2]:
                    prev.add(str(row.get("ticker") or ""))
    out = (True, dates, frozenset(members), frozenset(prev))
    if sig is not None:
        # the returned sets are frozen — the memo's own stay immutable
        _IDX_MEMBERSHIP_MEMO[code] = (sig, *out)
    return out


# ── allocation & concentration (roadmap 6) ───────────────────────────────────

def allocation_report(scope: str) -> dict[str, Any]:
    """The 🥧 Alocação view: per-setor / per-ticker weights + HHI."""
    svc = portfolio_service()
    snap = svc._snapshot()
    accounts = _scope_accounts(snap, scope)
    if not snap["users"]:
        return {"ok": True, "empty": "no_users"}
    if not accounts:
        return {"ok": True, "empty": "no_accounts"}
    account_ids = {a["id"] for a in accounts}
    txs = [t for t in snap["txs"] if t.get("account_id") in account_ids]
    if not txs:
        return {"ok": True, "empty": "no_txs"}

    merged: dict[str, dict[str, Any]] = {}
    for acc in accounts:
        acc_txs = [t for t in txs if t.get("account_id") == acc["id"]]
        if not acc_txs:
            continue
        raw = svc._replay_for(acc["id"], acc_txs, rev=snap["rev"])[0]
        for tk, p in raw.items():
            # [v2.0.13] has_long/has_short per ticker (deepseek 2): a
            # consolidated ticker held LONG in one account and SHORT in
            # another has no honest net PM — the positions table's own
            # documented rule ("consolidated scopes with a long AND a
            # short leg show PM/Lucro % as '—'") now reaches this
            # derived table too (the old cost merge summed the short's
            # NEGATIVE cost into the long base and showed a net Lucro
            # the Positions table refused to show).
            m = merged.setdefault(tk, {"qty": 0.0, "cost": 0.0,
                                       "has_long": False, "has_short": False})
            m["qty"] += p["qty"]
            m["cost"] += p["qty"] * p["pm"]
            if p["qty"] > 1e-9:
                m["has_long"] = True
            elif p["qty"] < -1e-9:
                m["has_short"] = True
    held = [tk for tk, m in merged.items() if abs(m["qty"]) > 1e-9]
    if not held:
        return {"ok": True, "empty": "no_txs"}

    svc._refresh_quotes(set(held))
    quotes_ok = bool(svc._quotes_ok)

    # LONG market values drive the weights; shorts sum separately.
    # [v2.0.17] openai 1 — a SIGNED per-ticker market value rides the
    # TABLE too: the long-only ``values`` dict fed ticker_rows, so a
    # PURE SHORT (qty < 0, no long leg) never reached the pure_leg
    # cost/Lucro logic below — the KPI said "Exposição short R$ …"
    # while the table had no row for the shorted ticker. The table now
    # shows every held ticker (signed value; weight only for longs);
    # the donuts and the weights stay long-only.
    values: dict[str, float] = {}
    market: dict[str, float] = {}
    missing: list[str] = []
    short_value = 0.0
    for tk in sorted(held):
        q = svc._quote(tk)
        px = q.get("close") if q else None
        if px is None:
            missing.append(tk)
            continue
        v = px * merged[tk]["qty"]
        market[tk] = v
        if v > 0:
            values[tk] = v
        elif v < 0:
            short_value += -v
    total_long = math.fsum(values.values())
    complete = quotes_ok and not missing
    by_sector: dict[str, dict[str, Any]] = {}
    for tk, v in values.items():
        meta = snap["tickers"].get(tk) or {}
        sector = meta.get("sector") or "Sem setor"
        s = by_sector.setdefault(sector, {"value": 0.0, "tickers": []})
        s["value"] += v
        s["tickers"].append(tk)
    sector_rows = []
    for sector, s in sorted(by_sector.items(),
                            key=lambda kv: -kv[1]["value"]):
        w = s["value"] / total_long if total_long > 1e-9 else None
        sector_rows.append({
            "sector": sector,
            "value": round(s["value"], 2),
            "value_br": _brl(s["value"]),
            "weight": w,
            "weight_br": _pct_br(w),
            "tickers": sorted(s["tickers"]),
            "count": len(s["tickers"]),
        })

    ticker_rows = []
    # [v2.0.17] openai 1 — the table walks the SIGNED market map (all
    # held tickers), longs first (value desc) then shorts (exposure
    # desc); the weight stays a LONG-only read (a short reads "—" —
    # the weights don't net a negative book into the donut math).
    for tk, v in sorted(market.items(),
                        key=lambda kv: (kv[1] <= 0, -abs(kv[1]))):
        meta = snap["tickers"].get(tk) or {}
        w = (v / total_long
             if v > 0 and total_long > 1e-9 else None)
        q = svc._quote(tk)
        # [v2.0.13] The mixed-leg rule (see the merge above): cost and
        # Lucro read "—" when the consolidated book holds the ticker
        # BOTH long and short across accounts (the Positions table's
        # own rule — one decision, both surfaces).
        # [v2.0.15] qwen 3 — a PURE SHORT (qty < 0, no long leg) reads
        # its cost/Lucro now too: the old `qty > 0` twin blanked the
        # short-only book while the Positions table showed the same
        # numbers (value − cost is the per-leg profit either way);
        # only the genuinely MIXED leg stays "—".
        mixed_leg = merged[tk]["has_long"] and merged[tk]["has_short"]
        pure_leg = (abs(merged[tk]["qty"]) > 1e-9) and not mixed_leg
        ticker_rows.append({
            "ticker": tk,
            "name": meta.get("name") or (q.get("name") if q else "") or tk,
            "sector": meta.get("sector") or "Sem setor",
            "value": round(v, 2),
            "value_br": _brl(v),
            "weight": w,
            "weight_br": _pct_br(w),
            "cost_br": _brl(merged[tk]["cost"]) if pure_leg else None,
            # [v2.0.18] mistral I-O2 — the SIGNED Lucro (positive green /
            # negative red; the unsigned positive used to fall into the
            # client's warning-yellow else branch, and a LOSING short
            # read red while a WINNING one read yellow).
            "profit_br": (_p_signed_brl(v - merged[tk]["cost"])
                           if pure_leg else None),
            # [v2.1.8] the RAW floats ride the row too (the 🥧 sector
            # drill-down re-derives the filtered KPIs client-side from
            # them — the BR strings stay for the table cells).
            "cost": (merged[tk]["cost"] if pure_leg else None),
            "profit": ((v - merged[tk]["cost"])
                        if pure_leg else None),
        })

    # HHI over the long weights (Σ w², w as 0-1 fractions → ×10.000
    # reads like the antitrust scale).
    hhi = None
    top_w = None
    top3 = None
    if total_long > 1e-9 and not missing:
        ws = [v / total_long for v in values.values()]
        hhi = math.fsum(w * w for w in ws) * 10_000.0
        ws_sorted = sorted(ws, reverse=True)
        top_w = ws_sorted[0]
        top3 = math.fsum(ws_sorted[:3])

    def _conc_label(h: float | None) -> str:
        if h is None:
            return "—"
        if h >= 5_000:
            return "muito concentrada"
        if h >= 2_500:
            return "concentrada"
        if h >= 1_500:
            return "moderada"
        return "diversificada"

    kpis = [
        {"label": "Patrimônio long", "value": _brl(total_long) if complete
         else "—", "tooltip": "Soma dos valores de mercado das posições "
         "compradas (os shorts ficam na linha de exposição)."},
        {"label": "Exposição short", "value": _brl(short_value)
         if complete and short_value > 0 else
         ("R$ 0,00" if complete else "—"),
         "tooltip": "Soma dos valores absolutos das posições vendidas a "
                    "descoberto."},
        {"label": "HHI", "value": fmt_num(hhi, decimals=0) if hhi is not None
         else "—", "tooltip": "Índice de concentração Herfindahl-"
         "Hirschman sobre os pesos long (10.000 = um ativo só; abaixo de "
         "1.500 = diversificada). Carteira " + _conc_label(hhi) + "."},
        {"label": "Maior posição",
         "value": _pct_br(top_w) if top_w is not None else "—",
         "tooltip": "Peso do maior ativo no patrimônio long."},
        {"label": "Top 3",
         "value": _pct_br(top3) if top3 is not None else "—",
         "tooltip": "Peso somado dos 3 maiores ativos."},
    ]
    # [v2.1.14] qwen v2.1.13 review D — THE MIXED BOOK'S OTHER TWO
    # BASES, beside the short line. The donut and the table weights
    # divide by ``total_long`` (the long-only base — a short has no
    # "allocation", it's a bet against), which is the right math but
    # an UNLABELED axis on a long+short book: "33% VALE3" reads over
    # a base the equity-vs-exposure questions don't use. The two reads
    # the donut can't show ride right after the short exposure so the
    # gross (|long|+|short| — the leverage read) and the net equity
    # (long−short — the account's actual worth) sit BESIDE the long
    # base, not inside it (the weights themselves stay untouched —
    # they're correct on the long base, and ``donut_basis`` below
    # names it). A long-only book renders exactly as before (no noise
    # KPIs for an axis that doesn't exist there).
    if short_value > 1e-9:
        _gross = total_long + short_value
        _net = total_long - short_value
        kpis[2:2] = [
            {"label": "Exposição bruta",
             "value": _brl(_gross) if complete else "—",
             "tooltip": "Soma de |posições compradas| + |posições "
                        "vendidas a descoberto| — a base de EXPOSIÇÃO "
                        "(gross), não de patrimônio."},
            {"label": "Patrimônio líquido",
             "value": _brl(_net) if complete else "—",
             "tooltip": "Long − short — a base de patrimônio (equity). "
                        "Os pesos da tabela e do gráfico usam a base "
                        "LONG, não esta."},
        ]

    # [v2.0.12] The 🎯 Por ativo doughnut (the user's ask: "🏭 Por setor
    # nas its donut chart — create similar to 🎯 Por ativo"): EVERY
    # section now owns a labeled ring. A wide book paints a hair-thin
    # rainbow nobody reads, so the ring caps at the 15 biggest tickers
    # and aggregates the tail into ONE "Outros (N)" slice.
    _MAX_SLICES = 15
    # [v2.0.17] the ring stays LONG-only (openai 1): the table's new
    # short rows never paint a slice — a doughnut of negative values
    # paints nothing; the short exposure reads in its own KPI line
    # (and in the table's signed Valor column).
    long_rows = [r for r in ticker_rows if r["value"] > 0]
    top_rows = long_rows[:_MAX_SLICES]
    if len(long_rows) > _MAX_SLICES:
        rest = long_rows[_MAX_SLICES:]
        top_labels = ([r["ticker"] for r in top_rows]
                      + [f"Outros ({len(rest)})"])
        top_data = ([round(r["value"], 2) for r in top_rows]
                    + [round(sum(r["value"] for r in rest), 2)])
        # [v2.0.13] the Outros slice's own tooltip (mistral D-S2): the
        # aggregated tail tickers ride the payload so the ring names
        # its own contents (the by-ticker table beside it already
        # lists them — the tooltip saves the cross-reference on a
        # wide book).
        outros_tickers = [r["ticker"] for r in rest]
    else:
        top_labels = [r["ticker"] for r in top_rows]
        top_data = [round(r["value"], 2) for r in top_rows]
        outros_tickers = []

    # ── [v2.1.4] LIQUIDEZ / PRAZO DE SAÍDA (the roadmap item: "each
    # position's value as a % of the 20/60-day average traded value,
    # with estimated liquidation days at 5/10/20% participation — the
    # thin-B3-name exit risk the weights never show"). One cotahist
    # connection walks every LONG ticker: the à-vista daily FINANCIAL
    # volume (R$ — lote padrão + the fracionário twin: symbol +
    # symbol+'F', market_type 10/20; [v2.1.5] openai 2 hardening: 70
    # (leilão) left the set — a single big auction print could inflate
    # the average) over the last 20 and 60 MARKET SESSIONS.
    # [v2.1.5] claude 2 — THE SESSION-BASED AVERAGE: the old
    # per-ticker "last N sessions WITH volume" average divided by the
    # days the ticker itself traded — a paper that prints on 1 day in
    # 5 read an average 5× too high exactly on the thin names the
    # table exists for. The window is now the MARKET's sessions (the
    # calendar from cotahist's own dates): zero-volume days count as
    # ZERO, and the row discloses "negociou em X de N pregões".
    # (deepseek 1 + minimax F2 claimed the volume column was a share
    # COUNT — verified against the real DB it is FINANCIAL R$ on both
    # markets (volume/contracts ≈ price), so the position-value ÷
    # volume ratio stays dimensionally right; their "proofs" seeded
    # fake volume-as-shares fixtures.)
    liq_rows: list[dict[str, Any]] = []
    liq_note = ""
    try:
        from data_sources.b3.cotahist.catalog import connect as _cot_connect
        _lc = _cot_connect(read_only=True)
        try:
            # the market session calendar — the last ~65 sessions from
            # the table's own distinct dates (idx_cotahist_refdate
            # range scan over the recent window only).
            _dates = [r[0] for r in _lc.execute(
                "SELECT DISTINCT refdate FROM cotahist"
                " WHERE refdate >= date((SELECT MAX(refdate) FROM"
                "  cotahist), '-100 days')"
                " ORDER BY refdate DESC LIMIT 60").fetchall()]
            _n20 = min(20, len(_dates))
            _n60 = min(60, len(_dates))
            _cut20 = _dates[_n20 - 1] if _n20 else ""
            _cut60 = _dates[_n60 - 1] if _n60 else ""
            # [1.0.0.52] THE EXTERNAL-DB ROUND — ONE BATCHED READ (the
            # audit's #4: this loop ran TWO cotahist aggregates per
            # LONG ticker on the render path — a 30-name book paid 60
            # sequential round trips against the 19.9M-row server table
            # per Alocação view). ONE (symbol, refdate)-grouped query
            # fetches every ticker's whole 60-session window in a
            # single round trip; the per-window sums and the
            # DISTINCT-date traded counts fold in Python over the SAME
            # rows (the twin symbols tk + tkF share their date keys —
            # the combined-distinct-dates semantics is preserved
            # exactly: a date where BOTH print counts once, the same
            # COUNT(DISTINCT …) over symbol IN (tk, tkF) answered).
            _by_date: dict[str, dict[str, float]] = {}
            if _cut60 and _n60 > 0 and values:
                _syms: list[str] = []
                for _tk in sorted(values):
                    _syms.append(_tk)
                    _syms.append(_tk + "F")
                _ph = ", ".join(["?"] * len(_syms))
                # [v2.1.6] openai 8 + mistral 7 ride unchanged: the
                # DIR/REC exclusion (a right's volume inflates the
                # average and its dates inflate "negociou em N de M")
                # and market_type 10/20 (the à-vista financial volume:
                # lote padrão + the fracionário twin).
                for _r in _lc.execute(
                    f"SELECT symbol, refdate, SUM(volume) FROM cotahist"
                    f" WHERE symbol IN ({_ph})"
                    "   AND market_type IN (10, 20)"
                    "   AND refdate >= ?"
                    "   AND (spec_code IS NULL OR"
                    "        UPPER(TRIM(spec_code))"
                    "        NOT LIKE 'DIR/REC%')"
                    " GROUP BY symbol, refdate",
                        (*_syms, _cut60)).fetchall():
                    _by_date.setdefault(str(_r[0]), {})[str(_r[1])] = \
                        float(_r[2] or 0.0)
            for tk in sorted(values):
                v = values[tk]
                # the twin symbols' date keys MERGE — one calendar per
                # underlying, the same combined read the per-ticker
                # query owned
                _cal: dict[str, float] = dict(
                    _by_date.get(tk) or {})
                for _d, _vol in (_by_date.get(tk + "F") or {}).items():
                    _cal[_d] = _cal.get(_d, 0.0) + _vol
                _avgs = {}
                _traded = {}
                for _win, _n, _cut in (("20", _n20, _cut20),
                                       ("60", _n60, _cut60)):
                    if not _cut or _n <= 0:
                        _avgs[_win] = None
                        _traded[_win] = None
                        continue
                    _sum = sum(_vol for _d, _vol in _cal.items()
                               if _d >= _cut)
                    # only VOLUME>0 rows count as traded sessions (a
                    # zero-volume leilão print is a session the paper
                    # didn't trade — the average already reads it as
                    # zero); the session-based average: the window's
                    # whole financial volume ÷ the MARKET's session
                    # count (zero-volume days read as zero, not
                    # skipped).
                    _avgs[_win] = (_sum / _n if _sum else None)
                    _traded[_win] = sum(
                        1 for _d, _vol in _cal.items()
                        if _d >= _cut and _vol > 0)
                vol20 = _avgs.get("20")
                vol60 = _avgs.get("60")
                pct20 = (v / vol20) if vol20 else None
                pct60 = (v / vol60) if vol60 else None
                days = None
                if vol20:
                    days = {p: (v / (vol20 * p / 100.0))
                            for p in (5, 10, 20)}
                liq_rows.append({
                    "ticker": tk,
                    "value_br": _brl(v),
                    "vol20_br": _vol_br(vol20),
                    "vol60_br": _vol_br(vol60),
                    # claude 2 — the honest liquidity disclosure:
                    # how many of the window's sessions the paper
                    # actually printed on.
                    "traded20": (_traded.get("20")
                                 if _traded.get("20") is not None else None),
                    "traded20_br": (f"{_traded.get('20')} de "
                                   f"{_n20} pregões"
                                   if _traded.get("20") is not None
                                   else "—"),
                    "pct20_br": _pct_br(pct20),
                    "pct60_br": _pct_br(pct60),
                    "days5_br": (f"{days[5]:.1f}".replace(".", ",")
                                 if days else "—"),
                    "days10_br": (f"{days[10]:.1f}".replace(".", ",")
                                  if days else "—"),
                    "days20_br": (f"{days[20]:.1f}".replace(".", ",")
                                  if days else "—"),
                    "days10": (days[10] if days else None),
                    # the thin-name flag: the position is MORE than a
                    # full day of traded volume — the exit risk read.
                    "thin": bool(pct20 is not None and pct20 > 1.0),
                    "no_volume": vol20 is None,
                })
        finally:
            _lc.close()
        liq_rows.sort(key=lambda r: -(r.get("days10") or 0))
    except FileNotFoundError:
        liq_rows = []
        liq_note = ("Sem cotahist — sincronize a fonte para o prazo de "
                    "saída.")
    except Exception:
        liq_rows = []
        liq_note = ("Volume indisponível — o prazo de saída precisa da "
                    "fonte cotahist sincronizada.")
    worst = next((r for r in liq_rows
                  if r.get("days10") is not None), None)
    thin_count = sum(1 for r in liq_rows if r.get("thin"))
    if liq_rows and worst:
        kpis.append({
            "label": "Prazo de saída (10%)",
            "value": worst["days10_br"] + "d",
            "tooltip": "A posição que MAIS dias leva para sair vendendo "
                       "até 10% do volume financeiro médio diário (20 "
                       "pregões do mercado) — "
                       + worst["ticker"] + ". O peso na carteira não "
                       "mostra este risco: um papel fino pode levar "
                       "dias para sair sem esmagar o preço."
                       + (f" {thin_count} posição(ões) acima de 1 dia "
                          "de volume." if thin_count else ""),
        })

    # [v2.1.15.1] THE 🎯 META PLANNER IS RETIRED (the user's call:
    # "i actually didnt like this meta feature at all, we can retry to
    # add in another way someother day") — the whole target-allocation
    # read is gone from the payload (the Alocação pane keeps the
    # sector/ativo/liquidez views).

    # [v2.2.0.2] B3 INDEX EXPOSURE (roadmap, registered v2.1.15.9 —
    # "am I really diversified?"): how much of the book rides each
    # index, the holdings SHARED across indices, the unindexed rest,
    # and the membership changes between the two most recent
    # snapshots (rank_history carries them). Long-value based — the
    # same base the donuts wear.
    # [v2.2.0.3] openai F1/F3 + minimax #2 + mistral F2 — HONEST
    # degradation: rank_history returns {"status": "not_found"} (no
    # exception) when the index DB has nothing inside the 120-day
    # window — never-synced, partial or stale. The v2.2.0.2 read took
    # empty membership as FACT and told an IBOV-heavy book it was
    # "100,0% fora dos índices". Now: an index that cannot answer
    # renders as unavailable (no 0,0% row), the shared/unindexed
    # split only runs when BOTH sources answered, and unknown
    # holdings never join the unindexed set. Percentages ride the
    # COMPLETE long book only (a missing quote shrinks the base — the
    # old partial read overstate index exposure as "% do livro").
    # [1.0.0.65] EVERY INDEX THE CATALOG ACTIVATES (the user's ask:
    # "tickers on out portifolio should list the ones included in
    # this new index also from DRX IFIX IDIV … as well, not just ibov
    # and small. all indexes we add here should include into the
    # alocacao") — the hard-coded IBOV/SMLL pair is gone: the rows
    # ride data_sources.b3.index.catalog.ACTIVE_INDICES (today
    # IBOV · SMLL · BDRX · IFIX · IDIV · ITAG), so activating the
    # next index in the catalog feeds THIS table with no per-page
    # edit. The shared read widens to "in MAIS DE UM índice" and the
    # unindexed split still requires EVERY index to have answered
    # (the v2.2.0.3 honesty rule — an index the source cannot answer
    # must not shove its members into "fora dos índices").
    indices_read: dict[str, Any] | None = None
    try:
        from data_sources.b3.index.catalog import ACTIVE_INDICES
        # the rows' own display labels (the catalog's names are the
        # registry's display strings — these are the table's short,
        # user-facing ones; an unknown future code rides its own code)
        _IDX_LABELS = {"IBOV": "Ibovespa", "SMLL": "SMLL (small caps)",
                       "BDRX": "BDRX (BDRs)", "IFIX": "IFIX (FIIs)",
                       "IDIV": "IDIV (dividendos)",
                       "ITAG": "ITAG (tag along)"}
        idx_data: dict[str, dict] = {}
        for code in ACTIVE_INDICES:
            ok, dates, members, prev_members = _idx_membership(code)
            if not ok:
                idx_data[code] = {
                    "label": _IDX_LABELS.get(code, code), "ok": False,
                    "members": set(), "prev_members": set(),
                    "tickers": [], "value": None, "pct": None,
                    "entered": [], "left": [], "snap": None}
                continue
            in_idx = {tk: values[tk] for tk in values
                      if tk in members and values[tk] > 0}
            idx_value = math.fsum(in_idx.values())
            idx_data[code] = {
                "label": _IDX_LABELS.get(code, code), "ok": True,
                "members": members,
                "prev_members": prev_members,
                "tickers": sorted(in_idx),
                "value": idx_value,
                "pct": (idx_value / total_long * 100.0
                        if total_long > 1e-9 else None),
                "entered": sorted((members - prev_members)
                                  & set(values)) if prev_members else [],
                "left": sorted((prev_members - members)
                              & set(values)) if prev_members else [],
                "snap": dates[-1] if dates else None,
            }
        if idx_data:
            ok_data = {k: d for k, d in idx_data.items() if d.get("ok")}
            all_ok = bool(ok_data) and len(ok_data) == len(idx_data)
            shared: dict[str, float] = {}
            unindexed: dict[str, float] = {}
            if len(ok_data) >= 2:
                # in MORE THAN ONE of the answered indexes (IBOV∩SMLL
                # was the .02 pair; any pair rides now)
                counts: dict[str, int] = {}
                for d in ok_data.values():
                    for tk in d["members"]:
                        counts[tk] = counts.get(tk, 0) + 1
                shared = {tk: values[tk] for tk, n in counts.items()
                          if n > 1 and values.get(tk, 0) > 0}
            if all_ok:
                any_idx: set[str] = set()
                for d in ok_data.values():
                    any_idx |= d["members"]
                unindexed = {tk: values[tk] for tk in values
                             if tk not in any_idx and values[tk] > 0}
            indices_read = {
                "rows": [
                    {"index": d["label"],
                     "disponivel": d.get("ok", True),
                     "tickers_br": (", ".join(d["tickers"]) or "—")
                     if d.get("ok") else "—",
                     "value_br": _brl(d["value"]) if d.get("ok") else None,
                     "pct_br": _pct_br(d["pct"] / 100.0)
                     if d.get("ok") and d["pct"] is not None else None,
                     "changes": ([("+" + t) for t in d["entered"]]
                                 + [("-" + t) for t in d["left"]])}
                    for d in idx_data.values()],
                "shared": ({"tickers": sorted(shared),
                            "value_br": _brl(math.fsum(shared.values()))}
                           if len(ok_data) >= 2 else None),
                "unindexed": ({"tickers": sorted(unindexed),
                               "value_br": _brl(
                                   math.fsum(unindexed.values())),
                               "pct_br": _pct_br(
                                   math.fsum(unindexed.values()) / total_long
                               ) if total_long > 1e-9 else None}
                              if all_ok and unindexed else None),
                "partial_base": not complete,
            }
    except Exception:
        indices_read = None

    payload: dict[str, Any] = {
        "ok": True,
        "empty": None,
        "kpis": kpis,
        "by_sector": sector_rows,
        "by_ticker": ticker_rows,
        # [v2.2.0.2] the indices read (None when the b3-index source
        # cannot answer — the pane omits the section)
        "indices": indices_read,
        # [v2.1.4] the liquidity table's own rows (sorted by the exit
        # days at 10% participation — the thinnest names first).
        "liquidity": {"rows": liq_rows, "note": liq_note},
        "concentration": _conc_label(hhi),
        "chart": {
            # doughnut over the sector weights (the client mounts it
            # with the vendored Chart.js — same pattern as the Índices
            # composition rings).
            "labels": [r["sector"] for r in sector_rows],
            "data": [round(r["value"], 2) for r in sector_rows],
        },
        "chart_ticker": {
            # [v2.0.12] the per-ticker twin — the same doughnut shape
            # over the asset weights (top 15 + the "Outros" tail).
            "labels": top_labels,
            "data": top_data,
            # [v2.0.13] the tail's tickers (the Outros tooltip).
            "other_tickers": outros_tickers,
        },
    }
    # [v2.0.13] A short-only book paints two EMPTY rings (deepseek 1):
    # ``held`` is non-empty (the short qty ≠ 0 passes the gate) but
    # ``values`` is long-only — the KPIs say "Exposição short R$ …"
    # while the two donuts stay blank with no word. The note names
    # the reason ([v2.0.17] the by-ativo table DOES show the short
    # rows now — signed Valor, no weight — the rings are what stay
    # empty).
    if total_long <= 1e-9 and short_value > 0:
        payload["short_note"] = ("Sem posições compradas — os donuts "
                                 "ficam vazios (o book é só short; a "
                                 "exposição vendida lê no KPI acima e "
                                 "nas linhas de Valor negativo da "
                                 "tabela 🎯 Por ativo).")
    # [v2.1.14] qwen v2.1.13 review D — the donut's OWN basis line. A
    # mixed book's slice percents are LONG-base numbers; the one-line
    # disclosure names the base and carries both alternative reads so
    # an equity-vs-exposure question has its number beside the ring
    # (the ring itself never changes basis — a short paints no slice).
    # Absent on a long-only book: there the long base IS the whole
    # book and the line would be noise (backward compatible — the
    # key simply doesn't exist).
    if short_value > 1e-9:
        payload["donut_basis"] = (
            "Base dos pesos: patrimônio long (só posições compradas) · "
            "Exposição bruta (|long| + |short|): "
            + _brl(total_long + short_value)
            + " · Patrimônio líquido: "
            + _brl(total_long - short_value))
    if not quotes_ok:
        payload["quotes_note"] = ("Cotações indisponíveis — sincronize a "
                                  "fonte cotahist na página Sincronização.")
    elif missing:
        payload["quotes_note"] = ("Sem cotação para " + ", ".join(missing)
                                  + " — os pesos excluem esses ativos.")
    return payload


# ── what-if simulator (roadmap 6) ────────────────────────────────────────────

def simulate(scope: str, trades: list[dict]) -> dict[str, Any]:
    """Hypothetical trades over the current book — NOTHING is written.

    Body trades: [{ticker, type: sell|buy, quantity, price}] (fees 0 —
    the simulator is a direction check, not a nota). Sells realize
    against the scope's live PM (the engine's formula, feeless), buys
    blend into it; the traded ticker's after-value uses the SIM price.
    """
    svc = portfolio_service()
    snap = svc._snapshot()
    accounts = _scope_accounts(snap, scope)
    if not accounts:
        return {"ok": False, "_error": "Nenhuma conta no escopo.",
                "status": 400}
    account_ids = {a["id"] for a in accounts}
    txs = [t for t in snap["txs"] if t.get("account_id") in account_ids]
    if not txs:
        return {"ok": False, "_error": "Sem transações para simular.",
                "status": 400}

    # Validate + normalize the trades.
    # [v2.2.0.12] THE PRICE IS OPTIONAL (the user's ask: "if we dont set
    # price it will keep calculating from current live prices (with
    # fallback if needed)") — an empty/missing price rides None here and
    # is resolved from the CURRENT quote AFTER the refresh below (live
    # first, the last synced close as the fallback — svc._quote's own
    # overlay chain); every run reads the freshest price, so a standing
    # simulation follows the market until the user pins a price.
    clean: list[dict[str, Any]] = []
    for i, t in enumerate(trades or []):
        tk = str(t.get("ticker") or "").strip().upper()
        ttype = str(t.get("type") or "").strip().lower()
        try:
            q = float(t.get("quantity") or 0)
        except (TypeError, ValueError):
            q = 0.0
        raw_p = t.get("price")
        if raw_p is None or raw_p == "":
            p = None            # auto — the current quote at run time
        else:
            try:
                p = float(raw_p)
            except (TypeError, ValueError):
                p = -1.0        # invalid — caught by the gate below
        if ttype not in ("buy", "sell") or q <= 0 or p is not None and p < 0 or not tk:
            return {"ok": False,
                    "_error": f"Simulação Nº{i + 1} inválida — informe "
                              "ticker, tipo (compra/venda), quantidade > 0 "
                              "e preço ≥ 0 (ou vazio para a cotação atual).",
                    "status": 400}
        clean.append({"ticker": tk, "type": ttype, "qty": q, "price": p})
    if not clean:
        return {"ok": False, "_error": "Informe ao menos uma operação "
                                       "simulada.", "status": 400}

    # Scope-merged positions per ticker.
    merged: dict[str, dict[str, float]] = {}
    for acc in accounts:
        acc_txs = [t for t in txs if t.get("account_id") == acc["id"]]
        if not acc_txs:
            continue
        raw = svc._replay_for(acc["id"], acc_txs, rev=snap["rev"])[0]
        for tk, pos in raw.items():
            m = merged.setdefault(tk, {"qty": 0.0, "cost": 0.0,
                                       "realized": 0.0})
            m["qty"] += pos["qty"]
            m["cost"] += pos["qty"] * pos["pm"]
            m["realized"] += pos["realized"]

    all_tickers = set(merged) | {t["ticker"] for t in clean}
    svc._refresh_quotes(all_tickers)
    quotes_ok = bool(svc._quotes_ok)

    # [v2.2.0.12] RESOLVE THE AUTO PRICES — every trade whose price rode
    # None (the empty field) reads the CURRENT quote now, AFTER the
    # refresh: the live overlay's close when the chain answered, the
    # last synced EOD close otherwise (the _quote overlay's own
    # fallback — "current live prices with fallback if needed"). A
    # ticker with NO read at all answers the honest error (the user
    # pins the price in that case).
    auto_priced: list[str] = []
    for t in clean:
        if t["price"] is not None:
            continue
        q = svc._quote(t["ticker"])
        px = q.get("close") if q else None
        if px is None:
            return {"ok": False,
                    "_error": "Sem cotação para " + t["ticker"] +
                              " — informe o preço na operação (ou "
                              "sincronize a fonte cotahist).",
                    "status": 400}
        t["price"] = float(px)
        auto_priced.append(t["ticker"])

    # [v2.2.0.13] openai P1 (the v2.2.0.12 review) — COMPLETENESS READS
    # THE ACTUAL MISSING PRICES, NOT THE AGGREGATE _quotes_ok FLAG: the
    # historical quote lookup can fail (its own source-health signal)
    # while the LIVE overlay still answers every held ticker — the old
    # blanket veto suppressed perfectly computable valuations whenever
    # the historical hop alone missed. A position with NO usable price
    # (neither live nor synced) is the one honest incomplete.
    def _book_value(sim_prices: dict[str, float]) -> tuple[float, bool]:
        total = 0.0
        complete = True
        for tk, m in merged.items():
            if abs(m["qty"]) < 1e-9:
                continue
            px = sim_prices.get(tk)
            if px is None:
                q = svc._quote(tk)
                px = q.get("close") if q else None
            if px is None:
                complete = False
                continue
            total += px * m["qty"]
        return total, complete

    sim_prices = {t["ticker"]: t["price"] for t in clean}
    before_value, before_complete = _book_value({})
    before_cost = math.fsum(m["cost"] for m in merged.values())
    before_realized = math.fsum(m["realized"] for m in merged.values())

    # Apply the simulated trades (scope-merged book — the same weighted-
    # PM semantics as positions()).
    # [v2.2.0.13] THE OPERATION VALUES + THE TOTALS (the user's ask:
    # "also show total of Δ Lucro realizado" + "i want the total of
    # values from buys and sells") — every trade row carries its own
    # qty × price value; the response carries the three footer totals
    # (Δ Lucro realizado + the buys' Σ value + the sells' Σ value).
    buys_total = 0.0
    sells_total = 0.0
    delta_total = 0.0
    per_ticker: list[dict[str, Any]] = []
    for t in clean:
        tk = t["ticker"]
        m = merged.setdefault(tk, {"qty": 0.0, "cost": 0.0,
                                   "realized": 0.0})
        before_m = dict(m)
        delta_realized = 0.0
        if t["type"] == "sell":
            if m["qty"] >= -1e-9:
                covered = min(t["qty"], m["qty"])
                delta_realized = covered * (t["price"] - (m["cost"] / m["qty"]
                                         if abs(m["qty"]) > 1e-9 else 0.0))
                m["qty"] -= t["qty"]
                if m["qty"] < -1e-9:
                    m["cost"] = m["qty"] * t["price"]   # short at the sim px
                else:
                    m["cost"] = m["qty"] * (before_m["cost"] /
                                            before_m["qty"]
                                            if abs(before_m["qty"]) > 1e-9
                                            else 0.0)
            else:
                old = -m["qty"]
                pm = abs(m["cost"] / m["qty"]) if old > 1e-9 else 0.0
                new_pm = (old * pm + t["qty"] * t["price"]) / (old + t["qty"])
                m["qty"] -= t["qty"]
                m["cost"] = m["qty"] * new_pm
                delta_realized = 0.0
        else:   # buy
            if m["qty"] >= -1e-9:
                total_cost = m["cost"] + t["qty"] * t["price"]
                m["qty"] += t["qty"]
                m["cost"] = total_cost
            else:
                covered = min(t["qty"], -m["qty"])
                excess = t["qty"] - covered
                pm = abs(m["cost"] / m["qty"]) if m["qty"] < -1e-9 else 0.0
                delta_realized = covered * (pm - t["price"])
                m["qty"] += t["qty"]
                if m["qty"] > 1e-9:
                    m["cost"] = m["qty"] * t["price"]
                else:
                    m["cost"] = m["qty"] * pm
        m["realized"] += delta_realized
        op_value = t["qty"] * t["price"]
        if t["type"] == "buy":
            buys_total += op_value
        else:
            sells_total += op_value
        delta_total += delta_realized
        per_ticker.append({
            "ticker": tk,
            "type": t["type"],
            "qty_br": fmt_num(t["qty"], decimals=0)
            if float(t["qty"]).is_integer() else
            fmt_num(t["qty"], decimals=2),
            "price_br": fmt_num(t["price"], decimals=2),
            # [v2.2.1.1] the price color scheme on Preço (the user's
            # ask: "add price color scheme to preço") — the price-range
            # palette dict the client renders as the solid chip.
            "price_color": _price_pill(t["price"]),
            # [v2.2.0.13] the operation's own R$ (qty × price — the
            # buys/sells footer reads these) + Δ Lucro realizado with
            # NO "+" prefix (the user's ask: "no need for + when
            # positive, but when negative use red font" — the client
            # paints the sign's own color).
            "value_br": _brl2(op_value),
            "delta_realized": round(delta_realized, 2),
            "delta_realized_br": _brl2(delta_realized),
            "qty_before": round(before_m["qty"], 4),
            "qty_after": round(m["qty"], 4),
            "qty_after_br": fmt_num(m["qty"], decimals=0)
            if float(m["qty"]).is_integer() else
            fmt_num(m["qty"], decimals=2),
        })

    after_value, after_complete = _book_value(sim_prices)
    after_cost = math.fsum(m["cost"] for m in merged.values())
    after_realized = math.fsum(m["realized"] for m in merged.values())
    complete = before_complete and after_complete

    def _kpi_row(label: str, before: str | None, after: str | None,
                 tooltip: str,
                 delta: float | None = None,
                 delta_ok: bool = True) -> dict[str, Any]:
        # [v2.2.0.13] THE DIFFERENCE LINE (the user's ask: "for
        # Patrimônio / Custo (PM) / Lucro não realizado / Lucro
        # realizado i want the difference it shows currently") — each
        # KPI keeps its before → after read AND carries the numeric
        # delta (after − before); the client paints the delta's own
        # color (green up / red down, no "+" prefix per the round's
        # own rule). delta=None means "no honest delta" (an
        # incomplete side renders — the client hides the line).
        row: dict[str, Any] = {"label": label, "before": before,
                               "after": after, "tooltip": tooltip}
        if delta is not None and delta_ok:
            row["delta"] = round(delta, 2)
            row["delta_br"] = _brl2(delta)
        return row

    # [v2.2.1.2] THE COMPLETENESS SPLIT (openai — the old read gated
    # the AFTER value on `complete = before_complete and
    # after_complete`, so a book whose BEFORE side was incomplete hid
    # an honestly computable AFTER value; each side wears its own flag
    # and only the DELTA requires both).
    kpis = [
        _kpi_row("Patrimônio", _brl(before_value) if before_complete else "—",
                 _brl(after_value) if after_complete else "—",
                 "Valor de mercado das posições — o ativo simulado usa o "
                 "preço da simulação.",
                 after_value - before_value,
                 before_complete and after_complete),
        _kpi_row("Custo (PM)", _brl(before_cost), _brl(after_cost),
                 "Quantidade × preço médio das posições abertas.",
                 after_cost - before_cost),
        _kpi_row("Lucro não realizado",
                 _brl(before_value - before_cost) if before_complete else "—",
                 _brl(after_value - after_cost) if after_complete else "—",
                 "Patrimônio − custo.",
                 (after_value - after_cost)
                 - (before_value - before_cost),
                 before_complete and after_complete),
        _kpi_row("Lucro realizado", _brl(before_realized),
                 _brl(after_realized),
                 "Vendas efetuadas acumuladas — a simulação adiciona o "
                 "resultado sobre o PM (sem taxas).",
                 after_realized - before_realized),
    ]
    notes = ["Simulação sem taxas — o resultado real depende da nota "
             "(corretagem, emolumentos, ISS).",
             "Nada foi gravado — a carteira só muda ao registrar a "
             "transação de verdade."]
    # [v2.2.0.12] the auto-priced read names itself (which trades read
    # the CURRENT quote — the standing simulation follows the market).
    if auto_priced:
        uniq = sorted(set(auto_priced))
        notes.append("Preço(s) de " + ", ".join(uniq) +
                     " lidos da cotação ATUAL no momento de simular "
                     "(ao vivo com fallback no último fechamento) — "
                     "deixe vazio para acompanhar o mercado, ou preencha "
                     "para fixar.")
        # [v2.2.0.13] the standing read (the user's ask: "as i didnt
        # set price, i want it to continue updating prices for the
        # ativos, so i can see when its on the point to make the
        # deals") — the response names the AUTO-PRICED tickers so the
        # client can re-run the simulation on its live cadence and
        # keep the numbers following the market.
        notes.append("🔄 Preço(s) automático(s) acompanham o mercado — "
                     "o painel atualiza a simulação sozinho.")
    if not complete:
        notes.append("⚠️ Sem cotação para algum ativo — os valores "
                     "parciais estão marcados com —.")

    return {
        "ok": True,
        "kpis": kpis,
        "trades": per_ticker,
        "notes": notes,
        # [v2.2.0.13] THE TOTALS (the user's asks: the Δ Lucro
        # realizado total + the buys/sells Σ) + the auto-priced ticker
        # set (the client's live-refresh contract reads it).
        "totals": {
            "delta_realized_br": _brl2(delta_total),
            "delta_realized": round(delta_total, 2),
            "buys_br": _brl2(buys_total),
            "sells_br": _brl2(sells_total),
            # [v2.2.1.2] THE COMPRAS − VENDAS READ (the user's ask:
            # "instead of Σ Δ Lucro realizado i want the difference
            # between compras e vendas") — the operations' own net flow.
            # [v2.2.2.5] THE DIRECTION FLIPS (the user's ask: "atm its
            # compras - vendas, i want vendas - compras"): the flow
            # reads Σ VENDAS − Σ COMPRAS now — the cash view (positivo =
            # saiu mais vendendo do que entrou comprando; negativo =
            # aporte líquido). The widget's Resultado hides when the
            # simulation doesn't carry BOTH sides (the client's gate).
            "flow_br": _brl2(sells_total - buys_total),
            "flow": round(sells_total - buys_total, 2),
        },
        "auto_tickers": sorted(set(auto_priced)),
        "complete": complete,
    }

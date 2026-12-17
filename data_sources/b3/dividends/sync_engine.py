"""data_sources/b3/dividends/sync_engine.py -- Sync B3 dividends for a ticker.

Per-ticker JSON API (not paginated). Downloads cash dividends, stock
dividends, and subscription rights for a single company.

Flow:
  1. Build base64 params from ticker (first 4 chars = issuing company)
  2. GET API → JSON with cashDividends, stockDividends, subscriptions
  3. Parse + normalize dates (DD/MM/YYYY → YYYY-MM-DD)
  4. DELETE old data for this ticker + INSERT new
  5. Record sync_state

[1.0.0.8] THE BULK REPAIR — the user's report ("[b3_div] takes forever,
it goes individually. we need to fix those dbs, they must populate with
data"): the per-issuer fetch (GetListedSupplementCompany answers ~0.6s
per issuing ROOT — PETR serves PETR3/PETR4/PETR11's history at once)
now rides 6 parallel workers behind sync_all, every DB write serializes
through the module-level _WRITE_LOCK (dividends.db rides journal=delete
until the launcher's WAL pass touches it — 6 unguarded writers would
"database is locked"), and the universe is the instruments catalog's
share-class roots (~2,045 issuing roots — the whole market) unioned with
the tracked tickers + BDRX: one pass populates the full dividend history
(~80k rows, parity with the old agent-era database). See sync_all's
docstring for the whole story; sync()'s own docstring carries the
write-serialization half.

[1.0.0.8-fix] THE EMPTY-PAYLOAD CLASSIFICATION — live-verified
2026-12-17: B3 currently answers HTTP 200 with the 2-byte body '""'
for every issuer (upstream degradation).

[1.0.0.9] THE HONEST SPLIT (openai P2 — "a known upstream outage can
produce an all-green bulk sync"): the degraded '""' body is its OWN
verdict now — sync() answers "degraded" (counted in its own bucket,
never as ok), while a valid empty LIST stays "empty" (a real
no-dividend answer, ok as ever). An all-degraded bulk run reports
status "partial" with the degraded count — never the old
"ok / 2,045 ok / 0 errors" while nothing landed. THE IDENTITY FIX
(openai P1 — the round's top finding) rides with it: the bulk pass
stores every event under its OWN share-class ticker (the event ISIN
resolved through the instruments catalog), so the canonical
`WHERE ticker = ?` reads finally see the root-fetched data.
"""

from __future__ import annotations

import base64
import json
import re
import sqlite3
import sys
import threading
from datetime import datetime
from typing import Any

import httpx

from core.tracer import tracer
from data_sources.b3.dividends.catalog import (
    API_BASE, connect, ensure_schema,
)

# [1.0.0.9] openai P1 — THE IDENTITY MAP: the bulk sync fetches per
# ISSUING ROOT (PETR serves PETR3/PETR4's history at once — the
# deduplication is the whole speed win), but the canonical readers
# query `WHERE ticker = ?` with the requested CLASS (PETR4): the
# root-stored rows were invisible to every company page (the review's
# top finding — the bulk pass "populated" the DB without populating
# the views it serves). The events themselves carry their own class
# identity — the ISIN (BRPETRACNPR6 IS PETR4) — and the instruments
# catalog carries ISIN→TckrSymb. ONE lazily-built map, and every
# stored row lands under its OWN class ticker: the fetch stays
# deduplicated, the reads stay exact, the data is visible.
_ISIN_TICKERS: dict[str, str] | None = None


def _isin_tickers() -> dict[str, str]:
    """ISIN → ticker (share-class) resolution — the instruments
    catalog's own (TckrSymb, ISIN) pairs, with cotahist's (symbol,
    isin) as the fallback when the catalog is not synced yet. Cached
    per process; an empty map (nothing synced) is an honest degrade —
    rows keep the issuer-root identity they were fetched under."""
    global _ISIN_TICKERS
    if _ISIN_TICKERS is not None:
        return _ISIN_TICKERS
    m: dict[str, str] = {}
    try:
        from data_sources.b3.api.catalog import connect as _ins_connect
        conn = _ins_connect("instruments", read_only=True)
        try:
            for r in conn.execute(
                "SELECT TckrSymb, ISIN FROM instruments "
                "WHERE ISIN IS NOT NULL AND ISIN != ''"
            ).fetchall():
                tk = (r[0] or "").strip().upper()
                isin = (r[1] or "").strip().upper()
                if tk and isin:
                    m.setdefault(isin, tk)   # first row wins — stable
        finally:
            conn.close()
    except Exception:
        pass
    if not m:
        try:
            from data_sources.b3.cotahist.catalog import \
                db_path as _cot_path
            cp = _cot_path()
            if cp.exists():
                conn = sqlite3.connect(f"file:{cp}?mode=ro", uri=True)
                try:
                    for sym, isin in conn.execute(
                        "SELECT symbol, MAX(isin) FROM cotahist "
                        "WHERE isin IS NOT NULL AND isin != '' "
                        "GROUP BY symbol").fetchall():
                        tk = (sym or "").strip().upper()
                        iv = (isin or "").strip().upper()
                        if tk and iv:
                            m.setdefault(iv, tk)
                finally:
                    conn.close()
        except Exception:
            pass
    _ISIN_TICKERS = m
    return m



# [1.0.0.8] The bulk run's write serialization — dividends.db rides
# journal=delete until the launcher's WAL pass touches it, and 6
# parallel workers writing unguarded would "database is locked"; the
# fetch (network) stays OUTSIDE the lock (that's the parallel win),
# every DB touch rides inside it.
_WRITE_LOCK = threading.Lock()


def _progress(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def sync(
    ticker: str = "",
    force: bool = False,
    trace_id: str = "",
) -> dict:
    """Download and store dividends data for a specific ticker.

    Args:
        ticker: Full ticker (e.g., "PETR4"). First 4 chars = issuing company.
        force: Re-download even if already synced.
        trace_id: Tracer ID.

    Returns:
        Dict with sync status + row counts per table.

    [1.0.0.8] THE WRITE SERIALIZATION — every DB touch rides the
    module-level _WRITE_LOCK: sync_all runs 6 workers in parallel and
    dividends.db rides journal=delete until the launcher's WAL pass
    touches it, so two unguarded writers would race each other into
    "database is locked". The FETCH (network) stays outside the lock —
    that is where the parallel win lives — so the connection is opened
    under the first lock block and may stay OPEN across the fetch (fine:
    it is per-thread, sqlite3 connections never cross threads here);
    the four _store_* writes + the sync_state INSERT + the commit ride
    the second block, and the close rides the finally. Return dicts and
    semantics are unchanged (skipped/empty/error/ok as before).
    """
    tid = trace_id or ""
    if not ticker:
        return {"status": "error", "error": "ticker is required"}

    ticker = ticker.strip().upper()
    issuing = ticker[:4]

    conn = None
    try:
        with _WRITE_LOCK:
            conn = connect(read_only=False)
            ensure_schema(conn)

            # Skip if already synced (unless force)
            if not force:
                existing = conn.execute(
                    "SELECT * FROM sync_state WHERE ticker=?", (ticker,),
                ).fetchone()
                if existing:
                    return {
                        "status": "skipped",
                        "ticker": ticker,
                        "cash_count": existing["cash_count"],
                        "stock_count": existing["stock_count"],
                        "sub_count": existing["sub_count"],
                        "synced_at": existing["synced_at"],
                    }

        # Build API URL — the fetch (network) stays OUTSIDE the lock:
        # with 6 workers in flight that is the whole parallel win.
        params = {"issuingCompany": issuing, "language": "pt-br"}
        b64 = base64.b64encode(json.dumps(params, separators=(",", ":")).encode()).decode()
        url = f"{API_BASE}/{b64}"

        tracer.step(tid, "b3_div_sync", f"Downloading dividends for {ticker}")
        _progress(f"[b3_div] Fetching {ticker}...")

        try:
            resp = httpx.get(url, timeout=30, headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json",
            })
            resp.raise_for_status()
        except Exception as e:
            return {"status": "error", "ticker": ticker, "error": f"API request failed: {e}"}

        # Parse response — B3 returns a JSON string (not auto-parsed by
        # httpx sometimes).
        # [1.0.0.8-fix → 1.0.0.9] THE THREE-WAY EMPTY CLASSIFICATION
        # (openai P2 — the degraded answer is not a success): B3's
        # GetListedSupplementCompany currently answers HTTP 200 with the
        # 2-byte body '""' for every issuer — a response the module's
        # own docstring identifies as upstream DEGRADATION. The old
        # classification called it "empty" (consulted, answered
        # nothing — counted as ok in sync_all), so a full-outage run
        # could report status ok / 2,045 ok / 0 errors while not a row
        # landed and not a sync_state was written — the all-green lie.
        # NOW:
        #   - a STRING-valued empty body ('""' — the degradation) →
        #     "degraded": NOT ok, NOT error — its own honest bucket;
        #   - a LIST-valued empty body ([]) → "empty": a valid
        #     no-dividend answer, ok as ever;
        #   - a malformed/non-JSON body → error, as ever.
        if not (resp.text or "").strip():
            return {"status": "degraded", "ticker": ticker,
                    "error": "API answered an empty body (upstream "
                            "degradation — no data obtained)"}
        try:
            data = resp.json()
            if isinstance(data, str):
                if not data.strip():
                    # the live 2-byte body '""': valid JSON whose value IS
                    # the empty string — the upstream degradation itself
                    return {"status": "degraded", "ticker": ticker,
                            "error": "API answered the empty-string "
                                    "payload (upstream degradation)"}
                data = json.loads(data)
        except Exception:
            return {"status": "error", "ticker": ticker, "error": "Invalid JSON response"}
        if data == []:
            return {"status": "empty", "ticker": ticker,
                    "error": "API answered an empty list (no dividend data)"}

        if not isinstance(data, list) or not data:
            return {"status": "empty", "ticker": ticker, "error": "No dividend data for this ticker"}

        item = data[0]
        now = datetime.now().isoformat()

        # Store company info (codeCVM links to CVM cad.db!) + parse +
        # store each table + record sync state — all under the lock.
        # [1.0.0.9] openai P1 — THE IDENTITY FIX: the events carry
        # their own share-class ISINs; every row lands under the class
        # ticker the ISIN resolves to (PETR4's events under 'PETR4'),
        # so the canonical `WHERE ticker = ?` reads find the bulk
        # pass's data. The issuer-level company_info lands under the
        # root AND each resolved class ticker (the class readers —
        # _unit_composition's `WHERE ticker = ?` — find it too).
        isins = _isin_tickers()
        cash_items = item.get("cashDividends", []) or []
        stock_items = item.get("stockDividends", []) or []
        sub_items = item.get("subscriptions", []) or []
        class_tks = sorted({
            t for lst in (cash_items, stock_items, sub_items)
            for it in lst if isinstance(it, dict)
            for t in [isins.get((
                (it.get("assetIssued") or it.get("isinCode") or "")
            ).strip().upper())] if t
        })
        with _WRITE_LOCK:
            try:
                company_count = _store_company_info(
                    conn, item, ticker, now, class_tks)

                # Parse + store each table
                cash_count = _store_cash_dividends(
                    conn, cash_items, ticker, now)
                stock_count = _store_stock_dividends(
                    conn, stock_items, ticker, now)
                sub_count = _store_subscriptions(
                    conn, sub_items, ticker, now)

                # Record sync state (the FETCH identity — the issuing
                # root the bulk loop deduplicates on)
                conn.execute(
                    "INSERT OR REPLACE INTO sync_state (ticker, synced_at, cash_count, stock_count, sub_count) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (ticker, now, cash_count, stock_count, sub_count),
                )
                conn.commit()
            except Exception:
                # [1.0.0.9] openai P2 — THE ROLLBACK STAYS INSIDE THE
                # LOCK: a store that raised after DDL/DML left an OPEN
                # transaction; the old path released the lock and only
                # THEN closed the connection (whose implicit rollback
                # raced the next worker's write). Rolling back HERE —
                # while still holding the lock — closes that window.
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
    finally:
        if conn is not None:
            conn.close()

    _progress(f"[b3_div] {ticker}: {cash_count} cash, {stock_count} stock, {sub_count} subscriptions")

    return {
        "status": "ok",
        "ticker": ticker,
        "cash_count": cash_count,
        "stock_count": stock_count,
        "sub_count": sub_count,
        "synced_at": now,
    }


# ── Bulk sync (WebUI painel) [v1.5 fix1] ────────────────────────────────────

def _tracked_tickers() -> list[str]:
    """Tickers already tracked in dividends.db (from sync_state)."""
    try:
        conn = connect(read_only=True)
        rows = conn.execute(
            "SELECT ticker FROM sync_state ORDER BY ticker"
        ).fetchall()
        conn.close()
        return [r["ticker"] for r in rows if r["ticker"]]
    except Exception:
        return []


def _acoes_tickers() -> list[str]:
    """Seed list: every B3 tradable ticker from acoes.db (~380 rows).

    Used ONLY when sync_state is empty (fresh install) so the painel
    button does something useful on day one instead of no-op'ing.
    """
    try:
        from data_sources.ddm.acoes.catalog import db_path as acoes_db_path
        p = acoes_db_path()
        if not p.exists():
            return []
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        rows = conn.execute("SELECT ticker FROM stocks ORDER BY ticker").fetchall()
        conn.close()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []


def _bdrx_tickers() -> list[str]:
    """[v2.1.10] Seed list: the BDRX constituents (~76-100 BDR tickers).

    The user's report — "mercado/proventos/bdrs is only displaying
    AAPL34... on previous versions of that tool, there were tons of
    BDRs with proventos": the DDM agenda stopped carrying BDR rows
    (checked live: 126 rows, ZERO *34), so the BDRs subtab's only B3
    side was the per-ticker sync the company page fires — and only
    the visited pages ever synced. The BDRX index constituents (the
    b3-index source's own DB) are the app's complete BDR universe:
    seeding them into sync_all's targets makes ONE dividends sync
    carry EVERY BDR's proventos — the "tons of BDRs" back without a
    per-company walk.
    """
    try:
        from data_sources.b3.index.query_engine import index as _b3_index
        res = _b3_index("BDRX")
        if not isinstance(res, dict) or res.get("status") != "ok":
            return []
        return sorted({
            str(c.get("ticker") or "").upper()
            for c in res.get("constituents") or []
            if c.get("ticker")
        })
    except Exception:
        return []


def _catalog_roots() -> list[str]:
    """[1.0.0.8] The full-market issuer universe from the instruments
    catalog — the user's report ("we need to fix those dbs, they must
    populate with data"): the fresh install seeded acoes.db's ~380
    tickers while the old database carries the whole market. The B3
    proventos API answers per ISSUING ROOT (PETR serves PETR3/PETR4/
    PETR11's history at once); the catalog's share classes yield
    ~2,045 distinct roots (live 2026-12-15), the complete market: one
    seeded pass through them populates the whole dividend history
    (~80k rows — parity with the old agent-era database).

    [1.0.0.9] deepseek P2-2 — THE DIGIT-STEM FIX: the old regex
    `^[A-Z]{4}[0-9]{1,2}$` skipped every share class whose STEM
    carries a digit (the unit/BDR tickers whose root is not exactly
    four letters); the stem now admits digits too (`^[A-Z0-9]{4}` —
    option symbols like PETR4D271 stay excluded: their full symbol
    is 5+4/5+5 characters, past the 5-6 length gate the suffix rule
    pins).
    """
    import re as _re
    try:
        from data_sources.b3.api.catalog import connect as _ins_connect
        conn = _ins_connect("instruments", read_only=True)
        rows = conn.execute(
            "SELECT DISTINCT TckrSymb FROM instruments").fetchall()
        conn.close()
        roots = set()
        for r in rows:
            m = _re.match(r"^[A-Z0-9]{4}[0-9]{1,2}$",
                          str(r[0] or "").strip().upper())
            if m:
                roots.add(m.group(0)[:4])
        return sorted(roots)
    except Exception:
        return []


def sync_all(
    force: bool = True,
    trace_id: str = "",
    on_progress=None,
) -> dict:
    """[v1.5 fix1] Re-fetch dividends for every tracked ticker.

    The painel can't pass a company, and sync() without a ticker is a
    hard error — which the old dispatch silently reported as success
    (the row stayed "desatualizado" forever). This bulk entry point:

      1. Targets = tickers in sync_state (seeded from acoes.db when the
         table is empty).
      2. [v2.1.10] The BDRX constituents join the targets EVERY run
         (deduped) — the BDRs subtab's full coverage (the DDM agenda
         no longer carries BDR rows; only the per-ticker B3 source
         answers for them, and only visited company pages ever synced).
      3. Re-fetches each (force=True default — freshness comes from the
         LAST sync_state row, so a no-op run must still write rows).
      4. Reports per-ticker progress via the optional on_progress
         callback: {"ticker", "status", "done", "total"}.

    [1.0.0.8] THE BULK REPAIR — the user's report ("[b3_div] takes
    forever, it goes individually. we need to fix those dbs, they must
    populate with data"): a fresh install seeded only acoes.db's ~380
    tickers serially (0.1s sleep each — 5-10 min for ~3k rows) while
    the old agent-era database carries the WHOLE market (~80.8k rows
    across ~2,045 issuing roots). Three moves, pinned by the new test
    file (tests/data_sources/b3/api/test_dividends_bulk.py):

      - THE UNIVERSE: the instruments catalog's share-class roots
        (_catalog_roots — ~2,045 distinct issuing roots) join the
        tracked tickers ∪ BDRX, deduped; the disclosure mirrors the
        BDRX style ("catalog_seeded": the count of NEW roots this run
        pulled in, or "catalog_unavailable" when the catalog read came
        back empty — a fresh machine before the b3-api-instruments
        first sync says so honestly).
      - THE ROOT DEDUP: the targets mix full tickers (PETR4 —
        tracked/BDRX) and issuer roots (PETR — catalog) whose fetches
        are the SAME company data (the proventos API answers per
        ISSUING ROOT: GetListedSupplementCompany serves PETR3/PETR4/
        PETR11's history at once), so the EXECUTION universe
        normalizes to the issuing root: issuers = {t[:4] for t in
        targets} — PETR4 never re-fetches what PETR already answers.
      - THE PARALLEL FETCH + SERIALIZED WRITES: 6 ThreadPoolExecutor
        workers run the fetches concurrently (~2,045 issuers × ~0.6s
        ≈ 3-4 min instead of forever-serial; the old 0.1s pace sleep
        is GONE — the politeness IS the 6-worker cap); each worker's
        sync() serializes its writes through the module-level
        _WRITE_LOCK (dividends.db rides journal=delete until the
        launcher's WAL pass — 6 unguarded writers would "database is
        locked"), and one issuer's failure NEVER kills the run — the
        old loop let one raise abort the whole sync-all; now _one()
        catches it, the pair counts as an error, and the run
        completes (the count answers the caller).

    Returns {"status": "ok"|"error", "total", "ok", "errors", ...}
    ("total" is the ISSUER count — the deduped execution universe).
    """
    targets = _tracked_tickers()
    seeded = False
    if not targets:
        targets = _acoes_tickers()
        seeded = bool(targets)
    # [v2.1.10] THE BDRX UNIVERSE — union with whatever is already
    # tracked (first run adds ~90 BDR tickers; later runs only pick
    # the quarterly rebalance's newcomers).
    # [v2.1.14] The seed list is kept (not just its diff) so the
    # result can disclose the coverage state — "bdrx_seeded": the
    # count of NEW constituents this run pulled in, or
    # "bdrx_unavailable" when the index read came back empty (the
    # sync status page + the BDRs subtab read the same states).
    bdrx_tks = _bdrx_tickers()
    seen = {t.upper() for t in targets}
    bdr_new = [t for t in bdrx_tks if t not in seen]
    if bdr_new:
        targets = sorted(set(targets) | set(bdr_new))
        seeded = True

    # [1.0.0.8] THE CATALOG UNIVERSE — the whole market's issuing
    # roots (the user's "they must populate with data"): same union +
    # same disclosure style as the BDRX arm — the NEW roots this run
    # pulled in, or the honest "unavailable" when the catalog read
    # came back empty (missing db / no rows yet).
    # [1.0.0.9] deepseek P2-2 — cat_new counts roots not already
    # IMPLIED by the targets (the {t[:4]} set — the old code compared
    # roots against FULL TICKERS, so PETR counted as "new" whenever
    # PETR4 was tracked: the disclosure overcounted the seed).
    cat_roots = _catalog_roots()
    implied_roots = {t[:4] for t in targets if len(t) >= 4}
    cat_new = [r for r in cat_roots if r not in implied_roots]
    if cat_new:
        targets = sorted(set(targets) | set(cat_new))
        seeded = True

    if not targets:
        # bdrx_tks and cat_roots are necessarily empty here too (any
        # constituent/root would have joined the targets above) — say
        # BOTH, so a zero-run never reads as "nothing to do" when the
        # SEED was blind.
        return {
            "status": "ok", "total": 0, "ok": 0, "errors": 0,
            "bdrx_unavailable": True,
            "catalog_unavailable": True,
            "detail": "nenhum ticker rastreado (abra uma empresa para "
                      "sincronizar dividends sob demanda)",
        }

    # [1.0.0.8] THE ROOT DEDUP — the execution universe: the targets
    # mix full tickers (PETR4, tracked/BDRX) and issuer roots (PETR,
    # catalog) whose fetches are the SAME company data — normalize to
    # the issuing root so PETR4 never doubles PETR's one call.
    issuers = sorted({t[:4] for t in targets if len(t) >= 4})

    ok = errors = degraded = done = 0
    from concurrent.futures import ThreadPoolExecutor, as_completed
    workers = min(6, max(1, len(issuers)))
    _progress(f"[b3_div] sync_all: {len(issuers)} emissores"
              f"{' (seeded)' if seeded else ''} — {workers} workers em"
              f" paralelo...")

    def _one(issuer: str):
        # one failure never kills the run (the old loop let one raise
        # abort the whole sync-all) — the count answers the caller.
        try:
            return issuer, sync(ticker=issuer, force=force, trace_id=trace_id)
        except Exception as e:
            return issuer, {"status": "error",
                            "error": f"{type(e).__name__}: {e}"}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_one, i) for i in issuers]
        for fut in as_completed(futures):
            issuer, r = fut.result()
            st = r.get("status")
            # [1.0.0.9] openai P2 — THE THREE BUCKETS: "empty" (a valid
            # empty list — the API was consulted and answered no
            # dividends) stays ok; "degraded" (the empty-STRING body
            # the module itself documents as the upstream outage) is
            # its own bucket — NOT ok (an all-degraded run can never
            # report complete success — no rows landed, no sync_state
            # was written) and not error (the issuers did not fail —
            # the source answered a known-degraded payload).
            if st in ("ok", "skipped", "empty"):
                ok += 1
            elif st == "degraded":
                degraded += 1
            else:
                errors += 1
            done += 1
            if on_progress is not None:
                try:
                    on_progress({"ticker": issuer, "status": st, "done": done,
                                 "total": len(issuers)})
                except Exception:
                    pass

    _progress(f"[b3_div] sync_all done: {ok} ok, {degraded} degraded, "
              f"{errors} errors")
    # [1.0.0.9] the honest verdict: ok only when nothing degraded and
    # nothing errored; a degraded-but-alive run is "partial" (the
    # source answered its known-degraded payload — re-run later).
    if errors >= len(issuers) and len(issuers) > 0:
        overall = "error"
    elif degraded or errors:
        overall = "partial"
    else:
        overall = "ok"
    result = {
        "status": overall,
        "total": len(issuers),
        "ok": ok,
        "degraded": degraded,
        "errors": errors,
        "seeded": seeded,
    }
    # [v2.1.14] The BDRX seed disclosure: how many constituents this
    # run pulled in (0 when they were all tracked already — coverage
    # complete), or the honest "unavailable" when the seed list came
    # back empty.
    if bdrx_tks:
        result["bdrx_seeded"] = len(bdr_new)
    else:
        result["bdrx_unavailable"] = True
    # [1.0.0.8] The catalog seed disclosure — the same style as the
    # BDRX arm: the count of NEW roots this run pulled in (0 when
    # they were all tracked already), or the honest "unavailable"
    # when the catalog read came back empty (missing db / no rows).
    if cat_roots:
        result["catalog_seeded"] = len(cat_new)
    else:
        result["catalog_unavailable"] = True
    return result


def _normalize_date(date_str: str | None) -> str | None:
    """Convert DD/MM/YYYY -> YYYY-MM-DD."""
    if not date_str:
        return None
    v = str(date_str).strip()
    if not v:
        return None
    parts = v.split("/")
    if len(parts) != 3:
        return None
    try:
        d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
        return f"{y:04d}-{m:02d}-{d:02d}"
    except (ValueError, IndexError):
        return None


def _parse_rate(val: str | None) -> float | None:
    """Parse BRL rate — B3 uses comma as decimal separator."""
    if not val:
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _store_company_info(conn, item, ticker, now,
                          class_tks: list[str] | None = None) -> int:
    """Store company info from the API response (codeCVM, shares,
    capital, etc.).

    [1.0.0.9] openai P1 — the row lands under the FETCH identity (the
    issuing root, when a bulk pass called it) AND under every resolved
    share-class ticker (class_tks — PETR4's own reader queries `WHERE
    ticker = 'PETR4'` and finds the issuer-level identity there).
    """
    targets = [ticker] + [t for t in (class_tks or []) if t != ticker]
    for tk in targets:
        conn.execute(
            "INSERT OR REPLACE INTO company_info "
            "(ticker, issuing_company, code_cvm, trading_name, segment, stock_capital, "
            "number_common_shares, number_preferred_shares, total_number_shares, "
            "round_lot, quoted_per_share_since, has_common, has_preferred, "
            "common_shares_form, preferred_shares_form, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tk,
             (item.get("code") or "").strip(),
             (item.get("codeCVM") or "").strip(),
             (item.get("tradingName") or "").strip(),
             (item.get("segment") or "").strip(),
             (item.get("stockCapital") or "").strip(),
             (item.get("numberCommonShares") or "").strip(),
             (item.get("numberPreferredShares") or "").strip(),
             (item.get("totalNumberShares") or "").strip(),
             (item.get("roundLot") or "").strip(),
             _normalize_date(item.get("quotedPerSharSince")),
             (item.get("hasCommom") or "").strip(),
             (item.get("hasPreferred") or "").strip(),
             (item.get("commonSharesForm") or "").strip(),
             (item.get("preferredSharesForm") or "").strip(),
             now),
        )
    return len(targets)


def _store_cash_dividends(conn, items, ticker, now) -> int:
    """[WebUI v1.6 fix1] MERGE instead of replace.

    The B3 API returns only a recent window of events (~18-30 rows ≈
    2 years). The old DELETE-all-then-INSERT wiped older events on every
    re-sync, so dividends.db could never accumulate history and the
    Proventos tab was stuck at the API window. Now each incoming event
    replaces only its own prior copy (matched on the stable identity:
    ticker + ISIN + approved_on + last_date_prior + label — corrections
    to rate/payment_date/remarks land as updates); events that already
    fell out of the API window are PRESERVED, so the database accumulates
    history over time.

    [1.0.0.9] openai P1 — THE IDENTITY: each event stores under the
    class ticker its ISIN resolves to (BRPETRACNPR6 → PETR4), falling
    back to the fetch identity (the issuing root) when the catalog
    cannot resolve it — the canonical `WHERE ticker = ?` reads find
    the bulk pass's rows through the class identity.
    """
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("assetIssued") or "").strip()  # B3 uses assetIssued for ISIN in cash dividends
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM cash_dividends WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO cash_dividends (ticker, label, isin_code, approved_on, last_date_prior, rate, related_to, payment_date, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("rate")),
             (item.get("relatedTo") or "").strip(),
             _normalize_date(item.get("paymentDate")),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count


def _store_stock_dividends(conn, items, ticker, now) -> int:
    # [v1.6 fix1] Same MERGE semantics as cash_dividends — preserve
    # bonificações/desdobramentos/grupamentos that fell out of the API
    # window (rare events; losing an old desdobramento is exactly the kind
    # of history the Proventos tab needs).
    # [1.0.0.9] the class-ticker identity rides here too (openai P1).
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("isinCode") or item.get("assetIssued") or "").strip()
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM stock_dividends WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO stock_dividends (ticker, label, isin_code, approved_on, last_date_prior, factor, asset_issued, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("factor")),
             (item.get("assetIssued") or "").strip(),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count


def _store_subscriptions(conn, items, ticker, now) -> int:
    # [v1.6 fix1] Same MERGE semantics as cash_dividends (preserve
    # subscriptions outside the API window).
    # [1.0.0.9] the class-ticker identity rides here too (openai P1).
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("isinCode") or item.get("assetIssued") or "").strip()
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM subscriptions WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO subscriptions (ticker, label, isin_code, approved_on, last_date_prior, percentage, asset_issued, price_unit, subscription_date, trading_period, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("percentage")),
             (item.get("assetIssued") or "").strip(),
             _parse_rate(item.get("priceUnit")),
             _normalize_date(item.get("subscriptionDate")),
             (item.get("tradingPeriod") or "").strip(),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count

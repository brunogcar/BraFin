"""tests/data_sources/b3/api/test_dividends_bulk.py — [1.0.0.8] THE
DIVIDENDS BULK REPAIR's own pins.

The user's report (the live truth this file guards): "[b3_div] takes
forever, it goes individually. we need to fix those dbs, they must
populate with data" — the fresh install seeded only acoes.db's ~380
tickers serially (0.1s sleep each, ~5-10 min) landing ~3k rows, while
the old agent-era database carries the whole market (~80.8k rows
across ~2,045 issuing roots). Live: the per-company proventos API
(GetListedSupplementCompany) answers in ~0.6s per ISSUING ROOT, and the
instruments catalog's share-class tickers (^[A-Z]{4}[0-9]{1,2}$) yield
~2,045 distinct roots.

Pinned here:

  - _catalog_roots(): the share-class filter (four letters + 1-2
    digits → the ROOT; option symbols like PETR4D271 and CI units
    like 003H11 excluded) + the honest [] when the catalog is missing;
  - sync_all's ROOT DEDUP: the tracked full ticker (PETR4) and the
    catalog's issuer root (PETR) are the SAME company fetch — sync is
    called with ticker="PETR" exactly once, NEVER "PETR4"; the result
    discloses catalog_seeded (the NEW roots this run pulled in) and
    on_progress receives done/total over the ISSUER count;
  - one issuer raising inside sync: counted as an error, the run
    COMPLETES (the old serial loop let one raise abort the whole
    sync-all) — the ThreadPoolExecutor path runs with the fake
    sleeping so the parallel section is really exercised;
  - the empty/missing instruments catalog: the result says
    "catalog_unavailable" honestly (mirroring the BDRX disclosure
    style), and never invents a catalog_seeded count.
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

import data_sources.b3.dividends.sync_engine as se2


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """A fresh-install machine: an isolated data root (the dividends
    db, the instruments catalog and every seed read stay inside
    tmp_path — the _isolated_root pattern from the sibling rescue
    test file)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _mk_instruments(root: Path, tickers: list[str]) -> None:
    """A synthetic instruments catalog through the real catalog
    machinery (the _mk pattern from test_instruments_rescue.py) — the
    table the dividends bulk sync unions its universe from."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    conn = connect("instruments", read_only=False)
    try:
        ensure_schema(conn, "instruments", ["TckrSymb"])
        conn.executemany(
            "INSERT INTO instruments (TckrSymb) VALUES (?)",
            [(t,) for t in tickers])
        conn.commit()
    finally:
        conn.close()


def _hermetic(monkeypatch, tracked: list[str]) -> None:
    """Kill every ambient seed read: the tracked list is the test's,
    acoes + BDRX + bridge + ETF answer empty, and the sync never
    touches the network ([1.0.0.10]: the bridge/ETF arms joined the
    targeted universe; the whole-catalog walk retired)."""
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: tracked)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])


# ── _catalog_roots ────────────────────────────────────────────────────────────

def test_catalog_roots_reads_the_share_classes_only(tmp_path):
    """[1.0.0.8 → 1.0.0.9 deepseek P2-2] The universe read: four-char
    STEM + 1-2 digits tickers collapse into their issuing ROOT (PETR4
    and PETR11 are ONE PETR fetch); option symbols (PETR4D271 — the
    digits tail is a maturity, not a share class) stay out; and a stem
    that CARRIES a digit (003H11 — the old regex skipped every digit
    stem) is a share class too — its root joins the universe."""
    _mk_instruments(tmp_path, ["PETR4", "PETR11", "VALE3", "MXRF11",
                               "AAPL34", "PETR4D271", "003H11"])
    assert se2._catalog_roots() == ["003H", "AAPL", "MXRF", "PETR",
                                    "VALE"]


def test_catalog_roots_degrades_to_empty_without_the_db(tmp_path):
    """The honest degrade: a machine with no instruments.db yet (the
    fresh install before the b3-api-instruments first sync) answers []
    — the disclosure arm carries "catalog_unavailable", never a crash."""
    assert se2._catalog_roots() == []


# ── sync_all: the root dedup + the disclosures ────────────────────────────────

def test_sync_all_dedups_the_targets_into_issuing_roots(
        tmp_path, monkeypatch):
    """[1.0.0.8] THE DEDUP — tracked PETR4 ∪ catalog root PETR are the
    SAME company data (the proventos API answers per issuing root):
    sync fires ONCE with ticker="PETR", never "PETR4"; the result
    discloses the NEW root count (catalog_seeded == 1 — PETR was not
    tracked as a full ticker) and on_progress rides done/total over the
    ISSUER count."""
    _mk_instruments(tmp_path, ["PETR4", "PETR11"])
    _hermetic(monkeypatch, ["PETR4"])
    called: list[str] = []

    def _fake_sync(ticker="", force=False, trace_id=""):
        time.sleep(0.05)                # the parallel path is exercised
        called.append(ticker)
        return {"status": "ok", "ticker": ticker, "cash_count": 26,
                "stock_count": 6, "sub_count": 1}

    monkeypatch.setattr(se2, "sync", _fake_sync)
    progress: list[dict] = []

    res = se2.sync_all(force=True, on_progress=progress.append)

    assert called == ["PETR"]               # the ROOT, exactly once
    assert "PETR4" not in called
    assert res["status"] == "ok"
    assert res["total"] == 1                # the ISSUER count, not tickers
    assert res["ok"] == 1 and res["errors"] == 0
    assert res["degraded"] == 0
    # [1.0.0.9] deepseek P2-2 — the tracked PETR4 already IMPLIES the
    # PETR root: the seed count no longer calls it NEW (the old
    # overcount compared roots against FULL tickers)
    assert res["seeded"] is False
    # [1.0.0.10] the TARGETED universe: the whole-catalog walk retired
    # (catalog_seeded/catalog_unavailable are gone); the two new arms
    # answer their hermetic unavailability, and the ETF arm's implicit
    # rule — PETR was already covered by the tracked PETR4, nothing NEW.
    assert "catalog_seeded" not in res
    assert res["bdrx_unavailable"] is True  # the hermetic BDRX answer
    assert res["bridge_unavailable"] is True
    assert res["etf_unavailable"] is True
    assert progress and progress[-1]["done"] == 1
    assert progress[-1]["total"] == 1
    assert progress[-1]["ticker"] == "PETR"


def test_one_issuer_failure_never_kills_the_run(tmp_path, monkeypatch):
    """[1.0.0.8] THE FAULT ISOLATION — the old serial loop let ONE
    raise abort the whole sync-all; now _one() catches it, the pair
    counts as an error, and the run COMPLETES over the remaining
    issuers (the count answers the caller).

    [1.0.0.10] the three issuers ride the TRACKED arm (the targeted
    universe's own list — the whole-catalog walk that used to pull
    VALE/MXRF from _mk_instruments is retired; the instruments file
    stays only as the ETF-root source the hermetic patch bypasses)."""
    _mk_instruments(tmp_path, [])
    _hermetic(monkeypatch, ["PETR4", "VALE3", "MXRF11"])
    calls: list[str] = []

    def _fake_sync(ticker="", force=False, trace_id=""):
        time.sleep(0.05)                # 3 issuers × sleep through the pool
        calls.append(ticker)
        if ticker == "VALE":
            raise RuntimeError("boom durante o fetch")
        return {"status": "empty", "ticker": ticker}

    monkeypatch.setattr(se2, "sync", _fake_sync)

    res = se2.sync_all(force=True)

    assert sorted(calls) == ["MXRF", "PETR", "VALE"]   # every issuer ran
    assert res["total"] == 3
    assert res["ok"] == 2                # "empty" is a valid answer
    assert res["errors"] == 1            # the raise, counted — not fatal
    assert res["degraded"] == 0
    # [1.0.0.9] the honest verdict — "error" is reserved for an all-dead
    # run; a completed run WITH failures says partial (the counts name
    # what happened, the status never lies "ok" over a dead issuer)
    assert res["status"] == "partial"   # the run completed (not "error")


def test_an_empty_instruments_catalog_says_unavailable(
        tmp_path, monkeypatch):
    """[1.0.0.10] The honest disclosure, retargeted: the universe no
    longer walks the whole catalog (the never-ending fix) — an EMPTY
    instruments table now means only "no ETF roots" (etf_unavailable);
    the tracked ticker still runs (as its root), and the retired
    catalog_seeded/catalog_unavailable keys are GONE from the result."""
    _mk_instruments(tmp_path, [])
    _hermetic(monkeypatch, ["PETR4"])
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "ok", "ticker": k.get("ticker")})

    res = se2.sync_all(force=True)

    assert res["etf_unavailable"] is True
    assert "etf_seeded" not in res
    assert "catalog_seeded" not in res        # the retired walk's keys
    assert "catalog_unavailable" not in res   # are gone for good
    assert res["total"] == 1              # the tracked PETR4 → root PETR


def test_the_zero_target_run_discloses_both_blind_seeds(monkeypatch):
    """[1.0.0.8] A machine with NOTHING (no tracked tickers, no acoes
    seed, no BDRX, no catalog): the run is an honest zero — and BOTH
    seed arms say their read came back empty, so "nothing to do" never
    masquerades as coverage."""
    _hermetic(monkeypatch, [])
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "ok", "ticker": k.get("ticker")})

    res = se2.sync_all(force=True)

    assert res["status"] == "ok"
    assert res["total"] == 0
    assert res["bdrx_unavailable"] is True
    # [1.0.0.10] the bridge + ETF arms join the blind-seed disclosure
    assert res["bridge_unavailable"] is True
    assert res["etf_unavailable"] is True


# ── [1.0.0.10] THE NEVER-ENDING WALK'S OWN PINS ──────────────────────────────

def test_the_targeted_universe_unions_the_bridge_and_etf_arms(
        tmp_path, monkeypatch):
    """[1.0.0.10] THE TARGETED UNIVERSE (the user's ask — "perhaps
    just try to fetch the tickers in the bridge? … some BDRs and ETFs
    have proventos"): the execution universe is tracked ∪ BDRX ∪
    bridge ∪ acoes ∪ ETF roots, ROOT-deduped — the user's own arms
    ride alongside the BDRX half; the whole-catalog walk (~2,584
    roots) is retired from the universe for good."""
    # the ETF catalog with its own SctyCtgyNm (the real _etf_roots
    # read — SctyCtgyNm LIKE 'ETF%')
    from data_sources.b3.api.catalog import connect, ensure_schema
    _c = connect("instruments", read_only=False)
    try:
        ensure_schema(_c, "instruments", ["TckrSymb", "SctyCtgyNm"])
        _c.executemany(
            "INSERT INTO instruments (TckrSymb, SctyCtgyNm) VALUES (?, ?)",
            [("BOVA11", "ETF EQUITIES"), ("SMAL11", "ETF EQUITIES")])
        _c.commit()
    finally:
        _c.close()
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: ["PETR4"])
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: ["AAPL34"])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: ["ITUB4", "PETR4"])
    called: list[str] = []

    def _fake_sync(ticker="", force=False, trace_id=""):
        called.append(ticker)
        return {"status": "empty", "ticker": ticker}

    monkeypatch.setattr(se2, "sync", _fake_sync)
    res = se2.sync_all(force=True)

    # the ROOT dedup: PETR4 (tracked) + PETR4 (bridge) = ONE PETR;
    # AAPL34 → AAPL; ITUB4 → ITUB; BOVA11/SMAL11 → BOVA/SMAL
    assert sorted(set(called)) == ["AAPL", "BOVA", "ITUB", "PETR",
                                   "SMAL"]
    assert res["total"] == 5
    assert res["bridge_seeded"] == 1     # ITUB4 — PETR4 already tracked
    assert res["etf_seeded"] == 2         # BOVA + SMAL


def test_the_incremental_skip_and_the_marker(tmp_path, monkeypatch):
    """[1.0.0.10] THE INCREMENTAL SKIP + THE MARKER (the never-ending
    walk's quiet half): with force=False (the SyncService's bulk
    dispatch default) an issuer whose root carries a sync_state row
    younger than 24h is SKIPPED — a same-day re-click re-fetches
    nothing; a pure no-op run still stamps the __bulk_run__ marker so
    freshness (which reads the LAST sync_state rowid) reads the run,
    and the marker never rides the next run's own universe."""
    _hermetic(monkeypatch, ["PETR4"])
    from datetime import datetime as _dt
    now = _dt.now()
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count,"
            " stock_count, sub_count) VALUES (?, ?, 1, 0, 0)",
            ("PETR", now.isoformat()))
        conn.commit()
    finally:
        conn.close()

    called: list[str] = []
    monkeypatch.setattr(se2, "sync",
                        lambda **k: called.append(k.get("ticker")) or
                        {"status": "empty", "ticker": k.get("ticker")})

    res = se2.sync_all(force=False)        # the incremental default
    assert called == []                    # PETR is fresh — skipped
    assert res["total"] == 0
    assert res["skipped"] == 1
    assert res["status"] == "ok"
    # the marker rode the table — the no-op run is honestly fresh
    conn = se2.connect(read_only=True)
    try:
        rows = [r["ticker"] for r in conn.execute(
            "SELECT ticker FROM sync_state ORDER BY rowid").fetchall()]
        assert rows == ["PETR", se2._BULK_MARKER]
    finally:
        conn.close()
    # and the marker never joins the NEXT run's universe (the tracked
    # read carries the seeded PER-TICKER identity — never the marker)
    assert se2._tracked_tickers() == ["PETR4"]


def test_a_partial_run_writes_the_failed_marker(tmp_path, monkeypatch):
    """[1.0.0.11 → 1.0.0.17] THE POISON ROW'S OWN CONTRACT: a partial
    run with NO healthy answer (the all-degraded outage — the source's
    own payload; every fetch answered, nothing landed) writes the
    __bulk_run__ marker with an EMPTY synced_at — the newest row reads
    "" and the source reads STALE. [1.0.0.16 → 1.0.0.17] the policy's
    honest domain NARROWED: a partial run that CARRIED a canary (at
    least one ok — the source itself proved alive) stamps fresh
    instead, and the fully-OK run always did."""
    _hermetic(monkeypatch, ["PETR4", "VALE3", "ITUB4"])
    # the all-degraded partial — no canary answered, nothing landed
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "degraded",
                                     "ticker": k.get("ticker")})
    res = se2.sync_all(force=True)
    assert res["status"] == "partial" and res["degraded"] == 3
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT ticker, synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        # THE POISON ROW: the no-canary run's marker carries NO ts
        assert (row["synced_at"] or "") == ""
    finally:
        conn.close()

    # [1.0.0.17] the canary partial — one healthy answer amid the
    # degraded tail: the walk completed, the source proved alive, the
    # stamp reads fresh (the degraded roots retry on the next pass)
    n = {"i": 0}

    def _flaky(**k):
        n["i"] += 1
        return ({"status": "ok", "ticker": k.get("ticker")}
                if n["i"] == 1 else
                {"status": "degraded", "ticker": k.get("ticker")})

    monkeypatch.setattr(se2, "sync", _flaky)
    res2 = se2.sync_all(force=True)
    assert res2["status"] == "partial" and res2["degraded"] == 2
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        assert (row["synced_at"] or "") != ""    # the canary stamp
    finally:
        conn.close()

    # the fully-OK run stamps the fresh marker (the same row, with ts)
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "empty",
                                     "ticker": k.get("ticker")})
    res3 = se2.sync_all(force=True)
    assert res3["status"] == "ok"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        assert (row["synced_at"] or "") != ""    # the ok stamp
    finally:
        conn.close()


def test_a_company_ticker_row_never_marks_its_root_fresh(
        tmp_path, monkeypatch):
    """[1.0.0.11] THE ROOT-IDENTITY REPAIR (the combined review's P2 —
    "a per-company sync can incorrectly mark the whole issuing root
    fresh"): a fresh PETR4 row (the per-company flow's own identity)
    with NO PETR root row must NEVER suppress the PETR root's bulk
    fetch — the sibling classes PETR3/PETR11 ride the same root and
    would stay stale. _root_last_sync accepts ONLY the 4-character
    bulk-root rows."""
    _hermetic(monkeypatch, ["PETR4"])
    from datetime import datetime as _dt
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        # a COMPANY sync's own row — the full class ticker
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count,"
            " stock_count, sub_count) VALUES (?, ?, 1, 0, 0)",
            ("PETR4", _dt.now().isoformat()))
        conn.commit()
    finally:
        conn.close()

    # the company row never rides the root map
    assert "PETR" not in se2._root_last_sync()

    called: list[str] = []
    monkeypatch.setattr(se2, "sync",
                        lambda **k: called.append(k.get("ticker")) or
                        {"status": "empty", "ticker": k.get("ticker")})
    res = se2.sync_all(force=False)        # the incremental default
    assert "PETR" in called                # the root is still fetched
    assert res["total"] == 1

    # the bulk root row (PETR — exactly 4 chars) DOES ride the map
    conn = se2.connect(read_only=False)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO sync_state (ticker, synced_at,"
            " cash_count, stock_count, sub_count)"
            " VALUES (?, ?, 1, 0, 0)",
            ("PETR", _dt.now().isoformat()))
        conn.commit()
    finally:
        conn.close()
    assert "PETR" in se2._root_last_sync()
    called2: list[str] = []
    monkeypatch.setattr(se2, "sync",
                        lambda **k: called2.append(k.get("ticker")) or
                        {"status": "empty", "ticker": k.get("ticker")})
    res2 = se2.sync_all(force=False)
    assert called2 == [] and res2["skipped"] == 1


def test_the_circuit_breaker_aborts_the_dead_source(tmp_path, monkeypatch):
    """[1.0.0.10 → 1.0.0.11] THE CIRCUIT BREAKER — 15 consecutive
    network ERRORs with no ok/empty in between abort the remaining
    walk: the result says partial + the honest three-count disclosure.
    [1.0.0.11] THE ACCOUNTING (the combined review's P2 — the old
    breaker_left counted everything not-yet-yielded, including futures
    that were RUNNING when the breaker fired): the universe is
    submitted LAZILY (at most `workers` in flight), so at trip time
    "not started" is a real number, and completed + in_flight +
    not_started == total — the whole accounting identity. A live
    answer (ok/empty) still RESETS the streak — a mixed day never
    trips.
    [1.0.0.14] THE HALF-OPEN PROBE — the trip probes the source first
    (a raw GET on PETR); this pin answers DEAD, so the abort stays
    the abort (the probe-alive revival has its own pin below)."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (False, "sonda PETR falhou: teste"))
    n = {"i": 0}

    def _fake_sync(ticker="", force=False, trace_id=""):
        time.sleep(0.02)          # the real walk's per-issuer latency —
        n["i"] += 1                # without it the pool outruns the loop
        return {"status": "error", "ticker": ticker,
                "error": "simulated timeout"}

    monkeypatch.setattr(se2, "sync", _fake_sync)
    res = se2.sync_all(force=True)
    # [1.0.0.17] THE BATCH DRAIN (z.ai's P2, shape two): the abort
    # no longer discards the rest of the done batch — their fetches
    # ran, their results land in the counts. The trip needs 15
    # consecutive not-oks; the drain may add the batch-mates that
    # completed alongside (>= 15, never <).
    assert res["errors"] >= se2._BREAKER_LIMIT
    # the all-error walk: every completed future is an error
    assert res["errors"] == res["breaker_completed"]
    # [1.0.0.11] THE HONEST IDENTITY: completed + in_flight +
    # not_started == 40 — and each count is what it says (a future
    # already DONE at abort time joins the DRAIN's completed, never
    # in_flight — the done() exclusion keeps the identity whole).
    assert res["breaker_inflight"] >= 0
    assert (res["breaker_completed"] + res["breaker_inflight"]
            + res["breaker"]) == 40
    assert res["status"] == "partial"
    assert "circuit breaker" in res["detail"]
    # the fetch count: every future that genuinely RAN (processed,
    # drained, or running at the abort) — the cancelled-before-start
    # and the never-submitted never fetched; never the whole 40.
    assert 15 <= n["i"] < 40
    assert n["i"] == res["breaker_completed"] + res["breaker_inflight"]

    # a live answer resets the streak: 40 issuers alternating error/ok
    # never trip the breaker
    flip = {"v": True}

    def _flip_sync(ticker="", force=False, trace_id=""):
        flip["v"] = not flip["v"]
        return {"status": "error" if flip["v"] else "empty",
                "ticker": ticker}

    monkeypatch.setattr(se2, "sync", _flip_sync)
    res2 = se2.sync_all(force=True)
    assert "breaker" not in res2                    # never tripped
    assert res2["total"] == 40
    assert res2["errors"] == 20 and res2["ok"] == 20


def test_degraded_answers_never_reset_the_breaker(tmp_path, monkeypatch):
    """[1.0.0.11] THE MIXED OUTAGE (the combined review's P2 — "a valid
    degraded response resets the breaker even though it represents the
    outage"): the user's live outage shape was errors × the degraded
    empty-string HTTP 200 mixed. The old breaker reset the streak on
    every degraded answer, so error, error, degraded, error, error,
    degraded, … NEVER tripped — mathematically untrippable on the
    exact outage the breaker exists for. NOW: degraded feeds its own
    streak and never resets the error one — the alternation trips on
    EITHER streak reaching the limit."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (False, "sonda PETR falhou: teste"))
    flip = {"v": True}

    def _mixed_sync(ticker="", force=False, trace_id=""):
        time.sleep(0.01)
        flip["v"] = not flip["v"]
        return {"status": ("error" if flip["v"] else "degraded"),
                "ticker": ticker}

    monkeypatch.setattr(se2, "sync", _mixed_sync)
    res = se2.sync_all(force=True)
    # the alternation trips: 15 errors + 15 degraded land before the
    # walk finishes (either streak reaches 15).
    assert "breaker" in res
    assert res["status"] == "partial"
    assert res["errors"] + res["degraded"] == res["breaker_completed"]
    assert res["breaker"] > 0           # issuers genuinely not attempted


def test_the_mixed_outage_trips_on_the_shared_not_ok_counter(
        tmp_path, monkeypatch):
    """[1.0.0.12] openai's P2-3 — the 1.0.0.11 breaker kept TWO
    independent streaks (an error reset the degraded one and vice
    versa), so a STRICT alternation error→degraded→error→… could run
    28 consecutive unhealthy answers (14 + 14) without either streak
    reaching 15 — the blind spot. The SHARED consecutive_not_ok
    counter increments on BOTH classes and resets only on a healthy
    ok/skipped/empty: the strict alternation trips at exactly 15
    unhealthy answers in a row."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (False, "sonda PETR falhou: teste"))
    step = {"n": 0}

    def _alt_sync(ticker="", force=False, trace_id=""):
        time.sleep(0.01)
        step["n"] += 1
        # the STRICT alternation — never two of the same class in a
        # row, so NEITHER per-class streak can ever reach 15 before
        # 30 answers: only the shared counter can trip.
        return {"status": ("error" if step["n"] % 2 else "degraded"),
                "ticker": ticker}

    monkeypatch.setattr(se2, "sync", _alt_sync)
    res = se2.sync_all(force=True)
    assert "breaker" in res
    # the trip: 15 consecutive unhealthy answers on the SHARED counter
    # (≈8 of one class + ≈7 of the other — never 30), the disclosure
    # carries the shared count. [1.0.0.17] the batch drain may land the
    # batch-mate that completed alongside the trip — >= 15, and the
    # identity stays whole.
    assert res["breaker_completed"] >= se2._BREAKER_LIMIT
    assert res["errors"] + res["degraded"] == res["breaker_completed"]
    assert (res["breaker_completed"] + res["breaker_inflight"]
            + res["breaker"]) == 40
    assert "não-ok" in res["detail"]


def test_the_fetch_timeout_is_eight_seconds():
    """[1.0.0.10] the 8s timeout (was 30 — the healthy API answers in
    <1s; a hanging issuer must not burn 30s of the walk)."""
    assert se2._FETCH_TIMEOUT == 8.0


# ── [1.0.0.14] THE NO-PROVENTOS WALK — the 400/404 classification, the
# half-open probe, and the revival that lets a junk-headed universe
# finish (the user's old-db report: "with that, that bd will never
# finish, lots of tickers dont have proventos, it will always fail").
# ────────────────────────────────────────────────────────────────────────────

def _record_ladder_sleeps(monkeypatch):
    """[1.0.0.50] the ladder's sleeps are RECORDED, not paid — the
    two ladder-driving tests burned 14s each of REAL wall time on
    the user's own box (the `pytest -W error` 5-minute run's top
    durations named them: 28.0s + 14.0s of pure time.sleep). The
    pins keep the ladder contract — the recorded values assert the
    same 4s · 10s shape without sleeping it."""
    slept: list[float] = []
    monkeypatch.setattr(se2.time, "sleep", lambda s: slept.append(s))
    return slept


def test_a_404_answer_classifies_as_empty_not_error(monkeypatch):
    """[1.0.0.14] An issuer the endpoint itself does not know answers
    HTTP 400/404 — a REAL no-data answer (the [] list's own
    semantics), never an error: the old classification fed the circuit
    breaker, and a universe headed by such roots tripped it at the
    same point on every run. The http_status marker rides the result
    (the bulk pass's own all-404 guard). A 500 stays an error — a
    server error is source trouble, not a no-data answer."""
    slept = _record_ladder_sleeps(monkeypatch)
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=404,
                                                  raises=True))
    res = se2.sync(ticker="JUNK", force=True)
    assert res["status"] == "empty"          # NOT "error"
    assert res["http_status"] == 404
    assert "HTTP 404" in res["error"]
    assert slept == []                        # 404 is not retryable

    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=400,
                                                  raises=True))
    res = se2.sync(ticker="JUNK2", force=True)
    assert res["status"] == "empty"
    assert res["http_status"] == 400
    assert slept == []                        # 400 is not retryable

    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=500,
                                                  raises=True))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "error"          # a 5xx is still source trouble
    assert "http_status" not in res
    # the 500 rides the ladder (the same 4s · 10s family discipline)
    assert slept == [4.0, 10.0], slept


def test_the_half_open_probe_reads_the_source_not_the_issuer(monkeypatch):
    """[1.0.0.14] _probe_source_alive — the breaker's own question,
    asked of the SOURCE: alive is HTTP 200 + a body that parses as JSON
    + not the known-degraded empty-string payload. A timeout, a 5xx, a
    blank body, an HTML WAF page and the '""' degradation body all
    answer dead (the abort stays the abort)."""
    slept = _record_ladder_sleeps(monkeypatch)
    # alive: 200 + real JSON (even a JSON string like the live API's)
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='[{"a": 1}]',
                                                  json_value=[{"a": 1}]))
    alive, note = se2._probe_source_alive()
    assert alive is True and "respondeu" in note
    assert slept == []

    # the known-degraded '""' body — a 200 that is never a healthy answer
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='""',
                                                  json_value=""))
    alive, _ = se2._probe_source_alive()
    assert alive is False
    assert slept == []

    # a 5xx — the ladder pays both waits before the honest dead
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=503,
                                                  raises=True))
    alive, note = se2._probe_source_alive()
    assert alive is False and "503" in note
    assert slept == [4.0, 10.0], slept

    # a timeout / connection error — the transport ladder, same waits
    slept.clear()

    def _raise(*a, **k):
        raise TimeoutError("timed out")
    monkeypatch.setattr(se2.httpx, "get", _raise)
    alive, _ = se2._probe_source_alive()
    assert alive is False
    assert slept == [4.0, 10.0], slept


def test_the_alive_probe_revives_the_walk_to_the_end(tmp_path, monkeypatch):
    """[1.0.0.14] THE REVIVAL — the user's old-db wall: 20 erroring
    junk roots at the head of the universe, healthy issuers after
    them. The 1.0.0.13 breaker aborted at 15 with the tail untried —
    every run, the same point, "that bd will never finish". NOW the
    trip probes PETR, the probe answers alive, the streak resets and
    the walk CONTINUES: all 40 issuers attempted, the errors counted
    honestly, the result carrying the probes disclosure."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (True, "sonda PETR: a fonte respondeu"))
    n = {"i": 0}

    def _junk_then_ok(ticker="", force=False, trace_id=""):
        n["i"] += 1
        # the first 20 are the junk wall (timeouts), the rest answer ok
        return ({"status": "error", "ticker": ticker,
                 "error": "simulated timeout"}
                if n["i"] <= 20 else
                {"status": "empty", "ticker": ticker})

    monkeypatch.setattr(se2, "sync", _junk_then_ok)
    res = se2.sync_all(force=True)
    # the walk COMPLETED — every issuer attempted, no abort
    assert "breaker" not in res
    assert res["total"] == 40
    assert res["ok"] == 20 and res["errors"] == 20
    assert n["i"] == 40                     # nobody left untried
    # the revival is disclosed
    assert res.get("probes", 0) >= 1
    assert "sondas" in res.get("detail", "")
    # errors > 0 → partial (the honest verdict; never "failed")
    assert res["status"] == "partial"


def test_the_all_404_episode_still_aborts_via_the_probe(tmp_path,
                                                        monkeypatch):
    """[1.0.0.14] THE ALL-404 GUARD — a scheme change would answer
    400/404 for EVERYONE (the 404-empties never feed the not-ok
    streak, so the classic breaker is blind to it): 15 consecutive
    HTTP-empties trip their OWN streak, and the probe (PETR itself
    404ing / not answering) answers dead — the abort stays, with the
    honest endpoint-changed note. The []-empty (a real answer) resets
    the streak — only a wall of http-marked empties can trip it."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (False, "sonda PETR: HTTP 404"))

    def _all_404(ticker="", force=False, trace_id=""):
        time.sleep(0.02)
        return {"status": "empty", "ticker": ticker, "http_status": 404}

    monkeypatch.setattr(se2, "sync", _all_404)
    res = se2.sync_all(force=True)
    assert "breaker" in res                 # the abort stays the abort
    assert res["status"] == "partial"
    assert "endpoint pode ter mudado" in res["detail"]
    # [1.0.0.17] the trip needs 15 consecutive http-empties; the batch
    # drain may land more — the identity stays whole either way
    assert res["breaker_completed"] >= se2._BREAKER_LIMIT
    assert (res["breaker_completed"] + res["breaker_inflight"]
            + res["breaker"]) == 40

    # …but a MIXED wall (a 404, a real [], a 404…) never trips it: the
    # []-empty resets the http-empty streak — only the pure wall (15 in
    # a row) is the endpoint-changed signature.
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (True, "sonda PETR: a fonte respondeu"))
    flip = {"v": False}

    def _alternating(ticker="", force=False, trace_id=""):
        flip["v"] = not flip["v"]
        return ({"status": "empty", "ticker": ticker, "http_status": 404}
                if flip["v"] else
                {"status": "empty", "ticker": ticker})

    monkeypatch.setattr(se2, "sync", _alternating)
    res2 = se2.sync_all(force=True)
    assert "breaker" not in res2            # the alternation flows through
    assert res2["ok"] == 40


# ── [1.0.0.16] THE FRESH-INSTALL WALK — the completed-walk marker,
# the empty root's own row, the root-shape gate and the liquid probe
# (the user's report: "Fontes jamais sincronizadas: b3_dividends"
# over 8.1k rows + a junk-root error wall + "shouldnt it be PETR3 and
# PETR4 and not PETR").
# ────────────────────────────────────────────────────────────────────────────

def test_the_root_shape_gate_keeps_the_junk_out_of_the_walk(
        tmp_path, monkeypatch):
    """[1.0.0.16] THE ROOT-SHAPE GATE — an issuing root is FOUR
    alphanumeric characters with at least one letter: the user's
    walked junk ("8011", "0000", "2ª N", "NÃO", "468-" — legacy
    acoes/bridge rows the endpoint HANGS on, one 8s timeout each)
    never joins the walk, while the real stems ride (PETR, B3SA — a
    digit may be the stem; AAPL34 → AAPL). The filtered count rides
    the result."""
    _hermetic(monkeypatch, ["PETR4", "B3SA3", "AAPL34",
                            "8011", "0000", "2ª N", "NÃO", "468-X"])
    called: list[str] = []
    monkeypatch.setattr(se2, "sync",
                        lambda **k: called.append(k.get("ticker")) or
                        {"status": "empty", "ticker": k.get("ticker")})
    res = se2.sync_all(force=True)
    # the liquid roots ride, the junk never does
    assert sorted(called) == ["AAPL", "B3SA", "PETR"]
    assert res["total"] == 3
    # 8011 · 0000 · 2ª N · 468- filtered ("NÃO" is len<4 — never a
    # root candidate at all)
    assert res["filtered_roots"] == 4
    # and the gate itself, named
    assert se2._is_issuer_root("PETR")
    assert se2._is_issuer_root("B3SA")        # the digit stem rides
    for junk in ("8011", "0000", "2ª N", "NÃO", "468-", "",
                 "PETR4", "PET", "PET R", "pétr"):
        assert not se2._is_issuer_root(junk), junk


def test_a_completed_walk_stamps_the_source_the_canary_way(
        tmp_path, monkeypatch):
    """[1.0.0.16 → 1.0.0.17 → 1.0.0.50] THE COMPLETED-WALK MARKER —
    the user's fresh-install report: a walk of 1641 ok / 0 degraded /
    11 errors left the source reading "Fontes jamais sincronizadas"
    (the marker demanded a PERFECT run, and the permanent error tail
    made it unreachable), so every restart re-walked. [1.0.0.16] a
    walk that COMPLETED (breaker never fired) with a healthy majority
    stamped. [1.0.0.17] THE MAJORITY REQUIREMENT RETIRED (the user's
    14:51 report: 2 ok / 73 degraded / 0 errors still read
    "desatualizado" — the machine's no-proventos issuers answer the
    '""' payload PERMANENTLY, so a majority gate could never pass): a
    COMPLETED walk with at least ONE healthy answer stamps — the
    canary proves the source itself is alive. The 16 junk-root tail
    that motivated the errors tolerance is structurally fenced now
    (the _is_issuer_root universe gate, 1.0.0.16 — "0000", "NÃO",
    "468-" never join the walk), so [1.0.0.50] openai's P2 on the 49
    reviews owns the residual class: REAL root errors (timeouts,
    ladder-surviving 5xx) keep the poison row — the stale-only
    startup pass retries exactly them (the incremental skip owns
    the healthy roots) instead of trusting a fresh stamp over roots
    that landed nothing. The degraded/'""' tail still stamps —
    those are ANSWERS (the 17 contract), not failures."""
    _hermetic(monkeypatch, ["PETR4", "VALE3", "ITUB4", "BBAS3",
                            "BBDC4"])
    n = {"i": 0}

    def _canary_with_degraded_tail(**k):
        n["i"] += 1
        # 3 healthy, 2 degraded, 0 errors — the user's 14:51 shape,
        # miniature (a permanent degraded tail, the source alive)
        if n["i"] <= 3:
            return {"status": "ok", "ticker": k.get("ticker")}
        return {"status": "degraded", "ticker": k.get("ticker")}

    monkeypatch.setattr(se2, "sync", _canary_with_degraded_tail)
    res = se2.sync_all(force=True)
    assert res["status"] == "partial" and res["ok"] == 3
    assert res["degraded"] == 2 and res["errors"] == 0
    # the partial verdict discloses the stamp (the box's own line)
    assert "fonte leu atualizada" in res.get("detail", "")
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        # THE COMPLETED HEALTH WALK STAMPS — never "jamais sincronizadas"
        assert (row["synced_at"] or "") != ""
    finally:
        conn.close()

    # …but an all-degraded walk (the source's own outage payload)
    # keeps the 1.0.0.11 poison row — no canary answered, the source
    # is sick, retry later
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "degraded",
                                    "ticker": k.get("ticker")})
    res2 = se2.sync_all(force=True)
    assert res2["status"] == "partial"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert (row["synced_at"] or "") == ""
    finally:
        conn.close()

    # [1.0.0.50] …and A COMPLETED WALK WITH HARD ROOT ERRORS keeps
    # the poison row too (openai's P2): the stamp would tell the
    # stale-only startup pass the source is fresh for 24h while
    # roots that landed nothing wait — the healthy roots keep their
    # own fresh rows, so the retry walks exactly the failures
    n2 = {"i": 0}

    def _canary_with_error(**k):
        n2["i"] += 1
        # 3 healthy, 1 error — healthy canary, one real failure
        if n2["i"] <= 3:
            return {"status": "ok", "ticker": k.get("ticker")}
        return {"status": "error", "ticker": k.get("ticker"),
                "error": "simulated timeout"}

    monkeypatch.setattr(se2, "sync", _canary_with_error)
    res3 = se2.sync_all(force=True)
    assert res3["status"] == "partial" and res3["errors"] == 2
    assert res3["ok"] == 3
    assert "fonte leu atualizada" not in (res3.get("detail") or "")
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert (row["synced_at"] or "") == "", (
            "a walk with hard root errors must not stamp the source "
            "fresh — the failed roots would wait out the 24h window")
    finally:
        conn.close()

    # [1.0.0.51] openai's P2 verification ask on the 50 reviews — a
    # walk containing a 404/no-proventos root BESIDE a valid [] root
    # still stamps: the 404 is the endpoint's own answer (the empty
    # bucket, never errors), the valid [] is the healthy canary
    n3 = {"i": 0}

    def _canary_with_404_and_valid_empty(**k):
        n3["i"] += 1
        if n3["i"] == 1:
            return {"status": "empty", "ticker": k.get("ticker"),
                    "http_status": 404}
        if n3["i"] == 2:
            return {"status": "empty", "ticker": k.get("ticker")}
        return {"status": "ok", "ticker": k.get("ticker")}

    monkeypatch.setattr(se2, "sync", _canary_with_404_and_valid_empty)
    res4 = se2.sync_all(force=True)
    assert res4["errors"] == 0, res4
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert (row["synced_at"] or "") != "", (
            "a 404/no-proventos root beside a valid [] root stamps — "
            "the 404 never feeds the errors counter")
    finally:
        conn.close()

    # [1.0.0.17] …and THE MINORITY-CANARY WALK (the user's own 14:51
    # shape: 2 ok / 73 degraded — the healthy minority proves the
    # source alive; the permanent-'""' roots retry on the next pass)
    # STAMPS NOW: the majority gate was the unreachable demand
    m = {"i": 0}

    def _two_ok_rest_degraded(**k):
        m["i"] += 1
        return ({"status": "ok", "ticker": k.get("ticker")}
                if m["i"] <= 2 else
                {"status": "degraded", "ticker": k.get("ticker")})

    monkeypatch.setattr(se2, "sync", _two_ok_rest_degraded)
    res3 = se2.sync_all(force=True)
    assert res3["ok"] == 2 and res3["degraded"] == 3
    assert res3["ok"] < res3["degraded"]      # the minority shape
    # the partial verdict discloses the stamp
    assert "fonte leu atualizada" in res3.get("detail", "")
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        # THE CANARY STAMPS — the 2/73 walk reads fresh
        assert (row["synced_at"] or "") != ""
    finally:
        conn.close()


def test_an_empty_answer_writes_its_own_root_row(monkeypatch):
    """[1.0.0.16] THE EMPTY ROOT'S OWN ROW — an HTTP 400/404 (the
    endpoint itself does not know the issuer) or a valid [] answer is
    a REAL no-data verdict, and the row it now writes (0/0/0) makes
    the root fresh for 24h: the incremental skip treats it like any
    answered root instead of re-fetching it on EVERY walk (the
    junk-wall burns: one fetch per root per run, forever). A second
    force=False pass SKIPS it; the degraded payload still writes
    nothing (the next pass retries those, by design)."""
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=404,
                                                  raises=True))
    res = se2.sync(ticker="ZZZZ", force=True)
    assert res["status"] == "empty" and res["http_status"] == 404
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT ticker, synced_at, cash_count FROM sync_state"
            " WHERE ticker = 'ZZZZ'").fetchone()
        assert row is not None                  # the empty root's row
        assert (row["synced_at"] or "") != ""
        assert row["cash_count"] == 0
    finally:
        conn.close()
    # the incremental skip reads it — the root is fresh, and the REAL
    # sync answers "skipped" on the row it now owns
    assert "ZZZZ" in se2._root_last_sync()
    res2 = se2.sync(ticker="ZZZZ", force=False)
    assert res2["status"] == "skipped"

    # the []-list answer rides the same stamp
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res3 = se2.sync(ticker="YYYY", force=True)
    assert res3["status"] == "empty"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = 'YYYY'").fetchone()
        assert row is not None and (row["synced_at"] or "") != ""
    finally:
        conn.close()

    # the degraded payload STILL writes nothing — the outage signature
    # is never a per-issuer verdict; the next pass retries it
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='""',
                                                  json_value=""))
    res4 = se2.sync(ticker="XXXX", force=True)
    assert res4["status"] == "degraded"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = 'XXXX'").fetchone()
        assert row is None
    finally:
        conn.close()


def test_the_probe_asks_with_the_liquid_ticker(monkeypatch):
    """[1.0.0.16] THE PROBE WEARS THE LIQUID TICKER — the user's read
    ("shouldnt it be PETR3 and PETR4 and not PETR"): the endpoint
    answers per ISSUING ROOT (issuingCompany=PETR serves PETR3/PETR4/
    PETR11 at once), and PETR4[:4] = PETR — so the probe's REQUEST is
    byte-identical to the walk's own PETR root fetch. Pinned: the
    built params carry issuingCompany=PETR (the root).
    [1.0.0.57] THE NOTE NO LONGER NAMES THE TICKER — the user's own
    report ("also there is always this error about PETR4, check fix
    or remove this warning, PETR - PETR3 - PETR4 i dont know what
    should you look for in that db"): the 16 shape's "sonda PETR4
    falhou" read as a PETR4 data problem. The note now explains WHAT
    the probe is — a health check on the SOURCE ("a fonte…", "sonda
    de saúde") — and the ticker stays out of the user's face (the
    request shape keeps it, the code comment documents it)."""
    import base64 as _b64
    import json as _json
    asked: dict = {}

    def _fake_get(url, timeout=None, headers=None):
        asked["url"] = url
        return _FakeResp(text='[{"a": 1}]', json_value=[{"a": 1}])

    monkeypatch.setattr(se2.httpx, "get", _fake_get)
    assert se2._PROBE_ISSUER == "PETR4"
    alive, note = se2._probe_source_alive()
    assert alive is True
    assert "sonda de saúde" in note, (
        "the note must explain the probe is a HEALTH CHECK on the "
        "source — the user's 57 report could not know what PETR4 "
        "had to do with their dividends db", note)
    assert "PETR4" not in note, (
        "the ticker never leads the note anymore (the 57 report: "
        "'i dont know what should you look for in that db')", note)
    assert "a fonte respondeu" in note, note
    # the request itself carries the ROOT — the same bytes the walk sends
    b64 = asked["url"].rsplit("/", 1)[-1]
    params = _json.loads(_b64.b64decode(b64))
    assert params["issuingCompany"] == "PETR"


# ── [1.0.0.17] THE PERMANENT-DEGRADED ROUND — the marker's canary, the
# non-destructive stamp, the all-404 purge, the non-list body and the
# guarded no-op arm (the user's report: "with that, b3_dividends will
# always be like that, always there will be a warning").
# ────────────────────────────────────────────────────────────────────────────

def test_a_transient_404_never_zeroes_a_roots_own_counts(monkeypatch):
    """[1.0.0.17 → 1.0.0.18] THE NON-DESTRUCTIVE STAMP (deepseek's P2 —
    the 1.0.0.16 stamp could answer "fresh, 0 rows" over a root that
    still carries its events): a transient 400/404 on a root that HAS
    data keeps its counts. [1.0.0.18] THE NO-DATA FRESHNESS CONTRACT
    (deepseek's P2 answer): the 400/404 is a FAILED REFRESH, not a
    consultation — the row now stays COMPLETELY untouched (counts AND
    synced_at; the old UPDATE advanced the ts and marked stale data
    fresh for 24h while nothing was refreshed); the next pass retries
    the root. A valid [] (a 200 answer) still records the
    consultation: counts stay, only synced_at advances; a row-less
    root (or a prior 0/0/0 row) gets the empty stamp as before."""
    from datetime import datetime as _dt
    from datetime import timedelta as _td
    old_ts = (_dt.now() - _td(hours=2)).isoformat()
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count,"
            " stock_count, sub_count) VALUES (?, ?, 26, 6, 0)",
            ("PETR", old_ts))
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=404,
                                                  raises=True))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "empty" and res["http_status"] == 404
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at, cash_count, stock_count, sub_count"
            " FROM sync_state WHERE ticker = 'PETR'").fetchone()
        # THE DATA STAYS — never "fresh, 0 rows" over real events
        assert (row["cash_count"], row["stock_count"],
                row["sub_count"]) == (26, 6, 0)
        # [1.0.0.18] THE FAILED REFRESH NEVER READS AS FRESH — the
        # row is completely untouched (the 2h-old ts survives: the
        # next pass retries this root instead of skipping it 24h)
        assert (row["synced_at"] or "") == old_ts
    finally:
        conn.close()

    # …but a valid [] (a 200 answer — the endpoint speaking
    # authoritatively) still records the consultation: counts stay,
    # only synced_at advances
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res2 = se2.sync(ticker="PETR", force=True)
    assert res2["status"] == "empty"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at, cash_count FROM sync_state"
            " WHERE ticker = 'PETR'").fetchone()
        assert row["cash_count"] == 26          # the counts stay
        assert (row["synced_at"] or "") != old_ts   # the consult rode
    finally:
        conn.close()

    # the row-less root still gets the plain empty stamp (0/0/0)
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=404,
                                                  raises=True))
    res3 = se2.sync(ticker="ZZZZ", force=True)
    assert res3["status"] == "empty"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT cash_count, stock_count, sub_count, synced_at"
            " FROM sync_state WHERE ticker = 'ZZZZ'").fetchone()
        assert row is not None
        assert (row["cash_count"], row["stock_count"],
                row["sub_count"]) == (0, 0, 0)
        assert (row["synced_at"] or "") != ""
    finally:
        conn.close()


def test_a_stale_root_never_serves_as_the_canary(tmp_path, monkeypatch):
    """[1.0.0.18] openai's P1-A — THE STALE-ROOT CANARY: sync_all's
    prefilter selects a root older than 24h, but sync()'s own skip
    path answered "skipped" for ANY existing row (age-blind) — the
    stale root rode the ok bucket WITHOUT a fetch and a walk that
    verified NOTHING could stamp the source fresh on the ghost. The
    worker now FORCE-fetches every root the prefilter selected: the
    fetch happens, and a 404 no-data answer over the data-bearing
    root leaves the row untouched (the failed-refresh contract) —
    the stale row's own ts can never serve as the canary (a 404-
    empty is not healthy evidence either)."""
    _hermetic(monkeypatch, ["PETR4"])
    from datetime import datetime as _dt
    from datetime import timedelta as _td
    old_ts = (_dt.now() - _td(hours=25)).isoformat()
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count,"
            " stock_count, sub_count) VALUES (?, ?, 26, 6, 0)",
            ("PETR", old_ts))
        conn.commit()
    finally:
        conn.close()

    asked: list[str] = []

    def _fake_get(url, timeout=None, headers=None):
        asked.append(url)
        return _FakeResp(status_code=404, raises=True)

    monkeypatch.setattr(se2.httpx, "get", _fake_get)
    res = se2.sync_all(force=False)        # the incremental default
    assert res["total"] == 1               # PETR selected as stale
    assert len(asked) == 1                 # THE FETCH HAPPENED — no
                                           # skipped-over-a-stale-row
    assert res["ok"] == 1                  # the empty still counts ok
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at, cash_count FROM sync_state"
            " WHERE ticker = 'PETR'").fetchone()
        # the failed refresh left the stale row untouched
        assert row["synced_at"] == old_ts
        assert row["cash_count"] == 26
        # NO HEALTHY CANARY — a 404-empty never stamps the source
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None and (row["synced_at"] or "") == ""
    finally:
        conn.close()

    # …and the recovered answer (a real [] list) both fetches AND
    # stamps: the healthy canary is a healthy ANSWER, never a ghost
    # row — the walk re-selects the still-stale PETR, the []
    # consult advances its ts, and the marker stamps fresh
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res2 = se2.sync_all(force=False)
    assert res2["ok"] == 1
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None and (row["synced_at"] or "") != ""
    finally:
        conn.close()


def test_the_slow_probe_keeps_the_identity_and_purges_the_stragglers(
        tmp_path, monkeypatch):
    """[1.0.0.18] z.ai's P1 + P2 — THE PRODUCTION-SHAPED BREAKER: the
    probe is a real GET with a 4s timeout, and the futures completing
    DURING that window are done() at _abort's split — the old drain
    only iterated done_futs, so those futures' fetches ran and their
    results counted NOWHERE (z.ai's stress: a 50ms probe broke the
    identity in 149/150 runs), and the old in-pool purge never saw
    their roots (n=40 → 5 surviving junk stamps). Pinned with a
    deliberately SLOW probe (the instant monkeypatched probes the
    other pins ride structurally cannot catch this shape): the
    abort-time snapshot + the final drain keep the identity whole,
    and the pool-exit purge over drained ∪ straggler roots leaves
    ZERO 0/0/0 stamps behind."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])

    def _slow_probe():
        time.sleep(0.05)       # the production shape: a real GET window
        return (False, "sonda PETR4: HTTP 404")

    monkeypatch.setattr(se2, "_probe_source_alive", _slow_probe)

    def _all_404(ticker="", force=False, trace_id=""):
        time.sleep(0.005)
        return {"status": "empty", "ticker": ticker, "http_status": 404}

    monkeypatch.setattr(se2, "sync", _all_404)
    res = se2.sync_all(force=True)
    assert "breaker" in res
    # THE IDENTITY — completed + in-flight + not-started == everyone,
    # under the probe's own latency (the done-at-split futures drained)
    assert (res["breaker_completed"] + res["breaker_inflight"]
            + res["breaker"]) == 40
    assert res["breaker_completed"] >= se2._BREAKER_LIMIT
    # and no healthy canary answered — the poison row stays
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None and (row["synced_at"] or "") == ""
        # THE STRAGGLER PURGE — every 0/0/0 stamp of this run is gone
        # (drained ledger ∪ the never-drained stragglers' roots)
        roots = conn.execute(
            "SELECT ticker FROM sync_state"
            " WHERE ticker != ?", (se2._BULK_MARKER,)).fetchall()
        assert roots == []
    finally:
        conn.close()


def test_the_aborted_all_404_run_purges_its_empty_stamps(
        tmp_path, monkeypatch):
    """[1.0.0.17] THE ALL-404 PURGE (openai's P1 — the per-root empty
    stamps of an aborted endpoint-changed run never outlive the abort):
    15 http-marked empties trip their own streak, the dead probe keeps
    the abort, and THIS run's 0/0/0 root rows are DELETED (the endpoint
    answered 400/404 for everyone it was asked — those stamps are the
    endpoint's junk, not per-issuer verdicts). Without the purge the
    failure is cumulative: batch after batch fresh-for-24h until a
    no-op run stamps the source fresh over a dead endpoint.
    The universe is EXACTLY 15 roots — the trip fires on the last
    future of the walk, so every stamp the run wrote is covered."""
    _hermetic(monkeypatch, [f"T{i:03d}" for i in range(15)])
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(status_code=404,
                                                  raises=True))
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (False, "sonda PETR4: HTTP 404"))
    res = se2.sync_all(force=True)
    assert "breaker" in res
    assert "endpoint pode ter mudado" in res["detail"]
    conn = se2.connect(read_only=True)
    try:
        # the marker is the honest poison row (no canary, aborted)
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None and (row["synced_at"] or "") == ""
        # THE PURGE — every root's 0/0/0 stamp is GONE (the abort
        # invalidated them; the next pass re-walks exactly these)
        roots = conn.execute(
            "SELECT ticker FROM sync_state"
            " WHERE ticker != ?", (se2._BULK_MARKER,)).fetchall()
        assert roots == []
    finally:
        conn.close()

    # …and the RECOVERED source re-stamps on the next pass: the same
    # 15 roots answer 200 [] now (a real no-proventos verdict — with
    # its own row, fresh for 24h) and the walk completes
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res2 = se2.sync_all(force=True)
    assert res2["status"] == "ok" and res2["ok"] == 15
    conn = se2.connect(read_only=True)
    try:
        stamped = conn.execute(
            "SELECT COUNT(*) AS n FROM sync_state"
            " WHERE ticker != ?", (se2._BULK_MARKER,)).fetchone()
        assert stamped["n"] == 15        # every root owns its row again
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert (row["synced_at"] or "") != ""   # the healthy stamp
    finally:
        conn.close()


def test_an_unexpected_non_list_body_answers_error_no_stamp(monkeypatch):
    """[1.0.0.17] openai's P2.1 — an UNEXPECTED non-list JSON body
    (null · {} · an error object · 0) is NOT a no-data answer: it is a
    shape the endpoint never served for a real issuer, and 1.0.0.16's
    stamp made the old permissiveness consequential (24h of false
    freshness over an unreadable answer). A shape change now answers
    "error" — no row, the next pass retries. The []-list stays the
    real empty (its own row, fresh for 24h)."""
    # null — valid JSON, but not a list
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="null",
                                                  json_value=None))
    res = se2.sync(ticker="AAAA", force=True)
    assert res["status"] == "error"
    assert "shape" in res["error"].lower()

    # {} — an error object, still not a list
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="{}",
                                                  json_value={}))
    res2 = se2.sync(ticker="BBBB", force=True)
    assert res2["status"] == "error"
    assert "shape" in res2["error"].lower()

    conn = se2.connect(read_only=True)
    try:
        for tk in ("AAAA", "BBBB"):
            row = conn.execute(
                "SELECT synced_at FROM sync_state WHERE ticker = ?",
                (tk,)).fetchone()
            assert row is None, tk       # NO stamp over an unreadable
                                         # answer — the next pass
                                         # retries it
    finally:
        conn.close()

    # the []-list stays the REAL empty — its own row, fresh 24h
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res3 = se2.sync(ticker="CCCC", force=True)
    assert res3["status"] == "empty"
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state WHERE ticker = 'CCCC'"
        ).fetchone()
        assert row is not None and (row["synced_at"] or "") != ""
    finally:
        conn.close()


def test_the_all_junk_universe_answers_the_honest_zero(tmp_path,
                                                       monkeypatch):
    """[1.0.0.17] THE NO-OP ARM, GUARDED (openai's P2.2 — the arm used
    to stamp the source fresh UNCONDITIONALLY, so an all-junk universe
    or a poisoned-skip set could read as a verified walk): a universe
    where every root falls to the shape gate answers the honest zero —
    NO marker stamp, the filtered count disclosed, and the source keeps
    its previous state (a fresh walk needs at least one verified
    root). The genuinely-fresh no-op (skipped > 0) keeps its own stamp
    (the incremental-skip pin above)."""
    _hermetic(monkeypatch, ["8011", "0000", "2ª N", "468-X"])
    called: list[str] = []
    monkeypatch.setattr(se2, "sync",
                        lambda **k: called.append(k.get("ticker")) or
                        {"status": "empty", "ticker": k.get("ticker")})
    res = se2.sync_all(force=False)
    assert called == []                    # nobody walked — all junk
    assert res["total"] == 0 and res["skipped"] == 0
    assert res["status"] == "ok"
    assert res["filtered_roots"] == 4      # the honest disclosure
    assert "nada verificado" in res.get("detail", "")
    # NO marker row — the source keeps its previous state. On a fresh
    # machine the walk never even OPENS the db (the no-op arm with
    # nothing verified stamps nothing — the dividends.db a real walk
    # would create stays absent)
    from pathlib import Path as _P
    db_file = _P(tmp_path) / "b3" / "dividends.db"
    if db_file.exists():
        conn = se2.connect(read_only=True)
        try:
            rows = conn.execute(
                "SELECT COUNT(*) AS n FROM sync_state").fetchone()
            assert rows["n"] == 0
        finally:
            conn.close()
    else:
        # the honest zero on a fresh machine: the db itself stays
        # absent (nothing was verified, nothing was stamped)
        assert not db_file.exists()


# ── [1.0.0.19] THE REVIEW ROUND — the prefilter's own evidence for the
# marker's canary (openai's P2), and the alive probe that resets every
# streak (deepseek's P2-4). ──────────────────────────────────────────────────

def test_a_mixed_run_stamps_on_the_prefilters_own_evidence(
        tmp_path, monkeypatch):
    """[1.0.0.19] openai's P2 — THE MIXED RUN'S FALSE NEGATIVE: the
    prefilter's verified-fresh roots never fed the marker's canary
    (healthy_ok counted only the FETCHED answers), so a walk whose
    fresh half was SKIPPED (<24h rows — evidence a prior completed
    walk already verified) and whose attempted half answered degraded
    (the permanent-'""' machine's own daily shape) wrote the POISON
    row over evidence the skip itself owned. The canary is now SEEDED
    with the prefilter's skipped count: the mixed walk stamps — and
    the same all-degraded walk WITHOUT the fresh root keeps the poison
    row (the marker still needs at least one healthy answer)."""
    _hermetic(monkeypatch, ["PETR4", "VALE3", "ITUB4"])
    from datetime import datetime as _dt
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        # PETR answered <24h ago — the prefilter's own verified-fresh
        # evidence (a row only a healthy answer writes: real counts,
        # a fresh ts)
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count,"
            " stock_count, sub_count) VALUES (?, ?, 26, 6, 0)",
            ("PETR", _dt.now().isoformat()))
        conn.commit()
    finally:
        conn.close()

    called: list[str] = []

    def _all_degraded(**k):
        called.append(k.get("ticker"))
        return {"status": "degraded", "ticker": k.get("ticker")}

    monkeypatch.setattr(se2, "sync", _all_degraded)

    res = se2.sync_all(force=False)        # the incremental default
    # the mixed shape: PETR skipped (fresh), the stale pair attempted
    assert sorted(called) == ["ITUB", "VALE"]
    assert res["skipped"] == 1
    assert res["degraded"] == 2 and res["ok"] == 0
    assert res["status"] == "partial"
    # the partial verdict discloses the carried stamp
    assert "fonte leu atualizada" in res.get("detail", "")
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        # THE PREFILTER'S OWN EVIDENCE STAMPS — never a poison row over
        # a root the skip itself verified fresh
        assert (row["synced_at"] or "") != ""
    finally:
        conn.close()

    # the negative control: the SAME all-degraded walk with NO fresh
    # root (no skip evidence to seed the canary) keeps the poison row
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: ["VALE3",
                                                          "ITUB4"])
    res2 = se2.sync_all(force=True)
    assert res2["degraded"] == 2
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None and (row["synced_at"] or "") == ""
    finally:
        conn.close()


def test_an_alive_probe_resets_the_http_empty_streak_and_finishes(
        tmp_path, monkeypatch):
    """[1.0.0.14 → 1.0.0.19] THE 404-WALL REVIVAL (deepseek's P2-4's
    own observable half): 40 issuers all answering HTTP 404 — the
    http-empty streak trips at 15, the probe answers ALIVE (issuers
    without a proventos page, not a dead source), and the revival
    RESETS the streak: the walk CONTINUES to the very end, tripping
    again at exactly the NEXT 15 (the probe count is the reset's own
    witness — a stale streak would re-probe on every future answer),
    never aborting. The pure-404 walk still never stamps the source:
    an http-empty is an ok VERDICT but never the canary."""
    issuers = [f"T{i:03d}" for i in range(40)]
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: issuers)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bridge_tickers", lambda: [])
    monkeypatch.setattr(se2, "_etf_roots", lambda: [])
    monkeypatch.setattr(se2, "_probe_source_alive",
                        lambda: (True, "sonda PETR4: a fonte respondeu"))
    n = {"i": 0}

    def _all_404(ticker="", force=False, trace_id=""):
        n["i"] += 1
        return {"status": "empty", "ticker": ticker, "http_status": 404}

    monkeypatch.setattr(se2, "sync", _all_404)
    res = se2.sync_all(force=True)
    # the revival carried the walk — every issuer attempted, no abort
    assert "breaker" not in res
    assert res["total"] == 40 and res["ok"] == 40
    assert n["i"] == 40                     # nobody left untried
    # THE RESET'S OWN WITNESS — trips at exactly the 15th and the 30th
    # http-empty (a streak left standing would re-probe on every
    # answer after it: probes would ride toward 26, never 2)
    assert res.get("probes", 0) == 2
    assert res["http_empty"] == 40          # the disclosure says the split
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        # the pure-404 walk keeps the poison row — no canary answered
        assert row is not None and (row["synced_at"] or "") == ""
    finally:
        conn.close()


# ── sync()'s own parse: the empty-payload answer ─────────────────────────────

class _FakeResp:
    """A minimal httpx.Response stand-in for the parse section (HTTP
    200 + the raise_for_status / json / text surface sync() reads).
    [1.0.0.14] `status_code`/`raises` — an HTTPStatusError answer for
    the 400/404 classification pin."""

    def __init__(self, text: str = "", json_value=None,
                 json_raises: bool = False, status_code: int = 200,
                 raises: bool = False):
        self.status_code = status_code
        self.text = text
        self._json_value = json_value
        self._json_raises = json_raises
        self._raises = raises

    def raise_for_status(self):
        if self._raises:
            raise se2.httpx.HTTPStatusError(
                f"{self.status_code} for test",
                request=se2.httpx.Request("GET", "https://test"),
                response=se2.httpx.Response(self.status_code,
                                            request=se2.httpx.Request(
                                                "GET", "https://test")))
        return None

    def json(self):
        if self._json_raises:
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
        return self._json_value


def test_the_empty_payload_answer_classifies_as_degraded_not_ok(
        monkeypatch):
    """[1.0.0.8-fix → 1.0.0.9 openai P2] THE DEGRADED SPLIT — live-
    verified 2026-12-17: B3's GetListedSupplementCompany currently
    answers HTTP 200 with the 2-byte body '""' for every issuer (the
    upstream degradation the module's own docstring names). The old
    classification called it "empty" (counted as ok in sync_all) — a
    full-outage run could report ok / 2,045 ok / 0 errors while not a
    row landed. NOW the string-valued empty body answers "degraded"
    (its own bucket, never ok); a valid LIST-valued empty ([]) stays
    "empty" (a real no-dividend answer). Pinned for BOTH degraded
    shapes: the 0-byte body and the live '""' body."""
    # the 0-byte/whitespace body — the degraded answer
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="",
                                                  json_raises=True))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "degraded"   # NOT "error", NOT "empty"
    assert res["ticker"] == "PETR"
    assert "degradation" in res["error"]

    # the live 2-byte body '""': valid JSON whose value IS the empty
    # string — the degradation itself
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='""',
                                                  json_value=""))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "degraded"   # NOT "empty", NOT "error"
    assert "degradation" in res["error"]

    # the VALID empty list — a real no-dividend answer, ok as ever
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="[]",
                                                  json_value=[]))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "empty"      # a valid answer, counted as ok
    assert res["ticker"] == "PETR"


# ── [1.0.0.9] openai P1 — THE IDENTITY FIX (the review's top finding) ────────

def _mk_isin_catalog(root: Path, pairs: list[tuple[str, str]]) -> None:
    """A synthetic instruments catalog WITH the (TckrSymb, ISIN) pairs
    the identity map reads (the resolver's own source)."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    conn = connect("instruments", read_only=False)
    try:
        ensure_schema(conn, "instruments", ["TckrSymb", "ISIN"])
        conn.executemany(
            "INSERT INTO instruments (TckrSymb, ISIN) VALUES (?, ?)",
            pairs)
        conn.commit()
    finally:
        conn.close()


def test_the_bulk_rows_land_under_their_own_class_ticker(tmp_path,
                                                         monkeypatch):
    """[1.0.0.9] openai P1 — THE INTEGRATION PIN: a bulk fetch for the
    issuing ROOT 'PETR' (the dedup the speed win owns) carries events
    whose ISINs identify PETR4 (BRPETRACNPR6) and PETR3
    (BRPETRACNOR1); every stored row lands under its OWN class ticker
    — the canonical `WHERE ticker = 'PETR4'` read (what every company
    page rides) FINDS the bulk pass's data. The old code stored
    everything under 'PETR': the pages read nothing while the sync
    claimed ok. company_info lands under the root AND each class."""
    # the ISIN→ticker catalog the resolver reads
    _mk_isin_catalog(tmp_path, [
        ("PETR4", "BRPETRACNPR6"), ("PETR3", "BRPETRACNOR1")])
    # reset the module-level map cache (another test may have built it)
    monkeypatch.setattr(se2, "_ISIN_TICKERS", None)

    # the fake proventos answer for the ROOT fetch: two cash events
    # (one per class), one stock dividend, one subscription — each
    # carrying the class's own ISIN
    payload = [{
        "code": "PETR", "codeCVM": "9512", "tradingName": "PETROBRAS",
        "segment": "OIL & GAS", "stockCapital": "80",
        "cashDividends": [
            {"assetIssued": "BRPETRACNPR6", "label": "JRS CAP PROP",
             "approvedOn": "15/12/2026", "lastDatePrior": "22/12/2026",
             "rate": "2,40", "paymentDate": "25/01/2027"},
            {"assetIssued": "BRPETRACNOR1", "label": "JRS CAP PROP",
             "approvedOn": "15/12/2026", "lastDatePrior": "22/12/2026",
             "rate": "1,80", "paymentDate": "25/01/2027"},
        ],
        "stockDividends": [
            {"isinCode": "BRPETRACNPR6", "label": "BONIF",
             "approvedOn": "10/12/2026", "lastDatePrior": "18/12/2026",
             "factor": "10,00"},
        ],
        "subscriptions": [
            {"isinCode": "BRPETRACNOR1", "label": "SUB",
             "approvedOn": "05/12/2026", "lastDatePrior": "12/12/2026",
             "percentage": "20,00", "priceUnit": "25,00"},
        ],
    }]
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(
                            text="x", json_value=payload))

    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "ok"
    assert res["cash_count"] == 2 and res["stock_count"] == 1
    assert res["sub_count"] == 1

    # THE IDENTITY: the canonical reads (WHERE ticker = ?) find the
    # rows through the CLASS tickers — PETR4's page reads PETR4's rows
    from data_sources.b3.dividends.catalog import connect
    conn = connect(read_only=True)
    try:
        cash = {r["ticker"] for r in conn.execute(
            "SELECT ticker FROM cash_dividends").fetchall()}
        assert cash == {"PETR4", "PETR3"}      # NOT {"PETR"}
        petr4 = conn.execute(
            "SELECT rate FROM cash_dividends WHERE ticker = 'PETR4'"
        ).fetchall()
        assert [r["rate"] for r in petr4] == [2.40]
        stock = {r["ticker"] for r in conn.execute(
            "SELECT ticker FROM stock_dividends").fetchall()}
        assert stock == {"PETR4"}
        subs = {r["ticker"] for r in conn.execute(
            "SELECT ticker FROM subscriptions").fetchall()}
        assert subs == {"PETR3"}
        # company_info: the root AND each resolved class
        info = {r["ticker"] for r in conn.execute(
            "SELECT ticker FROM company_info").fetchall()}
        assert info == {"PETR", "PETR4", "PETR3"}
        # the sync_state stays under the FETCH identity (the bulk loop's
        # dedup key)
        state = conn.execute(
            "SELECT ticker FROM sync_state").fetchall()
        assert [r["ticker"] for r in state] == ["PETR"]
    finally:
        conn.close()


def test_the_identity_falls_back_to_the_fetch_ticker_without_a_catalog(
        tmp_path, monkeypatch):
    """The honest degrade: no instruments catalog at all (the fresh
    install before b3-api-instruments' first sync) — the resolver
    answers an empty map and the rows keep the FETCH identity they
    were asked under (the old behavior; the honest "not yet
    addressable" state, never a crash)."""
    monkeypatch.setattr(se2, "_ISIN_TICKERS", None)
    # the empty catalog: _isin_tickers() answers {} (no instruments.db)
    payload = [{
        "code": "PETR", "codeCVM": "9512", "tradingName": "PETROBRAS",
        "cashDividends": [
            {"assetIssued": "BRPETRACNPR6", "label": "JRS",
             "approvedOn": "15/12/2026", "lastDatePrior": "22/12/2026",
             "rate": "2,40", "paymentDate": "25/01/2027"},
        ],
        "stockDividends": [], "subscriptions": [],
    }]
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(
                            text="x", json_value=payload))

    res = se2.sync(ticker="PETR4", force=True)
    assert res["status"] == "ok"
    from data_sources.b3.dividends.catalog import connect
    conn = connect(read_only=True)
    try:
        cash = {r["ticker"] for r in conn.execute(
            "SELECT ticker FROM cash_dividends").fetchall()}
        assert cash == {"PETR4"}     # the fetch ticker (no resolution)
    finally:
        conn.close()


# ── [1.0.0.9] openai P2 — the degraded aggregate (no all-green outage) ──────

def test_an_all_degraded_run_can_never_report_complete_success(
        tmp_path, monkeypatch):
    """[1.0.0.9] openai P2's aggregate regression: EVERY issuer answers
    the degraded '""' payload (the documented upstream outage) — the
    bulk result must NOT be able to report complete success: no rows
    landed, no sync_state was written, and the run says so (status
    partial + the degraded count, never ok / N ok / 0 errors)."""
    _hermetic(monkeypatch, ["PETR4"])
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='""',
                                                  json_value=""))
    res = se2.sync_all(force=True)
    assert res["total"] == 1
    assert res["ok"] == 0
    assert res["degraded"] == 1
    assert res["errors"] == 0
    assert res["status"] == "partial"   # NOT "ok" — the honest verdict
    # and nothing landed: no ISSUER sync_state row, no event row (the
    # [1.0.0.10] __bulk_run__ MARKER is the only row — the run's own
    # freshness stamp, never an issuer's)
    from data_sources.b3.dividends.catalog import connect
    conn = connect(read_only=True)
    try:
        rows = [r["ticker"] for r in conn.execute(
            "SELECT ticker FROM sync_state").fetchall()]
        assert rows == [se2._BULK_MARKER]
    finally:
        conn.close()


# ── [1.0.0.13] THE ISIN CACHE'S OWN ROOT KEY — the resolver chain ─────────────


def test_the_isin_cache_keys_by_the_resolved_root(tmp_path,
                                                 monkeypatch):
    """[1.0.0.13] z.ai's 1.0.0.12 P2-4c + claude's P3-10 — the
    _ISIN_TICKERS cache is root-keyed, but the key used to read
    cfg.database_root ALONE: the resolver chain puts WEBUI_DATA_ROOT
    FIRST (it beats DATABASE_ROOT), so one process walking two env
    roots keyed them as the SAME string and could serve root A's
    identity map inside root B. The key now reads resolve_data_root()
    — two roots in one process, two keys, a rebuild per root."""
    import data_sources.b3.dividends.sync_engine as se
    from data_sources._base.catalog import resolve_data_root

    root_a = tmp_path / "rootA"
    root_b = tmp_path / "rootB"
    root_a.mkdir()
    root_b.mkdir()

    def _mk_isin_catalog(root: Path, tk: str, isin: str) -> None:
        """A synthetic instruments catalog at the GIVEN root through
        the real catalog machinery (the resolved root's own file)."""
        from data_sources.b3.api.catalog import connect, ensure_schema
        monkeypatch.setattr("core.config.cfg.database_root", str(root),
                            raising=False)
        conn = connect("instruments", read_only=False)
        try:
            ensure_schema(conn, "instruments", ["TckrSymb", "ISIN"])
            conn.execute("DELETE FROM instruments")
            conn.execute("INSERT INTO instruments (TckrSymb, ISIN)"
                         " VALUES (?, ?)", (tk, isin))
            conn.commit()
        finally:
            conn.close()

    # root A: PETR4's catalog (cfg.database_root — the DATABASE_ROOT
    # arm of the chain)
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    _mk_isin_catalog(root_a, "PETR4", "BRPETRACNPR6")
    se._ISIN_TICKERS = None                # cold cache
    m_a = se._isin_tickers()
    assert m_a == {"BRPETRACNPR6": "PETR4"}
    assert se._ISIN_TICKERS_ROOT == str(resolve_data_root()[0])

    # root B rides the ENV root (the precedence the OLD key missed —
    # same cfg.database_root, DIFFERENT resolved root): the cache must
    # REBUILD from root B's own catalog, never serve root A's map
    _mk_isin_catalog(root_b, "VALE3", "BRVALEACNPR3")
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(root_b))
    m_b = se._isin_tickers()
    assert str(root_b) == str(resolve_data_root()[0])
    assert se._ISIN_TICKERS_ROOT == str(root_b)
    assert m_b == {"BRVALEACNPR3": "VALE3"}


def test_the_listed_portal_ladder_recovers_the_transient_403(
        monkeypatch):
    """[1.0.0.49] THE LISTED-COMPANIES LADDER — the boot-burst
    report's B3 half: the boot pass fired b3_dividends' 6-worker walk
    beside b3-index's constituents as CONCURRENT groups against the
    ONE sistemaswebb3-listados portal, every root answered 403, the
    walk came home all-degraded and the __bulk_run__ poison row wrote
    "Último Sync —" forever. The walk now rides ONE host chain (pinned
    in test_sync_registry) and EVERY fetch retries a 403/429/5xx twice
    with the family's growing sleep (4s · 10s) under the FULL browser
    shape (the bare "Mozilla/5.0" UA was its own bot tell) — a
    transient rate-limit verdict recovers INSIDE the same root's
    fetch, never poisons the walk."""
    calls: list[dict] = []

    class _Resp:
        def __init__(self, code):
            self.status_code = code

    def _fake_get(url, timeout=None, headers=None):
        calls.append({"url": url, "timeout": timeout,
                      "headers": headers or {}})
        # the WAF's transient verdict: 403, 403, then the real answer
        if len(calls) < 3:
            return _Resp(403)
        return _Resp(200)

    sleeps: list[float] = []
    monkeypatch.setattr(se2.httpx, "get", _fake_get)
    monkeypatch.setattr(se2.time, "sleep", sleeps.append)

    resp = se2._fetch_listed("https://portal/x", 8.0)

    assert resp.status_code == 200            # the ladder recovered
    assert len(calls) == 3, calls             # 403, 403, 200
    assert sleeps == [4.0, 10.0], sleeps       # the growing family sleep
    # the browser shape rode every attempt (the full header set, not
    # the bare "Mozilla/5.0" UA)
    ua = calls[0]["headers"]["User-Agent"]
    assert "Chrome" in ua and "AppleWebKit" in ua
    assert calls[0]["headers"]["Referer"] == \
        "https://sistemaswebb3-listados.b3.com.br/"


def test_the_listed_portal_ladder_fails_the_verdict_that_survives(
        monkeypatch):
    """[1.0.0.49] the honest ceiling — a 403 that survives both
    retries answers to the caller as the LAST response (the caller's
    own buckets own the semantics: the error/degraded classification,
    the breaker's domain); a transport error that survives the ladder
    raises (the same httpx exception class the walk always caught)."""
    class _Resp:
        status_code = 403

    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _Resp())
    monkeypatch.setattr(se2.time, "sleep", lambda s: None)
    resp = se2._fetch_listed("https://portal/x", 8.0)
    assert resp.status_code == 403            # the last answer, honest

    def _boom(*a, **k):
        raise se2.httpx.ConnectError("wifi left the building")

    monkeypatch.setattr(se2.httpx, "get", _boom)
    with pytest.raises(se2.httpx.ConnectError):
        se2._fetch_listed("https://portal/x", 8.0)


def test_a_timeout_never_rides_the_ladder_57(monkeypatch):
    """[1.0.0.57] THE USER'S REPORT ("[b3_div] never finishes as it
    tries to fetch everything and its slow" — the log: every root
    answered ReadTimeout after ~38s, 6 workers × 15 roots ≈
    two-and-a-half minutes before the breaker tripped): the 49 ladder
    was built for the portal's 403/429 RATE-LIMIT verdicts — fast
    answers that deserve politeness sleeps and second listens. A
    ReadTimeout is the source HANGING, and the 56 shape retried it
    twice with the family sleeps (3×8s + 4s + 10s = 38s per root —
    the exact wall the user watched). A timeout now raises after the
    FIRST attempt: the circuit breaker + the health probe own the
    source-level verdict, and a dead source aborts in ~25s instead of
    ~150s. Pinned: ONE httpx.get call, ZERO sleeps, the very
    exception class raised through."""
    calls: list[int] = []
    sleeps: list[float] = []

    def _hang(*a, **k):
        calls.append(1)
        raise se2.httpx.ReadTimeout("the portal hung")

    monkeypatch.setattr(se2.httpx, "get", _hang)
    monkeypatch.setattr(se2.time, "sleep", sleeps.append)

    with pytest.raises(se2.httpx.ReadTimeout):
        se2._fetch_listed("https://portal/x", 8.0)

    assert calls == [1], (
        "a timeout answers after the FIRST attempt — the ladder is "
        "the rate-limit family's, never the hanging source's", calls)
    assert sleeps == [], (
        "no politeness sleep after a hang: the breaker owns the "
        "source-level verdict", sleeps)


def test_a_connect_error_keeps_its_ladder_seat_57(monkeypatch):
    """[1.0.0.57] the timeout cut is SURGICAL — a ConnectError (wifi
    left the building mid-ladder, a TRANSIENT transport shape the 49
    ladder owns) keeps its retries: only httpx.TimeoutException
    raises first-attempt. The distinction is the ladder's own design
    (a refused connect can be the router warming up; a read timeout on
    an endpoint that answers healthy in <1s is the source gone)."""
    calls: list[int] = []
    sleeps: list[float] = []

    class _Resp:
        status_code = 200

    def _flaky(*a, **k):
        calls.append(1)
        if len(calls) < 2:
            raise se2.httpx.ConnectError("blip")
        return _Resp()

    monkeypatch.setattr(se2.httpx, "get", _flaky)
    monkeypatch.setattr(se2.time, "sleep", sleeps.append)
    resp = se2._fetch_listed("https://portal/x", 8.0)
    assert resp.status_code == 200
    assert len(calls) == 2 and sleeps == [4.0], (calls, sleeps)


def test_the_errors_tolerance_stamps_the_real_machine_walk_60(
        tmp_path, monkeypatch):
    """[1.0.0.60] THE ERRORS TOLERANCE (the user's own startup report:
    1317 ok / 74 degraded / 7 errors over 1398 emitters left
    b3_dividends "desatualizado" and every boot re-walked the whole
    universe — the .50 errors clause was written for the
    dominated-by-errors shape, but a 0.5% timeout tail is the real
    machine). A completed walk whose hard errors are a small
    minority (≤2%, capped at 25) still stamps fresh; the errored
    roots keep no row so the incremental pass retries exactly them.
    A run dominated by errors keeps the poison row as ever."""
    _hermetic(monkeypatch, [f"TK{i:02d}4" for i in range(100)])
    n = {"i": 0}

    def _with_a_small_error_tail(**k):
        n["i"] += 1
        # 98 healthy + 2 hard errors over 100 issuers — the user's
        # 1317/7 shape, miniature (2% is exactly the tolerance)
        if n["i"] in (50, 51):
            return {"status": "error", "ticker": k.get("ticker"),
                    "error": "ReadTimeout"}
        return {"status": "ok", "ticker": k.get("ticker")}

    monkeypatch.setattr(se2, "sync", _with_a_small_error_tail)
    res = se2.sync_all(force=True)
    assert res["status"] == "partial" and res["ok"] == 98
    assert res["errors"] == 2
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        # the small-tail walk STAMPS — never "desatualizado" over a
        # 98% healthy walk (the user's own boot report)
        assert (row["synced_at"] or "") != ""
    finally:
        conn.close()

    # [1.0.0.61] z.ai Q3 — THE ATTEMPTED-SET DENOMINATOR: a walk that
    # SKIPS 98 fresh roots, attempts 2 and hard-fails BOTH (100% of
    # the attempts) used to stamp fresh behind the skipped roots'
    # count — the same failing roots could ride forever behind the
    # fresh marker. The tolerance scales with the ATTEMPTED set now:
    # 2 attempted → tolerance 0 → the poisoned retry-tail walk keeps
    # the poison row (and heals itself at the cost of two fetches).
    _hermetic(monkeypatch, [f"RT{i:02d}4" for i in range(100)])
    # seed 98 fresh ROOTS (a completed walk's own rows — the healthy
    # evidence shape: real counts + a fresh ts)
    import datetime as _dt
    conn = se2.connect(read_only=False)
    try:
        se2.ensure_schema(conn)
        now = _dt.datetime.now().isoformat()
        conn.executemany(
            "INSERT OR REPLACE INTO sync_state (ticker, synced_at,"
            " cash_count, stock_count, sub_count)"
            " VALUES (?, ?, 26, 6, 0)",
            [(f"RT{i:02d}", now) for i in range(98)])
        conn.commit()
    finally:
        conn.close()
    n3 = {"i": 0}

    def _the_retry_tail_all_fails(**k):
        n3["i"] += 1
        return {"status": "error", "ticker": k.get("ticker"),
                "error": "ReadTimeout"}

    monkeypatch.setattr(se2, "sync", _the_retry_tail_all_fails)
    res3 = se2.sync_all(force=False)   # the incremental default
    assert res3["skipped"] == 98 and res3["errors"] == 2
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        assert (row["synced_at"] or "") == "", (
            "a walk whose every ATTEMPT hard-failed must not stamp "
            "fresh behind its skipped roots")
    finally:
        conn.close()

    # …but a run DOMINATED by errors keeps the poison row (the .50
    # contract owns the shape it was written for)
    n2 = {"i": 0}

    def _mostly_errors(**k):
        n2["i"] += 1
        if n2["i"] > 10:
            return {"status": "ok", "ticker": k.get("ticker")}
        return {"status": "error", "ticker": k.get("ticker"),
                "error": "ReadTimeout"}

    monkeypatch.setattr(se2, "sync", _mostly_errors)
    res2 = se2.sync_all(force=True)
    assert res2["errors"] == 10
    conn = se2.connect(read_only=True)
    try:
        row = conn.execute(
            "SELECT synced_at FROM sync_state"
            " WHERE ticker = ? ORDER BY rowid DESC LIMIT 1",
            (se2._BULK_MARKER,)).fetchone()
        assert row is not None
        assert (row["synced_at"] or "") == ""
    finally:
        conn.close()

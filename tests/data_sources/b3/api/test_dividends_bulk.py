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
    acoes + BDRX answer empty, and the sync never touches the
    network."""
    monkeypatch.setattr(se2, "_tracked_tickers", lambda: tracked)
    monkeypatch.setattr(se2, "_acoes_tickers", lambda: [])
    monkeypatch.setattr(se2, "_bdrx_tickers", lambda: [])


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
    assert res["catalog_seeded"] == 0      # nothing NEW — already covered
    assert res["bdrx_unavailable"] is True  # the hermetic BDRX answer
    assert progress and progress[-1]["done"] == 1
    assert progress[-1]["total"] == 1
    assert progress[-1]["ticker"] == "PETR"


def test_one_issuer_failure_never_kills_the_run(tmp_path, monkeypatch):
    """[1.0.0.8] THE FAULT ISOLATION — the old serial loop let ONE
    raise abort the whole sync-all; now _one() catches it, the pair
    counts as an error, and the run COMPLETES over the remaining
    issuers (the count answers the caller)."""
    _mk_instruments(tmp_path, ["PETR4", "VALE3", "MXRF11"])
    _hermetic(monkeypatch, ["PETR4"])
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
    # [1.0.0.9] the implied-root fix: PETR was already covered by the
    # tracked PETR4 — only VALE + MXRF were NEW this run (was 3 under
    # the old overcount that compared roots against full tickers)
    assert res["catalog_seeded"] == 2


def test_an_empty_instruments_catalog_says_unavailable(
        tmp_path, monkeypatch):
    """[1.0.0.8] The honest disclosure, mirroring the BDRX style: a
    catalog whose read comes back EMPTY (the table exists, zero rows)
    says "catalog_unavailable" — it never invents a catalog_seeded
    count, and the tracked ticker still runs (as its root)."""
    _mk_instruments(tmp_path, [])
    _hermetic(monkeypatch, ["PETR4"])
    monkeypatch.setattr(se2, "sync",
                        lambda **k: {"status": "ok", "ticker": k.get("ticker")})

    res = se2.sync_all(force=True)

    assert res["catalog_unavailable"] is True
    assert "catalog_seeded" not in res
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
    assert res["catalog_unavailable"] is True


# ── sync()'s own parse: the empty-payload answer ─────────────────────────────

class _FakeResp:
    """A minimal httpx.Response stand-in for the parse section (HTTP
    200 + the raise_for_status / json / text surface sync() reads)."""

    def __init__(self, text: str = "", json_value=None,
                 json_raises: bool = False):
        self.status_code = 200
        self.text = text
        self._json_value = json_value
        self._json_raises = json_raises

    def raise_for_status(self):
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
    # and nothing landed: no sync_state row, no event row
    from data_sources.b3.dividends.catalog import connect
    conn = connect(read_only=True)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM sync_state").fetchone()[0]
        assert n == 0
    finally:
        conn.close()

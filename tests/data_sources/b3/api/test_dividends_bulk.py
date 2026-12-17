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
    """[1.0.0.8] The universe read: exactly-four-letters + 1-2 digits
    tickers collapse into their issuing ROOT (PETR4 and PETR11 are ONE
    PETR fetch); option symbols (PETR4D271 — the digits tail is a
    maturity, not a share class) and CI fund units (003H11 — leading
    digits) stay out."""
    _mk_instruments(tmp_path, ["PETR4", "PETR11", "VALE3", "MXRF11",
                               "AAPL34", "PETR4D271", "003H11"])
    assert se2._catalog_roots() == ["AAPL", "MXRF", "PETR", "VALE"]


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
    assert res["seeded"] is True
    assert res["catalog_seeded"] == 1      # PETR was NEW this run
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
    assert res["status"] == "ok"         # the run completed
    assert res["catalog_seeded"] == 3    # PETR + VALE + MXRF were all NEW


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


def test_the_empty_payload_answer_classifies_as_empty_not_error(
        monkeypatch):
    """[1.0.0.8-fix] THE EMPTY-STRING ANSWER — live-verified 2026-12-17:
    B3's GetListedSupplementCompany currently answers HTTP 200 with the
    2-byte body '""' for every issuer (upstream degradation). The old
    parse turned that into {"status": "error", "error": "Invalid JSON
    response"} — a failure in sync_all's count; the honest
    classification is "empty" (the API was consulted and answered
    nothing — counted as ok). Pinned for BOTH shapes: the 0-byte body
    (.json() itself raises) and the live '""' body (.json() returns
    the empty string)."""
    # the 0-byte/whitespace body — .json() would raise
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text="",
                                                  json_raises=True))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "empty"      # NOT "error"
    assert res["ticker"] == "PETR"
    assert res["error"] == "API answered an empty payload (no dividend data)"

    # the live 2-byte body '""': valid JSON whose value IS the empty
    # string — the old str-branch's json.loads("") misclassified it
    monkeypatch.setattr(se2.httpx, "get",
                        lambda *a, **k: _FakeResp(text='""',
                                                  json_value=""))
    res = se2.sync(ticker="PETR", force=True)
    assert res["status"] == "empty"      # NOT "error"
    assert res["error"] == "API answered an empty payload (no dividend data)"

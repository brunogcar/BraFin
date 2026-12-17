"""tests/data_sources/b3/api/test_bdi_expansion.py — [1.0.0.8] THE BDI
EXPANSION's own pins.

The live facts this file pins against (verified against the portal
2026-12-16): the paged DRP route answers metadata with ZERO rows (the
mid-December instability), the EXPORT route (POST /bdi/table/export —
the portal download button's own GetCompleteTable flow) answers the
complete table; three BDI-only tables join B3_TABLES (the derivatives
registrations, the fixed-income registry, the lending open positions);
the sync's walk-back log names the date that just FAILED (the user's
report: every line read "No data for 2026-12-16" while trying older
dates).

[1.0.0.8-fix] The down-vs-empty round (verified live 2026-12-17): the
paged route now CAPS the take (500 → 200; 1000 → 500; ≥2000 → 400),
so the pages are 500 rows and the big catalogs fall to the export
route; the export's answered-but-values-[] is a DATE signal (the day
is simply not published — the walk trigger), only its transport
failure is a portal-down one — TWO CONSECUTIVE stop the walk.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime

import pytest

from data_sources.b3.api import instruments_bdi
from data_sources.b3.api import sync_engine as se


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


# ── the export route's own client ─────────────────────────────────────────────

class _Resp:
    def __init__(self, status: int, payload: dict | None = None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


COLS = ["RptDt", "TckrSymb", "OpnIntrst"]
ROWS = [["2026-12-15", "PETR4", "108"],
        ["2026-12-15", "VALE3", "9"]]


def test_export_parses_both_shapes_and_stringifies(monkeypatch):
    """[1.0.0.8] THE EXPORT ROUTE — the portal download button's own
    GetCompleteTable flow (POST /bdi/table/export with the {Name, Date,
    FinalDate, ClientId, Filters} body) answers the complete table; the
    values may carry ints/floats/nulls and BOTH row shapes (the
    positional list AND the dict keyed by column name) — every cell
    lands as a string (None → "", 108 → "108"), the sync engine's own
    insert contract."""
    def fake_post(url, json=None, headers=None, timeout=None):
        assert url == instruments_bdi._BDI_EXPORT_URL
        assert json["Name"] == "InstrumentsDerivatives"
        assert json["Date"] == "2026-12-15"
        assert json["FinalDate"] == "2026-12-15"
        return _Resp(200, {
            "columns": [{"name": "RptDt"}, {"name": "TckrSymb"},
                        {"name": "OpnIntrst"}],
            "values": [["2026-12-15", "PETR4", 108],
                       {"RptDt": "2026-12-15", "TckrSymb": "VALE3",
                        "OpnIntrst": None}],
        })

    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_post)
    got = instruments_bdi._bdi_export("InstrumentsDerivatives",
                                     "2026-12-15")
    assert got is not None
    columns, rows = got
    assert columns == COLS
    assert rows == [["2026-12-15", "PETR4", "108"],
                    ["2026-12-15", "VALE3", ""]]


def test_export_degrades_to_none_only_on_transport_failure(monkeypatch):
    """[1.0.0.8-fix → 1.0.0.9] The honest degrade, three-way now: a 5xx,
    an exception, a 200 whose body is not a dict — every TRANSPORT
    failure answers None; a structurally VALID empty (a dict with a
    columns array and an EMPTY list-valued values) is the
    ANSWERED_EMPTY sentinel (the day is simply not published — a date
    signal, never a down one — live-verified 2026-12-17); a MALFORMED
    200 (no columns / values not a list / a proxy error object) is a
    FAILURE — None — never a walk-back signal (openai P2: the schema
    change must surface, not masquerade as an unpublished date)."""
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _Resp(500))
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None

    def fake_raise(*a, **k):
        raise TimeoutError("portal down")
    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_raise)
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None

    class _RawListResp:                  # HTTP 200, body not a dict
        status_code = 200

        def json(self):
            return ["not", "a", "dict"]
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _RawListResp())
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None

    # [1.0.0.9] openai P2 — THE VALID-EMPTY ARM: HTTP 200 + a valid
    # dict + a VALID columns array + an EMPTY list-valued values → the
    # SENTINEL (the day is unpublished). LIVE-VERIFIED 2026-12-17: both
    # a future date AND a past Sunday answer exactly this shape (the
    # full table object with its columns and values: []).
    _cols = [{"name": "RptDt"}, {"name": "TckrSymb"}]
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _Resp(
                            200, {"columns": _cols, "values": []}))
    assert instruments_bdi._bdi_export("X", "2026-12-18") is \
        instruments_bdi._BDI_ANSWERED_EMPTY

    # [1.0.0.9] THE MALFORMED-200 ARM — a schema change, a proxy's
    # error object, a columns-less or values-less dict: NOT an
    # unpublished date (the old code called all of these
    # ANSWERED_EMPTY and walked back dates off a broken response).
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _Resp(200, {"status": 5}))
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None
    # no columns at all (values alone is NOT a valid export shape)
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _Resp(200, {"values": []}))
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None
    # values not a list (the proxy-object corruption shape)
    monkeypatch.setattr(instruments_bdi.httpx, "post",
                        lambda *a, **k: _Resp(
                            200, {"columns": _cols, "values": None}))
    assert instruments_bdi._bdi_export("X", "2026-12-15") is None


# ── the paged→export ladder ────────────────────────────────────────────────────

def test_catalog_ladder_paged_first_export_fallback(monkeypatch):
    """[1.0.0.8] THE LADDER's own order — the cheap paged probe first
    (the live reality: it answers metadata with ZERO rows → None), the
    export route as its fallback: a paged None with an export payload
    answers the export's own (columns, rows) for the SAME date."""
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged",
                        lambda *a, **k: None)
    monkeypatch.setattr(instruments_bdi, "_bdi_export",
                        lambda *a, **k: (COLS, ROWS))
    got = instruments_bdi.fetch_bdi_catalog("InstrumentsDerivatives",
                                             "2026-12-15")
    assert got == (COLS, ROWS)


def test_catalog_ladder_both_down_stops_after_two_export_failures(
        monkeypatch):
    """[1.0.0.8-fix] The down-vs-empty distinction's DOWN half, under the
    new stop rule: paged-None + export transport-None on two CONSECUTIVE
    dates → the walk stops (None) — the portal is down and more dates
    are wasted time. The paged probe fires exactly TWICE (the requested
    date and the one before it), never the 8 it was allowed."""
    paged_probes: list[str] = []
    export_probes: list[str] = []

    def silent_paged(*a, **k):
        paged_probes.append(a[1] if len(a) > 1 else "?")
        return None

    def failing_export(table_name, ds, on_progress=None):
        export_probes.append(ds)
        return None                    # transport failure, every date

    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged",
                        silent_paged)
    monkeypatch.setattr(instruments_bdi, "_bdi_export", failing_export)
    got = instruments_bdi.fetch_bdi_catalog("InstrumentsDerivatives",
                                            "2026-12-15", max_back=8)
    assert got is None
    assert paged_probes == ["2026-12-15", "2026-12-14"]  # stopped at 2
    assert export_probes == ["2026-12-15", "2026-12-14"]  # the streak


def test_catalog_ladder_walks_back_on_empty(monkeypatch):
    """[1.0.0.8-fix] The distinction's EMPTY half: the export's
    ANSWERED_EMPTY on the requested day (the day is simply not
    published — the PRIMARY walk trigger now) walks the ladder BACK to
    the previous day, whose export payload wins; the dated variant
    reports the date whose payload won. The paged probe's own
    "respondeu vazio" message still fires when it answers
    200-with-0-rows (still-true information — it just no longer drives
    the down decision)."""
    def served_empty_paged(table_name, ds, on_progress=None):
        # the real paged walk's own empty-day behavior: the progress
        # message (still true information) THEN the None.
        if on_progress:
            on_progress(f"[b3_sync] BDI respondeu vazio para {ds}")
        return None

    def export_by_date(table_name, ds, on_progress=None):
        if ds == "2026-12-14":
            return (COLS, ROWS)
        return instruments_bdi._BDI_ANSWERED_EMPTY   # unpublished day

    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged",
                        served_empty_paged)
    monkeypatch.setattr(instruments_bdi, "_bdi_export", export_by_date)

    got = instruments_bdi.fetch_bdi_catalog("X", "2026-12-15", max_back=3)
    assert got == (COLS, ROWS)

    dated = instruments_bdi._fetch_catalog_dated("X", "2026-12-15",
                                                 max_back=3)
    assert dated == ("2026-12-14", COLS, ROWS)


def test_export_answered_empty_on_d_rows_on_d_minus_1(monkeypatch):
    """[1.0.0.8-fix] NEW PIN (a) — the export's answered-empty on D
    with rows on D-1: _fetch_catalog_dated returns (D-1, columns,
    rows). The sentinel is a DATE signal (the day is unpublished), the
    walk lands the previous day's tables — the live 2026-12-17 shape:
    today answered {"values": []}, 12-16 carried the full tables."""
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged",
                        lambda *a, **k: None)

    def export_by_date(table_name, ds, on_progress=None):
        if ds == "2026-12-16":
            return (COLS, ROWS)
        return instruments_bdi._BDI_ANSWERED_EMPTY

    monkeypatch.setattr(instruments_bdi, "_bdi_export", export_by_date)

    got = instruments_bdi._fetch_catalog_dated("X", "2026-12-17",
                                               max_back=5)
    assert got == ("2026-12-16", COLS, ROWS)


def test_two_consecutive_export_transport_failures_stop_the_walk(
        monkeypatch):
    """[1.0.0.8-fix] NEW PIN (b) — the stop rule: the export
    transport-fails on D and D-1 → the walk answers None with EXACTLY
    TWO export attempts (the portal is down; even a paged payload
    waiting on D-2 is never asked for — walking more dates is wasted
    time)."""
    export_attempts: list[str] = []

    def export_by_date(table_name, ds, on_progress=None):
        export_attempts.append(ds)
        return None                    # transport failure, every date

    def paged_by_date(table_name, ds, on_progress=None):
        # rows WOULD answer on 2026-12-13 — the stop rule never asks
        if ds == "2026-12-13":
            return (COLS, ROWS)
        return None

    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged",
                        paged_by_date)
    monkeypatch.setattr(instruments_bdi, "_bdi_export", export_by_date)

    got = instruments_bdi._fetch_catalog_dated("X", "2026-12-15",
                                               max_back=5)
    assert got is None
    assert export_attempts == ["2026-12-15", "2026-12-14"]  # exactly two


# ── the catalog registry ──────────────────────────────────────────────────────

def test_b3_tables_registers_the_three_bdi_only_entries():
    """The three BDI-only tables (no legacy CSV file ever existed for
    them — the bdi_only flag routes sync() past the legacy token walk
    straight to the paged→export ladder): the derivatives catalog and
    the fixed-income registry are full snapshots riding instruments.db;
    lending is the APPEND table with its own lending.db."""
    from data_sources.b3.api.catalog import B3_TABLES
    assert B3_TABLES["instruments_derivatives"]["bdi_table"] == \
        "InstrumentsDerivatives"
    assert B3_TABLES["instruments_derivatives"]["bdi_only"] is True
    assert B3_TABLES["instruments_derivatives"]["full_snapshot"] is True
    assert B3_TABLES["instrument_registration"]["bdi_table"] == \
        "InstrumentRegistration"
    assert B3_TABLES["instrument_registration"]["bdi_only"] is True
    assert B3_TABLES["instrument_registration"]["full_snapshot"] is True
    assert B3_TABLES["lending"]["bdi_table"] == "BTBLendingOpenPosition"
    assert B3_TABLES["lending"]["bdi_only"] is True
    assert "full_snapshot" not in B3_TABLES["lending"]
    assert B3_TABLES["lending"]["db_file"] == "lending.db"
    assert B3_TABLES["lending"]["table"] == "lending_open_positions"


# ── the BDI-only sync path, end to end ────────────────────────────────────────

LENDING_COLS = ["RptDt", "TckrSymb", "TtlQty"]
LENDING_ROWS = [["2026-12-15", "PETR4", "1000"],
                ["2026-12-15", "VALE3", "2000"]]
LENDING_ROWS_2 = [["2026-12-15", "PETR4", "1500"],
                  ["2026-12-15", "ITUB4", "300"]]


def test_bdi_only_sync_lands_the_lending_table_end_to_end(monkeypatch):
    """[1.0.0.8] THE BDI-ONLY PATH — the bdi_only flag routes sync()
    past the legacy token walk straight to the ladder; the SAME
    _upsert_table lands lending_open_positions in its own lending.db
    with an honest sync_state row. The second sync of the SAME date
    REPLACES per-date (the DELETE matches the rows' own RptDt) — no
    duplicates from the first insert survive when RptDt matches."""
    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        lambda *a, **k: ("2026-12-15", LENDING_COLS,
                                         [list(r) for r in LENDING_ROWS]))
    res = se.sync(table="lending", date_str="2026-12-15")
    assert res["status"] == "ok"
    assert res["rows"] == len(LENDING_ROWS)

    from data_sources.b3.api.catalog import db_path
    conn = sqlite3.connect(str(db_path("lending")))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT TckrSymb, TtlQty FROM lending_open_positions"
        ).fetchall()
        assert [r["TckrSymb"] for r in rows] == ["PETR4", "VALE3"]
        state = conn.execute(
            "SELECT * FROM sync_state WHERE table_name='lending' "
            "AND date='2026-12-15'").fetchone()
        assert state and state["row_count"] == len(LENDING_ROWS)
    finally:
        conn.close()

    # the second sync of the same date: different rows, same RptDt —
    # the per-date replace (DELETE WHERE RptDt LIKE) leaves no doubles.
    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        lambda *a, **k: ("2026-12-15", LENDING_COLS,
                                         [list(r) for r in LENDING_ROWS_2]))
    res = se.sync(table="lending", date_str="2026-12-15", force=True)
    assert res["status"] == "ok"
    assert res["rows"] == len(LENDING_ROWS_2)

    conn = sqlite3.connect(str(db_path("lending")))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT TckrSymb, TtlQty FROM lending_open_positions"
        ).fetchall()
        assert [(r["TckrSymb"], r["TtlQty"]) for r in rows] == \
            [("PETR4", "1500"), ("ITUB4", "300")]
        petr_count = conn.execute(
            "SELECT COUNT(*) FROM lending_open_positions "
            "WHERE TckrSymb='PETR4'").fetchone()[0]
        assert petr_count == 1        # the first insert died with the
        # per-date replace — no duplicate rows
    finally:
        conn.close()


# ── the walk-back log's own date ──────────────────────────────────────────────

def test_the_walk_back_log_names_the_failed_date(monkeypatch, capsys):
    """[1.0.0.8] THE LOG'S OWN DATE (the user's report: the walk
    printed the ORIGINAL date on every line — "No data for
    2026-12-16" while trying 12-15, 12-14…). With the legacy file
    gone, the BDI down and an EXISTING catalog (the rescue's
    conservative half — the machine keeps its rows), the walk runs to
    the 7-day exit and every line now names the date that just FAILED."""
    from data_sources.b3.api.catalog import connect, ensure_schema

    # an existing catalog (the rescue keeps it — only the refresh died)
    conn = connect("instruments", read_only=False)
    try:
        ensure_schema(conn, "instruments",
                      ["RptDt", "TckrSymb", "CrpnNm"])
        conn.execute(
            "INSERT INTO instruments (RptDt, TckrSymb, CrpnNm) "
            "VALUES ('2026-11-14', 'PETR4', 'PETROLEO BRASILEIRO S.A.')")
        conn.commit()
    finally:
        conn.close()

    class _FixedToday(datetime):
        """The walk needs a deterministic 'today' — the real clock
        marches on and the messages pin 2026-12-16 (a user-specified
        date never walks: the no-data exit is immediate)."""

        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 16, 12, 0)

    monkeypatch.setattr(se, "datetime", _FixedToday)
    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    # [1.0.0.9] the rescue now calls fetch_bdi_catalog directly (the
    # max_back-honoring walk) — patch THAT name or the real portal rides
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_catalog",
                        lambda *a, **k: None)

    res = se.sync(table="instruments")
    assert res["status"] == "no_data"

    err = capsys.readouterr().err
    assert ("[b3_sync] No data for 2026-12-16, trying 2026-12-15"
            ) in err                       # the FIRST step
    assert ("[b3_sync] No data for 2026-12-15, trying 2026-12-14"
            ) in err                       # the SECOND step
    # the FAILED date advances — the old bug printed the ORIGINAL date
    # on every line (its second line was exactly this one)
    assert ("[b3_sync] No data for 2026-12-16, trying 2026-12-14"
            ) not in err


# ── [1.0.0.9] openai P2 — the paged route's own null semantics ─────────────

def test_the_paged_route_lands_none_as_empty_not_the_literal_text(
        monkeypatch):
    """[1.0.0.9] openai P2 — the SAME table used to carry TWO null
    semantics: the export route landed None as "" while the PAGED route
    str(None)-ed it into the literal text "None" (a JSON null in an
    optional field became "None" in SQLite — leaking into text filters
    and downstream reads). One rule per table now: BOTH row shapes of
    the paged route land None as the empty cell."""
    def fake_post(url, json=None, headers=None, timeout=None):
        assert url.startswith(instruments_bdi.BDI_TABLE_URL)
        return _Resp(200, {"table": {
            "columns": [{"name": "RptDt"}, {"name": "TckrSymb"},
                        {"name": "AvgPric"}],
            "values": [
                # positional row with a JSON null
                ["2026-12-15", "PETR4", None],
                # dict row with a JSON null + a missing key
                {"RptDt": "2026-12-16", "TckrSymb": "VALE3",
                 "AvgPric": None},
                {"RptDt": "2026-12-16", "TckrSymb": "MXRF11"},
            ],
            "pageCount": 1,
        }})

    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_post)
    got = instruments_bdi.fetch_bdi_table_paged("BTBLendingOpenPosition",
                                                 "2026-12-15")
    assert got is not None
    columns, rows = got
    assert columns == ["RptDt", "TckrSymb", "AvgPric"]
    assert rows == [
        ["2026-12-15", "PETR4", ""],        # None → "" (never "None")
        ["2026-12-16", "VALE3", ""],
        ["2026-12-16", "MXRF11", ""],       # missing key → "" too
    ]
    assert all("None" not in cell for row in rows for cell in row)


# ── [1.0.0.9] the ladder's own budget (deepseek P2-3) ──────────────────────

def test_the_ladder_gives_up_at_its_own_budget(monkeypatch):
    """[1.0.0.9] deepseek P2-3 — a HUNG portal (not a fast failure)
    burned up to ~14 min through the 8-day walk-back; the ladder now
    owns an overall budget: once the clock passes it, the walk answers
    None honestly (the next sync retries) instead of grinding through
    every back date."""
    # freeze-then-jump the monotonic clock: first call answers epoch,
    # every later call is past any budget (the budget check fires on
    # the SECOND date attempt)
    clock = {"t": 0.0}
    real_monotonic = time.monotonic

    def _fake_monotonic():
        return clock["t"]

    def fake_paged(table, ds, on_progress=None):
        clock["t"] = real_monotonic() + 9_999_999.0   # jump past the budget
        return None

    monkeypatch.setattr(instruments_bdi.time, "monotonic", _fake_monotonic)
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_table_paged", fake_paged)
    monkeypatch.setattr(
        instruments_bdi, "_bdi_export",
        lambda *a, **k: instruments_bdi._BDI_ANSWERED_EMPTY)

    got = instruments_bdi._fetch_catalog_dated("X", "2026-12-16",
                                               max_back=8)
    assert got is None                # the budget fired — the honest give-up


# ── [1.0.0.9] the CSV tables' BDI rescue (the legacy 401) ───────────────────

def test_the_trades_csv_failure_falls_to_the_bdi_successor(monkeypatch):
    """[1.0.0.9] THE RESCUE — live-verified 2026-12-17: the legacy CSV
    flow's download step answers HTTP 401 to a bare client (the token
    still issues). trades owns the BDI successor
    ConsolidatedTradesEquities (the content-verified same column
    family); when the CSV path yields NOTHING, the rescue rides the
    same paged→export ladder and lands the day's rows through the SAME
    _upsert_table (per-date append — the RptDt-keyed delete keeps its
    semantics; the BDI rows carry RptDt)."""
    # the legacy CSV is dead (no token at all)
    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    # the BDI successor answers rows for 2026-12-15 through the ladder
    got = ("2026-12-15", COLS,
           [["2026-12-15", "PETR4", "108"],
            ["2026-12-15", "VALE3", "9"]])
    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        lambda *a, **k: got)

    res = se.sync(table="trades", date_str="2026-12-15")

    assert res["status"] == "ok"
    assert res["rows"] == 2
    assert res["date"] == "2026-12-15"      # the WINNING date recorded
    from data_sources.b3.api.catalog import db_path
    conn = sqlite3.connect(str(db_path("trades")))
    conn.row_factory = sqlite3.Row
    try:
        state = conn.execute(
            "SELECT * FROM sync_state WHERE table_name='trades'"
        ).fetchall()
        assert state and state[-1]["row_count"] == 2
        rows = conn.execute(
            "SELECT TckrSymb FROM trades").fetchall()
        assert sorted(r[0] for r in rows) == ["PETR4", "VALE3"]
    finally:
        conn.close()


def test_derivatives_has_no_rescue_and_answers_its_own_failure(
        monkeypatch):
    """[1.0.0.9] the honest NON-rescue: derivatives (an OPEN-INTEREST
    file) has NO content-matched BDI successor yet — the CSV failure
    answers the caller's own failure verdict (the roadmap owns the
    successor round; the rescue never invents a mapping)."""
    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    # no BDI ladder is even consulted: derivatives' B3_TABLES entry
    # carries no bdi_table — _bdi_fallback_sync abstains
    from data_sources.b3.api.catalog import B3_TABLES
    assert not B3_TABLES["derivatives"].get("bdi_table")

    res = se.sync(table="derivatives", date_str="2026-12-15")
    assert res["status"] == "no_data"       # the honest failure
    assert "B3 API returned no data" in res["error"]

"""tests/data_sources/b3/api/test_bdi_backfill.py — [1.0.0.20] THE BDI
HISTORICAL BACKFILL's own pins.

The user's ask: "doenst bdi have historical data to fill the tables and
specially the db?" — the portal serves ANY date's rows, but the daily
sync lands ONE day at a time, so a fresh install's lending/derivatives
tables carry only the days they have lived (the 🤝 Empréstimos history
tables and the 🧮 Termo "Histórico por pregão" read 1-2 pregões on a
new machine). The bdi_history catalog flag names each table's TARGET
of distinct RptDt pregões (21 — the app's own 21-session convention);
a successful landing whose table is still short walks the missing
BUSINESS days back and lands each through the SAME _upsert_table (the
per-date delete makes every re-land idempotent).

Run:  python -m pytest tests/data_sources/b3/api/test_bdi_backfill.py -q
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from data_sources.b3.api import instruments_bdi
from data_sources.b3.api import sync_engine as se


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


LEND_COLS = ["RptDt", "TckrSymb", "Company", "Type", "Market",
             "StockBalance", "AvgPric", "Balance", "ISIN"]


def _mk_lending(root, rows):
    """A synthetic b3/lending.db lending_open_positions through the
    real catalog machinery (connect + ensure_schema + INSERT)."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    conn = connect("lending", read_only=False)
    try:
        ensure_schema(conn, "lending", LEND_COLS)
        ph = ", ".join("?" * len(LEND_COLS))
        conn.executemany(
            f"INSERT INTO lending_open_positions ({', '.join(LEND_COLS)})"
            f" VALUES ({ph})", [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


def _lend_row(d, tk="PETR4", qty="1000"):
    return (d, tk, "PETROLEO BRASILEIRO S.A.", "DRN",
            "Neg. Eletrônica D+1", qty, "35.50", "3834000.00",
            "BRPETRACNPR6")


# ── the catalog: the target registry ─────────────────────────────────────────

def test_the_history_flag_names_the_per_date_tables():
    """The bdi_history target rides every per-date BDI table the
    surfaces read for HISTORY: the lending family (the 🤝 page's
    tables + charts), the market-size trio (the day pickers list the
    pregões) and the two CSV-rescued tables the 🧮 Termo history and
    the 🌙 after-market sessions read. The per-trade TAPE (trades) and
    the full-snapshot catalog tables stay OUT (a 21-day trades
    backfill alone would be tens of millions of rows; the snapshot
    tables have no per-date rows to fill)."""
    from data_sources.b3.api.catalog import B3_TABLES
    with_history = {"lending", "lending_balance", "lending_trades",
                    "lending_renewals", "investor_volume",
                    "derivatives_mtm", "derivatives_daily_average",
                    "derivatives", "after_hours"}
    for k in with_history:
        assert B3_TABLES[k].get("bdi_history") == 21, k
    for k in ("trades", "instruments", "instruments_derivatives",
              "instrument_registration"):
        assert not B3_TABLES[k].get("bdi_history"), k


# ── the walk ──────────────────────────────────────────────────────────────────

def _business_days_back(from_iso: str, n: int) -> list[str]:
    d = date.fromisoformat(from_iso)
    out = []
    while len(out) < n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            out.append(d.isoformat())
    return out


def test_the_backfill_lands_the_missing_business_days(monkeypatch):
    """One pregão in the table, 21 the target: the walk fetches each
    missing BUSINESS day (weekends skipped, holidays answered by the
    ladder's None) and lands it through the SAME _upsert_table — the
    table ends with the target's worth of distinct RptDt dates, newest
    first never promised (order is the table's own business)."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    fetched: list[str] = []

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        fetched.append(str(table_name) + "@" + str(date_str))
        if date_str in ("2026-12-07", "2026-12-08"):
            return None          # a holiday + an unpublished day
        # BTBLendingOpenPosition carries RptDt natively (the lending
        # family's own date column — no injection needed)
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    # the walk went back far enough to fill 21 pregões (18 + 20 landed
    # — one holiday and one unpublished day skipped, weekends free)
    assert landed >= 18
    dates = set()
    from data_sources.b3.api.catalog import connect as _c
    conn2 = _c("lending", read_only=True)
    dates = {str(r[0])[:10] for r in conn2.execute(
        "SELECT DISTINCT RptDt FROM lending_open_positions").fetchall()}
    conn2.close()
    assert len(dates) >= 20
    # the main day is still there, the weekend never fetched
    assert "2026-12-18" in dates
    assert "2026-12-19" not in dates and "2026-12-20" not in dates
    assert "2026-12-07" not in dates    # the holiday — answered None
    # every fetch asked for BTBLendingOpenPosition's own route
    assert all(f.startswith("BTBLendingOpenPosition@") for f in fetched)


def test_the_cheap_exit_never_walks_a_full_table(monkeypatch):
    """A table already at target never pays for the walk (the count
    is the gate — no ladder call at all)."""
    rows = [_lend_row(d) for d in _business_days_back("2026-12-18", 21)]
    rows.append(_lend_row("2026-12-18"))
    _mk_lending(None, rows)
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []
    monkeypatch.setattr(
        instruments_bdi, "_fetch_catalog_dated",
        lambda *a, **k: calls.append(str(a)) or None)
    assert se._bdi_history_backfill(conn, "lending", "2026-12-18") == 0
    conn.close()
    assert calls == []


def test_the_exact_date_contract_never_backfills(monkeypatch):
    """A user-specified date is honored exactly — the [1.0.0.9]
    bdi_only contract: no history walk behind an explicit ask."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    monkeypatch.setattr(
        instruments_bdi, "_fetch_catalog_dated",
        lambda *a, **k: pytest.fail("an exact-date ask never walks back"))
    assert se._bdi_history_backfill(conn, "lending", "2026-12-18",
                                    user_specified=True) == 0
    conn.close()


def test_the_bdi_only_path_rides_the_backfill(monkeypatch):
    """sync() → _bdi_only_sync lands the day AND walks the history:
    the same stubbed ladder serves both (the main date and every
    backfill date through it), and a SECOND sync finds the table at
    target and skips the walk (idempotence — the daily cadence never
    re-pays the first run). The sync rides NO explicit date — an
    exact-date ask is the no-backfill contract ([1.0.0.9]), so the
    test exercises the default (today) walk, exactly the cadence the
    freshness system owns."""
    from datetime import datetime as _dt

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        # BTBLendingOpenPosition carries RptDt natively — every day's
        # payload (the main one AND the backfill's) owns its date
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    res = se.sync(table="lending", force=True)
    assert res["status"] == "ok"
    assert res["rows"] == 1
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=True)
    dates = {str(r[0])[:10] for r in conn.execute(
        "SELECT DISTINCT RptDt FROM lending_open_positions").fetchall()}
    conn.close()
    assert len(dates) >= 20           # the day + the backfill's month

    # the second sync: the table is at target — no backfill walk (the
    # main date's landing is the only ladder call left)
    walks: list[str] = []

    def _fake2(table_name, date_str, max_back=5, on_progress=None):
        walks.append(str(date_str))
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake2)
    res2 = se.sync(table="lending", force=True)
    assert res2["status"] == "ok"
    # the day itself — nothing more (the walk never re-runs at target)
    assert walks == [_dt.now().strftime("%Y-%m-%d")]


def test_the_injected_rptdt_tables_backfill_their_dates(monkeypatch):
    """The no-own-date BDI tables (BTBTrade's family) ride the injected
    RptDt on every backfill day too — each landed day's rows carry
    THEIR OWN date, never the main day's."""
    from data_sources.b3.api.catalog import connect, ensure_schema

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        if str(table_name) != "BTBTrade":
            return None
        cols = ["TckrSymb", "Quantity", "Rate", "TradeId"]
        return (date_str, cols,
                [["PETR4", "100", "2.5", f"T{date_str}"]])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    # the main landing rides the default date (no explicit ask — the
    # exact-date contract never backfills); lending_trades owns
    # bdi_history 21, so the walk serves the month behind it
    res = se.sync(table="lending_trades", force=True)
    assert res["status"] == "ok"
    conn = connect("lending_trades", read_only=True)
    rows = conn.execute(
        "SELECT DISTINCT RptDt, TradeId FROM lending_trades"
    ).fetchall()
    conn.close()
    assert len(rows) >= 20
    # every day's row carries ITS OWN date (the injection per day)
    for rptdt, tid in rows:
        assert tid == f"T{str(rptdt)[:10]}"


# ═══════════════════════════════════════════════════════════════════════════
# [1.0.0.21] THE WALK'S OWN FENCES — the five 1.0.0.20 reviews answered
# (the wall-clock budget · the cross-date breaker · the honest landed
# count · the window-scoped gate · the two cheap guards).

@pytest.mark.parametrize("mode", ["none", "raise"])
def test_the_breaker_stops_after_three_silent_pregoes(monkeypatch, mode):
    """A portal that never answers (None, or a raising transport) ends
    the walk after _BDI_BACKFILL_MAX_MISS attempts — never the 44
    business days of the calendar cap (the per-call ladder streak
    resets with max_back=1, so the walk must count itself)."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        if mode == "raise":
            raise TimeoutError("portal hung")
        return None

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed == 0
    assert len(calls) == se._BDI_BACKFILL_MAX_MISS


def test_the_shared_budget_stops_the_walk(monkeypatch):
    """One monotonic budget for the WHOLE walk: a clock that advances
    past the budget on the first attempt stops it before the calendar
    cap — the remaining dates resume on the next sync."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []
    clock = {"t": 1000.0}

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        clock["t"] += se._BDI_BACKFILL_BUDGET_S + 1.0
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    import time as _time
    monkeypatch.setattr(_time, "monotonic", lambda: clock["t"])
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed == 1 and len(calls) == 1   # budget gone after attempt 1


def test_a_failed_landing_stops_the_walk_and_never_counts(monkeypatch):
    """claude 2's P2: the old loop discarded _upsert_table's result and
    still counted the date. A failing landing on the 2nd date leaves
    the count at 1, the failed date out of the table, and the walk
    stopped (the failure line in the progress log)."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []
    lines: list[str] = []
    real_upsert = se._upsert_table

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    def _upsert(conn_, table, columns, rows, actual):
        if len(calls) >= 2:
            return {"status": "error", "error": "disk full"}
        return real_upsert(conn_, table, columns, rows, actual)

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    monkeypatch.setattr(se, "_upsert_table", _upsert)
    monkeypatch.setattr(se, "_progress", lambda m: lines.append(m), raising=False)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed == 1
    assert len(calls) == 2            # the walk stopped at the failure
    assert any("falhou na gravação" in ln for ln in lines)
    from data_sources.b3.api.catalog import connect as _c
    c2 = _c("lending", read_only=True)
    dates = {str(r[0])[:10] for r in c2.execute(
        "SELECT DISTINCT RptDt FROM lending_open_positions").fetchall()}
    c2.close()
    assert calls[1] not in dates      # the failed date never landed


def test_the_early_exit_counts_only_the_walk_window(monkeypatch):
    """deepseek's P3: a table holding 21 OLD dates (older than the
    60-day window) never satisfies the recent-pregões contract — the
    walk still runs; the same target of RECENT dates exits for free."""
    old = [_lend_row((date(2026, 12, 18) - timedelta(days=90 + i)).isoformat())
           for i in range(21)]
    _mk_lending(None, [_lend_row("2026-12-18")] + old)
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        return (date_str, list(LEND_COLS), [list(_lend_row(date_str))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed >= 18 and len(calls) >= 18   # the old dates never counted
    # the recent-full table exits with ZERO fetches
    recent = [_lend_row((date(2026, 12, 18) - timedelta(days=i)).isoformat())
              for i in range(1, 30)]
    _mk_lending(None, [_lend_row("2026-12-18")] + recent)
    conn = connect("lending", read_only=False)
    calls.clear()
    assert se._bdi_history_backfill(conn, "lending", "2026-12-18") == 0
    conn.close()
    assert calls == []


def test_the_cheap_guards_hold_the_per_date_contract(monkeypatch):
    """(a) the prefix delete replaces a datetime-shaped native RptDt
    seed (the row of the asked date is gone after the re-land); (b) a
    native-RptDt answer carrying another date's rows drops them."""
    _mk_lending(None, [])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    cols = list(LEND_COLS)
    # a datetime-shaped native RptDt (the BDI mixed representation)
    conn.execute(
        f"INSERT INTO lending_open_positions ({', '.join(cols)}) VALUES ("
        + ", ".join(["?"] * len(cols)) + ")",
        ["2026-12-17T00:00:00"] + list(_lend_row("2026-12-17"))[1:])
    conn.commit()
    lines: list[str] = []

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        rows = [list(_lend_row(date_str))]
        if date_str == "2026-12-16":
            # a stray row from another date rides the answer
            rows.append(list(_lend_row("2026-12-15")))
        return (date_str, list(LEND_COLS), rows)

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    monkeypatch.setattr(se, "_progress", lambda m: lines.append(m), raising=False)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    n17 = conn.execute(
        "SELECT COUNT(*) FROM lending_open_positions WHERE RptDt LIKE "
        "'2026-12-17%'").fetchone()[0]
    n15 = conn.execute(
        "SELECT COUNT(*) FROM lending_open_positions WHERE RptDt LIKE "
        "'2026-12-15%'").fetchone()[0]
    conn.close()
    assert landed >= 1
    assert n17 == 1                     # replaced by the prefix delete
    assert n15 in (0, 1)                # only its own date's fetch lands it
    assert any("RptDt de outra data descartadas" in ln for ln in lines)


def test_the_answered_date_guard_reads_the_rptdt_column_by_name(
        monkeypatch):
    """[1.0.0.22] claude 2's P2 on the 1.0.0.21 commit — reproduced: the
    guard read r[0] positionally, so a native-RptDt answer with RptDt in
    the SECOND column dropped every row (nothing landed, nothing counted
    the silent no-land — up to ~43 portal fetches for nothing). The
    column is found by NAME now; a fixture with RptDt second lands."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []
    # the native shape with RptDt SECOND (TckrSymb first)
    cols2 = ["TckrSymb", "RptDt"] + [c for c in LEND_COLS if c not in ("TckrSymb", "RptDt")]

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        row = list(_lend_row(date_str))
        # _lend_row builds LEND_COLS order (RptDt first) — reorder to the
        # TckrSymb-first shape
        by_col = dict(zip(LEND_COLS, row))
        return (date_str, cols2, [[by_col[c] for c in cols2]])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed >= 18            # the walk landed the business days
    n17 = conn.execute(
        "SELECT COUNT(*) FROM lending_open_positions WHERE RptDt LIKE "
        "'2026-12-17%'").fetchone()[0] if False else None
    c2 = connect("lending", read_only=True)
    n17 = c2.execute(
        "SELECT COUNT(*) FROM lending_open_positions WHERE RptDt LIKE "
        "'2026-12-17%'").fetchone()[0]
    c2.close()
    assert n17 == 1               # a RptDt-second answer landed its date


def test_a_foreign_date_answer_counts_as_a_silent_attempt(monkeypatch):
    """[1.0.0.22] the tail of the same guard: an answer whose every row
    carries ANOTHER date's RptDt is not a landing — it counts toward the
    breaker (the 1.0.0.21 guard let it skip silently, so the walk kept
    fetching for nothing)."""
    _mk_lending(None, [_lend_row("2026-12-18")])
    from data_sources.b3.api.catalog import connect
    conn = connect("lending", read_only=False)
    calls: list[str] = []

    def _fake(table_name, date_str, max_back=5, on_progress=None):
        calls.append(date_str)
        # every answer carries rows dated 2026-12-18 (the landed day)
        # — never the asked date
        return (date_str, list(LEND_COLS), [list(_lend_row("2026-12-18"))])

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated", _fake)
    landed = se._bdi_history_backfill(conn, "lending", "2026-12-18")
    conn.close()
    assert landed == 0
    assert len(calls) == se._BDI_BACKFILL_MAX_MISS   # the breaker saw it

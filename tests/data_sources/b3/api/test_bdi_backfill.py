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
    pregões), the two CSV-rescued tables the 🧮 Termo history and the
    🌙 after-market sessions read, and — [1.0.0.23] — the PRINTS'
    own table (trades): the 1.0.0.20 walk left it out, so every Extra
    family's "Evolução por pregão" chart read 1-2 sessions on a
    fresh install (the user's report: "isnt recording the entries by
    date, so we cant have evolution later"; ~12K rows/day — the
    whole 21-pregão window is ~250K rows, nothing like the
    per-trade tape the old docstring feared). The full-snapshot
    catalog tables stay OUT (they have no per-date rows to fill);
    the [1.0.0.23] catalog-history pair (extra_catalog ·
    futures_catalog) rides the same 21 (the entries-by-date record)."""
    from data_sources.b3.api.catalog import B3_TABLES
    with_history = {"lending", "lending_balance", "lending_trades",
                    "lending_renewals", "investor_volume",
                    "derivatives_mtm", "derivatives_daily_average",
                    "derivatives", "after_hours", "trades",
                    "extra_catalog", "futures_catalog"}
    for k in with_history:
        assert B3_TABLES[k].get("bdi_history") == 21, k
    for k in ("instruments", "instruments_derivatives",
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


# ── [1.0.0.23] the CSV-first walk · the bdi_preferred skip · the filter ─────

def test_the_csv_first_walk_prefers_the_legacy_file(monkeypatch):
    """[1.0.0.23] A table with a legacy api_name AND a same-content
    successor asks the legacy FILE for each missing date first (the
    richer 15-column family, verified live: the file answers ANY
    published date); the BDI ladder stays the fallback when the file
    doesn't answer."""
    import sqlite3
    from data_sources.b3.api.catalog import B3_TABLES, connect, \
        ensure_schema
    # trades — the [1.0.0.23] per-date table whose legacy file is the
    # same tape (an api_name + the ConsolidatedTradesEquities successor)
    assert B3_TABLES["trades"].get("api_name")
    assert not B3_TABLES["trades"].get("bdi_preferred")
    cols = ["RptDt", "TckrSymb", "LastPric", "NtlFinVol"]
    conn = connect("trades", read_only=False)
    try:
        ensure_schema(conn, "trades", cols)
        conn.execute(
            "INSERT INTO trades (RptDt, TckrSymb, LastPric, NtlFinVol)"
            " VALUES ('2026-12-18', 'PETR4', '40,09', '1000')")
        conn.commit()

        csv_csv = ("Status do Arquivo: Final\n"
                   "RptDt;TckrSymb;LastPric;NtlFinVol\n"
                   "{d};PETR4;39,99;2000\n")

        def _fake_token(api_name, date_str):
            assert api_name == "TradeInformationConsolidated"
            return "tok-" + str(date_str)

        def _fake_csv(token):
            d = token[4:]
            return csv_csv.format(d=d)

        ladder: list[str] = []

        def _fake_ladder(table_name, date_str, max_back=5,
                         on_progress=None):
            ladder.append(str(date_str))
            return None       # the file answers everything below

        monkeypatch.setattr(se, "_get_download_token", _fake_token)
        monkeypatch.setattr(se, "_download_csv", _fake_csv)
        monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                            _fake_ladder)
        landed = se._bdi_history_backfill(conn, "trades", "2026-12-18")
        assert landed >= 18
        # the file answered every missing pregão — the ladder never ran
        assert ladder == []
        # the landed dates carry the CSV's own values (39,99 — the
        # file's shape, never the ladder's)
        rows = conn.execute(
            "SELECT RptDt, LastPric FROM trades"
            " ORDER BY RptDt DESC").fetchall()
        assert str(rows[0][0])[:10] == "2026-12-18"
        assert str(rows[0][1]).replace(",", ".") == "40.09"
        assert str(rows[1][1]).replace(",", ".") == "39.99"
    finally:
        conn.close()


def test_the_bdi_preferred_table_never_asks_the_file(monkeypatch):
    """[1.0.0.23] after_hours carries bdi_preferred: the legacy
    TradeInformationConsolidatedAfterHours file is BACK live, but its
    tape is the DERIVATIVES after-market (BGIF27 · CCMH27 — 55 rows/day
    of futures), NOT the equities after-hours this table owns (~340
    rows/day). Landing the file here would DELETE each date's equities
    rows — the backfill (and the sync) never ask the file."""
    from data_sources.b3.api.catalog import B3_TABLES, connect, \
        ensure_schema
    assert B3_TABLES["after_hours"].get("bdi_preferred") is True
    cols = ["RptDt", "TckrSymb", "TradAvrgPric", "FinInstrmQty",
            "NtlFinVol"]
    conn = connect("after_hours", read_only=False)
    try:
        ensure_schema(conn, "after_hours", cols)
        conn.execute(
            "INSERT INTO after_hours (RptDt, TckrSymb, TradAvrgPric,"
            " FinInstrmQty, NtlFinVol) VALUES"
            " ('2026-12-18', 'PETR4', '40,73', '43900', '1788071')")
        conn.commit()

        def _fake_token(api_name, date_str):
            pytest.fail("a bdi_preferred table never asks the file")

        def _fake_ladder(table_name, date_str, max_back=5,
                         on_progress=None):
            return (date_str, list(cols),
                    [(date_str, "PETR4", "39,80", "5800", "230876")])

        monkeypatch.setattr(se, "_get_download_token", _fake_token)
        monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                            _fake_ladder)
        landed = se._bdi_history_backfill(conn, "after_hours",
                                          "2026-12-18")
        assert landed >= 18
        dates = {str(r[0])[:10] for r in conn.execute(
            "SELECT DISTINCT RptDt FROM after_hours")}
        assert len(dates) >= 20
    finally:
        conn.close()


def test_the_bdi_preferred_sync_skips_the_csv_walk(monkeypatch):
    """The sync() flow itself routes a bdi_preferred table straight to
    the portal (the born-BDI path) — the legacy CSV walk never runs
    for after_hours, whatever the file's health."""
    from data_sources.b3.api.catalog import B3_TABLES

    def _fake_token(api_name, date_str):
        pytest.fail("the sync never walks the legacy file here")

    def _fake_ladder(table_name, date_str, max_back=5,
                     on_progress=None):
        return (date_str,
                ["RptDt", "TckrSymb", "TradAvrgPric", "FinInstrmQty",
                 "NtlFinVol"],
                [(date_str, "PETR4", "40,73", "43900", "1788071")])

    monkeypatch.setattr(se, "_get_download_token", _fake_token)
    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        _fake_ladder)
    res = se.sync(table="after_hours", force=True,
                 date_str="2026-12-18")
    assert res["status"] == "ok"
    assert B3_TABLES["after_hours"]["table"] == "after_hours"


def test_the_family_filter_bounds_the_catalog_history(monkeypatch):
    """[1.0.0.23] The ingest-side family filter — extra_catalog walks
    the SAME whole-catalog pages the instruments snapshot rides but
    RECORDS only its own families (receipts · rights · warrants ·
    block), and futures_catalog only the stock futures: one landing
    path (inside _upsert_table — no flow can forget it)."""
    from data_sources.b3.api import sync_engine as _se

    # the equities family filter
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm", "MktNm",
            "Asst"]
    rows = [
        ["2026-12-18", "BSLI10", "RECEIPTS", "CASH", "EQUITY-CASH",
         "BSLI"],
        ["2026-12-18", "PETR4", "SHARES", "CASH", "EQUITY-CASH",
         "PETR"],
        ["2026-12-18", "PETR4M", "SHARES",
         "Equity Block Trading Lot", "EQUITY-CASH", "PETR"],
        ["2026-12-18", "PETR4", "COMMON EQUITIES FORWARD", "FORWARD",
         "EQUITY-CASH", "PETR"],
        ["2026-12-18", "PETR4", "OPTION ON EQUITIES", "EQUITY CALL",
         "EQUITY-DERIVATE", "PETR"],
    ]
    out = _se._bdi_row_filter_rows("extra_catalog", cols,
                                   [list(r) for r in rows])
    # the receipt + the block lot ride; the share, the forward and the
    # option never do
    assert [r[1] for r in out] == ["BSLI10", "PETR4M"]

    # the derivatives family filter
    out = _se._bdi_row_filter_rows(
        "futures_catalog",
        ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm", "MktNm"],
        [["2026-12-18", "PETRPF27", "STOCK FUTURE", "FINANCIAL",
          "FUTURE"],
         ["2026-12-18", "PETRSZ26F27", "ROLLOVER", "FINANCIAL",
          "FUTURE"]])
    assert [r[1] for r in out] == ["PETRPF27"]

    # an unflagged table keeps everything
    out = _se._bdi_row_filter_rows("lending", cols,
                                   [list(r) for r in rows])
    assert len(out) == len(rows)
    # [1.0.0.24] a payload without the predicate's columns NEVER lands
    # (fail-closed — the 1.0.0.23 fail-open turn would have swallowed a
    # portal schema change and quietly landed the whole 79K-row page)
    out = _se._bdi_row_filter_rows("extra_catalog", ["RptDt", "TckrSymb"],
                                   [["2026-12-18", "PETR4"]])
    assert out is None
    # the derivatives spec needs the category column alone — SGMTNM
    # without SCTYCTGYNM still refuses (the BLOCK leg is an equal
    # citizen: extra_families needs BOTH columns)
    out = _se._bdi_row_filter_rows("futures_catalog", ["RptDt", "SgmtNm"],
                                   [["2026-12-18", "FUTURE"]])
    assert out is None


def test_the_filtered_empty_verdicts_split_their_landings(monkeypatch):
    """[1.0.0.24 → 1.0.0.25 → 1.0.0.26] THE SILENT WIPE, closed — and
    the honest zero-listing session OPENED, then BOUNDED (the reviews'
    shared P2 in three rounds): (a) a flagged table whose payload
    CARRIED rows but none belong to the family is the VALID-EMPTY day
    — on a FRESH date it lands as a recorded row_count=0 session
    (the honest empty, sync_state carries the zero, status "ok"); (b)
    a payload the filter CANNOT trust (its columns missing — fail
    closed) never reaches the DELETE: skipped_partial, the day's rows
    standing, the next sync retries; (c) [1.0.0.26] the SAME [] verdict
    on a date whose rows ALREADY stand is SUSPECT (claude 1's P3-4 ·
    claude 2's P2 · deepseek's P2 — a truncated page or a renamed
    category is indistinguishable from a genuine zero at the landing):
    the day is PRESERVED, skipped_partial, and the operator's escape
    is the exact-date forced sync (allow_zero_wipe)."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "extra_catalog", cols)

        # (a) a FRESH date's valid-empty — the honest recorded zero
        # (nothing to lose, the zero IS the answer)
        res = se._upsert_table(conn, "extra_catalog", cols,
                               [["2026-12-18", "PETR4", "SHARES", "CASH"]],
                               "2026-12-18")
        assert res["status"] == "ok"
        assert res["rows"] == 0
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 0
        zero = conn.execute(
            "SELECT row_count FROM sync_state WHERE table_name="
            "'extra_catalog' AND date='2026-12-18'").fetchone()
        assert zero and zero[0] == 0

        # (c) [1.0.0.26] the SAME verdict on a date that CARRIES rows
        # — the day is PRESERVED (the 1.0.0.25 turn would have wiped
        # it and recorded a zero the have-gate then owns forever)
        conn.execute(
            "INSERT INTO extra_catalog (RptDt, TckrSymb, SctyCtgyNm, "
            "SgmtNm) VALUES ('2026-12-17', 'BSLI10', 'RECEIPTS', 'CASH')")
        conn.commit()
        res = se._upsert_table(conn, "extra_catalog", cols,
                               [["2026-12-17", "PETR4", "SHARES", "CASH"]],
                               "2026-12-17")
        assert res["status"] == "skipped_partial"
        assert res["rows"] == 1                      # the kept day's count
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 1                 # the row survived
        # the operator's escape: the exact-date forced sync takes the
        # portal at its word and records the zero
        res = se._upsert_table(conn, "extra_catalog", cols,
                               [["2026-12-17", "PETR4", "SHARES", "CASH"]],
                               "2026-12-17", allow_zero_wipe=True)
        assert res["status"] == "ok"
        assert res["rows"] == 0
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 0                 # the wipe happened

        # (b) the filter's columns are gone — fail-closed, day survives
        conn.execute(
            "INSERT INTO extra_catalog (RptDt, TckrSymb, SctyCtgyNm, "
            "SgmtNm) VALUES ('2026-12-18', 'BSLI10', 'RECEIPTS', 'CASH')")
        conn.commit()
        res = se._upsert_table(conn, "extra_catalog",
                               ["RptDt", "TckrSymb"],
                               [["2026-12-18", "PETR4"]], "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 1

        # (d) [1.0.0.25] a FLAGGED table's EMPTY payload is the fail-
        # closed verdict too (the catalog is never empty — a zero-row
        # answer is a portal anomaly, never the family's honest zero)
        res = se._upsert_table(conn, "extra_catalog", cols, [], "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 1
    finally:
        conn.close()


def test_the_drift_guard_refuses_an_unknown_vocabulary(monkeypatch):
    """[1.0.0.26] THE DRIFT GUARD (claude 2's P2 suggestion — "accept a
    zero session only when the payload's category vocabulary still
    contains at least one known BDI category"; deepseek's truncated
    page residual): a payload whose rows ALL carry categories the
    classifier knows nothing about is a wholesale portal rename, not
    the family's honest zero — the [] verdict flips to fail-closed
    (None), the day is preserved, and the log NAMES the unknown tokens
    (the vocabulary fix's own evidence). A payload with a known
    category still answers [] (the genuine zero — the 1.0.0.25
    contract, kept)."""
    from data_sources.b3.api import sync_engine as _se
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    lines: list[str] = []
    monkeypatch.setattr(_se, "_progress", lambda m: lines.append(m),
                        raising=False)

    # the wholesale rename: every category unknown
    out = _se._bdi_row_filter_rows("extra_catalog", cols, [
        ["2026-12-18", "PETR4", "ACOES", "CASH"],
        ["2026-12-18", "BSLI10", "RECIBOS", "CASH"],
    ])
    assert out is None
    assert any("DESCONHECIDO" in ln for ln in lines)

    # the derivatives spec rides its own vocabulary (the equities
    # values are not known there)
    out = _se._bdi_row_filter_rows("futures_catalog", cols, [
        ["2026-12-18", "PETRPF27", "SHARES", "FINANCIAL"],
    ])
    assert out is None

    # a KNOWN category + zero family rows — still the honest []
    out = _se._bdi_row_filter_rows("extra_catalog", cols, [
        ["2026-12-18", "PETR4", "SHARES", "CASH"],
    ])
    assert out == []

    # [1.0.0.27] THE TARGETED RENAME (openai's P2-3 on the 1.0.0.26
    # round): a known category (SHARES) alongside an UNKNOWN one
    # (CERTIFICADOS — a renamed receipts family) used to answer the
    # honest [] and record a false zero on a fresh date; the guard now
    # fails closed on ANY unknown non-empty token, the tokens named
    lines.clear()
    out = _se._bdi_row_filter_rows("extra_catalog", cols, [
        ["2026-12-18", "PETR4", "SHARES", "CASH"],
        ["2026-12-18", "BSLI10", "CERTIFICADOS", "CASH"],
    ])
    assert out is None
    assert any("CERTIFICADOS" in ln for ln in lines), lines

    # [1.0.0.27] THE UNREGISTERED-SPEC FENCE (z.ai's P3-4): a future
    # third bdi_row_filter spec that forgot to register its vocabulary
    # used to fail OPEN (empty vocab — the drift guard silently off,
    # _keep falling through to True). It fails CLOSED and LOUD now.
    lines.clear()
    _se.B3_TABLES = {**_se.B3_TABLES, "fake_flagged": {
        "bdi_row_filter": "third_spec", "table": "fake_flagged"}}
    try:
        out = _se._bdi_row_filter_rows("fake_flagged", cols, [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
        ])
        assert out is None
        assert any("BDI_FILTER_VOCABULARY" in ln for ln in lines), lines
    finally:
        _se.B3_TABLES = {
            k: v for k, v in _se.B3_TABLES.items()
            if k != "fake_flagged"}

    # the family rows themselves still ride (the sanity leg)
    out = _se._bdi_row_filter_rows("extra_catalog", cols, [
        ["2026-12-18", "BSLI10", "RECEIPTS", "CASH"],
    ])
    assert out and out[0][1] == "BSLI10"


def test_the_drift_guard_preserves_a_populated_day_end_to_end(monkeypatch):
    """[1.0.0.26 → 1.0.0.27] claude 1's exact reproduction (his P3-4),
    now in TWO legs: after a good landing (family rows + SHARES rows),
    (a) a payload whose categories are ALL known but carry zero family
    rows answers [] over a date that CARRIES rows — the
    zero-on-a-populated-day guard keeps the day (skipped_partial, the
    1.0.0.26 contract); (b) a payload whose family categories were
    RENAMED — with the SHARES rows still alongside — is the targeted
    rename openai's P2-3 named on the 1.0.0.26 round: it used to pass
    the 1.0.0.26 drift guard (SHARES is known) and only the
    populated-day guard stood; the [1.0.0.27] any-unknown-token rule
    now fails it closed at the FILTER itself (None — skipped_partial
    with the day's rows standing, the unknown tokens named in the
    log). Both legs keep the good day's rows; the next sync retries."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "extra_catalog", cols)
        # the good landing: two family rows
        conn.executemany(
            "INSERT INTO extra_catalog (RptDt, TckrSymb, SctyCtgyNm, "
            "SgmtNm) VALUES (?,?,?,?)",
            [("2026-12-18", "BSLI10", "RECEIPTS", "CASH"),
             ("2026-12-18", "AMER14", "RIGHTS", "CASH")])
        conn.commit()
        # (a) the all-known payload, zero family rows, populated day
        res = se._upsert_table(conn, "extra_catalog", cols, [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
        ], "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert res["rows"] == 2
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 2       # the good day's rows survived
        # (b) the renamed-family payload (SHARES still known, family
        # tokens the classifier no longer knows) — the [1.0.0.27]
        # drift guard refuses it BEFORE the zero guard is reached
        res = se._upsert_table(conn, "extra_catalog", cols, [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
            ["2026-12-18", "BSLI10", "RECIBO", "CASH"],
            ["2026-12-18", "AMER14", "DIREITOS", "CASH"],
        ], "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert res["rows"] == 0        # no sync_state record — honest 0
        assert (conn.execute("SELECT COUNT(*) FROM extra_catalog")
                .fetchone()[0]) == 2   # the good day's rows still stand
    finally:
        conn.close()


def test_the_walk_records_the_valid_empty_day_and_misses_the_closed(monkeypatch):
    """[1.0.0.24 → 1.0.0.25] THE WALK SIDE — the two verdicts: (a) a
    date whose answer's rows all fail the family filter is the
    VALID-EMPTY day — the walk LANDS it as the recorded zero-listing
    session (no table row, a row_count=0 sync_state record — the
    "what was listed that pregão" answer is the honest zero) and the
    OLDER dates keep walking; the have-gate reads the sync_state
    record, so the next walk never re-fetches the recorded empty.
    (b) a fail-closed answer (the filter's columns missing) counts as
    the silent attempt it always did — never a landing."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    thin = ["RptDt", "TckrSymb"]

    def _fake_ladder(table_name, date_str, max_back=5, on_progress=None):
        # 12-17 answers rows that ALL fail the family predicate (the
        # valid-empty day); 12-16 carries a receipts row; 12-15 answers
        # a payload WITHOUT the filter columns (fail-closed); every
        # other date answers nothing
        if str(date_str) == "2026-12-17":
            return (date_str, list(cols),
                    [(date_str, "PETR4", "SHARES", "CASH")])
        if str(date_str) == "2026-12-16":
            return (date_str, list(cols),
                    [(date_str, "BSLI10", "RECEIPTS", "CASH")])
        if str(date_str) == "2026-12-15":
            return (date_str, list(thin),
                    [(date_str, "PETR4")])
        return None

    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        _fake_ladder)
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "extra_catalog", cols)
        conn.execute(
            "INSERT INTO extra_catalog (RptDt, TckrSymb, SctyCtgyNm, "
            "SgmtNm) VALUES ('2026-12-18', 'BSLI10', 'RECEIPTS', 'CASH')")
        conn.commit()
        landed = se._bdi_history_backfill(conn, "extra_catalog",
                                          "2026-12-18")
        # 12-16 landed a row; 12-17 landed the RECORDED ZERO session —
        # both count (both are recorded pregões); 12-15's fail-closed
        # answer never landed
        assert landed == 2
        dates = {str(r[0])[:10] for r in conn.execute(
            "SELECT DISTINCT RptDt FROM extra_catalog")}
        assert "2026-12-16" in dates
        assert "2026-12-17" not in dates
        # the valid-empty day left NO table row (the honest zero) but
        # its sync_state record carries it — the recorded session
        rec = conn.execute(
            "SELECT row_count FROM sync_state WHERE table_name="
            "'extra_catalog' AND date='2026-12-17'").fetchone()
        assert rec and rec[0] == 0

        # the have-gate reads the record: a SECOND walk never re-fetches
        # 12-17 (the recorded zero is a have-date) — only the still-open
        # older dates walk
        calls = []

        def _counting_ladder(table_name, date_str, max_back=5,
                             on_progress=None):
            calls.append(str(date_str))
            return _fake_ladder(table_name, date_str, max_back,
                                on_progress)
        monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                            _counting_ladder)
        landed2 = se._bdi_history_backfill(conn, "extra_catalog",
                                           "2026-12-18")
        assert landed2 == 0
        assert "2026-12-17" not in calls
        assert "2026-12-16" not in calls
    finally:
        conn.close()


def test_a_zero_verdict_without_rptdt_never_wipes(monkeypatch):
    """[1.0.0.27] deepseek's P2-2 on the 1.0.0.26 round, the unit he
    asked for ("full-snapshot table with rows=[] must not DELETE"):
    the old prev-count fell back to the table's FIRST column when
    RptDt was absent — an arbitrary column (``TckrSymb LIKE
    '2026-12-22%'`` answers 0 on a full-snapshot catalog), so the
    guard PASSED exactly where a wipe is most expensive and an empty
    INSERT could follow the full DELETE. A flagged table without a
    RptDt column cannot prove its zero honest — it fails closed now
    (skipped_partial, the standing rows preserved, the escape command
    in the message)."""
    from data_sources.b3.api import catalog as _cat
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["TckrSymb", "SctyCtgyNm", "SgmtNm"]
    _fake = {**se.B3_TABLES, "fake_nodate": {
        "bdi_row_filter": "extra_families", "table": "fake_nodate"}}
    # BOTH bindings ride the patch (catalog's own global — ensure_schema
    # reads it — and sync_engine's from-import)
    monkeypatch.setattr(se, "B3_TABLES", _fake)
    monkeypatch.setattr(_cat, "B3_TABLES", _fake)
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "fake_nodate", cols)
        conn.execute(
            "INSERT INTO fake_nodate (TckrSymb, SctyCtgyNm, SgmtNm) "
            "VALUES ('BSLI10', 'RECEIPTS', 'CASH')")
        conn.commit()
        res = se._upsert_table(conn, "fake_nodate", cols, [
            ["PETR4", "SHARES", "CASH"],
        ], "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert (conn.execute("SELECT COUNT(*) FROM fake_nodate")
                .fetchone()[0]) == 1      # the standing row survived
        assert "sync(" in res["message"]   # the escape command rides
    finally:
        conn.close()


def test_a_fresh_date_zero_after_a_populated_session_is_marked_suspect(
        monkeypatch, capsys):
    """[1.0.0.27] THE SUSPECT-ZERO MARKER (claude 1's edge on the
    1.0.0.26 guards): a rename with a KNOWN category still in the
    payload, landing on a FRESH date, records a false zero session —
    the populated-day guard only protects days that already carry
    rows. The fresh date's zero still lands (the 1.0.0.25 contract —
    the recorded empty IS the answer), but it lands MARKED: when the
    family's last recorded session carried rows, the log names the
    fall as SUSPEITO with the previous count (the evidence trail for
    a truncated page or a renamed family the drift guard could not
    see — all categories known, zero family rows anyway)."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "extra_catalog", cols)
        # the populated session: a recorded 2-row day (12-17)
        se._upsert_table(conn, "extra_catalog", cols, [
            ["2026-12-17", "BSLI10", "RECEIPTS", "CASH"],
            ["2026-12-17", "AMER14", "RIGHTS", "CASH"],
        ], "2026-12-17")
        # the fresh date (12-18) answers a known-vocabulary payload
        # with zero family rows — lands as the honest zero, MARKED
        se._upsert_table(conn, "extra_catalog", cols, [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
        ], "2026-12-18")
        err = capsys.readouterr().err
        assert "SUSPEITO" in err and "2 linhas" in err, err
    finally:
        conn.close()


def test_a_registered_but_unimplemented_spec_fails_closed(monkeypatch):
    """[1.0.0.28] THE IMPLEMENTATION REGISTRY (openai's P3-3 on the
    1.0.0.27 round): a spec that REGISTERED its vocabulary in
    catalog.BDI_FILTER_VOCABULARY but never got its classifier branch
    in _keep() used to fall through to ``return True`` — a fail-OPEN
    landing of the whole unfiltered payload under a filter the table
    never asked to disable. The registry is explicit now: a spec with
    vocabulary but no implementation is a LOUD fail-closed verdict
    (None), exactly like the unregistered one (z.ai's P3-4 fence,
    pinned one block up)."""
    from data_sources.b3.api import catalog as _cat
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    lines: list[str] = []
    monkeypatch.setattr(se, "_progress", lambda m: lines.append(m),
                        raising=False)
    monkeypatch.setitem(
        _cat.BDI_FILTER_VOCABULARY, "phantom_spec", frozenset({"SHARES"}))
    monkeypatch.setattr(
        se, "B3_TABLES",
        {**se.B3_TABLES, "phantom_flagged": {
            "bdi_row_filter": "phantom_spec", "table": "phantom_flagged"}})
    try:
        out = se._bdi_row_filter_rows("phantom_flagged", cols, [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
        ])
        assert out is None
        assert any("nenhum classificador implementado" in ln
                   for ln in lines), lines
    finally:
        monkeypatch.undo()


def test_the_forced_exact_date_escape_lands_the_zero_behind_the_fences(
        monkeypatch, capsys):
    """[1.0.0.28] THE ESCAPE THE DOCS ALWAYS PROMISED (z.ai's P2 on the
    1.0.0.27 round): the drift guard's log line and API.md both say
    "force o pregão exato para gravar o zero", but the rows-is-None
    branch never looked at allow_zero_wipe — the pasted escape command
    answered skipped_partial again, forever. The forced exact-date sync
    (allow_zero_wipe=True) against a RENAMED-family payload (the
    drift-guard None verdict) now lands the operator's explicit zero:
    the day's stale rows go, the recorded session carries 0. The
    automatic paths keep the fence — the unforced leg below still
    refuses with the day standing."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    cols = ["RptDt", "TckrSymb", "SctyCtgyNm", "SgmtNm"]
    lines: list[str] = []
    monkeypatch.setattr(se, "_progress", lambda m: lines.append(m),
                        raising=False)
    conn = connect("extra_catalog", read_only=False)
    try:
        ensure_schema(conn, "extra_catalog", cols)
        # the good day: two family rows standing on 12-18
        se._upsert_table(conn, "extra_catalog", cols, [
            ["2026-12-18", "BSLI10", "RECEIPTS", "CASH"],
            ["2026-12-18", "AMER14", "RIGHTS", "CASH"],
        ], "2026-12-18")
        # the renamed-family payload (the drift-guard None verdict)
        renamed = [
            ["2026-12-18", "PETR4", "SHARES", "CASH"],
            ["2026-12-18", "BSLI10", "RECIBO", "CASH"],
        ]
        # (a) the AUTOMATIC path keeps the fence — the day stands
        res = se._upsert_table(conn, "extra_catalog", cols, renamed,
                               "2026-12-18")
        assert res["status"] == "skipped_partial"
        assert (conn.execute(
            "SELECT COUNT(*) FROM extra_catalog WHERE RptDt LIKE '2026-12-18%'"
        ).fetchone()[0]) == 2
        # (b) the FORCED exact-date ask pierces it — the zero lands
        res = se._upsert_table(conn, "extra_catalog", cols, renamed,
                               "2026-12-18", allow_zero_wipe=True)
        assert res["status"] == "ok", res
        assert res["rows"] == 0
        assert (conn.execute(
            "SELECT COUNT(*) FROM extra_catalog WHERE RptDt LIKE '2026-12-18%'"
        ).fetchone()[0]) == 0
        assert any("zero explícito" in ln for ln in lines), lines
    finally:
        conn.close()

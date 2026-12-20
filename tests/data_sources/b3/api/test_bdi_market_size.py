"""tests/data_sources/b3/api/test_bdi_market_size.py — [1.0.0.19] THE
BDI MARKET-SIZE EXPANSION's own pins.

The live facts this file pins against (verified against the portal
2026-12-19, paged AND export routes — columns AND rows):

  SharesInvesVolum — 5 cols (TckrSymb/Purchase/Sales/Partmil/PartPer),
    5 rows/day, one per INVESTOR TYPE (Institucionais · Instituições
    Financeiras · Investidor Estrangeiro · Investidores Individuais ·
    Outros). The paged DRP route answers it with metadata + ZERO rows
    on every date probed — only the EXPORT route serves the rows (the
    ladder's fallback is the winning path, exactly as the big catalogs).
    NO session-date column → the ladder's winning date is INJECTED as
    RptDt.

  DerivativesMtM — 6 cols (TckrSymb/XprtnDt/ClnrDays/AdjstdQtTax/
    SwpDscntFctr/MktVal), 5 rows/day, one per SERIES of the curve (the
    SCS family on 2026-12-18); XprtnDt answers ISO with a T00:00:00
    suffix. No date column → injected RptDt.

  DailyAverageDerivatives2 — 4 cols (TckrSymb/TotalWithMinis/
    TotalNoMinis/ColOrder), 9 rows, one per PERIOD (Dia · Mês · … ·
    Ano anterior); TckrSymb carries the PERIOD, ColOrder the portal's
    own ordering. No date column → injected RptDt.

The number semantics the readers must own: the BDI stringify lands JSON
numbers as DOT-decimals ("49257.5019928"), NOT the CSV family's PT-BR
comma shape — the generic _to_float (parse_br_number) would read
"13.48" as 1348.0 (the dot stripped as a thousands separator).
"""
from __future__ import annotations

import sqlite3

import pytest

from data_sources.b3.api import instruments_bdi
from data_sources.b3.api import sync_engine as se


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


# ── the live-verified payloads (the probe's own answers) ─────────────────────

SIV_COLS = ["TckrSymb", "Purchase", "Sales", "Partmil", "PartPer"]
SIV_ROWS = [["Institucionais", "99393517", "13.48", "92288561", "12.51"],
            ["Instituições Financeiras", "10743657", "1.46", "7614574",
             "1.03"],
            ["Investidor Estrangeiro", "213326984", "28.92",
             "230585643", "31.26"],
            ["Investidores Individuais", "41756163", "5.66", "36786138",
             "4.99"],
            ["Outros", "3554278", "0.48", "1499682", "0.2"]]

MTM_COLS = ["TckrSymb", "XprtnDt", "ClnrDays", "AdjstdQtTax",
            "SwpDscntFctr", "MktVal"]
MTM_ROWS = [["SCSF704", "2027-01-04T00:00:00", "17", "31.921",
             "1.015073805555555", "49257.5019928"],
            ["SCSG701", "2027-02-01T00:00:00", "45", "15.375",
             "1.01921875", "49057.182278"],
            ["SCSH701", "2027-03-01T00:00:00", "73", "11.678",
             "1.023680388888888", "48843.3700036"]]

DAD_COLS = ["TckrSymb", "TotalWithMinis", "TotalNoMinis", "ColOrder"]
DAD_ROWS = [["Mês", "44228588.64285714", "23384989", "2"],
            ["Dia", "51901504", "35144734", "1"],
            ["Ano", "54566831.25311203", "33558926.493775934", "8"]]


# ── the catalog registry ──────────────────────────────────────────────────────

def test_b3_tables_registers_the_market_size_trio():
    """The [1.0.0.19] entries: three BDI-only tables (no legacy CSV
    file ever existed), no own date column (bdi_inject_rptdt on all
    three — the ladder's winning date rides every row), SharesInvesVolum
    in its own db (the after_hours naming pattern) and the two
    derivatives tables sharing the derivatives_summary.db chapter file
    (one TABLE per BDI table, the lending.db pattern)."""
    from data_sources.b3.api.catalog import B3_TABLES
    assert B3_TABLES["investor_volume"]["bdi_table"] == "SharesInvesVolum"
    assert B3_TABLES["investor_volume"]["bdi_only"] is True
    assert B3_TABLES["investor_volume"]["bdi_inject_rptdt"] is True
    assert B3_TABLES["investor_volume"]["db_file"] == "investor_volume.db"
    assert B3_TABLES["investor_volume"]["table"] == "investor_volume"
    assert "full_snapshot" not in B3_TABLES["investor_volume"]

    assert B3_TABLES["derivatives_mtm"]["bdi_table"] == "DerivativesMtM"
    assert B3_TABLES["derivatives_mtm"]["bdi_only"] is True
    assert B3_TABLES["derivatives_mtm"]["bdi_inject_rptdt"] is True
    assert B3_TABLES["derivatives_mtm"]["db_file"] == \
        "derivatives_summary.db"
    assert B3_TABLES["derivatives_mtm"]["table"] == "derivatives_mtm"

    assert B3_TABLES["derivatives_daily_average"]["bdi_table"] == \
        "DailyAverageDerivatives2"
    assert B3_TABLES["derivatives_daily_average"]["bdi_only"] is True
    assert B3_TABLES["derivatives_daily_average"]["bdi_inject_rptdt"] is True
    assert B3_TABLES["derivatives_daily_average"]["db_file"] == \
        "derivatives_summary.db"
    assert B3_TABLES["derivatives_daily_average"]["table"] == \
        "derivatives_daily_average"


# ── the sync path, end to end (the stubbed ladder) ────────────────────────────

def _serve(monkeypatch, cols, rows, date="2026-12-18"):
    monkeypatch.setattr(
        instruments_bdi, "_fetch_catalog_dated",
        lambda *a, **k: (date, cols, [list(r) for r in rows]))


def test_the_market_size_trio_lands_through_the_bdi_only_path(monkeypatch):
    """The bdi_only flag routes sync() past the legacy CSV walk
    straight to the ladder; the SAME _upsert_table lands each table
    with the INJECTED RptDt (none of the payloads carries a date column
    — the ladder's winning date is the per-date replace key) and an
    honest sync_state row under its own table_name."""
    from data_sources.b3.api.catalog import db_path

    # SharesInvesVolum → investor_volume.db (its own db file)
    _serve(monkeypatch, SIV_COLS, SIV_ROWS)
    res = se.sync(table="investor_volume", date_str="2026-12-18")
    assert res["status"] == "ok"
    assert res["rows"] == 5
    conn = sqlite3.connect(str(db_path("investor_volume")))
    conn.row_factory = sqlite3.Row
    try:
        cols = [r["name"] for r in conn.execute(
            "PRAGMA table_info(investor_volume)").fetchall()
            if r["name"] != "_ingested_at"]
        assert cols[0] == "RptDt"                # the injected column
        assert cols[1:] == SIV_COLS              # the portal's own
        row = conn.execute(
            "SELECT RptDt, TckrSymb, Purchase, PartPer FROM "
            "investor_volume").fetchone()
        assert row["RptDt"] == "2026-12-18"       # the winning date
        assert row["TckrSymb"] == "Institucionais"
        assert row["Purchase"] == "99393517"     # verbatim strings
        st = conn.execute(
            "SELECT row_count FROM sync_state WHERE "
            "table_name='investor_volume'").fetchone()
        assert st["row_count"] == 5
    finally:
        conn.close()

    # the two derivatives tables → the SAME derivatives_summary.db
    _serve(monkeypatch, MTM_COLS, MTM_ROWS)
    res = se.sync(table="derivatives_mtm", date_str="2026-12-18")
    assert res["status"] == "ok"
    assert res["rows"] == 3
    _serve(monkeypatch, DAD_COLS, DAD_ROWS)
    res = se.sync(table="derivatives_daily_average", date_str="2026-12-18")
    assert res["status"] == "ok"
    assert res["rows"] == 3

    conn = sqlite3.connect(str(db_path("derivatives_mtm")))
    conn.row_factory = sqlite3.Row
    try:
        # the chapter file carries BOTH tables, each its own sync_state
        tables = {r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"derivatives_mtm", "derivatives_daily_average"} <= tables
        for tbl, n in (("derivatives_mtm", 3),
                       ("derivatives_daily_average", 3)):
            st = conn.execute(
                "SELECT row_count FROM sync_state WHERE table_name=?",
                (tbl,)).fetchone()
            assert st and st["row_count"] == n
    finally:
        conn.close()


def test_the_per_date_replace_owns_the_injected_rptdt(monkeypatch):
    """A second sync of the SAME date REPLACES per-date (the injected
    RptDt is the delete key — no duplicates survive); a second sync of
    a NEWER date APPENDS (the history ACCRUES, one snapshot per day —
    the dates the surface's series read)."""
    from data_sources.b3.api.catalog import db_path

    _serve(monkeypatch, SIV_COLS, SIV_ROWS[:2])
    assert se.sync(table="investor_volume",
                   date_str="2026-12-18")["status"] == "ok"

    _serve(monkeypatch, SIV_COLS, SIV_ROWS[:2], date="2026-12-17")
    assert se.sync(table="investor_volume", date_str="2026-12-17",
                   force=True)["status"] == "ok"

    _serve(monkeypatch, SIV_COLS, SIV_ROWS, date="2026-12-18")
    assert se.sync(table="investor_volume", date_str="2026-12-18",
                   force=True)["status"] == "ok"

    conn = sqlite3.connect(str(db_path("investor_volume")))
    try:
        by_date = dict(conn.execute(
            "SELECT RptDt, COUNT(*) FROM investor_volume "
            "GROUP BY RptDt").fetchall())
        # D-1's 2 rows survive; D-0 replaced 2 → 5 (never 2+5 doubles)
        assert by_date == {"2026-12-17": 2, "2026-12-18": 5}
    finally:
        conn.close()


def test_the_ladder_failure_answers_no_data_honestly(monkeypatch):
    """The portal's own DRP instability (the SharesInvesVolum paged
    shape — metadata + zero rows — is WHY the ladder needs the export
    fallback): when neither route yields rows, the honest answer is
    no_data, never a half-landed table."""
    monkeypatch.setattr(instruments_bdi, "_fetch_catalog_dated",
                        lambda *a, **k: None)
    res = se.sync(table="derivatives_mtm", date_str="2026-12-18")
    assert res["status"] == "no_data"
    assert "derivatives_mtm" in res.get("error", "") or \
        "2026-12-18" in res.get("error", "")


# ── the readers (query_engine) ────────────────────────────────────────────────

def _seed(table_key: str, cols: list[str], rows: list[list[str]],
          dates: list[str]) -> None:
    """Seed one BDI family table through the REAL schema machinery
    (ensure_schema) — the columns land exactly as the sync would land
    them (RptDt injected first)."""
    from data_sources.b3.api.catalog import connect
    conn = connect(table_key, read_only=False)
    try:
        from data_sources.b3.api.catalog import ensure_schema
        ensure_schema(conn, table_key, ["RptDt"] + cols)
        for i, d in enumerate(dates):
            for r in rows:
                vals = [d] + list(r) + [f"2026-12-19T0{i}:00:00"]
                conn.execute(
                    f"INSERT INTO {table_key} ({', '.join(['RptDt'] + cols)}"
                    ", _ingested_at) VALUES ("
                    + ", ".join(["?"] * (len(cols) + 2)) + ")", vals)
        conn.commit()
    finally:
        conn.close()


def test_investor_volume_reads_the_latest_day_parsed():
    """The default read: the table's NEWEST day (max(RptDt) — the
    one-snapshot contract), rows verbatim-ordered, the DOT-decimal
    numbers parsed honestly (Purchase/Partmil are R$ mil; Sales/PartPer
    the % shares)."""
    from data_sources.b3.api.query_engine import investor_volume
    _seed("investor_volume", SIV_COLS, SIV_ROWS,
          ["2026-12-17", "2026-12-18"])
    out = investor_volume()
    assert out["status"] == "ok"
    assert out["table"] == "investor_volume"
    assert out["bdi_table"] == "SharesInvesVolum"
    assert out["db"] == "investor_volume.db"
    assert out["date"] == "2026-12-18"
    assert out["requested_date"] == ""
    assert out["count"] == 5
    assert out["columns"] == ["RptDt"] + SIV_COLS
    assert out["dates"] == ["2026-12-17", "2026-12-18"]
    first = out["rows"][0]
    assert first == {"TckrSymb": "Institucionais",
                     "Purchase": 99393517.0, "Sales": 13.48,
                     "Partmil": 92288561.0, "PartPer": 12.51}
    # the exact-date read honors the day exactly
    assert investor_volume("2026-12-17")["date"] == "2026-12-17"
    assert investor_volume("2026-12-17")["requested_date"] == "2026-12-17"


def test_derivatives_mtm_orders_the_curve_and_normalizes_the_date():
    """The MtM read: rows ordered by ClnrDays ascending (the portal's
    own columnOrder), XprtnDt normalized to YYYY-MM-DD (the storage
    keeps B3's verbatim T00:00:00 suffix), every number dot-parsed."""
    from data_sources.b3.api.query_engine import derivatives_mtm
    _seed("derivatives_mtm", MTM_COLS, MTM_ROWS, ["2026-12-18"])
    out = derivatives_mtm()
    assert out["status"] == "ok"
    assert out["bdi_table"] == "DerivativesMtM"
    assert out["db"] == "derivatives_summary.db"
    assert out["date"] == "2026-12-18"
    assert [r["TckrSymb"] for r in out["rows"]] == \
        ["SCSF704", "SCSG701", "SCSH701"]       # ClnrDays ASC
    first = out["rows"][0]
    assert first["XprtnDt"] == "2027-01-04"     # the T00:00:00 stripped
    assert first["ClnrDays"] == 17.0
    assert first["MktVal"] == pytest.approx(49257.5019928)


def test_derivatives_daily_average_orders_by_the_portals_own_order():
    """The averages read: rows ordered by ColOrder (the portal's own
    ordering — the seeded rows land shuffled and the read answers
    Dia · Mês · Ano), the period on TckrSymb (the portal reuses the
    column name — NOT a ticker)."""
    from data_sources.b3.api.query_engine import derivatives_daily_average
    _seed("derivatives_daily_average", DAD_COLS, DAD_ROWS,
          ["2026-12-18"])
    out = derivatives_daily_average()
    assert out["status"] == "ok"
    assert out["bdi_table"] == "DailyAverageDerivatives2"
    assert out["db"] == "derivatives_summary.db"
    assert [r["TckrSymb"] for r in out["rows"]] == ["Dia", "Mês", "Ano"]
    assert out["rows"][0] == {"TckrSymb": "Dia",
                              "TotalWithMinis": 51901504.0,
                              "TotalNoMinis": 35144734.0,
                              "ColOrder": 1.0}


def test_the_readers_empty_states_are_honest():
    """not_synced when the db never landed; not_found when the day (or
    the whole table) has no rows — the same envelope keys, rows=[],
    and the error explaining why. The chapter db's sibling case:
    derivatives_summary.db EXISTS (mtm landed) but the daily-average
    table never did → its own reader still answers not_synced."""
    from data_sources.b3.api.query_engine import (
        derivatives_daily_average, derivatives_mtm, investor_volume)

    # nothing synced at all
    out = investor_volume()
    assert out["status"] == "not_synced"
    assert out["count"] == 0 and out["rows"] == []
    assert out["error"]

    # the chapter's sibling case (mtm landed, averages did not)
    _seed("derivatives_mtm", MTM_COLS, MTM_ROWS, ["2026-12-18"])
    out = derivatives_daily_average()
    assert out["status"] == "not_synced"
    assert "derivatives_daily_average" in out["error"]
    assert derivatives_mtm()["status"] == "ok"   # the sibling answers

    # the day asked for has no rows
    out = derivatives_mtm("2026-12-15")
    assert out["status"] == "not_found"
    assert out["count"] == 0 and out["rows"] == []
    assert out["dates"] == ["2026-12-18"]       # the history disclosed


def test_the_bdi_float_parses_dot_first_never_the_ptbr_misparse():
    """[1.0.0.19] THE NUMBER SEMANTICS — the BDI stringify lands JSON
    numbers as DOT-decimals; the generic _to_float (parse_br_number)
    treats the dot as a thousands separator and would corrupt
    "13.48" → 1348.0 / "49257.5019928" → 492575019928.0. _bdi_float
    parses DOT-first, the comma shape as the fallback, and anything
    else answers None (never a wrong number)."""
    from data_sources.b3.api.query_engine import _bdi_float, _strike_float
    from data_sources.ddm._parsers import parse_br_number
    assert _bdi_float("49257.5019928") == pytest.approx(49257.5019928)
    assert _bdi_float("13.48") == 13.48
    assert _bdi_float("1,5") == 1.5              # the comma fallback
    assert _bdi_float("") is None
    assert _bdi_float(None) is None
    assert _bdi_float("--") is None
    # the corruption the dot-first rule exists to prevent — the PT-BR
    # parser itself (the engine's generic _to_float rode it until
    # [1.0.0.22], when the strike and forward-price sites moved to
    # _strike_float and the dead wrapper left the module)
    assert parse_br_number("13.48") == 1348.0
    # the engine's own price sites are immune: the same dot shape reads
    # as the price on _strike_float (the strike + forward joins)
    assert _strike_float("13.48") == 13.48


def test_the_generic_query_serves_the_new_tables():
    """The generic query() door: the new tables ride B3_TABLES, so the
    table= read works (columns discovered by PRAGMA — no hardcoded
    schema anywhere)."""
    from data_sources.b3.api.query_engine import query
    _seed("investor_volume", SIV_COLS, SIV_ROWS, ["2026-12-18"])
    out = query(table="investor_volume", limit=2)
    assert out["status"] == "ok"
    assert out["count"] == 2
    assert out["columns"][0] == "RptDt"
    assert out["rows"][0]["TckrSymb"] == "Institucionais"


# ── the freshness key (the chapter db's own grain) ──────────────────────────

def test_the_derivatives_summary_pair_freshness_is_keyed_by_table():
    """The (database, table_name) key, the lending pair's own pin:
    derivatives_mtm and derivatives_daily_average BOTH live in
    derivatives_summary.db, and the un-filtered probe would answer
    the file's NEWEST sync_state row for BOTH sources — syncing the
    MtM curve made the averages source look fresh. The filter keys
    each source by its own table's moment."""
    import tempfile
    from pathlib import Path

    from skills._freshness import _check_db_freshness
    from data_sources.b3.api.catalog import db_path as _b3_api_db

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "derivatives_summary.db"
        conn = sqlite3.connect(str(p))
        conn.execute(
            "CREATE TABLE sync_state (table_name TEXT, date TEXT,"
            " synced_at TEXT, row_count INTEGER, page_count INTEGER,"
            " last_page INTEGER, PRIMARY KEY (table_name, date))")
        conn.execute(
            "INSERT INTO sync_state (table_name, date, synced_at,"
            " row_count) VALUES ('derivatives_mtm', '2026-12-18',"
            " '2026-12-19T20:05:00', 5)")
        conn.execute(
            "INSERT INTO sync_state (table_name, date, synced_at,"
            " row_count) VALUES ('derivatives_daily_average',"
            " '2026-12-18', '2026-12-19T06:10:00', 9)")
        conn.commit()
        conn.close()

        mtm = _check_db_freshness(p, table_name="derivatives_mtm")
        avg = _check_db_freshness(
            p, table_name="derivatives_daily_average")
        # each source reads ITS OWN table's moment — the un-filtered
        # read answered 20:05 for both (the newer row).
        assert mtm == "2026-12-19T20:05:00"
        assert avg == "2026-12-19T06:10:00"

        # a table with NO row of its own reads empty — the honest
        # "not landed", even though the shared file carries the
        # sibling table's fresh row.
        assert _check_db_freshness(
            p, table_name="derivatives_daily_average_x") == ""

        # the catalog's own db_path answers the same file for both
        assert _b3_api_db("derivatives_mtm") == \
            _b3_api_db("derivatives_daily_average")

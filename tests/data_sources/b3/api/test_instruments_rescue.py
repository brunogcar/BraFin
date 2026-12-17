"""tests/data_sources/b3/api/test_instruments_rescue.py — [1.0.0.7]
THE INSTRUMENTS SOURCE REPAIR's own pins.

The B3 diagnosis (verified live 2026-12-16): the legacy
InstrumentsConsolidated file is retired (requestname answers HTTP 400
for every date; the trades family still answers tokens), the successor
is the BDI portal's InstrumentsEquities table (a POST paging API whose
DRP backend is itself unstable today), and a fresh install's
instruments.db died "tabelas ausentes" with the source stuck in
"fontes jamais sincronizadas". This file pins the repair's own
contracts:

  - the BDI paging client (the route, the page walk, BOTH row shapes,
    the honest None on any failure);
  - the cotahist compose (the fresh-install fallback: the table gets
    created, the rows carry the `_fallback` marker, the category rides
    the spec's own first token, one row per symbol);
  - the sync's rescue routing (legacy file gone → BDI → compose; a
    machine with an EXISTING catalog keeps it — only the date's
    refresh failed);
  - the shared _upsert_table path (the full-snapshot atomic replace
    the CSV flow always owned, now shared with the BDI route).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from data_sources.b3.api import instruments_bdi
from data_sources.b3.api import sync_engine as se


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _mk(root: Path, table: str, columns: list[str], rows: list[tuple]):
    """A synthetic b3/<table>.db through the real catalog machinery."""
    from data_sources.b3.api.catalog import connect, ensure_schema
    conn = connect(table, read_only=False)
    try:
        ensure_schema(conn, table, columns)
        ph = ", ".join("?" * len(columns))
        conn.executemany(
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({ph})",
            [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


def _seed_cotahist(root: Path, latest: str = "2026-12-15",
                   rows: list[tuple] | None = None) -> None:
    """A synthetic cotahist.db with the latest-session compose source."""
    from data_sources.b3.cotahist.catalog import db_path as cot_path
    p = cot_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.execute(
        "CREATE TABLE cotahist (refdate TEXT, symbol TEXT, bdi_code INT,"
        " corp_name TEXT, spec_code TEXT, isin TEXT, _ingested_at TEXT)")
    data = rows or [
        ("2026-12-15", "PETR4", 2, "PETROLEO BRASILEIRO S.A.", "PN N2",
         "BRPETRACNPR6"),
        ("2026-12-15", "PETR4", 2, "PETROLEO BRASILEIRO S.A.", "PN N2",
         "BRPETRACNPR6"),                     # the per-market duplicate
        ("2026-12-15", "MXRF11", 2, "MAXI RENTA", "CI", "BRMAXICTFII1"),
        ("2026-12-14", "OLD3", 2, "OLD COMPANY", "ON", "BROLD"),
    ]
    conn.executemany(
        "INSERT INTO cotahist VALUES (?, ?, ?, ?, ?, ?, 'x')", data)
    conn.commit()
    conn.close()


# ── the BDI paging client ────────────────────────────────────────────────────

class _Resp:
    def __init__(self, status: int, payload: dict | None = None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


def _bdi_payload(columns: list[str], values: list, page_count: int = 1):
    return {"status": 5,
            "table": {"columns": [{"name": c} for c in columns],
                      "values": values, "pageCount": page_count}}


COLS = ["RptDt", "TckrSymb", "AsstDesc", "ISIN", "SctyCtgyNm", "CrpnNm"]


def test_bdi_client_walks_the_pages_and_parses_both_shapes(monkeypatch):
    """[1.0.0.7] The paging client: page 0's pageCount drives the walk;
    BOTH row shapes land as positional string rows (the portal's own
    positional lists AND a dict keyed by column name — the parser is
    defensive because the row shape is not part of any published
    contract)."""
    calls: list[str] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append(url)
        if "/0/" in url:
            return _Resp(200, _bdi_payload(
                COLS,
                [["2026-12-15", "PETR4", "PETROBRAS PN", "BRPETRACNPR6",
                  "PN", "PETROLEO BRASILEIRO S.A."],
                 {"RptDt": "2026-12-15", "TckrSymb": "VALE3",
                  "AsstDesc": "VALE ON", "ISIN": "BRVALEACNPA5",
                  "SctyCtgyNm": "ON", "CrpnNm": "VALE S.A."}],
                page_count=2))
        return _Resp(200, _bdi_payload(
            COLS, [["2026-12-15", "MXRF11", "MAXI RENTA",
                    "BRMAXICTFII1", "CI", "MAXI RENTA"]], page_count=2))

    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_post)
    got = instruments_bdi.fetch_bdi_instruments("2026-12-15")
    assert got is not None
    columns, rows = got
    assert columns == COLS
    assert len(rows) == 3
    assert rows[0] == ["2026-12-15", "PETR4", "PETROBRAS PN",
                       "BRPETRACNPR6", "PN",
                       "PETROLEO BRASILEIRO S.A."]
    assert rows[1][1] == "VALE3"          # the dict-shaped row, positional
    assert len(calls) == 2                # page 0 + page 1
    assert "/InstrumentsEquities/2026-12-15/2026-12-15/1/" in calls[1]


def test_bdi_client_degrades_to_none_on_every_failure(monkeypatch):
    """[1.0.0.7] The honest degrade: a 5xx (today's own DRP reality), a
    timeout, an empty payload, a malformed body — every failure answers
    None (the sync's no_data path rides; never a crash)."""
    def fake_500(url, json=None, headers=None, timeout=None):
        return _Resp(502)
    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_500)
    assert instruments_bdi.fetch_bdi_instruments("2026-12-15") is None

    def fake_empty(url, json=None, headers=None, timeout=None):
        return _Resp(200, _bdi_payload(COLS, []))
    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_empty)
    assert instruments_bdi.fetch_bdi_instruments("2026-12-15") is None

    def fake_raise(url, json=None, headers=None, timeout=None):
        raise TimeoutError("drp is down")
    monkeypatch.setattr(instruments_bdi.httpx, "post", fake_raise)
    assert instruments_bdi.fetch_bdi_instruments("2026-12-15") is None


# ── the cotahist compose ──────────────────────────────────────────────────────

def test_compose_builds_the_fresh_install_table_from_cotahist(tmp_path):
    """[1.0.0.7] THE FALLBACK — the user's fresh-install report (the
    diagnostics' 'tabelas ausentes: instruments'): with the legacy file
    gone and the BDI down, the compose seeds the table from the synced
    cotahist's LATEST session — one row per symbol (the per-market
    duplicate collapses), the category rides the spec's own first
    token, and every row carries the `_fallback` marker that NAMES the
    degraded mode in the data."""
    from data_sources.b3.api.catalog import connect
    _seed_cotahist(tmp_path)
    conn = connect("instruments", read_only=False)
    try:
        assert not instruments_bdi.instruments_has_rows(conn)
        n = instruments_bdi.compose_from_cotahist(conn)
        assert n == 2                      # PETR4 + MXRF11 (OLD3 is older)
        assert instruments_bdi.instruments_has_rows(conn)
        rows = {r["TckrSymb"]: r for r in conn.execute(
            "SELECT * FROM instruments").fetchall()}
        petr = rows["PETR4"]
        assert petr["CrpnNm"] == "PETROLEO BRASILEIRO S.A."
        assert petr["SctyCtgyNm"] == "PN"        # "PN N2" → the first token
        assert petr["ISIN"] == "BRPETRACNPR6"
        assert petr["RptDt"] == "2026-12-15"
        assert petr["_fallback"] == "cotahist-compose"
        assert rows["MXRF11"]["SctyCtgyNm"] == "CI"
    finally:
        conn.close()


def test_compose_answers_zero_without_a_cotahist(tmp_path):
    """No cotahist → no rows → 0 (the caller's no_data answer rides)."""
    from data_sources.b3.api.catalog import connect
    conn = connect("instruments", read_only=False)
    try:
        assert instruments_bdi.compose_from_cotahist(conn) == 0
    finally:
        conn.close()


# ── the sync rescue routing ───────────────────────────────────────────────────

def test_the_legacy_no_data_answers_the_compose_for_a_fresh_install(
        tmp_path, monkeypatch):
    """[1.0.0.7] THE RESCUE'S HEADLINE — a fresh install (no instruments
    rows), the legacy token gone (the retirement), the BDI down: the
    cotahist compose seeds the table, records an HONEST sync_state (the
    'fontes jamais sincronizadas' row ends the day synced), and the
    result names the source."""
    _seed_cotahist(tmp_path)

    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    # the BDI is DOWN (today's own DRP reality — the compose answers)
    # [1.0.0.9] the rescue calls fetch_bdi_catalog directly (the
    # max_back-honoring walk) — patch THAT name
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_catalog",
                        lambda *a, **k: None)

    res = se.sync(table="instruments", date_str="2026-12-15")
    assert res["status"] == "ok"
    assert res["source"] == "cotahist-compose"
    assert res["rows"] == 2

    from data_sources.b3.api.catalog import db_path
    conn = sqlite3.connect(str(db_path("instruments")))
    conn.row_factory = sqlite3.Row
    try:
        state = conn.execute(
            "SELECT * FROM sync_state WHERE table_name='instruments'"
        ).fetchall()
        assert state and state[-1]["row_count"] == 2
    finally:
        conn.close()


def test_an_existing_catalog_is_kept_when_both_sources_fail(
        tmp_path, monkeypatch):
    """[1.0.0.7] The conservative half: a machine that already HAS an
    instruments catalog (the user's own — data through 14/11) keeps it
    when the legacy file is gone and the BDI is down: the sync answers
    the honest no_data, the OLD rows survive untouched."""
    _mk(tmp_path, "instruments",
        ["RptDt", "TckrSymb", "CrpnNm"],
        [("2026-11-14", "PETR4", "PETROLEO BRASILEIRO S.A.")])

    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    # [1.0.0.9] the rescue calls fetch_bdi_catalog directly (the
    # max_back-honoring walk) — patch THAT name
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_catalog",
                        lambda *a, **k: None)

    res = se.sync(table="instruments", date_str="2026-12-16")
    assert res["status"] == "no_data"

    from data_sources.b3.api.catalog import db_path
    conn = sqlite3.connect(str(db_path("instruments")))
    try:
        rows = conn.execute(
            "SELECT TckrSymb FROM instruments").fetchall()
        assert [r[0] for r in rows] == ["PETR4"]
    finally:
        conn.close()


def test_a_successful_bdi_walk_replaces_the_table_wholesale(
        tmp_path, monkeypatch):
    """[1.0.0.7] The successor route: a BDI walk with rows lands through
    the SAME _upsert_table the CSV flow owns (the full-snapshot
    atomic replace — the old rows DIE, the new catalog stands, the
    sync_state records the row count)."""
    _mk(tmp_path, "instruments",
        ["RptDt", "TckrSymb", "CrpnNm"],
        [("2026-11-14", "PETR4", "PETROLEO BRASILEIRO S.A.")])

    monkeypatch.setattr(se, "_get_download_token", lambda *a, **k: None)
    monkeypatch.setattr(instruments_bdi, "fetch_bdi_catalog",
                        lambda *a, **k: (COLS,
                                   [["2026-12-15", "PETR4", "PETROBRAS PN",
                                     "BRPETRACNPR6", "PN",
                                     "PETROLEO BRASILEIRO S.A."],
                                    ["2026-12-15", "VALE3", "VALE ON",
                                     "BRVALEACNPA5", "ON", "VALE S.A."]]))

    res = se.sync(table="instruments", date_str="2026-12-16")
    assert res["status"] == "ok"
    assert res["rows"] == 2

    from data_sources.b3.api.catalog import db_path
    conn = sqlite3.connect(str(db_path("instruments")))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT TckrSymb, ISIN, SctyCtgyNm FROM instruments"
        ).fetchall()
        assert len(rows) == 2
        assert rows[0]["ISIN"] == "BRPETRACNPR6"   # the new column family
        assert rows[1]["SctyCtgyNm"] == "ON"
    finally:
        conn.close()


def test_the_upsert_table_keeps_the_atomic_replace_semantics(tmp_path):
    """[1.0.0.7] The shared insert path's own guards: a full-snapshot
    table (instruments) keeps the previous snapshot on a non-Final
    payload and replaces it WHOLESALE on a Final one; the append tables
    (trades) keep the per-date refresh (the sync()'s own Parcial walk
    stays upstream of this path, as it always was)."""
    from data_sources.b3.api.catalog import connect
    _mk(tmp_path, "instruments",
        ["RptDt", "TckrSymb", "CrpnNm"],
        [("2026-11-14", "PETR4", "PETROLEO BRASILEIRO S.A.")])
    conn = connect("instruments", read_only=False)
    try:
        # a Parcial/empty payload keeps the previous snapshot
        res = se._upsert_table(conn, "instruments",
                               ["RptDt", "TckrSymb", "CrpnNm"],
                               [], "2026-12-15", file_status="Parcial")
        assert res["status"] == "skipped_partial"
        assert conn.execute(
            "SELECT COUNT(*) FROM instruments").fetchone()[0] == 1
        # a Final payload replaces the WHOLE table (full-snapshot)
        res = se._upsert_table(conn, "instruments",
                               ["RptDt", "TckrSymb", "CrpnNm", "ISIN"],
                               [["2026-12-15", "PETR4",
                                 "PETROLEO BRASILEIRO S.A.",
                                 "BRPETRACNPR6"],
                                ["2026-12-15", "VALE3", "VALE S.A.",
                                 "BRVALEACNPA5"]],
                               "2026-12-15")
        assert res["status"] == "ok"
        rows = conn.execute(
            "SELECT TckrSymb, ISIN FROM instruments").fetchall()
        assert len(rows) == 2                # the old row is GONE
    finally:
        conn.close()

    # the append tables keep the per-date refresh
    _mk(tmp_path, "trades", ["RptDt", "TckrSymb"],
        [("2026-12-14", "PETR4")])
    conn = connect("trades", read_only=False)
    try:
        res = se._upsert_table(conn, "trades", ["RptDt", "TckrSymb"],
                               [["2026-12-15", "VALE3"],
                                ["2026-12-15", "PETR4"]], "2026-12-15")
        assert res["status"] == "ok"
        rows = conn.execute(
            "SELECT TckrSymb FROM trades ORDER BY TckrSymb").fetchall()
        assert [r[0] for r in rows] == ["PETR4", "PETR4", "VALE3"]
    finally:
        conn.close()

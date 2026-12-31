"""tests/data_sources/cvm/test_cad_sync_60.py — [1.0.0.60] THE CAD
SNAPSHOT CONTRACT (openai's P2 on the 59 reviews): a malformed CSV
with a DIFFERENT header and at least one data row parsed to
all-blank records (DictReader fills every missing column with ""),
the full-replace DELETE wiped the good table, and the fresh marker
certified an unusable snapshot. The sync validates the required
headers and a meaningful CD_CVM population BEFORE the existing
table is touched; the bridge's availability gate demands a USABLE
record (a real CD_CVM), not just any row.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from data_sources.cvm.cad.catalog import ALL_COLS
from data_sources.cvm.cad import sync_engine as cad


@pytest.fixture()
def cad_root(tmp_path, monkeypatch):
    """An isolated cad.db + the engine's own door pointed at it."""
    db = tmp_path / "cad.db"
    monkeypatch.setattr(cad, "connect_cad",
                        lambda read_only=True: _connect(db, read_only))
    monkeypatch.setattr(cad, "cad_db_path", lambda: db)
    return db


def _connect(db: Path, read_only: bool = True) -> sqlite3.Connection:
    fresh = not db.exists()
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    if fresh:
        cad._ensure_schema(conn)
    return conn


def _seed_good_table(db: Path) -> None:
    """A real cia_aberta row the malformed refresh must preserve."""
    conn = _connect(db)
    try:
        conn.execute(
            f"INSERT INTO cia_aberta ({', '.join(ALL_COLS)}) "
            f"VALUES ({', '.join('?' * len(ALL_COLS))})",
            tuple("12345678000199" if c in ("CNPJ_CIA",)
                  else "1953" if c == "CD_CVM"
                  else "PETROBRAS" if c == "DENOM_SOCIAL"
                  else "" for c in ALL_COLS))
        conn.execute(
            "INSERT INTO sync_state (synced_at, rows, size_kb) "
            "VALUES ('2020-01-01T00:00:00', 1, 1.0)")
        conn.commit()
    finally:
        conn.close()


def _fake_csv(monkeypatch, text: str) -> None:
    class _Resp:
        def __init__(self):
            self.content = text.encode("iso-8859-1")
            self.text = text

        def raise_for_status(self):
            return None
    monkeypatch.setattr(cad.requests, "get", lambda *a, **k: _Resp())


def test_a_header_drifted_csv_never_erases_the_good_table(
        cad_root, monkeypatch):
    """[1.0.0.60] openai's P2 — the malformed header: DictReader fills
    every missing ALL_COLS column with "" (a row exists, every field
    blank). The sync answers an error BEFORE the DELETE; the good
    row and its marker survive."""
    _seed_good_table(cad_root)
    _fake_csv(monkeypatch, "col_a;col_b;col_c\r\n1;2;3\r\n")
    res = cad.sync(force=True)
    assert res["status"] == "error", res
    assert "colunas obrigat" in res["error"], res
    conn = _connect(cad_root)
    try:
        row = conn.execute(
            "SELECT CD_CVM FROM cia_aberta").fetchone()
        assert row is not None and row[0] == "1953", (
            "the existing table is PRESERVED — the malformed refresh "
            "never touches it")
    finally:
        conn.close()


def test_a_cd_cvm_less_csv_never_certifies_itself(
        cad_root, monkeypatch):
    """[1.0.0.60] the meaningful-record gate: the right HEADER with
    every CD_CVM blank is the same unusable snapshot under a better
    disguise — the population gate refuses it too."""
    _seed_good_table(cad_root)
    header = ";".join(ALL_COLS)
    row = ";".join("" for _ in ALL_COLS)
    _fake_csv(monkeypatch, header + "\r\n" + row + "\r\n")
    res = cad.sync(force=True)
    assert res["status"] == "error", res
    assert "CD_CVM" in res["error"], res


def test_the_bridge_gate_demands_a_usable_record(cad_root, monkeypatch):
    """[1.0.0.60] the bridge's _cad_source_available: a missing
    table, an EMPTY table and a single BLANK record all answer
    unavailable (the 51 check asked LIMIT 1 — one all-empty row
    certified an unusable snapshot); a real CD_CVM row answers
    available."""
    from data_sources.cvm import _db as cvm_db
    from data_sources.cvm.bridge import sync_engine as bridge
    # the gate's own door reads _db.connect_cad at call time —
    # point IT at the tmp file too
    monkeypatch.setattr(
        cvm_db, "connect_cad",
        lambda read_only=True: _connect(cad_root, read_only))
    # empty — no rows at all
    assert bridge._cad_source_available() is False
    conn = _connect(cad_root)
    try:
        # one BLANK record (the header-drift shape)
        conn.execute(
            f"INSERT INTO cia_aberta ({', '.join(ALL_COLS)}) "
            f"VALUES ({', '.join('?' * len(ALL_COLS))})",
            tuple("" for _ in ALL_COLS))
        conn.commit()
    finally:
        conn.close()
    assert bridge._cad_source_available() is False, (
        "a single all-blank record is NOT an available CAD — the .60 "
        "gate demands a usable CD_CVM")
    _seed_good_table(cad_root)
    assert bridge._cad_source_available() is True

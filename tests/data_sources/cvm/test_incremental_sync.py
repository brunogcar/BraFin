"""tests/data_sources/cvm/test_incremental_sync.py — [1.0.0.46] the
rapina-style content door's own pins.

The user's report: a plain "Sincronizar" on itr re-downloaded and
re-parsed TWO WHOLE YEARS (2.2M rows, 29 minutes) for files CVM had
not touched. The engines own the content door now — the ZIP downloads
(cheap), its sha256 compares against the last SUCCESSFUL parse, and
an unchanged file skips the parse+store whole; force=True keeps the
unconditional re-parse. These pins drive the real ITR engine over a
temp data root with the download mocked, no network anywhere.
"""
from __future__ import annotations

import sqlite3
import zipfile
import io
from pathlib import Path

import pytest


def _zip_bytes(rows: list[tuple[str, str, str, str]]) -> bytes:
    """A minimal ITR-shaped ZIP: one BPA_con CSV with the columns the
    engine walks (cnpj/denom/cd_cvm/grupo/dt_ini/dt_fim/codigo/
    descricao/valor/ordem/versao/moeda/escala/st_conta_fixa)."""
    buf = io.StringIO()
    buf.write(";".join([
        "CNPJ_CIA", "DENOM_CIA", "CD_CVM", "GRUPO_DFP",
        "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA",
        "VL_CONTA", "ORDEM_EXERC", "VERSAO", "MOEDA", "ESCALA_MOEDA",
        "ST_CONTA_FIXA"]) + "\n")
    for cnpj, nome, dt_fim, valor in rows:
        buf.write(";".join([
            cnpj, nome, "12345", "DF CONSOLIDADO - BALANÇO PATRIMONIAL "
            "ATIVO", "", dt_fim, "1", "Ativo Total", valor,
            "ÚLTIMO", "1", "REAL", "MIL", "S"]) + "\n")
    raw_csv = buf.getvalue().encode("latin-1")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("itr_cia_aberta_BPA_con_2026.csv", raw_csv)
    return out.getvalue()


@pytest.fixture()
def itr_root(tmp_path, monkeypatch):
    """An isolated data root; the download door is mocked per-test."""
    root = tmp_path / "root"
    (root / "cvm").mkdir(parents=True)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(root))
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    return root


def _mock_download(monkeypatch, payload: dict[int, bytes], calls: list):
    import data_sources.cvm.itr.sync_engine as se

    def _fake(url: str, timeout: int = 120) -> bytes:
        calls.append(url)
        year = int(url.rsplit("_", 1)[1].split(".")[0])
        if year not in payload:
            raise RuntimeError(f"no mock for {year}: {url}")
        return payload[year]

    monkeypatch.setattr(se, "_download_zip", _fake)


def test_unchanged_zip_skips_the_parse(itr_root, monkeypatch):
    """The door: the SECOND plain sync downloads again (the cheap
    part) and answers skip — the parse never runs (the row count in
    sync_state stays the FIRST parse's)."""
    import data_sources.cvm.itr.sync_engine as se

    rows = [("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0")]
    payload = {2026: _zip_bytes(rows)}
    calls: list[str] = []
    _mock_download(monkeypatch, payload, calls)

    r1 = se.sync(years=[2026], force=False, verbose=False)
    assert r1["status"] == "ok", r1
    assert r1["total_rows"] > 0, r1

    # second plain sync: downloaded again, skipped whole
    r2 = se.sync(years=[2026], force=False, verbose=False)
    assert r2["status"] == "ok", r2
    assert r2["years_skipped"], r2
    assert r2["years_skipped"][0].get("reason") == "unchanged", r2
    assert r2["total_rows"] == 0, r2
    # the download DID run both times (the content check needs the
    # bytes — that is the rapina shape, the download is not the cost)
    assert len(calls) == 2, calls

    # the DB kept exactly the first parse's rows
    from data_sources.cvm._db import itr_db_path
    conn = sqlite3.connect(itr_db_path())
    n = conn.execute("SELECT COUNT(*) FROM contas").fetchone()[0]
    conn.close()
    assert n == r1["total_rows"], (n, r1)


def test_changed_zip_reparses(itr_root, monkeypatch):
    """CVM appended a filing: the hash moves, the year re-parses and
    the new row lands."""
    import data_sources.cvm.itr.sync_engine as se

    v1 = _zip_bytes(
        [("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0")])
    v2 = _zip_bytes([
        ("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0"),
        ("33.000.167/0001-01", "PETRO", "2026-06-30", "900.0"),
    ])
    _mock_download(monkeypatch, {2026: v1}, [])
    r1 = se.sync(years=[2026], force=False, verbose=False)
    assert r1["status"] == "ok" and r1["total_rows"] > 0

    _mock_download(monkeypatch, {2026: v2}, [])
    r2 = se.sync(years=[2026], force=False, verbose=False)
    assert r2["status"] == "ok", r2
    assert not r2["years_skipped"], r2
    assert r2["total_rows"] > r1["total_rows"], (r1, r2)


def test_force_reparses_an_unchanged_zip(itr_root, monkeypatch):
    """force=True keeps the unconditional re-parse — the 'Forçar'
    door the user asked to keep."""
    import data_sources.cvm.itr.sync_engine as se

    payload = {2026: _zip_bytes(
        [("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0")])}
    _mock_download(monkeypatch, payload, [])
    r1 = se.sync(years=[2026], force=True, verbose=False)
    assert r1["total_rows"] > 0
    r2 = se.sync(years=[2026], force=True, verbose=False)
    assert r2["total_rows"] == r1["total_rows"], (r1, r2)
    assert not r2["years_skipped"], r2


def test_the_hash_stamps_the_zip_not_the_rows(itr_root, monkeypatch):
    """The stamp is the ZIP's own sha256 (two parses of the same
    bytes answer the same hash even after a DELETE-by-hand in the
    table — the door skips on content identity, never on row
    counts)."""
    from data_sources.cvm._incremental import (
        zip_sha256, zip_unchanged, stamp_zip_hash,
    )
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        "CREATE TABLE sync_state (form TEXT, year INTEGER, synced_at "
        "TEXT, row_count INTEGER DEFAULT 0, file_size INTEGER "
        "DEFAULT 0, PRIMARY KEY (form, year));")
    conn.execute(
        "INSERT INTO sync_state (form, year, synced_at) VALUES "
        "('ITR', 2026, 'now')")
    stamp_zip_hash(conn, "ITR", 2026, b"abc")
    conn.commit()
    assert zip_unchanged(conn, "ITR", 2026, b"abc") is True
    assert zip_unchanged(conn, "ITR", 2026, b"abd") is False
    assert zip_sha256(b"abc") == zip_sha256(b"abc")
    assert zip_sha256(b"abc") != zip_sha256(b"abd")
    # a fresh column rides an existing schema (the 42/45 shape)
    cols = [r[1] for r in conn.execute(
        "PRAGMA table_info(sync_state)")]
    assert "zip_hash" in cols, cols

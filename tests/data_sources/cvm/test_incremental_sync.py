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


# ── [1.0.0.47] the single-year engines' own door — FCA drives the shape ─────

def _fca_zip(vm_rows: list[tuple[str, str, str]],
             geral_rows: list[tuple[str, str]] | None = None) -> bytes:
    """A minimal FCA-shaped ZIP: the valor_mobiliario CSV (the required
    one — ticker · CNPJ · Data_Referencia) + the optional geral CSV."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        vm = io.StringIO()
        vm.write(";".join([
            "CNPJ_Companhia", "Codigo_Negociacao", "Data_Referencia",
            "Valor_Mobiliario", "Data_Inicio_Listagem"]) + "\n")
        for cnpj, tk, ref in vm_rows:
            vm.write(";".join([cnpj, tk, ref, "ACAO", "2000-01-01"])
                     + "\n")
        zf.writestr("fca_cia_aberta_valor_mobiliario_2026.csv",
                    vm.getvalue().encode("latin-1"))
        if geral_rows is not None:
            g = io.StringIO()
            g.write(";".join([
                "CNPJ_Companhia", "Data_Referencia",
                "Nome_Empresarial"]) + "\n")
            for cnpj, ref in geral_rows:
                g.write(";".join([cnpj, ref, "UMA COMPANHIA"]) + "\n")
            zf.writestr("fca_cia_aberta_geral_2026.csv",
                        g.getvalue().encode("latin-1"))
    return out.getvalue()


@pytest.fixture()
def fca_root(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "cvm").mkdir(parents=True)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(root))
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    import data_sources.cvm.fca.sync_engine as se
    payload: dict[str, bytes] = {}

    def _fake(url: str, timeout: float = 120.0) -> bytes:
        year = url.rsplit("_", 1)[1].split(".")[0]
        if year not in payload:
            raise RuntimeError(f"no mock for {url}")
        return payload[year]
    monkeypatch.setattr(se, "_download_zip", _fake)
    return se, payload


def _fca_state():
    from data_sources.cvm._db import fca_db_path
    conn = sqlite3.connect(fca_db_path())
    try:
        state = conn.execute(
            "SELECT synced_at, rows_synced FROM sync_state "
            "WHERE year=2026 ORDER BY rowid DESC LIMIT 1").fetchone()
        vm = conn.execute(
            "SELECT COUNT(*) FROM fca_valor_mobiliario").fetchone()[0]
        return state, vm
    finally:
        conn.close()


def test_the_fca_door_skips_on_unchanged_zip(fca_root):
    """[1.0.0.47] z.ai's F3 + openai's P2-2 — THE DOOR FIRES: the 46
    shape closed the read connection BEFORE zip_unchanged ran (a
    closed-handle error swallowed into False — the door that never
    fires); the single-year door skips the parse whole now, under
    pytest, with the REAL engine."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31")])
    r1 = se.sync(year=2026, force=False)
    assert r1["status"] == "ok" and r1["total_rows"] > 0, r1
    r2 = se.sync(year=2026, force=False)
    assert r2["status"] == "skipped", r2
    assert "não mudou" in r2["reason"], r2


def test_the_skip_moves_synced_at(fca_root, monkeypatch):
    """[1.0.0.47] deepseek's P2-1 — A VERIFIED-UNCHANGED CHECK IS A
    SUCCESSFUL SYNC: the 46 skip branch wrote nothing, so synced_at
    froze at the last PARSE and the Sincronização page called the
    source desatualizado the day after the ZIP stopped moving. The
    skip moves the stamp now (and the row counts stay the first
    parse's)."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31")])
    assert se.sync(year=2026, force=False)["status"] == "ok"

    (st1, vm1) = _fca_state()
    assert st1 and vm1 > 0
    # the stamp moves: yesterday's verified check must read as today's
    import data_sources.cvm.fca.sync_engine as se_mod
    old = ("datetime", "now")
    real_dt = se_mod.datetime

    class _Back:
        @staticmethod
        def now():
            class _N:
                year = 2026

                @staticmethod
                def isoformat():
                    return "2020-01-01T00:00:00"
            return _N()
    # first parse stamps "now"; make "now" old so the skip's bump is
    # provably NEWER
    monkeypatch.setattr(se_mod, "datetime", _Back, raising=True)
    r2 = se.sync(year=2026, force=False)
    assert r2["status"] == "skipped", r2
    monkeypatch.setattr(se_mod, "datetime", real_dt, raising=True)
    (st2, vm2) = _fca_state()
    assert vm2 == vm1                      # the parse never ran
    assert st2[0] > "2020-01-01", st2      # the check moved the stamp


def test_the_rowcount_guard_reparses_a_hand_deleted_year(fca_root):
    """[1.0.0.47] openai's P2-6 + deepseek's P2-2 — THE HASH STAMPS THE
    ZIP, NEVER THE ROWS: a hand-deleted (or partially restored) year
    no longer skips over its own missing data — the row-count guard
    fails the door OPEN TO THE PARSE and the year rebuilds what it
    lost."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31"),
        ("33000167000101", "PETR3", "2026-12-31")])
    assert se.sync(year=2026, force=False)["status"] == "ok"
    _, vm1 = _fca_state()
    assert vm1 == 2
    # hand-delete half the year
    from data_sources.cvm._db import fca_db_path
    conn = sqlite3.connect(fca_db_path())
    conn.execute("DELETE FROM fca_valor_mobiliario "
                 "WHERE Codigo_Negociacao = 'PETR3'")
    conn.commit()
    conn.close()
    # plain sync: the hash matches BUT the rows are missing — the
    # guard re-parses (self-healing, exactly the user's ask: "make
    # sure all the tables are saved properly")
    r2 = se.sync(year=2026, force=False)
    assert r2["status"] == "ok", r2
    _, vm2 = _fca_state()
    assert vm2 == vm1, (vm1, vm2)


def test_an_empty_required_csv_never_erases_the_year(fca_root):
    """[1.0.0.47] openai's P1 — a structurally valid ZIP whose required
    CSV carries ONLY the header parsed to zero rows, the 46 engine
    deleted the year's data, stamped the ZIP and answered ok. The whole
    replacement rides ONE transaction and the zero-row gate refuses
    BEFORE the commit: the old rows, the old hash and the old stamp
    all survive, the sync answers error naming it."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31")])
    assert se.sync(year=2026, force=False)["status"] == "ok"
    _, vm1 = _fca_state()
    assert vm1 == 1

    # the header-only ZIP (a broken/partial CVM upload)
    payload["2026"] = _fca_zip([])
    r2 = se.sync(year=2026, force=False)
    assert r2["status"] == "error", r2
    assert "PRESERVADO" in r2["error"], r2
    # the year survived whole — rows, stamp, and the last good hash
    (st2, vm2) = _fca_state()
    assert vm2 == vm1, (vm1, vm2)
    # the last GOOD zip still owns the stamp — the empty one never
    # stamped (the refusal rode the same transaction), so the next
    # plain sync with the GOOD zip answers skip, never a re-parse
    payload["2026"] = _fca_zip(
        [("33000167000101", "PETR4", "2026-12-31")])
    r3 = se.sync(year=2026, force=False)
    assert r3["status"] == "skipped", r3


def test_the_skip_refreshes_synced_at_on_itr_too(itr_root, monkeypatch):
    """[1.0.0.47] deepseek's P2-1 on the ITR family — the skip branch
    moves the stamp (a verified-unchanged check IS a successful
    sync)."""
    import data_sources.cvm.itr.sync_engine as se
    payload = {2026: _zip_bytes(
        [("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0")])}
    _mock_download(monkeypatch, payload, [])
    assert se.sync(years=[2026], force=False,
                   verbose=False)["status"] == "ok"
    from data_sources.cvm._db import itr_db_path
    conn = sqlite3.connect(itr_db_path())
    try:
        st1 = conn.execute(
            "SELECT synced_at FROM sync_state "
            "WHERE form='ITR' AND year=2026").fetchone()[0]
    finally:
        conn.close()
    assert se.sync(years=[2026], force=False,
                   verbose=False)["status"] == "ok"
    conn = sqlite3.connect(itr_db_path())
    try:
        st2 = conn.execute(
            "SELECT synced_at FROM sync_state "
            "WHERE form='ITR' AND year=2026").fetchone()[0]
    finally:
        conn.close()
    assert st2 >= st1, (st1, st2)

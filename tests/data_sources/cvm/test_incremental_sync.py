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
    source desatualizado the day after the ZIP stopped moving.

    [1.0.0.48] z.ai's F5 — THE PIN IS NOT VACUOUS ANYMORE: the 47
    shape BACKDATED the clock to 2020 ("now" < the first parse's
    real stamp), so refresh_synced_at's own ``synced_at < ?`` guard
    no-opped and the assert ``> 2020-01-01`` was satisfied by the
    ORIGINAL parse stamp — the pin passed with the refresh removed
    (break-proven by the review). The clock now moves FORWARD: the
    first parse stamps T0, the skip runs at T1 > T0, and the stamp
    must EQUAL T1 — a no-op refresh leaves T0 and fails."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31")])

    import data_sources.cvm.fca.sync_engine as se_mod
    real_dt = se_mod.datetime

    class _T0:
        @staticmethod
        def now():
            class _N:
                year = 2026

                @staticmethod
                def isoformat():
                    return "2026-06-01T10:00:00"
            return _N()

    monkeypatch.setattr(se_mod, "datetime", _T0, raising=True)
    assert se.sync(year=2026, force=False)["status"] == "ok"
    monkeypatch.setattr(se_mod, "datetime", real_dt, raising=True)
    (st1, vm1) = _fca_state()
    assert st1 and vm1 > 0
    assert str(st1[0]).startswith("2026-06-01T10:00:00"), st1

    # the skip runs at T1 — strictly AFTER the parse's T0
    class _T1:
        @staticmethod
        def now():
            class _N:
                year = 2026

                @staticmethod
                def isoformat():
                    return "2026-06-02T10:00:00"
            return _N()

    monkeypatch.setattr(se_mod, "datetime", _T1, raising=True)
    r2 = se.sync(year=2026, force=False)
    monkeypatch.setattr(se_mod, "datetime", real_dt, raising=True)
    assert r2["status"] == "skipped", r2
    (st2, vm2) = _fca_state()
    assert vm2 == vm1                      # the parse never ran
    assert str(st2[0]).startswith("2026-06-02T10:00:00"), (
        st2, "o veredito de inalterado precisa carregar o selo do "
             "MOMENTO da verificação — o refresh no-op do 46 deixa o "
             "selo do PARSE (2026-06-01) e o pin morre")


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
    sync).

    [1.0.0.48] z.ai's F5 — NOT VACUOUS ANYMORE: the 47 assert was
    ``st2 >= st1``, and equality is exactly what the 46 no-refresh
    shape leaves behind — the pin passed with the fix removed
    (break-proven by the review). The clock moves FORWARD now (parse
    at T0, skip at T1) and the stamp must EQUAL T1."""
    import data_sources.cvm.itr.sync_engine as se
    payload = {2026: _zip_bytes(
        [("33.000.167/0001-01", "PETRO", "2026-09-30", "1000.0")])}
    _mock_download(monkeypatch, payload, [])
    real_dt = se.datetime

    class _T0:
        @staticmethod
        def now():
            class _N:
                year = 2026
                isoformat = staticmethod(
                    lambda: "2026-06-01T10:00:00")
            return _N()

    monkeypatch.setattr(se, "datetime", _T0, raising=True)
    assert se.sync(years=[2026], force=False,
                   verbose=False)["status"] == "ok"
    monkeypatch.setattr(se, "datetime", real_dt, raising=True)
    from data_sources.cvm._db import itr_db_path
    conn = sqlite3.connect(itr_db_path())
    try:
        st1 = conn.execute(
            "SELECT synced_at FROM sync_state "
            "WHERE form='ITR' AND year=2026").fetchone()[0]
    finally:
        conn.close()
    assert str(st1).startswith("2026-06-01T10:00:00"), st1

    class _T1:
        @staticmethod
        def now():
            class _N:
                year = 2026
                isoformat = staticmethod(
                    lambda: "2026-06-02T10:00:00")
            return _N()

    monkeypatch.setattr(se, "datetime", _T1, raising=True)
    assert se.sync(years=[2026], force=False,
                   verbose=False)["status"] == "ok"
    monkeypatch.setattr(se, "datetime", real_dt, raising=True)
    conn = sqlite3.connect(itr_db_path())
    try:
        st2 = conn.execute(
            "SELECT synced_at FROM sync_state "
            "WHERE form='ITR' AND year=2026").fetchone()[0]
    finally:
        conn.close()
    assert str(st2).startswith("2026-06-02T10:00:00"), (
        st1, st2, "o skip do ITR precisa carregar o selo do MOMENTO "
                  "da verificação — o no-op do 46 deixa T0 e o pin morre")


# ══ [1.0.0.48] THE PER-TABLE GUARD + THE STAMP/GUARD ONE-DEFINITION SET ══
# (openai's P2-2 + z.ai's F9 on the 47 reviews, executed)

def _fca_conn():
    from data_sources.cvm._db import fca_db_path
    return sqlite3.connect(fca_db_path())


def test_the_guard_fails_on_compensating_cross_table_damage(fca_root):
    """[1.0.0.48] openai's P2-2 — the 47 row-count guard summed every
    table into ONE number, so a year with fca_geral missing a row and
    fca_valor_mobiliario carrying an EXTRA one passed the guard and
    the door skipped over real damage. The per-table JSON stamp fails
    the guard now: one damaged table never hides behind another."""
    se, payload = fca_root
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31"),
        ("33000167000101", "PETR3", "2026-12-31")])
    assert se.sync(year=2026, force=False)["status"] == "ok"
    conn = _fca_conn()
    try:
        # the damage: one row GONE from fca_geral, one EXTRA row in
        # fca_valor_mobiliario — the TOTAL the 47 guard read survives
        conn.execute(
            "INSERT INTO fca_geral (Categoria_Registro_CVM,"
            " CNPJ_Companhia, Codigo_CVM, Data_Referencia,"
            " Data_Situacao_Emissor, ID_Documento, Nome_Empresarial)"
            " VALUES ('A','33000167000101','10234','2026-12-31',"
            "'ATIVO','1','PETROLEO')")
        conn.execute("DELETE FROM fca_valor_mobiliario "
                    "WHERE Codigo_Negociacao = 'PETR3'")
        conn.commit()
        vm = conn.execute(
            "SELECT COUNT(*) FROM fca_valor_mobiliario").fetchone()[0]
        g = conn.execute(
            "SELECT COUNT(*) FROM fca_geral").fetchone()[0]
        assert vm == 1 and g == 1, (vm, g)   # the total really moved
        # the per-table stamp must see the swap: re-parse, never skip
        r2 = se.sync(year=2026, force=False)
        assert r2["status"] == "ok", (
            r2, "o guard somado do 47 passa por cima do dano cruzado — "
                "uma tabela a menos, outra a mais, o total empata e o "
                "door pula sobre o ano danificado")
        conn.execute("DELETE FROM fca_geral")
        conn.execute("DELETE FROM fca_valor_mobiliario")
        conn.execute("DELETE FROM fca_pais_estrangeiro")
        conn.commit()
    finally:
        conn.close()


def test_a_prior_year_reference_row_never_disarms_the_door(fca_root):
    """[1.0.0.48] z.ai's F9 — the 47 stamp counted EVERY row the parse
    wrote while the guard counted only the year's filtered rows, so a
    ZIP row carrying a PRIOR-year reference made count < stamped
    forever and the engine re-parsed on every sync. The stamp now
    reads the guard's own predicate: the door skips honestly."""
    se, payload = fca_root
    # one row carries a 2025 reference inside the 2026 ZIP (a
    # comparative form — the real CVM shape)
    payload["2026"] = _fca_zip([
        ("33000167000101", "PETR4", "2026-12-31"),
        ("33000167000101", "PETR3", "2025-12-31")])
    assert se.sync(year=2026, force=False)["status"] == "ok"
    # the second pass over the SAME bytes must SKIP — the stamp and
    # the guard read one definition (the 47 shape re-parsed forever)
    r2 = se.sync(year=2026, force=False)
    assert r2["status"] == "skipped", (
        r2, "o selo contou as linhas do parse sem o filtro do guard — "
            "a linha com referência do ano anterior desarma o door "
            "para sempre (re-parse em cada sync)")


def test_refresh_synced_at_heals_a_null_stamp(deepseek_p3_1):
    """[1.0.0.48] deepseek's P3-1 — ``WHERE synced_at < ?`` was never
    true for a NULL stamp (NULL < ? is NULL), so a pre-column or
    hand-inserted row read "never synced" forever and the boot
    auto-sync kept re-downloading. The refresh heals NULL now."""
    conn, form, year = deepseek_p3_1
    from data_sources.cvm._incremental import refresh_synced_at
    assert refresh_synced_at(conn, form, year, "2026-12-01T10:00:00")
    row = conn.execute(
        "SELECT synced_at FROM sync_state WHERE form=? AND year=?"
        " AND zip_hash IS NOT NULL AND zip_hash != ''",
        (form, year)).fetchone()
    assert row and row[0] == "2026-12-01T10:00:00", row


def test_stamp_zip_hash_answers_false_on_zero_rows(tmp_path, monkeypatch,
                                                   capsys):
    """[1.0.0.48] deepseek's P3-2 — the 47 stamp answered True even
    when the UPDATE matched zero rows (the 46 stamp-before-INSERT
    regression class), so the hash was silently never written and
    every pass re-parsed with NO log line. A zero-row stamp answers
    False and says why."""
    import os
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    p = tmp_path / "x.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE sync_state (synced_at TEXT,"
                 " form TEXT, year INTEGER, rows_synced INTEGER)")
    conn.commit()
    from data_sources.cvm._incremental import stamp_zip_hash
    # no row exists — the stamp must refuse, loudly
    assert not stamp_zip_hash(conn, "DFP", 2026, b"zip")
    out = capsys.readouterr()
    assert "não tocou" in (out.out + out.err), (
        "o stamp de zero linhas precisa ser VISÍVEL no log — o 47 "
        "respondia True em silêncio e o hash nunca era gravado")
    conn.close()


@pytest.fixture()
def deepseek_p3_1(tmp_path, monkeypatch):
    """A sync_state with one verdict row carrying a NULL synced_at
    (the pre-column / hand-inserted shape)."""
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    p = tmp_path / "n.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE sync_state (synced_at TEXT,"
                 " form TEXT, year INTEGER, rows_synced INTEGER,"
                 " zip_hash TEXT)")
    conn.execute("INSERT INTO sync_state VALUES (NULL,'DFP',2026,0,"
                 "'abc')")
    conn.commit()
    yield conn, "DFP", 2026
    conn.close()


def test_the_guard_never_raises_on_an_unstamped_table():
    """[1.0.0.50] openai's P2 on the 48 review — the schema-evolution
    hazard: a table the CURRENT walk counts but the stamp never
    carried (a stamp that predates the table) answered KeyError — a
    guard mismatch became an EXCEPTION instead of failing open to
    the honest re-parse. An unstamped table reads −1 now: the counts
    can never match, the guard answers False, and the engine
    re-parses — the exact fail-open the guard exists to protect."""
    from data_sources.cvm._incremental import rows_json_matches
    # the stamp carries two tables, the walk counts a THIRD one
    stamped = {"fca_geral": 10, "fca_valor_mobiliario": 5}
    counts_now = {"fca_geral": 10, "fca_valor_mobiliario": 5,
                  "fca_nova_tabela": 0}
    assert rows_json_matches(counts_now, stamped) is False, (
        "an unstamped table must force the re-parse, never a KeyError")
    # symmetric sanity: the matching shape still passes
    assert rows_json_matches(stamped, stamped) is True
    # and a missing-from-counts table (a dropped table) fails too
    assert rows_json_matches({"fca_geral": 10}, stamped) is False

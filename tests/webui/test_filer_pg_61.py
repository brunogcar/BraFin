"""tests/webui/test_filer_pg_61.py — [1.0.0.61] THE INDIVIDUAL-FILER
ROUND's own pins.

The user's SAPR4/SAPR3/SAPR11 report (SANEPAR — CIA SANEAMENTO DO
PARANA) seeded three defect families this round executes:

  ① THE INDIVIDUAL-ONLY WALL — SANEPAR files only demonstrações
     INDIVIDUAIS with the CVM (no subsidiaries → no consolidated
     statements). Every engine (73 sites) and every financials fetcher
     hard-read ``consolidado = 1``, so financeiro/demonstrações/
     valuation/histórico/rentabilidade all answered blank, "No data
     found" or "no data from calculations engines". The engines now
     read the filer's OWN shape (data_sources/cvm/_db.
     consolidado_pref) and the payload DISCLOSES which version it is
     showing (``_basis`` / the WebUI's basis_note).

  ② THE POR CARGO PG WALL — ``_query_by_role`` ordered by
     ``volume_bought + volume_sold``: ARITHMETIC over output ALIASES.
     SQLite allows it, PostgreSQL refuses ("column volume_bought does
     not exist"), the swallowed exception read as "Sem movimentações
     de insiders" while Movimentações/Mensal worked on the same
     CNPJ. The ORDER BY now spells the aggregate expressions.

  ③ THE INSTRUMENTS BARE-COLUMN GROUP BY — the .59/.60 rounds' own
     class (cotahist): SQLite tolerates a bare column over a GROUP
     BY, PostgreSQL refuses ("column instruments.crpnnm must appear
     in the GROUP BY clause" — the user's own shared-db log). Both
     instruments reads are portable now; the row read dedups by the
     composite listing key in Python with the NEWEST snapshot
     winning.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

import pytest


# ── ① the individual-only filer ─────────────────────────────────────────────


def _contas_db(tmp_path: Path, name: str) -> sqlite3.Connection:
    """A minimal contas table (the pref helpers read exactly two
    columns — the engines' own fixtures own the full schema)."""
    con = sqlite3.connect(str(tmp_path / name))
    con.execute("CREATE TABLE contas (id_empresa INTEGER,"
                " consolidado INTEGER, valor REAL)")
    return con


class TestConsolidadoPref:
    """The filer's-own-shape helpers (data_sources/cvm/_db)."""

    _n = 0

    def _db(self, tmp_path, rows):
        TestConsolidadoPref._n += 1
        con = _contas_db(tmp_path, f"pref-{TestConsolidadoPref._n}.db")
        con.executemany("INSERT INTO contas (id_empresa, consolidado,"
                        " valor) VALUES (?,?,?)", rows)
        con.commit()
        return con

    def test_a_consolidated_filer_reads_one(self, tmp_path):
        from data_sources.cvm._db import consolidado_pref, statement_basis
        con = self._db(tmp_path, [(1, 1, 100.0), (1, 1, 200.0)])
        assert consolidado_pref(con, [1]) == 1
        assert statement_basis(con, [1]) == "consolidado"

    def test_an_individual_filer_reads_zero(self, tmp_path):
        from data_sources.cvm._db import consolidado_pref, statement_basis
        con = self._db(tmp_path, [(2, 0, 50.0), (2, 0, 60.0)])
        assert consolidado_pref(con, [2]) == 0
        assert statement_basis(con, [2]) == "individuais"

    def test_a_mixed_filer_keeps_the_consolidated_read(self, tmp_path):
        """The fallback only OPENS the individual-only wall — a filer
        that publishes consolidated anywhere (recent years) keeps the
        consolidated read, exactly the rows it answered before."""
        from data_sources.cvm._db import consolidado_pref
        con = self._db(tmp_path, [(3, 0, 1.0), (3, 1, 2.0)])
        assert consolidado_pref(con, [3]) == 1

    def test_wanted_one_falls_to_the_filers_shape(self, tmp_path):
        """consolidado_wanted: an explicit 0 stays 0; a requested 1
        falls to the filer's own shape."""
        from data_sources.cvm._db import consolidado_wanted
        con = self._db(tmp_path, [(2, 0, 50.0)])
        assert consolidado_wanted(con, [2], 1) == 0
        assert consolidado_wanted(con, [2], 0) == 0
        con2 = self._db(tmp_path, [(1, 1, 100.0)])
        assert consolidado_wanted(con2, [1], 1) == 1
        assert consolidado_wanted(con2, [1], 0) == 0

    def test_an_empty_id_set_reads_conservatively(self, tmp_path):
        from data_sources.cvm._db import consolidado_pref
        con = self._db(tmp_path, [])
        assert consolidado_pref(con, []) == 1


def _filer_env(tmp_path, monkeypatch, *, consolidado: int, rows=None):
    """The test_empresa_fundamentos financial-filer environment, built
    directly here (its own module owns the full copy — this round
    needs only the DFP twin) with the filer's shape parameterized."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_empresa_fundamentos import _filer_env as _env
    return _env(tmp_path, monkeypatch, rows=rows,
                consolidado=consolidado)


class TestTheIndividualFilerEngines:
    """[1.0.0.61] ① — an individual-only filer's engines answer its
    OWN statements instead of the empty wall (the user's SAPR4
    report: every financeiro tab read '—', demonstrações 'No data
    found', valuation 'no data from calculations engines')."""

    def test_the_dre_engines_read_the_individual_statements(
            self, tmp_path, monkeypatch):
        _filer_env(tmp_path, monkeypatch, consolidado=0)
        from test_empresa_fundamentos import _today
        from skills.cvm.calculations.engines.dre.revenue import revenue_at
        from skills.cvm.calculations.engines.dre.ebt import ebt_at
        from skills.cvm.calculations.engines.dfc.da import da_at
        assert revenue_at("B3SA3", _today()) == pytest.approx(
            12_468_000_000.0)
        assert ebt_at("B3SA3", _today()) == pytest.approx(7_050_000_000.0)
        assert da_at("B3SA3", _today()) == pytest.approx(1_540_000_000.0)

    def test_the_consolidated_filer_is_unchanged(self, tmp_path, monkeypatch):
        """A filer that publishes consolidated keeps answering the
        consolidated rows (the fallback never closes an open door)."""
        _filer_env(tmp_path, monkeypatch, consolidado=1)
        from test_empresa_fundamentos import _today
        from skills.cvm.calculations.engines.dre.revenue import revenue_at
        assert revenue_at("B3SA3", _today()) == pytest.approx(
            12_468_000_000.0)

    # the complete-mode fetch reads the STANDARD key codes — a couple
    # of them is enough for the fetch to find rows and label its basis
    _STD_ROWS = [
        ("3.01", "Receita de Venda de Bens e Serviços", 1_000_000.0),
        ("1.01.01", "Caixa e Equivalentes de Caixa", 500_000.0),
        ("2.03", "Capital Social Realizado", 800_000.0),
        ("7.01", "Receita Bruta", 900_000.0),
        ("6.01.01.02", "Caixa Líquido das Operações", 400_000.0),
    ]

    def test_the_statements_fetch_carries_the_basis_label(
            self, tmp_path, monkeypatch):
        """_fetch_all_statements_annual(…, 1, …) over an individual-only
        filer: status ok + the payload's own disclosure label (the
        WebUI renders it as the basis_note banner)."""
        _filer_env(tmp_path, monkeypatch, consolidado=0,
                  rows=self._STD_ROWS)
        from skills.cvm.financials.fetchers import (
            _fetch_all_statements_annual,
        )
        r = _fetch_all_statements_annual("B3SA3", 1, 10)
        assert r["BPA"]["status"] == "ok"
        assert r["_basis"] == "individuais"

    def test_a_consolidated_filer_labels_consolidado(
            self, tmp_path, monkeypatch):
        _filer_env(tmp_path, monkeypatch, consolidado=1,
                   rows=self._STD_ROWS)
        from skills.cvm.financials.fetchers import (
            _fetch_all_statements_annual,
        )
        r = _fetch_all_statements_annual("B3SA3", 1, 10)
        assert r["BPA"]["status"] == "ok"
        assert r["_basis"] == "consolidado"


# ── ② the Por Cargo PG wall ─────────────────────────────────────────────────


class TestThePorCargoOrder:
    """[1.0.0.61] ② — the by_role ORDER BY must not ride ARITHMETIC
    over output ALIASES (SQLite allows, PostgreSQL refuses — the
    swallowed exception read as 'Sem movimentações de insiders' on
    every external-mode Por Cargo page)."""

    def _vlmo(self, tmp_path, monkeypatch):
        db = tmp_path / "vlmo.db"
        con = sqlite3.connect(str(db))
        from data_sources.cvm.vlmo.catalog import SCHEMA_SQL
        con.executescript(SCHEMA_SQL)
        rows = [
            # (cargo, tipo, qtd, volume) — Diretor nets the most volume
            ("Diretor", "Compra à vista", 1000, 100_000.0),
            ("Diretor", "Venda à vista", 500, 50_000.0),
            ("Oficial", "Compra à vista", 100, 10_000.0),
            ("Conselheiro", "Venda à vista", 10, 1_000.0),
        ]
        con.executemany(
            "INSERT INTO vlmo_movements (CNPJ_Companhia,"
            " Data_Movimentacao, Tipo_Cargo, Empresa,"
            " Tipo_Movimentacao, Tipo_Ativo, Quantidade,"
            " Preco_Unitario, Volume, Descricao_Movimentacao,"
            " Data_Referencia, Nome_Companhia)"
            " VALUES ('33000167000101', '2026-06-15', ?, 'X', ?,"
            " 'Ação', ?, 1.0, ?, '', '2026-06-16', 'PETROBRAS')", rows)
        con.commit()
        con.close()
        monkeypatch.setattr("data_sources.cvm._db.vlmo_db_path",
                            lambda: db)
        return db

    def test_the_order_spells_the_aggregates_not_the_aliases(
            self, tmp_path, monkeypatch):
        db = self._vlmo(tmp_path, monkeypatch)
        from data_sources.cvm.vlmo import query_engine as qe
        r = qe.query(company="33000167000101", by_role=True)
        assert r["status"] == "ok"
        roles = r["by_role"]
        # the net-volume order (Diretor first — 150k vs 10k vs 1k)
        assert roles[0]["Tipo_Cargo"] == "Diretor"
        # the shape pin: the SQL itself never orders by alias
        # arithmetic again (the source-level regression guard)
        import inspect
        src = inspect.getsource(qe._query_by_role)
        assert "ORDER BY volume_bought" not in src
        assert "ORDER BY SUM(" in src

    def test_the_service_surfaces_an_engine_error_not_the_sync_advice(
            self, tmp_path, monkeypatch):
        """The honest empty: an engine ERROR never reads as
        'sincronize a fonte' (the .60 wall wore the sync-advice
        costume for a full round)."""
        self._vlmo(tmp_path, monkeypatch)
        from webui.services.empresa.insiders import _vlmo_empty_msg
        msg = _vlmo_empty_msg({"status": "error",
                               "error": "ProgrammingError: boom"})
        assert "Leitura da fonte vlmo falhou" in msg
        honest = _vlmo_empty_msg({"status": "not_found"})
        assert "Sem movimentações" in honest


# ── ③ the instruments portable reads ────────────────────────────────────────


_COLS = ["RptDt", "TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
         "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
         "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt"]


def _instruments_env(tmp_path, monkeypatch, rows):
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "instruments.db"))
    c.execute("CREATE TABLE instruments (" + ",".join(_COLS) + ")")
    c.executemany(
        "INSERT INTO instruments VALUES (" + ",".join("?" * len(_COLS))
        + ")", rows)
    c.commit()
    c.close()
    os.environ["WEBUI_DATA_ROOT"] = str(tmp_path)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))


def _fut(rpt, expiry):
    return (rpt, "PETROQ26", "STOCK FUTURE", "", "", "PETR4",
            "BRPETROQ26FUT", "FINANCIAL", "FUTURE", "", expiry, "", "",
            "2026-01-02", expiry)


class TestTheInstrumentsPortableReads:
    """[1.0.0.61] ③ — the row read's composite dedup is PG-portable
    (no bare-column GROUP BY) and the NEWEST snapshot wins."""

    def test_the_newest_snapshot_owns_the_listing(self, tmp_path,
                                                  monkeypatch):
        _instruments_env(tmp_path, monkeypatch, [
            _fut("2026-12-01", "2026-08-21"),
            _fut("2026-12-20", "2026-09-18"),   # the newest RptDt
        ])
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section("stock-future")
        assert out["status"] == "ok"
        rows = out.get("rows") or []
        assert len(rows) == 1, "the two snapshots collapse to ONE listing"
        assert rows[0]["expiry"] == "18/09/2026", \
            "the NEWEST snapshot's expiry owns the row"

    def test_the_sql_never_groups_a_bare_column_again(self):
        """The source-level guard: both instruments reads own the
        portable shape (the user's shared-db error class)."""
        import inspect
        from webui.services.mercado import tickers as t
        src = inspect.getsource(t)
        assert '" GROUP BY " + grp' not in src, \
            "the bare-column GROUP BY is back (PG refuses it)"
        assert ('" GROUP BY TckrSymb, SgmtNm, MktNm, CrpnNm"'
                in src), "the name map lost its portable key"


# ── the ITAG ask ─────────────────────────────────────────────────────────────


def test_itag_joins_the_active_indices():
    """[1.0.0.61] the user's ask — the tag-along index joins the ACTIVE
    sync set (it appears on 📊 Índices after the next b3_index sync)."""
    from data_sources.b3.index.catalog import (
        ACTIVE_INDICES, INDEX_CATALOG,
    )
    assert "ITAG" in INDEX_CATALOG
    assert "ITAG" in ACTIVE_INDICES
    assert INDEX_CATALOG["ITAG"][0] == "Indice Tag Along"

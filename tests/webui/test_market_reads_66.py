"""tests/webui/test_market_reads_66.py — [1.0.0.66] the round's own
pins (the user's eight asks + the .65 commit review's executed
findings).

THE USER'S EIGHT ASKS:
 1. the Ações Evolução reorder — the "Evolução — % por Faixa" chart
    rides BEFORE the "Distribuição por data" table;
 2. the proventos Calendário's Dividendos/JPC columns + the
    principais pagadores widening (top-3 → top-6);
 3. the Curvas' chart legends read dd/mm/aa (was aaaa-mm-dd);
 4. the Resumo's % trio wears the ticker-pill scheme (green/red/
    yellow — the payload's own pct_pill flag);
 5. the insiders Por Tipo drops SALDO INICIAL (a position, not a
    movement);
 6. the company Extra's 📈 Stock Future subtab lights over the
    DERIVATIVES chapter (the equities half answers no future at all);
 7. the Histórico's Valuation rename + the 1A/3A/5A global period
    selector + the "— 5A" suffix leaving every chart name;
 8. the Alocação's header alignment + "Papéis por índice" (the JS
    chips render every ticker — pinned via js_bundle's source scan).

THE REVIEW FINDINGS EXECUTED (the .65 commit, self-reviewed):
 · the Alocação's shared gate — ≥2 indexes answering with NO overlap
   answers the honest 'nenhum' dict (was the false "sem leitura");
 · the lit-year-with-tail closure — a trailing dark tail keeps the
   year OUT of the "volta a fechar" promise;
 · the index-membership memo — a warm Alocação render pays ZERO
   rank_history calls;
 · the after-hours memo-first restructure — a warm render reads ZERO
   source queries and the badge/table always agree;
 · the composite's empty state memoizes + the floor anchors on the
   data's own last date (no host-clock dependency).

Run:  python -m pytest tests/webui/test_market_reads_66.py -q
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_market_reads_62.py's
    _isolated_root): cfg.database_root → tmp_path, the env knobs
    cleared — the .59 hermeticity fence stands. The class-level memos
    clear too (walk memos · counts memo · the index-membership memo
    this round adds)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    TickersService._SRC_COUNTS_MEMO.clear()
    import webui.services.carteira.portfolio_views as pv
    pv._IDX_MEMBERSHIP_MEMO.clear()
    yield
    TickersService._walk_memos.clear()
    TickersService._SRC_COUNTS_MEMO.clear()
    pv._IDX_MEMBERSHIP_MEMO.clear()


# ══════════════════════════════════════════════════════════════════════
# 1. the Ações Evolução reorder (the user's ask)
# ══════════════════════════════════════════════════════════════════════

def test_the_pct_por_faixa_chart_precedes_the_per_date_table(
        tmp_path, monkeypatch):
    """Two snapshots seed the evolução pane: the section order reads
    [Evolução da Distribuição — % do Total] → [Evolução — % por
    Faixa] → [Distribuição por data] — the % por Faixa chart moved
    BEFORE the table (the .65 order had it last)."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    ddm = tmp_path / "ddm"
    ddm.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(ddm / "acoes.db"))
    from data_sources.ddm.acoes.catalog import SCHEMA_SQL as _DDL
    c.executescript(_DDL.replace("DROP TABLE IF EXISTS stocks_history;\n",
                                 ""))
    for d in ("2026-01-05", "2026-01-06"):
        for tk, price in (("PETR4", 30.0), ("VALE3", 60.0)):
            c.execute(
                "INSERT INTO stocks_history (ref_date, ticker, name,"
                " negocios, last_price, variation, synced_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (d, tk, "X", 100, price, 1.0, "x"))
    c.commit()
    c.close()
    from webui.services.mercado.acoes import AcoesService
    rep = AcoesService().evolucao()
    assert rep["status"] == "ok", rep
    titles = [s.get("title") for s in rep["sections"]]
    assert titles.index("Evolução — % por Faixa") \
        < titles.index("Distribuição por data"), titles
    assert titles.index("Evolução da Distribuição — % do Total") \
        < titles.index("Evolução — % por Faixa"), titles


# ══════════════════════════════════════════════════════════════════════
# 2. the Calendário's Dividendos/JPC columns + the top-6 payers
# ══════════════════════════════════════════════════════════════════════

def _seed_calendario(root: Path) -> None:
    """One payment day with THREE Dividendos events (0,90 + 0,55 +
    0,10 = 1,55), ONE JCP event (0,30), one BDR Dividendo (0,40) and
    SEVEN payers by value — the top-6 cut owns the Principais
    Pagadores cell, the 7th (PETR7, 0,01) stays out."""
    ddm = root / "ddm"
    ddm.mkdir(parents=True, exist_ok=True)
    p = ddm / "dividends.db"
    conn = sqlite3.connect(str(p))
    conn.execute("""CREATE TABLE dividends (
        ticker TEXT NOT NULL, tipo TEXT, value REAL,
        record_date TEXT, ex_date TEXT, payment_date TEXT,
        synced_at TEXT,
        PRIMARY KEY (ticker, record_date, tipo))""")
    rows = [
        ("PETR4", "Dividendo", 0.90, "2026-09-01", "2026-09-02",
         "2026-09-20"),
        ("PETR4", "Dividendo", 0.55, "2026-06-04", "2026-06-05",
         "2026-09-20"),
        ("ITUB4", "Dividendo", 0.10, "2026-09-01", "2026-09-02",
         "2026-09-20"),
        ("BBDC4", "JCP", 0.30, "2026-09-01", "2026-09-02",
         "2026-09-20"),
        ("AAPL34", "Dividendo", 0.40, "2026-09-01", "2026-09-02",
         "2026-09-20"),   # the BDR leg
    ]
    # five more payers so the day carries SEVEN distinct payers
    for i, tk in enumerate(("VALE3", "WEGE3", "MGLU3", "SUZB3",
                            "ABEV3")):
        rows.append((tk, "Dividendo", 0.05 + i * 0.01,
                     "2026-09-01", "2026-09-02", "2026-09-20"))
    rows.append(("PETR7", "Dividendo", 0.01, "2026-09-01",
                 "2026-09-02", "2026-09-20"))
    conn.executemany(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        [(*r, "2026-09-20") for r in rows])
    conn.commit()
    conn.close()
    import data_sources.ddm.dividends.catalog as catalog

    def _connect(read_only=True):
        cc = sqlite3.connect(p)
        cc.row_factory = sqlite3.Row
        return cc

    class _Patch:
        """A scoped catalog.connect patch (the hard ``catalog.connect =
        …`` leaked across tests and broke the proventos_merge suite's
        own seeds — conftest's fake_ddm rides monkeypatch for exactly
        this reason). Used as a context manager by the test."""
        def __init__(self):
            self._orig = None

        def __enter__(self):
            self._orig = catalog.connect
            catalog.connect = _connect
            return self

        def __exit__(self, *a):
            catalog.connect = self._orig

    return _Patch()


def test_calendar_answers_the_type_columns_and_six_payers(
        tmp_path, monkeypatch):
    """The Calendário de Pagamentos table ([1.0.0.67] the user's own
    reorder): Valor Total · Valor BDR first, then the QUANTITY columns
    (Dividendos 10 · JPC 1), then the per-type DPA sums (2,31 · 0,30)
    — and the Principais Pagadores cell carries SIX DISTINCT payers
    (the .66's per-event pairs let PETR4's two same-day events
    occupy two of the six slots)."""
    with _seed_calendario(tmp_path):
        from webui.services.mercado.dividendos import DividendosService
        # the TODAS class rides both legs (the B3 natives + the AAPL34
        # BDR) so the BDR columns answer their own values
        rep = DividendosService().calendario(classe="todas")
        assert rep["status"] == "ok", rep
        tbl = next(s for s in rep["sections"]
                   if s.get("title") == "Calendário de Pagamentos")
        # the columns: Data · Eventos · BDRs · Valor Total · Valor
        # BDR · Dividendos · JPC · Dividendos (R$/ação) · JPC
        # (R$/ação) · Principais Pagadores
        assert tbl["columns"] == [
            "Data", "Eventos", "BDRs", "Valor Total (R$/ação)",
            "Valor BDR (R$/ação)", "Dividendos", "JPC",
            "Dividendos (R$/ação)", "JPC (R$/ação)",
            "Principais Pagadores"], (
            tbl["columns"])
        row = tbl["rows"][0]                 # newest first = the day
        # 11 events (10 Dividendos + 1 JCP), 1 of them the BDR
        assert row[1] == "11" and row[2] == "1", row[:3]
        # [1.0.0.67] the QUANTITIES: 10 Dividendos events, 1 JPC
        assert row[5] == "10" and row[6] == "1", row[5:7]
        # the per-type sums: Dividendos 2,31 (PETR4 1,45 + ITUB4 0,10
        # + AAPL34 0,40 + the five payers 0,35 + PETR7 0,01), JPC 0,30
        assert "2,31" in str(row[7]), row[7]
        assert "0,30" in str(row[8]), row[8]
        # the payers cell carries the top-6 by SUMMED value — ONE
        # slot per ticker (PETR4's two events sum to 1,45 and own one
        # seat, not two), the 0,01 PETR7 stays out
        payers = row[9]["payers"]
        assert len(payers) == 6, [p["tk"] for p in payers]
        assert payers[0]["tk"] == "PETR4"
        assert all(p["tk"] != "PETR7" for p in payers)
        # the description tells the top-6 (was top-3)
        assert "top-6" in tbl["description"]

        # [1.0.0.67] THE BDR COLUMNS READ THE WHOLE AGENDA (the
        # user's report: the default b3 class answered dead zeros —
        # "valor BDR (R$/ação) display just 0,000000"): the same day
        # carries the same BDR count/value on the FILTERED class,
        # the classe pick scopes only the native story
        rep_b3 = DividendosService().calendario(classe="b3")
        assert rep_b3["status"] == "ok", rep_b3
        tbl_b3 = next(s for s in rep_b3["sections"]
                      if s.get("title") == "Calendário de Pagamentos")
        row_b3 = tbl_b3["rows"][0]
        assert row_b3[2] == "1", row_b3[2]
        assert "0,40" in str(row_b3[4]), row_b3[4]



# 3. the Curvas' legends read dd/mm/aa
# ══════════════════════════════════════════════════════════════════════

def test_curve_legends_read_the_br_format(tmp_path, monkeypatch):
    """Two synced curves seed the Prefixada tab: every chart legend
    reads dd/mm/aa (15/09/26), the vertices table title rides the
    same format, and a malformed ref_date rides verbatim (never a
    broken legend)."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    anb = tmp_path / "anbima"
    anb.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(anb / "ettj.db"))
    from data_sources.anbima.catalog import SCHEMA_SQL as _DDL
    c.executescript(_DDL)
    for d in ("2026-09-14", "2026-09-15"):
        for days, rate in ((252, 13.5), (1260, 14.0), (2520, 14.3)):
            c.execute(
                "INSERT OR REPLACE INTO ettj_observations"
                " (ref_date, vertex_days, curve, rate, synced_at)"
                " VALUES (?,?,?,?,?)", (d, days, "pref", rate, "x"))
    c.commit()
    c.close()
    from webui.services.mercado.curvas import CurvasService
    rep = CurvasService().prefixada()
    assert rep["status"] == "ok", rep
    chart = rep["sections"][0]
    labels = [d["label"] for d in
                chart["chart_data"]["data"]["datasets"]]
    assert labels == ["15/09/26", "14/09/26"], labels
    # the vertices table title rides the same BR format
    assert rep["sections"][1]["title"] == "Vértices — 15/09/26"
    # the KPI tooltip names the data in dd/mm/aa
    assert any("data 15/09/26" in (k.get("tooltip") or "")
               for k in rep["kpis"]), rep["kpis"]


# ══════════════════════════════════════════════════════════════════════
# 5. the insiders Por Tipo drops SALDO INICIAL
# ══════════════════════════════════════════════════════════════════════

def test_by_tipo_drops_the_saldo_inicial_position(tmp_path, monkeypatch):
    """A VLMO with SALDO INICIAL (the CVM's opening-position
    declaration — 50 rows) beside two real movements: the Por Tipo
    table, its KPIs and its charts read the movements ONLY — the
    saldo row never rides, and the description says why."""
    from core.config import cfg
    from tests.webui.conftest import TEST, _bridge
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    cvm = tmp_path / "cvm"
    cvm.mkdir(parents=True, exist_ok=True)
    _bridge(tmp_path, [("TEST4", TEST)])
    v = sqlite3.connect(str(cvm / "vlmo.db"))
    from data_sources.cvm.vlmo.catalog import SCHEMA_SQL as _DDL
    v.executescript(_DDL)
    # a FROZEN movement date (the host-clock lint gate — by_tipo reads
    # ALL history, no 24-month window, any date inside it serves)
    d = "2026-06-10"
    for _ in range(50):
        v.execute(
            """INSERT INTO vlmo_movements (CNPJ_Companhia,
               Data_Movimentacao, Tipo_Cargo, Tipo_Movimentacao,
               Tipo_Ativo, Quantidade, Preco_Unitario, Volume)
               VALUES (?,?,?,?,?,?,?,?)""",
            (TEST, d, "Diretor", "Saldo Inicial", "AÇÕES",
             1000, 10.0, 10000.0))
    v.execute(
        """INSERT INTO vlmo_movements (CNPJ_Companhia,
           Data_Movimentacao, Tipo_Cargo, Tipo_Movimentacao,
           Tipo_Ativo, Quantidade, Preco_Unitario, Volume)
           VALUES (?,?,?,?,?,?,?,?)""",
        (TEST, d, "Diretor", "Compra à vista", "AÇÕES",
         100, 10.0, 1000.0))
    v.execute(
        """INSERT INTO vlmo_movements (CNPJ_Companhia,
           Data_Movimentacao, Tipo_Cargo, Tipo_Movimentacao,
           Tipo_Ativo, Quantidade, Preco_Unitario, Volume)
           VALUES (?,?,?,?,?,?,?,?)""",
        (TEST, d, "Diretor", "Venda à vista", "AÇÕES",
         50, 20.0, 1000.0))
    v.commit()
    v.close()
    from webui.services.empresa.insiders import InsiderService
    rep = InsiderService().by_tipo("TEST4")
    assert rep["status"] == "ok", rep
    tbl = next(s for s in rep["sections"] if s["type"] == "table")
    tipos = [r[0]["text"] if isinstance(r[0], dict) else r[0]
             for r in tbl["rows"]]
    assert "Saldo Inicial" not in tipos, tipos
    assert set(tipos) == {"Compra à vista", "Venda à vista"}
    assert "SALDO INICIAL" in tbl["description"]
    # the charts read the same roster (the count chart's labels)
    cnt = next(s for s in rep["sections"]
               if s["type"] == "chart"
               and s["title"] == "Movimentações por Tipo")
    chart_tipos = cnt["chart_data"]["data"]["labels"]
    assert all("Saldo" not in t for t in chart_tipos), chart_tipos


# ══════════════════════════════════════════════════════════════════════
# 6. the company Extra's Stock Future lights over the derivatives
#    chapter (the user's report: "it doesnt recognize petr4 has it")
# ══════════════════════════════════════════════════════════════════════

_FUT_DDL = ("CREATE TABLE instruments_derivatives (TckrSymb TEXT,"
            " CrpnNm TEXT, UndrlygTckrSymb1 TEXT, Asst TEXT,"
            " AsstDesc TEXT, ISIN TEXT, SctyCtgyNm TEXT, SgmtNm TEXT,"
            " MktNm TEXT, ExrcPric REAL, XprtnDt TEXT,"
            " TradgStartDt TEXT, TradgEndDt TEXT)")


def test_stock_futures_verdict_reads_the_derivatives_chapter(
        tmp_path, monkeypatch):
    """The BDI split the catalog: the equities ``instruments`` table
    carries NO stock future at all — the capability scan kept reading
    it alone, so every company's 📈 Stock Future subtab hid (the .65
    shape the user reported). The verdict now probes the derivatives
    chapter: PETR4 lights (PETRPF27 rides the root fence), a root
    with no futures stays dark, and the honest empty answers False."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    # the BDI split lives INSIDE one instruments.db: the equities
    # ``instruments`` table carries no future at all, the sibling
    # ``instruments_derivatives`` table owns them
    eq = sqlite3.connect(str(b3 / "instruments.db"))
    eq.execute("CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
               " UndrlygTckrSymb1 TEXT, Asst TEXT, SctyCtgyNm TEXT,"
               " SgmtNm TEXT, MktNm TEXT)")
    eq.executemany(
        "INSERT INTO instruments VALUES (?,?,?,?,?,?,?)", [
            ("PETR4", "PETROBRAS", "", "", "SHARE", "", ""),
            ("ZZZZ3", "NENHUMA", "", "", "SHARE", "", ""),
        ])
    eq.execute(_FUT_DDL)
    eq.executemany(
        "INSERT INTO instruments_derivatives VALUES"
        " (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
            # the PETR4-rooted futures (the user's own rows)
            ("PETRPF27", "", "", "PETR", "", "", "STOCK FUTURE",
             "FUTURE", "FINANCIAL", None, "2027-01-15",
             "2026-11-16", "2027-01-15"),
            ("PETRPG27", "", "", "PETR", "", "", "STOCK FUTURE",
             "FUTURE", "FINANCIAL", None, "2027-02-19",
             "2026-12-11", "2027-02-19"),
            # a foreign root's drift — the fence must drop it
            ("PETRAB1", "", "", "PETRAB", "", "", "STOCK FUTURE",
             "FUTURE", "FINANCIAL", None, "2027-01-15",
             "2026-11-16", "2027-01-15"),
        ])
    eq.commit()
    eq.close()
    import webui.services.empresa.company_tabs as ct
    ct._MEMO.clear()
    caps = ct.extra_sub_caps("PETR4")
    assert caps["stock_futures"] is True, caps
    # the memoized verdict for a root with NO futures answers the
    # honest False
    assert ct.extra_sub_caps("ZZZZ3")["stock_futures"] is False
    # the thin wrappers ride the same batch
    assert ct.has_stock_futures("PETR4") is True


def test_a_missing_derivatives_chapter_keeps_the_equities_verdict(
        tmp_path, monkeypatch):
    """A vintage consolidated instruments table (futures IN the
    equities half, no derivatives chapter) never regresses: the
    equities verdict stands when the probe cannot read the chapter."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    eq = sqlite3.connect(str(b3 / "instruments.db"))
    eq.execute("CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
               " UndrlygTckrSymb1 TEXT, Asst TEXT, SctyCtgyNm TEXT,"
               " SgmtNm TEXT, MktNm TEXT)")
    eq.execute(
        "INSERT INTO instruments VALUES (?,?,?,?,?,?,?)",
        ("PETRPF27", "", "", "PETR", "STOCK FUTURE", "FUTURE", ""))
    eq.commit()
    eq.close()
    import webui.services.empresa.company_tabs as ct
    ct._MEMO.clear()
    assert ct.extra_sub_caps("PETR4")["stock_futures"] is True


# ══════════════════════════════════════════════════════════════════════
# 7. the Histórico period selector + the chart names
# ══════════════════════════════════════════════════════════════════════

class _Spec:
    def __init__(self, ratio_key, history_fn, allow_negative=False,
                 name=""):
        self.ratio_key = ratio_key
        self.history_fn = history_fn
        self.allow_negative = allow_negative
        self.name = name


@pytest.fixture()
def hist_mocked(monkeypatch):
    """A 30-month series for EVERY metric (1.0 flat for 24 months then
    2.0 for the last 6): the 1A/3A/5A windows read 6/30/30 month-end
    points — the selector differentiates. resolve_metric answers the
    same spec for every name (ratio_key 'x'), the advanced trio is
    pinned like the fundamentos suite's own ``mocked`` fixture, and
    the payload cache is disabled (fingerprint None — the mocked
    builds never read nor poison the real engine_cache rows)."""
    import webui.services.empresa.historical as hmod
    from webui.services.empresa.historical import HistoricalService

    def _series(c, f, t):
        out = []
        for i in range(30):
            year, month = 2024 + (i // 12), (i % 12) + 1
            val = 1.0 if i < 24 else 2.0
            out.append({"date": f"{year}-{month:02d}-28", "x": val})
        return out

    def _build(self, tk):
        return {name: {"series": _series(None, None, None),
                       "quartiles": {"min": 1.0, "median": 1.0,
                                     "max": 2.0}}
                for name in hmod._METRICS_BY_NAME}

    def _resolve(name):
        return _Spec("x", _series, allow_negative=False, name=name)

    import skills.cvm.calculations._registry as regmod
    monkeypatch.setattr(regmod, "resolve_metric", _resolve)
    monkeypatch.setattr(HistoricalService, "_build", _build)
    import skills.cvm.calculations.metrics.wacc as wmod
    import skills.cvm.calculations.metrics.dupont as dmod
    import skills.cvm.calculations.metrics.altman_z as amod
    monkeypatch.setattr(wmod, "wacc_at", lambda c, d: 0.1589)
    monkeypatch.setattr(dmod, "dupont_at", lambda c, d: 0.2294)
    monkeypatch.setattr(amod, "altman_z_at", lambda c, d: 2.42)
    monkeypatch.setattr(
        HistoricalService, "_fingerprint",
        staticmethod(lambda tk: None))
    return HistoricalService()


def test_the_period_selector_windows_the_charts(hist_mocked):
    """The three chart subtabs answer a ``periodo`` window: the 1A
    view slices the series to the last 12 month-ends (the labels
    prove it), the payload rides periods + active_period for the pill
    bar, and the band/mediana recompute over the window (min/median
    2.0 — the last six months' high era, not the 5A engine band)."""
    svc = hist_mocked
    p5 = svc.valuation("PETR4", periodo="5A")
    assert p5["status"] == "ok", p5
    assert p5["periods"] == ["1A", "3A", "5A"]
    assert p5["active_period"] == "5A"
    ch5 = p5["sections"][0]
    labels5 = ch5["chart_data"]["data"]["labels"]
    assert len(labels5) == 30
    p1 = svc.valuation("PETR4", periodo="1A")
    ch1 = p1["sections"][0]
    labels1 = ch1["chart_data"]["data"]["labels"]
    assert len(labels1) == 12, labels1
    assert labels1 == labels5[-12:]
    assert p1["active_period"] == "1A"
    # the window's OWN band: the last 12 month-ends read six 1.0s
    # then six 2.0s — min 1.0, mediana 2.0 (the sorted middle of 12),
    # the max 2.0. The 5A default keeps the ENGINE's own band
    # (min 1.0 · median 1.0) — the two windows read DIFFERENT medians,
    # which is the selector's whole point.
    ds = ch1["chart_data"]["data"]["datasets"]
    faixa = next(d for d in ds if d["label"] == "Faixa (mín–máx)")
    mediana = next(d for d in ds if d["label"] == "Mediana")
    assert faixa["data"][0] == 1.0
    assert mediana["data"][0] == 2.0
    ds5 = ch5["chart_data"]["data"]["datasets"]
    faixa5 = next(d for d in ds5 if d["label"] == "Faixa (mín–máx)")
    mediana5 = next(d for d in ds5 if d["label"] == "Mediana")
    assert faixa5["data"][0] == 1.0
    assert mediana5["data"][0] == 1.0


def test_the_chart_names_lost_the_5a_suffix(hist_mocked):
    """The user's ask ("remove from chart names — 5A"): every chart
    title reads the bare metric label, on every window, and the
    legend labels (Faixa/Mediana) lost their 5A too."""
    svc = hist_mocked
    for periodo in ("1A", "3A", "5A"):
        rep = svc.profitability("PETR4", periodo=periodo)
        assert rep["status"] == "ok", rep
        for s in rep["sections"]:
            if s["type"] == "chart":
                assert not s["title"].endswith("— 5A"), s["title"]
        ch = rep["sections"][0]
        assert ch["title"] == "ROE"
        assert "Faixa (mín–máx)" in [d["label"] for d in
                                     ch["chart_data"]["data"]["datasets"]]
    lev = svc.leverage("PETR4", periodo="3A")
    assert lev["status"] == "ok", lev
    assert lev["active_period"] == "3A"
    assert "periodo" not in str(lev["sections"][0]["title"]).lower()


def test_an_unknown_period_reads_the_5a_default(hist_mocked):
    """A hand-typed ?periodo=9A reads the 5A default (never a broken
    window) — the service normalizes before the cache key rides."""
    svc = hist_mocked
    rep = svc.valuation("PETR4", periodo="9A")
    assert rep["active_period"] == "5A"
    assert len(rep["sections"][0]["chart_data"]["data"]["labels"]) == 30


# ══════════════════════════════════════════════════════════════════════
# 8. the Alocação's shared gate (the .65 review finding — the JS
#    'nenhum' branch was dead code)
# ══════════════════════════════════════════════════════════════════════

def _seed_aloc(tmp_path, monkeypatch, ibov, smll):
    """A one-ticker PETR4 book + an index.db whose IBOV/SMLL carry the
    given member sets at the last two snapshots (the catalog's own
    schema — rank_history reads the constituents table)."""
    from core.config import cfg
    from tests.webui.conftest import _seed, _tx
    from webui.services.carteira.portfolio import portfolio_service
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    svc = portfolio_service()
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               date="2026-01-10")["ok"]
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    from data_sources.b3.index.catalog import SCHEMA_SQL as _IDX_DDL
    ix = sqlite3.connect(str(b3 / "index.db"))
    ix.executescript(_IDX_DDL)
    # [1.0.0.68] THE SNAPSHOTS RIDE THE APP'S OWN CLOCK (openai's
    # +400-day CI leg): the fixed 2026-11/2026-12 dates fell outside
    # rank_history's 120-day window under the shifted clock and the
    # application (correctly) read them as stale. The seeds answer
    # br_today()'s own last two month-ends instead — inside the
    # window on every clock the leg rides.
    from data_sources.b3._br_date import br_today as _br_today
    from datetime import date as _d, timedelta as _td
    _t = _d.fromisoformat(_br_today())
    _snaps = ((_t - _td(days=30)).isoformat(),
              (_t - _td(days=1)).isoformat())
    for d in _snaps:
        for code, members in (("IBOV", ibov), ("SMLL", smll)):
            for tk in members:
                ix.execute(
                    "INSERT OR REPLACE INTO index_constituents"
                    " (index_code, ticker, company_name, type,"
                    " theorical_qty, participation, rank, ref_date,"
                    " synced_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (code, tk, "X", "", 1, 1.0, 1, d, "x"))
    ix.commit()
    ix.close()
    import webui.services.carteira.portfolio_views as pv
    pv._IDX_MEMBERSHIP_MEMO.clear()
    return f"account:{aid}"


def test_two_answered_indexes_with_no_overlap_answer_nenhum(
        tmp_path, monkeypatch):
    """The .65 review finding, pinned: IBOV AND SMLL both answer (the
    book's PETR4 rides IBOV only) — the shared read sends the EMPTY
    dict (the honest 'nenhum'), never the None the JS renders as a
    false 'sem leitura'."""
    scope = _seed_aloc(tmp_path, monkeypatch,
                       ibov=("PETR4",), smll=("VALE3",))
    from webui.services.carteira.portfolio_views import \
        allocation_report
    rep = allocation_report(scope)
    assert rep["indices"]["shared"] == {"tickers": [],
                                        "value_br": "R$ 0,00"}, \
        rep["indices"]["shared"]


def test_one_silent_index_keeps_the_sem_leitura_honesty(
        tmp_path, monkeypatch):
    """Fewer than two indexes answering keeps shared None (the honest
    'sem leitura (exige dois índices respondendo)' — a silent index
    cannot prove nothing is shared)."""
    scope = _seed_aloc(tmp_path, monkeypatch,
                       ibov=("PETR4",), smll=())
    from webui.services.carteira.portfolio_views import \
        allocation_report
    rep = allocation_report(scope)
    assert rep["indices"]["shared"] is None


def test_the_index_membership_memo_answers_warm_renders(
        tmp_path, monkeypatch):
    """The efficiency finding, pinned: the same Alocação rendered
    TWICE pays the rank_history layer ONCE (the membership memo keyed
    on index.db's own (mtime, size) — a warm render answers from
    memory)."""
    scope = _seed_aloc(tmp_path, monkeypatch,
                       ibov=("PETR4",), smll=("PETR4",))
    import webui.services.carteira.portfolio_views as pv
    import data_sources.b3.index.query_engine as qe
    from webui.services.carteira.portfolio_views import \
        allocation_report
    # the FIRST render walks the sources and arms the memo — counted,
    # so the walk itself is proven live
    calls = {"n": 0}
    _real = qe.rank_history

    def _counting(code, days=400):
        calls["n"] += 1
        return _real(code, days=days)

    monkeypatch.setattr(qe, "rank_history", _counting)
    rep1 = allocation_report(scope)
    assert rep1["ok"] and calls["n"] > 0, (rep1.get("ok"), calls["n"])
    # the WARM render: the memo answers — ZERO rank_history calls
    calls["n"] = 0
    rep2 = allocation_report(scope)
    assert rep2["ok"], rep2
    assert calls["n"] == 0, (
        "a warm Alocação render must pay ZERO rank_history calls",
        calls["n"])


# ══════════════════════════════════════════════════════════════════════
# 9. the lit-year-with-tail closure (the .65 review finding)
# ══════════════════════════════════════════════════════════════════════

def test_a_tailed_lit_year_never_claims_the_closure(
        svc, monkeypatch):
    """A LIT 2026 whose December run goes dark (VALE3 bought Nov-20,
    sold Dec-20, no close at the year edge): the trailing dark tail
    keeps the lit months' sum off the year row, so the closure clause
    names NO year — the tail note owns the story instead (the .65
    shape read 'volta a fechar' over an R$ 200 gap)."""
    import datetime as dt
    from tests.webui.conftest import _seed, _tx
    import webui.services.carteira.portfolio_yearly as pymod
    from webui.services.carteira.portfolio_yearly import \
        yearly_summary_report
    _, aid = _seed(svc)
    book = [
        # the lit backbone: PETR4 held all year (closes Jan-30 ·
        # Jun-15 · Dec-30) — the year row answers a real Lucro
        {"ticker": "PETR4", "type": "buy", "quantity": 100,
         "price": 10.0, "date": "2026-01-10"},
        # the CARRIED leg (the closure note fires: Mar's realized
        # R$ 100 lands in a later lit month)
        {"ticker": "VALE3", "type": "buy", "quantity": 100,
         "price": 10.0, "date": "2026-02-05"},
        {"ticker": "VALE3", "type": "sell", "quantity": 100,
         "price": 11.0, "date": "2026-03-10"},
        # the TAILED leg: VALE3's second trip realizes Nov-20 →
        # Dec-20, inside the trailing dark window — no lit month
        # answers it (the R$ 200 tail the note names)
        {"ticker": "VALE3", "type": "buy", "quantity": 100,
         "price": 10.0, "date": "2026-11-20"},
        {"ticker": "VALE3", "type": "sell", "quantity": 100,
         "price": 12.0, "date": "2026-12-20"},
    ]
    for tx in book:
        assert _tx(svc, aid, **tx)["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2026, 12, 31))

    def _pmap(tk, a, b):
        if tk == "VALE3":
            return ([], [])          # the dark leg — no series at all
        return (["2026-01-30", "2026-06-15", "2026-12-30"],
                [11.0, 12.0, 13.0])

    monkeypatch.setattr(pymod._perf, "_price_map", _pmap)
    rep = yearly_summary_report(f"account:{aid}")
    ys = {r["label"]: r for r in rep["all"]["rows"]}
    assert ys["2026"]["lucro_raw"] is not None, (
        "the year itself stays LIT — PETR4's closes answer it")
    carry_note = next((n for n in rep["notes"]
                       if "primeiro mês aceso" in n), "")
    assert carry_note, rep["notes"]
    # the tailed year is OUT of the closure list — the .66 fix
    assert "2026" not in carry_note, carry_note
    # the tail note owns the pending legs instead
    assert any("Realizado sem mês aceso" in n for n in rep["notes"]), \
        rep["notes"]


# ══════════════════════════════════════════════════════════════════════
# 10. the after-hours memo-first restructure (the .65 review finding)
# ══════════════════════════════════════════════════════════════════════

def test_a_warm_after_hours_render_reads_zero_source_queries(
        tmp_path, monkeypatch):
    """The .65 shape read the MAX(RptDt) BEFORE the memo lookup on
    EVERY render (a warm pane paid the aggregate scan) and could
    store a stale session under a post-sync stamp. The .66 pane is
    memo-first: the payload owns its ``latest``, the warm render pays
    ZERO execute() calls, and the badge/table agree."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "after_hours.db"))
    c.execute("CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
              " TradAvrgPric REAL, TradQty REAL, NtlFinVol REAL,"
              " FinInstrmQty REAL, TradQty_1 REAL)")
    c.executemany(
        "INSERT INTO after_hours VALUES (?,?,?,?,?,?,?)", [
            ("PETR4", "2026-11-27T00:00:00", 41.0, 100, 4100.0, 100,
             None),
            ("VALE3", "2026-11-27T00:00:00", 60.0, 50, 3000.0, 50,
             None),
        ])
    c.commit()
    c.close()
    from webui.services.mercado.tickers import TickersService
    svc = TickersService()
    out1: dict = {}
    svc._extra_after_hours_rows(out1, {}, {})
    assert out1.get("session_br"), out1
    assert out1["rows"], "the pane answers its rows"
    # the WARM render: zero execute() calls on the after_hours conn
    calls = {"n": 0}
    from webui.services.mercado.tickers import TickersService as _TS
    _real_connect = _TS._src_connect          # plain fn under py3

    class _CountingConn:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, *a, **k):
            calls["n"] += 1
            return self._inner.execute(*a, **k)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    def _counting_connect(which):
        conn = _real_connect(which)
        return _CountingConn(conn) if conn is not None else None

    monkeypatch.setattr(_TS, "_src_connect", staticmethod(_counting_connect))
    out2: dict = {}
    svc._extra_after_hours_rows(out2, {}, {})
    assert calls["n"] == 0, (
        "a warm after-hours render must read ZERO source queries",
        calls["n"])
    # the badge/table agree — both renders answer the same session
    assert out2["session_br"] == out1["session_br"]


# ══════════════════════════════════════════════════════════════════════
# 11. the composite's empty state memoizes (the .65 review finding)
# ══════════════════════════════════════════════════════════════════════

def test_the_empty_composite_memoizes_its_scans(tmp_path, monkeypatch):
    """A cotahist WITHOUT the CVM leg (no bridge/fre) cannot compose:
    the pane answers the honest empty — and the SECOND walk reads the
    memoized empty payload (ZERO cotahist queries), where the .65
    shape re-paid both full scans on every render."""
    from tests.webui.test_market_reads_65 import _seed_preco
    _seed_preco(tmp_path)
    # no FRE leg → no weights → no composite (the .65 nobadge twin's
    # own shape: the bridge stays, the CVM distribution goes)
    (tmp_path / "cvm" / "fre.db").unlink()
    from webui.services.mercado.tickers import TickersService
    svc = TickersService()
    assert svc._preco_walk() is None
    m = TickersService._walk_memos.get("extra_preco")
    assert m is not None and m["payload"].get("empty") is True, m
    # the second walk answers from the memo — no re-scan
    import data_sources.b3.cotahist.catalog as cot

    def _no_reconnect(*a, **k):
        raise AssertionError(
            "the memoized empty composite must never re-open cotahist")

    monkeypatch.setattr(cot, "connect", _no_reconnect)
    assert svc._preco_walk() is None

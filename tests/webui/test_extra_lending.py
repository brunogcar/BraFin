"""tests/webui/test_extra_lending.py — [1.0.0.8] THE LENDING SUBTAB's
own pins (ExtraService.lending — the company page's 🤝 Empréstimos
read over lending.db, the BDI 'Empréstimos de ativos' chapter).

The contract under pin (the after_hours family's superset twin):

  - THE OWN-TICKER FENCE — only the page's own ticker's rows (a
    sibling class PETR3 is PETR3's page's data, never PETR4's);
  - THE SUPERSET PAYLOAD — the FLAT kpis/sections the company page's
    generic renderer rides PLUS the source-sub vocabulary
    (sub · label · rows · session_br · db_missing · src_note ·
    counts) with the raw floats and the *_br formatted strings;
  - THE HONEST THREE KPIs — Σ Saldo R$ and Σ quantidade read the
    LATEST session only (never a cross-session double); nº de
    registros counts the whole read;
  - THE DB_MISSING PATH — no lending.db answers the honest payload
    (db_missing true, empty rows, the empty table section);
  - THE CAPABILITY PROBE — a company with zero extra instruments but
    lent shares still lights the Extra tab (capabilities()'s "any").

Run:  python -m pytest tests/webui/test_extra_lending.py -q"""
from __future__ import annotations

import pytest

LEND_COLS = ["RptDt", "TckrSymb", "Company", "Type", "Market",
             "StockBalance", "AvgPric", "Balance", "ISIN"]


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_instruments_rescue.py's
    _isolated_root, adapted): cfg.database_root → tmp_path, the env
    knobs cleared (WEBUI_DATA_ROOT beats the patched attribute)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _mk_db(source: str, columns: list[str],
           rows: list[tuple] | None = None) -> None:
    """A synthetic b3/<source>.db through the real catalog machinery
    (connect + ensure_schema — the same seeding path the b3-api tests
    ride; all TEXT, exactly what the sync engine inserts). NOTE the
    source KEY and the TABLE name are not always the same string
    (lending → lending_open_positions)."""
    from data_sources.b3.api.catalog import B3_TABLES, connect, ensure_schema
    table = B3_TABLES[source]["table"]
    conn = connect(source, read_only=False)
    try:
        ensure_schema(conn, source, columns)
        if rows:
            ph = ", ".join("?" * len(columns))
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(columns)})"
                f" VALUES ({ph})",
                [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


# the seed — the page's OWN ticker over two sessions, the SIBLING class
# (PETR3 — its own page's data, never PETR4's), and a termo-shaped
# drift (PETR4T) that the own-ticker fence must reject.
LEND_ROWS = [
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+1", "108000", "35.50", "3834000.00",
     "BRPETRACNPR6"),
    ("2026-12-15", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+1", "100000", "34.00", "3400000.00",
     "BRPETRACNPR6"),
    ("2026-12-16", "PETR3", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+1", "55000", "36.00", "1980000.00",
     "BRPETRACNPR3"),
    ("2026-12-16", "PETR4T", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+1", "10", "1.00", "10.00", "X"),
]


def test_the_own_ticker_read_and_the_fence():
    """The read answers ONLY the page's own ticker's rows — the sibling
    PETR3 and the drift PETR4T never ride (the after_hours own rule)."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["status"] == "ok"
    assert out["ticker"] == "PETR4"
    assert out["sub"] == "lending"
    assert out["label"] == "🤝 Empréstimos"
    # THE FENCE — only PETR4's rows ride, newest session first
    assert [r["tk"] for r in out["rows"]] == ["PETR4", "PETR4"]
    assert all(r["tk"] != "PETR3" for r in out["rows"])
    assert all(r["tk"] != "PETR4T" for r in out["rows"])
    # the session read — the LATEST RptDt, PT-BR formatted
    assert out["session_br"] == "16/12/2026"
    # the row vocabulary: the raw floats + the *_br formatted twins
    r0 = out["rows"][0]
    assert r0["d"] == "2026-12-16"
    assert r0["name"] == "PETROLEO BRASILEIRO S.A."
    assert r0["type"] == "DRN"
    assert r0["market"] == "Neg. Eletrônica D+1"
    assert r0["qty"] == 108000.0
    assert r0["avg"] == 35.5
    assert r0["val"] == 3834000.0
    assert r0["qty_br"] == "108.000"
    assert r0["avg_br"] == "35,50"
    assert r0["val_br"] == "3.834.000,00"


def test_the_honest_three_kpis_and_the_flat_half():
    """The KPIs read the LATEST session only (a cross-session sum would
    double the balance); the FLAT half (kpis + sections) is the company
    page's generic-renderer contract the registry binding dispatches."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    kpis = {k["label"]: k["value"] for k in out["kpis"]}
    assert kpis["Saldo (R$)"] == "3.834.000,00"       # 16/12 only
    assert kpis["Quantidade (ações)"] == "108.000"    # 16/12 only
    assert kpis["Registros"] == "2"                   # the whole read
    # [1.0.0.9] THE TAXA HALF — PM rides the cards (Σ Balance ÷
    # Σ StockBalance of the latest session: 3.834.000 ÷ 108.000 =
    # 35,50); taxa/contratos answer their honest "—" (no loan_balances
    # table in this seed — the second source's own degrade).
    assert kpis["Preço médio (R$)"] == "35,50"
    assert kpis["Taxa doador (méd.)"] == "—"
    assert kpis["Contratos"] == "—"
    # the src_note + counts contribution (the sub-pill badge)
    assert "lending.db" in out["src_note"]
    assert "BTBLendingOpenPosition" in out["src_note"]
    # [1.0.0.9 → 1.0.0.12] the counts disclose ALL FOUR chapter sources
    # (lending_trades/lending_renewals: 0 when those sources have not
    # landed rows — honest, not absent).
    assert out["counts"] == {"lending": 2, "lending_balance": 0,
                             "lending_trades": 0,
                             "lending_renewals": 0}
    # the FLAT half — the table section the generic renderer draws
    assert out["sections"] and out["sections"][0]["type"] == "table"
    sec = out["sections"][0]
    assert sec["columns"] == ["Ticker", "Empresa", "Pregão", "Tipo",
                              "Mercado", "Qtd (ações)", "Preço médio",
                              "Saldo (R$)"]
    assert len(sec["rows"]) == 2
    assert sec["rows"][0][5] == "108.000"            # Qtd (ações)
    assert sec["rows"][0][7] == "3.834.000,00"       # Saldo (R$)
    assert sec.get("sortable") is True
    assert "lending.db" in sec["note"]


def test_the_db_missing_path_is_the_honest_empty():
    """No lending.db → the honest payload (db_missing true, empty rows,
    the empty table section naming the source — never a crash)."""
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["status"] == "ok"
    assert out["db_missing"] is True
    assert out["rows"] == []
    assert out["session_br"] is None
    assert out["counts"] == {"lending": 0, "lending_balance": 0,
                             "lending_trades": 0,
                             "lending_renewals": 0}
    assert "lending.db" in out["src_note"]
    # the FLAT half answers the honest empty too
    assert out["kpis"] and out["kpis"][0]["value"] == "—"
    assert out["sections"][0]["type"] == "table"
    assert out["sections"][0]["rows"] == []


def test_the_capability_probe_lights_the_tab():
    """[1.0.0.8] the 1F contract — a company with ZERO extra instruments
    but lent shares still lights the Extra tab: capabilities() answers
    lending=True and the "any" verdict follows it. The sibling-only
    seed keeps the tab dark (the fence owns the probe too)."""
    # the empty instruments catalog (db_ok=True, no bucket rows for PETR;
    # UndrlygTckrSymb1 must exist — the root scan's own WHERE reads it)
    _mk_db("instruments",
           ["TckrSymb", "UndrlygTckrSymb1", "SctyCtgyNm", "SgmtNm",
            "MktNm"],
           [("PETR4", "", "SHARES", "CASH", "CASH")])
    # derivatives.db/after_hours.db EXIST but carry no PETR4T/PETR4 row
    # (the fail-open probes must not mask the lending verdict)
    _mk_db("derivatives", ["RptDt", "TckrSymb", "SgmtNm"])
    _mk_db("after_hours", ["TckrSymb", "RptDt"])
    # the SIBLING-only seed — PETR3's rows never light PETR4's tab
    _mk_db("lending", LEND_COLS,
           [r for r in LEND_ROWS if r[1] in ("PETR3",)])
    from webui.services.extra import ExtraService
    svc = ExtraService()
    caps = svc.capabilities("PETR4")
    assert caps["db_ok"] is True
    assert caps["lending"] is False
    assert caps["any"] is False
    # now the OWN ticker lends — the tab lights on lending alone
    _mk_db("lending", LEND_COLS,
           [r for r in LEND_ROWS if r[1] in ("PETR4", "PETR4")])
    svc2 = ExtraService()          # a fresh memo (the TTL one)
    caps2 = svc2.capabilities("PETR4")
    assert caps2["lending"] is True
    assert caps2["any"] is True


# ── [1.0.0.9] THE SECOND SOURCE — BTBLoanBalance (the user's old
# LoanBalance half: the day's contracts + the doador/tomador taxas) ─────────

LB_COLS = ["RptDt", "TckrSymb", "Company", "Market", "QtyCtrctsDay",
           "ValCtrctsDay", "DnrAvrgRate", "DnrMaxRate", "TkrAvrgRate",
           "BRLValue"]

LB_ROWS = [
    # 16/12: Registro 1894 contracts @ 0.0049 + D+1 458 @ 0.0049 —
    # the weighted taxa is 0.49% however they split
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "Registro",
     "1894", "14017820", "0.0049", "0.01", "0.0049", "555806563"),
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.",
     "Neg. Eletrônica D+1", "458", "4625036", "0.0049", "0.01",
     "0.0049", "183382677"),
    ("2026-12-15", "PETR4", "PETROLEO BRASILEIRO S.A.", "Registro",
     "1700", "12600000", "0.0031", "0.01", "0.0031", "500000000"),
    # the sibling's rows — the fence owns the second source too
    ("2026-12-16", "PETR3", "PETROLEO BRASILEIRO S.A.", "Registro",
     "10", "1000", "0.002", "0.01", "0.002", "100000"),
]


def test_the_loan_balance_half_taxas_and_the_chart():
    """[1.0.0.9 → 1.0.0.11] BTBLoanBalance joins the read: the taxa
    doador (méd.) (0.49% — the session's DnrAvrgRate simple mean, the
    user's simplification), the contratos KPI
    (1894 + 458 = 2.352), the contracts/taxas TABLE, and the
    four-series EVOLUTION CHART (Cotação × PM on R$ · Contratos left ·
    Taxa % own axis) once two sessions exist. The sibling PETR3's rows
    never ride (the fence owns both sources)."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    _mk_db("lending_balance", LB_COLS, LB_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    kpis = {k["label"]: k["value"] for k in out["kpis"]}
    # the latest-session aggregates: Σ contratos, taxa ponderada ×100
    assert kpis["Contratos"] == "2.352"
    assert kpis["Taxa doador (méd.)"] == "0,49%"
    assert kpis["Preço médio (R$)"] == "35,50"
    assert out["counts"] == {"lending": 2, "lending_balance": 3,
                             "lending_trades": 0, "lending_renewals": 0}
    # the sections: positions table + THE CHART + the contracts table
    kinds = [s["type"] for s in out["sections"]]
    assert kinds.count("chart") == 1
    assert kinds.count("table") == 2
    chart = next(s for s in out["sections"] if s["type"] == "chart")
    cd = chart["chart_data"]
    assert cd["type"] == "line"
    labels = cd["data"]["labels"]
    assert labels == ["2026-12-15", "2026-12-16"]   # ASC, two sessions
    ds = {d["label"]: d["data"] for d in cd["data"]["datasets"]}
    # [1.0.0.10] QTD (AÇÕES) — the user's ask ("contratos = qtd (ações)
    # and use green for that line"): the left-axis series is the TOTAL
    # lent quantity per pregão (this seed carries no Total rows — the
    # component sum is the fallback: 100k | 108k), GREEN; the old gray
    # Contratos series (the loan_balances contracts) left the chart.
    assert ds["Qtd (ações)"] == [100000.0, 108000.0]
    lend_ds = {d["label"]: d for d in cd["data"]["datasets"]}
    assert lend_ds["Qtd (ações)"]["borderColor"] == "#22c55e"
    assert {d["label"]: d["yAxisID"] for d in cd["data"]["datasets"]} == {
        "Qtd (ações)": "y", "Cotação": "y1", "PM": "y1", "Taxa %": "y2"}
    assert "Contratos" not in ds   # retired from the chart (the KPI +
    # the registered-loans table own the contracts)
    # Taxa: the weighted rate ×100 per day (0.31 | 0.49)
    assert ds["Taxa %"] == [0.31, 0.49]
    # PM: Σ Balance ÷ Σ StockBalance per day (34.00 | 35.50)
    assert ds["PM"] == [34.0, 35.5]
    # the scales: the three axes with their own titles
    sc = cd["options"]["scales"]
    assert sc["y"]["position"] == "left"
    assert sc["y1"]["title"]["text"] == "R$"
    assert sc["y2"]["title"]["text"] == "% a.a."
    # the contracts/taxas table — PETR3's row never rides
    lb = out["sections"][-1]
    assert lb["rows"] and len(lb["rows"]) == 3
    assert all("PETR3" not in str(r) for r in lb["rows"][:1])
    assert "b3-api-lending-balance" in lb["note"]


# ── [1.0.0.10] THE TOTAL-ROW SEMANTICS — the user's own rule ──────────────────

TOT_ROWS = [
    # 16/12: the three components + the BDI's own Total row (its
    # AvgPric ships EMPTY — the price must be computed)
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+0", "1000", "39.00", "39000.00",
     "BRPETRACNPR6"),
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Neg. Eletrônica D+1", "100000", "35.50", "3550000.00",
     "BRPETRACNPR6"),
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Registro", "7000", "36.00", "252000.00", "BRPETRACNPR6"),
    ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
     "Total", "108000", "", "3839000.00", "BRPETRACNPR6"),
]


def test_the_total_row_owns_the_kpis_the_pm_is_the_components_average():
    """[1.0.0.10] THE USER'S OWN RULE ("display just from column total
    and so average from Neg. Eletrônica D+1 and Registro with qtd
    (ações) to find total preço médio"): the session's rows carry the
    components PLUS the BDI's Total row — the OLD code summed EVERY
    row (components + Total = DOUBLE: 216.000 shares, R$ 7.678.000);
    the KPIs now read the TOTAL row's own numbers (108.000 · R$
    3.839.000,00), and the PM is the components' quantity-weighted
    average (D+0 + D+1 + Registro: 3.841.000 ÷ 108.000 = 35,565 — the
    Total row's own AvgPric ships EMPTY, the price is computed).
    """
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    kpis = {k["label"]: k["value"] for k in out["kpis"]}
    # the TOTAL row owns the saldo/quantidade (never the doubled sum)
    assert kpis["Quantidade (ações)"] == "108.000"
    assert kpis["Saldo (R$)"] == "3.839.000,00"
    # the PM — the components' weighted average (39.000 + 3.550.000 +
    # 252.000) ÷ (1.000 + 100.000 + 7.000) = 35,56 (rounded)
    assert kpis["Preço médio (R$)"] == "35,56"


# ── [1.0.0.9] THE TAB PLACEMENT — the main company tab bar ───────────────────

def test_the_lending_tab_renders_in_the_main_bar_after_options(client):
    """[1.0.0.9] the user's placement: "🤝 Empréstimos isnt in the Extra
    tab, place in the maiin company tab after opções" — with lending
    data (the honest-visibility rule: has_lending lights the tab), the
    MAIN bar carries 🤝 Empréstimos AFTER 🎛️ Opções and BEFORE 🧩
    Extra; without data the tab hides (the deep link stays live)."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    _mk_db("instruments",
           ["TckrSymb", "UndrlygTckrSymb1", "SctyCtgyNm", "SgmtNm",
            "MktNm"],
           [("PETR4", "", "SHARES", "CASH", "CASH")])

    r = client.get("/webui/company/PETR4")
    assert r.status_code == 200
    html = r.text
    assert "🤝 Empréstimos" in html
    assert '/webui/company/PETR4/emprestimos' in html
    # the ORDER: Opções… then Empréstimos… then Extra (the placement ask)
    i_opt = html.find("/webui/company/PETR4/opcoes")
    i_lend = html.find("/webui/company/PETR4/emprestimos")
    i_extra = html.find("/webui/company/PETR4/extra")
    assert 0 < i_opt < i_lend < i_extra
    # [1.0.0.10] THE EXTRA SUBTAB RETIRED (the user's ask: "no need
    # to be in extra") — the Extra tab's partial carries NO lending
    # subtab link anymore, and the old deep link 302s to the MAIN tab
    # (a bookmark lands on the live data, never the Extra root).
    rx = client.get("/api/webui/company/PETR4/tab/extra")
    assert rx.status_code == 200
    assert "/webui/company/PETR4/extra/emprestimos" not in rx.text
    r302 = client.get("/webui/company/PETR4/extra/emprestimos",
                      follow_redirects=False)
    assert r302.status_code == 302
    assert r302.headers["location"].endswith(
        "/webui/company/PETR4/emprestimos")


def test_the_tab_fragment_answers_the_lending_shell(client):
    """The tab's own fragment endpoint answers the partial (the boot
    loader's pane + the ticker the pane fetch rides)."""
    r = client.get("/api/webui/company/PETR4/tab/emprestimos")
    assert r.status_code == 200
    assert "tab-emprestimos-pane" in r.text
    assert 'data-ticker="PETR4"' in r.text


# ── [1.0.0.12] THE COMPLETENESS CONTRACT — the Total owns the PM when
# a component is missing (verified live 2026-12-18: the BDI's Total IS
# the sum of the three components for qtd AND saldo on every one of
# the 1.021 tickers; openai's 1.0.0.12 P2 — a partial weighted average
# must never wear the total's face) ──────────────────────────────────


def test_an_incomplete_component_set_reads_the_total_ratio():
    """A session MISSING one of the three markets (D+0 absent — the
    partial-publish shape) with a Total row: the PM is the TOTAL's own
    saldo ÷ qtd — never a plausible-but-partial weighted average
    wearing the total's face; the KPI's tooltip NAMES the rule."""
    _mk_db("lending", LEND_COLS, [
        # 16/12: D+1 and Registro only (D+0 missing) + the Total row
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Neg. Eletrônica D+1", "100000", "34.00", "3400000.00",
         "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Registro", "20000", "44.00", "880000.00", "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Total", "120000", "", "4400000.00", "BRPETRACNPR6"),
    ])
    from webui.services.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    trow = next(r for r in out["rows"]
                if (r["market"] or "").strip().lower() == "total")
    assert _lending_pm_complete(comps) is False
    # the PM reads the TOTAL's own ratio (4.400.000 ÷ 120.000 =
    # 36,67) — NOT the partial weighted average
    # ((34×100000 + 44×20000) ÷ 120000 = 35,67).
    kpis = {k["label"]: k for k in out["kpis"]}
    assert kpis["Preço médio (R$)"]["value"] == "36,67"
    assert "incompletos" in kpis["Preço médio (R$)"]["tooltip"]
    # the table's own PM cell rides the same rule
    sec = out["sections"][0]
    assert sec["rows"][0][6] == "36,67"


def test_the_complete_set_keeps_the_users_weighted_rule():
    """The three markets + the Total: the PM stays the user's own
    component-weighted rule (verified live to equal the Total's ratio
    within 0.1% on every ticker — the two roads agree)."""
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    from webui.services.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    trow = next(r for r in out["rows"]
                if (r["market"] or "").strip().lower() == "total")
    assert _lending_pm_complete(comps) is True
    # the weighted rule owns the cell: (39.000 + 3.550.000 +
    # 252.000) ÷ 108.000 = 35,56
    kpis = {k["label"]: k for k in out["kpis"]}
    assert kpis["Preço médio (R$)"]["value"] == "35,56"
    assert "média ponderada" in kpis["Preço médio (R$)"]["tooltip"]


# ── [1.0.0.12] THE CHAPTER'S TAPE — BTBTrade + Renewals ─────────────

LT_COLS = ["RptDt", "TckrSymb", "Quantity", "Rate", "TradeId",
           "MarketBTB", "EntryTime", "Seller", "Buyer",
           "UpdateAction"]
LT_ROWS = [
    ("2026-12-16", "PETR4", "1000", "0.0003", "120185307",
     "Balcão", "10:15:03", "ITAU CV S/A", "MORGAN STANLEY CTVM S/A",
     "New"),
    ("2026-12-16", "PETR4", "2000", "0.0004", "120185308",
     "Balcão", "10:16:11", "XP CCTVM S/A", "ITAU CV S/A", "New"),
    ("2026-12-15", "PETR4", "500", "0.0002", "119000001",
     "Balcão", "09:31:00", "BTG PACTUAL", "XP CCTVM S/A", "New"),
    # the sibling's rows — the fence owns the tape too
    ("2026-12-16", "PETR3", "10", "0.001", "120185400",
     "Balcão", "10:17:00", "A", "B", "New"),
]

LR_COLS = ["RptDt", "TckrSymb", "BTBContractQuantity",
           "BTBContractFinancialValue", "RemunerationRatePercent",
           "TradeNumber", "MarketType", "RenewalType", "Lender",
           "Borrower"]
LR_ROWS = [
    ("2026-12-16", "PETR4", "1373", "13743.73", "2.93",
     "120185307", "Balcão", "Automática",
     "INTER DISTRIBUIDORA DE TITULOS E VALORES MOBILIARIOS LTDA",
     "MORGAN STANLEY CTVM S/A"),
    ("2026-12-15", "PETR4", "100", "1000.00", "1.50",
     "119000001", "Eletrônico D+1", "Automática", "SAFRA DTVM",
     "SAFRA DTVM"),
    # the sibling's renewal
    ("2026-12-16", "PETR3", "5", "50.00", "0.90", "120185400",
     "Balcão", "Automática", "X", "Y"),
]


def test_the_tape_tables_render_and_the_fence_owns_them():
    """[1.0.0.12] THE CHAPTER'S TAPE — BTBTrade (the per-contract
    negócios) and Renewals join the 🤝 Empréstimos payload: the LATEST
    session's own-ticker rows as their own tables, the counts disclose
    the whole read, the sibling PETR3's rows never ride (the fence owns
    both tables)."""
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    _mk_db("lending_trades", LT_COLS, LT_ROWS)
    _mk_db("lending_renewals", LR_COLS, LR_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    # the counts disclose the whole read (both sessions)
    assert out["counts"]["lending_trades"] == 3
    assert out["counts"]["lending_renewals"] == 2
    # the sections carry the tape + the renewals
    titles = [s.get("title") for s in out["sections"]]
    assert any("BTBTrade" in (t or "") for t in titles)
    assert any("Renewals" in (t or "") for t in titles)
    tape = next(s for s in out["sections"]
                if "BTBTrade" in (s.get("title") or ""))
    # the LATEST session only (16/12), own-ticker only
    assert len(tape["rows"]) == 2
    assert all("PETR3" not in str(r) for r in tape["rows"])
    assert tape["rows"][0][1] == "1.000"          # Qtd (ações)
    assert tape["rows"][0][2] == "0,03%"           # Rate ×100
    assert "b3-api-lending-trades" in tape["note"]
    renew = next(s for s in out["sections"]
                 if "Renewals" in (s.get("title") or ""))
    assert len(renew["rows"]) == 1                  # the 16/12 row only
    assert "PETR3" not in str(renew["rows"][0])
    assert "b3-api-lending-renewals" in renew["note"]


def test_the_tape_reads_its_own_latest_session_not_the_positions():
    """[1.0.0.12] EACH TAPE OWNS ITS OWN LATEST — the chapter's four
    sources sync INDEPENDENTLY (live-verified: the trades' export
    answered the NEXT day's partial tape while the positions carried
    the prior one); filtering by the POSITIONS' session rendered an
    empty table over data that exists. The tape renders its own
    newest session."""
    # positions: 16/12 only (the positions source's latest)
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    # the tape: 17/12 only — NEWER than the positions' own session
    _mk_db("lending_trades", LT_COLS, [
        ("2026-12-17", "PETR4", "3000", "0.0005", "120185999",
         "Balcão", "10:00:00", "A", "B", "New"),
    ])
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["counts"]["lending_trades"] == 1
    tape = next(s for s in out["sections"]
                if "BTBTrade" in (s.get("title") or ""))
    # the tape's OWN session (17/12) renders — the positions' (16/12)
    # never empties it
    assert len(tape["rows"]) == 1
    assert tape["rows"][0][0] == {"text": "17/12/2026",
                                  "tooltip": "O pregão do negócio "
                                             "(RptDt)."}


def test_the_tape_without_its_sources_is_the_honest_absent():
    """The sources haven't synced (no lending_trades/lending_renewals
    tables): the sections simply don't render — no error, no empty
    table; the counts disclose the zeros."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["counts"]["lending_trades"] == 0
    assert out["counts"]["lending_renewals"] == 0
    titles = [s.get("title") for s in out["sections"]]
    assert not any("BTBTrade" in (t or "") for t in titles)
    assert not any("Renewals" in (t or "") for t in titles)


# ── [1.0.0.11] THE SHARED TOTAL-ROW RESOLUTION — the combined review's P2s ────

def test_identical_duplicate_total_rows_collapse():
    """[1.0.0.11] P2-5 (the combined review: "if the table contains two
    Total rows, the KPI logic does this: tot_val = sum(total_rows) —
    that doubles the values"): two IDENTICAL Total rows in the same
    session collapse into ONE — the KPIs read 108.000 · R$ 3.839.000
    (never the doubled 216.000 · R$ 7.678.000), and the table carries
    ONE row for the session."""
    dup = list(TOT_ROWS) + [list(TOT_ROWS[3])]      # the Total row ×2
    _mk_db("lending", LEND_COLS, [tuple(r) for r in dup])
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    kpis = {k["label"]: k["value"] for k in out["kpis"]}
    assert kpis["Quantidade (ações)"] == "108.000"     # not 216.000
    assert kpis["Saldo (R$)"] == "3.839.000,00"        # not 7.678.000
    sec = out["sections"][0]
    assert len(sec["rows"]) == 1                        # ONE session row


def test_conflicting_duplicate_total_rows_pick_the_greatest():
    """[1.0.0.11] P2-5/P2-6 (the two surfaces disagreed: the company
    pane summed conflicting duplicates, the market pane kept the last
    one): CONFLICTING Total rows resolve to the greatest (qty, val)
    deterministically — with a data-quality note in the table footer
    (never a silent double-sum, never query-order luck)."""
    bigger = ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
              "Total", "150000", "", "5000000.00", "BRPETRACNPR6")
    rows_ = [r for r in TOT_ROWS if r[4] != "Total"] + [TOT_ROWS[3], bigger]
    _mk_db("lending", LEND_COLS, rows_)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    kpis = {k["label"]: k["value"] for k in out["kpis"]}
    # the greatest (qty, val) wins — 150.000 · R$ 5.000.000
    assert kpis["Quantidade (ações)"] == "150.000"
    assert kpis["Saldo (R$)"] == "5.000.000,00"
    # the disclosure note rides the table
    sec = out["sections"][0]
    assert "conflitantes" in sec["note"]


def test_the_table_shows_only_the_total_rows_with_the_computed_pm():
    """[1.0.0.11] THE USER'S OWN ASK ("on the table just display the
    entries with column mercado = TOTAL, but will need to calculate
    the preço médio from Neg. Eletrônica D+0 - D+1 - Registro from
    preço médio e qtd (ações) as total has -"): the positions table
    carries ONE row per session (the resolved TOTAL row), the Preço
    médio cell is the components' qtd-weighted average (the Total
    row's own AvgPric ships empty); a session WITHOUT the BDI's own
    Total row rides the component sum with the '(soma)' marker."""
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    from webui.services.extra import ExtraService
    out = ExtraService().lending("PETR4")
    sec = out["sections"][0]
    # ONE row (the two-session TOT_ROWS carry only 16/12) — the
    # component rows (D+0/D+1/Registro) never ride the table
    assert len(sec["rows"]) == 1
    r = sec["rows"][0]
    assert r[4] == "TOTAL"                       # Mercado cell
    assert r[5] == "108.000"                      # Qtd (ações)
    assert r[6] == "35,56"                        # the computed PM
    assert r[7] == "3.839.000,00"                 # Saldo (R$)
    # a separate ticker's no-Total session (the seed db APPENDS — a
    # second scenario rides its own rows): VALE3's 16/12 components
    # only, no BDI Total row.
    _mk_db("lending", LEND_COLS, [
        ("2026-12-16", "VALE3", "VALE S.A.", "ON",
         "Neg. Eletrônica D+1", "1000", "60.00", "60000.00",
         "BRVALEACNPR3"),
        ("2026-12-16", "VALE3", "VALE S.A.", "ON",
         "Registro", "500", "62.00", "31000.00", "BRVALEACNPR3"),
    ])
    out2 = ExtraService().lending("VALE3")
    sec2 = out2["sections"][0]
    assert len(sec2["rows"]) == 1                 # one session row
    r2 = sec2["rows"][0]
    assert r2[4] == "TOTAL (soma)"                 # the fallback marker
    assert r2[5] == "1.500"                        # 1000 + 500
    assert r2[6] == "60,67"                        # PM: (60000+31000)/1500
    assert r2[7] == "91.000,00"                    # 60000 + 31000


def test_the_market_pane_reads_the_same_resolved_total():
    """[1.0.0.11] P2-6 (the cross-surface agreement): the market-wide
    pane (🤝 Empréstimos on /webui/ticker/extra) resolves the Total
    row through the SAME helper — two IDENTICAL Total rows collapse
    there too (the old pane kept whichever row the query processed
    last, and the company pane summed both: the surfaces disagreed)."""
    dup = list(TOT_ROWS) + [list(TOT_ROWS[3])]
    _mk_db("lending", LEND_COLS, [tuple(r) for r in dup])
    from webui.services.tickers import TickersService
    out = {"rows": [], "counts": {}, "kpis": []}
    TickersService()._extra_lending_rows(
        out, {"PETR": "PETROLEO BRASILEIRO S.A."}, {"PETR": ["PETR4"]})
    rows_ = out["rows"]
    assert len(rows_) == 1
    r = rows_[0]
    assert r["ticker"] == "PETR4"
    assert r["qty"] == 108000.0                    # collapsed, not 216000
    assert r["val"] == 3839000.0
    # the PM is the components' weighted price — the company pane's twin
    assert abs(r["pm"] - 35.56481481481482) < 1e-6

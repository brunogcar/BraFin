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
    from webui.services.extra.extra import ExtraService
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


def test_the_flat_half_and_the_retired_widget_row():
    """[1.0.0.25] THE WIDGET ROW IS GONE (the user's own verdict on the
    single-tab page — "the widgets are useless as there is just one tab,
    delete them"): the payload ships NO KPI row (the positions table, the
    chart and the registrations table own every number the six cards used
    to restate); the FLAT half (kpis + sections) keeps the company page's
    generic-renderer contract the registry binding dispatches."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    # [1.0.0.25] the honest empty row — no card, whatever the seed
    assert out["kpis"] == []
    # the src_note + counts contribution (the sub-pill badge)
    assert "lending.db" in out["src_note"]
    assert "BTBLendingOpenPosition" in out["src_note"]
    # [1.0.0.9 → 1.0.0.13] the counts disclose the TWO sources the
    # payload carries (the 1.0.0.12 tape counts left with the tape
    # tables — the user's 1.0.0.13 ask).
    assert out["counts"] == {"lending": 2, "lending_balance": 0}
    # the FLAT half — the table section the generic renderer draws
    # ([1.0.0.21] the chart rides FIRST now: the positions table sits
    # under the "Empréstimos × Cotação" chart, the pair_with_next
    # column the renderer stacks — so the table is the SECOND section)
    assert out["sections"] and out["sections"][0]["type"] == "chart"
    assert out["sections"][0].get("pair_with_next") is True
    sec = out["sections"][1]
    assert sec["type"] == "table"
    assert sec.get("layout") == "side-by-side"
    # [1.0.0.21] the Empresa column LEFT (the user's ask: "dont need
    # colum Empresa") — Ticker · Pregão · Tipo · Mercado · Qtd · PM · Saldo
    assert sec["columns"] == ["Ticker", "Pregão", "Tipo",
                              "Mercado", "Qtd (ações)", "Preço médio",
                              "Saldo (R$)"]
    assert len(sec["rows"]) == 2
    assert sec["rows"][0][4] == "108.000"            # Qtd (ações)
    assert sec["rows"][0][6] == "3.834.000,00"       # Saldo (R$)
    # [1.0.0.25] the LATEST session's numbers the KPI row used to
    # restate live in the TABLE row itself: the 16/12 TOTAL row owns
    # the saldo (3.834.000,00) and the PM cell the components' own
    # weighted price (35,50 — the [1.0.0.11] rule the cell carries)
    assert sec["rows"][0][5]["text"] == "35,50"
    assert "Empresa" not in sec["columns"]
    assert sec.get("sortable") is True
    assert "lending.db" in sec["note"]


def test_the_db_missing_path_is_the_honest_empty():
    """No lending.db → the honest payload (db_missing true, empty rows,
    the empty table section naming the source — never a crash)."""
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["status"] == "ok"
    assert out["db_missing"] is True
    assert out["rows"] == []
    assert out["session_br"] is None
    assert out["counts"] == {"lending": 0, "lending_balance": 0}
    assert "lending.db" in out["src_note"]
    # the FLAT half answers the honest empty too
    # [1.0.0.25] the widget row left the page — the empty table's own
    # note owns the empty state the card used to carry
    assert out["kpis"] == []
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
    from webui.services.extra.extra import ExtraService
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
    four-series EVOLUTION CHART once two sessions exist. The sibling
    PETR3's rows never ride (the fence owns both sources).
    [1.0.0.14] THE TERMO FAMILY'S OWN PALETTE (the user's consistency
    ask: "look more like PETR4T — Ações × Cotação × PM … use the same
    colors and legend from termo chart"): the title drops the ticker,
    the legend labels are the termo chart A's own ("Ações (qtd)" ·
    "Cotação (R$)" · "PM (R$)"), the gray/blue/dark-red trio rides,
    and the [1.0.0.16] green-dashed Taxa % line shares the SAME
    right axis the prices own ("having 3 axis is confusing" — the
    y2 is gone). Plus THE TWIN: [1.0.0.17] "Contratos × Ratio" —
    the taxa line made room for the QNT RATIO (ações ÷ contratos,
    the termo chart's own ratio — yellow bars + the solid green
    razão line), side by side with the existing chart in the
    consecutive-charts grid. [1.0.0.19] THE VOCABULARY ROUND —
    "Ações (qtd)" is a semi-transparent gray BAR now (was a line —
    the user's ask: "make ações (qtd) bar instead of line — pay
    attention to not obfuscate lines pm and cotação"; the price
    lines keep the lower orders so they paint ON TOP), and the
    twin wears "Contratos (qtd)" / "Razão (ações ÷ contratos)"."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    _mk_db("lending_balance", LB_COLS, LB_ROWS)
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    # [1.0.0.25] the KPI row is gone (the user's widget verdict) — the
    # taxa/contratos numbers the cards used to carry live in the
    # registrations table + the twin chart below
    assert out["kpis"] == []
    assert out["counts"] == {"lending": 2, "lending_balance": 3}
    # the sections: positions table + THE TWO CHARTS + the contracts table
    kinds = [s["type"] for s in out["sections"]]
    assert kinds.count("chart") == 2
    assert kinds.count("table") == 2
    charts = [s for s in out["sections"] if s["type"] == "chart"]
    chart = charts[0]
    # [1.0.0.14] the title carries NO ticker (the page header owns it)
    assert chart["title"] == "Empréstimos × Cotação"
    cd = chart["chart_data"]
    assert cd["type"] == "line"
    labels = cd["data"]["labels"]
    assert labels == ["2026-12-15", "2026-12-16"]   # ASC, two sessions
    ds = {d["label"]: d["data"] for d in cd["data"]["datasets"]}
    # [1.0.0.14] AÇÕES (QTD) — the termo chart A's own GRAY on the left
    # axis (the user's consistency ask; the old green retired): the
    # session's total lent quantity per pregão (this seed carries no
    # Total rows — the component sum is the fallback: 100k | 108k).
    assert ds["Ações (qtd)"] == [100000.0, 108000.0]
    lend_ds = {d["label"]: d for d in cd["data"]["datasets"]}
    assert lend_ds["Ações (qtd)"]["borderColor"] == "#a6a6a6"
    assert lend_ds["Cotação (R$)"]["borderColor"] == "#4472c4"
    assert lend_ds["PM (R$)"]["borderColor"] == "#c00000"
    # [1.0.0.19] AÇÕES AS BARS (the user's ask: "make ações (qtd) bar
    # instead of line — pay attention to not obfuscate lines pm and
    # cotação"): the gray quantity rides a semi-transparent BAR
    # (alpha ~0.55 — the same gray family) BEHIND the price lines —
    # Chart.js draws the LOWEST order LAST (on top), so the lines
    # own the lower orders (Cotação 0 · PM 1 · Taxa 2) and the bar
    # the higher (4): the 1.0.0.13 draw-order contract, now pinned
    # on the Ações chart too. The line-only props (tension/
    # pointRadius/spanGaps) left the dataset with the type.
    assert lend_ds["Ações (qtd)"]["type"] == "bar"
    assert lend_ds["Ações (qtd)"]["backgroundColor"] == "#a6a6a68c"
    assert "tension" not in lend_ds["Ações (qtd)"]
    assert lend_ds["Ações (qtd)"]["order"] == 4
    assert lend_ds["Cotação (R$)"]["order"] == 0
    assert lend_ds["PM (R$)"]["order"] == 1
    assert lend_ds["Taxa %"]["order"] == 2
    assert max(lend_ds[ln]["order"] for ln in
               ("Cotação (R$)", "PM (R$)", "Taxa %")) \
        < lend_ds["Ações (qtd)"]["order"]
    # [1.0.0.16] the taxa line wears the GREEN of its Contratos ×
    # Taxa twin (the user's ask), dashed as ever (a % riding the R$
    # axis — the honest marker; its real scale lives in the twin)
    assert lend_ds["Taxa %"]["borderColor"] == "#16a34a"
    assert lend_ds["Taxa %"]["borderDash"] == [4, 3]
    # TWO axes only — the taxa rides the prices' own right axis now
    assert {d["label"]: d["yAxisID"] for d in cd["data"]["datasets"]} == {
        "Ações (qtd)": "y", "Cotação (R$)": "y1", "PM (R$)": "y1",
        "Taxa %": "y1"}
    assert "options" not in cd or "scales" not in (cd.get("options") or {})
    assert "Contratos" not in ds   # retired from the chart (the
    # registered-loans table owns the contracts — [1.0.0.25] the KPI
    # row left with the widgets)
    # Taxa: the weighted rate ×100 per day (0.31 | 0.49)
    assert ds["Taxa %"] == [0.31, 0.49]
    # PM: Σ Balance ÷ Σ StockBalance per day (34.00 | 35.50)
    assert ds["PM (R$)"] == [34.0, 35.5]
    # [1.0.0.17] THE TWIN BECOMES THE TERM'S OWN RATIO — "Contratos ×
    # Ratio" (the user's ask: the taxa line makes room for the QNT
    # RATIO — ações ÷ contratos): the yellow bars (the session's Σ
    # contracts — the SAME sum the table's Contratos reads) against
    # the solid green razão line with its own right axis (the resolved
    # Total's ações ÷ the same Σ contracts), the termo Contratos ×
    # Ratio chart's own draw order (line order 0 paints on top of the
    # bars order 2). [1.0.0.19] THE VOCABULARY ROUND — the twin's
    # datasets read "Contratos (qtd)" (was "Contratos (dia)") and
    # "Razão (ações ÷ contratos)" (was "Qnt (ações ÷ contratos)").
    twin = charts[1]
    assert twin["title"] == "Contratos × Ratio"
    tcd = twin["chart_data"]
    tds = {d["label"]: d for d in tcd["data"]["datasets"]}
    assert set(tds) == {"Contratos (qtd)", "Razão (ações ÷ contratos)"}
    assert tds["Contratos (qtd)"]["type"] == "bar"
    assert tds["Contratos (qtd)"]["data"] == [1700.0, 2352.0]
    assert tds["Contratos (qtd)"]["borderColor"] == "#e8c33a"
    assert tds["Contratos (qtd)"]["backgroundColor"] == "#e8c33acc"
    assert tds["Contratos (qtd)"]["order"] == 2
    # the razão: the open lent shares ÷ the day's Σ contracts
    # (100.000 ÷ 1.700 = 58,82 · 108.000 ÷ 2.352 = 45,92)
    assert tds["Razão (ações ÷ contratos)"]["data"] == [58.82, 45.92]
    assert tds["Razão (ações ÷ contratos)"]["borderColor"] == "#16a34a"
    assert tds["Razão (ações ÷ contratos)"]["backgroundColor"] == "#16a34a"
    assert tds["Razão (ações ÷ contratos)"]["order"] == 0
    assert {d["yAxisID"] for d in tcd["data"]["datasets"]} == {"y", "y1"}
    # [1.0.0.13] THE SUMMARIZED REGISTRATIONS TABLE — the user's ask
    # ("no need to have 3 lines for Registro + D+0 + D+1: summarize
    # with 1 line and sum contratos and qnt/valor"): ONE row per
    # pregão — 16/12 sums the two markets (1894 + 458 = 2.352
    # contratos; 14.017.820 + 4.625.036 = 18.642.856), the rates are
    # the session's aggregates (doador méd. = the same simple mean
    # the KPI reads: 0,49%; máx. = the greatest DnrMaxRate; tomador
    # méd. = the TkrAvrgRate simple mean), and PETR3's rows never ride.
    lb = out["sections"][-1]
    assert lb["rows"] and len(lb["rows"]) == 2      # one per pregão
    # [1.0.0.21] THE TICKER COLUMN before Pregão (the user's ask:
    # "add ticker to column before pregão") and the Empresa column
    # gone — Ticker · Pregão · Contratos · Qtd/valor · taxas
    assert lb["columns"] == ["Ticker", "Pregão", "Contratos",
                             "Qtd/valor (contratos)",
                             "Taxa doador (méd.)",
                             "Taxa doador (máx.)",
                             "Taxa tomador (méd.)"]
    assert all("PETR3" not in str(r) for r in lb["rows"])
    r16 = lb["rows"][0]                                # newest first
    assert "PETR4" in str(r16[0])                      # the page's pill
    assert r16[1] == {"text": "16/12/2026",
                      "tooltip": "O pregão do registro (RptDt)."}
    assert r16[2] == "2.352"
    assert r16[3] == "18.642.856"
    assert r16[4] == "0,49%"                           # == the KPI
    assert r16[5] == "1,00%"                           # max(0.01)
    assert r16[6] == "0,49%"
    r15 = lb["rows"][1]
    assert r15[2] == "1.700"
    assert r15[4] == "0,31%"
    assert "b3-api-lending-balance" in lb["note"]
    assert "UMA linha por pregão" in lb["note"]


def test_the_users_own_three_market_session_the_2716_fixture():
    """[1.0.0.14] THE USER'S OWN EXAMPLE as an explicit fixture (the
    openai 1.0.0.13 review's action item: "add the exact 2.716 /
    23.729.089 lending fixture" — the paste's own numbers, not merely a
    representative aggregation): PETR4's 2026-12-17 session carries the
    three markets — Registro 1.119 contratos / 16.955.882 · Neg.
    Eletrônica D+0 3 / 33.500 · Neg. Eletrônica D+1 1.594 / 6.739.707 —
    and the summarized table answers ONE line: 2.716 contratos
    (1.119 + 3 + 1.594) and 23.729.089 (16.955.882 + 33.500 +
    6.739.707), the same sums the Contratos × Ratio chart's bars read."""
    # the session rides 16/12 — the same session the positions seed
    # owns (the KPI's own anchor is the positions' latest pregão)
    rows = [
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "Registro",
         "1119", "16955882", "0.0049", "0.01", "0.0049", "674000000"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.",
         "Neg. Eletrônica D+0", "3", "33500", "0.0049", "0.01",
         "0.0049", "1300000"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.",
         "Neg. Eletrônica D+1", "1594", "6739707", "0.0049", "0.01",
         "0.0049", "267000000"),
    ]
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    _mk_db("lending_balance", LB_COLS, rows)
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    # [1.0.0.25] the KPI row is gone — the fixture's own numbers ride
    # the summarized registrations line + the twin chart's bars
    assert out["kpis"] == []
    lb = out["sections"][-1]
    assert len(lb["rows"]) == 1                     # ONE line, not three
    r = lb["rows"][0]
    assert r[2] == "2.716"                          # 1.119 + 3 + 1.594
    assert r[3] == "23.729.089"              # 16.955.882+33.500+6.739.707
    # [1.0.0.21] the ticker pill rides the first cell, the pregão second
    assert "PETR4" in str(r[0])
    assert r[1] == {"text": "16/12/2026",
                    "tooltip": "O pregão do registro (RptDt)."}
    # the twin chart's bars read the SAME sums (the bar series spans
    # every date on the chart's labels — 15/16 carry no loan_balance
    # rows in this seed, so the honest None gaps ride)
    twin = [s for s in out["sections"] if s["type"] == "chart"
            and s["title"] == "Contratos × Ratio"]
    assert twin
    bars = twin[0]["chart_data"]["data"]["datasets"][0]
    assert bars["data"] == [None, 2716.0]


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


def test_the_total_row_owns_the_table_the_pm_is_the_components_average():
    """[1.0.0.10] THE USER'S OWN RULE ("display just from column total
    and so average from Neg. Eletrônica D+1 and Registro with qtd
    (ações) to find total preço médio"): the session's rows carry the
    components PLUS the BDI's Total row — the OLD code summed EVERY
    row (components + Total = DOUBLE: 216.000 shares, R$ 7.678.000);
    the TABLE row now reads the TOTAL row's own numbers (108.000 ·
    R$ 3.839.000,00), and the PM cell is the components'
    quantity-weighted average (D+0 + D+1 + Registro: 3.841.000 ÷
    108.000 = 35,565 — the Total row's own AvgPric ships EMPTY, the
    price is computed). [1.0.0.25] the assertions moved from the
    retired KPI row to the position table's own cells.
    """
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["kpis"] == []
    sec = next(s for s in out["sections"] if s["type"] == "table"
               and s["title"].startswith("Empréstimos de ativos"))
    row = sec["rows"][0]
    # the TOTAL row owns the saldo/quantidade (never the doubled sum)
    assert row[4] == "108.000"
    assert row[6] == "3.839.000,00"
    # the PM cell — the components' weighted average (39.000 +
    # 3.550.000 + 252.000) ÷ (1.000 + 100.000 + 7.000) = 35,56
    assert row[5]["text"] == "35,56"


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
    wearing the total's face; the PM cell's tooltip NAMES the rule."""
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
    from webui.services.extra.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    trow = next(r for r in out["rows"]
                if (r["market"] or "").strip().lower() == "total")
    assert _lending_pm_complete(comps) is False
    # the PM reads the TOTAL's own ratio (4.400.000 ÷ 120.000 =
    # 36,67) — NOT the partial weighted average
    # ((34×100000 + 44×20000) ÷ 120000 = 35,67).
    # [1.0.0.25] the KPI row is gone — the table's own cells carry the
    # verdict (the cell's tooltip NAMES the rule)
    assert out["kpis"] == []
    sec = out["sections"][0]
    assert sec["rows"][0][5] == {
        "text": "36,67",
        "tooltip": ("O preço médio do pregão — o TOTAL do BDI ÷ qtd "
                    "(componentes incompletos no pregão). A linha "
                    "Total do BDI traz o AvgPric vazio, o preço é "
                    "calculado.")}


def test_the_complete_set_keeps_the_users_weighted_rule():
    """The three markets + the Total: the PM stays the user's own
    component-weighted rule (verified live to equal the Total's ratio
    within 0.1% on every ticker — the two roads agree)."""
    _mk_db("lending", LEND_COLS, TOT_ROWS)
    from webui.services.extra.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    trow = next(r for r in out["rows"]
                if (r["market"] or "").strip().lower() == "total")
    assert _lending_pm_complete(comps) is True
    # the weighted rule owns the cell: (39.000 + 3.550.000 +
    # 252.000) ÷ 108.000 = 35,56 — [1.0.0.25] the table's own PM cell
    # carries the verdict (the KPI row left with the widgets)
    assert out["kpis"] == []
    sec = out["sections"][0]
    assert sec["rows"][0][5]["text"] == "35,56"
    assert "média ponderada" in sec["rows"][0][5]["tooltip"]


def test_a_complete_set_with_an_unpriced_component_reads_the_total_ratio():
    """[1.0.0.13] claude's 1.0.0.12 P2-4 — "complete" means PRESENT
    *and* PRICED: the three markets ride but one component's AvgPric
    ships EMPTY — the old guard answered a TWO-market weighted average
    wearing the "components" label. The set is NOT complete; the PM
    falls to the TOTAL's own ratio."""
    _mk_db("lending", LEND_COLS, [
        # 16/12: the three markets, D+0 UNPRICED + the Total row
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Neg. Eletrônica D+0", "1000", "", "39000.00",
         "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Neg. Eletrônica D+1", "100000", "35.00", "3500000.00",
         "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Registro", "7000", "36.00", "252000.00", "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Total", "108000", "", "3788000.00", "BRPETRACNPR6"),
    ])
    from webui.services.extra.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    assert len(comps) == 3                       # all three PRESENT…
    assert _lending_pm_complete(comps) is False  # …but one is unpriced
    # the PM reads the TOTAL's own ratio (3.788.000 ÷ 108.000 =
    # 35,07) — never the two-market weighted average 35,54; the
    # table's own cell carries the verdict ([1.0.0.25] the KPI row
    # left with the widgets)
    assert out["kpis"] == []
    sec = out["sections"][0]
    assert sec["rows"][0][5]["text"] == "35,07"
    assert "incompletos" in sec["rows"][0][5]["tooltip"]


def test_market_name_variants_still_count_nfc_and_spacing():
    """[1.0.0.13] claude's 1.0.0.12 P3 — the vocabulary comparison
    normalizes: a DECOMPOSED accent (NFD "Eletrônica" — o + the
    combining circumflex) or an inner double space must not fragment
    the component set into the total-ratio fallback."""
    nfd = "Neg. Eletrônica D+0".replace("ô", "o\u0302")
    assert nfd != "Neg. Eletrônica D+0"           # NFD, not NFC
    _mk_db("lending", LEND_COLS, [
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         nfd, "1000", "39.00", "39000.00", "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Neg.  Eletrônica D+1", "100000", "35.50", "3550000.00",
         "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Registro", "7000", "36.00", "252000.00", "BRPETRACNPR6"),
        ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Total", "108000", "", "3839000.00", "BRPETRACNPR6"),
    ])
    from webui.services.extra.extra import ExtraService, _lending_pm_complete
    out = ExtraService().lending("PETR4")
    comps = [r for r in out["rows"]
             if (r["market"] or "").strip().lower() != "total"]
    assert _lending_pm_complete(comps) is True    # the variants all count
    assert out["kpis"] == []
    sec = out["sections"][0]
    assert sec["rows"][0][5]["text"] == "35,56"   # the weighted rule
    assert "média ponderada" in sec["rows"][0][5]["tooltip"]


# ── [1.0.0.13] THE TAPE LEFT (the user's ask: the BTBTrade + Renewals
#    tables left the payload; the 1.0.0.12 pins left with them — the
#    sources b3-api-lending-trades / b3-api-lending-renewals stay in
#    the registry, the payload no longer reads them) ──────────────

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
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    # the resolved table row carries 108.000 · R$ 3.839.000 — never
    # the doubled 216.000 · R$ 7.678.000 ([1.0.0.25] the KPI row left
    # with the widgets; the cell is the verdict's own home now)
    assert out["kpis"] == []
    sec = out["sections"][0]
    assert len(sec["rows"]) == 1                        # ONE session row
    assert sec["rows"][0][4] == "108.000"             # not 216.000
    assert sec["rows"][0][6] == "3.839.000,00"        # not 7.678.000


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
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    assert out["kpis"] == []
    # the greatest (qty, val) wins — 150.000 · R$ 5.000.000 — in the
    # resolved table row's own cells
    sec = out["sections"][0]
    assert sec["rows"][0][4] == "150.000"
    assert sec["rows"][0][6] == "5.000.000,00"
    # the disclosure note rides the table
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
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    sec = out["sections"][0]     # one session → no charts, table first
    # ONE row (the two-session TOT_ROWS carry only 16/12) — the
    # component rows (D+0/D+1/Registro) never ride the table
    assert len(sec["rows"]) == 1
    r = sec["rows"][0]
    assert r[3] == "TOTAL"                       # Mercado cell
    assert r[4] == "108.000"                      # Qtd (ações)
    # [1.0.0.13] the PM cell is a {text, tooltip} naming the session's
    # own rule (openai's 1.0.0.12 P3 — the mixed table discloses per
    # line)
    assert r[5] == {"text": "35,56",
                    "tooltip": ("O preço médio do pregão — a média "
                                "ponderada de Neg. Eletrônica D+0 · D+1 · "
                                "Registro pelo qtd (ações). A linha Total "
                                "do BDI traz o AvgPric vazio, o preço é "
                                "calculado.")}
    assert r[6] == "3.839.000,00"                 # Saldo (R$)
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
    assert r2[3] == "TOTAL (soma)"                 # the fallback marker
    assert r2[4] == "1.500"                        # 1000 + 500
    # [1.0.0.13] the PM cell — a {text, tooltip} naming the partial
    # rule (the no-Total session's own honest degrade)
    assert r2[5] == {"text": "60,67",
                     "tooltip": ("O preço médio do pregão — a média parcial "
                                 "das linhas presentes. A linha Total do BDI "
                                 "traz o AvgPric vazio, o preço é "
                                 "calculado.")}
    assert r2[6] == "91.000,00"                    # 60000 + 31000


def test_the_market_pane_reads_the_same_resolved_total():
    """[1.0.0.11] P2-6 (the cross-surface agreement): the market-wide
    pane (🤝 Empréstimos on /webui/ticker/extra) resolves the Total
    row through the SAME helper — two IDENTICAL Total rows collapse
    there too (the old pane kept whichever row the query processed
    last, and the company pane summed both: the surfaces disagreed)."""
    dup = list(TOT_ROWS) + [list(TOT_ROWS[3])]
    _mk_db("lending", LEND_COLS, [tuple(r) for r in dup])
    from webui.services.mercado.tickers import TickersService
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


def test_identical_duplicate_total_rows_across_types_collapse():
    """[1.0.0.13] z.ai's 1.0.0.12 P2-4d — the duplicate-Total distinct
    check had NO PIN for the real-world shape: one Total row read as a
    FLOAT (SQLite affinity) and its twin as a numeric STRING. The
    1.0.0.12 code normalizes both to float before comparing (they
    collapse, no spurious conflict note); this is the regression pin
    — the twins stay twins, never a conflict."""
    t = list(TOT_ROWS[3])
    t2 = list(TOT_ROWS[3])
    # one twin as the raw strings, the other with the SAME numbers —
    # the affinity shape: floats on one read, numeric strings on the
    # other (both parse to (108000.0, 3839000.0))
    t[5], t[7] = float(t[5]), float(t[7])
    rows_ = [r for r in TOT_ROWS if r[4] != "Total"] + [
        tuple(t), tuple(t2)]
    _mk_db("lending", LEND_COLS, rows_)
    from webui.services.extra.extra import ExtraService, _resolve_lending_total
    out = ExtraService().lending("PETR4")
    sess = [r for r in out["rows"]]
    trow, note = _resolve_lending_total(sess)
    assert trow is not None
    assert note == ""                        # identical twins — no conflict
    # [1.0.0.25] the KPI row left with the widgets — the resolved table
    # row carries the collapsed numbers (never doubled)
    sec = out["sections"][0]
    assert sec["rows"][0][4] == "108.000"     # collapsed
    assert sec["rows"][0][6] == "3.839.000,00"  # never doubled


def test_the_two_column_layout_pairs_each_chart_with_its_table(
        tmp_path, monkeypatch):
    """[1.0.0.21] THE LAYOUT (the user's ask: "move table Empréstimos de
    ativos (posições em aberto) to below chart Empréstimos × Cotação
    and make side by side with Empréstimos registrados (contratos e
    taxas) below Contratos × Ratio chart").

    The payload answers the placement in ORDER: chart A · positions
    table · chart B · registrations table — each chart carrying
    pair_with_next so the generic renderer stacks the pair in ONE
    column (.fin-col-cell) and the two columns share one .fin-col-grid
    row. The tables ride layout=side-by-side so a single-session
    payload (no charts) still lands the two tables side by side."""
    _mk_db("lending", LEND_COLS, LEND_ROWS)
    _mk_db("lending_balance", LB_COLS, LB_ROWS)
    from webui.services.extra.extra import ExtraService
    out = ExtraService().lending("PETR4")
    secs = out["sections"]
    kinds = [s["type"] for s in secs]
    assert kinds == ["chart", "table", "chart", "table"], kinds
    titles = [s["title"] for s in secs]
    assert titles == [
        "Empréstimos × Cotação",
        "Empréstimos de ativos (posições em aberto)",
        "Contratos × Ratio",
        "Empréstimos registrados (contratos e taxas)",
    ]
    # each chart pairs with the table that FOLLOWS it
    assert secs[0].get("pair_with_next") is True
    assert secs[2].get("pair_with_next") is True
    # the tables carry the side-by-side layout for the no-chart case
    assert secs[1].get("layout") == "side-by-side"
    assert secs[3].get("layout") == "side-by-side"
    # the single-session case (one pregão — no charts): the tables
    # still ride side by side, the positions table first
    # (_mk_db APPENDS — the earlier seeds still hold both dates, so the
    # older pregão leaves through a direct delete on both tables)
    from data_sources.b3.api.catalog import connect
    for source, table in (("lending", "lending_open_positions"),
                          ("lending_balance", "loan_balances")):
        conn = connect(source, read_only=False)
        try:
            conn.execute(f"DELETE FROM {table} WHERE RptDt != ?",
                         (LEND_ROWS[0][0],))
            conn.commit()
        finally:
            conn.close()
    out1 = ExtraService().lending("PETR4")
    assert [s["type"] for s in out1["sections"]] == ["table", "table"]
    assert all(s.get("layout") == "side-by-side"
               for s in out1["sections"])
    # ── the renderer + the CSS own the other half (source pins — the
    #    repo owns no JS runtime harness; the pins quote the contract)
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    js = (repo / "webui/static/js/modules/20-company-charts.js"
          ).read_text(encoding="utf-8")
    assert "sec.type === 'chart' && sec.pair_with_next" in js
    assert "'<div class=\"fin-col-grid\">'" in js
    assert "'<div class=\"fin-col-cell\">'" in js
    css = (repo / "webui/static/css/app.css").read_text(encoding="utf-8")
    assert ".fin-col-grid {" in css and ".fin-col-cell {" in css
    # the plain side-by-side chart grid is untouched by the branch
    assert "'<div class=\"fin-charts-grid val-charts\">'" in js

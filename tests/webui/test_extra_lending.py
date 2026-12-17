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
    # the src_note + counts contribution (the sub-pill badge)
    assert "lending.db" in out["src_note"]
    assert "BTBLendingOpenPosition" in out["src_note"]
    assert out["counts"] == {"lending": 2}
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
    assert out["counts"] == {"lending": 0}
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

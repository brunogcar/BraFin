"""tests/webui/test_mercado_new_families.py — [1.0.0.40] the two new
Mercado families' wiring, pinned at every seam the older families
pin: the registry keys, the nav entries (the URL contract), the
template panes (the loader's tab-<family>-<sub> ids), and the
services' payloads over real fixture data.
"""
from __future__ import annotations

import pytest


# ── the registry ──────────────────────────────────────────────────

def test_the_two_families_are_registered():
    from webui.adapters import registry as reg

    # dispatch() itself is the contract (a registered key resolves to
    # a callable; an unregistered one raises)
    for key in ("cambial:overview", "cambial:semana",
                "cambial:mes", "cambial:ano",
                "curvas:prefixada", "curvas:ipca_mais",
                "curvas:implicita"):
        assert reg.dispatch(key) is not None, (
            f"{key} missing from the adapter registry")


def test_the_nav_entries_and_url_contract():
    from webui.nav import MERCADO_FAMILIES

    fams = {f["id"]: f for f in MERCADO_FAMILIES}
    assert fams["cambial"]["slug"] == "cambial"
    assert [s["id"] for s in fams["cambial"]["subs"]] == [
        "overview", "semana", "mes", "ano"]
    assert fams["curvas"]["slug"] == "curvas"
    assert [s["id"] for s in fams["curvas"]["subs"]] == [
        "prefixada", "ipca_mais", "implicita"]
    # the URL contract: each sub's slug resolves back to its id
    from webui.nav import (mercado_family_from_slug,
                            mercado_sub_from_slug)
    entry = mercado_family_from_slug("cambial")
    assert entry["id"] == "cambial"
    sub = mercado_sub_from_slug("curvas", "inflacao-implicita")
    assert sub["id"] == "implicita"


def test_the_template_carries_every_pane():
    """The loader's contract: pane id tab-<family>-<sub> for every
    registered key — a pane the template forgot renders nowhere."""
    from pathlib import Path
    tpl = (Path(__file__).resolve().parents[2] / "webui" / "templates"
           / "pages" / "mercado.html").read_text(encoding="utf-8")
    for pane in ("tab-cambial-overview", "tab-cambial-semana",
                 "tab-cambial-mes", "tab-cambial-ano",
                 "tab-curvas-prefixada", "tab-curvas-ipca_mais",
                 "tab-curvas-implicita",
                 "family-cambial", "family-curvas"):
        assert pane in tpl, f"{pane} missing from mercado.html"


# ── the payloads over real fixture data ────────────────────────────

_CAMBIAL_PAGE = (
    "<html><body><h1>Fluxo cambial</h1>"
    "<p>Dados até 18/12/2026.</p>"
    "<table><thead><tr><th>Período</th><th>Total</th>"
    "<th>Comercial</th><th>Financeiro</th></tr></thead><tbody>"
    "<tr><td>18/12/2026</td><td>-659</td><td>-423</td>"
    "<td>-236</td></tr>"
    "<tr><td>Semana de 14/12 a 18/12/2026</td><td>-2.842</td>"
    "<td>-660</td><td>-2.182</td></tr>"
    "<tr><td>Dezembro de 2026</td><td>-2.634</td><td>1.682</td>"
    "<td>-4.316</td></tr>"
    "<tr><td>Ano de 2026</td><td>22.437</td><td>61.082</td>"
    "<td>-38.646</td></tr>"
    "<tr><td>Últimos 12 meses</td><td>8.814</td><td>62.965</td>"
    "<td>-54.151</td></tr></tbody></table>"
    "<table><tbody>"
    "<tr><td>14/12 a 18/12/2026</td><td>-2.842</td><td>-660</td>"
    "<td>-2.182</td></tr>"
    "<tr><td>07/12 a 11/12/2026</td><td>-1.515</td><td>345</td>"
    "<td>-1.859</td></tr></tbody></table>"
    "<table><tbody>"
    "<tr><td>Dezembro de 2026</td><td>-2.634</td><td>1.682</td>"
    "<td>-4.316</td></tr>"
    "<tr><td>Novembro de 2026</td><td>-3.651</td><td>4.513</td>"
    "<td>-8.164</td></tr></tbody></table>"
    "<table><tbody>"
    "<tr><td>2026</td><td>22.437</td><td>61.082</td>"
    "<td>-38.646</td></tr>"
    "<tr><td>2025</td><td>10.000</td><td>20.000</td>"
    "<td>-10.000</td></tr></tbody></table>"
    "</body></html>")


@pytest.fixture()
def _families_data(tmp_path, monkeypatch):
    """A tmp data root carrying a synced cambial.db + ettj.db + sgs.db
    (the PTAX month-ends for the dólar line)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)

    from data_sources.ddm.cambial import sync_engine as cambial_sync
    monkeypatch.setattr(
        cambial_sync, "fetch_cambial_page",
        lambda force=False: {"status": "ok", "html": _CAMBIAL_PAGE},
        raising=False)
    assert cambial_sync.sync_all()["status"] == "ok"

    from data_sources.anbima import sync_engine as ettj_sync
    from data_sources.anbima.fetcher import parse_ettj_csv
    csv_body = (
        "24/12/2026;Beta 1;Beta 2;Beta 3;Beta 4;Lambda 1;Lambda 2\n"
        "PREFIXADOS;0,12;0,01;-0,02;0,05;0,71;0,24\n"
        "IPCA;0,07;-0,07;0,07;0,01;1,59;0,25\n"
        "\n"
        "Vertices;ETTJ IPCA;ETTJ PREF;Infla\xe7\xe3o Impl\xedcita\n"
        "126;3,6079;13,5294;9,5760\n"
        "252;5,4960;13,4122;7,5037\n"
        "504;6,8160;13,4243;6,1866\n"
        "1260;7,0337;;6,0309\n")
    parsed = parse_ettj_csv(csv_body, "2026-12-24")
    from data_sources.anbima.catalog import connect, ensure_schema
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        for o in parsed["observations"]:
            conn.execute(
                "INSERT OR REPLACE INTO ettj_observations "
                "(ref_date, vertex_days, curve, rate, synced_at) "
                "VALUES (?,?,?,?,?)",
                (o["ref_date"], o["vertex_days"], o["curve"],
                 o["rate"], "2026-12-26T00:00:00+00:00"))
        conn.execute(
            "INSERT OR REPLACE INTO sync_state "
            "(slug, last_date, synced_at, row_count) VALUES "
            "('ettj', '2026-12-24', '2026-12-26T00:00:00+00:00', 10)")
        conn.commit()
    finally:
        conn.close()

    # the PTAX month-ends (sgs.db series 1) for the dólar line
    from data_sources.bcb.sgs.catalog import db_path as sgs_path
    import sqlite3
    sgs_path().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(sgs_path())
    conn.execute(
        "CREATE TABLE IF NOT EXISTS series_observations ("
        "series_code INTEGER NOT NULL, ref_date TEXT NOT NULL, "
        "value REAL, PRIMARY KEY (series_code, ref_date))")
    for ref, val in (("2026-11-30", 5.40), ("2026-12-18", 5.45),
                     ("2026-10-31", 5.50), ("2026-09-30", 5.35)):
        conn.execute(
            "INSERT OR REPLACE INTO series_observations VALUES "
            "(1, ?, ?)", (ref, val))
    conn.commit()
    conn.close()
    yield


def test_the_cambial_family_payloads(_families_data):
    from webui.services.mercado.cambial import CambialService
    svc = CambialService()

    ov = svc.overview()
    assert ov["status"] == "ok"
    labels = [k["label"] for k in ov["kpis"]]
    assert "Hoje" in labels and "Últimos 12 meses" in labels
    # the chart carries the three buckets + the PTAX line (4 datasets)
    chart = ov["sections"][0]["chart_data"]
    names = [d["label"] for d in chart["data"]["datasets"]]
    assert names == ["Total", "Comercial", "Financeiro",
                     "Dólar (PTAX fim do mês)"]
    assert chart["data"]["datasets"][3]["yAxisID"] == "y1"

    for method, n_tables in (("semana", 1), ("mes", 1), ("ano", 1)):
        payload = getattr(svc, method)()
        assert payload["status"] == "ok", method
        # one chart + one table per subtab
        kinds = [s["type"] for s in payload["sections"]]
        assert kinds == ["chart", "table"], method


def test_the_ano_chart_reads_oldest_first_with_the_year_end_ptax(
        _families_data):
    """[1.0.0.42] The user's /ano round, both halves: (a) the chart
    reads OLDEST-FIRST like every other family chart (the by_scope
    rows are newest-first — the /ano chart served the years
    backwards); (b) the dólar line anchors the YEAR-END PTAX — the
    ano rows carry a BARE year as ref, and the old ``ref[:7]``
    lookup never matched a month key, so the line never displayed."""
    from webui.services.mercado.cambial import CambialService
    p = CambialService().ano()
    assert p["status"] == "ok"
    chart = p["sections"][0]["chart_data"]
    labels = chart["data"]["labels"]
    assert labels == ["2025", "2026"], labels
    dol = next(d for d in chart["data"]["datasets"]
               if d["type"] == "line")
    # 2025: no PTAX month in the series → None; 2026: the year-end
    # month the series carries (December's 5,45)
    assert dol["data"] == [None, 5.45], dol["data"]
    # the semana chart reads oldest-first too (the family convention)
    s = CambialService().semana()
    slabels = s["sections"][0]["chart_data"]["data"]["labels"]
    assert slabels == ["07/12 a 11/12/2026", "14/12 a 18/12/2026"], \
        slabels


def test_the_cambial_family_degrades_without_the_source(tmp_path,
                                                        monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.cambial import CambialService
    payload = CambialService().overview()
    assert "_error" in payload or payload.get("sections"), payload


def test_the_curvas_family_payloads(_families_data):
    from webui.services.mercado.curvas import CurvasService
    svc = CurvasService()

    for method, label in (("prefixada", "Prefixada"),
                          ("ipca_mais", "IPCA+"),
                          ("implicita", "Inflação implícita")):
        payload = getattr(svc, method)()
        assert payload["status"] == "ok", method
        # the KPIs carry the 1a/5a vertices with % formatting
        kpi_labels = [k["label"] for k in payload["kpis"]]
        assert any("1a" in lb for lb in kpi_labels), kpi_labels
        # the chart + the vertices table
        kinds = [s["type"] for s in payload["sections"]]
        assert kinds == ["chart", "table"], method
        table = payload["sections"][1]
        assert "Variação (p.b.)" in table["columns"]


def test_the_curvas_family_degrades_without_the_source(tmp_path,
                                                       monkeypatch):
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.curvas import CurvasService
    payload = CurvasService().prefixada()
    # honest degrade: a table naming the source to sync (never a crash)
    assert payload.get("status") == "ok"
    assert payload["sections"], payload

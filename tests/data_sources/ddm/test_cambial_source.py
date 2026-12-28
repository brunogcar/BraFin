"""tests/data_sources/ddm/test_cambial_source.py — [1.0.0.40] the
Fluxo Cambial family's own pins.

The page's real shape was read live through the fetch service (the
sandbox IP is CloudFront-blocked; the page's own text answered the
inventory — same discipline as the 1.0.0.39 redesign round): one
summary table (5 period rows) + the three Histórico tables behind the
Semana/Mês/Ano tabs, ALL with the Período|Total|Comercial|Financeiro
columns. The parser classifies each table by its FIRST data row's
own label shape — no class, no id, no tab order.
"""
from __future__ import annotations

import pytest

from data_sources.ddm.cambial.fetcher import (
    _classify,
    _week_range,
    parse_cambial_page,
)


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The fresh-install machine: an isolated data root (the same
    _isolated_root pattern the DDM suites ride)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)


def _table(rows: str, thead: str | None = None) -> str:
    head = (f"<thead><tr>{thead}</tr></thead>" if thead else "")
    return f"<table>{head}<tbody>{rows}</tbody></table>"


def _row(label: str, t: str = "-2.842", c: str = "-660",
         f: str = "-2.182", tag: str = "td") -> str:
    cell = (f'<{tag} scope="row">{label}</{tag}>' if tag == "th"
            else f"<td>{label}</td>")
    return f"<tr>{cell}<td>{t}</td><td>{c}</td><td>{f}</td></tr>"


_HEAD = ("<th>Período</th><th>Total</th><th>Comercial</th>"
         "<th>Financeiro</th>")

# ── the label shape contracts ──────────────────────────────────────

def test_the_week_range_parses_with_the_end_year():
    assert _week_range("14/12 a 18/12/2026") == (
        "2026-12-14", "2026-12-18")


def test_the_new_year_crossing_week_reads_both_years():
    assert _week_range("28/12 a 02/01/2027") == (
        "2026-12-28", "2027-01-02")


@pytest.mark.parametrize("label,grain", [
    ("18/12/2026", "resumo"),
    ("14/12 a 18/12/2026", "semana"),
    ("Dezembro de 2026", "mes"),
    ("2026", "ano"),
    ("2008 (desde 01/09/2008)", "ano"),
])
def test_the_first_row_label_classifies_the_table(label, grain):
    """A table's grain is its FIRST data row's own label shape — a
    bare date is the summary, a range is the week, a full month name
    is the month table, a year (even with the '(desde …)' tail, its
    own dd/mm/yyyy stripped first) is the year table."""
    assert _classify([[label, "1", "2", "3"]]) == grain


# ── the whole page ────────────────────────────────────────────────

_HTML_PAGE = (
    "<html><body><h1>Fluxo cambial</h1>"
    "<p>Dados até 18/12/2026.</p>"
    # the summary table (the page's first — the five period rows)
    + _table(
        _row("18/12/2026", "-659", "-423", "-236")
        + _row("Semana de 14/12 a 18/12/2026", "-2.842", "-660",
               "-2.182")
        + _row("Dezembro de 2026", "-2.634", "1.682", "-4.316")
        + _row("Ano de 2026", "22.437", "61.082", "-38.646")
        + _row("Últimos 12 meses", "8.814", "62.965", "-54.151"),
        _HEAD)
    # the weekly histórico (a th label cell — the redesign's own
    # pattern, tolerated like every DDM family)
    + _table(
        _row("14/12 a 18/12/2026", tag="th")
        + _row("07/12 a 11/12/2026", "-1.515", "345", "-1.859",
               tag="th")
        + _row("30/11 a 04/12/2026", "1.772", "2.366", "-594",
               tag="th"),
        _HEAD)
    # the monthly histórico
    + _table(
        _row("Dezembro de 2026")
        + _row("Novembro de 2026", "-3.651", "4.513", "-8.164")
        + _row("Outubro de 2026", "-2.000", "1.000", "-3.000"),
        _HEAD)
    # the yearly histórico
    + _table(
        _row("2026")
        + _row("2025", "-31.945", "49.148", "-81.093")
        + _row("2008 (desde 01/09/2008)", "-15.368", "11.619",
               "-26.987"),
        _HEAD)
    + "</body></html>")


def test_the_whole_page_parses_the_four_tables():
    parsed = parse_cambial_page(_HTML_PAGE)

    # the summary: five keys, values normalized, the hoje row dated
    assert set(parsed["summary"]) == {
        "hoje", "semana", "mes", "ano", "doze_meses"}
    assert parsed["summary"]["hoje"]["total"] == -659.0
    assert parsed["summary"]["doze_meses"]["financeiro"] == -54151.0
    assert parsed["last_date"] == "2026-12-18"

    # the three grains, one observation per row
    by_scope: dict[str, list[dict]] = {}
    for o in parsed["observations"]:
        by_scope.setdefault(o["scope"], []).append(o)
    assert [r["ref"] for r in by_scope["semana"]] == [
        "2026-12-14", "2026-12-07", "2026-11-30"]
    assert by_scope["semana"][0]["period_end"] == "2026-12-18"
    assert by_scope["semana"][2]["total"] == 1772.0
    assert [r["ref"] for r in by_scope["mes"]] == [
        "2026-12", "2026-11", "2026-10"]
    # the 2008 partial year keeps its own year as the ref
    assert {r["ref"] for r in by_scope["ano"]} == {"2026", "2025",
                                                    "2008"}
    # the dd/mm/yyyy inside the 2008 label never leaks into the ref
    assert all(r["ref"].isdigit() for r in by_scope["ano"])


def test_a_nav_table_is_ignored():
    """A table whose rows are not period-shaped (nav/footer) is left
    alone — the shape classifier, not the position, decides."""
    html = ("<html><body>"
            "<table><tbody><tr><td>Item</td><td>1</td></tr></tbody></table>"
            + _table(_row("14/12 a 18/12/2026"), _HEAD)
            + "</body></html>")
    parsed = parse_cambial_page(html)
    assert len(parsed["observations"]) == 1


# ── the sync engine ───────────────────────────────────────────────

def test_sync_all_stores_and_stamps(monkeypatch):
    from data_sources.ddm.cambial import sync_engine

    monkeypatch.setattr(
        sync_engine, "fetch_cambial_page",
        lambda force=False: {"status": "ok", "html": _HTML_PAGE},
        raising=False)

    res = sync_engine.sync_all()
    assert res["status"] == "ok"
    assert res["rows"] == 9          # 3 semana + 3 mes + 3 ano
    assert res["last_date"] == "2026-12-18"

    # the stored rows read back through the query engine
    from data_sources.ddm.cambial import query_engine as qe
    summ = qe.summary()
    assert summ["status"] == "ok"
    assert set(summ["summary"]) == {
        "hoje", "semana", "mes", "ano", "doze_meses"}
    semanas = qe.by_scope("semana")
    assert semanas["count"] == 3
    assert semanas["observations"][0]["ref"] == "2026-12-14"
    anos = qe.by_scope("ano")
    assert {r["ref"] for r in anos["observations"]} == {
        "2026", "2025", "2008"}


def test_the_zero_parse_verdict_poisons_and_dumps(monkeypatch, capsys):
    from data_sources.ddm.cambial import sync_engine

    monkeypatch.setattr(
        sync_engine, "fetch_cambial_page",
        lambda force=False: {"status": "ok", "html": "<html>x</html>"},
        raising=False)

    res = sync_engine.sync_all()
    assert res["status"] == "error"
    assert "0 observações" in res["error"]


# ── [1.0.0.41] the review battery ──────────────────────────────────

def test_zai_a_tbodyless_table_still_classifies():
    """[1.0.0.41] z.ai P2-2, RAN its repro: a page where the weekly
    histórico rides its header as a bare first <tr> (no <thead>/<tbody>
    — the exact shape the fluxo page served in the 1.0.0.39 round)
    classified '' and the sync answered OK with weekly scope 0 — a
    silent drop with a green face. The shared first_data_row strips
    the header vocabulary: the table classifies and its rows land."""
    from data_sources.ddm.cambial.fetcher import parse_cambial_page
    html = ("<html><body><p>Dados até 18/12/2026.</p>"
            # the weekly histórico WITHOUT tbody — header as bare tr
            "<table><tr><td>Período</td><td>Total</td>"
            "<td>Comercial</td><td>Financeiro</td></tr>"
            + _row("14/12 a 18/12/2026").replace("<td>", "<td>", 1)
            + _row("07/12 a 11/12/2026")
            + "</table>"
            # the monthly histórico (so the page is not week-only)
            + _table(_row("Dezembro de 2026") +
                     _row("Novembro de 2026"), _HEAD)
            + "</body></html>")
    parsed = parse_cambial_page(html)
    scopes = {o["scope"] for o in parsed["observations"]}
    assert "semana" in scopes, parsed["observations"]
    weeks = [o for o in parsed["observations"] if o["scope"] == "semana"]
    assert weeks[0]["ref"] == "2026-12-14"


def test_zai_a_reordered_summary_table_survives():
    """[1.0.0.41] z.ai P3-3: a summary table LED by "Ano de 2026"
    (row reorder) classified '' — the whole summary dropped. The
    classifier consults _summary_key before giving up."""
    from data_sources.ddm.cambial.fetcher import parse_cambial_page
    html = ("<html><body><p>Dados até 18/12/2026.</p>"
            + _table(
                _row("Ano de 2026", "22.437", "61.082", "-38.646")
                + _row("18/12/2026", "-659", "-423", "-236")
                + _row("Últimos 12 meses", "8.814", "62.965",
                       "-54.151"), _HEAD)
            + _table(_row("14/12 a 18/12/2026"), _HEAD)
            + "</body></html>")
    parsed = parse_cambial_page(html)
    assert set(parsed["summary"]) >= {"ano", "hoje", "doze_meses"}
    assert parsed["summary"]["ano"]["total"] == 22437.0


def test_zai_a_malformed_summary_week_never_yields_a_garbage_ref():
    """[1.0.0.41] z.ai P3-5: "Semana de 32/13 a 40/14/2026" used to
    answer a made-up ISO ref — the day/month validation its twin
    always had."""
    from data_sources.ddm.cambial.fetcher import (
        _summary_week_range, _week_range)
    assert _summary_week_range("Semana de 32/13 a 40/14/2026") is None
    assert _week_range("32/13 a 40/14/2026") is None
    assert _summary_week_range(
        "Semana de 14/12 a 18/12/2026") == ("2026-12-14", "2026-12-18")


def test_zai_an_ultimos_30_dias_row_never_hijacks_doze_meses():
    """[1.0.0.42] z.ai's P3-5 tail (repro'd on 41): ANY "Últimos N"
    row won the twelve-month seat — a summary that serves "Últimos
    30 dias" had its thirty-day numbers stored as doze_meses. The
    row must carry its own number (or its name)."""
    from data_sources.ddm.cambial.fetcher import parse_cambial_page
    html = ("<html><body><p>Dados até 18/12/2026.</p>"
            + _table(
                _row("18/12/2026", "-659", "-423", "-236")
                + _row("Últimos 30 dias", "1.234", "2.345", "-1.111"),
                _HEAD)
            + _table(_row("14/12 a 18/12/2026"), _HEAD)
            + "</body></html>")
    parsed = parse_cambial_page(html)
    assert "doze_meses" not in parsed["summary"], parsed["summary"]
    # the honest shape still lands
    html12 = ("<html><body><p>Dados até 18/12/2026.</p>"
              + _table(
                  _row("18/12/2026", "-659", "-423", "-236")
                  + _row("Últimos 12 meses", "8.814", "62.965",
                         "-54.151"), _HEAD)
              + _table(_row("14/12 a 18/12/2026"), _HEAD)
              + "</body></html>")
    parsed12 = parse_cambial_page(html12)
    assert parsed12["summary"]["doze_meses"]["total"] == 8814.0


# ═══ [1.0.0.43] the twelve-month seat's own unit (openai's P2 +
# z.ai's residual on the 42 reviews: "12" as a SUBSTRING accepted
# "Últimos 12 dias" / "Últimos 120 dias", and the spelled
# "Últimos doze meses" lost the seat entirely) ═══

def test_the_doze_meses_seat_demands_the_unit():
    from data_sources.ddm.cambial.fetcher import _summary_key
    ok = ["Últimos 12 meses", "últimos 12 meses", "Últimos 12-meses",
          "Últimos doze meses", "Doze Meses", "doze"]
    for label in ok:
        assert _summary_key(label) == "doze_meses", label
    no = ["Últimos 12 dias", "Últimos 120 dias", "Últimos 30 dias",
          "Últimos 12 pregões", "últimos 6 meses", ""]
    for label in no:
        assert _summary_key(label) != "doze_meses", label

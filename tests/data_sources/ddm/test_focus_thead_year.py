"""tests/data_sources/ddm/test_focus_thead_year.py — [1.0.0.39] THE
YEAR-IN-THE-THEAD round's own pins.

The user's own 1.0.0.38 report, focus half: "página baixada porém o
parser respondeu 0 observações", and behind it the fetcher's warning —
"normal-table class not found" + "table at offset 51072 skipped — no
year heading found", on FOUR real tables. This round's live re-read of
the boletim-focus page found the layout that did it:

  - FOUR yearly tables (2026 / 2027 / 2028 / 2029), no class, no id;
  - the year is no longer a preceding <h3> — it is the table's OWN
    first thead cell: `<th scope="col">2026</th>` followed by the
    window labels ("Há 4 semanas", "1 sem", "Hoje", "Comp.",
    "Resp.");
  - the data rows are UNCHANGED: 6 td cells (indicator, four weeks
    ago, one week ago, today, comparison glyph, respondents).

The [1.0.0.38] backwards any-element scan can never see a year that
lives INSIDE the table it is scanning backwards from — every table
skipped. Pinned here:

  - the live shape parses: 4 tables × the exact window values, the
    year read from each table's own thead;
  - a thead whose only 4-digit number is a dd/mm/yyyy DATE ("Atualizado
    em 18/12/2025") does NOT masquerade as the year (year_in_text
    strips dates first) — the table falls to the preceding-element
    source;
  - the old shape still parses: a preceding <h3>2026</h3> with a
    thead that carries NO year (the pre-redesign layout);
  - THE POISON-ROW GUARD — a th-tolerant walk would read the thead's
    own year row ("2026 | Há 4 semanas | 1 sem | Hoje | Comp. |
    Resp.") as a 6-cell data row: indicator "2026", every value None.
    A real indicator row always carries at least ONE parseable value;
    the all-None row is dropped;
  - the "Indicador" header repeat and the <div> year label (the
    1.0.0.38 pins) still hold.
"""
from __future__ import annotations

import pytest

from data_sources.ddm.focus.fetcher import parse_focus_tables, _warn


def _yearly_table(year: int, ipca: tuple[str, str, str],
                  pib: tuple[str, str, str]) -> str:
    """One redesigned yearly table: the year in the thead's first
    <th scope="col">, window labels after it, td data rows."""
    return (
        f"<table><thead><tr>"
        f'<th scope="col">{year}</th>'
        f"<th>Há 4 semanas</th><th>1 sem</th><th>Hoje</th>"
        f"<th>Comp.</th><th>Resp.</th>"
        f"</tr></thead><tbody>"
        f"<tr><td>IPCA</td><td>{ipca[0]}</td><td>{ipca[1]}</td>"
        f"<td>{ipca[2]}</td><td>▲</td><td>149</td></tr>"
        f"<tr><td>PIB Total</td><td>{pib[0]}</td><td>{pib[1]}</td>"
        f"<td>{pib[2]}</td><td>▼</td><td>125</td></tr>"
        f"</tbody></table>")


_HTML_LIVE = (
    "<html><body><h1>Boletim Focus</h1>"
    + _yearly_table(2026, ("5,151%", "5,200%", "5,203%"),
                    ("1,702%", "1,697%", "1,695%"))
    + _yearly_table(2027, ("5,121%", "5,319%", "5,377%"),
                    ("1,000%", "0,700%", "0,600%"))
    + _yearly_table(2028, ("4,000%", "4,020%", "4,073%"),
                    ("1,707%", "1,585%", "1,600%"))
    + _yearly_table(2029, ("4,000%", "4,000%", "4,000%"),
                    ("2,000%", "2,000%", "1,970%"))
    + "</body></html>")


def test_the_live_thead_year_shape_parses_all_four_tables():
    """[1.0.0.39] THE USER'S ZERO-PARSE PAGE, AS THE LIVE SITE SERVES
    IT — four tables, no class, no id, the year inside each table's
    own thead. All four years parse; every window value maps to its
    own column (a wrong-column map would silently swap expectations
    across windows — the values below are distinct on purpose)."""
    rows = parse_focus_tables(_HTML_LIVE)
    by = {(r["year"], r["indicator"]): r for r in rows}
    assert set(y for y, _ in by) == {2026, 2027, 2028, 2029}
    ipca26 = by[(2026, "IPCA")]
    assert ipca26["four_weeks_ago"] == 5.151
    assert ipca26["one_week_ago"] == 5.200
    assert ipca26["today"] == 5.203
    assert ipca26["comparison"] == "up"
    assert ipca26["respondents"] == 149
    pib27 = by[(2027, "PIB Total")]
    assert pib27["four_weeks_ago"] == 1.000
    assert pib27["one_week_ago"] == 0.700
    assert pib27["today"] == 0.600
    ipca29 = by[(2029, "IPCA")]
    assert ipca29["today"] == 4.000


def test_a_date_in_the_thead_is_not_the_year():
    """[1.0.0.39] THE DATE MASQUERADE (the same shape claude 1 found
    in the 1.0.0.38 heading scan): a thead note "Atualizado em
    18/12/2025" carries a 4-digit year inside a dd/mm/yyyy DATE —
    year_in_text strips dates FIRST, so the thead yields no year and
    the reader falls to the preceding-element source (here, the
    <h3>2026</h3> heading — the old layout's own signal)."""
    html = (
        "<html><body><h3>2026</h3>"
        "<table><thead><tr><th>Indicador</th><th>Há 4 semanas</th>"
        "<th>1 sem</th><th>Hoje</th><th>Comp.</th>"
        "<th>Atualizado em 18/12/2025</th></tr></thead><tbody>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td>"
        "<td>5,200%</td><td>▲</td><td>149</td></tr>"
        "</tbody></table></body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["year"] == 2026
    assert rows[0]["today"] == 5.200


def test_the_old_preceding_heading_shape_still_parses():
    """[1.0.0.38 REGRESSION] The pre-redesign layout — a preceding
    <h3>2026</h3>, a thead with NO year in it (the window labels
    only), td data rows. The new thead source reads no year, the old
    backwards source answers, and the row walk still emits the
    observation."""
    html = (
        "<html><body><h3>2026</h3>"
        "<table><thead><tr><th>Indicador</th><th>Há 4 semanas</th>"
        "<th>1 sem</th><th>Hoje</th><th>Comp.</th><th>Resp.</th>"
        "</tr></thead><tbody>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td>"
        "<td>5,200%</td><td>▲</td><td>149</td></tr>"
        "</tbody></table></body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["year"] == 2026


def test_a_bare_year_row_is_never_an_indicator(capsys):
    """[1.0.0.39] THE POISON-ROW GUARD — a table with NO thead whose
    first row is the year label itself ("2026 | Há 4 semanas | 1 sem |
    Hoje | Comp. | Resp.", six th cells): the th-tolerant walk reads
    six cells and the "Indicador" guard does not match — only the
    all-three-windows-None guard stands between it and a stored row
    with indicator="2026" and every value NULL."""
    html = (
        "<html><body><h3>2026</h3>"
        "<table><tbody>"
        "<tr><th scope=\"row\">2026</th><th>Há 4 semanas</th>"
        "<th>1 sem</th><th>Hoje</th><th>Comp.</th><th>Resp.</th></tr>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td>"
        "<td>5,200%</td><td>▲</td><td>149</td></tr>"
        "</tbody></table></body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["indicator"] == "IPCA"
    assert "2026" not in [r["indicator"] for r in rows]


def test_the_indicator_header_repeat_is_still_skipped():
    """[1.0.0.38 REGRESSION] The classic header repeat (first cell
    "Indicador") inside the body — skipped before and after the
    th-tolerant walk."""
    html = (
        "<html><body><h3>2026</h3>"
        "<table><tbody>"
        "<tr><td>Indicador</td><td>Há 4 semanas</td><td>1 sem</td>"
        "<td>Hoje</td><td>Comp.</td><td>Resp.</td></tr>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td>"
        "<td>5,200%</td><td>▲</td><td>149</td></tr>"
        "</tbody></table></body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["indicator"] == "IPCA"


def test_the_div_year_label_pin_still_holds():
    """[1.0.0.38 REGRESSION] The any-element year scan (a <div>
    label, no thead year anywhere) — the pin the last round added,
    kept green through the thead source's arrival."""
    html = (
        "<html><body>"
        "<div class='titulo'>Projeções 2027</div>"
        "<table><tr>"
        "<td>IPCA</td><td>5,151%</td><td>5,150%</td><td>5,200%</td>"
        "<td>▲</td><td>149</td>"
        "</tr></table>"
        "</body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["year"] == 2027
    assert rows[0]["today"] == 5.2


# ── [1.0.0.40] deepseek P2-2 — the bounded backwards scan ──────────

def test_a_bare_table_never_inherits_the_previous_tables_year():
    """[1.0.0.40] deepseek P2-2, RAN its repro: two tables where the
    first carries its year in the thead (<th>2025</th>) and the second
    is BARE (no thead year, no heading between them) — the 1.0.0.39
    backwards scan covered the whole page prefix, found the FIRST
    table's thead year, and parsed every row of the second table as
    2025 observations (a year is a table-local label; the previous
    table's year must never label the next one). The scan is bounded
    to html[prev_table_end:table_start] now: the bare table finds NO
    year and skips with its honest warning."""
    from data_sources.ddm.focus.fetcher import parse_focus_tables
    html = (
        "<html><body>"
        "<table><thead><tr><th>2025</th><th>Há 4 semanas</th>"
        "<th>1 sem</th><th>Hoje</th><th>Comp.</th><th>Resp.</th>"
        "</tr></thead><tbody>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td><td>5,200%</td>"
        "<td>&#9650;</td><td>149</td></tr>"
        "</tbody></table>"
        # a bare 6-column table right after — no year anywhere near it
        "<table><tbody>"
        "<tr><td>IPCA</td><td>4,000%</td><td>4,100%</td><td>4,200%</td>"
        "<td>&#9660;</td><td>120</td></tr>"
        "</tbody></table>"
        "</body></html>")
    rows = parse_focus_tables(html)
    # ONLY the year-titled table's rows land; the bare table is
    # skipped (no year of its own), not mislabeled 2025.
    assert len(rows) == 1, rows
    assert rows[0]["year"] == 2025
    assert rows[0]["today"] == 5.200


def test_a_heading_between_tables_still_labels_the_next_one():
    """[1.0.0.40] the boundary fix's own guard: a genuine year heading
    BETWEEN the two tables still labels the second one (the scan is
    bounded, not blinded)."""
    from data_sources.ddm.focus.fetcher import parse_focus_tables
    html = (
        "<html><body>"
        "<table><thead><tr><th>2025</th><th>Há 4 semanas</th>"
        "<th>1 sem</th><th>Hoje</th><th>Comp.</th><th>Resp.</th>"
        "</tr></thead><tbody>"
        "<tr><td>IPCA</td><td>5,151%</td><td>5,150%</td><td>5,200%</td>"
        "<td>&#9650;</td><td>149</td></tr>"
        "</tbody></table>"
        "<h3>2026</h3>"
        "<table><tbody>"
        "<tr><td>IPCA</td><td>4,000%</td><td>4,100%</td><td>4,200%</td>"
        "<td>&#9660;</td><td>120</td></tr>"
        "</tbody></table>"
        "</body></html>")
    rows = parse_focus_tables(html)
    assert {(r["year"], r["today"]) for r in rows} == {
        (2025, 5.200), (2026, 4.200)}

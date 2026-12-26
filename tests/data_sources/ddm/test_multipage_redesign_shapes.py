"""tests/data_sources/ddm/test_multipage_redesign_shapes.py —
[1.0.0.39] THE MULTI-PAGE PARSER'S OWN PINS.

The user's own 1.0.0.38 report, the /indices/* half: EVERY inflation,
juros and poupanca slug answered "página baixada porém o parser
respondeu 0 observações" after the site redesign. The round's live
re-reads (plus the focus/fluxo evidence from the same redesign) name
the shapes the old parsers cannot read:

  - the label cell is a <th scope="row"> now — the td-only walks read
    ZERO rows off exactly this shape (the same pattern that took
    focus's year into a thead <th> and fluxo's dates into <th> cells);
  - the historical table's position is not a promise — an extra
    one-column "Acumulado do ano" table, or a reordered document,
    makes tables[1] the WRONG table;
  - the month labels themselves widened: "Novembro/2026", "11/2026",
    "2026-11" all ride the redesigned pages.

Pinned here, parser-level (the first direct tests these parsers ever
had — the sync-level suites mock the parse away):

  INFLATION (parse_historical_table — the signature pick):
  - <th> month labels parse (the user's zero-parse shape);
  - the historical table is found wherever it sits (matrix FIRST was
    the old assumption; history first, matrix second, plus a
    one-column "Acumulado do ano" table — all three orders);
  - the widened month labels ("Novembro/2026", "11/2026", "2026-11")
    parse;
  - nothing month-shaped anywhere → [] + the warning that names the
    table count.

  JUROS + POUPANCA (parse_matrix_only — the year-row signature pick):
  - <th> year labels parse (row_cells_raw keeps the data-value
    attribute the values ride);
  - the id anchor gone + a nav table FIRST → the matrix still wins
    (the old tables[0] pick read the nav table: zero years, zero
    everything);
  - the one-column "Acumulado do ano" table scores zero in the
    year-row signature and never steals the pick.
"""
from __future__ import annotations

import pytest

from data_sources.ddm.inflation.fetcher import parse_historical_table
from data_sources.ddm.juros.fetcher import (
    parse_matrix_only as juros_matrix,
    flatten_matrix_to_observations as juros_flatten,
)
from data_sources.ddm.poupanca.fetcher import (
    parse_matrix_only as poupanca_matrix,
    flatten_matrix_to_observations as poupanca_flatten,
)


def _hist_row(label: str, v: str, ytd: str, m12: str,
             label_tag: str = "td") -> str:
    open_tag = (f'<{label_tag} scope="row">{label}</{label_tag}>'
                if label_tag == "th" else f"<td>{label}</td>")
    return (f"<tr>{open_tag}<td>{v}</td><td>{ytd}</td>"
            f"<td>{m12}</td></tr>")


_HIST_HEAD = ("<thead><tr><th>Mês/Ano</th><th>Índice do mês (%)</th>"
              "<th>Acumulado no ano (%)</th>"
              "<th>Acumulado 12 meses (%)</th></tr></thead>")

_MONTHS_2026_DESC = [          # the real page's own order: newest first
    ("Nov/2026", "0,36", "4,47", "4,82"),
    ("Out/2026", "0,14", "4,10", "4,69"),
    ("Set/2026", "0,82", "3,95", "4,68"),
    ("Ago/2026", "-0,32", "3,10", "4,67"),
    ("Jul/2026", "0,07", "3,43", "4,66"),
    ("Jun/2026", "0,16", "3,36", "4,65"),
    ("Mai/2026", "0,58", "3,19", "4,64"),
    ("Abr/2026", "0,67", "2,60", "4,63"),
    ("Mar/2026", "0,88", "1,92", "4,62"),
    ("Fev/2026", "0,70", "1,03", "4,61"),
    ("Jan/2026", "0,33", "0,33", "4,60"),
]


# ── inflation: the user's zero-parse shapes ───────────────────────

def test_th_month_labels_parse():
    """[1.0.0.39] THE USER'S ZERO-PARSE VARIANT — the rows are
    month-shaped but the label rides <th scope="row"> (the redesign's
    own pattern). The old td-only walk read 0 rows off exactly this
    table; row_cells reads it whole."""
    html = ("<html><body><table>" + _HIST_HEAD + "<tbody>"
            + "".join(_hist_row(*r, label_tag="th")
                      for r in _MONTHS_2026_DESC)
            + "</tbody></table></body></html>")
    rows = parse_historical_table(html)
    assert len(rows) == 11, rows
    assert rows[0]["ref_date"] == "2026-01"
    assert rows[0]["month_value"] == 0.33
    assert rows[-1]["ref_date"] == "2026-11"
    assert rows[-1]["month_value"] == 0.36
    # a complete Jan→Nov chain keeps the site's own year acumulado
    assert rows[-1]["year_acumulado"] == 4.47


def test_the_historical_table_is_found_wherever_it_sits():
    """[1.0.0.39] THE SIGNATURE PICK — the old tables[1] assumption
    dies here: the historical table FIRST, the matrix second, and a
    one-column "Acumulado do ano" table between them (the shape this
    round's live reads caught). The most-month-rows signature finds
    the history wherever the layout put it."""
    hist = ("<table>" + _HIST_HEAD + "<tbody>"
            + "".join(_hist_row(*r) for r in _MONTHS_2026_DESC)
            + "</tbody></table>")
    ytd_col = ("<table><thead><tr><th>Acumulado do ano</th></tr></thead>"
               "<tbody><tr><td>4,47</td></tr>"
               "<tr><td>4,26</td></tr></tbody></table>")
    matrix = ("<table id=\"index-values\"><thead><tr><th></th>"
              + "".join(f"<th>{m}</th>" for m in
                        ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                         "Jul", "Ago", "Set", "Out", "Nov", "Dez"))
              + "<th>Ano</th></tr></thead><tbody>"
              "<tr><td>2026</td><td>0,33%</td><td>0,70%</td>"
              "<td>--</td></tr></tbody></table>")
    html = "<html><body>" + hist + ytd_col + matrix + "</body></html>"
    rows = parse_historical_table(html)
    assert len(rows) == 11, rows
    assert rows[-1]["ref_date"] == "2026-11"


def test_the_widened_month_labels_parse():
    """[1.0.0.39] THE LABEL WIDENING — "Novembro/2026" (full name),
    "11/2026" (MM/YYYY) and "2026-11" (ISO) all ride the redesigned
    pages; parse_mes_ano answers them all."""
    for label in ("Novembro/2026", "11/2026", "2026-11"):
        html = ("<html><body><table>" + _HIST_HEAD + "<tbody>"
                + _hist_row(label, "0,36", "4,47", "4,82")
                + "</tbody></table></body></html>")
        rows = parse_historical_table(html)
        assert len(rows) == 1 and rows[0]["ref_date"] == "2026-11", \
            (label, rows)


def test_zero_parse_names_the_table_count(capsys):
    """[1.0.0.39] THE SELF-EVIDENCING ZERO — nothing month-shaped on
    the page: the warning names how many tables were seen (the user's
    next paste answers the layout question by itself)."""
    html = ("<html><body><table><tbody><tr><td>x</td></tr></tbody>"
            "</table></body></html>")
    assert parse_historical_table(html) == []
    assert "1 <table> tags" in capsys.readouterr().err


# ── juros + poupanca: the matrix family's own shapes ──────────────

def _matrix_table(year_rows: str, anchor: bool = True) -> str:
    head = ("<thead><tr><th></th>"
            + "".join(f"<th>{m}</th>" for m in
                      ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                       "Jul", "Ago", "Set", "Out", "Nov", "Dez"))
            + "</tr></thead>")
    attr = ' id="index-values"' if anchor else ""
    return f"<table{attr}>{head}<tbody>{year_rows}</tbody></table>"


_TH_YEAR_ROWS = (
    '<tr><th scope="row">2026</th>'
    '<td class="right" data-value="12.85">12,85%</td>'
    '<td class="right" data-value="12.30">12,30%</td>'
    + "".join('<td class="right" data-value="12.00">12,00%</td>'
              for _ in range(9))
    + '<td class="right" data-value="12.40">12,40%</td></tr>'
    '<tr><th scope="row">2025</th>'
    '<td class="right" data-value="11.10">11,10%</td>'
    + "".join('<td class="right" data-value="11.20">11,20%</td>'
              for _ in range(11))
    + "</tr>"
)


@pytest.mark.parametrize("matrix_fn,flatten_fn", [
    (juros_matrix, juros_flatten),
    (poupanca_matrix, poupanca_flatten),
])
def test_th_year_labels_parse(matrix_fn, flatten_fn):
    """[1.0.0.39] THE USER'S ZERO-PARSE VARIANT, MATRIX HALF — the
    year label rides <th scope="row">; the old td-only walk found no
    year cell and the matrix came out EMPTY (every observation lost,
    both engines). row_cells_raw keeps the data-value attributes the
    values ride."""
    html = "<html><body>" + _matrix_table(_TH_YEAR_ROWS) + "</body></html>"
    out = matrix_fn(html)
    assert 2026 in out["matrix"] and 2025 in out["matrix"], out
    assert out["matrix"][2026]["Jan"] == 12.85
    obs = flatten_fn(out)
    assert obs, "the derived series must not be empty"
    assert obs[0]["ref_date"].startswith("2025-01")
    assert obs[-1]["ref_date"] == "2026-12"


@pytest.mark.parametrize("matrix_fn", [juros_matrix, poupanca_matrix])
def test_the_matrix_wins_over_a_first_nav_table(matrix_fn):
    """[1.0.0.39] THE SIGNATURE PICK — the id anchor is GONE (the
    redesign dropped it) and a nav table sits FIRST in the document.
    The old tables[0] pick read the nav table: zero years, zero rows,
    the "0 observações" error. The year-row signature finds the
    matrix wherever it sits."""
    nav = ("<table><thead><tr><th>Menu</th></tr></thead><tbody>"
           "<tr><td>IPCA</td></tr><tr><td>IGP-M</td></tr>"
           "</tbody></table>")
    html = "<html><body>" + nav + _matrix_table(
        _TH_YEAR_ROWS, anchor=False) + "</body></html>"
    out = matrix_fn(html)
    assert 2026 in out["matrix"], out
    assert out["matrix"][2026]["Jan"] == 12.85


@pytest.mark.parametrize("matrix_fn", [juros_matrix, poupanca_matrix])
def test_the_one_column_ytd_table_never_steals_the_pick(matrix_fn):
    """[1.0.0.39] The one-column "Acumulado do ano" variant this
    round's live reads caught: its rows are month labels, so it scores
    ZERO in the year-row signature — it can sit first, it still never
    becomes the matrix."""
    ytd_col = ("<table><thead><tr><th>Acumulado do ano</th></tr></thead>"
               "<tbody><tr><td>4,47</td></tr>"
               "<tr><td>4,26</td></tr></tbody></table>")
    html = "<html><body>" + ytd_col + _matrix_table(
        _TH_YEAR_ROWS, anchor=False) + "</body></html>"
    out = matrix_fn(html)
    assert 2026 in out["matrix"], out

"""tests/data_sources/ddm/test_fluxo_picker_shapes.py — [1.0.0.39]
THE HEADING-GUARDED TABLE PICKER's own pins.

The round's ground truth, three layouts in three days on the SAME url
(the user's own 1.0.0.38 machine report + this round's live reads):

  1. THE OLD ANCHORED SHAPE — <table class="normal-table" id="flow">,
     the layout every fixture before 1.0.0.38 assumed;
  2. THE USER'S ZERO-PARSE VARIANT — bare <table> tags, no class, no
     id, "2 <table> tags, none with date-shaped rows": the rows WERE
     date-shaped, but the [1.0.0.38] walk read <td> cells only and the
     date rode <th scope="row"> (the same redesign pattern that took
     focus's year into a <th scope="col">);
  3. THE DOUBLE-DATE-TABLE CHURN — the live page served "Variação
     diária" + "Acumulado no ano" one day and "Saldo por período" +
     "Histórico" the next: BOTH variants carry MORE THAN ONE table
     with date-shaped rows, and one of them is the YTD aggregate. A
     bare most-rows picker coin-flips between them (and can LOSE to
     the bigger YTD table): real numbers, wrong series, silent
     poisoning — fluxo_observations keyed by ref_date would carry the
     year-to-date AGGREGATE as if it were the day's flow.

Pinned here against the three real shapes:

  - the "Saldo por período" + "Histórico" page: Histórico's 3 date
    rows beat the summary table's 1 (most-rows-wins, ties keep
    document order);
  - THE POISONING GUARD — "Variação diária" (3 rows) vs "Acumulado no
    ano" (5 rows): the DAILY table wins although the YTD table is
    BIGGER; the picker reads the table's own title;
  - THE HONEST REFUSAL — a page whose ONLY date-shaped table is
    YTD-titled answers ZERO rows (an honest error verdict downstream,
    never poisoned rows);
  - <th scope="row"> date cells parse (row_cells — the user's
    zero-parse variant, reproduced);
  - the title reader: a table's own <caption> beats any heading; a
    heading between tables is read; prose (>60 chars) is not a title;
  - the zero-parse warning names every table it saw (heading + row
    count) so the next report carries its own evidence;
  - the anchored legacy shape still short-circuits before the picker.
"""
from __future__ import annotations

import pytest

from data_sources.ddm.fluxo.fetcher import (
    _table_title,
    parse_fluxo_table,
)


def _row(date: str, e: str = "-1.582,35", i: str = "1.029,81",
         pf: str = "42,36", inf: str = "519,49", o: str = "-9,31",
         date_tag: str = "td") -> str:
    """One 6-cell observation row; the date cell's tag is caller's
    choice (the redesign's <th scope="row"> shape vs the classic td)."""
    date_cell = (f'<{date_tag} scope="row">{date}</{date_tag}>'
                 if date_tag == "th"
                 else f"<td>{date}</td>")
    return (f"<tr>{date_cell}<td>{e}</td><td>{i}</td><td>{pf}</td>"
            f"<td>{inf}</td><td>{o}</td></tr>")


_HEAD_6 = ("<tr><th>Saldo por período</th><th>Estrangeiro</th>"
           "<th>Institucional</th><th>Pessoa física</th>"
           "<th>Inst. Financeira</th><th>Outros</th></tr>")


# ── shape 3a: today's live page — summary + historical ─────────────

_HTML_SALDO_E_HISTORICO = (
    "<html><body>"
    "<h2>Fluxo de investimento na B3</h2>"
    "<table>"
    "<thead>"
    + _HEAD_6 +
    "</thead><tbody>"
    + _row("21/12/2026", "-407,96", "172,50", "-17,91", "183,26",
           "70,12")
    + "<tr><td>Últimos 5 pregões</td><td>-1.869,62</td>"
      "<td>4.231,14</td><td>987,90</td><td>-3.869,60</td>"
      "<td>520,17</td></tr>"
    + "<tr><td>Últimos 30 pregões</td><td>-2.000,00</td>"
      "<td>4.000,00</td><td>900,00</td><td>-3.000,00</td>"
      "<td>500,00</td></tr>"
    + "</tbody></table>"
    "<h2>Histórico</h2>"
    "<table>"
    "<thead><tr><th>Data</th><th>Estrangeiro</th><th>Institucional</th>"
    "<th>Pessoa física</th><th>Inst. Financeira</th><th>Outros</th>"
    "</tr></thead><tbody>"
    + _row("21/12/2026", "-407,96", "172,50", "-17,91", "183,26",
           "70,12")
    + _row("18/12/2026", "2.556,44", "996,82", "451,57", "-4.187,22",
           "182,39")
    + _row("17/12/2026", "-1.000,00", "500,00", "100,00", "-800,00",
           "90,00")
    + "</tbody></table>"
    "</body></html>")


def test_the_historico_table_wins_over_the_summary():
    """[1.0.0.39] TODAY'S LIVE SHAPE: the page carries a summary table
    (ONE date row + period aggregates the date-guard correctly skips)
    and the "Histórico" table (three date rows) — the picker takes the
    most-rows candidate, and the period rows ("Últimos 5 pregões")
    never become observations."""
    rows = parse_fluxo_table(_HTML_SALDO_E_HISTORICO)
    assert len(rows) == 3, rows
    assert [r["ref_date"] for r in rows] == [
        "2026-12-21", "2026-12-18", "2026-12-17"]
    assert rows[0]["estrangeiro"] == -407.96
    assert rows[0]["institucional"] == 172.50


# ── shape 3b: the double-date-table churn, the poisoning guard ─────

def _titled_table(title: str, rows_html: str) -> str:
    return (f"<h2>{title}</h2><table><tbody>{rows_html}</tbody></table>")


_HTML_VARIACAO_E_ACUMULADO = (
    "<html><body>"
    + _titled_table(
        "Variação diária",
        _row("21/12/2026", "-407,96", "172,50", "-17,91", "183,26",
             "70,12")
        + _row("18/12/2026", "2.556,44", "996,82", "451,57",
               "-4.187,22", "182,39")
        + _row("17/12/2026", "-1.000,00", "500,00", "100,00",
               "-800,00", "90,00"))
    + _titled_table(
        "Acumulado no ano",
        _row("21/12/2026", "-52.000,00", "31.000,00", "8.000,00",
             "-12.000,00", "9.000,00")
        + _row("18/12/2026", "-51.500,00", "30.800,00", "8.100,00",
             "-12.200,00", "8.900,00")
        + _row("17/12/2026", "-54.000,00", "29.900,00", "7.650,00",
               "-11.800,00", "8.720,00")
        + _row("16/12/2026", "-55.100,00", "29.500,00", "7.400,00",
               "-11.300,00", "8.400,00")
        + _row("15/12/2026", "-56.200,00", "29.100,00", "7.200,00",
               "-10.900,00", "8.100,00"))
    + "</body></html>")


def test_the_ytd_table_never_wins_even_when_bigger():
    """[1.0.0.39] THE POISONING GUARD — both tables carry date-shaped
    rows and the YTD one is BIGGER (5 vs 3): the bare [1.0.0.38]
    most-rows picker would store the year-to-date AGGREGATE as the
    day's flow (real numbers, wrong series, keyed by ref_date so the
    poison is invisible downstream). The title-guarded picker refuses
    the "Acumulado no ano" table and answers the DAILY rows."""
    rows = parse_fluxo_table(_HTML_VARIACAO_E_ACUMULADO)
    assert len(rows) == 3, rows
    # the daily values, NOT the YTD aggregates
    assert rows[0]["estrangeiro"] == -407.96
    assert rows[1]["estrangeiro"] == 2556.44
    assert rows[2]["estrangeiro"] == -1000.00


def test_a_ytd_only_page_is_an_honest_zero(capsys):
    """[1.0.0.39] THE HONEST REFUSAL — a page whose ONLY date-shaped
    table is the YTD aggregate answers ZERO rows (the sync's zero-parse
    error verdict names it): poisoned rows are not a fallback, and the
    warning says WHY it refused."""
    html = ("<html><body>" + _titled_table(
        "Acumulado no ano", _row("21/12/2026") + _row("18/12/2026"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert rows == []
    err = capsys.readouterr().err
    assert "acumulado" in err.lower()
    assert "refused" in err.lower() or "aggregates" in err.lower()


# ── shape 2: the user's zero-parse variant — th dates ─────────────

def test_th_date_cells_parse():
    """[1.0.0.39] THE USER'S ZERO-PARSE VARIANT REPRODUCED — the page
    downloads fine, the rows are date-shaped, but the date rides
    <th scope="row"> (the [1.0.0.38] td-only walk read ZERO rows off
    exactly this shape). row_cells reads td AND th; the thead's own
    <th>Data</th> header row still skips on the label guard."""
    html = ("<html><body><table><thead>"
            "<tr><th>Data</th><th>Estrangeiro</th><th>Institucional</th>"
            "<th>Pessoa física</th><th>Inst. Financeira</th>"
            "<th>Outros</th></tr></thead><tbody>"
            + _row("21/12/2026", date_tag="th")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39", date_tag="th")
            + "</tbody></table></body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["ref_date"] == "2026-12-21"
    assert rows[0]["estrangeiro"] == -1582.35
    assert rows[1]["institucional"] == 996.82


# ── the title reader's own contracts ──────────────────────────────

def test_the_caption_beats_any_heading():
    """A table's own <caption> is structurally its title — it wins
    over whatever heading element precedes the table (an "Acumulado no
    ano" caption on a table under an unrelated h2 still marks the
    table YTD)."""
    html = ("<html><body><h2>Fluxo de investimento</h2>"
            "<table><caption>Acumulado no ano</caption><tbody>"
            + _row("21/12/2026") + "</tbody></table>"
            "</body></html>")
    assert parse_fluxo_table(html) == []


def test_prose_between_tables_is_not_a_title():
    """[1.0.0.39] >60 chars of prose between tables is not a label —
    an intro sentence that happens to contain the word "acumulado"
    cannot disqualify the good daily table under it (the guard is
    title-shaped, not keyword-anywhere)."""
    prose = ("<p>O fluxo acumulado de investimento na B3 reflete o "
             "saldo por período de cada investidor institucional e "
             "pessoa física ao longo do ano inteiro.</p>")
    html = ("<html><body>" + prose + "<table><tbody>"
            + _row("21/12/2026") + _row("18/12/2026")
            + "</tbody></table></body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows


def test_the_title_reader_reads_between_tables():
    """The nearest SHORT heading between the previous table and this
    one is the title; the LAST one wins (nearest to the table)."""
    html = ("<h2>Fluxo de investimento na B3</h2>texto solto"
            "<h3>Histórico</h3><table><tbody></tbody></table>")
    assert _table_title(html, html.index("<table"), 0) == "Histórico"


# ── the diagnostics ───────────────────────────────────────────────

def test_the_zero_parse_warning_names_every_table(capsys):
    """[1.0.0.39] THE SELF-EVIDENCING WARNING — nothing date-shaped
    anywhere: the warning names every table the page carried (title +
    row count) so the user's next paste answers the layout question by
    itself."""
    html = ("<html><body><h2>Sobre o fluxo</h2>"
            "<table><tbody><tr><td>x</td><td>1</td></tr></tbody></table>"
            "<h2>Notas</h2>"
            "<table><tbody><tr><td>y</td><td>2</td></tr></tbody></table>"
            "</body></html>")
    assert parse_fluxo_table(html) == []
    err = capsys.readouterr().err
    assert "Sobre o fluxo=0" in err
    assert "Notas=0" in err
    assert "layout mudou" in err


def test_the_anchored_legacy_shape_short_circuits():
    """[1.0.0.38 REGRESSION] The historical anchored shape
    (class="normal-table") still parses without ever reaching the
    picker — a nav table with MORE date rows cannot beat the anchored
    fluxo table (the anchor is the strongest signal there is)."""
    html = ("<html><body>"
            "<table><tbody>"
            + _row("20/12/2026") + _row("19/12/2026")
            + _row("16/12/2026") + _row("15/12/2026")
            + "</tbody></table>"
            '<table class="normal-table" id="flow"><tbody>'
            + _row("21/12/2026")
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["ref_date"] == "2026-12-21"


# ── [1.0.0.40] THE ADVERSARIAL BATTERY ─────────────────────────────
# (z.ai's fluxo_picker_repro + deepseek P2-1/P2-3, both RUN against
# the 1.0.0.39 picker — every case below LOST then; the class-ranked
# picker answers each one, pinned here so the next churn finds them).

def _month_end_rows(n: int = 10) -> str:
    """A realistic UNTITLED aggregate: 10 rows keyed by month-end
    dates (the spacing is the structural tell — sparse, never
    consecutive business days)."""
    dates = ["31/12/2026", "30/11/2026", "31/10/2026", "30/09/2026",
             "31/08/2026", "31/07/2026", "30/06/2026", "31/05/2026",
             "30/04/2026", "31/03/2026"]
    return "".join(_row(d) for d in dates[:n])


def test_B_untitled_aggregate_never_beats_the_daily_table():
    """[1.0.0.40] z.ai's B repro: an UNTITLED 10-row aggregate vs an
    UNTITLED 2-row daily table — the 1.0.0.39 most-rows race picked
    the AGGREGATE (first ref 2026-11-01, real numbers, wrong series).
    The dense-dates class floor answers it: the 2-row daily table is
    class 3 (dense), the 10-row aggregate class 4 (sparse month-ends),
    and class 3 always wins regardless of row count."""
    html = ("<html><body>"
            "<table><tbody>" + _month_end_rows(10) + "</tbody></table>"
            "<table><tbody>"
            + _row("21/12/2026") + _row("18/12/2026")
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert [r["ref_date"] for r in rows] == ["2026-12-21", "2026-12-18"]


def test_C_saldo_titled_table_never_beats_a_daily_title():
    """[1.0.0.40] z.ai's C repro: "Saldo da conta por dia" (10 rows,
    DAILY dates) vs "Variação diária" (2 rows) — the SALDO table won on
    count under 1.0.0.39 (its title carried no "acumulado"). Now the
    saldo vocabulary is aggregate and the positive daily title is
    class 1: the 2-row daily table wins."""
    html = ("<html><body>"
            "<h2>Saldo da conta por dia</h2><table><tbody>"
            + "".join(_row(d) for d in
                      ["21/12/2026", "18/12/2026", "17/12/2026",
                       "16/12/2026", "15/12/2026", "14/12/2026",
                       "11/12/2026", "10/12/2026", "09/12/2026",
                       "08/12/2026"])
            + "</tbody></table>"
            "<h2>Variação diária</h2><table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39")
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["estrangeiro"] == -407.96
    assert rows[1]["estrangeiro"] == 2556.44


def test_D_a_good_daily_table_is_not_refused_by_its_own_title():
    """[1.0.0.40] z.ai's D repro: a single daily table titled "Fluxo
    diário e acumulado — variação" answered an HONEST 0 under 1.0.0.39
    — the blacklist saw "acumulado" and refused a perfectly parseable
    DAILY table. The two-sided read answers it: mixed title, the
    positive side wins, class 2, the table is the pick."""
    html = ("<html><body><h2>Fluxo diário e acumulado — variação</h2>"
            "<table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39")
            + "</tbody></table></body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["ref_date"] == "2026-12-21"


def test_E_a_shared_heading_no_longer_poisons_the_daily_table():
    """[1.0.0.40] z.ai's E repro: ONE section heading ("…variação
    diária e acumulado no ano") precedes TWO tables — under 1.0.0.39
    the heading titled BOTH tables, refused the (dense, daily) first
    one and let an untitled second win. The mixed title is class 2
    now; the untitled competitor ranks 3/4 — the daily table under
    the shared heading wins."""
    html = ("<html><body>"
            "<h2>Fluxo — variação diária e acumulado no ano</h2>"
            "<table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39")
            + "</tbody></table>"
            "<table><tbody>" + _month_end_rows(10) + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_deepseek_the_feminine_acumulada_is_refused_too():
    """[1.0.0.40] deepseek P2-1: PT-BR titles are commonly feminine —
    "Variação acumulada" carried 30 date rows past the 1.0.0.39
    masculine-only "acumulado" blacklist and poisoned the series as
    the most-rows pick. acumulad[oa] closes it."""
    html = ("<html><body>"
            + _titled_table("Variação acumulada",
                            _month_end_rows(10))
            + _titled_table(
                "Variação diária",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12")
                + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                       "-4.187,22", "182,39"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_deepseek_a_div_titled_ytd_table_is_read():
    """[1.0.0.40] deepseek P2-3: the 1.0.0.39 title scan ignored
    div/span/p/li — a redesign that renders the label as
    <div class="table-title">Acumulado no ano</div> untitled its table
    and the guard went blind. The scan element set now matches
    focus's (the redesign already moved a year into a <th>)."""
    html = ("<html><body>"
            '<div class="table-title">Acumulado no ano</div>'
            "<table><tbody>" + _month_end_rows(10) + "</tbody></table>"
            + _titled_table(
                "Variação diária",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["ref_date"] == "2026-12-21"


# ── [1.0.0.41] THE 1.0.0.41 REVIEW BATTERY ──────────────────────────
# (claude 1's pre-ship check on the 40 rule + openai's anchored P1 +
# deepseek P2-2/P2-3 + z.ai P3-1 — each lost under 1.0.0.40.)

def test_claude1_a_variation_aggregate_never_wins_the_mixed_title():
    """[1.0.0.41] "Variação acumulada no ano" carried the POSITIVE
    word "variação" under 1.0.0.40 — a mixed title with the positive
    side winning — so the 20-row aggregate beat the 5-row "Fluxo
    diário". Only DIÁRIO is positive now (claude 1's rule), and the
    aggregate vocabulary grew anual/mensal/semanal: the aggregate is
    refused, the daily table wins."""
    html = ("<html><body>"
            + _titled_table(
                "Variação acumulada no ano",
                _row("21/12/2026", "-52.000,00", "31.000,00",
                     "8.000,00", "-12.000,00", "9.000,00")
                + _row("18/12/2026", "-51.500,00", "30.800,00",
                       "8.100,00", "-12.200,00", "8.900,00")
                + _row("17/12/2026", "-54.000,00", "29.900,00",
                       "7.650,00", "-11.800,00", "8.720,00"))
            + _titled_table(
                "Fluxo diário",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_claude1_historico_anual_is_refused():
    """[1.0.0.41] "Histórico anual" was positive under 1.0.0.40
    ("histórico") — it beat a real table titled "Movimentação por
    investidor". "anual" rides the aggregate side now and the REAL
    table (untitled-neutral, dense daily dates) wins by class."""
    html = ("<html><body>"
            + _titled_table(
                "Histórico anual",
                _month_end_rows(10))
            + _titled_table(
                "Movimentação por investidor",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12")
                + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                       "-4.187,22", "182,39"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_zai_a_weekly_table_never_passes_as_daily():
    """[1.0.0.41] z.ai P3-1: "Variação semanal" (51 rows, 7-day
    spacing) beat "Variação diária" (3 rows) under 1.0.0.40 — the
    10-day gap let 7-day spacing pass as dense. The gap is 6 now
    (the worst real daily closure ≈ 6 calendar days), and "semanal"
    rides the aggregate vocabulary — the weekly table is refused and
    the DAILY one wins."""
    weekly = "".join(_row(d) for d in
                     ["21/12/2026", "14/12/2026", "07/12/2026",
                      "30/11/2026", "23/11/2026"])       # 7-day steps
    html = ("<html><body>"
            + _titled_table("Variação semanal", weekly)
            + _titled_table(
                "Variação diária",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["ref_date"] == "2026-12-21"


def test_openai_the_anchored_aggregate_is_refused():
    """[1.0.0.41] openai's P1 on 1.0.0.39 (still true through
    1.0.0.40): an aggregate table keeping the legacy
    class="normal-table" id="flow" anchor bypassed the title guard
    entirely — openai RAN the repro. The anchored path joins the
    picker now: the anchored AGGREGATE is skipped and an unanchored
    daily table on the same page wins."""
    html = ("<html><body>"
            "<h3>Acumulado no ano</h3>"
            '<table class="normal-table" id="flow"><tbody>'
            + _row("19/12/2026", "-52.000,00", "31.000,00", "8.000,00",
                   "-12.000,00", "9.000,00")
            + "</tbody></table>"
            + _titled_table(
                "Variação diária",
                _row("21/12/2026", "-407,96", "172,50", "-17,91",
                     "183,26", "70,12"))
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_deepseek_a_caption_never_bleeds_from_the_next_table():
    """[1.0.0.41] deepseek P2-2: _table_title's caption lookup read
    4000 chars PAST the table start — a captionless table could
    inherit the NEXT table's caption (a daily table refused by an
    "Acumulado no ano" caption it did not carry). The lookup is
    bounded to the table's own block."""
    html = ("<html><body>"
            # a captionless DAILY table, then a captioned aggregate
            "<table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39")
            + "</tbody></table>"
            "<table><caption>Acumulado no ano</caption><tbody>"
            + _month_end_rows(10)
            + "</tbody></table>"
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert rows[0]["estrangeiro"] == -407.96


def test_deepseek_a_single_date_daily_table_is_dense():
    """[1.0.0.41] deepseek P2-3: a ONE-row daily table fell to class 4
    (not dense) and lost to any bigger sparse aggregate. A single
    distinct date is a daily table."""
    html = ("<html><body>"
            "<table><tbody>" + _month_end_rows(10) + "</tbody></table>"
            "<table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + "</tbody></table>"
            + "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["ref_date"] == "2026-12-21"


# ── [1.0.0.42] z.ai's P2-5 three poison doors + openai's caption
#    inheritance — the density signal ranks but never refuses on 41 ──

def test_zai_an_untitled_month_end_only_page_is_an_honest_zero(capsys):
    """[1.0.0.42] z.ai's P2-5 door 1 (RAN on 41): an UNTITLED
    month-end aggregate as the ONLY candidate served 10 poisoned rows
    — the density signal ranked it class 4 but `best_class < 5` still
    PICKED it. Class 4 alone is the honest 0 now."""
    html = ("<html><body>"
            "<table><tbody>" + _month_end_rows(10) + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert rows == [], rows
    out = capsys.readouterr().err
    assert "no daily fluxo table" in out


def test_zai_the_vocabulary_dodging_weekly_title_is_refused(capsys):
    """[1.0.0.42] z.ai's P2-5 door 2 (RAN on 41): "Fluxo por semana"
    dodges both vocabularies ("di[áa]ri" and "semanal" — no -l
    suffix), so the 41 title guard never fired; the 7-day spacing is
    sparse at the 6-day bound, and class-4-alone is the honest 0."""
    weekly = "".join(_row(d) for d in
                     ["21/12/2026", "14/12/2026", "07/12/2026",
                      "30/11/2026", "23/11/2026", "16/11/2026"])
    html = ("<html><body>" + _titled_table(
        "Fluxo por semana", weekly) + "</body></html>")
    rows = parse_fluxo_table(html)
    assert rows == [], rows
    out = capsys.readouterr().err
    assert "no daily fluxo table" in out


def test_zai_an_untitled_anchored_aggregate_is_refused(capsys):
    """[1.0.0.42] z.ai's P2-5 door 3 (RAN on 41): an UNTITLED
    month-end table keeping the legacy class="normal-table" anchor —
    the 41 anchored guard refused only class 5, so class 4 rode the
    anchor. The anchored table now needs class ≤ 3."""
    html = ("<html><body>"
            '<table class="normal-table" id="flow"><tbody>'
            + _month_end_rows(10)
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert rows == [], rows
    out = capsys.readouterr().err
    assert "no daily fluxo table" in out


def test_zai_a_media_diaria_monthly_table_is_demoted():
    """[1.0.0.42] z.ai's P2-5 tail (RAN on 41): "Média diária" — a
    monthly table wearing the daily vocabulary — won class 1 over a
    real daily table. The title is CORROBORATED by the dates now: a
    sparse class-1/2 candidate demotes to class 4 and any real class
    3 wins; alone it is the honest 0."""
    monthly = "".join(_row(d) for d in
                      ["21/12/2026", "30/11/2026", "31/10/2026",
                       "30/09/2026"])
    html = ("<html><body>"
            + _titled_table("Média diária", monthly)
            + "<table><tbody>"
            + _row("21/12/2026", "-407,96", "172,50", "-17,91",
                   "183,26", "70,12")
            + _row("18/12/2026", "2.556,44", "996,82", "451,57",
                   "-4.187,22", "182,39")
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 2, rows
    assert [r["ref_date"] for r in rows] == ["2026-12-21", "2026-12-18"]
    assert rows[0]["estrangeiro"] == -407.96


def test_openai_a_previous_caption_never_promotes_the_anchored_table():
    """[1.0.0.42] openai's P1 (RAN its isolated repro on 41): the
    anchored path passed prev_table_end=0, so the heading scan read
    the WHOLE page prefix — a PRECEDING table's <caption> rode in as
    the anchored table's title. Here the preceding table wears the
    daily caption over month-end rows (the adversarial bait), and the
    anchored table is the same aggregate the 41 shape poisoned: with
    the inherited caption the anchor won class 1 and served the
    month-ends. The region now starts at the previous table's end —
    the anchored aggregate is untitled, class 4, refused."""
    html = ("<html><body>"
            "<table><caption>Variação diária</caption><tbody>"
            + _month_end_rows(10)
            + "</tbody></table>"
            '<table class="normal-table" id="flow"><tbody>'
            + _month_end_rows(10)
            + "</tbody></table>"
            "</body></html>")
    rows = parse_fluxo_table(html)
    assert rows == [], rows

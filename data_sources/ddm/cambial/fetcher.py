"""data_sources/ddm/cambial/fetcher.py -- HTTP fetcher + HTML parser
for DDM Fluxo Cambial.

[1.0.0.40] The /fluxo-cambial page carries FOUR tables with the SAME
column shape (Período | Total | Comercial | Financeiro) — the
summary + the three Histórico tabs. The parser never reads a class,
an id or a tab: it walks EVERY <table> (the shared `table_blocks`)
and classifies each by its FIRST data row's own label shape:

  "18/12/2026"                     → the summary (bare date first)
  "14/12 a 18/12/2026"             → the weekly histórico
  "Dezembro de 2026"               → the monthly histórico
  "2026" / "2008 (desde 01/09/…)"  → the yearly histórico

Values are PT-BR thousands ("−2.842" = -2842 US$ mi) — parse_br_number
at the boundary. NO local database writes (sync_engine stores).

The page's own "Dados até dd/mm/yyyy" stamp answers last_date (the
sync_state stamp + the summary's `hoje` anchor); when the stamp is
missing the summary's bare-date row carries it.
"""

from __future__ import annotations

import re

from data_sources.ddm._base.fetcher_base import BROWSER_HEADERS, BaseDDMFetcher
from data_sources.ddm._parsers import (
    parse_br_date_iso,
    parse_br_number,
    parse_mes_ano,
    row_cells,
    strip_html,
    table_blocks,
    year_in_text,
)
from data_sources.ddm.cambial.catalog import cambial_url


class _Fetcher(BaseDDMFetcher):
    """Cambial-specific fetcher config (SOURCE_NAME for log prefix)."""

    SOURCE_NAME = "cambial"


# "14/12 a 18/12/2026" — the weekly range label (start carries no
# year; the END's year owns both unless the range crosses New Year).
_WEEK_RANGE_RE = re.compile(
    r"^(\d{1,2})/(\d{1,2})\s*a\s*(\d{1,2})/(\d{1,2})/(\d{4})$")
# "Semana de 14/12 a 18/12/2026" — the summary's own week row.
_SEMANA_DE_RE = re.compile(
    r"sem(?:ana)?\s*d[eo]\s*"
    r"(\d{1,2})/(\d{1,2})\s*a\s*(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
_DADOS_ATE_RE = re.compile(r"dados\s*at[ée]\s*(\d{1,2}/\d{1,2}/\d{4})", re.I)

# the summary table's five rows, in the order the page serves them
_SUMMARY_KEYS = ("hoje", "semana", "mes", "ano", "doze_meses")


def _week_range(label: str) -> tuple[str, str] | None:
    """("14/12 a 18/12/2026") → ("2026-12-14", "2026-12-18").

    The start's year is the END's year, minus one when the range
    crosses a New Year (28/12 a 02/01/2027 → start 2026-12-28)."""
    m = _WEEK_RANGE_RE.match(label.strip())
    if not m:
        return None
    d1, mo1, d2, mo2, y2 = (int(g) for g in m.groups())
    y1 = y2 - 1 if mo1 > mo2 else y2
    try:
        import calendar
        if not (1 <= mo1 <= 12 and 1 <= mo2 <= 12):
            return None
        for d, mo, y in ((d1, mo1, y1), (d2, mo2, y2)):
            if not 1 <= d <= calendar.monthrange(y, mo)[1]:
                return None
    except ValueError:
        return None
    return (f"{y1:04d}-{mo1:02d}-{d1:02d}", f"{y2:04d}-{mo2:02d}-{d2:02d}")


def _table_rows(table_html: str) -> list[list[str]]:
    """The table's data rows as cleaned cell lists (td AND th — the
    redesign's <th scope="row"> label cells are cells).

    [1.0.0.41] z.ai P2-2: a tbody-LESS table rides its header as the
    first bare <tr> — the shared first_data_row strips the header
    vocabulary before _classify ever reads a label (the 1.0.0.40
    shape dropped the whole weekly histórico with a green "ok"
    face: sync "ok", 4 rows, weekly scope 0, no zero-parse, no
    dump)."""
    from data_sources.ddm._parsers import first_data_row
    body = re.search(r"<tbody[^>]*>([\s\S]*?)</tbody>", table_html)
    src = body.group(1) if body else table_html
    rows: list[list[str]] = []
    for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", src):
        cells = row_cells(tr.group(1))
        if len(cells) >= 4:
            rows.append(cells[:4])
    return first_data_row(rows)


def _classify(rows: list[list[str]]) -> str:
    """A table's grain, read off its FIRST data row's own label.

    Returns 'resumo' | 'semana' | 'mes' | 'ano' | '' (nothing this
    family knows — a nav table, ignored)."""
    if not rows:
        return ""
    label = (rows[0][0] or "").strip()
    if not label:
        return ""
    if _WEEK_RANGE_RE.match(label):
        return "semana"
    if parse_br_date_iso(label):
        # a bare date first = the summary table (the histórico tables
        # never lead with one)
        return "resumo"
    if parse_mes_ano(label):
        return "mes"
    # [1.0.0.41] z.ai P3-3: a REORDERED summary table (the page
    # serving "Ano de 2026" first) classified '' and the whole
    # summary silently dropped — _classify consults _summary_key
    # before giving up (the five summary labels are shapes too).
    if _summary_key(label):
        return "resumo"
    y = year_in_text(label)
    if y and not parse_mes_ano(label):
        # "2026" or "2008 (desde 01/09/2008)" — a year, not a month
        if re.match(r"^\d{4}\b", label):
            return "ano"
    if label.lower().startswith(("últimos", "ultimos")):
        return "resumo"
    return ""


def parse_cambial_page(html: str) -> dict:
    """Parse the whole /fluxo-cambial page.

    Returns {"summary": {period_key: row}, "observations":
    [{"scope", "ref", "period_label", "period_start", "period_end",
      "total", "comercial", "financeiro"}, …], "last_date": ISO}.

    The summary's row keys: hoje · semana · mes · ano · doze_meses
    (each {label, ref_date, total, comercial, financeiro}).
    """
    out: dict = {"summary": {}, "observations": [], "last_date": ""}
    if not html:
        return out

    # the page's own data stamp answers last_date ("Dados até 18/12/2026")
    m = _DADOS_ATE_RE.search(strip_html(html))
    if m:
        out["last_date"] = parse_br_date_iso(m.group(1))

    for table_html in table_blocks(html):
        rows = _table_rows(table_html)
        grain = _classify(rows)
        if not grain:
            continue
        if grain == "resumo":
            for cells in rows:
                label = (cells[0] or "").strip()
                key = _summary_key(label)
                if not key:
                    continue
                ref = ""
                if key == "hoje":
                    ref = parse_br_date_iso(label) or ""
                elif key == "semana":
                    rng = _summary_week_range(label)
                    ref = (rng or ("", ""))[1]
                elif key == "mes":
                    ref = parse_mes_ano(label) or ""
                elif key == "ano":
                    ref = str(year_in_text(label) or "")
                out["summary"][key] = {
                    "label": label, "ref_date": ref,
                    "total": parse_br_number(cells[1]),
                    "comercial": parse_br_number(cells[2]),
                    "financeiro": parse_br_number(cells[3]),
                }
            continue
        # the three histórico grains — every row, keyed by grain
        for cells in rows:
            label = (cells[0] or "").strip()
            if not label:
                continue
            if grain == "semana":
                rng = _week_range(label)
                if not rng:
                    continue
                ref, end = rng
            elif grain == "mes":
                ref = parse_mes_ano(label)
                if not ref:
                    continue
                end = ""
            else:                       # ano
                y = year_in_text(label)
                if not y or not re.match(r"^\d{4}\b", label):
                    continue
                ref, end = str(y), ""
            out["observations"].append({
                "scope": grain, "ref": ref, "period_label": label,
                "period_start": ref if grain == "semana" else "",
                "period_end": end,
                "total": parse_br_number(cells[1]),
                "comercial": parse_br_number(cells[2]),
                "financeiro": parse_br_number(cells[3]),
            })

    # last_date fallback: the summary's own `hoje` row
    if not out["last_date"]:
        hoje = out["summary"].get("hoje") or {}
        out["last_date"] = hoje.get("ref_date") or ""
    return out


def _summary_week_range(label: str) -> tuple[str, str] | None:
    """("Semana de 14/12 a 18/12/2026") → the week's range — the
    SAME day/month validation its _week_range twin always had (z.ai
    P3-5: a malformed label used to answer a garbage ref)."""
    m = _SEMANA_DE_RE.search(label or "")
    if not m:
        return None
    d1, mo1, d2, mo2, y2 = (int(g) for g in m.groups())
    y1 = y2 - 1 if mo1 > mo2 else y2
    import calendar
    if not (1 <= mo1 <= 12 and 1 <= mo2 <= 12 and 1900 <= y2 <= 2100):
        return None
    for d, mo, y in ((d1, mo1, y1), (d2, mo2, y2)):
        if not 1 <= d <= calendar.monthrange(y, mo)[1]:
            return None
    return (f"{y1:04d}-{mo1:02d}-{d1:02d}", f"{y2:04d}-{mo2:02d}-{d2:02d}")


def _summary_key(label: str) -> str:
    """The summary row's period key ('' when the row is not one of
    the five the table owns)."""
    text = (label or "").strip().lower()
    if not text:
        return ""
    if parse_br_date_iso(label or ""):
        return "hoje"
    if text.startswith(("semana", "sem de")):
        return "semana"
    if parse_mes_ano(label or ""):
        return "mes"
    if text.startswith("ano"):
        return "ano"
    # [1.0.0.42] z.ai's P3-5 (repro'd on 41): ANY "Últimos N" row
    # hijacked doze_meses — "Últimos 30 dias" won the twelve-month
    # seat. The row must carry its own number (or its name)
    if text.startswith(("últimos", "ultimos")):
        # [1.0.0.43] openai's P2 + z.ai's residual, ONE rule: the
        # twelve-month seat demands the number AND the unit together —
        # "Últimos 12 dias" and "Últimos 120 dias" both contain
        # "12" but are not months, and "Últimos doze meses" (the
        # spelled form z.ai found on the real page) carries no digit
        # at all. Hyphens normalize to spaces so "12-meses" reads
        # the same.
        t = " ".join(text.replace("-", " ").split())
        if "12 meses" in t or "doze meses" in t:
            return "doze_meses"
        return ""
    if text.startswith("doze") or "doze meses" in text:
        return "doze_meses"
    return ""


def fetch_cambial_page(force: bool = False) -> dict:
    """Fetch the HTML page for /fluxo-cambial.

    Returns: {"status": "ok", "html": <str>, "synced_at": <iso>}
    On error: {"status": "error", "error": <str>}

    Rides BROWSER_HEADERS (the full Chrome shape minus Accept-Encoding
    — the same set every DDM fetcher but focus wears since 1.0.0.39).
    """
    return _Fetcher.fetch_page(
        url=cambial_url(),
        cache_key="page:cambial",
        headers=BROWSER_HEADERS,
        slug=None,
        force=force,
    )


def clear_cache():
    """Clear the in-memory cache (thread-safe)."""
    _Fetcher.clear_cache()

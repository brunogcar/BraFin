"""data_sources/ddm/inflation/fetcher.py -- HTTP fetcher + HTML parser for DDM.

Handles:
  - HTTP GET to www.dadosdemercado.com.br/indices/{slug} (no auth, no JS)
  - Server-rendered HTML response cached 5 min (per slug, thread-safe Lock)
  - Regex-based parser (no BeautifulSoup dependency):
      * parse_historical_table(html) -- DESC monthly rows -> ascending obs list
      * parse_monthly_matrix(html)   -- year x month matrix dict
  - Boundary normalizations:
      * "Jul/2026" -> "2026-07"  (ref_date)
      * "0,41"     -> 0.41       (Brazilian comma decimal)
      * "--"       -> None       (missing values)

NO local database writes - this module only fetches + parses.
sync_engine.py stores parsed observations to inflation.db.

[Phase 3, Commit 1] Refactored to inherit from `data_sources/ddm/_base/`
(BaseDDMFetcher). The shared _cache / _cache_lock / _concurrency_semaphore
scaffold + the cache-lookup + httpx.get + cache-write pattern now lives
in _base/fetcher_base.py; this module keeps only the parser functions
(which are NOT shared) + a thin fetch_index_page() wrapper.
"""

from __future__ import annotations

import re

from data_sources.ddm._base.fetcher_base import BROWSER_HEADERS, BaseDDMFetcher
from data_sources.ddm._parsers import (
    parse_br_number,
    parse_mes_ano,
    row_cells,
    row_cells_raw,
    strip_html,
    table_blocks,
)
from data_sources.ddm.inflation.catalog import index_url


class _Fetcher(BaseDDMFetcher):
    """Inflation-specific fetcher config (SOURCE_NAME for log/error prefix)."""

    SOURCE_NAME = "inflation"


# Re-export the parser helpers (imported from _parsers.py) in this module's
# namespace so existing tests `from data_sources.ddm.inflation.fetcher
# import parse_br_number, parse_mes_ano` keep working.
__all__ = [
    "parse_br_number",
    "parse_mes_ano",
    "strip_html",
    "_parse_data_value",
    "parse_historical_table",
    "parse_monthly_matrix",
    "fetch_index_page",
    "clear_cache",
]


def _parse_data_value(td: str) -> float | None:
    """Extract the data-value attribute from a <td data-value="..."> cell.

    DDM matrix cells look like: <td class="right" data-value="0.41">0,41%</td>
    The data-value attribute is the canonical numeric form (dot decimal).
    Falls back to parsing the cell text if the attribute is missing.
    """
    if not td:
        return None
    m = re.search(r'data-value="([^"]+)"', td)
    if m:
        val = m.group(1).strip()
        if val == "--" or val == "":
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
    # Fallback: strip HTML + parse the cell text.
    text = re.sub(r"<[^>]+>", "", td).strip()
    text = text.replace("%", "").strip()
    return parse_br_number(text)


def parse_historical_table(html: str) -> list[dict]:
    """Parse the historical monthly table ("Dados históricos").

    DDM index pages have carried, across the redesign churn:
      1. Monthly matrix (id="index-values") - year x month grid
      2. Historical monthly - DESC rows with columns: Mes/Ano |
         Indice do mes (%) | Acumulado no ano (%) | Acumulado 12 meses (%)

    Returns a list of dicts sorted ASCENDING by ref_date:
      [{"ref_date": "2026-07", "month_value": 0.41,
        "year_acumulado": 3.12, "acumulado_12m": 5.88}, ...]

    [1.0.0.39] THE SIGNATURE PICK (the user's own machine: every
    /indices/* page answered "página baixada porém o parser respondeu
    0 observações" under the redesign). The old tables[1] positional
    pick assumed the matrix comes first and the history second — a
    layout that inserts, removes, or reorders tables (this round's
    live reads saw an extra one-column "Acumulado do ano" variant)
    grabs the WRONG table and the row guards silently drop
    everything. The parser now scores EVERY table by its own
    signature — rows whose first cell parses as a Mon/YYYY month
    label (parse_mes_ano: "Nov/2026", "Novembro/2026", "11/2026",
    "2026-11" alike) — and the table with the MOST month rows wins,
    wherever the layout put it. The row walk reads cells td AND th
    (row_cells — the redesign's <th scope="row"> month label is the
    exact shape that zeroed the td-only walk on the user's pages).
    """
    if not html:
        return []
    blocks = table_blocks(html)
    if not blocks:
        # [W2 fix] No tables at all — HTML layout may have changed.
        import sys
        print(f"[ddm.inflation WARNING] no <table> on the page — HTML "
              f"layout may have changed", file=sys.stderr, flush=True)
        return []
    # [1.0.0.39] signature pick — most Mon/YYYY rows wins.
    walked = [_historical_rows(b) for b in blocks]
    best = max(walked, key=len)
    if not best:
        import sys
        seen = len(blocks)
        print(f"[ddm.inflation WARNING] {seen} <table> tags on the "
              f"page, none with Mon/YYYY-shaped rows — layout mudou?",
              file=sys.stderr, flush=True)
        return []
    rows = best

    # DDM rows are DESC (Jul/2026, Jun/2026, ...) - reverse to ASC.
    rows.reverse()

    # [v2.0.9] YTD-CONTINUITY (the external review round's finding —
    # the SITE's acumulados bridge gaps): DDM computes year_acumulado
    # and acumulado_12m on its own table, but a month missing from
    # the parse (a scrape gap mid-year) makes the shipped year-to-date
    # a BRIDGED number that still looks complete. The fetcher now
    # validates what it parsed: a year whose months (up to each row)
    # are not CONSECUTIVE calendar months carries year_acumulado=None
    # (absence, not a wrong number); an acumulado_12m whose 12-window
    # does not span exactly 12 consecutive months is None too.
    # [v2.0.10] ytd_months/full_12m_window (the external review's 1.8 +
    # 1.9): the YTD chain must START IN JANUARY (a February start is a
    # bridged year, not a year-to-date) and the 12m window must carry
    # EXACTLY 12 consecutive refs (any shorter consecutive run used to
    # publish as a 12-month acumulado).
    # [v2.0.11] The window refs now require a PARSED month_value too
    # (openai 1.5): a row whose month cell failed to parse still passed
    # the DATE-only continuity check, so a blank month could ride inside
    # a "consecutive" window while the site's accumulated cell kept its
    # number — the Juros/Poupança fetchers already build their window
    # refs from non-None observations only; Inflação now matches them.
    from data_sources.ddm._parsers import full_12m_window, ytd_months
    refs = [r["ref_date"] for r in rows if r["month_value"] is not None]
    ref_pos = {d: i for i, d in enumerate(refs)}
    for row in rows:
        if row["month_value"] is None:
            # the month's own observation is missing — neither window
            # can honestly span it (absence, not a bridged number).
            row["year_acumulado"] = None
            row["acumulado_12m"] = None
            continue
        pos = ref_pos[row["ref_date"]]
        year = row["ref_date"][:4]
        year_refs = [d for d in refs[:pos + 1] if d.startswith(f"{year}-")]
        if not ytd_months(year_refs):
            row["year_acumulado"] = None
        if pos >= 11 and not full_12m_window(refs[pos - 11:pos + 1]):
            row["acumulado_12m"] = None
    return rows


def _historical_rows(table_html: str) -> list[dict]:
    """[1.0.0.39] One table's historical rows: cells read td AND th
    (`row_cells` — the redesign's <th scope=\"row\"> month label
    zeroed the td-only walk on the user's pages); a row is an
    observation when its first cell parses as a Mon/YYYY label and it
    carries the 4 historical columns."""
    rows: list[dict] = []
    for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", table_html):
        cells = row_cells(tr.group(1))
        if len(cells) < 4:
            continue
        cleaned = cells[:4]
        ref_date = parse_mes_ano(cleaned[0])
        if not ref_date:
            continue
        rows.append({
            "ref_date":        ref_date,
            "month_value":     parse_br_number(cleaned[1]),
            "year_acumulado":  parse_br_number(cleaned[2]),
            "acumulado_12m":   parse_br_number(cleaned[3]),
        })
    return rows


def parse_monthly_matrix(html: str) -> dict:
    """Parse the monthly matrix table (id="index-values" when present).

    Rows = years, Columns = Jan..Dez + "Ano" (year acumulado).

    Returns:
        {"years": [<int>, ...],
         "months": ["Jan", "Fev", ..., "Dez", "Ano"],
         "matrix": {<year_int>: {"Jan": <float|None>, ..., "Ano": <float|None>}}}

    Missing cells are stored as None.

    [1.0.0.39] THE SIGNATURE PICK + THE th-TOLERANT WALK (the user's
    own machine zero-parsed every /indices/* page under the redesign):
    after the id anchor misses, the parser scores EVERY table by its
    own signature — body rows whose first cell is a YEAR — instead of
    trusting the first <table> in the document; the year label cell
    reads td AND th (row_cells_raw — the redesign's <th scope="row">
    year label is the exact shape that zeroed the td-only walk). The
    header fallback's broken `<t[h|d]>` character-class regex is gone
    (it matched "t|" alternates, never td).
    """
    if not html:
        return {"years": [], "months": [], "matrix": {}}

    # Find the matrix table by id (fallback: signature pick — the
    # table with the most year-labeled body rows).
    m = re.search(r'<table[^>]*id="index-values"[^>]*>([\s\S]*?)</table>', html)
    if m:
        table = m.group(0)
    else:
        blocks = table_blocks(html)
        if not blocks:
            return {"years": [], "months": [], "matrix": {}}
        table = max(blocks, key=_year_row_count)

    # Parse header row.
    header_match = re.search(r"<thead[^>]*>([\s\S]*?)</thead>", table)
    months: list[str] = []
    if header_match:
        header_tr = re.search(r"<tr[^>]*>([\s\S]*?)</tr>", header_match.group(1))
        if header_tr:
            months = row_cells(header_tr.group(1))
    if not months:
        # Fallback: take the first <tr> in the table as the header.
        first_tr = re.search(r"<tr[^>]*>([\s\S]*?)</tr>", table)
        if first_tr:
            months = row_cells(first_tr.group(1))

    # Parse body rows.
    body_match = re.search(r"<tbody[^>]*>([\s\S]*?)</tbody>", table)
    body_html = body_match.group(1) if body_match else re.sub(
        r"<thead[^>]*>[\s\S]*?</thead>", "", table)

    years: list[int] = []
    matrix: dict[int, dict[str, float | None]] = {}
    for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", body_html):
        # [1.0.0.39] raw cells (td AND th): the values ride the
        # data-value attribute, the year label may be a <th>.
        cells = row_cells_raw(tr.group(1))
        if not cells:
            continue
        # First cell = year (string).
        year_str = strip_html(cells[0])
        try:
            year = int(year_str)
        except (ValueError, TypeError):
            continue
        row: dict[str, float | None] = {}
        for i, cell in enumerate(cells[1:], start=1):
            label = months[i] if i < len(months) else f"col{i}"
            row[label] = _parse_data_value(cell)
        years.append(year)
        matrix[year] = row

    # Sort years descending (DDM shows newest year first).
    years.sort(reverse=True)
    return {"years": years, "months": months, "matrix": matrix}


def _year_row_count(table_html: str) -> int:
    """[1.0.0.39] A table's own matrix signature — body rows whose
    first cell is a plain YEAR (2026, 2025, …). The historical table's
    rows are month labels, the one-column "Acumulado do ano" variant's
    rows are month labels too — neither scores here."""
    n = 0
    for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", table_html):
        cells = row_cells(tr.group(1))
        if not cells:
            continue
        try:
            year = int(cells[0])
        except (ValueError, TypeError):
            continue
        if 1900 <= year <= 2100:
            n += 1
    return n


def fetch_index_page(slug: str, force: bool = False) -> dict:
    """Fetch the HTML page for an index.

    Args:
        slug:  DDM index slug (e.g. 'igp-m').
        force: Bypass cache.

    Returns:
        {"status": "ok", "slug": <str>, "html": <str>, "synced_at": <iso>}
    """
    return _Fetcher.fetch_page(
        url=index_url(slug),
        cache_key=f"page:{slug}",
        headers=BROWSER_HEADERS,
        slug=slug,
        force=force,
    )


def clear_cache():
    """Clear the in-memory cache (thread-safe)."""
    _Fetcher.clear_cache()

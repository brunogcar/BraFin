"""data_sources/ddm/fluxo/fetcher.py -- HTTP fetcher + HTML parser for DDM Fluxo.

Handles:
  - HTTP GET to www.dadosdemercado.com.br/fluxo (no auth, no JS)
  - Server-rendered HTML response cached 5 min (single cache key, thread-safe Lock)
  - Regex-based parser (no BeautifulSoup dependency):
      * parse_fluxo_table(html) - list of dicts per ref_date
  - Boundary normalizations:
      * Date: "19/08/2026" -> "2026-08-19" (DD/MM/YYYY -> YYYY-MM-DD)
      * Value: "-1.582,35 mi" -> -1582.35 (strip "mi", remove dots,
        replace comma with dot, keep sign)
      * Value: "1.029,81 mi" -> 1029.81
      * Value: "42,36 mi" -> 42.36
      * Value: "-9,31 mi" -> -9.31

NO local database writes - this module only fetches + parses.
sync_engine.py stores parsed observations to fluxo.db.

CloudFront protection note: the /fluxo page is fronted by CloudFront and
will reject requests with a non-browser User-Agent header. We send the
full Chrome 127 header set (User-Agent + Accept + Accept-Language +
Connection + Upgrade-Insecure-Requests) to match a real browser as
closely as possible. NOTE: this is the BROWSER_HEADERS variant (without
Accept-Encoding), distinct from CLOUDFRONT_HEADERS used by focus.

[Phase 3, Commit 1] Refactored to inherit from `data_sources/ddm/_base/`
(BaseDDMFetcher). The shared _cache / _cache_lock / _concurrency_semaphore
scaffold + the cache-lookup + httpx.get + cache-write pattern now lives
in _base/fetcher_base.py; this module keeps only the parser functions
(which are NOT shared) + a thin fetch_fluxo_page() wrapper.
"""

from __future__ import annotations

import re
import sys

from data_sources.ddm._base.fetcher_base import BROWSER_HEADERS, BaseDDMFetcher
from data_sources.ddm._parsers import (
    parse_br_date_iso,
    parse_br_number,
    row_cells,
    strip_html,
    table_blocks,
)
from data_sources.ddm.fluxo.catalog import fluxo_url


class _Fetcher(BaseDDMFetcher):
    """Fluxo-specific fetcher config (SOURCE_NAME for log/error prefix)."""

    SOURCE_NAME = "fluxo"


def _warn(msg: str) -> None:
    """[1.0.0.38] The layout-drift warning (the focus fetcher's own W2
    pattern — a silent 0-row parse is the bug the round answers)."""
    print(f"[ddm.fluxo WARNING] {msg}", file=sys.stderr, flush=True)


_YTD_TITLE_RE = re.compile(r"acumulado", re.I)
_HEADING_ELS_RE = re.compile(
    r"<(h[1-6]|caption|strong|b)\b[^>]*>([\s\S]*?)</\1>", re.I)
_TR_ROW_RE = re.compile(r"<tr[^>]*>([\s\S]*?)</tr>")
_TBODY_RE = re.compile(r"<tbody[^>]*>([\s\S]*?)</tbody>")
_MAX_TITLE_LEN = 60


def _table_title(html: str, table_start: int, prev_table_end: int) -> str:
    """[1.0.0.39] A table's own label: its <caption> when it carries
    one, else the LAST short heading-like element (h1-h6 | caption |
    strong | b) between the previous table and this one. Prose-length
    texts (>60 chars stripped) are not labels — ignored, so a sentence
    between tables cannot masquerade as a title. Returns "" when the
    page gives the table no label at all."""
    # The table's own caption wins — it is structurally the table's
    # title, whatever precedes it.
    cap = re.search(
        r"<caption\b[^>]*>([\s\S]*?)</caption>",
        html[table_start:table_start + 4000])
    if cap:
        text = strip_html(cap.group(1))
        if text:
            return text[:_MAX_TITLE_LEN]
    region = html[max(0, prev_table_end):table_start]
    best = ""
    for m in _HEADING_ELS_RE.finditer(region):
        text = strip_html(m.group(2))
        if text and len(text) <= _MAX_TITLE_LEN:
            best = text            # last one wins — nearest to the table
    return best


def _scored_tables(html: str) -> list[tuple[list[dict], str]]:
    """[1.0.0.39] Every table as a (date-shaped rows, its title)
    candidate, in document order."""
    out: list[tuple[list[dict], str]] = []
    prev_end = 0
    for tm in re.finditer(r"<table[^>]*>[\s\S]*?</table>", html):
        title = _table_title(html, tm.start(), prev_end)
        prev_end = tm.end()
        out.append((_parse_rows(tm.group(0)), title))
    return out


def parse_fluxo_table(html: str) -> list[dict]:
    """Parse the fluxo observations table from the /fluxo page.

    The historical shape is `<table class="normal-table" id="flow">`
    with 6 columns:
        Data | Estrangeiro | Institucional | Pessoa fisica |
        Inst. Financeira | Outros

    Returns a list of dicts (in source order - newest first, DESC by date):
        [{"ref_date": "2026-08-19",
          "estrangeiro": -1582.35,
          "institucional": 1029.81,
          "pessoa_fisica": 42.36,
          "inst_financeira": 519.49,
          "outros": -9.31}, ...]

    Values are parsed to floats (millions of R$). Dates are normalized to
    ISO YYYY-MM-DD at parse time. Header rows and malformed rows are
    skipped (rows with fewer than 6 cells, or rows where the first cell
    is the literal "Data" header label).

    [1.0.0.38] THE SIGNATURE FALLBACK (kept, tightened this round):
    with no class and no id to anchor on, every <table> is parsed and
    the one that yields the most date-shaped rows wins — a layout that
    renames every attribute still parses.

    [1.0.0.39] THE PICKER GREW EYES (the user's own machine zero-parsed
    a page that HAS date rows: the [1.0.0.38] walk read <td> cells
    only, and the redesign's date cell rides <th scope="row"> — and
    the picker now knows WHICH table it is picking, via the table's
    own title):
      - cells read td AND th (`row_cells` — a <th> date cell is a
        cell, the redesign's own focus shape proved the pattern);
      - a table titled "acumulado…" is NEVER the pick — it is the YTD
        aggregate, and its rows are real numbers wearing the wrong
        series (a bare most-rows picker coin-flips between "Variação
        diária" and "Acumulado no ano" when both carry date rows);
      - when every date-shaped table is YTD-titled the parse answers
        an HONEST 0 (the zero-parse verdict names it) — poisoned rows
        are not a fallback.

    The site churned THREE layouts across this round alone (the old
    anchored shape; "Variação diária" + "Acumulado no ano"; and "Saldo
    por período" + "Histórico") — the picker reads all three without
    a single anchor.
    """
    if not html:
        return []

    # Find the <table class="normal-table"> block. The class attribute can
    # appear in any position relative to other attributes, so we use a
    # permissive regex. The /fluxo page has exactly one such table.
    table_match = re.search(
        r'<table[^>]*class="[^"]*normal-table[^"]*"[^>]*>([\s\S]*?)</table>',
        html,
    )
    if not table_match:
        # Fallback: any <table> with id="flow".
        table_match = re.search(
            r'<table[^>]*id="flow"[^>]*>([\s\S]*?)</table>',
            html,
        )
    if table_match:
        return _parse_rows(table_match.group(0))

    # [1.0.0.38 → 1.0.0.39] the signature picker over every table on the
    # page — now title-guarded (see the [1.0.0.39] block above).
    scored = _scored_tables(html)
    daily = [(rows, title) for rows, title in scored
             if rows and not _YTD_TITLE_RE.search(title)]
    if daily:
        # Most date-shaped rows wins; ties keep document order (max
        # returns the first maximum) — the historical table beats a
        # summary table carrying one date row.
        best_rows, _ = max(daily, key=lambda c: len(c[0]))
        return best_rows

    # Nothing daily: either nothing parsed at all, or only YTD-titled
    # tables did. The warning names every table the page carried so
    # the next zero-parse report arrives with its own evidence.
    seen = ", ".join(
        f"{(title or '(sem título)')[:40]}={len(rows)}"
        for rows, title in scored) or "no <table> tags"
    ytd_only = any(rows and _YTD_TITLE_RE.search(title)
                   for rows, title in scored)
    _warn(
        f"no daily fluxo table on the page — tables seen: [{seen}]"
        + (" — only YTD-titled (acumulado) tables carry date rows, "
           "refused (aggregates are not daily observations)"
           if ytd_only else
           f" — none with date-shaped rows ({len(table_blocks(html))} "
           "<table> tags, layout mudou?)"))
    return []


def _parse_rows(table_html: str) -> list[dict]:
    """The row walk (shared by the anchored pick and the signature
    picker): <tr> → cells → the 6-column observation.

    [1.0.0.39] cells are read td AND th (`row_cells` — the redesign
    serves the date cell as <th scope="row"> on layouts the td-only
    walk read as zero rows; the thead's own <th>Data</th> header row
    still skips on the label guard below, and a <th> year label never
    parses as a date)."""
    # Extract <tbody> if present; otherwise parse the whole table body.
    body_match = re.search(r"<tbody[^>]*>([\s\S]*?)</tbody>", table_html)
    body_html = body_match.group(1) if body_match else table_html

    rows: list[dict] = []
    for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", body_html):
        cells = row_cells(tr.group(1))
        if len(cells) < 6:
            # Header rows, malformed rows, or repeat-header rows.
            continue
        date_str = cells[0]
        if not date_str:
            continue
        # Skip the header row (first cell == "Data").
        if date_str.lower() in ("data", "data "):
            continue
        ref_date = parse_br_date_iso(date_str)
        if not ref_date:
            continue
        row = {
            "ref_date":        ref_date,
            "estrangeiro":     parse_br_number(cells[1]),
            "institucional":   parse_br_number(cells[2]),
            "pessoa_fisica":   parse_br_number(cells[3]),
            "inst_financeira": parse_br_number(cells[4]),
            "outros":          parse_br_number(cells[5]),
        }
        rows.append(row)

    return rows


def fetch_fluxo_page(force: bool = False) -> dict:
    """Fetch the HTML page for /fluxo.

    Args:
        force: Bypass cache.

    Returns:
        {"status": "ok", "html": <str>, "synced_at": <iso>}
        On error: {"status": "error", "error": <str>}

    The fetcher sends full browser-like headers (Chrome 127 on Windows,
    BROWSER_HEADERS variant without Accept-Encoding) to bypass the
    CloudFront WAF that guards the fluxo endpoint. The site rejects bare
    or identifying bot UAs with a 403, so we use a complete header set
    matching a real browser.
    """
    return _Fetcher.fetch_page(
        url=fluxo_url(),
        cache_key="page:fluxo",
        headers=BROWSER_HEADERS,
        slug=None,
        force=force,
    )


def clear_cache():
    """Clear the in-memory cache (thread-safe)."""
    _Fetcher.clear_cache()

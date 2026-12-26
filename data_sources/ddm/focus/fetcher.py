"""data_sources/ddm/focus/fetcher.py -- HTTP fetcher + HTML parser for DDM Focus.

Handles:
  - HTTP GET to www.dadosdemercado.com.br/boletim-focus (no auth, no JS)
  - Server-rendered HTML response cached 5 min (single cache key, thread-safe Lock)
  - Regex-based parser (no BeautifulSoup dependency):
      * parse_focus_tables(html) - list of dicts per (year, indicator) pair
  - Boundary normalizations:
      * Year is identified from the nearest preceding heading (<h2> or <h3>)
        that contains a 4-digit year (e.g. "2026").
      * Indicator name is the first cell of each row.
      * [v2] Three value columns ("Ha 4 semanas", "1 sem", "Hoje") parsed to
        float at fetch time using parse_numeric() (handles "5,151%", "R$ 5,200",
        "US$ 76,200"). Stored as REAL in the DB.
      * Comparison column is mapped: up/down/flat ("up"/"down"/"flat").
      * Respondents count parsed as integer.

NO local database writes - this module only fetches + parses.
sync_engine.py stores parsed observations to focus.db.

CloudFront protection note: the boletim-focus page is fronted by
CloudFront and will reject requests with a non-browser User-Agent header.
We send the full Chrome 127 header set (CLOUDFRONT_HEADERS, which includes
Accept-Encoding) to match a real browser as closely as possible. This is
a DISTINCT variant from the BROWSER_HEADERS used by fluxo (which omits
Accept-Encoding).

[Phase 3, Commit 1] Refactored to inherit from `data_sources/ddm/_base/`
(BaseDDMFetcher). The shared _cache / _cache_lock / _concurrency_semaphore
scaffold + the cache-lookup + httpx.get + cache-write pattern now lives
in _base/fetcher_base.py; this module keeps only the parser functions
(which are NOT shared) + a thin fetch_focus_page() wrapper.
[v2] Values now parsed to float at fetch time (C2 fix). Added warning
logging when fallback paths are hit (W2 fix).
"""

from __future__ import annotations

import re
import sys

from data_sources.ddm._base.fetcher_base import CLOUDFRONT_HEADERS, BaseDDMFetcher
from data_sources.ddm._parsers import row_cells, strip_html, year_in_text
from data_sources.ddm.focus.catalog import focus_url


class _Fetcher(BaseDDMFetcher):
    """Focus-specific fetcher config (SOURCE_NAME for log/error prefix)."""

    SOURCE_NAME = "focus"


# Comparison-symbol -> normalized string mapping. The Focus page renders
# the Comp. column with one of three Unicode glyphs:
#   up    -- "BLACK UP-POINTING TRIANGLE"
#   down  -- "BLACK DOWN-POINTING TRIANGLE"
#   flat  -- "EQUALS SIGN"
_COMPARISON_MAP = {
    "up": "up",
    "down": "down",
    "flat": "flat",
}


def _warn(msg: str) -> None:
    """Log a warning to stderr (W2 fix — no more silent data loss)."""
    print(f"[ddm.focus WARNING] {msg}", file=sys.stderr, flush=True)


def _parse_int(s: str) -> int | None:
    """Parse a plain integer ('149') -> 149.

    Returns None for empty strings, '--', or unparseable inputs. The
    respondents column is a plain integer (no PT-BR thousands separators
    observed in production), so this is a simple int() call with safety.
    """
    if s is None:
        return None
    s = s.strip()
    if not s or s == "--":
        return None
    try:
        return int(s)
    except (ValueError, TypeError):
        # Some respondents counts are formatted like "149 resp." -- strip
        # any non-digit suffix and retry.
        digits = re.match(r"(\d+)", s)
        if digits:
            return int(digits.group(1))
        return None


def _parse_numeric(value) -> float | None:
    """Parse a PT-BR formatted value to float (C2 fix — parse at fetch time).

    Handles:
      - "5,151%"      -> 5.151     (percentage, strip %)
      - "R$ 1.234,56" -> 1234.56   (PT-BR currency)
      - "R$ 5,200"    -> 5.2       (PT-BR currency)
      - "US$ -60,000" -> -60000.0  (US-style, comma = thousands)
      - "US$ 76,200"  -> 76200.0   (US-style)
      - "149"         -> 149.0     (plain number)
      - None / "" / "--" -> None

    Delegates to skills.ddm.focus.helpers.parse_numeric (same logic, kept
    in sync). The helpers version is used by the display layer; this one
    is used by the fetcher for DB storage.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s in ("--", "-"):
        return None
    # Strip % suffix -- focus wants the raw number, not the decimal form.
    if "%" in s:
        s = s.replace("%", "").strip()
    # US$ values use US-style formatting (comma = thousands).
    # Strip prefix + commas, then parse as float (handles negative sign).
    if "US$" in s:
        s = s.replace("US$", "").strip()
        s = s.replace(",", "")
        try:
            return float(s) if s else None
        except (ValueError, TypeError):
            return None
    # R$ / plain PT-BR values: delegate to the shared parser.
    from data_sources.ddm._parsers import parse_br_number
    return parse_br_number(s)


def _normalize_comparison(s: str) -> str:
    """Map a raw comparison cell to one of {"up", "down", "flat", ""}.

    The Comp. column on the Focus page uses Unicode triangle glyphs:
        up   -> "\u25b2" (BLACK UP-POINTING TRIANGLE)
        down -> "\u25bc" (BLACK DOWN-POINTING TRIANGLE)
        flat -> "="      (EQUALS SIGN)

    Any unrecognized cell (empty, '--', missing) returns "".
    """
    if not s:
        return ""
    text = strip_html(s)
    if not text:
        return ""
    if "\u25b2" in text or text.lower() == "up":
        return _COMPARISON_MAP["up"]
    if "\u25bc" in text or text.lower() == "down":
        return _COMPARISON_MAP["down"]
    if text == "=" or text.lower() == "flat":
        return _COMPARISON_MAP["flat"]
    # Some pages render the glyph as the bare word "Alta" / "Baixa" / "Estavel".
    if "alta" in text.lower():
        return _COMPARISON_MAP["up"]
    if "baixa" in text.lower():
        return _COMPARISON_MAP["down"]
    if "estavel" in text.lower() or "est\u00e1vel" in text.lower():
        return _COMPARISON_MAP["flat"]
    return ""


def _find_year_for_table(html: str, table_html: str, table_start: int,
                         prev_table_end: int = 0) -> int | None:
    """Find the year a table belongs to.

    Args:
        html:            The full page HTML.
        table_html:      The table's own block (from "<table" to "</table>").
        table_start:     Character offset of the table's opening <table tag.
        prev_table_end:  [1.0.0.40] Character offset where the PREVIOUS
                        table ends — the backwards scan never reads past
                        it (deepseek P2-2: the scan used to cover the
                        whole prefix, so a table with no year of its own
                        inherited the PREVIOUS table's <th>2025</th> —
                        thead years are table-local labels, not page
                        globals; a bare table after a year-titled one
                        parsed every row under the wrong year).

    Returns:
        The 4-digit year as int, or None if no year is found.

    [1.0.0.39] THE YEAR MOVED INSIDE THE TABLE (the user's own
    machine: four real tables, "no year heading found" on every one,
    because the redesign stopped preceding the tables with a year
    heading and started serving the year as the table's own FIRST
    THEAD CELL — `<th scope="col">2026</th>`). The reader now walks
    two sources, nearest-binding first:

      1. the table's OWN <thead> — the tightest binding there is (the
         year cell is part of the table); read through year_in_text,
         which strips dd/mm/yyyy dates FIRST (an "Atualizado em
         18/12/2025" note inside the thead cannot masquerade its
         date's year as the table's label year);
      2. [1.0.0.38] the backwards scan over ANY heading-level element
         (h1..h6, caption, strong, b, div, span, p, li, th) — the
         old layout's "<h3>2026</h3> <table>…" shape and the
         any-element tolerance the last redesign forced.

    The nearest-wins rule inside each source keeps a footer
    "© 2026" from owning a table a closer label names.
    """
    # [1.0.0.39] Source 1 — the table's own thead (the redesign's
    # shape; also the strongest signal: the year cell is structurally
    # part of the table it labels). The thead is read CELL BY CELL:
    # a whole-thead strip_html glues "2026" straight onto the next
    # label ("2026Há 4 semanas…" — no whitespace survives between
    # </th><th>), and the year regex's word boundary never matches
    # the glued text. One cell at a time, "2026" is a cell and it
    # reads clean.
    thead = re.search(r"<thead[^>]*>([\s\S]*?)</thead>", table_html)
    if thead:
        for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>",
                              thead.group(1)):
            for cell in row_cells(tr.group(1)):
                year = year_in_text(cell)
                if year:
                    return year
    # Source 2 — [1.0.0.38] the backwards any-element scan, BOUNDED to
    # the region between the previous table and this one [1.0.0.40]
    # (deepseek P2-2 — the previous table's own thead year is a
    # table-local label; scanning the whole prefix let it leak into
    # the NEXT table).
    prefix = html[max(0, prev_table_end):table_start]
    # any element that plausibly labels a table — the old
    # <h[23]>-only pattern is the exact shape the 1.0.0.38 redesign
    # broke.
    matches = list(re.finditer(
        r"<(h[1-6]|caption|strong|b|div|span|p|li|th)\b[^>]*>([\s\S]*?)</\1>",
        prefix,
    ))
    # Walk matches in reverse (most recent first).
    for m in reversed(matches):
        heading_text = strip_html(m.group(2))
        year = year_in_text(heading_text)
        if year:
            return year
    return None


def _table_tags(html: str) -> list[str]:
    """[1.0.0.38] The page's <table …> opening tags (diagnostics — the
    next zero-parse tells us exactly what classes/ids the layout wears
    now; the warning names them instead of guessing)."""
    return [m.group(0)[:120] for m in
            re.finditer(r"<table[^>]*>", html)][:8]


def parse_focus_tables(html: str) -> list[dict]:
    """Parse the 4 yearly tables from the Boletim Focus page.

    Each table is `<table class="normal-table">` with 6 columns:
        Indicador | Ha 4 semanas | 1 sem | Hoje | Comp. | Resp.

    The year for each table is identified by the nearest preceding heading
    (`<h2>` or `<h3>`) that contains a 4-digit year (e.g. "2026"). This is
    robust to layout shifts: DDM may swap the table order, add/remove
    intermediate divs, or wrap tables in <section> tags.

    Returns a list of dicts (in table-row order):
        [{"year": 2026, "indicator": "IPCA", "four_weeks_ago": 5.151,
          "one_week_ago": 5.150, "today": 5.200,
          "comparison": "up", "respondents": 149}, ...]

    [v2] Values are parsed to float at fetch time (C2 fix). Previously
    stored as PT-BR strings ("5,151%", "R$ 5,200").
    """
    if not html:
        return []

    # Find all <table ... class="normal-table" ...>...</table> blocks.
    # The class attribute can appear in any position relative to other
    # attributes, so we use a permissive regex.
    table_matches = list(re.finditer(
        r'<table[^>]*class="[^"]*normal-table[^"]*"[^>]*>([\s\S]*?)</table>',
        html,
    ))
    # Fallback: if the class-attribute pattern missed (e.g. class with single
    # quotes or extra attributes), try a more permissive scan.
    if not table_matches:
        # [W2 fix] Warn when falling back — could grab the wrong table.
        # [1.0.0.38] the warning carries the page's table tags (the
        # user's machine proved the class is GONE on the redesigned
        # page — the tags themselves are the evidence the next fix
        # needs).
        _warn("normal-table class not found, using fallback (all <table> "
              f"on page) — tags: {_table_tags(html)!r}")
        table_matches = list(re.finditer(
            r"<table[^>]*>[\s\S]*?</table>",
            html,
        ))

    rows: list[dict] = []
    prev_table_end = 0
    for tm in table_matches:
        table_html = tm.group(0)
        table_start = tm.start()
        year = _find_year_for_table(html, table_html, table_start,
                                     prev_table_end)
        prev_table_end = tm.end()
        if year is None:
            # [W2 fix] Warn when skipping a table due to missing year.
            # [1.0.0.38] THE WARNING NAMES WHAT IT SAW (the user's
            # machine answered four bare "no year heading found" lines
            # — true but useless; the next report needs the table's own
            # tag and the year texts near it to pin the new layout).
            _near = re.findall(
                r">([^<>]{0,60}20\d{2}[^<>]{0,60})<",
                html[max(0, table_start - 600):table_start])
            _warn(f"table at offset {table_start} skipped — no year "
                  f"found in any preceding element; tag: "
                  f"{table_html[:80]!r}; year texts near it: "
                  f"{[t.strip() for t in _near[:4]]!r}")
            continue

        # Extract <tbody> if present; otherwise parse the table body
        # with the <thead> block REMOVED ([1.0.0.39] the redesign's
        # year cell lives there — `<th scope="col">2026</th>` — and a
        # th-tolerant walk that keeps the thead would read it as a
        # 6-cell data row: indicator="2026", every value window None,
        # a POISON row wearing the year as an indicator name).
        body_match = re.search(r"<tbody[^>]*>([\s\S]*?)</tbody>", table_html)
        if body_match:
            body_html = body_match.group(1)
        else:
            body_html = re.sub(
                r"<thead[^>]*>[\s\S]*?</thead>", "", table_html)

        for tr in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", body_html):
            # [1.0.0.39] cells read td AND th (`row_cells`) — the
            # redesign's header repeats ride <th>, and a <th> date or
            # label cell is still a cell.
            cells = row_cells(tr.group(1))
            if len(cells) < 6:
                # Header rows, malformed rows, or repeat-header rows.
                continue
            indicator = cells[0]
            if not indicator:
                continue
            # Skip rows that look like header repeats (the first cell may
            # contain "Indicador" or the column-name string).
            if indicator.lower() in ("indicador", "indicador "):
                continue
            row = {
                "year":           year,
                "indicator":      indicator,
                "four_weeks_ago": _parse_numeric(cells[1]),
                "one_week_ago":   _parse_numeric(cells[2]),
                "today":          _parse_numeric(cells[3]),
                "comparison":     _normalize_comparison(cells[4]),
                "respondents":    _parse_int(cells[5]),
            }
            # [1.0.0.39] THE HEADER-REPEAT POISON GUARD — a real
            # indicator row carries at least ONE parseable value
            # across its three windows; a header repeat ("IPCA | Há 4
            # semanas | 1 sem | Hoje | Comp. | Resp.") or a bare
            # year row answers all-None. Without the guard, a
            # th-tolerant walk ships those as indicator rows with
            # every value NULL.
            if (row["four_weeks_ago"] is None
                    and row["one_week_ago"] is None
                    and row["today"] is None):
                continue
            rows.append(row)

    return rows


def fetch_focus_page(force: bool = False) -> dict:
    """Fetch the HTML page for /boletim-focus.

    Args:
        force: Bypass cache.

    Returns:
        {"status": "ok", "html": <str>, "synced_at": <iso>}
        On error: {"status": "error", "error": <str>}

    The fetcher sends full browser-like headers (Chrome 127 on Windows,
    CLOUDFRONT_HEADERS variant with Accept-Encoding) to bypass the
    CloudFront WAF that guards the boletim-focus endpoint. The site
    rejects bare or identifying bot UAs with a 403, so we use a complete
    header set matching a real browser.
    """
    return _Fetcher.fetch_page(
        url=focus_url(),
        cache_key="page:focus",
        headers=CLOUDFRONT_HEADERS,
        slug=None,
        force=force,
    )


def clear_cache():
    """Clear the in-memory cache (thread-safe)."""
    _Fetcher.clear_cache()

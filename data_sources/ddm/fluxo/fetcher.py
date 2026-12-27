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
will reject requests with a non-browser User-Agent header. We send
BROWSER_HEADERS — CLOUDFRONT_HEADERS minus Accept-Encoding (httpx
negotiates compression itself; a hand-set Accept-Encoding only risks a
body we cannot decode), so the full Sec-Fetch-*/sec-ch-ua Chrome set
rides every request (see _base/fetcher_base.py — the ONE header
contract this family shares).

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


# [1.0.0.40] THE TWO-SIDED TITLE VOCABULARY (deepseek P2-1/P2-3 +
# z.ai P2-2, both RAN their batteries against the 1.0.0.39 picker).
# The old guard was a one-word blacklist ("acumulado") and it lost
# three ways: "Variação ACUMULADA" (feminine) sailed past it; a
# "Saldo…" aggregate (a word the site itself served this round) beat
# the daily table on count; and a GOOD daily table whose own title
# mentions both ("Fluxo diário e acumulado — variação") was refused
# BY ITS OWN TITLE — an honest 0 off a perfectly parseable table. A
# title is now read against BOTH vocabularies and the POSITIVE side
# wins ties (z.ai's D repro: "diário e acumulado" is a DAILY table).
# [1.0.0.41] THE VOCABULARY, TIGHTENED (claude 1's pre-ship check on
# the 40 rule: "variação" and "histórico" as positive words meant
# "Variação acumulada no ano" and "Histórico anual" still WON their
# mixed titles — exactly the tables the guard exists to refuse). Only
# DIÁRIO (and its variants) is positive now; the aggregate side
# grows: anual · mensal · semanal · 12 meses — a weekly/monthly/yearly
# table is not a daily table however the words arrange.
_YTD_TITLE_RE = re.compile(
    r"acumulad[oa]|saldo|ytd|year.?to.?date|anual|mensal|semanal"
    r"|12\s*meses", re.I)
_DAILY_TITLE_RE = re.compile(r"di[áa]ri|\bpor\s*dia\b", re.I)
_HEADING_ELS_RE = re.compile(
    r"<(h[1-6]|caption|strong|b|div|span|p|li|th)\b[^>]*>([\s\S]*?)</\1>",
    re.I)
_TR_ROW_RE = re.compile(r"<tr[^>]*>([\s\S]*?)</tr>")
_TBODY_RE = re.compile(r"<tbody[^>]*>([\s\S]*?)</tbody>")
_MAX_TITLE_LEN = 60
# [1.0.0.41] 10 → 6: the worst real daily gap (Easter
# + a bridged holiday) is ~6 calendar days; a 7-day-spaced
# WEEKLY table passed at 10 (z.ai's P3-1).
_MAX_DAILY_GAP_DAYS = 6


def _table_title(html: str, table_start: int, prev_table_end: int) -> str:
    """[1.0.0.39] A table's own label: its <caption> when it carries
    one, else the LAST short heading-like element (h1-h6 | caption |
    strong | b) between the previous table and this one. Prose-length
    texts (>60 chars stripped) are not labels — ignored, so a sentence
    between tables cannot masquerade as a title. Returns "" when the
    page gives the table no label at all."""
    # The table's own caption wins — it is structurally the table's
    # title, whatever precedes it. [1.0.0.41] BOUNDED to THIS table's
    # own block (deepseek P2-2: the old 4000-char lookahead could
    # read the NEXT table's caption as this one's — a daily table
    # inheriting "Acumulado no ano" was refused; an aggregate
    # inheriting "Variação diária" was promoted).
    block_end = html.find("</table>", table_start)
    if block_end == -1:
        block_end = table_start + 4000
    cap = re.search(
        r"<caption\b[^>]*>([\s\S]*?)</caption>",
        html[table_start:block_end])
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


def _dense_daily_dates(rows: list[dict]) -> bool:
    """[1.0.0.40] The table's own dates say what it is: a DAILY table's
    distinct dates are densely spaced (consecutive business days —
    every gap ≤ _MAX_DAILY_GAP_DAYS) and there are at least two of
    them. An aggregate keyed by month-ends/quarters is sparse — the
    structural signal that separates an UNTITLED daily table from an
    UNTITLED aggregate when the page gives both (z.ai's B repro: the
    10-row aggregate beat the 2-row daily on count because nothing
    else could tell them apart). A YTD table keyed per DAY stays
    dense — that shape only the title can name (fixture 3b's
    "Acumulado no ano" carries one dense daily row per date), which
    is why the title classes below, not this check, remain the YTD
    discriminator."""
    dates = sorted({r["ref_date"] for r in rows if r.get("ref_date")})
    if not dates:
        return False
    # [1.0.0.41] deepseek P2-3: a SINGLE distinct date is still a
    # daily table (a brand-new page, the day after a long closure) —
    # it ranked class 4 before and lost to any bigger sparse table.
    if len(dates) == 1:
        return True
    try:
        from datetime import date as _date
        ys = [_date.fromisoformat(d) for d in dates]
    except ValueError:
        return False
    return all((b - a).days <= _MAX_DAILY_GAP_DAYS
               for a, b in zip(ys, ys[1:]))


def _pick_class(rows: list[dict], title: str) -> int:
    """[1.0.0.40 → 1.0.0.42] A candidate's rank (lower = stronger):
      1 — a purely DAILY title ("Variação diária", "Histórico"):
          the strongest signal there is;
      2 — a MIXED title with both vocabularies ("Fluxo diário e
          acumulado — variação"): the positive side wins the tie
          (z.ai's D/E repros — the 1.0.0.39 blacklist refused a good
          daily table because its own title mentioned the aggregate);
      3 — untitled/neutral but STRUCTURALLY daily (dense distinct
          dates) — z.ai's B repro's 2-row daily table;
      4 — untitled/neutral, anything else (the B repro's 10-row
          sparse aggregate). [1.0.0.42] z.ai's P2-5 (three executed
          poison doors on 41): a class-4 candidate is NEVER the pick
          anymore — the density signal ranks but never refuses, so an
          untitled month-end table (or a vocabulary-dodging weekly
          "Fluxo por semana" — 7-day spacing is sparse at the 6-day
          gap bound) served 10 poisoned rows as the ONLY candidate.
          Class 4 alone now answers the honest 0;
      5 — an aggregate title with no daily vocabulary ("Acumulado no
          ano", "Saldo por período", "Variação acumulada") — REFUSED,
          the honest 0 (poisoned rows are not a fallback).
    [1.0.0.42] THE TITLE IS CORROBORATED BY THE DATES (z.ai's P2-5
    tail, executed): a class-1/2 daily title over SPARSE dates is a
    "Média diária" monthly table wearing the vocabulary — demoted to
    class 4 (refused alone, loses to any real class 3). A real daily
    table's dates are dense by the 6-day bound — the worst real
    closure gap — so the corroboration never bites the genuine shape
    (a single distinct date stays dense, the 41 rule)."""
    daily = bool(_DAILY_TITLE_RE.search(title))
    ytd = bool(_YTD_TITLE_RE.search(title))
    if daily and not ytd:
        return 1 if _dense_daily_dates(rows) else 4
    if daily and ytd:
        return 2 if _dense_daily_dates(rows) else 4
    if ytd:
        return 5
    return 3 if _dense_daily_dates(rows) else 4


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
      - an aggregate-titled table ("acumulado", "acumulada",
        "saldo", "ytd") with no daily vocabulary is NEVER the pick;
      - when every date-shaped table is aggregate-titled the parse
        answers an HONEST 0 (the zero-parse verdict names it) —
        poisoned rows are not a fallback.

    [1.0.0.40] THE PICKER WENT TWO-SIDED (deepseek P2-1/P2-3 +
    z.ai P2-2, both RAN adversarial batteries the 1.0.0.39 picker
    lost): a title is read against a POSITIVE daily vocabulary too
    ("diária", "variação", "histórico"), the positive side wins a
    mixed title, an untitled table is ranked by its OWN DATES'
    density (consecutive business days = a daily table; month-end
    spacing = an aggregate), and the aggregate class stays refused.
    See `_pick_class` for the five ranked classes and the review
    repros each one answers.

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
        rows = _parse_rows(table_match.group(0))
        # [1.0.0.41 → 1.0.0.42] THE ANCHORED PATH JOINS THE GUARD —
        # TWICE OVER (openai's P1 on the 39 commit + deepseek P2-1 +
        # z.ai P3-2 found the bypass; z.ai's 41 battery + openai's
        # 42 adversarial shape found the two residuals):
        #   1. the anchored table only wins at class ≤ 3 now (41
        #      refused only class 5 — an untitled month-end ANCHORED
        #      aggregate served 10 poisoned rows through the anchor);
        #   2. the title's heading region starts at the PREVIOUS
        #      table's end — 41 passed 0, so a previous table's
        #      <caption> rode in as this table's title (a preceding
        #      "Variação diária" caption promoted the anchored
        #      aggregate to class 1, openai's executed repro).
        # The anchor still wins every NON-refused shape (a confidence
        # boost, not an override of semantics).
        prev_end = html.rfind("</table>", 0, table_match.start())
        prev_table_end = (prev_end + len("</table>")
                           if prev_end != -1 else 0)
        title = _table_title(html, table_match.start(), prev_table_end)
        if _pick_class(rows, title) <= 3:
            return rows
        # an anchored aggregate/untitled-sparse table: fall through
        # to the picker — maybe an unanchored daily table exists


    # [1.0.0.38 → 1.0.0.39 → 1.0.0.40] the signature picker over every
    # table on the page — now CLASS-RANKED (title classes first, the
    # dense-dates structural class under them, most rows inside a
    # class, document order on ties). The 1.0.0.39 picker kept a
    # most-rows race among non-YTD-titled tables — an UNTITLED
    # aggregate (10 rows) beat an untitled daily table (2 rows) on
    # count alone; the class floor ends that (see _pick_class).

    # Nothing daily: either nothing parsed at all, or only
    # aggregate-titled tables did (class 5). The warning names every
    # table the page carried so the next zero-parse report arrives
    # with its own evidence.
    scored = _scored_tables(html)
    candidates = [(c, _pick_class(*c)) for c in scored if c[0]]
    if candidates:
        best_class = min(cls for _, cls in candidates)
        if best_class <= 3:
            # [1.0.0.42] class 4 is not a pick (z.ai's P2-5: the
            # density signal ranks but never refuses — an untitled
            # sparse aggregate was served whenever it was the best
            # candidate; the honest 0 owns that page now)
            # most rows inside the best class; ties keep document
            # order (max returns the first maximum).
            in_class = [c for c, cls in candidates if cls == best_class]
            return max(in_class, key=lambda c: len(c[0]))[0]
    seen = ", ".join(
        f"{(title or '(sem título)')[:40]}={len(rows)}"
        for rows, title in scored) or "no <table> tags"
    refused_only = bool(candidates)
    _warn(
        f"no daily fluxo table on the page — tables seen: [{seen}]"
        # [1.0.0.42] the refusal tail covers class 4 too (z.ai's P2-5:
        # an untitled month-end or weekly table is not aggregate-TITLED
        # — the old tail mislabeled it); the two refusal classes share
        # one honest verdict
        + (" — only aggregate-titled (class 5) or untitled sparse "
           "(class 4, month-end/weekly spacing) tables carry date "
           "rows, refused (aggregates are not daily observations)"
           if refused_only else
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

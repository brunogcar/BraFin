"""data_sources/b3/api/instruments_bdi.py — [1.0.0.7] THE INSTRUMENTS
SOURCE REPAIR (the BDI successor + the fresh-install fallback).

THE DIAGNOSIS (verified live against B3 on 2026-12-16):

  B3 stopped publishing the InstrumentsConsolidated file. The legacy
  2-step CSV flow (arquivos.b3.com.br/api/download/requestname) still
  serves TradeInformationConsolidated (the trades family — a token
  answers for 2026-12-15), but InstrumentsConsolidated answers
  HTTP 400 "Bad Request" for EVERY date, including the dates it
  served until 2026-11-14 — the file is retired from the legacy
  endpoint, not temporarily missing (the user's own report: the
  instruments sync "hasn't updated since 14/11/2026").

  The successor is the BDI portal (https://arquivos.b3.com.br/bdi/
  tabelas — the "Cadastro de instrumentos" family the repo's own
  catalog.py FUTURE note predicted when it recorded B3's public-pages
  migration). Its tables are exposed by a POST paging API:

      POST /bdi/table/{name}/{date}/{dateFn}/{page}/{take}
      body: {}
      → {"table": {"columns": [{"name": ...}, ...],
                   "values": [...], "pageCount": N}, "status": S}

  The equities catalog rides `InstrumentsEquities` — the SAME column
  family as the retired file (RptDt, TckrSymb, Asst, AsstDesc, SgmtNm,
  MktNm, SctyCtgyNm, XprtnDt, TradgStartDt, TradgEndDt, ISIN, CFICd,
  ... — 31 columns verified live). TODAY B3's own DRP backend 500/502s
  on data-bearing queries (the metadata answers, the rows do not —
  their infrastructure, not our request shape), so the client here is
  defensive: any failure answers None and the sync degrades honestly.

[1.0.0.8] THE EXPORT ROUTE — the paged route's own companion (verified
live 2026-12-16): the paged DRP query answers HTTP 200 with the column
metadata but ZERO rows (the backend instability above), while the
portal's EXPORT route — POST /bdi/table/export, the download button's
own GetCompleteTable flow, body {Name, Date, FinalDate, ClientId,
Filters} — answers the COMPLETE table in one shot (InstrumentsEquities
70,900 rows/23MB, InstrumentsDerivatives 9,671 rows,
InstrumentRegistration 269,577 rows/48MB, BTBLendingOpenPosition 2,932
rows). The values may carry nulls/ints/floats — every cell is
stringified (None → "") on the way in. The LADDER below tries the
cheap paged route first and falls back to the export, walking dates
back when the portal answers but the day is not published yet — the
same machinery now serves the three BDI-only families (derivatives
registrations, fixed-income registry, lending open positions) the
catalog registers this round.

[1.0.0.8-fix] THE DOWN-VS-EMPTY SPLIT (verified live 2026-12-17): the
paged route now CAPS the take (take=100/500 → HTTP 200; take=1000 →
HTTP 500; take≥2000 → HTTP 400 — the old _BDI_TAKE=5000 ALWAYS
transport-failed), so the page size is 500 and the big catalogs (73k
rows ≈ 148 pages) exceed _BDI_MAX_PAGES and fall to the export route
(a partial catalog is worse than none). The export route's own
answered-but-values-[] (HTTP 200, a valid dict, zero values) means
THE DAY IS NOT PUBLISHED YET — a date signal: the ladder walks back.
Only the export route's own transport failure (HTTP != 200 /
exception) is a trustworthy portal-down signal — and TWO CONSECUTIVE
ones stop the walk (more dates are wasted time). The old "respondeu
vazio" sigil tap died with the take cap (the paged 400s it was built
to tell apart are meaningless now — the message still fires as
information, it just no longer drives the down decision).

THE FALLBACK (the fresh-install half of the fix — the user's report:
a fresh install's diagnostics showed instruments.db "tabelas ausentes:
instruments", the source stuck in "fontes jamais sincronizadas"):

  When neither the legacy file nor the BDI route yields rows AND the
  local instruments table is empty, the table is COMPOSED from the
  synced cotahist (every TRADED instrument's latest session: symbol,
  ISIN, company name, spec) so the 🏷️ Ticker page's counts/search and
  the ISIN linkage work on day one. Every composed row carries
  `_fallback = 'cotahist-compose'` — the degraded mode is NAMED in the
  data, and the next successful BDI/CSV sync REPLACES the whole
  snapshot (full_snapshot: True), exactly as a real one would.
"""
from __future__ import annotations

import sqlite3
import sys
import time
from datetime import datetime, timedelta
from typing import Any, Callable

import httpx

from data_sources.b3.api.catalog import API_BASE
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]

# The BDI paging API (POST, JSON body) — the portal's own Data layer
# (the route + shapes extracted from the SPA's main bundle:
# GetTablePagedV2 → serverUrl + "/table/{name}/{date}/{dateFn}/{page}/{take}").
BDI_TABLE_URL = f"{API_BASE}/bdi/table"

# [1.0.0.8] the portal's EXPORT route — the download button's own
# GetCompleteTable flow (POST /bdi/table/export with the {Name, Date,
# FinalDate, ClientId, Filters} body). The paged DRP route's answer-
# with-zero-rows instability made this the reliable full-table path.
_BDI_EXPORT_URL = f"{API_BASE}/bdi/table/export"
_BDI_EXPORT_TIMEOUT = 300.0   # the fixed-income registry is a ~48 MB JSON

# [1.0.0.8-fix] THE ANSWERED-EMPTY SENTINEL — the export route's own
# "the portal ANSWERED but the day has no values yet" marker (HTTP 200
# + a valid dict + zero usable values — the export answers
# {"values": []} before B3's evening publication). A 1-tuple so it can
# never be confused with the (columns, rows) pair; internal to the
# ladder only — the public fetch_bdi_catalog/fetch_bdi_instruments
# contracts keep answering (columns, rows) | None, so the sentinel
# never escapes them (the walk consumes it as a DATE signal).
_BDI_ANSWERED_EMPTY = ("__bdi_empty__",)

# The equities instrument catalog — the InstrumentsConsolidated successor
# ("Cadastro de instrumentos"; verified: 31 columns, the retired file's
# own family — RptDt/TckrSymb/Asst/AsstDesc/SgmtNm/MktNm/SctyCtgyNm/…
# /ISIN/CFICd/…, id 526).
BDI_INSTRUMENTS_TABLE = "InstrumentsEquities"

# The POST body carries the filters; the plain full-table read is {}.
# [1.0.0.8-fix] the portal CAPS the take (live-verified: 500 → 200;
# 1000 → 500; ≥2000 → 400) — 500 stays under it; the big catalogs
# (73k rows) exceed _BDI_MAX_PAGES anyway and fall to the export route
# (a partial catalog is worse than none).
_BDI_TAKE = 500
_BDI_MAX_PAGES = 80          # 80 × 500 = 40k rows cap (the big catalogs fall to the export)
_BDI_TIMEOUT = 120.0

# [1.0.0.9] deepseek P2-3 — THE LADDER'S OWN OVERALL BUDGET: a HUNG
# (not fast-502) export costs one 120 s paged attempt + one 300 s
# export attempt per date, and the default 8-day walk-back could burn
# ~14 min before giving up. The budget caps the whole ladder (~10
# min); exceeding it answers None (the portal is unanswerable for
# this run — the next sync retries, and the freshness walk decides
# when). Fast failures never feel it; only the hung-portal case does.
_BDI_LADDER_BUDGET_S = 600.0

_PROGRESS: Callable[[str], None] = lambda m: print(m, file=sys.stderr,
                                                   flush=True)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/127.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Content-Type": "application/json",
    "Origin": API_BASE,
    "Referer": f"{API_BASE}/bdi/tabelas",
}


def _bdi_page(table_name: str, date_str: str,
              page: int) -> tuple[list[str], list[list[str]], int] | None:
    """One BDI page of one table → (columns, rows, page_count); None on
    any failure.

    [1.0.0.8] The table name is PARAMETRIZED — the route is the same
    for every BDI table (InstrumentsEquities, InstrumentsDerivatives,
    InstrumentRegistration, BTBLendingOpenPosition…), so the paged
    client serves them all. The row items are DEFENSIVELY parsed: the
    portal's own renderer consumes positional lists aligned with
    ``table.columns``, but a dict-shaped row (keyed by column name)
    answers too — either shape lands as a positional list of strings,
    the sync engine's own insert contract.
    """
    url = (f"{BDI_TABLE_URL}/{table_name}/"
           f"{date_str}/{date_str}/{page}/{_BDI_TAKE}")
    try:
        resp = httpx.post(url, json={}, headers=_HEADERS,
                          timeout=_BDI_TIMEOUT)
        if resp.status_code != 200:
            _PROGRESS(f"[b3_sync] BDI page {page} → HTTP "
                      f"{resp.status_code} (o backend DRP respondeu)")
            return None
        data = resp.json()
    except Exception as e:
        _PROGRESS(f"[b3_sync] BDI page {page} falhou ({type(e).__name__})")
        return None
    table = data.get("table") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return None
    cols = [c.get("name") for c in table.get("columns") or []
             if isinstance(c, dict) and c.get("name")]
    if not cols:
        return None
    rows: list[list[str]] = []
    for item in table.get("values") or []:
        if isinstance(item, dict):
            # [1.0.0.9] openai P2 — the EXPORT route's own None rule
            # (None → "", not the literal "None" text): a JSON null in
            # a paged row must land as an EMPTY cell, exactly as the
            # export route lands it — one null semantics per table, not
            # two (the old str(None) put the text "None" in SQLite).
            rows.append(["" if item.get(c) is None else str(item.get(c, ""))
                         for c in cols])
        elif isinstance(item, (list, tuple)):
            vals = ["" if v is None else str(v) for v in item]
            if len(vals) < len(cols):        # pad short rows
                vals += [""] * (len(cols) - len(vals))
            rows.append(vals[:len(cols)])
        else:
            continue
    try:
        page_count = int(table.get("pageCount") or 0)
    except (TypeError, ValueError):
        page_count = 0
    return cols, rows, page_count


def fetch_bdi_table_paged(table_name: str, date_str: str,
                          on_progress: Callable[[str], None] = _PROGRESS,
                          ) -> tuple[list[str], list[list[str]]] | None:
    """One BDI table's whole catalog through the paged route, or None.

    [1.0.0.8] Renamed/parametrized out of the old fetch_bdi_instruments
    (the paged walk IS the table-agnostic half of the ladder). Walks
    page 0 → pageCount (a 0 pageCount with rows is the single-page
    shape); a 0-rows first page answers None AFTER the "respondeu
    vazio" progress (still-true information — the ladder no longer
    drives its down decision off it); a partial page walk answers None
    too (a partial catalog is worse than none).

    [1.0.0.8-fix] A pageCount beyond _BDI_MAX_PAGES answers None as
    well: the walk could only ever return a PARTIAL catalog (the 73k-
    row equities family is ~148 pages of 500), and a partial catalog is
    worse than none — the table falls to the export route instead.
    """
    first = _bdi_page(table_name, date_str, 0)
    if first is None:
        return None
    cols, rows, page_count = first
    if not rows:
        # [1.0.0.36] the table rides the line (the parallel-sync
        # interleaving fix — four force-syncs walk at once on the
        # user's startup log; a bare "respondeu vazio" belonged to
        # whichever thread printed last)
        on_progress(f"[b3_sync] BDI {table_name} respondeu vazio "
                    f"para {date_str}")
        return None
    if page_count > _BDI_MAX_PAGES:
        # [1.0.0.8-fix] the catalog exceeds the page cap — walking would
        # return a partial catalog; a partial catalog is worse than
        # none, so the paged route abstains and the ladder falls to the
        # export route.
        on_progress(f"[b3_sync] BDI {table_name} para {date_str}: "
                    f"{page_count} páginas > {_BDI_MAX_PAGES} — deixando "
                    f"para a rota export")
        return None
    pages = max(1, page_count) if page_count else 1
    for page in range(1, pages):
        nxt = _bdi_page(table_name, date_str, page)
        if nxt is None:
            return None           # a partial catalog is worse than none
        _c, page_rows, _pc = nxt
        rows.extend(page_rows)
        on_progress(f"[b3_sync] BDI página {page + 1}/{pages} "
                    f"({len(rows):,} linhas)")
    return cols, rows


def _bdi_export(table_name: str, date_str: str,
                on_progress: Callable[[str], None] = _PROGRESS,
                ) -> tuple[list[str], list[list[str]]] | None:
    """[1.0.0.8-fix] THE EXPORT ROUTE — the portal's own 'complete
    table' flow (the download button's GetCompleteTable: POST
    /bdi/table/export with {Name, Date, FinalDate, ClientId, Filters}).
    Verified live 2026-12-16: while the paged DRP query answers metadata
    with ZERO rows, this route serves the full table (InstrumentsEquities
    70,900 rows; InstrumentRegistration 269,577). THE THREE-WAY
    CONTRACT (the down-vs-empty split, live-verified 2026-12-17):

      - (columns, rows) when the values land — positional string rows
        (None → "", 108 → "108"), the sync engine's own insert
        contract;
      - _BDI_ANSWERED_EMPTY ONLY for the structurally VALID empty
        export ([1.0.0.9] openai P2 — the day-not-published signal):
        HTTP 200 + a dict + a valid columns array + a LIST-valued
        values that is EMPTY. A schema change, a proxy error object
        or a malformed 200 is NOT "the day is not published yet" —
        those answer None (the failure path below), so the ladder
        never walks back dates off a broken response;
      - None on transport failure (HTTP != 200 / exception /
        non-dict) AND on a structurally INVALID payload (missing
        columns / values not a list) — the failure and the empty are
        DIFFERENT verdicts now (the old code returned the empty
        sentinel for both).
    """
    try:
        resp = httpx.post(
            _BDI_EXPORT_URL,
            json={"Name": table_name, "Date": date_str,
                  "FinalDate": date_str, "ClientId": "", "Filters": {}},
            headers=_HEADERS, timeout=_BDI_EXPORT_TIMEOUT)
        if resp.status_code != 200:
            on_progress(f"[b3_sync] BDI export {table_name} → HTTP "
                        f"{resp.status_code}")
            return None
        data = resp.json()
    except Exception as e:
        on_progress(f"[b3_sync] BDI export {table_name} falhou "
                    f"({type(e).__name__})")
        return None
    if not isinstance(data, dict):
        return None
    cols = [c.get("name") for c in data.get("columns") or []
            if isinstance(c, dict) and c.get("name")]
    values = data.get("values")
    if not cols or not isinstance(values, list):
        # [1.0.0.9] openai P2 — a malformed HTTP-200 (no columns, or
        # values not a list — a schema change / a proxy's error object)
        # is a RESPONSE-CONTRACT FAILURE, not an unpublished date: the
        # honest answer is None so the ladder counts it as a transport
        # failure, never as a walk-back signal. Only the structurally
        # valid EMPTY list below keeps the answered-empty verdict.
        on_progress(f"[b3_sync] BDI export {table_name}: resposta "
                    "malformada (colunas/valores) — tratada como "
                    "falha, não como data não publicada")
        return None
    if not values:
        # [1.0.0.8-fix] HTTP 200 + a valid dict + a valid empty values
        # list — the day is simply not published yet (a DATE signal,
        # not a portal-down one; the old None here is what conflated
        # the two).
        return _BDI_ANSWERED_EMPTY
    rows: list[list[str]] = []
    for item in values:
        if isinstance(item, dict):
            rows.append(["" if item.get(c) is None else str(item.get(c, ""))
                         for c in cols])
        elif isinstance(item, (list, tuple)):
            vals = ["" if v is None else str(v) for v in item]
            if len(vals) < len(cols):
                vals += [""] * (len(cols) - len(vals))
            rows.append(vals[:len(cols)])
        else:
            continue
    if not rows:
        return _BDI_ANSWERED_EMPTY
    return cols, rows


def _fetch_catalog_dated(table_name: str, date_str: str,
                         max_back: int = 5,
                         on_progress: Callable[[str], None] = _PROGRESS,
                         ) -> tuple[str, list[str], list[list[str]]] | None:
    """[1.0.0.8-fix] The ladder's DATED core — the paged walk first
    (cheap when it works: the small tables answer within 500-take
    pages), the export route for the SAME date as its fallback, dates
    walked back on the export's ANSWERED_EMPTY. THE THREE SIGNALS
    (live-verified 2026-12-17):

      - rows from EITHER route → WIN: return them with the date;
      - the export's ANSWERED_EMPTY → the day is simply not published
        yet — a DATE signal: CONTINUE the walk (the primary trigger —
        the export answers {"values": []} before the evening pub);
      - the export's transport failure (HTTP != 200 / exception) →
        ALSO continue the walk, but remember the streak: TWO
        CONSECUTIVE export transport failures stop it (None) — the
        portal is down and walking more dates is wasted time (the
        paged route's own take-cap 400s made its failures meaningless
        as a down signal — only the export's are trustworthy).

    Returns (actual_date, columns, rows) | None — the date whose payload
    WON (the append-table sync's per-date replace needs the rows' OWN
    RptDt date, not the requested one). The ANSWERED_EMPTY sentinel
    never escapes: it is internal to this walk.
    """
    d = datetime.strptime(date_str, "%Y-%m-%d")
    export_failures = 0
    deadline = time.monotonic() + _BDI_LADDER_BUDGET_S
    for _ in range(max(1, max_back)):
        # [1.0.0.9] the budget check BEFORE each date attempt — a hung
        # portal burns 120 s (paged) + 300 s (export) per date; the walk
        # gives up honestly at the budget instead of grinding through
        # every back date (~14 min worst case before, ~10 min now).
        if time.monotonic() > deadline:
            on_progress(f"[b3_sync] BDI {table_name}: orçamento de "
                        f"{_BDI_LADDER_BUDGET_S:.0f}s esgotado — "
                        "desistindo do walk-back (a fonte volta a "
                        "tentar no próximo sync)")
            return None
        ds = d.strftime("%Y-%m-%d")
        got = fetch_bdi_table_paged(table_name, ds, on_progress)
        if got is not None:
            return (ds, *got)          # the cheap paged walk won
        exp = _bdi_export(table_name, ds, on_progress)
        if exp is _BDI_ANSWERED_EMPTY:
            export_failures = 0        # the portal ANSWERED — reset the streak
            d -= timedelta(days=1)    # the day is unpublished: walk back
            continue
        if exp is None:
            export_failures += 1
            if export_failures >= 2:
                # two consecutive export transport failures — the portal
                # is down; walking more dates is wasted time.
                return None
            d -= timedelta(days=1)
            continue
        return (ds, *exp)              # the export's rows won
    on_progress(f"[b3_sync] BDI {table_name}: sem linhas para "
                f"{date_str} e {max_back - 1} dias anteriores")
    return None


def fetch_bdi_catalog(table_name: str, date_str: str, max_back: int = 5,
                      on_progress: Callable[[str], None] = _PROGRESS,
                      ) -> tuple[list[str], list[list[str]]] | None:
    """[1.0.0.8-fix] THE LADDER — the paged walk first (cheap; the
    portal CAPS the take — live-verified: 500 → 200, 1000 → 500,
    ≥2000 → 400 — so the pages are 500 rows and the big catalogs
    exceed _BDI_MAX_PAGES and fall to the export route), the export
    route for the same date as its fallback, dates walked back on the
    export's ANSWERED_EMPTY (the day is simply not published — a date
    signal; two CONSECUTIVE export transport failures stop the walk:
    the portal is down). Returns (columns, rows) | None — the
    ANSWERED_EMPTY sentinel never escapes this contract.
    """
    got = _fetch_catalog_dated(table_name, date_str, max_back, on_progress)
    if got is None:
        return None
    _actual, columns, rows = got
    return columns, rows


def fetch_bdi_instruments(date_str: str,
                           on_progress: Callable[[str], None] = _PROGRESS,
                           ) -> tuple[list[str], list[list[str]]] | None:
    """[1.0.0.8] The compat wrapper the sync engine's rescue (and the
    1.0.0.7 pins) call — the equities catalog through the same
    paged→export ladder every BDI table now rides (signature and
    return contract unchanged from 1.0.0.7).
    """
    return fetch_bdi_catalog(BDI_INSTRUMENTS_TABLE, date_str, 5, on_progress)


def compose_from_cotahist(conn: sqlite3.Connection,
                           on_progress: Callable[[str], None] = _PROGRESS,
                           ) -> int:
    """The fresh-install fallback: build the instruments table from the
    synced cotahist's LATEST session (every TRADED instrument — symbol,
    ISIN, company name, the spec-derived category). Returns the number
    of composed rows (0 = cotahist itself is empty or unreadable).

    The columns are the consumers' own PRAGMA-adaptive subset (the
    🏷️ Ticker page and the Extra family probe the available columns);
    every row carries ``_fallback = 'cotahist-compose'`` so the
    degraded mode is NAMED in the data. The next successful BDI/CSV
    sync replaces the whole table (full_snapshot: True).
    """
    from data_sources.b3.cotahist.catalog import db_path as cotahist_path
    try:
        cp = cotahist_path()
        if not cp.exists():
            return 0
        from data_sources._base.catalog import connect as _base_connect
        src = _base_connect(cp, "Instruments", read_only=True)
        src.row_factory = sqlite3.Row
    except Exception as e:
        on_progress(f"[b3_sync] cotahist ilegível para o fallback ({e})")
        return 0
    try:
        row = src.execute(
            "SELECT MAX(refdate) AS latest FROM cotahist").fetchone()
        latest = row["latest"] if row else None
        if not latest:
            return 0
        # One row per symbol from the latest session (the cotahist file
        # carries one record per market/BDI — GROUP BY collapses them).
        cur = src.execute(
            "SELECT symbol AS tk, MAX(isin) AS isin, "
            "MAX(corp_name) AS corp, MAX(spec_code) AS spec "
            "FROM cotahist WHERE refdate = ? GROUP BY symbol "
            "ORDER BY symbol", (latest,))
        rows_src = cur.fetchall()
    except sqlite3.Error as e:
        on_progress(f"[b3_sync] cotahist falhou no fallback ({e})")
        return 0
    finally:
        try:
            src.close()
        except Exception:
            pass

    # The compose inserts through the SAME schema machinery a real sync
    # uses (catalog.ensure_schema) — the column set is the fallback's
    # own, every consumer PRAGMA-adapts.
    from data_sources.b3.api.catalog import ensure_schema
    cols = ["TckrSymb", "ISIN", "CrpnNm", "SctyCtgyNm", "SctyDs",
            "RptDt", "_fallback"]
    ensure_schema(conn, "instruments", cols)

    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    batch: list[tuple] = []
    for r in rows_src:
        spec = (r["spec"] or "").strip()
        # The spec's own first token is the honest category the cotahist
        # carries ("PN N2" → "PN", "ON NM" → "ON", "CI" → "CI").
        ctgy = spec.split()[0] if spec else ""
        batch.append((str(r["tk"] or ""), str(r["isin"] or ""),
                      str(r["corp"] or ""), ctgy, spec, str(latest),
                      "cotahist-compose", now))
    try:
        conn.execute("DELETE FROM instruments")
        conn.executemany(
            "INSERT INTO instruments (TckrSymb, ISIN, CrpnNm, "
            "SctyCtgyNm, SctyDs, RptDt, _fallback, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", batch)
        conn.commit()
    except sqlite3.Error as e:
        try:
            conn.rollback()
        except Exception:
            pass
        on_progress(f"[b3_sync] fallback insert falhou ({e})")
        return 0
    on_progress(f"[b3_sync] instruments composed from cotahist "
                f"{latest}: {len(batch):,} rows (fallback mode — a real "
                f"catalog sync replaces the whole table)")
    return len(batch)


def instruments_has_rows(conn: sqlite3.Connection) -> bool:
    """True when the local instruments table exists AND has rows (the
    compose only ever seeds a fresh install)."""
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM instruments").fetchone()
        return bool(row and row["n"])
    except sqlite3.Error:
        return False

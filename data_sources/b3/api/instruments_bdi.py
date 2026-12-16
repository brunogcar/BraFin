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
from typing import Any, Callable

import httpx

from data_sources.b3.api.catalog import API_BASE

# The BDI paging API (POST, JSON body) — the portal's own Data layer
# (the route + shapes extracted from the SPA's main bundle:
# GetTablePagedV2 → serverUrl + "/table/{name}/{date}/{dateFn}/{page}/{take}").
BDI_TABLE_URL = f"{API_BASE}/bdi/table"

# The equities instrument catalog — the InstrumentsConsolidated successor
# ("Cadastro de instrumentos"; verified: 31 columns, the retired file's
# own family — RptDt/TckrSymb/Asst/AsstDesc/SgmtNm/MktNm/SctyCtgyNm/…
# /ISIN/CFICd/…, id 526).
BDI_INSTRUMENTS_TABLE = "InstrumentsEquities"

# The POST body carries the filters; the plain full-table read is {}.
# The take is the page size the portal itself uses (5000 is well under
# the portal's own large-take behavior; the full catalog ≈ a few pages).
_BDI_TAKE = 5000
_BDI_MAX_PAGES = 80          # 80 × 5000 = 400k rows cap (catalog ~169k)
_BDI_TIMEOUT = 120.0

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


def _bdi_page(date_str: str, page: int) -> tuple[list[str], list[list[str]], int] | None:
    """One BDI page → (columns, rows, page_count); None on any failure.

    The row items are DEFENSIVELY parsed: the portal's own renderer
    consumes positional lists aligned with ``table.columns``, but a
    dict-shaped row (keyed by column name) answers too — either shape
    lands as a positional list of strings, the sync engine's own
    insert contract.
    """
    url = (f"{BDI_TABLE_URL}/{BDI_INSTRUMENTS_TABLE}/"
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
            rows.append([str(item.get(c, "")) for c in cols])
        elif isinstance(item, (list, tuple)):
            vals = [str(v) for v in item]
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


def fetch_bdi_instruments(date_str: str,
                           on_progress: Callable[[str], None] = _PROGRESS,
                           ) -> tuple[list[str], list[list[str]]] | None:
    """The instrument catalog from the BDI paging API, or None.

    Walks page 0 → pageCount (a 0 pageCount with rows is the single-
    page shape); the catalog is a full daily snapshot, so the caller
    replaces the local table wholesale (full_snapshot semantics).
    """
    first = _bdi_page(date_str, 0)
    if first is None:
        return None
    cols, rows, page_count = first
    if not rows:
        on_progress(f"[b3_sync] BDI respondeu vazio para {date_str}")
        return None
    pages = max(1, page_count) if page_count else 1
    pages = min(pages, _BDI_MAX_PAGES)
    for page in range(1, pages):
        nxt = _bdi_page(date_str, page)
        if nxt is None:
            return None           # a partial catalog is worse than none
        _c, page_rows, _pc = nxt
        rows.extend(page_rows)
        on_progress(f"[b3_sync] BDI página {page + 1}/{pages} "
                    f"({len(rows):,} linhas)")
    return cols, rows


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
        src = sqlite3.connect(f"file:{cp}?mode=ro", uri=True)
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

"""data_sources/b3/api/sync_engine.py -- Sync B3 data via CSV bulk download.

[v2.0] COMPLETE REWRITE — replaced the paginated JSON API (2,283 requests,
20 rows/page, 4 columns, 22-minute sync with server-side throttling) with
a 2-step CSV bulk download (1 request, ALL rows, ALL columns, ~1-3s).

The 2-step flow:
  Step 1: GET /api/download/requestname?fileName={table}&date={date}
    → JSON: {"token": "...", "file": {"name": "...", "extension": ".csv"}}

  Step 2: GET /api/download/?token={token}
    → Full CSV file (semicolon-separated, 17-52 columns, 633-169K rows)

CRITICAL: The download URL is /api/download/ (with trailing slash). Without
the trailing slash, B3 returns an HTML consent page instead of the CSV.

CSV format:
  - Semicolon-separated (;)
  - ISO-8859-1 encoding (has Portuguese accents)
  - 3 of the 4 CSV-family tables have a "Status do Arquivo: Final" line before the header
    (derivatives does NOT — its first line IS the header)
  - No quoting/escaping needed (B3 doesn't embed semicolons in values)

Performance comparison (derivatives, 2026-08-21):
  Old (JSON pagination): 2,283 requests, 13,980 rows, 4 columns, 1,331s
  New (CSV bulk):        1 request,     45,653 rows, 17 columns, 0.9s
  Speedup:               1,477x faster, 3.3x more rows, 4.25x more columns

FUTURE: B3 announced the BDI portal (https://arquivos.b3.com.br/bdi/tabelas)
as the replacement for the public data pages, with the "Quadro Analítico das
Posições em Aberto" expected from 2026-06-30. If the /api/download endpoint
is decommissioned, investigate the BDI portal as the replacement.
(Discovered by ChatGPT during the 2026-08-24 code review.)
"""

from __future__ import annotations

import csv
import io
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from typing import Any

import httpx

from core.tracer import tracer
from data_sources.b3.api.catalog import (
    DOWNLOAD_TOKEN_URL, DOWNLOAD_CSV_URL,
    B3_TABLES, db_path, connect, ensure_schema,
)

# Browser-like headers (B3's WAF rejects bare bot UAs with HTTP 400).
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/127.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Origin": "https://arquivos.b3.com.br",
    "Referer": "https://arquivos.b3.com.br/",
}

# CSV encoding: B3 uses ISO-8859-1 (Latin-1) for Portuguese accents.
_CSV_ENCODING = "iso-8859-1"


def _progress(msg: str) -> None:
    """Print progress to stderr (flushed)."""
    print(msg, file=sys.stderr, flush=True)


def sync(
    table: str = "instruments",
    date_str: str = "",
    force: bool = False,
    trace_id: str = "",
) -> dict:
    """Download B3 data via the CSV bulk download API.

    Args:
        table: instruments, trades, after_hours, derivatives. Default: instruments.
        date_str: YYYY-MM-DD. Default: today (falls back up to 7 days).
        force: Re-download even if sync_state says complete.
        trace_id: Tracer ID.

    Returns:
        Dict with sync status, row count, column count, elapsed time.
    """
    tid = trace_id or ""

    if table not in B3_TABLES:
        return {"status": "error",
                "error": f"Unknown table '{table}'. Available: {list(B3_TABLES.keys())}"}

    if not date_str:
        date_str = datetime.now().strftime("%Y-%m-%d")
        _user_specified_date = False
    else:
        _user_specified_date = True

    # [1.0.0.8] the BDI-only tables carry no legacy api_name — the
    # bdi_table (or the key itself) names the portal route instead.
    api_name = (B3_TABLES[table].get("api_name")
                or B3_TABLES[table].get("bdi_table") or table)
    _progress(f"[b3_sync] Syncing {table} ({api_name}) for {date_str}")

    conn = connect(table, read_only=False)
    try:
        _ensure_sync_state_table(conn)

        # ── Resume check: is this date already synced? ────────────────────
        if not force:
            existing = conn.execute(
                "SELECT * FROM sync_state WHERE table_name=? AND date=?",
                (table, date_str),
            ).fetchone()
            if existing and existing["row_count"] > 0:
                _progress(f"[b3_sync] {table} for {date_str} already synced ({existing['row_count']:,} rows) — skipping (use force=True to re-download)")
                return {
                    "status": "skipped",
                    "table": table, "date": date_str,
                    "rows": existing["row_count"],
                    "synced_at": existing["synced_at"],
                }

        # ── [1.0.0.8] BDI-ONLY TABLES — no legacy CSV file exists ─────
        # (the derivatives/fixed-income registrations and the lending
        # positions were BORN on the BDI portal). Straight to the
        # paged→export ladder; the same _upsert_table lands them.
        # [1.0.0.23] BDI-PREFERRED TABLES — same route: the legacy file
        # exists but serves ANOTHER tape (after_hours: the file's 55
        # rows/day are the DERIVATIVES after-market, not the equities
        # after-hours this table owns — see the catalog's own note), so
        # the CSV walk is skipped exactly like the born-BDI tables.
        if B3_TABLES[table].get("bdi_only") \
                or B3_TABLES[table].get("bdi_preferred"):
            # [1.0.0.26] the operator's escape for the zero-on-a-
            # populated-day guard rides only the EXACT-DATE forced
            # sync (sync(force=True, date_str=D) — the explicit ask
            # that a portal-rewritten date be taken at its word); every
            # automatic path (the startup walk · the daily sync · the
            # backfill) keeps the guard.
            return _bdi_only_sync(conn, table, date_str,
                                  _user_specified_date,
                                  allow_zero_wipe=(force
                                                   and _user_specified_date))

        # ── Step 1: Get the download token ────────────────────────────────
        # B3 publishes trade data with a delay — today's data is usually
        # not available until the next business day. Try up to 7 days back.
        # [1.0.0.7] FOR INSTRUMENTS the legacy file itself is GONE (B3
        # retired InstrumentsConsolidated from this endpoint around
        # 2026-11-14 — verified live: HTTP 400 for every date while
        # TradeInformationConsolidated still answers tokens), so the
        # no-token exits below hand instruments over to the rescue: the
        # BDI successor first, the cotahist compose for a fresh install
        # (see data_sources/b3/api/instruments_bdi.py).
        token = None
        actual_date = date_str

        while True:
            token = _get_download_token(api_name, actual_date)
            if token:
                break

            if _user_specified_date:
                # User specified a date — don't fall back.
                if table == "instruments":
                    # [1.0.0.8] the ORIGINAL date (the ladder walks
                    # back internally — the old call passed the
                    # walked-back date, asking the BDI for the OLDEST
                    # day).
                    # [1.0.0.9] max_back=1 here too (deepseek P3-1 —
                    # the exact-date contract the bdi_only tables own).
                    res = _instruments_rescue(conn, date_str,
                                              user_specified=True)
                    if res is not None:
                        return res
                # [1.0.0.9] THE BDI FALLBACK for the CSV tables — the
                # legacy download started refusing (401) a bare
                # client; the portal successor serves the same data.
                res = _bdi_fallback_sync(conn, table, date_str,
                                         _user_specified_date)
                if res is not None:
                    return res
                return {"status": "no_data", "table": table, "date": actual_date,
                        "error": f"B3 API returned no data for {actual_date}. "
                                 f"Market may be closed or data not yet published."}

            # Try yesterday, etc.
            # [1.0.0.8] THE LOG'S OWN DATE (the user's report: the walk
            # printed the ORIGINAL date on every line — "No data for
            # 2026-12-16" while trying 12-15, 12-14…; the line now
            # names the date that just FAILED).
            tried_date = actual_date
            dt = datetime.strptime(actual_date, "%Y-%m-%d") - timedelta(days=1)
            actual_date = dt.strftime("%Y-%m-%d")
            # [1.0.0.36] THE TABLE RIDES THE WALK LINE (the user's
            # startup log: four force-syncs walk in PARALLEL, and a
            # bare "No data for 2026-12-19, trying 2026-12-18" under a
            # "[b3_sync] Syncing lending_balance" banner told the
            # reader WHOSE walk it was only until the next thread's
            # line interleaved — the line names its own table now.
            _progress(f"[b3_sync] {table}: no data for {tried_date}, "
                      f"trying {actual_date}")
            if actual_date < (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d"):
                if table == "instruments":
                    # [1.0.0.8] the ORIGINAL date here too — the BDI
                    # catalog is a snapshot; ask for the newest day.
                    res = _instruments_rescue(conn, date_str)
                    if res is not None:
                        return res
                # [1.0.0.9] THE BDI FALLBACK (the 7-day walk found no
                # token — the CSV side is down for every date).
                res = _bdi_fallback_sync(conn, table, date_str,
                                         _user_specified_date)
                if res is not None:
                    return res
                return {"status": "no_data", "table": table, "date": date_str,
                        "error": "No data from B3 API for any date tried (today + 7 days back)."}

        # ── Step 2: Download the CSV ───────────────────────────────────────
        _progress(f"[b3_sync] Downloading CSV for {actual_date}...")
        t0 = time.time()
        csv_text = _download_csv(token)
        elapsed_download = time.time() - t0

        if not csv_text:
            # [1.0.0.9] THE BDI FALLBACK — the token answered but the
            # CSV download came back EMPTY (the 401 refusal, live-
            # verified 2026-12-17): the portal successor serves the
            # same day's rows through the paged→export ladder.
            res = _bdi_fallback_sync(conn, table, actual_date,
                                     _user_specified_date)
            if res is not None:
                return res
            return {"status": "error", "table": table, "date": actual_date,
                    "error": "CSV download returned empty response."}

        # ── Parse the CSV ──────────────────────────────────────────────────
        columns, rows, file_status = _parse_csv(csv_text)

        if not columns:
            return {"status": "error", "table": table, "date": actual_date,
                    "error": "CSV has no column header."}

        # [v3 fix] Skip partial data — keep previous full sync.
        # B3 marks intraday snapshots as "Parcial" and end-of-day as "Final".
        # If we sync partial data, we lose the complete previous day's data
        # (the DELETE wipes it, then the INSERT puts partial data in).
        if file_status == "Parcial":
            _progress(f"[b3_sync] Skipping {table} for {actual_date} — data is Parcial (market hours). Previous full sync preserved.")
            # Check if we already have data for this date from a previous Final sync
            existing = conn.execute(
                "SELECT * FROM sync_state WHERE table_name=? AND date=?",
                (table, actual_date),
            ).fetchone()
            if existing and existing["row_count"] > 0:
                return {
                    "status": "skipped_partial",
                    "table": table, "date": actual_date,
                    "rows": existing["row_count"],
                    "synced_at": existing["synced_at"],
                    "message": "Data is Parcial — keeping previous Final sync.",
                }
            # No previous data — try yesterday
            if not _user_specified_date:
                dt = datetime.strptime(actual_date, "%Y-%m-%d") - timedelta(days=1)
                prev_date = dt.strftime("%Y-%m-%d")
                _progress(f"[b3_sync] No previous Final sync for {actual_date}, trying {prev_date}")
                token = _get_download_token(api_name, prev_date)
                if token:
                    csv_text = _download_csv(token)
                    if csv_text:
                        columns, rows, file_status = _parse_csv(csv_text)
                        if file_status == "Parcial":
                            _progress(f"[b3_sync] {prev_date} is also Parcial — skipping")
                            return {"status": "skipped_partial", "table": table,
                                    "date": actual_date, "rows": 0,
                                    "message": "No Final data available."}
                        actual_date = prev_date
                if not columns:
                    return {"status": "no_data", "table": table, "date": actual_date,
                            "error": "No Final data found."}
            else:
                return {"status": "skipped_partial", "table": table,
                        "date": actual_date, "rows": 0,
                        "message": "Data is Parcial — use force=True after market close."}

        _progress(f"[b3_sync] CSV parsed: {len(rows):,} rows, {len(columns)} columns, status={file_status or 'N/A'} ({elapsed_download:.1f}s download)")

        res = _upsert_table(conn, table, columns, rows, actual_date,
                            file_status,
                            allow_zero_wipe=(force
                                             and _user_specified_date))
        # [1.0.0.20] THE HISTORICAL BACKFILL rides the CSV success too
        # — the CSV stays primary, the BDI fills the table's missing
        # earlier pregões (the same rescue ladder, per date). Never on
        # a user-specified date (the exact-date contract) or a partial
        # file (the skipped-partial returns own their own paths above).
        if res.get("status") == "ok":
            _bdi_history_backfill(conn, table, actual_date,
                                  _user_specified_date)
        return res

    except Exception as e:
        return {"status": "error", "table": table, "date": date_str, "error": str(e)}
    finally:
        conn.close()


# ── [1.0.0.7] the shared insert path + the instruments rescue ───────────────

def _upsert_table(conn: sqlite3.Connection, table: str, columns: list[str],
                  rows: list[list[str]], actual_date: str,
                  file_status: str = "Final",
                  allow_zero_wipe: bool = False) -> dict:
    """[1.0.0.7] The shared create-schema + replace/append + sync_state
    path — extracted verbatim from sync()'s CSV flow so the BDI
    instruments route lands through the SAME machinery (the atomic
    full-snapshot replace, the per-date refresh for the append tables,
    the honest row_count state). ``file_status`` is the CSV's own
    Status-do-Arquivo line; the BDI route passes the default "Final"
    (a BDI page IS the published snapshot)."""
    # [v2 fix] ensure_schema now handles schema migration (adds missing
    # columns via ALTER TABLE ADD COLUMN). This fixes the "no such column"
    # error when upgrading from the old 4-column JSON API schema.
    ensure_schema(conn, table, columns)
    db_table = B3_TABLES[table]["table"]

    # [1.0.0.23] THE INGEST-SIDE FAMILY FILTER — the flagged catalog-
    # history tables (extra_catalog · futures_catalog) keep only their
    # own families' rows; every other table has no flag and passes
    # through untouched. Applied HERE (the one landing path every
    # flow rides — the CSV sync · the bdi_only sync · the backfill ·
    # the upgrade walk), so no landing can forget it.
    # [1.0.0.24] THE FILTERED-EMPTY LANDING GUARD (the 1.0.0.23
    # reviews' shared P2 — the silent wipe): a flagged table whose
    # filter answers ``None`` NEVER reaches the DELETE — the old order
    # would have wiped the date and landed ZERO rows as an honest-
    # looking "ok" (row_count=0 in sync_state, every read after it
    # empty). The fail-closed verdict (missing filter columns — and
    # [1.0.0.25] a zero-row payload at all) answers skipped_partial
    # with the day PRESERVED; the anomaly surfaces in the log, the
    # next sync retries. The unflagged tables keep the plain
    # append/replace contract (a published day with zero rows is a
    # legitimate landing there — the trades family's holiday, the
    # full-snapshot branch's own Final/non-empty guard standing ahead
    # of this one).
    # [1.0.0.25] THE HONEST ZERO-LISTING SESSION (the 1.0.0.24
    # reviews' shared P2, the second half — "preserving old data and
    # recording a valid empty session are two different
    # requirements"): a flagged table whose filter answers ``[]``
    # (the VALID-EMPTY verdict — the columns were there, the rows
    # came, none belong to the family) now FALLS THROUGH and lands
    # the day as a recorded row_count=0 session — the per-date delete
    # (the day's stale rows go, the honest empty replaces them) + the
    # sync_state row. The history can answer "what was listed on that
    # pregão" with the recorded zero, the final Retirados event
    # survives, and the backfill's have-gate (which reads the
    # row_count=0 sync_state rows too, this round) never re-walks it.
    rows = _bdi_row_filter_rows(table, columns, rows)
    if B3_TABLES[table].get("bdi_row_filter"):
        # [1.0.0.28] THE FORCED EXACT-DATE ESCAPE PIERCES THE NONE
        # VERDICTS (z.ai's P2 on the 1.0.0.27 round): the drift
        # guard's own log line and API.md both promise "force o pregão
        # exato para gravar o zero" as the operator's exit for EVERY
        # fence, but this branch never looked at allow_zero_wipe — the
        # pasted escape command answered skipped_partial AGAIN, forever
        # (the documented repair no code path performs, the exact
        # anti-pattern the 1.0.0.26 belt fix named). On the forced
        # path the operator has explicitly accepted the zero: the
        # fail-closed verdict converts to the honest recorded zero-row
        # session (the per-date delete below empties the day, the
        # sync_state row carries 0). Every automatic path (the startup
        # walk · the daily sync · the backfill) keeps the fence.
        if rows is None and allow_zero_wipe:
            _progress(
                f"[b3_sync] {table}: veredito fail-closed sobreposto pelo "
                f"sync exato forçado — o zero explícito do operador "
                f"grava ({actual_date})")
            rows = []
        if rows is None:
            _progress(
                f"[b3_sync] Keeping previous {table} for {actual_date} — "
                f"the family filter emptied the payload.")
            existing = conn.execute(
                "SELECT * FROM sync_state WHERE table_name=? AND date=?",
                (table, actual_date),
            ).fetchone()
            return {
                "status": "skipped_partial",
                "table": table, "date": actual_date,
                "rows": (existing["row_count"] if existing else 0),
                "message": ("A flagged table never lands a payload it cannot "
                            "filter — the fail-closed verdict (columns "
                            "missing, the catalog answering no rows at all, "
                            "or [1.0.0.26] a payload whose category "
                            "vocabulary the classifier no longer knows) "
                            "preserved the day."),
            }
        if not rows and not allow_zero_wipe:
            # [1.0.0.26] THE ZERO-ON-A-POPULATED-DAY GUARD (claude 1's
            # P3-4 · claude 2's P2 · deepseek's P2 — the residual the
            # 1.0.0.25 valid-empty turn left): a [] verdict on a date
            # whose rows ALREADY stand would run the per-date DELETE
            # and land a zero-row session the have-gate then owns
            # forever — indistinguishable, at the landing, from a
            # TRUNCATED page or a renamed category family wiping a
            # good day. The honest zero-listing session is a FRESH
            # date's verdict (nothing to lose, the recorded zero is
            # the answer); a populated date's [] is SUSPECT — the day
            # is preserved, the landing answers skipped_partial, the
            # next sync retries, and the operator's escape is the
            # exact-date forced sync (allow_zero_wipe — the explicit
            # ask that a portal-rewritten date be taken at its word).
            # [1.0.0.27] NO columns[0] FALLBACK (deepseek's P2-2 on
            # the 1.0.0.26 round): the old prev-count fell back to
            # the table's FIRST column when RptDt was absent — an
            # arbitrary column (TckrSymb LIKE '2026-12-22%' answers 0
            # on a full-snapshot table), so the guard PASSED exactly
            # where a wipe is most expensive. A flagged table without
            # RptDt cannot prove its day populated — and cannot prove
            # the [] honest either — so it fails closed: no zero
            # lands without the operator's explicit escape.
            if "RptDt" not in columns:
                _progress(
                    f"[b3_sync] {table}: veredito de listagem ZERO sem a "
                    f"coluna RptDt para conferir o dia — payload não "
                    f"pousa (fail-closed; o zero de uma tabela sem data "
                    f"só grava com um sync exato forçado)")
                return {
                    "status": "skipped_partial",
                    "table": table, "date": actual_date,
                    "rows": 0,
                    "message": ("A flagged table without a RptDt column "
                                "cannot prove the zero verdict honest — "
                                "the old arbitrary columns[0] count is "
                                "gone (deepseek's P2 on 1.0.0.26), so "
                                "the day is preserved (force an "
                                "exact-date sync to record the zero: "
                                "python -c \"from "
                                "data_sources.b3.api.sync_engine import "
                                "sync; sync(" + repr(table) + ", "
                                "force=True, date_str=" + repr(actual_date)
                                + ")\")."),
                }
            try:
                prev = conn.execute(
                    f"SELECT COUNT(*) FROM {db_table} "
                    f"WHERE RptDt LIKE ?",
                    (f"{actual_date}%",)).fetchone()[0]
            except Exception:
                prev = 0
            # [1.0.0.27] THE SUSPECT-ZERO MARKER (claude 1's edge on
            # the 1.0.0.26 guards — "a rename with a known category
            # still in the payload, landing on a fresh date, records a
            # false zero session; the populated-day guard only
            # protects days that already have rows"): a FRESH date's
            # zero still lands (the 1.0.0.25 contract), but it lands
            # MARKED — the previous recorded session's row_count says
            # what the family last printed, and a fall to zero from a
            # populated session names the suspicion in the log (the
            # drift guard owns unknown tokens; this marker owns the
            # KNOWN-vocabulary payload whose family emptied anyway).
            try:
                prev_session = conn.execute(
                    "SELECT row_count FROM sync_state "
                    "WHERE table_name=? AND date<? "
                    "ORDER BY date DESC LIMIT 1",
                    (table, actual_date)).fetchone()
                prev_count = int((prev_session or [0])[0] or 0)
            except Exception:
                prev_count = 0
            if prev:
                _progress(
                    f"[b3_sync] {table}: veredito de listagem ZERO para "
                    f"{actual_date} SOBRE {prev} linhas existentes — dia "
                    f"PRESERVADO (uma página truncada ou um vocabulário "
                    f"renomeado não pode apagar um pregão bom; a sessão "
                    f"zero honesta grava-se em data nova, ou com um sync "
                    f"exato forçado)")
                return {
                    "status": "skipped_partial",
                    "table": table, "date": actual_date,
                    "rows": int(prev),
                    "message": ("The valid-empty verdict landed on a date "
                                "that already carries rows — a truncated "
                                "page or a renamed category is "
                                "indistinguishable from a genuine zero, "
                                "so the day is preserved and the next "
                                "sync retries (force an exact-date sync "
                                "to record the zero: python -c "
                                "\"from data_sources.b3.api.sync_engine "
                                "import sync; sync(" + repr(table)
                                + ", force=True, date_str="
                                + repr(actual_date) + ")\")."),
                }
            if prev_count > 0:
                _progress(
                    f"[b3_sync] {table}: ZERO em data NOVA ({actual_date})"
                    f" depois de uma sessão de {prev_count} linhas — "
                    f"SUSPEITO mas gravado (o registro honesto é o "
                    f"contrato; se for renomeação/truncamento, o "
                    f"próximo sync re-tenta e o drift guard aponta os "
                    f"tokens)")

    # [v2.2.1.1] FULL-SNAPSHOT TABLES DELETE EVERYTHING — the B3
    # instruments CSV is the WHOLE catalog each day (never a per-date
    # delta); a full-table DELETE + the whole-file INSERT is the honest
    # replace for a snapshot file; the RptDt-keyed append tables (trades
    # / after_hours / derivatives) keep the per-date refresh.
    # [v2.2.1.2] THE ATOMIC REPLACE (deepseek #3 / openai): the full-
    # snapshot replace requires a FINAL non-empty payload first, then
    # DELETE + INSERT land in ONE transaction with a rollback on any
    # failure.
    if B3_TABLES[table].get("full_snapshot"):
        if file_status != "Final" or not rows:
            _progress(
                f"[b3_sync] Keeping previous {table} snapshot — the "
                f"payload is not a Final one (status="
                f"{file_status or 'N/A'}, rows={len(rows)}).")
            existing = conn.execute(
                "SELECT * FROM sync_state WHERE table_name=? AND date=?",
                (table, actual_date),
            ).fetchone()
            return {
                "status": "skipped_partial",
                "table": table, "date": actual_date,
                "rows": (existing["row_count"] if existing else 0),
                "message": ("A full-snapshot table only replaces on a "
                            "Final non-empty file — previous snapshot "
                            "preserved."),
            }
        conn.execute(f"DELETE FROM {db_table}")
    else:
        date_col = "RptDt" if "RptDt" in columns else columns[0]
        # [1.0.0.21] THE PREFIX DELETE (claude 1's P3): every RptDt shape
        # these tables carry STARTS with the ISO date (the injected
        # column = the bare date; the native BDI = ISO date or ISO
        # datetime; the legacy CSV = ISO date), so the per-date delete
        # matches the PREFIX — a leading '%' could never use an index.
        conn.execute(f"DELETE FROM {db_table} WHERE {date_col} LIKE ?",
                     (f"{actual_date}%",))

    # Bulk insert in the SAME transaction as the DELETE above (the
    # [v2.2.1.2] atomic replace — one commit for both).
    col_str = ", ".join(columns) + ", _ingested_at"
    placeholders = ", ".join(["?"] * (len(columns) + 1))
    insert_sql = f"INSERT INTO {db_table} ({col_str}) VALUES ({placeholders})"

    now = datetime.now().isoformat()
    n_cols = len(columns)
    batch = []
    for row in rows:
        # Pad/truncate to match column count
        vals = list(row) + [""] * (n_cols - len(row))
        vals = vals[:n_cols] + [now]
        batch.append(tuple(vals))

    t_insert = time.time()
    try:
        conn.executemany(insert_sql, batch)
        conn.commit()
    except Exception as exc:
        # the atomic replace's rollback — a failed INSERT never
        # leaves the post-DELETE/pre-INSERT state standing.
        try:
            conn.rollback()
        except Exception:
            pass
        return {"status": "error", "table": table,
                "date": actual_date,
                "error": f"Insert failed after delete — rolled back: {exc}"}
    elapsed_insert = time.time() - t_insert

    total_rows = len(batch)

    # ── Record sync state ──────────────────────────────────────────
    synced_at = datetime.now().isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO sync_state "
        "(table_name, date, synced_at, row_count, page_count, last_page) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (table, actual_date, synced_at, total_rows, 1, 1),
    )
    conn.commit()

    _progress(f"[b3_sync] Done: {total_rows:,} rows in {elapsed_insert:.1f}s "
              f"(insert {elapsed_insert:.1f}s)")
    return {
        "status": "ok",
        "table": table,
        "date": actual_date,
        "rows": total_rows,
        "columns": len(columns),
        "synced_at": synced_at,
        "elapsed_s": round(elapsed_insert, 1),
        "insert_s": round(elapsed_insert, 1),
    }


def _bdi_inject_rptdt(table: str, columns: list[str],
                      rows: list[list[str]],
                      actual: str) -> tuple[list[str], list[list[str]]]:
    """[1.0.0.12] THE RptDt INJECTION — the BDI tables whose legacy
    family keyed by RptDt (derivatives → OpenPositionsEquities; the
    lending chapter's BTBTrade/Renewals) carry NO session-date column
    of their own: the portal answers the rows for a REQUESTED date and
    the date lives in the request, not the payload. The per-date
    append delete (``DELETE … WHERE RptDt LIKE ?``) and the readers'
    one-snapshot contract (``max(RptDt)`` + the equality filter) both
    need the column — the ladder's WINNING date (the day whose payload
    actually landed) rides every row as a prepended RptDt column.
    Tables whose BDI answers already carry RptDt (trades family) or
    whose own date column serves the reads pass through untouched."""
    entry = B3_TABLES.get(table) or {}
    if (not entry.get("bdi_inject_rptdt")
            or "RptDt" in columns):
        return columns, rows
    _progress(f"[b3_sync] BDI {entry.get('bdi_table') or table}: "
              f"coluna RptDt injetada (data de {actual} — a tabela "
              f"BDI não carrega a sessão própria)")
    return (["RptDt"] + list(columns),
            [[actual] + list(r) for r in rows])


def _instruments_rescue(conn: sqlite3.Connection, date_str: str,
                         user_specified: bool = False) -> dict | None:
    """[1.0.0.7] THE INSTRUMENTS' OWN EXITS — the legacy
    InstrumentsConsolidated file is retired, so a no-token sync tries,
    in order:

      1. THE BDI SUCCESSOR — the portal's InstrumentsEquities pages
         (the same column family; the full catalog as a snapshot). A
         successful walk replaces the table wholesale through the SAME
         _upsert_table the CSV flow uses (full_snapshot semantics).
      2. THE COTAHIST COMPOSE — only when the local table is EMPTY (a
         fresh install: the user's diagnostics — "tabelas ausentes:
         instruments" / "fontes jamais sincronizadas"). The composed
         rows carry `_fallback = 'cotahist-compose'` — the degraded
         mode is named in the data, and the diagnostics' "never synced"
         row ends the day SYNCED (an honest one).

    [1.0.0.8] the rescue now receives the ORIGINAL date (the ladder
    walks back internally — the old call passed the walked-back date,
    asking the BDI for the OLDEST day).

    [1.0.0.9] deepseek P3-1 — the max_back the B3_TABLES catalog's own
    bdi_only rule owns ("a user-specified date is honored exactly —
    max_back=1") now applies HERE too: the old call always passed
    max_back=5, so a user-specified instruments date could silently
    land a different day's catalog. The default (no date given) keeps
    the 5-day walk — the freshest published catalog wins.

    Returns None when neither path yields rows (the caller's own
    no_data answer rides — a machine with an EXISTING instruments
    table keeps its catalog; only the date's refresh failed).
    """
    from data_sources.b3.api import instruments_bdi as bdi
    max_back = 1 if user_specified else 5
    try:
        got = bdi.fetch_bdi_catalog(
            bdi.BDI_INSTRUMENTS_TABLE, date_str, max_back)
    except Exception as e:
        _progress(f"[b3_sync] BDI instruments falhou ({type(e).__name__}: {e})")
        got = None
    if got is not None:
        columns, rows = got
        _progress(f"[b3_sync] BDI instruments: {len(rows):,} rows, "
                  f"{len(columns)} columns — full snapshot replace")
        return _upsert_table(conn, "instruments", columns, rows, date_str)
    if not bdi.instruments_has_rows(conn):
        n = bdi.compose_from_cotahist(conn)
        if n:
            synced_at = datetime.now().isoformat()
            conn.execute(
                "INSERT OR REPLACE INTO sync_state "
                "(table_name, date, synced_at, row_count, page_count, last_page) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("instruments", date_str, synced_at, n, 1, 1))
            conn.commit()
            return {
                "status": "ok",
                "table": "instruments",
                "date": date_str,
                "rows": n,
                "source": "cotahist-compose",
                "synced_at": synced_at,
                "message": ("O arquivo InstrumentsConsolidated saiu do ar "
                            "(o BDI é o sucessor); a tabela foi composta do "
                            "cotahist sincronizado — o próximo catálogo real "
                            "substitui tudo."),
            }
    return None


def _bdi_only_sync(conn: sqlite3.Connection, table: str, date_str: str,
                   user_specified: bool,
                   allow_zero_wipe: bool = False) -> dict:
    """[1.0.0.8] The BDI-only tables' own sync path — no legacy CSV
    file exists for them (they were born on the BDI portal). The paged→
    export ladder with the date walk-back, then the SAME _upsert_table
    every flow lands through. A user-specified date is honored exactly
    (max_back=1); the default walks back up to 8 days (the BDI
    publishes after the close — today's row lands in the evening).

    [1.0.0.9] openai P3 — the DATE every BDI-only table records is the
    WINNING data date (the one whose payload the ladder actually
    landed), including the full-snapshot tables: the docstring used
    to say the snapshot tables took the REQUESTED date — the code
    always passed `actual`, and that is the honest metadata (the
    rows' own RptDt day is what the table now carries; the per-date
    replace deletes by it too). The full-snapshot REPLACE itself is
    unchanged — the whole table is swapped, whatever date won.
    """
    from data_sources.b3.api import instruments_bdi as bdi
    bdi_name = B3_TABLES[table]["bdi_table"]
    max_back = 1 if user_specified else 8
    got = bdi._fetch_catalog_dated(bdi_name, date_str, max_back)
    if got is None:
        return {"status": "no_data", "table": table, "date": date_str,
                "error": ("O portal BDI não respondeu linhas para "
                          f"{date_str} (paged nem export).")}
    actual, columns, rows = got
    # [1.0.0.12] the no-own-date BDI tables (BTBTrade/Renewals) ride
    # the injected RptDt — the ladder's winning date.
    columns, rows = _bdi_inject_rptdt(table, columns, rows, actual)
    _progress(f"[b3_sync] BDI {bdi_name}: {len(rows):,} rows, "
              f"{len(columns)} columns (data de {actual})")
    res = _upsert_table(conn, table, columns, rows, actual,
                        allow_zero_wipe=allow_zero_wipe)
    # [1.0.0.20] THE HISTORICAL BACKFILL — the day landed; the table's
    # own missing pregões follow (the user's ask: the db filled with
    # the portal's history, not one day at a time).
    _bdi_history_backfill(conn, table, actual, user_specified)
    return res


def _bdi_fallback_sync(conn: sqlite3.Connection, table: str,
                       date_str: str, user_specified: bool) -> dict | None:
    """[1.0.0.9 → 1.0.0.12] THE CSV TABLES' BDI RESCUE — when the legacy
    2-step CSV flow fails for a table that HAS a bdi_table successor
    in B3_TABLES (trades → ConsolidatedTradesEquities, after_hours →
    ConsolidatedTradesRVAfter, derivatives → OpenPositionsEquities — the
    401 refusal verified live; derivatives' successor columns-verified
    live 2026-12-18, the same rescue contract the trades family owns),
    the same paged→export ladder the BDI-only tables ride serves the
    day's rows, landed through the SAME _upsert_table (the per-date
    append and its RptDt-keyed delete preserved — the BDI rows carry
    RptDt or, for the no-own-date tables, the ladder's injected one).

    The CSV flow stays PRIMARY (it may come back — instruments' file
    did once); this only fires on a failed token/CSV attempt. Returns
    None when the table has no bdi successor or the ladder found
    nothing (the caller's own failure answer rides).
    """
    entry = B3_TABLES.get(table) or {}
    bdi_name = entry.get("bdi_table")
    if not bdi_name or entry.get("bdi_only") or table == "instruments":
        # instruments owns its OWN rescue above (_instruments_rescue —
        # the cotahist compose rides after the BDI walk); no successor /
        # already a BDI-only path → nothing for THIS fallback to do.
        return None
    from data_sources.b3.api import instruments_bdi as bdi
    max_back = 1 if user_specified else 5
    try:
        got = bdi._fetch_catalog_dated(bdi_name, date_str, max_back)
    except Exception as e:
        _progress(f"[b3_sync] BDI {bdi_name} falhou ({type(e).__name__}: {e})")
        return None
    if got is None:
        return None
    actual, columns, rows = got
    # [1.0.0.12] the no-own-date BDI tables (derivatives →
    # OpenPositionsEquities) ride the injected RptDt — the per-date
    # delete and the one-snapshot reads keep their contract.
    columns, rows = _bdi_inject_rptdt(table, columns, rows, actual)
    _progress(f"[b3_sync] BDI {bdi_name} (resgate do CSV): {len(rows):,} "
              f"rows, {len(columns)} columns (data de {actual})")
    res = _upsert_table(conn, table, columns, rows, actual)
    # [1.0.0.20] THE HISTORICAL BACKFILL rides the rescue too — the
    # rescued table owns the same RptDt-keyed per-date contract.
    _bdi_history_backfill(conn, table, actual, user_specified)
    return res


# ── [1.0.0.20] THE BDI HISTORICAL BACKFILL ──────────────────────────────────
# The user's ask: "doenst bdi have historical data to fill the tables and
# specially the db?" — the portal serves ANY date's rows, but the daily
# sync lands ONE day at a time, so a fresh install's tables carry only the
# days it has lived (the 🤝 Empréstimos history tables and the 🧮 Termo
# "Histórico por pregão" read 1-2 pregões on a new machine). The
# bdi_history catalog flag names each table's TARGET of distinct RptDt
# pregões; a successful landing whose table is still short of the target
# walks the missing BUSINESS days back and lands each through the same
# _upsert_table (the per-date delete makes every re-land idempotent).

_BDI_BACKFILL_CAL_CAP = 60   # calendar days walked back at most
# [1.0.0.21] THE WALK'S OWN FENCES (the five 1.0.0.20 reviews — the
# wall-clock finding was shared by claude 1 · claude 2 · openai ·
# deepseek · z.ai): the calendar cap bounds DATES, not time. Each
# per-date _fetch_catalog_dated(max_back=1) call owns a fresh 600s
# ladder budget and a fresh export-failure streak, so a hung portal
# could pin the sync for hours (44 business days × up to 420s). The
# walk now carries ONE shared monotonic budget and a cross-date
# breaker: three consecutive unanswered attempts stop it (a holiday
# answers once and skips — never trips; the next sync resumes free
# through the have-gate). [1.0.0.22] THE BUDGET IS SOFT (openai ·
# deepseek · claude 2): it is checked BEFORE every attempt, so no new
# fetch starts past the deadline — but the attempt already in flight
# owns its own ladder timeouts (up to ~420s), so the walk can
# overshoot the budget by at most ONE attempt. Hard-capping it would
# mean threading a deadline through the ladder's HTTP stack; the
# one-attempt overshoot is the documented trade-off. _fetch_catalog_dated cannot tell an
# answered-empty date from a transport failure (the _BDI_ANSWERED_EMPTY
# sentinel is internal to the ladder and escapes as None), so the
# streak counts both — three silent BUSINESS days in a row is an
# outage in practice.
_BDI_BACKFILL_BUDGET_S = 600.0   # one wall-clock budget for the whole walk
_BDI_BACKFILL_MAX_MISS = 3       # consecutive silent attempts → breaker


# [1.0.0.23] THE INGEST-SIDE FAMILY FILTER — the two per-date catalog-
# history tables (extra_catalog · futures_catalog) walk the SAME whole-
# catalog pages the instruments snapshots ride, but they RECORD only
# their own families' rows (the bdi_row_filter catalog flag names the
# predicate). ONE home, applied inside _upsert_table, so every
# landing path (the bdi_only sync · the history backfill) filters
# identically. [1.0.0.24] a table with no flag keeps every row; a
# FLAGGED table whose payload lacks the predicate's columns lands
# NOTHING (fail-closed — see the function's docstring: the 1.0.0.23
# fail-open turn would have swallowed a portal schema change).
# [1.0.0.28] THE FILTER IMPLEMENTATION REGISTRY — the specs _keep()
# below actually knows how to CLASSIFY. A spec in this set MUST have
# its own branch in _keep (and its vocabulary in
# catalog.BDI_FILTER_VOCABULARY); a spec outside it fails closed in
# _bdi_row_filter_rows (openai's P3-3 on the 1.0.0.27 round — the old
# ``return True`` fallback fail-OPENED any registered-but-unimplemented
# spec).
_BDI_FILTER_IMPLEMENTATIONS = frozenset({
    "extra_families",    # extra_catalog — the equities extra families
    "stock_future",      # futures_catalog — the stock-futures roll
})


def _bdi_row_filter_rows(table: str, columns: list[str],
                         rows: list[list[str]]
                         ) -> list[list[str]] | None:
    """[1.0.0.23 → 1.0.0.24 → 1.0.0.25] The ingest-side family predicate
    — returns the KEPT rows, ``[]`` when the payload has rows but none
    belong to the family (the VALID-EMPTY verdict — a legitimate
    zero-listing session: _upsert_table lands it as a recorded
    row_count=0 day), or ``None`` when the payload CANNOT be filtered
    or is itself empty (a required column is absent — the fail-closed
    verdict; [1.0.0.27] a spec BDI_FILTER_VOCABULARY does not know —
    the unregistered-spec fence, loud by design; a flagged table's
    catalog answering ZERO rows — the
    portal-anomaly verdict: the whole InstrumentsEquities /
    InstrumentsDerivatives catalog is never empty, an empty answer is
    a transport shape, never the family's honest zero). The callers
    must not land a ``None``.

    [1.0.0.24] THE FAIL-CLOSED TURN (the 1.0.0.23 reviews' shared P2):
    the first cut kept EVERYTHING when the category/segment columns
    were missing (``return rows`` — fail-open), so a portal rename of
    SCTYCTGYNM would have quietly turned extra_catalog into the WHOLE
    79K-row InstrumentsEquities page per day. A flagged table whose
    payload lacks its filter columns is a SCHEMA CHANGE — the landing
    refuses (skipped_partial, the missing columns named) and the next
    sync retries; what must never happen is the filter silently
    stopping filtering. The BLOCK leg is an equal citizen: the
    extra_families spec needs SCTYCTGYNM AND SGMTNM (the block-trading
    lots ride EITHER the category OR the segment — a payload without
    SGMTNM would silently lose every segment-only block listing), the
    stock_future spec needs SCTYCTGYNM alone.
    """
    spec = (B3_TABLES.get(table) or {}).get("bdi_row_filter")
    if not spec:
        return rows
    # [1.0.0.27] THE UNREGISTERED-SPEC FENCE (z.ai's P3-4 on the
    # 1.0.0.26 round): the drift guard below read its vocabulary with
    # ``.get(spec, frozenset())`` — a future third ``bdi_row_filter``
    # spec that forgot to register its vocabulary answered an EMPTY
    # set, the guard silently turned OFF for that table (back to
    # 1.0.0.25 behavior, no signal), and the ``_keep`` walk itself
    # fell through to ``return True`` — an unfiltered landing. A spec
    # the vocabulary registry does not know is now a LOUD fail-closed
    # verdict (None): the landing refuses, the log names the spec, and
    # the next sync retries — the fail-closed philosophy the round
    # built, extended to its own future.
    from data_sources.b3.api.catalog import BDI_FILTER_VOCABULARY
    if spec not in BDI_FILTER_VOCABULARY:
        _progress(f"[b3_sync] {table}: o filtro '{spec}' não tem "
                  f"vocabulário registrado em BDI_FILTER_VOCABULARY "
                  f"— payload não pousa (fail-closed; registre o "
                  f"spec ou remova a flag)")
        return None
    # [1.0.0.28] THE IMPLEMENTATION REGISTRY (openai's P3-3 on the
    # 1.0.0.27 round): the vocabulary fence above catches the spec that
    # forgot to REGISTER; this one catches the spec that REGISTERED
    # but never got its classifier branch in _keep — the old walk
    # fell through to ``return True`` for it, a fail-OPEN landing of
    # the whole payload under a filter the table never asked to
    # disable. The supported implementations are an explicit set now:
    # the vocabulary and the classifier must move together, and a
    # spec outside the set is a loud fail-closed verdict exactly like
    # the unregistered one.
    if spec not in _BDI_FILTER_IMPLEMENTATIONS:
        _progress(f"[b3_sync] {table}: o filtro '{spec}' tem vocabulário "
                  f"em BDI_FILTER_VOCABULARY mas nenhum classificador "
                  f"implementado em _bdi_row_filter_rows — payload "
                  f"não pousa (fail-closed; implemente o ramo do spec)")
        return None
    if not rows:
        # [1.0.0.25] an EMPTY payload on a FLAGGED table is the
        # fail-closed verdict too — the catalog the filter rides is
        # never empty (79K rows the equities half, 9.6K the derivatives
        # one); a zero-row answer is a portal anomaly, never the
        # family's honest zero (that verdict is the [] below).
        return None
    names = [str(c or "").upper() for c in columns]
    ci = names.index("SCTYCTGYNM") if "SCTYCTGYNM" in names else None
    si = names.index("SGMTNM") if "SGMTNM" in names else None
    required = {"extra_families": ("SCTYCTGYNM", "SGMTNM"),
               "stock_future": ("SCTYCTGYNM",)}
    missing = [c for c in required.get(spec, ())
               if c not in names]
    if missing:
        _progress(f"[b3_sync] {table}: colunas do filtro ausentes "
                  f"({', '.join(missing)}) — payload não pousa "
                  f"(fail-closed)")
        return None

    def _cell(idx: int, r) -> str:
        return (str(r[idx]).strip().upper()
                if idx is not None and idx < len(r) else "")

    def _keep(r) -> bool:
        ctgy, sgmt = _cell(ci, r), _cell(si, r)
        # [1.0.0.24] THE UNIFIED CLASSIFIER — both specs ride the ONE
        # vocabulary the read side shares (catalog.extra_family_keep /
        # stock_future_keep — same answer on the live categories,
        # future-proof together; see the predicates' own block comment).
        if spec == "extra_families":
            from data_sources.b3.api.catalog import extra_family_keep
            return extra_family_keep(ctgy, sgmt)
        if spec == "stock_future":
            from data_sources.b3.api.catalog import stock_future_keep
            return stock_future_keep(ctgy, sgmt)
        return True

    out = [r for r in rows if _keep(r)]
    if len(out) != len(rows):
        _progress(f"[b3_sync] {table}: filtro de família "
                  f"({spec}) — {len(out):,} de {len(rows):,} linhas")
    if not out:
        # [1.0.0.26] THE DRIFT GUARD (claude 2's P2 suggestion —
        # "accept a zero session only when the payload's category
        # vocabulary still contains at least one known BDI category";
        # deepseek's residual named the truncated page): a [] verdict
        # on a payload whose categories the classifier knows NOTHING
        # about is not the family's honest zero — it is a wholesale
        # portal rename (or a broken page), and landing it would
        # record a false zero-listing session. The verdict flips to
        # fail-closed (None): the day is preserved, the next sync
        # retries, and the unknown tokens are NAMED in the log so
        # the vocabulary fix has its evidence.
        # [1.0.0.27] THE TARGETED RENAME JOINS IT (openai's P2-3 on
        # the 1.0.0.26 round): the old predicate (``vocab and not
        # (seen & vocab)``) only caught the WHOLESALE rename — a
        # payload with a known category alongside an unknown one
        # (SHARES + a renamed receipts family, e.g. CERTIFICADOS)
        # answered the honest [] and recorded the false zero on a
        # fresh date anyway. The rule is now ANY unknown non-empty
        # category token on a zero-family verdict: fail-closed, the
        # tokens named. The deliberate trade (openai's own
        # recommendation — fail-closed on the two flagged catalog
        # feeds): a genuinely NEW unrelated category blocks its
        # zero-day until the vocabulary learns it; the unknown-token
        # line is the evidence, and the operator's escape stays the
        # exact-date forced sync. The live-vocabulary pin
        # (test_instrument_families) already demands the same
        # vocabulary update on the read side — one policy, both
        # sides.
        vocab = BDI_FILTER_VOCABULARY[spec]
        seen = {_cell(ci, r) for r in rows}
        unknown_tokens = sorted(t for t in seen if t and t not in vocab)
        if unknown_tokens or not (seen & vocab):
            vistas = ", ".join(unknown_tokens[:8]) or (
                "nenhuma categoria conhecida")
            _progress(
                f"[b3_sync] {table}: o ZERO de família vem de um "
                f"vocabulário DESCONHECIDO — categorias fora do "
                f"registro (vistas: {vistas}) — payload não pousa "
                f"(fail-closed, o dia preservado; atualize "
                f"BDI_FILTER_VOCABULARY ou force o pregão exato para "
                f"gravar o zero)")
            return None
        _progress(f"[b3_sync] {table}: sessão de listagem ZERO no pregão "
                  f"({spec} — o registro por data grava o vazio honesto)")
    return out


def _bdi_history_backfill(conn: sqlite3.Connection, table: str,
                          actual: str,
                          user_specified: bool = False) -> int:
    """[1.0.0.20] Fill a per-date BDI table's missing pregões up to
    its catalog's ``bdi_history`` target (distinct RptDt dates).

    The walk: the business days strictly before the landed ``actual``
    date, newest first; every date already in the table skips (never
    a re-fetch), every date the portal doesn't answer (a holiday, an
    unpublished day) skips honestly (one ladder attempt, max_back=1 —
    the date asked is the date that must answer). Stops at the target
    count or the calendar cap; returns the number of pregões landed.

    A user-specified date never backfills — an exact-date ask honors
    the date (the bdi_only family's own [1.0.0.9] contract).

    [1.0.0.23] THE LEGACY CSV FIRST — the tables that HAVE a legacy
    api_name AND a same-content successor ask the legacy FILE for the
    date before the BDI ladder: the file answers ANY published date
    (verified live 2026-12-20 — tokens + Final CSVs for dates a week+
    old) and carries the richer 15-column family. A bdi_preferred
    table (after_hours — the file serves ANOTHER tape) never asks the
    file: the walk rides the portal exactly as before. A failed/
    absent CSV falls to the BDI ladder exactly as before — the CSV
    stays a preference, never a dependency.
    """
    entry = B3_TABLES.get(table) or {}
    try:
        target = int(entry.get("bdi_history") or 0)
    except (TypeError, ValueError):
        target = 0
    bdi_name = entry.get("bdi_table")
    if not target or not bdi_name or user_specified:
        return 0
    db_table = entry["table"]
    api_name = entry.get("api_name")
    try:
        have = {str(r[0])[:10] for r in conn.execute(
            f"SELECT DISTINCT RptDt FROM {db_table}").fetchall()}
    except Exception:
        return 0          # unknown table shape — never a wedge
    # [1.0.0.25] THE SYNC_STATE DATES JOIN THE HAVE-GATE — a recorded
    # ZERO-LISTING session (the honest empty a flagged table's filter
    # lands as row_count=0) owns NO table row, so the DISTINCT RptDt
    # read alone would re-walk the date on every sync forever — the
    # recorded-day gate reads the zero-row sync_state rows too.
    try:
        have |= {str(r[0])[:10] for r in conn.execute(
            "SELECT DISTINCT date FROM sync_state"
            " WHERE table_name=? AND row_count=0", (table,)).fetchall()}
    except Exception:
        pass              # no sync_state shape — the table rows carry it
    try:
        d = datetime.strptime(str(actual)[:10], "%Y-%m-%d")
    except ValueError:
        return 0
    deadline = d - timedelta(days=_BDI_BACKFILL_CAL_CAP)
    # [1.0.0.21] THE WINDOW-SCOPED GATE (deepseek's P3): 21 OLD dates
    # anywhere in the table never satisfy "the last 21 pregões" — only
    # the dates inside the walk window count, for the cheap exit AND
    # for the loop's own stop.
    cutoff = deadline.strftime("%Y-%m-%d")

    def _recent() -> int:
        # [1.0.0.22] BOUNDED ON BOTH SIDES (openai's P2 on the 1.0.0.21
        # commit): the 1.0.0.21 count was lower-bounded only — a
        # future-dated record (a wrong clock, a stray row) would count
        # toward the target and suppress the historical walk. The
        # window is cutoff <= x <= the landed actual date.
        top = str(actual)[:10]
        return sum(1 for x in have if cutoff <= x <= top)

    def _miss(which: str, ds: str = "") -> bool:
        """Count one silent attempt against the cross-date breaker —
        True when the breaker TRIPPED (the caller stops the walk)."""
        nonlocal misses
        misses += 1
        if misses >= _BDI_BACKFILL_MAX_MISS:
            _progress(f"[b3_sync] BDI backfill {bdi_name}: portal "
                      f"sem resposta em {misses} tentativas seguidas "
                      f"({which}) — parando (retoma na próxima sync)")
            return True
        return False

    def _csv_for(ds: str):
        """[1.0.0.23] The LEGACY file for one date — the richer shape.
        None when the file does not answer (the 401 era · a holiday · a
        Parcial intraday snapshot) or the table prefers the portal
        (bdi_preferred — the file serves another tape)."""
        if not api_name or entry.get("bdi_preferred"):
            return None
        try:
            tok = _get_download_token(api_name, ds)
            if not tok:
                return None
            txt = _download_csv(tok)
            if not txt:
                return None
            cols, rws, st = _parse_csv(txt)
            if not cols or not rws or st == "Parcial":
                return None
            return cols, rws
        except Exception:
            return None

    def _land(a2: str, columns: list, rows: list) -> dict | None:
        """One date's landing through the shared upsert (the filter ·
        the inject · the per-date replace all ride it).

        [1.0.0.25] a FLAGGED table's valid-empty day lands as the
        recorded zero-row session (the caller pre-asked the predicate
        and passed the RAW rows — the upsert filters once, lands the
        honest zero); an unflagged empty answer stays the non-landing
        it always was (the ladder never answers an unflagged empty
        anyway — the CSV arm requires rows, the BDI sentinel exits
        as None).
        [1.0.0.26] the landing ANSWER rides back to the caller (z.ai's
        P3): the walk's progress line reported the RAW payload size,
        so a family-filtered landing announced the whole 79K-row
        catalog and the honest-zero day announced 79K rows while
        sync_state recorded 0 — the line now reports the LANDED count
        (res["rows"]) — and a non-ok landing answers None so the
        caller stops the walk (the old bool said only failure)."""
        columns, rows = _bdi_inject_rptdt(table, columns, rows, a2)
        if not rows and not (B3_TABLES.get(table) or {}).get(
                "bdi_row_filter"):
            return None
        res = _upsert_table(conn, table, columns, rows, a2)
        if not (isinstance(res, dict) and res.get("status") == "ok"):
            # [1.0.0.27] THE PRESERVED DAY IS NOT A WRITE FAILURE
            # (claude 1's edge on the 1.0.0.26 guards): a
            # skipped_partial landing from the zero fences IS the
            # guards working — the day keeps its rows, the walk stops
            # here BY DESIGN (the have-gate owns the preserved day),
            # and the old "falhou na gravação" line read like a bug
            # exactly when the fence did its job. The two verdicts
            # say their own names now; the operator's next step for
            # a preserved day is the exact-date forced sync, never a
            # re-run of the walk.
            _why = ((res or {}).get("error")
                    or (res or {}).get("status")) \
                if isinstance(res, dict) else res
            if isinstance(res, dict) and res.get("status") == "skipped_partial":
                _progress(f"[b3_sync] BDI backfill {bdi_name}: {a2} "
                          f"PRESERVADO por uma guarda ({_why}) — o "
                          f"histórico para aqui por design (a guarda "
                          f"venceu; a data direta é o caminho do "
                          f"operador, o próximo sync re-tenta)")
            else:
                _progress(f"[b3_sync] BDI backfill {bdi_name}: {a2} falhou "
                          f"na gravação "
                          f"{(res or {}).get('error', (res or {}).get('status')) if isinstance(res, dict) else res} "
                          f"— parando o histórico (retoma na próxima sync)")
            return None
        have.add(a2)
        return res

    recent = _recent()
    if recent >= target:
        return 0    # the recent history is already there — cheap exit
    from data_sources.b3.api import instruments_bdi as bdi
    _progress(f"[b3_sync] BDI backfill {bdi_name}: {recent}/{target} "
              f"pregões na janela — buscando o histórico")
    landed = 0
    misses = 0
    import time as _time
    stop_at = _time.monotonic() + _BDI_BACKFILL_BUDGET_S
    try:
        while d > deadline and recent < target:
            d -= timedelta(days=1)
            if d.weekday() >= 5:
                continue        # Sat/Sun — the B3 never publishes
            ds = d.strftime("%Y-%m-%d")
            if ds in have:
                continue
            # [1.0.0.21] THE SHARED BUDGET — checked before every
            # attempt; the remaining dates resume on the next sync.
            if _time.monotonic() >= stop_at:
                _progress(f"[b3_sync] BDI backfill {bdi_name}: orçamento "
                          f"de {int(_BDI_BACKFILL_BUDGET_S)}s esgotado — "
                          f"{landed}/{target} pregões, retoma na próxima "
                          f"sync")
                break
            # [1.0.0.23] THE LEGACY CSV FIRST — the richer shape when the
            # file answers; the BDI ladder stays the fallback.
            got = _csv_for(ds)
            if got is not None:
                a2, columns, rows = ds, got[0], got[1]
            else:
                try:
                    got = bdi._fetch_catalog_dated(bdi_name, ds, 1)
                except Exception:
                    got = None
                if got is None:
                    # [1.0.0.21] THE CROSS-DATE BREAKER: the ladder's own
                    # two-failure streak resets per call (max_back=1), so
                    # the walk counts the silent business days itself.
                    if _miss("ladder"):
                        break
                    continue    # holiday / not published — next date
                a2, columns, rows = got
            # [1.0.0.22] THE ANSWERED-DATE GUARD BY COLUMN INDEX (claude
            # 2's P2 on the 1.0.0.21 commit — reproduced: with RptDt in
            # the SECOND column the r[0] guard dropped every row, nothing
            # landed, and nothing counted the silent no-land): the
            # native RptDt column is found by NAME, never assumed first.
            _rptdt_idx = next(
                (k for k, c in enumerate(columns)
                 if (c or "").upper() == "RPTDT"), None)
            if _rptdt_idx is not None and rows:
                def _row_date(r) -> str:
                    if isinstance(r, dict):
                        return str(r.get("RptDt", ""))[:10]
                    return str(r[_rptdt_idx] if _rptdt_idx < len(r) else "")[:10]
                keep = [r for r in rows if _row_date(r) == str(a2)[:10]]
                if len(keep) != len(rows):
                    _progress(f"[b3_sync] BDI backfill {bdi_name}: {a2} — "
                              f"{len(rows) - len(keep)} linhas com RptDt de "
                              f"outra data descartadas")
                    rows = keep
                if not rows:
                    # an answer whose every row is for ANOTHER date is
                    # not a landing — it counts as a silent attempt (the
                    # breaker sees it; the date retries next sync)
                    if _miss("data estranha"):
                        break
                    continue
            # a landable answer resets the streak (the 1.0.0.21 reset
            # ran on ANY non-None answer — before this guard — so a
            # foreign-date answer could never trip the breaker)
            misses = 0
            # [1.0.0.24 → 1.0.0.25] THE FILTER VERDICTS, WALK SIDE —
            # the walk asks the predicate itself first so the landing
            # can never read as a WRITE FAILURE: the FAIL-CLOSED
            # verdict (``None`` — the answer lacks the filter columns,
            # or the catalog answered no rows at all) is a silent
            # attempt (the breaker sees it; the date retries next
            # sync); the VALID-EMPTY verdict (``[]`` — the columns
            # were there, the family genuinely had nothing listed)
            # rides THROUGH to _land and records the zero-listing
            # session (the raw rows pass — the upsert filters once
            # and lands the honest row_count=0 day).
            # The probe runs on the PRE-inject columns — the filter
            # reads SCTYCTGYNM/SGMTNM, never the injected RptDt.
            if (B3_TABLES.get(table) or {}).get("bdi_row_filter"):
                _probe = _bdi_row_filter_rows(table, columns, rows)
                if _probe is None:
                    if _miss("filtro fechado"):
                        break
                    continue
            _landed = _land(a2, columns, rows)
            if _landed is not None:
                recent = _recent()
                landed += 1
                # [1.0.0.26] the LANDED count rides the line (z.ai's
                # P3) — never the raw payload size
                _progress(f"[b3_sync] BDI backfill {bdi_name}: {a2} → "
                          f"{int(_landed.get('rows') or 0):,} rows "
                          f"({recent}/{target} pregões)")
            else:
                break
    except Exception as e:      # pragma: no cover — the safety net
        _progress(f"[b3_sync] BDI backfill {bdi_name}: parou "
                  f"({type(e).__name__}: {e}) — o próximo sync segue")
    if landed:
        _progress(f"[b3_sync] BDI backfill {bdi_name}: {landed} pregões "
                  f"preenchidos ({recent}/{target})")
    return landed


# ── Helpers ──────────────────────────────────────────────────────────────────

def _ensure_sync_state_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sync_state (
            table_name  TEXT,
            date        TEXT,
            synced_at   TEXT,
            row_count   INTEGER DEFAULT 0,
            page_count  INTEGER DEFAULT 0,
            last_page   INTEGER DEFAULT 0,
            PRIMARY KEY (table_name, date)
        )
    """)
    conn.commit()


def _get_download_token(api_name: str, date_str: str) -> str | None:
    """Step 1: Request a download token from B3.

    [v3 fix] Added retry with backoff (3 attempts). (Claude 2 review finding.)
    """
    for attempt in range(3):
        try:
            resp = httpx.get(
                DOWNLOAD_TOKEN_URL,
                params={"fileName": api_name, "date": date_str},
                headers=_HEADERS,
                timeout=15,
            )
            if resp.status_code == 200:
                token = resp.json().get("token", "")
                if token:
                    return token
                return None  # 200 but no token = not yet published
            if resp.status_code == 400:
                return None  # No data for this date
            # 5xx or other — retry
        except Exception:
            pass
        if attempt < 2:
            time.sleep(1 * (attempt + 1))  # 1s, 2s backoff
    return None


def _download_csv(token: str) -> str:
    """Step 2: Download the CSV file using the token.

    CRITICAL: The URL is /api/download/ (with trailing slash). Without it,
    B3 returns an HTML consent page instead of the CSV.

    [v3 fix] Added retry with backoff (3 attempts). If the token expires
    mid-download (possible for the ~37MB instruments file), the caller
    re-requests a fresh token. (Claude 2 review finding.)
    """
    for attempt in range(3):
        try:
            resp = httpx.get(
                DOWNLOAD_CSV_URL,
                params={"token": token},
                headers=_HEADERS,
                timeout=300,  # 5 min for large files (instruments is ~37 MB)
                follow_redirects=True,
            )
            if resp.status_code == 200:
                return resp.content.decode(_CSV_ENCODING)
            # Non-200 — retry
        except Exception:
            pass
        if attempt < 2:
            time.sleep(2 * (attempt + 1))  # 2s, 4s backoff
    return ""


def _parse_csv(csv_text: str) -> tuple[list[str], list[list[str]], str]:
    """Parse the B3 CSV into (columns, rows, status).

    Handles the "Status do Arquivo: Final/Parcial" line that 3 of the 4 CSV-family tables
    have before the actual header. Derivatives does NOT have this line
    (its first line IS the header — status is assumed "Final").

    [v3 fix] Uses csv.reader instead of naive split(";") to handle
    potential semicolons inside quoted fields (e.g. company names in
    the 52-column instruments table). (Claude 1 review finding.)

    Returns:
        (column_names, data_rows, status) where:
        - column_names: list of str
        - data_rows: list of list[str]
        - status: "Final" | "Parcial" | "" (empty if no status line)
    """
    import io
    lines = csv_text.strip().split("\n")
    if not lines:
        return [], [], ""

    # Detect if line 0 is the "Status do Arquivo" line or the header.
    status = ""
    header_idx = 0
    if "Status do Arquivo" in lines[0]:
        # Parse the status: "Status do Arquivo: Final" or "... Parcial"
        status = lines[0].split(":")[-1].strip() if ":" in lines[0] else ""
        header_idx = 1

    if header_idx >= len(lines):
        return [], [], status

    # [v3 fix] Use csv.reader for proper quoting/escaping handling.
    reader = csv.reader(io.StringIO("\n".join(lines[header_idx:])), delimiter=";")
    rows_raw = list(reader)
    if not rows_raw:
        return [], [], status

    columns = [c.strip() for c in rows_raw[0]]
    rows = [r for r in rows_raw[1:] if r and any(v.strip() for v in r)]

    return columns, rows, status

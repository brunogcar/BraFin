"""data_sources/ddm/fluxo/sync_engine.py -- Sync DDM fluxo data to SQLite.

Two sync entry points:
  1. sync_all(force=False)            - fetch + parse + store the fluxo page
                                        (single HTTP call, single page)
  2. sync_index(slug="fluxo", force)  - alias for sync_all (parity with the
                                        other DDM sub-domains; the fluxo page
                                        is single-page, not per-index)

Idempotency: uses INSERT OR REPLACE on the ref_date primary key. Re-syncing
the same day replaces existing rows rather than appending duplicates. New
days (new trading days) accumulate into the historical series.

[I12] Incremental sync: when force=False, only INSERT rows with ref_date >
latest_ref_date in the DB. This avoids re-inserting ~750 existing rows on
every sync. When force=True, falls back to full-refresh (DELETE + re-INSERT
all rows) to handle corrections (DDM may revise historical data).

[Phase 3, Commit 1] Fluxo runs its OWN incremental flow (the I12
fetch + filter-to-new-rows + INSERT below) — it does NOT ride
BaseDDMSyncEngine.sync_single_page (the module's old header claimed
the delegation; the code never did). What it DOES share from _base/:
the fetcher (CLOUDFRONT_HEADERS + the h2 client), the parser, and the
logging cadence. [1.0.0.13] this header now tells the truth (z.ai's
1.0.0.12 P3-1: the false "Refactored to delegate" docstring fed the
"the snapshot ladder covers the 7 DDM sources" claim — fluxo and the
multi-page family (inflation/juros/poupanca) never had the snapshot/
classify/retry ladder; that contract is the single-page family's own:
acoes · dividends · focus).

[1.0.0.19] THE HONEST row_count STAMP (claude 1's 1.0.0.18 P3-4):
the review claimed fluxo's degraded-snapshot fallback could stamp the
SNAPSHOT's parse count as the sync_state row_count — the verification
found no such path (fluxo never rides the ladder, per the paragraph
above; the three engines that DO ride it — acoes · dividends · focus
— all pass table_name, so the ladder's poison row has read the
table's real COUNT(*) since 1.0.0.13). But the INVARIANT the review
hunted (a parse count wearing the row_count slot) was real one level
down, in fluxo's own incremental flow: the stamp was len(observations)
— the NEW rows only — so a run landing 2 new rows over a 750-row
table wrote row_count=2. The stamp now reads the TABLE's own
COUNT(*) (_table_row_count below — the same fix the focus ladder got
in 1.0.0.13, wired into fluxo's own flow).
"""

from __future__ import annotations

import re
import sqlite3

from data_sources.ddm._base.sync_base import (
    BaseDDMSyncEngine,
    _poison_sync_state,
    _zero_parse_evidence,
)
from data_sources.ddm._parsers import strip_html as _strip_html_tags
from data_sources.ddm.fluxo.catalog import (
    connect, ensure_schema,
)
from data_sources.ddm.fluxo.fetcher import fetch_fluxo_page, parse_fluxo_table


def _html_title(html: str) -> str:
    """[1.0.0.38] The <title> text for the zero-parse diagnostics (the
    single-page family's own helper, inlined here — fluxo never rode
    the ladder that owns it)."""
    m = re.search(r"<title[^>]*>([\s\S]*?)</title>", html or "", re.I)
    return _strip_html_tags(m.group(1)).strip() if m else ""

class _SyncEngine(BaseDDMSyncEngine):
    """Fluxo-specific sync engine config (SOURCE_NAME for log prefix)."""

    SOURCE_NAME = "fluxo"

_INSERT_SQL = (
    "INSERT OR REPLACE INTO fluxo_observations "
    "(ref_date, estrangeiro, institucional, pessoa_fisica, "
    " inst_financeira, outros, synced_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?)"
)

def _row_mapper(obs: dict, now: str) -> tuple:
    return (
        obs["ref_date"], obs.get("estrangeiro"), obs.get("institucional"),
        obs.get("pessoa_fisica"), obs.get("inst_financeira"),
        obs.get("outros"), now,
    )

def _compute_last_date(observations: list[dict]) -> str:
    """last_date = the most recent ref_date in the synced observations.

    The /fluxo page is DESC (newest first), so the first observation is
    the most recent trading day. We compute max() defensively in case
    the source order changes.
    """
    if not observations:
        return ""
    return max(
        (o["ref_date"] for o in observations if o.get("ref_date")),
        default="",
    )

def _result_extras(observations: list[dict], last_date: str, now: str) -> dict:
    """Extra keys to merge into the sync_all() result dict.

    fluxo returns `last_date` alongside `rows` + `synced_at` so callers
    can show the most recent trading day in the dashboard without an
    extra DB query.
    """
    return {"last_date": last_date}


def _get_latest_ref_date() -> str:
    """[I12] Get the latest ref_date currently in the DB.

    Returns "" if the DB is empty or doesn't exist.
    """
    try:
        conn = connect(read_only=True)
    except FileNotFoundError:
        return ""
    try:
        row = conn.execute(
            "SELECT MAX(ref_date) as d FROM fluxo_observations"
        ).fetchone()
        return row["d"] if row and row["d"] else ""
    except sqlite3.Error:
        return ""
    finally:
        conn.close()


def _table_row_count(conn) -> int:
    """[1.0.0.19] The TABLE's own COUNT(*) — the honest row_count the
    sync_state stamp carries, never a parse count (see the module
    header's own story: the incremental flow used to stamp
    len(observations) — the new rows ONLY — understating a populated
table). Full-refresh keeps the same number in practice (DELETE +
    INSERT of the whole page); incremental now carries the accumulated
    truth — the status reporter's synced_rows and the query engine's
    sync_rows read it."""
    row = conn.execute(
        "SELECT COUNT(*) as n FROM fluxo_observations"
    ).fetchone()
    return int(row["n"]) if row and row["n"] is not None else 0


def sync_all(force: bool = False) -> dict:
    """Sync the /fluxo page into fluxo.db.

    Args:
        force: Re-fetch even if recently synced.

    Returns:
        {"status": "ok"|"error", "rows": <int>, "last_date": <str>,
         "synced_at": <iso>}

    The sync is a single HTTP call (no ThreadPoolExecutor needed - the
    fluxo page is one document, not per-index). All parsed observations
    are INSERTed OR REPLACEd into fluxo.db, keyed by ref_date.

    [I12] Incremental sync: when force=False, only INSERT rows with
    ref_date > latest_ref_date. This avoids re-inserting ~750 existing
    rows on every sync. When force=True, full-refresh (DELETE + re-INSERT)
    to handle corrections.

    [Phase 3, Commit 1] B4 stale-row cleanup is ENABLED for force=True:
    existing fluxo_observations rows are DELETEd before the new INSERT
    batch. This removes stale trading-day rows when DDM drops them from
    the page (full-refresh pattern, same as acoes + dividends).
    """
    # [I12] Incremental sync: check latest ref_date in DB.
    latest_in_db = _get_latest_ref_date() if not force else ""

    # Fetch + parse (always — the page is small, ~750 rows).
    page = fetch_fluxo_page(force=force)
    if page.get("status") != "ok":
        return page

    parsed = parse_fluxo_table(page.get("html", ""))
    now = _SyncEngine._now()

    # [1.0.0.38] THE ZERO-PARSE HONESTY (the user's own machine: the
    # page downloads fine, the parser answers 0 rows under the site
    # redesign, and this engine called it "No new rows to sync" with
    # status ok — the sync box said "concluída" while NOTHING was
    # checked and the card stayed "desatualizado" forever, its real
    # last stamp three days old). The verdict the single-page family
    # (focus/acoes/dividends) has answered since 1.0.0.8 now rides
    # here too: a fetched page that parses to ZERO rows is an ERROR
    # — the source stays honestly unsynced, the box says FALHOU with
    # the diagnostics. "No new rows" is only said when the parse
    # DID return rows and none are new.
    #
    # [1.0.0.39] + THE EVIDENCE DUMP + THE POISONED CHECK-IN (the
    # base family's own contracts, wired into fluxo's own flow — it
    # never rode sync_single_page): the exact page that failed
    # lands under <data_root>/ddm_dumps/fluxo_*.html (the next
    # report carries the layout itself), and the sync_state row is
    # POISONED — synced_at="" so freshness reads stale IMMEDIATELY
    # (the last success's stamp used to keep the card green until
    # the stale-hours window expired), last_date/row_count preserved
    # (the table still holds what the last success wrote).
    if not parsed:
        title = _html_title(page.get("html", ""))
        snippet = re.sub(r"\s+", " ", (page.get("html", "") or "")[:200]).strip()
        dump_path = _zero_parse_evidence(
            "fluxo", page.get("html", "") or "",
            f"zero-parse (fluxo): {len(page.get('html') or '')} chars, "
            f"título={title or '(sem título)'}")
        try:
            conn = connect(read_only=False)
            ensure_schema(conn)
            try:
                _poison_sync_state(conn, "fluxo")
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass
        _SyncEngine._progress(
            f"[ddm] zero-parse — {len(page.get('html') or '')} chars, "
            f"título {title or '(sem título)'!r}, trecho: {snippet!r}"
            + (f" — página despejada em {dump_path}" if dump_path
               else "")
            + "; sync_state envenenado (synced_at vazio — a fonte lê "
              "desatualizada AGORA)")
        return {
            "status": "error",
            "error": ("A página foi baixada porém o parser respondeu "
                      "0 observações (layout mudou? bloqueio?) — nada "
                      "gravado; o sync_state carimba vazio (a fonte lê "
                      "desatualizada AGORA)."),
            "fetched_html_len": len(page.get("html") or ""),
            "html_title": title,
            "http_version": page.get("http_version", ""),
            "content_encoding": page.get("content_encoding", ""),
            "body_class": page.get("body_class", ""),
            "dump": dump_path,
        }

    # [I12] Filter to only new rows (ref_date > latest_in_db).
    # When force=True or DB is empty, latest_in_db="" so all rows pass.
    observations = list(parsed)
    if latest_in_db:
        new_obs = [o for o in observations if o.get("ref_date", "") > latest_in_db]
        skipped = len(observations) - len(new_obs)
        if skipped > 0:
            _SyncEngine._progress(
                f"[ddm.fluxo] Incremental sync: {len(new_obs)} new rows "
                f"(skipped {skipped} existing, latest_in_db={latest_in_db})"
            )
        observations = new_obs

    last_date = _compute_last_date(observations) or latest_in_db

    # If no new rows, skip the data write — but STAMP THE CHECK-IN.
    # [1.0.0.38] the "genuinely up to date" run writes sync_state too
    # (the user's report: "ddm-fluxo … desatualizado" with the last
    # stamp days old although every sync said "concluída" — the no-new-
    # rows branch never touched sync_state, so freshness (synced_at
    # vs sync.stale_hours) read the OLD stamp forever). The stamp
    # carries the table's own COUNT(*) and the surviving last_date:
    # "checked now, nothing new" is an atualizado answer, not a skip.
    if not observations:
        _SyncEngine._progress(
            f"[ddm.fluxo] No new rows to sync (latest_in_db={latest_in_db}) "
            f"— sync_state re-carimbado (a checagem é o frescor)"
        )
        try:
            conn = connect(read_only=False)
            ensure_schema(conn)
            try:
                _SyncEngine._record_sync_state(
                    conn, "fluxo", latest_in_db,
                    _table_row_count(conn), now)
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass      # the stamp is best-effort; the ok verdict stands
        return {
            "status": "ok",
            "rows": 0,
            "last_date": latest_in_db,
            "synced_at": now,
            "skipped": True,
            "checked_in": True,
        }

    # Write to DB.
    conn = connect(read_only=False)
    ensure_schema(conn)
    try:
        if force:
            # Full-refresh: DELETE all + re-INSERT (handles corrections).
            conn.execute("BEGIN")
            conn.execute("DELETE FROM fluxo_observations")
            try:
                rows = [_row_mapper(obs, now) for obs in observations]
                conn.executemany(_INSERT_SQL, rows)
                # [1.0.0.19] the table's own count (== len(observations)
                # here — DELETE + INSERT of the whole page).
                _SyncEngine._record_sync_state(
                    conn, "fluxo", last_date, _table_row_count(conn), now)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        else:
            # Incremental: INSERT OR REPLACE only new rows (no DELETE).
            rows = [_row_mapper(obs, now) for obs in observations]
            conn.executemany(_INSERT_SQL, rows)
            # [1.0.0.19] the table's own count — the accumulated truth,
            # never the parse's new-rows count (row_count=2 over a
            # 750-row table was the understatement the stamp owed no
            # one; the result dict's `rows` keeps THIS run's count).
            _SyncEngine._record_sync_state(
                conn, "fluxo", last_date, _table_row_count(conn), now)
            conn.commit()
    finally:
        conn.close()

    _SyncEngine._progress(
        f"[ddm.fluxo] sync_all: {len(rows)} observations synced"
        + (f" (last_date={last_date})" if last_date else "")
    )

    result: dict = {
        "status": "ok",
        "rows": len(rows),
        "synced_at": now,
    }
    result.update(_result_extras(observations, last_date, now))
    return result


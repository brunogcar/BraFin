"""data_sources/cvm/_incremental.py — [1.0.0.46] THE RAPINA-STYLE
INCREMENTAL DOOR (the user's ask: "i dont think its reasonable to
resync everything in the last 2 years everytime … as far as i remember
it [rapinav2] just sync if there is new info, updates").

rapinav2's own rule (pkg rapina, cvm.go): download the ZIP (it is the
cheap part — 0.8s for 28.5 MB on the user's own log), hash it, and if
that hash was already processed answer "este arquivo já foi
processado anteriormente" — the 14-minute PARSE+STORE only runs when
the server's file actually changed. The expensive part was never the
download; it was re-parsing 2.2M rows for a file CVM had not touched.

BraFin's twin: ``sync_state`` gains a ``zip_hash`` column (the sha256
of the year's ZIP as parsed), the sync engines hash the downloaded
bytes and compare against the LAST SUCCESSFUL parse — unchanged →
``skip`` in seconds; changed → the full re-parse the year needs
(CVM appends quarterly filings to the same ZIP through the year, so
the hash MOVES when the content does, even where the Last-Modified
header lags — the reason the HEAD-based door was never trusted for
ITR). ``force=True`` keeps today's unconditional re-parse.

The door is deliberately per-YEAR: a re-sync touches exactly the
years whose ZIP moved (in practice the current one — CVM stops
touching a closed year's file), never the whole history again.

[1.0.0.48] TWO COLUMN CONTRACTS JOINED THE DOOR (deepseek's P2-1 +
P3-1/P3-2, openai's P2-2, z.ai's F9):
  · ``rows_json`` — the PER-TABLE row counts, keyed by table name,
    stamped with the SAME filtered predicate the guard counts (z.ai's
    F9: the 47 stamp counted every row the parse wrote while the
    guard counted only the year's rows — a ZIP row carrying a
    prior-year reference made count < stamped FOREVER and the door
    re-parsed on every sync). One table damaged while another
    compensates fails the guard now too (openai's P2-2).
  · the "newest verdict row" reads ORDER BY synced_at DESC, never
    ``ORDER BY rowid DESC`` — under the external layer rowid
    translates to ctid, and ctid CHANGES ON EVERY UPDATE (this very
    module UPDATEs those rows), so an older refreshed row could sort
    above the newest verdict (deepseek's P2-1 — every SQLite pin
    passed while the production server misbehaved).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys


def _ensure_zip_hash_column(conn) -> None:
    """Idempotent ``ALTER TABLE sync_state ADD COLUMN zip_hash TEXT``
    — the 42/45 schema never carried it. Works through both doors
    (the raw sqlite3 handle and the external writer's translated
    ALTER)."""
    try:
        cols = {str(r[1]).lower() for r in conn.execute(
            "PRAGMA table_info(sync_state)")}
        if "zip_hash" not in cols:
            conn.execute("ALTER TABLE sync_state "
                         "ADD COLUMN zip_hash TEXT")
    except sqlite3.Error:
        pass          # a sync_state without the column still answers
        # the old skip shape; the stamp below writes NULL and the
        # next pass re-parses (fail-open: sync, never skip)


def _ensure_rows_json_column(conn) -> None:
    """[1.0.0.48] openai's P2-2 — the PER-TABLE row-count stamp's own
    idempotent column (TEXT; the JSON map {table: count}). The legacy
    ``rows_synced`` total keeps flowing for the readers that never
    learned the JSON — the guard prefers the per-table map and falls
    back to the total exactly the way pre-48 stamps read."""
    try:
        cols = {str(r[1]).lower() for r in conn.execute(
            "PRAGMA table_info(sync_state)")}
        if "rows_json" not in cols:
            conn.execute("ALTER TABLE sync_state "
                         "ADD COLUMN rows_json TEXT")
    except sqlite3.Error:
        pass          # no column → the legacy total guard owns the door


def zip_sha256(raw: bytes) -> str:
    """The year ZIP's own sha256 — the content identity CVM's
    Last-Modified header never honestly carried."""
    return hashlib.sha256(raw).hexdigest()


def _verdict_row(conn, form: str | None, year: int, what: str):
    """[1.0.0.48] THE NEWEST VERDICT ROW — the last row that carries a
    hash (a completed parse; a degenerate stamp-less row never owns the
    door), ordered by ``synced_at DESC`` — NEVER rowid: under the
    external layer rowid translates to ctid, ctid moves on every
    UPDATE (stamp/refresh UPDATE exactly these rows), and an older
    refreshed row would answer its STALE hash as the newest verdict
    (deepseek's P2-1). ``what`` names the selected columns."""
    where = ("form = ? AND year = ?" if form else "year = ?")
    args: tuple = ((form, year) if form else (year,))
    q = (f"SELECT {what} FROM sync_state "
         f"WHERE {where} AND zip_hash IS NOT NULL AND zip_hash != '' "
         "ORDER BY synced_at DESC, zip_hash DESC LIMIT 1")
    try:
        return conn.execute(q, args).fetchone()
    except sqlite3.Error:
        return None


def zip_unchanged(conn, form: str | None, year: int, raw: bytes) -> bool:
    """True when ``raw`` is byte-for-byte the file the LAST successful
    parse of that year consumed — the parse+store can be skipped
    whole. ``form`` keys the DFP/ITR sync_state (form, year); FRE/IPE
    key by year alone (``form=None``). A never-synced year never
    skips.

    [1.0.0.47] THE READ IS ORDERED (z.ai's F3 tail, openai's P2-2):
    the append-only engines (fca · vlmo · cgvn) INSERT a new
    sync_state row per sync, so an unordered ``WHERE year = ?``
    fetchone could answer the newest row — the one whose stamp is
    still NULL — and fail the door open (a re-parse every time, the
    door that never fires).
    [1.0.0.48] deepseek's P2-1 — ORDERED BY THE STAMP, not rowid, and
    only hash-carrying rows count (see _verdict_row)."""
    _ensure_zip_hash_column(conn)
    row = _verdict_row(conn, form, year, "zip_hash")
    if not row or not row[0]:
        return False       # never parsed (or pre-46 state) — parse now
    return str(row[0]) == zip_sha256(raw)


def stamp_zip_hash(conn, form: str | None, year: int,
                   raw: bytes) -> bool:
    """Record the parsed ZIP's hash — rides the engine's own
    sync_state write, inside its transaction.

    [1.0.0.47] NEVER FATAL (deepseek's P2-3): the 46 shape ran the
    UPDATE before some engines' sync_state INSERT (a first sync had
    no row to stamp) and a refused ALTER left the whole engine's
    state write un-committed while the parsed rows stayed — the year
    reported failure and every later pass re-parsed (no hash). The
    stamp is now best-effort: on any sqlite-shaped refusal it logs
    and answers False — the sync itself still commits its state row,
    and the next pass simply re-parses (fail-open to the sync, the
    door's own contract).
    [1.0.0.48] deepseek's P3-2 — THE ROWCOUNT IS CHECKED: the UPDATE
    matching zero rows (a call-site ordering regression — the 46
    stamp-before-INSERT shape) used to answer True silently, so the
    hash was never written and every pass re-parsed with NO log line.
    A zero-row stamp now answers False and says why — the mis-ordering
    is visible the first time it happens. The stamp targets the
    NEWEST row for the year (the one the engine's state INSERT just
    wrote, inside the same transaction): the 47 blanket UPDATE stamped
    every HISTORICAL row for the year too, rewriting the verdict
    history the synced_at ordering now reads."""
    _ensure_zip_hash_column(conn)
    try:
        h = zip_sha256(raw)
        where = ("form = ? AND year = ?" if form else "year = ?")
        args = ((form, year) if form else (year,))
        cur = conn.execute(
            f"UPDATE sync_state SET zip_hash = ? WHERE {where} AND "
            "synced_at = (SELECT MAX(synced_at) FROM sync_state "
            f"WHERE {where})",
            (h,) + args + args)
        n = int(getattr(cur, "rowcount", -1) or 0)
        if n == 0:
            print(f"[cvm] stamp_zip_hash({form or year}) não tocou "
                  "nenhuma linha — o INSERT do sync_state precisa "
                  "preceder o stamp (o próximo sync reprocessa o ano)",
                  file=sys.stderr)
            return False
        return True
    except sqlite3.Error as e:
        try:
            print(f"[cvm] stamp_zip_hash({form or year}) falhou — "
                  f"o hash não foi gravado ({e}); o próximo sync "
                  "reprocessa o ano", file=sys.stderr)
        except Exception:
            pass
        return False


def stamp_rows_json(conn, form: str | None, year: int,
                    counts: dict[str, int]) -> bool:
    """[1.0.0.48] openai's P2-2 + z.ai's F9 — the PER-TABLE count
    stamp, riding the same transaction as the parse. ``counts`` is
    {table: count} computed with the guard's own filtered predicate;
    the stamp and the guard read ONE definition, so a ZIP row with a
    prior-year reference never disarms the door and a compensating
    cross-table damage fails it. Best-effort (a refused column leaves
    the legacy total guard owning the door). Targets the SAME newest
    row stamp_zip_hash owns (the state INSERT the parse just wrote)."""
    _ensure_rows_json_column(conn)
    try:
        payload = json.dumps(
            {k: int(v) for k, v in (counts or {}).items()},
            sort_keys=True)
        where = ("form = ? AND year = ?" if form else "year = ?")
        args = ((form, year) if form else (year,))
        conn.execute(
            f"UPDATE sync_state SET rows_json = ? WHERE {where} AND "
            "synced_at = (SELECT MAX(synced_at) FROM sync_state "
            f"WHERE {where})",
            (payload,) + args + args)
        return True
    except sqlite3.Error:
        return False


def year_rows_json(conn, form: str | None, year: int) -> dict[str, int] | None:
    """[1.0.0.48] The newest verdict row's per-table counts — None when
    the stamp pre-dates the column (the caller falls back to the
    legacy total). Never ALTERs: this reads through the engines'
    READ-ONLY door connections — a missing column answers None (the
    next WRITE stamps the column and the door learns it)."""
    row = _verdict_row(conn, form, year, "rows_json")
    if not row or not row[0]:
        return None
    try:
        got = json.loads(str(row[0]) or "{}")
        return {str(k): int(v) for k, v in (got or {}).items()}
    except Exception:
        return None


def rows_json_matches(counts_now: dict[str, int],
                      stamped: dict[str, int] | None) -> bool:
    """[1.0.0.48] The PER-TABLE guard verdict — True when every table
    still carries exactly its stamped count. A None stamp is the
    caller's legacy-total business (answered before this helper).
    [1.0.0.50] openai's P2 on the 48 review, the schema-evolution
    hazard: a table the CURRENT walk counts but the stamp never
    carried (a stamp predating the table) answered KeyError — a
    guard mismatch became an EXCEPTION instead of failing open to
    the honest re-parse. An unstamped table now reads −1: the
    counts can never match, the guard answers False, and the engine
    re-parses — the exact fail-open the guard exists to protect."""
    if not stamped:
        return False
    keys = set(stamped) | set(counts_now)
    return all(int(counts_now.get(k, 0)) == int(stamped.get(k, -1))
               for k in keys)


def refresh_synced_at(conn, form: str | None, year: int,
                      when: str) -> bool:
    """[1.0.0.47] deepseek's P2-1 — A VERIFIED-UNCHANGED CHECK IS A
    SUCCESSFUL SYNC: the 46 skip branch wrote nothing, so ``synced_at``
    froze at the last PARSE and the Sincronização page called the
    source ``desatualizado`` >24h later, the boot auto-sync re-fired
    it and the "Sincronizar" button re-downloaded — for data that was
    verified current seconds ago. On a skip the stamp moves with the
    check. Best-effort by design (the skip verdict stands even when
    the tiny write cannot run).

    [1.0.0.48] TWO CONTRACTS (deepseek P2-1's tail + P3-1): only the
    NEWEST VERDICT row's stamp moves — the 47 blanket ``WHERE
    synced_at < ?`` refreshed EVERY row for the year, tying an older
    hash row's stamp to "now" and re-poisoning the ordering — and a
    row whose ``synced_at`` IS NULL heals now (``NULL < ?`` was never
    true, so a pre-column row read "never synced" forever and the
    boot auto-sync kept re-downloading)."""
    _ensure_zip_hash_column(conn)
    try:
        row = _verdict_row(conn, form, year, "synced_at")
        if row is None:
            return False      # no verdict row to refresh — nothing
            # was ever parsed for this year; the caller's skip never
            # fired, so there is no stamp to move
        cur = row[0]
        if cur and str(cur) >= str(when):
            return True       # already at/after the check's moment
        if cur:
            pred, args = ("synced_at = ?", (str(cur),))
        else:
            pred, args = ("synced_at IS NULL", ())
        where = ("form = ? AND year = ?" if form else "year = ?")
        base = ((form, year) if form else (year,))
        conn.execute(
            f"UPDATE sync_state SET synced_at = ? "
            f"WHERE {where} AND zip_hash IS NOT NULL "
            f"AND zip_hash != '' AND {pred}",
            (when,) + base + args)
        return True
    except sqlite3.Error:
        return False

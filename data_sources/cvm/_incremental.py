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
"""
from __future__ import annotations

import hashlib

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


def zip_sha256(raw: bytes) -> str:
    """The year ZIP's own sha256 — the content identity CVM's
    Last-Modified header never honestly carried."""
    return hashlib.sha256(raw).hexdigest()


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
    door that never fires). The rowid order is the insert order: the
    newest row whose verdict counts."""
    _ensure_zip_hash_column(conn)
    try:
        if form:
            row = conn.execute(
                "SELECT zip_hash FROM sync_state "
                "WHERE form = ? AND year = ? "
                "ORDER BY rowid DESC LIMIT 1", (form, year)).fetchone()
        else:
            row = conn.execute(
                "SELECT zip_hash FROM sync_state "
                "WHERE year = ? "
                "ORDER BY rowid DESC LIMIT 1", (year,)).fetchone()
    except sqlite3.Error:
        return False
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
    door's own contract)."""
    _ensure_zip_hash_column(conn)
    try:
        if form:
            conn.execute(
                "UPDATE sync_state SET zip_hash = ? "
                "WHERE form = ? AND year = ?",
                (zip_sha256(raw), form, year))
        else:
            conn.execute(
                "UPDATE sync_state SET zip_hash = ? WHERE year = ?",
                (zip_sha256(raw), year))
        return True
    except sqlite3.Error as e:
        try:
            print(f"[cvm] stamp_zip_hash({form or year}) falhou — "
                  f"o hash não foi gravado ({e}); o próximo sync "
                  "reprocessa o ano", file=sys.stderr)
        except Exception:
            pass
        return False


def refresh_synced_at(conn, form: str | None, year: int,
                      when: str) -> bool:
    """[1.0.0.47] deepseek's P2-1 — A VERIFIED-UNCHANGED CHECK IS A
    SUCCESSFUL SYNC: the 46 skip branch wrote nothing, so ``synced_at``
    froze at the last PARSE and the Sincronização page called the
    source ``desatualizado`` >24h later, the boot auto-sync re-fired
    it and the "Sincronizar" button re-downloaded — for data that was
    verified current seconds ago. On a skip the stamp moves with the
    check. Best-effort by design (the skip verdict stands even when
    the tiny write cannot run)."""
    try:
        if form:
            conn.execute(
                "UPDATE sync_state SET synced_at = ? "
                "WHERE form = ? AND year = ? AND synced_at < ?",
                (when, form, year, when))
        else:
            conn.execute(
                "UPDATE sync_state SET synced_at = ? "
                "WHERE year = ? AND synced_at < ?",
                (when, year, when))
        return True
    except sqlite3.Error:
        return False

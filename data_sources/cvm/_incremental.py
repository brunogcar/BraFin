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
    skips."""
    _ensure_zip_hash_column(conn)
    try:
        if form:
            row = conn.execute(
                "SELECT zip_hash FROM sync_state "
                "WHERE form = ? AND year = ?", (form, year)).fetchone()
        else:
            row = conn.execute(
                "SELECT zip_hash FROM sync_state "
                "WHERE year = ?", (year,)).fetchone()
    except sqlite3.Error:
        return False
    if not row or not row[0]:
        return False       # never parsed (or pre-46 state) — parse now
    return str(row[0]) == zip_sha256(raw)


def stamp_zip_hash(conn, form: str | None, year: int,
                   raw: bytes) -> None:
    """Record the parsed ZIP's hash — rides the engine's own
    sync_state write, inside its transaction."""
    _ensure_zip_hash_column(conn)
    if form:
        conn.execute(
            "UPDATE sync_state SET zip_hash = ? "
            "WHERE form = ? AND year = ?",
            (zip_sha256(raw), form, year))
    else:
        conn.execute(
            "UPDATE sync_state SET zip_hash = ? WHERE year = ?",
            (zip_sha256(raw), year))

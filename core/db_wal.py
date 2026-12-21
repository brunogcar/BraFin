"""core/db_wal.py — SQLite WAL mode setup for concurrent read/write.

[WebUI v1] Critical for the WebUI: concurrent reads (HTTP requests) +
background sync writes on the same SQLite files. Without WAL mode, sync
writes block UI reads and you get `database is locked` errors under load.

Sets on every DB at startup:
  PRAGMA journal_mode=WAL      — readers don't block writers (and vice versa)
  PRAGMA synchronous=NORMAL    — safe with WAL, ~2x faster than FULL
  PRAGMA busy_timeout=5000     — wait 5s on lock instead of immediate error
  PRAGMA foreign_keys=ON       — enforce FK constraints

WAL mode is persistent (stored in the DB header) — setting it once per DB
file is enough. This module is idempotent: re-running on an already-WAL
DB is a no-op.

Usage (call once at server startup, before any requests):
    from core.db_wal import enable_wal_on_all_dbs
    enabled, skipped, failed = enable_wal_on_all_dbs()
    print(f"[startup] WAL: {enabled} enabled, {skipped} already, {failed} failed")
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


def _set_wal_pragmas(db_path: Path, post_hook=None) -> str:
    """Open the DB, set WAL + pragmas. Returns 'enabled' | 'already' | 'failed'.

    WAL mode is persistent — once set, it stays. We detect "already WAL" by
    reading journal_mode back; if it's already 'wal', we skip the PRAGMA
    (still set the other pragmas which are per-connection, not persistent).

    [1.0.0.24] ``post_hook(conn)`` — an optional callable run with the
    OPEN connection right after the pragmas (the one connection this
    pass will ever open on this db): run.py's composition root uses it
    to ride the cotahist index belt (ensure_indexes) on the startup WAL
    walk — a db that only ever gets OPENED (read-only readers never
    call ensure_schema) gets its indexes the one guaranteed write
    visit of the boot. A hook failure is LOGGED, never propagated —
    the WAL result stands on its own (the hook is a passenger, not a
    precondition).
    """
    try:
        conn = sqlite3.connect(str(db_path), timeout=5)
        try:
            cur = conn.execute("PRAGMA journal_mode")
            current = cur.fetchone()
            current_mode = current[0] if current else ""
            if str(current_mode).lower() != "wal":
                conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA foreign_keys=ON")
            conn.commit()
            if post_hook is not None:
                try:
                    post_hook(conn)
                except Exception as exc:
                    print(f"[startup] WAL post-hook failed for "
                          f"{db_path.name}: {exc}", file=sys.stderr)
            return "already" if str(current_mode).lower() == "wal" else "enabled"
        finally:
            conn.close()
    except Exception:
        return "failed"


def enable_wal_on_all_dbs(database_root: Path | None = None,
                          post_hooks: dict | None = None) -> tuple[int, int, int]:
    """Enable WAL mode + pragmas on every SQLite DB under database_root.

    Walks the data root recursively, finds every *.db file, sets WAL pragmas.
    Idempotent — safe to call on every startup.

    [1.0.0.24] ``post_hooks`` — {filename → callable(conn)}: a db whose
    NAME matches a key runs its hook right after the pragmas (see
    _set_wal_pragmas — logged-not-raised on failure). core stays
    data-source-agnostic: run.py (the composition root) is the one
    that knows cotahist.db wants ensure_indexes; core just provides
    the ride.

    Returns: (enabled_count, already_wal_count, failed_count)
    """
    from core.config import cfg
    root = database_root or getattr(cfg, "database_root", None)
    if not root:
        return (0, 0, 0)
    root = Path(root)
    if not root.exists():
        return (0, 0, 0)

    hooks = post_hooks or {}
    enabled = 0
    already = 0
    failed = 0
    for db_path in sorted(root.rglob("*.db")):
        result = _set_wal_pragmas(db_path, post_hook=hooks.get(db_path.name))
        if result == "enabled":
            enabled += 1
        elif result == "already":
            already += 1
        else:
            failed += 1
    return (enabled, already, failed)


if __name__ == "__main__":
    # Manual test: python -m core.db_wal
    e, a, f = enable_wal_on_all_dbs()
    print(f"WAL: {e} enabled, {a} already WAL, {f} failed")

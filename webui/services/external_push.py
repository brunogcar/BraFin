"""webui/services/external_push.py — [1.0.0.43] THE EXTERNAL PUSH.

The user's own ask, verbatim: "from the moment we select external and
set db, its there where it would update with the run of webui, not the
files, we dont have to sync every time, the external db will be the
only and truth place for data". 1.0.0.42's answer was a MANUAL
``python -m database.migrate_pg --refresh`` after every sync round —
the user read that contract and asked for the honest automation.

THE ARCHITECTURE (docs/webui/POSTGRES.md carries the user-facing
half):

- the sync engines keep writing the FILES — that is their contract
  (the ingestion buffer; the migration's BEGIN-snapshot import reads
  them under WAL, never blocking a writer);
- with ``WEBUI_DB_SOURCE=external`` every sync verdict that landed
  data fires ONE PUSH of the files it wrote — same atomic
  per-file import the migration owns (one schema per file), landed
  in a STAGING schema and swapped into place with a millisecond
  ``DROP + ALTER … RENAME`` — a serving page NEVER waits behind a
  20M-row import (the 42 migration's in-transaction TRUNCATE held
  ACCESS EXCLUSIVE for the whole import; here the exclusive window
  is the swap alone, and a failed push leaves the serving copy
  UNTOUCHED — the staging schema is dropped, the old schema keeps
  serving);
- the two JSON user stores (webui_portfolio.json · webui_settings.json)
  push their ONE document on every save — the server copy is never
  more than one save behind.

Reads never knew the difference: the pages already ride
``catalog.connect`` (the external layer), and the push keeps the
server side current without a manual step.

Kill switch: ``WEBUI_EXTERNAL_PUSH=0`` keeps 42's manual contract
(--refresh) for whoever wants it.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path


def _db_url() -> str:
    import os
    return (os.environ.get("WEBUI_DB_URL") or "").strip()


def external_push_enabled() -> bool:
    """External mode on + URL set + not opted out (the kill switch
    keeps the manual --refresh contract available)."""
    import os
    if (os.environ.get("WEBUI_EXTERNAL_PUSH", "1").strip()
            in ("0", "false", "no", "off")):
        return False
    try:
        from data_sources._base.catalog import db_source
        mode, url = db_source()
    except Exception:
        return False
    return mode == "external" and bool(url)


def _stage_for(schema: str) -> str:
    """The staging schema name (``<schema>__push``, hashed tail when
    the suffix would cross PostgreSQL's 63-byte identifier limit)."""
    s = f"{schema}__push"
    if len(s) > 63:
        import hashlib
        h = hashlib.sha1(schema.encode("utf-8")).hexdigest()[:10]
        s = f"{schema[:52]}__{h}"
    return s


_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _schema_lock(schema: str) -> threading.Lock:
    with _locks_guard:
        lk = _locks.get(schema)
        if lk is None:
            lk = threading.Lock()
            _locks[schema] = lk
        return lk


def push_file(path: Path) -> tuple[int, int]:
    """One file → its staging schema → the atomic swap. Raises on
    failure (the caller owns the message); the serving schema is
    never damaged — a failed push drops the staging copy and the
    old schema keeps serving, exactly the never-degrade contract.

    Returns (tables, rows) — the import's own verdict."""
    from database.migrate_pg import _import_file, _open_pg
    from data_sources._base.pg import schema_for
    schema = schema_for(path)
    stage = _stage_for(schema)
    url = _db_url()
    with _schema_lock(schema):
        pg = _open_pg(url)
        try:
            tables, rows = _import_file(
                pg, path, refresh=True, dry=False,
                schema_override=stage)
            # ── THE SWAP (one short transaction: catalog-only
            #    operations — milliseconds, not the import's
            #    minutes; a reader mid-flight waits only this long)
            for attempt in (1, 2):
                try:
                    with pg.transaction():
                        with pg.cursor() as c:
                            c.execute(
                                f'DROP SCHEMA IF EXISTS "{schema}" '
                                f"CASCADE")
                            c.execute(
                                f'ALTER SCHEMA "{stage}" RENAME TO '
                                f'"{schema}"')
                    break
                except Exception:
                    if attempt == 2:
                        # the swap lost the lock race twice — the
                        # staging copy goes, the serving copy stays
                        try:
                            with pg.cursor() as c:
                                c.execute(
                                    f'DROP SCHEMA IF EXISTS "{stage}" '
                                    f"CASCADE")
                        except Exception:
                            pass   # a later push's refresh drops it
                        raise
                    time.sleep(2.0)
            # the import log answers the REAL schema (the import
            # itself stamped the staging name)
            with pg.cursor() as c:
                c.execute(
                    "DELETE FROM public.brafin_import_log "
                    "WHERE schema_name = %s", (stage,))
                c.execute(
                    "INSERT INTO public.brafin_import_log "
                    "(schema_name, imported_at, tables, rows) "
                    "VALUES (%s, now(), %s, %s) "
                    "ON CONFLICT (schema_name) DO UPDATE SET "
                    "imported_at = now(), tables = EXCLUDED.tables, "
                    "rows = EXCLUDED.rows",
                    (schema, tables, rows))
            return tables, rows
        finally:
            pg.close()


def push_changed_since(since: float) -> str:
    """Every .db under the resolved data root whose mtime moved past
    ``since`` (the sync's own clock — a no-op run pushes nothing).
    Returns the PT-BR note for the job verdict ("" when nothing
    changed). Never raises — a push failure answers its own honest
    note and the files' verdict stands."""
    if not external_push_enabled():
        return ""
    try:
        from data_sources._base.catalog import resolve_data_root
        root, _label = resolve_data_root()
    except Exception:
        return ""
    changed: list[Path] = []
    try:
        for p in sorted(root.rglob("*.db")):
            try:
                if p.stat().st_mtime >= since - 2.0:
                    changed.append(p)
            except OSError:
                continue
    except OSError:
        return ""
    if not changed:
        return ""
    ok: list[str] = []
    fail: list[str] = []
    total_rows = 0
    for p in changed:
        rel = p.relative_to(root) if p.is_relative_to(root) else p
        try:
            _t, rows = push_file(p)
            total_rows += rows
            ok.append(str(rel))
        except Exception as e:
            fail.append(f"{rel}: {e}")
            # [1.0.0.43] THE EARLY STOP: on a connection-class
            # failure (the server down / refusing — the user's own
            # `too many clients` run), trying the NEXT files only
            # multiplies the connect_timeout stall on a sync thread
            # that already finished its real work. The first failure
            # answers; the next sync retries.
            if ("connection" in str(e).lower()
                    or "too many clients" in str(e).lower()):
                break
    if ok and not fail:
        names = ", ".join(ok[:3]) + ("…" if len(ok) > 3 else "")
        return (f" · servidor atualizado ({len(ok)} arquivo(s) · "
                f"{total_rows:,} linhas — {names})")
    if ok:
        return (f" · servidor PARCIALMENTE atualizado ({len(ok)} de "
                f"{len(changed)}; {fail[0][:120]})")
    return (f" — o servidor NÃO recebeu a cópia: {fail[0][:140]} "
            "(os arquivos seguem íntegros; o próximo push repete)")


_mirror_fail_until = 0.0        # monotonic — a down server's cooldown


def push_json_store(name: str) -> str:
    """The two JSON user stores' write-through: the save already
    wrote the FILE (the write-ahead local copy); this mirrors the one
    document to the server's JSONB row. Never raises — a failed
    mirror logs and the local save stands (the next save retries).

    [1.0.0.43] THE COOLDOWN (the user's own run): the mirror opens
    one write connection per save, and a server that is DOWN (or
    refusing — `too many clients`) must not tax EVERY mutation with
    a connect timeout. The first failure arms a 60s cooldown: the
    saves stay instant-local, the mirror retries when it expires."""
    global _mirror_fail_until
    if not external_push_enabled():
        return ""
    if time.monotonic() < _mirror_fail_until:
        return ""            # cooldown — the save never waits on a
        # down server
    try:
        from data_sources._base.catalog import resolve_data_root
        from database.migrate_pg import _import_json_store, _open_pg
        root, _label = resolve_data_root()
        if not (root / name).exists():
            return ""
        pg = _open_pg(_db_url())
        try:
            _import_json_store(pg, root, name, dry=False)
        finally:
            pg.close()
        return " · espelhado no servidor"
    except Exception as e:
        _mirror_fail_until = time.monotonic() + 60.0
        print(f"[external-push] AVISO: o espelho de {name} falhou "
              f"({e}); o arquivo local segue íntegro — a próxima "
              f"gravação repete (cooldown de 60s)", flush=True)
        return ""

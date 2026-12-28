"""webui/services/external_push.py — [1.0.0.43 → 1.0.0.44] THE
EXTERNAL SERVER'S OWN SERVICE LAYER.

[1.0.0.43] born as THE EXTERNAL PUSH — files first, then a staging
schema + atomic swap per verdict. [1.0.0.44] the honest architecture
the user asked for from the start lands: with ``WEBUI_DB_SOURCE=
external`` the sync engines write DIRECTLY to the server
(``data_sources/_base/pg.py``'s write layer — the files are no
longer the ingestion buffer). This module keeps the machinery the
recovery door needs:

- ``external_direct_writes()`` — the knob's honest answer
  (``WEBUI_DB_WRITE=file`` returns 43's files+push contract);
- ``push_file``/``push_changed_since`` — the staging swap, now the
  RECOVERY path (a torn direct-write server, a ``--refresh``), never
  the hot lane;
- ``push_json_store`` — the two JSON user stores' write-through
  mirror (still the save path: file + server, one save);
- ``read_json_store``/``bootstrap_json_store`` — the server → file
  boot direction: a machine pointing at a populated server without
  local files pulls its portfolio/settings on the first boot;
- ``boot_maintenance`` — the one-time server index backfill (the
  migrated server had PKs and nothing else; the carteira baselines
  scanned 19.9M rows per card).

Kill switches: ``WEBUI_EXTERNAL_PUSH=0`` (the push) and
``WEBUI_DB_WRITE=file`` (the direct writes) — both documented in
docs/webui/POSTGRES.md.
"""
from __future__ import annotations

import json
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

def external_direct_writes() -> bool:
    """[1.0.0.44] The architecture's own answer: external mode on AND
    the writes aimed at the server (``WEBUI_DB_WRITE=file`` is 43's
    files+push contract — the recovery door)."""
    import os
    if (os.environ.get("WEBUI_DB_WRITE", "postgres").strip().lower()
            in ("file", "0", "false", "no", "off")):
        return False
    try:
        from data_sources._base.catalog import db_source
        mode, url = db_source()
    except Exception:
        return False
    return mode == "external" and bool(url)


def read_json_store(name: str) -> dict | list | None:
    """[1.0.0.44] The server's copy of one JSON user store (the
    portfolio / the settings), parsed — None when the server has no
    row (a store that never rode a --json-stores import or a save's
    mirror)."""
    if not external_push_enabled():
        return None
    try:
        from database.migrate_pg import _clean_ident, _open_pg
        table = _clean_ident(name)
        pg = _open_pg(_db_url())
        try:
            with pg.cursor() as c:
                c.execute(f'SELECT doc FROM "public"."{table}"')
                row = c.fetchone()
        finally:
            pg.close()
        if row is None:
            return None
        doc = row[0]
        if isinstance(doc, str):
            doc = json.loads(doc)
        return doc
    except Exception:
        return None


def bootstrap_json_store(name: str) -> str:
    """[1.0.0.44] The server → file boot direction: when the FILE is
    absent and the server carries the document, the document lands as
    the local file (a fresh machine pointing at a populated server
    gets its portfolio/settings on the first boot — the read side of
    "the external db will be the only and truth place for data").
    Best-effort, never raises; returns the PT-BR note ("").
    """
    if not external_push_enabled():
        return ""
    try:
        from data_sources._base.catalog import resolve_data_root
        root, _label = resolve_data_root()
        p = root / name
        if p.exists():
            return ""            # the file owns this machine already
        doc = read_json_store(name)
        if not doc:
            return ""
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(doc, indent=2, ensure_ascii=False),
                     encoding="utf-8")
        return f" · {name} puxado do servidor"
    except Exception as e:
        print(f"[external] AVISO: o bootstrap de {name} falhou "
              f"({e})", flush=True)
        return ""


def boot_maintenance() -> str:
    """[1.0.0.44] The boot's ONE server-side maintenance pass — the
    index backfill (migrate_pg.ensure_server_indexes owns the walk;
    one-time by stamp). Answers its own PT-BR note; never raises.

    [1.0.0.45] THE GATE WIDENED (my own review of 44): the walk rode
    the PUSH door — ``external_push_enabled()`` is true only under
    ``WEBUI_DB_WRITE=file``, so in the DIRECT-WRITE mode (the 44
    default!) the backfill NEVER ran: a 42/43-migrated server kept
    its PK-only scans (the carteira cards) AND its plain bigint
    "empresas" ids (the user's own ITR run — ``null value in column
    "id"``). External mode is the only gate now, whichever door the
    writes ride."""
    try:
        from data_sources._base.catalog import db_source
        if db_source()[0] != "external":
            return ""
    except Exception:
        return ""
    try:
        from database.migrate_pg import ensure_server_indexes
        note = ensure_server_indexes(_db_url())
        if note:
            print(f"[startup] servidor PostgreSQL: {note}", flush=True)
        return note
    except Exception as e:
        print(f"[startup] AVISO: o pass de índices falhou ({e}) — "
              "o próximo boot repete", flush=True)
        return ""

"""database/migrate_pg.py — [1.0.0.41 → 1.0.0.42] THE ONE-SHOT
SQLite → PostgreSQL IMPORT (the user's ask: "dont autorun migration
to copy files to db, but tell me commands, create script").

    python -m database.migrate_pg <url> [--dry-run] [--domain ddm]
                                    [--verify] [--refresh]
                                    [--json-stores]

What it does, one command per step — nothing ever autoruns:

  1. INVENTORY — walks the data root the app itself reads (the same
     resolver chain: WEBUI_DATA_ROOT → DATABASE_ROOT → default),
     one SQLite file per domain folder + the two JSON stores.
  2. DDL — ONE PG SCHEMA PER FILE (``<domain>_<file>`` — the
     [1.0.0.42] fix for the sync_state collision that killed the
     user's own 41 run: b3/after_hours.db and b3/brapi.db both own
     a ``sync_state`` with DIFFERENT columns, and 41's per-folder
     schema had them overwrite each other); every table keeps its
     SQLite name and its columns LOWERCASED (unquoted engine SQL
     folds to lowercase in PostgreSQL — with the DDL folded to
     match, the b3 family's CamelCase columns answer through the
     case-insensitive row layer). The type map is the honest three
     (INTEGER→bigint, REAL→double precision, TEXT→text, BLOB→bytea)
     + a ``sqlite_master`` compat table per schema (the probes that
     read it keep answering — including the ORIGINAL-case DDL the
     ``PRAGMA table_info`` translation parses). The two JSON stores
     become JSONB tables (§9b's own call).
  3. COPY — SELECT * → chunked executemany INSERTs, all inside ONE
     transaction PER FILE (an import either lands whole or rolls
     back — a failed file is reported and the walk continues; the
     server never keeps a half-truncated table the way 41's
     TRUNCATE-then-fail could). ``--refresh`` DROPs the file's
     schema CASCADE first (the re-sync of the read-only copy after
     the app's syncs move the files).
  4. VERIFY — per table: row count on both sides (the honest COUNT
     contract — no checksum is claimed; 41's docstring promised a
     sampled md5 it never ran); ``--verify --json-stores`` also
     checks the JSONB copies. The walk survives a missing table
     (autocommit — one bad table never aborts the rest the way the
     user's 41 run showed).

Every import also stamps ``public.brafin_import_log`` (schema,
imported_at, tables, rows) — the server copy's own age, the signal
the sync surfaces read.

A ``lock_timeout`` of 15s fails the walk LOUDLY instead of hanging
(the 41 shape: a pooled reader idle-in-transaction blocked the
TRUNCATE forever; the [1.0.0.42] read layer is autocommit so the
lock class is gone — the timeout is the belt).

Exit 0 only when every step it ran answered green; the report is
PT-BR, credentials masked everywhere (the probe's own discipline).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

_CHUNK = 500


def _mask(url: str) -> str:
    from data_sources._base.catalog import db_url_masked
    return db_url_masked(url)


def _root() -> Path:
    from data_sources._base.catalog import resolve_data_root
    return resolve_data_root()[0]


def _files(root: Path, domain: str | None) -> list[Path]:
    """The importable SQLite files: one per domain folder, the same
    inventory the preflight panel walks (skipping the caches + the
    dump folder — both rebuilt, never user data)."""
    out: list[Path] = []
    for dom_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        if dom_dir.name in ("cache", "ddm_dumps"):
            continue
        if domain and dom_dir.name != domain:
            continue
        for f in sorted(dom_dir.glob("*.db")):
            out.append(f)
    return out


def _pg_type(decl: str) -> str:
    # [1.0.0.44] ONE truth: the writer's own map (a table created by
    # a direct-write sync and the same table imported by the
    # migration must be the SAME shape, byte for byte)
    from data_sources._base.pg import sqlite_type_to_pg
    return sqlite_type_to_pg(decl)


def _clean_ident(name: str) -> str:
    # [1.0.0.44] the writer's own fold (same rule, one place)
    from data_sources._base.pg import _clean_ident as _fold
    return _fold(name)


def _open_pg(url: str):
    """The migration's own connection: autocommit + explicit
    ``transaction()`` blocks per import (the atomic per-file shape),
    a 15s lock_timeout (fail loud, never hang). [1.0.0.43]
    ``connect_timeout=8`` joined (the user's own run: an
    unreachable server stalled every push/mirror for the OS TCP
    timeout — the import path must fail FAST, the way the read
    pool always has)."""
    import psycopg
    pg = psycopg.connect(url, autocommit=True, connect_timeout=8)
    pg.execute("SET lock_timeout = '15s'")
    return pg


def _import_file(pg, path: Path, refresh: bool, dry: bool,
                 schema_override: str | None = None) -> tuple[int, int]:
    """One file → one schema, ONE transaction (atomic: whole-file or
    nothing). Returns (tables, rows).

    [1.0.0.43] ``schema_override`` — the external push's staging
    name (webui/services/external_push.py): the import lands in
    ``<schema>__push`` and swaps into place with a millisecond
    catalog rename, so a serving page never waits behind the import
    (None keeps the migration CLI's own behavior byte-for-byte).

    [1.0.0.43] THE SOURCE SNAPSHOT (openai's P1, RAN the underlying
    behavior): 42 opened the source read-only with NO explicit BEGIN,
    so Python's sqlite3 ran every inventory/table SELECT as its own
    implicit transaction — a sync committing between two table reads
    gave the import a MIXED generation (old observations + new
    sync_state, published together and stamped as one consistent
    import). ``BEGIN`` now runs before the first inventory query and
    holds until the file's import is done: one read transaction, one
    generation — free under WAL (the app's own startup pass keeps
    every db journal_mode=wal, readers never block writers), the
    same discipline the verify walk rides."""
    from data_sources._base.pg import (
        schema_for, translate_create_index as _tci,
    )
    from data_sources._sqlite_uri import ro_uri
    schema = schema_override or schema_for(path)
    src = sqlite3.connect(ro_uri(path), uri=True)
    src.row_factory = sqlite3.Row
    src.execute("BEGIN")                # the generation this import sees
    tables = [r["name"] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    n_rows = 0
    try:
        if dry:
            for table in tables:
                cols = list(src.execute(
                    f'PRAGMA table_info("{table}")'))
                if not cols:
                    continue
                print(f"  [ddl] {schema}.{_clean_ident(table)} ("
                      + ", ".join(
                          f"{_clean_ident(c['name'])} "
                          f"{_pg_type(c['type'])}" for c in cols)
                      + "…)")
            return len(tables), 0

        # ── ONE transaction: DDL + TRUNCATE + every INSERT + the
        #    compat master — commit once at the end (an import
        #    either lands whole or rolls back whole)
        with pg.transaction():
            with pg.cursor() as c:
                if refresh:
                    c.execute(f'DROP SCHEMA IF EXISTS "{schema}" '
                              f"CASCADE")
                c.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
                # [1.0.0.44] THE INDEX DOOR'S OWN PATH — the file's
                # CREATE INDEX statements ride UNQUALIFIED table names
                # (SQLite has no schemas); without this SET the index
                # pass below searched ``public`` and died on `relation
                # "cash_dividends" does not exist` — the AVISO caught
                # it, but a FAILED statement poisons a PostgreSQL
                # transaction: everything after answered `current
                # transaction is aborted` and the WHOLE import rolled
                # back (the rig's dividends.db proved it end to end).
                # SET LOCAL lives and dies inside this transaction.
                c.execute(f'SET LOCAL search_path TO "{schema}", '
                          f"public")
                c.execute(f'CREATE TABLE IF NOT EXISTS '
                          f'"{schema}"."sqlite_master" '
                          "(type text, name text, tbl_name text, "
                          "rootpage bigint, sql text)")
            # [1.0.0.44→45] THE ROWID-ALIAS MARKER — table_info answers
            # the pk flag but never the identity; the engines INSERT
            # without the id on EVERY single-column INTEGER primary
            # key (inline ``id INTEGER PRIMARY KEY`` and table-level
            # ``x INTEGER, PRIMARY KEY(x)`` are the SAME rowid alias
            # in SQLite — the 44 AUTOINCREMENT-only rule missed the
            # bare shape). A plain bigint PK refuses every one of
            # those INSERTs (`null value in column "id"` — the user's
            # own ITR run), so ANY single-column INTEGER pk imports
            # as GENERATED BY DEFAULT AS IDENTITY.
            for table in tables:
                cols = list(src.execute(
                    f'PRAGMA table_info("{table}")'))
                if not cols:
                    continue
                t = _clean_ident(table)
                # composite PKs need a TABLE-level constraint
                # (SQLite's pk flag is per-column; two flags ≠ two
                # inline PRIMARY KEYs)
                pk_cols = [_clean_ident(c["name"]) for c in cols
                           if c["pk"]]
                ddl_cols = ", ".join(
                    f'"{_clean_ident(c["name"])}" '
                    f"{_pg_type(c['type'])}" for c in cols)
                if len(pk_cols) == 1:
                    # [1.0.0.44] → [1.0.0.45] the identity rides the
                    # pk column's own definition (the engines INSERT
                    # without the id — a plain bigint PK would refuse
                    # every one of them). The PK stays a table-level
                    # constraint (the composite twin below is the
                    # same shape).
                    pk_c = pk_cols[0]
                    from data_sources._base.pg import (
                        _rowid_alias_type,
                        _sync_identity_sequence,
                    )
                    # [1.0.0.46] THE ONE PREDICATE — exact INTEGER only
                    # (openai's P2: INT/BIGINT pks never alias the
                    # rowid in SQLite, so they import as plain PKs on
                    # both engines); the module-level helper is the
                    # same truth the writer door and the heal own
                    def _bump(c):
                        if (_clean_ident(c["name"]) == pk_c
                                and _rowid_alias_type(
                                    c["type"] or "")):
                            return (f'"{_clean_ident(c["name"])}" '
                                    f"{_pg_type(c['type'])} "
                                    "GENERATED BY DEFAULT AS "
                                    "IDENTITY")
                        return (f'"{_clean_ident(c["name"])}" '
                                f"{_pg_type(c['type'])}")
                    ddl_cols = ", ".join(_bump(c) for c in cols)
                    ddl_cols += f', PRIMARY KEY ("{pk_cols[0]}")'
                elif pk_cols:
                    ddl_cols += ", PRIMARY KEY (" + ", ".join(
                        f'"{p}"' for p in pk_cols) + ")"
                with pg.cursor() as c:
                    c.execute(f'CREATE TABLE IF NOT EXISTS '
                              f'"{schema}"."{t}" ({ddl_cols})')
                    # the import is a FULL copy: a re-run clears the
                    # table first (idempotent — a partial import
                    # never accumulates duplicates; --refresh is the
                    # stronger DROP for schema changes)
                    c.execute(f'TRUNCATE "{schema}"."{t}"')
                col_names = [_clean_ident(c["name"]) for c in cols]
                col_list = ", ".join(
                    chr(34) + cn + chr(34) for cn in col_names)
                insert = (f'INSERT INTO "{schema}"."{t}" '
                          f"({col_list}) "
                          f"VALUES ({', '.join(['%s'] * len(col_names))})")
                # ONE select, chunked fetches (the fetchmany cursor
                # advances — re-executing per chunk would restart the
                # result set and re-insert the first chunk forever)
                sel_cols = ", ".join(
                    chr(34) + c["name"] + chr(34) for c in cols)
                cur = src.execute(
                    f'SELECT {sel_cols} FROM "{table}"')
                while True:
                    rows = cur.fetchmany(_CHUNK)
                    if not rows:
                        break
                    with pg.cursor() as c:
                        c.executemany(
                            insert, [tuple(r) for r in rows])
                    n_rows += len(rows)
                # [1.0.0.46] THE SEQUENCE RIDES THE IMPORT — the
                # explicit-id rows above never advanced the identity's
                # own sequence (GENERATED BY DEFAULT does not bump it),
                # and the first id-less INSERT the engines issue would
                # answer `duplicate key ... violates unique
                # constraint` on id=1 (all three 45 reviews' P1). One
                # setval puts the sequence at MAX(id) — right here,
                # per table, before the year's walk moves on.
                if len(pk_cols) == 1 and _rowid_alias_type(
                        next((c["type"] or "" for c in cols
                              if _clean_ident(c["name"]) == pk_cols[0]),
                             "")):
                    with pg.cursor() as c:
                        _sync_identity_sequence(c, schema, t,
                                                pk_cols[0])
            # sqlite_master itself (compat data — TRUNCATEd too: 41
            # let a re-import append the master list again, and the
            # verify walk filtered sqlite_% so it never flagged it)
            master = [(r["type"], r["name"], r["tbl_name"],
                       r["rootpage"] or 0, r["sql"] or "")
                      for r in src.execute(
                          "SELECT type, name, tbl_name, rootpage, "
                          "sql FROM sqlite_master WHERE name NOT "
                          "LIKE 'sqlite_%'")]
            with pg.cursor() as c:
                c.execute(f'TRUNCATE "{schema}"."sqlite_master"')
                if master:
                    c.executemany(
                        f'INSERT INTO "{schema}"."sqlite_master" '
                        "(type, name, tbl_name, rootpage, sql) "
                        "VALUES (%s,%s,%s,%s,%s)", master)
            # [1.0.0.44] THE FILE'S OWN INDEXES — 42/43 imported PKs
            # only, so every non-PK lookup on the server was a full
            # table scan: the carteira baselines read cotahist (19.9M
            # rows) symbol-by-symbol and answered 70s+ per card. The
            # file's CREATE INDEX statements (its own belt — the
            # cotahist idx_* family, contas' empresa/codigo/meses/
            # grupo, every FRE bridge lookup) now ride the import,
            # translated by the SAME map the writer's ensure_schema
            # owns (one truth, two doors). sqlite_autoindex rows carry
            # sql NULL (PK/UNIQUE backing, already built by the
            # PRIMARY KEY constraints) — they skip.
            with pg.cursor() as c:
                n_idx = 0
                for idx in src.execute(
                        "SELECT name, sql FROM sqlite_master "
                        "WHERE type='index' AND sql IS NOT NULL "
                        "AND name NOT LIKE 'sqlite_%'"):
                    # [1.0.0.44] THE SAVEPOINT BELT — an except around
                    # c.execute cannot un-poison a PostgreSQL
                    # transaction: the failed statement already aborted
                    # it, and every later command (the import log, the
                    # compat master) answered `current transaction is
                    # aborted` (the rig's index-bearing dividends.db
                    # proved the whole-import rollback). ROLLBACK TO
                    # SAVEPOINT keeps the import alive past one unusable
                    # index — the AVISO still names it. [1.0.0.45]
                    # deepseek's P2-4: ROLLBACK TO leaves the savepoint
                    # ALIVE — the RELEASE closes it (the stack no
                    # longer grows with every failed index).
                    c.execute("SAVEPOINT brafin_idx")
                    try:
                        c.execute(_tci(str(idx["sql"])))
                        c.execute("RELEASE SAVEPOINT brafin_idx")
                        n_idx += 1
                    except Exception as e:
                        c.execute("ROLLBACK TO SAVEPOINT brafin_idx")
                        c.execute("RELEASE SAVEPOINT brafin_idx")
                        print(f"    AVISO: índice {idx['name']} pulou "
                              f"({e})", flush=True)
            # the import log — the server copy's own age (the sync
            # surfaces read it; see external_import_state)
            with pg.cursor() as c:
                c.execute(
                    "CREATE TABLE IF NOT EXISTS "
                    "public.brafin_import_log (schema_name text "
                    "PRIMARY KEY, imported_at timestamptz NOT NULL "
                    "DEFAULT now(), tables bigint, rows bigint)")
                c.execute(
                    "INSERT INTO public.brafin_import_log "
                    "(schema_name, imported_at, tables, rows) "
                    "VALUES (%s, now(), %s, %s) "
                    "ON CONFLICT (schema_name) DO UPDATE SET "
                    "imported_at = now(), tables = EXCLUDED.tables, "
                    "rows = EXCLUDED.rows",
                    (schema, len(tables), n_rows))
                if n_idx:
                    print(f"    · {n_idx} índices criados",
                          flush=True)
        # [1.0.0.45] deepseek's P3: the transaction context above
        # already commits on exit — the inner commit was redundant
    finally:
        src.close()
    return len(tables), n_rows


def _verify_file(pg, path: Path) -> list[str]:
    """Per-table counts, both sides (the honest COUNT contract — the
    docstring promises no checksum; [1.0.0.42] the walk is per-table
    independent: a missing table reports itself without aborting
    everything after it the way the user's 41 run did)."""
    from data_sources._base.pg import schema_for
    from data_sources._sqlite_uri import ro_uri
    problems: list[str] = []
    schema = schema_for(path)
    src = sqlite3.connect(ro_uri(path), uri=True)
    src.row_factory = sqlite3.Row
    src.execute("BEGIN")   # [1.0.0.43] one snapshot for the whole walk
    tables = [r["name"] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for table in tables:
        t = _clean_ident(table)
        n_src = src.execute(
            f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]
        try:
            with pg.cursor() as c:
                c.execute(f'SELECT COUNT(*) FROM "{schema}"."{t}"')
                n_pg = c.fetchone()[0]
        except Exception as e:
            problems.append(f"{schema}.{t}: {e}")
            continue
        if n_src != n_pg:
            problems.append(f"{schema}.{t}: {n_src} linhas no arquivo "
                            f"× {n_pg} no servidor")
    # [1.0.0.45] deepseek's P3: close the generation snapshot the
    # same explicit way the import walk does (a read-only BEGIN left
    # to the close is safe but inconsistent with its own twin)
    try:
        src.rollback()
    except sqlite3.Error:
        pass
    src.close()
    return problems


def _verify_json_stores(pg, root: Path) -> list[str]:
    """[1.0.0.42] --verify --json-stores: the two JSONB copies exist
    and carry their one row (41's --verify ignored the flag). Only
    the stores that EXIST on the file side are checked — a missing
    file was never imported (that is the file side's own verdict,
    not a divergence).

    [1.0.0.43] openai's P2-5 (existence is not equality): a row
    count can pass on ANY document — a stale copy from a previous
    import (a different portfolio, an older settings doc) read
    "tudo confere". The verify now reads the server's ``doc`` and
    compares the PARSED documents (normalized JSON, key order and
    formatting differences don't count — structural equality does)."""
    problems: list[str] = []
    for name in ("webui_portfolio.json", "webui_settings.json"):
        if not (root / name).exists():
            continue
        table = _clean_ident(name)
        try:
            with open(root / name, encoding="utf-8") as fh:
                local = json.load(fh)
        except (json.JSONDecodeError, OSError) as e:
            problems.append(
                f"{name}: o arquivo local não pôde ser lido ({e})")
            continue
        try:
            with pg.cursor() as c:
                c.execute(f'SELECT doc FROM "public"."{table}"')
                row = c.fetchone()
            if row is None:
                problems.append(
                    f"public.{table}: 0 linhas — o store JSON não foi "
                    "importado (rode com --json-stores)")
                continue
            # psycopg answers jsonb already PARSED (a dict/list); the
            # raw-string shape only rides a text-cast read
            doc = row[0]
            if isinstance(doc, str):
                doc = json.loads(doc)
            if doc != local:
                problems.append(
                    f"public.{table}: o documento no servidor DIFFERE "
                    "do arquivo — atualize com --json-stores")
        except Exception as e:
            problems.append(f"public.{table}: {e}")
    return problems


def _import_json_store(pg, root: Path, name: str,
                       dry: bool) -> None:
    """webui_portfolio.json / webui_settings.json → one JSONB row
    each (§9b's own call): the store is ONE document, the server copy
    is ONE row — the honest shape for a document."""
    p = root / name
    if not p.exists():
        return
    doc = json.loads(p.read_text(encoding="utf-8"))
    if dry:
        print(f"  [ddl] public.{_clean_ident(name)} (jsonb)")
        return
    table = _clean_ident(name)
    with pg.transaction():
        with pg.cursor() as c:
            c.execute(f'CREATE SCHEMA IF NOT EXISTS "public"')
            c.execute(f'DROP TABLE IF EXISTS "public"."{table}"')
            c.execute(f'CREATE TABLE "public"."{table}" '
                      "(doc jsonb NOT NULL, imported_at timestamptz "
                      "DEFAULT now())")
            c.execute(
                f'INSERT INTO "public"."{table}" (doc) VALUES (%s)',
                (json.dumps(doc),))
    return


# [1.0.0.50] THE BOOT WALK'S OWN FAILURE LEDGER — the user's boot
# line ("2 falha(s) — o próximo boot repete o pass") named nothing;
# every failed item now rides stderr with schema + name + error, and
# the note carries the first few (capped — one line each).
_FAIL_DETAILS: list[str] = []

# [1.0.0.51] the INAPPLICABLE ledger — indexes whose column the
# server's own table genuinely lacks (any case): a named skip that
# still stamps (see _resolve_index_refs). Never a forever-failure.
_SKIP_DETAILS: list[str] = []


def _sp(cur, name: str) -> bool:
    """[1.0.0.51] THE AUTOCOMMIT TRUTH — the walk's own connection is
    autocommit (one transaction per statement), and a SAVEPOINT needs
    a transaction block: the 47 belt's savepoints answered
    ``NoActiveSqlTransaction`` here and the 47-era silent swallow
    hid that the sequence repair NEVER RAN on this walk (every boot
    — the 50 silent-success class, now named). The belt keeps its
    transaction-mode shape; a bare connection answers False and the
    caller runs its statement WITHOUT one (autocommit isolates a
    failure to the statement itself — no transaction to poison)."""
    try:
        cur.execute(f"SAVEPOINT {name}")
        return True
    except Exception:
        return False


def _sp_end(cur, name: str, rollback: bool = False) -> None:
    """Release (or roll back) a savepoint _sp opened — never raises
    (a dead savepoint is the autocommit no-op)."""
    try:
        if rollback:
            cur.execute(f"ROLLBACK TO SAVEPOINT {name}")
        cur.execute(f"RELEASE SAVEPOINT {name}")
    except Exception:
        pass


def _skip_note(schema: str, what: str) -> None:
    msg = f"{schema}.{what}"
    print(f"[pg-walk] índice INAPLICÁVEL neste servidor: {msg}",
          file=sys.stderr, flush=True)
    if len(_SKIP_DETAILS) < 6:
        _SKIP_DETAILS.append(msg)


def _fail_note(schema: str, what: str, exc: BaseException) -> None:
    msg = f"{schema}.{what}: {type(exc).__name__}: {exc}"
    print(f"[pg-walk] FALHA ao criar {msg}", file=sys.stderr,
          flush=True)
    if len(_FAIL_DETAILS) < 6:
        _FAIL_DETAILS.append(msg)


# [1.0.0.51] THE WALK'S OWN CASE-RESOLVER — the user's own boot line
# (``b3.índice idx_after_hours_TckrSymb: UndefinedColumn: column
# "tckrsymb" does not exist``, BOTH after_hours indexes, every boot,
# reproduced against a real server): the 41-era tables carry the
# QUOTED CamelCase columns ("TckrSymb"), translate_create_index's
# output references the bare unquoted name (folds to tckrsymb
# server-side) and the index can NEVER be built — a forever-failing
# pass that stamps nothing and re-walks the whole server every boot.
# The resolver maps the ON table and every column to the SERVER's
# own spelling (case-insensitive lookup, quoted emit) before the
# statement runs. ``None`` from a column means the table exists and
# genuinely lacks it (any case) — the index is INAPPLICABLE to
# this server shape, a named skip, never a forever-failure.
def _resolve_index_refs(pg, schema: str, translated: str,
                        cols_cache: dict) -> tuple[str, str | None]:
    """(rewritten statement | unchanged, resolved-tail | None).

    Returns (stmt, tail): ``tail`` None → the parser gave up (the
    caller executes ``stmt`` untranslated, today's behavior); a
    ``"inapplicable: <col>"`` tail → the named skip verdict; any
    other tail → ``stmt`` carries the resolved ON clause."""
    import re as _re
    m = _re.search(
        r'(?is)\bON\s+([A-Za-z_][A-Za-z0-9_]*)\s*\((.*?)\)\s*;?\s*$',
        translated)
    if not m:
        return translated, None
    tbl_folded, raw_cols = m.group(1), m.group(2)
    # [1.0.0.52] claude's P3 on 51 — THE SORT ORDER SURVIVES: the 51
    # rewrite stripped a trailing ASC/DESC from every column piece and
    # re-emitted the identifier bare, so an indexed
    # ``ON t (c DESC)`` landed as the default ASC (no catalog rides
    # one today — the latent class the review named). The tail is
    # captured per piece and re-emitted after the server's own
    # quoted spelling now.
    pieces: list[tuple[str, str]] = []
    for piece in raw_cols.split(","):
        p = piece.strip()
        _om = _re.search(r"(?is)\s+(ASC|DESC)\s*$", p)
        _order = (_om.group(1) or "").upper() if _om else ""
        if _om:
            p = p[:_om.start()].strip()
        if not _re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p):
            return translated, None     # expression — not ours
        pieces.append((p, _order))
    if not pieces:
        return translated, None
    key = (schema, tbl_folded)
    if key not in cols_cache:
        try:
            with pg.cursor() as cc:
                cc.execute(
                    "SELECT table_name FROM information_schema.tables"
                    " WHERE table_schema = %s AND lower(table_name)"
                    " = %s", (schema, tbl_folded.lower()))
                row = cc.fetchone()
                if row is None:
                    cols_cache[key] = (None, {})
                    return translated, None    # table absent — old path
                actual_tbl = str(row[0])
                cc.execute(
                    "SELECT column_name FROM "
                    "information_schema.columns WHERE table_schema"
                    " = %s AND table_name = %s", (schema, actual_tbl))
                cols_cache[key] = (
                    actual_tbl,
                    {str(r[0]).lower(): str(r[0]) for r in
                     cc.fetchall()})
        except Exception:
            cols_cache[key] = (None, {})
            return translated, None
    actual_tbl, colmap = cols_cache[key]
    if actual_tbl is None:
        return translated, None
    resolved: list[str] = []
    for p, _order in pieces:
        act = colmap.get(p.lower())
        if act is None:
            return translated, f"inapplicable: {p}"
        resolved.append(f'"{act}"' + (f" {_order}" if _order else ""))
    stmt = translated[:m.start()] + (
        f'ON "{actual_tbl}" (' + ", ".join(resolved) + ")")
    return stmt, f'ON "{actual_tbl}" (' + ", ".join(resolved) + ")"


def ensure_server_indexes(url: str) -> str:
    """[1.0.0.44 → 1.0.0.45] THE ONE-TIME SERVER-SIDE INDEX BACKFILL —
    every server migrated by 42/43 carries the data with PRIMARY KEYs
    only (the carteira baselines' symbol-by-symbol cotahist reads
    answered 70s+ per card on 19.9M rows; the valuation pages'
    contas lookups were full scans). The pass walks EVERY BraFin
    schema's compat ``sqlite_master`` (the index DDL the migration
    copied but never executed) and builds each index IF NOT EXISTS
    — plus the rowid-alias identity fix (a direct-write engine
    INSERT without the id would violate a plain bigint PK; the
    identity is added when the compat DDL declares a single-column
    INTEGER primary key and the column lacks one).

    [1.0.0.45] TWO HARDENINGS: (1) the stamp moved to
    ``indexes_v2`` — every server that already stamped v1 (including
    the ones whose walk ran under the push-only gate and never
    really walked) takes the new pass once; (2) a pass with
    FAILURES is NOT stamped (deepseek's P2-2: the old walk counted
    its swallowed errors as done and the failed indexes never
    retried) — the next boot re-walks, and every step is
    idempotent (the honest pg_indexes pre-read skips what exists).

    [1.0.0.50] THE FAILURES NAME THEMSELVES (the user's own boot
    line — "0 índice(s) + 0 identidade(s) criados; 2 falha(s) — o
    próximo boot repete o pass" — named NOTHING): every failed
    item rides stderr with its schema, its name and its error, and
    the returned note carries the first few — a permanent DDL
    refusal is diagnosable from the log alone.

    Returns the PT-BR note; never raises (a failed pass answers its
    own note and the next boot retries).
    """
    from data_sources._base.pg import (
        translate_create_index, _table_info_from_ddl,
    )
    _FAIL_DETAILS.clear()
    _SKIP_DETAILS.clear()
    try:
        pg = _open_pg(url)
    except Exception as e:
        return f"índices do servidor: conexão falhou ({e})"
    made_idx = made_ident = failed = unapplicable = 0
    try:
        with pg.cursor() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS public.brafin_maintenance "
                "(key text PRIMARY KEY, done_at timestamptz NOT NULL "
                "DEFAULT now(), note text)")
            c.execute("SELECT 1 FROM public.brafin_maintenance "
                      "WHERE key = 'indexes_v2'")
            if c.fetchone():
                return ""
        schemas = []
        with pg.cursor() as c:
            # [1.0.0.50] information_schema joins pg_catalog on the
            # exclusion list — the walk visits BraFin's own schemas
            # only (the user's server answered the pass over system
            # schemas too: harmless, but every boot paid their
            # sqlite_master misses)
            c.execute(
                "SELECT nspname FROM pg_namespace WHERE nspname NOT "
                "LIKE 'pg\\_%' AND nspname <> 'public' AND nspname "
                "<> 'information_schema' ORDER BY nspname")
            schemas = [str(r[0]) for r in c.fetchall()]
        for schema in schemas:
            # [1.0.0.53] z.ai's F-1 + openai's P2 on the 52 reviews,
            # PROBED on a real PG 17 (the two-role rig): to_regclass
            # on a schema the role cannot USE RAISES
            # InsufficientPrivilege — it does NOT answer NULL — and
            # the raise had NO per-schema catch, so ONE other
            # application's locked schema killed the walk MID-LOOP:
            # every schema sorted after it silently lost its index
            # maintenance (the healthy schema never walked, no stamp,
            # nothing named), and the 52 "named failure" branch below
            # was unreachable dead code besides (information_schema.
            # schemata HIDES a schema the role has no privilege on).
            # A schema that refuses the probe is its OWN named
            # failure now — the walk keeps walking the rest of the
            # server (the failing schema cannot be walked anyway:
            # its master is invisible to this role).
            try:
                with pg.cursor() as c:
                    c.execute(f'SET search_path TO "{schema}", public')
                    # [1.0.0.51] THE MASTER'S EXISTENCE owns the skip
                    # verdict now (openai's diagnostic blind spot on
                    # the 50 reviews: a schema whose master exists but
                    # REFUSES its read answered the same quiet "no
                    # master" skip — nothing counted, nothing named).
                    c.execute(
                        "SELECT to_regclass(%s) IS NOT NULL",
                        (f'"{schema}".sqlite_master',))
                    has_master = bool(c.fetchone()[0])
            except Exception as _probe_err:
                failed += 1
                _fail_note(schema, "pass índices", _probe_err)
                continue
            if not has_master:
                # [1.0.0.52 → 1.0.0.53] the privilege-invisible
                # schema's own belt: on a server where to_regclass
                # answers NULL instead of raising (the 52 premise,
                # kept as defense — the raise is what real PG 17
                # does), this branch still separates "exists but no
                # USAGE" from "not a BraFin schema" — through
                # pg_catalog.pg_namespace, the catalog that ALWAYS
                # lists the schema (the 52 probe read
                # information_schema.schemata, which HIDES a schema
                # the role has no privilege on — dead code, per
                # z.ai's real-server probe).
                with pg.cursor() as c:
                    c.execute(
                        "SELECT 1 FROM pg_catalog.pg_namespace "
                        "WHERE nspname = %s", (schema,))
                    if c.fetchone() is not None:
                        c.execute(
                            "SELECT has_schema_privilege("
                            "current_user, %s, 'USAGE')", (schema,))
                        if not bool(c.fetchone()[0]):
                            failed += 1
                            _fail_note(schema, "pass índices", RuntimeError(
                                "o schema existe mas o papel não tem "
                                "USAGE — o sqlite_master é invisível a "
                                "este papel"))
            with pg.cursor() as c:
                # [1.0.0.44] THE HONEST COUNT — ``IF NOT EXISTS`` makes
                # a re-run of an existing index a silent NO-OP that
                # still EXECUTES without error, so the walk reported
                # "N índices criados" over a server that already had
                # every one of them (the direct-write engines' own
                # ensure_schema writes them on every sync). The
                # existing names are known UP FRONT; only a genuinely
                # missing index is built — and counted.
                have: set[str] = set()
                if has_master:
                    c.execute(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = %s", (schema,))
                    have = {str(r[0]).lower() for r in c.fetchall()}
                # 1 · the indexes (the compat master's own DDL)
                if has_master:
                    try:
                        c.execute(
                            "SELECT name, sql FROM sqlite_master WHERE "
                            "type = 'index' AND sql IS NOT NULL")
                        idx_rows = c.fetchall()
                    except Exception as _e:
                        failed += 1   # a real refusal — named now
                        _fail_note(schema, "leitura sqlite_master "
                                   "(índices)", _e)
                        idx_rows = []
                    # [1.0.0.51] the resolver's per-walk cache — one
                    # information_schema round trip per (schema, table)
                    _cols_cache: dict = {}
                    for name, sql in idx_rows:
                        if str(name).lower() in have:
                            continue    # already built — never counted
                        # [1.0.0.51] THE SERVER-SPELLING REWRITE — the
                        # 41-era quoted-CamelCase tables (the user's
                        # own after_hours line, reproduced) make the
                        # folded reference an UndefinedColumn FOREVER;
                        # the ON clause rides the server's own spelling
                        # now, and a column the table genuinely lacks
                        # is a NAMED skip, not a forever-failure.
                        stmt, _tail = _resolve_index_refs(
                            pg, schema, translate_create_index(
                                str(sql)), _cols_cache)
                        if _tail and _tail.startswith("inapplicable:"):
                            unapplicable += 1
                            _skip_note(schema, f"índice {name} — coluna "
                                       f"{_tail.split(': ', 1)[1]} "
                                       "inexiste na tabela do servidor")
                            continue
                        try:
                            c.execute(stmt)
                            made_idx += 1
                        except Exception as _e:
                            failed += 1   # NOT stamped — retried next boot
                            _fail_note(schema, f"índice {name}", _e)
                # 2 · the rowid-alias identity fix ([1.0.0.45] ANY
                #    single-column INTEGER primary key — the 44 walk
                #    matched the AUTOINCREMENT marker only and missed
                #    the bare ``id INTEGER PRIMARY KEY`` shape)
                #    [1.0.0.46] THE ONE PREDICATE (exact INTEGER —
                #    openai's P2) + THE SAVEPOINT BELT (a refused ALTER
                #    clears only itself) + THE SEQUENCE REPAIR (all
                #    three 45 reviews' P1: a healed identity over rows
                #    the migration imported by hand is a duplicate-key
                #    waiting for the first id-less INSERT — setval
                #    rides BOTH the fresh heal and the identity that
                #    was already there, because the 42/43 imports wrote
                #    explicit ids both ways)
                from data_sources._base.pg import (
                    _rowid_alias_type, _sync_identity_sequence,
                )
                if has_master:
                    try:
                        c.execute(
                            "SELECT name, sql FROM sqlite_master WHERE "
                            "type = 'table'")
                        tbl_rows = c.fetchall()
                    except Exception as _e:
                        failed += 1   # a real refusal — named now
                        _fail_note(schema, "leitura sqlite_master "
                                   "(tabelas)", _e)
                        tbl_rows = []
                    try:
                        for name, ddl in tbl_rows:
                            if not ddl:
                                continue
                            try:
                                info = _table_info_from_ddl(str(ddl))
                            except Exception:
                                continue
                            pk = [r for r in info if r[5]]
                            if len(pk) != 1:
                                continue
                            if not _rowid_alias_type(pk[0][2] or ""):
                                continue    # INT/BIGINT never alias
                            col = _clean_ident(pk[0][1])
                            _t = _clean_ident(name)
                            try:
                                with pg.cursor() as cc:
                                    cc.execute(
                                        "SELECT a.attidentity, t.typname "
                                        "FROM pg_attribute a JOIN pg_type t "
                                        "ON t.oid = a.atttypid WHERE "
                                        "a.attrelid = to_regclass(%s) AND "
                                        "a.attname = %s",
                                        (f'"{schema}".'
                                         f'"{_t}"', col))
                                    row = cc.fetchone()
                                    if row and not row[0] \
                                            and "int" in str(row[1]):
                                        _belt = _sp(cc, "brafin_walk")
                                        try:
                                            cc.execute(
                                                f'ALTER TABLE "{schema}".'
                                                f'"{_t}" ALTER '
                                                f'COLUMN "{col}" ADD '
                                                "GENERATED BY DEFAULT AS "
                                                "IDENTITY")
                                            _sync_identity_sequence(
                                                cc, schema, _t, col)
                                            _sp_end(cc, "brafin_walk")
                                            made_ident += 1
                                        except Exception as _e:
                                            _sp_end(cc, "brafin_walk",
                                                    rollback=True)
                                            failed += 1
                                            _fail_note(
                                                schema,
                                                f"identidade {_t}.{col}", _e)
                                    elif row and row[0]:
                                        # the identity was already healed —
                                        # the SEQUENCE may still sit at 1
                                        # under imported ids; idempotent,
                                        # one MAX over the PK index.
                                        # [1.0.0.47] z.ai's F8 — THE BELT:
                                        # a refused setval (a sequence
                                        # permission, a dead savepoint)
                                        # poisoned the walk's transaction
                                        # and every later table in that
                                        # boot failed with it; under its
                                        # own savepoint the pass heals
                                        # itself and the walk moves on.
                                        # [1.0.0.51] THE AUTOCOMMIT TRUTH
                                        # — the savepoint only opens on a
                                        # transaction-mode connection; on
                                        # the walk's own autocommit handle
                                        # the setval runs bare (a failure
                                        # undoes only itself), and the
                                        # failure NAMES itself either way
                                        # (openai's P1: never a silent
                                        # success over an unrepaired
                                        # sequence)
                                        _belt2 = _sp(cc, "walk_setval")
                                        try:
                                            _sync_identity_sequence(
                                                cc, schema, _t, col)
                                            _sp_end(cc, "walk_setval")
                                        except Exception as _e:
                                            _sp_end(cc, "walk_setval",
                                                    rollback=True)
                                            # [1.0.0.51] openai's P1 on
                                            # the 50 reviews — THE SILENT
                                            # SUCCESS: this swallow kept
                                            # failed == 0 and stamped
                                            # indexes_v2 over an
                                            # UNREPAIRED sequence (a
                                            # duplicate-key waiting for
                                            # the first id-less INSERT,
                                            # and the marker meant no
                                            # boot ever retried it). The
                                            # repair failure names
                                            # itself now and the pass
                                            # stays unstamped — the next
                                            # boot retries.
                                            failed += 1
                                            _fail_note(
                                                schema,
                                                f"sequência {_t}.{col}", _e)
                            except Exception as _e:
                                failed += 1   # retried next boot
                                _fail_note(schema,
                                           f"coluna {_t}.{col}", _e)
                    except Exception as _e:
                        # [1.0.0.51] the belt NAMES itself (the old
                        # ``except: pass`` died mid-loop with the
                        # not-yet-walked tables silently skipped)
                        failed += 1
                        _fail_note(schema, "varredura de identidades", _e)
        if failed:
            # NOT stamped — the next boot re-walks (every step above
            # is idempotent; the failures keep their own note)
            note = (f"{made_idx} índice(s) + {made_ident} identidade(s) "
                    f"criados; {failed} falha(s) — o próximo boot "
                    "repete o pass")
            if unapplicable:
                note += (f"; {unapplicable} índice(s) inaplicável(is) — "
                         "coluna inexistente na tabela do servidor")
            if _FAIL_DETAILS:
                note += " — " + " · ".join(_FAIL_DETAILS)
            return note
        # [1.0.0.54] z.ai's F-7 tail on the 53 reviews — A FAILED
        # STAMP WRITE NAMES ITSELF: the 53 shape let the INSERT fall
        # into the outer "ressalvas" catch, so the note never said the
        # WORK had landed and only the STAMP had missed (the next
        # boot re-walks idempotently, but the log must say why —
        # "nada a fazer" the next boot would be the lie). The stamp
        # write rides its own belt: named on stderr, the note carries
        # BOTH halves (what was created + what did not land).
        try:
            with pg.cursor() as c:
                c.execute(
                    "INSERT INTO public.brafin_maintenance (key, note) "
                    "VALUES ('indexes_v2', %s) ON CONFLICT (key) DO "
                    "UPDATE SET done_at = now(), note = EXCLUDED.note",
                    (f"{made_idx} índices · {made_ident} identidades"
                     + (f" · {unapplicable} inaplicável(is)"
                        if unapplicable else ""),
                     ))
        except Exception as _stamp_err:
            _stamp_line = (
                f"o pass criou {made_idx} índice(s) + {made_ident} "
                f"identidade(s), mas o STAMP não pôde ser gravado "
                f"({_stamp_err}) — o próximo boot repete o pass "
                "(idempotente)")
            print(f"[migrate-pg] AVISO: {_stamp_line}",
                  file=sys.stderr, flush=True)
            return f"índices do servidor: {_stamp_line}"
    except Exception as e:
        return (f"índices do servidor: passou com ressalvas ({e})")
    finally:
        try:
            pg.close()
        except Exception:
            pass
    if made_idx or made_ident or unapplicable:
        note = (f"{made_idx} índice(s) + {made_ident} identidade(s) "
                "criados no servidor")
        if unapplicable:
            note += (f"; {unapplicable} índice(s) inaplicável(is) — "
                     + (" · ".join(_SKIP_DETAILS)
                        if _SKIP_DETAILS else "coluna inexistente"))
        return note
    if unapplicable:
        return ""
    return ""


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")   # type: ignore[attr-defined]
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        prog="database.migrate_pg",
        description=("Importa os SQLite do data root para um servidor "
                     "PostgreSQL (DDL + cópia + verificação — nunca "
                     "automático). Veja docs/webui/POSTGRES.md."))
    parser.add_argument(
        "url", nargs="?", default="",
        help="postgresql://usuário:senha@host:porta/banco "
             "(padrão: WEBUI_DB_URL)")
    parser.add_argument("--dry-run", action="store_true",
                        help="só o DDL que rodaria, nada é gravado")
    parser.add_argument("--domain", default="",
                        help="importa só um domínio (ddm · b3 · cvm …)")
    parser.add_argument("--verify", action="store_true",
                        help="conta + confere cada tabela dos dois lados")
    parser.add_argument("--refresh", action="store_true",
                        help="trunca a cópia e reimporta (o re-sync "
                             "da cópia após os syncs moverem os arquivos)")
    parser.add_argument("--json-stores", action="store_true",
                        help="importa também webui_portfolio.json + "
                             "webui_settings.json como JSONB")
    parser.add_argument("--indexes", action="store_true",
                        help="[1.0.0.44] cria os índices que faltam no "
                             "servidor (o backfill de servidores "
                             "migrados pelo 42/43 — o boot externo "
                             "roda o mesmo pass em segundo plano)")
    args = parser.parse_args(argv)

    url = (args.url or os.environ.get("WEBUI_DB_URL") or "").strip()
    if not url:
        print("informe a URL: python -m database.migrate_pg "
              "postgresql://usuário:senha@host:porta/banco "
              "(veja docs/webui/POSTGRES.md)")
        return 2

    if args.indexes:
        note = ensure_server_indexes(url)
        saida = note or "nada a fazer (o pass já rodou neste servidor)"
        print(f"índices — {_mask(url)}: {saida}")
        return 0

    print(f"migração — {_mask(url)} · raiz lida: {_root()}")

    if args.verify:
        import psycopg
        # [1.0.0.42] autocommit: a missing table reports ITSELF and
        # the walk continues — the user's 41 run aborted the verify
        # transaction on the first miss and every line after read
        # "current transaction is aborted"
        pg = psycopg.connect(url, autocommit=True)
        problems: list[str] = []
        for f in _files(_root(), args.domain or None):
            print(f"  verificando {f.relative_to(_root())}…")
            problems += _verify_file(pg, f)
        if args.json_stores:
            problems += _verify_json_stores(pg, _root())
        pg.close()
        if problems:
            print(f"\n{len(problems)} divergência(s):")
            for p in problems:
                print(f"  ✗ {p}")
            return 1
        print("\ntudo confere — arquivo e servidor, tabela por tabela.")
        return 0

    if args.dry_run:
        for f in _files(_root(), args.domain or None):
            print(f"  {f.relative_to(_root())}:")
            _import_file(None, f, args.refresh, dry=True)
        if args.json_stores:
            for name in ("webui_portfolio.json", "webui_settings.json"):
                _import_json_store(None, _root(), name, dry=True)
        print("\ndry-run: nada gravado — rode sem --dry-run para "
              "importar.")
        return 0

    pg = _open_pg(url)
    total_tables = total_rows = 0
    failures: list[str] = []
    try:
        for f in _files(_root(), args.domain or None):
            rel = f.relative_to(_root())
            print(f"  importando {rel}…", flush=True)
            try:
                t, r = _import_file(pg, f, args.refresh, dry=False)
            except Exception as e:
                # the FILE is atomic: the transaction rolled the
                # whole schema import back; the walk CONTINUES (one
                # bad file no longer kills the migration the way it
                # killed the user's 41 run mid-b3)
                pg.rollback()
                failures.append(f"{rel}: {e}")
                print(f"    ✗ {e}")
                continue
            total_tables += t
            total_rows += r
            print(f"    ✓ {t} tabelas · {r:,} linhas")
        if args.json_stores:
            for name in ("webui_portfolio.json",
                         "webui_settings.json"):
                # [1.0.0.43] z.ai's P3: a corrupt store used to
                # traceback the whole walk with a raw JSONDecodeError
                # — the per-file report-and-continue contract the
                # walk promises now owns the JSON stores too
                try:
                    _import_json_store(pg, _root(), name, dry=False)
                except Exception as e:
                    pg.rollback()
                    failures.append(f"{name}: {e}")
                    print(f"    ✗ {name}: {e}")
                    continue
                print(f"    ✓ {name} → JSONB")
    finally:
        pg.close()
    if failures:
        print(f"\n{len(failures)} arquivo(s) falharam (importados "
              "com sucesso: os demais — cada arquivo é atômico):")
        for p in failures:
            print(f"  ✗ {p}")
        return 1
    print(f"\npronto: {total_tables} tabelas · {total_rows:,} linhas "
          "importadas.")
    print("verifique com: python -m database.migrate_pg <url> --verify")
    print("ligue a leitura externa no .env: WEBUI_DB_SOURCE=external — "
          "com ela LIGADA os syncs gravam DIRETO no servidor (a WebUI "
          "não usa mais os arquivos como intermediários; o boot roda o "
          "pass de índices uma vez — docs/webui/POSTGRES.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

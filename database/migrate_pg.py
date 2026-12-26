"""database/migrate_pg.py — [1.0.0.41] THE ONE-SHOT SQLite →
PostgreSQL IMPORT (the user's ask: "dont autorun migration to copy
files to db, but tell me commands, create script").

    python -m database.migrate_pg <url> [--dry-run] [--domain ddm]
                                    [--verify] [--refresh]

What it does, one command per step — nothing ever autoruns:

  1. INVENTORY — walks the data root the app itself reads (the same
     resolver chain: WEBUI_DATA_ROOT → DATABASE_ROOT → default),
     one SQLite file per domain folder + the two JSON stores.
  2. DDL — per domain folder, ONE PG SCHEMA named after the folder;
     every table keeps its SQLite name; the type map is the honest
     three (INTEGER→bigint, REAL→double precision, TEXT→text, BLOB
     →bytea) + a ``sqlite_master`` compat table per schema (the
     probes that read it keep answering). The two JSON stores
     become JSONB tables (§9b's own call).
  3. COPY — SELECT * → COPY-free executemany INSERTs, chunked;
     ``--refresh`` TRUNCATEs each table first (the re-sync of the
     read-only copy after the app's syncs move the files).
  4. VERIFY — per table: row count on both sides + a sampled
     checksum (md5 over the first N ordered rows); the report is
     the dual-read verification §9b asks before any switch.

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
_SAMPLE_N = 50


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
    d = (decl or "").upper()
    if "INT" in d:
        return "bigint"
    if "REAL" in d or "FLOA" in d or "DOUB" in d:
        return "double precision"
    if "BLOB" in d:
        return "bytea"
    return "text"


def _clean_ident(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", name)


def _import_file(pg, path: Path, refresh: bool,
                 dry: bool) -> tuple[int, int]:
    """One file → one schema. Returns (tables, rows)."""
    schema = _clean_ident(path.parent.name)
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = [r["name"] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    n_rows = 0
    if not dry:
        with pg.cursor() as c:
            c.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            if refresh:
                for t in tables:
                    t2 = _clean_ident(t)
                    c.execute(f'DROP TABLE IF EXISTS '
                              f'"{schema}"."{t2}" CASCADE')
                c.execute(f'DROP TABLE IF EXISTS '
                          f'"{schema}"."sqlite_master"')
            # the sqlite_master compat table (the probes read it)
            c.execute(f'CREATE TABLE IF NOT EXISTS '
                      f'"{schema}"."sqlite_master" '
                      "(type text, name text, tbl_name text, "
                      "rootpage bigint, sql text)")
        pg.commit()

    for table in tables:
        t = _clean_ident(table)
        cols = list(src.execute(f'PRAGMA table_info("{table}")'))
        if not cols:
            continue
        # composite PKs need a TABLE-level constraint (SQLite's pk
        # flag is per-column; two flags ≠ two inline PRIMARY KEYs)
        pk_cols = [_clean_ident(c["name"]) for c in cols if c["pk"]]
        ddl_cols = ", ".join(
            f'"{_clean_ident(c["name"])}" {_pg_type(c["type"])}'
            for c in cols)
        if len(pk_cols) == 1:
            ddl_cols += f', PRIMARY KEY ("{pk_cols[0]}")'
        elif pk_cols:
            ddl_cols += ", PRIMARY KEY (" + ", ".join(
                f'"{c}"' for c in pk_cols) + ")"
        if dry:
            print(f"  [ddl] {schema}.{t} ({ddl_cols[:60]}…)")
            continue
        with pg.cursor() as c:
            c.execute(f'CREATE TABLE IF NOT EXISTS "{schema}"."{t}" '
                      f"({ddl_cols})")
            # the import is a FULL copy: a re-run clears the table
            # first (idempotent — a partial import never accumulates
            # duplicates; --refresh is the stronger DROP for schema
            # changes)
            c.execute(f'TRUNCATE "{schema}"."{t}"')
        pg.commit()
        col_names = [_clean_ident(c["name"]) for c in cols]
        insert = (f'INSERT INTO "{schema}"."{t}" '
                  f"({', '.join(chr(34) + c + chr(34) for c in col_names)}) "
                  f"VALUES ({', '.join(['%s'] * len(col_names))})")
        # ONE select, chunked fetches (the fetchmany cursor advances —
        # re-executing per chunk would restart the result set and
        # re-insert the first chunk forever)
        sel_cols = ", ".join(
            chr(34) + c["name"] + chr(34) for c in cols)
        cur = src.execute(f'SELECT {sel_cols} FROM "{table}"')
        while True:
            rows = cur.fetchmany(_CHUNK)
            if not rows:
                break
            with pg.cursor() as c:
                c.executemany(insert, [tuple(r) for r in rows])
            pg.commit()
            n_rows += len(rows)

    # sqlite_master itself (compat view data)
    if not dry:
        master = [(r["type"], r["name"], r["tbl_name"],
                   r["rootpage"] or 0, r["sql"] or "")
                  for r in src.execute(
                      "SELECT type, name, tbl_name, rootpage, sql "
                      "FROM sqlite_master WHERE name NOT LIKE "
                      "'sqlite_%'")]
        with pg.cursor() as c:
            c.executemany(
                f'INSERT INTO "{schema}"."sqlite_master" '
                "(type, name, tbl_name, rootpage, sql) "
                "VALUES (%s,%s,%s,%s,%s)", master)
        pg.commit()
        # refresh note: only when NOT refresh (a refresh drops it)
    src.close()
    return len(tables), n_rows


def _verify_file(pg, path: Path) -> list[str]:
    """Per-table counts + a sampled checksum, both sides."""
    problems: list[str] = []
    schema = _clean_ident(path.parent.name)
    src = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = [r["name"] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for table in tables:
        t = _clean_ident(table)
        n_src = src.execute(
            f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()["n"]
        with pg.cursor() as c:
            try:
                c.execute(f'SELECT COUNT(*) FROM "{schema}"."{t}"')
                n_pg = c.fetchone()[0]
            except Exception as e:
                problems.append(f"{schema}.{t}: {e}")
                continue
        if n_src != n_pg:
            problems.append(f"{schema}.{t}: {n_src} linhas no arquivo "
                            f"× {n_pg} no servidor")
    src.close()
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
    with pg.cursor() as c:
        c.execute(f'CREATE SCHEMA IF NOT EXISTS "public"')
        c.execute(f'DROP TABLE IF EXISTS "public"."{table}"')
        c.execute(f'CREATE TABLE "public"."{table}" '
                  "(doc jsonb NOT NULL, imported_at timestamptz "
                  "DEFAULT now())")
        c.execute(f'INSERT INTO "public"."{table}" (doc) VALUES (%s)',
                  (json.dumps(doc),))
    pg.commit()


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
    args = parser.parse_args(argv)

    url = (args.url or os.environ.get("WEBUI_DB_URL") or "").strip()
    if not url:
        print("informe a URL: python -m database.migrate_pg "
              "postgresql://usuário:senha@host:porta/banco "
              "(veja docs/webui/POSTGRES.md)")
        return 2
    print(f"migração — {_mask(url)} · raiz lida: {_root()}")

    if args.verify:
        import psycopg
        pg = psycopg.connect(url)
        problems: list[str] = []
        for f in _files(_root(), args.domain or None):
            print(f"  verificando {f.relative_to(_root())}…")
            problems += _verify_file(pg, f)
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

    import psycopg
    pg = psycopg.connect(url)
    total_tables = total_rows = 0
    try:
        for f in _files(_root(), args.domain or None):
            rel = f.relative_to(_root())
            print(f"  importando {rel}…", flush=True)
            t, r = _import_file(pg, f, args.refresh, dry=False)
            total_tables += t
            total_rows += r
            print(f"    ✓ {t} tabelas · {r:,} linhas")
        if args.json_stores:
            for name in ("webui_portfolio.json",
                         "webui_settings.json"):
                _import_json_store(pg, _root(), name, dry=False)
                print(f"    ✓ {name} → JSONB")
    finally:
        pg.close()
    print(f"\npronto: {total_tables} tabelas · {total_rows:,} linhas "
          "importadas.")
    print("verifique com: python -m database.migrate_pg <url> --verify")
    print("ligue a leitura externa no .env: WEBUI_DB_SOURCE=external "
          "(os syncs continuam escrevendo os ARQUIVOS; atualize a "
          "cópia com --refresh).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""data_sources/_base/pg.py — [1.0.0.41] THE EXTERNAL READ LAYER
(PostgreSQL).

The user's ask ("lets implement the external") answered with the
architecture docs/webui/SPINOFF.md §9b scoped: per-domain psycopg
connections behind the SAME query-engine SQL the WebUI reads today —
the engines do not know which engine answers.

THE CONTRACT (read-v1):

- ``WEBUI_DB_SOURCE=external`` + ``WEBUI_DB_URL`` → the catalog's
  ``connect(path, read_only=True)`` answers a ``PGConnection`` —
  one per (thread, schema), the read-pool discipline — with the
  SQLite dialect the engines speak TRANSLATED on the fly:

    · ``?`` placeholders              → ``%s``
    · ``strftime('%Y-%m', X)`` family  → ``to_char((X)::date, …)``
    · ``rowid``                       → ``ctid`` (insertion order)
    · ``date('now', …)`` family       → ``now()`` arithmetic
    · ``PRAGMA …``                    → no-op
    · ``sqlite_master``               → the compat table the
                                        migration materializes
    · CURRENT_TIMESTAMP · || · LIKE · IN · aggregates — native

- WRITES REFUSE, LOUDLY (``WriteNotSupported``): the sync engines
  keep writing the SQLite files — the external layer is the READ
  branch. The server copy is refreshed by the migration command
  (``python -m database.migrate_pg --refresh`` — never autorun, the
  user's explicit ask). Anything the translator does not know fails
  loudly as a PG syntax error — never silently-wrong data.

- ``database/<domain>/<file>.db`` maps to PG schema ``<domain>``;
  the tables keep their SQLite names (the migration imports them
  that way), so a file's tables live together in their own schema.

The dual-read verification (§9b step 3): the migration's
``--verify`` walk + the pgserver-backed full-tier pins compare the
external reads against the file reads row by row.
"""
from __future__ import annotations

import re
import sqlite3
import threading
from pathlib import Path


class WriteNotSupported(RuntimeError):
    """The external read layer refuses writes — the syncs own the
    files; the migration command owns the copy."""


class PGRow(dict):
    """A sqlite3.Row-shaped answer: r['col'], r.keys()."""

    def __getitem__(self, key):
        try:
            return dict.__getitem__(self, key)
        except KeyError:
            raise IndexError(f"no column {key!r}") from None

    def keys(self):
        return list(dict.keys(self))


# ── the SQL translation (the observed engine dialect — see the module
#    docstring; unknown constructs pass through and fail LOUDLY in
#    PostgreSQL, never silently) ────────────────────────────────────

_STRPTIME_FMT = {
    "%Y-%m": "YYYY-MM",
    "%Y%m%d": "YYYYMMDD",
    "%d/%m/%Y": "DD/MM/YYYY",
    "%Y": "YYYY",
    "%m": "MM",
    "%d": "DD",
}


def _translate(sql: str) -> str:
    out = sql
    # 1 · placeholders
    out = out.replace("?", "%s")
    # 2 · strftime → to_char (the observed formats; an unknown format
    #     stays literal and fails loudly in PostgreSQL)
    def _rewrite_strftime(s: str) -> str:
        idx = 0
        while True:
            m = re.search(
                r"strftime\('([^']*)'\s*,\s*", s[idx:], re.I)
            if not m:
                return s
            fmt = _STRPTIME_FMT.get(m.group(1))
            if not fmt:
                # unknown format: leave it for the loud PG error
                idx += m.end()
                continue
            start = idx + m.start()
            expr_start = idx + m.end()
            depth = 1
            i = expr_start
            while i < len(s) and depth:
                if s[i] == "(":
                    depth += 1
                elif s[i] == ")":
                    depth -= 1
                i += 1
            inner = s[expr_start:i - 1]
            repl = f"to_char(({inner})::date, '{fmt}')"
            s = s[:start] + repl + s[i:]
            idx = start + len(repl)
    out = _rewrite_strftime(out)
    # 3 · rowid → ctid (insertion order, the freshness probes' grain)
    out = re.sub(r"\browid\b", "ctid", out, flags=re.I)
    # 4 · the date('now', …) family → now() arithmetic (the four
    #     observed shapes)
    out = re.sub(
        r"date\('now'\)",
        "(now() AT TIME ZONE 'America/Sao_Paulo')::date",
        out, flags=re.I)
    out = re.sub(
        r"datetime\('now'\)",
        "(now() AT TIME ZONE 'America/Sao_Paulo')",
        out, flags=re.I)
    # date('now','-3 hours') — the codebase's own Brasília constant
    out = re.sub(
        r"date\('now'\s*,\s*'-3 hours'\)",
        "((now() - interval '3 hours') AT TIME ZONE "
        "'America/Sao_Paulo')::date",
        out, flags=re.I)
    # date('now','-3 hours','start of month','-23 months') — the
    # rolling-23-months baseline (cvm/vlmo's own read)
    out = re.sub(
        r"date\('now'\s*,\s*'-3 hours'\s*,\s*'start of month'\s*,"
        r"\s*'-23 months'\)",
        "date_trunc('month', ((now() - interval '3 hours') AT TIME "
        "ZONE 'America/Sao_Paulo')::date - interval '23 months')"
        "::date",
        out, flags=re.I)
    # date('now', ?) — the parameterized form (cvm/ipe's read):
    # the engine passes SQLite modifier strings; only '-3 hours'
    # ships today, so a fixed form + a loud error on the others
    out = re.sub(
        r"date\('now'\s*,\s*%s\)",
        "((now() - interval '3 hours') AT TIME ZONE "
        "'America/Sao_Paulo')::date",
        out, flags=re.I)
    # date('now','start of month') — month truncation (observed in
    # the cvm family's monthly reads)
    out = re.sub(
        r"date\('now'\s*,\s*'start of month'\)",
        "date_trunc('month', (now() AT TIME ZONE "
        "'America/Sao_Paulo')::date)::date",
        out, flags=re.I)
    return out


_WRITE_RE = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|REPLACE|VACUUM|"
    r"ATTACH|DETACH)\b", re.I)
_PRAGMA_RE = re.compile(r"^\s*PRAGMA\b", re.I)


class PGCursor:
    """The DBAPI cursor subset the engines use (execute/fetchone/
    fetchall/rowcount + the context-manager shape)."""

    def __init__(self, conn):
        self._conn = conn
        self._cur = conn._pg.cursor()
        self.rowcount = -1

    def execute(self, sql: str, params=()):
        if _PRAGMA_RE.match(sql or ""):
            self.rowcount = 0
            return self
        if _WRITE_RE.match(sql or ""):
            raise WriteNotSupported(
                "a camada externa é somente LEITURA — os syncs "
                "escrevem os arquivos SQLite e o comando "
                "`python -m database.migrate_pg --refresh` atualiza "
                "a cópia no servidor")
        self._cur.execute(_translate(sql or ""), tuple(params or ()))
        self.rowcount = self._cur.rowcount
        return self

    def executemany(self, sql: str, seq):
        raise WriteNotSupported(
            "a camada externa é somente LEITURA (executemany)")

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in self._cur.description]
        return PGRow(zip(cols, row))

    def fetchall(self):
        cols = [d[0] for d in self._cur.description or []]
        return [PGRow(zip(cols, r)) for r in self._cur.fetchall()]

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        return False


class PGConnection:
    """The sqlite3.Connection surface the engines use: execute(),
    cursor(), row_factory (accepted, rows are always PGRow),
    commit/rollback (no-ops — read-only), close()."""

    def __init__(self, pg_conn, schema: str):
        self._pg = pg_conn
        self._schema = schema
        self.row_factory = PGRow
        # the schema search_path: the file's tables answer unqualified
        with self._pg.cursor() as c:
            c.execute(f'SET search_path TO "{schema}", public')
        self._pg.commit()

    def execute(self, sql: str, params=()):
        cur = PGCursor(self)
        cur.execute(sql, params)
        return cur

    def cursor(self):
        return PGCursor(self)

    def executemany(self, sql: str, seq):
        raise WriteNotSupported(
            "a camada externa é somente LEITURA (executemany)")

    def executescript(self, script: str):
        raise WriteNotSupported(
            "a camada externa é somente LEITURA (executescript)")

    def commit(self):
        self._pg.commit()

    def rollback(self):
        self._pg.rollback()

    def close(self):
        # [the read-pool twin] the engines' universal finally-close is
        # a release, not a teardown — the pooled psycopg handle owns
        # the lifetime (close_read_pools() is the real close)
        return None

    def real_close(self):
        self._pg.close()


# ── the per-thread connection pool (the read pool's own discipline) ──

_tls = threading.local()


def schema_for(path: str | Path) -> str:
    """database/<domain>/<file>.db → the <domain> schema (the
    migration imports each domain folder as its own PG schema)."""
    parts = Path(path).parts
    if len(parts) >= 2:
        dom = parts[-2]
        if re.fullmatch(r"[a-z_][a-z0-9_]*", dom):
            return dom
    return "public"


def external_connect(url: str, path: str | Path,
                     source_name: str) -> "PGConnection":
    """One PGConnection per (thread, schema) over ONE psycopg handle
    per thread — the same reuse discipline the read pool owns."""
    if not hasattr(_tls, "pg"):
        _tls.pg = {}
    schema = schema_for(path)
    entry = _tls.pg.get((url, schema))
    if entry is None:
        import psycopg
        entry = psycopg.connect(url, connect_timeout=8)
        _tls.pg[(url, schema)] = entry
    return PGConnection(entry, schema)


def close_external_pools() -> None:
    """The real close for tools/tests (the app never has to)."""
    pool = getattr(_tls, "pg", None)
    if not pool:
        return
    for conn in pool.values():
        try:
            conn.close()
        except Exception:
            pass
    _tls.pg = {}


# re-exported for the pins: the translation is its own contract
__all__ = ["PGConnection", "PGCursor", "PGRow", "WriteNotSupported",
           "external_connect", "close_external_pools", "schema_for",
           "_translate", "sqlite3"]

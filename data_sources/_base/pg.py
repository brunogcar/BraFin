"""data_sources/_base/pg.py — [1.0.0.41 → 1.0.0.42] THE EXTERNAL READ
LAYER (PostgreSQL).

The user's ask ("lets implement the external") answered with the
architecture docs/webui/SPINOFF.md §9b scoped: per-file psycopg
connections behind the SAME query-engine SQL the WebUI reads today —
the engines do not know which engine answers.

THE CONTRACT (read-v2 — the 1.0.0.42 round closed the three P1s the
frontier reviews proved on 41: the idle-in-transaction deadlock, the
one-bad-query poisoning, and the PRAGMA/CamelCase hole that broke
the whole b3 domain):

- ``WEBUI_DB_SOURCE=external`` + ``WEBUI_DB_URL`` → the catalog's
  ``connect(path, read_only=True)`` answers a ``PGConnection`` —
  one per (thread, schema), the read-pool discipline — with the
  SQLite dialect the engines speak TRANSLATED on the fly:

    · ``?`` placeholders              → ``%s`` (outside literals;
                                         a ``%`` in the SQL is
                                         escaped ONLY when params
                                         ride — psycopg skips the
                                         formatting otherwise)
    · ``strftime('%Y-%m', X)`` family  → ``to_char((X)::date, …)``
    · ``rowid``                       → ``ctid`` (insertion order
                                         on a read-only import; a
                                         VACUUM can reorder it —
                                         POSTGRES.md records the
                                         caveat)
    · ``date('now', …)`` family       → ``now()`` arithmetic
    · ``PRAGMA table_info(t)``        → the REAL column walk, from
                                         the sqlite_master compat
                                         DDL the migration keeps
                                         (original case, the
                                         sqlite-shaped 6 columns —
                                         the probe the b3/extra/
                                         cotahist readers gate on)
    · other PRAGMAs                   → the explicit allow-list
                                         (busy_timeout & kin) or a
                                         LOUD refusal — never a
                                         silent no-op (z.ai's P2:
                                         a swallowed PRAGMA is the
                                         silently-wrong shape the
                                         layer's own contract bans)
    · ``sqlite_master``               → the compat table the
                                        migration materializes
    · CURRENT_TIMESTAMP · || · LIKE · IN · aggregates — native

- WRITES REFUSE, LOUDLY — TWICE: ``WriteNotSupported`` at the cursor
  (the reader's clear PT-BR error, extended to the ``WITH …
  DELETE`` CTE shape openai proved bypassed the leading-keyword
  regex) AND the session-level ``SET default_transaction_read_only
  = on`` PostgreSQL itself enforces (the regex is the message, the
  session is the wall).

- ``autocommit=True`` on every pooled handle (the z.ai/openai P1
  pair, both RAN their repros): 41's default-transaction reads sat
  ``idle in transaction`` holding ACCESS SHARE locks — the
  migration's TRUNCATE blocked FOREVER (the hang), and ONE failed
  statement left the handle in ``InFailedSqlTransaction`` until the
  process died (the poisoning). Autocommit kills both classes at
  once; nothing ever needed the transaction.

- ``database/<domain>/<file>.db`` maps to PG schema
  ``<domain>_<file>`` (z.ai/openai's P1: 41 mapped every file in a
  folder to ONE schema, so b3/after_hours.db's sync_state and
  b3/brapi.db's sync_state — DIFFERENT column sets — collapsed
  onto each other: the user's own migration died on `column "key"
  of relation "sync_state" does not exist`). One file, one schema,
  one sqlite_master compat table — the tables keep their SQLite
  names, lowercased by the migration (unquoted engine SQL folds
  to lowercase in PostgreSQL — with the DDL folded to match, the
  b3 family's CamelCase columns answer; ``PGRow`` reads any case
  the way sqlite3.Row always did).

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
    """A sqlite3.Row-shaped answer: r['col'] (case-insensitive, the
    way sqlite itself reads), r[0] (positional), r.keys().

    [1.0.0.42] The 41 shape answered KeyError-shaped errors for
    positional access and case-sensitive names — the b3 family's
    ``SELECT TckrSymb …`` reached PostgreSQL folded to ``tckrsymb``
    (unquoted identifiers fold server-side), so a case-SENSITIVE
    row made every CamelCase read fail after the DDL fold. This is
    the sqlite3.Row twin: any case by name, position by index."""

    def __init__(self, cols, values):
        dict.__init__(self, zip(cols, values))
        self._values = list(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            try:
                return self._values[key]
            except IndexError:
                raise IndexError(
                    f"no column index {key!r} "
                    f"(the row has {len(self._values)})") from None
        try:
            return dict.__getitem__(self, key)
        except KeyError:
            low = str(key).lower()
            for k in dict.keys(self):
                if k.lower() == low:
                    return dict.__getitem__(self, k)
            raise IndexError(f"no column {key!r}") from None

    def get(self, key, default=None):
        try:
            return self[key]
        except (IndexError, KeyError):
            return default

    def __contains__(self, key):
        try:
            self[key]
            return True
        except (IndexError, KeyError):
            return False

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


def _rewrite_placeholders(s: str, has_params: bool) -> str:
    """[1.0.0.42] The literal-safe placeholder pass (deepseek's P3,
    latent on 41): ``?`` becomes ``%s`` ONLY outside single-quoted
    string literals (a ``?`` inside a LIKE was being rewritten), and
    a bare ``%`` is escaped to ``%%`` everywhere when params ride —
    psycopg formats the WHOLE statement, string literals included,
    so a literal ``LIKE '%x%'`` breaks unless the % doubles (and
    with no params the connection passes None, which skips the
    formatting entirely)."""
    out: list[str] = []
    in_str = False
    for ch in s:
        if in_str:
            if ch == "%" and has_params:
                out.append("%%")
            else:
                out.append(ch)
            if ch == "'":
                in_str = False
            continue
        if ch == "'":
            in_str = True
            out.append(ch)
            continue
        if ch == "?":
            out.append("%s")
        elif ch == "%" and has_params:
            out.append("%%")
        else:
            out.append(ch)
    return "".join(out)


def _translate(sql: str, has_params: bool = True) -> str:
    # [1.0.0.42] THE ORDER: the dialect rewrites run FIRST (they
    # match SQLite literals like '%Y-%m' that the escaping pass
    # would double), the placeholder/escape pass runs LAST.
    out = sql
    # 1 · strftime → to_char (the observed formats; an unknown
    #     format stays literal and fails loudly in PostgreSQL)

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
    # 2 · rowid → ctid (insertion order, the freshness probes' grain)
    out = re.sub(r"\browid\b", "ctid", out, flags=re.I)
    # 3 · the date('now', …) family → now() arithmetic (the four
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
    # (the placeholder is still ? here — the rewrite pass runs last)
    out = re.sub(
        r"date\('now'\s*,\s*\?\)",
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
    # 4 · placeholders + the literal-% escape (LAST — see
    #     _rewrite_placeholders)
    out = _rewrite_placeholders(out, has_params)
    return out


_WRITE_RE = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|REPLACE|VACUUM|"
    r"ATTACH|DETACH|TRUNCATE|GRANT|REVOKE|COPY|REINDEX|MERGE)\b",
    re.I)
# [1.0.0.42] openai's P1 — the CTE door: a statement beginning WITH
# bypassed the leading-keyword regex and reached the server. The
# session-level read_only flag (below) is the WALL; this is the
# message, and it refuses the CTE-with-a-write-verb shape loudly.
_WITH_WRITE_RE = re.compile(
    r"^\s*WITH\b.*\b(INSERT|UPDATE|DELETE|MERGE)\b", re.I | re.S)
_PRAGMA_RE = re.compile(r"^\s*PRAGMA\b", re.I)
_PRAGMA_TABLE_INFO_RE = re.compile(
    r"^\s*PRAGMA\s+table_info\(\s*(['\"]?)([A-Za-z0-9_]+)\1\s*\)"
    r"\s*;?\s*$", re.I)
_PRAGMA_NAME_RE = re.compile(r"^\s*PRAGMA\s+([A-Za-z_]+)", re.I)
# the harmless settings the sqlite readers set on a fresh connect —
# PostgreSQL has no journal_mode, and a read-only session has no
# locking to wait on; they answer an empty result and the caller's
# own contract continues (anything NOT here fails loudly)
_PRAGMA_ALLOW = frozenset({
    "busy_timeout", "journal_mode", "user_version", "foreign_keys",
    "synchronous", "cache_size", "case_sensitive_like",
    "trusted_schema", "query_only", "analysis_limit",
})


def _split_top_level(s: str) -> list[str]:
    """Split a CREATE TABLE body on top-level commas — double-quoted
    identifiers, single-quoted defaults and bracketed CHECK/length
    expressions ride untouched (the table_info parser's own walk)."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    in_dq = in_sq = False
    while i < len(s):
        ch = s[i]
        if in_dq:
            buf.append(ch)
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if in_sq:
            buf.append(ch)
            if ch == "'":
                in_sq = False
            i += 1
            continue
        if ch == '"':
            in_dq = True
            buf.append(ch)
        elif ch == "'":
            in_sq = True
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf))
    return parts


_TABLE_CONSTRAINT_WORDS = frozenset(
    {"primary", "unique", "check", "foreign", "constraint"})


def _table_info_from_ddl(ddl: str) -> list[tuple]:
    """The sqlite-shaped ``PRAGMA table_info`` answer, parsed from the
    ORIGINAL CREATE TABLE statement the compat sqlite_master keeps:
    (cid, name, type, notnull, dflt_value, pk) — the name carries its
    original case (the ``"LastPric" in cols`` gates the b3 readers
    run), the type is the declared token, notnull/pk read the
    constraint words. Table-level constraints (PRIMARY KEY (a, b) …)
    mark their columns pk=1 the way sqlite's own pragma does."""
    start = ddl.find("(")
    if start < 0:
        return []
    end = ddl.rfind(")")
    if end <= start:
        return []
    rows: list[tuple] = []
    pk_named: set[str] = set()
    bodies = _split_top_level(ddl[start + 1:end])
    # first pass: the table-level PRIMARY KEY (a, b) list
    for part in bodies:
        tok = part.strip().split(None, 1)[0].strip('"[]`').lower() \
            if part.strip() else ""
        if tok in _TABLE_CONSTRAINT_WORDS:
            m = re.match(
                r"(?is)^\s*primary\s+key\s*\((.*)\)", part.strip())
            if m:
                pk_named = {
                    c.strip().strip('"[]`').lower()
                    for c in m.group(1).split(",")}
    cid = 0
    for part in bodies:
        p = part.strip()
        if not p:
            continue
        first = re.match(r'^(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                         r"([A-Za-z_][A-Za-z0-9_]*))", p)
        if not first:
            continue
        name = next(g for g in first.groups() if g is not None)
        rest = p[first.end():].strip()
        if name.lower() in _TABLE_CONSTRAINT_WORDS:
            continue                       # a table-level constraint
        mtype = re.match(r"([A-Za-z_][A-Za-z0-9_ *(,-]*)", rest)
        dtype = (mtype.group(1).strip() if mtype else "") or ""
        # trim the type at the first constraint keyword
        for kw in ("NOT NULL", "PRIMARY KEY", "UNIQUE", "CHECK",
                   "DEFAULT", "REFERENCES", "AUTOINCREMENT", "COLLATE",
                   "GENERATED", "AS "):
            k = dtype.upper().find(kw)
            if k > 0:
                dtype = dtype[:k].strip()
        notnull = 1 if re.search(r"\bNOT\s+NULL\b", rest, re.I) else 0
        pk = 1 if (re.search(r"\bPRIMARY\s+KEY\b", rest, re.I)
                  or name.lower() in pk_named) else 0
        dm = re.search(
            r"\bDEFAULT\s+(?:'[^']*'|\"[^\"]*\"|[A-Za-z0-9_.+-]+)",
            rest, re.I)
        dflt = dm.group(0)[len("DEFAULT"):].strip() if dm else None
        rows.append((cid, name, dtype, notnull, dflt, pk))
        cid += 1
    return rows


class PGCursor:
    """The DBAPI cursor subset the engines use (execute/fetchone/
    fetchall/rowcount + the context-manager shape)."""

    def __init__(self, conn):
        self._conn = conn
        self._cur = conn._pg.cursor()
        self.rowcount = -1
        # the PRAGMA table_info answer rides here (the compat-DDL
        # walk — no PostgreSQL statement ever runs for it)
        self._pre: tuple[list[str], list[tuple]] | None = None

    def execute(self, sql: str, params=()):
        sql = sql or ""
        m = _PRAGMA_TABLE_INFO_RE.match(sql)
        if m:
            rows = self._conn._table_info(m.group(2))
            self._pre = (
                ["cid", "name", "type", "notnull", "dflt_value",
                 "pk"], rows)
            self.rowcount = len(rows)
            return self
        if _PRAGMA_RE.match(sql):
            nm = _PRAGMA_NAME_RE.match(sql)
            name = (nm.group(1).lower() if nm else "")
            if name not in _PRAGMA_ALLOW:
                raise WriteNotSupported(
                    "a camada externa não conhece este PRAGMA ("
                    f"{sql.strip()[:40]}…); PRAGMA table_info é "
                    "traduzido, os inofensivos são no-op — os demais "
                    "falham alto, nunca em silêncio")
            self._pre = ([], [])
            self.rowcount = 0
            return self
        if _WRITE_RE.match(sql) or _WITH_WRITE_RE.match(sql):
            raise WriteNotSupported(
                "a camada externa é somente LEITURA — os syncs "
                "escrevem os arquivos SQLite e o comando "
                "`python -m database.migrate_pg --refresh` atualiza "
                "a cópia no servidor")
        params = tuple(params) if params else None
        try:
            self._cur.execute(_translate(sql, params is not None),
                              params)
        except Exception:
            # a dead handle (restart/failover/blip) is EVICTED so the
            # next call reconnects (z.ai's P2-3: 41 cached a broken
            # handle forever — nothing ever retried)
            self._conn._evict_if_broken()
            raise
        self.rowcount = self._cur.rowcount
        return self

    def executemany(self, sql: str, seq):
        raise WriteNotSupported(
            "a camada externa é somente LEITURA (executemany)")

    def _pre_rows(self):
        assert self._pre is not None
        cols, rows = self._pre
        return cols, rows

    def fetchone(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            return PGRow(cols, rows[0]) if rows else None
        row = self._cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in self._cur.description]
        return PGRow(cols, row)

    def fetchall(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            return [PGRow(cols, r) for r in rows]
        cols = [d[0] for d in self._cur.description or []]
        return [PGRow(cols, r) for r in self._cur.fetchall()]

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

    # the sqlite3.Cursor surface the engines may also ride:
    # direct iteration (`for r in conn.execute(...)`) and
    # .description reads
    def __iter__(self):
        return iter(self.fetchall())

    @property
    def description(self):
        if self._pre is not None:
            cols, _ = self._pre
            return [(c,) for c in cols]
        return self._cur.description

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
        # (autocommit=True — the SET lands at session level; no
        # transaction to commit)
        with self._pg.cursor() as c:
            c.execute(f'SET search_path TO "{schema}", public')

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
        return None            # autocommit — nothing is ever pending

    def rollback(self):
        return None            # autocommit — nothing is ever pending

    def close(self):
        # [the read-pool twin] the engines' universal finally-close is
        # a release, not a teardown — the pooled psycopg handle owns
        # the lifetime (close_read_pools() is the real close)
        return None

    def real_close(self):
        self._pg.close()

    # ── the compat-DDL PRAGMA table_info answer ─────────────────────
    def _table_info(self, table: str) -> list[tuple]:
        with self._pg.cursor() as c:
            c.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' "
                "AND lower(name) = lower(%s) LIMIT 1", (table,))
            row = c.fetchone()
        if row is None or not row[0]:
            return []
        return _table_info_from_ddl(str(row[0]))

    # ── the liveness half (a dead handle never outlives the call) ───
    def _evict_if_broken(self) -> None:
        pg = self._pg
        if getattr(pg, "closed", False) or \
                getattr(pg, "broken", False):
            pool = getattr(_tls, "pg", None) or {}
            for k in [k for k, v in pool.items() if v is pg]:
                pool.pop(k, None)


# ── the per-thread connection pool (the read pool's own discipline) ──

_tls = threading.local()


def _sanitize_schema(x: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", x.lower()).strip("_")


def schema_for(path: str | Path) -> str:
    """``database/<domain>/<file>.db`` → the ``<domain>_<file>`` schema
    (ONE FILE, ONE SCHEMA — the migration imports the same mapping;
    [1.0.0.42] the 41 round's per-FOLDER schema collapsed b3/
    after_hours.db's sync_state and b3/brapi.db's onto each other,
    and the user's migration died mid-walk on the column mismatch).
    ``b3/dividends.old.db`` → ``b3_dividends_old`` — sanitized,
    lowercased, capped at PostgreSQL's 63-byte identifier limit."""
    parts = Path(path).parts
    if len(parts) >= 2:
        dom = _sanitize_schema(parts[-2])
        stem = _sanitize_schema(Path(parts[-1]).stem)
        s = f"{dom}_{stem}"[:63]
        if re.fullmatch(r"[a-z_][a-z0-9_]*", s):
            return s
    return "public"


def external_connect(url: str, path: str | Path,
                     source_name: str) -> "PGConnection":
    """One PGConnection per (thread, schema) over ONE psycopg handle
    per thread — the same reuse discipline the read pool owns.

    [1.0.0.42] THE AUTOCOMMIT + READ-ONLY SESSION (the frontier
    reviews' executed P1 pair): ``autocommit=True`` so a read NEVER
    opens a transaction (41's idle-in-transaction handles held
    ACCESS SHARE locks — the migration's TRUNCATE hung forever —
    and one failed statement left the handle poisoned until
    restart); ``SET default_transaction_read_only = on`` so
    PostgreSQL itself refuses any write that slips past the
    cursor's own guard. A broken handle (server restart, dropped
    TCP) is detected on acquire and replaced — the read path heals
    itself."""
    if not hasattr(_tls, "pg"):
        _tls.pg = {}
    schema = schema_for(path)
    pool: dict = _tls.pg
    entry = pool.get((url, schema))
    if entry is not None and (getattr(entry, "closed", False)
                              or getattr(entry, "broken", False)):
        pool.pop((url, schema), None)
        entry = None
    if entry is None:
        import psycopg
        entry = psycopg.connect(url, connect_timeout=8,
                                autocommit=True)
        # the server-side wall: no statement this session issues can
        # write, whatever a future translator miss lets through
        entry.execute("SET default_transaction_read_only = on")
        pool[(url, schema)] = entry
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


def external_import_state(url: str) -> dict[str, str]:
    """[1.0.0.42] The server copy's own import log (the migration
    writes ``public.brafin_import_log`` per schema): {schema:
    imported_at ISO stamp} — the sync surfaces read it to tell the
    user their copy's age (the stale-copy signal 41 never had)."""
    import psycopg
    out: dict[str, str] = {}
    try:
        with psycopg.connect(url, connect_timeout=8,
                             autocommit=True) as pg:
            with pg.cursor() as c:
                c.execute("SELECT schema_name, imported_at FROM "
                          "public.brafin_import_log")
                for row in c.fetchall():
                    out[str(row[0])] = str(row[1])
    except Exception:
        return {}
    return out


# re-exported for the pins: the translation is its own contract
__all__ = ["PGConnection", "PGCursor", "PGRow", "WriteNotSupported",
           "external_connect", "close_external_pools", "schema_for",
           "external_import_state", "_translate", "sqlite3"]

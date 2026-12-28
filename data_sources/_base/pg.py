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
import time
import weakref
from pathlib import Path


class WriteNotSupported(RuntimeError):
    """The external read layer refuses writes — the syncs own the
    files; the migration command owns the copy."""


class ExternalPoolExhausted(RuntimeError):
    """[1.0.0.43] THE BOUNDED POOL'S OWN HONEST ERROR — every read
    connection the app may hold is busy and the wait budget ran out
    (the user's own run: `FATAL: sorry, too many clients already` —
    42's per-(thread, schema) pool was UNBOUNDED: a FastAPI thread
    pool that rotates × a valuation page that opens one engine per
    metric × thirty-plus schemas answered HUNDREDS of live
    connections, and the server refused the page whole. The pool is
    process-wide, capped and shared now — this error is the loud
    ceiling, and ``WEBUI_DB_POOL_SIZE`` raises it)."""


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

    def __iter__(self):
        # [1.0.0.43] z.ai's P3: sqlite3.Row iterates VALUES — the
        # inherited dict iteration answered column NAMES, so
        # tuple(row)/list(row)/star-unpacking readers silently got
        # the wrong shape (latent: no shipped external-mode reader
        # unpacked — the sqlite twin contract stays the twin).
        return iter(self._values)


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


def _strip_comments(s: str) -> str:
    """[1.0.0.43] Drop ``--`` line comments OUTSIDE string literals
    (claude 1's P3 / claude 2's P1 row 4 — both RAN it): an apostrophe
    inside a comment (``-- the site's label``) left the placeholder
    walker inside a phantom literal, so every ``?`` after it survived
    untranslated (and a ``?`` INSIDE a comment translated). SQLite
    DDL lives with comments too — the parser shares this walk."""
    out: list[str] = []
    i, n = 0, len(s)
    in_str = False
    while i < n:
        ch = s[i]
        if in_str:
            out.append(ch)
            if ch == "'":
                in_str = False
            i += 1
            continue
        if ch == "'":
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "-" and i + 1 < n and s[i + 1] == "-":
            j = i
            while j < n and s[j] != "\n":
                j += 1
            out.append(" ")            # keep the token boundary
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_literals(s: str) -> str:
    """[1.0.0.43] Replace single-quoted literal CONTENTS with empty
    strings — the write-guard's own view (claude 2's P3: a CTE read
    quoting the string 'update' used to trip the WITH-write refusal;
    on the stripped view only real verbs match). The quotes stay so
    token boundaries survive."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "'":
            j = i + 1
            while j < n:
                if s[j] == "'":
                    if j + 1 < n and s[j + 1] == "'":   # escaped ''
                        j += 2
                        continue
                    break
                j += 1
            out.append("''")
            i = j + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _map_outside_literals(s: str, fn) -> str:
    """[1.0.0.43] Apply ``fn`` to the OUTSIDE-literal segments only —
    the keyword rewrites (LIKE · rowid · DESC) ride this walk (z.ai's
    P2-1, RAN on 42: ``WHERE kind = 'rowid'`` was rewritten to
    ``'ctid'`` INSIDE the literal and answered 0 rows over data that
    existed — the silent-wrong-answer class this module bans)."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "'":
            j = i + 1
            while j < n:
                if s[j] == "'":
                    if j + 1 < n and s[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(s[i:j + 1])
            i = j + 1
        else:
            j = i
            while j < n and s[j] != "'":
                j += 1
            out.append(fn(s[i:j]))
            i = j
    return "".join(out)


_UNACCENT_FROM = ("áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏ"
                 "ÓÒÔÕÖÚÙÛÜÇ")
_UNACCENT_TO = ("aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOO"
                "UUUUC")


def _rewrite_placeholders(s: str, has_params: bool,
                          named: bool = False) -> str:
    """[1.0.0.42] The literal-safe placeholder pass (deepseek's P3,
    latent on 41): ``?`` becomes ``%s`` ONLY outside single-quoted
    string literals (a ``?`` inside a LIKE was being rewritten), and
    a bare ``%`` is escaped to ``%%`` everywhere when params ride —
    psycopg formats the WHOLE statement, string literals included,
    so a literal ``LIKE '%x%'`` breaks unless the % doubles (and
    with no params the connection passes None, which skips the
    formatting entirely).

    [1.0.0.43] deepseek's P1 — THE NAMED DIALECT (the VLMO family
    speaks SQLite's ``:name`` placeholders end to end; 42's
    ``tuple(params)`` handed psycopg the KEYS and the ``:cnpj``
    tokens reached the server untranslated — the Insiders tab died
    with a syntax error the moment external mode served it). When
    the params are a mapping, ``:name`` becomes ``%(name)s`` outside
    literals — and the mapping itself rides untouched (never
    ``tuple()``-ed). ``::`` casts (PostgreSQL's own ``?::interval``
    shape, emitted by the date('now', ?) family below) never match
    — a colon followed by a colon is not a parameter."""
    out: list[str] = []
    in_str = False
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if in_str:
            if ch == "%" and has_params:
                out.append("%%")
            else:
                out.append(ch)
            if ch == "'":
                in_str = False
            i += 1
            continue
        if ch == "'":
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "?":
            out.append("%s")
            i += 1
            continue
        if ch == "%" and has_params:
            out.append("%%")
            i += 1
            continue
        if (named and ch == ":" and i + 1 < n
                and (s[i + 1].isalpha() or s[i + 1] == "_")
                and (i == 0 or s[i - 1] != ":")):
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            out.append("%(" + s[i + 1:j] + ")s")
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _translate(sql: str, has_params: bool = True,
               named: bool = False) -> str:
    # [1.0.0.42] THE ORDER: the dialect rewrites run FIRST (they
    # match SQLite literals like '%Y-%m' that the escaping pass
    # would double), the placeholder/escape pass runs LAST.
    # [1.0.0.43] THE COMMENT STRIP RUNS BEFORE EVERYTHING (claude 1's
    # P3 / claude 2's P1 row 4): an apostrophe inside a -- comment
    # poisoned the literal walker for the rest of the statement.
    out = _strip_comments(sql)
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
    # [1.0.0.43] THE KEYWORD PASSES ARE LITERAL-AWARE (z.ai's P2-1
    #     on 42, RAN: ``WHERE kind = 'rowid'`` became 'ctid' INSIDE
    #     the literal and answered 0 rows — the silent-wrong-answer
    #     class). Three rewrites, all outside literals:
    #     · rowid → ctid (insertion order — unchanged behavior,
    #       now blind-safe)
    #     · LIKE → ILIKE (claude 2's P1, RAN on 42: SQLite's LIKE is
    #       ASCII-case-insensitive, PostgreSQL's is case-SENSITIVE —
    #       a mixed-case probe answered 0 rows with no error)
    #     · DESC → DESC NULLS LAST (claude 2's P1: SQLite sorts NULLs
    #       smallest — DESC puts them last — while PostgreSQL's DESC
    #       answers the NULL row FIRST; ASC's PostgreSQL default
    #       already matches the "value rows first" grain every
    #       shipped reader wants, so ASC stays untouched)
    out = _map_outside_literals(
        out,
        lambda seg: re.sub(r"\browid\b", "ctid", seg, flags=re.I))
    out = _map_outside_literals(
        out,
        lambda seg: re.sub(r"\bLIKE\b", "ILIKE", seg, flags=re.I))
    out = _map_outside_literals(
        out,
        lambda seg: re.sub(
            r"\bDESC\b(?!\s+NULLS)", "DESC NULLS LAST", seg,
            flags=re.I))
    # 1b · unaccent(X) → translate(X, accents, plain) (the CAD
    #     engine's own custom function — registered as create_function
    #     on a real sqlite3 connection; the no-op registration on
    #     PGConnection + THIS rewrite keep the same query answering
    #     on the server copy, both sides of the comparison riding
    #     the same map so any residual accent stays CONSISTENT)
    def _rewrite_unaccent(s: str) -> str:
        idx = 0
        while True:
            m = re.search(r"unaccent\(\s*", s[idx:], re.I)
            if not m:
                return s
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
            repl = (f"translate({inner}, '{_UNACCENT_FROM}', "
                   f"'{_UNACCENT_TO}')")
            s = s[:start] + repl + s[i:]
            idx = start + len(repl)
    out = _rewrite_unaccent(out)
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
    # date('now', ?) — the parameterized form (deepseek's P2 on 42:
    # the rewrite consumed the ``?`` but the parameter still rode —
    # psycopg answered "the query has 0 placeholders but 1 parameters
    # were passed" for EVERY modifier). The replacement now KEEPS a
    # placeholder: the SQLite modifier string rides as the interval
    # (``'-3 hours'::interval`` — psycopg passes the string, the
    # cast is explicit), and the placeholder pass below rewrites it
    # to %s the way every engine-written ``?`` rides. Latent today
    # (the shipped readers bind the BRT day in Python) — pinned
    # anyway: the first engine to use the parameterized form must
    # ANSWER, not die.
    out = re.sub(
        r"date\('now'\s*,\s*\?\)",
        "((now() AT TIME ZONE 'America/Sao_Paulo')"
        " - ?::interval)::date",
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
    out = _rewrite_placeholders(out, has_params, named)
    return out


_WRITE_RE = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|REPLACE|VACUUM|"
    r"ATTACH|DETACH|TRUNCATE|GRANT|REVOKE|COPY|REINDEX|MERGE|SET|"
    r"RESET|DISCARD)\b",
    re.I)
# [1.0.0.42] openai's P1 — the CTE door: a statement beginning WITH
# bypassed the leading-keyword regex and reached the server. The
# session-level read_only flag (below) is the WALL; this is the
# message, and it refuses the CTE-with-a-write-verb shape loudly.
_WITH_WRITE_RE = re.compile(
    r"^\s*WITH\b.*\b(INSERT|UPDATE|DELETE|MERGE)\b", re.I | re.S)
# [1.0.0.43] openai's P1-3 tail (claude 2 ran the bypass): the
# session wall ``SET default_transaction_read_only = on`` is a
# SESSION setting — a statement that flips it off re-opens the
# write door until the next reset. Engine SQL never issues SET or
# RESET (SQLite speaks PRAGMA, and the PRAGMA allow-list answers
# those as no-ops), and ``SELECT set_config(...)`` is the one
# SELECT-shaped mutation — both are refused loudly now; the DURABLE
# boundary (a dedicated read-only ROLE for WEBUI_DB_URL — the
# migration's own URL keeps the write rights) is documented in
# docs/webui/POSTGRES.md.
_SET_CONFIG_RE = re.compile(r"\bset_config\s*\(", re.I)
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
    mark their columns pk=1 the way sqlite's own pragma does.

    [1.0.0.43] the 42 parser's three silent-wrong-answer holes, all
    closed (claude 1's P1 — 24 OF THE 71 SHIPPED TABLES disagreed
    with SQLite's own pragma, exactly the ones whose DDL carries
    ``--`` comments; openai's P2-3 — ``DECIMAL(10,2)`` truncated to
    ``DECIMAL(10,2`` because the type regex had no closing paren;
    z.ai's P3 — a quoted keyword-named column (``"check" TEXT``)
    was mistaken for a table constraint):
      · the DDL is COMMENT-STRIPPED first — a ``--`` comment ate the
        rest of its line including the next column's definition;
      · a QUOTED first token is always a column ("check", "primary",
        ``[unique]`` … — only the UNQUOTED keywords are constraints);
      · the declared type reads BALANCED PARENTHESES
        (``DECIMAL(10,2)`` · ``VARCHAR(255)`` — the comma inside the
        parens never split a column either — _split_top_level
        already owned that half);
      · a NAMED table constraint (``CONSTRAINT pk_x PRIMARY KEY
        (a, b)``) now arms its pk flags (z.ai's P3 — the 42 regex
        only matched a bare ``PRIMARY KEY (``).
    The parser is pinned against sqlite's own PRAGMA on every DDL
    shape the repo ships (tests/data_sources/test_pg_external.py's
    differential battery)."""
    ddl = _strip_comments(ddl)
    start = ddl.find("(")
    if start < 0:
        return []
    end = ddl.rfind(")")
    if end <= start:
        return []
    rows: list[tuple] = []
    pk_pos: dict[str, int] = {}
    bodies = _split_top_level(ddl[start + 1:end])
    # first pass: the table-level PRIMARY KEY (a, b) list — bare or
    # behind a CONSTRAINT <name> (z.ai's P3 on 42); the value is the
    # 1-based POSITION sqlite's own pragma answers in the pk column
    for part in bodies:
        tok = part.strip().split(None, 1)[0].strip('"[]`').lower() \
            if part.strip() else ""
        if tok in _TABLE_CONSTRAINT_WORDS:
            m = re.match(
                r"(?is)^\s*(?:CONSTRAINT\s+\"?\w+\"?\s+)?"
                r"PRIMARY\s+KEY\s*\((.*)\)", part.strip())
            if m:
                for i, c in enumerate(m.group(1).split(","), start=1):
                    pk_pos[c.strip().strip('"[]`').lower()] = i
    cid = 0
    for part in bodies:
        p = part.strip()
        if not p:
            continue
        first = re.match(r'^(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                         r"([A-Za-z_][A-Za-z0-9_]*))", p)
        if not first:
            continue
        quoted = first.group(4) is None
        name = next(g for g in first.groups() if g is not None)
        rest = p[first.end():].strip()
        # [1.0.0.43] a quoted identifier is ALWAYS a column — the
        # keyword test only disqualifies the UNQUOTED form
        if (not quoted
                and name.lower() in _TABLE_CONSTRAINT_WORDS):
            continue                       # a table-level constraint
        # [1.0.0.43] the BALANCED-PAREN type read (openai's P2-3:
        # ``DECIMAL(10,2)`` used to lose its closing paren)
        mtype = re.match(
            r"[A-Za-z_][A-Za-z0-9_]*(?:\s+[A-Za-z_][A-Za-z0-9_]*)*",
            rest)
        dtype = (mtype.group(0).strip() if mtype else "") or ""
        if mtype:
            j = mtype.end()
            if j < len(rest) and rest[j] == "(":
                depth = 0
                k = j
                while k < len(rest):
                    if rest[k] == "(":
                        depth += 1
                    elif rest[k] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    k += 1
                if depth == 0:
                    dtype = (dtype + rest[j:k + 1]).strip()
        # trim the type at the first constraint keyword
        for kw in ("NOT NULL", "PRIMARY KEY", "UNIQUE", "CHECK",
                   "DEFAULT", "REFERENCES", "AUTOINCREMENT", "COLLATE",
                   "GENERATED", "AS "):
            k = dtype.upper().find(kw)
            if k > 0:
                dtype = dtype[:k].strip()
        notnull = 1 if re.search(r"\bNOT\s+NULL\b", rest, re.I) else 0
        # [1.0.0.43] pk answers sqlite's own shape: the 1-based
        # POSITION in the primary key (``PRIMARY KEY (a, b)`` → a=1,
        # b=2), 1 for an inline PRIMARY KEY, 0 otherwise
        pk = pk_pos.get(name.lower(), 0)
        if not pk and re.search(r"\bPRIMARY\s+KEY\b", rest, re.I):
            pk = 1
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
        # [1.0.0.43] openai's P2-2: a cursor is REUSABLE — the stale
        # PRAGMA answer (``self._pre``) survived into the NEXT
        # execute, so fetchone/fetchall kept answering the PRAGMA's
        # rows for a plain SELECT. It resets on EVERY execute now
        # (the PRAGMA branches below re-arm it).
        self._pre = None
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
        # [1.0.0.43] the write guards read the COMMENT- and
        # LITERAL-STRIPPED statement (claude 2's P3: a CTE read
        # quoting the string 'update' tripped the refusal; the
        # comment-stripped view is the guard's own semantics)
        check = _strip_literals(_strip_comments(sql))
        if (_WRITE_RE.match(check) or _WITH_WRITE_RE.match(check)
                or _SET_CONFIG_RE.search(check)):
            raise WriteNotSupported(
                "a camada externa é somente LEITURA — os syncs "
                "escrevem os arquivos SQLite e a própria WebUI "
                "atualiza a cópia no servidor "
                "(docs/webui/POSTGRES.md — o push automático)")
        # [1.0.0.43] deepseek's P1: a MAPPING rides untouched —
        # ``tuple(dict)`` hands psycopg the KEYS and destroys the
        # named-parameter contract (the VLMO family's Insiders
        # reads died on it); positional params keep the tuple shape
        if isinstance(params, dict):
            named = True
            args = params if params else None
        else:
            named = False
            args = tuple(params) if params else None
        try:
            self._cur.execute(
                _translate(sql, args is not None, named), args)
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
    commit/rollback (no-ops — read-only), close().

    [1.0.0.43] THE BORROW/RETURN TWIN: the 42 layer held one handle
    per (thread, schema) for the thread's life — close() was a
    no-op release because nothing could ever return it. The global
    bounded pool inverts the ownership: ``close()`` RETURNS the
    borrowed handle to the pool (the engines' universal
    ``finally: conn.close()`` becomes the return), a finalizer
    catches the one engine that forgets (the handle comes back when
    the connection AND its cursors are garbage — a cursor holds its
    connection, so the mid-iteration inline shape is safe), and a
    handle that broke mid-borrow is discarded on return, never
    pooled.

    ``create_function`` answers a no-op (the CAD engine registers
    its ``unaccent`` on every read connection — a real sqlite3
    connection takes it; the SQL itself is translated —
    ``unaccent(X)`` → ``translate(X, …)``)."""

    def __init__(self, pg_conn, schema: str):
        self._pg = pg_conn
        self._schema = schema
        self.row_factory = PGRow
        self._released = False
        # the pool generation this handle was borrowed under
        # (close_external_pools bumps it — a stale generation
        # discards on return instead of pooling)
        pg, gen = pg_conn, _POOL_GEN
        state = [False]                # released — shared by close + GC

        def _release():
            if state[0]:
                return
            state[0] = True
            _pool_release(pg, gen)

        self._release = _release
        # the GC backstop: an engine that forgets close() returns
        # its handle when the connection AND its cursors are
        # garbage (a cursor holds its connection — the mid-iteration
        # inline shape `for r in conn.execute(…)` never releases
        # under its reader). The closure captures NO reference to
        # self — self alone never blocks collection.
        self._finalizer = weakref.finalize(self, _release)

    def create_function(self, *args, **kwargs):
        """[1.0.0.43] The no-op twin (the CAD engine's unaccent
        registration): the translation owns the server-side answer —
        see _translate's unaccent pass."""
        return None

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
        # [1.0.0.43] THE RETURN: the engines' universal finally-close
        # hands the borrowed handle back to the global pool (the
        # 42 no-op release is gone — the pool owns the lifetime
        # now, and close_external_pools is the real close). The
        # finalizer call is idempotent — a double close never
        # double-returns.
        if self._finalizer.alive:
            self._finalizer()
        return None

    def real_close(self):
        # discard without pooling (the broken-handle path): detach the
        # finalizer (no GC double-return) and release with a stale
        # generation — the pool's own books stay balanced and the
        # dead handle never reaches the idle list
        self._finalizer.detach()
        _pool_release(self._pg, _POOL_GEN - 1)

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
            # the release path already discards broken handles; the
            # real close frees the server slot NOW instead of at the
            # engine's finally — a server restart mid-page must not
            # leak its slots until GC
            self.real_close()


# ── [1.0.0.43] THE GLOBAL BOUNDED POOL ─────────────────────────────
# THE USER'S OWN RUN (both sides of it): the 42 layer pooled per
# (thread, schema) — one psycopg handle per pair, kept for the
# thread's life, NEVER capped, NEVER evicted idle. The webui serves
# from a rotating thread pool (uvicorn/anyio's 40-token workers +
# the per-metric executor threads a valuation page spawns + the
# sector-medians background build), and a busy page touches one
# schema per engine — so the standing count grew threads × schemas
# and the server answered `FATAL: sorry, too many clients already`
# until every engine on the page failed. The user raised
# max_connections (headroom, not a fix); 43's new reads (the bridge
# legs, financials, backtest) rode the same broken pool and pushed
# it past the raised ceiling too.
#
# THE STRUCTURAL ANSWER (the gemini recommendation, executed): ONE
# process-wide pool, capped, shared by EVERY thread — a connection
# is BORROWED per engine read and RETURNED on the engine's own
# ``finally: conn.close()`` (the shape every engine already runs).
# The standing count is the in-flight reads, never the thread
# count; ``SET search_path`` rides the borrow (one round-trip,
# skipped when the handle already carries the schema); a wait
# budget turns a saturated pool into a LOUD queued error instead
# of a server-side FATAL; and a handle that dies mid-borrow is
# discarded on return, never pooled.
#
# The app's whole connection budget: WEBUI_DB_POOL_SIZE (default
# 10) read connections + 1 push connection while a push runs + the
# boot check's momentary one — docs/webui/POSTGRES.md owns the
# math.
_POOL_LOCK = threading.Lock()
_POOL_CV = threading.Condition(_POOL_LOCK)
_POOL_IDLE: list = []          # idle psycopg handles, ready to serve
_POOL_ACTIVE = 0               # borrowed right now (in-flight reads)
_POOL_GEN = 0                  # close_external_pools() bumps this


def _pool_cap() -> int:
    """WEBUI_DB_POOL_SIZE (default 10; read per call so the rig and
    the env can turn it per test)."""
    import os
    try:
        return max(1, int(os.environ.get("WEBUI_DB_POOL_SIZE", "10")))
    except (TypeError, ValueError):
        return 10


def _pool_wait_s() -> float:
    """WEBUI_DB_POOL_WAIT (seconds; default 15) — how long a reader
    waits for a busy pool before the loud ExternalPoolExhausted."""
    import os
    try:
        return max(0.0, float(os.environ.get("WEBUI_DB_POOL_WAIT",
                                             "15")))
    except (TypeError, ValueError):
        return 15.0


def _pool_acquire(url: str):
    """Borrow ONE psycopg handle from the process-wide pool (an
    idle one when it exists, a fresh one while under the cap, a
    LOUD wait when saturated). The caller owns the return
    (``_pool_release`` / the PGConnection's own close)."""
    global _POOL_ACTIVE
    deadline = time.monotonic() + _pool_wait_s()
    with _POOL_CV:
        while True:
            # 1 · reuse an idle, healthy handle
            while _POOL_IDLE:
                conn = _POOL_IDLE.pop()
                if (getattr(conn, "closed", False)
                        or getattr(conn, "broken", False)):
                    _try_close(conn)
                    continue
                _POOL_ACTIVE += 1
                return conn
            # 2 · room for a fresh one
            if _POOL_ACTIVE + len(_POOL_IDLE) < _pool_cap():
                _POOL_ACTIVE += 1       # the slot is ours — connect
                break                   # outside the lock
            # 3 · saturated — wait for a release (or the budget)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ExternalPoolExhausted(
                    "o pool de leitura externa está saturado "
                    f"({_pool_cap()} conexões em uso — a página está "
                    "mais concorrida que o servidor aceita); "
                    "aumente WEBUI_DB_POOL_SIZE no .env ou o "
                    "max_connections do servidor — "
                    "docs/webui/POSTGRES.md §o orçamento de "
                    "conexões")
            _POOL_CV.wait(remaining)
    # connect OUTSIDE the lock (a connect_timeout never serializes
    # the whole pool behind it)
    import psycopg
    try:
        conn = psycopg.connect(url, connect_timeout=8,
                               autocommit=True)
        # the server-side wall: no statement this session issues can
        # write, whatever a future translator miss lets through
        conn.execute("SET default_transaction_read_only = on")
        return conn
    except Exception:
        with _POOL_CV:
            _POOL_ACTIVE -= 1
            _POOL_CV.notify()
        raise


def _try_close(conn) -> None:
    try:
        conn.close()
    except Exception:
        pass


def _pool_release(conn, gen: int) -> None:
    """Return a borrowed handle: back to the idle list when it is
    healthy and the pool generation still matches, discarded when
    it broke mid-borrow or the pool was reset underneath it (the
    close_external_pools discipline — a test's teardown must never
    hand the next test a dead handle)."""
    global _POOL_ACTIVE
    with _POOL_CV:
        _POOL_ACTIVE -= 1
        healthy = (gen == _POOL_GEN
                   and not getattr(conn, "closed", False)
                   and not getattr(conn, "broken", False))
        if healthy:
            _POOL_IDLE.append(conn)
        _POOL_CV.notify_all()
    if not healthy:
        _try_close(conn)


def _sanitize_schema(x: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", x.lower()).strip("_")


def schema_for(path: str | Path) -> str:
    """``database/<domain>/<file>.db`` → the ``<domain>_<file>`` schema
    (ONE FILE, ONE SCHEMA — the migration imports the same mapping;
    [1.0.0.42] the 41 round's per-FOLDER schema collapsed b3/
    after_hours.db's sync_state and b3/brapi.db's onto each other,
    and the user's migration died mid-walk on the column mismatch).
    ``b3/dividends.old.db`` → ``b3_dividends_old`` — sanitized,
    lowercased, capped at PostgreSQL's 63-byte identifier limit.
    [1.0.0.43] z.ai's P3: the 42 cap TRUNCATED at 63 bytes — two
    long names differing only past byte 63 folded onto ONE schema
    and a --refresh of one dropped the other's data. The over-cap
    tail now hashes (head[:47] + '_' + sha1[:15]): deterministic,
    collision-free, and every shipped name (short) is byte-for-byte
    the same answer 42 gave."""
    parts = Path(path).parts
    if len(parts) >= 2:
        dom = _sanitize_schema(parts[-2])
        stem = _sanitize_schema(Path(parts[-1]).stem)
        s = f"{dom}_{stem}"
        if len(s) > 63:
            import hashlib
            h = hashlib.sha1(s.encode("utf-8")).hexdigest()[:15]
            s = f"{s[:47]}_{h}"
        if re.fullmatch(r"[a-z_][a-z0-9_]*", s):
            return s
    return "public"


def external_connect(url: str, path: str | Path,
                     source_name: str) -> "PGConnection":
    """A PGConnection over ONE borrowed handle from the global
    bounded pool — every engine's ``finally: conn.close()`` returns
    it (the read-reuse discipline the 41 file pool owns, now with a
    CEILING: the 42 per-(thread, schema) pool grew threads × schemas
    and the user's own server answered `FATAL: sorry, too many
    clients already` — see the pool block above).

    [1.0.0.42] THE AUTOCOMMIT + READ-ONLY SESSION (the frontier
    reviews' executed P1 pair, unchanged): ``autocommit=True`` so a
    read NEVER opens a transaction (41's idle-in-transaction handles
    held ACCESS SHARE locks — the migration's TRUNCATE hung forever
    — and one failed statement left the handle poisoned until
    restart); ``SET default_transaction_read_only = on`` so
    PostgreSQL itself refuses any write that slips past the
    cursor's own guard. A broken handle (server restart, dropped
    TCP) is discarded on return — the read path heals itself."""
    schema = schema_for(path)
    conn = _pool_acquire(url)
    try:
        # ONE SET per borrow — skipped when the idle handle already
        # carries this schema (the valuation page's parallel metric
        # engines borrow the same dfp/itr handles back to back)
        if getattr(conn, "_brafin_schema", None) != schema:
            conn.execute(f'SET search_path TO "{schema}", public')
            try:
                conn._brafin_schema = schema
            except Exception:
                pass          # attribute-hostile handle: always SET
    except Exception:
        # the handle died between the pool and the SET — discard it
        # and let the caller's own retry (the engine's next read)
        # borrow a fresh one
        _pool_release(conn, _POOL_GEN - 1)
        raise
    return PGConnection(conn, schema)


def close_external_pools() -> None:
    """The real close for tools/tests (the app never has to): every
    IDLE handle closes now, and every BORROWED handle sees the
    generation bump on its return — it discards instead of pooling
    (a test's teardown never hands the next test a dead handle)."""
    global _POOL_GEN
    with _POOL_CV:
        idle = list(_POOL_IDLE)
        _POOL_IDLE.clear()
        _POOL_GEN += 1
    for conn in idle:
        _try_close(conn)


def external_import_state(url: str) -> dict[str, str]:
    """[1.0.0.42] The server copy's own import log (the migration
    writes ``public.brafin_import_log`` per schema): {schema:
    imported_at ISO stamp} — the sync surfaces read it to tell the
    user their copy's age (the stale-copy signal 41 never had).

    [1.0.0.43] The read rides the BOUNDED POOL now (one borrowed
    handle, returned on close — the 42 shape opened its own
    connection on every call, one more leak lane on a busy page)."""
    out: dict[str, str] = {}
    try:
        conn = _pool_acquire(url)
        try:
            conn.execute('SET search_path TO "public"')
            try:
                conn._brafin_schema = "public"
            except Exception:
                pass
            with conn.cursor() as c:
                c.execute("SELECT schema_name, imported_at FROM "
                          "public.brafin_import_log")
                for row in c.fetchall():
                    out[str(row[0])] = str(row[1])
        finally:
            _pool_release(conn, _POOL_GEN)
    except Exception:
        return {}
    return out


# re-exported for the pins: the translation is its own contract
__all__ = ["PGConnection", "PGCursor", "PGRow", "WriteNotSupported",
           "ExternalPoolExhausted", "external_connect",
           "close_external_pools", "schema_for",
           "external_import_state", "_translate", "sqlite3"]

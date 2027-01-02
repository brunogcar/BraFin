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
from itertools import count as _it_count
from pathlib import Path
from typing import Any


class WriteNotSupported(sqlite3.OperationalError, RuntimeError):
    """The external read layer refuses writes — the syncs own the
    files; the migration command owns the copy.

    [1.0.0.46] deepseek's P3: it is a ``sqlite3.OperationalError`` now
    too (the ``ExternalPoolExhausted`` dual-base pattern) — a write
    attempt through a read handle used to escape every
    ``except sqlite3.Error`` handler the engines own and 500 the page
    with a raw RuntimeError; still a RuntimeError so every existing
    catch keeps working."""


class ExternalPoolExhausted(sqlite3.OperationalError, RuntimeError):
    """[1.0.0.43] THE BOUNDED POOL'S OWN HONEST ERROR — every read
    connection the app may hold is busy and the wait budget ran out
    (the user's own run: `FATAL: sorry, too many clients already` —
    42's per-(thread, schema) pool was UNBOUNDED: a FastAPI thread
    pool that rotates × a valuation page that opens one engine per
    metric × thirty-plus schemas answered HUNDREDS of live
    connections, and the server refused the page whole. The pool is
    process-wide, capped and shared now — this error is the loud
    ceiling, and ``WEBUI_DB_POOL_SIZE`` raises it).

    [1.0.0.45] it is a ``sqlite3.OperationalError`` now too: the
    engines' own ``except sqlite3.Error`` handlers (the cooldown
    ladder, the per-year PARTIAL verdicts) were written for the file
    mode — a raw RuntimeError escaped every one of them and 500'd
    the page (z.ai's P1: the Insiders tab during a saturated
    "Sincronizar tudo"). Still a RuntimeError, so every existing
    catch keeps working; now the sqlite-shaped catches own it
    too."""


# [1.0.0.70] THE MISSING-TABLE NEGATIVE CACHE (the user's shared-db
# report: a fresh external server whose b3-api source never synced
# answers every read ladder's `SELECT MAX(synced_at) FROM sync_state`
# with a server-side ERROR LOG LINE — once per query, per boot, while
# the readers already degrade to the honest "never synced" twin). The
# FIRST 42P01 per (schema, table) is the last server-side error the
# process pays: later statements naming the table raise the sqlite
# twin BEFORE the flight. The write layer's CREATE TABLE discards the
# pair — the first sync heals the door.
_MISSING_TABLES: set = set()
_MISSING_TABLE_LOCK = threading.Lock()
_UNDEFINED_TABLE_RE = re.compile(
    r'relation "([^"]+)" does not exist')


def _record_missing_table(schema: str, exc: BaseException) -> None:
    """A 42P01's own table joins the negative cache (schema-qualified
    by the connection's search_path — the queries name bare tables)."""
    try:
        from psycopg import errors as _pge
        if not isinstance(exc, _pge.UndefinedTable):
            return
        mm = _UNDEFINED_TABLE_RE.search(str(exc))
        if not mm:
            return
        table = mm.group(1)
        # a schema-qualified name keeps its own; a bare name rides the
        # connection's schema (the engines' queries are bare)
        if "." not in table:
            table = f"{schema}.{table}"
        with _MISSING_TABLE_LOCK:
            _MISSING_TABLES.add(table.lower())
    except Exception:
        pass


def _missing_table_short_circuit(schema: str, sql: str):
    """The table a cached-missing statement names, or None. The check
    is a word-boundary substring over the comment-stripped SQL — the
    cache only ever holds names the SERVER itself verified missing, so
    a false positive can only skip a query that would fail the same
    way."""
    if not _MISSING_TABLES or not sql:
        return None
    lowered = (sql or "").lower()
    for t in tuple(_MISSING_TABLES):
        bare = t.split(".", 1)[-1]
        if re.search(r"(?<![A-Za-z0-9_])" + re.escape(bare)
                     + r"(?![A-Za-z0-9_])", lowered):
            return bare
    return None


def _heal_missing_table(schema: str, table: str) -> None:
    """The write layer's own CREATE TABLE success — the first sync
    heals the door (the negative cache never outlives the table)."""
    with _MISSING_TABLE_LOCK:
        _MISSING_TABLES.discard(f"{schema}.{table}".lower())
        _MISSING_TABLES.discard((table or "").lower())


def _to_sqlite_error(exc: Exception, sql: str = "") -> Exception:
    """[1.0.0.45] psycopg's own error classes → the sqlite3 twins.

    The engines and the webui services were written against the
    file mode — their ``except sqlite3.Error`` handlers ARE the
    app's error UX (the vlmo index-ensure cooldown, the per-year
    PARTIAL verdicts, the "no data yet" reads). In external mode a
    raw psycopg class escaped every one of them and the page died
    a 500 (z.ai's P1: a read-only ROLE's ``permission denied`` at
    the writer's bootstrap killed the Insiders tab on EVERY read,
    with no cooldown armed). The twins answer sqlite's own message
    spelling wherever a string-matching handler reads it
    (``no such table: …``)."""
    try:
        from psycopg import errors as _pge
    except Exception:
        return sqlite3.OperationalError(str(exc))
    msg = str(exc).strip() or exc.__class__.__name__
    if isinstance(exc, _pge.UndefinedTable):
        mm = re.search(r'relation "([^"]+)" does not exist', msg)
        return sqlite3.OperationalError(
            "no such table: " + (mm.group(1) if mm else msg))
    if isinstance(exc, _pge.UndefinedColumn):
        mm = re.search(r'column "([^"]+)" does not exist', msg)
        return sqlite3.OperationalError(
            "no such column: " + (mm.group(1) if mm else msg))
    if isinstance(exc, _pge.UniqueViolation):
        mm = re.search(r'unique constraint "([^"]+)"', msg)
        return sqlite3.IntegrityError(
            "UNIQUE constraint failed: "
            + (mm.group(1) if mm else msg[:120]))
    if isinstance(exc, _pge.NotNullViolation):
        mm = re.search(
            r'null value in column "([^"]+)" of relation "([^"]+)"',
            msg)
        if mm:
            return sqlite3.IntegrityError(
                f"NOT NULL constraint failed: {mm.group(2)}."
                f"{mm.group(1)}")
        return sqlite3.IntegrityError(msg)
    if isinstance(exc, _pge.CheckViolation):
        mm = re.search(r'check constraint "([^"]+)"', msg)
        return sqlite3.IntegrityError(
            "CHECK constraint failed: "
            + (mm.group(1) if mm else msg[:120]))
    if isinstance(exc, _pge.ForeignKeyViolation):
        return sqlite3.IntegrityError("FOREIGN KEY constraint failed")
    if isinstance(exc, _pge.InsufficientPrivilege):
        # [1.0.0.46] deepseek's P2 — the READ side of the same class
        # answers the read-shaped spelling: a SELECT a read-only ROLE
        # cannot see was labeled "attempt to WRITE a readonly
        # database" and the cooldown's own story lied about the page
        # it armed for. The caller passes the statement's SQL head;
        # a read-shaped verb (or no statement context) keeps sqlite's
        # write-refusal spelling only where a write was attempted.
        # [1.0.0.47] deepseek's P3-2 — a statement that OPENS with a
        # comment (``-- ...\nSELECT``) read as a WRITE by this head
        # test; the head is the first keyword of the comment-stripped
        # statement now
        try:
            _stripped_head = (_strip_comments(sql or "")
                              or (sql or "")).lstrip()
        except Exception:
            _stripped_head = (sql or "").lstrip()
        head = _stripped_head[:24].upper()
        if head.startswith(("SELECT", "WITH", "PRAGMA", "EXPLAIN",
                             "SHOW", "TABLE")):
            return sqlite3.OperationalError(
                "permission denied reading: " + msg[:160])
        return sqlite3.OperationalError(
            "attempt to write a readonly database (" + msg[:160] + ")")
    if isinstance(exc, _pge.LockNotAvailable) or "lock_timeout" in msg:
        return sqlite3.OperationalError(
            "database is locked: " + msg[:160])
    if isinstance(exc, _pge.InterfaceError):
        return sqlite3.OperationalError(msg[:200])
    if isinstance(exc, _pge.IntegrityError):
        return sqlite3.IntegrityError(msg)
    if isinstance(exc, _pge.ProgrammingError):
        return sqlite3.OperationalError(msg)
    if isinstance(exc, _pge.DatabaseError):
        return sqlite3.DatabaseError(msg)
    return sqlite3.OperationalError(msg)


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
        # [1.0.0.63] the slice leg — sqlite3.Row answers r[2:] with a
        # TUPLE of the sliced values, and the .62 market reads speak
        # it (``_trades_latest`` zips ``r[2:]``); on a dict-keyed
        # PGRow the slice reached dict.__getitem__ and raised
        # ``TypeError: unhashable type: 'slice'`` — the user's own
        # shared-db log, the crash the .61 comma-CAST had masked.
        if isinstance(key, slice):
            return tuple(self._values[key])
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
    """[1.0.0.43 → 1.0.0.44] Drop ``--`` line comments AND ``/* … */``
    BLOCK comments OUTSIDE string literals (the user's own run caught
    the block half: the VLMO insider SQL carries a ``/* … the
    review's date-semantics residue … */`` comment — an apostrophe
    INSIDE a block comment flipped the placeholder walker into a
    phantom literal, and every ``:brt`` after it reached PostgreSQL
    untranslated: ``syntax error at or near ":"``). Both comment
    shapes collapse to one space so token boundaries survive; the
    ``--`` pass runs BEFORE the block pass so a ``--`` comment
    containing ``/*`` can't open a phantom block."""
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
        if ch == "/" and i + 1 < n and s[i + 1] == "*":
            j = i + 2
            while j + 1 < n and not (s[j] == "*" and s[j + 1] == "/"):
                j += 1
            end = (j + 2) if (j + 1 < n and s[j] == "*") else n
            # [1.0.0.46] deepseek's P3 — the OLD doc claimed a newline
            # inside the block kept its own boundary while the code
            # always collapsed the whole comment to ONE space; the doc
            # lied (nothing ever needed the newline: this walker runs
            # on single statements, never on scripts). The comment
            # collapses to a space — token boundaries survive, and the
            # doc now says what the code does.
            out.append(" ")
            i = end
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


def _rewrite_fn_calls(s: str, name: str, build):
    """[1.0.0.46] Rewrite every ``name(...)`` call whose FUNCTION NAME
    sits OUTSIDE a string literal — deepseek's P2 on 45: the
    total/julianday/group_concat/unaccent/strftime passes ran plain
    regex scans over the WHOLE statement, so a ``LIKE '%total(%'``
    (or a stored SQL text quoting ``julianday(``) had its LITERAL
    rewritten from inside itself — the silent-wrong-answer class this
    module's own contract bans. Only the keyword passes (rowid · LIKE
    · DESC) were literal-aware; the function-shaped ones join them
    now. The call's ARGUMENTS may legitimately carry literals
    (strftime's '%Y-%m', date's 'now') — the balanced-paren capture
    is literal-aware too, and the inner text hands to ``build`` for
    the pass-specific rewrite. ``build`` returns None to leave the
    call verbatim (unknown formats etc. — the loud PG error owns
    that tail, as ever)."""
    out: list[str] = []
    i, n = 0, len(s)
    low = name.lower()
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
            continue
        if ch.isalpha() or ch == "_":
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", s[i:])
            if m and m.group(0).lower() == low:
                k = s.find("(", i + m.end())
                gap = s[i + m.end():k]
                if k != -1 and gap.strip() == "":
                    # [1.0.0.47] deepseek's P3-1 — THE SQL-CONTEXT
                    # GUARD: a table/column named like a function
                    # (``INSERT INTO total(a)``, ``CREATE TABLE
                    # date(x)``, a ``t.total`` member) must never be
                    # rewritten to the translated call. A keyword
                    # (INTO/TABLE/EXISTS/VIEW/INDEX/REPLACE/COLUMN/BY)
                    # or a ``.`` right before the name means it is
                    # NOT a call — the identifier rides verbatim.
                    back = "".join(out)
                    m2 = re.search(
                        r"([A-Za-z_][A-Za-z0-9_]*|\.|\))\s*$", back)
                    prev = (m2.group(1) if m2 else "").lower()
                    if (prev in ("into", "table", "exists", "view",
                                 "index", "replace", "column")
                            or prev == "."):
                        out.append(s[i:i + (m.end() if m else 1)])
                        i += (m.end() if m else 1)
                        continue
                    # the balanced, literal-aware paren capture
                    depth = 0
                    j = k
                    in_str = False
                    while j < n:
                        c = s[j]
                        if in_str:
                            if c == "'":
                                if j + 1 < n and s[j + 1] == "'":
                                    j += 2
                                    continue
                                in_str = False
                            j += 1
                            continue
                        if c == "'":
                            in_str = True
                        elif c == "(":
                            depth += 1
                        elif c == ")":
                            depth -= 1
                            if depth == 0:
                                break
                        j += 1
                    if depth == 0:
                        inner = s[k + 1:j]
                        repl = build(inner)
                        out.append(repl if repl is not None
                                   else s[i:j + 1])
                        i = j + 1
                        continue
            out.append(s[i:i + (m.end() if m else 1)])
            i += (m.end() if m else 1)
            continue
        out.append(ch)
        i += 1
    return "".join(out)


_UNACCENT_FROM = ("áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏ"
                 "ÓÒÔÕÖÚÙÛÜÇ")
_UNACCENT_TO = ("aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOO"
                "UUUUC")

# [1.0.0.65] the busca FOLD's own translate sets — the UPPERCASE
# precomposed accents only (the rewrite wraps upper(…) first, so the
# lowercase leg never reaches the translate); every letter here has a
# canonical NFD decomposition (base + combining mark), matching the
# Python fold's own strip. Œ/Æ/Ø/ß and kin stay OUT — no canonical
# decomposition, both engines answer them verbatim, consistent. The
# TO set is DERIVED from the FROM set (NFD → strip the combining
# marks) — equal lengths by construction, the same vocabulary the
# Python fold owns.
_FOLD_FROM = ("ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝŸŠŽ"
              "ĀĂĄĆĈĊČĎĒĔĖĘĚĜĞĠĢĤĨĪĬĮİĴĶĹĻĽŃŅŇ"
              "ŌŎŐŔŖŘŜŞŠŤŨŪŬŮŰŴŶŹŻ")


def _fold_char(ch: str) -> str:
    import unicodedata
    nfd = unicodedata.normalize("NFD", ch)
    return "".join(c for c in nfd
                   if not unicodedata.combining(c)).upper()


_FOLD_TO = "".join(_fold_char(c) for c in _FOLD_FROM)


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

    def _rw_strftime(inner: str) -> str | None:
        # [1.0.0.46] the call walks OUTSIDE literals (deepseek's P2)
        # — the format literal is an ARGUMENT, so it rides the inner
        # text the balanced capture hands us
        parts = _split_top_level(inner)
        # [1.0.0.47] z.ai's F8 — A 3RD ARGUMENT IS NEVER SILENTLY
        # DROPPED: strftime('%Y-%m', col, 'start of month') used to
        # translate to the 2-arg to_char and the modifier vanished —
        # a silent wrong answer where 45 died loudly on syntax. No
        # shipped call site carries one; the exact-2 gate keeps it
        # that way (verbatim → PG's own loud error owns the tail).
        if len(parts) != 2:
            return None
        fm = re.match(r"^\s*'%([^']*)'\s*$", parts[0])
        if not fm:
            return None
        fmt = _STRPTIME_FMT.get("%" + fm.group(1))
        if not fmt:
            return None      # unknown format: loud PG error owns it
        return (f"to_char(({parts[1].strip()})::date, '{fmt}')")

    out = _rewrite_fn_calls(out, 'strftime', _rw_strftime)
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
    # 1c · [1.0.0.59] SQLite's NULL-SAFE ``IS ?`` → PostgreSQL's
    #     ``IS NOT DISTINCT FROM ?`` (the user's own shared-db log:
    #     "ERROR: syntax error at or near "$3" — DELETE FROM
    #     cash_dividends WHERE … approved_on IS $3 AND last_date_prior
    #     IS $4 AND label IS $5"). SQLite accepts ``col IS ?`` as a
    #     null-safe equality; PostgreSQL's ``IS`` only takes NULL.
    #     The dividends MERGE identity (cash · stock · subscriptions —
    #     three call sites) is the shipped speaker of the shape, and
    #     every future engine rides the same pass. The NOT-twin
    #     (``IS NOT ?`` → ``IS DISTINCT FROM ?``) joins for symmetry
    #     before the positive look (the sub-pattern would otherwise
    #     eat it). Runs BEFORE the placeholder pass (the ? rides
    #     through untouched for _rewrite_placeholders to number).
    #     [1.0.0.60] openai's P3 + z.ai's P3-1 — CASE-INSENSITIVE
    #     (flags=re.I, the sibling rowid/LIKE/DESC passes' own rule):
    #     SQL keywords are case-insensitive and a lowercase ``is ?``
    #     speaker would ride through untranslated and fail on
    #     PostgreSQL at runtime — the exact "every future engine
    #     rides the same pass" class the comment claims. (\s+
    #     already spans newlines between IS and ?.)
    out = _map_outside_literals(
        out,
        lambda seg: re.sub(r"\bIS\s+NOT\s+\?", "IS DISTINCT FROM ?",
                           seg, flags=re.I))
    out = _map_outside_literals(
        out,
        lambda seg: re.sub(r"\bIS\s+\?", "IS NOT DISTINCT FROM ?",
                          seg, flags=re.I))
    # 1b · unaccent(X) → translate(X, accents, plain) (the CAD
    #     engine's own custom function — registered as create_function
    #     on a real sqlite3 connection; the no-op registration on
    #     PGConnection + THIS rewrite keep the same query answering
    #     on the server copy, both sides of the comparison riding
    #     the same map so any residual accent stays CONSISTENT)
    def _rw_unaccent(inner: str) -> str:
        return (f"translate({inner}, '{_UNACCENT_FROM}', "
                f"'{_UNACCENT_TO}')")

    out = _rewrite_fn_calls(out, 'unaccent', _rw_unaccent)
    # 1c · FOLD(X) → translate(upper(X), accents, plain)
    #     ([1.0.0.65] the busca's own fold — the .64 reviews' openai
    #     P2-3/claude P2/z.ai F3: SQLite's UPPER only folds ASCII, so
    #     an accented query matched on one engine and missed on the
    #     other; the SQLite leg registers a Python FOLD (the same
    #     NFD/combining-strip/upper vocabulary), and THIS rewrite
    #     answers the same shape server-side: PostgreSQL's own
    #     Unicode upper folds case, and the translate chain maps the
    #     precomposed accents the Python NFD pass strips. The from/to
    #     sets cover the PRECOMPOSED letters NFD decomposes —
    #     [1.0.0.67] Ÿ JOINS them (z.ai's F5 + mistral's F-10: it
    #     decomposes (Y + U+0308) and the .65 simply forgot it, so
    #     q='ÿ' folded to 'Y' on SQLite and missed here). ß cannot
    #     ride a 1:1 translate (Python's upper EXPANDS it to 'SS',
    #     PostgreSQL's keeps it) — the Python fold uppers only when
    #     the upper does not expand, so ß rides VERBATIM on both
    #     engines (the one-vocabulary contract, honestly stated).
    #     Ligature kin (Œ, ﬁ) have no canonical decomposition and
    #     stay out of the set — a one-sided miss outside the
    #     Portuguese vocabulary, disclosed here rather than claimed
    #     consistent.
    def _rw_fold(inner: str) -> str:
        return (f"translate(upper({inner}), '{_FOLD_FROM}', "
                f"'{_FOLD_TO}')")

    out = _rewrite_fn_calls(out, 'fold', _rw_fold)
    # 3 · the date('now', …) family → now() arithmetic (the four
    #     observed shapes). [1.0.0.46] the WHOLE family rides the
    #     literal-aware call walker now — the 45 passes ran plain
    #     re.subs over the whole statement (deepseek's P2: a literal
    #     quoting ``date('now')`` rewrote itself), and a first 46
    #     attempt at wrapping those re.subs in _map_outside_literals
    #     broke the family itself: every pattern SPANS a literal (the
    #     'now' and the modifiers are quoted), so no single
    #     outside-literal segment ever contains one whole. The walker
    #     matches the NAME outside literals and hands the FULL inner
    #     text — quotes included — to the builder below.
    def _rw_date_now(inner: str) -> str | None:
        parts = _split_top_level(inner)
        p0 = parts[0].strip() if parts else ""
        if p0.lower() != "'now'":
            return None
        if len(parts) == 1:
            return "(now() AT TIME ZONE 'America/Sao_Paulo')::date"
        if len(parts) == 2:
            p1 = parts[1].strip()
            if p1.lower() == "'-3 hours'":
                return ("((now() - interval '3 hours') AT TIME ZONE "
                        "'America/Sao_Paulo')::date")
            # [1.0.0.47] z.ai's F8 — SQLite's local-today shape (the
            # same Brasília seam the whole family rides; latent — no
            # shipped call site, loud PG error before this round)
            if p1.lower() == "'localtime'":
                return ("(now() AT TIME ZONE "
                        "'America/Sao_Paulo')::date")
            if p1.lower() == "'start of month'":
                return ("date_trunc('month', (now() AT TIME ZONE "
                        "'America/Sao_Paulo')::date)::date")
            if p1 == "?":
                # the parameterized form (deepseek's P2 on 42): the
                # modifier string rides as the interval — the
                # placeholder pass below rewrites the ? itself
                return ("((now() AT TIME ZONE 'America/Sao_Paulo')"
                        " - ?::interval)::date")
            return None     # unknown 'now' modifier: loud PG error
        if (len(parts) == 4
                and parts[1].strip().lower() == "'-3 hours'"
                and parts[2].strip().lower() == "'start of month'"
                and parts[3].strip().lower() == "'-23 months'"):
            # the rolling-23-months baseline (cvm/vlmo's own read)
            return ("date_trunc('month', ((now() - interval '3 hours') "
                    "AT TIME ZONE 'America/Sao_Paulo')::date - interval "
                    "'23 months')::date")
        return None

    def _rw_datetime_now(inner: str) -> str | None:
        if _split_top_level(inner.strip())[0].strip().lower() == "'now'":
            return "(now() AT TIME ZONE 'America/Sao_Paulo')"
        return None

    out = _rewrite_fn_calls(out, 'datetime', _rw_datetime_now)
    out = _rewrite_fn_calls(out, 'date', _rw_date_now)

    # 3b · [1.0.0.44] THE AGGREGATE/ARITHMETIC TWINS — the user's
    #     own external run caught the read family one construct short:
    #     the CVM company-search aggregates (dfp/itr/ipe/fre speak the
    #     same shape) die on GROUP_CONCAT, and the dividends
    #     fingerprint (the proventos engine's own cache stamp) dies on
    #     julianday — SQLite functions PostgreSQL simply does not
    #     have. Three rewrites, all the balanced-paren walk the
    #     strftime/unaccent passes already own:
    #     · GROUP_CONCAT([DISTINCT] X[, sep]) →
    #         string_agg([DISTINCT] (X)::text, sep|',') — the ::text
    #         cast rides because the shipped call sites aggregate
    #         INTEGER year columns (string_agg is text-only in
    #         PostgreSQL; group_concat never cared)
    #     · julianday(X) → the regex-guarded 'J' Julian-day number —
    #         SQLite answers NULL for garbage text, and PostgreSQL's
    #         ::date cast RAISES instead; the guard keeps the
    #         fingerprint's -999 garbage sentinel reachable (a
    #         corrupted date must read as a big move, never as a
    #         crash). The numeric grain differs from SQLite's by the
    #         noon half-day (2461169 vs 2461168.5) — the stamp only
    #         ever compares with itself, so the twin is consistent.
    #     · date(<expr>, '±N unit') with a NON-'now' first argument →
    #         ((<expr>)::date ± N[unit]) — the portfolio calendar
    #         read (date((SELECT MAX(refdate) FROM cotahist),
    #         '-100 days')) is the shipped shape; the 'now' family
    #         above already rode its own passes
    def _rw_group_concat(inner: str) -> str | None:
        parts = _split_top_level(inner)
        distinct = ""
        first = parts[0].strip()
        dm = re.match(r"(?i)^DISTINCT\s+(.+)$", first)
        if dm:
            distinct = "DISTINCT "
            parts[0] = dm.group(1)
        sep = (parts[1].strip() if len(parts) > 1
               else "','")
        return (f"string_agg({distinct}({parts[0].strip()})"
                f"::text, {sep})")

    out = _rewrite_fn_calls(out, 'group_concat',
                             _rw_group_concat)

    def _rw_total(inner: str) -> str | None:
        # [1.0.0.46] TOTAL(DISTINCT x) — SQLite accepts the DISTINCT
        # grain (z.ai's P3: the emitted ``SUM((DISTINCT x)::double
        # precision)`` was invalid PG); the prefix parses the same way
        # _rw_group_concat's always has
        distinct = ""
        first = inner.strip()
        dm = re.match(r"(?i)^DISTINCT\s+(.+)$", first)
        if dm:
            distinct = "DISTINCT "
            first = dm.group(1)
        return ("COALESCE(SUM(" + distinct + "(" + first
                + ")::double precision), 0.0)")

    out = _rewrite_fn_calls(out, 'total', _rw_total)

    # [1.0.0.48] claude 2's P3 — IFNULL(a, b) → COALESCE(a, b): the
    # one-word map (PostgreSQL has no IFNULL; no shipped read path
    # needs it today, but the translation is free and the alternative
    # is a raw ``function ifnull does not exist`` on the first future
    # caller)
    out = _rewrite_fn_calls(out, 'ifnull', lambda inner: (
        "COALESCE(" + inner + ")"))

    def _rw_julianday(inner: str) -> str | None:
        # [1.0.0.45] z.ai's P3: the spaced "'now', 'localtime'"
        # tuple is a SHAPE now, not one spelled string
        if re.match(r"(?i)^'now'(?:\s*,\s*'localtime')?\s*$",
                    inner.strip()):
            # the bare-now twin (latent — no shipped call site):
            # SQLite's julianday('now') is UTC; the 'J' format is
            # the same Julian day number PostgreSQL counts
            return ("to_char((now() AT TIME ZONE "
                    "'America/Sao_Paulo')::date, 'J')::numeric")
        # [1.0.0.47] deepseek's P3-3 — A NUMERIC ARGUMENT IS A JULIAN
        # DAY NUMBER ALREADY (SQLite's own contract: julianday(2451545)
        # answers 2451545); the 46 range guard read it as text, never
        # matched, and answered NULL for every numeric call. A pure
        # number (or a numeric-looking bind) passes through as-is.
        _t = inner.strip()
        if re.match(r"^[0-9]+(\.[0-9]+)?$", _t):
            return "((" + _t + ")::numeric)"
        # [1.0.0.46] deepseek's P2 — ONE corrupt date row must answer
        # NULL FOR THAT ROW, never abort the whole statement: the 45
        # guard accepted Feb-30 (the ranges only) and the ::date cast
        # RAISED, so a single -999 sentinel killed the fingerprint for
        # every row (sqlite answers NULL and the aggregate moves on).
        # The month-length ladder (leap years included) joined the
        # guard; {x} is the expression read as text.
        x = "(" + _t + ")::text"
        return (
            "CASE WHEN " + x + " ~ '^[0-9]{4}-(0[1-9]|1[0-2])-"
            "(0[1-9]|[12][0-9]|3[01])'"
            " AND substr(" + x + ",9,2)::int <= CASE substr(" + x
            + ",6,2)::int WHEN 2 THEN (CASE WHEN (substr(" + x
            + ",1,4)::int%4=0 AND substr(" + x
            + ",1,4)::int%100<>0) OR substr(" + x
            + ",1,4)::int%400=0 THEN 29 ELSE 28 END)"
            " WHEN 4 THEN 30 WHEN 6 THEN 30 WHEN 9 THEN 30"
            " WHEN 11 THEN 30 ELSE 31 END"
            " THEN to_char((" + inner.strip() + ")::date, 'J')"
            "::numeric ELSE NULL END")

    out = _rewrite_fn_calls(out, 'julianday',
                             _rw_julianday)

    def _rw_date_expr(inner: str) -> str | None:
        # [1.0.0.46] the call walks OUTSIDE literals (deepseek's P2 —
        # a ``LIKE '%date(...)%'`` literal no longer rewrites itself);
        # the shapes keep their own passes: 1-part date(X) is PG's
        # native cast, the 'now' family already rode above
        parts = _split_top_level(inner)
        if len(parts) != 2:
            return None        # a plain date(X): PG's own cast
        arg = parts[0].strip()  # noqa: E501 — the shapes below read it
        if arg.lower() == "'now'":
            return None        # the 'now' family already rode above
        mod = re.match(
            r"^\s*'([+-]?\d+)\s+(days?|months?|years?|hours?)'"
            r"\s*$", parts[1], re.I)
        if not mod:
            return None        # unknown modifier: the loud PG error
        n = int(mod.group(1))
        sign = "+" if n >= 0 else "-"
        unit = mod.group(2).lower().rstrip("s")
        # SQLite's date() answers TEXT (ISO 'YYYY-MM-DD') — the
        # migrated columns are text, so the twin must land on the
        # SAME type or the WHERE refdate >= ... comparison dies on
        # PostgreSQL's text-vs-date operator refusal (to_char
        # round-trips the arithmetic back to ISO text)
        if unit == "day":
            return (f"to_char((({arg})::date {sign} {abs(n)}), "
                    f"'YYYY-MM-DD')")
        if unit == "hour":
            # [1.0.0.45] z.ai's P3: one paren too many — the
            # emitted to_char( never closed (a guaranteed PG
            # syntax error on the latent ±hours shape)
            return (f"to_char((({arg})::timestamp {sign} "
                    f"interval '{abs(n)} hours')::date, "
                    f"'YYYY-MM-DD')")
        return (f"to_char((({arg})::date {sign} "
                f"interval '{abs(n)} {unit}s'), "
                f"'YYYY-MM-DD')")

    out = _rewrite_fn_calls(out, 'date', _rw_date_expr)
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


def _top_level_as(item: str) -> int | None:
    """The index of a DEPTH-0 ``AS`` in one select-list item — the
    alias owner. ``CAST(x AS INTEGER)`` keeps its AS inside the
    parens (depth ≥ 1) and never matches; ``expr AS name`` does."""
    i, n = 0, len(item)
    depth = 0
    while i < n:
        ch = item[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and ch in "'\"":
            q = ch
            i += 1
            while i < n:
                if item[i] == q:
                    if q == "'" and i + 1 < n and item[i + 1] == "'":
                        i += 2
                        continue
                    break
                i += 1
        elif depth == 0 and (ch.isalpha() or ch == "_"):
            m = re.match(r"[A-Za-z_]+", item[i:])
            if m and m.group(0).upper() == "AS":
                return i
            i += max(len(m.group(0)) - 1, 0)
        i += 1
    return None


def _sqlite_col_names(sql: str) -> list[str] | None:
    """[1.0.0.44] The SELECT list's own SQLite spelling — the column
    NAMES sqlite3 would answer for this statement: the alias when one
    rides (``expr AS name``), the bare identifier last component
    (``m.Data_Movimentacao`` → ``Data_Movimentacao``), else the item's
    own text (sqlite's rule for unaliased expressions).

    THE dict(row) PARITY: PostgreSQL folds unquoted identifiers to
    lowercase, so the CamelCase reads (``SELECT m.Empresa …`` — the
    VLMO engine's own history query) answered ``data_movimentacao``
    through the description. PGRow's case-insensitive twin kept
    ``row["Data_Movimentacao"]`` answering, but every engine's own
    ``dict(row)`` pass (the row→dict rebuilds the services consume)
    built the PLAIN dict with the folded keys and the CamelCase
    lookups died — the insiders page's own movements list. The cursor
    answers sqlite's OWN names now; ``*``/``t.*`` expansions (and
    anything unparseable) keep PostgreSQL's description untouched
    (the read never gets WORSE, only equal)."""
    s = _strip_comments(sql).strip().rstrip(";").strip()
    if not s:
        return None
    # the first DEPTH-0 SELECT — a WITH header's CTE bodies sit inside
    # parens (depth ≥ 1); the outer SELECT is the one that names the
    # columns (a UNION names them by its first arm — the same first
    # depth-0 SELECT)
    depth = 0
    i = 0
    n = len(s)
    sel_start = None
    while i < n:
        ch = s[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and ch in "'\"":
            q = ch
            i += 1
            while i < n:
                if s[i] == q:
                    if q == "'" and i + 1 < n and s[i + 1] == "'":
                        i += 2
                        continue
                    break
                i += 1
        elif depth == 0 and (ch.isalpha() or ch == "_"):
            m = re.match(r"[A-Za-z_]+", s[i:])
            if m and m.group(0).upper() == "SELECT":
                sel_start = i
                break
            i += len(m.group(0)) - 1
        i += 1
    if sel_start is None:
        return None
    j = sel_start + 6
    m = re.match(r"\s*(DISTINCT|ALL)\s+", s[j:], re.I)
    if m:
        j += m.end()
    # the select body: to the first DEPTH-0 stop keyword (the FROM,
    # the UNION arms, the ORDER/GROUP/LIMIT clauses) — a no-FROM
    # select (``SELECT date('now')``) simply runs to the end
    depth = 0
    k = j
    while k < n:
        ch = s[k]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and ch in "'\"":
            q = ch
            k += 1
            while k < n:
                if s[k] == q:
                    if q == "'" and k + 1 < n and s[k + 1] == "'":
                        k += 2
                        continue
                    break
                k += 1
        elif depth == 0 and (ch.isalpha() or ch == "_"):
            m = re.match(r"[A-Za-z_]+", s[k:])
            if m and m.group(0).upper() in (
                    "FROM", "UNION", "INTERSECT", "EXCEPT",
                    "ORDER", "LIMIT"):
                break
            k += len(m.group(0)) - 1
        k += 1
    body = s[j:k].strip()
    if not body:
        return None
    names: list[str] = []
    for item in _split_top_level(body):
        item = item.strip()
        if not item or item == "*" or item.endswith(".*"):
            return None               # an expansion — PostgreSQL's
            # own description is the only honest answer
        as_at = _top_level_as(item)
        if as_at is not None:
            alias = item[as_at + 2:].strip()
            if alias[:1] in ('"', "`") and alias[-1:] == alias[:1]:
                alias = alias[1:-1]
            elif alias[:1] == "[" and alias[-1:] == "]":
                alias = alias[1:-1]
            names.append(alias)
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_]"
                   r"[A-Za-z0-9_]*$", item):
            names.append(item.split(".")[-1])
            continue
        names.append(item)
    return names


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
    fetchall/rowcount + the context-manager shape).

    [1.0.0.65] STREAMING — ``stream_execute`` (the .64 openai P2-1
    finding: ``__iter__`` answered ``iter(self.fetchall())``, so the
    date-batched options/lending walks materialized the WHOLE result
    set in the client — the .64 batched walk's memory bound was real
    only on SQLite). Two legs:

    · ``__iter__`` fetches in BATCHES (fetchmany) for every cursor —
      a plain client-side execute still transfers the result into
      libpq's own memory, but the Python heap never holds the whole
      list of PGRow wrappers at once;
    · ``stream_execute`` runs the read through a NAMED server-side
      cursor (DECLARE … WITH HOLD — safe under the layer's
      autocommit discipline), so the server streams FETCH pages and
      the CLIENT memory is bounded by the batch, not the table —
      the shape the 10M-row derivatives walks need.
    """

    # the FETCH FORWARD page (rows per round trip on iteration)
    _FETCH_BATCH = 2048
    # [1.0.0.66] the stream-name counter rides itertools.count — its
    # __next__ is a single C-level call (thread-safe under the GIL);
    # the .65 ``_STREAM_SEQ += 1`` was a read-modify-write two threads
    # could race into one name (harmless — cursor names are
    # per-session and the pool lends one handle per borrower — but
    # the counter closes the question by construction).
    _STREAM_COUNTER = _it_count(1)

    def __init__(self, conn):
        self._conn = conn
        self._cur = conn._pg.cursor()
        self.rowcount = -1
        # the PRAGMA table_info answer rides here (the compat-DDL
        # walk — no PostgreSQL statement ever runs for it)
        self._pre: tuple[list[str], list[tuple]] | None = None
        # [1.0.0.44] the sqlite-spelled column names (see execute)
        self._names: list[str] | None = None
        # [1.0.0.65] the named server-side cursor leg (stream=True)
        self._stream = False

    # [1.0.0.67] THE STREAM LIFECYCLE'S ONE DOOR — the .65/.66
    # rounds closed the ITERATION exit (the __iter__ finally) but
    # left every other door open (mistral's F-4 + deepseek's P2-1/
    # P3-4 + openai's P2 + z.ai's F3, four reviewers, one class):
    # a fetchall() on a stream cursor, a second execute(stream=True)
    # on the same cursor, a fetch error mid-stream, and a
    # fetchone-only or never-iterated consumer dropped to GC all
    # leaked the named WITH HOLD tuplestore server-side. Every path
    # now routes through here: close the named leg, re-arm a live
    # unnamed cursor (a later plain execute lands on it — the .66
    # left the CLOSED named one and raised "cursor does not exist").
    def _close_stream(self) -> None:
        if not self._stream:
            return
        self._stream = False
        old = self._cur
        try:
            old.close()
        except Exception:
            pass
        try:
            self._cur = self._conn._pg.cursor()
        except Exception:
            # a dead handle: _evict_if_broken owns the retry — the
            # closed ``old`` stays armed, its next use fails honestly
            pass

    # [1.0.0.67] the GC net (mistral's F-4): psycopg 3 does NOT
    # close a named cursor on collection — a stream cursor consumed
    # via fetchone() only, or never iterated at all, parked its
    # tuplestore server-side until the pooled connection died. The
    # __iter__ finally owns the iteration paths; this owns the rest.
    def __del__(self):
        if getattr(self, "_stream", False):
            try:
                self._cur.close()
            except Exception:
                pass
            self._stream = False

    def execute(self, sql: str, params=(), stream: bool = False):
        sql = sql or ""
        # [1.0.0.65] THE STREAM LEG — a named server-side cursor
        # (DECLARE … WITH HOLD, safe under autocommit) instead of the
        # client-side one, so iteration FETCHes pages instead of
        # materializing the result (openai P2-1 on the .64 reviews).
        # [1.0.0.67] a SECOND stream on the same cursor CLOSES the
        # first's named leg first (deepseek's P2-1: the .66 replaced
        # self._cur without closing — one leaked tuplestore per
        # re-execute); openai's ownership rule rides the other way
        # too: a suspended iterator on the OLD leg fails honestly on
        # its next FETCH (the cursor it alone owns is closed) — never
        # the .66's silent cross-read of the new leg's rows.
        if stream:
            self._close_stream()
            self._cur = self._conn._pg.cursor(
                name=f"brafin_s{next(PGCursor._STREAM_COUNTER)}",
                withhold=True)
            self._stream = True
        elif self._stream:
            # [1.0.0.66] a plain execute after a stream one RETURNS
            # to the unnamed client-side cursor (the .65 kept the
            # named leg silently — a reused cursor re-DECLARed
            # server-side for a caller that asked for plain execute;
            # same rows, wrong leg).
            self._close_stream()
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
        # [1.0.0.44] sqlite's own column spelling — PostgreSQL folds
        # unquoted identifiers to lowercase, so the engines' CamelCase
        # reads (``SELECT m.Data_Movimentacao …``) answered folded
        # keys and every ``dict(row)`` rebuild died on the lookup
        # (the user's own Insiders page). The parsed names ride the
        # fetches below; ``*``/unparseable shapes keep PG's own
        # description (never worse, only equal)
        self._names = None
        try:
            self._names = _sqlite_col_names(sql)
        except Exception:
            self._names = None
        # [1.0.0.70] THE MISSING-TABLE NEGATIVE CACHE (the user's
        # shared-db report: `ERROR: relation "sync_state" does not
        # exist` at every boot — a fresh external server whose
        # b3-api source never synced answers the read ladders'
        # `SELECT MAX(synced_at) FROM sync_state` with a server-side
        # ERROR LOG LINE per query, per boot; the readers already
        # degrade to the honest "never synced" twin). The first
        # 42P01 per (schema, table) is the LAST server-side error
        # this process pays: the table is cached MISSING and every
        # later statement that mentions it raises the sqlite twin
        # BEFORE the flight (zero server round trips, zero log
        # noise). The WRITE layer's own CREATE TABLE success
        # discards the pair — the first sync heals the door.
        _mt = _missing_table_short_circuit(self._conn._schema,
                                            check or sql)
        if _mt is not None:
            raise sqlite3.OperationalError(
                "no such table: " + _mt)
        try:
            self._cur.execute(
                _translate(sql, args is not None, named), args)
        except Exception as e:
            # a dead handle (restart/failover/blip) is EVICTED so the
            # next call reconnects (z.ai's P2-3: 41 cached a broken
            # handle forever — nothing ever retried)
            self._conn._evict_if_broken()
            # [1.0.0.70] record the 42P01 table — the next statement
            # that names it short-circuits (one server-side error per
            # missing table per process, never one per query)
            _record_missing_table(self._conn._schema, e)
            # [1.0.0.45] psycopg's classes answer as the sqlite3
            # twins — the engines' own ``except sqlite3.Error``
            # handlers (the cooldown ladders, the no-data reads) were
            # written for the file mode and a raw psycopg class
            # escaped every one of them (a missing table on a
            # not-yet-synced schema 500'd the page whole)
            raise _to_sqlite_error(e) from e
        self.rowcount = self._cur.rowcount
        return self

    def executemany(self, sql: str, seq):
        raise WriteNotSupported(
            "a camada externa é somente LEITURA (executemany)")

    def _pre_rows(self):
        assert self._pre is not None
        cols, rows = self._pre
        return cols, rows

    def _cols(self) -> list[str]:
        """The description's own names, in sqlite's spelling when the
        [1.0.0.44] parse owns it (the dict(row) parity)."""
        cols = [d[0] for d in (self._cur.description or [])]
        if (self._names is not None
                and len(self._names) == len(cols)):
            return list(self._names)
        return cols

    def fetchone(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            return PGRow(cols, rows[0]) if rows else None
        try:
            row = self._cur.fetchone()
        except Exception as e:
            # [1.0.0.66] the fetch surface joins execute's own
            # sqlite-twin belt (the .65 stream leg moved the whole
            # result transfer out of execute's cover — a server drop
            # mid-walk escaped as a raw psycopg class past every
            # ``except sqlite3.Error`` ladder)
            self._conn._evict_if_broken()
            # [1.0.0.67] a stream cursor's FETCH failed — its named
            # leg's state is uncertain, close it (deepseek's P3-4)
            self._close_stream()
            raise _to_sqlite_error(e) from e
        if row is None:
            # [1.0.0.68] the fetchone-EOF door (openai's P2 on the
            # .67 — the .67's door test covered fetchall, the second
            # stream, GC and the iterator's exhaustion, but a
            # caller that loops fetchone() to None kept the named
            # leg's tuplestore alive server-side: the None IS the
            # EOF, the stream closes with it)
            self._close_stream()
            return None
        return PGRow(self._cols(), row)

    # [1.0.0.65] THE BATCHED FETCH PAGE — the streaming iteration
    # primitive (never a full fetchall)
    def fetchmany(self, size: int = 0):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            # [1.0.0.66] the PRAGMA leg honors ``size`` (the .65
            # answered every pre-parsed row regardless — a DBAPI
            # deviation, harmless for tiny PRAGMA answers, a trap
            # for any future caller)
            n = size or self._FETCH_BATCH
            return [PGRow(cols, r) for r in rows[:n]]
        size = size or self._FETCH_BATCH
        try:
            page = self._cur.fetchmany(size)
        except Exception as e:
            self._conn._evict_if_broken()
            # [1.0.0.67] the stream leg's uncertain state closes too
            self._close_stream()
            raise _to_sqlite_error(e) from e
        # [1.0.0.68] the SHORT-PAGE door (openai's P2 on the .67): a
        # page shorter than the ask IS the EOF — the stream closes
        # with it (the .67 leaked the named leg exactly when the
        # caller paged to exhaustion: the final short page, then
        # nobody). A FULL page keeps the leg open — the next page
        # may still carry rows.
        if len(page) < size:
            self._close_stream()
        return [PGRow(self._cols(), r) for r in page]

    def fetchall(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            return [PGRow(cols, r) for r in rows]
        try:
            page = self._cur.fetchall()
        except Exception as e:
            self._conn._evict_if_broken()
            # [1.0.0.67] the stream leg's uncertain state closes too
            self._close_stream()
            raise _to_sqlite_error(e) from e
        cols = self._cols()
        # [1.0.0.67] a fetchall CONSUMES the whole stream result —
        # the named leg closes with it (deepseek's P2-1 + mistral's
        # F-4 + z.ai's R3: the .66's finally lived only in __iter__,
        # so a fetchall'd stream cursor kept its tuplestore alive
        # until the pooled connection died)
        self._close_stream()
        return [PGRow(cols, r) for r in page]

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

    # the sqlite3.Cursor surface the engines may also ride:
    # direct iteration (`for r in conn.execute(...)`) and
    # .description reads.
    # [1.0.0.65] THE BATCHED ITERATOR (openai P2-1 on the .64
    # reviews: this was ``iter(self.fetchall())`` — the whole result
    # set of PGRow wrappers materialized in the Python heap before
    # the first row reached the caller; the date-batched walks
    # folded dates one pregão at a time and the bound never reached
    # them). Iteration now pages through fetchmany — for a STREAM
    # cursor (the named server-side leg) the pages FETCH from the
    # server and the client heap is bounded by the page; for a plain
    # client-side cursor the libpq result still transfers whole (the
    # wire's own contract) but the Python heap stays page-sized.
    def __iter__(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            for r in rows:
                yield PGRow(cols, r)
            return
        # [1.0.0.66] THE STREAM CURSOR'S OWN FINALLY (the .65 review
        # round's P1 — the leak): under autocommit a WITH HOLD
        # cursor's DECLARE commits immediately and the server keeps
        # the cursor's WHOLE tuplestore alive until CLOSE — and the
        # .65 iteration never closed one. An early break (the
        # consumer stops), an exception in the walk body, even a GC
        # drop of the abandoned generator fires GeneratorExit HERE:
        # the finally closes the named cursor and the server's
        # materialization goes with it. The plain client-side leg
        # needs no close (the libpq result is already client-owned)
        # but rides the same belt — harmless, and one grammar.
        # [1.0.0.67] THE LOCAL CURSOR REFERENCE (openai's ownership
        # P2 + z.ai's S2/S3): the .66's finally closed the MUTABLE
        # ``self._cur`` — a re-execute mid-iteration (plain or
        # stream) replaced it, and the finally then closed the
        # REPLACEMENT leg while the original leaked (or the
        # suspended iterator silently cross-read the new one). The
        # generator now owns the cursor it was HANDED; the shared
        # leg re-arms only when nobody replaced it underneath.
        cur = self._cur
        try:
            cols = self._cols()
            while True:
                try:
                    page = cur.fetchmany(self._FETCH_BATCH)
                except Exception as e:
                    # the FETCH pages join the sqlite-twin belt too
                    self._conn._evict_if_broken()
                    raise _to_sqlite_error(e) from e
                if not page:
                    return
                for r in page:
                    yield PGRow(cols, r)
        finally:
            if self._stream and self._cur is cur:
                # this iteration's own named leg — close + re-arm a
                # live unnamed cursor (a later plain execute lands
                # on it; the .66 raised "cursor does not exist")
                self._close_stream()
            # a replaced leg (self._cur is not cur) was closed by the
            # re-execute that replaced it — this iterator's own cursor
            # is gone, its next FETCH fails honestly, never a
            # cross-read

    @property
    def description(self):
        if self._pre is not None:
            cols, _ = self._pre
            return [(c,) for c in cols]
        return [(c,) for c in self._cols()]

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

    def stream_execute(self, sql: str, params=()):
        """[1.0.0.65] THE STREAMING READ DOOR — the same shape as
        ``execute`` but through a NAMED server-side cursor (DECLARE
        … WITH HOLD), so iteration FETCHes pages and the client heap
        never holds the whole result (openai P2-1 on the .64
        reviews: the date-batched options walk iterated
        ``conn.execute(...)`` expecting lazy rows — SQLite answered
        lazy, the external adapter answered a materialized list, and
        the .64 memory bound was real only on SQLite).

        Engine-agnostic callers probe with ``hasattr(conn,
        "stream_execute")`` and fall to plain ``execute`` on the
        SQLite twin — never a forked read."""
        cur = PGCursor(self)
        cur.execute(sql, params, stream=True)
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
    """WEBUI_DB_POOL_SIZE (default 20; read per call so the rig and
    the env can turn it per test).

    [1.0.0.46] 10 → 20 — the user's own saturated page
    (proventos-sustentabilidade: the sustainability walk's 4 metric
    workers × the valuation engines' reads, beside a live painel's
    cards, answered ExternalPoolExhausted and the heatmap's Margens
    + Solvência groups rendered blank). 20 read + 8 write + 1 push
    still fits every default ``max_connections=100`` server."""
    import os
    try:
        return max(1, int(os.environ.get("WEBUI_DB_POOL_SIZE", "20")))
    except (TypeError, ValueError):
        return 20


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
    except ExternalPoolExhausted:
        # [1.0.0.46] deepseek's P3 — the exhaustion is ALREADY the
        # loud sqlite-shaped twin; the blanket conversion below
        # flattened it to a plain OperationalError and the pages that
        # distinguish the class (the 503 banner) lost it
        raise
    except Exception as e:
        with _POOL_CV:
            _POOL_ACTIVE -= 1
            _POOL_CV.notify()
        # [1.0.0.45] sqlite's own spelling for a connect failure —
        # the engines' handlers read sqlite3.Error, not psycopg
        raise _to_sqlite_error(e) from e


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
    except Exception as e:
        # the handle died between the pool and the SET — discard it
        # and let the caller's own retry (the engine's next read)
        # borrow a fresh one
        _pool_release(conn, _POOL_GEN - 1)
        raise _to_sqlite_error(e) from e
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


# ═══════════════════════════════════════════════════════════════════════════
# ── [1.0.0.44] THE WRITE LAYER — direct-to-server sync writes ──────────────
#
# THE USER'S OWN ASK, verbatim: "from the moment we select external and
# set db, its there where it would update with the run of webui, not
# the files, we dont have to sync every time, the external db will be
# the only and truth place for data". 1.0.0.43's answer was the
# files-then-push buffer (the staging swap); the user read that
# contract and asked for the honest architecture: with
# ``WEBUI_DB_SOURCE=external`` the sync engines' OWN write connections
# — every one of them born at ``catalog.connect(..., read_only=
# False)`` — answer a PostgreSQL connection that speaks the SQLite
# dialect they write (DDL scripts, ``INSERT OR REPLACE``/``OR IGNORE``,
# ``?``/``:name`` params, ``PRAGMA table_info`` probes, the compat
# ``sqlite_master`` the engines' schema checks read). The files stop
# being the ingestion buffer; the server IS the data.
#
# Escape hatch: ``WEBUI_DB_WRITE=file`` returns 43's contract (files
# + the push after every verdict) — the recovery door when a server
# misbehaves, documented in POSTGRES.md.
# ═══════════════════════════════════════════════════════════════════════════


def sqlite_type_to_pg(decl: str) -> str:
    """The honest three-and-a-bit type map (the migration's own —
    shared here so the writer's CREATE TABLE and the one-shot import
    build the SAME shapes)."""
    d = (decl or "").upper()
    if "INT" in d:
        return "bigint"
    if "REAL" in d or "FLOA" in d or "DOUB" in d:
        return "double precision"
    if "BLOB" in d:
        return "bytea"
    return "text"


def _clean_ident(name: str) -> str:
    """[1.0.0.44] the migration's own identifier fold (shared): the
    writer's DDL and INSERT column lists lowercase exactly the way the
    migrated server-side names read."""
    return re.sub(r"[^A-Za-z0-9_]+", "_",
                  str(name).strip().strip('"[]`')).lower()


def split_statements(script: str) -> list[str]:
    """Split an ``executescript`` payload on top-level ``;`` — string
    literals, ``--`` line comments, ``/* … */`` block comments and
    quoted identifiers ride untouched (the engines' SCHEMA_SQL
    constants carry comments and semicolons inside CHECK/length
    expressions).

    [1.0.0.45] deepseek/z.ai: the walker knew ``--`` but not
    ``/* … */`` — a semicolon inside a block comment SPLIT the DDL
    into a broken fragment (``CREATE TABLE x (a INT /* base; legacy
    */);`` became two statements). The block-comment state walks the
    same way ``_strip_comments`` always has."""
    out: list[str] = []
    buf: list[str] = []
    i, n = 0, len(script)
    in_str = in_comment = in_block = in_dq = False
    while i < n:
        ch = script[i]
        if in_comment:
            buf.append(ch)
            if ch == "\n":
                in_comment = False
            i += 1
            continue
        if in_block:
            buf.append(ch)
            if ch == "*" and i + 1 < n and script[i + 1] == "/":
                buf.append(script[i + 1])
                in_block = False
                i += 2
                continue
            i += 1
            continue
        if not in_str and not in_dq and ch == "-" and i + 1 < n \
                and script[i + 1] == "-":
            in_comment = True
            buf.append(ch)
            i += 1
            continue
        if not in_str and not in_dq and ch == "/" and i + 1 < n \
                and script[i + 1] == "*":
            # [1.0.0.46] deepseek's P3: the opener consumes BOTH
            # chars — ``/*/`` re-read its own '*' as a close otherwise
            # and split_statements/_strip_comments disagreed (one
            # treated it closed, the other swallowed to the end)
            in_block = True
            buf.append(ch)
            buf.append(script[i + 1])
            i += 2
            continue
        if in_str:
            buf.append(ch)
            if ch == "'":
                in_str = False
            i += 1
            continue
        if in_dq:
            buf.append(ch)
            if ch == '"':
                in_dq = False
            i += 1
            continue
        if ch == "'":
            in_str = True
        elif ch == '"':
            in_dq = True
        elif ch == ";":
            out.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    if "".join(buf).strip():
        out.append("".join(buf))
    return [s for s in (x.strip() for x in out) if s]


# ── the DDL translation (SQLite CREATE/ALTER → the same PG shapes the
#    one-shot migration builds — one truth, two doors) ─────────────────────

_CREATE_TABLE_RE = re.compile(
    r"(?is)^\s*CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?"
    r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|([A-Za-z_][A-Za-z0-9_]*))'
    r"\s*\(")

_DDL_CONSTRAINT_WORDS = _TABLE_CONSTRAINT_WORDS

# where a column's declared TYPE ends and its constraints begin (the
# 43 table_info parser's own trim list — one regex, one place)
_COL_CONSTRAINT_RE = re.compile(
    r"(?i)\b(NOT\s+NULL|PRIMARY\s+KEY|UNIQUE|CHECK\s*\(|DEFAULT|"
    r"REFERENCES|AUTOINCREMENT|COLLATE|GENERATED|AS\s)")


def _col_split_type(rest: str) -> tuple[str, str]:
    """(declared_type, constraint_tail) — the type runs until the
    first constraint keyword; a paren'd length (``DECIMAL(10,2)``)
    keeps its commas (the split never sees inside the parens — the
    caller already handed a top-level column part)."""
    m = _COL_CONSTRAINT_RE.search(rest)
    if m:
        return (rest[:m.start()].strip(), rest[m.start():].strip())
    return rest.strip(), ""


_ROWID_ALIAS_TYPE_RE = re.compile(r"(?i)^\s*INTEGER\s*$")


def _rowid_alias_type(decl: str) -> bool:
    """[1.0.0.46] SQLite's OWN rowid-alias rule, ONE place, every
    door (openai's P2 + z.ai's P3 on 45): a single-column primary key
    aliases the rowid ONLY when the declared type is EXACTLY
    ``INTEGER`` — ``INT``/``BIGINT``/``SMALLINT`` never alias (an
    id-less INSERT on those answers NULL in real sqlite, verified),
    and a ``DEFAULT`` clause does NOT disqualify the alias (the
    rowid wins; the default is dead text for the id — verified: the
    insert still answers rowid 1, never the default's 5). The writer
    door (translate_create_table), the heal and the migration's own
    _bump all read THIS predicate now — one truth, no door drift."""
    return _ROWID_ALIAS_TYPE_RE.match(decl or "") is not None


def _sync_identity_sequence(cur, schema: str, table: str,
                            col: str) -> None:
    """[1.0.0.46] THE IDENTITY-SEQUENCE REPAIR — all three 45 reviews'
    P1, converged: ``GENERATED BY DEFAULT AS IDENTITY`` happily accepts
    an explicit id and NEVER advances its own sequence past it, so a
    42/43-migrated table full of hand-imported ids 1..N raises
    ``duplicate key value violates unique constraint`` on the FIRST
    id-less INSERT the engines ever issue (openai RAN the SQLite twin;
    deepseek named the exact failure; z.ai pinned it over the user's
    own server shape). One ``setval`` puts the sequence where the data
    already is: MAX(id) when the table carries rows (is_called=true →
    next = MAX+1), the sequence's own start (1) when it is empty. Run
    by every door that adds or meets an identity on existing data —
    the heal, the boot walk and the migration import — and guarded by
    the writer after an INSERT that supplied the identity column by
    hand.

    [1.0.0.47] openai's P2-5 — THE EMPTY-TABLE ARM READS THE
    SEQUENCE'S OWN START: the 46 shape hardcodes ``setval(seq, 1,
    false)`` for an empty table, which silently RESETS a sequence
    that legitimately started at 100 (or one an operator advanced) —
    and re-issues ids the sequence had already handed out. The start
    comes from the sequence's own metadata now: the populated arm
    keeps MAX(id) (is_called=true → next = MAX+1), the empty arm
    answers the sequence's own ``start_value`` (a START WITH 100
    sequence resets to 100, never to 1)."""
    q = '"{}"'.format(col.replace('"', '""'))
    fq = '"{}"."{}"'.format(schema.replace('"', '""'),
                            table.replace('"', '""'))
    # the empty-table arm: the sequence's OWN start, never a
    # hardcoded 1 (a START WITH 100 sequence keeps its contract —
    # openai's P2-5). Resolved in TWO steps so the name comparison
    # never rides search_path-dependent ::regclass::text spells:
    # pg_get_serial_sequence answers the qualified name, pg_sequences
    # keys on (schemaname, sequencename).
    seq_start = 1
    try:
        row = cur.execute(
            "SELECT pg_get_serial_sequence(%s, %s)",
            (f'"{schema}"."{table}"', col)).fetchone()
        if row and row[0]:
            seq_name = str(row[0]).split(".")[-1].strip('"')
            row = cur.execute(
                "SELECT start_value FROM pg_sequences "
                "WHERE schemaname = %s AND sequencename = %s",
                (schema, seq_name)).fetchone()
            if row and row[0] and int(row[0]) > 0:
                seq_start = int(row[0])
    except Exception:
        seq_start = 1        # fail-safe: the 46 default (1) stands
    cur.execute(
        "SELECT setval(pg_get_serial_sequence(%s, %s), "
        "COALESCE((SELECT MAX(" + q + ") FROM " + fq + "), "
        + str(seq_start) + "), "
        "EXISTS (SELECT 1 FROM " + fq + "))",
        (f'"{schema}"."{table}"', col))


def translate_create_table(sql: str) -> str:
    """One SQLite ``CREATE TABLE`` → the PG twin the migration builds:
    identifiers lowercased (unquoted engine SQL folds server-side —
    the CamelCase half of the b3 fix), the honest type map, composite
    PKs as table constraints, ``AUTOINCREMENT`` → ``GENERATED BY
    DEFAULT AS IDENTITY`` (the engines INSERT without the id —
    ``empresas (cnpj, nome, ano, cd_cvm)``), ``FOREIGN KEY …
    REFERENCES …`` DROPPED (SQLite never enforced them by default —
    keeping them would make PG refuse writes SQLite accepted),
    ``COLLATE`` dropped (the read layer owns the case grain via
    ILIKE/lower())."""
    m = _CREATE_TABLE_RE.match(sql)
    if not m:
        raise WriteNotSupported(
            f"a camada externa não traduz este CREATE TABLE ({sql[:60]}…)"
            " — falha alto, nunca em silêncio")
    ine = "IF NOT EXISTS " if m.group(1) else ""
    name = next(g for g in m.group(2, 3, 4, 5) if g is not None)
    t = _clean_ident(name)
    start = m.end() - 1                # the '('
    end = sql.rfind(")")
    body = sql[start + 1:end]
    parts = _split_top_level(_strip_comments(body))
    col_defs: list[str] = []
    table_defs: list[str] = []
    pk_cols: list[str] = []
    _pk_spec = ""
    # [1.0.0.45] the rowid-alias bookkeeping (the table-level PK
    # twin below reads it)
    col_int: set[str] = set()
    col_default: set[str] = set()
    for part in parts:
        p = part.strip()
        if not p:
            continue
        first = re.match(r'^(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                         r"([A-Za-z_][A-Za-z0-9_]*))", p)
        if not first:
            continue
        quoted = first.group(4) is None
        tok = next(g for g in first.groups() if g is not None)
        rest = p[first.end():].strip()
        if not quoted and tok.lower() in _DDL_CONSTRAINT_WORDS:
            # a table-level constraint (PRIMARY KEY (a,b) · UNIQUE ·
            # CHECK · FOREIGN KEY · CONSTRAINT name …)
            if tok.lower() == "foreign":
                continue                    # never enforced by sqlite
            if tok.lower() == "constraint":
                rest = re.sub(r"(?is)^\s*[\"'`\[]?\w+[\"'`\]]?\s+", "",
                              rest)
                _f = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", rest)
                if not _f:
                    continue
                rest = rest[_f.end():].strip()
                if _f.group(1).lower() == "foreign":
                    continue
                if _f.group(1).lower() not in ("primary", "unique",
                                               "check"):
                    continue
                # [1.0.0.45] the constraint KIND is the token now —
                # the probes below read one shape for the bare and
                # the named form
                tok = _f.group(1)
            # [1.0.0.45] THE BARE TABLE CONSTRAINT BUG — the token
            # matcher already consumed PRIMARY/UNIQUE/CHECK, so the
            # old ``^PRIMARY\s+KEY`` regex on ``rest`` (which now
            # starts at ``KEY (…)``) NEVER matched: every bare
            # ``PRIMARY KEY (a, b)`` and ``UNIQUE (a, b)`` was
            # silently DROPPED (contas lost its composite PK — the
            # writer's own _unique_sets then saw no arbiter and OR
            # REPLACE degraded to a plain INSERT; empresas lost
            # UNIQUE (cnpj, ano) — the natural-key upsert had nothing
            # to land on). The probe is the whole statement now.
            probe = (tok + " " + rest).strip()
            if tok.lower() == "primary" or probe.lower().startswith(
                    "primary"):
                pm = re.match(r"(?is)^\s*PRIMARY\s+KEY\s*\((.*)\)\s*$",
                              probe)
                if pm:
                    # [1.0.0.46] ASC/DESC collations ride inside the pk
                    # spec — strip them BEFORE the ident clean (the old
                    # split read "x DESC" as one ident and the folded
                    # "x_desc" named a column that does not exist)
                    pks = [_clean_ident(
                               re.sub(r"(?is)\s+(ASC|DESC)\s*$", "",
                                      c.strip()))
                           for c in pm.group(1).split(",")]
                    pk_cols.extend(pks)
                    # [1.0.0.46] the RAW spec rides (the table-level
                    # DESC guard below reads it — ``PRIMARY KEY(x DESC)``
                    # breaks the rowid alias in SQLite too)
                    _pk_spec = pm.group(1)
                    table_defs.append(
                        "PRIMARY KEY (" + ", ".join(
                            f'"{c}"' for c in pks) + ")")
                    continue
            if tok.lower() == "unique" or probe.lower().startswith(
                    "unique"):
                um = re.match(r"(?is)^\s*UNIQUE\s*\((.*)\)\s*$",
                              probe)
                if um:
                    uqs = [_clean_ident(c.strip())
                           for c in um.group(1).split(",")]
                    table_defs.append(
                        "UNIQUE (" + ", ".join(f'"{c}"' for c in uqs)
                        + ")")
                    continue
            if tok.lower() == "check" or probe.lower().startswith(
                    "check"):
                cm = re.match(r"(?is)^\s*CHECK\s*(\(.*\))\s*$",
                              probe)
                if cm:
                    table_defs.append(f"CHECK {cm.group(1)}")
                    continue
            continue
        # a column definition
        col = _clean_ident(tok)
        # [1.0.0.44] the type/constraint split (the 43 parser's own
        # trim rule, done once): the declared type runs until the
        # FIRST constraint keyword — ``ticker TEXT PRIMARY KEY`` reads
        # type TEXT + tail PRIMARY KEY (the greedy word-match alone
        # would swallow the constraint and drop the PK)
        decl, tail = _col_split_type(rest)
        ptype = sqlite_type_to_pg(decl)
        autoinc = bool(re.search(r"\bAUTOINCREMENT\b", tail, re.I))
        # [1.0.0.45] THE ROWID ALIAS — ``id INTEGER PRIMARY KEY``
        # (no AUTOINCREMENT) auto-assigns in SQLite the same way, and
        # engines INSERT without the id on this shape too (the
        # user's own ITR run: a server table created without the
        # identity answered `null value in column "id"` and the
        # whole file's schema rode the rollback). DESC breaks the
        # alias in SQLite — it stays a plain PK there and here; a
        # DEFAULT clause would fight PG's identity — plain PK.
        # [1.0.0.46] THE ONE PREDICATE — _rowid_alias_type (openai's
        # P2): exact ``INTEGER`` only (INT/BIGINT never alias in
        # SQLite), and a DEFAULT clause no longer disqualifies the
        # alias (the rowid wins over the default — z.ai verified the
        # insert answers the rowid, never the default's value). The
        # identity column cannot carry a DEFAULT in PostgreSQL, so
        # the DEFAULT piece below is SKIPPED on the alias — SQLite
        # itself ignores it for the id column.
        rowid_alias = bool(
            autoinc
            or (re.search(r"(?i)\bPRIMARY\s+KEY(?!\s+DESC)", tail)
                and _rowid_alias_type(decl)))
        if _rowid_alias_type(decl):
            col_int.add(col)
        pieces: list[str] = [f'"{col}"', ptype]
        if rowid_alias:
            pieces.append("GENERATED BY DEFAULT AS IDENTITY")
        # the column's own constraint tail, translated piece by piece
        tl = tail
        if autoinc:
            tl = re.sub(r"(?i)\bAUTOINCREMENT\b", "", tl, count=1).strip()
        tl = re.sub(r"(?is)\bCOLLATE\s+\w+", "", tl)
        tl = re.sub(
            r"(?is)\bREFERENCES\s+[\"'`\[]?[A-Za-z_][A-Za-z0-9_]*"
            r"[\"'`\]]?\s*(\([^)]*\))?", "", tl)
        if re.search(r"(?i)\bPRIMARY\s+KEY\b", tl):
            pk_cols.append(col)
            if "NOT NULL" not in tl.upper():
                pieces.append("PRIMARY KEY")
            else:
                pieces.append("NOT NULL")
                pieces.append("PRIMARY KEY")
        else:
            if re.search(r"(?i)\bNOT\s+NULL\b", tl):
                pieces.append("NOT NULL")
            if re.search(r"(?i)\bUNIQUE\b", tl):
                pieces.append("UNIQUE")
        dm = (None if rowid_alias else re.search(
            r"(?is)\bDEFAULT\s+((?:\([^\n]*\))|(?:'[^']*')"
            r"|(?:[A-Za-z0-9_.+-]+))", tl))
        if dm:
            dval = dm.group(1)
            dval = _translate(dval, has_params=False)   # datetime('now')
            pieces.append(f"DEFAULT {dval}")
        col_defs.append(" ".join(pieces))
    # [1.0.0.45] the table-level twin — ``x INTEGER, PRIMARY KEY(x)``
    # is the SAME rowid alias in SQLite (any single-column INTEGER
    # primary key aliases, inline or table-level); the engines that
    # INSERT without the id on this shape get the identity too
    # [1.0.0.46] the table-level DESC guard joined the inline one
    # (z.ai's P3: ``x INTEGER, PRIMARY KEY(x DESC)`` still aliases in
    # the 45 writer — the DESC twin breaks the alias in SQLite too,
    # so it stays a plain PK on both engines)
    if len(pk_cols) == 1 and pk_cols[0] in col_int \
            and not re.search(r"(?i)\bDESC\b", _pk_spec or ""):
        for i, d in enumerate(col_defs):
            if d.startswith(f'"{pk_cols[0]}" '):
                if "IDENTITY" not in d:
                    col_defs[i] = (d
                                   + " GENERATED BY DEFAULT AS "
                                   "IDENTITY")
                break
    if not col_defs:
        raise WriteNotSupported(
            f"CREATE TABLE sem colunas traduzíveis ({sql[:60]}…)")
    ddl = ",\n    ".join(col_defs + table_defs)
    return f'CREATE TABLE {ine}"{t}" (\n    {ddl}\n)'


def translate_create_index(sql: str) -> str:
    """``CREATE [UNIQUE] INDEX [IF NOT EXISTS]`` → the PG twin:
    identifiers folded to the migration's lowercase, ``COLLATE``
    dropped (no NOCASE collation exists in PG; the read layer's
    ILIKE/lower() owns that grain)."""
    out = _strip_comments(sql).strip()
    out = re.sub(r"(?is)\bCOLLATE\s+\w+", "", out)
    out = re.sub(
        r'(?i)\bON\s+(?:"([^"]+)"|`([^`]+)`|\[([^\]]+)\]|'
        r"([A-Za-z_][A-Za-z0-9_]*))\s*\(",
        lambda m: " ON " + _clean_ident(next(
            g for g in m.groups() if g is not None)) + " (", out)
    out = re.sub(
        r'(?i)^(.*?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?)'
        r'(?:"([^"]+)"|`([^`]+)`|\[([^\]]+)\]|([A-Za-z_][A-Za-z0-9_]*))',
        lambda m: m.group(1) + _clean_ident(next(
            g for g in m.groups()[1:] if g is not None)), out)
    return re.sub(r"\s{2,}", " ", out).strip()


class PGWriteCursor:
    """The sqlite3.Cursor twin over a writable psycopg handle:
    ``execute`` (with the OR REPLACE/IGNORE rewrites + PRAGMA
    translation), ``executemany``, ``fetchone/fetchall`` (PGRow), and
    the description surface the engines read."""

    def __init__(self, conn: "PGWriteConnection"):
        self._conn = conn
        self._cur = conn._pg.cursor()
        self._pre: tuple[list[str], list[tuple]] | None = None
        self.rowcount = -1

    def _ident_guard_bump(self) -> None:
        """[1.0.0.46] after a write that supplied the table's identity
        column by hand: put the sequence where the data now is (the
        runtime half of the sequence repair — best-effort, never
        fails a write that already landed; a missed bump still heals
        on the next one)."""
        mark = self._conn._ident_mark
        self._conn._ident_mark = None
        if not mark:
            return
        table, col = mark
        try:
            self._conn._stmt(
                lambda cur: _sync_identity_sequence(
                    cur, self._conn._schema, table, col))
        except Exception as e:
            import sys
            print(f"[pg-writer] AVISO: setval({table}.{col}) falhou "
                  f"({e})", file=sys.stderr)

    def _executemany_sqlite_grain(self, sql: str, seq,
                                  chunk: int = 1000) -> None:
        """[1.0.0.46] executemany under the statement grain — one
        savepoint per CHUNK on the happy path (zero overhead over the
        pipeline batch), and on failure the chunk rolls back and
        REPLAYS ROW BY ROW until the failing row raises its own
        converted error: sqlite's executemany keeps every row before
        the failure and stops there — the 45 recovery ate the whole
        batch silently where sqlite kept the prefix. The rows after
        the failing one are never applied (sqlite stops at the first
        error — the engines' PARTIAL verdicts are built on that).
        The savepoint commands ride a CONTROL cursor (never the
        batch's own — a RELEASE there clobbers rowcount)."""
        i = 0
        n = len(seq)
        while i < n:
            part = seq[i:i + chunk]
            sp = self._conn._sp_name()
            # [1.0.0.47] z.ai's F2 — the factory inside the try (a
            # dead handle answers the converted sqlite twin)
            try:
                ctl = self._conn._pg.cursor()
                ctl.execute(f"SAVEPOINT {sp}")
                self._cur.executemany(sql, part)
                ctl.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception as e:
                try:
                    ctl.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                    ctl.execute(f"RELEASE SAVEPOINT {sp}")
                except Exception:
                    self._conn._recover_after_error()
                    raise
                for row in part:
                    # the prefix re-applies under its OWN savepoint —
                    # the failing row raises its converted error and
                    # undoes only itself (a raw poison here rode the
                    # engine's next commit into a full rollback)
                    sp2 = self._conn._sp_name()
                    try:
                        ctl.execute(f"SAVEPOINT {sp2}")
                        self._cur.execute(sql, row)
                        ctl.execute(f"RELEASE SAVEPOINT {sp2}")
                    except Exception as e2:
                        try:
                            ctl.execute(
                                f"ROLLBACK TO SAVEPOINT {sp2}")
                            ctl.execute(
                                f"RELEASE SAVEPOINT {sp2}")
                        except Exception:
                            pass
                        raise _to_sqlite_error(e2, sql) from e2
                raise _to_sqlite_error(e, sql) from e
            finally:
                try:
                    ctl.close()
                except Exception:
                    pass
            i += chunk

    def execute(self, sql: str, params=()):
        self._pre = None
        s = sql.strip()
        # PRAGMA: the same allow-list the read layer answers — plus
        # table_info from the compat master (the b3 api family's
        # dynamic ALTER diff rides it)
        m = _PRAGMA_TABLE_INFO_RE.match(s)
        if m:
            rows = self._conn._table_info(m.group(2))
            self._pre = (["cid", "name", "type", "notnull",
                          "dflt_value", "pk"], rows)
            self.rowcount = len(rows)
            return self
        if _PRAGMA_RE.match(s):
            nm = _PRAGMA_NAME_RE.match(s)
            name = (nm.group(1).lower() if nm else "")
            if name not in _PRAGMA_ALLOW:
                raise WriteNotSupported(
                    "a camada externa não conhece este PRAGMA ("
                    f"{s[:40]}…); PRAGMA table_info é traduzido, os "
                    "inofensivos são no-op — os demais falham alto")
            self._pre = ([], [])
            self.rowcount = 0
            return self
        # BEGIN: the implicit psycopg transaction is already open — a
        # second one is the sqlite no-op it always was
        if re.match(r"(?i)^BEGIN(\s+(DEFERRED|IMMEDIATE|EXCLUSIVE))?"
                   r"\s*;?\s*$", s):
            return self
        # [1.0.0.44] DDL through the PLAIN execute door too — the b3
        # api family's dynamic ALTER/CREATE ride ``conn.execute``, not
        # ``executescript``; the compat master must see them both
        up = s.upper()
        if not params and up.startswith((
                "CREATE TABLE", "CREATE INDEX", "CREATE UNIQUE INDEX",
                "ALTER TABLE", "DROP TABLE", "DROP INDEX")):
            self._conn._execute_ddl(s)
            return self
        # the upsert rewrites
        out, params = self._conn._rewrite_insert(sql, params)
        if isinstance(out, tuple):
            # [1.0.0.45] the delete-then-insert twin — a table whose
            # INSERT can reach MORE THAN ONE unique arbiter (SQLite's
            # OR REPLACE replaces on ANY unique conflict; a single
            # ON CONFLICT target cannot say that). The delete rides
            # the statement's own parameter positions.
            # [1.0.0.46] ONE savepoint owns the whole pair — the OR
            # REPLACE is ONE sqlite statement and its failure must
            # undo ITSELF, not the transaction's earlier work
            del_sql, ins_sql, order = out
            try:
                def _twin(c):
                    dparams = tuple(params[i] for i in order)
                    c.execute(del_sql, dparams if dparams else None)
                    c.execute(ins_sql, params)
                self._conn._stmt(_twin, sql, cur=self._cur)
            except Exception:
                self._conn._evict_if_broken()
                raise
            self.rowcount = self._cur.rowcount
            self._ident_guard_bump()
            return self
        if out is None:
            named = isinstance(params, dict) and bool(params)
            out = _translate(sql, bool(params), named)
            if not params:
                params = None
        # [1.0.0.46] every statement rides the savepoint seam (see
        # PGWriteConnection._stmt — one failed statement undoes
        # itself; the sqlite3.Error conversion rides the same edge)
        try:
            if params is not None:
                self._conn._stmt(
                    lambda c: c.execute(out, params), sql,
                    cur=self._cur)
            else:
                self._conn._stmt(
                    lambda c: c.execute(out), sql, cur=self._cur)
        except Exception:
            self._conn._evict_if_broken()
            raise
        self.rowcount = self._cur.rowcount
        self._ident_guard_bump()
        return self

    def executemany(self, sql: str, seq):
        self._pre = None
        s = sql.strip()
        if _PRAGMA_RE.match(s):
            return self.execute(sql)
        seq = list(seq) if not isinstance(seq, (list, tuple)) else seq
        out, first = self._conn._rewrite_insert(sql, seq[0] if seq else ())
        if isinstance(out, tuple):
            # [1.0.0.45] the delete-then-insert twin, batched ROW BY
            # ROW — SQLite's OR REPLACE processes one row at a time
            # (delete its conflicts, insert it); a whole-delete-pass
            # followed by a whole-insert-pass lets a row inserted
            # earlier IN THE SAME BATCH conflict with a later one
            # (the rig proved it: `duplicate key … (a)=(k1)`)
            del_sql, ins_sql, order = out
            try:
                # [1.0.0.46] the row-by-row twin rides the chunked
                # savepoint discipline — a failing row keeps every
                # row before it and stops the batch (sqlite's own
                # executemany grain)
                i = 0
                n = len(seq)
                while i < n:
                    part = seq[i:i + 1000]
                    sp = self._conn._sp_name()
                    ctl = self._conn._pg.cursor()
                    try:
                        ctl.execute(f"SAVEPOINT {sp}")
                        for row in part:
                            dparams = tuple(row[k] for k in order)
                            self._cur.execute(
                                del_sql, dparams if dparams else None)
                            self._cur.execute(ins_sql, row)
                        ctl.execute(f"RELEASE SAVEPOINT {sp}")
                    except Exception as e:
                        try:
                            ctl.execute(
                                f"ROLLBACK TO SAVEPOINT {sp}")
                            ctl.execute(
                                f"RELEASE SAVEPOINT {sp}")
                        except Exception:
                            self._conn._recover_after_error()
                            raise
                        for row in part:
                            dparams = tuple(row[k] for k in order)
                            sp2 = self._conn._sp_name()
                            try:
                                ctl.execute(f"SAVEPOINT {sp2}")
                                self._cur.execute(
                                    del_sql,
                                    dparams if dparams else None)
                                self._cur.execute(ins_sql, row)
                                ctl.execute(
                                    f"RELEASE SAVEPOINT {sp2}")
                            except Exception as e2:
                                try:
                                    ctl.execute(
                                        f"ROLLBACK TO SAVEPOINT {sp2}")
                                    ctl.execute(
                                        f"RELEASE SAVEPOINT {sp2}")
                                except Exception:
                                    pass
                                raise _to_sqlite_error(
                                    e2, sql) from e2
                        raise _to_sqlite_error(e, sql) from e
                    finally:
                        try:
                            ctl.close()
                        except Exception:
                            pass
                    i += 1000
            except Exception:
                self._conn._evict_if_broken()
                raise
            self.rowcount = self._cur.rowcount
            self._ident_guard_bump()
            return self
        if out is None:
            out = _translate(
                sql, bool(seq), isinstance(first, dict) if seq else False)
        try:
            # [1.0.0.46] the chunked statement grain (see
            # _executemany_sqlite_grain): a mid-batch failure keeps
            # the prefix rows and stops at the offending row
            if seq:
                self._executemany_sqlite_grain(out, seq)
        except Exception:
            self._conn._evict_if_broken()
            raise
        self.rowcount = self._cur.rowcount
        self._ident_guard_bump()
        return self

    def fetchone(self):
        if self._pre is not None:
            cols, rows = self._pre
            return PGRow(cols, rows[0]) if rows else None
        row = self._cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in self._cur.description]
        return PGRow(cols, row)

    def fetchall(self):
        if self._pre is not None:
            cols, rows = self._pre
            return [PGRow(cols, r) for r in rows]
        cols = [d[0] for d in self._cur.description or []]
        return [PGRow(cols, r) for r in self._cur.fetchall()]

    def close(self):
        try:
            self._cur.close()
        except Exception:
            pass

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

    @property
    def lastrowid(self):
        """[1.0.0.48] claude 2's P3 — sqlite's own cursor surface: the
        rowid of the last inserted row. Over PostgreSQL the honest
        twin is the session's last sequence value (an identity insert
        just used it); a table without a sequence answers None
        (sqlite answers None there too — an id-less insert). No engine
        reads this today; the door exists so the next one that does
        does not silently answer AttributeError."""
        try:
            row = self._cur.execute("SELECT lastval()").fetchone()
            if row and row[0] is not None:
                return int(row[0])
        except Exception:
            pass
        return None


class PGWriteConnection:
    """The sqlite3.Connection twin the sync engines write through:
    ``executescript`` (DDL translated — CREATE TABLE/INDEX, ALTER,
    DROP; the compat ``sqlite_master`` kept current so the engines'
    own schema checks and ``PRAGMA table_info`` probes answer the
    server's tables), ``executemany``, real ``commit``/``rollback``,
    and the ``INSERT OR REPLACE``/``OR IGNORE`` rewrites (the conflict
    target read from the table's ACTUAL primary key, cached).

    One writer = one dedicated psycopg handle (never the read pool —
    a sync holds its connection for its whole run; the read pool's
    borrow-per-read discipline would starve the pages). A process-wide
    semaphore caps the concurrent writers
    (``WEBUI_DB_WRITE_POOL_SIZE``, default 8) with a wait budget —
    the same loud-ceiling contract the read pool owns.
    """

    def __init__(self, pg_conn, schema: str, url: str):
        self._pg = pg_conn
        self._schema = schema
        self._url = url
        self.row_factory = PGRow
        self._closed = False
        self._pk_cache: dict[str, list[str]] = {}
        # [1.0.0.45] the unique-arbiter cache (OR REPLACE's own book)
        self._uniq_cache: dict[str, list[tuple[str, ...]]] = {}
        # [1.0.0.46] the per-statement savepoint counter (see _stmt)
        self._sp_seq = 0
        # the identity-column cache + the pending explicit-id mark
        # (the runtime sequence repair — see _identity_col)
        self._ident_cache: dict[str, str | None] = {}
        self._ident_mark: tuple[str, str] | None = None
        self._released = False
        state = [False]

        def _release():
            if state[0]:
                return
            state[0] = True
            try:
                # [1.0.0.45] the status lives on pgconn (the Connection
                # wrapper itself has no transaction_status — the 44
                # read of the wrong attribute swallowed its own
                # AttributeError and the rollback never ran)
                if self._pg.pgconn.transaction_status != _TXN_IDLE:
                    self._pg.rollback()
            except Exception:
                pass
            try:
                self._pg.close()
            except Exception:
                pass
            _write_slot_release()
        self._release = _release
        self._finalizer = weakref.finalize(self, _release)

    # [1.0.0.48] claude 2's P3 — ``with conn:`` owns sqlite's own
    # semantics (commit on the clean exit, rollback on the raising
    # one). No engine rides it today; the door exists so the next
    # one that does does not find a missing attribute.
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.commit()
        else:
            try:
                self.rollback()
            except Exception:
                pass
        return False

    # ── the sqlite3 surface ──────────────────────────────────────────
    def execute(self, sql: str, params=()):
        # [1.0.0.47] z.ai's F2 — the CURSOR FACTORY rides the belt
        # too: PGWriteCursor's __init__ opens the psycopg cursor, and
        # a dead handle raised the RAW psycopg class right here (the
        # _stmt belt inside cur.execute never ran). The factory
        # failure answers the converted sqlite twin, the belt never
        # even opens.
        try:
            cur = PGWriteCursor(self)
        except Exception as e:
            self._evict_if_broken()
            raise _to_sqlite_error(e, sql) from e
        cur.execute(sql, params)
        return cur

    def cursor(self):
        # [1.0.0.47] the same belt on the explicit cursor() door
        try:
            return PGWriteCursor(self)
        except Exception as e:
            self._evict_if_broken()
            raise _to_sqlite_error(e) from e

    def executemany(self, sql: str, seq):
        cur = PGWriteCursor(self)
        cur.executemany(sql, seq)
        return cur

    def _sp_name(self) -> str:
        self._sp_seq = (self._sp_seq + 1) % 1_000_000
        return f"brafin_sp_{self._sp_seq}"

    def _stmt(self, fn, sql: str = "", cur=None):
        """[1.0.0.46] SQLITE'S OWN STATEMENT GRAIN UNDER POSTGRESQL —
        the z.ai/openai/deepseek converged P1 pair on 45, answered at
        the architectural source instead of per-engine handlers:

        · SAVEPOINT before EVERY writer statement, ROLLBACK TO +
          RELEASE on failure — one failed statement undoes ITSELF,
          never the transaction's earlier work (45's whole-
          transaction rollback silently discarded every pre-error
          write for any engine that catches-and-continues — openai's
          RAN repro; the engines' own per-year PARTIAL verdicts are
          built on exactly that survival).
        · a SWALLOWED failure no longer poisons the transaction
          (z.ai's P1: the heal's ``except Exception: pass`` left the
          session in InFailedSqlTransaction and the next DDL died
          with a raw psycopg class the sqlite-shaped handlers never
          caught) — ROLLBACK TO SAVEPOINT clears only the failed
          statement, the ``pass`` becomes honest.
        · the psycopg → sqlite3.Error conversion rides the same
          boundary (openai's P2: the DDL paths bypassed
          _to_sqlite_error entirely).

        ``fn`` receives the psycopg cursor and performs EXACTLY ONE
        statement (or one statement-atomic unit — the OR REPLACE
        twin's DELETE+INSERT pair is ONE sqlite statement). The old
        ``_recover_after_error`` full rollback stays as the floor
        when the savepoint machinery itself fails (a broken
        connection evicts; the engines' own rollback() keeps its
        whole-transaction grain — that is the ENGINE's choice, and
        sqlite honors it the same way)."""
        sp = self._sp_name()
        # the CONTROL cursor owns SAVEPOINT/RELEASE — a savepoint is
        # TRANSACTION-scoped, not cursor-scoped, so the statement's
        # own result set (a SELECT the caller fetches, a rowcount the
        # engines read) is never clobbered by the RELEASE command
        # status ([1.0.0.46] rig-proven: fetchone() after a same-
        # cursor RELEASE answered `the last operation didn't produce
        # records (command status: RELEASE)`)
        # [1.0.0.47] z.ai's F2 — THE CURSOR FACTORY SITS INSIDE THE
        # try NOW: a handle that died between statements raised the
        # RAW psycopg class at the factory line itself (45 converted
        # this path — 46's restructuring moved the statement inside
        # but left the factory out), and no ``except sqlite3.Error``
        # in the engines owns a psycopg.OperationalError: the sync
        # died un-owned where it used to answer its sqlite twin.
        try:
            ctl = self._pg.cursor()
            ctl.execute(f"SAVEPOINT {sp}")
            # [1.0.0.48] deepseek's P2-3 — THE STATEMENT NEVER RIDES THE
            # CONTROL CURSOR: the 47 shape ran ``fn(cur if cur is not
            # None else ctl)`` — a cur=None caller's SELECT executed on
            # the control cursor, and the RELEASE that followed answered
            # `command status: RELEASE`, discarding the result set the
            # caller was about to fetch (the exact landmine the control
            # cursor was built to avoid). A cur=None statement gets its
            # OWN cursor now; the RELEASE keeps riding ctl.
            st = cur if cur is not None else self._pg.cursor()
            r = fn(st)
            ctl.execute(f"RELEASE SAVEPOINT {sp}")
            return r
        except Exception as e:
            try:
                ctl.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                ctl.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception:
                # the machinery itself failed (dead/broken server) —
                # the whole-transaction rollback is the floor, and
                # _evict_if_broken (the cursor layer) owns the handle
                self._recover_after_error()
            if isinstance(e, (sqlite3.Error, WriteNotSupported,
                              ExternalPoolExhausted)):
                raise        # already the sqlite-shaped twin
            raise _to_sqlite_error(e, sql) from e
        finally:
            try:
                ctl.close()
            except Exception:
                pass

    def executescript(self, script: str):
        """The engines' ``ensure_schema`` door: every statement
        translated, the compat master kept current, all inside the
        open transaction (a failed script rolls back whole — the
        sqlite contract)."""
        for stmt in split_statements(script):
            s = _strip_comments(stmt).strip().rstrip(";").strip()
            if not s:
                continue
            self._execute_ddl_or_passthrough(s)
        return self

    def _execute_ddl_or_passthrough(self, s: str) -> None:
        """One split statement: DDL shapes ride the dispatcher
        (translation + compat master), everything else the plain
        translated execute."""
        up = s.upper()
        if up.startswith("PRAGMA"):
            PGWriteCursor(self).execute(s)
            return
        if up.startswith(("CREATE TABLE", "CREATE INDEX",
                          "CREATE UNIQUE INDEX", "ALTER TABLE",
                          "DROP TABLE", "DROP INDEX")):
            self._execute_ddl(s)
            return
        PGWriteCursor(self).execute(s)

    def _execute_ddl(self, s: str) -> None:
        """The ONE DDL dispatcher (both doors — executescript and the
        plain execute): translate, run, keep the compat master
        current.

        [1.0.0.45] a CREATE TABLE IF NOT EXISTS that NO-OPs on an
        existing table now HEALS it in place (the missing identity
        on a 42/43-migrated INTEGER PRIMARY KEY column; the compat
        master rebuilt from the SERVER's shape, never the incoming
        DDL's wish — z.ai's P2: the overwrite let PRAGMA table_info
        claim columns the real table never had, the b3/api
        ensure_schema skipped the ALTER it should have run, and
        every INSERT died loudly).
        [1.0.0.46] openai's P2 + z.ai's P1b: every psycopg call here
        rides the savepoint seam (``_stmt``) — a DDL failure converts
        to its sqlite3.Error twin and undoes only itself, never the
        transaction's earlier work (the 45 paths ran raw psycopg
        commands: a refused ALTER/CREATE escaped as a raw psycopg
        class the engines' handlers never caught, and the heal's
        swallowed ALTER left the transaction poisoned for the DDL
        that followed)."""
        up = s.upper()
        try:
            if up.startswith("CREATE TABLE"):
                pg_ddl = translate_create_table(s)
                m = _CREATE_TABLE_RE.match(s)
                name = next(g for g in m.group(2, 3, 4, 5)
                            if g is not None)
                t = _clean_ident(name)
                existed = False

                def _probe(cur):
                    nonlocal existed
                    cur.execute(
                        "SELECT to_regclass(%s) IS NOT NULL",
                        (f'"{self._schema}"."{t}"',))
                    existed = bool(cur.fetchone()[0])

                self._stmt(_probe, s)
                self._stmt(lambda cur: cur.execute(pg_ddl), s)
                # [1.0.0.70] THE NEGATIVE-CACHE HEAL — the table
                # EXISTS now (created or healed); the read layer's
                # missing-table short-circuit must never keep refusing
                # it after the first sync lands
                _heal_missing_table(self._schema, t)
                if existed:
                    # the no-op path must never overwrite the compat
                    # row with the engine's wish — the heal reads the
                    # SERVER's own shape
                    self._heal_table(t, s)
                else:
                    self._compat_put("table", s)
                    # a fresh identity table starts empty — the
                    # sequence is at its own start; nothing to repair
                return
            if up.startswith("CREATE UNIQUE INDEX") or up.startswith(
                    "CREATE INDEX"):
                pg_ddl = translate_create_index(s)
                self._stmt(lambda cur: cur.execute(pg_ddl), s)
                self._compat_put("index", s)
                return
            if up.startswith("ALTER TABLE"):
                self._alter_table(s)
                return
            if up.startswith("DROP TABLE"):
                self._stmt(
                    lambda cur: cur.execute(_translate(s, False)), s)
                self._compat_delete("table", s)
                return
            if up.startswith("DROP INDEX"):
                self._stmt(
                    lambda cur: cur.execute(_translate(s, False)), s)
                self._compat_delete("index", s)
                return
            raise WriteNotSupported(
                f"a camada externa não traduz este DDL ({s[:60]}…) — "
                "falha alto, nunca em silêncio")
        except (sqlite3.Error, WriteNotSupported):
            raise            # already the sqlite-shaped twin
        except Exception as e:
            raise _to_sqlite_error(e, s) from e

    def commit(self):
        self._pg.commit()
        return None

    def rollback(self):
        self._pg.rollback()
        return None

    def close(self):
        if self._finalizer.alive:
            self._finalizer()
        return None

    def create_function(self, *args, **kwargs):
        return None            # the read layer's own no-op twin

    # ── the compat sqlite_master maintenance ────────────────────────
    def _compat_put(self, kind: str, orig_sql: str) -> None:
        m = re.match(
            r'(?is)^\s*CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX)\s+'
            r'(IF\s+NOT\s+EXISTS\s+)?'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))", orig_sql)
        if not m:
            return
        name = next(g for g in m.group(2, 3, 4, 5) if g is not None)
        if kind == "index":
            tm = re.search(r"(?is)\bON\s+"
                           r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                           r"([A-Za-z_][A-Za-z0-9_]*))", orig_sql)
            tbl = (_clean_ident(next(g for g in tm.groups() if g
                                    is not None))
                   if tm else name)
        else:
            tbl = name
        # [1.0.0.46] the compat bookkeeping rides the savepoint seam
        # (openai's P2 — DDL-shaped failures never escape as raw
        # psycopg classes anymore)
        self._stmt(lambda cur: (
            cur.execute(
                'DELETE FROM sqlite_master WHERE type = %s AND name = %s',
                (kind, name)),
            cur.execute(
                "INSERT INTO sqlite_master (type, name, tbl_name, "
                "rootpage, sql) VALUES (%s, %s, %s, 0, %s)",
                (kind, name, tbl, orig_sql.strip()))))

    def _compat_delete(self, kind: str, stmt: str) -> None:
        m = re.match(
            r'(?is)^\s*DROP\s+(?:TABLE|INDEX)\s+(?:IF\s+EXISTS\s+)?'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))", stmt)
        if not m:
            return
        name = next(g for g in m.groups() if g is not None)
        self._stmt(lambda cur: cur.execute(
            "DELETE FROM sqlite_master WHERE type = %s AND name = %s",
            (kind, name)))

    def _alter_table(self, stmt: str) -> None:
        m = re.match(
            r'(?is)^\s*ALTER\s+TABLE\s+'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))\s+ADD\s+COLUMN\s+"
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))\s*"
            r"([A-Za-z_][A-Za-z0-9_]*(?:\s+[A-Za-z_][A-Za-z0-9_]*)*)"
            r"(.*)$", stmt)
        if not m:
            raise WriteNotSupported(
                f"a camada externa não traduz este ALTER TABLE "
                f"({stmt[:60]}…) — falha alto, nunca em silêncio")
        table = _clean_ident(next(g for g in m.group(1, 2, 3, 4)
                                  if g is not None))
        col = _clean_ident(next(g for g in m.group(5, 6, 7, 8)
                                if g is not None))
        decl_full = (m.group(9) or "").strip()
        decl = decl_full.split()[0] if decl_full.split() else "TEXT"
        ptype = sqlite_type_to_pg(decl)
        pg_ddl = f'ALTER TABLE "{table}" ADD COLUMN "{col}" {ptype}'
        dm = re.search(r"(?is)\bDEFAULT\s+((?:'[^']*')|(?:[A-Za-z0-9_.+-]+))",
                       decl_full)
        if dm:
            pg_ddl += f" DEFAULT {dm.group(1)}"
        # [1.0.0.46] the whole ALTER + the compat ride the savepoint
        # seam (openai's P2: DDL failures escaped the adapter)
        def _alter(cur):
            cur.execute(pg_ddl)
            # the compat master rides the column too (the engines'
            # next PRAGMA table_info diff must see it)
            cur.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' "
                "AND lower(name) = lower(%s)", (table,))
            row = cur.fetchone()
            if row and row[0]:
                ddl = str(row[0]).rstrip().rstrip(";").rstrip()
                if ddl.endswith(")"):
                    ddl = ddl[:-1].rstrip()
                    if not ddl.endswith(","):
                        ddl += ","
                    ddl += f'\n    "{col}" {decl_full or "TEXT"}\n)'
                    cur.execute(
                        "UPDATE sqlite_master SET sql = %s WHERE type = "
                        "'table' AND lower(name) = lower(%s)", (ddl, table))
        self._stmt(_alter, stmt)

    # ── the upsert rewrites ──────────────────────────────────────────
    def _arm_ident_mark_plain(self, sql: str) -> None:
        """[1.0.0.47] openai's P2-4 — the plain-INSERT arm of the
        identity guard: when the statement supplies the table's
        identity column by hand (explicit column list, or a no-list
        INSERT that binds every compat-ordered column), the mark arms
        and the cursor's own guard-bump answers it after the write —
        the same treatment the OR REPLACE/IGNORE branch owns. Never
        raises (a mark that cannot be computed simply does not arm;
        the sequence then heals on the next boot walk).
        """
        try:
            mi = re.match(
                r'(?is)^\s*INSERT\s+INTO\s+'
                r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                r"([A-Za-z_][A-Za-z0-9_]*))", sql)
            if not mi:
                self._ident_mark = None
                return
            tbl = _clean_ident(next(g for g in mi.group(1, 2, 3, 4)
                                    if g is not None))
            ident = self._identity_col(tbl)
            if not ident:
                self._ident_mark = None
                return
            body = sql[mi.end():]
            lst = re.match(r"(?is)^\s*\(([^)]*)\)\s*VALUES\b", body)
            if lst:
                cols = [_clean_ident(c.strip())
                        for c in lst.group(1).split(",") if c.strip()]
            else:
                cols = [_clean_ident(r[1])
                        for r in self._table_info(tbl)]
            self._ident_mark = (
                (tbl, ident)
                if ident.lower() in {c.lower() for c in cols}
                else None)
        except Exception:
            self._ident_mark = None

    def _rewrite_insert(self, sql: str, params
                        ) -> tuple[str | tuple | None, Any]:
        """``INSERT OR REPLACE``/``OR IGNORE`` → the PG upsert twins.
        Returns ``(None, params)`` when no rewrite applies (the
        caller falls to the plain translation); ``(sql, params)`` for
        a single-statement rewrite; ``((delete_sql, insert_sql,
        param_order), params)`` for the delete-then-insert twin a
        table with MORE THAN ONE reachable unique arbiter needs
        (SQLite's OR REPLACE replaces on ANY unique conflict — a
        single ON CONFLICT target cannot say that).

        [1.0.0.45] openai's P1: the conflict target is no longer
        blindly the primary key. The arbiter is the unique set whose
        columns the INSERT actually supplies — ``empresas`` carries
        an AUTOINCREMENT id AND ``UNIQUE (cnpj, ano)`` while the
        engines INSERT without the id: the old ``ON CONFLICT (id)``
        never fired (identity assigns fresh), the natural key raised,
        and a forced re-sync of any FRE-shaped table died. An omitted
        column can never conflict (its side is NULL, and NULLs are
        distinct in both engines). The no-column-list INSERT now
        binds by the compat DDL's column order — the SQLite grain —
        and refuses loudly when neither is known (the old silent
        plain-INSERT degrade kept the OLD row while the sync
        believed it wrote)."""
        m = re.match(
            r'(?is)^(\s*)INSERT\s+OR\s+(REPLACE|IGNORE)\s+INTO\s+'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))", sql)
        if not m:
            m2 = re.match(r'(?is)^(\s*)REPLACE\s+INTO\s+'
                          r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                          r"([A-Za-z_][A-Za-z0-9_]*))", sql)
            if not m2:
                # [1.0.0.47] openai's P2-4 — A PLAIN INSERT ARMS THE
                # GUARD TOO: the 46 comment claimed "any write that
                # supplies the identity column by hand", but this
                # early return skipped the mark for every INSERT that
                # is not OR REPLACE/OR IGNORE — a plain
                # ``INSERT INTO t (id, ...) VALUES (...)`` left the
                # sequence behind the hand-written id and the NEXT
                # id-less INSERT answered duplicate key.
                self._arm_ident_mark_plain(sql)
                return None, params
            kind = "REPLACE"
            name = next(g for g in m2.group(2, 3, 4, 5) if g is not None)
        else:
            kind = m.group(2).upper()
            name = next(g for g in m.group(3, 4, 5, 6) if g is not None)
        table = _clean_ident(name)
        body = sql[m.end():]
        has_params = (params is not None and params != ()
                      and params is not False)
        # the column list: explicit, or the compat DDL's own order
        lst_m = re.match(r"(?is)^\s*\(([^)]*)\)\s*VALUES\b", body)
        if lst_m:
            cols = [_clean_ident(c.strip())
                    for c in lst_m.group(1).split(",") if c.strip()]
            values_body = body[lst_m.end():]
        else:
            info = self._table_info(table)
            if not info:
                raise WriteNotSupported(
                    "INSERT sem lista de colunas e sem DDL compatível "
                    f'para "{table}" — a camada externa recusa (o SQLite '
                    "vincula pela ordem das colunas da tabela e a ordem "
                    "do servidor aqui não é conhecida); falha alto, "
                    "nunca em silêncio")
            cols = [_clean_ident(r[1]) for r in info]
            values_body = body
        translated = _translate(
            "INSERT INTO " + name + body, has_params,
            isinstance(params, dict))
        # [1.0.0.46] the runtime sequence repair — an INSERT that
        # supplies the table's IDENTITY column by hand leaves the
        # sequence behind it (all three reviews' P1); the cursor
        # guard-bumps it after the write lands
        try:
            _ident = self._identity_col(table)
        except Exception:
            _ident = None
        self._ident_mark = (
            (table, _ident)
            if _ident and _ident.lower() in {c.lower() for c in cols}
            else None)
        uniques = self._unique_sets(table)
        if kind == "IGNORE":
            # DO NOTHING with NO target covers every unique arbiter —
            # exactly SQLite's OR IGNORE grain
            if uniques:
                return translated + " ON CONFLICT DO NOTHING", params
            return translated, params
        # OR REPLACE — the REACHABLE arbiters (unique sets whose
        # columns the statement supplies, or whose omitted columns
        # carry a non-NULL DEFAULT — z.ai's P3 on 45: both engines
        # fill the default on the inserted row, so the omitted side
        # is NOT always NULL and a defaulted unique column CAN
        # conflict)
        cset = set(cols)
        info = self._table_info(table)
        defaults: dict[str, str] = {}
        if info:
            for r in info:
                if len(r) > 4 and r[4] not in (None, ""):
                    defaults[str(r[1]).lower()] = str(r[4])
        reachable = [u for u in uniques if set(u) <= cset]
        # defaulted arbiters: partially supplied, omitted columns all
        # carrying defaults — the delete predicate reaches them by
        # the same default value the insert will write
        defaulted_arb_cols: dict[str, str] = {}
        for u in uniques:
            if u in reachable:
                continue
            missing = [c for c in u if c not in cset]
            if not missing:
                continue
            if all(c.lower() in defaults for c in missing):
                reachable.append(u)
                defaulted_arb_cols.update(
                    {c.lower(): defaults[c.lower()] for c in missing})
        if not reachable:
            # nothing reachable can conflict — the plain INSERT is
            # the honest twin
            return translated, params
        # [1.0.0.46] openai's P2, RAN on real sqlite: OR REPLACE is
        # DELETE+INSERT — an omitted column takes its DEFAULT, never
        # the old row's value. The DO UPDATE twin preserves omitted
        # columns' old values, so it is only honest when the INSERT
        # supplies EVERY column the table carries; a partial column
        # list (and the all-arbiter shape, whose omitted columns
        # reset to their defaults) rides the delete-then-insert twin
        # below instead.
        full_cols = bool(info) and cset >= {
            str(r[1]).lower() for r in info}
        if len(reachable) == 1 and full_cols:
            arbiter = reachable[0]
            set_cols = [c for c in cols if c not in arbiter]
            if set_cols:
                return (translated
                        + " ON CONFLICT ("
                        + ", ".join(f'"{c}"' for c in arbiter)
                        + ") DO UPDATE SET "
                        + ", ".join(f'"{c}" = EXCLUDED."{c}"'
                                    for c in set_cols)), params
        if not info:
            # no compat DDL — the delete-then-insert twin needs the
            # column/VALUE walk below; refuse LOUDLY rather than
            # degrade to a shape that keeps the old row
            raise WriteNotSupported(
                "INSERT OR REPLACE parcial sem DDL compatível para "
                f'"{table}" — a camada externa recusa (o upsert '
                "preservaria colunas que o SQLite resetaria); falha "
                "alto, nunca em silêncio")
        # ≥2 reachable arbiters — SQLite's OR REPLACE needs
        # delete-conflicting-then-insert, built from the statement's
        # own parameter positions (the delete re-feeds the same rows
        # reordered to its own placeholders)
        if isinstance(params, dict):
            raise WriteNotSupported(
                "INSERT OR REPLACE com parâmetros nomeados em mais de "
                'um índice único ("' + table + '") — a camada externa '
                "recusa; falha alto, nunca em silêncio")
        vb = values_body.strip()
        vb = re.sub(r"(?is)^VALUES\s*", "", vb)   # the no-list case
        frag_m = re.match(r"(?is)^\s*\((.*)\)\s*$", vb)
        if not frag_m:
            raise WriteNotSupported(
                "INSERT OR REPLACE com cláusulas além de VALUES em "
                f'"{table}" — a camada externa recusa; falha alto')
        frags = _split_top_level(frag_m.group(1))
        if len(frags) != len(cols):
            raise WriteNotSupported(
                "INSERT OR REPLACE: a lista de colunas e a lista de "
                f'valores divergem em "{table}" — a camada externa '
                "recusa; falha alto")
        col_expr: dict[str, str] = {}
        col_pos: dict[str, int] = {}
        pos = 0
        for c, f in zip(cols, frags):
            f = f.strip()
            if f == "?":
                col_pos[c] = pos
                pos += 1
            elif "?" in f:
                raise WriteNotSupported(
                    "INSERT OR REPLACE com expressão parametrizada em "
                    f'"{table}" — a camada externa recusa; falha alto')
            else:
                col_expr[c] = _translate(f, False)
        # the delete's own parameter order: the ARBITER columns'
        # positions, predicate by predicate (expression-valued
        # columns inline their translated literal instead; a
        # DEFAULTED omitted arbiter column inlines the same default
        # the inserted row will fill — [1.0.0.46] z.ai's P3)
        del_order: list[int] = []
        conds = []
        for u in reachable:
            parts = []
            for c in u:
                if c in col_pos:
                    del_order.append(col_pos[c])
                    parts.append(f'"{c}" = %s')
                elif c in col_expr:
                    parts.append(f'"{c}" = {col_expr[c]}')
                elif c.lower() in defaulted_arb_cols:
                    parts.append(
                        f'"{c}" = '
                        + _translate(defaulted_arb_cols[c.lower()],
                                     False))
                else:
                    # unreachable by construction (reachable sets are
                    # fully supplied or fully defaulted)
                    parts.append("1 = 1")
            conds.append("(" + " AND ".join(parts) + ")")
        delete_sql = ('DELETE FROM "' + table + '" WHERE '
                      + " OR ".join(conds))
        # the plain INSERT after the delete can no longer conflict on
        # the reachable arbiters; the unreachable ones see NULLs
        return (delete_sql, translated, del_order), params

    def _identity_col(self, table: str) -> str | None:
        """[1.0.0.46] the table's identity column (pg_attribute's own
        attidentity), cached — None when the table carries none. The
        runtime half of the sequence repair: an INSERT that supplies
        the identity column by hand leaves PostgreSQL's sequence
        behind it, and the next id-less INSERT collides; the writer
        guard-bumps the sequence after every such write."""
        t = _clean_ident(table)
        if t in self._ident_cache:
            return self._ident_cache[t]
        col: str | None = None
        try:
            cur = self._pg.cursor()
            cur.execute(
                "SELECT a.attname FROM pg_attribute a "
                "WHERE a.attrelid = to_regclass(%s) "
                "AND a.attidentity IN ('a', 'd') "
                "AND NOT a.attisdropped",
                (f'"{self._schema}"."{t}"',))
            row = cur.fetchone()
            cur.close()
            if row:
                col = str(row[0])
        except Exception:
            col = None
        self._ident_cache[t] = col
        return col

    def _unique_sets(self, table: str) -> list[tuple[str, ...]]:
        """[1.0.0.45] EVERY unique arbiter the table carries (the
        primary key first, then each unique index/constraint —
        pg_index owns both), each in its constraint order. SQLite's
        OR REPLACE/OR IGNORE answer on ANY of these; the PK alone
        was never the whole answer (openai's P1)."""
        t = _clean_ident(table)
        if t in self._uniq_cache:
            return self._uniq_cache[t]
        sets: list[tuple[str, ...]] = []
        try:
            cur = self._pg.cursor()
            cur.execute(
                "SELECT i.indexrelid, i.indisprimary, "
                "i.indkey::text, a.attnum, a.attname "
                "FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid "
                "AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = to_regclass(%s) AND i.indisunique "
                "ORDER BY i.indisprimary DESC, i.indexrelid, a.attnum",
                (f'"{self._schema}"."{t}"',))
            rows = cur.fetchall()
            cur.close()
            groups: dict[int, dict[int, str]] = {}
            flags: dict[int, bool] = {}
            indkeys: dict[int, str] = {}
            for idx_id, is_pk, indkey, attnum, attname in rows:
                gid = int(idx_id)
                groups.setdefault(gid, {})[int(attnum)] = str(attname)
                flags[gid] = bool(is_pk)
                indkeys[gid] = str(indkey)
            for gid in sorted(groups, key=lambda k: (not flags[k], k)):
                order = [int(x) for x in indkeys[gid].split()]
                by_num = groups[gid]
                cols = tuple(by_num[x] for x in order if x in by_num)
                if cols:
                    sets.append(cols)
        except Exception:
            sets = []
        self._uniq_cache[t] = sets
        return sets

    def _recover_after_error(self) -> None:
        """[1.0.0.45] SQLite's contract: ONE failed statement never
        poisons the connection — PostgreSQL's aborted transaction
        answers `current transaction is aborted, commands ignored`
        for EVERYTHING after it (the user's own ITR run: the null-id
        violation armed error #2, and the whole file's freshly
        created schema rode the final rollback — the `relation
        "contas" does not exist` the pages answered afterwards).
        The poison is cleared here; the engine's own per-error
        handling keeps moving.

        [1.0.0.46] THE FLOOR, NOT THE DISCIPLINE: every statement now
        rides its own savepoint (``_stmt`` — see there), which keeps
        SQLite's REAL grain (the failed statement undoes only itself;
        the transaction's earlier work survives). This whole-
        transaction rollback remains for the machinery-failure floor
        (a dead savepoint on a broken connection) and for the
        engines' OWN ``rollback()`` calls — which match sqlite
        exactly: rollback is the ENGINE's choice there."""
        try:
            if self._pg.pgconn.transaction_status != _TXN_IDLE:
                self._pg.rollback()
        except Exception:
            pass

    def _heal_table(self, table: str, orig_sql: str) -> None:
        """[1.0.0.45] a CREATE TABLE IF NOT EXISTS that NO-OP'd on an
        existing table: (1) an INTEGER PRIMARY KEY column the server
        carries WITHOUT an identity is healed in place — the 42/43
        migrations built plain bigint PKs and the engines' INSERT
        without the id answered `null value in column "id"`; (2) the
        compat master row is rebuilt from the SERVER's own columns —
        never the incoming DDL's wish (z.ai's P2: the overwrite let
        PRAGMA table_info claim columns the real table never had,
        the b3/api ensure_schema skipped the ALTER it should have
        run, and every INSERT died loudly). Both idempotent, both
        inside the sync's own transaction.

        [1.0.0.46] BOTH HALVES RIDE THE SAVEPOINT SEAM: the identity
        ALTER's ``except: pass`` was z.ai's P1b — a swallowed PG
        failure does NOT clear the aborted transaction, so the next
        DDL died with a raw ``InFailedSqlTransaction`` no
        ``except sqlite3.Error`` ever caught. Under ``_stmt`` the
        refused ALTER rolls back ONLY itself and the pass becomes
        honest; after a SUCCESSFUL ALTER the identity sequence is
        synced to MAX(id) (all three reviews' P1 — a
        ``GENERATED BY DEFAULT`` identity never advances past an
        explicit id, and the migrated tables are FULL of them).

        [1.0.0.46] the compat rebuild keeps the server's column
        METADATA and the original CASE: notnull, defaults and the
        sqlite type spellings survive (openai's P2 — the 45 rebuild
        read column_name + data_type only, so ``numeric(18,4) NOT
        NULL DEFAULT 0`` rebuilt as a bare REAL and PRAGMA
        table_info lied); the column names prefer the EXISTING compat
        row's spelling where the server confirms them
        case-insensitively (z.ai's P2 — information_schema folds to
        the server's lowercase and a CamelCase gate read ``lastpric``
        where ``LastPric`` was the contract)."""
        cols: list[tuple[str, str, str, str, str]] = []

        def _cols(cur):
            cur.execute(
                "SELECT column_name, data_type, is_nullable, "
                "column_default, udt_name FROM "
                "information_schema.columns WHERE table_schema = %s "
                "AND table_name = %s ORDER BY ordinal_position",
                (self._schema, table))
            cols.extend((str(r[0]), str(r[1]), str(r[2]),
                         ("" if r[3] is None else str(r[3])),
                         str(r[4] or "")) for r in cur.fetchall())

        self._stmt(_cols)
        if not cols:
            return
        # 1 · the identity heal (the declared rowid alias) — under
        # its OWN savepoint belt; a version/shape that refuses the
        # ALTER clears only itself (the boot walk retries next boot)
        try:
            info = _table_info_from_ddl(_strip_comments(orig_sql))
        except Exception:
            info = []
        pk = [r for r in info if r[5]]
        # [1.0.0.46] the ONE predicate — _rowid_alias_type (openai's
        # P2): exact INTEGER only; INT/BIGINT pks never alias the
        # rowid in SQLite, so they stay plain PKs on both engines
        if len(pk) == 1 and _rowid_alias_type(pk[0][2] or ""):
            col = _clean_ident(pk[0][1])
            schema = self._schema
            try:
                def _identity(cur):
                    cur.execute(
                        "SELECT a.attidentity, t.typname FROM "
                        "pg_attribute a "
                        "JOIN pg_type t ON t.oid = a.atttypid "
                        "WHERE a.attrelid = to_regclass(%s) "
                        "AND a.attname = %s",
                        (f'"{schema}"."{table}"', col))
                    row = cur.fetchone()
                    if row and not row[0] and "int" in str(row[1]):
                        cur.execute(
                            f'ALTER TABLE "{schema}"."{table}" '
                            f'ALTER COLUMN "{col}" ADD GENERATED BY '
                            "DEFAULT AS IDENTITY")
                        # [1.0.0.46] the sequence rides the SAME
                        # statement unit — a healed identity over
                        # existing ids without setval answers a
                        # duplicate-key on the first id-less INSERT
                        _sync_identity_sequence(cur, schema, table,
                                                col)
                self._stmt(_identity)
            except Exception:
                pass    # the savepoint cleared the poison — the
                        # sync still moves; the boot walk retries
        # 2 · the compat row rebuilt from the SERVER's own columns,
        #     metadata + case preserved
        try:
            pks = self._pk_cols(table)
        except Exception:
            pks = []
        pg_to_lite = {
            "bigint": "INTEGER", "integer": "INTEGER",
            "smallint": "INTEGER", "double precision": "REAL",
            "real": "REAL", "numeric": "REAL", "text": "TEXT",
            "character varying": "TEXT", "boolean": "INTEGER",
            "date": "TEXT", "timestamp with time zone": "TEXT",
            "timestamp without time zone": "TEXT", "bytea": "BLOB"}
        # the EXISTING compat row's own claims — its CASE and its
        # sqlite type spellings win wherever the server confirms the
        # column (z.ai's P2: the folded name must never rewrite the
        # CamelCase gate the b3 readers own)
        old_info: dict[str, tuple] = {}
        try:
            # [1.0.0.47] z.ai's F1 — THE ONE-WORD FIX: the 46 shape
            # iterated ``old_info`` ITSELF (the dict being built —
            # always empty at that moment), so the healed compat row's
            # original column spelling, sqlite type declaration and
            # default expression were never loaded: the "keeps metadata
            # + case" half of the 46 claim was dead code (the pin
            # passed because its fixture quoted the CamelCase, which
            # information_schema preserves natively — the folded-server
            # landmine the fix was FOR never exercised the path).
            old_row = self._table_info(table)
            for r in (old_row or []):
                old_info[str(r[1]).lower()] = tuple(r)
        except Exception:
            old_info = {}
        identity_cols = {c.lower() for c in (pks and [pks[0]] or [])
                         if len(pk) == 1
                         and _rowid_alias_type(pk[0][2] or "")}

        def _cell(name: str, dt: str, nullable: str,
                  default: str) -> str:
            # the column's sqlite declaration, the old row's spelling
            # first (case + type text), the server's own shape second
            prev = old_info.get(name.lower())
            decl = ""
            if prev:
                decl = str(prev[2] or "")
                dv = prev[4] if len(prev) > 4 else None
            else:
                decl = pg_to_lite.get(dt.lower(), "TEXT")
                dv = None
            # the default: the old compat row's own text wins (the
                # sqlite spelling datetime('now')); a server default
                # only rides when it is a plain literal (numbers and
                # quoted strings — a nextval() or NULL::text cast is
                # PG machinery, never a sqlite default)
            if dv is None:
                d = (default or "").strip()
                if d.startswith("nextval("):
                    d = ""       # an old serial/sequence — not ours
                if d and (re.match(r"^-?\d+\.?\d*$", d)
                          or re.match(r"^'[^']*'$", d)):
                    dv = d
            if dv is None:
                dv = ""
            notnull = (nullable == "NO"
                       or (prev and len(prev) > 3 and prev[3]))
            # [1.0.0.47] THE NAME ITSELF prefers the old compat row's
            # spelling (the folded server name must never rewrite the
            # CamelCase gate the b3 readers' case-sensitive reads own
            # — the one-word F1 fix's own tail)
            emit = str(prev[1]) if prev else name
            out = f'"{emit}" {decl or "TEXT"}'
            if name.lower() not in identity_cols:
                if notnull:
                    out += " NOT NULL"
                if dv:
                    out += f" DEFAULT {dv}"
            return out

        ddl = ("CREATE TABLE " + table + " ("
               + ", ".join(_cell(c, dt, nn, df)
                           for c, dt, nn, df, _udt in cols)
               + (", PRIMARY KEY (" + ", ".join(f'"{p}"' for p in pks)
                  + ")" if pks else "")
               + ")")

        def _compat(cur):
            cur.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' "
                "AND lower(name) = lower(%s)", (table,))
            row = cur.fetchone()
            if not row or str(row[0] or "").strip() != ddl:
                cur.execute(
                    "DELETE FROM sqlite_master WHERE type = 'table' "
                    "AND lower(name) = lower(%s)", (table,))
                cur.execute(
                    "INSERT INTO sqlite_master (type, name, tbl_name, "
                    "rootpage, sql) VALUES ('table', %s, %s, 0, %s)",
                    (table, table, ddl))

        self._stmt(_compat)

    def _pk_cols(self, table: str) -> list[str]:
        """The table's ACTUAL primary key columns, in constraint order
        (``pg_index.indkey`` owns the order — ``attnum = ANY(indkey)``
        loses it), cached per table. Empty when the table has no PK —
        the no-conflict sqlite twin."""
        t = _clean_ident(table)
        if t in self._pk_cache:
            return self._pk_cache[t]
        cols: list[str] = []
        try:
            cur = self._pg.cursor()
            cur.execute(
                "SELECT i.indkey::text, a.attnum, a.attname "
                "FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid "
                "AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = to_regclass(%s) AND i.indisprimary",
                (f'"{self._schema}"."{t}"',))
            rows = cur.fetchall()
            cur.close()
            if rows:
                order = [int(x) for x in str(rows[0][0]).split()]
                by_num = {int(r[1]): str(r[2]) for r in rows}
                cols = [by_num[x] for x in order if x in by_num]
        except Exception:
            cols = []
        self._pk_cache[t] = cols
        return cols

    # ── the compat-DDL PRAGMA table_info answer (the read twin) ─────
    def _table_info(self, table: str) -> list[tuple]:
        # [1.0.0.47] z.ai's F2 — the belt owns the cursor factory too
        # (a dead handle answers the converted twin, never a raw
        # psycopg class no engine catches)
        try:
            cur = self._pg.cursor()
            cur.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'table' "
                "AND lower(name) = lower(%s) LIMIT 1", (table,))
            row = cur.fetchone()
            cur.close()
        except Exception as e:
            raise _to_sqlite_error(e) from e
        if row is None or not row[0]:
            return []
        return _table_info_from_ddl(str(row[0]))

    def _evict_if_broken(self) -> None:
        if getattr(self._pg, "closed", False) or \
                getattr(self._pg, "broken", False):
            self._finalizer.detach()
            try:
                self._pg.close()
            except Exception:
                pass
            _write_slot_release()


# psycopg.pq.TransactionStatus.IDLE == 0 (the libpq's own value;
# [1.0.0.45] the 44 comment guessed 1 — the 44 release path read
# the Connection wrapper's NONEXISTENT transaction_status attribute,
# swallowed its own AttributeError, and never ran this compare at
# all; the real attribute lives on pgconn and IDLE is 0)
_TXN_IDLE = 0


# ── the writer slot budget (the read pool's own discipline) ────────────────

_WRITE_SEM: threading.Semaphore | None = None
_WRITE_SEM_LOCK = threading.Lock()
_WRITE_SEM_CAP = 0


def _write_cap() -> int:
    import os
    try:
        return max(1, int(os.environ.get("WEBUI_DB_WRITE_POOL_SIZE", "8")))
    except (TypeError, ValueError):
        return 8


def _write_wait_s() -> float:
    import os
    try:
        return max(0.0, float(os.environ.get("WEBUI_DB_WRITE_POOL_WAIT",
                                             "120")))
    except (TypeError, ValueError):
        return 120.0


def _write_slot_acquire() -> None:
    """One writer slot — the ceiling that keeps a runaway
    ``Sincronizar tudo'' from opening one connection per chain past
    the server's budget (the read pool's own loud contract)."""
    global _WRITE_SEM, _WRITE_SEM_CAP
    with _WRITE_SEM_LOCK:
        cap = _write_cap()
        if _WRITE_SEM is None or _WRITE_SEM_CAP != cap:
            _WRITE_SEM = threading.Semaphore(cap)
            _WRITE_SEM_CAP = cap
    deadline = time.monotonic() + _write_wait_s()
    while not _WRITE_SEM.acquire(timeout=min(5.0, max(0.05,
                              deadline - time.monotonic()))):
        if time.monotonic() >= deadline:
            raise ExternalPoolExhausted(
                "o pool de ESCRITA externa está saturado "
                f"({_write_cap()} syncs simultâneos); aguarde os syncs "
                "em curso ou aumente WEBUI_DB_WRITE_POOL_SIZE no .env "
                "— docs/webui/POSTGRES.md §o orçamento de conexões")
    return None


def _write_slot_release() -> None:
    with _WRITE_SEM_LOCK:
        sem = _WRITE_SEM
    if sem is not None:
        sem.release()


def external_write_connect(url: str, path: str | Path,
                           source_name: str) -> "PGWriteConnection":
    """The sync engines' writable connection to the file's schema —
    ``catalog.connect(..., read_only=False)`` answers this when
    ``WEBUI_DB_SOURCE=external`` (and ``WEBUI_DB_WRITE`` is not
    ``file``). One dedicated psycopg handle per engine run: autocommit
    OFF (the engines' own ``commit()``/``rollback()`` drive the
    transactions the sqlite contract always had), a 15s
    ``lock_timeout`` (fail loud, never hang — the migration's own
    belt), and the write dialect translated on the fly."""
    schema = schema_for(path)
    _write_slot_acquire()
    import psycopg
    try:
        pg = psycopg.connect(url, connect_timeout=8, autocommit=False)
    except Exception as e:
        _write_slot_release()
        # [1.0.0.45] sqlite's own spelling — the engines' handlers
        # read sqlite3.Error (z.ai's P1: a read-only ROLE's
        # ``permission denied`` at the bootstrap escaped the
        # vlmo index-ensure catch and 500'd the Insiders tab)
        raise _to_sqlite_error(e) from e
    try:
        pg.execute("SET lock_timeout = '15s'")
        # [1.0.0.44] THE SCHEMA IS BORN HERE — ``SET search_path`` to a
        # NON-EXISTENT schema is not an error in PostgreSQL: object
        # creation silently falls to the next EXISTING entry (public),
        # and every unqualified DDL lands in the wrong home while
        # schema-qualified reads (to_regclass, the PK probe) find
        # nothing. One idempotent CREATE SCHEMA owns the door.
        pg.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        pg.execute(f'SET search_path TO "{schema}", public')
        # [1.0.0.44] the compat master ALWAYS exists on a writer — a
        # fresh server (never migrated) sees the engines' first
        # ``SELECT … FROM sqlite_master`` schema probe BEFORE any DDL
        # would have created it. Idempotent, one catalog row.
        pg.execute(
            'CREATE TABLE IF NOT EXISTS "sqlite_master" '
            "(type text, name text, tbl_name text, rootpage bigint, "
            "sql text)")
        # [1.0.0.46] THE BOOTSTRAP COMMITS ITSELF — z.ai's P1a, RAN
        # over a real server: PostgreSQL's SET is TRANSACTIONAL, and
        # 44/45 rode these three statements on the sync's own first
        # commit. The first error-driven rollback (45's recovery, any
        # engine's except → rollback) then reverted search_path and
        # un-created the schema: every later unqualified statement
        # answered `no such table` over tables the connection itself
        # had written (migrated servers), or — on PG ≤ 14 — the whole
        # sync silently landed in PUBLIC, believed healthy, and no
        # read ever saw it. One commit right here: SET persists for
        # the session, the schema and the compat master are durable,
        # and every later rollback (45's recovery, the engines' own
        # handlers) is harmless to the bootstrap.
        pg.commit()
    except Exception as e:
        try:
            pg.close()
        except Exception:
            pass
        _write_slot_release()
        raise _to_sqlite_error(e) from e
    return PGWriteConnection(pg, schema, url)


def close_external_writers() -> None:
    """Test teardown door (the read pools' own twin): future writers
    start from a fresh semaphore budget."""
    global _WRITE_SEM
    with _WRITE_SEM_LOCK:
        _WRITE_SEM = None


# re-exported for the pins: the translation is its own contract
__all__ = ["PGConnection", "PGCursor", "PGRow", "WriteNotSupported",
           "ExternalPoolExhausted", "external_connect",
           "close_external_pools", "schema_for",
           "external_import_state", "_translate", "sqlite3",
           "PGWriteConnection", "PGWriteCursor",
           "external_write_connect", "close_external_writers",
           "translate_create_table", "translate_create_index",
           "split_statements", "sqlite_type_to_pg", "_clean_ident",
           "_to_sqlite_error"]

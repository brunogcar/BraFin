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
from typing import Any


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
            # a newline inside the block keeps its own boundary (a
            # statement split mid-block would otherwise fuse two
            # keywords); the comment itself collapses to a space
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
    def _rewrite_group_concat(s: str) -> str:
        idx = 0
        while True:
            m = re.search(r"\bgroup_concat\s*\(", s[idx:], re.I)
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
            parts = _split_top_level(inner)
            distinct = ""
            first = parts[0].strip()
            dm = re.match(r"(?i)^DISTINCT\s+(.+)$", first)
            if dm:
                distinct = "DISTINCT "
                parts[0] = dm.group(1)
            sep = (parts[1].strip() if len(parts) > 1
                   else "','")
            repl = (f"string_agg({distinct}({parts[0].strip()})"
                    f"::text, {sep})")
            s = s[:start] + repl + s[i:]
            idx = start + len(repl)

    out = _rewrite_group_concat(out)

    def _rewrite_julianday(s: str) -> str:
        idx = 0
        while True:
            m = re.search(r"\bjulianday\s*\(", s[idx:], re.I)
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
            inner = s[expr_start:i - 1].strip()
            if inner.lower() in ("'now'", "'now','localtime'"):
                # the bare-now twin (latent — no shipped call site):
                # SQLite's julianday('now') is UTC; the 'J' format is
                # the same Julian day number PostgreSQL counts
                repl = ("to_char((now() AT TIME ZONE "
                        "'America/Sao_Paulo')::date, 'J')::numeric")
            else:
                repl = (
                    "CASE WHEN (" + inner + ")"
                    " ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'"
                    " THEN to_char((" + inner + ")::date, 'J')"
                    "::numeric ELSE NULL END")
            s = s[:start] + repl + s[i:]
            idx = start + len(repl)

    out = _rewrite_julianday(out)

    def _rewrite_date_expr(s: str) -> str:
        # date(<expr>, '±N unit') — the NON-'now' first argument (the
        # 'now' shapes above already rewrote theirs; anything still
        # carrying a modifier here rides a column/subquery argument).
        # days → date ± integer (PostgreSQL's own fast path); months/
        # years/hours → interval arithmetic, hours landing back on a
        # ::date truncation (SQLite's own grain: the modifier
        # arithmetic happens, THEN the date() truncates).
        idx = 0
        while True:
            m = re.search(r"\bdate\s*\(", s[idx:], re.I)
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
            parts = _split_top_level(inner)
            if len(parts) != 2:
                idx = start + 4        # a plain date(X): PG's own cast
                continue               # function answers it natively
            arg = parts[0].strip()
            if arg.lower() == "'now'":
                idx = start + 5        # the 'now' family already rode
                continue               # its own passes above
            mod = re.match(
                r"^\s*'([+-]?\d+)\s+(days?|months?|years?|hours?)'"
                r"\s*$", parts[1], re.I)
            if not mod:
                idx = start + 5        # unknown modifier: left for
                continue               # the loud PostgreSQL error
            n = int(mod.group(1))
            sign = "+" if n >= 0 else "-"
            unit = mod.group(2).lower().rstrip("s")
            # SQLite's date() answers TEXT (ISO 'YYYY-MM-DD') — the
            # migrated columns are text, so the twin must land on the
            # SAME type or the WHERE refdate >= … comparison dies on
            # PostgreSQL's text-vs-date operator refusal (to_char
            # round-trips the arithmetic back to ISO text)
            if unit == "day":
                repl = (f"to_char((({arg})::date {sign} {abs(n)}), "
                        f"'YYYY-MM-DD')")
            elif unit == "hour":
                repl = (f"to_char((((({arg})::timestamp {sign} "
                        f"interval '{abs(n)} hours')::date), "
                        f"'YYYY-MM-DD')")
            else:
                repl = (f"to_char((({arg})::date {sign} "
                        f"interval '{abs(n)} {unit}s'), "
                        f"'YYYY-MM-DD')")
            s = s[:start] + repl + s[i:]
            idx = start + len(repl)

    out = _rewrite_date_expr(out)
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
    fetchall/rowcount + the context-manager shape)."""

    def __init__(self, conn):
        self._conn = conn
        self._cur = conn._pg.cursor()
        self.rowcount = -1
        # the PRAGMA table_info answer rides here (the compat-DDL
        # walk — no PostgreSQL statement ever runs for it)
        self._pre: tuple[list[str], list[tuple]] | None = None
        # [1.0.0.44] the sqlite-spelled column names (see execute)
        self._names: list[str] | None = None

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
        row = self._cur.fetchone()
        if row is None:
            return None
        return PGRow(self._cols(), row)

    def fetchall(self):
        if self._pre is not None:
            cols, rows = self._pre_rows()
            return [PGRow(cols, r) for r in rows]
        cols = self._cols()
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
    literals, ``--`` comments and quoted identifiers ride untouched
    (the engines' SCHEMA_SQL constants carry comments and semicolons
    inside CHECK/length expressions)."""
    out: list[str] = []
    buf: list[str] = []
    i, n = 0, len(script)
    in_str = in_comment = in_dq = False
    while i < n:
        ch = script[i]
        if in_comment:
            buf.append(ch)
            if ch == "\n":
                in_comment = False
            i += 1
            continue
        if not in_str and not in_dq and ch == "-" and i + 1 < n \
                and script[i + 1] == "-":
            in_comment = True
            buf.append(ch)
            i += 1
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
            if tok.lower() == "primary" or rest.lower().startswith(
                    "primary"):
                pm = re.match(r"(?is)^PRIMARY\s+KEY\s*\((.*)\)", rest)
                if pm:
                    pks = [_clean_ident(c.strip())
                           for c in pm.group(1).split(",")]
                    pk_cols.extend(pks)
                    table_defs.append(
                        "PRIMARY KEY (" + ", ".join(
                            f'"{c}"' for c in pks) + ")")
                    continue
            if tok.lower() == "unique" or rest.lower().startswith(
                    "unique"):
                um = re.match(r"(?is)^UNIQUE\s*\((.*)\)", rest)
                if um:
                    uqs = [_clean_ident(c.strip())
                           for c in um.group(1).split(",")]
                    table_defs.append(
                        "UNIQUE (" + ", ".join(f'"{c}"' for c in uqs)
                        + ")")
                    continue
            if tok.lower() == "check" or rest.lower().startswith("check"):
                cm = re.match(r"(?is)^CHECK\s*(\(.*\))\s*$", rest)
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
        pieces: list[str] = [f'"{col}"', ptype]
        if autoinc:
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
        dm = re.search(
            r"(?is)\bDEFAULT\s+((?:\([^\n]*\))|(?:'[^']*')"
            r"|(?:[A-Za-z0-9_.+-]+))", tl)
        if dm:
            dval = dm.group(1)
            dval = _translate(dval, has_params=False)   # datetime('now')
            pieces.append(f"DEFAULT {dval}")
        col_defs.append(" ".join(pieces))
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
        if out is None:
            named = isinstance(params, dict) and bool(params)
            out = _translate(sql, bool(params), named)
            if not params:
                params = None
        try:
            self._cur.execute(out, params) if params is not None \
                else self._cur.execute(out)
        except Exception:
            self._conn._evict_if_broken()
            raise
        self.rowcount = self._cur.rowcount
        return self

    def executemany(self, sql: str, seq):
        self._pre = None
        s = sql.strip()
        if _PRAGMA_RE.match(s):
            return self.execute(sql)
        seq = list(seq) if not isinstance(seq, (list, tuple)) else seq
        out, first = self._conn._rewrite_insert(sql, seq[0] if seq else ())
        if out is None:
            out = _translate(
                sql, bool(seq), isinstance(first, dict) if seq else False)
        try:
            self._cur.executemany(out, seq) if seq else None
        except Exception:
            self._conn._evict_if_broken()
            raise
        self.rowcount = self._cur.rowcount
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
        self._released = False
        state = [False]

        def _release():
            if state[0]:
                return
            state[0] = True
            try:
                if self._pg.transaction_status not in (
                        _TXN_IDLE,):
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

    # ── the sqlite3 surface ──────────────────────────────────────────
    def execute(self, sql: str, params=()):
        cur = PGWriteCursor(self)
        cur.execute(sql, params)
        return cur

    def cursor(self):
        return PGWriteCursor(self)

    def executemany(self, sql: str, seq):
        cur = PGWriteCursor(self)
        cur.executemany(sql, seq)
        return cur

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
        current."""
        up = s.upper()
        if up.startswith("CREATE TABLE"):
            pg_ddl = translate_create_table(s)
            cur = self._pg.cursor()
            cur.execute(pg_ddl)
            cur.close()
            self._compat_put("table", s)
            return
        if up.startswith("CREATE UNIQUE INDEX") or up.startswith(
                "CREATE INDEX"):
            pg_ddl = translate_create_index(s)
            cur = self._pg.cursor()
            cur.execute(pg_ddl)
            cur.close()
            self._compat_put("index", s)
            return
        if up.startswith("ALTER TABLE"):
            self._alter_table(s)
            return
        if up.startswith("DROP TABLE"):
            cur = self._pg.cursor()
            cur.execute(_translate(s, False))
            cur.close()
            self._compat_delete("table", s)
            return
        if up.startswith("DROP INDEX"):
            cur = self._pg.cursor()
            cur.execute(_translate(s, False))
            cur.close()
            self._compat_delete("index", s)
            return
        raise WriteNotSupported(
            f"a camada externa não traduz este DDL ({s[:60]}…) — "
            "falha alto, nunca em silêncio")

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
        cur = self._pg.cursor()
        cur.execute(
            'DELETE FROM sqlite_master WHERE type = %s AND name = %s',
            (kind, name))
        cur.execute(
            "INSERT INTO sqlite_master (type, name, tbl_name, "
            "rootpage, sql) VALUES (%s, %s, %s, 0, %s)",
            (kind, name, tbl, orig_sql.strip()))
        cur.close()

    def _compat_delete(self, kind: str, stmt: str) -> None:
        m = re.match(
            r'(?is)^\s*DROP\s+(?:TABLE|INDEX)\s+(?:IF\s+EXISTS\s+)?'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))", stmt)
        if not m:
            return
        name = next(g for g in m.groups() if g is not None)
        cur = self._pg.cursor()
        cur.execute(
            "DELETE FROM sqlite_master WHERE type = %s AND name = %s",
            (kind, name))
        cur.close()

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
        cur = self._pg.cursor()
        cur.execute(pg_ddl)
        cur.close()
        # the compat master rides the column too (the engines' next
        # PRAGMA table_info diff must see it)
        cur = self._pg.cursor()
        cur.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' "
            "AND lower(name) = lower(%s)", (table,))
        row = cur.fetchone()
        cur.close()
        if row and row[0]:
            ddl = str(row[0]).rstrip().rstrip(";").rstrip()
            if ddl.endswith(")"):
                ddl = ddl[:-1].rstrip()
                if not ddl.endswith(","):
                    ddl += ","
                ddl += f'\n    "{col}" {decl_full or "TEXT"}\n)'
                cur = self._pg.cursor()
                cur.execute(
                    "UPDATE sqlite_master SET sql = %s WHERE type = "
                    "'table' AND lower(name) = lower(%s)", (ddl, table))
                cur.close()

    # ── the upsert rewrites ──────────────────────────────────────────
    def _rewrite_insert(self, sql: str, params) -> tuple[str | None, Any]:
        """``INSERT OR REPLACE``/``OR IGNORE`` → the PG upsert twins.
        Returns (None, params) when no rewrite applies (the caller
        falls to the plain translation). The conflict target is the
        table's ACTUAL primary key (pg_index — the one PG will
        enforce), cached per table."""
        m = re.match(
            r'(?is)^(\s*)INSERT\s+OR\s+(REPLACE|IGNORE)\s+INTO\s+'
            r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
            r"([A-Za-z_][A-Za-z0-9_]*))", sql)
        if not m:
            m2 = re.match(r'(?is)^(\s*)REPLACE\s+INTO\s+'
                          r'(?:"([^"]+)"|\[([^\]]+)\]|`([^`]+)`|'
                          r"([A-Za-z_][A-Za-z0-9_]*))", sql)
            if not m2:
                return None, params
            lead = m2.group(1)
            kind = "REPLACE"
            name = next(g for g in m2.group(2, 3, 4, 5) if g is not None)
        else:
            lead = m.group(1)
            kind = m.group(2).upper()
            name = next(g for g in m.group(3, 4, 5, 6) if g is not None)
        table = _clean_ident(name)
        body = sql[m.end():]
        has_params = (params is not None and params != ()
                      and params is not False)
        translated = _translate(
            "INSERT INTO " + name + body, has_params,
            isinstance(params, dict))
        if kind == "IGNORE":
            return translated + " ON CONFLICT DO NOTHING", params
        pk = self._pk_cols(table)
        if not pk:
            # no primary key: OR REPLACE never conflicts in sqlite
            # either — the plain INSERT is the honest twin
            return translated, params
        # the SET list: every INSERT column except the PK's own
        cols_m = re.search(r"(?is)INTO\s+[\"'`\[]?[A-Za-z_][A-Za-z0-9_]*"
                           r"[\"'`\]]?\s*\(([^)]*)\)", translated)
        set_cols: list[str] = []
        if cols_m:
            for c in cols_m.group(1).split(","):
                cc = _clean_ident(c.strip().split()[-1] if " " in
                                   c.strip() else c.strip())
                if cc and cc not in pk:
                    set_cols.append(f'"{cc}" = EXCLUDED."{cc}"')
        if not set_cols:
            # all-PK insert: OR REPLACE ≡ do nothing on conflict
            return translated + " ON CONFLICT DO NOTHING", params
        return (translated
                + " ON CONFLICT (" + ", ".join(f'"{p}"' for p in pk)
                + ") DO UPDATE SET " + ", ".join(set_cols)), params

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
        cur = self._pg.cursor()
        cur.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' "
            "AND lower(name) = lower(%s) LIMIT 1", (table,))
        row = cur.fetchone()
        cur.close()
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


# psycopg.pq.TransactionStatus.IDLE == 1 (the IntEnum's own value —
# the numeric compare keeps the release path import-light)
_TXN_IDLE = 1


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
    except Exception:
        _write_slot_release()
        raise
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
        # would have created it. Idempotent, one catalog row, rides
        # the sync's own first commit.
        pg.execute(
            'CREATE TABLE IF NOT EXISTS "sqlite_master" '
            "(type text, name text, tbl_name text, rootpage bigint, "
            "sql text)")
    except Exception:
        try:
            pg.close()
        except Exception:
            pass
        _write_slot_release()
        raise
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
           "split_statements", "sqlite_type_to_pg", "_clean_ident"]

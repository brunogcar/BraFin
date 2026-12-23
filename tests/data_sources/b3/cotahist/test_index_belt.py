"""tests/data_sources/b3/cotahist/test_index_belt.py — [1.0.0.26] THE
INDEX BELT's own suite (the 1.0.0.25 column-aware belt shipped without
pins; the 1.0.0.26 round adds them + the two hardenings the reviews
asked for):

  · COLUMN-AWARE — a partial/legacy cotahist (regtype present,
    symbol absent) skips only the symbol-dependent indexes and never
    aborts the sibling belt (the 1.0.0.24 reproduced
    OperationalError, pinned so it can never return);
  · THE ACTIONABLE AVISO (z.ai's P2) — the skip line names the
    MANUAL repair ("apague database/b3/cotahist.db"), never the
    1.0.0.25 wording that promised a repair no code path performs
    ("o sync recria a tabela completa" — ensure_schema only recreates
    when `regtype` itself is absent, exactly the shape that trips
    the belt);
  · EXPRESSION/PARTIAL TOLERANCE (deepseek's P3) — an expression
    index chunk (lower(symbol)) is not column-checked against PRAGMA
    table_info; SQLite itself judges it, and a failure answers the
    same loud skip (never a belt abort);
  · THE QUOTE-AWARE SPLIT (deepseek's P3) — a ';' inside a string
    literal (a partial index's WHERE tail) no longer cuts a statement
    in half.

Run:  python -m pytest tests/data_sources/b3/cotahist/test_index_belt.py -q
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from data_sources.b3.cotahist.catalog import (  # noqa: E402
    COTAHIST_INDEX_SQL,
    DERIVATIVES_INDEX_SQL,
    _run_index_belt,
    ensure_indexes,
)


def _conn(tables_sql: str) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(tables_sql)
    return conn


# ── 1. the full shape builds everything ─────────────────────────────────────

def test_the_full_shape_builds_every_index():
    conn = _conn(
        "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, symbol TEXT,"
        " isin TEXT, market_type INTEGER, bdi_code INTEGER)")
    built = _run_index_belt(conn, "cotahist", COTAHIST_INDEX_SQL,
                            "cotahist")
    assert set(built) == {"idx_cotahist_symbol", "idx_cotahist_refdate",
                          "idx_cotahist_isin",
                          "idx_cotahist_symbol_date",
                          "idx_cotahist_mt_bdi_date"}
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    assert "idx_cotahist_mt_bdi_date" in names


# ── 2. the partial shape skips only what it cannot build ───────────────────

def test_the_partial_shape_skips_only_its_missing_columns(capsys):
    """[1.0.0.25's behavior, now pinned] a regtype-present/symbol-
    absent table builds refdate + isin + the composite (none needs
    symbol), skips the symbol ones, and NEVER aborts the sibling
    derivatives belt (the 1.0.0.24 reproduced crash)."""
    conn = _conn(
        "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, isin TEXT,"
        " market_type INTEGER, bdi_code INTEGER);"
        "CREATE TABLE cotahist_derivatives (symbol TEXT, refdate TEXT,"
        " underlying TEXT, maturity TEXT, derivative_type TEXT)")
    built = _run_index_belt(conn, "cotahist", COTAHIST_INDEX_SQL,
                            "cotahist")
    assert set(built) == {"idx_cotahist_refdate", "idx_cotahist_isin",
                          "idx_cotahist_mt_bdi_date"}
    # the sibling belt runs free — the 1.0.0.24 abort can't return
    built2 = _run_index_belt(conn, "cotahist_derivatives",
                             DERIVATIVES_INDEX_SQL,
                             "cotahist_derivatives")
    assert len(built2) == 6
    err = capsys.readouterr().err
    assert "idx_cotahist_symbol" in err
    # [1.0.0.26] the AVISO names the MANUAL repair (z.ai's P2) —
    # never the 1.0.0.25 promise of a repair no code path performs
    assert "apague database/b3/cotahist.db" in err
    assert "recria a tabela completa" not in err


# ── 3. the missing-column leg never touches the composite's comments ───────

def test_a_comment_only_fragment_never_runs():
    """The composite's rationale block rides the script as `--` lines
    — a fragment with no CREATE INDEX is skipped silently (never a
    syntax error, never an index)."""
    conn = _conn(
        "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, symbol TEXT,"
        " isin TEXT, market_type INTEGER, bdi_code INTEGER)")
    built = _run_index_belt(
        conn, "cotahist",
        "-- only a rationale comment\n"
        "-- second line\n",
        "cotahist")
    assert built == []


# ── 4. expression tolerance (deepseek's P3) ────────────────────────────────

def test_an_expression_index_rides_and_a_failure_skips_loudly(capsys):
    """An expression chunk (``lower(symbol)``) is not column-checked
    against PRAGMA table_info: on a table that OWNS the inner column
    it builds; on a table that does not, SQLite's own failure answers
    the loud skip and the belt continues (never an abort)."""
    # the healthy shape — the expression builds
    conn = _conn("CREATE TABLE t (symbol TEXT)")
    built = _run_index_belt(
        conn, "t",
        "CREATE INDEX IF NOT EXISTS ix_expr ON t(lower(symbol));",
        "cotahist")
    assert built == ["ix_expr"]
    # the broken shape — the expression fails, the belt survives and
    # the NEXT statement still builds
    conn2 = _conn("CREATE TABLE t (refdate TEXT)")
    built2 = _run_index_belt(
        conn2, "t",
        "CREATE INDEX IF NOT EXISTS ix_expr ON t(lower(symbol));\n"
        "CREATE INDEX IF NOT EXISTS ix_ok ON t(refdate);",
        "cotahist")
    assert built2 == ["ix_ok"]
    err = capsys.readouterr().err
    assert "ix_expr" in err and "falhou" in err


# ── 5. the quote-aware split (deepseek's P3) ───────────────────────────────

def test_a_semicolon_inside_a_literal_does_not_cut_the_statement():
    """A partial index whose WHERE carries a ';' inside a string
    literal stays ONE statement — the old ``split(";")`` cut it in
    half and the fragment silently never ran."""
    conn = _conn("CREATE TABLE t (symbol TEXT, status TEXT)")
    built = _run_index_belt(
        conn, "t",
        "CREATE INDEX IF NOT EXISTS ix_partial ON t(symbol)"
        " WHERE status = 'a;b';",
        "cotahist")
    assert built == ["ix_partial"]
    # and the literal survives into the built statement's WHERE tail
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='ix_partial'"
    ).fetchone()[0]
    assert "'a;b'" in sql


# ── 6. ensure_indexes is table-presence defensive ──────────────────────────

def test_ensure_indexes_only_touches_tables_that_exist():
    conn = _conn(
        "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, symbol TEXT,"
        " isin TEXT, market_type INTEGER, bdi_code INTEGER)")
    ensure_indexes(conn)      # no derivatives table — must not raise
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    assert "idx_cotahist_symbol" in names
    assert not any(n.startswith("idx_deriv") for n in names)


# ── 7. [1.0.0.27] the comment-aware split (z.ai's P2-2 + deepseek's
#    P3-1 on the 1.0.0.26 round) ─────────────────────────────────────────────

def test_an_apostrophe_inside_a_comment_never_disables_the_belt():
    """[1.0.0.27] z.ai's reproduced regression: the 1.0.0.26
    quote-aware scanner was BLIND to `--` comments, and this repo's
    comment house-style is apostrophe-dense ("the belt's own
    rationale") — the apostrophe opened quote-mode, every statement
    after the comment merged into ONE fragment, conn.execute raised
    "You can only execute one statement at a time", and BOTH indexes
    were skipped. The old pre-1.0.0.26 ``split(";")`` handled
    apostrophe-comments fine; the 1.0.026 turn had regressed it.
    The scanner knows comments now — the belt builds everything."""
    conn = _conn("CREATE TABLE t (a TEXT, b TEXT)")
    built = _run_index_belt(
        conn, "t",
        "-- the belt's own rationale\n"
        "CREATE INDEX IF NOT EXISTS ix_one ON t(a);\n"
        "-- B3's own convention\n"
        "CREATE INDEX IF NOT EXISTS ix_two ON t(b);",
        "cotahist")
    assert set(built) == {"ix_one", "ix_two"}


def test_a_semicolon_inside_a_comment_never_cuts_a_statement():
    """[1.0.0.27] the sibling shape (deepseek's P3-1): a `;` inside a
    `--` comment used to split mid-comment, the fragment after it no
    longer STARTED with CREATE, the regex missed, and the index was
    skipped SILENTLY. Block comments ride the same fence."""
    conn = _conn("CREATE TABLE t (a TEXT, b TEXT)")
    built = _run_index_belt(
        conn, "t",
        "-- a comment with ; a semicolon\n"
        "CREATE INDEX IF NOT EXISTS ix_one ON t(a);\n"
        "/* block ; comment */\n"
        "CREATE INDEX IF NOT EXISTS ix_two ON t(b);",
        "cotahist")
    assert set(built) == {"ix_one", "ix_two"}


def test_the_live_belt_sql_survives_its_own_comments():
    """The two shipped SQL constants themselves — the composite's own
    rationale block carries `--` lines between statements; the split
    must answer every CREATE INDEX the constants own (no comment
    shape in today's scripts may silently disable a sibling)."""
    from data_sources.b3.cotahist.catalog import (
        COTAHIST_INDEX_SQL as _C, DERIVATIVES_INDEX_SQL as _D)
    import re as _re
    for sql, tbl, expect in ((_C, "cotahist", 5),
                             (_D, "cotahist_derivatives", 6)):
        wanted = set(_re.findall(
            r"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+(\w+)", sql,
            _re.IGNORECASE))
        assert len(wanted) == expect
        conn = _conn(
            "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, "
            "symbol TEXT, isin TEXT, market_type INTEGER, "
            "bdi_code INTEGER); "
            "CREATE TABLE cotahist_derivatives (regtype TEXT, "
            "refdate TEXT, symbol TEXT, underlying TEXT, maturity TEXT, "
            "derivative_type TEXT)")
        built = _run_index_belt(conn, tbl, sql, tbl)
        assert set(built) == wanted, sql[:40]


def test_index_belt_names_is_derived_from_the_sql_constants():
    """[1.0.0.27] THE PRE-PRINT'S OWN SET (z.ai's P3-3 + openai's
    P3-5): run.py's boot pre-print used to hand-copy the five
    idx_cotahist_* names and MISS the six idx_deriv_* ones. The
    exported INDEX_BELT_NAMES is derived from the two SQL constants —
    both families, always in agreement, a seventh index can never
    miss the pre-print again."""
    from data_sources.b3.cotahist.catalog import INDEX_BELT_NAMES
    assert len(INDEX_BELT_NAMES) == 11
    assert {n for n in INDEX_BELT_NAMES if n.startswith("idx_cotahist")} == {
        "idx_cotahist_symbol", "idx_cotahist_refdate",
        "idx_cotahist_isin", "idx_cotahist_symbol_date",
        "idx_cotahist_mt_bdi_date"}
    assert len(
        {n for n in INDEX_BELT_NAMES if n.startswith("idx_deriv")}) == 6


def test_an_inline_block_comment_leaves_whitespace_behind():
    """[1.0.0.28] openai's P3-2 on the 1.0.0.27 round: a block comment
    SEPARATING TOKENS (``CREATE/* c */INDEX``) used to leave NOTHING
    behind — the merged ``CREATEINDEX`` failed the belt's CREATE INDEX
    regex and the index was SILENTLY skipped (the 1.0.0.27 tests only
    covered comments on their own line). The scanner leaves the
    comment's newlines (error line numbers keep their shape), or a
    single space — the token boundary survives either way."""
    from data_sources.b3.cotahist.catalog import _split_sql_statements
    stmts = _split_sql_statements(
        "CREATE/* inline */INDEX IF NOT EXISTS ix_inline ON t(a);\n"
        "CREATE INDEX IF NOT EXISTS ix_after ON t(b);")
    assert len(stmts) == 2, stmts
    assert "CREATEINDEX" not in "".join(stmts)
    conn = _conn("CREATE TABLE t (a TEXT, b TEXT)")
    built = _run_index_belt(
        conn, "t",
        "CREATE/* inline */INDEX IF NOT EXISTS ix_inline ON t(a);\n"
        "CREATE INDEX IF NOT EXISTS ix_after ON t(b);",
        "cotahist")
    assert set(built) == {"ix_inline", "ix_after"}
    # a MULTI-LINE block comment keeps its newline count (the belt's
    # one-at-a-time execute error lines stay honest) — the comment sits
    # BETWEEN statements, so its newlines ride the NEXT fragment's head
    stmts = _split_sql_statements(
        "CREATE INDEX IF NOT EXISTS ix_a ON t(a); /* multi\nline */\n"
        "CREATE INDEX IF NOT EXISTS ix_b ON t(b);")
    assert len(stmts) == 2 and "\n" in stmts[1], stmts


def test_the_boot_pre_print_is_table_aware(capsys):
    """[1.0.0.28] openai's P3-1 on the 1.0.0.27 round: the boot
    pre-print compared the WHOLE 11-name belt against a db that may
    carry only ONE of the two tables — a fully-indexed cotahist with
    NO cotahist_derivatives table answered "always missing the six
    idx_deriv_*" and printed the one-time building line on EVERY
    boot. The expected set is now the union of exactly the belts
    whose tables exist (INDEX_BELT_BY_TABLE): this db says nothing at
    boot, while a db missing a real index still pre-announces it."""
    conn = _conn(
        "CREATE TABLE cotahist (regtype TEXT, refdate TEXT, symbol TEXT,"
        " isin TEXT, market_type INTEGER, bdi_code INTEGER)")
    _run_index_belt(conn, "cotahist", COTAHIST_INDEX_SQL, "cotahist")
    capsys.readouterr()                       # flush the build lines
    import run as _run                        # the hook lives at run.py
    hook = _run._index_post_hooks()["cotahist.db"]
    hook(conn)                                # cotahist-only, all built
    err = capsys.readouterr().err
    assert "building cotahist.db indexes" not in err, err
    # the honest leg: drop ONE index and the pre-print fires again
    conn.execute("DROP INDEX idx_cotahist_mt_bdi_date")
    hook(conn)
    err = capsys.readouterr().err
    assert "building cotahist.db indexes" in err, err
    assert "cotahist.db indexes built: idx_cotahist_mt_bdi_date" in err

"""data_sources/cvm/vlmo/query_engine.py -- Query insider trading movements.

Query modes:
  query(company=...)     -- recent insider transactions for a company
  query(company=..., by_role=True) -- grouped by role (director, officer, etc.)
  query(company=..., summary=True) -- net buy/sell summary per month
  purchases_window(company=..., since_iso=...) -- [v2.2.2.1] the Painel
      insider card's own windowed read (the compra records in the last
      N days, deduped, no delivery join — the dedicated shape the 🏢
      card builds its weekly clusters from).

[v2.2.2.1] THE PERF CONTRACT (the user's report: the 🏢 Registros de
compra widget HANGS the whole Painel past the 45s abort on a real
full-history db): every WHERE term here filters the CNPJ through the
REPLACE normalization, which defeated EVERY index the schema carried —
query() degenerated into a full-table correlated anti-join (and the
delivery join re-scanned its materialized subquery per outer row),
measured in MINUTES per call at real scale (300k rows: >300s in the
round's synthetic benchmark). Two fixes, both riding expression
indexes TEXTUALLY IDENTICAL to the WHERE terms (SQLite matches an
expression index only on the same shape — see catalog.SCHEMA_SQL):
  1. _ensure_query_indexes() — an existing db gains the indexes on
     the first read after this round (one writable connection, once
     per process, never creating the db, never raising);
  2. _query_history's delivery join is a CORRELATED MIN subquery now
     (an index seek per movement row — the old materialized-scan
     LEFT JOIN was the O(outer × groups) half of the hang even WITH
     the indexes).
"""

from __future__ import annotations

from typing import Any

from data_sources.cvm._db import cnpj_digits, cnpj_norm_sql
from data_sources.cvm._bridge import _resolve_via_bridge, _auto_sync_bridge
from data_sources.cvm._db import connect_vlmo

import threading

# [v2.2.2.1] The ONE CNPJ normalization expression — the exact textual
# shape the catalog's expression indexes carry (any drift between the
# two silently costs the whole perf contract, so there is ONE home
# both read from... well, one literal here and its twin in the SCHEMA —
# the round's tests pin the two together).
# [v2.2.2.5] THE ONE HOME — the expression lives in _db.cnpj_norm_sql
# (the review's centralization ask: the index-vs-WHERE textual parity
# is load-bearing, and two private copies + ten inline .replace chains
# were one drift away from killing the index seek). The module-level
# name stays as the alias the tests pin.
_CNPJ_NORM = cnpj_norm_sql()


# [1.0.0.0] THE BRASÍLIA DAY, as a Python-computed bound value (openai's
# P3 on the fixed −3h SQL, taken at the foundation commit): every read
# below binds the Brasília calendar day as a PARAMETER computed by the
# timezone database — ZoneInfo("America/Sao_Paulo") owns the policy, so
# if a DST ever returns to Brasília the bound answers correctly with no
# code change (the v2.2.2.6 `date('now','-3 hours')` was correct under
# the no-DST-since-2019 assumption, and stays correct now by POLICY
# instead of by assumption). The fixed −3h offset is the fallback the
# app side's brazil_now owns (the tzdb-less case; tzdata ships in
# requirements.txt for Windows).
from datetime import date as _date, datetime as _datetime, timedelta as _timedelta, timezone as _timezone

try:
    from zoneinfo import ZoneInfo as _ZoneInfo
except Exception:  # pragma: no cover — the tzdb-less fallback path
    _ZoneInfo = None


def _brt_today() -> str:
    """The Brasília calendar day, ISO (YYYY-MM-DD) — the ONE bound value
    every VLMO read rides (window, history, monthly, and the anti-join's
    own date universe). Never raises: the tzdb answers, else the fixed
    −3h offset does."""
    try:
        if _ZoneInfo is not None:
            return _datetime.now(_ZoneInfo("America/Sao_Paulo")).date().isoformat()
    except Exception:
        pass
    return (_datetime.now(_timezone.utc) - _timedelta(hours=3)).date().isoformat()


def _month_floor_minus(months: int, brt_iso: str) -> str:
    """The monthly window's lower bound — `brt` floored to its month
    start, then stepped back `months` months (the exact semantics of the
    old SQL `date('now','-3 hours','start of month','-23 months')`,
    computed in Python: SQLite applies modifiers left-to-right, and the
    same order rides here — shift to the Brasília day, floor to the
    month, step back)."""
    y, m = int(brt_iso[:4]), int(brt_iso[5:7])
    idx = y * 12 + (m - 1) - months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}-01"


# [1.0.0.1] THE SUPERSEDE GUARDS — one shared fragment pair (minimax
# P1-8 + openai P2, adjudicated TRUE: the windowed/history reads dedupe
# superseded versions; the four AGGREGATE reads counted them anyway —
# the same reference's v1 AND v2 both summed into the KPIs, +13-17%
# over-count measured on the live 2025 file). Two universes, ONE home
# so they cannot drift:
#   _SUPERSEDE_MAX    — per (CNPJ, Data_Referencia) the highest Versao
#                       wins, period (the FRE/shares house rule) — the
#                       unbounded aggregate reads (by_role/by_tipo/
#                       by_ativo, whose full-history semantics are the
#                       documented 19k intent).
#   _SUPERSEDE_DATED  — the same anti-join, but the superseding version
#                       must ALSO be date-accepted (Data_Movimentacao
#                       <= :brt) — the windowed family's own universe
#                       (a future-dated v2 suppresses NOTHING; pinned
#                       by the future-dated-v2 regression).
_SUPERSEDE_MAX = (
    "AND NOT EXISTS (\n"
    "       SELECT 1 FROM vlmo_movements m2\n"
    f"       WHERE {cnpj_norm_sql('m2')} = {cnpj_norm_sql('m')}\n"
    "         AND m2.Data_Referencia = m.Data_Referencia\n"
    "         AND CAST(m2.Versao AS INTEGER) > CAST(m.Versao AS INTEGER))\n")
_SUPERSEDE_DATED = (
    "AND NOT EXISTS (\n"
    "       SELECT 1 FROM vlmo_movements m2\n"
    f"       WHERE {cnpj_norm_sql('m2')} = {cnpj_norm_sql('m')}\n"
    "         AND m2.Data_Referencia = m.Data_Referencia\n"
    "         AND CAST(m2.Versao AS INTEGER) > CAST(m.Versao AS INTEGER)\n"
    "         AND m2.Data_Movimentacao <= :brt)\n")


# [v2.2.2.1] The once-per-process ensure state — [v2.2.2.2] openai's
# MEDIUM fix: the flag latched BEFORE the attempt, so a TRANSIENT
# SQLITE_BUSY/locked (a concurrent sync holding the write lock on the
# first read) suppressed the index build for the whole process life.
# [v2.2.2.3] openai F3 — THE COOLDOWN LADDER replaces the 3-strike
# latch (three BUSY reads in a row used to permanently disable the
# index build until restart — a lock held across exactly three reads
# poisoned the whole process). Every failure CLASS gets its own
# cooldown now instead of a shared attempt budget:
#   busy/locked     → exponential ladder: 60s · 2^n, capped at 1h —
#                     ALWAYS retryable, never permanent (an available
#                     db gets the indexes on the next cooldown expiry)
#   readonly fs     → 12h cooldown (a mount/config change can revive
#                     it — permanent-until-config, but re-checked daily)
#   schema (no such
#    table/column)  → 12h cooldown (the sync lifecycle owns the
#                     schema; a half-synced db stops paying DDL on
#                     every read)
#   missing db      → state 2, the old honest defer — the sync path
#                     itself creates the indexes (catalog.ensure_schema
#                     runs on every sync), so THIS process never needs
#                     to re-probe an absent file
# Only SUCCESS latches state 1 (after both CREATE INDEX statements AND
# the commit complete). A request itself never waits on the lock (no
# sleep — the cooldown only gates the NEXT attempt).
_IDX_STATE = 0            # 0 = retryable (after cooldown) · 1 = ENSURED
                           # 2 = no_db (deferred to the sync lifecycle)
_IDX_NEXT_AT = 0.0        # monotonic deadline gating state 0's retry
_IDX_LAST_CLASS = ""      # "" | busy | readonly | schema | other | no_db
_IDX_ATTEMPTS = 0         # the busy ladder's step (resets on success)
_IDX_LOCK = threading.Lock()
_IDX_BUSY_BASE = 60.0      # the ladder's first rung (seconds)
_IDX_BUSY_CAP = 3600.0     # the ladder's ceiling (one attempt per hour)
_IDX_LONG_COOLDOWN = 12 * 3600.0   # readonly / schema: half a day


def _idx_cooldown(exc: Exception) -> None:
    """[v2.2.2.3] openai F3 — classify one ensure failure and arm its
    cooldown. Never raises, never latches permanent (except no_db, the
    sync lifecycle's own case, handled by the caller)."""
    global _IDX_NEXT_AT, _IDX_LAST_CLASS, _IDX_ATTEMPTS
    import time as _time
    msg = str(exc).lower()
    now = _time.monotonic()
    if "locked" in msg or "busy" in msg:
        _IDX_ATTEMPTS += 1
        _IDX_LAST_CLASS = "busy"
        # [v2.2.2.4] F6 — the exponent is CLAMPED before the pow: the
        # attempts counter is unbounded, and ``60.0 * (2 ** n)``
        # overflows the float conversion once 2**n passes the float
        # range (n ≈ 1025 busy attempts — a db held busy across one
        # retry per cooldown for ~42 days) — the OverflowError escaped
        # this "never raises" contract straight into the read path.
        # Any rung ≥ 2**7 already sits ON the 1h ceiling (60·128 =
        # 7680s > 3600s), so the clamp changes no reachable delay —
        # the pow simply never leaves the safe range again.
        _IDX_NEXT_AT = now + min(
            _IDX_BUSY_BASE * (2 ** min(_IDX_ATTEMPTS - 1, 7)),
            _IDX_BUSY_CAP)
    elif ("readonly" in msg or "read-only" in msg
          or (isinstance(exc, OSError) and exc.errno in (13, 30))):
        _IDX_LAST_CLASS = "readonly"
        _IDX_NEXT_AT = now + _IDX_LONG_COOLDOWN
    elif "no such table" in msg or "no such column" in msg:
        _IDX_LAST_CLASS = "schema"
        _IDX_NEXT_AT = now + _IDX_LONG_COOLDOWN
    else:
        _IDX_LAST_CLASS = "other"
        _IDX_NEXT_AT = now + _IDX_LONG_COOLDOWN


def _ensure_query_indexes() -> None:
    """[v2.2.2.1] Create the expression indexes on an EXISTING db.

    The sync path creates them with the schema (catalog.ensure_schema
    runs on every sync, and CREATE INDEX IF NOT EXISTS is idempotent),
    but a db synced BEFORE this round has neither — and the user
    re-syncs on their own schedule, so the first insider read after
    the upgrade pays the one-time build here (~seconds at real scale;
    afterwards every query is an index seek). One writable connection,
    gated by the failure-class cooldowns (a busy db retries on the
    ladder — 60s doubling to 1h; a read-only filesystem and a
    half-synced schema pay at most one attempt per 12h); never creates
    the db (the not_synced contract stays FileNotFoundError); never
    raises (any failure just leaves the old plan answering).
    """
    global _IDX_STATE, _IDX_ATTEMPTS, _IDX_LAST_CLASS
    import sqlite3
    import time as _time
    with _IDX_LOCK:
        if _IDX_STATE != 0:
            return
        if _IDX_NEXT_AT and _time.monotonic() < _IDX_NEXT_AT:
            return          # still inside the last failure's cooldown
        try:
            # the LOCAL import re-reads the module attribute at call time —
            # a monkeypatched vlmo_db_path (the test kit's own seam) lands
            # here too, not the module-import copy taken at boot.
            from data_sources.cvm._db import vlmo_db_path
            if not vlmo_db_path().exists():
                _IDX_LAST_CLASS = "no_db"
                _IDX_STATE = 2   # the sync lifecycle owns this one —
                return            # ensure_schema indexes it on the sync
            conn = connect_vlmo(read_only=False)
            try:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_vlmo_mov_cnpjn ON "
                    f"vlmo_movements({_CNPJ_NORM}, Data_Referencia, Versao)")
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_vlmo_doc_cnpjn ON "
                    f"vlmo_documents({_CNPJ_NORM}, Data_Referencia, Versao, "
                    f"Data_Entrega)")
                conn.commit()
                _IDX_STATE = 1    # ONLY success latches the ensured state
                _IDX_ATTEMPTS = 0
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as e:
            # the queries still answer on the old plan (slow, honest,
            # never a crash); the failure's CLASS arms its own cooldown
            # (openai F3: a TRANSIENT busy never disables the build
            # permanently — the ladder retries until it clears)
            _idx_cooldown(e)


def query(
    company: str = "",
    limit: int = 50,
    by_role: bool = False,
    by_tipo: bool = False,
    by_ativo: bool = False,
    summary: bool = False,
    **kwargs,
) -> dict:
    """Query insider trading movements for a company.

    Args:
        company: Ticker, name fragment, or CNPJ. Required.
        limit: Max results. Default: 50.
        by_role: If True, group results by role (Tipo_Cargo).
        by_tipo: If True, group results by movement type
            (Tipo_Movimentacao — the [v1.26.1] Por Tipo subtab).
        by_ativo: If True, group results by asset class
            (Tipo_Ativo — the [v1.28.6] Por Ativo subtab).
        summary: If True, return net buy/sell summary per month.

    Returns:
        Dict with insider trading movements.
    """
    if not company:
        return {"status": "error", "error": "company is required"}

    # [v2.2.2.1] the perf contract's own boot — an existing db gains
    # the expression indexes before the first read (once per process,
    # one writable connection; never creates, never raises).
    _ensure_query_indexes()

    try:
        conn = connect_vlmo(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}

    try:
        # Resolve company -> CNPJ
        cnpj = _resolve_company_cnpj(conn, company)
        if not cnpj:
            return {"status": "not_found",
                    "error": f"Company '{company}' not found in VLMO database"}

        if summary:
            return _query_summary(conn, cnpj, company)
        elif by_tipo:
            return _query_by_tipo(conn, cnpj, company, limit)
        elif by_ativo:
            return _query_by_ativo(conn, cnpj, company, limit)
        elif by_role:
            return _query_by_role(conn, cnpj, company, limit)
        else:
            return _query_history(conn, cnpj, company, limit)
    finally:
        conn.close()


def db_mtime() -> str:
    """[1.0.0.23] The VLMO db's own freshness stamp ("" when
    unreadable) — the windowed readers' consumers (the Painel's 🏢
    cluster card) memo their per-ticker walks keyed on it: a sync
    rewrites the db and the next build walks fresh, an unchanged
    source serves the memoized reads. Exposed HERE (the query_engine's
    own module — the home service's licensed import door) so no
    consumer needs the catalog's own path seam.

    [1.0.0.24] WAL-AWARE + THE PATH IN THE STAMP (the 1.0.0.23
    reviews' shared finding): the plain st_mtime of the db file never
    moves while a WAL-mode sync's writes ride the -wal sidecar (only a
    checkpoint moves the main file), so the memo would serve stale
    insider windows over freshly-synced data — the stamp now rides
    wal_aware_mtime_ns (the shared _base/catalog seam: the max mtime
    of the db + its -wal/-shm sidecars) AND carries the db's own PATH:
    a data-root switch changes the path, which changes the stamp,
    which MISSES the memo (the root joins the cache identity — the
    same G15 rule the proventos events cache owns)."""
    try:
        from data_sources.cvm._db import vlmo_db_path
        from data_sources._base.catalog import wal_aware_mtime_ns
        p = vlmo_db_path()
        return f"{p}:{wal_aware_mtime_ns(p)}"
    except Exception:
        return ""


def purchases_window(company: str, since_iso: str) -> dict:
    """[v2.2.2.1] The Painel insider card's own windowed read.

    The 🏢 Registros de compra card used to call ``query(company, limit=200)``
    per held ticker — the FULL history read (delivery join + anti-join +
    ORDER BY over all sessions) just to python-filter a 90-day window of
    compras afterwards. On a real full-history db that is the minute-scale
    walk that hung the whole Painel past its 45s abort (the user's report:
    "tried to add widget 🏢 Registros de compra (insiders) — it doesn't
    add to the grid and the painel doesn't finish loading at all").

    This is the DEDICATED shape: the compras (Tipo_Movimentacao LIKE
    'Compra%' — the prefix superset _query_by_role documents) from
    ``since_iso`` on, DEDUPED by the same NOT EXISTS anti-join (a
    re-presented filing never double-counts), NO delivery join (the card
    never read Data_Entrega), NO order-by window over the whole history —
    three columns only (date, type, volume: what the card's weekly
    clusters consume). With the expression indexes this is a
    single-digit-millisecond seek per ticker (the round's benchmark:
    2ms @300k rows vs >300s for the old shape).

    Args:
        company:   Ticker, name fragment, or CNPJ (the same resolution
                   query() rides).
        since_iso: ISO lower bound for Data_Movimentacao ("2026-09-16").

    Returns:
        {status: ok|not_synced|not_found, cnpj?, movements:
        [{Data_Movimentacao, Tipo_Movimentacao, Volume}, …]}
    """
    if not company or not since_iso:
        return {"status": "error",
                "error": "company and since_iso are required"}

    return _movements_window(company, since_iso, "Compra")


def sales_window(company: str, since_iso: str) -> dict:
    """[v2.2.2.2] The VENDAS twin of purchases_window — the same
    dedicated windowed shape (dedupe anti-join, no delivery join,
    three columns) for the Tipo_Movimentacao LIKE 'Venda%' records
    (the prefix superset: venda, venda a vista, venda a descoberto…).
    The Painel's renamed 🏢 Registro de cluster card + the Carteira's
    new 🕵️ Insiders tab read both sides and display them
    chronologically side by side."""
    if not company or not since_iso:
        return {"status": "error",
                "error": "company and since_iso are required"}

    return _movements_window(company, since_iso, "Venda")


def _movements_window(company: str, since_iso: str,
                      tipo_prefix: str) -> dict:
    """[v2.2.2.2] The one windowed-read body behind purchases_window /
    sales_window (the twins differ ONLY in the Tipo_Movimentacao
    prefix — one home, zero forked SQL)."""
    _ensure_query_indexes()
    try:
        conn = connect_vlmo(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    try:
        cnpj = _resolve_company_cnpj(conn, company)
        if not cnpj:
            return {"status": "not_found",
                    "error": f"Company '{company}' not found in VLMO database"}
        rows = conn.execute(
            f"""SELECT m.Data_Movimentacao, m.Tipo_Movimentacao, m.Volume
           FROM vlmo_movements m
           WHERE {cnpj_norm_sql("m")} = :cnpj
             AND m.Data_Movimentacao >= :since
             /* [v2.2.2.5] THE FUTURE BOUND (the review's date-semantics
                residue: a future-dated row — a data error at the source
                — must never cluster as a "newest" week nor out-window
                the read).
                [v2.2.2.6] THE BRASÍLIA DAY (the review's P2, BOTH
                directions): date('now') is UTC — from 21h00–23h59 BRT
                it already sits on TOMORROW (a next-BRT-day row was
                admissible for up to 3 hours a day), and from 00h00–
                02h59 BRT it still sits on YESTERDAY (a legitimate
                today-BRT movement was EXCLUDED until 03h00 — the
                caller-side brazil_now belts could never restore rows
                the SQL had already dropped). Brazil has had no DST
                since 2019: date('now','-3 hours') IS the Brasília
                calendar day at every instant — one expression, every
                consumer, no caller belt needed.
                [1.0.0.0] THE BOUND IS A PARAMETER now: the
                Brasília day is computed by the timezone database
                (_brt_today — ZoneInfo America/Sao_Paulo, the −3h
                fallback) and bound as :brt, so a returning DST
                changes the answer by POLICY, not by code (openai
                P3). Same semantics today; the same Brasília day
                every read + the anti-join below own. */
             AND m.Data_Movimentacao <= :brt
             AND m.Tipo_Movimentacao LIKE :tipo
             AND NOT EXISTS (
                    SELECT 1 FROM vlmo_movements m2
                    WHERE {cnpj_norm_sql("m2")}
                          = {cnpj_norm_sql("m")}
                      AND m2.Data_Referencia = m.Data_Referencia
                      AND CAST(m2.Versao AS INTEGER) > CAST(m.Versao AS INTEGER)
                      /* [v2.2.2.6] THE ANTI-JOIN'S OWN BOUND (the
                         review's P2: the superseding-version test
                         considered ALL versions — a future-dated
                         higher-Versao row suppressed the valid older
                         filing and was then itself dropped by the
                         outer bound, leaving NEITHER version
                         visible. The m2 candidate must live in the
                         SAME accepted date universe as the row it
                         would supersede.) */
                      AND m2.Data_Movimentacao
                          <= :brt
                 )
           ORDER BY m.Data_Movimentacao DESC""",
            {"cnpj": cnpj, "since": since_iso,
             "brt": _brt_today(), "tipo": f"{tipo_prefix}%"},
        ).fetchall()
        return {"status": "ok", "company": company, "cnpj": cnpj,
                "count": len(rows),
                "movements": [dict(r) for r in rows]}
    finally:
        conn.close()


def _resolve_company_cnpj(conn, company: str) -> str | None:
    """Resolve company to CNPJ — try bridge first, then direct lookup."""
    # Try bridge (ticker -> CNPJ)
    if company.replace(".", "").replace("/", "").replace("-", "").isdigit():
        # It's a CNPJ
        return cnpj_digits(company)

    cnpj, _ = _resolve_via_bridge(company)
    if not cnpj:
        _auto_sync_bridge(company)
        cnpj, _ = _resolve_via_bridge(company)
    if cnpj:
        return cnpj

    # Try name fragment search in VLMO documents
    rows = conn.execute(
        "SELECT DISTINCT CNPJ_Companhia FROM vlmo_movements "
        "WHERE Nome_Companhia LIKE ? LIMIT 1",
        (f"%{company.upper()}%",),
    ).fetchall()
    if rows:
        return rows[0]["CNPJ_Companhia"]

    return None


def _query_history(conn, cnpj: str, company: str, limit: int) -> dict:
    """Recent insider transactions, newest-first.

    [v2.1.12] THE DISCLOSURE-LAG READ (the v2.1.12 Governança round —
    openai 1.4 + mistral + deepseek): ``vlmo_documents.Data_Entrega``
    joins each movement on (CNPJ_Companhia + Data_Referencia + Versao),
    MIN(Data_Entrega) among the matching docs — the market reacts to
    the DELIVERY, not the movement date, and a reapresentação is not
    the reaction day (the earliest delivery wins). The join is built
    defensively: a vlmo.db synced before the documents table (or a
    documents file the zip didn't carry) degrades to
    Data_Entrega = NULL and the callers disclose the honest "—".
    [v2.2.2.1] THE CORRELATED-MIN REWRITE (the perf contract — see
    the module docstring): the delivery read rides a CORRELATED scalar
    subquery now, ONE index seek per movement row on the documents'
    expression index. The old shape materialized the whole GROUP BY
    subquery and SCANned it per outer row — O(outer × groups), the
    minute-scale half of the Painel hang even after the movements
    indexes landed (SQLite's own EXPLAIN said "SCAN d LEFT-JOIN").
    The semantics are IDENTICAL: MIN(Data_Entrega) over the docs
    matching (normalized CNPJ, Data_Referencia, Versao) with the
    delivery not null — the earliest delivery is still the reaction
    day, a re-presented filing still keeps its original one.
    """
    # Normalize CNPJ for comparison (VLMO may have formatted CNPJs)
    select_sql = """SELECT m.Data_Movimentacao, m.Tipo_Cargo, m.Empresa,
                         m.Tipo_Movimentacao, m.Tipo_Ativo, m.Quantidade,
                         m.Preco_Unitario, m.Volume,
                         m.Descricao_Movimentacao, m.Intermediario,
                         m.Tipo_Operacao, m.Caracteristica_Valor_Mobiliario,
                         m.Data_Referencia"""
    where_sql = f"""
            WHERE {cnpj_norm_sql("m")} = :cnpj
            /* [v2.2.2.5] THE FUTURE BOUND — a future-dated row must
               never read as the "newest" insider trade (the review's
               date-semantics residue).
               [v2.2.2.6] THE BRASÍLIA DAY — the bound now means the
               Brasília calendar day at every instant (the review's
               P2 in BOTH directions — the 00h00–02h59 BRT exclusion
               AND the 21h00–23h59 admission).
               [1.0.0.0] THE BOUND IS A PARAMETER — :brt, computed by
               _brt_today() (ZoneInfo America/Sao_Paulo — the tz
               database owns the policy; the −3h fallback for the
               tzdb-less case). */
            AND m.Data_Movimentacao <= :brt
            AND NOT EXISTS (
                    SELECT 1 FROM vlmo_movements m2
                    WHERE {cnpj_norm_sql("m2")}
                          = {cnpj_norm_sql("m")}
                      AND m2.Data_Referencia = m.Data_Referencia
                      AND CAST(m2.Versao AS INTEGER) > CAST(m.Versao AS INTEGER)
                      /* [v2.2.2.6] the anti-join's own date universe —
                         a future-dated superseding version suppresses
                         NOTHING (the review's P2: the pair would
                         vanish entirely). [1.0.0.0] the same :brt —
                         the ONE bound value, bound twice. */
                      AND m2.Data_Movimentacao
                          <= :brt
                 )
         """
    order_sql = """
            ORDER BY m.Data_Movimentacao DESC
            LIMIT :limit"""
    try:
        # the delivery read: the earliest Data_Entrega per filing key
        # (CNPJ + Data_Referencia + Versao) — a movement re-presented
        # later keeps the ORIGINAL delivery as its reaction day. The
        # correlated MIN rides the documents' expression index (the
        # covering seek names Data_Entrega — an exact per-row lookup).
        delivery_sub = f"""
            (SELECT MIN(dd.Data_Entrega) FROM vlmo_documents dd
             WHERE { cnpj_norm_sql("dd") }
                   = { cnpj_norm_sql("m") }
               AND dd.Data_Referencia = m.Data_Referencia
               AND dd.Versao = m.Versao
               AND dd.Data_Entrega IS NOT NULL) AS Data_Entrega"""
        rows = conn.execute(
            select_sql.replace(
                "m.Data_Referencia",
                "m.Data_Referencia, " + delivery_sub)
            + " FROM vlmo_movements m" + where_sql
            + order_sql,
            {"cnpj": cnpj, "brt": _brt_today(), "limit": limit},
        ).fetchall()
    except Exception as _e:
        # [v2.1.13] mistral special-ask 4c — the PRECISE catch: only a
        # missing documents TABLE (an older sync) falls back to the
        # movements alone; any other SQL error re-raises (a broad
        # except would disguise a schema failure as "no documents").
        import sqlite3 as _sq
        if not (isinstance(_e, _sq.OperationalError)
                and "no such table" in str(_e)):
            raise
        # a vlmo.db without the documents table (older sync) — the
        # movements alone, no delivery column (callers disclose "—")
        rows = conn.execute(
            select_sql + " FROM vlmo_movements m" + where_sql + order_sql,
            {"cnpj": cnpj, "brt": _brt_today(), "limit": limit},
        ).fetchall()

    if not rows:
        return {"status": "not_found", "error": f"No insider movements for '{company}'",
                "cnpj": cnpj}

    # [v2.1.13] mistral special-ask 4a — THE DELIVERY SANITY CLAMP: a
    # typo'd early Data_Entrega on ANY document sharing the filing key
    # became the whole filing's reaction day (MIN is unforgiving). A
    # delivery MORE than 30 days BEFORE the movement's own declared
    # date reads as data quality, not a reaction day — the delivery
    # drops to NULL (the honest "—") for that row.
    from datetime import date as _d
    out_rows: list[dict] = []
    for r in rows:
        m = dict(r)
        mov = str(m.get("Data_Movimentacao") or "")[:10]
        ent = str(m.get("Data_Entrega") or "")[:10]
        if mov and ent:
            try:
                if (_d.fromisoformat(ent)
                        - _d.fromisoformat(mov)).days < -30:
                    m["Data_Entrega"] = None
            except ValueError:
                pass
        out_rows.append(m)

    return {
        "status": "ok",
        "company": company,
        "cnpj": cnpj,
        "count": len(out_rows),
        "movements": out_rows,
    }


def _query_by_role(conn, cnpj: str, company: str, limit: int) -> dict:
    """Group insider transactions by role (Tipo_Cargo).

    [fix] Tipo_Movimentacao matching is now prefix-based (LIKE 'Compra%' /
    'Venda%'). CVM's VLMO vocabulary carries qualified forms -- "Compra à
    vista", "Venda à vista", "Compra a prazo", ... -- and the old exact
    equality (= 'Compra' / = 'Venda') silently dropped every one of them
    from the aggregates: the PETR4 static dashboard showed 2026-06 with
    R$ 0,00 volume while its own transactions table listed ~R$ 1,4 bi in
    "Venda à vista" rows. Prefix match is a strict superset of the exact
    match, so older rows stored as plain "Compra"/"Venda" keep counting.
    """
    # [1.0.0.1] _SUPERSEDE_MAX — the full-history read keeps its
    # documented unbounded semantics (19k: by_role deliberately dwarfs
    # the 24-month KPIs) but a superseded version never counts twice.
    rows = conn.execute(
        f"""SELECT Tipo_Cargo,
                  COUNT(*) as transaction_count,
                  SUM(CASE WHEN Tipo_Movimentacao LIKE 'Compra%' THEN Quantidade ELSE 0 END) as total_bought,
                  SUM(CASE WHEN Tipo_Movimentacao LIKE 'Venda%' THEN Quantidade ELSE 0 END) as total_sold,
                  SUM(CASE WHEN Tipo_Movimentacao LIKE 'Compra%' THEN Volume ELSE 0 END) as volume_bought,
                  SUM(CASE WHEN Tipo_Movimentacao LIKE 'Venda%' THEN Volume ELSE 0 END) as volume_sold,
                  MIN(Data_Movimentacao) as earliest_date,
                  MAX(Data_Movimentacao) as latest_date
           FROM vlmo_movements m
           WHERE {cnpj_norm_sql("m")} = ?
             {_SUPERSEDE_MAX}
           GROUP BY Tipo_Cargo
           /* [1.0.0.61] PG-PORTABLE ORDER — the old ``volume_bought +
              volume_sold`` ordered by ARITHMETIC over output ALIASES:
              SQLite allows it, PostgreSQL refuses ("column
              "volume_bought" does not exist") and the swallowed
              exception read as "Sem movimentações de insiders" on
              every Por Cargo page in external mode (the user's
              SAPR4 report — Movimentações/Mensal worked, only this
              tab died). The aggregate expressions themselves order
              now: identical semantics on both engines. */
           ORDER BY SUM(CASE WHEN Tipo_Movimentacao LIKE 'Venda%' THEN Volume ELSE 0 END)
                  + SUM(CASE WHEN Tipo_Movimentacao LIKE 'Compra%' THEN Volume ELSE 0 END) DESC
           LIMIT ?""",
        (cnpj, limit),
    ).fetchall()

    if not rows:
        return {"status": "not_found", "error": f"No insider movements for '{company}'",
                "cnpj": cnpj}

    return {
        "status": "ok",
        "company": company,
        "cnpj": cnpj,
        "count": len(rows),
        "by_role": [dict(r) for r in rows],
    }


def _query_by_tipo(conn, cnpj: str, company: str, limit: int) -> dict:
    """Group insider transactions by movement type (Tipo_Movimentacao).

    [v1.26.1] The Por Tipo subtab's data layer — mirrors _query_by_role
    but on the movement-type axis: every VLMO vocabulary value ("Compra
    à vista", "Venda à vista", "Ações de plano de remuneração",
    "Outras Saídas", "Outras Entradas", "Desligamento/saída", "Posse",
    "Compra à termo", …) with its count, total quantity, total volume
    and date range. Volume/quantity only fill for movements that carry
    them (compras/vendas); posse/desligamento count but sum 0.
    """
    # [1.0.0.1] _SUPERSEDE_MAX — see _query_by_role.
    rows = conn.execute(
        f"""SELECT Tipo_Movimentacao,
                  COUNT(*) as transaction_count,
                  SUM(Quantidade) as total_qty,
                  SUM(Volume) as total_volume,
                  MIN(Data_Movimentacao) as earliest_date,
                  MAX(Data_Movimentacao) as latest_date
           FROM vlmo_movements m
           WHERE {cnpj_norm_sql("m")} = ?
             {_SUPERSEDE_MAX}
           GROUP BY Tipo_Movimentacao
           ORDER BY transaction_count DESC
           LIMIT ?""",
        (cnpj, limit),
    ).fetchall()

    if not rows:
        return {"status": "not_found", "error": f"No insider movements for '{company}'",
                "cnpj": cnpj}

    return {
        "status": "ok",
        "company": company,
        "cnpj": cnpj,
        "count": len(rows),
        "by_tipo": [dict(r) for r in rows],
    }


def _query_by_ativo(conn, cnpj: str, company: str, limit: int) -> dict:
    """Group insider transactions by asset class (Tipo_Ativo).

    [v1.28.6] The Por Ativo subtab's data layer — mirrors _query_by_tipo
    but on the asset-class axis: every VLMO vocabulary value ("AÇÕES",
    "DEBÊNTURES", "OPÇÃO DE COMPRA", "OPÇÃO DE VENDA", "OUTROS", …)
    with its count, total quantity, total volume and date range.
    """
    # [1.0.0.1] _SUPERSEDE_MAX — see _query_by_role.
    rows = conn.execute(
        f"""SELECT Tipo_Ativo,
                  COUNT(*) as transaction_count,
                  SUM(Quantidade) as total_qty,
                  SUM(Volume) as total_volume,
                  MIN(Data_Movimentacao) as earliest_date,
                  MAX(Data_Movimentacao) as latest_date
           FROM vlmo_movements m
           WHERE {cnpj_norm_sql("m")} = ?
             {_SUPERSEDE_MAX}
           GROUP BY Tipo_Ativo
           ORDER BY transaction_count DESC
           LIMIT ?""",
        (cnpj, limit),
    ).fetchall()

    if not rows:
        return {"status": "not_found", "error": f"No insider movements for '{company}'",
                "cnpj": cnpj}

    return {
        "status": "ok",
        "company": company,
        "cnpj": cnpj,
        "count": len(rows),
        "by_ativo": [dict(r) for r in rows],
    }


def _query_summary(conn, cnpj: str, company: str) -> dict:
    """Net buy/sell summary per month.

    [fix] Same prefix-based Tipo_Movimentacao match as _query_by_role --
    "Compra à vista"/"Venda à vista" are the dominant values in the VLMO
    data and exact equality dropped them (months showed R$ 0,00 despite
    priced transactions).
    """
    # [1.0.0.0] ONE read of the day — brt + its month floor derive
    # from the same value (two reads could straddle a midnight/month
    # edge; one value, one date universe).
    _brt = _brt_today()
    rows = conn.execute(
        f"""SELECT substr(m.Data_Movimentacao, 1, 7) as month,
                  COUNT(*) as transaction_count,
                  SUM(CASE WHEN m.Tipo_Movimentacao LIKE 'Compra%' THEN Quantidade ELSE 0 END) as bought,
                  SUM(CASE WHEN m.Tipo_Movimentacao LIKE 'Venda%' THEN Quantidade ELSE 0 END) as sold,
                  SUM(CASE WHEN m.Tipo_Movimentacao LIKE 'Compra%' THEN Volume ELSE 0 END) as volume_bought,
                  SUM(CASE WHEN m.Tipo_Movimentacao LIKE 'Venda%' THEN Volume ELSE 0 END) as volume_sold
           FROM vlmo_movements m
           WHERE {cnpj_norm_sql("m")} = :cnpj
             AND m.Data_Movimentacao IS NOT NULL
             /* [v2.1.11] openai 1.4 — the 24 rows were the 24 months
                WITH events, which for an infrequently-traded company
                spanned several YEARS while the KPIs said "24 meses".
                The window is now the last 24 CALENDAR months.
                [v2.2.2.6] the month window rides the Brasília day
                too (a UTC month edge could shave a legitimate
                first-of-month BRT row off the window).
                [1.0.0.0] THE BOUNDS ARE PARAMETERS — the SAME :brt
                every read owns, and the month floor computed by
                _month_floor_minus(23, brt) (the exact semantics of
                the old date('now','-3 hours','start of month',
                '-23 months') — shift to the Brasília day, floor to
                the month, step back 23 months). */
             AND m.Data_Movimentacao >= :month_lo
             /* [v2.2.2.5] THE FUTURE BOUND — a future-dated row must
                never land as a future month bucket on the Mensal
                table (the review's date-semantics residue).
                [v2.2.2.6] THE BRASÍLIA DAY — both directions.
                [1.0.0.0] the same :brt. */
             AND m.Data_Movimentacao <= :brt
             /* [1.0.0.1] _SUPERSEDE_DATED (minimax P1-8): the
                monthly KPIs counted a superseded version TWICE — the
                same reference's v1 and v2 both summed into the month
                buckets (+13% measured on the live file). The windowed
                family's own date universe rides the fragment. */
             {_SUPERSEDE_DATED}
           GROUP BY substr(m.Data_Movimentacao, 1, 7)
           ORDER BY month DESC
           LIMIT 24""",
            {"cnpj": cnpj, "brt": _brt,
             "month_lo": _month_floor_minus(23, _brt)},
    ).fetchall()

    if not rows:
        return {"status": "not_found", "error": f"No insider movements for '{company}'",
                "cnpj": cnpj}

    # Compute net for each month
    monthly = []
    for r in rows:
        d = dict(r)
        d["net_shares"] = (d["bought"] or 0) - (d["sold"] or 0)
        d["net_volume"] = (d["volume_bought"] or 0) - (d["volume_sold"] or 0)
        monthly.append(d)

    return {
        "status": "ok",
        "company": company,
        "cnpj": cnpj,
        "count": len(monthly),
        "monthly": monthly,
    }

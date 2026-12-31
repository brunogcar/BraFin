"""skills/_freshness.py -- Top-level (cross-domain) data freshness helper.

[1.0.0.27] THE HONEST MAP (the skills round's audit — the old header
described the pre-spin-off era): skills/cvm/_freshness.py is GONE
(deleted in the agent repo's 4ebdabf; sync_guard.py:376 documents the
move), this module is the ONE cross-domain freshness read, and its
get_freshness() covers CVM + B3 + BCB + DDM — not DDM alone. The
consumer of record is skills/_base/sync_guard._source_last_sync (the
_SYNC_REGISTRY's 37 entries read through here); the WebUI's
Sincronização page reads webui/services/freshness.py on top of the
same registry.

Functions:
  - get_freshness()        -> {"ddm-inflation": str, "ddm-juros": str,
                               "ddm-poupanca": str, "ddm-acoes": str,
                               "ddm-focus": str, "ddm-fluxo": str,
                               "ddm-dividends": str}
    Each value is the ISO timestamp of the most recent ``sync_state`` row
    in the corresponding DB, or ``""`` if not synced yet.

The DDM family currently has 7 sub-domains:
  - ddm          (inflation: IGP-M, IPCA, INPC)               -> inflation.db
  - ddm-juros    (Selic, Meta Selic, CDI)                     -> juros.db
  - ddm-poupanca (Poupanca - savings account yield)           -> poupanca.db
  - ddm-acoes    (B3 listed stocks - PETR4, VALE3...)         -> acoes.db
  - ddm-focus    (Boletim Focus - market expectations survey)  -> focus.db
  - ddm-fluxo    (B3 investment flow by investor type)        -> fluxo.db
  - ddm-dividends (the DDM provents agenda - dividends.db, the
    [1.0.0.20] merge source the proventos surfaces read)

All 7 DBs live in the shared ``database/ddm/`` folder. The sync guard
(``skills/_base/sync_guard``'s registry — the [1.0.0.28] honest-map
sweep: the old ``_trigger_sync.sync_map`` citation named a module the
1.0.0.x rounds renamed away) has a separate entry per sub-domain so
the dashboard can refresh only what's stale.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


def _open_ro(path) -> sqlite3.Connection:
    """[1.0.0.42] THE ONE READ SEAM for every freshness probe (z.ai's
    P2-6, both halves RAN: 41's probes opened every db with a direct
    ``sqlite3.connect`` — in external mode the freshness lines kept
    reading the FILES while the read path served the server copy, and
    a stale copy answered "synced today"; the "probes read the
    server" pin passed only because the rig's files carried the same
    stamps the migration had copied). ``catalog.connect`` answers the
    files today and the PostgreSQL layer when WEBUI_DB_SOURCE=external
    — the probes now read exactly what the readers read."""
    from data_sources._base.catalog import connect as _catalog_connect
    return _catalog_connect(Path(path), "freshness", read_only=True)


def _probe_openable(path) -> bool:
    """[1.0.0.43] deepseek's P2-2 — the exists() gates read "never
    synced" on an external-only install (no local .db files, a
    populated server): every probe short-circuited at the file check
    while the pages served the server's rows. The gate now opens when
    the FILE exists OR external mode owns the reads (a missing server
    schema raises inside the probe's own try → "", the honest
    not-there verdict — the same shape a missing table always had)."""
    if path.exists():
        return True
    try:
        from data_sources._base.catalog import db_source
        return db_source()[0] == "external"
    except Exception:
        return False


def _check_db_freshness(db_path: Path, table: str = "sync_state",
                        table_name: str | None = None) -> str:
    """Check the last sync timestamp in a database's sync_state table.

    [1.0.0.27] the old "mirrors skills/cvm/_freshness" note named a
    module deleted in the agent repo's 4ebdabf — this IS the one home
    now. Returns the ISO timestamp string of the most recent row, or
    ``""`` if the DB / table / column is missing.

    Args:
        db_path:    Path to the SQLite database file.
        table:      Table name holding the sync metadata. Default "sync_state".
        table_name: [1.0.0.11] Optional FILTER on the table_name column
                    (the B3 API family's sync_state carries one row per
                    table). Two sources can share ONE database file —
                    lending.db carries BOTH lending_open_positions and
                    loan_balances — and the old un-filtered read
                    answered whichever table synced LAST for BOTH
                    sources (syncing the positions made the balance
                    source look fresh; the startup auto-sync then
                    skipped it). The filter keys freshness by
                    (database, table_name), the registry's own grain.
    """
    if not _probe_openable(db_path):
        return ""
    # [1.0.0.57] THE PER-FILE FRESHNESS MEMO (mistral's F5 + openai's
    # P3-5 + deepseek's P3-4 + z.ai's #7, all four reviews): the
    # barrier's success path walks EVERY catalog once per bridge
    # click, and the walk opened ~25 read-only connections with a
    # query each — single-digit ms in file mode, a connect storm in
    # external mode, for verdicts that only change when a DB is
    # WRITTEN. The memo keys each (database, table, table_name) probe
    # to the file's own (mtime, size): an unchanged file cannot have
    # changed its stamps, so an unchanged signature answers from
    # memory; a sync that lands rewrites the file and the next walk
    # re-probes exactly that db (no stale window — the signature IS
    # the invalidation). External mode (no local file to stat): a
    # short TTL owns the window instead — a server write shows on
    # the next walk after 1s.
    try:
        _sig = _freshness_memo_sig(db_path)
    except Exception:
        _sig = None
    if _sig is not None:
        _hit = _FRESHNESS_MEMO.get((str(db_path), table,
                                    table_name or ""))
        if _hit is not None and _hit[0] == _sig:
            return _hit[1]
    _memo_val = _check_db_freshness_slow(db_path, table, table_name)
    if _sig is not None:
        _FRESHNESS_MEMO[(str(db_path), table, table_name or "")] = (
            _sig, _memo_val)
    return _memo_val


# the memo itself: {(db_path, table, table_name): (signature, stamp)}
_FRESHNESS_MEMO: dict[tuple[str, str, str], tuple[tuple, str]] = {}
_FRESHNESS_TTL = 1.0          # external mode's no-file window (seconds)


def _freshness_memo_sig(db_path):
    """The probe's own cheap signature: the file's own (mtime_ns,
    size, inode) PLUS the WAL sidecars' (mtime_ns, size) — or a TTL
    bucket in external mode. The inode joins the key for the same
    reason the [1.0.0.41] read pool's key carries it: a restore
    that PRESERVES mtime and size (copy2 / rsync -a) is a different
    file and must not be served a memoized stamp — and a same-inode
    rewrite always moves the mtime on any real commit.
    [1.0.0.59] mistral's F2 (EXECUTED on 58) + openai's P1: the 57
    signature stat'd ONLY the main file, and these DBs run WAL — a
    commit lands in the ``-wal`` sidecar, the pooled readers hold
    their connections open (no checkpoint-on-close), and the main
    file's stat stays frozen while the data moved: the memo served
    the PRE-WRITE stamp over freshly-written data. The sidecars'
    (mtime_ns, size) join the signature (wal_aware_mtime_ns's own
    documented class — the same fix the [1.0.0.24] catalog stamp
    owns; a missing sidecar contributes a stable (0, 0)).
    The EXTERNAL half (openai's second variant): in external mode
    the reads ride the server, and a LEFTOVER local file (a
    file-mode install's old db) must never lend its frozen stat to
    a server-backed read — the TTL bucket owns external mode
    REGARDLESS of any local file's existence."""
    from time import monotonic as _mono
    try:
        from data_sources._base.catalog import db_source
        if db_source()[0] == "external":
            return ("ttl", round(_mono() / _FRESHNESS_TTL))
    except Exception:
        pass
    try:
        st = Path(db_path).stat()
    except OSError:
        # no local file at all (external mode owns the reads — the
        # probe_openable gate above already passed) — TTL signature
        return ("ttl", round(_mono() / _FRESHNESS_TTL))
    sig = [st.st_mtime_ns, st.st_size, st.st_ino]
    for _suffix in ("-wal", "-shm"):
        try:
            _wst = Path(str(db_path) + _suffix).stat()
            sig.extend((_wst.st_mtime_ns, _wst.st_size))
        except OSError:
            sig.extend((0, 0))
    return tuple(sig)


def _check_db_freshness_slow(db_path: Path, table: str = "sync_state",
                             table_name: str | None = None) -> str:
    """The probe's own body (see _check_db_freshness for the memo that
    wraps it — the docstring of record)."""
    try:
        conn = _open_ro(db_path)
        # Try common column names for the timestamp (mirrors cvm heuristic).
        for col in ("synced_at", "last_sync", "sync_at", "dt_sync"):
            try:
                # [1.0.0.40] THE POISON-AWARE READ (z.ai P2-2/P2-3, both
                # RAN their repros against 1.0.0.39): the DDM engines'
                # zero-parse check-in poisons the FAILED slug's row with
                # synced_at="" — but this probe read only the NEWEST row,
                # so a healthy sibling synced AFTER the poison masked it
                # (igp-m dead + ipca fresh ⇒ the source read FRESH with
                # a dead slug, exactly the order-dependence the B3
                # dividends marker fix killed in 1.0.0.12). ANY empty
                # stamp in the table now reads STALE — the source is
                # only as fresh as its worst slug.
                # [1.0.0.42] the per-column probe catches EVERY error
                # shape: in external mode a missing column raises the
                # psycopg family, not sqlite3.OperationalError — the
                # try-next-name walk is the probe's own semantics
                poison_sql = (f"SELECT 1 FROM {table} WHERE {col} = ''")
                if table_name:
                    poison_sql += " AND table_name = ?"
                    if conn.execute(poison_sql, (table_name,)).fetchone():
                        conn.close()
                        return ""
                else:
                    if conn.execute(poison_sql).fetchone():
                        conn.close()
                        return ""
                if table_name:
                    row = conn.execute(
                        f"SELECT {col} as ts FROM {table}"
                        " WHERE table_name = ?"
                        " ORDER BY ts DESC LIMIT 1",
                        (table_name,),
                    ).fetchone()
                else:
                    # [1.0.0.48] deepseek's P2-1 — THE NEWEST STAMP, not
                    # the newest rowid: under the external layer rowid
                    # translates to ctid, ctid moves on every UPDATE
                    # (the CVM skip refresh UPDATEs exactly these rows)
                    # and an older refreshed row could sort first — the
                    # stamp order is UPDATE-immune on both doors
                    row = conn.execute(
                        f"SELECT {col} as ts FROM {table}"
                        " ORDER BY ts DESC LIMIT 1"
                    ).fetchone()
                if row and row["ts"]:
                    conn.close()
                    return str(row["ts"])
            except Exception:
                continue
        conn.close()
    except Exception:
        pass
    return ""


def _check_b3_dividends_freshness() -> str:
    """[1.0.0.11 → 1.0.0.12] THE MARKER-STATUS AWARENESS (the combined
    review's P1 + deepseek's 1.0.0.12 MEDIUM): the dividends bulk run
    writes the __bulk_run__ marker row — a fully-OK run stamps its
    moment (fresh), a PARTIAL/ERROR run writes the same row with an
    EMPTY synced_at (the honest poison: the source reads stale and
    the next sync retries the roots that did not land).
    [1.0.0.12] the probe now finds the NEWEST __bulk_run__ row
    EXPLICITLY — the old read took the LAST row whatever it was, so a
    per-company sync (PETR4 — a row with a timestamp) AFTER a failed
    bulk run made the LAST row read fresh: the source read FRESH for
    24h while most roots never landed (deepseek's exact finding,
    pinned by a regression). The marker row is the source-level
    verdict whenever one exists at all; a marker-less DB (the
    pre-1.0.0.11 legacy shape: only per-company rows) keeps the last
    row's own stamp — the honest legacy fallback."""
    from data_sources.b3.dividends.catalog import db_path as b3_div_path
    p = b3_div_path()
    if not _probe_openable(p):
        return ""
    try:
        conn = _open_ro(p)
        try:
            # the NEWEST marker row decides, whenever one exists at
            # all (the marker IS the source-level verdict — the bulk
            # pass's own honesty gate).
            row = conn.execute(
                "SELECT synced_at FROM sync_state"
                " WHERE ticker = '__bulk_run__'"
                " ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if row is not None:
                return str(row["synced_at"] or "")
            # no marker yet (the legacy shape) — the newest row's own
            # stamp answers (a per-company-only DB keeps the old
            # behavior).
            row2 = conn.execute(
                "SELECT synced_at FROM sync_state"
                " ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if row2 and row2["synced_at"]:
                return str(row2["synced_at"])
        except sqlite3.OperationalError:
            pass
        finally:
            conn.close()
    except Exception:
        pass
    return ""


def get_freshness() -> dict[str, str]:
    """Get last-sync timestamps for ALL data source databases.

    Returns: {"dfp": "2026-07-24T...", "sgs": "...", "ddm-inflation": "...", ...}
    Missing/unsynced DBs return "".

    The keys match the ``_SYNC_REGISTRY`` keys in
    ``skills/_base/sync_guard`` (the old ``sync_map`` name died with the
    1.0.0.0 registry port) so consumers can do
    ``fresh = get_freshness(); ensure_fresh([k for k, v in fresh.items()
    if not v])``.

    [v2 fix B1] Restored CVM + B3 + BCB sections that were lost during
    the 4ebdabf "move" from skills/cvm/_freshness.py. The DDM-only version
    at main caused _source_last_sync() to return "" for every non-DDM
    source, making every CVM/B3/BCB dashboard force-sync on every call.
    """
    result: dict[str, str] = {}

    # ── CVM databases ──────────────────────────────────────────────────
    try:
        from data_sources.cvm._db import (
            dfp_db_path, itr_db_path, fre_db_path, ipe_db_path,
            cad_db_path, vlmo_db_path, cgvn_db_path, fca_db_path,
        )
        from data_sources.cvm._db import bridge_db_path as bridge_path

        for name, path_fn in [
            ("dfp", dfp_db_path), ("itr", itr_db_path),
            ("fre", fre_db_path), ("ipe", ipe_db_path),
            ("cad", cad_db_path), ("vlmo", vlmo_db_path),
            ("cgvn", cgvn_db_path), ("fca", fca_db_path),
        ]:
            try:
                result[name] = _check_db_freshness(path_fn())
            except Exception:
                result[name] = ""

        # Bridge — sync_log table. [1.0.0.30] THE __bulk_run__ MARKER
        # RULE (the mirror of b3_dividends' 1.0.0.10→12 probe): the
        # incremental pass (the 1.0.0.30 walk) SKIPS fresh tickers —
        # no per-ticker log rows ride the table — so the LAST row is a
        # poor verdict (an all-fresh no-op pass read stale forever,
        # re-triggering the source on every startup/schedule; a
        # per-ticker sync after a failed bulk made the LAST row read
        # fresh over roots that never landed — deepseek's exact
        # b3_dividends finding). The NEWEST marker row decides
        # whenever one exists; a marker-less db keeps the legacy
        # last-row read.
        try:
            bp = bridge_path()
            if _probe_openable(bp):
                conn = _open_ro(bp)
                try:
                    row = conn.execute(
                        "SELECT synced_at FROM sync_log"
                        " WHERE ticker = '__bulk_run__'"
                        " ORDER BY rowid DESC LIMIT 1"
                    ).fetchone()
                    if row is not None:
                        result["bridge"] = str(row["synced_at"] or "")
                    else:
                        # [1.0.0.32] z.ai's P3-7 — the marker-less tail,
                        # documented: until the FIRST bulk pass writes
                        # a __bulk_run__ marker row, this legacy
                        # last-row read lets a per-ticker "linked" log
                        # row keep the source "fresh" while most of the
                        # universe never linked. A fresh install should
                        # run one "Sincronizar tudo" (the first pass
                        # writes the marker and the honest universe
                        # state from then on).
                        row2 = conn.execute(
                            "SELECT synced_at FROM sync_log"
                            " ORDER BY rowid DESC LIMIT 1"
                        ).fetchone()
                        result["bridge"] = (str(row2["synced_at"])
                                           if row2 and row2["synced_at"]
                                           else "")
                finally:
                    conn.close()
            else:
                result["bridge"] = ""
        except Exception:
            result["bridge"] = ""
    except Exception:
        pass

    # ── B3 databases ───────────────────────────────────────────────────
    try:
        # [1.0.0.11] the dividends probe is MARKER-STATUS AWARE (the
        # combined review's P1): a partial/error run's marker row
        # carries an EMPTY synced_at — the source reads stale so the
        # next sync retries the roots that did not land.
        result["b3_dividends"] = _check_b3_dividends_freshness()
    except Exception:
        result["b3_dividends"] = ""

    try:
        from data_sources.b3.cotahist.catalog import db_path as cotahist_path
        cp = cotahist_path()
        if _probe_openable(cp):
            conn = _open_ro(cp)
            try:
                row = conn.execute(
                    "SELECT synced_at FROM sync_state ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
                result["cotahist"] = str(row["synced_at"]) if row and row["synced_at"] else ""
            except Exception:
                result["cotahist"] = ""
            conn.close()
        else:
            result["cotahist"] = ""
    except Exception:
        result["cotahist"] = ""

    # ── [1.0.0.8] The B3 API CSV family + index + ISIN + the BDI-only
    # tables ─────────────────────────────────────────────────────────
    # The keys the sync registry serves but THIS walk never probed
    # (the Sync page's rows are built from this dict — a key with no
    # row meant no "Sincronizar" button: the user's report that the
    # B3 dbs "are not on the option to force sync"). Each table's own
    # db carries its own sync_state (the api catalog's ensure_schema);
    # index.db and isin_index.db ride their own catalog paths.
    # [1.0.0.8] the three BDI-only tables join the probe —
    # instruments_derivatives + instrument_registration (both riding
    # instruments.db) and lending (its own lending.db), the portal
    # families the paged→export ladder syncs.
    try:
        from data_sources.b3.api.catalog import db_path as _b3_api_db
        # [1.0.0.11] THE (DATABASE, TABLE_NAME) KEY — the combined
        # review's startup finding: b3-api-lending and
        # b3-api-lending-balance BOTH live in lending.db, and the old
        # un-filtered probe answered the file's newest row for BOTH
        # sources — syncing lending_open_positions made the BALANCE
        # source look fresh (and vice versa), so the startup auto-sync
        # could skip a source whose own table was missing. The filter
        # rides every B3 API family member: instruments.db also
        # carries three tables (instruments + the two BDI tables).
        for _tbl, _key in (("instruments", "b3-api-instruments"),
                            ("trades", "b3-api-trades"),
                            ("after_hours", "b3-api-after-hours"),
                            ("derivatives", "b3-api-derivatives"),
                            ("instruments_derivatives", "b3-api-instruments-derivatives"),
                            ("instrument_registration", "b3-api-instrument-registration"),
                            ("lending", "b3-api-lending"),
                            # [1.0.0.9] the lending chapter's second
                            # table (BTBLoanBalance) — the freshness row
                            # for the b3-api-lending-balance source.
                            ("lending_balance",
                             "b3-api-lending-balance"),
                            # [1.0.0.12] the lending chapter, complete:
                            # BTBTrade (the per-trade tape) + Renewals —
                            # the same lending.db, each its own
                            # (database, table_name) freshness key.
                            ("lending_trades",
                             "b3-api-lending-trades"),
                            ("lending_renewals",
                             "b3-api-lending-renewals"),
                            # [1.0.0.19] THE BDI MARKET-SIZE EXPANSION
                            # — SharesInvesVolum (its own
                            # investor_volume.db) + DerivativesMtM and
                            # DailyAverageDerivatives2 (both riding
                            # derivatives_summary.db — the SAME
                            # (database, table_name) key the lending
                            # pair needed: the file's newest row must
                            # never answer for the sibling table).
                            ("investor_volume",
                             "b3-api-investor-volume"),
                            ("derivatives_mtm",
                             "b3-api-derivatives-mtm"),
                            ("derivatives_daily_average",
                             "b3-api-derivatives-daily-average"),
                            # [1.0.0.25] THE CATALOG-HISTORY PAIR JOINS THE
                            # PROBE — the two 1.0.0.23 per-date tables
                            # (extra_catalog · futures_catalog) were never
                            # added HERE, so their rows read "—" and
                            # "desatualizado" FOREVER on the Sync page (the
                            # user's report: the two new sources "are not
                            # synced at all" — a successful sync stamped
                            # sync_state, the walk never read it) and the
                            # Diagnóstico's "Fontes jamais sincronizadas"
                            # could never name them either (the panel reads
                            # this same dict). Both ride extra_catalog.db,
                            # each its own (database, table_name) key.
                            ("extra_catalog",
                             "b3-api-extra-catalog"),
                            ("futures_catalog",
                             "b3-api-futures-catalog")):
            try:
                result[_key] = _check_db_freshness(
                    _b3_api_db(_tbl), table_name=_tbl)
            except Exception:
                result[_key] = ""
    except Exception:
        for _key in ("b3-api-instruments", "b3-api-trades",
                     "b3-api-after-hours", "b3-api-derivatives",
                     "b3-api-instruments-derivatives",
                     "b3-api-instrument-registration",
                     "b3-api-lending",
                     "b3-api-lending-balance",
                     "b3-api-lending-trades",
                     "b3-api-lending-renewals",
                     # [1.0.0.19] the BDI market-size trio
                     "b3-api-investor-volume",
                     "b3-api-derivatives-mtm",
                     "b3-api-derivatives-daily-average",
                     # [1.0.0.25] the catalog-history pair
                     "b3-api-extra-catalog",
                     "b3-api-futures-catalog"):
            result.setdefault(_key, "")

    # b3-index — the IBOV/SMLL constituents db (the Painel's Top 10
    # cards and the BDRX seed read it; sync_state rides the same
    # synced_at column).
    try:
        from data_sources.b3.index.catalog import db_path as _idx_db
        result["b3-index"] = _check_db_freshness(_idx_db())
    except Exception:
        result["b3-index"] = ""

    # b3-isin — the ISIN→CNPJ cache db (the bridge's ZIP fallback; a
    # key/value sync_state with a synced_at column).
    try:
        from data_sources.cvm.bridge.isin_fetcher import isin_db_path
        result["b3-isin"] = _check_db_freshness(isin_db_path())
    except Exception:
        result["b3-isin"] = ""

    # ── BCB databases ──────────────────────────────────────────────
    try:
        from data_sources.bcb.sgs.catalog import db_path as sgs_path
        result["sgs"] = _check_db_freshness(sgs_path())
    except Exception:
        result["sgs"] = ""

    try:
        from data_sources.bcb.focus.catalog import db_path as focus_path
        result["focus"] = _check_db_freshness(focus_path())
    except Exception:
        result["focus"] = ""

    # ── DDM databases ──────────────────────────────────────────────────

    # DDM Inflation (sync_map key = "ddm-inflation" — renamed from "ddm"
    # in v2 fix B3 to match the skill's REQUIRED_SOURCES).
    try:
        from data_sources.ddm.inflation.catalog import db_path as ddm_inflation_path
        result["ddm-inflation"] = _check_db_freshness(ddm_inflation_path())
    except Exception:
        result["ddm-inflation"] = ""

    # DDM Juros (sync_map key = "ddm-juros").
    try:
        from data_sources.ddm.juros.catalog import db_path as ddm_juros_path
        result["ddm-juros"] = _check_db_freshness(ddm_juros_path())
    except Exception:
        result["ddm-juros"] = ""

    # DDM Poupanca (sync_map key = "ddm-poupanca").
    try:
        from data_sources.ddm.poupanca.catalog import db_path as ddm_poupanca_path
        result["ddm-poupanca"] = _check_db_freshness(ddm_poupanca_path())
    except Exception:
        result["ddm-poupanca"] = ""

    # DDM Acoes (sync_map key = "ddm-acoes").
    try:
        from data_sources.ddm.acoes.catalog import db_path as ddm_acoes_path
        result["ddm-acoes"] = _check_db_freshness(ddm_acoes_path())
    except Exception:
        result["ddm-acoes"] = ""

    # DDM Focus (sync_map key = "ddm-focus").
    try:
        from data_sources.ddm.focus.catalog import db_path as ddm_focus_path
        result["ddm-focus"] = _check_db_freshness(ddm_focus_path())
    except Exception:
        result["ddm-focus"] = ""

    # DDM Fluxo (sync_map key = "ddm-fluxo").
    try:
        from data_sources.ddm.fluxo.catalog import db_path as ddm_fluxo_path
        result["ddm-fluxo"] = _check_db_freshness(ddm_fluxo_path())
    except Exception:
        result["ddm-fluxo"] = ""

    # [1.0.0.40] DDM Cambial (the /fluxo-cambial family — the user's
    # ask this round). Same probe shape as the fluxo sibling.
    try:
        from data_sources.ddm.cambial.catalog import db_path as ddm_cambial_path
        result["ddm-cambial"] = _check_db_freshness(ddm_cambial_path())
    except Exception:
        result["ddm-cambial"] = ""

    # DDM Dividends (sync_map key = "ddm-dividends").
    # [v2 fix B2] Added alongside the sync_map entry — was missing, causing
    # _source_last_sync("ddm-dividends") to return "" even when the DB
    # was freshly synced.
    try:
        from data_sources.ddm.dividends.catalog import db_path as ddm_div_path
        result["ddm-dividends"] = _check_db_freshness(ddm_div_path())
    except Exception:
        result["ddm-dividends"] = ""

    # [1.0.0.40] ANBIMA ETTJ (the OFFICIAL yield-curve source — the
    # Curvas de Juros family reads it; DDM's page republishes the
    # same ETTJ). Freshness reads the ettj.db stamp the sync wrote.
    try:
        from data_sources.anbima.catalog import db_path as anbima_path
        result["anbima-ettj"] = _check_db_freshness(anbima_path())
    except Exception:
        result["anbima-ettj"] = ""

    return result


def get_last_synced_period() -> dict[str, str]:
    """Get the last data period available in each CVM database.

    Returns {"dfp": "2023-12-31", "itr": "2024-06-30", ...} for CVM sources
    that have a contas table. Other sources return "".

    [v2 fix B1] Restored from the old skills/cvm/_freshness.py (deleted in
    commit 4ebdabf). The function was lost during the "move" — the DDM
    freshness was extracted to skills/_freshness.py but the CVM-specific
    get_last_synced_period was not carried over, causing 4 CVM freshness
    tests to fail.

    [1.0.0.54] THE QUIET PROBE (the user's own docker log): only DFP
    and ITR carry a ``contas`` table — the other six answered the
    all-eight probe with a server-side ERROR line per company page
    in external mode (PostgreSQL logs the failed statement; SQLite
    answered the miss silently). The walk pre-checks existence
    through the compat sqlite_master and the six contas-less
    sources answer "" without a query.
    """
    from data_sources.cvm._db import (
        dfp_db_path, itr_db_path, fre_db_path, ipe_db_path,
        cad_db_path, vlmo_db_path, cgvn_db_path, fca_db_path,
    )

    # [1.0.0.54] the DBs whose schema really carries a contas table
    _HAS_CONTAS = frozenset({"dfp", "itr"})

    result: dict[str, str] = {}
    for name, path_fn in [
        ("dfp", dfp_db_path), ("itr", itr_db_path),
        ("fre", fre_db_path), ("ipe", ipe_db_path),
        ("cad", cad_db_path), ("vlmo", vlmo_db_path),
        ("cgvn", cgvn_db_path), ("fca", fca_db_path),
    ]:
        # [1.0.0.54] THE QUIET PROBE (the user's own docker log —
        # ``ERROR: relation "contas" does not exist … SELECT
        # MAX(data_fim_exerc) as max_date FROM contas`` on every
        # company page): only DFP and ITR carry a ``contas`` table —
        # ipe · cad · fre · fca · vlmo · cgvn NEVER do, so the
        # all-eight probe raised six server-side ERROR lines per
        # page load (SQLite answered the miss silently; PostgreSQL
        # LOGS the failed statement). The six answer "" without a
        # query now, and dfp/itr pre-check the table through the
        # compat ``sqlite_master`` BEFORE the MAX — a not-yet-synced
        # db reads "" quietly, never a server-side ERROR the app
        # would only catch client-side.
        if name not in _HAS_CONTAS:
            result[name] = ""
            continue
        try:
            p = path_fn()
            if not _probe_openable(p):
                result[name] = ""
                continue
            conn = _open_ro(p)
            try:
                has = conn.execute(
                    "SELECT 1 FROM sqlite_master "
                    "WHERE type='table' AND name='contas'"
                ).fetchone()
                if not has:
                    result[name] = ""
                else:
                    row = conn.execute(
                        "SELECT MAX(data_fim_exerc) as max_date FROM contas"
                    ).fetchone()
                    result[name] = (str(row["max_date"])
                                    if row and row["max_date"] else "")
            except Exception:
                # the per-name probe (a missing contas/table raises
                # the psycopg family in external mode — try next name
                # is the probe's own semantics, [1.0.0.42])
                result[name] = ""
            conn.close()
        except Exception:
            result[name] = ""
    return result


def add_freshness(result: dict) -> dict:
    """Add data_freshness + last_synced_period to a skill result dict.

    Usage at the end of a skill function:
        from skills._freshness import add_freshness
        return add_freshness(my_result)
    """
    try:
        result["data_freshness"] = get_freshness()
    except Exception:
        result["data_freshness"] = {}
    try:
        result["last_synced_period"] = get_last_synced_period()
    except Exception:
        result["last_synced_period"] = {}
    return result

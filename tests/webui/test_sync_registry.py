"""tests/webui/test_sync_registry.py — [1.0.0.7] THE REGISTRY'S OWN
CONTRACTS (deepseek's 1.0.0.6 P2-verify, landed).

The 1.0.0.6 round registered four B3 sources (trades, after-hours,
b3-index, b3-isin) with kwargs the dispatcher splats into the engines.
openai verified the signatures matched; these pins keep them matched:

  - SIGNATURE-LEVEL: every registry entry's module imports, its function
    exists, its kwargs_fn answers a dict, and `sync_fn(**kwargs)` BINDS
    (inspect.signature.bind — a TypeError here is the exact
    signature-mismatch the review feared, caught without executing any
    engine or touching any network);
  - COVERAGE: every registry key rides the Sync page's status table —
    either the freshness walk already probes it or the registry-union
    arm appends it (a key in NEITHER is unreachable from the UI: no
    row, no button — the 1.0.0.6 blind spot, now pinned shut).
"""
from __future__ import annotations

import importlib
import inspect

import pytest

from skills._base.sync_guard import _SYNC_REGISTRY


def test_every_registry_entry_dispatches_with_its_own_kwargs():
    """[1.0.0.7] The signature-level walk: for EVERY registry key (the
    29 the sync page serves), the module imports, the function exists,
    and the kwargs the dispatcher would splat actually BIND to the
    function's signature (no engine executes — the bind is the type
    check)."""
    # [1.0.0.9] the EXACT count (deepseek P3-5 — the old >= 20 let an
    # unrelated entry drop without failing): 30 sources through
    # 1.0.0.11; [1.0.0.12] the lending chapter's completion adds
    # b3-api-lending-trades + b3-api-lending-renewals → 32;
    # [1.0.0.19] the BDI market-size trio (SharesInvesVolum →
    # investor_volume · DerivativesMtM → derivatives_mtm ·
    # DailyAverageDerivatives2 → derivatives_daily_average) → 35;
    # [1.0.0.23] the extra families' per-date record (extra_catalog ·
    # futures_catalog — the entries-by-date tables) → 37;
    # [1.0.0.40] the two new mercado sources (ddm-cambial ·
    # anbima-ettj — the user's ask this round) → 39.
    assert len(_SYNC_REGISTRY) == 39, sorted(_SYNC_REGISTRY)
    for source, entry in sorted(_SYNC_REGISTRY.items()):
        module_path, fn_name, kwargs_fn = entry
        mod = importlib.import_module(module_path)          # imports clean
        fn = getattr(mod, fn_name)                          # the fn exists
        assert callable(fn), (source, fn_name)
        kwargs = kwargs_fn(2026, 2025, None, "trace-x")    # the 4-arg call
        assert isinstance(kwargs, dict) and kwargs, source
        # the BIND is the contract: a mismatched kwarg raises TypeError
        # here — exactly the failure the dispatcher would hit mid-sync
        try:
            inspect.signature(fn).bind(**kwargs)
        except TypeError as e:
            raise AssertionError(
                f"registry '{source}' kwargs {kwargs} do not bind to "
                f"{module_path}.{fn_name}: {e}") from e


def test_the_cvm_family_rides_the_content_door():
    """[1.0.0.46] the user's own report: a plain "Sincronizar" on
    itr/dfp re-downloaded and re-parsed TWO WHOLE YEARS (2.2M rows, 29
    minutes) because the registry passed force=True. The CVM family
    rides force=False now — the engines' own rapina-style CONTENT
    DOOR (the ZIP's sha256 vs the last successful parse) owns the
    skip/re-parse decision, and force=True stays the engines' own
    kwarg for a real "Forçar reprocessar"."""
    from skills._base.sync_guard import _SYNC_REGISTRY
    for source in ("dfp", "itr", "fre", "ipe"):
        entry = _SYNC_REGISTRY[source]
        kwargs = entry[2](2026, 2025, None, "t")
        assert kwargs.get("force") is False, (source, kwargs)
        assert kwargs.get("years") == [2026, 2025], (source, kwargs)
    for source in ("fca", "vlmo", "cgvn"):
        entry = _SYNC_REGISTRY[source]
        kwargs = entry[2](2026, 2025, None, "t")
        assert kwargs.get("force") is False, (source, kwargs)
        assert kwargs.get("year") == 2026, (source, kwargs)


def test_the_b3_family_dispatches_the_exact_tables():
    """The 1.0.0.6 additions' own kwargs, pinned by name: the CSV-bulk
    family carries its table, b3-index/b3-isin ride the plain force
    (and the [1.0.0.8] BDI-only trio joins the same pin)."""
    for source, table in (("b3-api-instruments", "instruments"),
                           ("b3-api-trades", "trades"),
                           ("b3-api-after-hours", "after_hours"),
                           ("b3-api-derivatives", "derivatives"),
                           ("b3-api-instruments-derivatives", "instruments_derivatives"),
                           ("b3-api-instrument-registration", "instrument_registration"),
                           ("b3-api-lending", "lending"),
                           ("b3-api-lending-balance", "lending_balance"),
                           # [1.0.0.12] the lending chapter, complete:
                           # BTBTrade (the per-contract tape) + Renewals
                           # (the contract renewals).
                           ("b3-api-lending-trades", "lending_trades"),
                           ("b3-api-lending-renewals", "lending_renewals"),
                           # [1.0.0.19] the BDI market-size trio — the
                           # user's picks from the BDI opportunity
                           # analysis: SharesInvesVolum (its own
                           # investor_volume.db) + the two derivatives
                           # tables sharing derivatives_summary.db.
                           ("b3-api-investor-volume", "investor_volume"),
                           ("b3-api-derivatives-mtm", "derivatives_mtm"),
                           ("b3-api-derivatives-daily-average",
                            "derivatives_daily_average")):
        entry = _SYNC_REGISTRY.get(source)
        assert entry, source
        _, _, kwargs_fn = entry
        kwargs = kwargs_fn(2026, 2025, None, "t")
        assert kwargs.get("table") == table, (source, kwargs)
        assert kwargs.get("force") is True, source


def test_the_bulk_dispatch_rides_the_per_source_force():
    """[1.0.0.10] THE BULK DISPATCH'S THIRD ELEMENT — b3_dividends
    rides force=False (the engine's own INCREMENTAL semantics: issuers
    fresh within 24h are skipped, the __bulk_run__ marker stamps the
    source; the user's report — the bulk walk "never ends" — a
    same-day re-click re-fetching the whole universe was the point).
    [1.0.0.30] bridge rides force=False TOO (the user's ask: "fetch
    just what changed"): the engine skips tickers whose link is
    <24h, walks only what changed, and its own __bulk_run__ marker
    stamps the source — the ~14-minute ×819 relink+re-fetch pass is
    gone."""
    from webui.services.sync import _BULK_SYNC
    assert _BULK_SYNC["b3_dividends"][2] is False    # incremental
    assert _BULK_SYNC["bridge"][2] is False          # incremental


def test_every_registry_key_rides_the_sync_page_table():
    """[1.0.0.7 → 1.0.0.9 openai P3 #8] THE COVERAGE PIN, AGAINST THE
    REAL ROWS: the old pin built the table's key set as
    fresh ∪ registry and asked whether the registry was a subset —
    true by construction, forever (it could never catch a regression
    in _status_rows itself). The pin now drives the route's OWN row
    builder and asserts every registry key appears in the ACTUAL
    served rows — a dropped row, a broken union arm, a renamed key
    all die HERE."""
    from webui.routes.sync import _status_rows
    from webui.services.sync import syncable_sources
    rows = _status_rows()
    served = {r["source"] for r in rows}
    registry_keys = set(syncable_sources())
    missing = registry_keys - served
    assert not missing, (
        f"registry keys with no status row: {sorted(missing)} — a "
        f"source the Sync page can trigger but never shows")


def test_the_catalog_history_pair_rides_the_freshness_walk():
    """[1.0.0.25] THE TWO 1.0.0.23 SOURCES JOIN THE PROBE (the user's
    report: b3-api-extra-catalog / b3-api-futures-catalog "are not
    synced at all" — the keys never rode skills/_freshness's B3 API
    loop, so a successful sync stamped sync_state the walk never read:
    the rows read "—" and "desatualizado" FOREVER, and the Diagnóstico's
    "Fontes jamais sincronizadas" (the same dict) could never name them
    either). The walk now covers EVERY registry key — the pin holds
    that full coverage."""
    from skills._freshness import get_freshness
    fresh = get_freshness()
    assert "b3-api-extra-catalog" in fresh
    assert "b3-api-futures-catalog" in fresh
    # the full-coverage contract: no registry key is invisible to the
    # walk (a key in NEITHER is the 1.0.0.6 blind spot reborn)
    missing = set(_SYNC_REGISTRY) - set(fresh)
    assert not missing, sorted(missing)


def test_the_status_table_carries_the_coverage_column_and_the_groups():
    """[1.0.0.25] THE COVERAGE COLUMN after Fonte (the user's ask:
    "either remove it, or expand to the other ones, but with new column
    after font") + the GROUP bands ("you can align the best way to
    organize them all by groups"): every row carries WHAT the source
    actually reads — the b3-api family its own BDI portal table
    (derived from the catalog, never a hand list), b3_dividends the
    live BDRX seed note the old under-row line owned — and the rows
    band CVM · B3 · BCB · DDM in the walk's own story order, the two
    new catalog-history sources inside the B3 band right after the
    daily-average row (the user's own placement ask)."""
    from webui.routes.sync import _status_rows
    rows = _status_rows()
    by_src = {r["source"]: r for r in rows}
    # the coverage column: every registry row carries one
    for src in _SYNC_REGISTRY:
        assert src in by_src, src
    # the b3-api rows name their own BDI table (from the catalog)
    assert "BDI — InstrumentsEquities" in \
        by_src["b3-api-extra-catalog"]["coverage"]
    assert "BDI — InstrumentsDerivatives" in \
        by_src["b3-api-futures-catalog"]["coverage"]
    assert "BDI — BTBLendingOpenPosition" in \
        by_src["b3-api-lending"]["coverage"]
    # the dividends row carries the seed note in the column
    cov = by_src["b3_dividends"]["coverage"]
    assert "semente BDRX" in cov or "BDRX indisponível" in cov
    # the groups: the story order bands, B3 owning the b3-api family
    # [1.0.0.40] ANBIMA joins the story (the official ETTJ source)
    _STORY = ["CVM", "B3", "BCB", "DDM", "ANBIMA"]
    groups = [r["group"] for r in rows]
    assert set(groups) == set(_STORY)
    assert groups == sorted(groups, key=_STORY.index)
    # the placement: the catalog-history pair lands right after the
    # daily-average row (inside the B3 band)
    order = [r["source"] for r in rows]
    i_avg = order.index("b3-api-derivatives-daily-average")
    assert order[i_avg + 1] == "b3-api-extra-catalog"
    assert order[i_avg + 2] == "b3-api-futures-catalog"


def test_the_lending_pair_freshness_is_keyed_by_table():
    """[1.0.0.11] THE (DATABASE, TABLE_NAME) KEY (the combined review's
    startup finding): b3-api-lending and b3-api-lending-balance BOTH
    live in lending.db, and the old un-filtered probe answered the
    file's NEWEST row for BOTH sources — syncing lending_open_positions
    made the BALANCE source look fresh (and vice versa), so the startup
    auto-sync could skip a source whose own table was missing. The
    probe now filters sync_state by table_name: one db, TWO honest
    answers."""
    import sqlite3

    from skills._freshness import _check_db_freshness
    from data_sources.b3.api.catalog import db_path as _b3_api_db
    import tempfile, os
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        # the shared lending.db, both tables' sync_state rows
        p = Path(td) / "lending.db"
        conn = sqlite3.connect(str(p))
        conn.execute(
            "CREATE TABLE sync_state (table_name TEXT, date TEXT,"
            " synced_at TEXT, row_count INTEGER, page_count INTEGER,"
            " last_page INTEGER, PRIMARY KEY (table_name, date))")
        conn.execute(
            "INSERT INTO sync_state (table_name, date, synced_at,"
            " row_count) VALUES ('lending', '2026-12-17',"
            " '2026-12-17T11:00:00', 100)")
        # the balance table synced EARLIER (its own honest moment)
        conn.execute(
            "INSERT INTO sync_state (table_name, date, synced_at,"
            " row_count) VALUES ('lending_balance', '2026-12-17',"
            " '2026-12-17T10:00:00', 50)")
        conn.commit()
        conn.close()

        pos = _check_db_freshness(p, table_name="lending")
        bal = _check_db_freshness(p, table_name="lending_balance")
        # each source reads ITS OWN table's moment — the un-filtered
        # read answered 11:00 for both (the newer row).
        assert pos == "2026-12-17T11:00:00"
        assert bal == "2026-12-17T10:00:00"

        # a table with NO row of its own reads empty — the honest
        # "not landed", even though the shared file carries the
        # sibling table's fresh row.
        none_ = _check_db_freshness(p, table_name="lending_balance_x")
        assert none_ == ""


def test_the_freshness_walk_rides_the_per_file_memo_57(tmp_path):
    """[1.0.0.57] THE PER-FILE FRESHNESS MEMO (mistral's F5 + openai's
    P3-5 + deepseek's P3-4 + z.ai's #7, converged on the 56 reviews):
    the barrier's success path walks EVERY catalog once per bridge
    click, and the walk opened ~25 read-only connections with a query
    each — verdicts that only change when a DB is WRITTEN. The memo
    keys each probe to the file's own (mtime, size): an unchanged
    file answers from memory; a sync that lands rewrites the file and
    exactly that db re-probes (the signature IS the invalidation — no
    TTL window, no stale verdict, in file mode)."""
    import sqlite3

    import skills._freshness as fr

    # a db with a stamp
    p = tmp_path / "memo_probe.db"
    conn = sqlite3.connect(str(p))
    conn.execute(
        "CREATE TABLE sync_state (synced_at TEXT)")
    conn.execute(
        "INSERT INTO sync_state (synced_at) VALUES"
        " ('2026-12-17T11:00:00')")
    conn.commit()
    conn.close()
    fr._FRESHNESS_MEMO.clear()

    # 1. the first read probes for real (the slow body runs)
    calls = {"n": 0}
    _real_slow = fr._check_db_freshness_slow

    def _counting(db_path, table="sync_state", table_name=None):
        calls["n"] += 1
        return _real_slow(db_path, table, table_name)

    fr._check_db_freshness_slow = _counting
    try:
        assert fr._check_db_freshness(p) == "2026-12-17T11:00:00"
        assert calls["n"] == 1, calls
        # 2. the second read — same file, same signature: MEMORY
        assert fr._check_db_freshness(p) == "2026-12-17T11:00:00"
        assert calls["n"] == 1, (
            "an unchanged file cannot have changed its stamps — the "
            "walk must answer from the memo (the ~25-connection walk "
            "was the barrier's per-click cost)", calls)
        # 3. the file is WRITTEN (a sync lands): the signature moves,
        #    the probe re-opens exactly that db and answers the NEW
        #    stamp — no stale window. The mtime is bumped EXPLICITLY
        #    (os.utime): a fast test can land its UPDATE inside the
        #    filesystem's own mtime granularity (~1ms steps on tmpfs)
        #    and the write itself would not move the tick — a real
        #    sync's commit+close always takes longer than the tick,
        #    but the pin must not depend on machine speed
        conn = sqlite3.connect(str(p))
        conn.execute(
            "UPDATE sync_state SET synced_at = '2026-12-18T09:00:00'")
        conn.commit()
        conn.close()
        import os as _os
        _st = p.stat()
        _os.utime(p, ns=(_st.st_atime_ns + 5_000_000,
                         _st.st_mtime_ns + 5_000_000))
        assert fr._check_db_freshness(p) == "2026-12-18T09:00:00", (
            "a rewritten db must re-probe — the memo's signature is "
            "the file's own (mtime, size, inode)")
        assert calls["n"] == 2, calls
    finally:
        fr._check_db_freshness_slow = _real_slow
        fr._FRESHNESS_MEMO.clear()


def test_the_freshness_memo_sees_wal_only_writes_59(tmp_path):
    """[1.0.0.59] THE WAL-AWARE SIGNATURE (mistral's F2, EXECUTED on
    58 + openai's P1): these DBs run WAL — a commit lands in the
    ``-wal`` sidecar while the pooled readers hold their connections
    open (no checkpoint-on-close), and the main file's (mtime, size,
    inode) can stay FROZEN over fresh data. The 57 memo then served
    the pre-write stamp forever (mistral's repro: a memoized entry
    answered 2020-01-01 while a fresh read through the -wal answered
    2027-06-01). The sidecars' (mtime_ns, size) join the signature
    now: a WAL-only commit moves it and the memo re-probes."""
    import os as _os
    import sqlite3

    import skills._freshness as fr

    p = tmp_path / "wal_probe.db"
    conn = sqlite3.connect(str(p))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE sync_state (synced_at TEXT)")
    conn.execute("INSERT INTO sync_state (synced_at)"
                 " VALUES ('2026-12-17T11:00:00')")
    conn.commit()
    # a second connection reads (the pooled reader that blocks the
    # checkpoint) and STAYS OPEN — the production shape
    reader = sqlite3.connect(str(p))
    reader.execute("SELECT * FROM sync_state").fetchall()
    fr._FRESHNESS_MEMO.clear()
    assert fr._check_db_freshness(p) == "2026-12-17T11:00:00"

    # a WAL-only write: the writer commits and CLOSES, the reader
    # stays — the main db may not move (no checkpoint-on-close), the
    # -wal sidecar does
    conn.execute("UPDATE sync_state SET synced_at="
                 " '2026-12-18T09:00:00'")
    conn.commit()
    conn.close()
    _st = p.stat()
    _os.utime(p, ns=(_st.st_atime_ns, _st.st_mtime_ns))  # freeze main
    assert fr._check_db_freshness(p) == "2026-12-18T09:00:00", (
        "a WAL-only write must invalidate the memo — the sidecar's "
        "(mtime_ns, size) rides the signature (mistral's executed "
        "F2: the 57 shape served the pre-write stamp forever)")
    reader.close()
    fr._FRESHNESS_MEMO.clear()


def test_the_freshness_memo_ignores_a_leftover_local_file_in_external_59(
        tmp_path, monkeypatch):
    """[1.0.0.59] openai's second variant: in EXTERNAL mode the reads
    ride the server, and a LEFTOVER local file (a file-mode install's
    old db) must never lend its frozen stat to a server-backed read —
    the TTL bucket owns external mode REGARDLESS of any local file's
    existence (the 57 shape only reached the TTL when the stat
    FAILED, so a leftover file silently froze the memo while
    PostgreSQL moved)."""
    import data_sources._base.catalog as _catalog
    import skills._freshness as fr

    p = tmp_path / "leftover.db"
    p.write_bytes(b"")
    monkeypatch.setattr(_catalog, "db_source",
                        lambda: ("external", "pg://fake"))
    sig_a = fr._freshness_memo_sig(p)
    assert sig_a[0] == "ttl", sig_a
    p.write_bytes(b"x" * 512)          # the local file MOVES — ttl stays
    sig_b = fr._freshness_memo_sig(p)
    assert sig_b[0] == "ttl", sig_b
    monkeypatch.setattr(_catalog, "db_source",
                        lambda: ("file", None))
    sig_c = fr._freshness_memo_sig(p)
    assert not isinstance(sig_c, tuple) or sig_c[0] != "ttl", sig_c
    assert sig_c[0] == p.stat().st_mtime_ns, (
        "file mode keeps the stat signature (the memo's own contract)")


def test_the_contas_probe_is_quiet_for_the_six_54(monkeypatch, tmp_path):
    """[1.0.0.54] THE QUIET PROBE (the user's own docker log —
    ``ERROR: relation "contas" does not exist … SELECT
    MAX(data_fim_exerc) as max_date FROM contas`` on every company
    page): only DFP and ITR carry a contas table, but the walk probed
    ALL EIGHT sources — PostgreSQL LOGS the failed statement, so the
    six contas-less sources answered six server-side ERROR lines per
    page load (SQLite answered the miss silently). The six answer ""
    without even OPENING a connection now, and dfp/itr pre-check the
    table through the compat sqlite_master BEFORE the MAX — a
    not-yet-synced db reads "" quietly, never a server-side ERROR
    the app would only catch client-side."""
    import sqlite3

    import data_sources.cvm._db as cvmdb
    import skills._freshness as fresh

    # the counting seam — the six must never even OPEN a connection
    opens: list[str] = []
    real_open = fresh._open_ro

    def _counting_open(p):
        opens.append(str(p))
        return real_open(p)

    monkeypatch.setattr(fresh, "_open_ro", _counting_open)

    six = ["fre", "ipe", "cad", "vlmo", "cgvn", "fca"]
    # a dfp WITH the contas table (the MAX answers), an itr WITHOUT
    # one (the pre-check reads "" — never a raised probe)
    dfp = tmp_path / "dfp.db"
    con = sqlite3.connect(str(dfp))
    con.execute("CREATE TABLE contas (data_fim_exerc TEXT)")
    con.execute("INSERT INTO contas VALUES ('2024-12-31')")
    con.commit()
    con.close()
    itr = tmp_path / "itr.db"
    con = sqlite3.connect(str(itr))
    con.execute("CREATE TABLE other (x INTEGER)")
    con.commit()
    con.close()
    for name in six:
        (tmp_path / f"{name}.db").write_bytes(b"")

    for name in ["dfp", "itr"] + six:
        monkeypatch.setattr(
            cvmdb, f"{name}_db_path",
            lambda n=name: tmp_path / f"{n}.db", raising=True)

    out = fresh.get_last_synced_period()
    # the six answer "" and never open a connection (no query at all
    # — the server log stays clean in BOTH modes)
    assert all(out.get(n) == "" for n in six), out
    assert set(opens) == {str(dfp), str(itr)}, opens
    # the contas-carrying dfp answers its MAX; the table-less itr is
    # quiet too (the sqlite_master pre-check owns the miss)
    assert out.get("dfp") == "2024-12-31", out
    assert out.get("itr") == "", out


def test_the_failed_dividends_marker_reads_stale():
    """[1.0.0.11] THE MARKER-STATUS PROBE (the combined review's P1):
    the dividends bulk run's __bulk_run__ marker row decides the
    source's freshness by its OWN status — the ok run's stamp reads
    fresh, the partial/error run's EMPTY synced_at reads stale (the
    newest row exists but carries no moment), so the next sync retries
    the roots that did not land."""
    import sqlite3
    import tempfile
    from pathlib import Path

    from skills._freshness import _check_b3_dividends_freshness
    import data_sources.b3.dividends.catalog as _cat

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "dividends.db"
        conn = sqlite3.connect(str(p))
        conn.execute(
            "CREATE TABLE sync_state (ticker TEXT PRIMARY KEY,"
            " synced_at TEXT, cash_count INTEGER, stock_count INTEGER,"
            " sub_count INTEGER)")
        # an issuer row, then the FAILED marker (empty stamp) — the
        # newest row is the poison marker.
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count)"
            " VALUES ('PETR', '2026-12-17T10:00:00', 1)")
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count)"
            " VALUES ('__bulk_run__', '', 0)")
        conn.commit()
        conn.close()

        old = _cat.db_path
        _cat.db_path = lambda: p
        try:
            # the failed marker: the source reads STALE ("") even
            # though rows exist — the retry is armed.
            assert _check_b3_dividends_freshness() == ""
        finally:
            _cat.db_path = old

        # the ok stamp: the same probe reads the run's moment.
        conn = sqlite3.connect(str(p))
        conn.execute(
            "UPDATE sync_state SET synced_at = '2026-12-17T12:00:00'"
            " WHERE ticker = '__bulk_run__'")
        conn.commit()
        conn.close()
        _cat.db_path = lambda: p
        try:
            assert _check_b3_dividends_freshness() == "2026-12-17T12:00:00"
        finally:
            _cat.db_path = old


def test_a_per_company_row_after_a_failed_bulk_still_reads_stale():
    """[1.0.0.12] THE PROBE'S NEWEST-MARKER RULE (deepseek's 1.0.0.12
    MEDIUM): the old probe read the LAST row whatever it was — a
    failed bulk run's poison marker followed by ANY per-company sync
    (a PETR4 row with its own timestamp) made the LAST row read
    fresh: the source answered FRESH for 24h while most roots never
    landed. The probe now finds the NEWEST __bulk_run__ row
    explicitly — the marker's own status decides whenever one exists
    at all (a marker-less DB keeps the legacy last-row read)."""
    import sqlite3
    import tempfile
    from pathlib import Path

    from skills._freshness import _check_b3_dividends_freshness
    import data_sources.b3.dividends.catalog as _cat

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "dividends.db"
        conn = sqlite3.connect(str(p))
        conn.execute(
            "CREATE TABLE sync_state (ticker TEXT PRIMARY KEY,"
            " synced_at TEXT, cash_count INTEGER, stock_count INTEGER,"
            " sub_count INTEGER)")
        # a failed bulk run's poison marker …
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count)"
            " VALUES ('__bulk_run__', '', 0)")
        # … and a LATER per-company sync — the row the OLD probe read
        # as the source's freshness (the bug).
        conn.execute(
            "INSERT INTO sync_state (ticker, synced_at, cash_count)"
            " VALUES ('PETR4', '2026-12-17T15:00:00', 2)")
        conn.commit()
        conn.close()

        old = _cat.db_path
        _cat.db_path = lambda: p
        try:
            # the marker's empty stamp decides — the per-company row
            # never masks the failed bulk run.
            assert _check_b3_dividends_freshness() == ""
        finally:
            _cat.db_path = old

        # an OK marker after the per-company row: the run's moment
        # owns the answer (the newest marker, not the newest row).
        conn = sqlite3.connect(str(p))
        conn.execute(
            "INSERT OR REPLACE INTO sync_state (ticker, synced_at,"
            " cash_count) VALUES ('__bulk_run__',"
            " '2026-12-17T16:00:00', 0)")
        conn.commit()
        conn.close()
        _cat.db_path = lambda: p
        try:
            assert _check_b3_dividends_freshness() == \
                "2026-12-17T16:00:00"
        finally:
            _cat.db_path = old


# ── [1.0.0.13] THE THREE-WAY VERDICT — partial is not FALHOU ──────────────────


def test_the_partial_and_degraded_verdicts_are_their_own_states():
    """[1.0.0.13] the user's report (the b3_dividends breaker logs:
    "sync_all done: 2 ok, 16 degraded, 0 errors" → "sincronização
    FALHOU"; "making it abort after 15 will always result in
    failure"): the sync box's verdict mapper used to branch on
    status=="ok" alone — everything else was FALHOU, so a PARTIAL run
    (data landed; the source answered its known-degraded payload for
    the rest) and a DDM degraded-snapshot answer both wore the failed
    face. The mapper now owns the three-way verdict; this pin walks
    the mapper's own branch table through a stub _run_bulk_sync /
    _trigger_sync (no engine, no network)."""
    import threading
    from webui.services import sync as sync_mod
    from webui.services.sync import SyncService

    verdicts: list[tuple[str, str, str]] = []   # (event, level, line)

    class _Svc(SyncService):
        """The service's own lifecycle with the engine stubbed — the
        verdict branch table is the contract under pin."""
        def _run_bulk_sync(self, job_id, source):
            return self._stub_result

        def _publish(self, msg):
            if msg.get("event", "").startswith("sync.") and \
                    msg["event"] != "sync.started":
                verdicts.append((msg["event"], "", ""))

        def _finish_job(self, job_id, source, status, message):
            verdicts.append(("job:" + status, "", message))

    def _run(stub):
        svc = _Svc.__new__(_Svc)
        svc._stub_result = stub
        # the syslog capture (the PARCIAL/DEGRADADA lines' own level)
        import webui.services.syslog as _sl
        logged = []
        real_log = _sl.SystemLog.log
        _sl.SystemLog.log = staticmethod(
            lambda level, src, msg: logged.append((level, msg)))
        try:
            svc._run_sync("j1", "b3_dividends")
        finally:
            _sl.SystemLog.log = real_log
        return logged

    # (a) PARTIAL — the dividends bulk's shape: some ok, the breaker
    # aborted the rest; the verdict is PARCIAL with the counts, never
    # FALHOU, never "concluída"
    logged = _run({"status": "partial", "source": "b3_dividends",
                   "result": {"status": "partial", "ok": 2,
                              "degraded": 16, "errors": 0, "total": 1334,
                              "detail": "circuit breaker: 15…"}})
    evs = [v[0] for v in verdicts]
    assert "sync.partial" in evs and "sync.failed" not in evs
    assert "job:partial" in evs and "job:failed" not in evs
    assert "job:completed" not in evs
    assert any(level == "warning" and "PARCIAL" in msg
               and "2 ok" in msg and "16 degradados" in msg
               for level, msg in logged), logged

    verdicts.clear()

    # (b) DDM DEGRADED — top-level ok, the inner result's degraded
    # flag (the snapshot verdict): DEGRADADA with the note
    logged = _run({"status": "ok", "source": "ddm-focus",
                   "result": {"status": "ok", "rows": 0, "degraded": True,
                              "note": "desafio WAF persistente — nada "
                                      "re-gravado"}})
    evs = [v[0] for v in verdicts]
    assert "sync.partial" in evs and "sync.failed" not in evs
    assert "job:partial" in evs
    assert any(level == "warning" and "DEGRADADA" in msg
               and "nada re-gravado" in msg
               for level, msg in logged), logged

    verdicts.clear()

    # (c) a REAL error keeps FALHOU — the honest error verdict stays
    logged = _run({"status": "error", "source": "ddm-focus",
                   "result": {"status": "error", "error": "x"}})
    evs = [v[0] for v in verdicts]
    assert "sync.failed" in evs and "sync.partial" not in evs
    assert "job:failed" in evs
    assert any(level == "error" and "FALHOU" in msg
               for level, msg in logged), logged


# ── [1.0.0.44] THE DIRECT-WRITE VERDICT — external mode's own contract ───────

def test_the_direct_write_verdict_skips_the_push(monkeypatch):
    """[1.0.0.44] THE USER'S OWN ARCHITECTURE ("from the moment we
    select external and set db… the external db will be the only and
    truth place for data"): with the writes aimed at the server the
    engines themselves wrote PostgreSQL directly — there is NOTHING
    to push (the files never moved), so the verdict carries the
    honest "gravado direto no servidor" note and the staging push
    NEVER runs. ``WEBUI_DB_WRITE=file`` keeps 43's files+push
    contract — the recovery door still pushes."""
    import threading
    from webui.services.sync import SyncService

    pushes: list[str] = []

    class _Svc(SyncService):
        def _run_bulk_sync(self, job_id, source):
            return {"status": "ok", "source": source,
                    "result": {"status": "ok", "rows": 1}}

        def _publish(self, msg):
            pass

        def _finish_job(self, job_id, source, status, message):
            pushes.append(("job", status, message))

        def _external_push(self, job_id, source, since):
            pushes.append(("push", source, ""))
            return " · cópia enviada"

    def _run(direct: bool) -> list[tuple]:
        pushes.clear()
        from webui.services import external_push as _ep
        monkeypatch.setattr(_ep, "external_direct_writes",
                            lambda: direct)
        svc = _Svc.__new__(_Svc)
        svc._run_sync("j1", "b3_dividends")
        return list(pushes)

    # (a) DIRECT WRITES — the default in external mode: the honest
    # note rides the verdict, the staging push NEVER runs
    out = _run(direct=True)
    assert out and out[0][0] == "job" and out[0][1] == "completed", out
    assert "gravado direto no servidor" in out[0][2], out
    assert not any(p[0] == "push" for p in out), out

    # (b) THE RECOVERY DOOR (WEBUI_DB_WRITE=file): 43's contract —
    # the files the sync wrote ride the staging push after the verdict
    out = _run(direct=False)
    job = [p for p in out if p[0] == "job"]
    assert job and job[0][1] == "completed", out
    assert "cópia enviada" in job[0][2], out
    assert any(p[0] == "push" for p in out), out


# ── [1.0.0.30] THE BRIDGE'S OWN INCREMENTAL WALK ──────────────────────────────

def test_the_bridge_bulk_walk_skips_fresh_tickers(monkeypatch):
    """[1.0.0.30] THE USER'S ASK ("everything wasn't updated from one
    day to the other — isn't there a way to fetch just what changed,
    instead of syncing all one by one every time?"): the bulk walk
    re-linked ALL ~819 tickers with force=True on every stale pass —
    each ticker's dividends ensure re-fetched (the ~14-minute
    [b3_div] Fetching storm). The incremental walk SKIPS tickers
    whose ticker_map.synced_at is <24h and walks only what changed;
    force=True keeps the full door. The __bulk_run__ marker stamps
    the pass itself."""
    import sqlite3
    import tempfile
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "bridge.db"
        conn = sqlite3.connect(str(p))
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS ticker_map (
            ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
            trading_name TEXT, cnpj TEXT, denom_social TEXT,
            denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
            tp_merc TEXT, synced_at TEXT);
        CREATE TABLE IF NOT EXISTS sync_log (
            synced_at TEXT, ticker TEXT, action TEXT,
            cd_cvm TEXT, cnpj TEXT, detail TEXT);
        """)
        now = datetime.now(timezone.utc)
        fresh = (now - timedelta(hours=2)).isoformat()
        stale = (now - timedelta(days=3)).isoformat()
        for tk in ("FRES1", "FRES2"):
            conn.execute(
                "INSERT INTO ticker_map (ticker, synced_at) "
                "VALUES (?, ?)", (tk, fresh))
        conn.execute("INSERT INTO ticker_map (ticker, synced_at) "
                     "VALUES ('STAL1', ?)", (stale,))
        conn.commit()
        conn.close()

        old_path = _cat.db_path
        _cat.db_path = lambda: p
        # the engine's own connect (which resolves db_path() per call)
        # follows the patched path — the read-only _fresh_tickers read
        # and the marker's write both land on the temp db
        monkeypatch.setattr(
            se, "connect",
            lambda read_only=True: _cat.connect(read_only=read_only),
            raising=False)
        try:
            walked = []

            def _fake_sync_one(ticker, force, trace_id="",
                               light=False, ensure_force=None):
                walked.append((ticker, force, ensure_force))
                return {"status": "ok", "ticker": ticker}

            monkeypatch.setattr(se, "_sync_one", _fake_sync_one)
            monkeypatch.setattr(
                se, "_bulk_targets",
                lambda: (["FRES1", "FRES2", "STAL1"], False))
            # [1.0.0.51] the cad-available gate — the pin's universe
            # has no cad.db, and a healthy-pass stamp now requires one
            monkeypatch.setattr(se, "_cad_source_available",
                                lambda: True, raising=False)

            r = se.sync_all(force=False)
            # ONLY the stale ticker walks — and its dividends ensure
            # rides INCREMENTAL (ensure_force=False), never the
            # re-fetch storm
            assert [w[0] for w in walked] == ["STAL1"], (
                "the <24h links skip; only what changed walks")
            assert all(w[1] is True for w in walked), (
                "a CHOSEN ticker relinks with force=True (the map row "
                "needs the overwrite)")
            assert all(w[2] is False for w in walked), (
                "the dividends ensure rides incremental — b3_div's "
                "own per-root cache decides, never a forced re-fetch")
            assert r["skipped_fresh"] == 2 and r["walked"] == 1
            assert r["status"] == "ok"

            # the pass-level marker row: the source freshness answers
            # the PASS (a no-op-all-fresh pass is honestly fresh)
            c = sqlite3.connect(str(p))
            row = c.execute(
                "SELECT synced_at FROM sync_log WHERE ticker = "
                "'__bulk_run__' ORDER BY rowid DESC LIMIT 1").fetchone()
            assert row and row[0], "the ok pass stamps its moment"
            c.close()

            # force=True keeps the full door — everything walks
            walked.clear()
            r = se.sync_all(force=True)
            assert len(walked) == 3 and r["skipped_fresh"] == 0, (
                "the manual force door still walks the whole universe")
        finally:
            _cat.db_path = old_path


def test_the_bridge_bulk_marker_decides_the_sources_freshness():
    """[1.0.0.30] THE MARKER-AWARE PROBE (the mirror of b3_dividends'
    1.0.0.10→12 probe — deepseek's own finding, ported to the bridge):
    the incremental pass skips fresh tickers (no per-ticker log
    rows), so the LAST row is a poor verdict — an all-fresh no-op
    pass would read stale forever (re-triggering every startup/
    schedule), and a per-ticker sync after a FAILED bulk would mask
    the poison. The NEWEST __bulk_run__ marker decides whenever one
    exists; a marker-less db keeps the legacy last-row read."""
    import sqlite3
    import tempfile
    from pathlib import Path
    from skills._freshness import get_freshness
    import data_sources.cvm._db as _cvmdb

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "cvm" / "bridge.db"
        p.parent.mkdir(parents=True)

        def _mk(rows):
            conn = sqlite3.connect(str(p))
            conn.execute(
                "CREATE TABLE IF NOT EXISTS sync_log (synced_at TEXT,"
                " ticker TEXT, action TEXT, cd_cvm TEXT, cnpj TEXT,"
                " detail TEXT)")
            for row in rows:
                conn.execute(
                    "INSERT INTO sync_log (synced_at, ticker, action)"
                    " VALUES (?, ?, 'x')", row)
            conn.commit()
            conn.close()

        old = _cvmdb.bridge_db_path
        _cvmdb.bridge_db_path = lambda: p
        try:
            # (1) the ok marker — the pass's own moment is the verdict
            _mk([("2026-12-22T10:00:00", "PETR4"),
                 ("2026-12-22T11:00:00", "__bulk_run__")])
            assert get_freshness()["bridge"] == "2026-12-22T11:00:00"

            # (2) the POISON marker — a failed-majority pass writes the
            # EMPTY stamp: stale, whatever per-ticker rows sit under it
            _mk([("2026-12-22T11:00:00", "__bulk_run__"),
                 ("", "__bulk_run__"),
                 ("2026-12-22T13:00:00", "VALE5")])
            assert get_freshness()["bridge"] == "", (
                "a per-ticker sync after a failed bulk must NOT mask "
                "the poison marker (the newest marker decides)")

            # (3) the LEGACY shape — no marker at all: the last row's
            # own stamp answers (the pre-1.0.0.30 behavior)
            p.unlink()
            _mk([("2026-12-22T09:00:00", "PETR4")])
            assert get_freshness()["bridge"] == "2026-12-22T09:00:00"
        finally:
            _cvmdb.bridge_db_path = old


def test_the_bridge_majority_gate_openais_p2_1(monkeypatch):
    """[1.0.0.31] openai's P2-1 — THE OK GATE IS A REAL MAJORITY: the
    1.0.0.30 rule ``errors < len(walked)`` stamped the pass fresh with
    ONE healthy answer out of 819 (the marker meant "not everything
    failed", not "the majority succeeded"). The strict majority
    ``errors * 2 < walked`` decides now: 1 success + 818 errors writes
    the EMPTY marker (stale — the next pass retries), a majority-OK
    pass stamps, and the marker's detail row carries the counts."""
    import sqlite3
    import tempfile
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "bridge.db"
        conn = sqlite3.connect(str(p))
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS ticker_map (
            ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
            trading_name TEXT, cnpj TEXT, denom_social TEXT,
            denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
            tp_merc TEXT, synced_at TEXT);
        CREATE TABLE IF NOT EXISTS sync_log (
            synced_at TEXT, ticker TEXT, action TEXT,
            cd_cvm TEXT, cnpj TEXT, detail TEXT);
        """)
        conn.commit()
        conn.close()

        old_path = _cat.db_path
        _cat.db_path = lambda: p
        monkeypatch.setattr(
            se, "connect",
            lambda read_only=True: _cat.connect(read_only=read_only),
            raising=False)
        try:
            def _bulk(statuses):
                """A pass over 819 tickers where the i-th _sync_one
                answer is statuses[i]; returns (result, marker row)."""
                # patch the marker clock so the stamp is deterministic
                monkeypatch.setattr(se, "_now",
                                    lambda: "2026-12-23T10:00:00")
                calls = {"n": 0}

                def _fake_sync_one(ticker, force, trace_id="",
                                   light=False, ensure_force=None):
                    i = calls["n"]
                    calls["n"] += 1
                    return {"status": statuses[i], "ticker": ticker}

                monkeypatch.setattr(se, "_sync_one", _fake_sync_one)
                monkeypatch.setattr(
                    se, "_bulk_targets",
                    lambda: ([f"T{i:03d}" for i in range(len(statuses))],
                             False))
                monkeypatch.setattr(se, "_fresh_tickers", lambda t, **k: set())
                # [1.0.0.51] the cad-available gate — healthy cad in
                # the pin's universe (the majority gate answers alone)
                monkeypatch.setattr(se, "_cad_source_available",
                                    lambda: True, raising=False)
                r = se.sync_all(force=False)
                c = sqlite3.connect(str(p))
                row = c.execute(
                    "SELECT synced_at, detail FROM sync_log WHERE ticker ="
                    " '__bulk_run__' ORDER BY rowid DESC LIMIT 1"
                ).fetchone()
                c.close()
                return r, row

            # THE OPENAI SCENARIO: 1 linked / 818 errors — the 1.0.0.30
            # gate stamped this fresh (errors=818 < walked=819). The
            # majority gate must write the EMPTY poison marker instead.
            statuses = ["ok"] + ["error"] * 818
            r, row = _bulk(statuses)
            assert r["status"] == "error" and r["ok"] is False, (
                "1 linked / 818 errors is a FAILED pass, not fresh")
            assert row is not None and row[0] == "", (
                "the majority-failed pass writes the EMPTY marker (the "
                "source reads stale and the next pass retries)")
            assert "errors=818" in (row[1] or ""), (
                "the marker's detail row carries the counts — the pass "
                "says WHY, not just when")

            # a majority-OK pass (547 ok / 272 errors) stamps fresh
            statuses = ["ok"] * 547 + ["error"] * 272
            r, row = _bulk(statuses)
            assert r["status"] == "ok" and row[0] == "2026-12-23T10:00:00"

            # the honest boundary: exactly half errors is NOT a majority
            r, row = _bulk(["ok", "error"])
            assert r["ok"] is False and row[0] == ""
        finally:
            _cat.db_path = old_path


def test_the_bridge_no_cvm_error_tail_never_stamps_nor_wipes(
        monkeypatch, tmp_path):
    """[1.0.0.31] z.ai's P3-2 — THE ERROR TAIL: the no_cvm path used to
    upsert synced_at=now and RETURN error, so a FAILED ticker read
    fresh for 24h (a transient dividends outage hid exactly when a
    retry was the honest answer) — and a FORCED relink that hit the
    tail OVERWROTE an existing linked row with the empty partial (a
    transient outage wiped the map). The tail now: a row exists -> its
    data survives untouched; no row -> a synced_at="" partial (stale
    by definition, retried by the next pass)."""
    import sqlite3
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    # an EXISTING linked row — the forced relink must not destroy it
    conn.execute(
        "INSERT INTO ticker_map (ticker, cd_cvm, cnpj, synced_at) "
        "VALUES ('LINK1', '9512', '33000167000101', '2020-01-01T00:00:00')")
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    # the no_cvm tail: FCA miss, dividends error, ISIN fallback miss
    monkeypatch.setattr(se, "_try_fca_resolution",
                        lambda ticker: {})
    monkeypatch.setattr(se, "_ensure_dividends",
                        lambda *a, **k: ("", "", "error", "locked"))
    monkeypatch.setattr(se, "_try_isin_fallback",
                        lambda ticker, trace_id="", light=False: {})
    try:
        # (1) forced relink of the LINKED ticker: error tail, row intact
        r = se._sync_one("LINK1", force=True, trace_id="")
        assert r["status"] == "error"
        c = sqlite3.connect(str(p))
        row = c.execute(
            "SELECT cd_cvm, cnpj, synced_at FROM ticker_map WHERE "
            "ticker='LINK1'").fetchone()
        c.close()
        assert row == ("9512", "33000167000101", "2020-01-01T00:00:00"), (
            "a failed relink never wipes a linked row's data")

        # (2) an unknown ticker: the diagnostic partial, UNSTAMPED —
        # _fresh_tickers must read it STALE (the retry contract)
        r = se._sync_one("NEW01", force=True, trace_id="")
        assert r["status"] == "error"
        c = sqlite3.connect(str(p))
        row = c.execute(
            "SELECT synced_at FROM ticker_map WHERE ticker='NEW01'"
        ).fetchone()
        c.close()
        assert row is not None and row[0] == "", (
            "the no_cvm partial carries synced_at='' — stale by "
            "definition, never fresh-for-24h")
        assert "NEW01" not in se._fresh_tickers(["NEW01"]), (
            "the failed ticker retried on the next pass")
    finally:
        _cat.db_path = old_path


def test_the_bridge_single_ticker_skip_is_age_aware(monkeypatch, tmp_path):
    """[1.0.0.31] openai's P2-2 — AGE-AWARE, not EXISTS-aware: the
    per-ticker door (the skills path rides force=False) skipped ANY
    ticker with a row whatever its age — "ensure bridge freshness" on
    a years-old link was answered "skipped". A FRESH row skips; an
    OLD row re-walks; a FUTURE stamp reads stale (openai's P2-4 tail)."""
    import sqlite3
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    now = datetime.now(timezone.utc)
    conn.execute("INSERT INTO ticker_map (ticker, cd_cvm, synced_at) "
                 "VALUES ('FRSH1', '1', ?)",
                 ((now - timedelta(hours=2)).isoformat(),))
    conn.execute("INSERT INTO ticker_map (ticker, cd_cvm, synced_at) "
                 "VALUES ('OLD01', '2', ?)",
                 ((now - timedelta(days=400)).isoformat(),))
    conn.execute("INSERT INTO ticker_map (ticker, cd_cvm, synced_at) "
                 "VALUES ('FUTU1', '3', ?)",
                 ((now + timedelta(days=2)).isoformat(),))
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    walked: list[str] = []
    monkeypatch.setattr(se, "_try_fca_resolution",
                        lambda ticker: (walked.append(ticker) or {}))
    # [1.0.0.32] HERMETIC (the suite-size round): the walk used to run
    # the REAL _ensure_dividends — a network call the door test never
    # meant to make (15s of connection timeouts on a blocked sandbox,
    # flake-shaped durations on CI). The stub answers the honest
    # offline error; the door semantics are the whole test.
    monkeypatch.setattr(se, "_ensure_dividends",
                        lambda *a, **k: ("", "", "error", "offline"))
    try:
        r = se._sync_one("FRSH1", force=False, trace_id="")
        assert r["status"] == "skipped" and not walked, (
            "a fresh link skips — the incremental contract")
        r = se._sync_one("OLD01", force=False, trace_id="")
        assert walked == ["OLD01"], (
            "an OLD link re-walks on force=False — the skills "
            "ensure-freshness door is age-aware now")
        r = se._sync_one("FUTU1", force=False, trace_id="")
        assert walked == ["OLD01", "FUTU1"], (
            "a future stamp reads STALE (a clock-skewed write is "
            "never 'fresh for longer than the skew')")
    finally:
        _cat.db_path = old_path


def test_the_bridge_no_cad_error_tail_never_stamps_nor_wipes(
        monkeypatch, tmp_path):
    """[1.0.0.32] z.ai's P1-1 — THE CAD TAIL'S MISS-vs-ERROR SPLIT: the
    _cad_lookup swallow turned a locked cad.db (the concurrent CAD
    sync's DELETE+INSERT window — "Sincronizar tudo" runs the two
    sources in parallel) into a MISS, and the no_cad tail then WIPED
    the linked row's cnpj/names/sector, stamped it fresh for the TTL
    and reported ok — the degradation locked itself in for 24h. The
    lookup RAISES now; the error tail never stamps, never wipes, and
    reports the honest ERROR (the majority gate keeps the source
    retryable). A GENUINE miss takes the row-exists rule too: the
    partial is written only when no row exists, and an existing row
    keeps its data (the old upsert wiped a linked row to
    cd_cvm-only)."""
    import sqlite3
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    # an EXISTING linked row — a transient CAD failure must not
    # destroy it (the z.ai RAN repro: cnpj/denom/setor wiped to '')
    conn.execute(
        "INSERT INTO ticker_map (ticker, cd_cvm, cnpj, denom_social, "
        "setor_ativ, synced_at) VALUES ('LINK1', '1023', "
        "'33000167000101', 'PETRO TESTE', 'Petróleo e Gás', "
        "'2020-01-01T00:00:00')")
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    # reach step 4: FCA miss, dividends answers a cd_cvm
    monkeypatch.setattr(se, "_try_fca_resolution",
                        lambda ticker: {})
    monkeypatch.setattr(se, "_ensure_dividends",
                        lambda *a, **k: ("1023", "PETR4", "ok", ""))

    def _row():
        c = sqlite3.connect(str(p))
        r = c.execute(
            "SELECT cd_cvm, cnpj, denom_social, setor_ativ, synced_at "
            "FROM ticker_map WHERE ticker=?", ("LINK1",)).fetchone()
        c.close()
        return r

    try:
        # (1) the TRANSIENT failure: the lookup RAISES — error answer,
        # row preserved, never stamped
        def _boom(cd_cvm):
            raise RuntimeError("database is locked")
        monkeypatch.setattr(se, "_cad_lookup", _boom)
        r = se._sync_one("LINK1", force=True, trace_id="")
        assert r["status"] == "error" and r.get("step") == "cad", r
        assert _row() == ("1023", "33000167000101", "PETRO TESTE",
                          "Petróleo e Gás", "2020-01-01T00:00:00"), (
            "a locked cad.db must not wipe the linked row")

        # (2) the same failure on an unknown ticker: a partial only
        # when NO row exists — synced_at='' (stale, retried)
        r = se._sync_one("NEW01", force=True, trace_id="")
        assert r["status"] == "error"
        c = sqlite3.connect(str(p))
        row = c.execute("SELECT synced_at FROM ticker_map WHERE "
                        "ticker='NEW01'").fetchone()
        c.close()
        assert row is not None and row[0] == ""
        assert "NEW01" not in se._fresh_tickers(["NEW01"])

        # (3) the GENUINE miss over the linked row: ok + warning, but
        # the row keeps its data (the 1.0.0.31 upsert wiped it to
        # cd_cvm-only on every re-walk)
        monkeypatch.setattr(se, "_cad_lookup", lambda cd_cvm: None)
        r = se._sync_one("LINK1", force=True, trace_id="")
        assert r["status"] == "ok" and "warning" in r, r
        assert _row() == ("1023", "33000167000101", "PETRO TESTE",
                          "Petróleo e Gás", "2020-01-01T00:00:00"), (
            "a genuine CAD miss never wipes a linked row either")

        # (4) the genuine miss on an unknown ticker: the partial,
        # UNSTAMPED (the next pass retries — z.ai's fix (b))
        r = se._sync_one("NEW02", force=True, trace_id="")
        assert r["status"] == "ok"
        c = sqlite3.connect(str(p))
        row = c.execute("SELECT synced_at FROM ticker_map WHERE "
                        "ticker='NEW02'").fetchone()
        c.close()
        assert row is not None and row[0] == ""
        assert "NEW02" not in se._fresh_tickers(["NEW02"])
    finally:
        _cat.db_path = old_path


def test_the_bridge_marker_refuses_a_missing_cad_51(monkeypatch, tmp_path):
    """[1.0.0.51] openai's P2 on the 50 reviews — THE CROSS-CHAIN RACE'S
    ENGINE HALF: the strict majority counted every no_cad WARNING as
    healthy, so a bridge pass that linked against a MISSING/EMPTY
    cad.db (the listados chain reaching bridge while the CVM chain
    was still walking dfp/itr) stamped the source fresh and the
    stale-only scheduler skipped the retry. A pass whose cad source
    was not available does NOT stamp, whatever the counts say."""
    import sqlite3
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    try:
        monkeypatch.setattr(se, "_now",
                            lambda: "2026-12-29T10:00:00")
        monkeypatch.setattr(se, "_bulk_targets",
                            lambda: (["T001", "T002"], False))
        monkeypatch.setattr(se, "_fresh_tickers",
                            lambda t, **k: set())
        monkeypatch.setattr(se, "_sync_one",
                            lambda *a, **k: {"status": "ok"})
        # every link answered ok — but cad.db is MISSING: no stamp
        monkeypatch.setattr(se, "_cad_source_available",
                            lambda: False, raising=False)
        r = se.sync_all(force=False)
        assert r["status"] == "error" and r["ok"] is False, r
        c = sqlite3.connect(str(p))
        row = c.execute(
            "SELECT synced_at, detail FROM sync_log WHERE ticker ="
            " '__bulk_run__' ORDER BY rowid DESC LIMIT 1").fetchone()
        c.close()
        assert row is not None and row[0] == "", (
            "a pass over a missing cad.db writes the EMPTY marker — "
            "the source stays stale and the next pass retries")
        assert "cad.db ausente" in (row[1] or ""), row
    finally:
        _cat.db_path = old_path


def test_the_bridge_single_ticker_door_follows_the_caller_ttl(
        monkeypatch, tmp_path):
    """[1.0.0.32] z.ai's P3-4 — THE DOOR'S TTL: the per-ticker skip
    used the fixed 24h default, so the skills path (force=False)
    answered "skipped" for an 8h-old link while the user's
    sync.stale_hours said 6h — the bulk filter and the door disagreed
    on cadence. ``ttl_hours`` rides the door now: the SAME 8h link
    skips under a 48h window and re-walks under a 6h one."""
    import sqlite3
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    now = datetime.now(timezone.utc)
    conn.execute("INSERT INTO ticker_map (ticker, cd_cvm, synced_at) "
                 "VALUES ('AGE08', '1', ?)",
                 ((now - timedelta(hours=8)).isoformat(),))
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    walked: list[str] = []
    monkeypatch.setattr(se, "_try_fca_resolution",
                        lambda ticker: (walked.append(ticker) or {}))
    monkeypatch.setattr(se, "_ensure_dividends",
                        lambda *a, **k: ("1023", "TK", "ok", ""))
    monkeypatch.setattr(se, "_cad_lookup", lambda cd_cvm: None)
    try:
        # the default door: 8h < 24h → skipped (the age-aware contract)
        r = se._sync_one("AGE08", force=False, trace_id="")
        assert r["status"] == "skipped" and not walked
        # a WIDER caller window: still skipped
        r = se._sync_one("AGE08", force=False, trace_id="",
                         ttl_hours=48.0)
        assert r["status"] == "skipped" and not walked
        # a TIGHTER caller window (the user's 6h setting): the door
        # OPENS and the walk runs
        r = se._sync_one("AGE08", force=False, trace_id="",
                         ttl_hours=6.0)
        assert walked == ["AGE08"], (
            "the door's TTL follows the caller's setting — an 8h link "
            "re-walks under a 6h window")
    finally:
        _cat.db_path = old_path


def test_the_bridge_bulk_targets_union_with_acoes(monkeypatch, tmp_path):
    """[1.0.0.31] openai's P2-3 — THE UNION READ: the bulk universe
    froze at the first seed (ticker_map or acoes.db); a ticker that
    appeared in acoes.db AFTER the bridge populated was never picked
    up by a bulk pass. The walk now carries map + the acoes rows the
    map doesn't know (the new ones walk on THIS pass)."""
    import sqlite3
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    """)
    conn.execute("INSERT INTO ticker_map (ticker) VALUES ('MAP01')")
    conn.execute("INSERT INTO ticker_map (ticker) VALUES ('MAP02')")
    conn.commit()
    conn.close()

    acoes = Path(tmp_path) / "acoes.db"
    ac = sqlite3.connect(str(acoes))
    ac.execute("CREATE TABLE stocks (ticker TEXT)")
    for tk in ("MAP01", "MAP02", "NOVO1", "NOVO2"):
        ac.execute("INSERT INTO stocks VALUES (?)", (tk,))
    ac.commit()
    ac.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    import data_sources.ddm.acoes.catalog as _acoes_cat
    old_acoes = _acoes_cat.db_path
    _acoes_cat.db_path = lambda: acoes
    try:
        targets, seeded = se._bulk_targets()
        assert seeded is False
        assert targets == ["MAP01", "MAP02", "NOVO1", "NOVO2"], (
            "the union: the map's rows PLUS the acoes rows the map "
            "doesn't know yet — a new acoes ticker walks THIS pass")
        # the empty-map seed keeps its old behavior
        conn = sqlite3.connect(str(p))
        conn.execute("DELETE FROM ticker_map")
        conn.commit()
        conn.close()
        targets, seeded = se._bulk_targets()
        assert seeded is True and set(targets) == {
            "MAP01", "MAP02", "NOVO1", "NOVO2"}
    finally:
        _cat.db_path = old_path
        _acoes_cat.db_path = old_acoes


def test_the_bridge_ttl_follows_the_callers_setting(monkeypatch, tmp_path):
    """[1.0.0.31] openai's P2-4 — THE TTL FOLLOWS THE SETTING: the fixed
    24h per-ticker TTL made a 6h sync.stale_hours a no-op pass every 6
    hours over 24h-fresh links. sync_all(ttl_hours=…) tightens the
    filter; nonsense values fall back to the 24h contract."""
    import sqlite3
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    import data_sources.cvm.bridge.sync_engine as se
    import data_sources.cvm.bridge.catalog as _cat

    p = Path(tmp_path) / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, issuing TEXT, cd_cvm TEXT,
        trading_name TEXT, cnpj TEXT, denom_social TEXT,
        denom_comerc TEXT, sit TEXT, setor_ativ TEXT,
        tp_merc TEXT, synced_at TEXT);
    CREATE TABLE IF NOT EXISTS sync_log (
        synced_at TEXT, ticker TEXT, action TEXT,
        cd_cvm TEXT, cnpj TEXT, detail TEXT);
    """)
    now = datetime.now(timezone.utc)
    # 8h-old link: fresh under the 24h default, STALE under 6h
    conn.execute("INSERT INTO ticker_map (ticker, synced_at) "
                 "VALUES ('EIGH1', ?)",
                 ((now - timedelta(hours=8)).isoformat(),))
    conn.commit()
    conn.close()

    old_path = _cat.db_path
    _cat.db_path = lambda: p
    monkeypatch.setattr(
        se, "connect",
        lambda read_only=True: _cat.connect(read_only=read_only),
        raising=False)
    monkeypatch.setattr(se, "_write_bulk_marker", lambda *a, **k: None)
    walked: list[str] = []

    def _fake_one(ticker, force, trace_id="", light=False,
                  ensure_force=None):
        walked.append(ticker)
        return {"status": "ok", "ticker": ticker}

    monkeypatch.setattr(se, "_sync_one", _fake_one)
    monkeypatch.setattr(
        se, "_bulk_targets", lambda: (["EIGH1"], False))
    try:
        r = se.sync_all(force=False)          # default 24h TTL
        assert r["skipped_fresh"] == 1 and not walked, (
            "an 8h-old link is fresh under the default 24h TTL")
        r = se.sync_all(force=False, ttl_hours=6)
        assert walked == ["EIGH1"], (
            "a 6h ttl walks the 8h-old link — the setting means what "
            "it says now")
        r = se.sync_all(force=False, ttl_hours="not-a-number")
        assert r["skipped_fresh"] == 1, (
            "nonsense values fall back to the 24h contract")
    finally:
        _cat.db_path = old_path


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.32] THE PER-FILE SERIALIZATION, GLOBAL (z.ai's P2-1 + openai's P2 on
# the 1.0.0.31 reviews — the RAN-confirmed double-run and the manual-click hole)
# ═══════════════════════════════════════════════════════════════════════════════

def _wait_until(cond, timeout=8.0):
    import time as _time
    _t0 = _time.monotonic()
    while _time.monotonic() - _t0 < timeout:
        if cond():
            return True
        _time.sleep(0.02)
    return False


def test_a_second_sync_all_never_double_runs_a_file_group(monkeypatch):
    """[1.0.0.32] z.ai's P2-1, RAN-CONFIRMED SHAPE: a second
    "Sincronizar tudo" (double-click, or the scheduler's stale pass
    landing mid-chain) started a SECOND chain thread per file group —
    the 1.0.0.31 lazy registration left the not-yet-reached sources
    unregistered, so chain 2 registered and ran them WHILE chain 1
    was writing the same file. The group is now queued UP FRONT (real
    jobs, visible queue): fire 2 finds every member owned and starts
    NOTHING, and the same-file writers never overlap."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    pair = ["b3-api-lending", "b3-api-lending-balance"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(pair))
    svc = SyncService()
    gate = threading.Event()
    state = {"active": 0, "max": 0, "order": []}
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["order"].append(source)
        gate.wait(timeout=8.0)
        with st_lock:
            state["active"] -= 1
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)
    try:
        r1 = svc.trigger_sync_all(stale_only=False)
        # the chain registered BOTH members before its thread started
        queued = [j for j in svc.all_jobs()
                  if j["source"] in pair and j["status"] == "queued"]
        running = [j for j in svc.all_jobs()
                   if j["source"] in pair and j["status"] == "running"]
        assert len(queued) + len(running) == 2, (
            "the whole group is a visible queue from the first second")
        assert _wait_until(lambda: state["order"]), "chain 1 started"
        # fire 2 while chain 1 holds the file
        r2 = svc.trigger_sync_all(stale_only=False)
        assert r2.get("already_running", 0) == 2, r2
        assert r2.get("started") == [], (
            "a second Sincronizar tudo starts NOTHING when the group "
            "is owned — no second chain, no concurrent same-file writers")
        gate.set()
        assert _wait_until(lambda: sorted(state["order"]) == sorted(pair)), (
            "the one chain walks every member, in order")
        assert state["max"] == 1, (
            "same-file sources never run concurrently")
    finally:
        gate.set()


def test_a_manual_click_waits_for_the_file_instead_of_racing_it(
        monkeypatch):
    """[1.0.0.32] openai's P2 (the manual hole): trigger_sync during a
    chain used to start its own thread that raced the same db file —
    the chain's per-source dedupe never saw it (the chain hadn't
    reached that source), and the 1.0.0.31 "skip if already_running"
    let the chain's NEXT same-file source start beside an outside
    runner. Every dispatch now goes through the FILE lock: the manual
    click's job flips to the honest "Na fila" message and runs when
    the file frees — and the chain's next member waits for IT, never
    races it."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    a, b = "b3-api-lending", "b3-api-lending-balance"
    svc = SyncService()
    gate = threading.Event()
    order: list[str] = []
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            order.append(source)
        gate.wait(timeout=8.0)
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)
    try:
        job_a = svc.trigger_sync(a)          # holds the file
        assert _wait_until(lambda: order == [a])
        job_b = svc.trigger_sync(b)          # same file — must WAIT
        assert not job_b.get("already_running")
        assert _wait_until(lambda: any(
            j["job_id"] == job_b["job_id"] and "Na fila" in j["message"]
            for j in svc.all_jobs())), "the blocked job says so honestly"
        assert order == [a], "the second same-file writer never starts"
        gate.set()
        assert _wait_until(lambda: order == [a, b]), (
            "the waiting writer runs when the file frees")
    finally:
        gate.set()


def test_the_ddm_family_rides_one_chain_49():
    """[1.0.0.49] THE SAME-HOST RULE — the user's own report ("some
    dont update at startup, i have to manually sync"): the boot pass
    fired all eight ddm sources as independent threads and
    dadosdemercado.com.br's WAF rate-limited the burst (the first
    members to land synced fine, the rest answered 403 and stayed
    desatualizado for the day; a manual per-source click works because
    it is ONE fetch). Each ddm source owns its own db file, so the
    per-FILE rule never chained them — they group by HOST now."""
    from webui.services.sync import _shared_db_key
    ddm = [s for s in _SYNC_REGISTRY if s.startswith("ddm-")]
    assert len(ddm) == 8, sorted(ddm)
    keys = {_shared_db_key(s) for s in ddm}
    assert keys == {"host:dadosdemercado.com.br"}, keys
    # [1.0.0.50] the CVM family rides its own host chain now — the
    # portal that actually 403'd (ipe) no longer fires eight
    # concurrent engine groups at boot (openai's P2 on the 49
    # reviews: the stagger reduces the burst but caps nothing)
    cvm = [s for s in _SYNC_REGISTRY if s in {
        "dfp", "itr", "fre", "ipe", "fca", "vlmo", "cgvn", "cad"}]
    assert len(cvm) == 8, sorted(cvm)
    cvm_keys = {_shared_db_key(s) for s in cvm}
    assert cvm_keys == {"host:dados.cvm.gov.br"}, cvm_keys
    # the chain families never collide with each other
    assert cvm_keys != keys


def test_the_b3_portals_ride_one_chain_each_49():
    """[1.0.0.49] THE B3 PORTAL RULES — the boot-burst report's B3
    half: b3_dividends' ~200-root issuer walk, b3-index's
    constituents and b3-isin's ISIN pages all fetch ONE portal
    (sistemaswebb3-listados.b3.com.br) as three independent file
    groups — three concurrent boot threads against one WAF, and the
    dividends walk answered the all-degraded wall → the __bulk_run__
    poison row → "Último Sync —" forever (the user's own page line).
    The fifteen b3-api tables span the per-FILE chains that all
    fetch the ONE BDI portal (arquivos.b3.com.br) — four concurrent
    chains, and the renewals door went quiet mid-chain. Both portals
    group by HOST now: ONE chain each."""
    from webui.services.sync import _shared_db_key
    # the listedCompanies portal — the dividends walk + the index
    # constituents + the ISIN pages ride ONE chain, and [1.0.0.50]
    # THE BRIDGE JOINS THEM (its ISIN pages fetch the same portal —
    # the 49 chain missed it because the source lives under the
    # cvm tree; the boot fired it beside the chain against the
    # same WAF)
    assert _shared_db_key("b3_dividends") == \
        "host:sistemaswebb3-listados.b3.com.br"
    assert _shared_db_key("b3-index") == \
        _shared_db_key("b3_dividends")
    assert _shared_db_key("b3-isin") == \
        _shared_db_key("b3_dividends")
    assert _shared_db_key("bridge") == \
        _shared_db_key("b3_dividends")
    # the BDI portal — every b3-api table (the old per-file keys
    # retired: lending.db × 4 + instruments.db + derivatives_summary.db
    # + extra_catalog.db × 2 all ride ONE chain)
    b3api = [s for s in _SYNC_REGISTRY if s.startswith("b3-api-")]
    assert len(b3api) == 15, sorted(b3api)
    keys = {_shared_db_key(s) for s in b3api}
    assert keys == {"host:arquivos.b3.com.br"}, keys
    # cotahist rides bvmf.bmfbovespa.com.br alone — its own group
    # (a portal no other source touches)
    assert _shared_db_key("cotahist") == "src:cotahist"
    # and the non-portal families keep their own keys
    assert _shared_db_key("sgs") == "src:sgs"
    assert _shared_db_key("anbima-ettj") == "src:anbima-ettj"


def test_the_b3_api_prefix_rule_survives_the_registry_lookup_50():
    """[1.0.0.50] z.ai's F-4 on the 49 reviews — the b3-api chain
    verdict must never depend on the registry/B3_TABLES lookup: an
    exception there de-chained the family into fifteen standalone
    boot threads (the 48 burst, restored by an accident nobody
    sees). The prefix rule answers BEFORE any risky import."""
    import webui.services.sync as syncmod
    from data_sources.b3.api import catalog as b3cat

    # the lookup is genuinely sabotageable — and the answer never
    # moves: the chain key stays the host key whatever it raises
    orig = b3cat.B3_TABLES
    try:
        b3cat.B3_TABLES = None          # any access now raises/misses
        for src in ("b3-api-lending", "b3-api-trades",
                    "b3-api-derivatives-mtm"):
            assert syncmod._shared_db_key(src) == \
                "host:arquivos.b3.com.br", src
    finally:
        b3cat.B3_TABLES = orig


def test_a_manual_click_waits_only_on_its_own_file_50():
    """[1.0.0.50 → 1.0.0.51] THE TWO-KEY SPLIT + THE FAIL-CLOSED
    RESOLUTION: the 49 shape keyed the EXECUTION lock on the host
    key too, so a click on one b3-api table waited behind every
    unrelated member of the arquivos chain while the 49 docstring
    promised the opposite. The keys split:
      · the CHAIN key groups the boot's members by host;
      · the EXEC key a dispatch acquires is per db FILE.
    Same-file sources share one lock (the 31 "database is locked"
    discipline); different-file b3-api sources never serialize each
    other manually.
    [1.0.0.51] TWO CHANGES ON THE 50 REVIEWS:
      · the isin_index.db SEAM (z.ai's P2, RAN): the bridge engine's
        ISIN fallback bulk-writes isin_index.db while b3-isin
        dispatches the same writer — bridge and b3-isin share ONE
        exec key now;
      · the lookup's failure mode FAILS CLOSED (openai's P2): the 50
        fallback to the host key was only safe when EVERY same-file
        sibling also fell back — the MIXED case (lending falling
        back while lending-balance kept the file key) put two
        different locks over one lending.db. A named error, never
        a third lock namespace."""
    from webui.services.sync import _exec_lock_key, _shared_db_key

    # same FILE → same exec lock (lending.db × 4 sources)
    lending = [s for s in _SYNC_REGISTRY if s.startswith("b3-api-lending")]
    assert len(lending) == 4, sorted(lending)
    exec_keys = {_exec_lock_key(s) for s in lending}
    assert len(exec_keys) == 1, exec_keys
    assert exec_keys == {"b3:lending.db"}, exec_keys

    # DIFFERENT files → different exec locks (the manual click
    # never waits on the chain's unrelated members)
    a = _exec_lock_key("b3-api-lending")
    b = _exec_lock_key("b3-api-instruments")
    assert a != b and a != "host:arquivos.b3.com.br", (a, b)
    # ...while their CHAIN key stays the ONE host (the boot's
    # back-to-back discipline is intact)
    assert _shared_db_key("b3-api-lending") == \
        _shared_db_key("b3-api-instruments")

    # the other families keep per-source exec keys
    assert _exec_lock_key("dfp") == "src:dfp"
    assert _exec_lock_key("ddm-juros") == "src:ddm-juros"
    assert _exec_lock_key("b3_dividends") == "src:b3_dividends"

    # [1.0.0.51] the isin_index.db seam — bridge's ISIN fallback and
    # b3-isin write the SAME file, so they share ONE key (they
    # already ride one boot chain; only the manual door was exposed)
    assert _exec_lock_key("bridge") == "b3:isin_index.db"
    assert _exec_lock_key("b3-isin") == "b3:isin_index.db"

    # [1.0.0.51] the resolution FAILS CLOSED — the mixed sabotage:
    # ONLY the lending table leaves the catalog (its sibling
    # instruments keeps its file key): the unresolved source raises
    # the NAMED error, it never borrows a different lock namespace
    import webui.services.sync as syncmod
    from data_sources.b3.api import catalog as b3cat
    orig = b3cat.B3_TABLES
    try:
        b3cat.B3_TABLES = None
        syncmod._EXEC_KEY_CACHE.clear()
        with pytest.raises(syncmod._LockKeyUnresolved):
            _exec_lock_key("b3-api-lending")
        # the dispatch level fails the job HONESTLY (a named error,
        # never a silent wait behind the whole chain)
        svc = syncmod.SyncService()
        j = svc.trigger_sync("b3-api-lending")
        assert j["status"] == "failed", j
        assert "não foi possível resolver o arquivo db" in j["message"], j
        # the same source's dispatch works again once the catalog heals
        b3cat.B3_TABLES = orig
        syncmod._EXEC_KEY_CACHE.clear()
        assert _exec_lock_key("b3-api-lending") == "b3:lending.db"
        # and the MIXED case stays safe: with lending gone from the
        # catalog but instruments present, the sibling keeps its key
        b3cat.B3_TABLES = {
            k: v for k, v in orig.items() if k != "lending"}
        syncmod._EXEC_KEY_CACHE.clear()
        with pytest.raises(syncmod._LockKeyUnresolved):
            _exec_lock_key("b3-api-lending")
        assert _exec_lock_key("b3-api-instruments") == \
            "b3:instruments.db", ("the sibling keeps its own file "
                                  "key — two writers, two locks, one "
                                  "lending.db never happens")
    finally:
        b3cat.B3_TABLES = orig
        syncmod._EXEC_KEY_CACHE.clear()


def test_a_manual_click_promotes_the_queued_chain_member_51(monkeypatch):
    """[1.0.0.51] deepseek's P1 + openai's P2 on the 50 reviews — THE
    QUEUE-DEDUPE WAIT, KILLED: the 50 two-key split freed the manual
    click from the HOST lock, but a click on a member the chain had
    already REGISTERED still met the queue dedupe and waited for the
    chain's sequential turn behind unrelated members. When the
    member's own FILE lock is free, the click PROMOTES the queued
    job to running under its own lock; the chain worker later
    reaches it and SKIPS it — every source runs exactly once."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    pair = ["b3-api-lending", "b3-api-instruments"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(pair))
    svc = SyncService()
    gate = threading.Event()
    instr_gate = threading.Event()
    state = {"active": 0, "max": 0, "runs": []}
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["runs"].append(source)
        if source == "b3-api-lending":
            gate.wait(timeout=8.0)   # the chain's head stays busy
        else:
            # the PROMOTED member runs beside the head and holds its
            # own gate so the assertions read a live "running" job
            instr_gate.wait(timeout=8.0)
        with st_lock:
            state["active"] -= 1
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)
    try:
        r = svc.trigger_sync_all(stale_only=False)
        assert _wait_until(lambda: state["runs"] == ["b3-api-lending"]), (
            "the chain started its head")
        # the manual click on the QUEUED member — its file lock is
        # free (the chain is busy with lending.db, not instruments.db)
        job = svc.trigger_sync("b3-api-instruments")
        assert not job.get("already_running"), job
        assert job.get("status") == "running", job
        assert "adiantado" in job.get("message", ""), job
        # the promoted member RUNS beside the chain's head — the
        # 50 wait-for-the-chain is gone
        assert _wait_until(lambda: sorted(state["runs"]) ==
                           sorted(pair)), state
        assert state["max"] == 2, (
            "the promoted manual run and the chain's head overlapped "
            "on DIFFERENT files (the per-file promise, finally true "
            "for queued members too)")
        instr_gate.set()
        gate.set()
        assert _wait_until(lambda: len(state["runs"]) >= 2)
        import time as _time
        _time.sleep(0.4)
        # ...and the chain SKIPPED the promoted member — no second
        # run, no double sync (the 33 owned-filter discipline rides)
        assert sorted(state["runs"]) == sorted(pair), state
    finally:
        gate.set()
        instr_gate.set()


def test_the_manual_burst_is_one_per_portal_51(monkeypatch):
    """[1.0.0.51] deepseek's P3 + openai's P2 on the 50 reviews — THE
    MANUAL ANTI-BURST SLOT: the two-key split let SEVERAL manual
    clicks on different files of one portal run concurrently ("at
    most one extra connection" was only true for ONE click). Each
    portal host carries a 1-slot manual semaphore now: the chain
    never takes it, so the boot shape stays (chain + at most ONE
    manual connection per portal), and a manual burst self-serializes
    with the honest "Na fila do portal" line."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    pair = ["b3-api-lending", "b3-api-instruments"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(pair))
    svc = SyncService()
    gate = threading.Event()
    state = {"active": 0, "max": 0, "runs": []}
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["runs"].append(source)
        gate.wait(timeout=8.0)
        with st_lock:
            state["active"] -= 1
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)
    try:
        ja = svc.trigger_sync("b3-api-lending")     # different FILES,
        jb = svc.trigger_sync("b3-api-instruments")  # same PORTAL
        assert _wait_until(lambda: state["runs"] == ["b3-api-lending"])
        assert jb.get("job_id") != ja.get("job_id"), (
            "different files are different jobs — the slot never "
            "dedupes, it only paces")
        assert _wait_until(lambda: any(
            j["job_id"] == jb["job_id"] and "Na fila do portal" in
            j["message"] for j in svc.all_jobs())), (
            "the second manual click waits on the portal's slot and "
            "says so honestly")
        assert state["runs"] == ["b3-api-lending"], state
        gate.set()
        assert _wait_until(lambda: sorted(state["runs"]) == sorted(pair))
        assert state["max"] == 1, (
            "one manual connection per portal at a time — the "
            "anti-burst the boot chains already owned")
    finally:
        gate.set()


def test_the_bridge_leg_waits_for_the_cad_leg_51(monkeypatch):
    """[1.0.0.51 → 1.0.0.52] openai's P2 on the 50 reviews — THE
    CROSS-CHAIN BARRIER (the service half): bridge consumes cad's data
    but rides the LISTADOS chain; the two chains dispatched
    independently, so the listados chain could reach bridge while the
    CVM chain was still walking — bridge linked against a
    missing/mid-refresh cad.db.

    [1.0.0.52] TWO HARDENINGS, and this pin grew to pin both: (a) the
    barrier is the WORKER'S OWN PRECONDITION now (inside _run_sync —
    the 51 await lived only in the chain worker, so a manual click or
    a PROMOTED bridge skipped it); this drives the REAL _run_sync with
    only the engines faked (the 51 pin faked _run_sync whole, so it
    could only pin the call it had placed itself — the dead-pin class
    this repo documents). (b) the timeout DEFERS the leg instead of
    running against a mid-refresh cad — the defer has its own pin
    below."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    sources = ["b3_dividends", "bridge", "cad"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(sources))
    # [1.0.0.52] the diet — the poll shrinks (the 51 pin paid the real
    # 1s poll twice per wait: 2.0s of pure sleeping on every run)
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    cad_gate = threading.Event()
    state = {"runs": []}
    st_lock = threading.Lock()

    def _fake_bulk(self, job_id, source):
        with st_lock:
            state["runs"].append(source)      # b3_dividends + bridge
        return {"status": "ok"}

    def _fake_trigger(source):
        with st_lock:
            state["runs"].append(source)      # cad (the CVM chain's leg)
        cad_gate.wait(timeout=8.0)
        return {"status": "ok"}

    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    # [1.0.0.56] the fake cad engine never writes the REAL durable
    # marker (a test db is absent), and the 56 rule consults it after
    # a ledger success — scope the marker fresh here so this pin owns
    # the WAIT mechanics only (the marker's own rule carries its own
    # pins: the old-ledger-success + boot-clean + unparseable-stamp
    # trio)
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: False)
    try:
        svc.trigger_sync_all(stale_only=False)
        assert _wait_until(lambda: set(state["runs"]) ==
                           {"b3_dividends", "cad"}), state
        # bridge has NOT run — the REAL _run_sync's own precondition
        # holds the leg for the cad dependency (the chain no longer
        # owns the wait; the worker does)
        import time as _time
        _time.sleep(0.3)
        assert "bridge" not in state["runs"], state
        cad_gate.set()
        assert _wait_until(lambda: "bridge" in state["runs"]), (
            "the bridge leg runs once the cad leg is terminal")
        assert state["runs"].index("cad") < state["runs"].index("bridge")
    finally:
        cad_gate.set()


def test_the_bridge_leg_defers_when_the_cad_never_lands_52(monkeypatch):
    """[1.0.0.52] openai's P2 on 51 + claude's P3 — THE BARRIER TIMEOUT
    FAILS CLOSED: the 51 wait returned silently after 15 minutes and
    the chain ran bridge anyway — the engine-side availability gate
    checks that CAD EXISTS, not that the refresh FINISHED, so a
    populated-but-still-refreshing cad let bridge stamp its bulk
    marker fresh over mid-refresh data. The timeout now answers a
    verdict, and _run_sync DEFERS the leg: the job fails with the
    named PT-BR line, the engine never runs a byte (the marker is
    never touched), the stale-only pass retries later."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    monkeypatch.setattr(SyncService, "_BARRIER_TIMEOUT_S", 0.15)
    svc = SyncService()
    ran = {"engine": False}
    cad_gate = threading.Event()

    def _fake_trigger(source):
        cad_gate.wait(timeout=8.0)     # cad NEVER lands within the barrier
        return {"status": "ok"}

    def _fake_bulk(self, job_id, source):
        ran["engine"] = True          # bridge's engine — must NOT run
        return {"status": "ok"}

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    try:
        # a MANUAL cad job is live (blocked on its gate) — the
        # registry carries it, so bridge's own precondition sees the
        # dependency as running
        svc.trigger_sync("cad")
        assert _wait_until(lambda: len(
            [j for j in svc.all_jobs()
             if j.get("source") == "cad"
             and j.get("status") == "running"]) >= 1), svc.all_jobs()
        # the manual bridge click — the 51 shape ran it at once
        # against the mid-refresh cad; the 52 precondition waits and
        # DEFERS on the timeout. [1.0.0.53] the defer is its OWN
        # verdict now — "deferred", the retry notice (z.ai's F-7:
        # the 52 shape painted the red FALHOU over a defer-retry).
        job = svc.trigger_sync("bridge")
        jid = job["job_id"]
        assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
            "status") == "deferred"), svc.job_status(jid)
        st = svc.job_status(jid)
        assert "adiado" in st["message"], st
        assert "CAD" in st["message"], st
        assert not ran["engine"], (
            "the deferred leg never ran its engine — the marker stays "
            "untouched and the stale-only pass retries later")
        # the registry is free: a later click can start a fresh job
        # (no 51-class strand — the failed job never blocks)
        cad_gate.set()
    finally:
        cad_gate.set()


def test_a_failed_cad_defers_the_bridge_leg_53(monkeypatch):
    """[1.0.0.53] openai's P1 on the 52 reviews (REJECT, the release
    blocker) — A FAILED CAD SATISFIED THE BARRIER: _finish_job frees
    _running_by_source on EVERY terminal outcome, so a cad whose
    refresh FAILED read "not live" to the barrier, the verdict was
    True, and bridge ran against the populated-but-stale cad.db — the
    bulk marker then stamped the source fresh over data the failed
    refresh never wrote, and the stale-only scheduler skipped the
    very retry that would have relinked it. The barrier answers a
    VERDICT now: a dependency that failed AFTER the bridge job's own
    registration (this pass's leg) defers the bridge — the engine
    never runs a byte, the marker is never touched."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    ran = {"bridge": False}
    st_lock = threading.Lock()

    def _fake_trigger(source):
        # the cad refresh FAILS honestly (a real engine error, the
        # 38 verdict contract — the failure rides the result dict)
        return {"status": "error", "error": "portal 503"}

    def _fake_bulk(self, job_id, source):
        with st_lock:
            ran["bridge"] = True        # bridge's engine — must NOT run
        return {"status": "ok"}

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    # the whole pass: cad fails, bridge's turn reads the terminal ledger
    res = svc.trigger_sync_all(stale_only=False)
    jid = next(j["job_id"] for j in res["started"]
               if j.get("source") == "bridge")
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "deferred"), svc.job_status(jid)
    st = svc.job_status(jid)
    assert "CAD FALHOU" in st["message"], st
    assert not ran["bridge"], (
        "the bridge engine never ran over the failed cad — the marker "
        "stays untouched and the stale-only pass retries the whole leg")
    # the registry is free for a later retry (a manual click is the
    # engine-side availability gate's business — the pass's failed
    # dependency is what defers, never a forever-blocked registry)
    job2 = svc.trigger_sync("bridge")
    assert not job2.get("already_running"), job2


def test_a_cad_that_failed_before_the_click_defers_too_54(monkeypatch):
    """[1.0.0.54] claude 1's P2 + z.ai's F2 on the 53 reviews (both
    RAN the repro) — THE LEDGER, NOT THE CLOCK: the 53 barrier gated
    ``term[1] >= since`` (the bridge job's own registration stamp),
    so a cad that failed BEFORE the manual click read "ready" and
    the click built bridge over the stale cad.db — the engine's
    availability gate checks EXISTENCE, not freshness, and the bulk
    marker stamped the source fresh over data the failed refresh
    never wrote. The ledger's LAST outcome owns the verdict now:
    cad already failed → the manual bridge click defers, the engine
    never runs a byte, and a LATER successful cad overwrites the
    ledger so the next click runs — the two-row table claude named:
      · cad fails after bridge is queued  → deferred (the 53 pin)
      · cad already failed, then you click → deferred (THIS pin)
    [1.0.0.59] the third row (claude 2's P3): a FAILED ledger over a
    FRESH durable marker answers READY — the marker is the barrier's
    data verdict, the failure alone no longer walls the bridge.
    """
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    st_lock = threading.Lock()
    state = {"bridge_engine": 0, "cad_runs": 0}

    def _fake_trigger(source):
        with st_lock:
            if source == "cad":
                state["cad_runs"] += 1
                return {"status": "error", "error": "portal 503"}
        return {"status": "ok"}

    def _fake_bulk(self, job_id, source):
        if self is not svc:                 # the flake guard, this pin too
            return {"status": "ok"}
        with st_lock:
            state["bridge_engine"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    # [1.0.0.59] the marker read is the barrier's own data verdict
    # now (claude 2's P3 on the 58 reviews — the failed ledger consults
    # it too): the DEFER half below scopes the marker STALE (a failed
    # cad over data nothing refreshed); the fresh-marker twin owns
    # the new ready read; the OVERWRITE half flips the ledger to
    # success and the stale marker fresh.
    _marker = {"stale": True}
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: _marker["stale"])
    # FIRST: a manual cad click, whose refresh fails honestly — the
    # ledger's cad tail becomes "failed" BEFORE any bridge exists
    svc.trigger_sync("cad")
    assert _wait_until(lambda: len(
        [j for j in svc.all_jobs()
         if j.get("source") == "cad"
         and j.get("status") == "failed"]) >= 1), svc.all_jobs()
    # the SECOND row: the manual bridge click AFTER the failure — the
    # 53 rule answered "ready" (the failure predates the click's own
    # registration stamp) and the engine ran over the stale cad.db
    job = svc.trigger_sync("bridge")
    jid = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "deferred"), svc.job_status(jid)
    st = svc.job_status(jid)
    assert "CAD FALHOU" in st["message"], st
    assert state["bridge_engine"] == 0, (
        "the engine never ran over the stale cad — the marker stays "
        "untouched (the 54 rule: no success has landed since)")
    # [1.0.0.59] THE FRESH-MARKER TWIN (claude 2's P3, the 59 rule):
    # a cad that failed three days ago while its own durable marker
    # stayed FRESH (another process's successful sync — the boot pass
    # is exactly that writer) must NOT defer forever — the marker
    # answers for the failure, bridge runs over the fresh data.
    _marker["stale"] = False
    job3 = svc.trigger_sync("bridge")
    jid3 = job3["job_id"]
    # COMPLETED only — "running" is the registration's own first
    # state, and the engine's increment must land before the read
    assert _wait_until(lambda: (svc.job_status(jid3) or {}).get(
        "status") == "completed"), svc.job_status(jid3)
    assert state["bridge_engine"] >= 1, state
    # the OVERWRITE half: a later SUCCESSFUL cad run flips the
    # ledger tail, and the next manual bridge click RUNS
    monkeypatch.setattr(syncmod, "_trigger_sync",
                        lambda source: {"status": "ok"})
    svc.trigger_sync("cad")
    assert _wait_until(lambda: len(
        [j for j in svc.all_jobs()
         if j.get("source") == "cad"
         and j.get("status") == "completed"]) >= 1), svc.all_jobs()
    svc.trigger_sync("bridge")
    assert _wait_until(lambda: state["bridge_engine"] >= 2), state


def test_the_durable_marker_read_its_stale_rule_55(monkeypatch):
    """[1.0.0.55] openai's P1 on the 54 reviews — THE LEDGER'S OWN
    DURABLE FALLBACK, the unit half: a SILENT ledger consults the
    dependency's durable freshness marker (get_freshness + the
    sync.stale_hours window). Stale/absent → defer; fresh → ready.

    [1.0.0.56] openai's P2 on the 55 reviews — THE UNPARSEABLE STAMP
    DEFERS now (the 55 shape failed OPEN: a stamp that exists but
    cannot be parsed cannot prove the dependency fresh, and this is
    a dependency-safety barrier, not a diagnostic display — the
    honest answer is the self-healing "sincronize o CAD primeiro",
    the next cad sync rewrites the stamp). A RAISED freshness walk
    keeps the pre-55 fail-open: machinery is not a data verdict
    (the preflight owns connectivity — a transient read error must
    never wall a fresh dependency)."""
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService
    from datetime import datetime, timedelta

    svc = SyncService()
    _now = datetime.now()
    monkeypatch.setattr(
        syncmod, "get_freshness",
        lambda: {"cad": (_now - timedelta(days=2)).isoformat()})
    assert svc._dep_durable_stale("cad") is True, (
        "a two-day-old marker (stale_hours default 24) is STALE")
    monkeypatch.setattr(
        syncmod, "get_freshness",
        lambda: {"cad": _now.isoformat()})
    assert svc._dep_durable_stale("cad") is False, (
        "a marker from NOW is fresh — the skipped-but-current cad "
        "never sees a spurious defer")
    monkeypatch.setattr(syncmod, "get_freshness", lambda: {})
    assert svc._dep_durable_stale("cad") is True, (
        "no marker at all = never synced in the durable record")
    # [1.0.0.56] an EXISTING but unparseable stamp DEFERS (openai's
    # P2 — the 55 pin pinned the fail-open the other direction)
    monkeypatch.setattr(
        syncmod, "get_freshness",
        lambda: {"cad": "not-a-timestamp"})
    assert svc._dep_durable_stale("cad") is True, (
        "a stamp that cannot be parsed cannot prove freshness — the "
        "self-healing defer, not a silent pass over an unreadable "
        "record")
    # [1.0.0.60] openai's P2 on the 59 reviews — a RAISED walk
    # DEFERS now (fail-closed): the pre-55 fail-open let an unreadable
    # freshness WALK certify a possibly-stale CAD as "ready". Unknown
    # answers the honest "sincronize o CAD primeiro" (self-healing —
    # a real cad sync rewrites the stamp), and the raised walk still
    # LOGS so a machinery defect cannot hide behind the defer.
    def _boom():
        raise RuntimeError("server unreachable")
    monkeypatch.setattr(syncmod, "get_freshness", _boom)
    assert svc._dep_durable_stale("cad") is True, (
        "an unreadable freshness walk defers — never a silent "
        "ready over a possibly-stale dependency (fail-closed)")


def test_the_boot_clean_ledger_reads_the_durable_marker_55(monkeypatch):
    """[1.0.0.55] openai's P1 on the 54 reviews (the round's REJECT) —
    THE RESTART HOLE: the terminal ledger is in-memory, so a cad that
    FAILED in a PREVIOUS process left no trace; a boot-clean service
    answered "ready" to a bridge click and the engine ran over the
    populated-but-stale cad.db, the bulk marker stamping the source
    fresh over data the failed refresh never wrote. A SILENT ledger
    consults the dependency's OWN durable marker now: stale → the
    honest "dep_stale" defer (never "FALHOU" — nothing failed in
    THIS process); fresh → ready, so the fresh-skip chain case never
    sees a 15-minute spurious defer."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    st_lock = threading.Lock()
    state = {"bridge_engine": 0}

    def _fake_bulk(self, job_id, source):
        if self is not svc:
            return {"status": "ok"}
        with st_lock:
            state["bridge_engine"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    # [1] the boot-clean ledger over a STALE durable marker — the
    # honest defer, the engine never runs
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: True)
    job = svc.trigger_sync("bridge")
    jid = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "deferred"), svc.job_status(jid)
    st = svc.job_status(jid)
    assert "desatualizado" in st["message"], st
    assert "FALHOU" not in st["message"], st
    assert state["bridge_engine"] == 0, state
    # [2] the boot-clean ledger over a FRESH marker — ready, the
    # engine RUNS (the fresh-skip chain case)
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: False)
    svc.trigger_sync("bridge")
    assert _wait_until(lambda: state["bridge_engine"] >= 1), state


def test_an_old_ledger_success_never_beats_a_stale_marker_56(monkeypatch):
    """[1.0.0.56] claude's P2-3 on the 55 reviews (RAN by the
    reviewer): the ledger's SUCCESS verdict never ages out — a cad
    that synced successfully SEVEN DAYS ago in this process answered
    "ready" to every bridge click since, while the durable marker
    said stale. The ledger's failed/deferred verdicts keep their
    precedence (the last word in THIS process); a SUCCESS consults
    the durable marker now — the stamp is written by EVERY
    successful sync (any process), so it is the freshest truth about
    the dependency's data, and a success older than the stale-hours
    window defers with the honest dep_stale. A FRESH success reads a
    fresh marker (the same sync wrote it) — no spurious defer."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    st_lock = threading.Lock()
    state = {"bridge_engine": 0}

    def _fake_bulk(self, job_id, source):
        if self is not svc:
            return {"status": "ok"}
        with st_lock:
            state["bridge_engine"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    # a SUCCESSFUL cad run lands in the ledger (the stamp rides the
    # same transaction in production — here the marker is patched,
    # the ledger verdict is the real one)
    monkeypatch.setattr(syncmod, "_trigger_sync",
                        lambda source: {"status": "ok"})
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: False)
    svc.trigger_sync("cad")
    assert _wait_until(lambda: len(
        [j for j in svc.all_jobs()
         if j.get("source") == "cad"
         and j.get("status") == "completed"]) >= 1), svc.all_jobs()
    # [1] the FRESH-marker half: the young success + fresh marker →
    # the engine RUNS (no spurious defer over the ledger's own truth)
    svc.trigger_sync("bridge")
    assert _wait_until(lambda: state["bridge_engine"] >= 1), state
    # [2] claude's own repro: the ledger's success sits (a week-old
    # process) while the DURABLE marker says stale — the 55 rule
    # answered "ready" forever; the 56 rule defers, the engine never
    # runs again until a fresh cad sync lands
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: True)
    job = svc.trigger_sync("bridge")
    jid = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "deferred"), svc.job_status(jid)
    st = svc.job_status(jid)
    assert "desatualizado" in st["message"], st
    assert "FALHOU" not in st["message"], st
    with st_lock:
        ran = state["bridge_engine"]
    assert ran == 1, (
        "the engine never ran over the stale cad — an old ledger "
        "success is not a fresh one", state)


def test_the_force_fail_fallback_writes_the_terminal_ledger_55(
        monkeypatch):
    """[1.0.0.55] openai's P2 on the 54 reviews — THE FALLBACK'S OWN
    BLIND SPOT: a persistently-raising _finish_job sent the unwind
    down _force_fail_job's DIRECT branch, which freed the registry
    but never wrote the terminal ledger — the barrier then saw no
    failed verdict (or an older SUCCESS) and let bridge run over the
    cad data the failed refresh never wrote. The fallback writes the
    ledger under the same lock now: a cad failure that rides THIS
    exact path defers the bridge."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    st_lock = threading.Lock()
    state = {"bridge_engine": 0}

    def _fake_trigger(source):
        if source == "cad":
            raise RuntimeError("portal 503")   # the except-path unwind
        return {"status": "ok"}

    def _fake_bulk(self, job_id, source):
        if self is not svc:
            return {"status": "ok"}
        with st_lock:
            state["bridge_engine"] += 1
        return {"status": "ok"}

    real_finish = SyncService._finish_job

    def _dead_for_cad(self, job_id, source, status, message):
        if source == "cad":
            raise RuntimeError("the registry primitive is dead")
        return real_finish(self, job_id, source, status, message)

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    monkeypatch.setattr(SyncService, "_finish_job", _dead_for_cad)
    # the cad click — the engine raises, the 54 except-path rides
    # _force_fail_job, _finish_job is dead for cad, the DIRECT branch
    # lands: registry freed AND the terminal ledger written
    svc.trigger_sync("cad")
    assert _wait_until(lambda: len(
        [j for j in svc.all_jobs()
         if j.get("source") == "cad"
         and j.get("status") == "failed"]) >= 1), svc.all_jobs()
    with svc._lock:
        term = svc._last_terminal.get("cad")
    assert term is not None and term[0] == "failed", term
    # the bridge click defers over that ledger (the engine never
    # runs over the cad data the failed refresh never wrote)
    job = svc.trigger_sync("bridge")
    jid = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "deferred"), svc.job_status(jid)
    st = svc.job_status(jid)
    assert "CAD FALHOU" in st["message"], st
    assert state["bridge_engine"] == 0, state


def test_the_waiting_bridge_holds_no_locks_53(monkeypatch):
    """[1.0.0.53] openai's P2 on the 52 reviews — THE BARRIER WAITED
    WHILE HOLDING THE LOCKS: the 52 check lived inside _run_sync, i.e.
    AFTER the manual door had taken the host slot and the file lock,
    so a bridge waiting up to 15 min on the CVM chain's cad blocked a
    manual b3-isin on the SHARED isin_index.db lock (the seam the 50
    round welded) and the listados portal's manual slot for the whole
    wait. The wait moved BEFORE every lock now — this pin holds a
    live blocked cad, clicks bridge (its worker waits at the pre-lock
    barrier) and proves b3-isin's own engine RUNS in the meantime."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "b3-isin", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    monkeypatch.setattr(SyncService, "_BARRIER_TIMEOUT_S", 6.0)
    svc = SyncService()
    cad_gate = threading.Event()
    state = {"runs": [], "bridge_engine": 0}
    st_lock = threading.Lock()

    def _fake_trigger(source):
        with st_lock:
            state["runs"].append(source)
        if source == "cad":
            cad_gate.wait(timeout=8.0)   # cad stays live the whole pin
        return {"status": "ok"}

    def _fake_bulk(self, job_id, source):
        # [1.0.0.54] claude 1 + claude 2's flake hunt (each RAN it,
        # full-run red, green alone): the class patch catches calls
        # from a LEFTOVER worker of an EARLIER test's SyncService —
        # a waiter this test never created, whose engine run landed
        # in THIS pin's counter and read as a barrier leak. The fake
        # ignores every call that does not belong to THIS service.
        if self is not svc:
            return {"status": "ok"}
        with st_lock:
            state["runs"].append(source)
            state["bridge_engine"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    # [1.0.0.56] the fake cad engine never writes the real durable
    # marker (a test db is absent) — scope it fresh so the final half
    # (cad lands → the waiting bridge proceeds) reads the ledger's own
    # verdict; the marker owns its own 56 pins
    monkeypatch.setattr(SyncService, "_dep_durable_stale",
                        lambda self, source: False)
    try:
        # a manual cad is live (blocked) — the registry carries it
        svc.trigger_sync("cad")
        assert _wait_until(lambda: len(
            [j for j in svc.all_jobs()
             if j.get("source") == "cad"
             and j.get("status") == "running"]) >= 1), svc.all_jobs()
        # the manual bridge click — its worker now WAITS at the
        # pre-lock barrier (holding neither the isin_index.db file
        # lock nor the listados manual slot)
        job = svc.trigger_sync("bridge")
        jid = job["job_id"]
        import time as _time
        _time.sleep(0.3)
        assert state["bridge_engine"] == 0, state   # still waiting
        # b3-isin (the isin_index.db sibling) RUNS while bridge waits
        # — the shared file lock is NOT held by the waiting bridge
        svc.trigger_sync("b3-isin")
        assert _wait_until(lambda: "b3-isin" in state["runs"]), state
        assert state["bridge_engine"] == 0, (
            "bridge is still waiting on cad — and blocking nobody")
        # once cad lands, the waiting bridge proceeds and runs
        cad_gate.set()
        assert _wait_until(lambda: state["bridge_engine"] >= 1), state
        assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
            "status") in ("completed", "partial")), svc.job_status(jid)
    finally:
        cad_gate.set()


def test_the_run_sync_recheck_closes_the_start_window_53(monkeypatch):
    """[1.0.0.53] the barrier's last window — the full wait moved
    BEFORE the locks, so _run_sync keeps only an INSTANT recheck: the
    outer pass said ready, the locks were taken, and a NEW cad
    dispatch started in between (the dispatch-registration window).
    A live dependency at that instant DEFERS the leg (fail closed —
    never a run against a mid-refresh cad, and never a wait holding
    the locks: openai's P2 on the 52 reviews, both halves)."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["bridge", "cad"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    cad_gate = threading.Event()
    ran = {"bridge_engine": 0}

    def _fake_trigger(source):
        cad_gate.wait(timeout=8.0)      # cad live through the recheck
        return {"status": "ok"}

    def _fake_bulk(self, job_id, source):
        ran["bridge_engine"] += 1
        return {"status": "ok"}

    monkeypatch.setattr(syncmod, "_trigger_sync", _fake_trigger)
    monkeypatch.setattr(SyncService, "_run_bulk_sync", _fake_bulk)
    try:
        svc.trigger_sync("cad")
        assert _wait_until(lambda: len(
            [j for j in svc.all_jobs()
             if j.get("source") == "cad"
             and j.get("status") == "running"]) >= 1), svc.all_jobs()
        # a bridge job registered and driven straight into _run_sync —
        # the exact start-window shape (the outer barrier never ran
        # for this job; the inner recheck owns it alone)
        job = svc._register_job("bridge")
        jid = job["job_id"]
        svc._run_sync(jid, "bridge")
        st = svc.job_status(jid)
        assert st and st.get("status") == "deferred", st
        assert "voltou a executar" in st.get("message", ""), st
        assert ran["bridge_engine"] == 0, (
            "the start-window recheck deferred the leg — the engine "
            "never ran against the live cad")
    finally:
        cad_gate.set()


def test_a_dead_finish_job_never_strands_the_registry_53(monkeypatch):
    """[1.0.0.53] openai's P3 + z.ai's F-5 on the 52 reviews — THE
    BELT'S OWN BLIND SPOT: the belts called _finish_job inside their
    except, but a _finish_job that PERSISTENTLY raises left the job
    "running" (job_status answers the stranded dict, so the
    `or {...}` fallback never fired), _running_by_source kept the
    mapping, and every later click answered already_running until
    restart. The unwinds ride _force_fail_job now — when _finish_job
    cannot land, a direct under-the-lock stamp frees the registry."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    pair = ["b3-api-lending", "b3-api-instruments"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(pair))
    svc = SyncService()
    gate = threading.Event()
    state = {"runs": []}
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            state["runs"].append(source)
        if source == "b3-api-lending":
            gate.wait(timeout=8.0)      # the chain's head stays busy
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)

    def _dead_finish(job_id, source, status, message):
        raise RuntimeError("the registry primitive is dead")

    monkeypatch.setattr(SyncService, "_finish_job", _dead_finish)

    real_start = threading.Thread.start

    def _boom_start(self):
        tgt = getattr(self._target, "__qualname__", "")
        if "_run_promoted_sync" in tgt:
            raise RuntimeError("can't start new thread")
        return real_start(self)

    monkeypatch.setattr(threading.Thread, "start", _boom_start)
    try:
        svc.trigger_sync_all(stale_only=False)
        assert _wait_until(lambda: state["runs"] == ["b3-api-lending"]), (
            state)
        # the click on the queued member — the promotion's start
        # fails AND _finish_job is dead: the belt's _force_fail_job
        # must still free the registry (no 51-class strand)
        job = svc.trigger_sync("b3-api-instruments")
        assert job.get("status") == "failed", job
        jid = job["job_id"]
        assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
            "status") == "failed"), svc.job_status(jid)
        assert not any(
            j.get("source") == "b3-api-instruments"
            and j.get("status") in ("running", "queued")
            for j in svc.all_jobs()), svc.all_jobs()
        # the registry is FREE despite the dead primitive — a second
        # click starts a fresh job (never already_running forever):
        # restore a working _finish_job first (the dead primitive was
        # this pin's own injection, not a state to keep)
        monkeypatch.setattr(SyncService, "_finish_job", _working_finish)
        job2 = svc.trigger_sync("b3-api-instruments")
        assert not job2.get("already_running"), job2
    finally:
        gate.set()


def _working_finish(self, job_id: str, source: str,
                    status: str, message: str) -> None:
    """The dead-primitive pin's second half: a plain working
    _finish_job (the terminal ledger is not this pin's subject — the
    registry freedom is)."""
    with self._lock:
        if job_id in self._jobs:
            self._jobs[job_id]["status"] = status
            self._jobs[job_id]["progress"] = 100
            self._jobs[job_id]["message"] = message
        if self._running_by_source.get(source) == job_id:
            del self._running_by_source[source]


def test_the_chain_belt_fails_every_owned_member_54(monkeypatch):
    """[1.0.0.54] z.ai's F1 on the 53 reviews — THE LOOP BELT THE 53
    ROUND MISSED: _run_file_chain's except still called _finish_job
    directly, so an exception between member turns + a throwing
    _finish_job killed the BELT itself — every remaining owned member
    stranded "queued" FOREVER (prune never touches queued; the chain
    owns it and the chain is dead — recoverable only by a manual
    click-promotion). The belt rides _fail_owned_members now: each
    member's unwind is its OWN try/except over _force_fail_job (the
    direct under-the-lock stamp when the primitive cannot land). RAN
    shape: the between-turns explosion + the dead primitive TOGETHER
    — members 2 and 3 land FAILED, the call answers, no 500."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    trio = ["b3-api-lending", "b3-api-lending-balance",
            "b3-api-lending-trades"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(trio))
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()
    st_lock = threading.Lock()
    state = {"runs": [], "lock_calls": 0}

    def _fake_run(self, job_id, source):
        # member 1 completes; the fake stamps DIRECTLY — the primitive
        # is dead from the start here (its OWN belt is the pin below)
        with st_lock:
            state["runs"].append(source)
        with self._lock:
            j = self._jobs.get(job_id)
            if j is not None:
                j["status"] = "completed"
                j["progress"] = 100
                j["message"] = "ok"
            self._running_by_source.pop(source, None)

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)

    def _dead_finish(job_id, source, status, message):
        raise RuntimeError("the registry primitive is dead")

    monkeypatch.setattr(SyncService, "_finish_job", _dead_finish)

    real_file_lock = SyncService._file_lock

    def _boom_between_members(self, key):
        state["lock_calls"] += 1
        if state["lock_calls"] >= 2:
            # member 2's turn — the between-members explosion z.ai's
            # own repro drove (a lock-allocation death in the loop
            # body, outside _run_sync's own except)
            raise RuntimeError("lock allocation died between members")
        return real_file_lock(self, key)

    monkeypatch.setattr(SyncService, "_file_lock", _boom_between_members)
    # the call itself must ANSWER (never a raw raise) — member 1
    # completes, the explosion kills the walk, the belt owns the rest
    res = svc.trigger_sync_all(stale_only=False)
    assert isinstance(res, dict), res
    assert _wait_until(lambda: state["runs"] == ["b3-api-lending"]), state
    # the belt failed BOTH remaining members — "failed", never
    # "queued" (the stranded shape), the dead primitive survived by
    # the force-fail's direct stamp
    assert _wait_until(lambda: sorted(
        j.get("status") for j in svc.all_jobs()
        if j.get("source") in trio[1:]
    ) == ["failed", "failed"]), svc.all_jobs()
    assert not any(j.get("status") == "queued"
                   for j in svc.all_jobs()), svc.all_jobs()
    # the registry frees: with the primitive restored (the dead one
    # was this pin's own injection), a later click starts a FRESH job
    monkeypatch.setattr(SyncService, "_finish_job", _working_finish)
    monkeypatch.setattr(SyncService, "_file_lock", real_file_lock)
    job = svc.trigger_sync("b3-api-lending-balance")
    assert not job.get("already_running"), job
    jid2 = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid2) or {}).get(
        "status") == "completed"), svc.job_status(jid2)


def test_the_chain_start_belt_never_answers_a_500_54(monkeypatch):
    """[1.0.0.54] z.ai's F1's second half — THE BELT THAT RAN IN THE
    ROUTE HANDLER'S OWN THREAD: trigger_sync_all's chain-start
    unwind still called _finish_job directly, so a start failure
    (thread/memory exhaustion) + a throwing primitive escaped the
    route as a raw 500 (the exact 1.0.0.33 contract violation) while
    every owned member stayed "queued" — the whole file group
    sync-dead until restart. The belt rides _fail_owned_members now:
    the route answers, every member fails honestly (the direct stamp
    surviving the dead primitive), and the SSE stream hears each."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    trio = ["b3-api-lending", "b3-api-lending-balance",
            "b3-api-lending-trades"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(trio))
    svc = SyncService()

    def _dead_finish(job_id, source, status, message):
        raise RuntimeError("the registry primitive is dead")

    monkeypatch.setattr(SyncService, "_finish_job", _dead_finish)

    real_start = threading.Thread.start

    def _boom_chain_start(self):
        tgt = getattr(self._target, "__qualname__", "")
        if "_run_file_chain" in tgt:
            raise RuntimeError("can't start new thread")
        return real_start(self)

    monkeypatch.setattr(threading.Thread, "start", _boom_chain_start)
    # the route's own thread — the call must ANSWER, never raise
    res = svc.trigger_sync_all(stale_only=False)
    assert isinstance(res, dict), res
    # every owned member landed FAILED through the belt — none queued
    assert sorted(
        j.get("status") for j in svc.all_jobs()
        if j.get("source") in trio
    ) == ["failed", "failed", "failed"], svc.all_jobs()
    # the registry is free: with the primitive restored, a later
    # click starts a fresh job (never already_running forever)
    monkeypatch.setattr(SyncService, "_finish_job", _working_finish)
    monkeypatch.setattr(threading.Thread, "start", real_start)

    def _fake_run(self, job_id, source):
        self._working_finish_marker = True   # a no-op run
        with self._lock:
            j = self._jobs.get(job_id)
            if j is not None:
                j["status"] = "completed"
                j["progress"] = 100
                j["message"] = "ok"
            self._running_by_source.pop(source, None)

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)
    job = svc.trigger_sync("b3-api-lending")
    assert not job.get("already_running"), job


def test_a_dead_finish_job_in_run_syncs_own_unwind_never_strands_54(
        monkeypatch):
    """[1.0.0.54] z.ai's F1's tail — THE SIXTH ENTRANCE: _run_sync's
    own except rode _finish_job directly, so a dead primitive escaped
    into the member's caller — the chain belt failed the OTHER
    members but left THIS one "running" (the stranded class: no
    worker, _running_by_source mapped, every later click
    already_running until restart). _force_fail_job owns the unwind
    now, pinned by fault injection: the engine raises AND the
    primitive is dead — the member still lands FAILED and the
    registry frees."""
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    monkeypatch.setattr(syncmod, "syncable_sources",
                        lambda: ["b3-api-lending"])
    monkeypatch.setattr(SyncService, "_BARRIER_POLL_S", 0.02)
    svc = SyncService()

    def _boom_engine(source):
        raise RuntimeError("the engine exploded")

    monkeypatch.setattr(syncmod, "_trigger_sync", _boom_engine)

    def _dead_finish(job_id, source, status, message):
        raise RuntimeError("the registry primitive is dead")

    monkeypatch.setattr(SyncService, "_finish_job", _dead_finish)

    job = svc.trigger_sync("b3-api-lending")
    jid = job["job_id"]
    assert _wait_until(lambda: (svc.job_status(jid) or {}).get(
        "status") == "failed"), svc.job_status(jid)
    # the registry FREES despite the dead primitive — a second click
    # starts a fresh job (never already_running until restart)
    monkeypatch.setattr(SyncService, "_finish_job", _working_finish)
    job2 = svc.trigger_sync("b3-api-lending")
    assert not job2.get("already_running"), job2
    assert _wait_until(lambda: (svc.job_status(job2["job_id"]) or {}).get(
        "status") == "failed"), svc.job_status(job2["job_id"])


def test_the_promoted_member_never_strands_on_a_start_failure_52(
        monkeypatch):
    """[1.0.0.52] deepseek's P1 + openai's P2 + claude's P2 + z.ai's
    F-1 on the 51 reviews (three of the four RAN the shape) — THE
    PROMOTION'S OWN START-FAILURE UNWIND: the 51 promotion flipped the
    job to running BEFORE Thread.start() and its except only released
    the locks and RE-RAISED. On a start failure (thread/memory
    exhaustion — the exact RuntimeError the 1.0.0.33 round fixed for
    trigger_sync's own door) the job sat "running" with no worker,
    _running_by_source kept the mapping so every later click answered
    already_running, the chain skipped the member, and the raise
    escaped into the route as a raw 500. The 33 contract owns this
    door now: the job FAILS honestly, the SSE stream hears it, both
    locks come back, and the next click starts a fresh job."""
    import threading
    import webui.services.sync as syncmod
    from webui.services.sync import SyncService

    pair = ["b3-api-lending", "b3-api-instruments"]
    monkeypatch.setattr(syncmod, "syncable_sources", lambda: list(pair))
    svc = SyncService()
    gate = threading.Event()
    state = {"runs": []}
    st_lock = threading.Lock()

    def _fake_run(self, job_id, source):
        with st_lock:
            state["runs"].append(source)
        if source == "b3-api-lending":
            gate.wait(timeout=8.0)    # the chain's head stays busy
        self._finish_job(job_id, source, "completed", "ok")

    monkeypatch.setattr(SyncService, "_run_sync", _fake_run)

    real_start = threading.Thread.start

    def _boom_start(self):
        # the PROMOTED worker's start fails — the 33 class (thread
        # exhaustion) on the promotion's own door; every other start
        # (the chain's own workers, the second click below) passes
        tgt = getattr(self._target, "__qualname__", "")
        if "_run_promoted_sync" in tgt:
            raise RuntimeError("can't start new thread")
        return real_start(self)

    monkeypatch.setattr(threading.Thread, "start", _boom_start)
    try:
        svc.trigger_sync_all(stale_only=False)
        assert _wait_until(lambda: state["runs"] == ["b3-api-lending"]), (
            state)
        # the click on the queued member — the promotion claims it,
        # the start fails, and the answer is a FAILED job (never a
        # raise, never a stranded running)
        job = svc.trigger_sync("b3-api-instruments")
        assert job.get("status") == "failed", job
        assert "não foi possível iniciar a thread" in job.get(
            "message", ""), job
        # the registry is FREE: the source answers a fresh job to a
        # second click (the 51 strand — every later click answering
        # already_running — is gone)
        job2 = svc.trigger_sync("b3-api-instruments")
        assert not job2.get("already_running"), job2
        # and the file lock + the manual slot came back: the second
        # click's worker actually runs (the fake start still allows
        # the normal path)
        assert _wait_until(lambda: "b3-api-instruments" in state["runs"]
                           and len([s for s in state["runs"]
                                    if s == "b3-api-instruments"]) >= 1), (
            state)
    finally:
        gate.set()


def test_the_cvm_zip_downloader_retries_the_burst_403(monkeypatch):
    """[1.0.0.49] THE ONE CVM DOWNLOADER — the boot's ipe answered 403
    while its seven CVM siblings landed fine (the bare python-requests
    UA + zero retry on a rate-limited burst; the user manually synced
    minutes later and it worked — ONE request passes). The shared
    helper rides browser-shape headers and retries a 403 twice with a
    growing sleep; a verdict that survives the ladder raises the last
    error naming the attempts."""
    import data_sources.cvm._download as dl

    calls = {"n": 0}

    class _Resp:
        def __init__(self, status, content=b""):
            self.status_code = status
            self.content = content

        def raise_for_status(self):
            if self.status_code >= 400:
                import requests
                raise requests.HTTPError(f"{self.status_code} boom",
                                         response=self)

    seen_headers = []

    def _fake_get(url, timeout=None, stream=False, headers=None):
        calls["n"] += 1
        seen_headers.append(headers or {})
        # two 403s then the honest 200 — the ladder recovers
        return _Resp(403) if calls["n"] <= 2 else _Resp(200, b"ZIP")

    sleeps = []
    monkeypatch.setattr(dl.requests, "get", _fake_get)
    monkeypatch.setattr(dl.time, "sleep", lambda s: sleeps.append(s))
    out = dl.download_zip("https://dados.cvm.gov.br/x.zip",
                          log_prefix="ipe")
    assert out == b"ZIP" and calls["n"] == 3
    assert sleeps == [4.0, 10.0], sleeps
    # the browser-shape headers ride every attempt (the bare
    # python-requests UA is its own bot tell)
    assert seen_headers and all(
        "Mozilla/5.0" in h.get("User-Agent", "") for h in seen_headers)
    assert all("pt-BR" in h.get("Accept-Language", "")
               for h in seen_headers)

    # a verdict that SURVIVES the ladder raises (the honest tail)
    calls["n"] = 0

    def _always_403(url, timeout=None, stream=False, headers=None):
        calls["n"] += 1
        return _Resp(403)

    monkeypatch.setattr(dl.requests, "get", _always_403)
    import requests
    try:
        dl.download_zip("https://dados.cvm.gov.br/x.zip", log_prefix="dfp")
        raised = False
    except requests.HTTPError:
        raised = True
    assert raised and calls["n"] == 3, (raised, calls["n"])

    # every CVM engine delegates to the ONE door (no private copies)
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    for name in ("dfp", "itr", "fre", "ipe", "fca", "vlmo", "cgvn"):
        src = (root / f"data_sources/cvm/{name}/sync_engine.py").read_text(
            encoding="utf-8")
        assert "from data_sources.cvm._download import download_zip" in src, \
            name
        assert "requests.get(url, timeout=timeout, stream=True)" not in src, \
            f"{name}: the bare-UA copy must not come back"


def test_the_ddm_fetcher_retries_the_rate_limit_403(monkeypatch):
    """[1.0.0.49] THE 403/429 BACKOFF LADDER on the DDM transport — the
    boot pass fired all eight ddm sources at once and the WAF answered
    403 to the tail of the burst (the user's "some dont update at
    startup, i have to manually sync"). fetch_page now retries a
    403/429/5xx twice with a growing sleep; a verdict that survives
    the ladder answers the per-source error dict naming the attempts."""
    import time as _time
    from data_sources.ddm._base.fetcher_base import BaseDDMFetcher

    class _Probe(BaseDDMFetcher):
        SOURCE_NAME = "probe"

    calls = {"n": 0}
    sleeps = []

    class _Resp:
        def __init__(self, status):
            self.status_code = status
            self.text = "ok"

        def raise_for_status(self):
            import httpx
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    f"{self.status_code} no", request=None,
                    response=None)

    def _fake_get(url, headers=None):
        calls["n"] += 1
        return _Resp(403) if calls["n"] <= 2 else _Resp(200)

    def _fake_sleep(s):
        sleeps.append(s)

    monkeypatch.setattr(_Probe, "_client",
                        classmethod(lambda cls: type(
                            "C", (), {"get": staticmethod(_fake_get)})()))
    monkeypatch.setattr(_time, "sleep", _fake_sleep)
    # the politeness sleep rides the same monkeypatched time.sleep
    out = _Probe.fetch_page("https://www.dadosdemercado.com.br/x",
                            "page:probe", {})
    assert out["status"] == "ok" and calls["n"] == 3
    assert sleeps[:2] == [4.0, 10.0], sleeps      # the ladder's waits
    # the final 403 (after both waits) answers the honest error dict
    calls["n"] = 0

    def _always_403(url, headers=None):
        calls["n"] += 1
        return _Resp(403)

    monkeypatch.setattr(_Probe, "_client",
                        classmethod(lambda cls: type(
                            "C", (), {"get": staticmethod(_always_403)})()))
    out = _Probe.fetch_page("https://www.dadosdemercado.com.br/x",
                            "page:probe2", {})
    assert out["status"] == "error"
    assert "após 3 tentativas" in out["error"], out["error"]
    assert calls["n"] == 3


def test_the_ddm_ladder_covers_500_and_transport_errors(monkeypatch):
    """[1.0.0.50] THE ONE FAMILY PREDICATE — the 49 DDM ladder retried
    {403, 429, 502, 503, 504} (NO 500) and answered transport errors
    FAST with no retry at all (z.ai's F-3 + openai's P2 on the 49
    reviews: three ladders, three disciplines was one too many). 500
    and the transport class ride the same 4s · 10s ladder now
    (data_sources/_retry.py owns the verdict set the whole tree
    shares)."""
    import time as _time
    import httpx
    from data_sources.ddm._base.fetcher_base import BaseDDMFetcher

    class _Probe(BaseDDMFetcher):
        SOURCE_NAME = "probe"

    class _Resp:
        def __init__(self, status):
            self.status_code = status
            self.text = "ok"

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    f"{self.status_code} no", request=None,
                    response=None)

    def _drive(gets, key):
        calls = {"n": 0}
        sleeps = []
        # the page cache is a CLASS-level dict shared across tests —
        # clear it so every drive pays its own fetches
        _Probe._cache.clear()

        def _fake_get(url, headers=None):
            calls["n"] += 1
            r = gets[min(calls["n"] - 1, len(gets) - 1)]
            if isinstance(r, Exception):
                raise r
            return _Resp(r)

        monkeypatch.setattr(_Probe, "_client",
                            classmethod(lambda cls: type(
                                "C", (), {"get": staticmethod(_fake_get)})()))
        monkeypatch.setattr(_time, "sleep",
                            lambda s: sleeps.append(s))
        out = _Probe.fetch_page(
            "https://www.dadosdemercado.com.br/x", key, {})
        return out, calls["n"], sleeps

    # 500 rides the ladder (the 49 shape failed it immediately)
    out, n, sleeps = _drive([500, 500, 200], "page:l50-a")
    assert out["status"] == "ok" and n == 3, out
    assert sleeps[:2] == [4.0, 10.0], sleeps

    # a transport error rides the ladder too (the 49 shape failed
    # fast — a connection reset never got the second chance a 503 got)
    out, n, sleeps = _drive(
        [httpx.ConnectError("reset"), httpx.ConnectError("reset"),
         200], "page:l50-b")
    assert out["status"] == "ok" and n == 3, out
    assert sleeps[:2] == [4.0, 10.0], sleeps

    # a transport error that survives the ladder answers the honest
    # error dict (never a raw exception, never an infinite loop)
    out, n, sleeps = _drive([httpx.ConnectError("reset")],
                            "page:l50-c")
    assert out["status"] == "error" and n == 3, out
    assert sleeps == [4.0, 10.0], sleeps
    assert "reset" in out["error"], out["error"]


def test_the_dispatch_stagger_spreads_the_groups(monkeypatch):
    """[1.0.0.49] THE START STAGGER — each group's worker waits ~1.2s ×
    its dispatch order before its first network byte (the anti-burst
    spacing against the portals' rate limits); the DISPATCH itself
    stays instant (the sleeps ride the workers, never the caller)."""
    import webui.services.sync as sync_mod
    svc = sync_mod.SyncService()
    # three sources only: the ddm pair (one HOST chain) + dfp (its own
    # thread) — everything stale so trigger_sync_all dispatches both
    sources = ("ddm-acoes", "ddm-juros", "dfp")
    monkeypatch.setattr(sync_mod, "syncable_sources",
                        lambda: list(sources))
    monkeypatch.setattr(svc, "freshness",
                        lambda: {s: {"stale": True} for s in sources})
    started = []
    sleeps = []

    class _FakeThread:
        def __init__(self, target=None, args=(), name=None, daemon=False):
            self.target, self.args = target, args

        def start(self):
            started.append((self.target.__name__ if self.target else "",
                            self.args))

    monkeypatch.setattr(sync_mod.threading, "Thread", _FakeThread)
    monkeypatch.setattr(sync_mod.time, "sleep", lambda s: sleeps.append(s))
    res = svc.trigger_sync_all(stale_only=True)
    # the ddm pair rides ONE chain (up-front registration), dfp its own
    # worker — exactly two dispatches
    assert len(started) == 2, started
    chain = next(a for n, a in started if n == "_run_file_chain")
    single = next(a for n, a in started if n == "_run_sync_locked")
    # the chain is the FIRST group (delay 0.0 — no wait); dfp rides the
    # second slot's delay in ITS OWN thread args (the in-thread sleep)
    assert chain[2] == 0.0, chain
    assert single[2] == 1.2, single
    # the dispatch never slept inline (the caller stays instant)
    assert sleeps == [], sleeps
    assert res["dispatch_stagger_s"] == 1.2
    assert res["total_sources"] == 3

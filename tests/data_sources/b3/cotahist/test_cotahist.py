"""tests/data_sources/b3/test_cotahist.py -- Tests for COTAHIST sub-domain.

Uses synthetic SQLite DB. No real downloads.
Tests the parser with real COTAHIST-format lines.
"""

from __future__ import annotations

import sqlite3
import pytest
from pathlib import Path

from data_sources.b3.cotahist.catalog import SCHEMA_SQL


@pytest.fixture
def cotahist_db(tmp_path, monkeypatch):
    """Create a synthetic cotahist.db with test data."""
    db_path = tmp_path / "cotahist.db"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    # Create schema (strip the DROP line for test fixture)
    schema_no_drop = SCHEMA_SQL.replace("DROP TABLE IF EXISTS cotahist;\n", "")
    conn.executescript(schema_no_drop)

    # Insert test OHLCV data for PETR4
    test_rows = [
        # (refdate, symbol, corp_name, open, high, low, close, volume, isin, market_type, _ingested_at)
        ("2025-01-02", "PETR4", "PETROBRAS", 38.50, 39.20, 38.30, 38.95, 50000000, "BRPETRACNPR6", 10, "2025-01-02T10:00:00"),
        ("2025-01-03", "PETR4", "PETROBRAS", 38.95, 40.10, 38.80, 40.00, 55000000, "BRPETRACNPR6", 10, "2025-01-02T10:00:00"),
        ("2025-06-15", "VALE3", "VALE", 60.50, 61.20, 60.30, 60.95, 40000000, "BRVALEACNOR0", 10, "2025-01-02T10:00:00"),
    ]
    for r in test_rows:
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, open, high, low, close, "
            "volume, isin, market_type, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            r,
        )

    # Insert sync_state
    conn.execute(
        "INSERT INTO sync_state (year, synced_at, rows_added, duration_s) "
        "VALUES (2025, '2025-01-02T10:00:00', 3, 120.5)",
    )
    conn.commit()
    conn.close()

    def mock_db_path():
        return db_path

    def mock_connect(read_only=True):
        if read_only:
            c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        else:
            c = sqlite3.connect(str(db_path))
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr("data_sources.b3.cotahist.catalog.db_path", mock_db_path)
    monkeypatch.setattr("data_sources.b3.cotahist.catalog.connect", mock_connect)
    monkeypatch.setattr("data_sources.b3.cotahist.query_engine.connect", mock_connect)
    monkeypatch.setattr("data_sources.b3.cotahist.query_engine.db_path", mock_db_path)
    monkeypatch.setattr("data_sources.b3.cotahist.sync_engine.connect", mock_connect)
    # [1.0.0.34] THE BAKE'S HONEST TWIN: status_reporter (and the
    # derivatives reader) import catalog's names BY VALUE — this test
    # tree's conftest pre-imports them now (the bake-order wart), so
    # they hold the REAL functions and the fixture must patch them
    # like every other consumer (the route/status tests used to pass
    # only through the accidental bake: status_reporter imported
    # mid-test, AFTER the catalog patch, baked the mock in).
    monkeypatch.setattr("data_sources.b3.cotahist.status_reporter.connect", mock_connect)
    monkeypatch.setattr("data_sources.b3.cotahist.status_reporter.db_path", mock_db_path)
    monkeypatch.setattr("data_sources.b3.cotahist.derivatives_query.connect", mock_connect)
    return db_path


# ════════════════════════════════════════════════════════════════════════════
# PARSER TESTS
# ════════════════════════════════════════════════════════════════════════════

class TestParser:

    def test_parse_line_vale3(self):
        """Test parsing a real COTAHIST line for VALE3 (from user's data)."""
        from data_sources.b3.cotahist.sync_engine import _parse_line
        # Real COTAHIST line (type 01, VALE3, 2025-01-27) — from user's actual data
        line = "012025012702VALE3       010VALE        ON      NM   R$  000000000528900000000053980000000005257000000000535800000000053960000000005395000000000539653601000000000024531300000000131450746100000000000000009999123100000010000000000000BRVALEACNOR0212"
        # Pad to 245 chars if needed
        line = line.ljust(245)
        row = _parse_line(line)

        assert row is not None
        assert row["regtype"] == "01"  # daily quote record
        assert row["symbol"] == "VALE3"
        assert row["refdate"] == "2025-01-27"
        assert row["open"] == 52.89    # 0000000005289 / 100
        assert row["high"] == 53.98
        assert row["low"] == 52.57
        assert row["close"] == 53.96
        assert row["isin"] == "BRVALEACNOR0"

    def test_parse_line_skip_header(self):
        """Header lines (type 00) should be skipped by caller, not _parse_line."""
        from data_sources.b3.cotahist.sync_engine import _parse_line
        # Header line starts with 00 — _parse_line still parses it
        line = "00" + " " * 243
        row = _parse_line(line)
        assert row is not None
        assert row["regtype"] == "00"

    def test_parse_line_numeric_conversion(self):
        """Verify implicit 2-decimal conversion: 5289 / 100 = 52.89"""
        from data_sources.b3.cotahist.sync_engine import _parse_line
        # Use real VALE3 line — open=52.89 confirms the /100 conversion
        line = "012025012702VALE3       010VALE        ON      NM   R$  000000000528900000000053980000000005257000000000535800000000053960000000005395000000000539653601000000000024531300000000131450746100000000000000009999123100000010000000000000BRVALEACNOR0212"
        line = line.ljust(245)
        row = _parse_line(line)
        assert row is not None
        # open = int("0000000005289") / 100 = 52.89
        assert row["open"] == 52.89
        # volume = int("00000000013145074610") / 100 — wait, volume is 18 chars
        # Actually volume positions 171-188 = 18 chars
        # The user's line: "536010000000000024531300000000131450746100000000000000009999"
        # Let me just verify open/high/low/close are correct (they're 13 chars each)
        assert row["high"] == 53.98
        assert row["low"] == 52.57
        assert row["close"] == 53.96


# ════════════════════════════════════════════════════════════════════════════
# QUERY TESTS
# ════════════════════════════════════════════════════════════════════════════

class TestQuery:

    def test_query_by_ticker(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import query
        r = query(ticker="PETR4")
        assert r["status"] == "ok"
        assert r["count"] == 2

    def test_query_by_year(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import query
        r = query(year=2025)
        assert r["status"] == "ok"
        assert r["count"] == 3

    def test_query_date_range(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import query
        r = query(ticker="PETR4", date_from="2025-01-01", date_to="2025-01-31")
        assert r["status"] == "ok"
        assert r["count"] == 2

    def test_query_not_found(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import query
        r = query(ticker="ZZZZ4")
        assert r["status"] == "not_found"

    def test_query_limit(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import query
        r = query(year=2025, limit=1)
        assert r["status"] == "ok"
        assert r["count"] == 1


class TestStatus:

    def test_status_ok(self, cotahist_db):
        from data_sources.b3.cotahist.status_reporter import status
        r = status()
        assert r["status"] == "ok"
        assert r["total_rows"] == 3
        assert r["distinct_tickers"] == 2
        assert len(r["years_synced"]) == 1
        assert r["years_synced"][0]["year"] == 2025


class TestRoute:

    def test_route_no_mode(self):
        from data_sources.b3.cotahist import route
        r = route()
        assert r["status"] == "error"
        assert "mode required" in r["error"]

    def test_route_unknown_mode(self):
        from data_sources.b3.cotahist import route
        r = route(mode="invalid")
        assert r["status"] == "error"

    def test_route_dispatches_to_status(self, cotahist_db):
        from data_sources.b3.cotahist import route
        r = route(mode="status")
        assert r["status"] == "ok"


# ════════════════════════════════════════════════════════════════════════════
# [v1.28.2] THE SHARE-LIKE UNIVERSE + THE BDR BACKFILL PROBE
# The quote queries scoped bdi_code=2 (equities): ETFs (BDI 14) never
# reached the Painel's BOVA11/SMAL11/IVVB11 KPI row, and BDR rows (BDI
# 34/35/36, once the sync filter carries them) would have met the same
# fate. market_snapshot/quotes_for now span the share-like set and each
# row exposes its bdi_code (the callers slice); _bdr_rows_missing drives
# the one-time current-year rebuild in _sync_year.
# ════════════════════════════════════════════════════════════════════════════

class TestShareLikeUniverse:

    def test_market_snapshot_spans_the_share_like_bdIs(self, cotahist_db):
        """ETF (14), FII (12) and BDR (34) rows are quoted, each carrying
        its bdi_code — the equities-only scope is gone."""
        import sqlite3 as s3
        conn = s3.connect(str(cotahist_db))
        # two sessions so variation_pct (close vs prev) exists
        for d, bova, aapl, hgbs in (("2025-07-01", 120.0, 20.0, 9.0),
                                    ("2025-07-02", 122.4, 21.2, 9.2)):
            for sym, name, bdi, close in (("BOVA11", "ISHARES BOVA", 14, bova),
                                          ("AAPL34", "APPLE BDR", 34, aapl),
                                          ("HGBS11", "CSHG FII", 12, hgbs)):
                conn.execute(
                    "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                    " market_type, close, volume, trade_count, _ingested_at)"
                    " VALUES (?, ?, ?, ?, 10, ?, 1000, 500, 'x')",
                    (d, sym, name, bdi, close))
        conn.commit()
        conn.close()

        from data_sources.b3.cotahist.query_engine import market_snapshot
        snap = market_snapshot()
        assert snap["status"] == "ok"
        by_tk = {s["ticker"]: s for s in snap["symbols"]}
        assert by_tk["BOVA11"]["bdi_code"] == 14
        assert by_tk["AAPL34"]["bdi_code"] == 34
        assert by_tk["HGBS11"]["bdi_code"] == 12
        # close + signed variation vs the previous session
        assert by_tk["BOVA11"]["close"] == 122.4
        assert round(by_tk["BOVA11"]["variation_pct"], 2) == 2.0
        assert round(by_tk["AAPL34"]["variation_pct"], 2) == 6.0

    def test_market_snapshot_still_excludes_non_share_like_rows(self, cotahist_db):
        """Fractional (96) duplicates stay out; NULL-bdi rows stay out —
        only the share-like BDI set is quoted."""
        import sqlite3 as s3
        conn = s3.connect(str(cotahist_db))
        # proper equity rows for two sessions…
        for d, close in (("2025-06-15", 60.95), ("2025-06-16", 61.20)):
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                " market_type, close, volume, trade_count, _ingested_at)"
                " VALUES (?, 'PETR4', 'PETROBRAS', 2, 10, ?, 5.0e7, 88000, 'x')",
                (d, close))
        # …plus a fractional duplicate of the second session (bdi 96,
        # fracionário market) with a wilder close — it must not leak in
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
            " market_type, close, volume, trade_count, _ingested_at)"
            " VALUES ('2025-06-16', 'PETR4', 'PETROBRAS', 96, 70, 99.0,"
            " 100, 10, 'x')")
        conn.commit()
        conn.close()

        from data_sources.b3.cotahist.query_engine import market_snapshot
        snap = market_snapshot()
        assert snap["status"] == "ok"
        petr = [s for s in snap["symbols"] if s["ticker"] == "PETR4"]
        assert len(petr) == 1                     # one row, not the duplicate
        assert petr[0]["close"] == 61.20          # the bdi 2 (lote padrão) close
        assert round(petr[0]["variation_pct"], 2) == 0.41
        # the fixture's NULL-bdi VALE3 row never shows up
        assert "VALE3" not in {s["ticker"] for s in snap["symbols"]}

    def test_quotes_for_covers_non_equity_positions(self, cotahist_db):
        """A portfolio can hold ETFs/FIIs/BDRs — quotes_for quotes them
        (the old bdi=2 scope left those positions quote-less)."""
        import sqlite3 as s3
        conn = s3.connect(str(cotahist_db))
        for d, close in (("2025-07-01", 300.0), ("2025-07-02", 306.0)):
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                " market_type, close, volume, trade_count, _ingested_at)"
                " VALUES (?, 'IVVB11', 'ISHARES S&P 500', 14, 10, ?, 1000,"
                " 200, 'x')", (d, close))
        conn.commit()
        conn.close()

        from data_sources.b3.cotahist.query_engine import quotes_for
        r = quotes_for(["IVVB11", "NOPE4"])
        assert r["status"] == "ok"
        got = {s["ticker"]: s for s in r["symbols"]}
        assert got["IVVB11"]["close"] == 306.0
        assert round(got["IVVB11"]["variation_pct"], 2) == 2.0
        assert got["IVVB11"]["bdi_code"] == 14
        assert "NOPE4" not in got      # absent symbols degrade per-ticker


class TestBdrBackfillProbe:

    def _conn(self, db):
        import sqlite3 as s3
        c = s3.connect(str(db))
        c.row_factory = s3.Row
        return c

    def test_missing_when_the_year_has_no_bdr_rows(self, cotahist_db):
        """A pre-extension DB (equities only) reports the year BDR-less —
        the signal that makes _sync_year rebuild the current year once."""
        from data_sources.b3.cotahist.sync_engine import _bdr_rows_missing
        conn = self._conn(cotahist_db)
        try:
            assert _bdr_rows_missing(conn, 2025) is True
        finally:
            conn.close()

    def test_present_once_a_bdr_row_exists(self, cotahist_db):
        """A single BDR row anywhere in the year satisfies the probe (the
        incremental path resumes; no rebuild loop)."""
        import sqlite3 as s3
        conn = s3.connect(str(cotahist_db))
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
            " market_type, close, volume, trade_count, _ingested_at)"
            " VALUES ('2025-06-16', 'AAPL34', 'APPLE BDR', 34, 10, 21.0,"
            " 1000, 400, 'x')")
        conn.commit()
        conn.close()

        from data_sources.b3.cotahist.sync_engine import _bdr_rows_missing
        conn = self._conn(cotahist_db)
        try:
            assert _bdr_rows_missing(conn, 2025) is False
        finally:
            conn.close()

    def test_probe_is_year_scoped(self, cotahist_db):
        """BDR rows in OTHER years don't satisfy the probe for 2026."""
        import sqlite3 as s3
        conn = s3.connect(str(cotahist_db))
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
            " market_type, close, volume, trade_count, _ingested_at)"
            " VALUES ('2024-06-16', 'AAPL34', 'APPLE BDR', 34, 10, 21.0,"
            " 1000, 400, 'x')")
        conn.commit()
        conn.close()

        from data_sources.b3.cotahist.sync_engine import _bdr_rows_missing
        conn = self._conn(cotahist_db)
        try:
            assert _bdr_rows_missing(conn, 2026) is True
        finally:
            conn.close()


class TestRange52w:
    """[v1.28.3] range_52w() — the trailing-52-week high/low per symbol
    (the Painel's Tickers Observados "Máx/Mín 52 sem" columns)."""

    def _seed(self, db, rows):
        """rows: (refdate, symbol, bdi, high, low, close[, market_type[,
        spec_code]])"""
        import sqlite3 as s3
        conn = s3.connect(str(db))
        for r in rows:
            mt = r[6] if len(r) > 6 else 10
            spec = r[7] if len(r) > 7 else None
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                " market_type, spec_code, high, low, close, volume,"
                " trade_count, _ingested_at)"
                " VALUES (?, ?, 'X', ?, ?, ?, ?, ?, ?, 1000, 100, 'x')",
                (r[0], r[1], r[2], mt, spec, r[3], r[4], r[5]))
        conn.commit()
        conn.close()

    def test_high_low_over_the_trailing_window(self, cotahist_db):
        """MAX(high)/MIN(low) over the DB's last 365 days — the anchor is
        the DB's own latest refdate, not the wall clock."""
        self._seed(cotahist_db, [
            ("2026-11-20", "PETR4", 2, 40.10, 38.00, 39.00),   # in-window high
            ("2026-10-15", "PETR4", 2, 36.00, 30.15, 31.00),   # in-window low
            ("2025-11-19", "PETR4", 2, 99.00, 25.00, 98.00),   # 1d before cutoff — OUT
            ("2025-06-10", "PETR4", 2, 41.00, 39.00, 40.50),   # ~17 months old — OUT
        ])
        from data_sources.b3.cotahist.query_engine import range_52w
        res = range_52w(["PETR4"])
        assert res["status"] == "ok"
        assert res["ref_date"] == "2026-11-20"
        assert res["window_from"] == "2025-11-20"
        row = res["symbols"][0]
        assert row["ticker"] == "PETR4"
        assert row["high_52"] == 40.10          # the 99.00 print is outside
        assert row["low_52"] == 30.15           # the 25.00 print is outside

    def test_dirrec_rights_never_own_the_range_or_series(self, cotahist_db):
        """[v2.0.20] DIR/REC (subscription rights/receipts) ride the SAME
        symbol + a share-like BDI as the share itself, but are NOT the
        instrument: a stub-priced right row used to own the 52-week MIN
        (the live "Mín 52 sem R$ 0,40" on a R$ 38 share) and dented the
        sparkline series. Every share-like universe query excludes them.
        """
        self._seed(cotahist_db, [
            # the real share sessions
            ("2026-11-20", "PETR4", 2, 40.10, 38.00, 39.00, 10, "PN      N2"),
            ("2026-10-15", "PETR4", 2, 36.00, 30.15, 31.00, 10, "PN  ATZ N2"),
            # the rights stubs — bdi 14 (the ETF code DIR/REC rows also
            # carry on real files) and bdi 96, both market 10
            ("2026-11-01", "PETR4", 14, 0.60, 0.40, 0.50, 10, "DIR/REC"),
            ("2026-11-02", "PETR4", 96, 0.70, 0.45, 0.55, 10, "DIR/REC"),
            # an ETF on the same days (the CI spec must stay quotable)
            ("2026-11-20", "BOVA11", 14, 130.00, 125.00, 129.00, 10, "CI"),
        ])
        from data_sources.b3.cotahist.query_engine import (
            range_52w, series_52w, quotes_for)
        res = range_52w(["PETR4"])
        row = res["symbols"][0]
        # the rights never own the MIN — the share's own low does
        assert row["low_52"] == 30.15 and row["high_52"] == 40.10
        s = series_52w(["PETR4"])
        pts = s["symbols"][0]["points"]
        assert 0.40 not in pts and 0.50 not in pts   # no stub in the spark
        # the quote read: a rights-only latest session must not shadow
        # the share's own last close (dedup by volume already handles
        # same-day; the DIR/REC row is simply out of the universe)
        q = quotes_for(["PETR4", "BOVA11"])
        by_tk = {r["ticker"]: r for r in q["symbols"]}
        assert by_tk["PETR4"]["close"] == 39.00
        assert by_tk["BOVA11"]["close"] == 129.00

    def test_universe_and_zero_print_guards(self, cotahist_db):
        """Fractional duplicates stay out; a spurious zero LOW never owns
        the MIN; unrequested/absent symbols are simply missing."""
        self._seed(cotahist_db, [
            ("2026-11-20", "VALE3", 2, 70.00, 65.00, 68.00),
            # zero-low print same session — the WHOLE row is dropped
            # (a corrupt print's high must not own the MAX either)
            ("2026-11-20", "VALE3", 2, 71.00, 0.0, 68.50),
            # fractional duplicate (bdi 96, mercado 70) with wilder prices
            ("2026-11-20", "VALE3", 96, 95.00, 50.00, 90.00, 70),
            # an ETF — share-like, so it IS quoted
            ("2026-11-20", "BOVA11", 14, 130.00, 125.00, 129.00),
        ])
        from data_sources.b3.cotahist.query_engine import range_52w
        res = range_52w(["VALE3", "BOVA11", "ZZZZ99"])
        assert res["status"] == "ok"
        by_tk = {s["ticker"]: s for s in res["symbols"]}
        assert by_tk["VALE3"]["high_52"] == 70.00   # the 71.00 row is gone
        assert by_tk["VALE3"]["low_52"] == 65.00     # not the 0.0, not the 50
        assert by_tk["BOVA11"]["high_52"] == 130.00  # ETF in the universe
        assert "ZZZZ99" not in by_tk                 # never-traded: absent

    def test_empty_request_short_circuits(self, cotahist_db):
        from data_sources.b3.cotahist.query_engine import range_52w
        res = range_52w([])
        assert res == {"status": "ok", "symbols": [],
                       "window_from": "", "ref_date": ""}
        # garbage shapes are dropped by the _SYMBOL_RE guard → same shape
        assert range_52w(["not a ticker!"])["status"] == "ok"


def test_the_baseline_reads_are_seek_bound(cotahist_db):
    """[1.0.0.30] THE O(TABLE)→O(SEEK) REWRITE'S OWN PIN (the user's
    FOURTH straight slow-💼 report — the baselines leg pinned at 10.5s):
    recent_sessions' DISTINCT over the IN-list built a TEMP B-TREE over
    the WHOLE table before the LIMIT could stop it, and
    closes_on_or_before's outer join walked the full market_type×bdi
    index — both O(table) per call on a real cotahist (0.92s and 1.5s
    on a 3.2M-row bench; ~20M real ≈ 6-10s), the 1.0.0.29 shelf never
    had a chance. The plans are pinned now: the per-bdi GROUP BY
    STREAMS the index (no temp structure), and the per-symbol MAX
    read rides the symbol_date index — the cost answers the QUESTION,
    never the table (EXPLAIN plans are data-size-independent, so the
    pin is deterministic on any db)."""
    from data_sources.b3.cotahist.catalog import ensure_indexes, connect

    # the belt is the production boot's own step — the fixture seeds the
    # table, the belt guarantees the plans below
    conn = connect(read_only=False)
    try:
        ensure_indexes(conn)
        conn.commit()
    finally:
        conn.close()

    conn = connect(read_only=True)
    try:
        # [1.0.0.31] z.ai's P3-5 / openai's Q8 — THE PINS RUN THE
        # PRODUCTION SQL now (the 1.0.0.30 stand-ins omitted
        # _NOT_DIRREC, the bdi IN list and close>0: a future change
        # that made one of those planner-relevant would pass the pin
        # while the production query regressed). The exact literals,
        # built from the production module's own constants.
        from data_sources.b3.cotahist.query_engine import (
            _NOT_DIRREC as _ND, _BDI_IN, BDI_SHARE_LIKE)

        # (1) the sessions calendar — the production per-bdi GROUP BY
        # shape (recent_sessions' own arm, verbatim): index-streamed,
        # LIMIT-stoppable
        for _bdi in sorted(BDI_SHARE_LIKE):
            plan = "\n".join(
                str(r[3]) for r in conn.execute(
                    "EXPLAIN QUERY PLAN SELECT refdate FROM cotahist"
                    " WHERE market_type = 10 AND bdi_code = ?"
                    f" {_ND}"
                    " GROUP BY refdate"
                    " ORDER BY refdate DESC LIMIT ?",
                    (_bdi, 22)))
            assert "TEMP B-TREE" not in plan, (
                f"the session calendar went back to a temp structure "
                f"(the O(table) DISTINCT shape — the slow 💼 card's "
                f"baselines leg, bdi {_bdi}): {plan}")
            assert "idx_cotahist_mt_bdi_date" in plan, plan

        # (2) the per-symbol MAX read — the production two-seek shape
        # (closes_on_or_before's first seek, verbatim): the
        # symbol_date index bounds both the symbol and the refdate<= arm
        plan2 = "\n".join(
            str(r[3]) for r in conn.execute(
                "EXPLAIN QUERY PLAN SELECT MAX(refdate) FROM cotahist"
                " WHERE symbol = ? AND market_type = 10"
                f" AND bdi_code IN {_BDI_IN}"
                " AND close IS NOT NULL AND close > 0"
                " AND refdate <= ?"
                f" {_ND}",
                ("PETR4", "2025-12-31")))
        assert "SCAN cotahist" not in plan2, (
            f"the per-symbol baseline read scans the table again "
            f"(the O(table) outer-join shape): {plan2}")
        assert "idx_cotahist_symbol_date" in plan2, plan2

        # (3) [1.0.0.31] THE SECOND SEEK — the same-day duplicate fetch
        # (closes_on_or_before's day read, verbatim). The planner picks
        # idx_cotahist_mt_bdi_date here (refdate is EQUALITY-bound, so
        # the market_type+bdi+refdate arm is the tightest) — a bounded
        # SEARCH through an index either way, never a table walk.
        plan3 = "\n".join(
            str(r[3]) for r in conn.execute(
                "EXPLAIN QUERY PLAN SELECT refdate, close, volume,"
                " trade_count FROM cotahist"
                " WHERE symbol = ? AND refdate = ?"
                " AND market_type = 10"
                f" AND bdi_code IN {_BDI_IN}"
                " AND close IS NOT NULL AND close > 0"
                f" {_ND}",
                ("PETR4", "2025-12-31")))
        assert "SCAN cotahist" not in plan3, (
            f"the same-day duplicate fetch scans the table "
            f"(the second seek regressed): {plan3}")
        assert "USING INDEX idx_cotahist" in plan3, plan3
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════════
# [1.0.0.32] THE PROMOTED SERIES FAMILY (z.ai's Q7 #1 on the 1.0.0.31 seam
# audit — the money-path read the three WebUI tools used to duplicate
# privately against skills' _cotahist_db)
# ══════════════════════════════════════════════════════════════════════════

class TestPromotedSeriesFamily:

    def test_price_series_dedup_rights_and_bounds(self, cotahist_db):
        """The engine's price_series owns the walk the tools shared:
        ONE row per session (the highest-volume duplicate wins), the
        DIR/REC rights rows out, and inclusive date bounds."""
        from data_sources.b3.cotahist.query_engine import price_series
        conn = sqlite3.connect(str(cotahist_db))
        # an ISIN-variant duplicate on 2025-01-03 with a HIGHER volume
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, close, "
            "volume, isin, market_type, _ingested_at) VALUES "
            "('2025-01-03', 'PETR4', 'PETROBRAS', 41.0, 90000000, "
            "'BRPETRACNPR6', 10, 'x')")
        # a rights row on the same session, the LOUDEST volume of all
        # (DIR/REC spec — must never win the session)
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, close, "
            "volume, isin, market_type, spec_code, _ingested_at) VALUES "
            "('2025-01-03', 'PETR4', 'PETROBRAS', 0.50, 99999999, "
            "'BRPETRACNPR6', 10, 'DIR/REC 100', 'x')")
        conn.commit()
        conn.close()
        rows = price_series("PETR4")
        assert [r["refdate"] for r in rows] == ["2025-01-02", "2025-01-03"]
        by_date = {r["refdate"]: r for r in rows}
        assert by_date["2025-01-02"]["close"] == 38.95
        assert by_date["2025-01-03"]["close"] == 41.0, (
            "the higher-volume duplicate wins the session")
        # inclusive bounds
        assert [r["refdate"] for r in
                price_series("PETR4", date_from="2025-01-03")] == \
            ["2025-01-03"]
        assert [r["refdate"] for r in
                price_series("PETR4", date_to="2025-01-02")] == \
            ["2025-01-02"]
        # an unknown symbol / a broken db degrade to EMPTY, never raise
        assert price_series("NOPE5") == []
        assert price_series("") == []

    def test_the_volume_tie_breaks_on_the_busier_tape_not_the_price(
            self, cotahist_db):
        """[1.0.0.36] THE THREE-KEY LADDER (openai's P3-8 on 1.0.0.35):
        the 1.0.0.35 dedup broke an identical-volume tie on the HIGHER
        close — an upward selection bias — and the baseline read already
        used (volume, trade_count, close). price_series and price_at
        walk the same three keys now: the busier TAPE (more trades)
        wins an equal-volume pair, even at the LOWER price; close stays
        the deterministic LAST resort only."""
        from data_sources.b3.cotahist.query_engine import (
            price_at, price_series)
        conn = sqlite3.connect(str(cotahist_db))
        # equal volume on 2025-01-02: 100 trades @ 99.0 vs 900 trades
        # @ 30.0 — the busier tape wins, never the higher price
        # [1.0.0.37] the volume literals are PLAIN digits inside the
        # SQL string (the user's own Windows run caught 1.0.0.36 red:
        # ``5_000_000`` is a PYTHON numeric literal — SQLite reads it
        # as the token error "unrecognized token: 5_000_000")
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
            " market_type, close, volume, trade_count, _ingested_at)"
            " VALUES ('2025-01-02', 'VALE3', 'VALE', 2, 10,"
            " 99.0, 5000000, 100, 'x')")
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
            " market_type, close, volume, trade_count, _ingested_at)"
            " VALUES ('2025-01-02', 'VALE3', 'VALE', 2, 10,"
            " 30.0, 5000000, 900, 'x')")
        conn.commit()
        conn.close()
        rows = price_series("VALE3", date_from="2025-01-02",
                            date_to="2025-01-02")
        assert rows == [{"refdate": "2025-01-02", "close": 30.0,
                         "volume": 5_000_000.0}], (
            "an equal-volume tie answers the BUSIER tape (900 trades), "
            "never the higher close (99.0) — no price bias")
        r = price_at("VALE3", "2025-01-02")
        assert r["close"] == 30.0, (
            "the point read walks the SAME three-key ladder as the "
            "series read")

    def test_price_at_is_the_indexed_point_read_of_the_same_predicate(
            self, cotahist_db):
        """[1.0.0.34] THE POINT LOOKUP (openai's P2-5 + deepseek's
        P2-1 on the 1.0.0.33 reviews): the skills delegation made
        price_at the clean SERIES' last row — every distinct date paid
        a full-history read. The engine's own price_at is the same
        predicate (bdi ladder · DIR/REC out · highest-volume dedup on
        the target session) as TWO indexed queries — pinned against
        the series' own answers."""
        from data_sources.b3.cotahist.query_engine import (
            price_at, price_series)
        conn = sqlite3.connect(str(cotahist_db))
        # an ISIN-variant duplicate on 2025-01-03 with a HIGHER volume
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, close, "
            "volume, isin, market_type, _ingested_at) VALUES "
            "('2025-01-03', 'PETR4', 'PETROBRAS', 41.0, 90000000, "
            "'BRPETRACNPR6', 10, 'x')")
        # a DIR/REC stub on the same session, the LOUDEST volume of all
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, close, "
            "volume, isin, market_type, spec_code, _ingested_at) VALUES "
            "('2025-01-03', 'PETR4', 'PETROBRAS', 0.50, 99999999, "
            "'BRPETRACNPR6', 10, 'DIR/REC 100', 'x')")
        conn.commit()
        conn.close()
        # the latest session at-or-before a mid-window date
        r = price_at("PETR4", "2025-01-03")
        assert r == {"refdate": "2025-01-03", "close": 41.0,
                     "volume": 90000000.0}, (
            "the highest-volume duplicate wins the point's session, "
            "never the DIR/REC stub")
        # a date BETWEEN sessions answers the EARLIER session
        r2 = price_at("PETR4", "2025-06-01")
        assert r2["refdate"] == "2025-01-03" and r2["close"] == 41.0
        # the series' own last row IS the point read (the adapter's
        # contract): same predicate, same answer, one point query
        rows = price_series("PETR4")
        last = rows[-1]
        assert (r2["refdate"], r2["close"]) == (last["refdate"],
                                                last["close"])
        # an empty bound = the last clean session on record
        r3 = price_at("PETR4", "")
        assert r3["refdate"] == "2025-01-03"
        # a bound before the first session / unknown symbol degrade
        # to None, never raise
        assert price_at("PETR4", "2024-01-01") is None
        assert price_at("NOPE5", "2025-01-03") is None

    def test_total_volume_windows_and_misses(self, cotahist_db,
                                              monkeypatch):
        """The liquidity aggregate the screener used to own privately:
        Σ volume per symbol inside the window, 0.0 outside it and for
        symbols with no rows.

        [1.0.0.36] THE FROZEN WINDOW (the shifted-clock runs' bomb):
        the seeded sessions sit at 2025-01-02/03 while the 800-day
        window read the live clock — past 2027-01-04 the wide window
        no longer reaches the seeds and the sums read 0. The window's
        clock (query_engine's ``date.today()``) is frozen to the
        fixtures' world (late 2026), and the test's own expectations
        ride the same date."""
        from datetime import date as _date

        class _FrozenDate(_date):
            @classmethod
            def today(cls):
                return _date(2026, 12, 15)

        import data_sources.b3.cotahist.query_engine as qe
        monkeypatch.setattr(qe, "date", _FrozenDate)
        from data_sources.b3.cotahist.query_engine import total_volume
        conn = sqlite3.connect(str(cotahist_db))
        # an ISIN-variant duplicate on 2025-01-03 with a HIGHER volume
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name, close, "
            "volume, isin, market_type, _ingested_at) VALUES "
            "('2025-01-03', 'PETR4', 'PETROBRAS', 41.0, 90000000, "
            "'BRPETRACNPR6', 10, 'x')")
        conn.commit()
        conn.close()
        wide = total_volume(["PETR4", "VALE3", "NOPE5"], days=800)
        assert wide["PETR4"] == 195000000.0     # 50M + 55M + the 90M duplicate
        # (an aggregate SUMs every row — the original screener SQL's own
        # semantics, no session dedup)
        assert wide["VALE3"] == 40000000.0
        assert wide["NOPE5"] == 0.0
        # the window is honest: 30 days back from today excludes 2025-01
        narrow = total_volume(["PETR4", "VALE3"], days=30)
        assert narrow["PETR4"] == 0.0 and narrow["VALE3"] == 0.0

    def test_series_range_first_last(self, cotahist_db):
        """The backtest form's range read, promoted beside the family."""
        from data_sources.b3.cotahist.query_engine import series_range
        rng = series_range("PETR4")
        assert rng == {"first": "2025-01-02", "last": "2025-01-03"}
        assert series_range("NOPE5") == {"first": "", "last": ""}

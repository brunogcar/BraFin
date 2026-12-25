"""data_sources/b3/index/query_engine.py -- Read B3 index data from local DB.

Query modes:
  index(code)           -- get latest composition of an index
  constituents(code)    -- same as index() (alias)
  search(query)         -- search catalog by name
  summary()             -- overview of all synced indices
  history(code, days)   -- get historical compositions (for tracking changes)
  ticker_search(ticker) -- find which indices a ticker belongs to
"""
from __future__ import annotations

from data_sources.b3.index.catalog import INDEX_CATALOG, connect


def index(index_code: str = "") -> dict:
    """Get the latest composition of an index.

    Args:
        index_code: B3 index code (IBOV, SMLL, etc).

    Returns:
        Dict with index info + constituents list.
    """
    if not index_code:
        return {"status": "error", "error": "index_code is required"}

    conn = connect(read_only=True)
    try:
        cat = conn.execute(
            "SELECT * FROM index_catalog WHERE code = ?", (index_code,)
        ).fetchone()
        if not cat:
            return {"status": "not_found", "error": f"Index {index_code} not in catalog"}

        sync = conn.execute(
            "SELECT * FROM sync_state WHERE index_code = ?", (index_code,)
        ).fetchone()
        if not sync or not sync["last_date"]:
            return {"status": "not_found", "index": index_code,
                    "error": f"No data for index {index_code}. Run sync first."}

        ref_date = sync["last_date"]
        rows = conn.execute(
            """SELECT ticker, company_name, type, theorical_qty,
                      participation, rank, ref_date
               FROM index_constituents
               WHERE index_code = ? AND ref_date = ?
               ORDER BY rank ASC""",
            (index_code, ref_date),
        ).fetchall()

        constituents = [{
            "ticker": r["ticker"],
            "company_name": r["company_name"],
            "type": r["type"],
            "theorical_qty": r["theorical_qty"],
            "participation": r["participation"],
            "rank": r["rank"],
        } for r in rows]

        return {
            "status": "ok",
            "index": index_code,
            "name": cat["name"],
            "description": cat["description"],
            "ref_date": ref_date,
            "constituent_count": len(constituents),
            "constituents": constituents,
            "synced_at": sync["synced_at"],
        }
    finally:
        conn.close()


def bdrx_tickers() -> list[str]:
    """[1.0.0.32] THE BDRX CONSTITUENTS, PROMOTED (z.ai's Q7 #2 ·
    openai's second pick on the 1.0.0.31 seam audit): the WebUI's BDRs
    agenda (mercado/dividendos) and the sync status table
    (routes/sync) used to lazily import the dividends SYNC ENGINE's
    private ``_bdrx_tickers`` — a read path dragging sync machinery
    into the Mercado page. BDRX membership is THIS source's own
    domain: the public read answers from the same index() walk,
    sorted, empty on any miss (the caller's own honest degrade), and
    gives the index service, the sync seed and any future skill ONE
    consistent definition of the eligible BDR universe."""
    try:
        res = index("BDRX")
        if not isinstance(res, dict) or res.get("status") != "ok":
            return []
        return sorted({
            str(c.get("ticker") or "").upper()
            for c in res.get("constituents") or []
            if c.get("ticker")
        })
    except Exception:
        return []


def search(query: str = "") -> dict:
    """Search the index catalog by name or code.

    Args:
        query: Search string (case-insensitive).
    """
    conn = connect(read_only=True)
    try:
        if not query:
            rows = conn.execute("SELECT * FROM index_catalog ORDER BY code").fetchall()
        else:
            pattern = f"%{query.upper()}%"
            rows = conn.execute(
                """SELECT * FROM index_catalog
                   WHERE code LIKE ? OR name LIKE ? OR description LIKE ?
                   ORDER BY code""",
                (pattern, pattern, pattern),
            ).fetchall()

        return {
            "status": "ok",
            "query": query,
            "count": len(rows),
            "indices": [{
                "code": r["code"],
                "name": r["name"],
                "description": r["description"],
                "active": bool(r["active"]),
            } for r in rows],
        }
    finally:
        conn.close()


def summary() -> dict:
    """Get overview of all synced indices."""
    conn = connect(read_only=True)
    try:
        rows = conn.execute(
            """SELECT c.code, c.name, c.description, c.active,
                      s.last_date, s.row_count, s.synced_at
               FROM index_catalog c
               LEFT JOIN sync_state s ON c.code = s.index_code
               ORDER BY c.active DESC, c.code"""
        ).fetchall()

        return {
            "status": "ok",
            "total_indices": len(rows),
            "active_indices": sum(1 for r in rows if r["active"]),
            "indices": [{
                "code": r["code"],
                "name": r["name"],
                "description": r["description"],
                "active": bool(r["active"]),
                "last_date": r["last_date"] or "",
                "constituent_count": r["row_count"] or 0,
                "synced_at": r["synced_at"] or "",
            } for r in rows],
        }
    finally:
        conn.close()


def history(index_code: str = "", days: int = 90) -> dict:
    """Get historical compositions for tracking index changes over time.

    Args:
        index_code: B3 index code.
        days: Number of days of history to retrieve.

    Returns:
        Dict with list of ref_dates + constituent snapshots.
    """
    if not index_code:
        return {"status": "error", "error": "index_code is required"}

    conn = connect(read_only=True)
    try:
        # [1.0.0.37] THE BRASÍLIA BOUND IS A PARAMETER (mistral's F3 on
        # the 1.0.0.36 reviews): ``ref_date >= date('now', ?)`` read
        # SQLite's own UTC wall clock — unshiftable by the clock-shift
        # CI legs and three hours off the BRT session calendar. The
        # bound computes the Brasília day in Python
        # (data_sources/b3/_br_date.py) and binds as a plain value.
        from datetime import date as _date, timedelta as _td
        from data_sources.b3._br_date import br_today
        _bound = (_date.fromisoformat(br_today())
                  - _td(days=days)).isoformat()
        dates = conn.execute(
            """SELECT DISTINCT ref_date FROM index_constituents
               WHERE index_code = ? AND ref_date >= ?
               ORDER BY ref_date DESC""",
            (index_code, _bound),
        ).fetchall()

        if not dates:
            return {"status": "not_found", "index": index_code,
                    "error": f"No historical data for {index_code}"}

        snapshots = []
        for d in dates:
            ref_date = d["ref_date"]
            rows = conn.execute(
                """SELECT ticker, company_name, participation, rank
                   FROM index_constituents
                   WHERE index_code = ? AND ref_date = ?
                   ORDER BY rank ASC""",
                (index_code, ref_date),
            ).fetchall()
            snapshots.append({
                "ref_date": ref_date,
                "constituent_count": len(rows),
                "top_10": [{
                    "ticker": r["ticker"],
                    "company_name": r["company_name"],
                    "participation": r["participation"],
                    "rank": r["rank"],
                } for r in rows[:10]],
            })

        return {
            "status": "ok",
            "index": index_code,
            "days": days,
            "snapshot_count": len(snapshots),
            "snapshots": snapshots,
        }
    finally:
        conn.close()


def ticker_search(ticker: str = "") -> dict:
    """Find which indices a ticker belongs to.

    Args:
        ticker: B3 ticker (PETR4, VALE3, etc).

    Returns:
        Dict with list of indices the ticker is a constituent of.
    """
    if not ticker:
        return {"status": "error", "error": "ticker is required"}

    ticker = ticker.strip().upper()
    conn = connect(read_only=True)
    try:
        rows = conn.execute(
            """SELECT ic.index_code, cat.name, ic.participation, ic.rank,
                      ic.ref_date, ic.company_name
               FROM index_constituents ic
               JOIN index_catalog cat ON ic.index_code = cat.code
               WHERE ic.ticker = ?
                 AND ic.ref_date = (
                     SELECT MAX(ref_date) FROM index_constituents WHERE index_code = ic.index_code
                 )
               ORDER BY ic.participation DESC""",
            (ticker,),
        ).fetchall()

        if not rows:
            return {"status": "not_found", "ticker": ticker,
                    "error": f"Ticker {ticker} not found in any index"}

        return {
            "status": "ok",
            "ticker": ticker,
            "company_name": rows[0]["company_name"] if rows else "",
            "index_count": len(rows),
            "indices": [{
                "index": r["index_code"],
                "name": r["name"],
                "participation": r["participation"],
                "rank": r["rank"],
                "ref_date": r["ref_date"],
            } for r in rows],
        }
    finally:
        conn.close()


def rank_history(index_code: str = "", days: int = 400) -> dict:
    """[v2.0.11] Per-sync rank snapshots for one index (ALL constituents).

    The rank every sync saw, per (ticker, snap_date) — the data the
    WebUI's "Evolução do rank" section reads to show a company RISING
    or FALLING in its index over time.

    [v2.1.7 fix] THE HISTORY NO LONGER WAITS FOR A RE-SYNC: the v2.0.11
    read walked ONLY rank_history — a table the sync engine backfills
    the FIRST time it runs after v2.0.11, so a user who had not
    re-synced b3-index since the feature shipped read an EMPTY table
    and saw NOTHING on the index pages ("i still dont see anything,
    no charts so far"). The read now UNIONS the index_constituents
    history — the table every sync has ALWAYS preserved (INSERT OR
    REPLACE on (index_code, ticker, ref_date)) — filling every date
    rank_history does not carry yet. rank_history still WINS on the
    dates it has (the live per-sync record); the constituents history
    only fills the gaps, so the evolution renders from the very first
    run with whatever history the DB already holds.

    Returns:
        {"status": "ok", "index", "dates": [snap_date ASC],
         "rows": [{ticker, company_name, snap_date, rank, participation}]}
    """
    if not index_code:
        return {"status": "error", "error": "index_code is required"}

    conn = connect(read_only=True)
    try:
        # [1.0.0.37] THE BRASÍLIA BOUND IS A PARAMETER (mistral's F3 —
        # see history()'s own note): both halves of the UNION bind the
        # same Python-computed BRT day; ``date('now')`` is gone from
        # this query.
        from datetime import date as _date, timedelta as _td
        from data_sources.b3._br_date import br_today
        _bound = (_date.fromisoformat(br_today())
                  - _td(days=days)).isoformat()
        rows = conn.execute(
            """SELECT ticker, company_name, snap_date, rank, participation
               FROM rank_history
               WHERE index_code = ? AND snap_date >= ?
               UNION ALL
               SELECT c.ticker, c.company_name, c.ref_date, c.rank,
                      c.participation
               FROM index_constituents c
               WHERE c.index_code = ?
                 AND c.ref_date >= ?
                 AND c.ref_date NOT IN (
                     SELECT DISTINCT snap_date FROM rank_history
                     WHERE index_code = ?)
               ORDER BY snap_date ASC, rank ASC""",
            (index_code, _bound,
             index_code, _bound,
             index_code),
        ).fetchall()
        if not rows:
            return {"status": "not_found", "index": index_code,
                    "error": f"No rank history for {index_code}"}
        dates = sorted({r["snap_date"] for r in rows})

        return {
            "status": "ok",
            "index": index_code,
            "snapshot_count": len(dates),
            "dates": dates,
            "rows": [{
                "ticker": r["ticker"],
                "company_name": r["company_name"] or "",
                "snap_date": r["snap_date"],
                "rank": r["rank"],
                "participation": r["participation"],
            } for r in rows],
        }
    finally:
        conn.close()

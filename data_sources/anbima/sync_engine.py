"""data_sources/anbima/sync_engine.py -- Sync the ANBIMA ETTJ to SQLite.

One sync = one business day's curve (the fetch's ladder answers the
last PUBLISHED date). The observations accumulate: every sync day adds
a ref_date, so a month of daily syncs owns a month of curves — the
history the DDM page never shows.

Honesty contracts (the DDM family's own, at birth):
  - a 200 that parses to ZERO observations is an ERROR (the format
    changed — named, never "ok with 0 rows");
  - the sync_state stamp carries the ref_date that actually landed.
"""
from __future__ import annotations

import logging

from data_sources.anbima.catalog import connect, ensure_schema
from data_sources.anbima.fetcher import fetch_ettj_csv, parse_ettj_csv

_log = logging.getLogger("ddm.anbima")


def sync_all(force: bool = False) -> dict:
    """Fetch today's (or the last published) ETTJ curve → ettj.db.

    Returns: {"status": "ok"|"error", "rows": <int>,
              "last_date": <str>, "synced_at": <iso>}
    """
    page = fetch_ettj_csv()
    if page.get("status") != "ok":
        return {"status": "error", "error": page.get("error", "?")}

    parsed = parse_ettj_csv(page.get("csv", ""), page.get("ref_date", ""))
    obs = parsed.get("observations") or []
    params = parsed.get("ns_params") or []
    if not obs and not params:
        return {
            "status": "error",
            "error": ("O CSV veio (HTTP 200) porém o parser respondeu "
                      "0 observações — o formato mudou? Nada gravado."),
        }

    ref_date = page.get("ref_date", "")
    now = None
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    _log.info("[anbima] ETTJ %s: %d observações · %d curvas NS",
              ref_date, len(obs), len(params))

    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        try:
            for o in obs:
                # the Circular 3.361 rows only FILL vertices the main
                # table lacks — the main table's value wins a
                # disagreement (see the parser's own note).
                sql = ("INSERT OR IGNORE INTO ettj_observations "
                       if o.get("from_circular") else
                       "INSERT OR REPLACE INTO ettj_observations ")
                conn.execute(
                    sql +
                    "(ref_date, vertex_days, curve, rate, synced_at) "
                    "VALUES (?,?,?,?,?)",
                    (o["ref_date"], o["vertex_days"], o["curve"],
                     o["rate"], now))
            for p in params:
                conn.execute(
                    "INSERT OR REPLACE INTO ettj_ns_params "
                    "(ref_date, curve, beta_1, beta_2, beta_3, beta_4, "
                    " lambda_1, lambda_2, synced_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (p["ref_date"], p["curve"], p["beta_1"], p["beta_2"],
                     p["beta_3"], p["beta_4"], p["lambda_1"],
                     p["lambda_2"], now))
            row_count = conn.execute(
                "SELECT COUNT(*) AS n FROM ettj_observations"
            ).fetchone()["n"]
            conn.execute(
                "INSERT OR REPLACE INTO sync_state "
                "(slug, last_date, synced_at, row_count) "
                "VALUES ('ettj', ?, ?, ?)",
                (ref_date, now, row_count))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()

    return {
        "status": "ok", "rows": len(obs), "last_date": ref_date,
        "synced_at": now, "checked_in": True,
    }

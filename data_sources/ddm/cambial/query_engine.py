"""data_sources/ddm/cambial/query_engine.py -- Read-only queries
against cambial.db.

[1.0.0.40] The Mercado page's Fluxo Cambial family reads through
here (the webui never writes SQL of its own — the family's single
data layer):

  - summary()            → the five KPI rows (hoje/semana/mês/ano/12m)
  - by_scope(scope, limit) → the histórico rows (semana|mes|ano),
                             newest first
  - monthly(limit)       → the MÊS grain ascending (the chart's bars)
  - summary_state()      → the sync stamp (status/error payloads)
"""
from __future__ import annotations

from data_sources.ddm.cambial.catalog import connect


def summary() -> dict:
    """{"status": "ok", "summary": {key: row}, "last_date": <str>}."""
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    try:
        rows = list(conn.execute(
            "SELECT period_key, period_label, ref_date, total, "
            "comercial, financeiro, synced_at FROM cambial_summary"
        ).fetchall())
        stamp = conn.execute(
            "SELECT last_date, synced_at, row_count FROM sync_state "
            "WHERE slug='cambial'").fetchone()
        return {
            "status": "ok",
            "summary": {r["period_key"]: dict(r) for r in rows},
            "last_date": (stamp["last_date"] if stamp else ""),
            "synced_at": (stamp["synced_at"] if stamp else ""),
        }
    finally:
        conn.close()


def by_scope(scope: str, limit: int = 0) -> dict:
    """The histórico rows for one grain, newest first.

    Args:
        scope: 'semana' | 'mes' | 'ano'.
        limit: max rows (0 = all).
    """
    if scope not in ("semana", "mes", "ano"):
        return {"status": "error",
                "error": f"escopo inválido: {scope!r}"}
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    try:
        sql = ("SELECT scope, ref, period_label, period_start, "
               "period_end, total, comercial, financeiro, synced_at "
               "FROM cambial_observations WHERE scope=? "
               "ORDER BY ref DESC")
        params: tuple = (scope,)
        if limit and limit > 0:
            sql += " LIMIT ?"
            params = (scope, limit)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return {"status": "ok", "count": len(rows),
                "observations": rows}
    finally:
        conn.close()


def monthly(limit: int = 0) -> dict:
    """The MÊS grain ascending (oldest first) — the chart's bars."""
    res = by_scope("mes", limit=0)
    if res.get("status") != "ok":
        return res
    res["observations"] = list(reversed(res["observations"]))
    if limit and limit > 0:
        res["observations"] = res["observations"][-limit:]
    res["count"] = len(res["observations"])
    return res

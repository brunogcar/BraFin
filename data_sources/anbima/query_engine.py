"""data_sources/anbima/query_engine.py -- Read-only queries against
ettj.db.

The Mercado page's Curvas family reads through here:
  - curves(dates, curve)  → the vertices series per date (chart lines)
  - latest_dates(n)      → the n most recent curve dates
  - latest(curve)        → the newest curve + the previous one's
                           deltas (the table's Variação p.b.)
"""
from __future__ import annotations

from data_sources.anbima.catalog import connect

# the three curves the DDM page's own tabs name (Prefixada · IPCA+ ·
# Inflação implícita) — the user's chart tabs are this list.
CURVES = ("pref", "ipca", "implicita")


def latest_dates(n: int = 3) -> dict:
    """The most recent curve dates (newest first)."""
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    try:
        rows = [r["d"] for r in conn.execute(
            "SELECT DISTINCT ref_date AS d FROM ettj_observations "
            "ORDER BY ref_date DESC LIMIT ?", (max(1, n),)).fetchall()]
        return {"status": "ok", "dates": rows}
    finally:
        conn.close()


def curve_on(ref_date: str, curve: str) -> dict:
    """One curve's vertices for one date: {"observations":
    [{"vertex_days", "years", "rate"}…]} ascending."""
    if curve not in CURVES:
        return {"status": "error", "error": f"curva inválida: {curve!r}"}
    try:
        conn = connect(read_only=True)
    except FileNotFoundError as e:
        return {"status": "not_synced", "error": str(e)}
    try:
        rows = list(conn.execute(
            "SELECT vertex_days, rate FROM ettj_observations "
            "WHERE ref_date=? AND curve=? ORDER BY vertex_days",
            (ref_date, curve)).fetchall())
        return {
            "status": "ok", "ref_date": ref_date, "curve": curve,
            "observations": [
                {"vertex_days": r["vertex_days"],
                 "years": round(r["vertex_days"] / 252.0, 2),
                 "rate": r["rate"]} for r in rows]}
    finally:
        conn.close()


def family_snapshot(curve: str, dates: int = 3) -> dict:
    """The chart + table read: the `dates` most recent curves for one
    curve type, newest first, each with the per-vertex delta (p.b.)
    against the previous date in the family."""
    ld = latest_dates(dates)
    if ld.get("status") != "ok":
        return ld
    out_dates = ld["dates"]
    if not out_dates:
        return {"status": "ok", "curves": [], "curve": curve}
    prev = latest_dates(dates + 1)
    prev_list = prev.get("dates") or []
    curves: list[dict] = []
    for i, d in enumerate(out_dates):
        one = curve_on(d, curve)
        if one.get("status") != "ok":
            continue
        obs = one["observations"]
        # the previous date in the FULL list (out_dates[i+1] when it
        # exists; else the extra one latest_dates(dates+1) answered)
        prev_d = (out_dates[i + 1] if i + 1 < len(out_dates)
                  else (prev_list[i + 1] if i + 1 < len(prev_list)
                        else ""))
        prev_rates: dict[int, float] = {}
        if prev_d:
            prev_curve = curve_on(prev_d, curve)
            if prev_curve.get("status") == "ok":
                prev_rates = {o["vertex_days"]: o["rate"]
                              for o in prev_curve["observations"]}
        for o in obs:
            pv = prev_rates.get(o["vertex_days"])
            o["prev_rate"] = pv
            o["delta_pb"] = (round((o["rate"] - pv) * 100.0, 0)
                             if pv is not None else None)
        curves.append({"ref_date": d, "observations": obs})
    return {"status": "ok", "curve": curve, "curves": curves}

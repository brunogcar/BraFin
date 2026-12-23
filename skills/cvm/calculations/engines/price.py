"""engines/price.py — COTAHIST daily close price engine.

Standalone module: importable by historical skill + future backtest skill.
[1.0.0.33] Delegates to the promoted clean-series engine
(data_sources.b3.cotahist.query_engine) — ONE predicate for every
price read in the tree.

Usage:
    from skills.cvm.calculations.engines.price import price_at, price_series
    p = price_at("PETR4", "2024-06-30")      # → 38.50
    s = price_series("PETR4", "2024-01-01", "2024-12-31")  # → [{date, close}, ...]
"""
# Color scheme: skills/_colors/price.py — 22 ranges (red → green → blue gradient)

from __future__ import annotations

from skills._base import engine_cached  # [v1.8 F7]

# [1.0.0.33] THE PRIVATE SQL IS GONE: both reads delegate to the
# promoted clean-series engine (data_sources.b3.cotahist.query_engine
# — the bdi-2 ladder · the DIR/REC exclusion · the per-session
# highest-volume dedup, ONE predicate for every price read in the
# tree). The skills module keeps the row shape its consumers import
# ({"date", "close"}) and the engine_cached memo.


@engine_cached
def price_at(ticker: str, date: str) -> float | None:
    """Get close price on a specific date (or nearest trading day <= date).

    Args:
        ticker: B3 ticker (PETR4).
        date: YYYY-MM-DD.

    Returns:
        Close price as float, or None if no data.

    [1.0.0.33] THE PROMOTED ENGINE OWNS THE PREDICATE (the 1.0.0.33
    seam audit, P3-1): this twin walked cotahist with the bare
    ``market_type = 10`` filter — no ``bdi_code = 2`` preference, no
    DIR/REC exclusion, no highest-volume-per-session dedup — so the
    DIR/REC stub rows that share the share's own symbol could answer
    a year-end close (the Trajetória Anual) or a yield-at-ex read.
    The at-point read is now the LAST row of the promoted clean
    series (data_sources.b3.cotahist.query_engine.price_series), the
    exact predicate the WebUI's own price reads own.
    """
    try:
        from data_sources.b3.cotahist.query_engine import (
            price_series as _promoted,
        )
        rows = _promoted(ticker.strip().upper(), "", date)
        if rows:
            return float(rows[-1]["close"])
        return None
    except Exception:
        return None


@engine_cached
def price_series(ticker: str, date_from: str, date_to: str) -> list[dict]:
    """Get daily close prices for a date range.

    Args:
        ticker: B3 ticker (PETR4).
        date_from: YYYY-MM-DD.
        date_to: YYYY-MM-DD.

    Returns:
        List of {"date": "YYYY-MM-DD", "close": float} sorted oldest-first.

    [1.0.0.33] DELEGATES TO THE PROMOTED ENGINE (the 1.0.0.33 seam
    audit): the private SQL here predated the 1.0.0.32 promotion and
    never picked up its three fences (bdi-2 preference · DIR/REC
    exclusion · highest-volume-per-session dedup) — a DIR/REC stub or
    an ISIN-variant duplicate session could ride this leg straight
    into the WebUI's Trajetória Anual and yield-at-ex reads. The
    clean series is the ONE home now; this function is the thin
    row-shape adapter (``refdate`` → ``date``) the skills consumers
    (financials · proventos · company · perf) keep importing.
    """
    try:
        from data_sources.b3.cotahist.query_engine import (
            price_series as _promoted,
        )
        rows = _promoted(ticker.strip().upper(), date_from, date_to)
        return [{"date": r["refdate"], "close": float(r["close"])}
                for r in rows]
    except Exception:
        return []


# ── Register with the engine registry ────────────────────────────────────────

from skills.cvm.calculations._registry import EngineSpec, register_engine  # noqa: E402

register_engine(EngineSpec(
    name="price",
    quantity="close",
    at_fn=price_at,
    periods_fn=price_series,
    source="COTAHIST (B3 daily OHLCV, 2010+)",
    category="market",
))

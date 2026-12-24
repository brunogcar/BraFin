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

import sys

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
        date: YYYY-MM-DD ("" = the last clean session on record).

    Returns:
        Close price as float, or None if no data.

    [1.0.0.33] THE PROMOTED ENGINE OWNS THE PREDICATE (the 1.0.0.33
    seam audit, P3-1): this twin walked cotahist with the bare
    ``market_type = 10`` filter — no ``bdi_code = 2`` preference, no
    DIR/REC exclusion, no highest-volume-per-session dedup — so the
    DIR/REC stub rows that share the share's own symbol could answer
    a year-end close (the Trajetória Anual) or a yield-at-ex read.
    [1.0.0.34] THE INDEXED POINT READ (openai's P2-5 + deepseek's
    P2-1 on the 1.0.0.33 reviews): the 1.0.0.33 delegation made this
    the clean SERIES' last row — every distinct date paid a
    full-history read + dedup. ``query_engine.price_at()`` is the
    same predicate as an indexed MAX(refdate)+session-dedup lookup;
    this stays the thin (ticker, date) → float adapter the skills
    consumers import.
    """
    try:
        from data_sources.b3.cotahist.query_engine import (
            price_at as _point,
        )
        row = _point(ticker.strip().upper(), (date or "").strip())
        return float(row["close"]) if row else None
    except Exception as e:      # noqa: BLE001
        # [1.0.0.34] deepseek's P2-2 — the degrade is silent no more:
        # a broken read (import, shape, db) prints ONE line so the
        # empty answer reads as the degrade it is, never as "no
        # prices exist". The caller's contract (None → no data) is
        # unchanged. [1.0.0.35] deepseek's P3 on the 1.0.0.34
        # reviews — the line goes to STDERR now (the repo's own
        # stdout-discipline convention: skills may ride the MCP
        # stdio door, where a stdout print corrupts the protocol;
        # every other skills degrade already prints to stderr).
        print(f"[skills] price_at({ticker}, {date}) degraded: "
              f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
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
    except Exception as e:      # noqa: BLE001
        # [1.0.0.34] deepseek's P2-2 — the degrade is silent no more
        # (a broken read printed nothing: every consumer read "no
        # prices" over a broken db). The [] contract is unchanged.
        # [1.0.0.35] stderr (the stdout-discipline convention — see
        # price_at's own note).
        print(f"[skills] price_series({ticker}, {date_from}.."
              f"{date_to}) degraded: {type(e).__name__}: {e}",
              file=sys.stderr, flush=True)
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

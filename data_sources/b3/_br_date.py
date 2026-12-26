"""data_sources/b3/_br_date.py — [1.0.0.37] THE B3 FAMILY'S ONE
BRASÍLIA CLOCK ANCHOR FOR SQL BOUNDS.

mistral's F3 on the 1.0.0.36 reviews (grep-pinned by all three
frontier reviewers): five SQL sites still read ``date('now')`` INSIDE
SQLite (``data_sources/b3/index/query_engine.py`` ·
``data_sources/b3/cotahist/derivatives_query.py``) — the exact class
the 1.0.0.0 VLMO fix eliminated by binding the Brasília date as a
PARAMETER. ``date('now')`` reads SQLite's own wall clock (UTC), not
the host's, not time-machine's — the +8/+400 shifted-clock CI legs
are structurally BLIND to those bounds, and a UTC server also
disagreed with the BRT session calendar by three hours a day.

The one rule: every B3-family SQL bound computes the Brasília day in
PYTHON and binds it as a parameter. data_sources never imports
webui's clock seam — the FIXED −3 offset (never the host's local
date — a UTC host would flip the day between 21:00-03:00 UTC), the
same arithmetic ``data_sources/quotes/live.py``'s own ``_br_today``
owns (quoted there since 1.0.0.33).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def br_today() -> str:
    """The Brasília CALENDAR DAY as iso text (never raises).

    [1.0.0.41] deepseek P3-3: the except fallback answered the HOST
    day — the one clock rule this module exists to avoid. A
    datetime.now() failure is near-impossible, but the fallback now
    keeps the SAME fixed −3 arithmetic over the local clock instead
    of silently switching timezones (never raises, never lies about
    whose day it is)."""
    try:
        return ((datetime.now(timezone.utc) - timedelta(hours=3))
                .date().isoformat())
    except Exception:
        # the same −3 offset over the local clock — a naive local
        # datetime is at worst minutes off a real tz-aware read, not
        # three hours
        return (datetime.now() - timedelta(hours=3)).date().isoformat()

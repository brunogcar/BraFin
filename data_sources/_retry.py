"""data_sources/_retry.py — [1.0.0.50] THE ONE RETRYABLE PREDICATE.

The 49 round shipped three retry ladders (the CVM ZIP downloader ·
the DDM fetcher base · the B3 dividends listedCompanies fetch) with
THREE different verdict sets — CVM/B3 {403, 429, 500, 502, 503,
504}, DDM {403, 429, 502, 503, 504} (no 500!), and DDM transport
errors failing fast with no retry at all (z.ai's F-3 + openai's P2
on the 49 reviews: "the same family discipline" wasn't). ONE
predicate owns the family now:

  · 403/429 — the rate-limit/WAF class the ladders were born for;
  · EVERY 5xx (500, 501, 505, 520 …) — a portal's bad gateway is
    a portal's bad gateway, whatever the digit pair says.

Every ladder rides the same growing sleep (4s · 10s) and retries
transport errors the same way — a connection reset mid-walk is the
same transient class as a 503 (a PERMANENT transport failure — a
malformed URL — pays the two sleeps before its honest raise: the
rare, annoying, safe direction).
"""
from __future__ import annotations

# [1.0.0.49] the growing sleep the family shared; [1.0.0.50] it
# lives here, next to the predicate that spends it
RETRY_AFTER = (4.0, 10.0)


def retryable_status(status: int) -> bool:
    """403/429 or any 5xx — the one verdict set every portal ladder
    in the data_sources tree agrees on."""
    s = int(status or 0)
    return s in (403, 429) or 500 <= s < 600

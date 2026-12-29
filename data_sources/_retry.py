"""data_sources/_retry.py — [1.0.0.50 → 1.0.0.51] THE ONE RETRYABLE
PREDICATE + THE ONE TRANSPORT POLICY.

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

[1.0.0.51] openai's P2 on the 50 reviews — THE TRANSPORT POLICY IS
EXPLICIT NOW (the three ladders caught three different exception
sets): transient connection/time-out/read errors RETRY; a
DETERMINISTIC request-construction error (a malformed URL, a
missing schema) FAILS FAST on every ladder — ``requests.InvalidURL``
rides ``requests.RequestException`` (the CVM door retried it 4s+10s
before the honest raise), while ``httpx.InvalidURL`` rides plain
``Exception`` (the DDM door already failed fast, by accident of the
class tree). ``is_deterministic_request_error`` answers for BOTH
clients by name, so one policy, both transports.
"""
from __future__ import annotations

# [1.0.0.49] the growing sleep the family shared; [1.0.0.50] it
# lives here, next to the predicate that spends it
RETRY_AFTER = (4.0, 10.0)

# [1.0.0.51] the request-construction errors that never retry (the
# class names answer for both requests and httpx — the MRO walk
# covers the vendors' shared bases without importing either)
_DETERMINISTIC_ERROR_NAMES = frozenset({
    "InvalidURL", "MissingSchema", "URLRequired", "InvalidHeader",
    "UnsupportedProtocol",
})


def retryable_status(status: int) -> bool:
    """403/429 or any 5xx — the one verdict set every portal ladder
    in the data_sources tree agrees on."""
    s = int(status or 0)
    return s in (403, 429) or 500 <= s < 600


def is_deterministic_request_error(exc: BaseException) -> bool:
    """[1.0.0.51] True for a request-construction error (malformed
    URL · missing schema · bad header) — the ladders fail FAST on
    it instead of paying the sleeps. Works for both the requests
    and the httpx class trees (checked by name + MRO, no import)."""
    if not exc:
        return False
    names = {type(exc).__name__}
    names.update(t.__name__ for t in type(exc).__mro__)
    return bool(names & _DETERMINISTIC_ERROR_NAMES)

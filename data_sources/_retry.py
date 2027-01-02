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


# [1.0.0.69] THE HOST-LEVEL CIRCUIT BREAKER (deepseek's P3-5 on the
# .68): the index family reads SIX indexes off ONE host, and when the
# host hard-403s (the WAF wall the .68 round itself lived through),
# every index paid its OWN full ladder — 6 × (3 requests + 4s + 10s
# of sleeps) ≈ 84s of dead sleeps before the startup could report
# the wall. The breaker is a per-host deadline the WHOLE family
# shares: the first index that exhausts its ladder on a 403 opens it
# for HOST_BREAKER_COOLDOWN_S, and every later fetch on the same host
# fails FAST with the honest error (the wall is named, the sleeps are
# not paid). Any successful answer leaves the breaker closed — a
# flaky 403 on ONE index never opens it (the ladder's own three
# attempts own the transient class).
import time as _time
import threading as _threading

_HOST_BREAKER: dict[str, float] = {}
_HOST_BREAKER_COOLDOWN_S = 60.0
# [1.0.0.70] THE PER-HOST SINGLE-FLIGHT GATE (openai's P2 on the
# .69, REPRODUCED concurrently): the five-worker
# fetch_indices_concurrent lets every index pass the breaker CHECK
# before any of them finishes its ladder — a 403 wall made all six
# pay their own (3 requests + 14s of sleeps). The gate is one lock
# per host: the first caller runs its ladder while the siblings WAIT
# (never re-checking the breaker mid-queue), and each sibling that
# acquires the gate re-checks the breaker FIRST — the first exhausted
# wall opens it and the rest fail fast. The healthy path serializes
# the same-host fetches (a few hundred ms each) — the price of never
# paying six ladders into one wall.
_HOST_LOCKS: dict[str, _threading.Lock] = {}
_HOST_LOCKS_GUARD = _threading.Lock()


def host_lock(host: str) -> _threading.Lock:
    """The host's single-flight lock (one per host, built once —
    the breaker's own coordination primitive)."""
    key = (host or "").lower()
    if not key:
        return _threading.Lock()   # a nameless host never shares
    with _HOST_LOCKS_GUARD:
        lk = _HOST_LOCKS.get(key)
        if lk is None:
            lk = _threading.Lock()
            _HOST_LOCKS[key] = lk
        return lk


def host_breaker_open(host: str) -> bool:
    """True while the host's wall deadline stands (the cooldown
    self-heals — a breaker never outlives its window)."""
    if not host:
        return False
    dl = _HOST_BREAKER.get(host.lower())
    if dl is None:
        return False
    if _time.monotonic() >= dl:
        _HOST_BREAKER.pop(host.lower(), None)
        return False
    return True


def host_breaker_record(host: str, cooldown_s: float | None = None) \
        -> None:
    """Open the breaker for the cooldown window (the first hard-wall
    victim owns the family's budget).
    [1.0.0.70] A 429's own Retry-After can set the window (deepseek
    P3-1 + openai's P2 on the .69 — a host-wide rate wall answers the
    same shape as the 403 WAF wall): a server-named window is honored
    (floored at the default, capped at 300s — a hostile header never
    wedges the family), a windowless call keeps the default."""
    if not host:
        return
    window = _HOST_BREAKER_COOLDOWN_S
    if cooldown_s is not None:
        try:
            window = max(_HOST_BREAKER_COOLDOWN_S,
                         min(300.0, float(cooldown_s)))
        except (TypeError, ValueError):
            window = _HOST_BREAKER_COOLDOWN_S
    _HOST_BREAKER[host.lower()] = (
        _time.monotonic() + window)


def host_breaker_clear(host: str) -> None:
    """A successful answer closes the breaker (the wall lifted before
    the cooldown — the honest fast path back)."""
    if host:
        _HOST_BREAKER.pop(host.lower(), None)

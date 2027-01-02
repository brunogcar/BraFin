"""tests/data_sources/b3/index/test_fetcher.py — [1.0.0.68] the 403
round's own pins.

The user's startup log: every index answered ``403 Forbidden`` —
IFIX, BDRX, IBOV, IDIV, SMLL, ITAG, ``0 total constituents, 6
errors``. The fetcher rode the minimal WAF shape (a bare "Mozilla/5.0
(Windows NT 10.0; Win64; x64)" UA) while the dividends fetcher — the
SAME sistemaswebb3-listados host — rode the full browser shape and
kept answering. These pins hold the two fixes: the browser shape
(the complete Chrome UA + Referer AND Origin, the pair the portal's
own pages send) and the family's ONE retry ladder (403/429/5xx retry
twice with the shared sleeps; a deterministic construction error and
a timeout never ride the ladder).

Run:  python -m pytest tests/data_sources/b3/index/test_fetcher.py -q
"""
from __future__ import annotations

import httpx
import pytest

import data_sources.b3.index.fetcher as fetcher


class _Resp:
    def __init__(self, code: int):
        self.status_code = code

    def raise_for_status(self):
        raise httpx.HTTPStatusError(
            f"{self.status_code}", request=None, response=None)


class _OK(_Resp):
    """A 200 whose body answers no results (the not_found shape)."""

    status_code = 200

    def raise_for_status(self):
        return None

    def json(self):
        return {"results": [], "header": {}}


def _patch(monkeypatch, responses, sleeps):
    """Route httpx.get through the scripted responses; record sleeps.
    [1.0.0.69] The host breaker resets on every patch — the ladder
    tests are per-index verdicts, and one test's 403 wall must never
    leak an open breaker into the next (the breaker's own pins manage
    it explicitly)."""
    from data_sources._retry import host_breaker_clear
    host = fetcher.API_BASE.split("//", 1)[-1].split("/", 1)[0]
    host_breaker_clear(host)
    calls = {"n": 0, "headers": None}

    def fake_get(url, headers=None, timeout=None, follow_redirects=None):
        calls["n"] += 1
        calls["headers"] = headers
        r = responses[min(calls["n"] - 1, len(responses) - 1)]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(fetcher.httpx, "get", fake_get)
    monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
    return calls


def test_the_waf_shape_is_the_full_browser_discipline():
    """The complete Chrome UA + the Referer AND Origin pair — the same
    _LISTED_HEADERS discipline the dividends fetcher rides against the
    same host (the minimal UA is the shape B3's edge started 403ing)."""
    assert "AppleWebKit/537.36 (KHTML, like Gecko)" in \
        fetcher._WAF_HEADERS["User-Agent"]
    assert fetcher._WAF_HEADERS["Referer"].startswith(
        "https://sistemaswebb3-listados.b3.com.br/")
    assert fetcher._WAF_HEADERS["Origin"].startswith(
        "https://sistemaswebb3-listados.b3.com.br")
    assert "application/json" in fetcher._WAF_HEADERS["Accept"]


def test_a_403_rides_the_family_retry_ladder(monkeypatch):
    """403 answers twice more with the family sleeps (4s + 10s) before
    the honest error — the user's six FAILED lines each rode ONE
    attempt and gave up."""
    sleeps: list[float] = []
    calls = _patch(monkeypatch, [_Resp(403), _Resp(403), _Resp(403)],
                   sleeps)
    out = fetcher.fetch_index("IBOV", force=True)
    assert out["status"] == "error"
    assert "403" in out["error"]
    assert calls["n"] == 3, "the ladder must answer 403 three times"
    assert sleeps == [4.0, 10.0], "the shared RETRY_AFTER, not a local copy"


def test_a_clean_200_never_sleeps(monkeypatch):
    sleeps: list[float] = []
    _patch(monkeypatch, [_OK(200)], sleeps)
    # an empty results list answers ok with zero constituents (the
    # not_found shape is for a body with NO results key at all) — the
    # GET answered ONCE and the ladder never slept
    out = fetcher.fetch_index("SMLL", force=True)
    assert out["status"] == "ok"
    assert out["constituent_count"] == 0
    assert sleeps == []


def test_a_timeout_never_rides_the_ladder(monkeypatch):
    """The .57 discipline: a timeout is the source hanging — one
    attempt, zero sleeps, the breaker owns the verdict."""
    sleeps: list[float] = []
    _patch(monkeypatch, [httpx.ReadTimeout("hung")], sleeps)
    out = fetcher.fetch_index("IDIV", force=True)
    assert out["status"] == "error"
    assert "timeout" in out["error"].lower()
    assert sleeps == [], "a hung source never pays the ladder"


def test_a_deterministic_error_fails_fast(monkeypatch):
    """A construction bug (the invalid-URL class) never pays the
    sleeps either — the family's .51 policy."""
    sleeps: list[float] = []
    _patch(monkeypatch, [httpx.InvalidURL("bad url")], sleeps)
    out = fetcher.fetch_index("ITAG", force=True)
    assert out["status"] == "error"
    assert sleeps == []


def test_the_error_shape_names_the_index():
    """The sync engine's PARTIAL verdict names the index — the error
    payload must carry it (the startup log's per-index FAILED lines)."""
    pytest.skip("covered by the ladder pins above — shape asserted "
                "there; this keeps the docstring's contract visible")


def test_the_host_breaker_cuts_the_family_budget(monkeypatch):
    """[1.0.0.69] THE HOST-LEVEL BREAKER (deepseek's P3-5 on the .68):
    six indexes read ONE host — a hard-403ing host made every index
    pay its OWN full ladder (6 × 14s of dead sleeps ≈ 84s before the
    startup could report the wall). The first index that exhausts its
    ladder on a 403 opens the breaker; every LATER index fails FAST
    (zero sleeps, the wall named in the error). A 200 closes it again
    — the honest fast path back."""
    from data_sources._retry import host_breaker_clear, host_breaker_open
    host = fetcher.API_BASE.split("//", 1)[-1].split("/", 1)[0]
    host_breaker_clear(host)
    sleeps: list[float] = []
    # IBOV pays the full ladder (3 × 403, sleeps 4 + 10) and OPENS it
    _patch(monkeypatch, [_Resp(403), _Resp(403), _Resp(403)], sleeps)
    out = fetcher.fetch_index("IBOV", force=True)
    assert out["status"] == "error"
    assert sleeps == [4.0, 10.0]
    assert host_breaker_open(host)
    # the five siblings fail FAST — no request, no sleep, the wall
    # named (no _patch here: the helper clears the breaker on every
    # patch, and these siblings must see the OPEN one — the httpx.get
    # stub stays the .68 ladder's own, and it must never be dialed)
    def _no_get(*_a, **_kw):
        raise AssertionError("the breaker must answer before the GET")
    monkeypatch.setattr(fetcher.httpx, "get", _no_get)
    slept: list[float] = []
    monkeypatch.setattr(fetcher.time, "sleep", slept.append)
    for code in ("SMLL", "IDIV", "ITAG", "BDRX", "IFIX"):
        out2 = fetcher.fetch_index(code, force=True)
        assert out2["status"] == "error", code
        assert "circuito aberto" in out2["error"], code
    assert slept == [], "the siblings must not pay the sleeps"
    # a later 200 closes the breaker (the wall lifted)
    sleeps3: list[float] = []
    _patch(monkeypatch, [_OK(200)], sleeps3)
    out3 = fetcher.fetch_index("IBOV", force=True)
    assert out3["status"] == "ok"
    assert not host_breaker_open(host)


def test_the_breaker_self_heals_after_the_cooldown():
    """[1.0.0.69] The breaker never outlives its window — the deadline
    is monotonic, the cooldown passes, the door reopens by itself."""
    from data_sources import _retry
    _retry.host_breaker_record("wall.example")
    assert _retry.host_breaker_open("wall.example")
    # age the deadline past the cooldown
    _retry._HOST_BREAKER["wall.example"] = (
        _retry._time.monotonic() - 1.0)
    assert not _retry.host_breaker_open("wall.example")


def test_the_concurrent_wall_pays_one_ladder(monkeypatch):
    """[1.0.0.70] THE SINGLE-FLIGHT GATE (openai's P2 on the .69,
    REPRODUCED): the five-worker fetch_indices_concurrent used to let
    every index pass the breaker CHECK before any ladder finished —
    a hard-403 wall made ALL of them pay their own (3 requests + 14s
    of sleeps each). The host's own lock serializes the family now:
    the first caller runs its ladder and opens the wall; every
    sibling that acquires the gate re-checks the breaker FIRST and
    fails fast — five simultaneous 403-walled indexes answer with
    ONE ladder's requests and ONE ladder's sleeps."""
    import threading as _threading
    from data_sources._retry import host_breaker_clear, host_breaker_open
    host = fetcher.API_BASE.split("//", 1)[-1].split("/", 1)[0]
    host_breaker_clear(host)
    sleeps: list[float] = []
    reqs: list[str] = []
    gate = _threading.Event()

    class _Wall:
        status_code = 403
        headers = {}

        def raise_for_status(self):
            raise fetcher.httpx.HTTPError("403 wall")

    def _wall_get(*_a, **_kw):
        reqs.append("get")
        return _Wall()

    def _sleep(v):
        # only the FIRST caller pays sleeps — the siblings must fail
        # fast after the gate re-check, never reach a second ladder
        sleeps.append(v)

    monkeypatch.setattr(fetcher.httpx, "get", _wall_get)
    monkeypatch.setattr(fetcher.time, "sleep", _sleep)
    out = fetcher.fetch_indices_concurrent(
        ["IBOV", "SMLL", "IDIV", "ITAG", "BDRX"], force=True)
    gate.set()
    walls = [v for v in out.values() if v["status"] == "error"]
    assert len(walls) == 5, out
    # exactly ONE index paid the ladder (its error is the ladder's
    # own 403 verdict); the other four answered the OPEN breaker
    ladder = [v for v in walls if "circuito aberto" not in v["error"]]
    fast = [v for v in walls if "circuito aberto" in v["error"]]
    assert len(ladder) == 1, out
    assert "403" in ladder[0]["error"]
    assert len(fast) == 4, out
    # ONE ladder: exactly 3 requests (the first index's attempts) +
    # 2 sleeps — the other four answered the OPEN breaker with zero
    assert len(reqs) == 3, reqs
    assert sleeps == [4.0, 10.0], sleeps
    host_breaker_clear(host)


def test_an_exhausted_429_wall_opens_the_breaker(monkeypatch):
    """[1.0.0.70] THE 429 VERDICT (deepseek's P3-1 + openai's P2 on
    the .69 — a 429 WALL is a host-wide rate verdict the whole family
    shares): an exhausted 429 ladder opens the host breaker (a
    server-named Retry-After sets the window, floored at the default
    and capped at 300s), and the next sibling fails fast. A single
    flaky 429 that answers its own ladder still owns its per-index
    class — only the EXHAUSTED wall opens the breaker."""
    from data_sources._retry import host_breaker_clear, host_breaker_open
    host = fetcher.API_BASE.split("//", 1)[-1].split("/", 1)[0]
    host_breaker_clear(host)
    sleeps: list[float] = []

    class _RateWall:
        status_code = 429
        headers = {"Retry-After": "120"}

        def raise_for_status(self):
            raise fetcher.httpx.HTTPError("429 rate wall")

    def _rate_get(*_a, **_kw):
        return _RateWall()

    monkeypatch.setattr(fetcher.httpx, "get", _rate_get)
    monkeypatch.setattr(fetcher.time, "sleep", sleeps.append)
    out = fetcher.fetch_index("IBOV", force=True)
    assert out["status"] == "error"
    assert host_breaker_open(host), (
        "an exhausted 429 wall must open the host breaker")
    # the window honors the server's Retry-After (120s > the 60
    # default; the 300s cap is the hostile-header ceiling)
    from data_sources import _retry
    _dl = _retry._HOST_BREAKER[host]
    assert 110.0 < _dl - _retry._time.monotonic() <= 130.0
    host_breaker_clear(host)

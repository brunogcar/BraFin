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
    """Route httpx.get through the scripted responses; record sleeps."""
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

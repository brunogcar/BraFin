"""data_sources/b3/index/fetcher.py -- HTTP fetcher for B3 indexProxy API.

Handles:
  - Base64 URL construction (payload encoded in URL path)
  - Anti-WAF headers (User-Agent + Referer)
  - Thread-safe concurrency (Semaphore(5))
  - In-memory cache (1h TTL - indices update quarterly)

NO local database writes. sync_engine.py stores.
"""
from __future__ import annotations

import base64
import json
import sys
import threading
import time
from datetime import datetime, timezone

import httpx

from data_sources.b3.index.catalog import API_BASE

_CACHE_TTL = 3600  # 1 hour (indices update quarterly)
_MAX_CONCURRENT = 5

_cache: dict[str, tuple[object, float]] = {}
_cache_lock = threading.Lock()
_concurrency_semaphore = threading.Semaphore(_MAX_CONCURRENT)

from data_sources._retry import (
    RETRY_AFTER,
    host_breaker_clear,
    host_breaker_open,
    host_breaker_record,
    host_lock,
    is_deterministic_request_error,
    retryable_status,
)

# [1.0.0.68] THE 403 ROUND — the minimal WAF shape ("Mozilla/5.0
# (Windows NT 10.0; Win64; x64)" + a bare Accept) rode this fetcher
# since the start, and B3's edge tightened: every index answered
# 403 Forbidden on the user's own box (the startup log's six FAILED
# lines — IBOV, SMLL, BDRX, IFIX, IDIV, ITAG, zero constituents).
# The dividends fetcher hits the SAME sistemaswebb3-listados host with
# the full browser shape (`_LISTED_HEADERS`) and kept answering, so
# the index fetcher joins that discipline: the complete Chrome UA
# string, the JSON accept, pt-BR language, Referer AND Origin (the
# cross-origin pair the portal's own pages send). The GET also rides
# the family's ONE retry ladder now (data_sources/_retry.py — 403/
# 429/5xx retry twice with the shared sleeps, a deterministic
# construction error fails fast, and a TIMEOUT never rides the ladder
# per the .57 discipline — the breaker owns a hung source).
_WAF_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://sistemaswebb3-listados.b3.com.br/",
    "Origin": "https://sistemaswebb3-listados.b3.com.br",
}


def _progress(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_date(dmy: str) -> str:
    """Convert MM/DD/YY -> YYYY-MM-DD (B3 returns dates as MM/DD/YY)."""
    if not dmy:
        return ""
    try:
        parts = dmy.split("/")
        if len(parts) == 3:
            mo, dy, yr = parts
            if len(yr) == 2:
                yr = "20" + yr
            return f"{yr}-{mo.zfill(2)}-{dy.zfill(2)}"
    except Exception:
        pass
    return ""


def _parse_int(raw) -> int | None:
    """Parse B3 theoricalQty (comma-separated thousands) -> int."""
    if raw is None or raw == "":
        return None
    try:
        return int(str(raw).replace(",", ""))
    except (ValueError, TypeError):
        return None


def _parse_float(raw) -> float | None:
    """Parse B3 participation (dot decimal) -> float."""
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw))
    except (ValueError, TypeError):
        return None


def fetch_index(index_code: str, force: bool = False) -> dict:
    """Fetch current index composition from B3 indexProxy.

    Args:
        index_code: B3 index code (IBOV, SMLL, BDRX, IFIX, IDIV).
        force: Bypass cache.

    Returns:
        {"status": "ok", "index": <code>, "ref_date": "YYYY-MM-DD",
         "constituents": [{ticker, company_name, type, theorical_qty, participation}, ...]}
    """
    cache_key = f"index:{index_code}"

    with _cache_lock:
        if not force and cache_key in _cache:
            data, ts = _cache[cache_key]
            if time.time() - ts < _CACHE_TTL:
                return data

    payload = json.dumps({
        "language": "en-us",
        "pageNumber": 1,
        "pageSize": 200,
        "index": index_code,
        "segment": "1",
    })
    b64 = base64.b64encode(payload.encode()).decode()
    url = f"{API_BASE}/{b64}"

    _progress(f"[b3.index] Fetching {index_code}")

    # [1.0.0.69] THE HOST-LEVEL BREAKER (deepseek's P3-5 on the .68):
    # six indexes × one host — when the host hard-403s, the first
    # index that exhausts its ladder opens the breaker and every
    # LATER index fails fast (6 × 14s of dead sleeps → ~14s total:
    # the startup reports the wall in one ladder's time, not six).
    # [1.0.0.70] THE SINGLE-FLIGHT GATE (openai's P2 on the .69,
    # REPRODUCED): the five-worker concurrent path let every index
    # pass the check before any ladder finished — a wall made ALL SIX
    # pay. The host's own lock serializes the family: the first runs
    # its ladder, each sibling re-checks the breaker AFTER acquiring
    # the gate, and the first exhausted wall fast-fails the rest.
    _host = API_BASE.split("//", 1)[-1].split("/", 1)[0]
    _open_error = lambda: {  # noqa: E731 — the one shape, two doors
        "status": "error", "index": index_code,
        "error": (f"b3.index: {_host} em circuito aberto — "
                  "403/429 persistente no host (o breaker fecha "
                  "sozinho em ~60s; a primeira falha já foi "
                  "reportada)")}
    if host_breaker_open(_host):
        return _open_error()

    with host_lock(_host), _concurrency_semaphore:
        # the SECOND check owns the concurrent class: the first
        # sibling's ladder opened the wall while THIS one waited on
        # the gate — fail fast, pay nothing
        if host_breaker_open(_host):
            return _open_error()
        resp = None
        last_err: Exception | None = None
        for attempt in range(len(RETRY_AFTER) + 1):
            if attempt:
                time.sleep(RETRY_AFTER[attempt - 1])
            try:
                resp = httpx.get(url, headers=_WAF_HEADERS, timeout=30,
                                  follow_redirects=True)
            except httpx.TimeoutException:
                # a timeout never rides the ladder (the .57 discipline:
                # the source hung — the caller's error shape owns it)
                return {"status": "error", "index": index_code,
                        "error": (f"b3.index: timeout after "
                                  f"{30}s on {index_code}")}
            except httpx.HTTPError as e:      # transport — one more listen
                if is_deterministic_request_error(e):
                    return {"status": "error", "index": index_code,
                            "error": f"b3.index: {e}"}
                last_err = e
                continue
            except Exception as e:            # construction bugs fail fast
                return {"status": "error", "index": index_code,
                        "error": f"b3.index: {e}"}
            if not retryable_status(resp.status_code):
                break
        if resp is None:
            _e = (f"b3.index: {last_err}" if last_err else
                  "b3.index: no response")
            return {"status": "error", "index": index_code, "error": _e}
        # [1.0.0.69] THE BREAKER'S OWN VERDICTS: a success closes it
        # (the wall lifted); an exhausted 403 ladder opens it — the
        # family's NEXT index skips the sleeps.
        # [1.0.0.70] AN EXHAUSTED 429 JOINS (deepseek P3-1 + openai's
        # P2 on the .69 — a 429 WALL is a host-wide rate verdict the
        # whole family shares, the same shape as the WAF wall; a
        # flaky one-index 429 still answers its own ladder, and a
        # server-named Retry-After sets the window (floored at the
        # default, capped at 300s — a hostile header never wedges
        # the family)). 5xx never opens it (the per-index portal
        # class the ladder owns).
        if resp.status_code == 200:
            host_breaker_clear(_host)
        elif resp.status_code == 403:
            host_breaker_record(_host)
        elif resp.status_code == 429:
            _ra = None
            try:
                _ra = float(str(resp.headers.get("Retry-After")
                                or "").strip())
            except (TypeError, ValueError):
                _ra = None
            host_breaker_record(_host, cooldown_s=_ra)
        try:
            resp.raise_for_status()
        except httpx.HTTPError as e:
            return {"status": "error", "index": index_code, "error": f"b3.index: {e}"}

    try:
        data = resp.json()
    except ValueError as e:
        return {"status": "error", "index": index_code, "error": f"b3.index: invalid JSON - {e}"}

    if not isinstance(data, dict) or "results" not in data:
        return {"status": "not_found", "index": index_code,
                "error": f"No data for index {index_code}"}

    ref_date = _normalize_date(data.get("header", {}).get("date", ""))
    results = data.get("results", [])

    constituents = []
    for r in results:
        ticker = (r.get("cod") or "").strip()
        if not ticker or ticker == "Redutor":
            continue
        constituents.append({
            "ticker": ticker,
            "company_name": (r.get("asset") or "").strip(),
            # [v1.1] B3 pads the spec ("ON      NM") — collapse the
            # internal whitespace at fetch time so stored rows are clean.
            "type": " ".join((r.get("type") or "").split()),
            "theorical_qty": _parse_int(r.get("theoricalQty")),
            "participation": _parse_float(r.get("part")),
        })

    # Rank by participation (descending)
    constituents.sort(key=lambda c: c.get("participation") or 0, reverse=True)
    for i, c in enumerate(constituents, 1):
        c["rank"] = i

    result = {
        "status": "ok",
        "index": index_code,
        "ref_date": ref_date,
        "constituent_count": len(constituents),
        "constituents": constituents,
        "synced_at": _now_iso(),
    }

    with _cache_lock:
        _cache[cache_key] = (result, time.time())

    return result


def fetch_indices_concurrent(index_codes: list[str],
                             force: bool = False) -> dict[str, dict]:
    """Fetch multiple indices concurrently (up to 5 at a time)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=_MAX_CONCURRENT) as executor:
        future_to_code = {
            executor.submit(fetch_index, code, force): code
            for code in index_codes
        }
        for future in as_completed(future_to_code):
            code = future_to_code[future]
            try:
                results[code] = future.result()
            except Exception as e:
                results[code] = {"status": "error", "index": code, "error": str(e)}
    return results


def clear_cache():
    with _cache_lock:
        _cache.clear()

"""data_sources/cvm/_download.py — [1.0.0.49] THE ONE CVM ZIP DOWNLOADER.

The user's own report ("start sync — some dont update at startup, i
have to manually sync") named the pattern the boot pass owns: eight
CVM engines fire at once, each through its OWN private ``_download_zip``
copy of a bare ``requests.get`` — no browser headers, no retry — and
dados.cvm.gov.br's CDN rate-limits the burst (the boot's ipe answered
``403 Forbidden`` while its seven CVM siblings landed fine; a manual
per-source click worked minutes later because it is ONE request).

THE ONE DOOR every CVM engine now rides:

  · BROWSER-SHAPE HEADERS — the same class of header set the DDM
    fetchers proved passes tightened WAFs (a real UA + Accept +
    Accept-Language; the bare python-requests UA is its own bot
    tell);
  · THE RETRY LADDER — a 403/429/5xx or a transport error retries
    twice with a growing sleep (4s · 10s): a transient rate-limit
    verdict recovers INSIDE the same sync instead of failing the
    source for the day (the "i have to manually sync" state);
  · THE HONEST ERROR — a verdict that survives the ladder raises the
    last status error naming the attempts.

The helper is one function on purpose: a future knob (proxy, etag
cache) lands here once, not eight times.
"""
from __future__ import annotations

import sys
import time

import requests

from data_sources._retry import (
    RETRY_AFTER, is_deterministic_request_error, retryable_status,
)

# The browser-shape header set — a real Chrome navigation, minus the
# encoding negotiation requests handles itself. Mirrors the DDM
# BROWSER_HEADERS discipline (ddm/_base/fetcher_base.py): the site's
# CDN has answered the bare python-requests UA with 403s since the
# 1.0.0.38 DDM round, and CVM's own CDN joined the club.
CVM_BROWSER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
    "Accept": ("text/html,application/xhtml+xml,application/xml;q=0.9,"
               "*/*;q=0.8"),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive",
}

# [1.0.0.49] the retry ladder — 403/429/5xx and transport errors
# retry twice with a growing sleep before the honest raise.
# [1.0.0.50] the verdict set is the ONE family predicate now
# (data_sources/_retry.py) — 403/429 + every 5xx (z.ai's F-3 on
# the 49 reviews: 501/505/520 were a portal's bad gateway too).
# [1.0.0.51] openai's P2 on the 50 reviews — TWO MORE FAMILY RULES:
#   · THE CONNECT/READ SPLIT — the old single 120s covered BOTH
#     phases, so one dead-listener URL burned 120s of the CONNECT
#     phase alone before the read phase even started (3 attempts:
#     374s inside the boot's CVM chain — the head-of-line shape);
#     a refused/blocked connection now fails in 30s instead.
#   · THE STREAMED RESPONSE CLOSE — the retry-continue path slept
#     and re-looped WITHOUT closing the 403/5xx body (stream=True
#     had not consumed it — the socket sat pinned to the pool
#     until GC); every retry response is closed now, and the
#     final non-2xx raise closes before raising.
_RETRY_AFTER = RETRY_AFTER
_RETRY_CONNECT_S = 30.0
_RETRY_READ_S = 120.0


def download_zip(url: str, timeout: int = 120,
                 log_prefix: str = "cvm") -> bytes:
    """Download a ZIP file from CVM with browser headers + retries.

    Returns the raw bytes, or raises ``requests.HTTPError`` /
    ``requests.RequestException`` (the same exception classes the
    engines' callers already catch — the per-engine ``_download_zip``
    contract is unchanged, only the transport underneath moved).
    """
    attempts = 0
    while True:
        resp = None
        try:
            # [1.0.0.52] deepseek's P3 on 51 — the read timeout honors
            # an EXPLICIT smaller ask: the 51 shape forced every read
            # to the 120s floor (``max(timeout, _RETRY_READ_S)``), so a
            # future caller passing timeout=15 silently waited 120s per
            # attempt ×3. An explicit positive value rides as given
            # (the default timeout=120 keeps the 51 behavior); the
            # floor only fills an unset/zero ask.
            resp = requests.get(
                url, timeout=(_RETRY_CONNECT_S,
                              timeout if timeout and timeout > 0
                              else _RETRY_READ_S),
                stream=True, headers=CVM_BROWSER_HEADERS)
            status = int(getattr(resp, "status_code", 0) or 0)
            if retryable_status(status) and attempts < len(_RETRY_AFTER):
                wait = _RETRY_AFTER[attempts]
                attempts += 1
                print(f"[{_log_tag(log_prefix)}] HTTP {status} em {url} — "
                      f"rate-limit provável, aguardando {wait:g}s "
                      f"(tentativa {attempts + 1} de "
                      f"{len(_RETRY_AFTER) + 1}) e repetindo",
                      file=sys.stderr, flush=True)
                # [1.0.0.51] the body never rode the retry loop
                # unconsumed (stream=True + continue = the socket
                # pinned to the pool until GC)
                try:
                    resp.close()
                except Exception:
                    pass
                time.sleep(wait)
                continue
            if status == 200 or (200 <= status < 300):
                try:
                    return resp.content
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
            try:
                resp.raise_for_status()
                return resp.content
            finally:
                try:
                    resp.close()
                except Exception:
                    pass
        except requests.RequestException as e:
            # [1.0.0.51] the deterministic tail FAILS FAST (openai's
            # P2 on the 50 reviews): a malformed URL is a
            # request-construction bug, not a transient — the 50
            # shape paid 4s + 10s on it before the honest raise
            # (requests.InvalidURL rides RequestException).
            if is_deterministic_request_error(e):
                raise
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            status = int(getattr(getattr(e, "response", None),
                                 "status_code", 0) or 0)
            retryable = retryable_status(status) or status == 0
            if retryable and attempts < len(_RETRY_AFTER):
                wait = _RETRY_AFTER[attempts]
                attempts += 1
                print(f"[{_log_tag(log_prefix)}] {type(e).__name__} em "
                      f"{url} — aguardando {wait:g}s (tentativa "
                      f"{attempts + 1} de {len(_RETRY_AFTER) + 1}) e "
                      f"repetindo", file=sys.stderr, flush=True)
                time.sleep(wait)
                continue
            raise


def _log_tag(prefix: str) -> str:
    """The honest log tag — the engine's own [dfp]/[itr]/[ipe] shape."""
    tag = (prefix or "cvm").strip()
    if not tag.startswith("["):
        tag = f"[{tag}]"
    return tag

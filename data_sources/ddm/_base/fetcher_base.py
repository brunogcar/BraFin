"""data_sources/ddm/_base/fetcher_base.py -- Shared HTTP fetcher infrastructure.

Common building blocks for all 7 DDM fetchers:

  - Three header constants:
      * CLOUDFRONT_HEADERS  -- full Chrome 127 set including
                               Accept-Encoding and the Sec-Fetch-*/
                               Sec-CH-UA family (focus's variant).
      * BROWSER_HEADERS     -- the SAME Chrome set minus
                               Accept-Encoding (httpx negotiates
                               compression itself; a hand-set
                               Accept-Encoding only risks a body we
                               cannot decode). [1.0.0.38] moved the
                               five /indices/* riders here when the
                               WAF went site-wide;
                               [1.0.0.39] widened it to the full
                               Chrome shape — every DDM fetcher rides
                               one of the two now.
      * BOT_HEADERS         -- the RETIRED bare 2-header set
                               (kept only for the pins that assert
                               its retired shape — nobody sends it;
                               the site-wide CloudFront WAF answers
                               it with 403s, see the [1.0.0.38]
                               note above BOT_HEADERS below).
  - BaseDDMFetcher class with the shared HTTP scaffold:
      * _CACHE_TTL = 300 (5 min).
      * _cache / _cache_lock / _concurrency_semaphore (per-subclass via
        __init_subclass__ so each source keeps its own cache namespace
        and its own Semaphore(5) -- preserves the pre-extraction behavior
        where each source could have 5 in-flight requests at once).
      * fetch_page(url, cache_key, headers, slug=None, force=False) classmethod
        implementing the cache-lookup + httpx.get + cache-write pattern.
      * clear_cache() classmethod.
      * _progress / _now_iso / _today_date helpers.

[v2] W4 fix: _today_date() now uses UTC (was local time) for consistency
with _now_iso(). Both are now UTC-based.
[v2] I9 fix: _progress() now uses stdlib logging instead of stderr print.
[v2] I10 fix: Added 0.3s sleep after each fetch for rate limiting.

[Phase 3, Commit 1] Extracted from the 7 fetcher.py files.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

import httpx

# [1.0.0.11] THE h2 TRANSPORT — a real Chrome speaks HTTP/2 to
# CloudFront; the old plain httpx.get spoke HTTP/1.1, the single
# loudest bot tell a WAF can fingerprint (the user's own report: the
# same machine, the same URL, one install answered the REAL page
# while the fresh one got the challenge consistently — the old
# tree's request answered h2). The shared per-source Client rides
# http2=True when the h2 package is available and falls back to the
# plain transport when it is not; its cookie jar PERSISTS across the
# requests (a clearance cookie a challenged answer hands back rides
# the next one).
try:
    import h2  # noqa: F401 — the h2 extra enables httpx's http2=True
    _H2_AVAILABLE = True
except ImportError:  # pragma: no cover — the requirements carry h2
    _H2_AVAILABLE = False

# [1.0.0.12] THE brotli PROBE — the ddm-focus outage root cause (the
# user's own paste: a 200 answer whose "html" was 63,954 chars of
# BINARY garbage): CLOUDFRONT_HEADERS advertised "gzip, deflate, br",
# CloudFront answered Content-Encoding: br, and httpx WITHOUT the
# brotli package has no br decoder — resp.text handed the compressed
# bytes through undecoded, the parser answered 0 rows and the source
# failed with a "layout mudou?" error over what was a DECODE miss
# (live-verified 2026-12-18: the same fetch with "gzip, deflate"
# answers gzip + 261,939 chars + 48 rows; with br advertised AND
# brotli importable, br decodes fine). The header now NEVER advertises
# a codec this process cannot decode: brotli present → the full
# Chrome fingerprint; absent → gzip + deflate (httpx always decodes
# those two). requirements.txt carries brotli so a proper install
# keeps the real-browser shape.
try:
    import brotli  # noqa: F401 — the brotli decoder for httpx's br
    _BROTLI_AVAILABLE = True
except ImportError:
    # [1.0.0.13] z.ai's 1.0.0.12 P3-5 — httpx also accepts brotlicffi
    # as its br decoder (httpx._decoders tries brotli, then
    # brotlicffi); an environment with ONLY brotlicffi decodes br
    # fine, but the old probe refused to advertise it (gzip+deflate —
    # a conservative miss, never a break; the half-line fix).
    try:
        import brotlicffi as brotli  # noqa: F401
        _BROTLI_AVAILABLE = True
    except ImportError:
        _BROTLI_AVAILABLE = False


# [I9] Set up a per-source logger. Each subclass gets its own logger via
# SOURCE_NAME (e.g. "ddm.focus"). Falls back to "ddm" if SOURCE_NAME is empty.
_logger = logging.getLogger("ddm")
if not _logger.handlers:
    # Add a stderr handler if none exists (prevents "No handlers found" warning).
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(name)s] %(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)


# ────────────────────────────────────────────────────────────────────────────
# Header constants
# ────────────────────────────────────────────────────────────────────────────

# Full Chrome 127 header set (focus variant). CloudFront's WAF on the
# /boletim-focus endpoint rejects bare or identifying bot UAs, so we send
# the complete set of browser headers (including Accept-Encoding) to look
# like a real browser.
# [1.0.0.12] THE ENCODING NEVER LIES — Accept-Encoding advertises only
# the codecs THIS process can decode (the brotli probe above): "br"
# rides along only when the brotli package answers (a real Chrome
# sends "gzip, deflate, br" — and so do we, once the decoder exists);
# without it the header names gzip + deflate only, so the CDN's
# content negotiation can never hand us bytes we would pass through
# undecoded (the ddm-focus outage's exact shape).
CLOUDFRONT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/127.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,image/apng,*/*;q=0.8,"
        "application/signed-exchange;v=b3;q=0.7"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": ("gzip, deflate, br" if _BROTLI_AVAILABLE
                        else "gzip, deflate"),
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
    "sec-ch-ua": ('"Not/A)Brand";v="8", "Chromium";v="127", '
                   '"Google Chrome";v="127"'),
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Connection": "keep-alive",
}
# [1.0.0.11] THE Sec-Fetch FAMILY — a real Chrome ALWAYS sends the
# Sec-Fetch-* + Sec-CH-UA headers on a top-level navigation; their
# absence is its own bot tell (the WAF scored the old leaner set fine
# for years — the user's fresh-install report is the WAF tightening:
# the same machine got the challenge on every request).

# Chrome 127 set WITHOUT Accept-Encoding (the fluxo/indices variant).
# The /fluxo endpoint is also CloudFront-protected but accepts this
# slightly leaner header set. Avoiding Accept-Encoding skips the
# gzip/br decode path, which keeps the response handling identical
# to the bare-UA fetchers.
#
# [1.0.0.39] THE Sec-Fetch FAMILY RIDES HERE TOO — the [1.0.0.38]
# move put the five /indices/* riders (acoes · dividends · inflation
# · juros · poupanca) on this lean set (UA + Accept +
# Accept-Language + Connection + Upgrade only), and the user's own
# machine proved that shape passes the WAF — but a real Chrome
# ALWAYS sends the Sec-Fetch-* + Sec-CH-UA headers on a top-level
# navigation, and their absence is its own bot tell (the same tell
# [1.0.0.11] closed on CLOUDFRONT_HEADERS when the WAF tightened the
# first time). The set now carries the full Chrome shape minus the
# encoding negotiation: everything CLOUDFRONT_HEADERS sends except
# Accept-Encoding.
BROWSER_HEADERS = {k: v for k, v in CLOUDFRONT_HEADERS.items()
                   if k != "Accept-Encoding"}

# [1.0.0.38] THE BOT VARIANT IS RETIRED — the user's own machine report
# settled it: the same CloudFront that still serves /boletim-focus (full
# Chrome set) and /fluxo (BROWSER_HEADERS) started answering the bare
# "ddm-fetcher/1.0" UA on /indices/* with 403s (ddm-inflation, ddm-juros
# and ddm-poupanca all failed their fetches while focus/fluxo downloaded
# fine — the WAF now guards the whole site, not two endpoints). The five
# remaining BOT_HEADERS riders (acoes · dividends · inflation · juros ·
# poupanca) moved to BROWSER_HEADERS, the lean Chrome set /fluxo proves
# passes. The constant stays for the pins that assert the retired shape.
BOT_HEADERS = {
    "Accept": "text/html,application/xhtml+xml",
    "User-Agent": "Mozilla/5.0 (compatible; ddm-fetcher/1.0)",
}


# ────────────────────────────────────────────────────────────────────────────
# BaseDDMFetcher
# ────────────────────────────────────────────────────────────────────────────

class BaseDDMFetcher:
    """Base class for DDM HTTP fetchers.

    Subclasses set:
        SOURCE_NAME: str  -- e.g. "inflation" (used in log prefix
                             "[ddm.inflation]" and error message
                             "ddm.inflation: {e}").

    Provides:
        fetch_page(url, cache_key, headers, slug=None, force=False)
            -- the cache-lookup + httpx.get + cache-write pattern that's
               identical across all 7 fetchers. When `slug` is provided
               (multi-page sources), the result dict includes a "slug" key
               and the error dict includes a "slug" key. When `slug` is
               None (single-page sources), neither dict has a "slug" key.
        clear_cache()
        _progress(msg), _now_iso(), _today_date()

    Subclass instantiation:
        __init_subclass__ gives each subclass its OWN _cache dict, _cache_lock,
        and _concurrency_semaphore (Semaphore(5)). This preserves the
        pre-extraction behavior where each source had independent cache
        state and its own 5-concurrent-request cap.
    """

    SOURCE_NAME: str = ""
    _CACHE_TTL: int = 300

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # Each subclass gets its own cache + lock + semaphore so source
        # caches don't share state and each source can have 5 in-flight
        # requests (matching the pre-extraction behavior).
        cls._cache: dict[str, tuple[object, float]] = {}
        cls._cache_lock = threading.Lock()
        cls._concurrency_semaphore = threading.Semaphore(5)
        # [I9] Per-subclass logger.
        cls._logger = logging.getLogger(f"ddm.{cls.SOURCE_NAME}") if cls.SOURCE_NAME else _logger
        # [1.0.0.11] THE SHARED h2 CLIENT — one persistent Client per
        # source (cookies ride it; http2 negotiated when h2 is
        # available). Lazily built under the lock.
        cls._http_client: "httpx.Client | None" = None
        cls._http_client_lock = threading.Lock()

    @classmethod
    def _client(cls) -> "httpx.Client":
        """[1.0.0.11] The per-source persistent Client (h2 when the h2
        package answers; the cookie jar persists across requests — a
        clearance cookie the WAF hands back rides the retry)."""
        with cls._http_client_lock:
            if (cls._http_client is None
                    or getattr(cls._http_client, "is_closed", False)):
                try:
                    cls._http_client = httpx.Client(
                        http2=_H2_AVAILABLE, follow_redirects=True,
                        timeout=30)
                except Exception:
                    cls._http_client = httpx.Client(
                        follow_redirects=True, timeout=30)
            return cls._http_client

    @classmethod
    def _progress(cls, msg: str) -> None:
        """[I9] Log via stdlib logging instead of stderr print."""
        cls._logger.info(msg)

    @classmethod
    def _now_iso(cls) -> str:
        return datetime.now(timezone.utc).isoformat()

    @classmethod
    def _today_date(cls) -> str:
        """[W4] Return today's date as YYYY-MM-DD (UTC).

        Previously used local time, which was inconsistent with _now_iso()
        (UTC). At 23:30 BRT (02:30 UTC), this created a ref_date vs
        synced_at mismatch. Now both use UTC.
        """
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @classmethod
    def fetch_page(
        cls,
        url: str,
        cache_key: str,
        headers: dict,
        slug: str | None = None,
        force: bool = False,
    ) -> dict:
        """Fetch a DDM HTML page with 5-min cache + concurrency cap.

        Args:
            url:        Full URL to fetch.
            cache_key:  Cache key (e.g. "page:acoes" or f"page:{slug}").
            headers:    Headers dict (one of CLOUDFRONT_HEADERS /
                        BROWSER_HEADERS / BOT_HEADERS, or a custom dict).
            slug:       Optional slug (multi-page sources). When provided,
                        the result dict includes a "slug" key.
            force:      Bypass cache.

        Returns:
            {"status": "ok", "html": <str>, "synced_at": <iso>}
            -- single-page (slug=None)
            {"status": "ok", "slug": <str>, "html": <str>, "synced_at": <iso>}
            -- multi-page (slug=<str>)
            {"status": "error", "error": "ddm.<src>: {e}"}
            -- single-page error
            {"status": "error", "slug": <str>, "error": "ddm.<src>: {e}"}
            -- multi-page error

        [I10] Added 0.3s sleep after each fetch for rate limiting (politeness
        to dadosdemercado.com.br).
        """
        with cls._cache_lock:
            if not force and cache_key in cls._cache:
                data, ts = cls._cache[cache_key]
                if time.time() - ts < cls._CACHE_TTL:
                    return data

        src = cls.SOURCE_NAME
        log_prefix = f"[ddm.{src}]"
        if slug:
            log_prefix = f"{log_prefix} Fetching index page {slug} ({url})"
        else:
            log_prefix = f"{log_prefix} Fetching {src} page ({url})"
        cls._progress(log_prefix)

        # [1.0.0.49] THE 403/429 BACKOFF LADDER (the user's own report:
        # "some dont update at startup, i have to manually sync" — the
        # boot pass fired all eight ddm sources CONCURRENTLY and the
        # WAF rate-limited the burst: the first members to land synced
        # fine, the rest answered 403 and stayed desatualizado until a
        # manual click). A retryable status is now retried twice with
        # a growing sleep (4s · 10s) — a transient rate-limit verdict
        # recovers inside the SAME sync instead of failing the source
        # for the day. A verdict that survives both retries still
        # fails honestly (the error names the attempts).
        # [1.0.0.50] THE ONE FAMILY PREDICATE (z.ai's F-3 + openai's
        # P2 on the 49 reviews): the DDM set was {403,429,502,503,
        # 504} — NO 500, and transport errors failed FAST with no
        # retry at all — while the CVM/B3 ladders retried both.
        # 403/429 + every 5xx + transport errors now ride the same
        # ladder the whole data_sources tree owns
        # (data_sources/_retry.py).
        from data_sources._retry import RETRY_AFTER as _LADDER_AFTER
        from data_sources._retry import retryable_status
        _RETRY_AFTER = _LADDER_AFTER
        attempts = 0
        with cls._concurrency_semaphore:
            resp = None
            while True:
                try:
                    # [1.0.0.11] the persistent h2 CLIENT rides the fetch
                    # (HTTP/2 like a real Chrome; cookies persist across
                    # the retries); the result carries the negotiated HTTP
                    # version so the zero-parse diagnostics can tell a
                    # degraded transport from a layout change.
                    resp = cls._client().get(url, headers=headers)
                    status = int(getattr(resp, "status_code", 0) or 0)
                    if retryable_status(status) \
                            and attempts < len(_RETRY_AFTER):
                        wait = _RETRY_AFTER[attempts]
                        attempts += 1
                        cls._progress(
                            f"[ddm.{src}] HTTP {status} — rate-limit/"
                            f"WAF provável, aguardando {wait:g}s "
                            f"(tentativa {attempts + 1} de "
                            f"{len(_RETRY_AFTER) + 1}) e repetindo ({url})")
                        time.sleep(wait)
                        continue
                    resp.raise_for_status()
                    break
                except httpx.HTTPStatusError as e:
                    # a non-retryable status that survived the ladder
                    # (or the final 403 after both waits) — the honest
                    # per-source error dict, the shape the callers own.
                    err = f"ddm.{src}: {e}"
                    if attempts:
                        err = (f"ddm.{src}: {e} (após {attempts + 1} "
                               f"tentativas)")
                    if slug is not None:
                        return {"status": "error", "slug": slug,
                                "error": err}
                    return {"status": "error", "error": err}
                except httpx.HTTPError as e:
                    # [1.0.0.50] TRANSPORT ERRORS RIDE THE LADDER TOO
                    # (the 49 shape failed fast — a connection reset
                    # mid-walk never got the second chance a 503 got;
                    # the same transient class, the same ladder now)
                    if attempts < len(_RETRY_AFTER):
                        wait = _RETRY_AFTER[attempts]
                        attempts += 1
                        cls._progress(
                            f"[ddm.{src}] {type(e).__name__} — aguardando "
                            f"{wait:g}s (tentativa {attempts + 1} de "
                            f"{len(_RETRY_AFTER) + 1}) e repetindo ({url})")
                        time.sleep(wait)
                        continue
                    err = f"ddm.{src}: {e}"
                    if slug is not None:
                        return {"status": "error", "slug": slug,
                                "error": err}
                    return {"status": "error", "error": err}
            # [I10] Rate limiting: 0.3s sleep after each successful fetch.
            # Politeness to dadosdemercado.com.br — prevents burst when
            # 5 concurrent threads finish simultaneously.
            time.sleep(0.3)

        html = resp.text
        result: dict = {
            "status":    "ok",
            "html":      html,
            "synced_at": cls._now_iso(),
        }
        # [1.0.0.11] the transport's own disclosure — the zero-parse
        # diagnostics read it (an HTTP/1.1 answer through the h2
        # client names a WAF-forced downgrade).
        try:
            result["http_version"] = resp.http_version
        except Exception:
            pass
        # [1.0.0.12] the response's own compression — the zero-parse
        # diagnostics name it (a "br" answer on a process without the
        # brotli decoder is the ddm-focus outage's exact shape; the
        # header fix above makes it unreachable, this names it if a
        # new codec ever appears).
        try:
            ce = (resp.headers.get("content-encoding") or "").strip()
            if ce:
                result["content_encoding"] = ce
        except Exception:
            pass
        if slug is not None:
            # Insert slug as the 2nd key to match the pre-extraction shape
            # {"status", "slug", "html", "synced_at"}.
            # [1.0.0.12] the transport disclosures (http_version +
            # content_encoding, set above) ride the rebuilt dict too —
            # the multi-page sources' zero-parse diagnostics deserve
            # the same transport detail the single-page ones own (the
            # 1.0.0.11 review's own note: the old rebuild dropped
            # them).
            result = {
                "status":    "ok",
                "slug":      slug,
                "html":      html,
                "synced_at": result["synced_at"],
                **({"http_version": result["http_version"]}
                   if "http_version" in result else {}),
                **({"content_encoding": result["content_encoding"]}
                   if "content_encoding" in result else {}),
            }

        with cls._cache_lock:
            cls._cache[cache_key] = (result, time.time())
        return result

    @classmethod
    def clear_cache(cls) -> None:
        """Clear the in-memory cache (thread-safe)."""
        with cls._cache_lock:
            cls._cache.clear()

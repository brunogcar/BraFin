"""data_sources/quotes/live.py — LIVE index/crypto/commodity quotes (the chain).

[v2.0.18] The roadmap's "📈 KPIs macro: the indices row" engine — real
IBOV/S&P 500/NASDAQ levels (plus Bitcoin and Ethereum) on the Painel's
macro KPI row, from a source with LIVE intraday prices.

[v2.0.19] THE REAL-WORLD REWRITE (the user's report: "none of those
widgets returned any value, and i didnt see any warning or error on
powershell console or 📜 Log do sistema"). The v2.0.18 chain was
Yahoo→Stooq→brapi, and in the field BOTH free sources degraded at
once: Yahoo rate-limits unknown clients (HTTP 429 — needs a cookie
bootstrap from the homepage first) and Stooq serves a JS-check
interstitial to bots (a blank HTML, never the CSV). The chain now has
FIVE sources, all free, no key:

  1. Yahoo Finance chart endpoint —
     https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d
     [v2.0.19] THREE fixes:
     - the session BOOTSTRAPS with a finance.yahoo.com homepage GET
       first (the anonymous 429 class — both hosts — goes away once
       the cookie jar carries the homepage cookies; re-bootstraps
       hourly, and once more on a mid-chain 429);
     - prev_close reads the SECOND-TO-LAST daily bar of the response
       (claude #3 — with range=5d, meta.chartPreviousClose is the
       close BEFORE THE FIRST BAR OF THE WINDOW, i.e. a ~5-session
       move painted as the day's; the bars are the honest yesterday);
     - new symbols: GC=F (gold), SI=F (silver), BZ=F (Brent), DX-Y.NYB
       (dollar index) + the NDX twin (^NDX).
  2. TradingView public scanner (ONE batch POST covers every key —
     https://scanner.tradingview.com/global/scan) — indices, crypto
     pairs, gold/silver/DXY; the `change` column IS the vs-previous-
     close % (prev derived from it).
  3. Binance 24h ticker (crypto only) — api.binance.com/api/v3/
     ticker/24hr?symbol=BTCUSDT — lastPrice + priceChangePercent.
  4. Stooq daily CSV (last-ditch — the JS-check interstitial parses
     to zero closes and reads as a miss, never a crash).
  5. brapi.dev (IBOV only, ONLY with BRAPI_TOKEN set).

THE AVAILABILITY CONTRACT (openai P1 + claude #2 — the v2.0.18 chain
could stall the Painel ~90-96s on a total outage: 5 keys × 3 sources
× 6s timeouts, sequential):
  - keys fetch in PARALLEL (a small thread pool), each source's HTTP
    capped at 4s, the whole ``quotes()`` call bounded by a 15s budget
    (stragglers finish in the background and land in the cache for
    the NEXT refresh);
  - a FAILED key is NEGATIVE-cached for 120s (the miss rides the
    payload's ``missing`` list without re-walking the dead chain on
    every refresh);
  - per-key degradation is unchanged: a key the whole chain misses
    rides ``missing`` so its KPI card says so honestly.

[v2.0.19] THE LOGGING CONTRACT (the user's ask): every failure prints
a ``[webui] live-quotes: …`` line — the powershell console AND the
📜 drawer (the StdoutTee captures [webui] lines; messages carry the
word "failed" so the tee classifies them as warnings, not info).

Contract (unchanged shape)::

    quotes(["ibov", "gold"]) ->
    {"status": "ok",                       # ok even with missing keys
     "quotes": [{"key": "ibov",
                 "label": "IBOV",
                 "currency": "BRL",        # "BRL" | "USD"
                 "decimals": 0,            # [v2.0.19] per-key display
                 "unit": "pts",            # "pts" | "usd" | ""
                 "value": 138432.15,
                 "prev_close": 137100.0,
                 "variation_pct": 0.97,    # vs prev_close, signed
                 "source": "yahoo",        # yahoo|tradingview|binance|stooq|brapi
                 "as_of": "2026-12-04T14:32:00-03:00"}],
     "missing": []}
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from http.cookiejar import CookieJar
from typing import Any
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]

# ── the symbol catalog — one row per Painel key ─────────────────────────────
# [v2.0.19] decimals/unit ride the catalog (mistral J-S1: the old
# value-level rule — 2 decimals under 10.000, 0 above — made IBOV read
# "170.703 pts" while S&P 5.998 read "5.998,00 pts" on the same row).
# unit: "pts" (index points) | "usd" (US$ prefix) | "" (plain number).
SYMBOLS: dict[str, dict[str, Any]] = {
    "ibov":   {"label": "IBOV", "currency": "BRL", "decimals": 0,
               "unit": "pts",
               "yahoo": "^BVSP", "tv": "BMFBOVESPA:IBOV",
               "stooq": "^BVSP", "brapi": "^BVSP"},
    "sp500":  {"label": "S&P 500", "currency": "USD", "decimals": 0,
               "unit": "pts",
               "yahoo": "^GSPC", "tv": "SP:SPX", "stooq": "^spx"},
    "nasdaq": {"label": "NASDAQ", "currency": "USD", "decimals": 0,
               "unit": "pts",
               "yahoo": "^IXIC", "tv": "NASDAQ:IXIC", "stooq": "^ndq"},
    # [v2.0.19] the NDX twin — the user reads "NASDAQ - NDX" (the
    # Nasdaq-100); the Composite (^IXIC) keeps the `nasdaq` key.
    "ndx":    {"label": "Nasdaq-100 (NDX)", "currency": "USD",
               "decimals": 0, "unit": "pts",
               "yahoo": "^NDX", "tv": "NASDAQ:NDX", "stooq": "^ndx"},
    "btc":    {"label": "Bitcoin", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "BTC-USD", "tv": "BINANCE:BTCUSDT",
               "binance": "BTCUSDT", "stooq": "btcusd"},
    "eth":    {"label": "Ethereum", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "ETH-USD", "tv": "BINANCE:ETHUSDT",
               "binance": "ETHUSDT", "stooq": "ethusd"},
    # [v2.0.19] the four the user asked to add: GOLD, SILVER, BRN1!
    # (Brent) and DXY (gold/silver as the TVC spot on TradingView and
    # the COMEX futures on Yahoo — same level story, different quotes).
    "gold":   {"label": "Ouro", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "GC=F", "tv": "TVC:GOLD", "stooq": "xauusd"},
    "silver": {"label": "Prata", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "SI=F", "tv": "TVC:SILVER", "stooq": "xagusd"},
    "brent":  {"label": "Brent (BRN1!)", "currency": "USD",
               "decimals": 2, "unit": "usd",
               "yahoo": "BZ=F", "stooq": "cb.f"},
    "dxy":    {"label": "DXY", "currency": "USD", "decimals": 2,
               "unit": "",
               "yahoo": "DX-Y.NYB", "tv": "TVC:DXY"},
    # [v2.1.15] THE FX PAIR KEYS (the user's ask: "USD/BRL (ptax) real
    # time like the other KPIs and EUR/BRL as well") — the macro KPI
    # row reads these LIVE first (Yahoo USDBRL=X / EURBRL=X carry the
    # intraday commercial rate) and falls back to the SGS ptax close
    # (home.py's own branch), so a dead chain degrades to the daily
    # ptax instead of "—". NOT a member of the Painel's _LIVE_KEYS —
    # the KPI branch renders them itself (4 decimals + the ptax
    # fallback) instead of the generic live-card path.
    "usd_brl": {"label": "USD/BRL", "currency": "BRL", "decimals": 4,
                "unit": "",
                "yahoo": "USDBRL=X", "tv": "FX:USDBRL", "stooq": "usdbrl"},
    "eur_brl": {"label": "EUR/BRL", "currency": "BRL", "decimals": 4,
                "unit": "",
                "yahoo": "EURBRL=X", "tv": "FX:EURBRL", "stooq": "eurb"},
    # [v2.2.1.18] THE 🌎 CÂBIO MAJORS (the user's ask: "lets add to 🌎
    # Câmbio: EUR/USD CAD/USD GBP/USD JPY/USD CNY/USD") — the FX major
    # pairs, USD-quoted (Yahoo's =X pair family; TradingView's FX:
    # namespace; Stooq's concatenation). unit "" (a plain FX rate
    # 1,0468, 4 decimals — the usd_brl/eur_brl twins' own convention).
    "eur_usd": {"label": "EUR/USD", "currency": "USD", "decimals": 4,
                "unit": "",
                "yahoo": "EURUSD=X", "tv": "FX:EURUSD", "stooq": "eurusd"},
    "cad_usd": {"label": "CAD/USD", "currency": "USD", "decimals": 4,
                "unit": "",
                "yahoo": "CADUSD=X", "tv": "FX:CADUSD", "stooq": "cadusd"},
    "gbp_usd": {"label": "GBP/USD", "currency": "USD", "decimals": 4,
                "unit": "",
                "yahoo": "GBPUSD=X", "tv": "FX:GBPUSD", "stooq": "gbpusd"},
    "jpy_usd": {"label": "JPY/USD", "currency": "USD", "decimals": 4,
                "unit": "",
                "yahoo": "JPYUSD=X", "tv": "FX:JPYUSD", "stooq": "jpyusd"},
    "cny_usd": {"label": "CNY/USD", "currency": "USD", "decimals": 4,
                "unit": "",
                "yahoo": "CNYUSD=X", "tv": "FX:CNYUSD", "stooq": "cnyusd"},
    # [v2.2.1.18] THE 🪙 CRIPTO EXTENSION (the user's ask: "lets add to
    # 🪙 Cripto: ADAUSDT SOLUSDT") — the Binance USDT pair twins of
    # btc/eth's own row shape (yahoo pair, tv scanner symbol, the
    # Binance 24h ticker itself, stooq's concat).
    "ada":    {"label": "Cardano", "currency": "USD", "decimals": 4,
               "unit": "usd",
               "yahoo": "ADA-USD", "tv": "BINANCE:ADAUSDT",
               "binance": "ADAUSDT", "stooq": "adausd"},
    "sol":    {"label": "Solana", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "SOL-USD", "tv": "BINANCE:SOLUSDT",
               "binance": "SOLUSDT", "stooq": "solusd"},
    # [v2.2.1.18] THE 🛢️ COMMODITIES EXTENSION (the user's ask: "minério
    # de ferro, soja, milho, café, celulose"). Soja/milho/café: the
    # CBOT/ICE futures (ZS=F/ZC=F/KC=F — the same shape Brent's BZ=F
    # owns; Stooq's futures family .f suffixes). Minério de ferro: no
    # clean Yahoo symbol exists (62% Fe is the Singapore TSI swap —
    # OTC); TradingView's TVC:IRON_ORE spot is the honest primary.
    # Celulose: the NBSK pulp swaps are OTC (no liquid public future);
    # TradingView's TVC:WOOD (the wood family) is the proxy, labeled
    # honestly "madeira" so the read never claims to be the pulp swap.
    "iron":   {"label": "Minério de ferro", "currency": "USD",
               "decimals": 2, "unit": "usd",
               "tv": "TVC:IRON_ORE"},
    "soy":    {"label": "Soja", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "ZS=F", "tv": "CBOT:ZS1!",
               "stooq": "zs.f"},
    "corn":   {"label": "Milho", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "ZC=F", "tv": "CBOT:ZC1!",
               "stooq": "zc.f"},
    "coffee": {"label": "Café", "currency": "USD", "decimals": 2,
               "unit": "usd",
               "yahoo": "KC=F", "tv": "ICEUS:KC1!",
               "stooq": "kc.f"},
    "pulp":   {"label": "Celulose (madeira)", "currency": "USD",
               "decimals": 2, "unit": "usd",
               "tv": "TVC:WOOD"},
}

_TTL_SECONDS = 60.0            # positive cache (per key)
_NEG_TTL_SECONDS = 120.0        # [v2.0.19] negative cache (per key)
_TIMEOUT = 4.0                  # per HTTP request (was 6.0)
_DEADLINE = 15.0                 # [v2.0.19] whole quotes() budget
_MAX_WORKERS = 6
_BOOT_TTL = 3600.0               # Yahoo cookie-bootstrap refresh
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# ── [v2.0.19] logging — one line per failure (console + the drawer) ─────────
# print() is THE transport: under the webui the StdoutTee captures
# "[webui]"-prefixed lines into the 📜 drawer (a line containing
# "failed" classifies as warning); a bare console run sees the same
# line on stdout. Never raises, never blocks the fetch path.


def _log(msg: str) -> None:
    try:
        print(f"[webui] live-quotes: {msg}", flush=True)
    except Exception:
        pass


def _br_today() -> str:
    """[1.0.0.33] The Brasília CALENDAR DAY as iso text — the
    observation date the TradingView B3 fallback rows carry (openai's
    P2-3 on the 1.0.0.32 reviews: the scanner answer has no session
    column, and the portfolio's fail-closed session guard was
    rejecting every undated TV row). The FIXED −3 offset (never the
    host's local date — a UTC host would flip the day between
    21:00-03:00 UTC), the same arithmetic home.py's agenda fallback
    owns; data_sources never imports webui's clock seam. Never
    raises.

    [1.0.0.39] THE ARITHMETIC MOVED — the same fixed −3 clock lived
    here AND in data_sources/b3/_br_date.br_today (the [1.0.0.37]
    SQL-bounds anchor); two copies of a calendar rule is exactly the
    duplication deepseek's 1.0.0.35 honest-note killed for the BDI
    ladder. This name now delegates to the one anchor (same
    data_sources layer, no webui seam crossed)."""
    from data_sources.b3._br_date import br_today as _anchor
    return _anchor()


def _br_session_date() -> str:
    """[1.0.0.34] The last B3 SESSION OF RECORD at-or-before today
    (Brasília) — the honest stamp for the TradingView B3 fallback
    rows. The 1.0.0.33 observation date was the CALENDAR day
    (``_br_today``): on a Saturday, a holiday or pre-open, the scanner
    serves the LAST session's close while the row claimed today — a
    stale price labeled current, the exact evidence the portfolio's
    fail-closed session guard exists to weigh (openai's P2 + deepseek's
    P2-5 on the 1.0.0.33 reviews). cotahist IS the session calendar:
    its MAX(refdate ≤ today) is the last session the local layer knows
    — a closed market's scanner answer belongs to exactly that
    session, and a base quote (which reads the same cotahist) can
    never post-date it, so the guard's stale-safety holds on BOTH
    ends. During a LIVE session the stamp understates by one session
    (cotahist's last synced close) — accepted by design: the guard
    never over-closes, and Yahoo (the primary) carries the live
    session's own timestamp. Falls back to the calendar day when
    cotahist is absent (the guard only matters when the base row — a
    cotahist read — exists, so the premise is the common case). One
    indexed seek (idx_cotahist_refdate), never raises."""
    today = _br_today()
    try:
        # [1.0.0.44] the catalog seam — external mode reads the server
        # (a frozen local cotahist file must never answer this probe).
        # The [1.0.0.44 draft bug this replaces: the DOMAIN catalog's
        # connect(read_only) was called with the BASE catalog's
        # (path, name, read_only) shape — TypeError on every probe, the
        # except swallowed it, and the stamp silently degraded to the
        # CALENDAR day (the exact stale-labels-current class the
        # session-of-record rewrite exists to close). The BASE connect
        # takes the path; db_path rides the DOMAIN module's own
        # attribute (the test kit's monkeypatch seam).
        from data_sources._base.catalog import connect as _base_connect, db_source
        from data_sources.b3.cotahist import catalog as _cot
        p = _cot.db_path()
        # [1.0.0.45] THE EXTERNAL-ONLY GATE (openai/deepseek/z.ai's
        # shared P1, three reviews): the local file's absence is the
        # FILE mode's own "not synced" signal — in external mode
        # the server owns the data and a machine that never carried
        # a local cotahist must still read the server's real
        # session (the stamp degraded to the calendar day, the exact
        # stale-labels-current class this function exists to close).
        try:
            _mode, _url = db_source()
        except Exception:
            _mode = "file"
        if _mode != "external" and not p.exists():
            return today
        conn = _base_connect(p, "COTAHIST", read_only=True)
        try:
            row = conn.execute(
                "SELECT MAX(refdate) FROM cotahist WHERE refdate <= ?",
                (today,)).fetchone()
        finally:
            conn.close()
        _max = str(row[0] or "").strip() if row else ""
        return _max or today
    except Exception:
        return today


# ── the caches (one lock; the network runs OUTSIDE it) ──────────────────────

_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_neg: dict[str, tuple[float, str]] = {}
_lock = threading.Lock()


def _publish(k: str, res: tuple, ttl: float) -> None:
    """[v2.2.2.1] The cache-publication decision, module-level and
    BEHAVIORALLY testable (openai's coverage note on the .2.0 round:
    the straggler fences lived inside a closure in quotes() where the
    source-text assertions were the only pin — "do not prove the race
    is handled").

    [v2.2.2.0] openai M2 (on the .18 round) — the publication is
    TWO-SIDED now, so a successful fallback can never coexist with
    its own stale negative stamp: iron/pulp (and any key whose Yahoo
    phase misses while TradingView answers) used to leave ``_neg[k]``
    stamped beside the fresh ``_cache[k]`` row — the positive TTL
    (60s) expired first, the negative TTL (120s) was still fresh, and
    quotes() skipped the fetch to report the key MISSING for the gap
    even though its fallback source answers. A row now RETIRES the
    negative stamp; and the late-failure half of the same race is
    fenced too — a straggler Yahoo failure landing AFTER a successful
    TV fallback must not poison a fresh positive entry (the chain
    already produced a row after that failure — the phases are
    best-effort sources, not a verdict)."""
    row, diag = res
    with _lock:
        if row:
            _cache[k] = (time.monotonic(), row)
            _neg.pop(k, None)
        else:
            hit = _cache.get(k)
            if hit and time.monotonic() - hit[0] < ttl:
                return    # a fresh row already won this key's chain
            _neg[k] = (time.monotonic(), "; ".join(diag) or "sem fonte")


def _http_get(url: str, timeout: float = _TIMEOUT) -> str:
    """One GET → body text (timeout + UA; raises to the caller)."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA,
                                               "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


# ── source 1: Yahoo Finance (chart endpoint; cookie-bootstrapped session) ──
# The anonymous 429 class: query1/query2 rate-limit a cookie-less
# client hard (the field report behind this rewrite). A session that
# first visits finance.yahoo.com (dropping the homepage cookies into
# the jar) answers the chart endpoint fine. The session re-bootstraps
# hourly and once more on a mid-chain 429.

_yahoo_lock = threading.Lock()
_yahoo_state: dict[str, Any] = {"opener": None, "boot": 0.0}


def _yahoo_opener(refresh: bool = False):
    """The shared cookie-bootstrapped opener (thread-safe, lazy)."""
    with _yahoo_lock:
        now = time.monotonic()
        if (not refresh and _yahoo_state["opener"] is not None
                and now - _yahoo_state["boot"] < _BOOT_TTL):
            return _yahoo_state["opener"]
        jar = CookieJar()
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar))
        opener.addheaders = [("User-Agent", _UA), ("Accept", "*/*")]
        try:
            opener.open("https://finance.yahoo.com", timeout=_TIMEOUT)
        except Exception:
            pass               # the homepage may 4xx — the jar is the point
        _yahoo_state["opener"] = opener
        _yahoo_state["boot"] = now
        return opener


def _yahoo(sym: str) -> tuple[dict[str, Any] | None, str | None]:
    """(row | None, error | None) — the chart call on the shared session.

    prev_close = the second-to-last DAILY BAR of the 5d response (the
    honest yesterday); meta.chartPreviousClose is only the fallback
    (it is the close before the window's FIRST bar — a ~5-session move).
    """
    op = _yahoo_opener()
    last_err: str | None = None
    for attempt in range(2):                    # 2nd attempt: re-bootstrap
        for host in ("query1", "query2"):
            url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/"
                   + urllib.parse.quote(sym) + "?range=5d&interval=1d")
            try:
                data = json.loads(op.open(url, timeout=_TIMEOUT)
                                  .read().decode("utf-8", errors="replace"))
                res = (data.get("chart", {}).get("result") or [{}])[0]
                meta = res.get("meta", {})
                price = meta.get("regularMarketPrice")
                if price is None:
                    last_err = "sem regularMarketPrice"
                    continue
                raw_closes = ((res.get("indicators", {})
                               .get("quote") or [{}])[0]
                              .get("close") or [])
                closes = [c for c in raw_closes if c is not None]
                # [v2.0.20] mistral K-O3 — when the LAST bar's close is
                # null (the in-progress daily bar before Yahoo fills it,
                # a halted session), closes[-1] is the honest yesterday
                # and closes[-2] would paint a TWO-session move as the
                # day's. The last non-null close wins in that case.
                if raw_closes and raw_closes[-1] is None:
                    prev = closes[-1] if closes else None
                else:
                    prev = closes[-2] if len(closes) >= 2 else None
                if prev is None:
                    prev = meta.get("chartPreviousClose")
                ts = meta.get("regularMarketTime")
                as_of = None
                if isinstance(ts, (int, float)) and ts > 0:
                    as_of = (datetime.fromtimestamp(float(ts), tz=timezone.utc)
                             .astimezone(timezone(timedelta(hours=-3)))
                             .isoformat(timespec="minutes"))
                return ({"value": float(price),
                         "prev_close": float(prev) if prev is not None
                         and prev != 0 else None,
                         "source": "yahoo", "as_of": as_of}, None)
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code}"
                if e.code == 429 and attempt == 0:
                    op = _yahoo_opener(refresh=True)   # fresh cookies, once
                    break                            # restart both hosts
            except Exception as e:
                last_err = type(e).__name__
    return None, last_err


# ── source 2: TradingView public scanner (ONE batch POST) ───────────────────

def _tradingview_batch(syms: list[str]
                       ) -> tuple[dict[str, dict[str, Any]], str | None]:
    """(symbol → row, error | None) — one POST answers every symbol.

    columns: [name, close, change] — change IS the vs-previous-close %
    (prev derived from it). Public, no key; the scanner answers
    indices, crypto pairs, TVC spot commodities and the DXY.
    """
    if not syms:
        return {}, None
    try:
        payload = json.dumps({
            "symbols": {"tickers": syms, "query": {"types": []}},
            "columns": ["name", "close", "change"]}).encode()
        req = urllib.request.Request(
            "https://scanner.tradingview.com/global/scan", data=payload,
            headers={"User-Agent": _UA,
                     "Content-Type": "application/json"})
        # [v2.2.0.13] openai (the v2.2.0.11 review, the warning-hygiene
        # sweep) — the response is an explicit CONTEXT MANAGER now (the
        # bare ``urlopen(req).read()`` leaked the socket on every call —
        # a ResourceWarning under -W error and a FD held per fetch).
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as _tv_resp:
            data = json.loads(
                _tv_resp.read().decode("utf-8", errors="replace"))
        out: dict[str, dict[str, Any]] = {}
        for row in data.get("data") or []:
            s, d = row.get("s"), row.get("d") or []
            if not s or len(d) < 3 or d[1] is None:
                continue
            # [v2.0.20] deepseek 6 — the scanner has served ``change`` as
            # a string in past API revisions; a bare ``change / 100.0``
            # raises TypeError and the key degrades with a generic diag
            # instead of the honest "all sources failed" line.
            try:
                close = float(d[1])
                change = float(d[2]) if d[2] is not None else None
            except (TypeError, ValueError):
                continue
            prev = (close / (1.0 + change / 100.0)
                    if change is not None and change > -100 else None)
            out[s] = {"value": close,
                      "prev_close": prev,
                      "source": "tradingview",
                      "as_of": None}
        return out, None
    except Exception as e:
        return {}, f"{type(e).__name__}: {e}"[:80]


# ── source 3: Binance 24h ticker (crypto only) ──────────────────────────────

def _binance(sym: str) -> tuple[dict[str, Any] | None, str | None]:
    url = (f"https://api.binance.com/api/v3/ticker/24hr?symbol="
           + urllib.parse.quote(sym))
    try:
        data = json.loads(_http_get(url))
        last = data.get("lastPrice")
        pcp = data.get("priceChangePercent")
        if last is None:
            return None, "sem lastPrice"
        last = float(last)
        # [v2.0.20] deepseek 6 — guard the -100% total-loss edge (a zero
        # denominator raises instead of degrading) and a non-numeric pcp.
        try:
            pcp = float(pcp) if pcp is not None else None
        except (TypeError, ValueError):
            pcp = None
        prev = (last / (1.0 + pcp / 100.0)
                if pcp is not None and pcp > -100 else None)
        return ({"value": last,
                 "prev_close": prev,
                 "source": "binance", "as_of": None}, None)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:80]


# ── source 4: Stooq (daily CSV, no key — the interstitial reads a miss) ─────

def _stooq(sym: str) -> tuple[dict[str, Any] | None, str | None]:
    d2 = date.today()
    d1 = d2 - timedelta(days=10)
    url = ("https://stooq.com/q/d/l/?s=" + urllib.parse.quote(sym)
           + f"&d1={d1.strftime('%Y%m%d')}&d2={d2.strftime('%Y%m%d')}&i=d")
    try:
        text = _http_get(url)
        lines = [ln for ln in text.strip().splitlines() if ln.strip()]
        if lines and "html" in lines[0].lower():
            return None, "interstitial JS-check (não é o CSV)"
        closes: list[tuple[str, float]] = []
        for ln in lines[1:]:
            parts = ln.split(",")
            if len(parts) >= 5:
                try:
                    closes.append((parts[0], float(parts[4])))
                except ValueError:
                    continue
        if not closes:
            return None, "sem linhas no CSV"
        last_d, last = closes[-1]
        prev = closes[-2][1] if len(closes) >= 2 else None
        return ({"value": last, "prev_close": prev,
                 "source": "stooq",
                 "as_of": f"{last_d} (fechamento diário)"}, None)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:80]


# ── source 5: brapi.dev (IBOV only; needs BRAPI_TOKEN) ─────────────────────

def _brapi(sym: str) -> tuple[dict[str, Any] | None, str | None]:
    import os
    token = (os.environ.get("BRAPI_TOKEN") or "").strip()
    if not token:
        return None, None                 # no token → not tried, not an error
    url = ("https://brapi.dev/api/quote/"
           + urllib.parse.quote(sym)
           + "?token=" + urllib.parse.quote(token))
    try:
        data = json.loads(_http_get(url))
        row = (data.get("results") or [{}])[0]
        price = row.get("regularMarketPrice")
        if price is None:
            return None, "sem regularMarketPrice"
        prev = row.get("previousClose")
        return ({"value": float(price),
                 "prev_close": float(prev) if prev is not None else None,
                 "source": "brapi", "as_of": None}, None)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:80]


# ── the per-key chain — yahoo → tradingview → binance → stooq → brapi ───────

def _finish(row: dict[str, Any], key: str, spec: dict[str, Any]
            ) -> dict[str, Any]:
    """Stamp the catalog fields + the derived variation on a source row."""
    hit = dict(row)
    hit["key"] = key
    hit["label"] = spec["label"]
    hit["currency"] = spec["currency"]
    hit["decimals"] = spec.get("decimals", 2)
    hit["unit"] = spec.get("unit", "usd")
    v, p = hit.get("value"), hit.get("prev_close")
    hit["variation_pct"] = (
        (v / p - 1.0) * 100.0
        if v is not None and p not in (None, 0) else None)
    return hit


def quotes(keys: list[str], ttl: float | None = None) -> dict[str, Any]:
    """The live quotes for ``keys`` (TTL-cached per key; per-key degrade).

    Never raises: a fetch failure is the ``missing`` list, the same way
    a synced source's missing symbol rides its own degradation note.

    [v2.0.19] Availability: parallel per-key fetches inside a 15s
    budget (stragglers finish in the background and land in the cache
    for the next refresh), a 120s negative cache per failed key, and a
    warning log line per failure (console + the 📜 drawer).
    """
    wanted: list[str] = []
    seen: set[str] = set()
    for k in keys or []:
        kk = str(k).strip().lower()
        if kk in SYMBOLS and kk not in seen:
            seen.add(kk)
            wanted.append(kk)
    if not wanted:
        return {"status": "ok", "quotes": [], "missing": []}
    ttl = _TTL_SECONDS if ttl is None else max(0.0, float(ttl))

    now = time.monotonic()
    fresh: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    with _lock:
        for k in wanted:
            hit = _cache.get(k)
            if hit and now - hit[0] < ttl:
                fresh[k] = hit[1]
                continue
            neg = _neg.get(k)
            if neg and now - neg[0] < _NEG_TTL_SECONDS:
                continue            # recently failed — ride as missing
            to_fetch.append(k)
    if not to_fetch:
        out = [fresh[k] for k in wanted if k in fresh]
        missing = [k for k in wanted if k not in fresh]
        return {"status": "ok", "quotes": out, "missing": missing}

    # ── PHASE 1 — Yahoo, in parallel (the primary source for every
    # key it covers). Only the misses fall through to the batch, so a
    # healthy Yahoo day never pays the TradingView round trip.
    results: dict[str, tuple[dict[str, Any] | None, list[str]]] = {}

    # [v2.0.20] ONE WHOLE-CALL BUDGET (openai 1 + deepseek 1 + mistral
    # K-O1 — the three reviews of v2.0.19 agreed): the old code gave
    # EACH _parallel() phase a fresh 15s allowance (and the ``with
    # ThreadPoolExecutor`` exit joined every straggler via
    # shutdown(wait=True), so even the 15s was not enforced on the
    # caller's wait). The budget is now measured from quotes()'s own
    # t0: every phase sees the SAME deadline, the tail phase gets the
    # remainder, and the executor shuts down with wait=False so
    # stragglers genuinely finish in the background and land in the
    # cache via _done (the docstring's original promise, finally true).
    t0 = time.monotonic()

    def _done(k: str, res: tuple) -> None:
        """Cache the row (or the miss) whatever the caller collected —
        the module-level ``_publish`` decision (see its docstring for
        the two-sided contract), with this call's own TTL."""
        _publish(k, res, ttl)

    def _parallel(fn, keys: list[str]) -> None:
        """Run ``fn(k)`` for every key, collect results within the
        REMAINDER of the whole-call budget (stragglers finish in the
        background and cache via _done when they land)."""
        if not keys:
            return
        ex = ThreadPoolExecutor(max_workers=_MAX_WORKERS)
        try:
            futs = {ex.submit(fn, k): k for k in keys}
            budget = _DEADLINE - (time.monotonic() - t0)
            if budget <= 0:
                # the call's 15s are already spent — no more waiting:
                # mark the keys, let the workers cache in the background.
                for fut, k in futs.items():
                    if k not in results:
                        results[k] = (None, ["prazo esgotado (15s de orçamento)"])
                        fut.add_done_callback(
                            lambda f, _k=k: _done(
                                _k, f.result()
                                if not f.cancelled() and f.exception() is None
                                else (None, ["fallback cancelado"])))
                return
            try:
                for fut in as_completed(futs, timeout=budget):
                    k = futs[fut]
                    # [v2.0.20] deepseek 1 — an unexpected worker
                    # exception must not take the macro row down (the
                    # "Never raises" contract): it degrades as a miss
                    # with the exception's own name on the diag.
                    try:
                        res = fut.result()
                    except Exception as e:             # noqa: BLE001
                        res = (None, [f"worker error: {type(e).__name__}"])
                    results[k] = res
                    _done(k, res)
            except TimeoutError:
                for fut, k in futs.items():
                    if k not in results:
                        results[k] = (None, ["prazo esgotado (15s de orçamento)"])
                        fut.add_done_callback(
                            lambda f, _k=k: _done(
                                _k, f.result()
                                if not f.cancelled() and f.exception() is None
                                else (None, ["fallback cancelado"])))
        finally:
            # wait=False — the caller returns at the budget; stragglers
            # keep running on the executor's own threads (the process
            # outlives this call; _done publishes their rows).
            ex.shutdown(wait=False)

    def _yahoo_step(k: str) -> tuple[dict[str, Any] | None, list[str]]:
        spec = SYMBOLS[k]
        if not spec.get("yahoo"):
            return None, []
        row, err = _yahoo(spec["yahoo"])
        if row:
            return _finish(row, k, spec), []
        return None, [f"yahoo failed: {err}"] if err else []

    _parallel(_yahoo_step, to_fetch)

    # ── PHASE 2 — the TradingView batch, ONE POST for every key the
    # scanner covers that Yahoo just missed (a failed batch degrades
    # to the per-symbol diag line).
    tv_need = [k for k in to_fetch
               if k not in results or not results[k][0]]
    tv_rows: dict[str, dict[str, Any]] = {}
    tv_err: str | None = None
    tv_syms = [SYMBOLS[k]["tv"] for k in tv_need if SYMBOLS[k].get("tv")]
    if tv_syms and _DEADLINE - (time.monotonic() - t0) > _TIMEOUT:
        tv_rows, tv_err = _tradingview_batch(tv_syms)
        if tv_err:
            _log(f"tradingview failed ({len(tv_syms)} símbolos): {tv_err}")
        for k in tv_need:
            spec = SYMBOLS[k]
            hit = tv_rows.get(spec.get("tv") or "") if not tv_err else None
            if hit:
                row = _finish(hit, k, spec)
                results[k] = (row, [])
                _done(k, (row, []))
            elif spec.get("tv") and k not in results:
                # [v2.0.20] mistral K-O4 — only keys the scanner was
                # actually asked about carry the TV diag line: Brent has
                # NO tv symbol and was never in the batch POST, so its
                # miss must blame the sources that exist (stooq), not
                # TradingView.
                results[k] = (None, [f"tradingview failed: "
                                     + (tv_err or "símbolo sem resposta")])
    elif tv_syms and tv_need:
        _log("tradingview skipped — orçamento de 15s esgotado no Yahoo")

    # ── PHASE 3 — the tail chain per remaining key: binance → stooq
    # → brapi, in parallel (each key walks its own order).
    def _tail_step(k: str) -> tuple[dict[str, Any] | None, list[str]]:
        spec = SYMBOLS[k]
        diag = list(results.get(k, (None, []))[1])
        if spec.get("binance"):
            row, err = _binance(spec["binance"])
            if row:
                return _finish(row, k, spec), []
            if err:
                diag.append(f"binance failed: {err}")
        if spec.get("stooq"):
            row, err = _stooq(spec["stooq"])
            if row:
                return _finish(row, k, spec), []
            if err:
                diag.append(f"stooq failed: {err}")
        if spec.get("brapi"):
            row, err = _brapi(spec["brapi"])
            if row:
                return _finish(row, k, spec), []
            if err:
                diag.append(f"brapi failed: {err}")
        return None, diag

    tail_need = [k for k in to_fetch
                 if k not in results or not results[k][0]]
    # the tail results REPLACE the phase-1/2 misses (keep the earlier
    # diag lines when the tail also misses)
    pre_diag = {k: results.get(k, (None, []))[1] for k in tail_need}

    def _tail_collect(k: str) -> tuple[dict[str, Any] | None, list[str]]:
        row, diag = _tail_step(k)
        return row, (diag if row else pre_diag.get(k, []) + diag)

    _parallel(_tail_collect, tail_need)

    for k in to_fetch:
        row, diag = results.get(k, (None, []))
        if row:
            fresh[k] = row
        else:
            spec = SYMBOLS[k]
            why = "; ".join(diag) or "nenhuma fonte respondeu"
            _log(f"{spec['label']} — todas as fontes falharam (failed): {why}")
    out = [fresh[k] for k in wanted if k in fresh]
    missing = [k for k in wanted if k not in fresh]
    return {"status": "ok", "quotes": out, "missing": missing}


# ── [v2.1.15] B3 STOCK QUOTES — the carteira's own live overlay ──────────────
# The user's ask: "i want to implement real time to carteira > contas as
# well" — the positions/account cards read cotahist (EOD, whatever the
# last sync caught); this overlay serves the INTRADAY price per held
# ticker from the same free chain (Yahoo .SA first, TradingView's
# BMFBOVESPA scanner second). The rows are quotes_for()-SHAPED (the
# portfolio's quote-map merge is drop-in) with two extra keys: ``live``
# (True — the caller knows the read is intraday) and ``refdate`` (the
# last TRADE's own date — honest on weekends/closed sessions, so the
# stale-quote flag never fires on a live read).

_B3_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
# [1.0.0.34] THE PER-TICKER REQUEST GENERATION (openai's P2-3 +
# deepseek's P2-4 on the 1.0.0.33 reviews): every b3_quotes call that
# fetches a ticker bumps its generation; a result (SUCCESS or
# failure) publishes only while its generation is still the newest —
# the 1.0.0.33 two-sided guard fenced the late-FAILURE half (a
# straggler failure poisoning a newer success), but the reverse
# stayed open: an older request's late SUCCESS could erase a newer
# request's failure ladder AND re-stamp a fresh TTL clock on data
# fetched before the newer attempt started. The generation closes
# both directions with ONE rule: the newest request owns the
# publication. Older stragglers drop — the newer request's own
# futures (or its re-ask after the TTL) own the answer.
_B3_REQ: dict[str, int] = {}
# [1.0.0.36] THE LAST-SUCCESS GENERATION (claude 2's P2 + openai's
# Q2 hole, both on the 1.0.0.35 reviews — the successor of the
# 1.0.0.35 ``_B3_PUB`` stamp): a failure is the ABSENCE of
# information, a success is real data — the old single "last
# published verdict" stamp let a failure (newer REQUEST, no data of
# its own) own the key over an in-flight success, and it let the
# SAME request's late Yahoo straggler failure install a negative
# park over that request's own TradingView success once the
# positive row's 60s TTL lapsed. The verdicts now track the SUCCESS
# half alone:
#   · a SUCCESS publishes unless a strictly newer SUCCESS already
#     has (a success always clears the negative park — real data
#     beats a newer failure's "I found nothing");
#   · a FAILURE publishes only while its generation is STRICTLY
#     NEWER than the last published success — the same request's
#     own chain (Yahoo fail → TV success) keeps working, and a
#     newer request legitimately re-parks after the success's TTL;
#   · the 1.0.0.35 starvation fix survives: an older request's
#     result still publishes while only newer REQUESTS (no verdicts
#     yet) are in flight — the cache fills DURING the poll storm.
_B3_OK: dict[str, int] = {}
# [1.0.0.37] THE LAST-FAILURE GENERATION (minimax's P1-2 + mistral's
# F4 on the 1.0.0.36 reviews, both RAN their repros): 1.0.0.36 deleted
# the 1.0.0.35 ``_B3_PUB`` stamp instead of SPLITTING it in two — the
# failure gate compares only against SUCCESSES (``_B3_OK``), so an
# OLDER request's late failure overwrites a NEWER request's failure
# verdict (diag replaced, park stamp re-armed — the exact "GARE12
# logged every time" class the round set out to kill, reborn through
# the back door). Failures now carry their own half of the gate: a
# failure publishes only while strictly NEWER than the last published
# FAILURE too, and a success pops the stamp (a fresh chain starts from
# rung 1, same as the ladder itself).
_B3_FAIL: dict[str, int] = {}
# [1.0.0.39] THE TERMINAL-PHASE STAMP (openai's P2-1 on the 1.0.0.38
# reviews, RAN against the module): the failure-vs-failure gate
# suppresses STRICTLY OLDER generations only — so a late SAME-
# generation Yahoo straggler (its future outlived the chunk budget,
# TV missed, the walk already published the terminal "nenhuma fonte
# cota este código" verdict) publishes over the terminal verdict,
# refreshes the negative stamp and downgrades the log's story class.
# The walk's own verdicts are a PHASE ORDER now: once a generation
# publishes its terminal verdict, later non-terminal callbacks of
# the same (or older) generation are refused — a strictly NEWER
# request always starts its own chain and re-publishes freely.
_B3_TERM: dict[str, int] = {}
# [1.0.0.39] THE LAST REQUESTER (openai's P3-1): a ticker parked in
# _B3_NEG is never in to_fetch, so the log pass never sees it — a NEW
# pool asking for an already-parked name stayed silent (the "pedido
# por" line answered only the FIRST requester). The last label each
# ticker's failure line carried rides here; a walk that asks for a
# parked ticker under a NEW label gets its own requester-change
# line without re-fetching any provider.
_B3_REQ_ORIGIN: dict[str, str] = {}
# [1.0.0.36] THE LOG DEDUP KEY (the user's "GARE12 is being logged
# everytime" report): a persistently dead code logged its failure
# line on every park-window expiry — 5 lines per session is the
# whole story the ladder has to tell (one per rung). The final
# loop logs a ticker's line only when the (diag, fails) pair CHANGED.
# [1.0.0.37] THE KEY IS THE RUNG + THE STORY CLASS, NEVER THE RAW
# DIAGNOSTIC (minimax's P2-3): the Yahoo error text varies per attempt
# ("HTTP 429" → "TimeoutError" → …) and every variation was a NEW key
# — "one line per rung" collapsed exactly when the TV leg was
# budget-skipped and the volatile Yahoo text was all the line had.
# The key now carries the ladder RUNG plus whether the story is the
# terminal "the sources do not carry this code" verdict or a transport
# failure — the full diagnostic stays in the PRINTED line, out of the
# key.
_B3_LOGGED: dict[str, tuple[str, int]] = {}
# [1.0.0.32] THE ESCALATING NEGATIVE CACHE (the user's GARE12 report:
# "keeps trying to get info for this ticker"): the flat 120s park
# re-fetched a dead/delisted code ~720 times a day and re-logged the
# failure every time. The entry now carries the CONSECUTIVE-failure
# count and the park window grows with it (2 min → 10 min → 30 min
# → 2 h → 24 h); any success pops the entry (the existing v2.1.15.3
# F1 rule) and the ladder restarts from scratch. Old-shape 2-tuples
# (a same-process leftover) are handled leniently wherever read.
# [1.0.0.36] THE ESCALATION IS WINDOW-SCOPED (z.ai's P2-1, RAN): the
# 1.0.0.35 rule let every IN-FLIGHT request publish its own failure
# — a single transient outage at 0.3s polls × 4s timeouts put ~13
# requests in flight and the ladder walked all FIVE rungs in one
# storm (a 24h park from one bad minute). The count now grows only
# when the previous entry has OUTLIVED its own window; a same-storm
# failure refreshes the stamp and the diag but not the rung — the
# ladder measures TIME dead, not requests failed.
_B3_NEG: dict[str, tuple[float, str, int]] = {}
_B3_TTL = 60.0
_B3_NEG_TTL = 120.0
_B3_NEG_STEPS = (120.0, 600.0, 1800.0, 7200.0, 86400.0)


# [1.0.0.47] THE PERSISTED TERMINAL SET — the in-memory ladder starts
# empty every boot, so a restart re-asked every dead code once before
# the filter could see its verdict (the user's own log: GARE12
# "pedido por: pool de re-preço" after every restart). The terminal
# verdicts ride a small JSON beside the data (7-day TTL — a name that
# later becomes quotable self-heals; the DISPLAYED cards are never
# filtered, only the re-price pools).
_B3_TERM_DISK_TTL = 7 * 86400.0
_B3_TERM_DIRTY: set[str] = set()
# [1.0.0.48] THE FORGET TOMBSTONES — a ticker that QUOTED again leaves
# the persisted terminal set on the next flush (deepseek's P3-4: the
# 7-day verdict is time-bound; the pool filter must never outlive the
# code's own quotability).
_B3_TERM_DEL: set[str] = set()
_B3_TERM_DISK: dict[str, float] | None = None      # {ticker: epoch_s}
_B3_TERM_MTIME: float | None = None


def _b3_term_path():
    try:
        from pathlib import Path
        from core.config import cfg
        root = getattr(cfg, "database_root", None) or "."
        p = Path(str(root)) / "live_terminal.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p
    except Exception:
        return None


def _b3_term_load() -> dict[str, float]:
    """The persisted {ticker: epoch} set — read once per mtime change;
    every failure answers the empty dict (the filter then rides the
    in-memory ladder alone, exactly the 46 shape)."""
    global _B3_TERM_DISK, _B3_TERM_MTIME
    try:
        import os
        p = _b3_term_path()
        if p is None:
            return {}
        try:
            mt = p.stat().st_mtime
        except OSError:
            _B3_TERM_DISK = {}
            _B3_TERM_MTIME = None
            return {}
        if _B3_TERM_DISK is not None and _B3_TERM_MTIME == mt:
            return _B3_TERM_DISK
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            disk = {str(k).upper(): float(v)
                    for k, v in (raw or {}).items()
                    if str(k).strip()}
        except Exception:
            disk = {}
        _B3_TERM_DISK = disk
        _B3_TERM_MTIME = mt
        return disk
    except Exception:
        return {}


def _b3_term_flush_unlocked() -> None:
    """Best-effort write of the terminal verdicts that landed since
    the last flush (called from the pool-build read path — never from
    inside the lock; a failed write leaves the dirty set for the next
    pass, never raises).

    [1.0.0.48] z.ai's F8 — THE DONE-SET, NEVER .clear(): two
    concurrent pool builds can interleave load → update → write, and
    the loser's ``_B3_TERM_DIRTY.clear()`` discarded the winner's
    not-yet-flushed entry — a lost verdict re-asked the dead code once
    more after the next restart (fail-open, never a wrong filter, but
    a dropped verdict). The flush owns EXACTLY the names it read when
    it started: ``done = set(_B3_TERM_DIRTY)`` before the write and
    ``difference_update(done)`` after — a name that landed while this
    flush was writing belongs to the NEXT flush, never to nobody."""
    global _B3_TERM_DISK, _B3_TERM_MTIME
    # [1.0.0.48] the forget-set needs the flush too (a success with no
    # pending verdicts still owes the disk its departure)
    if not _B3_TERM_DIRTY and not _B3_TERM_DEL:
        return
    done = set(_B3_TERM_DIRTY)
    try:
        p = _b3_term_path()
        if p is None:
            _B3_TERM_DIRTY.difference_update(done)
            return
        disk = dict(_b3_term_load())
        now = time.time()
        # [1.0.0.48] the forget-set rides the same write — a ticker
        # that QUOTED again (a fresh success published) leaves the
        # persisted terminal set in the same pass (deepseek's P3-4:
        # the 7-day verdict is time-bound; a name that becomes
        # quotable heals immediately, the displayed cards' own asks are
        # never filtered)
        for tk in _b3_term_forget_unlocked():
            disk.pop(tk, None)
        # prune the expired tail while we own the file
        disk = {k: v for k, v in disk.items()
                if now - v < _B3_TERM_DISK_TTL}
        for tk in done:
            disk[tk] = now
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(disk), encoding="utf-8")
        tmp.replace(p)
        _B3_TERM_DIRTY.difference_update(done)
        _B3_TERM_DISK = disk
        _B3_TERM_MTIME = None      # force a fresh stat on next load
    except Exception:
        pass


def _b3_term_forget_unlocked() -> set[str]:
    """[1.0.0.48] The forget tombstones the flush owns — the names a
    SUCCESS published since the last flush (they leave the persisted
    terminal set in the same pass that flushes). Takes exactly what it
    reads (the done-set discipline — a name landing while the flush
    writes belongs to the next flush)."""
    if not _B3_TERM_DEL:
        return set()
    done = set(_B3_TERM_DEL)
    _B3_TERM_DEL.difference_update(done)
    return done


def terminal_quote_failures(max_age: float = 86400.0) -> set[str]:
    """[1.0.0.46] the tickers whose LATEST live-quote verdict is
    TERMINAL — ``nenhuma fonte cota este código`` (a rights token, a
    delisted name: B3 lists it, no provider carries it) — inside the
    negative ladder's own day window. The Painel's RE-PRICE POOLS
    skip these names (the user's GARE12 report: "i dont have it on
    painel anywhere, still trying to get quotes"): a name no card
    displays, no provider quotes and the walk keeps asking for adds
    pure log noise every refresh — the pool is deliberately wider
    than the cards (it exists to re-rank movers), but a name the
    sources can never serve re-ranks nothing.

    [1.0.0.47] THE PERSISTED TAIL — the verdict also rides the disk
    set (7-day TTL): a restart no longer re-asks the dead codes once
    before the filter can see them (the in-memory ladder starts
    empty every boot; the disk answers the pool before it asks)."""
    out: set[str] = set()
    now = time.monotonic()
    with _lock:
        for tk, entry in _B3_NEG.items():
            if not entry or len(entry) < 3:
                continue
            ts, diag, _fails = entry
            if now - ts > max_age:
                continue
            d = str(diag)
            if d.startswith("nenhuma fonte cota"):
                out.add(str(tk).upper())
    try:
        _b3_term_flush_unlocked()
        wall = time.time()
        for tk, epoch in (_b3_term_load() or {}).items():
            # [1.0.0.54] claude 2's flake-hunt on the CI leg — THE
            # SAME-TICK READ. The 47 filter demanded a STRICTLY
            # positive ``0.0 < wall - epoch``, and on Windows
            # time.time() ticks at ~15.6ms: a verdict written and read
            # inside the same tick (exactly this function's own
            # write-then-load sequence) answered 0.0 and the DISK
            # branch dropped the very verdict it had just flushed —
            # the first read survived only because the in-memory
            # ladder still owned it, and the "restart" read (an empty
            # ladder, the disk alone) answered set(). The window the
            # disk branch owns is a REAL epoch (the junk guard) with
            # the TTL's own bound on staleness, both directions — a
            # clock that stepped backward inside the TTL still
            # answers (the verdict is genuinely fresh), a junk epoch
            # (<= 0) never does.
            if (0.0 < epoch
                    and abs(wall - epoch) < _B3_TERM_DISK_TTL):
                out.add(tk)
    except Exception:
        pass
    return out


def _b3_neg_window(fails: int) -> float:
    """The park window for ``fails`` consecutive failures (1 → the
    flat 120s the v2.1.15 contract promised; ≥5 → a day)."""
    _f = int(fails) if fails else 1
    return _B3_NEG_STEPS[max(1, min(_f, len(_B3_NEG_STEPS))) - 1]


def _b3_neg_publish_locked(tk: str, diag: list[str],
                             gen: int | None = None) -> bool:
    """[1.0.0.33] The B3 failure-publication decision — the LOCKED
    inner half (the caller already owns ``_lock``; b3_quotes' own
    ``_b3_done`` closure rides this seam). Behaviorally pinned
    through the public ``_b3_neg_publish()`` twin below (the generic
    ``_publish()`` discipline — the fence lived inside the closure
    where source-text assertions were the only pin). Returns True
    when the failure entry actually landed.

    [1.0.0.33] THE STRAGGLER'S LATE FAILURE CAN'T POISON A NEWER
    SUCCESS (openai's P2-1 on the 1.0.0.32 reviews): request A's
    Yahoo straggler can land AFTER request B already fetched the
    ticker through TradingView — B's ``_b3_done`` populated the
    positive cache and popped the negative entry, and A's late
    failure then wrote a ``_B3_NEG`` row UNDER the fresh positive
    one. The positive cache won for its 60s TTL, but the moment it
    lapsed the negative ladder (up to 24h by ``_B3_NEG_STEPS``)
    silently suppressed every refresh of a name that IS answering.
    The same two-sided publication guard the generic ``_publish()``
    owns: a failure never publishes over a live positive row.

    [1.0.0.34] THE GENERATION HALF (``gen`` — openai's P2-3 /
    deepseek's P2-4): when the caller carries its request's
    generation, the entry also refuses to publish once a NEWER
    request owns the ticker (the reverse direction: a late failure
    must not park over a newer attempt's verdict either).
    ``gen=None`` (the public twin / the test seam) publishes
    unconditionally.
    [1.0.0.36] THE LAST-SUCCESS GATE (see _B3_OK's own note — claude
    2's P2 + openai's same-gen hole): a failure publishes only while
    its generation is STRICTLY NEWER than the last published SUCCESS
    — a same-generation failure (the request's own Yahoo straggler
    after its TradingView success) can never park over the success
    its own request already landed, no matter how long the positive
    row's TTL lasted; an older failure cannot either. A strictly
    newer REQUEST legitimately re-parks after the success's TTL.
    [1.0.0.36] THE WINDOW-SCOPED LADDER (z.ai's P2-1): same-storm
    failures (the previous entry still inside its own park window)
    refresh the stamp and the diag but DO NOT escalate the rung —
    the count measures TIME dead, not requests failed.
    [1.0.0.37] THE FAILURE-VS-FAILURE GATE (``_B3_FAIL`` — minimax's
    P1-2 + mistral's F4, both executed against the 1.0.0.36 module):
    an OLDER request's straggler failure can no longer overwrite a
    newer request's failure verdict (diag replaced, park stamp
    re-armed — the "GARE12 logged every time" class reborn through
    the back door). The gate suppresses STRICTLY OLDER failures only:
    the SAME request's own progression (the Yahoo leg's transient
    diag → the walk's terminal "the sources do not carry this code"
    verdict) is a refinement, not a straggler, and keeps publishing.
    ``gen=None`` (the public twin / the test seam) publishes
    unconditionally, as ever."""
    if gen is not None and gen <= _B3_OK.get(tk, 0):
        return False    # this generation (or a newer one) already
        # published a SUCCESS — its verdict owns the key
    if gen is not None and gen < _B3_FAIL.get(tk, 0):
        return False    # a NEWER request's failure already published —
        # an older straggler's story must not replace it
    # [1.0.0.39] THE PHASE ORDER (openai's P2-1): a terminal verdict
    # ("nenhuma fonte cota este código…") is the END of its
    # generation's story — a later same-generation straggler (the
    # Yahoo leg's own transient text) is a REGRESSION, not a
    # refinement, and is refused. Terminal verdicts themselves keep
    # publishing (a newer terminal refines its own story freely).
    _terminal = any(str(d).startswith("nenhuma fonte cota")
                    for d in diag)
    if (gen is not None and not _terminal
            and gen <= _B3_TERM.get(tk, 0)):
        return False
    hit = _B3_CACHE.get(tk)
    if hit and time.monotonic() - hit[0] < _B3_TTL:
        return False    # a fresh row already won this key's chain
    _old = _B3_NEG.get(tk)
    _in_window = bool(
        _old and len(_old) > 2
        and (time.monotonic() - _old[0]) < _b3_neg_window(_old[2]))
    _fails = (_old[2] if _in_window else
              (_old[2] + 1) if _old and len(_old) > 2 else 1)
    _B3_NEG[tk] = (time.monotonic(),
                   "; ".join(diag) or "sem fonte", _fails)
    if gen is not None:
        _B3_FAIL[tk] = max(gen, _B3_FAIL.get(tk, 0))
        if _terminal:
            _B3_TERM[tk] = max(gen, _B3_TERM.get(tk, 0))
    # [1.0.0.47] the terminal verdict rides the PERSISTED set too —
    # the pool filter's first ask after a restart was the one line
    # the user kept seeing (the in-memory ladder starts empty every
    # boot; the disk set answers the pool before it asks)
    if _terminal:
        _B3_TERM_DIRTY.add(str(tk).upper())
    return True


def _b3_neg_publish(tk: str, diag: list[str]) -> bool:
    """The public, lock-owning twin of ``_b3_neg_publish_locked`` —
    the behavioral test seam (and any future non-b3_quotes caller)."""
    with _lock:
        return _b3_neg_publish_locked(tk, diag)


# [1.0.0.36] THE CATALOG HINT (the user's GARE12 report — "still dont
# know why GARE12 is being logged everytime"): the B3 instruments
# catalog (synced daily, ~60K codes) is the authority on WHAT a code
# IS. A ticker the live chain cannot serve gets its catalog identity
# IN the failure line — a subscription-rights token (GARE12 — FII
# Guardian's 8ª emissão: B3 lists it, Yahoo/TradingView do not carry
# rights) reads "exists on B3 as <segment> — the quote sources do not
# carry it", a typo/delisted code reads "not in the B3 catalog". The
# answer rides WHERE the user reads the failure, not in a doc they
# have to find.
# [1.0.0.37] ONE BATCHED, TIME-BOUNDED LOOKUP (openai's P2-2 + mistral's
# F6 + minimax's P3-2/P3-3, all three on the 1.0.0.36 reviews): the
# 1.0.0.36 shape opened the instruments db PER TICKER, sequentially,
# through the shared catalog connect (SQLite's default 5s busy timeout
# + PRAGMA busy_timeout=5000) AFTER the provider walk's budget was
# spent — 40 first-failure codes under a held lock could add ~200s of
# serial waits to a 15s-budget call, and a transient "cannot ask the
# catalog" answer was CACHED FOREVER (the exception path wrote None
# into the memo — a catalog that appeared a minute later stayed
# silent for the process lifetime). The lookup is ONE connection for
# the whole log batch (a single IN (...) query per 500 codes), its
# busy timeout is the hint's own 0.25s (a diagnostic must never stall
# the quote path), and only REAL answers are memoized — an exception
# answer is not cached at all, so the next log event asks again.
_B3_CATALOG_HINT: dict[str, str | None] = {}


def _b3_catalog_hints(tickers: list[str]) -> dict[str, str | None]:
    """[1.0.0.37] The batched B3-catalog identity of the codes the log
    loop is about to name (``{ticker: hint | None}``; only codes with a
    REAL answer join the memo — an unavailable catalog answers an
    EMPTY dict and stays askable). Never raises, never blocks: the
    whole batch shares one 0.25s-timeout read-only connection."""
    out: dict[str, str | None] = {}
    want: list[str] = []
    for t in tickers or []:
        key = str(t or "").strip().upper()
        if key and key in _B3_CATALOG_HINT:
            out[key] = _B3_CATALOG_HINT[key]
        elif key and key not in want:
            want.append(key)
    if not want:
        return out
    try:
        # [1.0.0.44] the catalog seam — external mode reads the server
        # [1.0.0.48] z.ai's F2 — THE ONE-ARG CONNECT (the 44 seam's own
        # twin bug, dead since 44 and ten lines from the GARE12 work):
        # the b3 api catalog's connect signature is
        # ``connect(table_name, read_only)`` — it derives the db path
        # itself — but this call handed it the THREE-arg base shape
        # (path, source, read_only), so every ask raised
        # ``connect() got multiple values for argument 'read_only'``
        # and the except swallowed it: the ticker hints (CrpnNm/
        # SgmtNm) never answered. The one-arg call is the catalog's
        # own contract.
        from data_sources.b3.api.catalog import connect as _api_connect
        conn = _api_connect("instruments")
        try:
            found: dict[str, Any] = {}
            for i in range(0, len(want), 500):
                chunk = want[i:i + 500]
                marks = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"SELECT TckrSymb, SgmtNm, CrpnNm FROM instruments "
                    f"WHERE TckrSymb IN ({marks})", chunk).fetchall()
                for r in rows:
                    found[str(r[0] or "").strip().upper()] = r
        finally:
            try:
                conn.close()
            except Exception:
                pass
    except Exception:
        return out      # no catalog / locked / wrong shape: no hint,
        # and NOTHING cached — the next log event asks again
    for key in want:
        row = found.get(key)
        if row is None:
            hint = "NÃO consta no catálogo B3 — confira o código"
        else:
            seg = str(row[1] or "").strip().lower()
            corp = str(row[2] or "").strip()
            bits = [b for b in (seg, corp) if b]
            if bits:
                hint = (f"no catálogo B3 como {' · '.join(bits)} — "
                        f"os provedores de cotação não cobrem este "
                        f"código")
            else:
                hint = ("no catálogo B3 — os provedores de cotação não "
                        "cobrem este código")
        _B3_CATALOG_HINT[key] = hint
        out[key] = hint
    return out


def _b3_catalog_hint(tk: str) -> str | None:
    """The single-code twin (kept for the callers/tests that ask one
    code) — rides the batched lookup under the hood."""
    return _b3_catalog_hints([str(tk or "")]).get(
        str(tk or "").strip().upper())


# [v2.1.15.1] the cap was a silent truncation all along (deepseek 2 +
# mistral F1 + claude 6): a 41st held ticker never entered the walk
# and never rode ``missing`` either — "no quote" was indistinguishable
# from "never asked". It is a CHUNK size now: the whole book walks
# (the Yahoo futures in chunks of this size, the TradingView batch in
# chunked POSTs), all inside the same 15s whole-call budget.
_B3_MAX = 40

# [1.0.0.57] THE SUBMIT GATE'S OWN KNOB (z.ai's P3 on the 56
# reviews): the 0.25s floor lived as a magic number inside the
# chunk loop, so the dev-loop straggler pin could shrink _TIMEOUT
# and _DEADLINE but NOT the gate itself — the pin's submit window
# held only ~0.10s of machine-speed margin (yahoo_left ≈ 0.34 vs
# the 0.25 gate) and a contended scheduler could flake it. The pin
# shrinks all three knobs TOGETHER now; production keeps 0.25.
_SUBMIT_FLOOR = 0.25


def _yahoo_b3(tk: str) -> tuple[dict[str, Any] | None, str | None]:
    """One B3 ticker's LIVE read on the shared Yahoo session.

    range=1d — meta carries the session's own high/low (the ⭐ table's
    Mín/Máx (dia) columns stay the LIVE session's, not yesterday's)
    and chartPreviousClose IS the previous session close (the honest
    prev for an intraday read; the 5d-window caveat in _yahoo's own
    docstring does not apply on a 1-day window).
    """
    op = _yahoo_opener()
    last_err: str | None = None
    for attempt in range(2):
        for host in ("query1", "query2"):
            url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/"
                   f"{tk}.SA?range=1d&interval=1d")
            try:
                data = json.loads(op.open(url, timeout=_TIMEOUT)
                                  .read().decode("utf-8", errors="replace"))
                res = (data.get("chart", {}).get("result") or [{}])[0]
                meta = res.get("meta", {})
                price = meta.get("regularMarketPrice")
                if price is None:
                    last_err = "sem regularMarketPrice"
                    continue
                prev = meta.get("chartPreviousClose")
                ts = meta.get("regularMarketTime")
                refdate = ""
                as_of = None
                if isinstance(ts, (int, float)) and ts > 0:
                    _dt = datetime.fromtimestamp(
                        float(ts), tz=timezone(timedelta(hours=-3)))
                    refdate = _dt.date().isoformat()
                    as_of = _dt.isoformat(timespec="minutes")
                opens = ((res.get("indicators", {}).get("quote")
                          or [{}])[0].get("open") or [])
                return ({"ticker": tk,
                         "close": float(price),
                         "prev_close": (float(prev)
                                        if prev not in (None, 0) else None),
                         "day_high": (float(meta["regularMarketDayHigh"])
                                      if meta.get("regularMarketDayHigh")
                                      else None),
                         "day_low": (float(meta["regularMarketDayLow"])
                                     if meta.get("regularMarketDayLow")
                                     else None),
                         "open": (float(opens[0])
                                  if opens and opens[0] else None),
                         "refdate": refdate,
                         "live": True,
                         "source": "yahoo", "as_of": as_of}, None)
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code}"
                if e.code == 429 and attempt == 0:
                    op = _yahoo_opener(refresh=True)
                    break
            except Exception as e:
                last_err = type(e).__name__
    return None, last_err


def b3_quotes(tickers: list[str], ttl: float | None = None,
              deadline: float | None = None,
              origin_by_ticker: dict[str, str] | None = None) -> dict:
    """LIVE quotes for B3 tickers — quotes_for()'s own row shape.

    Chain: Yahoo ``{TK}.SA`` (parallel, cookie-bootstrapped) → the
    TradingView scanner batch (``BMFBOVESPA:{TK}`` — one POST for every
    Yahoo miss; close + change only, so high/low/open degrade to None
    and the caller keeps the base row's own). 60s positive / 120s
    negative per-ticker caches, the same 15s whole-call budget and
    never-raises contract as quotes().

    [v2.1.15.3] ``deadline`` — an optional SHORTER whole-call budget
    (the Painel's overlay walk uses one: the EOD snapshot answers
    underneath, so a bounded 8s wait beats a stalled 15s paint).
    [v2.1.15.3] F1+F5 (openai/mistral) — a CANCELLED future is not a
    provider failure (``cancel_futures`` drops the never-started queue
    tail; it never negative-caches), and Yahoo's chunk waits are
    capped to leave TradingView its own slice of the budget.
    [v2.1.15.4] F1 — the reserve is capped at half the budget and the
    Yahoo gate is a 0.25s floor, so BOTH providers get a real window on
    a short-budget call (v2.1.15.3's flat 5s reserve let the 8s Painel
    walk start ZERO Yahoo chunks — TV-only, silently).
    [1.0.0.38] ``origin_by_ticker`` — the caller's own answer to "why
    is the walk asking for this name?" (the user's GARE12 report: a
    code that is in NO book still rides the Painel's re-pricing pool,
    and the failure line never said which pool asked). A
    ``{ticker: label}`` map rides the NEGATIVE log line — "pedido
    por: {label}" — so the report names its own requester; the book
    walk keeps its own "está no book via" echo and passes nothing.
    """
    wanted: list[str] = []
    seen: set[str] = set()
    for t in tickers or []:
        tk = str(t or "").strip().upper()
        if tk and tk not in seen:
            seen.add(tk)
            wanted.append(tk)
    if not wanted:
        return {"status": "ok", "symbols": [], "missing": []}
    ttl = _B3_TTL if ttl is None else max(0.0, float(ttl))

    now = time.monotonic()
    fresh: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    parked: list[tuple[str, tuple]] = []
    with _lock:
        for tk in wanted:
            hit = _B3_CACHE.get(tk)
            if hit and now - hit[0] < ttl:
                fresh[tk] = hit[1]
                continue
            neg = _B3_NEG.get(tk)
            if neg and now - neg[0] < _b3_neg_window(
                    neg[2] if len(neg) > 2 else 1):
                parked.append((tk, neg))
                continue
            to_fetch.append(tk)
    if to_fetch:
        t0 = time.monotonic()
        # [1.0.0.34] THE REQUEST GENERATION (openai's P2-3 + deepseek's
        # P2-4): this call bumps every fetched ticker's generation —
        # its own results (success or failure, straggler or not)
        # carry it, and publication is refused once a NEWER request
        # owns the ticker. The fetch-start ``t0`` also becomes the
        # positive row's own stamp (deepseek's note: a 15s straggler
        # used to extend a 60s TTL by its own lag — the row now
        # expires 60s after the OBSERVATION, not the landing).
        with _lock:
            _b3_gen = {tk: _B3_REQ.get(tk, 0) + 1 for tk in to_fetch}
            _B3_REQ.update(_b3_gen)

        def _b3_done(tk: str, res: tuple,
                     gen: int | None = None) -> None:
            row, diag = res
            with _lock:
                if row:
                    # [1.0.0.36] THE LAST-SUCCESS RULE (see _B3_OK's
                    # own note — claude 2's P2 + openai's Q2): a SUCCESS
                    # drops only when a strictly NEWER SUCCESS already
                    # published — real data beats a newer failure's "I
                    # found nothing" (the 1.0.0.33-35 newest-verdict
                    # rule lost the good price to a request that never
                    # got one). A success ALWAYS clears the negative
                    # park and the log-dedup key.
                    if gen is not None and gen < _B3_OK.get(tk, 0):
                        return
                    # [v2.1.15.1] deepseek 7: variation_pct rides the
                    # CACHED row too (the returned copy used to carry
                    # a field the cache never did — a future reader of
                    # the cache got a row missing what the docstring
                    # promises).
                    v, p = row.get("close"), row.get("prev_close")
                    row = dict(row)
                    row["variation_pct"] = (
                        (v / p - 1.0) * 100.0
                        if v is not None and p not in (None, 0) else None)
                    _B3_CACHE[tk] = (t0, row)
                    if gen is not None:
                        _B3_OK[tk] = max(gen, _B3_OK.get(tk, 0))
                    # [1.0.0.37] a SUCCESS also retires the failure-half
                    # stamp (minimax's P1-2): the next failure is a fresh
                    # chain's verdict, never a straggler the gate owes an
                    # answer to.
                    _B3_FAIL.pop(tk, None)
                    # [1.0.0.39] a SUCCESS also retires the terminal
                    # phase stamp (the phase order rides the failure
                    # chain — a fresh chain starts unconstrained).
                    _B3_TERM.pop(tk, None)
                    # [1.0.0.48] …and the PERSISTED terminal verdict:
                    # the disk set's 7-day filter never outlives the
                    # code's own quotability (deepseek's P3-4 tail —
                    # the forget rides the next flush)
                    _B3_TERM_DEL.add(str(tk).upper())
                    _B3_REQ_ORIGIN.pop(tk, None)
                    # [v2.1.15.3] F1 (openai F1/mistral F1) — a SUCCESS
                    # also clears the ticker's negative-cache entry: the
                    # old flow left a stale _B3_NEG alive under the
                    # 60s positive row, and once THAT expired the
                    # 120s-old "failed" verdict silently suppressed
                    # the next refreshes of a name that IS answering.
                    _B3_NEG.pop(tk, None)
                    _B3_LOGGED.pop(tk, None)
                else:
                    # [1.0.0.33] the failure publication moved to the
                    # module-level seam (the two-sided straggler guard
                    # + the [1.0.0.32] escalating ladder, one
                    # behaviorally testable seam). The LOCKED twin —
                    # this closure already owns _lock (threading.Lock
                    # is not reentrant; the public wrapper would
                    # deadlock right here). [1.0.0.34] the request's
                    # generation rides along (a late failure must not
                    # park over a NEWER attempt either).
                    _b3_neg_publish_locked(tk, diag, gen=gen)

        def _b3_yahoo(tk: str) -> tuple[dict[str, Any] | None, list[str]]:
            row, err = _yahoo_b3(tk)
            if row:
                return row, []
            return None, [f"yahoo failed: {err}"] if err else []

        # [v2.1.15.1] F6 (openai P1 + deepseek 1 + claude 5): the
        # timeout branch used to drop the stragglers on the floor — a
        # slow Yahoo answer that landed after the 15s budget never
        # passed through _b3_done, so the next 60s refresh re-paid the
        # same slow fetch. Every future now carries the done callback
        # (the quotes() chain's own _parallel discipline): a straggler
        # that lands publishes itself into the cache in the background.
        # [v2.1.15.3] F1 (openai F1/mistral F1) — a CANCELLED future is
        # NOT a provider failure: ``cancel_futures=True`` drops the
        # queued-never-started tail, and that tail must stay eligible
        # for the next refresh (the old branch wrote a 120s _B3_NEG
        # entry for a ticker Yahoo was never asked about, plus a false
        # failure line in the log). Only a real result publishes — the
        # exact semantics the intraday twin already had.
        def _straggler(fut, _tk: str, _gen: int | None = None) -> None:
            try:
                if fut.cancelled() or fut.exception() is not None:
                    return
                _b3_done(_tk, fut.result(), gen=_gen)
            except Exception:                     # noqa: BLE001
                pass

        ex = ThreadPoolExecutor(max_workers=_MAX_WORKERS)
        futs: dict[Any, str] = {}
        # [v2.1.15.3] F5 (openai P2) — RESERVE TradingView's slice: the
        # whole-call budget minus one TV POST (_TIMEOUT + margin). The
        # Yahoo chunk waits are capped to THAT reserve-adjusted budget,
        # so a slow Yahoo chunk can no longer consume the entire
        # deadline and starve the fallback (the chain degenerating into
        # Yahoo-only exactly when the fallback mattered most).
        # [v2.1.15.4] F1 (openai F1 + deepseek 1 + mistral F1 — all
        # three, mistral PROVED it by direct execution) — the v2.1.15.3
        # arithmetic NEVER let Yahoo start on the Painel's 8s budget:
        # tv_reserve was a flat 5s, so yahoo_left = 8 − 5 = 3 ≤ _TIMEOUT
        # (4s) and the chunk loop broke BEFORE submitting a single Yahoo
        # future — the walk was silently TradingView-only. Two changes:
        # (a) the reserve is capped at HALF the budget (a short call
        # splits its window evenly instead of handing the fallback a
        # fixed 5s majority), and (b) the break gate is a small floor,
        # not a full _TIMEOUT — a chunk's waits are already capped to
        # yahoo_left, so submitting while any useful window remains
        # never eats the TV reserve (the wait stops AT it), and the
        # futures that outlive the window ride the straggler callback
        # into the cache for the next refresh. Yahoo gets its shot on
        # EVERY budget again.
        budget = _DEADLINE if deadline is None else max(float(deadline),
                                                       2 * _TIMEOUT)
        tv_reserve = min(_TIMEOUT + 1.0, budget / 2.0)
        # [1.0.0.32] the CONSUMED set — every future the as_completed
        # loop already published (a future add_done_callback receives
        # AFTER completion fires the callback IMMEDIATELY, so the
        # straggler installer below used to re-publish every already-
        # processed result — invisible while _B3_NEG was a plain
        # overwrite, a double-strike now that the entry counts).
        _b3_consumed: set[str] = set()
        try:
            # [v2.1.15.2] F2 (openai P2) — BOUNDED CHUNK EXECUTION: each
            # Yahoo chunk submits, waits its slice of the SHARED deadline,
            # then the next — a 200-ticker book no longer queues every
            # chunk's futures BEFORE the first wait (the old loop submitted
            # the whole universe at once; only _MAX_WORKERS ran, the rest
            # piled in the executor queue and kept firing network calls
            # AFTER the response returned). The deadline bounds the WHOLE
            # walk; a chunk that doesn't fit the remaining budget is never
            # submitted — its tickers fall to the TV fallback / missing.
            for i in range(0, len(to_fetch), _B3_MAX):
                chunk = to_fetch[i:i + _B3_MAX]
                # Yahoo's own remaining budget — the FULL deadline minus
                # the TV reserve (the fallback keeps its window).
                # [v2.1.15.4] F1 — the gate is a _SUBMIT_FLOOR-sized
                # FLOOR ([1.0.0.57] the module knob, 0.25s in
                # production), not a whole _TIMEOUT: the chunk's wait
                # is capped to min(remaining, yahoo_left) below, so
                # the reserve is structurally protected and Yahoo may
                # START whenever any useful window is left (see the
                # F1 note above).
                yahoo_left = (budget - tv_reserve
                              - (time.monotonic() - t0))
                remaining = budget - (time.monotonic() - t0)
                if yahoo_left <= _SUBMIT_FLOOR:
                    break            # budget spent — TradingView gets the rest
                for tk in chunk:
                    futs[ex.submit(_b3_yahoo, tk)] = tk
                chunk_set = set(chunk)
                try:
                    for fut in as_completed(
                            [f for f, t in futs.items() if t in chunk_set],
                            timeout=min(max(remaining, 0.001),
                                        max(yahoo_left, 0.001))):
                        tk = futs[fut]
                        try:
                            res = fut.result()
                        except Exception as e:      # noqa: BLE001
                            res = (None, [f"worker error: {type(e).__name__}"])
                        if res[0]:
                            fresh[tk] = res[0]
                        _b3_done(tk, res, gen=_b3_gen.get(tk))
                        _b3_consumed.add(tk)
                except TimeoutError:
                    break          # the chunk's slow tail → stragglers below
            # [v2.1.15.2] EVERY unserved future gets the straggler
            # callback (the v2.1.15.1 fix only attached them in the
            # TimeoutError branch — a chunk that broke on the budget
            # guard left its in-flight futures with no callback, so a
            # late Yahoo answer never cached). Installed unconditionally
            # now: a straggler that lands publishes itself into the cache
            # in the background regardless of which branch ended the walk.
            for fut, tk in futs.items():
                if tk not in fresh and tk not in _b3_consumed:
                    # [1.0.0.34] the straggler carries its request's
                    # generation (a default parameter cannot reference
                    # another parameter — the gen is bound here, per
                    # future, exactly like the ticker).
                    _g = _b3_gen.get(tk)
                    fut.add_done_callback(
                        lambda f, _tk=tk, _g=_g: _straggler(f, _tk, _g))
        finally:
            # [v2.1.15.2] mistral F5 — cancel the QUEUED tail (futures
            # that never started) instead of letting them fire network
            # calls in the background after the response returned.
            # cancel_futures is 3.9+; a defensive fallback covers older
            # runtimes (the sandbox is 3.11, but the code travels).
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except TypeError:          # pragma: no cover — <3.9
                ex.shutdown(wait=False)

        # ── the TradingView batch — chunked POSTs for the Yahoo misses
        # ([v2.1.15.1] the whole book walks — never a silent tail cut;
        # [v2.1.15.3] F5: the reserve above GUARANTEES this window;
        # [v2.1.15.4] F1 — the gate is 1.5s, not a whole _TIMEOUT: a
        # TV scanner POST answers in ~1s, so requiring a full 4s left
        # could skip the fallback entirely on a short budget whose
        # Yahoo window was used to the last tick — the inverse
        # starvation. Starting a POST with ≥1.5s left keeps the
        # fallback's own shot on EVERY budget; a rare slow POST may
        # overshoot the SOFT budget, once per memo cycle.)
        tv_need = [tk for tk in to_fetch if tk not in fresh]
        while tv_need and budget - (time.monotonic() - t0) > 1.5:
            chunk, tv_need = tv_need[:_B3_MAX], tv_need[_B3_MAX:]
            tv_syms = [f"BMFBOVESPA:{tk}" for tk in chunk]
            tv_rows, tv_err = _tradingview_batch(tv_syms)
            if tv_err:
                _log(f"tradingview B3 failed ({len(tv_syms)} tickers): "
                     f"{tv_err}")
            # [1.0.0.34] THE SESSION STAMP RIDES THE CHUNK, NOT THE
            # ROW (the 1.0.0.34 fresh-seam sweep's P3): the stamp is
            # identical for every ticker of the walk — one SQLite
            # open + one indexed MAX(refdate) per CHUNK, not one per
            # ticker (a 40-ticker book paid 40 identical opens per
            # TTL expiry; the connect-open is the exact Windows/AV
            # hold class this repo treats as first-class).
            _obs = _br_session_date() if not tv_err else None
            for tk in chunk:
                hit = (tv_rows.get(f"BMFBOVESPA:{tk}")
                       if not tv_err else None)
                if hit:
                    # [v2.1.15.1] refdate None (mistral F3): "" is not
                    # None — the portfolio merge would WIPE the base
                    # row's synced refdate ("" reads back as falsy) and
                    # the price-alert table lost its legit quote date.
                    # None means "this fallback doesn't own the key" —
                    # the merge keeps the base row's own value.
                    # [1.0.0.33] THE OBSERVATION DATE REPLACES THE
                    # BLANK (openai's P2-3 on the 1.0.0.32 reviews):
                    # the 1.0.0.32 fail-closed session guard on the
                    # portfolio overlay requires a live DATE whenever
                    # the base row has one — a refdate-None TV row was
                    # structurally rejected for every normal portfolio
                    # row, silently disabling one of the two live
                    # providers. The scanner answer carries no session
                    # column, but the OBSERVATION is trustworthy: the
                    # price answered THIS request, seconds ago, and a
                    # price observed now can never belong to a session
                    # OLDER than any synced base (base dates are ≤
                    # today).
                    # [1.0.0.34] THE SESSION OF RECORD, NOT THE
                    # CALENDAR DAY (openai's P2 + deepseek's P2-5 on
                    # the 1.0.0.33 reviews): the calendar stamp labeled
                    # a Saturday fetch with Saturday while the scanner
                    # was serving Friday's close — a stale price
                    # reading as current. cotahist's own last session
                    # (≤ today) is the honest stamp: the closed
                    # market's answer belongs to that session, and no
                    # base row (a cotahist read itself) can post-date
                    # it — the guard's stale-safety now holds on both
                    # ends. (The stamp itself was computed once per
                    # CHUNK above — see the [1.0.0.34] note there.)
                    # [1.0.0.35] THE PROVENANCE LIMIT, WRITTEN WHERE
                    # IT LIVES (openai's P2-4 on the 1.0.0.34 reviews
                    # — "the most important remaining live-quote
                    # correctness issue", adjudicated as DOCUMENTED,
                    # deferred as a DESIGN): the session date is
                    # EXCHANGE-WIDE, the quote is per ticker. Two
                    # directions, both bounded and both disclosed:
                    # (a) an illiquid ticker whose last trade was
                    # sessions ago is stamped with the LATEST session
                    # (overstated — the scanner serves its own last
                    # close, and the portfolio guard accepts it as
                    # newer than an older base row; the guard's `>=`
                    # gate makes this safe but the DATE is not the
                    # ticker's own trade date); (b) a cotahist sync
                    # 3 days behind stamps a genuinely current quote
                    # with the older session (understated —
                    # conservative). The scanner answer carries NO
                    # per-symbol timestamp to do better with; a real
                    # fix needs a per-symbol provider provenance
                    # state (openai's date_unverified) — deferred
                    # with the evidence in the release notes. The
                    # Yahoo leg above carries its OWN per-quote
                    # regularMarketTime and is not affected.
                    row = {"ticker": tk,
                           "close": hit.get("value"),
                           "prev_close": hit.get("prev_close"),
                           "day_high": None, "day_low": None,
                           "open": None, "refdate": _obs, "live": True,
                           "source": "tradingview",
                           "as_of": hit.get("as_of") or _obs}
                    fresh[tk] = row
                    _b3_done(tk, (row, []), gen=_b3_gen.get(tk))
                else:
                    # [1.0.0.36] THE TV MISS PUBLISHES ITS HALF (the
                    # user's GARE12 report — "still dont know why
                    # GARE12 is being logged everytime"): a code the
                    # Yahoo leg missed AND the TradingView batch
                    # returned no row for used to leave the failure
                    # STORY unpublished (only the Yahoo straggler's
                    # line ever landed, and on a lapsed budget not
                    # even that) — the final line then read the
                    # generic "nenhuma fonte respondeu".
                    # [1.0.0.37] THE VERDICT CLAIMS ONLY WHAT RAN
                    # (mistral's F2 + openai's P2-2 + minimax's P3-4,
                    # all executed against 1.0.0.36): the 1.0.0.36
                    # branch published the terminal "nenhuma fonte
                    # cota este código (yahoo sem dados · tradingview
                    # sem dados)" for EVERY miss — including a TV
                    # transport FAILURE (tv_err), where the honest
                    # story is "the provider is DOWN, will retry", and
                    # a budget-skipped Yahoo leg, where Yahoo was
                    # never asked at all. Three honest shapes now:
                    #   · tv_err → a transient-outage story (never
                    #     "the sources do not carry this code", and no
                    #     catalog-hint "não cobrem este código" rides
                    #     an outage);
                    #   · both legs answered and missed → the terminal
                    #     verdict (the GARE12 class — a rights token
                    #     the free providers genuinely do not quote);
                    #   · TV answered, Yahoo never asked (the budget
                    #     gate skipped its chunk) → the verdict names
                    #     ONLY the leg that answered.
                    _yh_story = None
                    with _lock:
                        _yneg = _B3_NEG.get(tk)
                        _yh_story = (_yneg[1] if _yneg and len(_yneg) > 1
                                     else None)
                    if tv_err:
                        _b3_done(tk, (None, [
                            f"tradingview indisponível: "
                            f"{str(tv_err)[:80]}"]),
                                 gen=_b3_gen.get(tk))
                    elif (_yh_story or "").startswith("yahoo failed"):
                        _b3_done(tk, (None, ["nenhuma fonte cota este "
                                             "código (yahoo sem dados · "
                                             "tradingview sem dados)"]),
                                 gen=_b3_gen.get(tk))
                    else:
                        _b3_done(tk, (None, ["nenhuma fonte cota este "
                                             "código (tradingview sem "
                                             "dados)"]),
                                 gen=_b3_gen.get(tk))
        # [1.0.0.37] THE LOG PASS — deduped per (rung, story-class) with
        # the catalog hints fetched as ONE batch up front (openai's
        # P2-2: the 1.0.0.36 loop opened the instruments db per
        # ticker inside the line build — sequential, after the budget,
        # each on the catalog's shared 5s busy timeout). The hint
        # lookup runs BEFORE the loop, once, on the codes that will
        # actually log.
        _to_log_tk: list[str] = []
        _to_log_why: list[tuple[str, str, str]] = []
        for tk in to_fetch:
            if tk not in fresh:
                _neg = _B3_NEG.get(tk)
                why = (_neg[1] if _neg and len(_neg) > 1
                       else "nenhuma fonte respondeu")
                # [1.0.0.32] THE WAIT HINT rides the line (the user's
                # "keeps trying" report): the report now says WHEN the
                # next attempt happens, so a backed-off dead code reads
                # as intentional quiet, not a stuck loop.
                _w = _b3_neg_window(
                    _neg[2] if _neg and len(_neg) > 2 else 1)
                _wait = (f"{_w / 60.0:.0f} min" if _w < 3600.0
                         else f"{_w / 3600.0:.0f} h")
                # [1.0.0.36] THE LOG DEDUP + THE CATALOG HINT (the
                # user's GARE12 report): the line fires only when the
                # story CHANGED, and a code the B3 catalog itself
                # doesn't list (or lists as a non-quotable segment)
                # says so in the line — "why is this ticker failing"
                # answered where the user reads it.
                # [1.0.0.37] THE KEY IS THE RUNG + THE STORY CLASS
                # (minimax's P2-3): the raw diagnostic is VOLATILE
                # (the Yahoo error text changes per attempt) and every
                # variation used to be a new key — the dedup now rides
                # the ladder rung plus a two-value story class
                # (terminal "does not carry this code" vs transport
                # failure), and the full text stays in the line.
                _fails = (_neg[2] if _neg and len(_neg) > 2 else 1)
                _class = ("sem-cotação"
                          if why.startswith("nenhuma fonte cota")
                          else "falha")
                _key = (_class, _fails)
                # [1.0.0.39] THE REQUESTER IS PART OF THE STORY NOW
                # (claude 2's P2-2 on the 1.0.0.38 reviews: the Carteira
                # walk passes no origin map, and a line logged by the
                # unlabeled walk SILENCED the Painel's labeled line for
                # the same rung — the dedup answered "who asked" with
                # "the first one who spoke"). A NEW non-empty label
                # re-logs the rung (labeled beats unlabeled, a new pool
                # beats the old one); an unlabeled walk never re-logs
                # over a labeled line (no flapping between walks).
                _origin = ((origin_by_ticker or {}).get(tk) or "").strip()
                # [1.0.0.37] THE DEDUP READS/WITES UNDER _lock (mistral's
                # F5): a straggler SUCCESS pops _B3_LOGGED under the
                # lock while this loop wrote it bare — one stale line
                # for a code that just answered. The check-and-set is a
                # single locked section now; the hint/print stay out.
                with _lock:
                    if (_B3_LOGGED.get(tk) == _key
                            and not (_origin
                                     and _origin != _B3_REQ_ORIGIN.get(tk, ""))):
                        continue      # same rung, same story, same
                        # requester (or the quiet unlabeled walk) — quiet
                    _B3_LOGGED[tk] = _key
                    if _origin:
                        _B3_REQ_ORIGIN[tk] = _origin
                _to_log_tk.append(tk)
                _to_log_why.append((why, _wait, _class))
        if _to_log_tk:
            _hints = _b3_catalog_hints(_to_log_tk)
            for _lt, (_why, _wait, _class) in zip(_to_log_tk,
                                                  _to_log_why):
                # the hint speaks ONLY on the terminal verdict — a
                # transport outage must not read "os provedores de
                # cotação não cobrem este código" (the catalog says
                # what the code IS, not whether the provider is up)
                _hint = (_hints.get(_lt)
                         if _class == "sem-cotação" else None)
                if _hint:
                    _why = f"{_why} · {_hint}"
                # [1.0.0.38] THE REQUESTER RIDES THE LINE (the user's
                # GARE12 report: "why im trying to fetch that ticker,
                # since its not on my carteiras, not in my favoritos?" —
                # the walk's failure line never named the pool that
                # asked). A caller that knows its own pools passes the
                # {ticker: label} map and the line answers itself.
                _origin = ((origin_by_ticker or {}).get(_lt) or "").strip()
                if _origin:
                    _why = f"{_why} · pedido por: {_origin}"
                _log(f"{_lt} (B3) — todas as fontes falharam (failed): "
                     f"{_why} · tenta de novo em {_wait}")

        # [1.0.0.39] THE PARKED REQUESTER LINE (openai's P3-1 on the
        # 1.0.0.38 reviews): a ticker inside its _B3_NEG park window
        # never joins to_fetch, so the log pass above never saw it — a
        # NEW pool asking for an already-parked name stayed silent and
        # "pedido por" answered only whoever asked FIRST. A walk that
        # carries an origin map now gets one requester-change line per
        # NEW label, without re-fetching a single provider (the park
        # window itself is untouched — this is a diagnostic, not a
        # re-ask). [1.0.0.39-b] THE PASS MOVED OUT OF ``if to_fetch:``
        # (the pin's own catch): a walk asking ONLY for parked names —
        # the Painel's single-ticker re-pricing pool, the user's own
        # GARE12 shape — has to_fetch EMPTY, and the pass sat inside
        # the fetch block: the one requester the feature was built for
        # was the one shape it never ran on.

    for _ptk, _pneg in parked:
        _porigin = ((origin_by_ticker or {}).get(_ptk) or "").strip()
        if not _porigin:
            continue      # the unlabeled walks stay quiet, as ever
        with _lock:
            if _B3_REQ_ORIGIN.get(_ptk, "") == _porigin:
                continue
            _B3_REQ_ORIGIN[_ptk] = _porigin
        _pwhy = (_pneg[1] if _pneg and len(_pneg) > 1
                 else "sem cotação")
        _pw = _b3_neg_window(
            _pneg[2] if _pneg and len(_pneg) > 2 else 1)
        _pwait = (f"{_pw / 60.0:.0f} min" if _pw < 3600.0
                  else f"{_pw / 3600.0:.0f} h")
        _log(f"{_ptk} (B3) — ainda sem cotação (cache negativa — "
             f"os provedores não são re-perguntados): {_pwhy} · "
             f"pedido por: {_porigin} · tenta de novo em {_pwait}")

    def _var(row: dict[str, Any]) -> dict[str, Any]:
        v, p = row.get("close"), row.get("prev_close")
        row["variation_pct"] = (
            (v / p - 1.0) * 100.0
            if v is not None and p not in (None, 0) else None)
        return row

    out = [_var(dict(fresh[tk])) for tk in wanted if tk in fresh]
    missing = [tk for tk in wanted if tk not in fresh]
    return {"status": "ok", "symbols": out, "missing": missing}


# ── [v2.1.15] INTRADAY SERIES — the 📅 Diário chart's own fetch ────────────
# The user's ask: "now that we get LIVE quotes for carteira we can set a
# chart to follow how carteira evolves intra day and by patrimonio we
# can calculate and compare with IBOV and SP500". One Yahoo chart call
# per symbol (range=1d, 15-minute bars) — the symbols are FULL Yahoo
# tickers ("PETR4.SA", "^BVSP", "^GSPC"); the caller (portfolio_perf.
# intraday_report) samples the qty×close grid and the index twins.

_INTRADAY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_INTRADAY_TTL = 60.0


def intraday_series(symbols: list[str], interval: str = "15m",
                     rng: str = "1d") -> dict:
    """Today's intraday close series per Yahoo symbol (never raises).

    Returns::

        {"status": "ok",
         "series": {"PETR4.SA": {"date": "2026-12-08",
                                  "prev_close": 41.78,
                                  "times": ["10:00", …],   # BRT HH:MM
                                  "closes": [41.85, …]},
                    "^BVSP": {…}},
         "missing": ["HGLG11.SA"]}      # the honest misses

    60s per-symbol cache (the pane's own auto-refresh cadence); a
    market-closed day still answers the LAST session's bars (Yahoo
    serves range=1d as the last trading day) — the caller names the
    session date from the payload's own ``date``.

    [1.0.0.48] ``rng`` JOINS THE CONTRACT — the Mensal pane's
    INTRAMENSAL read rides ``range=1mo`` (the whole month's 15m bars,
    one call per symbol); the default ``1d`` keeps the Diário's own
    today shape unchanged. Every series carries ``dates`` now (the
    per-bar ISO date the month walk reads; a "1d" series answers the
    one date it always did). The cache key is (sym, rng, interval) —
    a "1mo" answer never serves a "1d" ask.
    """
    _OK_RNG = ("1d", "5d", "1mo", "3mo", "6mo", "1y", "2y",
               "5y", "10y", "ytd", "max")
    if rng not in _OK_RNG:
        rng = "1d"
    wanted: list[str] = []
    seen: set[str] = set()
    for s in symbols or []:
        sym = str(s or "").strip()
        if sym and sym not in seen:
            seen.add(sym)
            wanted.append(sym)
    if not wanted:
        return {"status": "ok", "series": {}, "missing": []}
    interval = interval if interval in ("1m", "5m", "15m", "30m",
                                         "60m", "1h") else "15m"

    def _fetch(sym: str) -> tuple[dict[str, Any] | None, str | None]:
        op = _yahoo_opener()
        for host in ("query1", "query2"):
            url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/"
                   + urllib.parse.quote(sym)
                   + f"?range={rng}&interval={interval}")
            try:
                data = json.loads(op.open(url, timeout=_TIMEOUT)
                                  .read().decode("utf-8", errors="replace"))
                res = (data.get("chart", {}).get("result") or [{}])[0]
                meta = res.get("meta", {})
                stamps = res.get("timestamp") or []
                closes = (((res.get("indicators", {}).get("quote")
                            or [{}])[0].get("close")) or [])
                if not stamps or not closes:
                    return None, "sem barras intraday"
                times: list[str] = []
                vals: list[float] = []
                dates: list[str] = []      # [1.0.0.48] the per-bar day
                for ts, c in zip(stamps, closes):
                    if c is None:
                        continue
                    _dt = datetime.fromtimestamp(
                        float(ts), tz=timezone(timedelta(hours=-3)))
                    times.append(_dt.strftime("%H:%M"))
                    dates.append(_dt.date().isoformat())
                    vals.append(float(c))
                if not vals:
                    return None, "barras nulas"
                d = meta.get("regularMarketTime")
                refdate = ""
                if isinstance(d, (int, float)) and d > 0:
                    refdate = datetime.fromtimestamp(
                        float(d), tz=timezone(timedelta(hours=-3))
                    ).date().isoformat()
                prev = meta.get("chartPreviousClose")
                return ({"date": refdate,
                         "prev_close": (float(prev)
                                        if prev not in (None, 0) else None),
                         "times": times, "dates": dates,
                         "closes": vals}, None)
            except Exception as e:
                last = f"{type(e).__name__}: {e}"[:80]
        return None, last

    now = time.monotonic()
    out: dict[str, dict[str, Any]] = {}
    to_fetch: list[str] = []
    with _lock:
        for sym in wanted:
            ckey = (sym, rng, interval)   # [1.0.0.48] the range rides
            hit = _INTRADAY_CACHE.get(ckey)
            if hit and now - hit[0] < _INTRADAY_TTL:
                out[sym] = hit[1]
            else:
                to_fetch.append(sym)
    if to_fetch:
        t0 = time.monotonic()

        def _intraday_straggler(fut, _sym: str) -> None:
            # [v2.1.15.2] F2 (mistral P2) — mirror b3_quotes' done-callback
            # discipline: a slow Yahoo chart answer that lands AFTER the
            # 15s budget publishes itself into _INTRADAY_CACHE in the
            # background, so the next 60s auto-refresh doesn't re-pay the
            # same slow fetch (the exact loop the v2.1.15.1 fix closed for
            # b3_quotes but left open here — the bare ``except: pass``
            # dropped every straggler on the floor).
            try:
                if fut.cancelled() or fut.exception() is not None:
                    return
                row, _err = fut.result()
                if row:
                    with _lock:
                        _INTRADAY_CACHE[(_sym, rng, interval)] = (
                            time.monotonic(), row)
            except Exception:                # noqa: BLE001
                pass

        ex = ThreadPoolExecutor(max_workers=_MAX_WORKERS)
        futs: dict[Any, str] = {}
        try:
            futs = {ex.submit(_fetch, sym): sym for sym in to_fetch}
            budget = _DEADLINE - (time.monotonic() - t0)
            for fut in as_completed(futs, timeout=max(budget, 0.001)):
                sym = futs[fut]
                try:
                    row, _err = fut.result()
                except Exception:                # noqa: BLE001
                    row = None
                if row:
                    out[sym] = row
                    with _lock:
                        _INTRADAY_CACHE[(sym, rng, interval)] = (
                            time.monotonic(), row)
        except TimeoutError:
            # [v2.1.15.2] stragglers cache in the background via their
            # callback — a slow ^GSPC fetch no longer re-pays every 60s.
            for fut, sym in futs.items():
                if sym not in out:
                    fut.add_done_callback(
                        lambda f, _sym=sym: _intraday_straggler(f, _sym))
        finally:
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except TypeError:          # pragma: no cover — <3.9
                ex.shutdown(wait=False)
    missing = [sym for sym in wanted if sym not in out]
    if missing:
        _log("intraday: sem série para " + ", ".join(missing))
    return {"status": "ok", "series": out, "missing": missing}

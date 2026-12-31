"""data_sources/b3/dividends/sync_engine.py -- Sync B3 dividends for a ticker.

Per-ticker JSON API (not paginated). Downloads cash dividends, stock
dividends, and subscription rights for a single company.

Flow:
  1. Build base64 params from ticker (first 4 chars = issuing company)
  2. GET API → JSON with cashDividends, stockDividends, subscriptions
  3. Parse + normalize dates (DD/MM/YYYY → YYYY-MM-DD)
  4. DELETE old data for this ticker + INSERT new
  5. Record sync_state

[1.0.0.8] THE BULK REPAIR — the user's report ("[b3_div] takes forever,
it goes individually. we need to fix those dbs, they must populate with
data"): the per-issuer fetch (GetListedSupplementCompany answers ~0.6s
per issuing ROOT — PETR serves PETR3/PETR4/PETR11's history at once)
now rides 6 parallel workers behind sync_all, every DB write serializes
through the module-level _WRITE_LOCK (dividends.db rides journal=delete
until the launcher's WAL pass touches it — 6 unguarded writers would
"database is locked"), and the universe is the instruments catalog's
share-class roots (~2,045 issuing roots — the whole market) unioned with
the tracked tickers + BDRX: one pass populates the full dividend history
(~80k rows, parity with the old agent-era database). See sync_all's
docstring for the whole story; sync()'s own docstring carries the
write-serialization half.

[1.0.0.8-fix] THE EMPTY-PAYLOAD CLASSIFICATION — live-verified
2026-12-17: B3 currently answers HTTP 200 with the 2-byte body '""'
for every issuer (upstream degradation).

[1.0.0.9] THE HONEST SPLIT (openai P2 — "a known upstream outage can
produce an all-green bulk sync"): the degraded '""' body is its OWN
verdict now — sync() answers "degraded" (counted in its own bucket,
never as ok), while a valid empty LIST stays "empty" (a real
no-dividend answer, ok as ever). An all-degraded bulk run reports
status "partial" with the degraded count — never the old
"ok / 2,045 ok / 0 errors" while nothing landed. THE IDENTITY FIX
(openai P1 — the round's top finding) rides with it: the bulk pass
stores every event under its OWN share-class ticker (the event ISIN
resolved through the instruments catalog), so the canonical
`WHERE ticker = ?` reads finally see the root-fetched data.

[1.0.0.10] THE END OF THE NEVER-ENDING WALK — the user's report
("[b3_div] never ends because it is trying every ticker, and its
slow … perhaps just try to fetch the tickers in the bridge? but
there are some BDRs and ETFs that have proventos"): the 1.0.0.8
universe walked the instruments catalog's EVERY root (~2,584 on the
user's machine — live 2026-12-17 the per-issuer API times out at
30s per call, so a dead source day = 2,584 × 30s ≈ never). Three
moves: (1) THE TARGETED UNIVERSE — tracked ∪ bridge ∪ acoes ∪ BDRX
∪ ETF roots (~500-700 issuers: the proventos-paying classes the
user named — bridge's CVM companies, the BDRX BDRs, the ETF roots
— never the whole 2,584-root catalog); (2) THE CIRCUIT BREAKER — 15
consecutive network ERRORs with no ok/empty/degraded in between
abort the remaining walk with the honest partial verdict (a timing-
out source stops the run in ~20s, not hours); (3) THE 8s TIMEOUT
(was 30 — the healthy API answers in <1s) + THE INCREMENTAL SKIP
(sync_all(force=False) — the SyncService's bulk dispatch default —
only fetches issuers whose root has no sync_state row or one older
than 24h; a same-day re-click re-fetches nothing) + THE __bulk_run__
MARKER (a no-op run still stamps the source fresh honestly).

[1.0.0.11] THE MARKER/FRESHNESS REPAIR (the 1.0.0.9+1.0.0.10 combined
review's P1 — "a partial or failed dividends run writes a marker that
makes the source look fresh"): the marker now stamps a timestamp ONLY
on a fully-OK run (ok with zero errors, zero degraded, no breaker); a
partial/error run writes the SAME marker row with an EMPTY synced_at
— the freshness probe (skills/_freshness's b3_dividends arm) reads
the LAST row, sees the failed marker, and answers "" so the source
reads STALE and the next startup/auto-sync/stale-only pass retries
it (the OK'd issuers keep their own fresh per-root rows, so the retry
only walks what failed — the incremental skip's own honesty).

[1.0.0.11] THE ROOT-IDENTITY REPAIR (the same review's P2 — "a
per-company sync can incorrectly mark the whole issuing root
fresh"): _root_last_sync now accepts ONLY the 4-character issuing-root
rows the BULK pass writes (PETR); a per-company full-ticker row
(PETR4 — 5+ chars) can never suppress the PETR root's bulk refresh
(the sibling classes PETR3/PETR11 keep their coverage). The
regression is pinned: a fresh PETR4 row + no PETR root row +
force=False still fetches PETR.

[1.0.0.11] THE BREAKER REPAIR (the same review's P2 — "degraded
resets the breaker even though it represents the outage" + "the
reported unattempted count is inaccurate"): (1) a DEGRADED answer no
longer resets the error streak — the mixed outage (error, error,
degraded, …) the user's machine actually served now trips on EITHER
15 consecutive not-ok results OR 15 consecutive degraded ones;
(2) LAZY SUBMISSION — the universe is no longer submitted upfront:
the pool keeps at most `workers` futures in flight and submits the
next issuer only as one completes, so at trip time "not started" is a
REAL number (never a queued future the cancel can't reach), and the
disclosure carries the three honest counts (completed · in_flight ·
not_started).

[1.0.0.14] THE NO-PROVENTOS WALK (the user's report: the OLD db's
universe starts with a wall of issuer roots the API does not know —
"0000", "0001", "0074"… — every one answering an HTTP error, so 15
consecutive not-oks trip the breaker at the SAME point on EVERY run:
"with that, that bd will never finish, lots of tickers dont have
proventos, it will always fail"). Two moves, both preserving the
breaker's own purpose (a DEAD source must still abort fast):
(1) HTTP 400/404 → "empty" — an issuer the endpoint itself does not
know is a real NO-DATA answer (the [] list's own semantics), never an
error; it counts as ok in the bulk verdict AND resets every streak.
(2) THE HALF-OPEN PROBE — when a streak DOES reach 15, one raw GET on
a known-liquid issuer asks the only question that matters: IS THE
SOURCE STILL ANSWERING? A probe that returns HTTP 200 with real
JSON means the source is alive and the streak was issuer-specific
(junk roots, not an outage) — the walk RESETS the streaks and
CONTINUES (the db finishes, every issuer attempted); a probe that
times out / answers 5xx / answers the known-degraded '""' body means
the source itself is down — the abort stays exactly as it was. The
same probe guards a SECOND streak — 15 consecutive HTTP-empties (the
"endpoint changed for everyone" signature a scheme change would
serve) — so an all-404 episode still aborts honestly while a junk
wall flows through. The result carries `probes` (how many
probe-revivals kept the walk alive).

[1.0.0.16] THE FRESH-INSTALL WALK (the user's report — three logs and
a diagnostic: a fresh dividends.db walks 790 ok / 102 degraded / 5
errors and the source still reads "Fontes jamais sincronizadas:
b3_dividends" over 8.1k rows, so EVERY restart re-walks it; the
13:35 walk then met a 15-error wall of roots like "0000", "2ª N",
"NÃO", "468-" — the seed tables' legacy junk; and "shouldnt it be
PETR3 and PETR4 and not PETR" on the probe's log line). Four moves:
(1) THE COMPLETED-WALK MARKER — the source-level stamp no longer
demands a PERFECT run: a walk that COMPLETED (breaker never fired)
with a healthy majority (ok ≥ degraded + errors) stamps fresh — the
walk did its job, and the unhealthy roots keep no row of their own,
so the incremental skip retries exactly them on the next pass. An
all-degraded walk (the source's own outage payload) or a breaker
abort (dead source) keeps the 1.0.0.11 poison row exactly as
designed.
(2) THE EMPTY ROOT'S OWN ROW — an HTTP 400/404 or [] answer (a REAL
no-data verdict) now writes its per-root sync_state row (0/0/0), so
the incremental skip treats it like any answered root: fresh for 24h
instead of re-fetched on EVERY walk (the junk wall burned one 8s
timeout per numeric root per run — the endpoint hangs on malformed
issuer codes).
(3) THE ROOT-SHAPE GATE — an issuing root is FOUR alphanumeric
characters with at least one letter (PETR, B3SA — a digit may ride
the stem); anything else the seed tables carry ("8011", "0000",
"2ª N", "NÃO", "468-" — legacy acoes/bridge rows) never joins the
walk, and the filtered count rides the result (`filtered_roots`).
(4) THE PROBE WEARS THE LIQUID TICKER — the probe asks with PETR4
(the name the user reads), whose issuing root PETR4[:4] = PETR builds
the SAME request every walk fetch builds: the endpoint answers per
ISSUING ROOT (PETR serves PETR3/PETR4/PETR11 at once), so the probe
was never wrong — but the log line now says the ticker it means.

[1.0.0.17] THE PERMANENT-DEGRADED ROUND (the user's report: the 14:51
walk — 2 ok / 73 degraded / 0 errors, 4 probe revivals — still left
the source reading "desatualizado": "with that, b3_dividends will
always be like that, always there will be a warning". The machine's
no-proventos issuers answer the '""' payload PERMANENTLY, so 1.0.0.16's
healthy-MAJORITY gate could never pass). Five moves, three from the
1.0.0.16 reviews (deepseek + openai + z.ai) and the marker from the
user's own log:
(1) THE MAJORITY REQUIREMENT RETIRED — the marker stamps when the
walk COMPLETED (breaker never fired) with at least ONE healthy
answer: the healthy answer is the canary that proves the source
itself is alive. An all-'""'-everyone outage answers ok == 0 (no
canary) and keeps the poison row; a breaker abort keeps it too.
(2) THE NON-DESTRUCTIVE STAMP (deepseek P2) — a transient 400/404 on
a root that HAS data never zeroes its counts (the old INSERT OR
REPLACE could stamp "fresh, 0 rows" over tables that still carry the
events); a real row keeps its counts and only synced_at advances.
(3) THE ALL-404 PURGE (openai P1) — the http-empty stamps of an
aborted all-404 run never outlive the abort (the endpoint-changed
signature invalidates them; without the purge the failure was
cumulative — batch after batch fresh-for-24h until a no-op run
stamped the source fresh over a dead endpoint). An UNEXPECTED
non-list JSON body (null · {} · an error object) answers "error" now
— never a 24h-fresh stamp over an unreadable answer (openai P2.1).
(4) THE NO-OP ARM, GUARDED (openai P2.2) — the all-skipped run stamps
only when at least one root was genuinely verified fresh (<24h); an
all-junk universe answers the honest zero (no stamp, filtered_roots
disclosed).
(5) THE HONEST ABORT ACCOUNTING (z.ai P2 — the 1/300 flake) — a
future cancelled BEFORE its worker started joins breaker_left (it
never ran); the abort batch DRAINS into the verdict counts (the old
`break` discarded already-completed fetches). "15 + em voo" now
means exactly what it says.
"""

from __future__ import annotations

import base64
import json
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime
from typing import Any

import httpx

from core.tracer import tracer
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]
from data_sources.b3.dividends.catalog import (
    API_BASE, connect, ensure_schema,
)

# [1.0.0.9] openai P1 — THE IDENTITY MAP: the bulk sync fetches per
# ISSUING ROOT (PETR serves PETR3/PETR4's history at once — the
# deduplication is the whole speed win), but the canonical readers
# query `WHERE ticker = ?` with the requested CLASS (PETR4): the
# root-stored rows were invisible to every company page (the review's
# top finding — the bulk pass "populated" the DB without populating
# the views it serves). The events themselves carry their own class
# identity — the ISIN (BRPETRACNPR6 IS PETR4) — and the instruments
# catalog carries ISIN→TckrSymb. ONE lazily-built map, and every
# stored row lands under its OWN class ticker: the fetch stays
# deduplicated, the reads stay exact, the data is visible.
_ISIN_TICKERS: dict[str, str] | None = None
# [1.0.0.12] THE ROOT KEY (deepseek #4 — the same class as the
# v2.2.1.9 _SPLIT_FACTOR_CACHE finding): the map is built from the
# instruments catalog of ONE data root, so a process that walks two
# roots (the test suite: one WEBUI_DATA_ROOT per fixture) must never
# serve root A's map inside root B. The cache carries its OWN root's
# key; a different key rebuilds from the new root's own catalog.
_ISIN_TICKERS_ROOT: str = ""

# [1.0.0.10] THE BULK TUNING — the never-ending walk's three knobs:
# the per-request timeout (8s — a healthy GetListedSupplementCompany
# answers in <1s; a hanging one was 30s × 2,584), the circuit breaker
# (15 consecutive network errors abort the walk), and the marker row
# the no-op incremental run writes so freshness never reads stale.
_FETCH_TIMEOUT = 8.0
_BREAKER_LIMIT = 15
_BULK_MARKER = "__bulk_run__"
# [1.0.0.14] the half-open probe's own knobs: a KNOWN-LIQUID issuer
# and a SHORT timeout (4s — half the walk's own; a source that cannot
# answer PETR in 4s is not healthy enough to keep walking).
# [1.0.0.16] the probe wears the FULL LIQUID TICKER (PETR4 — the
# user's own read: "shouldnt it be PETR3 and PETR4 and not PETR"):
# the endpoint answers per ISSUING ROOT (issuingCompany=PETR serves
# PETR3/PETR4/PETR11's supplement at once), and PETR4[:4] = PETR —
# the request is byte-identical to the walk's own PETR root fetch;
# the log line now names the ticker the user knows.
_PROBE_ISSUER = "PETR4"
_PROBE_TIMEOUT = 4.0
# [1.0.0.49] THE LISTED-COMPANIES PORTAL'S OWN LADDER + BROWSER
# SHAPE (the boot-burst report's B3 half — the same discipline the
# CVM downloader and the DDM fetcher own): sistemaswebb3-listados
# rate-limits bursts with 403/429, and the boot pass used to fire
# b3_dividends' 6-worker walk beside b3-index's constituents as
# CONCURRENT groups against the ONE portal — every root answered
# 403, the walk came home all-degraded and the __bulk_run__ poison
# row wrote "Último Sync —" forever. The walk now rides ONE chain
# (the sync service's host rule — b3_dividends · b3-index · b3-isin
# back-to-back), every fetch wears the FULL browser shape the
# ISIN door proved passes the portal (the bare "Mozilla/5.0" UA was
# its own bot tell), and a 403/429/5xx or transport error retries
# twice with the family's growing sleep (4s · 10s) — a transient
# rate-limit verdict recovers INSIDE the same root's fetch instead
# of poisoning the whole walk. A verdict that survives the ladder
# answers to the caller's own buckets (error → the breaker's
# domain; the 400/404 no-proventos semantic is untouched — it is
# the ENDPOINT's own answer, never a WAF's).
_LISTED_RETRY_AFTER = (4.0, 10.0)
# [1.0.0.50] the ONE family predicate (data_sources/_retry.py) —
# the same verdict set the CVM downloader and the DDM fetcher own
# (z.ai's F-3 on the 49 reviews: three ladders, three disciplines
# was one too many)
from data_sources._retry import (
    is_deterministic_request_error,
    retryable_status as _retryable_status,
)
_LISTED_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://sistemaswebb3-listados.b3.com.br/",
    "Origin": "https://sistemaswebb3-listados.b3.com.br",
}


def _fetch_listed(url: str, timeout: float) -> "httpx.Response":
    """[1.0.0.49] ONE GET through the retry ladder + browser shape.

    Returns the LAST response when any attempt answered a non-
    retryable status; raises the last transport exception when every
    attempt failed on the wire. The CALLER owns the non-2xx semantics
    (raise_for_status → the 400/404 no-proventos classification, the
    degraded-body buckets) — the ladder only decides whether a
    verdict deserves a second listen.
    [1.0.0.51] openai's P2 on the 50 reviews — THE TRANSPORT POLICY
    IS THE FAMILY'S NOW: the 50 ``except Exception`` retried
    programming errors (and httpx.InvalidURL — a construction bug)
    twice before raising; the catch is ``httpx.HTTPError`` (the
    transient class — connect/read/write/timeout all ride it) and a
    deterministic request-construction error fails FAST via the
    shared predicate (the DDM door's own discipline, one policy for
    both httpx ladders).
    [1.0.0.57] THE USER'S REPORT ("[b3_div] never finishes as it
    tries to fetch everything and its slow" — every root answered
    ReadTimeout after ~38s): a TIMEOUT never rides the ladder. The
    ladder was built for the portal's 403/429 RATE-LIMIT verdicts —
    fast answers that deserve politeness sleeps and second listens;
    a timeout is the source hanging, and the 56 shape retried it
    TWICE with the family sleeps (3×8s + 4s + 10s = 38s per root, ×
    15 roots ÷ 6 workers ≈ two-and-a-half minutes before the
    breaker could even trip — the exact "never finishes" the user
    filed). A timeout now raises after the FIRST attempt: the
    circuit breaker + the health probe own the source-level verdict,
    and a dead source aborts in ~25s instead of ~150s."""
    resp = None
    last_err: Exception | None = None
    for attempt in range(len(_LISTED_RETRY_AFTER) + 1):
        if attempt:
            time.sleep(_LISTED_RETRY_AFTER[attempt - 1])
        try:
            resp = httpx.get(url, timeout=timeout,
                             headers=_LISTED_HEADERS)
        except httpx.TimeoutException as e:
            # the source hung — never a rate limit; the breaker owns
            # the verdict ([1.0.0.57], see the docstring above)
            raise
        except httpx.HTTPError as e:    # transport — ladder and re-raise
            last_err = e
            continue
        except Exception as e:
            # [1.0.0.51] deterministic request-construction errors
            # (InvalidURL & family) never pay the ladder — fail fast
            if is_deterministic_request_error(e):
                raise
            last_err = e
            continue
        if not _retryable_status(resp.status_code):
            return resp
    if resp is not None:
        return resp
    assert last_err is not None
    raise last_err


# [1.0.0.16] THE ROOT-SHAPE GATE — an issuing root is FOUR
# alphanumeric characters with at least one letter (PETR, B3SA — a
# digit may ride the stem, "003H" is a share class too); the seed
# tables' legacy junk ("8011", "0000", "2ª N", "NÃO", "468-") never
# matches, never joins the walk.
_ROOT_SHAPE = re.compile(r"^[A-Z0-9]{4}$")


def _is_issuer_root(root: str) -> bool:
    """[1.0.0.16] The root-shape gate the universe build reads — four
    alphanumeric characters with at least one letter. The user's
    logs walked "0000", "2ª N", "NÃO", "468-", "8011" — legacy rows the
    acoes/bridge seed tables carry on an old data root; each cost a
    full fetch (the endpoint HANGS on malformed issuer codes — the 8s
    ReadTimeout wall the 13:35 walk died on), and none is an issuer
    B3 lists. The gate keeps B3SA (the digit stem) and 003H (the
    digit-headed class root) exactly as the catalog's own regex does."""
    r = (root or "").strip().upper()
    return bool(_ROOT_SHAPE.match(r)) and any(c.isalpha() for c in r)


def _probe_source_alive() -> tuple[bool, str]:
    """[1.0.0.14 → 1.0.0.16] THE HALF-OPEN PROBE — the breaker's own
    question, asked of the SOURCE (not the issuer that tripped it):
    one raw GET on a known-liquid issuer. Alive means HTTP 200 AND a
    body that parses as JSON AND is not the known-degraded
    empty-string payload ('""' — the documented outage signature,
    which IS a 200 answer but never a healthy one). Everything else —
    a timeout, a connection error, a 5xx, an HTML WAF page that fails
    the JSON parse — answers dead: the abort stays the abort.

    [1.0.0.16] the ask rides the FULL liquid ticker (PETR4) whose
    issuing root (PETR4[:4] = PETR) builds the same request every
    walk fetch builds — the endpoint answers per ISSUING ROOT, so the
    probe question ("is the source answering?") rides the exact
    request shape the walk itself sends.

    [1.0.0.57] THE USER'S OWN REPORT ("also there is always this
    error about PETR4, check fix or remove this warning, PETR -
    PETR3 - PETR4 i dont know what should you look for in that db"):
    the probe's NOTES no longer lead with the ticker — the user read
    "sonda PETR4 falhou" as a PETR4 data problem and could not know
    it is a HEALTH CHECK on the source. Every failure note now says
    WHAT the probe is ("a fonte não está respondendo" + the
    technical cause in parens); the ticker stays in the code comment
    (the request shape's own documentation), not in the user's face.

    Returns (alive, note) — the note rides the progress log so the
    user reads WHY the walk continued (or died)."""
    params = {"issuingCompany": _PROBE_ISSUER[:4], "language": "pt-br"}
    b64 = base64.b64encode(
        json.dumps(params, separators=(",", ":")).encode()).decode()
    url = f"{API_BASE}/{b64}"
    try:
        resp = _fetch_listed(url, _PROBE_TIMEOUT)
    except Exception as e:
        return False, (f"a fonte não está respondendo "
                      f"(sonda de saúde: {type(e).__name__})")
    if resp.status_code != 200:
        return False, (f"a fonte não está respondendo "
                      f"(sonda de saúde: HTTP {resp.status_code})")
    body = (resp.text or "").strip()
    if not body:
        return False, ("a fonte não está respondendo "
                       "(sonda de saúde: corpo vazio)")
    try:
        parsed = resp.json()
    except Exception:
        return False, (f"a fonte não está saudável "
                       "(sonda de saúde: corpo não-JSON)")
    if isinstance(parsed, str) and not parsed.strip():
        return False, ("a fonte não está saudável "
                       "(sonda de saúde: o payload degradado de "
                       "corpo vazio — a interrupção conhecida)")
    return True, ("a fonte respondeu (sonda de saúde: HTTP 200, "
                  "JSON válido)")


def _isin_cache_root() -> str:
    """[1.0.0.12 → 1.0.0.13] The root the ISIN map was built from (the
    same identity webui/services/painel/home.py's _data_root_key rides).
    [1.0.0.13] the root now reads the RESOLVER chain (claude's
    1.0.0.12 P3-10): the old body read cfg.database_root alone, so a
    process walking two WEBUI_DATA_ROOTs (the test suite — one env
    root per fixture) keyed BOTH roots as the same string and could
    serve root A's identity map inside root B; resolve_data_root()[0]
    owns the precedence (WEBUI_DATA_ROOT beats DATABASE_ROOT), so the
    key is the root the catalog ACTUALLY reads."""
    try:
        from data_sources._base.catalog import resolve_data_root
        return str(resolve_data_root()[0])
    except Exception:
        try:
            from core.config import cfg
            return str(getattr(cfg, "database_root", "") or "")
        except Exception:
            return ""


def _isin_tickers() -> dict[str, str]:
    """ISIN → ticker (share-class) resolution — the instruments
    catalog's own (TckrSymb, ISIN) pairs, with cotahist's (symbol,
    isin) as the fallback when the catalog is not synced yet. Cached
    per process AND per data root (the 1.0.0.12 root key — a second
    root rebuilds from its own catalog, never serves the first root's
    identity map); an empty map (nothing synced) is an honest degrade
    — rows keep the issuer-root identity they were fetched under."""
    global _ISIN_TICKERS, _ISIN_TICKERS_ROOT
    root = _isin_cache_root()
    if _ISIN_TICKERS is not None and _ISIN_TICKERS_ROOT == root:
        return _ISIN_TICKERS
    m: dict[str, str] = {}
    try:
        from data_sources.b3.api.catalog import connect as _ins_connect
        conn = _ins_connect("instruments", read_only=True)
        try:
            for r in conn.execute(
                "SELECT TckrSymb, ISIN FROM instruments "
                "WHERE ISIN IS NOT NULL AND ISIN != ''"
            ).fetchall():
                tk = (r[0] or "").strip().upper()
                isin = (r[1] or "").strip().upper()
                if tk and isin:
                    m.setdefault(isin, tk)   # first row wins — stable
        finally:
            conn.close()
    except Exception:
        pass
    if not m:
        try:
            from data_sources.b3.cotahist.catalog import \
                db_path as _cot_path
            cp = _cot_path()
            if cp.exists():
                from data_sources._base.catalog import connect as _base_connect
                conn = _base_connect(cp, "COTAHIST", read_only=True)
                try:
                    for sym, isin in conn.execute(
                        "SELECT symbol, MAX(isin) FROM cotahist "
                        "WHERE isin IS NOT NULL AND isin != '' "
                        "GROUP BY symbol").fetchall():
                        tk = (sym or "").strip().upper()
                        iv = (isin or "").strip().upper()
                        if tk and iv:
                            m.setdefault(iv, tk)
                finally:
                    conn.close()
        except Exception:
            pass
    _ISIN_TICKERS = m
    _ISIN_TICKERS_ROOT = root
    return m



# [1.0.0.8] The bulk run's write serialization — dividends.db rides
# journal=delete until the launcher's WAL pass touches it, and 6
# parallel workers writing unguarded would "database is locked"; the
# fetch (network) stays OUTSIDE the lock (that's the parallel win),
# every DB touch rides inside it.
_WRITE_LOCK = threading.Lock()


def _stamp_empty_answer(conn, ticker: str, now: str,
                        http_no_data: bool = False) -> None:
    """[1.0.0.16 → 1.0.0.18] THE EMPTY ROOT'S OWN ROW — a REAL no-data
    answer (HTTP 400/404 — the endpoint itself does not know the
    issuer; a valid [] list) writes its own sync_state row (0/0/0), so
    the incremental skip treats the root like any answered issuer:
    fresh for 24h, re-fetched by the next daily cycle instead of on EVERY
    walk. The user's logs: the junk-root wall (numeric roots the
    endpoint HANGS on — one 8s ReadTimeout each, every run) kept
    re-walking because "empty" wrote nothing. A DEGRADED answer still
    writes nothing (the source's own outage payload is never a
    per-issuer verdict — the next pass retries those, by design).

    [1.0.0.17] THE NON-DESTRUCTIVE STAMP (deepseek's P2 — a transient
    400/404 on a root that HAS data must never zero its counts): the
    old INSERT OR REPLACE overwrote a real row (PETR with 26 cash /
    6 stock) with 0/0/0 + a fresh timestamp — the state surface then
    read "fresh, 0 rows" over tables that still carry the events.
    NOW: a root with any non-zero count KEEPS its counts; a row-less
    root (or a prior 0/0/0 row) gets the empty stamp as before.

    [1.0.0.18] THE NO-DATA FRESHNESS CONTRACT (deepseek's P2 answer —
    a 400/404 over a root that HAS data is a FAILED REFRESH, not a
    consultation): the endpoint refusing to answer for an issuer it
    served events for is the endpoint-changed signature, and the old
    UPDATE-advancing synced_at marked stale data fresh for 24h while
    nothing was refreshed. A 400/404 (`http_no_data=True`) over a real
    row now leaves it COMPLETELY untouched — counts AND synced_at —
    and the next pass retries the root. A valid [] (a 200 answer, the
    endpoint speaking authoritatively about the issuer) still records
    the consultation: counts stay, only synced_at advances.

    [1.0.0.19] THE BOUNDED RE-FETCH (deepseek's P3 — the contract's
    own consequence, named): a root that HAS data but keeps answering
    400/404 is force-refetched on EVERY bulk run — the untouched row
    stays stale, so sync_all's prefilter re-selects it each pass (one
    fetch per run, bounded; the walk never hangs on it). The
    http-empty streak is the only escalation path (15 consecutive
    http-empties ask the probe whether the endpoint changed for
    everyone), and an alive probe resets it — a per-issuer 404 never
    escalates past the walk it rode. Intended behavior, now named.

    The row rides the FETCH identity: the bulk flow's 4-character
    issuing root (PETR — the row the incremental skip reads) or the
    per-company flow's full ticker (PETR4 — a 5+ char class row that
    never marks its root fresh, per the 1.0.0.11 root-identity rule).
    Never raises — a stamping failure must not turn an honest empty
    answer into an error."""
    try:
        existing = conn.execute(
            "SELECT cash_count, stock_count, sub_count"
            " FROM sync_state WHERE ticker=?",
            (ticker,),
        ).fetchone()
        if existing is not None and any(
                (existing[i] or 0) > 0 for i in range(3)):
            if http_no_data:
                # [1.0.0.18] a 400/404 no-data answer over real
                # events: the row stays completely untouched (a
                # failed refresh must never read as fresh — the
                # next pass retries this root)
                return
            # a valid [] answer — the consultation's own moment
            # advances (deepseek's P2: never "fresh, 0 rows" over a
            # table that still carries the events)
            conn.execute(
                "UPDATE sync_state SET synced_at=? WHERE ticker=?",
                (now, ticker))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO sync_state "
                "(ticker, synced_at, cash_count, stock_count, sub_count) "
                "VALUES (?, ?, 0, 0, 0)",
                (ticker, now),
            )
        conn.commit()
    except Exception:
        pass


def _purge_run_empty_stamps(roots: set[str]) -> None:
    """[1.0.0.17 → 1.0.0.18] THE ALL-404 PURGE (openai's P1 + deepseek's
    P2 — the per-root empty stamps must not outlive the abort that
    invalidated them): when the HTTP-empty streak trips and the probe
    answers DEAD, the endpoint answered 400/404 for EVERYONE it was
    asked — the stamps this run wrote are the endpoint's junk, not
    per-issuer no-data verdicts. Without the purge the failure is
    cumulative (openai's scenario): each aborted run marks another
    group of roots fresh-for-24h, a later all-skipped no-op run then
    stamps the SOURCE fresh, and a dead endpoint reads recovered.

    [1.0.0.18] THE POOL-EXIT MOVE + THE LOCK (z.ai's P2 + openai's
    P1-B + deepseek's P2/P3): the purge used to run INSIDE the abort
    path, mid-pool — the workers still running wrote their own 0/0/0
    stamps AFTER the purge deleted the ledger's, and `http_empty_roots`
    only ever held DRAINED roots, so a never-drained straggler's stamp
    survived by construction regardless of timing (z.ai's probes: n=15
    → 0 survivors — the pinned case by its own construction; n=16 → 1;
    n=40 → 5). The purge now runs AFTER the executor exits (every
    worker finished, every stamp on disk) over the union of the
    drained ledger and the never-drained stragglers' roots, under the
    same _WRITE_LOCK every other writer serializes through, and a
    failure LOGS to stderr (a silently-swallowed locked-db failure
    would leave the junk stamps in place — the cumulative scenario's
    own door).

    Honest edge (deepseek's P2, disclosed): the DELETE cannot tell
    this run's stamp from a prior legitimate 0/0/0 row for the same
    root — a purged root that answered a real [] yesterday loses
    that row too; the next pass re-walks and re-stamps it (one
    redundant fetch, no data loss — a row with real counts is never
    touched)."""
    if not roots:
        return
    try:
        with _WRITE_LOCK:
            conn = connect(read_only=False)
            try:
                for r in sorted(roots):
                    conn.execute(
                        "DELETE FROM sync_state WHERE ticker=? AND "
                        "cash_count=0 AND stock_count=0 AND sub_count=0",
                        (r,))
                conn.commit()
            finally:
                conn.close()
        _progress(f"[b3_div] sync_all: purge — {len(roots)} selos de "
                  "vazio-HTTP do passeio abortado removidos")
    except Exception as e:
        _progress(f"[b3_div] sync_all: purge falhou ({type(e).__name__}) "
                  "— selos vazios deste passeio podem ter sobrevivido")


def _progress(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def sync(
    ticker: str = "",
    force: bool = False,
    trace_id: str = "",
) -> dict:
    """Download and store dividends data for a specific ticker.

    Args:
        ticker: Full ticker (e.g., "PETR4"). First 4 chars = issuing company.
        force: Re-download even if already synced.
        trace_id: Tracer ID.

    Returns:
        Dict with sync status + row counts per table.

    [1.0.0.8] THE WRITE SERIALIZATION — every DB touch rides the
    module-level _WRITE_LOCK: sync_all runs 6 workers in parallel and
    dividends.db rides journal=delete until the launcher's WAL pass
    touches it, so two unguarded writers would race each other into
    "database is locked". The FETCH (network) stays outside the lock —
    that is where the parallel win lives — so the connection is opened
    under the first lock block and may stay OPEN across the fetch (fine:
    it is per-thread, sqlite3 connections never cross threads here);
    the four _store_* writes + the sync_state INSERT + the commit ride
    the second block, and the close rides the finally. Return dicts and
    semantics are unchanged (skipped/empty/error/ok as before).
    """
    tid = trace_id or ""
    if not ticker:
        return {"status": "error", "error": "ticker is required"}

    ticker = ticker.strip().upper()
    issuing = ticker[:4]

    conn = None
    try:
        with _WRITE_LOCK:
            conn = connect(read_only=False)
            ensure_schema(conn)

            # Skip if already synced (unless force)
            if not force:
                existing = conn.execute(
                    "SELECT * FROM sync_state WHERE ticker=?", (ticker,),
                ).fetchone()
                if existing:
                    return {
                        "status": "skipped",
                        "ticker": ticker,
                        "cash_count": existing["cash_count"],
                        "stock_count": existing["stock_count"],
                        "sub_count": existing["sub_count"],
                        "synced_at": existing["synced_at"],
                    }

        # Build API URL — the fetch (network) stays OUTSIDE the lock:
        # with 6 workers in flight that is the whole parallel win.
        params = {"issuingCompany": issuing, "language": "pt-br"}
        b64 = base64.b64encode(json.dumps(params, separators=(",", ":")).encode()).decode()
        url = f"{API_BASE}/{b64}"

        tracer.step(tid, "b3_div_sync", f"Downloading dividends for {ticker}")
        _progress(f"[b3_div] Fetching {ticker}...")

        try:
            # [1.0.0.10] 8s (was 30) — a healthy issuer answers in
            # <1s; a hanging one must not burn 30s of the bulk walk
            # (2,584 roots × 30s was the "never ends" the user named).
            # [1.0.0.49] the ladder + browser shape (see
            # _LISTED_HEADERS) — a transient 403/429 recovers inside
            # the same root instead of poisoning the walk.
            resp = _fetch_listed(url, _FETCH_TIMEOUT)
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            # [1.0.0.14] THE NO-PROVENTOS CLASSIFICATION — an issuer
            # the endpoint itself does not know (HTTP 400/404) is a
            # REAL no-data answer, the [] list's own semantics: the
            # old "error" verdict fed the circuit breaker, and a
            # universe whose head is a wall of such roots tripped the
            # breaker at the same point on every run — "that bd will
            # never finish, lots of tickers dont have proventos". The
            # http_status marker rides the result so the bulk pass can
            # guard the all-404 episode (the endpoint-changed
            # signature) with its own probe.
            code = int(getattr(getattr(e, "response", None),
                               "status_code", 0) or 0)
            if code in (400, 404):
                # [1.0.0.16] the empty answer's own row — the root is
                # fresh for 24h (the re-walked junk wall died with it).
                # The stamp rides the module lock (the bulk pass runs 6
                # workers; the ok path's writes serialize through the
                # same gate).
                # [1.0.0.18] http_no_data=True — a 400/404 over a root
                # that HAS data leaves the row completely untouched
                # (deepseek's P2: a failed refresh must never read as
                # fresh); a row-less/zero-count root gets the 0/0/0
                # stamp as ever.
                with _WRITE_LOCK:
                    _stamp_empty_answer(conn, ticker,
                                        datetime.now().isoformat(),
                                        http_no_data=True)
                return {"status": "empty", "ticker": ticker,
                        "http_status": code,
                        "error": f"API answered HTTP {code} — no "
                                "supplement page for this issuer"}
            return {"status": "error", "ticker": ticker,
                    "error": f"API request failed: {e}"}
        except Exception as e:
            return {"status": "error", "ticker": ticker, "error": f"API request failed: {e}"}

        # Parse response — B3 returns a JSON string (not auto-parsed by
        # httpx sometimes).
        # [1.0.0.8-fix → 1.0.0.9] THE THREE-WAY EMPTY CLASSIFICATION
        # (openai P2 — the degraded answer is not a success): B3's
        # GetListedSupplementCompany currently answers HTTP 200 with the
        # 2-byte body '""' for every issuer — a response the module's
        # own docstring identifies as upstream DEGRADATION. The old
        # classification called it "empty" (consulted, answered
        # nothing — counted as ok in sync_all), so a full-outage run
        # could report status ok / 2,045 ok / 0 errors while not a row
        # landed and not a sync_state was written — the all-green lie.
        # NOW:
        #   - a STRING-valued empty body ('""' — the degradation) →
        #     "degraded": NOT ok, NOT error — its own honest bucket;
        #   - a LIST-valued empty body ([]) → "empty": a valid
        #     no-dividend answer, ok as ever;
        #   - a malformed/non-JSON body → error, as ever.
        if not (resp.text or "").strip():
            return {"status": "degraded", "ticker": ticker,
                    "error": "API answered an empty body (upstream "
                            "degradation — no data obtained)"}
        try:
            data = resp.json()
            if isinstance(data, str):
                if not data.strip():
                    # the live 2-byte body '""': valid JSON whose value IS
                    # the empty string — the upstream degradation itself
                    return {"status": "degraded", "ticker": ticker,
                            "error": "API answered the empty-string "
                                    "payload (upstream degradation)"}
                data = json.loads(data)
        except Exception:
            return {"status": "error", "ticker": ticker, "error": "Invalid JSON response"}
        if data == []:
            # [1.0.0.16] the empty answer's own row (a REAL no-data
            # answer — the same 24h freshness any answered root owns)
            with _WRITE_LOCK:
                _stamp_empty_answer(conn, ticker,
                                    datetime.now().isoformat())
            return {"status": "empty", "ticker": ticker,
                    "error": "API answered an empty list (no dividend data)"}

        if not isinstance(data, list):
            # [1.0.0.17] openai's P2.1 — an UNEXPECTED non-list JSON
            # body (null · {} · {"error": …} · 0) is NOT a no-data
            # answer: it is a shape the endpoint never served for a
            # real issuer, and 1.0.0.16's stamp made the old
            # permissiveness consequential (24h of false freshness
            # over an unreadable answer). A shape change now answers
            # "error" — no stamp, the next pass retries.
            return {"status": "error", "ticker": ticker,
                    "error": "Unexpected response shape (not a list)"}

        item = data[0]
        now = datetime.now().isoformat()

        # Store company info (codeCVM links to CVM cad.db!) + parse +
        # store each table + record sync state — all under the lock.
        # [1.0.0.9] openai P1 — THE IDENTITY FIX: the events carry
        # their own share-class ISINs; every row lands under the class
        # ticker the ISIN resolves to (PETR4's events under 'PETR4'),
        # so the canonical `WHERE ticker = ?` reads find the bulk
        # pass's data. The issuer-level company_info lands under the
        # root AND each resolved class ticker (the class readers —
        # _unit_composition's `WHERE ticker = ?` — find it too).
        isins = _isin_tickers()
        cash_items = item.get("cashDividends", []) or []
        stock_items = item.get("stockDividends", []) or []
        sub_items = item.get("subscriptions", []) or []
        class_tks = sorted({
            t for lst in (cash_items, stock_items, sub_items)
            for it in lst if isinstance(it, dict)
            for t in [isins.get((
                (it.get("assetIssued") or it.get("isinCode") or "")
            ).strip().upper())] if t
        })
        with _WRITE_LOCK:
            try:
                company_count = _store_company_info(
                    conn, item, ticker, now, class_tks)

                # Parse + store each table
                cash_count = _store_cash_dividends(
                    conn, cash_items, ticker, now)
                stock_count = _store_stock_dividends(
                    conn, stock_items, ticker, now)
                sub_count = _store_subscriptions(
                    conn, sub_items, ticker, now)

                # Record sync state (the FETCH identity — the issuing
                # root the bulk loop deduplicates on)
                conn.execute(
                    "INSERT OR REPLACE INTO sync_state (ticker, synced_at, cash_count, stock_count, sub_count) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (ticker, now, cash_count, stock_count, sub_count),
                )
                conn.commit()
            except Exception:
                # [1.0.0.9] openai P2 — THE ROLLBACK STAYS INSIDE THE
                # LOCK: a store that raised after DDL/DML left an OPEN
                # transaction; the old path released the lock and only
                # THEN closed the connection (whose implicit rollback
                # raced the next worker's write). Rolling back HERE —
                # while still holding the lock — closes that window.
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise
    finally:
        if conn is not None:
            conn.close()

    _progress(f"[b3_div] {ticker}: {cash_count} cash, {stock_count} stock, {sub_count} subscriptions")

    return {
        "status": "ok",
        "ticker": ticker,
        "cash_count": cash_count,
        "stock_count": stock_count,
        "sub_count": sub_count,
        "synced_at": now,
    }


# ── Bulk sync (WebUI painel) [v1.5 fix1] ────────────────────────────────────

def _tracked_tickers() -> list[str]:
    """Tickers already tracked in dividends.db (from sync_state).

    [1.0.0.10] the __bulk_run__ marker row never rides the list (it is
    the run's own freshness stamp, not an issuer — its '__bu' root
    would otherwise join the fetch universe)."""
    try:
        conn = connect(read_only=True)
        rows = conn.execute(
            "SELECT ticker FROM sync_state ORDER BY ticker"
        ).fetchall()
        conn.close()
        return [r["ticker"] for r in rows
                if r["ticker"] and r["ticker"] != _BULK_MARKER]
    except Exception:
        return []


def _acoes_tickers() -> list[str]:
    """Seed list: every B3 tradable ticker from acoes.db (~380 rows).

    Used ONLY when sync_state is empty (fresh install) so the painel
    button does something useful on day one instead of no-op'ing.
    """
    try:
        from data_sources.ddm.acoes.catalog import db_path as acoes_db_path
        p = acoes_db_path()
        if not p.exists():
            return []
        conn = sqlite3.connect(ro_uri(p), uri=True)
        rows = conn.execute("SELECT ticker FROM stocks ORDER BY ticker").fetchall()
        conn.close()
        return [r[0] for r in rows if r[0]]
    except Exception:
        return []


def _bdrx_tickers() -> list[str]:
    """[v2.1.10] Seed list: the BDRX constituents (~76-100 BDR tickers).

    The user's report — "mercado/proventos/bdrs is only displaying
    AAPL34... on previous versions of that tool, there were tons of
    BDRs with proventos": the DDM agenda stopped carrying BDR rows
    (checked live: 126 rows, ZERO *34), so the BDRs subtab's only B3
    side was the per-ticker sync the company page fires — and only
    the visited pages ever synced. The BDRX index constituents (the
    b3-index source's own DB) are the app's complete BDR universe:
    seeding them into sync_all's targets makes ONE dividends sync
    carry EVERY BDR's proventos — the "tons of BDRs" back without a
    per-company walk.
    [1.0.0.32] z.ai's Q7 promotion — DELEGATES to the index query
    engine's public ``bdrx_tickers()`` now: the WebUI read paths
    (the BDRs agenda, the sync status table) import the PUBLIC read,
    and this seed + they share ONE definition of the universe.
    """
    try:
        from data_sources.b3.index.query_engine import bdrx_tickers
        return bdrx_tickers()
    except Exception:
        return []


def _catalog_roots() -> list[str]:
    """[1.0.0.8] The full-market issuer universe from the instruments
    catalog — [1.0.0.10] RETIRED from sync_all's universe (the user's
    report: "[b3_div] never ends because it is trying every ticker,
    and its slow" — the ~2,584-root walk on a dead source day was
    the never-ending run). Kept as the coverage reader it still is
    (the BDRs subtab's catalog counts ride the same read) with the
    [1.0.0.9 deepseek P2-2] digit-stem fix: `^[A-Z0-9]{4}[0-9]{1,2}$`
    → the ROOT (option symbols like PETR4D271 stay excluded — their
    full symbol is 5+4/5+5 characters, past the 5-6 length gate).
    """
    import re as _re
    try:
        from data_sources.b3.api.catalog import connect as _ins_connect
        conn = _ins_connect("instruments", read_only=True)
        rows = conn.execute(
            "SELECT DISTINCT TckrSymb FROM instruments").fetchall()
        conn.close()
        roots = set()
        for r in rows:
            m = _re.match(r"^[A-Z0-9]{4}[0-9]{1,2}$",
                          str(r[0] or "").strip().upper())
            if m:
                roots.add(m.group(0)[:4])
        return sorted(roots)
    except Exception:
        return []


def _bridge_tickers() -> list[str]:
    """[1.0.0.10] The CVM-companies universe — the user's own idea
    ("perhaps just try to fetch the tickers in the bridge?"): bridge.db's
    ticker_map carries every ticker the app could link to a CVM
    company (~450 on a seeded machine) — the real dividend payers,
    never the odd fixed-income/dead roots the whole-catalog walk
    carried. Read defensively: no bridge.db yet (fresh install
    before the first bridge sync) answers []."""
    try:
        from data_sources.cvm.bridge.catalog import \
            db_path as _bridge_path
        p = _bridge_path()
        if not p.exists():
            return []
        conn = sqlite3.connect(ro_uri(p), uri=True)
        try:
            rows = conn.execute(
                "SELECT ticker FROM ticker_map ORDER BY ticker").fetchall()
            return [r[0] for r in rows if r[0]]
        finally:
            conn.close()
    except Exception:
        return []


def _etf_roots() -> list[str]:
    """[1.0.0.10] The ETF roots from the instruments catalog — the
    user's own words ("there are some BDRs and ETFs that have
    proventos"): every SctyCtgyNm LIKE 'ETF%' root (~195 live:
    ETF EQUITIES 68 + ETF FOREIGN INDEX 127 — BOVA11/SMAL11 and the
    index ETFs that pay rendimento). Read defensively: no catalog
    answers []."""
    import re as _re
    try:
        from data_sources.b3.api.catalog import connect as _ins_connect
        conn = _ins_connect("instruments", read_only=True)
        rows = conn.execute(
            "SELECT DISTINCT TckrSymb FROM instruments "
            "WHERE SctyCtgyNm LIKE 'ETF%'").fetchall()
        conn.close()
        roots = set()
        for r in rows:
            m = _re.match(r"^[A-Z0-9]{4}[0-9]{1,2}$",
                          str(r[0] or "").strip().upper())
            if m:
                roots.add(m.group(0)[:4])
        return sorted(roots)
    except Exception:
        return []


def _root_last_sync() -> dict[str, str]:
    """[1.0.0.10] The per-ROOT last-sync map — sync_state's rows
    collapsed into {root: newest synced_at}, the table the
    incremental skip reads. The marker row never contributes (it is
    the run's own stamp, not an issuer's).

    [1.0.0.11] THE BULK-ROOT IDENTITY ONLY (the combined review's P2
    — "a per-company sync can incorrectly mark the whole issuing
    root fresh"): ONLY the 4-character issuing-ROOT rows the bulk
    pass writes count (PETR). A per-company full-ticker row (PETR4
    — a 5+ char class symbol) NEVER marks its root fresh: a company
    page's on-demand sync must not suppress the issuer's bulk
    refresh (PETR3/PETR11 ride the same root and would stay stale).
    The failed marker's empty synced_at never contributes either.
    """
    out: dict[str, str] = {}
    try:
        conn = connect(read_only=True)
        try:
            for r in conn.execute(
                "SELECT ticker, synced_at FROM sync_state"
            ).fetchall():
                tk = str(r["ticker"] or "").strip().upper()
                if (tk == _BULK_MARKER or len(tk) != 4
                        or not _is_issuer_root(tk)):
                    # the marker is the run's own stamp; a 5+ char row
                    # is a CLASS row the per-company flow wrote — never
                    # a completed issuer-root fetch; [1.0.0.17] a
                    # non-issuer-shaped 4-char row (openai's P3 — a
                    # legacy "0000"/"8011" row) never rides the map
                    # either (the walk's own gate would never fetch it,
                    # so the map must not claim it fresh).
                    continue
                root = tk[:4]
                ts = str(r["synced_at"] or "")
                if not ts or (root in out and ts <= out[root]):
                    continue
                out[root] = ts
        finally:
            conn.close()
    except Exception:
        return {}
    return out


def _write_bulk_marker(conn: sqlite3.Connection, now: str,
                       ok: bool = True) -> None:
    """[1.0.0.10 → 1.0.0.11] The __bulk_run__ marker row — get_freshness
    reads sync_state's LAST rowid, and the incremental run that
    skipped every fresh issuer fetches NOTHING (no per-issuer row
    rides the table), so the source would read stale forever and
    every "Sincronizar tudo" would re-trigger it. The marker
    (written under the same lock the workers' writes serialize
    through) stamps the run's own moment — a no-op run is honestly
    fresh.

    [1.0.0.11] THE FRESHNESS POLICY (the combined review's P1 — the
    marker used to ride unconditionally, so a PARTIAL/ERROR run made
    the source look fresh for 24h while most issuers were never
    attempted): `ok` gates the timestamp. A fully-OK run stamps `now`
    (the source reads fresh); a partial/error run writes the SAME
    row with an EMPTY synced_at — the newest row reads "" and the
    freshness probe (the b3_dividends arm reads the marker's own
    status) answers STALE, so the next startup/auto-sync/stale-only
    pass retries the source. The OK'd issuers keep their own fresh
    per-root rows, so the retry walks only what did not land.

    [1.0.0.16] THE CALLER'S GATE — "ok" is the caller's own verdict
    now: a COMPLETED healthy-majority walk (ok ≥ degraded + errors,
    breaker never fired) also passes True (the fresh-install report:
    a permanent degraded tail made "fully OK" unreachable and the
    source read never-synced over 8.1k rows). See sync_all's marker
    block for the full contract.
    """
    try:
        conn.execute(
            "INSERT OR REPLACE INTO sync_state "
            "(ticker, synced_at, cash_count, stock_count, sub_count) "
            "VALUES (?, ?, 0, 0, 0)",
            (_BULK_MARKER, (now if ok else "")),
        )
        conn.commit()
    except Exception:
        pass


def sync_all(
    force: bool = True,
    trace_id: str = "",
    on_progress=None,
) -> dict:
    """[v1.5 fix1] Re-fetch dividends for every tracked ticker.

    The painel can't pass a company, and sync() without a ticker is a
    hard error — which the old dispatch silently reported as success
    (the row stayed "desatualizado" forever). This bulk entry point:

      1. Targets = tickers in sync_state (seeded from acoes.db when the
         table is empty).
      2. [v2.1.10] The BDRX constituents join the targets EVERY run
         (deduped) — the BDRs subtab's full coverage (the DDM agenda
         no longer carries BDR rows; only the per-ticker B3 source
         answers for them, and only visited company pages ever synced).
      3. Re-fetches each (force=True default — freshness comes from the
         LAST sync_state row, so a no-op run must still write rows).
      4. Reports per-ticker progress via the optional on_progress
         callback: {"ticker", "status", "done", "total"}.

    [1.0.0.8] THE BULK REPAIR — the user's report ("[b3_div] takes
    forever, it goes individually. we need to fix those dbs, they must
    populate with data"): a fresh install seeded only acoes.db's ~380
    tickers serially (0.1s sleep each — 5-10 min for ~3k rows) while
    the old agent-era database carries the WHOLE market (~80.8k rows
    across ~2,045 issuing roots). Three moves, pinned by the new test
    file (tests/data_sources/b3/api/test_dividends_bulk.py):

      - THE UNIVERSE: the instruments catalog's share-class roots
        (_catalog_roots — ~2,045 distinct issuing roots) join the
        tracked tickers ∪ BDRX, deduped; the disclosure mirrors the
        BDRX style ("catalog_seeded": the count of NEW roots this run
        pulled in, or "catalog_unavailable" when the catalog read came
        back empty — a fresh machine before the b3-api-instruments
        first sync says so honestly).
      - THE ROOT DEDUP: the targets mix full tickers (PETR4 —
        tracked/BDRX) and issuer roots (PETR — catalog) whose fetches
        are the SAME company data (the proventos API answers per
        ISSUING ROOT: GetListedSupplementCompany serves PETR3/PETR4/
        PETR11's history at once), so the EXECUTION universe
        normalizes to the issuing root: issuers = {t[:4] for t in
        targets} — PETR4 never re-fetches what PETR already answers.
      - THE PARALLEL FETCH + SERIALIZED WRITES: 6 ThreadPoolExecutor
        workers run the fetches concurrently (~2,045 issuers × ~0.6s
        ≈ 3-4 min instead of forever-serial; the old 0.1s pace sleep
        is GONE — the politeness IS the 6-worker cap); each worker's
        sync() serializes its writes through the module-level
        _WRITE_LOCK (dividends.db rides journal=delete until the
        launcher's WAL pass — 6 unguarded writers would "database is
        locked"), and one issuer's failure NEVER kills the run — the
        old loop let one raise abort the whole sync-all; now _one()
        catches it, the pair counts as an error, and the run
        completes (the count answers the caller).

    Returns {"status": "ok"|"error", "total", "ok", "errors", ...}
    ("total" is the ISSUER count — the deduped execution universe).
    """
    from datetime import datetime as _dt

    tracked = _tracked_tickers()
    seeded = False
    if not tracked:
        tracked = _acoes_tickers()
        seeded = bool(tracked)
    # [v2.1.10] THE BDRX UNIVERSE — union with whatever is already
    # tracked (first run adds ~90 BDR tickers; later runs only pick
    # the quarterly rebalance's newcomers).
    # [1.0.0.60] THE SEEDED LABEL NARROWED — bdrx/bridge/etf newcomers
    # no longer flip ``seeded`` (the user's log read "81 emissores
    # (seeded)" over a walk whose universe came from sync_state's
    # own stale retries — the label lied). ``seeded`` now means ONLY
    # "the walk bootstrapped from the seed arms because sync_state
    # was empty"; each arm's own count rides the result
    # (bdrx_seeded / bridge_seeded / etf_seeded) as ever.
    bdrx_tks = _bdrx_tickers()
    seen = {t.upper() for t in tracked}
    bdr_new = [t for t in bdrx_tks if t not in seen]
    if bdr_new:
        tracked = sorted(set(tracked) | set(bdr_new))

    # [1.0.0.10] THE TARGETED UNIVERSE — the user's own two arms:
    # the bridge's CVM companies + the ETF roots (BDRX above already
    # covers the BDR half of "some BDRs and ETFs have proventos");
    # the 1.0.0.8 whole-catalog walk (_catalog_roots — every ~2,584
    # root, dead source day × 30s timeout = the never-ending run) is
    # RETIRED from the universe.
    bridge_tks = _bridge_tickers()
    seen = {t.upper() for t in tracked}
    bridge_new = [t for t in bridge_tks if t not in seen]
    if bridge_new:
        tracked = sorted(set(tracked) | set(bridge_new))
    etf_roots = _etf_roots()
    implied_roots = {t[:4] for t in tracked if len(t) >= 4}
    etf_new = [r for r in etf_roots if r not in implied_roots]
    if etf_new:
        tracked = sorted(set(tracked) | set(etf_new))

    if not tracked:
        # every seed arm is necessarily empty here (any ticker would
        # have joined above) — say ALL of them, so a zero-run never
        # reads as "nothing to do" when the SEED was blind.
        return {
            "status": "ok", "total": 0, "ok": 0, "errors": 0,
            "bdrx_unavailable": True,
            "bridge_unavailable": True,
            "etf_unavailable": True,
            "detail": "nenhum ticker rastreado (abra uma empresa para "
                      "sincronizar dividends sob demanda)",
        }

    # [1.0.0.8] THE ROOT DEDUP — the execution universe: the targets
    # mix full tickers (PETR4, tracked/BDRX) and issuer roots (PETR,
    # the ETF arm) whose fetches are the SAME company data — normalize
    # to the issuing root so PETR4 never doubles PETR's one call.
    # [1.0.0.16] THE ROOT-SHAPE GATE — the seed tables can carry legacy
    # junk identities (the user's logs: "8011", "0000", "2ª N", "NÃO",
    # "468-" — old acoes/bridge rows; the endpoint HANGS on malformed
    # issuer codes, so each junk root burned one 8s ReadTimeout per
    # walk and fed the 13:35 error wall). An issuing root is FOUR
    # alphanumeric characters with at least one letter (B3SA rides, a
    # digit may be the stem); everything else never joins the walk,
    # and the filtered count rides the result.
    # [1.0.0.18] the strip (deepseek's P3): the predicate normalizes
    # internally, so the universe the walk sends must be the SAME
    # normalized string the gate judged — never a raw whitespace-
    # padded root.
    raw_roots = {(t[:4] or "").strip().upper()
                 for t in tracked if len(t) >= 4}
    junk_roots = sorted(r for r in raw_roots
                        if not _is_issuer_root(r))
    issuers = sorted(r for r in raw_roots if _is_issuer_root(r))
    if junk_roots:
        _progress(f"[b3_div] sync_all: {len(junk_roots)} raízes fora "
                  "do formato de emissor filtradas")

    # [1.0.0.10] THE INCREMENTAL SKIP — force=False walks only the
    # issuers whose root is MISSING or older than 24h (the same-day
    # re-click answers "0 attempted, N skipped" in seconds; the
    # freshness marker below keeps the source honestly fresh).
    skipped = 0
    if not force:
        last = _root_last_sync()
        now_iso = datetime.now().isoformat()
        fresh_roots: set[str] = set()
        for root, ts in last.items():
            try:
                age = (_dt.fromisoformat(now_iso)
                       - _dt.fromisoformat(ts)).total_seconds()
                if age < 24 * 3600:
                    fresh_roots.add(root)
            except (ValueError, TypeError):
                pass
        if fresh_roots:
            skipped = sum(1 for i in issuers if i in fresh_roots)
            issuers = [i for i in issuers if i not in fresh_roots]

    if not issuers:
        # [1.0.0.10 → 1.0.0.17] THE NO-OP ARM, GUARDED (openai's P2.2 —
        # the arm used to stamp the source fresh UNCONDITIONALLY, so an
        # all-junk universe or a poisoned-skip set could read as a
        # verified walk): the marker stamps ONLY when at least one root
        # was genuinely verified fresh (<24h — the skip's own evidence);
        # an all-junk universe answers the honest zero — no stamp, the
        # filtered count rides the result, and the source keeps its
        # previous state (a fresh walk needs at least one verified
        # root).
        stamped = False
        if skipped > 0:
            try:
                conn = connect(read_only=False)
                try:
                    ensure_schema(conn)
                    _write_bulk_marker(conn, datetime.now().isoformat())
                    stamped = True
                finally:
                    conn.close()
            except Exception:
                pass
        if stamped:
            _progress(f"[b3_div] sync_all: {skipped} emissores já "
                      "frescos (<24h) — nada a re-buscar")
            detail = (f"{skipped} emissores já frescos (<24h) — "
                      "nada a re-buscar (forçar: o botão Forçar "
                      "sincronização re-busca todos)")
        else:
            _progress("[b3_div] sync_all: nenhum emissor válido a "
                      "buscar — a fonte não leu atualizada")
            detail = ("nenhum emissor válido a buscar "
                      "(raízes fora de formato filtradas — nada "
                      "verificado, a fonte não leu atualizada)")
        result = {
            "status": "ok", "total": 0, "ok": 0, "errors": 0,
            "skipped": skipped, "seeded": seeded,
            "detail": detail,
        }
        if junk_roots:
            # [1.0.0.17] the disclosure the early return used to drop
            # (openai's P2.2: the filtered count is the honest answer
            # when the whole universe was junk)
            result["filtered_roots"] = len(junk_roots)
        return result

    ok = errors = degraded = done = 0
    from concurrent.futures import (
        ThreadPoolExecutor, wait, FIRST_COMPLETED,
    )
    workers = min(6, max(1, len(issuers)))
    _progress(f"[b3_div] sync_all: {len(issuers)} emissores"
              f"{' (seeded)' if seeded else ''} — {workers} workers em"
              f" paralelo...")

    def _one(issuer: str):
        # one failure never kills the run (the old loop let one raise
        # abort the whole sync-all) — the count answers the caller.
        try:
            # [1.0.0.18] THE SELECTED-ROOT FETCH (openai's P1-A — the
            # stale-root canary): the prefilter above already decided
            # WHO is stale (no row, or older than 24h); the worker must
            # FORCE the fetch, because sync()'s own skip path answers
            # "skipped" for ANY existing row without checking its age —
            # an expired root would answer skipped, ride the ok
            # bucket, and a walk that fetched NOTHING could stamp the
            # source fresh on a stale row's ghost. The single-ticker
            # flow keeps its age-blind skip (the per-company on-demand
            # contract is unchanged); the bulk walk's age gate is the
            # prefilter itself.
            return issuer, sync(ticker=issuer, force=True,
                                trace_id=trace_id)
        except Exception as e:
            return issuer, {"status": "error",
                            "error": f"{type(e).__name__}: {e}"}

    # [1.0.0.10 → 1.0.0.12] THE CIRCUIT BREAKER, REPAIRED (the combined
    # review's P2s + the 1.0.0.12 reviews' blind-spot finding): (1) 15
    # consecutive NOT-OK results abort the walk — and the counter is
    # SHARED now (the 1.0.0.11 shape kept two independent streaks, so
    # an alternating error→degraded→error… outage — 14 + 14, neither
    # reaching 15 — could run forever: 28 consecutive unhealthy results
    # without a trip). `consecutive_not_ok` increments on BOTH error
    # and degraded and resets ONLY on a healthy ok/skipped/empty (the
    # two per-class counters stay for the disclosure); a healthy answer
    # still resets both streaks. (2) LAZY SUBMISSION — the universe is
    # NOT submitted upfront: the pool keeps at most `workers` futures
    # in flight and submits the next issuer only as one completes, so
    # at trip time "not started" is a REAL number (never a queued
    # future Future.cancel() cannot reach), and the disclosure carries
    # the three honest counts: completed · in_flight · not_started.
    #
    # [1.0.0.14] THE HALF-OPEN PROBE — the trip is no longer a blind
    # abort. The user's old-db report: a universe headed by a wall of
    # issuer roots the API does not know served 15 consecutive not-oks
    # at the SAME point on EVERY run — the walk never progressed past
    # the wall, "that bd will never finish". At trip time ONE raw GET
    # on a known-liquid issuer (PETR — _probe_source_alive) asks
    # whether the SOURCE is still answering: alive (HTTP 200 + real
    # JSON) means the streak was issuer-specific — the streaks reset
    # and the walk CONTINUES (the db finishes); anything else (timeout,
    # 5xx, the '""' degraded body) means the source is down and the
    # abort stays exactly the 1.0.0.13 behavior. A SECOND streak — 15
    # consecutive HTTP-empties (400/404, the "endpoint changed for
    # everyone" signature) — rides the same probe: an all-404 episode
    # aborts honestly, a junk wall flows through. `probes` counts the
    # revivals for the disclosure.
    consecutive_errs = 0
    consecutive_degraded = 0
    consecutive_not_ok = 0
    consecutive_http_empty = 0
    breaker_fired = False
    breaker_left = breaker_inflight = 0
    breaker_note = ""
    breaker_reason = ""
    probes = 0
    # [1.0.0.17] THE ALL-404 PURGE'S OWN LEDGER — the roots that got
    # an http-marked empty (400/404) THIS run: if the http-empty streak
    # trips with a dead probe, these are the endpoint-changed stamps
    # the abort must invalidate (openai's P1 — they never outlive the
    # run that wrote them).
    # [1.0.0.18] THE LEDGER STAYS OPEN UNTIL THE POOL EXITS — the
    # never-drained stragglers' roots join below (z.ai's P2: the
    # ledger only ever held drained roots, so an in-pool purge was
    # structurally blind to the futures still flying).
    http_empty_roots: set[str] = set()
    # [1.0.0.18] THE HEALTHY CANARY (openai's finding — the `ok` bucket
    # is too broad for the marker's own claim): an http-marked empty
    # (400/404) counts in `ok` for the VERDICT (the walk completed,
    # the endpoint answered SOMETHING) but never as the marker's
    # canary — only a genuinely healthy answer (real data, a
    # prefilter-verified skip, or a valid [] list) proves the SOURCE
    # itself is alive. A walk whose only "ok" answers are 404s is the
    # endpoint-changed shape and keeps the poison row.
    # [1.0.0.19] THE PREFILTER'S OWN EVIDENCE (openai's P2 — the mixed
    # run's false negative): the canary is SEEDED with the prefilter's
    # verified-fresh count. A root the skip judged <24h carries a row
    # only a prior COMPLETED walk's own healthy answer wrote (an
    # aborted all-404 run's stamps are purged, never survivors), so it
    # IS a healthy answer the walk already owns — but the 1.0.0.18
    # shape counted only the FETCHED answers, so the mixed run (fresh
    # roots skipped + every attempted stale root degraded — the
    # permanent-'""' machine's own daily shape) answered healthy_ok ==
    # 0 and wrote the poison row over evidence the skip itself
    # verified. The marker's contract keeps its own bar — at least one
    # healthy answer — now counted from BOTH halves of the walk.
    healthy_ok = skipped
    http_empty_count = 0
    # [1.0.0.18] THE PURGE FLAG — the abort path only MARKS the
    # purge; the purge itself runs after the pool exits (a purge
    # inside the pool races the stragglers' own stamps).
    purge_pending = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending: set = set()
        submitted = 0
        # [1.0.0.18] THE ABORT-TIME SNAPSHOT (openai's P1-C + z.ai's
        # P1 — a future that completes DURING the probe's own window
        # is done() at _abort's split but was never in a done_futs
        # batch: the old code promised "the drain owns it below" while
        # the drain only iterated done_futs — its fetch ran, its
        # result counted nowhere, and completed + inflight + left
        # broke the identity under real probe latency (z.ai's
        # 50ms-probe stress: 149/150 runs). _abort now snapshots the
        # done-but-undrained futures; the FINAL DRAIN after the while
        # loop owns exactly that set — every future lands in exactly
        # one bucket.
        abort_drain: set = set()

        def _submit_more() -> None:
            nonlocal submitted
            while len(pending) < workers and submitted < len(issuers):
                pending.add(pool.submit(_one, issuers[submitted]))
                submitted += 1

        def _abort(why: str) -> None:
            # the queued-but-unstarted futures die here; the
            # never-submitted tail is the honest not_started.
            # [1.0.0.17] THE HONEST SPLIT (z.ai's P2 — the 1/300 flake:
            # a future cancelled BEFORE its worker started it still
            # counted as "in flight", so the disclosure's own identity
            # n == completed + in_flight broke): cancel() returns True
            # only for a future that never ran — those join
            # breaker_left (not attempted, the honest bucket); the
            # ones that cannot cancel are genuinely running.
            # [1.0.0.18] THE ABORT-TIME SNAPSHOT (openai's P1-C — a
            # future that completed during the probe window is done()
            # here but was never in a done_futs batch; the old comment
            # promised "the drain owns it below" while the drain only
            # iterated done_futs — it was counted in NO bucket): the
            # done-but-undrained futures are snapshotted into
            # abort_drain; the FINAL DRAIN after the while loop drains
            # exactly that set. A future still running at this instant
            # stays "in flight" even if it completes a moment later —
            # the disclosure is an abort-time snapshot, and its root
            # joins the purge ledger after the pool exits.
            nonlocal breaker_fired, breaker_left, breaker_inflight
            nonlocal breaker_reason
            breaker_fired = True
            breaker_reason = why
            abort_drain.clear()
            abort_drain.update(f2 for f2 in pending if f2.done())
            cancelled = 0
            running = 0
            for f2 in pending:
                if f2 in abort_drain:
                    continue          # finished BEFORE the abort — the
                                     # final drain below counts it
                if f2.cancel():
                    cancelled += 1     # never started — not attempted
                else:
                    running += 1       # genuinely running (a future
                                      # finishing after this snapshot
                                      # stays "in flight")
            breaker_left = len(issuers) - submitted + cancelled
            breaker_inflight = running
            _progress(
                f"[b3_div] sync_all: circuit breaker — {why}, "
                f"abortando ({breaker_left} não tentados, "
                f"{breaker_inflight} em voo)")

        def _drain(fut) -> None:
            """[1.0.0.18] ONE future's own verdict — the counting the
            done_futs loop used to inline. The FINAL DRAIN reuses it
            for the futures that completed during the probe window
            (openai's P1-C): same buckets, same streaks, same ledger."""
            nonlocal ok, degraded, errors, done
            nonlocal consecutive_errs, consecutive_degraded
            nonlocal consecutive_not_ok, consecutive_http_empty
            nonlocal healthy_ok, http_empty_count
            issuer, r = fut.result()
            st = r.get("status")
            # [1.0.0.9] openai P2 — THE THREE BUCKETS: "empty" (a
            # valid empty list — the API was consulted and answered
            # no dividends) stays ok; "degraded" (the empty-STRING
            # body the module itself documents as the upstream
            # outage) is its own bucket — NOT ok (an all-degraded
            # run can never report complete success — no rows
            # landed, no sync_state was written) and not error (the
            # issuers did not fail — the source answered a known-
            # degraded payload).
            # [1.0.0.11 → 1.0.0.12] …and a degraded answer is NOT
            # HEALTHY either (the review's outage finding): it
            # feeds the SHARED not-ok streak — an alternating
            # error/degraded outage trips at 15 unhealthy answers
            # in a row (the 1.0.0.11 two-streak shape never would:
            # 14 + 14 alternating = 28 unhealthy, no trip); an
            # ok/empty still resets EVERY streak.
            # [1.0.0.14] …and the HTTP-EMPTY streak (400/404 —
            # the no-proventos classification) builds ONLY on the
            # http-marked empties: a []-empty, an ok, a degraded
            # (the endpoint demonstrably answers 200) or an error
            # all break the "404 for everyone" pattern and reset
            # it.
            # [1.0.0.18] …and the marker's canary is its own count
            # (openai's finding): an http-marked empty rides `ok`
            # for the verdict but never counts as healthy evidence.
            if st in ("ok", "skipped", "empty"):
                ok += 1
                consecutive_errs = 0
                consecutive_degraded = 0
                consecutive_not_ok = 0
                if st == "empty" and r.get("http_status") in (400, 404):
                    consecutive_http_empty += 1
                    http_empty_count += 1
                    # [1.0.0.17] the purge's own ledger — this root's
                    # stamp is provisional until the run's verdict
                    http_empty_roots.add(issuer)
                else:
                    consecutive_http_empty = 0
                    healthy_ok += 1
            elif st == "degraded":
                degraded += 1
                consecutive_degraded += 1
                consecutive_not_ok += 1
                consecutive_http_empty = 0
                # degraded NEVER resets the error streak (the known
                # outage shape); an ok/empty still resets BOTH.
            else:
                errors += 1
                consecutive_errs += 1
                consecutive_not_ok += 1
                consecutive_degraded = 0
                consecutive_http_empty = 0
            done += 1
            if on_progress is not None:
                try:
                    on_progress({"ticker": issuer, "status": st,
                                 "done": done,
                                 "total": len(issuers)})
                except Exception:
                    pass

        def _drain_and_check(fut) -> None:
            """[1.0.0.17 → 1.0.0.18] THE BREAKER CHECKS RUN AFTER THE
            FUTURE (z.ai's P2, shape two — the abort `break` used to
            discard the rest of the done batch: their fetches ran,
            their results fell out of the verdict counts): every
            completed future drains into the counts FIRST, then the
            streaks decide. The `while pending and not breaker_fired`
            owns the exit; the guards' own `not breaker_fired` makes
            the FINAL DRAIN's calls no-ops after an abort."""
            nonlocal probes, breaker_note, purge_pending
            nonlocal consecutive_errs, consecutive_degraded
            nonlocal consecutive_not_ok, consecutive_http_empty
            _drain(fut)
            if (consecutive_not_ok >= _BREAKER_LIMIT
                    and not breaker_fired):
                alive, note = _probe_source_alive()
                if alive:
                    probes += 1
                    _progress(
                        f"[b3_div] sync_all: circuit breaker — "
                        f"{consecutive_not_ok} resultados não-ok "
                        f"consecutivos ({consecutive_errs} erros / "
                        f"{consecutive_degraded} degradados); "
                        f"{note} — emissores ruins, não a fonte: "
                        "continuando o passeio")
                    consecutive_errs = 0
                    consecutive_degraded = 0
                    consecutive_not_ok = 0
                    consecutive_http_empty = 0
                else:
                    breaker_note = note
                    _abort(
                        f"{consecutive_not_ok} resultados não-ok "
                        f"consecutivos ({consecutive_errs} erros / "
                        f"{consecutive_degraded} degradados); "
                        f"{note}")
            elif (consecutive_http_empty >= _BREAKER_LIMIT
                    and not breaker_fired):
                alive, note = _probe_source_alive()
                if alive:
                    probes += 1
                    _progress(
                        f"[b3_div] sync_all: "
                        f"{consecutive_http_empty} vazios-HTTP "
                        f"consecutivos; {note} — emissores sem "
                        "página de proventos, não a fonte: "
                        "continuando o passeio")
                    # [1.0.0.19] AN ALIVE PROBE RESETS EVERY STREAK
                    # (deepseek's P2-4 — this branch used to reset only
                    # the http-empty streak it tripped on, the other
                    # three riding their construction-time zeros: an
                    # http-marked empty rides the ok bucket, which
                    # zeroes errs/degraded/not_ok before this streak
                    # can even build — harmless by construction, but
                    # the invariant the sibling branch above honors
                    # (all four resets) now holds HERE too, structurally
                    # rather than by accident).
                    consecutive_errs = 0
                    consecutive_degraded = 0
                    consecutive_not_ok = 0
                    consecutive_http_empty = 0
                else:
                    breaker_note = note
                    _abort(
                        f"{consecutive_http_empty} vazios-HTTP "
                        f"consecutivos; {note} — o endpoint pode ter "
                        "mudado (400/404 para todos)")
                    # [1.0.0.17 → 1.0.0.18] THE ALL-404 PURGE, MARKED
                    # (the endpoint-changed signature invalidates
                    # THIS run's http-empty stamps — openai's P1).
                    # The purge itself no longer runs here: it runs
                    # AFTER the pool exits, over the drained ledger
                    # UNION the stragglers' roots (z.ai's P2 — an
                    # in-pool purge raced the workers still flying
                    # and was structurally blind to them).
                    purge_pending = True

        _submit_more()
        while pending and not breaker_fired:
            done_futs, _ = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done_futs:
                pending.discard(fut)
                _drain_and_check(fut)
            if not breaker_fired:
                _submit_more()

        # [1.0.0.18] THE FINAL DRAIN — the abort snapshot's own promise
        # (openai's P1-C + z.ai's P1): every future that completed
        # BEFORE the abort (the probe window's done-at-split set) is
        # drained here — their fetches ran, their results count, their
        # roots join the purge ledger. Futures still running at abort
        # time stay "em voo" (the disclosure is an abort-time
        # snapshot); their roots join the ledger below, after the pool.
        for fut in list(abort_drain):
            if fut in pending:
                pending.discard(fut)
                _drain_and_check(fut)

    # [1.0.0.18] THE POOL HAS EXITED — every worker finished. The
    # futures that were running at abort time completed during the
    # executor's own exit wait: their verdict buckets keep the
    # abort-time snapshot (they stay "em voo"), but their stamps ride
    # the table like any other — the purge ledger must own their
    # roots (z.ai's P2: n=15 → 0 survivors by construction; n=16 → 1;
    # n=40 → 5 under the old in-pool purge).
    if purge_pending:
        straggler_roots: set[str] = set()
        for fut in list(pending):
            if fut.cancelled():
                continue          # never ran — no fetch, no stamp
            try:
                issuer, r = fut.result()
            except Exception:
                continue
            if (isinstance(r, dict) and r.get("status") == "empty"
                    and r.get("http_status") in (400, 404)):
                straggler_roots.add(issuer)
        # the drained ledger ∪ the stragglers — a root no future of
        # this run wrote a 0/0/0 stamp for is never touched
        _purge_run_empty_stamps(http_empty_roots | straggler_roots)

    _progress(f"[b3_div] sync_all done: {ok} ok, {degraded} degraded, "
              f"{errors} errors")
    # [1.0.0.9] the honest verdict: ok only when nothing degraded and
    # nothing errored; a degraded-but-alive run is "partial" (the
    # source answered its known-degraded payload — re-run later).
    if errors >= len(issuers) and len(issuers) > 0:
        overall = "error"
    elif degraded or errors or breaker_fired:
        overall = "partial"
    else:
        overall = "ok"
    result = {
        "status": overall,
        "total": len(issuers),
        "ok": ok,
        "degraded": degraded,
        "errors": errors,
        "skipped": skipped,
        "seeded": seeded,
    }
    # [1.0.0.14] the probe-revival disclosure — a walk that CONTINUED
    # past a trip says so (the honest "the source was alive; those
    # issuers are the problem, not the endpoint").
    if probes:
        result["probes"] = probes
    if breaker_fired:
        result["breaker"] = breaker_left
        result["breaker_inflight"] = breaker_inflight
        result["breaker_completed"] = done
        # [1.0.0.57] THE DETAIL NO LONGER REPEATS THE PROBE (the user's
        # log carried "sonda PETR4 falhou: ReadTimeout" TWICE in one
        # line — the breaker reason and the trailing parenthetical
        # said the same thing twice): the probe's own note leads with
        # the source-level read now ("a fonte não está respondendo
        # (sonda de saúde: …)"), so the tail adds only the advice.
        result["detail"] = (
            "circuit breaker: "
            + (breaker_reason
               or (f"{consecutive_not_ok} resultados não-ok "
                   f"consecutivos ({consecutive_errs} erros / "
                   f"{consecutive_degraded} degradados)"))
            + f" — {breaker_left} emissores não tentados, "
              f"{breaker_inflight} em voo, {done} concluídos"
            + (f"; {breaker_note}" if breaker_note else "")
            + " — rode novamente mais tarde"
        )
    elif probes:
        result["detail"] = (
            f"{probes} sondas da fonte responderam viva — o passeio "
            "continuou pelos emissores sem proventos até o fim"
        )
    # [v2.1.14] The BDRX seed disclosure: how many constituents this
    # run pulled in (0 when they were all tracked already — coverage
    # complete), or the honest "unavailable" when the seed list came
    # back empty.
    if bdrx_tks:
        result["bdrx_seeded"] = len(bdr_new)
    else:
        result["bdrx_unavailable"] = True
    # [1.0.0.10] the two new arms' own disclosures — the bridge arm
    # counts NEW tickers; the ETF arm counts NEW roots not already
    # implied by the targets.
    if bridge_tks:
        result["bridge_seeded"] = len(bridge_new)
    else:
        result["bridge_unavailable"] = True
    if etf_roots:
        result["etf_seeded"] = len(etf_new)
    else:
        result["etf_unavailable"] = True

    # [1.0.0.10 → 1.0.0.11 → 1.0.0.16] THE MARKER — the source's own
    # freshness stamp. [1.0.0.11] a partial/error run must never
    # make the source look fresh for 24h while most issuers never
    # landed (the combined review's P1 — the poison row with an EMPTY
    # synced_at). [1.0.0.16] THE COMPLETED-WALK GATE (the user's
    # fresh-install report: "Fontes jamais sincronizadas:
    # b3_dividends" over a dividends.db with 8.1k rows, every
    # restart re-walking): a walk that COMPLETED (breaker never
    # fired) with at least one healthy answer stamps fresh — the
    # walk did its job, and the unhealthy roots keep no row of their
    # own, so the incremental skip retries exactly them on the next
    # pass (a same-day manual sync re-walks them; the startup
    # auto-sync waits the 24h window).
    # [1.0.0.17] THE MAJORITY REQUIREMENT RETIRED (the user's report:
    # "with that, b3_dividends — desatualizado — will always be like
    # that, always there will be a warning" — the 14:51 walk, 2 ok /
    # 73 degraded / 0 errors, 4 probe revivals: the machine's ~73
    # no-proventos issuers answer the '""' payload PERMANENTLY, so a
    # majority gate could never pass and the warning would never
    # clear): a COMPLETED walk with ONE healthy answer stamps. The
    # healthy answer is the canary — PETR4's family answering real
    # data proves the source itself is alive (the same question the
    # probe asks, answered by the walk's own evidence); an
    # all-'""'-everyone outage has healthy_ok == 0 (no canary answers)
    # and keeps the poison row; a breaker abort (dead source) keeps it
    # too. The 1.0.0.11 poison-row contract owns the honest halves.
    # The incremental no-op arm above keeps its own guarded stamp
    # (every root it skipped was genuinely verified fresh <24h).
    # [1.0.0.18] THE CANARY IS THE HEALTHY ANSWER ITSELF (openai's
    # finding — the `ok` bucket was too broad for the claim): an
    # http-marked empty (400/404) is an ok VERDICT but never a canary
    # — a walk whose only ok answers are 404s is the endpoint-changed
    # shape, and a stale row can no longer serve as the evidence
    # either (the selected-root fetch above): only real data, a
    # prefilter-verified skip, or a valid [] list proves the source
    # alive. The partial verdict names the split (deepseek's P2 — a
    # stamped minority must disclose its own health).
    # [1.0.0.50] openai's P2 on the 49 reviews — THE ERRORS CLAUSE:
    # a walk with hard ROOT ERRORS (timeouts, ladder-surviving 5xx)
    # can still stamp the source fresh, and the stale-only startup
    # pass then never retried the failed roots (the marker said
    # fresh for 24h over roots that landed nothing). A walk with
    # errors keeps the poison row now — the 1.0.0.17 contract stays
    # intact (the PERMANENT degraded/'""' tail and the honest []
    # empties still stamp; those are answers, not failures), and the
    # next stale pass re-walks EXACTLY the errored roots (the
    # incremental skip owns the healthy ones — cheap and honest).
    # [1.0.0.60] THE ERRORS TOLERANCE (the user's own report: the
    # startup walk — 1317 ok / 74 degraded / 7 errors over 1398
    # emitters — left b3_dividends "desatualizado" and every boot
    # re-walked the whole universe; the .50 errors clause was written
    # for the dominated-by-errors shape, but a 0.5% timeout tail is
    # the REAL-machine shape): a completed walk whose hard errors are
    # a small minority (≤2% of the issuers, capped at 25) still
    # stamps fresh. The errored roots keep no row of their own, so
    # the next incremental pass retries EXACTLY them (the skip reads
    # per-root rows, not the marker); the startup's stale-only pass
    # waits the TTL window — the fair trade. A run dominated by
    # errors, an aborted walk, or a walk with no healthy answer
    # keeps the poison row as ever.
    # [1.0.0.61] THE TOLERANCE'S OWN TWO LEGS (z.ai Q3 + openai P2 on
    # the 60 reviews — both RAN counterexamples):
    # · THE ATTEMPTED SET — the .60 denominator counted SKIPPED roots,
    #   so a walk that skipped 1390 fresh roots, attempted 8 and
    #   hard-failed 7 of them (87.5% of the ATTEMPTS) still stamped,
    #   and the same ≤25 roots could fail forever behind the fresh
    #   marker. The tolerance now scales with the ATTEMPTED set
    #   (len(issuers) − skipped): the user's real full walk (1398
    #   attempted → 25) still stamps; a retry-tail walk (8 attempted
    #   → 0) poisons and heals itself at the cost of a few cheap
    #   fetches.
    # · THE MINORITY CANARY STAYS (openai's P2 on the 60 reviews,
    #   DELIBERATELY NOT EXECUTED as a majority gate): openai's
    #   counterexample — 7 ok / 91 degraded / 2 errors, no breaker —
    #   stamps fresh under the [1.0.0.17] minority-canary contract.
    #   That contract is the USER'S OWN machine's shape (the 14:51
    #   walk: 2 ok / 73 degraded — the permanent-'""' tail; a
    #   majority gate was "the unreachable demand" and every boot
    #   re-walked the whole universe — the exact 1.0.0.60 bug the
    #   tolerance round retired). A REAL outage trips the 15-
    #   consecutive breaker before this branch ever runs; openai's
    #   spaced-healthy contrivance stamps with the SPLIT disclosed by
    #   name ("7 saudáveis, 91 degradadas" — never a silent fresh),
    #   and the degraded roots keep no row so every manual sync
    #   retries exactly them. The disclosed trade, not a hidden one.
    _attempted = max(1, len(issuers) - skipped)
    _err_tol = min(25, max(0, _attempted // 50))
    stamp_fresh = (not breaker_fired and healthy_ok > 0
                   and errors <= _err_tol)
    try:
        conn = connect(read_only=False)
        try:
            ensure_schema(conn)
            # the gate: a fully-OK run OR a completed walk with at
            # least one HEALTHY answer stamps the source fresh;
            # anything else writes the failed marker (empty ts) — the
            # honest poison row.
            _write_bulk_marker(conn, datetime.now().isoformat(),
                               ok=stamp_fresh)
        finally:
            conn.close()
    except Exception:
        pass
    if junk_roots:
        result["filtered_roots"] = len(junk_roots)
    if http_empty_count:
        # the disclosure the verdict owes its reader (openai): a run
        # that counted 404s among its ok answers says so
        result["http_empty"] = http_empty_count
    if stamp_fresh and overall == "partial":
        # the partial walk that CARRIED itself — the box's line says
        # the source is fresh, NAMES the split, and the unhealthy
        # roots will retry. [1.0.0.60] the errors tolerance's own
        # disclosure: a stamped walk that still owes retries says so
        # by name (never a silent tail).
        split = (f"{healthy_ok} saudáveis, {degraded} degradadas"
                 + (f", {http_empty_count} vazios-HTTP"
                    if http_empty_count else "")
                 + (f", {errors} erros" if errors else ""))
        result["detail"] = (
            (result.get("detail") or "")
            + (" — " if result.get("detail") else "")
            + f"o passeio terminou e a fonte leu atualizada ({split}"
              " — as raízes não-saudáveis re-tentam no próximo sync "
              "manual ou quando o TTL expirar)"
        ).strip(" —")
    return result


def _normalize_date(date_str: str | None) -> str | None:
    """Convert DD/MM/YYYY -> YYYY-MM-DD."""
    if not date_str:
        return None
    v = str(date_str).strip()
    if not v:
        return None
    parts = v.split("/")
    if len(parts) != 3:
        return None
    try:
        d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
        return f"{y:04d}-{m:02d}-{d:02d}"
    except (ValueError, IndexError):
        return None


def _parse_rate(val: str | None) -> float | None:
    """Parse BRL rate — B3 uses comma as decimal separator."""
    if not val:
        return None
    try:
        return float(str(val).replace(",", "."))
    except (ValueError, TypeError):
        return None


def _store_company_info(conn, item, ticker, now,
                          class_tks: list[str] | None = None) -> int:
    """Store company info from the API response (codeCVM, shares,
    capital, etc.).

    [1.0.0.9] openai P1 — the row lands under the FETCH identity (the
    issuing root, when a bulk pass called it) AND under every resolved
    share-class ticker (class_tks — PETR4's own reader queries `WHERE
    ticker = 'PETR4'` and finds the issuer-level identity there).
    """
    targets = [ticker] + [t for t in (class_tks or []) if t != ticker]
    for tk in targets:
        conn.execute(
            "INSERT OR REPLACE INTO company_info "
            "(ticker, issuing_company, code_cvm, trading_name, segment, stock_capital, "
            "number_common_shares, number_preferred_shares, total_number_shares, "
            "round_lot, quoted_per_share_since, has_common, has_preferred, "
            "common_shares_form, preferred_shares_form, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tk,
             (item.get("code") or "").strip(),
             (item.get("codeCVM") or "").strip(),
             (item.get("tradingName") or "").strip(),
             (item.get("segment") or "").strip(),
             (item.get("stockCapital") or "").strip(),
             (item.get("numberCommonShares") or "").strip(),
             (item.get("numberPreferredShares") or "").strip(),
             (item.get("totalNumberShares") or "").strip(),
             (item.get("roundLot") or "").strip(),
             _normalize_date(item.get("quotedPerSharSince")),
             (item.get("hasCommom") or "").strip(),
             (item.get("hasPreferred") or "").strip(),
             (item.get("commonSharesForm") or "").strip(),
             (item.get("preferredSharesForm") or "").strip(),
             now),
        )
    return len(targets)


def _store_cash_dividends(conn, items, ticker, now) -> int:
    """[WebUI v1.6 fix1] MERGE instead of replace.

    The B3 API returns only a recent window of events (~18-30 rows ≈
    2 years). The old DELETE-all-then-INSERT wiped older events on every
    re-sync, so dividends.db could never accumulate history and the
    Proventos tab was stuck at the API window. Now each incoming event
    replaces only its own prior copy (matched on the stable identity:
    ticker + ISIN + approved_on + last_date_prior + label — corrections
    to rate/payment_date/remarks land as updates); events that already
    fell out of the API window are PRESERVED, so the database accumulates
    history over time.

    [1.0.0.9] openai P1 — THE IDENTITY: each event stores under the
    class ticker its ISIN resolves to (BRPETRACNPR6 → PETR4), falling
    back to the fetch identity (the issuing root) when the catalog
    cannot resolve it — the canonical `WHERE ticker = ?` reads find
    the bulk pass's rows through the class identity.
    """
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("assetIssued") or "").strip()  # B3 uses assetIssued for ISIN in cash dividends
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM cash_dividends WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO cash_dividends (ticker, label, isin_code, approved_on, last_date_prior, rate, related_to, payment_date, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("rate")),
             (item.get("relatedTo") or "").strip(),
             _normalize_date(item.get("paymentDate")),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count


def _store_stock_dividends(conn, items, ticker, now) -> int:
    # [v1.6 fix1] Same MERGE semantics as cash_dividends — preserve
    # bonificações/desdobramentos/grupamentos that fell out of the API
    # window (rare events; losing an old desdobramento is exactly the kind
    # of history the Proventos tab needs).
    # [1.0.0.9] the class-ticker identity rides here too (openai P1).
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("isinCode") or item.get("assetIssued") or "").strip()
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM stock_dividends WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO stock_dividends (ticker, label, isin_code, approved_on, last_date_prior, factor, asset_issued, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("factor")),
             (item.get("assetIssued") or "").strip(),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count


def _store_subscriptions(conn, items, ticker, now) -> int:
    # [v1.6 fix1] Same MERGE semantics as cash_dividends (preserve
    # subscriptions outside the API window).
    # [1.0.0.9] the class-ticker identity rides here too (openai P1).
    isins = _isin_tickers()
    count = 0
    for item in items:
        isin = (item.get("isinCode") or item.get("assetIssued") or "").strip()
        approved = _normalize_date(item.get("approvedOn"))
        if not isin or not approved:
            continue
        store_tk = isins.get(isin.upper()) or ticker
        ldp = _normalize_date(item.get("lastDatePrior"))
        label = (item.get("label") or "").strip()
        conn.execute(
            "DELETE FROM subscriptions WHERE ticker=? AND isin_code=? "
            "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?",
            (store_tk, isin, approved, ldp, label),
        )
        conn.execute(
            "INSERT INTO subscriptions (ticker, label, isin_code, approved_on, last_date_prior, percentage, asset_issued, price_unit, subscription_date, trading_period, remarks, _ingested_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (store_tk,
             label,
             isin,
             approved,
             ldp,
             _parse_rate(item.get("percentage")),
             (item.get("assetIssued") or "").strip(),
             _parse_rate(item.get("priceUnit")),
             _normalize_date(item.get("subscriptionDate")),
             (item.get("tradingPeriod") or "").strip(),
             (item.get("remarks") or "").strip(),
             now),
        )
        count += 1
    return count

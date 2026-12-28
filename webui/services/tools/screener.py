"""webui/services/tools/screener.py — the Screener tool (Ferramentas page) [v1.28].

The Ferramentas tab's SECOND tool: screen ONE ticker against its whole
SECTOR — not just the peers side by side, but the sector MEDIANS (the
user's ask: "its not just to compare with sector piers but sector
median… borrow ideas from comparison, expand").

Three layers, mirroring the PETR4_screener_dashboard.html concept and
expanding it:

  1. THE SUBJECT — ticker header (name, sector, last close, day change)
     + the sector-median KPI row (Mediana P/L / P/VPA / EV/EBITDA / ROE /
     Div Yield) + the Cotação Histórica card with the standard range
     pills (month-ends long, dailies short — the same two-resolution
     price_hist the comparison tool ships, subject only).
  2. THE SECTOR — every company of the subject's sector in one table
     (one class per company — the MOST LIQUID share, deduped by CNPJ
     root so PETR3/PETR4 never count twice), sorted by P/L
     cheapest-first, the subject row highlighted; then the P/L and ROE
     position charts (bars sorted, the subject in amber, the median as
     a dashed line — where the company sits inside its sector).
  3. THE VERDICT — the Meu Valor × Mediana do Setor table: each metric
     with my value, the sector median, the delta % and a verdict badge —
     cheap/expensive for valuation multiples and leverage (lower is
     better), above/below for quality metrics (ROE, ROA, margins, DY,
     growth — higher is better); then the grouped-bars chart of my
     value vs the median per metric.

Peer discovery = the bridge DB's ticker_map.setor_ativ (synced from CAD
/ FCA — one query for the whole sector). The subject's own sector falls
back to the CAD lookup when its bridge row has no setor_ativ yet.
Medians are computed over the sector companies INCLUDING the subject
(the median is a property of the SECTOR — consistent no matter which
ticker is screened; robust to outliers, that's why median not mean),
over AVAILABLE values only (a missing DY never drags the median), and
valuation multiples take POSITIVE values only (a negative P/L is a
loss, not a bargain — the v1.27 comparison rule).

Data layer = the same engines as the comparison tool (imported from
webui.services.tools.comparison — one implementation of the engine reads):
ratios mode + financials summary + quarterly growth per company, in a
ThreadPoolExecutor (max 8, engine_cache_scope per worker). Sector sizes
are bounded at 40 companies by liquidity (the subject always stays).

The payload rides the webui_payloads cache (namespace
"tools_screener_v1") keyed by the ticker on the composite fingerprint
of EVERY sector company PLUS the peer list itself — a new demonstração
of any peer rebuilds the medians, and a bridge resync that changes the
sector membership invalidates too. Rendered by a custom client renderer
(the initScreener half of initToolsPage in app.js).
"""
from __future__ import annotations

import re
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from webui.services.tools.comparison import (
    ComparisonService,
    _fmt,
    _row_value,
)
# [v1.28.3] The SHARED price-pill payload builder — the peers
# table's Cotação column wears the Ações price-band palette (the
# "price color scheme everywhere" rule; the multiples stay plain).
from webui.adapters.contract import price_pill as _pill
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]

# B3 ticker shape (same rule as comparison.py / api.py).
_TICKER_RE = re.compile(r"^[A-Z0-9]{4,6}$")

# Sector size bound — by cotahist liquidity (last 365 days of volume),
# the subject always kept. The B3 listed universe per sector stays well
# under this; the cap just bounds the FIRST build.
MAX_COMPANIES = 40

# Metric fetch concurrency.
_MAX_WORKERS = 8

# The only "cheap" metric where a NEGATIVE value is GOOD (net cash).
_NET_DEBT_LABEL = "Dívida Líq./EBITDA"

# Valuation multiples — median and verdict consider POSITIVE values
# only (a negative P/L is a loss, not a bargain).
_POSITIVE_ONLY_LABELS = {"P/L", "P/VPA", "EV/EBITDA", "PSR", "P/EBIT"}


class ScreenerService:
    """Screener tool — one screen(ticker) call, one JSON payload."""

    # v1 [v1.28]: original. v2 [v1.28.1]: the peers-table rows now carry
    # RAW numeric values alongside the formatted strings (price_raw,
    # mktcap_raw, roe_raw, …) — the client sorts the columns and paints
    # the best-of-each-column ✓ from them; cached v1 payloads lack the
    # keys, so the namespace moves. v3 [v1.28.2]: the delta is the
    # SIGNED distance (mine − med) / |med| — cached v2 payloads still
    # carry the ratio formula, whose sign flips on negative medians
    # (the heat tint contradicted the badge); they must not serve.
    # v4 [v1.28.4]: the vs_rows carry the POSITION keys (pos_rank/
    # pos_of/pos_fmt — the subject's rank per metric inside the
    # sector); cached v3 payloads lack them, so the namespace moves.
    # v5 [v2.0.3]: the Meu Valor × Mediana rows gained the multiples-
    # family/growth chips (the five new sheets + the margins ladder's
    # crescimento note) — cached v4 payloads are chip-less for them.
    _NS = "tools_screener_v5"

    # [v1.28.4] The Comparação's Mediana do Setor column rides its OWN
    # payload (the comparison itself stays fast — the medians compute
    # the WHOLE sector, the slow first build the screener already
    # knows). Same webui_payloads foundation, key = the reference
    # ticker, fingerprint = the same composite of every sector company
    # (identical to the screener's, so the two caches invalidate
    # together on any new demonstração/cotação/membership change).
    # [v1.28.8] v2: the medians now carry the fundamentalist range
    # chips — the v1 cache predates them (graceful, but chip-less).
    # [v2.0.3] v3: the medians gained the multiples-family/growth chips
    # too (P/L · PSR · P/VPA · P/EBIT · EV/EBITDA · Dívida Líq./EBITDA ·
    # Cresc. Receita YoY — the same _RANGE_ROWS the grid reads).
    _MED_NS = "tools_sector_medians_v3"

    # [1.0.0.29] THE MEDIANS BUILDING REGISTRY (openai's P2-1 on
    # 1.0.0.28 — the financeiro first-visit hang's last synchronous
    # leg): a cold sector's 40-peer medians walk ran MINUTES in the
    # request thread; the client's 180s abort only stopped WAITING —
    # the server kept walking and every reload queued behind the same
    # build. The walk now rides the Financeiro pane's own building
    # contract: an immediate ``building: true`` answer + ONE
    # background kick deduped on the SECTOR'S FINGERPRINT (the
    # composite is the sector's identity — two reference tickers of
    # the same sector share one in-flight build), the landed payload
    # parking in the payload cache the polls already read, and a
    # fresh failure surfaced to every poller for a short grace
    # window (the second pane sees the SAME error, never a spin).
    _MED_INFLIGHT: set[str] = set()
    _MED_INFLIGHT_GUARD = threading.Lock()
    # [1.0.0.30] THE FP-LESS SHELF (claude 1's P3 · deepseek's P3-4 ·
    # openai's P2 — "the route should answer building there too"):
    # a broken cache layer (fingerprint None) used to fall back to
    # the SYNCHRONOUS 40-peer walk ON THE HTTP ROUTE — exactly the
    # minutes-long first-visit stall the building contract exists to
    # kill, resurrected in the degraded state. The fp-less leg now
    # rides the same serve-or-kick shape over an IN-MEMORY shelf
    # (the payload cache is down — that's the whole premise), keyed
    # on the normalized sector, 15-minute TTL, bounded like every
    # shelf this repo owns.
    # [1.0.0.31] openai's P2-11 — THE SHELF IS ROOT-SCOPED: the key
    # rides (normalized sector, resolved data root) — a data-root
    # switch while the process lives can no longer serve the old
    # root's 15-minute row to the new root's pollers, and the
    # fp-less fence/failure keys carry the root too.
    _MED_FPLESS_CACHE: dict = {}
    _MED_FPLESS_GUARD = threading.Lock()
    _MED_FPLESS_TTL_S = 15 * 60.0
    _MED_FPLESS_MAX = 8
    # [1.0.0.30] THE SECTOR-LEVEL INFLIGHT — claude 1's P2-3: the
    # dedupe keyed on the composite fingerprint alone let a MOVING
    # fingerprint (a sync landing between polls re-stamps one peer)
    # spawn one peer walk PER POLL — his simulation: 6 polls, 6
    # concurrent 40-peer walks, exactly what a running sync does. A
    # walk for a SECTOR now fences the sector: while any build for the
    # sector is inflight, every poller (any fingerprint) rides the
    # building answer; the next poll after the landing can kick
    # again if its fingerprint still differs.
    # [1.0.0.31] openai's P2-9 — THE LEASE: the fence carries the
    # kick's own clock (``_MED_INFLIGHT_AT``); a worker that hangs
    # without reaching its finally held the fence FOREVER (no
    # timestamp, no takeover). After ``_MED_LEASE_S`` the next poll
    # reclaims the fence and re-kicks — the client's 12-minute
    # budget finally meets a server that can recover itself.
    _MED_INFLIGHT_SECTOR: set = set()
    _MED_INFLIGHT_AT: dict[str, float] = {}
    _MED_LEASE_S = 15 * 60.0
    # [1.0.0.32] THE KICK GENERATION (openai's P2 · z.ai's P3-1 on
    # the 1.0.0.31 reviews — the late-worker kill): a lease reclaim
    # hands the fence to a NEW worker, but the old worker's finally
    # used to discard the SAME key names unconditionally — a hung
    # worker waking after a reclaim killed the replacement's fence
    # (a third walk started while B still built) and its stale
    # payload could overwrite B's fresher one. Every kick now stamps
    # an OWNERSHIP generation on the fence keys; the worker publishes
    # only while it still owns the fence, and the finally is a
    # compare-and-delete (it releases exactly the generation it
    # acquired).
    _MED_INFLIGHT_GEN: dict[str, int] = {}
    _MED_KICK_SEQ: int = 0
    _MED_FAILED: dict[str, tuple[float, str]] = {}
    _MED_FAILED_GUARD = threading.Lock()
    _MED_FAILED_GRACE_S = 120.0
    # [1.0.0.34] THE PER-SECTOR PUBLICATION LOCKS (openai's P2-4 on
    # the 1.0.0.33 reviews — the contention half of the atomic
    # publication): the 1.0.0.33 fix made ownership+publication ONE
    # _MED_INFLIGHT_GUARD section, but that guard is GLOBAL — holding
    # it across set_webui_payload (whose cache writer carries a 10s
    # SQLite timeout + one retry) made UNRELATED sectors' pollers and
    # kick attempts wait on I/O they never asked for. Each
    # root-scoped sector now owns a publication lock: the ownership
    # probe stays a fast INFLIGHT-guard section, and the SQLite write
    # rides the SECTOR lock alone. The stale-worker guarantee holds
    # because the ordering is total within a sector: an older worker
    # that passed the probe BEFORE a lease reclaim either wrote
    # first (the replacement's own write, queued behind it on the
    # same lock, overwrites) or checks after (the probe refuses it);
    # a replacement's ACTIVE fence masks whatever the older worker
    # wrote in between — no poller reads it.
    _MED_PUB_LOCKS: dict[str, "threading.Lock"] = {}
    _MED_PUB_GUARD = threading.Lock()

    def _med_pub_lock(self, sector_key: str) -> "threading.Lock":
        """The SECTOR's own publication lock (root-scoped key — the
        same ``sector:{norm}|{root}`` identity the fence rides)."""
        with self._MED_PUB_GUARD:
            lk = self._MED_PUB_LOCKS.get(sector_key)
            if lk is None:
                lk = threading.Lock()
                self._MED_PUB_LOCKS[sector_key] = lk
            return lk

    def __init__(self) -> None:
        self._cmp = ComparisonService()

    # ── validation ───────────────────────────────────────────────────────────

    @staticmethod
    def validate(ticker: Any) -> tuple[str, str]:
        """Normalize the raw ticker → (clean_ticker, error_message)."""
        tk = str(ticker or "").strip().upper()
        if not tk:
            return "", "informe o ticker a analisar"
        if not _TICKER_RE.match(tk):
            return "", f"ticker inválido: {tk}"
        return tk, ""

    # ── public entry point ───────────────────────────────────────────────────

    def screen(self, ticker: Any) -> dict[str, Any]:
        """Build the full screener payload for one ticker."""
        tk, err = self.validate(ticker)
        if err:
            return {"status": "error", "error": err}

        sector, peers = self._sector_companies(tk)
        if not peers:
            return {
                "status": "error",
                "error": (f"não foi possível identificar o setor de {tk} — "
                          "sincronize a Bridge (Sincronização → Bridge) e o "
                          "CAD para o mapeamento ticker → setor"),
            }
        if len(peers) < 2:
            return {
                "status": "error",
                "error": ("o setor da empresa não tem outras companhias "
                          "listadas na Bridge — sincronize a Bridge para o "
                          "setor completo"),
            }

        # ── payload cache ──
        # The key is the ticker, but the fingerprint composites EVERY
        # sector company (the medians read them all) plus the peer list
        # itself — a bridge resync that adds/removes a sector member
        # invalidates the cached payload too.
        tks = [p["ticker"] for p in peers]
        fp = self._fingerprint(tks)
        if fp:
            try:
                from data_sources import cache as _dc
                cached = _dc.get_webui_payload(self._NS, tk, fp)
            except Exception:
                cached = None
            if cached is not None:
                note = self._cache_note(cached.pop("_cached_at", None))
                if note:
                    cached["cache_note"] = note
                return cached

        payload = self._build(tk, sector, peers)

        if fp and payload.get("status") == "ok":
            try:
                from data_sources import cache as _dc
                _dc.set_webui_payload(self._NS, tk, fp, payload)
            except Exception:
                pass
        return payload

    # ── [v1.28.4] the Comparação's Mediana do Setor column ──────────────

    def sector_medians(self, ticker: Any) -> dict[str, Any]:
        """The sector medians for the comparison grid's EVERY row.

        One payload per reference ticker: the sector is resolved from
        it (the FIRST compared company — the column header names the
        sector), every company of the sector is fetched with the SAME
        engines the comparison reads, and each comparison _ROWS metric
        gets its sector median (positive-only rows median positive
        values only, exactly like the screener's verdict table). Cached
        on the sector's composite fingerprint — the slow first build
        happens ONCE per sector, then every comparison rides ⚡.

        [1.0.0.29] THE BUILDING CONTRACT (openai's P2-1 on 1.0.0.28):
        a cache MISS no longer walks 40 peers in the request thread
        (the minutes-long first visit that held the Financeiro pane's
        render past the watchdog). The miss answers an immediate
        ``{"status": "ok", "building": true}`` and ONE background
        build runs (deduped on the sector's fingerprint); the client
        polls — the landed payload parks in the payload cache, and the
        next poll serves it with the ⚡ note. A fresh failure answers
        the canonical error payload to every poller for a short grace
        window. ``fp is None`` (the cache layer itself is down) rides
        the SAME building contract over the in-memory shelf — the
        route never walks synchronously, in any state.
        """
        tk, err = self.validate(ticker)
        if err:
            return {"status": "error", "error": err}

        sector, peers = self._sector_companies(tk)
        if not peers:
            return {
                "status": "error",
                "error": (f"não foi possível identificar o setor de {tk} — "
                          "sincronize a Bridge (Sincronização → Bridge) e o "
                          "CAD para o mapeamento ticker → setor"),
            }

        # [1.0.0.30] THE MEDIANS' OWN MEMBERSHIP — the screen table's
        # subject-first insertion adds the subject's class BESIDE its
        # own sibling when it lost the company dedup (PETR3 rides
        # beside PETR4 — the table needs the subject visible), but the
        # medians are the SECTOR's per-COMPANY numbers: the sibling
        # already represents the company there, and the inserted
        # subject would count Petrobras TWICE (the very double-count
        # the group dedup exists to kill) AND fork the fingerprint —
        # PETR3's peers ≠ PETR4's peers, so PETR3 missed the parked
        # sector row and re-walked the whole sector (claude 1's P2-4).
        # The medians ride the subject-INDEPENDENT membership: the
        # subject's own class only stays when it won its group.
        med_peers = peers
        _sub = next((p for p in peers if p["ticker"] == tk), None)
        if _sub is not None:
            _sub_iss = (_sub.get("issuing") or tk[:4]).upper()
            _sib = any(
                (p.get("issuing") or p["ticker"][:4]).upper() == _sub_iss
                for p in peers if p["ticker"] != tk)
            if _sib:
                med_peers = [p for p in peers if p["ticker"] != tk]

        tks = [p["ticker"] for p in med_peers]
        fp = self._fingerprint(tks)
        # [1.0.0.30] THE SECTOR-LEVEL PARKING KEY — claude 1's P2-4:
        # the payload used to park under the ASKED ticker, so a second
        # ticker of the SAME sector (PETR3 beside PETR4 — same peers,
        # same composite fingerprint) MISSED, answered building through
        # the inflight fence, then started a SECOND full 40-peer walk
        # of its own. The medians are the SECTOR's (the ticker only
        # labels the answer), so the row parks under a digest of the
        # fingerprint — one walk serves the whole sector; the serve
        # re-labels the payload with the asked ticker.
        cache_key = ("sector:"
                     + __import__("hashlib").sha1(
                         fp.encode("utf-8", "ignore")).hexdigest()[:16]) \
            if fp else tk
        # [1.0.0.30] THE FP-LESS SERVE (the degraded cache layer's own
        # building contract — see _MED_FPLESS_CACHE): a fresh in-memory
        # row serves NOW; a miss answers building + kicks, exactly the
        # fp path's shape. The synchronous route walk is gone.
        # [1.0.0.31] the shelf read is ROOT-SCOPED (openai's P2-11):
        # (normalized sector, resolved data root) — a root switch is
        # a different shelf, never a cross-root serve.
        _norm = self._norm_sector(sector)
        if not fp:
            import time as _time
            _shelf_key = (_norm, self._med_root_id())
            with self._MED_FPLESS_GUARD:
                _hit = self._MED_FPLESS_CACHE.get(_shelf_key)
            if (_hit is not None
                    and _time.monotonic() - _hit[0] <= self._MED_FPLESS_TTL_S):
                out = dict(_hit[1])
                out["ticker"] = tk
                out["cache_note"] = ("pré-calculado (em memória — a camada "
                                     "de cache está indisponível)")
                return out
            return self._medians_serve_or_kick(tk, sector, med_peers, fp,
                                               cache_key)
        if fp:
            try:
                from data_sources import cache as _dc
                cached = _dc.get_webui_payload(self._MED_NS, cache_key, fp)
            except Exception:
                cached = None
            if cached is not None:
                cached["ticker"] = tk
                note = self._cache_note(cached.pop("_cached_at", None))
                if note:
                    cached["cache_note"] = note
                return cached
            return self._medians_serve_or_kick(tk, sector, med_peers, fp,
                                               cache_key)
        # unreachable today (the fp-less serve above owns the fp None
        # leg) — kept as the belt: never a synchronous route walk.
        return self._medians_serve_or_kick(tk, sector, med_peers, fp,
                                           cache_key)

    def _medians_serve_or_kick(self, tk: str, sector: str,
                               peers: list[dict[str, Any]],
                               fp: str,
                               cache_key: str | None = None) -> dict[str, Any]:
        """[1.0.0.29] The cold-miss door: the fresh-failure grace read,
        the building answer, and the ONE background kick (the same
        single-flight discipline financials._cold_miss_kick owns).
        [1.0.0.30] ``cache_key`` parks the payload at the SECTOR level
        (one walk serves every ticker of the sector) and the inflight
        fence is the SECTOR's too (a moving fingerprint can no longer
        spawn one walk per poll — claude 1's P2-3)."""
        import time as _time
        _cache_key = cache_key or tk
        # [1.0.0.31] z.ai's P3-4 — the sector fence NORMALIZES (the
        # raw string let a CAD-vs-bridge casing divergence defeat the
        # fence and start a SECOND 40-peer walk for the same sector);
        # openai's P2-11 — the fp-less keys are ROOT-SCOPED (an
        # old-root worker can no longer fence or feed the new root).
        _root_id = self._med_root_id()
        # [1.0.0.32] z.ai's P3-2 — THE SECTOR FENCE IS ROOT-SCOPED ON
        # BOTH LEGS: the fp leg used to fence the bare ``sector:{norm}``
        # string, so (a) an fp build and an fp-less build of the SAME
        # sector no longer mutually excluded (two concurrent 40-peer
        # walks for one sector), and (b) an old-root fp build fenced
        # the new root's pollers until the lease reclaimed. Every leg
        # carries the root now.
        _sector_key = f"sector:{self._norm_sector(sector)}|{_root_id}"
        # [1.0.0.30] the fp-less leg keys the failure/inflight
        # registries on the fp-INDEPENDENT sector identity (the
        # fingerprint is None by premise — the old code keyed these
        # on None-adjacent values and the sector's pollers could not
        # share the fence)
        _fp_key = fp or f"fpless|{self._norm_sector(sector)}|{_root_id}"
        # the fresh-failure read (the grace window the second pane's
        # poller must see the SAME error inside)
        fail = self._MED_FAILED.get(_fp_key)
        if fail is not None:
            age = _time.monotonic() - fail[0]
            if age <= self._MED_FAILED_GRACE_S:
                print(f"[webui] sector_medians({tk}) bg build FAILED "
                      f"({age:.0f}s atrás) — surfacing the error",
                      file=sys.stderr)
                return {"status": "error",
                        "error": f"O cálculo das medianas falhou: {fail[1]}"}
            with self._MED_FAILED_GUARD:
                self._MED_FAILED.pop(_fp_key, None)

        def _bg(_my_gen: int = 0) -> None:
            def _mine_locked() -> bool:
                """[1.0.0.33] The ownership probe, LOCKED-CALLER twin:
                the caller already owns _MED_INFLIGHT_GUARD — the
                atomic publication sections below need the probe
                INSIDE their own critical section."""
                return self._MED_INFLIGHT_GEN.get(_fp_key) == _my_gen

            def _mine() -> bool:
                """[1.0.0.32] the ownership probe — this worker's
                generation still owns the fence (a lease reclaim
                re-kicks under a newer one)."""
                with self._MED_INFLIGHT_GUARD:
                    return _mine_locked()

            try:
                payload = self._build_medians(tk, sector, peers)
                if payload.get("status") != "ok":
                    # the honest empty (a sector with no medians at
                    # all) is a FAILURE to the poller — never parked in
                    # the payload cache, where it would answer forever
                    # [1.0.0.33] the failure entry + the ownership
                    # check are ATOMIC (openai's P2-2 tail note): an
                    # old worker whose lease expired mid-build must
                    # not park its failure into the grace window a
                    # REPLACEMENT worker's pollers read.
                    _skip = True
                    with self._MED_INFLIGHT_GUARD:
                        if _mine_locked():
                            _skip = False
                            with self._MED_FAILED_GUARD:
                                self._MED_FAILED[_fp_key] = (
                                    _time.monotonic(),
                                    str(payload.get("error")
                                        or "sem indicadores"))
                    if _skip:
                        print(f"[webui] sector_medians({tk}) late worker "
                              f"skipped (fence reclaimed) — its failure "
                              f"is not parked", file=sys.stderr)
                        return
                    print(f"[webui] sector_medians({tk}) bg build FAILED: "
                          f"{payload.get('error')}", file=sys.stderr)
                    return
                # [1.0.0.30] THE HONEST PARK — openai's observability
                # find: set_webui_payload answers None on every failure
                # path, and the old code logged "landed" regardless —
                # the Windows CI medians case (a park that never stored)
                # looked like a success while the next poll re-kicked
                # forever. The return is checked now: a failed park
                # parks the FAILURE (the poller sees the honest error,
                # never an eternal building), a stored one logs
                # landed. The fp-less leg parks on the IN-MEMORY shelf
                # (the payload cache is down by premise).
                # [1.0.0.31] the shelf key is ROOT-SCOPED (P2-11).
                # [1.0.0.32] THE OWNERSHIP GATE: a worker that came
                # back after a lease reclaim (a newer generation owns
                # the fence) publishes NOTHING — its payload is the
                # STALE one and the replacement is walking the fresh
                # universe right now.
                # [1.0.0.33] THE GATE IS ATOMIC WITH THE PUBLISH NOW
                # (openai's P2-2 on the 1.0.0.32 reviews — the TOCTOU
                # the 1.0.0.32 gate left): the old flow probed _mine()
                # and published in SEPARATE steps, so a worker whose
                # lease expired BETWEEN the probe and the write
                # published its stale payload over the shelf/row the
                # replacement was about to fill (its finally
                # correctly left the fence alone — but the answer was
                # already overwritten). The probe and the publish
                # (and a failed park's failure entry) live in ONE
                # _MED_INFLIGHT_GUARD section on every leg now.
                if not fp:
                    _skip = True
                    with self._MED_INFLIGHT_GUARD:
                        if _mine_locked():
                            _skip = False
                            with self._MED_FPLESS_GUARD:
                                self._MED_FPLESS_CACHE[
                                    (self._norm_sector(sector), _root_id)] = (
                                    _time.monotonic(), payload)
                                while len(self._MED_FPLESS_CACHE) > \
                                        self._MED_FPLESS_MAX:
                                    self._MED_FPLESS_CACHE.pop(
                                        next(iter(self._MED_FPLESS_CACHE)))
                    if _skip:
                        print(f"[webui] sector_medians({tk}) late worker "
                              f"skipped (fence reclaimed) — the replacement "
                              f"build owns the answer", file=sys.stderr)
                        return
                    print(f"[webui] sector_medians({tk}) bg build landed "
                          f"({len(peers)} empresas — fp-less shelf)",
                          file=sys.stderr)
                    return
                from data_sources import cache as _dc
                _skip = False
                _stored: str | None = None
                # [1.0.0.34] THE SECTOR'S OWN PUBLICATION LOCK (openai's
                # P2-4 on the 1.0.0.33 reviews): the ownership probe
                # stays a FAST _MED_INFLIGHT_GUARD section, and the
                # SQLite write rides the per-sector lock alone — a busy
                # payload cache (the writer's 10s timeout + retry) can
                # no longer hold the GLOBAL fence guard and stall
                # unrelated sectors' pollers. The stale-worker
                # guarantee holds: same-sector publications are totally
                # ordered on this lock, and an older worker that passed
                # the probe before a reclaim is either overwritten by
                # the replacement's own queued write or masked by its
                # ACTIVE fence until it lands.
                _pub = self._med_pub_lock(_sector_key)
                with _pub:
                    with self._MED_INFLIGHT_GUARD:
                        if not _mine_locked():
                            _skip = True
                    if not _skip:
                        _stored = _dc.set_webui_payload(
                            self._MED_NS, _cache_key, fp, payload)
                        if _stored is None:
                            with self._MED_FAILED_GUARD:
                                self._MED_FAILED[_fp_key] = (
                                    _time.monotonic(),
                                    "o payload foi construído mas o park no "
                                    "cache falhou (set_webui_payload None)")
                if _skip:
                    print(f"[webui] sector_medians({tk}) late worker "
                          f"skipped (fence reclaimed) — the replacement "
                          f"build owns the answer", file=sys.stderr)
                    return
                if _stored is None:
                    print(f"[webui] sector_medians({tk}) bg build "
                          f"OK but the payload-cache park FAILED "
                          f"(set_webui_payload answered None)",
                          file=sys.stderr)
                    return
                print(f"[webui] sector_medians({tk}) bg build landed "
                      f"({len(peers)} empresas, computed_at "
                      f"{_stored[:19]})", file=sys.stderr)
            except Exception as e:
                # [1.0.0.33] the failure entry + the ownership check
                # are atomic here too (the build/park exception tail —
                # the same P2-2 contract).
                _skip = True
                with self._MED_INFLIGHT_GUARD:
                    if _mine_locked():
                        _skip = False
                        with self._MED_FAILED_GUARD:
                            self._MED_FAILED[_fp_key] = (
                                _time.monotonic(),
                                str(e) or "build errored")
                if _skip:
                    print(f"[webui] sector_medians({tk}) late worker "
                          f"skipped (fence reclaimed) — its failure "
                          f"is not parked", file=sys.stderr)
                    return
                print(f"[webui] sector_medians({tk}) bg build FAILED: {e}",
                      file=sys.stderr)
            finally:
                with self._MED_INFLIGHT_GUARD:
                    # [1.0.0.32] COMPARE-AND-DELETE (the late-worker
                    # kill): the finally releases exactly the
                    # generation this worker acquired — after a lease
                    # reclaim re-kicked under a newer generation, the
                    # keys belong to the REPLACEMENT worker, and a
                    # late worker's cleanup leaves them alone.
                    if self._MED_INFLIGHT_GEN.get(_fp_key) == _my_gen:
                        self._MED_INFLIGHT.discard(_fp_key)
                        self._MED_INFLIGHT_AT.pop(_fp_key, None)
                        self._MED_INFLIGHT_GEN.pop(_fp_key, None)
                    if self._MED_INFLIGHT_GEN.get(_sector_key) == _my_gen:
                        self._MED_INFLIGHT_SECTOR.discard(_sector_key)
                        self._MED_INFLIGHT_AT.pop(_sector_key, None)
                        self._MED_INFLIGHT_GEN.pop(_sector_key, None)

        print(f"[webui] sector_medians({tk}) cache miss ({sector}, "
              f"{len(peers)} empresas) — answering building:true + "
              f"kicking the bg build", file=sys.stderr)
        with self._MED_INFLIGHT_GUARD:
            _blocked = (_fp_key in self._MED_INFLIGHT
                        or _sector_key in self._MED_INFLIGHT_SECTOR)
            if _blocked:
                # [1.0.0.31] openai's P2-9 — THE FENCE LEASE: a worker
                # that hung without reaching its finally held the
                # sector fenced FOREVER (the 12-minute client budget
                # met a server that never recovered). The fence's own
                # kick-clock decides: past _MED_LEASE_S the next poll
                # RECLAIMS the fence and re-kicks. [1.0.0.32] the
                # reclaim also retires the fence's GENERATION — the
                # re-kick below stamps a fresh one, so the hung
                # worker's late finally (if it ever runs) recognizes
                # the fence as no longer its own and touches nothing
                # (the compare-and-delete in _bg's finally).
                # [1.0.0.33] THE 0.0 CONVENTION, WRITTEN DOWN (z.ai's
                # note on the 1.0.0.32 round — it cost the suite a
                # red): the 0.0 defaults are the "undated fence HOLDS"
                # convention, NOT a clock value — production kicks
                # always stamp positive monotonic()s on BOTH keys, so
                # max() never sees a 0.0 that outranks a real stamp.
                # Tests that age a stamp past the lease must seed BOTH
                # keys: a lone NEGATIVE stamp (possible only on a
                # machine up for less than lease+60s) loses to the
                # falsy 0.0 default and the reclaim never fires.
                _kick_at = max(
                    self._MED_INFLIGHT_AT.get(_fp_key, 0.0),
                    self._MED_INFLIGHT_AT.get(_sector_key, 0.0))
                # a fence with NO clock (a hand-registered entry, or a
                # pre-lease leftover) holds — the lease only reclaims
                # what it can SEE is stale, never what it cannot date.
                if _kick_at and _time.monotonic() - _kick_at > self._MED_LEASE_S:
                    self._MED_INFLIGHT.discard(_fp_key)
                    self._MED_INFLIGHT_SECTOR.discard(_sector_key)
                    self._MED_INFLIGHT_AT.pop(_fp_key, None)
                    self._MED_INFLIGHT_AT.pop(_sector_key, None)
                    self._MED_INFLIGHT_GEN.pop(_fp_key, None)
                    self._MED_INFLIGHT_GEN.pop(_sector_key, None)
                    _blocked = False
                    print(f"[webui] sector_medians({tk}) fence lease "
                          f"EXPIRADO ({_time.monotonic() - _kick_at:.0f}s) "
                          f"— reclaiming the sector and re-kicking",
                          file=sys.stderr)
            if _blocked:
                return {"status": "ok", "ticker": tk, "sector": sector,
                        "company_count": len(peers), "building": True}
            _now_kick = _time.monotonic()
            # [1.0.0.32] THE OWNERSHIP GENERATION — one sequence per
            # kick, stamped on both fence keys; the worker carries it
            # (thread args) and every publish/cleanup it performs is
            # conditional on still owning this generation.
            type(self)._MED_KICK_SEQ += 1
            _kick_seq = type(self)._MED_KICK_SEQ
            self._MED_INFLIGHT.add(_fp_key)
            self._MED_INFLIGHT_SECTOR.add(_sector_key)
            self._MED_INFLIGHT_AT[_fp_key] = _now_kick
            self._MED_INFLIGHT_AT[_sector_key] = _now_kick
            self._MED_INFLIGHT_GEN[_fp_key] = _kick_seq
            self._MED_INFLIGHT_GEN[_sector_key] = _kick_seq
        try:
            threading.Thread(target=_bg, args=(_kick_seq,),
                             name=f"sector-medians-{tk}",
                             daemon=True).start()
        except Exception as e:
            with self._MED_INFLIGHT_GUARD:
                # [1.0.0.33] the generation contract rides THIS cleanup
                # too (openai's P2-2 note): the keys were stamped with
                # _kick_seq microseconds ago, so no lease reclaim can
                # have intervened in practice — but the contract stays
                # consistent on every cleanup path (the compare-and-
                # delete shape _bg's finally owns).
                if self._MED_INFLIGHT_GEN.get(_fp_key) == _kick_seq:
                    self._MED_INFLIGHT.discard(_fp_key)
                    self._MED_INFLIGHT_AT.pop(_fp_key, None)
                    self._MED_INFLIGHT_GEN.pop(_fp_key, None)
                if self._MED_INFLIGHT_GEN.get(_sector_key) == _kick_seq:
                    self._MED_INFLIGHT_SECTOR.discard(_sector_key)
                    self._MED_INFLIGHT_AT.pop(_sector_key, None)
                    self._MED_INFLIGHT_GEN.pop(_sector_key, None)
            with self._MED_FAILED_GUARD:
                # [1.0.0.31] z.ai's P3-3 — the key is ``_fp_key``, not
                # ``fp``: on the fp-less leg fp is None, so the 1.0.0.30
                # write parked under a dead ``None`` key the pollers
                # never read (the 120s grace was bypassed, every poll
                # re-attempted a Thread start; a dead None entry sat in
                # the registry forever).
                self._MED_FAILED[_fp_key] = (_time.monotonic(),
                                             f"não foi possível iniciar a "
                                             f"reconstrução ({e})")
            return {"status": "error",
                    "error": ("O cálculo das medianas falhou: a "
                              "reconstrução em segundo plano não pôde "
                              "ser iniciada — tente novamente")}
        return {"status": "ok", "ticker": tk, "sector": sector,
                "company_count": len(peers), "building": True}

    def _build_medians(self, tk: str, sector: str,
                       peers: list[dict[str, Any]]) -> dict[str, Any]:
        """[1.0.0.29] The medians walk itself (verbatim extraction of
        the old request-thread body — never a numeric fork): raises on
        a broken read, answers the canonical error payload when the
        sector carries no medians at all."""
        from webui.services.tools.comparison import _ROWS as _cmp_rows

        entries = self._fetch_all(peers)

        # [v1.28.8] the four fundamentalist rows' medians carry the
        # user's new range chip (the same skills/_colors schemes the
        # comparison grid's cells wear — one color language).
        from webui.services.tools.comparison import _RANGE_ROWS as _cmp_range_rows

        medians: dict[str, dict[str, Any]] = {}
        for _gk, label, candidates, spec, _best, pos_only, _tip in _cmp_rows:
            vals = [_row_value(e, candidates) for e in entries]
            med = self._median(vals, positive_only=pos_only)
            if med is None:
                continue  # metric unknown across the sector — no cell
            entry: dict[str, Any] = {"raw": med, "fmt": _fmt(med, spec)}
            resolver = _cmp_range_rows.get(label)
            if resolver is not None and isinstance(med, (int, float)) \
                    and med == med:  # NaN guard
                entry["chip"] = resolver(float(med))
            medians[label] = entry

        if not medians:
            return {
                "status": "error",
                "error": (f"nenhum indicador encontrado para o setor de "
                          f"{tk} — sincronize as fontes CVM (DFP/ITR) e "
                          "Cotações na página Sincronização"),
            }

        return {
            "status": "ok",
            "ticker": tk,
            "sector": sector,
            "company_count": len(peers),
            "medians": medians,
        }

    # ── cache helpers (comparison.py pattern) ────────────────────────────────

    @staticmethod
    def _fingerprint(tks: list[str]) -> str | None:
        """Composite of every sector company's DFP+ITR × COTAHIST
        fingerprint + the peer list (membership changes invalidate).

        [1.0.0.28] AN UNRESOLVED PEER NO LONGER KILLS THE WHOLE
        COMPOSITE (the financeiro hang's medians leg): the old ``if not
        fp: return None`` made ONE partial-bridge peer (a small cap
        whose CNPJ no source resolves — the POMO4 shape) poison the
        SECTOR's medians cache forever — every Financeiro visit
        rebuilt all 40 peers' ratios walk in the request thread, the
        pane's render gated on it, and the visit never converged. The
        unresolved peer now rides the composite AS A DETERMINISTIC
        marker (``tk:none``): the payload stays cacheable, and the
        moment that peer gains data its fingerprint changes and the
        composite (with it) rebuilds — the honest invalidation
        without the permanent rebuild storm."""
        try:
            from data_sources import cache as _dc
            parts = []
            for tk in tks:
                fp = _dc.webui_fingerprint(tk)
                parts.append(f"{tk}:{fp or 'none'}")
            return "|".join(parts) + f"|members={','.join(tks)}"
        except Exception:
            return None

    @staticmethod
    def _cache_note(cached_at: str | None) -> str | None:
        if not cached_at:
            return None
        ts = str(cached_at)
        try:
            from datetime import datetime as _dt
            ts = _dt.fromisoformat(ts).strftime("%d/%m/%Y %H:%M")
        except Exception:
            pass
        return (f"Pré-calculado em {ts} — as medianas do setor só mudam "
                "com novas demonstrações (DFP/ITR), cotações ou companhias "
                "do setor; recalcula automaticamente após a sincronização.")

    # ── sector discovery (the bridge DB's ticker_map.setor_ativ) ─────────────

    @staticmethod
    def _sector_of(ticker: str) -> str:
        """The subject's sector — bridge setor_ativ, CAD fallback."""
        # 1. the bridge row (synced from CAD / FCA)
        try:
            import contextlib
            import sqlite3
            from data_sources.cvm._db import bridge_db_path
            db = bridge_db_path()
            # [1.0.0.43] z.ai's P3 (the mis-scoped import): the import
            # sat under the exists() gate while the with ran UNGUARDED
            # — a missing bridge db raised NameError on the catalog
            # symbol, the except swallowed it, and the CAD fallback
            # answered for a shape that was never "no bridge". The
            # comparison.py shape now: import + with INSIDE the gate.
            if db.exists():
                from data_sources._base.catalog import connect as _catalog_connect
                with contextlib.closing(_catalog_connect(
                        db, "bridge", read_only=True)) as conn:
                    row = conn.execute(
                        "SELECT setor_ativ FROM ticker_map WHERE ticker = ?",
                        (ticker,),
                    ).fetchone()
                    if row and (row[0] or "").strip():
                        return row[0].strip()
        except Exception:
            pass
        # 2. CAD via bridge → CNPJ (the comparison skill's resolver)
        try:
            from skills.cvm.comparison.fetchers import _fetch_one_sector
            return (_fetch_one_sector(ticker) or ("", ""))[1] or ""
        except Exception:
            return ""

    @staticmethod
    def _med_root_id() -> str:
        """[1.0.0.31] The resolved DATA ROOT id (openai's P2-11) — the
        fp-less shelf, fence and failure keys ride it so a root switch
        mid-process is a different shelf/fence, never a cross-root
        serve or a stale fence. Cheap by construction (env + config
        resolution); a broken resolution answers "" (the old
        single-root behavior)."""
        try:
            from data_sources._base.catalog import resolve_data_root
            return str(resolve_data_root()[0])
        except Exception:
            return ""

    @staticmethod
    def _norm_sector(s: str) -> str:
        """Accent/case-insensitive sector key ('Petróleo e Gás' ==
        'PETROLEO E GAS') — the subject's sector can come from CAD while
        the bridge rows carry the sync-time string."""
        import unicodedata
        s = unicodedata.normalize("NFKD", str(s or "")).encode(
            "ascii", "ignore").decode("ascii")
        return " ".join(s.upper().split())

    def _sector_companies(self, subject: str) -> tuple[str, list[dict[str, Any]]]:
        """Every company of the subject's sector, one class per company.

        Returns (sector_display_name, [{ticker, name, is_subject}]) —
        the subject FIRST, then the rest by liquidity. Empty peers when
        the sector can't be resolved.
        """
        sector = self._sector_of(subject)
        if not sector:
            return "", []
        key = self._norm_sector(sector)
        rows: list[dict[str, str]] = []
        try:
            import contextlib
            import sqlite3
            from data_sources.cvm._db import bridge_db_path
            db = bridge_db_path()
            if not db.exists():
                return sector, []
            from data_sources._base.catalog import connect as _catalog_connect
            with contextlib.closing(_catalog_connect(
                    db, "bridge", read_only=True)) as conn:
                conn.row_factory = sqlite3.Row
                for r in conn.execute(
                        "SELECT ticker, issuing, cnpj, trading_name, "
                        "denom_comerc, setor_ativ FROM ticker_map "
                        "WHERE setor_ativ IS NOT NULL AND setor_ativ != ''"):
                    tk = (r["ticker"] or "").strip().upper()
                    if not _TICKER_RE.match(tk):
                        continue  # ISIN/odd rows never carry a clean B3 shape
                    if self._norm_sector(r["setor_ativ"]) != key:
                        continue
                    rows.append({
                        "ticker": tk,
                        "issuing": (r["issuing"] or "").strip().upper(),
                        "cnpj": re.sub(r"\D", "", r["cnpj"] or ""),
                        "name": ((r["trading_name"] or "").strip() or
                                 (r["denom_comerc"] or "").strip()),
                    })
        except Exception:
            return sector, []

        if not rows:
            return sector, []

        # ── one class per company: group by CNPJ root (first 8 digits =
        #    the legal entity; falls back to the issuing root, then the
        #    ticker's 4 first chars) and keep the MOST LIQUID ticker of
        #    each group — PETR3/PETR4 never count twice in the medians. ──
        def _group_key(r: dict[str, str]) -> str:
            if r["cnpj"] and len(r["cnpj"]) >= 8:
                return r["cnpj"][:8]
            return r["issuing"] or r["ticker"][:4]

        liquidity = self._liquidity([r["ticker"] for r in rows])
        groups: dict[str, list[dict[str, str]]] = {}
        for r in rows:
            groups.setdefault(_group_key(r), []).append(r)

        # share-class preference when cotahist has no series at all:
        # 4=PN, 3=ON, 6=PNB, 5=PNA, then units/anything, then alphabetical.
        _SUFFIX_PREF = {"4": 0, "3": 1, "6": 2, "5": 3, "11": 4}

        def _pick(members: list[dict[str, str]]) -> dict[str, str]:
            def _rank(r: dict[str, str]) -> tuple:
                suffix = r["ticker"][4:] if len(r["ticker"]) > 4 else ""
                pref = _SUFFIX_PREF.get(suffix, 9)
                return (-liquidity.get(r["ticker"], 0.0), pref, r["ticker"])
            return sorted(members, key=_rank)[0]

        picked = [_pick(m) for m in groups.values()]

        # ── cap by liquidity (the subject always stays) ──
        picked.sort(key=lambda r: (-liquidity.get(r["ticker"], 0.0),
                                   r["ticker"]))
        if not any(r["ticker"] == subject for r in picked):
            # the subject's own row lives outside the setor_ativ rows
            # (its sector came from the CAD fallback) — it still joins
            # its sector as the screened company.
            picked.insert(0, {"ticker": subject, "issuing": subject[:4],
                              "cnpj": "", "name": ""})
        if len(picked) > MAX_COMPANIES:
            others = [r for r in picked if r["ticker"] != subject][:MAX_COMPANIES - 1]
            picked = [r for r in picked if r["ticker"] == subject] + others

        # subject first, then liquidity — the table re-sorts by P/L.
        picked.sort(key=lambda r: (not (r["ticker"] == subject),
                                   -liquidity.get(r["ticker"], 0.0),
                                   r["ticker"]))
        return sector, [{"ticker": r["ticker"], "name": r["name"],
                         "is_subject": r["ticker"] == subject}
                        for r in picked]

    @staticmethod
    def _liquidity(tickers: list[str]) -> dict[str, float]:
        """Total cotahist volume per ticker over the last 365 days
        (one batch query, index-backed). Missing series → 0.0.
        [1.0.0.32] z.ai's Q7 promotion — the aggregate rides the
        cotahist QUERY ENGINE (total_volume) now: this used to be a
        private ``_cotahist_db`` + raw SQL copy beside the comparison
        and backtest walks (three copies of the same seam, none of
        them the engine's seek-shape learnings)."""
        out = {tk: 0.0 for tk in tickers}
        if not tickers:
            return out
        try:
            from data_sources.b3.cotahist.query_engine import total_volume
            out.update(total_volume(tickers, days=365))
        except Exception:
            pass
        return out

    # ── metrics fetch (the comparison tool's engines) ────────────────────────

    def _fetch_all(self, peers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Fetch every sector company concurrently (input order kept)."""
        by_ticker: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as executor:
            futures = {executor.submit(self._fetch_one, p["ticker"]): p["ticker"]
                       for p in peers}
            for future in as_completed(futures):
                tk = futures[future]
                try:
                    by_ticker[tk] = future.result()
                except Exception as e:  # defensive — _fetch_one never raises
                    by_ticker[tk] = {"ticker": tk, "val": {}, "fin": {},
                                     "grw": {}, "mkt": {}, "hist_monthly": [],
                                     "hist_daily": [], "error": f"fetch: {e}"}
        return [by_ticker[p["ticker"]] for p in peers]

    @staticmethod
    def _fetch_one(tk: str) -> dict[str, Any]:
        """ratios + annual summary + quarterly growth (the engines the
        comparison grid reads — imported, not duplicated). Never raises."""
        entry = {"ticker": tk, "val": {}, "fin": {}, "grw": {}, "mkt": {},
                 "hist_monthly": [], "hist_daily": [], "error": ""}
        try:
            from skills._base import engine_cache_scope
            with engine_cache_scope():
                ComparisonService._fetch_ratios(entry)
                ComparisonService._fetch_financials(entry)
                ComparisonService._fetch_growth(entry)
                # [v1.28.4] the dividends bucket too — the comparison
                # grid's Dividendos rows (DPA, payout, eventos, remun.)
                # read it; the sector_medians payload needs every bucket
                # the comparison's _ROWS can ask for. The screener's own
                # payload ignores it (one extra cheap read per company).
                ComparisonService._fetch_dividends(entry)
        except Exception as e:
            if not entry["error"]:
                entry["error"] = str(e)
        # the price series (last close + day change + the two-resolution
        # history) feeds the subject's Cotação Histórica card — and the
        # peers table's last price. One cheap local query per ticker.
        try:
            ComparisonService._fetch_series(entry)
        except Exception:
            pass
        return entry

    # ── the metric contract ──────────────────────────────────────────────────

    # (label, candidates, fmt, direction, tip)
    #   direction = "cheap" (lower is better — valuation multiples and
    #               leverage) or "above" (higher is better — quality).
    #   candidates/fmt/tip follow the comparison grid's row spec.
    _METRICS: list[tuple[str, list[tuple[str, str]], str, str, str]] = [
        ("P/L", [("val", "p_l")], "num", "cheap",
         "Preço / Lucro por Ação — quanto o mercado paga por R$ 1 de lucro."),
        ("P/VPA", [("val", "p_vpa")], "num", "cheap",
         "Preço / Valor Patrimonial por Ação."),
        ("EV/EBITDA", [("val", "ev_ebitda")], "num", "cheap",
         "Enterprise Value / EBITDA — múltiplo neutro quanto à estrutura "
         "de capital."),
        ("PSR", [("val", "psr")], "num", "cheap",
         "Preço / Receita por ação."),
        ("P/EBIT", [("val", "p_ebit")], "num", "cheap",
         "Preço / EBIT por ação."),
        ("Dívida/PL", [("val", "divida_pl")], "num", "cheap",
         "Dívida bruta / Patrimônio Líquido — menor = menos alavancado."),
        (_NET_DEBT_LABEL, [("val", "divida_liquida_ebitda")], "num", "cheap",
         "Dívida líquida / EBITDA — anos de EBITDA para quitar a dívida "
         "(negativo = caixa líquido, melhor ainda)."),
        ("ROE", [("val", "roe"), ("fin", "roe")], "pct", "above",
         "Lucro Líquido / Patrimônio Líquido — retorno sobre o capital próprio."),
        ("ROA", [("val", "roa"), ("fin", "roa")], "pct", "above",
         "Lucro Líquido / Ativo Total — retorno sobre os ativos."),
        ("Marg. EBITDA",
         [("val", "marg_ebitda"), ("fin", "marg_ebitda"), ("grw", "marg_ebitda")],
         "pct", "above", "EBITDA / Receita Líquida."),
        ("Marg. Líquida",
         [("val", "margem_liquida"), ("fin", "marg_liquida")],
         "pct", "above", "Lucro Líquido / Receita Líquida."),
        ("Div Yield", [("val", "dividend_yield")], "pct", "above",
         "Proventos dos últimos 12 meses / cotação atual."),
        ("Cresc. Receita YoY", [("grw", "receita_yoy")], "pct", "above",
         "Último trimestre vs mesmo trimestre do ano anterior."),
    ]

    @staticmethod
    def _median(values: list[Any], positive_only: bool = False) -> float | None:
        """Median over the AVAILABLE numeric values (missing never drags
        the median; positive-only for multiples — a negative P/L is a
        loss, not a bargain). None when no eligible value."""
        nums = []
        for v in values:
            if v is None or isinstance(v, bool):
                continue
            try:
                f = float(v)
            except Exception:
                continue
            if f != f:  # NaN guard
                continue
            if positive_only and f <= 0:
                continue
            nums.append(f)
        if not nums:
            return None
        return statistics.median(nums)

    @staticmethod
    def _verdict(direction: str, my: Any, med: float | None,
                 positive_only: bool) -> str:
        """cheap / expensive / above / below / na — the badge logic.

        Valuation + leverage rows (lower is better): below the median →
        cheap, above → expensive. A non-positive value on a pos-only row
        is a loss / broken multiple → 'na' (not comparable) — EXCEPT net
        debt, where negative IS the best case (caixa líquido). Quality
        rows (higher is better): above / below. Ties and missing medians
        → 'na'.
        """
        if med is None or my is None:
            return "na"
        try:
            m = float(my)
        except Exception:
            return "na"
        if m != m:  # NaN
            return "na"
        if direction == "cheap":
            if positive_only and m <= 0:
                return "na"
            if m < med:
                return "cheap"
            return "expensive" if m > med else "na"
        if m > med:
            return "above"
        return "below" if m < med else "na"

    # [v1.28.4] The subject's RANK per metric inside the sector — the
    # Posição column ("P/L: 12º de 38"). Eligibility mirrors the median
    # (positive-only multiples — a loss never ranks); the direction
    # mirrors the verdict ("cheap": smallest = 1º; "above": largest =
    # 1º); ties share the better rank (standard competition ranking:
    # strictly-better count + 1). A subject with no eligible value
    # carries no position — but an honest denominator when there is
    # one (None, N).
    @staticmethod
    def _position(mine: Any, vals: list[Any], direction: str,
                  positive_only: bool) -> tuple[int | None, int | None]:
        try:
            m = None if mine is None else float(mine)
        except Exception:
            m = None
        if m is None or m != m:  # missing / garbage / NaN
            m = None
        eligible: list[float] = []
        for v in vals:
            if v is None or isinstance(v, bool):
                continue
            try:
                f = float(v)
            except Exception:
                continue
            if f != f:  # NaN
                continue
            if positive_only and f <= 0:
                continue
            eligible.append(f)
        n = len(eligible) or None
        if m is None or (positive_only and m <= 0):
            return None, n
        if not eligible or m not in eligible:
            return None, n
        # how many companies are STRICTLY better (smaller on "cheap",
        # larger on "above") — ties share the better rank.
        better = sum(1 for f in eligible
                     if (f < m if direction == "cheap" else f > m))
        return better + 1, n

    def _vs_rows(self, subject: dict[str, Any],
                 entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The Meu Valor × Mediana table — one row per metric.

        [v2.0.2] The rows whose labels have a range scheme (the
        comparison grid's _RANGE_ROWS — the user's "forgot to apply
        some of the color schemes to … screener" round) carry
        ``my_chip``/``med_chip`` — the same {bg, color, range} shape the
        comparison grid's cells + the medians cells wear, so the My
        Value × Median cells read on the same color language.
        """
        from webui.services.tools.comparison import _RANGE_ROWS as _cmp_range_rows
        rows = []
        for label, candidates, spec, direction, tip in self._METRICS:
            mine = _row_value(subject, candidates)
            vals = [_row_value(e, candidates) for e in entries]
            positive_only = (label in _POSITIVE_ONLY_LABELS or
                             (direction == "cheap" and label != _NET_DEBT_LABEL))
            med = self._median(vals, positive_only=positive_only)
            if mine is None and med is None:
                continue  # metric unknown everywhere — not a row
            delta = None
            if mine is not None and med not in (None, 0):
                try:
                    # [v1.28.2] SIGNED distance, not a ratio: the old
                    # mine/med − 1 flipped direction whenever the median
                    # was negative (caixa líquida −2 vs mediana −1 read
                    # "+100% acima" — red heat on the sector's BEST
                    # balance sheet while the badge said "barata"; a
                    # ratio over a negative base carries no direction).
                    # (mine − med) / |med| is numerically IDENTICAL for
                    # positive medians (where the ratio was always right)
                    # and sign-honest for negative ones — the heat tint
                    # (which reads delta's sign) and the verdict badge
                    # (which compares mine vs med directly) can no longer
                    # disagree.
                    delta = (float(mine) - float(med)) / abs(float(med))
                except Exception:
                    delta = None
            # [v1.28.4] the Posição column — the subject's rank per
            # metric ("P/L: 12º de 38"), computed on the SAME
            # eligibility the median uses.
            pos_rank, pos_of = self._position(mine, vals, direction,
                                               positive_only)
            pos_fmt = (f"{pos_rank}º de {pos_of}"
                       if pos_rank is not None and pos_of is not None
                       else "—")
            # [v2.0.2] The scheme chips for the Meu Valor / Mediana cells
            # (the labels the user's sheets cover — ROE/ROA/margins/
            # Div Yield ride the same resolvers the medians + the
            # comparison grid use; no scheme → None → plain value).
            resolver = _cmp_range_rows.get(label)

            def _cell_chip(v: Any) -> dict | None:
                if resolver is None or v is None:
                    return None
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    return None
                if v != v:  # NaN guard
                    return None
                try:
                    return resolver(float(v))
                except (TypeError, ValueError):
                    return None

            rows.append({
                "label": label,
                "tip": tip,
                "fmt": spec,
                "my": mine,
                "my_fmt": _fmt(mine, spec),
                "my_chip": _cell_chip(mine),
                "med": med,
                "med_fmt": _fmt(med, spec),
                "med_chip": _cell_chip(med),
                "delta": delta,
                "delta_fmt": _fmt(delta, "pct") if delta is not None else "—",
                "verdict": self._verdict(direction, mine, med, positive_only),
                "direction": direction,
                "pos_rank": pos_rank,
                "pos_of": pos_of,
                "pos_fmt": pos_fmt,
            })
        return rows

    # ── assembly ─────────────────────────────────────────────────────────────

    def _build(self, tk: str, sector: str,
               peers: list[dict[str, Any]]) -> dict[str, Any]:
        entries = self._fetch_all(peers)
        by_ticker = {e["ticker"]: e for e in entries}
        subject = by_ticker.get(tk) or {
            "ticker": tk, "val": {}, "fin": {}, "grw": {}, "mkt": {},
            "hist_monthly": [], "hist_daily": [], "error": ""}

        # the PT-BR contract — English engine internals never reach the UI
        # (the raw error is logged server-side, the UI says "parciais").
        for e in entries:
            raw = (e.get("error") or "").strip()
            if raw:
                print(f"[webui] screener {e['ticker']} partial: {raw}",
                      file=sys.stderr)
                e["error"] = "dados parciais"

        names = self._names(peers)
        segments = self._segments([p["ticker"] for p in peers])

        # KPI medians (formatted server-side — the cards are strings).
        def _median_of(label: str) -> str:
            for lbl, candidates, _spec, _d, _t in self._METRICS:
                if lbl == label:
                    vals = [_row_value(e, candidates) for e in entries]
                    med = self._median(
                        vals, positive_only=label in _POSITIVE_ONLY_LABELS)
                    return _fmt(med, _spec)
            return "—"

        kpis = [{"label": f"Mediana {label}", "value": _median_of(label)}
                for label in ("P/L", "P/VPA", "EV/EBITDA", "ROE", "Div Yield")]

        # peers table — P/L cheapest-first, the subject row marked.
        # [v1.28.1] Every row ALSO carries the RAW values (``*_raw``) —
        # the client's sortable headers and the best-per-column ✓ read
        # them (parsing PT-BR formatted strings back to numbers is the
        # _valSortKey hack; raw is exact and cached with the payload).
        table = []
        for p in peers:
            e = by_ticker.get(p["ticker"]) or {}
            val = e.get("val") or {}
            fin = e.get("fin") or {}
            grw = e.get("grw") or {}
            mkt = e.get("mkt") or {}
            price = mkt.get("price")
            if price is None:
                price = val.get("price")
            roe_raw = val.get("roe")
            if roe_raw is None:
                roe_raw = fin.get("roe")
            marg_raw = (val.get("marg_ebitda") if val.get("marg_ebitda") is not None
                        else fin.get("marg_ebitda"))
            if marg_raw is None:
                marg_raw = grw.get("marg_ebitda")
            table.append({
                "ticker": p["ticker"],
                "name": p["name"] or names.get(p["ticker"], ""),
                "is_subject": p["is_subject"],
                "price": _fmt(price, "brl_full"),
                # [v1.28.3] the row's MAIN price ships the band
                # pill (contract.price_pill — the same chip the Painel
                # and the comparison's Última Cotação wear).
                "price_pill": _pill(price),
                "market_cap": _fmt(val.get("market_cap"), "brl"),
                "p_l": _fmt(val.get("p_l"), "num"),
                "p_l_raw": val.get("p_l"),
                "p_vpa": _fmt(val.get("p_vpa"), "num"),
                "ev_ebitda": _fmt(val.get("ev_ebitda"), "num"),
                "roe": _fmt(roe_raw, "pct"),
                "dy": _fmt(val.get("dividend_yield"), "pct"),
                "receita": _fmt(fin.get("receita_liquida"), "brl"),
                "ebitda": _fmt(fin.get("ebitda"), "brl"),
                "marg_ebitda": _fmt(marg_raw, "pct"),
                "cresc": _fmt(grw.get("receita_yoy"), "pct"),
                "segmento": segments.get(p["ticker"], ""),
                "partial": bool(e.get("error")),
                # ── raw companions (None-safe: the client's sort puts
                #    missing values last; the ✓ needs 2+ eligible) ──
                "price_raw": price,
                "mktcap_raw": val.get("market_cap"),
                "p_vpa_raw": val.get("p_vpa"),
                "ev_ebitda_raw": val.get("ev_ebitda"),
                "roe_raw": roe_raw,
                "dy_raw": val.get("dividend_yield"),
                "receita_raw": fin.get("receita_liquida"),
                "ebitda_raw": fin.get("ebitda"),
                "marg_ebitda_raw": marg_raw,
                "cresc_raw": grw.get("receita_yoy"),
            })

        def _pl_key(r: dict[str, Any]) -> tuple:
            v = r.get("p_l_raw")
            try:
                v = float(v)
            except Exception:
                return (2, 0.0)  # missing → last
            if v > 0:
                return (0, v)    # cheapest first
            return (1, 0.0)      # losses after the positive ones
        table.sort(key=_pl_key)

        vs_rows = self._vs_rows(subject, entries)
        mkt = subject.get("mkt") or {}
        val = subject.get("val") or {}
        price = mkt.get("price")
        if price is None:
            price = val.get("price")

        payload = {
            "status": "ok",
            "ticker": tk,
            "name": names.get(tk, ""),
            "sector": sector,
            "company_count": len(peers),
            "price": price,
            "price_date": mkt.get("price_date", ""),
            "var_day": mkt.get("var_day"),
            "kpis": kpis,
            "table": table,
            "vs_rows": vs_rows,
            "charts": self._build_charts(tk, entries, vs_rows),
            "price_hist": {
                "monthly": {tk: list(subject.get("hist_monthly") or [])},
                "daily": {tk: list(subject.get("hist_daily") or [])},
            },
            "errors": [f"{e['ticker']}: algumas fontes falharam "
                       f"(indicadores parciais — veja o log do sistema)"
                       for e in entries if e.get("error")],
        }
        if not vs_rows:
            return {
                "status": "error",
                "error": (f"nenhum indicador encontrado para o setor de "
                          f"{tk} — sincronize as fontes CVM (DFP/ITR) e "
                          "Cotações na página Sincronização"),
            }
        return payload

    # ── names + segments ─────────────────────────────────────────────────────

    @staticmethod
    def _names(peers: list[dict[str, Any]]) -> dict[str, str]:
        """Trading names from the bridge DB (one batch query)."""
        tks = [p["ticker"] for p in peers]
        out = {tk: "" for tk in tks}
        try:
            import contextlib
            import sqlite3
            from data_sources.cvm._db import bridge_db_path
            db = bridge_db_path()
            if not db.exists():
                return out
            ph = ",".join("?" * len(tks))
            from data_sources._base.catalog import connect as _catalog_connect
            with contextlib.closing(_catalog_connect(
                    db, "bridge", read_only=True)) as conn:
                rows = conn.execute(
                    f"SELECT ticker, trading_name FROM ticker_map "
                    f"WHERE ticker IN ({ph})", tks).fetchall()
            for r in rows:
                out[r[0]] = (r[1] or "").strip()
        except Exception:
            pass
        return out

    @staticmethod
    def _segments(tks: list[str]) -> dict[str, str]:
        """B3 listing segment per ticker ('Novo Mercado', 'Nível 2'…).

        B3 dividends company_info first (one batch query), FCA's
        fca_valor_mobiliario filling the gaps (latest Data_Referencia
        per ticker).
        """
        out: dict[str, str] = {tk: "" for tk in tks}
        try:
            import contextlib
            from data_sources.b3.dividends.catalog import connect as _b3div
            ph = ",".join("?" * len(tks))
            with contextlib.closing(_b3div(read_only=True)) as conn:
                rows = conn.execute(
                    f"SELECT ticker, segment FROM company_info "
                    f"WHERE ticker IN ({ph})", tks).fetchall()
            for r in rows:
                if r[1]:
                    out[r[0]] = r[1]
        except Exception:
            pass
        missing = [tk for tk, v in out.items() if not v]
        if not missing:
            return out
        try:
            import contextlib
            import sqlite3
            from data_sources.cvm._db import fca_db_path
            db = fca_db_path()
            if not db.exists():
                return out
            ph = ",".join("?" * len(missing))
            from data_sources._base.catalog import connect as _catalog_connect
            with contextlib.closing(_catalog_connect(
                    db, "fca", read_only=True)) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    f"SELECT Codigo_Negociacao AS tk, Segmento AS seg "
                    f"FROM fca_valor_mobiliario "
                    f"WHERE UPPER(Codigo_Negociacao) IN ({ph}) "
                    f"ORDER BY Data_Referencia ASC",
                    [m.upper() for m in missing]).fetchall()
            for r in rows:  # ascending dates → the LAST write wins
                if r["seg"]:
                    out[(r["tk"] or "").upper()] = r["seg"]
        except Exception:
            pass
        return out

    # ── charts ───────────────────────────────────────────────────────────────

    def _build_charts(self, subject: str, entries: list[dict[str, Any]],
                      vs_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Server-built Chart.js configs (renderValChart draws as-is).

        1. pl_setor — every company's P/L, cheapest-first bars, the
           subject in amber, the sector median as a dashed line.
        2. roe_setor — the same for ROE (descending — higher is better).
        3. vs_mediana — my value (teal) vs the sector median (amber)
           grouped bars per metric.
        """
        teal, amber, grey = "#0d9488", "#f59e0b", "#64748b"
        charts: list[dict[str, Any]] = []

        def _position_chart(chart_id: str, title: str, desc: str,
                            candidates: list[tuple[str, str]],
                            scale: float, descending: bool,
                            positive_only: bool, y_title: str) -> None:
            data: list[tuple[str, float]] = []
            for e in entries:
                v = _row_value(e, candidates)
                if v is None:
                    continue
                try:
                    f = round(float(v) * scale, 2)
                except Exception:
                    continue
                if positive_only and f <= 0:
                    continue
                data.append((e["ticker"], f))
            if len(data) < 2:
                return
            data.sort(key=lambda d: d[1], reverse=descending)
            med = self._median([d[1] for d in data])
            labels = [d[0] for d in data]
            datasets: list[dict[str, Any]] = [{
                "label": subject,
                "data": [d[1] for d in data],
                "backgroundColor": [amber if t == subject else teal + "cc"
                                    for t in labels],
                "borderColor": teal,
                "borderWidth": 1,
            }]
            if med is not None:
                datasets.append({
                    "type": "line",
                    "label": "Mediana do setor",
                    "data": [round(med, 2)] * len(labels),
                    "borderColor": grey,
                    "borderDash": [6, 4],
                    "pointRadius": 0,
                    "fill": False,
                })
            charts.append({
                "id": chart_id,
                "title": title,
                "desc": desc,
                "cd": {
                    "type": "bar",
                    "data": {"labels": labels, "datasets": datasets},
                    "options": {"scales": {
                        "y": {"beginAtZero": True, "title": {"text": y_title}},
                    }},
                },
            })

        _position_chart(
            "pl_setor", "P/L no Setor",
            "Cada empresa do setor pelo P/L, da mais barata à mais cara "
            "(empresas com prejuízo ficam de fora) — a empresa analisada "
            "em destaque e a mediana do setor como linha tracejada.",
            [("val", "p_l")], 1.0, False, True, "múltiplos (×)")
        _position_chart(
            "roe_setor", "ROE no Setor",
            "Cada empresa do setor pelo ROE, da maior à menor — a empresa "
            "analisada em destaque e a mediana do setor como linha tracejada.",
            [("val", "roe"), ("fin", "roe")], 100.0, True, False, "%")

        # my value vs the median — curated metric subset (the full set
        # lives in the table above), scaled like the comparison bars.
        bar_defs = [
            ("P/L", "num", 1.0), ("P/VPA", "num", 1.0),
            ("EV/EBITDA", "num", 1.0),
            ("ROE", "pct", 100.0), ("Div Yield", "pct", 100.0),
            ("Marg. Líquida", "pct", 100.0),
        ]
        rows_by_label = {r["label"]: r for r in vs_rows}
        labels: list[str] = []
        mine: list[Any] = []
        meds: list[Any] = []
        for label, spec, scale in bar_defs:
            r = rows_by_label.get(label)
            if not r:
                continue
            labels.append(label)
            for src, bucket, is_multiple in ((r["my"], mine, spec == "num"),
                                             (r["med"], meds, spec == "num")):
                if src is None:
                    bucket.append(None)
                    continue
                try:
                    v = round(float(src) * scale, 2)
                except Exception:
                    v = None
                # a non-positive multiple is a loss — chart nothing (the
                # table carries it; the v1.27 bar rule).
                if is_multiple and (v is None or v <= 0):
                    v = None
                bucket.append(v)
        if labels:
            charts.append({
                "id": "vs_mediana",
                "title": "Meu Valor × Mediana do Setor",
                "desc": ("Barras agrupadas — a empresa analisada (teal) "
                         "contra a mediana do setor (laranja) por métrica. "
                         "Métricas em % estão escaladas; múltiplos "
                         "negativos ficam de fora."),
                "cd": {
                    "type": "bar",
                    "data": {"labels": labels, "datasets": [
                        {"label": subject, "data": mine,
                         "backgroundColor": teal + "cc",
                         "borderColor": teal, "borderWidth": 1},
                        {"label": "Mediana do setor", "data": meds,
                         "backgroundColor": amber + "cc",
                         "borderColor": amber, "borderWidth": 1},
                    ]},
                    "options": {"scales": {
                        "y": {"beginAtZero": True},
                    }},
                },
            })
        return charts


# [1.0.0.36] THE IMPORT PRE-WARM — the module's own executor owns it:
# the screener (and comparison through the same fetch seam) dispatches
# to a THREAD POOL whose workers lazily import the skills chains on
# first use. The warm removes FIRST-IMPORT LATENCY from the worker
# pool — the 1.0.0.36 round reproduced the flaky hang at 1.0.0.34's
# own tree and pinned its TIMING (not the diff); the earlier wording
# ("under a tracing import wrapper") named a wrapper the tree does not
# carry (minimax's P2-10 on 1.0.0.36 — zero meta_path hooks, zero
# import-system patches in the repo), so the claim now states exactly
# what was observed: the hang was a first-import race on the worker
# threads, the warm is its mitigation, and the census pin in
# tests/webui/test_screener_prewarm.py holds the list COMPLETE.
# The app's lifespan calls this ONCE at boot, in the main thread,
# before any worker exists; the request path then only reads
# sys.modules.
# [1.0.0.37] THE LIST IS THE WORKERS' OWN IMPORT SET (minimax's P1-1 +
# mistral's F1 + openai's P2-1, all three RAN their censuses on
# 1.0.0.36 — 8 worker-path modules stayed cold after the 4-module
# warm): the comparison workers' function-level imports
# (comparison.py:280/297/316/329/330/340/341, screener.py:834/998,
# the engine_cache façade reads) execute at REQUEST time on the pool.
# Every module a worker can lazily import is warmed here now — and
# each entry carries its OWN try (openai's P2-1 second half: the
# 1.0.0.36 single try aborted the remaining warms on the first
# failure, silently), with the failure named on stderr (a warm that
# died is a startup fact, not a quiet shrug).
_PREWARM_MODULES = (
    "skills.cvm.valuation.fetchers",
    "skills.cvm.valuation.modes.ratios",
    "skills.cvm.calculations.snapshot",
    "skills.cvm.financials.modes.summary",
    "skills.cvm.financials.modes.quarterly",
    "skills.cvm.dividends.modes.summary",
    "skills.cvm.comparison.fetchers",
    "skills.cvm.comparison.helpers",
    "skills._base",
    "data_sources.cache",
    "data_sources.b3.cotahist.query_engine",
    # the workers' own data-layer lazy imports (the census in
    # tests/webui/test_screener_prewarm.py walks the five worker-path
    # files — these are every external module their function bodies
    # reach for; a new one fails that pin until it joins this tuple)
    "data_sources._base.catalog",
    "data_sources.b3.dividends.catalog",
    "data_sources.cvm._db",
    "data_sources.cvm._bridge",
    "data_sources.cvm.cad.query_engine",
)


def prewarm_request_imports() -> None:
    """Import every lazily-imported request-path chain once, safely
    (never raises — a pre-warm failure must not block a boot; each
    module carries its own try and a failed warm is NAMED on stderr,
    never swallowed with the rest of the list)."""
    import importlib
    import sys
    for name in _PREWARM_MODULES:
        try:
            importlib.import_module(name)
        except Exception as e:            # pragma: no cover — warm only
            print(f"[webui] pre-warm falhou: {name} ({e})",
                  file=sys.stderr, flush=True)

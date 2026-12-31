"""webui/services/sync.py — data source sync service.

[WebUI v1.5] HARDENING REWRITE (fixes the 5 stacked sync-page bugs from the
multi-LLM review):

  1. Thread-safe SSE publish — the old code called asyncio.Queue.put_nowait()
     directly from the sync worker THREAD (asyncio.Queue is not thread-safe;
     events only surfaced on the 15s keepalive tick or corrupted state).
     Now subscribe() captures the running loop and _publish() schedules
     queue puts via loop.call_soon_threadsafe().
  2. tz-aware freshness — the old code subtracted tz-aware ISO timestamps
     (cotahist/brapi write UTC "+00:00") from naive datetime.now() →
     TypeError → swallowed → those sources showed "stale" FOREVER. Now
     timestamps go through sync_guard._parse_sync_ts() (UTC → local, strip
     tzinfo) — one definition of staleness, shared with the skills.
  3. domain_map DELETED — the old 8-entry map drifted from the real source
     list (13/21 sources fell through to data_source(domain="") and failed,
     and it still listed brapi). Now syncs dispatch through
     skills/_base/sync_guard._trigger_sync() — the SAME code path the skills
     use — with the full _SYNC_REGISTRY allow-list.
  4. Job registry — _jobs is now guarded by the lock, deduped (one running
     job per source — a second click returns the existing job) and capped
     (finished jobs pruned beyond 50).
  5. PT-BR errors — raw str(e) no longer reaches the UI; exceptions are
     logged server-side and the UI gets a short PT-BR message.

Freshness check is cheap (SELECT MAX(synced_at) per DB). Sync is expensive
(downloads ZIPs from CVM/B3 APIs) — always runs in a daemon thread, never
on the event loop.

[v1.20] SETTINGS + SYSTEM LOG:
  - freshness() reads the stale threshold from the settings store
    (sync.stale_hours, default 24 — the SYNC_FRESHNESS_HOURS constant was
    the hardcoded pre-v1.20 value; skills keep their own constant).
  - The sync job lifecycle (started/completed/failed + the bulk per-ticker
    progress lines) now ALSO lands in the system log ring buffer
    (webui/services/syslog.py) — the 📜 drawer shows syncs from ANY page,
    not just the Sincronização page's SSE log.
  - start_scheduler()/stop_scheduler(): the periodic auto-sync
    (sync.schedule_hours; 0 = off) — a daemon thread that re-reads the
    interval every cycle (settings changes apply without a restart) and
    fires trigger_sync_all(stale_only=True) per interval. Started by the
    app lifespan unless --no-sync.
"""
from __future__ import annotations

import asyncio
import sys
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta
from typing import Any

from skills._freshness import get_freshness
from skills._base.sync_guard import (
    _parse_sync_ts,
    _SYNC_REGISTRY,
    _trigger_sync,
    SYNC_FRESHNESS_HOURS,
)

from webui.services.settings import settings_service
from webui.services.syslog import syslog

# Sources that can be triggered from the WebUI sync page. Mirrors the
# sync_guard registry (single source of truth). brapi is gone (paid API).
def syncable_sources() -> list[str]:
    """Allow-list of triggerable sync sources (sync_guard registry keys)."""
    return sorted(_SYNC_REGISTRY.keys())


# [v1.5 fix1] Per-ticker sources — bridge and b3_dividends sync ONE ticker
# per call (the skill flows pass the company via ensure_fresh); the painel
# has no company, so the plain registry kwargs (ticker="") hard-fail with
# {"status": "error", "ticker is required"}. These two get a BULK entry
# point instead: refresh every tracked ticker (seeded from acoes.db when
# the tracking table is empty). NOT a domain_map revival — same registry
# keys, just a different entry point for the two sources whose engines
# are per-ticker by design.
# [1.0.0.10] THE THIRD ELEMENT — the force the dispatch passes the bulk
# entry: b3_dividends rides force=False (the engine's own INCREMENTAL
# semantics — issuers whose root is fresh (<24h) are skipped, the
# __bulk_run__ marker stamps the source; the user's report: the bulk
# walk "never ends" — a same-day re-click re-fetching 2,584 issuers
# was the never-ending run). [1.0.0.30] bridge rides force=False TOO
# (the user's ask: "fetch just what changed, instead of syncing all
# one by one every time"): the engine skips tickers whose link is
# <24h, walks only what changed, and its own __bulk_run__ marker
# stamps the source — the ~14-minute ×819 relink+re-fetch pass is
# gone (the FCA resolve itself stays local/fast for whoever walks).
# [1.0.0.31] the 4th tuple element carries the ttl SETTING key the
# bulk entry reads at call time (openai's P2-4): the bridge's
# per-ticker TTL follows sync.stale_hours — a 6h Limite de
# desatualização now means 6h LINKS, not 6h no-op passes over 24h
# links (b3_dividends takes no ttl: its own marker/issuer cadence is
# the engine's contract).
_BULK_SYNC: dict[str, tuple[str, str, bool, str | None]] = {
    "bridge":       ("data_sources.cvm.bridge.sync_engine", "sync_all",
                     False, "sync.stale_hours"),
    "b3_dividends": ("data_sources.b3.dividends.sync_engine", "sync_all",
                     False, None),
}


# [1.0.0.50] THE CVM HOST FAMILY — the eight sources that all
# fetch dados.cvm.gov.br (the seven ZIP engines + cad's CSV). The
# 49 chains covered DDM and the two B3 portals; this portal — the
# one whose ipe fetch the user's own report named 403 — still fired
# eight concurrent engine groups at boot (openai's P2 on the 49
# review: "the stagger reduces the initial burst but does not cap
# concurrent requests").
_CVM_HOST_SOURCES = frozenset({
    "dfp", "itr", "fre", "ipe", "fca", "vlmo", "cgvn", "cad",
})


def _shared_db_key(source: str) -> str:
    """[1.0.0.31 → 1.0.0.49 → 1.0.0.50] THE CHAIN GROUPING KEY —
    which sources run back-to-back inside ONE chain thread in
    trigger_sync_all (the boot / "Sincronizar tudo" discipline).

    [1.0.0.31] the per-FILE rule (concurrent writers on ONE SQLite
    file raced the 5s busy timeout and a healthy source reported
    FALHOU via "database is locked"). [1.0.0.49] the same-HOST
    rules (the boot burst: dados.cvm.gov.br 403'd the ipe fetch,
    dadosdemercado's WAF cut the ddm family mid-burst,
    sistemaswebb3-listados answered the dividends walk with the
    all-403 wall, and arquivos.b3.com.br went quiet mid-chain —
    one connection per portal at boot is the discipline that
    fixed the user's "some dont update at startup").

    [1.0.0.50] THREE EXTENSIONS of the same rule:
      · THE CVM CHAIN — the eight dados.cvm.gov.br fetchers (the
        seven ZIP engines + cad) ride ONE chain (openai's P2: the
        portal that actually 403'd was the one left ungated);
      · THE BRIDGE JOINS THE LISTADOS CHAIN — its ISIN pages fetch
        sistemaswebb3-listados.b3.com.br (the same portal
        b3_dividends/b3-index/b3-isin fetch; the 49 chain missed
        it because the source lives under the cvm tree);
      · THE b3-api PREFIX RULE rides BEFORE the registry lookup
        (z.ai's F-4, RAN on the 49 tree: an exception in the
        B3_TABLES lookup de-chained the family into fifteen
        standalone boot threads — the 48 burst restored by an
        accident nobody sees). The lookup stays — for the EXEC
        key below, where its failure mode fails CLOSED (the
        51 rule: an unresolved key raises a named error and
        the job fails honestly — never a silent third lock
        namespace, never a mixed lock pair).

    [1.0.0.50 → 1.0.0.52] THE MANUAL HOST SEMAPHORE (the
        honest contract, stated here because the older paragraph
        below says "a manual click waits only on ITS own file"):
        a manual click still waits only on its own FILE for the
        file lock — but every manual click on a HOST-FAMILY member
        also takes the portal's 1-slot MANUAL semaphore first
        (``_manual_host_slot``), so two manual clicks on different
        files of one portal queue behind each other (anti-rajada).
        The chain takes neither the slot nor that wait — its members
        are already serialized inside the chain thread.

    THE EXECUTION KEY IS A DIFFERENT CONCEPT NOW (z.ai's F-1 on the
    49 reviews, RAN): chain membership (this key) and the write
    lock a dispatch acquires (``_exec_lock_key``) are split — a
    host chain serializes the BOOT's members back-to-back, but a
    manual click waits only on ITS own file, never on unrelated
    members of the chain. See _exec_lock_key's own docstring.
    cotahist rides bvmf.bmfbovespa.com.br alone — a portal no
    other source touches, its own group as ever."""
    if source.startswith("ddm-"):
        return "host:dadosdemercado.com.br"
    if source in ("b3_dividends", "b3-index", "b3-isin", "bridge"):
        return "host:sistemaswebb3-listados.b3.com.br"
    if source.startswith("b3-api-"):
        # [1.0.0.50] z.ai's F-4 — the prefix rule is exception-
        # proof; the registry lookup never owns the chain verdict
        # again (its failure de-chained all fifteen tables once).
        return "host:arquivos.b3.com.br"
    if source in _CVM_HOST_SOURCES:
        return "host:dados.cvm.gov.br"
    return "src:" + source


class _LockKeyUnresolved(RuntimeError):
    """[1.0.0.51] the b3-api exec key could not name its db FILE — the
    dispatch FAILS CLOSED with this named error instead of the 50
    round's fallback to the host key: that fallback was only safe
    when EVERY same-file sibling also fell back (openai's P2 on the
    50 reviews — b3-api-lending falling back to the host key while
    b3-api-lending-balance kept the file key = two different locks,
    one lending.db, the exact under-serialization the two-key round
    was built to kill). Failing closed is safe in every mixture and
    the failure names itself in the job line; the resolution is
    cached per source so the lookup never re-raises per dispatch."""


# [1.0.0.51] the resolved exec keys — the registry lookup runs ONCE
# per source (deterministic afterwards: the cache answers before any
# risky import can raise again).
_EXEC_KEY_CACHE: dict[str, str] = {}


def _exec_lock_key(source: str) -> str:
    """[1.0.0.50 → 1.0.0.51] THE PER-FILE EXECUTION KEY — the lock a
    dispatch ACQUIRES (manual button · chain member · scheduler).
    The 49 shape keyed the execution lock on the HOST key too, so a
    manual click on one b3-api table waited behind every UNRELATED
    member of the arquivos chain (and the chain's next member
    waited behind the manual click) while the 49 docstring
    promised "a click on one b3-api source waits only on ITS
    file" — the promise is the code now:

      · b3-api sources serialize per db FILE (the four
        lending.db sources share one lock — the 1.0.0.31
        "database is locked" discipline, restored);
      · THE isin_index.db SEAM (z.ai's P2 on the 50 reviews,
        RAN): the bridge engine's ISIN fallback bulk-writes
        isin_index.db (isin_fetcher.sync, light=False — a DELETE
        + executemany of the full ~67k-entry index) while b3-isin
        dispatches the SAME writer directly; two different keys =
        two writers on one SQLite file. bridge and b3-isin share
        ONE key now (they already ride one boot chain — only the
        manual-click door was exposed);
      · everything else keeps its own per-source key (each owns
        its file);
      · the chain THREAD provides the host serialization for the
      boot — the lock's only job is same-file writers.

    A manual click on a file the chain is not currently writing
    runs immediately (at most one extra connection to the portal,
    and [1.0.0.51] the manual host slot below caps the manual
    burst itself at one connection per portal — deepseek's P3 on
    the 50 reviews). The registry lookup's failure mode FAILS
    CLOSED now (``_LockKeyUnresolved`` — see its docstring): the
    50 "fail SAFE" comment over-serialized, which was the 49
    behavior it was replacing whenever the lookup tripped."""
    if source in ("bridge", "b3-isin"):
        # one shared file (isin_index.db), one shared key
        return "b3:isin_index.db"
    if source.startswith("b3-api-"):
        if source in _EXEC_KEY_CACHE:
            return _EXEC_KEY_CACHE[source]
        key: str | None = None
        try:
            from data_sources.b3.api.catalog import B3_TABLES
            entry = _SYNC_REGISTRY.get(source)
            if entry is not None and len(entry) > 2:
                params = entry[2]("", "", "", "")
                tbl = (params.get("table")
                       if isinstance(params, dict) else None)
                if tbl and tbl in B3_TABLES:
                    key = "b3:" + str(B3_TABLES[tbl]["db_file"])
        except Exception as _e:
            print(f"[webui-sync] AVISO: a chave de arquivo de {source} "
                  f"falhou a resolver ({type(_e).__name__}: {_e}) — o "
                  "dispatch falha fechado", file=sys.stderr, flush=True)
        if key is None:
            # [1.0.0.51] FAIL CLOSED — never a silent third lock
            # namespace beside the file key its siblings acquire
            raise _LockKeyUnresolved(
                f"não foi possível resolver o arquivo db de {source} "
                f"(catálogo/registro) — a sync não iniciou para não "
                f"correr sem a trava do arquivo")
        _EXEC_KEY_CACHE[source] = key
        return key
    return "src:" + source


class SyncService:
    """Data source sync service — freshness check + background sync."""

    _MAX_FINISHED_JOBS = 50  # prune finished jobs beyond this many
    _SCHED_TICK = 30.0       # scheduler wake-up cadence (settings re-read)
    # [1.0.0.52] the barrier's own deadline — a class constant the
    # registry's pins shrink (the production shape stays the 51 15-min
    # ceiling; a pin drives the defer path in milliseconds).
    _BARRIER_TIMEOUT_S = 900.0
    # [1.0.0.52] the barrier's poll step — a class constant the
    # registry's own pins can shrink (the 51 pin paid the real 1s
    # poll twice per wait: 2.0s of pure sleeping on every run; the
    # production cadence stays 1s — a boot pass answers in a second).
    _BARRIER_POLL_S = 1.0

    def __init__(self) -> None:
        # job_id → status dict (guarded by _lock — written by worker threads,
        # read by request handlers)
        self._jobs: dict[str, dict] = {}
        # job_id of the currently RUNNING job per source (dedupe guard)
        self._running_by_source: dict[str, str] = {}
        # SSE subscribers: (event_loop, bounded queue) pairs. The loop is
        # captured at subscribe() time so the worker thread can hand events
        # to the correct loop thread-safely.
        self._subscribers: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._lock = threading.Lock()
        # [1.0.0.32] THE PER-FILE EXECUTION LOCKS (z.ai's P2-1 + openai's
        # P2 on the 1.0.0.31 reviews): the 1.0.0.31 chain serialized
        # same-file sources ONLY inside trigger_sync_all's own groups —
        # a manual per-source click (its own thread) or a second
        # "Sincronizar tudo" (the scheduler's stale pass during a long
        # chain) still ran same-file writers CONCURRENTLY (z.ai RAN'd
        # it: both chains started b3-api-instruments-derivatives).
        # Every dispatch — manual button, chain worker, scheduler —
        # now acquires the FILE's lock; a blocked job flips its
        # message to "Na fila" and runs when the file frees. One lock
        # per file, one lock held per thread (no nesting → no
        # deadlock: a source's engine never re-enters this service's
        # dispatch while holding one).
        self._file_locks: dict[str, threading.Lock] = {}
        self._file_locks_guard = threading.Lock()
        # [1.0.0.51] THE MANUAL HOST SLOT (deepseek's P3 + openai's
        # P2 on the 50 reviews): the two-key split let SEVERAL manual
        # clicks on different files of one portal run concurrently
        # ("at most one extra connection" was only true for ONE
        # click). Each portal host now carries a 1-slot semaphore the
        # MANUAL door (and the queued-member promotion) acquires —
        # the chain never takes it, so a boot chain + at most ONE
        # manual connection per portal is the global shape again.
        self._manual_slots: dict[str, threading.BoundedSemaphore] = {}
        # [1.0.0.51] the dispatch-in-flight counter — a chain leg that
        # waits for a cross-chain dependency (bridge → cad) must not
        # read "not running yet" while trigger_sync_all is STILL
        # dispatching the dependency's group (the barrier's own race:
        # the listados chain reached bridge before the CVM group's
        # cad was even registered, so the barrier returned immediately
        # — the exact race it exists to close, reproduced by the 51
        # pin). The barrier waits while a dispatch is in flight too.
        self._dispatch_n = 0
        # [1.0.0.53 → 1.0.0.54] THE TERMINAL LEDGER — _finish_job
        # records each source's LAST terminal verdict with its
        # monotonic stamp. openai's P1 on the 52 reviews: _finish_job
        # frees _running_by_source on EVERY terminal outcome, so a
        # FAILED cad satisfied the barrier — bridge ran against the
        # populated-but-stale cad.db and its bulk marker stamped the
        # source fresh over data the failed refresh never wrote.
        # [1.0.0.54] the 53 rule compared the stamp against the
        # bridge job's own registration ("did the dependency fail
        # since THIS pass's leg arrived?") — claude 1's P2 + z.ai's
        # F2 RAN the hole: a cad that failed BEFORE the click read
        # "ready" through the manual door. The ledger answers
        # LAST-OUTCOME now (no clock in the verdict): a failed or
        # deferred tail defers the dependent, a later success
        # overwrites it. The stamp column stays for the log line;
        # the 53 "_job_reg" registration registry retired with the
        # since-rule that read it.
        # [1.0.0.55] THE DURABLE FALLBACK (openai's P1 on the 54
        # reviews): the ledger is in-memory, so a failed dependency
        # left no trace across a restart and a boot-clean service
        # answered "ready" over a populated-but-stale cad.db. When
        # the ledger is SILENT for a dependency, the dependency's
        # OWN durable freshness marker answers (see
        # _dep_durable_stale) — stale defers, fresh is ready. A
        # process-local verdict still wins over the marker.
        self._last_terminal: dict[str, tuple[str, float]] = {}
        # [v1.20] periodic auto-sync scheduler state
        self._sched_stop = threading.Event()
        self._sched_thread: threading.Thread | None = None
        self._sched_last_fire = 0.0

    def _file_lock(self, key: str) -> threading.Lock:
        """[1.0.0.32] The per-file execution lock (one per shared db
        key; created lazily under its own guard)."""
        with self._file_locks_guard:
            lk = self._file_locks.get(key)
            if lk is None:
                lk = threading.Lock()
                self._file_locks[key] = lk
            return lk

    # ── freshness ────────────────────────────────────────────────────────────

    def freshness(self) -> dict[str, dict[str, Any]]:
        """Freshness status for all data sources.

        One get_freshness() pass; each timestamp parsed via sync_guard's
        tz-aware parser. Returns {"dfp": {"last_sync": ..., "stale": ...}}.

        [v1.20] The threshold is the sync.stale_hours SETTING (default 24 —
        the old SYNC_FRESHNESS_HOURS constant). Every consumer (Painel
        box, Sincronização page, "Sincronizar tudo", the startup check)
        flows through here, so one settings change moves them all.
        """
        # [1.0.0.47] openai's P3-7 — THE COMPLETION RACE, closed: the
        # 46 shape read the DB timestamps first and the running set
        # after, so a job that finished INSIDE that window answered
        # pre-completion timestamps with running=False (a successful
        # sync read stale for one poll cycle). The running set is
        # snapshotted BEFORE the walk too; when it moved, the walk
        # rides once more — the verdict belongs to one generation.
        def _running_snapshot() -> set[str]:
            with self._lock:
                return {src for src, job_id
                        in self._running_by_source.items()
                        if job_id in self._jobs
                        and self._jobs[job_id].get("status")
                        in ("running", "queued")}
        running_before = _running_snapshot()
        fresh = get_freshness()
        hours = settings_service().get("sync.stale_hours", SYNC_FRESHNESS_HOURS)
        try:
            hours = float(hours)
        except (TypeError, ValueError):
            hours = SYNC_FRESHNESS_HOURS
        max_age = timedelta(hours=hours)
        # [1.0.0.46] THE RUNNING STATE (the user's own report: the
        # table answered "atualizado" for itr WHILE its 29-minute sync
        # was still parsing — the first year's sync_state had landed
        # and the mid-flight generation read as done). A source with a
        # running/queued job carries ``running`` now; the status
        # surfaces render "sincronizando…" instead of a freshness
        # verdict that is not true yet.
        running = _running_snapshot()
        if running != running_before:
            fresh = get_freshness()   # a job finished inside the walk
        out: dict[str, dict] = {}
        for source, ts_str in fresh.items():
            stale = True
            if ts_str:
                ts = _parse_sync_ts(ts_str)
                if ts is not None:
                    # Both local-naive now (UTC stamps were converted) — safe.
                    stale = (datetime.now() - ts) > max_age
            out[source] = {
                "last_sync": ts_str or "",
                "stale": stale,
                "running": source in running,
                "status": ("running" if source in running
                           else "stale" if stale else "fresh"),
            }
        return out

    # ── SSE pub/sub (thread-safe) ───────────────────────────────────────────

    def subscribe(self) -> asyncio.Queue:
        """Subscribe to sync progress events (SSE). Returns a bounded queue.

        MUST be called from the event loop thread (it captures the running
        loop so worker threads can schedule puts onto it).
        """
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        loop = asyncio.get_running_loop()
        with self._lock:
            self._subscribers.append((loop, q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers = [(l, sq) for (l, sq) in self._subscribers if sq is not q]

    @staticmethod
    def _put(q: asyncio.Queue, event: dict) -> None:
        """Put an event on a subscriber queue (runs ON the event loop)."""
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass  # slow subscriber — drop the event, keep the stream alive

    def _publish(self, event: dict) -> None:
        """Push an event to all SSE subscribers (called from worker threads).

        asyncio.Queue is NOT thread-safe — schedule the put on each
        subscriber's event loop via call_soon_threadsafe (fix for the
        cross-thread put_nowait race).
        """
        with self._lock:
            subs = list(self._subscribers)
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(self._put, q, event)
            except RuntimeError:
                # Loop closed (stale subscriber) — drop it.
                with self._lock:
                    self._subscribers = [(l, sq) for (l, sq) in self._subscribers if sq is not q]

    # ── job registry ────────────────────────────────────────────────────────

    def _register_job(self, source: str, queued: bool = False) -> dict:
        """[1.0.0.31] trigger_sync's locked half, split out so the
        per-file chain (see trigger_sync_all) can queue a job WITHOUT
        starting its thread — the chain thread runs _run_sync itself,
        in order, one source at a time. A QUEUED job dedupes exactly
        like a running one (the chain owns it; a stray click must not
        spawn a second writer on the same file)."""
        if source not in _SYNC_REGISTRY:
            raise ValueError(f"unknown source '{source}'")
        with self._lock:
            running = self._running_by_source.get(source)
            if running and running in self._jobs \
                    and self._jobs[running].get("status") \
                    in ("running", "queued"):
                job = dict(self._jobs[running])
                job["already_running"] = True
                return job
            job_id = str(uuid.uuid4())[:8]
            self._prune_finished_locked()
            # [1.0.0.50] THE HONEST QUEUE LINE — a queued member of a
            # HOST chain shares the PORTAL (anti-rajada), not the db
            # file; the 49 line said "compartilha o arquivo db" over
            # sources that write eight DIFFERENT files (openai's P2
            # on the 49 reviews: the message lied about what the
            # wait was for).
            _host_chain = _shared_db_key(source).startswith("host:")
            self._jobs[job_id] = {
                "job_id": job_id,
                "source": source,
                "status": "queued" if queued else "running",
                "started_at": datetime.now().isoformat(timespec="seconds"),
                "progress": 0,
                "message": (
                    (f"Na fila — {source} segue a cadeia do portal "
                     f"(um acesso por vez, anti-rajada)")
                    if (queued and _host_chain) else
                    (f"Na fila — {source} compartilha o arquivo db "
                     f"com a sync anterior (serializado)")
                    if queued else f"Sincronizando {source}…"),
            }
            self._running_by_source[source] = job_id
        return dict(self._jobs[job_id])

    def _manual_host_slot(self, source: str) -> "threading.BoundedSemaphore | None":
        """[1.0.0.51] the portal's 1-slot manual semaphore (None for
        sources that own their portal alone — no host family, no
        burst to cap). Created lazily under the locks guard."""
        host = _shared_db_key(source)
        if not host.startswith("host:"):
            return None
        with self._file_locks_guard:
            sem = self._manual_slots.get(host)
            if sem is None:
                sem = threading.BoundedSemaphore(1)
                self._manual_slots[host] = sem
            return sem

    def _fail_locked_job(self, job_id: str, source: str,
                          why: str) -> None:
        """[1.0.0.51] the fail-closed lock resolution's honest
        unwind — the job never started, so it can never run: fail it,
        free the registry, tell the SSE stream. [1.0.0.53] rides
        _force_fail_job (a dead _finish_job never strands the
        registry — see its own docstring)."""
        self._force_fail_job(job_id, source, f"Sync {source}: {why}")
        self._publish({"event": "sync.failed", "job_id": job_id,
                       "source": source, "status": "failed",
                       "message": why})

    def _arm_bulk_force(self, job_id: str) -> None:
        """[1.0.0.60] THE FORCE FLAG ON THE JOB'S OWN REGISTRY ENTRY —
        the "Forçar sincronização" button (POST /all?force=1) must
        reach the BULK engines (b3_dividends · bridge) as force=True
        (a FULL re-walk), not only bypass the source-level 24h gate:
        the 59 path dispatched every bulk entry with force=False, so
        "Forçar" re-walked exactly the stale roots and the no-op
        detail's own advice ("forçar: o botão da fonte") pointed at a
        button that ALSO walked incremental. The flag rides the job
        dict the worker already owns — no signature threading through
        the chain/lock plumbing."""
        with self._lock:
            j = self._jobs.get(job_id)
            if j is not None:
                j["_bulk_force"] = True

    def trigger_sync(self, source: str, delay: float = 0.0,
                     bulk_force: bool = False) -> dict:
        """Trigger a background sync for one source. Returns the job dict.

        Raises ValueError for sources outside the sync_guard allow-list.
        Returns the EXISTING running job when one is already in flight
        (dedupe — two clicks can't run two concurrent syncs of the same
        source writing to the same SQLite DB).
        [1.0.0.32] THE FILE LOCK rides EVERY dispatch now (z.ai's
        P2-1): a manual click on a same-file source while another
        writer holds the file WAITS (the job's message says "Na
        fila") instead of racing it — the serialization is no
        longer a trigger_sync_all-only property.
        [1.0.0.49] ``delay`` — the dispatch-order stagger
        (trigger_sync_all's anti-burst spacing; the worker sleeps it
        before its first byte — the registration and this return stay
        instant).
        [1.0.0.51] THE QUEUED-MEMBER PROMOTION (deepseek's P1 +
        openai's P2 on the 50 reviews): the 50 two-key split freed
        the manual click from the HOST chain's lock, but a click on
        a member the chain had already REGISTERED still met the
        queue dedupe (``already_running`` with status "queued") and
        waited for the chain's sequential turn behind unrelated
        members — the exact wait the round promised to kill. When
        the member's own FILE lock is free (the chain is busy with
        an earlier member), the click now PROMOTES the queued job to
        running under its own lock; the chain worker later reaches
        it, sees a non-queued status and skips it (it always
        skipped claimed jobs)."""
        job = self._register_job(source)
        # [1.0.0.61] z.ai P3-5 + openai P2 — THE ARM RIDES BEFORE THE
        # DEDUPE EARLY-RETURN: a Force click that finds a QUEUED job
        # (a chain registered it; the tooltip's own promise) used to
        # promote/return it UNARMED, so the promoted worker re-walked
        # INCREMENTAL while the button said "Forçar sincronização".
        # Arming first makes the promoted job run force=True (the
        # flag lives on the job dict and survives the promotion);
        # arming a job already past the worker's read point is a
        # harmless no-op.
        if bulk_force:
            self._arm_bulk_force(job["job_id"])
        if job.get("already_running"):
            if job.get("status") == "queued":
                promoted = self._promote_queued_job(job, source)
                if promoted is not None:
                    return promoted
            return job
        try:
            key = _exec_lock_key(source)
        except _LockKeyUnresolved as e:
            # [1.0.0.51] fail CLOSED with the named error — never a
            # silent third lock namespace (see _LockKeyUnresolved)
            self._fail_locked_job(job["job_id"], source, str(e))
            return self.job_status(job["job_id"]) or job
        try:
            threading.Thread(
                target=self._run_sync_locked,
                args=(job["job_id"], source, delay, key),
                daemon=True,
            ).start()
        except Exception as e:
            # [1.0.0.33] THE START-FAILURE HONEST UNWIND (z.ai's P2-3 on
            # the 1.0.0.32 reviews, RAN: the job was registered running
            # + mapped in _running_by_source BEFORE Thread.start(); on
            # a start failure ("can't start new thread" — thread/memory
            # exhaustion, a real RuntimeError on capped boxes) NO worker
            # ever ran _run_sync's own finally: the job sat "running"
            # forever, that source answered already_running to every
            # future click until process restart, and the exception
            # ESCAPED into the route (a raw 500 — the v1.5 hardening
            # rule owns a PT-BR message). Fail the job honestly, free
            # the registry, tell the SSE stream, return the job).
            print(f"[webui-sync] thread start FAILED for {source}: {e}",
                  file=sys.stderr)
            self._force_fail_job(
                job["job_id"], source,
                f"Sync {source}: não foi possível iniciar a thread — "
                f"tente novamente")
            self._publish({"event": "sync.failed", "job_id": job["job_id"],
                           "source": source, "status": "failed"})
            # [1.0.0.34] openai's P3 — the ANSWER rides the failure too
            # (the old return handed the caller the pre-crash snapshot:
            # status "running", a message that lies; the UI's first
            # paint read a job the registry already failed).
            return self.job_status(job["job_id"]) or job
        return job

    def _promote_queued_job(self, job: dict, source: str) -> dict | None:
        """[1.0.0.51] Claim a job the chain owns but has not reached:
        when the source's FILE lock is free, the manual click
        promotes the queued job to running under its own lock and a
        fresh worker runs it; the chain worker later reaches it,
        sees a non-queued status and skips (it always skipped
        claimed jobs). None → keep the queue-dedupe answer (the file
        is busy with an outside writer, the portal's manual slot is
        held by another manual click, or the chain reached the
        member first) — the click waits for the chain's turn, the
        50 behavior, honestly disclosed.

        Both acquisitions are NON-BLOCKING by design: a promotion
        never holds the file lock while waiting on the manual slot
        (or the reverse), so no promotion/manual pair can deadlock."""
        job_id = str(job.get("job_id") or "")
        if not job_id:
            return None
        if source == "bridge":
            # [1.0.0.53] A PROMOTION NEVER OWNS THE BARRIER WAIT
            # (openai's P2 on the 52 reviews): the promotion acquires
            # the file lock + the manual slot in the CALLER'S thread —
            # waiting on cad there would block the route AND hold the
            # locks. When the cad dependency is not INSTANTLY ready
            # the promotion refuses (None — the click keeps the
            # honest queue answer); the chain's own turn runs the
            # full barrier before its locks.
            # [1.0.0.54] the verdict rides the LEDGER's last outcome
            # (see _await_source_terminal) — a cad that failed before
            # the click refuses the promotion too, never a bridge
            # built over stale cad data through the adiantamento door.
            if self._await_source_terminal("cad", 0.0) != "ready":
                return None
        try:
            lk = self._file_lock(_exec_lock_key(source))
        except _LockKeyUnresolved:
            return None     # the chain's own turn fails it closed, named
        if not lk.acquire(blocking=False):
            return None     # an outside writer owns the file
        slot = self._manual_host_slot(source)
        if slot is not None and not slot.acquire(blocking=False):
            lk.release()    # another manual click owns the portal slot
            return None
        started = False
        try:
            with self._lock:
                j = self._jobs.get(job_id)
                if j is None or j.get("status") != "queued":
                    # the chain reached it first (or it finished) —
                    # not ours to claim; the finally below gives both
                    # locks back (started never flips)
                    return None
                j["status"] = "running"
                j["message"] = (
                    f"Sincronizando {source}… (adiantado pelo clique "
                    "manual — a cadeia do portal pulará este membro)")
            try:
                threading.Thread(
                    target=self._run_promoted_sync,
                    args=(job_id, source, lk, slot), daemon=True,
                ).start()
                started = True
            except Exception as e:
                # [1.0.0.52] THE PROMOTION'S OWN START-FAILURE UNWIND
                # (deepseek's P1 + openai's P2 + claude's P2 + z.ai's
                # F-1 — all four 51 reviews named it, three RAN the
                # shape): the 51 promotion flipped the job to running
                # BEFORE Thread.start() and its except only released
                # the locks and RE-RAISED — on a start failure (thread/
                # memory exhaustion, the exact RuntimeError the 33
                # round fixed for trigger_sync's own door) the job sat
                # "running" with no worker, _running_by_source kept
                # the mapping so every later click answered
                # already_running, the chain skipped the member (not
                # queued), and the raise escaped into the route as a
                # raw 500. The 33 contract now owns THIS door too:
                # fail the job honestly, tell the SSE stream, release
                # both locks, never re-raise (the click can retry).
                print(f"[webui-sync] promoted thread start FAILED "
                      f"for {source}: {e}", file=sys.stderr)
                self._finish_job(
                    job_id, source, "failed",
                    f"Sync {source}: não foi possível iniciar a "
                    "thread — tente novamente")
                self._publish({"event": "sync.failed",
                               "job_id": job_id, "source": source,
                               "status": "failed"})
            return self.job_status(job_id)
        except Exception as e:
            # [1.0.0.52] the belt — an unexpected failure inside the
            # promotion itself (the registry section between the claim
            # and the start) also NEVER re-raises out of trigger_sync:
            # the same honest unwind as the start failure above.
            print(f"[webui-sync] promotion FAILED for {source}: {e}\n"
                  f"{traceback.format_exc()}", file=sys.stderr)
            # [1.0.0.53] the belt goes through _force_fail_job — a
            # _finish_job that PERSISTENTLY raises must not strand
            # the job "running" (z.ai's F-5 on the 52 reviews: the
            # swallow answered the stranded dict, every later click
            # already_running).
            self._force_fail_job(
                job_id, source,
                f"Sync {source}: falha ao adiantar a sync — "
                "tente novamente")
            self._publish({"event": "sync.failed",
                           "job_id": job_id, "source": source,
                           "status": "failed"})
            return self.job_status(job_id) or {
                "job_id": job_id, "source": source,
                "status": "failed",
                "message": f"Sync {source}: falha ao adiantar"}
        finally:
            if not started:
                # the worker never took ownership — give both locks
                # back (the promoted worker's finally releases them on
                # the success path; a claimed-but-not-started job must
                # not strand the file lock or the portal slot)
                if slot is not None:
                    try:
                        slot.release()
                    except Exception:
                        pass
                try:
                    lk.release()
                except Exception:
                    pass

    def _run_promoted_sync(self, job_id: str, source: str,
                           lk: threading.Lock,
                           slot: "threading.BoundedSemaphore | None") -> None:
        """The promoted worker — the file lock (and the manual slot)
        were PRE-ACQUIRED by the promotion; the run itself is the
        plain _run_sync, and the finally releases both in the
        reverse order."""
        try:
            self._run_sync(job_id, source)
        finally:
            if slot is not None:
                try:
                    slot.release()
                except Exception:
                    pass
            lk.release()

    def _force_fail_job(self, job_id: str, source: str,
                        message: str) -> None:
        """[1.0.0.53] THE LAST-RESORT UNWIND (openai's P3 + z.ai's F-5
        on the 52 reviews): the belts call _finish_job inside their
        own except, but a _finish_job that PERSISTENTLY raises left
        the job "running" in the registry — job_status answers the
        stranded dict (truthy), so the `or {...}` fallback never
        fired, _running_by_source kept the mapping, and every later
        click answered already_running until restart. The unwind
        paths go through here now: _finish_job first, and when it
        cannot land, a direct under-the-lock stamp frees the
        registry. (A registry primitive that cannot even do dict
        writes is past saving — named on stderr, not swallowed.)"""
        try:
            self._finish_job(job_id, source, "failed", message)
            return
        except Exception:
            pass
        try:
            with self._lock:
                j = self._jobs.get(job_id)
                if j is not None:
                    j["status"] = "failed"
                    j["progress"] = 100
                    j["message"] = message
                if self._running_by_source.get(source) == job_id:
                    del self._running_by_source[source]
                # [1.0.0.55] openai's P2 on the 54 reviews — the
                # direct fallback writes the TERMINAL LEDGER under the
                # same lock (the normal _finish_job lands it at its own
                # tail, but this branch is the very path a
                # persistently-raising _finish_job takes: the registry
                # could truthfully say "failed" while the dependency
                # barrier still saw no failed verdict — or an older
                # SUCCESS — and let bridge run over it)
                self._last_terminal[source] = ("failed", time.monotonic())
        except Exception as e:
            print(f"[webui-sync] AVISO: nem o force-fail pôde limpar o "
                  f"job {job_id} ({source}) — {type(e).__name__}: {e}; "
                  f"o registro pode precisar de restart", file=sys.stderr)

    def _fail_owned_members(self, owned: dict[str, str], why: str) -> None:
        """[1.0.0.54] z.ai's F1 on the 53 reviews — THE TWO BELTS THE
        53 ROUND MISSED: the chain loop's except (sync.py's own
        ``_run_file_chain``) and trigger_sync_all's chain-start
        failure still called ``_finish_job`` directly inside their
        handlers, so a ``_finish_job`` that PERSISTENTLY throws
        killed the belt itself — the chain belt stranded every
        REMAINING owned member as "queued" (prune never touches
        queued), and the start-failure belt ran in the ROUTE
        HANDLER'S OWN THREAD, where the throw escaped
        trigger_sync_all as a raw 500 (the 1.0.0.33 contract).
        Every belt entrance rides this helper now: each member's
        unwind is its OWN try/except (one member's throw never kills
        the rest), the stamp rides _force_fail_job (the direct
        under-the-lock write when the primitive cannot land), and a
        member that already ran or failed elsewhere is left alone
        (the 53 owned-filter rule)."""
        for _src, _jid in owned.items():
            try:
                with self._lock:
                    _j = self._jobs.get(_jid)
                    if _j is None or _j.get("status") != "queued":
                        continue   # ran or failed elsewhere — not ours
                self._force_fail_job(
                    _jid, _src, f"Sync {_src}: {why}")
                self._publish({"event": "sync.failed", "job_id": _jid,
                               "source": _src, "status": "failed"})
            except Exception as _be:
                print(f"[webui-sync] AVISO: o belt não pôde falhar o "
                      f"job {_jid} ({_src}) — {type(_be).__name__}: "
                      f"{_be}", file=sys.stderr)

    def _dep_durable_stale(self, source: str) -> bool:
        """[1.0.0.55] openai's P1 on the 54 reviews — THE LEDGER'S OWN
        DURABLE FALLBACK. The terminal ledger is in-memory, and a
        FAILED dependency leaves no trace across a process restart:
        cad synced fine last week, a refresh failed, BraFin restarts,
        and the boot-clean service answered "ready" to a bridge
        click — the engine's existence gate then read the
        populated-but-stale cad.db and the bulk marker stamped the
        source fresh over data the failed refresh never wrote (the
        exact stale-run class the ledger exists to close, reopened
        across restarts). When the ledger is SILENT for the
        dependency, the dependency's OWN durable marker answers:
        a FRESH one (a cad that legitimately synced inside the
        stale-hours window — the skipped-but-current leg, a success
        that predates the boot) keeps "ready"; a STALE or ABSENT
        marker defers with the honest "sincronize o CAD primeiro".
        A marker whose STAMP EXISTS but cannot be parsed defers
        ([1.0.0.56], openai's P2 — an unparseable stamp cannot prove
        freshness and the re-sync heals it); a raised freshness WALK
        (the outer exception — machinery, not data) keeps the
        pre-55 fail-open: the preflight owns connectivity verdicts."""
        try:
            ts_str = get_freshness().get(source) or ""
            if not ts_str:
                return True       # never synced in the durable record
            ts = _parse_sync_ts(ts_str)
            if ts is None:
                # [1.0.0.56] UNREADABLE STAMPS DEFER (openai's P2 on
                # the 55 reviews — the 55 shape failed OPEN here): a
                # stamp that EXISTS but cannot be parsed cannot prove
                # the dependency fresh, and the barrier is a safety
                # verdict, not a diagnostic display — the honest
                # answer is "sincronize o CAD primeiro", a SELF-HEALING
                # defer (the next cad sync rewrites the stamp). The
                # outer exception branch keeps its fail-open — a
                # raised freshness WALK is machinery, not a data
                # verdict (the preflight owns connectivity), and it
                # must never wall a fresh dependency behind a
                # transient read error.
                return True
            hours = settings_service().get(
                "sync.stale_hours", SYNC_FRESHNESS_HOURS)
            try:
                hours = float(hours)
            except (TypeError, ValueError):
                hours = SYNC_FRESHNESS_HOURS
            return (datetime.now() - ts) > timedelta(hours=hours)
        except Exception as e:
            # [1.0.0.60] openai's P2 on the 59 reviews — an inability
            # to READ the dependency's freshness no longer answers
            # "ready" (the pre-55 fail-open let an unreadable walk
            # certify a possibly-stale CAD). Unknown DEFERS — the
            # honest "sincronize o CAD primeiro" (a real cad sync
            # rewrites the stamp and heals the defer; the raised
            # walk is still LOGGED so a machinery defect can't hide).
            print(f"[webui-sync] barreira CAD→bridge: não consegui "
                  f"ler a frescura do CAD ({type(e).__name__}: {e}) — "
                  "adiando a perna (fail-closed)", file=sys.stderr)
            return True

    def _await_source_terminal(self, source: str,
                               timeout: float = 900.0) -> str:
        """[1.0.0.51 → 1.0.0.53 → 1.0.0.54] THE CAD → BRIDGE
        CROSS-CHAIN BARRIER (openai's P2 on the 50 reviews, hardened
        by every review round since): bridge consumes cad's data but
        rides the LISTADOS chain (its ISIN pages fetch sistemaswebb3);
        the two chains dispatch independently, so the listados chain
        could reach bridge while the CVM chain was still walking
        dfp/itr — bridge linked against a missing or mid-refresh
        cad.db, the bulk marker stamped the source fresh (the
        stale-only scheduler then skipped the very retry the
        row-level synced_at="" design implied).
        [1.0.0.57] THE SCOPE NOTE (mistral's F5 boundary, on the
        record): the stale_hours-is-the-freshness-contract
        adjudication holds because cad is ATOMIC (one transaction:
        delete + insert + stamp commit together — a failed refresh
        leaves the old data intact, never a fresh marker over
        damaged rows). A future dependency whose engine writes
        PER-TABLE destructive commits would reopen the question —
        the barrier's dependency set is cad-only today, and any
        addition must re-own this adjudication.

        [1.0.0.53] THE VERDICTS — a failed dependency is NOT a
        satisfied one (openai's P1 on the 52 reviews: _finish_job
        frees _running_by_source on EVERY terminal outcome, so a
        FAILED cad used to satisfy the barrier and bridge ran
        against the stale cad.db):
          "ready"      — the dependency is not live at all, and its
                         last terminal verdict landed rows
                         (completed/partial — the three-way rule) or
                         never happened in this process;
          "timeout"   — still live (or a dispatch is in flight) at
                         the deadline;
          "dep_failed" — the dependency's LAST terminal outcome was
                         failed/deferred.

        [1.0.0.54] THE LEDGER OWNS THE ANSWER, NOT THE CLOCK (claude
        1's P2 + z.ai's F2 on the 53 reviews — RAN both directions:
        the manual door was the hole): the 53 verdict gated on
        ``term[1] >= since`` (the bridge job's own registration
        stamp), so a cad that failed BEFORE the click read "ready"
        and the manual door built bridge over stale cad data — the
        engine's availability gate checks EXISTENCE, not freshness,
        and the bulk marker then stamped the source fresh over data
        the failed refresh never wrote. The ledger is LAST-OUTCOME
        by design: a later successful run overwrites it, so a
        failed/deferred tail simply means "no success has landed
        since" — defer, whatever the clock says. [1.0.0.55] the boot
        clean bound is CLOSED: a silent ledger consults the
        dependency's OWN durable freshness marker (openai's P1 on the
        54 — see _dep_durable_stale) — a stale/absent marker defers
        ("dep_stale"), a fresh one answers ready. The ``since`` stamp
        and its ``_job_reg`` registry retired with the rule that
        needed them.

        Only when cad is queued/running in THIS registry (or a
        dispatch is still in flight — the registration race) does
        the wait happen; a fresh cad, or cad not in the pass, is
        already terminal — the common case answers instantly."""
        waited = False
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                jid = self._running_by_source.get(source)
                live = bool(
                    jid and jid in self._jobs
                    and self._jobs[jid].get("status")
                    in ("running", "queued"))
                dispatching = self._dispatch_n > 0
                term = self._last_terminal.get(source)
            if not live and not dispatching:
                if term is not None:
                    if term[0] in ("failed", "deferred"):
                        # [1.0.0.59] claude 2's P3 on the 58 reviews —
                        # A FAILED LEDGER IS NOT FOREVER: the 54/56
                        # rounds gave the failed tail precedence over
                        # everything, so a cad that failed three days
                        # ago still read "dep_failed" while its own
                        # durable marker was FRESH (another process's
                        # successful sync had landed newer data — the
                        # user's boot pass is exactly that writer).
                        # The marker now answers for the failure too:
                        # a FRESH marker means data landed within the
                        # stale-hours window and bridge may run; a
                        # stale/absent marker keeps the honest
                        # "dep_failed" (the failure is still the last
                        # word about the data under it).
                        if not self._dep_durable_stale(source):
                            return "ready"
                        return "dep_failed"
                    # [1.0.0.56] AN OLD LEDGER SUCCESS IS NOT A
                    # FRESH ONE (claude's P2-3 on the 55 reviews,
                    # RAN: a cad success recorded SEVEN DAYS ago in
                    # this process answered "ready" forever — the
                    # ledger entry never ages out, and a
                    # stays-up-for-a-week server kept bridging over
                    # the same stale cad.db). The ledger's failed and
                    # deferred verdicts keep their precedence (the
                    # last word in THIS process); a SUCCESS now
                    # consults the durable marker too — the stamp is
                    # written by EVERY successful sync (any process),
                    # so it is the freshest truth about the
                    # dependency's data, and an entry older than the
                    # stale-hours window defers with dep_stale. A
                    # fresh ledger success reads a fresh marker (the
                    # same sync wrote it) — no spurious defer.
                    if self._dep_durable_stale(source):
                        return "dep_stale"
                    return "ready"
                # [1.0.0.55] THE BOOT-CLEAN LEDGER — the dependency's
                # OWN durable marker answers (openai's P1 on the 54
                # reviews: a cad that failed in a PREVIOUS process
                # leaves no in-memory trace, and a populated-but-stale
                # cad.db must not read "ready" through the engine's
                # existence-only gate). A fresh marker keeps the
                # instant "ready" — the skipped-but-current cad and
                # the fresh-skip chain case never see a spurious
                # 15-minute defer.
                if self._dep_durable_stale(source):
                    return "dep_stale"
                return "ready"
            if time.monotonic() >= deadline:
                return "timeout"
            if not waited:
                waited = True
                print(f"[webui-sync] bridge: aguardando o CAD terminar "
                      f"(dependência de dados — a cadeia listados "
                      f"segura o membro bridge)", file=sys.stderr,
                      flush=True)
            time.sleep(self._BARRIER_POLL_S)

    def _bridge_barrier_or_defer(self, job_id: str, source: str,
                                 timeout: float) -> bool:
        """[1.0.0.53] THE BARRIER AS A PRE-LOCK PRECONDITION (openai's
        P2 on the 52 reviews): the 52 check lived INSIDE _run_sync —
        AFTER the manual door had taken the host slot and the file
        lock — so a bridge waiting up to 15 min on the CVM chain's
        cad held the isin_index.db lock (b3-isin's own file, the
        seam the 50 round welded) and the listados portal's manual
        slot for the whole wait. The wait now happens BEFORE any
        lock is taken:
          · the manual door (_run_sync_locked) waits before the slot;
          · the chain's member turn waits before the member's file
            lock (a deferred member ends its turn; the chain walks);
          · a PROMOTION never owns the wait — when the dependency is
            not INSTANTLY ready the promotion refuses (the honest
            queue answer; the chain's own turn runs the barrier);
          · _run_sync keeps only an INSTANT recheck (the window
            between the outer pass and the first byte — a cad that
            started in it defers the leg, never a WAIT holding the
            locks).

        True = ready (the caller acquires the locks and runs). False
        = the job is finished "deferred" — z.ai's F-7 on the 52
        reviews: the defer is a RETRY notice, not the red FALHOU the
        52 status painted — the engine never ran, the marker was
        never touched, the next stale-only pass repeats the leg."""
        if source != "bridge":
            return True
        verdict = self._await_source_terminal("cad", timeout)
        if verdict == "ready":
            return True
        if verdict == "dep_failed":
            # [1.0.0.54] the message no longer says "nesta passada" —
            # the ledger rule answers the LAST outcome (a failure
            # that predates the click defers too); the honest line
            # names the remedy: sync the CAD first.
            msg = ("Sync bridge: adiado — o CAD FALHOU na última "
                   "tentativa (sincronize o CAD primeiro; o marker não "
                   "foi tocado; a próxima passada repete o bridge "
                   "quando o CAD terminar)")
            line = ("bridge: sincronização ADIADA — o CAD falhou na "
                    "última tentativa (o marker não foi tocado; a "
                    "próxima passada repete)")
        elif verdict == "dep_stale":
            # [1.0.0.55] the boot-clean durable read (openai's P1) —
            # no in-process verdict exists, but the CAD's own marker
            # is old or absent: the honest defer names the remedy,
            # never "FALHOU" (nothing failed in THIS process).
            msg = ("Sync bridge: adiado — o CAD está desatualizado "
                   "(sem sync recente registrada; sincronize o CAD "
                   "primeiro; o marker não foi tocado; a próxima "
                   "passada repete o bridge quando o CAD terminar)")
            line = ("bridge: sincronização ADIADA — o CAD está "
                    "desatualizado no registro durável (o marker não "
                    "foi tocado; a próxima passada repete)")
        elif timeout > 0:
            msg = ("Sync bridge: adiado — o CAD ainda está em execução "
                   f"(prazo de {int(round(timeout / 60))} min); a "
                   "próxima passada repete o bridge")
            line = ("bridge: sincronização ADIADA — o CAD não terminou "
                    "no prazo (o marker não foi tocado; a próxima "
                    "passada repete)")
        else:
            msg = ("Sync bridge: adiado — o CAD voltou a executar antes "
                   "do início; a próxima passada repete o bridge")
            line = ("bridge: sincronização ADIADA — o CAD voltou a "
                    "executar na janela de partida (o marker não foi "
                    "tocado)")
        self._finish_job(job_id, source, "deferred", msg)
        syslog.log("warning", "sync", line)
        self._publish({"event": "sync.deferred", "job_id": job_id,
                       "source": source, "status": "deferred",
                       "message": msg})
        return False

    def _run_sync_locked(self, job_id: str, source: str,
                         initial_delay: float = 0.0,
                         key: str | None = None) -> None:
        """[1.0.0.32] _run_sync behind the FILE lock — the one
        serialization point every entry point shares (manual button,
        chain worker, scheduler). A job that finds the file busy
        flips its message to the honest "Na fila" line and runs when
        the previous writer releases.
        [1.0.0.49] ``initial_delay`` — the anti-burst stagger: the
        worker sleeps it BEFORE its first byte (the dispatch-order
        spacing against the upstream portals' rate limits — the job
        stays "running" with the honest spacing note).
        [1.0.0.51] ``key`` — the caller-resolved exec key (the
        resolution FAILS CLOSED in trigger_sync before the thread
        starts; the chain worker resolves its own per member)."""
        if initial_delay and initial_delay > 0:
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["message"] = (
                        f"Partida espaçada (~{initial_delay:.0f}s) — "
                        f"anti-rajada de sync")
            time.sleep(initial_delay)
        # [1.0.0.53] THE BARRIER BEFORE THE LOCKS (openai's P2 on the
        # 52 reviews) — a bridge leg waits for its cad dependency
        # BEFORE acquiring the manual host slot and the file lock, so
        # the wait never blocks b3-isin's file or the portal's manual
        # slot (see _bridge_barrier_or_defer for the four doors).
        if not self._bridge_barrier_or_defer(
                job_id, source, self._BARRIER_TIMEOUT_S):
            return
        # [1.0.0.51] the MANUAL HOST SLOT — acquired BEFORE the file
        # lock (never the reverse: the promotion takes the file lock
        # non-blockingly first, so a blocking manual job holding the
        # slot and waiting for the file can never close a cycle with
        # a promotion holding the file and NOT blocking on the slot)
        slot = self._manual_host_slot(source)
        if slot is not None and not slot.acquire(blocking=False):
            with self._lock:
                if job_id in self._jobs:
                    self._jobs[job_id]["message"] = (
                        "Na fila do portal — um acesso manual por vez "
                        "(anti-rajada)")
            slot.acquire()
        try:
            try:
                lk = self._file_lock(key if key is not None
                                     else _exec_lock_key(source))
            except _LockKeyUnresolved as _ke:
                # no caller passes key=None today — the belt keeps a
                # direct call from stranding its job "running" forever
                self._fail_locked_job(job_id, source, str(_ke))
                return
            if not lk.acquire(blocking=False):
                with self._lock:
                    if job_id in self._jobs:
                        self._jobs[job_id]["message"] = (
                            "Na fila — aguardando a sync anterior liberar o "
                            "arquivo db (serializado)")
                lk.acquire()
            try:
                self._run_sync(job_id, source)
            finally:
                lk.release()
        finally:
            if slot is not None:
                try:
                    slot.release()
                except Exception:
                    pass

    def _run_file_chain(self, sources: list[str],
                        owned: dict[str, str] | None = None,
                        initial_delay: float = 0.0) -> None:
        """[1.0.0.31] THE PER-FILE CHAIN WORKER — the sources that write
        the SAME SQLite file (see _shared_db_key) run strictly one
        after another in THIS thread.
        [1.0.0.32] z.ai's P2-1 — UP-FRONT REGISTRATION + THE FILE
        LOCK: trigger_sync_all registers the whole group as QUEUED
        before this thread starts (``owned``: source → job_id), so
        (a) the Sincronização page shows the REAL queue from the
        first second, (b) a per-source click on any member dedupes
        against the queued job (no second writer), and (c) a SECOND
        "Sincronizar tudo" finds every member owned and starts
        nothing. Each turn acquires the file lock — a source the
        chain doesn't own (an outside runner on the same file) is
        WAITED OUT, never raced.
        [1.0.0.33] THE OWNED FILTER (z.ai's P3-1 on the 1.0.0.32
        reviews): trigger_sync_all now passes ONLY the owned members
        (``sources`` == ``[s for s in sources if s in owned]``) — a
        member that was already_running at registration and FINISHED
        before the chain reached it used to hit the register-now
        branch below, re-register and re-run a FULL second sync
        minutes-wide (the file lock serializes but does not dedupe).
        Direct calls with owned=None keep today's register-now
        behavior.
        [1.0.0.33] THE BELT (z.ai's P2-2 tail): _run_sync owns its
        own try/except, but an exception BETWEEN the per-source
        turns (the lock/registry sections) would strand every
        REMAINING owned job as queued forever — the loop is wrapped
        now and the not-yet-run owned members fail honestly."""
        owned = owned if owned is not None else {}
        # [1.0.0.49] the chain's own anti-burst stagger — the whole
        # group sleeps its dispatch-order spacing before the FIRST
        # member's first byte (the queued members' page lines read the
        # honest "Partida espaçada" note on the chain head).
        if initial_delay and initial_delay > 0:
            _head = owned.get(sources[0]) if sources else None
            if _head:
                with self._lock:
                    if _head in self._jobs:
                        self._jobs[_head]["message"] = (
                            f"Partida espaçada (~{initial_delay:.0f}s) — "
                            f"anti-rajada de sync")
            time.sleep(initial_delay)
        try:
            for src in sources:
                job_id = owned.get(src)
                if job_id is None:
                    # direct call (no up-front registration): register now
                    try:
                        job = self._register_job(src, queued=True)
                    except ValueError:
                        continue
                    if job.get("already_running"):
                        continue
                    job_id = job["job_id"]
                # [1.0.0.51] THE PROMOTION PRE-CHECK — a manual click
                # may have PROMOTED this member to running under its
                # own file lock: skip WITHOUT waiting on the lock
                # (the old shape blocked the chain on the promoted
                # member's lock before ever seeing it was claimed).
                with self._lock:
                    _j = self._jobs.get(job_id)
                    if _j is None or _j.get("status") != "queued":
                        continue
                # [1.0.0.51 → 1.0.0.52] THE CAD → BRIDGE BARRIER moved
                # INTO the worker (_run_sync) — one precondition every
                # door goes through (manual · promoted · chain; see
                # _await_source_terminal's own docstring for the why).
                # The chain no longer awaits here: its member turn
                # holds the file lock while bridge runs, and the
                # worker's own check answers the same verdict.
                try:
                    # [1.0.0.51] fail CLOSED per member — the chain
                    # keeps walking its remaining members
                    _key = _exec_lock_key(src)
                except _LockKeyUnresolved as _ke:
                    self._fail_locked_job(job_id, src, str(_ke))
                    continue
                # [1.0.0.53] THE BARRIER BEFORE THE MEMBER'S FILE LOCK
                # (openai's P2 on the 52 reviews — the 52 check ran
                # inside _run_sync, i.e. WITH the lock held; see
                # _bridge_barrier_or_defer). A deferred member ends
                # its own turn here; the chain walks on.
                if not self._bridge_barrier_or_defer(
                        job_id, src, self._BARRIER_TIMEOUT_S):
                    continue
                lk = self._file_lock(_key)
                with lk:
                    with self._lock:
                        j = self._jobs.get(job_id)
                        if j is None or j.get("status") != "queued":
                            # claimed/finished elsewhere — not ours to run
                            continue
                        j["status"] = "running"
                        j["message"] = f"Sincronizando {src}…"
                    self._run_sync(job_id, src)
        except Exception as e:
            # the belt: the not-yet-run owned members must not sit
            # "queued" forever (pruning never touches queued — the
            # chain owns it; a dead chain owns nothing).
            # [1.0.0.54] z.ai's F1 on the 53 reviews — the belt rides
            # _fail_owned_members now: a _finish_job that PERSISTENTLY
            # throws used to kill the belt itself, stranding the
            # REMAINING queued members (the 53 round migrated three
            # entrances and missed this one); each member's unwind is
            # its own try/except inside the helper.
            print(f"[webui-sync] file chain FAILED: {e}\n"
                  f"{traceback.format_exc()}", file=sys.stderr)
            self._fail_owned_members(
                owned, "a fila não pôde ser concluída — tente novamente")

    def _prune_finished_locked(self) -> None:
        """Cap the finished-job history (caller holds the lock). A
        QUEUED job is live (the chain owns it) — never pruned."""
        finished = [jid for jid, j in self._jobs.items()
                    if j.get("status") not in ("running", "queued")]
        if len(finished) > self._MAX_FINISHED_JOBS:
            for jid in finished[: len(finished) - self._MAX_FINISHED_JOBS]:
                self._jobs.pop(jid, None)

    def _finish_job(self, job_id: str, source: str, status: str, message: str) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id]["status"] = status
                self._jobs[job_id]["progress"] = 100
                self._jobs[job_id]["message"] = message
            if self._running_by_source.get(source) == job_id:
                del self._running_by_source[source]
            # [1.0.0.53 → 1.0.0.54] THE TERMINAL LEDGER (see
            # __init__) — the barrier's LAST-OUTCOME read. A
            # FAILED/DEFERRED cad answers dep_failed for every bridge
            # that asks, whatever the clock says (the 54 rule); a
            # COMPLETED/PARTIAL cad lands rows (the three-way
            # verdict's own rule — partial is data that landed,
            # never a failure), so those stay "ready" verdicts.
            self._last_terminal[source] = (status, time.monotonic())
        # [1.0.0.47] A LANDED SYNC INVALIDATES THE EVENTS CACHE — in
        # external mode the proventos events sig reads the server, not
        # the local mtimes (which never move), so the generation
        # counter is the honest signal: a finished sync bumps it and
        # the next events read walks fresh (a cheap batch — one round
        # trip per catalog). Outside external mode the mtime is still
        # the rule; the bump is a harmless extra miss on the sync that
        # just rewrote the files anyway.
        # [1.0.0.48] z.ai's F12 — THE BUMP RIDES EVERY FINISH, not
        # only completed/partial: the engines commit per year, so a
        # job that dies mid-run may have landed real rows; answering
        # "failed" without the bump let the external events cache
        # serve up to 30 minutes of stale over rows that just landed.
        # The counter is cheap and an extra miss is one batch.
        try:
            from webui.services.empresa.proventos import (
                bump_external_events)
            bump_external_events()
        except Exception:
            pass

    def _run_sync(self, job_id: str, source: str) -> None:
        """Run the actual sync in a background thread.

        Dispatches through sync_guard._trigger_sync() — the same code path
        the skills use — so ALL registered sources work (the old 8-entry
        domain_map left 13 sources broken and still listed brapi).
        Per-ticker sources (bridge, b3_dividends) go through their bulk
        sync_all() entry points instead (see _BULK_SYNC).

        [1.0.0.13] THE THREE-WAY VERDICT — the user's report (the
        b3_dividends breaker logs: "sync_all done: 2 ok, 16 degraded,
        0 errors" → "sincronização FALHOU"; "making it abort after 15
        will always result in failure"): the dividends bulk answers
        "partial" when some issuers land and the source answers its
        known-degraded payload for the rest — a partial run is NOT a
        failure (data landed; the marker logic already keeps the
        source honestly stale so the next pass retries). The box now
        says PARCIAL with the counts; a DDM degraded-snapshot answer
        (the inner result's degraded flag) gets its own DEGRADADA
        verdict with the snapshot's note; only a real error says
        FALHOU.
        """
        try:
            # [1.0.0.53] THE INSTANT RECHECK — the full barrier wait
            # moved BEFORE the locks (see _bridge_barrier_or_defer);
            # what stays here is the last window: the outer pass said
            # ready, the locks were taken, and a NEW cad dispatch may
            # have started in between. One instant look — a live
            # dependency DEFERS the leg (fail closed: never a run
            # against a mid-refresh cad, and never a WAIT holding the
            # locks — openai's P2 on the 52 reviews). The marker is
            # never touched and the stale-only pass retries later.
            if not self._bridge_barrier_or_defer(job_id, source, 0.0):
                return
            push_since = time.time()   # [1.0.0.43] the push's mtime gate
            self._publish({"event": "sync.started", "job_id": job_id, "source": source})
            syslog.log("info", "sync", f"{source}: sincronização iniciada")
            if source in _BULK_SYNC:
                result = self._run_bulk_sync(job_id, source)
            else:
                result = _trigger_sync(source)
            status = result.get("status", "unknown")
            # [1.0.0.43 → 1.0.0.44] THE EXTERNAL WRITE CONTRACT —
            # DIRECT WRITES (the default in external mode): the
            # engines themselves wrote the server through
            # ``catalog.connect(read_only=False)`` — there is nothing
            # to push (the files never moved). Only 43's recovery
            # contract (``WEBUI_DB_WRITE=file``) still pushes the
            # files it wrote after the verdict.
            push_note = ""
            if status in ("ok", "partial"):
                from webui.services.external_push import (
                    external_direct_writes,
                )
                if external_direct_writes():
                    push_note = " · gravado direto no servidor"
                else:
                    push_note = self._external_push(job_id, source,
                                                   push_since)
            inner = (result.get("result")
                     if isinstance(result.get("result"), dict) else {})
            # the DDM degraded-snapshot shape: top-level ok, the inner
            # result carrying degraded=True + the honest note (nothing
            # re-written, the snapshot's age in the note)
            degraded_snapshot = bool(inner.get("degraded"))
            if status == "ok" and degraded_snapshot:
                note = str(inner.get("note") or
                           "snapshot servido — nada regravado")
                self._finish_job(job_id, source, "partial",
                                 f"Sync {source}: degradado — {note}"
                                 f"{push_note}")
                syslog.log("warning", "sync", f"{source}: sincronização "
                           f"DEGRADADA — {note}")
                self._publish({"event": "sync.partial", "job_id": job_id,
                               "source": source, "status": "partial",
                               "message": f"degradado — {note}"})
            elif status == "ok":
                self._finish_job(job_id, source, "completed",
                                 f"Sync {source}: concluído{push_note}")
                syslog.log("info", "sync", f"{source}: sincronização concluída")
                self._publish({
                    "event": "sync.completed",
                    "job_id": job_id,
                    "source": source,
                    "status": "completed",
                })
            elif status == "partial":
                # the dividends bulk's own honest verdict — the counts,
                # never the old all-or-nothing FALHOU
                ok_n = inner.get("ok", 0)
                dg_n = inner.get("degraded", 0)
                er_n = inner.get("errors", 0)
                tot_n = inner.get("total", 0)
                msg = (f"Sync {source}: parcial — {ok_n} ok · "
                       f"{dg_n} degradados · {er_n} erros "
                       f"(de {tot_n} emissores){push_note}")
                extra = inner.get("detail") or ""
                line = (f"{source}: sincronização PARCIAL ({ok_n} ok, "
                        f"{dg_n} degradados, {er_n} erros)"
                        + (f" — {extra}" if extra else ""))
                self._finish_job(job_id, source, "partial", msg)
                syslog.log("warning", "sync", line)
                self._publish({"event": "sync.partial", "job_id": job_id,
                               "source": source, "status": "partial",
                               "message": f"parcial — {ok_n} ok · "
                                          f"{dg_n} degradados · "
                                          f"{er_n} erros"
                               + (f" ({extra})" if extra else "")})
            else:
                # [1.0.0.38] THE REASON RIDES THE VERDICT (the user's own
                # machine: five DDM syncs answered a bare "sincronização
                # FALHOU" while the real reason — the per-slug 403s, the
                # focus zero-parse — sat in the engine's return dict the
                # box never read). _trigger_sync's own error summary
                # (capped) joins the toast, the syslog and the SSE event:
                # a failure that names itself is half-fixed already.
                _why = str(result.get("error") or "").strip()
                _why = _why[:180] + ("…" if len(_why) > 180 else "")
                _msg = f"Sync {source}: falhou"
                if _why:
                    _msg += f" — {_why}"
                self._finish_job(job_id, source, "failed", _msg)
                syslog.log("error", "sync", f"{source}: sincronização "
                           f"FALHOU" + (f" — {_why}" if _why else ""))
                self._publish({
                    "event": "sync.failed",
                    "job_id": job_id,
                    "source": source,
                    "status": "failed",
                    "message": _why or "falhou",
                })
        except Exception as e:
            # Log the real traceback server-side; UI gets a short PT-BR line.
            print(f"[webui-sync] job {job_id} ({source}) FAILED: {e}\n"
                  f"{traceback.format_exc()}", file=sys.stderr)
            syslog.log("error", "sync",
                       f"{source}: erro interno ({type(e).__name__})")
            # [1.0.0.54] z.ai's F1 tail on the 53 reviews — THE SIXTH
            # ENTRANCE: this except-path rode _finish_job directly, so
            # a primitive that throws (a class the belt round's own
            # rule says migrates EVERYWHERE) escaped _run_sync into
            # the caller — the chain belt failed the OTHER members
            # but left THIS one "running" (the stranded class: no
            # worker, _running_by_source mapped, every later click
            # already_running until restart). _force_fail_job owns it
            # now (the direct under-the-lock stamp when the primitive
            # cannot land) — pinned by the fault-injection twin.
            self._force_fail_job(
                job_id, source, f"Sync {source}: erro interno")
            self._publish({
                "event": "sync.failed",
                "job_id": job_id,
                "source": source,
                "status": "failed",
            })

    def _external_push(self, job_id: str, source: str,
                       since: float) -> str:
        """[1.0.0.43] Push the files this sync wrote to the external
        server copy (webui/services/external_push.py owns the staging
        + atomic-swap discipline). Runs INSIDE the sync's own job
        thread — the Sincronização page shows the honest "Enviando…"
        leg, the file chain stays serialized, and a heavy push
        (cotahist) delays its own chain only. Returns the PT-BR note
        for the verdict ("" when nothing to do — file mode, or a
        no-op run that wrote nothing)."""
        try:
            from webui.services.external_push import (
                external_push_enabled, push_changed_since,
            )
            if not external_push_enabled():
                return ""
            with self._lock:
                j = self._jobs.get(job_id)
                if j is not None:
                    j["message"] = ("Enviando a cópia para o servidor "
                                    "PostgreSQL…")
            self._publish({
                "event": "sync.progress", "job_id": job_id,
                "source": source, "status": "running",
                "message": "enviando a cópia para o servidor…"})
            note = push_changed_since(since)
            if note and not note.startswith(" —"):
                syslog.log("info", "sync", f"{source}: push externo —"
                           f"{note.lstrip(' ·')}")
            elif note:
                syslog.log("error", "sync", f"{source}: push externo "
                           f"FALHOU{note}")
            return note
        except Exception as e:
            print(f"[webui-sync] external push FAILED: {e}\n"
                  f"{traceback.format_exc()}", file=sys.stderr)
            syslog.log("error", "sync", f"{source}: o push externo "
                       "FALHOU — a cópia no servidor ficou para trás "
                       "(os arquivos seguem íntegros; o próximo sync "
                       "repete o push)")
            return " — a cópia no servidor não foi atualizada"

    def _run_bulk_sync(self, job_id: str, source: str) -> dict:
        """[v1.5 fix1] Bulk path for per-ticker sources (bridge, b3_dividends).

        Calls the engine's sync_all() with a progress callback that
        publishes sync.progress SSE events — the painel log shows
        "PETR4: ok (12/380)" lines as the loop advances.
        [1.0.0.10] the force rides the _BULK_SYNC entry (both = False
        — the incremental skip; [1.0.0.31] the docstring's old "bridge
        = True as ever" was drift from 1.0.0.30, exactly the kind a
        maintainer tunes the wrong knob from).
        [1.0.0.31] the bridge entry hands sync.stale_hours down as
        ttl_hours (openai's P2-4 — the marker cadence and the link
        cadence follow the ONE setting).
        """
        import importlib
        entry = _BULK_SYNC[source]
        module_path, fn_name, bulk_force = entry[0], entry[1], entry[2]
        ttl_setting = entry[3] if len(entry) > 3 else None
        mod = importlib.import_module(module_path)
        bulk_fn = getattr(mod, fn_name)
        kwargs: dict[str, Any] = {}
        # [1.0.0.60] THE FORCE FLAG — "Forçar sincronização" arms the
        # job's registry entry; the bulk engine rides force=True (a
        # FULL re-walk) instead of the incremental skip. The per-source
        # button and the regular "Sincronizar tudo" keep the .10/.30
        # incremental contract (the user's own "fetch just what
        # changed" ask).
        _job = self._jobs.get(job_id) or {}
        _force = bool(_job.get("_bulk_force")) or bulk_force
        if ttl_setting:
            hours = settings_service().get(ttl_setting, SYNC_FRESHNESS_HOURS)
            try:
                hours = float(hours)
            except (TypeError, ValueError):
                hours = SYNC_FRESHNESS_HOURS
            kwargs["ttl_hours"] = hours

        def _on_progress(p: dict) -> None:
            msg = (f"{p.get('ticker', '')}: {p.get('status', '')} "
                   f"({p.get('done', '?')}/{p.get('total', '?')})")
            self._publish({
                "event": "sync.progress",
                "job_id": job_id,
                "source": source,
                "message": msg,
            })
            syslog.log("info", "sync", f"{source}: {msg}")

        result = bulk_fn(force=_force, trace_id="",
                         on_progress=_on_progress, **kwargs)
        # Shape like _trigger_sync's contract so _run_sync's status logic
        # sees a plain ok/error status.
        status = result.get("status", "unknown")
        return {"status": status, "source": source, "result": result}

    def trigger_sync_all(self, stale_only: bool = True,
                          bulk_force: bool = False) -> dict:
        """[v1.5 fix1] Trigger background syncs for every syncable source.

        Powers the painel's "Sincronizar tudo" button. With stale_only=True
        (the default) sources fresh within the 24h window are skipped —
        one click brings everything up to date without re-downloading
        hundreds of MB that are already current. The per-source buttons
        still force unconditionally.

        Each source still gets its own job (dedupe applies — a
        source already syncing is counted, not re-triggered).
        [1.0.0.31] THE PER-FILE SERIALIZATION (the seam audit's P2):
        sources that write the SAME SQLite file (lending.db × 4,
        instruments.db × 3, derivatives_summary.db × 2,
        extra_catalog.db × 2) no longer get one thread each — one
        CHAIN thread runs them in order (a ~90K-row DELETE+INSERT
        can outrun the 5s busy timeout; the loser answered FALHOU
        via "database is locked" while perfectly healthy). Unique
        files keep the plain one-thread-per-source shape.
        """
        fresh = self.freshness() if stale_only else {}
        stale_sources: list[str] = []
        skipped_fresh = 0
        already_running = 0
        for source in syncable_sources():
            if stale_only and not fresh.get(source, {}).get("stale", True):
                skipped_fresh += 1
                continue
            stale_sources.append(source)
        # group by the file they write (unique-per-source otherwise)
        groups: dict[str, list[str]] = {}
        for source in stale_sources:
            groups.setdefault(_shared_db_key(source), []).append(source)
        started: list[dict] = []
        # [1.0.0.49] THE START STAGGER (the user's own report: the
        # boot's "start sync" fired ~14 concurrent groups and the
        # upstream portals (dados.cvm.gov.br · sistemaswebb3 ·
        # dadosdemercado) rate-limited the BURST — ipe answered 403
        # while its seven CVM siblings landed fine, the BDI renewals
        # door went quiet mid-chain). Each group's WORKER now waits
        # ~1.2s × its dispatch order before its first network byte
        # — the dispatch itself stays instant (the button answers
        # with the full queue immediately), and the same total
        # parallelism stands once everyone is up; just no zero-second
        # wall of connections against one host family at a time.
        _group_n = 0
        with self._lock:
            # [1.0.0.51] the cross-chain barrier's own race, closed:
            # while this counter is > 0 a barrier leg keeps waiting —
            # the dependency's group may not be dispatched yet
            self._dispatch_n += 1
        try:
            for sources in groups.values():
                _delay = min(1.2 * _group_n, 20.0)
                _group_n += 1
                if len(sources) > 1:
                    # [1.0.0.32] z.ai's P2-1 — UP-FRONT REGISTRATION: the
                    # whole group is queued as real jobs BEFORE the chain
                    # thread starts. The Sincronização page shows the full
                    # queue from the first second; a per-source click on
                    # any member dedupes against the queued job; a SECOND
                    # "Sincronizar tudo" (double-click, or the scheduler's
                    # stale pass landing mid-chain) finds every member
                    # owned and starts NOTHING (the 1.0.0.31 lazy
                    # registration let a second chain double-run every
                    # file group concurrently — z.ai RAN'd it).
                    owned: dict[str, str] = {}
                    for src in sources:
                        try:
                            job = self._register_job(src, queued=True)
                        except ValueError:
                            continue
                        if job.get("already_running"):
                            already_running += 1
                            # [1.0.0.61] the Force pass arms the
                            # queued member it did not own too (the
                            # .60 path armed only its OWN
                            # registrations — a member queued by an
                            # earlier chain kept the incremental
                            # flag while the button promised a
                            # full re-walk)
                            if bulk_force and job.get("status") == "queued":
                                self._arm_bulk_force(job["job_id"])
                            continue
                        owned[src] = job["job_id"]
                        started.append(dict(job))
                    if owned:
                        # [1.0.0.60] the Force path arms every chain
                        # member's job (the worker reads the flag)
                        if bulk_force:
                            for _jid in owned.values():
                                self._arm_bulk_force(_jid)
                        # [1.0.0.33] THE OWNED FILTER (z.ai's P3-1): the
                        # chain runs ONLY the members this dispatch owns —
                        # a member already running elsewhere that finishes
                        # mid-chain never gets re-registered + re-run (a
                        # double full sync, minutes wide).
                        _chain_sources = [s for s in sources if s in owned]
                        try:
                            threading.Thread(
                                target=self._run_file_chain,
                                args=(_chain_sources, owned, _delay),
                                name="sync-chain", daemon=True,
                            ).start()
                        except Exception as e:
                            # [1.0.0.33 → 1.0.0.54] THE START-FAILURE
                            # HONEST UNWIND (z.ai's P2-2 on the 1.0.0.32
                            # reviews, RAN): the group was queued +
                            # mapped BEFORE the thread start; a start
                            # failure left every member "queued" FOREVER
                            # (no worker would ever run its finally —
                            # _prune never touches queued, _register_job
                            # dedupes against it, the scheduler's stale
                            # pass finds every member owned and starts
                            # nothing) — the whole file group was
                            # sync-dead until process restart. Fail every
                            # owned job honestly, free the registry, tell
                            # the SSE stream — never raise.
                            # [1.0.0.54] z.ai's F1 on the 53 reviews —
                            # this belt ran in the ROUTE HANDLER'S own
                            # thread and still called _finish_job
                            # directly, so a throwing _finish_job escaped
                            # trigger_sync_all as a raw 500 (the 1.0.0.33
                            # contract). The helper owns it now: one
                            # member's throw never kills the rest, never
                            # re-raises out of the route.
                            print(f"[webui-sync] chain thread start FAILED "
                                  f"({'+'.join(owned)}): {e}", file=sys.stderr)
                            self._fail_owned_members(
                                owned,
                                "a fila não pôde ser iniciada — "
                                "tente novamente")
                            # [1.0.0.34] openai's P3 — the STARTED list rides
                            # the failure too: the entries handed to the
                            # response were the pre-crash "queued"
                            # snapshots; refresh each owned member from the
                            # registry so the sync page's first paint reads
                            # the honest failure, not a queue that died.
                            for _i, _entry in enumerate(started):
                                _jid = _entry.get("job_id")
                                if _jid in owned.values():
                                    started[_i] = (
                                        self.job_status(_jid) or _entry)
                else:
                    job = self.trigger_sync(sources[0], delay=_delay,
                                            bulk_force=bulk_force)
                    if job.get("already_running"):
                        already_running += 1
                    else:
                        started.append(job)
        finally:
            with self._lock:
                self._dispatch_n -= 1
        return {
            "started": started,
            "skipped_fresh": skipped_fresh,
            "already_running": already_running,
            "total_sources": len(syncable_sources()),
            # [1.0.0.49] the honest dispatch disclosure — the stagger
            # moves the group starts over ~1.2s each; the SSE stream's
            # "iniciada" lines now carry the pacing the boot owns.
            "dispatch_stagger_s": 1.2,
        }

    def job_status(self, job_id: str) -> dict | None:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j) if j else None

    def all_jobs(self) -> list[dict]:
        with self._lock:
            return [dict(j) for j in self._jobs.values()]

    # ── [v1.20] periodic auto-sync scheduler ──────────────────────────────────

    def start_scheduler(self) -> None:
        """Start the periodic auto-sync (sync.schedule_hours; 0 = off).

        Idempotent; the interval is re-read every cycle so a settings
        change applies without a restart. Fires trigger_sync_all(stale_only
        =True) — the "Sincronizar tudo" semantics, deduped per source.
        """
        if self._sched_thread is not None and self._sched_thread.is_alive():
            return
        self._sched_stop.clear()
        self._sched_last_fire = time.monotonic()
        self._sched_thread = threading.Thread(
            target=self._sched_loop, name="webui-sync-scheduler", daemon=True,
        )
        try:
            self._sched_thread.start()
        except Exception as e:
            # [1.0.0.34] openai's P3 on the 1.0.0.33 reviews: a start
            # failure left an UNSTARTED thread object parked in
            # _sched_thread (the is_alive() guard above then kept
            # answering "running" to every future start attempt — the
            # scheduler was dead until process restart, silently).
            # Clear the handle: the next start_scheduler call retries.
            self._sched_thread = None
            print(f"[webui-sync] scheduler thread failed to start: {e}",
                  file=sys.stderr)

    def stop_scheduler(self) -> None:
        """Signal the scheduler to stop (app shutdown)."""
        self._sched_stop.set()

    def _sched_loop(self) -> None:
        while not self._sched_stop.wait(self._SCHED_TICK):
            try:
                interval = settings_service().get("sync.schedule_hours", 0)
                interval = float(interval) if interval else 0.0
            except (TypeError, ValueError):
                interval = 0.0
            if interval <= 0:
                continue
            if time.monotonic() - self._sched_last_fire < interval * 3600.0:
                continue
            self._sched_last_fire = time.monotonic()
            h = f"{interval:g}".replace(".", ",")
            syslog.log("info", "sync",
                       f"Agenda automática: sincronizando fontes desatualizadas "
                       f"(intervalo de {h}h)")
            try:
                res = self.trigger_sync_all(stale_only=True)
                n = len(res.get("started", []))
                syslog.log("info", "sync",
                           f"Agenda automática: {n} fonte(s) iniciada(s), "
                           f"{res.get('skipped_fresh', 0)} já atualizada(s)")
            except Exception as e:
                syslog.log("error", "sync",
                           f"Agenda automática falhou: {type(e).__name__}: {e}")

"""data_sources/ddm/_base/sync_base.py -- Shared sync-engine infrastructure.

The 7 DDM sync_engine.py files split into two clean groups:

  - Multi-page (inflation, juros, poupanca): sync_all() iterates over a
    catalog of slugs, fetches each slug concurrently via ThreadPoolExecutor
    (max_workers=3), parses each HTML response, then sequentially writes
    all observations to the DB in a single connection.

  - Single-page (acoes, dividends, fluxo, focus): sync_all() makes one
    HTTP call, parses the single HTML response, then writes all
    observations to the DB in a single connection. Optionally runs a
    DELETE FROM <table> before the INSERT (the "B4 stale-row cleanup"
    pattern) for full-refresh sources.

This module provides:
  - BaseDDMSyncEngine class with:
      * _progress(msg), _now(), _today_date() static methods.
      * _record_sync_state(conn, slug, last_date, row_count, synced_at)
        static method (the INSERT-OR-REPLACE into sync_state -- identical
        SQL across all 7 sources; only the `last_date` value computation
        differs, and that's done by the caller).
      * sync_single_page(...) classmethod -- the acoes/dividends/fluxo/focus
        pattern. Takes callbacks for fetch / parse / connect / ensure_schema
        / row-mapping / last_date computation / result-extras.
      * sync_multi_page(...) classmethod -- the inflation/juros/poupanca
        pattern. Takes callbacks for fetch / parse-pipeline / connect /
        ensure_schema / row-mapping + a catalog dict.

The per-source sync_engine.py keeps:
  - sync_all(force) -- the public entry point; calls the base method.
  - sync_index(slug, force) -- multi-page: real per-slug sync; single-page:
    alias for sync_all (slug ignored or validated).

[v2] W4 fix: _today_date() now uses UTC (was local time) for consistency
with _now().
[v2] I9 fix: _progress() now uses stdlib logging instead of stderr print.
[v2] I11 fix: Added _validate_observations() for row-count + value-range checks.

[Phase 3, Commit 1] Extracted from the 7 sync_engine.py files.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


# [I9] Set up a per-source logger.
_logger = logging.getLogger("ddm.sync")
if not _logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[%(name)s] %(message)s"))
    _logger.addHandler(_handler)
    _logger.setLevel(logging.INFO)


# ── [1.0.0.11] THE CHALLENGE FINGERPRINTS + THE SNAPSHOT CACHE ─────────────
# The combined review's PARTIAL verdict on the 1.0.0.10 retry ("the
# retry should be paired with a challenge detector … not make zero
# parsed observations the sole challenge detector") + the user's own
# fresh-install report (THREE forced fetches inside ~6s all answered
# the challenge page — the old 2s-flat double-retry was one episode
# from the WAF's perspective, while the old-tree install fetched ONCE
# 20s later and got the real page): the zero-parse path now (1)
# CLASSIFIES the HTML (challenge markers vs a real layout change),
# (2) retries a CHALLENGE with a bounded backoff that spans the WAF's
# own clearance window (5s → 15s → 45s, max 3 attempts), (3) falls
# back to the LAST-GOOD SNAPSHOT (the per-source HTML saved on the
# last successful parse — the sync rides it with the honest
# "degraded" verdict instead of hard-failing a whole source over a
# WAF episode), and (4) logs the page's own title + first 200 chars so
# the next failure on the user's machine tells us exactly what came
# back.

_CHALLENGE_MARKERS = (
    "cloudfront", "aws-waf-token", "awsalb", "captcha", "challenge",
    "cf-chl", "cf-challenge", "attention required", "just a moment",
    "verifying you are human", "verify you are human", "request blocked",
    "access denied", "acesso negado", "ddos protection", "incapsula",
    "request unsuccessful", "enable javascript and cookies",
    "are you a robot", "bot verification",
)


def classify_html(html: str) -> str:
    """[1.0.0.11 → 1.0.0.12] Classify a fetched page:
    "challenge" — the HTML carries WAF/CDN interstitial markers;
    "binary"    — the body is NOT text at all (undecoded compression:
                  a 200 answer whose "html" is raw compressed bytes —
                  the ddm-focus outage's exact shape: Accept-Encoding
                  advertised a codec the process couldn't decode, the
                  CDN answered with it, httpx passed the bytes through
                  undecoded and the parser answered 0 rows);
    ""          — a real page (layout-change or healthy alike; the
                  caller's own zero-parse decides what that means).

    Case-insensitive marker scan of the first ~8KB (the interstitials
    are small pages; the real 260KB focus page never matches the
    markers). The binary verdict reads the first 512 chars: HTML from
    any of our sources is ASCII-leaning text — when control characters
    (outside tab/CR/LF and the U+FFFD replacement) dominate, the body
    is compressed/binary garbage, never a layout change.
    [1.0.0.13] C1 CONTROLS JOIN THE BAD SET (claude's 1.0.0.12 P3:
    the probe decoded 2,000 random 4KB compressed bodies per codec —
    under a cp1252/latin-1 declaration ~1 in 5 real gzip bodies
    leaked past the C0-only rule, because cp1252 maps 0x80-0x9F to
    printable glyphs and latin-1 keeps them as C1); U+0080-U+009F now
    count as bad too — no real HTML rides C1 controls in its first
    512 chars."""
    if not html:
        return ""
    head = html[:8192].lower()
    for m in _CHALLENGE_MARKERS:
        if m in head:
            return "challenge"
    # [1.0.0.12] the binary/undecoded fingerprint — checked after the
    # challenge markers (a compressed challenge body still answers
    # "challenge"; the binary verdict owns what the markers miss).
    probe = html[:512]
    if probe:
        bad = sum(1 for ch in probe
                  if ((ord(ch) < 32 and ch not in "\t\n\r")
                      or (0x80 <= ord(ch) <= 0x9F)
                      or ch == "\ufffd"))
        if bad / len(probe) > 0.10:
            return "binary"
    return ""


def _html_title(html: str) -> str:
    m = re.search(r"<title[^>]*>([\s\S]{0,120}?)</title>", html[:8192], re.I)
    return (m.group(1).strip() if m else "")


def _snapshot_dir() -> Path:
    """[1.0.0.11] The per-source last-good-HTML cache's home —
    <resolved data root>/.ddm_cache/ (the data root's own hidden dir;
    never the repo, never the zip).

    [1.0.0.19] THE ROOT READS THE ONE RESOLVER CHAIN (claude 2's
    1.0.0.18 P2-2): the old body built the dir from cfg.database_root
    ALONE, so a process walking two WEBUI_DATA_ROOTs shared ONE hidden
    dir — root B's degraded fallback re-parsed ROOT A's snapshot (a
    foreign tree's last-good HTML answering as this root's own — the
    exact fork the chain exists to kill; the docstring's "the data
    root's own hidden dir" was already the promise). The dir now rides
    resolve_data_root()[0] — the _ISIN cache's own 1.0.0.13 fix
    (WEBUI_DATA_ROOT beats DATABASE_ROOT, so every root owns its own
    cache)."""
    try:
        from data_sources._base.catalog import resolve_data_root
        d = resolve_data_root()[0] / ".ddm_cache"
        d.mkdir(parents=True, exist_ok=True)
        return d
    except Exception:
        return Path(".ddm_cache")


def _snapshot_path(slug: str) -> Path:
    return _snapshot_dir() / f"{slug}.html"


def _snapshot_meta_path(slug: str) -> Path:
    """[1.0.0.12] The snapshot's own sidecar — <slug>.meta.json beside
    the HTML, carrying the ref_date the CAPTURING sync computed (focus:
    the bulletin's capture day; fluxo: the page's own date) and the
    capture moment. The degraded fallback reads it so the honest note
    can name the snapshot's own age and date (the roadmap's aging
    disclosure) instead of re-stamping old data as today's."""
    return _snapshot_dir() / f"{slug}.meta.json"


def _save_snapshot(slug: str, html: str, ref_date: str = "") -> None:
    """[1.0.0.11 → 1.0.0.12] Persist the last-good HTML for a source
    (atomic — best-effort: a failure never breaks the sync that owns
    it). [1.0.0.12] the meta sidecar rides along: {"ref_date": the
    capturing sync's own last_date, "captured_at": now} — the degraded
    fallback's honest provenance (a snapshot from N days ago is named
    as such; the old data never wears today's date)."""
    try:
        from core.atomic_write import atomic_write
        atomic_write(_snapshot_path(slug), html)
    except Exception:
        try:
            _snapshot_path(slug).write_text(html, encoding="utf-8")
        except Exception:
            pass
    try:
        meta = {"ref_date": str(ref_date or ""),
                "captured_at": datetime.now(timezone.utc).isoformat()}
        _snapshot_meta_path(slug).write_text(
            json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _load_snapshot(slug: str) -> tuple[str, dict]:
    """[1.0.0.12] The snapshot pair — (html, meta). The meta is {}
    for a snapshot that predates the sidecar (the 1.0.0.11 shape: only
    the HTML exists); callers treat "" ref_dates honestly."""
    try:
        p = _snapshot_path(slug)
        html = (p.read_text(encoding="utf-8", errors="replace")
                if p.exists() else "")
    except Exception:
        html = ""
    meta: dict = {}
    if html:
        try:
            mp = _snapshot_meta_path(slug)
            if mp.exists():
                loaded = json.loads(mp.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    meta = loaded
        except Exception:
            meta = {}
    return html, meta


def _snapshot_age_note(meta: dict) -> str:
    """[1.0.0.12] The snapshot's own age, in days — the honest note's
    own line (the roadmap's "ddm-focus snapshot aging disclosure": a
    3-day-old snapshot says '3 dias', not just 'snapshot')."""
    cap = str(meta.get("captured_at") or "")
    if not cap:
        return ""
    try:
        then = datetime.fromisoformat(cap.replace("Z", "+00:00"))
        days = int((datetime.now(timezone.utc) - then).total_seconds()
                   // 86400)
        if days <= 0:
            return "capturado hoje"
        if days == 1:
            return "capturado há 1 dia"
        return f"capturado há {days} dias"
    except (ValueError, TypeError):
        return ""


# ── [1.0.0.39] THE ZERO-PARSE EVIDENCE + THE POISONED CHECK-IN ────────
# The user's own machine is the only ground truth for what the DDM
# pages look like (the sandbox stays WAF-blocked), and every report
# since the redesign arrived as a one-line verdict: "página baixada
# porém o parser respondeu 0 observações". Two contracts now ride
# that verdict:
#
#   1. THE EVIDENCE DUMP (dump_page): the exact HTML that failed is
#      written under <data_root>/ddm_dumps/ — the next report
#      carries the page itself, not a guess; the error dict names
#      the dump path (BRAFIN_DDM_DUMP=0 off).
#
#   2. THE POISONED CHECK-IN (deepseek's own P1 from the 1.0.0.37
#      frontier review, finally landed): the zero-parse used to
#      leave sync_state UNTOUCHED — the last SUCCESS's stamp kept
#      reading fresh until the stale-hours window expired, so a
#      layout change at 09:00 kept the card green until midnight
#      while every hourly sync answered the same error. The poison
#      row re-stamps synced_at="" (the dividends marker pattern:
#      freshness reads STALE immediately, the poller retries the
#      live page) while PRESERVING the old row's last_date and
#      row_count — the table still holds what the last success
#      wrote, and the stamp says exactly that.


def _zero_parse_evidence(slug: str, html: str, reason: str) -> str:
    """[1.0.0.39] Best-effort dump of the page that zero-parsed.
    Returns the written path ("" when disabled/unwritable) — never
    raises, never gates the verdict."""
    try:
        from data_sources.ddm._base.dump import dump_page
        return dump_page(slug, html, reason)
    except Exception:
        return ""


def _poison_sync_state(conn, slug: str) -> bool:
    """[1.0.0.39] The zero-parse check-in: synced_at="" (freshness
    reads STALE now, not after the window), last_date and row_count
    preserved from the existing row when one exists (the table's own
    data did not change — only the CHECK-IN failed). Best-effort: a
    poison failure never masks the honest error.

    [1.0.0.40] Returns whether the poison row actually landed
    (deepseek P3-2: the callers' log lines said "sync_state
    envenenado" unconditionally — a locked DB at that moment made
    the log claim a state that never happened; the message is now
    conditional on this bool)."""
    try:
        old = conn.execute(
            "SELECT last_date, row_count FROM sync_state "
            "WHERE slug=?", (slug,)).fetchone()
        last_date = (old["last_date"] if old and "last_date" in
                     old.keys() else "") or ""
        row_count = (old["row_count"] if old and "row_count" in
                     old.keys() else 0) or 0
        # [1.0.0.41] deepseek P3-6: an UPDATE when the row exists
        # (a future column of sync_state survives the poison instead
        # of being wiped by the four-column REPLACE), an INSERT only
        # when it does not.
        cur = conn.execute(
            "UPDATE sync_state SET synced_at='' WHERE slug=?",
            (slug,))
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO sync_state "
                "(slug, last_date, synced_at, row_count) "
                "VALUES (?, ?, ?, ?)",
                (slug, str(last_date), "", int(row_count)))
        return True
    except Exception:
        return False


class BaseDDMSyncEngine:
    """Base class for DDM sync engines.

    Subclasses set:
        SOURCE_NAME: str  -- e.g. "inflation" (for the log prefix
                             "[ddm.inflation]").

    Provides:
        _progress(msg)               -- log via stdlib logging.
        _now()                       -- ISO timestamp (UTC).
        _today_date()                -- YYYY-MM-DD (UTC).
        _record_sync_state(conn, slug, last_date, row_count, synced_at)
            -- INSERT OR REPLACE into sync_state. Identical SQL across all
               7 sources.
        sync_single_page(**kwargs)   -- single-page sync pattern.
        sync_multi_page(**kwargs)    -- multi-page sync pattern with TPE.
    """

    SOURCE_NAME: str = ""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # [I9] Per-subclass logger.
        cls._logger = logging.getLogger(f"ddm.{cls.SOURCE_NAME}") if cls.SOURCE_NAME else _logger

    @classmethod
    def _progress(cls, msg: str) -> None:
        """[I9] Log via stdlib logging instead of stderr print."""
        cls._logger.info(msg)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _today_date() -> str:
        """[W4] Return today's date as YYYY-MM-DD (UTC).

        Previously used local time, which was inconsistent with _now()
        (UTC). At 23:30 BRT (02:30 UTC), this created a ref_date vs
        synced_at mismatch. Now both use UTC.
        """
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @staticmethod
    def _record_sync_state(
        conn,
        slug: str,
        last_date: str,
        row_count: int,
        synced_at: str,
    ) -> None:
        """Write (or update) the sync_state row for a slug.

        Identical SQL across all 7 DDM sources. The `last_date` value is
        source-specific (computed by the caller before invoking this):

          - inflation/juros/poupanca/dividends: max(o.get("ref_date"|"record_date"))
          - acoes: _today_date() (scrape date -- no ref_date in payload).
          - fluxo: max(ref_date) from DESC-sorted observations.
          - focus: _today_date() as the ref_date.
        """
        conn.execute(
            "INSERT OR REPLACE INTO sync_state "
            "(slug, last_date, synced_at, row_count) "
            "VALUES (?, ?, ?, ?)",
            (slug, last_date, synced_at, row_count),
        )

    @staticmethod
    def _validate_observations(
        observations: list[dict],
        source_name: str,
        min_count: int = 1,
        max_count: int = 100000,
        value_ranges: dict[str, tuple[float, float]] | None = None,
    ) -> list[dict]:
        """[I11] Validate observations before INSERT.

        Checks:
          - Row count is within [min_count, max_count].
          - If value_ranges is provided, checks that numeric values are
            within the specified (min, max) range. Outliers are logged
            and the observation is SKIPPED (not inserted).

        Args:
            observations: List of observation dicts.
            source_name:  Source name for logging (e.g. "fluxo").
            min_count:    Minimum expected row count. If fewer, log a warning
                          but still return the observations (don't block sync).
            max_count:    Maximum expected row count. If more, log a warning.
            value_ranges: Optional dict mapping field name to (min, max) tuple.
                          e.g. {"value": (-50000, 50000)} for fluxo (millions R$).

        Returns:
            The filtered list of observations (outliers removed).
        """
        logger = logging.getLogger(f"ddm.{source_name}")
        count = len(observations)
        if count < min_count:
            logger.warning(
                f"Low row count: {count} (expected >= {min_count}). "
                "Source may have changed HTML layout."
            )
        if count > max_count:
            logger.warning(
                f"High row count: {count} (expected <= {max_count}). "
                "Source may have changed HTML layout."
            )

        if not value_ranges:
            return observations

        filtered = []
        skipped = 0
        for obs in observations:
            keep = True
            for field, (vmin, vmax) in value_ranges.items():
                val = obs.get(field)
                if val is not None and isinstance(val, (int, float)):
                    if val < vmin or val > vmax:
                        logger.warning(
                            f"Outlier skipped: {field}={val} "
                            f"(expected [{vmin}, {vmax}]) in obs: {obs}"
                        )
                        keep = False
                        break
            if keep:
                filtered.append(obs)
            else:
                skipped += 1

        if skipped > 0:
            logger.warning(
                f"Skipped {skipped} outlier observations out of {count}"
            )
        return filtered

    # ────────────────────────────────────────────────────────────────────
    # Single-page sync (acoes, dividends, fluxo, focus)
    # ────────────────────────────────────────────────────────────────────

    @classmethod
    def sync_single_page(
        cls,
        *,
        fetch_fn: Callable[..., dict],
        parse_fn: Callable[[str], list[dict]],
        connect_fn: Callable[..., Any],
        ensure_schema_fn: Callable[[Any], None],
        insert_sql: str,
        row_mapper: Callable[[dict, str], tuple],
        slug: str,
        table_name: str | None = None,
        full_refresh: bool = False,
        compute_last_date: Callable[[list[dict]], str] | None = None,
        result_extras: Callable[[list[dict], str, str], dict] | None = None,
        extra_write_fn: Callable[..., None] | None = None,
        force: bool = False,
    ) -> dict:
        """Single-page sync: fetch + parse + write to DB + record sync_state.

        Args:
            fetch_fn:          callable(force=force) -> page dict.
            parse_fn:          callable(html) -> list[observation dicts].
            connect_fn:        callable(read_only=False) -> sqlite3.Connection.
            ensure_schema_fn:  callable(conn) -> None (creates tables if missing).
            insert_sql:        the INSERT OR REPLACE INTO ... SQL with ? placeholders.
            row_mapper:        callable(observation_dict, now_iso) -> tuple (matches insert_sql).
            slug:              the sync_state slug (e.g. "acoes", "dividends", "fluxo", "focus").
            table_name:        the table to DELETE FROM when full_refresh=True
                               (e.g. "stocks", "dividends", "fluxo_observations").
            full_refresh:      if True, run `DELETE FROM <table_name>` before INSERT.
                               Used by acoes, dividends (Phase 2 B4 cleanup).
                               NOT used by focus (accumulates history by
                               ref_date). [1.0.0.13] the degraded-snapshot
                               fallback also reads table_name — the poison
                               row's row_count is the table's REAL COUNT(*)
                               (never the snapshot's parse count over an
                               empty/deleted DB); focus passes the name for
                               the count alone.
            compute_last_date: callable(observations) -> str. If None, last_date="".
            result_extras:     callable(observations, last_date, now) -> dict of
                               extra keys to merge into the result dict
                               (e.g. fluxo returns {"last_date": ...},
                                focus returns {"ref_date": ...}).
            extra_write_fn:    [v2] optional callable(conn, observations, now,
                               last_date) -> None, invoked INSIDE the same
                               transaction as the main INSERT (after it, before
                               _record_sync_state) in BOTH the full-refresh and
                               the accumulate paths. Lets a source write to
                               ADDITIONAL tables atomically — used by acoes
                               (v2) to append the day's snapshot to
                               stocks_history (the evolution store). A raised
                               exception rolls the whole sync back (the main
                               rows too — same all-or-nothing contract).
            force:             passed to fetch_fn.

        Returns:
            {"status": "ok", "rows": <int>, "synced_at": <iso>, ...extras}
            or the upstream error dict if fetch_fn returned an error.
        """
        page = fetch_fn(force=force)
        if page.get("status") != "ok":
            return page

        html = page.get("html", "")
        observations = parse_fn(html)

        # [1.0.0.10 → 1.0.0.12] THE ZERO-OBSERVATION LADDER — the user's
        # fresh-install report (THREE fetches inside ~6s, all answering
        # the WAF challenge page) exposed both halves of the old retry:
        # (a) the flat 2s double-retry was ONE episode from the WAF's
        # perspective (the old-tree install's single fetch 20s later got
        # the real page — the clearance window is tens of seconds, not
        # 2); (b) zero-parse was the ONLY signal (the combined review's
        # PARTIAL verdict — "do not make zero parsed observations the
        # sole challenge detector"). The ladder now:
        #   1. CLASSIFY the HTML — challenge markers (cloudfront,
        #      captcha, "Attention Required"…) vs a real page vs
        #      BINARY (undecoded compression — the ddm-focus outage's
        #      shape: a 200 whose body is raw compressed bytes);
        #   2. a CHALLENGE retries with a bounded BACKOFF that spans
        #      the WAF's own clearance window — 5s → 15s → 45s, max 3
        #      attempts (the user's paste: 20s later the same machine
        #      got the real page);
        #   3. a real-page zero-parse keeps the QUICK retry (2s × 2 —
        #      a transient empty or a cache pin, not a challenge);
        #   4. [1.0.0.12] a BINARY body does NOT retry — the same
        #      headers would earn the same bytes; it skips to the
        #      honest error naming the compression (the fetch's own
        #      content-encoding disclosure rides the message);
        #   5. still zero + a LAST-GOOD SNAPSHOT → the honest DEGRADED
        #      verdict: NOTHING is re-written from the snapshot (the
        #      data landed when the snapshot was CAPTURED — re-writing
        #      it now would fabricate today's ref_date for old data,
        #      the 1.0.0.12 review's exact finding), the sync_state
        #      row carries an EMPTY synced_at (the dividends marker
        #      pattern — the source reads STALE and the next pass
        #      retries the live page), and the note names the
        #      snapshot's own age (the roadmap's aging disclosure);
        #   6. still zero with NO snapshot → the honest error, now with
        #      the page's own TITLE + first 200 chars + the negotiated
        #      HTTP version + the content-encoding logged, so the next
        #      failure on the user's machine says exactly WHAT came
        #      back.
        if not observations:
            kind = classify_html(html)
            if kind == "binary":
                # [1.0.0.12] the undecoded-compression fast exit — no
                # retry ladder (the same request shape earns the same
                # bytes); the honest error below names it.
                cls._progress(
                    "[ddm] corpo binário/comprimido não decodificável "
                    f"({len(html or '')} chars, encoding="
                    f"{page.get('content_encoding', '?')}) — sem "
                    "retry (o mesmo pedido responderia os mesmos "
                    "bytes)")
            elif kind == "challenge":
                for attempt, backoff in enumerate((5.0, 15.0, 45.0), 1):
                    try:
                        import time as _t
                        _t.sleep(backoff)
                    except Exception:
                        pass
                    cls._progress(
                        f"[ddm] desafio WAF (challenge) — re-buscando "
                        f"({attempt}/3, aguardando {backoff:.0f}s)")
                    page = fetch_fn(force=True)
                    if page.get("status") != "ok":
                        return page          # the retry's fetch error rides
                    html = page.get("html", "")
                    observations = parse_fn(html)
                    if observations:
                        break
                    if classify_html(html) == "binary":
                        break                # the compression exit owns it
            else:
                for attempt in (1, 2):
                    try:
                        import time as _t
                        _t.sleep(2.0)
                    except Exception:
                        pass
                    cls._progress(
                        f"[ddm] parse vazio — re-buscando (tentativa "
                        f"{attempt}/2, força cache)")
                    page = fetch_fn(force=True)
                    if page.get("status") != "ok":
                        return page          # the retry's fetch error rides
                    html = page.get("html", "")
                    observations = parse_fn(html)
                    if observations:
                        break

            # [1.0.0.11 → 1.0.0.12] THE SNAPSHOT FALLBACK — a
            # still-zero CHALLENGE with a LAST-GOOD HTML on disk
            # answers the honest DEGRADED verdict. The 1.0.0.11 shape
            # re-parsed the snapshot and WROTE its rows with the
            # CURRENT moment's ref_date — old market expectations
            # wearing today's date (the 1.0.0.12 review's P2: "the
            # application can represent old market expectations as
            # today's observations and consider the source freshly
            # synchronized" — both halves were true: the fabricated
            # ref_date AND the fresh sync_state). The new contract:
            #   - the observations ALREADY sit in the DB (the capture
            #     run wrote them — the snapshot is that run's own
            #     HTML); nothing is re-written;
            #   - the sync_state row carries an EMPTY synced_at (the
            #     source reads STALE — the next pass retries the live
            #     page; a poller can never pin the source on a WAF
            #     episode);
            #   - the result carries the honest degraded note WITH the
            #     snapshot's own age + ref_date, and rows=0 (the count
            #     THIS run landed — the truth).
            if (not observations and slug
                    and classify_html(html) == "challenge"):
                snap, snap_meta = _load_snapshot(slug)
                if snap:
                    snap_obs = parse_fn(snap)
                    if snap_obs:
                        age_note = _snapshot_age_note(snap_meta)
                        age_disp = age_note or "idade indisponível"
                        snap_ref = str(snap_meta.get("ref_date") or "")
                        note = ("desafio WAF persistente — nada "
                                "re-gravado: os dados em tela são os do "
                                "último snapshot bom ("
                                + (age_note or "idade indisponível")
                                + (f", ref_date {snap_ref}" if snap_ref
                                   else "")
                                + "; a fonte segue desatualizada até a "
                                "página viva responder)")
                        cls._progress(
                            f"[ddm] desafio WAF persistente — o "
                            f"snapshot responde ({len(snap_obs)} "
                            f"observações, {age_disp}); NADA "
                            f"re-gravado, o sync_state carimba vazio "
                            f"(fonte segue desatualizada)")
                        # the honest poison row: the source reads stale
                        # (an EMPTY synced_at — the dividends marker
                        # pattern) until the live page answers again.
                        # [1.0.0.13] THE ROW_COUNT IS THE TABLE'S OWN
                        # (claude's 1.0.0.12 P2-5: with the DB deleted
                        # or empty, the old write stamped the SNAPSHOT's
                        # parse count over an empty table — the row
                        # claimed N rows that were not there; the KPIs
                        # and preflight read sync_state.row_count). The
                        # poison row now carries the REAL COUNT(*) when
                        # the table is named (the snapshot's own parse
                        # count rides result.snapshot_rows instead).
                        poison_rows = len(snap_obs)
                        try:
                            conn = connect_fn(read_only=False)
                            try:
                                ensure_schema_fn(conn)
                                if table_name:
                                    cnt = conn.execute(
                                        f"SELECT COUNT(*) FROM"
                                        f" {table_name}").fetchone()
                                    poison_rows = int(cnt[0]) if cnt else 0
                                cls._record_sync_state(
                                    conn, slug, snap_ref,
                                    poison_rows, "")
                                conn.commit()
                            finally:
                                conn.close()
                        except Exception:
                            pass
                        return {
                            "status": "ok",
                            "rows": 0,
                            "synced_at": "",
                            "note": note,
                            "degraded": True,
                            "snapshot": True,
                            "snapshot_ref_date": snap_ref,
                            "snapshot_rows": len(snap_obs),
                        }

        # [1.0.0.8] THE ZERO-OBSERVATION HONESTY — the user's fresh-
        # install report ("focus.db … tabela principal vazia"): a page
        # that fetches but parses to ZERO rows is a FAILURE (layout
        # change, WAF challenge, empty server day) — answering ok with
        # 0 rows and writing sync_state would wear the ok face while
        # the table stays empty forever. An error verdict, NO sync_state
        # write: the source stays honestly unsynced and the sync box
        # shows the failure.
        # [1.0.0.11] the error now carries the DIAGNOSTICS (title +
        # first 200 chars + the HTTP version — the next failure on the
        # user's machine tells us exactly what the WAF answered).
        # [1.0.0.12] a BINARY body names the compression (the ddm-focus
        # outage's verdict — "layout mudou?" was the wrong question).
        if not observations:
            title = _html_title(html)
            kind = classify_html(html)
            snippet = re.sub(r"\s+", " ", (html or "")[:200]).strip()
            # [1.0.0.39] THE EVIDENCE DUMP + THE POISONED CHECK-IN —
            # the exact page that failed lands under <data_root>/ddm_dumps/
            # (the next report carries the layout itself), and the
            # sync_state row is POISONED (synced_at="" — freshness
            # reads stale IMMEDIATELY, not after the stale-hours
            # window; last_date/row_count preserved: the table's own
            # data did not change, only the check-in failed).
            dump_path = _zero_parse_evidence(
                slug or cls.SOURCE_NAME or "page", html or "",
                f"zero-parse: {len(html or '')} chars, título="
                f"{title or '(sem título)'} classe={kind or 'página real'}")
            poisoned = False
            if slug:
                try:
                    pconn = connect_fn(read_only=False)
                    try:
                        ensure_schema_fn(pconn)
                        poisoned = _poison_sync_state(pconn, slug)
                        pconn.commit()
                    finally:
                        pconn.close()
                except Exception:
                    poisoned = False
            cls._progress(
                f"[ddm] zero-parse — {len(html or '')} chars, título "
                f"{title or '(sem título)'!r}, http="
                f"{page.get('http_version', '?')}, encoding="
                f"{page.get('content_encoding', '—')!r}, classe="
                f"{kind or 'página real'}, trecho: {snippet!r}"
                + (f" — página despejada em {dump_path}"
                   if dump_path else "")
                + ("; sync_state envenenado (synced_at vazio — a fonte "
                   "lê desatualizada AGORA)"
                   if poisoned else
                   "; sync_state NÃO envenenado (a gravação falhou — "
                   "a frescura lê o último carimbo)"))
            if kind == "binary":
                return {
                    "status": "error",
                    "error": (
                        "A página foi baixada porém o corpo veio "
                        "comprimido/binário (" +
                        str(page.get("content_encoding") or "?") +
                        ") — não decodificável (o Accept-Encoding "
                        "anuncia só o que o processo decodifica; "
                        "instale a dependência que decodifica o "
                        "encoding acima). Nada gravado; o sync_state "
                        "carimba vazio (a fonte lê desatualizada)."),
                    "fetched_html_len": len(html or ""),
                    "html_title": title,
                    "http_version": page.get("http_version", ""),
                    "content_encoding": page.get("content_encoding", ""),
                    "body_class": "binary",
                    "dump": dump_path,
                }
            return {
                "status": "error",
                "error": ("A página foi baixada porém o parser respondeu "
                          "0 observações (layout mudou? bloqueio?) — nada "
                          "gravado; o sync_state carimba vazio (a fonte "
                          "lê desatualizada AGORA)."),
                "fetched_html_len": len(html or ""),
                "html_title": title,
                "http_version": page.get("http_version", ""),
                "content_encoding": page.get("content_encoding", ""),
                "body_class": kind,
                "dump": dump_path,
            }

        now = cls._now()

        last_date = ""
        if compute_last_date:
            ld = compute_last_date(observations)
            if ld:
                last_date = ld

        conn = connect_fn(read_only=False)
        ensure_schema_fn(conn)
        try:
            if full_refresh and table_name:
                # [B4 stale-row cleanup] Full-refresh pattern: delete ALL
                # existing rows before re-inserting. This removes rows that
                # DDM dropped from the page (INSERT OR REPLACE only touches
                # rows in the new payload, leaving stale rows behind).
                #
                # [v2 fix B7] Wrap DELETE + INSERT in an explicit BEGIN
                # transaction so a crash between the two doesn't leave the
                # table empty. Without BEGIN, the DELETE may auto-commit
                # (depending on the sqlite3 module's isolation level),
                # losing data if the INSERT fails. BEGIN defers all writes
                # until commit() -- a failure rolls back to pre-DELETE.
                conn.execute("BEGIN")
                conn.execute(f"DELETE FROM {table_name}")
                try:
                    rows = [row_mapper(obs, now) for obs in observations]
                    conn.executemany(insert_sql, rows)
                    if extra_write_fn:
                        extra_write_fn(conn, observations, now, last_date)
                    cls._record_sync_state(conn, slug, last_date, len(observations), now)
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            else:
                rows = [row_mapper(obs, now) for obs in observations]
                conn.executemany(insert_sql, rows)
                if extra_write_fn:
                    extra_write_fn(conn, observations, now, last_date)
                cls._record_sync_state(conn, slug, last_date, len(observations), now)
                conn.commit()
        finally:
            conn.close()

        # [1.0.0.11 → 1.0.0.12] THE SNAPSHOT SAVE — the successful
        # LIVE parse's own HTML + last_date ride the last-good cache
        # (the NEXT WAF episode answers the honest degraded verdict
        # instead of hard-failing; the meta sidecar carries the
        # ref_date THIS run computed — the aging disclosure's source).
        # The degraded path above RETURNS EARLY now (nothing re-writes
        # from a snapshot), so every reach of this line is a live
        # page's own success.
        if slug:
            _save_snapshot(slug, html, last_date)

        label = f"[ddm.{cls.SOURCE_NAME}]"
        cls._progress(
            f"{label} sync_all: {len(rows)} observations synced"
            + (f" (last_date={last_date})" if last_date else "")
        )

        result: dict = {
            "status": "ok",
            "rows": len(rows),
            "synced_at": now,
        }
        if result_extras:
            result.update(result_extras(observations, last_date, now))
        return result

    # ────────────────────────────────────────────────────────────────────
    # Multi-page sync (inflation, juros, poupanca)
    # ────────────────────────────────────────────────────────────────────

    @classmethod
    def sync_multi_page(
        cls,
        *,
        catalog: dict,
        fetch_fn: Callable[[str, bool], dict],
        parse_pipeline_fn: Callable[[str], list[dict]],
        connect_fn: Callable[..., Any],
        ensure_schema_fn: Callable[[Any], None],
        insert_sql: str,
        row_mapper: Callable[[dict, str, str], tuple],
        compute_last_date: Callable[[list[dict]], str] | None = None,
        max_workers: int = 3,
        force: bool = False,
    ) -> dict:
        """Multi-page sync: TPE over catalog slugs, sequential DB writes.

        Args:
            catalog:           dict[slug, metadata_tuple] (e.g. INDEX_CATALOG).
            fetch_fn:          callable(slug, force) -> page dict.
            parse_pipeline_fn: callable(html) -> list[observation dicts].
                               For inflation: parse_historical_table.
                               For juros/poupanca: parse_matrix_only +
                                   flatten_matrix_to_observations (combined
                                   into a single callable by the caller).
            connect_fn:        callable(read_only=False) -> sqlite3.Connection.
            ensure_schema_fn:  callable(conn) -> None.
            insert_sql:        the INSERT OR REPLACE INTO ... SQL.
            row_mapper:        callable(observation_dict, slug, now_iso) -> tuple.
            compute_last_date: callable(observations) -> str. If None, defaults
                               to max(o.get("ref_date", "")) which is the
                               most common pattern (inflation/juros/poupanca).
            max_workers:       TPE max_workers (default 3).
            force:             passed to fetch_fn.

        Returns:
            {"status": "ok"|"partial", "indices_synced": <int>,
             "indices_failed": <int>, "rows_total": <int>,
             "results": {slug: sync_result, ...}, "synced_at": <iso>}
        """
        slugs = list(catalog.keys())
        now = cls._now()

        index_synced = 0
        index_failed = 0
        rows_total = 0
        per_index: dict[str, dict] = {}

        # Concurrent fetch + parse, then sequential DB writes (single connection).
        fetch_results: dict[str, list[dict]] = {}
        # [1.0.0.39] the per-slug HTML rides along — a zero-parse
        # slug's page is the EVIDENCE the dump writes (the old loop
        # threw it away with the parse).
        page_html: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_slug = {
                executor.submit(fetch_fn, slug, force): slug
                for slug in slugs
            }
            for future in as_completed(future_to_slug):
                slug = future_to_slug[future]
                try:
                    page = future.result()
                except Exception as e:
                    fetch_results[slug] = []
                    per_index[slug] = {"status": "error", "slug": slug,
                                       "error": str(e)}
                    index_failed += 1
                    # [1.0.0.38] THE PER-SLUG FETCH ERROR IS LOGGED (the
                    # user's own machine: ddm-inflation answered "0/3
                    # indices (3 failed)" with NO reason anywhere — the
                    # three per-slug errors sat silent in per_index while
                    # the wrapper printed a bare "engine error: ?").
                    cls._progress(
                        f"[ddm.{cls.SOURCE_NAME}] {slug}: FALHOU na "
                        f"busca — {str(e)[:160]}")
                    continue
                if page.get("status") != "ok":
                    fetch_results[slug] = []
                    per_index[slug] = page
                    index_failed += 1
                    cls._progress(
                        f"[ddm.{cls.SOURCE_NAME}] {slug}: FALHOU na "
                        f"busca — {str(page.get('error', '?'))[:160]}")
                    continue
                page_html[slug] = page.get("html", "")
                fetch_results[slug] = parse_pipeline_fn(page_html[slug])

        conn = connect_fn(read_only=False)
        ensure_schema_fn(conn)
        try:
            for slug, observations in fetch_results.items():
                if slug in per_index and per_index[slug].get("status") == "error":
                    # the fetch itself errored (recorded above) — skip.
                    continue
                if not observations:
                    # [1.0.0.9] deepseek P2-1 — THE ZERO-PARSE HONESTY, at
                    # the multi-page family too: a page that FETCHED ok
                    # but parsed to ZERO observations is a FAILURE (the
                    # same verdict sync_single_page answers since
                    # 1.0.0.8 — layout change, WAF challenge, an empty
                    # server day). The old comment ("Already errored
                    # above; skip.") was wrong about why this branch
                    # fires — a fetch error lands in per_index ABOVE, so
                    # a slug reaching HERE unerrored with zero rows is a
                    # successful fetch whose parser found nothing. The
                    # slug used to vanish silently: no entry, no
                    # sync_state, no error — the outer "ok" while the
                    # source stayed empty forever (the user's fresh-
                    # install report: focus.db "tabela principal vazia"
                    # while the DDM sync showed green). Now the honest
                    # error entry + index_failed counts it.
                    #
                    # [1.0.0.39] + THE EVIDENCE DUMP + THE POISON ROW:
                    # the failed page lands under <data_root>/ddm_dumps/
                    # (slug-stamped, pruned), and the slug's sync_state
                    # row is POISONED — synced_at="" so freshness reads
                    # stale IMMEDIATELY (the last success's stamp used to
                    # keep the card green until the stale-hours window
                    # expired while every hourly sync answered this same
                    # error), last_date/row_count preserved (the
                    # table's data did not change — only the check-in
                    # failed).
                    dump_path = _zero_parse_evidence(
                        slug, page_html.get(slug, ""),
                        f"zero-parse ({cls.SOURCE_NAME}): "
                        f"{len(page_html.get(slug) or '')} chars")
                    poisoned = _poison_sync_state(conn, slug)
                    # [1.0.0.40] PER-SLUG COMMIT (deepseek P2-4): the
                    # poison row is durable the moment it lands — the
                    # old loop held ONE transaction for every slug, so
                    # a LATER slug's write failure rolled the earlier
                    # poison back and the dead slug kept its stale-
                    # looking-fresh stamp (the "freshness reads stale
                    # immediately" contract was order-dependent at
                    # the crash level too, not only at the read level —
                    # z.ai's P2-3 fixed the read half; this is the
                    # write half).
                    conn.commit()
                    per_index[slug] = {
                        "status": "error", "slug": slug,
                        "error": ("A página foi baixada porém o parser "
                                  "respondeu 0 observações (layout mudou? "
                                  "bloqueio?) — nada gravado; o sync_state "
                                  "carimba vazio (a fonte lê desatualizada "
                                  "AGORA)." if poisoned else
                                  "A página foi baixada porém o parser "
                                  "respondeu 0 observações — nada gravado, "
                                  "e o carimbo vazio FALHOU (a frescura "
                                  "lê o último carimbo)."),
                        "dump": dump_path,
                    }
                    index_failed += 1
                    continue
                rows = [row_mapper(obs, slug, now) for obs in observations]
                conn.executemany(insert_sql, rows)

                if compute_last_date:
                    last_date = compute_last_date(observations) or ""
                else:
                    # Default: max(ref_date) -- the inflation/juros/poupanca pattern.
                    last_date = ""
                    if observations:
                        last_date = max(
                            (o.get("ref_date") or "") for o in observations
                        )

                cls._record_sync_state(
                    conn, slug, last_date, len(observations), now,
                )
                # [1.0.0.40] per-slug commit on the SUCCESS path too —
                # each slug's outcome is its own transaction (an
                # exception in slug N+1 must never unwind slug N's
                # committed rows/stamp).
                conn.commit()
                index_synced += 1
                rows_total += len(rows)
                per_index[slug] = {"status": "ok", "slug": slug,
                                   "rows": len(rows), "synced_at": now}
            conn.commit()
        finally:
            conn.close()

        # [1.0.0.9] THE THREE-WAY OUTER VERDICT (the dividends style):
        # all indices failed → error (an all-zero-parse run never wears
        # the "ok/partial" face); some failed → partial; none → ok.
        # [1.0.0.38] AN ERROR/PARTIAL VERDICT CARRIES ITS OWN "error"
        # KEY (the skills' sync_guard reads result.get("error", "?") —
        # a multi-page failure answered "engine error: ?" on the
        # user's machine because the reason lived only inside
        # results[slug].error; the top-level summary names the first
        # failures now, capped, so the WebUI box and the syslog line
        # say WHY, not just FALHOU).
        n_slugs = len(slugs)
        if index_failed == 0:
            status = "ok"
        elif index_failed >= n_slugs:
            status = "error"
        else:
            status = "partial"
        label = f"[ddm.{cls.SOURCE_NAME}]"
        cls._progress(
            f"{label} sync_all: {index_synced}/{len(slugs)} indices, "
            f"{rows_total} total rows ({index_failed} failed)"
        )
        out: dict = {
            "status":         status,
            "indices_synced": index_synced,
            "indices_failed": index_failed,
            "rows_total":     rows_total,
            "results":        per_index,
            "synced_at":      now,
        }
        if index_failed:
            _bits = [
                f"{s}: {str((r or {}).get('error', '?'))[:120]}"
                for s, r in sorted(per_index.items())
                if (r or {}).get("status") == "error"][:3]
            out["error"] = (
                f"{index_failed}/{n_slugs} índices falharam — "
                + " · ".join(_bits)
                + (" · …" if index_failed > 3 else ""))
        return out

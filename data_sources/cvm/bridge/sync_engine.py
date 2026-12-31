"""data_sources/cvm/bridge/sync_engine.py -- Build bridge.db entries per ticker.

THE SYNC FLOW (per the user's design: "check if already fetched, if not run
it, then update bridge.db")

For each ticker:
  1. Check bridge.db -- if ticker already mapped AND not force -> skip
  2. Ensure dividends data exists -- call b3.dividends.sync (which checks its
     own sync_state and fetches from the API only if needed)
  3. Read code_cvm from dividends.company_info (the ticker -> cd_cvm link)
  4. If no code_cvm -> log 'no_cvm', store partial row (ticker only), continue
  5. CAD lookup by cd_cvm -> CNPJ + official names + status + sector
  6. If CAD miss -> log 'no_cad', store ticker + cd_cvm (cnpj empty), continue
  7. UPSERT bridge.db ticker_map with the full identity record
  8. Log 'linked' to sync_log

DESIGN NOTES
------------
- The bridge REUSES b3.dividends.sync_engine.sync for the API call. It does
  NOT duplicate the HTTP fetch logic. The dividends sync already caches via
  sync_state, so re-syncing the same ticker is a no-op (returns 'skipped').
- The bridge REUSES cvm.cad.query_engine.lookup for the cd_cvm -> CNPJ join.
  No new CAD parsing logic.
- If cad.db doesn't exist or is empty, the bridge still stores ticker + cd_cvm.
  The resolver (_bridge.py) can fall back to cd_cvm for DFP/ITR queries
  (empresas.cd_cvm column) even without CNPJ.
- force=True re-fetches dividends AND re-joins CAD (useful after a CAD refresh).

NO INSTRUMENTS DEPENDENCY
-------------------------
This engine never reads instruments.db. Tickers are provided explicitly by the
caller. If you want to bridge all tickers from a partial instruments sync, pass
them as a list: params='{"tickers":["PETR4","VALE3",...]}'.
"""

from __future__ import annotations

import sys
from datetime import datetime
from typing import Any

from data_sources.cvm._db import cnpj_digits
from data_sources.cvm.bridge.catalog import connect, ensure_schema
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]


def _progress(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _now() -> str:
    return datetime.now().isoformat()


# ── Public entry point ───────────────────────────────────────────────────────

def sync(
    ticker: str = "",
    tickers: list[str] | None = None,
    force: bool = False,
    trace_id: str = "",
    light: bool = False,
    ttl_hours: float | None = None,
) -> dict:
    """Sync one or more tickers into the bridge.

    Args:
        ticker: Single ticker (e.g., "PETR4"). Ignored if `tickers` is given.
        tickers: List of tickers. Takes precedence over `ticker`.
        force: Re-fetch dividends AND re-join CAD even if already bridged.
        trace_id: Tracer ID (forwarded to dividends sync).
        light: [1.0.0.28] THE READ-PATH BUDGET (the financeiro hang's
            network half): skip the ISIN full-ZIP DOWNLOAD — a fresh
            or stale cached index still answers, no cache reads as a
            miss. The explicit Sincronização routes (the default,
            light=False) keep the full 120s ZIP path.
        ttl_hours: [1.0.0.32] z.ai's P3-4 — the PER-TICKER door's
            freshness window (default 24h; the WebUI bulk passes the
            user's sync.stale_hours). Validated by _ttl_seconds.

    Returns:
        For a single ticker: the per-ticker result dict.
        For multiple tickers: {"status": "ok", "results": {ticker: result, ...}, ...}
    """
    # Normalize to a list of uppercased tickers
    if tickers:
        targets = [t.strip().upper() for t in tickers if t and t.strip()]
    elif ticker:
        targets = [ticker.strip().upper()]
    else:
        return {"status": "error",
                "error": "Provide ticker (single) or tickers (list)."}

    if not targets:
        return {"status": "error", "error": "No valid tickers provided."}

    # Single ticker -- return the per-ticker result directly
    if len(targets) == 1:
        return _sync_one(targets[0], force=force, trace_id=trace_id,
                         light=light, ttl_hours=ttl_hours)

    # Multiple tickers -- aggregate
    results: dict[str, dict] = {}
    linked = skipped = errors = 0
    for tkr in targets:
        r = _sync_one(tkr, force=force, trace_id=trace_id, light=light,
                      ttl_hours=ttl_hours)
        results[tkr] = r
        st = r.get("status")
        if st == "ok":
            linked += 1
        elif st == "skipped":
            skipped += 1
        else:
            errors += 1

    return {
        "status": "ok",
        "total": len(targets),
        "linked": linked,
        "skipped": skipped,
        "errors": errors,
        "results": results,
    }


# ── Bulk sync (WebUI painel) [v1.5 fix1] ────────────────────────────────────

def _acoes_tickers() -> list[str]:
    """Seed list: every B3 tradable ticker from acoes.db (~380 rows).

    Used ONLY when ticker_map is empty (fresh install) so the painel
    button bootstraps the whole bridge instead of no-op'ing.
    """
    try:
        import sqlite3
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


def _bulk_targets() -> tuple[list[str], bool]:
    """Tickers for the bulk sync: everything already in ticker_map,
    seeded from acoes.db when the map is empty.

    [1.0.0.31] openai's P2-3 — THE UNION READ: the old cut froze the
    universe at the first seed (``ticker_map or acoes.db``), so a
    ticker that appeared in acoes.db AFTER the bridge populated was
    never picked up by a bulk pass — linked only if someone asked for
    it by name. The walk now carries the UNION: the map's rows plus
    the acoes rows the map doesn't know yet (the new ones are stale
    by definition — no map row — so the freshness filter walks them
    on THIS pass, not someday).

    Returns (targets, seeded_from_acoes).
    """
    targets: list[str] = []
    try:
        conn = connect(read_only=True)
        rows = conn.execute(
            "SELECT ticker FROM ticker_map ORDER BY ticker"
        ).fetchall()
        conn.close()
        targets = [r["ticker"] for r in rows if r["ticker"]]
    except Exception:
        targets = []
    if targets:
        _known = set(targets)
        _new = [t for t in _acoes_tickers() if t not in _known]
        if _new:
            _progress(f"[bridge] sync_all: {len(_new)} tickers novos "
                      "no acoes.db entram na passada (a união do "
                      "openai P2-3)")
        return targets + _new, False
    return _acoes_tickers(), True


def sync_all(
    force: bool = False,
    trace_id: str = "",
    on_progress=None,
    ttl_hours: float | None = None,
) -> dict:
    """[v1.5 fix1] Re-link the bridged tickers (WebUI painel entry
    point).

    [1.0.0.30] THE INCREMENTAL WALK (the user's ask: "everything
    wasn't updated from one day to the other — isn't there a way to
    fetch just what changed, instead of syncing all one by one
    every time?"): the old walk re-linked ALL ~819 tickers with
    force=True on EVERY stale pass — each tickers' dividends ensure
    re-fetched ([b3_div] Fetching …×819, ~1/s ≈ a 14-minute pass),
    the whole run churning every db's WAL for nothing the data
    already carried. The b3_dividends engine's own 1.0.0.10
    incremental contract rides here now:

      · A ticker is FRESH when its ticker_map row's synced_at is
        younger than the TTL (24h by default — the links themselves
        move on CAD/FCA republishes, a daily cadence at most; the
        WebUI's bulk entry passes the sync.stale_hours SETTING so a
        user who tightens the Limite de desatualização tightens the
        link cadence too — openai's P2-4: the old fixed 24h made a
        6h setting a no-op pass every 6 hours). Fresh tickers SKIP
        — no relink, no dividends ensure, no log row.
      · force=True (the manual full door) walks everything as ever.
      · The dividends ensure rides force=False ALWAYS in the bulk
        walk: b3.dividends' own per-root cache decides what actually
        needs a fetch (the [b3_div] Fetching spam was the
        force=True re-fetch, the pass's real cost).
      · The __bulk_run__ MARKER row stamps the pass itself — the
        source-level freshness (the Sincronização row) answers the
        PASS, not the last per-ticker log row, so a no-op pass is
        honestly fresh and a partial pass stays stale (the STRICT
        MAJORITY gate — see the ok rule below).

    [1.0.0.31] THE OK GATE IS A REAL MAJORITY NOW (openai's P2-1 ·
    z.ai's P3-1): the 1.0.0.30 rule ``errors < len(walked)`` stamped
    the pass fresh with ONE healthy answer out of 819 — the marker
    meant "not everything failed", not "the majority succeeded".
    The rule is now ``errors * 2 < walked`` (a strict majority of
    non-errored links; no_cad/no_cvm-free WARNINGS count as healthy —
    a degraded-but-landed link is data). The z.ai review's own note:
    b3_dividends retired the majority in 1.0.0.17 for the ISSUER
    walk (73-degraded-issuers is a normal day there); the bridge's
    errors are exceptions and hard no_cvm misses — never a normal
    day — so the strict majority is the honest gate HERE, and the
    marker's detail row now carries the counts (linked · errors ·
    skipped_fresh · total) so a human sees WHY a pass stamped what
    it stamped.

    Returns {"status": "ok"|"error", "total", "linked", "errors",
             "skipped_fresh", ...}.
    """
    targets, seeded = _bulk_targets()
    _ttl_s = _ttl_seconds(ttl_hours)

    if not targets:
        _write_bulk_marker(_now(), ok=True)
        return {
            "status": "ok", "total": 0, "linked": 0, "skipped": 0,
            "skipped_fresh": 0, "errors": 0,
            "detail": "nenhum ticker para sincronizar (bridge vazio e "
                      "acoes.db ausente)",
        }

    walked = targets
    skipped_fresh = 0
    if not force:
        fresh = _fresh_tickers(targets, ttl_s=_ttl_s)
        walked = [t for t in targets if t not in fresh]
        skipped_fresh = len(targets) - len(walked)
        if skipped_fresh:
            _progress(f"[bridge] sync_all: {skipped_fresh}/{len(targets)}"
                      " tickers fresh (<{:.0f}h) — walking only what "
                      "changed".format(_ttl_s / 3600.0))

    linked = errors = 0
    _progress(f"[bridge] sync_all: {len(walked)}/{len(targets)} tickers"
              f"{' (seeded from acoes.db)' if seeded else ''}...")

    for i, tkr in enumerate(walked, 1):
        # force=True inside the walk — the FILTER decided who walks,
        # and a chosen ticker's map row needs the overwrite; the
        # dividends ensure rides incremental (ensure_force=False).
        r = _sync_one(tkr, force=True, trace_id=trace_id,
                      ensure_force=False)
        st = r.get("status")
        if st == "ok":
            linked += 1
        elif st == "skipped":
            pass  # counted below via skipped tally for parity with sync()
        else:
            errors += 1
        if on_progress is not None:
            try:
                on_progress({"ticker": tkr, "status": st, "done": i,
                             "total": len(walked)})
            except Exception:
                pass

    skipped = len(walked) - linked - errors
    _progress(f"[bridge] sync_all done: {linked} linked, "
              f"{errors} errors, {skipped_fresh} skipped fresh")
    # [1.0.0.51] THE CAD-AVAILABLE GATE (openai's P2 on the 50
    # reviews): the strict majority counts no_cad WARNINGS as
    # healthy — the right verdict for a PRESENT cad with genuine
    # per-ticker misses, the wrong one for a MISSING/EMPTY cad.db
    # (the cross-chain race: every link answers no_cad, the
    # majority gate passes, the marker stamps the source fresh
    # and the stale-only scheduler skips the retry). A pass whose
    # cad source was not available does NOT stamp fresh, whatever
    # the counts say — the detail names the reason.
    cad_available = _cad_source_available()
    ok = cad_available and (not walked or errors * 2 < len(walked))
    _detail = (f"walked={len(walked)} linked={linked} "
               f"errors={errors} skipped_fresh={skipped_fresh} "
               f"total={len(targets)}"
               + ("" if cad_available
                  else " · cad.db ausente/vazio — links incompletos, "
                       "sem stamp"))
    if not cad_available:
        _progress("[bridge] sync_all: cad.db ausente/vazio — a pass NAO "
                  "marca como atualizada (os links ficam para o "
                  "proximo pass; sincronize o cad)")
    _write_bulk_marker(_now(), ok=ok, detail=_detail)
    return {
        "status": "ok" if ok else "error",
        "total": len(targets),
        "walked": len(walked),
        "linked": linked,
        "skipped": skipped,
        "skipped_fresh": skipped_fresh,
        "errors": errors,
        "seeded": seeded,
        "ok": ok,
        "detail": _detail,
    }


# [1.0.0.30] THE INCREMENTAL CONTRACT'S TWO HELPERS — the per-ticker
# freshness set (ONE read for the whole universe; a ticker without a
# row is stale by definition) and the pass-level marker row the
# source freshness reads (the Sincronização page's "bridge" row must
# answer the PASS, never the last per-ticker log row).
_TICKER_TTL_S = 24 * 3600.0
_BULK_MARKER = "__bulk_run__"


def _ttl_seconds(ttl_hours: float | None) -> float:
    """[1.0.0.31] The per-ticker TTL in seconds — openai's P2-4: the
    bulk cadence follows the CALLER's setting (the WebUI hands the
    sync.stale_hours value down), defaulting to the 24h contract.
    Nonsense values (non-numeric, <30min, >30 days) fall back to 24h
    — a tight loop of full walks is never what a typo asked for."""
    try:
        h = float(ttl_hours)
    except (TypeError, ValueError):
        h = 24.0
    if not (0.5 <= h <= 720.0):
        h = 24.0
    return h * 3600.0


def _stamp_fresh(stamp, ttl_s: float = _TICKER_TTL_S) -> bool:
    """[1.0.0.31] One stamp verdict, shared by the bulk filter and the
    per-ticker skip (openai's P2-2 — the two paths used to disagree:
    the bulk read the age, the single-ticker door read only "row
    exists"). A malformed/empty stamp reads STALE (the safe side);
    a FUTURE stamp reads STALE too — a clock-skewed write is never
    "fresh for 25 hours" (openai's P2-4 tail: the old ``age < TTL``
    counted negative ages as fresh)."""
    import datetime as _dt
    try:
        ts = _dt.datetime.fromisoformat(str(stamp or ""))
    except (ValueError, TypeError):
        return False
    if ts.tzinfo is not None:
        ts = ts.astimezone().replace(tzinfo=None)
    age = (_dt.datetime.now() - ts).total_seconds()
    return 0.0 <= age < ttl_s


def _fresh_tickers(targets: list[str],
                    ttl_s: float = _TICKER_TTL_S) -> set[str]:
    """The targets whose ticker_map.synced_at is younger than the TTL.

    ONE query for the whole universe; a parse that fails reads as
    STALE (a malformed stamp re-walks — the safe side of the fence).
    [1.0.0.31] the age verdict is _stamp_fresh's (a FUTURE stamp is
    stale now, never fresh-for-longer-than-the-skew).
    """
    out: set[str] = set()
    if not targets:
        return out
    try:
        conn = connect(read_only=True)
        try:
            rows = conn.execute(
                "SELECT ticker, synced_at FROM ticker_map "
                "WHERE ticker IN (%s)"
                % ",".join("?" * len(targets)), targets).fetchall()
        finally:
            conn.close()
        for r in rows:
            if _stamp_fresh(r["synced_at"], ttl_s):
                out.add(str(r["ticker"]))
    except Exception:
        return set()
    return out


def _write_bulk_marker(now: str, ok: bool = True,
                       detail: str = "") -> None:
    """[1.0.0.30] The bridge's own __bulk_run__ marker — the mirror of
    b3_dividends' 1.0.0.10→16 marker: the freshness probe (skills/
    _freshness.py) prefers the NEWEST marker row, so an all-fresh no-op
    pass (no per-ticker log rows at all) still stamps the source FRESH,
    while a failed majority writes the EMPTY stamp (stale — the next
    pass retries). See _freshness.py's bridge arm. [1.0.0.31] the
    detail column carries the pass's own counts (openai's P2-1: the
    marker says WHY, not just when)."""
    try:
        conn = connect(read_only=False)
        ensure_schema(conn)
        try:
            conn.execute(
                "INSERT INTO sync_log (synced_at, ticker, action, "
                "cd_cvm, cnpj, detail) VALUES (?, ?, 'bulk', '', '', ?)",
                ((now if ok else ""), _BULK_MARKER,
                 (detail or "the pass's own stamp (ok-gated)")),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


# ── Per-ticker sync ──────────────────────────────────────────────────────────

def _sync_one(ticker: str, force: bool, trace_id: str,
              light: bool = False,
              ensure_force: bool | None = None,
              ttl_hours: float | None = None) -> dict:
    """Sync a single ticker: check bridge -> ensure dividends -> CAD join -> upsert.

    [1.0.0.30] ``ensure_force`` decouples the dividends ensure's own
    force from the relink's: the bulk walk relinks with force=True (a
    CHOSEN ticker's map row needs the overwrite) but ensures
    dividends INCREMENTALLY (b3.dividends' per-root cache decides —
    the old force=True ride re-fetched every root on every pass, the
    14-minute [b3_div] Fetching storm). Default None = follow
    ``force`` (the single-ticker door's contract, unchanged).
    [1.0.0.32] z.ai's P3-4 — ``ttl_hours`` rides the PER-TICKER door
    too: the door used the fixed 24h default, so the skills path
    (force=False) answered "skipped" for an 8h-old link while the
    user's sync.stale_hours said 6h — the two doors disagreed on
    cadence. An explicit ttl follows the caller's setting (validated
    by _ttl_seconds); the default stays the 24h contract."""
    _ensure_force = force if ensure_force is None else ensure_force
    _door_ttl_s = (_ttl_seconds(ttl_hours) if ttl_hours is not None
                   else _TICKER_TTL_S)
    now = _now()

    # 1. Check bridge.db -- skip if already mapped (unless force)
    try:
        conn = connect(read_only=False)
        ensure_schema(conn)
    except Exception as e:
        return {"status": "error", "ticker": ticker,
                "error": f"bridge.db open failed: {e}", "step": "open"}

    try:
        if not force:
            existing = conn.execute(
                "SELECT * FROM ticker_map WHERE ticker=?", (ticker,),
            ).fetchone()
            # [1.0.0.31] openai's P2-2 — AGE-AWARE, not EXISTS-aware:
            # the old cut skipped any ticker with a row, whatever its
            # age, so the skills path (sync_guard rides force=False)
            # asking "ensure bridge freshness" on a years-old link
            # was answered "skipped". The bulk filter's own rule
            # (``_stamp_fresh``) decides here too — a fresh row skips,
            # an old/malformed/unstamped row RE-WALKS.
            # [1.0.0.32] the door's TTL follows the caller's setting
            # (ttl_hours) — see the docstring's P3-4 note.
            if existing and _stamp_fresh(existing["synced_at"],
                                         ttl_s=_door_ttl_s):
                return {
                    "status": "skipped",
                    "ticker": ticker,
                    "reason": (f"link fresh (<{_door_ttl_s / 3600.0:.0f}h) "
                               f"— already in bridge"),
                    "cd_cvm": existing["cd_cvm"],
                    "cnpj": existing["cnpj"],
                }

        # [1.0.0.48] THE LIGHT DOOR'S QUIET SKIP (the user's own report:
        # "just from start it tries to get dividends for RAPP4, no idea
        # why" — the boot's portfolio-metadata backfill resolves every
        # held ticker through THIS door, and a genuinely unresolvable
        # code re-fetched its dividends on EVERY boot: the no_cvm
        # verdict never stamped the map row fresh). A ticker whose
        # newest sync_log row is a no_cvm verdict from the last 24h
        # answers the honest skip on the READ-PATH door only — the
        # explicit Sincronizar and the bulk walk (light=False) keep
        # their retries, and a day later the read path asks once more
        # (a code the sibling pass just learned to resolve — the 47
        # TypeError fix — lands on exactly that retry).
        if light and not force:
            try:
                log_row = conn.execute(
                    "SELECT synced_at, action FROM sync_log "
                    "WHERE ticker = ? "
                    "ORDER BY synced_at DESC, rowid DESC LIMIT 1",
                    (ticker,),
                ).fetchone()
                if (log_row
                        and str(log_row["action"] or "") == "no_cvm"
                        and _stamp_fresh(log_row["synced_at"],
                                         ttl_s=24 * 3600.0)):
                    return {
                        "status": "skipped", "ticker": ticker,
                        "reason": ("veredicto no_cvm recente (<24h) — a "
                                   "porta leitura não refaz o fetch; o "
                                   "sync explícito refaz"),
                    }
            except Exception:
                pass    # the gate is best-effort — the walk continues

        # [v1.3] 1b. Try FCA first (local, no network) — PRIMARY source
        fca_result = _try_fca_resolution(ticker)
        if fca_result.get("cnpj"):
            cnpj = fca_result["cnpj"]
            cd_cvm = fca_result.get("cd_cvm", "")
            # Try CAD for names + sector (using FCA-resolved CNPJ)
            # [1.0.0.32] z.ai's P1-1 — the CAD lookup RAISES on a
            # transient failure now (a concurrent CAD sync's write
            # window): the FCA link is real, but the walk answers the
            # honest ERROR (never stamps, never wipes — the row only
            # materializes when absent, stale by definition) so the
            # majority gate keeps the source retryable.
            try:
                cad_row = _cad_lookup_by_cnpj(cnpj)
            except Exception as _cad_err:
                _row_exists = conn.execute(
                    "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
                ).fetchone()
                if not _row_exists:
                    _upsert(conn, ticker, issuing=ticker[:4],
                            cd_cvm=cd_cvm, trading_name="", cnpj=cnpj,
                            denom_social=fca_result.get(
                                "nome_empresarial", ""),
                            denom_comerc="", sit="",
                            setor_ativ=fca_result.get(
                                "setor_atividade", ""),
                            tp_merc="", now="")
                _log(conn, now, ticker, "no_cad_error", cd_cvm, cnpj,
                     f"cad lookup (fca path) raised: {_cad_err}")
                conn.commit()
                _progress(f"[bridge] {ticker}: FCA resolved but CAD read "
                          f"FAILED ({_cad_err}) — row preserved, retried")
                return {
                    "status": "error", "ticker": ticker,
                    "cd_cvm": cd_cvm, "cnpj": cnpj, "source": "fca",
                    "error": f"cad lookup failed: {_cad_err}",
                    "step": "cad",
                }
            if cad_row:
                _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm or cad_row.get("CD_CVM",""),
                        trading_name="", cnpj=cnpj,
                        denom_social=cad_row.get("DENOM_SOCIAL", ""),
                        denom_comerc=cad_row.get("DENOM_COMERC", ""),
                        sit=cad_row.get("SIT", ""),
                        setor_ativ=cad_row.get("SETOR_ATIV", ""),
                        tp_merc=cad_row.get("TP_MERC", ""), now=now)
            else:
                # FCA has CNPJ but a GENUINE CAD miss — store what FCA
                # resolved, but never DOWNGRADE: a row that already
                # carries CAD's richer names keeps them untouched (the
                # old upsert overwrote a linked row's DENOM fields with
                # FCA's sparser ones on every re-walk).
                _existing = conn.execute(
                    "SELECT denom_social FROM ticker_map WHERE ticker=?",
                    (ticker,),
                ).fetchone()
                if not (_existing and (_existing["denom_social"] or "")):
                    _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm,
                            trading_name="", cnpj=cnpj,
                            denom_social=fca_result.get("nome_empresarial", ""),
                            denom_comerc="", sit="",
                            setor_ativ=fca_result.get("setor_atividade", ""),
                            tp_merc="", now=now)
            _log(conn, now, ticker, "linked_fca", cd_cvm, cnpj,
                 f"via FCA (local, no network)")
            conn.commit()
            _progress(f"[bridge] {ticker}: FCA resolved cnpj={cnpj} cd_cvm={cd_cvm}")
            # [v1.28.6] The FCA fast-path used to return BEFORE the
            # dividends step — so a ticker resolved locally never got
            # its cash_dividends rows (the Proventos tab showed "Nenhum
            # provento encontrado" for companies like B3SA3 whose data
            # was otherwise all there). Ensure dividends on this path
            # too — b3.dividends.sync checks its own sync_state cache,
            # so this is a no-op when the rows already exist.
            try:
                _ensure_dividends(ticker, force=_ensure_force,
                                  trace_id=trace_id)
            except Exception as e:  # dividends failure never fails the bridge
                _progress(f"[bridge] {ticker}: dividends ensure failed: {e}")
            return {
                "status": "ok", "ticker": ticker, "cd_cvm": cd_cvm,
                "cnpj": cnpj, "source": "fca",
                "denom_social": fca_result.get("nome_empresarial", ""),
                "trading_name": "",
                "sit": cad_row.get("SIT", "") if cad_row else "",
            }

        # 2. Ensure dividends data (sync checks its own cache)
        cd_cvm, trading_name, div_status, div_detail = _ensure_dividends(
            ticker, force=_ensure_force, trace_id=trace_id,
        )

        # 3. No codeCVM -> try ISIN fallback (dividends DB isin -> ISIN ZIP -> CNPJ -> CAD)
        # [1.0.0.28] light=True (the READ-path auto-sync) skips the ZIP
        # download — a cached index answers, no cache reads as a miss
        if not cd_cvm:
            _progress(f"[bridge] {ticker}: no codeCVM from dividends, trying ISIN fallback...")
            fallback = _try_isin_fallback(ticker, trace_id=trace_id,
                                          light=light)
            if fallback.get("cnpj"):
                # ISIN got CNPJ -> CAD lookup by cnpj
                cnpj = fallback["cnpj"]
                # [1.0.0.32] z.ai's P1-1 — the lookup RAISES on a
                # transient failure (locked cad.db): never stamps,
                # never wipes (partial only when no row exists,
                # synced_at=""), and the walk reports the honest
                # ERROR so the pass stays retryable.
                try:
                    cad_row = _cad_lookup_by_cnpj(cnpj)
                except Exception as _cad_err:
                    _row_exists = conn.execute(
                        "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
                    ).fetchone()
                    if not _row_exists:
                        _upsert(conn, ticker, issuing=ticker[:4], cd_cvm="",
                                trading_name=trading_name, cnpj=cnpj,
                                denom_social="", denom_comerc="",
                                sit="", setor_ativ="", tp_merc="", now="")
                    _log(conn, now, ticker, "no_cad_error", "", cnpj,
                         f"cad lookup (isin path) raised: {_cad_err}")
                    conn.commit()
                    return {
                        "status": "error", "ticker": ticker,
                        "cnpj": cnpj, "source": "isin_fallback",
                        "error": f"cad lookup failed: {_cad_err}",
                        "step": "cad",
                    }
                if cad_row:
                    cd_cvm = cad_row.get("CD_CVM", "")
                    _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm,
                            trading_name=trading_name, cnpj=cnpj,
                            denom_social=cad_row.get("DENOM_SOCIAL", ""),
                            denom_comerc=cad_row.get("DENOM_COMERC", ""),
                            sit=cad_row.get("SIT", ""),
                            setor_ativ=cad_row.get("SETOR_ATIV", ""),
                            tp_merc=cad_row.get("TP_MERC", ""), now=now)
                    _log(conn, now, ticker, "linked_isin", cd_cvm, cnpj,
                         f"via ISIN fallback ({fallback.get('via', 'dividends')}): "
                         f"{fallback.get('isin','')}")
                    conn.commit()
                    _progress(f"[bridge] {ticker}: ISIN fallback linked cnpj={cnpj} cd_cvm={cd_cvm}")
                    return {
                        "status": "ok", "ticker": ticker, "cd_cvm": cd_cvm,
                        "cnpj": cnpj, "source": "isin_fallback",
                        "denom_social": cad_row.get("DENOM_SOCIAL", ""),
                        "trading_name": trading_name,
                        "sit": cad_row.get("SIT", ""),
                    }
                # ISIN got CNPJ but a GENUINE CAD miss — the
                # [1.0.0.32] never-stamp/never-wipe rule (z.ai's P1-1
                # fix (b), the no_cvm contract ported): the partial
                # (cnpj preserved) is written only when NO row exists
                # and carries synced_at="" — stale by definition, the
                # next pass that chooses the ticker retries. An
                # existing row keeps its data: the old upsert wiped a
                # linked row's names/sector to cnpj-only on every
                # re-walk and stamped the degradation fresh.
                _row_exists = conn.execute(
                    "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
                ).fetchone()
                if not _row_exists:
                    _upsert(conn, ticker, issuing=ticker[:4], cd_cvm="",
                            trading_name=trading_name, cnpj=cnpj,
                            denom_social="", denom_comerc="",
                            sit="", setor_ativ="", tp_merc="", now="")
                _log(conn, now, ticker, "no_cad", "", cnpj,
                     f"via ISIN fallback, cnpj={cnpj} not in cad.db")
                conn.commit()
                return {
                    "status": "ok", "ticker": ticker, "cd_cvm": "",
                    "cnpj": cnpj, "source": "isin_fallback",
                    "warning": "ISIN resolved CNPJ but CAD miss",
                    "trading_name": trading_name,
                }
            # ISIN fallback also failed -> store partial row, log 'no_cvm'
            # [1.0.0.31] z.ai's P3-2 — THE ERROR TAIL NEVER STAMPS (and
            # never WIPES): the 1.0.0.30 upsert wrote synced_at=now on
            # the no_cvm path and RETURNED status error — a FAILED
            # ticker read fresh for 24h, hiding a transient failure (a
            # locked dividends db) exactly when a retry was the honest
            # answer. Worse: a FORCED relink that hit the error tail
            # overwrote an existing LINKED row with the empty partial
            # (a transient outage wiped the map). The diagnostic
            # partial is written only when no row exists, carries
            # synced_at="" (stale by definition — the next pass that
            # chooses the ticker retries), and an existing row keeps
            # its data untouched.
            _row_exists = conn.execute(
                "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
            ).fetchone()
            if not _row_exists:
                _upsert(conn, ticker, issuing=ticker[:4], cd_cvm="",
                        trading_name=trading_name, cnpj="",
                        denom_social="", denom_comerc="",
                        sit="", setor_ativ="", tp_merc="", now="")
            _log(conn, now, ticker, "no_cvm", "", "",
                 f"{div_detail}; isin_fallback: {fallback.get('detail','')}")
            conn.commit()
            return {
                "status": "error", "ticker": ticker,
                "error": "no codeCVM from dividends and ISIN fallback failed",
                "step": "dividends+isin", "dividends_status": div_status,
                "isin_detail": fallback.get("detail", ""),
            }

        # 4. CAD lookup by cd_cvm
        # [1.0.0.32] z.ai's P1-1 — MISS vs ERROR at the main tail: the
        # lookup RAISES on a transient failure (a concurrent CAD sync's
        # DELETE+INSERT window — "Sincronizar tudo" runs cad and bridge
        # in parallel threads; the old swallow made the error a miss,
        # and this tail then WIPED the linked row's cnpj/names/sector,
        # stamped it fresh for the TTL and reported ok — the
        # degradation locked itself in for 24h).
        try:
            cad_row = _cad_lookup(cd_cvm)
        except Exception as _cad_err:
            # THE ERROR TAIL (the no_cvm contract, ported): never
            # stamps, never wipes — a partial only when no row exists
            # (synced_at="" → the next pass retries), an existing row
            # untouched, and the walk reports the honest ERROR so the
            # majority gate keeps the source stale (a retry is the
            # right answer, not a 24h no-op).
            _row_exists = conn.execute(
                "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
            ).fetchone()
            if not _row_exists:
                _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm,
                        trading_name=trading_name, cnpj="",
                        denom_social="", denom_comerc="",
                        sit="", setor_ativ="", tp_merc="", now="")
            _log(conn, now, ticker, "no_cad_error", cd_cvm, "",
                 f"cad lookup raised: {_cad_err}")
            conn.commit()
            _progress(f"[bridge] {ticker}: cd_cvm={cd_cvm} CAD read FAILED "
                      f"({_cad_err}) — row preserved, retried next pass")
            return {
                "status": "error", "ticker": ticker, "cd_cvm": cd_cvm,
                "error": f"cad lookup failed: {_cad_err}",
                "step": "cad",
            }

        if cad_row is None:
            # CAD miss -- [1.0.0.32] the row-exists + never-stamp rule
            # (z.ai's fix (b)): the diagnostic partial is written only
            # when NO row exists and carries synced_at="" (stale by
            # definition — the next pass that chooses the ticker
            # retries); an existing row keeps its data (the old
            # upsert wiped a linked row to cd_cvm-only on every
            # re-walk).
            _row_exists = conn.execute(
                "SELECT 1 FROM ticker_map WHERE ticker=?", (ticker,),
            ).fetchone()
            if not _row_exists:
                _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm,
                        trading_name=trading_name, cnpj="",
                        denom_social="", denom_comerc="",
                        sit="", setor_ativ="", tp_merc="", now="")
            _log(conn, now, ticker, "no_cad", cd_cvm, "",
                 f"cd_cvm={cd_cvm} not found in cad.db (stale or unregistered)")
            conn.commit()
            _progress(f"[bridge] {ticker}: cd_cvm={cd_cvm} but not in CAD "
                      f"(partial only when new — existing rows preserved)")
            return {
                "status": "ok", "ticker": ticker, "cd_cvm": cd_cvm,
                "cnpj": "", "warning": "cd_cvm not in cad.db (partial bridge entry)",
                "trading_name": trading_name,
            }

        # 5. Full success -- UPSERT with CAD data
        cnpj = cnpj_digits(cad_row.get("CNPJ_CIA", ""))
        _upsert(conn, ticker, issuing=ticker[:4], cd_cvm=cd_cvm,
                trading_name=trading_name, cnpj=cnpj,
                denom_social=cad_row.get("DENOM_SOCIAL", ""),
                denom_comerc=cad_row.get("DENOM_COMERC", ""),
                sit=cad_row.get("SIT", ""),
                setor_ativ=cad_row.get("SETOR_ATIV", ""),
                tp_merc=cad_row.get("TP_MERC", ""), now=now)
        _log(conn, now, ticker, "linked", cd_cvm, cnpj,
             f"{cad_row.get('DENOM_SOCIAL', '')}")
        conn.commit()

        _progress(f"[bridge] {ticker}: cd_cvm={cd_cvm} cnpj={cnpj} linked")
        return {
            "status": "ok", "ticker": ticker, "cd_cvm": cd_cvm,
            "cnpj": cnpj,
            "denom_social": cad_row.get("DENOM_SOCIAL", ""),
            "trading_name": trading_name,
            "sit": cad_row.get("SIT", ""),
        }
    except Exception as e:
        import traceback
        try:
            _log(conn, now, ticker, "error", "", "", f"{type(e).__name__}: {e}")
            conn.commit()
        except Exception:
            pass
        return {"status": "error", "ticker": ticker,
                "error": f"{type(e).__name__}: {e}",
                "traceback": traceback.format_exc()}
    finally:
        conn.close()


# ── Dividends integration ────────────────────────────────────────────────────

def _ensure_dividends(ticker: str, force: bool, trace_id: str):
    """Ensure dividends data exists for ticker; return (code_cvm, trading_name, status, detail).

    Calls b3.dividends.sync (which checks sync_state and fetches only if needed).
    Then reads company_info.code_cvm from dividends.db.
    """
    from data_sources.b3.dividends.sync_engine import sync as sync_dividends
    from data_sources.b3.dividends.query_engine import company_info as div_company_info

    try:
        result = sync_dividends(ticker=ticker, force=force, trace_id=trace_id)
    except Exception as e:
        return "", "", "error", f"dividends sync raised: {e}"

    st = result.get("status")
    if st == "error":
        return "", "", st, f"dividends: {result.get('error', 'unknown')}"

    # 'ok' or 'skipped' -- company_info should exist either way
    try:
        info = div_company_info(ticker=ticker)
    except Exception as e:
        return "", "", "error", f"company_info query raised: {e}"

    if info.get("status") != "ok":
        return "", "", st, f"company_info: {info.get('status', 'unknown')}"

    row = info.get("info", {})
    code_cvm = (row.get("code_cvm") or "").strip()
    trading_name = (row.get("trading_name") or "").strip()
    return code_cvm, trading_name, st, ""


# ── CAD integration ──────────────────────────────────────────────────────────

def _cad_source_available() -> bool:
    """[1.0.0.51] openai's P2 on the 50 reviews — THE CAD-AVAILABLE
    GATE: a bridge pass that linked against a MISSING/EMPTY cad.db
    (the cross-chain race: the listados chain reached bridge while
    the CVM chain was still walking dfp/itr, so cad.db was absent
    or mid-refresh) answered "ok" with no_cad warnings, and the
    source-level __bulk_run__ marker stamped the pass fresh — the
    stale-only scheduler then skipped the very retry the
    row-level synced_at="" design implied. The marker gate refuses
    to stamp a pass whose cad.db is missing or EMPTY (a cad with
    rows is the honest shape — a per-ticker miss is a miss, not
    an outage; the sync.py barrier owns the boot race, this owns
    every other door).
    [1.0.0.60] openai's P2 on the 59 reviews — USABLE records, not
    just any row: the 51 check asked ``SELECT 1 … LIMIT 1`` and a
    single BLANK record (a header-drifted CSV that carried one
    all-empty row) answered cad_available=True while no ticker
    could ever resolve. The gate now demands a row with a REAL
    CD_CVM — the key every lookup rides."""
    try:
        from data_sources.cvm._db import connect_cad
        conn = connect_cad(read_only=True)
        try:
            row = conn.execute(
                "SELECT 1 FROM cia_aberta"
                " WHERE CD_CVM IS NOT NULL AND TRIM(CD_CVM) != ''"
                " LIMIT 1").fetchone()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        return row is not None
    except Exception:
        return False


def _cad_lookup(cd_cvm: str) -> dict | None:
    """Look up a company in cad.db by cd_cvm. Returns the row dict or
    None on a GENUINE miss.

    [1.0.0.32] z.ai's P1-1 — MISS vs ERROR: this used to swallow
    EVERY exception into None, so a locked/busy cad.db (a concurrent
    CAD sync's DELETE+INSERT window — "Sincronizar tudo" runs the
    two sources in parallel) was indistinguishable from "company not
    registered" and the caller's no_cad tail WIPED the linked row's
    cnpj/names/sector + stamped it fresh for the TTL. A missing file
    or a not-found row is still a MISS (None); every OTHER error
    RAISES — the callers take the never-stamp/never-wipe error tail."""
    from data_sources.cvm.cad.query_engine import lookup as cad_lookup

    try:
        result = cad_lookup(cd_cvm=cd_cvm, full=False)
    except FileNotFoundError:
        return None
    # NOT swallowed anymore: OperationalError("database is locked")
    # and every other real failure propagate to the caller's tail.

    if result.get("status") != "ok":
        return None

    company = result.get("company")
    if not company:
        return None
    return company


def _cad_lookup_by_cnpj(cnpj: str) -> dict | None:
    """Look up a company in cad.db by CNPJ. Returns the row dict or
    None on a GENUINE miss.

    Used by the ISIN fallback path (which resolves CNPJ first, then
    needs cd_cvm + names from CAD) and the FCA fast path.
    [1.0.0.32] z.ai's P1-1 — the same miss-vs-error split as
    _cad_lookup: FileNotFoundError/not-found is a MISS (None); every
    other error RAISES so the caller never mistakes a transient
    failure (locked cad.db) for "not registered".
    """
    if not cnpj:
        return None
    from data_sources.cvm.cad.query_engine import lookup as cad_lookup

    try:
        result = cad_lookup(cnpj=cnpj, full=False)
    except FileNotFoundError:
        return None
    # NOT swallowed anymore — see _cad_lookup's note.

    if result.get("status") != "ok":
        return None

    company = result.get("company")
    if not company:
        return None
    return company


# ── FCA resolution [v1.3] ────────────────────────────────────────────────────

def _try_fca_resolution(ticker: str) -> dict:
    """[v1.3] Resolve a ticker via FCA (fca.db) — local, no network.

    FCA's fca_valor_mobiliario maps Codigo_Negociacao (ticker) -> CNPJ.
    fca_geral provides CD_CVM + names + sector.

    Returns:
        {"cnpj": "...", "cd_cvm": "...", "nome_empresarial": "...",
         "setor_atividade": "..."} on success
        {"cnpj": ""} on failure (FCA not synced or ticker not found)
    """
    from data_sources.cvm._db import fca_db_path, cnpj_digits as _cnpj_digits
    fca = fca_db_path()
    if not fca.exists():
        return {"cnpj": ""}

    try:
        import sqlite3
        conn = sqlite3.connect(ro_uri(fca), uri=True)
        conn.row_factory = sqlite3.Row

        # Get CNPJ from fca_valor_mobiliario (latest filing)
        vm_row = conn.execute(
            "SELECT CNPJ_Companhia FROM fca_valor_mobiliario "
            "WHERE UPPER(Codigo_Negociacao) = ? "
            "ORDER BY Data_Referencia DESC LIMIT 1",
            (ticker.strip().upper(),),
        ).fetchone()

        if not vm_row or not vm_row["CNPJ_Companhia"]:
            conn.close()
            return {"cnpj": ""}

        cnpj = _cnpj_digits(vm_row["CNPJ_Companhia"])
        if not cnpj:
            conn.close()
            return {"cnpj": ""}

        # Get CD_CVM + names + sector from fca_geral (latest filing for this CNPJ)
        g_row = conn.execute(
            "SELECT Codigo_CVM, Nome_Empresarial, Setor_Atividade, "
            "Situacao_Emissor FROM fca_geral "
            "WHERE REPLACE(REPLACE(REPLACE(CNPJ_Companhia,'.',''),'/',''),'-','') = ? "
            "ORDER BY Data_Referencia DESC LIMIT 1",
            (cnpj,),
        ).fetchone()

        conn.close()

        return {
            "cnpj": cnpj,
            "cd_cvm": g_row["Codigo_CVM"] if g_row and g_row["Codigo_CVM"] else "",
            "nome_empresarial": g_row["Nome_Empresarial"] if g_row else "",
            "setor_atividade": g_row["Setor_Atividade"] if g_row else "",
            "situacao": g_row["Situacao_Emissor"] if g_row else "",
        }
    except Exception:
        return {"cnpj": ""}


# ── ISIN fallback ────────────────────────────────────────────────────────────

def _try_isin_fallback(ticker: str, trace_id: str = "",
                      light: bool = False) -> dict:
    """ISIN fallback: ticker -> dividends.db isin -> ISIN ZIP -> CNPJ.

    Called when the primary path (dividends API -> codeCVM) fails.
    Uses the ISIN stored in dividends.db.cash_dividends (from a prior dividends
    sync) to look up the CNPJ via the B3 ISIN ZIP index.

    [1.0.0.28] ``light=True`` (the READ-path auto-sync's budget — the
    financeiro hang's network half): the isin index serves from WHATEVER
    cache exists (fresh or stale) and is never DOWNLOADED here — a
    ticker the cache cannot answer stays unresolved until the next
    EXPLICIT bridge sync builds the index (the full ZIP download, up
    to 120s, never belongs inside a page read again).

    Returns:
        {"cnpj": "33000167000101", "isin": "BRPETRACNPR6"} on success
        {"cnpj": "", "detail": "..."} on failure
    """
    # 1. Get ISIN from dividends.db (cash_dividends table) — then the
    #    two [1.0.0.47] additions: cotahist's own ISIN for the paper
    #    (a name that trades but never paid — or the b3 provents API's
    #    coverage hole — still answers), and the SIBLING pass (the
    #    user's RAPP4/RAPPA4 report: "i never even checked RAPPA4 as
    #    well" — a code the provents API does not carry may be a
    #    sibling spelling of one it does; the instruments catalog's
    #    prefix family answers the candidates and each sibling's ISIN
    #    rides the same isin→cnpj index).
    isin = _get_isin_from_dividends(ticker)
    _via = "dividends"
    if not isin:
        isin = _get_isin_from_cotahist(ticker)
        if isin:
            _via = "cotahist"
    if not isin:
        for sib, sib_isin in _sibling_isin_candidates(ticker):
            if sib_isin:
                isin = sib_isin
                _via = f"sibling {sib}"
                _progress(f"[bridge] {ticker}: sem ISIN própria — "
                          f"usando a irmã {sib} ({sib_isin})")
                break
    if not isin:
        return {"cnpj": "",
                "detail": "no ISIN for this ticker (dividends · "
                          "cotahist · siblings)"}

    # 2. Ensure ISIN index is cached (downloads ZIP if stale/missing —
    #    unless the light read-path budget says otherwise)
    from data_sources.cvm.bridge import isin_fetcher
    try:
        sync_result = isin_fetcher.sync(trace_id=trace_id,
                                        download=not light)
    except Exception as e:
        return {"cnpj": "", "isin": isin,
                "detail": f"isin_fetcher.sync raised: {e}"}

    # [1.0.0.28] the light path with NO cached index: an honest miss,
    # never an index error (the download belongs to the explicit sync)
    if sync_result.get("status") == "cache_absent":
        return {"cnpj": "", "isin": isin,
                "detail": sync_result.get("detail", "isin index absent")}

    if sync_result.get("status") == "error":
        return {"cnpj": "", "isin": isin,
                "detail": f"isin index sync: {sync_result.get('error','')}"}

    # 3. Look up ISIN -> CNPJ
    cnpj = isin_fetcher.lookup_isin(isin)
    if not cnpj:
        return {"cnpj": "", "isin": isin,
                "detail": f"ISIN {isin} not found in B3 ISIN index"}

    return {"cnpj": cnpj, "isin": isin, "via": _via}


def _get_isin_from_cotahist(ticker: str) -> str:
    """[1.0.0.47] The ticker's own ISIN straight from cotahist — the
    paper's trading history answers even when the b3 provents API
    never carried it (a non-payer, a coverage hole). Read-only, one
    indexed query, "" on any failure.

    [1.0.0.48] z.ai's F11 — ORDERED: the bare ``DISTINCT … LIMIT 1``
    without an ORDER BY is the exact nondeterministic shape the 47
    round killed one layer over (any class's ISIN resolves the CNPJ
    fine, but the SAME query must answer the SAME isin every ask)."""
    try:
        from data_sources.b3.cotahist.catalog import connect
        conn = connect(read_only=True)
        try:
            row = conn.execute(
                "SELECT DISTINCT isin FROM cotahist "
                "WHERE symbol = ? AND isin IS NOT NULL AND isin != '' "
                "ORDER BY isin LIMIT 1",
                (str(ticker or "").strip().upper(),),
            ).fetchone()
        finally:
            conn.close()
        if row:
            return str(row[0] or "").strip()
    except Exception:
        pass
    return ""


def _sib_root(tk: str) -> tuple[str, str]:
    """[1.0.0.48] deepseek's P3-3 — a B3 symbol's own (root, digits)
    pair: the letters before the first digit are the ISSUER root, the
    tail is the class/emission digits (RAPP4 → ("RAPP", "4");
    RAPPA4 → ("RAPPA", "4"); BOVA11 → ("BOVA", "11"))."""
    import re as _re
    m = _re.match(r"([A-Z]+)([0-9]*)$", str(tk or "").strip().upper())
    if not m:
        return (str(tk or "").strip().upper(), "")
    return (m.group(1), m.group(2) or "")


def _sibling_isin_candidates(ticker: str) -> list[tuple[str, str]]:
    """[1.0.0.47] The sibling-spelling candidates for a ticker the
    provents API does not carry — [(ticker, isin), ...], shortest
    (closest) spelling first, the asked ticker itself excluded.

    THE USER'S REPORT (RAPP4): the bridge's ISIN fallback read ONE
    source (the dividends db) and gave up — but a code like RAPP4 can
    be a sibling spelling of a code the sources DO carry (RAPPA4 —
    same issuing family, different letters). The B3 instruments
    catalog's prefix family (RAPP*) answers the candidates; each
    sibling's ISIN reads cotahist first (the paper's own history),
    dividends second. Capped at 12 — the catalog's prefix family is
    small by construction and the pass is a last resort.

    [1.0.0.48] z.ai's F1 — THE ONE-ARG CONNECT (the shipped pass was
    DEAD CODE): ``data_sources.b3.api.catalog.connect``'s signature
    is ``connect(table_name, read_only)`` — it derives the db path
    itself — but this call handed it the three-arg base shape, every
    ask raised ``connect() got multiple values for argument
    'read_only'``, and the except swallowed it: the RAPP4 fix the 47
    round shipped NEVER RAN on any install. [1.0.0.48] deepseek's
    P3-3 — THE ROOT-FAMILY RULE: a raw ``LIKE 'RAPP%'`` also matches
    RAPTOR3 (a prefix-colliding DIFFERENT issuer — the ISIN→CNPJ index
    would resolve the wrong company). A sibling is now the same
    issuer family only: the same root, or a root EXTENSION (RAPP →
    RAPPA — the B3 rename shape) with the SAME class digits."""
    tk = str(ticker or "").strip().upper()
    if not tk:
        return []
    root, digit = _sib_root(tk)
    if not root:
        return []
    try:
        from data_sources.b3.api.catalog import connect as _api_connect
        conn = _api_connect("instruments")
        try:
            rows = conn.execute(
                "SELECT TckrSymb FROM instruments "
                "WHERE TckrSymb LIKE ? ORDER BY LENGTH(TckrSymb), "
                "TckrSymb LIMIT 40",
                (root[:4] + "%",)).fetchall()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        sibs = [str(r[0] or "").strip().upper() for r in rows]
    except Exception:
        return []
    out: list[tuple[str, str]] = []
    for sib in sibs:
        if not sib or sib == tk or len(out) >= 12:
            continue
        sroot, sdigit = _sib_root(sib)
        # deepseek's P3-3 — the issuer-root family: the same root, or
        # one root EXTENDS the other (the B3 rename shape RAPP4→RAPPA4)
        # AND the class digits agree. A digit mismatch (RAPTOR3) never
        # passes; an honest prefix-collision with the same digit stays
        # possible but sorts BEHIND the true family by the LENGTH
        # order above — and the log line names the sibling it used
        same_family = (sroot == root) or (
            sdigit == digit
            and (sroot.startswith(root) or root.startswith(sroot)))
        if not same_family:
            continue
        isin = (_get_isin_from_cotahist(sib)
                or _get_isin_from_dividends(sib))
        if isin:
            out.append((sib, isin))
    return out


def _get_isin_from_dividends(ticker: str) -> str:
    """Get the first ISIN for a ticker from dividends.db.cash_dividends.

    Returns the ISIN string or "" if no dividends data exists.
    """
    try:
        from data_sources.b3.dividends.query_engine import dividends as div_query
        result = div_query(ticker=ticker, limit=1)
    except Exception:
        return ""
    if result.get("status") != "ok":
        return ""
    divs = result.get("dividends", [])
    if not divs:
        return ""
    return (divs[0].get("isin_code") or "").strip()


# ── DB helpers ───────────────────────────────────────────────────────────────

def _upsert(conn, ticker, issuing, cd_cvm, trading_name, cnpj,
            denom_social, denom_comerc, sit, setor_ativ, tp_merc, now):
    """UPSERT a ticker_map row."""
    conn.execute(
        "INSERT INTO ticker_map "
        "(ticker, issuing, cd_cvm, trading_name, cnpj, denom_social, "
        " denom_comerc, sit, setor_ativ, tp_merc, synced_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(ticker) DO UPDATE SET "
        "  issuing=excluded.issuing, cd_cvm=excluded.cd_cvm, "
        "  trading_name=excluded.trading_name, cnpj=excluded.cnpj, "
        "  denom_social=excluded.denom_social, denom_comerc=excluded.denom_comerc, "
        "  sit=excluded.sit, setor_ativ=excluded.setor_ativ, "
        "  tp_merc=excluded.tp_merc, synced_at=excluded.synced_at",
        (ticker, issuing, cd_cvm, trading_name, cnpj, denom_social,
         denom_comerc, sit, setor_ativ, tp_merc, now),
    )


def _log(conn, synced_at, ticker, action, cd_cvm, cnpj, detail):
    """Insert a sync_log row."""
    conn.execute(
        "INSERT INTO sync_log (synced_at, ticker, action, cd_cvm, cnpj, detail) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (synced_at, ticker, action, cd_cvm, cnpj, detail),
    )

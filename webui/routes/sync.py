"""webui/routes/sync.py — sync status + SSE stream.

[WebUI v1] Server-Sent Events for sync progress. Per LLM consensus (9/9
reviewers): SSE, NOT WebSocket. One-way server→client, auto-reconnects,
works through proxies, no protocol library.

[WebUI v1.5] HARDENING (sync-page repair):
  - /status now returns an HTML PARTIAL (partials/sync_status.html) — the
    old JSON response was swapped into the page with hx-swap=innerHTML,
    painting raw JSON on the Sync page and Dashboard ribbon. /status.json
    keeps the JSON shape for programmatic use.
  - POST /{source} validates against the sync_guard allow-list (400 +
    PT-BR message for unknown sources) and returns the job dict (including
    the already-running dedupe case).
  - /stream sends an explicit retry: 3000 so the reconnect interval is
    visible in the contract.

[WebUI v1.19] /box — the COMPACT status box for the Painel's bottom slot
  (the dashboard no longer renders the full table at the top; the Sincronização
  page keeps the full panel). Same freshness pass, same table partial
  inside a collapsed <details> whose summary carries the overall count.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from webui.i18n import negotiate_locale, t
from webui.services.sync import SyncService, syncable_sources
from webui.templating import templates
# [v2.1.15.7] the freshness family's own tz-aware parser (UTC → local)
# — one definition of the timestamp, shared with the staleness math.
# [1.0.0.25] _SYNC_REGISTRY joins — the coverage column reads the
# registry's own kwargs to name each b3-api row's portal table.
from skills._base.sync_guard import _parse_sync_ts, _SYNC_REGISTRY

router = APIRouter(prefix="/api/webui/sync", tags=["webui-sync"])

_sync_service = SyncService()


def _fmt_ts(ts: str) -> str:
    """ISO timestamp → DD/MM/YYYY HH:MM (pt-BR).

    [v2.1.15.7] THE SAME-TIME DIFFERENT-HOURS BUG (the user's report:
    sources synced at the same moment read "10:55 / 10:55 / 13:55"):
    the freshness read normalizes via sync_guard._parse_sync_ts (the
    DDM + index engines stamp UTC "+00:00"; CVM/BCB/derivatives stamp
    local naive) but the DISPLAY formatted the raw string — the
    UTC-stamped rows read +3h ahead of their local-naive twins on the
    Último Sync column. Every stamp now flows through the SAME tz-aware
    parser the staleness math uses: UTC → local, then format.
    """
    if not ts:
        return "—"
    dt = _parse_sync_ts(ts)
    if dt is None:
        return ts
    return dt.strftime("%d/%m/%Y %H:%M")


def _bdrx_seed_note() -> str:
    """[v2.1.14] The live BDRX seed disclosure (roadmap): how many
    constituents the dividends bulk sync seeds from — an OFFLINE
    index.db read (the index query engine's public bdrx_tickers —
    [1.0.0.32] the promoted seam; the same list sync_all
    unions its targets with). try/except guards: a broken index db
    must never break the status table ("BDRX indisponível" is the
    honest worst case, the same wording the BDRs subtab wears).

    [1.0.0.25] the note rides the COVERAGE COLUMN now (the user's own
    ask — "either remove it, or expand to the other ones, but with new
    column after font": the muted line under the row retired; the
    coverage every source owns is the column beside it).
    """
    try:
        from data_sources.b3.index.query_engine import bdrx_tickers
        tks = bdrx_tickers()
    except Exception:
        tks = []
    if tks:
        return f"semente BDRX: {len(tks)} tickers"
    return "BDRX indisponível"


# [1.0.0.25] THE COVERAGE COLUMN — the user's ask ("either remove it, or
# expand to the other ones, but with new column after font"): every row
# of the table now discloses WHAT the source actually reads — the B3 API
# family names its own BDI portal table (derived from the registry's own
# kwargs → the catalog's own entry — never a second hand-maintained
# list), the CVM/BCB/DDM rows name their own file family, and
# b3_dividends carries the live BDRX seed the old under-row note owned
# (the targeted universe disclosure, now a column citizen).
_COVERAGE: dict[str, str] = {
    "dfp":   "CVM — DFP (anuais)",
    "itr":   "CVM — ITR (trimestrais)",
    "fre":   "CVM — FRE",
    "fca":   "CVM — FCA",
    "ipe":   "CVM — IPE (proventos)",
    "cad":   "CVM — CAD (cadastral)",
    "vlmo":  "CVM — VLMO",
    "cgvn":  "CVM — CGVN",
    "bridge": "CVM — ponte ISIN↔CNPJ",
    "cotahist": "B3 — COTAHIST (pregões anuais)",
    "b3-index": "B3 — índices (IBOV · SMLL · BDRX…)",
    "b3-isin":  "B3 — cache ISIN→CNPJ",
    "sgs":   "BCB — SGS (séries)",
    "focus": "BCB — Boletim Focus",
    "ddm-inflation": "DDM — inflação (IGP-M · IPCA · INPC)",
    "ddm-juros": "DDM — juros (Selic · CDI)",
    "ddm-poupanca": "DDM — poupança",
    "ddm-acoes": "DDM — ações B3",
    "ddm-focus": "DDM — boletim Focus",
    "ddm-fluxo": "DDM — fluxo B3",
    # [1.0.0.41] the two 1.0.0.40 families' own coverage lines (the
    # user's report: the Cobertura column answered "—" for both —
    # the static map never learned them).
    "ddm-cambial": "DDM — fluxo cambial (US$ · semana/mês/ano)",
    "anbima-ettj": "ANBIMA — ETTJ (curvas de juros oficiais)",
    "ddm-dividends": "DDM — proventos",
    "b3_dividends": "",        # the live BDRX seed note owns this cell
}


def _coverage_of(source: str) -> str:
    """The row's coverage label — the B3 API family's own portal table
    (from the registry's kwargs → the catalog entry), the static map
    for the rest, the BDRX seed note for b3_dividends."""
    if source.startswith("b3-api-"):
        entry = _SYNC_REGISTRY.get(source)
        if entry:
            module_path, _fn, kwargs_fn = entry
            if module_path == "data_sources.b3.api.sync_engine":
                try:
                    table = kwargs_fn(2026, 2025, None, "")["table"]
                except Exception:
                    table = ""
                try:
                    # [1.0.0.34] the import rides the guard (the
                    # 1.0.0.34 seam sweep's P4): a broken B3 catalog
                    # module turned the whole STATUS surface — /status,
                    # /box, /status.json — into raw 500s with no PT-BR
                    # envelope; the coverage line degrades to "" like
                    # every sibling source now.
                    from data_sources.b3.api.catalog import B3_TABLES
                    spec = B3_TABLES.get(table) or {}
                except Exception:
                    spec = {}
                bdi = spec.get("bdi_table")
                if bdi:
                    return f"BDI — {bdi}"
                return f"B3 — {spec.get('api_name') or table}"
        return ""
    if source == "b3_dividends":
        return "B3 — proventos por emissor · " + _bdrx_seed_note()
    return _COVERAGE.get(source, "")


# [1.0.0.25] THE GROUPS — the table reads in its own story order (the
# freshness walk's own: CVM → B3 → BCB → DDM), each family under its
# own header row (the user's ask: "you can align the best way to
# organize them all by groups" — the two new catalog-history sources
# land inside the B3 family, right after b3-api-derivatives-daily-
# average, exactly where the walk probes them).
_GROUPS: dict[str, str] = {
    "CVM": ("dfp", "itr", "fre", "ipe", "cad", "vlmo", "cgvn", "fca",
            "bridge"),
    "B3":  ("b3_dividends", "cotahist", "b3-index", "b3-isin"),
    "BCB": ("sgs", "focus"),
    "DDM": ("ddm-inflation", "ddm-juros", "ddm-poupanca", "ddm-acoes",
            "ddm-focus", "ddm-fluxo", "ddm-dividends", "ddm-cambial"),
    # [1.0.0.40] the OFFICIAL yield-curve source — its own group (the
    # Curvas de Juros family reads it; DDM's curvas page republishes
    # the same ETTJ).
    "ANBIMA": ("anbima-ettj",),
}


def _group_of(source: str) -> str:
    """The row's group — the B3 API family rides B3, the rest by its
    own key set; anything the maps don't know lands in the catch-all
    tail group (never mislabeled)."""
    if source.startswith("b3-api-"):
        return "B3"
    for g, keys in _GROUPS.items():
        if source in keys:
            return g
    return "Outras fontes"


def _status_rows() -> list[dict]:
    """Freshness rows for the status partial (source, coverage, badge,
    last sync) — one DATA row per source (the group headers are the
    template's own render: the rows carry their ``group``, the partial
    bands them; the banner/box counters keep counting rows as sources).

    [1.0.0.6] THE UNION WITH THE REGISTRY — the rows used to iterate
    the freshness dict alone, so a source the walk doesn't probe (no
    DB, no sync_state) had NO row and NO "Sincronizar" button — the
    user's report: the B3 CSV-family dbs sat invisible on a fresh
    machine, exactly the ones that NEED the button (their first sync
    is the whole point). Every syncable source now rides the table:
    the freshness order first (the walk's own CVM→B3→BCB→DDM story),
    then any registry key the walk still doesn't know, sorted — a
    never-synced row reads "—" and carries the button all the same.
    [1.0.0.25] THE COVERAGE COLUMN after Fonte (every row's own real
    source — the BDI table the b3-api family reads, the seed note the
    dividends row owns) + the GROUP the partial bands the rows under
    (the two new catalog-history sources land inside the B3 block,
    right after the daily-average row: the user's own placement ask).
    """
    fresh = _sync_service.freshness()
    syncable = set(syncable_sources())
    rows: list[dict] = []
    for source, info in fresh.items():
        rows.append({
            "source": source,
            "group": _group_of(source),
            "coverage": _coverage_of(source),
            "last_sync": _fmt_ts(info.get("last_sync", "")),
            "stale": bool(info.get("stale")),
            # [1.0.0.46] the RUNNING badge — a mid-flight sync never
            # reads "atualizado" over a generation still parsing
            "running": bool(info.get("running")),
            "can_sync": source in syncable,
        })
    # [1.0.0.6] the registry keys the freshness walk doesn't serve yet —
    # the never-synced sources get their row (and their button).
    # [1.0.0.40] the group rides _group_of (the new sources' own
    # groups — ANBIMA — instead of the catch-all tail).
    for source in sorted(syncable - set(fresh)):
        rows.append({
            "source": source,
            "group": _group_of(source),
            "coverage": _coverage_of(source),
            "last_sync": "—",
            "stale": True,
            "can_sync": True,
        })
    return rows


@router.get("/status", response_class=HTMLResponse)
def sync_status(request: Request):
    """Freshness table — HTML partial for HTMX swap (Sync page + Dashboard).
    [1.0.0.34] plain def (the seam sweep's P4): the freshness walk
    opens ~30 SQLite files synchronously — on the Windows/AV disk
    class that stalls the event loop and every concurrent request
    with it; the threadpool (FastAPI's default for sync handlers)
    owns the walk now, and /box's 30s polling stops taxing the loop."""
    return templates.TemplateResponse(
        request,
        "partials/sync_status.html",
        {"rows": _status_rows()},
    )


@router.get("/box", response_class=HTMLResponse)
def sync_box(request: Request):
    """[v1.19] Compact sync status box — the Painel's bottom slot.

    Collapsed <details>: the summary line carries the overall freshness
    count; expanding reveals the same freshness table partial plus the
    link to the Sincronização page (the full panel with the live SSE log
    stays there). Same 30s refresh cadence the old dashboard ribbon used.
    """
    locale = negotiate_locale(
        query_lang=request.query_params.get("lang"),
        cookie_lang=request.cookies.get("webui_locale"),
        accept_header=request.headers.get("accept-language", ""),
    )
    rows = _status_rows()
    return templates.TemplateResponse(
        request,
        "partials/sync_box.html",
        {
            "rows": rows,
            "total": len(rows),
            "fresh_count": sum(1 for r in rows if not r["stale"]),
            "stale_count": sum(1 for r in rows if r["stale"]),
            "t": lambda key, **fmt: t(key, locale=locale, **fmt),
        },
    )


@router.get("/status.json")
def sync_status_json():
    """Freshness snapshot — JSON (programmatic use). [1.0.0.34] plain
    def — the same threadpool contract as /status and /box."""
    return JSONResponse(_sync_service.freshness())


@router.post("/all")
async def trigger_sync_all(force: bool = False):
    """[v1.5 fix1] Trigger background syncs for every syncable source.

    Stale sources only by default (fresh within the sync.stale_hours window
    are skipped) — one click brings everything up to date without
    re-downloading data that is current.
    [v2.0.10] ``?force=1`` syncs EVERY source regardless of freshness (the
    user's ask: "option on sync page to force sync" — the 24h window kept
    answering "Tudo atualizado" right after a sync, with no way to re-run
    a source on demand). The per-source buttons always forced; now the
    bulk button can too.
    Returns {started: [jobs], skipped_fresh, already_running, total_sources}.

    NOTE: this route MUST stay ABOVE POST /{source} — Starlette matches in
    registration order, and "/all" would otherwise be captured as a source
    name and rejected with 400.
    """
    return JSONResponse(
        _sync_service.trigger_sync_all(stale_only=not force,
                                       bulk_force=force))


@router.post("/{source}")
async def trigger_sync(source: str):
    """Trigger a background sync for one source. Returns the job dict.

    400 + PT-BR message for sources outside the sync_guard allow-list.
    A second click while a sync is running returns the existing job with
    already_running=True (no duplicate concurrent syncs).
    """
    try:
        job = _sync_service.trigger_sync(source)
    except ValueError:
        return JSONResponse(
            {"_error": f"Fonte de dados desconhecida: '{source}'"},
            status_code=400,
        )
    return JSONResponse(job)


@router.get("/stream")
async def sync_stream(request: Request):
    """SSE stream of sync events. Auto-reconnects on disconnect."""
    queue = _sync_service.subscribe()

    async def event_generator():
        try:
            # Explicit reconnect interval (ms) — makes the contract visible.
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive comment (prevents proxy timeout)
                    yield ": keepalive\n\n"
        finally:
            _sync_service.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx proxy buffering
        },
    )

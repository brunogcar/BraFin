"""webui/routes/preflight.py — pre-flight check endpoints.

[v1.7] Surfaces PreflightService in the UI:
  GET /api/webui/preflight         → full report (JSON, programmatic)
  GET /api/webui/preflight/panel   → HTML partial — Sync page card
  GET /api/webui/preflight/banner  → HTML partial — Dashboard one-liner

Same pattern as webui/routes/sync.py: HTML partials for HTMX swaps
(hx-trigger="load"), JSON for scripts. Checks run per request (cheap —
file stats, pragmas, MAX(rowid) probes).
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from webui.services.preflight import PreflightService
from webui.templating import templates

router = APIRouter(prefix="/api/webui/preflight", tags=["webui-preflight"])

_preflight_service = PreflightService()


@router.get("/")
def preflight_report():
    """Full pre-flight report — JSON (/api/webui/preflight/; the slash-less
    variant 307-redirects here)."""
    return JSONResponse(_preflight_service.run())


@router.get("/panel", response_class=HTMLResponse)
def preflight_panel(request: Request):
    """Grouped checks card — HTML partial for the Sync page."""
    report = _preflight_service.run()
    return templates.TemplateResponse(
        request,
        "partials/preflight_panel.html",
        {"report": report},
    )


@router.get("/banner", response_class=HTMLResponse)
def preflight_banner(request: Request):
    """One-line summary — HTML partial for the Dashboard.

    [v1.20]… [1.0.0.18] THE SOURCES-FRESHNESS BADGE rides the banner now: the
    painel's two bottom slots (the 💼 Minhas Carteiras widget and the
    collapsed Fonte dos dados box) left the page at the user's ask,
    but the box's one live check — how many DBs read atualizada —
    moved INTO the Diagnóstico line (the badge's own vocabulary,
    computed over the same _status_rows walk the Sincronização page
    serves). The banner still loads once per view (each run
    re-probes every DB — a 30s cadence would re-probe them all).

    [1.0.0.45] THE WARN/FAIL DETAIL INLINE — the user's own report
    (the header counted "1 avisos" while the reason lived a click
    away): the first non-ok checks ride the banner itself, hint and
    all — the panel keeps the full grouped walk."""
    from webui.routes.sync import _status_rows
    report = _preflight_service.run()
    rows = _status_rows()
    non_ok = [c for g in report.get("groups", [])
              for c in g.get("checks", [])
              if c.get("status") != "ok"]
    return templates.TemplateResponse(
        request,
        "partials/preflight_banner.html",
        {
            "report": report,
            "non_ok": non_ok,
            "sources_total": len(rows),
            "sources_fresh": sum(1 for r in rows if not r["stale"]),
            "sources_stale": sum(1 for r in rows if r["stale"]),
        },
    )

"""webui/services/public_api.py — [1.0.0.5] THE CASCA, PART ONE.

The user's own goal, named: "the purpose of the pingoff was to make it
more efficient and to make sure the API would be useful for getting
company data for example and add full support to be MCP — to be used
for like parent project brunogcar/agent, LM Studio, Hermes agent,
Claude, etc." This module is the casca (the shell around the core):
ONE set of plain-dict payload builders that BOTH external doors read —
the versioned REST surface (webui/routes/public.py, mounted at
/api/v1) and the MCP stdio server (mcp_server.py at the repo root).
One implementation, two protocols, zero duplication — and the builders
ride the SAME service singletons the WebUI itself uses (the adapters
registry factory), so the caches are shared and the answers are
byte-identical to what the browser sees.

Design contracts (the rules the next rounds must keep):

  - READ-ONLY. The casca never writes user data. The ONE tolerated
    side effect is the Painel digest's own `painel.last_visit` stamp
    (HomeService.overview()'s documented write-on-read — the browser
    page does the same).
  - LOCAL DATA ONLY (part one). Every builder answers from the synced
    SQLite trees — no live-provider calls. The quote is the synced
    cotahist close with its source named; the live overlay joins the
    API in a later round, behind its own explicit flag.
  - HONEST DEGRADE, machine-readable. The services' own vocabulary
    rides through untouched: `status: "ok" | "not_synced" |
    "not_found" | "partial" | "error"` and the PT-BR `_error`/hint
    fields the WebUI renders. An agent gets the same honest "—"
    the browser gets, as JSON. A builder never raises — a failure
    degrades to `{"_error": ...}` (the contract's own convention).
  - NO NEW DEPENDENCIES. FastAPI routes + the MCP server ride
    stdlib + what requirements.txt already ships (the MCP half is a
    hand-rolled newline-delimited JSON-RPC 2.0 loop — the spec's
    tools subset, pinned by tests/webui/test_mcp_server.py).
"""
from __future__ import annotations

from typing import Any

# The repo's own version stamp — the ONE place the casca answers from
# (pyproject's version field stays untouched, its own 1.0.0.0 stratum).
BRAFIN_VERSION = "1.0.0.6"      # [1.0.0.6] the minimal-first-run round


def _svc(cls):
    """The same singleton factory the WebUI routes use (one shared
    instance = one shared cache per service)."""
    from webui.adapters.registry import service
    return service(cls)


# ── the builders ─────────────────────────────────────────────────────────────


def health_payload() -> dict[str, Any]:
    """The machine's own state: version, resolved data root and the
    preflight inventory's verdict (which source trees are present,
    stale or missing — the same panel the Sincronização page renders)."""
    out: dict[str, Any] = {
        "status": "ok",
        "app": "BraFin",
        "version": BRAFIN_VERSION,
    }
    try:
        from data_sources._base.catalog import resolve_data_root
        root, _src = resolve_data_root()
        out["data_root"] = str(root)
    except Exception as e:  # never raise — the root is diagnostic
        out["data_root"] = None
        out["data_root_error"] = str(e)
    try:
        from webui.services.preflight import PreflightService
        pre = _svc(PreflightService).run()
        out["database"] = {
            "status": pre.get("status"),
            "summary": pre.get("summary"),
        }
    except Exception as e:
        out["database"] = {"status": "error", "summary": None,
                           "error": str(e)}
    return out


def quote_payload(ticker: str) -> dict[str, Any]:
    """The last SYNCED close for one ticker (the cotahist session's own
    truth — `quotes_for` rides each symbol's own last session). The
    live overlay is NOT part of part one: the source here is always
    the local cotahist close, named as such."""
    tk = ticker.upper()
    out: dict[str, Any] = {"ticker": tk, "source": "cotahist"}
    try:
        from data_sources.b3.cotahist.query_engine import quotes_for
        res = quotes_for([tk])
        if res.get("status") != "ok":
            return {**out, "status": res.get("status", "error"),
                    "error": res.get("error", "cotação indisponível")}
        sym = next((s for s in res.get("symbols", [])
                    if s.get("ticker") == tk), None)
        if sym is None:
            return {**out, "status": "not_found",
                    "error": f"nenhuma sessão sincronizada para {tk}"}
        for k in ("name", "bdi_code", "session_date", "close",
                  "prev_close", "variation_pct", "volume",
                  "trade_count", "day_high", "day_low", "open"):
            if sym.get(k) is not None:
                out[k] = sym[k]
        out["status"] = "ok"
        out["price"] = sym.get("close")
        out["date"] = sym.get("refdate") or res.get("session_date")
        return out
    except Exception as e:
        return {**out, "status": "error", "error": str(e)}


def company_profile_payload(ticker: str) -> dict[str, Any]:
    """The company's identity card as data: the canonical header's own
    fields (identity + the ONE market snapshot's price/market-cap
    riders) minus the presentation-only keys (pills, colors, *_str)."""
    tk = ticker.upper()
    out: dict[str, Any] = {"ticker": tk}
    try:
        from skills.cvm._shared_report.company_header import (
            build_company_header,
        )
        h = build_company_header(tk)
        for k in ("name", "trade_name", "cnpj", "cd_cvm", "sector",
                  "listing_segment", "control_type", "uf", "website",
                  "isin", "market_name", "security_category",
                  "b3_segment", "activity_description", "auditor",
                  "fiscal_year_end", "last_synced_trimester"):
            if h.get(k):
                out[k] = h[k]
        for k in ("last_close", "price_date", "price_source",
                  "total_shares", "market_cap"):
            out[k] = h.get(k)
    except Exception as e:
        out["_error"] = str(e)
    try:
        from skills.cvm.calculations.snapshot import resolve_snapshot
        snap = resolve_snapshot(tk)
        out["snapshot"] = snap
        # the two riders the header itself does not carry
        out["enterprise_value"] = snap.get("enterprise_value")
        out["market_cap_source"] = snap.get("market_cap_source")
        out["unit_ticker"] = snap.get("unit_ticker", False)
    except Exception as e:
        out["snapshot_error"] = str(e)
    return out


def valuation_payload(ticker: str) -> dict[str, Any]:
    """The valuation engine's OWN dict — `ratios()`'s machine surface:
    every ratio and metric the WebUI's Valuation tab renders (P/L,
    P/VPA, EV/EBITDA, all 37 registry metrics + the aliases), the
    snapshot it computed from, and the freshness stamp. The honest
    `partial` (price present, financials absent) and `error` states
    ride through untouched — the same vocabulary the browser sees."""
    try:
        from skills.cvm.valuation.modes.ratios import ratios
        return ratios(ticker.upper())
    except Exception as e:
        return {"ticker": ticker.upper(), "_error": str(e)}


def proventos_payload(ticker: str) -> dict[str, Any]:
    """The canonical proventos agenda for one ticker — the SAME
    deduped, normalized event list the company page and the Carteira
    read (data-com / data-ex / pagamento, the split-adjusted rate,
    the JCP basis). The count rides the envelope so an agent can
    cheaply ask "does this ticker pay?" without reading the list."""
    tk = ticker.upper()
    try:
        from webui.services.proventos import ProventosService
        # offline=True — the casca's LOCAL-DATA-ONLY contract (part one):
        # the app's own self-heal network sync is a PAGE behavior; an
        # API/MCP read answers from what is already synced, instantly.
        events = _svc(ProventosService).events_for(tk, offline=True) or []
    except Exception as e:
        return {"ticker": tk, "status": "error", "count": 0,
                "events": [], "error": str(e)}
    return {
        "ticker": tk,
        "status": "ok" if events else "no_data",
        "count": len(events),
        "events": events,
    }


def macro_payload() -> dict[str, Any]:
    """The macro digest — the MacroService's own overview payload
    (the KPIs the page renders plus its chart/table sections; the
    SGS-backed series ride as data). The empty-root `_error` (sync
    hint) rides through untouched."""
    try:
        from webui.services.macro import MacroService
        return _svc(MacroService).overview()
    except Exception as e:
        return {"_error": str(e)}


def painel_payload() -> dict[str, Any]:
    """The Painel's own overview, trimmed to what a machine consumer
    reads: the 🕰️ digest (today's announced/paid/ex proventos, the
    insider clusters, the day's movers) and the KPI row. The catalogs
    and card registries (presentation) stay behind. NOTE the one
    documented write-on-read: the digest stamps `painel.last_visit`
    — the browser page does exactly the same on every load."""
    try:
        from webui.services.home import HomeService
        over = _svc(HomeService).overview()
        return {
            "status": "ok",
            "digest": over.get("digest"),
            "kpis": [
                {"label": k.get("label"), "value": k.get("value")}
                for k in over.get("kpis", [])
                if isinstance(k, dict)
            ],
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}

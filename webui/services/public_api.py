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
  - LOCAL DATA ONLY — [1.0.0.7] now literally true for EVERY builder.
    The quote is the synced cotahist close; the valuation ratios ride
    `ratios(ticker, offline=True)` — the engine's one network seam (the
    bridge's diagnosis auto_sync) stays OFF behind this door (the
    browser page keeps its own self-heal; an API/MCP read answers
    from what is already synced, instantly); the proventos agenda rides
    offline=True as it has since 1.0.0.5.
  - HONEST DEGRADE, machine-readable. The services' own vocabulary
    rides through untouched: `status: "ok" | "not_synced" |
    "not_found" | "partial" | "error"` and the PT-BR `_error`/hint
    fields the WebUI renders. An agent gets the same honest "—"
    the browser gets, as JSON. A builder never raises — a failure
    degrades to `{"_error": ...}` (the contract's own convention).
    [1.0.0.7] /health answers `status: "error"` when its own data
    root cannot resolve (the old shape said ok while the payload
    itself carried data_root_error — deepseek's P2).
  - NO NEW DEPENDENCIES. FastAPI routes + the MCP server ride
    stdlib + what requirements.txt already ships (the MCP half is a
    hand-rolled newline-delimited JSON-RPC 2.0 loop — the spec's
    tools subset, pinned by tests/webui/test_mcp_server.py).
"""
from __future__ import annotations

from typing import Any

# [1.0.0.7] THE ONE VERSION STAMP — core/version.py through the ports
# seam (the boundary gate's own rule; the 1.0.0.5→.6 reviews' drift
# finding: two hard-coded copies could disagree — now one importable
# source, pinned against pyproject by the agreement test).
from webui.ports import BRAFIN_VERSION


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
        # [1.0.0.7] deepseek's P2: a payload that carries data_root_error
        # must not answer status "ok" — the machine consumer of /health
        # would read healthy while its own body says the root is gone.
        out["data_root"] = None
        out["data_root_error"] = str(e)
        out["status"] = "error"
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
        # [1.0.0.33] the dead ``sym.get("refdate")`` term is gone
        # (the 1.0.0.33 seam audit's P4 wart): quotes_for rows carry
        # no refdate key, so the date always came from the top-level
        # session_date — a term that reads as per-row but never was
        # (and would have answered the BATCH's latest session, not
        # the row's, if the call ever grew past one symbol).
        out["date"] = res.get("session_date")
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
    ride through untouched — the same vocabulary the browser sees.

    [1.0.0.7] OFFLINE — openai's P2: the mode's own diagnosis probe
    called resolve_company(auto_sync=True), which can fire the
    bridge's one-shot network self-heal (and write the fetched
    metadata into local storage) — contradicting this module's
    LOCAL-DATA-ONLY contract. The casca's door passes offline=True:
    the diagnosis answers from what is already synced; the browser
    page keeps the self-heal. """
    try:
        from skills.cvm.valuation.modes.ratios import ratios
        return ratios(ticker.upper(), offline=True)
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
        from webui.services.empresa.proventos import ProventosService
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


def lending_payload(ticker: str) -> dict[str, Any]:
    """[1.0.0.9] The securities-lending positions for one ticker — the
    🤝 Empréstimos tab's own payload (ExtraService.lending(): the
    BDI 'Empréstimos de ativos' chapter) trimmed to the machine
    consumer's read: the KPIs (Σ saldo, Σ quantidade, preço médio,
    taxa média, contratos), the per-session table rows and the
    evolution chart config (Cotação × PM × Taxa). The
    chart rides as the payload's own Chart.js config (the sections
    vocabulary the browser renders); an agent can read the KPIs and
    rows without ever mounting it. Local data only, offline by design
    (the honest "not_synced" states ride through untouched).
    [1.0.0.17] the Contratos × Ratio twin (the Σ contracts bars × the
    ações ÷ contratos line — the termo chart's own ratio now) rides
    in the sections after the first chart config; the MCP consumer
    reads it from the sections the browser mounts anyway."""
    tk = ticker.upper()
    try:
        from webui.services.extra.extra import ExtraService
        data = _svc(ExtraService).lending(tk)
    except Exception as e:
        return {"ticker": tk, "status": "error", "error": str(e)}
    out: dict[str, Any] = {
        "ticker": tk,
        "status": data.get("status", "ok"),
        "db_missing": bool(data.get("db_missing")),
        "session_br": data.get("session_br"),
        "source": "BDI — BTBLendingOpenPosition · BTBLoanBalance "
                  "(lending.db)",
        "kpis": [
            {"label": k.get("label"), "value": k.get("value"),
             "tooltip": k.get("tooltip")}
            for k in data.get("kpis", []) if isinstance(k, dict)
        ],
        "rows": data.get("rows", []),
    }
    # [1.0.0.17 → 1.0.0.18] the chart configs, verbatim (labels +
    # datasets — an agent reconstructs the series; a browser mounts
    # as-is). [1.0.0.17] shipped the docstring's promise ("the twin
    # rides in the sections") but the loop still `break`-ed after the
    # FIRST chart — the machine surface carried Cotação × PM × Taxa
    # only (openai's P2-D: the WebUI claim was met, the REST/MCP
    # claim was not). [1.0.0.18] BOTH configs ride: `charts` carries
    # every chart section in page order (Cotação × PM × Taxa ·
    # Contratos × Ratio); `chart` stays the first config for the
    # pre-1.0.0.18 readers.
    charts: list[dict[str, Any]] = []
    for sec in data.get("sections", []):
        if sec.get("type") == "chart" and sec.get("chart_data"):
            charts.append(sec["chart_data"])
            if "chart" not in out:
                out["chart"] = sec["chart_data"]
    if charts:
        out["charts"] = charts
    return out


def termo_payload(ticker: str) -> dict[str, Any]:
    """[1.0.0.14] The equity-forward (termo) book for one ticker —
    the 🧮 Termo tab's own payload (ExtraService.termo(): the B3 API's
    DerivativesOpenPosition, segment EQUITY FORWARD — the page class
    + 'T' symbol) trimmed to the machine consumer's read: the KPIs
    (OI, quantidade, valor financeiro, PM), the open-position snapshot
    table, the per-session history and the two chart configs
    (Ações × Cotação × PM · Contratos × Ratio — an agent reconstructs
    the series from the datasets; a browser mounts them as-is). Local
    data only, offline by design (the honest not_synced/empty states
    ride through untouched)."""
    tk = ticker.upper()
    try:
        from webui.services.extra.extra import ExtraService
        data = _svc(ExtraService).termo(tk)
    except Exception as e:
        return {"ticker": tk, "status": "error", "error": str(e)}
    out: dict[str, Any] = {
        "ticker": tk,
        "status": data.get("status", "ok"),
        "source": "B3 API — DerivativesOpenPosition, segmento EQUITY "
                  "FORWARD (derivatives.db)",
        "kpis": [
            {"label": k.get("label"), "value": k.get("value"),
             "tooltip": k.get("tooltip")}
            for k in data.get("kpis", []) if isinstance(k, dict)
        ],
        "sections": [],
    }
    for sec in data.get("sections", []):
        if not isinstance(sec, dict):
            continue
        if sec.get("type") == "chart" and sec.get("chart_data"):
            out["sections"].append({
                "type": "chart", "title": sec.get("title"),
                "chart_data": sec["chart_data"]})
        elif sec.get("type") == "table":
            out["sections"].append({
                "type": "table", "title": sec.get("title"),
                "columns": sec.get("columns"),
                "rows": sec.get("rows")})
    return out


def macro_payload() -> dict[str, Any]:
    """The macro digest — the MacroService's own overview payload
    (the KPIs the page renders plus its chart/table sections; the
    SGS-backed series ride as data). The empty-root `_error` (sync
    hint) rides through untouched."""
    try:
        from webui.services.macro.macro import MacroService
        return _svc(MacroService).overview()
    except Exception as e:
        return {"_error": str(e)}


def financeiro_payload(ticker: str) -> dict[str, Any]:
    """[1.0.0.7] The company's OWN financial statements payload —
    the Financeiro tab's `overview` (view "main": the TTM tables,
    the DRE waterfall's latest periods, the margins chips) as data.
    The user's own casca naming: the company tools are financeiro /
    valuation / proventos — one door per tab of the company page.
    The FinancialsService payload is presentation-shaped (labels,
    series, note vocabulary) but machine-consumable as-is — the same
    JSON the browser renders, per the casca contract. """
    tk = ticker.upper()
    try:
        from webui.services.empresa.financials import FinancialsService
        return _svc(FinancialsService).overview(tk, view="main")
    except Exception as e:
        return {"ticker": tk, "_error": str(e)}


def mercados_payload() -> dict[str, Any]:
    """[1.0.0.7] The market overview — the Índices family's own
    general-view payload (the synced B3 indices side by side, their
    KPIs, the cross-index presence walk). The user's ask: "besides
    macro we should have mercados as well" — the macro digest covers
    Selic/IPCA/câmbio; this covers the índices surface. The empty-root
    `_error` (sync hint) rides through untouched."""
    try:
        from webui.services.mercado.indexes import IndexesService
        return _svc(IndexesService).overview()
    except Exception as e:
        return {"_error": str(e)}


def painel_payload(mark_visit: bool = False) -> dict[str, Any]:
    """The Painel's own overview, trimmed to what a machine consumer
    reads: the 🕰️ digest (today's announced/paid/ex proventos, the
    insider clusters, the day's movers) and the KPI row. The catalogs
    and card registries (presentation) stay behind.

    [1.0.0.12] READ-ONLY BY DEFAULT (claude's 1.0.0.12 P2): the old
    payload stamped `painel.last_visit` on every read — a poller or a
    cross-site <img src=.../api/v1/painel> advanced the stamp and the
    user's next browser visit answered an EMPTY "since last visit"
    digest. The default is the observation read (no stamp — a machine
    read never pretends to be the user's visit); an explicit
    `?mark_visit=1` opts a consumer into the visitor's stamping read
    (the browser page's own behavior)."""
    try:
        from webui.services.painel.home import HomeService
        over = _svc(HomeService).overview(stamp_visit=mark_visit)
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

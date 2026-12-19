"""webui/routes/public.py — [1.0.0.5] THE CASCA'S REST DOOR (/api/v1).

The versioned, read-only JSON surface for everything that is not a
browser: the parent agent repo (brunogcar/agent), scripts, notebooks,
LM Studio's tooling — any HTTP client on the machine. Part one's
contract:

  - read-only GETs, JSON only (no HTML fragments — those are the
    WebUI's own /api/webui surface);
  - the SAME payload builders the MCP server calls
    (webui/services/public_api.py — one implementation, two doors);
  - honest degrade, machine-readable: the services' own status
    vocabulary and PT-BR `_error`/hints ride through; an endpoint
    answers 200 with its degrade state, never a 500 for "no data";
  - the WebUI's own ticker validation (webui/validators.py) at the
    route boundary — a malformed symbol answers FastAPI's 422 before
    any engine or SQL sees it;
  - loopback posture unchanged: the app's TrustedHost/CORS/CSRF guards
    apply as-is (no auth exists anywhere in BraFin — the casca rides
    the same loopback-only stance).

Stability: the /api/v1 prefix IS the stability contract — fields may
be ADDED (never silently removed or retyped) inside v1; breaking
changes fork to /api/v2. Documented in docs/webui/API.md.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from webui.services import public_api
from webui.validators import TICKER_PATTERN

router = APIRouter(prefix="/api/v1", tags=["public-api-v1"])

# The WebUI's own ticker rule — one definition for every door (api.py's
# Ticker twin; a malformed symbol never reaches an engine).
Ticker = Annotated[str, Path(pattern=TICKER_PATTERN)]


@router.get("/health", summary="App state: version, data root, DB inventory")
def health():
    return JSONResponse(public_api.health_payload())


@router.get("/quote/{ticker}",
            summary="Last synced close (cotahist) for one ticker")
def quote(ticker: Ticker):
    return JSONResponse(public_api.quote_payload(ticker))


@router.get("/company/{ticker}",
            summary="Company identity + the one market snapshot")
def company_profile(ticker: Ticker):
    return JSONResponse(public_api.company_profile_payload(ticker))


@router.get("/company/{ticker}/financeiro",
            summary="The company's financial statements overview")
def company_financeiro(ticker: Ticker):
    # [1.0.0.7] the company trio the user named — financeiro / valuation
    # / proventos — one REST route per tab of the company page.
    return JSONResponse(public_api.financeiro_payload(ticker))


@router.get("/company/{ticker}/valuation",
            summary="The full valuation ratios snapshot (all metrics)")
def company_valuation(ticker: Ticker):
    return JSONResponse(public_api.valuation_payload(ticker))


@router.get("/company/{ticker}/proventos",
            summary="The canonical proventos agenda for one ticker")
def company_proventos(ticker: Ticker):
    return JSONResponse(public_api.proventos_payload(ticker))


@router.get("/company/{ticker}/termo",
            summary="The equity-forward (termo) book for one ticker")
def company_termo(ticker: Ticker):
    # [1.0.0.14] the termo twin of the MCP's eighth tool — the 🧮
    # Termo tab's own payload (OI, PM, the PM-vs-spot ratio, the
    # per-session history) behind the read-only REST door.
    return JSONResponse(public_api.termo_payload(ticker))


@router.get("/macro", summary="The macro digest (SGS/Focus-backed KPIs)")
def macro():
    return JSONResponse(public_api.macro_payload())


@router.get("/mercados",
            summary="The market overview (synced B3 indices + cross-walk)")
def mercados():
    # [1.0.0.7] the user's ask: "besides macro we should have mercados
    # as well" — the macro digest covers Selic/IPCA/câmbio, this covers
    # the índices surface. The MCP door grew the twin tool this round.
    return JSONResponse(public_api.mercados_payload())


@router.get("/painel", summary="The Painel digest + today's KPI row")
def painel(mark_visit: bool = False):
    # [1.0.0.12] READ-ONLY BY DEFAULT (claude's 1.0.0.12 P2): the old
    # read stamped painel.last_visit on every call — a poller advanced
    # the stamp and the user's next browser visit answered an empty
    # "since last visit" digest. ?mark_visit=1 opts a consumer into the
    # visitor's stamping read.
    # [1.0.0.19] the opt-in is a BOOL now (claude 2's 1.0.0.18 P3): the
    # int annotation answered 422 for the documented ?mark_visit=true
    # spelling (only the integer forms parsed — and ?mark_visit=2 wore
    # a truthy int as a visit). The repo's own query-param convention
    # (sync.py's `force: bool = False`) owns the gate now: true/false
    # (case-insensitive) and 1/0 parse; anything else stays the 422 the
    # boundary owes a malformed value; the default keeps the read-only
    # False.
    return JSONResponse(
        public_api.painel_payload(mark_visit=mark_visit))

"""tests/webui/test_public_api.py — [1.0.0.5] THE CASCA'S REST DOOR.

The versioned /api/v1 surface (webui/routes/public.py over the ONE
builder set, webui/services/public_api.py): pinned here as BEHAVIOR —
the honest-degrade states are the contract, not accidents. The suite's
own discipline rides: the empty data root is the default case (every
endpoint answers its degrade state, never a 500), the synthetic
cotahist proves the one data-backed read, and the no-network guard
below pins the suite's hermeticity at the casca's own doors (the live
KPI chain and the bridge's one-shot auto-sync are the app's PAGE
behaviors — the tests exercise the degrade paths instead).
"""
from __future__ import annotations

import json
import sqlite3

import pytest


def _no_net(monkeypatch):
    """The casca tests' own no-network guard: the home live-KPI chain
    (Yahoo — the Painel page's own overlay) and the bridge's one-shot
    auto-sync (the DFP resolver's network fallback) stay OFF — the
    degrade states those doors produce are exactly what these pins
    exercise. A later setattr in a test body may re-arm a fake."""
    import data_sources.cvm._bridge as _bridge
    monkeypatch.setattr(_bridge, "_auto_sync_bridge", lambda tk: False)
    import webui.services.painel.home as homemod
    monkeypatch.setattr(homemod, "_live_quotes",
                        lambda keys: {"status": "ok", "quotes": [],
                                      "missing": list(keys)})
    monkeypatch.setattr(homemod, "_quotes_for",
                        lambda s: {"status": "not_synced"})
    monkeypatch.setattr(homemod, "_range_52w",
                        lambda s: {"status": "not_synced"})
    monkeypatch.setattr(homemod, "_series_52w",
                        lambda s, max_points=40: {"status": "not_synced"})


# ── health ───────────────────────────────────────────────────────────────────

def test_health_answers_the_machine_state(client):
    """The machine's own door: version, resolved data root and the DB
    inventory verdict — the same preflight the Sincronização page
    renders, as JSON."""
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["app"] == "BraFin"
    assert data["version"] == "1.0.0.26"    # core/version.py — the one stamp (bumped per round)
    assert isinstance(data["data_root"], str) and data["data_root"]
    db = data["database"]
    assert db["status"] in ("ok", "warn", "fail")
    assert set(db["summary"]) == {"ok", "warn", "fail", "total"}


def test_health_says_error_when_the_root_cannot_resolve(monkeypatch):
    """[1.0.0.7] deepseek's P2 — the payload's own body must not lie:
    a data root that cannot resolve answers status "error" (the old
    shape said "ok" while carrying data_root_error — a machine
    consumer would read healthy off the status field alone).

    Pinned at the BUILDER (not through the route): the app's own
    middleware reads settings through the same root chain on every
    request, so a root-resolver patch breaks the whole app — the
    route itself is a one-line pass-through (pinned by the happy path
    above); the honest-status contract is the payload's own."""
    import data_sources._base.catalog as catalog

    def _boom():
        raise RuntimeError("root gone")

    monkeypatch.setattr(catalog, "resolve_data_root", _boom)
    from webui.services import public_api as papi
    data = papi.health_payload()
    assert data["status"] == "error"
    assert data["data_root"] is None
    assert "root gone" in data["data_root_error"]
    assert data["app"] == "BraFin"      # the identity survives the degrade


def test_the_v1_surface_is_documented_in_the_openapi(client):
    """The casca IS the documented surface: every /api/v1 route rides
    the app's OpenAPI schema (the /docs contract an agent reads)."""
    res = client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for path in ("/api/v1/health", "/api/v1/quote/{ticker}",
                "/api/v1/company/{ticker}",
                "/api/v1/company/{ticker}/financeiro",
                "/api/v1/company/{ticker}/valuation",
                "/api/v1/company/{ticker}/proventos",
                "/api/v1/company/{ticker}/termo",
                "/api/v1/macro", "/api/v1/mercados", "/api/v1/painel"):
        assert path in paths, path


# ── quote ────────────────────────────────────────────────────────────────────

def test_quote_degrades_not_synced_on_an_empty_root(client):
    """The honest degrade: no synced cotahist → `not_synced` with the
    engine's own message — a 200, never a 500, and the source is named
    (the synced cotahist close — the live overlay is not part one)."""
    res = client.get("/api/v1/quote/PETR4")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "PETR4"
    assert data["source"] == "cotahist"
    assert data["status"] == "not_synced"
    assert data["error"]


def test_quote_rejects_a_malformed_symbol_at_the_boundary(client):
    """The WebUI's own ticker rule rides the casca too — garbage never
    reaches an engine or a SQL LIKE."""
    res = client.get("/api/v1/quote/XXXX")
    assert res.status_code == 422


def test_quote_serves_the_synced_close(client, cotahist_db):
    """The one data-backed pin: the synthetic cotahist's own last
    session answers the price, the name, and the source — the same
    `quotes_for` read the browser's ticker cards ride."""
    conn = sqlite3.connect(str(cotahist_db))
    conn.executemany(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, open, high, low, close, volume, trade_count,"
        " _ingested_at) VALUES (?, 'PETR4', 'PETROBRAS', 2, 10, ?, ?, ?,"
        " ?, ?, 100, 'x')",
        [("2026-12-15", 33.8, 34.2, 33.6, 34.0, 1e6),
         ("2026-12-16", 34.2, 34.8, 34.1, 34.5, 2e6)])
    conn.commit()
    conn.close()
    res = client.get("/api/v1/quote/PETR4")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["source"] == "cotahist"
    assert data["price"] == 34.5
    assert data["name"] == "PETROBRAS"
    assert data["date"] == "2026-12-16"


# ── company / valuation / proventos ──────────────────────────────────────────

def test_company_profile_carries_identity_and_the_snapshot(client):
    """The identity card as data: the canonical header's own fields +
    the ONE market snapshot — every field degrades to None/absent on an
    empty root, honestly."""
    res = client.get("/api/v1/company/PETR4")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "PETR4"
    assert data["last_close"] is None
    assert data["enterprise_value"] is None
    snap = data["snapshot"]
    assert snap["ticker"] == "PETR4"
    assert snap["price"] is None


def test_valuation_rides_the_engines_own_error_vocabulary(
        client, monkeypatch):
    """The valuation door answers the MODE's own dict — on an empty
    root that is the price-unavailable error, verbatim (the same
    vocabulary the browser's Valuation tab renders)."""
    _no_net(monkeypatch)
    res = client.get("/api/v1/company/PETR4/valuation")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "PETR4"
    assert data["ratios"]["status"] == "error"
    assert "Price unavailable" in data["ratios"]["error"]


def test_the_valuation_door_stays_offline(monkeypatch):
    """[1.0.0.7] openai's P2 — the casca's LOCAL-DATA-ONLY contract was
    contradicted by the mode's diagnosis probe (resolve_company with
    auto_sync=True: the bridge's one-shot network self-heal could fire
    from an API/MCP read). The door passes offline=True — the probe's
    auto_sync rides OFF (the browser page keeps its own self-heal).

    The probe only runs when the PRICE resolves, the financials don't,
    AND a DFP connection is openable — the snapshot is patched to a
    synthetic price and connect_dfp to a dummy so the empty root takes
    exactly that branch (fin_status != ok → the diag → resolve_company)."""
    import skills.cvm.valuation.modes.ratios as rmod
    monkeypatch.setattr(
        rmod, "resolve_snapshot",
        lambda tk: {"ticker": tk, "price": 34.5, "price_date": "2026-12-16",
                    "price_source": "cotahist", "shares": 1e9,
                    "market_cap": 34.5e9, "enterprise_value": 30e9})
    import data_sources.cvm._db as cvmdb
    monkeypatch.setattr(cvmdb, "connect_dfp", lambda **kw: object())
    # [1.0.0.22] THE BRANCH IS FORCED, NEVER ASSUMED (the user's machine
    # reported this pin red: "assert seen" with seen == []): the probe
    # only runs when the engines answer NOTHING (fin_status != ok), and
    # on a machine with synced DFPs the 12 engines answer real rows —
    # the door never reached the probe, so there was no call to record.
    # The empty-root shape the docstring describes is now BUILT: every
    # engine answers None (the empty-root read), on any machine.
    monkeypatch.setattr(rmod, "_safe_call",
                        lambda fn, tk, day: None)
    seen: list = []
    import data_sources.cvm._bridge as bridge

    def _recorder(conn, query, auto_sync=True):
        seen.append(auto_sync)
        return [], ""

    monkeypatch.setattr(bridge, "resolve_company", _recorder)
    import webui.services.public_api as papi
    out = papi.valuation_payload("PETR4")
    assert out.get("ticker") == "PETR4"
    # the probe ran (the price-only branch) and answered offline —
    # auto_sync False, never the network heal.
    assert seen and seen[-1] is False


def test_proventos_answers_the_honest_no_data(client):
    """The agenda door: an unsynced dividends tree answers `no_data`
    with a zero count and an empty list — the casca's LOCAL-ONLY read
    (offline — the page's self-heal never fires from an API call)."""
    res = client.get("/api/v1/company/PETR4/proventos")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "PETR4"
    assert data["status"] == "no_data"
    assert data["count"] == 0
    assert data["events"] == []


# ── macro / mercados / painel ────────────────────────────────────────────────────

def test_macro_carries_the_sync_hint(client):
    """The macro door: an unsynced SGS tree answers the service's own
    `_error` with the sync hint — machine-readable degrade."""
    res = client.get("/api/v1/macro")
    assert res.status_code == 200
    data = res.json()
    assert "_error" in data
    assert "sgs" in data["_error"].lower()


def test_mercados_carries_the_sync_hint(client):
    """[1.0.0.7] The user's ask — "besides macro we should have
    mercados as well": the market-overview door (the synced B3 indices
    cross-walk). An unsynced index tree answers the service's own
    degrade — machine-readable, never a 500."""
    res = client.get("/api/v1/mercados")
    assert res.status_code == 200
    data = res.json()
    assert ("_error" in data) or ("status" in data)


def test_financeiro_answers_the_honest_degrade(client, monkeypatch):
    """[1.0.0.7] The company trio's financeiro door: the Financeiro
    tab's own overview payload, degrading honestly on an empty root
    (never a 500) — the same builder the MCP `financeiro` tool serves."""
    _no_net(monkeypatch)
    res = client.get("/api/v1/company/PETR4/financeiro")
    assert res.status_code == 200
    data = res.json()
    assert data["ticker"] == "PETR4"
    # the payload's own degrade vocabulary rides through untouched
    assert isinstance(data, dict) and len(data) >= 1


def test_painel_serves_the_digest(client, monkeypatch):
    """The painel door: the 🕰️ digest (groups) + the trimmed KPI row —
    the honest degrade states ride through (the live-KPI chain is
    patched to its own missing-keys answer, the suite's convention)."""
    _no_net(monkeypatch)
    res = client.get("/api/v1/painel")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert isinstance(data["digest"], dict)
    assert isinstance(data["digest"]["groups"], list)
    assert isinstance(data["kpis"], list)
    assert data["kpis"]                # the row answers its labels/values


def test_the_painel_door_is_read_only_by_default(client, monkeypatch):
    """[1.0.0.12] claude's P2 — the old door stamped painel.last_visit
    on every read: a poller (or a cross-site <img>) advanced the stamp
    and the user's next browser visit answered an EMPTY "since last
    visit" digest. The API read is now an OBSERVATION by default (the
    stamp never moves); ?mark_visit=1 opts a consumer into the
    visitor's stamping read (the browser page's own behavior)."""
    _no_net(monkeypatch)
    from webui.services.settings import settings_service
    svc = settings_service()
    svc.update({"painel.last_visit": "2026-12-01T08:00"})

    res = client.get("/api/v1/painel")
    assert res.status_code == 200
    # the observation read: the stamp is UNTOUCHED
    assert svc.get("painel.last_visit") == "2026-12-01T08:00"

    # the explicit visit read: the stamp advances
    res2 = client.get("/api/v1/painel?mark_visit=1")
    assert res2.status_code == 200
    stamp = svc.get("painel.last_visit")
    assert stamp and stamp != "2026-12-01T08:00"


def test_the_painel_mark_visit_param_takes_the_bool_spellings(
        client, monkeypatch):
    """[1.0.0.19] claude 2's 1.0.0.18 P3 — the door declared mark_visit
    as int, so the documented ?mark_visit=true spelling answered the
    boundary's own 422 (only the integer forms parsed — and worse,
    ?mark_visit=2 wore a truthy int as a visit). The repo's own
    query-param convention (webui/routes/sync.py's `force: bool =
    False`) owns the gate now: true/false (case-insensitive) and 1/0
    all parse; a value that is not a boolean spelling keeps the 422;
    the no-param default stays the read-only observation."""
    _no_net(monkeypatch)
    from webui.services.settings import settings_service
    svc = settings_service()

    def _rearm():
        svc.update({"painel.last_visit": "2026-12-01T08:00"})

    _rearm()
    # the FALSE spellings never move the stamp (the observation read)
    for q in ("?mark_visit=false", "?mark_visit=0",
              "?mark_visit=FALSE", "?mark_visit=False"):
        res = client.get("/api/v1/painel" + q)
        assert res.status_code == 200, q
        assert svc.get("painel.last_visit") == "2026-12-01T08:00", q

    # the TRUE spellings opt into the visitor's stamping read
    for q in ("?mark_visit=true", "?mark_visit=TRUE", "?mark_visit=1"):
        res = client.get("/api/v1/painel" + q)
        assert res.status_code == 200, q
        assert svc.get("painel.last_visit") != "2026-12-01T08:00", q
        _rearm()

    # a value that is not a boolean spelling keeps the boundary's 422
    for q in ("?mark_visit=2", "?mark_visit=sim"):
        res = client.get("/api/v1/painel" + q)
        assert res.status_code == 422, q


# ── emprestimos ──────────────────────────────────────────────────────────────

def test_lending_payload_carries_both_chart_configs(monkeypatch):
    """[1.0.0.18] openai's P2-D — the machine surface's own twin: the
    1.0.0.17 docstring (and MCP.md) promised the Contratos × Ratio
    chart rode the lending payload, but `lending_payload()` still
    `break`-ed after the FIRST chart section — the WebUI mounted both
    twins while REST/MCP consumers saw Cotação × PM × Taxa only. The
    payload now carries `charts` (EVERY chart config, page order) with
    `chart` kept as the first for the pre-1.0.0.18 readers."""
    from webui.services import public_api as pa

    class _FakeSvc:
        def lending(self, tk):
            return {
                "status": "ok",
                "kpis": [{"label": "Σ contratos", "value": "10"}],
                "rows": [{"date": "17/12/2026", "contracts": 10}],
                "sections": [
                    {"type": "chart", "title": "Cotação × PM × Taxa",
                     "chart_data": {"type": "line",
                                    "label": "Cotação × PM × Taxa"}},
                    {"type": "table", "title": "rows",
                     "columns": [], "rows": []},
                    {"type": "chart", "title": "Contratos × Ratio",
                     "chart_data": {"type": "bar",
                                    "label": "Contratos × Ratio"}},
                ],
            }

    monkeypatch.setattr(pa, "_svc", lambda svc_cls: _FakeSvc())
    out = pa.lending_payload("petr4")
    # BOTH configs ride, in page order — the twin is no longer the
    # docstring's own ghost
    labels = [c.get("label") for c in out["charts"]]
    assert labels == ["Cotação × PM × Taxa", "Contratos × Ratio"]
    # the first stays under `chart` for the pre-1.0.0.18 readers
    assert out["chart"]["label"] == "Cotação × PM × Taxa"
    # the table section never joins the chart list (the type gate holds)
    assert len(out["charts"]) == 2

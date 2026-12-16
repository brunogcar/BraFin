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
    import webui.services.home as homemod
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
    assert data["version"] == "1.0.0.6"
    assert isinstance(data["data_root"], str) and data["data_root"]
    db = data["database"]
    assert db["status"] in ("ok", "warn", "fail")
    assert set(db["summary"]) == {"ok", "warn", "fail", "total"}


def test_the_v1_surface_is_documented_in_the_openapi(client):
    """The casca IS the documented surface: every /api/v1 route rides
    the app's OpenAPI schema (the /docs contract an agent reads)."""
    res = client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    for path in ("/api/v1/health", "/api/v1/quote/{ticker}",
                "/api/v1/company/{ticker}",
                "/api/v1/company/{ticker}/valuation",
                "/api/v1/company/{ticker}/proventos",
                "/api/v1/macro", "/api/v1/painel"):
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


# ── macro / painel ────────────────────────────────────────────────────────────

def test_macro_carries_the_sync_hint(client):
    """The macro door: an unsynced SGS tree answers the service's own
    `_error` with the sync hint — machine-readable degrade."""
    res = client.get("/api/v1/macro")
    assert res.status_code == 200
    data = res.json()
    assert "_error" in data
    assert "sgs" in data["_error"].lower()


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

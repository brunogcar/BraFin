"""tests/webui/test_sync_registry.py — [1.0.0.7] THE REGISTRY'S OWN
CONTRACTS (deepseek's 1.0.0.6 P2-verify, landed).

The 1.0.0.6 round registered four B3 sources (trades, after-hours,
b3-index, b3-isin) with kwargs the dispatcher splats into the engines.
openai verified the signatures matched; these pins keep them matched:

  - SIGNATURE-LEVEL: every registry entry's module imports, its function
    exists, its kwargs_fn answers a dict, and `sync_fn(**kwargs)` BINDS
    (inspect.signature.bind — a TypeError here is the exact
    signature-mismatch the review feared, caught without executing any
    engine or touching any network);
  - COVERAGE: every registry key rides the Sync page's status table —
    either the freshness walk already probes it or the registry-union
    arm appends it (a key in NEITHER is unreachable from the UI: no
    row, no button — the 1.0.0.6 blind spot, now pinned shut).
"""
from __future__ import annotations

import importlib
import inspect

from skills._base.sync_guard import _SYNC_REGISTRY


def test_every_registry_entry_dispatches_with_its_own_kwargs():
    """[1.0.0.7] The signature-level walk: for EVERY registry key (the
    29 the sync page serves), the module imports, the function exists,
    and the kwargs the dispatcher would splat actually BIND to the
    function's signature (no engine executes — the bind is the type
    check)."""
    # [1.0.0.9] the EXACT count (deepseek P3-5 — the old >= 20 let an
    # unrelated entry drop without failing): 30 sources, the
    # 1.0.0.9 lending_balance included.
    assert len(_SYNC_REGISTRY) == 30, sorted(_SYNC_REGISTRY)
    for source, entry in sorted(_SYNC_REGISTRY.items()):
        module_path, fn_name, kwargs_fn = entry
        mod = importlib.import_module(module_path)          # imports clean
        fn = getattr(mod, fn_name)                          # the fn exists
        assert callable(fn), (source, fn_name)
        kwargs = kwargs_fn(2026, 2025, None, "trace-x")    # the 4-arg call
        assert isinstance(kwargs, dict) and kwargs, source
        # the BIND is the contract: a mismatched kwarg raises TypeError
        # here — exactly the failure the dispatcher would hit mid-sync
        try:
            inspect.signature(fn).bind(**kwargs)
        except TypeError as e:
            raise AssertionError(
                f"registry '{source}' kwargs {kwargs} do not bind to "
                f"{module_path}.{fn_name}: {e}") from e


def test_the_b3_family_dispatches_the_exact_tables():
    """The 1.0.0.6 additions' own kwargs, pinned by name: the CSV-bulk
    family carries its table, b3-index/b3-isin ride the plain force
    (and the [1.0.0.8] BDI-only trio joins the same pin)."""
    for source, table in (("b3-api-instruments", "instruments"),
                           ("b3-api-trades", "trades"),
                           ("b3-api-after-hours", "after_hours"),
                           ("b3-api-derivatives", "derivatives"),
                           ("b3-api-instruments-derivatives", "instruments_derivatives"),
                           ("b3-api-instrument-registration", "instrument_registration"),
                           ("b3-api-lending", "lending"),
                           ("b3-api-lending-balance", "lending_balance")):
        entry = _SYNC_REGISTRY.get(source)
        assert entry, source
        _, _, kwargs_fn = entry
        kwargs = kwargs_fn(2026, 2025, None, "t")
        assert kwargs.get("table") == table, (source, kwargs)
        assert kwargs.get("force") is True, source


def test_the_bulk_dispatch_rides_the_per_source_force():
    """[1.0.0.10] THE BULK DISPATCH'S THIRD ELEMENT — b3_dividends
    rides force=False (the engine's own INCREMENTAL semantics: issuers
    fresh within 24h are skipped, the __bulk_run__ marker stamps the
    source; the user's report — the bulk walk "never ends" — a
    same-day re-click re-fetching the whole universe was the point);
    bridge keeps force=True (its walk is a local-file relink)."""
    from webui.services.sync import _BULK_SYNC
    assert _BULK_SYNC["b3_dividends"][2] is False    # incremental
    assert _BULK_SYNC["bridge"][2] is True           # local relink


def test_every_registry_key_rides_the_sync_page_table():
    """[1.0.0.7 → 1.0.0.9 openai P3 #8] THE COVERAGE PIN, AGAINST THE
    REAL ROWS: the old pin built the table's key set as
    fresh ∪ registry and asked whether the registry was a subset —
    true by construction, forever (it could never catch a regression
    in _status_rows itself). The pin now drives the route's OWN row
    builder and asserts every registry key appears in the ACTUAL
    served rows — a dropped row, a broken union arm, a renamed key
    all die HERE."""
    from webui.routes.sync import _status_rows
    from webui.services.sync import syncable_sources
    rows = _status_rows()
    served = {r["source"] for r in rows}
    registry_keys = set(syncable_sources())
    missing = registry_keys - served
    assert not missing, (
        f"registry keys with no status row: {sorted(missing)} — a "
        f"source the Sync page can trigger but never shows")

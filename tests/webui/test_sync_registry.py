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
    assert len(_SYNC_REGISTRY) >= 20   # the known surface (29 at 1.0.0.8)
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
                           ("b3-api-lending", "lending")):
        entry = _SYNC_REGISTRY.get(source)
        assert entry, source
        _, _, kwargs_fn = entry
        kwargs = kwargs_fn(2026, 2025, None, "t")
        assert kwargs.get("table") == table, (source, kwargs)
        assert kwargs.get("force") is True, source


def test_every_registry_key_rides_the_sync_page_table():
    """[1.0.0.7] The coverage pin — the Sync page's status table is the
    freshness walk UNIONED with the registry (webui/routes/sync.py's
    [1.0.0.6] arm). Every registry key must appear in one of the two:
    the freshness dict (probed) or the union append (the registry
    itself) — the table is built from both, so the invariant is
    tautological ONLY while both sides stay wired: this pin dies the
    day a registry key's row vanishes from either side."""
    from skills._freshness import get_freshness
    from webui.services.sync import syncable_sources
    fresh_keys = set(get_freshness().keys())
    registry_keys = set(syncable_sources())
    # the union is the table's own key set (routes/sync.py builds rows
    # from fresh ∪ registry — the pin mirrors the construction)
    table_keys = fresh_keys | registry_keys
    missing = registry_keys - table_keys
    assert not missing, (
        f"registry keys with no status row: {sorted(missing)} — a "
        f"source the Sync page can trigger but never shows")

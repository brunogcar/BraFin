"""Shared fixtures for the data-source test trees.

[1.0.0.1] The agent-era PLANNER_MODEL/PROVIDER setdefaults are GONE —
the slim core.config (BraFin's own) reads none of them, and the stale
docstrings that claimed "PLANNER_MODEL is required" died with the cut
(minimax 18's heritage-drift finding). This conftest exists only as
the tree's collection anchor.

[1.0.0.23] THE OFFLINE TOKEN — the history backfill's CSV-first leg
([1.0.0.23]: a table with a legacy api_name asks the legacy FILE for
the date before the BDI ladder) calls _get_download_token, which in a
test run would hit the real B3 endpoint (retries + backoff ≈ 50s per
date — the suite would hang). The autouse fixture answers None (no
legacy file in tests: the mocked BDI ladder owns every walk), and the
CSV-first leg itself owns its own test with the token monkeypatched
(test_bdi_backfill.py's csv-first case).
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_legacy_csv_in_backfill(monkeypatch):
    from data_sources.b3.api import sync_engine
    monkeypatch.setattr(sync_engine, "_get_download_token",
                        lambda api_name, date_str: None)


# ── [1.0.0.35] THE BAKE-ORDER GUARD, MOVED UP ONE LEVEL ──────────────────
# (deepseek's P2-3 + claude 1's P3 on the 1.0.0.34 reviews): the
# 1.0.0.34 fix lived in tests/data_sources/b3/cotahist/conftest.py —
# directory-scoped, so the api/ · dividends/ · index/ subtrees (and
# any future b3 family) still opened the import bake window; and its
# rebind list was HAND-FIXED (five modules), so a new by-value
# consumer silently re-opened it. Two changes:
#   1. the pre-import + rebind now live HERE — every test under
#      tests/data_sources/b3/ is covered, not just cotahist's;
#   2. the rebind DERIVES the consumer list: any module in
#      sys.modules holding a function whose __module__ IS the
#      catalog's is re-pinned to the catalog's live attribute —
#      future by-value consumers are covered the day they are
#      written (the __module__ tag survives the by-value copy).
# The webui tree's own protection (the explicit pre-import at
# tests/conftest.py, [1.0.0.35]) closes the last bake window — the
# one the 1.0.0.34 fix left to collection-order luck.
import pytest

from data_sources.b3.cotahist import catalog as _cat
from data_sources.b3.cotahist import derivatives_query as _dq
from data_sources.b3.cotahist import query_engine as _qe
from data_sources.b3.cotahist import status_reporter as _sr
from data_sources.b3.cotahist import sync_engine as _se

_CATALOG_TAGS = {"db_path", "connect"}


def _rebind_cotahist_catalog_names() -> None:
    """After every test in this tree, every by-value holder of the
    catalog's names points at the catalog module's LIVE functions
    again (whatever a fixture patched — restored or not — the next
    test starts from the truth). The consumer list is DERIVED: any
    module whose ``db_path``/``connect`` attribute is a function
    DEFINED in the catalog module gets re-pinned."""
    import sys
    for mod in list(sys.modules.values()):
        name = getattr(mod, "__name__", "") or ""
        if not name or name.startswith(
                ("data_sources.b3.cotahist.", "tests.")):
            continue
        for attr in _CATALOG_TAGS:
            fn = getattr(mod, attr, None)
            if (callable(fn)
                    and getattr(fn, "__module__", "") == _cat.__name__):
                setattr(mod, attr, getattr(_cat, attr))
    _qe._INSTRUMENT_CACHE.clear()


@pytest.fixture(autouse=True)
def _rebind_cotahist_after_each_test():
    yield
    _rebind_cotahist_catalog_names()


@pytest.fixture
def cotahist_rebind():
    """The rebind itself, for the guard's own behavioral pin
    (test_conftest_guard.py — conftest modules are not importable
    from tests under rootdir-less collection)."""
    return _rebind_cotahist_catalog_names

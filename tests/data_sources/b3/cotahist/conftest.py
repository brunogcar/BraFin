"""tests/data_sources/b3/cotahist/conftest.py — [1.0.0.34] THE
BAKE-ORDER WART, FIXED AT THE SOURCE.

Both 1.0.0.33 reviews flagged the batch-order wart (a partial
selection of tests/data_sources/b3 leaves test_v2116 and the ratios
chain red while the full suite passes) and both prescribed the same
shape: fix the ISOLATION, never the ordering. Root cause, reproduced
minimally: the cotahist_db fixtures patch ``catalog.db_path`` /
``catalog.connect`` and then patch ``query_engine.connect`` /
``query_engine.db_path`` with the SAME monkeypatch — all restored at
teardown. But ``query_engine`` (and sync_engine · status_reporter ·
derivatives_query) import those names BY VALUE at module load, and
the module's FIRST import in a fresh process happens INSIDE a test
whose fixture already patched catalog — the import bakes the MOCK
into ``query_engine.db_path`` forever (the undo restores catalog's
attribute; it can never reach the baked copy), and the
``query_engine.db_path`` patch then records THE MOCK as its
"original", so the undo "restores" the mock. The full suite passes
only because tests/webui (first in testpaths) imports query_engine
before any b3 fixture runs — import order as an accident of
collection.

The fix, both halves:
  1. IMPORT-TIME PRE-IMPORT — every by-value consumer of the
     cotahist catalog's names is imported HERE, before any test in
     this tree can patch the catalog (the bake window never opens);
  2. THE AROUSE REBIND (belt) — after every test in this tree, the
     by-value names are re-pinned to the catalog module's LIVE
     functions, so no fixture's leftover (or a future patch shape
     this file doesn't know) can escape the tree. The instrument
     cache clears with them (the classification is the victim class
     the reviews actually saw).
"""
from __future__ import annotations

import pytest

# 1. the pre-import: the bake window never opens in this tree
from data_sources.b3.cotahist import catalog as _cat
from data_sources.b3.cotahist import derivatives_query as _dq
from data_sources.b3.cotahist import query_engine as _qe
from data_sources.b3.cotahist import status_reporter as _sr
from data_sources.b3.cotahist import sync_engine as _se


@pytest.fixture(autouse=True)
def _rebind_cotahist_catalog_names():
    """2. the rebind: after every test, the by-value consumers point
    at the catalog module's LIVE functions again (whatever a fixture
    patched — restored or not — the next test starts from the
    truth)."""
    yield
    _qe.db_path = _cat.db_path
    _qe.connect = _cat.connect
    _se.connect = _cat.connect
    _sr.connect = _cat.connect
    _sr.db_path = _cat.db_path
    _dq.connect = _cat.connect
    _qe._INSTRUMENT_CACHE.clear()

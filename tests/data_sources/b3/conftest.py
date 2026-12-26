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
#
# ── [1.0.0.36] THE REBIND'S OWN TWO HOLES, CLOSED ────────────────────────
# (deepseek's P2-2 + openai's P2-3 + z.ai's P2-2, all three on the
# 1.0.0.35 reviews — z.ai RAN the probe: "the scan re-pins nothing
# in the exact bake scenario it exists for, and its behavioral pin
# passes vacuously"):
#   1. the 1.0.0.35 scan skipped EVERY module under
#      ``data_sources.b3.cotahist.`` — the prefix that contains the
#      four by-value consumers the guard EXISTS to re-pin
#      (query_engine · sync_engine · status_reporter · derivatives_
#      query). Only the catalog module itself is skipped now.
#   2. a mock baked inside a patch window carries the FIXTURE's
#      __module__, invisible to any __module__ scan — the four KNOWN
#      consumers are re-pinned UNCONDITIONALLY after every test
#      (whatever their attribute currently holds), and the derived
#      scan covers every other attribute whose function was defined
#      in the catalog (aliases like ``_db_path`` included — the
#      1.0.0.35 scan checked only the two canonical names).
# The guard's own behavioral pin was rewritten with it: it asserts
# AFTER the patch window has closed (the 1.0.0.35 pin ran while the
# mock was still live — both sides of every assertion were the same
# object, vacuously green), and its synthetic consumer lives OUTSIDE
# the tests.* namespace the scan excludes.
import pytest

from data_sources.b3.cotahist import catalog as _cat
from data_sources.b3.cotahist import derivatives_query as _dq
from data_sources.b3.cotahist import query_engine as _qe
from data_sources.b3.cotahist import status_reporter as _sr
from data_sources.b3.cotahist import sync_engine as _se

# [1.0.0.37] THE SCAN'S OWN WARNINGS ARE NOT FINDINGS (the user's own
# report — 2226 warnings on a green 1.0.0.36 run): the derived scan
# getattr()s EVERY attribute of EVERY loaded module, and modules with
# lazy deprecated attributes (typing.io · typing.re) WARN on access —
# 2,2xx warnings per run that said nothing about the tree. The scan
# runs under a warnings filter that ignores DeprecationWarning: the
# rebind is a test-support pass over arbitrary module state, not a
# consumer of deprecated APIs — a real finding belongs to the test
# that read the attribute, not to the sweep that touched it.
import warnings as _warnings

# the KNOWN by-value consumers — re-pinned unconditionally (a baked
# mock's __module__ is the fixture's, so no scan can see it).
# [1.0.0.40] the re-pin covers EVERY _ORIGINALS name on the four
# consumers (deepseek P3-4) — the old {"db_path", "connect"} tag
# list was narrower than the "unconditionally" the docstring
# promised.
_COTAHIST_CONSUMERS = (_qe, _se, _sr, _dq)

# [1.0.0.39] THE ORIGINALS, CAPTURED AT THIS CONFTEST'S IMPORT
# (claude 1's P1 on the 1.0.0.38 reviews, RAN its repro: the rebind
# used to read the catalog's CURRENT attribute at teardown — when a
# fixture's monkeypatch was still applied at that moment (fixture
# finalization order is not a contract), the rebind re-pinned THE
# MOCK into every consumer for the rest of the process, and the
# next b3 test opened another test's cotahist.db ("no such table:
# cotahist" bursts in test_carteira). The originals are captured
# HERE, before any fixture can patch anything: the rebind converges
# to the TRUE functions no matter what order the patches close in —
# a mock can never ride the rebind, and a properly-closed patch
# makes the rebind a no-op (the catalog already holds the original).
_ORIGINALS = {k: v for k, v in vars(_cat).items()
              if callable(v)
              and getattr(v, "__module__", "") == _cat.__name__}


def _rebind_cotahist_catalog_names() -> None:
    """After every test in this tree, every by-value holder of the
    catalog's names points at the catalog's ORIGINAL functions again
    (captured at this conftest's import — see _ORIGINALS above: the
    LIVE attribute was the 1.0.0.36–38 rule and it re-pinned whatever
    a still-open patch window happened to hold, the intermittent
    cross-test db bleed the reviews caught). Two halves:
    · the DERIVED scan: every module attribute whose function was
      DEFINED in the catalog module (the __module__ tag survives a
      by-value import — future consumers and aliased names are
      covered the day they are written);
    · the EXPLICIT list: the four known consumers re-pinned
      UNCONDITIONALLY — a mock baked by a reload inside a patch
      window carries the fixture's __module__ and is invisible to
      any scan."""
    import sys
    with _warnings.catch_warnings():
        # the sweep getattr()s arbitrary module state — a deprecated
        # lazy attribute (typing.io) warning belongs to nobody here
        _warnings.simplefilter("ignore", DeprecationWarning)
        for mod in list(sys.modules.values()):
            name = getattr(mod, "__name__", "") or ""
            if (not name or name.startswith("tests.")
                    or name == _cat.__name__):
                continue
            try:
                attrs = list(vars(mod))
            except TypeError:
                continue
            for attr in attrs:
                if attr.startswith("__"):
                    continue
                try:
                    fn = getattr(mod, attr)
                except Exception:
                    continue
                if (callable(fn)
                        and getattr(fn, "__module__", "") == _cat.__name__):
                    # rebind by the FUNCTION'S OWN name, not the holder's
                    # alias (``from ... import ensure_derivatives_schema
                    # as _ensure_deriv_schema`` — the alias is exactly the
                    # by-value shape the scan exists to follow); the
                    # target is the CAPTURED ORIGINAL, never the
                    # catalog's current attribute (a mock must never
                    # ride this sweep)
                    live = _ORIGINALS.get(fn.__name__)
                    if live is not None and live is not fn:
                        setattr(mod, attr, live)
    for mod in _COTAHIST_CONSUMERS:
        # [1.0.0.40] EVERY captured catalog name, not just the two
        # canonical tags (deepseek P3-4: the docstring promised
        # "re-pinned UNCONDITIONALLY" but the loop walked only
        # {"db_path", "connect"} — a mock baked under another catalog
        # name (ensure_schema, ensure_derivatives_schema, …) on one of
        # the four consumers was restored by NEITHER half). One guard:
        # an attribute the consumer DEFINED ITSELF (its own
        # __module__) is not a catalog pin and is left alone — the
        # unconditional half rebinds imports and mocks, never the
        # consumer's own functions.
        for attr, original in _ORIGINALS.items():
            if not hasattr(mod, attr):
                continue
            fn = getattr(mod, attr)
            if getattr(fn, "__module__", "") == mod.__name__:
                continue          # the consumer's OWN function of that name
            if fn is not original:
                setattr(mod, attr, original)
    _qe._INSTRUMENT_CACHE.clear()


@pytest.fixture(autouse=True)
def _rebind_cotahist_around_each_test():
    """[1.0.0.36] Before AND after every test: the before-half makes
    the guard immune to fixture-teardown ordering (a monkeypatch's
    catalog restore may land before this conftest's teardown — the
    next test would inherit the stale pin); the after-half is the
    original contract (whatever a test baked, the next one starts
    from the truth)."""
    _rebind_cotahist_catalog_names()
    yield
    _rebind_cotahist_catalog_names()


@pytest.fixture
def cotahist_rebind():
    """The rebind itself, for the guard's own behavioral pin
    (test_conftest_guard.py — conftest modules are not importable
    from tests under rootdir-less collection)."""
    return _rebind_cotahist_catalog_names

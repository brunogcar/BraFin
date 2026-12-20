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

"""tests/conftest.py — [1.0.0.3] THE ROOT-LEVEL CONFTEST.

The review of 1.0.0.2's finding: the [1.0.0.2] autouse env guard lived
in tests/webui/conftest.py — but pytest.ini's testpaths collect FOUR
trees (tests/webui, tests/data_sources/cvm/vlmo, tests/data_sources/b3,
tests/skills/b3) and only the webui tree inherited the fixture. The
guard's own docstring claimed it cleared the variable for "every
collected test" — narrower than that in truth. It lives HERE now: the
root conftest's autouse fixtures run for every test pytest collects
under tests/, whichever tree it came from — the claim and the scope
are the same thing again.

[1.0.0.4] THE IMPORT-TIME PURGE rides above the fixture: the user's own
Windows run broke the config-default pin with the poison arriving
BEFORE any fixture could run — cfg is an IMPORT-TIME singleton (the
first import of core.config constructs it from whatever the process
environment carries, and collection imports the module long before the
first test's setup), so a machine-wide DATABASE_ROOT set for the parent
agent project (observed: D:\\mcp\\agent\\memory_db) baked the AGENT's
data root into cfg and the per-test delenv below only cleaned up
afterward. The purge at THIS file's import time — pytest imports the
root conftest before any test module — makes the bake deterministic
on every machine; the subprocess pin in tests/webui/test_engines.py
reruns the config-default test with the poison variable planted and
proves the guard holds process-wide.

(The agent era's parent conftest — the dependency guard the webui
docstring used to reference — died with the cut; this file is its
first BraFin-native successor, born for the env guard alone. Keep it
MINIMAL: anything a single tree needs belongs in that tree's own
conftest; what belongs here is what every collected test needs.)
"""
from __future__ import annotations

import os

import pytest

# ── [1.0.0.4] THE IMPORT-TIME PURGE ──────────────────────────────────────────
# Runs the moment pytest loads this conftest — BEFORE any test module
# (and therefore before the first import of core.config) — so the
# config singleton bakes from the documented defaults, whatever the
# shell carries. Tests that deliberately exercise the knobs set them in
# their own bodies; the autouse fixture below keeps the runtime reads
# clean per test.
for _var in ("DATABASE_ROOT", "WEBUI_DATA_ROOT"):
    os.environ.pop(_var, None)

# ── [1.0.0.5] THE .ENV NEUTRALIZATION — the purge's missing half ─────────────
# The 1.0.0.4 purge cleaned the PROCESS environment — but the user's own
# Windows run still failed BOTH pins: core.config re-loads the repo's own
# .env (override=True — the machine's APP-level contract, kept) at ITS
# import, so a repo-local line (the observed machine carried a
# DATABASE_ROOT=D:/mcp/agent/memory_db leftover in its .env) re-inserted
# the poison AFTER the purge and cfg baked the agent's root again. The
# .env stays the machine's own file for the APP; the SUITE is hermetic
# instead: the loader is neutralized HERE, before any test module — and
# therefore before the first core.config import — can read the file.
# The pin lives in tests/webui/test_engines.py (the poison-file test).
import dotenv as _dotenv


def _hermetic_load_dotenv(*_args, **_kwargs):
    """A no-op stand-in: the suite never reads the machine's .env."""
    return False


_dotenv.load_dotenv = _hermetic_load_dotenv


@pytest.fixture(autouse=True)
def _isolate_database_root_env(monkeypatch):
    """[1.0.0.2 → root 1.0.0.3 → both knobs 1.0.0.4] THE SUITE-WIDE
    DATA-ROOT ENV GUARD (the 1.0.0.2 review's P1): WEBUI_DATA_ROOT
    beats EVERY patched cfg.database_root — the ONE resolver chain
    reads the env var first — so an ambient export (the committed
    .env's live agent path among them, or any shell export) silently
    bypassed every fixture that only patched cfg: sector_root, client,
    svc, fake_ddm… each rode the machine's real data root instead of
    its temporary one.

    [1.0.0.4] DATABASE_ROOT joins the sweep — the import-time
    singleton's OWN knob (the poison observed on the user's machine:
    a machine-wide DATABASE_ROOT from the parent agent project baked
    the agent's memory_db into cfg before any fixture ran). The
    fixture keeps the RUNTIME reads clean per test; the import-time
    purge above keeps the BAKE clean for the whole process — the
    dedicated tests that deliberately exercise either knob set it
    explicitly in the test body (a later monkeypatch.setenv wins over
    this delenv)."""
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("DATABASE_ROOT", raising=False)


# [1.0.0.35] THE EXPLICIT PRE-IMPORT (deepseek's P2-3, second half):
# tests/webui's own cotahist_db fixture patches the catalog, and the
# by-value consumers (query_engine · sync_engine · status_reporter ·
# derivatives_query) must be imported BEFORE any patch window opens —
# the full suite only passed because collection order (tests/webui
# first) happened to import them first. The accident is now a
# contract: the session root imports the cotahist family BEFORE the
# first test runs, so no fixture in ANY tree can bake a mock into a
# consumer's module-level name.
from data_sources.b3.cotahist import catalog as _catalog  # noqa: F401
from data_sources.b3.cotahist import query_engine as _query_engine  # noqa: F401
from data_sources.b3.cotahist import sync_engine as _sync_engine  # noqa: F401
from data_sources.b3.cotahist import status_reporter as _status_reporter  # noqa: F401
from data_sources.b3.cotahist import derivatives_query as _derivatives_query  # noqa: F401

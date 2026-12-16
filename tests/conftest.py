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

(The agent era's parent conftest — the dependency guard the webui
docstring used to reference — died with the cut; this file is its
first BraFin-native successor, born for the env guard alone. Keep it
MINIMAL: anything a single tree needs belongs in that tree's own
conftest; what belongs here is what every collected test needs.)
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_database_root_env(monkeypatch):
    """[1.0.0.2 → moved to the root 1.0.0.3] THE SUITE-WIDE DATA-ROOT
    ENV GUARD (the 1.0.0.2 review's P1): WEBUI_DATA_ROOT beats EVERY
    patched cfg.database_root — the ONE resolver chain reads the env
    var first — so an ambient export (the committed .env's live agent
    path among them, or any shell export) silently bypassed every
    fixture that only patched cfg: sector_root, client, svc, fake_ddm…
    each rode the machine's real data root instead of its temporary
    one.

    The guard clears the env var for EVERY collected test (the ROOT
    conftest runs it for all four testpaths trees — webui, vlmo, b3,
    skills), before any fixture body; the dedicated tests that
    deliberately exercise WEBUI_DATA_ROOT set it explicitly in the
    test body (a later monkeypatch.setenv wins over this delenv)."""
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)

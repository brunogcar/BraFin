"""core/config.py — BraFin's slim configuration (the §4.7 compat package).

[1.0.0.0 THE CUT] The agent repo's core.config carried the whole agent
surface (models, MCP, workflows — 213 importers there) and REQUIRED
PLANNER_MODEL at import. BraFin keeps the import PATH (``from
core.config import cfg`` — the call sites in the moving trees:
webui/ports.py's seam + data_sources/_base/catalog.py's lazy root
resolution) but the config itself is the SPINOFF.md §6 Phase-1 contract:
a slim, pinned attribute surface, NO agent fields, NO PLANNER_MODEL.

[1.0.0.1 THE NAME IS THE PRODUCT'S OWN] the data-root attribute is
``cfg.database_root`` (the user's ask — the agent heritage name
``memory_root`` died with the rename): read from the ``DATABASE_ROOT``
env var (.env), defaulting to BraFin's ``<repo>/database``. A RELATIVE
value is absolutized against the repo root HERE — the one place — so the
launcher's normalization can never be undone by this module's own second
``load_dotenv`` (openai/claude P2: run.py absolutized, core.config
re-loaded .env with override=True and put the relative string back).

The surface the moving trees actually read (measured):
  - ``cfg.database_root`` — the data root the ONE resolver chain
    (data_sources/_base/catalog.resolve_data_root()) falls back to when
    WEBUI_DATA_ROOT is unset.

.env loading rides the same convention the agent owned: loaded once at
import time, ``override=True`` (the Windows env-var shadowing fix — a
``DATABASE_ROOT`` / ``WEBUI_DATA_ROOT`` line in .env beats the process
environment), the .env searched from the repo root (this file's
parent's parent).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _absolutize(raw: str) -> Path:
    """A relative data-root value rides the REPO root, not the cwd —
    the one normalization every consumer shares (launcher, tests,
    uvicorn children). Windows drive paths ('D:/...') are absolute
    already; a bare 'database' means <repo>/database."""
    p = Path(raw)
    if not p.is_absolute():
        p = _REPO_ROOT / p
    return p.resolve()


# ── .env: loaded BEFORE the class is constructed (the import-time
# contract the old config owned — every consumer below, catalog's
# resolve_data_root() included, reads the merged env afterwards).
_ENV_FILE = _REPO_ROOT / ".env"
if _ENV_FILE.is_file():
    load_dotenv(_ENV_FILE, override=True)


class Config:
    """BraFin's pinned config surface (slim on purpose — a new attribute
    is a conscious decision: document it in SPINOFF.md §4.7 first)."""

    def __init__(self) -> None:
        self.repo_root = _REPO_ROOT
        # database_root: the product's OWN name ([1.0.0.1] — the agent's
        # memory_root heritage is gone). The DEFAULT is BraFin's
        # database/ (§5's rename); a relative DATABASE_ROOT value is
        # absolutized against the repo root. WEBUI_DATA_ROOT (the .env
        # knob) still beats this through the ONE resolver chain —
        # data_sources/_base/catalog.resolve_data_root().
        _db = os.environ.get("DATABASE_ROOT", "").strip()
        self.database_root = _absolutize(_db) if _db else _REPO_ROOT / "database"

    # The old config's .get() surface — kept because callers may treat
    # cfg as a mapping-ish read (defaults answered, never raises).
    def get(self, key: str, default=None):
        return getattr(self, key, default)


cfg = Config()

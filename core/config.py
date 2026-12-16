"""core/config.py — BraFin's slim configuration (the §4.7 compat package).

[1.0.0.0 THE CUT] The agent repo's core.config carried the whole agent
surface (models, MCP, workflows — 213 importers there) and REQUIRED
PLANNER_MODEL at import. BraFin keeps the import PATH (``from
core.config import cfg`` — the 15 call sites in the moving trees:
webui/ports.py's seam + data_sources/_base/catalog.py's lazy root
resolution) but the config itself is the SPINOFF.md §6 Phase-1 contract:
a slim, pinned attribute surface, NO agent fields, NO PLANNER_MODEL.

The surface the moving trees actually read (measured, v2.2.2.6 closure):
  - ``cfg.memory_root`` — the agent's MEMORY_ROOT semantics, DEFAULTING
    to BraFin's ``<repo>/database`` (§5's rename — the data root the
    ONE resolver chain falls back to when WEBUI_DATA_ROOT is unset).

.env loading rides the same convention the agent owned: loaded once at
import time, ``override=True`` (the Windows env-var shadowing fix — a
``WEBUI_DATA_ROOT`` line in .env beats the process environment), the
.env searched from the repo root (this file's parent's parent).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent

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
        # memory_root: the agent-repo heritage name; the DEFAULT is
        # BraFin's database/ (§5's rename). WEBUI_DATA_ROOT (the .env
        # knob) still beats this through the ONE resolver chain —
        # data_sources/_base/catalog.resolve_data_root().
        _mem = os.environ.get("MEMORY_ROOT", "").strip()
        self.memory_root = Path(_mem) if _mem else _REPO_ROOT / "database"

    # The old config's .get() surface — kept because callers may treat
    # cfg as a mapping-ish read (defaults answered, never raises).
    def get(self, key: str, default=None):
        return getattr(self, key, default)


cfg = Config()

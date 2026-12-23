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
the agent-era name died with the rename): read from the ``DATABASE_ROOT``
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
import sys
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _absolutize(raw: str) -> Path:
    """A relative data-root value rides the REPO root, not the cwd —
    the one normalization every consumer shares (launcher, tests,
    uvicorn children). Windows drive paths ('D:/...') are absolute
    already; a bare 'database' means <repo>/database.
    [1.0.0.31] the seam audit's P3 — ``~`` EXPANDS: a literal
    ``<repo>/~/data`` directory (no expanduser anywhere in the chain)
    was a silent wrong root the outside-repo warning never caught."""
    p = Path(os.path.expanduser(raw.strip()))
    if not p.is_absolute():
        p = _REPO_ROOT / p
    return p.resolve()


# ── .env: loaded BEFORE the class is constructed (the import-time
# contract the old config owned — every consumer below, catalog's
# resolve_data_root() included, reads the merged env afterwards).
#
# [1.0.0.9] BRAFIN_NO_DOTENV — the hermeticity knob: ANY value set
# skips the .env load entirely (the process environment is the whole
# truth). The subprocess tests need exactly this: core.config loads
# .env with override=True (the Windows shadowing fix), so a
# WEBUI_DATA_ROOT line in the USER'S .env would stomp the throwaway
# root a test hands the child process — the failing stdio round-trip
# (the quote answered "ok" from the user's real data root instead of
# the honest "not_synced" from the empty one). The knob keeps the
# product's .env precedence intact for real launches while letting a
# subprocess pin its own environment deterministically.
_ENV_FILE = _REPO_ROOT / ".env"
if _ENV_FILE.is_file() and not os.environ.get("BRAFIN_NO_DOTENV"):
    load_dotenv(_ENV_FILE, override=True)


class Config:
    """BraFin's pinned config surface (slim on purpose — a new attribute
    is a conscious decision: document it in SPINOFF.md §4.7 first)."""

    def __init__(self) -> None:
        self.repo_root = _REPO_ROOT
        # database_root: the product's OWN name ([1.0.0.1] — the agent's
        # agent-era heritage is gone). The DEFAULT is BraFin's
        # database/ (§5's rename); a relative DATABASE_ROOT value is
        # absolutized against the repo root. WEBUI_DATA_ROOT (the .env
        # knob) still beats this through the ONE resolver chain —
        # data_sources/_base/catalog.resolve_data_root().
        _db = os.environ.get("DATABASE_ROOT", "").strip()
        self.database_root = _absolutize(_db) if _db else _REPO_ROOT / "database"
        # [1.0.0.7] deepseek's P3 — an OUTSIDE-the-repo data root (the
        # agent-heritage machine's .env leftover) is the #1 silent-DB-
        # fork risk: the app reads a foreign tree while the user points
        # at the repo's own. One stderr warning names it (the default
        # and any repo-inside value stay silent).
        if _db and not (self._inside_repo(self.database_root)):
            print(
                f"[core.config] DATABASE_ROOT={self.database_root} — "
                f"a data root OUTSIDE the repo ({_REPO_ROOT}); the app "
                f"reads THAT tree (databases, settings, portfolio). "
                f"If this is an agent-era .env leftover, remove the "
                f"DATABASE_ROOT line from {_ENV_FILE}.",
                file=sys.stderr,
            )

    @staticmethod
    def _inside_repo(p: Path) -> bool:
        try:
            p.resolve().relative_to(_REPO_ROOT)
            return True
        except ValueError:
            return False

    # The old config's .get() surface — kept because callers may treat
    # cfg as a mapping-ish read (defaults answered, never raises).
    def get(self, key: str, default=None):
        return getattr(self, key, default)


cfg = Config()

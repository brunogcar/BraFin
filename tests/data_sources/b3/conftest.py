"""Shared fixtures for the data-source test trees.

[1.0.0.1] The agent-era PLANNER_MODEL/PROVIDER setdefaults are GONE —
the slim core.config (BraFin's own) reads none of them, and the stale
docstrings that claimed "PLANNER_MODEL is required" died with the cut
(minimax 18's heritage-drift finding). This conftest exists only as
the tree's collection anchor.
"""
from __future__ import annotations

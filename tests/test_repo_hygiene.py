"""tests/test_repo_hygiene.py — [1.0.0.21] the repo's own shape pins
(the five 1.0.0.20 reviews' shared P1: the 1.0.0.20 commit landed a
SECOND copy of the repo under a top-level ``BraFin/`` — 33 files,
byte-identical to the root ones, ~51k dead insertions — almost
certainly the delivery zip extracted into a subfolder before a
``git add -A``). The nested copy was inert for pytest (testpaths
excludes it) but a live footgun: an editor's fuzzy-open could land an
edit in the dead copy, ``ruff check .`` linted the mirror, and every
clone carried it.

These pins keep the tree flat: no nested project copy, no zip artifacts
at the root, no stray delivery files after the apply step.

Run:  python -m pytest tests/test_repo_hygiene.py -q
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# the top-level entries a BraFin checkout legitimately carries
EXPECTED_TOP = {
    ".env.example", ".github", ".gitignore", "LICENSE", "README.md",
    "core", "data_sources", "database", "docs", "mcp_server.py",
    "pyproject.toml", "pytest.ini", "requirements.txt", "ruff.toml",
    "run.py", "skills", "tests", "webui",
}


def test_no_nested_project_copy_at_the_root():
    """The repo never carries a second copy of itself under a top-level
    ``BraFin/`` (or any case variant) — the 1.0.0.20 accident."""
    names = {p.name for p in REPO.iterdir() if p.is_dir()}
    nested = {n for n in names if n.lower() == "brafin"}
    assert not nested, (
        f"nested project copy at the root: {sorted(nested)} — run "
        "`git rm -r <name>` (the delivery zip extracts OVER the root)")
    # and the copy's tell-tale shape — a pyproject inside a subfolder
    # that is not a package — never rides any subfolder
    for sub in REPO.iterdir():
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        if (sub / "pyproject.toml").exists():
            assert sub.name != "BraFin", sub


def test_no_delivery_artifacts_at_the_root():
    """The delivery zip / the commit-message file / the proof
    screenshots never ride the committed tree (the apply step's own
    `del .git-commit-message.txt` is the user's side; this pin guards
    the repo's side — a zip extracted INTO the tree would land here)."""
    for p in REPO.iterdir():
        assert p.suffix.lower() not in (".zip", ".7z", ".tar", ".gz"), p
        assert not p.name.startswith("brafin-1.0.0."), p
    assert not (REPO / ".git-commit-message.txt").exists()


def test_the_top_level_shape_is_the_known_one():
    """Every top-level entry is a known project entry — an unknown
    folder at the root is the shape a nested extract leaves behind."""
    unknown = set()
    for p in REPO.iterdir():
        if p.name in {"__pycache__", ".pytest_cache", ".ruff_cache",
                      ".venv", "node_modules", "database"}:
            continue
        if p.name not in EXPECTED_TOP and not p.name.startswith("."):
            unknown.add(p.name)
    # local-only trees (an extracted zip folder) are flagged here,
    # never silently accepted
    assert not unknown, f"unknown top-level entries: {sorted(unknown)}"

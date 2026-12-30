"""tests/test_stamp_movement.py — [1.0.0.41] THE STAMP-MOVEMENT PIN
(z.ai's proposal on the 1.0.0.40 reviews, proven both ways there: a
green run on a clean tree, a red one on the 1.0.0.39 shape that
shipped stamped as 1.0.0.38).

The agreement pin (test_version_agreement.py) checks that every
READER agrees — not that the number MOVED. A round that bumps the
code without the stamp ships silently (1.0.0.39 did). A hermetic
test cannot see the parent commit, so the pin is full-tier and reads
git directly (the tier that already spawns git for the hygiene
sweeps); it skips HONESTLY on no-git / dirty-WIP / a subject without
a version token.
"""
from __future__ import annotations

import re
import subprocess

import pytest

pytestmark = pytest.mark.full


def _git(args: list[str]) -> str | None:
    try:
        # [1.0.0.55] openai's CI caveat on the 54 reviews — the
        # text=True twin decoded with the HOST locale (CP1252 on the
        # Windows full tier), and this repo's subjects carry UTF-8
        # em-dashes and PT-BR accents: the decode died inside
        # subprocess's reader thread and the tier logged a
        # PytestUnhandledThreadExceptionWarning. Git writes UTF-8 —
        # the pin reads it as UTF-8, with replace as the belt.
        out = subprocess.run(
            ["git", *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=30, check=False)
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


def test_the_stamp_moved_with_the_round():
    from core.version import __version__

    subject = _git(["log", "-1", "--pretty=%s"])
    if not subject:
        pytest.skip("no git history available (the zip-only install)")

    # a tracked-dirty tree is this very round mid-flight — the pin
    # owns the COMMIT shape, not the working tree
    dirty = _git(["status", "--porcelain", "-uno"])
    if dirty:
        pytest.skip(f"working tree has tracked changes mid-round "
                    f"({len(dirty.splitlines())} files) — commit first")

    # [1.0.0.42] the FOURTH component is optional-but-captured: the
    # repo's own stamp convention is 1.0.0.N ("1.0.0.41 — …"), and
    # the 41 pin's three-component regex read "1.0.0" out of it —
    # CI's full tier went red on the pushed commit (z.ai's P2-3)
    m = re.match(r"^(\d+\.\d+\.\d+(?:\.\d+)?)", subject)
    if not m:
        pytest.skip(f"the HEAD subject carries no version token: "
                    f"{subject[:60]!r}")
    assert __version__ == m.group(1), (
        f"HEAD says the round is {m.group(1)} but core/version.py "
        f"stamps {__version__} — the 1.0.0.39 mistake (the round "
        "shipped stamped as its parent). Bump the stamp in the same "
        "commit.")

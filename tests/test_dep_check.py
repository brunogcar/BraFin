"""tests/test_dep_check.py — [1.0.0.39] THE LAUNCHER'S OWN GATE gets
its pins (the [1.0.0.37] feature shipped untested — the user's own
ask: "it needs to be automated with run.py like on sdnext so users
dont have to read all the changelogs, to know what to do" — the ONE
dependency the user cannot afford to have regress, pinned here):

  - parse_requirements: == pins ride exactly, >= / ~= lines ride as
    presence-only, comments and blanks skip, the tzdata win32 marker
    drops off-Windows;
  - dependency_drift: a missing package and a mismatched pin are the
    two drift lines; unpinned packages never drift on version;
  - dep_check_enabled: the env opt-out and the flag opt-out;
  - ensure_dependencies: drift + a faked successful pip → reinstall
    called ONCE with the file, re-verified clean; drift + a failing
    pip → the fail-open warning, never an exception.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from core import dep_check


def test_parse_requirements_pins_and_presence():
    req = (
        "# a comment\n"
        "\n"
        "fastapi\n"
        "ruff==0.17.7\n"
        "httpx>=0.27\n"
        "tzdata; sys_platform == \"win32\"\n"
    )
    got = dep_check.parse_requirements(req)
    names = {name: pin for name, pin in got}
    assert names["fastapi"] is None            # unpinned → presence only
    assert names["ruff"] == "0.17.7"          # the == pin rides exactly
    assert names["httpx"] is None             # >= is the owner's floor
    if sys.platform != "win32":
        assert "tzdata" not in names           # the win32 marker drops


def test_dependency_drift_names_missing_and_mismatched(tmp_path):
    req = tmp_path / "requirements.txt"
    # pytest is installed (this suite runs on it) with SOME version —
    # pin it to something impossible to force the mismatch line.
    installed = dep_check._installed_version("pytest") or "0"
    wrong = "999.999.999" if installed != "999.999.999" else "888.888.888"
    req.write_text(
        f"pytest=={wrong}\n"
        "a-package-that-does-not-exist-anywhere==1.0\n"
        "fastapi\n",                           # unpinned: never drifts
        encoding="utf-8")
    drift = dep_check.dependency_drift(req)
    assert any("não instalado" in d
               and "a-package-that-does-not-exist-anywhere" in d
               for d in drift), drift
    assert any("!=" in d and "pytest" in d for d in drift), drift
    assert not any(d.startswith("fastapi") for d in drift)


def test_dep_check_opt_outs(monkeypatch):
    assert dep_check.dep_check_enabled(argv=[]) is True
    assert dep_check.dep_check_enabled(argv=["--no-dep-check"]) is False
    monkeypatch.setenv("BRAFIN_NO_DEP_CHECK", "1")
    assert dep_check.dep_check_enabled(argv=[]) is False


def test_ensure_dependencies_reinstalls_once_and_reverifies(
        tmp_path, monkeypatch):
    """Drift → pip install -r <file> ONCE (the file is the single
    source of truth, never a per-package guess) → the re-verify turns
    clean and the verdict is True."""
    req = tmp_path / "requirements.txt"
    req.write_text("pytest==999.999.999\n", encoding="utf-8")
    assert dep_check.dependency_drift(req)     # the precondition: drift

    calls: list[list[str]] = []

    def _fake_pip(argv, **kwargs):
        calls.append(list(argv))
        # the "reinstall" fixed it: the re-read answers clean
        monkeypatch.setattr(dep_check, "dependency_drift",
                            lambda p: [])
        import types
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(dep_check.subprocess, "run", _fake_pip)
    assert dep_check.ensure_dependencies(req, quiet=True) is True
    assert len(calls) == 1
    assert calls[0][:4] == [sys.executable, "-m", "pip", "install"]
    assert str(req) in calls[0]


def test_ensure_dependencies_fails_open(tmp_path, monkeypatch):
    """A failing pip NEVER raises — the boot continues with the
    manual-command warning (a dependency check must not be the reason
    the app does not start)."""
    req = tmp_path / "requirements.txt"
    req.write_text("pytest==999.999.999\n", encoding="utf-8")

    def _boom(argv, **kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr(dep_check.subprocess, "run", _boom)
    assert dep_check.ensure_dependencies(req, quiet=True) is False

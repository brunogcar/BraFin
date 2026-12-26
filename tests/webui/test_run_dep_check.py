"""tests/webui/test_run_dep_check.py — [1.0.0.37] THE DEPENDENCY
AUTO-CHECK'S OWN CONTRACT (the user's ask: "automated with run.py
like on sdnext so users dont have to read all the changelogs").

Pinned at the pure seams — the drift detector, the parser, the
opt-out gate and the install-on-drift decision — never running pip
itself (the suite never touches the network).
"""
from __future__ import annotations

# [1.0.0.38] THE FULL TIER (the suite-bloat round: "still over
# 1700 tests and almost 5 minutes, thats outrageous") — this file
# is repo-hygiene/machine-shape, not app logic, and it is the
# heaviest per-item cost on Windows (subprocess boots, AST sweeps
# of the whole tree). The default `python -m pytest -q` skips it;
# CI runs it (`-m full`), and a pre-release run on your machine
# should too: python -m pytest -q -m full
import pytest as _pytest_full
pytestmark = _pytest_full.mark.full

from pathlib import Path

from core.dep_check import (dep_check_enabled, dependency_drift,
                            ensure_dependencies, parse_requirements)


REQ = """
# a comment line — skipped
fastapi
ruff==0.17.7
pydantic>=2.0
tzdata; sys_platform == "win32"
time-machine==2.16.0
"""


def test_the_parser_takes_pins_markers_and_comments():
    """[1.0.0.37] The parser: comments/blanks skip, unpinned lines are
    presence checks, ``==`` pins ride exactly, ``>=`` floors are
    presence checks too (the pin owner decides floors, not the
    launcher), and the win32 marker drops its line off-Windows."""
    out = parse_requirements(REQ)
    names = {n: p for n, p in out}
    assert names["fastapi"] is None
    assert names["ruff"] == "0.17.7"
    assert names["pydantic"] is None, "a >= floor is a presence check"
    assert names["time-machine"] == "2.16.0"
    import sys
    if sys.platform == "win32":
        assert "tzdata" in names
    else:
        assert "tzdata" not in names, (
            "the win32 marker must drop the line off-Windows")


def test_drift_names_missing_and_mismatched_pins(tmp_path, monkeypatch):
    """[1.0.0.37] The drift verdict: a missing package and a mismatched
    pin each name themselves; an unpinned line never drifts on
    version."""
    import core.dep_check as dc
    req = tmp_path / "requirements.txt"
    req.write_text("definitely-not-installed-pkg-xyz==1.2.3\n"
                   "ruff==0.0.1\npytest\n", encoding="utf-8")
    monkeypatch.setattr(dc, "_installed_version",
                        lambda name: {"ruff": "0.17.7",
                                     "pytest": "9.9.9"}.get(name))
    drift = dependency_drift(req)
    assert any("definitely-not-installed-pkg-xyz" in d
               and "não instalado" in d for d in drift)
    assert any("ruff" in d and "0.17.7 != 0.0.1" in d for d in drift)
    assert not any("pytest" in d for d in drift), (
        "an unpinned line is a presence check — the version never "
        "drifts")


def test_a_matching_environment_installs_nothing(tmp_path, monkeypatch):
    """[1.0.0.37] No drift → no pip subprocess, one quiet ok line."""
    import core.dep_check as dc
    req = tmp_path / "requirements.txt"
    req.write_text("pytest\n", encoding="utf-8")
    monkeypatch.setattr(dc, "_installed_version", lambda name: "9.9.9")
    calls: list = []

    class _FakeProc:                         # noqa: F811 — local stub
        returncode = 0

    monkeypatch.setattr(dc.subprocess, "run",
                        lambda *a, **k: calls.append(a) or _FakeProc())
    assert ensure_dependencies(req, quiet=True) is True
    assert calls == [], "a matching environment must not touch pip"


def test_drift_reinstalls_from_the_file_and_reverifies(
        tmp_path, monkeypatch):
    """[1.0.0.37] The SD.Next contract: drift → ONE pip install -r
    (the file is the source of truth) → re-verify; green when the
    install healed it, the manual command printed when it did not."""
    import core.dep_check as dc
    req = tmp_path / "requirements.txt"
    req.write_text("ruff==0.17.7\n", encoding="utf-8")
    states = {"ver": "0.17.6"}
    monkeypatch.setattr(dc, "_installed_version",
                        lambda name: states["ver"])
    calls: list = []

    class _FakeProc:
        returncode = 0

        def __init__(self):
            states["ver"] = "0.17.7"   # the install heals the drift

    monkeypatch.setattr(dc.subprocess, "run",
                        lambda *a, **k: calls.append(a) or _FakeProc())
    assert ensure_dependencies(req, quiet=True) is True
    assert len(calls) == 1 and "-r" in calls[0][0]
    assert "requirements.txt" not in str(calls[0][0][3]).replace(
        str(req), ""), "the FILE is passed, not a package guess"


def test_a_failed_install_fails_open_with_the_manual_command(
        tmp_path, monkeypatch, capsys):
    """[1.0.0.37] Fail-open: offline/broken pip → a WARNING naming the
    manual command, False — never an exception, never a blocked
    boot."""
    import core.dep_check as dc
    req = tmp_path / "requirements.txt"
    req.write_text("ruff==0.17.7\n", encoding="utf-8")
    monkeypatch.setattr(dc, "_installed_version", lambda name: "0.17.6")

    def _boom(*a, **k):
        raise RuntimeError("no network")

    monkeypatch.setattr(dc.subprocess, "run", _boom)
    assert ensure_dependencies(req, quiet=True) is False
    out = capsys.readouterr().err
    assert "pip install -r requirements.txt" in out, (
        "the fail-open warning must name the manual command")


def test_the_opt_out_gates():
    """[1.0.0.37] --no-dep-check on the argv or BRAFIN_NO_DEP_CHECK=1
    in the environment skips the pass."""
    assert dep_check_enabled([]) is True
    assert dep_check_enabled(["--port", "8000"]) is True
    assert dep_check_enabled(["--no-dep-check"]) is False
    import os
    old = os.environ.get("BRAFIN_NO_DEP_CHECK")
    try:
        os.environ["BRAFIN_NO_DEP_CHECK"] = "1"
        assert dep_check_enabled([]) is False
    finally:
        if old is None:
            os.environ.pop("BRAFIN_NO_DEP_CHECK", None)
        else:
            os.environ["BRAFIN_NO_DEP_CHECK"] = old


def test_run_py_carries_the_gate_and_the_flag():
    """The wiring shape: run.py calls ensure_dependencies before the
    uvicorn import and owns the --no-dep-check flag."""
    src = (Path(__file__).resolve().parents[2] / "run.py"
           ).read_text(encoding="utf-8")
    assert "ensure_dependencies" in src
    assert "--no-dep-check" in src
    # the gate rides BEFORE the uvicorn import (a fresh clone heals
    # itself before any ImportError can name a missing dep)
    assert src.index("ensure_dependencies(") < src.index("import uvicorn")

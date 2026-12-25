"""core/dep_check.py — [1.0.0.37] THE DEPENDENCY AUTO-CHECK (the
user's own ask: "it needs to be automated with run.py like on sdnext
so users dont have to read all the changelogs, to know what to do").

The problem: a requirements.txt bump ships in a release, and the
user's venv keeps the OLD versions until someone reads the
changelog and runs ``pip install -r requirements.txt`` by hand — the
SD.Next installer's lesson: the LAUNCHER owns the environment, and
"please reinstall" is a step users never take.

The contract here (deliberately conservative — a launcher must
boot, never nanny):

· VERIFY ONLY WHAT IS PINNED: unpinned lines (``fastapi``) are
  PRESENCE checks; ``==`` pins (``ruff==0.17.7``) are exact-version
  checks; ``>=``/``~=``/range lines are presence checks too (the
  pin owner decided the floor, not the launcher).
· INSTALL ON DRIFT, ONCE: any missing package or mismatched pin →
  ``{sys.executable} -m pip install -r requirements.txt`` — the
  file is the single source of truth, never a per-package guess.
· FAIL OPEN, LOUD: no pip, offline, a broken install — the boot
  CONTINUES with a plain-language warning and the manual command.
  A dependency check must never be the reason the app does not
  start (the app may run fine on the drift).
· OPT-OUT: ``--no-dep-check`` on run.py or ``BRAFIN_NO_DEP_CHECK=1``
  in the environment skips the whole pass (CI, --reload loops,
  anyone who knows what they are doing).

Runs in well under 50ms when everything matches (importlib.metadata
reads only; no subprocess, no network).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

_REQ_LINE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)"       # the package name
    r"([^;#]*)"                                 # any specifier (or none)
    r"\s*(?:;.*)?$")                            # an optional env marker


def parse_requirements(text: str) -> list[tuple[str, str | None]]:
    """[(name, pin | None)] for every package line — comments and
    blanks skip; only ``==`` pins ride (the only lines the check
    enforces exactly). Environment markers (``; sys_platform ==
    "win32"``) ride the line and are evaluated COARSELY: a marker we
    do not understand keeps the line (pip resolves it), the known
    win32 guard drops the line off-Windows (tzdata's — the one
    marker this file carries)."""
    out: list[tuple[str, str | None]] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _REQ_LINE.match(line)
        if not m:
            continue
        name, spec = m.group(1), m.group(2) or ""
        # ONLY an == pin rides exactly (>=, ~= and ranges are the pin
        # owner's floor, not the launcher's business)
        pin = None
        _eq = re.match(r"\s*==\s*([A-Za-z0-9._!+*-]+)", spec)
        if _eq:
            pin = _eq.group(1)
        if ";" in line:
            marker = line.split(";", 1)[1].strip().lower()
            if 'sys_platform == "win32"' in marker and os.name != "nt":
                continue
        out.append((name, pin))
    return out


def _installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except Exception:
        return None


def dependency_drift(req_path: Path) -> list[str]:
    """Human-readable drift lines ([] when the environment matches
    requirements.txt)."""
    try:
        text = req_path.read_text(encoding="utf-8")
    except OSError:
        return []      # no requirements file: nothing to check
    drift: list[str] = []
    for name, pin in parse_requirements(text):
        have = _installed_version(name)
        if have is None:
            drift.append(f"{name}: não instalado")
        elif pin is not None and have != pin:
            drift.append(f"{name}: {have} != {pin}")
    return drift


def ensure_dependencies(req_path: Path, quiet: bool = False) -> bool:
    """The launcher's gate: verify → (on drift) install → re-verify.
    Returns True when the environment matches requirements.txt at
    exit. Fail-open: any pip failure warns and returns the drift
    verdict, never raises."""
    drift = dependency_drift(req_path)
    if not drift:
        if not quiet:
            _say("deps ok — requirements.txt verificado")
        return True
    _say(f"deps: {len(drift)} pacote(s) fora do requirements.txt "
         f"({'; '.join(drift[:3])}"
         f"{'…' if len(drift) > 3 else ''}) — reinstalando…")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r",
             str(req_path), "--quiet",
             "--disable-pip-version-check"],
            timeout=900)
        if proc.returncode != 0:
            raise RuntimeError(f"pip exited {proc.returncode}")
    except Exception as e:                       # offline / no pip
        _say(f"AVISO: a reinstalação falhou ({e}). Rode manualmente: "
             f"pip install -r {req_path.name} — seguindo com o boot.")
        return False
    drift = dependency_drift(req_path)
    if drift:
        _say(f"AVISO: ainda fora de sincronia ({'; '.join(drift[:3])}). "
             f"Rode manualmente: pip install -r {req_path.name}.")
        return False
    _say("deps: requirements.txt reinstalado — ambiente em dia.")
    return True


def _say(msg: str) -> None:
    print(f"[startup] {msg}", file=sys.stderr, flush=True)


def dep_check_enabled(argv: list[str] | None = None) -> bool:
    """The opt-out: --no-dep-check on the command line or
    BRAFIN_NO_DEP_CHECK=1 in the environment."""
    if os.environ.get("BRAFIN_NO_DEP_CHECK", "").strip() == "1":
        return False
    argv = list(sys.argv[1:] if argv is None else argv)
    return "--no-dep-check" not in argv

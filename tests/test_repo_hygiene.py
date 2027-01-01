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

[1.0.0.24] THE USER-SIDE FALSE POSITIVES (the user's own report: three
failures in THEIR checkout right after applying 1.0.0.23 — a fresh
clone passes, their tree fails): the pins read the FILESYSTEM, so the
apply step's own local leftovers — the downloaded ``.zip``, the
``.git-commit-message.txt`` the commit-message helper writes, even a
``BraFin/`` folder the zip happened to extract into — all landed as
test failures on a tree whose COMMIT is perfectly clean. THE CONTRACT
SPLIT: what the pins police is the COMMITTED tree (``git ls-files`` —
what ships to every clone is what must be flat); what the user's apply
step leaves behind UNTRACKED is their local scratch, and the honest
verdict is a WARNING with the cleanup command attached, never a
failure. A TRACKED stray still fails hard (the 1.0.0.20 accident —
``git rm`` territory). No ``.git`` at all (a zip extracted bare, no
clone): the filesystem walk stays the source of truth and everything
is treated as committed — the fail-closed read.

Run:  python -m pytest tests/test_repo_hygiene.py -q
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

import subprocess
import warnings
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# the top-level entries a BraFin checkout legitimately carries
# [1.0.0.25] run.ps1 + run.bat — the Windows launchers (the user's own
# ask, the sdnext-inspired pair; EXPECTED_TOP owns the shape contract).
EXPECTED_TOP = {
    ".env.example", ".github", ".gitignore", "LICENSE", "README.md",
    "core", "data_sources", "database", "docs", "mcp_server.py",
    "pyproject.toml", "pytest.ini", "requirements.txt", "ruff.toml",
    "run.py", "run.ps1", "run.bat", "scripts", "skills", "tests",
    "webui",
}
# [1.0.0.48] "scripts" JOINS THE CONTRACT — the 1.0.0.47 commit added
# the r47_* probe scripts as a TRACKED top-level directory and this pin
# went red on every fresh clone of it (the release-gate legs; four
# reviews converged: claude 1's P2-1 · openai's P1 · claude 2's P2 ·
# z.ai's F3). The probes are good diagnostics and stay — the allowlist
# learns them, and the fresh-clone contract rides green again.

# the per-OS cleanup lines the warnings carry (the user's side of the
# contract — PowerShell on Windows, rm everywhere else)
_DEL = ("PowerShell:  del .git-commit-message.txt, <zip>  ·  "
        "bash:  rm .git-commit-message.txt <zip>")


def _tracked() -> set[str] | None:
    """[1.0.0.24] The committed tree (``git ls-files``) — or None when
    there is no git metadata at all (the caller falls back to the
    filesystem walk and treats everything as committed: fail-closed).

    [1.0.0.25] THE PARENT-REPOSITORY GUARD (the 1.0.0.24 reviews' P3 —
    deepseek's finding): ``git ls-files`` succeeds inside ANY enclosing
    repository, so a BraFin checkout nested in another git repo answered
    the PARENT's tracked paths — relative to the parent's root, compared
    against BraFin's own top-level names — and a tracked BraFin stray
    could read as untracked local scratch (or vice versa). The toplevel
    is asked and must BE this repo before the ls-files answer is
    trusted; a different root is the no-git case (the filesystem walk,
    fail-closed)."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=REPO,
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout.strip()
    except Exception:
        return None
    try:
        if Path(top).resolve() != REPO.resolve():
            return None        # a PARENT repository — never our tree
    except Exception:
        return None
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=REPO, capture_output=True,
            text=True, timeout=30, check=True,
        ).stdout
    except Exception:
        return None
    return {line for line in out.splitlines() if line}


def _warn_local(name: str, what: str) -> None:
    """The UNTRACKED verdict: a warning (never a failure) naming the
    leftover and the cleanup line — the apply step's scratch is the
    user's business, the repo's pins only own the committed tree."""
    warnings.warn(
        f"arquivo local (não commitado) na raiz: {name} — {what}. "
        f"Limpe quando quiser: {_DEL}", UserWarning)


def _is_tracked(tracked: set[str] | None, p: Path) -> bool:
    """In git mode: tracked iff git names it. In the no-git fallback
    every path counts as committed (the fail-closed read)."""
    if tracked is None:
        return True
    return p.name in tracked or any(
        t == p.name or t.startswith(f"{p.name}/") for t in tracked)


def _is_gitignored(p: Path) -> bool:
    """[1.0.0.37] The scratch the machine ALREADY knows about: a file
    git check-ignore names (.git-commit-message*.txt, brafin-*.zip —
    both .gitignore entries) is DECLARED scratch — the 1.0.0.36 shape
    warned about the apply step's own standard files on every run
    between extract and commit (the user's own noise report). A
    DECLARED leftover stays silent; an untracked-and-unignored one
    still warns; a TRACKED one still fails (checked first)."""
    if not (REPO / ".git").exists():
        return False
    try:
        r = subprocess.run(["git", "check-ignore", "-q", p.name],
                           cwd=REPO, capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:
        return False


def test_no_nested_project_copy_at_the_root():
    """The repo never carries a second copy of itself under a top-level
    ``BraFin/`` (or any case variant) — the 1.0.0.20 accident."""
    tracked = _tracked()
    names = {p.name for p in REPO.iterdir() if p.is_dir()}
    nested = {n for n in names if n.lower() == "brafin"}
    if nested:
        for name in sorted(nested):
            if _is_tracked(tracked, REPO / name):
                raise AssertionError(
                    f"nested project copy COMMITTED at the root: {name} — "
                    "run `git rm -r --cached <name>` + delete the folder "
                    "(the delivery zip extracts OVER the root)")
            _warn_local(name, "cópia do projeto extraída do zip")
    # and the copy's tell-tale shape — a pyproject inside a subfolder
    # that is not a package — never rides any subfolder
    for sub in REPO.iterdir():
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        if (sub / "pyproject.toml").exists() and sub.name != "BraFin":
            # a tracked stray pyproject rides the commit (fail); an
            # untracked local extract only warns (the apply scratch)
            if _is_tracked(tracked, sub / "pyproject.toml"):
                raise AssertionError(
                    f"stray pyproject.toml inside {sub.name}/ — a nested "
                    "project copy shape; run `git rm -r --cached "
                    f"{sub.name}/` and delete the folder")


def test_no_delivery_artifacts_at_the_root():
    """The delivery zip / the commit-message file / the proof
    screenshots never ride the committed tree (the apply step's own
    `del .git-commit-message.txt` is the user's side; this pin guards
    the repo's side — a zip extracted INTO the tree would land here).

    [1.0.0.24] the user's local copy of the zip and the apply step's
    .git-commit-message.txt are UNTRACKED scratch — warning + the
    cleanup line, never a failure (the committed tree is the pin's
    contract)."""
    tracked = _tracked()
    for p in REPO.iterdir():
        if p.suffix.lower() in (".zip", ".7z", ".tar", ".gz"):
            if _is_tracked(tracked, p):
                raise AssertionError(
                    f"delivery artifact COMMITTED at the root: {p.name} — "
                    "run `git rm --cached "
                    f"{p.name}` (the zip never rides the repo)")
            if _is_gitignored(p):
                continue        # [1.0.0.37] declared scratch — silent
            _warn_local(p.name, "arquivo de entrega baixado")
            continue
        if p.name.startswith("brafin-1.0.0."):
            if _is_tracked(tracked, p):
                raise AssertionError(
                    f"delivery artifact COMMITTED at the root: {p.name} — "
                    "run `git rm --cached "
                    f"{p.name}` (the zip never rides the repo)")
            if _is_gitignored(p):
                continue        # [1.0.0.37] declared scratch — silent
            _warn_local(p.name, "arquivo de entrega baixado")
    msg = REPO / ".git-commit-message.txt"
    if msg.exists():
        if _is_tracked(tracked, msg):
            raise AssertionError(
                ".git-commit-message.txt COMMITTED at the root — run "
                "`git rm --cached .git-commit-message.txt` (the apply "
                "step's scratch never rides the repo)")
        if _is_gitignored(msg):
            return          # [1.0.0.37] declared scratch — silent
        _warn_local(".git-commit-message.txt",
                    "scratch do passo de apply do zip")


def test_the_top_level_shape_is_the_known_one():
    """Every top-level entry is a known project entry — an unknown
    folder at the root is the shape a nested extract leaves behind.

    [1.0.0.24] an unknown entry the user's apply step left UNTRACKED
    warns (local scratch, cleanup line attached); one that rides the
    COMMIT still fails (the fresh-clone contract). No .git → the
    filesystem walk is the truth and everything is treated as
    committed (an extracted zip folder is flagged here, never silently
    accepted)."""
    tracked = _tracked()
    unknown = set()
    for p in REPO.iterdir():
        if p.name in {"__pycache__", ".pytest_cache", ".ruff_cache",
                      ".venv", "node_modules", "database"}:
            continue
        if p.name not in EXPECTED_TOP and not p.name.startswith("."):
            if not _is_tracked(tracked, p):
                _warn_local(p.name, "entrada desconhecida (não commitada)")
                continue
            unknown.add(p.name)
    assert not unknown, f"unknown top-level entries: {sorted(unknown)}"


def test_the_windows_launchers_boot_run_py():
    """[1.0.0.25 → 1.0.0.26] THE LAUNCHER PAIR (the user's own ask —
    the sdnext vocabulary): run.ps1 carries the interpreter ladder
    (.venv → venv → py -3 → python), the dependency gate (uvicorn
    probed, requirements auto-installed on the first run — the
    installer.py move) and the run.py passthrough; run.bat boots it
    with ExecutionPolicy Bypass and keeps its own no-PowerShell
    ladder. [1.0.0.26] THE ARGS PIN (claude 1's P2 on 1.0.0.25): the
    py -3 rung must keep exe and args SEPARATE — a rung joined into
    one string ("py -3") made PowerShell look for a command literally
    named "py -3" and, with $ErrorActionPreference = "Stop", abort
    the launcher on any machine that reached the rung without a
    .venv. The pin holds the split shape the ladder now uses."""
    ps1 = REPO / "run.ps1"
    bat = REPO / "run.bat"
    assert ps1.exists() and bat.exists()
    ps1_txt = ps1.read_text(encoding="utf-8")
    bat_txt = bat.read_text(encoding="utf-8")
    # the ps1 ladder + the gate + the passthrough
    assert ".venv\\Scripts\\python.exe" in ps1_txt
    # [1.0.0.26] exe and args are SEPARATE — the old one-string rung
    # ($py = "$($cand[0]) $($cand[1])") is gone, the split shape is in
    assert "$pyExe" in ps1_txt and "$pyArgs" in ps1_txt
    assert '$py = "$(' not in ps1_txt
    assert "$pyExe @pyArgs" in ps1_txt        # every call splats them
    assert "requirements.txt" in ps1_txt
    assert "run.py" in ps1_txt
    assert "--no-sync" in ps1_txt
    # the bat twin: the Bypass call + its own no-PowerShell fallback
    assert "ExecutionPolicy Bypass" in bat_txt
    assert "run.ps1" in bat_txt
    assert "py -3 run.py" in bat_txt


def test_the_windows_launchers_are_pure_ascii():
    """[1.0.0.26] THE ASCII PIN (claude 1's P1, reproduced by the
    user: "Missing closing '}' in statement block" at run.ps1:86) —
    run.bat calls `powershell` (Windows PowerShell 5.1), which reads
    a BOM-LESS script as ANSI/cp1252: the old file's UTF-8 em dashes
    (E2 80 94) decoded as cp1252 carried the 0x94 byte — a typographic
    quote that TERMINATED the Write-Host string early and broke the
    whole file's parse before anything ran (line 86's elseif was
    never the offender; the parser had already lost a brace inside the
    line-79 string). Both launchers are now PURE ASCII — no encoding
    the reader picks can change what the bytes say. A future em dash
    or ellipsis in either file fails HERE, never again on the user's
    machine."""
    for name in ("run.ps1", "run.bat"):
        raw = (REPO / name).read_bytes()
        try:
            raw.decode("ascii")
        except UnicodeDecodeError as exc:
            raise AssertionError(
                f"{name} carries non-ASCII bytes (cp1252/UTF-8 "
                f"ambiguity — Windows PowerShell 5.1 reads a BOM-less "
                f"script as ANSI and the parse breaks): {exc}") from exc


def test_the_gitattributes_pins_crlf_for_the_launchers():
    """[1.0.0.26] THE CHECKOUT CONTRACT (claude 1's P3): the 1.0.0.25
    index carried run.bat/run.ps1 with LF bytes and no .gitattributes —
    a zip or an autocrlf=false checkout handed cmd.exe LF-only batch
    files (which misparse on edge cases). .gitattributes now pins both
    to text eol=crlf: every fresh checkout gets CRLF launchers."""
    ga = REPO / ".gitattributes"
    assert ga.exists(), ".gitattributes missing — the launchers' " \
                         "eol contract has no home"
    txt = ga.read_text(encoding="utf-8")
    assert "*.bat text eol=crlf" in txt
    assert "*.ps1 text eol=crlf" in txt


def test_run_bat_propagates_the_real_exit_code():
    """[1.0.0.27] deepseek's P2-1 + openai's P2-2 on the 1.0.0.26
    round: every `exit /b %ERRORLEVEL%` that sat INSIDE a
    parenthesized block expanded at block-PARSE time — i.e. BEFORE
    run.py ran — so the fallback rungs answered the PRE-BLOCK
    errorlevel (the 0 from `where`) and a failed boot reported
    SUCCESS to whatever called the launcher (a shortcut, a scheduled
    task, a CI shell). The bare `exit /b` (no argument) preserves
    the LAST command's errorlevel at EXECUTION time. The pin holds
    the shape: the masked-expansion pattern may survive only inside
    REM comment lines, never on a command line."""
    bat_txt = (REPO / "run.bat").read_text(encoding="utf-8")
    offenders = [
        ln for ln in bat_txt.splitlines()
        if "exit /b %ERRORLEVEL%" in ln
        and not ln.lstrip().upper().startswith("REM")]
    assert not offenders, (
        f"parse-time %ERRORLEVEL% masking is back on a command "
        f"line: {offenders} — use a bare `exit /b` (it preserves the "
        f"current errorlevel at execution time)")
    # the honest propagation itself exists (bare exit /b after a boot)
    assert "    exit /b\n" in bat_txt


def test_run_ps1_has_no_param_block():
    """[1.0.0.27] z.ai's P2 on the 1.0.0.26 round: run.bat routes its
    %* through `powershell -File run.ps1`, and a param() block whose
    FIRST POSITIONAL parameter is typed ([int]$Port was the first)
    can bind a stray `--port` POSITIONALLY under Windows PowerShell
    5.1's full engine binding and die ("Cannot convert value \"--port\"
    to type \"System.Int32\"" — reproduced one layer away via
    -Command on pwsh 7). The sdnext reference launcher this pair
    imitates has NO param() block at all; it hand-parses $args,
    engine-proof by construction. run.ps1 now does the same, and this
    pin holds the line: a future `param(` in run.ps1 is a regression
    whatever the first positional's type (a [string] first positional
    only turns the crash into a silently-wrong binding)."""
    ps1_txt = (REPO / "run.ps1").read_text(encoding="utf-8")
    code_lines = [ln for ln in ps1_txt.splitlines()
                  if not ln.lstrip().startswith("#")]
    joined = "\n".join(code_lines)
    assert "param(" not in joined, (
        "run.ps1 grew a param() block — under Windows PowerShell 5.1 "
        "a typed first positional binds a stray --port and crashes the "
        "launcher; hand-parse $args instead (the sdnext shape)")
    # the hand-parser owns the documented flag vocabulary...
    for tok in ('-eq "-port"', '-eq "--port"', '-eq "-setup"',
                '-eq "-skipsetup"', '-eq "-reload"', '-eq "-nosync"'):
        assert tok in ps1_txt, tok
    # [1.0.0.28] the hostname lane (z.ai's P3-3 on the 1.0.0.27
    # round): --hostname/-hostname are the launcher's too, mapping to
    # run.py's --host (the sdnext habit no longer dies on argparse)
    for tok in ('-eq "-hostname"', '-eq "--hostname"', '-eq "--host"'):
        assert tok in ps1_txt, tok
    # [1.0.0.28] the equals form (deepseek's P3-1): the launcher's
    # own flags expand `-flag=value` before the walk
    assert "$_launcherFlags" in ps1_txt
    # ...and the Store-stub probe (claude 1's P2-5): a bare-name rung
    # (python3/python) is RUN before it is accepted — Get-Command
    # alone also succeeds on the Microsoft Store alias stub
    assert "Get-Command $cand.Exe" in ps1_txt
    # [1.0.0.28] the version probe (openai's P3-4): every rung — the
    # venv ones included — must prove Python >= 3.11, the project's
    # floor (the old `-c "pass"` probe accepted any 3.x)
    assert "$VerProbe" in ps1_txt
    assert "sys.version_info >= (3, 11)" in ps1_txt
    # [1.0.0.28] the EAP-scoped boot (z.ai's P1-1(b)): run.py's own
    # [startup] banner rides stderr on every boot — under EAP=Stop a
    # redirected launch (CI, `run.bat > log 2>&1`) died on the first
    # banner line; the boot line alone relaxes EAP and restores it
    # after, exit code honest
    assert '$ErrorActionPreference = "Continue"' in ps1_txt
    assert "exit $_bootCode" in ps1_txt
    # [1.0.0.29] THE LADDER'S OWN EAP WINDOW (z.ai's P2-2 on 1.0.0.28):
    # the probes (`2>$null` under EAP=Stop wraps the child's stderr as
    # terminating ErrorRecords on PS 5.1 — the rung was skipped without
    # reading $LASTEXITCODE) ride EAP=Continue too; the strict mode
    # returns at the verdicts. The noisy-interpreter CI leg
    # (lint.yml's shimbin python3.cmd) machine-verifies the behavior;
    # these pins hold the window's shape in the file.
    ladder_eap = ps1_txt.index("$VerProbe")
    win = ps1_txt.rfind('$ErrorActionPreference = "Continue"', 0, ladder_eap)
    assert win != -1, "the ladder window must open BEFORE the probe"
    assert "$_bootCode" in ps1_txt
    # the window CLOSES again (the strict mode returns after the gate)
    close_lines = [i for i in range(len(ps1_txt)) if ps1_txt.startswith(
        '$ErrorActionPreference = "Stop"', i)]
    assert len(close_lines) >= 4, (
        "Stop must return: initial + No-Python/pip verdicts + the "
        "post-gate close")
    # the CI leg that machine-verifies it (the noisy shim fixtures)
    wf = (REPO / ".github" / "workflows" / "lint.yml").read_text(
        encoding="utf-8")
    assert "shimbin" in wf and "python3.cmd" in wf, (
        "the noisy-interpreter CI leg must exist")


# ── [1.0.0.65] the HOST-CLOCK lint gate (claude's "ship differently"
#    on the .64 reviews: "ban date.today() in tests with a lint rule,
#    since this class has now come back several times") ─────────────────

# The class it kills: a test seeds from the HOST clock while the
# service reads the Brasília seam — any runner east of Brasília at a
# date boundary goes red (the .36 round retired 13 of them; the .64
# reviews RAN the next two reds at the UTC new year and the .65 round
# fixed both — test_carteira_ir's DARF seed and test_empresa_proventos'
# 5A year). The AST reads CODE only (a mention inside a comment or a
# docstring is not a call); the allowlist is the audited migration
# set — the remaining same-day/frozen-clock reads that compare no
# cross-boundary date. A NEW file adding the pattern fails here; an
# allowlisted file that drops its last host-clock call SHOULD leave
# this list (the gate only shrinks).
_HOST_CLOCK_ALLOWLIST = {
    # the frozen-clock harness itself (reads the host date BY DESIGN —
    # it is the leg that proves the shifted runs)
    "tests/webui/test_clock_shift_harness.py",
    # same-day cache keys and frozen-window reads — the service reads
    # the same host clock the seed writes, no BRT/host compare
    "tests/data_sources/cvm/vlmo/test_vlmo.py",
    "tests/webui/test_carteira.py",
    "tests/webui/test_carteira_operacoes.py",
    "tests/webui/test_empresa_proventos.py",
    "tests/webui/test_empresa_valuation.py",
    "tests/webui/test_insiders.py",
    # the port fallback's own mirror (brazil_now() is None → the host
    # date — the production fallback, replicated for the assert)
    "tests/webui/test_painel.py",
    # [1.0.0.67] THE now()-CLASS MIRRORS (mistral's F-8 — the
    # vocabulary grew to datetime.now/utcnow and these files own
    # by-design reads, each named):
    # · the shift harness's own target (reads the host date BY
    #   DESIGN — it is the leg that proves the shifted runs) — the
    #   conftest twin the original entry documented
    "tests/conftest.py",
    # · same-clock stamp mirrors: the seed writes the synced_at /
    #   freshness stamps with the SAME clock the product's own writer
    #   uses — the read mirrors the write, no BRT/host compare
    "tests/data_sources/b3/api/test_dividends_bulk.py",
    "tests/webui/test_sync_registry.py",
    "tests/webui/test_empresa_fundamentos.py",
    "tests/webui/test_mercado.py",
}


def _host_clock_calls(path: Path) -> list[int]:
    """Line numbers of every host-clock CALL in the file's code —
    AST-parsed, so comments and docstrings never count (the raw-text
    grep's false positives).
    [1.0.0.67] THE VOCABULARY GREW (mistral's F-8 on the .65/.66
    reviews): ``date.today()``/``datetime.today()`` were the only
    banned spells — ``datetime.now()``/``utcnow()`` (and any
    ``X.now()``/``X.utcnow()`` attribute twin) escaped the walk
    entirely. The naive-now class is the SAME class (a UTC runner at
    the new-year boundary flips a date-shaped now read), so the gate
    owns all of them now."""
    import ast
    try:
        tree = ast.parse(
            path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return []
    hits: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = ""
        if isinstance(f, ast.Attribute):
            if isinstance(f.value, ast.Name):
                name = f"{f.value.id}.{f.attr}"
            elif isinstance(f.value, ast.Attribute):
                name = f"{f.value.attr}.{f.attr}"
        if name in ("date.today", "datetime.today",
                    "datetime.now", "datetime.utcnow",
                    "date.now", "date.utcnow"):
            hits.append(node.lineno)
    return sorted(hits)


def test_no_new_host_clock_reads_in_tests():
    """THE HOST-CLOCK GATE — every ``date.today()``/``datetime.today()``
    call in tests/ lives in the audited allowlist (a fresh host-clock
    read must ride the product's own clock — ``_br_today()`` /
    ``_today()`` — or freeze one)."""
    offenders: dict[str, list[int]] = {}
    for p in sorted((REPO / "tests").rglob("*.py")):
        rel = str(p.relative_to(REPO)).replace("\\", "/")
        lines = _host_clock_calls(p)
        if lines and rel not in _HOST_CLOCK_ALLOWLIST:
            offenders[rel] = lines
    assert not offenders, (
        "new host-clock reads in tests (seed from the product's own "
        "clock — the Brasília seam — or freeze one; this class went "
        "red on a UTC runner at the new year twice now): "
        + "; ".join(f"{f}:{ls}" for f, ls in offenders.items()))
    # the allowlist only shrinks: an entry with no host-clock call
    # left is dead weight the gate should not carry
    stale = [f for f in _HOST_CLOCK_ALLOWLIST
             if not _host_clock_calls(Path(REPO / f))]
    assert not stale, (
        "allowlist entries with no host-clock call left — retire "
        f"them: {stale}")

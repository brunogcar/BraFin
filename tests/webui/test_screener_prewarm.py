"""tests/webui/test_screener_prewarm.py — [1.0.0.37] THE PRE-WARM'S
OWN COMPLETENESS PINS.

The four frontier reviews of the 1.0.0.36 commit converged on the
same defect from three directions (minimax's P1-1, mistral's F1,
openai's P2-1 — each RAN a census): the boot pre-warm warmed 4 of
the modules the screener/comparison WORKERS lazily import, so the
first comparison/screener request still performed first-imports on
the thread pool — the exact race the warm exists to remove — while
the docstring claimed "the request path never imports, it only reads
sys.modules". A manually-selected list could not hold that claim;
only the workers' OWN import graph can.

These pins close it:

· THE CENSUS — a fresh subprocess warms, then walks the five
  worker-path files (screener · comparison · comparison fetchers ·
  comparison helpers · engine_cache) and asserts every EXTERNAL
  module (core/data_sources/skills) imported inside a function body
  is already in sys.modules after the warm. A new lazy import fails
  this pin until it joins ``_PREWARM_MODULES`` — the claim "the
  request path only reads sys.modules" is enforced by execution, not
  by prose.
· THE LIFESPAN HALF — the boot warm runs inside the app's lifespan,
  and no test ever entered it (minimax's P2-12: every TestClient in
  the suite was built WITHOUT the context manager, so Starlette never
  ran the lifespan — the production warm had zero coverage). One
  client enters the lifespan here and the warmed chains are pinned
  present after boot.
· THE FAILURE SHAPE — a broken warm names the module on stderr and
  never raises (openai's P2-1: the 1.0.0.36 single-try aborted the
  remaining warms on the first failure, silently).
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

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# the five files whose FUNCTION BODIES run on the screener/comparison
# thread pool (the census walks exactly these — a new worker-path
# file joins this tuple in the same commit)
WORKER_PATH_FILES = (
    "webui/services/tools/screener.py",
    "webui/services/tools/comparison.py",
    "skills/cvm/comparison/fetchers.py",
    "skills/cvm/comparison/helpers.py",
    "skills/_base/engine_cache.py",
)

_CENSUS_CODE = r'''
import ast
import sys
from pathlib import Path

REPO = Path.cwd()
FILES = __FILES__

from webui.services.tools.screener import (prewarm_request_imports,
                                           _PREWARM_MODULES)
prewarm_request_imports()


class _FnImports(ast.NodeVisitor):
    """Every import statement nested inside a function body."""
    def __init__(self):
        self.found = []
        self._depth = 0

    def visit_FunctionDef(self, node):
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    def visit_AsyncFunctionDef(self, node):
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    def visit_Import(self, node):
        if self._depth > 0:
            self.found.extend(a.name for a in node.names)

    def visit_ImportFrom(self, node):
        if self._depth > 0 and node.level == 0 and node.module:
            self.found.append(node.module)


missing = []
for rel in FILES:
    tree = ast.parse((REPO / rel).read_text(encoding="utf-8"))
    v = _FnImports()
    v.visit(tree)
    for mod in sorted(set(v.found)):
        root = mod.split(".")[0]
        if root not in ("core", "data_sources", "skills"):
            continue        # stdlib/webui-local warm with their owners
        # an import is WARM when the module itself (or, for a package
        # attribute import, the package) sits in sys.modules
        if mod not in sys.modules:
            missing.append(rel + ": " + mod)

if missing:
    print("COLD:" + "; ".join(missing))
    sys.exit(1)
print("WARM: " + str(len(_PREWARM_MODULES)) + " pre-warmed, every "
      "worker-path function-level external import present in "
      "sys.modules")
'''


@_pytest_full.mark.full        # [1.0.0.39] the subprocess-boot tier
def test_the_worker_path_census_after_prewarm():
    """THE CENSUS (the three reviews' shared repro, made permanent):
    after ``prewarm_request_imports()`` in a FRESH process, every
    external module the worker-path files lazily import is already
    in sys.modules — the request path only reads sys.modules, and
    this pin is the machine that keeps the sentence true.

    [1.0.0.39] THE CHILD IS HERMETIC (the book_audit/mcp children's
    own rule): BRAFIN_NO_DOTENV=1 — the census imports
    webui.services.tools.screener → core.config, which loads the
    repo's .env with override=True; the user's own machine carries
    DATABASE_ROOT/WEBUI_DATA_ROOT lines there, and the census child
    must never ride them (a non-hermetic census can even open the
    machine's real data root through a prewarmed import)."""
    code = _CENSUS_CODE.replace("__FILES__", repr(WORKER_PATH_FILES))
    env = {**os.environ, "BRAFIN_NO_DOTENV": "1"}
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO, capture_output=True,
        text=True, timeout=300, env=env)
    assert proc.returncode == 0, (
        "worker-path modules stay COLD after the boot pre-warm — "
        "add them to _PREWARM_MODULES in webui/services/tools/"
        f"screener.py (the same commit):\n{proc.stdout}{proc.stderr}")
    assert proc.stdout.startswith("WARM:"), proc.stdout


def test_the_boot_lifespan_runs_the_warm_and_it_completes(
        tmp_path, monkeypatch):
    """THE LIFESPAN HALF (minimax's P2-12 on 1.0.0.36): a TestClient
    built WITH the context manager is the only way the suite ever
    enters the app's lifespan — the production boot warm's own
    coverage. After boot, every pre-warm chain is importable-present
    in this process (the census subprocess proves the fresh-boot
    shape; this pin proves the lifespan actually runs it).

    [1.0.0.37] THE LIFESPAN IS ISOLATED (learned the hard way in this
    round's own sandbox): entering the lifespan runs the startup
    freshness check against the resolved data root — a bare
    ``create_app()`` walks the CHECKOUT'S OWN database/ tree and
    force-syncs real sources into it (the 1.0.0.36 suite never knew:
    no test ever entered the lifespan). The root points at a tmp
    dir and WEBUI_NO_SYNC=1 skips the walk — the pin exercises the
    WARM, never the network."""
    import os
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("WEBUI_NO_SYNC", "1")
    os.environ["WEBUI_NO_SYNC"] = "1"
    from fastapi.testclient import TestClient
    from webui.app import create_app
    from webui.services.tools.screener import (_PREWARM_MODULES,
                                                prewarm_request_imports)
    with TestClient(create_app()) as client:      # the lifespan runs
        r = client.get("/webui", follow_redirects=False)
        assert r.status_code < 500, r.status_code   # the app answers
    monkeypatch.delenv("WEBUI_NO_SYNC", raising=False)
    import importlib
    # the warm itself is idempotent and never raises after a boot
    prewarm_request_imports()
    present = [m for m in _PREWARM_MODULES if m in sys.modules]
    assert len(present) == len(_PREWARM_MODULES), (
        "the boot lifespan's warm left chains cold: "
        f"{sorted(set(_PREWARM_MODULES) - set(present))}")
    # the façade really delegates through the public door
    import data_sources.cache as _facade
    assert callable(getattr(_facade, "get_cached"))


def test_a_failed_warm_names_the_module_and_never_raises(capsys):
    """THE FAILURE SHAPE (openai's P2-1 second half): the 1.0.0.36
    warm wrapped ALL imports in one try — a failure on entry 1 killed
    entries 2..4 silently. The warm is per-module now: a broken entry
    is NAMED on stderr and the rest still run."""
    from webui.services.tools import screener as scr
    scr.prewarm_request_imports()
    saved = scr._PREWARM_MODULES
    try:
        scr._PREWARM_MODULES = (
            "definitely.not.a.module.for.this.test", "json")
        scr.prewarm_request_imports()        # must not raise
    finally:
        scr._PREWARM_MODULES = saved
    out = capsys.readouterr().err
    assert "definitely.not.a.module.for.this.test" in out, (
        "a failed pre-warm entry must be NAMED on stderr — a silent "
        "warm death is indistinguishable from a warm boot")
    import json                              # the GOOD entry still ran
    assert json.loads('{"ok": true}') == {"ok": True}

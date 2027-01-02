"""tests/test_lint_gates.py — [1.0.0.20] the lint/CI gates' own pins
(the user's ask: "lint / ruff — if needed, lets finetune or expand
those tests. i have no idea how they work, im just guessing").

WHAT THE GATES ARE (the answer the user asked for, as pins):
  · ruff check . — the TRUTH gate: the rules curated in ruff.toml
    (parse errors, undefined names, lying comparisons, dead
    statements) over every Python file in the tree, green on a fresh
    clone;
  · the pytest job — [1.0.0.20] the FULL suite on the CI checkout
    (the fresh-clone contract);
  · the push trigger — the `branches: [main]` repair: the workflow's
    push filter carried a mangled `ain]` (a corrupted `[main]`), so
    the push event NEVER matched and the gate only ever ran on pull
    requests — and this repo's commits land directly on main, meaning
    CI never ran at all.

Run:  python -m pytest tests/test_lint_gates.py -q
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

REPO = Path(__file__).resolve().parents[1]


def test_ruff_carries_the_truth_gate_rules():
    """ruff.toml's select list — the parse/name/truth families plus
    the [1.0.0.20] additions (the repeated-dict-key F601/F602 pair —
    the first catch retired _CARTEIRA_VIEW_SLUGS' own duplicate — and
    the unreachable-statement F704/F707 pair)."""
    conf = (REPO / "ruff.toml").read_text(encoding="utf-8")
    for rule in ("E9", "F821", "F823", "E711", "E712", "E714", "E721",
                 "F601", "F602", "F631", "F632", "F633", "F701", "F702",
                 "F704", "F706", "F707"):
        assert f'"{rule}"' in conf, rule
    # the version pin the CI and the local run must agree on
    assert "ruff==0.17.7" in conf


def test_the_push_trigger_matches_main_again():
    """The workflow's push filter reads [main] — the `ain]` corruption
    never matched a branch, so the gates only ever ran on pull
    requests (and this repo's commits land directly on main)."""
    import yaml
    wf = yaml.safe_load(
        (REPO / ".github" / "workflows" / "lint.yml"
         ).read_text(encoding="utf-8"))
    # the PARSED trigger (never a string-shape guess): the push event
    # filters to exactly [main] — the mangled `ain]` shape answered a
    # branch that does not exist, so the push event never matched and
    # CI never ran on a direct push
    branches = (wf.get(True, {}).get("push", {})
                if isinstance(wf.get(True), dict) else {})
    # PyYAML reads the bare `on:` key as boolean True
    push = wf.get("push", wf.get(True, {}).get("push", {})) or {}
    assert push.get("branches") == ["main"]


def test_ci_runs_both_gates():
    """[1.0.0.20] the suite joined CI: the workflow owns BOTH jobs —
    the ruff truth gate and the pytest fresh-clone suite.
    [1.0.0.34] THE ONE-SUITE CONTRACT (the user's ask: "2 of 3 lint
    tests run the same command"): `python -m pytest -q` runs exactly
    ONCE per push — the Windows job owns the suite (the app's own
    platform, where every local-only red of the record lived) plus
    the launcher pins; the retired ubuntu twin must not quietly come
    back as a second suite job."""
    wf = (REPO / ".github" / "workflows" / "lint.yml"
          ).read_text(encoding="utf-8")
    assert "  ruff:" in wf
    assert "  pytest:" in wf
    assert "python -m pytest -q" in wf
    assert "pip install -r requirements.txt" in wf
    # the one-suite contract: no second suite job, and the surviving
    # one runs on the app's platform
    assert "pytest-windows:" not in wf, (
        "the ubuntu/Windows suite duplication is retired — one job "
        "owns python -m pytest -q")
    import yaml
    jobs = yaml.safe_load(wf)["jobs"]
    # [1.0.0.35] the TZ=UTC smoke leg joined (deepseek's P2-4): a
    # ~10-test SUBSET under TZ=UTC on ubuntu — NOT a second suite
    # (the full `python -m pytest -q` still runs exactly once, on
    # the Windows job).
    # [1.0.0.36] THE SHIFTED-CLOCK LEGS JOINED (the five reviews'
    # shared P1): the clock-shift matrix job runs the full suite at
    # +8/+400 days — the SECOND and THIRD full suites are the P1
    # time-bomb prevention legs (a test that pins "today" against
    # the real clock fails THERE, not on main a week later); the
    # one-suite contract keeps its meaning: only the Windows job
    # answers the app's own platform.
    # [1.0.0.37] THE ZONE AXIS JOINED (minimax's P1-4(ii) on the
    # 1.0.0.36 reviews): the marker leg runs only the ~12 marked
    # tests — a NEW zone-sensitive test landed unmarked had no net.
    # The pytest-zone-utc job runs the FULL suite at TZ=UTC: the
    # host-vs-BRT mix class goes red THERE, whatever the run hour.
    # [1.0.0.61] openai's CI note on the 60 reviews — the JS smoke
    # gate rides CI as its OWN job now (it used to ride only a
    # pytest module that SKIPS without node: a node-less runner
    # served green while the JS gate never executed once)
    # [1.0.0.70] THE EMBEDDED-PG FULL TIER (openai's P2 on the .69):
    # pgserver on ubuntu + `-m full` — the release-gate tier the
    # Windows job cannot run (no pgserver wheel class there); NOT a
    # second default suite (the one-suite contract keeps its
    # meaning: only the Windows job answers python -m pytest -q on
    # the app's own platform).
    assert set(jobs) == {"ruff", "js-smoke", "pytest", "pytest-tz-utc",
                         "pytest-zone-utc", "pytest-clock-shift",
                         "pytest-full-embedded"}
    assert jobs["js-smoke"]["steps"][-1]["run"] == \
        "node tests/webui/js_smoke_harness.js ."
    assert jobs["pytest"]["runs-on"] == "windows-latest"
    assert jobs["pytest-tz-utc"]["runs-on"] == "ubuntu-latest"
    assert jobs["pytest-tz-utc"]["env"]["TZ"] == "UTC"
    assert jobs["pytest-zone-utc"]["runs-on"] == "ubuntu-latest"
    assert jobs["pytest-zone-utc"]["env"]["TZ"] == "UTC"
    assert "Full suite at TZ=UTC" in wf
    # [1.0.0.38] THE TWO-TIER CONTRACT (the suite-bloat round): the
    # default `python -m pytest -q` deselects the `full` marker's
    # repo-hygiene/subprocess pins — the Windows job runs BOTH tiers
    # (the default first: exactly what the user's own machine runs;
    # then `-m full`, the release gate that keeps the boundary sweeps,
    # the lint gates, the launcher boots and the census legs guarded).
    # A CI that only ran the fast tier would quietly lose every pin
    # the dev loop just deselected — this is the pin that says it
    # didn't.
    assert "run: python -m pytest -q\n" in wf
    assert "run: python -m pytest -q -m full" in wf
    # the zone + clock-shift legs run default+full together (their
    # nets stay whole: "-m not slow", never the bare default tier)
    assert wf.count("python -m pytest -q -m \"not slow\"") == 2, (
        "the TZ=UTC and clock-shift legs must keep running every "
        "tier (only `slow` stays out)")
    # [1.0.0.36] THE MARKER, NOT THE SUBSTRING (openai's P3-6): the
    # UTC leg selects -m tz_sensitive (the marker rides each test —
    # a renamed test stays selected); the old -k substring selector
    # silently dropped the TradingView observation-date pin.
    assert "-m tz_sensitive" in wf
    assert "-k " not in wf
    # the shifted-clock legs: the full suite under both shifts
    shifts = jobs["pytest-clock-shift"]["strategy"]["matrix"]["shift"]
    assert shifts == ["8", "400"], (
        "the time-bomb prevention legs run at +8 and +400 days")
    assert jobs["pytest-clock-shift"]["env"][
        "BRAFIN_TEST_CLOCK_SHIFT_DAYS"] == "${{ matrix.shift }}"


def test_the_release_page_templates_scripts_parse():
    """[1.0.0.67] THE DELIVERY PAGE'S OWN GRAMMAR PIN (mistral's
    F-11 on the .65/.66 reviews — the class that bit twice: the .60
    and the .65 generated pages both shipped SyntaxErrors, and
    nothing in the tree ever executed a script block before the page
    reached the user). Every <script> block in
    docs/release/release-page-template.html now parses under
    ``node --check`` — a generated page can still break (the template
    only carries the shared shell), but the SHELL's own grammar is
    pinned, and the generated pages copy it. Skips cleanly without
    node (the js-smoke CI job owns the node-bearing leg — the .61
    lesson, never a silently-green node-less gate)."""
    import re
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("node unavailable — the js-smoke CI leg owns it")
    tpl = REPO / "docs" / "release" / "release-page-template.html"
    src = tpl.read_text(encoding="utf-8")
    blocks = re.findall(
        r"<script[^>]*>(.*?)</script>", src, flags=re.S | re.I)
    assert blocks, "the template lost its script blocks entirely"
    for i, block in enumerate(blocks):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False,
                encoding="utf-8") as fh:
            fh.write(block)
            path = fh.name
        out = subprocess.run([node, "--check", path],
                             capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, (
            f"release template script block #{i} fails node --check "
            f"(the .60/.65 class — a generated page ships the broken "
            f"shell): {out.stderr[:400]}")

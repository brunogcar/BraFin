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
    # ~9-test SUBSET under TZ=UTC on ubuntu — NOT a second suite
    # (the full `python -m pytest -q` still runs exactly once, on
    # the Windows job).
    assert set(jobs) == {"ruff", "pytest", "pytest-tz-utc"}
    assert jobs["pytest"]["runs-on"] == "windows-latest"
    assert jobs["pytest-tz-utc"]["runs-on"] == "ubuntu-latest"
    assert jobs["pytest-tz-utc"]["env"]["TZ"] == "UTC"
    assert "-k " in wf and "clock or tz" in wf

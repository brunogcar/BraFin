"""tests/webui/test_js_smoke.py — [1.0.0.51] THE RENDERER SMOKE GATE.

z.ai's P1 on the 50 reviews (the one thing it would ship differently):
the intradiário delegation block was pasted into ``renderProventos``,
whose scope chain has no ``which`` — the Proventos pane died with
ReferenceError on every healthy payload while ~1830 python pins stayed
green (nothing in the suite executes a single line of JavaScript; the
static-asset pins only grep strings).

THE GATE (tests/webui/js_smoke_harness.js, run under node — the module
SKIPS cleanly when node is absent, the §16 skip-contract pattern):

  1. THE SYNTAX GATE — every webui/static/js/modules file must parse;
  2. THE RENDERER RUN — the carteira page's live-family renderers are
     extracted and called with real fixtures (mensal/anual healthy,
     mensal no_data, the intradiário payload, the intradiário-mode
     delegation): every run must complete without throwing;
  3. THE FREE-VARIABLE LEDGER — each renderer's free names (its real
     closure contract: ``$``, ``esc``, ``kpiCardsHtml``, …) are
     recorded and pinned as a GOLDEN set: a future mispaste (a
     ``which`` that belongs to a SIBLING function's scope) appears as
     a NEW ledger name and the gate fails naming it.

The regression test injects the EXACT 50 mispaste into a doctored copy
of the module and asserts the gate names ``which`` — the class is
owned, not just the instance.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS = pathlib.Path(__file__).resolve().parent / "js_smoke_harness.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(
    NODE is None,
    reason="node ausente — o gate de JS pula (o padrão §16: o gate "
           "só roda onde o binário existe)")

# the golden ledger — the renderers' free-name contract. When a NEW
# helper legitimately joins a renderer's closure, add it here (the
# failure message names the diff). A name that appears here WITHOUT a
# real declaration behind it is the 50-class mispaste: the gate's own
# answer to "the suite is silent because no test executes JS".
GOLDEN_RUNS = [
    ["renderProventos", "PROV",
     ["$", "esc", "renderProvEventos", "renderProvVisao"]],
    ["renderLiveHistory", "'mensal',LIVE_MENSAL",
     ["$", "Chart", "_wireLivePills", "chartTheme", "esc", "fmtDate",
      "fmtMonth", "kpiCardsHtml", "liveHistArmRetry",
      "liveHistRetryKit"]],
    ["renderLiveHistory", "'mensal',MENSAL_NO_DATA",
     ["$", "_wireLivePills", "esc", "fmtMonth", "liveHistArmRetry",
      "liveHistRetryKit"]],
    ["renderLiveHistory", "'mensal',LIVE_MENSAL",
     ["$", "loadLiveMonthIntraday"]],
    ["renderLiveHistory", "'anual',LIVE_ANUAL",
     ["$", "Chart", "_wireLivePills", "chartTheme", "esc", "fmtDate",
      "kpiCardsHtml", "liveHistArmRetry", "liveHistRetryKit"]],
    ["renderLiveMonthIntraday", "INTRA",
     ["$", "Chart", "_mensalPillsBar", "_wireMensalPills",
      "chartTheme", "esc", "fmtMonth", "kpiCardsHtml",
      "liveHistArmRetry", "liveHistRetryKit"]],
]


def _run_harness(carteira_override=None):
    cmd = [NODE, str(HARNESS), str(ROOT)]
    if carteira_override:
        cmd.append(str(carteira_override))
    out = subprocess.run(
        cmd, capture_output=True, text=True, timeout=180)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_the_syntax_gate_parses_every_module():
    """[1.0.0.51] every JS module must COMPILE — a broken module never
    even loads in the browser; the suite never knew."""
    data = _run_harness()
    bad = [x for x in data["syntax"] if not x["ok"]]
    assert not bad, bad
    assert len(data["syntax"]) >= 9, (
        "the module family shrank — the gate must know")


def test_the_renderer_smoke_and_the_free_variable_ledger():
    """The live-family renderers run with real fixtures, complete
    without throwing, and their free-name ledger matches the golden
    contract — a pasted block that reads a SIBLING's variable (the 50
    shape) lands here as a NEW name with the diff in the message."""
    data = _run_harness()
    errors = [r for r in data["runs"] if r["error"]]
    assert not errors, errors
    got = [[r["fn"], r["label"], r["synthesized"]] for r in data["runs"]]
    assert got == GOLDEN_RUNS, (
        "the renderers' free-name contract moved — a NEW name here is "
        "either a legitimate new closure helper (add it to GOLDEN_RUNS) "
        "or a mispasted block reading a sibling's variable (the 50 "
        "class — fix the code, not the pin)")


def test_the_gate_names_the_mispasted_free_variable(tmp_path):
    """The OWN-THE-CLASS pin: the EXACT 50 mispaste (the intradiário
    delegation pasted into renderProventos, whose scope has no
    ``which``) is injected into a doctored copy of the module and the
    gate must name ``which`` in that renderer's ledger — the class is
    caught in seconds, whatever round reintroduces it."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + (
            "    if (which === 'mensal' &&\n"
            "        (st.liveMensalMode || 'diario') === 'intradiario') {\n"
            "      loadLiveMonthIntraday();\n"
            "      return;\n"
            "    }\n"),
        1,
    )
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    prov = next(r for r in data["runs"]
                if r["fn"] == "renderProventos")
    assert "which" in prov["synthesized"], (
        "the gate FAILED to name the mispasted free variable — the "
        "class-ownership pin is broken, fix the harness", prov)

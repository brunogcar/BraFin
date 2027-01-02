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
    # [1.0.0.57] the label grew the second arg (renderProventos'
    # opts param — the harness feeds it now; see the RUNS note in
    # the harness itself), and a SECOND proventos run joins: the
    # error payload under {tick: true} — openai's P2-2 executed pin
    # ("a tick never blanks a working pane": the error body returns
    # at the opts.tick guard BEFORE any innerHTML/chart destroy, so
    # its free-name ledger is exactly [$]).
    ["renderProventos", "PROV,{}",
     # [1.0.0.56] provRememberSorts/provRestoreSorts join — the F2
     # sort-state twin the 60s repaint now reads (closure helpers,
     # the legitimate-new-helper class the ledger's own message names)
     ["$", "esc", "provRememberSorts", "provRestoreSorts",
      "renderProvEventos", "renderProvVisao"]],
    ["renderProventos", "PROV_ERR,{tick: true}",
     ["$"]],
    ["renderLiveHistory", "'mensal',LIVE_MENSAL",
     ["$", "Chart", "_wireLivePills", "chartSaveBtn", "chartTheme",
      "esc", "fmtDate", "fmtMonth", "kpiCardsHtml",
      "liveHistArmRetry", "liveHistRetryKit", "wireChartSave"]],
    ["renderLiveHistory", "'mensal',MENSAL_NO_DATA",
     ["$", "_wireLivePills", "esc", "fmtMonth", "liveHistArmRetry",
      "liveHistRetryKit"]],
    ["renderLiveHistory", "'mensal',LIVE_MENSAL",
     ["$", "loadLiveMonthIntraday"]],
    ["renderLiveHistory", "'anual',LIVE_ANUAL",
     ["$", "Chart", "_wireLivePills", "chartSaveBtn", "chartTheme",
      "esc", "fmtDate", "kpiCardsHtml", "liveHistArmRetry",
      "liveHistRetryKit", "wireChartSave"]],
    ["renderLiveMonthIntraday", "INTRA",
     ["$", "Chart", "_mensalPillsBar", "_wireMensalPills",
      "chartSaveBtn", "chartTheme", "esc", "fmtMonth", "kpiCardsHtml",
      "liveHistArmRetry", "liveHistRetryKit", "wireChartSave"]],
    # [1.0.0.52] THE SECOND MODULE (claude's P3 on 51 — "the carteira
    # module alone has 206 functions, and the other eight modules
    # have no runtime cases"): 20-company-charts.js joins the run set
    # with the valuation renderer — this round's headline change (the
    # TABS branch) lives in renderValSubtab, and the gate executes it
    # with the valuation renderer — the 52 round's headline change
    # lived in renderValSubtab; the 53 revert retired the tabs shape
    # ("revert to just 1 page") and the gate keeps executing the
    # FLAT walk (the one the renderer owns again).
    ["renderValSubtab", "'overview',PANEL,VAL_FLAT",
     ["PageGrids", "mountValCharts", "valSectionsHtml"]],
    # [1.0.0.67] THE LOADER RUNS join the ledger (z.ai's one-thing on
    # the .66 reviews: the harness now DRIVES the boot loaders — the
    # .66's F1 shipped a period bar wired into the wrong loader and
    # every python pin stayed green). loadHistSubtab runs over a
    # synchronous-thenable fetch stub; its free names are the
    # renderer chain it rides. _histFail runs over the recording
    # panel; ``esc`` is its only free name.
    ["loadHistSubtab", "'valuation',undefined",
     ["renderValSubtab"]],
    ["_histFail", "HIST_FAIL_PANEL,'valuation','1A','Erro: fonte fora do ar'",
     ["esc"]],
    # [1.0.0.68] THE POPSTATE RUN (mistral's F-1 pin shape on the .67:
    # "a carteiraPop run over a stubbed history asserting the pane
    # repaints on pop belongs in the same harness") — the Alocação's
    # dead Back/Forward leg drove green for eight rounds because no
    # gate ever drove the popstate handler. Its free names are all
    # provided fixtures (st, CART_VIEW_IDS, the loaders) — an EMPTY
    # ledger is the contract (a NEW synthesized name here is a
    # mispaste or a real closure dependency the pin must adopt).
    ["carteiraPop", "",
     []],

    # [1.0.0.68] THE REJECTION RUN (deepseek's P3-1 on the .67): the
    # loader's own .catch — the real async rejection path — drives the
    # chain now (a rejecting thenable propagates through each .then
    # without a rejection handler, the .catch tail invokes the real
    # _histFail). Only ``esc`` reads free (the error line's own
    # escape); renderValSubtab is never reached on a rejection.
    ["loadHistSubtab", "'valuation','1A'",
     ["esc"]],
    # [1.0.0.68] THE ANNUAL-SLICE RUNS (deepseek's P2-3 + openai's
    # P2 + mistral's F-6): _valRangeSlice is a pure function — the
    # pure-run executor keeps its return value for the checks. No
    # free names (Date/String ride the real globals).
    ["_valRangeSlice", "SLICE_ANNUAL_LAST,'1m'", []],
    ["_valRangeSlice", "SLICE_ANNUAL_NOW,'6m'", []],
    ["_valRangeSlice", "SLICE_ANNUAL_LAST,'1y'", []],
    ["_valRangeSlice", "SLICE_MONTHLY,'6m'", []],
    # [1.0.0.69] the four-pane sweep (one run per alocacao-* slug,
    # each with its own checks) + the cross-level FORWARD (openai's
    # P3 on the .68: one destination slug proved one branch — the
    # sweep proves all four panes, the forward proves the pane arms
    # before the first render over a deferred loadLevel). The runs
    # ride LAST in the harness's runs array (the appended IIFEs).
    ["carteiraPop", "", []],
    ["carteiraPop", "", []],
    ["carteiraPop", "", []],
    ["carteiraPop", "", []],
    ["carteiraPop", "", []],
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
    # [1.0.0.52] THE WRITE LEDGER (claude's P2 on 51 — RAN on the 51
    # tree: `zzUndeclaredWrite = 1;` added inside renderProventos
    # passed all three gate tests, because the scope's set trap
    # accepted every write without recording). No renderer may write
    # to a synthesized name — a write that lands here is the mispaste
    # class whatever round reintroduces it.
    writers = [r for r in data["runs"] if r["writes"]]
    assert not writers, writers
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
    anchor = ("  function renderProventos(j, opts) {\n"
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


def test_the_gate_names_the_undeclared_write_52(tmp_path):
    """[1.0.0.52] claude's P2 on 51 (RAN the shape: the injection
    passed all three gate tests) — THE WRITE LEDGER: the 51 scope's
    set trap accepted every write without recording, so a
    ``zzUndeclaredWrite = 1;`` pasted into a renderer was invisible
    to the read-only ledger. The write that resolves through the
    with-scope to a synthesized name is recorded now — this pin owns
    the class: inject the exact write, the gate must name it."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + "    zzUndeclaredWrite52 = 1;\n", 1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    prov = next(r for r in data["runs"] if r["fn"] == "renderProventos")
    assert "zzUndeclaredWrite52" in prov["writes"], (
        "the gate FAILED to name the undeclared write — the write "
        "ledger is broken, fix the harness", prov)


def test_the_mask_survives_regex_literals_and_templates_52(tmp_path):
    """[1.0.0.52] deepseek's P3 + openai's P2 on 51 — THE MASK'S OWN
    CLASS: a regex literal carrying a brace or a quote (``/["'}]/``)
    used to flip the mask into string mode and the brace-matched
    extraction mis-bounded the function body; a nested template
    literal closed template mode at the INNER backtick. Inject BOTH
    shapes into a doctored renderProventos: the gate must still find
    the function, run it clean, and the ledger must stay exactly the
    golden contract (a broken mask answers 'function not found' or a
    throw — this pin turns that loud)."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + (
            "    var reZ52 = /[\"'}]{2}/g;\n"
            "    var tplZ52 = `a ${`b ${reZ52.source}`} c`;\n"
            "    if (tplZ52.length < 0) { box.innerHTML = tplZ52; }\n"),
        1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    runs = {r["fn"]: r for r in data["runs"]}
    prov = runs["renderProventos"]
    assert not prov["error"], prov
    # the declared names stay declared: neither declarator lands in
    # the free-name ledger (the multi-declarator + mask walk claimed
    # them — deepseek's second-declarator gap owned)
    assert "reZ52" not in prov["synthesized"], prov
    assert "tplZ52" not in prov["synthesized"], prov


def test_the_second_declarator_is_not_a_free_name_52(tmp_path):
    """[1.0.0.52] deepseek's P3 on 51 — THE MULTI-DECLARATOR GAP:
    ``var a = 1, b = 2;`` claimed only ``a`` (the first regex), so
    ``b`` stayed a "free name" — the with-proxy shadowed it with a
    stub, the run answered wrong values silently, and the ledger
    carried a spurious entry. Inject the exact shape: BOTH declarators
    are locals, neither lands in the ledger, and the destructuring
    head (``const {zzX, zzY} = …`` — z.ai's F-3) claims its pattern
    identifiers too."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + (
            "    var zzA52 = 1, zzB52 = 2;\n"
            "    const {zzX52, zzY52} = { zzX52: 1, zzY52: 2 };\n"
            "    if (zzA52 + zzB52 + zzX52 + zzY52 < 0) return;\n"),
        1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    prov = next(r for r in data["runs"] if r["fn"] == "renderProventos")
    assert not prov["error"], prov
    for name in ("zzA52", "zzB52", "zzX52", "zzY52"):
        assert name not in prov["synthesized"], (
            f"{name} is a DECLARED local — the multi-declarator/"
            "destructuring walk must claim it (deepseek's P3 + z.ai's "
            "F-3)", prov)


def test_the_mask_survives_keyword_position_regexes_53(tmp_path):
    """[1.0.0.53] openai's P2 + z.ai's F-4 on the 52 reviews — THE
    KEYWORD BRANCH WAS DEAD CODE: the 52 condition gated on
    ``prev === ' '``, but prev is only ever assigned NON-whitespace,
    so a regex after ``return`` read as DIVISION — its quote opened
    string mode, the brace-matched extractor mis-bounded the body,
    and two PRODUCTION sites already carry the shape today
    (20-company-charts.js's and 30-ticker-tools.js's ``return
    /…/``), passing only because their classes happen to be
    balanced. The keyword branch reads the nearest identifier run
    now; this pin injects the exact shape (a quote AND a brace
    inside the class, right after ``return``) and owns the class:
    the mask must survive it, the run stays clean, and the
    initializer's names stay declared."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + (
            "    var zzKw53 = false;\n"
            "    var zzGuard53 = function (v) {\n"
            "      if (!v) return /['\"}]{2}/.test('}}');\n"
            "      return false;\n"
            "    };\n"
            "    zzKw53 = zzGuard53(null);\n"
            "    if (zzKw53 && zzGuard53.source) { return; }\n"),
        1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    prov = next(r for r in data["runs"] if r["fn"] == "renderProventos")
    assert not prov["error"], prov
    assert "zzKw53" not in prov["synthesized"], prov
    assert "zzGuard53" not in prov["synthesized"], prov


def test_the_destructuring_claims_only_bindings_53(tmp_path):
    """[1.0.0.53] openai's P3 on the 52 reviews — THE OVER-CLAIM: the
    52 walk added EVERY identifier inside a destructuring pattern,
    so a property KEY (``{labels: localLabels}`` claimed ``labels``
    too) HID a genuine free reference from the ledger. The walk
    claims only what the pattern really BINDS now — the value side of
    ``key: target``, the shorthands, the rest elements, the left of
    a default, nested patterns — and this pin owns both directions:
    every binding stays a declared local, and a body read of the
    property KEY names itself in the ledger (the exact reference the
    52 over-claim hid)."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + (
            "    const {labels53: zzLocal53, zzShort53,"
            " zzNest53: {zzInner53}} = {labels53: 1, zzShort53: 2,"
            " zzNest53: {zzInner53: 3}};\n"
            "    const [zzHoleA53, , zzDef53 = 7, ...zzRest53] ="
            " [1, 2, 3, 4, 5];\n"
            "    var zzSum53 = zzLocal53 + zzShort53 + zzInner53"
            " + zzHoleA53 + zzDef53 + zzRest53.length;\n"
            "    if (typeof labels53 !== 'undefined' || zzSum53 < 0)"
            " { return; }\n"),
        1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    prov = next(r for r in data["runs"] if r["fn"] == "renderProventos")
    assert not prov["error"], prov
    # every BINDING is a declared local — none lands in the ledger
    for name in ("zzLocal53", "zzShort53", "zzInner53", "zzHoleA53",
                 "zzDef53", "zzRest53"):
        assert name not in prov["synthesized"], (
            f"{name} is a BINDING of the destructured declaration — "
            "the constrained grammar must claim it", prov)
    # the property KEY is NOT a binding: the body's read of
    # ``labels53`` is a genuine free reference the 52 over-claim hid
    assert "labels53" in prov["synthesized"], (
        "``labels53`` is a property KEY, never a binding — its body "
        "read must name itself in the ledger (the 52 over-claim hid "
        "exactly this class)", prov)


def test_the_harness_selftest_and_the_dead_branch_detector_54():
    """[1.0.0.54] z.ai's ship-it-differently + claude 2's P3, both on
    the 53 reviews — THE GRAMMAR FIXES RIDE THEIR OWN COUNTEREXAMPLES
    (both node repros were eight lines and both failed the shipped
    harness): ``x.return / 2`` and ``x.void/2`` masked as REGEXES
    (the property run after a '.' is a name, never a keyword), and
    ``const {a, b = 2, ...rest} = x`` declared NOTHING (the lazy
    default-strip cut the head off an object pattern that carried a
    default INSIDE). The harness now runs its own self-test on every
    gate pass — and the DEAD-BRANCH DETECTOR (claude 2: an
    ``if (false) { which.boom(); }`` pasted into renderProventos
    passed all eight gate tests, hidden where no ledger can see it):
    a shipped module carries no literal-false condition, and the
    doctored-module half below proves the detector names one."""
    data = _run_harness()
    bad = [t for t in data.get("selfTest", []) if not t["ok"]]
    assert not bad, bad
    assert data.get("deadBranches") == [], data["deadBranches"]


def test_the_dead_branch_detector_names_a_paste_54(tmp_path):
    """[1.0.0.54] claude 2's P3 on the 53 reviews, the doctored half:
    the EXACT paste (``if (false) { which.boom(); }`` inside
    renderProventos) must turn the gate RED — the 53 shape passed
    all eight tests because a dead branch never executes, so no
    ledger can see it; the masked-source detector owns the class."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + "    if (false) { which.boom(); }\n", 1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    assert data.get("deadBranches"), (
        "the literal-false paste went unnamed — the dead-branch "
        "detector is broken, fix the harness", data.get("deadBranches"))
    assert "70-carteira-page.js" in data["deadBranches"][0]["file"]


def test_the_dead_branch_detector_spares_a_live_condition_55(tmp_path):
    """[1.0.0.55] openai's P3 on the 54 reviews — the 54 pattern
    accepted ``&``/``;`` right after the literal, so a LIVE
    condition (``if (true && ready)``) read as a dead branch: the
    false-positive class. The detector's contract is the simple
    literal ALONE inside the parens — a compound condition is a
    parser's job, never a regex's. The doctored module carries the
    compound condition and must stay CLEAN."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + "    if (true && _posLastData) { void 0; }\n", 1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    assert data.get("deadBranches") == [], (
        "a LIVE compound condition read as a dead branch — the "
        "detector's literal-only contract broke (openai's P3 on the "
        "54 reviews)", data.get("deadBranches"))


def test_the_dead_branch_detector_spares_a_live_loop_56(tmp_path):
    """[1.0.0.56] deepseek's P3-1 on the 55 reviews — the 55 regex
    matched ``while``/``for`` with the SAME six literals ``if`` owns,
    so the classic LIVE event-loop idiom (``while (1) { … break; }``)
    would fail the JS gate with a "dead branch" verdict that is
    wrong. The loop arms flag only the FALSY literals now
    (``!1`` · ``false`` · ``0`` — a loop that never runs its body IS
    dead); the truthy ones are the live idiom. The doctored module
    carries BOTH shapes and must flag exactly the falsy one."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + ("    while (1) { if (box) break; }\n"
                  "    while (true) { break; }\n"
                  "    while (false) { which.boom(); }\n"), 1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    found = data.get("deadBranches") or []
    assert found, (
        "the literal-false LOOP went unnamed — the falsy loop arm "
        "must still flag", found)
    assert all("while (false)" in f.get("found", "")
               for f in found), (
        "only the FALSY loop may flag — the live while (1) / while "
        "(true) idioms must stay clean (deepseek's P3-1)", found)


def test_the_dead_branch_detector_owns_the_for_cond_and_the_do_while_57(
        tmp_path):
    """[1.0.0.57] mistral's F4 + openai's P3-4 + z.ai's #9, converged
    on the 56 reviews — the two shapes the 56 regex got wrong:

    · ``for (; 0; )`` was MISSED (the regex required the literal
      right after ``(``, so an empty-init for with a literal-falsy
      COND sailed through — a dead loop by construction).
    · ``do { … } while (0)`` FALSE-POSITIVED (the 56 justification
      "a loop that never runs its body IS dead" is wrong for the
      do-while form, which runs its body ONCE — the C-macro idiom
      is a statement, not a dead loop).

    The doctored module carries all five shapes: the for-cond flags,
    BOTH do-whiles stay clean, and the live idioms keep their 56
    spare."""
    src = (ROOT / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    anchor = ("  function renderProventos(j, opts) {\n"
              "    var box = $('cart-proventos');\n"
              "    if (!box) return;\n")
    assert anchor in src, "the renderProventos anchor moved — update the pin"
    doctored = src.replace(
        anchor,
        anchor + ("    for (; 0; ) { which.boom1(); }\n"
                  "    for (; false; ) { which.boom2(); }\n"
                  "    do { zzRunOnce1(); } while (0);\n"
                  "    do { zzRunOnce2(); } while (false);\n"
                  "    while (1) { if (box) break; }\n"), 1)
    assert doctored != src, "the injection never landed"
    fake = tmp_path / "70-carteira-page.js"
    fake.write_text(doctored, encoding="utf-8")
    data = _run_harness(fake)
    found = data.get("deadBranches") or []
    flagged = [f.get("found", "") for f in found]
    # the for-cond arm flags BOTH falsy conds (the 56 miss)
    assert any("for (; 0;" in f for f in flagged), (
        "the empty-init falsy-cond for went unnamed — the [1.0.0.57] "
        "arm owns the cond slot now (mistral's F4)", flagged)
    assert any("for (; false;" in f for f in flagged), flagged
    # the do-whiles stay CLEAN — the body runs once (the 56
    # false-positive, retired)
    assert not any("while (0)" in f for f in flagged), (
        "a do-while's body RUNS ONCE — `do { … } while (0)` is not a "
        "dead branch however falsy the cond reads", flagged)
    assert not any("while (false)" in f for f in flagged), (
        "the do { … } while (false) twin stays clean too", flagged)
    # the live idiom keeps its 56 spare
    assert not any("while (1)" in f for f in flagged), flagged


def test_the_loader_runs_paint_the_panes_dom_contract_67():
    """[1.0.0.67] THE LOADER-SURFACE PINS (z.ai's one-thing on the
    .66 reviews, executed: "extend the JS smoke harness beyond
    renderers to the boot loaders — assert any new affordance the
    round introduced actually paints"). The .66's P1 (F1) shipped the
    1A/3A/5A period bar wired into the WRONG loader — every python
    pin green, nothing to click. The harness now drives the REAL
    loadHistSubtab over a fetch stub: the bar must paint FIRST, with
    the payload's own periods. And the failed period refetch must
    RESTORE the last good render + a retry line (openai's P2 — the
    .66 wiped the pane, destroyed the bar, and stranded the error
    with _loaded true and no route back)."""
    data = _run_harness()
    by_fn = {}
    for r in data["runs"]:
        by_fn.setdefault(r["fn"], []).append(r)
    loader = by_fn.get("loadHistSubtab")
    assert loader, "the loader run is missing from the harness"
    checks = loader[0].get("checks") or {}
    assert checks.get("barPaintedFirst") is True, (
        "the period bar never painted through loadHistSubtab — the "
        "affordance is wired somewhere that never runs (the .66's "
        "F1 class)", loader[0])
    assert checks.get("loaded") is True, loader[0]
    fail = by_fn.get("_histFail")
    assert fail, "the _histFail run is missing from the harness"
    fchecks = fail[0].get("checks") or {}
    assert fchecks.get("restoredWithRetry") is True, (
        "a failed period refetch must restore the last good render "
        "(bar included) + a retry line, never a stranded error",
        fail[0])
    assert fchecks.get("lastGoodCleared") is True, fail[0]


def test_the_popstate_and_rejection_runs_paint_their_contracts_68():
    """[1.0.0.68] THE TWO NEW GATE CLASSES the .67's one-thing asked
    for ("does this fix have a twin in the same family?" — the
    pattern the round proved twice: a fix's second half is where the
    regression lives):

    · THE POPSTATE RUN — mistral's F-1/openai's P2 on the .67: the
      Alocação panes' URLs shipped their PUSH half (the pills
      pushState) while carteiraPop parsed the perf/prov families
      only, so an in-app Back from …/alocacao-setor to
      …/alocacao-liquidez early-returned with the DOM still on the
      OLD pane and the pill's own guard swallowed the next click.
      The gate drives the REAL carteiraPop over a popped
      alocacao-liquidez URL: the pane state follows the URL, the
      sector filter clears, and loadAlloc repaints exactly once.
    · THE REJECTION RUN — deepseek's P3-1: the .67's loader gates
      drove the success order (a synchronous thenable) and _histFail
      directly; the loader's own .catch never ran. A rejecting
      thenable walks the real chain — the last good render restores
      with the retry line, and the _loading guard releases."""
    data = _run_harness()
    by_fn = {}
    for r in data["runs"]:
        by_fn.setdefault(r["fn"], []).append(r)
    pop = by_fn.get("carteiraPop")
    assert pop, "the carteiraPop run is missing from the harness"
    pchecks = pop[0].get("checks") or {}
    assert pchecks.get("allocRepaintsOnPop") is True, (
        "a Back/Forward between the alocacao-* panes must repaint the "
        "popped pane (the .67's dead leg — the push half shipped, the "
        "pop half didn't)", pop[0])
    assert pchecks.get("sectorFilterCleared") is True, pop[0]
    # the rejection run is the SECOND loadHistSubtab run (the first
    # is the .67 success-order run)
    loaders = by_fn.get("loadHistSubtab") or []
    assert len(loaders) >= 2, (
        "the rejection run is missing — the .catch path never drove "
        "under the gate", loaders)
    rchecks = loaders[-1].get("checks") or {}
    assert rchecks.get("rejectionRestoresLastGood") is True, (
        "a rejected period refetch must restore the last good render "
        "+ the retry line through the loader's own .catch (the real "
        "async chain, not the direct _histFail run)", loaders[-1])
    assert rchecks.get("loadingCleared") is True, loaders[-1]


def test_the_annual_slice_runs_own_their_semantics_68():
    """[1.0.0.68] THE ANNUAL-SLICE PINS (deepseek's P2-3 + openai's
    P2 + mistral's F-6 — three reviews, one finding): the Juros
    page's annual chart under the global 1M/3M/6M windows. The .67
    sliced annual YYYY labels with the year-prefix rule and a
    21-trading-days tail — a 1M click over a series ending last
    year answered the WHOLE history (openai's node repro). The
    annual series now owns its range semantics: a sub-year window
    answers the picked YEAR (the year in progress, else the latest),
    the tail counts YEARS, and _valApplyRange paints the note that
    names the year (checked at the run level through the slice's
    own annual_subyear marker)."""
    data = _run_harness()
    slices = [r for r in data["runs"] if r["fn"] == "_valRangeSlice"]
    assert len(slices) == 4, (
        "the annual-slice runs are missing from the harness", slices)
    by_label = {r["label"]: r for r in slices}
    c1 = (by_label.get("SLICE_ANNUAL_LAST,'1m'", {})
              .get("checks") or {})
    assert c1.get("subyearPicksLatestYear") is True, (
        "a sub-year window over a series ending last year must answer "
        "the LATEST annual point — never the 21-day tail that served "
        "the whole history", by_label.get("SLICE_ANNUAL_LAST,'1m'"))
    c2 = (by_label.get("SLICE_ANNUAL_NOW,'6m'", {})
              .get("checks") or {})
    assert c2.get("subyearPicksCurrentYear") is True, (
        "a sub-year window over a series carrying the current year "
        "must answer the current year", c2)
    c3 = (by_label.get("SLICE_ANNUAL_LAST,'1y'", {})
              .get("checks") or {})
    assert c3.get("oneYearCountsYears") is True, c3
    c4 = (by_label.get("SLICE_MONTHLY,'6m'", {})
              .get("checks") or {})
    assert c4.get("monthlySixMonths") is True, (
        "the MONTHLY labels keep the trading-month semantics — the "
        "annual round changed the annual family only", c4)

"""tests/webui/test_static_assets_colors.py — [1.0.0.33] THE
COLORS-REGISTRY GUARD, FINALLY SHIPPED.

The 1.0.0.33 audit's P3: three citations (00-bootstrap.js:132 ·
skills/_colors/vocab.py:45 · tests/webui/conftest.py's old map)
named ``tests/webui/test_colors_registry.py`` as the guard asserting
the JS client mirrors equal the Python registry — the file never
existed, and the conftest map's drift kept that invisible. The guard
lives here now: TK_SUFFIX_COLORS / TK_SUFFIX_LABELS / ISIN_TYPE_
COLORS are extracted straight from the JS source (kept
JSON-parseable by contract — quoted keys) and compared against
skills/_colors/vocab.py's registry dicts.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from tests.webui.conftest import REPO

_APP_JS = REPO / "webui" / "static" / "js" / "modules" / "00-bootstrap.js"
_VOCAB = REPO / "skills" / "_colors" / "vocab.py"


def _js_dict(name: str) -> dict:
    """Extract one ``var NAME = {…};`` literal from the JS source and
    parse it as JSON (the literals are kept JSON-parseable by the
    file's own contract — quoted keys, no trailing commas)."""
    src = _APP_JS.read_text(encoding="utf-8")
    m = re.search(rf"var {name}\s*=\s*(\{{.*?\}});", src, re.S)
    assert m, f"00-bootstrap.js no longer declares `var {name}`"
    return json.loads(m.group(1))


def _py_dict(name: str) -> dict:
    import importlib.util
    spec = importlib.util.spec_from_file_location("vocab_mod", _VOCAB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return dict(getattr(mod, name))


def test_ticker_suffix_colors_mirror_the_registry():
    """The ticker-ending hues (ON yellow · PN green · PNA violet ·
    PNB rose · UNIT sky · BDR orange + the market-suffix letters)
    stay IDENTICAL on both sides — a pill painted on the client must
    never disagree with the same pill painted server-side."""
    js = _js_dict("TK_SUFFIX_COLORS")
    py = _py_dict("TICKER_SUFFIX_COLORS")
    assert js == py, (
        f"TK_SUFFIX_COLORS drifted from skills/_colors/vocab.py: "
        f"{ {k: (js.get(k), py.get(k)) for k in set(js) | set(py) if js.get(k) != py.get(k)} }"
    )


def test_ticker_suffix_labels_mirror_the_registry():
    """The tooltips ride the same identity contract (a label that
    drifts alone lies about a hue the user just learned)."""
    js = _js_dict("TK_SUFFIX_LABELS")
    py = _py_dict("TICKER_SUFFIX_LABELS")
    assert js == py, (
        f"TK_SUFFIX_LABELS drifted from skills/_colors/vocab.py: "
        f"{ {k: (js.get(k), py.get(k)) for k in set(js) | set(py) if js.get(k) != py.get(k)} }"
    )


def test_isin_type_colors_mirror_the_registry():
    """The ISIN security-type hues (ACNOR/ACNPR/ACNPA/ACNPB/CDAM/UNT/
    BDR/CTF/PA) stay IDENTICAL on both sides."""
    js = _js_dict("ISIN_TYPE_COLORS")
    py = _py_dict("ISIN_TYPE_COLORS")
    assert js == py, (
        f"ISIN_TYPE_COLORS drifted from skills/_colors/vocab.py: "
        f"{ {k: (js.get(k), py.get(k)) for k in set(js) | set(py) if js.get(k) != py.get(k)} }"
    )


def test_family_ticker_colors_mirror_the_registry():
    """[1.0.0.61] THE OPTIONS FAMILY — the user's Busca report
    ("EQUITY-DERIVATE - OPTION ON EQUITIES … all have different
    random color"): the family hues must stay IDENTICAL on both
    sides (a drifted JS family paints the rainbow again — an
    option's strike digits never match the suffix palette)."""
    import json as _json
    js_src = _APP_JS.read_text(encoding="utf-8")
    m = re.search(r"var TK_FAMILY_COLORS\s*=\s*(\{.*?\});",
                  js_src, re.S)
    assert m, "00-bootstrap.js no longer declares TK_FAMILY_COLORS"
    # unquoted JS keys + single-quoted hues → JSON (this literal's
    # own shape — hex colors carry no apostrophes)
    lit = re.sub(r"([\{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:",
                 r'\1"\2":', m.group(1)).replace("'", '"')
    js = _json.loads(lit)
    py = _py_dict("FAMILY_TICKER_COLORS")
    # one-way containment: every family the CLIENT paints must be
    # identical server-side (the server owns extra families the
    # client never paints — termo rides the suffix palette there)
    drift = {k: (js[k], py.get(k)) for k in js if js[k] != py.get(k)}
    assert not drift, f"TK_FAMILY_COLORS drifted from vocab.py: {drift}"
    # the options family owns its rose (the vocabulary's own
    # "OPTION ON EQUITIES" hue — one color for the whole family)
    assert js.get("options", {}).get("base") == "#fb7185"


def test_the_options_family_and_the_compound_ctgy_color():
    """[1.0.0.61] the options family answers ONE hue for every option
    ticker, and the compound B3 category value ("EQUITY-DERIVATE -
    OPTION ON EQUITIES") reads the longest vocabulary entry it
    contains — the same rose — instead of the hash fallback."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("vocab_mod", _VOCAB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]

    assert mod.family_ticker_color(
        "PETRA357", "options") == "#fb7185"
    # an option's strike digits never match the suffix palette — the
    # family hue must own the pill, never the whole-ticker hash
    assert mod.ticker_suffix("PETRA357") == "357"
    assert mod.ticker_suffix_color("PETRA357") != "#fb7185"
    # the compound category value reads its family's own hue
    assert mod.scty_ctgy_color(
        "EQUITY-DERIVATE - OPTION ON EQUITIES") == "#fb7185"
    # …and the plain exact values keep their own registry hues
    # (EQUITY-DERIVATE alone is an MKT vocabulary value — the CTGY
    # lookup correctly leaves it to the stable hash)
    assert mod.scty_ctgy_color("OPTION ON EQUITIES") == "#fb7185"
    assert mod.mkt_name_color("EQUITY-DERIVATE") == "#dc2626"

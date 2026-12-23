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

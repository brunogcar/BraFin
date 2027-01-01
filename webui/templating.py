"""webui/templating.py — ONE shared Jinja2Templates instance.

[WebUI v1.5] pages.py and api.py used to build two separate
Jinja2Templates(directory="webui/templates") envs — CWD-relative (launching
from another directory → TemplateNotFound) and duplicated (two template
caches, globals could drift). This module is the single owner now:

  - Directory resolved from __file__ (works from any CWD).
  - One Jinja env shared by every route module.
  - [WebUI v2.0.2] The ``tojson`` filter (json.dumps + ``</`` escaped +
    Markup-safe) for the #nav-catalog JSON island in base.html — plain
    Jinja2 ships no tojson (Flask's filter), and an autoescaped ``&quot;``
    storm inside a <script> is exactly the drift this module owns.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.templating import Jinja2Templates
from markupsafe import Markup

# webui/templating.py → webui/templates/
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _tojson(value) -> Markup:
    """json.dumps for inline <script> islands: ``</`` escaped (a closing
    tag inside a string can't end the script early), non-ASCII kept,
    marked safe (autoescape must not turn the quotes into &quot;)."""
    dumped = json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
    return Markup(dumped)


templates.env.filters["tojson"] = _tojson

# [1.0.0.68] THE STRUCTURAL CACHE-BUSTER — asset_v rides core's ONE
# version stamp. The family discipline (?v=234… bumped by hand on
# every asset round) missed EIGHT consecutive rounds (.60–.67 all
# changed JS while base.html's tags stayed ?v=234 from .59), so every
# cached browser kept serving the .59 modules and each shipped JS fix
# read as "you didnt do what i asked" — the Presença tickers' "—"
# (the .67 tkPill branch never loaded), the Histórico's period bar,
# the Alocação's pane URLs. The tag now reads the process's own
# version: every round bumps core.version (the ONE stamp discipline
# the repo already keeps), every restart re-renders the tags, and the
# browser refetches the family the same day the code ships. The
# vendor files stay ?v=47 (frozen third-party libs, they never
# change). The pin family in tests/webui/test_static_assets.py moved
# from the literal-version assertions (which could only compare
# base.html against itself) to the dynamic contract.
from webui.ports import BRAFIN_VERSION as _APP_VERSION  # noqa: E402

templates.env.globals["asset_v"] = _APP_VERSION

# [WebUI v2.0.2] nav_catalog — the template global base.html's #nav-catalog
# island renders from (webui.nav: the slug catalogs' ONE home; intra-webui
# import — nav.py still imports nothing, the frozen boundary row set
# unchanged).
from webui.nav import nav_catalog as _nav_catalog  # noqa: E402

templates.env.globals["nav_catalog"] = _nav_catalog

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

# [1.0.0.68] THE STRUCTURAL CACHE-BUSTER — asset_v rode core's ONE
# version stamp. The family discipline (?v=234… bumped by hand on
# every asset round) missed EIGHT consecutive rounds (.60–.67 all
# changed JS while base.html's tags stayed ?v=234 from .59), so every
# cached browser kept serving the .59 modules and each shipped JS fix
# read as "you didnt do what i asked" — the Presença tickers' "—"
# (the .67 tkPill branch never loaded), the Histórico's period bar,
# the Alocação's pane URLs. The tag read the process's own version:
# every round bumps core.version (the ONE stamp discipline the repo
# already keeps), every restart re-renders the tags, and the browser
# refetches the family the same day the code ships. The vendor files
# stay ?v=47 (frozen third-party libs, they never change).
#
# [1.0.0.69] THE FINGERPRINT JOINS (the four .68 reviews' one
# residual — deepseek P2-1, openai's third P2, z.ai P3-4, claude's
# note: the version stamp is only as strong as the bump discipline —
# an asset-only edit without a core/version.py bump reproduces the
# .60–.67 stale-cache class exactly). asset_v now answers
# ``{version}-{fingerprint8}`` where the fingerprint is a content
# hash over the live module/CSS trees (sha1 over every file's bytes,
# folded over the sorted relative paths — ~1-2 MB, one startup pass).
# ANY edit to static/js/modules/**.js or static/css/*.css changes
# every ?v= URL by construction, version bump or not; a round that
# ONLY bumps the version still busts too (the stamp rides the head
# of the string — the human-readable half). Content-derived beats
# discipline-derived: the miss class is dead by construction, not by
# habit.
from webui.ports import BRAFIN_VERSION as _APP_VERSION  # noqa: E402


def _asset_fingerprint(root: Path | None = None) -> str:
    """The live js/css trees' content hash (8 hex) — the cache-buster's
    change signal. Sorted relative paths × sha1(bytes), folded — a
    rebuilt checkout with identical content answers the identical
    fingerprint (mtime never rides), and ANY byte-level asset edit
    answers a different one. Vendor files stay OUTSIDE the walk
    ([1.0.0.70], z.ai's P3-1 on the .69 — the old docstring CLAIMED
    they rode it and they never did, measured live): their tags are
    frozen by policy (?v=47 in the tags), and a deliberate vendor
    bump edits the tag number itself, which busts by construction.
    ``root`` (tests) points the walk at another tree — the pin family
    builds a temp static dir and proves the CONTENT derivation."""
    import hashlib
    base_root = root if root is not None else \
        Path(__file__).resolve().parent / "static"
    h = hashlib.sha1()
    for sub in ("js", "css"):
        base = base_root / sub
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(base_root)).encode())
                h.update(b"\0")
                h.update(hashlib.sha1(p.read_bytes()).digest())
    return h.hexdigest()[:8]


# [1.0.0.70] THE DEV-RELOAD REHASH (openai's P3 + deepseek's P3-4 on
# the .69): _ASSET_V used to be a single import-time constant — a
# ``--reload`` run whose watcher only fires on PYTHON edits kept
# serving the OLD fingerprint after a js/css-only edit (the browsers
# re-missed the very class .68 was built to kill). The trees' max
# mtime is the cheap guard: unchanged trees answer the cached pair
# (stat() only, ~0.1ms), any moved mtime re-hashes ONCE — the
# production process (static trees never move) never re-hashes.
_ASSET_V_STATE: dict = {"sig": None, "v": None}


def asset_v() -> str:
    """The version stamp — {version}-{content8}, re-hashed when the
    live trees' own mtimes move (a dev --reload cycle that edits
    js/css without restarting the Python process)."""
    base = Path(__file__).resolve().parent / "static"
    try:
        sig = max(
            (p.stat().st_mtime_ns
             for sub in ("js", "css") if (base / sub).is_dir()
             for p in (base / sub).rglob("*") if p.is_file()),
            default=0.0)
    except OSError:
        sig = 0.0
    hit = _ASSET_V_STATE
    if hit["v"] is None or hit["sig"] != sig:
        hit["sig"] = sig
        hit["v"] = f"{_APP_VERSION}-{_asset_fingerprint()}"
    return hit["v"]


# [1.0.0.70] the env global is the CALLABLE now (base.html's tags
# read {{ asset_v() }}): a js/css-only edit in a --reload run
# re-hashes on the next render instead of serving the import-time
# stamp (the .68 class, in miniature — openai's P3 + deepseek's
# P3-4 on the .69).
templates.env.globals["asset_v"] = asset_v

# [WebUI v2.0.2] nav_catalog — the template global base.html's #nav-catalog
# island renders from (webui.nav: the slug catalogs' ONE home; intra-webui
# import — nav.py still imports nothing, the frozen boundary row set
# unchanged).
from webui.nav import nav_catalog as _nav_catalog  # noqa: E402

templates.env.globals["nav_catalog"] = _nav_catalog

"""tests/webui/test_version_agreement.py — [1.0.0.7] THE ONE STAMP.

deepseek's P2 (1.0.0.5): "the API version is a second hard-coded copy"
— BRAFIN_VERSION lived in webui/services/public_api.py while
pyproject.toml carried its own stratum (1.0.0.1 at the time of the
review), and the MCP server read the public_api copy. The next bump
could leave /api/v1/health and the MCP handshake advertising the old
number while the package claims the new one.

core/version.py is the ONE importable source now; this file pins the
agreement across every surface that answers a version: pyproject (the
package), public_api.BRAFIN_VERSION (the REST door), mcp_server (the
MCP handshake), and the health payload's own body.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

from tests.webui.conftest import REPO


def test_every_version_surface_agrees():
    from core.version import __version__
    import webui.services.public_api as papi
    import mcp_server as mcps

    # the REST door's builder answers the one stamp
    assert papi.BRAFIN_VERSION == __version__
    # the MCP handshake advertises the same
    resp = mcps.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert resp["result"]["serverInfo"]["version"] == __version__
    # the health payload carries it in its own body
    body = papi.health_payload()
    assert body["version"] == __version__
    # [1.0.0.37] THE PACKAGE DERIVES THE STAMP (minimax's P2-14 on the
    # 1.0.0.36 reviews): pyproject no longer carries a second literal —
    # it declares the version DYNAMIC and reads core.version.__version__
    # through setuptools' attr mechanism. The agreement pin holds the
    # DERIVATION itself: dynamic declared, the attr pointed at the one
    # stamp's own home, and no version literal left in [project].
    data = tomllib.loads(
        (Path(REPO) / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" in data["project"].get("dynamic", []), (
        "pyproject must derive its version (dynamic = [\"version\"]) — "
        "a second hand-maintained literal is the drift class this "
        "file was born to kill")
    assert data["tool"]["setuptools"]["dynamic"]["version"] == {
        "attr": "core.version.__version__"}, (
        "the wheel's version must read the ONE stamp's own home — "
        "core.version.__version__")
    assert "version" not in data["project"], (
        "a literal version in [project] would override the derivation "
        "and re-open the drift")


def test_the_one_stamp_is_the_quadruple_patch():
    """The stamp's own shape: '1.0.0.N' — the four-part series the repo
    has answered since the cut (the [1.0.0.x] lineage a stale stratum
    like '1.0.0.1' would silently break)."""
    import re
    from core.version import __version__
    assert re.fullmatch(r"1\.0\.0\.\d+", __version__)

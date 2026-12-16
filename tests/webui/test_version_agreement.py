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
    # the package itself (pyproject) agrees — the drift is dead
    data = tomllib.loads(
        (Path(REPO) / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == __version__


def test_the_one_stamp_is_the_quadruple_patch():
    """The stamp's own shape: '1.0.0.N' — the four-part series the repo
    has answered since the cut (the [1.0.0.x] lineage a stale stratum
    like '1.0.0.1' would silently break)."""
    import re
    from core.version import __version__
    assert re.fullmatch(r"1\.0\.0\.\d+", __version__)

"""tests/webui/test_mcp_server.py — [1.0.0.5] THE CASCA'S MCP DOOR.

mcp_server.py (the repo-root stdio server): pinned in three layers —
the pure handler (the JSON-RPC contract: handshake, tools/list,
tools/call, the probe lists, the error codes), the tool semantics
(health + a quote's honest degrade, the builder set shared with the
REST door), and one REAL subprocess round-trip (stdin lines in, stdout
lines out — the transport any MCP client actually speaks).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from tests.webui.conftest import REPO

import mcp_server as mcps


@pytest.fixture(autouse=True)
def _isolated_default_root(tmp_path, monkeypatch):
    """The suite's own discipline, kept at the MCP door too: the tool
    calls resolve the DEFAULT data root when no client fixture rides —
    an isolated cfg.database_root keeps the repo's own database/ tree
    pristine (the engines' lazy data_dir() mkdirs land in tmp instead).
    """
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)


# ── the JSON-RPC contract ────────────────────────────────────────────────────

def test_initialize_answers_the_clients_own_protocol():
    """The handshake echoes the client's requested protocol version
    when it is one this server speaks (the MCP compat rule)."""
    resp = mcps.handle({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26",
                   "capabilities": {},
                   "clientInfo": {"name": "t", "version": "0"}},
    })
    assert resp["id"] == 1
    assert resp["result"]["protocolVersion"] == "2025-03-26"
    assert resp["result"]["serverInfo"]["name"] == "BraFin"
    assert resp["result"]["capabilities"]["tools"] == {}


def test_initialize_without_a_known_version_answers_the_latest():
    resp = mcps.handle({
        "jsonrpc": "2.0", "id": 2, "method": "initialize",
        "params": {"protocolVersion": "1999-01-01"},
    })
    assert resp["result"]["protocolVersion"] == "2025-06-18"


def test_notifications_never_answer():
    """A notification (no id) is fire-and-forget — the client would hang
    on an answer that must not exist."""
    assert mcps.handle({"jsonrpc": "2.0",
                        "method": "notifications/initialized"}) is None


def test_ping_and_the_probe_lists_answer_empty():
    """ping answers {}; the optional surfaces Claude probes answer their
    empty lists (a server that 32601s them is legal but noisier)."""
    assert mcps.handle({"jsonrpc": "2.0", "id": 3,
                        "method": "ping"})["result"] == {}
    assert mcps.handle({"jsonrpc": "2.0", "id": 4,
                        "method": "prompts/list"})["result"] == {"prompts": []}
    assert mcps.handle({"jsonrpc": "2.0", "id": 5,
                        "method": "resources/list"})["result"] == \
        {"resources": []}


def test_unknown_method_answers_32601():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 6,
                        "method": "nope/deep"})
    assert resp["error"]["code"] == -32601


# ── the tools surface ─────────────────────────────────────────────────────────

def test_tools_list_answers_seven_tools_with_schemas():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    tools = resp["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {
        "brafin_health", "brafin_quote", "brafin_company_profile",
        "brafin_company_valuation", "brafin_company_proventos",
        "brafin_macro", "brafin_painel",
    }
    for t in tools:
        assert t["description"]
        assert t["inputSchema"]["type"] == "object"
    # the four ticker tools carry the required argument
    for t in tools:
        if "ticker" in t["inputSchema"].get("properties", {}):
            assert t["inputSchema"]["required"] == ["ticker"]


def test_a_health_call_answers_text_json():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                        "params": {"name": "brafin_health",
                                   "arguments": {}}})
    content = resp["result"]["content"]
    assert content[0]["type"] == "text"
    data = json.loads(content[0]["text"])
    assert data["status"] == "ok"
    assert data["app"] == "BraFin"
    assert resp["result"]["isError"] is False


def test_a_quote_call_degrades_not_synced_hermetically():
    """The honest degrade as a TOOL result: the default root (the repo's
    empty database/) answers `not_synced` — the same vocabulary the
    REST door serves, from the same builder."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                        "params": {"name": "brafin_quote",
                                   "arguments": {"ticker": "PETR4"}}})
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data["ticker"] == "PETR4"
    assert data["status"] == "not_synced"


def test_a_quote_call_without_a_ticker_answers_32602():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                        "params": {"name": "brafin_quote",
                                   "arguments": {}}})
    assert resp["error"]["code"] == -32602


def test_an_unknown_tool_answers_32602():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                        "params": {"name": "brafin_nope",
                                   "arguments": {}}})
    assert resp["error"]["code"] == -32602


# ── the transport itself ──────────────────────────────────────────────────────

def test_the_stdio_round_trip_speaks_line_delimited_json():
    """One JSON per line in, one response per line out — the loop a real
    MCP client (Claude, LM Studio, the parent agent) actually drives.
    The handshake + the listing answer; notifications are swallowed."""
    lines = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18"}}),
        json.dumps({"jsonrpc": "2.0",
                    "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
    ]) + "\n"
    # the subprocess resolves the data root itself — give it its own
    # throwaway root so the repo's database/ stays pristine (the same
    # discipline the in-process tests above keep through the fixture)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ)
        env["WEBUI_DATA_ROOT"] = td
        proc = subprocess.run(
            [sys.executable, "mcp_server.py"],
            input=lines, cwd=str(REPO), env=env,
            capture_output=True, text=True, timeout=180,
        )
    assert proc.returncode == 0, proc.stderr
    out = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(out) == 2          # the notification never answers
    first = json.loads(out[0])
    second = json.loads(out[1])
    assert first["result"]["serverInfo"]["name"] == "BraFin"
    assert {t["name"] for t in second["result"]["tools"]} >= {"brafin_quote",
                                                             "brafin_painel"}


# ── [1.0.0.6] the standalone friendlies — the CLI flags ─────────────────────

def test_list_tools_flag_prints_the_surface_and_exits():
    """[1.0.0.6] THE BARE-RUN HONESTY — `python mcp_server.py` sat
    silent at a prompt (an stdio server WAITS on stdin by design —
    "the server runs but nothing happens" was literally true). The
    flag answers the tool surface flat on stdout, then exits 0 —
    no DB touched, no webui import (the engines stay asleep)."""
    proc = subprocess.run(
        [sys.executable, "mcp_server.py", "--list-tools"],
        cwd=str(REPO), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    out = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(out) == 8          # the 7 tools + the footer line
    for name in ("brafin_health", "brafin_quote", "brafin_painel"):
        assert any(ln.startswith(name) for ln in out), name


def test_help_flag_answers_the_usage():
    """[1.0.0.6] the other standalone friendly: -h/--help prints the
    usage (the flags table) and exits 0."""
    proc = subprocess.run(
        [sys.executable, "mcp_server.py", "--help"],
        cwd=str(REPO), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    assert "--list-tools" in proc.stdout

"""tests/webui/test_mcp_server.py — [1.0.0.5→1.0.0.7] THE CASCA'S MCP DOOR.

mcp_server.py (the repo-root stdio server): pinned in three layers —
the pure handler (the JSON-RPC contract: handshake, tools/list,
tools/call, the probe lists, the error codes), the tool semantics
(the company trio + the market pair, the builder set shared with the
REST door, the boundary validation, the stdout guard), and one REAL
subprocess round-trip (stdin lines in, stdout lines out — the
transport any MCP client actually speaks).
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
    assert resp["result"]["serverInfo"]["version"] == mcps._version()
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

def test_tools_list_answers_the_user_named_six_tools():
    """[1.0.0.7] THE TOOL SET — the user's own naming: no brafin_
    prefix; the company trio (financeiro / valuation / proventos) plus
    quote, macro and the new mercados. brafin_health, brafin_painel and
    brafin_company_profile are gone (health/painel stay the REST door's
    own surfaces; financeiro owns the company door)."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    tools = resp["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {"quote", "financeiro", "valuation",
                     "proventos", "macro", "mercados"}
    for t in tools:
        assert t["description"]
        assert t["inputSchema"]["type"] == "object"
        assert not t["name"].startswith("brafin_")
    # the four ticker tools carry the required argument
    for t in tools:
        if "ticker" in t["inputSchema"].get("properties", {}):
            assert t["inputSchema"]["required"] == ["ticker"]


def test_the_ticker_schemas_carry_the_boundary_pattern():
    """[1.0.0.7] openai's P2 — ONE input contract for BOTH doors: the
    ticker tools' JSON Schemas carry the SAME webui.validators pattern
    the REST boundary pins (a client-side validator sees the rule, not
    just the server-side -32602)."""
    from webui.validators import TICKER_PATTERN
    resp = mcps.handle({"jsonrpc": "2.0", "id": 71, "method": "tools/list"})
    tools = {t["name"]: t for t in resp["result"]["tools"]}
    for name in ("quote", "financeiro", "valuation", "proventos"):
        prop = tools[name]["inputSchema"]["properties"]["ticker"]
        assert prop["pattern"] == TICKER_PATTERN


def test_a_quote_call_degrades_not_synced_hermetically():
    """The honest degrade as a TOOL result: the default root (the repo's
    empty database/) answers `not_synced` — the same vocabulary the
    REST door serves, from the same builder."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                        "params": {"name": "quote",
                                   "arguments": {"ticker": "PETR4"}}})
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data["ticker"] == "PETR4"
    assert data["status"] == "not_synced"


def test_a_quote_call_without_a_ticker_answers_32602():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                        "params": {"name": "quote",
                                   "arguments": {}}})
    assert resp["error"]["code"] == -32602


def test_a_malformed_ticker_answers_32602_at_the_boundary():
    """[1.0.0.7] THE BOUNDARY TWIN — the REST door answers 422 for a
    malformed symbol before any engine sees it; the MCP door answers
    the protocol's own invalid-params for the same input (openai's P2:
    the two doors share the builders AND the input contract now)."""
    for bad in ("XXXX", "petr", "PETR4;", "A very long ticker string",
                "PETR11T?"):
        resp = mcps.handle({"jsonrpc": "2.0", "id": 11, "method": "tools/call",
                            "params": {"name": "quote",
                                       "arguments": {"ticker": bad}}})
        assert resp["error"]["code"] == -32602, bad
        assert "ticker" in resp["error"]["message"]
    # …and the boundary guards every ticker tool, not just quote
    for tool in ("financeiro", "valuation", "proventos"):
        resp = mcps.handle({"jsonrpc": "2.0", "id": 12, "method": "tools/call",
                            "params": {"name": tool,
                                       "arguments": {"ticker": "garbage"}}})
        assert resp["error"]["code"] == -32602, tool


def test_an_unknown_tool_answers_32602():
    resp = mcps.handle({"jsonrpc": "2.0", "id": 13, "method": "tools/call",
                        "params": {"name": "brafin_quote",
                                   "arguments": {}}})
    assert resp["error"]["code"] == -32602


def test_the_stdout_guard_keeps_the_jsonrpc_channel_clean(capsys):
    """[1.0.0.7] deepseek's P2 — STDOUT IS THE PROTOCOL: a builder (or
    an engine it wakes) that print()s to stdout would corrupt the
    line-delimited JSON-RPC stream. The handler redirects stdout to
    stderr around every tools/call; a noisy builder's text lands on
    stderr and the response still parses as one JSON line."""
    from webui.services import public_api as papi
    noisy = {"status": "ok", "ticker": "PETR4", "note": "noisy"}

    def _loud(ticker):
        print("A LOUD BUILDER PRINTING TO STDOUT")
        print("SECOND LINE", file=sys.stderr)
        return noisy

    orig = papi.quote_payload
    papi.quote_payload = _loud
    try:
        resp = mcps.handle({"jsonrpc": "2.0", "id": 14,
                            "method": "tools/call",
                            "params": {"name": "quote",
                                       "arguments": {"ticker": "PETR4"}}})
    finally:
        papi.quote_payload = orig
    captured = capsys.readouterr()
    assert "A LOUD BUILDER PRINTING TO STDOUT" not in captured.out
    assert "A LOUD BUILDER PRINTING TO STDOUT" in captured.err
    data = json.loads(resp["result"]["content"][0]["text"])
    assert data == noisy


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
    assert {t["name"] for t in second["result"]["tools"]} >= {"quote",
                                                              "mercados"}


def test_the_stdio_round_trip_keeps_stdout_json_only():
    """[1.0.0.7] The subprocess-level stdout discipline: EVERY stdout
    line of a handshake + tools/call session parses as JSON-RPC (a
    strict client never sees a stray line — the guard's own end-to-end
    pin). A quote tools/call against an empty root answers its honest
    degrade as ONE clean line."""
    lines = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18"}}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                    "params": {"name": "quote",
                               "arguments": {"ticker": "PETR4"}}}),
    ]) + "\n"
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
    assert len(out) == 2
    for ln in out:
        parsed = json.loads(ln)        # every line parses, no strays
        assert parsed["jsonrpc"] == "2.0"
    payload = json.loads(json.loads(out[1])["result"]["content"][0]["text"])
    assert payload["status"] == "not_synced"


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
    assert len(out) == 7          # the 6 tools + the footer line
    for name in ("quote", "financeiro", "valuation", "proventos",
                 "macro", "mercados"):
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


def test_the_version_flag_answers_the_one_stamp():
    """[1.0.0.7] --version reads core/version.py — the ONE stamp (the
    agreement test pins it against pyproject and the REST door)."""
    from core.version import __version__
    proc = subprocess.run(
        [sys.executable, "mcp_server.py", "--version"],
        cwd=str(REPO), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == __version__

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

# [1.0.0.38] THE FULL TIER (the suite-bloat round: "still over
# 1700 tests and almost 5 minutes, thats outrageous") — this file
# is repo-hygiene/machine-shape, not app logic, and it is the
# heaviest per-item cost on Windows (subprocess boots, AST sweeps
# of the whole tree). The default `python -m pytest -q` skips it;
# CI runs it (`-m full`), and a pre-release run on your machine
# should too: python -m pytest -q -m full
import pytest as _pytest_full
pytestmark = _pytest_full.mark.full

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
    own surfaces; financeiro owns the company door). [1.0.0.9] the
    seventh tool: emprestimos — the securities-lending door (the 🤝
    tab's own payload; the same builder set the REST door reads)."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    tools = resp["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {"quote", "financeiro", "valuation",
                     "proventos", "emprestimos", "termo", "macro",
                     "mercados"}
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
    the two doors share the builders AND the input contract now).
    [1.0.0.12] FULLMATCH — Python's `$` matches before a trailing
    newline, so "PETR4\\n" passed the old .match() while the REST
    door (pydantic's Rust regex) rejected it (claude's P3: the two
    doors disagreed on one symbol); fullmatch is the exact-boundary
    rule both doors share."""
    for bad in ("XXXX", "petr", "PETR4;", "A very long ticker string",
                "PETR11T?", "PETR4\n", "PETR4 "):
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


def test_a_request_without_an_id_is_silenced_like_a_notification():
    """[1.0.0.12] claude's P3 — the old rule only silenced
    notifications/*: an id-less REQUEST still got answered, and the
    spec's response for a message with no id is undefined. The honest
    answer for "no id" at every method is silence."""
    assert mcps.handle({"jsonrpc": "2.0",
                        "method": "initialize"}) is None
    assert mcps.handle({"jsonrpc": "2.0",
                        "method": "tools/list"}) is None
    assert mcps.handle({"jsonrpc": "2.0", "method": "ping"}) is None


def test_the_stdio_loop_reconfigures_both_streams_to_utf8(monkeypatch):
    """[1.0.0.12] claude's P1 (reproduced under PYTHONIOENCODING=cp1252):
    Windows' default stdio encoding for a piped process is the console
    code page, and the tool descriptions carry em-dashes the page
    cannot encode — tools/list answered INVALID UTF-8 (0x97) and a
    payload with emoji would raise UnicodeEncodeError mid-line, OUTSIDE
    the try. serve() reconfigures BOTH streams to UTF-8 before the
    first line; a stream that cannot reconfigure (a non-TextIO
    replacement) keeps whatever the platform gave it, best-effort."""
    import io

    calls: list[tuple[str, str]] = []

    class _FakeStream(io.TextIOBase):
        def reconfigure(self, **kw):
            calls.append((self._name, str(kw.get("encoding"))))

        def readline(self, *_a):
            return ""

        def write(self, *_a):
            return 0

        def flush(self):
            pass

    _in = _FakeStream(); _in._name = "stdin"
    _out = _FakeStream(); _out._name = "stdout"
    monkeypatch.setattr(mcps.sys, "stdin", _in, raising=False)
    monkeypatch.setattr(mcps.sys, "stdout", _out, raising=False)
    mcps.serve()
    assert calls == [("stdin", "utf-8"), ("stdout", "utf-8")]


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
        # [1.0.0.9] BRAFIN_NO_DOTENV — the hermetic shield: core.config
        # loads the repo's .env with override=True, and a user's real
        # WEBUI_DATA_ROOT line there would stomp the throwaway root this
        # test sets (the child then reads the USER'S populated tree and
        # the quote answers "ok" instead of the honest "not_synced" —
        # the exact failure the round fixes). The knob pins the child
        # to the process environment and nothing else.
        env["BRAFIN_NO_DOTENV"] = "1"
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
        # [1.0.0.9] BRAFIN_NO_DOTENV — the hermetic shield: core.config
        # loads the repo's .env with override=True, and a user's real
        # WEBUI_DATA_ROOT line there would stomp the throwaway root this
        # test sets (the child then reads the USER'S populated tree and
        # the quote answers "ok" instead of the honest "not_synced" —
        # the exact failure the round fixes). The knob pins the child
        # to the process environment and nothing else.
        env["BRAFIN_NO_DOTENV"] = "1"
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
    assert len(out) == 9          # [1.0.0.9] the 7 tools + the footer line; [1.0.0.14] the eighth (termo) joined
    for name in ("quote", "financeiro", "valuation", "proventos",
                 "emprestimos", "macro", "mercados"):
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


# ── [1.0.0.9] openai P2 — the malformed tool-name crash ─────────────────

def test_a_non_string_tool_name_answers_32602_not_a_crash():
    """[1.0.0.9] openai P2 — `{"name": []}` used to raise TypeError
    (unhashable) inside handle() and could KILL the stdio server. The
    boundary requires a STRING before the set membership: arrays,
    objects and None all answer JSON-RPC -32602."""
    for bad in ([], {"x": 1}, None, 42):
        resp = mcps.handle({"jsonrpc": "2.0", "id": 11,
                            "method": "tools/call",
                            "params": {"name": bad,
                                       "arguments": {"ticker": "PETR4"}}})
        assert resp["error"]["code"] == -32602, bad
        assert "Unknown tool" in resp["error"]["message"]


def test_the_stdio_loop_survives_a_broken_handler_line():
    """[1.0.0.9] THE LOOP'S OWN NET — an unexpected failure inside
    handle() answers ONE clean -32603 JSON-RPC line; the server keeps
    answering the NEXT line (a strict client never sees a dead
    server or a stray non-JSON line)."""
    # a handle() that explodes once — the net catches it
    orig = mcps.handle
    calls = {"n": 0}

    def _boom(msg):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("unexpected seam")
        return orig(msg)

    mcps.handle = _boom
    try:
        # drive serve() itself with a two-line stdin
        import io as _io
        import contextlib as _ctx

        lines = ("{\"jsonrpc\": \"2.0\", \"id\": 1, \"method\": \"ping\"}"
                 "\n{\"jsonrpc\": \"2.0\", \"id\": 2, \"method\": \"ping\"}"
                 "\n")
        fake_in = _io.StringIO(lines)
        fake_out = _io.StringIO()
        with _ctx.redirect_stdout(fake_out):
            with _redirect_stdin(fake_in):
                mcps.serve()
        out = [ln for ln in fake_out.getvalue().splitlines() if ln.strip()]
        assert len(out) == 2
        first = json.loads(out[0])
        assert first["error"]["code"] == -32603
        assert "RuntimeError" in first["error"]["message"]
        second = json.loads(out[1])
        assert second["result"] == {}          # the server kept answering
    finally:
        mcps.handle = orig


class _redirect_stdin:
    """The tiny stdin swap the loop test needs (serve() reads
    sys.stdin line by line)."""

    def __init__(self, stream):
        self._stream = stream

    def __enter__(self):
        self._saved = sys.stdin
        sys.stdin = self._stream
        return self

    def __exit__(self, *a):
        sys.stdin = self._saved
        return False


def test_the_emprestimos_tool_answers_the_lending_payload():
    """[1.0.0.9] THE SEVENTH TOOL — emprestimos: the securities-lending
    door (the 🤝 tab's own payload through public_api.lending_payload).
    Against an empty data root it degrades honestly — the same
    vocabulary every tool owns — and never raises."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 21,
                        "method": "tools/call",
                        "params": {"name": "emprestimos",
                                   "arguments": {"ticker": "PETR4"}}})
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["ticker"] == "PETR4"
    assert payload["source"].startswith("BDI")
    assert "kpis" in payload
    # the honest degrade on an empty root: no rows, the KPI's own "—"
    assert payload["rows"] == []
    # and the boundary rule rides for the new tool too
    resp = mcps.handle({"jsonrpc": "2.0", "id": 22,
                        "method": "tools/call",
                        "params": {"name": "emprestimos",
                                   "arguments": {"ticker": "not-a-ticker!"}}})
    assert resp["error"]["code"] == -32602


def test_the_termo_tool_answers_the_forward_payload():
    """[1.0.0.14] THE EIGHTH TOOL — termo: the equity-forward door (the
    🧮 Termo tab's own payload through public_api.termo_payload — the
    same builder the REST twin /api/v1/company/{t}/termo serves).
    Against an empty data root it degrades honestly (the empty
    sections list — no snapshot, no history, no charts) and never
    raises; the boundary rule rides for it too."""
    resp = mcps.handle({"jsonrpc": "2.0", "id": 31,
                        "method": "tools/call",
                        "params": {"name": "termo",
                                   "arguments": {"ticker": "PETR4"}}})
    assert resp["result"]["isError"] is False
    payload = json.loads(resp["result"]["content"][0]["text"])
    assert payload["ticker"] == "PETR4"
    assert "EQUITY FORWARD" in payload["source"]
    assert isinstance(payload["kpis"], list)
    # the honest empty-root degrade: the snapshot table rides with its
    # EMPTY rows (the tab's own degrade shape) and NO chart sections
    kinds = [sec.get("type") for sec in payload["sections"]]
    assert "chart" not in kinds
    assert kinds == ["table"]
    assert payload["sections"][0]["rows"] == []
    # and the boundary rule rides for the eighth tool too
    resp = mcps.handle({"jsonrpc": "2.0", "id": 32,
                        "method": "tools/call",
                        "params": {"name": "termo",
                                   "arguments": {"ticker": "XXXX"}}})
    assert resp["error"]["code"] == -32602

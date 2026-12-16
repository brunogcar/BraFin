"""mcp_server.py — [1.0.0.5] THE CASCA'S MCP DOOR.

A Model Context Protocol server over stdio: the same read-only
builders the /api/v1 REST door serves, exposed as TOOLS any MCP
client can call — the parent agent repo (brunogcar/agent), Claude,
LM Studio, Hermes-style agents. Part one's shape:

  - newline-delimited JSON-RPC 2.0 on stdin/stdout (the MCP stdio
    transport), one message per line, responses flushed immediately;
  - the spec's tools subset: initialize / notifications/* / ping /
    tools/list / tools/call (+ the empty lists Claude probes with:
    prompts/list, resources/list, resources/templates/list,
    logging/setLevel);
  - seven tools, all read-only, all local data (webui/services/
    public_api.py — the ONE builder set both doors share);
  - ZERO new dependencies: the loop is stdlib json/sys only (the
    agent repo's MCP stack was a deliberate SPINOFF §13.2 omission;
    the hand-rolled subset keeps requirements.txt as measured as it
    was). Pinned by tests/webui/test_mcp_server.py — handshake,
    listing, calls, and a real stdin→stdout subprocess round-trip.

Register with an MCP client:

    Claude / LM Studio / any MCP config:
      command: python
      args:    ["<repo>/mcp_server.py"]
      cwd:     <repo>            (the repo root resolves the data root)

Run standalone (type JSON-RPC lines, one per line):

    python mcp_server.py

[1.0.0.6] THE INTERACTIVE HONESTY — "the server runs but nothing
happens" was literally true and read like a hang: an stdio MCP
server WAITS on stdin by design (no line, no answer), so a bare
`python mcp_server.py` in a terminal sat silent forever. Two
friendlies now answer the bare run, without touching the protocol
contract (stdout stays JSON-RPC only):

  - a TTY-only stderr banner (a real MCP client pipes stdin — never
    a terminal — so clients never see it; a human at the prompt now
    reads what the server is waiting FOR, in the first second);
  - `--list-tools` — the 7 tools on stdout, then exit 0 (no DB touched:
    the engines stay asleep); `-h/--help` prints the usage.

Tool errors answer `isError: true` results (the spec's tool-error
channel); unknown METHODS answer -32601; unknown tools -32602; a
malformed line answers -32700 with id null — the client sees the
protocol's own vocabulary, never a stack trace.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# The repo root on sys.path — a client may launch with any cwd; the
# webui/data_sources/skills packages live HERE.
_REPO_ROOT = str(Path(__file__).resolve().parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# The protocol versions this server speaks (echo the client's own when
# it asks for one of these; otherwise answer the latest we support).
_SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
_LATEST_PROTOCOL = "2025-06-18"

_TOOLS = [
    {
        "name": "brafin_health",
        "description": "BraFin's machine state: version, the resolved "
                       "data root, and the database inventory verdict "
                       "(which synced source trees are present/missing).",
        "inputSchema": {"type": "object", "properties": {},
                        "additionalProperties": False},
    },
    {
        "name": "brafin_quote",
        "description": "Last SYNCED close for one B3 ticker (the "
                       "cotahist session's own truth — source named; "
                       "variation, volume, day range).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)"},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "brafin_company_profile",
        "description": "One company's identity + the ONE market "
                       "snapshot: name/sector/CNPJ/ISIN, last close, "
                       "market cap, enterprise value, class prices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)"},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "brafin_company_valuation",
        "description": "The full valuation ratios snapshot for one "
                       "company: P/L, P/VPA, EV/EBITDA, dividend yield, "
                       "ROE/ROA/ROIC, all 37 registry metrics, the "
                       "snapshot it computed from, data freshness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)"},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "brafin_company_proventos",
        "description": "The canonical proventos agenda for one ticker: "
                       "data-com/data-ex/pagamento, split-adjusted "
                       "rates, JCP gross/net basis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)"},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "brafin_macro",
        "description": "The macro digest: SGS/Focus-backed KPIs "
                       "(CDI, Selic, IPCA, câmbio) with their series.",
        "inputSchema": {"type": "object", "properties": {},
                        "additionalProperties": False},
    },
    {
        "name": "brafin_painel",
        "description": "The Painel digest: today's announced/paid/ex "
                       "proventos, insider clusters, corporate events, "
                       "the day's movers — plus the KPI row.",
        "inputSchema": {"type": "object", "properties": {},
                        "additionalProperties": False,
                        },
    },
]
_TOOL_NAMES = {t["name"] for t in _TOOLS}


def _payload(tool: str, arguments: dict) -> dict:
    """The ONE builder set — imported lazily (tools/list must answer
    with no DBs and no webui import cost; a tools/call is where the
    engines wake up)."""
    from webui.services import public_api as papi
    if tool == "brafin_health":
        return papi.health_payload()
    if tool == "brafin_quote":
        return papi.quote_payload(str(arguments.get("ticker", "")))
    if tool == "brafin_company_profile":
        return papi.company_profile_payload(
            str(arguments.get("ticker", "")))
    if tool == "brafin_company_valuation":
        return papi.valuation_payload(str(arguments.get("ticker", "")))
    if tool == "brafin_company_proventos":
        return papi.proventos_payload(str(arguments.get("ticker", "")))
    if tool == "brafin_macro":
        return papi.macro_payload()
    if tool == "brafin_painel":
        return papi.painel_payload()
    raise KeyError(tool)


def _ok(msg_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _err(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": code, "message": message}}


def _text_result(payload: dict) -> dict:
    return {"content": [{"type": "text",
                         "text": json.dumps(payload, ensure_ascii=False,
                                            default=str)}],
            "isError": False}


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message → one response (or None for notifications).

    Pure and synchronous — the tests call it directly; the stdio loop
    feeds it lines. Unknown methods -32601; unknown tools -32602; a
    tool's own failure answers the spec's isError channel."""
    if not isinstance(msg, dict):
        return _err(None, -32600, "Invalid Request")
    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if not isinstance(method, str):
        return _err(msg_id, -32600, "Invalid Request")

    # notifications (no id) never answer
    if msg_id is None and method.startswith("notifications/"):
        return None

    if method == "initialize":
        asked = params.get("protocolVersion") if isinstance(params, dict) \
            else None
        proto = asked if asked in _SUPPORTED_PROTOCOLS else _LATEST_PROTOCOL
        return _ok(msg_id, {
            "protocolVersion": proto,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "BraFin", "version": _version()},
        })
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {"tools": _TOOLS})
    if method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        if name not in _TOOL_NAMES:
            return _err(msg_id, -32602, f"Unknown tool: {name!r}")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _err(msg_id, -32602,
                        "Invalid params: arguments must be an object")
        if "ticker" in _tool_schema_required(name):
            tk = args.get("ticker")
            if not tk or not isinstance(tk, str):
                return _err(msg_id, -32602,
                            "Invalid params: missing required 'ticker'")
        try:
            return _ok(msg_id, _text_result(_payload(str(name), args)))
        except Exception as e:        # the spec's isError channel
            return _ok(msg_id, {
                "content": [{"type": "text",
                             "text": json.dumps(
                                 {"_error": f"{type(e).__name__}: {e}"},
                                 ensure_ascii=False)}],
                "isError": True,
            })
    # the empty-list probes Claude Desktop sends for optional surfaces
    if method == "prompts/list":
        return _ok(msg_id, {"prompts": []})
    if method == "resources/list":
        return _ok(msg_id, {"resources": []})
    if method == "resources/templates/list":
        return _ok(msg_id, {"resourceTemplates": []})
    if method == "logging/setLevel":
        return _ok(msg_id, {})
    return _err(msg_id, -32601, f"Method not found: {method}")


def _tool_schema_required(name: str) -> set:
    for t in _TOOLS:
        if t["name"] == name:
            return set(t["inputSchema"].get("required", []))
    return set()


def _version() -> str:
    try:
        from webui.services.public_api import BRAFIN_VERSION
        return BRAFIN_VERSION
    except Exception:
        return "0.0.0-dev"


def serve() -> None:
    """The stdio loop: one JSON message per line in, one response per
    line out (flushed — a client reads as we answer)."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = _err(None, -32700, "Parse error")
        else:
            resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


# ── [1.0.0.6] the standalone friendlies ───────────────────────────────
_USAGE = """BraFin MCP server (stdio, JSON-RPC 2.0 — one line per message).

  python mcp_server.py              the server: waits for JSON-RPC on
                                    stdin and answers on stdout (the
                                    MCP stdio transport — an MCP client
                                    drives it: Claude, LM Studio, the
                                    parent agent repo)
  python mcp_server.py --list-tools   the 7 brafin_* tools, then exit
  python mcp_server.py --version      the version the handshake answers

A bare run in a TERMINAL prints a one-screen banner to stderr (what
the server is waiting for) and keeps waiting — that is the protocol,
not a hang: nothing answers until a line arrives on stdin.
"""


def _tty_banner() -> None:
    """The human-at-the-prompt hello — STDERR only (stdout is the
    JSON-RPC channel, sacred even here), and TTY-only by the same
    call: a piped stdin (every real MCP client) never sees it."""
    print(
        "BraFin MCP — servidor stdio: aguardando JSON-RPC no stdin.\n"
        "  nada responde até chegar uma linha (é o protocolo, não um\n"
        "  travamento); Ctrl+C para sair.\n"
        "  --list-tools   lista as ferramentas (stdout) e sai\n"
        "  o uso normal é um CLIENTE MCP registrar este arquivo\n"
        "    (Claude / LM Studio / o agent-pai — docs/webui/API.md)",
        file=sys.stderr, flush=True,
    )


def _print_tools() -> None:
    """`--list-tools` — the tool surface on stdout, one line each (the
    engines stay asleep: no DB, no webui import — the same listing a
    `tools/list` answers, flattened for a terminal)."""
    for t in _TOOLS:
        print(f"{t['name']:<27} {t['description']}")
    print(f"({len(_TOOLS)} tools · schema completa: tools/list no "
          "protocolo — docs/webui/API.md)")


def main(argv: list[str] | None = None) -> None:
    """The CLI door: the flags answer and exit; the bare run serves."""
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help") for a in args):
        sys.stdout.write(_USAGE)
        return
    if "--version" in args:
        print(_version())
        return
    if "--list-tools" in args:
        _print_tools()
        return
    if sys.stdin.isatty():
        _tty_banner()
    serve()


if __name__ == "__main__":
    main()

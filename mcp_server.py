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
  - [1.0.0.9 → 1.0.0.14] eight tools (termo joined), all read-only,
  - all local data (webui/services/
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
  - `--list-tools` — the 8 tools on stdout, then exit 0 (no DB touched:
    the engines stay asleep); `-h/--help` prints the usage.

Tool errors answer `isError: true` results (the spec's tool-error
channel); unknown METHODS answer -32601; unknown tools -32602; a
malformed line answers -32700 with id null — the client sees the
protocol's own vocabulary, never a stack trace.
"""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

# The repo root on sys.path — a client may launch with any cwd; the
# webui/data_sources/skills packages live HERE.
_REPO_ROOT = str(Path(__file__).resolve().parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# [1.0.0.7] ONE ticker rule for BOTH doors — the same webui.validators
# definition the REST boundary pins (openai's P2). Importing it here is
# deliberately cheap (webui/__init__ is a docstring; the module is pure
# `re`) — the heavy webui.services chain stays lazy inside _payload.
from webui.validators import TICKER_PATTERN as _TICKER_PATTERN
from webui.validators import TICKER_RE as _TICKER_RE

# The protocol versions this server speaks (echo the client's own when
# it asks for one of these; otherwise answer the latest we support).
_SUPPORTED_PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18")
_LATEST_PROTOCOL = "2025-06-18"

_TOOLS = [
    # [1.0.0.7] THE TOOL SET, the user's own naming: "do we really need
    # to name them all brafin_?" — no prefix (the server's own identity
    # rides serverInfo; a client's tool list is already namespaced by
    # the server). The company trio the user asked for — financeiro /
    # valuation / proventos — plus quote, macro and the new mercados
    # ("besides macro we should have mercados as well"). brafin_health
    # and brafin_painel are gone (the user: "i dont see the relevance";
    # /api/v1/health and /api/v1/painel stay the REST door's own
    # surface), and brafin_company_profile folds away — financeiro is
    # the company door now. Carteira stays out by design (read-only
    # casca; the user: "for now carteira stays out as well").
    {
        "name": "quote",
        "description": "Last SYNCED close for one B3 ticker (the "
                       "cotahist session's own truth — source named; "
                       "variation, volume, day range).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "financeiro",
        "description": "One company's financial statements: the "
                       "Financeiro tab's own overview — TTM tables, the "
                       "latest DRE periods, margins.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "valuation",
        "description": "The full valuation ratios snapshot for one "
                       "company: P/L, P/VPA, EV/EBITDA, dividend yield, "
                       "ROE/ROA/ROIC, all 37 registry metrics, the "
                       "snapshot it computed from, data freshness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "proventos",
        "description": "The canonical proventos agenda for one ticker: "
                       "data-com/data-ex/pagamento, split-adjusted "
                       "rates, JCP gross/net basis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "emprestimos",
        "description": "The securities-lending positions for one "
                       "ticker (BDI 'Empréstimos de ativos'): the "
                       "loaned share balance, average price, the "
                       "day's contracts and the average lending "
                       "rate, with the per-session evolution chart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    # [1.0.0.14] the eighth tool: termo — the equity-forward book
    # (the 🧮 Termo tab's own payload; the same builder the new REST
    # twin /company/{t}/termo serves).
    {
        "name": "termo",
        "description": "The equity-forward (termo) book for one "
                       "ticker: the open contracts (OI), quantity, "
                       "financial value, forward price (PM) and the "
                       "PM-vs-spot ratio, with the per-session "
                       "history and both chart configs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string",
                           "description": "B3 ticker (PETR4)",
                           "pattern": _TICKER_PATTERN},
            },
            "required": ["ticker"],
            "additionalProperties": False,
        },
    },
    {
        "name": "macro",
        "description": "The macro digest: SGS/Focus-backed KPIs "
                       "(CDI, Selic, IPCA, câmbio) with their series.",
        "inputSchema": {"type": "object", "properties": {},
                        "additionalProperties": False},
    },
    {
        "name": "mercados",
        "description": "The market overview: the synced B3 indices "
                       "side by side (levels, KPIs, the cross-index "
                       "presence walk).",
        "inputSchema": {"type": "object", "properties": {},
                        "additionalProperties": False},
    },
]
_TOOL_NAMES = {t["name"] for t in _TOOLS}

# [1.0.0.7] the SAME ticker rule the REST door pins at its boundary —
# ONE definition for both doors (openai's P2: the two doors shared the
# builders but not the input contract; a malformed symbol reached the
# engines through MCP while REST answered 422). TICKER_RE rides the
# module import above (pure `re` — no webui.services cost).


def _payload(tool: str, arguments: dict) -> dict:
    """The ONE builder set — imported lazily (tools/list must answer
    with no DBs and no webui import cost; a tools/call is where the
    engines wake up)."""
    from webui.services import public_api as papi
    if tool == "quote":
        return papi.quote_payload(str(arguments.get("ticker", "")))
    if tool == "financeiro":
        return papi.financeiro_payload(str(arguments.get("ticker", "")))
    if tool == "valuation":
        return papi.valuation_payload(str(arguments.get("ticker", "")))
    if tool == "proventos":
        return papi.proventos_payload(str(arguments.get("ticker", "")))
    if tool == "emprestimos":
        return papi.lending_payload(str(arguments.get("ticker", "")))
    if tool == "termo":
        return papi.termo_payload(str(arguments.get("ticker", "")))
    if tool == "macro":
        return papi.macro_payload()
    if tool == "mercados":
        return papi.mercados_payload()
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

    # [1.0.0.7] notifications never answer; [1.0.0.12] a REQUEST with
    # no id doesn't either (claude's 1.0.0.12 P3 — the old rule only
    # silenced notifications/*: an id-less request still got answered,
    # and the spec's response for a message with no id is undefined —
    # the honest answer for "no id" at every method is silence).
    if msg_id is None:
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
        # [1.0.0.9] openai P2 — the name must be a STRING before the
        # set-membership test: `[] in {set}` raises TypeError for an
        # unhashable name (a list/dict-valued name) and the stray
        # exception escaped handle() — the stdio server DIED on one
        # malformed line instead of answering -32602.
        name = params.get("name") if isinstance(params, dict) else None
        if not isinstance(name, str) or name not in _TOOL_NAMES:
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
            # [1.0.0.7] the boundary twin of the REST door's 422 — the
            # SAME webui.validators rule, answered as the protocol's own
            # invalid-params code (a malformed symbol never reaches an
            # engine or a SQL string through this door either).
            # [1.0.0.12] FULLMATCH — Python's `$` matches before a
            # trailing newline, so `"PETR4\n"` passed .match() while
            # the REST door (pydantic's Rust regex) rejected it (claude's
            # P3: the two doors disagreed on one symbol). fullmatch is
            # the exact-boundary rule both doors now share.
            if _TICKER_RE.fullmatch(tk) is None:
                return _err(
                    msg_id, -32602,
                    f"Invalid params: ticker {tk!r} is not a B3 symbol "
                    f"(expected e.g. PETR4 / BOVA11 / NVDC34)")
        try:
            # [1.0.0.7] STDOUT IS THE PROTOCOL — deepseek's P2: any
            # builder (or an engine it wakes) that print()s to stdout
            # would corrupt the line-delimited JSON-RPC stream a strict
            # client parses. Every tools/call executes with stdout
            # redirected to stderr; the response itself is written by
            # serve() AFTER this guard closes, to the real stdout.
            with contextlib.redirect_stdout(sys.stderr):
                result = _payload(str(name), args)
            return _ok(msg_id, _text_result(result))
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
    # [1.0.0.7] the ONE stamp — core/version.py (the reviews' drift
    # finding: no second hard-coded copy; the agreement test pins it
    # against pyproject and the REST door's builder).
    from core.version import __version__
    return __version__


def serve() -> None:
    """The stdio loop: one JSON message per line in, one response per
    line out (flushed — a client reads as we answer).

    [1.0.0.9] THE LOOP'S OWN NET — an unexpected failure inside
    handle() (the kind the tool-name type check now answers as
    -32602, but any OTHER unguarded seam) must answer ONE clean
    JSON-RPC line (-32603, the spec's internal-error vocabulary)
    instead of killing the process: a strict client never sees a dead
    server mid-session and never sees a stray non-JSON line either.

    [1.0.0.12] THE WINDOWS ENCODING — claude's 1.0.0.12 P1 (reproduced
    under PYTHONIOENCODING=cp1252): Windows' default stdio encoding
    for a piped process is the console code page (cp1252), and the
    tool descriptions carry em-dashes the page cannot encode — a
    tools/list answered INVALID UTF-8 (0x97), and a payload with
    emoji would raise UnicodeEncodeError mid-line, killing the loop
    OUTSIDE the try. The loop now reconfigures BOTH streams to UTF-8
    before reading a single line (the MCP stdio contract IS UTF-8;
    a reconfigure-less stream — a non-TextIO replacement — keeps
    whatever the platform gave it, best-effort).

    [1.0.0.13] THE TWO TRANSPORT EDGES (claude's 1.0.0.12 P3-7):
    (a) stdin now reconfigures with errors="replace" — an INVALID
    byte sequence in a client's line (a stray \\xff\\xfe) used to raise
    UnicodeDecodeError inside the for-loop's own read, OUTSIDE every
    try, killing the server; now it answers -32700 Parse error like
    any other malformed line. (b) stdout reconfigures with
    newline="\\n" — Windows text mode translates "\\n" to CRLF, and a
    strict JSON-RPC stdio client reading line-delimited frames sees
    "\\r\\n" as part of the payload; the answers now end in a bare LF.
    """
    for _stream in (sys.stdin, sys.stdout):
        try:
            if _stream is sys.stdin:
                _stream.reconfigure(          # type: ignore[union-attr]
                    encoding="utf-8", errors="replace")
            else:
                _stream.reconfigure(          # type: ignore[union-attr]
                    encoding="utf-8", newline="\n")
        except Exception:
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = _err(None, -32700, "Parse error")
        else:
            try:
                resp = handle(msg)
            except Exception as e:  # the loop's net — never die on one line
                resp = _err(msg.get("id") if isinstance(msg, dict) else None,
                            -32603,
                            f"Internal error: {type(e).__name__}: {e}")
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
  python mcp_server.py --list-tools   the 8 tools, then exit
  python mcp_server.py --version      the version the handshake answers

A bare run in a TERMINAL prints a one-screen banner to stderr (what
the server is waiting for) and keeps waiting — that is the protocol,
not a hang: nothing answers until a line arrives on stdin.
"""


def _tty_banner() -> None:
    """The human-at-the-prompt hello — STDERR only (stdout is the
    JSON-RPC channel, sacred even here), and TTY-only by the same
    call: a piped stdin (every real MCP client) never sees it."""
    # [1.0.0.8] the door's own doc — the MCP chapter split from
    # API.md (the user's ask) now lives at docs/webui/MCP.md.
    print(
        "BraFin MCP — servidor stdio: aguardando JSON-RPC no stdin.\n"
        "  nada responde até chegar uma linha (é o protocolo, não um\n"
        "  travamento); Ctrl+C para sair.\n"
        "  --list-tools   lista as ferramentas (stdout) e sai\n"
        "  o uso normal é um CLIENTE MCP registrar este arquivo\n"
        "    (Claude / LM Studio / o agent-pai — docs/webui/MCP.md)",
        file=sys.stderr, flush=True,
    )


def _print_tools() -> None:
    """`--list-tools` — the tool surface on stdout, one line each (the
    engines stay asleep: no DB, no webui import — the same listing a
    `tools/list` answers, flattened for a terminal)."""
    for t in _TOOLS:
        print(f"{t['name']:<27} {t['description']}")
    # [1.0.0.8] the door's own doc — the MCP chapter split from
    # API.md now lives at docs/webui/MCP.md.
    print(f"({len(_TOOLS)} tools · schema completa: tools/list no "
          "protocolo — docs/webui/MCP.md)")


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

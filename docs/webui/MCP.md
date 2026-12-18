<- Back to [WebUI Overview](../WEBUI.md)

# 🧩 MCP.md — the MCP stdio door (mcp_server.py)

> The machine surface's other half: the same read-only builders the
> `/api/v1` REST door serves, exposed as TOOLS any Model Context
> Protocol client can call over stdio. The REST casca's own reference
> lives in [API.md](API.md) — the two doors, one builder set.

Last updated: 2026-12-19 (1.0.0.14 — the eighth tool `termo`, the
equity-forward book; the door's shape last touched at 1.0.0.7)

[1.0.0.8] Split from docs/webui/API.md (the user's ask: "API.md, perhaps
split into also MCP.md") — the REST casca stays in API.md, the MCP casca
gets its own home. Nothing about the server itself changed in this split.

## What it is

`python mcp_server.py` (repo root) is the casca's MCP door: the same
read-only builders the `/api/v1` REST door serves (`webui/services/
public_api.py` — the ONE builder set both doors share), exposed as TOOLS
any MCP client can call — the parent agent repo (brunogcar/agent),
Claude, LM Studio, Hermes-style agents. Read-only, local-data-only,
honest-degrading (a tool failure answers the spec's `isError: true`
result channel — the client sees the error, never a stack trace), and
ZERO new dependencies: the loop is stdlib `json`/`sys` only (the agent
repo's MCP stack was a deliberate SPINOFF §13.2 omission; the
hand-rolled subset keeps requirements.txt as measured as it was).
Pinned by `tests/webui/test_mcp_server.py` — handshake, listing, calls,
the honest degrade, the boundary validation, the stdout guard, and real
stdin→stdout subprocess round-trips.

## Transport

Newline-delimited **JSON-RPC 2.0 on stdin/stdout** — the MCP stdio
transport: one message per line in, one response per line out (flushed
immediately — a client reads as we answer). The spec's tools subset:

- `initialize` — echoes the client's own protocol version when it asks
  for one of the supported ones (`2024-11-05`, `2025-03-26`,
  `2025-06-18`), otherwise answers the latest;
- `notifications/*` — swallowed (never answered, per the spec);
- `ping` — answers `{}`;
- `tools/list` — the tool schemas;
- `tools/call` — one tool, one result;
- the empty lists Claude probes with — `prompts/list`, `resources/list`,
  `resources/templates/list`, `logging/setLevel` — all answer empty,
  no error.

Unknown methods answer `-32601`, unknown tools `-32602`, a malformed
line answers `-32700` with id null — the client sees the protocol's own
vocabulary, never a stack trace.

A bare `python mcp_server.py` in a terminal WAITS for JSON-RPC on stdin
by design (the "runs but nothing happens" report was the protocol
working — [1.0.0.6]): a TTY-only stderr banner says what it's waiting
for (piped clients never see it), and the flags answer and exit 0
without touching a DB — `--list-tools`, `--version`, `-h/--help`.

## The eight tools

[1.0.0.7] The user's own set and naming — no `brafin_` prefix (the
server's identity rides the handshake's `serverInfo`; a client's tool
list is already namespaced by the server). The company trio plus the
market pair and the one-ticker quote; `health` and `painel` stay the
REST door's own surfaces; carteira stays out by design (read-only
casca). [1.0.0.9] The seventh tool: `emprestimos` — the securities-
lending door (the 🤝 tab's own payload; the BDI lending chapter).
[1.0.0.14] The eighth tool: `termo` — the equity-forward door (the 🧮
Termo tab's own payload; the same builder the REST twin
`/api/v1/company/{t}/termo` serves).

| Tool | Args | Returns |
|------|------|---------|
| `quote` | `ticker` (required) | Last SYNCED close (the cotahist session's own truth — source named) + variation, volume, day range |
| `financeiro` | `ticker` (required) | The Financeiro tab's own overview: TTM tables, latest DRE periods, margins |
| `valuation` | `ticker` (required) | The full ratios snapshot: P/L, P/VPA, EV/EBITDA, dividend yield, ROE/ROA/ROIC, all 37 registry metrics, freshness |
| `proventos` | `ticker` (required) | The canonical proventos agenda: data-com/data-ex/pagamento, split-adjusted rates, JCP basis |
| `emprestimos` | `ticker` (required) | [1.0.0.9 → 1.0.0.17] The securities-lending positions (BDI): Σ saldo, Σ quantidade, preço médio (PM), taxa média a.a., contratos, the per-session rows and the chart configs (Empréstimos × Cotação with the dashed Taxa % line · the Contratos × Ratio twin — the Σ contracts bars × the ações ÷ contratos qnt line) |
| `termo` | `ticker` (required) | [1.0.0.14 → 1.0.0.17] The equity-forward (termo) book: OI, quantity, financial value, PM, the PM-vs-spot ratio KPI, the per-session history and both chart configs (Ações × Cotação × PM · Contratos × Ratio — the qnt ações ÷ contratos line) |
| `macro` | — | The macro digest: SGS/Focus-backed KPIs (CDI, Selic, IPCA, câmbio) with their series |
| `mercados` | — | The market overview: synced B3 indices side by side, the cross-index presence walk |

Each tool returns the SAME JSON the REST door serves, as a text content
block. The five ticker tools are validated at the boundary against the
SAME `webui.validators` rule the REST door owns — ONE input contract for
both doors: a malformed symbol answers JSON-RPC `-32602` invalid-params
where the REST door answers FastAPI's 422 (a bad symbol never reaches an
engine or a SQL string through either door).

## Registering with a client

```json
{ "command": "python",
  "args": ["/path/to/BraFin/mcp_server.py"],
  "cwd": "/path/to/BraFin" }
```

Claude / LM Studio / any MCP config — the cwd is the repo root (the
server resolves the data root from it; a client may launch with any
cwd, the server puts the repo on `sys.path` itself).

## Probing it works

```bash
python mcp_server.py --list-tools     # the 8 tools on stdout, exit 0
python mcp_server.py --help           # the usage
```

Both answer without touching a DB (the engines stay asleep). For the
full contract, a session round-trip: `initialize` → `tools/list` → a
`tools/call` — every stdout line parses as JSON-RPC.

**Stdout discipline [1.0.0.7, qualified 1.0.0.9]:** during stdio-server
operation stdout is JSON-RPC, always — the banner is stderr, and every
`tools/call` executes with stdout redirected to stderr
(`contextlib.redirect_stdout(sys.stderr)` around the builder): a
builder — or an engine it wakes — that print()s can never corrupt the
line-delimited JSON-RPC stream. The response itself is written by the
serve loop after the guard closes, to the real stdout; the subprocess
round-trip pin verifies every stdout line of a full session parses as
JSON-RPC. (The standalone CLI flags — `--list-tools`, `--version`,
`-h/--help` — are text-output modes of their own that exit before the
loop starts; they are not protocol sessions. [1.0.0.9] the loop also
answers a malformed non-STRING tool name — `{"name": []}` — with
JSON-RPC `-32602` instead of the TypeError that used to kill the
process, and an unexpected handler failure answers one clean `-32603`
line: the server never dies mid-session on one bad line.)

## Version

The ONE version stamp: `core/version.py` — the handshake's
`serverInfo` advertises it, and `tests/webui/test_version_agreement.py`
pins the agreement across all four surfaces that answer a version:
`core.version.__version__` == the MCP handshake's advertised version ==
`public_api.BRAFIN_VERSION` (the REST door) == `pyproject.toml`'s
version. The drift the 1.0.0.5→.6 reviews caught (a second hard-coded
copy) is dead.

<p align="center">
  <img src="webui/static/img/brafin-logo.png" width="132" alt="BraFin logo">
</p>

<h1 align="center">BraFin</h1>

<p align="center"><strong>The Brazilian market, running on your machine.</strong></p>

<p align="center">
A local-first FastAPI/SQLite web app over Brazil's official open data —
CVM fundamentals, B3 market history, proventos (dividends and
distributions), BCB macro — with a portfolio money engine behind a
PT-BR dashboard.
</p>

<p align="center">
  <em>No account. No telemetry. Your balances, quantities and
  transactions never leave the machine — only the ticker symbols ride
  the optional live-quote lookups (the
  <a href="docs/DETAILS.md#the-network-named">one exception, named</a>).</em>
</p>

<p align="center">
  <a href="https://github.com/brunogcar/BraFin/actions/workflows/lint.yml">
    <img src="https://github.com/brunogcar/BraFin/actions/workflows/lint.yml/badge.svg" alt="lint — the truth gate">
  </a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/storage-SQLite%20local-orange" alt="SQLite, local">
  <img src="https://img.shields.io/badge/interface-PT--BR-brightgreen" alt="PT-BR UI">
  <img src="https://img.shields.io/badge/license-Apache--2.0-green" alt="Apache-2.0 license">
</p>

---

## Why BraFin

- **Local-first, and honest about it** — SQLite under `database/`,
  loopback-only, no account, no telemetry.
- **Official sources for the data that matters** — CVM
  DFP/ITR/FRE/FCA, B3 cotahist/proventos/índices/opções, the BDI
  portal's instruments + securities-lending chapters, BCB SGS/Focus:
  35 fontes on one Sincronização page, with a preflight panel that
  says exactly what's fresh, stale or missing.
- **A money engine, not a spreadsheet** — deterministic replay of
  your transaction book: preço médio with fee splits and long/short
  legs, corporate-action re-bases, the 💰 Caixa ledger, TWR/XIRR vs
  CDI/IBOV, and an IR helper for the Brazilian tax season.
- **A proventos model that matches how B3 actually works** — data-com,
  data-ex and pagamento as separate fields, split-adjusted rates, JCP
  gross/net named, B3 + DDM agendas merged with a deterministic rule.
- **The tools the workbench ships with** — options analytics, the
  fundamental-analysis screener and company comparison, an 8-strategy
  backtest, multi-set watchlists with price alerts, nota-de-corretagem
  PDF import, and the 🧪 Simular what-if simulator.
- **One read-only machine surface, two doors** — `/api/v1/*` over
  HTTP and `python mcp_server.py` as an MCP server (8 tools) for
  Claude, LM Studio or any agent. See
  [The casca](#the-casca-the-shell-api--mcp).

## The WebUI tour

| Page | What you get |
|---|---|
| 🏠 **Painel** | The 🕰️ digest, macro KPI cards, ticker KPI cards with 52-week charts, the day's movers, ⭐ carteira cards that update live |
| 💼 **Carteira** | Users/accounts/transactions, positions with signed Lucro $/%, the 💰 Caixa movements, proventos per position, evolução patrimonial, TWR/XIRR, 🧪 Simular, IR helper |
| 📈 **Mercado** | The B3 board, índices, family rankings |
| 🏷️ **Tickers** | Multi-set watchlists, rankings, and the Extra family (termo, after-hours, block trading, rights, warrants) |
| 🏭 **Empresa** | One page per ticker: Visão geral, Financeiro, Valuation, Proventos, Governança, IPE, Insiders, Acionistas |
| 🌎 **Macro** | BCB Focus, yield curve, real returns, inflation families — 20-year windows |
| 🧰 **Ferramentas** | Company comparison, screener, the backtest simulator |

## Screenshots

| The Painel — the main grid | The Carteira — the money engine |
|---|---|
| ![The Painel grid — the 🕰️ digest, macro KPIs, ticker KPI cards with 52-week charts, the IBOV Top 10, movers and volumes rankings, and the ⭐ carteira card of a demo user](docs/webui/screenshots/painel.png) | ![The Carteira — positions with signed Lucro $/% and the totals](docs/webui/screenshots/carteira.png) |

| PETR4's proventos agenda | The 🔧 Gerenciar Painel manager |
|---|---|
| ![PETR4's proventos page — the identity card, the agenda with data-com/data-ex/pagamento, JCP basis, yield charts](docs/webui/screenshots/proventos.png) | ![The Gerenciar Painel modal — the height select tops at 10 lines](docs/webui/screenshots/gerenciar.png) |

## Quick start

```bash
# 1) clone + a virtual env with the measured dependency set
git clone https://github.com/brunogcar/BraFin.git
cd BraFin
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt

# 2) boot — the data root defaults to <repo>/database
python run.py                  # → http://127.0.0.1:8000/webui
```

**Windows launchers** ([1.0.0.25], hardened [1.0.0.26]) — `run.ps1` /
`run.bat` at the root wrap `run.py` with the sdnext-style conveniences:
venv discovery (`.venv` → `venv` → `py -3` → `python`), a dependency
gate (uvicorn probed before the boot; a missing dependency
auto-installs `requirements.txt` — the first run sets itself up), and
full arg passthrough. The pair is PURE ASCII (a BOM-less script under
Windows PowerShell 5.1 reads as cp1252 — a single UTF-8 em dash broke
the whole parse in 1.0.0.25) and `.gitattributes` checks both out with
CRLF. Double-click `run.bat`, or from a terminal:

```powershell
.\run.ps1                      # → http://127.0.0.1:8000/webui
.\run.ps1 -Port 7860 -Reload   # custom port + dev mode
.\run.ps1 -Setup               # (re)install requirements.txt
run.bat --port 7860            # the .bat twin (args ride verbatim)
```

A fresh clone boots immediately against an empty data root — every
surface degrades honestly and tells you what to sync. On the
**Sincronização** page, sync **cotahist** first: the ticker quotes
and the Carteira pages answer from it. CVM fundamentals carry the
multi-year history the Empresa pages read. To reuse an existing
data tree, point `WEBUI_DATA_ROOT` at it.

## The casca (the shell): API + MCP

The same engines the browser reads, behind a **read-only, versioned
machine surface** — one builder set, two doors:

- **REST, `/api/v1`** — while the app runs:
  `curl http://127.0.0.1:8000/api/v1/quote/PETR4`, plus
  `/company/PETR4/{financeiro,valuation,proventos,termo}`, `/macro`,
  `/mercados`, `/painel`, `/health`. JSON-only, honest-degrading
  (`status: not_synced` + a sync hint, never a 500), self-documenting
  at `/docs`.
- **MCP, `python mcp_server.py`** — a stdio Model Context Protocol
  server with eight read-only tools: `quote`, `financeiro`,
  `valuation`, `proventos`, `emprestimos`, `termo`, `macro`,
  `mercados`. Register it with Claude / LM Studio / any MCP client:

  ```json
  { "command": "python",
    "args": ["/path/to/BraFin/mcp_server.py"],
    "cwd": "/path/to/BraFin" }
  ```

  Zero new dependencies, strictly offline (the tools answer from the
  synced local databases). `--list-tools` prints the eight and exits.

The full contracts: [docs/webui/API.md](docs/webui/API.md) ·
[docs/webui/MCP.md](docs/webui/MCP.md).

## Data, configuration, tests

- **Data root** — `database/` by default; `WEBUI_DATA_ROOT` /
  `DATABASE_ROOT` override it. The resolver order, the agent-repo
  migration warning and the whole story:
  [DETAILS — the data root](docs/DETAILS.md#the-data-root-database).
- **`.env`** — optional, machine-local, no secrets; every knob in
  [DETAILS — configuration](docs/DETAILS.md#configuration-env).
- **Tests + lint** — `python -m pytest -q` (1593 passed / 6 skipped
  on a fresh clone, at 1.0.0.25 — the 6 §16 pins run when the synced
  DBs exist; this round's pins: the two new sources riding the
  freshness walk, the zero-listing session record, the column-aware
  belt, the empty-BDR-class page, the distinct-ticker volume, the
  unconditional ambiguity verdict, the markerless reorder and the
  Windows launchers) and `ruff check .` (the CI
  twin — [1.0.0.22] pyyaml joined requirements.txt: the lint-gates pin
  imports it and the CI pytest job died without it). [1.0.0.21] the CI-gates pins (`tests/test_lint_gates.py`)
  and the repo-shape pins (`tests/test_repo_hygiene.py`) JOIN the
  pytest collection — the pins that guard the workflow now run
  inside the workflow, and a nested project copy (the 1.0.0.20
  `BraFin/` accident) can never land again. [1.0.0.20] the CI
  workflow runs BOTH gates on every push to main and every PR — the
  ruff truth gate (`ruff check .` — the rules curated in
  `ruff.toml`) and the pytest fresh-clone suite (its own job; the
  commit's check icon answers both). The
  portability and isolation discipline:
  [DETAILS — tests](docs/DETAILS.md#tests--the-discipline-in-full).

## The docs map

| Doc | What it owns |
|---|---|
| [docs/webui/INSTRUCTIONS.md](docs/webui/INSTRUCTIONS.md) | The design system + layer rules — read before touching a template |
| [docs/webui/ARCHITECTURE.md](docs/webui/ARCHITECTURE.md) | The file map + the app diagram |
| [docs/webui/API.md](docs/webui/API.md) | The `/api/v1` JSON surface |
| [docs/webui/MCP.md](docs/webui/MCP.md) | The MCP door (8 tools) |
| [docs/DETAILS.md](docs/DETAILS.md) | The network story, data root, config, tests, contributing, lineage |
| [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) | The data sources layer — every domain (B3, BCB, CVM, DDM), one page each, the sync surface and the routing rules |
| [docs/skills/SKILLS.md](docs/skills/SKILLS.md) | The skills layer — how each data skill is used, family by family (B3, BCB, CVM, DDM), one page each |
| [docs/webui/ROADMAP.md](docs/webui/ROADMAP.md) | What's next |
| [docs/webui/CHANGELOG.md](docs/webui/CHANGELOG.md) | The version lineage |
| [docs/webui/SPINOFF.md](docs/webui/SPINOFF.md) | The multi-round plan that produced this repo |

## Lineage

Spun off from [brunogcar/agent](https://github.com/brunogcar/agent)'s
WebUI (cut at its v2.2.2.6). The full history:
[DETAILS — lineage](docs/DETAILS.md#lineage) and
[docs/webui/CHANGELOG.md](docs/webui/CHANGELOG.md).

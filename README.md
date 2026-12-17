<p align="center">
  <img src="webui/static/img/brafin-logo.png" width="132" alt="BraFin logo">
</p>

<h1 align="center">BraFin</h1>

<p align="center"><strong>The Brazilian market, running on your machine.</strong></p>

<p align="center">
A local-first FastAPI/SQLite web app over Brazil's official open data —
CVM fundamentals, B3 market history, proventos, BCB macro — with a real
portfolio money engine behind a polished PT-BR dashboard.
</p>

<p align="center">
  <em>No cloud. No account. No telemetry. Official CVM/B3/BCB data synced to
  local SQLite — and honest about the one thing that does reach the
  network: live quote lookups (see
  [The network, named](#the-network-named)).</em>
</p>

<p align="center">
  <a href="https://github.com/brunogcar/BraFin/actions/workflows/lint.yml">
    <img src="https://github.com/brunogcar/BraFin/actions/workflows/lint.yml/badge.svg" alt="lint — the truth gate">
  </a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/storage-SQLite%20local-orange" alt="SQLite, local">
  <img src="https://img.shields.io/badge/interface-PT--BR-brightgreen" alt="PT-BR UI">
</p>

---

BraFin is a **standalone Brazilian financial workbench**: it syncs the
official public sources (CVM, B3, Banco Central) into local SQLite
databases, then serves a full web UI over them — a portfolio with a
serious money engine (preço médio, caixa ledger, TWR/XIRR), company
pages with fundamentalist depth, a proventos model that knows what a
data-com/data-ex/pagamento is, and macro dashboards. Everything runs
on `127.0.0.1` and everything degrades honestly when a database is
empty — you always know what you're looking at.

Born as the spin-off of the agent repo's WebUI (cut at its v2.2.2.6 —
see [Lineage](#lineage)), BraFin carries that heritage's engineering
discipline as its own product: one resolver, one snapshot, one
vocabulary per concept, and a test suite that pins the numbers a
refactor must never silently change.

## Why BraFin (the differentials)

- **Local-first, and honest about it.** SQLite under `database/`, the
  app binds to `127.0.0.1`, no account, no telemetry, no vendor lock —
  your balances, quantities, transactions and your cash ledger never
  leave the machine (the quote overlay's ticker symbols do ride
  market-data requests — the full story is named below in
  [The network, named](#the-network-named), nothing hand-wavy).
- **Official sources for the data that matters.** The sync engines
  pull CVM DFP/ITR/FRE/FCA/CGVN/IPE/CAD/bridge, B3 cotahist/proventos/
  índices/opções, the BDI portal's instrument cadastros
  (InstrumentsEquities · InstrumentsDerivatives · InstrumentRegistration),
  its securities-lending chapter (BTBLendingOpenPosition · BTBLoanBalance
  — positions, contracts and taxas, with the 🤝 Empréstimos tab and its
  Cotação × PM × Contratos × Taxa chart) and the trades successors
  (ConsolidatedTradesEquities/RVAfter — the legacy CSV download's 401
  rescue), and BCB SGS/Focus from their **official public endpoints** — one
  Sincronização page drives them all (30 fontes), and a preflight panel
  tells you exactly what's fresh, stale, or missing.
- **A money engine, not a spreadsheet.** The carteira replays your
  transaction book deterministically: preço médio with fee splits and
  mixed long/short legs, corporate-action re-bases (splits, bonus,
  inplits, rights), the 💰 Caixa ledger (aportes/retiradas, proventos
  credited on payment dates, JCP net of IRRF, implicit deposits for
  legacy books), TWR/XIRR vs CDI/IBOV, and an IR helper for the
  Brazilian tax season.
- **A proventos model that matches how B3 actually works.** Data-com,
  data-ex (calendar-resolved through cotahist's own sessions — never
  a guess), and pagamento as separate fields; split-adjusted rates;
  JCP gross/net basis named; B3 and DDM agenda events merged with a
  deterministic twin-evidence rule instead of naive dedupe.
- **A valuation engine, not a ratio dump.** One ratios snapshot
  computes every number from the same price × shares basis: P/L,
  P/VPA, EV/EBITDA, dividend yield, and all 37 registry metrics
  (ROE/ROA/ROIC, DuPont, Graham number, Altman Z, WACC…) — a new
  metric is one file under `skills/cvm/calculations/metrics/` and
  every consumer sees it automatically.
- **The tools the workbench ships with.** The options analytics
  (pricing engines, the call/put dashboard, termo/after-hours/block
  trading families), the fundamentalist screener and company
  comparison with sector medians, an 8-strategy backtest simulator,
  multi-set watchlists with price alerts, nota-de-corretagem PDF
  import, sheet import, and the IR helper for the Brazilian tax
  season.
- **A read-only API and an MCP server over the same engines
  (1.0.0.5; standalone honesty 1.0.0.6).** `/api/v1/*` serves the
  machine surface — health, the synced quote, the company profile,
  the full valuation snapshot, the proventos agenda, the macro digest
  and the Painel digest — and `python mcp_server.py` exposes the same
  builders as MCP tools for Claude, LM Studio, the parent agent repo,
  or any MCP client. See [The casca: API + MCP](#the-casca-api--mcp).
- **One market snapshot, one truth.** Price (two-tier b3 trades →
  cotahist), class-aware market cap (ON and PN lanes each at their own
  close), and EV resolve in ONE place that every consumer reads — the
  company header, the identity card's session stamp, the valuation
  ratios. Honest `None` when a number can't exist (unit tickers carry
  no fabricated market cap).
- **Brasília-time correct.** Day boundaries, the "HOJE" highlights,
  the painel digest, the insider windows — all roll on the BRT clock,
  not the host's, so a server in any timezone shows the same day the
  market sees.
- **AI-friendly by design.** Docs live next to the code they
  describe, the contracts are pinned as executable tests, and a fresh
  clone runs the whole suite green without any database — an agent
  (or a new contributor) can verify everything before touching
  anything. See [Built for AI, too](#built-for-ai-too).

## The network, named

BraFin is a local application: it stores and serves everything from
your machine, and it never uploads your book. Two kinds of traffic
exist, and they are exactly these:

1. **Sync engines — official endpoints, on demand.** When YOU run a
   sync, the engines download from the official public sources (CVM,
   B3, Banco Central) into local SQLite. Nothing syncs on its own
   beyond the startup freshness walk over your local files.
   [1.0.0.7] The B3 instruments catalog's own story: the legacy
   `InstrumentsConsolidated` file was **retired by B3** (the download
   endpoint answers 400 for it since ~2026-11-14 while the trades
   family still works); the sync now tries the **BDI portal**
   (arquivos.b3.com.br/bdi — the successor). [1.0.0.8] The portal's
   paged DRP query serves metadata with **zero rows** while its export
   route (POST /bdi/table/export — the download button's own flow)
   serves the **complete table**: the paged→export ladder lands the
   full instruments catalog (70,900 rows verified live) for fresh and
   existing installs alike — the stale-since-14/11 source ends. The
   ladder now also serves the derivatives registrations, the
   fixed-income registry and the securities-lending chapter (positions
   + contracts/taxas), and — when the legacy CSV download refuses
   (HTTP 401, verified live) — the trades/after-hours tables through
   their BDI successors.
   On a fresh install with both routes down, the catalog is still
   composed locally from the synced cotahist (the rows are named
   `cotahist-compose` in the data — a degraded-but-working day one).
2. **Live quote lookups — public market-data providers.** While the
   Painel/Carteira are open, the live overlay fetches intraday prices:
   **Yahoo Finance** first (`.SA` symbols; a cookie session bootstrapped
   from Yahoo's own homepage), then the **TradingView** public scanner
   for Yahoo's misses. For the macro KPI cards (FX, indices,
   commodities, crypto) the chain also knows **Binance** (crypto, where
   configured), **Stooq** (a *daily* CSV close — the intraday cards
   show it only after the intraday providers miss) and **brapi.dev** —
   IBOV only, and only when you set `BRAPI_TOKEN` yourself (the token
   rides the request URL).

What those requests carry: **the ticker symbols** of your open
positions, watchlist and price-alert tickers, and the fixed macro
keys — plus what any browser request carries (ordinary connection
metadata; Yahoo also uses its own cookie session). Symbols reveal part
of your portfolio; they are the only portfolio-derived data that
leaves the machine — **balances, quantities, transactions, cash
movements and account names never go up.** Block the egress and BraFin
degrades honestly: the portfolio overlay falls back to the synced
cotahist closes and keeps working; the *macro* live cards degrade
per-key to "—" until an SGS sync fills them. The engine's one-shot
metadata self-heal (a ticker's first bridge/dividends lookup on a
data-less machine) fires a single public-API fetch per ticker per
process — the same fetch the company page makes.

## The WebUI tour

| Page | What you get |
|---|---|
| 🏠 **Painel** | The 🕰️ digest (today's announced/paid/ex proventos, insider clusters, corporate events), macro KPI cards (CDI, Selic, IPCA, FX…), ticker KPI cards with 52-week charts, and the day's movers |
| 💼 **Carteira** | Users/accounts/transactions, positions with signed Lucro $/%, the 💰 Caixa movements CRUD + ledger KPIs, proventos per position (yield-on-cost), evolução patrimonial, TWR/XIRR vs benchmarks, 🧪 Simular, nota de corretagem import, IR helper |
| 📈 **Mercado** | The B3 board, índices, family rankings — same vocabulary everywhere |
| 🏷️ **Tickers** | Multi-set watchlists, rankings, and the Extra family (termo, after-hours, block trading, rights, warrants) |
| 🏭 **Empresa** | One company page per ticker: Visão geral, Financeiro (all five statements, annual/quarterly/TTM, quality-of-earnings), Valuation (ratios + intrinsic), Proventos (the canonical model), Governança, IPE filings, Insiders, Acionistas |
| 🌎 **Macro** | BCB Focus, yield curve, real returns, inflation families — 20-year windows |
| 🧰 **Ferramentas** | Company comparison, fundamentalist screener, the backtest simulator (8 strategies, editable thresholds) |
| ⚙️ **Settings** | The schema-driven settings store, theme (dark/light), alerts, sync diagnostics |

## Screenshots

Real captures of a running app — a demo user with one watched
carteira, a synced price history, the SGS macro series, and the
canonical proventos model doing what it does. The 🕰️ digest, the IBOV
constituents table, the ticker KPI cards with their 52-week charts and
the ⭐ carteira card are all in one shot: the Painel grid.

| The Painel — the main grid | The Carteira — the money engine |
|---|---|
| ![The Painel grid — the 🕰️ digest, macro KPIs, ticker KPI cards with 52-week charts, the IBOV Top 10, movers and volumes rankings, and the ⭐ carteira card of a demo user](docs/webui/screenshots/painel.png) | ![The Carteira — positions with signed Lucro $/% and the totals](docs/webui/screenshots/carteira.png) |

| PETR4's proventos agenda | The 🔧 Gerenciar Painel manager |
|---|---|
| ![PETR4's proventos page — the identity card, the agenda with data-com/data-ex/pagamento, JCP basis, yield charts](docs/webui/screenshots/proventos.png) | ![The Gerenciar Painel modal — the height select tops at 10 lines](docs/webui/screenshots/gerenciar.png) |

## The casca: API + MCP

The same engines the browser reads, behind a **read-only, versioned
machine surface** — one builder set (`webui/services/public_api.py`),
two doors:

- **REST, `/api/v1`** — while the app runs:
  `curl http://127.0.0.1:8000/api/v1/quote/PETR4`,
  `/api/v1/company/PETR4/financeiro`,
  `/api/v1/company/PETR4/valuation`, `/api/v1/company/PETR4/proventos`,
  `/api/v1/macro`, `/api/v1/mercados`, `/api/v1/painel`,
  `/api/v1/health`. The surface is
  JSON-only, honest-degrading (`status: not_synced` + a sync hint, not
  a 500), and rides the app's own loopback posture. It documents
  itself: the routes are in the OpenAPI schema at `/docs`.
- **MCP, `python mcp_server.py`** — a stdio Model Context Protocol
  server exposing the same builders as tools, [1.0.0.7] the user's
  own set and naming: the company trio — `financeiro`, `valuation`,
  `proventos` — plus `quote`, `macro` and `mercados` (no prefix: the
  server's identity rides the handshake's serverInfo; `health` and
  `painel` stay the REST door's own surfaces — an MCP client that
  wants them reads `/api/v1`). Register it with Claude / LM Studio /
  the parent agent repo:

  ```json
  { "command": "python",
    "args": ["/path/to/BraFin/mcp_server.py"],
    "cwd": "/path/to/BraFin" }
  ```

  Zero new dependencies (a hand-rolled newline-delimited JSON-RPC 2.0
  loop implementing the spec's tools subset) and hermetic to run: the
  tools answer from the synced local databases — strictly offline
  ([1.0.0.7]: even the valuation diagnosis probe keeps the bridge's
  network self-heal OFF behind both doors; the browser page keeps its
  own). Both doors share ONE input contract too: the same
  `webui.validators` ticker rule the WebUI routes pin (the MCP door
  answers JSON-RPC `-32602` invalid-params where REST answers 422),
  and the stdout channel is guarded (a builder that prints never
  corrupts the JSON-RPC stream). Part two (live-quote tools, write
  surfaces, auth/paging) rides the roadmap.

  **Standalone, honest [1.0.0.6]:** a bare `python mcp_server.py`
  WAITS on stdin by design — the "runs but nothing happens" report
  was the protocol working — a TTY-only stderr banner now says so
  (piped clients never see it), and `python mcp_server.py --list-tools`
  prints the six tools and exits 0 without touching a DB
  (`--version` and `-h/--help` answer too).

The REST contract lives in
[`docs/webui/API.md`](docs/webui/API.md); the MCP door's own reference
in [`docs/webui/MCP.md`](docs/webui/MCP.md) [1.0.0.8 — split from
API.md].

## Quick start

```bash
# 1) clone + a virtual env with the measured dependency set
git clone https://github.com/brunogcar/BraFin.git
cd BraFin
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# 2) boot — the data root defaults to <repo>\database
python run.py                  # → http://127.0.0.1:8000/webui

# useful flags
python run.py --port 7860      # custom port
python run.py --no-sync        # skip the startup freshness walk
python run.py --reload         # dev mode
```

A fresh clone boots immediately against an empty data root (every
surface degrades honestly and tells you what to sync). Open the
**Sincronização** page and fill the databases you care about — the
preflight panel (`/api/webui/preflight/`) reports what's present,
fresh, or missing. Point `WEBUI_DATA_ROOT` at an existing data tree
instead of syncing from zero, if you have one (the SPINOFF.md §9
handoff runbook covers the migration, checksums and all).

## The data root: `database/`

BraFin's data lives in **`database/`** — gitignored state: the SQLite
DBs (b3/cvm/ddm/bcb) + `webui_settings.json` + `webui_portfolio.json`
are the product, not the repo. The ONE resolver
(`data_sources/_base/catalog.resolve_data_root()`) answers, in order:

1. `WEBUI_DATA_ROOT` (.env or process env — .env wins, the Windows
   shadowing fix);
2. `DATABASE_ROOT` (a relative value rides the repo root, normalized
   inside `core.config`, the one place);
3. `<repo>/database` (the default).

The cwd fallback (`database/` under the cwd, a loud warning) exists
only when `core.config` itself cannot import — the #1 silent-DB-fork
risk the resolver documents.

> **Coming from the parent agent repo?** If your machine still exports
> `DATABASE_ROOT` (or `WEBUI_DATA_ROOT`) machine-wide for the agent
> project, BraFin honors it as its own data root — point it at
> BraFin's `database` or clear it before the first boot, or your two
> installs will quietly share one data root. A repo-local `.env` line
> does the same for the app (it is the machine's own choice). The
> test suite is immune to both: the root conftest purges the knobs
> and ignores the `.env` entirely.

## Configuration (.env)

A fresh clone needs **no `.env` at all** — the defaults above are the
normal case. If you want local overrides, copy the tracked mirror and
edit your own (untracked) copy:

```bash
copy .env.example .env        # Windows (or: cp on POSIX)
```

| key | default | meaning |
|---|---|---|
| `WEBUI_DATA_ROOT` | unset (default `database/`) | the data root override — beats everything; relative = repo-relative |
| `DATABASE_ROOT` | unset (default `database/`) | the data-root knob (a relative value absolutizes against the repo root) |
| `WEBUI_ALLOW_LAN` | unset | `1` = allow non-loopback binds |
| `WEBUI_NO_SYNC` | unset | `1` = skip the startup freshness walk |
| `WEBUI_DB_SOURCE` | `file` | `external` refuses to start (§9b — future) |
| `WEBUI_DB_URL` | unset | staged for the future external DB (warns) |

`.env` carries no secrets (local paths/flags only) — it is the
**machine's own file**: untracked, gitignored. `.env.example` is the
tracked mirror documenting every knob with the defaults commented.

## Tests

```bash
python -m pytest -q          # the suite (green on a fresh clone)
ruff check .                 # the lint truth gate — CI's exact verdict
```

`testpaths` (pytest.ini) IS the contract's collection — a bare
`pytest -q` runs exactly the documented suite, and it is green on a
fresh clone (**1575 passed / 3 skipped** — `python -m pytest -q` from
the repo root on the 1.0.0.11 tree; the 3 skips are the environment-
dependent §16 pins — DB-gated reads that need real synced DBs). The
suite is also
**portable**: the path pins answer each platform's own truth (the
Windows run is as green as the POSIX one), the fixtures are
clock-relative (no fixed calendar dates), and the root guard purges
`WEBUI_DATA_ROOT` **and** `DATABASE_ROOT` at import time — before the
config singleton bakes — and neutralizes the repo-local `.env`
loader for the whole process, so neither a machine-wide agent-era
export nor a developer's own `.env` line can divert the suite to the
machine's real data root; subprocess pins replant the poison variable
and the poison file and stay green.

**Lint is the machine-side twin** (`.github/workflows/lint.yml`, the
badge up top): every push to `main` and every PR runs `ruff check .`
under the curated truth gate (`ruff.toml` — syntax errors, undefined
names, mistaken comparisons; the full E/F families join round by
round as the legacy backlog burns down). The gate's own pin
(`ruff==0.17.7`) rides `requirements.txt`, so a venv install brings
the CI verdict home — run it locally the same way: `ruff check .`.

**[1.0.0.6]** The gate's first two runs died at CHECKOUT, not lint —
the repo's object format is SHA-256 and checkout@v4 fetches the
commit by object id, which the remote refuses ("couldn't find remote
ref", exit 128, every time). The workflow now rides checkout@v5 +
the branch ref (`ref: ${{ github.ref }}`); the `[main]` trigger was
verified correct all along — an earlier "typo" reading was a display
artifact of the tooling, not the file. The push of this commit is
the first run expected to reach ruff and go green.

## Contributing

The repo is small on purpose and every area has a written contract —
start where it hurts:

- **Read the map first:** `docs/webui/ARCHITECTURE.md` (the file map
  + the app diagram), `docs/webui/API.md` (the JSON surface),
  `docs/webui/MCP.md` (the MCP door),
  `docs/webui/INSTRUCTIONS.md` (the design system + the layer rules),
  `docs/webui/SPINOFF.md` (the repo's own history), and this file.
- **Run the suite before anything:** `python -m pytest -q` — green is
  the entry ticket, and the pins are executable specs: find the test
  that pins the behavior you're about to change. CI runs the lint
  twin on your push (`ruff check .` — same verdict locally).
- **Adding a calculation metric?** One file under
  `skills/cvm/calculations/metrics/` registered via
  `register_metric()` — it appears in `compute_all_ratios()` and
  every consumer automatically. No wiring elsewhere.
- **Adding a valuation mode / a report section?** Same pattern:
  `skills/cvm/valuation/modes/` + the `@register_mode` decorator; the
  WebUI section payload contract lives in
  `webui/adapters/contract.py`.
- **One seam rule:** WebUI imports `core.*` ONLY through
  `webui/ports.py`; the report formatters live in
  `skills/_base/formats.py`. `tests/webui/test_boundary.py` enforces
  it.
- **Commit style:** version + a distinctive English-only header,
  narrative body (the why, the contracts touched), and the lineage
  line (`agent WebUI vX → BraFin 1.0.0.0 → …`). Look at `git log` for
  the house pattern.

PRs that keep the suite green and the docs honest are the ones that
land fastest.

## Built for AI, too

BraFin's docs are written to be read by an agent as much as by a
human — the repo is navigable without tribal knowledge:

- **INSTRUCTIONS.md is the LLM contract** for the WebUI (the design
  system, the layer rules, the vocabulary registries) — point any
  coding agent at it before it touches a template.
- **Every doc sits next to the code it describes** (the
  `docs/data_sources/*` families mirror their sync/query engines),
  and the CHANGELOG carries the full version lineage back to the
  agent-repo cut.
- **The suite is the spec:** deterministic pins (hand-computed money
  math, order-pinned merge verdicts, stale-calendar truth) mean an
  agent can refactor with a verification loop that actually catches
  regressions — no flaky tests to mislead it.
- **Determinism discipline everywhere:** singletons reset per test,
  TTL caches root-scoped, clocks pinned to Brasília — an agent
  re-running the suite gets the same answers you did.

## Roadmap (the next rounds)

- **The casca, part two.** Part one shipped (1.0.0.5): the read-only
  `/api/v1` surface and the MCP stdio server over the same builders.
  The next rounds harden it — live-quote tools behind an explicit
  flag, paging, stability contracts, and an auth story for anything
  that leaves loopback — and then the write surfaces (the carteira
  book as tools), for the parent agent repo, LM Studio, Hermes-style
  agents and Claude alike. The engines were already seam-isolated for
  exactly this (`webui/ports.py`); the shells are what was missing,
  and one of them now exists.
- **Lint burn-down.** The truth gate is green on day one; the full
  E4/E7/E9/F families join round by round (the ~574-finding legacy
  backlog, 266 unused imports among them, with the side-effect
  registry imports respected).
- **Wiki guides.** The repo keeps the contract docs (API,
  ARCHITECTURE, INSTRUCTIONS — they version with the code and ride
  every commit); the GitHub wiki gets the living how-tos (walking
  tours, recipes, FAQ).

## Lineage

BraFin was **spun off from [brunogcar/agent](https://github.com/brunogcar/agent)**
(the agent repo's WebUI, cut at its **v2.2.2.6**): the whole `webui/`
package, the `data_sources/` sync/query engines and the `skills/`
calculation engines moved wholesale into their own product.
`docs/webui/SPINOFF.md` records the multi-round plan, the inventories
and the reviews that shaped the cut; `docs/webui/CHANGELOG.md`'s
pre-1.0.0.0 rows are that upstream history.

The agent gateway routes (`/chat`, `/task`, `/ws`) do **not exist
here** — BraFin is the standalone security posture: loopback-only by
default.

## Layout

```
run.py            the launcher (the old webui.py at the cut)
mcp_server.py     [1.0.0.5] the casca's MCP door (stdio, 6 tools)
webui/            the app — routes/ services/ adapters/ templates/ static/
data_sources/     the query + sync engines + catalogs (moved wholesale)
skills/           the calculation engines + color schemes (moved wholesale;
                  skills/_base/formats.py — the report formatters, the ONE
                  part of the agent's tools/ tree BraFin kept)
core/             the shared root package (atomic_write, slim config,
                  br_validator, null tracer, db_wal)
database/         the data root (gitignored state)
tests/            the compact suite + the VLMO/B3 engine families
                  (tests/conftest.py — the import-time env purge + the
                  .env neutralization + the guard)
docs/webui/       SPINOFF.md (the plan that produced this repo), API,
                  MCP, ARCHITECTURE, INSTRUCTIONS, CHANGELOG
                  (1.0.0.0 = the cut), ROADMAP — and screenshots/
                  (the real captures this README embeds)
ruff.toml         the lint gate's curated rules (the CI twin of the suite)
.github/          workflows/lint.yml — ruff on every push/PR (the badge)
```

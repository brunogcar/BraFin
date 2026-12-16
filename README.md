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
  <em>No cloud. No API keys. No paid feeds. Your data never leaves the machine BraFin runs on.</em>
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

- **100% local, forever.** SQLite under `database/`, loopback-only by
  default, cross-site mutations rejected at the ASGI layer. The sync
  engines pull from the official public endpoints; nothing else talks
  to the network. No account, no telemetry, no vendor lock.
- **Official sources only, synced your way.** CVM DFP/ITR/FRE/FCA/
  CGVN/IPE/CAD/bridge, B3 cotahist/proventos/índices/opções, BCB
  SGS/Focus, and the DDM aggregates — one Sincronização page drives
  them all, and a preflight panel tells you exactly what's fresh,
  stale, or missing.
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
python -m pytest -q
```

`testpaths` (pytest.ini) IS the contract's collection — a bare
`pytest -q` runs exactly the documented suite, and it is green on a
fresh clone (428 passed / 2 skipped on an empty data root; with real
DBs synced, the two DB-gated pins run too). The suite is also
**portable**: the path pins answer each platform's own truth (the
Windows run is as green as the POSIX one), the fixtures are
clock-relative (no fixed calendar dates), and an autouse root guard
clears `WEBUI_DATA_ROOT` for every collected test so no ambient
export can divert the suite to the machine's real data root.

## Contributing

The repo is small on purpose and every area has a written contract —
start where it hurts:

- **Read the map first:** `docs/webui/ARCHITECTURE.md` (the file map
  + the app diagram), `docs/webui/API.md` (the JSON surface),
  `docs/webui/INSTRUCTIONS.md` (the design system + the layer rules),
  `docs/webui/SPINOFF.md` (the repo's own history), and this file.
- **Run the suite before anything:** `python -m pytest -q` — green is
  the entry ticket, and the pins are executable specs: find the test
  that pins the behavior you're about to change.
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
webui/            the app — routes/ services/ adapters/ templates/ static/
data_sources/     the query + sync engines + catalogs (moved wholesale)
skills/           the calculation engines + color schemes (moved wholesale;
                  skills/_base/formats.py — the report formatters, the ONE
                  part of the agent's tools/ tree BraFin kept)
core/             the shared root package (atomic_write, slim config,
                  br_validator, null tracer, db_wal)
database/         the data root (gitignored state)
tests/            the compact suite + the VLMO/B3 engine families
                  (tests/conftest.py — the root env guard)
docs/webui/       SPINOFF.md (the plan that produced this repo), API,
                  ARCHITECTURE, INSTRUCTIONS, CHANGELOG (1.0.0.0 = the
                  cut), ROADMAP
```

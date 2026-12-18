<- Back to the [WebUI Overview](../WEBUI.md) · Up to the [README](../../README.md)

# 📖 DETAILS.md — the README's own long form

> Everything the short [README](../../README.md) summarizes, told in
> full: the network story, the data root, the configuration table, the
> test discipline, the contributing map, the AI-friendly design notes,
> the lineage and the layout. Last touched at 1.0.0.14 (the README
> slim-down round: "its too long with more info than its needed, too
> long, most people wont read it — aditional info can be in docs/").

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
metadata; Yahoo also uses its own cookie session). Symbols reveal
part of your portfolio; they are the only portfolio-derived data that
leaves the machine — **balances, quantities, transactions, cash
movements and account names never go up.** Block the egress and BraFin
degrades honestly: the portfolio overlay falls back to the synced
cotahist closes and keeps working; the *macro* live cards degrade
per-key to "—" until an SGS sync fills them. The engine's one-shot
metadata self-heal (a ticker's first bridge/dividends lookup on a
data-less machine) fires a single public-API fetch per ticker per
process — the same fetch the company page makes.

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

A fresh clone needs **no `.env` at all** — the defaults are the normal
case. If you want local overrides, copy the tracked mirror and edit
your own (untracked) copy:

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

## Tests — the discipline in full

```bash
python -m pytest -q          # the suite (green on a fresh clone)
ruff check .                 # the lint truth gate — CI's exact verdict
```

`testpaths` (pytest.ini) IS the contract's collection — a bare
`pytest -q` runs exactly the documented suite, and it is green on a
fresh clone (**1358 passed / 3 skipped** — `python -m pytest -q` from
the repo root on the 1.0.0.14 tree; the 3 skips are the
environment-dependent §16 pins — DB-gated reads that need real synced
DBs). The suite is also **portable**: the path pins answer each
platform's own truth (the Windows run is as green as the POSIX one),
the fixtures are clock-relative (no fixed calendar dates), and the
root guard purges `WEBUI_DATA_ROOT` **and** `DATABASE_ROOT` at import
time — before the config singleton bakes — and neutralizes the
repo-local `.env` loader for the whole process, so neither a
machine-wide agent-era export nor a developer's own `.env` line can
divert the suite to the machine's real data root; subprocess pins
replant the poison variable and the poison file and stay green.

**Lint is the machine-side twin** (`.github/workflows/lint.yml`, the
badge on the README): every push to `main` and every PR runs
`ruff check .` under the curated truth gate (`ruff.toml` — syntax
errors, undefined names, mistaken comparisons; the full E/F families
join round by round as the legacy backlog burns down). The gate's own
pin (`ruff==0.17.7`) rides `requirements.txt`, so a venv install
brings the CI verdict home — run it locally the same way:
`ruff check .`.

**[1.0.0.6]** The gate's first two runs died at CHECKOUT, not lint —
the repo's object format is SHA-256 and checkout@v4 fetches the
commit by object id, which the remote refuses ("couldn't find remote
ref", exit 128, every time). The workflow now rides checkout@v5 +
the branch ref (`ref: ${{ github.ref }}`); the `[main]` trigger was
verified correct all along.

## Contributing

The repo is small on purpose and every area has a written contract —
start where it hurts:

- **Read the map first:** `docs/webui/ARCHITECTURE.md` (the file map
  + the app diagram), `docs/webui/API.md` (the JSON surface),
  `docs/webui/MCP.md` (the MCP door),
  `docs/webui/INSTRUCTIONS.md` (the design system + the layer rules),
  `docs/webui/SPINOFF.md` (the repo's own history), and the README.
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
mcp_server.py     [1.0.0.5 → 1.0.0.14] the casca's MCP door (stdio, 8 tools)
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
                  (1.0.0.0 = the cut), ROADMAP, DETAILS (this file)
                  — and screenshots/ (the real captures the README embeds)
ruff.toml         the lint gate's curated rules (the CI twin of the suite)
.github/          workflows/lint.yml — ruff on every push/PR (the badge)
```

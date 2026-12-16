# BraFin

**Brazilian Financial Data WebUI** — a local-first FastAPI/SQLite dashboard
over B3/CVM/BCB/DDM data sources: carteira (portfolio), proventos
(dividends), insiders, valuation, macro, and the tools around them.

BraFin is the **spin-off of the agent repo's WebUI** — the whole
`webui/` package, the `data_sources/` query/sync engines and the
`skills/` calculation engines, extracted as their own product
(docs/webui/SPINOFF.md records the multi-round plan, the inventories
and the reviews that shaped it). Version **1.0.0.0** is the cut: the
first commit of this repo, born from WebUI **v2.2.2.6** of the agent
repo (its CHANGELOG/history is the upstream lineage this project
references — see docs/webui/CHANGELOG.md's 1.0.0.0 row).

The agent gateway routes of the parent repo (`/chat`, `/task`, `/ws`)
do **not exist here** — BraFin is the standalone security posture:
loopback-only by default.

## Quick start

```bash
# 1) a virtual env with the measured dependency set
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# 2) boot (data root defaults to <repo>\database)
python run.py                    # http://127.0.0.1:8000/webui

# useful flags
python run.py --port 7860        # custom port
python run.py --no-sync          # skip the startup freshness walk
python run.py --reload           # dev mode
```

## The data root: `database/`

BraFin's data lives in **`database/`** (the spin-off's rename of the
agent's `memory_db/` — the WebUI's data is not the agent's "memory").
The folder is **gitignored state**: the SQLite DBs (b3/cvm/ddm/bcb) +
`webui_settings.json` + `webui_portfolio.json` are the product, not the
repo. The ONE resolver (`data_sources/_base/catalog.resolve_data_root()`)
answers, in order:

1. `WEBUI_DATA_ROOT` (.env or process env — .env wins, the Windows
   shadowing fix);
2. `DATABASE_ROOT` ([1.0.0.1] — the knob's own name; a relative value
   rides the repo root, normalized inside `core.config`, the one
   place);
3. `<repo>/database` (the default).

The cwd fallback (`database/` under the cwd, a loud warning) exists
only when `core.config` itself cannot import — the #1 silent-DB-fork
risk the resolver documents.

A **fresh clone boots with an empty root** — the Sincronização page
drives the sync engines that fill it (or point `WEBUI_DATA_ROOT` at an
existing data tree; the §9 handoff runbook in SPINOFF.md is the
migration procedure, checksums and all).

## Layout

```
run.py            the launcher (the old webui.py at the cut)
webui/            the app — routes/ services/ adapters/ templates/ static/
data_sources/     the query + sync engines + catalogs (moved wholesale)
skills/           the calculation engines + color schemes (moved wholesale;
                  skills/_base/formats.py — the report formatters, the ONE
                  part of the agent's tools/ tree BraFin kept [1.0.0.1])
core/             the shared root package (atomic_write, slim config,
                  br_validator, null tracer, db_wal)
database/         the data root (gitignored)
tests/            the compact webui suite + the VLMO/B3 engine families
docs/webui/       SPINOFF.md (the plan that produced this repo), API,
                  ARCHITECTURE, CHANGELOG (1.0.0.0 = the cut), ROADMAP
```

## Configuration (.env)

| key | default | meaning |
|---|---|---|
| `WEBUI_DATA_ROOT` | unset (default `database/`) | the data root override — beats everything; relative = repo-relative |
| `DATABASE_ROOT` | unset (default `database/`) | [1.0.0.1] the data-root knob (the agent's `MEMORY_ROOT` name is not read anymore); relative = repo-relative |
| `WEBUI_ALLOW_LAN` | unset | `1` = allow non-loopback binds |
| `WEBUI_NO_SYNC` | unset | `1` = skip the startup freshness walk |
| `WEBUI_DB_SOURCE` | `file` | `external` refuses to start (§9b — future) |
| `WEBUI_DB_URL` | unset | staged for the future external DB (warns) |

`.env` carries no secrets (local paths/flags only) — it is committed on
purpose; `.env.example` mirrors it.

## Tests

```bash
python -m pytest -q                # the green contract: a fresh clone runs green
```

`testpaths` (pytest.ini) IS the contract's collection — a bare
`pytest -q` runs exactly the documented suite (the 1.0.0.0 README's
`pytest tests` bypassed `testpaths` and collected a different, larger
set; [1.0.0.1] the suite itself was compacted — the old per-round
micro-pin batteries are gone, ~2,117 → ~400).

The three suites that read REAL databases skip cleanly when the DBs are
absent (the CI contract recorded in SPINOFF.md §16), and the VLMO
fixtures are clock-relative — no fixed calendar dates anywhere.

## Machine surface

The JSON API (`/api/webui/*`) is the public surface —
presentation-first payloads (pre-formatted PT-BR strings; the `*_raw`
companions are the sanctioned numeric exception). See docs/webui/API.md.

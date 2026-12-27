# DDM Cambial — Architecture

Sub-domain: **`cambial`**
Domain: `ddm`
Mirrors: `data_sources/ddm/fluxo/` (the single-page shape), born
[1.0.0.40] — the user's ask (`dadosdemercado.com.br/fluxo-cambial`).

## What it reads

The `/fluxo-cambial` page (the Brazilian foreign-exchange flow, US$
millions): ONE summary table (5 period rows — hoje · semana · mês ·
ano · últimos 12 meses) + the three "Histórico" tables behind the
Semana/Mês/Ano tabs, all with the `Período | Total | Comercial |
Financeiro` columns. **No class, no id, no tab is read** — each table
is classified by its FIRST data row's own label shape (the
anchor-free discipline the 1.0.0.39 redesign taught every DDM family):

| First-row label | Grain |
| --- | --- |
| `18/12/2026` (a bare date) | the summary |
| `14/12 a 18/12/2026` | the weekly histórico |
| `Dezembro de 2026` | the monthly histórico |
| `2026` / `2008 (desde 01/09/2008)` | the yearly histórico |

The year-crossing week (`28/12 a 02/01/2027`) reads both years. The
page's own `Dados até dd/mm/yyyy` stamp answers `last_date` (the
summary's bare date is the fallback).

## File map (5 files)

```
data_sources/ddm/cambial/
├── __init__.py          # the family docstring + cambial_url re-export
├── catalog.py           # CAMBIAL_URL, SCHEMA_SQL (3 tables),
│                        #   db_path()/connect()/ensure_schema
├── fetcher.py           # fetch_cambial_page (BROWSER_HEADERS),
│                        #   parse_cambial_page, _week_range,
│                        #   _classify, _summary_key
├── sync_engine.py       # sync_all(force) — the zero-parse honesty +
│                        #   evidence dump + poisoned check-in at birth
└── query_engine.py      # summary(), by_scope(scope, limit),
                         #   monthly(limit), latest stamp reads
```

## Database

`database/ddm/cambial.db`, beside the other seven DDM DBs
([1.0.0.42] the count follows the folder — the 1.0.0.40 birth
said "six" before ddm-dividends' own db joined the set; eight side
by side now, the DATABASES.md inventory's own count).

- `cambial_observations` — PK `(scope, ref)`; `scope` ∈
  `semana|mes|ano`; `ref` = the week's period_start ISO · `YYYY-MM` ·
  `YYYY`; `period_label` keeps the page's own label as evidence.
- `cambial_summary` — the five KPI rows (`hoje|semana|mes|ano|
  doze_meses`), full-replace per sync (the page's current picture; a
  dropped key clears, never ghosts).
- `sync_state` — the family's stamp (`slug='cambial'`), the
  poison-aware shape every freshness probe reads.

## The honesty contracts (at birth)

Every 1.0.0.38/39 rule this family was born into: a fetched page that
parses to ZERO rows is an ERROR (never "ok with 0"); the failing page
lands under `<data_root>/ddm_dumps/cambial_*.html`; the sync_state
row is poisoned (`synced_at=""`) so freshness reads stale
immediately; a good run re-stamps (`checked_in=True`).

## Where the WebUI reads it

`webui/services/mercado/cambial.py` (the Mercado page's **Câmbio**
family — overview/semana/mês/ano subtabs). The chart's dólar line is
NOT this source's: the DDM page renders it as chart-only JavaScript
with no table behind it — the WebUI reads the official BCB PTAX
month-end instead (`data_sources/bcb/sgs` series 1, best-effort: no
sgs.db → the line rides off with an honest note).

## [1.0.0.42] The review tail + the docs round

Two z.ai findings on the family's WebUI half, both RAN on 41
(pinned in `tests/webui/test_mercado_new_families.py`):

- **THE YEAR-SHAPED PTAX ANCHOR** — the /ano chart's dólar line
  never displayed: the ano histórico's rows carry a BARE year as
  `ref` ("2026") and no `period_end`, so the month-keyed PTAX
  lookup (`ref[:7]`) never matched anything. A year-shaped ref now
  anchors the YEAR-END dólar — December's PTAX when the year
  closed, else the LATEST month the series carries (the current
  year never has a December yet).
- **THE OLDEST-FIRST CHART CONVENTION** — the /semana and /ano
  charts walk the rows in REVERSE for the chart (the histórico
  serves newest-first; every other family chart reads oldest-first,
  and the user's own report: "newest date is on the left and oldest
  is on the right, unlike all other charts, invert that"). The
  tables keep the newest-first read they always had.

And the docs round itself: this subfolder had shipped with
ARCHITECTURE.md only — [INSTRUCTIONS.md](INSTRUCTIONS.md),
[API.md](API.md) and [CHANGELOG.md](CHANGELOG.md) join now, the
fluxo convention's full set.

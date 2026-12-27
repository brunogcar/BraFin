<- Back to [B3 Data Sources](../B3.md)

# 📑 BDI — Boletim Diário de Informações (the portal table family)

**[1.0.0.42]** this file is the docs-reorganization round's answer to
the user's ask ("we added new sources to b3 with bdi … check the docs
and code"): the BDI portal's tables had grown from ONE rescue path
(1.0.0.7) to ELEVEN born-BDI tables plus the CSV family's own portal
doors (the rescue/preferred twins), and the story lived scattered
through code comments and the [API.md](API.md) registry rows. One
home now.

## What the BDI portal is

BDI = **Boletim Diário de Informações** — B3's daily information
bulletin. The portal (`https://arquivos.b3.com.br/bdi/tabelas`) is
where B3 moved its public data tables after decommissioning the
classic public data pages (announced for 2026-03-31). Every table is
a dated portal page with its own export button; the portal's own
routes are:

- the **paged route** — `POST /bdi/table` (the SPA's
  `GetTablePagedV2` flow: `/table/{name}/{date}/{dateFn}/{page}/
  {take}`, `take=500`, max 80 pages — the take is server-capped:
  1000 → HTTP 500, ≥2000 → HTTP 400);
- the **export route** — `POST /bdi/table/export` (the download
  button's own `GetCompleteTable` flow, body `{Name, Date, FinalDate,
  ClientId, Filters}`, timeout 300s — the fixed-income registry is a
  ~48 MB JSON).

Both clients live in `data_sources/b3/api/instruments_bdi.py`; the
catalog's routing flags live in
[`data_sources/b3/api/catalog.py`](../../../data_sources/b3/api/catalog.py)
(`B3_TABLES`); the landing path is the SAME `_upsert_table` the CSV
family rides (see [api/ARCHITECTURE.md](api/ARCHITECTURE.md)).

## The paged→export ladder

```
fetch_bdi_catalog(table, date)          (instruments_bdi.py)
   │
   ├─ for each date, newest → back (the walk-back):
   │    ├─ try the paged route (500 rows/page, ≤80 pages)
   │    │     a partial catalog is worse than none → big tables
   │    │     (>40k rows) fall to the export route by design
   │    ├─ on paged trouble → the export route (one shot, complete)
   │    │
   │    ├─ answered-but-empty (200, valid dict, values: [])
   │    │     = a DATE signal — the day is not published yet → walk back
   │    └─ transport failure (≠200 / exception / malformed 200)
   │          = the only trustworthy portal-down signal →
   │            TWO CONSECUTIVE stop the walk
   │
   └─ the whole ladder rides a ~600s wall-clock budget (the hung-
      portal case answers None; the next sync retries)
```

Rows land as STRINGS (the JSON values may carry ints/floats/nulls —
every cell is stringified, `None → ""`), both row shapes answered by
the export route (the positional list AND the dict keyed by column
name) are parsed. Tables that carry **no session-date column of
their own** get the ladder's winning date **INJECTED as `RptDt`**
(`bdi_inject_rptdt`) — the per-date replace key and the readers'
one-snapshot contract need it.

## The tables BraFin reads (the BDI family, by chapter)

The portal's own classifications (`GET /bdi/table/classifications`,
enumerated live 2026-12-16) name the chapters. Column counts are
live-verified.

| Chapter (portal) | BDI table | BraFin table | DB | Cols | Routing |
|---|---|---|---|---|---|
| Cadastro de instrumentos (ações) | InstrumentsEquities | `instruments` | instruments.db | 31 | file-first, rescue |
| " | InstrumentsEquities | `extra_catalog` (row-filtered) | extra_catalog.db | 31 | bdi_only · `extra_families` |
| Resumo de ações — pregão | ConsolidatedTradesEquities | `trades` | trades.db | 22 | rescue |
| " — pregão não regular | ConsolidatedTradesRVAfter | `after_hours` | after_hours.db | 8 | **bdi_preferred** (portal-only) |
| Derivativos de bolsa — posições em aberto | OpenPositionsEquities | `derivatives` | derivatives.db | 18 | rescue · inject RptDt |
| Derivativos de bolsa — cadastro | InstrumentsDerivatives | `instruments_derivatives` | instruments.db | 39 | bdi_only · snapshot |
| " | InstrumentsDerivatives | `futures_catalog` (row-filtered) | extra_catalog.db | 39 | bdi_only · `stock_future` |
| Renda fixa — cadastro | InstrumentRegistration | `instrument_registration` | instruments.db | ~270k rows | bdi_only · snapshot |
| Empréstimos de ativos — posições em aberto | BTBLendingOpenPosition | `lending` | lending.db | — | bdi_only |
| " — empréstimos registrados | BTBLoanBalance | `lending_balance` | lending.db | 18 | bdi_only |
| " (the per-contract tape) | BTBTrade | `lending_trades` | lending.db | 15 | bdi_only · inject RptDt |
| " (the renewals) | Renewals | `lending_renewals` | lending.db | 15 | bdi_only · inject RptDt |
| Tipos de investidores | SharesInvesVolum | `investor_volume` | investor_volume.db | 5 | bdi_only · inject RptDt |
| Derivativos — mark to market | DerivativesMtM | `derivatives_mtm` | derivatives_summary.db | 6 | bdi_only · inject RptDt |
| Derivativos (médias diárias) | DailyAverageDerivatives2 | `derivatives_daily_average` | derivatives_summary.db | 4 | bdi_only · inject RptDt |

The routing rules (file-first · `bdi_preferred` · `bdi_only`) and
the `bdi_row_filter` ingest-side predicates are the SAME vocabulary
the reads ride — see [B3.md](../B3.md)'s Sync Routing table for the
full prose. Every per-date table carries `bdi_history=21` (the
21-pregão backfill window — a fresh install walks the missing
business days back, one budgeted walk per sync).

## The freshness keys — per (database, table_name)

Every BDI table registers under its own source key, and the
freshness probe reads the DB **filtered by `table_name`** (the
registry's own grain: several tables share ONE db file — lending.db
carries four, instruments.db three, derivatives_summary.db and
extra_catalog.db two each; an un-filtered read would answer
whichever table synced LAST for every source in the file):

`b3-api-instruments` · `b3-api-trades` · `b3-api-after-hours` ·
`b3-api-derivatives` · `b3-api-instruments-derivatives` ·
`b3-api-instrument-registration` · `b3-api-lending` ·
`b3-api-lending-balance` · `b3-api-lending-trades` ·
`b3-api-lending-renewals` · `b3-api-investor-volume` ·
`b3-api-derivatives-mtm` · `b3-api-derivatives-daily-average` ·
`b3-api-extra-catalog` · `b3-api-futures-catalog`

On the WebUI's 🔄 Sincronização page each row's **Cobertura**
column discloses the portal table it reads — `webui/routes/sync.py`
`_coverage_of()` derives it from the registry's own kwargs → the
catalog's `bdi_table` (never a second hand-maintained list): every
`b3-api-*` row reads `BDI — <portal table>` (e.g.
`BDI — SharesInvesVolum`).

## The BDI market-size trio ([1.0.0.19])

Three portal tables, the user's own picks from the BDI opportunity
analysis, live-verified 2026-12-19 (columns AND rows, both routes):

| Table | Portal name | Shape | What it is |
|---|---|---|---|
| `investor_volume` | SharesInvesVolum ("Tipos de investidores") | 5 cols — `TckrSymb/Purchase/Sales/Partmil/PartPer`; **5 rows/day**, one per investor type (Institucionais · Instituições Financeiras · Investidor Estrangeiro · Investidores Individuais · Outros) | the session's volume share by investor type — the 📊 Participação B3 page |
| `derivatives_mtm` | DerivativesMtM ("Derivativos - Mark to Market") | 6 cols — `TckrSymb/XprtnDt/ClnrDays/AdjstdQtTax/SwpDscntFctr/MktVal`; one row per series of the curve (the SCS futures family) | the daily mark-to-market of the derivatives curve |
| `derivatives_daily_average` | DailyAverageDerivatives2 ("Derivativos") | 4 cols — `TckrSymb/TotalWithMinis/TotalNoMinis/ColOrder`; 9 rows, one per period (Dia · Mês · Mês anterior · Trimestre · … · Ano anterior); `TckrSymb` carries the PERIOD, `ColOrder` the portal's own ordering | the derivatives market's daily averages by period |

None of the three carries a session-date column (the date lives in
the REQUEST, not the payload) → `bdi_inject_rptdt` rides the
ladder's winning date on every row. `investor_volume` is the
equities story → its own db file (the after_hours naming pattern);
the two derivatives tables share `derivatives_summary.db` (one
TABLE per BDI table, the lending.db chapter pattern). NOTE: the
paged DRP route answers `investor_volume` with metadata + ZERO rows
on every date probed — the export fallback is the winning path,
exactly as the big catalogs.

**The number semantics the readers must own**: the BDI JSON lands
numbers as **DOT-decimals** (`"49257.5019928"`), NOT the CSV
family's PT-BR comma shape — the generic PT-BR parser
(`parse_br_number`) would read `"13.48"` as 1348.0 (the dot stripped
as a thousands separator). The BDI readers parse **DOT-first**
(`query_engine._bdi_float`).

## Reading the trio

`data_sources/b3/api/query_engine.py`:

- `investor_volume(date="")` — the session's five investor rows,
  parsed to floats (purchases/sales R$ mil + share %).
- `derivatives_mtm(date="")` — the per-series curve (maturity,
  business days, rate, discount factor, market value).
- `derivatives_daily_average(date="")` — the nine period rows in
  the portal's own `ColOrder`.

```python
from data_sources.b3.api.sync_engine import sync
from data_sources.b3.api.query_engine import investor_volume

sync(table="investor_volume")          # the day's five rows
investor_volume()                       # {"status": "ok", "rows": [...]}
```

## Pins

- `tests/data_sources/b3/api/test_bdi_market_size.py` — the trio's
  live-verified payloads (columns, rows, the injected RptDt, the
  sync_state grain, the DOT-decimal discipline).
- `tests/data_sources/b3/api/test_bdi_expansion.py` — the ladder's
  client contract (both export row shapes, the three-way honest
  degrade: transport failure → None · valid empty → the date signal
  · malformed 200 → failure), the registries, the per-table walk
  log lines.
- `tests/data_sources/b3/api/test_bdi_backfill.py` — the
  21-pregão backfill walk.

## See also

- [B3.md](../B3.md) — the domain index + the Sync Routing rules.
- [API.md](API.md) — the 15-table registry + the zero-session
  fences (the drift guard, the unregistered-spec fence, the
  zero-on-a-populated-day guard).
- [api/ARCHITECTURE.md](api/ARCHITECTURE.md) — the landing path
  (`_upsert_table`) + the CSV bulk family.
- [api/CHANGELOG.md](api/CHANGELOG.md) — version history.
- `docs/webui/ROADMAP.md` — the BDI opportunity analysis the
  market-size trio came from.

---

*Last updated: 2026-12-27 ([1.0.0.42] — the docs-reorganization
round: the BDI family's own doc, linked from the B3 indexes).*

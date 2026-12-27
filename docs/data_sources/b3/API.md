<- Back to [B3 Data Sources](../B3.md)

# 📡 API — B3 Market Data (the CSV file + the BDI portal)

B3 market data through TWO doors: the legacy CSV bulk-download API
(the richer, historically stable shape) and the BDI portal's
paged→export ladder (`arquivos.b3.com.br/bdi/tabelas` — the families
the file never served). One `_upsert_table` landing path owns them
both: the per-date replace for the append tables, the atomic
full-table replace for the snapshot tables, the Final/Parcial gate,
the ingest-side family filter ([1.0.0.24] — fail-closed) and the
21-pregão historical backfill.

**Key characteristics:**
- **15 tables** (see the registry below) — 4 from the legacy CSV
  family (instruments · trades · after_hours · derivatives), 11
  born on the BDI portal (the derivatives/fixed-income registries,
  the lending chapter, the market-size trio, the catalog-history
  pair).
- **Dynamic schema** — columns come from the payload (never
  hardcoded); `ensure_schema` ALTERs missing columns in place.
- **WAL + the atomic landing** — the full-snapshot replace is one
  transaction (DELETE + INSERT, rollback on failure); the boot pass
  ([1.0.0.24]) rides the cotahist index belt on the WAL walk.
- **The BDI ladder** — paged route first, the portal's own export
  (GetCompleteTable — the download button's flow) when the pages
  misbehave; two consecutive transport failures stop the walk.

---

## 🚀 Quick Start

```python
from data_sources.b3.api.sync_engine import sync
from data_sources.b3.api.query_engine import query, lookup_ticker

sync(table="trades")                    # today's prints (or the last Final)
lookup_ticker(ticker="PETR4")           # ticker → instruments row
query(ticker="PETR4")                   # the trades rows
```

---

## ⚙️ Configuration

| Storage | Path |
|---------|------|
| Instruments DB (instruments + instruments_derivatives + instrument_registration) | `database/b3/instruments.db` |
| Trades DB | `database/b3/trades.db` |
| After-hours DB | `database/b3/after_hours.db` |
| Derivatives DB (open positions) | `database/b3/derivatives.db` |
| Lending DB (4 tables) | `database/b3/lending.db` |
| Market-size trio (investor_volume · derivatives_mtm · derivatives_daily_average) | `database/b3/{investor_volume,derivatives_summary}.db` |
| Catalog-history pair (extra_catalog · futures_catalog) | `database/b3/extra_catalog.db` |

The root is the ONE resolver chain (`data_sources/_base/catalog.
resolve_data_root()` — `.env WEBUI_DATA_ROOT` > `DATABASE_ROOT` >
`<repo>/database`).

---

## 📋 The 15-Table Registry

| Table | Routing | DB | Key | What |
|---|---|---|---|---|
| instruments | file-first · full snapshot | instruments.db | TckrSymb | All listed securities (52 cols): ticker, ISIN, company name, segment, governance, maturity, strike |
| trades | file-first · per-date | trades.db | TckrSymb+RptDt | Daily regular session (15 cols): prices, volume, VWAP, oscillation — the prints |
| after_hours | **bdi_preferred** · per-date | after_hours.db | TckrSymb+RptDt | After-hours EQUITY trades (the legacy file serves the derivatives after-market tape — see the routing rules) |
| derivatives | file-first · per-date | derivatives.db | TckrSymb+RptDt | Options/futures open interest (17 cols): covered/uncovered qty, forward price |
| instruments_derivatives | bdi_only · full snapshot | instruments.db | TckrSymb | The derivatives chapter's own instrument catalog (the stock futures live HERE) |
| instrument_registration | bdi_only · full snapshot | instruments.db | TckrSymb | The fixed-income registry (InstrumentRegistration) |
| lending | bdi_only · per-date | lending.db | TckrSymb+RptDt | 🤝 Empréstimos — BTBLendingOpenPosition (the positions snapshot) |
| lending_balance | bdi_only · per-date | lending.db | TckrSymb+RptDt | BTBLoanBalance (the balances) |
| lending_trades | bdi_only · per-date | lending.db | TckrSymb+RptDt | BTBTrade (the per-trade tape) |
| lending_renewals | bdi_only · per-date | lending.db | TckrSymb+RptDt | BTBRenewals |
| investor_volume | bdi_only · per-date | investor_volume.db | RptDt | 📊 Participação B3 — SharesInvesVolum (the per-investor share of the session's volume) |
| derivatives_mtm | bdi_only · per-date | derivatives_summary.db | RptDt | DerivativesMtM (the per-day mark-to-market curve) |
| derivatives_daily_average | bdi_only · per-date | derivatives_summary.db | RptDt | DailyAverageDerivatives2 (the daily-average family) |
| extra_catalog | bdi_only · **row-filtered** · per-date | extra_catalog.db | RptDt+TckrSymb | The equities chapter's extra families (receipts · rights · warrants · block lots) — one record per pregão |
| futures_catalog | bdi_only · **row-filtered** · per-date | extra_catalog.db | RptDt+TckrSymb | The stock futures' roll calendar per session |

Every per-date table carries `bdi_history=21` (the 21-pregão backfill
window — a fresh install walks the missing business days back, newest
first, one budgeted walk per sync). The `bdi_row_filter` tables keep
only their own families' rows (the unified predicate — see the routing
rules in [B3.md](../B3.md); a payload that can't be filtered lands
NOTHING, fail-closed [1.0.0.24]).

[1.0.0.26] THE ZERO-SESSION FENCES (the 1.0.0.25 reviews' shared
finding — claude 1's P3-4 · claude 2's P2 · deepseek's P2): the
valid-empty verdict `[]` (the payload came, the columns were there,
none of the rows belong to the family) lands as the honest
`row_count=0` session **only on a fresh date**. Two new fences:

  · THE DRIFT GUARD — a `[]` whose payload carries **any unknown BDI
    category token** ([1.0.0.27] openai's P2-3: the 1.0.0.26
    wholesale-only rule missed the TARGETED rename — a known category
    alongside a renamed family; any unknown non-empty token on a
    zero-family verdict fails closed now, the tokens named in the
    log; the frozen 22-value vocabulary lives in
    `data_sources/b3/api/catalog.py` — `EQUITIES_CATALOG_VALUES` /
    `DERIVATIVES_CATALOG_VALUES`, the ONE home the webui's
    instrument-family registry imports too) flips to fail-closed: a
    portal rename is never the family's honest zero, the day is
    preserved, and the log NAMES the unknown tokens;
  · THE UNREGISTERED-SPEC FENCE ([1.0.0.27] z.ai's P3-4) — a future
    `bdi_row_filter` spec that forgets to register its vocabulary in
    `BDI_FILTER_VOCABULARY` fails closed LOUDLY (the 1.0.0.26 guard
    silently turned itself off for such a table);
  · THE ZERO-ON-A-POPULATED-DAY GUARD — a `[]` on a date that already
    carries rows is SUSPECT (a truncated page and a renamed category
    are indistinguishable from a genuine zero at the landing): the
    day is PRESERVED, the landing answers `skipped_partial`, and the
    next sync retries. [1.0.0.27] deepseek's P2-2: a flagged table
    without a `RptDt` column can never prove its zero honest — the
    arbitrary `columns[0]` count is gone and the zero fails closed
    (never a full-snapshot wipe). A FRESH date's zero still lands
    ([1.0.0.27] claude 1's edge) but it lands MARKED — when the
    family's last session carried rows, the log names the fall as
    SUSPEITO with the previous count.

The operator's escape for every one of these fences is the
exact-date forced sync — the explicit ask that a portal-rewritten
date be taken at its word, copy-pasteable from the fence's own
message:

```bash
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='extra_catalog', force=True, date_str='2026-12-17'))"
```

The backfill walk's progress line also reports the LANDED row count
(z.ai's P3) — never the raw payload size, so the honest-zero day no
longer announces the whole 79K-row catalog it walked. And a walk that
stops at a PRESERVED day now says so by name ([1.0.0.27] claude 1's
edge — a fence verdict is the guards working, never a "falhou na
gravação" bug).

---

## 🔧 Sync Commands

```bash
# the CSV family (file-first; a failed file falls to the BDI ladder)
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='instruments'))"
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='trades'))"

# any table, any date (the exact-date contract; the backfill never rides a user date)
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='trades', date_str='2026-12-18'))"

# the BDI-only families
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='lending'))"
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='investor_volume'))"
```

The WebUI's own 🔄 Sincronização page drives every table through its
own source key (`b3-api-instruments`, `b3-api-trades`, …
`b3-api-extra-catalog` — `skills/_freshness.py` keys the page's rows
by (database, table), the registry's own grain).

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](api/ARCHITECTURE.md) | The landing path, the routing table, the ladder, the backfill walk |
| [API.md](api/API.md) | The query modes |
| [CHANGELOG.md](api/CHANGELOG.md) | Version history |
| [INSTRUCTIONS.md](api/INSTRUCTIONS.md) | AI editing rules — what NOT to break |
| [BDI.md](BDI.md) | [1.0.0.42] The BDI portal family's own doc — the chapter-by-chapter table registry, the paged→export ladder, the freshness keys, the market-size trio |

---

*Last updated: 2026-12-27 ([1.0.0.42] — the docs-reorganization round:
BDI.md joins the subfile directory). Prior: 2026-12-20 (v1.0.0.24 —
the 15-table registry + the unified filter).*

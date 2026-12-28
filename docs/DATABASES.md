# The `database/` tree — every file and its owner

> [1.0.0.40] The reorg inventory (the user's ask: "check if anything
> needs to be reorganized, lots of new dbs, docs, etc"). The
> preflight panel's 🗄️ inventory walks this same list LIVE (a file the
> doc forgot shows up there anyway — the doc is the map, the panel is
> the truth). The PostgreSQL migration runbook
> (`docs/webui/POSTGRES.md`) imports one schema per domain from this
> table.

## The layout (one folder per data domain)

```
database/
├── cvm/        9 DBs   — the CVM filings family
├── b3/         12 DBs — the B3 family (cotahist + dividends + the API
│                         CSV family + the BDI-only tables)
├── bcb/        2 DBs  — the BCB family (SGS series + BCB Focus)
├── ddm/        8 DBs  — the DDM scrape family (one DB per page
│                        family, side by side)
├── anbima/     1 DB   — the OFFICIAL ETTJ curves (born 1.0.0.40)
├── cache/      — the payload/quote caches (safe to delete; rebuilt)
├── ddm_dumps/  — the zero-parse EVIDENCE pages (≤3 per slug,
│                 pruned with their .reason.txt twins)
├── webui_portfolio.json  — the carteira book (the JSON store)
└── webui_settings.json  — the WebUI settings (the JSON store)
```

<!-- [1.0.0.41] z.ai P2-4: the map is the reorg round's deliverable —
     the 1.0.0.40 header said b3/10 while the folder carries 12 and
     the table omitted three BDI-era files; ddm said 7 while its own
     table listed 8 rows. Counts verified against the live folder. -->

## The map

| File | Sync source key | Owner module | WebUI surface |
| --- | --- | --- | --- |
| `cvm/dfp.db` | `dfp` | `data_sources/cvm/` | Empresa — demonstrações |
| `cvm/itr.db` | `itr` | `data_sources/cvm/` | Empresa — trimestrais |
| `cvm/fre.db` | `fre` | `data_sources/cvm/` | Empresa — referência |
| `cvm/fca.db` | `fca` | `data_sources/cvm/` | Empresa — cadastro |
| `cvm/cad.db` | `cad` | `data_sources/cvm/` | o resolve_ticker |
| `cvm/bridge.db` | `bridge` | `data_sources/cvm/_bridge` | ticker ↔ CNPJ |
| `cvm/ipe.db` | `ipe` | `data_sources/cvm/` | eventos corporativos |
| `cvm/vlmo.db` | `vlmo` | `data_sources/cvm/` | Insiders |
| `cvm/cgvn.db` | `cgvn` | `data_sources/cvm/` | Governança |
| `b3/cotahist.db` | `cotahist` | `data_sources/b3/cotahist/` | cotações, o book, o resumo |
| `b3/dividends.db` | `b3_dividends` | `data_sources/b3/dividends/` | proventos por ticker |
| `b3/extra_catalog.db` | `b3-api-extra-catalog` · `b3-api-futures-catalog` | `data_sources/b3/api/` | os registros por data (o histórico de cotações dos extras) |
| `b3/derivatives_summary.db` | `b3-api-derivatives-mtm` · `b3-api-derivatives-daily-average` | `data_sources/b3/api/` | os somatórios de derivativos (MTM · média diária) |
| `b3/investor_volume.db` | `b3-api-investor-volume` | `data_sources/b3/api/` | a participação por investidor (BDI SharesInvesVolum) |
| `b3/instruments.db` | `b3-api-instruments` | `data_sources/b3/api/` | Opções, instrumentos |
| `b3/trades.db` | `b3-api-trades` | `data_sources/b3/api/` | o tape |
| `b3/after_hours.db` | `b3-api-after-hours` | `data_sources/b3/api/` | after-hours |
| `b3/derivatives.db` | `b3-api-derivatives` | `data_sources/b3/api/` | posições em aberto |
| `b3/lending.db` | `b3-api-lending` (+`-balance`, `-trades`, `-renewals`) | `data_sources/b3/api/` | 🤝 Empréstimos |
| `b3/index.db` | `b3-index` | `data_sources/b3/index/` | Índices (IBOV…) |
| `b3/isin_index.db` | `b3-isin` | `data_sources/b3/index/` | a ponte ISIN |
| `bcb/sgs.db` | `sgs` | `data_sources/bcb/sgs/` | Macro — juros/inflação/câmbio · a linha PTAX do Câmbio |
| `bcb/focus.db` | `focus` | `data_sources/bcb/focus/` | Macro — expectativas (o gêmeo oficial) |
| `ddm/inflation.db` | `ddm-inflation` | `data_sources/ddm/inflation/` | Mercado — Inflação |
| `ddm/juros.db` | `ddm-juros` | `data_sources/ddm/juros/` | Mercado — Juros |
| `ddm/poupanca.db` | `ddm-poupanca` | `data_sources/ddm/poupanca/` | Mercado — Poupança |
| `ddm/acoes.db` | `ddm-acoes` | `data_sources/ddm/acoes/` | Mercado — Ações |
| `ddm/focus.db` | `ddm-focus` | `data_sources/ddm/focus/` | Mercado — Focus (o gêmeo DDM) |
| `ddm/fluxo.db` | `ddm-fluxo` | `data_sources/ddm/fluxo/` | Mercado — Fluxo |
| `ddm/cambial.db` | `ddm-cambial` | `data_sources/ddm/cambial/` | Mercado — Câmbio (novo 1.0.0.40) |
| `ddm/dividends.db` | `ddm-dividends` | `data_sources/ddm/dividends/` | Mercado — Proventos (a agenda) |
| `anbima/ettj.db` | `anbima-ettj` | `data_sources/anbima/` | Mercado — Curvas (novo 1.0.0.40) |

## The reorg verdict (what this round checked)

- **No file moves.** Every DB lives in its domain folder under a
  documented owner — the sprawl the user noticed is GROWTH (the B3
  API family's 6 DBs since 1.0.0.6, the lending chapter, cambial +
  ettj this round), not disorder. Moving data files under users'
  live installs is the one reorganization that can never be taken
  back safely; the map above is the honest answer.
- **The naming discipline holds**: every DB file = one sync source
  key = one owner module = one preflight row (the four-way
  agreement the registry/count pins enforce).
- **Two folders are NOT databases**: `cache/` (delete-safe, rebuilt
  by the walks) and `ddm_dumps/` (diagnostic evidence, ≤3 HTMLs per
  slug + their reason twins, pruned every write).
- **The JSON stores** (`webui_portfolio.json`, `webui_settings.json`)
  are the only non-SQLite data: they ride the same data-root chain
  (`WEBUI_DATA_ROOT` → `DATABASE_ROOT` → default), never their own
  root (the v1.28.14 unification).
- **PostgreSQL**: the per-domain folder map above is exactly the
  schema-per-domain plan — see `docs/webui/POSTGRES.md`.

## PostgreSQL & Query Layer Guardrails

- **Bounded connection pools:** Every worker/process must acquire connections from a shared, bounded pool rather than opening a connection per metric, indicator, or engine call (`valuation`, `ratios`, `dividends-engine`, background cache builders).
- **Total client budget & fan-out caps:** Throttle parallel queries during cache misses and multi-metric evaluations (via a semaphore or bounded executor) so a single entity lookup or background rebuild (such as `sector_medians`) cannot exhaust server connections (`too many clients already`).
- **Cache-miss backpressure & slow-path isolation:** Coalesce duplicate background rebuilds for the same key, return `building: true` / cached states immediately, and keep heavy reads isolated from fast interactive endpoints.
- **Partial failure isolation & bounded retries:** A failed auxiliary engine or metric must degrade cleanly rather than failing unrelated endpoints; retry transient pool/connection errors with bounded backoff and fail fast on auth or schema errors.
- **Standard PostgreSQL portability:** Target vanilla PostgreSQL features without requiring optional third-party extensions or vendor-specific continuous aggregates unless explicitly feature-gated.
- **Environment-driven config only:** Supply connection targets, credentials, SSL settings, and pool bounds via environment variables—never commit environment-specific hosts, ports, passwords, or paths to repository docs.

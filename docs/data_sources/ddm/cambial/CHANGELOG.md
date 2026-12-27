<- Back to [DDM Cambial](ARCHITECTURE.md)

# DDM Cambial — Changelog

[1.0.0.42] this file joins the docs-reorganization round (the
subfolder had shipped with ARCHITECTURE.md only — the docs-reorg
ask: "the docs for the other sources need to be updated").

## [1.0.0.42] — the docs round + the review tail

- The WebUI half's two z.ai findings (both RAN on 41, pinned in
  `tests/webui/test_mercado_new_families.py`):
  - **the /ano chart reads OLDEST-FIRST** — the anos histórico
    serves newest-first and the chart served the years backwards
    (the user's report: "newest date is on the left and oldest is
    on the right, unlike all other charts, invert that"); the
    /semana chart walks the same reverse.
  - **the year-shaped PTAX anchor** — the ano rows carry a BARE
    year as ref, so the month-keyed dólar lookup never matched
    anything (the user's report: "line with dolar ptax isnt
    displaying" on /ano); a year-shaped ref now anchors the
    YEAR-END PTAX (December's when the year closed, else the
    latest month the series carries).
- The source half's z.ai P3-5 tail (pinned in
  `tests/data_sources/ddm/test_cambial_source.py`): a "Últimos N"
  summary row no longer hijacks `doze_meses` — the row must carry
  its own number (or its name).
- The docs set completed: [INSTRUCTIONS.md](INSTRUCTIONS.md) +
  [API.md](API.md) + this file join ARCHITECTURE.md (the fluxo
  convention's full set); the "other six DDM DBs" count fixed to
  the folder's own truth (eight side by side).

## [1.0.0.41] — the review battery (executed whole)

- **z.ai P2-2** — a tbody-LESS table rode its header as the first
  data row and silently DROPPED the weekly histórico behind a
  green "ok" face (sync "ok", weekly scope 0, no zero-parse, no
  dump): the shared `first_data_row` strips the header vocabulary
  before `_classify` ever reads a label.
- **z.ai P3-3** — a REORDERED summary table (led by "Ano de 2026")
  classified `''` and the whole summary silently dropped:
  `_classify` consults `_summary_key` before giving up.
- **z.ai P3-5** — a malformed summary week ("Semana de 32/13 a
  40/14/2026") used to answer a garbage ref; both ends validate now.

## [1.0.0.40] — birth (the mercado-families round)

The user's ask: "https://www.dadosdemercado.com.br/fluxo-cambial —
check tabs on chart Saldo por mês e dólar (Total / Comercial /
Financeiro) also Histórico table (Semana / Mês / Ano)".

- 5 files under `data_sources/ddm/cambial/`, riding the `_base/`
  package (BaseDDMCatalog · BaseDDMFetcher · BaseDDMSyncEngine): catalog
  (3-table schema), fetcher (the page walk + the label-shape
  classifier + `_week_range` with the New-Year crossing), sync
  engine (the zero-parse honesty wired at birth: error + dump +
  poison, never "ok with 0"), query engine (`summary` ·
  `by_scope` · `monthly`).
- `database/ddm/cambial.db`: `cambial_observations` (PK `(scope,
  ref)`, the three histórico grains) + `cambial_summary` (the five
  KPI rows, full-replace per sync) + `sync_state` (the
  poison-aware stamp, `slug='cambial'`).
- The WebUI's Mercado page gained the **Câmbio** family
  (`webui/services/mercado/cambial.py`): overview/semana/mês/ano
  subtabs; the site's Total/Comercial/Financeiro TABS become three
  bar series on ONE grid; the dólar line reads the official BCB
  PTAX month-end (sgs series 1 — the DDM page's own line is
  chart-only JavaScript, no table behind it).
- Wired at every seam: the `ddm-cambial` registry key, the
  freshness key, the Sincronização group + coverage line, the DB
  inventory.
- Pins: `tests/data_sources/ddm/test_cambial_source.py` +
  `tests/webui/test_mercado_new_families.py`.

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — the source contract.
- [`API.md`](API.md) — the query functions.
- [`INSTRUCTIONS.md`](INSTRUCTIONS.md) — the rules.

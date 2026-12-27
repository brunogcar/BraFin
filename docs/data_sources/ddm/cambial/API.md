<- Back to [DDM Cambial](ARCHITECTURE.md)

# DDM Cambial — API Reference

Sub-domain: **`cambial`**
Domain: `ddm`
Source: <https://www.dadosdemercado.com.br/fluxo-cambial> (HTML
scrape, CloudFront-protected — full Chrome browser headers)
Storage: `database/ddm/cambial.db`

[1.0.0.42] this file joins the docs-reorganization round (the
subfolder had shipped with ARCHITECTURE.md only).

## No route modes — the direct contract

`data_sources/ddm/cambial/` carries **no `MANIFEST`/`route()`** —
unlike its seven DDM siblings, it is not discoverable through
`data_sources.ddm.route()`. The family owns a direct contract (the
one-source shape): the sync registry key dispatches the sync, and the
WebUI imports the query engine's functions directly.

```python
from data_sources.ddm.cambial.sync_engine import sync_all
from data_sources.ddm.cambial import query_engine as q
```

## The sync entry point

### `sync_all(force: bool = False) -> dict`

Fetch the single `/fluxo-cambial` page → parse the four tables →
upsert the three histórico grains + the five summary rows + the
sync_state stamp.

- **Returns**: `{"status": "ok"|"error", "rows": <int>, "summary_rows":
  <int>, "last_date": <ISO — the page's own "Dados até" stamp>,
  "synced_at": <iso>, "checked_in": True}`.
- A page that parses to ZERO observations (no summary row, no
  histórico row) is an **error** — the failing HTML lands under
  `<data_root>/ddm_dumps/cambial_*.html` (≤3 per slug, with its
  `.reason.txt` twin) and the sync_state row is POISONED
  (`synced_at=""`): freshness reads stale immediately, never "ok
  with 0 rows".
- The histórico grains land with `INSERT OR REPLACE` on `(scope,
  ref)`; the five summary rows are a **full replace** (`DELETE FROM
  cambial_summary` first — the page's current picture; a dropped key
  clears, never ghosts).

```python
sync_all()   # → {"status": "ok", "rows": 220, "summary_rows": 5, ...}
```

The WebUI drives it through the source key **`ddm-cambial`** — the
registry (`skills/_base/sync_guard.py`), the freshness walk
(`skills/_freshness.py`), the Sincronização page's coverage line
(`"DDM — fluxo cambial (US$ · semana/mês/ano)"`) and the degradation
note all name the same key.

## The query functions

All reads open `cambial.db` **read-only**; a missing DB answers
`{"status": "not_synced", "error": <path>}`. Every function returns
a dict with a `status` key.

### `summary() -> dict`

The five KPI rows + the family's stamp.

- **Returns**: `{"status": "ok", "summary": {"hoje": {...}, "semana":
  {...}, "mes": {...}, "ano": {...}, "doze_meses": {...}},
  "last_date": <str>, "synced_at": <str>}` — each row `{period_key,
  period_label, ref_date, total, comercial, financeiro, synced_at}`
  (US$ millions, REAL).

### `by_scope(scope: str, limit: int = 0) -> dict`

The histórico rows for one grain, **newest first** (the tables' own
read; the CHARTS reverse — see [ARCHITECTURE.md](ARCHITECTURE.md)'s
[1.0.0.42] note).

- **Params**: `scope` ∈ `semana | mes | ano` (anything else answers
  `{"status": "error", "error": "escopo inválido: ..."}`);
  `limit` (0 = all).
- **Returns**: `{"status": "ok", "count": <int>, "observations":
  [{"scope", "ref", "period_label", "period_start", "period_end",
  "total", "comercial", "financeiro", "synced_at"}, ...]}` — `ref` is
  the week's `period_start` ISO · `YYYY-MM` · `YYYY` per grain;
  `period_label` keeps the page's own label as evidence.

### `monthly(limit: int = 0) -> dict`

The MÊS grain **ascending** (oldest first) — the chart's bars. Same
shape as `by_scope("mes")` with the observations reversed (and the
optional `limit` taken from the END — the most recent months).

```python
q.by_scope("semana", limit=52)   # the last 52 weeks, newest first
q.monthly()                      # ~Set/2016 → hoje, oldest first
```

## Page shape + boundary normalizations

Every table on the page carries the same four columns — `Período |
Total | Comercial | Financeiro` — and the parser classifies each
table by its FIRST data row's own label shape (no class, no id, no
tab — the 1.0.0.39 anchor-free discipline):

| First-row label | Grain |
| --- | --- |
| `18/12/2026` (a bare date) | the summary |
| `14/12 a 18/12/2026` | the weekly histórico |
| `Dezembro de 2026` | the monthly histórico |
| `2026` / `2008 (desde 01/09/2008)` | the yearly histórico |

| Raw DDM form | Normalized | Field |
| --- | --- | --- |
| `-2.842` (PT-BR thousands) | `-2842.0` (US$ mi) | `total`/`comercial`/`financeiro` |
| `14/12 a 18/12/2026` | `ref="2026-12-14"` + `period_end="2026-12-18"` | the weekly row |
| `28/12 a 02/01/2027` | start `2026-12-28` (the year-crossing week reads both years) | the weekly row |
| `Dezembro de 2026` | `ref="2026-12"` | the monthly row |
| `2026` | `ref="2026"` | the yearly row |
| `Dados até 18/12/2026` | `last_date="2026-12-18"` | the stamp (fallback: the summary's bare date) |
| `--` / empty | `None` | any numeric |

## Where the WebUI reads it

`webui/services/mercado/cambial.py` — the Mercado page's **Câmbio**
family (the Câmbio tab): `overview` (5 KPIs — hoje · semana · mês ·
ano · últimos 12 meses, each Total with the Comercial/Financeiro
breakdown in the tooltip — + the monthly chart: Total/Comercial/
Financeiro as three bar series on ONE grid + the DÓLAR line on the
right axis) · `semana` (52 weeks) · `mes` (the whole monthly
history, ~2016 → hoje) · `ano` (2008 → hoje). The dólar line is the
official BCB PTAX month-end (`data_sources/bcb/sgs` series 1,
best-effort — no sgs.db → the line rides off with an honest note;
the [1.0.0.42] year-shaped anchor answers the /ano chart's
year-end dólar).

Pins: `tests/webui/test_mercado_new_families.py` (the family
payloads + the [1.0.0.42] oldest-first/year-end-PTAX chart round);
`tests/data_sources/ddm/test_cambial_source.py` (the source's own —
the four tables, the label shapes, the year-crossing week, the
zero-parse poison + dump, the [1.0.0.41]/[1.0.0.42] review
battery).

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — file map + DB schema + the
  honesty contracts.
- [`INSTRUCTIONS.md`](INSTRUCTIONS.md) — NEVER DO + ALWAYS DO rules.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
- [`../../DDM.md`](../../DDM.md) — the DDM domain landing page.

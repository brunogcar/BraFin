<- Back to [ANBIMA ETTJ](ARCHITECTURE.md)

# ANBIMA ETTJ — API Reference

Sub-domain: **`ettj`**
Source: `https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp`
(public form POST — `escolha=2 · Idioma=PT · Dt_Ref=dd/mm/yyyy ·
saida=csv`)
Storage: `database/anbima/ettj.db`

[1.0.0.42] this file joins the docs-reorganization round (the
ettj family had shipped with architecture prose only).

## No route modes — the direct contract

Unlike the DDM/BCB/B3 families, `data_sources/anbima` owns NO
`MANIFEST`/`route()` dispatcher: it is a one-source domain, and the
sync registry key is the whole routing surface. Callers import the
modules directly:

```python
from data_sources.anbima.sync_engine import sync_all
from data_sources.anbima import query_engine as q
```

## The sync entry point

### `sync_all(force: bool = False) -> dict`

One sync = one business day's curve (the fetch's ladder answers the
last PUBLISHED date — see [ARCHITECTURE.md](ARCHITECTURE.md)). The
observations accumulate: every sync day adds a `ref_date`.

- Fetch `fetch_ettj_csv()` (the POST + the 7-hop business-day
  ladder, anchored on the Brasília day).
- Parse: the NS parameter rows + the main vertices table
  (`INSERT OR REPLACE`) + the Circular 3.361 rows
  (`INSERT OR IGNORE` — the main table wins a disagreement).
- Zero observations AND zero params → `{"status": "error", …}`
  (the format changed; nothing recorded).
- **Returns**: `{"status": "ok"|"error", "rows": <int>, "last_date":
  <"YYYY-MM-DD" — the curve's date>, "synced_at": <iso>,
  "checked_in": True}`.

```python
sync_all()          # → {"status": "ok", "rows": 51, "last_date": "2026-12-24", ...}
```

The WebUI drives it through the source key **`anbima-ettj`**
(`skills/_base/sync_guard.py` → `sync_all`), and the Sincronização
page's Cobertura column reads `"ANBIMA — ETTJ (curvas de juros
oficiais)"`.

## The query functions

All reads open `ettj.db` **read-only** (SQLite `mode=ro` URI); a
missing DB answers `{"status": "not_synced", "error": <path>}` —
never a crash. Every function returns a dict with a `status` key.

### `latest_dates(n: int = 3) -> dict`

The `n` most recent curve dates, newest first.

- **Returns**: `{"status": "ok", "dates": ["2026-12-24", ...]}`.

### `curve_on(ref_date: str, curve: str) -> dict`

One curve's vertices for one date, ascending.

- **Params**: `ref_date` (`YYYY-MM-DD`), `curve` ∈
  `CURVES = ("pref", "ipca", "implicita")` (the DDM page's own three
  tabs — anything else answers `{"status": "error", "error":
  "curva inválida: ..."}`).
- **Returns**: `{"status": "ok", "ref_date", "curve",
  "observations": [{"vertex_days": 126, "years": 0.5, "rate":
  3.6079}, ...]}` — `years` is `vertex_days / 252` rounded to 2
  (the chart's x-axis unit).

### `family_snapshot(curve: str, dates: int = 3) -> dict`

The chart + table read the Mercado page's Curvas family rides: the
`dates` most recent curves for one curve type, newest first, each
with the per-vertex delta against the previous date in the family.

- **Params**: `curve` (as `curve_on`), `dates` (how many recent
  curve dates; the WebUI uses 3 — three chart lines).
- **Returns**: `{"status": "ok", "curve", "curves":
  [{"ref_date": "2026-12-24", "observations": [{"vertex_days",
  "years", "rate", "prev_rate", "delta_pb"}, ...]}, ...]}` —
  `prev_rate` is the same vertex on the previous synced date;
  `delta_pb` is `(rate − prev_rate) × 100` rounded to 0 (the
  vertices table's **Variação p.b.** column; `None` when the
  previous date carries no such vertex — the short vertices only
  the circular table fills).

```python
q.family_snapshot("pref", dates=1)
# → {"status": "ok", "curve": "pref", "curves": [{"ref_date": "2026-12-24",
#     "observations": [{"vertex_days": 21, "years": 0.08, "rate": 13.7412,
#                       "prev_rate": 13.6882, "delta_pb": 5.0}, ...]}]}
```

## The data contract (what lands in `ettj.db`)

| Table | PK | Rows | What |
|---|---|---|---|
| `ettj_observations` | `(ref_date, vertex_days, curve)` | one per vertex × curve × date | `rate` REAL, % a.a. — `pref` (main + the circular 21/42/63 fills), `ipca`, `implicita` |
| `ettj_ns_params` | `(ref_date, curve)` | 2 per sync (`pref`, `ipca`) | Beta 1–4 + Lambda 1–2 REAL — the Nelson-Siegel model behind the curve |
| `sync_state` | `slug='ettj'` | 1 | `last_date` = the ref_date that landed · `synced_at` · `row_count` |

Boundary normalizations (the fetcher owns them, all downstream
values are clean):

| Raw CSV form | Normalized | Where |
|---|---|---|
| `3,6079` | `3.6079` | rates |
| `1.008` (vertex) | `1008` (days) | vertex_days |
| `1,17E-02` / `1.2E-03` | `0.0117` / `0.0012` | NS params (the E-form parses its mantissa — [1.0.0.41]) |
| empty cell / `--` | `None` (never an observation) | the long-end cells |

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — the endpoint contract, the
  Circular 3.361 state machine, the ladder, the DB schema.
- [`INSTRUCTIONS.md`](INSTRUCTIONS.md) — NEVER DO + ALWAYS DO rules.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
- [`../ANBIMA.md`](../ANBIMA.md) — the domain index.

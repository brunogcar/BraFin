<- Back to [ANBIMA](../ANBIMA.md)

# ANBIMA ETTJ — Architecture

Sub-domain: **`ettj`**
Domain: `anbima`
Born: **[1.0.0.40]** — the Curvas-de-Juros round (the user's ask:
"ANBIMA might be the real source, check and possible add new
data_source").
Docs split into this subfolder **[1.0.0.42]** (the docs-reorganization
round — the domain's docs had shipped as one flat file).

## What it reads

The official **ETTJ** — Estrutura a Termo das Taxas de Juros, the
Brazilian sovereign yield curve ANBIMA estimates and publishes every
business day. ONE endpoint, a classic-ASP form POST (the page's own
"Download" button):

```
POST https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp
escolha=2 · Idioma=PT · Dt_Ref=<dd/mm/yyyy> · saida=csv
```

`escolha=2` is REQUIRED — the same POST without it answers an EMPTY
body (verified live: 24/12 answers 2.9KB, 23/12 answers 0 bytes
without the field; pinned by `test_escolha_2_rides_the_post`). The
answer is an **ISO-8859-1 semicolon CSV** with PT-BR comma decimals,
CRLF (verified live 24/12/2026, 2.9KB):

1. the dated **Nelson-Siegel header** + the two parameter rows
   (`PREFIXADOS`, `IPCA` — six numbers each: Beta 1–4, Lambda 1–2,
   comma-decimal scientific notation like `1,17E-02`);
2. the **main vertices table** —
   `Vertices;ETTJ IPCA;ETTJ PREF;Inflação Implícita` — one row per
   vertex in **business days (252/year)**: 126 · 252 · 882 · `1.008`
   (PT-BR thousands = 1008 days) · 2.268 · `2.520` · `8.316` (33
   years). From ~2520 days on only IPCA is published — the other
   cells ship EMPTY and never become observations;
3. the **`PREFIXADOS (CIRCULAR 3.361)` table** — the pref curve again
   at the short vertices 21/42/63/126 (see the state machine below);
4. the **per-bond fit errors** (`Erro Título a Título` — LTN/NTN-F/
   NTN-B) — parsed past, never stored (member-grade detail, not
   charted; pinned by `test_the_bond_error_section_is_never_stored`).

## The main-vs-Circular state machine (`_in_circular`)

TWO `Vertices` tables ride the same CSV and the classifier is a
one-flag state machine (`fetcher.parse_ettj_csv`):

- a line whose head contains `circular` + `prefix` **ARMS** the flag;
- the next `Vertices` header **consumes** it: `circular` if armed,
  `main` if not — the flag is never sticky ([1.0.0.41] deepseek
  P3-2 + z.ai P2-1, RAN: with the Circular section BEFORE the main
  table, the old sticky flag classified the main header as circular
  too and stored the main table's IPCA column as `curve=pref`);
- a blank/empty line ends the section (the flag resets with the
  section).

**[1.0.0.42] z.ai's P2-1 residual** (RAN on the 41 tree, pinned by
`test_the_circular_heading_with_no_blank_line_arms`): a
`PREFIXADOS (CIRCULAR …)` heading can land DIRECTLY after a
main-table row — no blank line, the layout churn the state machine
exists for. The section-ending branch must ARM the flag too, or the
following `Vertices` header classifies MAIN and the circular table's
pref rates land on the IPCA curve (the repro: `ipca@126 = 99.9999`
replacing 3.6079, with duplicate keys and `pref@21` vanishing). Both
the outside-a-section branch AND the section-ending branch arm the
flag now.

### The sync semantics (main wins, circular only fills)

| Row source | INSERT verb | Meaning |
|---|---|---|
| main table (`ipca` · `pref` · `implicita`) | `INSERT OR REPLACE` | the main table is the authority — its values replace |
| Circular 3.361 (`from_circular: True`) | `INSERT OR IGNORE` | the circular rows only FILL the short vertices the main table does not carry (21/42/63); on a disagreement the MAIN value wins |

The real file agrees at every shared vertex (126 carries the same
13,5294 in both tables); the OR IGNORE flag exists so a future
disagreement cannot silently flip the curve.

## The business-day ladder

The service carries ~5 business days. Today answers an **EMPTY 200**
until the day's curve is published, so `fetch_ettj_csv` walks back
one business day at a time — **max 7 hops** (`_MAX_LADDER`), then the
honest give-up: `"Nenhum ETTJ publicado nos últimos 7 dias úteis"`.
A Monday sync lands Friday's curve (pinned by
`test_the_ladder_walks_back_to_the_published_date`).

[1.0.0.41] deepseek P2-4 + z.ai P3-4: the ladder's anchor is the
**BRASÍLIA day** (`data_sources/b3/_br_date.br_today` — the
codebase's own one-clock rule). A UTC host flips the day at
21:00–03:00 BRT and used to ask for "tomorrow": an empty ladder hop
at best, the wrong ref_date at worst (pinned by
`test_the_anchor_is_the_brasilia_day`).

## The number grammar (`_br_number`)

PT-BR comma decimals (`3,6079`), dot thousands (`1.008` on the
vertex days), and **scientific notation** in the Nelson-Siegel rows
(`1,17E-02` → 0.0117). [1.0.0.41] deepseek P3-1: a DOT-mantissa
scientific form (`1.2E-03` — another ANBIMA export's shape) used to
have its dot stripped before the float parse (`12E-03` = 0.012,
10× high); the E-form parses its mantissa directly now. `--`/`-`/
empty → `None` (the empty long-end cells never become observations).

## File map (5 files)

```
data_sources/anbima/
├── __init__.py          # the family docstring (no MANIFEST/route —
│                        #   a one-source domain, the direct contract)
├── catalog.py           # ETTJ_URL, SCHEMA_SQL (3 tables),
│                        #   anbima_data_dir()/db_path()/connect()
├── fetcher.py           # fetch_ettj_csv(ref?) — the POST + the
│                        #   ladder; parse_ettj_csv (NS params + the
│                        #   two vertices tables); _br_number,
│                        #   _prev_business_day
├── sync_engine.py       # sync_all(force) — one date per sync; the
│                        #   zero-parse honesty at birth
└── query_engine.py      # CURVES, latest_dates(n), curve_on(date,
                         #   curve), family_snapshot(curve, dates)
```

## Database

`database/anbima/ettj.db` — the domain's own folder (its first and
only member), under the ONE resolver chain
(`data_sources/_base/catalog.data_dir("anbima")`).

- **`ettj_observations`** — PK `(ref_date, vertex_days, curve)`;
  `curve` ∈ `pref|ipca|implicita`; `rate` in % a.a. (the CSV's own
  unit — `13,5294` = 13.5294%). The observations **ACCUMULATE**: one
  sync = one business day's curve, so a month of daily syncs owns a
  month of curves — the history the DDM page never shows.
- **`ettj_ns_params`** — PK `(ref_date, curve)`; the Nelson-Siegel
  betas + lambdas per curve — the "way more data than the table" the
  user suspected, stored.
- **`sync_state`** — the family's stamp (`slug='ettj'`), carrying the
  ref_date that actually landed.

### The honesty contracts (at birth)

- a 200 that parses to ZERO observations AND zero NS params is an
  ERROR (the format changed — named, never "ok with 0"):
  `"O CSV veio (HTTP 200) porém o parser respondeu 0 observações — o
  formato mudou? Nada gravado."` Nothing is written.
- the sync_state stamp carries the ref_date that actually landed
  (the ladder's winning date, not the requested one).
- the good run answers `checked_in=True` — the check-in IS the
  freshness.

## Where the WebUI reads it

`webui/services/mercado/curvas.py` (the Mercado page's **Curvas**
family, [1.0.0.40]): three subtabs — prefixada · ipca_mais ·
implicita (the DDM page's own three tabs) — each built from
`query_engine.family_snapshot(curve, dates=3)`: the 1a/5a/10a KPIs
(vertices 252/1260/2520) + the curve chart (one line per synced
date) + the vertices table with **Variação p.b.** against the
previous synced date. Degradation names the source key exactly as
the Sincronização page lists it (`anbima-ettj`).

The freshness key **`anbima-ettj`** (`skills/_freshness.py`
`get_freshness()` → `_check_db_freshness(anbima_path())`) is the
same key the sync registry dispatches on (the poison-aware read:
any empty `synced_at` stamp in the table reads STALE).

## Pins

`tests/data_sources/anbima/test_ettj_source.py` — the CSV fixture is
VERBATIM from the real endpoint (the whole structural skeleton):
the three curves with every shape (thousands dots, scientific
notation, the empty long-end cells), the NS parameters, the circular
merge, the bond-error section refused, the ladder (one walk-back +
the seven-hop give-up), the escolha=2 field, the sync + the family
snapshot with `delta_pb`, the zero-parse verdict, and the
[1.0.0.41]/[1.0.0.42] review battery (the reorder case, the
no-blank-line circular heading, the dot-mantissa parse, the
Brasília anchor).

## See also

- [`API.md`](API.md) — the query functions + the sync contract.
- [`INSTRUCTIONS.md`](INSTRUCTIONS.md) — NEVER DO + ALWAYS DO rules.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
- [`../ANBIMA.md`](../ANBIMA.md) — the domain index.

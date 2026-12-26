# ANBIMA — Data Source

Domain: **`anbima`**
Source: <https://www.anbima.com.br/informacoes/est-termo> (the
classic public ETTJ page — "Estrutura a Termo das Taxas de Juros")
Auth: **none** (public, no WAF, no tokens — verified live)
Born: **[1.0.0.40]** — the user's ask: "ANBIMA might be the real
source, check and possible add new data_source" (it IS: DDM's
`/curvas-de-juros` page itself credits "a ETTJ divulgada pela
ANBIMA" — this source reads the original, not the republishing).

## The endpoint

A classic-ASP form POST (the page's own "Download" button):

```
POST https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp
escolha=2 · Idioma=PT · Dt_Ref=<dd/mm/yyyy> · saida=csv
```

`escolha=2` is REQUIRED — the same POST without it answers an EMPTY
body (verified live). The answer is an ISO-8859-1 semicolon CSV with
PT-BR comma decimals:

1. the dated Nelson-Siegel header + the two parameter rows
   (`PREFIXADOS`, `IPCA`);
2. the main vertices table — `Vertices;ETTJ IPCA;ETTJ PREF;
   Inflação Implícita` — one row per vertex in **business days**
   (252/year; `1.008` is PT-BR thousands for 1008 days; from ~2520
   days on only IPCA is published, the other cells ship empty);
3. the `PREFIXADOS (CIRCULAR 3.361)` table — the pref curve again at
   the short vertices 21/42/63 (INSERT OR IGNORE: the main table
   wins a disagreement, the circular rows only FILL);
4. the per-bond fit errors (LTN/NTN-F/NTN-B) — parsed past, never
   stored (member-grade detail, not charted).

## The ladder

The service carries ~5 business days. Today answers EMPTY until the
day's curve is published, so the fetch walks back one business day at
a time (max 7) — a Monday sync lands Friday's curve.

## File map (5 files)

```
data_sources/anbima/
├── __init__.py          # the family docstring
├── catalog.py           # ETTJ_URL, SCHEMA_SQL (3 tables),
│                        #   anbima_data_dir()/db_path()/connect()
├── fetcher.py           # fetch_ettj_csv(ref?) — the POST + ladder,
│                        #   parse_ettj_csv (NS params + vertices)
├── sync_engine.py       # sync_all(force) — one date per sync; the
│                        #   zero-parse honesty at birth
└── query_engine.py      # latest_dates(n), curve_on(date, curve),
                         #   family_snapshot(curve, dates) — the
                         #   Curvas family's chart + delta read
```

## Database

`database/anbima/ettj.db` (its own domain folder — the ANBIMA
family's first member).

- `ettj_observations` — PK `(ref_date, vertex_days, curve)`; `curve` ∈
  `pref|ipca|implicita`; `rate` in % a.a. **The observations
  ACCUMULATE**: every daily sync adds a curve date, so a month of
  syncs owns a month of curves — the history the DDM page never
  shows.
- `ettj_ns_params` — the Nelson-Siegel betas + lambdas per
  `(ref_date, curve)` — the "way more data than the table" the user
  suspected, stored.
- `sync_state` — the family's stamp (`slug='ettj'`).

## Where the WebUI reads it

`webui/services/mercado/curvas.py` (the Mercado page's **Curvas**
family — Prefixada / IPCA+ / Inflação implícita subtabs, the user's
chart tabs; each: the 1a/5a/10a KPIs + one line per synced date + the
vertices table with Variação p.b. against the previous date).

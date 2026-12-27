<- Back to [ANBIMA ETTJ](ARCHITECTURE.md)

# ANBIMA ETTJ — Changelog

[1.0.0.42] this file joins the docs-reorganization round (the
family's docs had shipped as one flat `docs/data_sources/ANBIMA.md`
with no subfolder — the user's ask: "not subfolder anbima with the
files like the other sources").

## [1.0.0.42] — the docs round + the state-machine residual

- The docs moved to the house convention: this `ettj/` subfolder
  (ARCHITECTURE · API · INSTRUCTIONS · CHANGELOG) + the domain
  index [`anbima/ANBIMA.md`](../ANBIMA.md); the old flat
  `docs/data_sources/ANBIMA.md` retired.
- The parser's **section-ending branch arms `_in_circular` too** —
  a `PREFIXADOS (CIRCULAR …)` heading landing DIRECTLY after a
  main-table row (no blank line) used to end the section without
  arming, so the following `Vertices` header classified MAIN and
  the circular pref rates landed on the IPCA curve (z.ai's P2-1
  residual, RAN on the 41 tree: `ipca@126 = 99.9999` replacing
  3.6079, `pref@21` vanishing). Pinned by
  `test_the_circular_heading_with_no_blank_line_arms`.

## [1.0.0.41] — the review battery (executed whole)

- **deepseek P3-2 + z.ai P2-1** — the circular flag is CONSUMED by
  the header it classifies (a reordered layout answered the main
  table's IPCA column as `curve=pref`). Pinned by
  `test_the_circular_section_reset_on_a_reordered_layout`.
- **deepseek P3-1** — the dot-mantissa scientific form parses its
  mantissa directly (`1.2E-03` → 0.0012, was 10× high). Pinned by
  `test_the_scientific_dot_mantissa_parses`.
- **deepseek P2-4 + z.ai P3-4** — the ladder anchors on the
  BRASÍLIA day (a UTC host asked for "tomorrow" after 21:00 BRT).
  Pinned by `test_the_anchor_is_the_brasilia_day`.

## [1.0.0.40] — birth (the mercado-families round)

The user's ask: "https://www.dadosdemercado.com.br/
curvas-de-juros — … It has way more data than the table below.
ANBIMA might be the real source, check and possible add new
data_source."

- **ANBIMA IS the real source** — DDM's page itself credits "a ETTJ
  divulgada pela ANBIMA"; this family reads the original
  (`est-termo/CZ-down.asp`, public, no WAF — verified live).
- 5 files under `data_sources/anbima/` (no MANIFEST/route — a
  one-source domain): catalog (3-table schema), fetcher (the POST +
  the 7-hop business-day ladder + the CSV parser), sync_engine
  (one date per sync, `INSERT OR REPLACE` main / `INSERT OR IGNORE`
  circular), query_engine (`latest_dates` · `curve_on` ·
  `family_snapshot` with `delta_pb`).
- The "way more data" stored: the full vertex ladder (126 → 8316
  dias úteis; the circular table fills 21/42/63) + the Nelson-Siegel
  parameters per curve — and the observations ACCUMULATE (a month of
  syncs owns a month of curves).
- The WebUI's Mercado page gained the **Curvas** family
  (`webui/services/mercado/curvas.py`): prefixada · ipca_mais ·
  implicita subtabs, 1a/5a/10a KPIs, one chart line per synced
  date, the vertices table with Variação p.b.
- Wired at every seam: the `anbima-ettj` registry key, the freshness
  key, the Sincronização group + coverage line, the DB inventory
  (`database/anbima/ettj.db`).
- Pins: `tests/data_sources/anbima/test_ettj_source.py` (the
  VERBATIM live CSV fixture) +
  `tests/webui/test_mercado_new_families.py` (the family wiring).

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — the endpoint contract.
- [`API.md`](API.md) — the query functions.
- [`INSTRUCTIONS.md`](INSTRUCTIONS.md) — the rules.

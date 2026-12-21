<- Back to [WebUI Overview](../WEBUI.md)

# 🗺️ WebUI Roadmap

> **Open work only.** Everything that already shipped lives in the
> [CHANGELOG](CHANGELOG.md); how the app is built lives in
> [ARCHITECTURE.md](ARCHITECTURE.md). This file is one entry per idea,
> never a release note.
>
> **[1.0.0.16] THE PRUNE** (the user's ask: "check what was already
> shipped and remove from roadmap, that file is getting huge and
> difficult to select what to implement next"): the shipped items and
> the entire review-round registers section (every REVIEW-N entry —
> history the CHANGELOG already owns) left this file; what remains is
> the pickable OPEN work, unchanged.
>
> **[1.0.0.17] THE VERIFIED PRUNE** (the user's methodology question:
> "when you removed the shipped items, was it roadmap-claim or
> code-check?" — the honest answer for 1.0.0.16 was roadmap-claim +
> CHANGELOG cross-read, no per-item code verification): this round
> VERIFIED all 47 remaining open items against the code (grep + read,
> every verdict cited). 45 held exactly. Two were STALE — the
> before/after completeness split (shipped at v2.2.1.2 —
> portfolio_views.py's own "THE COMPLETENESS SPLIT" block; the item
> left this file) and the keyboard-shortcuts ask (its own first
> example — `/` focusing the search + Alt+1..9 switching tabs —
> shipped at [WebUI 2.0]; the item was re-scoped to the open `g d`
> sequence half). One was a CONTRADICTION — the agent chat tab
> described its own retirement as open work; it moved to Deferred.
> The prune now runs verified: an item only leaves or stays on code
> evidence.
>
> **[1.0.0.24] THE SKILLS-DOCS + MENU + B3-CLASSES ROUND** (the
> user's list + the five 1.0.0.23 reviews, answered on code): (1)
> **the skills-docs port** — the agent repo's docs/skills
> (7581b5f8, the pre-trim state) lives in BraFin as docs/skills/
> (121 files + the SKILLS.md index; every webui path remapped to
> the per-tab layout, the agent-platform specifics out, the
> investsite family honored as never-in-the-spin-off, the
> origin-repo tests prefixed `agent-repo:`); (2) **the menu
> reorder** — the ☰ drawer reads the user's own order (Painel ·
> Tickers · Ferramentas · Carteira · Mercado · Macro) with the
> ui.tabs virtual migration's third step; (3) **the Proventos B3
> split** — the Visão Geral subtab is B3 (the slug + the
> visao-geral alias), Por Empresa/Calendário carry the B3 · BDRs ·
> Todas pills (?classe= through the dispatch contract), the agendas
> sort by ex date desc and the charts got useful (the DPA color
> scale Top-10, the Dividendo/JCP mix, the four-lifecycle calendar
> chart); (4) **Investidores into Fluxo** — "Participação B3" as
> the Fluxo's fifth subtab (the old URLs 302 preserving ?date=; the
> Líquido column + the real per-side percentages + the R$-based
> doughnut); (5) **the slow 💼 card's index belt** — the cotahist
> CREATE INDEX statements only ran at table creation; the belt
> (the new idx_cotahist_mt_bdi_date composite among them) rides
> every ensure_schema + the boot's WAL pass, and the session read
> is MIN(refdate) over the covering index; (6) **the user-side
> pytest failures** — the repo-hygiene pins read the COMMITTED
> tree: untracked apply-step scratch warns with the cleanup
> command (never fails), tracked strays keep failing with the git
> rm line; (7) **the reviews** — the filtered-empty landing guard
> (fail-closed on missing filter columns; the walk counts the
> filter-empty date as a miss), the WAL-aware cache stamps (the
> -wal sidecar's mtime; the VLMO stamp carries the db path; the
> insider memo's entries keyed on the signature), the lettered
> preferred classes (PNB/PNC/PND → 5/6/7; the explicit ticker
> token outranks the class tokens; conflicting tokens answer ''),
> the ratio's NULL skip, the composite listing key + the
> volume-by-date intersect, the unified ingest/read family
> classifier, the b3-index/ipe REQUIRED_SOURCES corrections and
> the bdi_preferred disclosure; (8) **the data_sources sweep** —
> the docs catch the BDI era (memory_db → database, the agent venv
> paths out, the 15-table registry + the routing table + the
> DATA_SOURCES.md index that every back-link always named).
>
> **[1.0.0.23] THE ENTRIES-BY-DATE ROUND** (the user's list + the
> three 1.0.0.22 reviews — openai · deepseek · z.ai — answered on
> code): (1) **the entries-by-date record** — the extra families'
> listings are RECORDED per pregão now (extra_catalog ·
> futures_catalog, the 21-pregão backfill, the per-subtab "Histórico
> por pregão" with the Novos/Retirados deltas); trades itself joined
> the bdi_history walk (the 1.0.0.20 prune left it out — every
> evolution chart read 1-2 sessions on a fresh install) and the walk
> prefers the legacy file per date (back live, richer and stabler
> than the flaky portal export); (2) **the BDI-shape read fixed** —
> the unconditional UndrlygTckrSymb1 leg crashed every extra subtab
> empty on a BDI-born catalog; (3) **the stock futures' own home** —
> the BDI split the catalog in two (the futures live in
> instruments_derivatives — PETRPF27 · ABEVOG27), and after_hours
> carries bdi_preferred (the legacy file's tape is the DERIVATIVES
> after-market — landing it would delete the equities rows); (4) **the
> after-hours rework** — the widgets are gone, the chart is the
> user's own spec (Último line + Preço médio dashed + Qtd columns,
> renamed), the OHLC columns answer the shape honestly (the equities
> after-hours OHLC exists in NO source — dropped with the naming
> note); (5) **the premium/moneyness rework** — PricFctr as the
> confirmed ratio, the class parsed from the AsstDesc (a PN receipt
> reads the PN close), the strikeless BNS warrants' premium variant;
> (6) **the performance round** — the 💼 Carteira's 8.6s (the
> baselines' whole-history pull → the MAX join), the proventos cards'
> 2.3s (the mtime-stamped events cache), the cluster card's 2.4s (the
> VLMO-mtime windowed memo); (7) **the reviews** — the strike shapes
> tightened ([0-9] only; exact thousands groups; the defensive try),
> the GLOB's own gaps (the '*' is any-sequence — the exact
> re.fullmatch owns the vote), pyyaml in the test extra, the aria
> twin, the one-line chart-grid descriptions, CurQty's format-aware
> belt; (8) **the per-tab organization** — the 37 tab-owned services
> moved into eight family folders (painel · carteira · mercado ·
> macro · tools · empresa · opcoes · extra), every import path
> rewritten, the suite green on the new layout (the user's ask
> answered; the shared/infra services stay at the root by design).

> **[1.0.0.22] THE ALIGNMENT + HARDENING PRUNE** (the user's list +
> the FIVE 1.0.0.21 reviews — openai · deepseek · claude 1 · claude 2 ·
> z.ai — every finding answered on code): (1) **the 🤝 Empréstimos
> alignment** — both chart descriptions are ONE line (the full rule
> text rides the title's tooltip: chart_desc + the ⓘ marker); the two
> chart cards share one height and the tables under them start at the
> same y (DOM-verified: both table tops at 954px); (2) **the two
> machine-dependent pins** (the user's own red run on a synced tree) —
> the red-flags FCO fallback and the valuation door's offline probe now
> BUILD the empty shape they describe (the single-fetch annual pass +
> the 12 engines answer None/empty on any machine) instead of assuming
> it; the two nested-copy pins the user saw red were the stale BraFin/
> folder on their tree, which their own 1.0.0.21 commit then deleted
> (51,879 deletions); (3) **the CI failure** (openai's P1 — the run the
> user linked): pyyaml joins requirements.txt (the lint-gates pin
> imports it; the CI pytest job died with ModuleNotFoundError);
> (4) **the strike parser's three corrections** — dot-only is a DECIMAL
> whatever the fraction length (checked against the live instruments.db:
> 6,768 distinct strikes, no 3-decimal dot shape, max 2 decimals),
> negatives/nan/inf/booleans answer None, a leading R$ is stripped;
> (5) **the same parser owns the forward price** (claude 1's finding —
> the three FwdPric reads still rode the PT-BR parser while the
> derivatives.db ships BOTH shapes: 6,156 BDI dot-decimal rows and 363
> legacy-CSV comma rows): every BDI-sourced forward price on the 🧮
> Termo pane read 100× (133658.74 → 13365874) — fixed at all three sites
> and pinned; (6) **the positions vote's series-shape fence** (openai's
> P2): GLOB root||'[A-Z][0-9]*' — a root-prefix neighbour (PETRAB1) no
> longer over-shows the tab when the Asst probe cannot vouch for the
> root; (7) **the backfill's two hardenings** (openai · claude 2): the
> recent-window gate is bounded on both sides and the answered-date
> guard finds the native RptDt column by NAME (a RptDt-second answer
> lands; an all-foreign-date answer counts toward the breaker); the
> soft budget is documented and the "sec_b" probe became a sentinel.
> The engine-wide numeric sweep that produced (5) found the remaining
> BDI reads clean (the integer columns are integer-shaped; _bdi_float
> and _br_float are already format-aware). No OPEN item left on this
> code — the round was the user's fresh list + the reviews.
>
> **[1.0.0.21] THE LAYOUT + STRIKE PRUNE** (the user's own list +
> the FIVE 1.0.0.20 reviews — claude 1 · claude 2 · openai · deepseek
> · z.ai — every finding answered on code): (1) **the 90× strike** —
> the Evolução's PMC lines/KPIs read ~R$ 3.500 over a R$ 39 cotação
> because query_engine's instruments join parsed B3's dot-decimal
> ExrcPric ("211.48") with the PT-BR parser (21148): the format-aware
> `_strike_float` now owns BOTH join sites (the chain strike + the
> PMC) — PETR4 reads 44,49/40,04 again, the right axis comes back to
> the price range and the cotação line is visible (the real cause
> behind the 1.0.0.20 "can't see the line" report); (2) **the 🤝
> Empréstimos layout** — Empresa leaves both tables, Ticker rides
> before Pregão on the registrations table, and each chart pairs with
> its own table in one column (`pair_with_next` on a chart section →
> the renderer's fin-col-grid: the positions table under "Empréstimos
> × Cotação", the registrations table under "Contratos × Ratio", side
> by side on the desktop, stacked on the phone); (3) **the Painel
> proventos links** — every row of 💰/📅 links to its own company's
> Proventos page (the per-item href); (4) **the ranking row's ticker
> slot** — 90px + a rigid pill: the ⭐ never shrinks the ticker or
> overprints the name again; (5) **the reviews** — the nested
> `BraFin/` copy removed (+ tests/test_repo_hygiene.py keeps the tree
> flat), the backfill's shared 600s budget + 3-silent-pregões breaker
> + honest landed count + recent-window early exit (sync_engine.py),
> the `has_options` root fence (company_tabs.py — PETRG36/PETRA215
> vote; the `ROOT[0-9]*` GLOB never matched a real series), the
> orphaned staged-row re-kick + `_staged_at` TTL (financials.py), the
> PageGrids identity-fenced catalog reset (50-grid-system.js), the
> unhashable select value's 400 (settings.py), and the CI-gates pins
> joining the pytest collection (pytest.ini). The 1.0.0.20 docs' stale
> 1523 was reconciled to the tree's real 1528. No OPEN item left on
> this code — the round was the user's fresh list + the reviews.
>
> **[1.0.0.20] THE HISTORICAL-BACKFILL PRUNE** (the user's question
> — "doenst bdi have historical data to fill the tables and
> specially the db?" — answered in the engine, plus the four 1.0.0.19
> review fixes): the BDI per-date tables' HISTORICAL BACKFILL shipped
> as `bdi_history` (catalog.py — 21-pregão targets on the lending
> family · the market-size trio · the derivatives/after_hours rescue
> twins) + `sync_engine.py`'s `_bdi_history_backfill` (the business-day
> walk behind every successful landing, idempotent per date; an
> exact-date ask never walks — the [1.0.0.9] contract; trades
> deliberately stays OUT — its per-trade tape alone would be tens of
> millions of rows, a storage round of its own). The review answers
> ride the same commit: the mixed after-hours table's COALESCE(TradQty,
> FinInstrmQty) read + NULL-filled slots (extra.py's [1.0.0.20]
> sniff), the Opções tab's positions-data OR (company_tabs.py), the
> disabled theme separator's 400 (settings.py's _coerce), the P/C
> legends' plain Calls/Puts (options.py), the Investidores KPI's own
> bilateral name, and the grid manager's company-identity page tag +
> both-lists boot reset (50-grid-system.js). The lint gates grew
> their own round too (ruff's F601/F602 + F704/F707; the CI push
> trigger's `branches: ain]` corruption repaired + the pytest suite
> joined CI). No OPEN item left on this code — the round's work was
> the user's fresh list, not this file's picks.
>
> **[1.0.0.19] THE VOCABULARY + GRIDS + BDI PRUNE** (the user's
> list + the four 1.0.0.18 reviews, all verified in code before
> leaving): (1) **Bank/FII/BDR valuation policies** — webui/services/
> issuer_policy.py (the policy registry + the ladder instruments →
> curated bank roots → cotahist BDI → BDR suffix, fail-open) + the
> gate on every valuation surface incl. the Histórico 5A; (2) **the
> instrument-family registry** — webui/services/mercado/instrument_families.py
> (20 entries over the 22 live SctyCtgyNm values; TERM registered,
> RENDA FIXA + FX/forward as the named gaps; the 🏷️ Ticker consults
> it); (3) **short-covering breakdown** — the "fechou X de Y · abriu
> W" legs on BOTH sim surfaces (40-sim-widgets.js + 70-carteira-
> page.js); (4) **date-aware prices** — the provenance badges (ao
> vivo · último fechamento · informado) reading _simCadence.prov on
> both surfaces; (5) **the parked-saves + cold-load reset edge** —
> 50-grid-system.js's [1.0.0.19] E (the restore carries the parked
> saves + the _preReset-null case keeps an authoritative snapshot);
> (6) **the ownership generations** — [1.0.0.19] F (the generation-
> owned _resetting + the token-fenced refresh GET); (7) **the
> ACTIVE-view-only manager** — [1.0.0.19] B (the EAGER catalog
> registration — the 🧩 lists every view's cards, mounted or not).
> All seven left on cited code.
>
> **[1.0.0.18] THE USER'S PICKS PRUNE** (the user's own "lets do"
> list — six items picked from this file, all shipped this round and
> all verified in code before leaving): (1) **Dividend payback** —
> portfolio.py's own "[1.0.0.18] DIVIDEND PAYBACK" block (the custo
> coberto column + the years-to-payback tooltip) + the CUSTO COBERTO
> column in 70-carteira-page.js; (2) **the saved-grid migration's
> explicitly-empty destination** — settings.py's "[1.0.0.18] THE
> EXPLICITLY-EMPTY EDGE" (a stored empty list now always rides, so
> the Focus-split migration can't copy the legacy pane over it);
> (3) **the simulator cadence's failure marker** — 40-sim-widgets.js's
> "[1.0.0.18] THE FAILED-TICK STALENESS MARKER" (a failed refresh
> re-arms the cadence and says so on both surfaces); (4) **the macro
> side-by-side mobile tabbed view** — 20-company-charts.js's "[1.0.0.18]
> THE MOBILE TABBED VIEW" renderer + the delegated tab switch
> (≤640px, one table at a time, the pair's own title stems as tabs);
> (5) **multiple themes** — solarized/midnight/high-contrast JSONs in
> webui/themes/ + the color-scheme rows (the registry lists itself);
> (6) **the cold-build progressive answer** — financials.py's staged
> writer (partial body + sections_done per section group) + the
> client's progressive paint. All six left this file on cited code.
>
> **[v2.2.1.8] THE REDO** (the user's asks: "there still lots of items
> without Where, What changes and Result, also make new line between
> each item, to make easier to read, provide better explanation to all
> items, some i dont understand what means and what impacts, redo
> roadmap.md, organize it better and keep consistency"): every item now
> carries the same three answers, in the same order, with a blank line
> between items; the grouping is by CATEGORY (one home per item), and
> the round-residual notes that used to live inside items were folded
> into them as `Shipped so far:` lines so nothing was lost. No item was
> dropped — only reorganized and re-explained.

## How to read every item

Every entry answers the same three questions, always in this order:

- **Status** — the ITEM-BY-ITEM read: every item opens with where it
  stands — ✅ shipped (with the rounds that built it), 🔕 open, 🔔
  partial (the shipped half named), 📖 documented/registered by
  design. [v2.2.1.16] the round read every claim at its named location
  and shipped SIXTEEN items whole (the DPA-cut + radar cards, the
  Diário dividend credit, the canonical valuation snapshot, the
  Proventos × DPA unification — THE P1 — with the ratios paths
  unified, the stock-future/rights/receipts/warrants reads, and the
  five [dados] pipeline items); those left THIS file for the CHANGELOG
  (the house contract), the [tickers] ranking-cards item stays 🔔
  (its reads shipped; the twin render is a JS-modules round).
- **Where** — the exact surface it lands on (page → view → section),
  so you know where to look when it ships;
- **What changes** — what gets built, backend and frontend, in one or
  two plain-language lines (what it does, not how it is coded);
- **Result** — what you will SEE or DO differently once it ships (the
  everyday impact, why it matters).

## The categories

| Tag | Home |
|-----|------|
| `[painel]` | Painel (dashboard) widgets, cards, alerts |
| `[renda]` | Income reads (proventos, yield, goals) |
| `[performance]` | Returns, benchmarks, attribution, curves |
| `[caixa]` | Cash, movements, transfers, projections |
| `[m[Mercado]` | Market + company research surfaces |
| `[extra]` | The 🧩 Extra tab's instrument families |
| `[tickers]` | The 🏷️ Ticker page |
| `[sim]` | The 🧪 Simular what-if engine |
| `[export]` | Files out (.xlsx, CSV, IRPF, .ics) |
| `[dados]` | Data quality, sync, provenance, tests, CI |
| `[ux]` | Navigation, polish, accessibility, theming |

---

## [painel] — Painel widgets

- [ ] **Digest: event-ID tracking instead of day stamps** (openai's v2.1.13 review P2) `[painel]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — untouched since registration. v2.2.1.15 shipped the digest's honest DEGRADED note (the held-read failure paints “resumo parcial”, never a clean-looking empty book — openai 4 on v2.2.1.14); the per-event ID memory is unbuilt.

  - **Where**: the Painel's 🕰️ "O que mudou" digest (the box at the top that summarizes what changed since your last visit).
  - **What changes**: today the digest remembers the DAY you last visited, so anything that happened that same day shows again on your next visit — by design. Instead, it would remember the ID of each event it already showed you, so each event is announced exactly once.
  - **Result**: "since your last visit" is exactly that — nothing you already saw is re-announced later the same day.
## [renda] — income reads
## [performance] — returns, benchmarks, attribution

- [ ] **Reinvestment (DRIP) what-if** (registered v2.1.15.9) `[performance]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — untouched since registration.

  - **Where**: Carteira → 📈 Evolução (a "DRIP" toggle on the simulator).
  - **What changes**: replay the same book with every dividend reinvested at the pay-date closing price (the replay engine and the price-by-date lookup already exist — this is a new scenario over them).
  - **Result**: "how much more would I have if I had reinvested every dividend?" — one toggle.

- [ ] **Rank evolution: relative-move measure** (openai's v2.1.13.1 review) `[performance]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — untouched since registration.

  - **Where**: Mercado → Índices (the movers chart).
  - **What changes**: the movers chart ranks by ABSOLUTE rank change today — moving from rank 1 to 3 counts the same as 100 to 102, though the first is a huge move and the second is noise. The relative measure ("maiores mudanças relativas") weights the move by where it started.
  - **Result**: the movers read weight significance, not just steps.

## [caixa] — cash, movements, transfers

*(v2.2.1.5 closed this family's open items: the cash ledger's implicit-fill drill-down — data × conta × valor, one click deep — and the saldo sparkline beside the movements table. Both shipped.)*
## [m[Mercado] — market + company research

- [ ] **The issuer-policy ladder's next rungs** (the 1.0.0.19 round's own follow-ups) `[Mercado]`
  - **Status (1.0.0.19)**: 🔕 OPEN — three honest gaps the round named.

  - **Where**: webui/services/empresa/issuer_policy.py (the ladder) + the bank/FII question sets.
  - **What changes**: (a) the ETF class — `SctyCtgyNm = ETF *` lands corporate fail-open today (provenance named); an ETF policy would read its own question set (fee? index tracked? none of it is in the repo yet — the honest door is the instruments registry); (b) the bank NIM · cost-to-income reads render "DRE bancária — layout não mapeado no BraFin" (the DFP layout has no mapped engine — a mapping round of its own); (c) the curated bank-roots list (ITUB·BBDC·BBAS·SANB·BPAC·BPAN·BRSR·BIDI·BEES — named as curated) could retire behind a CVM CAD setor rung the day cad.db carries setor data.
  - **Result**: the ladder's every class answers its own question set — no bank, ETF or FII reads a corporate question again.

- [ ] **% of capital by investor type** (deepseek F4 — CHECKED in v2.1.12 AND re-checked v2.2.0.1: the FRE does NOT carry it) `[m[Mercado]`
  - **Status (1.0.0.19)**: 🔕 OPEN at the company level — the MARKET-wide half shipped (the Mercado page's Investidores family reads BDI SharesInvesVolum: the volume share by investor type for the whole market, every pregão); the per-COMPANY read (who owns THIS float's capital, beside the FRE counts chart) still has no source — the FRE carries counts only.

  - **Where**: company → 🏛️ Governança → Acionistas → Free Float (beside the counts chart).
  - **What changes**: the FRE's `distribuicao_capital` table carries only the NUMBER of holders by type (PF/PJ/Institucionais) — the CAPITAL share per type needs a quantity-by-type field the FRE does not have (verified twice against the synced schema). Building it needs a different source (a custody/agent-level dataset) or stays unbuilt — an honest "unknown", never a fabricated split.
  - **Result**: "who OWNS the float" (capital), not just "how many owners" (counts) — the question the tab's own subtitle asks.

- [ ] **Auditor changes and related-party transaction checks** (deferred with the v2.1.2 Financeiro review — re-checked v2.2.0.1: the cache still does not carry the data) `[m[Mercado]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — cache re-verified to lack the data (v2.2.0.1); the sync-engine extension is the gate.

  - **Where**: company → Financeiro → Red Flags (two more checks).
  - **What changes**: two classic governance red flags — auditor rotation/changes and related-party transactions. The v2.2.0.1 re-check confirmed the synced FRE database carries only documentos / posicao_acionaria / distribuicao_capital / remuneracao_orgao / capital_social; the auditor's name and mandate live in the FRE `geral` sub-table (needs a sync-engine extension with the CVM CSV's exact column names verified against a real ZIP first — guessing them repeats the v1.1 all-NULL bug), and related-party transactions exist only as attachment TEXT, not structured rows.
  - **Result**: the full governance red-flag set — honest to add only when the source data is actually in the cache.
- [ ] **DCF — one model, not two** (REVIEW-6) `[m[Mercado]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: company → Valuation → Valor Intrínseco (the headline DCF card vs the sensitivity table's Base scenario).
  - **What changes**: make the normalized 5Y-median FCF model the canonical headline AND the sensitivity table's Base (one number), with the TTM-FCF read as a labeled fallback; today the two can legitimately disagree on the same card.
  - **Result**: the headline DCF and the table's Base column agree by construction; the label names which model the number rides.

- [ ] **Fluxo: per-investor coverage disclosure** (openai's v2.1.13.1 review) `[m[Mercado]`
  - **Status (v2.2.1.15)**: 🔔 PARTIAL — the genuine-zero day + net-basis label shipped (v2.1.14); the per-investor coverage line is open.

  - **Where**: Mercado → Fluxo (monthly/annual cumulative charts).
  - **What changes**: missing observations accumulate as zero (a missing day compounds as nothing); v2.1.14 fixed the genuine-zero day + the net-basis label — the per-investor coverage disclosure ("dias sem dado por investidor") is open.
  - **Result**: a partially-synced investor series never reads as a quiet period.

- [ ] **Mercado: the Câmbio family + the Opções entry point** (deepseek's v2.1.13.1 review) `[m[Mercado]`
  - **Status (v2.2.1.15)**: 🔔 PARTIAL — the DDM↔SGS twin notes + the Focus pointer shipped (v2.1.14); the Câmbio family wrapper and the Opções entry are open.

  - **Where**: the Mercado landing's family map.
  - **What changes**: v2.1.14 added the DDM↔SGS twin notes + the "Câmbio à vista → Macro" pointer inside Focus; a full Câmbio family (a thin wrapper over the Macro spot + Focus expectations) and an Opções entry (a link or chain browser over cotahist_derivatives) are open.
  - **Result**: FX and options are reachable from the market-level home.

## [extra] — the 🧩 Extra tab's instrument families
## [tickers] — the 🏷️ Ticker page

- [ ] **The after-hours market-wide table's option-symbol leak** (the 1.0.0.19 round's own find) `[tickers]`
  - **Status (1.0.0.19)**: 🔕 OPEN — pre-existing, found while building the per-paper reading.

  - **Where**: the 🏷️ Ticker page's 🌙 After Hours market-wide table (the pane's non-paper half).
  - **What changes**: `_norm_root` strips to `PETR4L` and the remainder reads as pure digits, so an option symbol like PETR4L260 passes the fence and its rows ride the equities after-market table; the per-paper half is already guarded (ROOT+digits shape validation).
  - **Result**: the market-wide after-market table carries only equities — an option's after-hours tape never reads as the share's.

- [ ] **The instrument-family registry's company-side adoption** (the 1.0.0.19 round's own follow-up) `[tickers]`
  - **Status (1.0.0.19)**: 🔕 OPEN — the registry landed with ONE choke point wired.

  - **Where**: webui/services/mercado/instrument_families.py's consumers — the company Extra tab's buckets (`_EXTRA_BUCKETS`), the badge pass's predicate vocabulary, and the `extra:*` adapter registrations still carry their own literals.
  - **What changes**: the company-side fences consult the registry the way tickers.py's `extra_section` already does (a thin lookup per surface); the no-drift pin (the registry metas == `_EXTRA_SUBS`) keeps the pair honest meanwhile.
  - **Result**: a new family lands in ONE place on every surface — the registry's own contract, company pages included.

- [ ] **The Extra family's ranking cards** `[tickers]`
  - **Status (v2.2.1.16)**: 🔔 PARTIAL — the market reads it waited
    on shipped (the roll calendar / volume-OI / basis reads above,
    the same _trades_latest probe the twin rides); the twin's own
    render (the ranking cards in the 🏷️ Ticker Extra pane) needs an
    JS-modules round — its fixed-column renderer is a client change.

  - **Where**: 🏷️ Ticker → Extra (the market-wide families).
  - **What changes**: the other families' own shape — próximos vencimentos, maior volume, maior OI — once the market reads land.
  - **Result**: the family's headline answers in three cards, not a table pilgrimage.


## [sim] — the 🧪 Simular what-if engine

- [ ] **Transaction costs** `[sim]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: 🧪 Simular (the Carteira's section + the Painel widget) — an optional execution-cost profile beside the fee-free default.
  - **What changes**: corretagem, emolumentos, ISS, spread/slippage, day-trade vs swing — an opt-in cost profile the replay engine applies; the fee-free read stays the default comparison.
  - **Result**: "what would this ACTUALLY cost me" beside the frictionless what-if.

- [ ] **Cash balance + the honest Patrimônio** `[sim]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: 🧪 Simular's KPI strip.
  - **What changes**: either rename the wealth KPI (Valor das posições) or carry opening cash through the buys/sells (caixa antes → depois, alocação, capital comprometido).
  - **Result**: the KPI names exactly what it measures.



- [ ] **Per-row notes + the shareable link** `[sim]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: 🧪 Simular's rows; the URL.
  - **What changes**: notes stay in the scenario; the URL encodes only the hypothetical trades (no account ids, no positions).
  - **Result**: a what-if you can send someone.

- [ ] **Scenario comparison + multi-day timelines** `[sim]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: 🧪 Simular — the big evolutions, kept separate from the lightweight what-if.
  - **What changes**: A/B scenarios against the same snapshot; a sequence engine with cash/dividends/splits.
  - **Result**: the what-if grows into a planner without losing the quick answer.

## [export] — files out

- [ ] **IRPF export** (qwen's v2.1.13 review) `[export]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: Carteira → 📄 Exportar para IRPF (beside the CSV export).
  - **What changes**: the Receita's importable Bens e Direitos / Rendimentos Isentos / Rendimentos Tributáveis rows built from the tx + proventos + position data (the asset-code mapping is the real work).
  - **Result**: hours of manual transcription into the IRPF program become one file.

## [dados] — data quality, sync, provenance, tests, CI

### The BDI portal catalog (the future of the B3 data — enumerated live 2026-12-17)

The portal's own catalog endpoint — `GET https://arquivos.b3.com.br/
bdi/table/classifications`, the same JSON the portal's SPA loads to
build its table tree (75 tables across 10 families; the paged/export
routes the repo rides — GetTablePagedV2 and GetCompleteTable — came
from the SPA's own bundle) — answers "what other endpoints are
there?". The derivatives rescue (OpenPositionsEquities) and the
lending chapter (BTBTrade + Renewals) already graduated to the
[CHANGELOG](CHANGELOG.md); the families below are the still-open menu
(what shipped lives THERE, never here — the house rule).

- [ ] **The B3 indices and macro tables** `[dados]`
  - **Status (1.0.0.19)**: 🔕 OPEN for the composition tables — the live read stands: `Previa`, `PreviaQuadrimestral` (carteiras teóricas — the natural first pick, no current source) and `INDEXES` answer HTTP 200 with a VALID dict and ZERO columns/rows on every date probed (the portal serves the definitions but B3 hasn't populated them). **The claimed-this-round left the unclaimed list**: `SharesInvesVolum` now feeds the Mercado page's Investidores family + its own fonte (b3-api-investor-volume), and `DerivativesMtM`/`DailyAverageDerivatives2` feed the "Tamanho do mercado" context on Termo/Opções (32 → 35 fontes). Still unclaimed: `EconomicIndicators` (440 rows/day — the RTD indicator vocabulary), `HistoricalExchange` (3 rows/day), `AverageChart` (13 monthly points) — all consolidation decisions under the repo's own rule (índices read cotahist, macro reads SGS/Focus; a source only enters with a consumer surface).
  - **Where**: the families the repo already owns from OTHER sources (índices from cotahist, macro from SGS/Focus) — a consolidation decision, not a gap.
  - **What changes**: the composition read (`PreviaQuadrimestral` — índice composition per quadrimester, NO current source at all) waits on B3 to actually publish the table; the others stay per-table decisions under the repo's own rule — no source without a consumer surface (índices read cotahist, macro reads SGS/Focus; `SharesInvesVolum` would need its own surface first).
  - **Result**: fewer forked sources where BDI already answers, plus the composition reads nobody serves today — once the portal serves them.

- [ ] **The equities/derivatives trades families (tick-by-tick and after)** `[dados]`
  - **Status (1.0.0.19)**: 🔕 OPEN for tick-by-tick — the consolidated families cover the WebUI's reads, and `ConsolidatedTradesRVAfter` now has its per-paper consumer too (the 🏷️ Ticker page's 🌙 After Hours pane reading `?sub=after_hours:PETR4`); `TickByTickVariableIncome`/`TickByTickDerivatives` (negócio-a-negócio, D-0, 15-minute cadence) remain the portal's own high-frequency tier — its own storage round, a decision not a mystery.
  - **Where**: a future tick store (NOT the current trades.db — the per-tick volume is a different scale).
  - **What changes**: nothing yet, by design — the consolidated families cover the WebUI's reads; tick data is its own storage round.
  - **Result**: named, priced (a decision, not a mystery) — the roadmap's own rule.

- [ ] **The fixed-income + OTC + custody families** `[dados]`
  - **Status (1.0.0.9)**: 🔕 OPEN — the portal also carries: Renda fixa `Register`/`ConsolidatedRecords`/`Stock`/`DebenturesBusiness`/`Repodebenture`/`RepurchaseDealings`/`SaleOff`/`TDA`/`DIover`; COE `COEInventory`/`COERegistration`; Derivativos de balcão `EletronicTerm`/`FlexibleOptions`/`OTCInventoryCCP`/`OTCInventoryWCCP`/`OTCRegistrationCCP`/`OTCRegistrationWCCP`/`SwapFlex`; Clearing e depositária `Custody`/`FugibleCustody`/`DeadlineDepositSecurities`/`ProventionCreditVariable`; Resumo `DailyAverageDerivatives2`/`DerivativesMtM`/`DerivativesOperation2`/`AverageChart`/`DailyAverageStocks`/`ForwardMarket`/`IOPV`/`MarginScenarios`/`NegotiStrategi`/`StocksOperationSummary`; Maiores oscilações (the biggest highs/lows families); Indicadores e informativos (coffee lots + the exchange-rate history above).
  - **Where**: the repo's own scope decision — the fixed-income REGISTRY already landed (InstrumentRegistration, 1.0.0.8) and the instrument-family registry now NAMES the home (a futura aba Renda Fixa — the 269k rows are already synced, only the surface is future work); the rest is new-surface territory (the OTC tab…).
  - **What changes**: nothing until the user asks for a surface that needs one (the repo's own rule: no source without a consumer).
  - **Result**: the full menu, enumerated — every future "is there any available related to X?" answers from this list.

### The SGS OData family (BCB Comunicado Nº 46.468)

- [ ] **SGS OData cutover: retire the BCData fallback** `[dados]`
  - **Status (v2.2.2.3)**: 🔔 PARTIAL — the dual-transport hardening shipped (the Shipped so far line); the OBSERVATION WINDOW opened 15/12/2026 (the service's own go-live day): the day-one startup log already read "odata unavailable — falling back to legacy" for series 11 (the policy's fallback doing exactly its job — the first observation of the window). The cutover waits on the 15/01/2027 SOAP-sunset observation through; flip only on a month of proven OData.

  - **Where**: data_sources/bcb/sgs/fetcher.py (the transport policy).
  - **What changes**: once the OData service (live 15/12/2026) proves itself through the 15/01/2027 SOAP sunset, flip the auto default to OData-first permanently (drop the calendar gate) and eventually retire the legacy path the way brapi was retired.
  - **Shipped so far**: the v2.2.0.6 review hardening (openai F1–F7 + deepseek 1/3) — the calendar gate reads Brasília's date; the cache key carries the transport POLICY; an unknown OData shape is an ERROR; a chunk-level not-found is THIS CHUNK EMPTY; the splitter's off-by-one is fixed + pinned; search_remote shares the suspect classifier; the wrapper unwrap honors the alias vocabulary; the not-found phrase is BCB's own; the preflight verdicts are observations (both transports failing = FAIL) and the 15/01/2027 SOAP sunset no longer declares the BCData REST facade dead (it has NO announced sunset).
  - **Result**: one transport, one code path — with the dual-transport months as the safety net that got there.

- [ ] **OData catalog search in the UI** `[dados]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — the fetcher's search_remote is agent-side only.

  - **Where**: the 🔄 Sincronização view (a "buscar série BCB" input) or the 🛠️ Global macros family.
  - **What changes**: the fetcher's `search_remote` (@nome over the FULL BCB catalog — thousands of series, live 15/12/2026) is agent-side only today; a UI door would let the user discover + register series (the SERIES_CATALOG is a curated 12).
  - **Result**: "which series is the exchange-rate expectation? — add it" without a Python call.

- [ ] **SGS OData: the LONGER WINDOWS and what they still enable** (the v2.2.0.10 ask) `[dados]`
  - **Status (v2.2.1.15)**: 🔔 PARTIAL — see the item's own Shipped so far (the ~20y windows v2.2.0.10/0.11); full-history, more series, the Focus twin and meta-informação are open.

  - **Where**: webui/services/macro/macro.py (the subtab windows) + the Macro page.
  - **What changes** — the honest inventory of what the API can still add: (a) FULL-history since each series' inception (the 20y window is the fetcher's own cap, not the BCB's — PIB nominal starts 1990, salário mínimo 1994, USD/BRL ptax 1984); (b) MORE SERIES per family (the curated catalog carries 12; IBC-Br mensal, PNAD desemprego, Conta Nacional, dívida líquida do setor público, reservas internacionais are one catalog entry + one service row each once the UI door above picks their codes); (c) the Expectativas Focus OData twin (same paging, same wrapper) for indicators the Focus tab doesn't carry yet; (d) META-INFORMAÇÃO — the endpoint ships each series' own unit/last-value/periodicity, so the Indicadores Atuais UNIDADE column could read from the source.
  - **Shipped so far**: v2.2.0.10 — the subtabs' row caps went 10y → ~20y; v2.2.0.11 — the monthly tables follow the window (24 → 60 rows), every series subtab names the window its DB carries ("Janela SGS: dez/2006 → nov/2026 (≈20 anos)"), and sync_all logs a depth probe before fetching. NOTE: the resync only deepens when the sgs fetch succeeds — BCB blocks some networks outright (a datacenter IP gets 403), and the legacy transport's own 10y-per-request cap is chunked.
  - **Result**: the Macro page documents today's 20y window; the roadmap names the next doors the API opens.

- [ ] **The Macro "20 years" is a row cap, not a date window** (openai 1 — the v2.2.0.11 review) `[dados]`
  - **Status (v2.2.2.3)**: 🔔 PARTIAL — the DOCUMENTED route shipped (v2.2.2.3): `_DAYS`/`_MONTHS` are named OBSERVATION CAPS in the code (7305 daily rows ≈ 20y only for 7-days-a-week series; the SGS daily families are business-day ≈ 29y — a cap that never binds because the sync's own backfill fetches ~20y since 2006), and `_window_note`'s label derives its span from the SERVED SAMPLE's own first→last dates — the window named is the window served, never a rounded constant. The explicit date-boundary read stays open below.

  - **Where**: webui/services/macro/macro.py (`_DAYS = 7305`) + the window note.
  - **What changes**: the residual (unbuilt): an explicit date boundary (a true 20-calendar-year read) instead of the observation cap, and the sample-vs-DB bounds question stays moot while the sync's backfill window (~20y) is never deeper than the cap.
  - **Result**: the label and the data agree — the window named is the window served.

### The financials pipeline (the v2.2.1.4–1.8 perf line — the spinoff prep)
- [ ] **The packaging seed's wheel build + clean-environment inspect** (REVIEW-19's open line — lost in the 1.0.0.16 prune, re-registered) `[dados]`
  - **Status (1.0.0.19)**: 🔕 OPEN — re-added (the prune dropped the prose line, not the work).

  - **Where**: SPINOFF.md §14 (the packaging seed) — the wheel build step.
  - **What changes**: build the wheel from a CLEAN environment and inspect its contents (the packaged tree vs the repo tree — vendored assets, locales, themes all inside; no stray top-level), the same walk the zip round does but through the python packaging door.
  - **Result**: a pip-installable BraFin that carries everything the repo tree carries — verified from the outside, not assumed.

- [ ] **The residual wandering carteira flake** (the v2.2.0.5 forensics — narrowed again in v2.2.0.6/0.7) `[dados]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — narrowed through v2.2.0.7; the forked-process bisect is the next step.

  - **Where**: tests/webui (full-suite runs under TZ=America/Sao_Paulo; ~6% of runs after v2.2.0.5).
  - **What changes**: v2.2.0.5 killed three real classes (the (path, mtime) reload identity; the per-test singleton resets; the orphaned meta-backfill threads). v2.2.0.6 added the ROOT GUARD (a worker refuses the write-back when the root moved underneath). v2.2.0.7 killed mistral's fourth theory (the fetcher's module-level `_cache` now clears with the probe book). What remains: a ~6% wandering failure no instrument reproduces (35+ spied runs stay clean — the observation perturbs the timing). Next step: a forked-process bisect (pytest-forked per test) to catch the last writer without perturbing it.
  - **Result**: the suite green on every TZ run — the v2.1.15.9 determinism contract, extended to the singletons.

### Tests & CI

- [ ] **Browser-level tests for the panel interactions** (openai — the v2.2.0.12 review's test-quality note) `[dados]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — the static pins' honest limit (named by the item).

  - **Where**: tests/webui (the static-asset pins' honest limit).
  - **What changes**: the panel assertions pin strings and ids (that is how a wrong message target and a clear-vs-in-flight race passed). The behavioral checks (an invalid alert answering INSIDE the alerts section; 🧹 Limpar during an in-flight simulation leaving the results empty; a scope switch never painting another account's answer) are selenium-class tests the suite's httpx client cannot express. v2.2.0.13 fenced the races in code (generation counter + section invalidation); the browser-level pin is the open work.
  - **Result**: the panel's interaction contracts stay pinned when they regress, not just when they ship.

- [ ] **The recorded CI test run** (openai — both reviews) `[dados]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: the repo's CI (the commit-message test counts).
  - **What changes**: the "N passing tests, -W error under UTC and America/Sao_Paulo" claims are unverifiable from GitHub (no workflow-run records). A recorded CI job that runs `pytest tests/webui -W error` under both TZs and publishes the count makes every round's test claim independently auditable.
  - **Result**: the test count is a build artifact, not a commit-message assertion.

- [ ] **The Focus split panes' behavioral browser tests** (the v2.2.0.11 ask) `[dados]`
  - **Status (v2.2.1.15)**: 🔕 OPEN — unit-level pinned; the E2E walk is open.

  - **Where**: tests/webui/test_macro.py.
  - **What changes**: the split's source pins + payload behaviorals are in the topical home; the remaining asks (a saved-layout E2E across the migration, a backup-restore → assets-reopen E2E) are selenium-class tests the suite's httpx client cannot express.
  - **Result**: the grid-key migration + the section-refresh contract stay pinned at the unit level; the browser-level walk is the open work.

## [ux] — navigation, polish, accessibility, theming

### PageGrids (the KPI grids manager)




- [ ] **The L · 3 default vs the SAVED layouts** (the honest note) `[ux]`
  - **Status (v2.2.1.15)**: 📖 DOCUMENTED — the default is for new layouts; ♻️ Restaurar padrão owns the one-step path (no migration by design).

  - **Where**: PageGrids' defaults (ticker:{family}, carteira:usuarios, carteira:contas).
  - **What changes**: v2.2.0.12 changed the DEFAULT bucket to large (L · 3 cols); a user who already saved a layout keeps the saved widths by design — the ♻️ Restaurar padrão button (per view, in the manager) is the one-step path to the new default. No migration wipes a saved arrangement; the reset owns the default.
  - **Result**: documented behavior — the default is for new layouts; the reset is the door to it.

- [ ] **The drag's own pointer identity** (deepseek 6 — verified safe today) `[ux]`
  - **Status (v2.2.1.15)**: 📖 REGISTERED — verified safe today (the HTML5 DnD + gid fence); the note is for a future pointer-events migration.

  - **Where**: PageGrids' drag gesture (the ⠿ grip).
  - **What changes**: the drag rides HTML5 drag-and-drop (the BROWSER owns the gesture — a stray pointerup never commits it) and the gid fence already guards the preview/commit pair; the review's ask (a pointer identity like the resize's `pid`) would only matter if the drag moved to pointer events. Registered so a future pointer-events migration knows the fence it must carry.
  - **Result**: whichever engine the drag rides, only its OWN gesture commits.

### Theming & polish

- [ ] **Color-scheme expansion** `[ux]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: the Carteira ledger's transaction types (+ FIIs when you share your conventions).
  - **What changes**: the remaining spreadsheet color rules wired to the existing palette system.
  - **Result**: every transaction type wears the color your sheets use.

- [ ] **Keyboard shortcut SEQUENCES** `[ux]`
  - **Status (1.0.0.17)**: 🔔 PARTIAL — the shipped half is old ([WebUI 2.0]): `/` focuses the search box and Alt+1..9 switch the top tabs (00-bootstrap.js's own keydown handler); the [1.0.0.17] verification re-read it against the code.

  - **Where**: the whole app.
  - **What changes**: the remaining half is the two-key `g d`-style sequences (go-to-dashboard, go-to-carteira and the family) — a sequence registry the single-key handler does not carry today.
  - **Result**: the app answers the keyboard the way a daily tool should — including the two-key jumps.

- [ ] **i18n honesty pass** `[ux]`

  - **Where**: the whole WebUI (a one-time sweep).
  - **What changes**: externalize the JS modules' strings via `window.I18N` OR document pt-BR as the content language.
  - **Result**: the language contract is explicit — no mixed-language surprises.

### The 🎯 Meta feature, retried another way (the user's own call)

- [ ] **The target-allocation metas, redesigned fresh** `[ux]`
  - **Status (v2.2.1.15)**: 🔕 OPEN by design — retired at the user's call; a retry designs fresh.

  - **Where**: Carteira → 🥧 Alocação (the retired pane's home).
  - **What changes**: the v2.1.5→v2.1.15 target-allocation metas (% → R$ + side) were RETIRED at the user's call ("i actually didnt like this meta feature at all, we can retry to add in another way someother day") — the pane, the planner, the route and the write path are gone; the store still tolerates the dormant `alloc_targets` key so old books load unchanged. A future retry designs fresh (target prices per position drawer? a separate planner page?) — it does not resurrect the old model.
  - **Result**: whatever ships next carries its own design, not the removed one.

### Agent integration (the long-term ideas)

- [ ] **Task history** `[ux]`
  - **Status (v2.2.1.15)**: 🔕 OPEN.

  - **Where**: the Agent tab's side panel.
  - **What changes**: recent agent tasks with status + result preview.
  - **Result**: what the agent did while you were away.

---

## 🚫 Deferred / Out of Scope

- **Agent chat tab** — retired at the 1.0.0.0 cut: the agent gateway mount (/chat, /ws) does not exist in BraFin; the WebUI is the standalone product and the MCP server is the agent door. (The [1.0.0.17] verification moved it here from the open list — an item describing its own retirement as open work.)
- **User authentication / multi-user** — the WebUI is a local single-user tool; loopback-only binding is the guard.
- **Real-time price streaming** — daily COTAHIST + the LIVE chain on load; no websocket feed.
- **Custom chart builder / plugin system** — Chart.js with predefined configs is enough.
- **Offline PWA** — the Python server must run.
- **Persistent log file** — the system log is an in-memory tail by design.
- **The lone-comma EN-thousands read** — pt-BR semantics are the parser's documented contract ("1,234" is 1,234 on this app's sheets); multi-comma inputs already fail closed.

---

## Where the shipped history lives

Every round's shipped work — the review verdicts, the user asks,
the fixes and their pins — lives in [CHANGELOG.md](CHANGELOG.md)
and in each round's commit (`git log`); SPINOFF.md carries the
multi-round plan's own history. This file stays OPEN WORK ONLY:
what still can be picked up, one entry per idea.

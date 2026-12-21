<!--
docs/data_sources/DATA_SOURCES.md — [1.0.0.24] the data sources layer
index (the overview every domain doc's back-link has pointed at since
the spin-off — the file itself never came over from the agent repo; the
1.0.0.24 data_sources sweep creates it).
-->

# 🗃️ Data Sources — Índice

The data sources layer: `data_sources/` — one package per domain, each
with its own `catalog.py` (schema + paths + connect), `fetcher.py` /
`sync_engine.py` (the network doors), `query_engine.py` (the read
layer) and `status_reporter.py`. The ONE resolver chain
(`data_sources/_base/catalog.resolve_data_root()`: `.env
WEBUI_DATA_ROOT` > `DATABASE_ROOT` > `<repo>/database`) answers every
path; the skills layer (`skills/`, see [../skills/SKILLS.md](../skills/SKILLS.md))
analyzes what these sources sync.

| Domain | What | Sub-domains |
|---|---|---|
| [B3](B3.md) | The exchange itself — instruments catalogs, the prints, options/derivatives positions, lending, the market-size trio, indices, corporate actions, the official COTAHIST history | [API](b3/API.md) (CSV + BDI) · [DIVIDENDS](b3/DIVIDENDS.md) · [COTAHIST](b3/COTAHIST.md) · [COTAHIST_DERIVATIVES](b3/COTAHIST_DERIVATIVES.md) · [INDEX](b3/INDEX.md) |
| [BCB](BCB.md) | The central bank — the SGS time-series door + the Focus survey | [SGS](bcb/SGS.md) · [FOCUS](bcb/FOCUS.md) |
| [CVM](CVM.md) | The regulator — the financial statements family (DFP/ITR/FCA/FRE/IPE/CAD/VLMO/CGVN) + the ticker↔CNPJ bridge | [DFP](cvm/DFP.md) · [ITR](cvm/ITR.md) · [FCA](cvm/FCA.md) · [FRE](cvm/FRE.md) · [IPE](cvm/IPE.md) · [CAD](cvm/CAD.md) · [VLMO](cvm/VLMO.md) · [CGVN](cvm/CGVN.md) · [BRIDGE](cvm/BRIDGE.md) |
| [DDM](DDM.md) | The market-data mirrors — acoes, dividends agenda, fluxo, focus, inflation, juros, poupanca | [ações](ddm/acoes/API.md) · [dividends](ddm/dividends/API.md) · [fluxo](ddm/fluxo/API.md) · [focus](ddm/focus/API.md) · [inflation](ddm/inflation/API.md) · [juros](ddm/juros/API.md) · [poupança](ddm/poupanca/API.md) |

The shared infrastructure — the resolver chain, the connect/ensure
helpers, the base classes the DDM family rides — lives in
`data_sources/_base/` ([ARCHITECTURE](_base/ARCHITECTURE.md)).

## The sync surface

Every source registers on the WebUI's own 🔄 Sincronização page through
its own key (`skills/_freshness.py` keys the rows): the CSV family
(`b3-api-instruments` …), the born-BDI tables (`b3-api-lending` …
`b3-api-futures-catalog`), the CVM files (`dfp` · `itr` · `ipe` …),
the BCB pair (`sgs` · `focus`), the DDM mirrors (`ddm-fluxo` …) and
the B3 classics (`cotahist` · `b3-index` · `b3-isin` ·
`b3_dividends`). The B3 API family's routing rules (file-first ·
`bdi_preferred` · `bdi_only`) live in [B3.md](B3.md#sync-routing).

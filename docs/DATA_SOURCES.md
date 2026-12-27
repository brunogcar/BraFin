<!--
docs/DATA_SOURCES.md — [1.0.0.24] the data sources layer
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
path; the skills layer (`skills/`, see [../skills/SKILLS.md](skills/SKILLS.md))
analyzes what these sources sync.

| Domain | What | Sub-domains |
|---|---|---|
| [B3](data_sources/B3.md) | The exchange itself — instruments catalogs, the prints, options/derivatives positions, lending, the market-size trio, indices, corporate actions, the official COTAHIST history | [API](data_sources/b3/API.md) (CSV + BDI) · [BDI](data_sources/b3/BDI.md) (the portal family) · [DIVIDENDS](data_sources/b3/DIVIDENDS.md) · [COTAHIST](data_sources/b3/COTAHIST.md) · [COTAHIST_DERIVATIVES](data_sources/b3/COTAHIST_DERIVATIVES.md) · [INDEX](data_sources/b3/INDEX.md) |
| [BCB](data_sources/BCB.md) | The central bank — the SGS time-series door + the Focus survey | [SGS](data_sources/bcb/SGS.md) · [FOCUS](data_sources/bcb/FOCUS.md) |
| [CVM](data_sources/CVM.md) | The regulator — the financial statements family (DFP/ITR/FCA/FRE/IPE/CAD/VLMO/CGVN) + the ticker↔CNPJ bridge | [DFP](data_sources/cvm/DFP.md) · [ITR](data_sources/cvm/ITR.md) · [FCA](data_sources/cvm/FCA.md) · [FRE](data_sources/cvm/FRE.md) · [IPE](data_sources/cvm/IPE.md) · [CAD](data_sources/cvm/CAD.md) · [VLMO](data_sources/cvm/VLMO.md) · [CGVN](data_sources/cvm/CGVN.md) · [BRIDGE](data_sources/cvm/BRIDGE.md) |
| [DDM](data_sources/DDM.md) | The market-data mirrors — acoes, cambial, dividends agenda, fluxo, focus, inflation, juros, poupanca | [ações](data_sources/ddm/acoes/API.md) · [cambial](data_sources/ddm/cambial/API.md) · [dividends](data_sources/ddm/dividends/API.md) · [fluxo](data_sources/ddm/fluxo/API.md) · [focus](data_sources/ddm/focus/API.md) · [inflation](data_sources/ddm/inflation/API.md) · [juros](data_sources/ddm/juros/API.md) · [poupança](data_sources/ddm/poupanca/API.md) |
| [ANBIMA](data_sources/anbima/ANBIMA.md) | The association — the OFFICIAL ETTJ yield curves (the source DDM's curvas page republishes) | [ettj](data_sources/anbima/ettj/API.md) (curvas pref · ipca · implícita) |

The shared infrastructure — the resolver chain, the connect/ensure
helpers, the base classes the DDM family rides — lives in
`data_sources/_base/` ([ARCHITECTURE](data_sources/_base/ARCHITECTURE.md)).

## The sync surface

Every source registers on the WebUI's own 🔄 Sincronização page through
its own key (`skills/_freshness.py` keys the rows): the CSV family
(`b3-api-instruments` …), the born-BDI tables (`b3-api-lending` …
`b3-api-futures-catalog`), the CVM files (`dfp` · `itr` · `ipe` …),
the BCB pair (`sgs` · `focus`), the DDM mirrors (`ddm-fluxo` …), the
official ANBIMA curve (`anbima-ettj` — [1.0.0.42] the round's own
row, born 1.0.0.40) and the B3 classics (`cotahist` · `b3-index` ·
`b3-isin` · `b3_dividends`). The B3 API family's routing rules (file-first ·
`bdi_preferred` · `bdi_only`) live in [B3.md](data_sources/B3.md#sync-routing).

<!-- [1.0.0.26] the index moved from docs/data_sources/ to docs/ (the user's ask — the back-links' own ../DATA_SOURCES.md always pointed here); every link re-based, and the domain tables' sub-doc links fixed (they had shipped without their subdirectory prefixes). -->
<!-- [1.0.0.42] the docs-reorganization round: the ANBIMA row joins
     (the domain had shipped with its own flat doc — never on this
     index — and moved to data_sources/anbima/ this round), cambial
     joins the DDM row, and BDI.md links from the B3 row (the user's
     ask: "the docs for the other sources need to be updated since we
     added new sources to b3 with bdi … bdb and ddm"). -->

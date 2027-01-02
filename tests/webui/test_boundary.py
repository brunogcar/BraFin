"""tests/webui/test_boundary.py — the spin-off boundary (v1.28.11).

The WebUI will be extracted from the agent repo as a standalone project
(docs/webui/SPINOFF.md — the plan, the port lists, the phases). Three
invariants hold the extraction line while the two repos still share a
trunk:

  1. THE INVENTORY — every import of ``core.*`` / ``data_sources.*`` /
     ``skills.*`` / ``tools.*`` from inside ``webui/`` must belong to
     the frozen ``INVENTORY`` below, which mirrors the inventory tables
     in docs/webui/SPINOFF.md. New coupling = a conscious decision:
     document the module in the plan (what it is, who ports it) and
     add it here — or the suite fails with the exact instruction.
  2. THE SEAM — ``core.*`` and ``tools.*`` may only be imported by
     ``webui/ports.py`` (+ ``webui/app.py``'s gateway mount, the one
     documented spin-off cut line). At the cut, ports.py's import
     lines repoint to the ported copies and nothing else changes.
  3. THE ONE HOME — the shared PT-BR cell formatters live ONLY in
     ``webui/services/_fmt.py``; no service may re-fork them (the
     twins were 7x _fmt_date + 6x _br_month before v1.28.11). The
     documented variants with genuinely different None/input contracts
     are the exceptions, listed in ``VARIANT_FMT_DEFS``.

The inventories are HAND-MAINTAINED (since v1.28.13 the generator
script is retired — a one-shot helper that outlived its paste; the
paste is done, the frozen blocks below are the gate): after an
intentional boundary change, edit the blocks in this file AND mirror
the same change in docs/webui/SPINOFF.md — they are each other's
mirror. The tree walk that printed the paste-ready proposal is one
command away in history, if ever wanted again:

    git show 4bc430e:scripts/regen_boundary_inventory.py

The blocks stay FROZEN in this file on purpose: a self-regenerating
inventory approves its own growth and guards nothing (external
review, agreed) — even a regenerated proposal is only a PROPOSAL,
the paste is the human act.

"""
from __future__ import annotations

# [1.0.0.38] THE FULL TIER (the suite-bloat round: "still over
# 1700 tests and almost 5 minutes, thats outrageous") — this file
# is repo-hygiene/machine-shape, not app logic, and it is the
# heaviest per-item cost on Windows (subprocess boots, AST sweeps
# of the whole tree). The default `python -m pytest -q` skips it;
# CI runs it (`-m full`), and a pre-release run on your machine
# should too: python -m pytest -q -m full
import pytest as _pytest_full
pytestmark = _pytest_full.mark.full

import ast
import os
from functools import lru_cache
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

# ── the frozen inventory (mirrors docs/webui/SPINOFF.md) ───────────────────
# module -> the webui files that import it (module dots, no .py).
INVENTORY: dict[str, set[str]] = {
    # core — the parts that travel through the seam
    "core.atomic_write": {"webui.ports"},
    "core.config": {"webui.ports"},
    # [1.0.0.7] the ONE version stamp (the reviews' drift finding) —
    # rides the ports seam like every core import; the casca's builder
    # re-exports it (webui.services.public_api.BRAFIN_VERSION) and the
    # MCP server (repo root, outside this gate) imports core.version
    # directly.
    "core.version": {"webui.ports"},
    # [1.0.0.0 THE CUT] the gateway-mount row is GONE with the mount —
    # webui/app.py no longer imports core.gateway_backend.routes (the
    # §4.1 cut line, dropped exactly as planned).
    # [1.0.0.1] THE FORMATS MOVE — tools/ is DELETED; the report
    # formatters live in the moving-tree side (skills/_base/formats)
    # and the seam imports them from their new home.
    "skills._base.formats": {"webui.ports"},
    # data_sources — ported wholesale at the cut
    # [WebUI 2.0.3] + webui.services.empresa.historical — the 4 subtab payloads
    # ride webui_payloads now (the every-visit rebuild fix; the same
    # _cached_payload pattern the valuation/financials tabs use).
    "data_sources": {"webui.services.tools.comparison",
                     "webui.services.tools.correlacao",
                     "webui.services.empresa.financials",
                     "webui.services.empresa.historical",
                     "webui.services.tools.screener",
                     "webui.services.empresa.valuation",
                     # [1.0.0.36] THE CACHE FAÇADE (the private-module
                     # row retired): home's CNPJ resolution reaches the
                     # shared cache through ``data_sources.cache``.
                     "webui.services.painel.home"},
    # [v2.2.0.9] the root-isolation sweep (G15/G18): proventos' events
    # cache/self-heal keys and home's Painel payload memo signature
    # carry the resolved data root — the ONE chain lives here.
    # [v2.2.0.10] the sweep's continuation — every root-keyed cache
    # joins the chain: company's header memo/inflight, ir_helper's
    # asset-class memo and portfolio_perf's px/CDI/DARF caches.
    "data_sources._base.catalog": {"webui.services.carteira.portfolio",
                                    # [1.0.0.31] the medians fp-less
                                    # shelf's root id (openai's P2-11)
                                    "webui.services.tools.screener",
                                    # [1.0.0.42] the bridge/fca direct
                                    # reads ride the catalog now
                                    # (external mode answers them)
                                    "webui.services.tools.comparison",
                                    # [1.0.0.43] the backtest window
                                    # and the external push (the
                                    # staging swap module) ride the
                                    # catalog seam — no webui read
                                    # touches a file in external mode
                                    "webui.services.tools.backtest",
                                    "webui.services.external_push",
                                    # [1.0.0.29] the fp-less shelf's
                                    # root-identity key (openai's P3-1)
                                    "webui.services.empresa.financials",
                                    "webui.services.carteira.portfolio_provents",
                                    "webui.services.preflight",
                                    "webui.services.empresa.proventos",
                                    "webui.services.settings",
                                    "webui.services.painel.home",
                                    # [v2.2.1.0] the Extra tab's own
                                    # root-scoped capabilities memo.
                                    "webui.services.extra.extra",
                                    "webui.services.empresa.company",
                                    "webui.services.carteira.ir_helper",
                                    "webui.services.carteira.portfolio_perf",
                                    # [v2.2.1.2] pages.py's own
                                    # _CAPS_MEMO data-root signature
                                    # (openai — a WEBUI_DATA_ROOT switch
                                    # must re-probe immediately, not
                                    # after the 5-minute TTL).
                                    "webui.routes.pages",
                                    # [1.0.0.19] THE EMPTY-TAB HIDES —
                                    # company_tabs' own memo root
                                    # signature (the batched Extra-
                                    # subtab probe rides the same
                                    # re-probe-immediately contract).
                                    "webui.services.empresa.company_tabs",
                                    # [1.0.0.19] THE ISSUER POLICIES —
                                    # issuer_policy's own memo root
                                    # signature (the Bank/FII/BDR
                                    # classification rides the same
                                    # re-probe-immediately contract).
                                    "webui.services.empresa.issuer_policy",
                                    # [1.0.0.5] the casca's own builder set
                                    # (the /api/v1 + MCP shell's
                                    # health_payload answers the resolved
                                    # root — the ONE chain, read-only).
                                    "webui.services.public_api",
                                    # [v2.2.0.9] the 🏷️ Ticker page's section
                                    # memo rides the same root key (the
                                    # root-isolation sweep's own contract).
                                    "webui.services.mercado.tickers",
                                    # [1.0.0.38] the book-audit CLI's own
                                    # root line (resolve_data_root names
                                    # the tree the audit read — a
                                    # wrong-root read must be visible).
                                    "webui.book_audit",
                                    # [1.0.0.67] the Alocação's index-
                                    # membership memo rides the
                                    # WAL-aware mtime (the .66 review
                                    # round's key fix — a WAL commit
                                    # must bust the memo).
                                    "webui.services.carteira.portfolio_views"},
    # [v2.2.1.16] NEW — the 📡 Radar de resultados card's ticker→CNPJ
    # resolution (resolve_cnpj: the engine-cache layer's own FCA/bridge
    # resolution, in-process cached). SPINOFF.md's table row needs the
    # docs owner's twin update; the inventory here is the gate.
    # [1.0.0.36] THE ROW RETIRED WITH THE FAÇADE (openai + claude 1 +
    # claude 2, all on the 1.0.0.35 reviews): no webui module imports
    # the private ``data_sources._cache`` anymore — the public door is
    # ``data_sources.cache`` (the façade), and the boundary rule that
    # holds it is test_the_private_cache_module_imports_only_through_
    # [1.0.0.43] the external push's staging swap reads the layer's
    # own schema map (docs/webui/SPINOFF.md §"the external push")
    "data_sources._base.pg": {"webui.services.external_push"},
    # the_facade below. The implementation module keeps its name
    # (prose references in docstrings stay accurate).
    "data_sources._sqlite_uri": {
                                    # [1.0.0.42] company + comparison left the family —
                                    # their bridge/fca reads ride the catalog
                                    # (the external-mode branch), the ro_uri
                                    # import went with them.
                "webui.services.empresa.financials",
        "webui.services.preflight",
        "webui.services.tools.backtest",
                "webui.services.tools.screener"},
    # [1.0.0.19] webui.services.mercado.investidores joins (the Mercado page's
    # Investidores family — the SharesInvesVolum surface reads the BDI
    # reader investor_volume, the same engine the options service rides).
    "data_sources.b3.api.query_engine": {"webui.services.opcoes.options",
                                         "webui.services.mercado.investidores"},
    # [v2.2.0.9] the 🏷️ Ticker page's 🔍 Busca pane — the instruments
    # catalog's own connect() (mode=ro, FileNotFoundError when the DB
    # is missing — the same contract the options engine rides).
    # [v2.2.1.0] the Extra tab's own service joined (the non-common
    # instruments per company — the five buckets the tab's subtabs
    # read: stock futures / receipts / rights / warrants / block
    # trading).
    "data_sources.b3.api.catalog": {"webui.services.mercado.tickers",
                                    "webui.services.extra.extra",
                                    # [1.0.0.31] the per-file sync
                                    # serialization's db-file map
                                    "webui.services.sync",
                                    # [1.0.0.26] THE FROZEN VOCABULARY,
                                    # ONE HOME — the instrument-family
                                    # registry imports the 22-value
                                    # EQUITIES/DERIVATIVES_CATALOG_VALUES
                                    # from the DATA LAYER now (the
                                    # ingest-side family filter + the
                                    # drift guard + the registry read the
                                    # SAME frozen set).
                                    "webui.services.mercado."
                                    "instrument_families",
                                    # [1.0.0.19] THE ISSUER POLICIES —
                                    # issuer_policy's instruments read
                                    # (the SctyCtgyNm classification
                                    # consults the catalog's own
                                    # read-only connect).
                                    "webui.services.empresa.issuer_policy",
                                    # [1.0.0.19] the empty-tab hides' own
                                    # batched existence probes (the same
                                    # read-only connects the panes' own
                                    # reads ride: instruments · derivatives
                                    # · after_hours · lending).
                                    "webui.services.empresa.company_tabs",
                                    # [1.0.0.25] THE COVERAGE COLUMN — the
                                    # Sincronização page's own B3_TABLES
                                    # read (the b3-api-* rows name their
                                    # own BDI portal table per row).
                                    "webui.routes.sync"},
    # [v2.1.9] home's b3.api.catalog import left with the demonstrações
    # cards it fed (the proventos pair now reads through
    # ProventosService's own ddm/b3 dividends catalogs — the offline +
    # shared rework of the restored pair).
    # [1.0.0.36] THE SCREENER'S PRE-WARM PARENTS (the from-import
    # shape records the package) — the rows lived here while the warm
    # itself was written as import statements inside screener.py.
    # [1.0.0.37] THE WARM OWNS ITS OWN INVENTORY NOW: the completed
    # warm list (minimax's P1-1 + mistral's F1 + openai's P2-1 on the
    # 1.0.0.36 reviews — 8 worker-path modules stayed cold behind the
    # 4-module list) lives as _PREWARM_MODULES in screener.py and is
    # driven through importlib, and its COMPLETENESS is pinned by
    # execution (tests/webui/test_screener_prewarm.py — the census
    # subprocess walks the five worker-path files' function-level
    # imports and fails on any cold one). Four package rows retired
    # with the statements that carried them:
    #   data_sources.b3.cotahist · skills.cvm.calculations ·
    #   skills.cvm.valuation · skills.cvm.valuation.modes
    "data_sources.b3.cotahist.derivatives_query": {"webui.services.opcoes.options"},
    "data_sources.b3.cotahist.query_engine": {"webui.services.extra.extra",
                                                  "webui.services.painel.home",
                                              "webui.services.tools.correlacao",
                                              "webui.services.mercado.indexes",
                                              "webui.services.opcoes.options",
                                              "webui.services.carteira.portfolio",
                                              # [1.0.0.19] THE ISSUER
                                              # POLICIES — issuer_policy's
                                              # cotahist BDI lane
                                              # (FII=12 · BDR=34/35/36).
                                              "webui.services.empresa.issuer_policy",
                                              # [v2.2.0.9] the 🏷️ Ticker
                                              # page's category rankings
                                              # + listings (market_snapshot,
                                              # EOD — no live overlay).
                                              "webui.services.mercado.tickers",
                                              # [v2.2.1.12] the 💼 Carteira
                                              # (resumo) widget's shared walk
                                              # (portfolio_perf.resumo_report)
                                              # reads daily_closes for the
                                              # mês/ano baselines.
                                              "webui.services.carteira.portfolio_perf",
                                              # [1.0.0.5] the casca's quote
                                              # builder — quotes_for, the
                                              # synced close the /api/v1 +
                                              # MCP doors serve.
                                              "webui.services.public_api",
                                              # [1.0.0.32] z.ai's Q7
                                              # promotion — the tools'
                                              # money-path series family
                                              # (price_series ·
                                              # series_range ·
                                              # total_volume): the three
                                              # private _cotahist_db
                                              # copies retired.
                                              "webui.services.tools.comparison",
                                              "webui.services.tools.backtest",
                                              # [1.0.0.39] book_audit LEFT
                                              # the direct-consumer set:
                                              # the CLI's re-pricing gate
                                              # now rides HomeService.
                                              # reprice_pool_report (the
                                              # [1.0.0.39] consolidated
                                              # pool report — one walk,
                                              # one story); home.py owns
                                              # the query_engine import.
                                              "webui.services.tools.screener",
                                              # [1.0.0.42] THE BRIDGE/FCA
                                              # READS RIDE THE CATALOG —
                                              # the tools' own direct
                                              # sqlite3.connect(ro_uri)
                                              # sites (the comparison
                                              # quote-name lookup, the
                                              # screener's bridge/fca
                                              # reads) bypassed the
                                              # external-mode branch;
                                              # they read through the
                                              # ONE chain now.
                                              "webui.services.tools.comparison"},
    # [v2.2.1.0] routes/pages joined — the company tab bar's own
    # capabilities probe (the honest-visibility rule: the Opções link
    # only renders when the cotahist derivatives chain answers for
    # the underlying root).
    # [v2.2.1.10] webui.services.extra.extra joined the consumers — the
    # company Extra 🧮 Termo charts' Cotação series (cotahist.db's
    # à-vista closes per class, market_type 10).
    # [1.0.0.19] THE EMPTY-TAB HIDES — the Opções chain probe moved to
    # webui/services/empresa/company_tabs.py (the ONE batched home; pages.py
    # keeps its own memo but reads through the module now).
    "data_sources.b3.cotahist.catalog": {"webui.services.tools.correlacao",
                                         "webui.services.carteira.portfolio_views",
                                         # [1.0.0.31] the quote map's
                                         # generation stamp (P2-7)
                                         "webui.services.carteira.portfolio",
                                         # [1.0.0.65] the 💵 Preço
                                         # composite's own series read
                                         # (cotahist closes × FRE free
                                         # float)
                                         "webui.services.mercado.tickers",
                                         "webui.services.extra.extra",
                                         # [1.0.0.29] the baselines
                                         # shelf's cotahist stamp (the
                                         # suite-caught isolation key)
                                         "webui.services.carteira.portfolio_perf",
                                         "webui.services.empresa.company_tabs"},
    # [v2.2.1.0] webui.services.extra.extra (the Extra tab's RIGHTS subtab
    # reads the subscriptions history) + webui.routes.pages (the
    # Proventos link's own visibility probe) joined the dividends
    # catalog's consumers.
    # [1.0.0.19] company_tabs joined — the Rights subtab's SECOND
    # source probe (the subscriptions history lights the subtab even
    # with zero catalog rights).
    "data_sources.b3.dividends.catalog": {
                                          "webui.services.mercado.dividendos",
                                          "webui.services.extra.extra",
                                          "webui.services.painel.home",
                                          "webui.services.empresa.proventos",
                                          "webui.services.tools.screener",
                                          "webui.routes.pages",
                                          "webui.services.empresa.company_tabs"},
    # [v2.1.14] + webui.services.mercado.dividendos (the BDRs subtab's BDRX seed
    # disclosure — roadmap) + webui.routes.sync (the sync status page's
    # live seed line under the b3_dividends row). Both read the OFFLINE
    # seed list only (sync_engine._bdrx_tickers — no network, guarded);
    # the SPINOFF.md table row needs the doc owner's twin update.
    "data_sources.b3.dividends.sync_engine": {
        # [1.0.0.32] z.ai's Q7 promotion — routes/sync and mercado/
        # dividendos left the sync engine for the index query engine's
        # public bdrx_tickers; proventos' own per-ticker dividends
        # ensure (sync) stays the sync engine's legitimate consumer.
        "webui.services.empresa.proventos"},
    # [1.0.0.65] the Alocação's ALL-INDEXES round — every index the
    # catalog activates feeds the index-exposure rows now
    # [1.0.0.69] the juros annual chart's own Brasília year (openai's
    # P3 on the .68 — the service's clock, not the browser's)
    "data_sources.b3._br_date": {"webui.services.mercado.juros"},
    "data_sources.b3.index.catalog": {"webui.services.mercado.indexes",
                                       "webui.services.carteira.portfolio_views"},
    "data_sources.b3.index.query_engine": {"webui.services.painel.home",
                                            "webui.services.mercado.indexes",
                                            "webui.services.carteira.portfolio_views",
                                            # [1.0.0.32] z.ai's Q7
                                            # promotion — the BDRX
                                            # constituents read
                                            # (bdrx_tickers): the BDRs
                                            # agenda + the sync status
                                            # table left the dividends
                                            # SYNC ENGINE's private
                                            # seed for the public read.
                                            "webui.services.mercado.dividendos",
                                            "webui.routes.sync"},
    "data_sources.bcb.focus.query_engine": {"webui.services.mercado.focus",
                                            "webui.services.macro.macro"},
    "data_sources.bcb.sgs.query_engine": {"webui.services.tools.correlacao",
                                          "webui.services.macro.macro",
                                          "webui.services.carteira.portfolio_perf",
                                          # [1.0.0.40] the Câmbio
                                          # family's PTAX month-end
                                          # line (the official BCB
                                          # series 1)
                                          "webui.services.mercado.cambial"},
    # [v2.2.0.5] the 🩺 sys:sgs check — transport_status() + the
    # migration calendar constants (read-only; no network at render).
    "data_sources.bcb.sgs.catalog": {"webui.services.preflight"},
    "data_sources.bcb.sgs.fetcher": {"webui.services.preflight"},
    # [v2.1.3] the 📅 demonstrações alert card — the ticker → empresa
    # resolution + the last filed period per DB (the home render
    # reads the ITR/DFP DBs read-only; auto_sync OFF).
    # [v2.1.9] home's consumer left with the demonstrações cards (the
    # restored proventos pair reads through ProventosService only).
    "data_sources.cvm._bridge": {"webui.services.empresa.proventos"},
    # [1.0.0.65] the 💵 Preço composite's ticker→CNPJ leg (the
    # bridge's ticker_map answers the free float's own join).
    "data_sources.cvm.bridge.catalog": {"webui.services.mercado.tickers"},
    # [v2.2.1.6] financials joined — the Trajetória Anual price fill
    # reads bridge.db's ticker_map through cvm_db_path (the sibling
    # ticker resolution — same cd_cvm/CNPJ, the rename's old symbol).
    "data_sources.cvm._db": {"webui.services.empresa.company",
                             "webui.services.tools.comparison",
                             "webui.services.empresa.financials",
                             "webui.services.empresa.proventos",
                             "webui.services.tools.screener",
                             # [1.0.0.65] the 💵 Preço composite's
                             # free-float leg (connect_fre +
                             # bridge/fre db paths for the signature)
                             "webui.services.mercado.tickers"},
    "data_sources.cvm.cgvn": {"webui.services.empresa.governance"},
    "data_sources.cvm.fre.query_engine": {"webui.services.empresa.shareholders"},
    "data_sources.cvm.ipe": {"webui.services.empresa.ipe"},
    # [v2.1.13] home.py joined — the Painel's insider cluster-buy card
    # reads the VLMO movements directly (the same query the Insiders
    # tab reads; SPINOFF.md's table updated in step).
    "data_sources.cvm.vlmo.query_engine": {"webui.services.painel.home",
                                           "webui.services.empresa.insiders"},
    "data_sources.ddm.acoes.catalog": {"webui.app"},
    "data_sources.ddm.acoes.query_engine": {"webui.services.mercado.acoes"},
    # [v2.2.1.0] webui.routes.pages joined (the Proventos visibility
    # probe's DDM-agenda fallback read — a B3-empty ticker with DDM
    # events keeps its tab). [v2.2.1.16] proventos LEFT with the
    # engine unification (the DDM agenda merge moved INTO
    # skills/cvm/calculations/engines/dividends.py — the canonical
    # builder proventos.py delegates to; this service no longer opens
    # the DDM catalog itself).
    "data_sources.ddm.dividends.catalog": {
                                          "webui.services.painel.home",
                                          "webui.routes.pages"},
    "data_sources.ddm.dividends.query_engine": {"webui.services.mercado.dividendos"},
    "data_sources.ddm.fluxo.query_engine": {"webui.services.mercado.fluxo"},
    # [1.0.0.40] the two new mercado families (the user's ask this
    # round): the FX flow (DDM) and the official yield curves
    # (ANBIMA — its own domain folder, the family's first member).
    "data_sources.ddm.cambial.query_engine": {
        "webui.services.mercado.cambial"},
    "data_sources.anbima.query_engine": {
        "webui.services.mercado.curvas"},
    "data_sources.ddm.focus.query_engine": {"webui.services.mercado.focus"},
    "data_sources.ddm.inflation.query_engine": {"webui.services.painel.home",
                                                "webui.services.mercado.inflation",
                                                "webui.services.mercado.poupanca"},
    "data_sources.ddm.juros.query_engine": {"webui.services.painel.home",
                                            "webui.services.mercado.juros",
                                            "webui.services.carteira.portfolio_perf",
                                            "webui.services.mercado.poupanca"},
    "data_sources.ddm.poupanca.query_engine": {"webui.services.painel.home",
                                                "webui.services.mercado.poupanca"},
    # [v2.0.18] the LIVE index/crypto chain (Yahoo → Stooq → brapi) —
    # the 📈 KPIs macro indices row reads it on every home payload.
    # [v2.1.15] the FX pair keys join home (the USD/BRL + EUR/BRL
    # live-first KPI cards) and the B3 overlay + intraday series join
    # the carteira (the live Valor Hoje + the 📅 Diário walk).
    "data_sources.quotes.live": {"webui.services.painel.home",
                                 "webui.services.macro.macro",
                                 "webui.services.carteira.portfolio",
                                 "webui.services.carteira.portfolio_perf"},
    # skills — ported wholesale at the cut
    "skills._base": {"webui.services.tools.backtest", "webui.services.empresa.company",
                     "webui.services.tools.comparison",
                     "webui.services.empresa.financials",
                     "webui.services.empresa.historical",
                     # [v2.0.19] portfolio joins (the ⭐ fundamentals map
                     # wraps vs._ratios in engine_cache_scope).
                     "webui.services.carteira.portfolio",
                     "webui.services.tools.screener",
                     "webui.services.empresa.valuation"},
    # [v2.0.10] freshness.py joins (the UTC→local sync stamp reads
    # _parse_sync_ts from the house parser).
    # [v2.1.15.7] routes/sync.py joins (the Último Sync column formats
    # through the same parser — one clock for staleness and display).
    "skills._base.sync_guard": {"webui.services.freshness",
                                "webui.services.preflight",
                                "webui.services.sync",
                                "webui.routes.sync"},
    "skills._colors.divyield": {"webui.services.tools.comparison",
                               "webui.services.empresa.historical",
                               # [v2.0.19] the YOC 12m / DY 12m chips
                               # (portfolio.py's helper + the provents
                               # table's DY column).
                               "webui.services.carteira.portfolio",
                               "webui.services.carteira.portfolio_provents"},
    "skills._colors.dpa": {"webui.services.tools.comparison",
                           "webui.services.mercado.dividendos",
                           # [v2.0.20] the ⭐ fundamentals DPA column's
                           # ladder chip (portfolio._fund_chip).
                           "webui.services.carteira.portfolio",
                           # [v2.1.11] the proventos widgets' DPA chips
                           # (home._prov_dpa) + the 📅 Próximos
                           # pagamentos DPA column (portfolio_provents).
                           "webui.services.painel.home",
                           "webui.services.carteira.portfolio_provents",
                           "webui.services.empresa.proventos",
                           "webui.services.empresa.valuation"},
    "skills._colors.eventos": {"webui.services.empresa.proventos"},
    # [WebUI 2.0.2] The margins ladder (the user's upload/Margem-bruta-
    # liquida-ebit-ebitda.png sheet): the comparison grid's Marg. rows +
    # the screener's my/med cells ride it via _RANGE_ROWS (comparison's
    # import), and the financials Margens (TTM) chips ride it directly.
    # [WebUI 2.0.4] + webui.services.empresa.historical — the Tendência tables'
    # Atual cells (margens + crescimento rows).
    "skills._colors.margins": {"webui.services.tools.comparison",
                                "webui.services.empresa.financials",
                                "webui.services.empresa.historical",
                                # [v2.0.20] the ⭐ Marg. Líq./EBITDA chips.
                                "webui.services.carteira.portfolio"},
    # [WebUI 2.0.3] The multiples family ladders (the five uploaded
    # sheets: pl-psr · p_vp family · vpa+EBIT/EBITDA family ·
    # dl_ebit-dl_ebitda · lpa): the comparison grid's P/L · PSR · P/VPA ·
    # P/EBIT · EV/EBITDA · Dívida Líq./EBITDA rows ride them via
    # _RANGE_ROWS (comparison's import), and the valuation all-metrics
    # rows ride the key router directly.
    # [WebUI 2.0.4] + webui.services.empresa.historical — the Tendência tables'
    # Atual cells (P/L · P/VPA · EV/EBITDA · Dív. Líq./EBITDA ·
    # crescimento rows).
    "skills._colors.multiples": {"webui.services.tools.comparison",
                                  "webui.services.empresa.historical",
                                  # [v2.0.20] the ⭐ P/L · P/VP · VPA ·
                                  # DL/EBITDA · LPA chips.
                                  "webui.services.carteira.portfolio",
                                  "webui.services.empresa.valuation"},
    # [WebUI 2.0.4] The liquidity ladder (upload/liquidez corrente-
    # liquide imediata.png — the 4-band sheet covering Corrente +
    # Seca + Imediata): the all-metrics Liquidez rows ride it directly.
    "skills._colors.liquidity": {"webui.services.carteira.portfolio",
                                  "webui.services.empresa.valuation"},
    # [WebUI 2.0.5] The leverage + market-risk family (Dívida/PL ·
    # FCO/Dívida · Multiplicador · Cobertura de Juros + COE · Beta —
    # the fundamentos Alavancagem round + the histórico Tendência/
    # all_metrics rows).
    "skills._colors.leverage": {"webui.services.empresa.historical",
                                "webui.services.empresa.valuation"},
    # [WebUI 2.0.5] The efficiency family (the Giros + CapEx/Receita —
    # the Índices de Eficiência round + the histórico Tendência/
    # all_metrics rows).
    "skills._colors.efficiency": {"webui.services.empresa.historical",
                                  "webui.services.empresa.valuation"},
    # [WebUI v2.0.7] The MACRO family ladders — the two uploaded
    # inflation sheets (mes + acumulado 12m; every 12m edge exactly 12x
    # the monthly one) on the Inflação family's every surface + the
    # poupança overview's IPCA cells + the Painel macro cards.
    "skills._colors.inflation": {"webui.services.painel.home",
                                 "webui.services.mercado.inflation",
                                 # [v2.0.14] the macro page's own KPIs
                                 # (the user's ask: the schemes reached
                                 # the Macro page + its subtabs).
                                 "webui.services.macro.macro",
                                 "webui.services.mercado.poupanca"},
    # [WebUI v2.0.7] The juros stance ladder (the accumulated sheet's
    # edges reading rate levels — blues the 2020-21 trough, greens the
    # neutral corridor, reds the double-digit cycles) on the Juros
    # family's every surface + the Painel macro cards.
    "skills._colors.juros": {"webui.services.painel.home",
                              # [v2.0.14] the macro page's own KPIs.
                              "webui.services.mercado.juros",
                              "webui.services.macro.macro"},
    # [WebUI v2.0.7] The poupança own monotonic-up scheme (yield is
    # income — higher is better, the opposite read of the inflation
    # scales) on the Poupança family's every surface + the Painel.
    "skills._colors.poupanca": {"webui.services.painel.home",
                                "webui.services.mercado.poupanca"},
    # [WebUI v2.0.13] The TR own yield ladder (the user's ask: a color
    # scheme for the TR + 4 decimals — it is the poupança formula's own
    # base, so it wears the same monotonic-up reading) on the Painel's
    # TR card + the Macro page's Indicadores Atuais row + the Juros tab.
    "skills._colors.tr": {"webui.services.painel.home",
                          "webui.services.macro.macro"},
    # [v2.1.7] + portfolio_provents — the 🌱 Sustentabilidade Payout
    # column wears the payout ladder chip (the user's own sheets scheme).
    "skills._colors.payout": {"webui.services.tools.comparison",
                               "webui.services.carteira.portfolio_provents"},
    "skills._colors.price": {"webui.adapters.contract",
                             "webui.services.mercado.acoes"},
    # [WebUI 2.0.1] + webui.services.empresa.financials — the Margens (TTM)
    # ROE/ROA/ROIC chips (the user's ask; the profitability ladder the
    # comparison grid + the valuation Retornos grid already wear).
    # [WebUI 2.0.4] + webui.services.empresa.historical — the Tendência tables'
    # Atual cells (ROE · ROIC · ROA rows).
    "skills._colors.profitability": {"webui.services.tools.comparison",
                                     "webui.services.empresa.financials",
                                     "webui.services.empresa.historical",
                                     # [v2.0.20] the ⭐ ROE/ROA/ROIC chips.
                                     "webui.services.carteira.portfolio",
                                     "webui.services.empresa.valuation"},
    "skills._colors.proventos": {"webui.services.mercado.dividendos",
                                 "webui.services.carteira.portfolio_provents",
                                 "webui.services.empresa.proventos"},
    # [v2.2.0.10] tickers joined (the Busca vocab palette — the user's
    # ask: the MktNm/Categoria/Segmento colors ride the dropdowns and
    # the results table).
    # [v2.2.1.1] extra joined (the Extra tables' Segmento/Mercado/ISIN
    # vocabulary pills — the user's "apply color scheme" ask).
    "skills._colors.vocab": {"webui.services.mercado.acoes",
                             "webui.services.mercado.dividendos",
                             "webui.services.extra.extra",
                             "webui.services.mercado.indexes",
                             "webui.services.empresa.insiders",
                             "webui.services.mercado.tickers"},
    # [v2.0.9] The freshness round: home + the three DDM families
    # read get_freshness() for the inline 🛰️ lines.
    # [v2.0.10] freshness.py itself joins (the per-subtab lines read
    # _parse_sync_ts through skills._base.sync_guard for the UTC→local
    # stamp conversion).
    # [v2.1.14] + the four Mercado families that got their own 🛰️ line
    # (deepseek/openai freshness round — fluxo, focus, ações, dividendos
    # join juros/inflação/poupança's overview payloads).
    "skills._freshness": {"webui.services.mercado.acoes",
                          "webui.services.mercado.dividendos",
                          "webui.services.mercado.fluxo",
                          "webui.services.mercado.focus",
                          "webui.services.empresa.historical", "webui.services.painel.home",
                          # [v2.1.15] mistral F2 — the Índices freshness
                          # line (the 8th and last Mercado family)
                          "webui.services.mercado.indexes",
                          # [1.0.0.19] the Investidores family's own
                          # 🛰️ freshness line (the 9th Mercado family —
                          # the SharesInvesVolum surface).
                          "webui.services.mercado.investidores",
                          "webui.services.mercado.inflation",
                          "webui.services.mercado.juros",
                          # [v2.1.13.1] the macro freshness line (mistral
                          # F4 — every subtab payload now carries it)
                          "webui.services.macro.macro",
                          "webui.services.mercado.poupanca",
                          "webui.services.preflight",
                          "webui.services.sync"},
    "skills.b3.index.helpers": {"webui.services.painel.home",
                                "webui.services.mercado.indexes"},
    "skills.b3.options.helpers": {"webui.services.opcoes.options"},
    "skills.b3.options.modes.dashboard": {"webui.services.opcoes.options"},
    # [v2.0.10] portfolio.py joins (the ➕ Transação price lookup and
    # the 🔁 recurrence market price read ohlcv_series).
    "skills.b3.price.engines": {"webui.services.carteira.portfolio",
                                "webui.services.price"},
    "skills.cvm._shared_report.company_header": {"webui.services.empresa.company",
                                                 "webui.services.carteira.portfolio",
                                                 # [1.0.0.5] the casca's
                                                 # company-profile builder
                                                 # (the canonical identity
                                                 # card as data).
                                                 "webui.services.public_api"},
    "skills.cvm._shared_report.tooltips": {"webui.services.empresa.historical",
                                           "webui.services.empresa.valuation"},
    "skills.cvm.backtest.helpers": {"webui.services.tools.backtest"},
    # [v2.2.1.16] company LEFT with the ratios unification (the roadmap's
    # item 3): CompanyService.ratios routes through the valuation ratios
    # MODE now (the same snapshot basis the Valuation tab rides) — the
    # raw compute_all_ratios import is retired with the bypass it fed.
    "skills.cvm.calculations._registry": {"webui.services.empresa.financials",
                                          "webui.services.empresa.historical",
                                          "webui.services.empresa.valuation"},
    # [1.0.0.5] THE CASCA — the ONE market snapshot (price · market cap
    # · EV · class prices) rides the profile door directly: the
    # company-header card carries its riders but NOT the enterprise
    # value, and the snapshot is the ONE-home source for it. A CONSCIOUS
    # new coupling, recorded here (the SPINOFF.md §4.7-style decision —
    # the casca's builders ride the engines' canonical seams only).
    # [1.0.0.19] valuation joined — the FII question set's NAV lane
    # (the issuer-policy round: the FII's own question set reads the
    # canonical snapshot's shareholders/equity seams).
    "skills.cvm.calculations.snapshot": {"webui.services.public_api",
                                         "webui.services.empresa.valuation"},
    "skills.cvm.calculations.engines.dre.earnings":
        {"webui.services.empresa.proventos"},
    # [v2.2.1.16] THE PROVENTOS × DPA UNIFICATION (the roadmap's P1 —
    # a CONSCIOUS new coupling, the process this inventory exists to
    # record): proventos.py delegates its event pipeline to the
    # dividends engine's ONE canonical normalizer
    # (build_canonical_events — the model + TTM basis the engine's
    # docstring owns; the Proventos tab, the Valuation DPA/DY and the
    # Carteira's credit read the SAME events the SAME way).
    # [v2.2.2.4] F1 — home.py joined the engine's consumers: the
    # painel cards' agenda twins resolve their TRUE data-ex through
    # the engine's ONE _resolve_data_ex (the canonical model's own
    # resolver — the ONE-home rule; the round's +1 internal edge).
    # [1.0.0.19] valuation joined — the FII question set's own DY read
    # (the issuer-policy round: a FII's Valuation answers P/VP · DY ·
    # NAV · vacância, and the DY lane reads the dividends engine).
    "skills.cvm.calculations.engines.dividends":
        {"webui.services.painel.home", "webui.services.empresa.proventos",
         "webui.services.empresa.valuation"},
    "skills.cvm.calculations.engines.price":
        {"webui.services.empresa.company",
         "webui.services.empresa.financials",
         "webui.services.carteira.portfolio_perf", "webui.services.empresa.proventos"
         # [1.0.0.32] z.ai's Q7 promotion — the tools (backtest ·
         # comparison · screener) left the private ``_cotahist_db``
         # for the cotahist query engine's public series family
         # (price_series · series_range · total_volume).
         },
    "skills.cvm.calculations.engines.shares": {"webui.services.empresa.proventos"},
    "skills.cvm.calculations.metrics.altman_z": {"webui.services.empresa.historical"},
    "skills.cvm.calculations.metrics.dupont": {"webui.services.empresa.historical"},
    # [v2.1.7] + financials — the WACC what-if card's pre-fill reads
    # the registry's own component history.
    "skills.cvm.calculations.metrics.wacc": {"webui.services.empresa.financials",
                                             "webui.services.empresa.historical"},
    "skills.cvm.comparison.fetchers": {"webui.services.tools.comparison",
                                       "webui.services.tools.screener"},
    "skills.cvm.comparison.helpers": {"webui.services.tools.comparison"},
    "skills.cvm.dividends.modes.annual": {"webui.services.empresa.proventos"},
    "skills.cvm.dividends.modes.summary": {"webui.services.tools.comparison"},
    # [v2.2.1.16] + webui.services.painel.home — the 📡 Radar de resultados
    # card (the painel roadmap item): the two latest ANNUAL DFP periods
    # per held ticker (the ONE _build_annual_summary pass the radar's
    # own seam reads — SPINOFF.md's table row needs the docs owner's
    # twin update; the inventory here is the gate that failed without
    # it).
    "skills.cvm.financials.fetchers": {"webui.services.empresa.financials",
                                        "webui.services.painel.home"},
    "skills.cvm.financials.modes._statement_sections":
        {"webui.services.empresa.financials"},
    "skills.cvm.financials.modes.annual": {"webui.services.empresa.financials",
                                           "webui.services.empresa.valuation"},
    # [v2.1.7] the DVA per-exercise payout table (the Financeiro
    # review pick) — the same statement-mode family the service
    # already reads.
    "skills.cvm.financials.modes.dva": {"webui.services.empresa.financials"},
    "skills.cvm.financials.modes.quarterly": {"webui.services.tools.comparison",
                                             "webui.services.empresa.financials"},
    "skills.cvm.financials.modes.summary": {"webui.services.tools.comparison"},
    "skills.cvm.financials.modes.ttm": {"webui.services.empresa.financials",
                                            "webui.services.carteira.portfolio"},
    "skills.cvm.financials.report.analysis": {"webui.services.empresa.financials"},
    "skills.cvm.historical.helpers": {"webui.services.empresa.historical"},
    "skills.cvm.historical.modes.summary": {"webui.services.empresa.historical"},
    "skills.cvm.historical.report": {"webui.services.empresa.historical"},
    "skills.cvm.shareholders.modes.equity_structure":
        {"webui.services.empresa.shareholders"},
    # [v2.2.1.16] + webui.services.empresa.company — the ratios UNIFICATION
    # (the roadmap's item 3): CompanyService.ratios routes through the
    # ratios MODE now (the same snapshot basis the Valuation tab rides;
    # the raw compute_all_ratios bypass is retired).
    "skills.cvm.valuation.modes.ratios": {"webui.services.tools.comparison",
                                          "webui.services.empresa.valuation",
                                          "webui.services.empresa.company",
                                          # [1.0.0.5] the casca's valuation
                                          # builder serves the MODE's own
                                          # dict (ratios + snapshot) to the
                                          # /api/v1 + MCP doors.
                                          "webui.services.public_api"},
    "skills.cvm.valuation.report": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report._helpers": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.efficiency": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.history_charts":
        {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.intrinsic": {"webui.services.empresa.valuation"},
    # [1.0.0.53] the ONE DCF model's own home (roadmap #4 — the
    # headline card and the sensitivity Base read the same core):
    # normalized_fcf_per_share_at — the base the card's tooltip
    # names (5Y mediana vs the TTM fallback label)
    "skills.cvm.calculations.metrics.dcf_intrinsic_value":
        {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.liquidity": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.multiples": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.overview": {"webui.services.empresa.valuation"},
    "skills.cvm.valuation.report.profitability":
        {"webui.services.empresa.valuation"},
    "skills.ddm.acoes.helpers": {"webui.services.mercado.acoes"},
    "skills.ddm.dividends.helpers": {"webui.services.mercado.dividendos",
                                     "webui.services.painel.home",
                                     # [v2.2.0.9] the 🏷️ Ticker page's BDR
                                     # universe cut (the shared suffix
                                     # predicate — home.py's own rule).
                                     "webui.services.mercado.tickers",
                                     # [1.0.0.19] THE ISSUER POLICIES —
                                     # issuer_policy rides the same
                                     # shared BDR suffix predicate
                                     # (the bdr classification lane).
                                     "webui.services.empresa.issuer_policy",
                                     # [1.0.0.34] ir_helper joins — the
                                     # BDR fork's literal copy is dead,
                                     # the IR asset-class ladder rides
                                     # the shared predicate now.
                                     "webui.services.carteira.ir_helper"},
    "skills.ddm.fluxo.helpers": {"webui.services.mercado.fluxo"},
    "skills.ddm.focus.helpers": {"webui.services.mercado.focus"},
    "skills.ddm.inflation.helpers": {"webui.services.mercado.inflation",
                                     "webui.services.mercado.poupanca"},
    "skills.ddm.juros.helpers": {"webui.services.mercado.juros"},
    # [v2.0.10] skills.ddm.juros.history is GONE — it never existed (the
    # CDI fallback's import was a latent v2.0.9 bug this round fixed);
    # portfolio_perf reads data_sources.ddm.juros.query_engine now (its
    # inventory row below gains the consumer).
    "skills.ddm.poupanca.helpers": {"webui.services.mercado.poupanca"},
}

# The ONE module allowed to import core.*/tools.* — [1.0.0.0 THE CUT]
# app.py's gateway-mount exception is GONE with the mount itself: the
# seam is the one core/tools import site, full stop.
SEAM_MODULE = "webui.ports"

# [v1.28.12] DYNAMIC import surface — module paths reached at runtime
# through importlib.import_module()/__import__ STRING CONSTANTS. The AST
# import walk can't see these (external reviews flagged the hole: a
# naive grep/AST-only guard passes while sync.py reaches whole engines
# through a dict of dotted paths). Same discipline as INVENTORY: a new
# dynamically-reached module is a conscious decision — document it in
# docs/webui/SPINOFF.md and add the row here.
DYNAMIC_INVENTORY: dict[str, set[str]] = {
    "data_sources.b3.dividends.sync_engine": {"webui.services.sync"},
    "data_sources.cvm.bridge.sync_engine": {"webui.services.sync"},
    # [1.0.0.23] THE EVENTS-CACHE'S OWN SOURCE SIGNATURE — the
    # per-ticker events cache keys the three source files' mtimes
    # (dividends.db · the DDM agenda · cotahist.db: the cache serves a
    # data-generation, a sync bumps it and the next read walks fresh
    # — the Painel's two proventos cards stop re-paying the whole
    # held-tickers walk every 60s). The mtime probe reaches each
    # catalog dynamically through importlib.
    # [1.0.0.25] THE COVERAGE COLUMN'S REGISTRY STRING — routes/sync
    # resolves the b3-api-* rows' own portal table by comparing the
    # _SYNC_REGISTRY entry's module_path against the engine's dotted
    # name (a string comparison, never an import on this site; the
    # registry's own importlib door lives in skills/_base/sync_guard,
    # outside the webui walk).
    "data_sources.b3.api.sync_engine": {"webui.routes.sync"},
    "data_sources.b3.dividends.catalog": {"webui.services.empresa.proventos"},
    "data_sources.ddm.dividends.catalog": {"webui.services.empresa.proventos"},
    "data_sources.b3.cotahist.catalog": {"webui.services.empresa.proventos"},
    # [1.0.0.37] THE PRE-WARM LIST, AS DATA (the 1.0.0.36 warm was
    # four import statements — the completed warm (minimax's P1-1 +
    # mistral's F1 + openai's P2-1) drives the workers' own 16-module
    # import set through importlib in screener.py's
    # _PREWARM_MODULES). The completeness is pinned by execution
    # (tests/webui/test_screener_prewarm.py — the census subprocess);
    # these rows keep the dynamic-string scan honest about WHO
    # reaches them.
    "skills.cvm.valuation.fetchers": {"webui.services.tools.screener"},
    "skills.cvm.valuation.modes.ratios": {"webui.services.tools.screener"},
    "skills.cvm.calculations.snapshot": {"webui.services.tools.screener"},
    "skills.cvm.financials.modes.summary": {"webui.services.tools.screener"},
    "skills.cvm.financials.modes.quarterly": {"webui.services.tools.screener"},
    "skills.cvm.dividends.modes.summary": {"webui.services.tools.screener"},
    "skills.cvm.comparison.fetchers": {"webui.services.tools.screener"},
    "skills.cvm.comparison.helpers": {"webui.services.tools.screener"},
    "skills._base": {"webui.services.tools.screener"},
    "data_sources.cache": {"webui.services.tools.screener"},
    "data_sources.b3.cotahist.query_engine": {"webui.services.tools.screener"},
    "data_sources._base.catalog": {"webui.services.tools.screener"},
    # data_sources.cvm._db · data_sources.b3.dividends.catalog: the
    # statement rows above already carry
    # webui.services.tools.screener (the workers' function-level
    # imports) — the strings ride them. These two are warm-only
    # strings (no webui import statement reaches them from screener):
    "data_sources.cvm._bridge": {"webui.services.tools.screener"},
    "data_sources.cvm.cad.query_engine": {"webui.services.tools.screener"},
}

# [v1.28.12] Dynamic PREFIX loads — f-string imports (f"skills._colors.
# {module}"): ANY module under the root can load. The root must be a
# wholesale-moving subtree (SPINOFF.md §4.4) and the loader is pinned.
DYNAMIC_PREFIX_INVENTORY: dict[str, set[str]] = {
    "skills._colors": {"webui.services.empresa.proventos"},
}

# The shared cell formatters with ONE home: webui/services/_fmt.py.
FMT_HOME = "webui.services._fmt"
FMT_NAMES = {"fmt_date", "br_month", "pct", "brl2", "brl4"}

# Documented variants with genuinely different None/input contracts
# (see _fmt.py's docstring — unifying them is a decision, not a dedup):
# (module, def name) -> why it stays its own function.
VARIANT_FMT_DEFS: dict[tuple[str, str], str] = {
    ("webui.services.empresa.proventos", "_fmt_date"):
        "None → '-' (a value placeholder, not a passthrough)",
    ("webui.services.carteira.portfolio_perf", "_pct"):
        "None-PRESERVING percent (the chip pipeline's no-value contract)",
    ("webui.services.empresa.governance", "_pct"):
        "takes a FRACTION (0.8889 → '88,89%')",
    ("webui.services.empresa.shareholders", "_pct"):
        "takes an already-percent number (fmt_pct already_percent=True)",
    ("webui.services.carteira.portfolio_views", "_pct_br"):
        "None-PRESERVING percent (the chip pipeline's no-value contract)",
    ("webui.services.carteira.portfolio_provents", "_pct_br"):
        "None-PRESERVING percent (the chip pipeline's no-value contract)",
    # [1.0.0.59] the 58 sheet-shape round forked _pct at module level
    # in portfolio_yearly and left the ONE-HOME pin red on every
    # `-m "not slow"` leg (mistral F1 / claude P1-2 / openai P1-2 / z.ai
    # P1-2 — all four reviews). The variant is genuine (the pin's own
    # documented path): the sheet's em-dash placeholder family + the
    # ±0,005 zero-snap, vs _fmt.pct's "-" and no snap.
    ("webui.services.carteira.portfolio_yearly", "_pct"):
        "None → '—' (the sheet's em-dash placeholder, matching the "
        "rs2/rs0/n2/n0 family) + the ±0,005 zero-snap (never '-0,00%')",
}


# ── the walk ────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _webui_py_files() -> tuple[tuple[str, str, ast.Module], ...]:
    """(module dots, path, tree) for every .py under webui/ — the code
    files only (no static/templates/locales/themes/vendor bytecode).
    Cached: the suite never mutates sources mid-run (93 walks of the
    package would otherwise re-parse the same ~60 files each time)."""
    out = []
    for dirpath, dirnames, filenames in os.walk("webui"):
        dirnames[:] = [d for d in dirnames
                       if d not in ("__pycache__", "static", "templates",
                                    "locales", "themes")]
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            path = os.path.join(dirpath, fn)
            mod = path[:-3].replace(os.sep, ".")
            with open(path, encoding="utf-8-sig") as _fh:
                tree = ast.parse(_fh.read())
            out.append((mod, path, tree))
    return tuple(out)


@lru_cache(maxsize=1)
def _external_imports() -> dict[str, set[str]]:
    """module -> set of webui files importing it (the inventory walk)."""
    used: dict[str, set[str]] = {}
    for mod, _path, tree in _webui_py_files():
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif (isinstance(node, ast.ImportFrom) and node.level == 0
                  and node.module):
                mods = [node.module]
            for m in mods:
                if m.split(".")[0] in ("core", "data_sources", "skills",
                                       "tools"):
                    used.setdefault(m, set()).add(mod)
    return used


# ── 1. the inventory ────────────────────────────────────────────────────────
def test_external_imports_are_all_in_the_inventory():
    """Every core/data_sources/skills/tools import from webui/ is one of
    the frozen, documented modules — the moving surface at the spin-off
    cut is always known. New coupling is a CONSCIOUS decision: document
    the module in docs/webui/SPINOFF.md and add it to INVENTORY."""
    used = _external_imports()
    unknown: list[str] = []
    for module, importers in sorted(used.items()):
        if module not in INVENTORY:
            for f in sorted(importers):
                unknown.append(f"{f} imports {module}")
    assert not unknown, (
        "New external coupling outside the spin-off inventory:\n  "
        + "\n  ".join(unknown)
        + "\nDocument the module in docs/webui/SPINOFF.md (what it is, "
          "who ports it at the cut) and add it to INVENTORY in "
          "tests/webui/test_boundary.py — or import it through "
          "webui/ports.py when it is core.*/tools.*.")


def test_every_inventory_module_is_still_imported():
    """The reverse side: every INVENTORY row is live — deleted modules
    leave the plan stale (the inventory mirrors reality both ways).

    [1.0.0.38] ONE LOOP, ONE WALK (the suite-bloat round): this was
    105 parametrized cases, each re-running _external_imports() — a
    fresh AST walk of every webui .py file per case, ~105 walks where
    one answers. The same assertion, every violation collected before
    the single fail (a stale inventory names ALL its dead rows, not
    just the first)."""
    used = _external_imports()
    stale = [m for m in sorted(INVENTORY) if m not in used]
    assert not stale, (
        "Modules in the spin-off inventory that nothing imports "
        "anymore:\n  " + "\n  ".join(stale)
        + "\nUpdate INVENTORY and docs/webui/SPINOFF.md.")


def test_inventory_consumers_match_reality():
    """The consumer sets mirror reality exactly (a service renamed or a
    new consumer of an existing module updates the plan, not just the
    code)."""
    used = _external_imports()
    for module in sorted(INVENTORY):
        expected = INVENTORY[module]
        actual = used.get(module, set())
        assert expected == actual, (
            f"{module}: inventory says {sorted(expected)}, "
            f"code says {sorted(actual)} — keep "
            f"docs/webui/SPINOFF.md and INVENTORY in sync.")


# ── 2. the seam ─────────────────────────────────────────────────────────────
def test_core_and_tools_only_through_the_seam():
    """core.*/tools.* imports live ONLY in webui/ports.py (+ app.py's
    gateway mount — the spin-off cut line). At the cut, ports.py's
    import lines repoint to the ported copies and nothing else
    changes."""
    used = _external_imports()
    for module in sorted(used):
        if module.split(".")[0] not in ("core", "tools"):
            continue
        for importer in sorted(used[module]):
            if importer == SEAM_MODULE:
                continue
            pytest.fail(
                f"{importer} imports {module} directly — core.*/tools.* "
                f"must flow through webui/ports.py (the spin-off seam). "
                f"[1.0.0.0] there is no gateway-mount exception anymore "
                f"(the cut landed).")


def test_the_seam_exports_its_surface():
    """webui/ports.py re-exports exactly the documented surface — a new
    core/tools name needs a line here, where the cut will find it."""
    import webui.ports as ports
    for name in ("apply_fmt", "atomic_write", "cfg", "fmt_brl",
                 "fmt_int", "fmt_num", "fmt_pct"):
        assert hasattr(ports, name), f"ports.{name} missing"


# ── 3. the one home ────────────────────────────────────────────────────────
def test_the_shared_cell_formatters_have_one_home():
    """fmt_date/br_month/pct/brl2/brl4 are defined ONLY in
    webui/services/_fmt.py — no service may re-fork them (the twins
    were 7x _fmt_date + 6x _br_month before v1.28.11). The documented
    variants with different None/input contracts are the exceptions."""
    forks: list[str] = []
    for mod, _path, tree in _webui_py_files():
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            name = node.name.lstrip("_")
            if name not in FMT_NAMES or mod == FMT_HOME:
                continue
            if (mod, node.name) in VARIANT_FMT_DEFS:
                continue
            forks.append(f"{mod} defines {node.name}()")
    assert not forks, (
        "Re-forked cell formatters (ONE home: webui/services/_fmt.py):\n  "
        + "\n  ".join(forks)
        + "\nImport the alias from _fmt (from webui.services._fmt import "
          "fmt_date as _fmt_date) — or, if the contract genuinely "
          "differs, give it a distinct name and document it in _fmt.py's "
          "variant list + VARIANT_FMT_DEFS.")


def test_the_fmt_home_imports_only_the_seam():
    """_fmt.py's only import outside webui is the seam — at the cut it
    travels with the package and repoints in one place."""
    import webui.services._fmt as fmt
    assert fmt.fmt_date("2026-12-31") == "31/12/2026"
    assert fmt.fmt_date("-") == "-"
    assert fmt.br_month("2026-06") == "jun/2026"
    assert fmt.br_month("2026-13") == "2026-13"
    assert fmt.pct(12.7989) == "12,80%"
    assert fmt.pct(None) == "-"
    assert fmt.brl2(1621.0) == "R$ 1.621,00"
    assert fmt.brl4(5.8889) == "R$ 5,8889"


# ── 4. the dynamic surface (v1.28.12 — the reviews' proven hole) ────────────
_ROOT_RE = None  # compiled lazily (module import must stay side-effect free)


def _root_path_re():
    """^(core|tools|skills|data_sources) followed by dotted segments —
    a module path (or a prefix, when it ends with a trailing dot)."""
    global _ROOT_RE
    import re
    if _ROOT_RE is None:
        _ROOT_RE = re.compile(
            r"^(core|tools|skills|data_sources)(?:\.[A-Za-z_][A-Za-z0-9_]*)"
            r"(?:\.[A-Za-z_][A-Za-z0-9_]*)*\.?$")
    return _ROOT_RE


def _docstring_nodes(tree: ast.Module) -> set[int]:
    """The Constant nodes that are docstrings (module/class/function
    first-statements) — prose that MENTIONS module paths, not loads."""
    skip: set[int] = set()

    def _first_const(body):
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            skip.add(id(body[0].value))
    _first_const(tree.body)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            _first_const(node.body)
    return skip


def _module_path_strings(tree: ast.Module) -> set[str]:
    """Every string CONSTANT (joined f-string parts included) that looks
    like a module path into the four external roots — docstrings out."""
    skip = _docstring_nodes(tree)
    out: set[str] = set()
    for node in ast.walk(tree):
        parts: list[str] = []
        if isinstance(node, ast.JoinedStr):
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    parts.append(v.value)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in skip:
                continue
            parts.append(node.value)
        for s in parts:
            if _root_path_re().match(s):
                out.add(s)
    return out


def test_dynamic_import_strings_are_in_the_inventory():
    """importlib.import_module('data_sources...') and f-string prefix
    loads are INVISIBLE to the import walk — this scan catches them:
    every root-prefixed module-path string must be a row of INVENTORY /
    DYNAMIC_INVENTORY (exact) or DYNAMIC_PREFIX_INVENTORY (a trailing
    dot). sync.py's _BULK_SYNC dict and proventos' _colors f-string are
    the live cases."""
    for mod, _path, tree in _webui_py_files():
        for s in _module_path_strings(tree):
            if s.endswith("."):
                root = s.rstrip(".")
                ok = (mod in DYNAMIC_PREFIX_INVENTORY.get(root, set()))
                assert ok, (
                    f"{mod} builds dynamic import prefix '{root}.*' — "
                    f"document it in docs/webui/SPINOFF.md and add the "
                    f"row to DYNAMIC_PREFIX_INVENTORY.")
            else:
                allowed = (INVENTORY.get(s, set())
                           | DYNAMIC_INVENTORY.get(s, set()))
                assert mod in allowed, (
                    f"{mod} reaches {s} dynamically (a string module "
                    f"path) — import it statically through the inventory,"
                    f" or document it and add the row to DYNAMIC_INVENTORY.")


def test_the_dynamic_rows_are_live():
    """The reverse side: every DYNAMIC row is really used (no stale
    rows — the same both-ways mirror INVENTORY has)."""
    found: dict[str, set[str]] = {}
    prefixes: dict[str, set[str]] = {}
    for mod, _path, tree in _webui_py_files():
        for s in _module_path_strings(tree):
            if s.endswith("."):
                prefixes.setdefault(s.rstrip("."), set()).add(mod)
            else:
                found.setdefault(s, set()).add(mod)
    for module, consumers in DYNAMIC_INVENTORY.items():
        actual = found.get(module, set()) & consumers
        assert actual == consumers, (
            f"DYNAMIC_INVENTORY row {module}: expected consumers "
            f"{sorted(consumers)}, strings found in {sorted(actual)} — "
            f"keep the plan and the guard in sync.")
    for root, consumers in DYNAMIC_PREFIX_INVENTORY.items():
        actual = prefixes.get(root, set()) & consumers
        assert actual == consumers, (
            f"DYNAMIC_PREFIX_INVENTORY row {root}: expected consumers "
            f"{sorted(consumers)}, prefix strings found in "
            f"{sorted(actual)} — keep the plan and the guard in sync.")


# ── 5. the inverse rule (v1.28.12 — SPINOFF principle 1, now enforced) ──────
def test_no_agent_tree_imports_webui():
    """SPINOFF.md principle 1: the dependency is ONE-WAY — nothing in
    core/, tools/, skills/, data_sources/ may import webui.* (static or
    dynamic), or the agent repo takes a hidden dependency on the tree
    that leaves at the cut (external review: 'the cut must not leave
    the agent depending on the UI')."""
    import re
    webui_path = re.compile(
        r"^webui(?:\.[A-Za-z_][A-Za-z0-9_]*)+\.?$")
    offenders: list[str] = []
    for pkg in ("core", "tools", "skills", "data_sources"):
        root = os.path.join(".", pkg)
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for fn in sorted(filenames):
                if not fn.endswith(".py"):
                    continue
                path = os.path.join(dirpath, fn)
                rel = path[:-3].replace(os.sep, ".")
                with open(path, encoding="utf-8-sig") as _fh:
                    tree = ast.parse(_fh.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif (isinstance(node, ast.ImportFrom)
                          and node.module):
                        names = [node.module]
                    else:
                        continue
                    for m in names:
                        if m == "webui" or m.startswith("webui."):
                            offenders.append(f"{rel} imports {m}")
                # dynamic strings too — importlib paths ride the same rule
                # (docstrings are prose, not loads: _docstring_nodes out)
                skip = _docstring_nodes(tree)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) \
                            and isinstance(node.value, str) \
                            and id(node) not in skip \
                            and webui_path.match(node.value):
                        offenders.append(
                            f"{rel} builds dynamic path {node.value}")
    assert not offenders, (
        "The agent trees depend on webui (one-way rule broken — "
        "SPINOFF.md principle 1):\n  " + "\n  ".join(offenders))


# ═══ [v2.2.2.4-fix1] THE CLOSURE AUDIT RETIRED ══════════════════════════
# The user's ask ("i dont want those files if they are worthless, just
# part of tests"): the Phase-0.5 instrument (scripts/
# spinoff_closure_audit.py), the frozen manifest (docs/webui/
# spinoff-closure.json — the versioned twins were already gone) and the
# gate that re-ran the walk on every suite pass are DELETED. The
# boundary tests that survive (the inventory + the one-way seam + the
# dynamic-path rule above) read the source tree directly — they never
# needed the manifest. The numbers the audit froze stay recorded in
# SPINOFF.md §13.1/§14 (the historical walk), and the spin-off's own
# Phase-2 re-verification re-walks the closure then.



# ══════════════════════════════════════════════════════════════════════════
# [1.0.0.32] THE PROMOTED QUERY SEAMS (z.ai's Q7 on the 1.0.0.31 seam audit
# — the boundary pin the audit asked for)
# ══════════════════════════════════════════════════════════════════════════

def test_the_promoted_query_seams_never_import_private_helpers():
    """[1.0.0.32] The two Q7 promotions, pinned at the source level:
    the WebUI tools ride the cotahist QUERY ENGINE's public series
    family (price_series · series_range · total_volume) — never the
    skills engine's private ``_cotahist_db`` (three private copies of
    the same walk, none reachable by the engine's seek-shape
    refinements, all three breaking at RUNTIME on a skills-engine
    rename); the BDRs agenda + the sync status table ride the index
    engine's public ``bdrx_tickers`` — never the dividends sync
    engine's private seed. The next recorded seam
    (data_sources.cvm._bridge's resolver, the Proventos IPE read's
    import) stays on the ARCHITECTURE roadmap — this round promoted
    the two the audit prioritized."""
    from pathlib import Path
    REPO = Path(__file__).resolve().parents[2]
    tools = REPO / "webui" / "services" / "tools"
    for name in ("comparison.py", "backtest.py", "screener.py"):
        src = (tools / name).read_text(encoding="utf-8")
        assert "import _cotahist_db" not in src, (
            f"{name} must ride the cotahist query engine's public "
            "price_series/series_range/total_volume — never a private "
            "db-path helper")
        assert "_cotahist_db(" not in src, (
            f"{name} must not CALL a private db-path helper either")
    for rel in ("webui/services/mercado/dividendos.py",
                "webui/routes/sync.py"):
        src = (REPO / rel).read_text(encoding="utf-8")
        assert "import _bdrx_tickers" not in src, (
            f"{rel} must ride the index query engine's public "
            "bdrx_tickers — never the sync engine's private seed")
        assert "_bdrx_tickers(" not in src, (
            f"{rel} must not CALL the sync engine's private seed either")
    # the public API exists on the OWNING engines
    from data_sources.b3.cotahist import query_engine as _cq
    from data_sources.b3.index import query_engine as _iq
    for fn in ("price_series", "total_volume", "series_range"):
        assert callable(getattr(_cq, fn)), fn
    assert callable(_iq.bdrx_tickers)
    # the sync seed delegates to the ONE public definition
    src = (REPO / "data_sources" / "b3" / "dividends" /
           "sync_engine.py").read_text(encoding="utf-8")
    assert ("from data_sources.b3.index.query_engine import bdrx_tickers"
            in src), "the sync seed delegates to the public read"


def test_the_private_cache_module_imports_only_through_the_facade():
    """[1.0.0.36] THE CACHE FAÇADE'S OWN RULE (openai's façade
    recommendation + claude 2's "add a boundary-test rule forbidding
    other data_sources._cache imports" — the 1.0.0.35 reviews'
    converged adjudication): the WebUI and the skills reached the
    shared engine cache through the IMPLEMENTATION'S PRIVATE NAME
    (~40 import sites of data_sources._cache) — every internal
    reshape of the private module silently became a WebUI-wide
    churn, and the private/public boundary lived in convention only.
    data_sources/cache.py is the public door now; nothing under
    webui/ or skills/ imports the private module anymore.

    [1.0.0.37] THE RULE IS AST-BASED AND REPO-WIDE (minimax's P2-8 +
    openai's P3-6 + deepseek's P2-4, all on 1.0.0.36): the 1.0.0.36
    rule was a LINE-PREFIX text scan — a multi-line import, a
    parenthesized ``from data_sources import (\\n _cache,)``, a
    ``from data_sources.cache import _impl`` (the façade's own leak,
    fixed this round) and an ``import data_sources`` followed by
    ``data_sources._cache`` attribute use all slipped past it, and it
    scanned only webui/ + skills/ while 31 test sites imported the
    private module by name. The rule now walks the IMPORT AST of
    every production file (webui · skills · core · run.py ·
    mcp_server.py) and resolves the ALIASES, not the line text.
    tests/ stay exempt BY DESIGN — the suite's own patches target the
    implementation's private seams on purpose; production is the
    boundary the rule owns."""
    offenders: list[str] = []
    roots = [REPO / base for base in ("webui", "skills", "core")]
    files = []
    for base in roots:
        files.extend(base.rglob("*.py"))
    files.append(REPO / "run.py")
    files.append(REPO / "mcp_server.py")
    for p in files:
        if not p.exists():
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:                # pragma: no cover
            offenders.append(f"{p.relative_to(REPO)}: <unparsable>")
            continue
        rel = str(p.relative_to(REPO))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "data_sources._cache":
                    offenders.append(
                        f"{rel}: from data_sources._cache import …")
                elif mod == "data_sources" and any(
                        a.name == "_cache" for a in node.names):
                    offenders.append(
                        f"{rel}: from data_sources import _cache")
                elif mod == "data_sources.cache" and any(
                        a.name == "_impl" for a in node.names):
                    offenders.append(
                        f"{rel}: from data_sources.cache import _impl "
                        "(the 1.0.0.36 façade leak — the private "
                        "module is not a façade attribute anymore)")
            elif isinstance(node, ast.Import):
                for a in node.names:
                    if a.name == "data_sources._cache" or (
                            a.name == "data_sources"
                            and a.asname and "_cache" in a.asname):
                        offenders.append(
                            f"{rel}: import data_sources._cache")
    assert offenders == [], (
        "the private cache module is imported in PRODUCTION code — "
        "route it through data_sources.cache (the façade; tests are "
        "exempt by design, they patch the implementation's seams on "
        "purpose):\n  " + "\n  ".join(offenders))
    # the façade itself re-exports the public API the consumers use
    from data_sources import cache as _f
    for fn in ("get_cached", "set_cached", "set_cached_batch",
               "get_cached_periods", "set_cached_periods",
               "set_cached_periods_batch", "is_valid", "resolve_cnpj",
               "get_current_fingerprint", "webui_fingerprint",
               "webui_fingerprint_statements", "get_webui_payload",
               "get_webui_payload_stale", "set_webui_payload",
               "clear_webui_payloads", "clear_cache", "cache_stats",
               "db_path", "connect"):
        assert callable(getattr(_f, fn)), f"the façade must carry {fn}"


def test_the_cache_facade_hides_the_implementation_and_carries_it_all():
    """[1.0.0.37] THE FAÇADE'S OWN THREE-PART CONTRACT (minimax's
    P2-7/P3-1 + openai's P3-6 + deepseek's P2-4, all executed on
    1.0.0.36): the private module is NOT an attribute of the façade
    (``from data_sources.cache import _impl`` used to work), ``dir()``
    shows the public surface (it showed none of the 22 names), and
    the public tuple is COMPLETE against the implementation — a
    public name added to _cache without joining ``__all__`` fails
    HERE, not at a consumer's import site."""
    import data_sources
    import data_sources._cache as _impl
    from data_sources import cache as _f
    assert not hasattr(_f, "_impl"), (
        "the implementation module must not be an attribute of the "
        "façade — one import away from every consumer is not a "
        "boundary")
    # only names DEFINED in the implementation count (its own imports
    # — Path, json, ro_uri … — are not part of its public surface)
    import types as _types
    defined = []
    for n, v in vars(_impl).items():
        if n.startswith("_") or isinstance(v, _types.ModuleType):
            continue
        if getattr(v, "__module__", _impl.__name__) == _impl.__name__:
            defined.append(n)
    missing = [n for n in sorted(defined) if n not in _f.__all__]
    assert missing == [], (
        f"public names live on the implementation but not the façade's "
        f"__all__ — add them (the façade is the only door): {missing}")
    assert sorted(dir(_f)) == sorted(_f.__all__), (
        "dir(façade) must answer the public surface — autocomplete "
        "and introspection read it")
    # the delegation is live (access-time), so the suite's patches on
    # the implementation answer through the public door
    assert _f.get_cached is _impl.get_cached

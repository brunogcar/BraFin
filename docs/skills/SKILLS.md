<!--
docs/skills/SKILLS.md — [1.0.0.24] o índice da camada de skills.

Portado do brunogcar/agent (commit 7581b5f8, o estado pré-trim de onde o
BraFin foi spinado) em [1.0.0.24]: a pasta docs/skills/ do agent repo
documentava as MESMAS skills que o BraFin herdou (o pacote `skills/` na
raiz), e o spin-off levou o código sem a documentação — este índice, com
as páginas de cada skill ao lado, fecha essa lacuna. Os docs aqui são o
complemento da camada de FONTES (docs/data_sources/): data_sources/
documento COMO cada fonte sincroniza; docs/skills/ documenta COMO cada
skill ANALISA (os modos, o payload kpis+tabs, os consumers da WebUI).
Ajustes do port [1.0.0.24]: caminhos marcados `agent-repo:` referem-se a arquivos do repo de origem que NÃO existem no BraFin (os testes por skill que não vieram no spin-off — a cobertura portada vive em `tests/`: b3 completo + cvm/financials);  dispatcher/auto-HTML/report-tool do agent
repo removidos (no BraFin quem renderiza é a WebUI — webui/services/);
caminhos webui/services/ remapeados para o layout por aba (v1.0.0.23);
`memory_db/` → `database/` (o data root do BraFin); a família investsite
NÃO veio no spin-off.
-->

# 🧠 Skills — Índice

Skills são as views analíticas de `skills/`: combinam as fontes de
`data_sources/` (via query engines diretos — read-only, sem sync) com
raciocínio de domínio, e devolvem payloads `{kpis, tabs, sections}` que
a WebUI renderiza (os services em `webui/services/` importam os modos e
helpers direto — sem fork de numerics). Cada skill declara
`REQUIRED_SOURCES` e o wrapper `route()` (de `skills/_base/route.py`)
checa frescor antes de cada dispatch (`ensure_fresh()` em
`skills/_base/sync_guard.py`).

| Família | Domínio | Hubs |
|---|---|---|
| **B3** | `skills/b3/` | [B3.md](B3.md) |
| **BCB** | `skills/bcb/` | [BCB.md](BCB.md) |
| **CVM** | `skills/cvm/` | [CVM.md](CVM.md) |
| **DDM** | `skills/ddm/` | (sem hub — import direto por skill) |

## 🇧🇷 B3 — [B3.md](B3.md)

Read-only sobre B3 (api, cotahist, index) + pontes CVM; janela de
frescor de 24h. Consumers: Mercado/Índices, Preço, Opções.

| Skill | O que faz | Páginas portadas |
|---|---|---|
| **index** | Índices B3 — dashboard, compare, ticker (reverse-lookup) | [INDEX.md](b3/INDEX.md) + [index/](b3/index/) (API, ARCHITECTURE, CHANGELOG, INSTRUCTIONS, ROADMAP) |
| **price** | COTAHIST OHLCV — candle, MAs, volume, retornos, volatilidade, spread bid-ask | [PRICE.md](b3/PRICE.md) + [price/](b3/price/) |
| **options** | Cadeia de opções do COTAHIST_DERIVATIVES — put/call, volume por strike | [OPTIONS.md](b3/OPTIONS.md) + [options/](b3/options/) |
| **term** | Contratos a termo (sub-tabela do cotahist) — ativos, spread termo×spot, volume | [TERM.md](b3/TERM.md) + [term/](b3/term/) |

## 🏦 BCB — [BCB.md](BCB.md)

| Skill | O que faz | Páginas portadas |
|---|---|---|
| **macro** | Dashboard macro 5 abas (Resumo/Juros/Inflação/Câmbio/Atividade) + modos rates, inflation, fx — lê `data_sources/bcb/sgs` | [MACRO.md](bcb/MACRO.md) + [macro/](bcb/macro/) (API, ARCHITECTURE, CHANGELOG, INSTRUCTIONS, ROADMAP) |

## 🏭 CVM — [CVM.md](CVM.md)

Read-only sobre CVM (dfp, itr, fre, fca, ipe, vlmo, cgvn, cad) + B3;
HEAD-check no servidor da CVM antes de cada dispatch. Consumers: as
abas da página Empresa (`webui/services/empresa/`) e Ferramentas
(`webui/services/tools/`).

| Skill | O que faz | Páginas portadas |
|---|---|---|
| **financials** | Demonstrações (DRE/BPA/BPP/DFC/DVA) — quarterly, annual, ttm, dashboard | [FINANCIALS.md](cvm/FINANCIALS.md) + [financials/](cvm/financials/) |
| **shareholders** | Acionistas nominais (FRE) + estrutura de capital (DFP BPP) | [SHAREHOLDERS.md](cvm/SHAREHOLDERS.md) + [shareholders/](cvm/shareholders/) |
| **dividends** | Proventos — eventos (B3) + totais anuais (DVA) + fatos (IPE) | [DIVIDENDS.md](cvm/DIVIDENDS.md) + [dividends/](cvm/dividends/) |
| **valuation** | Múltiplos e valuation — P/L, P/VPA, EV, ROIC, Graham, DCF | [VALUATION.md](cvm/VALUATION.md) + [valuation/](cvm/valuation/) |
| **comparison** | Comparação multi-ticker (side_by_side, summary, growth) | [COMPARISON.md](cvm/COMPARISON.md) + [comparison/](cvm/comparison/) |
| **screener** | Screening setorial — pares + medianas | [SCREENER.md](cvm/SCREENER.md) + [screener/](cvm/screener/) |
| **insider** | VLMO — negociações de insiders, por papel, sentimento | [INSIDER.md](cvm/INSIDER.md) + [insider/](cvm/insider/) |
| **governance** | CGVN — práticas de governança, score, por capítulo | [GOVERNANCE.md](cvm/GOVERNANCE.md) + [governance/](cvm/governance/) |
| **historical** | Histórico de métricas (LPA/VPA/DPA/ratios) + summary | [HISTORICAL.md](cvm/HISTORICAL.md) + [historical/](cvm/historical/) |
| **backtest** | Backtest de 8 estratégias sobre preços cotahist | [BACKTEST.md](cvm/BACKTEST.md) + [backtest/](cvm/backtest/) |
| **calculations** | A camada de engines/métricas que todos os CVM skills compartilham (37+ métricas, cache de engines) | [CALCULATIONS.md](cvm/CALCULATIONS.md) + [calculations/](cvm/calculations/) |

## 📊 DDM — dadosdemercado.com.br

Dashboards 1-por-fonte, read-only sobre os DBs `database/ddm/*.db`
(janela 24h). Consumers: as famílias da página Mercado
(`webui/services/mercado/`). Cada skill tem [CHANGELOG.md + ROADMAP.md]
no subfolder (a família nunca teve API/ARCHITECTURE/INSTRUCTIONS
próprios — a página top-level é a referência).

| Skill | O que faz | Páginas portadas |
|---|---|---|
| **acoes** | As ~380 ações B3 — tabela ordenável + distribuição de preços + evolução | [ACOES.md](ddm/ACOES.md) + [acoes/](ddm/acoes/) |
| **dividends** | Agenda de proventos (B3 nativos × BDR) — 4 abas | [DIVIDENDOS.md](ddm/DIVIDENDOS.md) + [dividends/](ddm/dividends/) |
| **fluxo** | Fluxo diário na B3 por tipo de investidor — 5 abas | [FLUXO.md](ddm/FLUXO.md) + [fluxo/](ddm/fluxo/) |
| **focus** | Boletim Focus — 12 indicadores × 4 anos-alvo, 13 abas | [FOCUS.md](ddm/FOCUS.md) + [focus/](ddm/focus/) |
| **inflation** | IGP-M, IPCA, INPC — histórico + matriz heatmap | [INFLATION.md](ddm/INFLATION.md) + [inflation/](ddm/inflation/) |
| **juros** | Selic, Meta Selic, CDI — histórico + matriz | [JUROS.md](ddm/JUROS.md) + [juros/](ddm/juros/) |
| **poupanca** | Rendimento mensal da caderneta — histórico + matriz | [POUPANCA.md](ddm/POUPANCA.md) + [poupanca/](ddm/poupanca/) |

## 🚫 Not in BraFin

- **investsite** — a família que existe no repo de origem
  (brunogcar/agent: `INVESTSITE.md` + `investsite/`) e NÃO veio no
  spin-off: o BraFin nunca teve o skill investsite (scraping do portal
  InvestSite.com.br). O conteúdo da família ficou de fora do port por
  design [1.0.0.24] — nada dele foi remapeado; a própria skill valuation
  do agent repo já o tinha removido da cadeia de preços (login obrigatório
  tornou a fonte não-confiável — ver [VALUATION.md](cvm/VALUATION.md)).

## Ver também

- [docs/data_sources/](../data_sources/) — a camada de FONTES (sync,
  schemas, catálogos): B3.md, BCB.md, CVM.md, DDM.md + per-sub-domain.
- [docs/WEBUI.md](../WEBUI.md) — a camada de RENDERIZAÇÃO (os services
  que consomem estas skills).

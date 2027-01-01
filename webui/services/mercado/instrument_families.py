"""webui/services/mercado/instrument_families.py — [1.0.0.19] THE
INSTRUMENT-FAMILY REGISTRY.

The roadmap item (the user's "lets do"): "the instrument-family registry
[tickers] — a routing table for every SctyCtgyNm family (22 categories;
TERM/BDI-26 and the RENDA FIXA family are the real gaps; OPTION ON INDEX
belongs to Opções; FX/forward families belong to a market-wide
derivatives area, never a company page). What changes: one registry
entry per family naming its home surface, its fence and its reader."
— and the user's own add: "check this one as now we use BDI" (the BDI
portal lands the instrument families: InstrumentsEquities /
InstrumentsDerivatives / InstrumentRegistration, em instruments.db,
carregam SctyCtgyNm por instrumento).

THE REAL ENUMERATION (lida do banco sincronizado — database/b3/
instruments.db, 2026-12-19, o mesmo conjunto no proof root tmp-1017 —
o "22 categories" do roadmap é EXATAMENTE a realidade, não prosa):

  equities (instruments, 79.698 linhas):
    OPTION ON EQUITIES 64.633 · BDR 2.332 · SHARES 2.285 ·
    OPTION ON INDEX 1.786 · FUNDS 1.471 · COMMON EQUITIES FORWARD 851 ·
    RECEIPTS 302 · ETF FOREIGN INDEX 282 · ETF EQUITIES 170 · UNIT 72 ·
    WARRANT 59 · INDEX 42 · RIGHTS 16 · (sem categoria) 5.397
  derivatives (instruments_derivatives, 9.683 linhas):
    EDS DV01 643 · EDS PU NTR 293 · ROLLOVER 192 · STOCK FUTURE 126 ·
    FORWARD RATE AGREEMENT 42 · '61' 42 (o código numérico do próprio
    portal — os futuros de DI, DITF27…) · FX SWAP 5 · FORWARD POINTS 2 ·
    EDS DOL DDI 2 · (sem categoria) 8.336

  = 22 valores NÃO vazios de SctyCtgyNm (13 no cadastro de ações, 9 no
    de derivativos — o STOCK FUTURE dos derivativos é o registro da
    MESMA família que o catálogo legado de ações carregava; a entrada
    une os dois) + o vazio — a categoria que o portal não categoriza
    (exercícios de opções e registros de renda fixa/forward: os prints
    OPTIONS EXERCISE (PUT)/(CALL) e as linhas MktNm='FIXED INCOME'/
    SgmtNm='FORWARD').

As famílias que NÃO são um valor de SctyCtgyNm — mas são famílias de
instrumento que as superfícies já possuem — têm entrada também, cada
uma com a sua chave própria nomeada com honestidade:

  · TERM/BDI-26 — o valor de catálogo é 'COMMON EQUITIES FORWARD'
    (PETR4T · EQUITY-DERIVATE/EQUITY FORWARD); no cotahist o código BDI
    26/74 (TERM_BDI, catalog.py); no derivatives.db o SgmtNm EQUITY
    FORWARD/FORWARD. A superfície JÁ EXISTE (empresa > Extra > 🧮 Termo
    + 🏷️ Tickers > 🧮 Termo — v2.2.1.3/v2.2.1.9): o gap nomeado do
    roadmap está FECHADO como cadastro — a entrada diz onde mora;
  · RENDA FIXA — a família do cadastro de instrumentos do BDI (a tabela
    InstrumentRegistration: 269.213 linhas — COE 222.036 · LIG 28.154 ·
    LF 5.066 · CRI 4.344 · CFF 3.702 · DEB 3.653 · CRA 1.074 · NC 675 ·
    LFSC 317 · LFSN 180 · CDCA 12). NÃO tem valor de SctyCtgyNm — a
    própria tabela é a família. A superfície é FUTURA (aba Renda Fixa):
    a entrada diz isso com honestidade — hoje a ficha do ticker mostra
    o que o cadastro carrega, nenhum leitor improvisa;
  · AFTER HOURS — a família da sessão não-regular (after_hours.db —
    ConsolidatedTradesRVAfter; não é categoria, é pregão);
  · EMPRÉSTIMOS — o capítulo BDI 'Empréstimos de ativos' (lending.db);
  · BLOCK TRADING — o caso SgmtNm ('Equity Block Trading Lot' — o
    usuário nomeou categoria E segmento: a entrada casa pelos dois).

THE DESIGN — one entry per family, each naming:

  ctgy_values  os valores REAIS de SctyCtgyNm que a família possui
               (o vocabulário congelado lido do banco sincronizado);
  ctgy_like    o predicado LIKE que as superfícies cavalgam (None
               quando a família não lê o catálogo por categoria);
  sgmt_like    o gêmeo SgmtNm (block trading casa pelos dois);
  home         a superfície que a possui (página/aba/subaba — PT-BR);
  sub          a chave estruturada (a subaba extra:<sub> da empresa /
               o sub id da página Tickers) onde uma existe;
  fence        a regra de escopo de ticker que a superfície impõe;
  reader       o serviço/consulta que a lê (o dono dos dados);
  source       o db/tabela — a fonte de dados;
  empty        o estado vazio honesto (o contrato "nunca uma célula
               fabricada" da casa);
  status       'shipped' (a superfície existe hoje) | 'gap' (a
               superfície é futura — a entrada diz pra onde vai).

THE RULES (a promessa do roadmap — "a new family lands in one place
with its data source and its honest empty state — no per-page
improvisation"):

  1. COMPLETENESS — todo valor real de SctyCtgyNm do conjunto
     sincronizado tem uma entrada (o teste lê o banco REAL e confere;
     um banco ausente degrada para o vocabulário congelado, nunca
     falha);
  2. FAIL-OPEN — lookup() de uma família desconhecida responde a
     entrada DEFAULT honesta (sem categoria → a busca da página
     Tickers mostra o instrumento; nenhuma página improvisa um lar)
     com uma nota logada no stderr — desconhecido nunca é "sem
     dados", e nunca é uma exceção;
  3. THE CHOKE POINT — a página Tickers resolve a sua família Extra
     consultando o registro PRIMEIRO (resolve_ticker_extra_sub —
     webui/services/mercado/tickers.py extra_section); o _EXTRA_SUBS local
     fica como a rede de segurança, e o teste de consistência prende
     os NOVE metas do registro aos literais do _EXTRA_SUBS (sem
     deriva — uma vocabulária, não duas). A cerca de subabas da
     empresa (company_tabs.py) e a tabela de buckets do extra.py
     seguem como caminho de acompanhamento — o registro é a única
     tabela de roteamento nova; as superfícies existentes continuam
     lendo os seus próprios donos.

The registry is DECLARATIVE — it routes, it does not read. Every entry
names a reader that ALREADY exists (or honestly says none does); the
surfaces keep their queries. A nova família aterra em um lugar: a
entrada (a fonte de dados + o estado vazio honesto), e a superfície
que a possui já sabe o que fazer.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field


# ── the entry shape ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Family:
    """One instrument family — its key, its home surface, its fence,
    its reader, its honest empty state."""

    key: str                     # the stable family id ("shares", "termo"…)
    label: str                   # PT-BR display label
    ctgy_values: tuple[str, ...] = ()   # the REAL SctyCtgyNm values owned
    ctgy_like: str | None = None       # the SctyCtgyNm LIKE predicate
    sgmt_like: str | None = None       # the SgmtNm LIKE twin (BLOCK rides both)
    home: str = ""               # the home surface (PT-BR prose)
    page: str = ""               # the structured home ("company"/"ticker"/…)
    sub: str = ""                # the structured subtab key where one exists
    fence: str = ""              # the ticker-scope rule the surface enforces
    reader: str = ""             # the service/query that reads it
    source: str = ""             # the db/table — the data source
    empty: str = ""              # the honest empty state
    status: str = "shipped"      # "shipped" | "gap" (the named future surface)
    ticker_sub: str = ""         # the 🏷️ Tickers Extra sub id where it owns one
    extra: dict[str, str] = field(default_factory=dict)   # named aliases/notes


# ── the frozen vocabulary — ONE home, the DATA LAYER's (the [1.0.0.26]
#    data_sources round: the literals moved to
#    data_sources/b3/api/catalog.py so the INGEST-side family filter
#    and the drift guard read the SAME frozen set this registry pins
#    — a wholesale portal rename now fails the completeness test AND
#    the sync's fail-closed guard from one vocabulary). The REAL
#    distinct set read from the synced instruments.db, 2026-12-19;
#    the completeness test re-reads the LIVE db whenever it exists —
#    a new B3 category fails the test until the entry lands, which
#    is the point.
from data_sources.b3.api.catalog import (  # noqa: E402
    DERIVATIVES_CATALOG_VALUES,
    EQUITIES_CATALOG_VALUES,
)
# the 22 non-empty values the roadmap's "22 categories" names.
CATALOG_VOCABULARY: frozenset[str] = frozenset(
    EQUITIES_CATALOG_VALUES) | frozenset(DERIVATIVES_CATALOG_VALUES)
# the uncategorized bucket — SctyCtgyNm '' (the option-exercise prints
# and the FIXED INCOME/FORWARD registrations the portal leaves blank).
UNCATEGORIZED_VALUE = ""


# ── the registry — one entry per family ─────────────────────────────────────

FAMILIES: tuple[Family, ...] = (
    # ── the company's own classes (the ficha owns them all) ──────────
    Family(
        key="shares", label="Ações",
        ctgy_values=("SHARES",), ctgy_like="SHARES",
        home="a ficha da empresa (todas as abas) + 🏷️ Tickers > Ações",
        page="company", sub="",
        fence="o universo share-like do cotahist (BDI 2/12/14/34-36 — "
              "BDI_SHARE_LIKE); a página da própria classe",
        reader="CompanyService (a ficha) + TickersService.section"
               "('acoes') (BDI 2)",
        source="cotahist.db + instruments.db (instruments)",
        empty="Nenhuma ação listada para esta raiz — sincronize a fonte "
              "cotahist (B3 — COTAHIST) na página Sincronização.",
        status="shipped", ticker_sub="",
    ),
    Family(
        key="bdr", label="BDR",
        ctgy_values=("BDR",), ctgy_like="BDR",
        home="a ficha da empresa + 🏷️ Tickers > BDR",
        page="company", sub="",
        fence="o sufixo 34/35/36 do ticker (sem corte BDI — a regra do "
              "próprio universo do home.py)",
        reader="CompanyService + TickersService.section('bdr')",
        source="cotahist.db + instruments.db (instruments)",
        empty="Nenhum BDR listado para esta raiz.",
        status="shipped", ticker_sub="",
    ),
    Family(
        key="etf", label="ETF",
        ctgy_values=("ETF EQUITIES", "ETF FOREIGN INDEX"), ctgy_like="ETF",
        home="🏷️ Tickers > ETF (o IVVB11 mora no gêmeo FOREIGN INDEX)",
        page="ticker", sub="etf",
        fence="BDI 14 do cotahist (o ETF é um fundo negociado em bolsa)",
        reader="TickersService.section('etf') (BDI 14)",
        source="cotahist.db + instruments.db (instruments)",
        empty="Nenhum ETF listado — sincronize a fonte cotahist.",
        status="shipped", ticker_sub="",
    ),
    Family(
        key="fii", label="FII",
        ctgy_values=("FUNDS",), ctgy_like="FUNDS",
        home="a ficha da empresa + 🏷️ Tickers > FII",
        page="company", sub="",
        fence="BDI 12 do cotahist (o fundo imobiliário)",
        reader="CompanyService + TickersService.section('fii') (BDI 12)",
        source="cotahist.db + instruments.db (instruments)",
        empty="Nenhum FII listado para esta raiz.",
        status="shipped", ticker_sub="",
    ),
    Family(
        key="unit", label="Unit",
        ctgy_values=("UNIT",), ctgy_like="UNIT",
        home="a ficha da empresa (a unit é uma classe da companhia — "
             "TIET11 é a Ticket, não um fundo)",
        page="company", sub="",
        fence="a própria classe na raiz do emissor (PETR11 mantém o seu 11)",
        reader="CompanyService (a ficha — as mesmas leituras de SHARES)",
        source="cotahist.db + instruments.db (instruments)",
        empty="Nenhuma unit listada para esta raiz.",
        status="shipped", ticker_sub="",
    ),
    # ── the options family (OPTION ON INDEX belongs to Opções — the
    #    roadmap's own rule) ───────────────────────────────────────────
    Family(
        key="option_on_equities", label="Opções (ações)",
        ctgy_values=("OPTION ON EQUITIES",), ctgy_like="OPTION ON EQUITIES",
        home="a aba Opções da empresa (options:*) + 🏷️ Tickers > 🎛️ Opções",
        page="company", sub="options:overview", ticker_sub="options",
        fence="a RAIZ do emissor (PETR4 → PETR — a cadeia lê a raiz; a "
              "opção da companhia nunca é a da vizinha)",
        reader="OptionsService (cotahist.db cotahist_derivatives + "
               "derivatives.db) + TickersService._extra_options_rows",
        source="cotahist.db (cotahist_derivatives) + derivatives.db",
        empty="Nenhuma série de opções para esta raiz no último pregão "
              "sincronizado.",
        status="shipped",
        extra={"ticker_label": "🎛️ Opções"},
    ),
    Family(
        key="option_on_index", label="Opções (índice)",
        ctgy_values=("OPTION ON INDEX",), ctgy_like="OPTION ON INDEX",
        home="Opções — a área de mercado (options:*): uma opção de índice "
             "não tem emissor único, nunca a ficha de uma companhia",
        page="company", sub="options:overview",
        fence="mercado inteiro — sem escopo de ticker (a série pertence ao "
              "índice, não a uma companhia)",
        reader="OptionsService (derivatives.db) — hoje a casa lê EQUITY "
               "CALL/PUT; a cadeia de índice cavalga a MESMA casa quando "
               "aterrar (nenhuma página improvisa)",
        source="derivatives.db + cotahist.db (cotahist_derivatives, BDI 83/84)",
        empty="Nenhuma série de opções de índice no último pregão "
              "sincronizado.",
        status="shipped",
    ),
    # ── the market-wide reference families (never a company page) ────
    Family(
        key="index", label="Índices",
        ctgy_values=("INDEX",), ctgy_like="INDEX",
        home="a página Mercado > Índices (indices:*) — um índice não é "
             "empresa, nunca uma ficha",
        page="mercado", sub="indices:overview",
        fence="mercado inteiro — sem escopo de ticker",
        reader="IndexesService (index.db — as composições indexProxy)",
        source="index.db",
        empty="Nenhum índice sincronizado — rode a fonte b3-index.",
        status="shipped",
    ),
    # ── the company Extra buckets (extra.py's five — each keeps its
    #    own reader; the registry names it) ────────────────────────────
    Family(
        key="stock_future", label="📈 Stock Future",
        ctgy_values=("STOCK FUTURE",), ctgy_like="STOCK FUTURE",
        home="empresa > Extra > 📈 Stock Future (extra:stock_futures) + "
             "🏷️ Tickers > 📈 Stock Future",
        page="company", sub="extra:stock_futures", ticker_sub="stock_futures",
        fence="a descoberta por raiz do emissor + a cerca de posse "
              "(_row_in_root: TckrSymb/Undrlyg/Asst na raiz, ou o shape "
              "ROOT+classe+mês+AA — PETRAB1 nunca anda na página do PETR)",
        reader="ExtraService.stock_futures (instruments.db) + o cadastro "
               "de derivativos do BDI como especificação de contrato "
               "(instruments_derivatives)",
        source="instruments.db (instruments + instruments_derivatives)",
        empty="Nenhum stock future encontrado para esta companhia — "
              "sincronize a fonte b3-api-instruments se faltar catálogo.",
        status="shipped",
    ),
    Family(
        key="receipts", label="🧾 Receipts",
        ctgy_values=("RECEIPTS",), ctgy_like="RECEIPT",
        home="empresa > Extra > 🧾 Receipts (extra:receipts) + 🏷️ Tickers "
             "> 🧾 Receipts",
        page="company", sub="extra:receipts", ticker_sub="receipts",
        fence="a mesma cerca de posse por raiz do emissor",
        reader="ExtraService.receipts (instruments.db)",
        source="instruments.db (instruments)",
        empty="Nenhum recibo (receipt) encontrado para esta companhia.",
        status="shipped",
    ),
    Family(
        key="rights", label="⚖️ Rights",
        ctgy_values=("RIGHTS",), ctgy_like="RIGHT",
        home="empresa > Extra > ⚖️ Rights (extra:rights) + 🏷️ Tickers > "
             "⚖️ Rights",
        page="company", sub="extra:rights", ticker_sub="rights",
        fence="a cerca de posse por raiz + o superconjunto de eventos de "
              "subscrição do dividends.db (o Histórico de subscrições "
              "acende mesmo sem right no catálogo — só sobre-mostra, "
              "nunca esconde)",
        reader="ExtraService.rights (instruments.db + dividends.db "
               "subscriptions)",
        source="instruments.db (instruments) + dividends.db (subscriptions)",
        empty="Nenhum direito de subscrição (right) encontrado para esta "
              "companhia — o histórico de eventos de subscrição (B3 "
              "dividendos) também aparece aqui quando houver.",
        status="shipped",
    ),
    Family(
        key="warrants", label="🎟️ Warrants",
        ctgy_values=("WARRANT",), ctgy_like="WARRANT",
        home="empresa > Extra > 🎟️ Warrants (extra:warrants) + 🏷️ Tickers "
             "> 🎟️ Warrants",
        page="company", sub="extra:warrants", ticker_sub="warrants",
        fence="a mesma cerca de posse por raiz do emissor",
        reader="ExtraService.warrants (instruments.db)",
        source="instruments.db (instruments)",
        empty="Nenhum warrant encontrado para esta companhia.",
        status="shipped",
    ),
    Family(
        key="block_trading", label="🧊 Block Trading",
        ctgy_values=(), ctgy_like="BLOCK", sgmt_like="BLOCK",
        home="empresa > Extra > 🧊 Block Trading (extra:block_trading) + "
             "🏷️ Tickers > 🧊 Block Trading",
        page="company", sub="extra:block_trading", ticker_sub="block_trading",
        fence="a classe PRÓPRIA da página (PETR4 → PETR4M/PETR4Q, nunca o "
              "lote da irmã PETR3M) — o usuário: 'on PETR4 page no need "
              "to display PETR3 block trades'",
        reader="ExtraService.block_trading (instruments.db — o caso "
               "SgmtNm 'Equity Block Trading Lot', categoria OU segmento)",
        source="instruments.db (instruments)",
        empty="Nenhum instrumento de block trading (lote) encontrado para "
              "esta companhia.",
        status="shipped",
        extra={"note": "o caso SgmtNm — o usuário nomeou categoria E "
                      "segmento; a entrada casa pelos dois"},
    ),
    # ── THE TERM FAMILY — the roadmap's named gap, CLOSED as a
    #    registration (the surface shipped under v2.2.1.3/v2.2.1.9) ───
    Family(
        key="termo", label="🧮 Termo",
        ctgy_values=("COMMON EQUITIES FORWARD",), ctgy_like=None,
        home="empresa > Extra > 🧮 Termo (extra:termo) + 🏷️ Tickers > 🧮 "
             "Termo — a superfície já existe (v2.2.1.3/v2.2.1.9)",
        page="company", sub="extra:termo", ticker_sub="termo",
        fence="a PRÓPRIA classe da página (PETR4T na página PETR4 — "
              "tk+'T'; o usuário: 'on AXIA3 just display info for AXIA3T')",
        reader="ExtraService.termo (derivatives.db — SgmtNm EQUITY "
               "FORWARD/FORWARD) + TickersService._extra_termo_rows "
               "(mercado inteiro)",
        source="derivatives.db + instruments.db (COMMON EQUITIES FORWARD) "
               "+ cotahist.db (BDI-26/74)",
        empty="Nenhum contrato a termo para esta classe — o pregão da "
              "fonte derivatives (B3 — posições em aberto) ainda não "
              "carrega TckrSymb próprio da página.",
        status="shipped",
        extra={"bdi_codes": "26/74", "cotahist_bdi": "TERM_BDI {26, 74}",
               "sgmt_nm": "EQUITY FORWARD / FORWARD",
               "ctgy_nm": "COMMON EQUITIES FORWARD"},
    ),
    # ── the session/chapter families that are not a SctyCtgyNm value ──
    Family(
        key="after_hours", label="🌙 After Hours",
        ctgy_values=(), ctgy_like=None,
        home="empresa > Extra > 🌙 After Hours (extra:after_hours) + "
             "🏷️ Tickers > 🌙 After Hours",
        page="company", sub="extra:after_hours", ticker_sub="after_hours",
        fence="o ticker PRÓPRIO da página (o usuário: 'only the same "
              "ticker as the company so no place for AXIA7 in link for "
              "AXIA3')",
        reader="ExtraService.after_hours (after_hours.db — a sessão não "
               "regular) + TickersService._extra_after_hours_rows",
        source="after_hours.db (ConsolidatedTradesRVAfter — BDI)",
        empty="Nenhum negócio no after-market para este ticker no último "
              "pregão sincronizado.",
        status="shipped",
        extra={"note": "a família da SESSÃO não-regular, não uma "
                      "categoria de catálogo"},
    ),
    Family(
        key="lending", label="🤝 Empréstimos",
        ctgy_values=(), ctgy_like=None,
        home="a aba 🤝 Empréstimos da empresa + 🏷️ Tickers > 🤝 "
             "Empréstimos",
        page="company", sub="extra:lending", ticker_sub="lending",
        fence="o ticker PRÓPRIO da página (uma classe irmã PETR3 é dado "
              "da página do PETR3)",
        reader="ExtraService.lending (lending.db — o capítulo BDI "
               "'Empréstimos de ativos')",
        source="lending.db (BTBLendingOpenPosition + BTBLoanBalance + "
               "BTBTrade + Renewals)",
        empty="Nenhuma posição de empréstimo de ativos para este ticker.",
        status="shipped",
        extra={"note": "o capítulo BDI 'Empréstimos de ativos', não uma "
                      "categoria de catálogo"},
    ),
    # ── [1.0.0.65] THE MARKET COMPOSITE — the free-float price pane ───
    Family(
        key="preco", label="💵 Preço",
        ctgy_values=(), ctgy_like=None,
        home="🏷️ Tickers > 💵 Preço — o composto de mercado ponderado "
             "por free float (as sub-abas 4 · 12 · 52 semanas)",
        page="market", sub="ticker:preco", ticker_sub="preco",
        fence="mercado inteiro — sem escopo de ticker (o composto agrega "
              "a principal classe de TODAS as companhias, ponderada "
              "pelo free float de cada uma — nunca uma ficha)",
        reader="TickersService._extra_preco_rows (cotahist.db closes × "
               "bridge.db ticker→CNPJ × fre.db pct_total_circulacao, "
               "memoizado no selo das três fontes)",
        source="cotahist.db (fechamentos à vista, lote padrão) + "
               "bridge.db (ticker_map) + fre.db (distribuicao_capital)",
        empty="Sem séries para compor — o composto precisa do cotahist "
              "(B3) e do cvm-fre + cvm-bridge (CVM) sincronizados.",
        status="shipped",
        extra={"ticker_label": "💵 Preço",
               "nobadge": True,
               "note": "o composto free-float do mercado, não uma "
                       "categoria de catálogo — as sub-abas 4/12/52 "
                       "semanas espelham os Swings da página de preço"},
    ),
    # ── THE FX/FORWARD + DI FUTURES FAMILIES — the market-wide
    #    derivatives area (never a company page) ───────────────────────
    Family(
        key="fx_forward", label="FX & Forward (derivativos)",
        ctgy_values=("EDS DV01", "EDS PU NTR", "EDS DOL DDI", "ROLLOVER",
                     "FORWARD RATE AGREEMENT", "FX SWAP", "FORWARD POINTS"),
        ctgy_like=None,
        home="(futura área de derivativos de mercado) — hoje: NENHUMA "
             "página improvisa; os contratos vivem no cadastro do BDI "
             "aguardando a sua casa",
        page="derivatives_market", sub="",
        fence="mercado inteiro — sem escopo de ticker (um FRA/FX swap "
              "não tem emissor-empresa; nunca uma ficha de companhia)",
        reader="(nenhum leitor na WebUI hoje — o instruments.db "
               "instruments_derivatives carrega o cadastro completo)",
        source="instruments.db (instruments_derivatives)",
        empty="Os contratos FX/forward do cadastro do BDI aguardam a "
              "área de derivativos de mercado — nenhum dado foi "
              "sincronizado a menos (a tabela inteira já está no "
              "instruments.db).",
        status="gap",
        extra={"note": "a regra do roadmap: 'FX/forward families belong "
                      "to a market-wide derivatives area, never a "
                      "company page'"},
    ),
    Family(
        key="di_futures", label="Futuros de DI ('61')",
        ctgy_values=("61",), ctgy_like=None,
        home="(futura área de derivativos de mercado) — o '61' é o código "
             "numérico do PRÓPRIO portal BDI (os futuros de DI: DITF27…) "
             "que o SctyCtgyNm carrega cru",
        page="derivatives_market", sub="",
        fence="mercado inteiro — sem escopo de ticker",
        reader="(nenhum leitor na WebUI hoje — o cadastro já está no "
               "instruments.db)",
        source="instruments.db (instruments_derivatives — SctyCtgyNm '61')",
        empty="Os futuros de DI do cadastro aguardam a área de "
              "derivativos de mercado.",
        status="gap",
        extra={"note": "o artefato numérico do portal — honesto: o valor "
                      "real do banco é a string '61'"},
    ),
    # ── THE RENDA FIXA FAMILY — the roadmap's second named gap, the
    #    honest future surface ─────────────────────────────────────────
    Family(
        key="renda_fixa", label="Renda Fixa",
        ctgy_values=(), ctgy_like=None,
        home="(futura aba Renda Fixa) — hoje: a ficha do ticker mostra o "
             "que o cadastro carrega; nenhum leitor improvisa",
        page="future", sub="",
        fence="o EMISSOR (Issuer — uma LIG/CRI não tem ticker de "
              "empresa); o escopo quando a aba aterrar",
        reader="(a fonte já está sincronizada: instruments.db → "
               "instrument_registration, a tabela InstrumentRegistration "
               "do BDI 'Renda fixa > Cadastro de instrumentos' — 269.213 "
               "linhas; nenhum leitor na WebUI hoje)",
        source="instruments.db (instrument_registration — a tabela BDI "
               "InstrumentRegistration: COE/LIG/LF/CRI/CFF/DEB/CRA/NC/"
               "LFSC/LFSN/CDCA)",
        empty="A aba Renda Fixa é futura — o cadastro completo (emissor, "
              "indexador, vencimento) já está no instruments.db "
              "aguardando a superfície.",
        status="gap",
        extra={"note": "a família do cadastro de instrumentos do BDI — "
                      "não tem valor de SctyCtgyNm, a própria tabela é a "
                      "família"},
    ),
    # ── THE HONEST DEFAULT — the uncategorized bucket ('' — the
    #    option-exercise prints and the FIXED INCOME/FORWARD
    #    registrations the portal leaves blank) ───────────────────────
    Family(
        key="uncategorized", label="Sem categoria (cadastro)",
        ctgy_values=(UNCATEGORIZED_VALUE,), ctgy_like=None,
        home="a busca da página Tickers (🟢 Busca — todo instrumento "
             "aparece na busca por MktNm/SctyCtgyNm/SgmtNm, com ou sem "
             "categoria); nenhum painel improvisa um lar para uma "
             "família sem nome",
        page="ticker", sub="busca",
        fence="sem escopo — a busca é o catálogo inteiro",
        reader="TickersService.search() (instruments.db — o SELECT "
               "DISTINCT do filtro de categoria inclui o vazio)",
        source="instruments.db (instruments + instruments_derivatives)",
        empty="Nenhum instrumento no catálogo — sincronize a fonte "
              "b3-api-instruments (B3 API — instrumentos).",
        status="shipped",
        extra={"note": "o balde fail-open: 5.397 linhas no cadastro de "
                      "ações (OPTIONS EXERCISE PUT/CALL + FIXED INCOME/"
                      "FORWARD) e 8.336 no de derivativos (OPTIONS ON "
                      "SPOT/FUTURE) carregam SctyCtgyNm vazio"},
    ),
)

BY_KEY: dict[str, Family] = {f.key: f for f in FAMILIES}

# {the exact SctyCtgyNm value → the family that owns it} — the routing
# table the completeness test walks. An empty value maps to the default.
BY_CTGY: dict[str, Family] = {}
for _f in FAMILIES:
    for _v in _f.ctgy_values:
        BY_CTGY[_v] = _f

# the ONE fail-open default — never None, never an exception.
DEFAULT_FAMILY = BY_KEY["uncategorized"]


# ── the lookup API ──────────────────────────────────────────────────────────

def lookup(ctgy: str | None) -> Family:
    """The family that owns a SctyCtgyNm value — exact match first, the
    space/case-normalized twin second (the portal's own spacing drift),
    the HONEST DEFAULT third (fail-open: a family the registry has
    never met routes to the busca — never None, never an exception —
    with a note logged to stderr so the new category gets its entry)."""
    v = str(ctgy or "").strip()
    hit = BY_CTGY.get(v)
    if hit is not None:
        return hit
    # the normalized twin — 'STOCK FUTURE ' / 'stock future' ride home
    norm = " ".join(v.upper().split())
    for known, fam in BY_CTGY.items():
        if " ".join(known.upper().split()) == norm:
            return fam
    print(f"[instrument_families] SctyCtgyNm desconhecido "
          f"{v!r} — roteando para o padrão honesto (a busca); "
          f"a família merece uma entrada no registro "
          f"(webui/services/mercado/instrument_families.py).", file=sys.stderr,
          flush=True)
    return DEFAULT_FAMILY


def catalog_coverage(values) -> list[str]:
    """Which of a set of SctyCtgyNm values have NO registry entry — the
    completeness walk (empty list = every family has a home)."""
    missing: list[str] = []
    for v in values:
        val = str(v or "").strip()
        if val not in BY_CTGY:
            # the normalized twin counts as covered
            norm = " ".join(val.upper().split())
            if not any(" ".join(k.upper().split()) == norm
                       for k in BY_CTGY):
                missing.append(val)
    return missing


# ── the ticker-page Extra family — the choke-point meta (ONE vocabulary;
#    the consistency test pins these to tickers.py's _EXTRA_SUBS
#    literals so the two can never drift) ─────────────────────────────────────

def ticker_extra_sub_meta() -> dict[str, dict]:
    """The 🏷️ Tickers Extra family's own metas — {sub_id: {label, ctgy,
    sgmt, src?}} — built FROM the registry entries (the one home). The
    shape is tickers.py's own _EXTRA_SUBS shape, verbatim: the resolver
    answers these first, the local dict stays the safety net."""
    metas: dict[str, dict] = {}
    for f in FAMILIES:
        if not f.ticker_sub:
            continue
        # the src markers — the sub's own dedicated reader DB (termo →
        # derivatives, after_hours → after_hours, options, lending);
        # a catalog sub carries no marker (it reads instruments.db, and
        # its ctgy/sgmt predicates ARE the pane's WHERE).
        src = {"termo": "derivatives", "after_hours": "after_hours",
               "options": "options", "lending": "lending",
               "preco": "preco"}.get(f.ticker_sub)
        # the pane's OWN label — the family's label is the registry's
        # display name (the options pane is "🎛️ Opções" even though the
        # family is "Opções (ações)").
        # An src sub reads its OWN DB market-wide — the catalog
        # predicate is not the pane's WHERE (the options pane never
        # rides SctyCtgyNm LIKE 'OPTION ON EQUITIES'; the termo pane
        # reads derivatives.db's SgmtNm) — so its ctgy/sgmt stay None,
        # exactly the _EXTRA_SUBS shape.
        m: dict = {"label": f.extra.get("ticker_label", f.label),
                   "ctgy": None if src else f.ctgy_like,
                   "sgmt": None if src else f.sgmt_like}
        if src:
            m["src"] = src
        # [1.0.0.65] the no-badge marker rides the registry too (the
        # 💵 preco pill's count is the pane's own answer, never a
        # fake 0 — the no-drift pin reads the FULL meta shape)
        if f.extra.get("nobadge"):
            m["nobadge"] = True
        metas[f.ticker_sub] = m
    return metas


def resolve_ticker_extra_sub(sub: str | None,
                             local_subs: dict[str, dict]) -> tuple[str, dict]:
    """The CHOKE POINT — the 🏷️ Tickers page's Extra family resolution.

    The registry FIRST (a family that lands in the registry routes with
    its own meta — the "one place" promise: label + ctgy/sgmt predicate
    + the src marker ride the entry), the page's local _EXTRA_SUBS
    SECOND (the safety net — a sub the page knows that the registry
    has not met keeps today's behavior), and today's fail-open default
    ("stock_futures") third. Never raises, never returns a meta the
    callers' shape does not expect.
    """
    s = (sub or "").strip().lower()
    reg = ticker_extra_sub_meta()
    if s in reg:
        return s, reg[s]
    if s in local_subs:
        return s, local_subs[s]
    return "stock_futures", local_subs["stock_futures"]


def registry_info() -> list[dict]:
    """The registry snapshot for diagnostics — every entry's key, home,
    fence, reader and status (the preflight/docs shape)."""
    return [
        {"key": f.key, "label": f.label,
         "ctgy_values": list(f.ctgy_values),
         "home": f.home, "page": f.page, "sub": f.sub,
         "fence": f.fence, "reader": f.reader, "source": f.source,
         "status": f.status}
        for f in FAMILIES
    ]

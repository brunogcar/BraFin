"""webui/nav.py — the main tab catalog + the URL contract (the ONE home).

[WebUI 2.0] The sidebar died; the shell is a top TAB BAR now (the
SD.Next pattern — vladmandic/sdnext: the horizontal tab-nav is the
primary navigation, options open as tabs, and the tab ORDER is a user
setting; their ``ui.ts`` even ships a ``switchToTab`` for programmatic
switching and their ``sortUIElements`` reorders tabs from the
``ui_tab_reorder`` option — ours is the ``ui.tabs`` setting below).

Every main tab's id, href, icon and i18n key lives HERE, once. The
renderers can never drift apart:

  - ``base.html`` renders the ☰ drawer from ``drawer_tabs()`` (the WebUI 2.0 top tab bar is gone — ``nav_tabs()`` stays as the settings/contract surface);
  - ``webui/services/settings.py`` SCHEMA's ``ui.tabs`` default rides
    ``default_tab_ids()`` (the setting and the bar share ONE source);
  - ``routes/pages.py``'s ``_ctx`` resolves the configured order and
    passes the render-ready list to the template.

The company pages carry no main tab (the search box navigates to them;
``syncMainTabs()`` in app.js simply highlights none — the pre-2.0
shell's convention, kept).

[WebUI 2.0.1] THE URL CONTRACT — every tab, subtab and family became a
real URL (the user's ask: "companies … to have link to its sub tabs …
and even its sub sub tabs … the same for Carteira/Mercado/Macro/
Ferramentas"; their examples ``/webui/company/PETR4/financeiro`` and
``/webui/company/PETR4/valuation/fundamentos``). The slugs are
label-based ASCII (the user's rule: "better to not use portuguese own
chars like ç or é" — label, unaccented, lowercased, spaces → dashes),
the catalogs live here once, and the page routes resolve slugs → the
INTERNAL ids (the fragment endpoints/JS loaders keep their stable
underscore ids — no data-layer churn):

  - COMPANY_TABS        — /webui/company/{ticker}[/{tab}[/{sub}]]
  - MERCADO_FAMILIES   — /webui/mercado[/{family}[/{sub}]]
  - MACRO_SUBS         — /webui/macro[/{sub}]
  - TOOLS              — /webui/tools[/{tool}]
  - carteira levels    — /webui/carteira[/usuario/{id}|/conta/{id}]

The pre-2.0.1 URLs (the internal ids — /webui/company/PETR4/financials,
/webui/mercado, …) are ALIASES: the page routes 302 them to the
canonical slug so old bookmarks keep working.
"""
from __future__ import annotations

TABS: list[dict[str, str]] = [
    {"id": "dashboard", "href": "/webui",
     "icon": "🏠", "key": "nav.dashboard"},
    {"id": "carteira", "href": "/webui/carteira",
     "icon": "💼", "key": "nav.carteira"},
    {"id": "mercado", "href": "/webui/mercado",
     "icon": "📈", "key": "nav.mercado"},
    # [v2.2.0.9] 🏷️ Ticker — the Painel's ranking cards + the complete
    # per-category listings (Ações / BDR / ETF / FII) + the B3
    # Instruments.db search (right after Mercado, the same market data
    # neighborhood; EOD only — the page never touches the live chain).
    {"id": "ticker", "href": "/webui/ticker",
     "icon": "🏷️", "key": "nav.ticker"},
    # [1.0.0.69] 🧭 TENDÊNCIAS (the user's ask: "lets create new main
    # tab on menu Tendêcias - add emote to this as well - after 🏷️
    # Tickers"): the six market-trend surfaces that lived inside
    # 🏷️ Ticker → Extra's own query-string deep links — 💵 Preço ·
    # 🤝 Empréstimos · 🎛️ Opções · 🧮 Termo · 📈 Stock Future · 🌙
    # After Hours — each one a real URL now (/webui/tendencias/preco,
    # …/emprestimos, …/opcoes, …/termo, …/stock-future,
    # …/after-hours). The compass emote reads the tab's own job: where
    # the market points today. The old /webui/ticker/extra?sub=<id>
    # URLs 302 to the new paths (the URL contract's own bookmark
    # rule).
    {"id": "tendencias", "href": "/webui/tendencias",
     "icon": "🧭", "key": "nav.tendencias"},
    {"id": "macro", "href": "/webui/macro",
     "icon": "🌎", "key": "nav.macro"},
    {"id": "tools", "href": "/webui/tools",
     "icon": "🧰", "key": "nav.tools"},
    # [v2.2.0.6] sync + settings left the DEFAULT bar (the user's ask:
    # both surfaces now live in the right side panel — 🔄 Sincronização
    # and 🛠️ Global are panel sections; the PAGES stay reachable by
    # URL and re-addable via the ui.tabs setting). The ids stay in this
    # catalog so a stored ui.tabs that names them still renders them.
    {"id": "sync", "href": "/webui/sync",
     "icon": "🔄", "key": "nav.sync"},
    # [v2.2.0.6] the tab renamed itself after the panel section it
    # now mirrors: ⚙️ Configurações -> 🛠️ Global.
    {"id": "settings", "href": "/webui/settings",
     "icon": "🛠️", "key": "nav.settings"},
    # [1.0.0.65] THE 🤖 REVISÃO LLM TAB IS RETIRED (the user's own
    # rule: "it has nothing to do with project, its about the review
    # for the development, shouldnt be there" — a development-time
    # artifact had shipped inside the product's own navigation; the
    # review prompt lives in the RELEASE PAGE outside the app now,
    # and NO development-surface tab joins the drawer again unless
    # the user asks for one by name).
]

_TABS_BY_ID: dict[str, dict[str, str]] = {t["id"]: t for t in TABS}

# [v2.2.1.6] THE LEFT DRAWER — the ☰ Menu button's own (the
# primary pages). [v2.2.1.7] THE TAB BAR RETIRED (the user's ask: the
# drawer IS the primary navigation) — the ``ui.tabs`` setting now
# drives the DRAWER (order + visibility), so the Interface > Abas
# setting keeps its meaning one surface down.
# [1.0.0.24] THE REORDER (the user's ask: the order puts the market
# pages first-class) — Painel · Tickers · Ferramentas · Carteira ·
# Mercado · Macro. The two market-reading surfaces (🏷️ Tickers · 📈
# Mercado) read as the daily working set and open the drawer; the
# analysis surfaces (💼 Carteira · 🌎 Macro) follow; 🧰 Ferramentas sits
# third by the user's own placement (the comparison/screener pair is a
# daily driver too). The pills keep their icons/ids — only the order
# moved, so a stored ``ui.tabs`` that names the six still renders
# them all.
# [1.0.0.69] 🧭 Tendências joins right after 🏷️ Tickers (the user's
# own placement): the market-trend working set's second page. A stored
# ``ui.tabs`` from before this round upgrades through the settings
# service's virtual migration (the previous default joins
# _DEFAULT_UPGRADES — what the user never decided about rides the
# CURRENT default's position); a deliberately trimmed list keeps its
# choice (the .65 rule — no forced append).
DRAWER_TAB_IDS: list[str] = [
    "dashboard", "ticker", "tendencias", "tools", "carteira",
    "mercado", "macro",
]


def drawer_tabs(active_tab: str,
                configured: list[str] | None = None) -> list[dict[str, str]]:
    """Render-ready tabs for the ☰ left drawer.

    [v2.2.1.7] ``configured`` is the ``ui.tabs`` setting (ids, in
    order) — the tab bar that setting used to drive left the header
    this round, so the drawer carries it now: the order/visibility
    the user set keeps working, one surface down. Unknown ids drop
    (a typo must not render a dead link); a missing/emptied list
    falls back to the fixed six (DRAWER_TAB_IDS — hiding every page
    is not a state the shell supports). ``sync/settings`` stay
    reachable by URL/panel regardless (the drawer's own default
    never lists them, but a stored ui.tabs that names them renders
    them — the nav_tabs contract, kept).
    """
    ids = [i for i in (configured or []) if i in _TABS_BY_ID]
    if not ids:
        ids = list(DRAWER_TAB_IDS)
    # [1.0.0.65] the .45 forced-append is retired with the tab itself:
    # a stored ``ui.tabs`` that still names "review" drops silently
    # above (``review`` is no longer in ``_TABS_BY_ID`` — a retired
    # page must never render a dead link), and no successor tab gets
    # an append-all rule again (the .45 pattern bypassed the user's
    # own visibility choice — the user's rule this round retires).
    out: list[dict] = []
    for tid in ids:
        t = dict(_TABS_BY_ID[tid])
        t["active"] = tid == active_tab
        out.append(t)
    return out


def default_tab_ids() -> list[str]:
    """The schema default for ``ui.tabs`` — from the SAME list (no drift).

    [v2.2.0.6] sync + settings are HIDDEN BY DEFAULT (the side panel
    owns both surfaces now); the full catalog above still answers for
    stored lists that name them.
    """
    # [v2.2.0.9] ticker joins (right after mercado, its market-data
    # neighbor — the 🏷️ page's families mirror mercado's shell).
    # [1.0.0.24] THE REORDER (the user's ask — the market pages first):
    # the same six ids DRAWER_TAB_IDS carries, in the drawer's own new
    # order (dashboard, ticker, tools, carteira, mercado, macro). ONE
    # list both homes read, so the setting's default can never drift
    # from the bar the user opens.
    # [1.0.0.26] THE LITERAL IS GONE (z.ai's P3 — "ONE list" was two
    # hand-maintained copies with no equality pin): the default IS
    # DRAWER_TAB_IDS now, returned as a fresh list (the caller owns
    # its copy — a mutation of the schema default must never reach the
    # module constant).
    return list(DRAWER_TAB_IDS)


def nav_tabs(active_tab: str, configured: list[str] | None = None) -> list[dict]:
    """Render-ready tabs: configured order/visibility + the active flag.

    ``configured`` is the ``ui.tabs`` setting (ids, in order). Unknown
    ids are dropped (a typo must not render a dead tab); a missing or
    emptied list falls back to the default order (hiding every tab is
    not a state the shell supports — the Configurações tab itself would
    vanish with no way back but the URL).

    ``active`` is True only for the current page's tab (server-rendered
    full loads; the HTMX no-reload swaps re-sync it client-side in
    app.js's ``syncMainTabs()`` — the shell never re-renders).
    """
    ids = [i for i in (configured or []) if i in _TABS_BY_ID]
    if not ids:
        ids = default_tab_ids()
    out: list[dict] = []
    for tid in ids:
        t = dict(_TABS_BY_ID[tid])
        t["active"] = tid == active_tab
        out.append(t)
    return out


# ═══════════════════════════════════════════════════════════════════════════
# [WebUI 2.0.1] THE URL CONTRACT — sub-page catalogs (slugs ↔ internal ids)
# ═══════════════════════════════════════════════════════════════════════════
# Shape: {"id": <internal id>, "slug": <URL segment>, "label": <PT label>,
#         "subs": [{"id", "slug", "label"}, …]}. slugs are label-folded
# ASCII (no ç/é/ã — the user's rule); ids are the stable internal ids the
# fragment endpoints + JS loaders have always used.

# Company page tabs. Labels match the tab bar (company.html) exactly —
# the slug is the label folded (Visão Geral → visao-geral, Financeiro →
# financeiro, Informações Periódicas → informacoes-periodicas).
COMPANY_TABS: list[dict] = [
    {"id": "visao_geral", "slug": "visao-geral", "label": "Visão Geral",
     "subs": []},
    {"id": "preco", "slug": "preco", "label": "Preço",
     "subs": [
         {"id": "cotacao", "slug": "cotacao", "label": "Cotação"},
         {"id": "indicadores", "slug": "indicadores", "label": "Indicadores"},
         {"id": "volatilidade", "slug": "volatilidade", "label": "Volatilidade"},
         {"id": "volume", "slug": "volume", "label": "Volume"},
         {"id": "fibonacci", "slug": "fibonacci", "label": "Fibonacci"},
     ]},
    {"id": "financials", "slug": "financeiro", "label": "Financeiro",
     "subs": [
         {"id": "visao_geral", "slug": "visao-geral", "label": "Visão Geral"},
         # [v2.2.1.5] THE SUBTAB SPLIT (the user's ask — the Financeiro tab
         # took minutes to build everything at once): Visão Geral keeps
         # the TTM tables + the DRE waterfall; Trajetória owns the
         # 10y/8q series + DVA (its own Anual/Trimestral switch drives
         # every chart/table in it); Risco & Retorno owns the ratios
         # walk + WACC/DuPont/Altman. Each subtab asks its own scoped
         # payload (?view= — no more batch compute of engines a
         # subtab doesn't render).
         {"id": "trajetoria", "slug": "trajetoria", "label": "Trajetória"},
         {"id": "risco_retorno", "slug": "risco-retorno", "label": "Risco & Retorno"},
         {"id": "demonstracoes", "slug": "demonstracoes", "label": "Demonstrações"},
         # [v2.0.14] The user's ask: the Red Flags Contábeis table that
         # lived crammed at the bottom of the financeiro Visão Geral
         # becomes its own subtab (with full detail + explanations).
         {"id": "red_flags", "slug": "red-flags", "label": "Red Flags"},
     ]},
    {"id": "valuation", "slug": "valuation", "label": "Valuation",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "multiples", "slug": "multiplos", "label": "Múltiplos"},
         {"id": "intrinsic", "slug": "valor-intrinseco", "label": "Valor Intrínseco"},
         {"id": "fundamentals", "slug": "fundamentos", "label": "Fundamentos"},
         {"id": "all", "slug": "todas-as-metricas", "label": "Todas as métricas"},
         # [v2.0.14] The user's ask ("possibly create a valuation red
         # flag subtab as well") — the Financeiro's Red Flags read the
         # accounting identities; this one reads valuation/risk.
         {"id": "red_flags", "slug": "red-flags", "label": "Red Flags"},
     ]},
    {"id": "historical", "slug": "historico", "label": "Histórico",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         # [1.0.0.68] THE SLUG RENAME — the user's ask ("rename url
         # …/historico/valuation-5a to just valuation"): the period
         # bar made 5A one of three windows (1A/3A/5A), so the
         # hard-wired 5A left the slug AND the label; the old slug
         # rides the aliases list (the .24 dividendos pattern — the
         # bookmark 302s to the canonical URL, never a 404).
         {"id": "valuation", "slug": "valuation", "label": "Valuation",
          "aliases": ["valuation-5a"]},
         {"id": "profitability", "slug": "rentabilidade-e-crescimento",
          "label": "Rentabilidade e Crescimento"},
         {"id": "leverage", "slug": "alavancagem-e-risco",
          "label": "Alavancagem e Risco"},
     ]},
    {"id": "proventos", "slug": "proventos", "label": "Proventos",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "historico", "slug": "historico", "label": "Histórico"},
         {"id": "anual", "slug": "anual", "label": "Anual"},
         # [v2.0.20] the per-month counterpart (the user's ask) — the
         # deep link /webui/company/{tk}/proventos/mensal is a real URL.
         {"id": "mensal", "slug": "mensal", "label": "Mensal"},
     ]},
    {"id": "options", "slug": "opcoes", "label": "Opções",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "chain", "slug": "cadeia", "label": "Cadeia"},
         {"id": "activity", "slug": "volume-e-exercicios", "label": "Volume & Exercícios"},
         {"id": "iv", "slug": "vol-implicita", "label": "Vol. Implícita"},
         {"id": "positions", "slug": "posicoes", "label": "Posições"},
         # [v2.1.9] the user's workbook as a subtab — the daily composite
         # strike médio + razão + 20-pregões banda (the "Opções" sheet
         # of "PETR4 - 17.0": one row per day, the PM C composite —
         # the count-based simple PM is obsolete).
         {"id": "evolucao", "slug": "evolucao", "label": "Evolução"},
     ]},
    # [1.0.0.9] 🤝 Empréstimos — the securities-lending tab, the user's
    # own placement: "isnt in the Extra tab, place in the maiin company
    # tab after opções". The BDI 'Empréstimos de ativos' chapter's own
    # tab (the positions + contracts + taxas + the evolution chart).
    # [1.0.0.10] THE EXTRA SUBTAB RETIRED (the user's ask: "no need to
    # be in extra" — /webui/company/PGMN3/extra/emprestimos): the ONE
    # door is this main tab (the old deep link 302s to it in
    # routes/pages.py); /webui/ticker/extra keeps its pane (the same
    # extra:lending payload, two doors).
    # The tab only RENDERS when the ticker has lending data (the
    # honest-visibility rule — routes/pages.py's has_lending probe);
    # the deep link stays live either way.
    {"id": "emprestimos", "slug": "emprestimos", "label": "Empréstimos",
     "subs": []},
    # [v2.2.1.0] Extra — the NON-COMMON instruments tab (the user's
    # ask: "i want to add an Extra tab page, for non common situations
    # have subtabs, where we have from SctyCtgyNm STOCK FUTURE,
    # RECEIPTS, RIGHTS, WARRANT and Block Trading … also from SgmtNm
    # Equity Block Trading Lot"). The tab only RENDERS when the company
    # has instruments in any bucket (the capabilities probe — the
    # honest-visibility rule: not-common tabs hide when there is no
    # data, but the deep links stay live).
    {"id": "extra", "slug": "extra", "label": "Extra",
     "subs": [
         {"id": "stock_futures", "slug": "stock-future", "label": "Stock Future"},
         {"id": "receipts", "slug": "receipts", "label": "Receipts"},
         {"id": "rights", "slug": "rights", "label": "Rights"},
         {"id": "warrants", "slug": "warrants", "label": "Warrants"},
         {"id": "block_trading", "slug": "block-trading", "label": "Block Trading"},
         # [v2.2.1.3] the two non-catalog reads (the user's ask: "Termo
         # uses derivatives.db — the same source opções reads; After
         # Hours uses after_hours.db"): the termo book (EQUITY
         # FORWARD) and the after-market session's negócios.
         {"id": "termo", "slug": "termo", "label": "Termo"},
         {"id": "after_hours", "slug": "after-hours", "label": "After Hours"},
     ]},
    {"id": "shareholders", "slug": "acionistas", "label": "Acionistas",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "holders", "slug": "posicao-acionaria", "label": "Posição Acionária"},
         {"id": "free_float", "slug": "free-float", "label": "Free Float"},
         {"id": "equity", "slug": "estrutura-patrimonial", "label": "Estrutura Patrimonial"},
     ]},
    {"id": "insiders", "slug": "insiders", "label": "Insiders",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "transactions", "slug": "movimentacoes", "label": "Movimentações"},
         {"id": "by_role", "slug": "por-cargo", "label": "Por Cargo"},
         {"id": "by_tipo", "slug": "por-tipo", "label": "Por Tipo"},
         {"id": "by_ativo", "slug": "por-ativo", "label": "Por Ativo"},
         {"id": "monthly", "slug": "mensal", "label": "Mensal"},
     ]},
    {"id": "governance", "slug": "governanca", "label": "Governança",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "practices", "slug": "praticas", "label": "Práticas"},
     ]},
    {"id": "ipe", "slug": "informacoes-periodicas",
     "label": "Informações Periódicas", "subs": []},
]

# Mercado page families (mercado.html). The dividendos family DISPLAYS
# "Proventos" — the URL slug follows the label, the internal id keeps the
# data-family key.
MERCADO_FAMILIES: list[dict] = [
    {"id": "focus", "slug": "focus", "label": "Focus",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "inflacao", "slug": "inflacao", "label": "Inflação"},
         {"id": "atividade", "slug": "atividade", "label": "Atividade"},
         {"id": "juros", "slug": "juros", "label": "Juros"},
         {"id": "cambio", "slug": "cambio", "label": "Câmbio"},
         {"id": "externo", "slug": "setor-externo", "label": "Setor Externo"},
         {"id": "fiscal", "slug": "fiscal", "label": "Fiscal"},
     ]},
    {"id": "fluxo", "slug": "fluxo", "label": "Fluxo",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "mensal", "slug": "mensal", "label": "Mensal"},
         {"id": "anual", "slug": "anual", "label": "Anual"},
         {"id": "por_investidor", "slug": "por-investidor", "label": "Por Investidor"},
         # [1.0.0.24] THE FIFTH FLUXO SUB — Investidores moved in (the
         # user's ask: it is a Fluxo view — the BDI per-investor share
         # of the day's volume rides the same investor-type pair one
         # pill later: Fluxo reads the five types as the NET flow, this
         # sub reads the portal's own per-day snapshot as the
         # participation per side). The old family URLs 302 to this
         # sub in routes/pages.py (?date= preserved — the day picker's
         # own URL contract).
         {"id": "investidores", "slug": "investidores",
          "label": "Participação B3"},
     ]},
    # [1.0.0.40] THE TWO NEW FAMILIES (the user's ask this round —
    # "now that ddm seems to be working again we can add more
    # pages"): Fluxo Cambial (the /fluxo-cambial page) and Curvas
    # (the /curvas-de-juros page, read from the OFFICIAL ANBIMA
    # ETTJ — the page itself credits it). TEN families on the bar
    # now.
    {"id": "cambial", "slug": "cambial", "label": "Câmbio (fluxo)",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "semana", "slug": "semana", "label": "Semana"},
         {"id": "mes", "slug": "mes", "label": "Mês"},
         {"id": "ano", "slug": "ano", "label": "Ano"},
     ]},
    {"id": "curvas", "slug": "curvas", "label": "Curvas",
     "subs": [
         {"id": "prefixada", "slug": "prefixada", "label": "Prefixada"},
         {"id": "ipca_mais", "slug": "ipca-mais", "label": "IPCA+"},
         {"id": "implicita", "slug": "inflacao-implicita",
          "label": "Inflação Implícita"},
     ]},
    {"id": "indices", "slug": "indices", "label": "Índices",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "ibov", "slug": "ibov", "label": "IBOV"},
         {"id": "smll", "slug": "smll", "label": "SMLL"},
         {"id": "bdrx", "slug": "bdrx", "label": "BDRX"},
         {"id": "ifix", "slug": "ifix", "label": "IFIX"},
         {"id": "idiv", "slug": "idiv", "label": "IDIV"},
         # [1.0.0.62] ITAG's OWN SUB — the .61 round activated the
         # SYNC (INDEX_CATALOG active=True) but no page leg followed:
         # no nav sub, no service method, no adapter — the user's
         # "asked you last round and you didnt add" was exact. The
         # full leg lands now.
         {"id": "itag", "slug": "itag", "label": "ITAG"},
     ]},
    {"id": "inflacao", "slug": "inflacao", "label": "Inflação",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "igpm", "slug": "igp-m", "label": "IGP-M"},
         {"id": "ipca", "slug": "ipca", "label": "IPCA"},
         {"id": "inpc", "slug": "inpc", "label": "INPC"},
     ]},
    {"id": "juros", "slug": "juros", "label": "Juros",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "selic", "slug": "selic", "label": "Selic"},
         {"id": "meta_selic", "slug": "meta-selic", "label": "Meta Selic"},
         {"id": "cdi", "slug": "cdi", "label": "CDI"},
     ]},
    {"id": "poupanca", "slug": "poupanca", "label": "Poupança",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "poupanca", "slug": "poupanca", "label": "Poupança"},
     ]},
    {"id": "acoes", "slug": "acoes", "label": "Ações",
     "subs": [
         {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
         {"id": "evolucao", "slug": "evolucao", "label": "Evolução"},
     ]},
    {"id": "dividendos", "slug": "proventos", "label": "Proventos",
     "subs": [
         # [1.0.0.24] THE CLASS SPLIT, PART ONE — the overview subtab
         # renamed itself "B3" (the slug follows the label, the user's
         # own rule); the OLD slug rides the aliases list so the
         # /webui/mercado/proventos/visao-geral bookmark 302s to b3
         # (the URL contract's legacy pattern). bdrs/empresas/calendario
         # keep their slugs; the two aggregation subtabs take ?classe=.
         {"id": "overview", "slug": "b3", "label": "B3",
          "aliases": ["visao-geral"]},
         {"id": "bdrs", "slug": "bdrs", "label": "BDRs"},
         {"id": "empresas", "slug": "por-empresa", "label": "Por Empresa"},
         {"id": "calendario", "slug": "calendario", "label": "Calendário"},
     ]},
    # [1.0.0.24] THE INVESTIDORES FAMILY RETIRED — the SharesInvesVolum
    # surface moved INTO Fluxo as its fifth sub ({"id": "investidores",
    # "label": "Participação B3"} — see the fluxo entry above; the user's
    # ask: Investidores is a Fluxo view). EIGHT families again (the
    # DDM-scrape eight the v2.0.8 grid was built for): the old family
    # URLs 302 to /webui/mercado/fluxo/investidores in routes/pages.py,
    # ?date= preserved, and the investidores:overview adapter key
    # answers as an alias of fluxo:investidores (registry.py).
]

# [v2.2.0.9] Ticker page families (ticker.html) — a plain id list: the
# slug IS the id (no label-folding needed — acoes/bdr/etf/fii/busca
# are already accent-free lowercase ASCII). The four category families
# (Ações / BDR / ETF / FII — the Painel's ranking cards + the complete
# per-category listing, EOD only) + the 🔍 Busca pane (the B3
# Instruments.db catalog search by MktNm / SctyCtgyNm / SgmtNm).
TICKER_FAMILIES: list[str] = ["acoes", "bdr", "etf", "fii", "extra", "busca"]

# [1.0.0.69] 🧭 TENDÊNCIAS — the six market-trend subtabs that moved
# out of 🏷️ Ticker → Extra (the user's ask: "i want to move this tabs
# 💵 Preço · 🤝 Empréstimos · 🎛️ Opções · 🧮 Termo · 📈 Stock Future ·
# 🌙 After Hours — thats the order i want them to be displayed" +
# "update the URLs for those subtabs as well"). The ids are the
# STABLE internal ids the Extra family's fragment endpoint and JS
# loaders have always used (preco · lending · options · termo ·
# stock_futures · after_hours — no data-layer churn); the slugs are
# the label-folded ASCII URL segments (the URL contract's own rule).
TENDENCIAS_SUBS: list[dict] = [
    {"id": "preco", "slug": "preco", "label": "💵 Preço"},
    {"id": "lending", "slug": "emprestimos", "label": "🤝 Empréstimos"},
    {"id": "options", "slug": "opcoes", "label": "🎛️ Opções"},
    {"id": "termo", "slug": "termo", "label": "🧮 Termo"},
    {"id": "stock_futures", "slug": "stock-future", "label": "📈 Stock Future"},
    {"id": "after_hours", "slug": "after-hours", "label": "🌙 After Hours"},
]
_TENDENCIAS_BY_KEY: dict[str, dict] = {}
for _t in TENDENCIAS_SUBS:
    for _k in {_t["slug"], _t["id"], _t["slug"].replace("-", "_")}:
        _TENDENCIAS_BY_KEY.setdefault(_k, _t)


def tendencias_sub_from_slug(slug: str) -> dict | None:
    """Resolve a tendencias URL segment → the sub entry (the company
    resolver's triple: slug · internal id · underscore form —
    ``/webui/tendencias/stock-future`` and ``…/stock_futures`` both
    land on the 📈 Stock Future pane; unknown/empty answers None so
    the page route 302s to /webui/tendencias, the mercado route's own
    convention)."""
    if not slug:
        return None
    return _TENDENCIAS_BY_KEY.get(slug.strip().lower())


# [1.0.0.70] THE TWO MERCADO-STYLE FAMILIES THAT MOVED IN — the
# user's ask: "move Ações and Proventos from /webui/mercado to new
# tab /webui/tendencias also add emotes to them … place them after
# 💵 Preço". Both are MERCADO-page families (the KPI/section
# machinery the six Extra-family panes do not own), so they render
# through mercado.html under the tendencias host (the pill bar + the
# header answer the tendencias set); the old /webui/mercado/… URLs
# 302 here (the URL contract's own bookmark rule). The slugs stay
# the families' own (acoes · proventos → the dividendos family).
TENDENCIAS_MERCADO_FAMILIES: dict[str, str] = {
    "acoes": "acoes",
    "proventos": "dividendos",
}


def tendencias_mercado_family(slug: str) -> str | None:
    """Resolve a tendencias URL segment that names a MOVED mercado
    family → the family id (acoes · proventos → dividendos); None
    for anything else (the six Extra-family subs own their own
    resolver)."""
    if not slug:
        return None
    return TENDENCIAS_MERCADO_FAMILIES.get(slug.strip().lower())


def tendencias_href(sub_id: str, arg: str = "") -> str:
    """The sub's canonical URL — /webui/tendencias/{slug}[/{arg}] (the
    💵 windows and the 🌙 per-paper deep link ride the second
    segment: /tendencias/preco/4 · /tendencias/after-hours/PETR4)."""
    t = _TENDENCIAS_BY_KEY.get((sub_id or "").strip().lower()) \
        or _TENDENCIAS_BY_KEY.get((sub_id or "").split(":", 1)[0].strip().lower())
    if not t:
        return "/webui/tendencias"
    out = f"/webui/tendencias/{t['slug']}"
    if (arg or "").strip():
        out += "/" + arg.strip()
    return out

# Macro page subtabs (macro.html).
MACRO_SUBS: list[dict] = [
    {"id": "overview", "slug": "visao-geral", "label": "Visão Geral"},
    {"id": "juros", "slug": "juros", "label": "Juros"},
    {"id": "inflacao", "slug": "inflacao", "label": "Inflação"},
    {"id": "cambio", "slug": "cambio", "label": "Câmbio"},
    {"id": "atividade", "slug": "atividade", "label": "Atividade"},
    {"id": "retorno_real", "slug": "retorno-real", "label": "Retorno Real"},
    # [v2.2.0.10] THE FOCUS SPLIT (the user's ask: "create subtabs
    # IPCA, Selic, Câmbio and move each set of charts and tables to
    # its specific subtab") — three pills where one rode; the legacy
    # 'focus' entry stays (no pill points at it) so the old
    # /webui/macro/expectativas-focus bookmark still renders.
    {"id": "focus_ipca", "slug": "focus-ipca", "label": "Focus IPCA"},
    {"id": "focus_selic", "slug": "focus-selic", "label": "Focus Selic"},
    {"id": "focus_cambio", "slug": "focus-cambio", "label": "Focus Câmbio"},
    {"id": "focus", "slug": "expectativas-focus", "label": "Expectativas Focus"},
    {"id": "curva", "slug": "curva-de-juros", "label": "Curva de Juros"},
]

# Ferramentas page tools (tools.html).
TOOLS: list[dict] = [
    {"id": "comparacao", "slug": "comparacao", "label": "Comparação"},
    {"id": "screener", "slug": "screener", "label": "Screener"},
    {"id": "backtest", "slug": "backtest", "label": "Backtest"},
    # [v2.1.7] the ativos × macro correlation matrix (openai's v2.1.1
    # pick — the user's call: "this one, i actually belive should go to
    # 🧰 Ferramentas").
    {"id": "correlacao", "slug": "correlacao", "label": "Correlação"},
]


def _by(entry_list: list[dict], key: str) -> dict:
    return {e[key]: e for e in entry_list}


_COMPANY_BY_ID = _by(COMPANY_TABS, "id")
_COMPANY_BY_SLUG = _by(COMPANY_TABS, "slug")
_MERCADO_BY_ID = _by(MERCADO_FAMILIES, "id")
_MERCADO_BY_SLUG = _by(MERCADO_FAMILIES, "slug")
_MACRO_BY_ID = _by(MACRO_SUBS, "id")
_MACRO_BY_SLUG = _by(MACRO_SUBS, "slug")
_TOOLS_BY_ID = _by(TOOLS, "id")
_TOOLS_BY_SLUG = _by(TOOLS, "slug")


def company_tab_from_slug(slug: str) -> dict | None:
    """URL slug (or legacy internal id) → the company tab entry (or None).

    Legacy ids (``financials``, ``options``, ``ipe``, the underscore
    forms, …) resolve too — the page route 302s them to the canonical
    slug so pre-2.0.1 bookmarks keep working.
    """
    if not slug:
        return None
    s = slug.strip().lower()
    return (_COMPANY_BY_SLUG.get(s) or _COMPANY_BY_ID.get(s)
            or _COMPANY_BY_ID.get(s.replace("-", "_")))


def company_sub_from_slug(tab_id: str, sub_slug: str) -> dict | None:
    """Subtab slug (or legacy id) → the sub entry within a tab (or None).

    [1.0.0.68] ALIASES — the mercado resolver's own pattern, joined
    by the company resolver: a sub may carry an "aliases" list (the
    histórico valuation's old valuation-5a slug, e.g.) and every
    alias resolves to the entry too; the page route then 302s the
    alias to the canonical slug (a bookmark never breaks).
    """
    tab = _COMPANY_BY_ID.get(tab_id)
    if not tab or not sub_slug:
        return None
    s = str(sub_slug).strip().lower()
    by_slug = _by(tab["subs"], "slug")
    by_id = _by(tab["subs"], "id")
    hit = (by_slug.get(s) or by_id.get(s)
           or by_id.get(s.replace("-", "_")))
    if hit:
        return hit
    for sub in tab["subs"]:
        if s in (sub.get("aliases") or []):
            return sub
    return None


def company_href(ticker: str, tab_id: str | None = None,
                 sub_id: str | None = None) -> str:
    """The canonical company URL — /webui/company/T[/tab][/sub].

    The Visão Geral tab has NO slug segment (it IS the company root —
    ``/webui/company/PETR4``), every other tab adds its slug, a subtab
    adds its own (slug-based; unknown ids fall back to the tab/root).
    """
    base = f"/webui/company/{(ticker or '').upper()}"
    tab = _COMPANY_BY_ID.get(tab_id or "")
    if not tab:
        return base
    url = base if tab["id"] == "visao_geral" else f"{base}/{tab['slug']}"
    if sub_id and tab.get("subs"):
        sub = _by(tab["subs"], "id").get(sub_id)
        if sub:
            url = f"{base}/{tab['slug']}/{sub['slug']}"
    return url


def mercado_family_from_slug(slug: str) -> dict | None:
    """URL slug (or legacy id) → the mercado family entry (or None)."""
    if not slug:
        return None
    s = slug.strip().lower()
    return (_MERCADO_BY_SLUG.get(s) or _MERCADO_BY_ID.get(s)
            or _MERCADO_BY_ID.get(s.replace("-", "_")))


def mercado_sub_from_slug(family_id: str, sub_slug: str) -> dict | None:
    """Subtab slug (or legacy id) → the sub entry within a family.

    [1.0.0.24] ALIASES — a sub may carry an "aliases" list (the
    dividendos overview's old visao-geral slug, e.g.) and every alias
    resolves to the entry too; the page route then 302s the alias to
    the canonical slug (the URL contract's legacy pattern — a
    bookmark never breaks, it just lands on the new URL).
    """
    fam = _MERCADO_BY_ID.get(family_id)
    if not fam or not sub_slug:
        return None
    s = str(sub_slug).strip().lower()
    by_slug = _by(fam["subs"], "slug")
    by_id = _by(fam["subs"], "id")
    hit = (by_slug.get(s) or by_id.get(s)
           or by_id.get(s.replace("-", "_")))
    if hit:
        return hit
    for sub in fam["subs"]:
        if s in (sub.get("aliases") or []):
            return sub
    return None


def macro_sub_from_slug(slug: str) -> dict | None:
    """URL slug (or legacy id) → the macro subtab entry (or None)."""
    if not slug:
        return None
    s = slug.strip().lower()
    return (_MACRO_BY_SLUG.get(s) or _MACRO_BY_ID.get(s)
            or _MACRO_BY_ID.get(s.replace("-", "_")))


def tool_from_slug(slug: str) -> dict | None:
    """URL slug (or legacy id) → the Ferramentas tool entry (or None)."""
    if not slug:
        return None
    s = slug.strip().lower()
    return (_TOOLS_BY_SLUG.get(s) or _TOOLS_BY_ID.get(s)
            or _TOOLS_BY_ID.get(s.replace("-", "_")))


def ticker_family_from_slug(slug: str) -> str:
    """[v2.2.0.9] URL slug → the Ticker page family (or "" when unknown).

    The ticker families' slugs ARE the ids (TICKER_FAMILIES — no
    label-folding needed), so the resolver is a membership check on the
    lowercased/trimmed slug; "" lets the page route 302 to /webui/ticker
    (a typo must land somewhere usable, never a 404).
    """
    if not slug:
        return ""
    s = slug.strip().lower()
    return s if s in TICKER_FAMILIES else ""


# [WebUI v2.0.2] nav_catalog — the slug catalogs as ONE JSON island for
# app.js's client-side navigation (deepNavApply/navResolve in app.js). The
# subtab/family pills are CLIENT-SIDE switches now (the toolsFamilyNav
# pattern — the 2.0.1 fragment/full-page re-fetch per click was the
# "calculating everything everytime" regression), so the client must
# resolve URL → internal ids WITHOUT duplicating the slug tables: this
# dict renders into base.html (#nav-catalog) and both sides read the ONE
# home. Every key form resolves (slug, legacy internal id, and the
# underscore form — the same triple company_tab_from_slug accepts).
# STILL IMPORTS NOTHING (the frozen boundary row set unchanged).
def nav_catalog() -> dict:
    """{company, mercado, macro} → the id-resolving island payload."""
    def _keys(entry: dict) -> list[str]:
        ks = [entry["slug"], entry["id"]]
        underscore = entry["slug"].replace("-", "_")
        if underscore not in ks:
            ks.append(underscore)
        # [1.0.0.24] THE ALIASES — a sub's "aliases" list resolves
        # client-side too (navResolve reads this island): the
        # dividendos overview's old visao-geral slug must deep-apply
        # to the SAME sub id the server-side resolver answers, or a
        # popstate on the old URL would boot the default sub.
        for alias in entry.get("aliases") or []:
            if alias not in ks:
                ks.append(alias)
        return ks

    company: dict[str, dict] = {}
    for tab in COMPANY_TABS:
        if tab["id"] == "visao_geral":
            continue  # the company root — no slug segment
        subs: dict[str, str] = {}
        for sub in tab["subs"]:
            for key in _keys(sub):
                subs[key] = sub["id"]
        entry = {
            "id": tab["id"],
            "default": tab["subs"][0]["id"] if tab["subs"] else "",
            "subs": subs,
        }
        for key in _keys(tab):
            company[key] = entry

    mercado: dict[str, dict] = {}
    for fam in MERCADO_FAMILIES:
        subs = {}
        for sub in fam["subs"]:
            for key in _keys(sub):
                subs[key] = sub["id"]
        # [1.0.0.42] THE DEFAULT IS THE FAMILY'S OWN FIRST SUB, not a
        # hardcoded "overview" (the user's report: clicking the Curvas
        # tab left the pane BLANK until F5): the client-side nav reads
        # this default for the bare family URL (/webui/mercado/curvas),
        # and curvas has NO overview sub — the server route redirects
        # to prefixada (the 1.0.0.41 fix), the client-side navResolve
        # now answers the same. Every overview-first family is
        # unchanged (their first sub IS overview).
        entry = {"id": fam["id"],
                 "default": (fam["subs"][0]["id"]
                             if fam["subs"] else "overview"),
                 "subs": subs}
        for key in _keys(fam):
            mercado[key] = entry

    macro: dict[str, str] = {}
    for sub in MACRO_SUBS:
        for key in _keys(sub):
            macro[key] = sub["id"]

    return {"company": company, "mercado": mercado, "macro": macro}

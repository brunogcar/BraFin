"""webui/services/mercado/investidores.py — Mercado page / Investidores family data
service (B3 BDI).

[1.0.0.19] The Investidores family of the ``/webui/mercado`` page — the
SharesInvesVolum SURFACE, the user's own BDI pick (quoted): "a
participação por investidor no Mercado … o volume por tipo de investidor
— um dado que NENHUMA fonte atual do repo tem. Alimenta o item aberto
'participação por tipo de investidor' (hoje só o FRE por empresa); aqui
é o MERCADO inteiro, todo pregão." The house rule made it a card:
"fonte sem superfície não entra — a card É a superfície" — this service
is what let the b3-api-investor-volume source into the repo.

Ninth family of the Mercado page (focus v1.12, fluxo v1.13, índices
v1.14, inflação v1.15, juros v1.16, ações v1.17, proventos v1.18,
poupança v1.23), closing the pill bar after Proventos: the BDI
market-size newcomer, after the eight DDM-scrape families. The
investor-type PAIR lives one pill earlier — Fluxo reads the same five
types through the DDM scrape as a NET FLOW (compras − vendas, one line
per type); this family reads the portal's own per-day snapshot as the
SHARE (a fatia de cada tipo no volume TOTAL do pregão — compras e
vendas, o número que responde "quem move este mercado?").

The data grain (live-verified 2026-12-19 by the data task): 5 rows per
pregão, one per investor type — Institucionais · Instituições
Financeiras · Investidor Estrangeiro · Investidores Individuais ·
Outros. B3's own column names are the family's ODD NAMING (the portal
reuses column ids across tables); the semantics pinned here:

  TckrSymb  the investor TYPE (the portal reuses the ticker column)
  Purchase  compras — the R$ buy financial volume
  Sales     particip. compras (%) — Purchase's share of the day's TOTAL
            turnover (compras + vendas; Purchase/737M ≈ 13,48% on the
            verified day — the name says "Sales", the number is a %)
  Partmil   vendas — the R$ sell financial volume
  PartPer   particip. vendas (%) — Partmil's share of the same total

The surface renames every column by what it IS (the task's own table:
tipo de investidor · compras (R$) · vendas (R$) · particip. compras (%)
· particip. vendas (%)) and pins the odd naming in a note — the user
reading the source's own page would otherwise read "Sales 13,48" as
thirteen reais of sales.

Single-sub family — the DAY is the view. The reader owns the
one-snapshot contract (``date`` honored exactly when given, max(RptDt)
otherwise — one honest pregão per render, never a per-day query fan);
the ``dates`` list is the MENU: the collapsed "Pregões sincronizados"
table below the day's reads links each pregão through
``/webui/mercado/investidores?date=YYYY-MM-DD`` (the deep-link query
param the page route forwards and the pane's fetch rides — newest by
default, a picked day stays in the URL for the bookmark).

Every method returns the v1.7 FLAT contract payload
(``{"status": "ok", "kpis"?, "sections"}``) and renders through the
SAME generic renderer as every family (valKpisHtml + valSectionsHtml +
mountValCharts in app.js — the mercadoLoader factory loads the pane;
the family's seat at bootPageTabs' fns table is its ONLY client code,
no ninth window.load* global: the js_bundle top-name pin owns the
count).

Data layer = the SAME query engine the skill's own surface would run
(read-only; no SQL duplication in the WebUI):
  - ``data_sources.b3.api.query_engine.investor_volume`` (database/b3/
    investor_volume.db — the BDI SharesInvesVolum per-day snapshot)

Formatting = the page's own homes: ``webui/services/_fmt.py``
(``brl_compact`` "R$ 99,4 mi" + the full ``brl2`` in the tooltip,
``pct`` "13,48%", ``fmt_date`` dd/mm/yyyy) and the Fluxo family's own
investor-type palette (``webui/services/mercado/fluxo.py`` ``_INVESTORS`` —
the SAME type wears the SAME color in both families: Estrangeiro blue
in the Fluxo lines AND in this family's doughnut; one definition, no
forked colors).

Degradation: missing db / empty day / a picked day the fonte never
retained → PT-BR ``_error`` naming the ``b3-api-investor-volume``
source exactly as the Sincronização page lists it (the honest empty
state that names WHAT to sync).

Data conventions (the v1.8 fix1 / v1.9–v1.13 lineage):
  - Table dates dd/mm/yyyy; every number a PRE-FORMATTED PT-BR string
    — the client only colorizes.
  - The day's rows keep the PORTAL'S OWN ORDER (the reader's verbatim
    convention — Institucionais first on the verified day).
"""
from __future__ import annotations

from typing import Any

from webui.adapters.contract import (
    chart_section,
    error_payload,
    kpi,
    table_section,
)

# ── the data layer (single source of truth — the same reader the skill's
#    surface runs; no SQL duplication in the WebUI) ─────────────────────────
from data_sources.b3.api.query_engine import investor_volume as _investor_volume

# ── the page's own formatters (webui/services/_fmt.py — the ONE home) ──────
from webui.services._fmt import (
    brl2 as _brl2,
    brl_compact as _brl_compact,
    fmt_date as _fmt_date,
    pct as _pct,
)

# ── the investor-type palette (the Fluxo family's own home — the same
#    five types, the same colors in both families; no forked palette) ──────
from webui.services.mercado.fluxo import _INVESTORS as _FLUXO_INVESTORS

_FLUXO_COLOR = {col: color for col, _label, color in _FLUXO_INVESTORS}
_GRAY = "#94a3b8"   # an unknown type — the neutral slice, never invented data

_BDI_TYPE_COLOR = {
    "Institucionais": _FLUXO_COLOR.get("institucional", _GRAY),
    "Instituições Financeiras":
        _FLUXO_COLOR.get("inst_financeira", _GRAY),
    "Investidor Estrangeiro": _FLUXO_COLOR.get("estrangeiro", _GRAY),
    "Investidores Individuais": _FLUXO_COLOR.get("pessoa_fisica", _GRAY),
    "Outros": _FLUXO_COLOR.get("outros", _GRAY),
}

_ERR = (
    "Participação por investidor indisponível — sincronize a fonte "
    "b3-api-investor-volume (BDI — participação por investidor no "
    "pregão) na página Sincronização."
)
_ERR_EMPTY = (
    "Nenhum pregão retido — a fonte b3-api-investor-volume sincronizou "
    "sem pregões. Rode a sincronização novamente na página "
    "Sincronização."
)


# ── helpers ─────────────────────────────────────────────────────────────────
def _empty_state(data: dict[str, Any]) -> str:
    """The honest PT-BR empty state for every non-ok reader answer.

    The one that names the fonte (not_synced / an engine error) follows
    the Fluxo family's own voice; an EMPTY table and a picked day the
    fonte never retained get their own honest wording (the dates the
    fonte DOES retain are disclosed — the menu still exists).
    """
    if data.get("status") == "not_found":
        dates = data.get("dates") or []
        span = ""
        if len(dates) >= 2:
            span = (f" — os pregões retidos vão de {_fmt_date(dates[0])} "
                    f"a {_fmt_date(dates[-1])}")
        elif len(dates) == 1:
            span = f" — o único pregão retido é {_fmt_date(dates[0])}"
        picked = data.get("requested_date") or ""
        if picked:
            return ("Sem participação por investidor para o pregão "
                    f"{_fmt_date(picked) or picked}{span}. Sem a data na "
                    "URL, a página abre no pregão mais recente.")
        return _ERR_EMPTY
    return _ERR


def _sum(rows: list[dict[str, Any]], field: str) -> float | None:
    """Sum one volume column over the day's rows (None-safe)."""
    vals = [r.get(field) for r in rows if r.get(field) is not None]
    return sum(vals) if vals else None


def _vol_cell(v: float | None) -> Any:
    """An R$ volume cell — compact at a glance, the full value on hover
    (the liquidity-volume scale: a 10-digit plain BRL reads nothing at a
    glance, the compact form hides the precision the tooltip keeps)."""
    if v is None:
        return "-"
    return {"text": _brl_compact(v), "tooltip": _brl2(v)}


def _share_cell(v: float | None) -> str:
    """A participation cell — '13,48%' (the honest dash when missing)."""
    return _pct(v)


def _top(rows: list[dict[str, Any]], field: str) -> dict[str, Any] | None:
    """The row carrying the day's largest participation on one side."""
    candidates = [r for r in rows if r.get(field) is not None]
    if not candidates:
        return None
    return max(candidates, key=lambda r: r[field])


# ── service ─────────────────────────────────────────────────────────────────
class InvestidoresService:
    """Mercado page / Investidores family — the day's payload (FLAT).

    One method, one pregão: the registry's ``(ticker, **params)``
    dispatch contract (the family is market-wide — the ticker slot
    reads "" and stays unused, the macro families' zero-arg shape plus
    the ``date`` param the day picker rides).
    """

    def overview(self, ticker: str = "", date: str = "") -> dict[str, Any]:
        """Quem move o pregão — a fatia de cada tipo de investidor.

        KPIs (o pregão + os volumes + o líder de cada lado) → o
        DOUGHNUT da participação no volume total (compras + vendas de
        cada tipo — a soma que responde "quem é este mercado?") → a
        tabela do dia (compras/vendas R$ + as duas participações) → o
        menu de pregões (o seletor de dia, colapsado).
        """
        try:
            data = _investor_volume(date)
        except Exception:
            return error_payload("", _ERR)
        if data.get("status") != "ok":
            return error_payload("", _empty_state(data))

        rows: list[dict[str, Any]] = data.get("rows") or []
        dates: list[str] = data.get("dates") or []
        day: str = data.get("date") or ""

        tot_buy = _sum(rows, "Purchase")
        tot_sell = _sum(rows, "Partmil")
        total = (None if (tot_buy is None and tot_sell is None)
                 else (tot_buy or 0.0) + (tot_sell or 0.0))
        top_buy = _top(rows, "Sales")
        top_sell = _top(rows, "PartPer")

        kpis: list[dict[str, Any]] = [
            kpi("Pregão", _fmt_date(day) or "-",
                f"O pregão exibido — {len(dates)} retidos pela fonte "
                "b3-api-investor-volume, o mais recente por padrão. A "
                "tabela 'Pregões sincronizados' abaixo escolhe o dia "
                "(?date=YYYY-MM-DD na URL abre um pregão direto)."),
            # [1.0.0.20] THE BILATERAL NAME (openai's review on
            # 1.0.0.19): "Volume total" read as single-count turnover,
            # but the basis is compras + vendas — every trade rides a
            # buyer's purchase AND a seller's sale (bilateral gross).
            # The label now names its own basis; the tooltip keeps the
            # full story (the two participações divide this one total).
            kpi("Volume bilateral (R$)", _brl_compact(total),
                "Compras + vendas de todos os tipos no pregão — o volume "
                "BRUTO bilateral (cada negócio conta o lado compra E o "
                "lado venda), o denominador das duas participações (a "
                "fatia de cada tipo é o seu lado sobre ESTE total)."),
            kpi("Compras (R$)", _brl_compact(tot_buy),
                "Somatório do volume financeiro de compras dos cinco "
                "tipos de investidor no pregão."),
            kpi("Vendas (R$)", _brl_compact(tot_sell),
                "Somatório do volume financeiro de vendas dos cinco "
                "tipos de investidor no pregão."),
            kpi(
                "Maior comprador",
                (f"{top_buy['TckrSymb']} · {_pct(top_buy['Sales'])}"
                 if top_buy else "-"),
                ("O tipo com a maior participação nas compras do pregão"
                 + (f" — o maior vendedor: {top_sell['TckrSymb']} · "
                    f"{_pct(top_sell['PartPer'])}."
                    if top_sell else "."))),
        ]

        # Chart — the participation doughnut: the SHARE of each type in
        # the day's TOTAL turnover (the two portal %s summed: a type
        # buying 13,48% and selling 12,51% moves 25,99% of the pregão).
        # The five slices are readable at once (the Índices ring's
        # top-15 problem is a 78-slice one) and each wears the Fluxo
        # family's own color for the same type.
        labels = [r["TckrSymb"] for r in rows]
        share = [round((r.get("Sales") or 0.0) + (r.get("PartPer") or 0.0),
                       2) for r in rows]
        cd: dict[str, Any] = {
            "type": "doughnut",
            "data": {"labels": labels, "datasets": [{
                "label": "Participação (%)",
                "data": share,
                "backgroundColor": [
                    _BDI_TYPE_COLOR.get(n, _GRAY) for n in labels],
                "borderWidth": 1,
            }]},
            "options": {
                "cutout": "45%",
                "plugins": {"legend": {"display": True}},
                "tooltipUnit": "%",
            },
        }
        chart = chart_section(
            f"Participação no volume do pregão — {_fmt_date(day)}",
            cd,
            description=(
                "A fatia de cada tipo de investidor no volume TOTAL do "
                "pregão — a participação nas compras somada à "
                "participação nas vendas (quem compra 13,48% e vende "
                "12,51% move 25,99% do dia). Institucionais · "
                "Instituições Financeiras · Investidor Estrangeiro · "
                "Investidores Individuais · Outros."
            ),
        )

        # Table — the day's five rows, the portal's own order.
        tbl_rows = [
            [
                r["TckrSymb"],
                _vol_cell(r.get("Purchase")),
                _vol_cell(r.get("Partmil")),
                _share_cell(r.get("Sales")),
                _share_cell(r.get("PartPer")),
            ]
            for r in rows
        ]
        tbl = table_section(
            f"O pregão de {_fmt_date(day)} — volume por tipo de investidor",
            ["Investidor", "Compras (R$)", "Vendas (R$)",
             "Particip. compras (%)", "Particip. vendas (%)"],
            tbl_rows,
            description=(
                "O volume financeiro de compras e vendas de cada tipo "
                "de investidor no pregão, e a participação de cada lado "
                "sobre o volume total do dia (compras + vendas de todos "
                "os tipos) — o mercado inteiro, todo pregão."
            ),
            note=("Fonte: b3-api-investor-volume (BDI SharesInvesVolum — "
                  "'Tipos de investidores' da B3). As colunas da fonte "
                  "têm nomes trocados: 'Sales' é a participação nas "
                  "compras (%) e 'Partmil' as vendas em R$ — aqui cada "
                  "coluna pelo que é."),
        )
        tbl["sortable"] = True

        # The day picker — the dates list is the menu. Newest first; the
        # pregão being shown stays plain (it IS the view), every other
        # day links its deep link (?date= rides the URL; the page boots
        # the pane with it). Collapsed: the menu is a means, not the read.
        picker_rows = []
        for d in reversed(dates):
            if d == day:
                picker_rows.append([{"text": _fmt_date(d) or d,
                                     "tooltip": "o pregão exibido"}])
            else:
                picker_rows.append([{
                    "text": _fmt_date(d) or d,
                    "link": f"/webui/mercado/investidores?date={d}",
                }])
        picker = table_section(
            f"Pregões sincronizados ({len(dates)})",
            ["Pregão"],
            picker_rows,
            description=(
                "O menu de dias — cada pregão retido pela fonte "
                "b3-api-investor-volume. Clique num dia para abri-lo (a "
                "URL carrega a data; o mais recente é o padrão)."
            ),
        )
        picker["collapsed"] = True

        out = {"status": "ok", "kpis": kpis,
               "sections": [chart, tbl, picker]}

        # [v2.0.9 lineage] the 🛰️ freshness line — the family's own
        # source stamp, the same try/except pattern every Mercado family
        # wears (never fatal: the line is a courtesy, not a contract).
        try:
            from webui.services.freshness import freshness_line
            from skills._freshness import get_freshness
            _fr = freshness_line(
                [{"label": "B3 Investidores",
                  "sync": "b3-api-investor-volume",
                  "last_obs": day or None,
                  "monthly": False}],
                get_freshness())
            if _fr:
                out["freshness"] = _fr
        except Exception:
            pass
        return out

"""webui/services/mercado/investidores.py — Mercado page / Fluxo family,
"Participação B3" sub data service (B3 BDI).

[1.0.0.19] The Investidores surface — the SharesInvesVolum read, the
user's own BDI pick (quoted): "a participação por investidor no
Mercado … o volume por tipo de investidor — um dado que NENHUMA fonte
atual do repo tem. Alimenta o item aberto 'participação por tipo de
investidor' (hoje só o FRE por empresa); aqui é o MERCADO inteiro, todo
pregão." The house rule made it a card: "fonte sem superfície não
entra — a card É a superfície" — this service is what let the
b3-api-investor-volume source into the repo.

[1.0.0.24] THE MOVE INTO FLUXO (the user's ask: Investidores is a
Fluxo view) — the ninth family retired and its single pane became
Fluxo's FIFTH sub, "Participação B3" (nav.py's fluxo entry;
/webui/mercado/fluxo/investidores — the OLD family URLs 302 there,
?date= preserved; the adapter's old key answers as an alias). The
investor-type PAIR reads one pill earlier still: Fluxo reads the same
five types through the DDM scrape as a NET FLOW (compras − vendas, one
line per type); this sub reads the portal's own per-day snapshot as
the SHARE (a fatia de cada tipo no volume do pregão — quem move este
mercado?).

The data grain (live-verified 2026-12-19 by the data task): 5 rows per
pregão, one per investor type — Institucionais · Instituições
Financeiras · Investidor Estrangeiro · Investidores Individuais ·
Outros. B3's own column names are the family's ODD NAMING (the portal
reuses column ids across tables); the semantics pinned here:

  TckrSymb  the investor TYPE (the portal reuses the ticker column)
  Purchase  compras — the R$-MIL buy financial volume ("Compras
            (R$) mil" in the portal's own column metadata; the display
            re-denominates ×1000 — [1.0.0.26])
  Sales     particip. compras (%) — Purchase's share of the day's
            BILATERAL total (compras + vendas; Purchase/737M ≈
            13,48% on the verified day — the name says "Sales", the
            number is a PERCENT of the buy side, never a volume)
  Partmil   vendas — the R$-MIL sell financial volume ("Vendas (R$)
            mil" — the 'mil' rides the column's own name)
  PartPer   particip. vendas (%) — Partmil's share of the same total

[1.0.0.24] THE PER-SIDE RECALCULATION — the portal's two % columns are
shares of the BILATERAL total, so each side sums to ~50% (13,48 + 1,46
+ 28,92 + 5,66 + 0,48 = 50,00 on the verified day), a number that
reads as "half the market is missing". The table's two Particip.
columns are RECALCULATED from the R$ volumes as REAL per-side
percentages — buy share = Purchase/ΣPurchase, sell share =
Partmil/ΣPartmil — so each column sums to 100% (the honest "fatia do
lado", not the portal's odd bilateral read); the raw percentages stay
pinned in the note below (the reader consulting the source's own page
would otherwise read "Sales 13,48" as thirteen reais of sales).

Single-pane sub — the DAY is the view. The reader owns the
one-snapshot contract (``date`` honored exactly when given, max(RptDt)
otherwise — one honest pregão per render, never a per-day query fan);
the ``dates`` list is the MENU: the collapsed "Pregões sincronizados"
table below the day's reads links each pregão through
``/webui/mercado/fluxo/investidores?date=YYYY-MM-DD`` (PANE_URL — the
deep-link query param the page route forwards and the pane's fetch
rides — newest by default, a picked day stays in the URL for the
bookmark).

Every method returns the v1.7 FLAT contract payload
(``{"status": "ok", "kpis"?, "sections"}``) and renders through the
SAME generic renderer as every family (valKpisHtml + valSectionsHtml +
mountValCharts in app.js — fluxo's own loadFluxoSubtab loads the pane
(mercadoLoader('fluxo'), the pane id tab-fluxo-investidores); the
family's seat at bootPageTabs' fns table is fluxo's own row, no ninth
window.load* global).

Data layer = the SAME query engine the skill's own surface would run
(read-only; no SQL duplication in the WebUI):
  - ``data_sources.b3.api.query_engine.investor_volume`` (database/b3/
    investor_volume.db — the BDI SharesInvesVolum per-day snapshot)

Formatting = the page's own homes: ``webui/services/_fmt.py``
(``brl_compact`` "R$ 99,4 mi" + the full ``brl2`` in the tooltip,
``pct`` "13,48%", ``fmt_date`` dd/mm/yyyy) and the Fluxo family's own
investor-type palette (``webui/services/mercado/fluxo.py``
``_INVESTORS`` — the SAME type wears the SAME color in both surfaces:
Estrangeiro blue in the Fluxo lines AND in this sub's doughnut; one
definition, no forked colors).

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

# [1.0.0.24] the pane's OWN deep-link home — the day picker links each
# pregão here (the [1.0.0.19] family URL 302s to it in routes/pages.py;
# the picker itself must point at the live pane, not the redirect).
PANE_URL = "/webui/mercado/fluxo/investidores"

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


def _side_share(value: float | None, side_total: float | None) -> float | None:
    """[1.0.0.24] The REAL per-side percentage — one side's volume over
    that SIDE's total (Purchase/ΣPurchase for buys, Partmil/ΣPartmil
    for sells), NOT the portal's own % columns (those divide by the
    BILATERAL total — each side sums to ~50% there). None-safe: a
    missing value or a missing/zero side total answers None (the
    honest "-" in the cell, never an invented 0%)."""
    if value is None or not side_total:
        return None
    try:
        return 100.0 * float(value) / float(side_total)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _net_cell(buy: float | None, sell: float | None) -> Any:
    """[1.0.0.24] The Líquido cell — compras − vendas per type, colored
    by its own sign (the Fluxo tables' val-pos/val-neg vocabulary): a
    positive net is a compra líquida (green), a negative one a venda
    líquida (red), a genuine zero stays plain, a missing side is the
    honest "-". Compact at a glance, the full signed value on hover."""
    if buy is None or sell is None:
        return "-"
    net = float(buy) - float(sell)
    if net == 0:
        return _brl2(net)
    sign = "+" if net > 0 else "-"
    text = sign + _brl_compact(abs(net))
    return {"text": text, "tooltip": ("+" if net > 0 else "−") + _brl2(abs(net)),
            "cls": "val-pos" if net > 0 else "val-neg"}


def _share_cell(v: float | None) -> str:
    """A participation cell — '13,48%' (the honest dash when missing)."""
    return _pct(v)


# ── service ─────────────────────────────────────────────────────────────────
class InvestidoresService:
    """Mercado page / Fluxo family — the "Participação B3" sub's day
    payload (FLAT).

    One method, one pregão: the registry's ``(ticker, **params)``
    dispatch contract (the surface is market-wide — the ticker slot
    reads "" and stays unused, the macro families' zero-arg shape plus
    the ``date`` param the day picker rides). [1.0.0.24] the registry
    key is ``fluxo:investidores`` (the OLD ``investidores:overview``
    answers as an alias — registry.py).
    """

    def overview(self, ticker: str = "", date: str = "") -> dict[str, Any]:
        """Quem move o pregão — a fatia de cada tipo de investidor.

        KPIs (o pregão + os volumes + o líder de cada lado, na
        participação REAL do lado) → o DOUGHNUT da participação no
        volume bilateral (compras + vendas de cada tipo em R$ — a soma
        dos dois lados) → a tabela do dia (compras/vendas R$ + o
        líquido + as duas participações por lado, cada coluna somando
        100%) → o menu de pregões (o seletor de dia, colapsado).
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

        # [1.0.0.26] THE R$ MIL → R$ DENOMINATION (z.ai's P1 on
        # 1.0.0.25): the portal's own column metadata names the unit —
        # Purchase is "Compras (R$) mil" / "Purchases (BRL) K", Partmil
        # "Vendas (R$) mil" — the raw values are R$ THOUSANDS, and the
        # column name Partmil itself carries the 'mil'. ONE
        # normalization right after the read — the db keeps the
        # portal's raw values, everything downstream (KPIs · doughnut ·
        # table · líquido · tooltips) rides the reais. The two % reads
        # divide by their own side's total, so they are unchanged by
        # construction (numerator and denominator scale together).
        # [1.0.0.27] COPY, NOT MUTATE (claude 1's P2-6 on the
        # 1.0.0.26 round): the loop used to rewrite the reader's row
        # dicts in place — safe today only because investor_volume()
        # answers fresh dicts and this service is the sole consumer,
        # but a second consumer of the raw rows would inherit the
        # scaled values (or a future memo would). The re-denomination
        # builds its OWN rows now; the query engine's contract
        # (raw R$ mil, documented at investor_volume itself) stays
        # untouched.
        # [1.0.0.28] THE UNIVERSE, SETTLED WITH THE PORTAL'S OWN DATA
        # (the 1.0.0.27 §16 pin failed at ratio 18.9 — the ground-truth
        # probe of 2026-12-23 settled why): the ×1000 is RIGHT (B3's
        # own column metadata above), but the table is the WHOLE
        # EXCHANGE, not the cash equity market — the column tooltips
        # say "Total que cada tipo de investidor gastou em compras de
        # ATIVOS" / "Em relação ao total de compras no MERCADO", and
        # the measured whole-exchange bilateral (×1000) ran 6.0-18.9×
        # the cotahist cash-only volume across six live pregões
        # (12-15→12-22), moving with the day's cash/derivatives mix.
        # The numbers look huge because the universe IS huge — the
        # old "Ibovespa alone traded R$ 26,4 bi" sanity argument
        # (12-18) compared an INDEX basket's cash print against a
        # whole-exchange bilateral: the wrong denominator, the right
        # conclusion. The page's copy names the universe everywhere
        # an R$ figure appears (the KPIs below), so "R$ 737,55 bi"
        # reads as what it is: todos os mercados da B3.
        def _scale_mil(row: dict) -> dict:
            out = dict(row)
            for _k in ("Purchase", "Partmil"):
                v = out.get(_k)
                if v is not None:
                    try:
                        out[_k] = float(v) * 1000.0
                    except (TypeError, ValueError):
                        pass
            return out

        rows = [_scale_mil(r) for r in rows]

        tot_buy = _sum(rows, "Purchase")
        tot_sell = _sum(rows, "Partmil")
        total = (None if (tot_buy is None and tot_sell is None)
                 else (tot_buy or 0.0) + (tot_sell or 0.0))
        # [1.0.0.24] THE PER-SIDE LEADERS — the KPI pair now reads the
        # REAL per-side share (the type's volume over its OWN side's
        # total — 57,85% of the BUYS on the verified day), not the
        # portal's bilateral % (the "Maior comprador" at 28,92% read
        # as "less than a third of a market he dominates").
        top_buy = max(
            (r for r in rows if r.get("Purchase") is not None
             and tot_buy),
            key=lambda r: r["Purchase"], default=None)
        top_sell = max(
            (r for r in rows if r.get("Partmil") is not None
             and tot_sell),
            key=lambda r: r["Partmil"], default=None)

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
            # [1.0.0.28] THE UNIVERSE IN THE COPY (the §16 probe's
            # verdict): the numbers are whole-exchange (todos os
            # mercados da B3 — ações à vista, fracionário, opções,
            # termo, direto e o complexo de derivativos), NOT the
            # cash equity market alone — the tooltip names the basis
            # so "R$ 737,55 bi" never reads as an equity-only figure.
            kpi("Volume bilateral (R$)", _brl_compact(total),
                "Compras + vendas de todos os tipos no pregão — o volume "
                "BRUTO bilateral (cada negócio conta o lado compra E o "
                "lado venda), a soma dos dois lados da tabela abaixo. A "
                "base é TODOS OS MERCADOS DA B3 (à vista, fracionário, "
                "opções, termo, direto e derivativos — a fonte mede "
                "compras e vendas de ATIVOS), não só o mercado à vista "
                "de ações: por isso o número é maior que o volume de "
                "ações do dia."),
            kpi("Compras (R$)", _brl_compact(tot_buy),
                "Somatório do volume financeiro de compras dos cinco "
                "tipos de investidor no pregão (todos os mercados da "
                "B3) — o denominador da coluna Particip. compras."),
            kpi("Vendas (R$)", _brl_compact(tot_sell),
                "Somatório do volume financeiro de vendas dos cinco "
                "tipos de investidor no pregão (todos os mercados da "
                "B3) — o denominador da coluna Particip. vendas."),
            kpi(
                "Maior comprador",
                (f"{top_buy['TckrSymb']} · "
                 f"{_pct(_side_share(top_buy['Purchase'], tot_buy))}"
                 if top_buy else "-"),
                ("A fatia do tipo nas COMPRAS do pregão (o volume dele ÷ "
                 "o total comprado — [1.0.0.24] o percentual por LADO, "
                 "não o do volume bilateral)"
                 + (f" — o maior vendedor: {top_sell['TckrSymb']} · "
                    f"{_pct(_side_share(top_sell['Partmil'], tot_sell))}."
                    if top_sell else "."))),
        ]

        # Chart — the participation doughnut, computed from the R$
        # AMOUNTS: each type's (compras + vendas) over the day's
        # bilateral total (both-side shares — a type buying R$ 99,4 bi
        # and selling R$ 92,3 bi moves 25,99% of a 737,5 bi pregão —
        # the R$ mil source re-denominated, [1.0.0.26]).
        # [1.0.0.24] the RECALCULATION: the old chart read the portal's
        # own two % columns summed — the same number, but the portal's
        # read would follow a resync's rounding; the R$ amounts are the
        # source of truth. The five slices are readable at once (the
        # Índices ring's top-15 problem is a 78-slice one) and each
        # wears the Fluxo family's own color for the same type.
        labels = [r["TckrSymb"] for r in rows]
        share = [round(100.0 * ((r.get("Purchase") or 0.0)
                                + (r.get("Partmil") or 0.0)) / total, 2)
                 if total else 0.0 for r in rows]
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
                "pregão — as compras somadas às vendas em R$ de cada tipo "
                "(quem compra R$ 99,4 bi e vende R$ 92,3 bi move 25,99% "
                "de um pregão de R$ 737,5 bi). A base é TODOS os "
                "mercados da B3 (à vista, derivativos e o resto — nunca "
                "um número só do mercado de ações). Institucionais · "
                "Instituições Financeiras · Investidor Estrangeiro · "
                "Investidores Individuais · Outros."
            ),
        )

        # Table — the day's five rows, the portal's own order, the
        # six-column read: Investidor | Compras | Vendas | Líquido |
        # Particip. compras | Particip. vendas. The two Particip.
        # columns are the RECALCULATED per-side shares (each sums to
        # 100% across the five types); the note pins the odd naming
        # and the recalculation.
        tbl_rows = [
            [
                r["TckrSymb"],
                _vol_cell(r.get("Purchase")),
                _vol_cell(r.get("Partmil")),
                _net_cell(r.get("Purchase"), r.get("Partmil")),
                _share_cell(_side_share(r.get("Purchase"), tot_buy)),
                _share_cell(_side_share(r.get("Partmil"), tot_sell)),
            ]
            for r in rows
        ]
        tbl = table_section(
            f"O pregão de {_fmt_date(day)} — volume por tipo de investidor",
            ["Investidor", "Compras (R$)", "Vendas (R$)", "Líquido (R$)",
             "Particip. compras (%)", "Particip. vendas (%)"],
            tbl_rows,
            description=(
                "O volume financeiro de compras e vendas de cada tipo "
                "de investidor no pregão, o líquido (compras − vendas, "
                "verde quando compra mais do que vende) e a "
                "participação REAL de cada lado: a coluna Particip. "
                "compras divide as compras do tipo pelo total COMPRADO "
                "do pregão, e a Particip. vendas pelo total VENDIDO — "
                "cada coluna soma 100% (a base é todos os mercados da "
                "B3 — à vista, derivativos e o resto — nunca só o "
                "mercado de ações)."
            ),
            note=("Fonte: b3-api-investor-volume (BDI SharesInvesVolum — "
                  "'Tipos de investidores' da B3). OS VOLUMES DA FONTE "
                  "VÊM EM R$ MIL ('Compras (R$) mil' na própria coluna) "
                  "— a página re-denomina em reais (×1000). AS COLUNAS "
                  "DA FONTE TÊM OS NOMES TROCADOS: 'Sales' NÃO é o "
                  "volume de vendas — é a participação nas compras (%) "
                  "sobre o total bilateral; as vendas em R$ mil vivem em "
                  "'Partmil' e a participação nas vendas em 'PartPer'. "
                  "Os dois percentuais da fonte dividem pelo total "
                  "BILATERAL (compras + vendas — cada lado soma ~50%), "
                  "então as duas colunas Particip. daqui são "
                  "RECALCULADAS dos volumes em R$ (compras ÷ total "
                  "comprado, vendas ÷ total vendido) para lerem como a "
                  "fatia real de cada lado — aqui cada coluna pelo que "
                  "é."),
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
                    "link": f"{PANE_URL}?date={d}",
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

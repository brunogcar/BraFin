"""webui/services/mercado/cambial.py — Mercado / Fluxo Cambial family
(DDM /fluxo-cambial).

[1.0.0.40] The user's ask: "https://www.dadosdemercado.com.br/
fluxo-cambial — check tabs on chart Saldo por mês e dólar (Total /
Comercial / Financeiro) also Histórico table (Semana / Mês / Ano)".

The DDM page's own design, reorganized the way this page reorganizes
every family (the site's tabs become comparison views):

  overview → "o que o câmbio está fazendo?" — 5 KPIs (hoje · semana ·
             mês · ano · 12 meses, each Total with the Comercial/
             Financeiro breakdown in the tooltip) + the monthly
             chart: the site's Total/Comercial/Financeiro TABS are
             THREE BAR SERIES side by side on one grid (the codebase's
             own comparison philosophy — a tab flip can't answer
             "which bucket drove December?", one grid can) + the
             DÓLAR line on the right axis, read from the OFFICIAL BCB
             PTAX (series 1 month-ends — the DDM chart's dollar line
             is chart-only JavaScript, no table behind it; PTAX is
             the official same number).
  semana   → "como cada semana fechou?" — the weekly histórico table
             + the recent weeks chart.
  mes      → "como cada mês fechou?" — the monthly histórico table +
             the monthly bars.
  ano      → "como cada ano fechou?" — the yearly table + bars
             (2008 → hoje).

Every method returns the v1.7 FLAT contract payload; degradation
names the source key exactly as the Sincronização page lists it.
"""
from __future__ import annotations

from typing import Any

from webui.adapters.contract import (
    chart_section,
    kpi,
    table_section,
)
from data_sources.ddm.cambial.query_engine import (
    by_scope as _by_scope,
    monthly as _monthly,
    summary as _summary,
)

_C_TOTAL = "#3b82f6"     # blue
_C_COMERCIAL = "#22c55e"  # green
_C_FINANCEIRO = "#ef4444"  # red
_C_DOLAR = "#f59e0b"     # amber

_ERR = ("Fluxo cambial indisponível — sincronize a fonte ddm-cambial "
        "(DDM — fluxo cambial) na página Sincronização.")

_PT_MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun",
              "jul", "ago", "set", "out", "nov", "dez"]


def _usd(v: float | None) -> str:
    """US$ millions, PT-BR: -2842.0 → 'US$ -2.842 mi'."""
    if v is None:
        return "—"
    sign = "-" if v < 0 else ""
    n = abs(v)
    return (f"US$ {sign}{n:,.0f} mi").replace(",", ".")


def _signed_tone(v: float | None) -> str:
    if v is None:
        return "zero"
    return "pos" if v > 0 else ("neg" if v < 0 else "zero")


def _ptax_month_ends(limit: int = 120) -> dict[str, float]:
    """{YYYY-MM: ptax at the month's last published business day} —
    the official BCB series 1 (PTAX venda), best-effort: no sgs.db →
    {} (the chart's dólar line simply rides off, an honest note)."""
    try:
        from data_sources.bcb.sgs.query_engine import series as _sgs_series
        # a windowed range_query needs explicit dates — the day-count
        # form covers the same ground (10 years of dailies, then the
        # month-end read keeps the LAST observation of each month)
        res = _sgs_series(code=1, days=4000)
        if res.get("status") != "ok":
            return {}
        out: dict[str, float] = {}
        for o in res.get("observations", []):
            d = o.get("ref_date") or ""
            if len(d) >= 7 and o.get("value") is not None:
                out[d[:7]] = float(o["value"])   # ascending: last wins
        return dict(sorted(out.items())[-limit:])
    except Exception:
        return {}


def _snapshot() -> dict[str, Any]:
    """The family's whole data read (one service call serves all
    subtabs; the tables are small — ~220 rows)."""
    summ = _summary()
    if summ.get("status") != "ok":
        return {"_error": _ERR}
    obs = summ.get("summary") or {}
    if not obs:
        return {"_error": ("Fluxo cambial vazio — a fonte ddm-cambial "
                           "sincronizou sem observações. Rode a "
                           "sincronização novamente na página "
                           "Sincronização.")}
    return {
        "summary": obs,
        "last_date": summ.get("last_date") or "",
        "synced_at": summ.get("synced_at") or "",
        "monthly": _monthly(),
        "semanas": _by_scope("semana", limit=52),
        "anos": _by_scope("ano"),
        "ptax": _ptax_month_ends(),
    }


def _kpi_for(snap: dict, key: str, label: str,
             ref_hint: str) -> dict[str, Any]:
    row = (snap.get("summary") or {}).get(key) or {}
    total = row.get("total")
    com = row.get("comercial")
    fin = row.get("financeiro")
    tip = (f"Comercial: {_usd(com)} · Financeiro: {_usd(fin)}"
           f" — {ref_hint}")
    return kpi(label, _usd(total), tooltip=tip,
               tone=_signed_tone(total))


def _monthly_chart(snap: dict, months: int = 60) -> dict[str, Any]:
    """The site's 'Saldo por mês e dólar' — three bar series (the
    site's Total/Comercial/Financeiro tabs) + the PTAX line on the
    right axis."""
    rows = ((snap.get("monthly") or {}).get("observations") or [])[-months:]
    labels = []
    total, comercial, financeiro = [], [], []
    for r in rows:
        ref = r.get("ref") or ""
        if len(ref) >= 7:
            y, m = ref[:4], int(ref[5:7])
            labels.append(f"{_PT_MONTHS[m - 1]}/{y}" if 1 <= m <= 12
                          else ref)
        else:
            labels.append(r.get("period_label") or ref)
        total.append(r.get("total"))
        comercial.append(r.get("comercial"))
        financeiro.append(r.get("financeiro"))
    datasets = [
        {"label": "Total", "type": "bar", "data": total,
         "backgroundColor": _C_TOTAL, "yAxisID": "y"},
        {"label": "Comercial", "type": "bar", "data": comercial,
         "backgroundColor": _C_COMERCIAL, "yAxisID": "y"},
        {"label": "Financeiro", "type": "bar", "data": financeiro,
         "backgroundColor": _C_FINANCEIRO, "yAxisID": "y"},
    ]
    ptax = snap.get("ptax") or {}
    line = [ptax.get((r.get("ref") or "")[:7]) for r in rows]
    note_dolar = ""
    if ptax:
        datasets.append({
            "label": "Dólar (PTAX fim do mês)", "type": "line",
            "data": line, "borderColor": _C_DOLAR,
            "backgroundColor": _C_DOLAR, "borderWidth": 2,
            "pointRadius": 0, "pointHoverRadius": 4, "tension": 0.25,
            "fill": False, "yAxisID": "y1"})
    else:
        note_dolar = (" A linha do dólar precisa da fonte sgs (BCB — "
                      "série 1) sincronizada.")
    return {
        "chart": {
            "type": "bar",
            "data": {"labels": labels, "datasets": datasets},
            "options": {"scales": {
                "y": {"title": {"display": True, "text": "US$ mi"}},
                "y1": {"title": {"display": True, "text": "R$/US$"}},
            }},
        },
        "note_dolar": note_dolar,
        "n": len(rows),
    }


def _series_bar_chart(labels: list[str], rows: list[dict],
                       title: str, description: str) -> dict[str, Any]:
    """[1.0.0.41] The user's ask: the Semana and Ano charts carry the
    SAME three buckets + the PTAX line the Visão Geral/Mês chart
    wears ("add to Semana and Ano charts, comercial financeiro and
    ptax like you did to Visão Geral and Mês") — one builder, the
    PTAX line best-effort per period anchor.

    [1.0.0.42] THE YEAR-SHAPED ANCHOR (the user's report: "line with
    dolar ptax isnt displaying" on /ano): the ano histórico's rows
    carry a BARE year as ref ("2026") and no period_end — the
    month-keyed lookup (``ref[:7]``) never matched anything. A
    year-shaped ref now anchors the YEAR-END dólar: December's PTAX
    when the year closed, else the LATEST month the series carries
    (the current year never has a December yet)."""
    datasets = [
        {"label": "Total", "type": "bar", "data": [r.get("total") for r in rows],
         "backgroundColor": _C_TOTAL, "yAxisID": "y"},
        {"label": "Comercial", "type": "bar",
         "data": [r.get("comercial") for r in rows],
         "backgroundColor": _C_COMERCIAL, "yAxisID": "y"},
        {"label": "Financeiro", "type": "bar",
         "data": [r.get("financeiro") for r in rows],
         "backgroundColor": _C_FINANCEIRO, "yAxisID": "y"},
    ]
    note = ""
    ptax = _ptax_month_ends()
    if ptax and rows:
        # the PTAX read per row's anchor month (semana: the end
        # month; ano: the year-end month — see the docstring)
        line = []
        for r in rows:
            ref = (r.get("period_end") or r.get("ref") or "")
            if len(ref) == 4 and ref.isdigit():
                months = [k for k in ptax if k.startswith(ref + "-")]
                if months:
                    line.append(ptax[max(months)])
                else:
                    line.append(None)
            else:
                line.append(ptax.get(ref[:7]))
        datasets.append({
            "label": "Dólar (PTAX)", "type": "line",
            "data": line, "borderColor": _C_DOLAR,
            "backgroundColor": _C_DOLAR, "borderWidth": 2,
            "pointRadius": 0, "pointHoverRadius": 4, "tension": 0.25,
            "fill": False, "yAxisID": "y1"})
    else:
        note = (" A linha do dólar precisa da fonte sgs (BCB — série 1) "
                "sincronizada.")
    return chart_section(
        title,
        {"type": "bar", "data": {"labels": labels,
                                 "datasets": datasets},
         "options": {"scales": {
             "y": {"title": {"display": True, "text": "US$ mi"}},
             "y1": {"title": {"display": True, "text": "R$/US$"}}}}},
        description=description + note)


class CambialService:
    """The mercado/cambial family's payload builder."""

    def overview(self) -> dict[str, Any]:
        snap = _snapshot()
        if "_error" in snap:
            return snap
        kpis = [
            _kpi_for(snap, "hoje", "Hoje",
                     f"dados até {snap.get('last_date') or '?'}"),
            _kpi_for(snap, "semana", "Semana", "a semana corrente"),
            _kpi_for(snap, "mes", "Mês", "o mês corrente"),
            _kpi_for(snap, "ano", "Ano", "o ano corrente"),
            _kpi_for(snap, "doze_meses", "Últimos 12 meses",
                     "janela móvel de 12 meses"),
        ]
        mc = _monthly_chart(snap)
        sections = [chart_section(
            "Saldo por mês e dólar",
            mc["chart"],
            description=(
                "Barras: saldo do mês em US$ milhões, por bucket — a "
                "página original esconde Total/Comercial/Financeiro em "
                "abas; lado a lado, quem puxa cada mês responde sem "
                "trocar de aba. Linha: dólar no fim do mês (PTAX "
                "oficial BCB). O mês corrente está incompleto."
                + mc["note_dolar"]))]
        # the recent monthly table (the histórico's first page)
        rows = ((snap.get("monthly") or {}).get("observations") or [])
        recent = list(reversed(rows))[:12]
        sections.append(table_section(
            "Histórico — últimos 12 meses",
            ["Mês", "Total", "Comercial", "Financeiro"],
            [[(r.get("period_label") or r.get("ref") or ""),
              _usd(r.get("total")), _usd(r.get("comercial")),
              _usd(r.get("financeiro"))] for r in recent],
            description=("Valores em US$ milhões. Fonte: DDM "
                         "(/fluxo-cambial)."),
            sortable=True))
        return {"status": "ok", "kpis": kpis, "sections": sections}

    def semana(self) -> dict[str, Any]:
        snap = _snapshot()
        if "_error" in snap:
            return snap
        rows = ((snap.get("semanas") or {}).get("observations") or [])
        # [1.0.0.42] OLDEST-FIRST, the family's chart convention (the
        # /ano round: the by_scope rows read newest-first; the mês
        # chart always reversed — the semana chart now reverses too)
        asc = list(reversed(rows))[-52:]
        chart = _series_bar_chart(
            [(r.get("period_label") or "")[:20] for r in asc],
            asc,
            "Saldo semanal — Total · Comercial · Financeiro · Dólar",
            "As últimas 52 semanas — a semana corrente está incompleta. "
            "Fonte: DDM.")
        sections = [
            chart,
            table_section(
                "Histórico — por semana",
                ["Semana", "Total", "Comercial", "Financeiro"],
                [[r.get("period_label") or "",
                  _usd(r.get("total")), _usd(r.get("comercial")),
                  _usd(r.get("financeiro"))] for r in rows],
                description="Valores em US$ milhões. Fonte: DDM.",
                sortable=True),
        ]
        return {"status": "ok", "sections": sections}

    def mes(self) -> dict[str, Any]:
        snap = _snapshot()
        if "_error" in snap:
            return snap
        rows = ((snap.get("monthly") or {}).get("observations") or [])
        mc = _monthly_chart(snap, months=0)      # the whole history
        sections = [
            chart_section("Saldo por mês e dólar — histórico completo",
                          mc["chart"],
                          description="Toda a série mensal disponível "
                                      "na página (~2016 → hoje)."
                                      + mc["note_dolar"]),
            table_section(
                "Histórico — por mês",
                ["Mês", "Total", "Comercial", "Financeiro"],
                [[(r.get("period_label") or r.get("ref") or ""),
                  _usd(r.get("total")), _usd(r.get("comercial")),
                  _usd(r.get("financeiro"))]
                 for r in reversed(rows)],
                description="Valores em US$ milhões. Fonte: DDM.",
                sortable=True),
        ]
        return {"status": "ok", "sections": sections}

    def ano(self) -> dict[str, Any]:
        snap = _snapshot()
        if "_error" in snap:
            return snap
        rows = ((snap.get("anos") or {}).get("observations") or [])
        # [1.0.0.42] THE ANO CHART READS OLDEST-FIRST (the user's
        # report: "newest date is on the left and oldest is on the
        # right, unlike all other charts, invert that") — the anos
        # histórico serves newest-first; every other family chart
        # reads oldest-first, so the /ano chart walks the rows in
        # REVERSE for the chart (the TABLE keeps the newest-first
        # read it always had)
        asc = list(reversed(rows))
        chart = _series_bar_chart(
            [r.get("period_label") or r.get("ref") or "" for r in asc],
            asc,
            "Saldo por ano — Total · Comercial · Financeiro · Dólar",
            "2008 → hoje. O ano corrente está incompleto. Linha: dólar "
            "no fim do ano (PTAX oficial BCB). Fonte: DDM.")
        sections = [
            chart,
            table_section(
                "Histórico — por ano",
                ["Ano", "Total", "Comercial", "Financeiro"],
                [[r.get("period_label") or "",
                  _usd(r.get("total")), _usd(r.get("comercial")),
                  _usd(r.get("financeiro"))] for r in rows],
                description="Valores em US$ milhões. Fonte: DDM.",
                sortable=True),
        ]
        return {"status": "ok", "sections": sections}

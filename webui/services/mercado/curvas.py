"""webui/services/mercado/curvas.py — Mercado / Curvas de Juros family
(ANBIMA ETTJ).

[1.0.0.40] The user's ask: "https://www.dadosdemercado.com.br/
curvas-de-juros — check chart Curvas de juros, tabs Prefixada /
IPCA+ / Inflação implícita. It has way more data than the table
below. ANBIMA might be the real source, check and possible add new
data_source."

ANBIMA IS the real source — DDM's page itself credits "a estrutura a
termo de taxas de juros (ETTJ) divulgada pela ANBIMA", and this
family reads the OFFICIAL ANBIMA CSV directly (data_sources/anbima —
public, no auth). The "way more data": DDM's table shows 3 dates ×
short vertices; the ANBIMA CSV carries the full vertex ladder
(21 → 8316 dias úteis = 33 anos) + the Nelson-Siegel parameters, and
each daily sync ACCUMULATES a new curve date.

The site's three tabs become three subtabs (prefixada · ipca_mais ·
implicita), each: KPIs (1a/5a/10a + the day's move) + the curve
chart (one line per date — up to the 3 most recent) + the vertices
table with Variação p.b. (the DDM table's own columns, honest: today
vs the previous synced date).
"""
from __future__ import annotations

from typing import Any

from webui.adapters.contract import (
    chart_section,
    kpi,
    table_section,
)
from data_sources.anbima.query_engine import family_snapshot

# the three curves, keyed by the DATA curve id (the query engine's
# own keys); the sub names live in the registry
_CURVES: dict[str, dict[str, str]] = {
    "pref": {"title": "Prefixada (DI)", "color": "#3b82f6",
             "desc": "a curva de juros nominais (PREFIXADOS)"},
    "ipca": {"title": "IPCA+", "color": "#22c55e",
             "desc": "a curva de juros reais ligadas ao IPCA"},
    "implicita": {"title": "Inflação implícita", "color": "#f59e0b",
                  "desc": "a breakeven: Prefixada ÷ IPCA+ menos um"},
}

_ERR = ("Curvas de juros indisponíveis — sincronize a fonte "
        "anbima-ettj (ANBIMA — ETTJ) na página Sincronização.")

# the KPI vertices (years → business days)
_KPI_VERTICES = [(1, 252), (5, 1260), (10, 2520)]


def _rate(v: float | None) -> str:
    return "—" if v is None else f"{v:.2f}%".replace(".", ",")


def _pb(v) -> str:
    if v is None:
        return "—"
    sign = "+" if v > 0 else ""
    return f"{sign}{v:.0f}"


def _tone(v: float | None) -> str:
    if v is None:
        return "zero"
    return "pos" if v > 0 else ("neg" if v < 0 else "zero")


def _vertex_label(years: float) -> str:
    if years < 1:
        return f"{round(years * 12)}m"
    y = int(years) if years == int(years) else years
    return f"{y}a"


def _br_date(iso: Any) -> str:
    """[1.0.0.66] The synced-curve dates in the BR format the user
    asked for ("make charts legends display datas in the BR format
    dd/mm/aa — atm its aaaa/mm/dd"): "2027-01-15" → "15/01/27".
    Anything not an ISO date rides verbatim (never a broken legend).
    [1.0.0.67] REAL ISO VALIDATION (openai's P3 on the .66): the
    .66 checked only that the first part had four characters, so a
    malformed "2026-99-99" became "99/99/26" — the verbatim promise
    now holds: a date.fromisoformat failure answers the ORIGINAL
    string untouched."""
    s = str(iso or "")
    try:
        from datetime import date as _date
        return _date.fromisoformat(s[:10]).strftime("%d/%m/%y")
    except Exception:
        return s


class CurvasService:
    """The mercado/curvas family's payload builder."""

    def _family(self, curve: str, label: str) -> dict[str, Any]:
        snap = family_snapshot(curve, dates=3)
        curves = snap.get("curves") or []
        if not curves:
            return {"status": "ok", "sections": [
                table_section(
                    "Sem curvas sincronizadas",
                    ["Data"],
                    [],
                    description=_ERR)],
                "label": label}
        # the newest curve's nearest vertices answer the KPIs
        newest = curves[0]["observations"]
        by_years = {round(o["years"], 2): o for o in newest}
        kpis = []
        for years, days in _KPI_VERTICES:
            o = by_years.get(float(years))
            if o is None:
                kpis.append(kpi(f"{_vertex_label(years)} ({label})",
                                "—", tooltip="vértice não publicado"))
                continue
            tip = (f"Vértice {days} dias úteis · data "
                   f"{_br_date(curves[0]['ref_date'])}"
                   + (f" · vs {o['prev_rate']:.2f}%".replace(".", ",")
                      if o.get("prev_rate") is not None else ""))
            kpis.append(kpi(
                f"{_vertex_label(years)} ({label})", _rate(o["rate"]),
                tooltip=tip, tone=_tone(
                    None if o.get("delta_pb") is None
                    else -o["delta_pb"])))
        # the chart: one line per date (newest = the family color)
        palette = ["#3b82f6", "#64748b", "#94a3b8"]
        datasets = []
        labels: list[str] = []
        for i, c in enumerate(curves):
            if not labels:
                labels = [_vertex_label(o["years"])
                          for o in c["observations"]]
            datasets.append({
                # [1.0.0.66] the legend reads dd/mm/aa (the user's ask)
                "label": _br_date(c["ref_date"]), "type": "line",
                "data": [o["rate"] for o in c["observations"]],
                "borderColor": (palette[0] if i == 0
                                else palette[i % len(palette)]),
                "backgroundColor": (palette[0] if i == 0
                                   else palette[i % len(palette)]),
                "borderWidth": 2 if i == 0 else 1.5,
                "pointRadius": 0, "pointHoverRadius": 4,
                "tension": 0.25, "fill": False})
        meta = _CURVES[curve]
        sections = [
            chart_section(
                f"Curva {meta['title']} — as datas sincronizadas",
                {"type": "line", "data": {"labels": labels,
                                          "datasets": datasets},
                 "options": {"scales": {
                     "y": {"title": {"display": True,
                                     "text": "% a.a."}},
                     "x": {"title": {"display": True,
                                     "text": "prazo (anos)"}}}}},
                description=(
                    f"Cada linha é uma data sincronizada ({meta['desc']}) "
                    "— a cada sincronização diária a curva nova entra e "
                    "a antiga vira história. Fonte: ANBIMA (ETTJ "
                    "oficial); a página do DDM republica a mesma curva.")),
            table_section(
                f"Vértices — {_br_date(curves[0]['ref_date'])}",
                ["Prazo", "Taxa", "Variação (p.b.)"],
                [[_vertex_label(o["years"]),
                  _rate(o["rate"]), _pb(o.get("delta_pb"))]
                 for o in newest],
                description=("Variação contra a data sincronizada "
                             "anterior. Vertices em dias úteis "
                             "(252 = 1 ano). Fonte: ANBIMA."),
                sortable=True),
        ]
        return {"status": "ok", "kpis": kpis, "sections": sections}

    def prefixada(self) -> dict[str, Any]:
        return self._family("pref", "Prefixada")

    def ipca_mais(self) -> dict[str, Any]:
        return self._family("ipca", "IPCA+")

    def implicita(self) -> dict[str, Any]:
        return self._family("implicita", "Inflação implícita")

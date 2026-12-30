"""report/overview.py — Overview tab builders.

Contains the top-level KPI cards + Overview tab sections + radar + heatmap
builders. Each builder returns a section dict shaped for the dashboard
template (see module docstring in ``__init__.py`` for the section schema).

Builders:
  - build_overview_kpis       — 6 KPI cards (top-level dashboard payload)
  - build_overview_sections   — 3 grouped tables (Mercado / Resultado / Balanço)
  - build_valuation_radar     — radar chart, 6 normalized dimensions
  - build_valuation_heatmap   — color-coded valuation metrics table
"""
from __future__ import annotations

from typing import Any

from skills.cvm.valuation.report._helpers import _safe_get, _fmt
from skills.cvm._shared_report.tooltips import get_tooltip as _get_tooltip

# [v1.28.9] The ROIC/ROE/ROA chip helper (skills/_colors/profitability.py
# via the profitability report module) — the ROE KPI card and the
# Resultado (TTM) ROE/ROA/ROIC rows wear the same scheme the Comparação
# grid and the Retornos grid wear.
try:
    from skills.cvm.valuation.report.profitability import _prof_chip
except Exception:  # pragma: no cover
    _prof_chip = None

# [v1.28.9] The DPA range chip (skills/_colors/dpa.py) — the DPA (TTM)
# row of Métricas de Mercado, the Per-share DPA row and the all-metrics
# dpa row wear the same DPA.png ladder the proventos tables/charts wear.
try:
    from skills._colors.dpa import dpa_range_color as _dpa_range_color
except Exception:  # pragma: no cover
    _dpa_range_color = None

# [WebUI 2.0.1] The dividend-yield range chip (skills/_colors/divyield.py)
# — the user's ask: "Métricas de Mercado table — Dividend Yield and DPA
# (TTM) didnt get the color scheme for them". The Dividend Yield row
# wears the same 11-range yield ladder (salmon → gold → sage → green →
# blue) the proventos views wear; DPA (TTM) already wore its own
# (v1.28.9) — both rows now read chipped.
try:
    from skills._colors.divyield import divyield_range_color as _dy_range_color
except Exception:  # pragma: no cover
    _dy_range_color = None

# [WebUI 2.0.3] The MULTIPLES family ladders (skills/_colors/multiples.py
# — the five uploaded sheets of the round: pl-psr, the p_vp family, the
# vpa+EBIT/EBITDA family, dl_ebit-dl_ebitda, lpa) via the key router.
# The KPI cards' P/L / P/VPA / EV/EBITDA and the Mercado rows' P/L /
# P/VPA / EV/EBITDA / PSR + the Per-share LPA / VPA rows wear them — the
# HEATMAP stays chip-free (the user's 2.0.1 rule: "here isn't to apply
# color scheme as its heatmap").
try:
    from skills._colors.multiples import multiples_chip as _mult_chip
except Exception:  # pragma: no cover
    _mult_chip = None


def _chip_for(key: str, raw) -> dict | None:
    """Chip for a ROIC/ROE/ROA row value (None when N/A)."""
    if _prof_chip is None or key not in ("roe", "roa", "roic"):
        return None
    return _prof_chip(raw)


def _multiples_chip(key: str, raw) -> dict | None:
    """[WebUI 2.0.3] Chip for a multiples-family row value — the key
    router picks the ladder (None when the key has no family / N/A)."""
    if _mult_chip is None or raw is None:
        return None
    try:
        return _mult_chip(key, float(raw))
    except (TypeError, ValueError):
        return None


def _dpa_chip(raw) -> dict | None:
    """Chip for a DPA row value (None when N/A) — the DPA.png ladder."""
    if _dpa_range_color is None or raw is None:
        return None
    try:
        c = _dpa_range_color(float(raw))
    except (TypeError, ValueError):
        return None
    return {"bg": c["bg"], "color": c["color"], "range": c["range"]} \
        if c.get("bg") else None


def _dy_chip(raw) -> dict | None:
    """[WebUI 2.0.1] Chip for a Dividend Yield row value (a FRACTION —
    0.0264 = 2,64%): the yield ladder's 11 bands (None when N/A)."""
    if _dy_range_color is None or raw is None:
        return None
    try:
        c = _dy_range_color(float(raw))
    except (TypeError, ValueError):
        return None
    return {"bg": c["bg"], "color": c["color"], "range": c["range"]} \
        if c.get("bg") else None


# ── KPI cards (top-level, not inside a section) ──────────────────────────────

def build_overview_kpis(ratios_dict: dict | None) -> list[dict]:
    """Build the 6 KPI cards for the dashboard top-level kpis list."""
    kpis = [
        {"label": "P/L",            "value": _fmt(_safe_get(ratios_dict, "p_l"),            "num")},
        {"label": "P/VPA",          "value": _fmt(_safe_get(ratios_dict, "p_vpa"),          "num")},
        {"label": "EV/EBITDA",      "value": _fmt(_safe_get(ratios_dict, "ev_ebitda"),      "num")},
        {"label": "Dividend Yield", "value": _fmt(_safe_get(ratios_dict, "dividend_yield"), "pct")},
        {"label": "Market Cap",     "value": _fmt(_safe_get(ratios_dict, "market_cap"),     "brl")},
    ]
    # [v1.28.9] The ROE KPI wears the ROIC/ROE/ROA scheme chip.
    roe_raw = _safe_get(ratios_dict, "roe")
    roe_card = {"label": "ROE", "value": _fmt(roe_raw, "pct")}
    chip = _chip_for("roe", roe_raw)
    if chip:
        roe_card["chip"] = chip
    kpis.append(roe_card)
    # [WebUI 2.0.3] The P/L · P/VPA · EV/EBITDA KPI cards wear their
    # multiples-family ladders (pl-psr · pvp · ebit_ebitda — the three
    # headline cards the ratios dict always carries).
    for i, key in enumerate(("p_l", "p_vpa", "ev_ebitda")):
        chip = _multiples_chip(key, _safe_get(ratios_dict, key))
        if chip:
            kpis[i]["chip"] = chip
    # [WebUI 2.0.4] The Dividend Yield KPI card wears the yield ladder
    # chip too — the user's report: "Dividend Yield KPI doesnt have its
    # color scheme applied" (the Mercado row already did, since 2.0.1;
    # the card now matches). The ladder reads the FRACTION (0.0264 =
    # 2,64%), the ratio's own unit.
    dy_chip = _dy_chip(_safe_get(ratios_dict, "dividend_yield"))
    if dy_chip:
        kpis[3]["chip"] = dy_chip
    return kpis


# ── Tab 1: Overview -- summary text + price details collapsible ──────────────

def build_overview_sections(ratios_dict: dict | None) -> list[dict]:
    """Build the Overview tab sections.

    [v2.1] Converted from 3 separate tables to 2 two_column blocks (like
    financials dashboard):
      Block 1: Métricas de Mercado (left) | Resultado TTM (right)
      Block 2: Balanço Patrimonial (left) | Per-share (right)

    [1.0.0.49] THE BOXES ROUND (the user's own list):
      · Métricas de Mercado → THREE boxes — "Valor da Empresa"
        (Market Cap · Dívida Líquida [the NEW metric, with its
        tooltip — the value was computed in the ratios walk since
        v2.2 but never shipped] · EV), "Múltiplos" (P/L · P/VPA ·
        EV/EBITDA) and "Renda" (Dividend Yield · PSR · DPA (TTM));
      · Resultado (TTM) → TWO boxes — "Resultado" (Receita Líquida ·
        EBITDA · Lucro Líquido) and "Rentabilidade" (ROE · ROA ·
        ROIC);
      · Balanço Patrimonial and Valores por Ação → boxes too, NO
        split (each keeps its whole row set inside ONE box).
    The kpi_boxes section type carries them (one grid, one card per
    box — the same box look the heatmap's four groups own); the
    rows keep the two_column KPI shape (label · value · tooltip ·
    chip), so every chip/ladder the rows already wear survives.
    """
    sections: list[dict] = []

    # ── Métricas de Mercado: three boxes ──
    _MERCADO_BOXES: list[tuple[str, list[tuple]]] = [
        # (box label, [(row label, key, spec, tooltip)])
        ("Valor da Empresa", [
            ("Market Cap", "market_cap", "brl",
             "Market Cap = Preço × Total de Ações. Valor de mercado da empresa."),
            ("Dívida Líquida", "divida_liquida", "brl",
             "Dívida Líquida = Dívida Bruta − Caixa e Equivalentes "
             "(BPE 2.01.04 + 2.02.01 − BPA 1.01.01). A dívida que "
             "realmente pesa: o que a empresa deve menos o dinheiro "
             "imediato que ela tem."),
            ("EV", "ev", "brl",
             "Enterprise Value = Market Cap + Dívida Líquida. O custo "
             "total para comprar a empresa e quitar sua dívida."),
        ]),
        ("Múltiplos", [
            ("P/L", "p_l", "num", _get_tooltip("lpa")),
            ("P/VPA", "p_vpa", "num", _get_tooltip("vpa")),
            ("EV/EBITDA", "ev_ebitda", "num", _get_tooltip("ev_ebitda")),
        ]),
        ("Renda", [
            ("Dividend Yield", "dividend_yield", "pct", _get_tooltip("dpa")),
            ("PSR", "psr", "num", _get_tooltip("rps")),
            ("DPA (TTM)", "dpa", "brl_full",
             "Dividendos por Ação = Dividendos pagos / total de ações"),
        ]),
    ]
    boxes_mercado: list[dict] = []
    for box_label, items in _MERCADO_BOXES:
        rows: list[dict] = []
        for label, key, spec, tooltip in items:
            raw = _safe_get(ratios_dict, key)
            row = {"label": label, "value": _fmt(raw, spec),
                   "tooltip": tooltip}
            # [v1.28.9] The DPA (TTM) row wears the DPA range chip.
            # [WebUI 2.0.1] The Dividend Yield row wears the yield
            # ladder chip; [WebUI 2.0.3] the P/L · P/VPA · EV/EBITDA ·
            # PSR rows wear the multiples-family ladders.
            if key == "dpa":
                chip = _dpa_chip(raw)
                if chip:
                    row["chip"] = chip
            elif key == "dividend_yield":
                chip = _dy_chip(raw)
                if chip:
                    row["chip"] = chip
            else:
                chip = _multiples_chip(key, raw)
                if chip:
                    row["chip"] = chip
            rows.append(row)
        boxes_mercado.append({"label": box_label, "rows": rows})
    sections.append({
        "type": "kpi_boxes",
        "title": "Métricas de Mercado",
        "boxes": boxes_mercado,
    })

    # ── Resultado (TTM): two boxes ──
    _RESULTADO_BOXES: list[tuple[str, list[tuple]]] = [
        ("Resultado", [
            ("Receita Líquida", "receita_liquida", "brl",
             "Receita total após deduções (DRE 3.01)"),
            ("EBITDA", "ebitda", "brl",
             "EBIT + D&A (Depreciação e Amortização)"),
            ("Lucro Líquido", "lucro_liquido", "brl",
             "Lucro/Prejuízo Consolidado (DRE 3.11)"),
        ]),
        ("Rentabilidade", [
            ("ROE", "roe", "pct", _get_tooltip("roe")),
            ("ROA", "roa", "pct", _get_tooltip("roa")),
            ("ROIC", "roic", "pct", _get_tooltip("roic")),
        ]),
    ]
    boxes_resultado: list[dict] = []
    for box_label, items in _RESULTADO_BOXES:
        rows = []
        for label, key, spec, tooltip in items:
            raw = _safe_get(ratios_dict, key)
            row = {"label": label, "value": _fmt(raw, spec),
                   "tooltip": tooltip}
            # [v1.28.9] ROE/ROA/ROIC rows wear the scheme chip.
            chip = _chip_for(key, raw)
            if chip:
                row["chip"] = chip
            rows.append(row)
        boxes_resultado.append({"label": box_label, "rows": rows})
    sections.append({
        "type": "kpi_boxes",
        "title": "Resultado (TTM)",
        "boxes": boxes_resultado,
    })

    # ── Balanço Patrimonial: ONE box, no split ──
    _BALANCO_ITEMS = [
        ("Patrimônio Líquido", "patrimonio_liquido", "brl", "Capital próprio dos acionistas (BPP 2.03)"),
        ("Dívida Bruta",       "divida_bruta",       "brl", "Empréstimos Circ + Não Circ (2.01.04 + 2.02.01)"),
        ("Caixa",              "caixa",              "brl", "Caixa e Equivalentes (BPA 1.01.01)"),
        ("Total de Ações",     "total_shares",       "int", "Total de ações outstanding (FRE)"),
    ]
    balanco_rows = [
        {"label": label, "value": _fmt(_safe_get(ratios_dict, key), spec), "tooltip": tooltip}
        for label, key, spec, tooltip in _BALANCO_ITEMS
    ]
    sections.append({
        "type": "kpi_boxes",
        "title": "Balanço Patrimonial",
        "boxes": [{"label": "", "rows": balanco_rows}],
    })

    # ── Per-share Values: ONE box, no split ──
    _PERSHARE_ITEMS = [
        ("LPA",  "lpa",  "brl_full", "Lucro por Ação = Lucro Líquido / total de ações"),
        ("VPA",  "vpa",  "brl_full", "Valor Patrimonial por Ação = PL / total de ações"),
        ("DPA",  "dpa",  "brl_full", "Dividendos por Ação = Dividendos pagos / total de ações"),
        ("RPA",  "rps",  "brl_full", "Receita por Ação = Receita Líquida / total de ações"),
    ]
    pershare_rows: list[dict] = []
    for label, key, spec, tooltip in _PERSHARE_ITEMS:
        raw = _safe_get(ratios_dict, key)
        row = {"label": label, "value": _fmt(raw, spec), "tooltip": tooltip}
        # [v1.28.9] The Per-share DPA row wears the same DPA chip as
        # the Métricas de Mercado DPA (TTM) row; [WebUI 2.0.3] the LPA
        # and VPA rows wear their ladders.
        if key == "dpa":
            chip = _dpa_chip(raw)
            if chip:
                row["chip"] = chip
        else:
            chip = _multiples_chip(key, raw)
            if chip:
                row["chip"] = chip
        pershare_rows.append(row)
    sections.append({
        "type": "kpi_boxes",
        "title": "Valores por Ação",
        "boxes": [{"label": "", "rows": pershare_rows}],
    })

    return sections


# ── V8: Radar chart — multidimensional valuation comparison ──────────────────

def build_valuation_radar(ratios_dict: dict | None) -> dict | None:
    """Build a radar chart comparing key valuation dimensions.

    Shows 6 axes: Valuation (inverse of P/L), Profitability (ROE), Growth
    (revenue_growth_1y), Liquidity (current_ratio), Leverage (inverse of
    D/E), and Margin (net_margin). All values are normalized to 0-100 scale
    so they fit on one radar.

    Returns a chart section dict, or None if fewer than 3 metrics are available.
    """
    if not isinstance(ratios_dict, dict):
        return None

    def _norm_pl(pl):
        """Normalize P/L to 0-100 (lower P/L = better = higher score)."""
        if pl is None or pl <= 0:
            return None
        # P/L of 5 = 100 (very cheap), P/L of 25 = 20 (expensive)
        return max(0, min(100, 100 - (pl - 5) * 4))

    def _norm_pct(val, max_val=0.5):
        """Normalize a percentage (fraction) to 0-100."""
        if val is None:
            return None
        return max(0, min(100, (val / max_val) * 100))

    def _norm_ratio(val, max_val=2.0):
        """Normalize a ratio to 0-100."""
        if val is None:
            return None
        return max(0, min(100, (val / max_val) * 100))

    # [1.0.0.52] ONE CLAMPED, SIGN-AWARE INVERSE NORMALIZER (claude's
    # P1 on 51, RAN: a D/E of −4.0 — NEGATIVE equity — answered
    # 100 − min(100, −133) = 233/100 and the radar drew the axis past
    # its ceiling with the band reading "Boa", while the explanation
    # table beside it said more debt means a lower score). A negative
    # D/E means the company's equity is NEGATIVE — debt above the
    # entire book: the maximum-risk read on THIS axis, never a full
    # score. The clamp rides both ends for every caller (the chart
    # and the explanation ledger share this one function — one
    # normalization, one truth).
    def _norm_inverse(val, max_val=2.0):
        """Normalize inverse (lower = better): 100 - normalized.
        A NEGATIVE val (negative equity behind the ratio) is the
        worst read on the axis: score 0, never an above-100 artifact."""
        if val is None:
            return None
        if val < 0:
            return 0.0
        return max(0, min(100, 100 - min(100, (val / max_val) * 100)))

    pl_score = _norm_pl(_safe_get(ratios_dict, "p_l"))
    roe_score = _norm_pct(_safe_get(ratios_dict, "roe"), 0.4)
    growth_score = _norm_pct(_safe_get(ratios_dict, "revenue_growth_1y"), 0.3)
    liq_score = _norm_ratio(_safe_get(ratios_dict, "current_ratio"), 3.0)
    lev_score = _norm_inverse(_safe_get(ratios_dict, "debt_equity"), 3.0)
    margin_score = _norm_pct(_safe_get(ratios_dict, "net_margin"), 0.3)

    scores = [pl_score, roe_score, growth_score, liq_score, lev_score, margin_score]
    if sum(1 for s in scores if s is not None) < 3:
        return None

    # [1.0.0.51] THE EXPLANATION LEDGER — the user's ask ("create a
    # table explaining the values of the 6 points in the Radar de
    # Valoração — Visão Multidimensional, why each got good or bad
    # grades"): the SAME normalization that draws each axis answers
    # the table — the score, the metric behind it, the scale it
    # rides and the verdict band (Boa ≥ 70 · Neutra 40-69 · Fraca
    # < 40). The webui pairs this ledger with the chart (the table
    # rides side by side with the radar); the skills dashboard can
    # read it as its own text block.
    def _band(score):
        if score is None:
            return "—"
        if score >= 70:
            return "Boa"
        if score >= 40:
            return "Neutra"
        return "Fraca"

    def _score_txt(score):
        return "—" if score is None else f"{int(round(score))}/100"

    pl_v = _safe_get(ratios_dict, "p_l")
    roe_v = _safe_get(ratios_dict, "roe")
    g_v = _safe_get(ratios_dict, "revenue_growth_1y")
    lc_v = _safe_get(ratios_dict, "current_ratio")
    de_v = _safe_get(ratios_dict, "debt_equity")
    nm_v = _safe_get(ratios_dict, "net_margin")

    def _pct(v, nd=1):
        return "—" if v is None else f"{v * 100:.{nd}f}%".replace(".", ",")

    def _num(v, nd=2):
        return "—" if v is None else f"{v:.{nd}f}".replace(".", ",")

    # [1.0.0.55] THE METRIC'S OWN SCHEME REPLACES THE RADAR'S OWN
    # PAINT (the user's follow-up on the 54 round: "Métrica-chave
    # column, instead of heatmap here, apply individual color schemes
    # for the metrics if applied, like p/l, roe, etc") — the 54 round
    # painted every value with the radar's own green/amber/red; the
    # value wears the metric's OWN Google-Sheets ladder now, the SAME
    # chips the Comparação grid and the heatmap boxes wear:
    #   P/L           → multiples' pl_psr hill (5–10 blue, ≤0 salmon…)
    #   ROE           → the profitability blues (+ the pure-red alarm)
    #   Liq. corrente → the liquidity ladder
    #   D/E           → the leverage ladder (negative equity paints
    #                   NOTHING — "Baixa dívida" over a NEGATIVE
    #                   patrimônio would read exactly backwards; the
    #                   why-text owns that story)
    #   Marg. líq.    → the margins ladder
    #   Receita 1A    → NO ladder exists ("if applied", the user's own
    #                   caveat) — the value stays plain.
    from skills._colors.multiples import pl_psr_range_color
    from skills._colors.profitability import (
        profitability_range_color)
    from skills._colors.liquidity import liquidity_range_color
    from skills._colors.leverage import debt_equity_range_color
    from skills._colors.margins import margins_range_color

    def _scheme_chip(fn, v):
        if v is None:
            return None
        try:
            c = fn(v)
        except Exception:
            return None
        if not isinstance(c, dict) or not c.get("bg"):
            return None
        return c

    explanation = [
        {
            "axis": "Valoração",
            "score": _score_txt(pl_score), "band": _band(pl_score),
            "metric": ("P/L " + _num(pl_v, 1)) if pl_v is not None else "—",
            "metric_label": "P/L",
            "metric_value": _num(pl_v, 1) if pl_v is not None else "—",
            "metric_heat": _scheme_chip(pl_psr_range_color, pl_v),
            "why": ("P/L " + _num(pl_v, 1) + " — a nota é cheia em P/L ≈ 5 "
                    "(barato) e cai até ≈ 25 (caro); quanto menor o P/L, "
                    "maior a nota.") if pl_v is not None
                   else "sem P/L no período — o eixo fica em branco no radar",
        },
        {
            "axis": "Rentabilidade",
            "score": _score_txt(roe_score), "band": _band(roe_score),
            "metric": ("ROE " + _pct(roe_v)) if roe_v is not None else "—",
            "metric_label": "ROE",
            "metric_value": _pct(roe_v) if roe_v is not None else "—",
            "metric_heat": _scheme_chip(profitability_range_color, roe_v),
            "why": ("ROE de " + _pct(roe_v) + " ao ano — a nota escala "
                    "até ROE 40% (lucro sobre o patrimônio dos "
                    "acionistas).") if roe_v is not None
                   else "sem ROE no período — o eixo fica em branco",
        },
        {
            "axis": "Crescimento",
            "score": _score_txt(growth_score), "band": _band(growth_score),
            "metric": ("Receita 1A " + _pct(g_v)) if g_v is not None else "—",
            "metric_label": "Receita 1A",
            "metric_value": _pct(g_v) if g_v is not None else "—",
            "metric_heat": None,   # Crescimento owns no ladder — plain
            "why": ("a receita cresceu " + _pct(g_v)
                    + " no último ano — a nota escala até "
                    "+30%.") if g_v is not None
                   else "sem crescimento de receita no período — o eixo "
                        "fica em branco",
        },
        {
            "axis": "Liquidez",
            "score": _score_txt(liq_score), "band": _band(liq_score),
            "metric": ("Liq. corrente " + _num(lc_v)) if lc_v is not None else "—",
            "metric_label": "Liq. corrente",
            "metric_value": _num(lc_v) if lc_v is not None else "—",
            "metric_heat": _scheme_chip(liquidity_range_color, lc_v),
            "why": ("liquidez corrente de " + _num(lc_v)
                    + " (ativo circulante ÷ passivo circulante) — a nota "
                    "escala até 3,0.") if lc_v is not None
                   else "sem liquidez corrente no período — o eixo fica "
                        "em branco",
        },
        {
            "axis": "Alavancagem",
            "score": _score_txt(lev_score), "band": _band(lev_score),
            "metric": ("D/E " + _num(de_v)) if de_v is not None else "—",
            "metric_label": "D/E",
            "metric_value": _num(de_v) if de_v is not None else "—",
            "metric_heat": (None if (de_v is not None and de_v < 0)
                else _scheme_chip(debt_equity_range_color, de_v)),
            "why": (("patrimônio líquido NEGATIVO — a dívida supera o "
                     "patrimônio todo (D/E de " + _num(de_v)
                     + "); nota 0 no eixo, o pior cenário de "
                     "alavancagem.") if (de_v is not None and de_v < 0)
                    else ("dívida ÷ patrimônio líquido de " + _num(de_v)
                          + " — nota cheia em 0, caindo até 3,0 (quanto "
                          "mais endividada, menor a nota).")
                    if de_v is not None
                    else "sem D/E no período — o eixo fica em branco"),
        },
        {
            "axis": "Margem",
            "score": _score_txt(margin_score), "band": _band(margin_score),
            "metric": ("Marg. líq. " + _pct(nm_v)) if nm_v is not None else "—",
            "metric_label": "Marg. líq.",
            "metric_value": _pct(nm_v) if nm_v is not None else "—",
            "metric_heat": _scheme_chip(margins_range_color, nm_v),
            "why": ("margem líquida de " + _pct(nm_v)
                    + " (lucro líquido ÷ receita) — a nota escala até "
                    "30%.") if nm_v is not None
                   else "sem margem líquida no período — o eixo fica em "
                        "branco",
        },
    ]

    chart_data = {
        "type": "radar",
        "data": {
            "labels": ["Valoração", "Rentabilidade", "Crescimento", "Liquidez", "Alavancagem", "Margem"],
            "datasets": [{
                "label": "Score (0-100)",
                "data": scores,
                "borderColor": "#0d9488",
                "backgroundColor": "rgba(13,148,136,0.15)",
                "pointBackgroundColor": "#0d9488",
                "pointBorderColor": "#fff",
                "pointHoverBackgroundColor": "#fff",
                "pointHoverBorderColor": "#0d9488",
                "borderWidth": 2,
            }],
        },
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "scales": {
                "r": {
                    "beginAtZero": True,
                    "max": 100,
                    "ticks": {"stepSize": 20},
                    "pointLabels": {"font": {"size": 12}},
                },
            },
            "plugins": {
                "legend": {"display": True, "position": "top"},
                "tooltip": {"mode": "index", "intersect": False},
            },
        },
    }

    return {
        "type": "chart",
        "title": "Radar de Valoração — Visão Multidimensional",
        "description": (
            "Score 0-100 por dimensão. Valoração: P/L inverso (menor = melhor). "
            "Rentabilidade: ROE. Crescimento: receita 1Y. Liquidez: corrente. "
            "Alavancagem: D/E inverso (menor = melhor). Margem: líquida."
        ),
        "chart_data": chart_data,
        # [1.0.0.51] the explanation ledger (see the builder above) —
        # the webui's overview pairs this with the chart as its own
        # table; consumers that don't know the key ignore it
        "explanation": explanation,
    }


# ── V9: Heatmap — valuation metrics color-coded ──────────────────────────────

def build_valuation_heatmap(ratios_dict: dict | None) -> dict | None:
    """Build a heatmap table of valuation metrics with color coding.

    Each metric is color-coded: green (good), yellow (neutral), red (bad).
    Colors are based on standard valuation thresholds.

    [WebUI 2.0.1] The user's round: "add tool tips / ROA is missing / here
    isn't to aply color scheme as its heatmap":
      - The METRIC NAMES now carry the shared formula tooltip (the
        {text, tooltip} col-0 shape the Histórico heatmap has used since
        v1.24 — the formula registry, not the threshold line the VALUE
        cell already carries);
      - ROA joins right after ROE (the ROE/ROA/ROIC trio the Margens +
        Resultado tables read — >8% bom, <4% ruim);
      - NO chips here — the heat coloring IS the scheme (the user's
        "here isn't to apply color scheme as it's a heatmap"; the ROE
        KPI card + the Resultado TTM rows keep their chips).

    Returns a heatmap section dict, or None if no data available.
    """
    if not isinstance(ratios_dict, dict):
        return None

    # [1.0.0.47] THE BLANK-CELL DISCLOSURE (the user's PGMN3 report:
    # "Margens and Solvência · Renda are blank — you removed the data
    # from those"): the metrics are TTM derivations — a metric reads
    # None when ITS OWN account rows (the prior-year DFP annual + the
    # ITR quarters of that account) are missing for the years the
    # derivation needs, even while its sibling metrics (the snapshot
    # reads — PL, ativo, lucro) answer over the same filing. The
    # probe (scripts/r47_valuation_probe.py) proved the external
    # layer answers byte-identical metrics over identical data, so a
    # blank cell is a DATA shape, never a removed feature — the cell
    # now SAYS which input it misses and where to get it.
    _BLANK_INPUTS = {
        "P/L": "lucro líquido TTM (DRE 3.09/3.11 · DFP+ITR)",
        "P/VPA": "patrimônio líquido (BPE 2.03)",
        "EV/EBITDA": "EBITDA (EBIT + D&A · DRE 3.05 + DFC/DVA)",
        "ROE": "lucro líquido TTM + patrimônio líquido",
        "ROA": "lucro líquido TTM + ativo total (BPA 1)",
        "ROIC": "NOPAT + capital investido",
        "Margem Líquida": ("receita líquida TTM (DRE 3.01 · "
                           "DFP do ano anterior + ITR do ano)"),
        "Margem Bruta": ("lucro bruto TTM (DRE 3.03 · DFP do ano "
                         "anterior + ITR do ano)"),
        "Margem EBITDA": ("receita líquida TTM (3.01) + EBITDA "
                          "(3.05 + D&A)"),
        "D/E": "dívida bruta (BPE 2.01.04 + 2.02.01)",
        "Liquidez Corrente": ("ativo circulante (BPA 1.01) + passivo "
                             "circulante (BPE 2.01)"),
        "Dividend Yield": "proventos pagos nos últimos 12 meses",
    }

    _HEATMAP_TOOLTIPS = {
        "P/L": "Preço / Lucro por Ação. <10 barato, >25 caro.",
        "P/VPA": "Preço / Valor Patrimonial por Ação. <1 barato, >3 caro.",
        "EV/EBITDA": "Enterprise Value / EBITDA. <8 barato, >15 caro.",
        "ROE": "Lucro Líquido / PL. >20% bom, <10% ruim.",
        "ROA": "Lucro Líquido / Ativo Total. >8% bom, <4% ruim.",
        "ROIC": "NOPAT / Capital Investido. >12% bom, <7% ruim.",
        "Margem Líquida": "Lucro / Receita. >15% bom, <5% ruim.",
        "Margem EBITDA": "EBITDA / Receita. >25% bom, <10% ruim.",
        "D/E": "Dívida / PL. <0,5 bom, >2,0 ruim.",
        "Liquidez Corrente": "Ativo Circ / Passivo Circ. >1,5 bom, <1,0 ruim.",
        "Dividend Yield": "Dividendos / Preço. >5% bom, <2% ruim.",
    }
    # [WebUI 2.0.1] Metric label → the shared FORMULA tooltip registry key
    # (the same source every other tooltip reads — _get_tooltip).
    _METRIC_FORMULAS = {
        "P/L": "lpa", "P/VPA": "vpa", "EV/EBITDA": "ev_ebitda",
        "ROE": "roe", "ROA": "roa", "ROIC": "roic",
        "Margem Líquida": "net_margin", "Margem Bruta": "gross_margin",
        "Margem EBITDA": "ebitda_margin",
        "D/E": "debt_equity", "Liquidez Corrente": "current_ratio",
        "Dividend Yield": "dpa",
    }

    def _heat(val, good_max, bad_max, reverse=False, tooltip="",
              label=""):
        """Return {text, bg, color} based on value vs thresholds.
        reverse=True means lower is better (e.g. P/L)."""
        if val is None:
            # [1.0.0.47] the blank cell SAYS what it misses (see
            # _BLANK_INPUTS) — a "—" with no why read as "the feature
            # was removed" on the user's own report
            why = _BLANK_INPUTS.get(label)
            tip = tooltip
            if why:
                tip = (f"Sem dados: precisa de {why}. Verifique a aba "
                       "Fundamentos e a sincronização DFP/ITR (os anos "
                       "que a derivação TTM lê) na página "
                       "Sincronização.")
            return {"text": "—", "bg": "", "color": "", "tooltip": tip}
        if reverse:
            if val <= good_max:
                return {"text": f"{val:.2f}", "bg": "rgba(34,197,94,0.2)", "color": "#16a34a", "tooltip": tooltip}
            elif val <= bad_max:
                return {"text": f"{val:.2f}", "bg": "rgba(245,158,11,0.2)", "color": "#d97706", "tooltip": tooltip}
            else:
                return {"text": f"{val:.2f}", "bg": "rgba(220,38,38,0.2)", "color": "#dc2626", "tooltip": tooltip}
        else:
            if val >= good_max:
                return {"text": f"{val*100:.1f}%", "bg": "rgba(34,197,94,0.2)", "color": "#16a34a", "tooltip": tooltip}
            elif val >= bad_max:
                return {"text": f"{val*100:.1f}%", "bg": "rgba(245,158,11,0.2)", "color": "#d97706", "tooltip": tooltip}
            else:
                return {"text": f"{val*100:.1f}%", "bg": "rgba(220,38,38,0.2)", "color": "#dc2626", "tooltip": tooltip}

    def _heat_ratio(val, good_min, bad_min, tooltip="", label=""):
        """For ratios where higher = better (e.g. current_ratio)."""
        if val is None:
            why = _BLANK_INPUTS.get(label)
            tip = tooltip
            if why:
                tip = (f"Sem dados: precisa de {why}. Verifique a aba "
                       "Fundamentos e a sincronização DFP/ITR (os anos "
                       "que a derivação TTM lê) na página "
                       "Sincronização.")
            return {"text": "—", "bg": "", "color": "", "tooltip": tip}
        if val >= good_min:
            return {"text": f"{val:.2f}", "bg": "rgba(34,197,94,0.2)", "color": "#16a34a", "tooltip": tooltip}
        elif val >= bad_min:
            return {"text": f"{val:.2f}", "bg": "rgba(245,158,11,0.2)", "color": "#d97706", "tooltip": tooltip}
        else:
            return {"text": f"{val:.2f}", "bg": "rgba(220,38,38,0.2)", "color": "#dc2626", "tooltip": tooltip}

    # [1.0.0.48] THE LATEST-AVAILABLE FALLBACK (the user's PGMN3
    # report: "Margens and Solvência · Renda boxes STILL BLANK, no
    # data, nothing, seems you deleted when you created the boxes"):
    # the TTM derivation reads the metric's OWN accounts across the
    # prior-year DFP annual + the current year's ITR quarters — when
    # those quarters are not synced the cell read "—" over data the
    # CLOSED years carry (the 47 round proved it a data shape and
    # shipped the tooltip; the user wants the DATA). The box now fills
    # with the LATEST period where the metric answers, and the cell's
    # tooltip names the period it came from (never a silent
    # TTM-presented-as-current — a year-end fallback is labeled as
    # such, so the reader knows the basis).
    _tk = str(ratios_dict.get("ticker") or "").upper()

    def _latest(metric_key: str) -> tuple[Any, str]:
        """(value, period) — the TTM read first; the most recent
        period that answers second ("" = the TTM basis itself)."""
        v = _safe_get(ratios_dict, metric_key)
        if v is not None or not _tk:
            return v, ""
        try:
            from datetime import date as _date
            from skills.cvm.calculations.metrics.net_margin import (
                net_margin_at)
            from skills.cvm.calculations.metrics.gross_margin import (
                gross_margin_at)
            from skills.cvm.calculations.metrics.ebitda_margin import (
                ebitda_margin_at)
            from skills.cvm.calculations.metrics.debt_equity import (
                debt_equity_at)
            from skills.cvm.calculations.metrics.current_ratio import (
                current_ratio_at)
            from skills.cvm.calculations.metrics.dpa import dy_at
            _AT = {
                "net_margin": net_margin_at,
                "gross_margin": gross_margin_at,
                "ebitda_margin": ebitda_margin_at,
                "debt_equity": debt_equity_at,
                "current_ratio": current_ratio_at,
                "dividend_yield": dy_at,
            }
            fn = _AT.get(metric_key)
            if fn is None:
                return None, ""
            # the candidates: today first (the TTM-through-latest-
            # quarter read), then newest-first through the last four
            # year-ends with the y−1 quarter-ends ranked BEFORE the
            # y−2 annual ([1.0.0.50] z.ai's F-2 on the 49 reviews —
            # the 49 order walked the y−2 ANNUAL before the y−1
            # QUARTERS, so a DFP-less year with live ITR quarters
            # answered a year-old annual — the code's own comment
            # said "a quarter-end read beats a year-old annual when
            # both answer" and the list said otherwise; the trailing
            # duplicate y−2-12-31 is gone too)
            _y = _date.today().year
            cands = ([_date.today().isoformat(),
                      f"{_y - 1}-12-31",
                      f"{_y - 1}-09-30",
                      f"{_y - 1}-06-30",
                      f"{_y - 1}-03-31",
                      f"{_y - 2}-12-31",
                      f"{_y - 3}-12-31",
                      f"{_y - 4}-12-31"])
            for d in cands:
                try:
                    got = fn(_tk, d)
                except Exception:
                    got = None
                if got is not None:
                    return got, d
        except Exception:
            pass
        return None, ""

    def _heat_from(metric_key, good, bad, reverse=False, tooltip="",
                   label="", ratio=False):
        """The heat cell over _latest's answer — the fallback period
        rides the tooltip (the disclosed basis)."""
        val, period = _latest(metric_key)
        tip = tooltip
        if period:
            tip = (f"{tooltip} · Último balanço com dados: "
                   f"{period[8:10]}/{period[5:7]}/{period[:4]} "
                   "(a base TTM do período ainda não responde — "
                   "sincronize DFP/ITR do ano corrente).")
        if ratio:
            return _heat_ratio(val, good, bad, tooltip=tip, label=label)
        return _heat(val, good, bad, reverse=reverse, tooltip=tip,
                     label=label)

    def _metric(label: str) -> dict:
        """[WebUI 2.0.1] Col-0 cell — the label + the shared formula
        tooltip (the Histórico heatmap's {text, tooltip} shape).
        [1.0.0.42] ``metric: True`` — the four-group layout puts label
        cells on the EVEN columns too, and the renderer treats a
        flagged cell as a metric cell wherever it sits."""
        tip = _get_tooltip(_METRIC_FORMULAS.get(label, ""))
        out = {"text": label, "metric": True}
        if tip:
            out["tooltip"] = tip
        return out

    # [1.0.0.42] THE FOUR GROUPS, SIDE BY SIDE (the user's ask — the
    # old eleven-row stacked Métrica|Valor column read as a ladder;
    # the same cards now sit in FOUR métrica+valor groups across the
    # width of the card) + MARGEM BRUTA joins the Margens group (the
    # user's ask — the group's missing member):
    #   Múltiplos          P/L · P/VPA · EV/EBITDA
    #   Rentabilidade      ROE · ROA · ROIC
    #   Margens            Líquida · Bruta · EBITDA
    #   Solvência · Renda  D/E · Liquidez Corrente · Dividend Yield
    _GROUPS: list[list[tuple[str, dict]]] = [
        [("P/L", _heat(_safe_get(ratios_dict, "p_l"), 10, 25,
                       reverse=True,
                       tooltip=_HEATMAP_TOOLTIPS["P/L"],
                       label="P/L")),
         ("P/VPA", _heat(_safe_get(ratios_dict, "p_vpa"), 1.0, 3.0,
                         reverse=True,
                         tooltip=_HEATMAP_TOOLTIPS["P/VPA"],
                         label="P/VPA")),
         ("EV/EBITDA", _heat(_safe_get(ratios_dict, "ev_ebitda"),
                             8, 15, reverse=True,
                             tooltip=_HEATMAP_TOOLTIPS["EV/EBITDA"],
                             label="EV/EBITDA"))],
        [("ROE", _heat(_safe_get(ratios_dict, "roe"), 0.20, 0.10,
                       tooltip=_HEATMAP_TOOLTIPS["ROE"],
                       label="ROE")),
         ("ROA", _heat(_safe_get(ratios_dict, "roa"), 0.08, 0.04,
                       tooltip=_HEATMAP_TOOLTIPS["ROA"],
                       label="ROA")),
         ("ROIC", _heat(_safe_get(ratios_dict, "roic"), 0.12, 0.07,
                        tooltip=_HEATMAP_TOOLTIPS["ROIC"],
                        label="ROIC"))],
        # [1.0.0.48] the Margens group rides the LATEST-AVAILABLE
        # reader (see _latest) — the box fills with the most recent
        # period the metric answers, the tooltip naming it
        [("Margem Líquida", _heat_from(
            "net_margin", 0.15, 0.05,
            tooltip=_HEATMAP_TOOLTIPS["Margem Líquida"],
            label="Margem Líquida")),
         ("Margem Bruta", _heat_from(
             "gross_margin", 0.35, 0.10,
             tooltip="Lucro Bruto / Receita Líquida. "
                     ">35% bom, <10% ruim.",
             label="Margem Bruta")),
         ("Margem EBITDA", _heat_from(
             "ebitda_margin", 0.25, 0.10,
             tooltip=_HEATMAP_TOOLTIPS["Margem EBITDA"],
             label="Margem EBITDA"))],
        # [1.0.0.48] the Solvência · Renda group rides the same
        # LATEST-AVAILABLE reader
        [("D/E", _heat_from(
            "debt_equity", 0.5, 2.0, reverse=True,
            tooltip=_HEATMAP_TOOLTIPS["D/E"],
            label="D/E")),
         ("Liquidez Corrente", _heat_from(
             "current_ratio", 1.5, 1.0, ratio=True,
             tooltip=_HEATMAP_TOOLTIPS["Liquidez Corrente"],
             label="Liquidez Corrente")),
         ("Dividend Yield", _heat_from(
             "dividend_yield", 0.05, 0.02,
             tooltip=_HEATMAP_TOOLTIPS["Dividend Yield"],
             label="Dividend Yield"))],
    ]
    # three rows across the four groups (the groups are all length 3;
    # a shorter future group pads with the honest "—")
    _n_rows = max(len(g) for g in _GROUPS)
    rows = []
    for i in range(_n_rows):
        row: list[Any] = []
        for g in _GROUPS:
            if i < len(g):
                label, cell = g[i]
                row.append(_metric(label))
                row.append(cell)
            else:
                row.append({"text": "—", "metric": True})
                row.append({"text": "—", "bg": "", "color": ""})
        rows.append(row)

    return {
        "type": "heatmap",
        "title": "Heatmap de Valuação — Indicadores Coloridos",
        "description": (
            "Verde = bom, Amarelo = neutro, Vermelho = ruim. "
            "Thresholds baseados em práticas de valuation para B3. "
            "Múltiplos · Rentabilidade · Margens (a Bruta incluída) · "
            "Solvência e Renda — quatro grupos, lado a lado."
        ),
        "columns": ["Múltiplos", "Valor", "Rentabilidade", "Valor",
                    "Margens", "Valor", "Solvência · Renda", "Valor"],
        "rows": rows,
    }

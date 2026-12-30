"""metrics/dcf_intrinsic_value.py -- DCF (Discounted Cash Flow) Intrinsic Value.

[v2.1] 2-stage DCF model:
  Stage 1: 5Y explicit FCF projections using revenue_growth_1y as growth rate
  Stage 2: Terminal Value using IPCA (Brazilian inflation) as perpetual growth

Formula:
  Intrinsic Value = Σ (FCF_t / (1+WACC)^t) + TV / (1+WACC)^5
  TV = FCF_5 × (1+g_terminal) / (WACC - g_terminal)
  Per Share = Intrinsic Value / Shares

Inputs (all exist as engines/metrics):
  - FCF = operating_cf_at + investing_cf_at (TTM, cached)
  - WACC = wacc_at (CAPM-based, with Selic + Beta fallbacks)
  - Shares = shares_at (FRE)
  - Growth = revenue_growth_1y (actual TTM YoY growth)
  - Terminal growth = IPCA 12M accumulated (from BCB SGS series 433)
  - Price = price_at (COTAHIST)

Returns:
  - dcf_intrinsic_value_at(): intrinsic value PER SHARE (BRL)
  - dcf_margin_of_safety: (intrinsic - price) / intrinsic (fraction)
  - History not supported (point-in-time only — too many assumptions for series)

Interpretation:
  - Margin of Safety > 0.25 (25%): undervalued (buy signal per Graham)
  - 0 < MoS < 0.25: fairly valued
  - MoS < 0: overvalued
"""
from __future__ import annotations

from skills.cvm.calculations.engines.dfc.operating_cf import operating_cf_at
from skills.cvm.calculations.engines.dfc.investing_cf import investing_cf_at
from skills.cvm.calculations.engines.shares import shares_at
from skills.cvm.calculations.engines.price import price_at
from skills.cvm.calculations.engines.dre.revenue import revenue_at
from skills.cvm.calculations.metrics.wacc import wacc_at
from skills.cvm.calculations.metrics.revenue_growth import revenue_growth_1y_at
from skills.cvm.calculations.growth_helpers import get_terminal_growth, project_fcf, PROJECTION_YEARS
from skills.cvm.calculations._registry import MetricSpec, register_metric


# ── [1.0.0.53] THE ONE DCF MODEL'S OWN CORE ──────────────────────────────
# Moved here from skills/cvm/valuation/report/intrinsic.py (the report
# module delegates to these now): the roadmap's own pick — "the
# headline DCF card and the sensitivity table's Base scenario become
# ONE number (the 5Y-median FCF model canonical, TTM-FCF the labeled
# fallback)". The model lives with the metric it serves; the report
# and the headline read the SAME functions, so they can never drift
# apart again.

def _normalized_fcf_walk(company: str, date: str) -> tuple[float | None, str | None]:
    """The normalized-FCF walk's own answer: (value, blocker).

    [1.0.0.54] claude 1's P3 + claude 2's P3 + z.ai's F6 on the 53
    reviews (three reviewers, one finding) — THE LABEL LIED IN THE
    <3-POSITIVE-PERIODS CASE: every consumer rendered the fallback
    tag "histórico < 5 anos", but the model also refuses when 5
    years of history carry fewer than 3 POSITIVE-FCF periods (a
    cyclical loss-maker) and when the share count / the cash-flow
    statements are missing — a long-history company got a false
    reason. The walk now ANSWERS ITS BLOCKER so every label can
    name the real one:
      · "menos de 3 leituras TTM na janela de 5 anos" (the history
        window — the dates are the TTM observations each ITR/DFP
        filing date carries, never calendar-annual samples)
      · "menos de 3 leituras TTM com FCF positivo em 5 anos" (the
        median's own discipline — cycle troughs never enter it)
      · "ações/FCO/FCI indisponíveis" (the inputs)
    (value, None) when the model answers.

    [1.0.0.55] openai's P2 on the 54 reviews — THE UNIT IS NAMED
    HONESTLY: the 54 blocker still said "períodos ANUAIS" while the
    walk counts matching TTM observation dates (operating_cf_periods
    answers a TTM read per ITR/DFP filing date — quarterly
    cumulative data, so a 5-year window carries ~20 candidates, not
    5). The label says TTM now, and the median's contract below
    names it too (the median over the AVAILABLE TTM observations, a
    5Y-window smoother — not an annual-sample median).
    """
    try:
        from datetime import datetime, timedelta
        from statistics import median
        from skills.cvm.calculations.engines.dfc.operating_cf import operating_cf_periods
        from skills.cvm.calculations.engines.dfc.investing_cf import investing_cf_periods
        from skills.cvm.calculations.engines.shares import shares_at
    except ImportError:
        return None, "ações/FCO/FCI indisponíveis"

    shares = shares_at(company, date)
    if shares is None or shares <= 0:
        return None, "ações/FCO/FCI indisponíveis"

    cutoff_str = (datetime.fromisoformat(date) - timedelta(days=365 * 5)).isoformat()[:10] if date else None

    fco_by_date = {p["date"]: p.get("ttm_fco") for p in operating_cf_periods(company) if p.get("date")}
    fci_by_date = {p["date"]: p.get("ttm_fci") for p in investing_cf_periods(company) if p.get("date")}

    all_dates = sorted(set(fco_by_date) & set(fci_by_date))
    if cutoff_str:
        all_dates = [d for d in all_dates if d >= cutoff_str and d <= date]

    if len(all_dates) < 3:
        return None, "menos de 3 leituras TTM na janela de 5 anos"

    fcf_values: list[float] = []
    for d in all_dates:
        fco = fco_by_date.get(d)
        fci = fci_by_date.get(d)
        if fco is None or fci is None:
            continue
        fcf = fco + fci
        if fcf > 0:  # skip negative-FCF periods for the median (cycle troughs)
            fcf_values.append(fcf / shares)

    if len(fcf_values) < 3:
        return None, "menos de 3 leituras TTM com FCF positivo em 5 anos"

    return median(fcf_values), None


def normalized_fcf_per_share_at(company: str, date: str) -> float | None:
    """5Y median of the AVAILABLE TTM FCF observations per share
    (owner-earnings smoothing).

    TTM FCF captures cyclical peaks — for a Brazilian oil major at an
    oil-price peak, TTM FCF yield can be 28% — not a sustainable
    steady-state for a perpetuity. Buffett's "owner earnings"
    approach: the MEDIAN (never the mean — commodity cycles have fat
    tails) over the last 5 years of TTM FCO+FCI observations (one per
    matching ITR/DFP filing date), divided by the CURRENT share count
    (avoids share-count noise from buybacks and issuances).

    Returns None when the walk refuses (fewer than 3 TTM readings,
    fewer than 3 positive-FCF readings, or missing inputs — see
    ``normalized_fcf_blocker_at`` for the named reason; the labeled
    TTM fallback owns that history).
    """
    return _normalized_fcf_walk(company, date)[0]


def normalized_fcf_blocker_at(company: str, date: str) -> str | None:
    """[1.0.0.54] The honest reason the normalized model refused —
    None when it answered (see ``_normalized_fcf_walk``). Every
    fallback label reads this, so the tag names the REAL blocker,
    never the wrong "histórico < 5 anos" the 53 label carried."""
    return _normalized_fcf_walk(company, date)[1]


def dcf_at_growth_ttm_at(
    company: str,
    date: str,
    growth_rate: float,
    terminal_growth_override: float | None = None,
) -> float | None:
    """TTM-base 2-stage DCF — THE LABELED FALLBACK (a company with
    < 5Y of history) and the sensitivity builder's decline-scenario
    mirror. The old report-side ``_dcf_at_growth`` +
    ``_dcf_at_growth_with_override``, ONE function: override=None
    keeps the strict WACC <= terminal refusal; an override rides the
    terminal capped to WACC − 50bps (denominator safety).
    """
    try:
        from skills.cvm.calculations.engines.dfc.operating_cf import operating_cf_at
        from skills.cvm.calculations.engines.dfc.investing_cf import investing_cf_at
        from skills.cvm.calculations.engines.shares import shares_at
        from skills.cvm.calculations.growth_helpers import project_fcf, PROJECTION_YEARS
        from skills.cvm.calculations.metrics.wacc import wacc_at
    except ImportError:
        return None

    fco = operating_cf_at(company, date)
    fci = investing_cf_at(company, date)
    if fco is None or fci is None:
        return None
    base_fcf = fco + fci
    if base_fcf <= 0:
        return None

    wacc = wacc_at(company, date)
    if wacc is None or wacc <= 0:
        return None

    if terminal_growth_override is not None:
        terminal_growth = min(terminal_growth_override, wacc - 0.005)
    else:
        terminal_growth = get_terminal_growth()
        if wacc <= terminal_growth:
            return None

    shares = shares_at(company, date)
    if shares is None or shares <= 0:
        return None

    fcf_projections = project_fcf(base_fcf, growth_rate, PROJECTION_YEARS)
    pv_stage1 = sum(fcf_t / (1.0 + wacc) ** t for t, fcf_t in enumerate(fcf_projections, 1))
    fcf_terminal = fcf_projections[-1] * (1.0 + terminal_growth)
    tv = fcf_terminal / (wacc - terminal_growth)
    pv_tv = tv / (1.0 + wacc) ** PROJECTION_YEARS
    return (pv_stage1 + pv_tv) / shares


def dcf_at_growth_normalized_at(
    company: str,
    date: str,
    growth_rate: float,
    terminal_growth_override: float | None = None,
) -> float | None:
    """2-stage DCF over the NORMALIZED base (5Y median per share) —
    THE CANONICAL MODEL. Same structure as the TTM twin, but the
    base FCF is the 5Y median per-share value instead of the TTM
    peak. Falls back to the TTM twin when the normalized base cannot
    be computed (< 3 annual periods — the labeled fallback, never a
    quiet model switch).
    """
    base_fcf_per_share = normalized_fcf_per_share_at(company, date)
    if base_fcf_per_share is None:
        return dcf_at_growth_ttm_at(
            company, date, growth_rate,
            terminal_growth_override=terminal_growth_override)

    try:
        from skills.cvm.calculations.engines.shares import shares_at
        from skills.cvm.calculations.growth_helpers import (
            get_terminal_growth, project_fcf, PROJECTION_YEARS,
        )
        from skills.cvm.calculations.metrics.wacc import wacc_at
    except ImportError:
        return None

    wacc = wacc_at(company, date)
    if wacc is None or wacc <= 0:
        return None

    if terminal_growth_override is not None:
        terminal_growth = min(terminal_growth_override, wacc - 0.005)
    else:
        terminal_growth = get_terminal_growth()
        if wacc <= terminal_growth:
            return None

    # Stage 1: project the NORMALIZED per-share FCF (project_fcf
    # caps growth to [-10%, +30%] — the same band as the TTM path).
    fcf_projections = project_fcf(base_fcf_per_share, growth_rate, PROJECTION_YEARS)
    pv_stage1 = sum(fcf_t / (1.0 + wacc) ** t for t, fcf_t in enumerate(fcf_projections, 1))

    # Stage 2: Terminal Value (may be negative — captures decline).
    fcf_terminal = fcf_projections[-1] * (1.0 + terminal_growth)
    tv = fcf_terminal / (wacc - terminal_growth)
    pv_tv = tv / (1.0 + wacc) ** PROJECTION_YEARS

    return pv_stage1 + pv_tv


def dcf_intrinsic_value_at(company: str, date: str) -> float | None:
    """Compute DCF Intrinsic Value per share at a specific date.

    [1.0.0.53] ONE MODEL, NOT TWO (the roadmap's own pick — the
    headline DCF card and the sensitivity table's Base scenario used
    to be two different numbers: the card rode the raw TTM-FCF
    2-stage DCF while the table's Base rode the 5Y-median normalized
    model, so the two could legitimately disagree on the same card
    — quietly undermining every number beside them). The headline
    now rides the SAME call as the Base scenario: the 5Y-median
    normalized FCF base is CANONICAL, TTM-FCF the labeled fallback
    (a company with < 5Y of history), and the margin of safety
    follows (it reads this value).

    Base growth = revenue_growth_1y capped to [-10%, +30%] (the
    same cap and 0.04 fallback the sensitivity builder owns — the
    cap the labels disclose, not an unclamped input); terminal
    growth = IPCA-anchored, exactly the Base scenario's call.
    """
    base_growth = 0.04
    try:
        rg = revenue_growth_1y_at(company, date)
        if rg is not None:
            base_growth = max(-0.10, min(0.30, rg))
    except Exception:
        pass
    return dcf_at_growth_normalized_at(
        company, date, base_growth,
        terminal_growth_override=get_terminal_growth())


def dcf_margin_of_safety_at(company: str, date: str) -> float | None:
    """Compute Margin of Safety = (Intrinsic Value - Price) / Intrinsic Value.

    Returns:
        Margin of Safety as a fraction (0.25 = 25% undervalued), or None.
        Positive = undervalued, Negative = overvalued.
    """
    intrinsic = dcf_intrinsic_value_at(company, date)
    if intrinsic is None or intrinsic <= 0:
        return None

    price = price_at(company, date)
    if price is None or price <= 0:
        return None

    return (intrinsic - price) / intrinsic


def dcf_history(company: str, date_from: str, date_to: str) -> list[dict]:
    """DCF history is not supported — too many assumptions for a time series.

    DCF depends on WACC (which depends on daily Selic + Beta), FCF (quarterly),
    shares (annual), and IPCA (monthly). Computing it for 5Y of daily dates
    would be extremely expensive and the assumptions change daily.

    Returns empty list.
    """
    return []


# -- Register with the metric registry ----------------------------------------

register_metric(MetricSpec(
    name="dcf_intrinsic_value",
    per_share_label=None, per_share_key=None, per_share_fn=None,
    ratio_label="DCF Valor Intrínseco",
    ratio_key="dcf_intrinsic_value",
    ratio_fn=dcf_intrinsic_value_at,
    history_fn=dcf_history,
    engines=["operating_cf", "investing_cf", "shares", "price", "revenue"],
    category="valuation",
    aliases=["dcf", "intrinsic_value", "valor_intrinseco"],
    tooltip="DCF = Σ FCF/(1+WACC)^t + TV. Valor intrínseco por ação. Margem de segurança vs preço atual.",
))

register_metric(MetricSpec(
    name="dcf_margin_of_safety",
    per_share_label=None, per_share_key=None, per_share_fn=None,
    ratio_label="DCF Margem de Segurança",
    ratio_key="dcf_margin_of_safety",
    ratio_fn=dcf_margin_of_safety_at,
    history_fn=dcf_history,
    engines=["operating_cf", "investing_cf", "shares", "price", "revenue"],
    category="valuation",
    aliases=["margin_of_safety", "mos"],
    allow_negative=True,
    tooltip="Margem de Segurança = (Valor Intrínseco - Preço) / Valor Intrínseco. >25% subavaliado, <0 supervalorizado.",
))

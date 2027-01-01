"""webui/services/mercado/dividendos.py — Mercado page / Proventos family data service (DDM).

[v1.18] The Proventos family of the ``/webui/mercado`` page — a reorganized
take on the static ``dividends_dashboard.html`` reference (built by
skills/ddm/dividends/modes/dashboard.py: 1 flat tab — 4 KPIs + the
8-bucket distribution chart + the sortable agenda table over the WHOLE
agenda). Seventh family of the Mercado page (focus v1.12, fluxo v1.13,
índices v1.14, inflação v1.15, juros v1.16, ações v1.17) — the agenda de
dividendos (~94 events:
Código | Tipo | Valor (R$) | Registro | Ex | Pagamento; Dividendo vs JCP).

The headline of v1.18 is the BDR SPLIT: the agenda mixes B3 natives with
BDRs (Brazilian Depositary Receipts — foreign companies' shares traded on
B3, tickers ending in "34": AAPL34, GDBR34...), and their payouts live in
a different value universe (R$ 1,70-6,32 vs natives topping at ~R$ 1,13)
— 39 of ~94 events. The single flat table hid that; every view now
splits on the predicate.

Per the v1.8–v1.17 reorganization spirit the static's gaps get fixed,
not copied:

  overview → "o que a agenda B3 paga?"        (os 4 KPIs do estático,
              escopados às ações B3 + Empresas Pagadoras e Valor
              Mediano; a distribuição nas 8 faixas + o doughnut
              Dividendo/JCP + a tabela completa — os BDRs ficam na
              subaba BDRs)
  bdrs     → "e os BDRs?"                     (inédita: o mesmo
              tratamento para os recibos *34 — os pagamentos por
              recibo esticam a distribuição para a direita)
  empresas → "quem paga?"                     (inédita: a agenda
              agregada por empresa — eventos, valor total/média/máximo,
              último pagamento; Top 10 por valor e por eventos, as
              barras coloridas por classe B3/BDR)
  calendario → "quando cai?"                  (inédita: os pagamentos
              por dia — pago vs a pagar — + a tabela por data com os
              principais pagadores do dia)

Data layer = the SAME query engine the skill's static dashboard runs
(read-only; no SQL duplication in the WebUI):
  - ``data_sources.ddm.dividends.query_engine`` (database/ddm/
    dividends.db — dividends: ~94 rows, the rolling monthly agenda)

Numerics = the skill's shared helpers (``skills/ddm/dividends/
helpers.py``): ``is_bdr`` (the *34 predicate), ``summarize`` (the scoped
KPI numbers), ``bucketize`` (the 8 value-range buckets),
``aggregate_by_empresa`` + ``aggregate_by_day`` — the same functions the
static dashboard uses; ``format_brl`` / ``format_int`` / ``format_date``
for the PT-BR display strings. No forked numerics.

Naming: the FAMILY display name is "Proventos" (the PT-BR umbrella for
dividends + JCP + rendimentos — the term the company tab already uses);
the registry family key is "dividendos" (the data source's name — the
company page's proventos:* keys are taken, and the family key names the
DATA, the pill names the VIEW).

[1.0.0.24] THE CLASS PICKER — the Visão Geral subtab became "B3" (the
URL /webui/mercado/proventos/b3; the old visao-geral slug stays an
alias), and Por Empresa + Calendário gained a SECOND-level pill row
(?classe=b3|bdrs|todas — B3 the default, the main display). The class
split stops being subtab-only: the two aggregation subtabs read the
SAME classe predicate the Visão Geral/BDRs pair hardcodes, so "quem
paga" and "quando cai" answer per class without a second family. The
agenda tables sort by ex date DESC now (the "quando preciso estar
posicionado" read, not the value read) and the "Ex" column renamed
itself "ex date" (the B3 term).

Data conventions (v1.8 fix1 / v1.9–v1.17 lineage):
  - Table dates dd/mm/yyyy (sortable — _valSortKey parses that form);
    the calendário chart labels ship ISO "YYYY-MM-DD" on purpose —
    renderValChart formats date axes + tooltips client-side.
  - Every number is a PRE-FORMATTED PT-BR string — the client only
    colorizes (negative red, % green).
  - Degradation: missing/empty dividends.db → PT-BR ``_error`` naming
    the ``ddm-dividends`` source exactly as the Sincronização page
    lists it (DDM — dividendos).
"""
from __future__ import annotations

from datetime import date as _date, datetime as _dt, timedelta as _td
from typing import Any

from webui.adapters.contract import (
    chart_section,
    error_payload,
    kpi,
    table_section,
)

# ── the skill's data layer (single source of truth — same queries the
#    static dashboard runs; no SQL duplication in the WebUI) ─────────────────
from data_sources.ddm.dividends.query_engine import (
    dividends_list as _dividends_list,
)

# ── the skill's display + numerics helpers (no forked numerics) ─────────────
from skills.ddm.dividends.helpers import (
    aggregate_by_day as _by_day,
    aggregate_by_empresa as _by_empresa,
    bucketize as _bucketize,
    format_brl as _brl,             # "R$ 0,017250" / "-" for None
    format_date as _fmt_data,       # "2026-11-15" → "15/11/2026"
    format_int as _int,             # "1.234"
    is_bdr as _is_bdr,
    summarize as _summarize,
)

_ERR = ("Agenda de proventos indisponível — sincronize a fonte "
        "ddm-dividends (DDM — dividendos) na "
        "página Sincronização.")

# [v1.28.6 fix 1] The tipo palette + the BDR slate accent — deliberately
# different so "é BDR" is never a tipo.
# [v1.28.9] UNIFIED with the registry — these still carried the v1.28.6
# "medium tones" (#e8a878/#e07b74) while every table badge and the
# company-page charts had moved to the v1.28.8 darker cut, so the
# Mercado page's four charts read as a different color family from the
# tables right beside them. Now the same registry values
# (skills/_colors/proventos.py — Dividendo #F9CEA2 · JCP #ECA6A6), the
# ONE palette everywhere; BDR keeps its slate (it is not a tipo).
# [1.0.0.24] the BDR slate constant itself retired — the Top 10 chart's
# B3/BDR dataset pair is gone (the classe picker separates the classes
# now; the bars wear the DPA scale instead) and nothing else painted
# with it.
_C_DIV = "#F9CEA2"    # Dividendo — rich peach (registry darker cut)
_C_JCP = "#ECA6A6"    # JCP — deep pink (registry darker cut)

# [1.0.0.24] THE CLASS CATALOG — the ?classe= picker's three states
# (B3 the default, the main display; the labels ride the descriptions
# so every payload says WHICH class it read). The predicate is the
# same *34 rule the B3/BDRs subtab pair hardcodes — one definition,
# three doors.
_CLASSES: dict[str, str] = {
    "b3": "ações B3 (nativas)",
    "bdrs": "BDRs (recibos *34)",
    "todas": "todas as classes (B3 + BDRs)",
}

# [1.0.0.24] the calendário chart's four lifecycle states — the
# event's own three dates (registro · ex · pagamento) plus the
# pago/a-pagar split of the last one, one hue family per state:
_C_ANNC = "#86efac"   # Anunciado — light green (the record date)
_C_EXDT = "#22c55e"   # Data ex — green (you must own the share)
_C_PAID = "#3b82f6"   # Pago — blue (money already credited)
_C_TOPAY = "#93c5fd"  # A pagar — light blue (money still coming)


# ── [1.0.0.24] the class helpers (one predicate, three doors) ───────────────
def _classe_of(ticker: str) -> str:
    """The ticker's class — "bdrs" on the *34 suffix rule, "b3" else."""
    return "bdrs" if _is_bdr(ticker or "") else "b3"


def _by_classe(rows: list[dict[str, Any]]) -> dict[str, list[dict]]:
    """The agenda grouped by class — {"b3": natives, "bdrs": *34}."""
    out: dict[str, list[dict]] = {"b3": [], "bdrs": []}
    for d in rows:
        out[_classe_of(d.get("ticker", ""))].append(d)
    return out


def _classe_rows(agenda: list[dict[str, Any]],
                 classe: str) -> list[dict[str, Any]]:
    """The agenda slice one classe asks for ("todas" rides verbatim).

    An unknown classe value falls back to the DEFAULT ("b3") — the
    picker only ever sends its own three, but a hand-typed ?classe=
    must land somewhere honest, never an empty page.
    [1.0.0.25] A VALID-but-EMPTY class never borrows the other one's
    rows (the 1.0.0.24 reviews' P2 — `groups.get(classe) or
    groups["b3"]` made a B3-only agenda under ?classe=bdrs display the
    NATIVE B3 events as if they were BDR rows: the honest empty state
    owns that page instead). The unknown-value fallback keeps its
    dict default; only genuinely unknown keys redirect.
    """
    if classe == "todas":
        return list(agenda)
    groups = _by_classe(agenda)
    return groups.get(classe, groups["b3"])


def _by_ex_desc(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows grouped by ex date, newest group first (the agenda
    tables' own order — [1.0.0.24] the "quando preciso estar
    posicionado" read replaced the value read). Rows without an ex
    date keep their relative order at the END (the honest last, never
    dropped — a payment without a record of the ex date is still a
    payment)."""
    dated: dict[str, list[dict]] = {}
    order: list[str] = []
    tail: list[dict] = []
    for d in rows:
        ex = str(d.get("ex_date") or "")[:10]
        if not ex:
            tail.append(d)
            continue
        if ex not in dated:
            dated[ex] = []
            order.append(ex)
        dated[ex].append(d)
    out: list[dict] = []
    for ex in sorted(order, reverse=True):
        out.extend(dated[ex])
    out.extend(tail)
    return out


def _sum_by_field(rows: list[dict[str, Any]], field: str) -> float:
    """Sum one numeric field over the rows (0.0 on nothing — the chart
    builders' own honest zero)."""
    total = 0.0
    for d in rows:
        try:
            total += float(d.get(field) or 0.0)
        except (TypeError, ValueError):
            continue
    return total


# ── helpers ─────────────────────────────────────────────────────────────────
def _agenda() -> list[dict[str, Any]] | None:
    """The full agenda (Valor DESC); None on any failure.

    [v2.1.9] THE BDR UNION — the DDM agenda page (checked live: 126
    rows, ZERO *34 — payments of the current month, natives only)
    does NOT carry BDR proventos, so the BDRs subtab read "Sem BDRs
    na agenda" while the B3 dividends source DOES carry them (the
    per-ticker b3-dividends sync answers for BDRs — MSFT34 et al).
    The family's agenda is now DDM (the natives' window — payments
    of the current month) ∪ the B3 cash_dividends BDR rows in a
    comparable window (upcoming + the last 12 months), deduped by the
    5-day/2% rule — every subtab (Visão Geral's counts, BDRs, Por
    Empresa, Calendário) reads ONE coherent agenda.
    [v2.1.10] THE FAILURE-MASK FIX (openai 1.5): a broken DDM result
    (exception OR any non-ok status) now answers None — the whole
    family reads its own error path instead of a BDR-only partial
    agenda masquerading as "the agenda" (the B3 union NEVER masks
    a broken source; the OTHER direction stays graceful — a failing
    optional B3 side never breaks a valid DDM agenda).
    """
    try:
        res = _dividends_list(order_by="value", direction="desc")
    except Exception:
        res = None
    divs = (res or {}).get("dividends") if isinstance(res, dict) else None
    if divs is None:
        # [v2.1.10] non-ok DDM = the family's own error path — None
        # (never an empty agenda the B3 union could silently fill)
        if (res is None or not isinstance(res, dict)
                or res.get("status") != "ok"):
            return None
        divs = []
    merged = list(divs) + _bdr_b3_union(
        [d for d in divs if _is_bdr(d.get("ticker", ""))])

    def _vkey(d: dict) -> float:
        try:
            return float(d.get("value") or 0.0)
        except (TypeError, ValueError):
            return 0.0

    merged.sort(key=_vkey, reverse=True)
    return merged or None


# [v2.1.9] the B3-side BDR window: upcoming + the last 365 days (the
# DDM agenda's own "current month" window has no BDR twin; this window
# shows the BDR payment stream — the recent credits and what's coming).
# [v2.1.10] WIDENED TO 365 DAYS (the user's report: "is only displaying
# AAPL34 which is odd as there are some BDRs specifically for
# dividends, on previous versions of that tool, there were tons of
# BDRs with proventos") — the per-receipt stream pays quarterly or
# semiannually, so a 30-day window holds a handful of payers at best;
# a year of upcoming + recent payments reads the BDR universe the
# subtab was split off to show.
_BDR_UNION_WINDOW_DAYS = 365


def _bdr_b3_union(ddm_bdrs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The B3 cash_dividends BDR rows the DDM agenda misses.

    Reads the b3-dividends source (the per-ticker sync the company page
    fires) for *34/35/36 tickers, windows to upcoming + the last 30
    days, dedupes the share classes (ProventosService._pick_class_row's
    own rule) and the DDM rows themselves (the 5-day/2% merge rule the
    per-ticker walk rides). Any failure answers [] — the DDM story
    stays, never a broken page.
    """
    today = _date.today()
    window = (today - _td(days=_BDR_UNION_WINDOW_DAYS)).isoformat()
    try:
        from data_sources.b3.dividends.catalog import \
            connect as _b3_connect
        conn = _b3_connect(read_only=True)
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT ticker, label, isin_code, approved_on, "
                "       last_date_prior, payment_date, rate, related_to "
                "FROM cash_dividends "
                "WHERE (ticker LIKE '%34' OR ticker LIKE '%35' "
                "   OR ticker LIKE '%36')"
                "  AND ((payment_date IS NOT NULL AND payment_date >= ?)"
                "    OR (last_date_prior IS NOT NULL"
                "        AND last_date_prior >= ?))",
                (window, window)).fetchall()]
        finally:
            conn.close()
    except Exception:
        return []
    if not rows:
        return []
    from webui.services.empresa.proventos import _TYPES
    from webui.services.empresa.proventos import ProventosService

    groups: dict[tuple, list[dict]] = {}
    order: list[tuple] = []
    for r in rows:
        key = (r.get("ticker"), r.get("label"), r.get("approved_on"),
               r.get("last_date_prior"), r.get("payment_date"),
               r.get("related_to"))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)
    out: list[dict[str, Any]] = []
    for key in order:
        grp = groups[key]
        tk = str(key[0] or "")
        keep = (ProventosService._pick_class_row(grp, tk)
                if len(grp) > 1 else grp[0])
        try:
            rate = float(keep.get("rate"))
        except (TypeError, ValueError):
            continue
        if not tk or rate is None:
            continue
        tipo = _TYPES.get((keep.get("label") or "").strip().upper(),
                          ("Dividendo", "div"))[0]
        ex = str(keep.get("last_date_prior") or "")[:10]
        pay = str(keep.get("payment_date") or "")[:10]
        # the DDM rows WIN on collision (the same 5-day/2% merge rule
        # the per-ticker events walk rides — no double counting)
        dup = False
        for d in ddm_bdrs:
            if str(d.get("ticker") or "").upper() != tk:
                continue
            d_ex = str(d.get("ex_date") or d.get("record_date") or "")[:10]
            d_pay = str(d.get("payment_date") or "")[:10]
            near = any(bool(a and b and abs((_date.fromisoformat(a)
                    - _date.fromisoformat(b)).days) <= 5)
                       for a, b in ((d_ex, ex), (d_pay, pay)) if a and b)
            try:
                dv = float(d.get("value"))
                close_rate = abs(dv - rate) <= max(0.0005, abs(dv) * 0.02)
            except (TypeError, ValueError):
                close_rate = False
            if near and (close_rate or d.get("value") is None):
                dup = True
                break
        if dup:
            continue
        out.append({
            "ticker": tk, "tipo": tipo, "value": rate,
            "record_date": str(keep.get("approved_on") or "")[:10],
            "ex_date": ex, "payment_date": pay,
            "source": "b3",
        })
    return out


def _plain_pct(v: float, decimals: int = 1) -> str:
    """41.49 → '41,5%' (unsigned, PT-BR comma).

    [v2.1.15] mistral F1 (the v2.1.14 review) — the replace was INVERTED
    ("," → "."), a no-op on a string that already carries a dot: every
    cell rendered "41.5%" in a PT-BR app, the exact opposite of the
    docstring (and of the acoes.py twin, which never regressed).
    """
    return f"{v:.{decimals}f}".replace(".", ",") + "%"


def _last_obs(agenda: list[dict[str, Any]]) -> str | None:
    """[v2.1.14] The agenda's freshest DDM record date — the freshness
    line's "obs" stamp.

    The DDM rows carry record_date (registro) — the observation the
    sync actually wrote; the B3-union rows ride a "source": "b3" tag
    and their approved_on dates are not DDM observations (the union
    window also stretches a year into the future — a payment date
    would lie as "last obs"). Fallback when no DDM row carries a
    date: the first UPCOMING payment date in the whole agenda.
    """
    recs = [str(d.get("record_date") or "")[:10]
            for d in agenda if d.get("source") != "b3"]
    recs = [r for r in recs if r]
    if recs:
        return max(recs)
    # [1.0.0.67] the Brasília clock (openai's P2 on the .66 — the
    # same fix the calendar's own today reads below): a UTC server
    # classified a payment wrong at the boundary
    from webui.ports import brazil_now as _brazil_now
    today = (_brazil_now() or _dt.datetime.now()).strftime("%Y-%m-%d")
    pays = sorted({str(d.get("payment_date") or "")[:10]
                   for d in agenda if d.get("payment_date")})
    for p in pays:
        if p >= today:
            return p
    return None


def _period_kpi(divs: list[dict[str, Any]],
                window_label: str) -> dict[str, Any] | None:
    """[v2.2.0] openai's v2.1.13.1 review — the PERIOD BADGE: the
    natives and the BDRs read DIFFERENT windows (the natives follow the
    agenda's current sync window, the BDRs a rolling 365-day read),
    but both KPI sets looked same-window — inviting a comparison the
    data does not make. The badge names the FIRST/LAST event dates the
    summary actually used, so the two reads stop pretending to be
    contemporaneous."""
    dates = sorted(
        str(d.get("payment_date") or d.get("ex_date") or "")[:10]
        for d in divs
        if (d.get("payment_date") or d.get("ex_date")))
    if not dates:
        return None
    return kpi(
        "Período da agenda",
        f"{_fmt_data(dates[0])} – {_fmt_data(dates[-1])}",
        f"Primeiro e último evento que ESTE resumo usa ({window_label}) "
        "— compare os períodos antes de comparar os números entre "
        "subabas (nativos e BDRs leem janelas diferentes).")


def _split(agenda: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    """(natives, bdrs) — the BDR predicate applied once."""
    natives = [d for d in agenda if not _is_bdr(d.get("ticker", ""))]
    bdrs = [d for d in agenda if _is_bdr(d.get("ticker", ""))]
    return natives, bdrs


def _distribution_chart(title: str, divs: list[dict[str, Any]],
                        description: str) -> dict[str, Any]:
    """The 8-bucket grouped bar (Dividendo vs JCP) — the static's chart."""
    b = _bucketize(divs)
    return chart_section(
        title,
        {
            "type": "bar",
            "data": {
                "labels": b["labels"],
                "datasets": [
                    {"label": "Dividendo", "data": b["dividendo"],
                     "backgroundColor": _C_DIV},
                    {"label": "JCP", "data": b["jcp"],
                     "backgroundColor": _C_JCP},
                ],
            },
            "options": {
                "interaction": {"mode": "index", "intersect": False},
                "scales": {
                    "x": {"title": {"display": True,
                                    "text": "Faixa de valor (R$)"}},
                    "y": {"title": {"display": True,
                                    "text": "Quantidade de proventos"},
                          "beginAtZero": True},
                },
                "tooltipUnit": " proventos",
            },
        },
        description=description,
    )


def _agenda_table(title: str, divs: list[dict[str, Any]],
                  description: str, note: str) -> dict[str, Any]:
    """The sortable agenda table (the static's, tooltip on the ticker).

    [1.0.0.24] the default order became EX DATE DESC (the rows group
    by their ex date, newest group first — the positioning read: the
    ex date is the deadline to own the share, the value sort stayed a
    header-click away) and the "Ex" column renamed itself "ex date"
    (B3's own term — one column header that says what it carries
    without the header-click guess)."""
    # [v1.28.6 fix 1] The user's color schemes on every row:
    #   Código — the ticker-ending pill (skills/_colors/vocab.py)
    #   Tipo   — the proventos pastel badge (skills/_colors/proventos.py)
    #   Valor  — the DPA range chip (skills/_colors/dpa.py)
    from skills._colors.vocab import ticker_suffix_color, ticker_suffix_label
    from skills._colors.proventos import provento_color
    from skills._colors.dpa import dpa_range_color

    def _tk_cell(tk: str) -> dict:
        c: dict[str, Any] = {"text": tk,
                             "pill": ticker_suffix_color(tk)}
        lab = ticker_suffix_label(tk)
        if _is_bdr(tk):
            c["tooltip"] = ("BDR — Brazilian Depositary Receipt "
                            "(empresa estrangeira negociada na B3).")
        elif lab:
            c["tooltip"] = lab
        return c

    def _tipo_cell(tipo: str) -> dict:
        key = "jcp" if (tipo or "").strip().upper() in ("JCP", "JRS",
                "JRS CAP PROPRIO") else "div"
        c = provento_color(key)
        return {"text": tipo or "—", "prov": c}

    def _valor_cell(value) -> dict | str:
        if value is None:
            return "—"
        try:
            c = dpa_range_color(float(value))
            return {"text": _brl(value), "dpa": c}
        except (TypeError, ValueError):
            return "—"

    rows: list[list[Any]] = []
    # [1.0.0.24] ex date DESC is the table's own default (the sort the
    # header-click resets to — the description below says so).
    for d in _by_ex_desc(divs):
        ticker = d.get("ticker", "") or ""
        rows.append([
            _tk_cell(ticker),
            _tipo_cell(d.get("tipo", "")),
            _valor_cell(d.get("value")),
            _fmt_data(d.get("record_date", "")) or "—",
            _fmt_data(d.get("ex_date", "")) or "—",
            _fmt_data(d.get("payment_date", "")) or "—",
        ])
    tbl = table_section(
        title,
        ["Código", "Tipo", "Valor (R$)", "Registro", "ex date",
         "Pagamento"],
        rows,
        description=description,
        note=note,
    )
    tbl["sortable"] = True
    return tbl


def _top_empresas_chart(title: str, empresas: list[dict[str, Any]],
                        metric: str, description: str) -> dict[str, Any]:
    """Top 10 empresas bar — ONE dataset, every bar in its own DPA color.

    [1.0.0.24] the rework (the user's ask: useful charts): the old
    two-dataset B3-peach/BDR-slate pair retired — the classe picker
    already separates the classes, so the chart answers the VALUE
    question instead. Each bar wears the DPA range chip color of its
    own number (the same skills/_colors/dpa scale the tables' Valor
    cells wear — one vocabulary, the chart and the table beside it
    agree)."""
    from skills._colors.dpa import dpa_range_color
    key = (lambda e: e.get("total_value") or 0.0) if metric == "value" \
        else (lambda e: e.get("events") or 0)
    # the COLOR basis is always a DPA number: the bar's own total on
    # the value chart; the per-event AVERAGE on the events chart (a
    # count is not a DPA — the avg paints "how big each payout is"
    # while the height answers "how many").
    ckey = (lambda e: e.get("total_value") or 0.0) \
        if metric == "value" else (lambda e: e.get("avg_value") or 0.0)
    top = sorted(empresas, key=key, reverse=True)[:10]
    labels = [e["ticker"] for e in top]
    data = [round(key(e), 6) for e in top]
    colors = [dpa_range_color(float(ckey(e) or 0.0))["bg"] for e in top]
    # [v2.1.12] mistral 3 — the y-axis says what it sums: POR AÇÃO
    # (the values are per-share rates summed across events, never cash).
    y_title = "Valor somado por ação (R$)" if metric == "value" \
        else "Nº de eventos"
    return chart_section(
        title,
        {
            "type": "bar",
            "data": {
                "labels": labels,
                "datasets": [
                    {"label": "Top 10", "data": data,
                     "backgroundColor": colors},
                ],
            },
            "options": {
                "scales": {
                    "y": {"title": {"display": True, "text": y_title},
                          "beginAtZero": True},
                },
                "tooltipUnit": " R$" if metric == "value" else " eventos",
            },
        },
        description=description,
    )


def _tipo_mix_chart(rows: list[dict[str, Any]],
                    empresas: list[dict[str, Any]],
                    classe_label: str) -> dict[str, Any]:
    """[1.0.0.24] Dividendo vs JCP — the COMPOSITION chart (the user's
    ask: useful charts): a stacked bar per top empresa, one Dividendo
    segment + one JCP segment (both DPA sums — per-share, never cash).
    The palette is the registry's own proventos pair (Dividendo rich
    peach #F9CEA2 · JCP deep pink #ECA6A6 — skills/_colors/proventos,
    the same colors the Tipo badges wear; the JCP share of the stack
    is the IR-credit read the doughnut already gives the B3 overview).
    """
    by_tk: dict[str, list[dict]] = {}
    for d in rows:
        by_tk.setdefault(d.get("ticker", "") or "", []).append(d)

    def _is_jcp(tipo: Any) -> bool:
        return (tipo or "").strip().upper() in ("JCP", "JRS",
                                               "JRS CAP PROPRIO")

    top = sorted(
        (e for e in empresas if e.get("events")),
        key=lambda e: e.get("total_value") or 0.0, reverse=True)[:10]
    labels = [e["ticker"] for e in top]
    div = [round(_sum_by_field(
        [d for d in by_tk.get(e["ticker"], []) if not _is_jcp(d.get("tipo"))],
        "value"), 6) for e in top]
    jcp = [round(_sum_by_field(
        [d for d in by_tk.get(e["ticker"], []) if _is_jcp(d.get("tipo"))],
        "value"), 6) for e in top]
    return chart_section(
        "Dividendo vs JCP — Top 10 Empresas",
        {
            "type": "bar",
            "data": {
                "labels": labels,
                "datasets": [
                    {"label": "Dividendo", "data": div,
                     "backgroundColor": _C_DIV},
                    {"label": "JCP", "data": jcp,
                     "backgroundColor": _C_JCP},
                ],
            },
            "options": {
                "scales": {
                    "x": {"stacked": True},
                    "y": {"title": {"display": True,
                                    "text": "Soma de DPA (R$/ação)"},
                          "stacked": True, "beginAtZero": True},
                },
                "tooltipUnit": " R$",
            },
        },
        description=(
            "A composição do provento das 10 maiores pagadoras por "
            "valor somado (" + classe_label + ") — o Dividendo (pêssego) "
            "é isento de IR para a pessoa física; o JCP (rosa) tem "
            "crédito tributário. Empresas diferentes não se somam em "
            "caixa: os valores são SOMAS DE DPA por ação."
        ),
    )


# ── service ─────────────────────────────────────────────────────────────────
class DividendosService:
    """Mercado page / Proventos family — 4 subtab payloads (FLAT, no
    ticker).

    [1.0.0.24] the Visão Geral subtab LABEL became "B3" (its URL slug
    /webui/mercado/proventos/b3; the old visao-geral slug stays an alias
    in nav.py) — the subtab reads B3 natives only, exactly as before;
    the label finally says what it scopes. Por Empresa and Calendário
    take the ?classe= picker (see their own docstrings).
    """

    # ── B3 (natives — the "main display") ─────────────────────────────
    def overview(self) -> dict[str, Any]:
        """O que a agenda B3 paga — os proventos das ações listadas.

        Landing subtab: the static's whole 1-tab content, scoped to the
        B3 natives (the BDRs have their own subtab) — the KPIs grow from
        4 to 6 (Empresas Pagadoras + Valor Mediano), the distribution
        keeps the 8 faixas, and the Dividendo/JCP doughnut is NEW.
        """
        agenda = _agenda()
        if agenda is None:
            return error_payload("", _ERR)
        natives, bdrs = _split(agenda)
        if not natives:
            return error_payload(
                "", "Sem proventos B3 na agenda atual — a janela pode "
                "estar vazia; sincronize a fonte ddm-dividends ou "
                "consulte a subaba BDRs.")
        summ = _summarize(natives)
        b = _bucketize(natives)

        # ── KPIs (6) ────────────────────────────────────────────────────────
        biggest = summ.get("biggest") or {}
        kpis: list[dict[str, Any]] = [
            kpi("Total de Proventos B3", _int(summ["total"]),
                f"Dividendo: {_int(summ['by_tipo']['Dividendo'])} | "
                f"JCP: {_int(summ['by_tipo']['JCP'])}. Os "
                f"{_int(len(bdrs))} proventos dos BDRs (tickers "
                "terminados em 34) estão na subaba BDRs."),
            kpi("Empresas Pagadoras", _int(summ["tickers"]),
                "Tickers B3 distintos com evento na agenda."),
            kpi("Soma de DPA (por evento)", _brl(summ["total_value"]),
                # [v2.1.14] openai P2 — the label says what it sums: DPA
                # per event summed across the agenda (per-share values,
                # never the cash paid — the tooltip's own warning).
                "SOMA dos dividendos por ação (DPA) de cada evento — "
                "empresas diferentes não se somam em caixa; é a leitura "
                "de escala da agenda, não o valor pago."),
        ]
        if biggest.get("ticker"):
            kpis.append(kpi(
                "Maior Provento", _brl(biggest["value"]),
                f"{biggest['ticker']} ({biggest['tipo']}) — pagamento em "
                f"{_fmt_data(biggest.get('payment_date', ''))}."))
        if summ["median_value"] is not None:
            kpis.append(kpi(
                "Valor Mediano", _brl(summ["median_value"]),
                "Metade dos eventos paga menos que isso — o centro que "
                "os outliers não puxam (média: "
                f"{_brl(summ['mean_value'])})."))
        if summ["next_payment_date"]:
            kpis.append(kpi(
                "Próximo Pagamento", _fmt_data(summ["next_payment_date"]),
                "A próxima data de pagamento da agenda B3."))
        # [v2.2.0] the period badge — see _period_kpi.
        _pb = _period_kpi(
            natives, "a janela da sincronização ddm-dividends")
        if _pb:
            kpis.append(_pb)

        # ── Sections ────────────────────────────────────────────────────────
        below_1 = sum(b["totals"][:5])
        sections: list[dict[str, Any]] = [
            _distribution_chart(
                "Distribuição por Faixa de Valor",
                natives,
                "A quantidade de proventos B3 por faixa de valor (R$), "
                "agrupada por tipo — Dividendo (pêssego) vs JCP (salmão). "
                "Faixas: <0,05 | 0,05-0,10 | 0,10-0,25 | 0,25-0,50 | "
                "0,50-1,00 | 1,00-2,00 | 2,00-5,00 | ≥5,00 — barras "
                "lado a lado (não empilhadas). Abaixo de R$ 1,00: "
                f"{_plain_pct(100.0 * below_1 / summ['total']) if summ['total'] else '-'} "
                "dos eventos."),
            chart_section(
                "Dividendo vs JCP",
                {
                    "type": "doughnut",
                    "data": {
                        "labels": ["Dividendo", "JCP"],
                        "datasets": [{
                            "label": "Proventos",
                            "data": [summ["by_tipo"]["Dividendo"],
                                     summ["by_tipo"]["JCP"]],
                            "backgroundColor": [_C_DIV, _C_JCP],
                        }],
                    },
                    "options": {
                        "cutout": "45%",
                        "plugins": {"legend": {"display": True,
                                               "position": "top"}},
                        "tooltipUnit": " eventos",
                    },
                },
                description=(
                    "A divisão dos eventos por tipo — o JCP (Juros sobre "
                    "Capital Próprio) tem crédito tributário de IR; o "
                    "dividendo é isento para a pessoa física."
                ),
            ),
            _agenda_table(
                "Agenda de Proventos B3",
                natives,
                # [1.0.0.24] the default order became ex date DESC (the
                # _agenda_table rework — the positioning read).
                f"Os {_int(len(natives))} proventos das ações B3 (sem "
                "BDRs). Clique no cabeçalho para ordenar (padrão: ex "
                "date DESC); datas em dd/mm/aaaa.",
                "A agenda é uma janela móvel: cada sincronização da "
                "fonte ddm-dividends traz o mês corrente. Os BDRs "
                "reciprocam na subaba BDRs; as agregações por empresa e "
                "por data estão em Por Empresa e Calendário.",
            ),
        ]

        # [v2.1.14] the freshness line (the mercado freshness round —
        # juros.py's own template): the source, the freshest DDM record
        # date + the last sync, above the KPIs. NOT monthly — the
        # agenda is a rolling window, no calendar cadence to check.
        from webui.services.freshness import freshness_line
        from skills._freshness import get_freshness
        out = {"status": "ok", "kpis": kpis, "sections": sections}
        try:
            _fr = freshness_line([{"label": "DDM Dividendos",
                                   "sync": "ddm-dividends",
                                   "last_obs": _last_obs(agenda),
                                   "monthly": False}],
                                  get_freshness())
            if _fr:
                out["freshness"] = _fr
        except Exception:
            pass
        return out

    # ── BDRs ────────────────────────────────────────────────────────────────
    def bdrs(self) -> dict[str, Any]:
        """E os BDRs — os proventos dos recibos *34.

        The BDR twin of the Visão Geral: same KPI set, same distribution
        scale — the payout-per-receipt universe (R$ 1,70-6,32) that
        justified the split, visible in the right tail of the chart.
        """
        agenda = _agenda()
        if agenda is None:
            return error_payload("", _ERR)
        _natives, bdrs = _split(agenda)
        # [v2.1.14] THE BDRX SEED STATUS (roadmap): the BDR coverage
        # rides the BDRX constituents seed ([1.0.0.32] the index query
        # engine's public bdrx_tickers, the promoted seam —
        # an OFFLINE index.db read, the same list sync_all seeds from);
        # the page now SAYS which state it is in instead of reading as
        # a thin agenda with no why. try/except — a broken index db
        # must never break this page ("unavailable" is the honest
        # worst case).
        try:
            from data_sources.b3.index.query_engine import bdrx_tickers
            bdrx_tks = bdrx_tickers()
        except Exception:
            bdrx_tks = []
        if not bdrs:
            msg = ("Sem BDRs na agenda atual — a janela (próximos 12 "
                   "meses) não tem eventos *34 gravados. Sincronize a "
                   "fonte dividends (B3) na página Sincronização — a "
                   "sincronização agora COBRE os constituintes do BDRX "
                   "(só os BDRs que você abriu na página da empresa "
                   "eram sincronizados antes).")
            if not bdrx_tks:
                # [v2.1.14] the seed itself is down — the next sync may
                # STILL miss the universe. Say so, or the re-sync will
                # read as broken when it was blind.
                msg += (" BDRX indisponível — sem os constituintes, a "
                        "cobertura BDR pode estar incompleta.")
            return error_payload("", msg)
        # The note the healthy paths carry: full-coverage seed or the
        # softer "already-synced only" when the index read is down.
        if bdrx_tks:
            bdrx_note = (f"Semente BDRX: {len(bdrx_tks)} tickers — a "
                         "agenda BDR cobre os constituintes do índice.")
        else:
            bdrx_note = ("BDRX indisponível neste momento — agenda BDR "
                         "limitada aos tickers já sincronizados.")
        summ = _summarize(bdrs)
        b = _bucketize(bdrs)

        # ── KPIs (6) ────────────────────────────────────────────────────────
        biggest = summ.get("biggest") or {}
        kpis: list[dict[str, Any]] = [
            kpi("Total de Proventos BDR", _int(summ["total"]),
                f"Dividendo: {_int(summ['by_tipo']['Dividendo'])} | "
                f"JCP: {_int(summ['by_tipo']['JCP'])}. BDRs = Brazilian "
                "Depositary Receipts — ações de empresas estrangeiras "
                "negociadas na B3 (tickers terminados em 34)."),
            kpi("Empresas Pagadoras (BDR)", _int(summ["tickers"]),
                "Recibos *34 distintos com evento na agenda — cada BDR "
                "é uma empresa estrangeira."),
            kpi("Soma de DPA (BDR)", _brl(summ["total_value"]),
                # [v2.1.14] openai P2 — the BDR twin of the Visão Geral's
                # relabel: per-receipt values summed per event, never
                # the cash paid.
                "SOMA dos dividendos por recibo de cada evento — "
                "pagamentos em R$ de empresas estrangeiras via B3; não é "
                "o caixa pago."),
        ]
        if biggest.get("ticker"):
            kpis.append(kpi(
                "Maior Provento (BDR)", _brl(biggest["value"]),
                f"{biggest['ticker']} ({biggest['tipo']}) — pagamento em "
                f"{_fmt_data(biggest.get('payment_date', ''))}."))
        if summ["median_value"] is not None:
            kpis.append(kpi(
                "Valor Mediano (BDR)", _brl(summ["median_value"]),
                "Metade dos eventos BDR paga menos que isso (média: "
                f"{_brl(summ['mean_value'])})."))
        if summ["next_payment_date"]:
            kpis.append(kpi(
                "Próximo Pagamento (BDR)",
                _fmt_data(summ["next_payment_date"]),
                "A próxima data de pagamento dos BDRs."))
        # [v2.2.0] the period badge — see _period_kpi (the BDR twin
        # names the rolling 365-day window the BDR agenda reads).
        _pb = _period_kpi(
            bdrs, "a janela móvel de 365 dias da agenda BDR")
        if _pb:
            kpis.append(_pb)

        # ── Sections ────────────────────────────────────────────────────────
        above_1 = sum(b["totals"][5:])
        sections: list[dict[str, Any]] = [
            _distribution_chart(
                "Distribuição por Faixa de Valor — BDRs",
                bdrs,
                "A mesma escala de 8 faixas, agora só com os BDRs — os "
                "pagamentos por recibo vivem num universo de valor "
                "próprio: a distribuição estica para a direita ("
                f"{_plain_pct(100.0 * above_1 / summ['total']) if summ['total'] else '-'} "
                "acima de R$ 1,00) enquanto a das ações B3 se concentra "
                "abaixo disso. É por isso que a subaba B3 os separa."),
            _agenda_table(
                "Agenda de Proventos — BDRs",
                bdrs,
                # [1.0.0.24] the ex date DESC default (the _agenda_table
                # rework — the same positioning read as the B3 table).
                f"Os {_int(len(bdrs))} proventos dos BDRs; o ⓘ do código "
                "explica o recibo. Mesmo contrato da tabela B3: "
                "ordenável, padrão ex date DESC.",
                "BDRs pagam em R$ na B3, mas o valor por recibo reflete "
                "o dividendo da ação estrangeira — não comparável "
                "direto com o por ação das empresas brasileiras. "
                "[v2.1.10 → v2.1.11] A janela cobre os próximos 12 "
                "meses + os últimos 12 meses (a sincronização da fonte "
                "dividends agora cobre os constituintes do BDRX; a "
                "janela de leitura é a mesma da sincronização — 365 "
                "dias). " + bdrx_note,
            ),
        ]

        return {"status": "ok", "kpis": kpis, "sections": sections}

    # ── Por Empresa ─────────────────────────────────────────────────────────
    # [1.0.0.24] THE CLASS PICKER — the signature follows the registry's
    # ``(ticker, **params)`` dispatch contract (the Investidores family's
    # own documented pattern): the family is market-wide, so the
    # ``ticker`` slot reads "" and stays unused — it is the POSITIONAL
    # args carrier the endpoint's forwarded params ride on — while
    # ``classe`` is the ?classe= pill row's param (B3 the default, the
    # main display; bdrs/todas the other two). dispatch forwards a param
    # solely to adapters whose method declares it, so every other
    # mercado family ignores ?classe= exactly like they ignore ?date=.
    def empresas(self, ticker: str = "",
                 classe: str = "b3") -> dict[str, Any]:
        """Quem paga — a agenda agregada por empresa.

        The aggregation the flat table hid: per-ticker event count,
        summed/avg/max value, last payment. [1.0.0.24] the ?classe=
        picker scopes the whole payload (B3 natives by default — the
        value ranking no longer mixes the BDRs' per-receipt universe
        in; the picker's three states share ONE predicate with the
        B3/BDRs subtab pair).
        """
        agenda = _agenda()
        if agenda is None:
            return error_payload("", _ERR)
        # [1.0.0.24] the classe slice: "b3" → natives only (the default
        # the pill row lights), "bdrs" → the *34 receipts, "todas" → the
        # whole agenda (the old behavior, one click away). A hand-typed
        # unknown value falls back to the default (the honest landing,
        # never an empty page).
        classe = classe if classe in _CLASSES else "b3"
        classe_label = _CLASSES[classe]
        rows = _classe_rows(agenda, classe)
        if not rows:
            return error_payload(
                "", "Sem proventos desta classe na agenda atual — troque "
                "a classe acima ou sincronize a fonte ddm-dividends.")
        empresas = _by_empresa(rows)
        if not empresas:
            return error_payload("", _ERR)

        by_value = empresas                     # already total_value DESC
        by_events = sorted(empresas,
                           key=lambda e: -e["events"])
        n_events = sum(e["events"] for e in empresas)
        # [1.0.0.24] the fifth KPI reads the FULL agenda's mix (the
        # number that says what the picker FILTERED OUT — computing it
        # over the filtered slice would read "0%" on every B3 render):
        # B3/BDRs name the OTHER side's share; "todas" names the BDR
        # share of the mixed view.
        all_empresas = _by_empresa(agenda)
        n_all = sum(e["events"] for e in all_empresas)
        n_bdr_all = sum(e["events"] for e in all_empresas
                        if e["is_bdr"])
        biggest_single = max(
            (e for e in empresas if e["max_event"]),
            key=lambda e: e["max_event"]["value"], default=None)

        # ── KPIs (5) ────────────────────────────────────────────────────────
        kpis: list[dict[str, Any]] = [
            kpi("Maior Pagadora", by_value[0]["ticker"],
                f"{_brl(by_value[0]['total_value'])} somados em "
                f"{by_value[0]['events']} "
                f"evento{'s' if by_value[0]['events'] != 1 else ''} "
                f"({classe_label})."),
            kpi("Mais Eventos", by_events[0]["ticker"],
                f"{_int(by_events[0]['events'])} eventos na agenda — a "
                "atividade recorrente."),
        ]
        if biggest_single and biggest_single["max_event"]:
            me = biggest_single["max_event"]
            kpis.append(kpi(
                "Maior Provento Individual",
                _brl(me["value"]),
                f"{biggest_single['ticker']} ({me['tipo']}) — pagamento "
                f"em {_fmt_data(me.get('payment_date', ''))}."))
        kpis.append(kpi(
            "Média de Eventos",
            f"{(n_events / len(empresas)):.1f}".replace(".", ","),
            f"{_int(n_events)} eventos ÷ {_int(len(empresas))} "
            "pagadoras da agenda."))
        if classe == "bdrs":
            kpis.append(kpi(
                "Eventos B3",
                _plain_pct(100.0 * (n_all - n_bdr_all) / n_all)
                if n_all else "-",
                f"{_int(n_all - n_bdr_all)} de {_int(n_all)} eventos da "
                "agenda completa vêm das ações B3 — a fatia que a classe "
                "atual deixa de fora (subaba B3)."))
        else:
            kpis.append(kpi(
                "Eventos BDR",
                _plain_pct(100.0 * n_bdr_all / n_all) if n_all else "-",
                f"{_int(n_bdr_all)} de {_int(n_all)} eventos da agenda "
                "completa vêm de BDRs — o detalhe está na subaba BDRs."))

        # ── Sections ────────────────────────────────────────────────────────
        sections: list[dict[str, Any]] = [
            _top_empresas_chart(
                "Top 10 Empresas — Valor Total",
                empresas, "value",
                "As 10 maiores pagadoras (" + classe_label + ") por "
                "VALOR SOMADO POR AÇÃO — cada barra na cor da sua "
                "própria faixa de DPA (a mesma escala de chips da "
                "tabela ao lado: quanto mais azul, mais alto o "
                "provento por ação)."),
            _top_empresas_chart(
                "Top 10 Empresas — Nº de Eventos",
                empresas, "events",
                "As 10 empresas com mais eventos na agenda (quem paga "
                "várias vezes no mês) — a cor segue o DPA MÉDIO de cada "
                "uma (o tamanho da barra conta, a cor dimensiona)."),
            # [1.0.0.24] the composition chart — Dividendo vs JCP per
            # top empresa (the "useful charts" ask).
            _tipo_mix_chart(rows, empresas, classe_label),
        ]

        # [v1.28.6 fix 1] ticker-ending pills on Empresa + DPA chips on
        # the value columns (the same schemes as the agenda table).
        from skills._colors.vocab import ticker_suffix_color, ticker_suffix_label
        from skills._colors.dpa import dpa_range_color

        def _dpa_cell(v) -> Any:
            if v is None:
                return "—"
            try:
                return {"text": _brl(v), "dpa": dpa_range_color(float(v))}
            except (TypeError, ValueError):
                return "—"

        rows_out: list[list[Any]] = []
        for e in empresas:
            me = e.get("max_event") or {}
            tcell: dict[str, Any] = {"text": e["ticker"],
                                     "pill": ticker_suffix_color(e["ticker"])}
            lab = ticker_suffix_label(e["ticker"])
            if e["is_bdr"]:
                tcell["tooltip"] = ("BDR — Brazilian Depositary Receipt "
                                    "(empresa estrangeira negociada na B3).")
            elif lab:
                tcell["tooltip"] = lab
            rows_out.append([
                tcell,
                "BDR" if e["is_bdr"] else "B3",
                _int(e["events"]),
                _dpa_cell(e["total_value"]),
                _dpa_cell(e["avg_value"]),
                _dpa_cell(me.get("value")),
                _fmt_data(e["last_payment"]) or "—",
            ])
        tbl = table_section(
            "Todas as Empresas",
            ["Empresa", "Classe", "Eventos", "Valor Total (R$/ação)",
             "Média (R$/ação)", "Máximo (R$/ação)", "Último Pagamento"],
            rows_out,
            description=(
                f"A agenda agregada por empresa ({classe_label}): "
                f"{_int(len(empresas))} pagadoras — eventos, valor total, "
                "média, máximo e o último pagamento (padrão: Valor Total "
                "DESC; o ⓘ da empresa explica a classe). Os valores são "
                "SOMAS DE VALORES POR AÇÃO (DPA somado entre eventos), "
                "não caixa."
            ),
            note=(
                "A coluna Tipo por evento (Dividendo/JCP) está na agenda "
                "completa — B3 e BDRs; a pill acima troca a classe desta "
                "tabela (a URL carrega a escolha: ?classe=)."
            ),
        )
        tbl["sortable"] = True
        sections.append(tbl)

        return {"status": "ok", "kpis": kpis, "sections": sections}

    # ── Calendário ──────────────────────────────────────────────────────────
    # [1.0.0.24] THE CLASS PICKER — the empresas() twin: the ``(ticker,
    # **params)`` dispatch contract (the ticker slot reads "" and stays
    # unused — the positional args carrier) + the ?classe= pill row's
    # param (B3 the default; bdrs/todas the other two). Only the two
    # aggregation subtabs declare it — every other mercado family
    # ignores ?classe= exactly like they ignore ?date=.
    def calendario(self, ticker: str = "",
                   classe: str = "b3") -> dict[str, Any]:
        """Quando cai — os pagamentos por data.

        The time dimension: one row per payment date (pago vs a pagar
        against today), with the day's main payers. The agenda is a
        rolling window — each sync brings the current month.
        [1.0.0.24] the ?classe= picker scopes the whole payload (B3
        natives by default — the same predicate the empresas subtab
        rides), and the chart became the LIFECYCLE calendar: four
        series (Anunciado · Data ex · Pago · A pagar) sharing one
        date axis — one event now shows at every date it lives through,
        not only its payment day.
        """
        agenda = _agenda()
        if agenda is None:
            return error_payload("", _ERR)
        # [1.0.0.24] the classe slice (the empresas() twin — normalize
        # first, slice second; an unknown value falls back to the
        # default).
        classe = classe if classe in _CLASSES else "b3"
        classe_label = _CLASSES[classe]
        scoped = _classe_rows(agenda, classe)
        if not scoped:
            return error_payload(
                "", "Sem proventos desta classe na agenda atual — troque "
                "a classe acima ou sincronize a fonte ddm-dividends.")
        days = _by_day(scoped, top=6)
        if not days:
            return error_payload(
                "", "Sem datas de pagamento na agenda — sincronize a "
                "fonte ddm-dividends.")

        # [1.0.0.67] THE BRASÍLIA CLOCK (openai's P2 on the .66): the
        # paid/upcoming split, the A Pagar KPI and the next-payment
        # pick read the calendar date in São Paulo, never the host
        # wall clock — a UTC server classified a payment wrong
        # around the boundary.
        from webui.ports import brazil_now as _brazil_now
        today = (_brazil_now() or _dt.datetime.now()).strftime(
            "%Y-%m-%d")
        upcoming = [d for d in days if d["date"] >= today]
        paid = [d for d in days if d["date"] < today]
        busiest = max(days, key=lambda d: d["events"])
        next_day = upcoming[0] if upcoming else days[-1]
        # [v2.1.14] openai P2 — with NO upcoming dates left in the
        # window, days[-1] is the LAST day with an event (a paid one):
        # the KPI used to show it under a "Próximo" label. The label
        # now says what it is ("Último Pagamento") and the tooltip
        # says why — the entirely-empty agenda keeps its own error
        # path above.
        next_label = "Próximo Pagamento"
        next_tip = (f"{_int(next_day['events'])} evento"
                    f"{'s' if next_day['events'] != 1 else ''} · "
                    f"{_brl(next_day['value'])} no dia.")
        if not upcoming:
            next_label = "Último Pagamento"
            next_tip += (" Sem pagamentos futuros na agenda — mostrando "
                         "o último dia com evento.")

        # ── KPIs (4) ────────────────────────────────────────────────────────
        kpis: list[dict[str, Any]] = [
            kpi(next_label, _fmt_data(next_day["date"]), next_tip),
            kpi("A Pagar",
                _int(sum(d["events"] for d in upcoming)),
                f"{_brl(sum(d['value'] for d in upcoming))} em "
                f"{_int(len(upcoming))} data"
                f"{'s' if len(upcoming) != 1 else ''} a partir de "
                f"{_fmt_data(today)} ({classe_label})."),
            kpi("Já Pago",
                _int(sum(d["events"] for d in paid)),
                f"{_brl(sum(d['value'] for d in paid))} em "
                f"{_int(len(paid))} data"
                f"{'s' if len(paid) != 1 else ''} na janela."),
            kpi("Dia com Mais Pagamentos", _fmt_data(busiest["date"]),
                f"{_int(busiest['events'])} eventos · "
                f"{_brl(busiest['value'])} no dia."),
        ]

        # ── Sections ────────────────────────────────────────────────────────
        # [1.0.0.24] THE LIFECYCLE CALENDAR (the user's ask: useful
        # charts) — one x axis over EVERY date the agenda lives
        # through (registro · ex · pagamento), four series that each
        # carry values only where they apply (null elsewhere): the
        # stacked columns read as one timeline — anunciado (verde
        # claro), data ex (verde), pago (azul), a pagar (azul claro).
        # Chart.js stacks the shared column and skips the nulls, so a
        # date that is only an ex date wears one green segment.
        # ISO labels on purpose — renderValChart formats date axes
        # client-side (the fluxo daily-chart contract).
        sums: dict[str, dict[str, float]] = {}
        for key in ("record_date", "ex_date", "payment_date"):
            for d in scoped:
                dt = str(d.get(key) or "")[:10]
                if not dt:
                    continue
                try:
                    val = float(d.get("value") or 0.0)
                except (TypeError, ValueError):
                    continue
                # a date only carries the roles that actually happened
                # on it (an absent role is a null, never a 0 — a zero
                # would paint an empty segment in the stack)
                day = sums.setdefault(dt, {})
                day[key] = day.get(key, 0.0) + val
        labels = sorted(sums)

        def _series(key: str, only_paid: bool | None = None) \
                -> list[float | None]:
            out: list[float | None] = []
            for dt in labels:
                if dt not in sums or key not in sums[dt]:
                    out.append(None)
                    continue
                if only_paid is True and dt >= today:
                    out.append(None)
                    continue
                if only_paid is False and dt < today:
                    out.append(None)
                    continue
                out.append(round(sums[dt][key], 6))
            return out

        sections: list[dict[str, Any]] = [
            chart_section(
                "Ciclo por Dia — Anúncio, Ex e Pagamento",
                {
                    "type": "bar",
                    "data": {
                        "labels": labels,
                        "datasets": [
                            {"label": "Anunciado",
                             "data": _series("record_date"),
                             "backgroundColor": _C_ANNC},
                            {"label": "Data ex",
                             "data": _series("ex_date"),
                             "backgroundColor": _C_EXDT},
                            {"label": "Pago",
                             "data": _series("payment_date", only_paid=True),
                             "backgroundColor": _C_PAID},
                            {"label": "A pagar",
                             "data": _series("payment_date",
                                            only_paid=False),
                             "backgroundColor": _C_TOPAY},
                        ],
                    },
                    "options": {
                        "scales": {
                            "x": {"stacked": True},
                            "y": {"title": {"display": True,
                                            # [v2.1.14] openai P2 — the
                                            # daily bars SUM per-share
                                            # amounts across securities
                                            # (DPA somado do dia), not
                                            # cash paid: the axis says
                                            # what it measures.
                                            "text": "Soma de DPA (R$/ação)"},
                                  "stacked": True, "beginAtZero": True},
                        },
                        "tooltipUnit": " R$",
                    },
                },
                description=(
                    "O ciclo inteiro por data (" + classe_label + "): "
                    "quando o provento é anunciado (verde claro), quando "
                    "é a data ex (verde — o prazo para estar posicionado), "
                    "e quando o dinheiro cai — pago (azul) vs a pagar "
                    "(azul claro, a partir de hoje). Um mesmo evento "
                    "aparece nas suas três datas. A agenda é uma janela "
                    "móvel: cada sincronização da fonte ddm-dividends "
                    "traz o mês corrente."
                ),
            ),
        ]

        # [v1.28.6 fix 1] DPA chips on the value columns (same scheme as
        # the agenda table); [v2.1.11] the payers column joins the
        # schemes (the user's ask: "apply company name and DPA color
        # schemes to those") — each payer rides as {tk, val_br, dpa}
        # and the client paints the tkPill + the DPA chip (the same
        # pair the widgets/tables wear, one vocabulary).
        from skills._colors.dpa import dpa_range_color

        def _dpa_cell(v) -> Any:
            if v is None:
                return "—"
            try:
                return {"text": _brl(v), "dpa": dpa_range_color(float(v))}
            except (TypeError, ValueError):
                return "—"

        def _payers_cell(pairs: list[tuple[str, Any]]) -> Any:
            if not pairs:
                return "—"
            out = []
            for t, v in pairs:
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    continue
                out.append({"tk": str(t), "val_br": _brl(fv),
                            "dpa": dpa_range_color(fv)})
            return {"payers": out} if out else "—"

        # [1.0.0.67] THE BDR COLUMNS READ THE WHOLE AGENDA (the
        # user's report: "valor BDR (R$/ação) display just 0,000000 —
        # it doesnt display the values that i can see in proventos/
        # bdrs"): the .66 computed the BDR count/value from the
        # CLASSE-FILTERED rows, so the default b3 view answered
        # dead zeros on every row — the BDR columns are ABOUT the
        # BDRs, they carry the day's BDR story from the FULL agenda
        # regardless of the class filter (the same read the BDRs
        # page serves).
        bdr_by_date: dict[str, dict[str, Any]] = {}
        for d in _by_day(list(agenda), top=1):
            bdr_by_date[d["date"]] = d

        rows: list[list[Any]] = []
        for d in reversed(days):                     # newest first
            payers_cell = _payers_cell(d["payers"])
            tip = " · ".join(f"{t}: {_brl(v)}" for t, v in d["payers"])
            _bdr = bdr_by_date.get(d["date"]) or {}
            # [1.0.0.67] the user's own reorder: Valor Total · Valor
            # BDR first, then the QUANTITY columns (Dividendos · JPC
            # — how many events of each type), then the per-type
            # R$/ação pair, payers last.
            rows.append([
                {"text": _fmt_data(d["date"]),
                 "tooltip": f"Maiores pagadores do dia: {tip}."},
                _int(d["events"]),
                _int(_bdr.get("bdr_events") or 0),
                _dpa_cell(d["value"]),
                _dpa_cell(_bdr.get("bdr_value")),
                # the per-type QUANTITIES (the user's ask: "before
                # dividendos (R$/ação) and jcp (R$/ação) add
                # dividendos and jcp with quantity of each")
                _int(d.get("div_events") or 0),
                _int(d.get("jpc_events") or 0),
                _dpa_cell(d.get("div_value")),
                _dpa_cell(d.get("jpc_value")),
                payers_cell,
            ])
        tbl = table_section(
            "Calendário de Pagamentos",
            ["Data", "Eventos", "BDRs", "Valor Total (R$/ação)",
             "Valor BDR (R$/ação)", "Dividendos", "JPC",
             "Dividendos (R$/ação)", "JPC (R$/ação)",
             "Principais Pagadores"],
            rows,
            description=(
                "Um dia por linha (" + classe_label + "): eventos, "
                "quantos são BDRs, o valor total e o valor BDR do dia "
                "(a coluna BDR lê a agenda INTEIRA, não só a classe "
                "filtrada), as quantidades e as somas por tipo — "
                "Dividendos e JPC — e os principais pagadores "
                "(o ⓘ da data carrega o top-6 do dia). Os valores são "
                "SOMAS DE VALORES POR AÇÃO (DPA somado entre eventos do "
                "dia), não caixa. [1.0.0.68] As somas são por LINHA "
                "LISTADA na agenda — um emissor com mais de uma "
                "classe/BDR no mesmo dia soma uma vez por linha, não "
                "uma por emissor. Mais recentes primeiro; clique no "
                "cabeçalho para ordenar."
            ),
            note=(
                "A janela cobre o mês corrente da agenda — datas sem "
                "evento não aparecem (a soma dos dias é o total da "
                "janela, não do ano). A pill acima troca a classe (a URL "
                "carrega a escolha: ?classe=)."
            ),
        )
        tbl["sortable"] = True
        sections.append(tbl)

        return {"status": "ok", "kpis": kpis, "sections": sections}

"""webui/services/carteira/portfolio_yearly.py — [1.0.0.58] THE 📋
RESUMO TAB, THE SPREADSHEET'S OWN SHAPE (the user's ask: "check the
pdfs i want for all the years and for each year, with a selection to
choose the desired year, current should be default … i want it the
way its structured on the pdfs as i had on my spreadsheet" — the
ALL.pdf view (one row per ANO + a Total row) and the YEAR.pdf view
(one row per mês Jan..Dez + a Total row), the SAME 14 columns both
views own:

  Total · % Total · Lucro · % Lucro · Proventos · % Prov · Realizado
  · Taxas · IR · Compra · Venda · Aporte · MAX · MIN

THE MATH, each column's own honest read (the sheet's own identity
holds row for row — pinned by the suite):

  · LUCRO — realizado + a variação NÃO realizada do período
    (marcado a mercado), BRUTO de taxas: the sheet's own identity
    Total = Lucro + Proventos − Taxas forces the split — taxas
    live in THEIR column alone, never inside Lucro (the engine
    re-walks the app's own PM ladder with fees ZEROED — the same
    _ticker_ladder, never a forked numeric). [1.0.0.58] the Δ
    reads the book's state at the period's OWN edges — qty · PM ·
    close at the period's start (strictly before it) and at its
    end (inclusive) — so a sell between pregões never leaks its
    realized leg into the next month's unrealized (the honest
    month's Lucro is the month's own economics: the pre-58 walk
    re-used the last walk-date's state and answered Fev −50 for a
    book that had actually earned +50 that month — the walk's
    telescoping still summed, but every month after a sell wore
    the wrong split);
  · REALIZADO — the fee-free PM ladder's own per-tx realized deltas
    (sell × (price − PM), shorts first-class, corp-aware);
  · PROVENTOS — the gross PAID proventos the book was entitled to
    (rate × qty at the data com, pay date inside the period — the
    same entitlement join the 🪙 Proventos view reads);
  · TAXAS — the txs' own fees, settled in the period;
  · IR — the IR tab's own engine (DARFs devidos + IRRF estimados
    sobre operações, mês a mês — an ESTIMATE, disclosed in the
    notes; IRRF de proventos não está no banco);
  · COMPRA / VENDA — the period's traded money (qty × price, gross
    of fees — the volume that crossed the book);
  · APORTE — net deposits (aportes − retiradas; negative = net
    withdrawal, exactly the sheet's own signed column);
  · MAX / MIN — the patrimônio extremes over the period's pregões
    (the same per-date equity walk: qty-at-date × close-at-date;
    a period that starts empty never answers a 0,00 minimum);
  · TOTAL — Lucro + Proventos − Taxas (the sheet's identity);
  · % — each value over the patrimônio total médio do período
    (ações + caixa, the caixa's own balance curve): the return on
    average capital, one divisor per row (a period without a
    positive divisor answers "—", never a % over nothing).

The client paints the numbers with FONT colors (the user's rule)
and the table carries the export quartet (💾 Exportar a tabela ·
🖼️ PNG · 📊 XLSX · 📄 HTML), the year selector defaulting to the
CURRENT year.
"""
from __future__ import annotations

import bisect as _bs
import math
from datetime import date as _date
from typing import Any

from webui.ports import brazil_now as _brazil_now
from webui.services.carteira.portfolio import portfolio_service
from webui.services.carteira import portfolio_provents as _pprov
from webui.services.carteira import portfolio_perf as _perf
from webui.services.carteira.portfolio_provents import _scope_accounts


_MONTHS = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
           "Jul", "Ago", "Set", "Out", "Nov", "Dez")

# the sheet's own columns, in the sheet's own order — the label the
# client renders, the key the row carries, and the shape each value
# wears (the format helper's name)
YRLY_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("Total", "total", "rs2"),
    ("% Total", "pt", "pct"),
    ("Lucro", "lucro", "n2"),
    ("% Lucro", "pl", "pct"),
    ("Proventos", "prov", "n2"),
    ("% Prov", "pp", "pct"),
    ("Realizado", "realizado", "n2"),
    ("Taxas", "taxas", "n2"),
    ("IR", "ir", "n2"),
    ("Compra", "compra", "n0"),
    ("Venda", "venda", "n0"),
    ("Aporte", "aporte", "n0"),
    ("MAX", "max", "rs0"),
    ("MIN", "min", "rs0"),
)


# ── the sheet's own number shapes ───────────────────────────────────────

def _ptbr(v: float, dec: int) -> str:
    s = f"{v:,.{dec}f}"
    return s.replace(",", "\u0001").replace(".", ",") \
            .replace("\u0001", ".")


def _n2(v: float | None) -> str:
    """'73.944,00' / '-224.660,00' — no prefix, 2 decimals (Lucro,
    Proventos, Realizado, Taxas, IR)."""
    if v is None:
        return "—"
    return _ptbr(float(v), 2)


def _n0(v: float | None) -> str:
    """'810.599' / '-77.000' — no prefix, no decimals (Compra, Venda,
    Aporte — the sheet's own integer reads)."""
    if v is None:
        return "—"
    return _ptbr(float(v), 0)


def _rs2(v: float | None) -> str:
    """'R$ 72.950,58' / '-R$ 168.051,07' — the Total column."""
    if v is None:
        return "—"
    v = float(v)
    return ("-" if v < 0 else "") + "R$ " + _ptbr(abs(v), 2)


def _rs0(v: float | None) -> str:
    """'R$ 75.767' / '-R$ 200' — the MAX/MIN columns (the sheet's own
    integer patrimônio reads)."""
    if v is None:
        return "—"
    v = float(v)
    return ("-" if v < 0 else "") + "R$ " + _ptbr(abs(v), 0)


def _pct(v: float | None) -> str:
    """'38,29%' / '-20,11%' — the three % columns."""
    if v is None:
        return "—"
    v = float(v)
    if abs(v) < 0.005:
        v = 0.0
    return _ptbr(v, 2) + "%"


_FMTS = {"rs2": _rs2, "rs0": _rs0, "n2": _n2, "n0": _n0, "pct": _pct}


def _brazil_today() -> _date:
    _bn = _brazil_now()
    return _bn.date() if _bn is not None else _date.today()


def yearly_summary_report(scope: str = "all") -> dict[str, Any]:
    """The 📋 Resumo tab's own walk — the sheet's 14 columns, one row
    per ANO (the 'Todos os anos' view) and one row per MÊS inside every
    year (the per-year view), both with their Total row. See the
    module docstring for the column semantics."""
    svc = portfolio_service()
    snap = svc._snapshot()
    if not snap["users"]:
        return {"ok": True, "empty": "no_users"}
    accounts = _scope_accounts(snap, scope)
    if not accounts:
        return {"ok": True, "empty": "no_accounts"}
    account_ids = {a["id"] for a in accounts}
    txs = [t for t in snap["txs"] if t.get("account_id") in account_ids]
    funds = [f for f in (snap.get("funds") or [])
             if f.get("account_id") in account_ids]
    today = _brazil_today().isoformat()

    # [v2.2.1.16] the settled/future seam (the perf window's own
    # rule): scheduled money never enters the period's story
    txs_s = [t for t in txs if str(t.get("date") or today) <= today]
    funds_s = [f for f in funds if str(f.get("date") or today) <= today]
    if not txs_s and not funds_s:
        return {"ok": True, "empty": "no_txs"}

    first_year = min(
        [int(str(t.get("date") or today)[:4]) for t in txs_s]
        + [int(str(f.get("date") or today)[:4]) for f in funds_s])
    last_year = int(today[:4])
    years = list(range(first_year, last_year + 1))
    window_start = f"{first_year}-01-01"

    # ── the FEE-FREE PM ladders (the sheet's Lucro is bruto de taxas:
    # the identity Total = Lucro + Proventos − Taxas owns the split —
    # the SAME _ticker_ladder engine re-run over fee-zeroed copies,
    # never a forked numeric; account_id="" keeps the memo OUT so the
    # real ladders' cache never sees the fee-free rows)
    by_acc: dict[str, list[dict]] = {}
    for t in txs_s:
        by_acc.setdefault(t.get("account_id") or "", []).append(t)
    ladders: dict[str, tuple[list[str], list[dict]]] = {}
    for acc_id, acc_txs in by_acc.items():
        feeless = [{**t, "fees": 0.0} for t in acc_txs]
        for tk in sorted({t.get("ticker") for t in acc_txs
                          if t.get("ticker")}):
            lad = svc._ticker_ladder(feeless, tk, account_id="")
            ladders[f"{acc_id}\u0001{tk}"] = (
                [r["date"] for r in lad], lad)

    # ── the price maps (ONE per ticker, the whole window) ──────────
    tickers = sorted({t.get("ticker") for t in txs_s if t.get("ticker")})
    price_dates: dict[str, list[str]] = {}
    price_closes: dict[str, list[float]] = {}
    no_prices: list[str] = []
    for tk in tickers:
        try:
            dts, cls = _perf._price_map(tk, window_start, today)
        except Exception:
            dts, cls = [], []
        if not dts:
            no_prices.append(tk)
            continue
        price_dates[tk] = list(dts)
        price_closes[tk] = list(cls)

    # ── the per-date flow buckets (the txs' own money) ─────────────
    buyvol: dict[str, float] = {}
    sellvol: dict[str, float] = {}
    fees_by: dict[str, float] = {}
    for t in txs_s:
        if t.get("type") not in ("buy", "sell"):
            continue
        d = str(t.get("date") or today)
        qty = float(t.get("quantity") or 0.0)
        price = float(t.get("price") or 0.0)
        gross = abs(qty) * price
        if t.get("type") == "buy":
            buyvol[d] = buyvol.get(d, 0.0) + gross
        else:
            sellvol[d] = sellvol.get(d, 0.0) + gross
        fees_by[d] = fees_by.get(d, 0.0) + float(t.get("fees") or 0.0)

    # the realized deltas, per date, off the fee-free ladders
    real_by: dict[str, float] = {}
    for _, (lad_dates, lad) in ladders.items():
        for r in lad:
            dr = r.get("delta_realized") or 0.0
            if dr:
                d = str(r.get("date") or "")
                real_by[d] = real_by.get(d, 0.0) + float(dr)

    # ── the proventos, per PAY date (the 🪙 view's own join) ────────
    prov_by: dict[str, float] = {}
    if tickers:
        events_map = _pprov._events_many(tickers, offline=True) or {}
        events_map = {tk: (events_map.get(tk) or []) for tk in tickers}
    else:
        events_map = {}
    for tk in tickers:
        for ev in events_map.get(tk) or []:
            ex = str(ev.get("ex_date") or "")[:10]
            pay = str(ev.get("pay_date") or "")[:10]
            rate = ev.get("rate")
            if not ex or ex > today or rate is None or not pay:
                continue
            if pay > today:
                continue                 # scheduled, never a receipt
            valor = 0.0
            for key, (lad_dates, lad) in ladders.items():
                if key.split("\u0001", 1)[1] != tk:
                    continue
                qty = _pprov._qty_at(lad, lad_dates, ex)
                valor += max(0.0, qty) * float(rate)
            if valor > 0:
                prov_by[pay] = prov_by.get(pay, 0.0) + valor

    # ── the net aportes, per date (the sheet's signed column) ──────
    aporte_by: dict[str, float] = {}
    for f in funds_s:
        d = str(f.get("date") or today)
        amt = float(f.get("amount") or 0.0)
        aporte_by[d] = aporte_by.get(d, 0.0) + (
            amt if f.get("kind") == "deposit" else -amt)

    # ── the IR, per month (the IR tab's own engine — an estimate) ──
    ir_by_month: dict[str, float] = {}
    ir_ok = True
    try:
        from webui.services.carteira import ir_helper as _ir
        rep = _ir.ir_report(scope, "")
        if rep.get("ok"):
            for u in rep.get("users") or []:
                for m in u.get("months") or []:
                    k = str(m.get("month") or "")[:7]
                    if not k:
                        continue
                    v = ((m.get("irrf_s") or 0.0)
                         + (m.get("irrf_d") or 0.0)
                         + (m.get("due_s") or 0.0)
                         + (m.get("due_d") or 0.0))
                    ir_by_month[k] = ir_by_month.get(k, 0.0) + v
    except Exception:
        ir_ok = False
        ir_by_month = {}

    # ── the caixa balance curve (the % divisor's cash leg) ─────────
    try:
        led = _perf.cash_ledger(scope, offline=True, _snap=snap,
                                _txs=txs, _funds=funds)
        _balance_at = led["balance_at"]
    except Exception:
        _balance_at = None                    # type: ignore[assignment]

    # ── THE DAILY WALK (one pass, the whole window) ────────────────
    # union of every pregão any held ticker quoted; per date: the
    # equity (Σ qty × close) — the MAX/MIN extremes' own walk — and
    # the TOTAL wealth (equity + caixa saldo, the % divisor's read)
    union: set[str] = set()
    for tk in price_dates:
        for d in price_dates[tk]:
            if window_start <= d <= today:
                union.add(d)
    dates = sorted(union)
    equity: list[float] = []
    for d in dates:
        eq = 0.0
        for key, (lad_dates, lad) in ladders.items():
            tk = key.split("\u0001", 1)[1]
            dts = price_dates.get(tk)
            if not dts:
                continue
            i = _bs.bisect_right(dts, d) - 1
            if i < 0:
                continue
            qty = _pprov._qty_at(lad, lad_dates, d)
            if abs(qty) <= 1e-9:
                continue
            eq += qty * price_closes[tk][i]
        equity.append(eq)
    wealth = [e + (_balance_at(d) if _balance_at else 0.0)
             for e, d in zip(equity, dates)]

    def _unrl_at(t: str, incl: bool) -> float:
        """[1.0.0.58] The mark-to-market unrealized at instant ``t``:
        Σ qty × (último close − PM), every leg read at the instant's
        OWN state — qty/PM from the ladder (the txs dated ≤ t when
        incl, strictly < t when not — the period's two edges) and
        the close from the last pregão on the same side of the
        edge. A sell between pregões therefore lands its realized
        leg in the month it happened, never silently in the next
        month's unrealized (the pre-58 read re-used the last
        walk-date's qty and answered Fev −50 for a +50 month)."""
        tot = 0.0
        for key, (lad_dates, lad) in ladders.items():
            tk = key.split("\u0001", 1)[1]
            dts = price_dates.get(tk)
            if not dts:
                continue
            ic = ((_bs.bisect_right if incl else _bs.bisect_left)
                  (dts, t)) - 1
            il = (_bs.bisect_right if incl else _bs.bisect_left)(
                lad_dates, t)
            if ic < 0 or il == 0:
                continue
            r = lad[il - 1]
            q = float(r["run_qty"])
            if abs(q) <= 1e-9:
                continue
            tot += q * (price_closes[tk][ic] - float(r["run_pm"]))
        return tot

    def _period_row(label: str, start: str, end: str,
                   current: bool) -> dict[str, Any]:
        """One row of the sheet — every column read over [start, end]."""
        lo = _bs.bisect_left(dates, start)
        hi = _bs.bisect_right(dates, end)
        span = dates[lo:hi]
        # the valuation window — from the first date the book held
        # anything (a period that starts empty never answers a 0,00
        # minimum; leading flat dates stay out of MAX/MIN)
        vals: list[float] = []
        for i in range(lo, hi):
            v = equity[i]
            if vals or abs(v) > 1e-9:
                vals.append(v)
        max_v = max(vals) if vals else None
        min_v = min(vals) if vals else None
        # the inclusive [start, end] key window — end + "\uffff" keeps
        # the end's own dates inside the string compare
        d_end = end + "\uffff"
        # Lucro = realizado + Δ não realizado (fee-free both legs),
        # the Δ read at the period's OWN edges — the state at the
        # instant the period opens (strictly before its first day)
        # and at the instant it closes (its last day, inclusive)
        realized = math.fsum(v for d, v in real_by.items()
                             if start <= d <= d_end)
        un_start = _unrl_at(start, False)
        un_end = _unrl_at(d_end, True)
        taxas = math.fsum(v for d, v in fees_by.items()
                          if start <= d <= d_end)
        prov = math.fsum(v for d, v in prov_by.items()
                         if start <= d <= d_end)
        compra = math.fsum(v for d, v in buyvol.items()
                           if start <= d <= d_end)
        venda = math.fsum(v for d, v in sellvol.items()
                          if start <= d <= d_end)
        aporte = math.fsum(v for d, v in aporte_by.items()
                           if start <= d <= d_end)
        ir = math.fsum(v for k, v in ir_by_month.items()
                       if start[:7] <= k <= end[:7])
        lucro = realized + (un_end - un_start)
        total = lucro + prov - taxas
        # the % divisor — the period's average TOTAL wealth
        if span:
            avg_w = math.fsum(wealth[lo:hi]) / len(span)
        else:
            avg_w = None
        if avg_w is not None and abs(avg_w) < 0.005:
            avg_w = None

        def _pct_of(v: float) -> float | None:
            if avg_w is None or avg_w <= 0:
                return None
            return round(v / avg_w * 100.0, 2)

        row: dict[str, Any] = {"label": label, "current": current}
        raws = {
            "total": round(total, 2), "pt": _pct_of(total),
            "lucro": round(lucro, 2), "pl": _pct_of(lucro),
            "prov": round(prov, 2), "pp": _pct_of(prov),
            "realizado": round(realized, 2),
            "taxas": round(taxas, 2), "ir": round(ir, 2),
            "compra": round(compra, 0), "venda": round(venda, 0),
            "aporte": round(aporte, 0),
            "max": (round(max_v, 0) if max_v is not None else None),
            "min": (round(min_v, 0) if min_v is not None else None),
        }
        for _, key, shape in YRLY_COLUMNS:
            row[f"{key}_raw"] = raws[key]
            row[f"{key}_br"] = _FMTS[shape](raws[key])
        return row

    # ── the 'Todos os anos' view (ALL.pdf): one row per ANO + Total
    all_rows = [
        _period_row(str(y), f"{y}-01-01", f"{y}-12-31", y == last_year)
        for y in years]
    all_total = _period_row("Total", f"{first_year}-01-01",
                            f"{last_year}-12-31", False)

    # ── the per-year view (YEAR.pdf): Jan..Dez + Total ─────────────
    by_year: dict[str, dict[str, Any]] = {}
    for y in years:
        mrows = []
        for m in range(1, 13):
            ms = f"{y}-{m:02d}"
            me = f"{y}-{m:02d}-31"
            mrows.append(_period_row(
                _MONTHS[m - 1], f"{ms}-01", me, ms == today[:7]))
        ytot = _period_row("Total", f"{y}-01-01", f"{y}-12-31",
                           y == last_year)
        by_year[str(y)] = {"rows": mrows, "total": ytot}

    notes: list[str] = []
    if no_prices:
        notes.append(
            "Sem cotação histórica para " + ", ".join(no_prices)
            + " — o patrimônio desses papéis ficou fora do resumo.")
    notes.append(
        "Lucro = realizado + variação não realizada, bruto de taxas; "
        "Total = Lucro + Proventos − Taxas (a própria conta da "
        "planilha). Compra/Venda são os volumes financeiros; Aporte é "
        "líquido (aportes − retiradas).")
    notes.append(
        "MAX/MIN — o patrimônio em ações nos pregões do período "
        "(quantidade × cotação do pregão); a linha Total carrega o "
        "maior MAX e o menor MIN do recorte.")
    notes.append(
        "% — sobre o patrimônio total médio do período (ações + "
        "caixa).")
    if ir_ok:
        notes.append(
            "IR — estimativa do motor da aba IR (DARFs devidos + "
            "IRRF estimados sobre operações); IRRF de proventos não "
            "está no banco.")
    else:
        notes.append(
            "IR — leitura indisponível agora (o motor da aba IR "
            "falhou neste escopo).")
    return {
        "ok": True, "empty": None,
        "scope_label": _scope_label_safe(snap, scope),
        "current_year": last_year,
        "years": list(reversed(years)),
        "months_labels": list(_MONTHS),
        "all": {"rows": all_rows, "total": all_total},
        "by_year": by_year,
        "notes": notes,
    }


def _scope_label_safe(snap: dict, scope: str) -> str:
    try:
        return _pprov._scope_label(snap, scope)
    except Exception:
        return scope

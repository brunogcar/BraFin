"""webui/services/carteira/portfolio_yearly.py — [1.0.0.57] THE 📋
RESUMO TAB (the user's ask: "before tab 📌 Posições lets add new tab
to show Resumo", built over the spreadsheet's own columns — "MAX and
MIN are the patrimonio, the rest i guess you can figure out whats
what and how to calc it").

ONE YEAR PER ROW — the money story the sheet told, computed from the
app's own engines (never a forked numeric):

  · APORTES / RETIRADAS — the 💰 Caixa ledger's deposits and
    withdrawals settled in the year (the money that crossed the
    account's border);
  · COMPRAS / VENDAS — the txs' applied and returned money
    (qty × price ± fees, the engine's own signed convention);
  · PROVENTOS — the gross PAID proventos the book's long legs were
    entitled to in the year (the same entitlement join the 🪙
    Proventos view reads: rate × position at the data com, pay
    date inside the year);
  · PATRIMÔNIO (fim) — the book's value at the year's LAST pregão
    with quotes (Σ qty-at-date × close, corporate-action aware —
    the ladder's own run_qty pairs each date with that date's raw
    close);
  · MAX / MIN — the year's patrimônio extremes over the VALUATION
    window (from the first date the book held anything — a year
    that starts empty never answers a 0,00 minimum);
  · VARIAÇÃO — (fim − início) ÷ início, the year's patrimônio move.

The client paints the numbers with FONT colors (the user's ask:
"instead of color background, use the colors to the font") and the
table carries the Posições family's own export quartet (💾 PNG ·
📊 XLSX · 📄 HTML).
"""
from __future__ import annotations

import bisect as _bs
import math
from datetime import date as _date
from typing import Any

from webui.ports import brazil_now as _brazil_now
from webui.services.carteira.portfolio import (
    _brl_auto as _brl,
    portfolio_service,
)
from webui.services.carteira import portfolio_provents as _pprov
# [the test-fake seam] the sibling's own module-level scope reader
# (portfolio's twin is a service method — the provents module owns
# the plain function every report reads)
from webui.services.carteira.portfolio_provents import _scope_accounts


def _brazil_today() -> _date:
    _bn = _brazil_now()
    return _bn.date() if _bn is not None else _date.today()


def yearly_summary_report(scope: str = "all") -> dict[str, Any]:
    """The 📋 Resumo tab's own walk — one row per year, the sheet's
    columns, the app's numbers. See the module docstring for the
    column semantics."""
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
    # rule): scheduled money never enters the year's story
    txs = [t for t in txs if str(t.get("date") or today) <= today]
    funds = [f for f in funds if str(f.get("date") or today) <= today]
    if not txs and not funds:
        return {"ok": True, "empty": "no_txs"}

    first_year = min(
        [int(str(t.get("date") or today)[:4]) for t in txs]
        + [int(str(f.get("date") or today)[:4]) for f in funds])
    last_year = int(today[:4])

    # ── the money flows, per year ─────────────────────────────────
    flows: dict[int, dict[str, float]] = {}
    for y in range(first_year, last_year + 1):
        flows[y] = {"aportes": 0.0, "retiradas": 0.0,
                    "compras": 0.0, "vendas": 0.0, "prov": 0.0}
    for f in funds:
        y = int(str(f.get("date") or today)[:4])
        if y not in flows:
            continue
        amount = float(f.get("amount") or 0.0)
        if f.get("kind") == "deposit":
            flows[y]["aportes"] += amount
        elif f.get("kind") == "withdraw":
            flows[y]["retiradas"] += amount
    for t in txs:
        y = int(str(t.get("date") or today)[:4])
        if y not in flows:
            continue
        qty = float(t.get("quantity") or 0.0)
        price = float(t.get("price") or 0.0)
        fees = float(t.get("fees") or 0.0)
        gross = abs(qty) * price
        if t.get("type") == "sell":
            flows[y]["vendas"] += gross - fees
        else:
            flows[y]["compras"] += gross + fees

    # ── the ladders, ONCE (the proventos join and the patrimônio walk
    # read the same per-(account, ticker) rows — the engine's own
    # corp-aware run_qty, never a forked numeric)
    by_acc: dict[str, list[dict]] = {}
    for t in txs:
        by_acc.setdefault(t.get("account_id") or "", []).append(t)
    ladders: dict[str, tuple[list[str], list[dict]]] = {}
    for acc_id, acc_txs in by_acc.items():
        for tk in sorted({t.get("ticker") for t in acc_txs
                          if t.get("ticker")}):
            lad = svc._ticker_ladder(acc_txs, tk, account_id=acc_id)
            ladders[f"{acc_id}\u0001{tk}"] = (
                [r["date"] for r in lad], lad)

    # ── the proventos, per year (the 🪙 view's own join) ──────────
    # per (account, ticker) ladder → the entitled qty at each event's
    # data com; a PAID event's gross lands in its pay year
    tickers = sorted({t.get("ticker") for t in txs if t.get("ticker")})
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
                y = int(pay[:4])
                if y in flows:
                    flows[y]["prov"] += valor

    # ── the patrimônio walk (per-year MAX/MIN/fim) ────────────────
    # ONE price map per ticker for the whole window; the qty ladder
    # pairs each pregão date with that date's raw close (corp re-bases
    # live inside the ladder's run_qty, so a pre-split date meets the
    # pre-split close — the same pairing the evolução's equity line
    # rides)
    from webui.services.carteira import portfolio_perf as _perf
    window_start = f"{first_year}-01-01"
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

    def _equity_at(d: str) -> float:
        """The book's value at date d (Σ qty-at-d × close-at-d)."""
        total = 0.0
        for key, (lad_dates, lad) in ladders.items():
            tk = key.split("\u0001", 1)[1]
            dts = price_dates.get(tk)
            if not dts:
                continue
            # the close at (or the last one before) d — the ffilled
            # read, the evolução line's own convention
            i = _bs.bisect_right(dts, d) - 1
            if i < 0:
                continue
            qty = _pprov._qty_at(lad, lad_dates, d)
            if abs(qty) <= 1e-9:
                continue
            total += qty * price_closes[tk][i]
        return total

    rows: list[dict[str, Any]] = []
    for y in range(last_year, first_year - 1, -1):
        f = flows[y]
        # the year's pregão union (dates where ANY held ticker quoted)
        y_start, y_end = f"{y}-01-01", f"{y}-12-31"
        union: set[str] = set()
        for tk in price_dates:
            for d in price_dates[tk]:
                if y_start <= d <= y_end:
                    union.add(d)
        dates = sorted(union)
        # the VALUATION window — from the first date the book held
        # anything (a year that starts empty never answers a 0,00
        # minimum; the first year's window starts at the first
        # position, exactly where the sheet's own line begins)
        vals: list[float] = []
        for d in dates:
            v = _equity_at(d)
            if vals or abs(v) > 1e-9:
                vals.append(v)
        if vals:
            pat_raw = vals[-1]
            max_raw = max(vals)
            min_raw = min(vals)
            start_raw = vals[0]
            var_raw = ((pat_raw - start_raw) / abs(start_raw) * 100.0
                       if abs(start_raw) > 1e-9 else None)
        else:
            pat_raw = max_raw = min_raw = None
            var_raw = None
        rows.append({
            "ano": y,
            "current": y == last_year,
            "aportes_raw": round(f["aportes"], 2),
            "aportes_br": _brl(round(f["aportes"], 2)),
            "retiradas_raw": round(f["retiradas"], 2),
            "retiradas_br": _brl(round(f["retiradas"], 2)),
            "compras_raw": round(f["compras"], 2),
            "compras_br": _brl(round(f["compras"], 2)),
            "vendas_raw": round(f["vendas"], 2),
            "vendas_br": _brl(round(f["vendas"], 2)),
            "prov_raw": round(f["prov"], 2),
            "prov_br": _brl(round(f["prov"], 2)),
            "pat_raw": (round(pat_raw, 2)
                        if pat_raw is not None else None),
            "pat_br": _brl(round(pat_raw, 2)) if pat_raw is not None
                       else "—",
            "max_raw": (round(max_raw, 2)
                        if max_raw is not None else None),
            "max_br": _brl(round(max_raw, 2)) if max_raw is not None
                       else "—",
            "min_raw": (round(min_raw, 2)
                        if min_raw is not None else None),
            "min_br": _brl(round(min_raw, 2)) if min_raw is not None
                       else "—",
            "var_raw": (round(var_raw, 1) if var_raw is not None
                         else None),
            "var_br": (("+" if var_raw > 0 else "")
                       + f"{var_raw:.1f}".replace(".", ",") + "%"
                       if var_raw is not None else "—"),
        })

    notes: list[str] = []
    if no_prices:
        notes.append(
            "Sem cotação histórica para " + ", ".join(no_prices)
            + " — o patrimônio desses papéis ficou fora do ano.")
    return {
        "ok": True, "empty": None,
        "scope_label": _scope_label_safe(snap, scope),
        "years": rows,
        "notes": notes,
        "totals": {
            "aportes_br": _brl(round(
                math.fsum(r["aportes_raw"] for r in rows), 2)),
            "retiradas_br": _brl(round(
                math.fsum(r["retiradas_raw"] for r in rows), 2)),
            "compras_br": _brl(round(
                math.fsum(r["compras_raw"] for r in rows), 2)),
            "vendas_br": _brl(round(
                math.fsum(r["vendas_raw"] for r in rows), 2)),
            "prov_br": _brl(round(
                math.fsum(r["prov_raw"] for r in rows), 2)),
        },
    }


def _scope_label_safe(snap: dict, scope: str) -> str:
    try:
        return _pprov._scope_label(snap, scope)
    except Exception:
        return scope

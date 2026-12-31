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
    [1.0.0.59] THE DARK-WINDOW RULE (claude 2's P1 on the 58
    reviews, seeded and measured: a buy in 2024 over a price
    series that starts in 2025 answered Lucro 0,00 for 2024 and
    booked the whole move in 2025): a leg HELD at an edge whose
    series has no close at/before that edge is UNKNOWN, never a
    fabricated zero — the period answers '—' (raw None) with a
    note naming the ticker. The START edge owns one honest
    fallback: the series' first close INSIDE the period prices the
    position the moment it becomes observable (a leg sold inside
    the dark window stays dark — its realized leg already owns the
    story); the END edge never reaches outside its own period.
  · REALIZADO — the fee-free PM ladder's own per-tx realized deltas
    (sell × (price − PM), shorts first-class, corp-aware);
  · PROVENTOS — the PAID proventos the book was entitled to (rate ×
    qty at the data com — the tx ON the data com itself counts,
    the entitlement join the 🪙 Proventos view reads, bisect_right
    inclusive). [1.0.0.59] SIGNED (deepseek's P2-1: the 58 join
    clamped qty to max(0, ·) and a SHORT payer's debit silently
    vanished — the sheet answered a gross receipt that never
    happened): a short leg's provento is a DEBIT, the same signed
    contract the carteira ledger owns;
  · TAXAS — the txs' own fees, settled in the period;
  · IR — the IR tab's own engine (DARFs devidos + IRRF estimados
    sobre operações, mês a mês — an ESTIMATE, disclosed in the
    notes; IRRF de proventos não está no banco).
    [1.0.0.59] an UNAVAILABLE read answers '—', never a real-
    looking 0,00 (claude 1's P2-3 + openai's P3: the 58 except left
    ir_by_month empty and fsum answered 0,00; a non-ok engine
    answer got the same treatment — and the failure LOGS, so a
    real defect can't hide behind the honest note);
  · COMPRA / VENDA — the period's traded money (qty × price, gross
    of fees — the volume that crossed the book);
  · APORTE — net deposits (aportes − retiradas; negative = net
    withdrawal, exactly the sheet's own signed column);
  · MAX / MIN — the patrimônio extremes over the period's pregões
    (the same per-date equity walk: qty-at-date × close-at-date).
    [1.0.0.59] a day the book HOLDS anything is a valuation day
    even when the net equity reads exactly 0,00 (openai's P2: the
    58 window started at abs(v) > 1e-9, so a long+short book that
    offset to zero on its first quoted day skipped a genuine
    0,00 valuation);
  · TOTAL — Lucro + Proventos − Taxas (the sheet's identity);
  · % — each value over the patrimônio total médio do período
    (ações + caixa, the caixa's own balance curve, averaged over
    the period's pregões): the return on average capital, one
    divisor per row (a period without a positive divisor answers
    "—", never a % over nothing). [1.0.0.59] a caixa ledger that
    FAILS makes the % honestly unavailable (mistral's F6 + openai's
    P2 + deepseek's P2-4: the 58 fallback quietly degraded the
    divisor to equity-only while the note still said "ações +
    caixa") — the % answers '—' and the note owns the fallback.

[1.0.0.59] the response carries ``columns`` — the serialized
YRLY_COLUMNS map (label · key · shape) the tab renders from (openai's
P2: the JS re-declared the 14 headers by hand; ONE map, every
surface reads it) and the 🧱 Colunas manager orders.

The client paints the numbers with FONT colors (the user's rule)
and the table carries the export quartet (💾 Exportar · 🖼️ PNG · 📊
XLSX · 📄 HTML), the year selector defaulting to the CURRENT year.
"""
from __future__ import annotations

import bisect as _bs
import math
import sys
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
# wears (the format helper's name). [1.0.0.59] the R$ family grows
# (the user's ask: "R$ to those columns as well — Realizado · Taxas
# · IR · Compra · Venda · Aporte"): Lucro/Proventos keep the sheet's
# bare 2-decimal read, the six money columns wear the R$ shapes.
YRLY_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("Total", "total", "rs2"),
    ("% Total", "pt", "pct"),
    ("Lucro", "lucro", "n2"),
    ("% Lucro", "pl", "pct"),
    ("Proventos", "prov", "n2"),
    ("% Prov", "pp", "pct"),
    ("Realizado", "realizado", "rs2"),
    ("Taxas", "taxas", "rs2"),
    ("IR", "ir", "rs2"),
    ("Compra", "compra", "rs0"),
    ("Venda", "venda", "rs0"),
    ("Aporte", "aporte", "rs0"),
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
    Proventos — the sheet's own bare reads)."""
    if v is None:
        return "—"
    return _ptbr(float(v), 2)


def _n0(v: float | None) -> str:
    """'810.599' / '-77.000' — no prefix, no decimals (the sheet's
    own integer reads)."""
    if v is None:
        return "—"
    return _ptbr(float(v), 0)


def _rs2(v: float | None) -> str:
    """'R$ 72.950,58' / '-R$ 168.051,07' — the R$ 2-decimal reads
    (Total · Realizado · Taxas · IR — the user's 59 ask)."""
    if v is None:
        return "—"
    v = float(v)
    return ("-" if v < 0 else "") + "R$ " + _ptbr(abs(v), 2)


def _rs0(v: float | None) -> str:
    """'R$ 75.767' / '-R$ 200' — the R$ integer reads (Compra · Venda
    · Aporte · MAX · MIN — the sheet's own patrimônio/trade volumes)."""
    if v is None:
        return "—"
    v = float(v)
    return ("-" if v < 0 else "") + "R$ " + _ptbr(abs(v), 0)


def _pct(v: float | None) -> str:
    """'38,29%' / '-20,11%' — the three % columns. A REGISTERED
    variant of _fmt.pct (the ONE-HOME pin's own documented path):
    None → '—' (the sheet's em-dash placeholder, the same family
    rs2/rs0/n2/n0 own) + the ±0,005 zero-snap (never '-0,00%')."""
    if v is None:
        return "—"
    v = float(v)
    if abs(v) < 0.005:
        v = 0.0
    return _ptbr(v, 2) + "%"


_FMTS = {"rs2": _rs2, "rs0": _rs0, "n2": _n2, "n0": _n0, "pct": _pct}


def _brazil_today() -> _date:
    # [1.0.0.59] deepseek's P3-1 — ONE clock: the fallback is the
    # proventos family's own _today(), never the host's date.today
    return _pprov._today()


def _ir_month_key(m: dict) -> str:
    """[1.0.0.59] deepseek's P2-2 — the IR month key was an unchecked
    ``[:7]`` slice over whatever the engine answered: a shape drift
    (YYYY-MM-DD · date · int) would fail every slice compare SILENTLY
    and the IR column would read 0,00 forever with the suite green.
    Normalize (YYYY-MM · YYYY-MM-DD · date); anything else answers ''
    (dropped — a numeric pin owns the engine's own key)."""
    v = (m or {}).get("month")
    if isinstance(v, _date):
        return v.isoformat()[:7]
    s = str(v or "").strip()
    if len(s) >= 7 and s[4] == "-" and s[:4].isdigit():
        return s[:7]
    return ""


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
    # [1.0.0.59] openai's P2 — THE INPLIT DESTINATIONS join the walk:
    # the ladder engine reconstructs a destination position from the
    # corp row even with no later tx of its own, so the ticker set is
    # the txs' tickers ∪ the inplit new_tickers (a destination with no
    # later ordinary tx was invisible to the 58 walk — patrimônio
    # understated the moment the position migrated).
    def _acc_tickers(acc_txs: list[dict]) -> set[str]:
        out = {t.get("ticker") for t in acc_txs if t.get("ticker")}
        for t in acc_txs:
            nt = str(t.get("new_ticker") or "").strip().upper()
            if nt:
                out.add(nt)
        return out

    by_acc: dict[str, list[dict]] = {}
    for t in txs_s:
        by_acc.setdefault(t.get("account_id") or "", []).append(t)
    ladders: dict[str, tuple[list[str], list[dict]]] = {}
    for acc_id, acc_txs in by_acc.items():
        feeless = [{**t, "fees": 0.0} for t in acc_txs]
        for tk in sorted(_acc_tickers(acc_txs)):
            lad = svc._ticker_ladder(feeless, tk, account_id="")
            ladders[f"{acc_id}\u0001{tk}"] = (
                [r["date"] for r in lad], lad)

    # ── the price maps (ONE per ticker, the whole window) ──────────
    tickers = sorted(_acc_tickers(txs_s))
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

    # [1.0.0.59] the DARK-WINDOW tickers — held before their series'
    # first close (claude 2's P1: the 58 walk fabricated a zero at the
    # dark edge and booked the whole move in the first lit year): the
    # note names them so the '—' rows answer for themselves
    dark_start: list[str] = []
    for tk in price_dates:
        d0 = price_dates[tk][0]
        for key, (lad_dates, lad) in ladders.items():
            if key.split("\u0001", 1)[1] != tk:
                continue
            for r in lad:
                if abs(float(r.get("run_qty") or 0.0)) > 1e-9:
                    if r["date"] < d0:
                        dark_start.append(tk)
                    break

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
    # [1.0.0.59] SIGNED — a short leg's provento is a debit (deepseek's
    # P2-1): qty rides the ladder's own sign, the same contract the
    # carteira ledger and the 🪙 view own; the 58 max(0.0, ·) clamp
    # quietly vanished the debit and the sheet answered a gross
    # receipt that never happened.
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
                valor += qty * float(rate)
            if valor:
                prov_by[pay] = prov_by.get(pay, 0.0) + valor

    # ── the net aportes, per date (the sheet's signed column) ──────
    aporte_by: dict[str, float] = {}
    for f in funds_s:
        d = str(f.get("date") or today)
        amt = float(f.get("amount") or 0.0)
        aporte_by[d] = aporte_by.get(d, 0.0) + (
            amt if f.get("kind") == "deposit" else -amt)

    # ── the IR, per month (the IR tab's own engine — an estimate) ──
    # [1.0.0.59] an unavailable engine answers '—', never a 0,00
    # (claude 1's P2-3 + openai's P3): both failure shapes — the
    # raised exception AND the {"ok": False} answer — flip ir_ok and
    # the column reads None; the failure LOGS so a real defect can't
    # hide behind the honest note. The month key is normalized
    # (deepseek's P2-2), never a blind [:7].
    ir_by_month: dict[str, float] | None = {}
    ir_ok = True
    try:
        from webui.services.carteira import ir_helper as _ir
        rep = _ir.ir_report(scope, "")
        if not rep.get("ok"):
            raise ValueError(
                f"motor da aba IR respondeu ok={rep.get('ok')!r}")
        for u in rep.get("users") or []:
            for m in u.get("months") or []:
                k = _ir_month_key(m)
                if not k:
                    continue
                v = ((m.get("irrf_s") or 0.0)
                     + (m.get("irrf_d") or 0.0)
                     + (m.get("due_s") or 0.0)
                     + (m.get("due_d") or 0.0))
                ir_by_month[k] = ir_by_month.get(k, 0.0) + v
    except Exception as e:                     # noqa: BLE001 — logged
        ir_ok = False
        ir_by_month = None
        print(f"[webui] resumo: leitura do IR indisponível — {e}",
              file=sys.stderr)

    # ── the caixa balance curve (the % divisor's cash leg) ─────────
    # [1.0.0.59] a FAILED ledger makes the % unavailable, never a
    # silently equity-only divisor (mistral's F6 + openai's P2 +
    # deepseek's P2-4 on the 58 reviews): caixa_ok owns the verdict.
    caixa_ok = True
    try:
        led = _perf.cash_ledger(scope, offline=True, _snap=snap,
                                _txs=txs, _funds=funds)
        _balance_at = led["balance_at"]
    except Exception as e:                      # noqa: BLE001 — logged
        caixa_ok = False
        _balance_at = None                    # type: ignore[assignment]
        print(f"[webui] resumo: caixa indisponível ({e}) — o % "
              "responde '—'", file=sys.stderr)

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
    held_any: list[bool] = []
    for d in dates:
        eq = 0.0
        held = False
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
            held = True
            eq += qty * price_closes[tk][i]
        equity.append(eq)
        # [1.0.0.59] openai's P2 — held-ANYTHING is the window's own
        # gate, never the net equity's magnitude: a long+short book
        # that nets to exactly 0,00 on a quoted day still OWNS that
        # day's valuation (the 58 abs(v) > 1e-9 skip threw the honest
        # 0,00 out of MIN).
        held_any.append(held)
    wealth = [e + (_balance_at(d) if _balance_at else 0.0)
              for e, d in zip(equity, dates)]

    def _unrl_at(t: str, incl: bool,
                 fb_end: str | None = None) -> float | None:
        """[1.0.0.58] The mark-to-market unrealized at instant ``t``:
        Σ qty × (último close − PM), every leg read at the instant's
        OWN state — qty/PM from the ladder (the txs dated ≤ t when
        incl, strictly < t when not — the period's two edges) and
        the close from the last pregão on the same side of the
        edge. A sell between pregões therefore lands its realized
        leg in the month it happened, never silently in the next
        month's unrealized (the pre-58 read re-used the last
        walk-date's qty and answered Fev −50 for a +50 month).

        [1.0.0.59] THE DARK WINDOW (claude 2's P1): a leg held at
        the edge with no close at/before it is UNKNOWN — None, never
        a fabricated zero (the 58 skip booked a 2024 buy's whole
        move into 2025). The START edge (fb_end = the period's own
        end) may fall back to the series' first close strictly
        after the edge and still inside the period, PROVIDED the leg
        is still held at that close (a leg sold inside the dark
        window stays dark — its realized leg owns the story); the
        END edge never reaches outside its period."""
        tot = 0.0
        for key, (lad_dates, lad) in ladders.items():
            tk = key.split("\u0001", 1)[1]
            il = (_bs.bisect_right if incl else _bs.bisect_left)(
                lad_dates, t)
            if il == 0:
                continue                   # not held at the edge
            r = lad[il - 1]
            q = float(r["run_qty"])
            if abs(q) <= 1e-9:
                continue
            dts = price_dates.get(tk)
            if not dts:
                return None               # held, no series at all
            ic = ((_bs.bisect_right if incl else _bs.bisect_left)
                  (dts, t)) - 1
            if ic >= 0:
                tot += q * (price_closes[tk][ic] - float(r["run_pm"]))
                continue
            # held at the edge, no close at/before it — the dark window
            if fb_end is None:
                return None
            j = _bs.bisect_right(dts, t)
            if j >= len(dts) or dts[j] > fb_end:
                return None               # nothing lit inside
            r2 = lad[_bs.bisect_right(lad_dates, dts[j]) - 1]
            if abs(float(r2["run_qty"])) <= 1e-9:
                return None               # sold inside the dark window
            tot += (float(r2["run_qty"])
                    * (price_closes[tk][j] - float(r2["run_pm"])))
        return tot

    def _period_row(label: str, start: str, end: str,
                    current: bool) -> dict[str, Any]:
        """One row of the sheet — every column read over [start, end]."""
        lo = _bs.bisect_left(dates, start)
        hi = _bs.bisect_right(dates, end)
        span = dates[lo:hi]
        # the valuation window — from the first date the book held
        # anything (a period that starts empty never answers a 0,00
        # minimum; leading flat dates stay out of MAX/MIN — and a
        # held-but-net-zero day IS a valuation day, the 59 rule)
        vals: list[float] = []
        for i in range(lo, hi):
            v = equity[i]
            if vals or held_any[i] or abs(v) > 1e-9:
                vals.append(v)
        max_v = max(vals) if vals else None
        min_v = min(vals) if vals else None
        # the inclusive [start, end] key window — end + "\uffff" keeps
        # the end's own dates inside the string compare
        d_end = end + "\uffff"
        # Lucro = realizado + Δ não realizado (fee-free both legs),
        # the Δ read at the period's OWN edges — the state at the
        # instant the period opens (strictly before its first day)
        # and at the instant it closes (its last day, inclusive).
        # [1.0.0.59] a DARK edge answers None — the row's Lucro/Total
        # read '—', never a fabricated number (the start edge may
        # fall back to the first close inside its own period).
        realized = math.fsum(v for d, v in real_by.items()
                             if start <= d <= d_end)
        un_start = _unrl_at(start, False, fb_end=d_end)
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
        ir = (None if ir_by_month is None else math.fsum(
            v for k, v in ir_by_month.items()
            if start[:7] <= k <= end[:7]))
        lucro = (None if (un_start is None or un_end is None)
                 else realized + (un_end - un_start))
        total = (None if lucro is None else lucro + prov - taxas)
        # the % divisor — the period's average TOTAL wealth over its
        # pregões ([1.0.0.59] a failed caixa leg answers no % at all,
        # never a quiet equity-only divisor)
        if caixa_ok and span:
            avg_w = math.fsum(wealth[lo:hi]) / len(span)
        else:
            avg_w = None
        if avg_w is not None and abs(avg_w) < 0.005:
            avg_w = None

        def _pct_of(v: float | None) -> float | None:
            if v is None or avg_w is None or avg_w <= 0:
                return None
            return round(v / avg_w * 100.0, 2)

        row: dict[str, Any] = {"label": label, "current": current}
        raws = {
            "total": (round(total, 2) if total is not None else None),
            "pt": _pct_of(total),
            "lucro": (round(lucro, 2) if lucro is not None else None),
            "pl": _pct_of(lucro),
            "prov": round(prov, 2), "pp": _pct_of(prov),
            "realizado": round(realized, 2),
            "taxas": round(taxas, 2),
            "ir": (round(ir, 2) if ir is not None else None),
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
            + " — o patrimônio desses papéis fica fora do resumo e o "
            "Lucro dos períodos com posição responde '—'.")
    if dark_start:
        notes.append(
            "Cotações começam depois da primeira posição de "
            + ", ".join(dark_start)
            + " — os períodos sem cotação na borda respondem '—' no "
            "Lucro (nunca um número inventado); a partir da primeira "
            "cotação o ganho volta a ser medido.")
    notes.append(
        "Lucro = realizado + variação não realizada, bruto de taxas; "
        "Total = Lucro + Proventos − Taxas (a própria conta da "
        "planilha). Compra/Venda são os volumes financeiros; Aporte é "
        "líquido (aportes − retiradas). Proventos são assinados — "
        "posição vendida a descoberto paga o débito do provento.")
    notes.append(
        "MAX/MIN — o patrimônio em ações nos pregões do período "
        "(quantidade × cotação do pregão); a linha Total carrega o "
        "maior MAX e o menor MIN do recorte.")
    notes.append(
        "% — sobre o patrimônio total médio do período (ações + "
        "caixa, média sobre os pregões do recorte)."
        + ("" if caixa_ok else " O caixa está indisponível agora — o "
           "% responde '—' em vez de ler só as ações."))
    if ir_ok:
        notes.append(
            "IR — estimativa do motor da aba IR (DARFs devidos + "
            "IRRF estimados sobre operações); IRRF de proventos não "
            "está no banco.")
    else:
        notes.append(
            "IR — leitura indisponível agora (o motor da aba IR "
            "falhou neste escopo; o erro está no console).")
    return {
        "ok": True, "empty": None,
        "scope_label": _scope_label_safe(snap, scope),
        "current_year": last_year,
        "years": list(reversed(years)),
        "months_labels": list(_MONTHS),
        # [1.0.0.59] the serialized shape map — the tab renders FROM
        # the payload (openai's P2: never a second hand-maintained
        # copy in the JS) and the 🧱 Colunas manager orders it
        "columns": [
            {"label": h, "key": k, "shape": s}
            for h, k, s in YRLY_COLUMNS],
        "all": {"rows": all_rows, "total": all_total},
        "by_year": by_year,
        "notes": notes,
    }


def _scope_label_safe(snap: dict, scope: str) -> str:
    try:
        return _pprov._scope_label(snap, scope)
    except Exception:
        return scope

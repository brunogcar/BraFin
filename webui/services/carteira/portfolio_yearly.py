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


# [1.0.0.60] claude P2-1 — THE STALENESS GATE: a close older than
# _MAX_STALE_DAYS calendar days cannot anchor an edge (the 2-year-gap
# book answered 0,00 for the dark year and dumped the whole gap gain
# into the next one). The bound is ONE YEAR — the annual window's own
# length: a close older than the sheet's own recorte cannot speak for
# its edge. z.ai's verified regains-quotes book (a 212-day carry) and
# the .58 flagship book's months stay lit; claude's 2-year gap and
# any whole-year-dark shape answer '—'.
_MAX_STALE_DAYS = 365


def _days_between(a: str, b: str) -> int:
    """Calendar days between two ISO dates (abs); unparseable reads
    infinitely stale (the loud '—' owns it, never a silent anchor).
    [1.0.0.60] the month rows' own end key is an overshoot string
    ("2025-02-31" — the .58 string-compare artifact that never
    parsed): the day clamps to the month's real last day, so a
    February edge measures staleness against Feb 28/29, never
    against a ValueError that reads as infinitely stale."""

    def _parse(s: str) -> _date | None:
        try:
            return _date.fromisoformat(s)
        except ValueError:
            try:
                import calendar as _cal
                y, m, d = int(s[:4]), int(s[5:7]), int(s[8:10])
                return _date(y, m, min(d, _cal.monthrange(y, m)[1]))
            except (ValueError, IndexError):
                return None

    da, db = _parse(a[:10]), _parse(b[:10])
    if da is None or db is None:
        return 1 << 30
    return abs((da - db).days)


_MONTHS = ("Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
           "Jul", "Ago", "Set", "Out", "Nov", "Dez")

# the sheet's own columns, in the sheet's own order — the label the
# client renders, the key the row carries, and the shape each value
# wears (the format helper's name). [1.0.0.59] the R$ family grows
# (the user's ask: "R$ to those columns as well — Realizado · Taxas
# · IR · Compra · Venda · Aporte"): Lucro keeps the sheet's bare
# 2-decimal read, the six money columns wear the R$ shapes.
# [1.0.0.60] Proventos joins the R$ family too (the user's ask:
# "add to Proventos column data R$ as well") — signed, a short
# payer's debit reads -R$ …
# [1.0.0.60] SIX NEW COLUMNS (the user's ask: "suggest more columns
# to be added, hide them at first, so i can choose which ones i
# actually want to display") — Custo (o PM × qty do fim do recorte,
# assinado), Valor (o valor de mercado do fim), Patrim. médio (o
# divisor das colunas %, na mesa), IRRF/DARF (o IR aberto em suas
# duas metades — retido na fonte vs devido) e Pregões (os pregões
# do recorte). They ride the payload + the 🧱 manager + the export
# contract, HIDDEN until the user ticks them (YRLY_DEFAULT_HIDDEN).
YRLY_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("Total", "total", "rs2"),
    ("% Total", "pt", "pct"),
    ("Lucro", "lucro", "n2"),
    ("% Lucro", "pl", "pct"),
    ("Proventos", "prov", "rs2"),
    ("% Prov", "pp", "pct"),
    ("Realizado", "realizado", "rs2"),
    ("Taxas", "taxas", "rs2"),
    ("IR", "ir", "rs2"),
    ("Compra", "compra", "rs0"),
    ("Venda", "venda", "rs0"),
    ("Aporte", "aporte", "rs0"),
    ("MAX", "max", "rs0"),
    ("MIN", "min", "rs0"),
    ("Custo", "custo", "rs0"),
    ("Valor", "valor", "rs0"),
    ("Patrim. médio", "patmed", "rs0"),
    ("IRRF", "irrf", "rs2"),
    ("DARF", "darf", "rs2"),
    ("Pregões", "preg", "n0"),
)

# [1.0.0.60] the .60 columns stay HIDDEN on a fresh store — the
# sheet's own 14 answer first, the new ones wait in 🧱 Colunas
# ("Ocultas") until the user chooses. A SAVED store is the user's
# own set: a column absent from it stays hidden (the manager's own
# + adds it back).
YRLY_DEFAULT_HIDDEN: frozenset[str] = frozenset({
    "custo", "valor", "patmed", "irrf", "darf", "preg",
})

# [1.0.0.61] z.ai P2-3 + the-one-thing — THE SIGNED PALETTE, ONE
# DECLARATIVE LIST: the money columns that can gain or lose (green/
# red by their own sign). The table's font colors (YRLY_PAL in the
# JS), the export's _color and the PNG painter ALL read the
# payload's own ``signed`` flag now — the .60 round hand-maintained
# the palette in TWO places and the exports signed six columns the
# table left neutral (a positive DARF read green — tax due is not a
# gain; Pregões — a count — read green too).
YRLY_SIGNED: frozenset[str] = frozenset({
    "total", "lucro", "prov", "realizado", "ir", "aporte",
})

# [1.0.0.66] THE % PILL PALETTE — the user's ask ("the % columns —
# we removed the coloring to font red if negative and green if
# positive, but i want to add back but a bit different: like the
# ticker color scheme, but just with red if negative and green if
# positive and yellow in case its 0") — and [1.0.0.68] the user's
# own reversal ("remove color scheme from columns % Total % Lucro
# % Prov"): the trio went back to PLAIN after two rounds of the
# pill — the flag, the table's pill branch, the PNG painter's
# pct-* selectors, the exports' YELLOW and the app.css rules all
# left together (the one-flag grammar's own discipline: a flag
# nobody renders is a lie). The % columns read neutral black on
# every surface again, like MAX/MIN.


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
    (dropped — a numeric pin owns the engine's own key).
    [1.0.0.60] z.ai's P3-8 — the drop LOGS now ("the failure LOGS,
    so a real defect can't hide": a silent drop is exactly the
    silent-zero class the round's own convention refuses)."""
    v = (m or {}).get("month")
    if isinstance(v, _date):
        return v.isoformat()[:7]
    s = str(v or "").strip()
    if len(s) >= 7 and s[4] == "-" and s[:4].isdigit():
        return s[:7]
    print(f"[webui] resumo: mês do motor de IR não reconhecido "
          f"({v!r}) — o mês foi ignorado na coluna IR", file=sys.stderr)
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
    # note names them so the '—' rows answer for themselves.
    # [1.0.0.60] mistral's F3 + z.ai's P3-2 — the PRE-computation is
    # RETIRED: it over-fired (a held row before the first close with
    # every edge lit still printed the note) and it named a ticker
    # once per ladder key (DUPA4, DUPA4 on a two-account book). The
    # dark tickers are collected from the rows' own dark edges NOW
    # (dark_seen below — every ticker that actually darkened a read,
    # deduped, sorted).
    dark_seen: set[str] = set()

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
    # [1.0.0.60] TWO FIXES: (1) openai's P2 — the IR read rides the
    # SAME snapshot the Resumo walk owns (``_snap=snap`` — the 59
    # call took its own; a concurrent edit between the two reads
    # answered trades/fees from one revision and IR from another);
    # (2) the IRRF/DARF split (the user's new-columns ask) — the
    # "ir" column keeps its own pinned sum, the two new hidden
    # columns carry the engine's own halves.
    ir_by_month: dict[str, float] | None = {}
    irrf_by_month: dict[str, float] | None = {}
    darf_by_month: dict[str, float] | None = {}
    ir_ok = True
    try:
        from webui.services.carteira import ir_helper as _ir
        rep = _ir.ir_report(scope, "", _snap=snap)
        if not rep.get("ok"):
            raise ValueError(
                f"motor da aba IR respondeu ok={rep.get('ok')!r}")
        for u in rep.get("users") or []:
            for m in u.get("months") or []:
                k = _ir_month_key(m)
                if not k:
                    continue
                v_irrf = ((m.get("irrf_s") or 0.0)
                          + (m.get("irrf_d") or 0.0))
                v_due = ((m.get("due_s") or 0.0)
                         + (m.get("due_d") or 0.0))
                ir_by_month[k] = ir_by_month.get(k, 0.0) \
                    + v_irrf + v_due
                irrf_by_month[k] = irrf_by_month.get(k, 0.0) + v_irrf
                darf_by_month[k] = darf_by_month.get(k, 0.0) + v_due
    except Exception as e:                     # noqa: BLE001 — logged
        ir_ok = False
        ir_by_month = None
        irrf_by_month = None
        darf_by_month = None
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

    # [1.0.0.65] THE RUN-START INDEX (openai's efficiency note on
    # the .64 reviews: the run-start guard walked the ladder BACKWARD
    # from every edge — the same long-held position re-walked its own
    # history at every month/annual edge; one forward pass per
    # ladder answers every edge's run start by index, the same
    # answer the while-walk computed — the zero rows reset the start,
    # the non-zero rows inherit it).
    _run_starts: dict[str, list[int]] = {}

    def _run_start_index(key: str, lad) -> list[int]:
        arr = _run_starts.get(key)
        if arr is None:
            arr = [0] * len(lad)
            for i in range(1, len(lad)):
                arr[i] = (arr[i - 1]
                          if abs(float(lad[i - 1]["run_qty"])) > 1e-9
                          else i)
            _run_starts[key] = arr
        return arr

    def _unrl_at(t: str, incl: bool,
                 fb_end: str | None = None,
                 dark_out: set[str] | None = None,
                 ) -> tuple[float, float, float] | None:
        """[1.0.0.58] The mark-to-market unrealized at instant ``t``:
        Σ qty × (último close − PM), every leg read at the instant's
        OWN state — qty/PM from the ladder (the txs dated ≤ t when
        incl, strictly < t when not — the period's two edges) and
        the close from the last pregão on the same side of the
        edge. A sell between pregões therefore lands its realized
        leg in the month it happened, never silently in the next
        month's unrealized (the pre-58 read re-used the last
        walk-date's qty and answered Fev −50 for a +50 month).
        [1.0.0.60] the walk answers the (unrl, valor, custo) TRIPLE
        now (the user's new-columns ask: Custo = Σ q×PM · Valor =
        Σ q×close, both signed — the same one-pass read, never a
        second walk).

        [1.0.0.59] THE DARK WINDOW (claude 2's P1): a leg held at
        the edge with no close at/before it is UNKNOWN — None, never
        a fabricated zero (the 58 skip booked a 2024 buy's whole
        move into 2025). The START edge (fb_end = the period's own
        end) may fall back to the series' first close strictly
        after the edge and still inside the period, PROVIDED the leg
        is still held at that close (a leg sold inside the dark
        window stays dark — its realized leg owns the story); the
        END edge never reaches outside its period.
        [1.0.0.60] FOUR HARDENINGS, all executed/pinned by the 60
        reviews:
        · z.ai P2-2 — bisect_LEFT on the fallback anchor: a close ON
          the period's first day is INSIDE the period (the old
          bisect_right anchored at the NEXT close and the year row
          contradicted its own months);
        · mistral F6 + claude — the START-EDGE STATE read: the edge
          position's own qty/PM marked at the fallback close (the
          59 read took the state AT the close, silently dropping an
          intra-window buy's known gain);
        · openai P2 — a SELL inside the dark window (any
          qty-decreasing ladder row before the fallback close)
          mixes a known realized gain with an unknowable opening
          mark: the honest answer is None, never a number;
        · claude P2-1 — THE STALENESS GATE (365 dias — [1.0.0.61]
          z.ai P3-3: the docstring said 240 while the constant read
          _MAX_STALE_DAYS = 365; a maintainer tuning the knob from
          the changelog mis-tuned it): a close older than 365 days
          can't anchor an edge (the 2-year-gap book answered 0,00 for
          the dark year and dumped the whole gap gain into the next
          one). On the START edge a too-stale
          close falls into the SAME dark-window fallback (the first
          close INSIDE the period prices the opening — the same
          contract a never-quoted series owns); on the END edge the
          row answers None — nothing recent lit the period.
        The tickers that darkened a read join ``dark_out`` (the
        row badge + the note's own honest list)."""
        tot = 0.0
        valor = 0.0
        custo = 0.0
        # [1.0.0.61] z.ai P3-2 — the dark branches ADD and CONTINUE
        # now (a poisoned flag answers None at the walk's end): the
        # .60 early-returns stopped the whole ladder walk at the
        # FIRST darkening ticker, so the row badge and the report's
        # own note named only it — a two-ticker book with both legs
        # dark read a one-ticker badge.
        poisoned = False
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
            # [1.0.0.64] THE RUN START (openai P2 — the
            # pre-acquisition mark): the edge must never be priced
            # by a close that PREDATES the current holding run. A
            # Dec-31 buy whose last pre-edge close is Dec-30 (two
            # days — inside any freshness gate) used to open the
            # new year at a price the position never owned: the
            # year booked +R$200 it never held. The run start (the
            # walk the .63 anchor choice owns, hoisted here) gates
            # every close-at/before-the-edge read below.
            # [1.0.0.65] the backward while-walk became the ONE
            # forward pass per ladder (_run_start_index — openai's
            # efficiency note: the same answer, no per-edge re-walk).
            _run_start = str(lad_dates[
                _run_start_index(key, lad)[il - 1]])[:10]
            dts = price_dates.get(tk)
            if not dts:
                if dark_out is not None:
                    dark_out.add(tk)
                poisoned = True
                continue          # held, no series at all
            ic = ((_bs.bisect_right if incl else _bs.bisect_left)
                  (dts, t)) - 1
            tt = t[:10]
            if (ic >= 0 and str(dts[ic])[:10] >= _run_start
                    and _days_between(str(dts[ic])[:10], tt)
                    <= _MAX_STALE_DAYS):
                # a FRESH close at/before the edge, POST-ACQUISITION —
                # the anchor
                close_i = price_closes[tk][ic]
                tot += q * (close_i - float(r["run_pm"]))
                valor += q * close_i
                custo += q * float(r["run_pm"])
                continue
            # held at the edge, no FRESH close at/before it — the
            # dark window (the 60 staleness gate widens the 59
            # no-close rule to the too-stale close)
            if fb_end is None:
                if dark_out is not None:
                    dark_out.add(tk)
                poisoned = True
                continue
            # z.ai P2-2 — bisect_left: a close ON the edge date is
            # inside its own period
            j = _bs.bisect_left(dts, t)
            if j >= len(dts) or str(dts[j])[:10] > fb_end[:10]:
                if dark_out is not None:
                    dark_out.add(tk)
                poisoned = True
                continue       # nothing lit inside
            # [1.0.0.63] THE ANCHOR CHOICE (claude's two .59 books,
            # still failing at HEAD — the months never summed to the
            # year, and a fabricated 0,00 rode the gap): a held run
            # with no fresh close at/before the edge anchors its
            # opening at COST when the run began INSIDE THE EDGE'S
            # OWN YEAR (book D: bought Jan, quotes start March — the
            # year row already measures cost→end via not-held-at-edge,
            # and the months telescope into it: Mar cost→close + the
            # lit months = the year, "start from cost instead (Δ = 0),
            # as the year row does"); the .60 first-close contract
            # stands for a run that PREDATES the year over a series
            # that never quoted before the edge (EDGE4/F6ED4: the
            # on-edge-date close prices the opening and the months
            # telescope into the first-close-anchored year); and a
            # run that predates the year over a series whose closes
            # all went STALE answers '—' (book G: the gap's move
            # belongs to no year — never a fabricated 0,00).
            # [1.0.0.64] the .64 run-start leg rides the hoisted
            # _run_start (the same walk, once).
            if _run_start >= (t[:4] + "-01-01"):
                # the run began inside the edge's own year — the
                # opening is marked AT COST (everything in the
                # period is knowable: the realized legs + the end
                # close own the rest)
                tot += 0.0
                valor += q * float(r["run_pm"])
                custo += q * float(r["run_pm"])
                continue
            if (ic >= 0 and str(dts[ic])[:10] >= _run_start):
                # the run predates the year and the series carries
                # (only) STALE closes before the edge — the gap book:
                # '—' (claude's .63 re-verify; the move belongs to no
                # year, and the .60 GAPP4 pin re-pinned with it).
                # [1.0.0.64] a close that PREDATES the run does not
                # count as a stale prior mark (the market priced the
                # stock before the position owned it — openai's P2):
                # only a post-acquisition stale close darkens the
                # edge; otherwise the first-close fallback owns it.
                if dark_out is not None:
                    dark_out.add(tk)
                poisoned = True
                continue
            # openai P2 — a SELL inside the dark window (any
            # qty-decreasing ladder row before the fallback
            # close) poisons the opening mark: '—', never a
            # number mixing known realized with unknown opening
            # [1.0.0.61] z.ai P2-1 + openai's split repro — the
            # veto is SYMMETRIC now: |run_qty| falling catches a
            # long sell AND a short COVER (the .60 signed compare
            # let a cover ship a confident number while a short ADD
            # — which realizes nothing — false-vetoed), and a
            # factor-carrying corp action (split/group/bonus) inside
            # the window poisons the fallback too: the edge state
            # (pre-action qty/PM) cannot be marked at a post-action
            # close — openai's 2-for-1 repro answered a phantom
            # +R$ 500 on a value-neutral event. Rights and inplit
            # arrivals carry their own cost (a buy at a known price
            # — the same class mistral F6 whitelisted), no veto.
            kf = _bs.bisect_right(lad_dates, dts[j]) - 1
            for ri in range(il, kf + 1):
                row = lad[ri]
                if (row.get("type") == "corp" and str(
                        row.get("action") or "")
                        in ("split", "group", "bonus")):
                    if dark_out is not None:
                        dark_out.add(tk)
                    poisoned = True
                    break
                if (abs(float(row["run_qty"]))
                        < abs(float(lad[ri - 1]["run_qty"])) - 1e-9):
                    if dark_out is not None:
                        dark_out.add(tk)
                    poisoned = True
                    break
            if poisoned:
                continue
            # mistral F6 + claude — the START-EDGE state (q/PM at
            # il−1, the row this loop already read), marked at
            # the fallback close (never the state AT the close —
            # that swallowed an intra-window buy's known gain)
            close_j = price_closes[tk][j]
            tot += q * (close_j - float(r["run_pm"]))
            valor += q * close_j
            custo += q * float(r["run_pm"])
            continue
        if poisoned:
            return None
        return (tot, valor, custo)

    def _custo_at(t: str, incl: bool) -> float:
        """[1.0.0.61] z.ai P3-8 — Σ q×PM at the edge, the CLOSE-FREE
        walk: the cost basis needs no cotação, so a dark END edge no
        longer blanks the Custo column (only the market reads —
        Valor/Lucro — answer '—' on a dark edge)."""
        tot = 0.0
        for key, (lad_dates, lad) in ladders.items():
            il = (_bs.bisect_right if incl else _bs.bisect_left)(
                lad_dates, t)
            if il == 0:
                continue
            r = lad[il - 1]
            q = float(r["run_qty"])
            if abs(q) <= 1e-9:
                continue
            tot += q * float(r["run_pm"])
        return tot

    def _period_row(label: str, start: str, end: str,
                    current: bool, carried: float = 0.0) -> dict[str, Any]:
        """One row of the sheet — every column read over [start, end].
        [1.0.0.64] ``carried`` — the DARK-MONTH REALIZED CARRY
        (deepseek P3-1 on the 63 reviews): the realized legs of the
        poisoned months since the last lit one ride the next LIT
        month's Lucro/Total (their own month answers '—' — a row
        without both edges cannot carry a number — but its legs
        still happened; before, they landed in no month and the
        months' sum diverged from the year's row). The Realizado
        column keeps each row's OWN legs (the column still sums to
        the year; the carried legs ride Lucro/Total only).
        """
        lo = _bs.bisect_left(dates, start)
        hi = _bs.bisect_right(dates, end)
        span = dates[lo:hi]
        # the valuation window — from the first date the book held
        # anything (a period that starts empty never answers a 0,00
        # minimum; leading flat dates stay out of MAX/MIN — and a
        # held-but-net-zero day IS a valuation day, the 59 rule).
        # [1.0.0.60] z.ai's P3-3 — the window CLOSES at the last
        # HELD date too: a book that fully exited in June used to
        # drag every post-exit equity-0 pregão into MIN (the year
        # answered R$ 0 for a book that had been worth R$ 1.000 —
        # the walk is stocks-only, the post-exit caixa never rides
        # it). First-held → last-held is the honest window.
        last_held = -1
        for i in range(lo, hi):
            if held_any[i]:
                last_held = i
        vals: list[float] = []
        for i in range(lo, min(hi, last_held + 1)):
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
        # [1.0.0.60] the two edges carry their own dark sets — the
        # row's own badge (z.ai's one-thing) + the report's note
        dark_a: set[str] = set()
        dark_b: set[str] = set()
        un_start = _unrl_at(start, False, fb_end=d_end,
                            dark_out=dark_a)
        un_end = _unrl_at(d_end, True, dark_out=dark_b)
        dark_seen.update(dark_a)
        dark_seen.update(dark_b)
        row_dark = sorted(dark_a | dark_b)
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
        irrf = (None if irrf_by_month is None else math.fsum(
            v for k, v in irrf_by_month.items()
            if start[:7] <= k <= end[:7]))
        darf = (None if darf_by_month is None else math.fsum(
            v for k, v in darf_by_month.items()
            if start[:7] <= k <= end[:7]))
        lucro = (None if (un_start is None or un_end is None)
                 else realized + (un_end[0] - un_start[0]) + carried)
        total = (None if lucro is None else lucro + prov - taxas)
        # [1.0.0.60] the new columns' own reads — Valor rides the END
        # edge's walk (a dark end edge answers '—', the same honesty
        # the Lucro owns). [1.0.0.61] z.ai P3-8 — Custo reads the
        # CLOSE-FREE walk now: Σ q×PM needs no cotação, and a dark
        # END edge no longer blanks the cost basis (only the
        # market-read columns stay '—').
        custo_v = round(_custo_at(d_end, True), 0)
        valor_v = (None if un_end is None else round(un_end[1], 0))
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
        # [1.0.0.60] z.ai's one-thing — the row carries its own dark
        # list: a '—' Lucro row badges ITSELF with the tickers whose
        # cotação faltou na borda (the global note owns the WHY)
        if row_dark:
            row["dark"] = row_dark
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
            # [1.0.0.60] the six new columns (hidden by default)
            "custo": custo_v, "valor": valor_v,
            "patmed": (round(avg_w, 0)
                       if avg_w is not None else None),
            "irrf": (round(irrf, 2) if irrf is not None else None),
            "darf": (round(darf, 2) if darf is not None else None),
            "preg": (len(span) if span else 0),
        }
        for _, key, shape in YRLY_COLUMNS:
            row[f"{key}_raw"] = raws[key]
            row[f"{key}_br"] = _FMTS[shape](raws[key])
        return row

    # ── the 'Todos os anos' view (ALL.pdf): one row per ANO + Total
    # [1.0.0.64] the carry flag rides the walk (the by_year loop's
    # own disclosure)
    carried_any = False
    all_rows = [
        _period_row(str(y), f"{y}-01-01", f"{y}-12-31", y == last_year)
        for y in years]
    all_total = _period_row("Total", f"{first_year}-01-01",
                            f"{last_year}-12-31", False)

    # ── the per-year view (YEAR.pdf): Jan..Dez + Total ─────────────
    by_year: dict[str, dict[str, Any]] = {}
    for y in years:
        # [1.0.0.64] THE DARK-MONTH REALIZED CARRY (deepseek P3-1 —
        # the .63 "months telescope by construction" claim failed
        # when a SALE fell inside the dark window: buy Jan-10, sell
        # Fev-1, first close Abr-1 — the year read 200 while the lit
        # months read 150; the Fev realized leg landed in no month).
        # The poisoned months' realized now carries forward into the
        # next lit month's Lucro (the row is recomputed with the
        # carried legs; a trailing dark run falls off the end — the
        # year's own Total row already owns every leg). The ALL view
        # (year rows) keeps its '—' honesty — the carry is a MONTH
        # view device, disclosed in the note when it fires.
        mrows: list[dict[str, Any]] = []
        carry = 0.0
        for m in range(1, 13):
            ms = f"{y}-{m:02d}"
            me = f"{y}-{m:02d}-31"
            cur = ms == today[:7]
            row = _period_row(
                _MONTHS[m - 1], f"{ms}-01", me, cur)
            if row["lucro_raw"] is None:
                carry += float(row["realizado_raw"] or 0.0)
                mrows.append(row)
                continue
            if carry:
                row = _period_row(
                    _MONTHS[m - 1], f"{ms}-01", me, cur,
                    carried=carry)
                carried_any = True
            mrows.append(row)
            carry = 0.0
        # [1.0.0.65] THE TRAILING-DARK CARRY (openai P3-4 + claude's
        # dark December — RAN by both reviews: a dark run at the END
        # of the year (a December sale with no fresh close) added its
        # realized to the carry and the loop ENDED with it pending —
        # no later lit month existed to land it, carried_any never
        # fired, and the reconciliation note said nothing). The
        # honest disclosure: the legs stay visible in their own
        # months' Realizado column and in the year's own row — only
        # the MONTHLY Lucro telescoping has nowhere to put them.
        dark_tail = carry
        ytot = _period_row("Total", f"{y}-01-01", f"{y}-12-31",
                           y == last_year)
        by_year[str(y)] = {"rows": mrows, "total": ytot,
                           "carry_tail": dark_tail}

    notes: list[str] = []
    if no_prices:
        notes.append(
            "Sem cotação histórica para " + ", ".join(no_prices)
            + " — o patrimônio desses papéis fica fora do resumo e o "
            "Lucro dos períodos com posição responde '—'.")
    # [1.0.0.60] the note's own honest list — the tickers that
    # ACTUALLY darkened a read this report (the 59 pre-computation
    # over-fired: it named held-before-first-close tickers whose
    # every edge was lit, and twice per account). [1.0.0.60]
    # mistral's F2 — the telescope disclosure rides the same note:
    # when the first close falls in a month LATER than the first
    # position, the months' sum can diverge from the year's row (the
    # dark leg belongs to no month — both rows stay honest).
    if dark_seen:
        notes.append(
            "Cotações insuficientes na borda do período para "
            + ", ".join(sorted(dark_seen))
            + " — os períodos sem cotação na borda respondem '—' no "
            "Lucro (nunca um número inventado); a partir da primeira "
            "cotação o ganho volta a ser medido. Quando a primeira "
            "cotação cai em mês posterior ao da primeira posição, a "
            "soma dos meses pode divergir da linha do ano.")
    # [1.0.0.64] THE CARRY DISCLOSURE (deepseek P3-1's own tail): the
    # dark months' realized legs ride the next lit month's Lucro — the
    # months telescope again, and the note says WHERE the legs landed
    # (the row's own Realizado column keeps its month's legs).
    # [1.0.0.65] THE CLOSURE CLAUSE GUARDS THE DARK YEAR (z.ai F4: the
    # closure promise "volta a fechar com a linha do ano" overclaimed
    # when the year's own Total row reads '—' — a dark year-edge book
    # carried a landing while the year row itself answered nothing to
    # close against; the closure clause rides ONLY a lit year row
    # now) and THE TRAILING-DARK CARRY NAMES ITSELF (openai P3-4: a
    # December dark run's realized legs had no later lit month to
    # land in — the note now discloses the unallocated legs instead
    # of staying silent).
    if carried_any:
        # [1.0.0.66] A TRAILING DARK TAIL BREAKS THE CLOSURE TOO (the
        # .65 review round's finding): a LIT year whose December run
        # went dark carries both the tail's realized legs and the dark
        # run's unrealized move OUT of the lit months' sum — the
        # "volta a fechar" promise overclaimed exactly there (the lit
        # months read R$ 200 under a R$ 400 year row). Tailed years
        # stay OUT of the closure list; the tail note below names them
        # and their legs.
        _closure_years = [
            str(y) for y, d in by_year.items()
            if d.get("total", {}).get("lucro_raw") is not None
            and abs(float(d.get("carry_tail") or 0.0)) <= 1e-9]
        notes.append(
            "Meses sem cotação na borda: o realizado deles entra no "
            "LUCRO do primeiro mês aceso seguinte (a coluna Realizado "
            "continua mostrando o próprio mês)"
            + (" — a soma dos meses acesos volta a fechar com a "
               "linha do ano ("
               + " · ".join(sorted(_closure_years)) + ")."
               if _closure_years else
               # [1.0.0.67] the honest else (z.ai's F8): an year is
               # out of the closure list for one of TWO reasons — a
               # dark edge ('—' no Lucro do ano) OR a lit year whose
               # December went dark (the carry tail, named right
               # below). The old wording named only the first.
               " — nenhum ano fecha para comparar: ficam de fora os "
               "de borda escura ('—' no Lucro do ano) e os que "
               "terminam sem cotação (a cauda, abaixo).") )
    _tails = [(str(y), d["carry_tail"]) for y, d in
              sorted(by_year.items())
              if abs(float(d.get("carry_tail") or 0.0)) > 1e-9]
    if _tails:
        notes.append(
            "Realizado sem mês aceso para recebê-lo: "
            + " · ".join(f"{y}: {_FMTS['rs2'](v)}" for y, v in
                         _tails)
            + " — o fim do ano caiu dentro da janela sem cotação "
            "(o realizado continua visível na coluna Realizado do "
            "próprio mês e na linha do ano; apenas a telescopagem "
            "mensal do Lucro não tem onde aterrissar).")
    notes.append(
        "Lucro = realizado + variação não realizada, bruto de taxas; "
        "Total = Lucro + Proventos − Taxas (a própria conta da "
        "planilha). Compra/Venda são os volumes financeiros; Aporte é "
        "líquido (aportes − retiradas). Proventos são assinados — "
        "posição vendida a descoberto paga o débito do provento.")
    notes.append(
        "MAX/MIN — o patrimônio em ações nos pregões do período "
        "(quantidade × cotação do pregão), da primeira à última "
        "posição do recorte (após a saída total o pregão deixa de "
        "contar — o caixa não anda no walk); a linha Total carrega o "
        "maior MAX e o menor MIN do recorte.")
    # [1.0.0.61] z.ai P3-9a — the window disclosure: Pregões (e o
    # patrimônio médio do %) contam TODOS os pregões do recorte —
    # inclusive os posteriores à saída total (o caixa da venda segue
    # no patrimônio); MAX/MIN fecham na última posição, cada janela a
    # sua própria, documentada.
    notes.append(
        "Pregões — o número de pregões do recorte (todos, inclusive "
        "após a saída total da posição: o patrimônio médio do % segue "
        "contando o caixa); MAX/MIN fecham na última posição "
        "mantida — cada coluna a sua própria janela, ambas "
        "documentadas.")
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

    # [1.0.0.67] THE NEW-YEAR DEFAULT (the user's own report, the day
    # the .66 round shipped on the calendar boundary): the tab
    # defaulted to the CALENDAR year, and on Jan-1st a book whose
    # last settled flow is in December opens on a year whose every
    # month is dark/zero — "every data is R$ 0,00 or —". The
    # honest default is the LATEST YEAR WITH DATA: the calendar
    # year only when it already owns a lit month or a settled
    # flow. The year selector keeps every year — the empty one
    # included (it fills as the year walks).
    # [1.0.0.68] THE APORTE-ONLY EDGE (deepseek's P2-1 on the .67 —
    # the .67 counted a bare aporte as "money of its own", so a
    # user who funds the account on Jan-1 and opens the Resumo
    # before any trade still landed on the all-zero report the fix
    # was born to kill): a year owns the default when it carries
    # MARKET of its own — trades, proventos, taxas, realizado or
    # pregões with quotes — and a bare aporte no longer qualifies.
    # The fallback ladder keeps every book shape honest: no year
    # with market → the latest year with ANY money (the aporte one
    # included — a funded-only account's own year is still its best
    # page); none of that → the calendar year.
    def _yr_cells(d: dict[str, Any]):
        for r in [d.get("total", {})] + list(d.get("rows") or []):
            yield r

    def _yr_has_market(d: dict[str, Any]) -> bool:
        # a year owns the default when it carries trades, proventos,
        # taxas, realizado or pregões of its own — real market
        # activity, never a bare deposit
        for r in _yr_cells(d):
            for k in ("compra_raw", "venda_raw", "prov_raw",
                      "taxas_raw", "realizado_raw"):
                v = r.get(k)
                if v is not None and abs(float(v)) > 1e-9:
                    return True
            pv = r.get("preg_raw")
            if pv is not None and float(pv) > 0:
                return True
        return False

    def _yr_has_money(d: dict[str, Any]) -> bool:
        # the fallback leg — ANY money of its own (an aporte counts
        # here: a funded-only account's own year is its best page)
        for r in _yr_cells(d):
            for k in ("compra_raw", "venda_raw", "aporte_raw",
                      "prov_raw", "taxas_raw", "realizado_raw"):
                v = r.get(k)
                if v is not None and abs(float(v)) > 1e-9:
                    return True
            pv = r.get("preg_raw")
            if pv is not None and float(pv) > 0:
                return True
        return False

    default_year = last_year
    for y in reversed(years):
        if _yr_has_market(by_year[str(y)]):
            default_year = y
            break
    else:
        # no year with market — the latest year with ANY money
        for y in reversed(years):
            if _yr_has_money(by_year[str(y)]):
                default_year = y
                break
    return {
        "ok": True, "empty": None,
        "scope_label": _scope_label_safe(snap, scope),
        "current_year": last_year,
        "default_year": default_year,
        "years": list(reversed(years)),
        "months_labels": list(_MONTHS),
        # [1.0.0.59] the serialized shape map — the tab renders FROM
        # the payload (openai's P2: never a second hand-maintained
        # copy in the JS) and the 🧱 Colunas manager orders it.
        # [1.0.0.60] ``default_on`` rides each column (the user's ask:
        # the six new .60 columns stay HIDDEN on a fresh store — the
        # sheet's own 14 answer first, 🧱 “Ocultas” owns the choice).
        # [1.0.0.61] ``signed`` joins it (the ONE declarative palette —
        # the table, the exports and the PNG painter read the same
        # flag, never a second hand-maintained copy)
        "columns": [
            {"label": h, "key": k, "shape": s,
             "default_on": k not in YRLY_DEFAULT_HIDDEN,
             "signed": k in YRLY_SIGNED}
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

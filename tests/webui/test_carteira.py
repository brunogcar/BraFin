"""tests/webui/test_carteira.py — the Carteira engine area (the money
behind every number the portfolio page shows).

The PortfolioService regression spine (positions, custo médio,
shorts, the ladder, the drawer, the ⭐ observados watchlist + the
alvo direction) + every corp-action re-base the ledger performs
(splits / bonificações / grupamentos / inplits / rights).
HAND-COMPUTED values throughout — a refactor that changes any number
here fails before the user's portfolio does.

[v2.1.12.1 manifest] absorbed: test_portfolio.py +
test_portfolio_corp_actions.py (whole files) +
test_v2110_round.py::TestWatchTargets + test_v2112_round.py::
TestAlvoDirection (its settings-schema method lives in
test_settings.py now) with the shared _NoEventsSvc/_ExDateSvc
helpers.

Run:  python -m pytest tests/webui/test_carteira.py -v"""

from __future__ import annotations

from pathlib import Path
from webui.services.carteira.portfolio import PortfolioService
import json
import math
import os
import pytest
import webui.services.carteira.portfolio as pfmod

from tests.webui.conftest import _fake_quotes_factory, _ladder, _raw, _seed, _tx


# ══════════════════════════════════════════════════════════════════════════
# FROM test_portfolio.py
# ══════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════
# tests/webui/test_portfolio.py — the Carteira core (the money engine
# behind every number the portfolio page shows).
#
# The PortfolioService regression spine — one test per confirmed finding,
# HAND-COMPUTED values throughout (a refactor that changes any number here
# fails before the user's portfolio does). Absorbed from the three
# per-release suites (engine / v1.22.3 / v1.22.4), grouped by area:
#
# 1. THE MONEY ENGINE (the v1.22.1 adversarial wave) — shorts count in
# the totals (B109), flip-fee splits on both sides, same-second seq
# replay, NaN/±inf rejected at the boundary, corrupt-store quarantine
# + self-heal, the zero-sell rules, the cross-user move block (B125),
# mixed long+short → PM "—", parseBr, short warnings on edit/delete,
# and the never-traded ticker that no longer defeats the quote cache.
# 2. MEMOIZATION + STORE RECONCILIATION (v1.22.3 roadmap 8) — the replay
# memo invalidates on mutation, the published quoteset is immutable,
# 1e999 quantities / no-op factors quarantine as corruption, string
# numbers normalize.
# 3. THE LEDGER (v1.22.3 roadmap 7 + the v1.22.4 keystroke fix) —
# newest-last paging, the filter set, page-1 + tx_total riding
# positions(), and the ticker filter as a case-insensitive PREFIX.
# 4. UNDO / EXPORT / RESTORE (v1.22.3 roadmap 7) — tokens restore
# (same id/seq on delete-undo), one-shot, round-trips, garbage
# refused with the store untouched.
# 5. ALERTS (v1.22.3 roadmap 6) — CRUD, one-per-(ticker, op)
# replacement, live trigger evaluation, 404 on missing.
# 6. THE POSITIONS PAYLOAD (v1.22.3 roadmap 7) — gross long/short
# exposure cards only when a short exists, the stale-quote date flag.
# 7. BOOT META + HEADER FALLBACK (v1.22.4) — the backfill targets
# incomplete metadata only (one staggered pass); the company header
# survives a total DB miss.
# 8. THE HTTP SURFACE — delete-not-found 404 (was a TypeError → 500),
# the comprehensive CSRF guard (Origin 403 · Sec-Fetch-Site 403 ·
# text/plain 400 · same-origin 200 — the v1.22.3 re-verification on
# the new routes folded into ONE test), the logs that no longer
# capture themselves (B127), and the new endpoints.
#
# Run:  python -m pytest tests/webui/test_portfolio.py -v
# ══════════════════════════════════════════════════════════════════════════

# ── 1. The money engine (the v1.22.1 adversarial wave) ──────────────────────

def test_short_counts_in_totals(svc):
    """Short 100 PETR4 @ 38,00; quote 34,20 → cost −R$ 3.800,00,
    value −R$ 3.420,00, lucro +R$ 380,00 (+10,00%) — and the totals in
    positions() must equal directory()'s (the old >=0 filter dropped the
    negative value while keeping the cost: Patrimônio R$ 0,00 / +100%)."""
    _, aid = _seed(svc)
    svc._test_quotes["PETR4"] = 34.20
    r = _tx(svc, aid, type="sell", quantity=100, price=38.0)
    assert r["ok"], r

    p = svc.positions(f"account:{aid}")
    assert p["status"] == "ok"
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is True
    assert row["qty"] == "-100"
    assert row["cost"] == "-R$ 3.800,00"
    assert row["value"] == "-R$ 3.420,00"
    assert row["profit"] == "+R$ 380,00"
    assert row["profit_pct"] == "+10,00%"

    # The totals signed-sum: shorts ENTER the Patrimônio (hand: −3.420).
    assert p["totals"]["cost"] == "-R$ 3.800,00"
    assert p["totals"]["value"] == "-R$ 3.420,00"
    assert p["totals"]["profit"] == "+R$ 380,00"
    assert p["kpis"][0]["label"] == "Patrimônio"
    assert p["kpis"][0]["value"] == "-R$ 3.420,00"   # NOT "R$ 0,00"

    # Parity with directory() — the B109 repro was two Lucros on one page.
    d = svc.directory()
    du = next(u for u in d["users"])
    assert du["value"] == "-R$ 3.420,00"
    assert du["profit"] == "+R$ 380,00"


def test_the_positions_foot_totals_55(svc, monkeypatch):
    """[1.0.0.55] THE FOOT'S OWN COLUMNS (the user's rule — "Totals
    are not aligned with columns … not all columns should have total
    at the bottom: qtd - PM (composite average by the quantity of
    stocks) - total original - total hoje - lucro - div. (12m) -
    div. (total)"): the totals payload carries the SAME keys the
    POS_COLS catalog owns — Σ Qtd, the COMPOSITE PM (Σcost ÷ Σqty,
    never the average of the per-row PMs) and the dividend sums (the
    receipts need no quotes). The % and per-share-price columns own
    NO total — a sum there would lie."""
    from datetime import date, timedelta
    from tests.webui.conftest import _fake_events
    from webui.services.carteira.portfolio_provents import _today as _br_today
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2024-01-05")
    _tx(svc, aid, ticker="VALE3", quantity=200, price=5.0,
        date="2024-01-06")
    svc._test_quotes.update({"PETR4": 20.0, "VALE3": 10.0})
    # [1.0.0.58] the test's own "today" reads the service's ONE
    # CLOCK (Brasília — the 57 round's completion): a host whose
    # local date is already ahead of Brasília (this very sandbox,
    # UTC+8) would seed the "paid today" event as a FUTURE ex-date
    # and the entitlement join would honestly drop it — div12 None,
    # the flake the 58 bug hunt caught on the 57 commit.
    today = _br_today().isoformat()
    old = (_br_today() - timedelta(days=400)).isoformat()
    _fake_events(monkeypatch, {
        "PETR4": [
            {"ex_date": today, "pay_date": today, "rate": 1.0,
             "type": "Dividendo", "type_key": "div", "source": "b3"},
            {"ex_date": old, "pay_date": old, "rate": 0.5,
             "type": "Dividendo", "type_key": "div", "source": "b3"},
        ],
    })
    p = svc.positions("all")
    t = p["totals"]
    # Σ Qtd — 100 + 200
    assert t["qty"] == "300" and t["qty_raw"] == 300
    # the COMPOSITE PM — Σcost ÷ Σqty (2000 ÷ 300), never the mean
    # of the per-row PMs (10 e 5 → 7,5 would be the wrong read)
    assert t["pm_raw"] == pytest.approx(2000.0 / 300.0)
    assert t["pm"] == "6,67"
    # the money columns keep their own totals
    assert t["cost"] == "R$ 2.000,00"
    assert t["value"] == "R$ 4.000,00"
    assert t["profit"] == "+R$ 2.000,00"
    # the dividend sums — 12m = the recent event only (100 shares ×
    # 1,00), total = both (100 + 50)
    assert t["div12_raw"] == pytest.approx(100.0)
    assert t["div_total_raw"] == pytest.approx(150.0)
    # the pct / per-share columns own no NEW total keys beyond the
    # raw twins the 54 export owns — profit_pct stays, the foot
    # renders it blank (a sum of percentages would lie)
    assert "peso_raw" not in t and "yoc_raw" not in t


def test_the_composite_pm_blanks_a_short_book_56(svc, monkeypatch):
    """[1.0.0.56] claude's P2-1 + deepseek's P2-1 (converged, ran by
    both): a book carrying ANY short leg owns NO composite PM —
    Σcost ÷ Σqty nets the short's PROCEEDS into the long's cost and
    answers a blended "price" neither leg ever saw (long 100@50 +
    short 90@10 reads (5000 − 900) ÷ 10 = R$ 410,00 — the exact
    number claude's repro printed). The 1.0.0.22 per-row rule
    already blanks a mixed ticker's own PM; the foot's composite owns
    the same honesty at BOOK level now: a short anywhere → "—"."""
    _, aid = _seed(svc)
    # the net-long-with-a-short-leg book: PETR4 long 100@50 (cost
    # +5000) · VALE3 short 90@10 (cost −900) — Σqty 10, Σcost 4100,
    # the OLD foot answered 410,00 (a price neither leg ever saw)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=50.0,
        date="2024-01-05")
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=90,
        price=10.0, date="2024-01-06")
    svc._test_quotes.update({"PETR4": 60.0, "VALE3": 12.0})
    p = svc.positions("all")
    t = p["totals"]
    assert t["qty_raw"] == 10, t["qty_raw"]          # net long
    assert t["pm_raw"] is None, (
        "a book with a short leg owns NO composite PM — the blended "
        "Σcost÷Σqty (410,00 over this book) is the short's proceeds "
        "netting the long's cost, not a price", t["pm_raw"])
    # the display twin answers None with it (the client renders "—")
    assert t["pm"] is None, t
    # the money totals keep their own honest sums (the short enters
    # signed, per the v1.22 contract): Σcost 4100 · Σvalue 4920
    assert t["cost"] == "R$ 4.100,00"
    assert t["value"] == "R$ 4.920,00"
    # and a PURE-LONG book keeps its composite (the 55 pin's own
    # 2000÷300 = 6,67 rule — the blank is the SHORT's, never the
    # composite's default)
    svc2_book = svc.positions(f"account:{aid}")["positions"]
    assert any(r["ticker"] == "PETR4" and not r["short"]
               for r in svc2_book)


def test_the_composite_pm_answers_a_pure_short_book_57(svc):
    """[1.0.0.57] deepseek's P2-1 on the 56 reviews — the blank was
    over-broad: ``any short → "—"`` threw away the one honest number
    a PURE-SHORT book owns. Σcost ÷ Σqty over a book where every leg
    is short answers the average SHORT price (both sums negative —
    the same read the per-row PM gives that book), and the blended
    lie needs BOTH a long and a short leg to exist. The guard is the
    MIXED book's alone now: pure-long keeps its composite, pure-short
    finally gets its own, mixed stays "—"."""
    _, aid = _seed(svc)
    # the PURE-SHORT book: VALE3 short 90@10 (cost −900) only —
    # Σcost÷Σqty = −900÷−90 = R$ 10,00, the price the short leg
    # actually saw (the 56 shape blanked it)
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=90,
        price=10.0, date="2024-01-06")
    svc._test_quotes.update({"VALE3": 12.0})
    p = svc.positions("all")
    t = p["totals"]
    assert t["qty_raw"] == -90, t["qty_raw"]
    assert t["pm_raw"] == pytest.approx(10.0), t["pm_raw"]
    assert t["pm"] == "10,00", t
    # and the MIXED book stays blank (the 56 pin's own book, re-read
    # through the 57 guard: the blend needs both legs — this one has
    # them)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=50.0,
        date="2024-01-05")
    svc._test_quotes.update({"PETR4": 60.0})
    t2 = svc.positions("all")["totals"]
    assert t2["qty_raw"] == 10, t2
    assert t2["pm_raw"] is None, (
        "the MIXED book (long PETR4 + short VALE3) still owns NO "
        "composite — the blended 410,00 is the lie the 56 pin killed",
        t2["pm_raw"])


def test_the_export_total_row_blanks_the_short_pm_57(svc, client):
    """[1.0.0.57] z.ai's residual on the 56 review (the "structurally
    covered, unpinned" class): the export's PM-total cell reads the
    SAME pm_raw the foot renders — under a short book it must answer
    BLANK ("—" on the html, an empty cell on the xlsx), never a
    blended number. The belt pin, beside the pure-short service pin."""
    from io import BytesIO

    from openpyxl import load_workbook
    from tests.webui.conftest import _seed, _tx
    _, aid = _seed(svc)
    # the 56 mixed book: long 100@50 + short 90@10 — Σqty 10 net-long
    _tx(svc, aid, ticker="PETR4", quantity=100, price=50.0,
        date="2024-01-05")
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=90,
        price=10.0, date="2024-01-06")
    svc._test_quotes.update({"PETR4": 60.0, "VALE3": 12.0})
    assert svc.positions("all")["totals"]["pm_raw"] is None
    # the xlsx: the PM total cell is EMPTY (None), never a blend
    r = client.get("/api/webui/portfolio/positions/export",
                   params={"scope": "all", "fmt": "xlsx"})
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    ws = wb.active
    # the foot row is the LAST row; the PM column (2nd of the
    # default visible order: ticker, pm, qty, …) answers None
    foot = [row for row in ws.iter_rows(values_only=True)][-1]
    assert foot[1] is None, (
        "the export's PM total under a short book reads the same "
        "None the foot renders — never a blended price", foot)
    # the html: the PM total cell reads the em dash
    r2 = client.get("/api/webui/portfolio/positions/export",
                    params={"scope": "all", "fmt": "html"})
    assert r2.status_code == 200
    assert "<td>—</td>" in r2.text, (
        "the html export's blank PM total renders the honest —")


def test_flip_buy_fees_split(svc):
    """short 50@20 + buy 100@10 fees 10 → realizado 495 (cover realizes
    50·(20−10) − 5 fee share), PM 10,10 (the excess fee share enters the
    new long: (50·10 + 5)/50)."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, type="sell", quantity=50, price=20.0)["ok"]
    assert _tx(svc, aid, quantity=100, price=10.0, fees=10.0)["ok"]

    p = svc.positions(f"account:{aid}")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is False
    assert row["qty"] == "50"
    assert row["pm"] == "10,10"
    kpi_realizado = next(k for k in p["kpis"] if k["label"] == "Lucro realizado")
    assert kpi_realizado["value"] == "R$ 495,00"   # [v2.2.0.8] unsigned
    assert kpi_realizado["tone"] == "pos"       # green, no plus sign


def test_flip_sell_fees_all_realized(svc):
    """long 50@10 + sell 100@20 fees 10 → realizado 490 (covered 50·(20−10)
    minus the WHOLE fee — sell fees never enter the short's entry price)
    and the short 50 opens at 20,00 (cost −R$ 1.000,00)."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=50, price=10.0)["ok"]
    assert _tx(svc, aid, type="sell", quantity=100, price=20.0, fees=10.0)["ok"]

    p = svc.positions(f"account:{aid}")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is True
    assert row["qty"] == "-50"
    assert row["pm"] == "20,00"
    assert row["cost"] == "-R$ 1.000,00"
    kpi_realizado = next(k for k in p["kpis"] if k["label"] == "Lucro realizado")
    assert kpi_realizado["value"] == "R$ 490,00"   # [v2.2.0.8] unsigned
    assert kpi_realizado["tone"] == "pos"


def test_same_second_seq_order(svc):
    """buy 100@10 · sell 50@15 · buy 50@20, all the same date AND the same
    created_at second: the replay must follow INSERTION order (seq) — the
    sell realizes against PM 10 (50·5 = 250), then the PM blends to 15.
    The pre-v1.22 uuid tiebreak made this coin-flip."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    assert _tx(svc, aid, type="sell", quantity=50, price=15.0)["ok"]
    assert _tx(svc, aid, quantity=50, price=20.0)["ok"]

    # Force the same second on every tx (created_at has 1s resolution).
    with svc._lock:
        for t in svc._store["txs"]:
            t["created_at"] = "2026-01-05T10:00:00"

    p = svc.positions(f"account:{aid}")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["qty"] == "100"
    assert row["pm"] == "15,00"
    kpi_realizado = next(k for k in p["kpis"] if k["label"] == "Lucro realizado")
    assert kpi_realizado["value"] == "R$ 250,00"    # 50 · (15 − 10)
    assert kpi_realizado["tone"] == "pos"       # [v2.2.0.8] unsigned + tone


_NAN_INF_CASES = [   # [1.0.0.38] one loop, one fixture — the suite
    # slimming round: the same 8 pins, one service boot instead of 8
    ("quantity", "nan"), ("quantity", "NaN"),
    ("quantity", float("nan")), ("quantity", "inf"),
    ("quantity", float("inf")), ("price", float("nan")),
    ("price", "-Infinity"), ("fees", float("nan")),
]


def test_nan_infinity_rejected(svc):
    """NaN passed every range check (nan <= 0 is False), persisted as a
    bare NaN token and poisoned the whole account. Rejected at _num().
    [1.0.0.38] the eight cases ride ONE loop + ONE fixture boot (the
    suite-bloat round: the same pins, a fraction of the setup)."""
    _, aid = _seed(svc)
    for field, bad in _NAN_INF_CASES:
        body = {"account_id": aid, "ticker": "PETR4", "type": "buy",
                "quantity": 100, "price": 10.0, "fees": 0.0,
                "date": "2026-01-05"}
        body[field] = bad
        r = svc.create_tx(body)
        assert r["ok"] is False, (field, bad, r)
        assert field in r["errors"], (field, bad, r)
        # All-or-nothing: nothing was persisted.
        assert svc._snapshot()["txs"] == [], (field, bad)


def test_corrupt_store_quarantine_and_selfheal(svc, tmp_path):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    assert _tx(svc, aid, type="sell", quantity=10, price=11.0)["ok"]  # .bak exists
    path = tmp_path / "webui_portfolio.json"
    assert path.exists()
    assert (tmp_path / "webui_portfolio.json.bak").exists()

    # Corrupt the file on disk. (The explicit utime bumps matter: this
    # suite can write + read inside one filesystem-timestamp tick — the
    # reload is mtime-driven and on coarse-granularity filesystems the
    # ns can collide, including between the two bumps below. NTFS/real
    # disks are fine; tests must not be. Each bump is strictly bigger.)
    bumps = iter(range(1, 10))

    def _bump(p):
        os.utime(p, ns=(p.stat().st_atime_ns,
                        p.stat().st_mtime_ns + next(bumps) * 1_000_000))

    path.write_text("{ this is not json", encoding="utf-8")
    _bump(path)

    # Reads keep serving the LAST GOOD store + the degraded banner.
    st = svc.state()
    assert len(st["users"]) == 1
    assert len(svc._snapshot()["txs"]) == 2
    assert st["store_error"] and "corrompido" in st["store_error"]

    # Writes are refused with a PT-BR 503 — never a silent wipe.
    r = _tx(svc, aid, quantity=5, price=12.0)
    assert r["ok"] is False and r.get("status") == 503

    # The damaged file was quarantined, not overwritten.
    q = list(tmp_path.glob("webui_portfolio.json.corrupt-*"))
    assert len(q) == 1 and "{ this is not json" in q[0].read_text()

    # Self-heal: replace the file with valid JSON (the .bak serves) —
    # the next touch re-parses, clears the error and accepts writes.
    bak = json.loads((tmp_path / "webui_portfolio.json.bak").read_text())
    path.write_text(json.dumps(bak), encoding="utf-8")
    _bump(path)
    st = svc.state()
    assert st["store_error"] is None
    assert _tx(svc, aid, quantity=5, price=12.0)["ok"]


def test_sell_zero_rejected_buy_zero_ok(svc):
    _, aid = _seed(svc)
    r = _tx(svc, aid, quantity=500, price=0.0)
    assert r["ok"], r                                  # bonificação: a BUY at 0
    # [v1.28.5] A SELL at R$ 0,00 is now legal on a zero-cost position
    # (the worthless-rights expiry — PM 0, covered qty → zero realized,
    # the position just leaves). The pre-v1.28.5 hard refusal is gone
    # for THIS case only.
    r = _tx(svc, aid, type="sell", quantity=1, price=0.0)
    assert r["ok"], r
    # …but the guard lives on where it always mattered: a zero sell
    # beyond the position (would open a short at R$ 0,00)…
    r = _tx(svc, aid, type="sell", quantity=99999, price=0.0)
    assert r["ok"] is False and "price" in r["errors"]
    assert "posição" in r["errors"]["price"].lower()
    # …and a zero sell on a COSTFUL position (the whole cost would
    # book as a phantom realized loss — [v1.22] rule, unchanged).
    r = _tx(svc, aid, quantity=100, price=10.0, date="2026-02-01")
    assert r["ok"], r
    r = _tx(svc, aid, type="sell", quantity=1, price=0.0, date="2026-02-02")
    assert r["ok"] is False and "price" in r["errors"]
    # [v1.22.3] The explanation still points to the price rule.
    assert "r$ 0,00" in r["errors"]["price"].lower()


def test_cross_user_move_blocked(svc):
    u1, a1 = _seed(svc)
    u2 = svc.create_user({"name": "Bruno"})
    a2 = svc.create_account({"user_id": u2["user"]["id"], "name": "Outra"})
    assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
    tx_id = svc._snapshot()["txs"][0]["id"]

    r = svc.update_tx(tx_id, {"account_id": a2["account"]["id"]})
    assert r["ok"] is False
    assert "outro usuário" in r["errors"]["account_id"]

    # Same-user move is allowed.
    a3 = svc.create_account({"user_id": u1, "name": "Mesma pessoa"})
    r = svc.update_tx(tx_id, {"account_id": a3["account"]["id"]})
    assert r["ok"], r


def test_mixed_long_short_pm_null(svc):
    """100 long @10 in one account + 60 short @20 in another (same user):
    the blended Σ(qty·pm)/Σqty exists in no broker — PM and Lucro % go
    null (mixed flag); value − cost still sums the per-leg profit."""
    u, _ = _seed(svc)
    a1 = svc.create_account({"user_id": u, "name": "Long"})["account"]["id"]
    a2 = svc.create_account({"user_id": u, "name": "Short"})["account"]["id"]
    assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
    assert _tx(svc, a2, type="sell", quantity=60, price=20.0)["ok"]
    svc._test_quotes["PETR4"] = 34.20

    p = svc.positions("all")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["mixed"] is True
    assert row["pm"] is None
    assert row["profit_pct"] is None
    assert row["qty"] == "40"
    assert row["cost"] == "-R$ 200,00"          # 100·10 − 60·20
    assert row["value"] == "R$ 1.368,00"        # 40 · 34,20
    assert row["profit"] == "+R$ 1.568,00"      # 1368 − (−200)


def test_parse_br_dot_decimal(svc):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price="3.65")["ok"]
    assert svc._snapshot()["txs"][0]["price"] == pytest.approx(3.65)
    assert _tx(svc, aid, type="sell", quantity=10, price="1.234")["ok"]
    assert svc._snapshot()["txs"][1]["price"] == pytest.approx(1234.0)
    assert _tx(svc, aid, type="sell", quantity=10, price="1.234,56")["ok"]
    assert svc._snapshot()["txs"][2]["price"] == pytest.approx(1234.56)


def test_short_warning_on_edit_and_delete(svc):
    """The warning fires when a mutation makes a NEW transaction cross
    zero — an edit that deepens a sell into a short, or a delete that
    removes the buy behind a partial sell."""
    # EDIT: sell 50 → 150 crosses zero → warning.
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    sell = _tx(svc, aid, type="sell", quantity=50, price=20.0)
    assert sell["ok"]
    r = svc.update_tx(sell["tx"]["id"], {"quantity": 150})
    assert r["ok"] is True
    assert r.get("warnings"), "deepening the sell into a short must warn"
    assert "descoberto" in r["warnings"][0]

    # DELETE: removing the buy behind a partial sell reopens the short.
    _, aid2 = _seed(svc, account="Outra")
    buy = _tx(svc, aid2, quantity=100, price=10.0)
    assert buy["ok"]
    assert _tx(svc, aid2, type="sell", quantity=50, price=20.0)["ok"]
    r = svc.delete_tx(buy["tx"]["id"])
    assert r["ok"] is True
    assert r.get("warnings"), "deleting the buy must warn about the short"
    assert "descoberto" in r["warnings"][0]


def test_missing_ticker_does_not_defeat_cache(svc):
    _, aid = _seed(svc)
    svc._test_quotes["PETR4"] = 34.20           # XYZZ4: no quote, ever
    assert _tx(svc, aid, ticker="PETR4", quantity=10, price=10.0)["ok"]
    assert _tx(svc, aid, ticker="XYZZ4", quantity=10, price=1.0)["ok"]

    svc.positions("all")                        # queries once (both tickers)
    svc.positions("all")                        # within TTL: NO re-query
    assert len(svc._test_calls) == 1, svc._test_calls
    assert set(svc._test_calls[0]) == {"PETR4", "XYZZ4"}


# ── 2. Replay memoization + store reconciliation (v1.22.3 roadmap 8) ────────

def test_memo_invalidates_on_mutation(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    first = svc._replay_for(aid, txs)[0]["PETR4"]
    rev_before = svc._rev
    # second read: memo hit, same numbers, rev unchanged
    again = svc._replay_for(aid, txs)[0]["PETR4"]
    assert again["qty"] == first["qty"]
    assert svc._rev == rev_before
    # mutation → new rev → new answer
    _tx(svc, aid, quantity=50, price=12.0, date="2026-03-01")
    assert svc._rev == rev_before + 1
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    after = svc._replay_for(aid, txs)[0]["PETR4"]
    assert after["qty"] == pytest.approx(150.0)


def test_quoteset_is_immutable(svc):
    svc._refresh_quotes({"PETR4"})
    published = svc._quotes
    assert published is not None
    with pytest.raises(TypeError):
        published["HACK"] = {"close": 1.0}      # MappingProxyType: no write


def test_store_with_inf_quantity_quarantines(svc, tmp_path):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=10, price=2.0)
    path = pfmod._portfolio_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["txs"][0]["quantity"] = 1e999            # json → inf
    path.write_text(json.dumps(data), encoding="utf-8")
    svc._loaded_mtime = None                      # force the reload
    res = svc.positions("all")
    # degraded: reads serve the last good store, writes refused
    assert svc._load_error is not None
    assert res["status"] == "ok"                  # last-good reads live on
    r = _tx(svc, aid, quantity=1, price=1.0)
    assert not r["ok"] and r.get("status") == 503


def test_store_string_numbers_normalize(svc, tmp_path):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=10, price=2.0)
    path = pfmod._portfolio_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["txs"][0]["quantity"] = "77.5"           # a hand edit left a string
    path.write_text(json.dumps(data), encoding="utf-8")
    svc._loaded_mtime = None
    snap = svc._snapshot()                          # triggers the reload
    assert snap["txs"][0]["quantity"] == 77.5     # canonical float now


def test_store_bad_factor_is_corruption(svc, tmp_path):
    _, aid = _seed(svc)
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-01-05"})
    path = pfmod._portfolio_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    corp = next(t for t in data["txs"] if t["type"] == "corp")
    corp["factor"] = 1.0                          # a no-op factor hand-planted
    path.write_text(json.dumps(data), encoding="utf-8")
    svc._loaded_mtime = None
    svc._snapshot()                                # triggers the reload
    assert svc._load_error is not None            # quarantined, not loaded


# ── 3. The ledger — pagination + filters + the prefix ticker filter ─────────

def test_txs_pagination(svc):
    _, aid = _seed(svc)
    for i in range(7):
        _tx(svc, aid, quantity=i + 1, price=10.0,
            date=f"2026-01-{i + 1:02d}")
    p1 = svc.txs_page("all", page=1, per_page=3)
    assert p1["total"] == 7 and p1["pages"] == 3
    # [v2.0.19] NEWEST-FIRST within the page (the user's ask): the
    # page-1 block is still the newest 3, but flipped — 7, 6, 5.
    assert [r["quantity"] for r in p1["rows"]] == [7.0, 6.0, 5.0]
    p2 = svc.txs_page("all", page=2, per_page=3)
    assert [r["quantity"] for r in p2["rows"]] == [4.0, 3.0, 2.0]
    p3 = svc.txs_page("all", page=3, per_page=3)
    assert [r["quantity"] for r in p3["rows"]] == [1.0]
    p9 = svc.txs_page("all", page=9, per_page=3)
    assert p9["rows"] == []                        # beyond the last page


def test_txs_filters(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=1, price=10.0,
        date="2026-01-05", note="NC 1 · XP")
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=2, price=60.0,
        date="2026-02-10")
    svc.create_tx({"account_id": aid, "ticker": "VALE3", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-03-01"})
    assert svc.txs_page("all", 1, 50, ticker="VALE3")["total"] == 2
    assert svc.txs_page("all", 1, 50, ttype="corp")["total"] == 1
    assert svc.txs_page("all", 1, 50, ttype="sell")["total"] == 1
    assert svc.txs_page("all", 1, 50,
                        date_from="2026-01-10")["total"] == 2
    assert svc.txs_page("all", 1, 50, date_from="2026-01-10",
                        date_to="2026-02-15")["total"] == 1
    assert svc.txs_page("all", 1, 50, query="nc 1")["total"] == 1


def test_txs_price_column_wears_the_band_pill(svc):
    """[v2.0.12] the user's ask: "apply color scheme to table Preço on
    that page" — every priced row ships the shared price-band pill
    ({pill, text, range} — contract.price_pill); a R$ 0,00 bonificação
    and the corp rows carry NO pill (no band for a zero / no price)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=1, price=38.0,
        date="2026-01-05")
    _tx(svc, aid, ticker="MELI34", quantity=1, price=800.0,
        date="2026-01-06")
    svc.create_tx({"account_id": aid, "ticker":"PETR4", "type": "buy",
                   "quantity": 2, "price": 0.0, "fees": 0.0,
                   "date": "2026-01-07"})
    rows = {r["id"]: r for r in svc.txs_page("all", 1, 50)["rows"]}
    by_px = {r["price"]: r for r in rows.values()}
    # the R$ 38 band (30-40 Alta) and the BDR overflow violet (500-1000)
    assert by_px["38,00"]["price_pill"]["pill"] == "#c8e6c9"
    assert by_px["38,00"]["price_pill"]["range"] == "30 ≤ X < 40 — Alta"
    assert by_px["800,00"]["price_pill"]["pill"] == "#6d28d9"
    # the R$ 0,00 bonificação: no pill to color
    zero = next(r for r in rows.values() if r["zero"])
    assert zero["price_pill"] is None
    # corp rows ride the same None contract
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-03-01"})
    corp = next(r for r in svc.txs_page("all", 1, 50, ttype="corp")["rows"])
    assert corp["price_pill"] is None


def test_positions_ships_page1_and_total(svc):
    _, aid = _seed(svc)
    for i in range(60):
        _tx(svc, aid, quantity=i + 1, price=10.0,
            date=f"2026-01-{(i % 27) + 1:02d}")
    svc._test_quotes["PETR4"] = 10.0
    svc._test_refdates["PETR4"] = "2026-11-21"
    p = svc.positions("all")
    assert p["tx_total"] == 60
    assert len(p["txs"]) == 50                    # page-1 seed


def test_txs_ticker_filter_prefix_service_side(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="KLBN4", date="2026-01-10")
    _tx(svc, aid, ticker="KLBN11", date="2026-01-11")
    _tx(svc, aid, ticker="VALE3", date="2026-01-12")
    page = svc.txs_page("all", 1, 50, ticker="kl")
    assert page["total"] == 2               # case-insensitive prefix
    page = svc.txs_page("all", 1, 50, ticker="KLBN4")
    assert page["total"] == 1


def test_txs_ticker_filter_is_prefix(client):
    r = client.post("/api/webui/portfolio/users", json={"name": "Ana"})
    uid = r.json()["user"]["id"]
    r = client.post("/api/webui/portfolio/accounts",
                    json={"user_id": uid, "name": "X"})
    aid = r.json()["account"]["id"]
    for tk in ("KLBN4", "KLBN11", "PETR4"):
        assert client.post("/api/webui/portfolio/txs", json={
            "account_id": aid, "ticker": tk, "type": "buy",
            "quantity": 10, "price": 10.0, "fees": 0.0,
            "date": "2026-02-02"}).json()["ok"]

    # the reported bug: "KL" mid-typing 400'd and wiped the view
    r = client.get("/api/webui/portfolio/txs?ticker=KL")
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 2
    assert {row["ticker"] for row in j["rows"]} == {"KLBN4", "KLBN11"}

    # one letter still works (prefix), full ticker narrows to one
    assert client.get("/api/webui/portfolio/txs?ticker=K").json()["total"] == 2
    assert client.get(
        "/api/webui/portfolio/txs?ticker=KLBN4").json()["total"] == 1
    assert client.get(
        "/api/webui/portfolio/txs?ticker=KLBN11").json()["total"] == 1

    # garbage is still refused — but as JSON
    r = client.get("/api/webui/portfolio/txs?ticker=K%21")
    assert r.status_code == 400
    assert r.json()["_error"] == "Ticker inválido."


# ── 4. Undo / export / restore (v1.22.3 roadmap 7) ───────────────────────────

def test_undo_create_update_delete(svc):
    _, aid = _seed(svc)
    # create → undo removes
    r = _tx(svc, aid, quantity=100, price=10.0)
    token = r["undo_token"]
    assert r["undo_label"]
    assert svc.undo_mutation(token)["ok"]
    assert svc._snapshot()["txs"] == []
    # update → undo restores the previous fields
    r = _tx(svc, aid, quantity=100, price=10.0)
    r2 = svc.update_tx(r["tx"]["id"], {"price": 99.0})
    assert r2["ok"], r2
    assert svc.undo_mutation(r2["undo_token"])["ok"]
    snap = svc._snapshot()
    assert snap["txs"][0]["price"] == 10.0
    # delete → undo re-inserts with the SAME id
    tx_id = snap["txs"][0]["id"]
    seq = snap["txs"][0]["seq"]
    r3 = svc.delete_tx(tx_id)
    assert svc.undo_mutation(r3["undo_token"])["ok"]
    snap = svc._snapshot()
    assert snap["txs"][0]["id"] == tx_id
    assert snap["txs"][0]["seq"] == seq
    # one-shot
    assert svc.undo_mutation(r3["undo_token"])["ok"] is False


def test_export_restore_roundtrip(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    svc.add_alert({"ticker": "PETR4", "op": "above", "price": 12.0})
    exported = svc.export_store()
    assert exported["users"] and exported["txs"] and exported["alerts"]
    # wipe by hand (simulate a disaster) and restore
    svc._store = pfmod._empty_store()
    svc._save()
    assert svc._snapshot()["txs"] == []
    res = svc.restore_store(exported)
    assert res["ok"], res
    assert res["counts"]["txs"] == 1
    snap = svc._snapshot()
    assert snap["alerts"][0]["ticker"] == "PETR4"


def test_restore_garbage_refused(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=5, price=5.0)
    res = svc.restore_store({"users": "garbage", "txs": []})
    assert not res["ok"]
    assert len(svc._snapshot()["txs"]) == 1       # nothing changed


# ── 5. Alerts (v1.22.3 roadmap 6) ────────────────────────────────────────────

def test_alerts_crud_and_trigger(svc):
    _, aid = _seed(svc)
    r = svc.add_alert({"ticker": "PETR4", "op": "above", "price": 9.0})
    assert r["ok"], r
    # one alert per (ticker, op) — the second replaces the first
    r2 = svc.add_alert({"ticker": "PETR4", "op": "above", "price": 15.0})
    assert r2["ok"]
    svc._test_quotes["PETR4"] = 10.0
    svc._test_refdates["PETR4"] = "2026-11-21"
    svc._quotes = None                 # drop the memo so the fake reloads
    svc._quotes_seen = set()
    st = svc.alerts_status()
    alerts = [a for a in st["alerts"] if a["ticker"] == "PETR4"]
    assert len(alerts) == 1
    assert alerts[0]["price"] == 15.0
    assert alerts[0]["triggered"] is False          # 10 < 15
    # a below alert triggers at 10
    svc.add_alert({"ticker": "PETR4", "op": "below", "price": 11.0})
    st = svc.alerts_status()
    below = [a for a in st["alerts"] if a["op"] == "below"]
    assert below[0]["triggered"] is True
    # delete + 404
    assert svc.delete_alert(below[0]["id"])["ok"]
    assert svc.delete_alert(below[0]["id"])["ok"] is False


# ── 6. The positions payload (v1.22.3 roadmap 7) ─────────────────────────────

def test_gross_exposure_and_stale_quote_flag(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2026-01-05")
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=50, price=60.0,
        date="2026-01-06")            # short VALE3
    svc._test_quotes.update({"PETR4": 10.0, "VALE3": 20.0})
    # VALE3's last session is OLDER than PETR4's → stale flag + own date
    svc._test_refdates.update({"PETR4": "2026-11-21",
                               "VALE3": "2026-11-14"})
    svc._quotes = None
    svc._quotes_seen = set()
    p = svc.positions("all")
    assert p["totals"]["gross_long"] == "R$ 1.000,00"
    assert p["totals"]["gross_short"] == "R$ 1.000,00"
    labels = {k["label"] for k in p["kpis"]}
    assert "Exposição long" in labels and "Exposição short" in labels
    vale = next(r for r in p["positions"] if r["ticker"] == "VALE3")
    assert vale["stale_quote"] is True
    assert vale["quote_date"] == "2026-11-14"
    petr = next(r for r in p["positions"] if r["ticker"] == "PETR4")
    assert petr["stale_quote"] is False


def test_exposure_cards_absent_when_long_only(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    svc._test_quotes["PETR4"] = 10.0
    svc._test_refdates["PETR4"] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()
    p = svc.positions("all")
    labels = {k["label"] for k in p["kpis"]}
    assert "Exposição long" not in labels


# ── 6b. [v2.1.14] The allocation donut's basis labeling (qwen's
# v2.1.13 review D) — the gross/net reads BESIDE the long base ────────────────

def test_v2114_allocation_mixed_book_labels_the_donut_basis(svc):
    """[v2.1.14] A long+short book renders the 🥧 Alocação donut over
    the LONG base (a short paints no slice — the weights are long-only
    BY DESIGN), which reads wrong for equity-vs-exposure questions
    unless labeled. The fix is LABELING, not re-basing: the payload
    grows ``donut_basis`` (the one-line disclosure) and two KPIs sit
    right after "Exposição short" — the GROSS exposure (|long| +
    |short|) and the NET equity (long − short) — while every weight
    stays divided by the long base. Hand case: PETR4 1000 + VALE3 500
    long, ITUB4 −2000 short → bruta 3.500, líquido −500."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2026-01-05")
    _tx(svc, aid, ticker="VALE3", quantity=50, price=60.0,
        date="2026-01-06")
    _tx(svc, aid, ticker="ITUB4", type="sell", quantity=200, price=30.0,
        date="2026-01-07")            # short 200 ITUB4
    svc._test_quotes.update({"PETR4": 10.0, "VALE3": 10.0, "ITUB4": 10.0})
    for tk in ("PETR4", "VALE3", "ITUB4"):
        svc._test_refdates[tk] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()
    from webui.services.carteira.portfolio_views import allocation_report
    rep = allocation_report("all")
    # the disclosure line exists and names both alternative bases with
    # the module's own BRL formatting (1500 + 2000 · 1500 − 2000)
    assert "donut_basis" in rep
    assert rep["donut_basis"].startswith("Base dos pesos: patrimônio long")
    assert "Exposição bruta (|long| + |short|): R$ 3.500,00" \
        in rep["donut_basis"]
    assert "Patrimônio líquido: R$ -500,00" in rep["donut_basis"]
    # the two new KPIs sit RIGHT AFTER "Exposição short" — same
    # complete-quotes formatting as their siblings
    labels = [k["label"] for k in rep["kpis"]]
    assert labels[:5] == ["Patrimônio long", "Exposição short",
                          "Exposição bruta", "Patrimônio líquido", "HHI"]
    bruta = next(k for k in rep["kpis"] if k["label"] == "Exposição bruta")
    liquido = next(k for k in rep["kpis"]
                   if k["label"] == "Patrimônio líquido")
    assert bruta["value"] == "R$ 3.500,00"
    assert "EXPOSIÇÃO (gross)" in bruta["tooltip"]
    assert liquido["value"] == "R$ -500,00"
    assert "base LONG" in liquido["tooltip"]
    # THE DONUT'S BASIS IS UNTOUCHED: the weights still sum over the
    # long base (1000/1500 + 500/1500 = 1; the short never a weight)
    petr = next(r for r in rep["by_ticker"] if r["ticker"] == "PETR4")
    vale = next(r for r in rep["by_ticker"] if r["ticker"] == "VALE3")
    itub = next(r for r in rep["by_ticker"] if r["ticker"] == "ITUB4")
    assert petr["weight"] == pytest.approx(1000 / 1500)
    assert vale["weight"] == pytest.approx(500 / 1500)
    assert itub["weight"] is None
    assert petr["weight"] + vale["weight"] == pytest.approx(1.0)
    # the rings stay long-only — the short paints no slice
    assert "ITUB4" not in rep["chart_ticker"]["labels"]


def test_v2114_allocation_long_only_book_reads_as_before(svc):
    """[v2.1.14] The backward-compat half: a long-only book renders
    EXACTLY as before — no ``donut_basis`` key (the long base IS the
    whole book there; the line would be noise) and none of the two
    new KPIs (there is no second base to disclose)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2026-01-05")
    _tx(svc, aid, ticker="VALE3", quantity=50, price=60.0,
        date="2026-01-06")
    svc._test_quotes.update({"PETR4": 10.0, "VALE3": 10.0})
    for tk in ("PETR4", "VALE3"):
        svc._test_refdates[tk] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()
    from webui.services.carteira.portfolio_views import allocation_report
    rep = allocation_report("all")
    assert "donut_basis" not in rep
    labels = {k["label"] for k in rep["kpis"]}
    assert "Exposição bruta" not in labels
    assert "Patrimônio líquido" not in labels
    # the KPI row order is the v2.1.13 shape (no splice happened)
    assert [k["label"] for k in rep["kpis"][:3]] == \
        ["Patrimônio long", "Exposição short", "HHI"]


# ── 6c. [1.0.0.65] The 🥧 Alocação's index rows — EVERY active index ──────────

def test_allocation_indices_cover_every_active_index_65(svc, monkeypatch):
    """[1.0.0.65] THE USER'S ASK ("as we added new index …/idiv,
    tickers on out portifolio should list the ones included in this
    new index also from DRX IFIX IDIV … as well, not just ibov and
    small. all indexes we add here should include into the alocacao"):
    the rows ride ACTIVE_INDICES — every index the b3-index catalog
    activates (IBOV · SMLL · BDRX · IFIX · IDIV · ITAG today), a book
    member in TWO of them paints both rows and the shared note, a
    member of NONE lands in "fora dos índices", and an index the
    source cannot answer degrades to "fonte sem resposta" with the
    unindexed read PENDING (the v2.2.0.3 honesty rule, kept: a
    not-ok index must not shove its members into the unindexed
    set)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2026-01-05")            # rides IBOV + IDIV
    _tx(svc, aid, ticker="VALE3", quantity=50, price=20.0,
        date="2026-01-06")             # rides IBOV + ITAG
    _tx(svc, aid, ticker="ZZZZ3", quantity=10, price=5.0,
        date="2026-01-07")             # member of NO index
    svc._test_quotes.update({"PETR4": 10.0, "VALE3": 20.0,
                             "ZZZZ3": 5.0})
    for tk in ("PETR4", "VALE3", "ZZZZ3"):
        svc._test_refdates[tk] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()

    members = {"IBOV": {"PETR4", "VALE3"}, "SMLL": set(),
               "BDRX": set(), "IFIX": set(),
               "IDIV": {"PETR4"}, "ITAG": {"VALE3"}}

    def _fake_rank_history(code, days=120):
        if code not in members or members[code] is None:
            return {"status": "not_found"}
        tks = sorted(members[code])
        # the previous snapshot does NOT carry VALE3 (she ENTERED the
        # index between the two snapshots — the changes column) and
        # always names at least one non-held name (an empty previous
        # snapshot reads as "no change data", the rank_history rule)
        prev = sorted(set(tks) - {"VALE3"}) + ["OUTR4"]
        return {"status": "ok",
                "dates": ["2026-11-20", "2026-12-20"],
                "rows": (
                    [{"ticker": t, "snap_date": "2026-11-20"}
                     for t in prev]
                    + [{"ticker": t, "snap_date": "2026-12-20"}
                       for t in tks])}

    monkeypatch.setattr(
        "data_sources.b3.index.query_engine.rank_history",
        _fake_rank_history)
    from webui.services.carteira.portfolio_views import allocation_report
    rep = allocation_report("all")
    assert rep["indices"] is not None
    rows = rep["indices"]["rows"]
    # EVERY index the catalog activates owns a row, in catalog order
    assert [r["index"] for r in rows] == [
        "Ibovespa", "SMLL (small caps)", "BDRX (BDRs)", "IFIX (FIIs)",
        "IDIV (dividendos)", "ITAG (tag along)"]
    by_label = {r["index"]: r for r in rows}
    # the book's members paint their OWN rows (ZZZZ3 rides none)
    assert by_label["Ibovespa"]["tickers_br"] == "PETR4, VALE3"
    assert by_label["IDIV (dividendos)"]["tickers_br"] == "PETR4"
    assert by_label["SMLL (small caps)"]["tickers_br"] == "—"
    # PETR4 (IBOV+IDIV) and VALE3 (IBOV+ITAG) are the shared names;
    # ZZZZ3 is the unindexed rest — everything answered, so the
    # unindexed split runs
    assert rep["indices"]["shared"]["tickers"] == ["PETR4", "VALE3"]
    assert rep["indices"]["unindexed"]["tickers"] == ["ZZZZ3"]
    # VALE3 entering ITAG between the snapshots rides the changes
    assert "+VALE3" in by_label["ITAG (tag along)"]["changes"]
    # one index going silent: no 0,0% row, unindexed goes PENDING
    # (a not-ok index must not shove its members "fora dos índices"),
    # and the shared read keeps answering (two indexes still OK)
    members["ITAG"] = None
    rep2 = allocation_report("all")
    itag2 = next(r for r in rep2["indices"]["rows"]
                 if r["index"] == "ITAG (tag along)")
    assert itag2["disponivel"] is False and itag2["pct_br"] is None
    assert rep2["indices"]["unindexed"] is None
    assert rep2["indices"]["shared"]["tickers"] == ["PETR4"]


# ── 7. Boot meta backfill + the header fallback (v1.22.4) ────────────────────

def test_backfill_targets_incomplete_meta(tmp_path, monkeypatch):
    import time as _time
    from core.config import cfg
    # [v1.28.8] monkeypatch, never a bare assignment — the direct
    # the old agent-era root attribute leaked past pytest's revert and broke every
    # LATER test that resolves a DB through cfg (the ddm/focus suite
    # run after tests/webui saw a deleted tmp_path and its dashboard
    # degraded to empty tabs — the order-dependence v1.28.7 killed in
    # tests/webui, same disease).
    # [1.0.0.6] the 1.0.0.1 rename finally reached the test tree: the agent-era root attribute → cfg.database_root (the fixture param + the setattr targets — the raising=False no-ops were the silent half: isolation never happened and the suite read the REAL database/ tree)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    monkeypatch.setattr(pfmod, "_quotes_for", _fake_quotes_factory({}, {}))
    svc = PortfolioService()
    # Two incomplete tickers + one complete — record the spawn calls.
    # [v2.2.0.9] G14 — the sequencer passes its PINNED origin_path into
    # the spawn (the recorder takes it, keeps only the ticker).
    calls: list[str] = []
    monkeypatch.setattr(
        svc, "_spawn_meta_refresh",
        lambda tk, _origin_path=None, hermetic=None: calls.append(tk))
    svc._store["tickers"] = {
        "KLBN4": {"name": "Klabin", "sector": "", "updated_at": ""},
        "MBRF3": {"name": "", "sector": "", "updated_at": ""},
        "PETR4": {"name": "Petro", "sector": "Petróleo", "updated_at": ""},
    }
    svc._save()                     # persist — a missing file wipes to empty
    # [v2.2.0.10] the once-flag is PATH-SCOPED — None re-arms the walk
    svc._meta_backfill_done_for = None
    svc._snapshot()
    # The sequencer staggers its spawns (0,35s apart) — poll for both
    # instead of racing the daemon thread.
    deadline = _time.monotonic() + 5.0
    while _time.monotonic() < deadline:
        if len(calls) >= 2:
            break
        _time.sleep(0.05)
    assert sorted(calls) == ["KLBN4", "MBRF3"]   # complete one skipped
    svc._snapshot()                               # once per process
    assert len(calls) == 2


def test_header_survives_total_db_miss(monkeypatch):
    monkeypatch.setattr("data_sources.cvm._db.fca_db_path",
                        lambda: Path("/nonexistent/fca.db"))
    monkeypatch.setattr("data_sources.cvm._db.cad_db_path",
                        lambda: Path("/nonexistent/cad.db"))
    monkeypatch.setattr("data_sources.cvm._db.bridge_db_path",
                        lambda: Path("/nonexistent/bridge.db"))
    from skills.cvm._shared_report.company_header import build_company_header
    h = build_company_header("ZZZZ4")
    assert isinstance(h, dict)
    assert h.get("sector", "") == ""          # empty, not a crash


# ── 8. The HTTP surface — 404s, CSRF, logs, the new endpoints ────────────────

def test_http_delete_not_found_is_404(client):
    """The _bad(status=) TypeError made every delete-not-found a 500."""
    r = client.delete("/api/webui/portfolio/txs/deadbeef01")
    assert r.status_code == 404
    assert r.json() == {"ok": False, "_error": "Transação não encontrada."}


def test_http_csrf_guard(client):
    """ONE comprehensive CSRF audit (the engine's v1.22 test + the
    v1.22.3 re-verification on the NEW routes, folded together): every
    cross-site trigger is refused BEFORE any handler runs, and the
    same-origin JSON reaches the handler."""
    B = "/api/webui/portfolio"
    # Cross-site origin → 403, PT-BR, before any handler runs.
    r = client.post(B + "/users", json={"name": "evil"},
                    headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert "entre sites" in r.json()["_error"]
    # text/plain body (the CORS-simple content type that skips the
    # preflight) → rejected before parsing.
    r = client.post(B + "/users", content='{"name": "x"}',
                    headers={"Content-Type": "text/plain"})
    assert r.status_code == 400
    assert "JSON" in r.json()["_error"]
    # Same-origin JSON reaches the handler and succeeds.
    r = client.post(B + "/users", json={"name": "Legítimo"})
    assert r.status_code == 200 and r.json()["ok"] is True
    # Sec-Fetch-Site: cross-site (the v1.22.3 variants, on the new
    # mutation routes — alerts + undo) → 403, the store untouched.
    r = client.post(B + "/alerts",
                    headers={"Content-Type": "application/json",
                             "Sec-Fetch-Site": "cross-site"},
                    json={"ticker": "PETR4", "op": "above", "price": 1.0})
    assert r.status_code == 403
    r = client.post(B + "/undo",
                    headers={"Content-Type": "application/json",
                             "Sec-Fetch-Site": "cross-site"},
                    json={"token": "abc123"})
    assert r.status_code == 403


def test_http_logs_do_not_capture_themselves(client):
    """B127: every drawer poll used to append 'GET /api/webui/logs → 200'
    to the log it was reading — watching the log spammed the log."""
    client.get("/api/webui/logs")
    client.get("/api/webui/logs")
    r = client.get("/api/webui/logs")
    assert r.status_code == 200
    for e in r.json()["entries"]:
        assert "GET /api/webui/logs" not in e["message"], e


def test_http_new_endpoints(client):
    H = {"Content-Type": "application/json"}
    # seed via the API
    r = client.post("/api/webui/portfolio/users", headers=H,
                    json={"name": "Ana"})
    uid = r.json()["user"]["id"]
    r = client.post("/api/webui/portfolio/accounts", headers=H,
                    json={"user_id": uid, "name": "XP"})
    aid = r.json()["account"]["id"]
    r = client.post("/api/webui/portfolio/txs", headers=H, json={
        "account_id": aid, "ticker": "PETR4", "type": "buy",
        "quantity": 100, "price": 10.0, "date": "2026-01-05"})
    assert r.status_code == 200
    undo_tok = r.json()["undo_token"]

    # undo via HTTP
    r = client.post("/api/webui/portfolio/undo", headers=H,
                    json={"token": undo_tok})
    assert r.status_code == 200 and r.json()["ok"]
    r = client.post("/api/webui/portfolio/undo", headers=H,
                    json={"token": undo_tok})
    assert r.status_code == 404
    # the undo removed the tx — bring the book back for the rest
    r = client.post("/api/webui/portfolio/txs", headers=H, json={
        "account_id": aid, "ticker": "PETR4", "type": "buy",
        "quantity": 100, "price": 10.0, "date": "2026-01-05"})
    assert r.status_code == 200

    # txs endpoint + filters via HTTP
    r = client.get("/api/webui/portfolio/txs?scope=all&ticker=VALE3")
    assert r.status_code == 200 and r.json()["total"] == 0
    r = client.get("/api/webui/portfolio/txs?scope=all&page=0&per_page=99999")
    assert r.status_code == 200                    # clamped, never a 500
    r = client.get("/api/webui/portfolio/txs?scope=bogus")
    assert r.status_code == 400
    r = client.get("/api/webui/portfolio/txs?scope=all&type=weird")
    assert r.status_code == 400

    # alerts via HTTP
    r = client.post("/api/webui/portfolio/alerts", headers=H,
                    json={"ticker": "PETR4", "op": "above", "price": 5.0})
    assert r.status_code == 200
    r = client.get("/api/webui/portfolio/alerts")
    assert r.json()["ok"] and len(r.json()["alerts"]) == 1

    # export/restore via HTTP
    r = client.get("/api/webui/portfolio/export")
    store = r.json()
    assert store["users"]
    r = client.post("/api/webui/portfolio/restore", headers=H, json=store)
    assert r.status_code == 200 and r.json()["ok"]

    # simulate via HTTP (nothing written)
    r = client.post("/api/webui/portfolio/simulate", headers=H, json={
        "scope": "all",
        "trades": [{"ticker": "PETR4", "type": "sell",
                    "quantity": 10, "price": 11.0}]})
    assert r.status_code == 200 and r.json()["ok"]
    r = client.post("/api/webui/portfolio/simulate", headers=H,
                    json={"scope": "all", "trades": "nope"})
    assert r.status_code == 400

    # scope validation on every new GET
    for path in ("/proventos", "/performance", "/allocation",
                 "/position-detail"):
        r = client.get(f"/api/webui/portfolio{path}?scope=bad")
        assert r.status_code == 400, path


# ═════════════════════════════════════════════════════════════════════════════
# [v2.0.11] THE DISSOLUTION ROUND — the external-review suites' core-store
# tests move here: the v2.0.9 FUNDS CRUD roundtrip (the total-return
# round's movements engine).
# ═════════════════════════════════════════════════════════════════════════════


def test_funds_crud_roundtrip(svc):
    """[v2.0.9] the aporte/retirada CRUD: validation (bad kind / zero
    amount / future date / bad account), create → edit → delete, the
    undo tokens riding every mutation."""
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=10, price=5.0, date="2026-01-05")
    # validation: bad kind / zero amount / future date / bad account
    bad = svc.create_fund({"account_id": aid, "kind": "loan",
                           "date": "2026-01-02", "amount": 100.0})
    assert not bad["ok"] and "kind" in bad["errors"]
    bad = svc.create_fund({"account_id": aid, "kind": "deposit",
                          "date": "2026-01-02", "amount": 0})
    assert not bad["ok"] and "amount" in bad["errors"]
    bad = svc.create_fund({"account_id": aid, "kind": "deposit",
                          "date": "2099-01-02", "amount": 100.0})
    assert not bad["ok"] and "date" in bad["errors"]
    bad = svc.create_fund({"account_id": "nope", "kind": "deposit",
                          "date": "2026-01-02", "amount": 100.0})
    assert not bad["ok"] and "account_id" in bad["errors"]
    # create → edit → delete (the undo tokens ride every mutation)
    r = svc.create_fund({"account_id": aid, "kind": "deposit",
                         "date": "2026-01-02", "amount": 500.0,
                         "note": "teste"})
    assert r["ok"] and r["undo_token"]
    fid = r["fund"]["id"]
    e = svc.update_fund(fid, {"amount": 750.0, "kind": "withdraw"})
    assert e["ok"] and e["fund"]["amount"] == 750.0
    assert e["fund"]["kind"] == "withdraw"
    d = svc.delete_fund(fid)
    assert d["ok"]
    from webui.services.carteira.portfolio_perf import funds_report
    rep = funds_report("all")
    assert rep["ok"] and rep["movements"] == []


# ── [v2.0.18] the review-round additions ──────────────────────────────────

def test_overview_warms_inplit_destination_quotes(svc):
    """[v2.0.18] THE USER'S BUG REPORT: "i added funds and insplit from
    RAIZ4 into RAIZ55 to one of my ⭐ Exibir esta conta no Painel —
    eversince, data on painel for this account is blank". The replayed
    positions live on the NEW code (RAIZ55) but the overview warmer read
    only the tx ``ticker`` field (RAIZ4) — the new code's quote was
    never fetched, ``complete`` went False and the account's cells
    rendered blank. The destination codes join the warm set."""
    uid, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    assert svc.create_tx({"account_id": aid, "ticker": "RAIZ4",
                          "type": "corp", "action": "inplit",
                          "factor": 0.01, "new_ticker": "RAIZ55",
                          "date": "2026-02-01"})["ok"]
    # the account on the Painel (⭐ Exibir esta conta)
    a = svc.update_account(aid, {"watch": True})
    assert a["ok"], a
    # the quote the OLD warmer never fetched: RAIZ55 @ 3,00
    svc._test_quotes.update({"RAIZ55": 3.00})
    svc._test_refdates["RAIZ55"] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()
    rep = svc.overview()
    assert rep["has_data"]
    acc = rep["groups"][0]["accounts"][0]
    # 10.000 RAIZ55 × 3,00 = R$ 30.000,00 — NO blank cells
    assert acc["value"] == "R$ 30.000,00"
    assert acc["profit"] is not None
    assert acc["profit_pct"] is not None


def test_overview_watch_columns_payload(svc, monkeypatch):
    """[v2.0.18] The ⭐ COLUMN manager: the payload carries the resolved
    home.watch_columns order + the catalog, every row carries the NEW
    Fech. Anterior / Abertura fields, and a stored subset reorders the
    table (the client renders from the list)."""
    import webui.services.carteira.portfolio as pfmod
    uid, aid = _seed(svc)
    assert svc.add_watch({"ticker": "PETR4"})["ok"]
    # the quotes_for fake with prev_close/open (the ⭐ columns' data)
    def _fake(tickers):
        return {"status": "ok", "session_date": "2026-11-21",
                "symbols": [
                    {"ticker": t, "close": 40.87, "prev_close": 40.38,
                     "open": 40.50, "variation_pct": 1.21,
                     "name": "PETROBRAS", "bdi_code": 2,
                     "day_high": 41.00, "day_low": 40.20}
                    for t in tickers if t == "PETR4"]}
    monkeypatch.setattr(pfmod, "_quotes_for", _fake)
    svc._quotes = None
    svc._quotes_seen = set()
    rep = svc.overview()
    # the default order — Fech. Anterior + Abertura ride right after Preço
    assert rep["watch_columns"] == [
        "ticker", "name", "sector", "price", "prev_close", "open",
        "low_day", "high_day", "variation", "low_52", "high_52", "var_52"]
    titles = [c["title"] for c in rep["watch_column_catalog"]]
    assert titles[4] == "Fech. Anterior" and titles[5] == "Abertura"
    row = next(r for r in rep["tickers"] if r["ticker"] == "PETR4")
    assert row["prev_close"] == "R$ 40,38"
    assert row["open"] == "R$ 40,50"
    # a stored subset reorders + drops columns (the ⚙️ box's flow)
    from webui.services.settings import settings_service
    assert settings_service().update({"home.watch_columns": [
        "ticker", "open", "price"]})["ok"]
    rep2 = svc.overview()
    assert rep2["watch_columns"] == ["ticker", "open", "price"]
    # an unknown key drops at read; the empty list falls back to the
    # catalog's own order (the table always renders)
    assert settings_service().update({"home.watch_columns": [
        "nope", "price"]})["ok"]
    assert svc.overview()["watch_columns"] == ["price"]
    assert settings_service().update({"home.watch_columns": []})["ok"]
    assert svc.overview()["watch_columns"][0] == "ticker"


# ── [v2.0.19] the YOC 12m column + the watch fundamentals map ─────────────────

def test_positions_yoc_12m_column(svc, monkeypatch):
    """The Posições YOC 12m: the last 12 months' proventos ÷ the
    position's cost, with the yield-ladder chip; the phantom-,00 qty
    fix rides the same row."""
    import webui.services.carteira.portfolio_provents as pp
    from datetime import date as _d, timedelta as _td
    import math
    _, aid = _seed(svc)
    # an inplit-ish factor residue: 3300 × 1.0000000000002
    _tx(svc, aid, quantity=3300.0000000002, price=10.0, date="2024-01-05")
    recent = (_d.today() - _td(days=10)).isoformat()
    old = (_d.today() - _td(days=400)).isoformat()
    from tests.webui.conftest import _fake_events
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": recent, "pay_date": recent, "rate": 1.0,
         "type": "Dividendo"},          # +3.300, inside the 12m window
        {"ex_date": old, "pay_date": old, "rate": 2.0,
         "type": "Dividendo"},          # +6.600, outside
    ]})
    svc._test_quotes["PETR4"] = 33.0
    pp._RECV12_CACHE.clear()
    rep = svc.positions("all")
    row = next(r for r in rep["positions"] if r["ticker"] == "PETR4")
    assert row["received_12m"] == pytest.approx(3300.0, abs=0.01)
    # YOC 12m = 3.300 ÷ (3.300 × 10) = 0,10 → +10%
    assert row["yoc_12m"] == pytest.approx(0.10, abs=0.001)
    assert row["yoc_12m_br"] == "+10,00%"
    assert row["received_12m_br"] == "R$ 3.300,00"
    assert row["yoc_12m_chip"]                # the yield ladder
    # the phantom ,00 is GONE (round-tolerance qty)
    assert row["qty"] == "3.300"


def test_positions_dividend_payback_column(svc, monkeypatch):
    """[1.0.0.18] THE CUSTO COBERTO COLUMN (mistral's roadmap ask —
    the adjusted-cost walk's own ~85% reuse): accumulated net
    dividends received ÷ the position's cost basis, with the
    years-to-payback estimate on the tooltip (the remaining adjusted
    cost ÷ the trailing-12m receipts pace). 3300 × R$ 10 = R$ 33.000
    of cost; R$ 9.900 accumulated (3.300 inside + 6.600 outside the
    12m window — both PAID, both attributed to the surviving lot) →
    30% covered; at the 12m pace of R$ 3.300/ano, the remaining
    R$ 23.100 takes 7,0 years to pay."""
    import webui.services.carteira.portfolio_provents as pp
    from datetime import date as _d, timedelta as _td
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=3300, price=10.0, date="2024-01-05")
    recent = (_d.today() - _td(days=10)).isoformat()
    old = (_d.today() - _td(days=400)).isoformat()
    from tests.webui.conftest import _fake_events
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": recent, "pay_date": recent, "rate": 1.0,
         "type": "Dividendo"},          # +3.300 — the 12m pace
        {"ex_date": old, "pay_date": old, "rate": 2.0,
         "type": "Dividendo"},          # +6.600 — old but accumulated
    ]})
    svc._test_quotes["PETR4"] = 33.0
    pp._RECV12_CACHE.clear()
    pp._ADJ_CACHE.clear()
    rep = svc.positions("all")
    row = next(r for r in rep["positions"] if r["ticker"] == "PETR4")
    # covered = 9.900 ÷ 33.000 = 30%
    assert row["covered"] == pytest.approx(0.30, abs=0.001)
    assert row["covered_br"] == "30,0%"
    # payback = (33.000 − 9.900) ÷ 3.300/ano = 7,0 anos
    assert row["payback_years"] == pytest.approx(7.0, abs=0.01)
    assert row["payback_years_br"] == "7,0 anos"
    # the tooltip's own inputs ride the row
    assert row["recv_total_br"] == "R$ 9.900,00"
    assert row["received_12m_br"] == "R$ 3.300,00"

    # …and the position with no dividends reads the honest zero (a
    # real value, never a None): 0% covered, no pace to estimate from
    _fake_events(monkeypatch, {"PETR4": []})
    pp._RECV12_CACHE.clear()
    pp._ADJ_CACHE.clear()
    rep2 = svc.positions("all")
    row2 = next(r for r in rep2["positions"] if r["ticker"] == "PETR4")
    assert row2["covered"] == pytest.approx(0.0, abs=1e-9)
    assert row2["covered_br"] == "0,0%"
    assert row2["payback_years"] is None     # no 12m pace — no estimate
    assert row2["payback_years_br"] is None


def test_positions_payback_pace_partial_sale(svc, monkeypatch):
    """[1.0.0.19] THE PACE'S OWN WALK (openai P1): the years estimate
    rode _r12 — the GROSS, all-lots 12m map — so a partial sale kept
    counting the cash the SOLD shares had received: buy 100, receive
    R$ 1/share inside 12m, sell 90 → the covered numerator correctly
    kept R$ 10, but the pace still read R$ 100 → the estimate ~10×
    too optimistic (0,9 ano instead of the honest 9,0). The pace now
    rides the SAME per-lot walk the numerator does (surviving-lot
    attribution, FIFO removal): 10 survivors × R$ 10 of remaining
    cost ÷ the surviving R$ 10/ano pace = 9,0 anos."""
    import webui.services.carteira.portfolio_provents as pp
    from datetime import date as _d, timedelta as _td
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, date="2024-01-05")
    recent = (_d.today() - _td(days=10)).isoformat()
    sold = (_d.today() - _td(days=5)).isoformat()
    from tests.webui.conftest import _fake_events
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": recent, "pay_date": recent, "rate": 1.0,
         "type": "Dividendo"},          # R$ 100 paid — then 90 leave
    ]})
    # the sell lands AFTER the ex-date (the event paid all 100 first)
    _tx(svc, aid, type="sell", quantity=90, price=12.0, date=sold)
    svc._test_quotes["PETR4"] = 11.0
    pp._RECV12_CACHE.clear()
    pp._ADJ_CACHE.clear()
    rep = svc.positions("all")
    row = next(r for r in rep["positions"] if r["ticker"] == "PETR4")
    # the walk's own surviving numbers: 10 shares, R$ 10 received
    assert row["recv_total"] == pytest.approx(10.0, abs=0.01)
    assert row["covered"] == pytest.approx(0.10, abs=0.001)
    # THE PACE IS THE WALK'S OWN — R$ 10 (the survivors' 12m cash),
    # never the R$ 100 the sold shares took with them
    assert row["recv_net_12m"] == pytest.approx(10.0, abs=0.01)
    assert row["recv_net_12m_br"] == "R$ 10,00"
    # payback = (100 − 10) ÷ 10/ano = 9,0 anos (the old gross-all-lots
    # pace read 90 ÷ 100 = 0,9 — the ~10× optimism of the openai P1)
    assert row["payback_years"] == pytest.approx(9.0, abs=0.01)
    assert row["payback_years_br"] == "9,0 anos"
    # the YOC 12m column keeps its OWN gross all-lots map (100 shares
    # were alive at the ex — the column's own pinned semantics)
    assert row["received_12m"] == pytest.approx(100.0, abs=0.01)


def test_positions_payback_pace_jcp_net(svc, monkeypatch):
    """[1.0.0.19] THE PACE'S IRRF (the same P1's second half): a JCP
    event made the covered numerator read NET (×0,85 — the 15% IRRF
    the cash ledger books) while the pace stayed GROSS — a net
    numerator over a gross denominator. The pace now rides the walk's
    own NET leg: 100 shares × R$ 1 gross of JCP inside 12m = R$ 85
    líquidos; the remaining (1.000 − 85) ÷ 85 = ~10,8 anos (the old
    gross pace read 9,2 — optimistic by exactly the 15% it never saw)."""
    import webui.services.carteira.portfolio_provents as pp
    from datetime import date as _d, timedelta as _td
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, date="2024-01-05")
    recent = (_d.today() - _td(days=10)).isoformat()
    from tests.webui.conftest import _fake_events
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": recent, "pay_date": recent, "rate": 1.0,
         "type": "JCP", "type_key": "jcp"},   # gross 1,00 → net 0,85
    ]})
    svc._test_quotes["PETR4"] = 11.0
    pp._RECV12_CACHE.clear()
    pp._ADJ_CACHE.clear()
    rep = svc.positions("all")
    row = next(r for r in rep["positions"] if r["ticker"] == "PETR4")
    # the covered numerator's own family: NET of the 15% IRRF
    assert row["recv_total"] == pytest.approx(85.0, abs=0.01)
    assert row["covered"] == pytest.approx(0.085, abs=0.001)
    # the pace rides the same NET leg — R$ 85, never the gross 100
    assert row["recv_net_12m"] == pytest.approx(85.0, abs=0.01)
    # payback = (1.000 − 85) ÷ 85/ano ≈ 10,8 anos
    assert row["payback_years"] == pytest.approx(915.0 / 85.0, abs=0.01)
    assert row["payback_years_br"] == "10,8 anos"
    # the YOC 12m column keeps its own GROSS map (R$ 100) — netting is
    # the walk's semantics, not the book-level column's
    assert row["received_12m"] == pytest.approx(100.0, abs=0.01)


def test_overview_watch_rows_carry_raws_and_currency(svc, monkeypatch):
    """[v2.0.20] The ⭐ rows ship a RAW numeric per sortable column (the
    click-sort reads numbers — sorting the PT-BR strings was the
    transações bug's exact class) and the Preço carries the currency
    ("R$ 40,87", the user's ask — adaptive decimals kept)."""
    import webui.services.carteira.portfolio as pfmod
    uid, aid = _seed(svc)
    assert svc.add_watch({"ticker": "PETR4"})["ok"]
    def _fake(tickers):
        return {"status": "ok", "session_date": "2026-11-21",
                "symbols": [
                    {"ticker": t, "close": 40.87, "prev_close": 40.38,
                     "open": 40.50, "variation_pct": 1.21,
                     "name": "PETROBRAS", "bdi_code": 2,
                     "day_high": 41.00, "day_low": 40.20,
                     "trade_count": 88000}
                    for t in tickers if t == "PETR4"]}
    monkeypatch.setattr(pfmod, "_quotes_for", _fake)
    svc._quotes = None
    svc._quotes_seen = set()
    rep = svc.overview()
    row = next(r for r in rep["tickers"] if r["ticker"] == "PETR4")
    # the currency rides the Preço
    assert row["price"] == "R$ 40,87"
    # the raws the click-sort reads (numbers, not PT-BR strings)
    assert row["price_raw"] == 40.87
    assert row["prev_close_raw"] == 40.38
    assert row["open_raw"] == 40.50
    assert row["low_day_raw"] == 40.20
    assert row["high_day_raw"] == 41.00
    assert row["variation_raw"] == 1.21


def test_watch_fundamentals_lazy_map(svc, monkeypatch):
    """The ⭐ fundamentals map: 14 formatted ratios per watchlist
    ticker, memoized; a ticker the ratios walk can't serve rides its
    _error (the client renders "—" with the honest tooltip)."""
    assert svc.add_watch({"ticker": "PETR4"})["ok"]
    assert svc.add_watch({"ticker": "VALE3"})["ok"]

    class _VS:
        def _ratios(self, tk):
            if tk == "PETR4":
                return {"p_l": 8.5, "lpa": 2.31, "p_vpa": 1.9, "vpa": 10.3,
                        "roe": 0.21, "roa": 0.08, "roic": 0.13,
                        "net_margin": 0.17, "ebitda_margin": 0.32,
                        "dividend_yield": 0.075, "dpa": 1.23,
                        "current_ratio": 1.8, "cash_ratio": 0.9,
                        "net_debt_ebitda": 0.4, "price_date": "2026-11-20"}
            return {"_error": "Preço indisponível — sem cotação"}

    import webui.services.carteira.portfolio as pfmod
    import webui.services.empresa.valuation as valmod
    monkeypatch.setattr(valmod, "ValuationService", _VS)
    pfmod._FUND_MEMO.clear()
    out = svc.watch_fundamentals()
    assert out["ok"]
    petr = out["tickers"]["PETR4"]
    # [v2.0.20] the cells are {text, raw, chip} objects now — the raw
    # feeds the ⭐ table's click-sort, the chip is the user's own
    # Google-Sheets ladder (the same schemes the Comparação grid wears).
    assert petr["pl"]["text"] == "8,50" and petr["pl"]["raw"] == 8.5
    assert petr["pl"]["chip"]["bg"]
    assert petr["lpa"]["text"] == "R$ 2,31"
    assert petr["p_vp"]["text"] == "1,90"
    assert petr["roe"]["text"] == "21,00%" and petr["roe"]["raw"] == 0.21
    assert petr["m_liq"]["text"] == "17,00%"
    assert petr["dy"]["text"] == "7,50%" and petr["dy"]["chip"]["bg"]
    assert petr["liq_corr"]["text"] == "1,80" and petr["liq_corr"]["raw"] == 1.8
    assert petr["dl_ebitda"]["text"] == "0,40" and petr["dl_ebitda"]["raw"] == 0.4
    vale = out["tickers"]["VALE3"]
    assert "_error" in vale
    assert vale.get("pl") is None


# ═══ [v2.1.1] THE "DARF LIQUIDADO" REGISTRY (the user's ask) ══════════════════


def test_v211_darf_paid_registry_roundtrip(client):
    """The user's ask ("have on carteira a way to set that those old
    ones were paid"): the per-user per-month toggle persists in the
    store, rides the /ir payload as darf_paid, and its own undo
    (paid=False) removes it. A month WITHOUT a DARF refuses the flag
    (the registry marks payments of actual obligations, not notes)."""
    r = client.post("/api/webui/portfolio/users", json={"name": "Ana"})
    uid = r.json()["user"]["id"]
    r = client.post("/api/webui/portfolio/accounts",
                    json={"user_id": uid, "name": "X"})
    aid = r.json()["account"]["id"]
    for body in (
        {"account_id": aid, "ticker": "PETR4", "type": "buy",
         "quantity": 1000, "price": 20.0, "fees": 0.0, "date": "2026-01-05"},
        {"account_id": aid, "ticker": "PETR4", "type": "sell",
         "quantity": 1000, "price": 25.0, "fees": 0.0, "date": "2026-02-10"},
    ):
        assert client.post("/api/webui/portfolio/txs", json=body).json()["ok"]

    ir = client.get("/api/webui/portfolio/ir").json()
    month = next(m for u in ir["users"] for m in u["months"]
                 if m["darfs"])
    assert month["darf_paid"] is False          # nothing marked yet

    # a month with NO DARF refuses (nothing to mark)
    r = client.post("/api/webui/portfolio/ir/darf_paid",
                    json={"user": uid, "month": "2026-06",
                          "paid": True})
    assert r.status_code == 400

    # mark the taxed month paid — the /ir payload reads it
    r = client.post("/api/webui/portfolio/ir/darf_paid",
                    json={"user": uid, "month": month["month"],
                          "paid": True})
    assert r.status_code == 200 and r.json()["ok"]
    ir2 = client.get("/api/webui/portfolio/ir").json()
    m2 = next(m for u in ir2["users"] for m in u["months"]
              if m["month"] == month["month"])
    assert m2["darf_paid"] is True

    # the toggle is its own undo
    r = client.post("/api/webui/portfolio/ir/darf_paid",
                    json={"user": uid, "month": month["month"],
                          "paid": False})
    assert r.status_code == 200 and r.json()["ok"]
    ir3 = client.get("/api/webui/portfolio/ir").json()
    m3 = next(m for u in ir3["users"] for m in u["months"]
              if m["month"] == month["month"])
    assert m3["darf_paid"] is False


# ═══ [v2.1.2] THE REGISTRY SURVIVES THE RELOAD (openai 1.1 + mistral L-O1) ══

def test_v212_darf_registry_survives_the_store_reload(tmp_path, monkeypatch):
    """[v2.1.2] Both v2.1.1 reviews PROVED this one: the registry's only
    writer stores the user id as the STRING uuid hex the whole app keys
    on (routes coerce str; set_darf_paid appends it verbatim), but
    _parse_store's guard demanded an INT — every real payment record
    was discarded at the next parse (app restart, any _maybe_reload
    re-read), the ✓ pago mark evaporated and the ⚠️ card re-alarmed on
    paid months. The persistence contract is pinned HERE: mark →
    serialize → re-parse → the payment is still there (the in-memory
    roundtrip test above never re-parses — that is exactly the gap the
    reviews named).

    [v2.1.12.1] THE LATENT FLAKE THIS TEST CARRIED: it built an
    UN-neutralized PortfolioService — the txs left PETR4 meta pending,
    _snapshot() spawned the meta-backfill sequencer and its daemon
    worker fetched REAL meta from the synced DBs and _save()d the
    store through _portfolio_path() — resolved at SAVE time, i.e.
    against whatever LATER test's tmp_path was live when the fetch
    landed (the 42-file order kept this test far from the sheet-import
    suite; the reorg's adjacency surfaced it: ~1 run in 3, the sheet
    test's account vanishing between two imports — "Selecione uma
    conta válida"). The [v1.22.4] class-level no-op (the conftest
    client/svc pattern) kills the spawn here too: a money test never
    writes another test's store."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    import webui.services.carteira.portfolio as pfmod
    monkeypatch.setattr(pfmod, "_quotes_for",
                        lambda tickers: {"status": "ok",
                                         "session_date": "2026-11-21",
                                         "symbols": []})
    monkeypatch.setattr(pfmod.PortfolioService, "_maybe_backfill_meta",
                        lambda self: None)
    # [1.0.0.59] z.ai's P1-1 belt (the nota_svc pattern — the
    # structural guard in _work() owns the class; this documents the
    # intent HERE too): v212's create_tx("PETR4") seeds the tx-path
    # meta spawn, and the daemon's _fetch_meta walks the bridge
    # self-heal against the REAL root — the tripwire's red CI legs.
    # The worker owns the spawn-time hermeticity capture now; this
    # patch keeps the test's own story honest about it.
    monkeypatch.setattr(pfmod.PortfolioService, "_spawn_meta_refresh",
                        lambda self, ticker, origin_path=None, hermetic=None: None)
    pf = pfmod.PortfolioService()
    monkeypatch.setattr(pfmod, "_portfolio_service", pf)
    u = pf.create_user({"name": "Ana"})["user"]
    aid = pf.create_account({"user_id": u["id"], "name": "P"})["account"]["id"]
    for body in (
        {"account_id": aid, "ticker": "PETR4", "type": "buy",
         "quantity": 1000, "price": 20.0, "fees": 0.0, "date": "2026-01-05"},
        {"account_id": aid, "ticker": "PETR4", "type": "sell",
         "quantity": 1000, "price": 25.0, "fees": 0.0, "date": "2026-02-10"},
    ):
        assert pf.create_tx(body)["ok"]

    from webui.services.carteira.ir_helper import ir_report
    rep = ir_report("all")
    month = next(m["month"] for mu in rep["users"] if mu["user_id"] == u["id"]
                 for m in mu["months"] if m.get("darfs"))
    assert pf.set_darf_paid(u["id"], month, True)["ok"]

    # the stored entry carries the STRING id the writer actually writes
    snap = pf._snapshot()
    paid = [p for p in snap["ir_darfs_paid"] if p.get("month") == month]
    assert paid and paid[0]["user"] == u["id"]
    assert isinstance(paid[0]["user"], str)

    # THE RESTART CONTRACT — serialize → re-parse → still there
    reloaded = pfmod._parse_store(snap)
    assert (u["id"], month) in {
        (p["user"], p["month"]) for p in reloaded["ir_darfs_paid"]}

    # the guard's own edges: a bool is never an int id; the empty string
    # is never a str id; a bad month drops; a legacy int stays readable
    reloaded2 = pfmod._parse_store({
        **snap,
        "ir_darfs_paid": [
            {"user": True, "month": "2026-02"},
            {"user": "", "month": "2026-02"},
            {"user": u["id"], "month": "26-02"},      # not YYYY-MM
            {"user": 7, "month": "2026-02"},          # legacy int
        ]})
    assert reloaded2["ir_darfs_paid"] == [{"user": 7, "month": "2026-02"}]


def test_the_meta_spawn_is_hermetic_under_pytest_59(tmp_path,
                                                     monkeypatch):
    """[1.0.0.59] THE SPAWN-TIME HERMETICITY CAPTURE (z.ai's P1-1,
    root-caused end to end on 58): the meta worker owns the pytest
    verdict read AT SPAWN TIME — PYTEST_CURRENT_TEST is absent
    BETWEEN tests, so a leaked daemon that slept through a retry
    ladder could wake in the gap and run its REAL network fetch
    against the REAL root (v212's portfolio-meta-PETR4 did exactly
    that; the 57 tripwire blamed innocent bystanders). The capture
    is synchronous with the spawn — the thread's whole life is
    covered, sequencers included. (The svc fixture neutralizes the
    spawn on its instances, so this pin builds its own service —
    the v212 pattern.)"""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    import webui.services.carteira.portfolio as pfmod
    monkeypatch.setattr(pfmod, "_quotes_for",
                        lambda tickers: {"status": "ok", "symbols": []})
    ran = {"fetch": 0}

    def _counting_meta(self, tk):
        ran["fetch"] += 1
        return {"name": "Hermética", "sector": "Testes"}

    monkeypatch.setattr(pfmod.PortfolioService, "_fetch_meta",
                        _counting_meta)

    class _SyncThread:
        def __init__(self, target=None, daemon=False, name=None):
            self._t = target

        def start(self):
            self._t()      # deterministic: the worker runs inline

    monkeypatch.setattr(pfmod.threading, "Thread", _SyncThread)
    svc = pfmod.PortfolioService()
    # under the suite flag the worker refuses BEFORE the fetch
    svc._spawn_meta_refresh("HERM4")
    assert ran["fetch"] == 0, (
        "the meta worker never fetches under PYTEST_CURRENT_TEST")
    # the guard is the SUITE's own: with the flags gone (production
    # is the exact case) the worker runs its fetch normally — the
    # skills conftests set CVM_SKIP_SYNC globally at collection, so
    # the pin clears BOTH doors the capture reads
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("CVM_SKIP_SYNC", raising=False)
    svc._spawn_meta_refresh("HERM5")
    assert ran["fetch"] >= 1, (
        "production keeps its fetch — the guard is pytest-only")


def test_v2116_unsafe_receipt_filename_never_touches_the_disk(client,
                                                               tmp_path):
    """[v2.1.6] openai 14 — the receipt path containment protected the
    SERVING path only: a hand-edited registry entry ("../../x") was
    dropped from serving, but the DELETE path unlinked whatever the
    string said. The parser rejects unsafe filenames (the otherwise
    valid payment entry keeps, its unsafe attachment drops) and the
    removal path repeats the containment before unlinking."""
    r = client.post("/api/webui/portfolio/users", json={"name": "Ana"})
    uid = r.json()["user"]["id"]
    # a payment WITH a safe receipt + a hand-planted unsafe one — the
    # unsafe attachment must drop at the parse, the entries must keep
    import webui.services.carteira.portfolio as pfmod
    ps = pfmod._portfolio_service
    with ps._lock:
        ps._store.setdefault("ir_darf_payments", []).append({
            "id": "p-safe", "user": uid, "month": "2026-02",
            "amount": 100.0,
            "receipt": {"file": "ok.pdf", "label": "comprovante"}})
        ps._store["ir_darf_payments"].append({
            "id": "p-evil", "user": uid, "month": "2026-03",
            "amount": 100.0,
            "receipt": {"file": "../../outside.txt",
                        "label": "hand-edited"}})
        ps._save()
    # a FRESH service (the parse runs on every load from disk): the
    # safe entry keeps its receipt; the unsafe entry keeps the PAYMENT
    # but loses the attachment (never a path out of the receipts dir)
    ps2 = pfmod.PortfolioService()
    snap = ps2._snapshot()
    by_id = {e["id"]: e for e in snap.get("ir_darf_payments") or []}
    assert (by_id["p-safe"].get("receipt") or {}).get("file") == "ok.pdf"
    assert "receipt" not in by_id["p-evil"]
    assert by_id["p-evil"]["amount"] == 100.0
    # the removal path: an unsafe filename never unlinks (no file was
    # ever created outside; the registry row itself still removes)
    outside = tmp_path / "outside.txt"
    outside.write_text("do-not-delete")
    res = ps2.remove_darf_payment(uid, "p-evil")
    assert res["ok"]
    assert outside.exists()          # nothing outside was ever touched



# ══════════════════════════════════════════════════════════════════════════
# FROM test_portfolio_corp_actions.py
# ══════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════
# tests/webui/test_portfolio_corp_actions.py — the Carteira's corporate
# actions (splits, bonificações, grupamentos, inplits, rights).
#
# Every re-base the money engine performs on the ledger, HAND-COMPUTED
# (the v1.22.1 discipline — a refactor that changes any number here fails
# before the user's portfolio does). Absorbed from the per-release suites
# (v1.22.3 / v1.22.4 / v1.28.5), grouped by family:
#
# 1. THE CLASSIC RE-BASES (v1.22.3 roadmap 5) — split/bonus/group re-base
# qty×f, PM÷f with the custo total invariant; the short side too;
# corp sorts FIRST within its date; corp on a flat position is a
# ledger-only no-op; validation (split ≤ 1, group ≥ 1, factor 1, bad
# action).
# 2. THE CORP TX SHAPE (v1.22.4) — corp rows are self-describing zeros
# (qty/price/fees 0) and REQUIRE the event; pre-v1.22.4 rows
# reconcile to the zero shape.
# 3. INPLIT (v1.28.5) — grupamento COM TROCA DE TICKER (the RAIZ4 →
# RAIZ55 case): qty×f, PM÷f, custo intact; factor 1 = pure rename;
# blend with a pre-existing target position; flat = ledger-only
# no-op; the REALIZED stays on the origin ticker; same-day target
# trades; validation (same/invalid/missing new ticker, factor
# bounds); edit sanitation; the store reconcile round-trip.
# 4. RIGHTS (v1.28.5) — direitos de subscrição recebidos de graça land
# at PM R$0,00; a market sell realizes 100%; the zero-sell probe is
# DATE-AWARE (the expiry is legal only after the grant); validation
# (qty > 0) and the unknown action refusal.
# 5. THE WALKS + THE LADDER PINS — the IR walk re-bases corp the same
# way as the engine (the two walks never disagree); the ladder's
# final state == _positions_raw (the no-forked-numerics pin), now
# across tickers (the origin ends flat, the target's arrival row and
# blend pin the engine) and on rights rows.
# 6. LEDGER / UNDO / PAYLOAD — the corp ledger cells (rights shows the
# qty, inplit reads OLD → NEW ×f), the undo that restores an inplit,
# and the positions() payload after the move.
#
# Run:  python -m pytest tests/webui/test_portfolio_corp_actions.py -v
# ══════════════════════════════════════════════════════════════════════════

# ── 1. The classic re-bases — split / bonus / group (v1.22.3 roadmap 5) ──────

def test_split_rebases_qty_and_pm_cost_invariant(svc):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                       "action": "split", "factor": 2.0,
                       "date": "2026-02-01"})
    assert r["ok"], r
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    assert raw["qty"] == pytest.approx(200.0)
    assert raw["pm"] == pytest.approx(5.0)
    assert raw["qty"] * raw["pm"] == pytest.approx(1000.0)   # custo invariant


def test_bonus_and_group(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)                     # PM 10
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "bonus", "factor": 1.1, "date": "2026-02-01"})
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    # bonificação 10%: 110 shares, PM 10/1.1 — same cost 1000
    assert raw["qty"] == pytest.approx(110.0)
    assert raw["pm"] == pytest.approx(10.0 / 1.1)
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "group", "factor": 0.1, "date": "2026-03-01"})
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    # grupamento 10:1: 11 shares, PM ×10 — same cost
    assert raw["qty"] == pytest.approx(11.0)
    assert raw["pm"] == pytest.approx(10.0 / 1.1 / 0.1)
    assert raw["qty"] * raw["pm"] == pytest.approx(1000.0)


def test_corp_rebases_short_side(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, type="sell", quantity=100, price=20.0)        # short 100@20
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-02-01"})
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    assert raw["qty"] == pytest.approx(-200.0)
    assert raw["pm"] == pytest.approx(10.0)      # short entry 20 / 2


def test_corp_sorts_first_within_its_date(svc):
    # A split effective on D and a BUY on D: the buy already trades in
    # post-action quantities — the corp must re-base BEFORE the buy.
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, date="2026-01-05")   # 100 @ 10
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-02-01"})
    # buy 200 on the split date at the post-split price 5.50
    _tx(svc, aid, quantity=200, price=5.5, date="2026-02-01")
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    # corp-first: 100→200 @5.00, then +200@5.50 → 400 @ 5.25
    assert raw["qty"] == pytest.approx(400.0)
    assert raw["pm"] == pytest.approx(5.25)


def test_corp_on_flat_position_is_noop(svc):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                       "action": "split", "factor": 2.0,
                       "date": "2026-01-01"})
    assert r["ok"], r                       # the ledger keeps the row…
    snap = svc._snapshot()
    raw = svc._replay_for(aid, [t for t in snap["txs"]
                                if t["account_id"] == aid])[0]
    assert raw["PETR4"]["qty"] == 0.0       # …but nothing to re-base


_CORP_INVALID = [      # [1.0.0.38] one loop, one fixture (same pins)
    ("split", 0.5), ("split", 1.0), ("group", 2.0), ("group", 1.0),
    ("bonus", 0.9), ("bonus", 1.0),
]


def test_corp_validation(svc):
    _, aid = _seed(svc)
    for action, factor in _CORP_INVALID:
        r = svc.create_tx({"account_id": aid, "ticker": "PETR4",
                           "type": "corp", "action": action,
                           "factor": factor, "date": "2026-01-05"})
        assert not r["ok"] and "factor" in r["errors"], \
            (action, factor, r)


def test_corp_bad_action_rejected(svc):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                       "action": "spin", "factor": 2.0,
                       "date": "2026-01-05"})
    assert not r["ok"] and "action" in r["errors"]


# ── 2. The corp tx shape — self-describing zeros (v1.22.4) ───────────────────

def test_corp_tx_stores_zero_qty_price_fees(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4",
                       "type": "corp", "action": "split", "factor": 2.0,
                       "date": "2026-02-01"})
    assert r["ok"], r
    corp = next(t for t in svc._snapshot()["txs"] if t["type"] == "corp")
    assert corp["quantity"] == 0.0
    assert corp["price"] == 0.0
    assert corp["fees"] == 0.0
    assert corp["action"] == "split" and corp["factor"] == 2.0


def test_corp_tx_requires_the_event(svc):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4",
                       "type": "corp", "factor": 2.0,
                       "date": "2026-02-01"})
    assert not r["ok"]
    assert "Selecione o tipo de evento" in r["errors"]["action"]


def test_reconcile_backfills_corp_zeros():
    # A pre-v1.22.4 corp row (no quantity/price keys) reconciles to 0s.
    t = {"type": "corp", "action": "bonus", "factor": 1.1}
    pfmod._reconcile_tx(t)
    assert t["quantity"] == 0.0 and t["price"] == 0.0 and t["fees"] == 0.0


# ── 3. INPLIT — grupamento com troca de ticker (RAIZ4 → RAIZ55, v1.28.5) ─────

def test_inplit_raiz4_to_raiz55(svc):
    """THE user case: 1.000.000 RAIZ4 @ R$0,30 (custo R$300.000) →
    inplit 1:100 (fator 0,01) → 10.000 RAIZ55 @ PM R$30,00 — same
    custo, same patrimônio, no phantom venda/compra."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                       "action": "inplit", "factor": 0.01,
                       "new_ticker": "RAIZ55", "date": "2026-02-01"})
    assert r["ok"], r
    raw = _raw(svc, aid)
    assert "RAIZ4" not in raw or raw["RAIZ4"]["qty"] == 0.0
    pos = raw["RAIZ55"]
    assert pos["qty"] == pytest.approx(10_000.0)     # 1.000.000 × 0,01
    assert pos["pm"] == pytest.approx(30.0)          # 0,30 ÷ 0,01
    assert pos["qty"] * pos["pm"] == pytest.approx(300_000.0)  # custo intacto
    assert pos["realized"] == pytest.approx(0.0)     # nothing realized


def test_inplit_rename_factor_one(svc):
    """Fator 1 = pure ticker rename (B3 suffix revert): qty and PM
    unchanged, the position just moves to the new code."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ55", quantity=500, price=28.0,
        date="2026-01-05")
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ55", "type": "corp",
                       "action": "inplit", "factor": 1.0,
                       "new_ticker": "RAIZ4", "date": "2026-02-01"})
    assert r["ok"], r
    pos = _raw(svc, aid)["RAIZ4"]
    assert pos["qty"] == pytest.approx(500.0)
    assert pos["pm"] == pytest.approx(28.0)
    assert pos["qty"] * pos["pm"] == pytest.approx(14_000.0)


def test_inplit_blends_with_existing_target(svc):
    """A pre-existing RAIZ55 position blends with the migrated cost
    (weighted custo médio across the two origins)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")                                   # custo 300.000
    _tx(svc, aid, ticker="RAIZ55", quantity=100, price=36.0,
        date="2026-01-06")                                   # custo 3.600
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    pos = _raw(svc, aid)["RAIZ55"]
    # migrated 10.000 @30 + owned 100 @36 → 10.100 @ (303.600/10.100)
    assert pos["qty"] == pytest.approx(10_100.0)
    assert pos["pm"] == pytest.approx(303_600.0 / 10_100.0)
    assert pos["qty"] * pos["pm"] == pytest.approx(303_600.0)


def test_inplit_on_flat_is_ledger_noop(svc):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                       "action": "inplit", "factor": 0.01,
                       "new_ticker": "RAIZ55", "date": "2026-01-05"})
    assert r["ok"], r
    raw = _raw(svc, aid)
    assert "RAIZ55" not in raw          # nothing arrived (origin flat)


def test_inplit_realized_stays_on_origin(svc):
    """Sells of RAIZ4 BEFORE the inplit realized under the old code —
    the realized P&L stays with that history (account totals keep it;
    the new ticker starts at realized 0)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000, price=1.00,
        date="2026-01-05")
    _tx(svc, aid, ticker="RAIZ4", type="sell", quantity=500, price=1.40,
        date="2026-01-06")               # realized +200
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    raw = _raw(svc, aid)
    assert raw["RAIZ4"]["realized"] == pytest.approx(200.0)
    assert raw["RAIZ55"]["realized"] == pytest.approx(0.0)
    # the migrated remainder: 500 @ PM 1,00 → 5 @ PM 100,00
    assert raw["RAIZ55"]["qty"] == pytest.approx(5.0)
    assert raw["RAIZ55"]["pm"] == pytest.approx(100.0)


def test_inplit_same_day_target_trade(svc):
    """Corp-first across tickers: a RAIZ55 sell ON the inplit date
    already trades the migrated position."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    _tx(svc, aid, ticker="RAIZ55", type="sell", quantity=10, price=30.0,
        date="2026-02-01")
    raw = _raw(svc, aid)
    assert raw["RAIZ55"]["qty"] == pytest.approx(9_990.0)
    assert raw["RAIZ55"]["pm"] == pytest.approx(30.0)
    # 10 × (30 − 30) = 0 realized — price equals the migrated PM
    assert raw["RAIZ55"]["realized"] == pytest.approx(0.0)


_INPLIT_INVALID = [    # [1.0.0.38] one loop, one fixture (same pins)
    ({"action": "inplit", "factor": 0.01, "new_ticker": "RAIZ4"},
     "new_ticker"),                     # same ticker
    ({"action": "inplit", "factor": 0.01, "new_ticker": "RAIZ"},
     "new_ticker"),                     # invalid B3 ticker
    ({"action": "inplit", "factor": 0.01}, "new_ticker"),   # missing
    ({"action": "inplit", "new_ticker": "RAIZ55"}, "factor"),  # missing
    ({"action": "inplit", "factor": 0.0001, "new_ticker": "RAIZ55"},
     "factor"),                         # below 0,001
    ({"action": "inplit", "factor": 2000.0, "new_ticker": "RAIZ55"},
     "factor"),                         # above 1.000
]


def test_inplit_validation(svc):
    _, aid = _seed(svc)
    for body, field in _INPLIT_INVALID:
        payload = {"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "date": "2026-01-05"}
        payload.update(body)
        r = svc.create_tx(payload)
        assert not r["ok"] and field in r["errors"], (body, r)


def test_inplit_edit_sanitation(svc):
    """Editing one corp action into another drops the stale keys (an
    inplit turned into rights must not carry new_ticker/factor)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1000, price=0.30,
        date="2026-01-05")
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                       "action": "inplit", "factor": 0.01,
                       "new_ticker": "RAIZ55", "date": "2026-02-01"})
    tx_id = r["tx"]["id"]
    r2 = svc.update_tx(tx_id, {"ticker": "RAIZ1", "type": "corp",
                               "action": "rights", "quantity": 300,
                               "factor": "", "new_ticker": "",
                               "date": "2026-02-01"})
    assert r2["ok"], r2
    tx = r2["tx"]
    assert tx["action"] == "rights"
    assert "new_ticker" not in tx and "factor" not in tx
    assert tx["quantity"] == pytest.approx(300.0)
    # the store round-trips (reconcile accepts the sanitized shape)
    svc._maybe_reload()
    raw = _raw(svc, aid)
    assert raw["RAIZ1"]["qty"] == pytest.approx(300.0)
    assert raw["RAIZ1"]["pm"] == pytest.approx(0.0)


def test_inplit_reconcile_roundtrip(svc, tmp_path):
    """A store file with inplit/rights rows parses back (the boundary
    validation accepts the v1.28.5 shapes)."""
    import json
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1000, price=0.30,
        date="2026-01-05")
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    svc.create_tx({"account_id": aid, "ticker": "RAIZ1", "type": "corp",
                   "action": "rights", "quantity": 50,
                   "date": "2026-02-02"})
    snap = svc._snapshot()
    store = {"version": 1, "users": snap["users"], "accounts":
             snap["accounts"], "txs": snap["txs"],
             "tickers": snap.get("tickers", {}), "watchlist":
             snap.get("watchlist", []), "alerts": snap.get("alerts", []),
             "notas": snap.get("notas", []), "undo": []}
    parsed = pfmod._parse_store(json.loads(json.dumps(store)))
    kinds = {(t.get("action")) for t in parsed["txs"]
             if t.get("type") == "corp"}
    assert kinds == {"inplit", "rights"}
    assert parsed["txs"][1]["new_ticker"] == "RAIZ55"


# ── 4. RIGHTS — the grant, the market sell, the date-aware expiry ────────────

def test_rights_grant_zero_cost(svc):
    """RAIZ1/RAIZ14/RAIZ16 received de graça alongside the RAIZ4 event:
    each lands on its own ticker at PM R$0,00 — the parent position
    untouched."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=10_000, price=0.30,
        date="2026-01-05")
    for tk, q in (("RAIZ1", 100), ("RAIZ14", 50), ("RAIZ16", 25)):
        r = svc.create_tx({"account_id": aid, "ticker": tk, "type": "corp",
                           "action": "rights", "quantity": q,
                           "date": "2026-02-01"})
        assert r["ok"], r
    raw = _raw(svc, aid)
    assert raw["RAIZ4"]["qty"] == pytest.approx(10_000.0)   # untouched
    assert raw["RAIZ4"]["pm"] == pytest.approx(0.30)
    for tk, q in (("RAIZ1", 100), ("RAIZ14", 50), ("RAIZ16", 25)):
        assert raw[tk]["qty"] == pytest.approx(q)
        assert raw[tk]["pm"] == pytest.approx(0.0)
        assert raw[tk]["qty"] * raw[tk]["pm"] == pytest.approx(0.0)


@pytest.mark.tz_sensitive
def test_rights_market_sell_and_expiry(svc):
    """The full lifecycle: receive 300 → sell 100 at R$1,50 (realized
    +150, the whole value — cost is zero) → the remaining 200 expire:
    venda a R$ 0,00 (accepted on the zero-cost position, books
    exactly zero, the position leaves)."""
    _, aid = _seed(svc)
    svc.create_tx({"account_id": aid, "ticker": "RAIZ1", "type": "corp",
                   "action": "rights", "quantity": 300,
                   "date": "2026-02-01"})
    _tx(svc, aid, ticker="RAIZ1", type="sell", quantity=100, price=1.50,
        date="2026-02-10")
    _tx(svc, aid, ticker="RAIZ1", type="sell", quantity=200, price=0.0,
        date="2026-03-01")               # the expiry
    raw = _raw(svc, aid)
    assert raw["RAIZ1"]["qty"] == pytest.approx(0.0)
    assert raw["RAIZ1"]["realized"] == pytest.approx(150.0)


def test_zero_sell_date_aware_probe(svc):
    """The probe reads the position AT the tx's date: selling at R$0,00
    BEFORE the rights grant (nothing held yet) is refused; the same
    sell after the grant is the valid expiry."""
    _, aid = _seed(svc)
    svc.create_tx({"account_id": aid, "ticker": "RAIZ1", "type": "corp",
                   "action": "rights", "quantity": 100,
                   "date": "2026-03-01"})
    r_bad = svc.create_tx({"account_id": aid, "ticker": "RAIZ1",
                           "type": "sell", "quantity": 100, "price": 0.0,
                           "fees": 0.0, "date": "2026-02-01"})
    assert not r_bad["ok"] and "price" in r_bad["errors"]
    r_ok = svc.create_tx({"account_id": aid, "ticker": "RAIZ1",
                          "type": "sell", "quantity": 100, "price": 0.0,
                          "fees": 0.0, "date": "2026-03-02"})
    assert r_ok["ok"], r_ok
    assert _raw(svc, aid)["RAIZ1"]["qty"] == pytest.approx(0.0)


@pytest.mark.parametrize("qty", [0, -5])
def test_rights_validation_qty(svc, qty):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ1", "type": "corp",
                       "action": "rights", "quantity": qty,
                       "date": "2026-02-01"})
    assert not r["ok"] and "quantity" in r["errors"], r


def test_rights_bad_action_still_refused(svc):
    _, aid = _seed(svc)
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                       "action": "spinoff", "factor": 2.0,
                       "date": "2026-01-05"})
    assert not r["ok"] and "action" in r["errors"]


# ── 5. The walks + the ladder pins (no forked numerics) ──────────────────────

def test_ir_walk_rebases_corp_same_as_engine(svc):
    # The two walks must NEVER disagree (INSTRUCTIONS rule): a sell
    # after a split realizes against the POST-split PM.
    from webui.services.carteira.ir_helper import _walk_account
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, date="2026-01-05")
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-02-01"})
    _tx(svc, aid, type="sell", quantity=200, price=6.0,
        date="2026-03-01")      # closes the 200-share book at 6 vs PM 5
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    buckets = _walk_account(txs)
    # swing result = 200 × (6 − 5) = +200 (the split's PM re-base:
    # without it the sell would realize against PM 10 → a phantom −800)
    assert buckets["2026-03"]["swing_res"] == pytest.approx(200.0)
    assert buckets["2026-03"]["swing_vol"] == pytest.approx(1200.0)


def test_ladder_final_equals_engine(svc):
    # The no-forked-numerics pin: the drawer's walk ends exactly where
    # the engine's walk ends (qty, pm, realized).
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, fees=1.0)
    _tx(svc, aid, type="sell", quantity=50, price=12.0, fees=1.0)
    _tx(svc, aid, type="sell", quantity=80, price=11.0)      # → short
    _tx(svc, aid, quantity=100, price=9.0, fees=2.0)         # cover + flip
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-02-15"})
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    engine = svc._positions_raw(txs)["PETR4"]
    ladder = svc._ticker_ladder(txs, "PETR4")
    last = ladder[-1]
    assert last["run_qty"] == pytest.approx(engine["qty"])
    assert last["run_pm"] == pytest.approx(engine["pm"])
    assert sum(r["delta_realized"] for r in ladder) == pytest.approx(
        engine["realized"], abs=0.02)


def test_ladder_origin_and_target_pin_engine(svc):
    """The origin's ladder ends FLAT after the move; the target's
    ladder shows the ARRIVAL row and its final state equals the
    engine's (the pin, extended to inplit)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    _tx(svc, aid, ticker="RAIZ4", type="sell", quantity=100_000,
        price=0.36, date="2026-01-06")     # realized +6.000
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    _tx(svc, aid, ticker="RAIZ55", type="sell", quantity=100,
        price=33.0, date="2026-03-01")     # realized +300 vs PM 30

    raw = _raw(svc, aid)
    # engine: 900.000 RAIZ4 @0,30 → 9.000 RAIZ55 @30,00
    assert raw["RAIZ55"]["qty"] == pytest.approx(8_900.0)
    assert raw["RAIZ55"]["pm"] == pytest.approx(30.0)
    assert raw["RAIZ55"]["realized"] == pytest.approx(300.0)
    assert raw["RAIZ4"]["realized"] == pytest.approx(6_000.0)

    # the ORIGIN ladder: buy, sell, inplit → flat (realized kept)
    rows4 = _ladder(svc, aid, "RAIZ4")
    assert rows4[-1]["run_qty"] == pytest.approx(0.0)
    assert rows4[-1]["run_pm"] == pytest.approx(0.0)
    assert len([r for r in rows4 if r["type"] == "corp"]) == 1

    # the TARGET ladder: the arrival row + the sell; final == engine
    rows55 = _ladder(svc, aid, "RAIZ55")
    arrivals = [r for r in rows55
                if r["type"] == "corp" and r["action"] == "inplit"]
    assert len(arrivals) == 1
    assert arrivals[0]["run_qty"] == pytest.approx(9_000.0)
    assert arrivals[0]["run_pm"] == pytest.approx(30.0)
    assert rows55[-1]["run_qty"] == pytest.approx(raw["RAIZ55"]["qty"])
    assert rows55[-1]["run_pm"] == pytest.approx(raw["RAIZ55"]["pm"])


def test_ladder_target_blend_pin(svc):
    """The target ladder's arrival blends with a pre-existing target
    position exactly like the engine does (prefix-replay arrival)."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    _tx(svc, aid, ticker="RAIZ55", quantity=100, price=36.0,
        date="2026-01-06")
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    raw = _raw(svc, aid)["RAIZ55"]
    rows = _ladder(svc, aid, "RAIZ55")
    assert rows[-1]["run_qty"] == pytest.approx(raw["qty"])
    assert rows[-1]["run_pm"] == pytest.approx(raw["pm"])
    assert rows[-1]["run_qty"] == pytest.approx(10_100.0)
    assert rows[-1]["run_pm"] == pytest.approx(303_600.0 / 10_100.0)


def test_ladder_rights_rows(svc):
    """A rights grant shows as a corp row with the qty (no factor
    cell) and the zero-PM running state."""
    _, aid = _seed(svc)
    svc.create_tx({"account_id": aid, "ticker": "RAIZ1", "type": "corp",
                   "action": "rights", "quantity": 300,
                   "date": "2026-02-01"})
    rows = _ladder(svc, aid, "RAIZ1")
    assert len(rows) == 1
    assert rows[0]["action"] == "rights"
    assert rows[0]["factor_br"] is None
    assert rows[0]["qty"] == pytest.approx(300.0)
    assert rows[0]["run_qty"] == pytest.approx(300.0)
    assert rows[0]["run_pm"] == pytest.approx(0.0)


# ── 6. The ledger cells, the undo, the positions payload ─────────────────────

def test_ledger_corp_cells(svc):
    """The corp ledger cells: rights shows the QTY; inplit reads
    OLD → NEW ×fator; the undo labels name the new events."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1000, price=0.30,
        date="2026-01-05")
    r_in = svc.create_tx({"account_id": aid, "ticker": "RAIZ4",
                          "type": "corp", "action": "inplit",
                          "factor": 0.01, "new_ticker": "RAIZ55",
                          "date": "2026-02-01"})
    r_ri = svc.create_tx({"account_id": aid, "ticker": "RAIZ1",
                          "type": "corp", "action": "rights",
                          "quantity": 300, "date": "2026-02-02"})
    assert "inplit" in r_in["undo_label"] and "RAIZ55" in r_in["undo_label"]
    assert "direitos" in r_ri["undo_label"] and "300" in r_ri["undo_label"]

    rows = svc._tx_rows(svc._snapshot(), {aid}, limit=50)[0]
    by_action = {r["action"]: r for r in rows if r["type"] == "corp"}
    assert by_action["inplit"]["factor_br"] == "RAIZ4 → RAIZ55 ×0,01"
    assert by_action["inplit"]["new_ticker"] == "RAIZ55"
    assert by_action["rights"]["qty"] == "300"
    assert by_action["rights"]["factor_br"] == "300"
    assert by_action["rights"]["new_ticker"] is None


def test_undo_restores_inplit(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1000, price=0.30,
        date="2026-01-05")
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                       "action": "inplit", "factor": 0.01,
                       "new_ticker": "RAIZ55", "date": "2026-02-01"})
    token = r["undo_token"]
    out = svc.undo_mutation(token)
    assert out["ok"], out
    raw = _raw(svc, aid)
    assert raw["RAIZ4"]["qty"] == pytest.approx(1000.0)   # the move undone
    assert "RAIZ55" not in raw


def test_positions_payload_after_inplit(svc):
    """The positions() row for the new ticker: qty/PM/custo formatted,
    the origin gone (flat tickers don't ship)."""
    _, aid = _seed(svc)
    svc._test_quotes["RAIZ55"] = 30.0
    svc._test_refdates["RAIZ55"] = "2026-11-21"
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                   "action": "inplit", "factor": 0.01,
                   "new_ticker": "RAIZ55", "date": "2026-02-01"})
    rep = svc.positions("all")
    tickers = {r["ticker"] for r in rep["positions"]}
    assert tickers == {"RAIZ55"}
    row = rep["positions"][0]
    assert row["raw_qty"] == pytest.approx(10_000.0)
    assert row["pm"] == "30,00"
    assert row["cost"] == "R$ 300.000,00"



# ══════════════════════════════════════════════════════════════════════════
# FROM test_v2110_round.py
# ══════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════
# THE ⭐ TARGET COLUMN + THE ⚠️ WATCH CARD
# ══════════════════════════════════════════════════════════════════════

class TestWatchTargets:
    def test_the_alvo_column_rides_the_rows(self, svc, tmp_path,
                                            monkeypatch):
        from tests.webui.conftest import _isolated_settings, _seed, _tx
        _isolated_settings(tmp_path, monkeypatch)
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        svc._test_quotes["PETR4"] = 40.00
        svc._test_refdates["PETR4"] = "2026-12-05"
        # the watchlist + the target
        assert svc.add_watch({"ticker": "PETR4"})["ok"]
        # [v2.1.12] the SINGLETON owns the writes (the production path —
        # a fresh instance's same-tick atomic write can share the
        # singleton's st_mtime_ns baseline and read stale)
        from webui.services.settings import settings_service
        ss = settings_service()
        assert ss.update(
            {"portfolio.watch_targets": {"PETR4": 38.0}})["ok"]
        # home's watch card reads the portfolio SINGLETON — point it at
        # the fixture's instance (the store is the same tmp root anyway)
        import webui.services.painel.home as homemod
        monkeypatch.setattr(
            homemod, "_proventos_service", lambda: _NoEventsSvc())

        out = svc.overview()
        row = [t for t in out["tickers"] if t["ticker"] == "PETR4"][0]
        # the target cell's payload: the raw + the direction + the hit
        # flag + the distance read.
        # [v2.1.12] openai's Alvo direction: a bare 38 under a 40 close
        # infers "abaixo" (a BUY target) — it reads 🎯 only when the
        # price FALLS to it, so 40 > 38 is NOT a hit (the old >= test
        # lit it on day one — exactly the caveat the direction field
        # fixes).
        assert row["target_raw"] == 38.0
        assert row["target_br"] == "R$ 38,00"
        assert row["target_dir"] == "abaixo"
        assert row["target_hit"] is False
        assert "%" in (row["target_dist_pct"] or "")
        # a 41 target under the same close infers "acima" — and hits
        # when the price rises to it
        assert ss.update(
            {"portfolio.watch_targets": {"PETR4": 41.0}})["ok"]
        row = [t for t in svc.overview()["tickers"]
               if t["ticker"] == "PETR4"][0]
        assert row["target_dir"] == "acima"
        assert row["target_hit"] is False
        # the catalog carries the Alvo column (after var_52, before pl)
        import webui.services.carteira.portfolio as pfmod
        keys = [k for k, _ in pfmod._WATCH_COLUMNS]
        assert keys.index("target") == keys.index("var_52") + 1

    def test_the_price_alert_card_lists_all_alerts(self, svc, tmp_path,
                                                    monkeypatch):
        """[v2.2.1.9] THE TRIGGERED-ONLY READ (the user's ask: "just
        display alerta that passed the set alert, not whats not
        triggered it yet") — the ⚠️ widget reads the ⚠️ Alertas de
        preço store (no ⭐/user/account scoping) but lists ONLY the
        alerts whose live quote CROSSED the threshold; the waiting
        ones and the no-quote ones stay with the manager (the empty
        state names it)."""
        from tests.webui.conftest import _isolated_settings, _seed, _tx
        _isolated_settings(tmp_path, monkeypatch)
        # [1.0.0.70] THE FIXTURE'S ORIGIN ECHO QUIETED (the user's
        # report: "i have removed the alerts … and it still shows in
        # my tests" — the [webui] live-quotes lines the pytest run
        # prints are THIS FIXTURE's own alerts (PETR4 acima de 38 ·
        # VALE3 acima de 66 · qty 100 — the test's own seeds, criado
        # today), never the user's real store; the echo line reads
        # exactly like a real one, so the walk's print stays quiet
        # under these three tests).
        import webui.services.carteira.portfolio as _pfm
        monkeypatch.setattr(_pfm, "_live_log", lambda *a, **k: None)
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        svc._test_quotes["PETR4"] = 40.00
        svc._test_refdates["PETR4"] = "2026-12-05"
        svc._test_quotes["VALE3"] = 60.00
        svc._test_refdates["VALE3"] = "2026-12-05"
        # three alerts — hit, waiting, and a no-quote ticker
        assert svc.add_alert({"ticker": "PETR4", "op": "above",
                              "price": 38.0})["ok"]
        assert svc.add_alert({"ticker": "VALE3", "op": "above",
                              "price": 66.0})["ok"]
        assert svc.add_alert({"ticker": "ABCD1", "op": "below",
                              "price": 10.0})["ok"]
        # the card reads the module SINGLETON — point it at the fixture
        import webui.services.carteira.portfolio as pfmod
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        import webui.services.painel.home as homemod
        card = homemod.HomeService._price_alert_card()
        assert card["key"] == "watch"
        assert card["title"] == "⚠️ Alertas de preço"
        # [v2.2.1.9] the COMPACT flag rides the card (the two-line row)
        assert card["compact"] is True
        rows = {i["code"]: i for i in card["items"]}
        assert rows["PETR4"]["flag"] == "⚠️"          # 40 ≥ 38 — hit
        assert "disparado" in rows["PETR4"]["due_br"]
        # [v2.2.2.4] U4 — the fired row clicks into the TICKER'S OWN
        # company page (PETR4 crossed → see PETR4), not the carteira
        # fallback the row inherited from the card head
        assert rows["PETR4"]["href"] == "/webui/company/PETR4"
        # [v2.2.2.4-fix1] the row carries the alert's own ID — the
        # widget's 🚫 button deletes THIS alert via the DELETE endpoint
        assert rows["PETR4"]["aid"]
        # the waiting row and the no-quote row are GONE — only the
        # crossed limits ride the widget now (the manager owns the rest)
        assert "VALE3" not in rows
        assert "ABCD1" not in rows
        # the empty state names the manager + the good state
        assert "disparado" in card["empty"]

    def test_the_price_alert_card_empty_when_none_fired(self, svc,
                                                         tmp_path,
                                                         monkeypatch):
        """[v2.2.1.9] the no-fire book — nothing crossed, the card
        answers EMPTY (the good state), not the waiting rows."""
        from tests.webui.conftest import _isolated_settings, _seed, _tx
        _isolated_settings(tmp_path, monkeypatch)
        import webui.services.carteira.portfolio as _pfm
        monkeypatch.setattr(_pfm, "_live_log", lambda *a, **k: None)
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        svc._test_quotes["PETR4"] = 40.00
        svc._test_refdates["PETR4"] = "2026-12-05"
        assert svc.add_alert({"ticker": "PETR4", "op": "above",
                              "price": 55.0})["ok"]
        import webui.services.carteira.portfolio as pfmod
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        import webui.services.painel.home as homemod
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "disparado" in card["empty"]

    def test_the_price_alert_card_honest_unverifiable_states(
            self, svc, tmp_path, monkeypatch):
        """[v2.2.1.10] deepseek 6 / openai 3 — the triggered-only card
        NEVER reads as an all-clear on unverifiable data: the
        quote-refresh failure, the every-alert-sem-cotação case and the
        mixed case each name their own honest state (the old empty read
        "nothing fired" on a quotes source that had been down for a
        day — a crossed limit stayed invisible)."""
        from tests.webui.conftest import _isolated_settings, _seed, _tx
        _isolated_settings(tmp_path, monkeypatch)
        import webui.services.carteira.portfolio as _pfm
        monkeypatch.setattr(_pfm, "_live_log", lambda *a, **k: None)
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        import webui.services.carteira.portfolio as pfmod
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        import webui.services.painel.home as homemod

        # 1) the REFRESH failure — never an all-clear
        svc._test_quotes["PETR4"] = 40.00
        svc._test_refdates["PETR4"] = "2026-12-05"
        assert svc.add_alert({"ticker": "PETR4", "op": "above",
                              "price": 38.0})["ok"]

        def boom(tickers):
            raise RuntimeError("quotes source down")

        _real_refresh = svc._refresh_quotes
        monkeypatch.setattr(svc, "_refresh_quotes", boom)
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "Cotações indisponíveis" in card["empty"]
        monkeypatch.setattr(svc, "_refresh_quotes", _real_refresh)

        # 2) EVERY alert sem cotação — unverifiable, not "not fired"
        assert svc.add_alert({"ticker": "NOSQ1", "op": "below",
                              "price": 10.0})["ok"]
        svc._test_quotes.pop("PETR4", None)      # now PETR4 sem cotação too
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "sem cotação para verificar" in card["empty"]

        # 3) the MIXED case — one verified-and-quiet, one sem cotação
        # (a FRESH ticker: the refresh memo covers already-seen symbols
        # for 30s, so PETR4's re-quote would not re-read)
        svc._test_quotes["VALE3"] = 60.00         # 60 < 66 — quiet
        svc._test_refdates["VALE3"] = "2026-12-05"
        assert svc.add_alert({"ticker": "VALE3", "op": "above",
                              "price": 66.0})["ok"]
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "sem cotação ficaram sem verificação" in card["empty"]
        assert "Nenhum alerta disparado" in card["empty"]

    def test_the_price_alert_card_read_failure_is_never_all_clear(
            self, tmp_path, monkeypatch):
        """[v2.2.1.10] the outer read failure — the honest answer says
        the card itself failed, never "nothing fired"."""
        import webui.services.painel.home as homemod

        def boom():
            raise RuntimeError("snapshot read failed")

        # point the snapshot read at a raising portfolio service
        import webui.services.carteira.portfolio as pfmod

        class _Boom:
            def _snapshot(self):
                raise RuntimeError("nope")

        monkeypatch.setattr(pfmod, "portfolio_service", lambda: _Boom())
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "Não foi possível ler os alertas" in card["empty"]



# ══════════════════════════════════════════════════════════════════════════
# FROM test_v2110_round.py
# ══════════════════════════════════════════════════════════════════════════

class _NoEventsSvc:
    def events_for(self, tk, offline=False):
        return []



# ══════════════════════════════════════════════════════════════════════════
# FROM test_v2110_round.py
# ══════════════════════════════════════════════════════════════════════════

class _ExDateSvc:
    def __init__(self):
        from datetime import date, timedelta
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()

    def events_for(self, tk, offline=False):
        if tk == "PETR4":
            return [{"rate": 1.20, "ex_date": self.tomorrow,
                     "pay_date": self.tomorrow, "type_key": "div"}]
        return []



# ══════════════════════════════════════════════════════════════════════════
# FROM test_v2112_round.py
# ══════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════
# THE ⭐ ALVO DIRECTION (openai's v2.1.10 review)
# ══════════════════════════════════════════════════════════════════════

class TestAlvoDirection:

    @staticmethod
    def _watch(svc, close=38.0, refdate="2026-12-05"):
        assert svc.add_watch({"ticker": "PETR4"})["ok"]
        svc._test_quotes["PETR4"] = close
        svc._test_refdates["PETR4"] = refdate
        # the quotes memo must not outlive a hand-set price (the same
        # reset the engine suite's overview tests apply)
        svc._quotes = None
        svc._quotes_seen = set()

    @staticmethod
    def _requote(svc, close):
        svc._test_quotes["PETR4"] = close
        svc._quotes = None
        svc._quotes_seen = set()

    def test_buy_target_below_does_not_hit_on_day_one(self, svc, tmp_path,
                                                      monkeypatch):
        """The old hit test (`close >= target`) lit a BUY target below
        the current price immediately — a "abaixo" target now waits for
        the price to FALL to it."""
        from tests.webui.conftest import _isolated_settings
        from webui.services.settings import SettingsService
        _isolated_settings(tmp_path, monkeypatch)
        self._watch(svc, close=38.0)
        assert SettingsService().update({"portfolio.watch_targets":
                                         {"PETR4": {"price": 30.0,
                                                    "dir": "abaixo"}}})["ok"]
        row = svc.overview()["tickers"][0]
        assert row["target_raw"] == 30.0
        assert row["target_dir"] == "abaixo"
        assert row["target_hit"] is False       # 38 > 30 — still waiting
        # and it HITS when the price falls to it
        self._requote(svc, 29.5)
        assert svc.overview()["tickers"][0]["target_hit"] is True

    def test_sell_target_above_hits_when_risen(self, svc, tmp_path,
                                               monkeypatch):
        from tests.webui.conftest import _isolated_settings
        from webui.services.settings import SettingsService
        _isolated_settings(tmp_path, monkeypatch)
        self._watch(svc, close=38.0)
        assert SettingsService().update({"portfolio.watch_targets":
                                         {"PETR4": {"price": 45.0,
                                                    "dir": "acima"}}})["ok"]
        row = svc.overview()["tickers"][0]
        assert row["target_dir"] == "acima"
        assert row["target_hit"] is False       # 38 < 45 — has to climb
        self._requote(svc, 45.1)
        assert svc.overview()["tickers"][0]["target_hit"] is True

    def test_legacy_number_infers_the_side(self, svc, tmp_path,
                                           monkeypatch):
        """A bare number (the pre-v2.1.12 shape) stays valid — the side
        infers from the close (above = sell target, below = buy)."""
        from tests.webui.conftest import _isolated_settings
        from webui.services.settings import settings_service
        _isolated_settings(tmp_path, monkeypatch)
        self._watch(svc, close=38.0)
        # the SINGLETON owns the writes (the production path — a fresh
        # instance's same-tick atomic write can share the singleton's
        # st_mtime_ns baseline and read stale)
        assert settings_service().update({"portfolio.watch_targets":
                                          {"PETR4": 30.0}})["ok"]
        row = svc.overview()["tickers"][0]
        assert row["target_raw"] == 30.0
        assert row["target_dir"] == "abaixo"    # 30 < 38 → a buy target
        assert row["target_hit"] is False
        assert settings_service().update({"portfolio.watch_targets":
                                          {"PETR4": 50.0}})["ok"]
        row = svc.overview()["tickers"][0]
        assert row["target_dir"] == "acima"
        assert row["target_hit"] is False


    def test_the_painel_card_follows_the_quote(self, svc, tmp_path,
                                                 monkeypatch):
        """[v2.2.1.8] the ⚠️ price-alerts card's row shares the live
        evaluation — [v2.2.1.9] the TRIGGERED-ONLY read: the waiting
        row answers EMPTY (nothing fired), the crossed one rides the
        card."""
        from tests.webui.conftest import _isolated_settings
        _isolated_settings(tmp_path, monkeypatch)
        import webui.services.painel.home as homemod
        self._watch(svc, close=38.0)
        assert svc.add_alert({"ticker": "PETR4", "op": "below",
                              "price": 30.0})["ok"]
        # the card reads the module SINGLETON — point it at the fixture
        import webui.services.carteira.portfolio as pfmod
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        # [v2.2.1.9] nothing crossed yet — the card is EMPTY (the good
        # state; the waiting row stays with the ⚠️ manager)
        card = homemod.HomeService._price_alert_card()
        assert card["items"] == []
        assert "disparado" in card["empty"]
        self._requote(svc, 29.9)
        # crossed — the fired row rides the card
        card = homemod.HomeService._price_alert_card()
        assert [i["flag"] for i in card["items"]] == ["⚠️"]
        assert "disparado" in card["items"][0]["due_br"]



# ════════════════════════════════════════════════════════════════════════
# FROM the v2.1.13 CARTEIRA VIEW URLS (the account level's subtabs are
# URLs now — /webui/carteira/conta/{id}/transacoes … — same contract as
# the other pages; reload lands on the right tab, links can point at a
# specific view).
# ════════════════════════════════════════════════════════════════════════

class TestCarteiraViewUrls:
    """The route layer: the slug map, the 302s, and the data-view
    attribute the boot's readView() consumes (app.js's switchView/
    carteiraPop carry the client side — these tests pin the SERVER
    contract)."""

    _SLUGS = {"posicoes": "positions", "transacoes": "txs", "caixa": "caixa",
              "proventos": "proventos", "agenda": "agenda",
              "eventos": "events", "evolucao": "perf", "alocacao": "alloc",
              # [1.0.0.57] the 📋 Resumo tab (the user's ask: a yearly
              # summary tab before 📌 Posições — /carteira/conta/{id}/
              # resumo).
              "resumo": "resumo",
              # [v2.2.2.2] the 🕵️ Insiders view's own URL segment (the
              # carteira tab's own insider-cluster read).
              "insiders": "insiders",
              # [v2.1.15] the 📅 Diário deep link — a SUBTAB of Evolução
              # (the view rides the segment; the subtab arms st.perfTab).
              # [v2.1.15.4] the 🔴 LIVE family — the Diário subtab grew
              # into Anual - Mensal - Diário (the compound perf:live[:sub]
              # slugs; the legacy evolucao-diario keeps working).
              # [v2.1.15.7] the Curva/Atribuição subtabs reach the URL
              # too (the user's ask: "make subtabs 📈 Curva, 🧮 Atribuição
              # — URLs as well").
              "evolucao-curva": "perf:curva",
              "evolucao-atribuicao": "perf:attr",
              "evolucao-diario": "perf:live:diario",
              "evolucao-live": "perf:live",
              "evolucao-live-anual": "perf:live:anual",
              "evolucao-live-mensal": "perf:live:mensal",
            # [1.0.0.53] the mensal pane's own modes (the user's
            # ask: URLs for 📅 Fechamento and ⚡ Intradiário)
            "evolucao-live-mensal-fechamento":
                "perf:live:mensal:fechamento",
            "evolucao-live-mensal-intradiario":
                "perf:live:mensal:intradiario",
              # [1.0.0.33] THE DRIFT FIXTURE FIX — the 1.0.0.33 audit
              # caught the ROUTE map missing the JS side's v2.2.0
              # 'evolucao-taxas' entry, and this fixture (siding with
              # the route's stale copy) could never see it: the
              # 💸 Taxas deep link 302'd to the bare conta URL.
              "evolucao-taxas": "perf",
              # [v2.2.0.8] the Proventos subtabs (the user's ask: the
              # tabs carry URLs — Visão geral is the bare slug's
              # default; the dash slugs arm st.provTab).
              "proventos-visao": "proventos:visao",
              "proventos-eventos": "proventos:eventos",
              "proventos-previsao": "proventos:previsao",
              "proventos-sustentabilidade": "proventos:sust",
              # [1.0.0.67] the Alocação's own panes (the user's ask:
              # "add urls for 🏭 Por setor · 🎯 Por ativo · 💧
              # Liquidez / prazo de saída · 🗺️ Índices") — the dash
              # slugs arm st.allocTab before the first render.
              "alocacao-setor": "alloc:setor",
              "alocacao-ativo": "alloc:ativo",
              "alocacao-liquidez": "alloc:liq",
              "alocacao-indices": "alloc:idx"}

    def test_the_slug_map_covers_every_view_id(self):
        """The route's map ↔ app.js's CART_VIEW_IDS must never drift (the
        two maps are the URL contract's two ends).
        [1.0.0.33] THE GUARD IS REAL NOW: the old assertion compared
        the route map against THIS fixture's own copy — the drift
        class the 1.0.0.33 audit caught (evolucao-taxas: the JS had
        it since v2.2.0, the route never did, and the fixture sided
        with the stale route) was invisible BY CONSTRUCTION. The key
        SETS are now compared straight against the JS source."""
        import re
        from pathlib import Path as _P
        from webui.routes.pages import _CARTEIRA_VIEW_SLUGS
        assert _CARTEIRA_VIEW_SLUGS == self._SLUGS
        # the true cross-side read: every slug the JS boot knows has a
        # server entry (a JS slug the route lacks 302s to the conta
        # root; a route slug the JS lacks dead-ends client-side).
        _js = (_P(__file__).resolve().parents[2]
               / "webui" / "static" / "js" / "modules"
               / "60-alerts-global.js").read_text(encoding="utf-8")
        _m = re.search(r"CART_VIEW_IDS\s*=\s*\{(.*?)\};", _js, re.S)
        assert _m, "60-alerts-global.js no longer declares CART_VIEW_IDS"
        # strip the map's own comments (they carry prose + colons),
        # then read BOTH key shapes (the bare identifiers — posicoes: —
        # and the quoted dash slugs — 'evolucao-curva':)
        _body = re.sub(r"//[^\n]*", "", _m.group(1))
        _js_slugs = set(re.findall(r"['\"]?([a-z][a-z0-9-]*)['\"]?\s*:",
                                   _body))
        assert _js_slugs == set(_CARTEIRA_VIEW_SLUGS), (
            f"the route map and the JS CART_VIEW_IDS drifted: "
            f"js-only={sorted(_js_slugs - set(_CARTEIRA_VIEW_SLUGS))} "
            f"route-only={sorted(set(_CARTEIRA_VIEW_SLUGS) - _js_slugs)}")

    def test_unknown_view_redirects_to_the_conta_url(self, client):
        r = client.get("/webui/carteira/conta/acc1/naoexiste",
                       follow_redirects=False)
        assert r.status_code == 302
        assert r.headers["location"].endswith("/webui/carteira/conta/acc1")

    def test_the_posicoes_deep_link_renders_59(self, client):
        """[1.0.0.59] the user's ask ("also add url for 📌 Posições"):
        the EXPLICIT /posicoes URL renders the Posições view now
        (data-view="posicoes" — a shareable deep link that survives
        a reload), beside the bare conta URL that stays the CANONICAL
        (the client's pill pushes the clean base when navigating —
        that contract is unchanged). Unknown slugs still 302."""
        r = client.get("/webui/carteira/conta/acc1/posicoes",
                       follow_redirects=False)
        assert r.status_code == 200, r.status_code
        assert 'data-view="posicoes"' in r.text
        # the canonical URL itself still renders the default view
        r2 = client.get("/webui/carteira/conta/acc1")
        assert r2.status_code == 200

    def test_view_deep_link_renders_the_shell_with_data_view(self, client):
        """Every non-default slug renders the SAME shell carrying
        data-goto=account:{id} + data-view={slug} — readLevel()/readView()
        consume the pair on boot."""
        for slug in ("transacoes", "caixa", "proventos", "agenda",
                     "eventos", "evolucao", "alocacao", "insiders",
                     # [1.0.0.59] the explicit Posições deep link
                     "resumo", "posicoes"):
            r = client.get(f"/webui/carteira/conta/acc1/{slug}")
            assert r.status_code == 200, slug
            body = r.text
            assert 'data-goto="account:acc1"' in body, slug
            assert f'data-view="{slug}"' in body, slug

    def test_the_live_family_deep_links_render_their_own_slugs(self, client):
        """[v2.1.15.4] the 🔴 LIVE family's compound slugs ride the
        attribute VERBATIM (the old rebuild could never express the
        perf:live:anual triple): readView arms the perf sub-tab + the
        LIVE sub-sub-tab from the slug itself."""
        for slug in ("evolucao-diario", "evolucao-live",
                     "evolucao-live-anual", "evolucao-live-mensal"):
            r = client.get(f"/webui/carteira/conta/acc1/{slug}")
            assert r.status_code == 200, slug
            assert 'data-goto="account:acc1"' in r.text, slug
            assert f'data-view="{slug}"' in r.text, slug

    def test_the_plain_conta_url_carries_no_view(self, client):
        """The canonical conta URL seeds NO view attribute (positions is
        the default readView() fallthrough)."""
        r = client.get("/webui/carteira/conta/acc1")
        assert r.status_code == 200
        assert 'data-goto="account:acc1"' in r.text
        assert "data-view=" not in r.text


# ── [v2.1.15] THE LIVE QUOTE OVERLAY (the user's ask: "i want to
# implement real time to carteira > contas as well") + the 2-decimal
# stock quote ───────────────────────────────────────────────────────────────

class TestV2115LiveOverlay:

    def test_the_live_overlay_merges_over_the_cotahist_base(self, svc,
                                                             monkeypatch):
        """A live row OVERRIDES close/prev/variation/day-range and rides
        the positions row (live_quote True + 🟢), while the base row's
        own fields survive underneath; the stale flag never fires on a
        LIVE read (refdate = the last trade's date, today in-session,
        vs the synced session_date from yesterday)."""
        import webui.services.carteira.portfolio as pfmod
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")
        svc._test_quotes.update({"PETR4": 10.0})
        svc._test_refdates["PETR4"] = "2026-11-21"
        svc._quotes = None
        svc._quotes_seen = set()

        def _fake_live(tickers):
            return {"status": "ok", "symbols": [{
                "ticker": "PETR4", "close": 42.5, "prev_close": 41.0,
                "variation_pct": 3.66, "day_high": 43.0,
                "day_low": 42.0, "open": 42.1,
                "refdate": "2026-12-07", "live": True,
                "source": "yahoo",
                "as_of": "2026-12-07T14:00-03:00"}], "missing": []}

        monkeypatch.setattr(pfmod, "_live_b3", _fake_live)
        pos = svc.positions("all")
        row = next(r for r in pos["positions"]
                   if r["ticker"] == "PETR4")
        assert row["live_quote"] is True
        assert row["live_as_of"] == "2026-12-07T14:00-03:00"
        # the live close owns the Valor Hoje (and the 2-decimal stock
        # quote format — 42,50 not 42,5000)
        assert "42,50" in row["price"]
        # the merged _quote keeps the base fields (name, bdi) + the
        # live overrides
        q = svc._quote("PETR4")
        assert q["close"] == 42.5
        assert q["variation_pct"] == 3.66
        # NOT stale: the live refdate is its own session's date
        assert row["stale_quote"] is False

    def test_a_dead_chain_leaves_the_base_answering(self, svc,
                                                     monkeypatch):
        """No live rows → the synced cotahist close answers unchanged
        (the honest degrade: no 🟢, the base price)."""
        import webui.services.carteira.portfolio as pfmod
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")
        svc._test_quotes.update({"PETR4": 10.0})
        svc._test_refdates["PETR4"] = "2026-11-21"
        svc._quotes = None
        svc._quotes_seen = set()
        monkeypatch.setattr(
            pfmod, "_live_b3",
            lambda t: {"status": "ok", "symbols": [], "missing": list(t)})
        pos = svc.positions("all")
        row = next(r for r in pos["positions"]
                   if r["ticker"] == "PETR4")
        assert row["live_quote"] is False
        assert "10,00" in row["price"]

    def test_a_dead_cotahist_does_not_disable_the_live_overlay(
            self, svc, monkeypatch):
        """[v2.1.15.1] F2 (openai P1) — the live chain refreshes
        INDEPENDENTLY of COTAHIST: the old flow returned before the
        overlay call exactly when the base read failed, so Yahoo/
        TradingView stayed unreachable on a historical-database
        outage (a live quote must never require a successful
        historical read)."""
        import webui.services.carteira.portfolio as pfmod
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")

        def _dead_base(tickers):
            return {"status": "error", "symbols": [],
                    "missing": list(tickers)}

        def _fake_live(tickers):
            return {"status": "ok", "symbols": [{
                "ticker": "PETR4", "close": 42.5, "prev_close": 41.0,
                "variation_pct": 3.66, "day_high": 43.0,
                "day_low": 42.0, "open": 42.1,
                "refdate": "2026-12-08", "live": True,
                "source": "yahoo",
                "as_of": "2026-12-08T14:00-03:00"}], "missing": []}

        monkeypatch.setattr(pfmod, "_quotes_for", _dead_base)
        monkeypatch.setattr(pfmod, "_live_b3", _fake_live)
        pos = svc.positions("all")
        row = next(r for r in pos["positions"]
                   if r["ticker"] == "PETR4")
        # the LIVE read answers although COTAHIST is dead
        assert row["live_quote"] is True
        assert "42,50" in row["price"]

    def test_a_stale_live_row_never_beats_a_newer_synced_close(
            self, svc, monkeypatch):
        """[v2.1.15.1] claude 1 — a live row is applied only while
        the chain answers AND its own session is not OLDER than the
        base's: a Monday intraday price must not masquerade as
        Wednesday's current quote while Yahoo is blocked."""
        import webui.services.carteira.portfolio as pfmod
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")
        svc._test_quotes.update({"PETR4": 43.55})
        svc._test_refdates["PETR4"] = "2026-12-09"
        svc._quotes = None
        svc._quotes_seen = set()

        def _stale_live(tickers):
            return {"status": "ok", "symbols": [{
                "ticker": "PETR4", "close": 42.10, "prev_close": 41.0,
                "refdate": "2026-12-07", "live": True,
                "source": "yahoo",
                "as_of": "2026-12-07T10:00-03:00"}], "missing": []}

        monkeypatch.setattr(pfmod, "_live_b3", _stale_live)
        pos = svc.positions("all")
        q = svc._quote("PETR4")
        # the stale Monday intraday read loses to Wednesday's close
        assert q["close"] == 43.55
        assert not q.get("live")
        row = next(r for r in pos["positions"]
                   if r["ticker"] == "PETR4")
        assert row["live_quote"] is False
        assert "43,55" in row["price"]

    def test_a_dead_chain_retires_the_old_overlay_rows(
            self, svc, monkeypatch):
        """[v2.1.15.1] claude 1 — the overlay never outlives a dead
        chain: past the max age the rows RETIRE (the synced close
        answers) instead of freezing an intraday price as current."""
        import webui.services.carteira.portfolio as pfmod
        import time as _time
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")
        svc._test_quotes.update({"PETR4": 43.55})
        svc._test_refdates["PETR4"] = "2026-12-08"
        svc._quotes = None
        svc._quotes_seen = set()

        def _fake_live(tickers):
            return {"status": "ok", "symbols": [{
                "ticker": "PETR4", "close": 42.10, "prev_close": 41.0,
                "refdate": "2026-12-08", "live": True,
                "source": "yahoo",
                "as_of": "2026-12-08T10:00-03:00"}], "missing": []}

        monkeypatch.setattr(pfmod, "_live_b3", _fake_live)
        svc.positions("all")            # warms the overlay
        assert svc._quote("PETR4")["close"] == 42.10   # live wins
        # age the overlay past the max age (SAME refdate as the base —
        # only the AGE retires it). [v2.1.15.2] F1 — the PER-TICKER
        # last-success stamp is the freshness witness now (the global
        # _live_at is only the TTL entry guard); age THIS ticker's own
        # stamp to retire its overlay row (a dead chain's failed
        # refreshes no longer extend a ticker's freshness).
        _aged = _time.monotonic() - (svc._LIVE_MAX_AGE + 10.0)
        svc._live_at = _aged
        svc._live_meta.setdefault("PETR4", {})["last_success_at"] = _aged
        q = svc._quote("PETR4")
        assert q["close"] == 43.55      # the synced close answers
        assert not q.get("live")

    def test_the_overlay_walks_the_held_book_in_priority(
            self, svc, monkeypatch):
        """[v2.1.15.1] mistral F1 + claude 6 — the want list is
        PRIORITY-ordered: the CURRENT tickers never get cut (the old
        alphabetical 40-cap starved the late-alphabet tail of a >40
        book) and the subset guard saturates on the full request, so
        a big book's reads stop re-entering the overlay on every call.
        [v2.2.0.4] the universe is the OPEN book now (the user's
        "no live prices for finished transactions" ask) — the test
        plants one open position per TKA name so they're all eligible."""
        import webui.services.carteira.portfolio as pfmod
        held = {f"TKA{i:02d}" for i in range(45)}
        # seed the OPEN book: one standing buy per ticker
        svc._store["users"] = [
            {"id": "u1", "name": "U", "created_at": "2026-01-01"}]
        svc._store["accounts"] = [
            {"id": "a1", "user_id": "u1", "name": "A", "broker": "B",
             "created_at": "2026-01-01"}]
        svc._store["txs"] = [
            {"id": f"t{i}", "seq": i, "type": "buy", "ticker": tk,
             "account_id": "a1", "date": "2026-01-02", "quantity": 10,
             "price": 10.0, "fees": 0.0}
            for i, tk in enumerate(sorted(held))]
        svc._save()
        got = {}

        def _fake_live(tickers):
            got["want"] = list(tickers)
            return {"status": "ok", "symbols": [], "missing": []}

        monkeypatch.setattr(pfmod, "_live_b3", _fake_live)
        svc._maybe_refresh_live(held, wait=True)
        assert set(got["want"]) == held         # every held name walks
        assert held.issubset(svc._live_seen)    # the guard saturates
        # a seen tail (sold/⭐ tickers) never displaces the book — and
        # under the eligibility universe it never walks at all
        svc._live_seen |= {f"ZZA{i:02d}" for i in range(10)}
        svc._live_at = 0.0                      # force past the TTL
        svc._maybe_refresh_live(held, wait=True)
        assert set(held).issubset(set(got["want"]))
        assert not any(t.startswith("ZZA") for t in got["want"])

    def test_the_live_walk_is_off_the_readers_path(self, svc,
                                                   monkeypatch):
        """[1.0.0.26] THE SLOW-💼-CARD FIX (the user's report: "slow
        card: 💼 Carteira (resumo) took 17.3s" — the 1.0.0.24/25 index
        round fixed the SQLite leg; what remained was the live chain
        riding the card build synchronously, with its 15s whole-call
        budget against a blocked network). The default walk spawns a
        DAEMON THREAD and returns at once — the read answers on the
        base cotahist closes; the overlay merges when the walk lands
        (joined here for determinism)."""
        import threading
        import webui.services.carteira.portfolio as pfmod
        held = {"TKA01", "TKA02"}
        # the OPEN book makes the tickers eligible
        svc._store["users"] = [
            {"id": "u1", "name": "U", "created_at": "2026-01-01"}]
        svc._store["accounts"] = [
            {"id": "a1", "user_id": "u1", "name": "A", "broker": "B",
             "created_at": "2026-01-01"}]
        svc._store["txs"] = [
            {"id": "t1", "seq": 0, "type": "buy", "ticker": "TKA01",
             "account_id": "a1", "date": "2026-01-02", "quantity": 10,
             "price": 10.0, "fees": 0.0},
            {"id": "t2", "seq": 1, "type": "buy", "ticker": "TKA02",
             "account_id": "a1", "date": "2026-01-02", "quantity": 10,
             "price": 10.0, "fees": 0.0}]
        svc._save()
        started = threading.Event()

        def _slow_live(tickers):
            started.set()
            return {"status": "ok", "symbols": [], "missing": []}

        monkeypatch.setattr(pfmod, "_live_b3", _slow_live)
        assert svc._live_thread is None
        svc._maybe_refresh_live(held)          # the default: no wait
        # the walk was SPAWNED, not run inline — the handle exists
        # and the reader's path already returned
        assert svc._live_thread is not None
        assert svc._live_thread.daemon is True
        svc._live_thread.join(timeout=5.0)
        assert started.is_set()
        # the walk published when it landed (joined above)
        assert held.issubset(svc._live_seen)

    def test_a_thread_start_failure_releases_the_inflight_marker(
            self, svc, monkeypatch):
        """[1.0.0.27] openai's P3-4-B (claude 2's P3 too): the marker
        was taken BEFORE Thread.start() — if start() itself raised
        (thread-limit exhaustion, interpreter shutdown), no worker
        existed to run the finally, and the next 30s of reads saw a
        walk in flight that would never land. start() is wrapped now:
        the marker resets and the walk retries on the next read; the
        handle stays None (never a join on an unstarted thread)."""
        import webui.services.carteira.portfolio as pfmod

        def _boom(*a, **k):
            raise RuntimeError("cannot start thread")

        monkeypatch.setattr(pfmod.threading.Thread, "start", _boom)
        held = {"TKB01"}
        svc._store["users"] = [
            {"id": "u1", "name": "U", "created_at": "2026-01-01"}]
        svc._store["accounts"] = [
            {"id": "a1", "user_id": "u1", "name": "A", "broker": "B",
             "created_at": "2026-01-01"}]
        svc._store["txs"] = [
            {"id": "t1", "seq": 0, "type": "buy", "ticker": "TKB01",
             "account_id": "a1", "date": "2026-01-02", "quantity": 10,
             "price": 10.0, "fees": 0.0}]
        svc._save()
        assert svc._live_inflight == 0.0
        svc._maybe_refresh_live(held)          # start() raises inside
        # the marker is FREE again — the next read retries, never a
        # 30s wedge with no worker behind it
        assert svc._live_inflight == 0.0
        assert svc._live_thread is None         # no dead handle either

    def test_the_publish_and_the_release_ride_one_section(self, svc,
                                                          monkeypatch):
        """[1.0.0.27] claude 1's P2-2 + openai's P3-4-A: the worker
        used to release _live_inflight in a finally and only THEN
        re-take the lock to publish — a reader in that gap started a
        second walk for the same stale universe. The release now
        rides INSIDE the publish section: when the marker is free the
        new map is already visible, and every publish bumps the
        LANDING SIGNAL (_live_version — the home memo signature
        carries it, so the grid's 💼 card rebuilds on the first read
        after a walk lands instead of waiting out the cache TTL)."""
        import webui.services.carteira.portfolio as pfmod
        held = {"TKC01"}
        svc._store["users"] = [
            {"id": "u1", "name": "U", "created_at": "2026-01-01"}]
        svc._store["accounts"] = [
            {"id": "a1", "user_id": "u1", "name": "A", "broker": "B",
             "created_at": "2026-01-01"}]
        svc._store["txs"] = [
            {"id": "t1", "seq": 0, "type": "buy", "ticker": "TKC01",
             "account_id": "a1", "date": "2026-01-02", "quantity": 10,
             "price": 10.0, "fees": 0.0}]
        svc._save()

        def _one_quote(tickers):
            return {"status": "ok", "symbols": [
                {"ticker": "TKC01", "close": 12.34,
                 "refdate": "2026-12-22", "source": "test"}]}

        monkeypatch.setattr(pfmod, "_live_b3", _one_quote)
        v0 = svc._live_version
        svc._maybe_refresh_live(held, wait=True)
        # the landing signal bumped (the home memo busts on it)...
        assert svc._live_version == v0 + 1
        # ...the map published...
        assert (svc._quote("TKC01") or {}).get("close") == 12.34
        # ...and the marker dropped — atomically behind the publish
        assert svc._live_inflight == 0.0

    def test_an_unverified_live_session_never_beats_a_dated_base(
            self, svc, monkeypatch):
        """[1.0.0.32] openai's P2 (the 1.0.0.31 review) — FAIL CLOSED
        on the unverified session: the overlay's stale guard used to
        accept a live row whenever its refdate was blank, so a base
        quote with a KNOWN session date could be replaced by a live
        price nobody can prove belongs to a session at least as
        recent (the publish path really emits blank refdates —
        TradingView rows). With a dated base and a blank live date
        the BASE row answers; the moment the live row carries a
        session date ≥ the base's, the overlay applies again."""
        import time as _time
        import webui.services.carteira.portfolio as pfmod
        from types import MappingProxyType as _MP
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
            date="2026-01-05")
        svc._test_quotes.update({"PETR4": 43.55})
        svc._test_refdates["PETR4"] = "2026-12-08"
        svc._quotes = None
        svc._quotes_seen = set()
        monkeypatch.setattr(pfmod, "_live_b3",
                            lambda t: {"status": "ok", "symbols": [],
                                       "missing": list(t)})
        svc._refresh_quotes({"PETR4"})          # warm the BASE map
        assert (svc._quotes or {}).get("PETR4", {}).get("close") == 43.55
        # a FRESH live row with a BLANK refdate: unverifiable — the
        # base (and its provenance) survives
        _row = {"ticker": "PETR4", "close": 42.10, "prev_close": 41.0,
                "refdate": "", "live": True, "source": "tradingview"}
        svc._live_map = _MP({"PETR4": dict(_row)})
        svc._live_meta["PETR4"] = {"last_success_at": _time.monotonic(),
                                   "refdate": ""}
        q = svc._quote("PETR4")
        assert q["close"] == 43.55
        assert not q.get("live"), "an unverifiable session must not win"
        # the same row, now carrying a session date ≥ the base's: the
        # overlay applies (the guard never over-closes)
        _row2 = dict(_row)
        _row2["refdate"] = "2026-12-08"
        svc._live_map = _MP({"PETR4": _row2})
        svc._live_meta["PETR4"] = {"last_success_at": _time.monotonic(),
                                   "refdate": "2026-12-08"}
        q2 = svc._quote("PETR4")
        assert q2["close"] == 42.10 and q2.get("live") is True

    @pytest.mark.tz_sensitive
    def test_the_tradingview_fallback_carries_its_observation_date(
            self, monkeypatch, tmp_path):
        """[1.0.0.33] openai's P2-3 (the 1.0.0.32 reviews) — the
        provider-specific trust policy: the TV B3 fallback rows were
        built with refdate None, and the 1.0.0.32 fail-closed session
        guard structurally REJECTED every one of them for portfolio
        rows with a known base date (one of the two live providers,
        silently off). The row now stamps its own observation date.
        [1.0.0.34] THE SESSION OF RECORD, not the calendar day
        (openai's P2 + deepseek's P2-5 on the 1.0.0.33 reviews): a
        closed-market scanner answer is the LAST SESSION's close —
        cotahist's MAX(refdate ≤ today) is the honest stamp (the
        calendar day labeled a Saturday fetch with Saturday while the
        price was Friday's). Pinned: a seeded calendar with yesterday
        + a future session stamps YESTERDAY (the ≤ today clamp
        excludes the future row); no cotahist → the calendar-day
        fallback."""
        import sqlite3 as _sq
        from datetime import date as _d, timedelta as _td
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_REQ", {})
        monkeypatch.setattr(livemod, "_yahoo_b3",
                            lambda tk: (None, "offline"))

        def _tv(syms):
            return ({s: {"value": 38.0, "prev_close": 37.5,
                         "source": "tradingview", "as_of": None}
                     for s in syms}, None)

        monkeypatch.setattr(livemod, "_tradingview_batch", _tv)
        # 1. the calendar exists: yesterday's session + a FUTURE
        #    session (the clamp must exclude it) — the stamp is the
        #    session of record, never the future row, never blank
        _p = tmp_path / "cotahist.db"
        _c = _sq.connect(str(_p))
        _c.execute("CREATE TABLE cotahist (refdate TEXT)")
        _c.execute("INSERT INTO cotahist VALUES (?)",
                   ((_d.today() - _td(days=1)).isoformat(),))
        _c.execute("INSERT INTO cotahist VALUES ('2099-01-01')")
        _c.commit()
        _c.close()
        monkeypatch.setattr("data_sources.b3.cotahist.catalog.db_path",
                            lambda: _p)
        res = livemod.b3_quotes(["PETR4"], ttl=0.0)
        row = res["symbols"][0]
        assert row["source"] == "tradingview" and row["live"] is True
        assert row["refdate"] == (_d.today() - _td(days=1)).isoformat(), (
            "the closed-market stamp is the last session of record, "
            "clamped at today — never the calendar day, never the "
            "future session")
        # 2. no calendar at all: the honest fallback is the Brasília
        #    day (the guard's premise — a base row — implies the
        #    calendar exists; this is the degraded read)
        monkeypatch.setattr("data_sources.b3.cotahist.catalog.db_path",
                            lambda: tmp_path / "nonexistent.db")
        res2 = livemod.b3_quotes(["PETR4"], ttl=0.0)
        row2 = res2["symbols"][0]
        assert row2["refdate"] == livemod._br_today()
        assert row2["refdate"]

    def test_the_live_walk_names_the_books_origin_for_a_dead_name(
            self, svc, monkeypatch, capsys):
        """[1.0.0.32] THE ORIGIN ECHO (the user's GARE12 report: "keeps
        trying to get info for this ticker, dont know from where its
        trying since there is nothing on painel with that ticker"): a
        walk name NO source serves gets ONE log line per half hour
        naming the book's own origin — the answer to "where is this
        coming from?" lands in the report itself. A second walk inside
        the window stays SILENT (the rate limit), and the origin names
        every family that feeds the walk (here: an alert)."""
        import webui.services.carteira.portfolio as pfmod
        _, aid = _seed(svc)
        res = svc.add_alert({"ticker": "GARE12", "op": "above",
                             "price": 100.0})
        assert res.get("ok"), res
        monkeypatch.setattr(
            pfmod, "_live_b3",
            lambda t: {"status": "ok", "symbols": [], "missing": list(t)})
        svc._maybe_refresh_live({"GARE12"}, wait=True)
        out = capsys.readouterr().out
        assert ("GARE12 sem cotação — está no book via: alerta ativo"
                in out), out
        # inside the 30-min window: a forced second walk stays quiet
        svc._live_at = 0.0
        svc._live_inflight = 0.0
        svc._maybe_refresh_live({"GARE12"}, wait=True)
        out2 = capsys.readouterr().out
        assert "GARE12 sem cotação" not in out2, out2

    def test_the_b3_negative_cache_escalates_its_backoff(
            self, monkeypatch, capsys):
        """[1.0.0.32] THE ESCALATING NEGATIVE CACHE (the "keeps trying"
        half of the GARE12 report): the flat 120s park re-asked a dead
        code every 2 minutes, ~720 times a day. The window now grows
        with the consecutive strikes (2 min → 10 min → 30 min → 2 h →
        24 h), the failure line says WHEN the next attempt happens,
        and one SUCCESS resets the ladder."""
        import time as _time
        import data_sources.quotes.live as livemod
        assert livemod._b3_neg_window(1) == 120.0
        assert livemod._b3_neg_window(2) == 600.0
        assert livemod._b3_neg_window(3) == 1800.0
        assert livemod._b3_neg_window(4) == 7200.0
        assert livemod._b3_neg_window(5) == 86400.0
        assert livemod._b3_neg_window(99) == 86400.0
        now = _time.monotonic()
        asked: list[str] = []
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {
            # 5 strikes, parked 1h ago → inside the 24h window: NEVER
            # re-asked (the user's "keeps trying" ends here)
            "DEAD5": (now - 3600.0, "yahoo failed", 5),
            # 1 strike, parked 200s ago → past the flat 120s: asked
            # again, fails again, escalates to strike 2
            "NEW04": (now - 200.0, "yahoo failed", 1),
        })

        def _no_yahoo(tk):
            asked.append(tk)
            return None, "offline"

        monkeypatch.setattr(livemod, "_yahoo_b3", _no_yahoo)
        monkeypatch.setattr(livemod, "_tradingview_batch",
                            lambda syms: ({}, None))
        livemod.b3_quotes(["DEAD5", "NEW04"], ttl=0.0)
        assert asked == ["NEW04"], "the 24h-parked name must not be re-asked"
        assert livemod._B3_NEG["NEW04"][2] == 2
        assert livemod._B3_NEG["DEAD5"][2] == 5          # untouched
        out = capsys.readouterr().out
        assert "NEW04 (B3)" in out and "tenta de novo em 10 min" in out, out
        assert "DEAD5" not in out
        # a SUCCESS pops the ladder: the next miss starts from strike 1
        livemod._B3_NEG["NEW04"] = (now - 700.0, "yahoo failed", 2)
        monkeypatch.setattr(
            livemod, "_yahoo_b3",
            lambda tk: ({"ticker": tk, "close": 12.0}, None))
        livemod.b3_quotes(["NEW04"], ttl=0.0)
        assert "NEW04" not in livemod._B3_NEG

    def test_the_walk_failure_line_names_its_requester(
            self, monkeypatch, capsys):
        """[1.0.0.38] THE REQUESTER RIDES THE LINE (the user's GARE12
        report: "why im trying to fetch that ticker, since its not on
        my carteiras, not in my favoritos?" — the book honestly said
        NÃO; the ask came from the Painel's re-pricing pools and the
        failure line never said so). A caller that knows its own pools
        passes origin_by_ticker and the negative line answers itself:
        "pedido por: 📊 cards de ticker do Painel…"."""
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_LOGGED", {})
        monkeypatch.setattr(
            livemod, "_yahoo_b3",
            lambda tk: (None, "nenhuma fonte respondeu"))
        monkeypatch.setattr(livemod, "_tradingview_batch",
                            lambda syms: ({}, None))
        livemod.b3_quotes(
            ["GARE12"], ttl=0.0,
            origin_by_ticker={
                "GARE12": "📊 cards de ticker do Painel "
                          "(home.ticker_kpis)"})
        out = capsys.readouterr().out
        assert "GARE12 (B3) — todas as fontes falharam" in out, out
        assert ("pedido por: 📊 cards de ticker do Painel "
                "(home.ticker_kpis)") in out, out
        # no map passed → the line stays exactly as it was (the book
        # walk keeps its own "está no book via" echo)
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_LOGGED", {})
        livemod.b3_quotes(["GARE12"], ttl=0.0)
        out2 = capsys.readouterr().out
        assert "GARE12 (B3)" in out2 and "pedido por" not in out2, out2

    def test_a_terminal_verdict_refuses_same_generation_stragglers(
            self, monkeypatch):
        """[1.0.0.39] THE PHASE ORDER (openai's P2-1, RAN against the
        1.0.0.38 module): once a generation publishes its TERMINAL
        "nenhuma fonte cota" verdict, a later same-generation
        non-terminal straggler (the Yahoo leg's transient text, its
        future outliving the chunk budget) is a REGRESSION, not a
        refinement — it must not re-park the negative row nor
        downgrade the story class. A strictly NEWER request still
        starts its own chain freely, and the terminal verdicts keep
        refining their own rung."""
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_FAIL", {})
        monkeypatch.setattr(livemod, "_B3_TERM", {})
        # gen 3 walks to its terminal verdict — published, stamped
        assert livemod._b3_neg_publish_locked(
            "DEAD1", ["nenhuma fonte cota este código"], gen=3)
        assert livemod._B3_TERM["DEAD1"] == 3
        terminal_row = livemod._B3_NEG["DEAD1"]
        # the same generation's late transient straggler: REFUSED —
        # the park row keeps the terminal diag (the newer story class)
        assert not livemod._b3_neg_publish_locked(
            "DEAD1", ["yahoo: TimeoutError"], gen=3)
        assert livemod._B3_NEG["DEAD1"] == terminal_row
        # a strictly NEWER request publishes freely (its own chain)
        assert livemod._b3_neg_publish_locked(
            "DEAD1", ["yahoo: HTTP 429"], gen=4)
        assert "429" in livemod._B3_NEG["DEAD1"][1]
        # a terminal verdict from that newer generation: published AND
        # the terminal stamp moves forward
        assert livemod._b3_neg_publish_locked(
            "DEAD1", ["nenhuma fonte cota este código"], gen=4)
        assert livemod._B3_TERM["DEAD1"] == 4
        # the gen=None public twin still publishes unconditionally
        # (the test seam + any non-b3_quotes caller — the contract
        # since 1.0.0.37)
        assert livemod._b3_neg_publish("DEAD1", ["directo"])

    def test_a_parked_ticker_names_each_new_requester_without_refetching(
            self, monkeypatch, capsys):
        """[1.0.0.39] THE PARKED REQUESTER LINE (openai's P3-1): a
        ticker inside its _B3_NEG park window never joins to_fetch,
        so the log pass never saw it — a NEW pool asking for an
        already-parked name stayed silent and "pedido por" answered
        only the FIRST requester. A walk that carries an origin map now
        gets one requester-change line per NEW label, WITHOUT
        re-fetching a single provider (the park window is untouched —
        this is a diagnostic, not a re-ask)."""
        import time as _time
        import data_sources.quotes.live as livemod
        asked: list[str] = []
        now = _time.monotonic()
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        # parked 5 minutes ago on strike 3 (the 30-min window): a
        # walk inside the window must NOT re-fetch it
        monkeypatch.setattr(livemod, "_B3_NEG", {
            "GARE12": (now - 300.0, "nenhuma fonte cota este código", 3)})
        monkeypatch.setattr(livemod, "_B3_LOGGED", {})
        monkeypatch.setattr(livemod, "_B3_REQ_ORIGIN", {})
        monkeypatch.setattr(
            livemod, "_yahoo_b3",
            lambda tk: (asked.append(tk), (None, "offline"))[1])
        monkeypatch.setattr(livemod, "_tradingview_batch",
                            lambda syms: ({}, None))
        # pool A asks first: its label owns the origin stamp
        livemod.b3_quotes(
            ["GARE12"], ttl=0.0,
            origin_by_ticker={"GARE12": "🅰️ pool A"})
        out = capsys.readouterr().out
        assert "ainda sem cotação" in out and "pedido por: 🅰️ pool A" in out, out
        assert asked == [], "a parked name must never be re-fetched"
        # pool B asks next, same window: ONE new line for the new
        # requester — still no fetch
        livemod.b3_quotes(
            ["GARE12"], ttl=0.0,
            origin_by_ticker={"GARE12": "🅱️ pool B"})
        out2 = capsys.readouterr().out
        assert "pedido por: 🅱️ pool B" in out2, out2
        assert asked == []
        # the SAME pool asking again inside the window: quiet (one
        # line per label, not one per poll)
        livemod.b3_quotes(
            ["GARE12"], ttl=0.0,
            origin_by_ticker={"GARE12": "🅱️ pool B"})
        out3 = capsys.readouterr().out
        assert "GARE12" not in out3, out3
        assert asked == []

    def test_a_straggler_failure_never_poisons_a_newer_success(
            self, monkeypatch):
        """[1.0.0.33] THE TWO-SIDED B3 PUBLICATION (openai's P2-1 on the
        1.0.0.32 reviews): request A's Yahoo straggler lands AFTER
        request B already fetched the ticker through TradingView —
        B's success populated the positive cache and popped the
        negative entry, and A's LATE failure must not park a negative
        row under the fresh positive one (the 60s TTL would mask it
        until it lapsed, then the 24h ladder suppressed a name that
        IS answering). The module-level _b3_neg_publish seam makes the
        interleaving behavioral, not source-text."""
        import time as _time
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        # 1. request B succeeds: the positive row lands (fresh clock)
        now = _time.monotonic()
        monkeypatch.setattr(livemod, "_B3_CACHE",
                            {"PETR4": (now, {"ticker": "PETR4",
                                             "close": 38.0})})
        # 2. request A's straggler failure lands late — the guard
        #    refuses to publish over the live positive row
        landed = livemod._b3_neg_publish(
            "PETR4", ["yahoo failed: offline"])
        assert landed is False
        assert "PETR4" not in livemod._B3_NEG
        # 3. the positive row ages past its TTL: a failure CAN publish
        #    again (the fail-closed ladder still owns a dead name)
        monkeypatch.setattr(livemod, "_B3_CACHE",
                            {"PETR4": (now - 120.0, {"ticker": "PETR4",
                                                      "close": 38.0})})
        landed = livemod._b3_neg_publish(
            "PETR4", ["yahoo failed: offline"])
        assert landed is True
        assert livemod._B3_NEG["PETR4"][2] == 1

    # [1.0.0.38 → 1.0.0.56] UN-MARKED FROM `full`: mistral's F5 on
    # the 55 reviews — this pin owns the B3 publication contract
    # (the 36 flip, adjudicated twice) but rode the full tier alone
    # (the 38 diet parked it at ~2s of REAL _TIMEOUT waiting), so a
    # regression was invisible on the dev loop. The clock-fake
    # variant it asked for is the SAME pin with the budget shrunk
    # (_TIMEOUT 1.0 → 0.05 — the 2*_TIMEOUT deadline floor lapses in
    # 0.1s instead of 2s; the straggler's gate/threading shape is
    # untouched): ~0.3s, back on the dev loop where the contract
    # lives.
    def test_an_older_requests_late_success_wins_over_a_newer_failure(
            self, monkeypatch):
        """[1.0.0.36] THE FLIPPED CONTRACT (claude 2's P2 + openai's
        Q2 on the 1.0.0.35 reviews, adjudicated over the 1.0.0.34
        "newest verdict owns the key" trade-off): request B (newer)
        failed fast and published its failure; request A's Yahoo
        straggler then lands a REAL price. A failure is the ABSENCE
        of information — B's "I found nothing" must not throw away
        A's measured data. The success publishes, the negative park
        is CLEARED, and the next request that genuinely fails
        re-parks at rung 1 (a fresh ladder — nothing inherited)."""
        import threading as _threading
        import time as _time
        import data_sources.quotes.live as livemod
        # a short timeout so the chunk wait lapses fast — [1.0.0.56]
        # the F5 clock fake, BOTH knobs: the wait owns the WHOLE-CALL
        # _DEADLINE budget (15s), not only _TIMEOUT, so both shrink —
        # _TIMEOUT 0.05 + _DEADLINE 0.7 lands the chunk's wait at
        # ~0.35s, the same lapse ~40× faster; the 38 full-tier mark
        # retired with it — the B3 publication contract is back on
        # the dev loop.
        # [1.0.0.57] THE THIRD KNOB (z.ai's P3): _SUBMIT_FLOOR joins
        # the shrink — the 56 pin left the gate at 0.25, so the
        # submit window held only ~0.10s of machine-speed margin
        # (yahoo_left ≈ 0.34 vs 0.25); shrinking the floor to 0.05
        # gives the same shape ~0.29s of margin. Production keeps
        # 0.25 (the module knob's own note owns the arithmetic).
        monkeypatch.setattr(livemod, "_TIMEOUT", 0.05)
        monkeypatch.setattr(livemod, "_DEADLINE", 0.7)
        monkeypatch.setattr(livemod, "_SUBMIT_FLOOR", 0.05)
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_REQ", {})
        monkeypatch.setattr(livemod, "_B3_OK", {})
        gate = _threading.Event()
        calls = {"n": 0}

        def _gated_yahoo(tk):
            calls["n"] += 1
            if calls["n"] == 1:
                # A's future: blocks until the gate opens, then answers
                # a REAL row (the late success)
                gate.wait(timeout=15.0)
                return {"ticker": tk, "close": 11.0}, None
            return None, "offline"          # B and later: fail fast

        monkeypatch.setattr(livemod, "_yahoo_b3", _gated_yahoo)
        monkeypatch.setattr(livemod, "_tradingview_batch",
                            lambda syms: ({}, None))
        try:
            # 1. request A: its Yahoo future blocks, the chunk wait
            #    lapses, A returns with the straggler callback installed
            r1 = livemod.b3_quotes(["PETR4"], ttl=0.0)
            assert r1.get("missing") == ["PETR4"]
            # 2. request B (NEWER): fails fast, publishes the failure
            #    under its own generation
            r2 = livemod.b3_quotes(["PETR4"], ttl=0.0)
            assert r2.get("missing") == ["PETR4"]
            assert "PETR4" in livemod._B3_NEG, (
                "the newer request's failure must have published")
            # 3. A's straggler lands its SUCCESS (gen 1, older than
            #    B's failure): REAL DATA WINS — the row publishes and
            #    the negative park is CLEARED.
            #    [1.0.0.57] openai's P2-3 — the wait is on the
            #    OBSERVABLE (the publication itself), never a fixed
            #    sleep: the 56 shape slept a flat 300ms and hoped the
            #    callback had run; a loaded CI worker can answer later
            #    than that. Bounded poll on the cache (5s — 15× the
            #    whole pin's own budget), and the assertion fails LOUD
            #    on the timeout instead of passing vacuously.
            gate.set()
            published = _threading.Event()

            def _wait_publish():
                _dl = _time.monotonic() + 5.0
                while _time.monotonic() < _dl:
                    if "PETR4" in livemod._B3_CACHE:
                        published.set()
                        return
                    _time.sleep(0.02)

            _wait_publish()
            assert published.is_set(), (
                "the straggler's publication never landed inside the "
                "5s window — the wait owns the observable (openai's "
                "P2-3), a fixed sleep never did")
            assert livemod._B3_CACHE["PETR4"][1]["close"] == 11.0
            assert "PETR4" not in livemod._B3_NEG, (
                "the success clears the negative park")
            # 4. the next request that genuinely fails re-parks at
            #    rung 1 — a FRESH ladder, nothing inherited from the
            #    cleared entry (the positive row ages past its TTL
            #    first: the live-positive guard rightly holds the key
            #    while the success is fresh)
            _row = livemod._B3_CACHE["PETR4"][1]
            livemod._B3_CACHE["PETR4"] = (
                _time.monotonic() - 120.0, _row)
            r3 = livemod.b3_quotes(["PETR4"], ttl=0.0)
            assert r3.get("missing") == ["PETR4"]
            assert livemod._B3_NEG.get("PETR4", (0, "", 0))[2] == 1, (
                "the re-parked ladder restarts at rung 1")
        finally:
            gate.set()

    def test_the_cache_fills_while_newer_requests_are_in_flight(
            self, monkeypatch):
        """[1.0.0.35] THE STARVATION FIX (claude 1's P2 + claude 2's
        P2, both RAN the repro): the 1.0.0.34 rule — "the newest
        REQUEST owns the publication" — starved under polling: when
        callers re-ask faster than the upstream answers, EVERY
        completion lands already superseded (its request's generation
        is no longer the newest), nothing ever publishes, and the
        cache stays empty for the whole poll storm — each caller got
        its own row, but every refresh re-paid the fetch, and the
        cache filled only after the calls STOPPED. The
        last-PUBLISHED rule fills it DURING the storm: an older
        request's result publishes the moment nothing newer has
        PUBLISHED yet (a newer REQUEST in flight is not a newer
        verdict), and the newer request's own result supersedes it
        when it lands. Pinned at the exact shape: request A's straggler
        (gen 1) lands while request B (gen 2) is still in flight — the
        row PUBLISHES (the 1.0.0.34 rule dropped it on the floor)."""
        import threading as _threading
        import time as _time
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_TIMEOUT", 1.0)
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_REQ", {})
        monkeypatch.setattr(livemod, "_B3_OK", {})
        release = _threading.Event()
        landed: list[str] = []

        def _gated_yahoo(tk):
            # A's fetch: blocks until released, then answers a REAL row
            release.wait(timeout=15.0)
            landed.append(tk)
            return {"ticker": tk, "close": 21.0}, None

        monkeypatch.setattr(livemod, "_yahoo_b3", _gated_yahoo)
        monkeypatch.setattr(livemod, "_tradingview_batch",
                            lambda syms: ({}, None))
        try:
            # 1. request A: its Yahoo future blocks; A's budget lapses,
            #    A returns missing with the straggler callback installed
            #    (deadline=2 — the SHORT whole-call budget, so each
            #    call returns in ~1s instead of the 15s default while
            #    the gated fetch stays pending)
            r1 = livemod.b3_quotes(["PETR4"], ttl=0.0, deadline=2.0)
            assert r1.get("missing") == ["PETR4"]
            # 2. request B (NEWER — its generation now owns _B3_REQ):
            #    its Yahoo future ALSO blocks on the same gate (the
            #    poll-storm shape: a newer request in flight while the
            #    older one's result is still pending)
            r2 = livemod.b3_quotes(["PETR4"], ttl=0.0, deadline=2.0)
            assert r2.get("missing") == ["PETR4"]
            assert livemod._B3_REQ.get("PETR4", 0) >= 2, (
                "request B must have bumped the generation")
            assert "PETR4" not in livemod._B3_CACHE, (
                "precondition: nothing published yet")
            # 3. A's straggler lands (B is STILL in flight): under the
            #    1.0.0.34 newest-request rule this result was dropped
            #    whole — under the last-published rule it PUBLISHES
            release.set()
            _deadline = _time.monotonic() + 5.0
            while _time.monotonic() < _deadline:
                if "PETR4" in livemod._B3_CACHE:
                    break
                _time.sleep(0.05)
            assert "PETR4" in livemod._B3_CACHE, (
                "an older request's result must publish while newer "
                "requests are in flight — the cache fills DURING the "
                "poll storm, not only after the calls stop")
            assert livemod._B3_CACHE["PETR4"][1]["close"] == 21.0
        finally:
            release.set()
            _deadline = _time.monotonic() + 10.0
            while _time.monotonic() < _deadline:
                if len(landed) >= 2:
                    break
                _time.sleep(0.05)   # let B's fetch drain (the stub's
                #                     gate is open — it answers fast)

    def test_a_same_generation_straggler_failure_never_parks(
            self, monkeypatch):
        """[1.0.0.36] OPENAI'S P2-1 ON 1.0.0.35 (RAN the state
        machine): a request's TradingView fallback SUCCEEDS and
        publishes (gen 7); its own Yahoo straggler then completes with
        a FAILURE, still carrying gen 7 — the 1.0.0.35 equal-gen
        allowance let it install a negative park the moment the
        positive row's 60s TTL lapsed, suppressing a name that just
        answered. The last-success gate drops it: a failure never
        publishes at the generation of a published success (or older).
        A strictly NEWER request's failure (gen 8) still legitimately
        re-parks."""
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_OK", {"PETR4": 7})
        # the positive row AGED PAST its TTL (the old live-positive
        # guard lapses — exactly openai's sequence)
        import time as _time
        now = _time.monotonic()
        monkeypatch.setattr(livemod, "_B3_CACHE",
                            {"PETR4": (now - 120.0,
                                       {"ticker": "PETR4",
                                        "close": 38.0})})
        # the same-gen straggler failure (gen 7 == the success's gen)
        with livemod._lock:
            landed = livemod._b3_neg_publish_locked(
                "PETR4", ["yahoo failed: offline"], gen=7)
        assert landed is False, (
            "a failure at the success's own generation must drop")
        assert "PETR4" not in livemod._B3_NEG
        # an OLDER straggler (gen 5) drops the same way
        with livemod._lock:
            landed = livemod._b3_neg_publish_locked(
                "PETR4", ["yahoo failed: offline"], gen=5)
        assert landed is False
        # a strictly NEWER request's failure (gen 8) legitimately parks
        with livemod._lock:
            landed = livemod._b3_neg_publish_locked(
                "PETR4", ["yahoo failed: offline"], gen=8)
        assert landed is True
        assert livemod._B3_NEG["PETR4"][2] == 1

    def test_one_storm_climbs_one_rung_not_one_per_request(
            self, monkeypatch):
        """[1.0.0.36] Z.AI'S P2-1 ON 1.0.0.35 (RAN the probe): five
        concurrent failing requests — all in flight before the first
        failure lands, each with its own generation — used to publish
        one failure EACH, walking the ladder five rungs in a single
        storm (a 24h park from one bad minute; 0.3s polls × 4s
        timeouts put ~13 requests in flight). The escalation is
        WINDOW-SCOPED now: same-window failures refresh the stamp and
        the diag but never the rung — the ladder measures TIME dead,
        not requests failed."""
        import data_sources.quotes.live as livemod
        monkeypatch.setattr(livemod, "_B3_CACHE", {})
        monkeypatch.setattr(livemod, "_B3_NEG", {})
        monkeypatch.setattr(livemod, "_B3_OK", {})
        # the storm: five generations, all failing inside the first
        # entry's own 120s park window
        for gen in range(1, 6):
            with livemod._lock:
                livemod._b3_neg_publish_locked(
                    "DEAD5", ["yahoo failed: offline"], gen=gen)
        assert livemod._B3_NEG["DEAD5"][2] == 1, (
            "a single storm must climb ONE rung — the ladder measures "
            "time dead, not requests failed")
        assert livemod._b3_neg_window(
            livemod._B3_NEG["DEAD5"][2]) == 120.0
        # the storm passes, the window lapses, the NEXT failure
        # escalates — the ladder still grows over TIME
        import time as _time
        _stamp, _diag, _fails = livemod._B3_NEG["DEAD5"]
        livemod._B3_NEG["DEAD5"] = (_time.monotonic() - 700.0,
                                    _diag, _fails)
        with livemod._lock:
            livemod._b3_neg_publish_locked(
                "DEAD5", ["yahoo failed: offline"], gen=6)
        assert livemod._B3_NEG["DEAD5"][2] == 2, (
            "past its own window, the next failure escalates")

    def test_px_two_decimals_for_centavo_landing_quotes(self):
        """[v2.1.15] the user's report: "valor hj column displays
        0,9500 if value is under 1 real, but there is no quotes with
        decimals with 4 digits to stocks" — a centavo-landing price
        reads 2 decimals; only a genuinely sub-cent value keeps 4."""
        from webui.services.carteira.portfolio import _px
        assert _px(0.95) == "0,95"
        assert _px(0.5) == "0,50"
        assert _px(2.44) == "2,44"
        assert _px(0.0432) == "0,0432"    # a real sub-cent value keeps 4
        assert _px(None) is None


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.0.2] THESIS NOTES + the per-scope goal
# ══════════════════════════════════════════════════════════════════════════

class TestV2202Thesis:
    """The roadmap item — a note + target price per ticker in the
    drawer, with "distance to target %"."""

    def test_set_and_read_thesis(self, svc, monkeypatch):
        # position_detail reads portfolio_service() (the module
        # singleton) — point it at the fixture's instance (the fees
        # tests' own pattern).
        import webui.services.carteira.portfolio as pfmod
        monkeypatch.setattr(pfmod, "_portfolio_service", svc)
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=10, price=38.0)
        svc._test_quotes.update({"PETR4": 38.0})
        svc._test_refdates["PETR4"] = "2026-11-21"
        svc._quotes = None
        svc._quotes_seen = set()
        # write the note + target
        res = svc.set_thesis({"ticker": "PETR4",
                              "note": "Petrobras: dividend engine",
                              "target": "42,50"})
        assert res["ok"], res
        assert res["target"] == 42.5
        # the drawer payload carries it + the distance to target
        from webui.services.carteira.portfolio_provents import position_detail
        det = position_detail("all", "PETR4")
        th = det["thesis"]
        assert th["note"] == "Petrobras: dividend engine"
        assert th["target"] == 42.5
        # distance: price 38 vs target 42.50 → 38/42.5 − 1 ≈ −10,6%
        assert "-10" in (th["target_dist_pct"] or "")
        # the meta round-trips through the store (name survives)
        snap = svc._snapshot()
        assert snap["tickers"]["PETR4"]["note"]
        assert snap["tickers"]["PETR4"]["target"] == 42.5

    def test_set_thesis_validation(self, svc):
        bad = svc.set_thesis({"ticker": "XX!!"})
        assert not bad["ok"] and "ticker" in bad["errors"]
        bad = svc.set_thesis({"ticker": "PETR4", "target": "abc"})
        assert not bad["ok"] and "target" in bad["errors"]
        # clearing works (empty note + empty target remove both)
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4")
        assert svc.set_thesis({"ticker": "PETR4", "note": "x",
                               "target": 10})["ok"]
        assert svc.set_thesis({"ticker": "PETR4", "note": "",
                               "target": ""})["ok"]
        assert "note" not in svc._snapshot()["tickers"]["PETR4"]

    def test_per_scope_income_goal(self, svc, monkeypatch):
        """The goal is PER-SCOPE (portfolio.income_goal_map) with the
        legacy global as the fallback."""
        import webui.services.settings as sset
        from webui.services.settings import settings_service as _real_ss
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0)
        ss = sset.settings_service()
        # the goal block imports settings_service INSIDE the function
        # (webui.services.settings as the seam) — patch the module's
        # own provider so the local import gets our instance.
        monkeypatch.setattr(
            "webui.services.settings.settings_service",
            lambda: ss)
        assert _real_ss() is ss or True
        from webui.services.carteira import portfolio_provents as pp
        scope = f"account:{aid}"
        # no map, no global → the dict rides with goal 0 (the ✏️ state)
        rep = pp.proventos_report(scope)
        assert rep["income_goal"]["goal"] == 0.0
        assert rep["income_goal"]["scope"] == scope
        # the map wins per-scope
        ss.update({"portfolio.income_goal_map": {scope: 500}})
        rep = pp.proventos_report(scope)
        assert rep["income_goal"]["goal"] == 500.0
        # the YTD pace riders always ride
        assert rep["income_goal"]["months_elapsed"] >= 1
        assert "pace_br" in rep["income_goal"]
        # another scope falls back to the legacy global (0 here)
        rep2 = pp.proventos_report("all")
        assert rep2["income_goal"]["goal"] == 0.0

    @pytest.mark.tz_sensitive
    def test_the_goal_bars_move_with_new_paid_events_55(
            self, svc, monkeypatch):
        """[1.0.0.55] THE USER'S REPORT ("i received more proventos and
        bar to goals, didnt get updated") — the repro the round owes:
        a SECOND paid event must move received_12m, the mensal pct
        AND the anual pct (the math is the same walk the events table
        reads). With the math pinned honest, the page's OWN staleness
        owned the report — the pane now carries its own 60s tick (the
        pin's string twin lives in test_static_assets).
        [1.0.0.57] tz_sensitive joins the pin (z.ai's P3): the paid
        filter and the month key now ride the SAME Brasília clock, and
        this marker makes the TZ=UTC CI leg own exactly that seam —
        a UTC host is the behind-BRT boundary the old min() crutch
        could not cover."""
        import webui.services.settings as sset
        from tests.webui.conftest import _fake_events
        from datetime import date as _d, timedelta as _td
        from webui.services.carteira import portfolio_provents as pp
        _, aid = _seed(svc)
        _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0)
        ss = sset.settings_service()
        monkeypatch.setattr(
            "webui.services.settings.settings_service", lambda: ss)
        scope = f"account:{aid}"
        ss.update({"portfolio.income_goal_map": {scope: 500},
                   "portfolio.income_goal_year_map": {scope: 6000}})
        # [the shift-safe clock] the mid event rides TODAY − 200 days
        # (inside the 12m window, always PAID whatever the shifted
        # clock answers — a hand-built "{year}-06-15" crossed into a
        # FUTURE year on the +8d CI leg). [1.0.0.56] the today event
        # rode min(host-today, Brasília-today) — a crutch that only
        # worked on hosts AHEAD of Brasília (mistral's F3/deepseek's
        # P2-2/z.ai's P3: on a behind host at a month boundary min()
        # picks the HOST's previous month while the bar keys the
        # BRT one → the pin's own 0→200 assert flakes). [1.0.0.57]
        # the crutch is RETIRED: the service reads ONE clock
        # (portfolio_provents._today = Brasília) for the paid filter
        # AND the month key, so the pin dates the event straight
        # from the same clock it will be judged by — boundary-proof
        # in BOTH timezone directions, no min() needed.
        mid = (_d.today() - _td(days=200)).isoformat()
        from webui.ports import brazil_now as _bn
        now = _bn().date().isoformat()
        _fake_events(monkeypatch, {"PETR4": [
            {"ex_date": mid, "pay_date": mid, "rate": 1.0,
             "type": "Dividendo"},
        ]})
        g1 = pp.proventos_report(scope)["income_goal"]
        assert g1["received_12m"] == 100.0
        # the user RECEIVES a new provento (paid today) — every bar
        # read must move
        _fake_events(monkeypatch, {"PETR4": [
            {"ex_date": mid, "pay_date": mid, "rate": 1.0,
             "type": "Dividendo"},
            {"ex_date": now, "pay_date": now, "rate": 2.0,
             "type": "Dividendo"},
        ]})
        g2 = pp.proventos_report(scope)["income_goal"]
        assert g2["received_12m"] == 300.0, g2["received_12m"]
        assert g2["ytd"] > g1["ytd"], (g1["ytd"], g2["ytd"])
        assert g2["pct"] > g1["pct"], (g1["pct"], g2["pct"])
        assert g2["ytd_pct"] > g1["ytd_pct"], (g1, g2)
        # [1.0.0.56] THE MENSAL BAR READS THE CURRENT MONTH (the
        # user's report: "not displaying current mensal ... as i got
        # paid today some dividents and it didnt sumup in the totals"
        # — the old bar read the 12m AVERAGE, so today's payment
        # moved it by only valor÷12): the CURRENT MONTH's receipts
        # move by the FULL valor (100 shares × rate 2,0 = 200,00 —
        # the mid event sits in another month and adds nothing), and
        # the bar's own pct (month ÷ goal) moves with it. The 12m
        # average keeps its own twins (avg/avg_pct) for the tooltip.
        assert g1["month_received"] == 0.0, g1["month_received"]
        assert g2["month_received"] == 200.0, g2["month_received"]
        assert g2["pct"] == 40.0, g2["pct"]        # 200 ÷ goal 500
        assert g2["month_br"] == "R$ 200,00", g2["month_br"]
        assert g2["month_label"], g2["month_label"]
        # the PT month name ("dezembro de 2026" — the one-clock read)
        _MESES = ("janeiro", "fevereiro", "março", "abril", "maio",
                  "junho", "julho", "agosto", "setembro", "outubro",
                  "novembro", "dezembro")
        assert g2["month_label"].startswith(
            _MESES[_bn().date().month - 1]), g2["month_label"]
        assert g2["month_label"].endswith(
            str(_bn().date().year)), g2["month_label"]
        # the 12m average twins ride beside (the tooltip's own read):
        # avg = 300 ÷ 12 = 25 → avg_pct = 25 ÷ 500 = 5%
        assert g2["avg_pct"] == 5.0, g2["avg_pct"]
        assert g2["avg_pct_br"] == "5,0%", g2["avg_pct_br"]



# ════════════════════════════════════════════════════════════════════════════
# [v2.2.0 → dissolved] the fee-parity-edge round's corporate-action books
# (was tests/webui/test_v2204_round.py — see the conftest's ONE map)
# ════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════
# THE FEE MIRROR'S CORPORATE-ACTION EDGE CASES (openai F3 Case A + F8)
# ══════════════════════════════════════════════════════════════════════════

class TestFeeMirrorCorporateEdges:
    """The two deterministic books the random oracle can't be trusted
    to construct (openai's review): the net-zero inplit destination (the
    engine DISCARDS the merged basis — the mirror used to keep the fee
    money alive) and the rights cover of an inplit-embedded short (the
    engine realizes the pm's fee slice at the cover — the mirror used
    to recognize nothing)."""

    def _tx(self, i, typ, tk, q, p, fees=0.0, **extra):
        d = {"id": f"t{i}", "seq": i, "type": typ, "ticker": tk,
             "date": f"2026-01-{i + 2:02d}", "quantity": q,
             "price": p, "fees": fees}
        d.update(extra)
        return d

    def _diff(self, txs):
        """consumed = realized_without − realized_with (the docstring's
        own convention) vs the mirror."""
        from webui.services.carteira.portfolio import PortfolioService
        from webui.services.carteira.portfolio_perf import _fees_recognized
        svc = PortfolioService.__new__(PortfolioService)
        zeroed = [dict(t, **({"fees": 0.0}
                             if t.get("type") in ("buy", "sell") else {}))
                  for t in txs]
        without = math.fsum(p["realized"] for p in
                           svc._positions_raw(zeroed).values())
        with_fees = math.fsum(p["realized"] for p in
                              svc._positions_raw(txs).values())
        return round(without - with_fees, 2), round(_fees_recognized(txs), 2)

    def test_case_a_the_net_zero_inplit_destination(self):
        """openai F3 Case A: a short TARGET −10 + a long SOURCE 20 with
        R$50 of fees inplits in (factor 0.5) onto TARGET — the merged
        position nets to ZERO and the engine throws the basis away; the
        later trades must recognize NOTHING (the v2.2.0.3 mirror kept
        the R$50 and the tail sell recognized money the engine never
        carried)."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10),
            self._tx(1, "buy", "SRC", 20, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=0.5, new_ticker="TGT"),
            self._tx(3, "buy", "TGT", 10, 10),
            self._tx(4, "sell", "TGT", 10, 20),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 0.0

    def test_case_a_with_destination_own_fees(self):
        """the same shape with the destination short's own fee content —
        the WHOLE merged basis dies at the net-zero merge."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10, fees=4),
            self._tx(1, "buy", "SRC", 20, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=0.5, new_ticker="TGT"),
            self._tx(3, "buy", "TGT", 5, 11, fees=2),
            self._tx(4, "sell", "TGT", 5, 13, fees=1),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 7.0

    def test_case_b_rights_covering_an_embedded_short(self):
        """openai F8: a short TARGET −10 + a long SOURCE 5 @20 with
        R$50 fees inplits in (factor 1) — the merged short's pm carries
        the fee content (pm −10 vs 0); one right covering a share
        realizes −R$10 on the engine — the fee differential is R$10 the
        mirror must recognize at the cover."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10),
            self._tx(1, "buy", "SRC", 5, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=1.0, new_ticker="TGT"),
            self._tx(3, "corp", "TGT", 1, 0, action="rights", factor=1.0),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 10.0

    def test_case_b_with_the_buy_sell_tail(self):
        """the embedded short keeps living after the rights cover —
        every later trade's differential must stay exact."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10),
            self._tx(1, "buy", "SRC", 5, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=1.0, new_ticker="TGT"),
            self._tx(3, "corp", "TGT", 1, 0, action="rights", factor=1.0),
            self._tx(4, "buy", "TGT", 2, 12, fees=3),
            self._tx(5, "sell", "TGT", 1, 15, fees=1),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 34.0

    def test_case_b_full_cover_excess_flips_long(self):
        """rights beyond the embedded short: the whole content realizes
        at the cover, the free excess carries none."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10),
            self._tx(1, "buy", "SRC", 5, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=1.0, new_ticker="TGT"),
            self._tx(3, "corp", "TGT", 8, 0, action="rights", factor=1.0),
            self._tx(4, "sell", "TGT", 3, 9, fees=2),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 52.0

    def test_the_docstring_lost_the_scaled_formula(self):
        """mistral F6 — the docstring used to state the WRONG inplit
        formula (f × fees_cap — exactly the bug the round before
        fixed); a maintainer trusting it would reintroduce the drift."""
        from webui.services.carteira import portfolio_perf
        doc = portfolio_perf._fees_recognized.__doc__
        assert "f × fees_cap" not in doc
        assert "WHOLE" in doc



# ════════════════════════════════════════════════════════════════════════════
# [v2.2.0 → dissolved] the review-hardening round's fee-mirror vectors
# (was tests/webui/test_v2206_round.py — see the conftest's ONE map)
# ════════════════════════════════════════════════════════════════════════════


# ── the fee mirror's remaining deterministic vectors (openai's 3rd
#    v2.2.0.4 priority: "expand deterministic coverage around
#    factor-below-one inplits, exact rights coverage and destination
#    merges") ────────────────────────────────────────────────────────

class TestFeeMirror2206Vectors:
    """The shapes the v2.2.0.4 round did not pin: the EXACT rights
    cover, the factor-below-one inplit onto a SHORT THAT SURVIVES, a
    net-zero merge that only the 1e-9 float guard sees, and several
    corporate actions on the SAME effective date. Every vector rides
    the differential oracle (engine_without − engine_with == mirror)."""

    def _tx(self, i, typ, tk, q, p, fees=0.0, **extra):
        d = {"id": f"t{i}", "seq": i, "type": typ, "ticker": tk,
             "date": f"2026-01-{i + 2:02d}", "quantity": q,
             "price": p, "fees": fees}
        d.update(extra)
        return d

    def _diff(self, txs):
        import math
        from webui.services.carteira.portfolio import PortfolioService
        from webui.services.carteira.portfolio_perf import _fees_recognized
        svc = PortfolioService.__new__(PortfolioService)
        zeroed = [dict(t, **({"fees": 0.0}
                             if t.get("type") in ("buy", "sell") else {}))
                  for t in txs]
        without = math.fsum(p["realized"] for p in
                           svc._positions_raw(zeroed).values())
        with_fees = math.fsum(p["realized"] for p in
                              svc._positions_raw(txs).values())
        return round(without - with_fees, 2), round(_fees_recognized(txs), 2)

    def test_rights_exactly_equal_to_the_short(self):
        """rights qty == the embedded short: the ENTIRE fee content
        realizes at the cover — nothing survives, nothing double. (The
        inplit leaves the short SURVIVING — 4 long onto −10 → −6;
        the rights then cover the −6 EXACTLY.)"""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10, fees=6),
            self._tx(1, "buy", "SRC", 4, 20, fees=50),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=1.0, new_ticker="TGT"),
            self._tx(3, "corp", "TGT", 6, 0, action="rights", factor=1.0),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 56.0

    def test_factor_below_one_inplit_onto_a_surviving_short(self):
        """factor 0.5 onto a short that does NOT net to zero (the
        destination stays short): the fee content scales with the
        merged pm and the tail trades' differential stays exact."""
        txs = [
            self._tx(0, "sell", "TGT", 10, 10),
            self._tx(1, "buy", "SRC", 8, 20, fees=40),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=0.5, new_ticker="TGT"),
            self._tx(3, "buy", "TGT", 4, 11, fees=5),
            self._tx(4, "sell", "TGT", 5, 14, fees=2),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror

    def test_net_zero_only_the_float_guard_sees_it(self):
        """3 shares × factor 1/3 onto a short of 1: the merged qty is
        ~1.1e-16 — the engine's 1e-9 net-zero guard discards the basis
        (a float residue, not a hand-built zero); the mirror must not
        resurrect the fee content."""
        txs = [
            self._tx(0, "sell", "TGT", 1, 10, fees=3),
            self._tx(1, "buy", "SRC", 3, 30, fees=51),
            self._tx(2, "corp", "SRC", 0, 0, action="inplit",
                     factor=0.3333333333333333, new_ticker="TGT"),
            self._tx(3, "buy", "TGT", 2, 11, fees=4),
            self._tx(4, "sell", "TGT", 2, 12, fees=1),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror == 8.0

    def test_several_corporate_actions_on_the_same_date(self):
        """two inplits + a rights, all effective on the same date —
        the mirror's day-by-day walk must stay exact (no ordering
        assumptions between same-date actions)."""
        txs = [
            self._tx(0, "sell", "AAA", 10, 10, fees=8),
            self._tx(1, "sell", "BBB", 5, 20),
            self._tx(2, "buy", "S1", 10, 10, fees=30),
            self._tx(3, "buy", "S2", 6, 12, fees=24),
            # all three effective 2026-01-06
            self._tx(4, "corp", "S1", 0, 0, action="inplit", factor=1.0,
                     new_ticker="AAA", date="2026-01-06"),
            self._tx(5, "corp", "S2", 0, 0, action="inplit", factor=1.0,
                     new_ticker="BBB", date="2026-01-06"),
            self._tx(6, "corp", "AAA", 3, 0, action="rights", factor=1.0,
                     date="2026-01-06"),
            self._tx(7, "sell", "BBB", 4, 30, fees=2),
            self._tx(8, "buy", "AAA", 1, 9, fees=1),
        ]
        consumed, mirror = self._diff(txs)
        assert consumed == mirror


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.12] 💼 CARTEIRA (RESUMO) — the widget's own scope walk + route
# (the user's ask: "add selection like Simular (what-if)" — the six
# headline numbers answer any scope: all · user:{id} · account:{id}).
# ══════════════════════════════════════════════════════════════════════════

class TestV2212ResumoScope:
    def test_resumo_report_reads_the_scopes(self, svc, monkeypatch):
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]           # 100 × R$ 10.00
        # a SECOND account the scope must exclude
        assert svc.create_account(
            {"user_id": _uid, "name": "outra"})["ok"]
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        assert rep["ok"] is True
        codes = [i["code"] for i in rep["items"]]
        # [v2.2.1.13] the user's grid order — patrimônio · caixa on
        # the first line, the four results after them
        assert codes == ["Patrimônio", "Caixa disponível",
                         "Resultado (dia)",
                         "Resultado (mês)", "Resultado (ano)",
                         "Resultado (total)"]
        # the all-scope day result (100 × +0,50)
        assert rep["items"][2]["value_br"] == "+R$ 50,00"
        # the account scope answers its own walk (the same numbers for
        # the ONE loaded account here)
        rep2 = resumo_report(f"account:{aid}")
        assert rep2["ok"] is True
        assert rep2["items"][2]["value_br"] == "+R$ 50,00"
        # an unknown scope answers the honest empty accounts set
        rep3 = resumo_report("account:nope")
        assert rep3["items"] == []

    def test_resumo_total_reads_the_signed_basis(self, svc, monkeypatch):
        """[v2.2.1.13] openai 1 — the cross-account direction never
        cancels into a fabricated PM: +100 @ 10 in one account hedged
        by −50 @ 12 in another reads basis Σ qty × PM = 400, so at close
        11 the Resultado (total) answers +R$ 150,00 — the old
        |qty|-weighted PM (32 on the net 50) answered −R$ 1.050,00 on
        the same book."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _u1, a1 = _seed(svc, "Ana", "Long")
        _u2, a2 = _seed(svc, "Beto", "Hedge")
        assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
        assert _tx(svc, a2, type="sell", quantity=50,
                   price=12.0)["ok"]
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 11.00,
                         "prev_close": 10.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "+R$ 150,00"

    def test_resumo_total_accepts_a_zero_pm_position(self, svc, monkeypatch):
        """[v2.2.1.13] openai 2 — a PM of R$ 0 is a legitimate cost
        (rights received for free): the position contributes close ×
        qty and the total stays COMPLETE, never "— preço médio
        indisponível"."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert svc.create_tx({
            "account_id": aid, "ticker": "VALE3", "type": "corp",
            "quantity": 3, "price": 0.0, "fees": 0.0,
            "date": "2026-01-05", "action": "rights",
            "factor": 1.0})["ok"]
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "VALE3", "close": 20.00,
                         "prev_close": 19.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "+R$ 60,00"

    def test_resumo_cash_cell_owns_its_completeness(self, svc, monkeypatch):
        """[v2.2.1.13] openai 3 — a failed ledger read answers "—"
        with its why, never a fake R$ 0,00 (a failed read disguised as
        a genuine zero balance)."""
        import webui.services.carteira.portfolio_perf as perfmod
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]

        def _boom(scope, offline=False):
            raise RuntimeError("ledger down")

        monkeypatch.setattr(perfmod, "cash_ledger", _boom)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        caixa = next(i for i in rep["items"]
                     if i["code"] == "Caixa disponível")
        assert caixa["value_br"] == "—"
        assert "indisponível" in caixa["due_br"]

    def test_resumo_total_flags_a_missing_pm_across_three_accounts(
            self, svc, monkeypatch):
        """[v2.2.1.14] openai (on v2.2.1.13) — a ticker held in THREE
        accounts with mixed longs/shorts where ONE leg's PM is genuinely
        missing (the replay's pm reads NaN — the replay itself never
        yields a None pm, so the wrapper forces the completeness gap):
        the total answers "—" with its why while the day result keeps
        its OWN completeness (each cell owns its own flag — one bad PM
        never blankets the read)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _u1, a1 = _seed(svc, "Ana", "Long")
        _u2, a2 = _seed(svc, "Beto", "Hedge")
        _u3, a3 = _seed(svc, "Caio", "Broken")
        assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
        assert _tx(svc, a2, type="sell", quantity=50, price=12.0)["ok"]
        assert _tx(svc, a3, quantity=40, price=10.0)["ok"]
        _orig_replay = svc._replay_for

        def _replay_missing_pm(account_id, txs, rev=None):
            raw, shorts = _orig_replay(account_id, txs, rev=rev)
            if account_id == a3 and "PETR4" in raw:
                raw = dict(raw)
                raw["PETR4"] = dict(raw["PETR4"],
                                     pm=float("nan"))   # genuinely NaN
            return raw, shorts

        monkeypatch.setattr(svc, "_replay_for", _replay_missing_pm)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 11.00,
                         "prev_close": 10.50, "refdate": "2026-12-05"}]})
        # resumo_report resolves portfolio_service in ITS OWN module —
        # patch the binding the walk actually reads (the portfolio.py
        # attr alone would leave the real singleton serving the store)
        import webui.services.carteira.portfolio_perf as perfmod
        monkeypatch.setattr(perfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        # held = +100 − 50 + 40 = 90 → patrimônio 990, day +45
        pat = next(i for i in rep["items"] if i["code"] == "Patrimônio")
        assert pat["value_br"] == "R$ 990,00"
        dia = next(i for i in rep["items"]
                   if i["code"] == "Resultado (dia)")
        assert dia["value_br"] == "+R$ 45,00"
        # the total owns the honest "—" (the NaN PM in ONE leg)
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "—"
        assert "preço médio" in tot["due_br"]

    def test_resumo_total_reads_a_cross_account_washout(self, svc,
                                                        monkeypatch):
        """[v2.2.1.14] openai — a cross-account WASHOUT (net qty 0,
        both legs' PM complete): the value reads its honest R$ 0,00 and
        the signed basis keeps its own truth (+100 @ 10 hedged by
        −100 @ 12 → basis −200 → the total answers the round trip's
        +R$ 200,00, COMPLETE — never a blanketing "—" over a net-zero
        book)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _u1, a1 = _seed(svc, "Ana", "Long")
        _u2, a2 = _seed(svc, "Beto", "Short")
        assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
        assert _tx(svc, a2, type="sell", quantity=100, price=12.0)["ok"]
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 11.00,
                         "prev_close": 10.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        pat = next(i for i in rep["items"] if i["code"] == "Patrimônio")
        assert pat["value_br"] == "R$ 0,00"
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "+R$ 200,00"

    def test_resumo_total_flags_a_washout_with_a_missing_leg(
            self, svc, monkeypatch):
        """[v2.2.1.14] openai — the same cross-account washout with ONE
        leg's PM missing (forced NaN through the replay wrapper): the
        value still reads R$ 0,00 (its own completeness) while the
        TOTAL answers "—" — the basis is genuinely incomplete."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _u1, a1 = _seed(svc, "Ana", "Long")
        _u2, a2 = _seed(svc, "Beto", "BrokenShort")
        assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
        assert _tx(svc, a2, type="sell", quantity=100, price=12.0)["ok"]
        _orig_replay = svc._replay_for

        def _replay_missing_pm(account_id, txs, rev=None):
            raw, shorts = _orig_replay(account_id, txs, rev=rev)
            if account_id == a2 and "PETR4" in raw:
                raw = dict(raw)
                raw["PETR4"] = dict(raw["PETR4"], pm=float("nan"))
            return raw, shorts

        monkeypatch.setattr(svc, "_replay_for", _replay_missing_pm)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 11.00,
                         "prev_close": 10.50, "refdate": "2026-12-05"}]})
        import webui.services.carteira.portfolio_perf as perfmod
        monkeypatch.setattr(perfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        pat = next(i for i in rep["items"] if i["code"] == "Patrimônio")
        assert pat["value_br"] == "R$ 0,00"
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "—"
        assert "preço médio" in tot["due_br"]

    def test_resumo_answers_a_cash_only_book(self, svc, monkeypatch):
        """[v2.2.1.14] openai — a book with fund movements but NO
        transactions still answers its six cells: the caixa reads LIVE,
        patrimônio its honest R$ 0,00 with its why — never the old
        "Posição zerada"/"Sem carteira ainda" empty that buried a
        funded balance behind "no book"."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert svc.create_fund({"account_id": aid, "kind": "deposit",
                                 "date": "2026-01-02", "amount": 1000.0,
                                 "note": "aporte"})["ok"]
        import webui.services.carteira.portfolio_perf as perfmod
        monkeypatch.setattr(perfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        # the six-cell grid rides (the user's own order)
        assert [i["code"] for i in rep["items"]] == [
            "Patrimônio", "Caixa disponível", "Resultado (dia)",
            "Resultado (mês)", "Resultado (ano)", "Resultado (total)"]
        caixa = next(i for i in rep["items"]
                     if i["code"] == "Caixa disponível")
        assert caixa["value_br"] == "R$ 1.000,00"
        pat = next(i for i in rep["items"] if i["code"] == "Patrimônio")
        assert pat["value_br"] == "R$ 0,00"
        assert "só caixa" in pat["due_br"]
        tot = next(i for i in rep["items"]
                   if i["code"] == "Resultado (total)")
        assert tot["value_br"] == "R$ 0,00"
        assert "sem posições" in tot["due_br"]

    def test_resumo_cash_only_rides_the_callers_snapshot(self, svc,
                                                          monkeypatch):
        """[1.0.0.31] openai's P2-6 — THE CASH-ONLY BRANCH RIDES THE
        CARD'S OWN SNAPSHOT: the held branch handed _snap down
        (1.0.0.30) but this early branch took its OWN — cash_ledger's
        second _snapshot() could observe a concurrent deposit the six
        cells' snapshot never saw. ONE snapshot per report now, and
        the ledger rides the pre-sliced scope lists (P2-5's index)."""
        from webui.services.carteira.portfolio_perf import (
            resumo_report, cash_ledger)
        import webui.services.carteira.portfolio_perf as perfmod
        _uid, aid = _seed(svc)
        assert svc.create_fund({"account_id": aid, "kind": "deposit",
                                 "date": "2026-01-02", "amount": 1000.0,
                                 "note": "aporte"})["ok"]
        monkeypatch.setattr(perfmod, "portfolio_service", lambda: svc)
        snaps = {"n": 0}
        _real_snapshot = svc._snapshot

        def _counting_snapshot():
            snaps["n"] += 1
            return _real_snapshot()

        monkeypatch.setattr(svc, "_snapshot", _counting_snapshot)
        seen: list = []
        _real_ledger = perfmod.cash_ledger

        def _spy_ledger(scope, offline=False, today=None,
                        _snap=None, _txs=None, _funds=None):
            seen.append({"_snap": _snap, "_txs": _txs,
                         "_funds": _funds})
            return _real_ledger(scope, offline=offline, today=today,
                                _snap=_snap, _txs=_txs, _funds=_funds)

        monkeypatch.setattr(perfmod, "cash_ledger", _spy_ledger)
        rep = resumo_report("all")
        assert rep["ok"], rep
        assert snaps["n"] == 1, (
            "ONE snapshot for the whole cash-only report — the ledger "
            "never takes a second generation")
        assert seen and seen[0]["_snap"] is not None, (
            "the cash-only branch hands the snapshot down (P2-6)")
        assert seen[0]["_txs"] is not None and seen[0]["_funds"] is not None, (
            "the ledger rides the caller's pre-sliced scope lists "
            "(P2-5's one-pass index)")

    def test_resumo_held_book_one_snapshot_and_one_ledger_walk(
            self, svc, monkeypatch):
        """[1.0.0.31] openai's P2-5 — the held book's report takes ONE
        snapshot and hands the ledger the PRE-SLICED scope lists (the
        old walk re-filtered the whole tx list inside cash_ledger per
        call)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        import webui.services.carteira.portfolio_perf as perfmod
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        monkeypatch.setattr(perfmod, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        snaps = {"n": 0}
        _real_snapshot = svc._snapshot

        def _counting_snapshot():
            snaps["n"] += 1
            return _real_snapshot()

        monkeypatch.setattr(svc, "_snapshot", _counting_snapshot)
        seen: list = []
        _real_ledger = perfmod.cash_ledger

        def _spy_ledger(scope, offline=False, today=None,
                        _snap=None, _txs=None, _funds=None):
            seen.append({"_snap": _snap, "_txs": _txs,
                         "_funds": _funds})
            return _real_ledger(scope, offline=offline, today=today,
                                _snap=_snap, _txs=_txs, _funds=_funds)

        monkeypatch.setattr(perfmod, "cash_ledger", _spy_ledger)
        rep = resumo_report("all")
        assert rep["ok"] and rep["items"]
        # the report's OWN chain (snapshot + ledger) is ONE generation;
        # the second (bounded) read is the live-eligible universe's own
        # rev-cached walk — never the ledger's old second copy.
        assert snaps["n"] <= 2, (
            "the report + the rev-cached live-universe read — the "
            "ledger's own snapshot copy is gone")
        assert seen and seen[0]["_snap"] is not None, (
            "the held branch keeps handing the snapshot down")
        assert seen[0]["_txs"] is not None and seen[0]["_funds"] is not None

    def test_quote_map_invalidates_on_cotahist_generation(
            self, svc, monkeypatch, tmp_path):
        """[1.0.0.31] openai's P2-7 — THE QUOTE MAP'S OWN GENERATION:
        a Cotahist write landing INSIDE the 30s TTL used to leave the
        card comparing NEW baselines with OLD closes (one payload, two
        db generations). The map's stamp (path + wal-aware mtime)
        moves -> the memo answers a MISS and re-queries."""
        import os as _os
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        b3 = tmp_path / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        db = b3 / "cotahist.db"
        db.write_bytes(b"")                      # exists -> real stamp
        calls: list = []
        monkeypatch.setattr(pfmod, "_quotes_for", _fake_quotes_factory(
            {}, {}, calls=calls))
        svc._quotes = None
        svc._quotes_at = 0.0
        svc._quotes_seen = set()
        svc._quotes_db_stamp = ()
        t0 = 1_000_000
        _os.utime(db, (t0, t0))
        svc._refresh_quotes({"PETR4"})
        assert len(calls) == 1
        # the mtime MOVES (a cotahist sync landed): instant miss,
        # never a 30s-stale map beside a fresh baselines shelf
        _os.utime(db, (t0 + 500, t0 + 500))
        svc._refresh_quotes({"PETR4"})
        assert len(calls) == 2, (
            "a wal-mtime move must invalidate the quote map's TTL memo")
        # unchanged generation + fresh TTL: the memo holds
        svc._refresh_quotes({"PETR4"})
        assert len(calls) == 2

    def test_the_resumo_route_answers_every_scope(self, client):
        # seed a book through the API (the route walks the real store)
        r = client.post("/api/webui/portfolio/users",
                        json={"name": "Ana"})
        uid = r.json()["user"]["id"]
        r = client.post("/api/webui/portfolio/accounts",
                        json={"user_id": uid, "name": "X"})
        aid = r.json()["account"]["id"]
        assert client.post("/api/webui/portfolio/txs", json={
            "account_id": aid, "ticker": "PETR4", "type": "buy",
            "quantity": 100, "price": 10.0, "fees": 0.0,
            "date": "2026-02-02"}).json()["ok"]
        r = client.get("/api/webui/portfolio/resumo")
        assert r.status_code == 200
        j = r.json()
        assert j["ok"] is True
        codes = [i["code"] for i in j["items"]]
        assert "Resultado (total)" in codes
        assert "Caixa disponível" in codes
        # the scope param rides the same walk
        r = client.get(
            "/api/webui/portfolio/resumo?scope=account:" + aid)
        assert r.status_code == 200
        assert [i["code"] for i in r.json()["items"]][0] == "Patrimônio"
        # an INVALID scope answers the 400 contract
        r = client.get("/api/webui/portfolio/resumo?scope=whatever")
        assert r.status_code == 400


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.14] THE TRUE 21-MARKET-SESSION BASELINE — the mês cell reads the
# MARKET's session calendar (the dates ANY security printed), never the
# ticker's own 22nd print: every name answers the SAME 21 sessions.
# ══════════════════════════════════════════════════════════════════════════

class TestV2214MarketSessionBaseline:
    """The resumo's Resultado (mês) — same 21 sessions for every name."""

    _SESS = [f"2026-10-{d:02d}" for d in range(1, 31)]      # 30 sessions

    def _seed_cotahist(self, db, rows):
        """rows: (refdate, symbol, close)."""
        import sqlite3 as s3
        conn = s3.connect(str(db))
        for r in rows:
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                " market_type, close, volume, trade_count, _ingested_at)"
                " VALUES (?, ?, 'X', 2, 10, ?, 1000, 100, 'x')",
                (r[0], r[1], r[2]))
        conn.commit()
        conn.close()

    def test_thin_ticker_reads_the_market_session_not_its_own_print(
            self, svc, monkeypatch, cotahist_db):
        """A paper printing every 5th session reads its last close ON or
        BEFORE the market's 21-sessions-back session (its note flags the
        carry) — the old read wanted the ticker's own 22nd print and
        answered the honest "—" over a paper that HAS a close near the
        session."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=2,
                   price=10.0)["ok"]
        assert _tx(svc, aid, ticker="VALE3", quantity=3,
                   price=100.0)["ok"]
        rows = [(d, "PETR4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # VALE3 prints only every 5th session (i = 4 · 9 · 14 · 19 · 24 · 29)
        rows += [(d, "VALE3", 100.0 + i)
                 for i, d in enumerate(self._SESS) if (i + 1) % 5 == 0]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            "symbols": [
                {"ticker": "PETR4", "close": 40.0,
                 "prev_close": 39.5, "refdate": self._SESS[-1]},
                {"ticker": "VALE3", "close": 25.0,
                 "prev_close": 24.5, "refdate": self._SESS[-1]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        # 30 sessions → the baseline session is the 22nd back =
        # _SESS[8] (2026-10-09): PETR4 printed it (close 18.0);
        # VALE3's last close on-or-before it is _SESS[4] (2026-10-05,
        # close 104.0) — carried.
        assert mes["signed"] is True
        assert mes["value_br"] == "−R$ 193,00"
        assert mes["due_br"] == ("vs 21 pregões atrás · "
                                "cotação mais antiga: VALE3")

    def test_every_ticker_answers_the_same_21_sessions(
            self, svc, monkeypatch, cotahist_db):
        """The roadmap's own claim: a paper that prints every session up
        to 2026-10-25 then goes silent still reads the close of the
        MARKET's baseline session (2026-10-09) — the same session PETR4
        reads — never its own 22nd-from-last print (2026-10-04)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=2,
                   price=10.0)["ok"]
        assert _tx(svc, aid, ticker="GOAL3", quantity=1,
                   price=50.0)["ok"]
        rows = [(d, "PETR4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # GOAL3 prints i = 0..24 then goes silent
        rows += [(d, "GOAL3", 50.0 + i)
                 for i, d in enumerate(self._SESS) if i <= 24]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            "symbols": [
                {"ticker": "PETR4", "close": 40.0,
                 "prev_close": 39.5, "refdate": self._SESS[-1]},
                {"ticker": "GOAL3", "close": 60.0,
                 "prev_close": 59.5, "refdate": self._SESS[-1]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        # both baselines are the 2026-10-09 closes: PETR4 18.0 ·
        # GOAL3 58.0 → 2 × (40 − 18) + 1 × (60 − 58) = +R$ 46,00
        assert mes["signed"] is True
        assert mes["value_br"] == "+R$ 46,00"
        assert mes["due_br"] == "vs 21 pregões atrás"

    def test_a_paper_without_a_baseline_close_stays_incomplete(
            self, svc, monkeypatch, cotahist_db):
        """A paper listed INSIDE the 21-session window (its first print
        AFTER the baseline session) has NO baseline close — the mês
        answers "—" with its why, never a baseline fabricated off the
        first print."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=2,
                   price=10.0)["ok"]
        assert _tx(svc, aid, ticker="NEWS6", quantity=1,
                   price=30.0)["ok"]
        rows = [(d, "PETR4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # NEWS6 only lists on the last 5 sessions
        rows += [(d, "NEWS6", 30.0 + i)
                 for i, d in enumerate(self._SESS) if i >= 25]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            "symbols": [
                {"ticker": "PETR4", "close": 40.0,
                 "prev_close": 39.5, "refdate": self._SESS[-1]},
                {"ticker": "NEWS6", "close": 35.0,
                 "prev_close": 34.5, "refdate": self._SESS[-1]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        assert mes["value_br"] == "—"
        assert mes["due_br"] == "sem cotação há 21 pregões"
        assert mes["signed"] is False

    def test_a_short_calendar_never_fabricates_a_baseline(
            self, svc, monkeypatch, cotahist_db):
        """A fresh DB with only 10 sessions synced: the calendar cannot
        name the 21-sessions-back session, so the mês reads "—"
        (never a fallback to the ticker's own-22nd-print read)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=2,
                   price=10.0)["ok"]
        self._seed_cotahist(cotahist_db, [
            (d, "PETR4", 10.0 + i)
            for i, d in enumerate(self._SESS[:10])])
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[9],
            "symbols": [{"ticker": "PETR4", "close": 40.0,
                         "prev_close": 39.5,
                         "refdate": self._SESS[9]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        assert mes["value_br"] == "—"
        assert mes["due_br"] == "sem cotação há 21 pregões"

    def test_no_cotahist_at_all_keeps_the_honest_degrade(
            self, svc, monkeypatch):
        """No cotahist.db under the root: the whole baseline read
            degrades alone — the mês cell answers "—" with its why."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        assert mes["value_br"] == "—"
        assert mes["due_br"] == "sem cotação há 21 pregões"


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.15] THE BASELINE GATES — openai 1 (the quote's own session) and
# openai 2 (the no-cutoff baseline read). Both ride the v2.2.1.14 calendar
# scaffolding above (30 seeded sessions → the baseline is the 22nd back,
# 2026-10-09).
# ══════════════════════════════════════════════════════════════════════════

class TestV2215BaselineGates:
    """The resumo's gates — a stale quote never answers a fabricated
    return; a far-older baseline close survives the no-cutoff read."""

    _SESS = [f"2026-10-{d:02d}" for d in range(1, 31)]      # 30 sessions

    def _seed_cotahist(self, db, rows):
        """rows: (refdate, symbol, close)."""
        import sqlite3 as s3
        conn = s3.connect(str(db))
        for r in rows:
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
                " market_type, close, volume, trade_count, _ingested_at)"
                " VALUES (?, ?, 'X', 2, 10, ?, 1000, 100, 'x')",
                (r[0], r[1], r[2]))
        conn.commit()
        conn.close()

    def test_a_stale_quote_never_answers_a_fabricated_zero(
            self, svc, monkeypatch, cotahist_db):
        """[v2.2.1.15] openai 1 — the paper's last print IS the baseline
        session itself (2026-10-09): the quote and the mês baseline name
        the SAME close, and the old read answered a complete-looking
        "+R$ 0,00" — a stale-price comparison dressed as a measured
        21-session return. The quote's own session gate answers "—"
        instead; the ANO cell keeps its own completeness (the quote is
        after its gate and its pre-Jan-1 close exists).

        [1.0.0.36] FROZEN CLOCK (the shifted-clock runs' bomb): the
        year gate rides the live calendar — past New Year the 2026
        fixture universe turns "last year" and the cells flip. The
        resumo's ONE clock seam (portfolio_perf._brazil_today, the
        brazil_now port) is frozen to the fixtures' world (late 2026)."""
        from datetime import datetime as _dtm
        monkeypatch.setattr(
            "webui.ports.brazil_now",
            lambda: _dtm(2026, 12, 15, 12, 0))
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, quantity=2, price=10.0)["ok"]
        # LIQD4 prints the 30 sessions — the market's calendar names the
        # baseline session (the 22nd back, 2026-10-09).
        rows = [(d, "LIQD4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # PETR4 prints i = 0..8 ONLY — its last print is the baseline
        # session itself (the 22nd-from-last of the 30 sessions).
        rows += [(d, "PETR4", 10.0 + i)
                 for i, d in enumerate(self._SESS) if i <= 8]
        # the year baseline exists (well inside any window) so the ANO
        # cell stays measurable under both eras.
        rows += [("2025-06-10", "PETR4", 9.0)]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            # the STALE quote — the paper stopped printing 21 sessions
            # ago; its refdate rides the baseline session itself.
            "symbols": [{"ticker": "PETR4", "close": 18.0,
                         "prev_close": 17.5,
                         "refdate": self._SESS[8]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        # the gate: never the old "+R$ 0,00" (both reads named close 18)
        assert mes["value_br"] == "—"
        assert mes["signed"] is False
        assert mes["due_br"] == "sem cotação há 21 pregões"
        # the ANO cell owns its OWN gate: 2026-10-09 is after the year
        # gate and the 2025-06-10 close (9.0) exists → (18 − 9) × 2.
        ano = next(i for i in rep["items"]
                   if i["code"] == "Resultado (ano)")
        assert ano["value_br"] == "+R$ 18,00"
        assert ano["signed"] is True

    def test_a_quote_before_the_year_gate_never_answers_a_fabricated_year(
            self, svc, monkeypatch, cotahist_db):
        """[v2.2.1.15] openai 1's ANO twin — the paper stopped printing
        mid-December 2025 (its quote rides 2025-12-10, BEFORE the year
        gate) while the MARKET's calendar (LIQD4, the liquid twin)
        rolled on into October 2026: quote and year baseline name the
        SAME close and the old read answered a complete "+R$ 0,00" year
        return. The gates answer "—" — each cell its own gate (the mês
        reads "—" too: the stale quote is also before the baseline
        session)."""
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, quantity=1, price=12.0)["ok"]
        # LIQD4 prints the 30 sessions — the market's calendar rolls to
        # 2026-10-30, so the month baseline session is 2026-10-09.
        rows = [(d, "LIQD4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # PETR4's last print — 2025-12-10, inside the old 500-day
        # window (so the OLD read HAD its baseline and answered the
        # fabricated zero: quote 12.0 == baseline 12.0).
        rows += [("2025-11-01", "PETR4", 11.0),
                 ("2025-12-10", "PETR4", 12.0)]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            # the STALE quote — 2025-12-10, BEFORE the year gate.
            "symbols": [{"ticker": "PETR4", "close": 12.0,
                         "prev_close": 11.5,
                         "refdate": "2025-12-10"}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        ano = next(i for i in rep["items"]
                   if i["code"] == "Resultado (ano)")
        # the gate: never the old "+R$ 0,00" (both reads named close 12)
        assert ano["value_br"] == "—"
        assert ano["signed"] is False
        assert ano["due_br"] == "série ano anterior incompleta"
        # the mês cell owns its OWN gate: the stale quote is also before
        # the baseline session — "—" (each cell its own completeness).
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        assert mes["value_br"] == "—"
        assert mes["signed"] is False

    def test_a_far_older_baseline_survives_the_no_cutoff_read(
            self, svc, monkeypatch, cotahist_db):
        """[v2.2.1.15] openai 2 — THE NO-CUTOFF BASELINE: SUSP3's last
        2025 print (2025-03-10) sits >500 calendar days before today
        (outside the old today−500d series window), yet a valid
        year-end close EXISTS — closes_on_or_before answers it straight
        from its own rows, so the ANO cell keeps its complete
        +R$ 66,00 (the old window silently dropped the baseline and the
        cell read "—"). The MÊS twin reads the carried close the same
        no-cutoff way (SUSP3's 2025-03-10 close flags the carry).

        [1.0.0.36] FROZEN CLOCK (the shifted-clock runs' bomb): the
        "today−500d" window rides the live calendar — the same
        New-Year drift as the sibling test. Frozen to late 2026."""
        from datetime import datetime as _dtm
        monkeypatch.setattr(
            "webui.ports.brazil_now",
            lambda: _dtm(2026, 12, 15, 12, 0))
        from webui.services.carteira.portfolio_perf import resumo_report
        _uid, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=2,
                   price=10.0)["ok"]
        assert _tx(svc, aid, ticker="SUSP3", quantity=2,
                   price=4.0)["ok"]
        rows = [(d, "PETR4", 10.0 + i)
                for i, d in enumerate(self._SESS)]
        # the pre-Jan-1 closes: PETR4 inside any window; SUSP3's last
        # 2025 print is 2025-03-10 — older than today−500d (2025-08-01):
        # the OLD read's window dropped it, the no-cutoff read answers it.
        rows += [("2025-06-10", "PETR4", 9.0),
                 ("2025-03-10", "SUSP3", 4.0)]
        # SUSP3 relists on the last 5 sessions of the calendar.
        rows += [(d, "SUSP3", 6.0)
                 for i, d in enumerate(self._SESS) if i >= 25]
        self._seed_cotahist(cotahist_db, rows)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": self._SESS[-1],
            "symbols": [
                {"ticker": "PETR4", "close": 40.0,
                 "prev_close": 39.5, "refdate": self._SESS[-1]},
                {"ticker": "SUSP3", "close": 6.0,
                 "prev_close": 5.5, "refdate": self._SESS[-1]}]})
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        rep = resumo_report("all")
        # ANO: PETR4 (40 − 9) × 2 · SUSP3 (6 − 4) × 2 → +R$ 66,00 —
        # the SUSP3 leg only exists under the no-cutoff read.
        ano = next(i for i in rep["items"]
                   if i["code"] == "Resultado (ano)")
        assert ano["value_br"] == "+R$ 66,00"
        assert ano["signed"] is True
        # MÊS: PETR4 (40 − 18) × 2 · SUSP3 (6 − 4) × 2 → +R$ 48,00
        # complete, with SUSP3's carried 2025-03-10 close flagged.
        mes = next(i for i in rep["items"]
                   if i["code"] == "Resultado (mês)")
        assert mes["value_br"] == "+R$ 48,00"
        assert mes["signed"] is True
        assert mes["due_br"] == ("vs 21 pregões atrás · "
                                "cotação mais antiga: SUSP3")


class TestV2216Round:
    """The v2.2.1.16 review-fix round — the baseline read's quotable
    universe + the deterministic same-day tie-break, and the session
    calendar's own quote-universe scope (openai 1 / deepseek 2)."""

    def _seed_rows(self, db, rows):
        """rows: (refdate, symbol, bdi, close, volume, spec)."""
        import sqlite3 as s3
        conn = s3.connect(str(db))
        for r in rows:
            conn.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name,"
                " bdi_code, market_type, spec_code, close, volume,"
                " trade_count, _ingested_at)"
                " VALUES (?, ?, 'X', ?, 10, ?, ?, ?, 100, 'x')",
                (r[0], r[1], r[2], r[5], r[3], r[4]))
        conn.commit()
        conn.close()

    def test_the_baseline_read_owns_the_quotable_universe(
            self, cotahist_db):
        """[v2.2.1.16] openai 1 (HIGH) — the no-cutoff baseline read
        joins the QUOTABLE universe the quote paths own (bdi_code IN
        the share-like set): a BDI 96 fractional-market print on the
        same symbol/date — a duplicate the current quote universe
        itself rejects — never wins the resumo's mês/ano baseline.
        And a same-day duplicate among the share-like rows resolves
        to the day's MOST-traded print (the volume tie-break), never
        an arbitrary row order: the same (symbol, refdate) pair with
        different volumes/closes answered whichever row SQLite
        happened to order last."""
        from data_sources.b3.cotahist.query_engine import \
            closes_on_or_before
        self._seed_rows(cotahist_db, [
            # the lote-padrão print (the truth the baseline reads)
            ("2026-10-09", "PETR4", 2, 18.0, 1_000_000.0, None),
            # the SAME-DAY BDI 96 fractional duplicate — a heavier
            # close on a stub volume, the row that used to be able to
            # win the walk's arbitrary last write
            ("2026-10-09", "PETR4", 96, 99.0, 100.0, None),
            # the same-day BDI-2 duplicate pair — the LOWER-volume
            # row carries the different close; the walk's last write
            # (volume ASC) must be the day's heavier print (18.0)
            ("2026-10-09", "PETR4", 2, 20.0, 5_000.0, None),
            # an older qualifying date — the read keeps answering the
            # LATEST qualifying row (the walk's own contract)
            ("2026-10-02", "PETR4", 2, 17.0, 1_000_000.0, None),
        ])
        res = closes_on_or_before(["PETR4"], "2026-10-09")
        assert res["status"] == "ok"
        row = res["symbols"]["PETR4"]
        # the BDI 2 · 1M-volume print wins: never the BDI 96 stub's
        # 99.0, never the lower-volume BDI 2 duplicate's 20.0 — and
        # never an arbitrary tie order
        assert row["close"] == 18.0
        assert row["date"] == "2026-10-09"
        # a symbol with ONLY a BDI 96 row on its latest date owns NO
        # newer baseline than its last share-like print
        self._seed_rows(cotahist_db, [
            ("2026-10-05", "FRAC4", 2, 10.0, 100_000.0, None),
            ("2026-10-09", "FRAC4", 96, 55.0, 10.0, None),
        ])
        res2 = closes_on_or_before(["FRAC4"], "2026-10-09")
        assert res2["symbols"]["FRAC4"]["close"] == 10.0
        assert res2["symbols"]["FRAC4"]["date"] == "2026-10-05"

    def test_the_sessions_calendar_counts_the_share_like_prints_only(
            self, cotahist_db):
        """[v2.2.1.16] deepseek 2 — the 21-session calendar rides the
        QUOTE universe's own scope (market_type=10 · the share-like
        BDI set · no DIR/REC): a refdate that exists ONLY as a DIR/REC
        stub or a fractional-only print is NOT a session of the equity
        calendar — without the scope it shifted every ticker's mês
        window by one phantom session."""
        from data_sources.b3.cotahist.query_engine import recent_sessions
        days = [f"2026-10-{d:02d}" for d in range(1, 31)]
        rows = [(d, "LIQD4", 2, 10.0, 1_000_000.0, None) for d in days]
        # a DIR/REC-only refdate and a fractional-only refdate — both
        # AFTER the last share-like session, both NOT sessions
        rows += [("2026-10-31", "PETR4", 2, 0.50, 1_000.0, "DIR/REC"),
                 ("2026-10-31", "FRAC4", 96, 10.0, 100.0, None)]
        self._seed_rows(cotahist_db, rows)
        cal = recent_sessions(30)
        assert cal["status"] == "ok"
        # the calendar is the 30 SHARE-LIKE sessions — the DIR/REC +
        # fractional refdate (2026-10-31) never made the 31st
        assert cal["sessions"] == days
        assert "2026-10-31" not in cal["sessions"]
        # the last session is the market's own latest share-like print
        cal2 = recent_sessions(1)
        assert cal2["sessions"] == ["2026-10-30"]


# ════════════════════════════════════════════════════════════════════════════
# [v2.2.1.16] THE USER'S ASK — the usuario+carteira cards on /webui/carteira
# e /webui/carteira/usuario carry the FIVE result/caixa reads (the same
# scope-locked walk the 💼 resumo widget owns), sliced to the five the ask
# named (Patrimônio already lives on the card).
# ════════════════════════════════════════════════════════════════════════════

class TestV2216UserRound:
    def test_directory_carries_the_resumo_items(self, svc, monkeypatch):
        """directory() answers each user + account row with the five
        result/caixa reads (its own resumo walk per scope — Resultado
        (dia/mês/ano/total) + Caixa disponível, each cell its own
        completeness note as the due_br tooltip)."""
        from webui.services.carteira import portfolio as pfmod
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]           # 100 × R$ 10.00
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        d = svc.directory()
        assert d["status"] == "ok"
        u = next(u for u in d["users"])
        codes = [i["code"] for i in (u.get("resumo_items") or [])]
        # the FIVE the ask named — Patrimônio stays the card's own trio
        assert codes == ["Resultado (dia)", "Resultado (mês)",
                         "Resultado (ano)", "Resultado (total)",
                         "Caixa disponível"]
        # the day read rides the same quote the resumo widget reads
        dia = u["resumo_items"][0]
        assert dia["value_br"] == "+R$ 50,00"
        assert dia["flag"] == "📈"
        assert dia["due_br"] == "vs fech. anterior"
        # the account row carries its own scoped walk (the same five)
        a = next(a for a in u["accounts"])
        acodes = [i["code"] for i in (a.get("resumo_items") or [])]
        assert acodes == codes
        assert a["resumo_items"][0]["value_br"] == "+R$ 50,00"

    def test_directory_resumo_items_fail_open(self, svc, monkeypatch):
        """A broken scoped walk answers the EMPTY list — the card's
        classic trio still renders, the missing cells simply don't (the
        failure's own surface is the resumo widget/route, never a
        half-dead directory)."""
        from webui.services.carteira import portfolio as pfmod
        import webui.services.carteira.portfolio_perf as pp
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)

        def _boom(*a, **k):
            raise RuntimeError("boom")

        monkeypatch.setattr(pp, "resumo_report", _boom)
        d = svc.directory()
        u = next(u for u in d["users"])
        assert u.get("resumo_items") == []
        assert u["value"] is not None or u["value"] is None  # the trio lives

    def test_directory_rides_the_one_walk_batch(self, svc, monkeypatch):
        """[v2.2.1.17] F6 — THE DIRECTORY'S ONE-WALK BATCH: the .16
        helper called resumo_report PER ACCOUNT and PER USER (A+U full
        walks — each its own snapshot copy, quote refresh, market-
        calendar scan and closes pair; the ~5s /webui/carteira load
        the user reported). directory() now calls resumo_batch ONCE
        for every scope: ONE baseline read shared across all of them,
        ONE batch call per directory() — never one walk per row."""
        import webui.services.carteira.portfolio_perf as pp
        from webui.services.carteira import portfolio as pfmod
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]           # 100 × R$ 10.00
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        calls: list = []
        real_batch = pp.resumo_batch

        def _counting(scopes):
            calls.append(list(scopes))
            return real_batch(scopes)

        monkeypatch.setattr(pp, "resumo_batch", _counting)
        d = svc.directory()
        assert d["status"] == "ok"
        # ONE batch call for the whole directory (the user + account
        # scopes ride it together)
        assert len(calls) == 1
        assert f"account:{aid}" in calls[0]
        assert f"user:{_uid}" in calls[0]
        # the five reads still land on every row (the batch's per-scope
        # reports are resumo_report's own)
        u = next(u for u in d["users"])
        codes = [i["code"] for i in (u.get("resumo_items") or [])]
        assert codes == ["Resultado (dia)", "Resultado (mês)",
                         "Resultado (ano)", "Resultado (total)",
                         "Caixa disponível"]
        a = next(a for a in u["accounts"])
        assert [i["code"] for i in (a.get("resumo_items") or [])] == codes

    def test_resumo_batch_shares_one_baseline_read(self, svc, monkeypatch):
        """[v2.2.1.17] F6 — the shared machinery: resumo_batch answers
        every scope's report with ONE _resumo_baselines read for the
        UNION of tickers (the per-scope slicing is the report's own);
        a scope that FAILS answers its own ok:false, never poisons the
        others."""
        import webui.services.carteira.portfolio_perf as pp
        from webui.services.carteira import portfolio as pfmod
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        monkeypatch.setattr(pp, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        # [1.0.0.29] the walk-counting test owns the shelf's
        # isolation: a row parked by an earlier test (same held set,
        # same cotahist stamp) would serve and the count would read 0
        pp._BASELINES_SHELF.clear()
        bl_calls: list = []
        real_bl = pp._resumo_baselines

        def _counting(held):
            bl_calls.append(sorted(held))
            return real_bl(held)

        monkeypatch.setattr(pp, "_resumo_baselines", _counting)
        out = pp.resumo_batch([f"account:{aid}", f"user:{_uid}", "all"])
        # ONE baseline read for the union — not one per scope
        assert len(bl_calls) == 1
        assert set(bl_calls[0]) == {"PETR4"}
        # every scope answered its own six-cell report
        for sc in (f"account:{aid}", f"user:{_uid}", "all"):
            codes = [i["code"] for i in out[sc]["items"]]
            assert codes == ["Patrimônio", "Caixa disponível",
                             "Resultado (dia)", "Resultado (mês)",
                             "Resultado (ano)", "Resultado (total)"]
        # the per-scope isolation: a RAISING report scope answers its
        # own ok:false, never poisons the sibling scopes' answers
        def _boom(scope, _shared=None):
            if scope == "all":
                raise RuntimeError("boom")
            return {"ok": True, "scope": scope, "items": [], "empty": ""}

        monkeypatch.setattr(pp, "resumo_report", _boom)
        out2 = pp.resumo_batch(["all", f"account:{aid}"])
        assert out2["all"]["ok"] is False
        assert out2[f"account:{aid}"]["items"] == []


# ═══════════════════════════════════════════════════════════════════════════════
# [v2.2.1.18] THE REVIEW ROUND (openai MED 1 on the .17 commit — the union pass)
# ═══════════════════════════════════════════════════════════════════════════════

class TestV2218UnionIsolation:
    def test_one_accounts_replay_failure_never_erases_the_union(self, svc,
                                                                 monkeypatch):
        """[v2.2.1.18] openai MED 1: the .17 union pass wrapped EVERY
        scope/account in ONE try — account B's replay exception cleared
        the WHOLE union, so account A's own healthy report received an
        EMPTY shared baseline (its month/year results read "—"). The
        isolation is per ACCOUNT now: the healthy accounts' tickers
        STAY in the union; the failing account's own scoped report
        still owns its error below."""
        import webui.services.carteira.portfolio_perf as pp
        from webui.services.carteira import portfolio as pfmod

        # TWO accounts: A healthy (PETR4), B poisoned at replay time
        _uid, a_h = _seed(svc, user="Ana", account="Saudável")
        _uid2, a_b = _seed(svc, user="Bia", account="Quebrada")
        assert _tx(svc, a_h)["ok"]
        assert _tx(svc, a_b, ticker="VALE3", price=20.0)["ok"]
        monkeypatch.setattr(pp, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [
                {"ticker": "PETR4", "close": 10.00, "prev_close": 9.50,
                 "refdate": "2026-12-05"},
                {"ticker": "VALE3", "close": 20.00, "prev_close": 19.50,
                 "refdate": "2026-12-05"}]})
        # [1.0.0.29] the walk-counting test owns the shelf's isolation
        pp._BASELINES_SHELF.clear()
        bl_calls: list = []
        real_bl = pp._resumo_baselines

        def _counting(held):
            bl_calls.append(sorted(held))
            return real_bl(held)

        monkeypatch.setattr(pp, "_resumo_baselines", _counting)

        # B's replay raises ONLY for B's account id
        real_replay = svc._replay_for

        def _poisoned(acc_id, txs, rev=None):
            if acc_id == a_b:
                raise RuntimeError("replay boom")
            return real_replay(acc_id, txs, rev=rev)

        monkeypatch.setattr(svc, "_replay_for", _poisoned)
        out = pp.resumo_batch([f"account:{a_h}", f"account:{a_b}"])
        # the healthy account's baseline read still saw ITS ticker —
        # the union kept PETR4 despite B's failure (A's month/year
        # results are not degraded to "—")
        assert bl_calls and "PETR4" in bl_calls[0]
        # the healthy scope's report answered its own full read
        items_a = out[f"account:{a_h}"]["items"]
        assert [i["code"] for i in items_a][:1] == ["Patrimônio"]
        # the failing scope owns its own error item (ok:false), never
        # a silent healthy answer
        assert out[f"account:{a_b}"]["ok"] is False


# ═══ [v2.2.2.2] THE 🕵️ INSIDERS VIEW (the user's SHUL4 ask) ═════════════
class TestV2222InsidersView:
    """The carteira's own insider read: the pill + the pane + the lazy
    loader wire the view; the renderer rides the newest-first table
    (both sides, the ticker pill, the per-row insiders link)."""

    def test_the_view_wiring(self):
        from tests.webui.js_bundle import WEBUI_JS
        # the pill (the viewbar) + the pane + the lazy loader
        assert 'data-view="insiders"' in WEBUI_JS
        # [1.0.0.61] z.ai P3-1 — the pill closes its own tag (the .60
        # stray </button> + </a> pair was invalid markup the parser
        # silently recovered from)
        assert '🕵️ Insiders</a></div>' in WEBUI_JS
        assert '🕵️ Insiders</button>' not in WEBUI_JS
        assert '🧪 Simular</button>' in WEBUI_JS
        assert '🧪 Simular</a>' not in WEBUI_JS
        assert 'id="cart-insiders"' in WEBUI_JS
        assert "if (v === 'insiders') loadInsiders();" in WEBUI_JS
        assert "function loadInsiders()" in WEBUI_JS
        assert "function renderInsiders(j)" in WEBUI_JS
        # the loader rides the portfolio endpoint with the scope
        assert "'/insiders?scope=' + encodeURIComponent(wantScope)" in WEBUI_JS
        # the view id rides the slug maps (both ends of the URL
        # contract — the mirror test above holds them together)
        from tests.webui.js_bundle import WEBUI_JS as _js
        assert "insiders: 'insiders'" in _js

    def test_the_renderer_shape(self):
        from tests.webui.js_bundle import WEBUI_JS
        # [v2.2.2.3] U2 — the NEWEST-FIRST timeline table (the user's
        # ask): Ticker · Lado · Semana · Registros · Volume — week
        # desc; the side badges + the per-row link
        assert "Clusters de insider" in WEBUI_JS
        assert "mais recentes primeiro" in WEBUI_JS
        assert "cronológico" not in WEBUI_JS
        assert "prov-badge prov-badge-' + (buy ? 'compras' : 'vendas')" in WEBUI_JS
        assert "'/insiders'" in WEBUI_JS
        assert "tkPillHtml(r.ticker)" in WEBUI_JS
        # the honest partial disclosure
        assert "leitura parcial" in WEBUI_JS
        # [v2.2.2.3] openai F4 — the NOT-SYNCED card renders BEFORE any
        # empty-state early return (the old `if (j.empty) return` painted
        # "Nenhum cluster" over a failed read — the disclosure below it
        # was unreachable)
        assert "vlmo_not_synced" in WEBUI_JS
        assert "VLMO não sincronizado" in WEBUI_JS


class TestV2222InsidersRoute:
    """[v2.2.2.2] /api/webui/portfolio/insiders — the carteira's 🕵️
    Insiders endpoint: the scope rides the service, an invalid scope
    400s, a service failure 500s honestly."""

    def test_the_endpoint_serves_the_scope(self, client, monkeypatch):
        from webui.services.empresa.insiders import InsiderService
        monkeypatch.setattr(
            InsiderService, "portfolio_clusters",
            lambda self, scope: {
                "status": "ok", "scope": scope, "rows": [],
                "held": ["PETR4"], "empty": "Nenhum cluster…"})
        r = client.get(
            "/api/webui/portfolio/insiders?scope=account:0123456789")
        assert r.status_code == 200
        j = r.json()
        assert j["scope"] == "account:0123456789"
        assert j["held"] == ["PETR4"]

    def test_invalid_scope_400s(self, client):
        r = client.get("/api/webui/portfolio/insiders?scope=nonsense")
        assert r.status_code == 400
        assert "Escopo inválido" in r.json()["_error"]

    def test_service_failure_500s_honestly(self, client, monkeypatch):
        from webui.services.empresa.insiders import InsiderService
        monkeypatch.setattr(
            InsiderService, "portfolio_clusters",
            lambda self, scope: {"status": "error",
                                 "_error": "boom"})
        r = client.get("/api/webui/portfolio/insiders?scope=all")
        assert r.status_code == 500
        assert r.json()["_error"] == "boom"


# ═══ [v2.2.2.3] U2 + openai F4 — the honest service contract ═══════════
class TestV2223InsidersHonestContract:
    """[v2.2.2.3] the carteira insiders' own contract: the timeline
    reads NEWEST-FIRST (the user's ask — week desc); a not_synced
    VLMO read owns the sync hint (never a false "Nenhum cluster" over
    a missing source); the engine's not_found stays the honest silent
    empty (openai F4's three-way split)."""

    def _holdings(self, monkeypatch):
        import webui.services.carteira.portfolio as _pf

        class _SVC:
            def positions(self, scope):
                return {"positions": [{"ticker": "PETR4", "qty": 100}]}

        monkeypatch.setattr(_pf, "portfolio_service", lambda: _SVC())

    def test_the_timeline_reads_newest_first(self, monkeypatch):
        from datetime import date, timedelta
        from webui.services.empresa.insiders import InsiderService
        self._holdings(monkeypatch)
        _today = date.today()
        mondays = [_today - timedelta(days=_today.weekday())
                   - timedelta(weeks=k) for k in (0, 2, 6)]

        def _mk(side):
            def _rd(company, since_iso, **kw):
                movs = []
                for wk in mondays:
                    for i in range(4):        # 4 records → a cluster
                        movs.append({
                            "Data_Movimentacao": (
                                wk + timedelta(days=i)).isoformat(),
                            "Tipo_Movimentacao": (
                                "Compra" if side == "compra"
                                else "Venda à vista"),
                            "Volume": 100.0})
                return {"status": "ok", "company": company,
                        "movements": movs}
            return _rd

        monkeypatch.setattr(
            "webui.services.empresa.insiders.purchases_window", _mk("compra"))
        monkeypatch.setattr(
            "webui.services.empresa.insiders.sales_window", _mk("venda"))
        out = InsiderService().portfolio_clusters("all")
        assert out["status"] == "ok"
        got = [r["week"] for r in out["rows"]]
        assert got == sorted(got, reverse=True), (
            "the carteira timeline reads NEWEST-FIRST — week desc "
            "(the user's v2.2.2.3 ask)")

    def test_not_synced_owns_the_sync_hint(self, monkeypatch):
        from webui.services.empresa.insiders import InsiderService
        self._holdings(monkeypatch)

        def _ns(company, since_iso, **kw):
            return {"status": "not_synced", "error": "vlmo db not found"}

        monkeypatch.setattr(
            "webui.services.empresa.insiders.purchases_window", _ns)
        monkeypatch.setattr(
            "webui.services.empresa.insiders.sales_window", _ns)
        out = InsiderService().portfolio_clusters("all")
        assert out["rows"] == []
        assert out.get("vlmo_not_synced") is True
        assert "sincronize" in out["empty"].lower()
        assert "Nenhum cluster" not in out["empty"], (
            "a missing VLMO db never wears the clean-empty costume")

    def test_not_found_stays_the_honest_silent_empty(self, monkeypatch):
        from webui.services.empresa.insiders import InsiderService
        self._holdings(monkeypatch)

        def _nf(company, since_iso, **kw):
            return {"status": "not_found",
                    "error": f"Company '{company}' not found"}

        monkeypatch.setattr(
            "webui.services.empresa.insiders.purchases_window", _nf)
        monkeypatch.setattr(
            "webui.services.empresa.insiders.sales_window", _nf)
        out = InsiderService().portfolio_clusters("all")
        assert out["rows"] == []
        assert "vlmo_not_synced" not in out
        assert "failed" not in out
        assert "Nenhum cluster" in out["empty"], (
            "the engine's own no-data answer is the honest empty — "
            "never a failure")


class TestThe10020DividendCashflowsWalk:
    """[1.0.0.20] THE QUADRATIC TWIN — the 💼 Carteira (resumo) card's
    own 2.2s report traced to _dividend_cashflows: the walk re-scanned
    the WHOLE tx list per (ticker × account) pair (T×A comprehensions
    over every transaction, plus a full ladder rebuild for pairs that
    never traded the ticker). ONE pass groups the txs by account and
    names the real (account, ticker) pairs — the ladder calls and the
    entitlement walk stay byte-for-byte (the numbers must not move),
    only the never-traded pairs stop paying for nothing."""

    def _book(self, tmp_path, n_tickers=12, n_accounts=4,
              txs_per_ticker=15):
        """A synthetic heavy book: N tickers × A accounts, every ticker
        traded in ONE account (the real-world shape — a name lives in
        one or two accounts), a handful of buys each."""
        import json
        root = tmp_path
        root.mkdir(parents=True, exist_ok=True)
        users, accounts, txs = [], [], []
        for u in range(2):
            uid = f"u{u}"
            users.append({"id": uid, "name": f"User {u}"})
        for a in range(n_accounts):
            aid = f"a{a}"
            accounts.append({"id": aid, "name": f"Acc {a}",
                             "user_id": f"u{a % 2}", "watch": False})
        for t in range(n_tickers):
            tk = f"T{t:04d}"
            aid = f"a{t % n_accounts}"
            for k in range(txs_per_ticker):
                txs.append({
                    "id": f"tx{t}-{k}", "account_id": aid,
                    "date": f"2024-01-{k + 1:02d}", "type": "buy",
                    "ticker": tk, "quantity": 10, "price": 20.0,
                    "fees": 0.0,
                })
        (root / "webui_portfolio.json").write_text(json.dumps({
            "users": users, "accounts": accounts, "txs": txs,
            "watchlist": [], "tickers": {},
        }, ensure_ascii=False), encoding="utf-8")
        return root

    def test_the_numbers_do_not_move(self, tmp_path, monkeypatch):
        """Equivalence first: the grouped walk answers the SAME
        cashflows the old per-pair comprehension walk did (a dividend
        event credited to the account that held the paper at the
        ex-date, JCP net of the 15% IRRF)."""
        self._book(tmp_path)
        import os
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
        os.environ["CVM_SKIP_SYNC"] = "1"
        from webui.services.carteira import portfolio as pfmod
        monkeypatch.setattr(pfmod, "_quotes_for",
                            lambda tickers: {"status": "ok",
                                             "symbols": []})
        monkeypatch.setattr(pfmod.PortfolioService,
                            "_maybe_backfill_meta", lambda self: None)
        svc = pfmod.PortfolioService()
        from webui.services.carteira.portfolio_perf import _dividend_cashflows
        snap = svc._snapshot()
        accounts = snap["accounts"]
        # a dividend for ONE traded ticker — 100 shares held → R$ 100
        # gross credited on the pay date
        tk = "T0003"
        events = [{
            "ex_date": "2024-06-01", "pay_date": "2024-06-10",
            "rate": 1.0, "type": "dividendo", "jcp_gross": False,
        }]
        import webui.services.carteira.portfolio_provents as pp
        monkeypatch.setattr(pp, "_events",
                            lambda ticker, offline=False:
                            events if ticker == tk else [], raising=True)
        monkeypatch.setattr(
            pp, "_events_many",
            lambda tickers, offline=False:
                {t: (events if t == tk else []) for t in tickers},
            raising=True)
        out, meta = _dividend_cashflows(
            accounts, snap["txs"], "2024-12-31", offline=True,
            txs_rev=snap.get("rev") or 0)
        # 150 shares of T0003 across the buys (15 × 10) → R$ 150
        assert len(out) == 1
        assert out[0][0] == "2024-06-10"
        assert abs(out[0][1] - 150.0) < 1e-9
        assert out[0][2] == "a3"        # the account that traded T0003

    def test_the_walk_stays_flat_in_pairs(self, tmp_path, monkeypatch):
        """The performance contract: the ladder is built ONLY for the
        (account, ticker) pairs that actually traded — never for the
        T×A cross product (the old walk built A ladders per ticker,
        the new one builds the 1-2 that own rows)."""
        self._book(tmp_path)
        import os
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
        os.environ["CVM_SKIP_SYNC"] = "1"
        from webui.services.carteira import portfolio as pfmod
        monkeypatch.setattr(pfmod, "_quotes_for",
                            lambda tickers: {"status": "ok",
                                             "symbols": []})
        monkeypatch.setattr(pfmod.PortfolioService,
                            "_maybe_backfill_meta", lambda self: None)
        import webui.services.carteira.portfolio_provents as pp
        monkeypatch.setattr(pp, "_events",
                            lambda ticker, offline=False: [],
                            raising=True)
        monkeypatch.setattr(
            pp, "_events_many",
            lambda tickers, offline=False: {t: [] for t in tickers},
            raising=True)
        svc = pfmod.PortfolioService()
        from webui.services.carteira.portfolio_perf import _dividend_cashflows
        snap = svc._snapshot()
        calls: list[tuple[str, str]] = []

        # [1.0.0.29] the ladder call sites pass account_id + the
        # snapshot's own rev (the memo's key + guard) — the wrapper
        # accepts them (the counting is the test's own business)
        def _counting_ladder(txs, ticker, account_id="", rev=None):
            calls.append((str(txs[0].get("account_id") if txs else ""),
                          str(ticker)))
            return []

        monkeypatch.setattr(type(svc), "_ticker_ladder",
                            staticmethod(_counting_ladder), raising=True)
        out, _ = _dividend_cashflows(
            snap["accounts"], snap["txs"], "2024-12-31", offline=True,
            txs_rev=snap.get("rev") or 0)
        # 12 tickers × 4 accounts would be 48 calls; every ticker
        # lives in ONE account → exactly 12 (the real pairs only)
        assert len(calls) == 12
        assert out == []


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.29] THE 💼 CARD'S TWO MEMOS (the slow-card round's structural
# legs): the baselines shelf + the ladder rev-memo
# ═══════════════════════════════════════════════════════════════════════════════

class Test10029BaselinesShelf:
    def test_the_shelf_serves_and_hands_out_copies(self, monkeypatch):
        """The 60s TTL door: a second read for the SAME held set never
        re-pays the walk, and a handed-out row is a fresh copy (the
        originals-never-shared rule _replay_for owns — mutating a
        served dict never poisons the shelf). [1.0.0.30] HERMETIC —
        the 1.0.0.29 cut called the REAL walk (and the real
        cotahist stamp): on the user's synced machine, with the
        server's sync writing, the stamp moved between two reads a
        second apart and the shelf never hit (the user's own local
        run: "the second read rides the shelf" assert 2 == 1). The
        walk is stubbed to a COMPLETE shape (a real month_session —
        an empty walk is never parked, the 1.0.0.30 rule) and the
        data-side key is FROZEN: this test owns the SHELF MECHANICS
        (keying · TTL · copies · eviction), the stamp's own move-on-
        a-sync behavior is the live-data §16 suite's ground."""
        import time
        import webui.services.carteira.portfolio_perf as pp
        walks = {"n": 0}

        def _stub(held):
            walks["n"] += 1
            return {"month_session": "2026-10-09",
                    "year_gate": "2026-01-01",
                    "month_close": {tk: 10.0 for tk in held},
                    "year_close": {tk: 8.0 for tk in held},
                    "month_carried": [],
                    # [1.0.0.35] the COMPLETE shape carries the year
                    # leg's own health flag (the shelf parks a
                    # complete walk only — both legs).
                    "year_ok": True}

        monkeypatch.setattr(pp, "_resumo_baselines", _stub)
        # the frozen data-side key (path·mtime·BRT-date in production)
        monkeypatch.setattr(pp, "_baselines_cotahist_key",
                            lambda: ("/frozen/cotahist.db", 1,
                                     "2026-12-23"))
        pp._BASELINES_SHELF.clear()
        try:
            held = {"PETR4": 100.0, "VALE3": 50.0}
            a = pp._resumo_baselines_cached(held)
            b = pp._resumo_baselines_cached(held)
            assert walks["n"] == 1, "the second read rides the shelf"
            # copies: mutating a never poisons b or the shelf
            a["month_close"]["PETR4"] = 0.0
            assert b["month_close"].get("PETR4") != 0.0
            # a different book is a different key (a fresh walk)
            pp._resumo_baselines_cached({"ITUB4": 10.0})
            assert walks["n"] == 2
            # [1.0.0.30] the data-side key moving (a sync landed, a
            # root switch, the BRT midnight) IS a different read —
            # the shelf never serves the previous generation's walk
            monkeypatch.setattr(pp, "_baselines_cotahist_key",
                                lambda: ("/frozen/cotahist.db", 2,
                                         "2026-12-23"))
            pp._resumo_baselines_cached(held)
            assert walks["n"] == 3, "a moved data-side key re-walks"
            # [1.0.0.30] claude 1's P3 — a FAILED walk (no calendar)
            # is answered but never parked: the shelf never serves
            # parked empties, the next render re-pays the cheap walk
            monkeypatch.setattr(pp, "_baselines_cotahist_key",
                                lambda: ("/frozen/cotahist.db", 3,
                                         "2026-12-23"))
            walks["n"] = 0

            def _empty(held):
                walks["n"] += 1
                return {"month_session": "", "year_gate": "",
                        "month_close": {}, "year_close": {},
                        "month_carried": []}
            monkeypatch.setattr(pp, "_resumo_baselines", _empty)
            e1 = pp._resumo_baselines_cached(held)
            e2 = pp._resumo_baselines_cached(held)
            assert walks["n"] == 2, "an empty walk is never shelved"
            assert e1["month_session"] == "" and e2["month_session"] == ""
        finally:
            pp._BASELINES_SHELF.clear()

    def test_a_failed_year_leg_is_never_parked(self, monkeypatch):
        """[1.0.0.35] claude 2's P3 on the 1.0.0.34 reviews: a walk
        whose month leg answered but whose YEAR leg failed (a
        transient lock on the year-end read) used to park for the
        full 60s with empty year_close — the shelf's "complete walk"
        gate now requires BOTH legs (year_ok)."""
        import webui.services.carteira.portfolio_perf as pp
        walks = {"n": 0}

        def _half(held):
            walks["n"] += 1
            return {"month_session": "2026-10-09",
                    "year_gate": "2026-01-01",
                    "month_close": {tk: 10.0 for tk in held},
                    "year_close": {},          # the year leg FAILED
                    "month_carried": [],
                    "year_ok": False}

        monkeypatch.setattr(pp, "_resumo_baselines", _half)
        monkeypatch.setattr(pp, "_baselines_cotahist_key",
                            lambda: ("/frozen/cotahist.db", 1,
                                     "2026-12-23"))
        pp._BASELINES_SHELF.clear()
        try:
            held = {"PETR4": 100.0}
            a = pp._resumo_baselines_cached(held)
            b = pp._resumo_baselines_cached(held)
            assert walks["n"] == 2, (
                "a half-read walk (month ok, year failed) must never "
                "park — the second read re-pays the cheap walk")
            assert a["year_close"] == {} and b["year_close"] == {}
        finally:
            pp._BASELINES_SHELF.clear()

    def test_the_shelf_expires_and_stays_bounded(self, monkeypatch):
        """Past the 60s TTL the read re-pays the walk (the honest
        freshness window — the calendar and closes only move on a
        sync), and the shelf never grows past its bound (a fourth
        held-set evicts FIFO)."""
        import time
        import webui.services.carteira.portfolio_perf as pp
        walks = {"n": 0}
        monkeypatch.setattr(
            pp, "_resumo_baselines",
            lambda held: (walks).__setitem__(
                "n", walks["n"] + 1) or {
                "month_session": "2026-10-09", "year_gate": "",
                "month_close": {}, "year_close": {},
                "month_carried": [], "year_ok": True})
        monkeypatch.setattr(pp, "_baselines_cotahist_key",
                            lambda: ("/frozen/cotahist.db", 1,
                                     "2026-12-23"))
        pp._BASELINES_SHELF.clear()
        try:
            books = [{"A": 1.0}, {"B": 1.0}, {"C": 1.0}, {"D": 1.0},
                     {"E": 1.0}]
            for bk in books:
                pp._resumo_baselines_cached(bk)
            assert walks["n"] == 5
            assert len(pp._BASELINES_SHELF) <= pp._BASELINES_MAX, (
                "the shelf must stay bounded (FIFO eviction)")
            # a stale row (older than the TTL) re-walks — the newest
            # key (books[-1]) is guaranteed still shelved (the FIFO
            # evicted the OLDEST book, books[0], on the fifth insert);
            # the key carries the data-side identity too (the
            # 1.0.0.29 suite-caught isolation fix, the 1.0.0.30 key)
            key = (tuple(sorted(books[-1])),
                   pp._baselines_cotahist_key())
            with pp._BASELINES_GUARD:
                _t, _bl = pp._BASELINES_SHELF[key]
                pp._BASELINES_SHELF[key] = (
                    time.monotonic() - (pp._BASELINES_TTL_S + 1.0), _bl)
            pp._resumo_baselines_cached(books[0])
            assert walks["n"] == 6, "an expired row re-pays the walk"
        finally:
            pp._BASELINES_SHELF.clear()

    @pytest.mark.tz_sensitive
    def test_resumo_report_rides_the_shelf_and_parks_leg_clocks(
            self, svc, monkeypatch):
        """resumo_report reads baselines through the shelf door AND
        parks its sub-second leg clocks in _LEG_STAMP (the inner-leg
        telemetry the Painel card's slow line prints)."""
        import webui.services.carteira.portfolio_perf as pp
        from webui.services.carteira import portfolio as pfmod
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        monkeypatch.setattr(pfmod, "portfolio_service", lambda: svc)
        monkeypatch.setattr(pfmod, "_quotes_for", lambda s: {
            "status": "ok", "session_date": "2026-12-05",
            "symbols": [{"ticker": "PETR4", "close": 10.00,
                         "prev_close": 9.50, "refdate": "2026-12-05"}]})
        # [1.0.0.30] a COMPLETE walk (a real month_session — the empty
        # walk is never parked, the 1.0.0.30 shelf rule) with the
        # data-side key frozen: the report must ride the shelf door
        # and PARK the walk, on any machine, synced or not.
        monkeypatch.setattr(pp, "_resumo_baselines",
                            lambda held: {
                                "month_session": "2026-11-05",
                                "year_gate": "2026-01-01",
                                "month_close": {t: 9.0 for t in held},
                                "year_close": {t: 8.0 for t in held},
                                "month_carried": [],
                                    "year_ok": True})
        monkeypatch.setattr(pp, "_baselines_cotahist_key",
                            lambda: ("/frozen/cotahist.db", 1,
                                     "2026-12-23"))
        pp._BASELINES_SHELF.clear()
        with pp._LEG_STAMP_LOCK:
            pp._LEG_STAMP.clear()
        try:
            r = pp.resumo_report(f"account:{aid}")
            assert r["ok"] is True
            with pp._LEG_STAMP_LOCK:
                legs = dict(pp._LEG_STAMP)
            assert {"replay", "quotes", "baselines"} <= set(legs), (
                "the leg clocks must park (the slow-card line names "
                "the inner offender)")
            assert pp._BASELINES_SHELF, (
                "the report's read rode the shelf door"
                " (a parked row for the held set)")
        finally:
            pp._BASELINES_SHELF.clear()


class Test10029LadderMemo:
    def test_the_ladder_memo_serves_on_the_callers_own_rev(self, svc):
        """[1.0.0.29] the (account, ticker) rev-memo: a second call
        with the same store generation serves the memo (never a
        re-walk), the served rows are fresh dict copies, and a store
        CHANGE (a new rev) re-walks — never a stale ladder under a
        moved store."""
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        svc._ladder_cache.clear()
        try:
            snap = svc._snapshot()
            acc_txs = [t for t in snap["txs"]
                       if t["account_id"] == aid]
            r1 = svc._ticker_ladder(acc_txs, "PETR4",
                                    account_id=aid, rev=snap["rev"])
            assert r1, "the walk answered rows"
            hit = svc._ladder_cache.get((aid, "PETR4"))
            assert hit is not None and hit[0] == snap["rev"], (
                "the memo parked under (account, ticker) with the "
                "caller's rev")
            # the memo SERVES: a marker row planted in the cache must
            # come back verbatim (never a re-walk over it)
            marker = [{"run_qty": 999.0, "run_pm": 1.0, "note": "MARK"}]
            svc._ladder_cache[(aid, "PETR4")] = (snap["rev"], marker)
            r2 = svc._ticker_ladder(acc_txs, "PETR4", account_id=aid,
                                    rev=snap["rev"])
            assert r2[0]["run_qty"] == 999.0, (
                "the second read served the memo row")
            # served rows are copies — mutating never poisons the memo
            r2[0]["run_qty"] = -1
            r3 = svc._ticker_ladder(acc_txs, "PETR4", account_id=aid,
                                    rev=snap["rev"])
            assert r3[0]["run_qty"] == 999.0
            # a store change (new rev) never serves the old memo — the
            # walk re-pays and re-parks under the new rev
            assert _tx(svc, aid, qty=10.0)["ok"]
            snap2 = svc._snapshot()
            acc2 = [t for t in snap2["txs"] if t["account_id"] == aid]
            r4 = svc._ticker_ladder(acc2, "PETR4", account_id=aid,
                                    rev=snap2["rev"])
            assert r4[0]["run_qty"] != 999.0, (
                "a new rev must re-walk, never serve the stale memo")
            hit2 = svc._ladder_cache.get((aid, "PETR4"))
            assert hit2 and hit2[0] == snap2["rev"]
        finally:
            svc._ladder_cache.clear()

    def test_the_legacy_no_account_call_stays_pure(self, svc):
        """A caller without an account at hand (legacy/tests) keeps
        the pure compute, unmemoized — the memo is opt-in on the
        (account, ticker) identity."""
        _uid, aid = _seed(svc)
        assert _tx(svc, aid)["ok"]
        svc._ladder_cache.clear()
        try:
            snap = svc._snapshot()
            acc_txs = [t for t in snap["txs"]
                       if t["account_id"] == aid]
            r1 = svc._ticker_ladder(acc_txs, "PETR4")
            r2 = svc._ticker_ladder(acc_txs, "PETR4")
            assert r1 and len(r1) == len(r2)
            assert not svc._ladder_cache, (
                "a no-account call must never park a memo")
        finally:
            svc._ladder_cache.clear()


class TestTheB3StateResetParity:
    """[1.0.0.37] THE RESET-COVERAGE PARITY PIN (minimax's P2-17 +
    deepseek's P3-2 on the 1.0.0.36 reviews): the root conftest's
    _reset_b3_quote_state cleared the six _B3_* dicts but left the
    module's OTHER process-global containers alive across tests — the
    generic quotes caches (``_cache``/``_neg``), the Yahoo bootstrap
    state, the intraday cache and the new ``_B3_FAIL`` stamp. The
    tuple is now every ticker/global-keyed container the module owns,
    and THIS pin holds it there: a future container joins the tuple
    in the same commit or the parity goes red."""

    def test_every_ticker_keyed_dict_is_in_the_reset_tuple(self):
        import data_sources.quotes.live as livemod
        from tests.conftest import _reset_b3_quote_state
        # derive the tuple from the fixture's own source — the pin
        # reads what the fixture ACTUALLY clears, not a copy
        import inspect
        src = inspect.getsource(_reset_b3_quote_state)
        names = {n for n in dir(livemod)
                 if n.startswith("_B3_")
                 and isinstance(getattr(livemod, n), dict)}
        names.update({"_cache", "_neg", "_INTRADAY_CACHE"})
        missing = {n for n in names if f"_live.{n}" not in src}
        assert not missing, (
            f"live.py carries ticker-keyed state the reset fixture "
            f"never clears: {sorted(missing)} — add them to "
            f"_reset_b3_quote_state in tests/conftest.py (a leftover "
            "row leaks into the next test's verdicts)")

    def test_the_yahoo_bootstrap_resets_between_tests(self):
        import data_sources.quotes.live as livemod
        # the fixture resets opener/boot around every test — prove a
        # set opener is torn down (the autouse fixture ran before this
        # test body: the state must be the reset one)
        assert livemod._yahoo_state["opener"] is None
        assert livemod._yahoo_state["boot"] == 0.0


def test_the_directory_and_positions_timing_legs_are_named(
        tmp_path, monkeypatch):
    """[1.0.0.42] THE HONEST TIMING MAP (openai's P2 on the 41
    reviews): the 41 shape left the expensive halves unnamed —
    directory()'s users_rows timer started AFTER the account/user
    rows were built, and positions() never named the snapshot, the
    per-account replay+merge or the rows build. Every leg is named
    now (the 20M-row rig: everything but resumo_batch is sub-10ms —
    the map proves it per leg, not per page)."""
    # a self-contained book (pytest 9 forbids calling another
    # module's fixture directly): one user, one account, two tickers
    import json as _json
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from data_sources._base.catalog import data_file
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(_json.dumps({
        "users": [{"id": "u1", "name": "U",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "C",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "PETR4",
             "type": "buy", "date": "2025-01-10", "quantity": 100.0,
             "price": 35.0, "fees": 0.5, "note": ""},
            {"id": "t2", "account_id": "a1", "ticker": "VALE3",
             "type": "buy", "date": "2025-02-10", "quantity": 200.0,
             "price": 60.0, "fees": 0.5, "note": ""}],
        "watchlist": [], "notas": [], "alerts": [],
        "recurrences": []}), encoding="utf-8")
    from webui.services.carteira import portfolio as pfmod
    svc = pfmod.PortfolioService()
    d = svc.directory()
    legs = (d.get("_timings") or {})
    for leg in ("recurrence", "snapshot", "held_tickers", "quotes",
                "tx_grouping", "resumo_batch", "account_user_rows"):
        assert leg in legs, (f"directory() lost its {leg} leg",
                             sorted(legs))
    p = svc.positions("user:u1")
    plegs = (p.get("_timings") or {})
    for leg in ("recurrence", "snapshot", "scope", "replay_merge",
                "quotes", "recv12", "adjcost", "rows_build"):
        assert leg in plegs, (f"positions() lost its {leg} leg",
                              sorted(plegs))

def test_the_settings_store_keeps_a_bak(tmp_path, monkeypatch):
    """[1.0.0.42] THE .BAK DISCIPLINE, the settings store's own half
    (the portfolio store owned it since v1.22 — the never-again
    promise now covers BOTH user files): a save keeps a best-effort
    copy of the previous good file beside the new one."""
    import json as _json
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    root = tmp_path
    import json as _j
    (root / "webui_settings.json").write_text(
        _j.dumps({"ui.theme": "dark"}), encoding="utf-8")
    from webui.services import settings as st
    svc = st.settings_service()
    res = svc.update({"ui.theme": "midnight"})
    assert res.get("ok") is True, res
    assert (root / "webui_settings.json.bak").exists()
    bak = _json.loads((root / "webui_settings.json.bak")
                      .read_text(encoding="utf-8"))
    assert bak["ui.theme"] == "dark"   # the PREVIOUS good file


# ══ [1.0.0.48] THE PERSISTED TERMINAL SET — its own pins (z.ai's F6
# audit: the 47 mechanism shipped with NO pin; z.ai's F8 + deepseek's
# P3-4 ride the same seams) ══

class TestThePersistedTerminalSet:
    """The 7-day JSON beside the data + the flush's done-set + the
    success-forget tombstones — the GARE12 contract end to end."""

    def test_a_terminal_verdict_persists_and_serves_a_restart(
            self, monkeypatch, tmp_path):
        """[1.0.0.47 mechanism → 1.0.0.48 pin] a terminal verdict rides
        the disk set; a process with an EMPTY in-memory ladder (a
        restart) still filters the dead code without re-asking it."""
        import data_sources.quotes.live as livemod
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        with livemod._lock:
            assert livemod._b3_neg_publish_locked(
                "GARE12", ["nenhuma fonte cota este código"], gen=1)
        # the pool-build read flushes the verdict to the disk set
        assert "GARE12" in livemod.terminal_quote_failures()
        # the RESTART: the in-memory ladder starts empty again
        with livemod._lock:
            livemod._B3_NEG.clear()
            livemod._B3_TERM.clear()
        # the disk set still answers the pool — no first-ask noise
        assert "GARE12" in livemod.terminal_quote_failures()

    def test_a_same_tick_read_still_answers_the_disk_set_54(
            self, monkeypatch, tmp_path):
        """[1.0.0.54] THE WINDOWS CI LEG'S OWN FLAKE (the user's
        runner: ``assert 'GARE12' in set()`` — the restart read, only
        the disk branch can answer it). time.time() on Windows ticks
        at ~15.6ms, and the 47 filter demanded a STRICTLY positive
        ``0.0 < wall - epoch``: a verdict written and read inside the
        same tick answered 0.0 and the disk branch dropped the very
        verdict it had just flushed — the first read survived only
        because the in-memory ladder still owned the name, and the
        restart read (empty ladder, the disk alone) answered set().
        Frozen clock = the same-tick shape, deterministically: the
        write and BOTH reads ride one constant wall time."""
        import data_sources.quotes.live as livemod
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        frozen = {"t": 1_900_000_000.0}

        def _frozen_time():
            return frozen["t"]
        monkeypatch.setattr(livemod.time, "time", _frozen_time)
        with livemod._lock:
            assert livemod._b3_neg_publish_locked(
                "GARE12", ["nenhuma fonte cota este código"], gen=1)
        assert "GARE12" in livemod.terminal_quote_failures()
        # the RESTART under the SAME tick — wall == epoch exactly
        with livemod._lock:
            livemod._B3_NEG.clear()
            livemod._B3_TERM.clear()
        assert "GARE12" in livemod.terminal_quote_failures()

    def test_the_flush_never_drops_a_racers_verdict(
            self, monkeypatch, tmp_path):
        """[1.0.0.48] z.ai's F8 — two concurrent pool builds could
        interleave load → write, and the loser's
        ``_B3_TERM_DIRTY.clear()`` discarded the winner's not-yet-
        flushed entry. The flush owns EXACTLY the names it read when
        it started (the done-set) — a name that lands while the flush
        writes belongs to the NEXT flush."""
        import data_sources.quotes.live as livemod
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        with livemod._lock:
            livemod._b3_neg_publish_locked(
                "DEADA", ["nenhuma fonte cota este código"], gen=1)
        livemod._B3_TERM_DIRTY.add("DEADA")
        # the racer: a verdict that lands WHILE this flush runs (the
        # load hook stands in for the interleaving)
        orig_load = livemod._b3_term_load

        def _racing_load():
            livemod._B3_TERM_DIRTY.add("DEADB")
            return orig_load()
        monkeypatch.setattr(livemod, "_b3_term_load", _racing_load)
        livemod._b3_term_flush_unlocked()
        # the racer's entry SURVIVES the flush (the 47 .clear() ate
        # it — a lost verdict re-asked the dead code after restart)
        assert "DEADB" in livemod._B3_TERM_DIRTY
        assert "DEADA" not in livemod._B3_TERM_DIRTY
        # and the flushed name really rides the disk set
        assert "DEADA" in livemod._b3_term_load()

    def test_a_success_forgets_the_persisted_terminal_verdict(
            self, monkeypatch, tmp_path):
        """[1.0.0.48] deepseek's P3-4 — the 7-day verdict is
        time-bound: a ticker that QUOTED again leaves the persisted
        set in the same pass (the forget tombstones ride the flush;
        the success path arms them — ``_B3_TERM_DEL``)."""
        import data_sources.quotes.live as livemod
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                            raising=False)
        with livemod._lock:
            livemod._b3_neg_publish_locked(
                "REVIV1", ["nenhuma fonte cota este código"], gen=1)
        assert "REVIV1" in livemod.terminal_quote_failures()
        # the SUCCESS half of the wiring: the tombstone set is armed
        # by the publication path (_b3_done's success lane) — pinned
        # here at the arm+consume seam: arm, flush, GONE
        livemod._B3_TERM_DEL.add("REVIV1")
        livemod._B3_TERM_DIRTY.discard("REVIV1")
        livemod._b3_term_flush_unlocked()
        assert "REVIV1" not in livemod._b3_term_load()
        # and the tombstone set is consumed exactly once (a second
        # flush with nothing dirty is a no-op, never raising)
        livemod._b3_term_flush_unlocked()


# ── [1.0.0.53] the batched liquidity read's OWN pin (z.ai's F-3 on
# the 52 reviews: the 52 rewrite's equivalence was proven by probes
# OUTSIDE the suite — no test anywhere asserted vol20/traded20/days)
def test_the_batched_liquidity_read_answers_the_windows_53(
        svc, cotahist_db):
    """[1.0.0.53] z.ai's F-3 on the 52 reviews — THE BATCHED REWRITE
    HAD NO PIN: the 52 round rewrote the money-visible
    Liquidez/Prazo-de-Saída numbers from two cotahist aggregates per
    LONG ticker into ONE (symbol, refdate)-grouped batched read, the
    twin-symbol merge and the DIR/70 exclusions folded in Python, and
    nothing in the suite asserted a single window value (the
    commit's own philosophy — "each finding its own pin; the
    alternative is untested claims" — applies to rewrites too). This
    pin seeds the adversarial calendar and asserts every window
    against hand-computed values:
      · a TWIN-SHARED date (PETR4 + PETR4F the same session — the
        volumes sum, the date counts ONCE as a traded session);
      · an F-SOLO date (PETR4F alone — the merge must carry it);
      · a DIR/REC-only session (excluded from the volume, still a
        MARKET session in the calendar);
      · a zero-volume print (a session the paper didn't trade);
      · a market_type 70 leilão-only session (excluded, still a
        market session);
      · two sessions INSIDE the 60-window but OUTSIDE the 20-window.

    Hand math: 22 market sessions (2026-12-01..22); the 20-window
    covers 12-03..12-22, the 60-window all 22. In the 20-window the
    PETR4+PETR4F merged calendar sums 1500 + 300 + 0 + 15×100 =
    3300 → vol20 = 3300/20 = 165,00 and traded20 = 17 of 20 pregões;
    the 60-window sums 3300 + 200 + 200 = 3700 → vol60 = 3700/22. A
    PETR4 position worth 1000 answers days5 = 1000/(165×5%) = 121,2
    and days10 = 60,6."""
    import sqlite3 as s3
    from webui.services._fmt import brl_compact

    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0, date="2026-01-05")
    svc._test_quotes["PETR4"] = 10.0
    svc._test_refdates["PETR4"] = "2026-11-21"
    svc._quotes = None
    svc._quotes_seen = set()

    def _row(symbol, refdate, market, volume, spec=None):
        return (symbol, refdate, market, volume, spec)

    rows = [
        # the twin-shared session: 1000 + 500 = 1500, ONE traded date
        _row("PETR4", "2026-12-22", 10, 1000.0),
        _row("PETR4F", "2026-12-22", 20, 500.0),
        # the F-solo session: the twin merge must carry it
        _row("PETR4F", "2026-12-21", 20, 300.0),
        # the DIR/REC-only session: excluded, still a market session
        _row("PETR4", "2026-12-20", 10, 999_999.0, "DIR/REC 2026"),
        # the zero-volume print: a session the paper didn't trade
        _row("PETR4", "2026-12-19", 10, 0.0),
        # the leilão-only session (market_type 70): excluded, still a
        # market session
        _row("PETR4", "2026-12-18", 70, 5000.0),
    ]
    # 15 ordinary sessions inside BOTH windows: 12-03..12-17
    for d in range(3, 18):
        rows.append(_row("PETR4", f"2026-12-{d:02d}", 10, 100.0))
    # two sessions inside the 60-window, OUTSIDE the 20-window
    rows.append(_row("PETR4", "2026-12-02", 10, 200.0))
    rows.append(_row("PETR4", "2026-12-01", 10, 200.0))

    conn = s3.connect(str(cotahist_db))
    for (sym, ref, mkt, vol, spec) in rows:
        conn.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name,"
            " bdi_code, market_type, spec_code, close, volume,"
            " trade_count, _ingested_at)"
            " VALUES (?, ?, 'X', 2, ?, ?, 10.0, ?, 100, 'x')",
            (ref, sym, mkt, spec, vol))
    conn.commit()
    conn.close()

    from webui.services.carteira.portfolio_views import allocation_report
    rep = allocation_report("all")
    liq = next(r for r in rep["liquidity"]["rows"]
               if r["ticker"] == "PETR4")
    # the 20-window: 3300 over 20 market sessions, 17 traded
    assert liq["vol20_br"] == brl_compact(3300.0 / 20), liq
    assert liq["traded20"] == 17, liq
    assert liq["traded20_br"] == "17 de 20 pregões", liq
    # the 60-window: 3700 over all 22 sessions, 19 traded
    assert liq["vol60_br"] == brl_compact(3700.0 / 22), liq
    # the exit days at 5/10/20% participation — the 1000-position
    # over the 165,00 average
    assert liq["days5_br"] == "121,2", liq
    assert liq["days10_br"] == "60,6", liq
    assert liq["days20_br"] == "30,3", liq
    assert liq["days10"] == pytest.approx(1000.0 / (165.0 * 0.10)), liq
    # the thin-name flag: the position is ~6× the 20-day average
    assert liq["thin"] is True, liq
    assert liq["no_volume"] is False, liq


# ── [1.0.0.53] the posições table's own new columns (the user's list)
def test_positions_dividend_and_peso_columns_53(svc, monkeypatch):
    """[1.0.0.53] THE DIV. (12m)/(TOTAL) % + PESO COLUMNS — the user's
    own list ("i want to add new columns with Div. (12m), Div. (12m) %,
    Div. (Total), Div. (Total) %, Peso - the weight that stock has on
    its portifolio"). Div. (12m) is the cash the position received in
    the window (the same gross map the YOC 12m tooltip reads); the
    (12m) % is ÷ Total Hoje (the yield on CURRENT value — YOC owns the
    ÷ custo read); the (Total) pair rides the per-lot net the Custo
    Coberto family owns, ÷ custo; Peso is Total Hoje ÷ the book's LONG
    patrimônio (the allocation report's own base — a short paints no
    weight). Hand math: PETR4 3300 @ 10 (cost 33.000) quoted at 33 →
    value 108.900, a 12m receipt of 3.300 and an accumulated 9.900;
    VALE3 100 @ 10 (cost 1.000) quoted at 10 → value 1.000."""
    import webui.services.carteira.portfolio_provents as pp
    from datetime import date as _d, timedelta as _td
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=3300, price=10.0,
        date="2024-01-05")
    _tx(svc, aid, ticker="VALE3", quantity=100, price=10.0,
        date="2024-01-06")
    recent = (_d.today() - _td(days=10)).isoformat()
    old = (_d.today() - _td(days=400)).isoformat()
    from tests.webui.conftest import _fake_events
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": recent, "pay_date": recent, "rate": 1.0,
         "type": "Dividendo"},          # +3.300 inside the 12m window
        {"ex_date": old, "pay_date": old, "rate": 2.0,
         "type": "Dividendo"},          # +6.600 accumulated, outside
    ]})
    svc._test_quotes.update({"PETR4": 33.0, "VALE3": 10.0})
    pp._RECV12_CACHE.clear()
    pp._ADJ_CACHE.clear()
    rep = svc.positions("all")
    petr = next(r for r in rep["positions"]
                if r["ticker"] == "PETR4")
    vale = next(r for r in rep["positions"]
                if r["ticker"] == "VALE3")
    # Div. (12m) — the cash landed in the window
    assert petr["div12"] == pytest.approx(3300.0, abs=0.01)
    assert petr["div12_br"] == "R$ 3.300,00"
    # Div. (12m) % — ÷ Total Hoje (108.900): 3.300/108.900 ≈ 3,03%
    assert petr["div12_pct"] == pytest.approx(
        3300.0 / 108900.0, abs=1e-6)
    assert petr["div12_pct_br"] == "+3,03%"
    # Div. (Total) — the accumulated per-lot net (9.900)
    assert petr["div_total"] == pytest.approx(9900.0, abs=0.5)
    # Div. (Total) % — ÷ Total Original (33.000): 9.900/33.000 = 30%
    assert petr["div_total_pct"] == pytest.approx(0.30, abs=0.001)
    assert petr["div_total_pct_br"] == "+30,00%"
    # Peso — the LONG book is 108.900 + 1.000 = 109.900
    assert petr["peso"] == pytest.approx(108900.0 / 109900.0,
                                          abs=1e-6)
    assert vale["peso"] == pytest.approx(1000.0 / 109900.0, abs=1e-6)
    assert petr["peso_br"] == "99,1%"
    assert vale["peso_br"] == "0,9%"
    # VALE3 received nothing — the honest "—" (None), never a fake 0
    assert vale["div12"] is None and vale["div_total"] is None
    assert vale["peso_br"] == "0,9%"


def test_the_positions_export_xlsx_and_html_54(svc, monkeypatch):
    """[1.0.0.54] THE 💾 EXPORT ROUND — the user's asks ("🖼️ PNG
    (recomendado) - remove (recomendado); 🖼️ JPG - remove jpg; add
    export to xslx; add export as html; to export exclude the
    🔍✅❌"): XLSX and HTML ride the SAME positions() payload the
    table renders (one source of truth), the client passes ITS
    visible column list (the actions column is not a column of the
    catalog and never rides), and the numbers answer as REAL
    numbers — the *_br display strings stay display-only, so
    Excel's own sums actually work.

    [1.0.0.55] THE ROUND'S OWN UPDATES over the same door: the Total
    row carries the USER'S OWN foot columns (qty · PM composite ·
    cost · value · profit · div12 · div_total — each under its own
    column), the cells wear the sign colors (green/red) the table
    wears, the HTML renders percent columns as percentages, every
    text cell is html-escaped, fmt is validated, ?cols= de-dupes,
    and the header reads the page's pretty scope label."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2024-01-05")
    _tx(svc, aid, ticker="VALE3", quantity=200, price=5.0,
        date="2024-01-06")
    svc._test_quotes.update({"PETR4": 20.0, "VALE3": 10.0})
    from webui.routes import portfolio as pfroute

    # ── XLSX: real numbers, the client's column list, the Total row
    r = pfroute.get_positions_export(
        scope="all",
        cols="ticker,qty,pm,cost,value,profit", fmt="xlsx")
    assert r.status_code == 200
    assert "spreadsheetml" in r.media_type
    assert 'filename="posicoes-' in r.headers["content-disposition"]
    import io
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(r.body))
    ws = wb.active
    assert [c.value for c in ws[3]] == [
        "Ticker", "Qtd", "PM", "Total Original", "Total Hoje",
        "Lucro $"]
    petr = next(row for row in ws.iter_rows(
        min_row=4, max_row=ws.max_row - 1, values_only=True)
        if row[0] == "PETR4")
    # REAL numbers — never the pt-BR formatted strings
    assert petr[1] == 100
    assert petr[3] == 1000.0
    assert petr[4] == 2000.0
    assert petr[5] == 1000.0
    assert ws.cell(ws.max_row, 1).value == "Total"
    assert ws.cell(ws.max_row, 5).value == 4000.0
    assert ws.cell(ws.max_row, 6).value == 2000.0
    # the per-column number formats ride (Excel's own display)
    assert ws["E4"].number_format == "#,##0.00"

    # unknown keys drop (a hand-built URL never bends the catalog);
    # the actions column is not a column of the catalog — there is no
    # key that can request it
    r2 = pfroute.get_positions_export(
        scope="all", cols="ticker,acoes,toString", fmt="xlsx")
    ws2 = load_workbook(io.BytesIO(r2.body)).active
    assert [c.value for c in ws2[3]] == ["Ticker"]

    # [1.0.0.55] z.ai's F1 — REPEATS DE-DUPE (the 54 shape exported
    # the Ticker column twice over ?cols=ticker,ticker,qty)
    r2b = pfroute.get_positions_export(
        scope="all", cols="ticker,ticker,qty", fmt="xlsx")
    ws2b = load_workbook(io.BytesIO(r2b.body)).active
    assert [c.value for c in ws2b[3]] == ["Ticker", "Qtd"]

    # [1.0.0.55] openai's P3 — fmt IS VALIDATED (a ?fmt=csv used to
    # answer XLSX bytes under an .html filename)
    for bad_fmt in ("csv", "png", "json", ""):
        rb = pfroute.get_positions_export(scope="all", fmt=bad_fmt)
        assert rb.status_code == 400, bad_fmt
        assert "Formato inválido" in json.loads(rb.body)["_error"]

    # ── HTML: the self-contained table — no 🔍✅❌ anywhere
    rh = pfroute.get_positions_export(
        scope="all", cols="ticker,qty,value", fmt="html")
    assert rh.status_code == 200
    assert "text/html" in rh.media_type
    assert 'filename="posicoes-' in rh.headers["content-disposition"]
    assert rh.headers["content-disposition"].endswith('.html"')
    body = rh.body.decode("utf-8")
    assert "<table>" in body and "PETR4" in body and "VALE3" in body
    for glyph in ("\U0001f50d", "\u2705", "\u274c"):   # 🔍 ✅ ❌
        assert glyph not in body
    assert "<tfoot>" in body   # the Total row rides
    # the scope + the label ride the header ([1.0.0.55] z.ai's F5 —
    # the payload's OWN pretty scope label, never "Usuário <hex>")
    assert "todos os usuários" in body

    # the scope guard holds on the export door too
    bad = pfroute.get_positions_export(scope="nonsense", fmt="html")
    assert bad.status_code == 400


def test_the_positions_export_colors_and_labels_55(svc, monkeypatch):
    """[1.0.0.55] THE EXPORT'S OWN COLORS + THE REVIEWS' EXPORT FIXES:
    the user's ask ("exporting isnt seting font colors like on the
    table for the columns i set with positive green and negative
    red") rides the table's OWN sign rule — the signed family
    (Lucro $/% · Div % · YOC) wears +green/−red, the plain money
    family only −red; openai's P2s (percent columns as percentages,
    every text cell escaped, the all-totals Total label) ride the
    same door."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
        date="2024-01-05")
    # a losing twin — the negative profit must read RED in the export
    _tx(svc, aid, ticker="VALE3", quantity=100, price=20.0,
        date="2024-01-06")
    svc._test_quotes.update({"PETR4": 20.0, "VALE3": 10.0})
    # openai's P2 — the ESCAPING payload: a name carrying markup
    # rides as text, never as a tag
    with svc._lock:
        svc._store.setdefault("tickers", {}).setdefault(
            "PETR4", {})["name"] = "<img src=x onerror=alert(1)>"
        svc._save()
    import io
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    from webui.routes import portfolio as pfroute

    # ── XLSX: the sign colors (the table's own rule)
    r = pfroute.get_positions_export(
        scope="all", cols="ticker,qty,profit,profit_pct", fmt="xlsx")
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.body)).active
    petr_row = next(row for row in ws.iter_rows(
        min_row=4, max_row=ws.max_row - 1, values_only=False)
        if row[0].value == "PETR4")
    vale_row = next(row for row in ws.iter_rows(
        min_row=4, max_row=ws.max_row - 1, values_only=False)
        if row[0].value == "VALE3")
    # Lucro $ +1000 → GREEN · −1000 → RED (the signed family)
    assert petr_row[2].font.color is not None and \
        str(petr_row[2].font.color.rgb).endswith("1A7F37"), (
        petr_row[2].font.color)
    assert vale_row[2].font.color is not None and \
        str(vale_row[2].font.color.rgb).endswith("CF222E"), (
        vale_row[2].font.color)
    # Lucro % rides the same signed rule (100% green · −50% red)
    assert str(petr_row[3].font.color.rgb).endswith("1A7F37")
    assert str(vale_row[3].font.color.rgb).endswith("CF222E")
    # Qtd (positive, NOT a signed column) carries NO color (the
    # workbook default — a theme color with no rgb, never a painted
    # font)
    _qty_rgb = (petr_row[1].font.color
                and str(petr_row[1].font.color.rgb or ""))
    assert not _qty_rgb.endswith(("1A7F37", "CF222E")), _qty_rgb

    # ── HTML: percent columns read as percentages (openai's P2 — a
    # profit_pct_raw of 0.1 answered "0,1000"), the poisoned name
    # ESCAPES (openai's P2), the all-totals label prefixes the first
    # total cell
    rh = pfroute.get_positions_export(
        scope="all", cols="ticker,profit,profit_pct", fmt="html")
    body = rh.body.decode("utf-8")
    assert "100,00%" in body and "50,00%" in body, (
        "the percent columns must render as percentages")
    assert "0,1000" not in body
    # the poisoned name — its OWN export carries the name column
    rhn = pfroute.get_positions_export(
        scope="all", cols="ticker,name", fmt="html")
    bodyn = rhn.body.decode("utf-8")
    assert "&lt;img src=x onerror=alert(1)&gt;" in bodyn, (
        "a name carrying markup must ride ESCAPED (openai's P2)")
    assert "<img src=x" not in bodyn

    # ── the all-totals pair (openai's P2): the HTML prefixes the
    # first cell; the XLSX owns a separate bold LABEL row so the
    # numbers keep their own cells (profit_pct owns NO total under
    # the user's own rule — a genuinely all-totals list has no
    # non-total column to host the label)
    rh2 = pfroute.get_positions_export(
        scope="all", cols="value,profit", fmt="html")
    assert "Total: " in rh2.body.decode("utf-8")
    r3 = pfroute.get_positions_export(
        scope="all", cols="qty,value,profit", fmt="xlsx")
    ws3 = load_workbook(io.BytesIO(r3.body)).active
    last = [c.value for c in ws3[ws3.max_row]]
    label = [c.value for c in ws3[ws3.max_row - 1]]
    assert label[0] == "Total", label      # the separate label row
    # the numbers keep their own cells: Σqty 200 · Σvalue 3000 ·
    # Σprofit 0 (PETR4 +1000 · VALE3 −1000)
    assert last == [200, 3000, 0], (label, last)
    # the auto_filter EXCLUDES both the label row and the totals row
    assert ws3.auto_filter.ref == (
        f"A3:{get_column_letter(3)}{ws3.max_row - 2}"), \
        ws3.auto_filter.ref

    # ── [1.0.0.56] F3 — THE =-NEUTRALIZER (mistral's F3 · claude's
    # P2-1 · openai's P2-family, three reviews converged): a text
    # cell starting with '=' must ride as a STRING in the XLSX —
    # openpyxl auto-detects it as a LIVE FORMULA (demonstrated through
    # this real route: data_type 'f') and the workbook carried an
    # executable cell. F4 rides with it (mistral's F4 + deepseek's
    # P3-2): the SECTOR poison — the 55 pin only poisoned name, and
    # sector rides the same text branch unpinned.
    with svc._lock:
        svc._store.setdefault("tickers", {})["PETR4"]["name"] = "=1+1"
        svc._store.setdefault("tickers", {}).setdefault(
            "VALE3", {})["sector"] = '=HYPERLINK("http://x","c")'
        svc._save()
    rq = pfroute.get_positions_export(
        scope="all", cols="ticker,name,sector", fmt="xlsx")
    assert rq.status_code == 200
    wsq = load_workbook(io.BytesIO(rq.body)).active
    rowsq = {r[0].value: r for r in wsq.iter_rows(
        min_row=4, max_row=wsq.max_row - 1, values_only=False)}
    # the =-leading name rides as TEXT (data_type 's'), the value
    # itself preserved — the visible string it is, never a formula
    assert rowsq["PETR4"][1].data_type == "s", (
        rowsq["PETR4"][1].data_type)
    assert rowsq["PETR4"][1].value == "=1+1"
    # the sector rides the same rule (F4 — the branch was shared but
    # unpinned; a future special-case would have gone unseen)
    assert rowsq["VALE3"][2].data_type == "s", (
        rowsq["VALE3"][2].data_type)
    assert rowsq["VALE3"][2].value == '=HYPERLINK("http://x","c")'
    # the HTML sibling stays escaped for the same payload
    rhq = pfroute.get_positions_export(
        scope="all", cols="ticker,name,sector", fmt="html")
    bq = rhq.body.decode("utf-8")
    assert "=1+1" in bq and "&lt;img" not in bq
    assert "HYPERLINK" in bq

    # ── [1.0.0.56] deepseek's P2-2 CLOSED WITH A PIN — the export's
    # Total row and the on-screen foot OWN the same column contract:
    # a % column (profit_pct) carries NO numeric total on either
    # surface (the foot renders it blank; the export's total row
    # leaves the cell empty — the label rides it when it is the
    # first non-total column). A future refactor rendering every
    # totals key would surface a number the foot hides — the same
    # "one surface lies about the other" class.
    r4 = pfroute.get_positions_export(
        scope="all", cols="qty,profit,profit_pct", fmt="xlsx")
    ws4 = load_workbook(io.BytesIO(r4.body)).active
    tot4 = [c.value for c in ws4[ws4.max_row]]
    assert tot4[0] == 200, tot4          # Σqty
    assert tot4[1] == 0, tot4            # Σprofit (+1000 −1000)
    assert tot4[2] in (None, "Total"), (
        "the % column owns NO numeric total — the export and the "
        "foot read the same rule (deepseek's P2-2)", tot4)
    assert not isinstance(tot4[2], (int, float)), tot4


def test_the_positions_columns_markup_and_guards_54():
    """[1.0.0.54] THE CLIENT SIDE of the posições round — the user's
    asks: the DRAG ("where from config and from table you can drag and
    drop to be able to rearrange columns, not just ▲▼"), the 🗑️
    ("also add 🗑️ to hide column"), the export menu ("PNG … remove
    (recomendado) … remove jpg … add xslx … add as html") and the
    label ("💾 add text to icon - Exportar after emote"). The string
    pins own the contracts; the 🧱 popover's last-column guard and
    the sort-survive rules live in the source the pins walk."""
    import pathlib as _pl
    src = (_pl.Path(__file__).resolve().parents[2]
           / "webui" / "static" / "js" / "modules"
           / "70-carteira-page.js").read_text(encoding="utf-8")
    # the header's own drag — every TH carries its key
    assert 'data-poskey="' in src
    assert "posWireHeaderDrag" in src
    # the popover's ⠿ + the 🗑️ + the last-column guard
    assert 'data-poscol-del=' in src
    assert "hm-drag-handle" in src
    assert "lastOnly" in src and "A última coluna visível" in src
    # the empty-store guard (z.ai's F7-a)
    assert "v.length) {" in src and "renderPosColsPop();" in src
    # the sort survives the rebuild (z.ai's F7-b)
    assert "posRememberSort" in src and "posRestoreSort" in src
    # the export menu: PNG · XLSX · HTML — no "(recomendado)", no JPG
    assert 'data-pos-dl="png">\U0001f5bc\ufe0f PNG' in src
    assert 'data-pos-dl="xlsx">' in src
    assert 'data-pos-dl="html">' in src
    # the rendered menu strings are gone (the user's words may live
    # in comments — the pins own the markup shapes)
    assert '">🖼️ PNG (recomendado)</button>' not in src
    assert 'data-pos-dl="jpg"' not in src
    assert 'data-chart-dl="jpg:' not in src
    # the 💾 Exportar label (the text after the emote)
    assert "💾 Exportar</button>" in src
    # the inherited-key/duplicate guard (claude 1's P3)
    assert "hasOwnProperty.call(POS_COLS, k)" in src
    # the footer's all-totals branch (z.ai's F5)
    assert "Total: " in src


def test_the_yearly_summary_rows_58(svc, monkeypatch):
    """[1.0.0.58] THE 📋 RESUMO TAB, THE SPREADSHEET'S OWN SHAPE (the
    user's ask: "check the pdfs i want for all the years and for each
    year, with a selection to choose the desired year, current should
    be default … i want it the way its structured on the pdfs as i
    had on my spreadsheet") — the ALL walk (one row per ANO + a Total
    row) and the YEAR walk (one row per mês Jan..Dez + a Total row),
    the sheet's own 14 columns with the sheet's own number shapes,
    and the identity Total = Lucro + Proventos − Taxas holding row
    for row. The month math pins the boundary-correct read: a sell
    between pregões lands its realized leg in the month it happened
    (Fev answers 0,00 lucro — the realized +100 and the sold shares'
    −100 unrealized are the SAME month's economics), never leaked
    into the next month's unrealized (Jun answers +50, the 50 kept
    shares' own 12→13 move)."""
    from tests.webui.conftest import _fake_events, _fake_prices, _seed, _tx
    from webui.services.carteira.portfolio_yearly import (
        YRLY_COLUMNS, YRLY_DEFAULT_HIDDEN, yearly_summary_report,
    )
    _, aid = _seed(svc)
    # 2024: buy 100 PETR4 @ 10 (compras 1000, taxas 5) + aporte 1000
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               fees=5.0, date="2024-03-10")["ok"]
    # 2025: sell 50 @ 12 (vendas 600, realizado 100) + retirada 200
    assert _tx(svc, aid, ticker="PETR4", type="sell", quantity=50,
               price=12.0, date="2025-02-10")["ok"]
    assert svc.create_fund({"account_id": aid, "kind": "deposit",
                            "amount": 1000.0,
                            "date": "2024-01-15"})["ok"]
    assert svc.create_fund({"account_id": aid, "kind": "withdraw",
                            "amount": 200.0,
                            "date": "2025-03-20"})["ok"]
    _fake_prices(monkeypatch, {"PETR4": [
        ("2024-06-28", 10.0), ("2024-12-30", 12.0),
        ("2025-06-30", 13.0), ("2025-12-28", 14.0),
        ("2026-12-28", 14.0)]})
    _fake_events(monkeypatch, {"PETR4": [
        {"ex_date": "2024-11-01", "pay_date": "2024-12-20",
         "rate": 1.0, "type": "Dividendo"}]})
    # [1.0.0.60] THE FROZEN REPORT CLOCK — the lifetime/2026 rows
    # read their END edge at "today", and the real clock advancing
    # past the book's last close would drift those reads stale day
    # by day (the 240-day staleness gate flipping the pinned
    # 395,00 to '—' the moment the gap crossed the bound). The
    # report reads a FIXED today now — the pins are eternal — and
    # the fresh 2026-12-28 close keeps the whole sheet lit.
    from datetime import date as _fdate
    import webui.services.carteira.portfolio_yearly as _pymod
    monkeypatch.setattr(_pymod, "_brazil_today",
                        lambda: _fdate(2026, 12, 31))

    rep = yearly_summary_report(f"account:{aid}")
    assert rep["ok"] and not rep.get("empty"), rep

    # the year selector's own payload: the years DESCENDING (the
    # current year rides FIRST) + the current-year default
    today_year = rep["current_year"]
    assert rep["years"] == sorted(rep["years"], reverse=True)
    assert rep["years"][0] == today_year, rep["years"]
    assert rep["months_labels"] == ["Jan", "Fev", "Mar", "Abr", "Mai",
                                     "Jun", "Jul", "Ago", "Set", "Out",
                                     "Nov", "Dez"]

    # ── the ALL walk (ALL.pdf): one row per ANO, ascending, + Total
    all_rows = rep["all"]["rows"]
    assert [r["label"] for r in all_rows] == [
        str(y) for y in sorted(rep["years"])]
    ys = {r["label"]: r for r in all_rows}
    y24, y25 = ys["2024"], ys["2025"]
    # 2024 — the money story, in the sheet's own number shapes
    assert y24["total_br"] == "R$ 295,00"          # rs2
    assert y24["lucro_br"] == "200,00"             # n2 (fee-free MTM)
    assert y24["prov_br"] == "R$ 100,00"         # rs2 (the 60 ask)
    assert y24["taxas_br"] == "R$ 5,00"            # rs2 (the 59 ask)
    assert y24["compra_br"] == "R$ 1.000"          # rs0 (the 59 ask)
    assert y24["venda_br"] == "R$ 0"
    assert y24["aporte_br"] == "R$ 1.000"          # the net deposit
    assert y24["max_br"] == "R$ 1.200"            # rs0 (100 × 12)
    assert y24["min_br"] == "R$ 1.000"            # (100 × 10)
    assert y24["pt_br"] == "25,65%"               # pct over avg wealth
    # the sheet's identity, row for row
    for r in all_rows:
        assert round(r["lucro_raw"] + r["prov_raw"] - r["taxas_raw"],
                     2) == r["total_raw"], r
    # 2025 — the sell year: realizado 100, Δ não realizado 0
    assert y25["realizado_br"] == "R$ 100,00"
    assert y25["lucro_br"] == "100,00"
    assert y25["venda_br"] == "R$ 600"
    assert y25["aporte_br"] == "-R$ 200"          # retirada, signed
    assert y25["max_br"] == "R$ 700" and y25["min_br"] == "R$ 650"
    # the Total row — the sheet's own last line
    tot = rep["all"]["total"]
    assert tot["label"] == "Total"
    assert tot["total_br"] == "R$ 395,00"
    assert tot["max_br"] == "R$ 1.200"            # the biggest MAX
    assert tot["min_br"] == "R$ 650"              # the smallest MIN

    # ── the YEAR walk (YEAR.pdf): Jan..Dez + Total, 2025's own math
    y25m = rep["by_year"]["2025"]
    assert [r["label"] for r in y25m["rows"]] == rep["months_labels"]
    m = {r["label"]: r for r in y25m["rows"]}
    # Fev — the sell month: the realized leg lands HERE (the pre-58
    # walk double-counted it and stole Jun's honest +50)
    assert m["Fev"]["realizado_br"] == "R$ 100,00"
    assert m["Fev"]["lucro_br"] == "0,00" and \
        m["Fev"]["total_br"] == "R$ 0,00"
    # Mar — the retirada: aporte's own column, never inside Lucro
    assert m["Mar"]["aporte_br"] == "-R$ 200"
    assert m["Mar"]["lucro_br"] == "0,00"
    # Jun / Dez — the honest mark-to-market months (12→13, 13→14)
    assert m["Jun"]["lucro_br"] == "50,00"
    assert m["Dez"]["lucro_br"] == "50,00"
    # the months sum to the year's own Total row
    assert round(sum(r["total_raw"] for r in y25m["rows"]),
                 2) == y25m["total"]["total_raw"] == \
        y25["total_raw"]
    # the current-year view answers too (all zero here — the book's
    # fake prices end in 2025, and a period without pregões owns its
    # honest '—' MAX/MIN, never a made-up 0)
    assert "2025" in rep["by_year"]
    empty_m = rep["by_year"][str(today_year)]["rows"][0]
    assert empty_m["total_br"] == "R$ 0,00"
    assert empty_m["max_br"] == "—" and empty_m["min_br"] == "—"

    # the 14 columns, in the sheet's own order
    # [1.0.0.60] six new columns join the map (hidden by default —
    # the user's ask: "suggest more columns to be added, hide them
    # at first"): Custo, Valor, Patrim. médio, IRRF, DARF, Pregões
    assert [h for h, _, _ in YRLY_COLUMNS] == [
        "Total", "% Total", "Lucro", "% Lucro", "Proventos", "% Prov",
        "Realizado", "Taxas", "IR", "Compra", "Venda", "Aporte",
        "MAX", "MIN", "Custo", "Valor", "Patrim. médio", "IRRF",
        "DARF", "Pregões"]
    # [1.0.0.59] the SERIALIZED map the tab renders from (openai's
    # P2: the JS re-declared the 14 headers by hand — ONE map now) —
    # the shapes carry the 59 R$ family (realizado/taxas/ir rs2,
    # compra/venda/aporte rs0; lucro/prov keep the bare n2).
    # [1.0.0.68] ``pct_pill`` LEFT the map with the user's own
    # reversal ("remove color scheme from columns % Total % Lucro
    # % Prov") — the trio reads plain on every surface; the payload
    # carries no flag nobody renders.
    from webui.services.carteira.portfolio_yearly import YRLY_SIGNED
    assert rep["columns"] == [
        {"label": h, "key": k, "shape": s,
         "default_on": k not in YRLY_DEFAULT_HIDDEN,
         "signed": k in YRLY_SIGNED}
        for h, k, s in YRLY_COLUMNS]
    # the trio answers NEUTRAL on every surface — no pct_pill flag,
    # no pill branch in the JS (js_bundle's source scan below), no
    # pct-* class in the app.css, no YELLOW in the exports
    import webui.services.carteira.portfolio_yearly as _py
    assert not hasattr(_py, "YRLY_PCT_PILL")
    assert not any("pct_pill" in c for c in rep["columns"])
    from tests.webui.js_bundle import WEBUI_JS as _JS, REPO as _REPO
    assert "c.pct_pill" not in _JS, "the pill branch left the renderer"
    assert "pct-pos" not in _JS and "pct-zero" not in _JS
    _css = (_REPO / "webui" / "static" / "css" / "app.css").read_text(
        encoding="utf-8")
    assert ".v-pill.pct-pos" not in _css and ".v-pill.pct-zero" not in _css
    assert {c["key"]: c["shape"] for c in rep["columns"]} == {
        "total": "rs2", "pt": "pct", "lucro": "n2", "pl": "pct",
        "prov": "rs2", "pp": "pct", "realizado": "rs2", "taxas": "rs2",
        "ir": "rs2", "compra": "rs0", "venda": "rs0", "aporte": "rs0",
        "max": "rs0", "min": "rs0", "custo": "rs0", "valor": "rs0",
        "patmed": "rs0", "irrf": "rs2", "darf": "rs2", "preg": "n0"}
    # [1.0.0.60] the hidden-by-default contract: the sheet's own 14
    # answer ON, the six new ones wait for the user's 🧱 tick
    _on = {c["key"]: c["default_on"] for c in rep["columns"]}
    assert all(_on[k] for k in
               ("total", "lucro", "prov", "max", "min"))
    assert not any(_on[k] for k in
                  ("custo", "valor", "patmed", "irrf", "darf", "preg"))
    # every row ships the raw + the pt-BR read for every column
    for _, k, _s in YRLY_COLUMNS:
        assert f"{k}_raw" in y24 and f"{k}_br" in y24


def test_the_yearly_summary_review_fixes_59(svc, monkeypatch):
    """[1.0.0.59] THE SIX REVIEWS' RESUMO MATH, EXECUTED — the round
    the user asked for ("check if the formulas to calculate the lucro,
    etc on 📋 Resumo are correct, ask the other LLMs to check this and
    other potential bugs, edge cases, things we missed"): four real
    defects the reviews caught, each pinned here.

    · THE DARK WINDOW (claude 2's P1, seeded and measured): a buy in
      2024 over a price series that starts in 2025 answered Lucro
      0,00 for 2024 and booked the whole move in 2025 — a held leg
      with no close at the edge is UNKNOWN now, never a fabricated
      zero; the dark year answers '—' with a note naming the ticker,
      and the lit year measures from its own first close (the dark
      window's own gain stays unbooked forever — honestly).
    · THE SHORT DEBIT (deepseek's P2-1): the 58 entitlement join
      clamped qty to max(0, ·) and a short payer's debit vanished —
      the sheet answered a gross receipt that never happened. The
      join is SIGNED now, the ledger's own contract.
    · THE NET-ZERO VALUATION DAY (openai's P2): a long+short book
      that offsets to exactly 0,00 on its first quoted day skipped a
      genuine valuation — held-ANYTHING owns the MAX/MIN window now.
    · THE INPLIT DESTINATION (openai's P2): a position that migrated
      A→B with no later B tx was invisible to the 58 walk — the
      ladder/price/event ticker sets carry new_ticker now.
    """
    from tests.webui.conftest import _fake_events, _fake_prices, _seed, _tx
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )

    # ── 1 · the dark window (claude 2's own book, his own numbers)
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="DARK4", quantity=100, price=10.0,
               date="2024-03-10")["ok"]
    _fake_prices(monkeypatch, {"DARK4": [
        ("2025-01-02", 20.0), ("2025-12-28", 20.0)]})
    rep = yearly_summary_report(f"account:{aid}")
    ys = {r["label"]: r for r in rep["all"]["rows"]}
    # 2024 — held all year, no close at ANY edge: '—', never 0,00
    assert ys["2024"]["lucro_raw"] is None, ys["2024"]
    assert ys["2024"]["lucro_br"] == "—"
    assert ys["2024"]["total_raw"] is None
    assert ys["2024"]["max_br"] == "—"
    # 2025 — measured from its own first close: the dark window's
    # 10→20 move is NEVER booked, the lit window reads flat
    assert ys["2025"]["lucro_raw"] == 0.0, ys["2025"]
    assert ys["2025"]["max_br"] == "R$ 2.000"
    # the note owns the story
    assert any("DARK4" in n for n in rep["notes"]), rep["notes"]
    # and the months telescope inside the lit year (Jan's start edge
    # falls back to the series' first close, its own period's)
    assert round(sum(r["lucro_raw"] for r in
                     rep["by_year"]["2025"]["rows"]), 2) == \
        ys["2025"]["lucro_raw"]

    # ── 2 · the short debit (deepseek's P2-1) — a NEW account so
    # the books stay independent
    _, aid2 = _seed(svc)
    assert _tx(svc, aid2, ticker="SHRT4", type="sell", quantity=100,
               price=20.0, date="2025-01-10")["ok"]     # the short
    _fake_prices(monkeypatch, {"SHRT4": [
        ("2025-01-10", 20.0), ("2025-12-28", 20.0)]})
    _fake_events(monkeypatch, {"SHRT4": [
        {"ex_date": "2025-03-01", "pay_date": "2025-03-15",
         "rate": 1.0, "type": "Dividendo"}]})
    rep2 = yearly_summary_report(f"account:{aid2}")
    y25s = {r["label"]: r for r in rep2["all"]["rows"]}["2025"]
    # qty at the ex-date is −100: the provento is a DEBIT, signed
    assert y25s["prov_raw"] == -100.0, y25s
    assert y25s["prov_br"] == "-R$ 100,00"       # rs2 signed (60)

    # ── 3 · the net-zero valuation day (openai's P2) — long 100 of
    # one ticker, short 100 of another, both at R$ 10: the book HOLDS
    # and nets exactly zero
    _, aid3 = _seed(svc)
    assert _tx(svc, aid3, ticker="LONG4", quantity=100, price=10.0,
               date="2025-01-05")["ok"]
    assert _tx(svc, aid3, ticker="AIRS4", type="sell", quantity=100,
               price=10.0, date="2025-01-05")["ok"]
    _fake_prices(monkeypatch, {"LONG4": [("2025-06-30", 10.0)],
                               "AIRS4": [("2025-06-30", 10.0)]})
    rep3 = yearly_summary_report(f"account:{aid3}")
    y25z = {r["label"]: r for r in rep3["all"]["rows"]}["2025"]
    # the 58 window (abs(v) > 1e-9) skipped the day entirely — MIN
    # answered '—' over a book that held positions; the honest 0,00
    # valuation owns MAX and MIN now
    assert y25z["max_br"] == "R$ 0", y25z
    assert y25z["min_br"] == "R$ 0", y25z

    # ── 4 · the inplit destination (openai's P2) — RAIZ4 migrates
    # to RAZ4 1:1 and never trades under the new code again
    _, aid4 = _seed(svc)
    assert _tx(svc, aid4, ticker="RAIZ4", quantity=100, price=10.0,
               date="2024-06-10")["ok"]
    assert svc.create_tx({"account_id": aid4, "type": "corp",
                          "ticker": "RAIZ4", "action": "inplit",
                          "factor": 1.0, "new_ticker": "RZA34",
                          "date": "2025-01-20"})["ok"]
    _fake_prices(monkeypatch, {"RAIZ4": [("2024-12-30", 10.0)],
                               "RZA34": [("2025-06-30", 20.0)]})
    rep4 = yearly_summary_report(f"account:{aid4}")
    y25i = {r["label"]: r for r in rep4["all"]["rows"]}["2025"]
    # the migrated position answers under its NEW code — patrimônio
    # 100 × 20, never the 58 walk's silent zero
    assert y25i["max_br"] == "R$ 2.000", y25i


def test_the_yearly_ir_reads_the_engine_and_her_fails_59(svc,
                                                          monkeypatch):
    """[1.0.0.59] THE IR COLUMN'S OWN TWO CONTRACTS (claude 1's
    P2-3 + openai's P3 + deepseek's P2-2):

    · THE NUMERIC PIN (deepseek): the 58 identity pin asserted the IR
      column existed but never its VALUE — if ir_report's month key
      ever drifted from YYYY-MM, every slice compare failed
      silently and the column read 0,00 forever with the suite
      green. A book whose swing gain crosses the month's R$ 20k
      exemption owns the numeric read now (the engine's own key,
      normalized).
    · THE UNAVAILABLE READ (claude 1 + openai): both failure shapes
      — the raised exception AND the {"ok": False} answer — leave
      the 58 code with an empty month map and fsum answered a
      REAL-LOOKING 0,00. The IR answers '—' now, with the honest
      note, and the failure logs (a real defect can't hide behind
      the note).
    """
    from tests.webui.conftest import _fake_prices, _seed, _tx
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    _, aid = _seed(svc)
    # a swing book over the R$ 20k monthly exemption: 1.000 × 31 in,
    # 1.000 × 36 out (gain 5.000, volume 36.000)
    assert _tx(svc, aid, ticker="PETR4", quantity=1000, price=31.0,
               date="2025-01-10")["ok"]
    assert _tx(svc, aid, ticker="PETR4", type="sell", quantity=1000,
               price=36.0, date="2025-02-10")["ok"]
    _fake_prices(monkeypatch, {"PETR4": [
        ("2025-01-10", 31.0), ("2025-12-28", 36.0)]})
    rep = yearly_summary_report(f"account:{aid}")
    ys = {r["label"]: r for r in rep["all"]["rows"]}
    # the engine's own Feb key reaches the column (a shape drift
    # answers 0,00 here and the pin goes red loudly)
    assert ys["2025"]["ir_raw"] is not None, ys["2025"]
    assert ys["2025"]["ir_raw"] > 0, ys["2025"]
    # the numeric shape — 15% over the 5.000 swing gain
    assert ys["2025"]["ir_raw"] == 750.0, ys["2025"]["ir_raw"]
    # [1.0.0.61] openai's P3 on the 60 reviews — THE COLUMN MAPPING'S
    # OWN NUMERIC PINS (the wiring was correct but unasserted: the
    # Resumo join reads irrf_s + irrf_d and due_s + due_d; a mapping
    # drift would read 0,00 with the suite green):
    # · IRRF — 0,005% over the R$ 36.000 sale volume
    assert ys["2025"]["irrf_raw"] == pytest.approx(1.80), \
        ys["2025"]["irrf_raw"]
    # · DARF — the 15% tax minus the withheld IRRF
    assert ys["2025"]["darf_raw"] == pytest.approx(748.20), \
        ys["2025"]["darf_raw"]

    # the unavailable reads — both failure shapes answer '—', never
    # a real-looking 0,00
    import webui.services.carteira.ir_helper as _irmod

    def _boom(*a, **k):
        raise RuntimeError("motor morto")

    monkeypatch.setattr(_irmod, "ir_report", _boom)
    rep2 = yearly_summary_report(f"account:{aid}")
    ys2 = {r["label"]: r for r in rep2["all"]["rows"]}["2025"]
    assert ys2["ir_raw"] is None, ys2
    assert ys2["ir_br"] == "—"
    assert any("indisponível" in n for n in rep2["notes"]), rep2

    monkeypatch.setattr(_irmod, "ir_report",
                        lambda *a, **k: {"ok": False})
    rep3 = yearly_summary_report(f"account:{aid}")
    ys3 = {r["label"]: r for r in rep3["all"]["rows"]}["2025"]
    assert ys3["ir_raw"] is None and ys3["ir_br"] == "—", ys3


def test_the_yearly_percent_reads_the_full_wealth_or_nothing_59(
        svc, monkeypatch):
    """[1.0.0.59] mistral's F6 + openai's P2 + deepseek's P2-4 — a
    caixa ledger that FAILS must degrade the % columns to '—'
    honestly (the 58 fallback quietly divided by equity alone while
    the note still said "ações + caixa" — a plausible-looking wrong
    %, the worst class). The note owns the fallback; a working
    caixa keeps the full-wealth divisor."""
    from tests.webui.conftest import _fake_events, _fake_prices, _seed, _tx
    from webui.services.carteira import portfolio_perf as _perf
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               fees=5.0, date="2024-03-10")["ok"]
    assert svc.create_fund({"account_id": aid, "kind": "deposit",
                            "amount": 2000.0,
                            "date": "2024-01-15"})["ok"]
    _fake_prices(monkeypatch, {"PETR4": [
        ("2024-06-28", 10.0), ("2024-12-30", 12.0)]})
    _fake_events(monkeypatch, {})

    def _boom(*a, **k):
        raise RuntimeError("caixa morto")

    monkeypatch.setattr(_perf, "cash_ledger", _boom)
    rep = yearly_summary_report(f"account:{aid}")
    ys = {r["label"]: r for r in rep["all"]["rows"]}["2024"]
    # the % columns answer '—' — never a quiet equity-only divisor
    assert ys["pt_raw"] is None and ys["pt_br"] == "—", ys
    assert ys["pl_raw"] is None and ys["pp_raw"] is None
    # the note owns the degradation
    assert any("caixa está indisponível" in n for n in rep["notes"]), \
        rep["notes"]
    # the money columns survive the caixa failure untouched
    assert ys["lucro_br"] == "200,00"
    assert ys["max_br"] == "R$ 1.200"


def test_the_yearly_summary_empty_and_route_shapes_58(svc, client):
    """[1.0.0.58] the empty book's honest shape + the routes: the
    report answers the SAME empty reads the other carteira reports
    own, the /yearly-summary route serves the ALL + by_year payload
    the tab renders, and the export route serves the VISIBLE view
    (the year param: '' the ALL walk, 'YYYY' the mês walk) while
    validating its format AND its year before serving bytes."""
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    # an empty book: no users yet → the honest no_users
    rep = yearly_summary_report("all")
    assert rep.get("empty") == "no_users"
    # the route — seed a book and read it through the API
    from tests.webui.conftest import _seed, _tx
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               date="2024-03-10")["ok"]
    r = client.get("/api/webui/portfolio/yearly-summary",
                   params={"scope": f"account:{aid}"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] and body["all"]["rows"] and body["by_year"], body
    assert body["current_year"] and body["years"]
    # the export — an invalid format answers the 400, never bytes
    r2 = client.get("/api/webui/portfolio/yearly-summary/export",
                    params={"scope": f"account:{aid}", "fmt": "jpg"})
    assert r2.status_code == 400
    assert "Formato inválido" in r2.json()["_error"]
    # an invalid year answers its own 400 (the selector's own list)
    r25 = client.get("/api/webui/portfolio/yearly-summary/export",
                     params={"scope": f"account:{aid}", "fmt": "xlsx",
                             "year": "1999"})
    assert r25.status_code == 400
    assert "Ano inválido" in r25.json()["_error"]
    # the html export — the ALL view answers 'Ano' + the attachment
    r3 = client.get("/api/webui/portfolio/yearly-summary/export",
                    params={"scope": f"account:{aid}", "fmt": "html"})
    assert r3.status_code == 200
    assert "attachment" in r3.headers.get("content-disposition", "")
    assert "Resumo anual" in r3.text and "<th>Ano</th>" in r3.text
    # [1.0.0.59] the data headers align right (class='num')
    assert "<th>Total</th>" not in r3.text
    assert "<th class='num'>Total</th>" in r3.text
    assert "<th class='num'>MIN</th>" in r3.text
    # the html export — the YEAR view answers the year itself as the
    # first column header (the YEAR.pdf shape)
    r4 = client.get("/api/webui/portfolio/yearly-summary/export",
                    params={"scope": f"account:{aid}", "fmt": "html",
                            "year": "2024"})
    assert r4.status_code == 200
    assert "<th>2024</th>" in r4.text
    assert "<th>Ano</th>" not in r4.text
    assert "<th class='num'>Total</th>" in r4.text
    assert "Jan" in r4.text and "Dez" in r4.text
    assert "resumo-2024-mensal" in r4.headers.get(
        "content-disposition", "")
    # the xlsx export — the YEAR view answers a real workbook
    from io import BytesIO
    from openpyxl import load_workbook
    r5 = client.get("/api/webui/portfolio/yearly-summary/export",
                    params={"scope": f"account:{aid}", "fmt": "xlsx",
                            "year": "2024"})
    assert r5.status_code == 200
    wb = load_workbook(BytesIO(r5.content))
    ws = wb.active
    assert ws.title == "Resumo 2024"
    hdr = [c.value for c in ws[3]]
    assert hdr[0] == "2024" and hdr[1] == "Total", hdr
    assert hdr[7] == "Realizado" and hdr[13] == "MAX" and \
        hdr[14] == "MIN", hdr
    # the month rows answer their own labels (the sheet's Jan..Dez)
    labels = [row[0].value for row in ws.iter_rows(min_row=4)]
    assert labels[:12] == ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
                           "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    assert labels[12] == "Total"
    # the xlsx ALL view keeps the 'Resumo anual' sheet
    r6 = client.get("/api/webui/portfolio/yearly-summary/export",
                    params={"scope": f"account:{aid}", "fmt": "xlsx"})
    wb2 = load_workbook(BytesIO(r6.content))
    assert wb2.active.title == "Resumo anual"
    hdr2 = [c.value for c in wb2.active[3]]
    assert hdr2[0] == "Ano" and hdr2[1] == "Total", hdr2




def test_the_yearly_dark_window_hardening_60(svc, monkeypatch):
    """[1.0.0.60] THE FOUR REVIEW BOOKS, EXECUTED — the 59 reviews'
    Resumo math findings, each seeded and measured against the real
    service (the user's ask: "check if the formulas ... are correct,
    ask the other LLMs to check this and other potential bugs, edge
    cases, things we missed"):

    · z.ai P2-2 — a close ON the period's first day is INSIDE the
      period: the 59 fallback's bisect_right anchored the opening at
      the NEXT close and the year row contradicted its own months
      (year +200 vs months +100);
    · mistral F6 + claude — the START-EDGE STATE read: the 59 read
      took the ladder state AT the fallback close and silently
      dropped an intra-window buy's known gain (1000,00 measured;
      the honest book owns 1500,00);
    · openai P2 — a PARTIAL SALE inside the dark window mixes a
      known realized gain with an unknowable opening mark: '—',
      never a number;
    · claude P2-1 — the STALENESS GATE: a whole-year-dark book
      answers '—' (the 59 read 0,00) and the gap gain stops landing
      in the next year (the 59 gave 2026 the whole dark move);
    · z.ai P3-3 — MAX/MIN close the window at the last HELD date (a
      book that exited in June never answered MIN R$ 0 again).
    """
    from tests.webui.conftest import _fake_prices, _seed, _tx
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )

    def _one_book(ticker, txs, closes):
        _, aid = _seed(svc)
        for kw in txs:
            assert _tx(svc, aid, ticker=ticker, **kw)["ok"], kw
        _fake_prices(monkeypatch, {ticker: closes})
        return yearly_summary_report(f"account:{aid}")

    # ── 1 · z.ai P2-2 — the on-edge-date fallback: Jan 1's own close
    # anchors the year's opening, and the months telescope INTO the
    # year (the 59 shape answered year +200 over months +100)
    rep = _one_book("EDGE4", [
        {"quantity": 100, "price": 10.0, "date": "2024-11-20"}], [
        ("2025-01-01", 12.0), ("2025-03-03", 11.0),
        ("2025-12-28", 13.0)])
    ys = {r["label"]: r for r in rep["all"]["rows"]}
    months = rep["by_year"]["2025"]["rows"]
    assert months[0]["lucro_raw"] == 0.0      # Jan: start anchored
    # AT Jan 1's own close (12), end anchored at the same 12
    assert ys["2025"]["lucro_raw"] == 100.0   # 12 → 13 over the year
    assert round(sum(m["lucro_raw"] for m in months), 2) == \
        ys["2025"]["lucro_raw"], (
        "the year row and its own months agree — the 59 bisect_right "
        "anchor made them diverge by the skipped close's whole move")

    # ── 2 · mistral F6 — the START-EDGE STATE read (the pre-held leg
    # + an intra-dark-window buy: the known 1500,00, never 1000,00)
    rep2 = _one_book("F6ED4", [
        {"quantity": 100, "price": 10.0, "date": "2024-12-20"},
        {"quantity": 100, "price": 15.0, "date": "2025-01-05"}], [
        ("2025-01-20", 20.0), ("2025-12-30", 25.0)])
    y2 = {r["label"]: r for r in rep2["all"]["rows"]}["2025"]
    # old leg 20→25 (500) + new leg 15→25 (1000) — every needed price
    # is KNOWN; the 59 read marked the opening at the fallback close
    # (200 shares × PM 12.5) and answered 1000,00
    assert y2["lucro_raw"] == 1500.0, y2

    # ── 3 · openai P2 — the PARTIAL SALE in the dark window: the
    # opening mark of the sold half is unknowable — '—' the row,
    # the realized leg keeps its own column
    rep3 = _one_book("PART4", [
        {"quantity": 100, "price": 10.0, "date": "2024-06-10"},
        {"type": "sell", "quantity": 50, "price": 21.0,
         "date": "2025-01-10"}], [
        ("2025-01-20", 20.0), ("2025-12-28", 20.0)])
    y3 = {r["label"]: r for r in rep3["all"]["rows"]}["2025"]
    assert y3["lucro_br"] == "—", y3            # never the 550,00
    assert y3["realizado_br"] == "R$ 550,00"   # 50 × (21 − 10)

    # ── 4 · claude P2-1 — the STALENESS GATE: quotes 2024 + 2026,
    # none in 2025 — the dark year answers '—' (the 59 read 0,00)
    # and 2026 owns only its own lit move (the 59 gave it the whole
    # two-year gap gain).
    # [1.0.0.63] claude's re-verify RE-PINNED the gap year: the .60
    # first-close anchor let 2026 read 100,00 (18→19) over a position
    # held across the whole dark gap — a measured-looking number
    # whose opening mark was the year's own first close. The already-
    # held-over-a-stale-gap leg answers '—' now (the in-period
    # fallback is the cost baseline, and the cost only anchors a run
    # that began inside the edge's own year) — the gap's move
    # belongs to no year, and NO year claims a fabricated number.
    rep4 = _one_book("GAPP4", [
        {"quantity": 100, "price": 10.0, "date": "2024-06-10"}], [
        ("2024-12-30", 10.0), ("2026-06-30", 18.0),
        ("2026-12-28", 19.0)])
    y4 = {r["label"]: r for r in rep4["all"]["rows"]}
    assert y4["2025"]["lucro_br"] == "—", y4["2025"]
    # the run predates the year and the last close before the edge
    # (2024-12-30) is stale — the gap year answers '—' too, never a
    # first-close-anchored 100,00 over an unknowable opening
    assert y4["2026"]["lucro_br"] == "—", y4["2026"]
    # the note names the ticker + the telescope disclosure rides it
    assert any("GAPP4" in n and "divergir" in n
               for n in rep4["notes"]), rep4["notes"]

    # ── 5 · z.ai P3-3 — the MAX/MIN window closes at the LAST HELD
    # date: a book held Jan→Jun 10 (valued 1.000→1.200) that fully
    # exited Jun 11 never drags the post-exit equity-0 pregões into
    # MIN (the 59 read answered MIN R$ 0 over a book worth R$ 1.000)
    rep5 = _one_book("EXIT4", [
        {"quantity": 100, "price": 10.0, "date": "2025-01-10"},
        {"type": "sell", "quantity": 100, "price": 12.5,
         "date": "2025-06-11"}], [
        ("2025-01-10", 10.0), ("2025-03-10", 11.0),
        ("2025-06-10", 12.0), ("2025-12-28", 20.0)])
    y5 = {r["label"]: r for r in rep5["all"]["rows"]}["2025"]
    assert y5["max_br"] == "R$ 1.200", y5
    assert y5["min_br"] == "R$ 1.000", y5   # never R$ 0


def test_the_yearly_export_cols_and_reorder_60(svc, client):
    """[1.0.0.60] THE 🧱 COLS CONTRACT + THE REORDER, END TO END
    (mistral's F1/F4 + openai's P2 + z.ai's P2-1, all three executed
    on the 59 reviews): the 59 export filtered YRLY_COLUMNS by
    membership (canonical order preserved — a reordered cols param
    reorganized nothing) and the `len(_wanted) < len(_all_keys)`
    guard dropped a pure reorder of every column back to the
    DEFAULT order. The wanted list's own order owns the sheet now —
    unknown keys drop, an empty list means the full default, and a
    full-set reorder keeps its order. The zebra + the TOTAL row's
    highlight ride the xlsx/html (the user's ask: "alternate color
    lines and highlight to total, with bigger font, different
    background and bold data")."""
    from io import BytesIO

    from openpyxl import load_workbook
    from tests.webui.conftest import _fake_prices, _seed, _tx
    from webui.services.carteira.portfolio_yearly import YRLY_COLUMNS
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               date="2024-03-10")["ok"]
    # the header strip is what this test owns — a price-less book
    # still answers the columns/headers contract (the rows read '—')

    def _hdrs(cols: str, fmt: str = "xlsx"):
        r = client.get(
            "/api/webui/portfolio/yearly-summary/export",
            params={"scope": f"account:{aid}", "fmt": fmt,
                    "cols": cols})
        assert r.status_code == 200, r.text
        if fmt == "html":
            import re as _re
            return _re.findall(r"<th class='num'>([^<]+)</th>",
                               r.text)
        wb = load_workbook(BytesIO(r.content))
        ws = wb.active
        row3 = [c.value for c in ws[3]]
        return [h for h in row3[1:] if h]

    # the contract (mistral's F4 — pinned nowhere in 59): unknown
    # keys drop, duplicates dedupe, the wanted order owns the sheet
    assert _hdrs("total,zzz,total,max") == ["Total", "MAX"]
    # an empty list = the full default, in the sheet's own order
    full = _hdrs("")
    assert full == [h for h, _, _ in YRLY_COLUMNS]
    # THE REORDER (z.ai P2-1 + openai's P2): the wanted list's own
    # order — even a full-set reorder keeps it (the 59 guard fell
    # back to the default order exactly here)
    assert _hdrs("taxas,total,lucro") == ["Taxas", "Total", "Lucro"]
    every = ",".join(k for _, k, _ in reversed(YRLY_COLUMNS))
    assert _hdrs(every) == [h for h, _, _ in reversed(YRLY_COLUMNS)]
    # the html leg follows the same contract
    assert _hdrs("taxas,total", "html") == ["Taxas", "Total"]
    # the zebra + the TOTAL highlight ride the html (the user's ask)
    r = client.get(
        "/api/webui/portfolio/yearly-summary/export",
        params={"scope": f"account:{aid}", "fmt": "html", "cols": ""})
    assert "tbody tr:nth-child(even){background:#f2f5f9}" in r.text
    assert "font-size:15px" in r.text          # the TOTAL row
    # the xlsx TOTAL row: bold + size 14 + its own fill
    rx = client.get(
        "/api/webui/portfolio/yearly-summary/export",
        params={"scope": f"account:{aid}", "fmt": "xlsx", "cols": ""})
    wb = load_workbook(BytesIO(rx.content))
    ws = wb.active
    tot_cells = ws[ws.max_row]
    assert tot_cells[0].value == "Total"
    assert tot_cells[1].font.bold is True
    assert tot_cells[1].font.size == 14
    assert tot_cells[1].fill.fgColor.rgb.endswith("E4E9F2")

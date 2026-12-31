"""tests/webui/test_resumo_math_63.py — [1.0.0.63] claude's re-verify
round's own pins (the two .59 books that were STILL wrong at HEAD,
measured live by claude at the 62 commit and confirmed by the .63
build before this fix landed):

  · THE MONTH-SUM BOOK (book D): bought Jan-10, quotes start
    March-15 — the year read 300,00 while the months summed 100,00:
    the dark-window fallback priced the opening at the period's own
    first close and the purchase→first-close move appeared in NO
    month. The opening is marked AT COST when the run began inside
    the edge's own year ("start from cost instead (Δ = 0), as the
    year row does") — the months telescope into the year by
    construction now.
  · THE GAP BOOK (book G): held since 2022, quotes stop mid-2023,
    resume Dec-2025 — 2024 read '—' but 2025 read 0,00 (the Dec
    close priced the opening over the whole dark gap): a fabricated
    number. An already-held run whose series carries only STALE
    closes at the edge answers '—' — the gap's move belongs to no
    year.
"""
from __future__ import annotations

import datetime as dt
from unittest import mock

import pytest

from tests.webui.conftest import _seed, _tx
import webui.services.carteira.portfolio_yearly as pymod
from webui.services.carteira.portfolio_yearly import yearly_summary_report


def _run(svc, monkeypatch, prices, book):
    _, aid = _seed(svc)
    for tx in book:
        assert _tx(svc, aid, **tx)["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2026, 12, 31))
    monkeypatch.setattr(pymod._perf, "_price_map",
                        lambda tk, a, b: prices)
    return yearly_summary_report(f"account:{aid}")


class TestTheMonthSumBook:
    """Book D — bought Jan-10 @10, quotes start Mar-15 @12, Dec-30
    @13. The year row measures 300,00 (cost→end via not-held-at-edge);
    the months must SUM to it (Mar 200 + Dez 100), the purchase→first-
    close move owned by the month the quotes lit."""

    BOOK = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 10.0, "date": "2025-01-10"}]
    PRICES = (["2025-03-15", "2025-12-30"], [12.0, 13.0])

    def test_the_year_row_reads_cost_to_end(self, svc, monkeypatch):
        rep = _run(svc, monkeypatch, self.PRICES, self.BOOK)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2025"]["lucro_raw"] == 300.0

    def test_the_months_sum_to_the_year(self, svc, monkeypatch):
        rep = _run(svc, monkeypatch, self.PRICES, self.BOOK)
        months = rep["by_year"]["2025"]["rows"]
        by_label = {r["label"]: r for r in months}
        # the dark months (no close at all) stay '—'
        assert by_label["Jan"]["lucro_raw"] is None
        assert by_label["Fev"]["lucro_raw"] is None
        # March opens AT COST — the 10→12 move the .62 walk dropped
        assert by_label["Mar"]["lucro_raw"] == 200.0
        # the lit months telescope: 12→13 rides Dez
        assert by_label["Dez"]["lucro_raw"] == 100.0
        lit = [m["lucro_raw"] for m in months
               if m["lucro_raw"] is not None]
        assert round(sum(lit), 2) == 300.0, (
            "the months must telescope into the year — the year owns "
            "the cost→end move and the months own it in pieces")


class TestTheGapBook:
    """Book G — held since 2022 @11, quotes stop mid-2023 and resume
    Dec-2025 @30. The 2025 row must answer '—' (the .62 read 0,00 —
    the Dec close priced the opening over the whole dark gap): the
    gap's move belongs to no year, and no year claims a fabricated
    number."""

    BOOK = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 11.0, "date": "2022-03-10"}]
    PRICES = (["2022-06-30", "2023-06-30", "2025-12-15",
               "2025-12-30"], [11.0, 11.0, 30.0, 30.0])

    def test_the_gap_years_answer_none(self, svc, monkeypatch):
        rep = _run(svc, monkeypatch, self.PRICES, self.BOOK)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        # 2024: no closes at all — '—' (the .60 staleness gate)
        assert ys["2024"]["lucro_br"] == "—"
        # 2025: the stale-close gap — '—', never the .62's 0,00
        assert ys["2025"]["lucro_br"] == "—", (
            "an already-held run over a stale-quote gap answers "
            "'—' — the Dec close cannot price the opening")
        # the lit years still read their own honest numbers
        assert ys["2022"]["lucro_raw"] == 0.0
        assert ys["2023"]["lucro_raw"] == 0.0

    def test_a_same_year_run_over_the_gap_reads_cost(
            self, svc, monkeypatch):
        """The .63 cost baseline guards the run that began INSIDE
        the edge's own year: a buy in 2025 over a series that only
        lights up in Dec-2025 measures cost→end (the year owns the
        whole move — the not-held-at-edge twin, never '—')."""
        book = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
                 "price": 11.0, "date": "2025-02-10"}]
        prices = (["2025-12-15", "2025-12-30"], [30.0, 30.0])
        rep = _run(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2025"]["lucro_raw"] == 1900.0, (
            "the run began inside 2025 — cost 11 → close 30 × 100")

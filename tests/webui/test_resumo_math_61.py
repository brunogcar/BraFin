"""tests/webui/test_resumo_math_61.py — [1.0.0.61] THE RESUMO
MATH HARDENINGS' OWN PINS (z.ai P2-1/P3-2/P3-8 + openai's split
repro, all executed):

  · THE SYMMETRIC VETO — |run_qty| falling catches a long sell AND
    a short COVER; a short ADD (which realizes nothing) no longer
    false-vetoes;
  · THE CORP-ACTION VETO — a factor-carrying action (split/group/
    bonus) inside the dark window poisons the fallback (the edge
    state's pre-action qty/PM cannot be marked at a post-action
    close — openai's 2-for-1 repro answered a phantom +R$ 500);
  · THE COMPLETE DARK BADGE — the row badge and the report's note
    name EVERY darkening ticker (the .60 early-return stopped the
    ladder walk at the first one);
  · THE CLOSE-FREE CUSTO — Σ q×PM needs no cotação: a dark END
    edge no longer blanks the Custo column.
"""
from __future__ import annotations

import pytest

from tests.webui.conftest import _fake_events, _fake_prices, _seed, _tx
from webui.services.carteira.portfolio_yearly import yearly_summary_report


def _freeze_today(monkeypatch):
    from datetime import date as _fdate
    import webui.services.carteira.portfolio_yearly as _pymod
    monkeypatch.setattr(_pymod, "_brazil_today",
                        lambda: _fdate(2026, 12, 31))


def _row(rep, year, label=None):
    block = rep["by_year"][str(year)]
    rows = block["rows"] if label else block["total"]
    if label:
        return next(r for r in rows if r["label"] == label)
    return rows


class TestTheSymmetricVeto:
    """[1.0.0.61] z.ai P2-1 — the sold-in-window veto owns BOTH
    directions now (the .60 signed compare let a short COVER ship a
    confident number while a short ADD false-vetoed)."""

    def _short_cover_book(self, svc, monkeypatch):
        """Short 100 @10 (2024); cover 50 @12 INSIDE the dark window
        (2025-01-10, before the first close 2025-01-20); end close 8."""
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", type="sell",
                   quantity=100, price=10.0, date="2024-06-10")["ok"]
        assert _tx(svc, aid, ticker="PETR4", type="buy",
                   quantity=50, price=12.0, date="2025-01-10")["ok"]
        _fake_prices(monkeypatch, {"PETR4": [
            ("2025-01-20", 8.0), ("2025-06-30", 8.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        return yearly_summary_report(f"account:{aid}")

    def test_a_short_cover_inside_the_dark_window_answers_none(
            self, svc, monkeypatch):
        rep = self._short_cover_book(svc, monkeypatch)
        row = _row(rep, 2025)
        assert row["lucro_raw"] is None, (
            "a cover mixes a known realized leg with an unknowable "
            "opening mark — '—', never a confident number")
        # the realized leg is known and carries: 50 × (10 − 12)
        assert row["realizado_raw"] == pytest.approx(-100.0)
        # the badge names the darkening ticker
        assert row.get("dark") == ["PETR4"]

    def test_a_short_add_inside_the_dark_window_stays_measurable(
            self, svc, monkeypatch):
        """The .60 signed compare FALSE-vetoed the add (−100→−200 is
        an increase — nothing realized); the abs() read leaves the
        fallback honest: only the new short's post-observable loss
        rides the year (−200), the old leg's gap gain belongs to no
        year."""
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", type="sell",
                   quantity=100, price=10.0, date="2024-06-10")["ok"]
        assert _tx(svc, aid, ticker="PETR4", type="sell",
                   quantity=100, price=6.0, date="2025-01-15")["ok"]
        _fake_prices(monkeypatch, {"PETR4": [
            ("2025-01-20", 8.0), ("2025-06-30", 8.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        rep = yearly_summary_report(f"account:{aid}")
        row = _row(rep, 2025)
        # PM after the add: (100×10 + 100×6)/200 = 8
        assert row["lucro_raw"] == pytest.approx(-200.0)
        assert row.get("dark") is None


class TestTheCorpActionVeto:
    """[1.0.0.61] openai's split repro — a 2-for-1 split inside the
    dark window used to answer a phantom +R$ 500 on a value-neutral
    event (the edge state's 100 pre-split shares marked at the
    post-split close)."""

    def test_a_split_inside_the_dark_window_answers_none(
            self, svc, monkeypatch):
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=100,
                   price=10.0, date="2024-06-10")["ok"]
        svc.create_tx({"account_id": aid, "ticker": "PETR4",
                       "type": "corp", "action": "split",
                       "factor": 2.0, "date": "2025-01-05"})
        _fake_prices(monkeypatch, {"PETR4": [
            ("2025-01-20", 5.0), ("2025-06-30", 5.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        rep = yearly_summary_report(f"account:{aid}")
        row = _row(rep, 2025)
        assert row["lucro_raw"] is None, (
            "a factor-carrying corp action inside the dark window "
            "changes the unit of account — the fallback must not "
            "mark a pre-action state at a post-action close")
        assert row.get("dark") == ["PETR4"]

    def test_a_split_outside_the_dark_window_stays_measurable(
            self, svc, monkeypatch):
        """The veto owns the DARK window alone — a split with a lit
        anchor keeps its normal read (the ladder's own PM adjust
        carries the value-neutral economics)."""
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=100,
                   price=10.0, date="2024-06-10")["ok"]
        svc.create_tx({"account_id": aid, "ticker": "PETR4",
                       "type": "corp", "action": "split",
                       "factor": 2.0, "date": "2024-11-05"})
        _fake_prices(monkeypatch, {"PETR4": [
            ("2024-06-28", 10.0), ("2024-12-30", 5.0),
            ("2025-06-30", 5.0), ("2025-12-28", 5.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        rep = yearly_summary_report(f"account:{aid}")
        row = _row(rep, 2025)
        # 200 shares @ PM 5, close 5 — no gain, no loss
        assert row["lucro_raw"] == pytest.approx(0.0)
        assert row.get("dark") is None


class TestTheCompleteDarkBadge:
    """[1.0.0.61] z.ai P3-2 — the .60 early-return stopped the
    ladder walk at the FIRST darkening ticker; both legs' names ride
    the badge and the note now."""

    def test_the_badge_names_every_darkening_ticker(
            self, svc, monkeypatch):
        """PETR4 darkens via a sell inside its dark window; VALE5
        darkens via nothing-lit-inside (its series starts 2026). Two
        DIFFERENT dark branches — the .60 early-return at the first
        one hid the second."""
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=100,
                   price=10.0, date="2024-06-10")["ok"]
        assert _tx(svc, aid, ticker="PETR4", type="sell", quantity=50,
                   price=12.0, date="2025-01-10")["ok"]
        assert _tx(svc, aid, ticker="VALE5", quantity=200,
                   price=20.0, date="2024-06-10")["ok"]
        _fake_prices(monkeypatch, {
            "PETR4": [("2025-01-20", 12.0), ("2025-06-30", 13.0)],
            "VALE5": [("2026-06-30", 25.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        rep = yearly_summary_report(f"account:{aid}")
        row = _row(rep, 2025)
        assert row["lucro_raw"] is None
        assert row.get("dark") == ["PETR4", "VALE5"]
        # the report's own note names both too
        dark_note = next(n for n in rep["notes"]
                         if "Cotações insuficientes" in n)
        assert "PETR4" in dark_note and "VALE5" in dark_note


class TestTheCloseFreeCusto:
    """[1.0.0.61] z.ai P3-8 — Σ q×PM needs no cotação: a dark END
    edge blanks Valor (the market read) but Custo answers the cost
    basis."""

    def test_a_dark_end_edge_keeps_the_cost_basis(
            self, svc, monkeypatch):
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=100,
                   price=10.0, date="2025-01-10")["ok"]
        # the last close is 2025-06-30 — the 2026 END edge is dark
        _fake_prices(monkeypatch, {"PETR4": [
            ("2025-03-30", 11.0), ("2025-06-30", 12.0)]})
        _fake_events(monkeypatch, {})
        _freeze_today(monkeypatch)
        rep = yearly_summary_report(f"account:{aid}")
        row = _row(rep, 2026)
        assert row["lucro_raw"] is None      # the market read stays '—'
        assert row["valor_raw"] is None
        assert row["custo_raw"] == pytest.approx(1000.0), (
            "the cost basis is the ladder's own Σ q×PM — no close "
            "needed (z.ai P3-8)")

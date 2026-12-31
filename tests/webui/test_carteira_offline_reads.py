"""tests/webui/test_carteira_offline_reads.py — [1.0.0.40] the
user's 40-second /webui/carteira + /webui/carteira/usuario report,
pinned at the seam that caused it.

The b3-dividends SELF-HEAL (events_for(offline=False) → one network
sync per data-less ticker, sequentially, up to a 30s httpx timeout
each) rode every carteira READ path by default: directory()'s
recurrence tick → cash_ledger, positions()'s received-12m and
adjusted-cost joins, the 💰 Caixa and Evolução reports. On a machine
whose b3-dividends data is cold (or whose B3 endpoint is slow), the
page load paid the whole walk — the 40s.

The v2.1.9 contract ("the grid waits on local SQLite only; the sync
happens where the user asked for it") now covers every ledger walk:
``cash_ledger`` defaults offline=True, and the positions/agenda joins
pass it explicitly. The deliberate surfaces (the 🪙 Proventos tab's
own report, the per-ticker drill) keep the heal.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture()
def book(tmp_path, monkeypatch):
    """A one-user/one-account book holding two tickers, over a root
    where NO dividends data exists (every ticker is data-less — the
    self-heal's exact trigger).

    [1.0.0.41] THE ISOLATION, AT BIRTH: the 1.0.0.40 version of this
    fixture wrote the synthetic book to the REAL resolved data root —
    `data_file("webui_portfolio.json")` with no monkeypatch — so the
    release-verification suite REPLACED THE USER'S BOOK with this
    2-ticker store the moment they ran `python -m pytest -q` on
    their own machine (their .bak saved them). THE round's own fault,
    and the reason the session tripwire in tests/conftest.py now
    exists: this fixture isolates the root like every sibling, and
    NO test can touch the real stores again without a red suite."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from data_sources._base.catalog import data_file
    store = {
        "users": [{"id": "u1", "name": "Usuário 1",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "Conta 1",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "PETR4",
             "type": "buy", "date": "2025-01-10", "quantity": 100.0,
             "price": 35.0, "fees": 0.5, "note": ""},
            {"id": "t2", "account_id": "a1", "ticker": "VALE3",
             "type": "buy", "date": "2025-02-10", "quantity": 200.0,
             "price": 60.0, "fees": 0.5, "note": ""},
        ],
        "watchlist": [], "notas": [], "alerts": [], "recurrences": [],
    }
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(store), encoding="utf-8")
    yield


def test_directory_and_positions_never_fire_the_self_heal(
        book, monkeypatch):
    """The read paths (directory + positions + the ledger reports)
    answer on local data only — an events_for(offline=False) anywhere
    under them fails this pin loudly instead of stalling a page."""
    from webui.services.carteira import portfolio as pfmod
    from webui.services.carteira import portfolio_perf as perf
    from webui.services.carteira import portfolio_provents as prov

    svc = pfmod.portfolio_service()

    # [1.0.0.42] z.ai's P3-9: the FIRED COUNTER — without it, a
    # refactor that silently stops calling events_for at all left
    # the pin vacuously green (the stub never fired, nothing proved
    # the joins ran). The counter proves the walk actually reached
    # every offline join.
    fired = {"n": 0}

    def _no_network(self, ticker, offline=False, with_prices=True):
        """[1.0.0.41] THE STUB TAKES SELF — the class-level patch
        binds it as a method; the 1.0.0.40 shape (no self) raised
        TypeError on every call and the swallowing callers turned
        the whole pin VACUOUS (the joins failed, the excepts hid
        it, the assertions never ran). The pin is real now."""
        assert offline is True, (
            "events_for fired with offline=False on a carteira read "
            f"path ({ticker}) — the b3-dividends self-heal network "
            "sync is the user's 40-second page load")
        fired["n"] += 1
        return []

    monkeypatch.setattr(
        "webui.services.empresa.proventos.ProventosService.events_for",
        _no_network, raising=True)

    # [1.0.0.47] THE BATCH TWIN JOINS THE PIN — the grid paths read
    # events_for_many now (the batched walk), so the offline contract
    # covers both doors: either door firing with offline=False fails
    # the same way, and the fired counter proves at least one join ran.
    def _no_network_many(self, tickers, offline=True,
                         with_prices=False):
        assert offline is True, (
            "events_for_many fired with offline=False on a carteira "
            f"read path ({tickers}) — the b3-dividends self-heal "
            "network sync is the user's 40-second page load")
        fired["n"] += 1
        return {tk: [] for tk in (tickers or [])}

    monkeypatch.setattr(
        "webui.services.empresa.proventos.ProventosService."
        "events_for_many", _no_network_many, raising=True)

    d = svc.directory()
    assert d.get("status") == "ok"
    p = svc.positions("user:u1")
    assert p.get("status") == "ok"
    assert len(p.get("positions") or []) == 2
    # the ledger-reading reports ride the same contract —
    # [1.0.0.41] attribution_report joins the covered list (z.ai's
    # P2-3: it was the one read path the 1.0.0.40 sweep missed)
    assert perf.funds_report("user:u1").get("ok") is True
    assert perf.performance_report("user:u1").get("ok") is True
    assert prov.agenda_report("user:u1").get("ok") is True
    assert perf.attribution_report("user:u1").get("ok") is True
    # the walk really rode the offline joins — a silent call-removal
    # fails HERE now (the 41 pin could not see it)
    assert fired["n"] > 0, (
        "events_for/events_for_many never fired — the read paths "
        "stopped joining the provents ledger at all (the pin was "
        "vacuous)")


def test_the_ledger_default_is_offline():
    """The signature itself: cash_ledger(offline=True) by default —
    a future read surface that never says the word inherits the local
    walk, not the network one."""
    import inspect
    from webui.services.carteira import portfolio_perf as perf
    sig = inspect.signature(perf.cash_ledger)
    assert sig.parameters["offline"].default is True


def test_the_deliberate_surfaces_keep_the_heal():
    """proventos_report (the 🪙 Proventos tab) and the per-ticker
    drill (position_detail) still own the self-heal — the sync happens
    where the user asked for it, and those two surfaces are the ask."""
    import inspect
    from webui.services.carteira import portfolio_provents as prov
    src = inspect.getsource(prov.proventos_report)
    assert "offline: bool = False" in src
    det = inspect.getsource(prov.position_detail)
    assert "_events(tk)" in det        # the bare call IS the heal


# ══ [1.0.0.48] THE AGENDA PAYLOAD'S OWN SET (the user's Qtd/DPA asks)
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture()
def agenda_book(tmp_path, monkeypatch):
    """A one-account book over a root carrying one future-dated B3
    event (the agenda's own rows/received read the same payload)."""
    import sqlite3
    from core.config import cfg
    from data_sources._base.catalog import data_file
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)

    from datetime import date as _date, timedelta as _td
    ex = (_date.today() + _td(days=10)).isoformat()
    pay = (_date.today() + _td(days=30)).isoformat()

    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "dividends.db"))
    from data_sources.b3.dividends.catalog import SCHEMA_SQL as _B3S
    c.executescript(_B3S)
    c.execute(
        "INSERT INTO cash_dividends (ticker, label, isin_code, "
        "approved_on, last_date_prior, rate, related_to, payment_date) "
        "VALUES (?,?,?,?,?,?,?,?)",
        ("FRAC4", "DIVIDENDO", "BRFRACACNPR4", ex, ex, 1.25, "", pay))
    c.commit()
    c.close()
    k = sqlite3.connect(str(b3 / "cotahist.db"))
    k.execute("CREATE TABLE cotahist (symbol TEXT, isin TEXT, "
              "refdate TEXT)")
    k.execute("INSERT INTO cotahist VALUES "
              "('FRAC4','BRFRACACNPR4','2026-06-30')")
    k.commit()
    k.close()
    ddm = tmp_path / "ddm"
    ddm.mkdir(parents=True, exist_ok=True)
    (ddm / "dividends.db").write_bytes(b"")

    # the book: a position whose quantity carries the float residue
    # the OLD is_integer() shape answered "3.300,00" over
    store = {
        "users": [{"id": "u1", "name": "U1",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "C1",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "FRAC4",
             "type": "buy", "date": "2025-01-10",
             "quantity": 3300.005, "price": 10.0, "fees": 0.0,
             "note": ""},
        ],
        "watchlist": [], "notas": [], "alerts": [], "recurrences": [],
    }
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(store), encoding="utf-8")
    yield


def test_the_agenda_qty_renders_whole_shares(agenda_book):
    """[1.0.0.48] B3 quantities are WHOLE shares (the user's rule:
    "on brazilian exchange there no fraction of stock") — the OLD
    is_integer()/tolerance shapes answered "3.300,00" over a
    split-factor float residue; decimals=0 owns every Qtd cell."""
    from webui.services.carteira.portfolio_provents import agenda_report
    rep = agenda_report("user:u1")
    assert rep.get("ok") and rep.get("rows"), rep
    row = rep["rows"][0]
    assert row["qty_br"] == "3.300", (
        row["qty_br"], "a Qtd precisa ler 3.300 — ações B3 não têm "
                       "fração (o resíduo de float do fator não é uma "
                       "fração de ação)")


def test_the_agenda_rows_carry_the_dpa_chip(agenda_book):
    """[1.0.0.48] the R$/ação cell paints the payload's own
    {bg, color, range} chip — the same DPA scheme every proventos
    table wears (the user's ask on the Agenda, the Recebimentos and
    the Eventos recebidos)."""
    from webui.services.carteira.portfolio_provents import agenda_report
    rep = agenda_report("user:u1")
    assert rep.get("ok") and rep.get("rows"), rep
    row = rep["rows"][0]
    assert isinstance(row.get("dpa"), dict) and row["dpa"].get("bg"), (
        row.get("dpa"), "o chip de DPA precisa cavalgar a linha da "
                        "agenda (o payload carrega {bg, color, range})")


def test_the_live_history_years_window(monkeypatch, tmp_path):
    """[1.0.0.48] THE ANUAL PERIOD SELECTOR — the years param rides
    the walk's own window (1A = the current year, the pane's own
    shape; N>1 = from January 1st of N−1 years back) and the payload
    answers the window label the header reads."""
    import sqlite3
    from core.config import cfg
    from data_sources._base.catalog import data_file
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    store = {
        "users": [{"id": "u1", "name": "U1",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "C1",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "PETR4",
             "type": "buy", "date": "2025-01-10", "quantity": 100.0,
             "price": 35.0, "fees": 0.0, "note": ""},
        ],
        "watchlist": [], "notas": [], "alerts": [], "recurrences": [],
    }
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(store), encoding="utf-8")

    from webui.services.carteira.portfolio_perf import (
        live_history_report)
    rep = live_history_report("user:u1")
    # the default window is the current year (the 1A shape)
    assert rep.get("years") == 1, rep.get("years")
    assert rep.get("window_label"), rep.get("window_label")
    # [1.0.0.59] z.ai's P2-1 — the service reads BRASÍLIA
    # (brazil_now().date()); the host's date.today() disagrees on any
    # host east of BRT in the evening — ONE clock for both sides.
    from webui.services.carteira.portfolio_perf import _brazil_today
    import datetime as _dt
    y = _brazil_today().year
    assert rep["window_label"] == str(y), rep["window_label"]
    # the 5A window reads from January 1st four years back
    rep5 = live_history_report("user:u1", years=5)
    assert rep5.get("years") == 5
    assert rep5["window_label"] == f"{y - 4}–{y}", rep5["window_label"]
    # a nonsense window falls back to the current year (never a 500)
    rep_bad = live_history_report("user:u1", years=7)
    assert rep_bad.get("years") == 1, rep_bad.get("years")


def test_the_no_data_shape_keeps_the_period_contract(monkeypatch, tmp_path):
    """[1.0.0.50] openai's P1 on the 49 reviews — the SHIFTED-CLOCK CI
    legs' own failure, made hermetic: the walk's no-data branch (no
    daily closes AND no live point for today — a clock past the
    session, or a cotahist sync away) returned WITHOUT the period
    metadata, so the UI lost the Tudo·10A…1A selector and the
    granularity bar along with the chart. The no_data shape carries
    every window key the normal payload owns now."""
    import datetime as _dt
    from core.config import cfg
    from data_sources._base.catalog import data_file
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    store = {
        "users": [{"id": "u1", "name": "U1",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "C1",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "PETR4",
             "type": "buy", "date": "2025-01-10", "quantity": 100.0,
             "price": 35.0, "fees": 0.0, "note": ""},
        ],
        "watchlist": [], "notas": [], "alerts": [], "recurrences": [],
    }
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(store), encoding="utf-8")

    # force the no-data branch deterministically: no cotahist db at
    # all AND the live point's own read disabled (the shifted-clock
    # legs reach exactly this shape through the calendar)
    import webui.services.carteira.portfolio_perf as pp
    monkeypatch.setattr(pp, "intraday_report",
                        lambda *a, **k: (_ for _ in ()).throw(
                            RuntimeError("no live read in this pin")))

    # [1.0.0.59] the same one-clock fix (z.ai's P2-1)
    from webui.services.carteira.portfolio_perf import _brazil_today
    y = _brazil_today().year
    from webui.services.carteira.portfolio_perf import (
        live_history_report)
    rep = live_history_report("user:u1")
    assert rep.get("no_data") is True, rep
    assert rep.get("years") == 1, rep.get("years")
    assert rep.get("window_label") == str(y), rep.get("window_label")
    assert rep.get("year") == y
    assert rep.get("month_ym") == _brazil_today().strftime("%Y-%m")
    assert rep.get("labels") == []
    assert rep.get("today_live") is None
    # the 5A window answers its own label on the no-data shape too
    rep5 = live_history_report("user:u1", years=5)
    assert rep5.get("no_data") is True
    assert rep5.get("years") == 5
    assert rep5.get("window_label") == f"{y - 4}–{y}"


def test_the_month_intraday_report_shapes(tmp_path, monkeypatch):
    """[1.0.0.48] THE MENSAL INTRADIÁRIO — the month's 15m bars over
    the book's own qty-at-date grid, the gêmeos applied from the
    month's first bar (its own lazy payload, the /live-month-intraday
    route's own read)."""
    import sqlite3
    from core.config import cfg
    from data_sources._base.catalog import data_file
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    import datetime as _dt
    from webui.services.carteira.portfolio_perf import _brazil_today
    ym = _brazil_today().strftime("%Y-%m")   # [1.0.0.59] one clock
    d1 = f"{ym}-05"
    d2 = f"{ym}-10"
    store = {
        "users": [{"id": "u1", "name": "U1",
                   "created_at": "2024-01-01T00:00:00"}],
        "accounts": [{"id": "a1", "user_id": "u1", "name": "C1",
                      "broker": "XP", "created_at": "2024-01-01"}],
        "txs": [
            {"id": "t1", "account_id": "a1", "ticker": "PETR4",
             "type": "buy", "date": f"{ym}-01", "quantity": 100.0,
             "price": 35.0, "fees": 0.0, "note": ""},
        ],
        "watchlist": [], "notas": [], "alerts": [], "recurrences": [],
    }
    sp = data_file("webui_portfolio.json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(store), encoding="utf-8")

    # the intraday legs: PETR4 (10 → 11 across the month's bars) +
    # the twins; a mid-month qty step re-bases from ITS OWN date
    def _fake_series(symbols, interval="15m", rng="1d"):
        assert rng == "1mo", rng
        out = {}
        for s in symbols:
            if s == "PETR4.SA":
                out[s] = {"date": d2, "prev_close": 10.0,
                          "times": ["10:00", "11:00", "10:00", "11:00"],
                          "dates": [d1, d1, d2, d2],
                          "closes": [10.0, 10.5, 10.5, 11.0]}
            elif s == "BOVA11.SA":
                out[s] = {"date": d2, "prev_close": 100.0,
                          "times": ["10:00", "11:00", "10:00", "11:00"],
                          "dates": [d1, d1, d2, d2],
                          "closes": [100.0, 110.0, 110.0, 110.0]}
            else:
                out[s] = {"date": d2, "prev_close": 1.0,
                          "times": [], "dates": [], "closes": []}
        return {"status": "ok", "series": out, "missing": []}

    import data_sources.quotes.live as livemod
    monkeypatch.setattr(livemod, "intraday_series", _fake_series)
    from webui.services.carteira.portfolio_perf import (
        live_month_intraday_report)
    rep = live_month_intraday_report("user:u1")
    assert rep.get("ok"), rep
    assert len(rep["labels"]) == 4, rep["labels"]
    # the book's value walk: 100 × (10, 10.5, 10.5, 11)
    assert rep["values"] == [1000.0, 1050.0, 1050.0, 1100.0], rep["values"]
    # the gêmeo rides the month's first bar as the applied base
    assert rep["ibov_ok"] and rep["ibov_values"] == [
        1000.0, 1100.0, 1100.0, 1100.0], rep.get("ibov_values")
    assert rep["delta_br"], rep.get("delta_br")
    # the disclosed basis (the notes own it)
    assert any("própria escada" in n for n in rep["notes"]), rep["notes"]

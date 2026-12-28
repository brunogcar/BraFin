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

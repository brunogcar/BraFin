"""tests/webui/test_painel.py — the 🕰️ digest + the home cards'
COMPACT suite ([1.0.0.1] the reduction: the 128-test painel battery
is retired; what lives here is the digest contract — TODAY-SCOPED
proventos groups since this round — the partial disclosure, the
movers, and the proventos card's own order contract).

Run:  python -m pytest tests/webui/test_painel.py -q"""

from __future__ import annotations

import inspect
from datetime import date, datetime, timedelta

import pytest

from tests.webui.conftest import _isolated_settings


def _pin_brt_today(monkeypatch, iso_day: str):
    """Pin the digest's clock to a fixed Brasília day (the tests must
    never depend on the wall clock)."""
    monkeypatch.setattr("webui.ports.brazil_now",
                        lambda: datetime.fromisoformat(f"{iso_day}T16:30:00"),
                        raising=True)


def test_first_visit_flags_itself_and_writes_the_stamp(
        tmp_path, monkeypatch):
    homemod = _isolated_settings(tmp_path, monkeypatch)
    d = homemod.HomeService._digest(None)
    assert d["first"] is True
    assert d["groups"] == []
    assert d["since"] == ""
    assert d["generated"], "the stamp writes on every read"
    from webui.services.settings import SettingsService
    assert SettingsService().get("painel.last_visit") == d["generated"]


def test_the_day_movers_group_reads_the_snapshot(tmp_path, monkeypatch):
    homemod = _isolated_settings(tmp_path, monkeypatch)
    homemod.HomeService._digest(None)      # write the stamp
    snap = {"status": "ok", "symbols": [
        {"ticker": "AAA1", "close": 110.0, "prev_close": 100.0},
        {"ticker": "BBB2", "close": 90.0, "prev_close": 100.0},
        {"ticker": "CCC3", "close": 100.0, "prev_close": 100.0},
    ]}
    d = homemod.HomeService._digest(snap)
    titles = [g["title"] for g in d["groups"]]
    assert "Os maiores do dia — alta" in titles
    assert "Os maiores do dia — baixa" in titles
    movers_up = next(g for g in d["groups"]
                     if g["title"] == "Os maiores do dia — alta")
    movers_dn = next(g for g in d["groups"]
                     if g["title"] == "Os maiores do dia — baixa")
    assert [i["code"] for i in movers_up["items"]] == ["AAA1"]
    assert [i["code"] for i in movers_dn["items"]] == ["BBB2"]
    codes = [i["code"] for g in d["groups"] for i in g["items"]
             if g["title"].startswith("Os maiores do dia")]
    assert "CCC3" not in codes


def test_the_digests_proventos_groups_are_today_scoped(
        tmp_path, monkeypatch):
    """[1.0.0.1] THE USER'S ASK, pinned: "when i said to add, i meant
    only if today has announced proventos or today is ex data or pay
    day, not just repeat the other widget" — the digest's three
    proventos groups ride ONLY on the day they happen:
      💰 Proventos anunciados  → announced TODAY
      💰 Últimos proventos     → paid TODAY
      📅 Próximos proventos    → data-ex TODAY
    A future event (the widget's own window) NEVER rides the digest,
    and an announcement from LAST WEEK never rides either."""
    _today = date(2026, 12, 8)
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _pin_brt_today(monkeypatch, "2026-12-08")
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            return [
                # announced TODAY → the 💰 Proventos anunciados group
                {"rate": 1.0, "approved_on": "2026-12-08",
                 "ex_date": "2027-01-04", "data_ex": "2027-01-05",
                 "pay_date": "2027-02-01", "type_key": "div"},
                # paid TODAY → the 💰 Últimos proventos group
                {"rate": 2.0, "approved_on": "2026-12-01",
                 "ex_date": "2026-11-20", "data_ex": "2026-11-21",
                 "pay_date": "2026-12-08", "type_key": "div"},
                # data-ex TODAY → the 📅 Próximos proventos group
                {"rate": 3.0, "approved_on": "2026-12-01",
                 "ex_date": "2027-03-04", "data_ex": "2026-12-08",
                 "pay_date": "2027-04-01", "type_key": "jcp"},
                # the REPEAT-THE-WIDGET regressions: a pure future
                # event and a last-week announcement — NEVER ride
                {"rate": 9.0, "approved_on": "2026-12-02",
                 "ex_date": "2027-06-04", "data_ex": "2027-06-05",
                 "pay_date": "2027-07-01", "type_key": "div"},
                {"rate": 8.0, "approved_on": "2026-12-01",
                 "ex_date": "2026-12-01", "data_ex": "2026-12-02",
                 "pay_date": "2026-12-03", "type_key": "div"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())
    # no clusters (the VLMO read answers empty)
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.purchases_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company, "movements": []})
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.sales_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company, "movements": []})
    from webui.services.settings import settings_service
    settings_service().update({"painel.last_visit": "2026-12-01T00:00"})

    d = homemod.HomeService._digest(None)
    titles = [g["title"] for g in d["groups"]]
    assert "Proventos anunciados" in titles
    assert "Últimos proventos" in titles
    assert "Próximos proventos" in titles
    # the today-scoped notes (the old since-stamp note is gone)
    ann = next(g for g in d["groups"] if g["title"] == "Proventos anunciados")
    assert ann["note"] == "anunciados hoje"
    assert [i["code"] for i in ann["items"]] == ["PETR4"]
    pay = next(g for g in d["groups"] if g["title"] == "Últimos proventos")
    assert pay["note"] == "pagamento hoje"
    assert pay["items"][0]["due_br"] == "08/12/2026"
    upc = next(g for g in d["groups"] if g["title"] == "Próximos proventos")
    assert upc["note"] == "data ex hoje"
    assert upc["items"][0]["due_br"] == "08/12/2026"
    # the regression guards: each group carries EXACTLY its own today
    # event — the future event (rate 9) and the last-week pair (rate 8)
    # never ride ANY group
    values = {i["value_br"] for g in d["groups"] for i in g["items"]}
    assert "R$ 9,00" not in values and "R$ 8,00" not in values
    assert len(ann["items"]) == 1 and len(pay["items"]) == 1
    assert len(upc["items"]) == 1


def test_first_visit_still_gets_the_today_proventos_alerts(
        tmp_path, monkeypatch):
    """[1.0.0.2] THE FIRST-VISIT GATE (the review's P2, pinned): the
    three proventos groups are TODAY-scoped alerts — on the VERY FIRST
    read (no painel.last_visit stamp yet, since empty) they must still
    show. The old single `if held and since` gate hid all three behind
    the since-stamp; only the 🏢 cluster walk and the corporate-events
    family own the since window (the VLMO readers are pinned NEVER to
    run on a first visit)."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _pin_brt_today(monkeypatch, "2026-12-08")
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            return [
                {"rate": 1.0, "approved_on": "2026-12-08",
                 "ex_date": "2027-01-04", "data_ex": "2027-01-05",
                 "pay_date": "2027-02-01", "type_key": "div"},
                {"rate": 2.0, "approved_on": "2026-12-01",
                 "ex_date": "2026-11-20", "data_ex": "2026-11-21",
                 "pay_date": "2026-12-08", "type_key": "div"},
                {"rate": 3.0, "approved_on": "2026-12-01",
                 "ex_date": "2027-03-04", "data_ex": "2026-12-08",
                 "pay_date": "2027-04-01", "type_key": "jcp"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())

    def _never(company, since_iso, **kw):      # the cluster guard
        raise AssertionError("VLMO walked on a FIRST visit — the "
                             "cluster group owns the since-stamp window")

    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.purchases_window", _never)
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.sales_window", _never)

    from webui.services.settings import settings_service
    assert not settings_service().get("painel.last_visit"), \
        "the fixture must start stamp-less (a true first visit)"

    d = homemod.HomeService._digest(None)
    assert d["first"] is True
    titles = [g["title"] for g in d["groups"]]
    assert "Proventos anunciados" in titles
    assert "Últimos proventos" in titles
    assert "Próximos proventos" in titles
    assert "Registro de cluster" not in titles, \
        "first visit: no since window, no cluster group"
    assert "Eventos corporativos" not in titles
    # the stamp still writes (the NEXT read becomes a since-stamp read)
    assert settings_service().get("painel.last_visit") == d["generated"]


@pytest.mark.tz_sensitive
def test_the_stamp_writes_the_brasilia_clock_not_the_hosts(
        tmp_path, monkeypatch):
    """[1.0.0.3] THE STAMP'S OWN CLOCK (the review of 1.0.0.2's P2,
    pinned): the digest's day boundary always read Brasília, but the
    STORED painel.last_visit rode the HOST clock — a non-Brasília host
    wrote a stamp whose date could differ from the digest's own today
    (the next read's since-window then started at the wrong day: the
    🏢 cluster walk and the corporate-events family diffed against a
    boundary their own stamp never matched). The stamp answers the
    SAME Brasília read now — whatever the host's wall clock says, the
    stored value IS the pinned clock's own."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    # a FIXED Brasília moment — the host's own wall clock is never
    # consulted for the stamp (the old code wrote datetime.now())
    monkeypatch.setattr(
        "webui.ports.brazil_now",
        lambda: datetime.fromisoformat("2026-12-08T16:30:00"),
        raising=True)
    d = homemod.HomeService._digest(None)
    assert d["generated"] == "2026-12-08T16:30"
    from webui.services.settings import SettingsService
    assert SettingsService().get("painel.last_visit") == "2026-12-08T16:30"


def test_the_digest_hides_when_nothing_is_today(
        tmp_path, monkeypatch):
    """[1.0.0.1] the honest empty: with no today-relevant proventos,
    no cluster and no corp events, the digest's group list carries
    nothing (the box hides — the widgets own the windows)."""
    _today = date(2026, 12, 8)
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _pin_brt_today(monkeypatch, "2026-12-08")
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            # everything is ahead — the 📅 widget's own window, not
            # the digest's
            return [
                {"rate": 1.0, "approved_on": "2026-12-02",
                 "ex_date": "2027-01-04", "data_ex": "2027-01-05",
                 "pay_date": "2027-02-01", "type_key": "div"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.purchases_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company, "movements": []})
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.sales_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company, "movements": []})
    from webui.services.settings import settings_service
    settings_service().update({"painel.last_visit": "2026-12-01T00:00"})
    d = homemod.HomeService._digest(None)
    assert not any(g["title"] in ("Proventos anunciados", "Últimos proventos",
                                  "Próximos proventos")
                   for g in d["groups"])


def test_digest_partial_cluster_group_discloses_when_empty(
        tmp_path, monkeypatch):
    """[v2.2.2.6] the partial 🏢 disclosure (kept): the group rides
    whenever clusters exist OR the walk missed anything — empty items,
    the partial note on the group's line."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _pin_brt_today(monkeypatch, "2026-12-08")
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)

    def _boom(company, since_iso, **kw):
        raise RuntimeError("db locked")

    def _ns(company, since_iso, **kw):
        return {"status": "not_synced"}

    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.purchases_window", _boom)
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.sales_window", _ns)
    from webui.services.settings import settings_service
    settings_service().update({"painel.last_visit": "2026-12-01T00:00"})

    d = homemod.HomeService._digest(None)
    clu = next(g for g in d["groups"] if g["title"] == "Registro de cluster")
    assert clu["items"] == []
    assert "nenhum cluster na janela" in clu["note"]
    assert "leitura parcial" in clu["note"]
    assert "PETR4" in clu["note"]


def test_digest_cluster_group_and_the_since_window(
        tmp_path, monkeypatch):
    """The 🏢 cluster group keeps its SINCE-STAMP semantics (the
    digest's own "what changed since the last visit" — the TODAY
    scoping belongs to the three proventos groups only)."""
    _today = date(2026, 12, 8)
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _pin_brt_today(monkeypatch, "2026-12-08")
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)
    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: type("S", (), {
                            "events_for": lambda self, tk,
                            offline=False: [],
                            "events_for_many":
                                lambda self, tickers, offline=True,
                                with_prices=False: {}})())
    wk = (_today - timedelta(days=_today.weekday())).isoformat()
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.purchases_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company,
            "movements": [{"Data_Movimentacao": wk, "Volume": 10.0}
                          for _ in range(3)]})
    monkeypatch.setattr(
        "data_sources.cvm.vlmo.query_engine.sales_window",
        lambda company, since_iso, **kw: {
            "status": "ok", "company": company, "movements": []})
    from webui.services.settings import settings_service
    settings_service().update({"painel.last_visit": "2026-12-01T00:00"})
    d = homemod.HomeService._digest(None)
    clu = next(g for g in d["groups"] if g["title"] == "Registro de cluster")
    assert clu["items"][0]["code"] == "PETR4"
    assert clu["items"][0]["value_br"] == "3 compras"
    assert "semana de" in clu["items"][0]["due_br"]


def _fmt(d: date) -> str:
    return d.strftime("%d/%m/%Y")


@pytest.mark.tz_sensitive
def test_prov_upcoming_puts_the_next_data_ex_dates_first(
        tmp_path, monkeypatch):
    """[1.0.0.10] 📅 Próximos proventos (the WIDGET card): the rows
    whose ex-side is STILL AHEAD ride FIRST (ASC by the data ex — the
    user's ask: "make it sort of DATA ex column, not DATA PAG. i want
    to focus here to see the next data ex, i guess sort that ASC");
    the already-earned rows (dex past, payment pending) fall to the
    tail — still useful, never in front of the upcoming ex dates."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    # the card reads the REAL Brasília clock — the events ride TODAY's
    # own offsets (a fixed date would drift past the upcoming filter).
    # [1.0.0.37] THE ANCHOR READS THE SAME CLOCK (minimax's P1-4 on the
    # 1.0.0.36 reviews): home.py pins brazil_now; a HOST date.today()
    # anchor disagreed three hours a day under TZ=UTC and the
    # upcoming/earned split flipped with it. Marked tz_sensitive —
    # the UTC leg runs it.
    from webui.ports import brazil_now
    _b = brazil_now()
    _today = (_b.date() if _b is not None else date.today())

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            return [
                # the earned tail: dex 8 days BACK, pay 30 days ahead
                {"rate": 1.0, "ex_date": (_today - timedelta(days=8)
                                         ).isoformat(),
                 "data_ex": (_today - timedelta(days=8)).isoformat(),
                 "pay_date": (_today + timedelta(days=30)).isoformat(),
                 "type_key": "div"},
                # the next ex: 4-5 days AHEAD
                {"rate": 2.0, "ex_date": (_today + timedelta(days=5)
                                         ).isoformat(),
                 "data_ex": (_today + timedelta(days=4)).isoformat(),
                 "pay_date": (_today + timedelta(days=25)).isoformat(),
                 "type_key": "div"},
                # an EARLIER upcoming ex: 2 days ahead
                {"rate": 3.0, "ex_date": (_today + timedelta(days=3)
                                         ).isoformat(),
                 "data_ex": (_today + timedelta(days=2)).isoformat(),
                 "pay_date": (_today + timedelta(days=20)).isoformat(),
                 "type_key": "jcp"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)
    card = homemod.HomeService._prov_alert_card()
    # [1.0.0.12] the user's own subtitle trim — "DPA anunciados ·
    # próximas datas ex" (the "primeiro" tail is gone; the SORT keeps
    # the ex-first order the v2.2.2.3 round owns).
    assert card["subtitle"] == "DPA anunciados · próximas datas ex"
    mine = [t for t in card["tabs"] if t["key"] == "mine"][0]
    items = mine["items"]
    # the two UPCOMING-ex rows first (ASC by data ex: today+2 then
    # today+4), the earned row (dex today−8, pay today+30) LAST
    assert ([i["ex_br"] for i in items] ==
            [_fmt(_today + timedelta(days=2)),
             _fmt(_today + timedelta(days=4)),
             _fmt(_today - timedelta(days=8))])
    # [1.0.0.42] the DPA reads TWO DECIMALS again (the user's new ask:
    # "the useful info is with 2 decimal cases, 0,14 — there is space
    # to display that") — the full-precision rate still rides the
    # dpa_full_br disclosure field
    assert [i["value_br"] for i in items] == ["R$ 3,00", "R$ 2,00",
                                              "R$ 1,00"]
    assert [i["dpa_full_br"] for i in items] == ["R$ 3,00", "R$ 2,00",
                                                 "R$ 1,00"]


def test_prov_last_orders_by_data_ex_newest_first(
        tmp_path, monkeypatch):
    """💰 Últimos proventos (the WIDGET card, not the digest): the
    order rides the DATA-EX descending; the due cell reads the DATE
    ALONE (no "pago"/"com" prefix).

    [1.0.0.36] THE FROZEN CLOCK (the five reviews' shared P1 — the
    bomb that made 1.0.0.35 red on main the day after it shipped):
    the fixture pinned a 2026-12-08 calendar while the card read the
    REAL clock's 30-day window, so the oldest credit fell off the
    card at midnight and every fresh clone went red. The card's own
    clock (the brazil_now seam) is frozen to the fixture's world —
    the pin holds at ANY real date, and the shifted-clock CI leg
    (+8/+400) proves it."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    _today = date(2026, 12, 8)
    from datetime import datetime as _dtmod
    monkeypatch.setattr(
        "webui.ports.brazil_now",
        lambda: _dtmod(2026, 12, 8, 12, 0))
    d15 = (_today - timedelta(days=15)).isoformat()
    d5 = (_today - timedelta(days=5)).isoformat()

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            return [
                {"rate": 1.0, "ex_date": d5, "data_ex": None,
                 "pay_date": d5, "type_key": "div"},
                {"rate": 2.0, "ex_date": d15,
                 "data_ex": (_today - timedelta(days=2)).isoformat(),
                 "pay_date": d15, "type_key": "div"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)
    card = homemod.HomeService._prov_last_card()
    assert card["cols"] == ["Ticker", "Tipo", "DPA", "Data ex",
                            "Data pag."]
    assert "por data ex" in card["subtitle"]
    # [1.0.0.12] the user's own subtitle trim — the "mais recentes
    # primeiro" tail is gone (the SORT keeps the newest-data-ex-first
    # order the v2.2.2.4-fix1 round owns).
    assert "mais recentes primeiro" not in card["subtitle"]
    mine = [t for t in card["tabs"] if t["key"] == "mine"][0]
    items = mine["items"]
    assert [i["ex_br"] for i in items] == ["06/12/2026", "—"]
    assert items[0]["due_br"] == "23/11/2026"
    assert items[1]["due_br"] == "03/12/2026"
    assert all("pago" not in i["due_br"] and "com " not in i["due_br"]
               for i in items)


def test_prov_last_includes_a_credit_landing_today(
        tmp_path, monkeypatch):
    """[1.0.0.30] the user's ask ("same behavior is expected when its
    date today on both data ex and data pag also in card 💰 Últimos
    proventos"): the window's strict ``credit < today`` excluded
    exactly the PAYDAY — a payment landing today never rode the card,
    so the shared renderer's HOJE highlight could never fire on the
    one day it means something. TODAY is in the window now: the row
    rides with its due date (today) for the client to paint amber,
    alongside a com/ex-fallback row whose entitlement date is today.
    """
    from webui.ports import brazil_now

    def _iso2br(d: str) -> str:
        y, m, dd = str(d)[:10].split("-")
        return f"{dd}/{m}/{y}"

    homemod = _isolated_settings(tmp_path, monkeypatch)
    _today = brazil_now().date().isoformat()
    _past = (brazil_now().date()
             - timedelta(days=10)).isoformat()

    class _FakeSvc:
        def events_for_many(self, tickers, offline=True,
                                with_prices=False):
            # [1.0.0.47] the batch twin every fake owns — the
            # painel cards read the batch now; the single door
            # this fake already defines feeds it
            return {tk: self.events_for(tk, offline=offline)
                    for tk in (tickers or [])}
        
        def events_for(self, tk, offline=False):
            return [
                # (a) the payday: paid TODAY, ex a week ago
                {"rate": 1.5,
                 "ex_date": (brazil_now().date()
                             - timedelta(days=7)).isoformat(),
                 "data_ex": None, "pay_date": _today,
                 "type_key": "div"},
                # (b) the entitlement fallback: no pay date, ex TODAY
                {"rate": 0.9, "ex_date": _today, "data_ex": _today,
                 "pay_date": None, "type_key": "jcp"},
                # (c) an old credit — the window's own floor
                {"rate": 2.0, "ex_date": _past, "data_ex": None,
                 "pay_date": _past, "type_key": "div"},
            ]

    monkeypatch.setattr(homemod, "_proventos_service",
                        lambda: _FakeSvc())
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4"}), raising=False)
    card = homemod.HomeService._prov_last_card()
    mine = [t for t in card["tabs"] if t["key"] == "mine"][0]
    items = mine["items"]
    # all three ride: today's payment, today's entitlement, the old
    # credit — never the payday dropped by a strict '<'
    assert len(items) == 3, (
        "a credit landing TODAY rides the 💰 card (the strict < "
        "excluded exactly the payday)")
    dues = {i["due_br"] for i in items}
    assert any(i["due_br"] == _iso2br(_today) for i in items), (
        "today's due date rides the payload for the client's HOJE "
        f"highlight (dues: {sorted(dues)})")
    # the com/ex-fallback row with today's entitlement highlights too
    fb = [i for i in items if i.get("due_fb")]
    assert fb and any(i["due_br"] == _iso2br(_today) for i in fb), (
        "the com/ex-fallback row whose date is today also rides "
        "(the record date is today)")


def test_prov_cards_link_each_row_to_its_company_proventos_page(
        tmp_path, monkeypatch):
    """[1.0.0.21] THE ROW LINK (the user's ask: "painel > 💰 Últimos
    proventos and 📅 Próximos proventos — instead of linking to
    carteira, link to each company, proventos page like
    /webui/company/PETR4/proventos"): every row of both cards carries
    the per-item href the client's home-alert renderer already honors
    (it.href || card.href) — the row goes to ITS OWN company's
    Proventos page, on both tabs (MINHA CARTEIRA and TODOS).

    [1.0.0.36] THE FROZEN CLOCK (the shifted-clock runs' bomb): the
    upcoming half read the live clock while the recent half pinned
    2026-11-23/2026-12-08 — past the 30-day window at any later date.
    Both halves ride the SAME frozen world now (brazil_now pinned to
    2026-12-08, the sibling test's own date)."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    from datetime import datetime as _dtmod
    monkeypatch.setattr(
        "webui.ports.brazil_now",
        lambda: _dtmod(2026, 12, 8, 12, 0))
    monkeypatch.setattr(homemod.HomeService, "_held_tickers",
                        staticmethod(lambda: {"PETR4", "VALE5"}),
                        raising=False)

    def _card(builder, events):
        class _FakeSvc:
            def events_for_many(self, tickers, offline=True,
                                    with_prices=False):
                # [1.0.0.47] the batch twin every fake owns — the
                # painel cards read the batch now; the single door
                # this fake already defines feeds it
                return {tk: self.events_for(tk, offline=offline)
                        for tk in (tickers or [])}
            
            def events_for(self, tk, offline=False):
                return events

        monkeypatch.setattr(homemod, "_proventos_service",
                            lambda: _FakeSvc())
        return builder()

    want = {"/webui/company/PETR4/proventos",
            "/webui/company/VALE5/proventos"}
    # 📅 Próximos: the upcoming filter reads the frozen clock too
    _today = date(2026, 12, 8)
    upcoming = [{"rate": 1.0,
                 "ex_date": (_today + timedelta(days=3)).isoformat(),
                 "data_ex": (_today + timedelta(days=2)).isoformat(),
                 "pay_date": (_today + timedelta(days=20)).isoformat(),
                 "type_key": "div"}]
    card = _card(homemod.HomeService._prov_alert_card, upcoming)
    assert card["key"] == "prov"
    mine = [t for t in card["tabs"] if t["key"] == "mine"][0]
    assert {i["href"] for i in mine["items"]} == want
    # 💰 Últimos: the 30-day payment window (the fixed clock the
    # sibling test pins)
    recent = [{"rate": 1.0, "ex_date": "2026-11-23",
               "data_ex": "2026-11-23", "pay_date": "2026-12-08",
               "type_key": "div"}]
    card = _card(homemod.HomeService._prov_last_card, recent)
    assert card["key"] == "prov_last"
    mine = [t for t in card["tabs"] if t["key"] == "mine"][0]
    assert {i["href"] for i in mine["items"]} == want
    # the TODOS tab rows carry the same per-item href (the B3 agenda
    # read is stubbed at the dividends connect — an honest empty source
    # leaves the tab empty, so the pin rides the mine rows above and
    # the source contract below: the builder never emits a carteira href)
    for builder in (homemod.HomeService._prov_alert_card,
                    homemod.HomeService._prov_last_card):
        src = inspect.getsource(builder)
        assert '"href": f"/webui/company/{tk}/proventos"' in src
        assert '"/webui/company/{r[\'ticker\']}/proventos"' in src


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.4] THE TEN-LINE WIDGET — the server's read-boundary half
# ═════════════════════════════════════════════════════════════════════════════

def test_the_height_read_boundary_accepts_ten_lines():
    """[1.0.0.4] the user's ask ("on 🔧 Gerenciar Painel we can config
    the widgets number of lines from 1 > 9 — make the max allowed 10"):
    the layout read boundary answers 1,0–10,0 now (the 0,5 snap
    intact) — 10 and 10,0 are KEPT, a 10,5 falls to the family default
    exactly like every other out-of-range value, and the half-steps at
    the old ceiling (9,0/9,5) still read verbatim. The client's twins
    (the ⚙️ select's loop, the grid clamp, the settings page's own
    loop) are pinned in test_static_assets.py; the string-form parse
    rides settings.py's own range check."""
    from webui.services.painel.home import _height_units
    assert _height_units({"section": "ticker", "height": 10}) == 10
    assert _height_units({"section": "ticker", "height": "10"}) == 10
    assert _height_units({"section": "ticker", "height": 9.5}) == 9.5
    assert _height_units({"section": "ticker", "height": "9,5"}) == 9.5
    assert _height_units({"section": "ticker",
                          "height": 10.5}) == 2.5    # out — the default
    # [1.0.0.10] the ticker family default 3 → 2,5 (the user's 2×2,5)
    assert _height_units({"section": "ticker", "height": 0}) == 2.5
    # the family defaults ride untouched (macro 1 · ranking 4,5)
    assert _height_units({"section": "macro"}) == 1
    assert _height_units({"section": "ranking"}) == 4.5


def test_the_ten_comma_tail_parses_both_string_forms(
        tmp_path, monkeypatch):
    """[1.0.0.5] THE SETTINGS PARSER'S OWN TEN-COMMA TAIL — the
    1.0.0.4 review's P2, answered: the height-select's round widened
    the "N,5" rejoin to accept "10" as the integer half, but the claim
    "the string-form parse rides settings.py's range check" was an
    implementation statement, not a test. Pinned here now, both forms
    through the settings store's own save door: the plain 7-part line
    and the opts-bearing 8-part one. "10,0" is the kept ceiling;
    "10,5" is the half-step ABOVE it — parseable, out of range,
    answered by the FAMILY DEFAULT (never a dropped widget); the opts
    field must survive both (the trailing "5"/"0" never masquerades
    as an opts value)."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    assert homemod  # the isolation contract (cfg.database_root → tmp)
    from webui.services.settings import settings_service
    svc = settings_service()

    # "10,0" — the plain comma tail: rejoined, KEPT as the ceiling
    res = svc.update({"painel.layout": [
        "ticker:PETR4,ticker,1,1,medium,10,0",
    ]})
    assert res["ok"], res.get("errors")
    assert [(e["id"], e["height"]) for e in res["values"]["painel.layout"]] \
        == [("ticker:PETR4", 10)]

    # "10,5" — above the ceiling: parseable, out of range → the family
    # default (ticker 3), never a dropped widget
    res = svc.update({"painel.layout": [
        "ticker:PETR4,ticker,1,1,medium,10,5",
    ]})
    assert res["ok"], res.get("errors")
    assert [(e["id"], e["height"]) for e in res["values"]["painel.layout"]] \
        == [("ticker:PETR4", 3)]

    # the bare "10" (six fields, no comma tail) — kept as-is
    res = svc.update({"painel.layout": [
        "ticker:PETR4,ticker,1,1,medium,10",
    ]})
    assert res["ok"], res.get("errors")
    assert [(e["id"], e["height"]) for e in res["values"]["painel.layout"]] \
        == [("ticker:PETR4", 10)]

    # the opts-bearing 8-part form, out-of-range tail: height falls back
    # AND the opts field SURVIVES (never eaten by the tail)
    res = svc.update({"painel.layout": [
        "ranking:ibov,ranking,2,1,medium,10,5,rows:5",
    ]})
    assert res["ok"], res.get("errors")
    assert [(e["id"], e["height"], e["opts"])
            for e in res["values"]["painel.layout"]] \
        == [("ranking:ibov", 4.5, {"rows": 5})]

    # the opts-bearing 8-part form, kept ceiling: height 10 + the opts
    res = svc.update({"painel.layout": [
        "ranking:ibov,ranking,2,1,medium,10,0,rows:5",
    ]})
    assert res["ok"], res.get("errors")
    assert [(e["id"], e["height"], e["opts"])
            for e in res["values"]["painel.layout"]] \
        == [("ranking:ibov", 10, {"rows": 5})]


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.6] THE MINIMAL FIRST RUN — the seed's own shape
# ═════════════════════════════════════════════════════════════════════════════

def test_the_first_run_seed_is_the_minimal_grid(tmp_path, monkeypatch):
    """[1.0.0.6] THE USER'S FIRST-RUN SPEC (the fresh-machine report:
    "you added almost every single widget there — reduce to just a few
    important ones"): a fresh grid seeds EXACTLY 2 macro KPIs (IBOV ·
    USD/BRL), 4 ticker cards, 2 rankings (Maiores Altas · Maiores
    Baixas) and ONE alert widget — 📊 Indicadores macro at its 3×3
    default. The other ~40 widgets stay one click away in the ⚙️ box
    (the catalog rides the payload).

    [1.0.0.7] the ticker cards are the user's own four — IVVB11 kept,
    BOVA11/SMAL11 traded for PETR4/NVDC34/MXRF11 ("better initial
    examples": one share, one BDR unit, one FII and one ETF).

    The seed reads the three settings lists through the singleton, so
    the pin rides the file's own isolation discipline
    (_isolated_settings — a fresh store, no file → the REAL schema
    defaults; the seed helpers themselves are never patched)."""
    _isolated_settings(tmp_path, monkeypatch)
    from webui.services.painel.home import _seed_layout
    seed = _seed_layout()
    assert [e["id"] for e in seed] == [
        "macro:ibov", "macro:usd_brl",
        "ticker:IVVB11", "ticker:PETR4", "ticker:NVDC34", "ticker:MXRF11",
        "ranking:altas", "ranking:baixas",
        "alert:macro",
    ]
    last = seed[-1]
    # [1.0.0.53] the user's own resize: "default size for that car i
    # want 2 cols 4 rows" — the 2×4 default (was 3×2,5), over the
    # flat two-column cell grid.
    # [1.0.0.55] the user's THIRD round: "i want that card to fit the
    # data in 2 col 2,5 rows, that should be default size for that
    # card" — the 2×2,5 default over the always-three-column cell
    # grid (the four families read as four compact rows, no wrap).
    assert last["width"] == "medium"     # 2 columns
    assert last["height"] == 2.5         # 2,5 row units — the 2×2,5 default


# ── [1.0.0.14] THE PAINEL LIVE READ ──────────────────────────────────────────

def test_the_live_read_answers_the_route_and_the_empty_star_set(client):
    """[1.0.0.14] /api/webui/home/live — the 30s cadence's ONE read: the
    ⭐ cards' fresh bodies + the portfolio overview. No starred accounts
    → the honest empty set (the cadence has nothing to repaint)."""
    res = client.get("/api/webui/home/live")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["star_cards"] == []
    assert isinstance(data.get("overview"), dict)


def test_the_live_read_skips_the_heatmap_walk(tmp_path, monkeypatch):
    """[1.0.0.14] THE LIVE ECONOMY — the cadence's _star_cards pass
    rides include_heatmap=False: the proventos year×month walk (the
    card's heaviest part, a payments HISTORY whose grain is daily at
    most) never rides the 30s tick; the DOM's own heatmap stays where
    it is (the surgical repaint touches the day-gain strip and the
    ticker rows only)."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    svc = homemod.HomeService()
    # a star entry in the layout so the live walk actually fires
    from webui.services.settings import SettingsService
    SettingsService().update(
        {"painel.layout": [{"id": "star:abc1234567", "section": "star",
                            "row": 1, "col": 1, "width": "medium"}]})
    seen = {}

    def _spy_star(self, star_keys, quotes, live_map=None, session_date="",
                  include_heatmap=True):
        seen["include_heatmap"] = include_heatmap
        return []

    monkeypatch.setattr(homemod.HomeService, "_star_cards", _spy_star)
    monkeypatch.setattr(homemod, "_market_snapshot",
                        lambda: {"status": "not_synced", "symbols": []})
    out = svc.live_payload()
    assert out["status"] == "ok"
    assert seen["include_heatmap"] is False    # the live economy pinned


# ── [1.0.0.18] the painel's own last line ────────────────────────────────────

def test_the_painel_footer_slots_left_and_the_banner_carries_the_sources(
        client, tmp_path, monkeypatch):
    """[1.0.0.18] THE FOOTER CLEANUP (the user's ask: "remove from
    below the grid" the 💼 Minhas Carteiras line and the Fonte dos dados
    box — but the box's one live check, how many DBs read atualizada,
    moves INTO the Diagnóstico line above): the dashboard template no
    longer carries #home-portfolio (loadPortfolioWidget short-circuits
    on the missing slot — no fetch, no render) nor the sync-box slot,
    and the preflight banner answers the X de Y atualizadas badge over
    the same _status_rows walk the Sincronização page serves."""
    from pathlib import Path
    dash = (Path(__file__).resolve().parents[2] / "webui" / "templates"
            / "pages" / "dashboard.html").read_text(encoding="utf-8")
    # the two bottom slots are GONE from the painel
    assert 'id="home-portfolio"' not in dash
    assert "sync-box-slot" not in dash
    assert 'hx-get="/api/webui/sync/box"' not in dash
    # the Diagnóstico banner stays — now the page's own last line
    assert 'hx-get="/api/webui/preflight/banner"' in dash

    # …and the banner carries the sources-freshness badge (the Fonte
    # dos dados box's one live check, moved in): the same badge
    # vocabulary (badge-fresh/badge-stale · "X de Y atualizada(s)")
    res = client.get("/api/webui/preflight/banner")
    assert res.status_code == 200
    body = res.text
    assert "atualizada" in body
    assert "badge-fresh" in body or "badge-stale" in body
    # the counts are honest: the badge names the SAME row count the
    # sync page's own status walk serves
    from webui.routes.sync import _status_rows
    total = len(_status_rows())
    assert total > 0
    assert f"de {total} atualizada" in body


def test_the_ranking_rows_carry_the_starred_flag(tmp_path, monkeypatch):
    """[1.0.0.20] THE ⭐ BADGE'S OWN PIPE — the ranking card rows ride
    a ``starred`` flag when the ticker is held in one of the ⭐
    CARTEIRAS (the user's ask: "● RAIZ55 ⭐ RAIZEN"): the payload marks
    the rows from the union of EVERY ⭐ account's held tickers (never
    just the ones whose cards ride the layout — the badge is the
    BOOK's fact), and an account without the ⭐ never contributes."""
    import json
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    import webui.services.painel.home as home_mod
    from webui.services.painel.home import HomeService

    # a ⭐ account holding PETR4; a plain account holding VALE5
    (tmp_path / "webui_portfolio.json").write_text(json.dumps({
        "users": [{"id": "u1", "name": "Ana"}],
        "accounts": [
            {"id": "a1", "name": "XP", "user_id": "u1", "watch": True},
            {"id": "a2", "name": "RI", "user_id": "u1", "watch": False},
        ],
        "txs": [
            {"id": "t1", "account_id": "a1", "date": "2026-01-05",
             "type": "buy", "ticker": "PETR4", "quantity": 100,
             "price": 30.0, "fees": 0.0},
            {"id": "t2", "account_id": "a2", "date": "2026-01-05",
             "type": "buy", "ticker": "VALE5", "quantity": 100,
             "price": 60.0, "fees": 0.0},
        ],
        "watchlist": [], "tickers": {},
    }, ensure_ascii=False), encoding="utf-8")

    starred = HomeService._starred_held()
    assert starred == {"PETR4"}

    # the ranking rows mark their own: PETR4 starred, VALE5 not
    # (the cards build rides the synthetic snapshot directly — the
    # row() shape is pinned through the flag the builder threads)
    snap = {"status": "ok", "session_date": "2026-12-18",
            "symbols": [
                {"ticker": "PETR4", "name": "Petrobras", "close": 35.0,
                 "variation_pct": -1.2, "trade_count": 1000,
                 "volume": 1e9, "bdi_code": 2},
                {"ticker": "VALE5", "name": "Vale", "close": 60.0,
                 "variation_pct": 0.8, "trade_count": 900,
                 "volume": 9e8, "bdi_code": 2},
            ]}
    cards = HomeService._ranking_cards(
        HomeService.__new__(HomeService), snap, 0, starred=starred)
    items = {}
    for c in cards:
        for it in c["items"]:
            items.setdefault(it["ticker"], it)
    assert items["PETR4"]["starred"] is True
    assert items["VALE5"]["starred"] is False
    # an empty pool badges nobody (the honest degrade)
    cards2 = HomeService._ranking_cards(
        HomeService.__new__(HomeService), snap, 0, starred=None)
    for c in cards2:
        for it in c["items"]:
            assert it["starred"] is False


def test_the_live_walk_landing_busts_the_home_memo(tmp_path, monkeypatch):
    """[1.0.0.27] THE LANDING SIGNAL, END TO END (claude 1's P2-2 on
    the 1.0.0.26 round): the walk publishes asynchronously while the
    landing payload is memoized for home.cache_seconds — the grid's
    💼 card kept showing the base closes until the NEXT TTL expiry
    (claude 1: "verify whether the card payload is cached" — it is).
    The memo signature now carries the portfolio service's
    _live_version (bumped inside the walk's publish section), so the
    FIRST read after a walk lands rebuilds the payload with the
    overlay merged — one rebuild per landing, bounded by the walk's
    own TTL, never per read."""
    homemod = _isolated_settings(tmp_path, monkeypatch)
    svc = homemod.HomeService()
    calls = {"n": 0}

    def _count(self):
        calls["n"] += 1
        return {"status": "ok", "sections": [], "cards": []}

    monkeypatch.setattr(homemod.HomeService, "_compute", _count)
    svc.overview()                    # build 1 (the memo is born)
    svc.overview()                    # memo hit — same signature
    assert calls["n"] == 1
    # the live walk lands — the publish bumps the landing signal
    import webui.services.carteira.portfolio as pf
    sing = pf.portfolio_service()
    v0 = sing._live_version
    sing._live_version = v0 + 1       # what _live_walk_now's publish does
    svc.overview()                    # signature changed — rebuild
    assert calls["n"] == 2
    # and the reader used for the signature is the shared singleton's
    # own counter (the isolated module still sees the real service)
    assert homemod._live_version_key() == v0 + 1


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.29] THE SLOW-CARD LINE NAMES ITS INNER LEG (the user's third
# straight slow-💼 report — the telemetry the next tuning round reads)
# ═══════════════════════════════════════════════════════════════════════════════

def test_the_port_card_names_its_inner_legs():
    """When the 💼 card crosses the 1s line, the slow-card report now
    prints the INNER leg clock line (replay · baselines · quotes ·
    ledger · catalog) from portfolio_perf._LEG_STAMP — the next report
    points at the offender directly, not just the card."""
    from pathlib import Path
    REPO = Path(__file__).resolve().parents[2]
    src = (REPO / "webui" / "services" / "painel" / "home.py"
           ).read_text(encoding="utf-8")
    assert "port card legs:" in src
    assert "_LEG_STAMP" in src and "_LEG_STAMP_LOCK" in src
    assert 'import time as _t' in src
    # resumo_report parks the sub-clocks (portfolio_perf owns the
    # stamp registry)
    perf = (REPO / "webui" / "services" / "carteira" /
            "portfolio_perf.py").read_text(encoding="utf-8")
    assert '_LEG_STAMP: dict[str, float] = {}' in perf
    for leg in ('"replay"', '"quotes"', '"baselines"', '"ledger"'):
        assert leg in perf, leg


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.32] THE USER'S CRASH REPORT — the 💼 card's time-alias shadow
# ═══════════════════════════════════════════════════════════════════════════════

def test_the_port_card_builds_over_a_non_empty_book(
        tmp_path, monkeypatch, svc):
    """[1.0.0.32] THE USER'S CRASH REPORT, END TO END ("card error:
    alert:port: AttributeError: 'dict' object has no attribute
    'monotonic'" — the grid painted the honest error card over the 💼
    Carteira resumo): the 1.0.0.31 catalog-index loop walked the book
    as ``for _t in snap["txs"]`` — the SAME name the card's
    ``import time as _t`` leg clock binds — so every build over a
    NON-EMPTY book rebound the alias to a transaction dict and the
    card's closing ``_t.monotonic()`` raised. The pin is the real
    shape: a book with ONE buy, the card built for real — it returns
    the six numbers AND its account catalog, never raises, whatever
    the leg clock reads after the loop."""
    from tests.webui.conftest import _seed, _tx
    import webui.services.carteira.portfolio as pfmod
    _uid, _aid = _seed(svc)
    _tx(svc, _aid)
    svc._test_quotes["PETR4"] = 20.0
    monkeypatch.setattr(pfmod, "_portfolio_service", svc)
    from webui.services.painel.home import HomeService
    card = HomeService._portfolio_card()
    assert card["key"] == "port"
    assert card.get("port_kind") is True
    codes = [i.get("code") for i in card["items"]]
    assert "Patrimônio" in codes and "Caixa disponível" in codes, codes
    # the account catalog (the loop that used to eat the alias) built
    assert card["accounts"], "the account select must list the account"
    assert str(card["accounts"][0]["id"]) == str(_aid)
    # the shadow itself is gone from the source — the tx walker and
    # the clock alias can never share a name again
    from pathlib import Path
    REPO = Path(__file__).resolve().parents[2]
    src = (REPO / "webui" / "services" / "painel" / "home.py"
           ).read_text(encoding="utf-8")
    assert "for _ctx_tx in snap[\"txs\"]:" in src
    assert "for _t in snap[\"txs\"]:" not in src, (
        "the tx walker must not shadow the card's 'import time as _t'")


def test_the_macro_widget_swaps_12m_and_ano_52(tmp_path, monkeypatch):
    """[1.0.0.52] the user's ask — "also on IPCA, IGP-m and INPC, swap
    places of the (12m) and (ano)": the inflation families read mês ·
    ano · 12m now (the calendar year before the trailing window); the
    juros trio keeps its own order; and the delta rides its OWN line
    under the value (the cell's block line — the 51 inline suffix
    bloated the cell past the 2-column card width)."""
    _isolated_settings(tmp_path, monkeypatch)
    from pathlib import Path as _P
    _repo = _P(__file__).resolve().parents[2]
    from webui.services.painel.home import _MACRO_WIDGET_ROWS
    assert _MACRO_WIDGET_ROWS[0] == ("tr", "meta_selic",
                                     "selic_mercado_12m")
    for row in _MACRO_WIDGET_ROWS[1:]:
        assert row[0].endswith("_mes"), row
        assert row[1].endswith("_ano"), row     # the calendar year first
        assert row[2].endswith("_12m"), row     # then the trailing year
    js = (_repo / "webui" / "static" / "js" / "modules"
          / "30-ticker-tools.js").read_text(encoding="utf-8")
    css = (_repo / "webui" / "static" / "css" / "app.css"
           ).read_text(encoding="utf-8")
    # the delta UNDER the value: its own span OUTSIDE the val span +
    # the block line in the css (the user's "display the change
    # below the %")
    assert ("valEsc(k.value || '—') + '</span>' +\n"
            "        (k.delta && k.delta.text" in js), (
        "the delta must ride its own element under the value")
    assert ".home-macro-widget-delta {\n  display: block;" in css, (
        "the delta's own line — the block rule")
    # [1.0.0.53] THE FLAT CELL GRID — no per-family row template (the
    # user's report: the third cell wrapped under the first at the
    # 2-col card); two columns own the body, three only on a wide card
    assert ".home-macro-widget-grid {" in css, (
        "the flat cell grid owns the widget's body")
    assert "home-macro-widget-row" not in js, (
        "the per-family row template is gone — the cells flow")
    assert "home-macro-widget-fam" in js, (
        "each family's first cell carries the band marker")


def test_the_macro_widget_2x2_5_default_55(tmp_path, monkeypatch):
    """[1.0.0.55] THE USER'S THIRD ROUND ON THE CARD ("i want that
    card to fit the data in 2 col 2,5 rows, that should be default
    size for that card … right now if its smaller than 4 cols it
    moves the 3rd row and so on downwards" + the two uploaded PNGs):
    the internal grid rides THREE columns at EVERY card width (the
    53 two-column grid wrapped each family's third cell under the
    first below ~4 dashboard columns), the spacing tightened so the
    four family rows fit the band, and the default is 2 cols × 2,5
    rows everywhere (the server seed, the client mirror, the ⚙️
    manager's new-widget inheritance)."""
    from pathlib import Path as _P
    _repo = _P(__file__).resolve().parents[2]
    css = (_repo / "webui" / "static" / "css" / "app.css"
           ).read_text(encoding="utf-8")
    # THREE columns at every width — no container query, no 2-col
    # default, no @container switch
    assert ("grid-template-columns: repeat(3, minmax(0, 1fr));"
            in css), "the grid is ALWAYS three columns"
    assert "@container (min-width: 520px)" not in css, (
        "the 53 width switch is gone — the 3rd cell never wraps")
    assert ".home-macro-widget { container-type" not in css, (
        "the widget's own container query retired with the switch")
    # the tightened rhythm (gap 2px — "there are lots of spaces from
    # the columns, but should fit")
    assert "gap: 2px;" in css
    # the client mirror: a NEW macro widget inherits medium (2 cols)
    # + 2,5 rows
    boot = (_repo / "webui" / "static" / "js" / "modules"
            / "80-settings-boot.js").read_text(encoding="utf-8")
    assert "macro: 2.5" in boot, (
        "the ⚙️/client default height mirror says 2,5")
    assert "akey === 'macro' ? 'large'" not in boot, (
        "a NEW macro widget inherits the 2-col medium, never 'large'")
    # the server twin
    _isolated_settings(tmp_path, monkeypatch)
    from webui.services.painel.home import (
        _ALERT_KEY_HEIGHT, _seed_layout)
    assert _ALERT_KEY_HEIGHT["macro"] == 2.5
    last = _seed_layout()[-1]
    assert last["id"] == "alert:macro"
    assert last["width"] == "medium" and last["height"] == 2.5


def test_the_row_count_probe_is_quiet_over_an_older_schema_54(tmp_path):
    """[1.0.0.54] THE QUIET COLUMN PROBE (the user's own docker log —
    ``ERROR: column "row_count" does not exist … SELECT MAX(row_count)
    FROM sync_state`` on every painel load): a server whose
    sync_state was written by an OLDER schema (the table exists, the
    row_count column does not) answered one server-side ERROR line
    per load — PostgreSQL LOGS the failed statement. The column is
    pre-checked through the compat PRAGMA table_info now, so the
    older-schema db answers the check QUIETLY — and in the FILE-mode
    twin the pre-54 shape was worse than noise: the OperationalError
    hit the whole-db handler and a HEALTHY db answered the liar
    verdict "banco ilegível"."""
    import sqlite3
    from webui.services.preflight import PreflightService

    spec = dict(domain="b3", file="probe54.db", source="probe54",
                label="the quiet probe pin",
                tables=["probe_rows", "sync_state"],
                rows_table="probe_rows", state_key="probe_rows")
    root = tmp_path
    svc = PreflightService()

    def _seed(sync_state_sql: str, rows: int) -> None:
        p = root / spec["domain"] / spec["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(p)
        con.execute("CREATE TABLE probe_rows (k TEXT)")
        for _ in range(rows):
            con.execute("INSERT INTO probe_rows VALUES ('x')")
        con.execute("CREATE TABLE sync_state (table_name TEXT, "
                    "synced_at TEXT)")
        con.execute("INSERT INTO sync_state (table_name, synced_at) "
                    "VALUES ('probe_rows', '2026-12-30')")
        if sync_state_sql:
            con.execute(sync_state_sql)
        con.commit()
        con.close()

    # 1 · the OLDER SCHEMA: sync_state exists, row_count does NOT —
    # the check completes quietly over the healthy rows (the pre-54
    # shape answered the whole-db "banco ilegível" liar verdict)
    _seed("", rows=3)
    out = svc._check_db(spec, root)
    assert "banco ilegível" not in out["detail"], out
    assert out["status"] in ("ok", "warn"), out
    assert "3 linhas" in out["detail"], out

    # 2 · the CURRENT SCHEMA with the column: the MAX runs — the
    # false-ok probe (sync_state says 42, the table is EMPTY) FAILS
    # with the story (the pre-check never retired the probe itself)
    p = root / spec["domain"] / spec["file"]
    con = sqlite3.connect(p)
    con.execute("ALTER TABLE sync_state "
                "ADD COLUMN row_count INTEGER")
    con.execute("UPDATE sync_state SET row_count = 42 "
                "WHERE table_name = 'probe_rows'")
    con.execute("DELETE FROM probe_rows")
    con.commit()
    con.close()
    out = svc._check_db(spec, root)
    assert out["status"] == "fail", out
    assert "sync_state diz 42 linhas" in out["detail"], out


def test_the_external_catalog_read_failure_is_not_missing_tables_55(
        tmp_path, monkeypatch):
    """[1.0.0.55] openai's P3 on the 54 reviews — a RAISING external
    sqlite_master read answered ``names = set()`` and the preflight
    reported EVERY expected table missing (a permission failure or a
    broken compat query wearing the empty-catalog costume — exactly
    the misdiagnosis class the 54 round fixed for sync_state's
    column). The raising read answers the honest ``leitura do
    catálogo falhou`` now; an EMPTY schema still reads
    missing-tables (only a RAISING read detours)."""
    from webui.services.preflight import PreflightService

    spec = dict(domain="b3", file="probe55.db", source="probe55",
                label="the external read pin",
                tables=["probe_rows", "sync_state"],
                rows_table="probe_rows", state_key="probe_rows")

    class _FakeConn:
        def __init__(self, raise_on_master):
            self._raise = raise_on_master

        def execute(self, sql, *args):
            if "sqlite_master" in sql:
                if self._raise:
                    raise RuntimeError("permission denied for probe55")
                return _EmptyCursor()   # an EMPTY catalog — no tables
            return _EmptyCursor()

        def close(self):
            pass

    class _EmptyCursor:
        def fetchall(self):
            return []

        def fetchone(self):
            return None

    import data_sources._base.catalog as _cat

    def _connect(path, source, read_only=True):
        return _FakeConn(_connect.raise_on_master)

    monkeypatch.setattr(_cat, "connect", _connect)
    svc = PreflightService()
    root = tmp_path
    path = root / spec["domain"] / spec["file"]

    # 1 · the RAISING catalog read — the honest SERVER READ FAILURE,
    # never the every-table-missing costume
    _connect.raise_on_master = True
    out = svc._check_db_external(spec, root, path)
    assert "leitura do catálogo falhou" in out["detail"], out
    assert "tabelas ausentes" not in out["detail"], out
    assert out["status"] in ("fail", "warn"), out

    # 2 · the EMPTY catalog (a genuinely never-synced server schema)
    # keeps the missing-tables verdict — only a RAISING read detours
    _connect.raise_on_master = False
    out2 = svc._check_db_external(spec, root, path)
    assert "tabelas ausentes" in out2["detail"], out2

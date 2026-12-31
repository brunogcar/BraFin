"""tests/webui/test_empresa_valuation.py — [v2.2.1.16] the ONE canonical
valuation snapshot + the ratios-path unification (the company page's
Valuation-side pins of the roadmap round):

1. THE SNAPSHOT RESOLVER (skills/cvm/calculations/snapshot.py) — one
   {price, price_source, price_date, shares, shares_date, market_cap,
   enterprise_value} block: the two-tier price source label, the session
   stamp (dd/mm/aaaa), the class-aware market cap, each class's OWN
   last-trade date, the honest unit guard and the honest None gaps.
2. THE CONSUMERS — the company header (+ the identity card's session
   stamp "fechamento: dd/mm/aaaa") and the ratios MODE read the SAME
   block; CompanyService.ratios and ValuationService._ratios answer the
   SAME dpa/P-L basis (the roadmap's item 3 — one mode, one snapshot).
3. THE DPA UNIFICATION surface pin — the Proventos tab's 12M card and
   the dividends engine's dividends_at answer the SAME number (the
   documented TTM basis, both ways).
4. [1.0.0.19] THE ISSUER-CLASSIFICATION POLICY REGISTRY — the
   Bank/FII/BDR valuation policies round (webui/services/
   issuer_policy.py + the ValuationService gate): the classification
   ladder (instruments SctyCtgyNm → the curated bank roots → the
   cotahist BDI → the BDR suffix → the corporate fail-open), the honest
   provenance field, the gated surfaces (a bank's payload has no
   EV/EBITDA card; a FII's answers its own question set; a BDR's never
   runs a BR DFP formula; a corporate's is byte-today).

Run:  python -m pytest tests/webui/test_empresa_valuation.py -v
"""
from __future__ import annotations

import sqlite3

import pytest


# ══════════════════════════════════════════════════════════════════════════
# 1. THE SNAPSHOT RESOLVER — the ONE block (mocked dependency reads)
# ══════════════════════════════════════════════════════════════════════════

def _patch_snapshot_deps(monkeypatch, *, price=38.5, price_source="b3_trades",
                         price_date="2026-11-24", shares=13e9,
                         on_shares=5e9, pn_shares=8e9,
                         shares_date="2026-09-30",
                         debt=100e9, cash=30e9, is_unit=False,
                         on_close=None):
    """Patch the resolver's four dependency reads AT SOURCE (the resolver
    lazy-imports them inside the function — source patches bind at call
    time): fetchers._get_price (the two-tier chain), the shares engine
    (total + the on/pn class lanes + periods), debt/cash engines, and
    the cotahist classification + class-sibling close reads."""
    def _price(tk):
        if price is None:
            return {"status": "not_found",
                    "error": f"No trades for {tk}"}
        return {"status": "ok", "source": price_source,
                "last_price": price, "date": price_date}

    monkeypatch.setattr("skills.cvm.valuation.fetchers._get_price", _price)

    import skills.cvm.calculations.engines.shares as shares_mod

    def _shares_at(tk, d, share_class=None):
        if share_class == "on":
            return on_shares
        if share_class == "pn":
            return pn_shares
        return shares

    def _shares_periods(tk, share_class=None):
        return ([{"date": shares_date, "shares": shares}]
                if share_class is None else [])

    monkeypatch.setattr(shares_mod, "shares_at", _shares_at)
    monkeypatch.setattr(shares_mod, "shares_periods", _shares_periods)

    monkeypatch.setattr(
        "skills.cvm.calculations.engines.bpp.debt.debt_at",
        lambda c, d: debt)
    monkeypatch.setattr(
        "skills.cvm.calculations.engines.bpa.cash.cash_at",
        lambda c, d: cash)
    monkeypatch.setattr(
        "data_sources.b3.cotahist.query_engine.instrument_class",
        lambda t: {"bdi": 2 if not is_unit else 2,
                   "kind": "Ação", "is_unit": is_unit})
    if on_close is not None:
        monkeypatch.setattr(
            "skills.cvm.calculations.snapshot._class_close",
            lambda tk: on_close)


def test_snapshot_one_basis_block(monkeypatch):
    """The ONE block: price · price_source · price_date (+ the dd/mm/aaaa
    stamp) · shares + shares_date · market_cap (price x shares here) ·
    enterprise_value (cap + debt - cash) — the two-tier label riding the
    price the b3_trades tier answered."""
    from skills.cvm.calculations.snapshot import resolve_snapshot
    _patch_snapshot_deps(monkeypatch)
    snap = resolve_snapshot("PETR4")
    assert snap["price"] == 38.5
    assert snap["price_source"] == "b3_trades"
    assert snap["price_date"] == "2026-11-24"
    assert snap["price_date_br"] == "24/11/2026"
    assert snap["shares"] == 13e9
    assert snap["shares_date"] == "2026-09-30"
    # price x shares (no class-aware upgrade: on+pn sum back 13e9 is only
    # exact when both lanes read — 5e9 + 8e9 == 13e9, so the upgrade
    # DOES apply once the class prices exist; without them it's plain
    # price x shares — the fail-open read pinned here)
    assert snap["market_cap"] == pytest.approx(38.5 * 13e9)
    assert snap["market_cap_source"] == "computed"
    assert snap["enterprise_value"] == pytest.approx(
        38.5 * 13e9 + (100e9 - 30e9))
    assert snap["unit_ticker"] is False


def test_snapshot_class_aware_cap_and_own_class_dates(monkeypatch):
    """The class-aware upgrade: on_n x preço(ON) + pn_n x preço(PN) when
    the class counts sum back to the total — and each class carries its
    OWN last-trade date (PETR3's Tuesday close vs the page class's
    Friday session — never implying one shared session)."""
    from skills.cvm.calculations.snapshot import resolve_snapshot
    _patch_snapshot_deps(
        monkeypatch,
        on_close={"price": 29.0, "date": "2026-11-22"})
    snap = resolve_snapshot("PETR4")
    # on 5e9 x 29.0 + pn 8e9 x 38.5 = 145e9 + 308e9 = 453e9 (≠ the
    # 500.5e9 the page-price x total read would give — the class weights)
    assert snap["market_cap"] == pytest.approx(453e9)
    # the page class (…4 = pn) reuses the MAIN price/date; the ON sibling
    # reads its OWN last close + its OWN date
    assert snap["class_prices"]["pn"] == {"price": 38.5,
                                         "date": "2026-11-24"}
    assert snap["class_prices"]["on"] == {"price": 29.0,
                                         "date": "2026-11-22"}
    # the EV rides the class-aware cap
    assert snap["enterprise_value"] == pytest.approx(453e9 + 70e9)


def test_snapshot_unit_guard_and_honest_gaps(monkeypatch):
    """A TRUE unit (KLBN11's shape: bdi 2 + spec UNT) carries NO market
    cap (the issuer-wide count would overstate it 3-5x — None, source
    "none") and no EV; the class prices still expose both classes' own
    trades. A price-less ticker answers the honest Nones — never a
    fabricated number."""
    from skills.cvm.calculations.snapshot import resolve_snapshot
    _patch_snapshot_deps(monkeypatch, is_unit=True,
                         on_close={"price": 20.0, "date": "2026-11-22"})
    snap = resolve_snapshot("KLBN11")
    assert snap["unit_ticker"] is True
    assert snap["market_cap"] is None
    assert snap["market_cap_source"] == "none"
    assert snap["enterprise_value"] is None
    # the classes' own trades still ride the block
    assert snap["class_prices"]["on"]["price"] == 20.0
    assert snap["class_prices"]["pn"]["price"] == 38.5

    # a price-less name: everything downstream degrades to None/""
    _patch_snapshot_deps(monkeypatch, price=None)
    gap = resolve_snapshot("ZZZZ4")
    assert gap["price"] is None
    assert gap["price_date"] is None
    assert gap["price_date_br"] == ""
    assert gap["market_cap"] is None
    assert gap["enterprise_value"] is None


def test_snapshot_ev_only_with_both_net_debt_sides(monkeypatch):
    """EV only exists when BOTH sides of the net-debt identity do (a
    missing caixa answers None — never a silent market_cap fallback)."""
    from skills.cvm.calculations.snapshot import resolve_snapshot
    _patch_snapshot_deps(monkeypatch, cash=None)
    snap = resolve_snapshot("PETR4")
    assert snap["market_cap"] == pytest.approx(38.5 * 13e9)
    assert snap["enterprise_value"] is None


# ══════════════════════════════════════════════════════════════════════════
# 2. THE CONSUMERS — the header, the identity card, the ratios mode
# ══════════════════════════════════════════════════════════════════════════

def test_company_header_and_identity_card_consume_the_snapshot(
        tmp_path, monkeypatch):
    """build_company_header reads the snapshot for price/date/shares/cap
    (the file's own cotahist close + market-cap blocks are retired), and
    the identity card renders the SESSION STAMP — "fechamento:
    dd/mm/aaaa" next to the price — from the snapshot's price_date."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    _patch_snapshot_deps(monkeypatch)
    from skills.cvm._shared_report.company_header import build_company_header
    header = build_company_header("PETR4")
    assert header["last_close"] == 38.5
    assert header["price_date"] == "2026-11-24"
    assert header["price_date_br"] == "24/11/2026"
    assert header["price_source"] == "b3_trades"
    assert header["total_shares"] == 13e9
    assert header["market_cap"] == pytest.approx(38.5 * 13e9)
    assert header["last_close_str"] == "38,50"
    assert header["class_prices"]["pn"]["date"] == "2026-11-24"

    # the identity card: the stamp next to the price
    from webui.templating import templates
    html = templates.get_template("partials/identity_card.html").render(
        header=header, t=lambda s, *a, **k: s)
    assert "R$ 38,50" in html
    assert "fechamento: 24/11/2026" in html
    # no date on the price → no stamp (never an invented session)
    html_nostamp = templates.get_template(
        "partials/identity_card.html").render(
        header={**header, "price_date_br": ""}, t=lambda s: s)
    assert "fechamento:" not in html_nostamp


# [1.0.0.0] THE CI CONTRACT (SPINOFF §16 — the fresh-clone green
# contract): the two snapshot-ratios pins read REAL DBs at the resolved
# data root (the DFP fundamental + the cotahist price/class chain — on
# the origin machine they exist and the pins run; on a fresh clone they
# don't). The skipif is the honest env answer: no DB, no pin — the
# suite stays green on a clean clone.
from pathlib import Path as _RootPath


def _real_dbs_present() -> bool:
    try:
        from data_sources.cvm._db import dfp_db_path
        from data_sources.b3.cotahist.catalog import db_path as _cot
        return dfp_db_path().exists() and _cot().exists()
    except Exception:
        return False


@pytest.mark.skipif(not _real_dbs_present(),
                    reason="DBs reais ausentes (DFP/cotahist) — o contrato CI §16: "
                            "clone limpo roda verde, o pin só roda com os DBs")
def test_ratios_mode_reads_the_one_snapshot(monkeypatch):
    """The ratios mode's price/market-cap/EV block consumes the snapshot
    (its own _get_price + market-cap/EV lane are retired): the mode's
    answers EQUAL the resolver's block."""
    _patch_snapshot_deps(monkeypatch)
    from skills.cvm.valuation.modes.ratios import ratios
    out = ratios(company="PETR4")
    assert out["status"] == "ok"
    snap = out["snapshot"]
    r = out["ratios"]
    assert r["price"] == snap["price"] == 38.5
    assert r["price_date"] == snap["price_date"] == "2026-11-24"
    assert r["price_source"] == snap["price_source"] == "b3_trades"
    assert r["market_cap"] == snap["market_cap"]
    assert r["ev"] == snap["enterprise_value"]
    assert r["unit_ticker"] is False
    # the sources block keeps the price-status shape summary() reads
    assert out["sources"]["price"]["status"] == "ok"


def test_company_ratios_and_valuation_share_one_mode(monkeypatch):
    """[the roadmap's item 3] CompanyService.ratios and ValuationService
    ._ratios route through the SAME ratios mode — both paths answer the
    SAME dpa / P-L / price-date basis (the old raw compute_all_ratios
    bypass in CompanyService answered a different one)."""
    fake_ratios = {
        "dpa": 1.85, "p_l": 4.17, "price": 38.5,
        "price_date": "2026-11-24", "price_source": "b3_trades",
        "market_cap": 500.5e9, "ev": 570.5e9, "unit_ticker": False,
        "total_shares": 13e9, "dividend_yield": 0.048,
    }

    def _fake_mode(company=""):
        return {"status": "ok", "ticker": company, "ratios": fake_ratios}

    monkeypatch.setattr(
        "skills.cvm.valuation.modes.ratios.ratios", _fake_mode)

    from webui.services.empresa.company import CompanyService
    from webui.services.empresa.valuation import ValuationService
    via_company = CompanyService().ratios("PETR4")
    via_valuation = ValuationService()._ratios("PETR4")
    assert via_company["dpa"] == via_valuation["dpa"] == 1.85
    assert via_company["p_l"] == via_valuation["p_l"] == 4.17
    assert via_company["price_date"] == via_valuation["price_date"]
    assert via_company["market_cap"] == via_valuation["market_cap"]
    # an error inside the mode surfaces the PT-BR shape, not a traceback
    monkeypatch.setattr(
        "skills.cvm.valuation.modes.ratios.ratios",
        lambda company="": {"status": "error", "error": "ticker inválido"})
    err = CompanyService().ratios("PETR4")
    assert err == {"_error": "ticker inválido"}


def test_company_ratios_partial_path_shapes(database_root, monkeypatch):
    """[v2.2.1.16] the mode's inner partial/error paths surface the
    ValuationService._ratios shapes (a price-less ticker answers
    {"_error": Preço indisponível …} on BOTH paths).
    [1.0.0.57] z.ai's P3 — the ratios path opened the dividends
    catalog through the real machinery with no root isolation, so a
    run left <repo>/database/b3/dividends.db on the PRODUCTION root
    (the zoo-leak's twin, pre-existing at 55). The fixture joins."""
    _patch_snapshot_deps(monkeypatch, price=None)
    from webui.services.empresa.company import CompanyService
    out = CompanyService().ratios("PETR4")
    assert "_error" in out
    assert "Preço indisponível" in out["_error"]


# ══════════════════════════════════════════════════════════════════════════
# 3. THE DPA UNIFICATION surface pin — the tab card × the engine
# ══════════════════════════════════════════════════════════════════════════

def _seed_b3_cash_and_stock(tmp_path, monkeypatch, cash_rows, stock_rows):
    """A tiny b3 dividends.db carrying BOTH cash_dividends and
    stock_dividends rows (the conftest kit seeds cash only; the split
    chain needs the stock table) — the catalog connect pointed at it."""
    p = tmp_path / "b3-dividends-full.db"
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE cash_dividends (
        ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
        last_date_prior TEXT, rate REAL, related_to TEXT,
        payment_date TEXT, remarks TEXT)""")
    conn.execute("""CREATE TABLE stock_dividends (
        ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
        last_date_prior TEXT, factor REAL, asset_issued TEXT,
        remarks TEXT)""")
    conn.executemany(
        "INSERT INTO cash_dividends (ticker, label, isin_code, approved_on, "
        "last_date_prior, rate, related_to, payment_date, remarks) "
        "VALUES (?,?,?,?,?,?,?,?,?)", cash_rows)
    conn.executemany(
        "INSERT INTO stock_dividends (ticker, label, isin_code, approved_on, "
        "last_date_prior, factor, asset_issued, remarks) "
        "VALUES (?,?,?,?,?,?,?,?)", stock_rows)
    conn.commit()
    conn.close()

    import data_sources.b3.dividends.catalog as b3cat

    def _connect(read_only=True):
        c = sqlite3.connect(p)
        c.row_factory = sqlite3.Row
        return c

    monkeypatch.setattr(b3cat, "connect", _connect)
    # the engine's own module-level caches must read the fresh rows
    from skills.cvm.calculations.engines import dividends as _div
    _div._events_memo.clear()
    _div._SPLIT_FACTOR_CACHE.clear()
    _div._NEXT_SESSION_CACHE.clear()
    return p


def test_tab_card_and_engine_answer_the_same_dpa(tmp_path, monkeypatch):
    """THE THREE-CONSUMER PIN (the roadmap's P1): the Proventos tab's 12M
    card and the dividends engine's dividends_at read the SAME events the
    SAME way — an income-only, data-com-anchored, split-adjusted 12M
    window. A split between the events and today deflates BOTH equally;
    the restituição stays out of both; the JCP counts at its gross rate in
    both."""
    from datetime import date as _d, timedelta
    today = _d.today()
    dc_e1 = (today - timedelta(days=200)).isoformat()
    dc_jcp = (today - timedelta(days=80)).isoformat()
    dc_rest = (today - timedelta(days=90)).isoformat()
    eff_split = (today - timedelta(days=100)).isoformat()
    _seed_b3_cash_and_stock(tmp_path, monkeypatch, [
        # E1: data com 200 days ago, rate 2.00 — the 2:1 split 100 days
        # ago deflates it to 1.00 (the split sits BETWEEN the event and
        # today, the current-share basis both reads wear)
        ("UNIF4", "DIVIDENDO", "BRUNIFACNPR6", dc_e1, dc_e1,
         2.00, "", dc_e1, ""),
        # the JCP (income, GROSS): post-split data com → no deflation
        ("UNIF4", "JRS CAP PROPRIO", "BRUNIFACNPR6", dc_jcp,
         dc_jcp, 0.40, "", dc_jcp, ""),
        # the restituição NEVER enters the income window (its own card
        # carries it)
        ("UNIF4", "REST CAP DIN", "BRUNIFACNPR6", dc_rest,
         dc_rest, 5.00, "", dc_rest, ""),
    ], [
        # the 2:1 desdobramento (percent form: factor 100) between the
        # dividend and today
        ("UNIF4", "DESDOBRAMENTO", "BRUNIFACNPR6", eff_split,
         eff_split, 100.0, "BRUNIFACNPR6", ""),
    ])

    from skills.cvm.calculations.engines.dividends import dividends_at
    engine_dpa = dividends_at("UNIF4", today.isoformat())
    assert engine_dpa == pytest.approx(1.00 + 0.40)   # 1.00 + 0.40 gross

    from webui.services.empresa.proventos import ProventosService
    svc = ProventosService()
    monkeypatch.setattr(
        ProventosService, "_price_map",
        staticmethod(lambda tk, a, b: ([], [])))
    res = svc.overview("UNIF4")
    by_label = {k["label"]: k for k in res["kpis"]}
    # the tab's own 12M card: the SAME number the engine answered (the
    # restituição rides its own card, out of the income read)
    assert by_label["Proventos 12M (data-ex)"]["value"] == "R$ 1,40"
    assert by_label["Restituição 12M (data-ex)"]["value"] == "R$ 5,00"


@pytest.mark.skipif(not _real_dbs_present(),
                    reason="DBs reais ausentes (cotahist calendar) — o contrato CI §16: "
                            "clone limpo roda verde, o pin só roda com os DBs")
def test_tab_events_carry_the_model_fields(tmp_path, monkeypatch):
    """The Proventos tab's events ARE the canonical model: data_com /
    data_ex (the resolved next session) / pagamento separated, the JCP
    gross flag, the split-adjusted twin — the same field set the engine
    builds (the tab adds only its chips).

    [1.0.0.3] THE STALE-CALENDAR TRUTH (the user's run broke the
    ordering pin): the gate opens when the DB FILES exist — but a
    cotahist with no session on/after the seeded 2026 dates answers
    None, and the model's contract is to pass that None THROUGH
    (never an invented session). The pin now answers whatever the
    calendar itself answers: the ordering assert rides only when the
    calendar resolves, and the surface's Data-ex row renders the
    model's own "—" when it can't. The seeding also rides the
    stock-table-bearing kit (the old cash-only seed left the split
    chain reading a missing table — stderr noise, no contract)."""
    # the stock-table-bearing kit (cash rows + the split chain's own
    # table present-but-empty; its own cache clears ride along)
    _seed_b3_cash_and_stock(tmp_path, monkeypatch, [
        ("MDL11", "DIVIDENDO", "BRMDL11ACNPR6", "2026-01-05",
         "2026-01-10", 1.00, "", "2026-03-01", ""),
        ("MDL11", "JRS CAP PROPRIO", "BRMDL11ACNPR6", "2026-02-05",
         "2026-02-10", 0.30, "", "2026-03-05", ""),
    ], [])
    from data_sources.b3.cotahist.query_engine import next_session_on_or_after
    from webui.services.empresa.proventos import ProventosService
    svc = ProventosService()
    monkeypatch.setattr(
        ProventosService, "_price_map",
        staticmethod(lambda tk, a, b: ([], [])))
    events = svc._fetch_events("MDL11")
    by = {(e["type_key"], e["data_com"]): e for e in events}
    div = by[("div", "2026-01-10")]
    jcp = by[("jcp", "2026-02-10")]
    # the date trio on the surface payload
    assert div["data_com"] == "2026-01-10"
    assert div["pagamento"] == "2026-03-01"
    assert div["approved_on"] == "2026-01-05"
    assert div["jcp_gross"] is False
    assert jcp["jcp_gross"] is True
    assert jcp["rate"] == pytest.approx(0.30)
    assert jcp["rate_adj"] == pytest.approx(0.30)   # no split → no-op
    assert jcp["share_class"] == "pn"
    assert jcp["unit_composed"] is False
    assert jcp["source"] == "b3"
    # the data-ex IS the calendar's next session after the data com —
    # WHATEVER the calendar answers (cotahist's own truth — the model
    # resolves through it, never a calendar guess; a cotahist with no
    # synced session on/after the date answers None, and the model
    # passes the None through rather than inventing a session)
    expected_ex = next_session_on_or_after("2026-01-11")
    assert div["data_ex"] == expected_ex
    if expected_ex is not None:
        assert div["data_ex"] > div["data_com"]

    # the surface's own rows: the LAST PAID event (the JCP — pagamento
    # 2026-03-05, the latest cash that landed) rides the panel, and Data
    # com + the RESOLVED Data-ex read SEPARATE fields — the surface
    # renders the model's own values for THAT event.
    res = svc.overview("MDL11")
    resumo = next(s for s in res["sections"] if s["type"] == "two_column")
    last = resumo["left_rows"]
    labels = {row["label"]: row["value"] for row in last}
    assert labels["Data com"] == "10/02/2026"          # the JCP's data com
    assert labels["Data de pagamento"] == "05/03/2026"   # the JCP (last paid)
    # the Data-ex row rides the MODEL's own value — its ISO form when
    # the calendar resolved, the model's own "—" when it couldn't
    assert labels["Data-ex"] == (
        _fmt_br(jcp["data_ex"]) if jcp["data_ex"] else "—")
    # the JCP rate row labels its GROSS basis
    jcp_row = next(r for r in last
                   if r["label"] == "Valor por ação"
                   and r.get("tooltip"))
    assert "BRUTO" in jcp_row["tooltip"]


def _fmt_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}"


# ══════════════════════════════════════════════════════════════════════════
# [1.0.0.4] THE PARTIAL-FINANCIALS REGRESSION — the 1.0.0.3 review's
# P2 answered: the 1.0.0.3 fix made the partial block carry the
# snapshot's own price_source + ev, but the coverage proved only the
# price-UNAVAILABLE error path (test_company_ratios_partial_path_shapes
# sets price=None — the mode returns BEFORE the partial block exists).
# The pins below force the REAL partial state: price present, every
# financial engine None (the DFP-present-but-empty machine's own world).
# ══════════════════════════════════════════════════════════════════════════

def _force_all_financial_engines_to_none(monkeypatch):
    """The walk's twelve engine reads answer None — every engine misses,
    the snapshot still resolving through its own patched reads (the
    price/shares/cap/EV lanes)."""
    import skills.cvm.valuation.modes.ratios as ratios_mod
    for name in ("ttm_earnings_at", "revenue_at", "ebit_at", "pl_at",
                 "debt_at", "cash_at", "da_at", "operating_cf_at",
                 "investing_cf_at", "shares_at", "dividends_at",
                 "total_assets_at"):
        monkeypatch.setattr(ratios_mod, name, lambda *a, **k: None)


def test_partial_financials_path_carries_the_snapshot_fields(monkeypatch):
    """The 1.0.0.3 fix, finally protected: price present + every
    financial engine None → status "partial", and the partial payload
    carries the SNAPSHOT's own price_source and ev (a non-None EV rides
    verbatim), plus the snapshot's market cap and share count — the
    exact shape a no-DFP machine reads, the one that needs the source
    label the most."""
    _patch_snapshot_deps(monkeypatch)
    _force_all_financial_engines_to_none(monkeypatch)
    from skills.cvm.valuation.modes.ratios import ratios
    out = ratios(company="PETR4")
    snap = out["snapshot"]
    assert out["ratios"]["status"] == "partial"
    assert out["ratios"]["price"] == 38.5
    assert out["ratios"]["price_source"] == \
        snap["price_source"] == "b3_trades"
    assert "ev" in out["ratios"]
    assert out["ratios"]["ev"] == \
        snap["enterprise_value"] == pytest.approx(570.5e9)
    assert out["ratios"]["market_cap"] == pytest.approx(500.5e9)
    assert out["ratios"]["total_shares"] == 13e9
    # the walk's own reads are the honest "not found" block
    assert out["sources"]["financials"]["status"] == "not_found"


def test_partial_financials_path_carries_the_honest_none_ev(monkeypatch):
    """The EV-None twin (the 1.0.0.3 review's required pin): a snapshot
    that could not build the EV (a missing net-debt side — cash) must
    answer ev=None in the partial shape — the SAME honest None the
    main path pins at ratios_result["ev"], never a fabricated
    market_cap fallback."""
    _patch_snapshot_deps(monkeypatch, cash=None)
    _force_all_financial_engines_to_none(monkeypatch)
    from skills.cvm.valuation.modes.ratios import ratios
    out = ratios(company="PETR4")
    assert out["ratios"]["status"] == "partial"
    assert out["ratios"]["price_source"] == "b3_trades"
    assert "ev" in out["ratios"]
    assert out["ratios"]["ev"] is None


# ══════════════════════════════════════════════════════════════════════════
# [1.0.0.4] THE DETERMINISTIC CALENDAR PAIR — the 1.0.0.3 review's
# second P2 answered: test_tab_events_carry_the_model_fields answers
# whatever the REAL cotahist calendar answers (a particular DB
# exercises ONE outcome — resolved or unresolved, whichever it holds).
# The pair below patches the calendar itself, so BOTH outcomes are
# pinned deterministically; the real-DB integration test above stays
# as the environmental check.
# ══════════════════════════════════════════════════════════════════════════

def _seed_one_mdl11_event(tmp_path, monkeypatch):
    """One MDL11 dividend through the stock-table-bearing kit (the
    b3 catalog pointed at the temp DB; the engine's own caches
    cleared — the next-session cache included, so the patched calendar
    is actually consulted)."""
    _seed_b3_cash_and_stock(tmp_path, monkeypatch, [
        ("MDL11", "DIVIDENDO", "BRMDL11ACNPR6", "2026-01-05",
         "2026-01-10", 1.00, "", "2026-03-01", ""),
    ], [])


def test_the_data_ex_pair_when_the_calendar_resolves(tmp_path, monkeypatch):
    """RESOLVED: the calendar answers the next session after the data
    com — the model preserves it verbatim (never a day of its own
    invention) and the surface's Data-ex row shows the formatted
    date."""
    _seed_one_mdl11_event(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "data_sources.b3.cotahist.query_engine.next_session_on_or_after",
        lambda day: "2026-01-12")
    from webui.services.empresa.proventos import ProventosService
    svc = ProventosService()
    monkeypatch.setattr(ProventosService, "_price_map",
                        staticmethod(lambda tk, a, b: ([], [])))
    events = svc._fetch_events("MDL11")
    by = {(e["type_key"], e["data_com"]): e for e in events}
    div = by[("div", "2026-01-10")]
    assert div["data_ex"] == "2026-01-12"        # the calendar's own word
    assert div["data_ex"] > div["data_com"]
    res = svc.overview("MDL11")
    resumo = next(s for s in res["sections"] if s["type"] == "two_column")
    labels = {row["label"]: row["value"]
              for row in resumo["left_rows"]}
    assert labels["Data com"] == "10/01/2026"
    assert labels["Data de pagamento"] == "01/03/2026"
    assert labels["Data-ex"] == "12/01/2026"    # the formatted session


def test_the_data_ex_pair_when_the_calendar_cannot_see_the_session(
        tmp_path, monkeypatch):
    """UNRESOLVED (the stale cotahist — no synced session on/after the
    seeded date): the model passes the None THROUGH (never an invented
    session) and the surface's Data-ex row renders the em-dash — the
    1.0.0.3 truth, pinned deterministically at last instead of
    whenever the real DB cooperates."""
    _seed_one_mdl11_event(tmp_path, monkeypatch)
    monkeypatch.setattr(
        "data_sources.b3.cotahist.query_engine.next_session_on_or_after",
        lambda day: None)
    from webui.services.empresa.proventos import ProventosService
    svc = ProventosService()
    monkeypatch.setattr(ProventosService, "_price_map",
                        staticmethod(lambda tk, a, b: ([], [])))
    events = svc._fetch_events("MDL11")
    by = {(e["type_key"], e["data_com"]): e for e in events}
    div = by[("div", "2026-01-10")]
    assert div["data_ex"] is None                # the None survives whole
    res = svc.overview("MDL11")
    resumo = next(s for s in res["sections"] if s["type"] == "two_column")
    labels = {row["label"]: row["value"]
              for row in resumo["left_rows"]}
    assert labels["Data-ex"] == "—"             # the honest em-dash


# ══════════════════════════════════════════════════════════════════════════
# 4. [1.0.0.19] THE ISSUER-CLASSIFICATION POLICY REGISTRY — the
#    Bank/FII/BDR valuation policies round (webui/services/empresa/issuer_policy.py
#    + the ValuationService gate on every ratio surface)
# ══════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def _reset_policy_memo():
    """The classification is MEMOIZED per (data root, ticker) — every
    test starts from a pristine memo so a seed inside one test
    re-answers (the company_tabs._MEMO determinism contract; the
    cotahist instrument_class cache rides along — the suffix/cotahist
    rungs read it)."""
    from webui.services.empresa import issuer_policy
    from data_sources.b3.cotahist import query_engine as _cot_qe
    issuer_policy._MEMO.clear()
    _cot_qe._INSTRUMENT_CACHE.clear()
    yield
    issuer_policy._MEMO.clear()
    _cot_qe._INSTRUMENT_CACHE.clear()


def _mk_instruments(rows: list[tuple]) -> None:
    """A synthetic b3/instruments.db through the real catalog machinery
    (test_company_tabs.py's _mk_db shape — the classification's OWN
    table: TckrSymb · Asst · SctyCtgyNm · CrpnNm)."""
    from data_sources.b3.api.catalog import B3_TABLES, connect, ensure_schema
    cols = ["TckrSymb", "Asst", "SctyCtgyNm", "SgmtNm", "CrpnNm"]
    table = B3_TABLES["instruments"]["table"]
    conn = connect("instruments", read_only=False)
    try:
        ensure_schema(conn, "instruments", cols)
        ph = ", ".join("?" * len(cols))
        conn.executemany(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph})",
            [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


# the seed rows: a whole issuer zoo — a BDR (with its sibling class), a
# FII, a bank, an industrial, a plain share
_ZOO = lambda: (   # noqa: E731 — a seed helper, not a def
    _mk_instruments([
        ("AAPL34", "AAPL", "BDR", "CASH", "APPLE INC."),
        ("AAPL35", "AAPL", "BDR", "CASH", "APPLE INC."),
        ("AAPL34M", "AAPL", "BDR", "ODD LOT", "APPLE INC."),
        ("HGLG11", "HGLG", "FUNDS", "CASH", "PATRIA LOG - FDO INV IMOB"),
        ("ITUB4", "ITUB", "SHARES", "CASH", "ITAU UNIBANCO HOLDING S.A."),
        ("SANB11", "SANB", "UNIT", "CASH", "BCO SANTANDER (BRASIL) S.A."),
        ("BDLL4", "BDLL", "SHARES", "CASH", "BARDELLA S.A. IND. MEC."),
        ("PETR4", "PETR", "SHARES", "CASH", "PETROLEO BRASILEIRO S.A."),
    ]),)


def test_policy_classification_ladder(database_root):
    """The ladder's first rung — the B3 instruments catalog: SctyCtgyNm
    BDR → bdr (with the underlying off Asst and the SIBLING classes of
    the same root, the odd-lot M variant excluded), FUNDS → fii, SHARES →
    the corporate default with the catalog's own provenance."""
    _ZOO()
    from webui.services.empresa.issuer_policy import issuer_policy_for
    bdr = issuer_policy_for("AAPL34")
    assert bdr["class"] == "bdr"
    assert bdr["source"] == "instruments:SctyCtgyNm=BDR"
    assert bdr["underlying"] == "AAPL"
    assert bdr["corp_name"] == "APPLE INC."
    assert bdr["siblings"] == [{"ticker": "AAPL35",
                                "corp": "APPLE INC."}]
    fii = issuer_policy_for("HGLG11")
    assert fii["class"] == "fii"
    assert fii["source"] == "instruments:SctyCtgyNm=FUNDS"
    assert fii["corp_name"] == "PATRIA LOG - FDO INV IMOB"
    corp = issuer_policy_for("PETR4")
    assert corp["class"] == "corporate"
    assert corp["source"] == "instruments:SctyCtgyNm=SHARES"
    # the fail-open floor: a ticker NO source knows → corporate, today's
    # behavior exactly, with the honest "fail-open" provenance
    unknown = issuer_policy_for("ZZZZ4")
    assert unknown["class"] == "corporate"
    assert unknown["source"] == "fail-open:unknown"


def test_policy_bank_lane_is_the_marked_curated_roots(database_root):
    """The bank lane — the CURATED root list (the roadmap's marked
    last-resort): a catalog SHARES row for ITUB4 still classifies bank
    (the provenance says "curated:", never pretending the catalog named
    it), a unit's own page (SANB11) reads the issuer root SANB, and a
    NOT-listed industrial (BDLL4 — Bardella, NOT Bradesco) stays
    corporate. With NO catalog at all the lane still answers (an empty
    root is unknown, never an error verdict)."""
    _ZOO()
    from webui.services.empresa.issuer_policy import issuer_policy_for
    itub = issuer_policy_for("ITUB4")
    assert itub["class"] == "bank"
    assert itub["source"] == "curated:bank-roots:ITUB"
    assert "curada" in itub["note"]           # the note SAYS it's curated
    sanb = issuer_policy_for("SANB11")
    assert sanb["class"] == "bank"
    assert sanb["source"] == "curated:bank-roots:SANB"
    bardella = issuer_policy_for("BDLL4")
    assert bardella["class"] == "corporate"
    # no instruments.db at all: the curated lane answers on its own
    itub_nodb = issuer_policy_for("BBAS3")
    assert itub_nodb["class"] == "bank"
    assert itub_nodb["source"] == "curated:bank-roots:BBAS"


def test_the_dominant_bdi_wins_before_the_spec_60(cotahist_db):
    """[1.0.0.59 → 1.0.0.60] THE CLASSIFIER'S OWN TWO CONTRACTS:

    · [1.0.0.59] the user's shared-db log — "column cotahist.spec_code
      must appear in the GROUP BY clause" — the bare-column aggregate
      SQLite tolerates and PostgreSQL refuses: BOTH queries group
      every column they select now (the portability contract).
    · [1.0.0.60] claude's P2 + openai's P2 + z.ai's P3-7 (openai RAN
      the shape on SQLite): the 59 dominant-PAIR query could let a
      smaller single-spec bdi OUTVOTE a larger bdi split across two
      specs — the aggregate BDI count decides FIRST now, the spec
      only sorts within the winner (two queries, deterministic
      tie-breakers).
    """
    import sqlite3
    from data_sources.b3.cotahist import query_engine as _qe
    _qe._INSTRUMENT_CACHE.clear()
    c = sqlite3.connect(str(cotahist_db))
    # a UNT: 3 rows spec UNT under bdi 2 — the dominant spec within
    # the dominant bdi
    c.executemany(
        "INSERT INTO cotahist (refdate, symbol, bdi_code, spec_code,"
        " market_type) VALUES (?, ?, ?, ?, ?)",
        [("2026-12-18", "UNIT4", 2, "UNT", 10)] * 3
        + [("2026-12-18", "UNIT4", 2, "ON", 10)])  # one stray ON row
    # a FII: bdi 12, spec CI
    c.execute("INSERT INTO cotahist (refdate, symbol, bdi_code,"
              " spec_code, market_type)"
              " VALUES ('2026-12-18', 'FUND11', 12, 'CI', 10)")
    # [1.0.0.60] openai's counterexample — bdi 2 split 3+3 across two
    # specs (6 rows) vs bdi 12 carrying 5 single-spec rows: the 59
    # dominant-PAIR query answered the PAIR (12, CI) and flipped the
    # class to FII; the aggregate BDI count owns the decision now
    c.executemany(
        "INSERT INTO cotahist (refdate, symbol, bdi_code, spec_code,"
        " market_type) VALUES (?, ?, ?, ?, ?)",
        [("2026-12-18", "FLIP4", 2, "UNT", 10)] * 3
        + [("2026-12-18", "FLIP4", 2, "ON", 10)] * 3
        + [("2026-12-18", "FLIP4", 12, "CI", 10)] * 5)
    c.commit()
    c.close()
    assert _qe.instrument_class("UNIT4") == {
        "bdi": 2, "kind": "Ação", "is_unit": True}
    assert _qe.instrument_class("FUND11")["kind"] == "FII"
    # the flip book: bdi 2's SIX rows beat bdi 12's five — Ação, and
    # the dominant spec within bdi 2 answers UNT (the tie 3×3 breaks
    # deterministically by spec_code ASC — never the bdi 12 FII read
    # the 59 pair query gave this exact shape)
    flip = _qe.instrument_class("FLIP4")
    assert flip["bdi"] == 2 and flip["kind"] == "Ação", flip
    assert flip["is_unit"] is False  # the 3×3 spec tie breaks to ON
    # (spec_code ASC) — deterministic, never a coin flip
    _qe._INSTRUMENT_CACHE.clear()
    # the query texts own the portable GROUP BYs (PostgreSQL's own
    # requirement — the external layer passes them straight through)
    from pathlib import Path as _P
    _src = _P(_qe.__file__).read_text(encoding="utf-8")
    assert '" GROUP BY bdi_code"' in _src, (
        "the BDI decision must ride the AGGREGATE bdi count — "
        "grouped by bdi_code alone, spec_code never bare in the "
        "SELECT (the user's own shared-db error log)")
    assert "AND bdi_code = ? GROUP BY spec_code" in _src, (
        "the spec query groups by spec_code and rides the winning "
        "bdi — both portable, both deterministic")


def test_policy_cotahist_and_suffix_rungs(database_root, monkeypatch):
    """The corroborating rungs — with NO instruments row: the cotahist
    BDI code (12 = FII · 34/35/36 = BDR, the same authoritative
    instrument_class the market-cap lane reads), then the shared BDR
    suffix predicate; and the fail-open floor when nothing resolves."""
    from webui.services.empresa.issuer_policy import issuer_policy_for
    from data_sources.b3.cotahist import query_engine as _cot_qe
    monkeypatch.setattr(
        _cot_qe, "instrument_class",
        lambda t: {"bdi": 12, "kind": "FII", "is_unit": False})
    assert issuer_policy_for("MXRF11")["source"] == "cotahist:bdi=12"
    assert issuer_policy_for("MXRF11")["class"] == "fii"
    monkeypatch.setattr(
        _cot_qe, "instrument_class",
        lambda t: {"bdi": 34, "kind": "BDR", "is_unit": False})
    assert issuer_policy_for("GOGL34")["class"] == "bdr"
    assert issuer_policy_for("GOGL34")["source"] == "cotahist:bdi=34"
    # the suffix rung (the shared is_bdr cut — no catalog, no cotahist)
    monkeypatch.setattr(
        _cot_qe, "instrument_class",
        lambda t: {"bdi": None, "kind": None, "is_unit": False})
    assert issuer_policy_for("MSFT34")["class"] == "bdr"
    assert issuer_policy_for("MSFT34")["source"] == "suffix:BDR(34/35/36)"
    # a BR share answers corporate (never the suffix predicate)
    assert issuer_policy_for("PETR4")["class"] == "corporate"
    assert issuer_policy_for("PETR4")["source"] == "fail-open:unknown"


def test_policy_never_raises_on_a_broken_catalog(database_root):
    """A corrupt instruments.db (bytes, not a DB) is UNKNOWN, never an
    error: the ladder degrades to the next rung — the curated bank lane
    still answers, an industrial stays corporate fail-open."""
    import sqlite3 as _sq
    from data_sources.b3.api.catalog import db_path
    p = db_path("instruments")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"not a sqlite database at all")
    from webui.services.empresa.issuer_policy import issuer_policy_for
    assert issuer_policy_for("ITUB4")["class"] == "bank"
    assert issuer_policy_for("PETR4")["class"] == "corporate"


# a corporate-shaped ratios dict (the walk's manual market block + the
# registry keys the gated surfaces read) — the fakes the surface pins ride
_FAKE_RATIOS = {
    "p_l": 8.1, "p_vpa": 1.9, "ev_ebitda": 4.2, "dividend_yield": 0.04,
    "market_cap": 5.0e11, "ev": 6.0e11, "roe": 0.21, "roa": 0.012,
    "price": 33.0, "price_date": "2026-12-18", "price_source": "b3_trades",
    "total_shares": 1e10, "ev_ebit": 9.0, "ev_sales": 2.5, "ev_fcf": 12.0,
    "p_ebit": 6.5, "p_ebitda": 5.5, "net_debt_ebitda": 1.8, "dl_ebit": 2.2,
    "divida_liquida_ebitda": 1.9, "lpa": 4.0, "vpa": 17.0, "dpa": 1.2,
    "rps": 12.0, "psr": 2.75, "ebitda": 5.0e10, "ebit": 3.0e10,
    "net_margin": 0.25, "ebitda_margin": 0.38, "debt_equity": 2.9,
    "current_ratio": 1.1, "quick_ratio": 1.0, "cash_ratio": 0.3,
    "interest_coverage": 4.0, "financial_leverage": 12.0,
    "cash_flow_to_debt": 0.2, "gross_debt_equity": 3.3,
    "lucro_liquido": 2.5e10, "fco": 4.0e10, "fcf": 3.0e10,
    "revenue_growth_1y": 0.06, "altman_z": 2.9, "irr": 0.11,
    "wacc": 0.1, "dcf_margin_of_safety": 0.08, "graham_number": 42.0,
    "dcf_intrinsic_value": 40.0, "earnings_yield": 0.123,
    "working_capital": 1.0e10, "divida_bruta": 2.0e11, "caixa": 9.0e10,
    "patrimonio_liquido": 2.6e11, "ativo_total": 3.1e12,
    "receita_liquida": 3.6e11, "lucro": 2.5e10,
}


def _fake_ratios_service(monkeypatch, ratios=None):
    """A ValuationService whose ratios walk answers the fake dict (and
    whose payload cache is OFF — the gate tests never touch the store)."""
    from webui.services.empresa.valuation import ValuationService
    payload = dict(ratios if ratios is not None else _FAKE_RATIOS)
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: None))
    return ValuationService()


def _guard_ratios_service(monkeypatch):
    """The DFP-walk GUARD — the corporate ratios walk must NEVER run on
    a FII/BDR page (the roadmap's rule): _ratios raises if called."""
    from webui.services.empresa.valuation import ValuationService

    def _boom(self, tk):
        raise AssertionError(
            "the BR DFP ratios walk must never run on a FII/BDR page")
    monkeypatch.setattr(ValuationService, "_ratios", _boom)
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: None))
    return ValuationService()


def test_bank_payload_fences_the_corporate_multiples(database_root,
                                                     monkeypatch):
    """THE GATED SURFACES, bank side — a bank's Valuation tab has NO
    EV/EBITDA card, NO EV/EBITDA heatmap row, NO EV/EV-EBITDA Mercado
    rows, NO EBIT/EBITDA + EV múltiplos groups, NO P/EBIT + P/EBITDA
    rows in the Preço table, NO fenced keys in Todas as métricas, the
    honest policy note riding every surface, and the Red Flags verdict
    reading "Não aplicável" instead of the category error."""
    _ZOO()
    svc = _fake_ratios_service(monkeypatch)

    ov = svc._build_overview("ITUB4")
    assert ov["issuer_policy"]["class"] == "bank"
    kpi_labels = [k["label"] for k in ov["kpis"]]
    assert "EV/EBITDA" not in kpi_labels          # the card is GONE
    assert "P/VPA" in kpi_labels and "ROE" in kpi_labels
    # [1.0.0.45] the heatmap's four groups are each its own BOX now
    # (the user's ask — the continuous 8-column table is gone)
    heat = next(s for s in ov["sections"]
                if s["type"] == "heatmap_boxes")
    assert [b["label"] for b in heat["boxes"]] == [
        "Múltiplos", "Rentabilidade", "Margens", "Solvência · Renda"]
    multi = next(b for b in heat["boxes"]
                 if b["label"] == "Múltiplos")
    heat_labels = [r[0]["text"] if isinstance(r[0], dict) else r[0]
                   for r in multi["rows"]]
    assert "EV/EBITDA" not in heat_labels     # the heatmap pair is GONE
    # [1.0.0.49] the Mercado tables are BOXES now (three kpi_boxes
    # groups); the fence drops the EV/EV-EBITDA rows from their boxes
    mercado = next(s for s in ov["sections"] if s["type"] == "kpi_boxes"
                   and s["title"] == "Métricas de Mercado")
    mercado_labels = [r["label"] for b in mercado["boxes"]
                      for r in b["rows"]]
    assert "EV" not in mercado_labels and "EV/EBITDA" not in mercado_labels
    assert "Market Cap" in mercado_labels      # the bank-safe ones stay
    # the honest note rides FIRST (question set + the fence, one table)
    note = ov["sections"][0]
    assert note["title"] == "Política de avaliação — Banco"
    assert "não se aplicam a bancos" in note["description"]
    note_labels = [r[0]["text"] for r in note["rows"]]
    assert "P/VP (P/BV)" in note_labels and "ROE" in note_labels
    assert "NIM (margem financeira)" in note_labels   # honest sem-fonte
    assert "EV/EBITDA" in note_labels and "EV" in note_labels

    mp = svc._build_multiples("ITUB4")
    group_names = [g["name"] for g in mp["groups"]]
    assert "EBIT/EBITDA" not in group_names and "EV" not in group_names
    assert group_names[0] == "Política"          # the note group first
    preco = next(g for g in mp["groups"] if g["name"] == "Preço")
    preco_tbl = next(s for s in preco["sections"] if s["type"] == "table")
    preco_rows = [r[0]["text"] if isinstance(r[0], dict) else r[0]
                  for r in preco_tbl["rows"]]
    assert "P/EBIT" not in preco_rows and "P/EBITDA" not in preco_rows
    assert "P/L" in preco_rows and "P/VPA" in preco_rows

    am = svc._build_all_metrics("ITUB4")
    keys = [m["key"] for g in am["groups"] for m in g["metrics"]
            if "key" in m]
    assert "ev_ebitda" not in keys and "ev" not in keys
    assert "ev_ebit" not in keys and "net_debt_ebitda" not in keys
    assert "p_vpa" in keys and "roe" in keys
    assert am["groups"][0]["name"] == "Política de avaliação — Banco"

    rf = svc._build_red_flags("ITUB4")
    row_labels = [r[0] for r in rf["sections"][0]["rows"]]
    assert "EV/EBITDA" not in row_labels
    assert "Dívida líquida / EBITDA" not in row_labels
    na = next(r for r in rf["sections"][0]["rows"]
              if r[0] == "EV/EBITDA · Dívida Líq./EBITDA")
    assert na[2] == "ℹ Não aplicável"
    # [1.0.0.42] the "O que significa" cell rides the {left: true}
    # prose contract — the text unwraps
    assert na[3]["left"] is True
    assert "não separa a dívida operacional" in na[3]["text"]

    intr = svc._build_intrinsic("ITUB4")
    # [1.0.0.45] the summary TABLE is back (the user's own report:
    # "you deleted the table Valor Intrínseco — DCF + TIR and datas,
    # restore it"); [1.0.0.47] the three column-sets are EACH ITS OWN
    # BOX (the user's clarification — the same heatmap_boxes shape the
    # four-group heatmap wears); the fence blanks the EV/EBITDA pair
    # in the Âncoras box, the bank-safe anchors stay
    summary = next(s for s in intr["sections"]
                   if s.get("title") == "Valor Intrínseco — DCF + TIR")
    assert summary["type"] == "heatmap_boxes"
    box_labels = {b["label"]: b for b in summary["boxes"]}
    assert [b["label"] for b in summary["boxes"]] == [
        "Intrínseco vs Preço", "Retorno", "Âncoras"]
    anchor_labels = [row[0]["text"]
                     for row in box_labels["Âncoras"]["rows"]]
    dcf_labels = [row[0]["text"]
                  for row in box_labels["Intrínseco vs Preço"]["rows"]]
    assert "EV/EBITDA" not in anchor_labels and "P/L" in anchor_labels
    assert "DCF Valor Intrínseco" in dcf_labels
    # the honest policy note rides FIRST in the sections
    assert intr["sections"][0]["title"] == "Política de avaliação — Banco"

    fund = svc._build_fundamentals("ITUB4")
    endr = next(sub for g in fund["groups"] for sub in g["subsections"]
                if sub["name"] == "Endividamento")
    lev_items = [i["label"] for s in endr["sections"]
                 if s["type"] == "ratio_grid"
                 for i in s["categories"][0]["items"]]
    assert "Dív. Líq./EBITDA" not in lev_items
    assert "Dívida/PL" in lev_items               # the bank-safe ones stay


def test_fii_payload_answers_its_own_question_set(database_root,
                                                  monkeypatch):
    """THE GATED SURFACES, FII side — every subtab answers the FII's own
    question set (P/VP · DY · NAV · vacância): the DY the repo can answer
    TODAY computes (proventos B3 + cotação), the FNET-sourced rows name
    the fonte honestly, and the corporate DFP ratios walk NEVER RUNS (a
    raised _ratios guards it)."""
    _ZOO()
    monkeypatch.setattr(
        "skills.cvm.calculations.snapshot.resolve_snapshot",
        lambda tk: {"price": 120.0, "price_source": "cotahist",
                   "price_date_br": "18/12/2026"})
    monkeypatch.setattr(
        "skills.cvm.calculations.engines.dividends.dividends_at",
        lambda tk, day: 9.6)
    svc = _guard_ratios_service(monkeypatch)

    ov = svc._build_overview("HGLG11")
    assert ov["issuer_policy"]["class"] == "fii"
    by_label = {k["label"]: k["value"] for k in ov["kpis"]}
    assert by_label["Preço"] == "R$ 120,00"
    assert by_label["Dividend Yield (12M)"] == "8,00%"   # 9.6 / 120
    assert by_label["P/VP"] == "—"                       # no fonte yet
    qs = next(s for s in ov["sections"]
              if s["title"] == "O que se lê em um FII — HGLG11")
    rows = {r[0]: r for r in qs["rows"]}
    assert "FNET — ainda não sincronizada no BraFin" in rows["Vacância"][2]
    assert "FNET — ainda não sincronizada no BraFin" in rows["NAV por cota"][2]
    assert rows["Dividend Yield (12M)"][2] == "Proventos B3 + cotações"
    why = next(s for s in ov["sections"]
               if s["type"] == "table" and "múltiplos corporativos" in s["title"])
    assert why["rows"][0][1] == "— Não aplicável a FII"
    # every subtab answers the same set (no EV/EBITDA anywhere)
    for build, sub in ((svc._build_multiples, "multiples"),
                       (svc._build_intrinsic, "intrinsic"),
                       (svc._build_fundamentals, "fundamentals"),
                       (svc._build_all_metrics, "all"),
                       (svc._build_red_flags, "red_flags")):
        payload = build("HGLG11")
        assert payload["issuer_policy"]["class"] == "fii", sub
        assert "_error" not in payload, sub
    mp = svc._build_multiples("HGLG11")
    assert [g["name"] for g in mp["groups"]] == ["O que ler — FII"]
    am = svc._build_all_metrics("HGLG11")
    assert am["groups"][0]["metrics"][0]["label"] in ("Preço", "Dividend Yield (12M)")


def test_bdr_payload_answers_its_own_question_set(database_root,
                                                  monkeypatch):
    """THE GATED SURFACES, BDR side — the Valuation tab answers the
    BDR's OWN question set: the underlying + the sibling classes linked
    (AAPL35 → its company page), the receipt's own quote, the Proventos
    link, and the honest "fora do escopo" for the underlying's
    fundamentals. The BR DFP formulas never run (the _ratios guard)."""
    _ZOO()
    monkeypatch.setattr(
        "skills.cvm.calculations.snapshot.resolve_snapshot",
        lambda tk: {"price": 95.45, "price_source": "b3_trades",
                   "price_date_br": "18/12/2026"})
    svc = _guard_ratios_service(monkeypatch)

    ov = svc._build_overview("AAPL34")
    assert ov["issuer_policy"]["class"] == "bdr"
    assert ov["issuer_policy"]["underlying"] == "AAPL"
    by_label = {k["label"]: k["value"] for k in ov["kpis"]}
    assert by_label["Subjacente"] == "APPLE INC. (AAPL)"
    assert by_label["Preço do BDR"] == "R$ 95,45"
    qs = ov["sections"][0]
    rows = {r[0]: r for r in qs["rows"]}
    assert rows["Ativo subjacente"][1] == "APPLE INC. (AAPL)"
    # the sibling class LINKS its own company page
    sib = next(r for r in qs["rows"] if r[0] == "↳ Classe BDR irmã")
    assert sib[1] == {"text": "AAPL35", "link": "/webui/company/AAPL35"}
    # the underlying's fundamentals: the honest out-of-scope note
    assert rows["Fundamentos do subjacente"][1] == "— fora do escopo"
    assert "DFP" in ov["issuer_policy"]["note"]   # the never-runs promise
    # every subtab answers the BDR set — never a BR DFP formula
    for build in (svc._build_multiples, svc._build_intrinsic,
                  svc._build_fundamentals, svc._build_all_metrics,
                  svc._build_red_flags):
        payload = build("AAPL34")
        assert payload["issuer_policy"]["class"] == "bdr"
        assert "_error" not in payload


def test_corporate_payload_is_byte_today(database_root, monkeypatch):
    """THE FAIL-OPEN DEFAULT — a corporate page keeps today's full set:
    the EV/EBITDA KPI card, the EV/EBITDA heatmap row + Mercado rows, the
    EBIT/EBITDA + EV múltiplos groups, the fenced keys in Todas as
    métricas and the EV/EBITDA Red Flags row — the policy field rides as
    provenance only (class corporate, empty fences, no note section)."""
    _ZOO()
    svc = _fake_ratios_service(monkeypatch)

    ov = svc._build_overview("PETR4")
    pol = ov["issuer_policy"]
    assert pol["class"] == "corporate"
    assert pol["fenced"] == [] and pol["question_set"] == []
    assert pol["source"] == "instruments:SctyCtgyNm=SHARES"
    kpi_labels = [k["label"] for k in ov["kpis"]]
    assert "EV/EBITDA" in kpi_labels                    # the card stays
    assert ov["sections"][0]["type"] == "heatmap_boxes"   # no note section
    heat = next(s for s in ov["sections"]
                if s["type"] == "heatmap_boxes")
    # [1.0.0.45] the four groups are each its own box; the Múltiplos
    # box keeps every row the corporate build always answered
    multi = next(b for b in heat["boxes"] if b["label"] == "Múltiplos")
    heat_labels = [r[0]["text"] if isinstance(r[0], dict) else r[0]
                   for r in multi["rows"]]
    assert "EV/EBITDA" in heat_labels                   # the row stays
    # [1.0.0.49] the Mercado tables became THREE BOXES (the user's
    # list — with Dívida Líquida riding now); EVERY box renders its
    # whole row set ("pay attention to actually make display all 3
    # boxes" — the pin the 48 attempt never owned)
    mercado = next(s for s in ov["sections"] if s["type"] == "kpi_boxes"
                   and s["title"] == "Métricas de Mercado")
    assert [b["label"] for b in mercado["boxes"]] == [
        "Valor da Empresa", "Múltiplos", "Renda"]
    mercado_labels = [r["label"] for b in mercado["boxes"]
                      for r in b["rows"]]
    assert "EV" in mercado_labels and "EV/EBITDA" in mercado_labels
    assert "Dívida Líquida" in mercado_labels   # the NEW metric rides
    dl_row = next(r for b in mercado["boxes"] for r in b["rows"]
                  if r["label"] == "Dívida Líquida")
    assert "Dívida Bruta − Caixa" in dl_row["tooltip"]  # with its tooltip
    # [1.0.0.50] openai's ask on the 49 reviews — the NEGATIVE
    # net-debt read (caixa acima da dívida) formats with its sign
    # (the calculation never clamps to zero — the BRL formatter owns
    # the signed "R$ -1,20 bi" shape): the same service, a NEGATIVE
    # divida_liquida through the same seam
    neg_payload = {k: v for k, v in _FAKE_RATIOS.items()
                   if k != "ticker"}
    neg_payload.update({
        "p_l": 5.01, "p_vpa": 0.50, "ev_ebitda": 1.26,
        "roe": 0.09, "roa": 0.05, "roic": 0.06,
        "net_margin": None, "gross_margin": None, "ebitda_margin": None,
        "debt_equity": None, "current_ratio": None,
        "dividend_yield": None,
        "market_cap": 2.0e9, "ev": 1.6e9, "divida_liquida": -0.4e9,
    })
    from webui.services.empresa.valuation import ValuationService
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(neg_payload))
    ov_neg = svc._build_overview("NETC4")
    mercado_neg = next(
        s for s in ov_neg["sections"] if s["type"] == "kpi_boxes"
        and s["title"] == "Métricas de Mercado")
    dl_neg = next(r for b in mercado_neg["boxes"] for r in b["rows"]
                  if r["label"] == "Dívida Líquida")
    assert dl_neg["value"].lstrip().startswith("R$ -"), dl_neg["value"]
    assert dl_neg["value"] != dl_row["value"], (
        "the negative read must differ from the positive one — a "
        "clamped-to-zero shape would answer the same string")
    # the Resultado (TTM) is TWO boxes; Balanço + Valores por Ação
    # are ONE box each, no split
    resultado = next(s for s in ov["sections"]
                     if s["type"] == "kpi_boxes"
                     and s["title"] == "Resultado (TTM)")
    assert [b["label"] for b in resultado["boxes"]] == [
        "Resultado", "Rentabilidade"]
    assert [r["label"] for r in resultado["boxes"][0]["rows"]] == [
        "Receita Líquida", "EBITDA", "Lucro Líquido"]
    assert [r["label"] for r in resultado["boxes"][1]["rows"]] == [
        "ROE", "ROA", "ROIC"]
    balanco = next(s for s in ov["sections"]
                   if s["type"] == "kpi_boxes"
                   and s["title"] == "Balanço Patrimonial")
    assert len(balanco["boxes"]) == 1
    assert [r["label"] for r in balanco["boxes"][0]["rows"]] == [
        "Patrimônio Líquido", "Dívida Bruta", "Caixa",
        "Total de Ações"]
    pershare = next(s for s in ov["sections"]
                    if s["type"] == "kpi_boxes"
                    and s["title"] == "Valores por Ação")
    assert len(pershare["boxes"]) == 1
    assert [r["label"] for r in pershare["boxes"][0]["rows"]] == [
        "LPA", "VPA", "DPA", "RPA"]

    mp = svc._build_multiples("PETR4")
    group_names = [g["name"] for g in mp["groups"]]
    assert group_names == ["Preço", "EBIT/EBITDA", "EV", "Menos Comuns"]

    am = svc._build_all_metrics("PETR4")
    keys = [m["key"] for g in am["groups"] for m in g["metrics"]
            if "key" in m]
    assert "ev_ebitda" in keys and "ev" in keys

    rf = svc._build_red_flags("PETR4")
    row_labels = [r[0] for r in rf["sections"][0]["rows"]]
    assert "EV/EBITDA" in row_labels
    assert "Dívida líquida / EBITDA" in row_labels


def test_the_cached_bank_payload_carries_the_fence(database_root,
                                                    monkeypatch):
    """The payload cache rides the gate: a bank's stored row is the
    FENCED payload (no EV/EBITDA card), and the hit serves it whole with
    the issuer_policy field — a pre-gate cached row can never answer
    again (the namespace bumps own that, pinned in the wiring test)."""
    _ZOO()
    from webui.services.empresa.valuation import ValuationService
    payload = dict(_FAKE_RATIOS)
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: "fp-gate-A"))
    svc = ValuationService()
    first = svc.overview("ITUB4")
    assert first["issuer_policy"]["class"] == "bank"
    assert "EV/EBITDA" not in [k["label"] for k in first["kpis"]]
    second = svc.overview("ITUB4")                # the cache HIT
    assert "cache_note" in second                 # ⚡ pré-calculado
    assert second["issuer_policy"]["class"] == "bank"
    assert "EV/EBITDA" not in [k["label"] for k in second["kpis"]]


def test_the_policy_wiring_contracts():
    """The house string-pins: valuation.py owns the gate (the policy
    import + the six bumped namespaces — a pre-gate cached row never
    answers again), issuer_policy.py owns the marked curated lane, and
    the honest fence vocabulary lives in ONE home."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]

    def _read(rel):
        return (root / rel).read_text(encoding="utf-8")

    val = _read("webui/services/empresa/valuation.py")
    assert "from webui.services.empresa.issuer_policy import" in val
    for ns in ("valuation_overview_v10", "valuation_multiples_v5",
               "valuation_intrinsic_v6", "valuation_fundamentals_v5",
               "valuation_all_v8", "valuation_red_flags_v5"):
        assert ns in val, ns
    pol = _read("webui/services/empresa/issuer_policy.py")
    # the curated lane is MARKED (the roadmap's last-resort contract)
    assert "curated:bank-roots:" in pol
    assert "FAIL-OPEN" in pol
    # the honest FNET empty + the never-runs promise
    assert "ainda não sincronizada no BraFin" in pol
    assert "fórmulas brasileiras" in pol or "DFP/ITR) nunca rodam" in pol


def test_the_valuation_heatmap_sits_in_four_groups():
    """[1.0.0.42] The user's ask — the Valuation overview's heatmap
    used to be an eleven-row stacked Métrica|Valor ladder; it is FOUR
    métrica+valor groups side by side now (Múltiplos ·
    Rentabilidade · Margens · Solvência e Renda), with MARGEM BRUTA
    joining the Margens group (the group's missing member)."""
    from skills.cvm.valuation.report.overview import (
        build_valuation_heatmap)
    r = build_valuation_heatmap({
        "p_l": 8.0, "p_vpa": 1.2, "ev_ebitda": 6.0,
        "roe": 0.22, "roa": 0.09, "roic": 0.13,
        "net_margin": 0.16, "gross_margin": 0.41,
        "ebitda_margin": 0.26,
        "debt_equity": 0.4, "current_ratio": 1.6,
        "dividend_yield": 0.06,
    })
    assert r and r["type"] == "heatmap"
    # four métrica+valor pairs across, three rows down
    assert len(r["columns"]) == 8
    assert r["columns"][0::2] == ["Múltiplos", "Rentabilidade",
                                  "Margens", "Solvência · Renda"]
    assert len(r["rows"]) == 3
    # every row: metric-flagged label cells on the EVEN columns,
    # heat cells on the odd ones
    for row in r["rows"]:
        assert len(row) == 8
        for i in (0, 2, 4, 6):
            assert row[i].get("metric") is True, row[i]
        for i in (1, 3, 5, 7):
            assert "bg" in row[i], row[i]
    # the user's exact grouping, row by row
    g = [[row[i]["text"] for i in (0, 2, 4, 6)]
         for row in r["rows"]]
    assert g[0] == ["P/L", "ROE", "Margem Líquida", "D/E"]
    assert g[1] == ["P/VPA", "ROA", "Margem Bruta",
                   "Liquidez Corrente"]
    assert g[2] == ["EV/EBITDA", "ROIC", "Margem EBITDA",
                    "Dividend Yield"]
    # Margem Bruta is really there, colored by its own thresholds
    row2 = r["rows"][1]
    assert row2[4]["text"] == "Margem Bruta"
    assert row2[5]["text"] == "41.0%"       # green band at 41%


def test_the_grouped_heatmap_fence_blanks_the_pair_not_the_row():
    """[1.0.0.42] The bank fence over the grouped heatmap: EV/EBITDA
    blanks ITS OWN pair in place — the row's other three groups (ROIC,
    Margem EBITDA, Dividend Yield on the same row) keep their
    cards."""
    from skills.cvm.valuation.report.overview import (
        build_valuation_heatmap)
    from webui.services.empresa.valuation import ValuationService
    hm = build_valuation_heatmap({
        "p_l": 8.0, "ev_ebitda": 6.0, "roic": 0.13,
        "ebitda_margin": 0.26, "dividend_yield": 0.06,
    })
    fenced = ValuationService._fence_sections(
        [hm], frozenset({"EV/EBITDA"}))
    rows = fenced[0]["rows"]
    assert len(rows) == 3
    # row 3: the EV/EBITDA PAIR (group 1, columns 0+1) blanked in
    # place — the sibling groups on the same row keep their cards
    assert rows[2][0]["text"] == "—" and rows[2][1]["text"] == "—"
    assert rows[2][2]["text"] == "ROIC"
    assert rows[2][4]["text"] == "Margem EBITDA"
    assert rows[2][6]["text"] == "Dividend Yield"


def test_the_dcf_tir_table_wears_the_heatmap_boxes():
    """[1.0.0.47] THE USER'S CLARIFICATION ("when i asked to make it
    look like what you did in Heatmap de Valuação i meant the BOXES
    that were added to that table on each of those sets of columns"):
    the Valor Intrínseco — DCF + TIR table is THREE BOXES now (the
    heatmap_boxes shape the four-group heatmap owns), each column-set
    its own bordered card — and the 46 verdict coloring rides the
    boxed shape flattened ({bg, color} on the value cell, never the
    old {heat} wrapper), the anchors keep their chips."""
    from webui.services.empresa.valuation import ValuationService
    svc = ValuationService()
    r = {
        "dcf_intrinsic_value": 50.0, "price": 25.0,
        "dcf_margin_of_safety": 0.50,          # ≥ 20% → green
        "irr": 0.18, "wacc": 0.10,             # beats WACC → green
        "earnings_yield": 0.09,                # ≥ 8% → green
        "graham_number": 42.0, "p_l": 11.0, "ev_ebitda": 6.0,
    }
    sec = svc._intrinsic_summary(r)
    assert sec and sec["type"] == "heatmap_boxes"
    assert [b["label"] for b in sec["boxes"]] == [
        "Intrínseco vs Preço", "Retorno", "Âncoras"]
    # the verdict cells: {text, bg, color} FLATTENED (the renderer's
    # own heatmap cell shape — no {heat} wrapper anywhere)
    ret = sec["boxes"][1]["rows"]
    mos = sec["boxes"][0]["rows"][2]
    assert mos[1]["text"] == "50,00%"
    assert (mos[1]["bg"] or "").startswith("rgba(34,197,94")
    assert (mos[1]["color"] or "") == "#16a34a"
    assert "heat" not in mos[1]
    # every box: the metric cell carries the label + tooltip
    for b in sec["boxes"]:
        for row in b["rows"]:
            assert row[0]["metric"] is True and row[0]["tooltip"]
    # the fence blanks the pair IN PLACE (the grouped heatmap's rule)
    fenced = ValuationService._fence_sections(
        [sec], frozenset({"EV/EBITDA"}))
    anchors = fenced[0]["boxes"][2]["rows"]
    assert anchors[2] == [{"text": "—", "metric": True}, "—"]
    assert anchors[0][0]["text"] == "Graham Number"   # siblings stay


# ══ [1.0.0.48] THE HEATMAP'S LATEST-AVAILABLE FALLBACK (the user's
# PGMN3 report — "STILL BLANK, no data, nothing, seems you deleted
# when you created the boxes") ══

def test_the_heatmap_falls_back_to_the_latest_available_period(
        tmp_path, monkeypatch):
    """[1.0.0.48] The Margens + Solvência · Renda cells read the TTM
    derivation; when the current-year ITR quarters are missing the 47
    cell read "—" over data the CLOSED years carried (the tooltip
    said what to sync — the user wants the DATA). The cell now fills
    with the most recent period the metric answers, the tooltip
    naming the period (the disclosed basis)."""
    from skills.cvm.valuation.report.overview import (
        build_valuation_heatmap)
    r = {
        "ticker": "PGMN3",
        # the TTM reads answer NOTHING for the margin/solvency family
        "p_l": 5.01, "p_vpa": 0.50, "ev_ebitda": 1.26,
        "roe": 0.09, "roa": 0.05, "roic": 0.06,
        "net_margin": None, "gross_margin": None, "ebitda_margin": None,
        "debt_equity": None, "current_ratio": None,
        "dividend_yield": None,
    }
    # the fallback: 2025's year-end answers for the margins, 2024's
    # for the solvency pair (the walk reads newest-first)
    import skills.cvm.valuation.report.overview as ov

    class _At:
        def __init__(self, by_date):
            self.by_date = by_date

        def __call__(self, tk, d):
            return self.by_date.get(d)
    import sys
    fake_at = {
        "net_margin": _At({"2025-12-31": 0.022}),
        "gross_margin": _At({"2025-12-31": 0.324}),
        "ebitda_margin": _At({"2025-12-31": 0.096}),
        "debt_equity": _At({"2025-12-31": 0.42}),
        "current_ratio": _At({"2024-12-31": 1.83}),
        "dy": _At({"2025-12-31": 0.071}),
    }
    import types

    def _mod(name, fn):
        m = types.ModuleType(name)
        m.__getattr__ = lambda k, fn=fn: fn
        return m
    # patch the import chain the fallback rides (the metric modules)
    class _NS:
        net_margin_at = fake_at["net_margin"]
        gross_margin_at = fake_at["gross_margin"]
        ebitda_margin_at = fake_at["ebitda_margin"]
        debt_equity_at = fake_at["debt_equity"]
        current_ratio_at = fake_at["current_ratio"]
        dy_at = fake_at["dy"]
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.net_margin.net_margin_at",
        fake_at["net_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.gross_margin.gross_margin_at",
        fake_at["gross_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.ebitda_margin.ebitda_margin_at",
        fake_at["ebitda_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.debt_equity.debt_equity_at",
        fake_at["debt_equity"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.current_ratio.current_ratio_at",
        fake_at["current_ratio"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.dpa.dy_at",
        fake_at["dy"], raising=False)

    heat = build_valuation_heatmap(r)
    assert heat and heat["type"] == "heatmap"
    cells = {}
    for row in heat["rows"]:
        for i in range(0, len(row), 2):
            cells[str(row[i]["text"])] = row[i + 1]
    # the Margens box FILLS (the user's blank boxes)
    assert cells["Margem Líquida"]["text"] == "2.2%", cells
    assert cells["Margem Bruta"]["text"] == "32.4%", cells
    assert cells["Margem EBITDA"]["text"] == "9.6%", cells
    # the solvency pair fills too — 2024's read names ITS period
    assert cells["D/E"]["text"] == "0.42", cells
    assert "31/12/2025" in cells["Margem Líquida"]["tooltip"], cells
    assert "31/12/2024" in cells["Liquidez Corrente"]["tooltip"], cells
    # the TTM-answerable groups keep their plain basis (no period
    # note on a today answer)
    assert "Último balanço" not in cells["P/L"]["tooltip"], cells

    # [1.0.0.50] THE CANDIDATE ORDER, pinned (z.ai's F-2 on the 49
    # reviews): the y−1 QUARTER-ENDS outrank the y−2 ANNUAL — a
    # DFP-less year with live ITR quarters answers the quarter, never
    # a year-old annual (the 49 list walked y-2-12-31 before the
    # y-1 quarters, contradicting the code's own comment). The
    # fixture: ONLY a y−1 Q3 and a y−2 annual answer — the Q3 wins.
    import datetime as _dt
    _y = _dt.date.today().year
    _at_q = _At({f"{_y - 1}-09-30": 0.111,
                 f"{_y - 2}-12-31": 0.222})
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.net_margin.net_margin_at",
        _at_q, raising=False)
    heat2 = build_valuation_heatmap(dict(r))
    cells2 = {}
    for row in heat2["rows"]:
        for i in range(0, len(row), 2):
            cells2[str(row[i]["text"])] = row[i + 1]
    assert cells2["Margem Líquida"]["text"] == "11.1%", cells2
    assert f"30/09/{_y - 1}" in cells2["Margem Líquida"]["tooltip"], (
        "the y-1 quarter-end must outrank the y-2 annual — the 49 "
        "order answered the year-old annual over a fresher quarter")


def test_the_service_injects_the_ticker_into_the_ratios_dict(
        database_root, monkeypatch):
    """[1.0.0.49] THE 48 DEAD-CODE SEAM, pinned at the SERVICE — the
    heatmap's latest-available fallback reads ``ratios_dict["ticker"]``
    to walk the *_at readers, but the ratios MODE carries the ticker on
    the OUTER payload only and _ratios() returns the inner dict: the 48
    fallback never ran in production (the cells stayed "—" exactly as
    the user's PGMN3 report said) while the 48 pin passed because its
    fixture carried the ticker by hand. The service now injects it, and
    THIS pin drives the seam the same way production does — a
    ticker-LESS ratios dict through _build_overview."""
    _ZOO()
    # the ratios dict the mode REALLY returns: no "ticker" key
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({
        "p_l": 5.01, "p_vpa": 0.50, "ev_ebitda": 1.26,
        "roe": 0.09, "roa": 0.05, "roic": 0.06,
        "net_margin": None, "gross_margin": None, "ebitda_margin": None,
        "debt_equity": None, "current_ratio": None,
        "dividend_yield": None,
        "market_cap": 2.0e9, "ev": 2.4e9, "divida_liquida": 0.4e9,
    })
    from webui.services.empresa.valuation import ValuationService
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: "fp-ticker-inject"))
    svc = ValuationService()

    class _At:
        def __init__(self, by_date):
            self.by_date = by_date

        def __call__(self, tk, d):
            return self.by_date.get(d)
    fake_at = {
        "net_margin": _At({"2025-12-31": 0.022}),
        "gross_margin": _At({"2025-12-31": 0.324}),
        "ebitda_margin": _At({"2025-12-31": 0.096}),
        "debt_equity": _At({"2025-12-31": 0.42}),
        "current_ratio": _At({"2025-12-31": 1.83}),
        "dy": _At({"2025-12-31": 0.071}),
    }
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.net_margin.net_margin_at",
        fake_at["net_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.gross_margin.gross_margin_at",
        fake_at["gross_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.ebitda_margin.ebitda_margin_at",
        fake_at["ebitda_margin"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.debt_equity.debt_equity_at",
        fake_at["debt_equity"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.current_ratio.current_ratio_at",
        fake_at["current_ratio"], raising=False)
    monkeypatch.setattr(
        "skills.cvm.calculations.metrics.dpa.dy_at",
        fake_at["dy"], raising=False)

    ov = svc._build_overview("PGMN3")
    heat = next(s for s in ov["sections"] if s["type"] == "heatmap_boxes")
    cells = {}
    for b in heat["boxes"]:
        for row in b["rows"]:
            label = row[0]["text"] if isinstance(row[0], dict) else row[0]
            cells[str(label)] = row[1]
    # THE USER'S OWN REPORT ANSWERED: the Margens box FILLS through the
    # service path now (the 48 shape left it "—" — the fallback never
    # saw a ticker to walk)
    assert cells["Margem Líquida"]["text"] == "2.2%", cells
    assert cells["Margem Bruta"]["text"] == "32.4%", cells
    assert cells["Margem EBITDA"]["text"] == "9.6%", cells
    assert "Último balanço com dados" in cells["Margem Líquida"]["tooltip"]
    # [1.0.0.49] THE BOX MAPPING ITSELF — the 45 converter's double-
    # multiplied index (row[2·gi] over a loop that already walks the
    # label columns two at a time) shipped three releases: the
    # "Rentabilidade" box carried the MARGENS cells mislabeled and the
    # "Margens" + "Solvência · Renda" boxes read past the row's end
    # and rendered EMPTY (the user's blank-boxes report, the whole
    # three-round arc). A FLAT cells dict can never catch it — every
    # box's rows land in the same map whichever box carries them —
    # so the pin owns the box → row-set contract directly.
    by_box = {
        b["label"]: [str(r[0]["text"] if isinstance(r[0], dict) else r[0])
                     for r in b["rows"]]
        for b in heat["boxes"]
    }
    assert set(by_box) == {"Múltiplos", "Rentabilidade", "Margens",
                           "Solvência · Renda"}, by_box
    assert by_box["Rentabilidade"] == ["ROE", "ROA", "ROIC"], by_box
    assert by_box["Margens"] == ["Margem Líquida", "Margem Bruta",
                                 "Margem EBITDA"], by_box
    assert by_box["Solvência · Renda"] == ["D/E", "Liquidez Corrente",
                                           "Dividend Yield"], by_box
    for label, rows in by_box.items():
        assert rows, f"the {label} box rendered EMPTY (the 45 bug)"
    # the contract knows the box types now (no more "unknown type
    # 'heatmap_boxes'" in the dispatch log)
    from webui.adapters.contract import validate_payload
    assert validate_payload(ov) == [], validate_payload(ov)


def test_the_heatmap_boxes_converter_carries_its_own_groups():
    """[1.0.0.49] THE DOUBLE-MULTIPLIED INDEX, pinned at the converter
    — the 45 `_heatmap_boxes` walked the label columns two at a time
    (gi = 0, 2, 4, 6) but read the cells at row[2·gi] (0, 4, 8, 12):
    the second box carried the THIRD group's cells and the last two
    boxes read past the row's end and rendered EMPTY — the user's
    blank Margens / Solvência · Renda, three reports running. The
    converter owns its group mapping now: every box carries ITS OWN
    column pair, a short row pads its group's box honestly, and a
    column-less heatmap answers None."""
    from webui.services.empresa.valuation import ValuationService
    svc = ValuationService()

    heat = {
        "type": "heatmap",
        "title": "t",
        "columns": ["Múltiplos", "Valor", "Rentabilidade", "Valor",
                    "Margens", "Valor", "Solvência · Renda", "Valor"],
        "rows": [
            [{"text": "P/L", "metric": True}, "a",
             {"text": "ROE", "metric": True}, "b",
             {"text": "Margem Líquida", "metric": True}, "c",
             {"text": "D/E", "metric": True}, "d"],
            [{"text": "P/VPA", "metric": True}, "e",
             {"text": "ROA", "metric": True}, "f",
             {"text": "Margem Bruta", "metric": True}, "g",
             {"text": "Liquidez", "metric": True}, "h"],
        ],
    }
    out = svc._heatmap_boxes(heat)
    assert out and out["type"] == "heatmap_boxes"
    labels = {b["label"]: [r[1] for r in b["rows"]] for b in out["boxes"]}
    # every box carries ITS OWN column pair (the 45 shape gave box
    # two the THIRD group's cells and boxes three/four nothing)
    assert labels["Múltiplos"] == ["a", "e"], labels
    assert labels["Rentabilidade"] == ["b", "f"], labels
    assert labels["Margens"] == ["c", "g"], labels
    assert labels["Solvência · Renda"] == ["d", "h"], labels
    # the title/description survive the conversion
    assert out["title"] == "t"
    # a short row (a future group shorter than the tallest) never
    # leaks another group's cell into its box
    heat2 = {**heat, "rows": [[{"text": "P/L", "metric": True}, "x"]]}
    out2 = svc._heatmap_boxes(heat2)
    labels2 = {b["label"]: [r[1] for r in b["rows"]]
               for b in out2["boxes"]}
    assert labels2["Múltiplos"] == ["x"]
    assert labels2["Margens"] == [], labels2
    assert labels2["Solvência · Renda"] == [], labels2
    # a column-less heatmap answers None honestly
    assert svc._heatmap_boxes({"rows": []}) is None
    # [1.0.0.50] A LABEL WITHOUT ITS VALUE IS PADDED, never dropped
    # (z.ai's F-5 on the 49 reviews): the 49 guard `len(row) <= gi+1`
    # skipped the whole pair, so a short row carrying the label but
    # missing the value LOST the label too — and the `else "—"` pad
    # below it was unreachable dead code. The label rides with the
    # honest "—" now.
    heat3 = {**heat, "rows": [
        # row one: full for Múltiplos, LABEL-ONLY for Margens (gi=4)
        [{"text": "P/L", "metric": True}, "x",
         {"text": "ROE", "metric": True}, "y",
         {"text": "Margem Líquida", "metric": True}],
        # row two: everything but the LAST group's value (gi=6)
        [{"text": "P/VPA", "metric": True}, "z",
         {"text": "ROA", "metric": True}, "w",
         {"text": "Margem Bruta", "metric": True}, "v",
         {"text": "Liquidez", "metric": True}],
    ]}
    out3 = svc._heatmap_boxes(heat3)

    def _cell(v):
        return v["text"] if isinstance(v, dict) else v
    labels3 = {b["label"]: [(_cell(r[0]), r[1]) for r in b["rows"]]
               for b in out3["boxes"]}
    assert labels3["Múltiplos"] == [("P/L", "x"), ("P/VPA", "z")]
    # the padded label and a real value COEXIST in the same box —
    # row one's label-only Margem Líquida pads, row two's Margem
    # Bruta carries its own value through
    assert labels3["Margens"] == [("Margem Líquida", "—"),
                                  ("Margem Bruta", "v")], labels3
    assert labels3["Solvência · Renda"] == [("Liquidez", "—")], labels3


def test_the_radar_explanation_and_the_side_by_side_pairs_51(
        database_root, monkeypatch):
    """[1.0.0.51] THE LAYOUT ROUND — the user's own list: a NEW table
    explaining the 6 radar points ("why each got good or bad grades")
    riding SIDE BY SIDE with the Radar de Valoração chart, plus the
    Métricas de Mercado | Resultado (TTM) pair and the Balanço
    Patrimonial | Valores por Ação pair (the renderer's own
    side-by-side mechanism, grouped per pair so each row carries
    exactly its two sections)."""
    _ZOO()
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({
        "p_l": 5.01, "revenue_growth_1y": 0.12,
        "divida_liquida": 0.4e9,
    })
    from webui.services.empresa.valuation import ValuationService
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: "fp-51"))
    svc = ValuationService()
    ov = svc._build_overview("PGMN3")

    # the radar chart carries its explanation ledger + the pair flag
    radar = next(s for s in ov["sections"]
                 if s.get("type") == "chart"
                 and "Radar de Valoração" in s.get("title", ""))
    assert radar.get("side_by_side_next") is True
    expl = radar.get("explanation") or []
    assert [e["axis"] for e in expl] == [
        "Valoração", "Rentabilidade", "Crescimento", "Liquidez",
        "Alavancagem", "Margem"], expl
    # the SAME normalization answers the table — P/L 5,0 is the full
    # score (nota cheia em P/L ≈ 5, the builder's own scale)
    val_e = expl[0]
    assert val_e["score"] == "100/100", val_e
    assert val_e["band"] == "Boa", val_e
    assert "P/L 5,0" in val_e["why"], val_e
    # a HIGH debt_equity (2,9) answers the Fraca band — the honest
    # "why" names the scale it rides
    lev_e = expl[4]
    assert lev_e["band"] == "Fraca", lev_e
    assert "D/E" in lev_e["metric"], lev_e

    # the explanation TABLE rides right after the radar (the pair)
    ridx = ov["sections"].index(radar)
    tbl = ov["sections"][ridx + 1]
    assert tbl["type"] == "table"
    assert tbl["columns"] == ["Eixo", "Nota", "Métrica-chave", "Por quê"]
    assert len(tbl["rows"]) == 6

    # the four boxes pair by their OWN groups (two rows of two — the
    # renderer breaks the side-by-side run on the group id)
    pairs = {s["title"]: (s.get("layout"), s.get("sbs_group"))
             for s in ov["sections"] if s["type"] == "kpi_boxes"}
    assert pairs["Métricas de Mercado"] == (
        "side-by-side", "mercado-resultado"), pairs
    assert pairs["Resultado (TTM)"] == (
        "side-by-side", "mercado-resultado"), pairs
    assert pairs["Balanço Patrimonial"] == (
        "side-by-side", "balanco-valores"), pairs
    assert pairs["Valores por Ação"] == (
        "side-by-side", "balanco-valores"), pairs

    from webui.adapters.contract import validate_payload
    assert validate_payload(ov) == [], validate_payload(ov)


def test_the_valuation_overview_is_flat_again_53(database_root,
                                                  monkeypatch):
    """[1.0.0.53] THE TABS ROUND, REVERTED — the user's own follow-up
    ("you created subtabs, i dont think thats necessary for that
    page, i just asked you to color code and aligh one table — with
    those changes still applied, revert to just 1 page"): the overview
    payload carries NO ``tabs`` key (the renderer walks the one flat
    page again), while the 52 STYLING the ask was actually about
    stays — the radar's explanation table beside the chart, the Nota
    column's heat cells, the Por quê left column. The contract walk
    retired the tabs shape with it (a flat payload is the whole
    contract again)."""
    _ZOO()
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({
        "p_l": 5.01, "revenue_growth_1y": 0.12,
        "divida_liquida": 0.4e9,
    })
    from webui.services.empresa.valuation import ValuationService
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: "fp-53"))
    svc = ValuationService()
    ov = svc._build_overview("PGMN3")

    # THE REVERT: no tabs key, no pills — one flat page
    assert "tabs" not in ov, ov.get("tabs")
    # the flat sections carry the whole page in reading order: the
    # heatmap boxes, the radar chart + its explanation table (the 51
    # pair, the styling the ask kept), and the four 51/49 boxes
    types = [s.get("type") for s in ov["sections"]]
    assert "heatmap_boxes" in types
    assert "chart" in types and "table" in types
    titles = [s.get("title") for s in ov["sections"]
              if isinstance(s, dict)]
    assert "Métricas de Mercado" in titles
    assert "Resultado (TTM)" in titles
    assert "Balanço Patrimonial" in titles
    assert "Valores por Ação" in titles
    # the radar's explanation table kept its STYLING (now the 54
    # read): the Nota heat cells speak the HEATMAP's own translucent
    # palette (rgba — never the 52 solid chip), and the Por quê left
    # column (the ask's own words)
    radar_tbl = next(s for s in ov["sections"]
                     if s.get("type") == "table" and
                     "Radar" in str(s.get("title") or ""))
    nota_i = [i for i, c in enumerate(radar_tbl["columns"])
              if "Nota" in str(c)][0]
    # the Nota cell rides the heat contract — the SOFT palette the
    # Heatmap de Valuação owns (rgba(…,0.2) bg + the saturated text)
    # [1.0.0.55] the Nota cell went PLAIN ("just display the score …
    # and tooltip with boa, fraca neutra"). [1.0.0.56] THE USER'S
    # OWN CORRECTION ("keep nota with heatmap color scheme, i didnt
    # say to remove it, i said just to display the score and add
    # tooltip"): score-only text + the faixa tooltip + the 54
    # translucent palette BACK — all three live together
    assert all(
        isinstance(r[nota_i], dict)
        and r[nota_i].get("text")
        and isinstance(r[nota_i].get("heat"), dict)
        and str(r[nota_i]["heat"].get("bg", "")).startswith("rgba(")
        and r[nota_i]["heat"].get("color")
        and "régua" in str(r[nota_i].get("tooltip") or "")
        and any(b in str(r[nota_i].get("tooltip") or "")
                for b in ("Boa", "Neutra", "Fraca"))
        for r in radar_tbl["rows"]), radar_tbl["rows"][:2]
    # [1.0.0.56] the band's own palette discipline: Boa → green ·
    # Neutra → amber · Fraca → red (the same trio the Heatmap de
    # Valuação's own cells answer)
    _BAND_COLORS = {"Boa": "#16a34a", "Neutra": "#d97706",
                    "Fraca": "#dc2626"}
    for r in radar_tbl["rows"]:
        cell = r[nota_i]
        for band, color in _BAND_COLORS.items():
            if str(cell.get("tooltip", "")).startswith(band):
                assert cell["heat"]["color"] == color, cell
    # [1.0.0.56] THE EIXO TOOLTIP IS GONE (the user: "no need of
    # tooltip for column eixo")
    eixo_i = [i for i, c in enumerate(radar_tbl["columns"])
              if "Eixo" in str(c)][0]
    assert all(not (isinstance(r[eixo_i], dict)
                    and r[eixo_i].get("tooltip"))
                for r in radar_tbl["rows"]), radar_tbl["rows"][:2]
    # [1.0.0.54] the métrica-chave cell is a NAME/VALUE pair — the
    # name LEFT, the value RIGHT, the value in the metric's own heat
    met_i = [i for i, c in enumerate(radar_tbl["columns"])
             if "Métrica" in str(c)][0]
    kv_rows = [r[met_i] for r in radar_tbl["rows"]
               if isinstance(r[met_i], dict) and r[met_i].get("kv")]
    assert kv_rows, "the kv cells never landed — the 54 pair is gone"
    _kv = kv_rows[0]["kv"]
    assert _kv["label"] and _kv["value"], _kv
    assert isinstance(_kv.get("heat"), dict), _kv  # the metric's own
    assert kv_rows[0].get("left") is True, kv_rows[0]
    # the contract walk accepts the flat payload (the tabs shape is
    # retired — a payload that still carries it must name itself)
    import webui.adapters.contract as _c
    assert _c.validate_payload(ov) == [], _c.validate_payload(ov)


def test_negative_equity_reads_zero_never_above_100_52(database_root):
    """[1.0.0.52] claude's P1 on 51 (RAN: a D/E of −4.0 answered
    233/100 and the radar drew the axis past its ceiling with the band
    reading "Boa" while the table beside it said more debt means a
    lower score): NEGATIVE EQUITY — debt above the entire book — is
    the worst read on the leverage axis. Score 0, band Fraca, the why
    names the patrimônio negativo, and every other axis stays clamped
    0-100 (one clamped, sign-aware normalizer shared by the chart and
    its table)."""
    _ZOO()
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({"debt_equity": -4.0, "p_l": 5.01,
                    "revenue_growth_1y": 0.12})
    from skills.cvm.valuation.report.overview import build_valuation_radar
    radar = build_valuation_radar(payload)
    expl = {e["axis"]: e for e in radar["explanation"]}
    lev = expl["Alavancagem"]
    assert lev["score"] == "0/100", lev
    assert lev["band"] == "Fraca", lev
    assert "NEGATIVO" in lev["why"], lev
    # [1.0.0.55] the métrica-chave chip over a NEGATIVE D/E paints
    # NOTHING — the leverage ladder's "Baixa" band over a negative
    # patrimônio would read exactly backwards ("low debt" over the
    # worst leverage read); the why-text owns that story
    assert lev.get("metric_heat") is None, lev
    # the chart's own data array carries the same 0 (one normalizer,
    # one truth — the chart and the table can never disagree)
    scores = radar["chart_data"]["data"]["datasets"][0]["data"]
    assert scores[4] == 0, scores
    assert all(s is None or (0 <= s <= 100) for s in scores), scores


def test_a_raising_ladder_paints_the_cell_plain_56(database_root, monkeypatch):
    """[1.0.0.56] deepseek's P3-5 on the 55 reviews — _scheme_chip
    swallows a raising ladder silently (the chip answers None, the
    cell paints plain). The swallow is the DESIGNED degrade — a bad
    chip never breaks the page — and this pin owns the contract on
    the record: a raising ladder answers None, the build never
    raises, and every other axis keeps its chip.
    [1.0.0.57] z.ai's P1 — this was the only _ZOO() caller in the
    file WITHOUT the database_root fixture, so its synthetic catalog
    went to the PRODUCTION root: a fresh clone then went 3-RED (the
    completeness pins read a table-less partial file as a real sync)
    and a real-catalog box grew 8 zoo rows per run. The fixture
    joins; the tripwire (see tests/conftest.py) now watches the b3
    catalogs too."""
    _ZOO()
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({"p_l": 5.01})

    def _boom(v):
        raise RuntimeError("ladder import bug")

    # the ladders are imported INSIDE build_valuation_radar on every
    # call — patching the module attr is the seam the local import
    # re-reads
    monkeypatch.setattr(
        "skills._colors.multiples.pl_psr_range_color", _boom)
    from skills.cvm.valuation.report.overview import build_valuation_radar
    radar = build_valuation_radar(payload)
    expl = {e["axis"]: e for e in radar["explanation"]}
    # the P/L chip answers None (the raising ladder), the row itself
    # never raises — the page survives a bad chip
    assert expl["Valoração"].get("metric_heat") is None, expl["Valoração"]
    assert expl["Valoração"]["score"], expl["Valoração"]
    # every OTHER axis keeps its own chip (the swallow is per-ladder,
    # never a page-wide degrade)
    assert isinstance(expl["Rentabilidade"].get("metric_heat"), dict), (
        expl["Rentabilidade"])


def test_the_radar_table_wears_the_heatmap_palette_and_kv_cells_54(
        database_root, monkeypatch):
    """[1.0.0.52 → 1.0.0.54] the user's styling round, the 54 read —
    "table colors are too bright in column nota — make the color
    scheme like the heatmap, no need to actually set as heatmap with
    explanation to explanation, just the color scheme; Métrica-chave
    column, make the indicator name align left and data align right
    like P/L 3,5 / ROE 9,9% / Receita 1A 11,1% — also apply
    respective color scheme to the data VALUE if applied, like p/l,
    roe, etc": the Nota cells drop the 52 SOLID chip fills and wear
    the heatmap's own TRANSLUCENT palette (rgba(…,0.2) bg + the
    saturated text — the exact scheme the Heatmap de Valuação own
    cells answer), the métrica-chave cell is a NAME/VALUE pair (the
    kv contract — name left, value right, the value in the metric's
    own heat with the heatmap's OWN thresholds), and the pair's two
    boxes stretch to the same height (the box-size ask)."""
    _ZOO()
    payload = {k: v for k, v in _FAKE_RATIOS.items() if k != "ticker"}
    payload.update({"p_l": 5.01, "debt_equity": 2.9,
                    "revenue_growth_1y": 0.12})
    from webui.services.empresa.valuation import ValuationService
    monkeypatch.setattr(ValuationService, "_ratios",
                        lambda self, tk: dict(payload))
    monkeypatch.setattr(ValuationService, "_fingerprint",
                        staticmethod(lambda tk: "fp-55"))
    ov = ValuationService()._build_overview("PGMN3")
    tbl = next(s for s in ov["sections"]
               if s.get("type") == "table"
               and "por que cada nota" in s.get("title", ""))
    # [1.0.0.55] the Nota cells went plain; [1.0.0.56] THE USER'S
    # OWN CORRECTION ("keep nota with heatmap color scheme, i didnt
    # say to remove it, i said just to display the score and add
    # tooltip"): the 54 translucent palette is BACK beside the
    # score-only text + the faixa tooltip, and the Eixo tooltip is
    # GONE ("no need of tooltip for column eixo")
    for row in tbl["rows"]:
        nota = row[1]
        assert isinstance(nota, dict), row
        assert isinstance(nota.get("heat"), dict), nota
        assert str(nota["heat"].get("bg", "")).startswith("rgba("), nota
        assert "/" in nota.get("text", ""), nota   # "42/100"
        tip = str(nota.get("tooltip") or "")
        assert any(b in tip for b in ("Boa", "Neutra", "Fraca")), nota
        assert "régua" in tip, nota
        eixo = row[0]
        assert not (isinstance(eixo, dict) and eixo.get("tooltip")), row
        # the band colors the palette the heatmap's own cells answer
        for band, color in (("Boa", "#16a34a"), ("Neutra", "#d97706"),
                            ("Fraca", "#dc2626")):
            if tip.startswith(band):
                assert nota["heat"]["color"] == color, nota
    # the Por quê cells carry the left flag (the header follows)
    for row in tbl["rows"]:
        why = row[3]
        assert isinstance(why, dict) and why.get("left") is True, why
    # [1.0.0.55] THE KV CELLS — the metric's OWN Google-Sheets ladder
    # ("Métrica-chave column, instead of heatmap here, apply
    # individual color schemes for the metrics if applied, like p/l,
    # roe, etc"), each chip carrying its ladder's own range tooltip
    kv_by_label = {}
    for row in tbl["rows"]:
        cell = row[2]
        if isinstance(cell, dict) and cell.get("kv"):
            kv_by_label[cell["kv"]["label"]] = cell["kv"]
            assert cell.get("left") is True, cell
    assert kv_by_label.get("P/L", {}).get("value") == "5,0", kv_by_label
    # p_l 5.01 → the multiples hill's 5-10 blue band ("Faixa de
    # valor") — the SAME chip the Comparação grid wears
    assert kv_by_label["P/L"]["heat"]["bg"] == "#B6CFF7", kv_by_label["P/L"]
    assert "Faixa de valor" in kv_by_label["P/L"].get("range", ""), (
        kv_by_label["P/L"])
    # roe 0.21 → the profitability blues' 0,20-0,30 band ("Bom")
    assert kv_by_label["ROE"]["heat"]["bg"] == "#A4C2F4", kv_by_label["ROE"]
    # current_ratio 1.1 → the liquidity ladder's "Atenção" band
    assert kv_by_label["Liq. corrente"]["heat"]["bg"] == "#FCEFC7", (
        kv_by_label["Liq. corrente"])
    # debt_equity 2.9 → the leverage ladder's "Excessiva" band
    assert kv_by_label["D/E"]["heat"]["bg"] == "#F2C7C9", kv_by_label["D/E"]
    assert "Excessiva" in kv_by_label["D/E"].get("range", ""), (
        kv_by_label["D/E"])
    # net_margin 0.25 → the margins ladder's "Forte" band
    assert kv_by_label["Marg. líq."]["heat"]["bg"] == "#BFD4F2", (
        kv_by_label["Marg. líq."])
    # revenue growth owns NO ladder ("if applied") — plain value
    assert kv_by_label["Receita 1A"].get("heat") is None, kv_by_label
    # the box ask — the pair's table side owns the card surface, and
    # the 54 stretch: the two boxes end together
    import pathlib as _pl
    css = (_pl.Path(__file__).resolve().parents[2]
           / "webui" / "static" / "css" / "app.css").read_text(
               encoding="utf-8")
    assert ".val-pair-grid.val-sbs-chart-pair .val-section {" in css
    assert "align-items: stretch" in css
    assert ".val-kv-cell" in css and ".val-kv-val" in css


def test_the_headline_dcf_and_the_base_scenario_are_one_number_53(
        monkeypatch):
    """[1.0.0.53] roadmap #4, the user's own pick — ONE MODEL, NOT
    TWO: the headline DCF card (``dcf_intrinsic_value_at`` — the
    registry metric the summary card, the financials indicadores and
    the valuation dashboard all read) and the sensitivity table's
    Base scenario used to be two different numbers (the card rode the
    raw TTM-FCF 2-stage DCF with its own 8% growth cap; the table's
    Base rode the 5Y-median normalized model with the [-10%, +30%]
    band) — the two could legitimately disagree on the same card,
    quietly undermining every number beside them. The headline now
    rides the SAME call as the Base scenario: one number, whatever
    engines answer. The TTM fallback is LABELED (a company with
    < 5Y of history)."""
    import skills.cvm.calculations.metrics.dcf_intrinsic_value as dcfmod
    import skills.cvm.valuation.report.intrinsic as rep

    D = "2026-12-30"
    # deterministic engines: 5Y of FCO/FCI periods (the normalized
    # base can compute), WACC, shares, price, growth
    periods_fco = [{"date": f"202{y}-06-30", "ttm_fco": 1.0e9}
                   for y in (1, 2, 3, 4, 5, 6)]
    periods_fci = [{"date": f"202{y}-06-30", "ttm_fci": -0.2e9}
                   for y in (1, 2, 3, 4, 5, 6)]

    def _patch(modname, fname, fn):
        import importlib
        monkeypatch.setattr(importlib.import_module(modname), fname, fn)

    _patch("skills.cvm.calculations.engines.dfc.operating_cf",
           "operating_cf_periods", lambda c: periods_fco)
    _patch("skills.cvm.calculations.engines.dfc.investing_cf",
           "investing_cf_periods", lambda c: periods_fci)
    # the TTM peak (2.0e9) sits ABOVE the 5Y median periods
    # (1.0e9) — the fallback is a genuinely different base
    _patch("skills.cvm.calculations.engines.dfc.operating_cf",
           "operating_cf_at", lambda c, d: 2.0e9)
    _patch("skills.cvm.calculations.engines.dfc.investing_cf",
           "investing_cf_at", lambda c, d: -0.2e9)
    _patch("skills.cvm.calculations.engines.shares", "shares_at",
           lambda c, d: 100.0e6)
    _patch("skills.cvm.calculations.engines.price", "price_at",
           lambda c, d: 20.0)
    _patch("skills.cvm.calculations.metrics.wacc", "wacc_at",
           lambda c, d: 0.12)
    _patch("skills.cvm.calculations.metrics.revenue_growth",
           "revenue_growth_1y_at", lambda c, d: 0.06)
    # the metric binds its engines at MODULE import — the headline's
    # own binding needs the same deterministic fake
    monkeypatch.setattr(dcfmod, "revenue_growth_1y_at",
                        lambda c, d: 0.06)

    headline = dcfmod.dcf_intrinsic_value_at("PGMN3", D)
    assert headline is not None and headline > 0, headline

    # the sensitivity table's Base row — the SAME number
    secs = rep.build_dcf_sensitivity_section("PGMN3", D)
    table = next(s for s in secs if s.get("type") == "table")
    base_row = next(r for r in table["rows"]
                    if r[0].get("text") == "Base")
    base_val = float(base_row[3].replace("R$ ", "").replace(",", "."))
    # the table cell carries the DISPLAY rounding (2 decimals) — the
    # one-number contract holds within it
    assert base_val == pytest.approx(headline, abs=0.01), (
        "the headline DCF card and the sensitivity Base scenario must "
        "be ONE number (the 5Y-median model canonical)", headline,
        base_val)
    # the base is LABELED — the canonical 5Y median names itself on
    # both surfaces
    assert "5Y mediana" in base_row[0]["tooltip"], base_row[0]
    assert "um só modelo" in base_row[0]["tooltip"], base_row[0]

    # THE LABELED FALLBACK: < 5Y of history — the TTM twin rides and
    # BOTH surfaces name it (never a quiet model switch)
    monkeypatch.setattr(
        dcfmod, "normalized_fcf_per_share_at",
        lambda c, d: None)
    monkeypatch.setattr(rep, "_normalized_fcf_per_share",
                        lambda c, d: None)
    headline_ttm = dcfmod.dcf_intrinsic_value_at("PGMN3", D)
    assert headline_ttm is not None and headline_ttm > 0
    assert headline_ttm != pytest.approx(headline), (
        "the TTM fallback is a genuinely different base — the label "
        "must name it")
    secs_ttm = rep.build_dcf_sensitivity_section("PGMN3", D)
    table_ttm = next(s for s in secs_ttm if s.get("type") == "table")
    base_ttm = next(r for r in table_ttm["rows"]
                    if r[0].get("text") == "Base")
    assert float(base_ttm[3].replace("R$ ", "")
                 .replace(",", ".")) == pytest.approx(headline_ttm,
                                                      abs=0.01)
    assert "TTM (fallback" in base_ttm[0]["tooltip"], base_ttm[0]

    # [1.0.0.54] THE BLOCKER, NOT THE FALSE LABEL (claude 1 + claude 2
    # + z.ai on the 53 reviews — three reviewers, one finding): the 53
    # tag read "histórico < 5 anos" whatever the real refusal was. A
    # company with 5 years of history but only TWO positive-FCF
    # periods (the cyclical loss-maker) must name the POSITIVE-period
    # blocker, never the history one — the model answers its reason
    # now (normalized_fcf_blocker_at).
    _loss_maker_fco = [
        {"date": f"202{y}-06-30", "ttm_fco": (0.5e9 if y % 2 else -0.4e9)}
        for y in (2, 3, 4, 5, 6)]
    _patch("skills.cvm.calculations.engines.dfc.operating_cf",
           "operating_cf_periods", lambda c: _loss_maker_fco)
    blocker = dcfmod.normalized_fcf_blocker_at("PGMN3", D)
    # [1.0.0.55] openai's P2 on the 54 reviews — the blocker names
    # the REAL unit (TTM observations, never "períodos anuais": the
    # dates are the TTM reads each ITR/DFP filing date carries)
    assert blocker == ("menos de 3 leituras TTM com FCF positivo "
                       "em 5 anos"), (blocker)
    assert dcfmod.normalized_fcf_per_share_at("PGMN3", D) is None
    # the <3-periods window answers its own blocker too
    _patch("skills.cvm.calculations.engines.dfc.operating_cf",
           "operating_cf_periods",
           lambda c: _loss_maker_fco[:2])
    assert dcfmod.normalized_fcf_blocker_at(
        "PGMN3", D) == "menos de 3 leituras TTM na janela de 5 anos"

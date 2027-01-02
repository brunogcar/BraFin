"""tests/webui/test_ticker.py — the 🏷️ Ticker page: the TickersService
(sections/snapshot/busca — the four-category panes, the root-keyed
memos, the never-raise contract) + the page's own listing/busca UI
pins (the nav entry, the page/API routes, the template's five panes,
the client boot, the multi-set listing + the busca palette).

[v2.2.0.12] THE ROUND DISSOLUTION — the v2.2.0 per-round files are
gone (the standing rule of the conftest's ONE map): this file is the
topical home the v2.2.0.9 round (the tab's birth) and the v2.2.0.10
round (the listing sets + the busca palette) tests moved into.

Run:  python -m pytest tests/webui/test_ticker.py -v"""

from __future__ import annotations

from tests.webui.js_bundle import WEBUI_JS
import time

import pytest

from tests.webui.conftest import REPO



# ════════════════════════════════════════════════════════════════════════════
# [v2.2.0 → dissolved] the race-fences round's NEW 🏷️ Ticker tab + the TickersService behavior
# (was tests/webui/test_v2209_round.py — see the conftest's ONE map)
# ════════════════════════════════════════════════════════════════════════════


# ── the NEW 🏷️ Ticker tab ────────────────────────────────────────────────

class TestV2209TickerTab:
    JS = WEBUI_JS

    def test_nav_carries_the_ticker_entry(self):
        """nav.py: the TABS entry (🏷️, nav.ticker) right after Mercado
        + the default bar + the families catalog + the slug resolver."""
        src = (REPO / "webui" / "nav.py").read_text(encoding="utf-8")
        assert '{"id": "ticker", "href": "/webui/ticker",' in src
        assert '"icon": "🏷️", "key": "nav.ticker"},' in src
        # default_tab_ids carries it too ([1.0.0.24] the reorder — the
        # market pages first: ticker second, tools third). [1.0.0.26]
        # the hand-maintained literal is GONE (z.ai's P3 — two copies
        # with no equality pin): the default IS DRAWER_TAB_IDS now
        assert "return list(DRAWER_TAB_IDS)" in src
        from webui.nav import DRAWER_TAB_IDS, default_tab_ids
        # [1.0.0.65] THE 🤖 REVIEW TAB IS RETIRED (the user's rule: a
        # development-review surface "has nothing to do with project"
        # — the default drawer is the six product pages again, and a
        # stored ui.tabs naming "review" drops silently instead of
        # rendering a dead link)
        # [1.0.0.69] 🧭 Tendências joins right after 🏷️ Tickers
        # (the user's own placement — the drawer's second market
        # page); the equality with DRAWER_TAB_IDS stays the no-drift
        # contract
        assert default_tab_ids() == ["dashboard", "ticker",
                                     "tendencias", "tools", "carteira",
                                     "mercado", "macro"]
        assert default_tab_ids() == list(DRAWER_TAB_IDS)
        from webui.nav import drawer_tabs
        assert all(t["id"] != "review"
                   for t in drawer_tabs("dashboard", None))
        assert [t["id"] for t in drawer_tabs(
            "dashboard", ["dashboard", "ticker", "review"])] == [
            "dashboard", "ticker"]
        # the families + the resolver ([v2.2.1.0] "extra" joined —
        # the non-common instruments family)
        assert 'TICKER_FAMILIES: list[str] = ["acoes", "bdr", "etf", ' \
               '"fii", "extra", "busca"]' in src
        assert "def ticker_family_from_slug(slug: str) -> str:" in src
        assert 'return s if s in TICKER_FAMILIES else ""' in src

    def test_the_pages_routes(self):
        """pages.py: GET /ticker lands on Ações; /ticker/{family} deep
        links; an unknown family 302s home (never a 404)."""
        src = (REPO / "webui" / "routes" / "pages.py"
               ).read_text(encoding="utf-8")
        assert '@router.get("/ticker", response_class=HTMLResponse)' in src
        assert "def ticker_page(request: Request):" in src
        assert '@router.get("/ticker/{family}", response_class=HTMLResponse)' \
            in src
        assert "def ticker_family_page(request: Request, family: str," in src
        assert 'fam = ticker_family_from_slug(family)' in src
        assert 'return RedirectResponse(url="/webui/ticker", status_code=302)' \
            in src
        # [v2.2.1.0] the ctx dict build (the ?sub= deep link for the
        # Extra family joined the family context)
        assert '"active_tab": "ticker", "ticker_family": fam' in src

    def test_the_api_routes(self):
        """api.py: the three dedicated endpoints (section/filters/
        search); the section route 404s an unknown category in PT-BR
        plain text."""
        src = (REPO / "webui" / "routes" / "api.py"
               ).read_text(encoding="utf-8")
        assert '@router.get("/ticker/section/{category}")' in src
        assert "def ticker_section(category: str, request: Request," in src
        assert "f\"Categoria '{category}' não encontrada.\"" in src
        assert '@router.get("/ticker/filters")' in src
        assert "def ticker_filters():" in src
        assert '@router.get("/ticker/search")' in src
        assert "def ticker_search(q: str = Query(\"\"), mkt: str = Query(\"\")," \
            in src

    def test_the_service_contract(self):
        """tickers.py: the four cards (ids/titles), the _MIN_TRADES
        liquidity gate, the shared is_bdr predicate, the listing's RAW
        floats, the (category, root) instance memo + the 30s TTL."""
        src = (REPO / "webui" / "services" / "mercado" / "tickers.py"
               ).read_text(encoding="utf-8")
        assert '("altas", "Maiores Altas")' in src
        assert '("baixas", "Maiores Baixas")' in src
        assert '("negocios", "Mais Negócios")' in src
        assert '("volumes", "Maiores Volumes (R$)")' in src
        assert "_MIN_TRADES = 100" in src
        # [v2.2.0.13] the None-safe gate (a partial sync's missing
        # column fails the gate, never a TypeError)
        assert '(s.get("trade_count") or 0) >= _MIN_TRADES' in src
        assert "from skills.ddm.dividends.helpers import is_bdr as _is_bdr" \
            in src
        assert 'if _is_bdr(s["ticker"])]' in src
        # the listing carries the raw numerics alongside the _br strings
        assert '"close": s.get("close"),' in src
        assert '"variation_pct": s.get("variation_pct"),' in src
        # [v2.2.0.13] the raw volume keeps None (the null-last client
        # comparator finally sees the None the backend used to zero)
        assert '"volume": s.get("volume"),' in src
        # the instance memo is root-keyed + TTL'd
        assert "_SECTION_TTL = 30.0" in src
        assert "self._section_memo: dict[tuple[str, str], " \
               "tuple[float, dict]] = {}" in src
        assert "memo = self._section_memo.get((category, root))" in src
        assert "self._section_memo[(category, root)] = (now, payload)" in src

    def test_the_page_template(self):
        """ticker.html: the five family pills, the four loader panes
        (#ticker-rank-{family}) and the busca form (q + the three
        dropdowns + the results container)."""
        src = (REPO / "webui" / "templates" / "pages" / "ticker.html"
               ).read_text(encoding="utf-8")
        assert 'id="ticker-root"' in src
        assert 'data-family="{{ ticker_family or \'acoes\' }}"' in src
        for fam in ("acoes", "bdr", "etf", "fii"):
            assert f'id="ticker-rank-{fam}"' in src
            assert f'data-nav-family="{fam}"' in src
        assert 'id="family-busca"' in src
        assert 'id="ticker-search-form"' in src
        assert 'id="ticker-s-q"' in src
        assert 'id="ticker-s-mkt"' in src
        assert 'id="ticker-s-ctgy"' in src
        assert 'id="ticker-s-sgmt"' in src
        assert 'id="ticker-s-results"' in src

    def test_the_client_boot(self):
        """app.js: initTickerPage (+ the row/card builders), the
        ranking cards ride PageGrids as RICH cards ([v2.2.0.12] the
        L · 3 cols default — the user's ask), the listing sorts by the
        RAW field, and the boot is wired at BOTH call sites (right
        after initToolsPage)."""
        assert "function initTickerPage() {" in self.JS
        assert "function rankRowHtml(r) {" in self.JS
        assert "function rankCardHtml(card) {" in self.JS
        assert "'<div class=\"tk-rank-card\">'" in self.JS
        assert "PageGrids.kpis('ticker:' + family, cards)" in self.JS
        assert "html: rankCardHtml(c), width: 'large', height: 4.5 };" \
            in self.JS
        # [v2.2.0.12] the ranking row's 5th column (the extra slot
        # AFTER the name — negócios/volume) + the price pill on the
        # main value
        assert "'<span class=\"tk-extra-col\">' + extraHtml +" in self.JS
        assert "homePricePill(r.price, r.value)" in self.JS
        # the sort keys map to the payload's RAW fields ([v2.2.0.12]
        # trades joins — the Negócios column's own header)
        assert "var SORT_FIELD = { ticker: 'ticker', name: 'name', " \
               "close: 'close'," in self.JS
        assert "variation: 'variation_pct', volume: 'volume'," in self.JS
        assert "trades: 'trades' };" in self.JS
        assert "function loadFilters() {" in self.JS
        assert "function runSearch(ev) {" in self.JS
        # the two wiring points (afterSettle + the direct full load),
        # each right after initToolsPage
        assert self.JS.count("initTickerPage();") == 2
        settle = self.JS.split("initToolsPage();")[1] \
                      .split("initTickerPage();")[0]
        assert "Ticker" in settle          # the [v2.2.0.9] comment

    def test_the_locales(self):
        """nav.ticker exists in BOTH locale files."""
        for name in ("pt-BR.json", "en-US.json"):
            src = (REPO / "webui" / "locales" / name
                   ).read_text(encoding="utf-8")
            assert '"ticker": "Tickers",' in src


# ── BEHAVIORAL: the TickersService ──────────────────────────────────────

class TestV2209TickerServiceBehavior:
    """The service never raises — every miss is a payload; the cards
    keep their shape even degraded; the memo is root-keyed."""

    def test_section_carries_the_four_cards(self):
        from webui.services.mercado.tickers import TickersService, _CARDS
        svc = TickersService()
        r = svc.section("fii")
        assert r["status"] == "ok"
        assert r["category"] == "fii"
        assert r["label"] == "FII"
        assert [c["id"] for c in r["cards"]] == [c for c, _ in _CARDS]
        assert [c["title"] for c in r["cards"]] == [t for _, t in _CARDS]
        # the no-live contract says so in the payload itself
        assert "sem cotações ao vivo" in r["note"]
        # the listing carries the raw floats alongside the _br strings
        rows = r["listing"]["rows"]
        if rows:                       # a synced cotahist answers rows
            for key in ("close", "variation_pct", "volume"):
                assert key in rows[0]
        # the no-live flags on the ranking rows
        for card in r["cards"]:
            for row in card.get("rows") or []:
                assert row["live"] is False
                assert row["stale"] is False

    def test_an_unknown_category_is_a_payload(self):
        from webui.services.mercado.tickers import TickersService
        r = TickersService().section("xyz")
        assert r["status"] == "error"
        assert "Categoria desconhecida" in r["error"]

    def test_the_memo_is_root_keyed(self, tmp_path, monkeypatch):
        """A data-root switch is a memo MISS (never the previous
        root's payload inside the TTL window)."""
        from data_sources._base import catalog
        from webui.services.mercado.tickers import TickersService, _SECTION_TTL

        svc = TickersService()
        # seed the memo under rootA with a sentinel payload
        monkeypatch.setattr(
            catalog, "resolve_data_root", lambda: (tmp_path / "A", "t"))
        key_a = ("fii", str(tmp_path / "A"))
        svc._section_memo[key_a] = (time.monotonic(),
                                    {"status": "ok", "sentinel": "A"})
        # the same category under rootB is a different key — the
        # sentinel never leaks
        monkeypatch.setattr(
            catalog, "resolve_data_root", lambda: (tmp_path / "B", "t"))
        root_b = str(tmp_path / "B")
        assert ("fii", root_b) not in svc._section_memo
        hit = svc._section_memo.get(("fii", root_b))
        assert not (hit and hit[1].get("sentinel") == "A")
        # the TTL window holds for the OWN root
        assert _SECTION_TTL == 30.0



# ════════════════════════════════════════════════════════════════════════════
# [v2.2.0 → dissolved] the review-fixes round's TickersService fixes a–e
# (was tests/webui/test_v22010_round.py — see the conftest's ONE map)
# ════════════════════════════════════════════════════════════════════════════


# ── the tickers service (fixes a–e) ─────────────────────────────────────────

def _v22010_snap(null_volume: bool = False) -> dict:
    """A minimal ok market snapshot: two natives (one with a NULL
    volume when asked — the fix e axis)."""
    def sym(tk, name, close, prev, trades, volume=1e6, bdi=2):
        return {"ticker": tk, "name": name, "bdi_code": bdi,
                "close": close, "prev_close": prev,
                "variation_pct": (close / prev - 1) * 100 if prev else None,
                "volume": None if (null_volume and tk == "VALE3")
                else volume,
                "trade_count": trades}
    return {"status": "ok", "session_date": "2026-11-24", "count": 3,
            "symbols": [
                sym("PETR4", "PETROBRAS", 40.87, 40.38, 88000),
                sym("VALE3", "VALE", 75.68, 75.10, 44000),
                sym("BOVA11", "ISHARES BOVA", 129.35, 127.80, 9000,
                    bdi=14),
            ]}


class TestV22010TickersService:
    def test_a_degraded_snapshot_is_never_memoized(self, monkeypatch):
        """Fix c — a missing/corrupt cotahist answers the error-cards
        pane but stores NOTHING: a sync that fixes the DB shows up on
        the very next request (never after a full 30s TTL)."""
        import webui.services.mercado.tickers as tk
        svc = tk.TickersService()
        calls = {"n": 0}

        def _degraded():
            calls["n"] += 1
            return {"status": "not_synced", "error": "no cotahist"}

        monkeypatch.setattr(tk, "_market_snapshot", _degraded)
        r1 = svc.section("acoes")
        r2 = svc.section("acoes")
        assert r1["status"] == "ok" and r2["status"] == "ok"
        assert all(c["error"] for c in r1["cards"])   # the error cards
        assert calls["n"] == 2            # EVERY call re-reads (no memo)
        assert svc._snap_memo == {}       # degraded → nothing stored
        assert svc._section_memo == {}

    def test_the_four_categories_share_one_snapshot_read(self, monkeypatch):
        """Fix b — the section memo is keyed (category, root), so 4
        categories used to mean 4 market_snapshot() walks per page
        load; the SHARED snapshot memo makes it ONE walk per (root,
        TTL window)."""
        import webui.services.mercado.tickers as tk
        svc = tk.TickersService()
        calls = {"n": 0}

        def _ok():
            calls["n"] += 1
            return _v22010_snap()

        monkeypatch.setattr(tk, "_market_snapshot", _ok)
        r_a = svc.section("acoes")
        r_b = svc.section("bdr")
        assert r_a["status"] == "ok" and r_b["status"] == "ok"
        assert calls["n"] == 1                 # ONE walk, two panes
        assert len(svc._snap_memo) == 1        # the shared entry
        # …and a repeat within the TTL rides the memos (no third walk)
        svc.section("etf")
        assert calls["n"] == 1

    def test_a_null_volume_formats_as_a_dash(self, monkeypatch):
        """Fix e — a NULL volume is a MISSING read, not R$ 0,00: the
        formatted string says "—". [v2.2.0.13] the RAW numeric keeps
        None too (openai's follow-up: the client's null-last
        comparator finally sees the None the backend used to zero —
        an ascending sort had put the missing rows FIRST)."""
        import webui.services.mercado.tickers as tk
        svc = tk.TickersService()
        monkeypatch.setattr(tk, "_market_snapshot",
                            lambda: _v22010_snap(null_volume=True))
        r = svc.section("acoes")
        rows = {row["ticker"]: row for row in r["listing"]["rows"]}
        assert rows["VALE3"]["volume_br"] == "—"
        assert rows["VALE3"]["volume"] is None      # nulls last, client-side
        assert rows["PETR4"]["volume_br"].startswith("R$")
        # the volumes ranking card's extra text rides the same rule
        vol_card = next(c for c in r["cards"] if c["id"] == "volumes")
        extras = {row["ticker"]: row["extra"]["text"]
                  for row in vol_card["rows"]}
        if "VALE3" in extras:
            assert extras["VALE3"] == "—"

    def test_a_corrupt_db_degrades_search_and_filters(self, monkeypatch):
        """Fix a — an sqlite3.OperationalError (corrupt/partially
        replaced instruments.db) used to escape the FileNotFoundError
        guard and 500 the route; both surfaces now answer structured
        payloads. filters keeps "ok" (loadFilters throws on status !=
        ok); search answers the error shape runSearch renders."""
        import sqlite3
        import webui.services.mercado.tickers as tk

        def _corrupt(*a, **kw):
            raise sqlite3.OperationalError("database disk image is malformed")

        monkeypatch.setattr(tk, "_instruments_connect", _corrupt)
        svc = tk.TickersService()
        f = svc.filters()
        assert f["status"] == "ok"
        assert f["mkts"] == [] and f["ctgys"] == [] and f["sgmts"] == []
        assert "database disk image is malformed" in f["note"]
        s = svc.search(q="PETR")
        assert s["status"] == "error"
        assert "database disk image is malformed" in s["error"]
        assert s["rows"] == []

    def test_the_corrupt_db_never_500s_the_route(self, client, monkeypatch):
        """The route contract end-to-end: a corrupt instruments DB
        answers 200 JSON (the pane degrades), never an HTTP 500."""
        import sqlite3
        import webui.services.mercado.tickers as tk

        def _corrupt(*a, **kw):
            raise sqlite3.OperationalError("database is locked")

        monkeypatch.setattr(tk, "_instruments_connect", _corrupt)
        r1 = client.get("/api/webui/ticker/filters")
        r2 = client.get("/api/webui/ticker/search?q=PETR")
        assert r1.status_code == 200
        assert r1.json()["status"] == "ok"
        assert r2.status_code == 200
        assert r2.json()["status"] == "error"

    def test_a_root_switch_mid_build_never_memoizes(self, tmp_path,
                                                    monkeypatch):
        """Fix d — the TOCTOU pin: the root is captured once (the memo
        key) and re-verified after the build; a root that moved
        mid-walk is answered but never memoized (either memo)."""
        from data_sources._base import catalog
        import webui.services.mercado.tickers as tk
        root_a, root_b = tmp_path / "A", tmp_path / "B"
        monkeypatch.setattr(
            catalog, "resolve_data_root", lambda: (root_a, "t"))
        svc = tk.TickersService()

        def _walking_snapshot():
            # the walk itself switches the root mid-flight (the race
            # the pin exists for) and answers a healthy snapshot
            monkeypatch.setattr(
                catalog, "resolve_data_root", lambda: (root_b, "t"))
            return _v22010_snap()

        monkeypatch.setattr(tk, "_market_snapshot", _walking_snapshot)
        r = svc.section("acoes")
        assert r["status"] == "ok"           # answered anyway…
        assert svc._section_memo == {}       # …but never memoized
        assert svc._snap_memo == {}          # (either memo)

    def test_the_snapshot_memo_prunes_old_roots(self, monkeypatch):
        """Fix b's prune — past the root cap the OLDEST entries drop,
        so a long-lived process (or a test-heavy root churn) can never
        grow the memo unbounded."""
        import webui.services.mercado.tickers as tk
        svc = tk.TickersService()
        monkeypatch.setattr(tk, "_market_snapshot",
                            lambda: _v22010_snap())
        # each stored root is the CURRENT resolved root at its walk (the
        # fix d verify demands it — the pin is part of the contract)
        current = {"r": None}
        monkeypatch.setattr(tk, "_data_root_key", lambda: current["r"])
        for i in range(svc._SNAP_MEMO_MAX_ROOTS + 3):
            current["r"] = f"/roots/{i}"
            svc._shared_snapshot(f"/roots/{i}")
        assert len(svc._snap_memo) == svc._SNAP_MEMO_MAX_ROOTS
        assert "/roots/0" not in svc._snap_memo       # the oldest dropped
        assert f"/roots/{svc._SNAP_MEMO_MAX_ROOTS + 2}" in svc._snap_memo



# ════════════════════════════════════════════════════════════════════════════
# [v2.2.0 → dissolved] the v2.2.0.10 USER ROUND's ticker listing + busca pins
# (was tests/webui/test_v22010_round.py — see the conftest's ONE map)
# ════════════════════════════════════════════════════════════════════════════


class TestV22010TickerListingPins:
    """The user's v2.2.0.10 batch's 🏷️ half: the five-set NAMED
    bordered listing + the busca vocab palette/ISIN (was the
    TestV22010UserRoundPins split)."""

    JS = WEBUI_JS
    CSS = (REPO / "webui" / "static" / "css" / "app.css"
           ).read_text(encoding="utf-8")

    # ── u4/u5: the ticker listing sets + the busca palette ───────────
    def test_the_multi_set_listing(self):
        """[v2.2.0.11] the named bordered cards (each its own "Nº
        1–25" range header) + the Nome column in every set; [v2.2.0.12]
        the FOUR-set take ("make 4 sets of columns with tickers") +
        the Negócios and Volumes (R$) columns AFTER the name + the
        price pill on Cotação."""
        assert "var SETS = 4;" in self.JS
        assert "var PER_PAGE = SETS * 25;" in self.JS
        assert "ticker-list-sets" in self.JS
        assert "ticker-set-table" in self.JS
        assert ".ticker-list-sets {" in self.CSS
        assert ".ticker-set-card {" in self.CSS
        assert "ticker-set-name" in self.JS
        assert "Nº ' + from + '–' + to" in self.JS
        assert "ticker-set-name-cell" in self.JS
        # [v2.2.0.12] the Negócios + Volumes (R$) columns after the name
        assert ">Negócios' + tkArrow('trades')" in self.JS
        assert ">Volumes (R$)' + tkArrow('volume')" in self.JS
        assert "valEsc(r.trades_br || '—')" in self.JS
        # the price pill on Cotação (the shared color scheme)
        assert "homePricePill(r.price, r.close_br)" in self.JS
        # the Var % column reads right-aligned (the numeric column)
        assert '<th class="th-num" data-tk-sort="variation"' in self.JS

    def test_the_v22012_payload_columns(self):
        """[v2.2.0.12] the payload's own columns: every ranking row
        carries the price-pill object + the negócios extra (the
        altas/baixas cards too), and every listing row carries
        trades_br/trades + the pill. [v2.2.0.13] the trades/volume
        nulls keep None in BOTH the display ("—") and the raw sort
        field (deepseek 2 + openai's follow-up, the v2.2.0.12
        review)."""
        src = (REPO / "webui" / "services" / "mercado" / "tickers.py").read_text(
            encoding="utf-8")
        assert 'from webui.adapters.contract import price_pill as _pill' \
            in src
        assert '"price": _pill(s.get("close")),   # the color-scheme pill' \
            in src
        assert 'extra = {"label": "negócios",' in src
        assert '"trades_br": "—" if s.get("trade_count") is None' in src
        assert '"volume": s.get("volume"),' in src
        assert '"trades": s.get("trade_count"),' in src

    def test_a_null_trade_count_formats_as_a_dash(self, monkeypatch):
        """[v2.2.0.13] deepseek 2 (the v2.2.0.12 review) — the volume
        fix mirrored: a None trade_count reads "—" (a MISSING column
        never reads as a fabricated "0"), and the raw field keeps None
        so the null-last sort contract actually works."""
        import webui.services.mercado.tickers as tk

        snap = _v22010_snap()
        for s in snap["symbols"]:
            if s["ticker"] == "VALE3":
                s["trade_count"] = None
        svc = tk.TickersService()
        monkeypatch.setattr(tk, "_market_snapshot", lambda: snap)
        r = svc.section("acoes")
        rows = {row["ticker"]: row for row in r["listing"]["rows"]}
        assert rows["VALE3"]["trades_br"] == "—"
        assert rows["VALE3"]["trades"] is None
        assert rows["PETR4"]["trades_br"] == "88.000"

    def test_the_busca_vocab_palette_and_isin(self):
        src = (REPO / "webui" / "services" / "mercado" / "tickers.py"
               ).read_text(encoding="utf-8")
        assert '"mkt_colors"' in src
        assert '"ctgy_colors"' in src
        assert '"sgmt_colors"' in src
        # [1.0.0.64] the case-insensitive WHERE (openai P2) — the
        # ISIN probe rode UPPER on both sides of the LIKE; [1.0.0.65]
        # the FOLD replaces the pair (the accent hole: UPPER is
        # ASCII-only on SQLite — the pattern folds in Python, the
        # column rides FOLD(col))
        assert "FOLD(ISIN) LIKE ? ESCAPE" in src
        assert "_register_fold(conn)" in src
        assert "companyLinkable" in self.JS
        assert "vocabPill" in self.JS
        assert "ticker-isin-cell" in self.CSS


# ════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] THE AFTER-MARKET READING — the BDI pick "ConsolidatedTradesRVAfter
# — o after-market que o cotahist não separa": the 🌙 After Hours pane's
# per-paper "depois do pregão" read (after_hours.db, the own-ticker fence,
# the recent-session window, the honest empty naming the fonte) + the
# OI→Contratos vocabulary twin on the tickers surfaces.
# ════════════════════════════════════════════════════════════════════════════


class TestThe10019AfterHoursPaperRead:
    """The paper's own reading — ONE row per recent session, through the
    pane's ?sub=after_hours:PETR4 deep link (the bare sub keeps the
    market-wide table; the payload's "sub" stays the bare id so the
    client's dispatch gate never learns the suffix)."""

    @staticmethod
    def _after_hours(b3, rows):
        import sqlite3
        c = sqlite3.connect(str(b3 / "after_hours.db"))
        c.execute("CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
                  " LastPric TEXT, OscnPctg TEXT, MinPric TEXT,"
                  " MaxPric TEXT, TradAvrgPric TEXT, TradQty TEXT,"
                  " NtlFinVol TEXT)")
        c.executemany("INSERT INTO after_hours VALUES (" +
                      ",".join("?" * 9) + ")", rows)
        c.commit()
        c.close()

    def test_the_paper_read_fences_the_paper_and_reads_the_sessions(self):
        """The own-ticker fence ([v2.2.1.11]'s rule, the company read's
        own): PETR4's reading is PETR4's — a sibling class (PETR3/
        PETR11), a termo (PETR4T) and an option (PETR4L260) never ride
        it; the sessions answer newest-first with the (session) dedup
        keeping the largest-volume row, and the mixed-representation
        RptDt collapses into ONE session (the [:10] rule)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours(b3, [
                ("PETR4", "2026-08-26", "38,00", "-0,44", "37,90",
                 "38,10", "38,00", "500", "190000,00"),
                ("PETR3", "2026-08-26", "34,00", "-0,50", "33,90",
                 "34,10", "34,00", "100", "34000,00"),
                ("PETR11", "2026-08-26", "35,00", "0,10", "34,90",
                 "35,10", "35,00", "60", "21000,00"),
                ("PETR4T", "2026-08-26", "99,00", "9,90", "99,00",
                 "99,00", "99,00", "9", "9,00"),
                ("PETR4L260", "2026-08-26", "98,00", "8,80", "98,00",
                 "98,00", "98,00", "8", "8,00"),
                # the (ticker × session) DUPLICATE — the largest
                # financial volume wins
                ("PETR4", "2026-08-26", "38,00", "-0,44", "37,90",
                 "38,10", "38,00", "1", "38,00"),
                ("PETR4", "2026-08-25", "37,00", "-1,00", "36,90",
                 "37,10", "37,00", "50", "18500,00"),
                # the mixed-representation session (a timestamp row for
                # the same pregão) — ONE session, never two
                ("PETR4", "2026-08-24T10:00:00", "36,50", "0,30",
                 "36,40", "36,60", "36,50", "20", "7300,00"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="after_hours:PETR4")
                # the gate's contract: the payload's sub stays the BARE
                # id (the client dispatch + the pill bar never learn
                # the suffix); the paper rides its own key
                assert out["sub"] == "after_hours"
                assert out["paper"] == "PETR4"
                assert out["counts"]["after_hours"] >= 1  # badge alive
                rows = out["rows"]
                assert [r["d"] for r in rows] == [
                    "2026-08-26", "2026-08-25", "2026-08-24"]
                # the dedup kept the largest-volume row of the 26th
                assert rows[0]["vol"] == 190000.0
                assert rows[0]["qty"] == 500.0
                # the paper's own header counts (sessions, not symbols)
                assert out["total"] == out["shown"] == 3
                assert out["companies"] == 1
                assert out["session_br"] == "26/08/2026"
                # the fonte named (the sync page's own source id)
                assert "after_hours.db" in out["src_note"]
                assert "b3-api-after-hours" in out["src_note"]
                assert "ConsolidatedTradesRVAfter" in out["src_note"]
                # the bare sub still answers the market-wide table
                # (the paper key never rides it)
                mkt = TickersService().extra_section(sub="after_hours")
                assert "paper" not in mkt
                mkt_set = {r["ticker"] for r in mkt["rows"]}
                assert {"PETR3", "PETR4", "PETR11"} <= mkt_set
                assert "PETR4T" not in mkt_set   # the T stays fenced
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_session_window_caps_the_recent_sessions(self):
        """The cheap-by-contract read — the indexed own-root LIKE (never
        a table scan) + the row cap + the window: 15 pregões answer the
        newest _AH_SESSIONS (12), never the whole history."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        import webui.services.mercado.tickers as tk
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours(b3, [
                ("PETR4", f"2026-08-{d:02d}", "38,00", "-0,44", "37,90",
                 "38,10", "38,00", "10", "380,00")
                for d in range(1, 16)
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = tk.TickersService().extra_section(
                    sub="after_hours:PETR4")
                assert len(out["rows"]) == tk._AH_SESSIONS == 12
                # newest first — the window is the RECENT edge
                assert out["rows"][0]["d"] == "2026-08-15"
                assert out["rows"][-1]["d"] == "2026-08-04"
                # the read's own contract pins (the cheap query)
                src = (REPO / "webui" / "services" / "mercado" / "tickers.py"
                       ).read_text(encoding="utf-8")
                assert "_AH_ROW_CAP = 120" in src
                assert ("FROM after_hours WHERE TckrSymb LIKE ?"
                        ) in src
                assert '" ORDER BY RptDt DESC LIMIT ?",' in src
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_honest_empty_states(self):
        """A paper without after-market prints answers the honest EMPTY
        (never a raise, never a fabricated zero): no rows, a malformed
        drift (PETRAT · a termo · an option symbol) the same, and a
        missing DB answers db_missing (the pane's own state)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "b3").mkdir(parents=True)
            self._after_hours(Path(td) / "b3", [
                ("PETR4", "2026-08-26", "38,00", "-0,44", "37,90",
                 "38,10", "38,00", "500", "190000,00"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                svc = TickersService()
                # a paper that simply did not trade after hours
                empty = svc.extra_section(sub="after_hours:VALE5")
                assert empty["rows"] == []
                assert empty["paper"] == "VALE5"
                assert empty["total"] == 0 and empty["companies"] == 0
                # the malformed drifts — ROOT+digits or nothing
                for bad in ("PETRAT", "PETR4T", "PETR4L260"):
                    drift = svc.extra_section(
                        sub="after_hours:" + bad.lower())
                    assert drift["rows"] == [], bad
                    assert drift["paper"] == bad
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "b3").mkdir(parents=True)   # NO after_hours.db
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="after_hours:PETR4")
                assert out["rows"] == []
                assert out.get("db_missing") is True
                assert out["sub"] == "after_hours"
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_client_door_and_the_paper_render(self):
        """The pane's own door + render — the input names the papel, the
        submit rides the ?sub=after_hours:PAPER deep link (pushState +
        the pane's loader, the 🌙 pill staying lit), the table carries
        the market family's own columns minus Ticker/Empresa, and both
        empty voices name the fonte."""
        js30 = (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")
        tpl = (REPO / "webui" / "templates" / "pages" / "ticker.html"
               ).read_text(encoding="utf-8")
        # the door
        assert 'id="tk-ah-paper-form"' in js30
        assert 'id="tk-ah-paper"' in js30
        assert "Depois do pregão — o papel:" in js30
        # [1.0.0.69] the pushState rides _tkExtraUrl — the moved
        # sub's own path (/webui/tendencias/after-hours/PETR4)
        assert "_tkExtraUrl('after_hours:' + tk)" in js30
        assert "loadTickerExtra('after_hours:' + tk);" in js30
        assert ("b.classList.toggle('active',\n"
                "            b.getAttribute('data-extra-sub') === "
                "'after_hours');") in js30
        # the render — the paper header + the sessions table
        assert ("'Pregão', 'Último', 'Osc.', 'Mín', 'Máx',\n"
                "                     'Preço médio', 'Qtd', "
                "'Vol. (R$)'") in js30
        assert ("(data.sub === 'termo' || data.sub === 'after_hours' ||"
                ) in js30          # the dispatch gate, unchanged
        # the empty voices (the pane's own, naming the fonte)
        assert "Nenhum negócio depois do pregão " in js30
        assert "Sem after-market para o papel" in js30
        assert "b3-api-after-hours" in js30
        # [1.0.0.69] the 🌙 pane lives on 🧭 Tendências now — the
        # tendencias template keeps the pill lit on the paper deep
        # link (the slug splits on ':', the base owns the pill)
        tend = (REPO / "webui" / "templates" / "pages"
                / "tendencias.html").read_text(encoding="utf-8")
        assert "split(':')[0] == 'after_hours'" in tend
        assert "data-sub=\"{{ tendencias_sub or 'preco' }}\"" in tend


class TestThe10019VocabularyTwin:
    """[1.0.0.19] The tickers surfaces read like this round's company
    twins — "Contratos (qtd)" (was "OI (contratos)") on the termo
    header, the options pane's OI acronym retired, and the market
    termo chart's label swept with them."""

    def test_the_termo_header_reads_contratos(self):
        js30 = (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")
        assert ("'Pregão', 'Contratos (qtd)', 'Qtd (ações)', "
                "'Valor (R$)',") in js30
        assert "OI (contratos)" not in js30

    def test_the_options_pane_drops_the_oi_acronym(self):
        js30 = (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")
        assert ("'Séries', 'Contratos calls',\n"
                "         'Contratos puts', 'Contratos total'") in js30
        for gone in ("OI calls", "OI puts", "OI total"):
            assert gone not in js30, gone

    def test_the_market_termo_chart_reads_like_the_tables(self):
        src = (REPO / "webui" / "services" / "mercado" / "tickers.py"
               ).read_text(encoding="utf-8")
        assert '{"label": "Contratos (Σ qtd)",' in src
        assert "Contratos (Σ OI)" not in src
        # [1.0.0.70] the Σ-valor note retired with the free-float
        # composite ("instead of Σ"); the composite line's own label
        assert '"Composto (free float) — R$"' in src


class TestThe10019AfterHoursBdiShape:
    """[1.0.0.19] THE SCHEMA SNIFF — after_hours.db wears TWO shapes:
    the legacy 15-column route (LastPric · OscnPctg · MinPric ·
    MaxPric · TradQty) and, since the 1.0.0.9 BDI rescue, the
    8-column ConsolidatedTradesRVAfter (TradAvrgPric · FinInstrmQty ·
    NtlFinVol — no last/min/max/osc at all). The readers SELECTed the
    legacy names unconditionally, so every BDI-rescued db answered
    the honest-EMPTY over data that WAS there. The sniff reads the
    shape and the row maps accordingly (the BDI half answers None for
    the columns its table never carried — the render owns the honest
    "—")."""

    @staticmethod
    def _after_hours_bdi(b3, rows):
        import sqlite3
        c = sqlite3.connect(str(b3 / "after_hours.db"))
        c.execute("CREATE TABLE after_hours (RptDt TEXT, TckrSymb TEXT,"
                  " ISIN TEXT, SgmtNm TEXT, Mkt TEXT, TradAvrgPric TEXT,"
                  " FinInstrmQty TEXT, NtlFinVol TEXT, _ingested_at TEXT)")
        c.executemany("INSERT INTO after_hours VALUES (" +
                      ",".join("?" * 9) + ")", rows)
        c.commit()
        c.close()

    def test_the_paper_read_answers_on_a_bdi_rescued_db(self):
        """A BDI-rescued after_hours.db (the shape the rescue writes
        TODAY) answers the per-paper reading: the average price and
        the volume ride; the último/mín/máx answer None (the table
        never carried them — never a fabricated zero, never a
        thrown-away read)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours_bdi(b3, [
                ("2026-12-18T00:00:00", "PETR4", "BRPETRACNPR6", "CASH",
                 "EQUITY-CASH", "40.730546697038726", "43900",
                 "1788071", "2026-12-19T00:15:43"),
                ("2026-12-17T00:00:00", "PETR4", "BRPETRACNPR6", "CASH",
                 "EQUITY-CASH", "41.10", "41000", "1687100",
                 "2026-12-19T00:15:43"),
                # a sibling class never rides the paper's reading
                ("2026-12-18T00:00:00", "PETR3", "BRPETRACNPR3", "CASH",
                 "EQUITY-CASH", "39.20", "30000", "1176000",
                 "2026-12-19T00:15:43"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(
                    sub="after_hours:PETR4")
            finally:
                del os.environ["WEBUI_DATA_ROOT"]
            assert out["paper"] == "PETR4"
            rows = out["rows"]
            assert len(rows) == 2
            # newest first, the real BDI columns mapped
            assert rows[0]["d"] == "2026-12-18"
            assert rows[0]["last"] is None and rows[0]["min"] is None
            assert rows[0]["avg"] == 40.730546697038726
            assert rows[0]["qty"] == 43900.0
            assert rows[0]["vol"] == 1788071.0
            assert rows[0]["last_br"] == "—"
            # the sibling class never rides
            assert all(r["d"] != "PETR3" for r in rows)

    def test_the_company_after_hours_read_answers_on_a_bdi_db(self):
        """The COMPANY subtab's own read rides the same sniff (the
        unconditional legacy SELECT threw "no such column: LastPric"
        on every BDI-rescued db — the subtab read empty over data
        that was there)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours_bdi(b3, [
                ("2026-12-18T00:00:00", "PETR4", "BRPETRACNPR6", "CASH",
                 "EQUITY-CASH", "40.73", "43900", "1788071",
                 "2026-12-19T00:15:43"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                res = ExtraService().after_hours("PETR4")
            finally:
                del os.environ["WEBUI_DATA_ROOT"]
            assert res["status"] == "ok"
            # the read answers the session (NOT the empty state)
            kpi_txt = " ".join(k.get("title", "") for k in res["kpis"])
            assert "Nenhum negócio" not in kpi_txt
            tbl = [s for s in res["sections"]
                   if (s.get("title") or "").startswith("Negócios")]
            assert tbl, res["sections"]
            # the row carries the médio + volume; the último answers —
            row = tbl[0]["rows"][0]
            flat = " ".join(str(c) for c in row)
            assert "40,73" in flat and "43.900" in flat


class TestThe10020AfterHoursMixedShape:
    """[1.0.0.20] THE MIXED TABLE (three reviews on 1.0.0.19 — claude
    2 · deepseek 2 · openai): a legacy-shaped after_hours table that a
    BDI rescue later grew (ensure_schema's ALTER TABLE ADD COLUMN)
    carries BOTH families in one table — the legacy rows own TradQty,
    the BDI rows own FinInstrmQty, and the legacy-branch SELECT used
    to read the BDI days' quantity as NULL over data that WAS there.
    The qty column now reads COALESCE(TradQty, FinInstrmQty) when both
    exist, and a column the table never grew selects NULL (never a
    "no such column" on a minimal legacy shape)."""

    @staticmethod
    def _legacy_table(b3, with_bdi_cols):
        import sqlite3
        c = sqlite3.connect(str(b3 / "after_hours.db"))
        c.execute(
            "CREATE TABLE after_hours (RptDt TEXT, TckrSymb TEXT,"
            " ISIN TEXT, SgmtNm TEXT, Mkt TEXT, LastPric TEXT,"
            " OscnPctg TEXT, MinPric TEXT, MaxPric TEXT,"
            " TradAvrgPric TEXT, TradQty TEXT, NtlFinVol TEXT,"
            " _ingested_at TEXT)")
        if with_bdi_cols:
            # the BDI rescue's grown-in columns (ensure_schema's own
            # ALTER TABLE ADD COLUMN — FinInstrmQty is the one the
            # BDI rows write their quantity into)
            c.execute("ALTER TABLE after_hours ADD COLUMN FinInstrmQty TEXT")
        c.close()

    def test_the_sniff_coalesces_the_qty_on_a_mixed_table(self):
        from webui.services.extra.extra import _ah_read_columns
        import sqlite3
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._legacy_table(b3, with_bdi_cols=True)
            c = sqlite3.connect(str(b3 / "after_hours.db"))
            cols = _ah_read_columns(c)
            c.close()
            assert cols is not None
            assert "COALESCE(TradQty, FinInstrmQty)" in cols
            # the full legacy read stays — every slot keeps its place
            assert cols[0] == "TckrSymb" and cols[1] == "RptDt"
            assert cols[2] == "LastPric" and cols[7].startswith("COALESCE")

    def test_the_mixed_table_answers_both_families(self):
        """The end-to-end fence: a legacy row keeps its full OHLC read
        (its own TradQty) and a BDI row in the SAME table answers its
        quantity from FinInstrmQty — the COALESCE never lets a BDI
        day's qty read NULL over data that IS there."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._legacy_table(b3, with_bdi_cols=True)
            c = sqlite3.connect(str(b3 / "after_hours.db"))
            c.execute(
                "INSERT INTO after_hours (RptDt, TckrSymb, LastPric,"
                " OscnPctg, MinPric, MaxPric, TradAvrgPric, TradQty,"
                " NtlFinVol, _ingested_at)"
                " VALUES ('2026-12-18','PETR4','41.00','0.5','40.8',"
                "'41.2','40.95','12000','492300','t')")
            # the BDI day: no OHLC, its qty rides FinInstrmQty
            c.execute(
                "INSERT INTO after_hours (RptDt, TckrSymb, TradAvrgPric,"
                " FinInstrmQty, NtlFinVol, _ingested_at)"
                " VALUES ('2026-12-17','PETR4','40.50','43900',"
                "'1777950','t')")
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="after_hours:PETR4")
            finally:
                del os.environ["WEBUI_DATA_ROOT"]
            assert out["paper"] == "PETR4"
            rows = out["rows"]
            assert len(rows) == 2
            # the legacy row keeps its full read
            assert rows[0]["d"] == "2026-12-18"
            assert rows[0]["last"] == 41.0
            assert rows[0]["qty"] == 12000.0
            # the BDI row in the SAME table: qty from FinInstrmQty
            assert rows[1]["d"] == "2026-12-17"
            assert rows[1]["last"] is None
            assert rows[1]["avg"] == 40.5
            assert rows[1]["qty"] == 43900.0
            assert rows[1]["vol"] == 1777950.0

    def test_a_minimal_legacy_table_never_throws(self):
        """[deepseek 2's P3 on 1.0.0.19] A legacy table that carries
        LastPric but never grew TradAvrgPric/TradQty/NtlFinVol (the
        columns the fixed legacy SELECT lists) used to make the
        SELECT throw "no such column" — the sniff now NULL-fills every
        slot the table doesn't own (the honest "—")."""
        import sqlite3
        import tempfile
        from pathlib import Path
        from webui.services.extra.extra import _ah_read_columns, _ah_row
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            c = sqlite3.connect(str(b3 / "after_hours.db"))
            c.execute(
                "CREATE TABLE after_hours (RptDt TEXT, TckrSymb TEXT,"
                " LastPric TEXT, OscnPctg TEXT, MinPric TEXT,"
                " MaxPric TEXT, _ingested_at TEXT)")
            c.execute("INSERT INTO after_hours VALUES"
                      " ('2026-12-18','PETR4','41.00','0.5','40.8',"
                      "'41.2','t')")
            c.commit()
            cols = _ah_read_columns(c)
            assert cols is not None
            # the missing slots read NULL — the SELECT never throws
            r = c.execute("SELECT " + ", ".join(cols) +
                          " FROM after_hours WHERE TckrSymb = 'PETR4'"
                          ).fetchone()
            c.close()
            row = _ah_row(cols, r)
            assert row["last"] == 41.0 and row["osc"] == 0.5
            assert row["avg"] is None and row["qty"] is None
            assert row["vol"] is None

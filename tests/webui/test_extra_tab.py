"""tests/webui/test_extra_tab.py — the v2.2.1.0 + v2.2.1.1 Extra rounds.

The COMPANY-PAGE EXTRA TAB (the non-common instruments: stock futures /
receipts / rights / warrants / block trading — SctyCtgyNm + the
'Equity Block Trading Lot' SgmtNm case), THE HONEST-VISIBILITY RULE
(Proventos/Opções/Extra hide only when there is no data), THE ⭐
PER-ACCOUNT SIM WIDGET, THE GRADIENT GOAL BARS, and the review fixes
that rode the round (the strike repair, the SGS partial precedence, the
sector peer isolation, the F1/F2 cadence re-arms).

[v2.2.1.16] THE MARKET-READS-BEYOND-THE-CATALOG ROUND (the roadmap's
three extra items): the stock-future roll calendar · volume/OI rankings
· basis tests, the rights' TERP/V_right/prazo/arbitragem tests, the
receipts' ratio-gated premium and the warrants' multiplier-gated
moneyness — every honest-'—' contract pinned functionally (the
TestTheV2216MarketReadsRound class at the tail).

[v2.2.1.1] THE EXTRA-REAL-DATA ROUND (the user's report: "got you real
exemples from tickers and companies … some of the data seems doubled,
some data missing"): the instruments FULL-SNAPSHOT SYNC (the duplicate
rows' root cause), the read-side dedup + the probed columns (ISIN ·
Asst · TradgStartDt · TradgEndDt), the root-boundary fence, the
fail-open capability, the 100× money parser, the per-account SIM STORE
(rows + results), the read-only Painel widget, the Op. icon column, the
Preço color scheme, and the goal bar's yellow-at-50% milestone.
"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

import pytest                    # [1.0.0.36] the tz_sensitive marker

REPO = Path(__file__).resolve().parents[2]
from tests.webui.js_bundle import WEBUI_JS


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


class TestTheExtraTabBackend(unittest.TestCase):
    """nav.py + registry.py + api.py + the ExtraService contract."""

    @classmethod
    def setUpClass(cls):
        cls.NAV = _read("webui/nav.py")
        cls.REG = _read("webui/adapters/registry.py")
        cls.API = _read("webui/routes/api.py")
        cls.SVC = _read("webui/services/extra/extra.py")

    def test_the_extra_tab_entry(self):
        """The user's ask ("i want to add an Extra (actuall name) tab
        page, for non common situations have subtabs") — the COMPANY_TABS
        entry lands right after Opções, five subtabs deep."""
        assert '"id": "extra", "slug": "extra", "label": "Extra",' in self.NAV
        for sub, slug in (("stock_futures", "stock-future"),
                         ("receipts", "receipts"),
                         ("rights", "rights"),
                         ("warrants", "warrants"),
                         ("block_trading", "block-trading")):
            assert f'{{"id": "{sub}", "slug": "{slug}"' in self.NAV, sub

    def test_the_five_registry_keys(self):
        """One adapter key per subtab (the generic /sections/extra:<sub>
        dispatch — no new API route)."""
        for sub in ("stock_futures", "receipts", "rights", "warrants",
                    "block_trading"):
            assert f'register("extra:{sub}"' in self.REG, sub

    def test_the_fragment_route_serves_the_partial(self):
        """company_tab_fragment answers 'extra' with tab_extra.html, and
        the tab id joined _ALLOWED_TABS (the deep link never 404s)."""
        assert '"extra"' in self.API.split("_ALLOWED_TABS = ")[1].split("\n")[0]
        assert '"partials/tab_extra.html"' in self.API

    def test_the_service_buckets_and_capabilities(self):
        """The five buckets + the capabilities probe (the tab's own
        visibility contract) + the subscriptions enrichment (RIGHTS
        reads the B3 events history)."""
        assert "STOCK FUTURE" in self.SVC
        assert "RECEIPT" in self.SVC
        assert "RIGHT" in self.SVC
        assert "WARRANT" in self.SVC
        # block trading rides BOTH the category and the SgmtNm case
        assert '"ctgy_like": "BLOCK"' in self.SVC
        assert '"sgmt_like": "BLOCK"' in self.SVC
        assert "def capabilities(self, ticker: str)" in self.SVC
        assert '"any": False' in self.SVC
        # RIGHTS + the B3 subscriptions history ([v2.2.1.16] the build
        # gains the trades.db daily read for the arbitrage column)
        assert "def _subscriptions_for(self, ticker: str," in self.SVC
        assert "trades: dict[str, dict] | None = None" in self.SVC


class TestTheHonestVisibilityRule(unittest.TestCase):
    """The user's ask ("those pages (tabs) as are not common, should be
    not hidden just when those have data") — Proventos/Opções/Extra
    links render only when the cheap probes find data; the deep links
    stay live either way."""

    @classmethod
    def setUpClass(cls):
        cls.PAGES = _read("webui/routes/pages.py")
        cls.TPL = _read("webui/templates/pages/company.html")
        cls.EXTRA_TPL = _read("webui/templates/partials/tab_extra.html")

    def test_the_capabilities_probe(self):
        """pages.py's _company_caps — the three cheap probes (B3
        dividends + DDM agenda / the cotahist derivatives chain / the
        ExtraService buckets), memoized per ticker."""
        assert "def _company_caps(ticker: str)" in self.PAGES
        assert "has_proventos" in self.PAGES
        assert "has_options" in self.PAGES
        assert "has_extra" in self.PAGES
        # a missing/locked DB is NOT a "no data" verdict — the tab stays
        assert 'caps["has_proventos"] = True' in self.PAGES
        assert 'caps["has_options"] = True' in self.PAGES

    def test_the_template_gates_the_three_links(self):
        """company.html wraps Proventos/Opções/Extra in the capability
        ifs; the fragment endpoints stay unconditional (deep links)."""
        assert "{% if has_proventos %}" in self.TPL
        assert "{% if has_options %}" in self.TPL
        assert "{% if has_extra %}" in self.TPL

    def test_the_extra_partial_shell(self):
        """tab_extra.html — the five lazy panes + the subtab pills, the
        governance shell pattern."""
        for sub in ("stock_futures", "receipts", "rights", "warrants",
                    "block_trading"):
            assert f'id="tab-extra-{sub}"' in self.EXTRA_TPL, sub


class TestTheTickerExtraFamily(unittest.TestCase):
    """The user's ask ("make an Extra subtab in 🏷️Tickers just to show
    if any company has atm has STOCK FUTURE, RECEIPTS, RIGHTS, WARRANT
    and Block Trading create subtab for each")."""

    @classmethod
    def setUpClass(cls):
        cls.SVC = _read("webui/services/mercado/tickers.py")
        cls.TPL = _read("webui/templates/pages/ticker.html")
        cls.JS = WEBUI_JS

    def test_the_extra_section_payload(self):
        """extra_section — one subtab per bucket, the five counts ride
        the payload (the pill badges), OR for block trading."""
        assert "def extra_section(self, sub: str = \"\")" in self.SVC
        assert '_EXTRA_SUBS: dict[str, dict[str, Any]]' in self.SVC
        assert "OR" in self.SVC.split("or_mode = bool(ctgy_like and sgmt_like)"
                                      )[0].split("def _rows")[-1]

    def test_the_family_pill_and_panel(self):
        """The Extra pill + the five sub-pills + the loader body ride
        ticker.html; the client boots the pane."""
        assert 'href="/webui/ticker/extra">Extra</a>' in self.TPL
        assert 'id="ticker-extra-body"' in self.TPL
        assert 'id="ticker-extra-subs"' in self.TPL
        assert "function initTickerExtra() {" in self.JS
        assert "function loadTickerExtra(sub) {" in self.JS
        assert "initTickerExtra();" in self.JS


class TestTheSimWidgetPerAccount(unittest.TestCase):
    """The user's ask ("is for ⭐ shared accounts and its per account,
    so on the widget on painel we need to select the account to repeat
    the values saved … the simulation is supposed to keep saved untill
    cleared")."""

    @classmethod
    def setUpClass(cls):
        cls.JS = WEBUI_JS
        cls.HOME = _read("webui/services/painel/home.py")
        cls.CSS = _read("webui/static/css/app.css")

    def test_the_card_carries_the_accounts(self):
        """_sim_card — every account with its OWN held tickers, ⭐
        watched/shared first (the select's own order)."""
        assert '"accounts": [],' in self.HOME
        assert '"watch": bool(acc.get("watch")),' in self.HOME
        assert 'accounts_out.sort(key=lambda a: (not a["watch"], a["name"]))' \
            in self.HOME

    def test_the_client_account_select_and_scope(self):
        """The select row, the persisted scope, the per-account options,
        the scope-aware run, and the rows-keep-saved contracts."""
        # [v2.2.1.1] THE SHARED PER-ACCOUNT STORE — one home for both
        # surfaces (cartSimState): every scope keeps its OWN rows and
        # its last RESULT; the widget is the read-only display.
        assert "cartSimState" in self.JS              # the shared store key
        assert "homeSimScope" in self.JS              # the v1 migration key
        assert 'id="home-sim-acc"' in self.JS         # the account select
        # [v2.2.1.3] THE WIRING RIDES EVERY PATH (the user's bug: the
        # widget selected the account but never displayed the saved
        # data). The account select RENDERED in the empty state (it
        # rides `h`) but its change listener lived at the render
        # function's tail — AFTER the `!rows.length` early return —
        # so picking an account with saved ops did NOTHING. The
        # wiring now runs through the shared _hsWireSimBody helper on
        # EVERY path (both empty states included), and the handler
        # accepts the option's value as a full scope key when it is
        # one ('all' · 'user:{id}' · 'account:{id}') — the account
        # options carry the BARE id and gain the prefix.
        assert "function _hsWireSimBody(cardData)" in self.JS
        # the wiring call before BOTH early returns
        empty_idx = self.JS.find("Nenhuma simulação salva ")
        assert empty_idx > 0
        ret_idx = self.JS.find("return;", empty_idx)
        wire_idx = self.JS.find("_hsWireSimBody(cardData);", empty_idx)
        assert 0 < wire_idx < ret_idx, \
            "the empty state must wire the select before returning"
        assert ("(v === 'all' || v.indexOf('user:') === 0 ||"
                "\n                     v.indexOf('account:') === 0) ? v"
                " : 'account:' + v") in self.JS
        assert "_cartSimScopesWithOps()" in self.JS    # every scope with ops
        # the run rides the store's own full scope key
        assert "_cartSimGet(scopeKey)" in self.JS
        assert "_cartSimSet(scopeKey, slot.rows, j)" in self.JS
        # the rows cap + schema normalization on restore (openai)
        assert ".slice(0, 20)" in self.JS
        assert "type: (r.type === 'buy') ? 'buy' : 'sell'," in self.JS

    def test_the_cadence_re_arms(self):
        """F1 (the home widget's restore re-arms with the LAST AUTO SET)
        + F2 (the panel section's re-open re-arm) + the timer callback
        captures the fence (openai's queued-tick race).
        [v2.2.1.5] THE ARBITRATION — the two surfaces no longer own
        their own timers: the SHARED coordinator arms ONE timer per
        store slot (_simCadenceArm), its tick runs ONE POST and
        notifies every subscriber (each surface repaints only when
        visible)."""
        assert "_homeSimArmLive(cardData, { auto_tickers: _homeSim.lastAuto || [] });" \
            in self.JS
        assert "_homeSim.lastAuto = (j.auto_tickers || []);" in self.JS
        assert "armSimLive({ auto_tickers: st.simAuto });" in self.JS
        # the shared per-slot coordinator (the review's P2 — one timer
        # per store slot, not per surface)
        assert "var _simCadence = { timers: {}, inflight: {}, subs: [] };" in self.JS
        assert "_simCadenceArm(_homeSim.scope || 'all');" in self.JS
        assert "_simCadenceArm(_simScopeStr || 'all');" in self.JS
        assert "_simCadence.subs.forEach(function(fn) {" in self.JS
        assert "_simCadenceSetCarteiraSub(function(scopeKey, j) {" in self.JS

    def test_the_compact_pass(self):
        """The user's ask ("reduce the size or the spacing … to fit
        properly without scroll bar on right side bar and even squeeze
        in a 2 col width on painel card") — the 2×2 KPI grid + the
        tightened paddings on both surfaces."""
        assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in self.CSS
        assert "#sp-sec-sim .cart-sim-kpi { padding: 4px 8px;" in self.CSS
        assert ".home-sim-scope {" in self.CSS


class TestTheReviewFixes(unittest.TestCase):
    """The v2.2.0.13 review's P1s that rode the round: the wrong
    option strikes (mistral B6-F1 — the file's own strike column wins
    over the digit-decode), the SGS malformed-empty partial precedence
    (openai P1), and the sector peer isolation (openai P2)."""

    @classmethod
    def setUpClass(cls):
        cls.SYNC = _read("data_sources/b3/cotahist/sync_engine.py")
        cls.DQ = _read("data_sources/b3/cotahist/derivatives_query.py")
        cls.SGS = _read("data_sources/bcb/sgs/fetcher.py")
        cls.SECTOR = _read("skills/cvm/screener/modes/sector.py")

    def test_the_file_strike_wins_at_ingest(self):
        """Both ingest paths (annual + incremental) prefer the file's
        own strike field; the digit-decode is only the fallback."""
        self.assertEqual(self.SYNC.count('_file_strike = row.get("strike")'), 2)
        self.assertIn('row["strike_parsed"] = (\n'
                      '                        float(_file_strike) if _file_strike not in',
                      self.SYNC)

    def test_the_one_time_strike_migration(self):
        """The already-synced DBs' repair — a once-per-process UPDATE on
        the first options query (strike_parsed = strike for OPTION
        rows)."""
        self.assertIn("def _migrate_strike_parsed() -> None:", self.DQ)
        self.assertIn('"UPDATE cotahist_derivatives SET strike_parsed = strike"',
                      self.DQ)
        # hooked into the strike-reading entry points
        self.assertIn("_migrate_strike_parsed()   # [v2.2.1.0] B6-F1", self.DQ)

    def test_the_sgs_partial_precedence(self):
        """An empty array WITH a malformed nextLink is partial, never
        not_found (only a COMPLETE empty chunk counts)."""
        self.assertIn("if chunk_complete:\n"
                      "                    not_found_chunks += 1",
                      self.SGS)

    def test_the_sector_peer_isolation(self):
        """The seen-CNPJ dedup set is invocation-local (a first sector
        request can no longer contaminate a later one) and the CAD
        candidate pool genuinely oversamples 2×."""
        self.assertNotIn("_seen_cnpjs: set[str] = set()",
                         self.SECTOR)
        self.assertIn("seen_cnpjs: set[str] = set()", self.SECTOR)
        self.assertIn("limit=limit * 2", self.SECTOR)


class TestTheExtraRoutesHttp(unittest.TestCase):
    """The endpoints answer — the ticker Extra section + the company
    Extra subtabs through the generic sections dispatcher."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        sys.path.insert(0, str(REPO))
        import webui.app as m
        from fastapi.testclient import TestClient
        cls.client = TestClient(m.create_app(),
                                base_url="http://127.0.0.1:8000")

    def test_the_ticker_extra_section(self):
        # [1.0.0.0] THE CI CONTRACT (SPINOFF §16): the endpoint reads the
        # real instruments.db — a fresh clone (no DB) answers
        # not_synced by design; the pin runs only when the DB is there.
        from data_sources.b3.api.catalog import db_path as _instr
        if not _instr("instruments").exists():
            self.skipTest("instruments.db ausente — o contrato CI §16 "
                          "(clone limpo roda verde)")
        r = self.client.get("/api/webui/ticker/section/extra")
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j.get("status"), "ok")
        self.assertIn("sub", j)
        self.assertIn("counts", j)
        self.assertIn("stock_futures", j["counts"])

    def test_the_ticker_extra_sub_param(self):
        r = self.client.get(
            "/api/webui/ticker/section/extra?sub=warrants")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("sub"), "warrants")

    def test_the_company_extra_tab_fragment(self):
        r = self.client.get("/api/webui/company/PETR4/tab/extra")
        self.assertEqual(r.status_code, 200)
        self.assertIn("tab-extra-stock_futures", r.text)

    def test_the_company_extra_sections(self):
        for sub in ("stock_futures", "receipts", "rights", "warrants",
                    "block_trading"):
            r = self.client.get(
                f"/api/webui/company/PETR4/sections/extra:{sub}")
            self.assertEqual(r.status_code, 200, sub)
            j = r.json()
            self.assertNotIn("_error", j, sub)
            self.assertEqual(j.get("status"), "ok", sub)
            self.assertTrue(j.get("sections"), sub)


class TestTheExtraRealDataPass(unittest.TestCase):
    """[v2.2.1.1] THE REAL-DATA PASS (the user's report: "some of the
    data seems doubled, some data missing") — the duplicate rows' ROOT
    CAUSE (the full-snapshot instruments sync), the dedup'd reads, the
    probed columns, the root-boundary fence, and the per-account sim
    store's source contracts."""

    @classmethod
    def setUpClass(cls):
        cls.SYNC = _read("data_sources/b3/api/sync_engine.py")
        cls.CAT = _read("data_sources/b3/api/catalog.py")
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.TK = _read("webui/services/mercado/tickers.py")
        cls.PAGES = _read("webui/routes/pages.py")
        cls.JS = WEBUI_JS
        cls.VIEWS = _read("webui/services/carteira/portfolio_views.py")

    def test_the_full_snapshot_sync(self):
        """The instruments CSV is a WHOLE-catalog file each day — the
        sync REPLACES the table (the old date-keyed DELETE never
        matched an instruments row, so every daily sync doubled the
        catalog: the user's tripled tables)."""
        self.assertIn('"full_snapshot": True,', self.CAT)
        self.assertIn('if B3_TABLES[table].get("full_snapshot"):',
                      self.SYNC)
        self.assertIn("conn.execute(f\"DELETE FROM {db_table}\")",
                      self.SYNC)

    def test_the_read_side_dedup_and_probe(self):
        """The reads GROUP BY the COMPOSITE key (TckrSymb + SgmtNm +
        MktNm — identical duplicates collapse, a ticker with two honest
        segment/market listings keeps both) and PROBE the columns
        (ISIN · Asst · TradgStartDt · TradgEndDt — the user's 'important
        columns' listing; a fixture DB with a subset keeps working).
        [v2.2.1.4] openai #10A — the group key carries EVERY selected
        business column now (a row differing in ISIN/strike never
        collapses into a sibling)."""
        # [v2.2.1.4] the COMPLETE-ROW dedup (openai #10A)
        self.assertIn('grp = ", ".join(c for c in cols',
                      self.EXTRA)
        self.assertIn('grp_cols = [c for c in ("TckrSymb", "SgmtNm", "MktNm")',
                      self.TK)
        for col in ("Asst", "ISIN", "TradgStartDt", "TradgEndDt"):
            self.assertIn(col, self.EXTRA)
            self.assertIn(col, self.TK)

    def test_the_root_boundary_fence(self):
        """PETRAB1 never rides PETR4's page — the issuer-ownership
        post-filter (the ticker/underlying/Asst root + the futures'
        own ROOT+month-code shape)."""
        self.assertIn("def _norm_root(ticker: str) -> str:", self.EXTRA)
        self.assertIn("_FUT_SHAPE = re.compile", self.EXTRA)
        self.assertIn("def _row_in_root(r: dict[str, Any], root: str) -> bool:",
                      self.EXTRA)

    def test_the_fail_open_capability(self):
        """A missing/locked instruments DB keeps the Extra tab VISIBLE
        (capabilities answers db_ok=False; pages.py maps unknown →
        True — deepseek #1 / openai P1)."""
        self.assertIn('"db_ok": False,', self.EXTRA)
        self.assertIn('caps_res.get("db_ok")', self.PAGES)
        self.assertIn("caps[\"has_extra\"] = True",
                      self.PAGES)

    def test_the_money_parser(self):
        """The 100× exercise price (a dot-decimal '26.00' read
        R$ 2.600,00) — numeric-first, the comma-PT-BR string second."""
        from webui.services.extra.extra import _money_br
        self.assertEqual(_money_br("26.00"), "R$ 26,00")
        self.assertEqual(_money_br("26,00"), "R$ 26,00")
        self.assertEqual(_money_br("1.234,56"), "R$ 1.234,56")
        self.assertEqual(_money_br(26.0), "R$ 26,00")
        self.assertEqual(_money_br(""), "—")

    def test_the_trades_join_and_the_pills(self):
        """The trades.db daily read (Último · Osc. % · Vol. R$) + the
        vocabulary pills (Segmento · Mercado · ISIN) + the price-range
        palette on Último."""
        self.assertIn("def _trades_latest(tickers: list[str])",
                      self.EXTRA)
        self.assertIn("_price_pill(last)", self.EXTRA)
        self.assertIn("_sgmt_color", self.EXTRA)
        self.assertIn("_mkt_color", self.EXTRA)
        self.assertIn("_isin_color", self.EXTRA)

    def test_the_alignment_and_the_columns(self):
        """The Tickers Extra table's headers align with their data
        (th-num over val-val — the user's 'headers are not alighed'
        report) and the v2.2.1.2 compact pass rides: the Início/Fim
        split, the sortable headers, the with-quote filter and the
        MAIN-ticker links. [v2.2.1.9] the PER-SUB column set (the
        user's removals: futures drop Exercício/Tipo/Estilo,
        receipts/warrants/block drop Exercício/Vencimento/Tipo/
        Estilo, rights keep the full read) + the CATEGORIA column
        between Segmento and Mercado."""
        # [v2.2.1.9] the per-sub middle columns (the removal asks)
        self.assertIn("var _TK_MIDS = {", self.JS)
        self.assertIn("stock_futures: ['underlying', 'expiry'],", self.JS)
        self.assertIn("receipts: ['underlying'],", self.JS)
        self.assertIn("rights: ['underlying'],", self.JS)
        self.assertIn("block_trading: ['underlying']", self.JS)
        # the shared tail — CATEGORIA sits between Segmento and
        # Mercado ([v2.2.1.12] every column whose cells wear val-val
        # rides th-num on its header — the alignment fix; the RIGHTS'
        # own slim set dropped exercício/vencimento/tipo/estilo)
        self.assertIn("{ h: 'ISIN', num: true }, { h: 'Segmento' },",
                      self.JS)
        self.assertIn("{ h: 'Início', num: true },", self.JS)
        self.assertIn("(c.num ? 'th-num ' : '')", self.JS)
        self.assertIn("r.trading_start", self.JS)
        self.assertIn("r.trading_end", self.JS)
        # sortable (initValTableSort's own classes on every header —
        # [v2.2.1.12] th-num rides the right-aligned columns' headers)
        self.assertIn("'<span class=\"th-arrow\"></span></th>'", self.JS)
        self.assertIn("'val-sortable\">' + valEsc(c.h)", self.JS)
        # the with-quote filter + its toggle
        self.assertIn("r.has_own_quote", self.JS)
        self.assertIn("data-tkextra-toggle", self.JS)
        # the MAIN-ticker chips after Empresa
        self.assertIn("tk-extra-mains", self.JS)
        self.assertIn("var mains = r.mains || [];", self.JS)
        self.assertIn("encodeURIComponent(mains[0])", self.JS)

    def test_the_v2219_family_colors_and_termo_columns(self):
        """[v2.2.1.9] THE FAMILY HUES — the user's per-sub rules: the
        ticker pill paints the family color (the futures' month-shade
        orange ramp, the receipts/rights/warrants/block single hue
        with the F variant surpassing the odd-lot rule) and the termo
        table gains the Segmento/Categoria/Mercado columns."""
        # the catalog rows carry the family hue (tickers.py)
        self.assertIn('"ticker_color": _family_color(tk, sub_id),',
                      self.TK)
        self.assertIn('"suffix_color": _suffix_color(t),', self.TK)
        # the renderer prefers it over the issuer root
        self.assertIn("r.ticker_color || r.root_color", self.JS)
        # the termo table's vocabulary columns (the user's ask) + the
        # one-hue T rule
        self.assertIn("['Termo', 'Empresa', 'Classe', 'Segmento', 'Categoria', 'Mercado',",
                      self.JS)
        # the after-hours table paints the REGULAR suffix scheme
        self.assertIn("r.suffix_color", self.JS)
        # the vocab registry owns the rules
        from skills._colors.vocab import (TERMO_COLOR, ODD_LOT_COLOR,
                                          ticker_suffix,
                                          ticker_suffix_color_known,
                                          future_month_shade,
                                          family_ticker_color)
        assert ticker_suffix("PETR4T") == "TERMO"
        assert ticker_suffix("ABCB10F") == "ODDLOT"
        assert ticker_suffix_color_known("PETR4T") == TERMO_COLOR
        assert ticker_suffix_color_known("ABCB10F") == ODD_LOT_COLOR
        # the futures' month-shade ramp (each next month its own shade)
        shades = [future_month_shade("ABEVZ26", (2026, 12)),
                  future_month_shade("ABEVF27", (2026, 12)),
                  future_month_shade("ABEVK27", (2026, 12))]
        assert shades[0] != shades[1] != shades[2]
        assert future_month_shade("PETR4", (2026, 12)) is None
        # the family hues + the F variant (surpasses the odd-lot rule)
        assert (family_ticker_color("ABCB10F", "receipts")
                != family_ticker_color("ABCBR21", "receipts"))
        assert family_ticker_color("AGXY3M", "block_trading")

    def test_the_subs_classe_column(self):
        """The rights history names WHICH class owns the event (the
        user's BBDC3 example showed every event 3× with no class
        column) + the rows deduplicate."""
        self.assertIn('"SELECT DISTINCT ticker, approved_on',
                      self.EXTRA)
        self.assertIn('["Classe", "Aprovado em", "Data com"',
                      self.EXTRA)

    def test_the_sim_store_contracts(self):
        """The per-account store (rows + the whole RESULT — 'not only
        the operations, but the calculations per account are saved
        kept'), the compact Op. read, and the Preço color scheme."""
        self.assertIn("var _CART_SIM_KEY = 'cartSimState';", self.JS)
        self.assertIn("function _cartSimSet(scopeKey, rows, result",
                      self.JS)
        self.assertIn('"price_color": _price_pill(t["price"]),',
                      self.VIEWS)
        self.assertIn('t.price_color\n            ? homePricePill(t.price_color, t.price_br)',
                      self.JS.replace("\n", "\n"))
        # the compact Op. column (the icon + tooltip, header 'Op.')
        self.assertIn("cart-op-ico", self.JS)
        self.assertIn("title=\"Operação — ❌ venda · ✅ compra\">Op.<",
                      self.JS)


class TestTheStrikeMigrationRetry(unittest.TestCase):
    """[v2.2.1.1] deepseek #3 — the migration marks its key only AFTER
    the commit (a locked DB at the first options query used to retire
    the repair for the whole process)."""

    def test_the_retry_order(self):
        dq = _read("data_sources/b3/cotahist/derivatives_query.py")
        add_after = ("        return\n    _STRIKE_MIGRATED.add(key)"
                     .replace("\\", "\\"))
        self.assertIn("    _STRIKE_MIGRATED.add(key)",
                      dq.split("def _migrate_strike_parsed")[1]
                        .split("def _class_symbols")[0]
                        .rsplit("return", 1)[-1])


class TestTheGoalGradMilestone(unittest.TestCase):
    """[v2.2.1.1] openai — the yellow milestone sits at its own
    journey spot (50/t of the fill's width), never a fixed 60%."""

    def test_the_milestone_position(self):
        js = WEBUI_JS
        self.assertIn("Math.round(50 / t)", js)


class TestTheExtraRealDataFunctional(unittest.TestCase):
    """[v2.2.1.1] The REAL-DATA pass against a synthetic catalog that
    mirrors the user's report EXACTLY: duplicated rows (the old
    sync's accumulation), the futures' empty CrpnNm + Asst underlying,
    the odd-lot/block-lot suffix tickers, the PETRAB1 impostor, the
    trades.db daily read, and the tripled subscriptions."""

    def _build_root(self, tmp: Path) -> None:
        import sqlite3
        cols = ["TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
                "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
                "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt"]
        b3 = tmp / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (" + ",".join(cols) + ")")

        def ins(*v):
            c.execute("INSERT INTO instruments VALUES (" +
                      ",".join("?" * len(v)) + ")", v)
        ins("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A. PETROBRAS", "",
            "", "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
            "2020-01-01", "")
        # stock futures ×3 (the accumulated duplicates), empty CrpnNm,
        # the underlying on Asst (the user's 'Ativo-objeto —' report)
        for tk, xpr in (("PETROQ26", "2026-08-21"),
                        ("PETROU26", "2026-09-18")):
            for _ in range(3):
                ins(tk, "STOCK FUTURE", "", "", "PETR4",
                    "BRPETROQ26FUT", "FINANCIAL", "FUTURE", "", xpr,
                    "", "", "2026-01-02", xpr)
        # the odd-lot twin + the block-lot suffix
        ins("PETR11", "RIGHTS", "PETROLEO BRASILEIRO S.A. PETROBRAS",
            "PETR4", "", "BRPETRACNOR1", "CASH", "EQUITY-CASH", "",
            "2027-01-04", "AMER", "Call", "2026-11-01", "2027-01-04")
        ins("PETR11F", "RIGHTS", "PETROLEO BRASILEIRO S.A. PETROBRAS",
            "PETR4", "", "BRPETRACNOR1F", "ODD LOT", "EQUITY-CASH", "",
            "2027-01-04", "AMER", "Call", "2026-11-01", "2027-01-04")
        ins("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A. PETROBRAS",
            "PETR4", "", "BRPETRACNOR2", "CASH", "EQUITY-CASH",
            "26.00", "2027-06-18", "EURO", "Call", "2026-11-01",
            "2027-06-18")
        ins("PETR4M", "SHARES", "", "PETR4", "", "BRPETRACNPR4M",
            "Equity Block Trading Lot", "EQUITY-CASH", "", "", "", "",
            "", "")
        # the PETRAB1 impostor — a DIFFERENT issuer whose ticker begins
        # with PETR (deepseek #7's exact probe)
        ins("PETRAB1", "SHARES", "PETRA MINERACAO LTDA", "", "",
            "BRPETRAB1", "CASH", "EQUITY-CASH", "", "", "", "", "", "")
        c.commit()
        c.close()
        # trades.db — the daily market read (the RptDt append history)
        c = sqlite3.connect(str(b3 / "trades.db"))
        c.execute("CREATE TABLE trades (TckrSymb,RptDt,LastPric,"
                   "OscnPctg,NtlFinVol,TradQty)")
        c.execute("INSERT INTO trades VALUES (?,?,?,?,?,?)",
                  ("PETROQ26", "2026-12-09", "38,45", "1,23",
                   "123456789,00", "45000"))
        c.execute("INSERT INTO trades VALUES (?,?,?,?,?,?)",
                  ("PETROQ26", "2026-12-10", "39,10", "1,69",
                   "150000000,00", "51000"))
        c.commit()
        c.close()
        # dividends.db — the user's BBDC-style tripled subscriptions
        c = sqlite3.connect(str(b3 / "dividends.db"))
        c.execute("""CREATE TABLE subscriptions (
            ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
            last_date_prior TEXT, percentage REAL, asset_issued TEXT,
            price_unit REAL, subscription_date TEXT,
            trading_period TEXT, remarks TEXT)""")
        for tk in ("BBDC3", "BBDC4", "BBDC11"):
            for isin, price in (("BRBBDCACNOR1", 1543.00),
                                ("BRBBDCACNPR8", 1764.00)):
                c.execute(
                    "INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (tk, "ESUB", isin, "2026-07-29", "2026-08-04", 5.72,
                     isin, price, "2026-09-04",
                     "2026-08-06 a 2026-09-01", ""))
        c.commit()
        c.close()

    def test_the_dedup_the_fallbacks_and_the_fence(self):
        import tempfile
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            self._build_root(Path(td))
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                caps = xs.capabilities("PETR4")
                # the ×3 duplicated futures collapse to the REAL count
                self.assertEqual(caps["stock_futures_count"], 2)
                self.assertEqual(caps["rights_count"], 2)
                self.assertEqual(caps["warrants_count"], 1)
                self.assertEqual(caps["block_trading_count"], 1)
                self.assertTrue(caps["any"])
                # the STOCK FUTURE table: the futures' empty CrpnNm
                # borrows the issuer's own share-row name; the
                # ativo-objeto reads the Asst; the Último/Osc./Vol
                # ride the LATEST trades session; the PETRAB1
                # impostor never shows
                sf = xs._subtab("PETR4", "stock_futures")
                rows = sf["sections"][0]["rows"]
                self.assertEqual(len(rows), 2)
                r0 = rows[0]
                # [v2.2.1.10] THE NEW COLUMN SET (the user's ask):
                # Ticker · Segmento · Categoria · Mercado · Vencimento
                # · Ativo-objeto · ISIN · Início · Fim · Último ·
                # Osc. · Vol. (Exercício/Tipo/Estilo gone)
                # [v2.2.2.0] U6 — the futures' own MÊS column rides
                # right after Vencimento (PETROQ26 → ago/26 — the
                # month-code letter the ticker itself carries); every
                # read after it shifts one cell.
                # [1.0.0.23] the EMPRESA column is gone (the user's
                # ask) — the last cell is the Vol. R$ now.
                self.assertEqual(r0[5]["text"], "ago/26")  # Mês (Q26)
                self.assertEqual(r0[6], "PETR4")  # ativo-objeto (Asst)
                # [v2.2.1.2] the Negociação split — Início/Fim on their
                # own (the user's ask), the 31/12/9999 sentinel '—'
                self.assertEqual(r0[8], "02/01/2026")   # Início
                self.assertEqual(r0[9], "21/08/2026")   # Fim
                self.assertEqual(r0[10]["text"], "39,10")  # Último
                self.assertEqual(r0[11]["text"], "1,69%")   # Osc.
                self.assertEqual(r0[12]["text"], "150.000.000")  # Vol. R$
                self.assertTrue(r0[10].get("price"))       # the palette
                # [1.0.0.23] THE WIDGETS ARE GONE — the five catalog
                # subtabs carry NO KPI row (the user's ask: "useless
                # widget for all of those tabs — you can remove them
                # all"); the tables own the story.
                self.assertEqual(sf["kpis"], [])
                # the WARRANT's dot-decimal exercise price read (the
                # 100× bug — deepseek #2) left the table with the
                # [v2.2.1.10] Exercício removal; the money parser's
                # own roundtrip test owns the contract now
                wa = xs._subtab("PETR4", "warrants")
                # the Categoria cell paints the vocabulary pill now
                # ([v2.2.1.10] "add color scheme to categoria")
                self.assertEqual(
                    wa["sections"][0]["rows"][0][2]["text"], "WARRANT")
                self.assertTrue(
                    wa["sections"][0]["rows"][0][2].get("pill"))
                # the RIGHTS subscriptions: the Classe column names
                # the event's own ticker + the rows deduplicate
                # ([v2.2.1.2] the Classe is a {text, pill} cell and the
                # período split into Início/Fim columns)
                subs = xs._subscriptions_for("BBDC3")
                self.assertEqual(len(subs), 6)  # 3 classes × 2 events
                self.assertEqual({r[0]["text"] for r in subs},
                                 {"BBDC3", "BBDC4", "BBDC11"})
                self.assertEqual(subs[0][6], "06/08/2026")   # Neg. início
                self.assertEqual(subs[0][7], "01/09/2026")   # Neg. fim
                self.assertEqual(subs[0][8]["text"],
                                 "BRBBDCACNOR1")  # ISIN emitido
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_fail_open_on_a_missing_root(self):
        import shutil
        import tempfile
        from webui.services.extra.extra import ExtraService
        td = Path(tempfile.mkdtemp())
        os.environ["WEBUI_DATA_ROOT"] = str(td / "definitely-missing")
        try:
            xs = ExtraService()
            caps = xs.capabilities("PETR4")
            self.assertIsNone(caps["any"])
            self.assertFalse(caps["db_ok"])
        finally:
            os.environ.pop("WEBUI_DATA_ROOT", None)
            shutil.rmtree(td, ignore_errors=True)


class TestTheV2212Round(unittest.TestCase):
    """[v2.2.1.2] THE EXTRA-COMPACT + SIM-FLOW + Z-DECEMBER + REVIEW-8
    ROUND — the user's asks (the Compras − Vendas totals, the Δ-less
    header, the widget's every-scope selector, the Início/Fim split,
    the with-quote filter, the sortable tables, the MAIN-ticker links,
    the calm Ticker/ISIN palette, the subscriptions' ISIN-family
    fallback) and the review fences (the Z month code, the exact-root
    remainder, the D/E suffixes, the thousands rule, the atomic
    full-snapshot replace, the strike-retry cooldown, the scan-memo
    freshness)."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.TK = _read("webui/services/mercado/tickers.py")
        cls.VIEWS = _read("webui/services/carteira/portfolio_views.py")
        cls.JS = WEBUI_JS
        cls.SYNC = _read("data_sources/b3/api/sync_engine.py")
        cls.DQ = _read("data_sources/b3/cotahist/derivatives_query.py")
        cls.VOCAB = _read("skills/_colors/vocab.py")

    def test_the_z_december_and_the_exact_root_fence(self):
        """The user's own B3 month table (Janeiro F … Dezembro Z) — Z
        joins the fence, and the futures branch tests the EXACT
        remainder (ONE class letter + month + YY after the known
        root), never a raw startswith."""
        from webui.services.extra.extra import _FUT_REST, _FUT_SHAPE, _norm_root, \
            _row_in_root
        # Z (December) matches the shape now (openai's find)
        self.assertTrue(_FUT_SHAPE.match("ABEVOZ26"))
        self.assertEqual(_norm_root("ABEVOZ26"), "ABEV")
        # the EXACT-ROOT remainder — PETR + OQ26 is Petrobras' own ON
        # future (accepted); PETROOQ26 is the PETRO issuer's own
        # future (a 5-letter root whose ticker merely STARTS WITH PETR
        # — the old startswith let it ride issuer PETR)
        self.assertTrue(_FUT_REST.match("OQ26"))
        self.assertFalse(_FUT_REST.match("OOQ26"))
        r = {"TckrSymb": "PETROQ26", "UndrlygTckrSymb1": "", "Asst": ""}
        self.assertTrue(_row_in_root(r, "PETR"))
        r2 = {"TckrSymb": "PETROOQ26", "UndrlygTckrSymb1": "", "Asst": ""}
        self.assertFalse(_row_in_root(r2, "PETR"))
        # the PETRAB1 impostor still never rides
        r3 = {"TckrSymb": "PETRAB1", "UndrlygTckrSymb1": "", "Asst": ""}
        self.assertFalse(_row_in_root(r3, "PETR"))

    def test_the_d_and_e_suffixes(self):
        """deepseek #1 — a rights ticker's own D (direito) suffix never
        stopped the fence before: PETR4D's root stays PETR now."""
        from webui.services.extra.extra import _norm_root
        self.assertEqual(_norm_root("PETR4D"), "PETR")
        self.assertEqual(_norm_root("PETR11E"), "PETR")
        self.assertEqual(_norm_root("AGXY3M"), "AGXY")

    def test_the_currency_thousands_rule(self):
        """deepseek #4/openai — a single dot with exactly 3 digits after
        on a CURRENCY field reads PT-BR thousands ('1.234' → 1234);
        the plain numeric-first read stays for volumes/percentages."""
        from webui.services.extra.extra import _br_float, _money_br
        self.assertEqual(_br_float("1.234", thousands=True), 1234.0)
        self.assertEqual(_br_float("1.234"), 1.234)
        self.assertEqual(_br_float("26.00"), 26.0)
        self.assertEqual(_money_br("1.234"), "R$ 1.234,00")
        self.assertEqual(_money_br("26,00"), "R$ 26,00")

    def test_the_calm_palette(self):
        """The user's report ("solor scheme for Ticker and ISIN are
        strange for all extra pages") — the ISIN paints ONLY on a known
        type code, and the ticker pill keys the ISSUER ROOT (one hue
        per family)."""
        from skills._colors.vocab import (isin_type_color_known,
                                          isin_type_color,
                                          issuer_root_color)
        self.assertIsNone(isin_type_color_known("BRABEV380038"))
        self.assertIsNone(isin_type_color_known("BRABCBR21PR7"))
        self.assertIsNotNone(isin_type_color_known("BRABEVACNOR2"))
        # the plain variant keeps its fallback (other callers)
        self.assertTrue(isin_type_color("BRABEV380038").startswith("#"))
        self.assertEqual(issuer_root_color("ABEVOQ26"),
                         issuer_root_color("ABEV3"))
        self.assertEqual(issuer_root_color("ITUBPU26"),
                         issuer_root_color("ITUB4"))

    def test_the_totals_strip_reads_the_flow(self):
        """The user's ask — 'instead of Σ Δ Lucro realizado i want the
        difference between compras e vendas': the totals gain
        flow_br and BOTH surfaces render the flow.
        [v2.2.1.3] the label reads "Resultado" (the user's ask — the
        short bottom-line read; the tooltip keeps the math); the Δ
        left the table header.
        [v2.2.2.5] THE DIRECTION FLIPS (the user's ask: "atm its
        compras - vendas, i want vendas - compras"): the flow reads
        Σ VENDAS − Σ COMPRAS, and the Resultado HIDES when the
        simulation doesn't carry BOTH sides."""
        self.assertIn('"flow_br": _brl2(sells_total - buys_total),',
                      self.VIEWS)
        self.assertIn("Resultado: <b>", self.JS)
        self.assertIn(
            "O resultado líquido das operações simuladas"
            " (Σ vendas − Σ compras", self.JS)
        # the both-sides gate: the Resultado only renders when the sim
        # carries buys AND sells (the user's hide ask)
        self.assertIn("var hasBuy = (j.trades || []).some", self.JS)
        self.assertIn("hasBuy && hasSell", self.JS)
        self.assertNotIn("Compras − Vendas: <b>", self.JS)
        self.assertNotIn("Σ Δ Lucro realizado: <b>", self.JS)
        self.assertIn('<th class="th-num">Lucro realizado</th>', self.JS)
        self.assertNotIn("Δ Lucro realizado</th>", self.JS)

    def test_the_widget_offers_every_scope(self):
        """The user's reports — 'i still cant load from widged the saved
        ⭐' (the Carteira saves under user:{id} too) and 'i see another
        user, that i have not ⭐ any wallet': the selector offers
        'todas' + every scope with saved ops (the 👤 user slots named)
        + the ⭐ accounts ONLY, and the payload carries the users."""
        self.assertIn("function _cartSimScopesWithOps()", self.JS)
        self.assertIn("if (k.indexOf('user:') !== 0) return;", self.JS)
        self.assertIn(">👤 ' +", self.JS)
        self.assertIn("if (a.watch) offered['account:' + a.id] = true;",
                      self.JS)
        self.assertIn('"user_name": str(usr.get("name") or ""),',
                      _read("webui/services/painel/home.py"))
        self.assertIn('card["users"] = sorted(users_out',
                      _read("webui/services/painel/home.py"))

    def test_the_stale_result_badge(self):
        """openai #2 — an EDIT kept the old result with a fresh-looking
        savedAt; the fingerprint now marks the read desatualizado.
        [v2.2.1.4] the stale rule grew the LEGACY-UNKNOWN branch (openai
        #8B): a result WITHOUT a fingerprint (a pre-fp slot) is stale
        too — the old truthiness check read it as fresh."""
        self.assertIn("function _cartSimFp(rows)", self.JS)
        self.assertIn("slot.stale = !!slot.result &&", self.JS)
        self.assertIn(
            "String(slot.fp || '') !== _cartSimFp(slot.rows)", self.JS)
        self.assertIn("cart-sim-stale", self.JS)
        self.assertIn("function _cartSimNormResult(j)", self.JS)
        # openai #3 — the request saves the ROWS SNAPSHOT, never the
        # live rows an edit could change mid-flight
        self.assertIn("var rowsSnap = _cartSimNormRows(st.simRows)",
                      self.JS)
        self.assertIn("_cartSimSet(scope, rowsSnap, res.j);", self.JS)
        # [v2.2.1.4] openai #8A — the COMMIT FENCE: the request-time
        # fingerprint rides the closure and a mid-flight edit
        # discards the late answer (never a lost update).
        self.assertIn("var rowsFp = _cartSimFp(rowsSnap);", self.JS)
        self.assertIn(
            "'As operações mudaram durante a simulação", self.JS)
        # openai #8C — the cross-tab storage event invalidates BOTH
        # hosts' pending work (the reload was never a fence before)
        self.assertIn("window.__bumpSimGenShared = bumpSimGen;", self.JS)
        # openai #4 — the 20-row cap at the ➕ button
        self.assertIn("Limite de 20 operações por simulação.", self.JS)
        # openai #8 — the cross-tab store reload
        self.assertIn("if (!e || e.key !== _CART_SIM_KEY) return;",
                      self.JS)

    def test_the_composite_group_and_the_fresh_memo(self):
        """openai #1/#8 — the composite GROUP key (TckrSymb + SgmtNm +
        MktNm) and openai #3 — the scan memo gains the TTL + the
        instruments mtime (a sync re-answers, never waits a restart)."""
        self.assertIn('_SCAN_TTL = 300.0', self.EXTRA)
        self.assertIn('def _instruments_mtime()', self.EXTRA)
        self.assertIn('and hit[2] == self._instruments_mtime()',
                      self.EXTRA)
        # the _CAPS_MEMO rides the data-root signature (pages.py)
        self.assertIn('_CAPS_MEMO: dict[str, tuple[float, str, dict[str, bool]]]',
                      _read("webui/routes/pages.py"))

    def test_the_atomic_full_snapshot_replace(self):
        """deepseek #3/openai — the full-snapshot replace requires a
        FINAL non-empty file first (a header-only or Parcial-status
        file never wipes the catalog), and the DELETE + INSERT land in
        ONE transaction with a rollback on failure."""
        self.assertIn('if file_status != "Final" or not rows:',
                      self.SYNC)
        self.assertIn("previous snapshot ", self.SYNC)
        # [1.0.0.8+] the extraction into _upsert_table reindented the
        # pair one level (the 12-space pin was the pre-extraction body)
        self.assertIn("conn.executemany(insert_sql, batch)\n        conn.commit()",
                      self.SYNC)
        self.assertIn("conn.rollback()", self.SYNC)
        # the separate middle commit is GONE
        self.assertNotIn("conn.commit()  # close the DELETE transaction",
                         self.SYNC)

    def test_the_strike_retry_cooldown(self):
        """deepseek/openai — a permanently locked DB no longer retries
        the strike migration on EVERY options query (a 300s backoff
        per data root)."""
        self.assertIn("_STRIKE_MIGRATE_ATTEMPTED: dict[str, float] = {}",
                      self.DQ)
        self.assertIn("_STRIKE_MIGRATE_COOLDOWN = 300.0", self.DQ)
        self.assertIn("if last is not None and (now - last) < _STRIKE_MIGRATE_COOLDOWN:",
                      self.DQ)

    def test_the_trades_latest_fences(self):
        """deepseek #6/openai #4 — the latest row moves into SQL (a
        MAX(RptDt) join, not the fetch-every-history read), the
        block-lot fallback marks its via provenance, and the session
        date rides the entry.
        [v2.2.1.4] the strip grew D/E (deepseek P2 #3 — a rights lot
        PETR4D never found its base) and the same-day tie-break is the
        biggest financial volume (openai #9C)."""
        self.assertIn("MAX(RptDt) mx", self.EXTRA)
        self.assertIn('"via": via,', self.EXTRA)
        # [v2.2.1.5] openai 5.5 — the strip removes EXACTLY ONE suffix
        # (a suffix-stack never rode the via fallback).
        # [v2.2.1.6] openai 6.4 — the contract is "exactly one" for
        # every shape: PETR4D→PETR4 AND PETR4DD→PETR4D (the old
        # `t[-2].isdigit()` guard kept PETR4DD whole); the digit gate
        # rides the CALLER now.
        self.assertIn("def _strip_one_suffix(t: str) -> str:", self.EXTRA)
        self.assertIn('if len(t) >= 2 and t[-1] in "FMQDE":',
                      self.EXTRA)
        self.assertIn('"_d": d,', self.EXTRA)
        # the deterministic same-day tie-break (openai #9C) + the
        # stable secondary ordering (openai 5.4)
        self.assertIn("ORDER BY t.TckrSymb,", self.EXTRA)
        # [1.0.0.62] the COMMA-SAFE ranking keys (the shared-db
        # real-cast crash — the bare CAST left for _num_ord's
        # normalized expression: "11,25" answers 11.25 on BOTH
        # engines, never a PostgreSQL error)
        # [1.0.0.63] DESC NULLS LAST spelled out (deepseek P2-1: PG's
        # DESC default is NULLS FIRST, SQLite's NULLS LAST — the
        # explicit token makes the malformed/blank shapes land at the
        # same end on both engines)
        self.assertIn(
            '_num_ord("NtlFinVol", "t") + " DESC NULLS LAST,"',
            self.EXTRA)
        self.assertIn(
            '_num_ord("LastPric", "t") + " DESC NULLS LAST,"',
            self.EXTRA)
        self.assertIn(
            '_num_ord("TradQty", "t") + " DESC NULLS LAST,"',
            self.EXTRA)

    def test_the_subscriptions_isin_family_fallback(self):
        """The user's BBDC report ('this no longer shows at the company
        table for that company') — the root post-fence (PETRAB1 never
        rides PETR) + the ISIN-family fallback (events keyed by their
        class ISINs — BRBBDC… — still answer when the ticker path
        finds nothing)."""
        import tempfile
        from webui.services.extra.extra import ExtraService

        def _build(td: str, with_ticker_rows: bool) -> None:
            import sqlite3
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            c = sqlite3.connect(str(b3 / "dividends.db"))
            c.execute("""CREATE TABLE subscriptions (
                ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
                last_date_prior TEXT, percentage REAL, asset_issued TEXT,
                price_unit REAL, subscription_date TEXT,
                trading_period TEXT, remarks TEXT)""")
            if with_ticker_rows:
                # the ticker path: the issuer's own classes + a sibling
                # impostor (PETRAB1-style)
                for tk in ("PETR3", "PETR4"):
                    c.execute(
                        "INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (tk, "ESUB", "BRPETRACNOR9", "2026-07-29",
                         "2026-08-04", 5.72, "BRPETRACNOR9", 38.0,
                         "2026-09-04", "2026-08-06 a 2026-09-01", ""))
                c.execute(
                    "INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ("PETRAB1", "ESUB", "BRPETRAB1", "2026-07-29", "", 1.0,
                     "BRPETRAB1", 1.0, "", "31/12/9999 a 31/12/9999", ""))
            else:
                # the ISIN path: the only event keyed under a ticker the
                # root LIKE never finds — the class ISIN still owns it
                c.execute(
                    "INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    ("OUTRO-EMISSOR", "ESUB", "BRPETRACNPR4", "2015-12-17",
                     "2015-12-22", 10.0, "BRPETRACNPR4", 22.0, "2016-01-10",
                     "04/05/2026 a 28/05/2026", ""))
            c.commit()
            c.close()

        # PHASE 1 — the ticker path: the fence keeps the issuer's own
        # classes and the PETRAB1 impostor never rides
        with tempfile.TemporaryDirectory() as td:
            _build(td, with_ticker_rows=True)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                subs = xs._subscriptions_for("PETR4")
                self.assertEqual({r[0]["text"] for r in subs},
                                 {"PETR3", "PETR4"})
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)
        # PHASE 2 — the ticker path finds NOTHING: the ISIN-family
        # fallback answers the class-ISIN-keyed event
        with tempfile.TemporaryDirectory() as td:
            _build(td, with_ticker_rows=False)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                subs = xs._subscriptions_for("PETR4")
                self.assertEqual(len(subs), 1)
                self.assertEqual(subs[0][0]["text"], "OUTRO-EMISSOR")
                self.assertEqual(subs[0][8]["text"], "BRPETRACNPR4")
                self.assertEqual(subs[0][6], "04/05/2026")  # início
                self.assertEqual(subs[0][7], "28/05/2026")  # fim
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_main_ticker_map(self):
        """The user's ask ('after Empresa we should try to link to the
        real company MAIN Ticker') — the share-like universe builds
        issuer-root → the company's own listed tickers (ON/PN/UNIT/
        FUNDS/BDR, ordered by the numeric suffix: ABEV3 · ITUB3+ITUB4
        · KLBN3/4/11 · AURA33)."""
        self.assertIn("mains_by_root: dict[str, list[str]] = {}", self.TK)
        self.assertIn('"mains": mains,', self.TK)
        self.assertIn('main_ctgy = {"SHARES", "COMMON EQUITIES", "UNIT", "FUNDS",',
                      self.TK)

    def test_the_with_quote_filter_payload(self):
        """The user's ask — 'only display the entries that has data in
        Último / Osc. / Vol. (R$) columns - but also say total of
        entries': every row carries has_own_quote (a via fallback —
        the ativo-objeto's price on a block lot — does NOT count) and
        the payload names the quoted count.
        [v2.2.1.5] openai 5.3 — an own quote now ALSO requires at
        least one meaningful field (last · osc · vol): an all-NULL
        direct record is not 'negotiated'."""
        self.assertIn('"has_own_quote": bool(tr) and not tr.get("via") and any(',
                      self.TK)
        self.assertIn('tr.get(k) is not None for k in ("last", "osc", "vol"))',
                      self.TK)
        self.assertIn('"quote_via": bool(tr.get("via")),', self.TK)
        self.assertIn('out["quoted"] = sum(1 for r in out["rows"]',
                      self.TK)


class TestTheV2213Round(unittest.TestCase):
    """[v2.2.1.3] THE WATCH-ON-CARTEIRA + SIM-DOUBLE-PREFIX +
    TERMO/AFTER-HOURS + INDICATOR-GROUPS ROUND — the user's asks: the
    🔎 Tickers Observados table below the Carteira's grids (the same
    ⭐ surface the Painel owns), the ⚙️ Observados & Cadastro organized
    as sub-tabs with the new 🧱 Colunas da tabela manager, the 🧪
    widget's saved-data display fix (the double-prefix bug), the 🧮
    Termo (derivatives.db — EQUITY FORWARD) and 🌙 After Hours
    (after_hours.db) Extra subtabs, and the Financeiro's interactive
    indicator-trend groups."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.NAV = _read("webui/nav.py")
        cls.REG = _read("webui/adapters/registry.py")
        cls.TPL = _read("webui/templates/partials/tab_extra.html")
        cls.JS = WEBUI_JS
        cls.CSS = _read("webui/static/css/app.css")

    # ── the sim widget's dead-select fix (the user's bug) ────────────
    def test_the_widget_select_works_from_the_empty_state(self):
        """The user's bug — the widget selected the account ('⭐ Jésus ·
        350417-4 (8 ativos · 5 ops salvas)') but never displayed the
        saved data. THE ROOT CAUSE: the account select RENDERED inside
        the empty state but its change listener attached only at the
        render function's tail — AFTER the `!rows.length` early return
        — so the pick was dead. The wiring (_hsWireSimBody) now runs on
        EVERY render path."""
        # the shared wiring helper
        self.assertIn("function _hsWireSimBody(cardData)", self.JS)
        # and the wiring call before the empty state's early return
        empty_idx = self.JS.find("Nenhuma simulação salva ")
        assert empty_idx > 0
        ret_idx = self.JS.find("return;", empty_idx)
        wire_idx = self.JS.find("_hsWireSimBody(cardData);", empty_idx)
        assert 0 < wire_idx < ret_idx
        # the handler normalizes full scope keys (the account options
        # carry the BARE id and gain the prefix)
        self.assertIn(
            "(v === 'all' || v.indexOf('user:') === 0 ||"
            "\n                     v.indexOf('account:') === 0) ? v"
            " : 'account:' + v", self.JS)

    # ── the ⭐ watch table on the Carteira page ──────────────────────
    def test_the_watch_box_below_the_grids(self):
        """The user's ask ('add the Tickers Observados widget from the
        Painel below the grid on the Carteira page'): the users wall
        (L0), the empty state, and the user page (L1) all carry the
        #cart-watch-box container + loadCartWatch(); the L2 account
        page keeps its own book-only read (no container)."""
        # the container + the loader on BOTH surfaces
        self.assertIn("'<div id=\"cart-watch-box\" class=\"cart-watch-below\">"
                      "</div>';", self.JS)
        self.assertIn("loadCartWatch();", self.JS)
        # the shared surface-agnostic pair (the Painel's own box reads
        # the same builder/wiring)
        self.assertIn("function watchTableBoxHtml(d, cols, manageBtnHtml)",
                      self.JS)
        self.assertIn("function wireWatchTable(box, d, rerender)", self.JS)
        # the surface-aware repaint (the lazy fundamentals land on the
        # table the user is actually looking at)
        self.assertIn("(WATCH_WIDGET.reRender || renderPortfolioWidget)",
                      self.JS)
        # the account page renders its OWN body (no watch container —
        # the carteira's renderAccountPage has no cart-watch-box line
        # between the view pills and the notas registry)
        acc_idx = self.JS.find("function renderAccountPage()")
        self.assertGreaterEqual(acc_idx, 0)
        nxt = self.JS.find("function ", acc_idx + 10)
        self.assertNotIn('cart-watch-box', self.JS[acc_idx:nxt])

    def test_the_cols_manager_subtabs(self):
        """The user's ask — the ⚙️ section's management items organized
        as sub-tabs: ⭐ Observados · 📇 Cadastro · 🧱 Colunas (the NEW
        one — the same home.watch_columns list the Painel's ⚙️ owns) ·
        💾 Backup."""
        # the sub-tab bar + the four tabs
        self.assertIn("data-assets-tab=", self.JS)
        for tab in ("'watch'", "'cadastro'", "'cols'", "'backup'"):
            self.assertIn(tab, self.JS)
        # the column manager's own wiring (the immediate-save flow)
        self.assertIn("'home.watch_columns': cols", self.JS)
        self.assertIn("data-cw-up=", self.JS)
        self.assertIn("data-cw-down=", self.JS)
        self.assertIn("data-cw-show=", self.JS)
        # the deep link (the ⭐ table's own Gerenciar button)
        self.assertIn("window.__cartAssetsOpenSub = function(sub)", self.JS)

    # ── the Termo + After Hours Extra subtabs ─────────────────────────
    def test_the_termo_and_after_hours_registry(self):
        """The user's ask — the two new Extra subtabs registered + in
        the nav + in the template (the generic /sections/extra:<sub>
        dispatch)."""
        self.assertIn('register("extra:termo"', self.REG)
        self.assertIn('register("extra:after_hours"', self.REG)
        self.assertIn('{"id": "termo", "slug": "termo", "label": "Termo"}',
                      self.NAV)
        self.assertIn('{"id": "after_hours", "slug": "after-hours",'
                      ' "label": "After Hours"}', self.NAV)
        self.assertIn("id=\"tab-extra-termo\"", self.TPL)
        self.assertIn("id=\"tab-extra-after_hours\"", self.TPL)
        self.assertIn("🧮 Termo</a>", self.TPL)
        self.assertIn("🌙 After Hours</a>", self.TPL)

    def test_the_termo_read(self):
        """The EQUITY FORWARD read — derivatives.db (the same source
        the Opções tab reads): the Asst ownership fence, the
        per-class symbol ({CLASS}T), the OI/quantidade/valor/preço
        columns, and the fail-open empty when the DB is absent."""
        from webui.services.extra.extra import ExtraService
        svc = ExtraService()
        # the honest empty (no derivatives rows for an unknown root)
        res = svc.termo("ZZZZ9")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["sections"]), 1)
        self.assertEqual(len(res["sections"][0]["rows"]), 0)
        # the code contracts (the fence + the per-share price)
        self.assertIn('" WHERE (SgmtNm = \'EQUITY FORWARD\''
                      " OR SgmtNm = 'FORWARD')\"", self.EXTRA)
        self.assertIn('if asst and asst != root:', self.EXTRA)
        self.assertIn('val / qty', self.EXTRA)

    def test_the_after_hours_read(self):
        """The after-market read — after_hours.db (the same schema as
        trades): the OWN-TICKER fence ([v2.2.1.11] the user's rule:
        "only the same ticker as the company so no place for AXIA7 in
        link for AXIA3" — a sibling class, a fraction or a termo never
        rides the page), the latest-session KPIs, and the fail-open
        empty."""
        from webui.services.extra.extra import ExtraService
        svc = ExtraService()
        res = svc.after_hours("ZZZZ9")
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["sections"][0]["rows"]), 0)
        # the fence — the page's own ticker only
        self.assertIn("if t != tk:", self.EXTRA)

    def test_the_capabilities_probes_light_the_tab(self):
        """A company with no extra INSTRUMENTS can still own term
        contracts and/or after-hours trades — both probes ride
        capabilities() (fail-open: a missing DB answers True, never
        a false 'no data'). [v2.2.1.11] the probes read the PAGE'S OWN
        class contract now (tk+'T' for the termo · the exact ticker
        for after-hours) — the tab lights exactly when the page's own
        table owns rows."""
        self.assertIn('caps["termo"] = True   # unknown — the fail-open read',
                      self.EXTRA)
        self.assertIn('caps["after_hours"] = True'
                      "   # unknown — the fail-open read", self.EXTRA)
        self.assertIn("caps[\"termo\"] = hit is not None", self.EXTRA)
        self.assertIn('" AND TckrSymb = ?"\n                    " LIMIT 1",'
                      " (tk + \"T\",)).fetchone()", self.EXTRA)
        self.assertIn('" WHERE TckrSymb = ? LIMIT 1", (tk,)).fetchone()',
                      self.EXTRA)

    # ── the interactive indicator-trend groups (the Financeiro tab) ──
    def test_the_indicator_trend_groups(self):
        """The user's ask ('add charts showing the data changing over
        time on the companies pages') — the Indicadores na Trajetória
        card's three pill groups: 📈 Rentabilidade (ROE · ROA · Giro) ·
        💰 Margens (Bruta · EBITDA · EBIT · Líquida) · ⚖️ Alavancagem
        (D/E bruta · D/E líquida · Payout), one client-side click, no
        refetch (the annual payload already carries every ratio)."""
        self.assertIn("_FIN_RATIO_GROUPS = {", self.JS)
        for g in ("rent:", "margens:", "alav:"):
            self.assertIn("  " + g, self.JS)
        for line in ("ROE (%)", "ROA (%)", "Margem Bruta (%)",
                     "Margem EBITDA (%)", "Margem Líquida (%)",
                     "D/E bruta (%)", "D/E líquida (%)", "Payout (%)"):
            self.assertIn(f"label: '{line}'", self.JS)
        # the pill switcher + the payload-first ratio read
        self.assertIn("function initFinRatioPills(tab)", self.JS)
        self.assertIn("function _finRatioOf(p, key, fallback)", self.JS)
        # the pills render in the card header
        self.assertIn("data-fratio=\"rent\"", self.JS)
        self.assertIn("data-fratio=\"margens\"", self.JS)
        self.assertIn("data-fratio=\"alav\"", self.JS)

    # ── the round's UI reads ──────────────────────────────────────────
    def test_the_round_ui_reads(self):
        """The 🚫 delete-op icon (never an error-state ❌), the
        'Resultado' totals label, the +20% panel width, and the
        watch-below CSS."""
        self.assertIn('" title="🚫 Remover esta operação">🚫</button>',
                      self.JS)
        self.assertIn("Resultado: <b>", self.JS)
        self.assertIn("width: min(778px, 100vw);", self.CSS)
        self.assertIn(".cart-watch-below:not(:empty) { margin-top:",
                      self.CSS)


if __name__ == "__main__":
    unittest.main()


class TestTheV2215TermoFences(unittest.TestCase):
    """The review's termo fixes — the T-shape fence (a forward symbol
    is root + class digits + 'T', enforced now, not just documented)
    and the (symbol × session) dedup (the badge's count and the
    rendered rows agree; the history/chart sums never double-count)."""

    def test_the_t_shape_fence_and_dedup(self):
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            c = sqlite3.connect(str(b3 / "derivatives.db"))
            c.execute("""CREATE TABLE derivatives (
                TckrSymb TEXT, Asst TEXT, RptDt TEXT, OpnIntrst REAL,
                CurQty REAL, FwdPric REAL, SgmtNm TEXT)""")
            # the honest PETR4 forward — two sessions
            for d, oi, qty, val in (("2026-12-10", 100.0, 1000.0, 11500.0),
                                    ("2026-12-11", 110.0, 1000.0, 11600.0)):
                c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)",
                          ("PETR4T", "PETR", d, oi, qty, val,
                           "EQUITY FORWARD"))
            # the DUPLICATE (same symbol, same session, smaller OI) —
            # dedup keeps the biggest OI (the badge/rows agreement)
            c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)",
                      ("PETR4T", "PETR", "2026-12-11", 5.0, 10.0, 110.0,
                       "EQUITY FORWARD"))
            # the NON-T imposter inside the segment (openai 3.2 — the
            # fence must reject it, the old comment promised it would)
            c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)",
                      ("PETR4", "PETR", "2026-12-11", 999.0, 10.0, 9999.0,
                       "EQUITY FORWARD"))
            # the suffix impostor (root + letters + T, no class digits)
            c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)",
                      ("PETRXT", "PETR", "2026-12-11", 500.0, 10.0, 5000.0,
                       "EQUITY FORWARD"))
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("PETR4")
                # one symbol survived — the honest forward, the
                # impostors (PETR4 · PETRXT) never rode the read
                kpi_txt = {k["value"] for k in out["kpis"]}
                self.assertEqual(out["status"], "ok")
                snap = out["sections"][0]["rows"]
                self.assertEqual(len(snap), 1)
                self.assertEqual(snap[0][0]["text"], "PETR4T")
                # the latest session's OI (the dedup kept the biggest)
                # [v2.2.1.10] the snapshot table grew the
                # Segmento/Categoria/Mercado columns before Pregão/OI
                # (the user's ask) — OI now sits at index 6.
                self.assertEqual(snap[0][6], "110")
                self.assertEqual(snap[0][0]["text"], "PETR4T")
                # [v2.2.1.12] THE CHARTS FIRST (the user's ask:
                # "move charts … before the table Histórico por
                # pregão") — the sections read: snapshot table · the
                # per-class chart pair · the Histórico table LAST.
                # [1.0.0.14] THE TITLE DROPS THE TICKER (the user's
                # consistency ask: "also remove PETR4T — ") — the
                # class symbol rides the chart's DESCRIPTION now.
                titles = [s.get("title") for s in out["sections"]]
                self.assertEqual(titles[1], "Ações × Cotação × PM")
                self.assertEqual(titles[-1], "Histórico por pregão")
                # the history table: 2 sessions, not 3 (the duplicate
                # collapsed)
                hist = out["sections"][-1]["rows"]
                self.assertEqual(len(hist), 2)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.6] THE REVIEW-11 ROUND — openai/deepseek's fences: the
# own-quote predicate without qty, the (oi, qty, val) termo tie-break,
# the zero-session chart note, and the ISIN fence's three catalog states.
# ══════════════════════════════════════════════════════════════════════════

class TestTheV2216Round(unittest.TestCase):
    """The round's contracts (source pins + the behavioral state-3)."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = Path("webui/services/extra/extra.py").read_text(
            encoding="utf-8")

    def test_the_own_quote_predicate_drops_qty(self):
        """openai 6.4 — the DISPLAY fields are Último · Osc. % · Vol.
        R$; a row with ONLY TradQty answered 'negotiated' while every
        displayed column read '—'.
        [1.0.0.23] THE PREDICATE ITSELF IS GONE — it fed the
        "Negociados (último pregão)" KPI, and the widgets are gone
        from every catalog subtab (the user's ask: "useless widget for
        all of those tabs — you can remove them all"); the display
        columns' own '—' cells are the honest read now."""
        self.assertNotIn('for k in ("last", "osc", "vol")',
                         self.EXTRA)
        self.assertNotIn('for k in ("last", "osc", "vol", "qty")',
                         self.EXTRA)
        self.assertNotIn('"Negociados (último pregão)"', self.EXTRA)

    def test_the_termo_dedup_deterministic_tie_break(self):
        """openai 6.3 — equal-OI duplicate rows answer a stable row
        (the (oi, qty, valor) tuple; a full tie is two identical rows
        and either wins). [v2.2.1.12] openai 6 — the rule lives in the
        ONE shared _termo_rank + _keep_ranked pair (the company read,
        the market table and the market chart ride them; never three
        drift-prone copies)."""
        self.assertIn("def _termo_rank(oi: float, qty: float, "
                      "val: float | None)", self.EXTRA)
        self.assertIn("def _keep_ranked(best: dict, key, rank, payload)",
                      self.EXTRA)
        self.assertIn('float(val) if val is not None else float("-inf")',
                      self.EXTRA)
        self.assertIn("if cur is None or rank > cur[0]:", self.EXTRA)
        self.assertIn('_keep_ranked(best, (sym, r["d"]),', self.EXTRA)
        self.assertIn('_termo_rank(r["oi"], r["qty"], r["val"]), r)',
                      self.EXTRA)

    def test_the_strip_one_suffix_contract(self):
        """The stated vector — PETR4D→PETR4 AND PETR4DD→PETR4D (never
        a stack): the strip removes exactly ONE trailing suffix char,
        the caller's digit gate owns the quote-base eligibility."""
        self.assertIn('if len(t) >= 2 and t[-1] in "FMQDE":', self.EXTRA)

    def test_the_zero_session_chart_note(self):
        """openai 6.6 — zero synced sessions answer their own sentence
        (the docstring promised it; the code returned None — the same
        silence as the error path).
        [1.0.0.23] THE CONTRACT-COMPLIANT EMPTY — the old
        ``chart_data: None`` violated the public-API chart shape (the
        user's own probe caught sections[2] of receipts/warrants);
        the empty state now answers the well-formed EMPTY chart
        (labels/datasets both empty — the client skips the canvas)."""
        import tempfile
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # a dividends.db with NO trades history and no trades.db:
            # the catalog rows exist, the history never synced
            import sqlite3
            c = sqlite3.connect(str(b3 / "dividends.db"))
            c.execute("CREATE TABLE subscriptions ("
                      "ticker TEXT, label TEXT, isin_code TEXT, "
                      "approved_on TEXT, last_date_prior TEXT, "
                      "percentage REAL, asset_issued TEXT, "
                      "price_unit REAL, subscription_date TEXT, "
                      "trading_period TEXT, remarks TEXT)")
            c.execute("INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      ("PETR4", "ESUB", "BRPETRACNOR9", "2026-07-29",
                       "2026-08-04", 5.72, "BRPETRACNOR9", 38.0,
                       "2026-09-04", "2026-08-06 a 2026-09-01", ""))
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                rows = [{"TckrSymb": "PETR4"}]
                out = xs._trades_history_chart(rows, {})
                self.assertIsNotNone(out)
                self.assertIn("Sem histórico sincronizado",
                              out["description"])
                # the well-formed EMPTY chart — never None
                self.assertIsInstance(out["chart_data"], dict)
                self.assertEqual(out["chart_data"]["type"], "line")
                self.assertEqual(out["chart_data"]["data"]["labels"], [])
                self.assertEqual(out["chart_data"]["data"]["datasets"], [])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_isin_fence_three_catalog_states(self):
        """openai 6.2 — a READABLE catalog whose family row set is
        empty (state 3) fails CLOSED for ISIN-keyed events: the old
        `_shape_ok = bool(fam_isins)` degraded to the shape fence on a
        live catalog, letting a well-formed sibling ISIN through."""
        import sqlite3
        import tempfile
        from webui.services.extra.extra import ExtraService

        def _build(td: str) -> None:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            # dividends.db — the ISIN-keyed event (a well-formed BRPETR
            # family ISIN under a foreign ticker)
            c = sqlite3.connect(str(b3 / "dividends.db"))
            c.execute("""CREATE TABLE subscriptions (
                ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
                last_date_prior TEXT, percentage REAL, asset_issued TEXT,
                price_unit REAL, subscription_date TEXT,
                trading_period TEXT, remarks TEXT)""")
            c.execute(
                "INSERT INTO subscriptions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("OUTRO-EMISSOR", "ESUB", "BRPETRACNPR4", "2015-12-17",
                 "2015-12-22", 10.0, "BRPETRACNPR4", 22.0, "2016-01-10",
                 "04/05/2026 a 28/05/2026", ""))
            # instruments.db — READABLE but WITHOUT the PETR family
            # (a populated catalog that never lists this family)
            ic = sqlite3.connect(str(b3 / "instruments.db"))
            ic.execute("CREATE TABLE instruments ("
                       "TckrSymb TEXT, isin TEXT)")
            ic.execute("INSERT INTO instruments VALUES (?, ?)",
                       ("VALE3", "BRVALEACNOR3"))
            ic.commit()
            ic.close()
            c.commit()
            c.close()

        with tempfile.TemporaryDirectory() as td:
            _build(td)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                # state 3 — the readable catalog is the authority and
                # the family is absent: the ISIN path answers NOTHING
                subs = xs._subscriptions_for("PETR4")
                self.assertEqual(subs, [])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.10] THE ROUND — the user's uploaded termo.png/termo 2.png (the
# two per-class charts), the company-Extra column set (categoria between
# segmento/mercado + the exercicio/tipo/estilo removal), the honest
# alert card, and the review fixes.
# ══════════════════════════════════════════════════════════════════════════

class TestTheV22110Round(unittest.TestCase):
    """The round's contracts — source pins + the term charts' own
    behavioral read against a synthetic derivatives + cotahist
    fixture."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = Path("webui/services/extra/extra.py").read_text(
            encoding="utf-8")
        cls.TK = Path("webui/services/mercado/tickers.py").read_text(
            encoding="utf-8")
        cls.JS = WEBUI_JS

    @staticmethod
    def _build_termo_root(tmp: Path) -> None:
        """A synthetic b3 root: derivatives.db (three sessions, one
        dup row, one non-T imposter) + cotahist.db (the class's à
        -vista closes for the same window)."""
        import sqlite3
        b3 = tmp / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(b3 / "derivatives.db"))
        c.execute("""CREATE TABLE derivatives (
            TckrSymb TEXT, SgmtNm TEXT, RptDt TEXT, Asst TEXT,
            OpnIntrst TEXT, VartnOpnIntrst TEXT, CvrdQty TEXT,
            TtlBlckdPos TEXT, UcvrdQty TEXT, TtlPos TEXT, BrrwrQty TEXT,
            LndrQty TEXT, FwdPric TEXT, ISIN TEXT, XprtnCd TEXT,
            DstrbtnId TEXT, CurQty TEXT, _ingested_at TEXT)""")
        # AXIA3T over three sessions — FwdPric is the TOTAL R$ value
        # (per-share = FwdPric ÷ CurQty)
        rows = [
            ("AXIA3T", "EQUITY FORWARD", "2026-11-26", "AXIA", "10",
             "", "", "", "", "", "", "", "260000,00", "", "", "",
             "10000", ""),
            ("AXIA3T", "EQUITY FORWARD", "2026-11-27", "AXIA", "12",
             "", "", "", "", "", "", "", "312500,00", "", "", "",
             "12500", ""),
            ("AXIA3T", "EQUITY FORWARD", "2026-11-28", "AXIA", "15",
             "", "", "", "", "", "", "", "385000,00", "", "", "",
             "14000", ""),
            # the (symbol, session) DUPLICATE — the dedup keeps the
            # biggest OI
            ("AXIA3T", "EQUITY FORWARD", "2026-11-28", "AXIA", "2",
             "", "", "", "", "", "", "", "1000,00", "", "", "",
             "1000", ""),
            # the NON-T imposter inside the segment — never rides the
            # read (openai 6: the fence is enforced now)
            ("AXIA3", "EQUITY FORWARD", "2026-11-28", "AXIA", "999",
             "", "", "", "", "", "", "", "999999,00", "", "", "",
             "9999", ""),
        ]
        c.executemany("INSERT INTO derivatives VALUES (" + ",".join(
            "?" * 18) + ")", rows)
        c.commit()
        c.close()
        # cotahist.db — the class's à-vista closes (market_type 10)
        c = sqlite3.connect(str(b3 / "cotahist.db"))
        c.execute("""CREATE TABLE cotahist (
            id INTEGER PRIMARY KEY AUTOINCREMENT, regtype TEXT,
            refdate TEXT NOT NULL, symbol TEXT NOT NULL, bdi_code INTEGER,
            market_type INTEGER, corp_name TEXT, spec_code TEXT,
            days_settle INTEGER, currency TEXT, open REAL, high REAL,
            low REAL, average REAL, close REAL, best_bid REAL,
            best_ask REAL, trade_count INTEGER, contracts INTEGER,
            volume REAL, strike REAL, strike_adj TEXT, maturity TEXT,
            lot_size INTEGER, strike_pts REAL, isin TEXT, dist_id INTEGER,
            _ingested_at TEXT)""")
        for d, close in (("2026-11-26", 25.0), ("2026-11-27", 24.6),
                         ("2026-11-28", 27.0)):
            c.execute(
                "INSERT INTO cotahist (refdate, symbol, market_type,"
                " close) VALUES (?,?,10,?)", (d, "AXIA3", close))
        c.commit()
        c.close()

    def test_the_company_extra_column_set(self):
        """The user's ask — CATEGORIA sits BETWEEN Segmento and Mercado
        and wears the vocabulary pill; Exercício/Tipo/Estilo are GONE
        from every company-Extra table (Vencimento stays)."""
        self.assertIn(
            'columns = ["Ticker", "Segmento", "Categoria", "Mercado",',
            self.EXTRA)
        # [v2.2.2.0] U6 — the futures' own Mês column rides after
        # Vencimento (the shared set keeps its shape for the rest)
        self.assertIn('(["Mês"] if _fut_cols else [])', self.EXTRA)
        self.assertIn(
            '                   "Vencimento"] + (["Mês"] if _fut_cols else []) +',
            self.EXTRA)
        self.assertNotIn('"Exercício", "Vencimento", "Tipo", "Estilo",',
                         self.EXTRA)
        # the Categoria pill paints (scty_ctgy_color)
        self.assertIn("scty_ctgy_color as _ctgy_color,", self.EXTRA)
        self.assertIn('_ctgy_color(r.get("SctyCtgyNm"))', self.EXTRA)

    def test_the_termo_charts_per_the_uploaded_images(self):
        """The user's two uploaded images: one PAIR of charts per class
        symbol — (A) Ações (eixo esq.) × Cotação + PM (eixo dir.), both
        lines the images' own colors; (B) Contratos (barras amarelas) ×
        Razão (ações ÷ contratos — [1.0.0.17] the price-ratio line made
        room for the user's own qnt ratio; the Paridade reference
        retired with the ratio it named). [1.0.0.19] THE VOCABULARY
        ROUND — (A)'s Ações (qtd) is a semi-transparent gray BAR now
        (was a line — the user's ask: "make ações (qtd) bar instead
        of line — pay attention to not obfuscate lines pm and
        cotação"; the price lines keep the lower orders, painting ON
        TOP), and (B)'s datasets read "Contratos (qtd)" / "Razão
        (ações ÷ contratos)" (the tables' own vocabulary — the OI
        columns wear Contratos (qtd) too)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            self._build_termo_root(Path(td))
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("AXIA3")
                charts = [s for s in out["sections"]
                          if s.get("type") == "chart"]
                self.assertEqual(len(charts), 2)
                # CHART A — the uploaded termo.png: Ações gray with
                # point markers, PM red, Cotação blue; y/y1 axes
                a = charts[0]["chart_data"]
                labels = [d["label"] for d in a["data"]["datasets"]]
                self.assertIn("Ações (qtd)", labels)
                self.assertIn("PM (R$)", labels)
                self.assertIn("Cotação (R$)", labels)
                ds = {d["label"]: d for d in a["data"]["datasets"]}
                self.assertEqual(ds["Ações (qtd)"]["borderColor"],
                                 "#a6a6a6")
                self.assertEqual(ds["Ações (qtd)"]["yAxisID"], "y")
                self.assertEqual(ds["PM (R$)"]["borderColor"], "#c00000")
                self.assertEqual(ds["Cotação (R$)"]["borderColor"],
                                 "#4472c4")
                self.assertEqual(ds["PM (R$)"]["yAxisID"], "y1")
                # [1.0.0.19] AÇÕES AS BARS (the user's ask: "make ações
                # (qtd) bar instead of line — pay attention to not
                # obfuscate lines pm and cotação"): the gray quantity
                # rides a semi-transparent BAR (alpha ~0.55) BEHIND the
                # price lines — Chart.js draws the LOWEST order LAST
                # (on top), so the lines own the lower orders (Cotação
                # 0 · PM 1) and the bar the higher (4): the 1.0.0.13
                # draw-order contract, now pinned on the Ações chart
                # too (the lending twin owns the same pins).
                self.assertEqual(ds["Ações (qtd)"]["type"], "bar")
                self.assertEqual(ds["Ações (qtd)"]["backgroundColor"],
                                 "#a6a6a68c")
                self.assertNotIn("tension", ds["Ações (qtd)"])
                self.assertEqual(ds["Ações (qtd)"]["order"], 4)
                self.assertEqual(ds["Cotação (R$)"]["order"], 0)
                self.assertEqual(ds["PM (R$)"]["order"], 1)
                self.assertLess(
                    max(ds["Cotação (R$)"]["order"],
                        ds["PM (R$)"]["order"]),
                    ds["Ações (qtd)"]["order"])
                # ISO date labels (the renderer's BR-format axis)
                self.assertEqual(a["data"]["labels"],
                                 ["2026-11-26", "2026-11-27",
                                  "2026-11-28"])
                # the dedup — the duplicate session never rides the
                # series (qty 10000 · 12500 · 14000, NOT 1000)
                self.assertEqual(ds["Ações (qtd)"]["data"],
                                 [10000.0, 12500.0, 14000.0])
                # the Cotação series reads cotahist's closes
                self.assertEqual(ds["Cotação (R$)"]["data"],
                                 [25.0, 24.6, 27.0])
                # CHART B — the uploaded termo 2.png: Contratos yellow
                # BARS + the [1.0.0.17] QNT RATIO green line (ações ÷
                # contratos — the user's ask: the price-ratio line
                # retired; the Paridade (10.000) reference retired with
                # it — 10.000 only meant parity of the price-ratio).
                # [1.0.0.19] the labels read "Contratos (qtd)" and
                # "Razão (ações ÷ contratos)" now.
                b = charts[1]["chart_data"]
                lb = [d["label"] for d in b["data"]["datasets"]]
                self.assertIn("Contratos (qtd)", lb)
                self.assertIn("Razão (ações ÷ contratos)", lb)
                self.assertNotIn("Paridade (10.000)", lb)
                self.assertNotIn("Ratio (PM ÷ Cotação × 10 mil)", lb)
                db_ = {d["label"]: d for d in b["data"]["datasets"]}
                self.assertEqual(db_["Contratos (qtd)"]["borderColor"],
                                 "#e8c33a")
                # [v2.2.1.12] THE CONTRATOS AS BARS (the user's ask:
                # "make contratos area into bars, still yellow") —
                # the dataset-level bar type rides the mixed-chart
                # contract; the yellow stays.
                self.assertEqual(db_["Contratos (qtd)"]["type"], "bar")
                self.assertEqual(db_["Contratos (qtd)"]["backgroundColor"],
                                 "#e8c33acc")
                self.assertNotIn("fill", db_["Contratos (qtd)"])
                # [1.0.0.13] THE DRAW-ORDER PINS (the user's report:
                # "Ratio line is too light in the contrast with yellow
                # bars — make opacity 100%"): Chart.js draws the LOWEST
                # order LAST (on top) — unpinned, the bars (dataset 0)
                # painted OVER the line; the Razão line (0) now paints
                # ABOVE the bars (2).
                # [1.0.0.14] THE SECOND PASS ON THE SAME REPORT (the
                # draw order alone still read "too light"): the line is
                # UNMISTAKABLY solid now — the brighter green #16a34a,
                # a full-opacity backgroundColor (the triangle points'
                # own fills), a 3px stroke and radius-2 points. No
                # alpha anywhere on the line.
                self.assertEqual(db_["Contratos (qtd)"]["order"], 2)
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["order"], 0)
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["borderColor"],
                    "#16a34a")
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["backgroundColor"],
                    "#16a34a")
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["borderWidth"],
                    3)
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["pointRadius"],
                    2)
                # the razão math: CurQty ÷ OpnIntrst per session
                # (10000÷10 = 1000.0 · 12500÷12 = 1041.67 ·
                # 14000÷15 = 933.33 — how many shares each open
                # contract carries)
                self.assertEqual(
                    db_["Razão (ações ÷ contratos)"]["data"],
                    [1000.0, 1041.67, 933.33])
                # the non-T imposter never rode anything (one symbol
                # only — the snapshot table says so)
                snap = out["sections"][0]
                self.assertEqual(
                    {r[0]["text"] for r in snap["rows"]}, {"AXIA3T"})
                # the snapshot table's vocabulary columns
                # ([1.0.0.19] the OI-quantity column reads "Contratos
                # (qtd)" now — the same vocabulary the chart bars own)
                self.assertEqual(
                    snap["columns"][-8:],
                    ["Segmento", "Categoria", "Mercado", "Pregão",
                     "Contratos (qtd)", "Qtd (ações)", "Valor (R$)",
                     "Preço/ação"])
                # [1.0.0.25] THE WIDGET ROW IS GONE (the user's own
                # single-tab verdict): the PM ÷ Cotação KPI left with it
                # — the premium lives in the chart's own read (the vão
                # between the PM and Cotação lines of the twin chart);
                # the 101,9% the card used to carry is the same
                # 27,5 ÷ 27,0 the two lines read
                self.assertEqual(out["kpis"], [])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_termo_t_fence_and_the_market_chart(self):
        """openai 6 — the tickers 🧮 Termo table's T-fence is ENFORCED
        (a non-T drift inside the segment never rides the table NOR the
        badge count) + the market evolution chart (the user's termo
        2.png kind: Σ Contratos × Σ Valor).
        [v2.2.1.11] openai 1/4/5 — the fence is the ONE shared term
        SHAPE rule (_is_termo_symbol: issuer root + class digits + T
        — a PETRAT drift never rides any surface), the market TABLE
        rides the same (symbol × session) dedup the chart owns, and
        the chart's winner reads the SAME (OI, qtd, valor) tuple the
        company read and the table ride."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            self._build_termo_root(Path(td))
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="termo")
                rows = out["rows"]
                self.assertEqual({r["ticker"] for r in rows},
                                 {"AXIA3T"})
                # one row per symbol (the dedup — the duplicate session
                # row never rides the table)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["oi"], 15.0)
                # the fence — the ONE shared shape validator, not a
                # bare endswith("T")
                self.assertIn("if not _is_termo_symbol(sym):", self.TK)
                self.assertIn(
                    "if not (d2 and sym2 and _is_termo_symbol(sym2)):",
                    self.TK)
                # the market chart — [1.0.0.70] the Σ Valor line
                # RETIRED for the FREE-FLOAT COMPOSITE (the user's
                # ask: "instead of Σ"): this rig carries no CVM
                # FRE/bridge leg, so the composite cannot ride and
                # the chart answers the Contratos bars alone (the
                # composite's own twin lives in the .70 pins with
                # the weights)
                self.assertIn('out["chart"] = {', self.TK)
                ch = out.get("chart") or {}
                # [1.0.0.63] CONTRATOS AS BARS (the user's ask) —
                # the yellow area became the company termo page's
                # own bar columns (order 4, behind the value line)
                self.assertEqual(ch.get("type"), "bar")
                lb = [d["label"] for d in ch["data"]["datasets"]]
                self.assertIn("Contratos (Σ qtd)", lb)
                self.assertNotIn("Valor (R$)", lb)
                dm = {d["label"]: d for d in ch["data"]["datasets"]}
                self.assertEqual(dm["Contratos (Σ qtd)"]["type"], "bar")
                # the dedup in the Σ — 2026-11-28's OI is 15 (the max),
                # never 15+2
                self.assertEqual(
                    dm["Contratos (Σ qtd)"]["data"],
                    [10.0, 12.0, 15.0])
                # the badge count fence — the SAME shared validator
                self.assertIn(
                    "if _is_termo_symbol(str(t or \"\")))", self.TK)
                # the client half — the chart card + the generic mount
                # [1.0.0.62→1.0.0.63] the MULTI-card renderer: one
                # canvas per payload chart (data.charts), the .62
                # single-card contract still the first card
                self.assertIn(
                    'id="tk-extra-src-chart-\' + cj', self.JS)
                self.assertIn("renderValChart(_cEl, _chList[idx].chart);",
                              self.JS)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


class TestTheV22111Round(unittest.TestCase):
    """The round's contracts — the user's list (the own-class termo ·
    the own-ticker after-hours · the block double entries · the
    F-free charts · the honest badge counts · the alerts sidebar) +
    the openai v2.2.1.10 review (the market dedup/tie-break/T-shape ·
    the RptDt join · the ratio guards)."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = Path("webui/services/extra/extra.py").read_text(
            encoding="utf-8")
        cls.TK = Path("webui/services/mercado/tickers.py").read_text(
            encoding="utf-8")

    # ── the fixtures ─────────────────────────────────────────────────
    @staticmethod
    def _derivatives(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "derivatives.db"))
        c.execute("""CREATE TABLE derivatives (
            TckrSymb TEXT, Asst TEXT, RptDt TEXT, OpnIntrst REAL,
            CurQty REAL, FwdPric REAL, SgmtNm TEXT)""")
        c.executemany("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)", rows)
        c.commit()
        c.close()

    @staticmethod
    def _cotahist(b3: Path, closes: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "cotahist.db"))
        c.execute("""CREATE TABLE cotahist (
            id INTEGER PRIMARY KEY AUTOINCREMENT, regtype TEXT,
            refdate TEXT NOT NULL, symbol TEXT NOT NULL, bdi_code INTEGER,
            market_type INTEGER, corp_name TEXT, spec_code TEXT,
            days_settle INTEGER, currency TEXT, open REAL, high REAL,
            low REAL, average REAL, close REAL, best_bid REAL,
            best_ask REAL, trade_count INTEGER, contracts INTEGER,
            volume REAL, strike REAL, strike_adj TEXT, maturity TEXT,
            lot_size INTEGER, strike_pts REAL, isin TEXT, dist_id INTEGER,
            _ingested_at TEXT)""")
        for sym, d, close in closes:
            c.execute(
                "INSERT INTO cotahist (refdate, symbol, market_type,"
                " close) VALUES (?,?,10,?)", (d, sym, close))
        c.commit()
        c.close()

    @staticmethod
    def _after_hours(b3: Path, rows: list[tuple]) -> None:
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

    @staticmethod
    def _instruments(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        cols = ["TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
                "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
                "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt"]
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (" + ",".join(cols) + ")")
        c.executemany("INSERT INTO instruments VALUES (" +
                      ",".join("?" * len(cols)) + ")", rows)
        c.commit()
        c.close()

    # ── 1. the termo reads ONLY the page's own class ─────────────────
    def test_the_termo_reads_only_the_pages_own_class(self):
        """The user's rule: "on AXIA3 just display info for AXIA3T for
        the tables and charts, you added extra charts for non AXIA3
        like AXIA7T data" — the whole page (snapshot · history ·
        charts · KPIs) reads the page's own class symbol only."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._derivatives(b3, [
                ("AXIA3T", "AXIA", "2026-11-26", 10.0, 10000.0,
                 260000.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-27", 12.0, 12500.0,
                 312500.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-28", 15.0, 14000.0,
                 385000.0, "EQUITY FORWARD"),
                # the sibling class's forward — AXIA7's page's data,
                # never AXIA3's
                ("AXIA7T", "AXIA", "2026-11-26", 40.0, 4000.0,
                 96000.0, "EQUITY FORWARD"),
                ("AXIA7T", "AXIA", "2026-11-27", 44.0, 4100.0,
                 98400.0, "EQUITY FORWARD"),
                ("AXIA7T", "AXIA", "2026-11-28", 50.0, 4200.0,
                 104000.0, "EQUITY FORWARD"),
            ])
            self._cotahist(b3, [
                ("AXIA3", "2026-11-26", 25.0),
                ("AXIA3", "2026-11-27", 24.6),
                ("AXIA3", "2026-11-28", 27.0),
                ("AXIA7", "2026-11-28", 52.0),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("AXIA3")
                blob = json.dumps(out, default=str)
                # the SNAPSHOT table — AXIA3T only
                snap = out["sections"][0]["rows"]
                self.assertEqual({r[0]["text"] for r in snap},
                                 {"AXIA3T"})
                # the charts — ONE pair, the page's own class only.
                # [1.0.0.14] the TITLES dropped the ticker (the user's
                # consistency ask) — the class symbol rides the
                # DESCRIPTION now: the pair's own identity disclosure
                charts = [s for s in out["sections"]
                          if s.get("type") == "chart"]
                self.assertEqual(len(charts), 2)
                for ch in charts:
                    self.assertIn("classe AXIA3T", ch["description"])
                    self.assertNotIn("AXIA7T", ch["description"])
                    self.assertNotIn("AXIA3T", ch["title"])
                # the sibling class NEVER rode anything
                self.assertNotIn("AXIA7T", blob)
                # [1.0.0.25] THE WIDGETS ARE GONE (the user's own verdict
                # on the single-tab page): the KPI row is empty — the
                # snapshot table, the chart pairs and the Histórico own
                # every number the row used to restate
                self.assertEqual(out["kpis"], [])
                # [1.0.0.25] THE HISTÓRICO RIDES NEWEST-FIRST (the user's
                # report: "sorted by pregão oldest to newer — i want
                # newer to oldest"): the sort rides the RAW ISO date (the
                # old key was the PT-BR "DD/MM/YYYY" cell string, whose
                # lexicographic order sorted by DAY-OF-MONTH first)
                hist = [s for s in out["sections"]
                        if s.get("title") == "Histórico por pregão"][0]
                self.assertEqual(
                    [r[1]["text"] for r in hist["rows"]],
                    ["28/11/2026", "27/11/2026", "26/11/2026"])
                # the code pins — the own-class fence
                self.assertIn("if page_t is None or sym != page_t:",
                              self.EXTRA)
                self.assertIn('page_t = tk + "T" if tk[-1:].isdigit()'
                              " else None", self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 2. the timestamp RptDt joins the spot + the ISO labels ───────
    def test_the_termo_timestamp_rptdt_joins_the_spot(self):
        """openai 2 — the derivatives source can carry full timestamps
        ('2026-11-27T00:00:00') while the cotahist keys are 10-char
        dates: the normalized [:10] key rides the dedup, the spot
        join, the KPI and the chart labels (the Cotação line never
        silently vanishes)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._derivatives(b3, [
                ("AXIA3T", "AXIA", "2026-11-26T00:00:00", 10.0,
                 10000.0, 260000.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-27T00:00:00", 12.0,
                 12500.0, 312500.0, "EQUITY FORWARD"),
            ])
            self._cotahist(b3, [
                ("AXIA3", "2026-11-26", 25.0),
                ("AXIA3", "2026-11-27", 24.6),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("AXIA3")
                charts = [s for s in out["sections"]
                          if s.get("type") == "chart"]
                self.assertTrue(charts)
                a = charts[0]["chart_data"]
                # the labels are the NORMALIZED 10-char dates (the
                # renderer's ISO date axis owns them)
                self.assertEqual(a["data"]["labels"],
                                 ["2026-11-26", "2026-11-27"])
                ds = {d["label"]: d for d in a["data"]["datasets"]}
                # the Cotação series JOINED (not a dead legend entry)
                self.assertEqual(ds["Cotação (R$)"]["data"],
                                 [25.0, 24.6])
                # [1.0.0.25] the KPI row left with the widgets
                # (the user's own verdict) — the normalized join's
                # proof lives in the chart's Cotação dataset above
                self.assertEqual(out["kpis"], [])
                # the code pin — the normalized build key
                self.assertIn('"d": str(r[2] or "")[:10],', self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 3. the ratio guards — no lying point out of bad prices ───────
    def test_the_termo_ratio_guards_non_positive_sides(self):
        """openai 3 — the Ratio rides STRICTLY POSITIVE sides only, never
        a lying point: [v2.2.1.11] a zero/negative close or PM used to
        answer a positive premium out of two negative prices. [1.0.0.17]
        the CHART's ratio became the QNT (ações ÷ contratos) — its own
        guard reads the OI and the qty (a zero-contracts session answers
        None, a gap); [1.0.0.25] the PM ÷ Cotação KPI row left with the
        widgets (the user's own verdict), its price guard with it."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # the middle session carries a ZERO OI (a zero-contracts
            # day — the qnt ratio answers a gap, never a division by
            # zero); the latest close is 0.0 (the honest raw line)
            self._derivatives(b3, [
                ("AXIA3T", "AXIA", "2026-11-26", 10.0, 10000.0,
                 260000.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-27", 0.0, 12500.0,
                 312500.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-28", 15.0, 14000.0,
                 385000.0, "EQUITY FORWARD"),
            ])
            # a NEGATIVE middle close and a ZERO latest close — the
            # raw Cotação line paints them, no derived ratio lies
            self._cotahist(b3, [
                ("AXIA3", "2026-11-26", 25.0),
                ("AXIA3", "2026-11-27", -24.6),
                ("AXIA3", "2026-11-28", 0.0),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("AXIA3")
                charts = [s for s in out["sections"]
                          if s.get("type") == "chart"]
                b = charts[1]["chart_data"]
                db_ = {d["label"]: d for d in b["data"]["datasets"]}
                qnt = db_["Razão (ações ÷ contratos)"]["data"]
                # the sessions with a positive OI computed; the
                # zero-contracts day answered None (a gap, never a
                # lying point)
                self.assertEqual(qnt[0], 1000.0)
                self.assertIsNone(qnt[1])
                self.assertEqual(qnt[2], 933.33)
                # [1.0.0.29] the Cotação LINE honors the family
                # universe now (the interactions-audit P1): the spot
                # read excludes close<=0 prints exactly like
                # backtest/comparison always did — a non-positive
                # print is not an EOD price (the real cotahist never
                # carries one; the seeded -24.6/0.0 rows are the
                # ratio-guard's fixtures, not prices). Those sessions
                # read an honest GAP on the line, and only the derived
                # Ratio's own guards remain the test's subject.
                da = {d["label"]: d for d in
                      charts[0]["chart_data"]["data"]["datasets"]}
                self.assertEqual(da["Cotação (R$)"]["data"],
                                 [25.0, None, None])
                # the code pins — strictly positive guards (the chart's
                # own OI/qty sides — the price-guard pair left with the
                # KPI row the widgets took)
                self.assertIn("oi is not None and oi > 0", self.EXTRA)
                self.assertIn("qty is not None and qty > 0", self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 4. after-hours reads ONLY the page's own ticker ──────────────
    def test_the_after_hours_reads_only_the_pages_own_ticker(self):
        """The user's rule: "again only the same ticker as the company
        so no place for AXIA7 in link for AXIA3" — plus the
        (ticker × session) dedup (a duplicate row never double-renders
        a session)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours(b3, [
                # the page's own ticker, two sessions
                ("AXIA3", "2026-08-26", "53,49", "-0,44", "53,40",
                 "53,60", "53,49", "56", "898685,00"),
                ("AXIA3", "2026-08-24", "52,64", "-1,00", "52,60",
                 "52,80", "52,64", "8", "121071,00"),
                # the sibling class — AXIA7's page's data
                ("AXIA7", "2026-08-26", "52,88", "-0,50", "52,80",
                 "52,90", "52,88", "3", "15864,00"),
                ("AXIA7", "2026-08-24", "52,00", "-1,20", "51,90",
                 "52,10", "52,00", "1", "5200,00"),
                # the fraction — never the page's read either
                ("AXIA3F", "2026-08-26", "53,50", "-0,40", "53,40",
                 "53,60", "53,50", "10", "5350,00"),
                # the DUPLICATE (AXIA3, session) — the dedup keeps the
                # largest volume
                ("AXIA3", "2026-08-26", "53,49", "-0,44", "53,40",
                 "53,60", "53,49", "1", "53,49"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().after_hours("AXIA3")
                blob = json.dumps(out, default=str)
                # only the page's own ticker rode anything
                self.assertNotIn("AXIA7", blob)
                self.assertNotIn("AXIA3F", blob)
                # [v2.2.1.12] THE CHART FIRST (the user's ask: "make
                # chart Evolução do after-market por sessão before
                # table Negócios da sessão pós-pregão") — the two
                # sessions answer the chart, the table rides after it.
                # [1.0.0.23] the chart renames itself after the new
                # shape (preço × quantidade — the user's own spec).
                self.assertEqual(out["sections"][0].get("type"),
                                 "chart")
                self.assertEqual(
                    out["sections"][0]["title"],
                    "Evolução do pós-pregão — preço × quantidade")
                tab = [s for s in out["sections"]
                       if s.get("type") != "chart"][0]["rows"]
                self.assertEqual({r[0]["text"] for r in tab},
                                 {"AXIA3"})
                # the DUPLICATE collapsed — 26/08 renders ONCE
                dates = [r[1]["text"] for r in tab]
                self.assertEqual(dates.count("26/08/2026"), 1)
                # the dedup kept the largest-volume row (56, not 1)
                self.assertEqual(len(tab), 2)
                # [1.0.0.23] THE WIDGETS ARE GONE — no KPI row on the
                # after-hours page (the user's ask)
                self.assertEqual(out["kpis"], [])
                # the code pin — the (ticker × session) dedup
                self.assertIn('_best[r["d"]] = r', self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_after_hours_session_key_is_normalized(self):
        """[v2.2.1.13] openai 5 — a MIXED-REPRESENTATION source (a
        date-only row AND a timestamp row for the same ticker/session)
        reads ONE session everywhere: the reader normalizes RptDt to
        its [:10] session key at the source, so the dedup collapses
        the pair, the KPI reads one row and the chart never sums the
        session's volume twice (the old read kept both rows — the
        chart truncated both to the same date and double-counted)."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._after_hours(b3, [
                # the SAME session in two representations — the date
                # row carries the larger volume (the dedup winner)
                ("AXIA3", "2026-08-26", "53,49", "-0,44", "53,40",
                 "53,60", "53,49", "56", "898685,00"),
                ("AXIA3", "2026-08-26T17:15:00", "53,50", "-0,40",
                 "53,40", "53,60", "53,50", "10", "100000,00"),
                # a second session (the chart needs its window)
                ("AXIA3", "2026-08-24", "52,64", "-1,00", "52,60",
                 "52,80", "52,64", "8", "121071,00"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().after_hours("AXIA3")
                # the TABLE — the two representations collapsed to ONE
                # 26/08 row (the largest-volume winner)
                tab = [s for s in out["sections"]
                       if s.get("type") != "chart"][0]["rows"]
                dates = [r[1]["text"] for r in tab]
                self.assertEqual(dates.count("26/08/2026"), 1)
                self.assertEqual(len(tab), 2)
                # the CHART — the QTD (quantidade) series reads the
                # session ONCE ([1.0.0.23] the user's new chart shape:
                # the preço médio line + the QTD bars — the winner's
                # qty 56, never 56 + 10)
                chart = out["sections"][0]
                self.assertEqual(chart.get("type"), "chart")
                qty = chart["chart_data"]["data"]["datasets"][-1]["data"]
                self.assertEqual(qty, [8.0, 56.0])
                # [1.0.0.23] THE WIDGETS ARE GONE — no volume KPI
                self.assertEqual(out["kpis"], [])
                # the code pin — the [:10] normalization at the source
                self.assertIn('"d": str(r[1] or "")[:10]', self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 5. the block-trading DOUBLE ENTRIES dedupe ────────────────────
    def test_the_block_double_entries_dedupe(self):
        """The user's report: "double entries — AXIA3M twice (the same
        (TckrSymb, SgmtNm, MktNm) listing on two TradgStartDt rows)…
        might be the same for other extra" — ONE row per composite
        listing, the NEWEST listing wins; the KPI count and the
        capabilities count read the same deduplicated set."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._instruments(b3, [
                # the company's own share (names the root)
                ("AXIA3", "SHARES", "AXIA ENERGIA S.A.", "", "",
                 "BRAXIAACNOR0", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                # AXIA3M TWICE — the user's exact double entry (the
                # same composite listing, two TradgStartDt rows)
                ("AXIA3M", "SHARES", "AXIA ENERGIA S.A.", "AXIA3", "",
                 "BRAXIAACNOR0", "Equity Block Trading Lot",
                 "EQUITY-CASH", "", "", "", "", "2026-06-10", ""),
                ("AXIA3M", "SHARES", "AXIA ENERGIA S.A.", "AXIA3", "",
                 "BRAXIAACNOR0", "Equity Block Trading Lot",
                 "EQUITY-CASH", "", "", "", "", "2026-08-14", ""),
                # AXIA3Q once — a different symbol stays
                ("AXIA3Q", "SHARES", "AXIA ENERGIA S.A.", "AXIA3", "",
                 "BRAXIAACNOR0", "Equity Block Trading Lot",
                 "EQUITY-CASH", "", "", "", "", "2026-08-14", ""),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                svc = ExtraService()
                rows = svc._bucket_rows("AXIA3", "block_trading")
                # ONE row per listing — the double entry collapsed
                self.assertEqual(len(rows), 2)
                self.assertEqual(
                    {r["TckrSymb"] for r in rows},
                    {"AXIA3M", "AXIA3Q"})
                # the NEWEST listing won (14/08, not 10/06)
                m = [r for r in rows if r["TckrSymb"] == "AXIA3M"][0]
                self.assertEqual(m["TradgStartDt"], "2026-08-14")
                # the capabilities count reads the SAME set (2, not 3)
                caps = svc.capabilities("AXIA3")
                self.assertEqual(caps["block_trading_count"], 2)
                self.assertTrue(caps["block_trading"])
                # the rendered table agrees ([1.0.0.23] the Instrumentos
                # KPI is gone with every other widget — the table owns
                # the count; the columns lost the Empresa cell too, so
                # Início now rides one cell earlier)
                out = svc.block_trading("AXIA3")
                tab = out["sections"][0]["rows"]
                self.assertEqual(len(tab), 2)
                starts = {r[0]["text"]: r[7] for r in tab}
                self.assertEqual(starts["AXIA3M"], "14/08/2026")
                self.assertEqual(out["kpis"], [])
                self.assertNotIn("Empresa",
                                  out["sections"][0]["columns"])
                # the code pins — the composite dedup + its rank
                self.assertIn("def _listing_rank(", self.EXTRA)
                self.assertIn("buckets[b[\"id\"]] = list(best.values())",
                              self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 6. the evolution chart EXCLUDES the F fraction ────────────────
    def test_the_evolution_chart_excludes_the_f_fraction(self):
        """The user's ask on the Rights/Warrants pages: "no need to add
        the fraction security F to the chart" — the Σ Vol line, the
        Último lines and the session window read the non-fraction
        family only (the TABLE keeps every row)."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            c = sqlite3.connect(str(b3 / "trades.db"))
            c.execute("CREATE TABLE trades (TckrSymb,RptDt,LastPric,"
                      "OscnPctg,NtlFinVol,TradQty)")
            ins = [
                # the RIGHTS lot — two sessions
                ("BBDC13", "2026-12-09", "0,28", "1,20", "1000,00",
                 "3000"),
                ("BBDC13", "2026-12-10", "0,29", "3,57", "2000,00",
                 "4000"),
                # the F FRACTION — its volume never joins the Σ and
                # its sessions never light the window alone
                ("BBDC13F", "2026-12-09", "0,29", "1,10", "500,00",
                 "900"),
                ("BBDC13F", "2026-12-11", "0,30", "2,00", "700,00",
                 "800"),
            ]
            c.executemany("INSERT INTO trades VALUES (" +
                          ",".join("?" * 6) + ")", ins)
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                svc = ExtraService()
                chart = svc._trades_history_chart(
                    [{"TckrSymb": "BBDC13"},
                     {"TckrSymb": "BBDC13F"}], {})
                self.assertIsNotNone(chart)
                data = (chart or {}).get("chart_data") or {}
                # the F-only session (2026-12-11) never lights the
                # window — the labels are the family's own sessions
                labels = [l.replace("/", "-") for l in
                          data["data"]["labels"]]
                # labels arrive dd/mm/yyyy — the raw ISO set
                self.assertEqual(len(labels), 2)
                blob = json.dumps(chart, default=str)
                # no Último line for the fraction, and its volume is
                # NOT in the Σ (1000 and 2000, never 1500/2700)
                self.assertNotIn("BBDC13F", blob)
                sv = {d["label"]: d for d in data["data"]["datasets"]}
                self.assertEqual(
                    sv["Σ Vol. (R$) da família"]["data"],
                    [1000.0, 2000.0])
                # the code pin — the odd-lot exclusion
                self.assertIn("def _is_odd_lot(s: str) -> bool:",
                              self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 7. the market termo: table × chart × badge agree ───────────────
    def test_the_market_termo_table_chart_and_badge_agree(self):
        """openai 1/4/5 — the market-wide table rides the SAME
        (symbol × session) dedup the chart owns (one row per symbol;
        the duplicate never double-renders), the winner rule is the
        SAME (OI, qtd, valor) tuple everywhere, the T-fence is the
        ONE shared shape rule (PETRAT never rides), and the badge
        count equals the table."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._derivatives(b3, [
                # two sessions, two honest symbols
                ("AXIA3T", "AXIA", "2026-11-27", 12.0, 12500.0,
                 312500.0, "EQUITY FORWARD"),
                ("PETR4T", "PETR", "2026-11-27", 7.0, 1000.0,
                 38000.0, "EQUITY FORWARD"),
                ("AXIA3T", "AXIA", "2026-11-28", 15.0, 10000.0,
                 100000.0, "EQUITY FORWARD"),
                ("PETR4T", "PETR", "2026-11-28", 9.0, 2000.0,
                 52000.0, "EQUITY FORWARD"),
                # the DUPLICATE (AXIA3T, 2026-11-28): SAME OI, SMALLER
                # qty — the (oi, qty, val) tie-break keeps the qty
                # 10000 row (openai 4: the old (oi, val) rule could
                # disagree with the company read)
                ("AXIA3T", "AXIA", "2026-11-28", 15.0, 9000.0,
                 99999.0, "EQUITY FORWARD"),
                # the malformed drift — letters straight to the T
                ("PETRAT", "PETR", "2026-11-28", 500.0, 10.0,
                 5000.0, "EQUITY FORWARD"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="termo")
                rows = out["rows"]
                # the drift never rode the table
                self.assertEqual({r["ticker"] for r in rows},
                                 {"AXIA3T", "PETR4T"})
                # ONE row per symbol (the duplicate collapsed) and
                # the tie-break kept the qty-10000 row (per = 10.0)
                ax = [r for r in rows if r["ticker"] == "AXIA3T"][0]
                self.assertEqual(ax["qty"], 10000.0)
                self.assertEqual(ax["per"], 10.0)
                # the badge == the table (the honest count)
                self.assertEqual(out["counts"]["termo"], len(rows))
                # the chart Σ rides the SAME winner (2026-11-28's
                # contratos: AXIA 10 + PETR 14) — [1.0.0.70] the Σ
                # Valor line retired for the free-float composite
                # (this rig carries no FRE/bridge leg; the composite
                # twin lives in the .70 pins)
                ch = out["chart"]["data"]["datasets"]
                dm = {d["label"]: d for d in ch}
                self.assertEqual(dm["Contratos (Σ qtd)"]["data"][-1],
                                 24.0)
                self.assertNotIn("Valor (R$)", dm)
                # the code pin — the shared helper owns the counts on
                # BOTH branches (the src branch + the catalog branch)
                self.assertIn(
                    "out[\"counts\"].update(\n"
                    "                        self._extra_catalog_"
                    "counts(conn))",
                    self.TK)
                self.assertIn(
                    "out[\"counts\"].update(self._extra_catalog_counts("
                    "conn))",
                    self.TK)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 8. the source subs answer the five catalog counts ────────────
    def test_the_src_subs_answer_the_five_catalog_counts(self):
        """The user's report on /ticker/extra: "📈 Stock Future 0 · 🧾
        Receipts 0 · ⚖️ Rights 0 … 🧮 Termo 372" while VIEWING the
        Termo sub — the src branch answered only its own two counts,
        so the five catalog pills painted 0 on the very bar that owns
        them; the shared catalog pass rides the src subs too now."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETROQ26", "STOCK FUTURE", "", "", "PETR4",
                 "BRPETROQ26FUT", "FINANCIAL", "FUTURE", "",
                 "2026-08-21", "", "", "2026-01-02", "2026-08-21"),
                ("PETR11", "RIGHTS", "PETROLEO BRASILEIRO S.A.",
                 "PETR4", "", "BRPETRACNOR1", "CASH", "EQUITY-CASH",
                 "", "2027-01-04", "", "", "2026-11-01", "2027-01-04"),
                ("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A.",
                 "PETR4", "", "BRPETRACNOR2", "CASH", "EQUITY-CASH",
                 "26.00", "2027-06-18", "", "", "2026-11-01",
                 "2027-06-18"),
                ("PETR4M", "SHARES", "", "PETR4", "", "BRPETRACNPR4M",
                 "Equity Block Trading Lot", "EQUITY-CASH", "", "",
                 "", "", "2026-06-10", ""),
            ])
            self._derivatives(b3, [
                ("AXIA3T", "AXIA", "2026-11-28", 15.0, 10000.0,
                 100000.0, "EQUITY FORWARD"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="termo")
                counts = out["counts"]
                # the src sub answers ALL SEVEN counts now
                self.assertGreaterEqual(counts["stock_futures"], 1)
                self.assertGreaterEqual(counts["rights"], 1)
                self.assertGreaterEqual(counts["warrants"], 1)
                self.assertGreaterEqual(counts["block_trading"], 1)
                self.assertGreaterEqual(counts["termo"], 1)
                # a receipt joins the set for completeness
                self.assertEqual(counts["receipts"], 0)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 9. the market after-hours dedup ───────────────────────────────
    def test_the_market_after_hours_dedup(self):
        """The market-wide after-hours table rides the same ONE-row-
        per-symbol rule (a duplicate never double-renders); the badge
        (DISTINCT symbols) equals the table."""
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
                # the DUPLICATE (PETR4, session) — the larger volume
                # wins, the row renders once
                ("PETR4", "2026-08-26", "38,00", "-0,44", "37,90",
                 "38,10", "38,00", "1", "38,00"),
                # a previous session (the read is latest-only)
                ("PETR4", "2026-08-25", "37,00", "-1,00", "36,90",
                 "37,10", "37,00", "50", "18500,00"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="after_hours")
                rows = out["rows"]
                self.assertEqual({r["ticker"] for r in rows},
                                 {"PETR3", "PETR4"})
                petr = [r for r in rows if r["ticker"] == "PETR4"][0]
                # the dedup kept the largest-volume row
                self.assertEqual(petr["vol"], 190000.0)
                # the badge == the table
                self.assertEqual(out["counts"]["after_hours"],
                                 len(rows))
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.12] THE ROUND — the charts-first orders, the Contratos bars,
# the honest-align tables, the rights' slim set, the deterministic +
# memoized catalog counts, the normalized session keys, the shared
# termo dedup helpers, and the root-length guard.
# ══════════════════════════════════════════════════════════════════════════

class TestTheV22112Round(unittest.TestCase):
    """The round's contracts — behavioral + the source pins."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.TK = _read("webui/services/mercado/tickers.py")
        cls.JS = WEBUI_JS
        cls.BASE = _read("webui/templates/base.html")

    @staticmethod
    def _instruments(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        cols = ["TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
                "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
                "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt"]
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (" + ",".join(cols) + ")")
        c.executemany("INSERT INTO instruments VALUES (" +
                      ",".join("?" * len(cols)) + ")", rows)
        c.commit()
        c.close()

    @staticmethod
    def _derivatives(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "derivatives.db"))
        c.execute("""CREATE TABLE derivatives (
            TckrSymb TEXT, Asst TEXT, RptDt TEXT, OpnIntrst REAL,
            CurQty REAL, FwdPric REAL, SgmtNm TEXT)""")
        c.executemany("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)", rows)
        c.commit()
        c.close()

    # ── 1. the counts are CATEGORY-DETERMINISTIC (openai 2) ──────────
    def test_the_counts_are_category_deterministic_and_memoized(self):
        """openai 2 — the old pass SELECTed SctyCtgyNm over a GROUP BY
        that did NOT include it, so SQLite answered an ARBITRARY
        category among a composite's duplicate snapshots: a composite
        carrying RIGHT + WARRANT snapshots could paint its badge off
        whichever row SQLite picked. The grouping now includes the
        category — each bucket counts the SET of composites any of
        its rows satisfy (the table's own predicate listing). openai
        5/deepseek 3 — the pass is MEMOIZED on the instruments DB's
        (mtime, size) signature."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._instruments(b3, [
                # PETR4's row names the root
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                # ONE composite carrying TWO different categories
                # across its duplicate snapshots — the RIGHT row and
                # the WARRANT row must EACH answer their own bucket
                # (never an arbitrary pick)
                ("DUAL1", "RIGHT", "DUAL S.A.", "PETR4", "",
                 "BRDUALACNOR1", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2026-01-01", ""),
                ("DUAL1", "WARRANT", "DUAL S.A.", "PETR4", "",
                 "BRDUALACNOR2", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2026-01-01", ""),
                # a plain second right — the honest per-bucket count
                ("OTHR1", "RIGHT", "OTHER S.A.", "PETR4", "",
                 "BROTHRACNOR1", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2026-01-01", ""),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                svc = TickersService()
                out = svc.extra_section(sub="rights")
                # BOTH rights count (DUAL1 + OTHR1) — the composite's
                # RIGHT snapshot answers the RIGHT bucket no matter
                # which row SQLite would have picked arbitrarily
                self.assertEqual(out["counts"]["rights"], 2)
                self.assertEqual(out["counts"]["warrants"], 1)
                # the memo answers the SAME counts on the second call
                out2 = svc.extra_section(sub="rights")
                self.assertEqual(out2["counts"]["rights"], 2)
                self.assertEqual(out2["counts"]["warrants"], 1)
                # the code pin — the memo rides ONE signature builder
                # ([1.0.0.53] the path + wal-aware file twin + the
                # external-mode server stamp; the 52 generation twin
                # retired — see TestTheExtraMapsMemo100053Round)
                self.assertIn("self._counts_memo", self.TK)
                self.assertIn(
                    "sig = self._extra_maps_signature()", self.TK)
                self.assertIn(
                    "_extra_maps_signature", self.TK)
                # [v2.2.1.14] the null-safe form — the five counts ride
                # COUNT(*) over SELECT DISTINCT <the grouped columns>
                # (openai 3: the old COUNT(DISTINCT CASE … THEN ||'ed
                # composite END) dropped NULL-bearing composites the
                # table's GROUP BY kept), the predicates from the ONE
                # bucket vocabulary the table's listing reads
                self.assertIn(
                    'from webui.services.extra.extra import _EXTRA_BUCKETS '
                    'as _buckets', self.TK)
                # [v2.2.1.15] deepseek 3 — the ONE-SCAN form: the five
                # buckets ride COUNT(DISTINCT CASE WHEN … THEN
                # <composite key> END) over ONE instruments scan (the
                # v2.2.1.14 scalar-subquery form scanned the table once
                # per bucket — five passes on the first load after every
                # sync; the memo covers the steady state).
                # [v2.2.1.16] openai 7 — the composite is INJECTIVE: the
                # tag+escape encoding ('N' for NULL, 'S' + the value with
                # every '|' doubled) never collapses two tuples a
                # real-value '|' separator used to (the COALESCE(char(1))
                # form was collision-prone for any vocabulary carrying
                # the separator — impossible in B3's, never promised).
                self.assertIn(
                    "COUNT(DISTINCT CASE WHEN ", self.TK)
                self.assertIn(
                    "f\"CASE WHEN {c} IS NULL THEN 'N' \"\n"
                    "                f\"ELSE 'S' || REPLACE({c}, '|', '||') END\"",
                    self.TK)
                self.assertIn(
                    '"SELECT " + ", ".join(exprs) + " FROM instruments",',
                    self.TK)
                # the empty-signature state memoizes too (deepseek 2 —
                # a missing catalog never re-pays the failing pass)
                self.assertIn(
                    "if hit is not None and hit[0] == sig:", self.TK)
                self.assertNotIn(
                    "if hit is not None and hit[0] == sig and sig:",
                    self.TK)
                # the prune cap mirrors the snapshot memo's own
                # (deepseek 9 — never unbounded across roots)
                self.assertIn(
                    "list(self._counts_memo.items())[-64:]", self.TK)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 1b. the counts are NULL-SAFE (openai's v2.2.1.13 review) ─────
    def test_the_counts_survive_null_group_columns(self):
        """openai (on v2.2.1.13) — the old pass counted COUNT(DISTINCT
        CASE WHEN … THEN TckrSymb || '|' || SgmtNm || '|' || MktNm END):
        the '||' concatenation reads SQL NULL whenever ANY grouped
        column is NULL, so a rights row with a NULL SgmtNm VANISHED
        from the badge while the table's own GROUP BY kept its group —
        the badge undercounted the table it opens. The grouped
        subquery counts it: badge == table BY CONSTRUCTION."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._instruments(b3, [
                # a right whose SgmtNm/MktNm are NULL — the concatenating
                # composite dropped it from the badge; the GROUP BY
                # listing kept its row
                ("NULLR1", "RIGHT", "NULL S.A.", "PETR4", "",
                 "BRNULLCNOR1", None, None, "", "", "", "",
                 "2026-01-01", ""),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="rights")
                # the table rides the NULL group row …
                self.assertEqual({r["ticker"] for r in out["rows"]},
                                 {"NULLR1"})
                # … and the badge counts it (the badge == the table)
                self.assertEqual(out["counts"]["rights"],
                                 len(out["rows"]))
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 1c. the counts survive separator-carrying values ────────────
    def test_the_counts_survive_separator_values(self):
        """[v2.2.1.16] openai 7 — the v2.2.1.15 composite key
        (COALESCE(c, char(1)) || '|' || …) collapsed two DIFFERENT
        tuples whenever a real value carried the '|' separator:
        ("PIPE1", "B|C") and ("PIPE1|B", "C") both encoded
        "PIPE1|B|C" — one composite for two groups, a badge that
        undercounts the table it opens. The tag+escape encoding is
        injective: 'S' + the value with every '|' doubled, so the two
        tuples encode differently and the badge == the table holds
        for EVERY vocabulary, B3's or not."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._instruments(b3, [
                # two DISTINCT composites whose old '|' concatenation
                # answered ONE key ("PIPE1|B|C")
                ("PIPE1", "RIGHT", "PIPE S.A.", "PETR4", "",
                 "BRPIPECNOR1", "B|C", "EQUITY", "", "", "", "",
                 "2026-01-01", ""),
                ("PIPE1|B", "RIGHT", "PIPE S.A.", "PETR4", "",
                 "BRPIPECNOR2", "C", "EQUITY", "", "", "", "",
                 "2026-01-01", ""),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="rights")
                # the badge counts BOTH composites — the injective
                # encoding never collapses them
                self.assertEqual(out["counts"]["rights"], 2)
                self.assertEqual(out["counts"]["rights"],
                                 len(out["rows"]))
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 2. the mixed-representation session normalizes (openai 3) ───
    @pytest.mark.tz_sensitive
    def test_the_market_termo_mixed_session_dates(self):
        """openai 3 — a pregão carrying MIXED representations (a
        date-only row beside a '…T00:00:00' timestamp row) made the
        raw MAX(RptDt) pick the timestamp form while the exact
        equality match dropped the date-only rows of the SAME session
        (the badge/table vs the [:10]-normalizing chart disagreed).
        Every market surface normalizes [:10] at the source now."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.mercado.tickers import TickersService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._derivatives(b3, [
                # the SAME session in two representations
                ("AXIA3T", "AXIA", "2026-11-28T00:00:00", 15.0,
                 10000.0, 385000.0, "EQUITY FORWARD"),
                ("PETR4T", "PETR", "2026-11-28", 9.0, 2000.0,
                 52000.0, "EQUITY FORWARD"),
                ("PETR4T", "PETR", "2026-11-27", 7.0, 1000.0,
                 38000.0, "EQUITY FORWARD"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = TickersService().extra_section(sub="termo")
                # BOTH symbols ride the latest session (the
                # date-only PETR4T row never dropped)
                self.assertEqual({r["ticker"] for r in out["rows"]},
                                 {"AXIA3T", "PETR4T"})
                # the badge == the table (one normalized session)
                self.assertEqual(out["counts"]["termo"],
                                 len(out["rows"]))
                # the substr pins — every MAX/equality normalizes
                self.assertIn(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM derivatives",
                    self.TK)
                self.assertIn(
                    "AND substr(RptDt, 1, 10) = ?", self.TK)
                self.assertIn(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM after_hours",
                    self.TK)
                self.assertIn(
                    "WHERE substr(RptDt, 1, 10) = ?", self.TK)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 3. the root-length guard (deepseek 7) ─────────────────────────
    def test_the_root_length_guard(self):
        """deepseek 7 — a 1-2-letter root ('A3T' · 'AB3T') is a
        malformed drift the docstring exists to reject; B3 issuer
        roots carry at least three letters (the mains map's own
        len>=3 cut)."""
        from webui.services.extra.extra import _is_termo_symbol
        self.assertTrue(_is_termo_symbol("PETR4T"))
        self.assertTrue(_is_termo_symbol("TIET11T"))
        self.assertFalse(_is_termo_symbol("A3T"))
        self.assertFalse(_is_termo_symbol("AB3T"))
        self.assertFalse(_is_termo_symbol("PETRAT"))
        self.assertIn("return 3 <= i < len(cls) and cls[:i].isalpha()",
                      self.EXTRA)

    # ── 4. the charts-first orders + the Contratos bars (pins) ───────
    def test_the_orders_and_the_bars_pins(self):
        # the termo page: the Histórico table appends AFTER the chart
        # loop (the user's "move charts … before the table")
        self.assertIn("hist_section = table_section(", self.EXTRA)
        self.assertIn("# the Histórico table AFTER the charts "
                      "(the user's own order)\n        "
                      "sections.append(hist_section)", self.EXTRA)
        # the after-hours page: the table builds but appends after the
        # chart (the user's "before table Negócios da sessão
        # pós-pregão")
        self.assertIn("trades_section = table_section(", self.EXTRA)
        self.assertIn("# the table AFTER the chart (the user's own "
                      "order)\n        sections.append(trades_section)",
                      self.EXTRA)
        # the Contratos dataset is a yellow BAR now (the user's "make
        # contratos area into bars, still yellow") — [1.0.0.19] the
        # label reads "Contratos (qtd)" (was "Contratos (OI)")
        self.assertIn('{"type": "bar",\n                             '
                      '"label": "Contratos (qtd)"', self.EXTRA)
        self.assertIn('"backgroundColor": "#e8c33acc"', self.EXTRA)
        # [1.0.0.19] THE AÇÕES BARS — the semi-transparent gray
        # (alpha ~0.55) on BOTH Ações × Cotação × PM twins, BEHIND the
        # price lines (the bar's order 4 > the lines' 0/1 — the
        # 1.0.0.13 draw-order contract)
        self.assertIn('"backgroundColor": "#a6a6a68c"', self.EXTRA)
        self.assertIn('"borderWidth": 1, "yAxisID": "y", "order": 4',
                      self.EXTRA)
        # the description names the bars
        self.assertIn("barras amarelas, eixo esq.", self.EXTRA)
        # [1.0.0.19] …and the Ações description too (was "linha")
        self.assertIn("barras cinzas, eixo esq.", self.EXTRA)

    # ── 5. the shared dedup helpers own the rule (openai 6) ───────────
    def test_the_shared_dedup_helpers_own_the_rule(self):
        self.assertIn("def _termo_rank(", self.EXTRA)
        self.assertIn("def _keep_ranked(", self.EXTRA)
        # the company read rides them
        self.assertIn("_keep_ranked(best, (sym, r[\"d\"]),", self.EXTRA)
        # the market table + the market chart ride the SAME helpers
        self.assertIn("from webui.services.extra.extra import _keep_ranked, "
                      "_termo_rank", self.TK)
        self.assertIn("_keep_ranked(best, sym,", self.TK)
        # [1.0.0.63] the evolution walk moved inside the walk-memo
        # block (the perf round) — the call shape is pinned without
        # its indentation (the rule is the CALL, not the nesting)
        self.assertIn("ev, (d2, sym2),", self.TK)


# ══════════════════════════════════════════════════════════════════════════
# [v2.2.1.16] THE MARKET-READS-BEYOND-THE-CATALOG ROUND — the roadmap's
# three extra items: the stock-future roll calendar + volume/OI rankings +
# basis, the rights' TERP/V_right/prazo/arbitragem, the receipts' ratio-
# gated premium and the warrants' multiplier-gated moneyness. Every cell
# the honest '—' when its read is missing.
# ══════════════════════════════════════════════════════════════════════════

class TestTheV2216MarketReadsRound(unittest.TestCase):
    """The round's contracts — functional (tmp DBs under
    WEBUI_DATA_ROOT) + the source pins. The countdown expectations are
    computed with the SAME date.today() the service reads, so both TZ
    runs stay deterministic."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")

    # ── the fixtures (the TestTheV22111Round static builders' pattern) ─
    @staticmethod
    def _instruments(b3: Path, rows: list[tuple],
                     extra_cols: list[str] | None = None) -> None:
        import sqlite3
        cols = ["TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
                "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
                "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt"]
        if extra_cols:
            cols = cols + extra_cols
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (" + ",".join(cols) + ")")
        c.executemany("INSERT INTO instruments VALUES (" +
                      ",".join("?" * len(cols)) + ")", rows)
        c.commit()
        c.close()

    @staticmethod
    def _trades(b3: Path, cols: list[str], rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "trades.db"))
        c.execute("CREATE TABLE trades (" + ",".join(cols) + ")")
        c.executemany("INSERT INTO trades VALUES (" +
                      ",".join("?" * len(cols)) + ")", rows)
        c.commit()
        c.close()

    @staticmethod
    def _derivatives_oi(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "derivatives.db"))
        c.execute("CREATE TABLE derivatives (TckrSymb TEXT, SgmtNm TEXT,"
                  " RptDt TEXT, Asst TEXT, OpnIntrst TEXT)")
        c.executemany("INSERT INTO derivatives VALUES (" +
                      ",".join("?" * 5) + ")", rows)
        c.commit()
        c.close()

    @staticmethod
    def _cotahist(b3: Path, closes: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "cotahist.db"))
        c.execute("""CREATE TABLE cotahist (
            id INTEGER PRIMARY KEY AUTOINCREMENT, regtype TEXT,
            refdate TEXT NOT NULL, symbol TEXT NOT NULL, bdi_code INTEGER,
            market_type INTEGER, corp_name TEXT, spec_code TEXT,
            days_settle INTEGER, currency TEXT, open REAL, high REAL,
            low REAL, average REAL, close REAL, best_bid REAL,
            best_ask REAL, trade_count INTEGER, contracts INTEGER,
            volume REAL, strike REAL, strike_adj TEXT, maturity TEXT,
            lot_size INTEGER, strike_pts REAL, isin TEXT, dist_id INTEGER,
            _ingested_at TEXT)""")
        for sym, d, close in closes:
            c.execute(
                "INSERT INTO cotahist (refdate, symbol, market_type,"
                " close) VALUES (?,?,10,?)", (d, sym, close))
        c.commit()
        c.close()

    @staticmethod
    def _subscriptions(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "dividends.db"))
        c.execute("""CREATE TABLE subscriptions (
            ticker TEXT, label TEXT, isin_code TEXT, approved_on TEXT,
            last_date_prior TEXT, percentage REAL, asset_issued TEXT,
            price_unit REAL, subscription_date TEXT,
            trading_period TEXT, remarks TEXT)""")
        c.executemany("INSERT INTO subscriptions VALUES (" +
                      ",".join("?" * 11) + ")", rows)
        c.commit()
        c.close()

    # the shared futures fixture — two dated contracts + one whose
    # XprtnDt is missing (the honest '—' rows) + the trades/derivatives
    # legs. q: the maturity used for the annualized basis (far enough
    # that every TZ run owns days > 0).
    _Q = "2027-06-18"

    def _build_futures_root(self, td: str, *, oi: bool = True,
                            fin_col: bool = True) -> None:
        b3 = Path(td) / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        self._instruments(b3, [
            ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
             "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
             "2020-01-01", ""),
            ("PETROQ27", "STOCK FUTURE", "", "", "PETR4",
             "BRPETROQ27FUT", "FINANCIAL", "FUTURE", "", self._Q,
             "", "", "2026-01-02", self._Q),
            ("PETRZ27", "STOCK FUTURE", "", "", "PETR4",
             "BRPETRZ27FUT", "FINANCIAL", "FUTURE", "", "2027-12-17",
             "", "", "2026-01-02", "2027-12-17"),
            # a contract with NO maturity and NO trade — every calendar
            # cell but the ticker reads the honest '—'
            ("PETRN00", "STOCK FUTURE", "", "", "PETR4",
             "BRPETRN00FUT", "FINANCIAL", "FUTURE", "", "", "",
             "", "2026-01-02", ""),
        ])
        cols = ["TckrSymb", "RptDt", "LastPric", "OscnPctg", "NtlFinVol",
                "TradQty"] + (["FinInstrmQty"] if fin_col else [])
        rows = [("PETROQ27", "2026-12-10", "39,10", "1,00",
                 "150000000,00", "40000", "51000"),
                ("PETRZ27", "2026-12-10", "40,20", "1,00",
                 "80000000,00", "20000", "20000")]
        if fin_col:
            self._trades(b3, cols, rows)
        else:
            # the vintage WITHOUT FinInstrmQty (the probed read's own
            # honest path — the traded quantity reads '—')
            self._trades(b3, cols, [r[:6] for r in rows])
        if oi:
            # OpnIntrst rides PT-BR strings; a same-(sym,date) tie and
            # an older session both answered — the LATEST wins
            self._derivatives_oi(b3, [
                ("PETROQ27", "FINANCIAL", "2026-12-09", "PETR", "100500"),
                ("PETROQ27", "FINANCIAL", "2026-12-10", "PETR", "446700"),
                ("PETRZ27", "FINANCIAL", "2026-12-10", "PETR", "91000"),
                # the options segment never answers the FINANCIAL OI
                ("PETROQ27", "EQUITY CALL", "2026-12-10", "PETR4", "9999"),
            ])
        self._cotahist(b3, [("PETR4", "2026-12-10", 38.50)])

    # ── 1. the roll calendar ─────────────────────────────────────────
    def test_the_roll_calendar_sorted_and_the_countdown(self):
        """The roadmap's (a) — the futures rows sorted by MATURITY
        (XprtnDt ascending), one row per contract: Vencimento · Último
        (trades last) · Dias restantes (XprtnDt − hoje); a missing
        maturity reads the honest '—' (never a fabricated date).

        [1.0.0.36] FROZEN COUNTDOWN: the test's own read and the
        service's read could straddle midnight (an off-by-one race —
        the same clock both sides read, at two different instants);
        both sides ride the frozen seam now."""
        import datetime as _dt
        import os
        import tempfile
        from unittest import mock
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra import extra as _xmod
        from webui.services.extra.extra import ExtraService
        _frozen = _dt.date(2026, 12, 15)
        with mock.patch.object(_xmod, "_today", lambda: _frozen), \
                tempfile.TemporaryDirectory() as td:
            self._build_futures_root(td)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                titles = [s["title"] for s in out["sections"]]
                self.assertIn("Calendário de rolagem", titles)
                cal = [s for s in out["sections"]
                       if s["title"] == "Calendário de rolagem"][0]
                self.assertEqual(
                    cal["columns"],
                    ["Ticker", "Vencimento", "Último", "Dias restantes"])
                rows = cal["rows"]
                self.assertEqual([r[0]["text"] for r in rows],
                                 ["PETROQ27", "PETRZ27", "PETRN00"])
                # the MATURITY order (XprtnDt ascending; the no-date
                # contract rides LAST)
                self.assertEqual(rows[0][1]["text"], "18/06/2027")
                self.assertEqual(rows[1][1]["text"], "17/12/2027")
                self.assertEqual(rows[2][1]["text"], "—")
                # the countdown — the SAME frozen clock both sides read
                exp_days = (_dt.date(2027, 6, 18) - _frozen).days
                self.assertEqual(rows[0][3]["text"], str(exp_days))
                self.assertEqual(rows[2][3], "—")
                # Último rides the trades daily read; the contract with
                # no negócio reads the honest '—'
                self.assertEqual(rows[0][2]["text"], "39,10")
                self.assertEqual(rows[2][2], "—")
                # the code pins — the maturity-sort helpers
                self.assertIn("def _fut_contracts(", self.EXTRA)
                self.assertIn("def _days_until(iso: Any)", self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 2. the volume/OI rankings ────────────────────────────────────
    def test_the_volume_oi_ranking_present_parsed(self):
        """The roadmap's (b) — per contract: Vol. R$ (NtlFinVol), the
        TRADED quantity (FinInstrmQty preferred over TradQty — labeled
        traded, never the OI) and the OI (derivatives.db OpnIntrst,
        SgmtNm 'FINANCIAL', the LATEST RptDt row); a RANKING is sorted
        DESCENDING by the volume column."""
        import os
        import tempfile
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            self._build_futures_root(td)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                rank = [s for s in out["sections"]
                        if s["title"] == "Volume e OI (último pregão)"][0]
                self.assertEqual(
                    rank["columns"],
                    ["Ticker", "Vol. (R$)", "Qtd. negociada",
                     "Contratos (qtd)"])
                rows = rank["rows"]
                # the RANKING — descending by the volume column
                self.assertEqual([r[0]["text"] for r in rows],
                                 ["PETROQ27", "PETRZ27", "PETRN00"])
                self.assertEqual(rows[0][1]["text"], "150.000.000")
                # FinInstrmQty (51000) wins over TradQty (40000) — the
                # TRADED quantity, labeled as such
                self.assertEqual(rows[0][2]["text"], "51.000")
                self.assertIn("NEGOCIADA", rows[0][2]["tooltip"])
                self.assertIn("NÃO o interesse aberto",
                              rows[0][2]["tooltip"])
                # the OI — the LATEST session's OpnIntrst (446700, not
                # the 100500 of 09/12), the FINANCIAL segment only
                self.assertEqual(rows[0][3]["text"], "446.700")
                self.assertEqual(rows[1][3]["text"], "91.000")
                # the contract with no derivatives row reads '—'
                self.assertEqual(rows[2][3], "—")
                self.assertEqual(rows[2][1], "—")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_volume_oi_ranking_columns_absent_honest(self):
        """The probed-columns contract — a vintage trades.db WITHOUT
        FinInstrmQty/TradQty keeps answering the columns it owns (the
        Último/Vol ride on — the probed read never sinks with an absent
        column); the traded-quantity column reads the honest '—', and a
        missing derivatives.db leaves the OI '—' (a missing source is
        never a zero). A DB owning TradQty but not FinInstrmQty keeps
        answering the TradQty (the requirement's FinInstrmQty/TradQty
        fallback chain)."""
        import os
        import tempfile
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            # PHASE 1 — a trades table with NEITHER quantity column (a
            # vintage lacking FinInstrmQty AND TradQty) and no
            # derivatives.db at all
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETROQ27", "STOCK FUTURE", "", "", "PETR4",
                 "BRPETROQ27FUT", "FINANCIAL", "FUTURE", "", self._Q,
                 "", "", "2026-01-02", self._Q),
            ])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric",
                              "OscnPctg", "NtlFinVol"],
                         [("PETROQ27", "2026-12-10", "39,10", "1,00",
                           "150000000,00")])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                rank = [s for s in out["sections"]
                        if s["title"] == "Volume e OI (último pregão)"][0]
                rows = rank["rows"]
                # the volume still answers (the probed read owns it);
                # the traded quantity reads '—'
                self.assertEqual(rows[0][1]["text"], "150.000.000")
                self.assertEqual(rows[0][2], "—")
                # no derivatives.db — the OI reads '—', never a zero
                self.assertEqual(rows[0][3], "—")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

        # PHASE 2 — a trades table owning TradQty but NOT FinInstrmQty:
        # the traded quantity falls back to the TradQty (the honest
        # FinInstrmQty/TradQty chain, never a '—' when a column owns it)
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETROQ27", "STOCK FUTURE", "", "", "PETR4",
                 "BRPETROQ27FUT", "FINANCIAL", "FUTURE", "", self._Q,
                 "", "", "2026-01-02", self._Q),
            ])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric",
                              "OscnPctg", "NtlFinVol", "TradQty"],
                         [("PETROQ27", "2026-12-10", "39,10", "1,00",
                           "150000000,00", "40000")])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                rank = [s for s in out["sections"]
                        if s["title"] == "Volume e OI (último pregão)"][0]
                rows = rank["rows"]
                self.assertEqual(rows[0][2]["text"], "40.000")
                # the code pins — the probed column set
                self.assertIn("_TRADE_COLS = (\"LastPric\", \"OscnPctg\","
                              " \"NtlFinVol\", \"TradQty\",", self.EXTRA)
                self.assertIn('if "FinInstrmQty" in vals:', self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 3. the basis read ────────────────────────────────────────────
    def test_the_basis_honest_dash_and_annualized(self):
        """The roadmap's (c) — basis = future Último − the underlying's
        à-vista close (the spot resolution rides the underlying first,
        then the issuer's own ON/PN/UNIT classes); the ANNUALIZED basis
        = basis ÷ spot × (252 ÷ dias restantes) when spot > 0 and the
        countdown answers; the honest '—' when either leg is missing
        (no Último · no spot · no maturity).

        [1.0.0.36] THE FROZEN COUNTDOWN (the shifted-clock runs' bomb):
        the fixture's contracts mature 2027-06-18 while the countdown
        read the live clock — at any date past maturity the annualized
        cell and the test's own expectation drift apart. The
        service's ONE clock seam (extra._today) is frozen to the
        fixtures' world (late 2026), and the test's own countdown
        read rides the same date."""
        import datetime as _dt
        import os
        import tempfile
        from unittest import mock
        from webui.services._fmt import fmt_num as _fmt
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra import extra as _xmod
        from webui.services.extra.extra import ExtraService
        _frozen = _dt.date(2026, 12, 15)
        with mock.patch.object(_xmod, "_today", lambda: _frozen), \
                tempfile.TemporaryDirectory() as td:
            self._build_futures_root(td)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                basis = [s for s in out["sections"]
                         if s["title"] == "Basis vs spot (fechamento)"][0]
                self.assertEqual(
                    basis["columns"],
                    ["Ticker", "Último (futuro)", "Spot (fech.)",
                     "Basis (R$)", "Basis anualizado"])
                rows = basis["rows"]
                # PETROQ27 — 39,10 against the PETR4 close 38,50
                self.assertEqual(rows[0][1]["text"], "39,10")
                self.assertEqual(rows[0][2]["text"], "38,50")
                self.assertEqual(rows[0][3]["text"], "0,60")
                days = (_dt.date(2027, 6, 18) - _frozen).days
                exp = 0.60 / 38.50 * (252.0 / days) * 100.0
                self.assertEqual(rows[0][4]["text"],
                                 _fmt(exp, decimals=2) + "%")
                # PETRZ27 — a different Último, the SAME spot leg
                self.assertEqual(rows[1][3]["text"], "1,70")
                # PETRN00 — no Último: the derived cells read '—' (the
                # spot leg itself still answers — it is the underlying's
                # own read, not the contract's)
                self.assertEqual(rows[2][1], "—")
                self.assertEqual(rows[2][3], "—")
                self.assertEqual(rows[2][4], "—")
                # the EOD label rides the read
                self.assertIn("fechamento", basis["note"])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

        # PHASE 2 — no cotahist at all: the spot leg reads '—' and the
        # basis with it (the honest '—', never a fabricated spot)
        with mock.patch.object(_xmod, "_today", lambda: _frozen), \
                tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            self._build_futures_root(td)
            (b3 / "cotahist.db").unlink()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "stock_futures")
                basis = [s for s in out["sections"]
                         if s["title"] == "Basis vs spot (fechamento)"][0]
                for row in basis["rows"]:
                    self.assertEqual(row[2], "—")
                    self.assertEqual(row[3], "—")
                    self.assertEqual(row[4], "—")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 4. the rights' TERP/V_right/prazo/arbitragem ────────────────
    def test_the_terp_v_right_exact_and_the_missing_spot(self):
        """The roadmap's rights item — TERP = (P + r·S)/(1+r) and
        V_right = (P − S)/(1+r) off the subscriptions row's own
        percentage/price_unit with P = the class's cotahist à-vista
        close (a REFERENCE read — fechamento EOD, labeled as such); the
        exact value when the spot answers, the honest '—' when it
        does not; the prazo countdown (the 9999 sentinel → '—', a
        past deadline → 'encerrado'); the arbitrage = the direito's
        market Último vs the theoretical.

        [1.0.0.36] THE FROZEN COUNTDOWN (the shifted-clock runs' bomb):
        the fixture's prazo 2027-03-01 read the live clock — past it
        the cell reads 'encerrado' while the test expected a
        countdown. The service's ONE clock seam (extra._today) is
        frozen to the fixtures' world (late 2026); the test's own
        countdown read rides the same date."""
        import datetime as _dt
        import os
        import tempfile
        from unittest import mock
        from webui.services._fmt import fmt_num as _fmt
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra import extra as _xmod
        from webui.services.extra.extra import ExtraService
        _frozen = _dt.date(2026, 12, 15)
        with mock.patch.object(_xmod, "_today", lambda: _frozen), \
                tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._subscriptions(b3, [
                # P = 50 (the seeded close), r = 0.20, S = 38:
                # TERP = (50 + 7.6)/1.2 = 48.00 · V_right = 12/1.2 = 10
                ("PETR4", "ESUB", "BRPETRACNOR9", "2026-07-29",
                 "2026-08-04", 20.0, "BRPETRACNOR9", 38.0,
                 "2027-03-01", "2027-01-10 a 2027-02-20", ""),
                # the 9999 sentinel prazo + a class the cotahist never
                # answered (PETR11) — TERP/Teórico read '—' honestly
                ("PETR11", "ESUB", "BRPETRACNOR9", "2026-07-29",
                 "2026-08-04", 20.0, "BRPETRACNOR9", 38.0,
                 "9999-12-31", "2027-01-10 a 2027-02-20", ""),
                # a past deadline — 'encerrado'
                ("PETR3", "ESUB", "BRPETRACNOR3", "2026-07-29",
                 "2026-08-04", 20.0, "BRPETRACNOR3", 38.0,
                 "2026-01-10", "2026-01-05 a 2026-01-09", ""),
            ])
            self._cotahist(b3, [("PETR4", "2026-12-10", 50.0)])
            # the direito's own market Último (PETR4D — the class + 'D'
            # the house's own direito vocabulary): 12.00 against the
            # theoretical 10.00 → +20,00%
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric", "OscnPctg",
                              "NtlFinVol", "TradQty"],
                         [("PETR4D", "2026-12-10", "12,00", "1,00",
                           "1000,00", "500")])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                subs = xs._subscriptions_for("PETR4")
                self.assertEqual(len(subs), 3)
                # the column contract — the four new cells APPENDED
                # after ISIN emitido (the historical indices keep)
                self.assertEqual(len(subs[0]), 13)
                # the rows key by their Classe (the SQL orders by the
                # approved date then the ticker — PETR11 · PETR3 · PETR4)
                by_cls = {r[0]["text"]: r for r in subs}
                self.assertEqual(set(by_cls), {"PETR4", "PETR11", "PETR3"})
                # TERP/Teórico — the exact values (P=50, r=0.2, S=38)
                self.assertEqual(by_cls["PETR4"][9]["text"],
                                 _fmt(48.0, decimals=2))
                self.assertEqual(by_cls["PETR4"][10]["text"],
                                 _fmt(10.0, decimals=2))
                self.assertIn("(P + r·S)/(1+r)", by_cls["PETR4"][9]["tooltip"])
                self.assertIn("FECHAMENTO", by_cls["PETR4"][9]["tooltip"])
                # the prazo countdown — the SAME frozen clock both
                # sides read
                exp = (_dt.date(2027, 3, 1) - _frozen).days
                self.assertEqual(by_cls["PETR4"][11]["text"], str(exp))
                # the arbitrage — the direito's Último (12) vs the
                # theoretical (10) → +20%
                self.assertEqual(by_cls["PETR4"][12]["text"], "20,00%")
                # the sentinel prazo + the class without a close
                self.assertEqual(by_cls["PETR11"][9], "—")
                self.assertEqual(by_cls["PETR11"][10], "—")
                self.assertEqual(by_cls["PETR11"][11]["text"], "—")
                self.assertEqual(by_cls["PETR11"][12]["text"], "—")
                # the past deadline — 'encerrado'
                self.assertEqual(by_cls["PETR3"][11]["text"], "encerrado")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

        # PHASE 2 — no cotahist: every TERP/Teórico/Arbitragem reads
        # the honest '—' (the prazo still answers — it needs no spot)
        with mock.patch.object(_xmod, "_today", lambda: _frozen), \
                tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._subscriptions(b3, [
                ("PETR4", "ESUB", "BRPETRACNOR9", "2026-07-29",
                 "2026-08-04", 20.0, "BRPETRACNOR9", 38.0,
                 "2027-03-01", "2027-01-10 a 2027-02-20", "")])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                subs = ExtraService()._subscriptions_for("PETR4")
                self.assertEqual(subs[0][9], "—")
                self.assertEqual(subs[0][10], "—")
                self.assertEqual(subs[0][12]["text"], "—")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_rights_subtab_carries_the_new_columns(self):
        """The rights _subtab wiring — the subscriptions table carries
        the four new columns (TERP (ref.) · Teórico (ref.) · Prazo ·
        Arbitragem) and the note labels the reads referência
        (fechamento) — never live."""
        import os
        import tempfile
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETR4D", "RIGHTS", "PETROLEO BRASILEIRO S.A.",
                 "PETR4", "", "BRPETRACNOR1", "CASH", "EQUITY-CASH", "",
                 "2027-03-01", "", "", "2027-01-10", "2027-03-01"),
            ])
            self._subscriptions(b3, [
                ("PETR4", "ESUB", "BRPETRACNOR9", "2026-07-29",
                 "2026-08-04", 20.0, "BRPETRACNOR9", 38.0,
                 "2027-03-01", "2027-01-10 a 2027-02-20", "")])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "rights")
                hist = [s for s in out["sections"]
                        if s["title"] == "Histórico de subscrições (B3)"][0]
                self.assertEqual(
                    hist["columns"][-4:],
                    ["TERP (ref.)", "Teórico (ref.)", "Prazo",
                     "Arbitragem"])
                self.assertIn("referência, EOD", hist["note"])
                # the row itself renders — 13 cells
                self.assertEqual(len(hist["rows"][0]), 13)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 5. the receipts' ratio-gated premium ─────────────────────────
    def test_the_receipts_premium_unconfirmed_ratio(self):
        """The roadmap's receipts item — the premium/desconto reads '—'
        with the 'razão de conversão não confirmada' note when the
        instruments catalog carries NO ratio column (the PRAGMA probe
        answers nothing): NEVER an assumed 1:1."""
        import os
        import tempfile
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETR34", "RECEIPT", "PETROLEO BRASILEIRO S.A.", "AAPL",
                 "", "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "",
                 "", "2020-01-01", ""),
            ])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric", "OscnPctg",
                              "NtlFinVol", "TradQty"],
                         [("PETR34", "2026-12-10", "510,00", "1,00",
                           "1000,00", "10")])
            self._cotahist(b3, [("PETR4", "2026-12-10", 38.50)])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "receipts")
                prem = [s for s in out["sections"]
                        if s["title"] == "Prêmio vs subjacente (conversão)"][0]
                self.assertEqual(
                    prem["columns"],
                    ["Ticker", "Último (mercado)", "Subjacente (fech.)",
                     "Razão de conversão", "Paridade (R$)",
                     "Prêmio/desconto"])
                row = prem["rows"][0]
                self.assertEqual(row[1]["text"], "510,00")
                self.assertEqual(row[2]["text"], "38,50")
                # the unconfirmed ratio — '—' with the note, NEVER a
                # 1:1 (the parity and the premium read '—' with it)
                self.assertEqual(row[3]["text"], "—")
                self.assertIn("não confirmada", row[3]["tooltip"])
                self.assertEqual(row[4], "—")
                self.assertEqual(row[5], "—")
                self.assertIn("razão de conversão não confirmada",
                              prem["note"])
                self.assertIn("NUNCA um 1:1 assumido", prem["note"])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_receipts_premium_confirmed_ratio(self):
        """With a probed ratio column (CnvrsnFact) answering, the
        premium rides the ACTUAL ratio — paridade = spot × razão and
        prêmio = (Último − paridade) ÷ paridade."""
        import os
        import tempfile
        from webui.services._fmt import fmt_num as _fmt
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", "", "0.5"),
                ("PETR34", "RECEIPT", "PETROLEO BRASILEIRO S.A.", "AAPL",
                 "", "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "",
                 "", "2020-01-01", "", "0.5"),
            ], extra_cols=["CnvrsnFact"])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric", "OscnPctg",
                              "NtlFinVol", "TradQty"],
                         [("PETR34", "2026-12-10", "20,00", "1,00",
                           "1000,00", "10")])
            self._cotahist(b3, [("PETR4", "2026-12-10", 38.50)])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "receipts")
                prem = [s for s in out["sections"]
                        if s["title"] == "Prêmio vs subjacente (conversão)"][0]
                row = prem["rows"][0]
                # razão 0,5 · spot 38,50 → paridade 19,25
                self.assertEqual(row[3]["text"], _fmt(0.5, decimals=2))
                self.assertEqual(row[4]["text"], _fmt(19.25, decimals=2))
                # prêmio = (20 − 19,25)/19,25 = +3,90%
                self.assertEqual(
                    row[5]["text"],
                    _fmt((20.0 - 19.25) / 19.25 * 100.0, decimals=2) + "%")
                self.assertIn("CnvrsnFact", row[3]["tooltip"])
                # the code pin — the probed candidates + the resolver
                self.assertIn('_RATIO_COLS = ("CnvrsnFact", "ConvFact",',
                              self.EXTRA)
                self.assertIn("def _ratio_of_row(r: dict[str, Any])",
                              self.EXTRA)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── 6. the warrants' multiplier-gated moneyness ──────────────────
    def test_the_warrants_moneyness_unconfirmed_multiplier(self):
        """The roadmap's warrants item — strike (ExrcPric, the
        thousands-rule parse) against the underlying's à-vista close;
        the moneyness/intrinsic/premium read '—' when the multiplier is
        UNCONFIRMED (no ratio column in the catalog — never an assumed
        1); the raw legs (strike · spot · Último) still answer."""
        import os
        import tempfile
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", ""),
                ("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A.",
                 "PETR4", "", "BRPETRACNOR2", "CASH", "EQUITY-CASH",
                 "26,00", "2027-06-18", "", "", "2026-11-01",
                 "2027-06-18"),
            ])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric", "OscnPctg",
                              "NtlFinVol", "TradQty"],
                         [("PETR12", "2026-12-10", "30,00", "1,00",
                           "1000,00", "10")])
            self._cotahist(b3, [("PETR4", "2026-12-10", 38.50)])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "warrants")
                mny = [s for s in out["sections"]
                       if s["title"] == "Moneyness vs subjacente"][0]
                self.assertEqual(
                    mny["columns"],
                    ["Ticker", "Strike", "Spot (fech.)", "Spot − strike",
                     "Intrínseco", "Último (mercado)",
                     "Prêmio s/ intrínseco"])
                row = mny["rows"][0]
                # the raw legs — the strike (the comma-PT-BR string,
                # the [v2.2.1.2] currency rule) and the spot close
                self.assertEqual(row[1]["text"], "26,00")
                self.assertEqual(row[2]["text"], "38,50")
                self.assertEqual(row[5]["text"], "30,00")
                # the multiplier is UNCONFIRMED — the moneyness, the
                # intrinsic and the premium all read '—' (never an
                # assumed 1)
                self.assertEqual(row[3], "—")
                self.assertEqual(row[4]["text"], "—")
                self.assertEqual(row[6], "—")
                self.assertIn("nunca um 1 assumido",
                              row[4]["tooltip"])
                self.assertIn("nunca um 1 assumido", mny["note"])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_warrants_moneyness_confirmed_multiplier(self):
        """With the probed multiplier answering (CnvrsnFact = 2): spot −
        strike = 12,50 · intrinsic = máx(12,50, 0) × 2 = 25,00 · the
        premium over the intrinsic = (30 − 25)/25 = +20%."""
        import os
        import tempfile
        from webui.services._fmt import fmt_num as _fmt
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True, exist_ok=True)
            self._instruments(b3, [
                ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
                 "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
                 "2020-01-01", "", "2"),
                ("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A.",
                 "PETR4", "", "BRPETRACNOR2", "CASH", "EQUITY-CASH",
                 "26,00", "2027-06-18", "", "", "2026-11-01",
                 "2027-06-18", "2"),
            ], extra_cols=["CnvrsnFact"])
            self._trades(b3, ["TckrSymb", "RptDt", "LastPric", "OscnPctg",
                              "NtlFinVol", "TradQty"],
                         [("PETR12", "2026-12-10", "30,00", "1,00",
                           "1000,00", "10")])
            self._cotahist(b3, [("PETR4", "2026-12-10", 38.50)])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("PETR4", "warrants")
                mny = [s for s in out["sections"]
                       if s["title"] == "Moneyness vs subjacente"][0]
                row = mny["rows"][0]
                self.assertEqual(row[3]["text"], _fmt(12.50, decimals=2))
                self.assertEqual(row[4]["text"], _fmt(25.00, decimals=2))
                self.assertEqual(row[6]["text"],
                                 _fmt(20.0, decimals=2) + "%")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


class TestTheV2218Round(unittest.TestCase):
    """[v2.2.1.18] — U2 (the stock-future's three market tables sit
    side by side) + U3 (the block-trading table is the CURRENT ticker's
    own lots only — the PETR3 page never shows PETR4's lots)."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.CONTRACT = _read("webui/adapters/contract.py")
        cls.JS = WEBUI_JS
        cls.CSS = _read("webui/static/css/app.css")

    def test_block_trading_is_the_current_tickers_own_lots(self):
        """The subtab's rows filter to the page's own ticker prefix
        (PETR4 page → PETR4M/PETR4Q; never PETR3's lots), and the
        capability count rides the SAME filter (a sibling class's lot
        never lights this page's tab)."""
        self.assertIn('if bucket_id == "block_trading":', self.EXTRA)
        self.assertIn(
            '.startswith(own)]', self.EXTRA)
        # the capability's own-class count (the tab lights only when
        # THIS ticker's class carries a lot)
        self.assertIn('if b["id"] == "block_trading":', self.EXTRA)
        self.assertIn('.startswith(tk))', self.EXTRA)

    def test_the_three_market_tables_ride_side_by_side(self):
        """Calendário de rolagem · Volume e OI · Basis vs spot — the
        three consecutive marked tables share ONE responsive grid row
        (the layout='side-by-side' mechanism; val-side-grid)."""
        self.assertIn('layout: str = ""', self.CONTRACT)
        self.assertIn('if layout:\n        out["layout"] = layout',
                      self.CONTRACT)
        for title in ('"Calendário de rolagem"', '"Volume e OI (último pregão)"',
                      '"Basis vs spot (fechamento)"'):
            self.assertIn(title, self.EXTRA)
        self.assertIn('layout="side-by-side"', self.EXTRA)
        self.assertIn("val-side-grid", self.CSS)

    def test_the_identity_card_carries_the_company_icon(self):
        """The company header rides the icones-b3 logo (derived URL,
        onerror-hidden); the template + CSS own the rendering."""
        HDR = _read("skills/cvm/_shared_report/company_header.py")
        CARD = _read("webui/templates/partials/identity_card.html")
        self.assertIn("icones-b3", HDR)
        self.assertIn("raw.githubusercontent.com", HDR)
        self.assertIn('class="identity-icon"', CARD)
        self.assertIn("onerror", CARD)
        self.assertIn(".identity-icon {", self.CSS)
        self.assertIn(".identity-icon-row {", self.CSS)


class TestTheV2221Round(unittest.TestCase):
    """[v2.2.2.1] THE HONEST-PAINEL + VLMO-PERF + SPINOFF-ORGANIZE
    ROUND — the user's stock-future chart ask (the family Σ GONE from
    that page, the volumes as COLUMNS — openai's review asked for the
    behavioral pins this class now carries), the month-code vocabulary
    table beyond the Q26 example (X26 · Z26 · F27), and the
    after-hours Preço médio dashed line with its honest gap."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")

    @staticmethod
    def _trades(b3: Path, rows: list[tuple]) -> None:
        import sqlite3
        c = sqlite3.connect(str(b3 / "trades.db"))
        c.execute("CREATE TABLE trades (TckrSymb,RptDt,LastPric,"
                  "OscnPctg,NtlFinVol,TradQty)")
        c.executemany("INSERT INTO trades VALUES (" +
                      ",".join("?" * 6) + ")", rows)
        c.commit()
        c.close()

    @staticmethod
    def _after_hours(b3: Path, rows: list[tuple]) -> None:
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

    # ── the month-code vocabulary (openai's table, behavioral) ──────
    def test_the_month_label_vocabulary_beyond_the_q26_example(self):
        """openai's review on v2.2.2.0 — the tests only pinned the Q26
        example; the vocabulary reads its own table now: X26 → nov/26,
        Z26 → dez/26 (the December letter the .12 round added), F27 →
        jan/27 (the year rollover), and a ticker without the future
        shape answers '' (the table's own Mês cell renders the honest
        '—' for it)."""
        from webui.services.extra.extra import _fut_month_label
        self.assertEqual(_fut_month_label("PETROQ26"), "ago/26")
        self.assertEqual(_fut_month_label("PETRX26"), "nov/26")
        self.assertEqual(_fut_month_label("PETRZ26"), "dez/26")
        self.assertEqual(_fut_month_label("PETRF27"), "jan/27")
        # a non-future ticker carries no month to name
        self.assertEqual(_fut_month_label("PETR4"), "")
        self.assertEqual(_fut_month_label(""), "")
        # the honest '—' cell rides when the label is empty (the
        # futures table's own non-shape rows)
        self.assertIn("if m_lbl else \"—\")", self.EXTRA)

    # ── the stock-future chart: COLUMNS, no family Σ ───────────────
    def test_the_stock_future_chart_is_columns_without_the_family_sum(self):
        """[v2.2.2.1] U-C — the user's ask on the stock-future page
        ("remove from chart volume da familia" + "make the volumes just
        columns instead of stepped areas"): the family Σ dataset is
        GONE there, every top-3 contract's volume rides as a BAR
        (type 'bar', no stepped/fill keys, the same left R$ axis), and
        the month-labeled price lines keep the right axis. The GENERIC
        family pages keep the v2.2.2.0 Σ stepped area (that ask stays
        — pinned here too)."""
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # two contracts × two sessions (the chart needs its window)
            self._trades(b3, [
                ("PETROQ26", "2026-12-09", "38,45", "1,23",
                 "123456789,00", "45000"),
                ("PETROQ26", "2026-12-10", "39,10", "1,69",
                 "150000000,00", "51000"),
                ("PETRU26", "2026-12-09", "37,90", "1,10",
                 "98000000,00", "32000"),
                ("PETRU26", "2026-12-10", "38,30", "1,05",
                 "112000000,00", "36000"),
                # the generic family page's own rows (the Σ test reads
                # the rights bucket on the same window)
                ("PETR11", "2026-12-09", "0,28", "1,20", "1000,00",
                 "3000"),
                ("PETR11", "2026-12-10", "0,29", "3,57", "2000,00",
                 "4000"),
                ("PETR12", "2026-12-09", "0,11", "0,50", "400,00",
                 "900"),
                ("PETR12", "2026-12-10", "0,12", "9,09", "700,00",
                 "800"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                rows = [{"TckrSymb": "PETROQ26"}, {"TckrSymb": "PETRU26"}]
                # THE STOCK-FUTURE PAGE — columns, no Σ
                chart = ExtraService()._trades_history_chart(
                    rows, {}, bucket_id="stock_futures")
                self.assertIsNotNone(chart)
                ds = chart["chart_data"]["data"]["datasets"]
                labels = [d["label"] for d in ds]
                self.assertNotIn("Σ Vol. (R$) da família", labels)
                vols = [d for d in ds if d["label"].startswith("Vol. (R$) —")]
                self.assertEqual(len(vols), 2)   # one per contract
                for v in vols:
                    self.assertEqual(v["type"], "bar")
                    self.assertNotIn("stepped", v)
                    self.assertNotIn("fill", v)
                    self.assertEqual(v["yAxisID"], "y")
                    self.assertTrue(v["backgroundColor"].endswith("0.45)"))
                # the price lines read the MÊS label on the right axis
                lines = [d for d in ds if "Último" not in d["label"]
                         and not d["label"].startswith("Vol.")]
                self.assertEqual(
                    {d["label"] for d in lines},
                    {"ago/26 — PETROQ26", "set/26 — PETRU26"})
                self.assertEqual({d["yAxisID"] for d in lines}, {"y1"})
                # the column order: the volume bars ride FIRST so the
                # price lines paint ON TOP of them
                self.assertTrue(labels[0].startswith("Vol. (R$) —"))

                # THE GENERIC FAMILY PAGE — the Σ stepped area stays
                fam = ExtraService()._trades_history_chart(
                    [{"TckrSymb": "PETR11"}, {"TckrSymb": "PETR12"}], {},
                    bucket_id="rights")
                fds = fam["chart_data"]["data"]["datasets"]
                self.assertEqual(fds[0]["label"], "Σ Vol. (R$) da família")
                self.assertTrue(fds[0]["stepped"])
                self.assertTrue(fds[0]["fill"])
                # …and no per-ticker volume columns ride the generic page
                self.assertEqual(
                    [d for d in fds if d["label"].startswith("Vol. (R$) —")],
                    [])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    # ── the after-hours dashed line + its honest gap ────────────────
    def test_the_after_hours_avg_line_is_dashed_and_keeps_gaps(self):
        """openai's review on v2.2.2.0 — the Preço médio series needs
        its behavioral pin: the dataset EXISTS with borderDash, and a
        session whose source row carries no TradAvrgPric keeps a NULL
        point (the gap — never an invented value)."""
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # the 24/08 session carries NO TradAvrgPric (the None gap);
            # the 26/08 one carries it — the line paints one point and
            # keeps one gap.
            self._after_hours(b3, [
                ("AXIA3", "2026-08-24", "52,64", "-1,00", "52,60",
                 "52,80", None, "8", "121071,00"),
                ("AXIA3", "2026-08-26", "53,49", "-0,44", "53,40",
                 "53,60", "53,45", "56", "898685,00"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().after_hours("AXIA3")
                chart = out["sections"][0]
                self.assertEqual(chart.get("type"), "chart")
                ds = {d["label"]: d for d in
                      chart["chart_data"]["data"]["datasets"]}
                self.assertIn("Preço médio — AXIA3", ds)
                avg = ds["Preço médio — AXIA3"]
                self.assertEqual(avg["borderDash"], [6, 4])
                self.assertEqual(avg["yAxisID"], "y1")
                # the honest gap: the 24/08 session keeps None (never
                # an invented average), the 26/08 one paints 53.45
                self.assertEqual(avg["data"], [None, 53.45])
                # the Último line rides beside it (both points real)
                self.assertEqual(ds["Último — AXIA3"]["data"],
                                 [52.64, 53.49])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


class TestTheSimWidgets10019Round(unittest.TestCase):
    """[1.0.0.19] THE PANEL NOTE'S OTHER HALF + THE COVERING BUY + THE
    PRICE PROVENANCE — the sim widget round's three asks (openai P2's
    deferred note, the roadmap's "short-covering breakdown", and the
    "date-aware prices" label half the silent cadence could ship
    without an engine change)."""

    @classmethod
    def setUpClass(cls):
        cls.JS = WEBUI_JS
        cls.CSS = _read("webui/static/css/app.css")

    def test_the_stored_failure_note_renders_when_the_section_opens(self):
        """openai P2 — the .18 marker's open tail: a failed tick recorded
        only a stamp nobody read back; the panel's note existed solely
        as the OPEN-panel write. The record keeps the WHOLE message now,
        and the deferred render fires when the section SHOWS ITSELF
        (the section's `hidden` flip + the carteira boot's form
        re-render — the same-section re-open path that never flips
        `hidden`). The widget's own re-render restores the same note."""
        # the record keeps the whole message (not just the stamp)
        self.assertIn(
            "_simCadenceFailed[scopeKey] = { at: Date.now(), msg: msg };",
            self.JS)
        # the deferred render: one observer on the section's hidden
        # flip, one on the form's body (the boot re-renders it on every
        # arrival — the early-return re-open path never flips `hidden`)
        self.assertIn("var _paintStoredFailure = function()", self.JS)
        self.assertIn(
            "document.getElementById('sp-sec-sim')", self.JS)
        self.assertIn(
            ".observe(sec, { attributes: true, attributeFilter: ['hidden'] });",
            self.JS)
        self.assertIn(".observe(form, { childList: true });", self.JS)
        # the honesty gates — a standing result to call stale…
        self.assertIn("if (!slot.result) return;   "
                      "// no standing read — nothing is stale", self.JS)
        # …and a failure not older than the result's own save (a manual
        # re-run after the failure refreshed the prices — the note
        # describes a dead state and stays dead)
        self.assertIn(
            "if (Date.parse(slot.savedAt || '') > (rec.at || 0) + 2000)"
            " return;", self.JS)
        # the widget's own twin — a grid rebuild re-rendered the span
        # hidden while the record still said stale
        self.assertIn("var _failRec = _simCadenceFailed[scopeKey];",
                      self.JS)
        self.assertIn(
            "Date.parse(slot.savedAt || '') < (_failRec.at || 0) + 2000",
            self.JS)

    def test_the_scope_fence_on_the_panel_write_and_clear(self):
        """The .18 write checked only open + section — a failure on ANY
        scope painted the note on whatever scope the panel happened to
        show; the clear wiped ANY matching message with no say on whose
        it was. Both own the open + section + scope triple now (the
        _simCadenceVisible contract)."""
        # the write: the carteira's own scope must match the slot that
        # failed
        self.assertIn(
            "&& window.__cartSimScopeNow() === scopeKey) {\n"
            "      cap.textContent = msg;", self.JS)
        # the clear: the matching-message test AND the scope triple
        self.assertIn(
            "cap.textContent.indexOf('Cotações automáticas') >= 0\n"
            "        && window._sidePanel && window._sidePanel.open",
            self.JS)
        self.assertIn(
            "&& window.__cartSimScopeNow() === scopeKey) {\n"
            "      cap.textContent = '';", self.JS)

    def test_the_covering_buy_splits_its_legs(self):
        """The roadmap's "short-covering breakdown" — the row blended
        the legs; a covering BUY over a SHORT reads as the close it is:
        the buy-to-close piece (fechou X de Y) and the buy-to-open
        excess (abriu W) — the realized column keeps the closed lot's
        own P/L (the engine computes delta_realized exactly so). The
        legs derive from the payload's before-pair, no engine change."""
        # the gate — a BUY whose qty_before is the short standing when
        # it landed (a rounding residue is not a short)
        self.assertIn("var qb = parseFloat(t.qty_before);", self.JS)
        self.assertIn(
            "if (t.type !== 'sell' && isFinite(qb) && qb < -0.001) {",
            self.JS)
        # the legs — fechou X de Y · abriu W, PT-BR formatted (the
        # table's own qty convention: integer plain, else 2 decimals,
        # thousands dotted)
        self.assertIn("var legBr = function(n) {", self.JS)
        self.assertIn("var cov = Math.min(q, -qb);", self.JS)
        self.assertIn(
            "legs = 'fechou ' + legBr(cov) + ' de ' + esc(t.qty_br) +",
            self.JS)
        self.assertIn("(opn > 0 ? ' · abriu ' + legBr(opn) : '')",
                      self.JS)
        # the row reads as the CLOSE: the muted breakdown under the qty
        # + the op icon's own honest tooltip
        self.assertIn(
            "(legs ? '<br><span class=\"muted\">' + legs + '</span>'"
            " : '')", self.JS)
        self.assertIn("'Compra que fecha a position vendida'", self.JS)
        # the realized column keeps the closed piece's own P/L
        self.assertIn("_hsDeltaHtml(t.delta_realized_br)", self.JS)

    def test_the_price_provenance_label_per_run(self):
        """The roadmap's "date-aware prices" — the label half the
        silent cadence ships without an engine change: every
        operation's Preço wears its source (ao vivo · último
        fechamento · informado) so a stale EOD close never presents as
        a current quote. The /price payload rides no session/refdate
        (the requested date only), so the EOD label carries none — the
        task's own 'if no date rides, use the label without the
        date'."""
        # the resolver — a property on the cadence coordinator (the
        # round adds NO new top-level name; the carteira's own form
        # half — another file's round — reads the same cache)
        self.assertIn("_simCadence.provFor = function(j) {", self.JS)
        self.assertIn(
            "fetch('/api/webui/portfolio/price?ticker=' + "
            "encodeURIComponent(tk) +", self.JS)
        # source "cotação" + the live flag = ao vivo; anything else =
        # último fechamento
        self.assertIn(
            "var live = !!(q && q.ok && q.source === 'cotação' "
            "&& q.live);", self.JS)
        self.assertIn(
            "_simCadence.prov[tk] = { src: (live ? 'live' : 'eod'),",
            self.JS)
        # the 25s TTL sits under the 30s cadence — every tick
        # re-resolves; the inflight dedup keeps one flight per ticker
        self.assertIn("if (hit && now - hit.at < 25000) return;",
                      self.JS)
        self.assertIn("_simCadence.provBusy[tk] = true;", self.JS)
        # the repaint fence — a superseded run never repaints over a
        # newer paint
        self.assertIn("if (_homeSim.lastRes === j) {", self.JS)
        # the tick resolves its own auto prices (every surface reads
        # the same cache) + the widget's paint kicks it too
        self.assertEqual(self.JS.count("_simCadence.provFor(j);"), 2)
        # the badges — [1.0.0.52] THE DOT VOCABULARY (the user's ask:
        # "instead of ao vivo, use dots with colors like the other
        # cards on painel"): the ao vivo / último fechamento text
        # suffixes retired for the SAME liveDotHtml every painel card
        # owns (green ● = the live chain answered, red ○ = not on the
        # live chain — the last close); a user-typed price keeps the
        # muted "informado" text (it is not a quote at all)
        # [1.0.0.53] THE DOT LEADS THE PRICE (the user's ask: "you
        # added dots, but add it to the left side instead of right
        # side") — provDot renders BEFORE the price; the muted
        # "informado" label (a text, never a dot) stays after
        self.assertIn(
            "return ' <span class=\"muted\">informado</span>';",
            self.JS)
        self.assertIn(
            "return liveDotHtml({ live: true, stale: false },",
            self.JS)
        self.assertIn(
            "return liveDotHtml({ live: false, stale: false },",
            self.JS)
        self.assertIn("Preço simulado com a cotação ao vivo", self.JS)
        self.assertIn(
            "Sem cotação ao vivo — o último fechamento foi usado",
            self.JS)
        self.assertIn("+ provTxt(t.ticker) + '</td>'", self.JS)
        self.assertIn("'<td class=\"val-val\">' + provDot(t.ticker) +",
            self.JS)
        self.assertIn(".muted {", self.CSS)


class TestTheCarteiraSimTwin10019Round(unittest.TestCase):
    """[1.0.0.19] THE CARTEIRA SIDE PANEL'S OWN THREE TWINS — the
    per-trade legs, the form's price-provenance badges, and the payback
    tooltip's net pace. The widget round (TestTheSimWidgets10019Round
    above) landed the 🧪 widget's halves in 40-sim-widgets.js; the
    panel's own renderers in 70-carteira-page.js mirror the same
    vocabulary client-side (no engine change, no cross-module import —
    a small nested twin of the widget's own logic)."""

    @classmethod
    def setUpClass(cls):
        cls.JS = WEBUI_JS
        cls.CSS = _read("webui/static/css/app.css")
        cls.JS70 = _read("webui/static/js/modules/70-carteira-page.js")

    def test_the_per_trade_table_splits_the_same_legs(self):
        """The panel's own results table (renderSimResults) renders the
        same blended-qty row the widget's does — a covering BUY over a
        SHORT reads as the close it is: the buy-to-close piece (fechou
        X de Y) and the buy-to-open excess (abriu W), derived from the
        payload's own before-pair (cov = min(qty, −qty_before), opn =
        qty − cov), PT-BR formatted, the muted breakdown under the qty
        and the op icon's honest tooltip."""
        # the gate — a BUY whose qty_before is the short standing when
        # it landed (a rounding residue is not a short)
        self.assertIn("var qb = parseFloat(t.qty_before);", self.JS70)
        self.assertIn(
            "if (t.type !== 'sell' && isFinite(qb) && qb < -0.001) {",
            self.JS70)
        # the legs — fechou X de Y · abriu W, the widget's own
        # formatting twin (integer plain, else 2 decimals, thousands
        # dotted; the carteira's own parseBr reads qty_br)
        self.assertIn("var legBr = function(n) {", self.JS70)
        self.assertIn("var q = parseBr(t.qty_br);", self.JS70)
        self.assertIn("var cov = Math.min(q, -qb);", self.JS70)
        self.assertIn("var opn = q - cov;", self.JS70)
        self.assertIn(
            "legs = 'fechou ' + legBr(cov) + ' de ' + esc(t.qty_br) +",
            self.JS70)
        self.assertIn("(opn > 0 ? ' · abriu ' + legBr(opn) : '')",
                      self.JS70)
        # the muted breakdown under the qty + the op icon's own honest
        # tooltip
        self.assertIn(
            "(legs ? '<br><span class=\"muted\">' + legs + '</span>'"
            " : '')", self.JS70)
        self.assertIn("'Compra que fecha a position vendida'",
                      self.JS70)
        # BOTH twins live in the bundle now — the widget's and the
        # panel's (one derivation per side, mirrored, never imported)
        self.assertEqual(
            self.JS.count("var qb = parseFloat(t.qty_before);"), 2)
        self.assertEqual(
            self.JS.count("var cov = Math.min(q, -qb);"), 2)
        self.assertEqual(
            self.JS.count("'Compra que fecha a position vendida'"), 2)

    def test_the_forms_price_inputs_wear_the_provenance_suffix(self):
        """The panel's sim FORM price inputs gain the same provenance
        suffix the widget's results table paints (ao vivo · último
        fechamento · informado): a muted span next to each input,
        reading the SAME _simCadence.prov cache the cadence's own
        provFor fills — this side only READS the state the widget
        round exposes (no new resolution call; the widget round's
        count pin stays 2), an unanswered source paints NOTHING, and
        the badge flips to informado the moment the user types a
        price."""
        # the resolver — typed = informado (the tx form's own
        # empty-vs-typed read), else the cache's per-ticker source
        self.assertIn("function simProvTxt(r) {", self.JS70)
        self.assertIn(
            "if (String(r.price || '').replace(/\\D/g, ''))"
            " return 'informado';", self.JS70)
        self.assertIn(
            "var p = _simCadence.prov[r.ticker];", self.JS70)
        self.assertIn(
            "if (p && p.src === 'live') return 'ao vivo';", self.JS70)
        self.assertIn(
            "if (p && p.src === 'eod') return 'último fechamento';",
            self.JS70)
        # this side only READS — the resolution stays where the widget
        # round put it (the tick + the widget's own paint)
        self.assertNotIn("_simCadence.provFor", self.JS70)
        self.assertEqual(self.JS.count("_simCadence.provFor(j);"), 2)
        # the suffix span rides next to each price input (the .muted
        # vocabulary; ALWAYS rendered so the badge can appear in place
        # when the cache warms, hidden until a source answers)
        self.assertIn(
            "'<span class=\"muted\" data-sprov=\"' + i + '\"' +\n"
            "          (pv ? '' : ' style=\"display:none;\"') + '>' + "
            "esc(pv) + '</span>' +", self.JS70)
        # the badge flips WITH the typing (both row handlers) + the
        # cadence's tick repaints it beside the results — never a
        # stale source label beside a value it no longer describes
        self.assertEqual(self.JS70.count("paintSimProv();"), 3)
        self.assertIn(
            "renderSimResults(j);\n"
            "    // [1.0.0.19] the form's own badges ride the same tick",
            self.JS70)
        self.assertIn(".muted {", self.CSS)

    def test_the_payback_tooltip_reads_the_walks_own_pace(self):
        """The CUSTO COBERTO tooltip's parenthetical printed the YOC
        column's GROSS 12m figure (received_12m_br) while the years
        estimate divided by the walk's own NET surviving-lot pace —
        two numbers from different families. The rows carry
        recv_net_12m_br now (portfolio.py's own [1.0.0.19]); the
        parenthetical reads it, with the graceful fallback (an older
        row without the field keeps the old gross figure; never
        undefined)."""
        self.assertIn(
            "(r.recv_net_12m_br || r.received_12m_br ||"
            " 'sem recebimentos') + '), faltam ~' +", self.JS70)
        # the YOC 12m column's own tooltip keeps its OWN gross map —
        # netting is the walk's semantics, not the column's
        self.assertIn(
            "'Proventos 12m: ' + (r.received_12m_br || '—') +"
            " ' ÷ custo'", self.JS70)


# ══════════════════════════════════════════════════════════════════════════
# [1.0.0.19] THE DERIVATIVES MARKET-SIZE CONTEXT — the user's BDI pick
# (DerivativesMtM + DailyAverageDerivatives2, the derivatives_summary.db
# chapter): "o MtM diário das famílias de derivativos + as médias diárias
# dão o 'tamanho do mercado' que falta ao lado dos seus reads de posição em
# aberto — a régua que diz se o seu termo/opção é gota ou oceano". The 🧮
# Termo side (the 🧩 Opções overview twin lives in test_mercado.py).
# ══════════════════════════════════════════════════════════════════════════

class TestTheDerivativesMarketSize10019Round(unittest.TestCase):
    """The 🧮 Termo payload's own market-size context: the shared
    "Tamanho do mercado — Derivativos" table (the 9-period daily
    averages, R$ formatted) lands between the position charts and the
    Histórico, the MtM curve's one-line headline rides the KPI row as
    the Σ Valor de mercado, and the honest empty states name the
    fontes. The builders live in the Opções service (the spin-off
    boundary's one licensed home for the query_engine reader doors) —
    the Termo payload borrows them through the cross-service import."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")
        cls.OPTIONS = _read("webui/services/opcoes/options.py")

    # the seed — the live-verified shapes (the data task's own
    # test_bdi_market_size.py pins the same values): 3 series of the
    # SCS futures curve + the 9 periods of the daily averages, RptDt
    # injected first exactly as the sync would land them.
    MTM_COLS = ["TckrSymb", "XprtnDt", "ClnrDays", "AdjstdQtTax",
                "SwpDscntFctr", "MktVal"]
    MTM_ROWS = [
        ["SCSG701", "2027-02-01T00:00:00", "45", "15.375",
         "1.01921875", "49057.182278"],
        ["SCSF704", "2027-01-04T00:00:00", "17", "31.921",
         "1.015073805555555", "49257.5019928"],
        ["SCSH701", "2027-03-01T00:00:00", "73", "11.678",
         "1.023680388888888", "48843.3700036"],
    ]
    DAD_COLS = ["TckrSymb", "TotalWithMinis", "TotalNoMinis", "ColOrder"]
    DAD_ROWS = [
        ["Ano anterior", "53304500", "32874012", "9"],
        ["Dia", "51901504", "35144734", "1"],
        ["Mês", "44228588.64285714", "23384989", "2"],
        ["Mês anterior", "46112400", "24900110", "3"],
        ["Trimestre", "47800300", "27120050", "4"],
        ["Trimestre anterior", "48990120", "28110060", "5"],
        ["Semestre", "50100200", "30150025", "6"],
        ["Semestre anterior", "51220410", "31240015", "7"],
        ["Ano", "54566831.25311203", "33558926.493775934", "8"],
    ]

    @staticmethod
    def _seed_summary(root) -> None:
        """The derivatives_summary.db chapter through the REAL catalog
        machinery (connect + ensure_schema — the same seeding path the
        data task's tests ride; all TEXT, RptDt injected first)."""
        from data_sources.b3.api.catalog import connect, ensure_schema
        for source, cols, rows in (
                ("derivatives_mtm", TestTheDerivativesMarketSize10019Round
                 .MTM_COLS, TestTheDerivativesMarketSize10019Round
                 .MTM_ROWS),
                ("derivatives_daily_average",
                 TestTheDerivativesMarketSize10019Round.DAD_COLS,
                 TestTheDerivativesMarketSize10019Round.DAD_ROWS)):
            conn = connect(source, read_only=False)
            try:
                ensure_schema(conn, source, ["RptDt"] + cols)
                for r in rows:
                    conn.execute(
                        "INSERT INTO " + source + " ("
                        + ", ".join(["RptDt"] + cols) + ", _ingested_at)"
                        " VALUES (" + ", ".join(["?"] * (len(cols) + 2))
                        + ")",
                        ["2026-12-18"] + list(r) + ["2026-12-19T06:10:00"])
                conn.commit()
            finally:
                conn.close()

    @staticmethod
    def _seed_termo(root) -> None:
        """The page's own forward (AXIA3T over two sessions — the
        TestTheV2215TermoFences inline shape)."""
        import sqlite3
        b3 = root / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(b3 / "derivatives.db"))
        c.execute("""CREATE TABLE derivatives (
            TckrSymb TEXT, Asst TEXT, RptDt TEXT, OpnIntrst REAL,
            CurQty REAL, FwdPric REAL, SgmtNm TEXT)""")
        for d, oi, qty, val in (("2026-12-10", 100.0, 1000.0, 11500.0),
                                ("2026-12-11", 110.0, 1000.0, 11600.0)):
            c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?)",
                      ("AXIA3T", "AXIA", d, oi, qty, val,
                       "EQUITY FORWARD"))
        c.commit()
        c.close()

    def test_the_termo_payload_carries_the_market_size_context(self):
        """The BDI pick's own section on the termo payload: the
        market-WIDE daily averages table lands BETWEEN the position
        charts and the Histórico (beside the position reads it sizes —
        the section order the round's ask described), 9 periods R$
        formatted in the reader's own ColOrder. [1.0.0.25] the MtM
        curve's one-line headline left WITH the KPI row (the user's
        own widget verdict) — the régua's own numbers carry the
        market-size context now."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # the env var FIRST — the catalog seeding resolves the
            # db path through the SAME root the payload read rides
            # (a seed before the switch would land in the repo's own
            # database tree — the data-root guard's whole point)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                self._seed_termo(root)
                self._seed_summary(root)
                out = ExtraService().termo("AXIA3")
                self.assertEqual(out["status"], "ok")
                titles = [s.get("title") for s in out["sections"]]
                # the placement — beside the position reads: after the
                # charts, BEFORE the Histórico (the [v2.2.1.12] user's
                # own order keeps its pin: Histórico stays LAST)
                self.assertIn("Tamanho do mercado — Derivativos", titles)
                self.assertEqual(titles[-2],
                                 "Tamanho do mercado — Derivativos")
                self.assertEqual(titles[-1], "Histórico por pregão")
                sec = out["sections"][-2]
                self.assertEqual(sec["columns"],
                                 ["Período", "Total com minis (R$)",
                                  "Total sem minis (R$)"])
                # the 9 periods, the reader's ColOrder (the seed lands
                # shuffled), the seeded numbers R$ formatted
                self.assertEqual(len(sec["rows"]), 9)
                self.assertEqual(sec["rows"][0],
                                 ["Dia", "51.901.504,00",
                                  "35.144.734,00"])
                self.assertEqual(sec["rows"][1],
                                 ["Mês", "44.228.588,64",
                                  "23.384.989,00"])
                self.assertEqual(sec["rows"][-1],
                                 ["Ano anterior", "53.304.500,00",
                                  "32.874.012,00"])
                # the honest market-wide disclosure + the régua voice
                self.assertIn("como um todo", sec["description"])
                self.assertIn("gota ou oceano", sec["description"])
                self.assertIn("o termo da página", sec["description"])
                # the fonte note names the chapter + the pregão
                self.assertIn("derivatives_summary.db", sec["note"])
                self.assertIn("DailyAverageDerivatives2", sec["note"])
                self.assertIn("DerivativesMtM", sec["note"])
                self.assertIn("18/12/2026", sec["note"])
                # [1.0.0.25] THE WIDGET ROW IS GONE (the user's own
                # verdict): no KPI rides the payload — and no MtM
                # headline anywhere (the Σ number the row used to carry
                # left with it; the section's régua stays the context)
                self.assertEqual(out["kpis"], [])
                self.assertEqual(
                    [t for t in titles if "MtM" in t or "curva" in t], [])
                self.assertNotIn("147.158,05",
                                 json.dumps(out, default=str))
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_termo_market_size_empty_state_names_the_fontes(self):
        """No derivatives_summary.db → the section still renders (rows
        empty) with the honest note naming BOTH fontes — the context
        degrades alone, the position reads above it keep their own
        numbers. [1.0.0.25] the KPI row is gone with the widgets: the
        empty state rides the section's own note."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._seed_termo(root)
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().termo("AXIA3")
                self.assertEqual(out["status"], "ok")
                sec = [s for s in out["sections"] if s.get("title")
                       == "Tamanho do mercado — Derivativos"]
                self.assertTrue(sec, "the section must render")
                self.assertEqual(sec[0]["rows"], [])
                self.assertIn("b3-api-derivatives-mtm", sec[0]["note"])
                self.assertIn("b3-api-derivatives-daily-average",
                              sec[0]["note"])
                self.assertIn("não foi sincronizada", sec[0]["note"])
                # [1.0.0.25] the KPI row left with the widgets
                self.assertEqual(out["kpis"], [])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_shared_builders_have_one_home(self):
        """The builders live in the Opções service (the spin-off
        boundary's ONE licensed home for the query_engine reader doors
        — extra.py must NOT import query_engine itself) and the Termo
        payload borrows them through the cross-service import: one
        home, no forked copies. [1.0.0.25] derivatives_mtm_kpi left
        extra.py's import list (the termo KPI row is gone — the user's
        own widget verdict); the builder stays exported for the
        Opções family's own rows."""
        self.assertIn(
            "from webui.services.opcoes.options import ("
            "\n    derivatives_market_size_section,\n)", self.EXTRA)
        self.assertNotIn("derivatives_mtm_kpi", self.EXTRA)
        self.assertNotIn("from data_sources.b3.api.query_engine import",
                         self.EXTRA)
        self.assertIn(
            "def derivatives_market_size_section(", self.OPTIONS)
        self.assertIn("def derivatives_mtm_kpi(", self.OPTIONS)
        # the reader doors — one call per build each
        self.assertIn("res = _safe(_derivatives_daily_average)",
                      self.OPTIONS)
        self.assertIn("res = _safe(_derivatives_mtm)", self.OPTIONS)


class TestTheEntriesByDate10023Round(unittest.TestCase):
    """[1.0.0.23] THE ENTRIES-BY-DATE + BDI-SHAPE ROUND — the user's
    own list: the extra families recorded PER DATE (the extra_catalog/
    futures_catalog tables + the per-pregão Histórico section), the
    BDI-born catalog's read fixed (the UndrlygTckrSymb1 leg no longer
    sinks every subtab), the stock futures read from the DERIVATIVES
    chapter they actually live in, the underlying CLASS parsed from
    the BDI's own AsstDesc, PricFctr as the confirmed ratio, the
    strikeless warrants' premium variant, and the after-hours honest
    shape (widgets gone · chart redone · the OHLC columns dropped when
    the source owns none)."""

    @classmethod
    def setUpClass(cls):
        cls.EXTRA = _read("webui/services/extra/extra.py")

    @staticmethod
    def _bdi_catalog(b3: Path, rows: list[tuple]) -> None:
        """A BDI-SHAPE instruments.db — the columns the portal's
        InstrumentsEquities pages actually answer (NO UndrlygTckrSymb1;
        AsstDesc + PricFctr are the BDI's own family)."""
        import sqlite3
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments ("
                  "TckrSymb TEXT, CrpnNm TEXT, Asst TEXT, AsstDesc TEXT,"
                  " PricFctr TEXT, ISIN TEXT, SctyCtgyNm TEXT,"
                  " SgmtNm TEXT, MktNm TEXT, ExrcPric TEXT,"
                  " XprtnDt TEXT, TradgStartDt TEXT, TradgEndDt TEXT)")
        c.executemany(
            "INSERT INTO instruments VALUES (" +
            ",".join("?" * 13) + ")", rows)
        c.commit()
        c.close()

    def test_the_bdi_shape_catalog_reads(self):
        """[1.0.0.23] THE CRASH FIX — a BDI-born catalog grows NO
        UndrlygTckrSymb1, and the old WHERE asked it unconditionally:
        the whole SELECT raised "no such column" under the blanket net
        and EVERY subtab rendered empty over a catalog full of rows.
        The read now rides only the columns the probed shape owns."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            self._bdi_catalog(b3, [
                # the company's own share + a receipt + a warrant, all
                # in the BDI shape (no UndrlygTckrSymb1 anywhere)
                ("BSLI3", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   ON  REC", "1", "BRBSLIR05OR1",
                 "SHARES", "CASH", "EQUITY-CASH", "", "",
                 "2026-04-28", "9999-12-31"),
                ("BSLI3", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   ON  REC", "1", "BRBSLIR05OR1",
                 "RECEIPTS", "CASH", "EQUITY-CASH", "", "",
                 "2026-04-28", "9999-12-31"),
                ("BSLI10", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   PN  REC", "1", "BRBSLIR04PR1",
                 "RECEIPTS", "CASH", "EQUITY-CASH", "", "",
                 "2026-06-05", "9999-12-31"),
                ("AMER11", "AMERICANAS S.A", "AMER",
                 "AMERICANAS  BNS ORD NM", "1", "BRAMERN01OR0",
                 "WARRANT", "CASH", "EQUITY-CASH", "", "",
                 "2024-08-27", "2027-03-16"),
            ])
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                caps = xs.capabilities("BSLI3")
                # the read ANSWERED over the BDI shape (the old code
                # answered the false empty — the crash under the net)
                self.assertTrue(caps["db_ok"])
                self.assertTrue(caps["any"])
                self.assertEqual(caps["receipts_count"], 2)
                out = xs._subtab("BSLI3", "receipts")
                self.assertEqual(len(out["sections"][0]["rows"]), 2)
                # the ativo-objeto reads the CLASS the desc carries
                # (PN REC → BSLI4, ON REC → BSLI3 — the old walk
                # always read root+3)
                rows = {r[0]["text"]: r for r in
                        out["sections"][0]["rows"]}
                # the ativo-objeto cell carries the desc tooltip when
                # the catalog owns one (the class parse + its source)
                self.assertEqual(rows["BSLI10"][5]["text"], "BSLI4")
                self.assertEqual(rows["BSLI3"][5]["text"], "BSLI3")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_underlying_class_parse(self):
        """The BDI desc's own vocabulary — the class token (ON/PN/UNT)
        and the full-ticker token ('Contrato Futuro de PETR4') both
        resolve; nothing resolves → '' (the caller's candidates)."""
        from webui.services.extra.extra import _underlying_of
        self.assertEqual(
            _underlying_of({"AsstDesc": "BRB BANCO   PN  REC"},
                           "BSLI"), "BSLI4")
        self.assertEqual(
            _underlying_of({"AsstDesc": "BRB BANCO   ON  REC"},
                           "BSLI"), "BSLI3")
        self.assertEqual(
            _underlying_of({"AsstDesc": "Contrato Futuro de PETR4"},
                           "PETR"), "PETR4")
        self.assertEqual(
            _underlying_of({"AsstDesc": "FUTURO DE ABEV3"}, "ABEV"),
            "ABEV3")
        # the legacy column still wins when it carries a real ticker
        self.assertEqual(
            _underlying_of({"UndrlygTckrSymb1": "PETR4"}, "PETR"),
            "PETR4")
        # the Asst root alone is NOT a share (PETRP — the BDI futures'
        # asset code); a digit-ending Asst IS
        self.assertEqual(
            _underlying_of({"Asst": "PETRP"}, "PETR"), "")
        self.assertEqual(
            _underlying_of({"Asst": "PETR4"}, "PETR"), "PETR4")
        # nothing to parse → ''
        self.assertEqual(
            _underlying_of({"AsstDesc": "ASSAI       DO    7,52"},
                           "ASAI"), "")
        # [1.0.0.24] EXPLICIT TICKER FIRST — a desc naming the share in
        # full outranks its own class tokens (the futures' 'FUTURO DE
        # VALE5 … PN' resolves VALE5, never root+4)
        self.assertEqual(
            _underlying_of({"AsstDesc": "FUTURO DE VALE5 PN"}, "VALE"),
            "VALE5")
        # [1.0.0.24 → 1.0.0.26] the lettered preferred classes —
        # B3's own suffix convention (ELET5 PNA · ELET6 PNB · BRKM5
        # PNA · BRKM6 PNB · BRKM7 PNC; the 1.0.0.24 map was off by
        # one — claude 1's + claude 2's shared P2): PNA→5 · PNB→6 ·
        # PNC→7 · PND→8, pinned on the live tickers themselves
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PNA REC"}, "ELET"),
            "ELET5")
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PNB REC"}, "ELET"),
            "ELET6")
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PNB REC"}, "BRKM"),
            "BRKM6")
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PNC REC"}, "BRKM"),
            "BRKM7")
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PND REC"}, "TEST"),
            "TEST8")
        # [1.0.0.26] PN and a lettered PN in ONE desc are two
        # DIFFERENT series (4 ≠ 5) — the ambiguity '' (the candidate
        # walk), never a coin flip on the first token
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA PN PNA REC"}, "TEST"), "")
        # plain PN stays 4 (the unlettered preferred)
        self.assertEqual(
            _underlying_of({"AsstDesc": "BANCO PN REC"}, "BSLI"),
            "BSLI4")
        # [1.0.0.24] THE AMBIGUITY VERDICT — conflicting class tokens
        # (an ON and a PN in one desc) answer '' (the candidate walk,
        # never a coin flip on token order)
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA ON PN REC"}, "TEST"), "")
        # [1.0.0.25] THE CONFLICT IS UNCONDITIONAL (the 1.0.0.24
        # reviews' P3 — the old code fell through to the Asst leg, so a
        # row carrying BOTH a conflicting desc and a digit-ending Asst
        # answered the Asst anyway; the openai review's exact case):
        # whatever else the row carries, the conflict is ''
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA ON PN REC", "Asst": "TEST4"},
                           "TEST"), "")
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA ON PN REC",
                           "UndrlygTckrSymb1": "TEST4"}, "TEST"),
            "TEST4")   # the explicit legacy column still outranks all
        # agreeing synonyms still confirm (ON + ORD are both 3)
        self.assertEqual(
            _underlying_of({"AsstDesc": "CIA ORD ON NM"}, "TEST"),
            "TEST3")

    def test_the_ratio_null_skip(self):
        """[1.0.0.24] THE NULL SKIP — a present-but-empty first ratio
        column is not a verdict: the scan continues down the candidates
        and the valid second column confirms (the first-present column
        still names the 'não confirmada' note when nothing parses)."""
        from webui.services.extra.extra import _ratio_of_row
        _cols = ["RATIO_A", "RATIO_B"]  # the probe order the service owns
        from webui.services.extra import extra as _x
        _saved = _x._RATIO_COLS
        _x._RATIO_COLS = _cols
        try:
            # the NULL first leg skips; the valid second confirms
            self.assertEqual(
                _ratio_of_row({"RATIO_A": "", "RATIO_B": "0,5"}),
                (0.5, "RATIO_B"))
            # nothing valid anywhere → the first-present column names
            # the note
            self.assertEqual(
                _ratio_of_row({"RATIO_A": "", "RATIO_B": ""}),
                (None, "RATIO_A"))
            # no candidate present at all → the empty note
            self.assertEqual(_ratio_of_row({}), (None, ""))
        finally:
            _x._RATIO_COLS = _saved

    def test_the_futures_live_in_the_derivatives_chapter(self):
        """[1.0.0.23] THE STOCK-FUTURE READ — the BDI split the catalog
        in two and the futures live in instruments_derivatives; the
        equities half answers no future at all (the user's report:
        'either instruments are not complete or we are querying it
        wrong' — we were querying the wrong half)."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # an EMPTY equities catalog + the derivatives chapter's
            # own PETRP futures
            self._bdi_catalog(b3, [])
            d = sqlite3.connect(str(b3 / "instruments.db"))
            d.execute("CREATE TABLE instruments_derivatives ("
                      "TckrSymb TEXT, Asst TEXT, AsstDesc TEXT,"
                      " SgmtNm TEXT, MktNm TEXT, SctyCtgyNm TEXT,"
                      " XprtnDt TEXT, XprtnCd TEXT, ISIN TEXT,"
                      " TradgStartDt TEXT, TradgEndDt TEXT)")
            d.executemany(
                "INSERT INTO instruments_derivatives VALUES (" +
                ",".join("?" * 11) + ")", [
                    ("PETRPF27", "PETRP", "Contrato Futuro de PETR4",
                     "FINANCIAL", "FUTURE", "STOCK FUTURE",
                     "2027-01-15T00:00:00", "F27", "BRPETR410099",
                     "2026-11-16T00:00:00", "2027-01-15T00:00:00"),
                    ("PETRPZ26", "PETRP", "Contrato Futuro de PETR4",
                     "FINANCIAL", "FUTURE", "STOCK FUTURE",
                     "2026-12-18T00:00:00", "Z26", "BRPETR4Z0070",
                     "2026-10-13T00:00:00", "2026-12-18T00:00:00"),
                    # the rollover spread — NOT a stock future
                    ("PETRSZ26F27", "PETRS", "Rolagem de PETR4",
                     "FINANCIAL", "FUTURE", "ROLLOVER",
                     "2026-12-18T00:00:00", "Z6F7", "BRPETRR402L0",
                     "2026-11-17T00:00:00", "2026-12-18T00:00:00"),
                ])
            d.commit()
            d.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                caps = xs.capabilities("PETR4")
                self.assertTrue(caps["stock_futures"])
                self.assertEqual(caps["stock_futures_count"], 2)
                out = xs._subtab("PETR4", "stock_futures")
                rows = out["sections"][0]["rows"]
                self.assertEqual(len(rows), 2)
                r0 = {r[0]["text"]: r for r in rows}
                # the derivatives shape rides the same table: the Mês
                # column reads the XprtnCd's own letter, the
                # ativo-objeto the desc's own ticker
                self.assertEqual(r0["PETRPF27"][5]["text"], "jan/27")
                self.assertEqual(r0["PETRPF27"][6]["text"], "PETR4")
                # the ROLLOVER never rides the stock-future bucket
                self.assertNotIn("PETRSZ26F27", r0)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_pricfctr_ratio_and_the_strikeless_warrants(self):
        """PricFctr is the BDI's own CONFIRMED factor (the premium
        tables compute on BDI shapes now), and the strikeless WARRANT
        family (the BNS) rides the PREMIUM variant — the moneyness
        columns can never compute without a strike."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b3 = root / "b3"
            b3.mkdir(parents=True)
            self._bdi_catalog(b3, [
                ("AMER3", "AMERICANAS S.A", "AMER",
                 "AMERICANAS  ORD NM", "1", "BRAMERACNOR3",
                 "SHARES", "CASH", "EQUITY-CASH", "", "",
                 "2024-01-01", "9999-12-31"),
                ("AMER11", "AMERICANAS S.A", "AMER",
                 "AMERICANAS  BNS ORD NM", "1", "BRAMERN01OR0",
                 "WARRANT", "CASH", "EQUITY-CASH", "", "",
                 "2024-08-27", "2027-03-16"),
            ])
            # the trades session — the warrant's own print
            t = sqlite3.connect(str(b3 / "trades.db"))
            t.execute("CREATE TABLE trades (RptDt TEXT, TckrSymb TEXT,"
                      " LastPric TEXT, OscnPctg TEXT, NtlFinVol TEXT,"
                      " TradQty TEXT)")
            t.execute("INSERT INTO trades VALUES"
                      " ('2026-12-18T00:00:00','AMER11','2,10',"
                      "'0,50','1000000','480000')")
            t.commit()
            t.close()
            # the cotahist close — the underlying's leg
            # ([1.0.0.29] the seed wears the REAL schema's spec_code +
            # volume columns — the spot read's universe-guard SQL
            # reads them; a close=0.90 print with a plain PN spec)
            c = sqlite3.connect(str(b3 / "cotahist.db"))
            c.execute("CREATE TABLE cotahist (refdate TEXT,"
                      " symbol TEXT, market_type INTEGER, bdi_code"
                      " INTEGER, close REAL, volume REAL,"
                      " spec_code TEXT)")
            c.execute("INSERT INTO cotahist VALUES"
                      " ('2026-12-18','AMER3',10,12,0.90,1000,'PN')")
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                out = xs._subtab("AMER3", "warrants")
                titles = [s.get("title") for s in out["sections"]]
                # the STRIKELESS variant — the premium table, never
                # the moneyness one
                self.assertIn("Prêmio vs subjacente (multiplicador)",
                              titles)
                self.assertNotIn("Moneyness vs subjacente", titles)
                sec = [s for s in out["sections"]
                       if s.get("title") ==
                       "Prêmio vs subjacente (multiplicador)"][0]
                self.assertEqual(sec["columns"], [
                    "Ticker", "Último (mercado)", "Subjacente (fech.)",
                    "Multiplicador", "Paridade (R$)",
                    "Prêmio/desconto"])
                r0 = sec["rows"][0]
                # Último 2,10 × paridade 0,90 × 1 → prêmio +133,33%
                self.assertEqual(r0[0]["text"], "AMER11")
                self.assertEqual(r0[1]["text"], "2,10")
                self.assertEqual(r0[2]["text"], "0,90")
                self.assertEqual(r0[3]["text"], "1,00")
                self.assertEqual(r0[4]["text"], "0,90")
                self.assertEqual(r0[5]["text"], "133,33%")
                self.assertEqual(r0[5]["cls"], "val-pos")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_per_date_record_section(self):
        """The entries-by-date record — the Histórico por pregão table
        answers the pregão's own listings, the Novos/Retirados deltas
        and the Σ Vol. R$ the family printed that session (the user's
        ask: 'its not recording the entries by date, so we cant have
        evolution later')."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b3 = root / "b3"
            b3.mkdir(parents=True)
            self._bdi_catalog(b3, [
                ("BSLI3", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   ON  REC", "1", "BRBSLIR05OR1",
                 "SHARES", "CASH", "EQUITY-CASH", "", "",
                 "2026-04-28", "9999-12-31"),
                ("BSLI9", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   ON  REC", "1", "BRBSLIR05OR1",
                 "RECEIPTS", "CASH", "EQUITY-CASH", "", "",
                 "2026-06-05", "9999-12-31"),
                ("BSLI10", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   PN  REC", "1", "BRBSLIR04PR1",
                 "RECEIPTS", "CASH", "EQUITY-CASH", "", "",
                 "2026-06-05", "9999-12-31"),
            ])
            # the per-date record itself — two sessions, one NOVO on
            # the second (BSLI10) and one RETIRADO (BSLI9 on the
            # second... the record: 17/12 carries BSLI9+BSLI10, 18/12
            # only BSLI10)
            e = sqlite3.connect(str(b3 / "extra_catalog.db"))
            e.execute("CREATE TABLE extra_catalog ("
                      "TckrSymb TEXT, SctyCtgyNm TEXT, SgmtNm TEXT,"
                      " MktNm TEXT, Asst TEXT, RptDt TEXT)")
            e.executemany(
                "INSERT INTO extra_catalog VALUES (" +
                ",".join("?" * 6) + ")", [
                    ("BSLI9", "RECEIPTS", "CASH", "EQUITY-CASH",
                     "BSLI", "2026-12-17T00:00:00"),
                    ("BSLI10", "RECEIPTS", "CASH", "EQUITY-CASH",
                     "BSLI", "2026-12-17T00:00:00"),
                    ("BSLI10", "RECEIPTS", "CASH", "EQUITY-CASH",
                     "BSLI", "2026-12-18T00:00:00"),
                ])
            e.commit()
            e.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                xs = ExtraService()
                out = xs._subtab("BSLI3", "receipts")
                sec = [s for s in out["sections"] if s.get("title") ==
                       "Histórico por pregão (registro por data)"]
                self.assertTrue(sec, "the record section must ride")
                rows = sec[0]["rows"]
                # newest first: 18/12 (1 instrument, BSLI9 RETIRADO),
                # then 17/12 (2 instruments, both NOVOS — the first
                # recorded pregão reads its own deltas against nothing)
                self.assertEqual(rows[0][0]["text"], "18/12/2026")
                # [1.0.0.70] THE LISTS GO INLINE (the user's ask:
                # "instead of the number of instruments, list the
                # instruments"): the cell's lead still names the
                # composite count, and the tickers ride the LINES —
                # one instrument = BSLI9 itself
                self.assertEqual(rows[0][1]["text"], "1 instrumentos")
                self.assertEqual(rows[0][1]["lines"], ["BSLI10"])
                # the retirados cell — BSLI9 left on 18/12
                self.assertEqual(rows[0][3]["text"], "1 retirados")
                self.assertEqual(rows[0][3]["lines"], ["BSLI9"])
                self.assertEqual(rows[1][0]["text"], "17/12/2026")
                self.assertEqual(rows[1][1]["text"], "2 instrumentos")
                self.assertEqual(rows[1][1]["lines"],
                                 ["BSLI10", "BSLI9"])
                # the Σ Vol. cell — no trades history answers '—'
                self.assertEqual(rows[0][4], "—")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_volume_read_sums_distinct_tickers_not_listings(self):
        """[1.0.0.25] THE DISTINCT-TICKER VOLUME (the 1.0.0.24 reviews'
        P2 — the composite listing key double-counted the volume): a
        ticker carrying TWO listings on one date (two segments — the
        composite set counts TWO) has its ONE trades.db print summed
        ONCE — the Instrumentos count is the composite's, the Σ Vol.
        R$ is the distinct tickers'."""
        import os
        import sqlite3
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b3 = root / "b3"
            b3.mkdir(parents=True)
            self._bdi_catalog(b3, [
                ("BSLI3", "BRB BCO DE BRASILIA S.A.", "BSLI",
                 "BRB BANCO   ON  REC", "1", "BRBSLIR05OR1",
                 "SHARES", "CASH", "EQUITY-CASH", "", "",
                 "2026-04-28", "9999-12-31"),
            ])
            e = sqlite3.connect(str(b3 / "extra_catalog.db"))
            e.execute("CREATE TABLE extra_catalog ("
                      "TckrSymb TEXT, SctyCtgyNm TEXT, SgmtNm TEXT,"
                      " MktNm TEXT, Asst TEXT, RptDt TEXT)")
            # ONE ticker, TWO composite listings (two segments) on the
            # same date — the count reads 2, the volume must read ONE
            # print (10.000), never the doubled 20.000
            e.executemany(
                "INSERT INTO extra_catalog VALUES (" +
                ",".join("?" * 6) + ")", [
                    ("BSLI9", "RECEIPTS", "CASH", "EQUITY-CASH",
                     "BSLI", "2026-12-17T00:00:00"),
                    ("BSLI9", "RECEIPTS", "BICEX", "EQUITY-CASH",
                     "BSLI", "2026-12-17T00:00:00"),
                ])
            e.commit()
            e.close()
            t = sqlite3.connect(str(b3 / "trades.db"))
            t.execute("CREATE TABLE trades (RptDt TEXT, TckrSymb TEXT,"
                      " LastPric TEXT, NtlFinVol TEXT)")
            t.execute("INSERT INTO trades VALUES"
                      " ('2026-12-17', 'BSLI9', '2,10', '10000')")
            t.commit()
            t.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService()._subtab("BSLI3", "receipts")
                sec = [s for s in out["sections"] if s.get("title") ==
                       "Histórico por pregão (registro por data)"]
                rows = sec[0]["rows"]
                # the composite count: TWO listings of ONE ticker
                # ([1.0.0.70] the lead names the composite count; the
                # distinct tickers ride the lines — ONE ticker, twice)
                self.assertEqual(rows[0][1]["text"],
                                 "2 instrumentos · 1 tickers")
                self.assertEqual(rows[0][1]["lines"], ["BSLI9"])
                # the Σ Vol.: the ONE distinct ticker's print — the
                # composite loop would have doubled it (20.000,00)
                self.assertEqual(rows[0][4]["text"], "10.000,00")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_after_hours_honest_shape(self):
        """[1.0.0.23] THE AFTER-HOURS SHAPE — the equities after-hours
        OHLC exists in NO source (the BDI successor serves the
        average-price family only; the legacy file's tape is the
        DERIVATIVES after-market): a db with no OHLC row DROPS the
        four columns (never a table of permanent '—') and the note
        names the why; a legacy-era db keeps them (those rows
        answer)."""
        import json
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            # the BDI shape — no OHLC anywhere
            import sqlite3
            c = sqlite3.connect(str(b3 / "after_hours.db"))
            c.execute("CREATE TABLE after_hours (TckrSymb TEXT,"
                      " RptDt TEXT, TradAvrgPric TEXT,"
                      " FinInstrmQty TEXT, NtlFinVol TEXT)")
            c.execute("INSERT INTO after_hours VALUES"
                      " ('PETR4','2026-12-18','40,73','43900',"
                      "'1788071')")
            c.execute("INSERT INTO after_hours VALUES"
                      " ('PETR4','2026-12-11','39,80','5800',"
                      "'230876')")
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().after_hours("PETR4")
                # no widgets (the user's ask)
                self.assertEqual(out["kpis"], [])
                tab = [s for s in out["sections"]
                       if s.get("type") == "table"][0]
                # the OHLC columns DROPPED — the avg family stays
                # ([1.0.0.28] the closing-price column rides BOTH
                # shapes, before the Preço médio — the user's ask)
                self.assertEqual(
                    tab["columns"],
                    ["Ticker", "Pregão", "Preço (fechamento)",
                     "Preço médio", "Qtd", "Vol. (R$)"])
                self.assertNotIn("Último", tab["columns"])
                # the closing cell is honest without a cotahist in the
                # root — "—", never a wrong number
                first_close = tab["rows"][0][2]
                close_txt = (first_close.get("text")
                             if isinstance(first_close, dict)
                             else first_close)
                self.assertEqual(close_txt, "—")
                # the note names the why
                self.assertIn("não existem nesta fonte", tab["note"])
                # the chart — the renamed price × quantidade shape
                # (Preço médio line + Qtd bars; the Último line rides
                # only when the shape owns OHLC)
                chart = out["sections"][0]
                self.assertEqual(chart["title"],
                                 "Evolução do pós-pregão — preço × "
                                 "quantidade")
                labels = [d["label"] for d in
                          chart["chart_data"]["data"]["datasets"]]
                self.assertNotIn("Último — PETR4", labels)
                self.assertIn("Preço médio — PETR4", labels)
                self.assertIn("Qtd (negócios) — PETR4", labels)
                # the QTD dataset is the BAR column (the user's spec)
                qd = [d for d in
                      chart["chart_data"]["data"]["datasets"]
                      if d["label"].startswith("Qtd")][0]
                self.assertEqual(qd.get("type"), "bar")
                self.assertEqual(qd["data"], [5800.0, 43900.0])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_after_hours_legacy_shape_keeps_the_ohlc_columns(self):
        """A LEGACY-era db (real OHLC rows) keeps the four columns —
        the shape answers the data the db actually owns."""
        import os
        import tempfile
        from pathlib import Path
        os.environ.setdefault("AGENT_TEST_NO_DEPGUARD", "1")
        from webui.services.extra.extra import ExtraService
        with tempfile.TemporaryDirectory() as td:
            b3 = Path(td) / "b3"
            b3.mkdir(parents=True)
            import sqlite3
            c = sqlite3.connect(str(b3 / "after_hours.db"))
            c.execute("CREATE TABLE after_hours (TckrSymb TEXT,"
                      " RptDt TEXT, LastPric TEXT, OscnPctg TEXT,"
                      " MinPric TEXT, MaxPric TEXT, TradAvrgPric TEXT,"
                      " TradQty TEXT, NtlFinVol TEXT)")
            c.execute("INSERT INTO after_hours VALUES"
                      " ('PETR4','2026-12-18','40,73','0,50','40,70',"
                      "'40,80','40,73','43900','1788071')")
            c.execute("INSERT INTO after_hours VALUES"
                      " ('PETR4','2026-12-11','39,81','0,10','39,70',"
                      "'39,90','39,80','5800','230876')")
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = ExtraService().after_hours("PETR4")
                tab = [s for s in out["sections"]
                       if s.get("type") == "table"][0]
                self.assertIn("Último", tab["columns"])
                self.assertIn("Osc.", tab["columns"])
                self.assertIn("Mín", tab["columns"])
                self.assertIn("Máx", tab["columns"])
                # the Último line rides the chart when the shape owns
                # the family
                chart = out["sections"][0]
                labels = [d["label"] for d in
                          chart["chart_data"]["data"]["datasets"]]
                self.assertIn("Último — PETR4", labels)
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.29] THE INTERACTIONS-AUDIT ROUND (the skills/ × data_sources ×
# webui sweep): the spot read's universe guards + no-look-ahead + the
# empty table's honest shape
# ═══════════════════════════════════════════════════════════════════════════════

class TestThe10029InteractionsRound(unittest.TestCase):

    def _cot_root(self, tmp):
        """An isolated database root with a cotahist.db carrying the
        exact universe-guard shapes: a normal PETR4 row, a DIR/REC
        stub row (R$ 0,40 — the subscription-window print that must
        never own the map), a close=0 row, and two same-day rows with
        different volumes (the deterministic tie-break)."""
        import sqlite3
        from core.config import cfg
        root = tmp
        root.mkdir(parents=True, exist_ok=True)
        cfg.database_root = str(root)
        b3 = root / "b3"
        b3.mkdir(exist_ok=True)
        c = sqlite3.connect(str(b3 / "cotahist.db"))
        c.execute("""CREATE TABLE cotahist (
            symbol TEXT, refdate TEXT, market_type INTEGER,
            close REAL, volume REAL, spec_code TEXT)""")
        rows = [
            # (symbol, refdate, market_type, close, volume, spec_code)
            ("PETR4", "2026-12-01", 10, 38.00, 1e9, "PN"),
            ("PETR4", "2026-12-02", 10, 38.50, 1e9, "PN"),
            # the DIR/REC stub (a subscription window's print, R$ 0,40)
            ("PETR4", "2026-12-02", 10, 0.40, 5e6, "DIR/REC PETR4"),
            # a close=0 row must never own the map either
            ("PETR4", "2026-12-03", 10, 0.0, 1e9, "PN"),
            # same-day duplicate: the LARGER volume must win
            ("VALE3", "2026-12-02", 10, 61.00, 100.0, "PN"),
            ("VALE3", "2026-12-02", 10, 62.00, 900.0, "PN"),
        ]
        c.executemany("INSERT INTO cotahist VALUES (?,?,?,?,?,?)", rows)
        c.commit()
        c.close()
        return root

    def test_the_spot_read_universe_guards(self, tmp_path=None):
        """[1.0.0.29] the interactions audit's P1: the raw read was the
        ONE cotahist consumer without the family's DIR/REC exclusion
        and close>0 rule — a stub-priced right row could win the
        {date: close} map and ride every derived "spot" read. The
        guards + the deterministic same-day tie-break hold now."""
        import tempfile
        from pathlib import Path
        import shutil
        tmp = Path(tempfile.mkdtemp())
        from core.config import cfg
        old_root = cfg.database_root
        try:
            self._cot_root(tmp)
            from webui.services.extra.extra import _spot_closes, \
                _spot_close
            spot = _spot_closes(["PETR4", "VALE3"])
            # the normal rows own the map
            assert spot["PETR4"]["2026-12-01"] == 38.00
            # the DIR/REC stub NEVER owns 2026-12-02 (38.50, not 0.40)
            assert spot["PETR4"]["2026-12-02"] == 38.50
            # close=0 never lands (2026-12-03 is absent, not zero)
            assert "2026-12-03" not in spot["PETR4"]
            # the same-day tie-break resolves to the MOST-traded print
            assert spot["VALE3"]["2026-12-02"] == 62.00
            # the on-or-before read answers the honest close
            assert _spot_close(spot, "PETR4", "2026-12-02") == 38.50
        finally:
            cfg.database_root = old_root
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_spot_read_never_looks_ahead(self, tmp_path=None):
        """[1.0.0.29] the interactions audit's P3: a pregão OLDER than
        the earliest synced close used to fall through to the LATEST
        close — a FUTURE EOD price presented as that session's
        "fechamento". The honest answer is None (the caller's own
        '—')."""
        import tempfile
        from pathlib import Path
        import shutil
        tmp = Path(tempfile.mkdtemp())
        from core.config import cfg
        old_root = cfg.database_root
        try:
            self._cot_root(tmp)
            from webui.services.extra.extra import _spot_closes, \
                _spot_close
            spot = _spot_closes(["PETR4"])
            assert _spot_close(spot, "PETR4", "2026-11-20") is None, (
                "a pregão before the earliest synced close must "
                "answer None, never the latest (future) close")
        finally:
            cfg.database_root = old_root
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_empty_after_hours_table_wears_the_dbs_own_shape(self):
        """[1.0.0.29] the interactions audit's A4: the zero-row early
        return reads the same column-family gate the populated table
        owns — a BDI-rescued (avg-price-only) db never paints four
        OHLC columns no row could ever fill. [1.0.0.30] HERMETIC —
        the 1.0.0.29 cut ran against whatever after_hours.db the
        MACHINE carried: on the user's synced machine the db is the
        LEGACY shape (LastPric present), the empty answer painted
        the full 10-column header and the lean assertion failed
        (the user's own local run). The db is now SEEDED both ways
        under a temp root — the lean BDI shape AND the legacy OHLC
        shape — so the gate is pinned on any machine, synced or
        not."""
        import sqlite3
        import tempfile
        from pathlib import Path
        import shutil
        from core.config import cfg
        from webui.services.extra.extra import ExtraService

        def _root(shape: str) -> Path:
            tmp = Path(tempfile.mkdtemp())
            (tmp / "b3").mkdir(parents=True)
            c = sqlite3.connect(tmp / "b3" / "after_hours.db")
            if shape == "bdi":
                c.execute("CREATE TABLE after_hours (TckrSymb TEXT,"
                          " RptDt TEXT, TradAvrgPric REAL,"
                          " FinInstrmQty REAL, NtlFinVol REAL)")
            else:
                c.execute("CREATE TABLE after_hours (TckrSymb TEXT,"
                          " RptDt TEXT, LastPric REAL, OscnPctg REAL,"
                          " MinPric REAL, MaxPric REAL,"
                          " TradAvrgPric REAL, TradQty REAL,"
                          " NtlFinVol REAL)")
            c.commit()
            c.close()
            return tmp

        old_root = cfg.database_root
        roots: list = []
        try:
            # the BDI (avg-price-only) shape: NO OHLC columns on an
            # empty answer — four '—' columns no row could ever fill
            tmp = _root("bdi")
            roots.append(tmp)
            cfg.database_root = str(tmp)
            svc = ExtraService()
            res = svc.after_hours("ZZZZ9")
            self.assertEqual(res["status"], "ok")
            table = next(s for s in res["sections"]
                         if s.get("type") == "table")
            self.assertEqual(table["rows"], [])
            self.assertNotIn("Último", table["columns"])
            self.assertNotIn("Mín", table["columns"])
            # the closing-price column still rides (the 1.0.0.28 ask)
            self.assertIn("Preço (fechamento)", table["columns"])
            self.assertIn("Preço médio", table["columns"])

            # the legacy (OHLC) shape: the SAME empty answer keeps the
            # full 10-column header — the gate answers the DB's own
            # shape, not the row count
            tmp = _root("legacy")
            roots.append(tmp)
            cfg.database_root = str(tmp)
            res = ExtraService().after_hours("ZZZZ9")
            self.assertEqual(res["status"], "ok")
            table = next(s for s in res["sections"]
                         if s.get("type") == "table")
            self.assertEqual(table["rows"], [])
            self.assertIn("Último", table["columns"])
            self.assertIn("Mín", table["columns"])
            self.assertIn("Preço (fechamento)", table["columns"])
        finally:
            cfg.database_root = old_root
            for r in roots:
                shutil.rmtree(r, ignore_errors=True)


class TestTheExtraMapsMemo100053Round(unittest.TestCase):
    """[1.0.0.52 → 1.0.0.53] THE MEMO'S OWN SIGNATURE, REWORKED on the
    52 reviews (openai's P2 + P3, z.ai's F-2): the 52 twin rode the
    IN-PROCESS events generation counter — a sync from ANOTHER
    process (mcp_server.py, a CLI run — doors this repo ships) never
    bumped it (forever-stale in direct-write external mode), and it
    busted on EVERY finished sync (an unrelated DFP/CAD/DDM landing
    rebuilt the ~169k-row maps for nothing). The signature owns its
    story now: the resolved PATH (openai's P2 — a root switch with
    the same mtime/size served the previous root's maps), the
    wal-aware file twin, and the instruments catalog's own server
    stamp — external mode only, the cross-process, catalog-scoped
    signal."""

    def test_the_maps_memo_hits_and_hands_a_copy(self):
        """The snapshot is memoized: a second read pays no new catalog
        query, and a hit hands the caller a COPY (the memo's own rows
        stay pristine) — the 52 contract unchanged.
        [1.0.0.70] THE SIGNATURE IS FROZEN INSIDE THE BODY (the
        1.0.0.16 proventos precedent, pinned after the user's own
        machine run): the two reads used to trust the LIVE file
        stamps — a machine with the app OPEN (a sync worker landing,
        a WAL checkpoint moving a file's mtime between the two
        reads, seconds apart) made the second read a MISS and the
        pin fail (the user's reported {'n': 6} flake). The signature
        mechanics own their own pins (the root-identity + server
        stamp twins below); THIS pin is about the memo."""
        from webui.services.mercado import tickers as tmod
        calls = {"n": 0}

        class _Conn:
            def execute(self, sql, params=()):
                calls["n"] += 1
                return []

        # [1.0.0.70] the DESCRIPTOR rides the restore (a bound-method
        # capture assigned back left a plain function on the class —
        # every later ``cls._extra_maps_signature()`` raised TypeError
        # and the panes answered status=error: the bisect's own
        # polluter, fixed by restoring __dict__'s classmethod object)
        _real_sig = tmod.TickersService.__dict__[
            "_extra_maps_signature"]
        tmod.TickersService._extra_maps_signature = \
            staticmethod(lambda: ("frozen",))
        tmod.TickersService._maps_memo.clear()
        try:
            tmod.TickersService._extra_maps_snapshot(_Conn())
            n_after_build = calls["n"]
            snap1 = tmod.TickersService._extra_maps_snapshot(_Conn())
            assert calls["n"] == n_after_build, (
                "the second snapshot read must be a MEMO HIT — no new "
                "catalog query ran", calls)
            snap1["name"]["ZZZZ"] = "mutada"
            assert "ZZZZ" not in (
                tmod.TickersService._maps_memo["snap"]["name"])
        finally:
            tmod.TickersService._extra_maps_signature = _real_sig
            tmod.TickersService._maps_memo.clear()

    def test_an_unrelated_sync_no_longer_busts_the_memos(self):
        """[1.0.0.53] openai's P3 on the 52 reviews — THE
        OVER-INVALIDATION: the 52 signature rode the events
        generation counter, which bumps on EVERY finished sync, so a
        DFP/CAD/DDM landing rebuilt the instruments maps for
        nothing. The counter is GONE from the signature: an unrelated
        bump changes nothing (the catalog-scoped stamp owns the
        external story, the file twin the local one)."""
        from webui.services.mercado import tickers as tmod
        import webui.services.empresa.proventos as prov
        sig1 = tmod.TickersService._extra_maps_signature()
        g0 = prov._EXTERNAL_EVENTS_GEN
        try:
            prov.bump_external_events()
            sig2 = tmod.TickersService._extra_maps_signature()
            assert sig1 == sig2, (
                "an unrelated sync's generation bump must NOT rebuild "
                "the instruments maps — only the catalog's own change "
                "signal busts them", sig1, sig2)
        finally:
            prov._EXTERNAL_EVENTS_GEN = g0
            tmod.TickersService._maps_memo.clear()

    def test_the_signature_carries_the_root_identity(self):
        """[1.0.0.53] openai's P2 on the 52 reviews — THE ROOT-SWITCH
        HOLE: the 52 signature was (mtime, size, generation) with no
        path identity, so a data-root switch to another instruments
        DB with the same mtime and size served the PREVIOUS root's
        maps. The resolved path is the signature's first leg now —
        same file stats, different root, different signature."""
        import os
        import shutil
        import tempfile
        from pathlib import Path
        from webui.services.mercado import tickers as tmod
        import data_sources.b3.api.catalog as api_cat
        sigs = []
        roots = []
        real_getmtime, real_getsize = os.path.getmtime, os.path.getsize
        try:
            for name in ("rootA", "rootB"):
                tmp = Path(tempfile.mkdtemp(prefix=f"sig_{name}_"))
                roots.append(tmp)
                dbdir = tmp / "b3"
                dbdir.mkdir()
                (dbdir / "instruments.db").write_bytes(b"x" * 16)
                # the ADVERSARIAL twin: identical mtime and size — the
                # path leg is the only thing that can separate them
                os.utime(dbdir / "instruments.db",
                         (1000000.0, 1000000.0))

                def _fake_db_path(table_name,
                                  _p=dbdir / "instruments.db"):
                    return _p

                orig_db_path = api_cat.db_path
                orig_stamp = tmod.TickersService._INSTR_STAMP_MEMO
                api_cat.db_path = _fake_db_path
                # pin the stamp memo OUTSIDE its window (deterministic
                # legs — this pin is about the PATH leg)
                tmod.TickersService._INSTR_STAMP_MEMO = (0.0, "fixed")
                try:
                    os.path.getmtime = lambda p: 1000000.0
                    os.path.getsize = lambda p: 16
                    sigs.append(
                        tmod.TickersService._extra_maps_signature())
                finally:
                    api_cat.db_path = orig_db_path
                    tmod.TickersService._INSTR_STAMP_MEMO = orig_stamp
            # [1.0.0.63] THE DERIVATIVES-CHAPTER LEG joined the
            # signature (openai's P2 on the 62 commit — the futures
            # badge reads the chapter, the signature must watch it).
            # The old "everything after the path is identical" pin
            # narrows to what it always meant: the FILE TWIN legs
            # (mtime · size) are identical, the chapter leg carries
            # its OWN path (a second root identity — the same guard,
            # twice), and the root switch still separates.
            assert sigs[0][1:3] == sigs[1][1:3], (
                "the file twin must be IDENTICAL here — the path leg "
                "is the separator under test", sigs)
            assert sigs[0][3] is None and sigs[1][3] is None, sigs
            assert sigs[0][4][1:] == sigs[1][4][1:], (
                "the derivatives-chapter file twin must be IDENTICAL "
                "too — its path is a second root-identity leg", sigs)
            assert sigs[0][0] != sigs[1][0], (
                "two roots with identical file stats must answer "
                "DIFFERENT signatures — the resolved path is the "
                "root identity", sigs)
            assert sigs[0][4][0] != sigs[1][4][0], (
                "the chapter leg separates the roots on its own — "
                "the futures badge cannot serve the previous root's "
                "derivatives after a root switch", sigs)
        finally:
            os.path.getmtime = real_getmtime
            os.path.getsize = real_getsize
            tmod.TickersService._maps_memo.clear()
            for r in roots:
                shutil.rmtree(r, ignore_errors=True)

    def test_the_server_stamp_is_the_cross_process_signal(self):
        """[1.0.0.53] z.ai's F-2 on the 52 reviews — THE
        CROSS-PROCESS TWIN: the 52 generation counter never saw a
        sync from ANOTHER process (mcp_server.py, a CLI run); in
        external mode the signature reads the instruments catalog's
        own MAX(synced_at) — the server's change signal, whatever
        process wrote it. A stamp move busts; the 3s-window memo
        keeps the reads bounded."""
        import os
        import time as _time
        from webui.services.mercado import tickers as tmod
        orig = os.environ.get("WEBUI_DB_SOURCE")
        try:
            os.environ["WEBUI_DB_SOURCE"] = "external"
            tmod.TickersService._INSTR_STAMP_MEMO = (
                _time.monotonic(), "stamp-one")
            sig1 = tmod.TickersService._extra_maps_signature()
            # [1.0.0.63] the instruments stamp is the SECOND-TO-LAST
            # leg — the derivatives chapter's own server stamp rides
            # last (openai's P2: the futures badge's chapter must be
            # watched by the same signature).
            # [1.0.0.69] the cotahist leg rides LAST (the Empresa
            # map's two-source round): the instruments stamp is now
            # third-to-last, the derivatives chapter's after it.
            assert sig1[-3] == "stamp-one", sig1
            # ANOTHER process's sync lands on the server — the stamp
            # memo window expires and the new MAX(synced_at) rides
            tmod.TickersService._INSTR_STAMP_MEMO = (
                _time.monotonic(), "stamp-two-landed")
            sig2 = tmod.TickersService._extra_maps_signature()
            assert sig2[-3] == "stamp-two-landed", sig2
            assert sig1 != sig2, (
                "a server-side instruments write from ANY process "
                "must bust the signature", sig1, sig2)
            # the 3s memo window: a fresh stamp is served within it
            tmod.TickersService._INSTR_STAMP_MEMO = (
                _time.monotonic(), "stamp-two-landed")
            sig3 = tmod.TickersService._extra_maps_signature()
            assert sig3[-3] == "stamp-two-landed", sig3
        finally:
            if orig is None:
                os.environ.pop("WEBUI_DB_SOURCE", None)
            else:
                os.environ["WEBUI_DB_SOURCE"] = orig
            tmod.TickersService._maps_memo.clear()

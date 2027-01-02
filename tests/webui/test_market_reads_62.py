"""tests/webui/test_market_reads_62.py — the 1.0.0.62 round's pins.

The user's own reports that seeded the round, each answered and
pinned here:

  · THE COMMA-REAL CRASH — the shared-db log's own shape
    (``invalid input syntax for type real: "11,25"``): the trades
    ranking tie-break CAST'd raw PT-BR comma decimals and PostgreSQL
    killed the whole chunk read, taking every Extra tab's "com
    negócio" badge to a silent zero (Receipts/Rights/Warrants/Block
    Trading "0 com negócio de N instrumentos · 0 empresas").
  · THE WRONG CHAPTER — the market-wide 📈 Stock Future tab read the
    EQUITIES catalog while the futures live in instruments_derivatives
    (the 1.0.0.23 company fix's market twin): "Nenhum stock futures no
    catálogo" over a chapter full of rows.
  · THE BUSCA VOCABULARY — "you excluded EQUITY-DERIVATE - OPTION ON
    EQUITIES from the search": the free-text q never probed the
    vocabulary columns, so the family's own phrase answered nothing.
  · THE ITAG LEG — the .61 round activated the SYNC alone (no nav sub,
    no service method, no adapter): "asked you last round and you
    didnt add" was exact.
  · THE MARKET CHARTS — the options and lending panes' own evolution
    charts (the company evolucao/emprestimos idiom, the termo
    adaptation's market-wide shape).
  · THE KPI WHITELIST — the [webui-adapters] contract violations the
    user's console carried on SAPR4 fundamentals (items' key/
    value_raw — the payload's own vocabulary the guard never knew).

Run:  python -m pytest tests/webui/test_market_reads_62.py -q
"""
from __future__ import annotations

import sqlite3

import pytest


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_extra_lending.py's
    _isolated_root): cfg.database_root → tmp_path, the env knob
    cleared."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _mk_db(source: str, columns: list[str],
           rows: list[tuple] | None = None) -> None:
    """A synthetic b3/<source>.db through the real catalog machinery
    (the test_extra_lending.py pattern — connect + ensure_schema, all
    TEXT exactly what the sync engine inserts)."""
    from data_sources.b3.api.catalog import B3_TABLES, connect, ensure_schema
    table = B3_TABLES[source]["table"]
    conn = connect(source, read_only=False)
    try:
        ensure_schema(conn, source, columns)
        if rows:
            ph = ", ".join("?" * len(columns))
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(columns)})"
                f" VALUES ({ph})",
                [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


def _mk_bare_table(db_name: str, table: str, ddl: str,
                   rows: list[tuple]) -> None:
    """A raw table the catalog machinery does not own (the
    instruments_derivatives chapter, the trades shape) — the same
    bare-sqlite seeding the company-page fixtures ride."""
    from core.config import cfg
    from pathlib import Path
    b3 = Path(cfg.database_root) / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(b3 / db_name))
    try:
        conn.execute(ddl)
        ph = ",".join("?" * len(rows[0])) if rows else ""
        if rows:
            conn.executemany(
                f"INSERT INTO {table} VALUES ({ph})", rows)
        conn.commit()
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════════════════
# 1. THE COMMA-REAL ORDER KEY — the shared-db crash's own shape
# ══════════════════════════════════════════════════════════════════════

class TestTheCommaRealOrderKey:
    """_num_ord + the trades ranking read over PT-BR comma decimals."""

    def test_the_expression_never_casts_a_raw_comma_value(self):
        """The SQL the ranking rides: a comma value reads the
        dot-as-thousands → comma-as-decimal normalization BEFORE the
        CAST (the bare CAST that crashed PostgreSQL is gone from
        every ranking site). [1.0.0.64] the v3 grammar rides the
        TRIMMED column and validates the grouping before the same
        normalization — the comma branch still never CASTs a raw
        comma value."""
        from webui.services.extra.extra import _num_ord
        expr = _num_ord("NtlFinVol", "t")
        assert "LIKE '%,%'" in expr
        # the comma branch's value — dots stripped, comma → dot, on
        # the trimmed column (never the raw comma form)
        assert ("REPLACE(REPLACE(TRIM(t.NtlFinVol), '.', ''),"
                " ',', '.')") in expr
        assert expr.count("CAST") == 2
        # [1.0.0.64] the grouping grammar — the trimmed base, the
        # ≤15-digit cap (z.ai P3: the float8 overflow raise) and the
        # LIKE enumeration that pins dot-groups of exactly 3
        assert "TRIM(t.NtlFinVol)" in expr
        assert "LTRIM(" in expr and "LENGTH(" in expr
        assert "LIKE '_.___,'" in expr or "LIKE '_.___,%'" in expr

    def test_the_comma_ranking_values_survive_the_read(self):
        """The user's own log values ("11,25" · "2,81" · "15,34" ·
        "7,68" · "2,14" · "1.234,56") ride the ranking keys: SQLite's
        old bare CAST parsed only the prefix ("11,25" → 11.0 — a
        mis-sorted tie-break); the normalized expression reads the
        real number on BOTH engines, and the deterministic winner
        (biggest volume) owns the ticker."""
        from webui.services.extra.extra import _trades_latest
        _mk_bare_table(
            "trades.db", "trades",
            "CREATE TABLE trades (TckrSymb TEXT, RptDt TEXT, LastPric"
            " TEXT, OscnPctg TEXT, NtlFinVol TEXT, TradQty TEXT,"
            " FinInstrmQty TEXT)",
            [
                # the SAME (ticker, date) twice — the bigger volume wins
                ("PETR4", "2026-12-30", "11,25", "0,86", "500,00",
                 "100", "100"),
                ("PETR4", "2026-12-30", "38,10", "-0,44", "1.234,56",
                 "250", "250"),
            ])
        out = _trades_latest(["PETR4"])
        assert out["PETR4"]["last"] == 38.10
        assert out["PETR4"]["vol"] == 1234.56
        assert out["PETR4"]["qty"] == 250.0

    def test_the_sql_text_pinned_on_every_ranking_site(self):
        """The four ranking sites ride the shared helper — never a
        fifth hand-written bare CAST (the source pin the .61 suite
        rode, updated to the .62 expression)."""
        from webui.services.extra import extra
        src = extra.__source__ if hasattr(extra, "__source__") else ""
        if not src:
            import inspect
            src = inspect.getsource(extra)
        # the three trades keys + the futures OI key
        for col in ("NtlFinVol", "LastPric", "TradQty", "OpnIntrst"):
            assert f'_num_ord("{col}"' in src


# ══════════════════════════════════════════════════════════════════════
# 2. THE WRONG CHAPTER — the market-wide stock futures read
# ══════════════════════════════════════════════════════════════════════

_FUT_DDL = (
    "CREATE TABLE instruments_derivatives ("
    "TckrSymb TEXT, Asst TEXT, AsstDesc TEXT, SgmtNm TEXT, MktNm TEXT,"
    " SctyCtgyNm TEXT, XprtnDt TEXT, XprtnCd TEXT, ISIN TEXT,"
    " TradgStartDt TEXT, TradgEndDt TEXT)")


class TestTheFuturesChapter:
    """The BDI split the catalog: the futures live in
    instruments_derivatives, and the market tab must read THAT
    chapter (a legacy consolidated equities table keeps the
    fallback)."""

    def _seed(self, equities_rows, chapter_rows) -> None:
        _mk_db("instruments", [
            "TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
            "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
            "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt",
            "RptDt"], equities_rows)
        if chapter_rows is not None:
            _mk_bare_table("instruments.db", "instruments_derivatives",
                           _FUT_DDL, chapter_rows)

    def test_the_market_tab_reads_the_derivatives_chapter(self):
        """An equities catalog with ZERO futures + a derivatives
        chapter full of them: the tab answers the chapter's rows
        (the name resolved through the issuer's equities row, the
        ativo-objeto the desc's own ticker, the timestamps normalized
        to the plain date), and the pill badge counts the same
        chapter (never 0 again)."""
        self._seed(
            [("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
              "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
              "2020-01-01", "", "2026-12-30")],
            [("PETRPF27", "PETRP", "Contrato Futuro de PETR4",
              "FINANCIAL", "FUTURE", "STOCK FUTURE",
              "2027-01-15T00:00:00", "F27", "BRPETR410099",
              "2026-11-16T00:00:00", "2027-01-15T00:00:00")])
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section(sub="stock_futures")
        assert out["status"] == "ok"
        assert out["counts"]["stock_futures"] >= 1
        rows = out["rows"]
        assert any(r["ticker"] == "PETRPF27" for r in rows)
        row = [r for r in rows if r["ticker"] == "PETRPF27"][0]
        assert row["name"] == "PETROLEO BRASILEIRO S.A."
        assert row["underlying"] == "PETR4"
        assert row["expiry"] == "15/01/2027"

    def test_the_legacy_consolidated_fallback_stands(self):
        """A vintage DB whose instruments table STILL carries futures
        (the pre-split consolidated shape) keeps its read — the
        missing chapter never blanks the tab."""
        self._seed(
            [("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
              "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
              "2020-01-01", "", "2026-12-30"),
             ("PETRPF27", "STOCK FUTURE", "", "PETR4", "PETR4",
              "BRPETRPF27FUT", "FINANCIAL", "FUTURE", "",
              "2027-01-15", "", "", "2026-11-16", "2027-01-15",
              "2026-12-30")],
            None)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section(sub="stock_futures")
        assert out["status"] == "ok"
        assert out["counts"]["stock_futures"] >= 1
        assert any(r["ticker"] == "PETRPF27" for r in out["rows"])

    def test_the_receipts_keep_the_equities_chapter(self):
        """The other four catalog families stay where they always
        lived (the derivatives read owns the futures sub alone)."""
        self._seed(
            [("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A.", "PETR4",
              "", "BRPETRACNOR2", "CASH", "EQUITY-CASH", "26,00",
              "2027-06-18", "", "", "2026-11-01", "2027-06-18",
              "2026-12-30")],
            [])
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section(sub="warrants")
        assert out["status"] == "ok"
        assert out["counts"]["warrants"] >= 1
        assert any(r["ticker"] == "PETR12" for r in out["rows"])


# ══════════════════════════════════════════════════════════════════════
# 3. THE BUSCA VOCABULARY — the family phrase is a search term
# ══════════════════════════════════════════════════════════════════════

class TestTheBuscaVocabulary:
    """The free-text q probes MktNm/SctyCtgyNm/SgmtNm: searching the
    family's own phrase answers its instruments (the options were
    never excluded — the phrase never matched a ticker/name/ISIN)."""

    def _seed(self) -> None:
        _mk_db("instruments", [
            "TckrSymb", "SctyCtgyNm", "CrpnNm", "UndrlygTckrSymb1",
            "Asst", "ISIN", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
            "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt",
            "RptDt"], [
            ("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A.", "", "",
             "BRPETRACNPR4", "CASH", "EQUITY-CASH", "", "", "", "",
             "2020-01-01", "", "2026-12-30"),
            ("PETRA357", "OPTION ON EQUITIES", "", "PETR4", "PETR4",
             "BRPETROQ1C57", "EQUITY-DERIVATE", "EQUITY OPTION",
             "26,00", "2027-01-15", "AMERICAN", "CALL",
             "2026-11-01", "2027-01-15", "2026-12-30"),
        ])

    def test_the_family_phrase_answers_its_instruments(self):
        self._seed()
        from webui.services.mercado.tickers import TickersService
        svc = TickersService()
        for q in ("EQUITY-DERIVATE", "OPTION ON EQUITIES",
                  "EQUITY OPTION"):
            out = svc.search(q=q)
            assert out["status"] == "ok", q
            tickers = {r["TckrSymb"] for r in out["rows"]}
            assert "PETRA357" in tickers, q

    def test_the_ticker_query_still_answers(self):
        """The plain q (ticker prefix) keeps its own answer — the
        widened q never narrows the old behavior."""
        self._seed()
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="PETR")
        tickers = {r["TckrSymb"] for r in out["rows"]}
        assert {"PETR4", "PETRA357"} <= tickers

    def test_the_dropdown_filter_keeps_its_exact_match(self):
        """The dropdown filters stay exact (their own contract) — the
        ctgy filter still answers its family alone."""
        self._seed()
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(ctgy="OPTION ON EQUITIES")
        tickers = {r["TckrSymb"] for r in out["rows"]}
        assert tickers == {"PETRA357"}


# ══════════════════════════════════════════════════════════════════════
# 4. THE ITAG LEG — the page finally carries the tag-along index
# ══════════════════════════════════════════════════════════════════════

class TestTheItagLeg:
    """The .61 round activated the sync alone; the .62 round lands
    the page leg — the nav sub, the service method, the adapter."""

    def test_the_nav_carries_the_itag_sub(self):
        from webui.nav import MERCADO_FAMILIES
        indices = [f for f in MERCADO_FAMILIES if f["id"] == "indices"][0]
        ids = [s["id"] for s in indices["subs"]]
        assert "itag" in ids
        # the deep link slug rides too
        slugs = [s["slug"] for s in indices["subs"]]
        assert "itag" in slugs

    def test_the_adapter_is_registered(self):
        from webui.adapters import registry
        assert registry.has("indices:itag")

    def test_the_view_builds_over_a_real_index_db(self, tmp_path,
                                                  monkeypatch):
        """index.db carrying ITAG constituents: the view answers the
        composition tables (the same _view every sibling rides)."""
        from data_sources.b3.index import catalog
        db = tmp_path / "index.db"
        conn = sqlite3.connect(str(db))
        conn.executescript(catalog.SCHEMA_SQL)
        for tk, nm, part, rank in (
                ("PETR4", "Petrobras PN", 8.0, 1),
                ("VALE3", "Vale ON", 6.5, 2)):
            conn.execute(
                """INSERT OR REPLACE INTO index_constituents
                   (index_code, ticker, company_name, type,
                    theorical_qty, participation, rank, ref_date,
                    synced_at)
                   VALUES ('ITAG', ?, ?, 'PN  N1', 1000, ?, ?,
                           '2026-12-30', 'x')""",
                (tk, nm, part, rank))
        conn.commit()
        conn.close()
        monkeypatch.setattr(catalog, "db_path", lambda: db)
        from webui.services.mercado.indexes import IndexesService
        out = IndexesService().itag()
        assert out.get("status") != "error"


# ══════════════════════════════════════════════════════════════════════
# 5. THE MARKET CHARTS — the options and lending evolution
# ══════════════════════════════════════════════════════════════════════

class TestTheMarketCharts:
    """The company pages' chart idiom, market-wide (the termo
    adaptation's own shape): one point per pregão retained."""

    def _seed_options(self) -> None:
        _mk_db("derivatives", [
            "TckrSymb", "RptDt", "SgmtNm", "TtlPos", "CvrdQty",
            "UcvrdQty", "OpnIntrst", "CurQty", "FwdPric", "Asst"], [
            ("PETRA357", "2026-12-29", "EQUITY CALL", "1000", "600",
             "400", "", "", "", "PETR"),
            ("PETRBK37", "2026-12-29", "EQUITY PUT", "500", "500", "0",
             "", "", "", "PETR"),
            # the duplicate (sym, session) — the max-TtlPos winner
            ("PETRA357", "2026-12-29", "EQUITY CALL", "2000", "1000",
             "1000", "", "", "", "PETR"),
            ("VALEA357", "2026-12-30", "EQUITY CALL", "800", "800",
             "0", "", "", "", "VALE"),
            ("VALEBQ37", "2026-12-30", "EQUITY PUT", "300", "0",
             "300", "", "", "", "VALE"),
            ("PETRA357", "2026-12-30", "EQUITY CALL", "1200", "700",
             "500", "", "", "", "PETR"),
        ])

    def test_the_options_market_chart(self):
        """Two pregões: the chart's series carry the per-pregão Σ
        (séries + contratos per side) and the duplicate never
        double-counts (the max-TtlPos winner owns 12-29)."""
        self._seed_options()
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section(sub="options")
        assert out["status"] == "ok"
        ch = out.get("chart")
        assert ch, "the options market chart"
        assert ch["data"]["labels"] == ["2026-12-29", "2026-12-30"]
        by_label = {ds["label"]: ds["data"]
                   for ds in ch["data"]["datasets"]}
        # the duplicate collapsed to the 2000 winner (not 3000).
        # [1.0.0.70] the SÉRIES bars retired with the free-float
        # composite round ("instead of Σ") — the CONTRATOS lines keep
        # the dedup verdict (the composite needs the CVM FRE leg this
        # rig does not carry; its twin lives in the .70 pins)
        assert by_label["Contratos calls"] == [2000.0, 2000.0]
        assert by_label["Contratos puts"] == [500.0, 300.0]
        assert "Séries calls" not in by_label, by_label.keys()
        # the latest table rides the same deduped winners
        petr = [r for r in out["rows"] if r["ticker"] == "PETR"][0]
        assert petr["call_oi"] == 1200.0
        assert petr["put_oi"] == 0.0

    def _seed_lending(self) -> None:
        _mk_db("lending", [
            "RptDt", "TckrSymb", "Company", "Type", "Market",
            "StockBalance", "AvgPric", "Balance"], [
            ("2026-12-29", "PETR4", "PETROBRAS", "PN", "TOTAL",
             "10000", "", "380000.00"),
            ("2026-12-29", "VALE3", "VALE", "ON", "TOTAL",
             "5000", "", "200000.00"),
            ("2026-12-30", "PETR4", "PETROBRAS", "PN", "TOTAL",
             "12000", "", "456000.00"),
            ("2026-12-30", "VALE3", "VALE", "ON", "TOTAL",
             "6000", "", "240000.00"),
        ])
        _mk_db("lending_balance", [
            "RptDt", "TckrSymb", "Company", "Market", "QtyCtrctsDay",
            "ValCtrctsDay", "DnrAvrgRate", "DnrMaxRate", "TkrAvrgRate",
            "BRLValue"], [
            ("2026-12-29", "PETR4", "PETROBRAS", "TOTAL", "10", "380",
             "0.0150", "0.02", "0.01", "380"),
            ("2026-12-30", "PETR4", "PETROBRAS", "TOTAL", "12", "456",
             "0.0160", "0.02", "0.01", "456"),
        ])

    def test_the_lending_market_chart(self):
        """[1.0.0.62→1.0.0.63] Two pregões — the user's .63 spec ("Saldo
        (R$) is irrelevant, you can remove that line. instead of Σ qtd
        (ações), i would prefer compounded median"): the saldo series
        RETIRED, the Σ replaced by the MEDIANA across tickers of each
        pregão's resolved lent quantity (the same BDI TOTAL-row
        resolution the table rides), and the taxa doador (méd.) stays
        (the registrations table's mean)."""
        self._seed_lending()
        from webui.services.mercado.tickers import TickersService
        out = TickersService().extra_section(sub="lending")
        assert out["status"] == "ok"
        ch = out.get("chart")
        assert ch, "the lending market chart"
        assert ch["type"] == "bar"
        assert ch["data"]["labels"] == ["2026-12-29", "2026-12-30"]
        by_label = {ds["label"]: ds["data"]
                   for ds in ch["data"]["datasets"]}
        # [1.0.0.70] THE MEDIANA RETIRED for the free-float composite
        # (the user's ask: "instead of Σ"): the Σ ações emprestadas
        # BARS carry the market size (12-29: 10000+5000 · 12-30:
        # 12000+6000), the taxa line reads the free-float weighted
        # mean (no FRE leg here — the simple mean fallback: (1,0+
        # 2,0)/2 = 1,5 · (1,2+2,0)/2 = 1,6)
        assert by_label["Ações emprestadas (Σ qtd)"] == \
            [15000.0, 18000.0]
        assert by_label["Taxa doador (free float) %"] == [1.5, 1.6]
        # the saldo series is GONE (the user's retirement)
        assert "Saldo (R$) Σ" not in by_label, by_label.keys()
        assert "Mediana qtd (ações)" not in by_label, by_label.keys()
        assert len(ch["data"]["datasets"]) == 2
        # the table keeps the latest session per ticker
        petr = [r for r in out["rows"] if r["ticker"] == "PETR4"][0]
        assert petr["qty"] == 12000.0
        assert petr["val"] == 456000.0

    def test_the_js_chart_card_opens_to_the_new_panes(self):
        """The renderer paints the payload chart for termo, options
        and lending (the .61 canvas was the termo pane's alone), and
        the .63 multi-chart card (data.charts — one card each, its
        own canvas id) extends it to every src pane."""
        from pathlib import Path
        js = (Path(__file__).resolve().parents[2]
              / "webui/static/js/modules/30-ticker-tools.js").read_text(
                  encoding="utf-8")
        # [1.0.0.63] the .62 sub whitelist is GONE — any payload
        # chart paints (after_hours joined the family)
        assert "} else if (data.chart) {" in js
        # the .63 multi-card: the list, one canvas per card
        assert "if (data.charts && data.charts.length)" in js
        assert 'id="tk-extra-src-chart-\' + cj' in js
        assert "getElementById('tk-extra-src-chart-' + idx)" in js


# ══════════════════════════════════════════════════════════════════════
# 6. THE KPI WHITELIST — the fundamentals items' own vocabulary
# ══════════════════════════════════════════════════════════════════════

class TestTheKpiWhitelist:
    """The [webui-adapters] violations on SAPR4 fundamentals (the
    user's console): ratio_grid items carrying key/value_raw — the
    chart builders read the same dicts they land; the guard knows the
    vocabulary now (the v2.0.11 value_num/spec precedent)."""

    def test_key_and_value_raw_validate_clean(self):
        from webui.adapters.contract import validate_section
        sec = {
            "title": "Retornos", "type": "ratio_grid",
            "categories": [{"label": "Retornos", "items": [
                {"label": "ROE", "value": "18,40%",
                 "value_raw": 0.184, "key": "roe",
                 "tooltip": "Lucro líquido / PL"},
                {"label": "ROA", "value": "7,20%",
                 "value_raw": 0.072, "key": "roa"},
            ]}],
        }
        assert validate_section(sec) == []

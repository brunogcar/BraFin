"""tests/webui/test_market_reads_64.py — [1.0.0.64] the three-reviews
round's own pins (deepseek · openai · z.ai on the 63 commit).

The three reviews of 1.0.0.63 converged on the same classes this
module pins:

  · _num_ord v3 — THE GROUPING GRAMMAR (openai P2: "1.2.3,45" read
    123.45, "12.34,56" read 1234.56 — misplaced thousands separators
    the .63 guard validated only AFTER normalization; deepseek P3-2:
    a dot-thousands integer "1.234.567" read NULL; deepseek P3-3:
    whitespace-padded values read NULL; z.ai P3: a 309-digit string
    read +inf on SQLite and RAISED on PostgreSQL);
  · the RESUMO run-start guard (openai P2 — a year opened at a close
    that PREDATES the position: buy Dec-31, last close Dec-30, the
    year booked +R$200 it never held) + the dark-month realized
    carry (deepseek P3-1 — a sale inside the dark window landed in
    no month and the months diverged from the year);
  · the walk-memo pre-read stamp (z.ai P2-1/openai P2 — a mid-walk
    sync cached the PRE-sync payload under the POST-sync stamp) and
    the root-switch bust (deepseek P3-6);
  · the lending pane's warm-hit zero-scan contract (openai P2 — the
    .63 answered a warm hit with a full-history pre-scan plus a
    per-render loan_balances read);
  · the quote-stale card's degraded state (openai P2/z.ai P3-3 — a
    failed read answered the healthy "all fresh" card) and the
    no-close-first sort (z.ai P3-3b);
  · the busca case-insensitive WHERE (openai P2 — PostgreSQL's
    case-sensitive LIKE missed what SQLite found);
  · the after-hours dedup full rank (z.ai P3-2 — a (vol, qty) tie
    resolved by arbitrary scan order) and the options pane's
    company-parity ratio colors (openai P3).

Run:  python -m pytest tests/webui/test_market_reads_64.py -q
      python -m pytest tests/webui/test_market_reads_64.py -q -m full
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path

import pytest

from tests.webui.conftest import _seed, _tx
import webui.services.carteira.portfolio_yearly as pymod
from webui.services.carteira.portfolio_yearly import yearly_summary_report


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_market_reads_62.py's
    _isolated_root): cfg.database_root → tmp_path, the env knobs
    cleared — the .59 hermeticity fence stands."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)


def _mk_bare(db_name: str, ddl: str, rows: list[tuple]) -> None:
    from core.config import cfg
    b3 = Path(cfg.database_root) / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / db_name))
    c.execute("DROP TABLE IF EXISTS "
              + ddl.split('(')[0].split()[-1])
    c.execute(ddl)
    if rows:
        c.executemany(
            f"INSERT INTO {ddl.split('(')[0].split()[-1]} VALUES ("
            f"{','.join('?' * len(rows[0]))})", rows)
    c.commit()
    c.close()


# ══════════════════════════════════════════════════════════════════════
# 1. _num_ord v3 — THE GROUPING GRAMMAR (file mode, SQLite)
# ══════════════════════════════════════════════════════════════════════

class TestTheNumOrdGroupingGrammar:
    """v3 validates the ORIGINAL representation, TRIMMED, before any
    normalization — the three reviews' shapes, one portable
    expression."""

    def _q(self, shapes):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.executemany("INSERT INTO t VALUES (?)",
                         [(s,) for s in shapes])
        from webui.services.extra.extra import _num_ord
        return conn.execute(
            f"SELECT v, {_num_ord('v', 't')} FROM t").fetchall()

    def test_misplaced_groupings_answer_null(self):
        """openai P2 — the .63 guard validated the normalized
        candidate, so "1.2.3,45" read 123.45 and "12.34,56" read
        1234.56 (a plausible number, the quiet failure)."""
        shapes = ["1.2.3,45", "12.34,56", "1.23,45", "1.5,25",
                  "1.2,45", "1,23.456", "1.2.3.4", "1.234.56.789",
                  "1234.5678.9"]
        rows = self._q(shapes)
        assert all(n is None for _, n in rows), rows

    def test_the_us_and_edge_shapes_answer_null(self):
        """The US shape, the trailing comma, the empty integer part and
        the digit-cap overflow (z.ai P3 — the float8 raise)."""
        shapes = ["1,234.56", "1.234,", ",5", "9" * 309, "9" * 16,
                  "1,234,567"]
        rows = self._q(shapes)
        assert all(n is None for _, n in rows), rows

    def test_the_good_zoo_still_parses(self):
        """The pinned contract stands: the user's own log values, the
        whitespace-padded forms (deepseek P3-3 — the .63 read NULL),
        and the dot-thousands integer (deepseek P3-2 — the .63 read
        NULL and a large-volume row lost its ranking)."""
        good = {"11,25": 11.25, "1.234,56": 1234.56, "7,68": 7.68,
                "1234": 1234.0, "1.234": 1.234, "0,5": 0.5,
                "2.981.442,75": 2981442.75, " 11,25": 11.25,
                "11,25 ": 11.25, " 7,68 ": 7.68,
                "1.234.567": 1234567.0,
                "12.345.678.901": 12345678901.0,
                "999.999.999.999.999": 999999999999999.0,
                "12.345,67": 12345.67, "5.": 5.0, ".5": 0.5}
        rows = self._q(list(good))
        assert {v: n for v, n in rows} == good

    def test_the_digit_cap_pin(self):
        from webui.services.extra.extra import _NUM_ORD_MAX_DIGITS
        assert _NUM_ORD_MAX_DIGITS == 15


# ══════════════════════════════════════════════════════════════════════
# 2. THE RESUMO RUN-START GUARD (openai P2) — no pre-acquisition mark
# ══════════════════════════════════════════════════════════════════════

def _run(svc, monkeypatch, prices, book):
    _, aid = _seed(svc)
    for tx in book:
        assert _tx(svc, aid, **tx)["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2026, 12, 31))
    monkeypatch.setattr(pymod._perf, "_price_map",
                        lambda tk, a, b: prices)
    return yearly_summary_report(f"account:{aid}")


class TestThePreAcquisitionMark:
    """openai P2 — the fresh-close branch accepted the latest close
    at/before the edge regardless of WHEN the position began: a
    Dec-31 buy whose last pre-edge close is Dec-30 (two days — inside
    any freshness gate) opened the new year at a price the position
    never owned. The close must postdate the run's own start."""

    def test_the_dec31_buy_without_a_postbuy_close(
            self, svc, monkeypatch):
        """Book H — buy Dec-31-2025 @10, the last close before it
        Dec-30 @12, first post-buy close Jan-30-2026 @13, year-end
        @14. The .63 opened 2026 at the Dec-30 close (+R$200 the
        position never held); 2025 now answers '—' (its end edge has
        no post-acquisition close) and 2026 anchors at the first
        close inside its own year — never a pre-acquisition
        number."""
        book = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
                 "price": 10.0, "date": "2025-12-31"}]
        prices = (["2025-12-30", "2026-01-30", "2026-12-30"],
                  [12.0, 13.0, 14.0])
        rep = _run(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        # 2025: the only close at/before its end edge PREDATES the
        # buy — '—', never the Dec-30 mark
        assert ys["2025"]["lucro_br"] == "—", (
            "a pre-acquisition close must never price the edge")
        # 2026: the first close INSIDE the year anchors the opening
        # (13) — 100×(14−13) = 100, never the .63's +200 phantom
        assert ys["2026"]["lucro_raw"] == 100.0, ys["2026"]

    def test_the_dec31_buy_with_a_real_dec31_close(
            self, svc, monkeypatch):
        """Book J — the same buy with an ACTUAL Dec-31 close @12: the
        boundary telescopes (2025 = 200, 2026 = 200 — the two edges
        of the same instant read the same close, 2025 + 2026 = the
        book's whole 400)."""
        book = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
                 "price": 10.0, "date": "2025-12-31"}]
        prices = (["2025-12-30", "2025-12-31", "2026-01-30",
                   "2026-12-30"], [11.0, 12.0, 13.0, 14.0])
        rep = _run(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2025"]["lucro_raw"] == 200.0
        assert ys["2026"]["lucro_raw"] == 200.0

    def test_a_jan1_buy_measures_cost_to_end(self, svc, monkeypatch):
        """openai's second paired shape — the buy ON the year's first
        day: the year start edge is not-held (il=0) and the year
        measures cost→end (400), no edge close involved at all."""
        book = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
                 "price": 10.0, "date": "2026-01-01"}]
        prices = (["2025-12-30", "2026-12-30"], [12.0, 14.0])
        rep = _run(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2026"]["lucro_raw"] == 400.0

    def test_the_midyear_pre_acquisition_close(self, svc, monkeypatch):
        """The same class mid-year — buy Mar-10, the only close at or
        before Mar's end edge is Feb-01 (a month STALE-fresh but
        PRE-acquisition): the Mar row answers '—', never the Feb
        mark, and the April row (at-cost anchor, close Apr-05) owns
        the move; the months telescope into the year."""
        book = [{"ticker": "PETR4", "type": "buy", "quantity": 100,
                 "price": 10.0, "date": "2026-03-10"}]
        prices = (["2026-02-01", "2026-04-05"], [9.0, 12.0])
        rep = _run(svc, monkeypatch, prices, book)
        months = {r["label"]: r
                  for r in rep["by_year"]["2026"]["rows"]}
        assert months["Mar"]["lucro_br"] == "—", (
            "the Feb-01 close predates the run — never a mark")
        assert months["Abr"]["lucro_raw"] == 200.0
        lit = [m["lucro_raw"] for m in
               rep["by_year"]["2026"]["rows"]
               if m["lucro_raw"] is not None]
        assert round(sum(lit), 2) == 200.0
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2026"]["lucro_raw"] == 200.0


class TestTheDarkMonthRealizedCarry:
    """deepseek P3-1 — the .63 "months telescope by construction"
    claim failed when a SALE fell inside the dark window: buy Jan-10,
    sell Fev-1, first close Abr-1 — the year read 200 while the lit
    months read 150; the Fev realized leg landed in no month. The
    poisoned months' realized now rides the next lit month's Lucro."""

    def test_the_sale_in_the_dark_window_carries(self, svc, monkeypatch):
        book = [
            {"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 10.0, "date": "2025-01-10"},
            {"ticker": "PETR4", "type": "sell", "quantity": 50,
             "price": 11.0, "date": "2025-02-01"},
        ]
        prices = (["2025-04-01", "2025-12-30"], [12.0, 13.0])
        rep = _run(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        # the year: realized 50 + 50×(13−10) = 200
        assert ys["2025"]["lucro_raw"] == 200.0
        months = {r["label"]: r
                  for r in rep["by_year"]["2025"]["rows"]}
        # the dark months stay '—' (their OWN realized shows in the
        # Realizado column — the column keeps each month's legs)
        assert months["Jan"]["lucro_br"] == "—"
        assert months["Fev"]["lucro_br"] == "—"
        assert months["Fev"]["realizado_raw"] == 50.0
        # Abr opens AT COST (the .63 anchor) + the CARRIED Fev leg:
        # 50×(12−10) + 50 = 150; Dez owns 50×(13−12) = 50
        assert months["Abr"]["lucro_raw"] == 150.0
        assert months["Abr"]["realizado_raw"] == 0.0
        assert months["Dez"]["lucro_raw"] == 50.0
        lit = [m["lucro_raw"] for m in
               rep["by_year"]["2025"]["rows"]
               if m["lucro_raw"] is not None]
        assert round(sum(lit), 2) == 200.0, (
            "the lit months must telescope into the year — the dark "
            "months' realized rides the first lit month's Lucro")
        # the carry disclosure rides the notes
        assert any("primeiro mês aceso" in n for n in rep["notes"])


# ══════════════════════════════════════════════════════════════════════
# 3. THE WALK-MEMO PRE-READ STAMP + THE ROOT-SWITCH BUST
# ══════════════════════════════════════════════════════════════════════

_DERIV_DDL = (
    "CREATE TABLE derivatives (TckrSymb TEXT, RptDt TEXT, Asst TEXT,"
    " SgmtNm TEXT, OpnIntrst TEXT, CurQty TEXT, FwdPric TEXT,"
    " TtlPos TEXT, CvrdQty TEXT, UcvrdQty TEXT)"
)


def _seed_options(n_rows: int = 4) -> None:
    rows = []
    for i in range(n_rows):
        rows.append((f"SYM{i}A357", "2026-12-29", "PETR",
                     "EQUITY CALL", "100", "", "", "50", "25", "25"))
    _mk_bare("derivatives.db", _DERIV_DDL, rows)


class TestTheWalkMemoPreReadStamp:
    """z.ai P2-1 · openai P2 — the .63 put computed the stamp AFTER
    the walk: a sync committing mid-walk cached the PRE-sync payload
    under the POST-sync stamp and every later render served it until
    the NEXT sync. The pane captures the stamp BEFORE the walk's
    read and passes it into the put — a mid-walk flip leaves the
    memo keyed to the pre-walk state and the next render re-walks."""

    def test_a_mid_walk_stamp_flip_never_poisons_the_memo(
            self, monkeypatch):
        from webui.services.mercado import tickers as tmod
        _seed_options()
        TS = tmod.TickersService
        real_sig = TS._src_walk_signature
        seq: dict = {}

        def flipping(*args, **kwargs):
            # [1.0.0.65] the .65 render asks the DERIVATIVES stamp
            # THREE times around the walk: the counts memo's own
            # signature (1), the pane's pre-walk capture (2 — the
            # memo's own get short-circuits on a missing entry, no
            # sig call there) — the flip starts at the call AFTER the
            # capture (3+ = the walk's later lookups), so the pane
            # still captures the real stamp and every LATER call
            # answers the POST-sync stamp (a sync landed mid-walk —
            # the .63's put would recompute the stamp HERE and cache
            # it over pre-sync data).
            which = args[-1]
            seq[which] = seq.get(which, 0) + 1
            if seq[which] > 2:
                return real_sig(which) + ("post-sync",)
            return real_sig(which)

        monkeypatch.setattr(TS, "_src_walk_signature", flipping)
        TS._walk_memos.clear()
        TS._SRC_COUNTS_MEMO.clear()
        out = TS().extra_section(sub="options")
        assert out["status"] == "ok"
        assert out["rows"], "the walk ran (the flip is not an error)"
        memo = TS._walk_memos["extra_options"]
        # the stored stamp is the PRE-WALK capture — not the .63's
        # post-walk recompute (which answered "post-sync" here)
        assert memo["sig"] == real_sig("derivatives"), (
            "the memo must ride the stamp captured BEFORE the walk")
        # and the post-flip lookup MISSES — the next render re-walks
        # instead of serving the payload walked under the old state
        assert TS._walk_memo_get("extra_options",
                                 "derivatives") is None
        monkeypatch.setattr(TS, "_src_walk_signature", real_sig)

    def test_the_root_switch_busts_the_memo(self, tmp_path):
        """deepseek P3-6 — the .62 pin covered the INSTRUMENTS stamp
        memo; the WALK memo rides the same resolved-path leg. A
        data-root switch to another db with IDENTICAL (mtime, size)
        must bust the memo — the path is the root identity."""
        import os
        import shutil
        from webui.services.mercado import tickers as tmod
        _seed_options()
        # two roots carrying IDENTICAL b3 trees (copytree preserves
        # the mtimes — the file twin of the stamp is the same, only
        # the resolved path differs)
        from core.config import cfg
        root_a = tmp_path / "a"
        root_b = tmp_path / "b"
        shutil.copytree(str(Path(cfg.database_root) / "b3"),
                        str(root_a / "b3"))
        shutil.copytree(str(Path(cfg.database_root) / "b3"),
                        str(root_b / "b3"))
        os.environ["WEBUI_DATA_ROOT"] = str(root_a)
        try:
            TS = tmod.TickersService
            TS._walk_memos.clear()
            out = TS().extra_section(sub="options")
            assert out["status"] == "ok"
            assert out["rows"], "the walk ran under root A"
            assert TS._walk_memos, "the memo stored under root A"
            # the switch to root B — same mtime, same size, another
            # resolved path: the memo must bust (deepseek's P3-6)
            os.environ["WEBUI_DATA_ROOT"] = str(root_b)
            assert TS._walk_memo_get(
                "extra_options", "derivatives") is None, (
                "a data-root switch must bust the walk memo — the "
                "resolved path is the signature's root identity")
        finally:
            os.environ.pop("WEBUI_DATA_ROOT", None)
            TS._walk_memos.clear()


# ══════════════════════════════════════════════════════════════════════
# 4. THE LENDING WARM-HIT ZERO-SCAN CONTRACT (openai P2)
# ══════════════════════════════════════════════════════════════════════

_LENDING_DDL = (
    "CREATE TABLE lending_open_positions (RptDt TEXT, TckrSymb TEXT,"
    " Company TEXT, Market TEXT, StockBalance TEXT, AvgPric TEXT,"
    " Balance TEXT)"
)


class TestTheLendingWarmHitContract:
    """openai P2 — the .63 lending pane answered a WARM hit with a
    full-history pre-scan (its dead outer walk) plus a per-render
    loan_balances read. The warm hit now answers the taxa series
    from the memo payload itself."""

    def _seed(self) -> None:
        _mk_bare("lending.db", _LENDING_DDL, [
            # 12-29: PETR4 TOTAL 10000 + VALE3 TOTAL 5000
            ("2026-12-29", "PETR4", "PETROBRAS", "TOTAL", "10000",
             "", "100000,00"),
            ("2026-12-29", "VALE3", "VALE", "TOTAL", "5000", "",
             "50000,00"),
            # 12-30: PETR4 12000 + VALE3 6000
            ("2026-12-30", "PETR4", "PETROBRAS", "TOTAL", "12000",
             "", "120000,00"),
            ("2026-12-30", "VALE3", "VALE", "TOTAL", "6000", "",
             "60000,00"),
        ])
        _mk_bare(
            "lending.db",
            "CREATE TABLE loan_balances (RptDt TEXT, TckrSymb TEXT,"
            " DnrAvrgRate TEXT)", [
                ("2026-12-29", "PETR4", "0,03"),
                ("2026-12-30", "PETR4", "0,04"),
            ])

    def test_the_taxa_rides_the_memo_not_the_table(self, monkeypatch):
        """A warm render answers the taxa series from the MEMO —
        zero loan_balances reads (the .63 re-read the table on
        every render, openai P2's second leg)."""
        from webui.services.mercado import tickers as tmod
        self._seed()
        TS = tmod.TickersService
        TS._walk_memos.clear()

        # a spy over the lending connections — counts every
        # loan_balances query the pane runs (a SHARED counter: each
        # render opens its own connection)
        counter = {"loan_reads": 0}

        class _SpyConn:
            def __init__(self, inner):
                self._inner = inner

            def execute(self, sql, *a, **kw):
                if "loan_balances" in str(sql):
                    counter["loan_reads"] += 1
                return self._inner.execute(sql, *a, **kw)

            def __getattr__(self, name):
                return getattr(self._inner, name)

        real_connect = TS._src_connect

        def connect_spy(*args, **kwargs):
            which = args[-1] if args else kwargs.get("which")
            conn = real_connect(which, **kwargs)
            if which == "lending" and conn is not None:
                return _SpyConn(conn)
            return conn

        monkeypatch.setattr(TS, "_src_connect", connect_spy)
        a = TS().extra_section(sub="lending")
        assert a["status"] == "ok"
        ch = a["chart"]
        tx = {d["label"]: d for d in ch["data"]["datasets"]}
        # the taxa answers as a LINE now (the user's ask) with the
        # real values (0,03 → 3.0% · 0,04 → 4.0%). [1.0.0.70] the
        # label reads the FREE-FLOAT weighted read (this rig carries
        # no FRE/bridge leg — the simple-mean fallback answers the
        # same values)
        assert tx["Taxa doador (free float) %"]["type"] == "line"
        assert tx["Taxa doador (free float) %"]["data"] == [3.0, 4.0]
        cold_reads = counter["loan_reads"]
        assert cold_reads >= 1, "the cold walk read the taxa"
        # THE WARM HIT — same stamp, zero loan_balances reads
        b = TS().extra_section(sub="lending")
        assert b["status"] == "ok"
        warm_reads = counter["loan_reads"] - cold_reads
        assert warm_reads == 0, (
            "a warm hit must answer the taxa from the memo — the .63 "
            "re-read loan_balances on every render (openai P2)")
        chb = b["chart"]
        txb = {d["label"]: d for d in chb["data"]["datasets"]}
        assert txb["Taxa doador (free float) %"]["data"] == [3.0, 4.0]


# ══════════════════════════════════════════════════════════════════════
# 5. THE QUOTE-STALE CARD — the degraded state + the no-close sort
# ══════════════════════════════════════════════════════════════════════

class TestTheQuoteStaleCardDegradedState:
    """openai P2 · z.ai P3-3 — the .63 answered the healthy empty
    card when the READ itself failed (a false health signal, the
    exact opposite of the card's job); and the no-close ticker
    sorted AFTER every lagging one (the 10-item cap could truncate
    it out)."""

    def test_a_failed_read_flags_every_held_ticker(self, monkeypatch):
        import webui.services.painel.home as hmod
        monkeypatch.setattr(
            hmod.HomeService, "_held_tickers",
            staticmethod(lambda: {"PETR4", "VALE3"}))
        # the read raises — the .63 answered the healthy empty card
        def _boom(syms, df):
            raise RuntimeError("cotahist unreadable")
        monkeypatch.setattr(
            "data_sources.b3.cotahist.query_engine.daily_closes",
            _boom)
        card = hmod.HomeService._quote_stale_card()
        assert card["items"], "a failed read is never 'all fresh'"
        assert {i["code"] for i in card["items"]} == {
            "PETR4", "VALE3"}
        assert all(i["flag"] == "🕳️" for i in card["items"])

    def test_a_non_ok_answer_flags_every_held_ticker(
            self, monkeypatch):
        import webui.services.painel.home as hmod
        monkeypatch.setattr(
            hmod.HomeService, "_held_tickers",
            staticmethod(lambda: {"PETR4"}))
        monkeypatch.setattr(
            "data_sources.b3.cotahist.query_engine.daily_closes",
            lambda syms, df: {"status": "error", "symbols": {}})
        card = hmod.HomeService._quote_stale_card()
        assert [i["code"] for i in card["items"]] == ["PETR4"]
        assert card["items"][0]["flag"] == "🕳️"

    def test_the_darkest_ticker_leads_the_card(self, monkeypatch):
        """z.ai P3-3b — the no-close ticker sorts FIRST now (the
        .63's (1, tk) key sat it after every lagging one)."""
        import webui.services.painel.home as hmod
        monkeypatch.setattr(
            hmod.HomeService, "_held_tickers",
            staticmethod(lambda: {"PETR4", "ZZZZ4"}))
        monkeypatch.setattr(
            "data_sources.b3.cotahist.query_engine.daily_closes",
            lambda syms, df: {"status": "ok", "symbols": {
                "PETR4": {"2026-06-30": 38.0}}})
        card = hmod.HomeService._quote_stale_card()
        codes = [i["code"] for i in card["items"]]
        assert codes[0] == "ZZZZ4", (
            "the no-close ticker leads — the cap never truncates it")
        assert card["items"][0]["flag"] == "🕳️"


# ══════════════════════════════════════════════════════════════════════
# 6. THE BUSCA CASE-INSENSITIVE WHERE (openai P2)
# ══════════════════════════════════════════════════════════════════════

def _seed_instruments() -> None:
    _mk_bare(
        "instruments.db",
        "CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
        " MktNm TEXT, SctyCtgyNm TEXT, SgmtNm TEXT, ISIN TEXT)",
        [("PETR4", "PETROBRAS", "SPOT", "SHARE",
          "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRPETRACNOR0"),
         ("VALE3", "VALE", "SPOT", "SHARE",
          "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRVALEACNOR0")])


class TestTheBuscaCaseInsensitiveWhere:
    """openai P2 — the rank compared UPPER(…) on both sides but the
    WHERE rode the bare ``col LIKE ?``: SQLite's LIKE is ASCII-case-
    insensitive, PostgreSQL's is case-SENSITIVE — a lowercase q
    matched on one engine and missed on the other. Both sides ride
    UPPER now."""

    def test_lowercase_q_finds_the_uppercase_rows(self):
        from webui.services.mercado.tickers import TickersService
        _seed_instruments()
        # lowercase ticker
        out = TickersService().search(q="petr4")
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        # lowercase name fragment
        out = TickersService().search(q="petrobras")
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        # lowercase ISIN fragment
        out = TickersService().search(q="brpetracnor0")
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        # lowercase vocabulary phrase — the .62 widening's own twin
        out = TickersService().search(
            q="equity-derivate - option on equities")
        assert {r["TckrSymb"] for r in out["rows"]} == {
            "PETR4", "VALE3"}

    def test_the_uppercase_q_still_answers(self):
        from webui.services.mercado.tickers import TickersService
        _seed_instruments()
        out = TickersService().search(q="PETR")
        assert out["rows"][0]["TckrSymb"] == "PETR4"


# ══════════════════════════════════════════════════════════════════════
# 7. THE AFTER-HOURS FULL-RANK TIE + THE OPTIONS RATIO PARITY
# ══════════════════════════════════════════════════════════════════════

class TestTheAfterHoursFullRankTie:
    """z.ai P3-2 — the .63 after-hours dedup kept the weak
    (vol, qty) rank: two rows sharing it with different prices
    resolved by arbitrary scan order (a re-sync could flip the
    displayed price). The last/avg prices join the rank and the raw
    row's string tuple is the final compare."""

    def _seed(self, swap: bool) -> None:
        # THE TIE: two rows on the LATEST session sharing (vol, qty)
        # with different prices — the .63's weak rank resolved it
        # by scan order (z.ai P3-2); an older session rides along so
        # the chart has its two dates
        rows = [
            ("PETR4", "2026-12-29", "37,00", "900", "33300,00"),
            ("PETR4", "2026-12-30", "38,10", "1000", "38000,00"),
            ("PETR4", "2026-12-30", "39,00", "1000", "38000,00"),
        ]
        if swap:
            rows = [rows[0], rows[2], rows[1]]
        _mk_bare(
            "after_hours.db",
            "CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
            " TradAvrgPric TEXT, FinInstrmQty TEXT, NtlFinVol"
            " TEXT)", rows)

    def test_the_price_tie_is_order_independent(self):
        from webui.services.mercado import tickers as tmod
        TS = tmod.TickersService
        self._seed(False)
        a = TS().extra_section(sub="after_hours")
        petr_a = [r for r in a["rows"] if r["ticker"] == "PETR4"][0]
        # the (vol, qty) tie — the greater (last, avg) wins, the
        # raw-row tuple the final compare: 39,00, both orders
        assert petr_a["avg_br"] == "39,00", petr_a
        TS._walk_memos.clear()
        self._seed(True)
        b = TS().extra_section(sub="after_hours")
        petr_b = [r for r in b["rows"] if r["ticker"] == "PETR4"][0]
        assert petr_b["avg_br"] == petr_a["avg_br"]


class TestTheOptionsRatioCompanyParity:
    """openai P3 — the .63 twin keyed the color RULE on the ratio
    VALUE: a no-puts session read None and painted RED ("below 1"),
    while the company page it copied compares the COUNTS and paints
    it green. The market twin rides the company's own count-compare
    now."""

    def test_a_no_put_session_paints_green(self):
        from webui.services.mercado import tickers as tmod
        from webui.services.opcoes.options import (
            _COLOR_RATIO_G, _COLOR_RATIO_Y)
        _mk_bare("derivatives.db", _DERIV_DDL, [
            # 12-29: two calls, ONE put → 2.0 green (the count rule)
            ("PETRA357", "2026-12-29", "PETR", "EQUITY CALL",
             "", "", "", "1000", "500", "500"),
            ("VALEA357", "2026-12-29", "VALE", "EQUITY CALL",
             "", "", "", "800", "400", "400"),
            ("PETRBK37", "2026-12-29", "PETR", "EQUITY PUT",
             "", "", "", "300", "150", "150"),
            # 12-30: one call, ZERO puts → ratio None, color GREEN
            # (the company's own call>put compare — never the .63's
            # red)
            ("PETRA357", "2026-12-30", "PETR", "EQUITY CALL",
             "", "", "", "1200", "700", "300"),
        ])
        TS = tmod.TickersService
        TS._walk_memos.clear()
        out = TS().extra_section(sub="options")
        assert out["status"] == "ok"
        rb = out["charts"][1]["chart"]
        r_ds = {d["label"]: d for d in rb["data"]["datasets"]}
        assert r_ds["Razão (C/P)"]["data"] == [2.0, None]
        assert r_ds["Razão (C/P)"]["backgroundColor"] == [
            _COLOR_RATIO_G, _COLOR_RATIO_G], (
            "a no-put session is not a 'below 1' day — the company's "
            "own count-compare paints it green")
        # the equal-count day stays yellow
        _mk_bare("derivatives.db", _DERIV_DDL, [
            ("PETRA357", "2026-12-29", "PETR", "EQUITY CALL",
             "", "", "", "1000", "500", "500"),
            ("PETRBK37", "2026-12-29", "PETR", "EQUITY PUT",
             "", "", "", "300", "150", "150"),
            ("PETRA357", "2026-12-30", "PETR", "EQUITY CALL",
             "", "", "", "1200", "700", "300"),
            ("PETRBK37", "2026-12-30", "PETR", "EQUITY PUT",
             "", "", "", "300", "150", "150"),
        ])
        TS._walk_memos.clear()
        out = TS().extra_section(sub="options")
        rb = out["charts"][1]["chart"]
        r_ds = {d["label"]: d for d in rb["data"]["datasets"]}
        assert r_ds["Razão (C/P)"]["data"] == [1.0, 1.0]
        assert r_ds["Razão (C/P)"]["backgroundColor"] == [
            _COLOR_RATIO_Y, _COLOR_RATIO_Y]


# ══════════════════════════════════════════════════════════════════════
# 8. THE OpnIntrst NULLS LAST PIN (deepseek P3-4) + the side-by-side
#    grid's own JS/CSS string pins
# ══════════════════════════════════════════════════════════════════════

class TestTheFourthRankingSiteAndTheGrid:
    """deepseek P3-4 — the fourth ranking site (OpnIntrst in the
    futures OI read) carries the same guarded key + DESC NULLS LAST
    the three trades sites own (pinned by name — the .63 pins
    covered only the trades trio); and the .64 side-by-side grid
    rides its own class in the JS and the CSS."""

    def test_the_opnintrst_site_pinned(self):
        src = (Path(__file__).resolve().parents[2] / "webui"
               / "services" / "extra" / "extra.py").read_text(
                   encoding="utf-8")
        # the fourth ranking site — the same guarded key + the
        # explicit NULLS LAST the trades trio owns, pinned by name
        # (the .63 pins covered the trades trio only — deepseek
        # P3-4)
        assert ('"  " + _num_ord("OpnIntrst", "d")'
                ' + " DESC NULLS LAST,"' in src), (
            "the futures OI ranking must ride the guarded key with "
            "the explicit NULLS LAST")

    def test_the_side_by_side_grid_pins(self):
        base = Path(__file__).resolve().parents[2] / "webui"
        js = (base / "static/js/modules/30-ticker-tools.js"
              ).read_text(encoding="utf-8")
        css = (base / "static/css/app.css").read_text(encoding="utf-8")
        assert "tk-extra-charts-grid" in js
        assert "tk-extra-charts-grid" in css


# ══════════════════════════════════════════════════════════════════════
# 9. EXTERNAL MODE — the real embedded PostgreSQL tier (the user's
#    own machine shape; -m full): the v3 grammar's malformed zoo
#    never raises (z.ai P3's float8 raise class) and the busca's
#    case-insensitive WHERE answers lowercase queries on PostgreSQL
#    (openai P2 — the engine whose bare LIKE is case-SENSITIVE)
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.full
class TestThe64ExternalPostgres:
    """The anchor set over a real PostgreSQL — the user's shared-db
    shape."""

    @pytest.fixture(scope="class")
    def rig(self, request, tmp_path_factory):
        pgserver = pytest.importorskip(
            "pgserver", reason="pg tier absent")
        pytest.importorskip("psycopg", reason="pg tier absent")
        import os
        import tempfile
        root = Path(tmp_path_factory.mktemp("r64_root"))
        os.environ["WEBUI_DATA_ROOT"] = str(root)
        os.environ.pop("WEBUI_DB_SOURCE", None)
        (root / "b3").mkdir(parents=True)
        # instruments — the busca tier's own table
        c = sqlite3.connect(str(root / "b3" / "instruments.db"))
        c.execute(
            "CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
            " MktNm TEXT, SctyCtgyNm TEXT, SgmtNm TEXT, ISIN TEXT)")
        c.executemany(
            "INSERT INTO instruments VALUES (?,?,?,?,?,?)",
            [("PETR4", "PETROBRAS", "SPOT", "SHARE",
              "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRPETRACNOR0"),
             ("VALE3", "VALE", "SPOT", "SHARE",
              "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRVALEACNOR0")])
        c.commit()
        c.close()

        server = pgserver.get_server(
            Path(tempfile.mkdtemp(prefix="r64_srv_")))
        url = server.get_uri()
        from database import migrate_pg
        assert migrate_pg.main([url]) == 0
        assert migrate_pg.main([url, "--verify"]) == 0
        os.environ["WEBUI_DB_SOURCE"] = "external"
        os.environ["WEBUI_DB_URL"] = url
        request.cls._rig = {"url": url, "root": root}
        yield {"url": url, "root": root}
        os.environ.pop("WEBUI_DB_SOURCE", None)
        os.environ.pop("WEBUI_DB_URL", None)
        os.environ.pop("WEBUI_DATA_ROOT", None)
        from data_sources._base import pg as pgmod
        pgmod.close_external_pools()

    @pytest.fixture()
    def rig_env(self, rig, monkeypatch):
        """The root conftest's per-test env isolation deletes
        WEBUI_DATA_ROOT — pin both knobs for THIS test."""
        monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
        monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
        monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
        return rig

    def test_the_v3_grammar_never_raises_on_postgres(self, rig_env):
        """z.ai P3's class — the .63 expression RAISED "out of range
        for type double precision" on a 309-digit cell and killed
        the whole chunk-read; v3's digit cap answers NULL before the
        CAST, and the misgrouping zoo answers NULL on the real
        engine too."""
        from webui.services.extra.extra import _num_ord
        from data_sources.b3.api.catalog import connect as _tr_connect
        conn = _tr_connect("instruments", read_only=True)
        try:
            bad = ["1.2.3,45", "12.34,56", "1.23,45", "1,234.56",
                   "1.234,", ",5", "9" * 309, "9" * 16, "11,25,00",
                   "abc,1", "-", "n/d"]
            for s in bad:
                row = conn.execute(
                    f"SELECT {_num_ord('v', 't')}"
                    " FROM (SELECT ? AS v) t", (s,)).fetchone()
                assert row[0] is None, (s, row[0])
            for s, want in (("11,25", 11.25), ("1.234,56", 1234.56),
                            ("2.981.442,75", 2981442.75),
                            ("1.234.567", 1234567.0),
                            (" 7,68 ", 7.68)):
                row = conn.execute(
                    f"SELECT {_num_ord('v', 't')}"
                    " FROM (SELECT ? AS v) t", (s,)).fetchone()
                assert row[0] == pytest.approx(want), (s, row[0])
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def test_the_lowercase_busca_on_postgres(self, rig_env):
        """openai P2's own ask — the external-PG regression with
        lowercase ticker, company name and vocabulary queries: the
        .63 WHERE (bare LIKE) matched none of them on PostgreSQL."""
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="petr4")
        assert out["status"] == "ok"
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        out = TickersService().search(q="petrobras")
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        out = TickersService().search(
            q="equity-derivate - option on equities")
        assert {r["TckrSymb"] for r in out["rows"]} == {
            "PETR4", "VALE3"}

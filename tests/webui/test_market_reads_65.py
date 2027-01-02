"""tests/webui/test_market_reads_65.py — [1.0.0.65] the round's own
pins (the .64 reviews — claude · openai · z.ai — plus the user's two
feature asks).

The 💵 PREÇO COMPOSITE (the user's ask: "add new subtab - Preço - add
emote as well … add 3 sub-subtabs 4 - 12 - 52 (all those semanas,
weeks) … you will average by Free float, composite from
…/TPIS3/preco/fibonacci from all the companies. we for now will do
to each preço (cotação), low and high (for the period), media 20
(price) and media 200 (price)"): one free-float-weighted price series
built from every listed company's MAIN class (cotahist closes × CVM
FRE pct_total_circulacao via the bridge), the LOW/HIGH rolling
channel + M 20/M 200 the company price page's own evolution charts
read, the 4/12/52-week sub-subtabs mirroring the fibonacci Swings.

Run:  python -m pytest tests/webui/test_market_reads_65.py -q
"""
from __future__ import annotations

import sqlite3
from datetime import date as _date, timedelta as _td
from pathlib import Path

import pytest

from tests.webui.conftest import PETR


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_market_reads_62.py's
    _isolated_root): cfg.database_root → tmp_path, the env knobs
    cleared — the .59 hermeticity fence stands. The class-level walk
    memos clear too (the .65 preco pane owns one; every test here
    re-seeds its own cotahist/bridge/fre trio)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    yield
    TickersService._walk_memos.clear()


def _seed_preco(root: Path, *, sessions: int = 30,
                petr4_high_from: int = 11,
                extra_rows: list[tuple] | None = None) -> None:
    """The composite's own hand-math seed: a cotahist of `sessions`
    consecutive days (bdi 2, à vista) where PETR4 reads 10.0 until
    `petr4_high_from` then 11.0, PETR3 reads 999 (a noisy sibling
    that must NEVER ride — its volume is 1/1000 of PETR4's), VALE3
    reads 30.0 flat, ZZKK3 reads 5.0 (a company with NO bridge row —
    excluded, counted); the bridge maps PETR3/PETR4→PETR and
    VALE3→VALE; the FRE answers PETR free float 20 and VALE 40 (the
    latest reference date wins, the higher versao on a tie — the
    engine's own amendment rule)."""
    b3 = root / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    from data_sources.b3.cotahist.catalog import SCHEMA_SQL
    c = sqlite3.connect(str(b3 / "cotahist.db"))
    c.executescript(SCHEMA_SQL.replace(
        "DROP TABLE IF EXISTS cotahist;\n", ""))
    base = _date(2026, 2, 1)
    rows = []
    for i in range(sessions):
        d = (base + _td(days=i)).isoformat()
        petr4_close = 10.0 if (i + 1) < petr4_high_from else 11.0
        rows.append((d, "PETR4", petr4_close, 1000.0))
        rows.append((d, "PETR3", 999.0, 1.0))
        rows.append((d, "VALE3", 30.0, 500.0))
        rows.append((d, "ZZKK3", 5.0, 10.0))
    for (d, sym, close, vol) in (extra_rows or []):
        rows.append((d, sym, close, vol))
    c.executemany(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES (?, ?, 'X', 2, 10, ?, ?, 100, 'x')", rows)
    c.commit()
    c.close()
    cvm = root / "cvm"
    cvm.mkdir(parents=True, exist_ok=True)
    b = sqlite3.connect(str(cvm / "bridge.db"))
    b.execute("""CREATE TABLE IF NOT EXISTS ticker_map (
        ticker TEXT PRIMARY KEY, cnpj TEXT)""")
    b.executemany(
        "INSERT INTO ticker_map (ticker, cnpj) VALUES (?, ?)",
        [("PETR3", PETR), ("PETR4", PETR), ("VALE3", "33000167000199")])
    b.commit()
    b.close()
    from data_sources.cvm.fre.catalog import SCHEMA_SQL as FRE_SCHEMA
    f = sqlite3.connect(str(cvm / "fre.db"))
    f.executescript(FRE_SCHEMA)
    # PETR: a superseded v1 (11.0) beside the winning v2 (20.0) on
    # the latest date, and an older date entirely (12.0) — the
    # latest-date/max-versao rule answers 20.0
    for doc, ref, ver, pct in ((1, "2025-12-31", 1, 11.0),
                               (2, "2025-12-31", 2, 20.0),
                               (3, "2024-12-31", 1, 12.0)):
        f.execute(
            """INSERT INTO distribuicao_capital (cnpj, id_documento,
               data_referencia, versao, pct_total_circulacao)
               VALUES (?, ?, ?, ?, ?)""",
            (PETR, doc, ref, ver, pct))
    f.execute(
        """INSERT INTO distribuicao_capital (cnpj, id_documento,
           data_referencia, versao, pct_total_circulacao)
           VALUES ('33000167000199', 4, '2025-12-31', 1, 40.0)""")
    f.commit()
    f.close()


def _approx(v: float) -> float:
    return pytest.approx(v, abs=0.01)


# ══════════════════════════════════════════════════════════════════════
# 1. the composite's own math + the 4/12/52-week sub-subtabs
# ══════════════════════════════════════════════════════════════════════

class TestThePrecoComposite:
    """The free-float-weighted price series + the pane's chart/table
    payload (the user's own hand spec)."""

    def _render(self, sub: str = "preco:4"):
        from webui.services.mercado.tickers import TickersService
        return TickersService().extra_section(sub)

    def test_the_composite_math_and_channels(self, tmp_path):
        """Hand math ([1.0.0.68] THE CHAIN-LINKED COMPOSITE — the
        level is a chained index now, not a daily spot average): 30
        sessions; PETR4 (ff 20) reads 10.0 for 10 sessions then 11.0,
        VALE3 (ff 40) reads 30.0 flat → the base (session 0's own
        weighted average) = (20×10+40×30)/60 = 23,33; from the 11th
        session the level chains PETR4's +10% return at weight 1/3:
        23,33 × (1 + 20/60×0,10) = 24,11 (VALE3 flat contributes
        nothing — a name without a MOVE never moves the level). The
        4-week window ([1.0.0.67] 28 days — EXACT weeks) sees 29 of
        the 30 sessions; LOW 4 sem. = 23,33, HIGH 4 sem. = 24,11; the
        M 20 first paints 23,72 at session 20 (mean of the first 20
        LEVELS) and reads 24,11 at the end (the last 20 are all
        high-era); the M 200 stays '—' (30 sessions never fill it).
        PETR3 (999) never rides — the main class per root is the
        most traded one; ZZKK3 (no bridge row) stays out and COUNTS
        in the excluded row."""
        _seed_preco(tmp_path)
        out = self._render()
        assert out["status"] == "ok" and out["sub"] == "preco"
        assert out["label"] == "💵 Preço"
        assert out["window"] == 4
        ch = out["charts"][0]
        assert "4 semanas" in ch["title"]
        dss = ch["chart"]["data"]["datasets"]
        assert [d["label"] for d in dss] == [
            "Cotação", "LOW 4 sem.", "HIGH 4 sem.", "M 20", "M 200"]
        labels = ch["chart"]["data"]["labels"]
        # [1.0.0.67] the 28-day window: the seed's first session
        # (2026-02-01) falls OUT — the window opens 2026-02-02
        assert labels[0] == "2026-02-02" and labels[-1] == "2026-03-02"
        assert len(labels) == 29
        closes = dss[0]["data"]
        # [1.0.0.68] the chained levels: the BASE is session 0's own
        # weighted average (23,33 — both names flat, no returns), and
        # the 11th session chains PETR4's +10% at weight 1/3
        assert closes[0] == _approx(23.33)      # the base — flat names
        assert closes[8] == _approx(23.33)
        assert closes[9] == _approx(24.11)     # 23,33 × (1 + 1/30)
        assert closes[-1] == _approx(24.11)
        # the LOW/HIGH channel — trailing 28-day min/max at each
        # point (every point's lookback covers the whole seed)
        assert dss[1]["data"][-1] == _approx(23.33)
        assert dss[2]["data"][-1] == _approx(24.11)
        assert dss[1]["data"][0] == _approx(23.33)
        # the M 20 — 18 Nones (the seed's first session is outside
        # the window) then 23,72 at the first paint (mean of the
        # first 20 LEVELS), 24,11 at the end (the last 20 sessions
        # are all high-era)
        m20 = dss[3]["data"]
        assert m20[:18] == [None] * 18
        assert m20[18] == _approx(23.72)
        assert m20[-1] == _approx(24.11)
        # the M 200 never fills — all None, the table reads '—'
        assert dss[4]["data"] == [None] * len(labels)
        # the reads table — the hand values + the company counts
        rows = {r["label"]: r["value"] for r in out["rows"]}
        from webui.services._fmt import brl2
        assert rows["Cotação (composto)"] == brl2(24.1111)
        assert rows["LOW 4 semanas"] == brl2(23.3333)
        assert rows["HIGH 4 semanas"] == brl2(24.1111)
        assert rows["M 20 (composto)"] == brl2(24.1111)
        assert rows["M 200 (composto)"] == "—"
        assert rows["Companhias no composto"] == "2"
        assert rows["Sem free float (fora do composto)"] == "1"
        # the badge answers the composite's own company count (the
        # "nobadge" contract: no fake 0 on other panes, the real
        # count on this one)
        assert out["counts"]["preco"] == 2
        assert out["total"] == 2

    def test_the_sub_subtabs_and_the_suffix_gate(self, tmp_path):
        """The 4/12/52 windows ride ?sub=preco:N; an invalid window
        reads 4 (the first sub-subtab); the payload's window key
        names the pane's own tab."""
        _seed_preco(tmp_path)
        assert self._render("preco:12")["window"] == 12
        assert self._render("preco:52")["window"] == 52
        assert "52 semanas" in self._render("preco:52")["charts"][0][
            "title"]
        assert self._render("preco:9")["window"] == 4
        assert self._render("preco")["window"] == 4
        # the 52-week window is WIDER than the 4-week one (more
        # labels — the seed spans 30 days; the 4-week window = 28
        # days shows 29 of them, the 52-week shows all)
        n4 = len(self._render("preco:4")["charts"][0]["chart"][
            "data"]["labels"])
        n52 = len(self._render("preco:52")["charts"][0]["chart"][
            "data"]["labels"])
        assert n52 >= n4 == 29

    def test_the_nobadge_contract_no_fake_zero_on_other_panes(
            self, tmp_path):
        """[1.0.0.70] THE 💵 BADGE ANSWERS EVERY PANE — with the
        COMPOSITE'S OWN COUNT: the user's report ("when its on other
        tabs 💵 Preço doesnt display the number of instruments on
        tab name — all other tabs display the number") retired the
        .66 no-badge rule; the count rides the shared src-counts
        memo keyed on the composite's OWN three-source signature
        (the .66's staleness answered by the right key), so ANY
        pane's pill bar paints the same 💵 number the pane itself
        paints — and a termo pane without its DB still answers its
        own fail-open 0."""
        _seed_preco(tmp_path)
        out = self._render("preco:4")
        assert out["counts"]["preco"] == 2
        termo = self._render("termo")
        # [1.0.0.70] the 💵 badge rides EVERY pane now — the same
        # composite count, fresh under its own signature
        assert termo["counts"]["preco"] == 2
        assert termo["counts"]["termo"] == 0    # its own fail-open 0

    def test_no_free_float_answers_the_honest_empty(self, tmp_path):
        """A cotahist WITHOUT the CVM leg (no bridge/fre) cannot
        compose: every company lacks a weight, so the pane answers
        the db_missing empty state that names BOTH sources (the
        composite needs the two)."""
        _seed_preco(tmp_path)
        (tmp_path / "cvm" / "fre.db").unlink()
        from webui.services.mercado.tickers import TickersService
        TickersService._walk_memos.clear()
        out = TickersService().extra_section("preco:4")
        assert out["db_missing"] is True
        assert out["rows"] == []
        assert "cotahist" in out["empty_note"]
        assert "cvm-fre" in out["empty_note"]

    def test_the_walk_memo_busts_on_a_cotahist_sync(self, tmp_path):
        """The composite memoizes on the THREE-source stamp (cotahist
        · bridge · fre): a second render answers the same payload
        with zero re-walks (the memo entry exists), and a cotahist
        that grows under a NEW stamp busts it — the third render
        answers the new data (os.utime forces the mtime leg; the
        resolved-path/size legs move with the rows)."""
        import os
        from webui.services.mercado.tickers import TickersService
        _seed_preco(tmp_path)
        first = self._render("preco:4")
        memo = TickersService._walk_memos.get("extra_preco")
        assert memo and memo["payload"]["n"] == 2
        second = self._render("preco:4")
        assert (second["charts"][0]["chart"]["data"]["datasets"][0]
                ["data"] ==
                first["charts"][0]["chart"]["data"]["datasets"][0]
                ["data"])
        # the sync — one more session lands (the high era extends)
        b3 = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
        d = "2026-03-03"
        for sym, close, vol in (("PETR4", 12.0, 1000.0),
                                ("PETR3", 999.0, 1.0),
                                ("VALE3", 30.0, 500.0),
                                ("ZZKK3", 5.0, 10.0)):
            b3.execute(
                "INSERT INTO cotahist (refdate, symbol, corp_name,"
                " bdi_code, market_type, close, volume, trade_count,"
                " _ingested_at)"
                " VALUES (?, ?, 'X', 2, 10, ?, ?, 100, 'x')",
                (d, sym, close, vol))
        b3.commit()
        b3.close()
        os.utime(tmp_path / "b3" / "cotahist.db",
                 ns=(1_801_000_000_000_000_000,) * 2)
        third = TickersService().extra_section("preco:4")
        closes3 = third["charts"][0]["chart"]["data"]["datasets"][0][
            "data"]
        # the new pregão chains PETR4's +9,09% at weight 1/3:
        # 24,11 × (1 + 1/33) = 24,84
        assert closes3[-1] == _approx(24.84)
        # [1.0.0.67] the 28-day window SLIDES: the new pregão enters,
        # the seed's oldest session falls out — the count stays
        assert len(closes3) == len(first["charts"][0]["chart"][
            "data"]["datasets"][0]["data"])

    def test_the_52_week_lookback_reads_history_before_the_window(
            self, tmp_path):
        """The trailing LOW/HIGH at each point looks BACK over the
        full composite (the rollExt rule), never just the visible
        slice: a 12-week window whose visible span starts high still
        answers the LOW of the months BEFORE it (the 4-week window's
        visible slice excludes the low era entirely)."""
        # 90 sessions: the first 45 low-era, the rest high — the
        # visible 4-week slice (04-01..05-01) is ALL high-era while
        # each of its points' 30-day lookback still meets the low
        # era (03-02..03-17)
        _seed_preco(tmp_path, sessions=90, petr4_high_from=46)
        out = self._render("preco:4")
        ch = out["charts"][0]["chart"]
        closes = ch["data"]["datasets"][0]["data"]
        lows = ch["data"]["datasets"][1]["data"]
        # the visible window (30 days) is all high-era — but the
        # first visible point's 30-day lookback still meets the low
        # era → LOW 4 sem. answers 23,33, not 23,67
        # [1.0.0.68] the chained high era: base 23,33 chained by
        # PETR4's +10% at weight 1/3 = 24,11
        assert closes[0] == _approx(24.11)
        assert lows[0] == _approx(23.33)
        # the 12-week window (90 days) sees the whole seed
        out12 = self._render("preco:12")["charts"][0]["chart"]
        closes12 = out12["data"]["datasets"][0]["data"]
        assert closes12[0] == _approx(23.33)
        assert len(closes12) > len(closes)


# ══════════════════════════════════════════════════════════════════════
# 2. the .64 reviews' executed findings
# ══════════════════════════════════════════════════════════════════════

def test_ensure_schema_repairs_indexes_on_existing_tables(tmp_path):
    """[1.0.0.65] z.ai F2 — the derivatives table GAINS its RptDt
    index on the USER'S existing database: the old ensure_schema
    returned before the index block whenever the table already
    existed, so an "indexes" entry only ever landed on a fresh DB
    (the .64 date-batched options walk ORDER BY RptDt sorted a ~10M
    row table on every cold walk). The .65 repair leg runs CREATE
    INDEX IF NOT EXISTS on the existing-table path too — idempotent
    (a second run answers the same pass in microseconds) and
    fresh-create keeps its own behavior."""
    import sqlite3
    from data_sources.b3.api.catalog import B3_TABLES, ensure_schema
    # the legacy CSV's 17-column family (columns-verified live on
    # .12 — B3_TABLES itself reads the header at sync time)
    cols = ["RptDt", "TckrSymb", "ISIN", "Asst", "XprtnCd", "SgmtNm",
            "OpnIntrst", "VartnOpnIntrst", "DstrbtnId", "CvrdQty",
            "TtlBlckdPos", "UcvrdQty", "TtlPos", "BrrwrQty", "LndrQty",
            "CurQty", "FwdPric"]
    assert B3_TABLES["derivatives"]["table"] == "derivatives"
    p = tmp_path / "derivatives.db"
    c = sqlite3.connect(str(p))
    # the .64 shape — the table EXISTS, no RptDt index
    c.execute("CREATE TABLE derivatives (RptDt TEXT, TckrSymb TEXT,"
              " Asst TEXT, _ingested_at TEXT)")
    c.commit()
    ensure_schema(c, "derivatives", cols)
    idx = {r[1] for r in c.execute("PRAGMA index_list(derivatives)")}
    assert "idx_derivatives_RptDt" in idx
    # idempotent — a second sync's pass is a no-op
    ensure_schema(c, "derivatives", cols)
    idx2 = {r[1] for r in c.execute("PRAGMA index_list(derivatives)")}
    assert idx2 == idx
    c.close()
    # fresh-create keeps its own behavior (the full index set)
    p2 = tmp_path / "fresh.db"
    c2 = sqlite3.connect(str(p2))
    ensure_schema(c2, "derivatives", cols)
    idx3 = {r[1] for r in c2.execute("PRAGMA index_list(derivatives)")}
    assert {"idx_derivatives_TckrSymb", "idx_derivatives_RptDt"} <= idx3
    c2.close()


# ══════════════════════════════════════════════════════════════════════
# 3. the busca's accent fold (openai P2-3 · claude P2 · z.ai F3 — all
#    three reviews RAN the divergence: q='petró' over CrpnNm='PETRÓBRAS'
#    matched on PostgreSQL and missed on SQLite — UPPER is ASCII-only
#    there; ONE fold vocabulary on both engines now)
# ══════════════════════════════════════════════════════════════════════

_ACCENT_ROWS = [
    # the accented company name the reviews probed
    ("PETR4", "PETRÓBRAS", "SPOT", "SHARE",
     "OPÇÕES DE AÇÕES", "BRPETRACNOR0"),
    # the unaccented twin — the reverse direction (unaccented q over
    # accented data must reach BOTH, not just the one PG served)
    ("ITUB4", "ITAÚ UNIBANCO", "SPOT", "SHARE",
     "OPÇÕES DE AÇÕES", "BRITUBACNOR0"),
    # [1.0.0.67] the fold's own BOUNDARY (z.ai's F5 + mistral's
    # F-10 + openai's P3): Ÿ decomposes canonically (the .65 set
    # forgot it); ß cannot ride a 1:1 translate (Python's upper
    # EXPANDS it) and now rides verbatim on both engines
    ("YZZZ3", "ŸŸŸ CAPITAL", "SPOT", "SHARE",
     "SHARE", "BRYZZZACNOR0"),
    ("SZZZ4", "ßß HOLDING", "SPOT", "SHARE",
     "SHARE", "BRSZZZACNOR0"),
]


class TestTheBuscaAccentFold:
    """FOLD(col) LIKE fold(pattern) — case AND accents fold on both
    engines, both sides."""

    def _seed(self, tmp_path):
        import sqlite3
        b3 = tmp_path / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (TckrSymb TEXT,"
                  " CrpnNm TEXT, MktNm TEXT, SctyCtgyNm TEXT,"
                  " SgmtNm TEXT, ISIN TEXT)")
        c.executemany("INSERT INTO instruments VALUES (?,?,?,?,?,?)",
                      _ACCENT_ROWS)
        c.commit()
        c.close()

    def test_the_accented_query_matches_on_sqlite(self, tmp_path):
        """openai P2-3's own shape: 'petró' finds 'PETRÓBRAS' on
        SQLite too (the .64 UPPER pair only folded ASCII — SQLite
        missed what PostgreSQL matched, the exact cross-engine
        divergence the review ran)."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="petró")
        assert out["status"] == "ok"
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]

    def test_the_unaccented_query_finds_accented_data(self, tmp_path):
        """The reverse direction (claude's own ask: 'petróleo' finds
        'PETROLEO' — the column side folds too, so 'petro' now finds
        'PETRÓBRAS' and 'itau' finds 'ITAÚ UNIBANCO' on BOTH
        engines, where the .64 pair missed on both)."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="petro")
        assert [r["TckrSymb"] for r in out["rows"]] == ["PETR4"]
        out = TickersService().search(q="itau")
        assert [r["TckrSymb"] for r in out["rows"]] == ["ITUB4"]
        out = TickersService().search(q="itaú")
        assert [r["TckrSymb"] for r in out["rows"]] == ["ITUB4"]

    def test_the_accented_vocabulary_query_matches(self, tmp_path):
        """The vocabulary twin folds too — 'opcoes' finds the
        SctyCtgyNm 'OPÇÕES DE AÇÕES'."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="opcoes")
        assert {r["TckrSymb"] for r in out["rows"]} == {
            "PETR4", "ITUB4"}
        out = TickersService().search(q="OPÇÕES")
        assert {r["TckrSymb"] for r in out["rows"]} == {
            "PETR4", "ITUB4"}

    def test_the_accented_query_ranks_its_own_ticker_first(
            self, tmp_path):
        """The rank rides the same fold (an accented q's exact ticker
        ranks first — a bare UPPER would have ranked nothing)."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="petró")
        assert out["rows"][0]["TckrSymb"] == "PETR4"

    def test_the_boundary_y_diaeresis_folds_on_both_sides(
            self, tmp_path):
        """[1.0.0.67] Ÿ has a canonical decomposition (Y + U+0308)
        and belongs INSIDE the curated set: q='ÿ' (or plain 'y')
        finds 'ŸŸŸ CAPITAL' — the .65's set omission made SQLite
        fold it and PostgreSQL miss (z.ai's F5, RAN with an
        ASCII-leak-free probe on the real PG)."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="ÿ")
        assert [r["TckrSymb"] for r in out["rows"]] == ["YZZZ3"]
        out = TickersService().search(q="y")
        assert [r["TckrSymb"] for r in out["rows"]] == ["YZZZ3"]

    def test_the_boundary_sharp_s_stays_verbatim(self, tmp_path):
        """[1.0.0.67] ß rides VERBATIM on both engines: the Python
        fold uppers only when the upper does not expand (str.upper
        would grow 'ß'→'SS' while PostgreSQL's upper keeps it — the
        engines would answer different folds). q='ß' finds the row;
        'ss' honestly finds nothing."""
        self._seed(tmp_path)
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q="ß")
        assert [r["TckrSymb"] for r in out["rows"]] == ["SZZZ4"]
        out = TickersService().search(q="ss")
        assert out["rows"] == []


@pytest.mark.full
class TestTheBuscaAccentFoldOnPostgres:
    """The external leg of the same fold — over a real embedded
    PostgreSQL, the same seeds, the same queries: the two engines
    answer the SAME rows (the .64 divergence class, pinned shut)."""

    @pytest.fixture(scope="class")
    def rig(self, tmp_path_factory):
        import os
        import tempfile
        pgserver = pytest.importorskip("pgserver")
        pytest.importorskip("psycopg")
        root = Path(tmp_path_factory.mktemp("r65_root"))
        os.environ["WEBUI_DATA_ROOT"] = str(root)
        os.environ.pop("WEBUI_DB_SOURCE", None)
        (root / "b3").mkdir(parents=True)
        import sqlite3
        c = sqlite3.connect(str(root / "b3" / "instruments.db"))
        c.execute("CREATE TABLE instruments (TckrSymb TEXT,"
                  " CrpnNm TEXT, MktNm TEXT, SctyCtgyNm TEXT,"
                  " SgmtNm TEXT, ISIN TEXT)")
        c.executemany("INSERT INTO instruments VALUES (?,?,?,?,?,?)",
                      _ACCENT_ROWS)
        c.commit()
        c.close()
        server = pgserver.get_server(
            Path(tempfile.mkdtemp(prefix="r65_srv_")))
        url = server.get_uri()
        from database import migrate_pg
        assert migrate_pg.main([url]) == 0
        assert migrate_pg.main([url, "--verify"]) == 0
        os.environ["WEBUI_DB_SOURCE"] = "external"
        os.environ["WEBUI_DB_URL"] = url
        yield {"url": url, "root": root}
        os.environ.pop("WEBUI_DB_SOURCE", None)
        os.environ.pop("WEBUI_DB_URL", None)
        os.environ.pop("WEBUI_DATA_ROOT", None)
        from data_sources._base import pg as pgmod
        pgmod.close_external_pools()

    @pytest.fixture()
    def rig_env(self, rig, monkeypatch):
        monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
        monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
        monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
        return rig

    def _search(self, q):
        from webui.services.mercado.tickers import TickersService
        out = TickersService().search(q=q)
        assert out["status"] == "ok", out
        return [r["TckrSymb"] for r in out["rows"]]

    def test_the_same_queries_answer_the_same_rows(self, rig_env):
        """The cross-engine consistency pin: accented and unaccented
        queries over the accented seeds answer IDENTICALLY on the
        external PostgreSQL and the file-mode SQLite leg (the .64
        reviews measured 'petró' answering 1 row on PG and 0 on
        SQLite)."""
        assert self._search("petró") == ["PETR4"]
        assert self._search("petro") == ["PETR4"]
        assert self._search("itau") == ["ITUB4"]
        assert self._search("itaú") == ["ITUB4"]
        assert set(self._search("opcoes")) == {"PETR4", "ITUB4"}
        assert set(self._search("OPÇÕES")) == {"PETR4", "ITUB4"}

    def test_the_boundary_folds_identically_over_postgres(self, rig_env):
        """[1.0.0.67] The boundary's own cross-engine pin: Ÿ folds
        (the .66 set lacked it — q='ÿ' missed here while SQLite
        matched) and ß stays verbatim (q='ss' finds nothing on EITHER
        engine — no one-sided expansion)."""
        assert self._search("ÿ") == ["YZZZ3"]
        assert self._search("y") == ["YZZZ3"]
        assert self._search("ß") == ["SZZZ4"]
        assert self._search("ss") == []


# ══════════════════════════════════════════════════════════════════════
# 4. the Resumo's carry tails (openai P3-4 — the dark December with
#    realized legs but no later lit month; z.ai F4 — the closure
#    clause overclaimed on a dark year edge)
# ══════════════════════════════════════════════════════════════════════

def _run_resumo(svc, monkeypatch, prices, book):
    """The .64 round's own _run helper, verbatim: a seeded account,
    the book, a frozen Brasília clock and a patched price map."""
    import datetime as dt
    from tests.webui.conftest import _seed, _tx
    import webui.services.carteira.portfolio_yearly as pymod
    from webui.services.carteira.portfolio_yearly import \
        yearly_summary_report
    _, aid = _seed(svc)
    for tx in book:
        assert _tx(svc, aid, **tx)["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2026, 12, 31))
    monkeypatch.setattr(pymod._perf, "_price_map",
                        lambda tk, a, b: prices)
    return yearly_summary_report(f"account:{aid}")


class TestTheTrailingDarkCarry:
    """openai P3-4 (RAN by both openai and claude): a dark run at the
    END of the year — December with realized profit and no fresh
    close — left its carry pending: no later lit month existed to
    land it, carried_any never fired, and the reconciliation note
    said NOTHING. The trailing legs now name themselves."""

    def test_dark_december_names_its_pending_legs(self, svc,
                                                  monkeypatch):
        """Book DARKTAIL — buy Jan-10-2026, sell 50 Fev-1 (realized
        50) and NO CLOSE AT ALL: every month of the year is dark (50
        held at every edge, no series), the Fev realized leg carries
        forward looking for a lit month and NEVER lands — the loop
        ends with it pending (openai's dark December: "carried_any
        remains false … the carry disclosure is consequently not
        appended"). The .65 note NAMES the pending legs; the year's
        own row keeps its '—' honesty and Fev's Realizado column
        keeps its own leg."""
        book = [
            {"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 10.0, "date": "2026-01-10"},
            {"ticker": "PETR4", "type": "sell", "quantity": 50,
             "price": 11.0, "date": "2026-02-01"},
        ]
        prices = ([], [])
        rep = _run_resumo(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        # the year edge is dark (50 held, no series at all)
        assert ys["2026"]["lucro_br"] == "—", ys["2026"]
        months = {r["label"]: r
                  for r in rep["by_year"]["2026"]["rows"]}
        # Fev's own Realizado column keeps its leg
        assert months["Fev"]["realizado_raw"] == 50.0
        # and the note NAMES the pending legs (the .64 silence)
        assert any("Realizado sem mês aceso" in n
                   for n in rep["notes"]), rep["notes"]

    def test_a_lit_year_keeps_the_closure_promise(self, svc,
                                                  monkeypatch):
        """z.ai F4's own shape — the closure clause rides ONLY a lit
        year: a book whose year Total answers a real Lucro keeps
        'volta a fechar com a linha do ano' (naming its years), and
        the dark-tail note stays silent when nothing is pending."""
        book = [
            {"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 10.0, "date": "2025-01-10"},
            {"ticker": "PETR4", "type": "sell", "quantity": 50,
             "price": 11.0, "date": "2025-02-01"},
        ]
        prices = (["2025-04-01", "2025-12-30"], [12.0, 13.0])
        rep = _run_resumo(svc, monkeypatch, prices, book)
        carry_note = next((n for n in rep["notes"]
                           if "primeiro mês aceso" in n), "")
        assert carry_note, rep["notes"]
        assert "volta a fechar com a linha do ano" in carry_note
        assert "2025" in carry_note
        assert not any("Realizado sem mês aceso" in n
                       for n in rep["notes"]), rep["notes"]

    def test_the_dark_year_never_claims_closure(self, svc,
                                                monkeypatch):
        """z.ai F4 — a year whose OWN Total reads '—' (the DARKDEC
        book: a landed Abr carry beside a FRESH December run whose
        only closes PREDATE it — the run-start guard darkens the
        year-end edge) must not promise 'volta a fechar com a linha
        do ano': the closure clause names nothing to close against,
        and nothing is pending either (the December run has no
        realized legs — no dark-tail note, only the honest
        no-closure carry note)."""
        book = [
            {"ticker": "PETR4", "type": "buy", "quantity": 100,
             "price": 10.0, "date": "2026-01-10"},
            # flat before December (the Dec-20 buy opens a FRESH
            # run — its own start, z.ai's probe shape)
            {"ticker": "PETR4", "type": "sell", "quantity": 100,
             "price": 11.0, "date": "2026-02-01"},
            {"ticker": "PETR4", "type": "buy", "quantity": 50,
             "price": 12.0, "date": "2026-12-20"},
        ]
        prices = (["2026-04-01", "2026-10-30"], [12.0, 13.0])
        rep = _run_resumo(svc, monkeypatch, prices, book)
        ys = {r["label"]: r for r in rep["all"]["rows"]}
        assert ys["2026"]["lucro_br"] == "—", ys["2026"]
        carry_note = next((n for n in rep["notes"]
                           if "primeiro mês aceso" in n), "")
        assert carry_note and "volta a fechar" not in carry_note, (
            "a dark year edge must never promise the lit-month "
            "closure", carry_note)
        assert not any("Realizado sem mês aceso" in n for n in
                       rep["notes"]), (
            "nothing is pending — the December run has realized no "
            "legs", rep["notes"])


# ══════════════════════════════════════════════════════════════════════
# 5. the options walk's Asst-conflict quarantine (openai P3-5) + the
#    rank-tie raw-row compare crash the .64 latent carried
# ══════════════════════════════════════════════════════════════════════

_OPT_DDL = ("CREATE TABLE derivatives (TckrSymb TEXT, RptDt TEXT,"
            " Asst TEXT, SgmtNm TEXT, OpnIntrst TEXT, CurQty TEXT,"
            " FwdPric TEXT, TtlPos TEXT, CvrdQty TEXT,"
            " UcvrdQty TEXT)")


def _seed_opts(rows) -> None:
    import sqlite3
    from core.config import cfg
    b3 = Path(cfg.database_root) / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "derivatives.db"))
    c.execute("DROP TABLE IF EXISTS derivatives")
    c.execute(_OPT_DDL)
    c.executemany("INSERT INTO derivatives VALUES (?,?,?,?,?,?,?,?,?,?)",
                  rows)
    c.commit()
    c.close()


class TestTheOptionsAsstConflictQuarantine:
    """openai P3-5 — the dedup identity is (date, symbol) and the
    .64 final tie-break compared the raw row as strings: two
    duplicates with equal numeric rank but DISAGREEING Asst answered
    whichever underlying won a string comparison. The conflict now
    quarantines the identity and the note names it."""

    def test_an_equal_rank_asst_conflict_quarantines(self):
        """Two (date, symbol) rows with IDENTICAL numerics but
        different Asst (PETR vs VALE) — the series never rides
        either underlying's row and the note names the quarantine."""
        from webui.services.mercado import tickers as tmod
        TS = tmod.TickersService
        TS._walk_memos.clear()
        _seed_opts([
            # the conflicted duplicate pair — equal rank, divergent
            # underlying
            ("CONFA357", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "50", "25", "25"),
            ("CONFA357", "2026-12-29", "VALE", "EQUITY CALL",
             "100", "", "", "50", "25", "25"),
            # a healthy series that keeps riding (on both sessions —
            # the chart needs two pregões)
            ("PETR4D271", "2026-12-28", "PETR", "EQUITY CALL",
             "100", "", "", "60", "30", "30"),
            ("PETR4D271", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "70", "35", "35"),
        ])
        out = TS().extra_section(sub="options")
        assert out["status"] == "ok"
        # the healthy series rides; the conflicted one is QUARANTINED
        # (PETR owns 1 series — never 2, never VALE's)
        petr = next(r for r in out["rows"] if r["ticker"] == "PETR")
        assert petr["series"] == 1, out["rows"]
        assert all(r["ticker"] != "VALE" for r in out["rows"])
        # the chart counts ONE call series per pregão (the healthy
        # one — the conflicted series never rides either point)
        # [1.0.0.70] the chart's first dataset is the CONTRATOS calls
        # line now (the séries bars retired with the free-float
        # composite round) — the healthy series' 60/70 contracts ride,
        # the conflicted series' 50s never do
        assert out["chart"]["data"]["datasets"][0]["data"] == [60.0, 70.0]
        # and the note NAMES the quarantine
        assert "CONFA357" in out.get("src_note", ""), out.get("src_note")
        assert "quarentena" in out.get("src_note", "")

    def test_an_equal_rank_same_asst_tie_breaks_deterministically(self):
        """The .64 latent the quarantine surfaced: a rank tie with
        the SAME Asst used to store the RAW row, and the tie compare
        raised TypeError on SQLite before the string tie-break ever
        ran (Row does not compare with tuple). The string tuple now
        rides both sides — the greater row wins, both insertion
        orders answer the same winner."""
        from webui.services.mercado import tickers as tmod
        TS = tmod.TickersService
        # insertion order A: the greater (CvrdQty=30) first
        TS._walk_memos.clear()
        _seed_opts([
            ("PETR4D271", "2026-12-28", "PETR", "EQUITY CALL",
             "100", "", "", "60", "30", "30"),
            ("TIEA357", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "50", "30", "20"),
            ("TIEA357", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "50", "25", "25"),
        ])
        a = TS().extra_section(sub="options")
        assert a["status"] == "ok" and a["rows"], a
        # insertion order B: the same two rows, reversed
        TS._walk_memos.clear()
        _seed_opts([
            ("PETR4D271", "2026-12-28", "PETR", "EQUITY CALL",
             "100", "", "", "60", "30", "30"),
            ("TIEA357", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "50", "25", "25"),
            ("TIEA357", "2026-12-29", "PETR", "EQUITY CALL",
             "100", "", "", "50", "30", "20"),
        ])
        b = TS().extra_section(sub="options")
        assert b["status"] == "ok" and b["rows"], b
        # both orders: one series, no quarantine, the same winner
        assert a["rows"] == b["rows"]
        assert a["rows"][0]["series"] == 1
        assert "quarentena" not in a.get("src_note", "")
        # the equal-RANK split differs only in the covered leg — the
        # full-rank winner reads the (30, 20) row deterministically
        assert a["rows"][0]["call_br"] == "50"
        assert b["rows"][0]["call_br"] == "50"

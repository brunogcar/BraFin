"""tests/webui/test_market_reads_63.py — [1.0.0.63] the shared-db
recovery round's own pins.

Three reviews (claude · deepseek · openai · z.ai) hit the same wall
from four sides, and the user's own log carried the headline:

  ``[webui] _trades_latest failed: unhashable type: 'slice'``

The .61 comma-CAST crash had MASKED a second, deeper one: the
external-mode row read (``dict(zip(reads, r[2:]))``) sliced a PGRow,
and PGRow — the sqlite3.Row twin that already answers int/str/iter
— never learned slices. .62 fixed the SQL and the slice surfaced.
On the user's shared-db PostgreSQL every Extra tab's "com negócio"
badge and Último/Osc./Vol. columns were dead while the SQLite tier
stayed green (no external-mode test ever touched the trades read).

This module pins, in BOTH tiers where the rig allows:
  · the PGRow slice leg (the P1 — sqlite3.Row-shaped answers);
  · the full-stack external-mode ``_trades_latest`` (the trades.db
    comma values of the user's own log, over a REAL embedded
    PostgreSQL: the badge lights up again);
  · the malformed-shape guard (claude P2 · deepseek P2-2 · openai
    P2: "-", "n/d", "abc,1", "11,25,00" answer NULL on BOTH engines
    — SQLite stopped INVENTING numbers, PostgreSQL stopped raising);
  · the NULLS LAST tie (deepseek P2-1: a blank volume loses to a
    valued one on both engines — PG's bare DESC default is NULLS
    FIRST, the blank would WIN there);
  · the guarded-cast ranking order (the valued row wins the
    (ticker, date) tie-break over the malformed one).

Run:  python -m pytest tests/webui/test_market_reads_63.py -q
      python -m pytest tests/webui/test_market_reads_63.py -q -m full
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

_TRADES_DDL = (
    "CREATE TABLE trades (TckrSymb TEXT, RptDt TEXT, LastPric TEXT,"
    " OscnPctg TEXT, NtlFinVol TEXT, TradQty TEXT, FinInstrmQty TEXT)"
)

# the user's own shared-db log values, plus the malformed zoo
_ROWS = [
    # the winner row — the log's own "11,25" shape
    ("PETR4", "2026-12-30", "38,10", "1,25", "1.234,56", "250", "251"),
    # an older session (MAX(RptDt) keeps the row above)
    ("PETR4", "2026-12-29", "37,00", "0,50", "900,00", "100", "101"),
    # same ticker+date, BLANK volume — must lose (NULLS LAST)
    ("VALE3", "2026-12-30", "60,00", "0,10", "", "10", "11"),
    ("VALE3", "2026-12-30", "61,00", "0,20", "2.981,44", "20", "21"),
    # the malformed zoo — no raise on PG, no invented number anywhere
    ("SAPR4", "2026-12-30", "-", "n/d", "abc,1", "11,25,00", ""),
    ("ITSA4", "2026-12-30", "9,55", "0,33", "1.234", "77", "78"),
]


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The suite's own isolation pattern (test_market_reads_62.py's
    _isolated_root): cfg.database_root → tmp_path, the env knob
    cleared — the .59 hermeticity fence stands."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)


def _mk_trades_db() -> None:
    from core.config import cfg
    b3 = Path(cfg.database_root) / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "trades.db"))
    c.execute(_TRADES_DDL)
    c.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?)", _ROWS)
    c.commit()
    c.close()


# ══════════════════════════════════════════════════════════════════════
# 1. THE PGROW SLICE — the P1 itself
# ══════════════════════════════════════════════════════════════════════

class TestThePGRowSliceLeg:
    """``r[2:]`` on a PGRow used to raise
    ``TypeError: unhashable type: 'slice'`` — the dict-keyed row
    answered int/str/iter but never slices; the sqlite3.Row twin
    contract now covers the fourth leg."""

    def test_slice_answers_sqlite_row_shape(self):
        from data_sources._base.pg import PGRow
        r = PGRow(["a", "B", "c"], [1, 2, 3])
        assert r[1:] == (2, 3)
        assert r[:] == (1, 2, 3)
        assert r[-1:] == (3,)
        assert r[0:2:2] == (1,)            # the step leg rides too
        assert r[0] == 1 and r["b"] == 2   # the int/str legs stand
        assert list(r) == [1, 2, 3]         # the iter leg stands


# ══════════════════════════════════════════════════════════════════════
# 2. THE MALFORMED-SHAPE GUARD + NULLS LAST (file mode — SQLite)
# ══════════════════════════════════════════════════════════════════════

class TestTheGuardedOrderKey:
    """_num_ord v2: the .62 expression let SQLite INVENT numbers
    ("11,25,00"→11.25 prefix-parse, "abc,1"→0.0 — a garbage row
    could win a ranking) and made PostgreSQL RAISE (one dirty cell
    killed the whole chunk). The guard answers NULL on both."""

    def _q(self, shapes):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.executemany("INSERT INTO t VALUES (?)",
                         [(s,) for s in shapes])
        from webui.services.extra.extra import _num_ord
        return conn.execute(
            f"SELECT v, {_num_ord('v', 't')} FROM t").fetchall()

    def test_malformed_shapes_answer_null_sqlite(self):
        shapes = ["11,25,00", "abc,1", "12,abc", "-", "n/d", "",
                  ".", "1.2.3", "--", "12.5%"]
        rows = self._q(shapes)
        assert all(n is None for _, n in rows), rows

    def test_wellformed_shapes_still_parse_sqlite(self):
        good = {"11,25": 11.25, "1.234,56": 1234.56, "1234": 1234.0,
                "1.234": 1.234, "0,5": 0.5,
                "2.981.442,75": 2981442.75}
        rows = self._q(list(good))
        assert {v: n for v, n in rows} == good

    def test_blank_volume_loses_to_valued_sqlite(self):
        """deepseek P2-1: DESC NULLS LAST — the malformed/blank rows
        land at the same end on both engines."""
        from webui.services.extra.extra import _num_ord
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.executemany("INSERT INTO t VALUES (?)",
                         [("",), ("2.981,44",), ("-",)])
        rows = conn.execute(
            f"SELECT v FROM t"
            f" ORDER BY {_num_ord('v', 't')} DESC NULLS LAST").fetchall()
        assert [r[0] for r in rows] == ["2.981,44", "", "-"]


# ══════════════════════════════════════════════════════════════════════
# 3. THE FULL-STACK FILE-MODE READ (the comma fixture end to end)
# ══════════════════════════════════════════════════════════════════════

class TestTradesLatestFileMode:
    def test_comma_values_parse_and_malformed_read_none(self):
        from webui.services.extra.extra import _trades_latest
        _mk_trades_db()
        out = _trades_latest(["PETR4", "VALE3", "SAPR4", "ITSA4"])
        assert out["PETR4"]["last"] == 38.10
        assert out["PETR4"]["osc"] == 1.25
        assert out["PETR4"]["vol"] == 1234.56
        assert out["PETR4"]["qty"] == 250.0
        assert out["PETR4"]["_d"] == "2026-12-30"
        # the blank-volume tie-break: the valued row wins
        assert out["VALE3"]["last"] == 61.00
        assert out["VALE3"]["vol"] == 2981.44
        # the malformed row reads nothing, never a crash
        assert out["SAPR4"]["last"] is None
        assert out["SAPR4"]["vol"] is None
        assert out["ITSA4"]["last"] == 9.55


# ══════════════════════════════════════════════════════════════════════
# 4. EXTERNAL MODE — the real embedded PostgreSQL tier (the user's
#    own machine shape; -m full)
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.full
class TestTradesLatestExternalPostgres:
    """THE anchor set: the full-chain external-mode trades read over
    a real PostgreSQL — the user's dead Extra-tab badge, the crash
    the .61 comma-CAST had masked (and .62's guard now finishes)."""

    @pytest.fixture(scope="class")
    def rig(self, request, tmp_path_factory):
        pgserver = pytest.importorskip(
            "pgserver", reason="pg tier absent")
        pytest.importorskip("psycopg", reason="pg tier absent")
        import os
        import tempfile
        root = Path(tmp_path_factory.mktemp("r63_root"))
        os.environ["WEBUI_DATA_ROOT"] = str(root)
        os.environ.pop("WEBUI_DB_SOURCE", None)
        (root / "b3").mkdir(parents=True)
        c = sqlite3.connect(str(root / "b3" / "trades.db"))
        c.execute(_TRADES_DDL)
        c.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?)",
                      _ROWS)
        c.commit()
        c.close()

        server = pgserver.get_server(
            Path(tempfile.mkdtemp(prefix="r63_srv_")))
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

    def test_the_slice_anchor(self, rig_env):
        """The user's dead badge, end to end: the external-mode
        trades read over real PostgreSQL — comma values parse,
        malformed shapes ride NULL, and the row read survives its
        own slice."""
        from webui.services.extra.extra import _trades_latest
        out = _trades_latest(["PETR4", "VALE3", "SAPR4", "ITSA4"])
        assert out["PETR4"]["last"] == 38.10
        assert out["PETR4"]["osc"] == 1.25
        assert out["PETR4"]["vol"] == 1234.56
        assert out["PETR4"]["qty"] == 250.0
        assert out["PETR4"]["_d"] == "2026-12-30"
        assert out["VALE3"]["last"] == 61.00
        assert out["VALE3"]["vol"] == 2981.44
        # the malformed shapes ride NULL end-to-end on PostgreSQL —
        # the .62 expression RAISED here ("invalid input syntax")
        assert out["SAPR4"]["last"] is None
        assert out["SAPR4"]["vol"] is None
        assert out["ITSA4"]["last"] == 9.55

    def test_num_ord_malformed_shapes_answer_null_postgres(
            self, rig_env):
        """The PostgreSQL half of the guard pin: every malformed
        shape answers NULL without raising (the expression itself,
        on the real engine, through the external connection)."""
        from webui.services.extra.extra import _num_ord
        from data_sources.b3.api.catalog import connect as _tr_connect
        conn = _tr_connect("trades", read_only=True)
        try:
            shapes = ["11,25,00", "abc,1", "12,abc", "-", "n/d",
                      ".", "1.2.3", "--", "12.5%"]
            for s in shapes:
                row = conn.execute(
                    f"SELECT {_num_ord('v', 't')}"
                    " FROM (SELECT ? AS v) t", (s,)).fetchone()
                assert row[0] is None, (s, row[0])
            for s, want in (("11,25", 11.25), ("1.234,56", 1234.56),
                            ("2.981.442,75", 2981442.75),
                            ("1234", 1234.0)):
                row = conn.execute(
                    f"SELECT {_num_ord('v', 't')}"
                    " FROM (SELECT ? AS v) t", (s,)).fetchone()
                assert row[0] == pytest.approx(want), (s, row[0])
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def test_num_ord_blank_loses_to_valued_postgres(self, rig_env):
        """deepseek P2-1, the PostgreSQL half: PG's own DESC default
        is NULLS FIRST (the blank volume row would WIN the
        (ticker, date) tie-break); the explicit NULLS LAST makes both
        engines agree — the valued row wins on PostgreSQL too."""
        from webui.services.extra.extra import _num_ord
        from data_sources.b3.api.catalog import connect as _tr_connect
        conn = _tr_connect("trades", read_only=True)
        try:
            rows = conn.execute(
                "SELECT t.NtlFinVol FROM trades t"
                " WHERE t.TckrSymb = 'VALE3'"
                f" ORDER BY {_num_ord('NtlFinVol', 't')}"
                " DESC NULLS LAST").fetchall()
            assert rows[0][0] == "2.981,44" and rows[1][0] == ""
        finally:
            try:
                conn.close()
            except Exception:
                pass


# ══════════════════════════════════════════════════════════════════════
# 5. THE NAV↔TEMPLATE CONSISTENCY PIN — the ITAG class
# ══════════════════════════════════════════════════════════════════════

class TestEveryNavSubHasItsPane:
    """The .62 ITAG gap's own class: the round wired nav + service +
    adapter but never the TEMPLATE's hardcoded subtab row — the pill
    never showed and the deep link booted an empty family panel
    (``tab-indices-itag`` did not exist, so the generic loader's
    ``getElementById`` answered null and returned silently). Every
    MERCADO_FAMILIES sub must own its pane div from now on."""

    def test_every_sub_has_a_pane_and_a_pill(self):
        from webui.nav import MERCADO_FAMILIES
        import re
        tpl = (Path(__file__).resolve().parents[2] / "webui"
               / "templates" / "pages" / "mercado.html").read_text(
                   encoding="utf-8")
        # [1.0.0.64] openai P3 — THE FIRST-SUB EXCEPTION IS EARNED
        # PER FAMILY, never assumed: the audit found EVERY family's
        # first sub owns a pill (curvas' prefixada rides the bare
        # family URL — the .63 skip let someone DELETE it silently;
        # focus' overview rides the mercado ROOT — the default
        # family). The pill is pinned inside its own family panel.
        # [1.0.0.70] THE TWO MOVED FAMILIES ride mercado.html only
        # under the Tendências host now (mercado_host == 'tendencias'
        # — the plain mercado page neither renders their panels nor
        # their pills; the acoes/proventos URLs 302 to /webui/
        # tendencias/*). The audit walks the SIX families that
        # stayed.
        moved = {"acoes", "dividendos"}
        blocks: dict[str, str] = {}
        for fam in MERCADO_FAMILIES:
            if fam["id"] in moved:
                continue
            m = re.search(
                rf'id="family-{re.escape(fam["id"])}".*?'
                rf'(?=\nid="family-|\Z)', tpl, re.S)
            assert m, f"family {fam['id']} has no panel block"
            blocks[fam["id"]] = m.group(0)
        for fi, fam in enumerate(MERCADO_FAMILIES):
            if fam["id"] in moved:
                continue
            blk = blocks[fam["id"]]
            for i, sub in enumerate(fam["subs"]):
                pane = f'tab-{fam["id"]}-{sub["id"]}'
                assert f'id="{pane}"' in tpl, (
                    f"nav sub {fam['id']}:{sub['id']} has no pane div "
                    f"({pane}) — the .62 ITAG class (nav wired, "
                    f"template not)")
                # the pill anchor — pinned INSIDE the family's own
                # panel (data-nav-sub ids repeat across families;
                # the block scopes the assertion to this family)
                assert f'data-nav-sub="{sub["id"]}"' in blk, (
                    f"nav sub {fam['id']}:{sub['id']} has no pill "
                    f"anchor in its family panel — the tab never "
                    f"displays")
                if i == 0:
                    # the first sub's pill opens the family landing:
                    # the mercado ROOT for focus (the default family),
                    # the BARE family URL for most, or the canonical
                    # sub href (dividendos' B3) — one of the three
                    # known shapes must ride the family's own panel
                    bare = f'/webui/mercado/{fam["slug"]}'
                    canonical = f'{bare}/{sub["slug"]}'
                    shapes = [f'href="{bare}"', f'href="{canonical}"']
                    if fi == 0:
                        shapes.append('href="/webui/mercado"')
                    assert any(s in blk for s in shapes), (
                        f"family {fam['id']}'s first sub pill has no "
                        f"landing href ({' · '.join(shapes)})")
                    continue
                href = (f'/webui/mercado/{fam["slug"]}'
                        f'/{sub["slug"]}')
                assert f'href="{href}"' in blk, (
                    f"nav sub {fam['id']}:{sub['id']} has no pill "
                    f"({href}) — the tab never displays")


# ══════════════════════════════════════════════════════════════════════
# 6. THE .63 MARKET CHARTS — the four panes' own pins
# ══════════════════════════════════════════════════════════════════════

def _mk_bare(db_name: str, ddl: str, rows: list[tuple]) -> None:
    from core.config import cfg
    b3 = Path(cfg.database_root) / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / db_name))
    # idempotent re-seed: a DROP first (a same-test re-seed owns the
    # file — the walk-memo bust tests need the fresh table)
    c.execute("DROP TABLE IF EXISTS "
              + ddl.split('(')[0].split()[-1])
    c.execute(ddl)
    if rows:
        c.executemany(
            f"INSERT INTO {ddl.split('(')[0].split()[-1]} VALUES ("
            f"{','.join('?' * len(rows[0]))})", rows)
    c.commit()
    c.close()


_DERIV_DDL = (
    "CREATE TABLE derivatives (TckrSymb TEXT, RptDt TEXT, Asst TEXT,"
    " SgmtNm TEXT, OpnIntrst TEXT, CurQty TEXT, FwdPric TEXT,"
    " TtlPos TEXT, CvrdQty TEXT, UcvrdQty TEXT)"
)


class TestTheOptionsMarketCharts:
    """The Razão Call/Put twin (the user's ask) + the full-rank
    tie-break (openai P2/z.ai P3) + the stamp-keyed walk memo."""

    def _seed(self, swap_tie_rows: bool = False) -> None:
        # (TckrSymb, RptDt, Asst, SgmtNm, OpnIntrst, CurQty, FwdPric,
        #  TtlPos, CvrdQty, UcvrdQty) — the DDL's own order
        rows = [
            # 12-29: PETRA357 twice (the winner by TtlPos), a put
            ("PETRA357", "2026-12-29", "PETR", "EQUITY CALL",
             "", "", "", "2000", "1000", "1000"),
            ("PETRA357", "2026-12-29", "PETR", "EQUITY CALL",
             "", "", "", "1000", "600", "400"),
            ("PETRBK37", "2026-12-29", "PETR", "EQUITY PUT",
             "", "", "", "500", "250", "250"),
            # 12-30: two calls, one put
            ("PETRA357", "2026-12-30", "PETR", "EQUITY CALL",
             "", "", "", "1200", "700", "300"),
            ("VALEA357", "2026-12-30", "VALE", "EQUITY CALL",
             "", "", "", "800", "500", "300"),
            ("VALEBQ37", "2026-12-30", "VALE", "EQUITY PUT",
             "", "", "", "300", "150", "150"),
            # THE TIE: same TtlPos, same covered+uncovered SUM, a
            # DIFFERENT split (cov_sh 60% vs 70% — the .62 rank tied)
            ("PETRA358", "2026-12-30", "PETR", "EQUITY CALL",
             "", "", "", "400", "600", "400"),
            ("PETRA358", "2026-12-30", "PETR", "EQUITY CALL",
             "", "", "", "400", "700", "300"),
        ]
        if swap_tie_rows:
            rows = rows[:-2] + [rows[-1], rows[-2]]
        _mk_bare("derivatives.db", _DERIV_DDL, rows)

    def test_the_razao_call_put_twin(self):
        from webui.services.mercado.tickers import TickersService
        self._seed()
        svc = TickersService()
        out = svc.extra_section(sub="options")
        assert out["status"] == "ok"
        # the .62 evolution chart stands (chart + charts[0])
        ch = out["chart"]
        assert ch["data"]["labels"] == ["2026-12-29", "2026-12-30"]
        by_label = {d["label"]: d["data"]
                    for d in ch["data"]["datasets"]}
        # 12-30: PETRA357 + VALEA357 + the tie winner PETRA358.
        # [1.0.0.70] the SÉRIES bars retired with the free-float
        # composite round; the CONTRATOS lines keep the verdict
        assert by_label["Contratos calls"] == [2000.0, 2400.0]
        assert by_label["Contratos puts"] == [500.0, 300.0]
        assert "Séries calls" not in by_label, by_label.keys()
        # THE TWIN — the razão chart: 12-29 calls/puts = 1/1 → 1.0
        # (yellow); 12-30 = 2/1 → 2.0 (green); the diff line = C−P
        charts = out["charts"]
        assert charts[0]["chart"] == ch
        rb = charts[1]["chart"]
        assert rb["data"]["labels"] == ["2026-12-29", "2026-12-30"]
        r_ds = {d["label"]: d for d in rb["data"]["datasets"]}
        assert r_ds["Razão (C/P)"]["data"] == [1.0, 3.0]
        from webui.services.opcoes.options import (
            _COLOR_RATIO_G, _COLOR_RATIO_Y)
        assert r_ds["Razão (C/P)"]["backgroundColor"] == [
            _COLOR_RATIO_Y, _COLOR_RATIO_G]
        assert r_ds["Diff contratos (C−P)"]["data"] == [
            1500.0, 2100.0]

    def test_the_full_rank_tie_is_order_independent(self):
        """openai P2/z.ai P3: the .62 rank (TtlPos, covered+uncovered)
        TIED on a different split and the scan order owned the winner
        (the coverage share flipped with it). The .63 rank carries the
        split, and the raw row's own string tuple is the final compare
        — reversed insertion answers the same winner."""
        from webui.services.mercado.tickers import TickersService
        self._seed()
        out_a = TickersService().extra_section(sub="options")
        petr_a = [r for r in out_a["rows"] if r["ticker"] == "PETR"][0]
        # the deterministic full-tie winner: the greater covered
        # (700) wins — the .62 rank would have taken whichever the
        # scan returned first (60 or 70, the flip openai proved)
        assert petr_a["cov_br"] == "70,0%"
        # re-seed with the tie rows REVERSED (a fresh file busts the
        # walk memo — the scan order is the only variable left)
        from webui.services.mercado.tickers import TickersService as TS
        TS._walk_memos.clear()
        self._seed(swap_tie_rows=True)
        out_b = TS().extra_section(sub="options")
        petr_b = [r for r in out_b["rows"] if r["ticker"] == "PETR"][0]
        assert petr_b["cov_br"] == petr_a["cov_br"]
        assert petr_b["call_oi"] == petr_a["call_oi"]
        assert petr_b["put_oi"] == petr_a["put_oi"]

    def test_the_walk_memo_answers_the_same_under_one_stamp(self):
        from webui.services.mercado import tickers as tmod
        self._seed()
        svc = tmod.TickersService()
        a = svc.extra_section(sub="options")
        assert tmod.TickersService._walk_memos, "the memo stored"
        b = svc.extra_section(sub="options")
        assert a["rows"] == b["rows"]
        assert a["chart"] == b["chart"]
        assert a.get("charts") == b.get("charts")
        # a derivatives-only change busts the memo (the new stamp)
        tmod.TickersService._walk_memos.clear()
        c = svc.extra_section(sub="options")
        assert c["rows"] == b["rows"]


class TestTheTermoMarketCharts:
    """Contratos as bars (the user's ask) + the Ações × Cotação × PM
    market twin + the walk memo."""

    def _seed(self) -> None:
        _mk_bare("derivatives.db", _DERIV_DDL, [
            ("AXIA3T", "2026-11-26", "AXIA", "EQUITY FORWARD",
             "10", "10000", "260000,00", "", "", ""),
            ("AXIA3T", "2026-11-27", "AXIA", "EQUITY FORWARD",
             "12", "12500", "312500,00", "", "", ""),
            ("AXIA3T", "2026-11-28", "AXIA", "EQUITY FORWARD",
             "15", "14000", "385000,00", "", "", ""),
        ])
        _mk_bare(
            "cotahist.db",
            "CREATE TABLE cotahist (symbol TEXT, refdate TEXT,"
            " close REAL, volume REAL, market_type INTEGER,"
            " spec_code TEXT)", [
                ("AXIA3", "2026-11-26", 26.0, 100, 10, ""),
                ("AXIA3", "2026-11-27", 25.0, 100, 10, ""),
                ("AXIA3", "2026-11-28", 27.5, 100, 10, ""),
            ])

    def test_contratos_bars_and_the_acoes_cotacao_pm_twin(self):
        from webui.services.mercado.tickers import TickersService
        self._seed()
        out = TickersService().extra_section(sub="termo")
        assert out["status"] == "ok"
        ch = out["chart"]
        assert ch["type"] == "bar"
        dm = {d["label"]: d for d in ch["data"]["datasets"]}
        # CONTRATOS AS BARS (the user's ask) — the .62 area is gone
        assert dm["Contratos (Σ qtd)"]["type"] == "bar"
        assert dm["Contratos (Σ qtd)"]["data"] == [10.0, 12.0, 15.0]
        # [1.0.0.64→1.0.0.70] THE VALOR LINE RETIRED for the FREE-
        # FLOAT COMPOSITE ("instead of Σ" — this rig carries no CVM
        # FRE/bridge leg, so the composite cannot ride; the twin with
        # the weights lives in the .70 pins)
        assert "Valor (R$)" not in dm, dm.keys()
        # THE AÇÕES × COTAÇÃO × PM MARKET TWIN
        charts = out["charts"]
        # [1.0.0.64] THE ORDER SWAP (the user's ask: "side by side
        # in this order") — Ações × Cotação × PM is the FIRST card
        # now, the Evolução twin second
        assert charts[1]["chart"] == ch
        m = charts[0]["chart"]
        assert "Ações" in charts[0]["title"]
        assert m["data"]["labels"] == [
            "2026-11-26", "2026-11-27", "2026-11-28"]
        tm = {d["label"]: d for d in m["data"]["datasets"]}
        # Ações = Σ CurQty, as the company chart A's gray bars
        assert tm["Ações (qtd)"]["type"] == "bar"
        assert tm["Ações (qtd)"]["data"] == [
            10000.0, 12500.0, 14000.0]
        # PM = Σ valor ÷ Σ ações (the market's value-weighted price)
        assert tm["PM (R$)"]["data"] == [26.0, 25.0, 27.5]
        # Cotação = the qty-weighted cotahist close (one class here)
        assert tm["Cotação (R$)"]["data"] == [26.0, 25.0, 27.5]


class TestTheAfterHoursMarketChartAndQtdParity:
    """The market read rides the company page's shape machinery —
    the BDI db (FinInstrmQty, no OHLC family) answers its Qtd and
    the honest '—' prices, never a "no such column" empty pane; and
    the market evolution chart (the company shape, market-wide)."""

    def _seed(self, shape: str) -> None:
        if shape == "bdi":
            _mk_bare(
                "after_hours.db",
                "CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
                " TradAvrgPric TEXT, FinInstrmQty TEXT, NtlFinVol"
                " TEXT)", [
                    ("PETR4", "2026-12-29", "38,10", "1000",
                     "38000,00"),
                    ("VALE3", "2026-12-29", "60,00", "500", "30000,00"),
                    ("PETR4", "2026-12-30", "39,00", "1200", "46800,00"),
                    ("VALE3", "2026-12-30", "61,00", "600", "36600,00"),
                ])
        else:   # the mixed table: legacy cols + BDI rows
            _mk_bare(
                "after_hours.db",
                "CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
                " LastPric TEXT, OscnPctg TEXT, MinPric TEXT,"
                " MaxPric TEXT, TradAvrgPric TEXT, TradQty TEXT,"
                " NtlFinVol TEXT, FinInstrmQty TEXT)", [
                    ("PETR4", "2026-12-29", None, None, None, None,
                     "38,10", None, "38000,00", "1000"),
                    ("VALE3", "2026-12-29", None, None, None, None,
                     "60,00", None, "30000,00", "500"),
                    ("PETR4", "2026-12-30", None, None, None, None,
                     "39,00", None, "46800,00", "1200"),
                    ("VALE3", "2026-12-30", None, None, None, None,
                     "61,00", None, "36600,00", "600"),
                ])

    def test_the_bdi_shape_answers_qtd_and_the_chart(self):
        from webui.services.mercado.tickers import TickersService
        self._seed("bdi")
        out = TickersService().extra_section(sub="after_hours")
        assert out["status"] == "ok"
        # THE QTD PARITY — the BDI shape's FinInstrmQty answers the
        # Qtd column exactly like the company page (COALESCE).
        # [1.0.0.70] THE HONEST OHLC FILL (the user's report: "not
        # displaying data in columns ultimo - osc - min - max"): the
        # BDI tape's ÚLTIMO reads the session's PM, MÍN/MÁX stay the
        # honest '—' (the tape carries no family for them); OSC needs
        # the à-vista close — this rig carries no cotahist leg, so
        # it reads '—'
        petr = [r for r in out["rows"] if r["ticker"] == "PETR4"][0]
        assert petr["qty"] == 1200.0
        assert petr["last_br"] == "39,00" and petr["min_br"] == "—"
        assert petr["max_br"] == "—" and petr["osc_br"] == "—"
        assert petr["avg_br"] == "39,00"
        # THE MARKET EVOLUTION CHART — the company shape, market-wide
        # ([1.0.0.70] the price read is the FREE-FLOAT COMPOSITE now
        # — this rig carries no CVM FRE/bridge leg, so the composite
        # cannot ride and the chart answers the QTD bars alone)
        ch = out["chart"]
        cm = {d["label"]: d for d in ch["data"]["datasets"]}
        assert ch["type"] == "bar"
        assert cm["Qtd (negócios) Σ"]["type"] == "bar"
        assert cm["Qtd (negócios) Σ"]["data"] == [1500.0, 1800.0]
        assert "Preço médio (pond.) R$" not in cm, cm.keys()

    def test_the_mixed_shape_coalesces_qtd(self):
        from webui.services.mercado.tickers import TickersService
        self._seed("mixed")
        out = TickersService().extra_section(sub="after_hours")
        petr = [r for r in out["rows"] if r["ticker"] == "PETR4"][0]
        assert petr["qty"] == 1200.0
        # [1.0.0.70] the mixed shape's legacy LastPric family wins;
        # a BDI-only row's last reads its PM
        assert petr["last_br"] == "39,00"


class TestTheBadgeMovesOnADerivativesOnlyChange:
    """openai's P2 regression: warm the counts memo, change ONLY the
    derivatives chapter — the futures badge must move with it (the
    signature now watches the chapter's own stamp)."""

    def test_the_badge_follows_the_chapter(self):
        import os
        import tempfile
        from webui.services.mercado import tickers as tmod
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "b3").mkdir(parents=True)
            # the derivatives chapter is a TABLE INSIDE instruments.db
            # (the catalog's own db_file mapping — never its own file)
            c = sqlite3.connect(str(root / "b3" / "instruments.db"))
            c.execute("CREATE TABLE instruments (TckrSymb TEXT,"
                      " CrpnNm TEXT, SctyCtgyNm TEXT, SgmtNm TEXT,"
                      " MktNm TEXT)")
            c.execute("INSERT INTO instruments VALUES"
                      " ('PETR4','PETROBRAS','SHARE',"
                      " 'CASH','SPOT')")
            c.execute("CREATE TABLE instruments_derivatives ("
                      "TckrSymb TEXT, SctyCtgyNm TEXT, SgmtNm TEXT,"
                      " MktNm TEXT)")
            c.execute("INSERT INTO instruments_derivatives VALUES"
                      " ('PETRPF27','STOCK FUTURE','FINANCIAL','SPOT')")
            c.commit()
            c.close()
            os.environ["WEBUI_DATA_ROOT"] = str(root)
            try:
                svc = tmod.TickersService()
                a = svc.extra_section(sub="stock_futures")
                assert a["counts"]["stock_futures"] == 1
                assert tmod.TickersService._maps_memo, "memo warmed"
                # a DERIVATIVES-ONLY write (the instruments file is
                # untouched) — the badge must move on the next read
                d = sqlite3.connect(str(root / "b3"
                                        / "instruments.db"))
                d.execute("INSERT INTO instruments_derivatives "
                          "VALUES ('VALEPF27','STOCK FUTURE',"
                          "'FINANCIAL','SPOT')")
                d.commit()
                d.close()
                b = svc.extra_section(sub="stock_futures")
                assert b["counts"]["stock_futures"] == 2, (
                    "the futures badge stayed stale after a "
                    "derivatives-only sync — openai's P2")
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)
                tmod.TickersService._maps_memo.clear()
                tmod.TickersService._walk_memos.clear()


# ══════════════════════════════════════════════════════════════════════
# 7. THE BUSCA RELEVANCE RANK + THE CAP DISCLOSURE
# ══════════════════════════════════════════════════════════════════════

class TestTheBuscaRelevanceRank:
    """deepseek P3-4/openai P3: the .62 vocabulary widening answered
    every match with the same weight — the first 200 alphabetical rows
    won "EQUITY" while the user's own ticker rode under the cap. The
    rank orders exact ticker → prefix → name/ISIN → vocabulary, and the
    capped answer discloses the true total (z.ai's surface note)."""

    def _seed(self) -> None:
        _mk_bare(
            "instruments.db",
            "CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
            " MktNm TEXT, SctyCtgyNm TEXT, SgmtNm TEXT, ISIN TEXT)",
            [("AAPL34", "APPLE DR", "MERCADO EXTERNO", "BDR",
              "CASH", "BRAAPLBDR001"),
             ("ZVAA34", "ZEBRA BDR", "MERCADO EXTERNO", "BDR",
              "CASH", "BRZEBABDR001"),
             ("PETR4", "PETROBRAS", "SPOT", "SHARE",
              "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRPETRACNOR0"),
             ("VALE3", "VALE", "SPOT", "SHARE",
              "EQUITY-DERIVATE - OPTION ON EQUITIES", "BRVALEACNOR0")])

    def test_the_exact_ticker_outranks_the_vocabulary(self):
        from webui.services.mercado.tickers import TickersService
        self._seed()
        out = TickersService().search(
            q="PETR", mkt="", ctgy="", sgmt="", limit=200)
        assert out["status"] == "ok"
        assert out["rows"][0]["TckrSymb"] == "PETR4"
        # "equity" — a pure vocabulary match: the ranked 200 serve,
        # the exact/prefix ranks own the head when they exist
        out2 = TickersService().search(
            q="equity", mkt="", ctgy="", sgmt="", limit=200)
        assert out2["status"] == "ok"
        assert len(out2["rows"]) == 2
        # the cap disclosure: the payload carries the true total
        out3 = TickersService().search(
            q="e", mkt="", ctgy="", sgmt="", limit=2)
        assert out3["status"] == "ok"
        assert len(out3["rows"]) == 2
        assert out3["total"] == 4, out3.get("total")

    def test_the_js_discloses_the_cap(self):
        from pathlib import Path
        js = (Path(__file__).resolve().parents[2]
              / "webui/static/js/modules/30-ticker-tools.js").read_text(
                  encoding="utf-8")
        assert "THE CAP DISCLOSURE" in js
        assert "d.total > rows.length" in js


class TestTheQuoteStaleCard:
    """[1.0.0.63] claude's quote-freshness painel card — a held
    ticker whose last close lags the book's newest pregão by more
    than ~5 sessions flags BEFORE any Resumo year answers a
    fabricated number over the gap."""

    def test_the_card_flags_the_lagging_ticker(self, monkeypatch):
        from webui.services.carteira.portfolio import PortfolioService
        import webui.services.painel.home as hmod
        svc = PortfolioService()
        from tests.webui.conftest import _seed, _tx
        _, aid = _seed(svc)
        assert _tx(svc, aid, ticker="PETR4", quantity=100,
                   price=10.0, date="2026-06-10")["ok"]
        assert _tx(svc, aid, ticker="VALE3", quantity=50,
                   price=60.0, date="2026-06-10")["ok"]
        monkeypatch.setattr(
            hmod.HomeService, "_held_tickers",
            staticmethod(lambda: {"PETR4", "VALE3"}))
        # PETR4 fresh (Dec-28) · VALE3 stale (Jun-30 — 181d behind)
        monkeypatch.setattr(
            "data_sources.b3.cotahist.query_engine.daily_closes",
            lambda syms, df: {"status": "ok", "symbols": {
                "PETR4": {"2026-12-28": 38.0},
                "VALE3": {"2026-06-30": 60.0}}})
        card = hmod.HomeService._quote_stale_card()
        assert card["key"] == "quote_stale"
        codes = [i["code"] for i in card["items"]]
        assert codes == ["VALE3"], card["items"]
        assert "dias atrás" in card["items"][0]["value_br"]

    def test_the_card_answers_empty_when_all_fresh(self, monkeypatch):
        import webui.services.painel.home as hmod
        monkeypatch.setattr(
            hmod.HomeService, "_held_tickers",
            staticmethod(lambda: {"PETR4"}))
        monkeypatch.setattr(
            "data_sources.b3.cotahist.query_engine.daily_closes",
            lambda syms, df: {"status": "ok", "symbols": {
                "PETR4": {"2026-12-28": 38.0}}})
        card = hmod.HomeService._quote_stale_card()
        assert card["items"] == []
        assert card["empty"]

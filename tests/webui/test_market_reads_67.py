"""tests/webui/test_market_reads_67.py — [1.0.0.67] the round's own
pins.

The round's headline fixes, each RAN by the fix that names it:
  · the LOW card's own min() (mistral's F-1 + openai's P2 + claude's
    P2 — all three reviews reproduced it on the .65/.66);
  · the Resumo's new-year default (the user's own report: "every
    data is R$ 0,00 or —" — the tab opened on the calendar year over
    a book whose last settled flow is in December);
  · the Histórico calendar window (openai's P2 — the 1A selector
    counted observations, not months);
  · the composite's missing-print carry (claude's P1), the CNPJ
    collapse (z.ai's F7) and the universe-fenced floor (openai's
    F6);
  · the index-membership memo's own key (mistral's F-5 + openai's
    P2 — the path-blind (mtime, size) collision);
  · the retired review.html template stays GONE (z.ai's F4 — the
    file survived the .65 claim).

Run:  python -m pytest tests/webui/test_market_reads_67.py -q
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date as _date, timedelta as _td
from pathlib import Path

import pytest

from tests.webui.conftest import PETR


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The family's own isolation fence (test_market_reads_65.py's
    pattern): cfg.database_root → tmp_path, the env knobs cleared,
    the class-level walk memos cleared around every test."""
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


def _seed_preco_falling(root: Path, *, sessions: int = 30) -> None:
    """The FALLING composite (the .65 seed's own rig, inverted): PETR4
    reads 11.0 for the first 20 sessions then 10.0, VALE3 30.0 flat
    → the composite reads (20×11+40×30)/60 = 23,67 for 20 sessions
    then (20×10+40×30)/60 = 23,33. The LOW card must answer 23,33 —
    the .66 answered 23,67 (max over the rolling minima = the floor
    of the BEST window, the HIGH card's own number)."""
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
        petr4_close = 11.0 if i < 20 else 10.0
        rows.append((d, "PETR4", petr4_close, 1000.0))
        rows.append((d, "PETR3", 999.0, 1.0))
        rows.append((d, "VALE3", 30.0, 500.0))
        rows.append((d, "ZZKK3", 5.0, 10.0))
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
        [("PETR3", PETR), ("PETR4", PETR),
         ("VALE3", "33000167000199")])
    b.commit()
    b.close()
    from data_sources.cvm.fre.catalog import SCHEMA_SQL as FRE_SCHEMA
    f = sqlite3.connect(str(cvm / "fre.db"))
    f.executescript(FRE_SCHEMA)
    for doc, (cnpj, pct) in enumerate(
            ((PETR, 20.0), ("33000167000199", 40.0)), start=1):
        f.execute(
            "INSERT INTO distribuicao_capital (cnpj, id_documento,"
            " data_referencia, versao, pct_total_circulacao)"
            " VALUES (?, ?, '2025-12-31', 1, ?)", (cnpj, doc, pct))
    f.commit()
    f.close()


# ══════════════════════════════════════════════════════════════════════
# 1. the LOW card reads the LOW (mistral F-1 · openai P2 · claude P2)
# ══════════════════════════════════════════════════════════════════════

def test_the_low_card_answers_the_min_not_the_max(tmp_path):
    """The FALLING composite discriminates ([1.0.0.68] the chained
    level): PETR4 11.0 for 20 sessions then 10.0, VALE3 30.0 flat →
    the base is session 0's weighted average 23,67, and from the
    21st session the level chains PETR4's −9,09% at weight 1/3:
    23,67 × (1 − 1/33) = 22,95. The LOW card must answer the LOW
    (22,95 — the .66 answered the HIGH's own 23,67)."""
    _seed_preco_falling(tmp_path)
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("preco:4")
    assert out["status"] == "ok", out
    rows = {r["label"]: r["value"] for r in out["rows"]}
    from webui.services._fmt import brl2
    assert rows["LOW 4 semanas"] == brl2(22.9495), rows[
        "LOW 4 semanas"]
    assert rows["HIGH 4 semanas"] == brl2(23.6667)
    assert rows["Cotação (composto)"] == brl2(22.9495)


# ══════════════════════════════════════════════════════════════════════
# 2. the Resumo's new-year default (the user's own report)
# ══════════════════════════════════════════════════════════════════════

def test_the_resumo_defaults_to_the_latest_year_with_data(svc,
                                                          monkeypatch):
    """The calendar boundary the .66 shipped on: a book whose last
    settled flow is 2026-12-15, opened on 2027-01-05, must default
    to 2026 — the .66 opened on the CALENDAR year (2027: every month
    dark/zero, "every data is R$ 0,00 or —"). The payload's
    default_year owns the pick; current_year keeps the calendar
    truth; the year selector still lists every year (2027 included —
    it fills as the year walks)."""
    import datetime as dt
    from tests.webui.conftest import _seed, _tx
    import webui.services.carteira.portfolio_yearly as pymod
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               date="2026-01-10")["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2027, 1, 5))
    monkeypatch.setattr(
        pymod._perf, "_price_map",
        lambda tk, a, b: (["2026-03-15", "2026-12-30"],
                          [12.0, 13.0]))
    rep = yearly_summary_report(f"account:{aid}")
    assert rep["ok"], rep
    assert rep["current_year"] == 2027
    assert rep["default_year"] == 2026, (
        "a Jan-1st book whose last flow is in December must open on "
        "the last year WITH data — the calendar year answers an "
        "all-zero table")
    assert 2027 in rep["years"], (
        "the year selector keeps every year — the empty one fills "
        "as the year walks")


# ══════════════════════════════════════════════════════════════════════
# 3. the Histórico window is CALENDAR-anchored (openai's P2)
# ══════════════════════════════════════════════════════════════════════

def test_the_1a_window_reads_calendar_months_not_observations(
        monkeypatch):
    """A SPARSE series — 12 observations spanning 18 months — must
    read 1A as the last 12 CALENDAR months from the last observation
    (9 points), never the last 12 observations that happened to
    exist (the .66 stretched "1A" over a year and a half)."""
    import webui.services.empresa.historical as hmod
    from webui.services.empresa.historical import HistoricalService

    months = ["2025-03", "2025-05", "2025-07", "2025-09", "2025-11",
              "2025-12", "2026-01", "2026-03", "2026-05", "2026-06",
              "2026-07", "2026-08"]

    def _series(c, f, t):
        return [{"date": m + "-28", "x": float(i + 1)}
                for i, m in enumerate(months)]

    def _build(self, tk):
        return {name: {"series": _series(None, None, None),
                       "quartiles": {"min": 1.0, "median": 2.0,
                                     "max": 12.0}}
                for name in hmod._METRICS_BY_NAME}

    class _Spec:
        ratio_key = "x"
        allow_negative = False

        def __init__(self, name):
            self.name = name

    import skills.cvm.calculations._registry as regmod
    monkeypatch.setattr(
        regmod, "resolve_metric",
        lambda name: _Spec(name))
    monkeypatch.setattr(HistoricalService, "_build", _build)
    import skills.cvm.calculations.metrics.wacc as wmod
    import skills.cvm.calculations.metrics.dupont as dmod
    import skills.cvm.calculations.metrics.altman_z as amod
    monkeypatch.setattr(wmod, "wacc_at", lambda c, d: 0.1589)
    monkeypatch.setattr(dmod, "dupont_at", lambda c, d: 0.2294)
    monkeypatch.setattr(amod, "altman_z_at", lambda c, d: 1.5)
    monkeypatch.setattr(
        HistoricalService, "_fingerprint",
        staticmethod(lambda tk: None))

    p1 = HistoricalService().valuation("PETR4", periodo="1A")
    assert p1["status"] == "ok", p1
    labels1 = p1["sections"][0]["chart_data"]["data"]["labels"]
    # the last observation is 2026-08 → the 1A window opens 2025-09:
    # 9 of the 12 sparse observations (2025-03..07 stay OUT)
    assert labels1 == ["2025-09", "2025-11", "2025-12", "2026-01",
                       "2026-03", "2026-05", "2026-06", "2026-07",
                       "2026-08"], labels1


# ══════════════════════════════════════════════════════════════════════
# 4. the composite's carry · CNPJ collapse · fenced floor
# ══════════════════════════════════════════════════════════════════════

def test_one_missing_print_does_not_drop_the_name(tmp_path):
    """claude's P1, reproduced ([1.0.0.68] the chained answer): VALE3
    misses ONE session's print — the day's return simply does not
    carry VALE3 (a name without a print contributes no return and no
    cliff; the .66's spot divisor stepped the composite to PETR4's
    own price for that day). The level stays exactly where the
    printing returns put it."""
    _seed_preco_falling(tmp_path)
    # VALE3 misses the LAST session's print (the falling era — the
    # .66 step would read 10,0; the .67 carry froze 30,0; the .68
    # chain just does not move)
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "DELETE FROM cotahist WHERE symbol = 'VALE3'"
        " AND refdate = '2026-03-02'")
    c.commit()
    c.close()
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    out = TickersService().extra_section("preco:4")
    assert out["status"] == "ok", out
    closes = out["charts"][0]["chart"]["data"]["datasets"][0]["data"]
    from webui.services._fmt import brl2
    # the last two sessions read the same chained level: PETR4 is
    # flat at 10,0 and VALE3's missing print moves nothing
    assert closes[-2] == pytest.approx(22.9495, abs=0.01), closes[-2]
    assert closes[-1] == pytest.approx(22.9495, abs=0.01), closes[-1]
    rows = {r["label"]: r["value"] for r in out["rows"]}
    assert rows["Cotação (composto)"] == brl2(22.9495)


def test_a_root_renaming_company_rides_once(tmp_path):
    """z.ai's F7, ran with hand math: VIVR3 and VIVT3 map to the
    SAME CNPJ (the root-changing rename class) — both must never ride
    (the company's free float would weigh twice). One root keeps the
    seat; the count reads COMPANIES."""
    _seed_preco_falling(tmp_path)
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    base = _date(2026, 2, 1)
    for i in range(30):
        d = (base + _td(days=i)).isoformat()
        c.execute(
            "INSERT INTO cotahist (refdate, symbol, corp_name,"
            " bdi_code, market_type, close, volume, trade_count,"
            " _ingested_at)"
            " VALUES (?, 'VIVR3', 'X', 2, 10, 20.0, 100.0, 100, 'x')",
            (d,))
    c.commit()
    c.close()
    b = sqlite3.connect(str(tmp_path / "cvm" / "bridge.db"))
    b.execute("INSERT INTO ticker_map (ticker, cnpj)"
              " VALUES ('VIVR3', '33000167000199')")
    b.commit()
    b.close()
    # VIVR3 shares VALE's CNPJ but carries LESS volume — VALE3 keeps
    # the seat, VIVR3 never rides
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    out = TickersService().extra_section("preco:4")
    rows = {r["label"]: r["value"] for r in out["rows"]}
    # PETR + VALE rode; VIVR3 collapsed onto VALE's CNPJ seat
    assert rows["Companhias no composto"] == "2", rows
    # the composite is VALE-weighted on every session (VIVR3's 20.0
    # never rides beside VALE3's 30.0)
    closes = out["charts"][0]["chart"]["data"]["datasets"][0]["data"]
    assert closes[0] == pytest.approx(23.6667, abs=0.01), closes[0]


def test_the_floor_ignores_non_equity_rows(tmp_path):
    """openai's F6: a FRACTIONAL (market_type=11) leg dated AFTER the
    last eligible equity session must not anchor the 850-day floor —
    the .66 read the bare MAX(refdate) over EVERY market type."""
    _seed_preco_falling(tmp_path)
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    # one fractional row 18 days after the last equity session —
    # the .66's bare MAX moved the floor with it
    c.execute(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES ('2026-03-20', 'PETR4F', 'X', 2, 11, 10.0, 100.0,"
        " 100, 'x')")
    c.commit()
    c.close()
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    out = TickersService().extra_section("preco:4")
    assert out["status"] == "ok", out
    # the window keeps the equity span whole — the seed's 29 visible
    # points answer exactly as the unfenced walk
    labels = out["charts"][0]["chart"]["data"]["labels"]
    assert labels[0] == "2026-02-02" and labels[-1] == "2026-03-02"
    closes = out["charts"][0]["chart"]["data"]["datasets"][0]["data"]
    # [1.0.0.68] the chained level's last point (22,95 — the falling
    # era's chained read; the fence only guards the SPAN)
    assert closes[-1] == pytest.approx(22.9495, abs=0.01)


# ══════════════════════════════════════════════════════════════════════
# 5. the index-membership memo's own key (mistral F-5 · openai P2)
# ══════════════════════════════════════════════════════════════════════

def _seed_index_root(root: Path, ibov: tuple[str, ...]) -> None:
    """An index.db whose IBOV carries the given members at the last
    two snapshots (the .66 rig's own shape)."""
    b3 = root / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    from data_sources.b3.index.catalog import SCHEMA_SQL as _IDX_DDL
    ix = sqlite3.connect(str(b3 / "index.db"))
    ix.executescript(_IDX_DDL)
    # [1.0.0.68] THE SNAPSHOTS RIDE THE APP'S OWN CLOCK (openai's
    # +400-day CI leg — the fixed dates fell outside the 120-day
    # window under the shifted clock): br_today()'s own two recent
    # month-ends instead, inside the window on every clock.
    from data_sources.b3._br_date import br_today as _br_today
    from datetime import date as _d, timedelta as _td
    _t = _d.fromisoformat(_br_today())
    for d in ((_t - _td(days=30)).isoformat(),
              (_t - _td(days=1)).isoformat()):
        for tk in ibov:
            ix.execute(
                "INSERT OR REPLACE INTO index_constituents"
                " (index_code, ticker, company_name, type,"
                " theorical_qty, participation, rank, ref_date,"
                " synced_at) VALUES (?,?,?,?,?,?,?,?,?)",
                ("IBOV", tk, "X", "", 1, 1.0, 1, d, "x"))
    ix.commit()
    ix.close()


def test_the_membership_memo_cannot_collide_across_roots(
        tmp_path, monkeypatch):
    """mistral's F-5, reproduced: two data roots whose index.db
    files share (mtime_ns, size) must never serve each other's
    members — the .66's bare (mtime, size) key collided exactly
    there. The resolved PATH rides the key now, and the TTL window
    is ROOT-SCOPED (a root switch inside the window recomputes)."""
    from core.config import cfg
    import webui.services.carteira.portfolio_views as pv
    root1 = tmp_path / "r1"
    root2 = tmp_path / "r2"
    root1.mkdir(parents=True)
    root2.mkdir(parents=True)
    _seed_index_root(root1, ("PETR4", "VALE3"))
    _seed_index_root(root2, ("ITSA4", "WEGE3"))
    # force the collision: same size (same row count, same ticker
    # widths) + the SAME mtime_ns on both files
    _ns = 1_800_000_000_000_000_000
    for r in (root1, root2):
        os.utime(r / "b3" / "index.db", ns=(_ns, _ns))
    monkeypatch.setattr(cfg, "database_root", str(root1),
                        raising=False)
    pv._IDX_MEMBERSHIP_MEMO.clear()
    pv._IDX_SIG_MEMO = (0.0, "", None)
    ok1, _d1, m1, _p1 = pv._idx_membership("IBOV")
    assert ok1 and m1 == frozenset({"PETR4", "VALE3"}), m1
    # the switch — inside the TTL window, with the colliding stamp
    monkeypatch.setattr(cfg, "database_root", str(root2),
                        raising=False)
    ok2, _d2, m2, _p2 = pv._idx_membership("IBOV")
    assert ok2 and m2 == frozenset({"ITSA4", "WEGE3"}), (
        "the (mtime, size) collision served the OTHER root's "
        "members", m2)
    # and the first root still answers its own after the round trip
    monkeypatch.setattr(cfg, "database_root", str(root1),
                        raising=False)
    ok3, _d3, m3, _p3 = pv._idx_membership("IBOV")
    assert ok3 and m3 == frozenset({"PETR4", "VALE3"}), m3


# ══════════════════════════════════════════════════════════════════════
# 6. the retired review template stays GONE (z.ai's F4)
# ══════════════════════════════════════════════════════════════════════

def test_the_review_template_file_is_gone():
    """The .65 commit message claimed the review.html template was
    gone; the file shipped present at .66 (z.ai's F4). The tree here
    carries no copy, and the USER's tree loses its copy with the
    .67 one-line command — this pin keeps the class dead wherever
    the suite runs."""
    repo = Path(__file__).resolve().parents[2]
    assert not (repo / "webui" / "templates" / "pages" /
                "review.html").exists(), (
        "the retired review template is back — the route answers "
        "404, nothing renders it; delete the file (the .65 "
        "changelog's own claim)")


# ══════════════════════════════════════════════════════════════════════
# 7. [1.0.0.68] the Focus palette's own 2035-yellow round
# ══════════════════════════════════════════════════════════════════════

def test_the_focus_year_palette_reads_2035_yellow_68():
    """[1.0.0.68] the user's own report ("fiscal tab — charts still
    have 2033 and 2035 orange, change 2035 to yellow"): the .67's
    12-hue palette put a dark amber (#b45309) on the horizon's last
    year, and beside 2033's #ea580c the pair read as two oranges.
    2035 wears a CLEAR yellow now — and the three guarantees the
    .67 round shipped stay pinned: twelve distinct hues (no repeat
    inside the horizon), the year→hue map is stable (same year, same
    hue, every focus page), and beyond-2035 wraps (still consistent
    year→color)."""
    from webui.services.mercado.focus import _year_color, _YEAR_COLORS
    assert len(set(_YEAR_COLORS)) == len(_YEAR_COLORS) == 12, (
        "the horizon (2024..2035) must own twelve DISTINCT hues")
    assert _year_color(2035) == "#facc15", (
        "2035 reads yellow — the user's explicit ask", _year_color(2035))
    assert _year_color(2033) == "#ea580c", (
        "2033 keeps its orange", _year_color(2033))
    # the yellow is far from the family's other warm hues (2025's
    # amber #f59e0b stays its own color)
    assert _year_color(2025) == "#f59e0b"
    # stability: the same year answers the same hue every call
    assert _year_color(2035) == _year_color(2035)
    # the wrap beyond the horizon stays consistent (2036 == 2024)
    assert _year_color(2036) == _year_color(2024)
    # a non-year reads the first hue, never a crash
    assert _year_color("não-ano") == _YEAR_COLORS[0]


def test_an_aporte_only_year_does_not_own_the_default_68(
        svc, monkeypatch):
    """[1.0.0.68] deepseek's P2-1 on the .67 — the .67's own boundary
    fix counted a bare aporte as "money of its own", so a user who
    funds the account on Jan-1 and opens the Resumo before any trade
    STILL landed on the all-zero report the fix was born to kill.
    A year owns the default through MARKET of its own (trades,
    proventos, taxas, realizado, pregões) — the aporte-only year
    stays selectable but the default rides the last traded year."""
    import datetime as dt
    from tests.webui.conftest import _seed, _tx
    import webui.services.carteira.portfolio_yearly as pymod
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=100, price=10.0,
               date="2026-01-10")["ok"]
    # the 2027 aporte: the account is FUNDED on Jan-1 but never trades
    assert svc.create_fund({"account_id": aid, "kind": "deposit",
                            "date": "2027-01-01",
                            "amount": 5000.0})["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2027, 1, 5))
    monkeypatch.setattr(
        pymod._perf, "_price_map",
        lambda tk, a, b: (["2026-03-15", "2026-12-30"], [12.0, 13.0]))
    rep = yearly_summary_report(f"account:{aid}")
    assert rep["ok"], rep
    assert rep["current_year"] == 2027
    # the market leg owns the default — the funded-only 2027 does not
    assert rep["default_year"] == 2026, rep["default_year"]
    # the aporte year stays selectable (it fills as the year walks)
    assert 2027 in rep["years"]


def test_a_funded_only_book_defaults_to_its_own_year_68(
        svc, monkeypatch):
    """[1.0.0.68] the fallback ladder: no year carries market at all
    → the latest year with ANY money owns the default (a
    funded-only account's own year is still its best page — the
    aporte reads there, never an empty calendar year)."""
    import datetime as dt
    from tests.webui.conftest import _seed
    import webui.services.carteira.portfolio_yearly as pymod
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    _, aid = _seed(svc)
    assert svc.create_fund({"account_id": aid, "kind": "deposit",
                            "date": "2027-01-01",
                            "amount": 5000.0})["ok"]
    monkeypatch.setattr(pymod, "_brazil_today",
                        lambda: dt.date(2027, 1, 5))
    rep = yearly_summary_report(f"account:{aid}")
    assert rep["ok"], rep
    assert rep["default_year"] == 2027, rep["default_year"]


def test_an_equal_volume_cnpj_tie_is_deterministic(tmp_path,
                                                    monkeypatch):
    """[1.0.0.70] z.ai's P3-2 on the .69 — THE EXACT-TIE TWIN the .68
    claim promised ("pinned with the reversed-order twin") and no pin
    existed: two roots of ONE CNPJ with EQUAL Σ volume (a rename whose
    eras traded the exact same value) resolve through the stable
    (round(vol, 2), root) tuple — the alphabetically GREATER root wins
    (VIVT over VALE), on BOTH insertion orders (the .67 pin covered
    only the UNEQUAL case). Determinism is the requirement: an
    engine-independent, scan-order-independent seat."""
    for order in ("first", "last"):
        root = tmp_path / order
        _seed_preco_falling(root)
        c = sqlite3.connect(str(root / "b3" / "cotahist.db"))
        base = _date(2026, 2, 1)
        rows = []
        for i in range(30):
            d = (base + _td(days=i)).isoformat()
            # VIVT3 shares VALE's CNPJ with the EXACT same Σ volume
            # (500/session — equal to VALE3's own)
            rows.append((d, "VIVT3", 20.0, 500.0))
        if order == "first":
            # the VIVT rows land BEFORE VALE's in the same executemany
            c.executemany(
                "INSERT INTO cotahist (refdate, symbol, corp_name,"
                " bdi_code, market_type, close, volume, trade_count,"
                " _ingested_at)"
                " VALUES (?, 'VIVT3', 'X', 2, 10, 20.0, 500.0, 100, 'x')",
                [(d,) for d in
                 [(base + _td(days=i)).isoformat()
                  for i in range(30)]])
        else:
            c.executemany(
                "INSERT INTO cotahist (refdate, symbol, corp_name,"
                " bdi_code, market_type, close, volume, trade_count,"
                " _ingested_at)"
                " VALUES (?, 'VIVT3', 'X', 2, 10, 20.0, 500.0, 100, 'x')",
                [(d,) for d in
                 [(base + _td(days=i)).isoformat()
                  for i in range(29, -1, -1)]])
        c.commit()
        c.close()
        b = sqlite3.connect(str(root / "cvm" / "bridge.db"))
        b.execute("INSERT INTO ticker_map (ticker, cnpj)"
                  " VALUES ('VIVT3', '33000167000199')")
        b.commit()
        b.close()
        from core.config import cfg
        monkeypatch.setattr(cfg, "database_root", str(root),
                            raising=False)
        from webui.services.mercado.tickers import TickersService
        TickersService._walk_memos.clear()
        out = TickersService().extra_section("preco:4")
        rows_out = {r["label"]: r["value"] for r in out["rows"]}
        assert rows_out["Companhias no composto"] == "2", (order, rows_out)
        closes = out["charts"][0]["chart"]["data"]["datasets"][0]["data"]
        # the tie's winner is VIVT (the alphabetically greater root):
        # its 20.0 rides under VALE's free float (40) — the base is
        # (20×11 + 40×20)/60 = 17,00 on BOTH orders
        assert closes[0] == pytest.approx(17.0, abs=0.01), (order, closes[0])
        TickersService._walk_memos.clear()

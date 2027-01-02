"""tests/webui/test_market_reads_68.py — [1.0.0.68] the round's own
pins: the CHAIN-LINKED COMPOSITE (claude's P2-1/P2-2 one-thing +
openai's legal-boundary P2 + deepseek's P2-2 — the four reviews
converged: "I would not trust the 💵 Preço levels until items 1 and
2 are fixed"), and the windows-floor pin (mistral's F-5).

THE CHAIN-LINKED COMPOSITE (claude's one-thing, executed):
 · a ≥2× move (a legal B3 session at the boundary — openai: the
   Vista limits ARE +100%/−50%) excludes only THAT day's return for
   the name — the .67 quarantined the whole span, and claude's
   Americanas (a −77% REAL session) left the composite entirely;
 · a 15-session absence steps nothing — the .67's carry expired at
   10 pregões and stepped the level (claude's repro: 23,67 → 11,0 →
   23,67, the 11,0 a fabricated series low); a name without a print
   now contributes no return and no cliff, and each name reads its
   OWN last print (openai's union-calendar counting question
   dissolves with the carry it rode on).

Run:  python -m pytest tests/webui/test_market_reads_68.py -q
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from tests.webui.test_market_reads_67 import _seed_preco_falling


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The family's own isolation fence (test_market_reads_67.py's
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


def _walk(tmp_path: Path) -> dict:
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    return TickersService()._preco_walk()


def _delete_sym_between(root: Path, sym: str, d0: str, d1: str) -> None:
    c = sqlite3.connect(str(root / "b3" / "cotahist.db"))
    c.execute(
        "DELETE FROM cotahist WHERE symbol = ? AND refdate >= ?"
        " AND refdate <= ?", (sym, d0, d1))
    c.commit()
    c.close()


# ══════════════════════════════════════════════════════════════════════
# 1. claude's P2-2: the 15-session absence steps NOTHING
# ══════════════════════════════════════════════════════════════════════

def test_a_15_session_absence_steps_nothing(tmp_path):
    """claude's P2-2, reproduced at the .67 (its own repro: VALE3
    absent 15 pregões → the carry expired at 10 and the composite
    read 23,67 → 11,0 → 23,67, the 11,0 a fabricated series low):
    a name without a print contributes NO return — the level walks
    exactly as the full-print walk (every point identical), and the
    name's return resumes when it prints again with NO step at the
    re-entry."""
    _seed_preco_falling(tmp_path)
    full = _walk(tmp_path)
    # VALE3 misses sessions 12..26 (15 pregões — past the .67 carry)
    _delete_sym_between(tmp_path, "VALE3", "2026-02-13", "2026-02-27")
    holed = _walk(tmp_path)
    assert len(full["closes"]) == len(holed["closes"])
    # every level identical — no cliff while absent, no step at the
    # re-entry (VALE3 prints 30,0 again: its own last close, return 0)
    for i, (a, b) in enumerate(zip(full["closes"], holed["closes"])):
        assert a == pytest.approx(b, abs=1e-9), (
            f"the level stepped at {full['dates'][i]}: {a} != {b}")
    # the era change (PETR4 11→10 at session 20) still moves the
    # level exactly as the full walk does — the absence never
    # amplified the survivor's weight
    assert holed["closes"][-1] == pytest.approx(22.9495, abs=0.01)


# ══════════════════════════════════════════════════════════════════════
# 2. claude's P2-1 + openai's boundary: the legal 2× session
# ══════════════════════════════════════════════════════════════════════

def test_a_legal_2x_session_costs_one_day_not_the_span(tmp_path):
    """openai's P2 (B3's Vista limits ARE +100%/−50% — a close at
    exactly 2× the prior is a LEGAL session) + claude's P2-1 ("a 60%
    crash must not change any composite value before the crash
    day"): PETR4 closes exactly 2× on 2026-02-15 — only THAT day's
    return stays out (the level rides flat through the jump), every
    level before it is untouched, and the days after resume normally
    (the último resynced). The .67 quarantined the whole span — the
    name answered an empty seat for the entire window."""
    _seed_preco_falling(tmp_path)
    # PETR4: 11,0 (i<20) → set 22,0 from i=14 (exactly 2× at the jump
    # day) and keep 22,0 through the pre-step era
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "UPDATE cotahist SET close = 22.0 WHERE symbol = 'PETR4'"
        " AND refdate >= '2026-02-15' AND refdate < '2026-02-21'")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    # the jump is NAMED (the note's own disclosure row reads it)
    # [1.0.0.69] the jump entries carry the MAGNITUDES —
    # (sym, date, prev_close, new_close): a takeover and a split
    # read apart at a glance (deepseek P2-3/openai P2)
    assert ("PETR4", "2026-02-15") in [
        (j[0], j[1]) for j in walk["jumped"]], walk["jumped"]
    _jump = [j for j in walk["jumped"]
             if j[0] == "PETR4" and j[1] == "2026-02-15"][0]
    assert _jump[2] == pytest.approx(11.0, abs=0.01)   # prev close
    assert _jump[3] == pytest.approx(22.0, abs=0.01)   # the 2× close
    # PETR4 STAYS in the composite (the .67 dropped it for the span)
    assert walk["n"] == 2, "the jumped name must keep riding"
    # the levels BEFORE the jump day are exactly the falling walk's
    # own (claude's pin: a crash must not change values before it)
    i_jump = walk["dates"].index("2026-02-15")
    for i in range(i_jump):
        assert walk["closes"][i] == pytest.approx(23.6667, abs=0.01), (
            walk["dates"][i], walk["closes"][i])
    # the jump day itself: PETR4's return stays out, VALE3 flat →
    # the level rides FLAT through the jump (no fabricated +100%×w)
    assert walk["closes"][i_jump] == pytest.approx(
        23.6667, abs=0.01), walk["closes"][i_jump]
    # and the following days resume normally (22 flat → no move)
    assert walk["closes"][i_jump + 1] == pytest.approx(
        23.6667, abs=0.01), walk["closes"][i_jump + 1]
    # the pane's own disclosure row names the symbol and the day
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("preco:4")
    rows = {r["label"]: r for r in out["rows"]}
    assert "Salto ≥2× no recorte" in rows, list(rows)
    assert rows["Salto ≥2× no recorte"]["value"] == "1"
    assert "PETR4" in rows["Salto ≥2× no recorte"]["tip"]
    assert "2026-02-15" in rows["Salto ≥2× no recorte"]["tip"]


def test_a_genuine_crash_costs_one_day_not_the_span(tmp_path):
    """claude's Americanas (−77% in one REAL session — not a split):
    the .67's quarantine removed the company from the WHOLE history
    (every session, including the 39 before the crash, was
    recalculated without it). The chain keeps the name riding and
    loses exactly ONE day's return — the levels before the crash day
    are byte-identical to the no-crash walk."""
    _seed_preco_falling(tmp_path)
    clean = _walk(tmp_path)
    # PETR4 crashes −60% on 2026-02-10 (11,0 → 4,4) and STAYS 4,4
    # through the pre-step era — a real bear move, not a split
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "UPDATE cotahist SET close = 4.4 WHERE symbol = 'PETR4'"
        " AND refdate >= '2026-02-10' AND refdate < '2026-02-21'")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    i_crash = walk["dates"].index("2026-02-10")
    # every level BEFORE the crash day: identical (claude's own pin)
    for i in range(i_crash):
        assert walk["closes"][i] == pytest.approx(
            clean["closes"][i], abs=1e-9), walk["dates"][i]
    # the crash day rides FLAT (the ≥2× read: 11,0 → 4,4 is ≤0,4× —
    # the exclusion holds, the disclosure names it) and the name
    # keeps riding after (the .67 answered an empty seat instead)
    assert walk["closes"][i_crash] == pytest.approx(
        23.6667, abs=0.01), walk["closes"][i_crash]
    assert walk["n"] == 2
    assert ("PETR4", "2026-02-10") in [
        (j[0], j[1]) for j in walk["jumped"]]


# ══════════════════════════════════════════════════════════════════════
# 3. mistral's F-5: the exact-week windows' own floor
# ══════════════════════════════════════════════════════════════════════

def test_the_windows_read_exact_weeks_over_the_whole_span(tmp_path):
    """mistral's F-5 (unpinned at the .67): the 4/12/52 sub-subtabs
    read EXACT weeks (28/84/364 calendar days from the last
    observation) — the 52-week window over a 30-session seed includes
    the WHOLE span, and the 4-week window's first visible point is
    exactly last − 28d (never an observation-count slice)."""
    from datetime import date as _date, timedelta as _td
    from webui.services.mercado.tickers import TickersService
    _seed_preco_falling(tmp_path)
    w52 = TickersService().extra_section("preco:52")
    labels52 = w52["charts"][0]["chart"]["data"]["labels"]
    # the whole seed rides the 52-week window
    assert labels52[0] == "2026-02-01" and labels52[-1] == "2026-03-02"
    assert len(labels52) == 30, len(labels52)
    w4 = TickersService().extra_section("preco:4")
    labels4 = w4["charts"][0]["chart"]["data"]["labels"]
    # the 4-week window: first visible = last − 28 days, EXACTLY
    expect0 = (_date.fromisoformat(labels4[-1])
               - _td(days=28)).isoformat()
    assert labels4[0] == expect0 == "2026-02-02", (
        labels4[0], expect0)
    # and the trailing LOW at the LAST point reads the low era (the
    # falling seed steps at 2026-02-21 — inside the window), while
    # the FIRST point's lookback cannot see the future step (its LOW
    # is the high era's own 23,67)
    lows4 = w4["charts"][0]["chart"]["data"]["datasets"][1]["data"]
    assert lows4[0] == pytest.approx(23.6667, abs=0.01), lows4[0]
    assert lows4[-1] == pytest.approx(22.9495, abs=0.01), lows4[-1]


# ══════════════════════════════════════════════════════════════════════
# 4. deepseek's P3-2: the BDR columns' per-listed-line semantics
# ══════════════════════════════════════════════════════════════════════

def test_a_cross_listed_event_sums_per_listed_line_and_discloses():
    """deepseek's P3-2 on the .67 (the BDR columns read the WHOLE
    agenda — an event existing under BOTH a B3 class and its BDR
    could count in both the native and the BDR columns): the
    documented contract, pinned. The sums are PER LISTED LINE — a
    cross-listed event (the same issuer, same day) rides once in the
    native leg and once in the BDR leg, the day's totals carry both,
    and the pane's description DISCLOSES the per-line semantics (the
    collapse alternative would undercount real distinct classes)."""
    from skills.ddm.dividends.helpers import aggregate_by_day
    agenda = [
        # the native B3 class line
        {"ticker": "PETR4", "tipo": "DIVIDENDO", "value": 1.0,
         "payment_date": "2027-01-15"},
        # the SAME issuer's BDR line, same day, same rate
        {"ticker": "PETB34", "tipo": "DIVIDENDO", "value": 1.0,
         "payment_date": "2027-01-15"},
    ]
    days = aggregate_by_day(list(agenda), top=6)
    assert len(days) == 1
    d = days[0]
    # both listed lines count — the documented per-line semantics
    assert d["events"] == 2, d
    assert d["value"] == pytest.approx(2.0)
    assert d["bdr_events"] == 1 and d["bdr_value"] == pytest.approx(1.0)
    assert d["div_events"] == 2 and d["div_value"] == pytest.approx(2.0)
    # and the pane's own description discloses it (the section's
    # description string — the builder lives on DividendosService)
    import inspect as _inspect
    from webui.services.mercado import dividendos as _dv
    code = _inspect.getsource(_dv)
    assert "por LINHA " in code, \
        "the per-listed-line disclosure left the calendar's description"
    assert "uma por emissor" in code, \
        "the per-issuer caveat left the calendar's description"

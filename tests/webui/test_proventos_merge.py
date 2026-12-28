"""tests/webui/test_proventos_merge.py — THE DDM↔B3 MERGE, the
compact suite's own home ([1.0.0.1] the reduction: the 69-test
proventos battery is retired; what lives here is the merge contract
itself — the two-source union the whole proventos family rides on —
every round's pins and the five external reviews' adjudicated
residuals).

Run:  python -m pytest tests/webui/test_proventos_merge.py -q"""

from __future__ import annotations

from data_sources.b3.dividends.catalog import SCHEMA_SQL as B3DIV_SCHEMA
from data_sources.ddm.dividends.catalog import SCHEMA_SQL as DDM_SCHEMA
import pytest
import sqlite3

from tests.webui.conftest import PETR, _seed_b3_events, fake_ddm

_DUAL_B3 = [
    # (label, isin, approved, ldp, rate, payment)
    ("DIVIDENDO", "BRDUALACNPR3", "2024-01-15", "2024-02-01", 1.00, "2024-03-01"),
    ("DIVIDENDO", "BRDUALACNPR6", "2024-01-15", "2024-02-01", 1.00, "2024-03-01"),
    ("JRS CAP PROPRIO", "BRDUALACNPR3", "2025-01-10", "2025-02-01", 0.50, "2025-03-01"),
    ("JRS CAP PROPRIO", "BRDUALACNPR6", "2025-01-10", "2025-02-01", 0.80, "2025-03-01"),
]
_DUAL_DDM = [
    # (tipo, value, record, ex, payment)
    ("Dividendo", 2.00, "2026-01-10", "2026-01-15", "2026-02-01"),
    ("JCP", 0.81, "2025-02-01", "2025-02-02", "2025-03-02"),
]



def _rows(p, rows):
    conn = sqlite3.connect(p)
    conn.executemany("INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
                     [(*r, "2026-11-01") for r in rows])
    conn.commit()
    conn.close()


def _events(tmp_path, monkeypatch, fake_ddm):
    from webui.services.empresa.proventos import ProventosService
    return ProventosService()._fetch_events("PETR4")


@pytest.fixture()
def div_root(tmp_path, monkeypatch):
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    b3 = tmp_path / "b3"
    ddm = tmp_path / "ddm"
    b3.mkdir(parents=True, exist_ok=True)
    ddm.mkdir(parents=True, exist_ok=True)

    c = sqlite3.connect(str(b3 / "dividends.db"))
    c.executescript(B3DIV_SCHEMA)
    for label, isin, ap, ldp, rate, pay in _DUAL_B3:
        c.execute("INSERT INTO cash_dividends (ticker, label, isin_code, "
                  "approved_on, last_date_prior, rate, payment_date) "
                  "VALUES (?,?,?,?,?,?,?)",
                  ("DUAL4", label, isin, ap, ldp, rate, pay))
    c.commit()
    c.close()

    # cotahist — DUAL4's class ISIN (the PR6 preferred share)
    k = sqlite3.connect(str(b3 / "cotahist.db"))
    k.execute("CREATE TABLE cotahist (symbol TEXT, isin TEXT)")
    k.execute("INSERT INTO cotahist VALUES ('DUAL4', 'BRDUALACNPR6')")
    k.commit()
    k.close()

    d = sqlite3.connect(str(ddm / "dividends.db"))
    d.executescript(DDM_SCHEMA)
    for tipo, value, rec, ex, pay in _DUAL_DDM:
        d.execute("INSERT INTO dividends (ticker, tipo, value, record_date, "
                  "ex_date, payment_date) VALUES (?,?,?,?,?,?)",
                  ("DUAL4", tipo, value, rec, ex, pay))
    d.commit()
    d.close()

    # fresh merged-events memo (module-level 60s TTL cache)
    from skills.cvm.calculations.engines import dividends as _div
    _div._events_memo.clear()
    return tmp_path



def test_ddm_merge_adds_and_dedupes(tmp_path, monkeypatch, fake_ddm):
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "JRS CAP PROPRIO", "BRPETRACNPR6", "2026-05-10",
         "2026-06-04", 0.30, "", "2026-06-30", "AGO 2026"),
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-04-10",
         "2026-05-02", 1.10, "", "2026-05-30", ""),
    ])
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    kinds = [(e["type"], e["ex_date"], round(e["rate"], 4), e["source"])
             for e in events]
    # B3 rows kept verbatim (2), DDM-only Dividendo added (1), the
    # DDM JCP duplicate dropped (same type, 1 day apart, same rate).
    assert ("JCP", "2026-06-04", 0.30, "b3") in kinds
    assert ("Dividendo", "2026-05-02", 1.10, "b3") in kinds
    assert ("Dividendo", "2026-09-02", 0.90, "ddm") in kinds
    assert ("Dividendo", "2026-06-05", 0.55, "ddm") in kinds
    assert len([k for k in kinds if k[0] == "JCP"]) == 1   # no dup
    assert len(events) == 4


def test_ddm_only_when_b3_missing(tmp_path, monkeypatch, fake_ddm):
    # No B3 dividends.db at all → the DDM events still surface.
    import data_sources.b3.dividends.catalog as b3cat

    def _missing(read_only=True):
        raise FileNotFoundError("no b3 dividends.db")

    monkeypatch.setattr(b3cat, "connect", _missing)
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    assert {e["source"] for e in events} == {"ddm"}
    assert len(events) == 3


def test_historico_source_counts(tmp_path, monkeypatch, fake_ddm):
    """[v2.1.15.8] the roadmap's "Source filter on the company Histórico"
    (mistral's v2.1.7 review): the payload carries the per-source
    counts the client pill row (Todas · B3 · Agenda) reads — the events
    already carry `source`; the filter exposes what each source alone
    knows."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "JRS CAP PROPRIO", "BRPETRACNPR6", "2026-05-10",
         "2026-06-04", 0.30, "", "2026-06-30", "AGO 2026"),
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-04-10",
         "2026-05-02", 1.10, "", "2026-05-30", ""),
    ])
    from webui.services.empresa.proventos import ProventosService
    out = ProventosService().historico("PETR4")
    assert out["status"] == "ok"
    # 2 B3 rows + 2 DDM-only rows (the duplicate JCP folded)
    assert out["source_counts"] == {"b3": 2, "ddm": 2}
    assert {e["source"] for e in out["events"]} == {"b3", "ddm"}
    # a one-source book still answers the counts (the client hides the
    # pill row when a source has no rows)
    assert sum(out["source_counts"].values()) == len(out["events"])


# ── 3. The payload shapes — decimals, colors, the self-heal ──────────────────


def test_dpa_dual_class_not_doubled(div_root):
    """E1 exists as TWO class rows (PR3 + PR6, same rate 1,00) — the old
    SUM(rate) counted 2,00; the class-corrected merge counts ONCE."""
    from skills.cvm.calculations.engines.dividends import dividends_at
    assert dividends_at("DUAL4", "2024-06-30") == pytest.approx(1.00)


def test_dpa_class_rate_picked_by_isin(div_root):
    """E2 carries DIFFERENT rates per class (0,50 ON vs 0,80 PN) — the
    ticker's ISIN (...PR6, from cotahist) wins: 0,80, not 1,30."""
    from skills.cvm.calculations.engines.dividends import dividends_at
    assert dividends_at("DUAL4", "2025-06-30") == pytest.approx(0.80)


def test_dpa_ddm_merge_and_dedupe(div_root):
    """E3 (DDM-only, 2,00) counts in the TTM window ending 2026-06-30 —
    the 'DPA missing while the company pays' fix. E4 (the DDM duplicate
    of E2: 1 day off, rate within 2%) must NOT add on top of E2."""
    from skills.cvm.calculations.engines.dividends import dividends_at
    # window 2025-06-30..2026-06-30: only E3 (DDM-only)
    assert dividends_at("DUAL4", "2026-06-30") == pytest.approx(2.00)
    # window 2024-06-30..2025-06-30: E2 (0,80) + E4 duplicate NOT added
    assert dividends_at("DUAL4", "2025-06-30") == pytest.approx(0.80)


def test_dpa_periods_cover_merged_sources(div_root):
    """[v2.2.1.16] the periods ride the EX-ANCHOR dates (data com / the
    DDM ex-date — the documented TTM basis): the DPA step function
    changes when an event's ANCHOR crosses the trailing window, not
    when its payment lands (the old payment-preferred dates 2024-03-01 /
    2025-03-01 are the OLD basis's artifact).
    """
    from skills.cvm.calculations.engines.dividends import dividends_periods
    dates = [p["date"] for p in dividends_periods("DUAL4")]
    # the events' own anchors: B3 data com (2024-02-01, 2025-02-01) +
    # the DDM-only ex date — and NOTHING else (E4 stays a duplicate).
    assert dates == ["2024-02-01", "2025-02-01", "2026-01-15"]


def test_dpa_no_data_returns_none(div_root):
    """A ticker with nothing in EITHER source → None (no data), the
    contract the ratios mode distinguishes from 0.0."""
    from skills.cvm.calculations.engines import dividends as _div
    _div._events_memo.clear()
    assert _div.dividends_at("NOTHR4", "2025-06-30") is None



# ══════════════════════════════════════════════════════════════════════════
# FROM test_ddm_series.py
# ══════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════
# tests/webui/test_ddm_series.py — the DDM/BCC series-math area.
#
# [v2.0.11] The DISSOLUTION round (the user's standing rule: no generic
# per-round test files — one file per AREA): every series-math test the
# three external-review rounds shipped (the v2.0.8 annualization/
# rolling-12m fixes, the v2.0.9 DDM fetcher YTD-continuity fixes, the
# v2.0.10 ytd_months/full_12m_window rules) now lives in its ONE topical
# home, merged with the same area's future tests:
#
# - juros/macro annualization compounds on base 252 (never d*252)
# - the rolling 12m acumulado compounds AND demands 12 CONSECUTIVE
# calendar months (a gap poisons the window, no silent bridging)
# - the skill helper and the webui service agree (no forked numerics)
# - the poupança/CDI 12m lines ride the same compounded basis
# - a missing month inside a year NULLS the fetchers' acumulados
# (média no ano / acumulado no ano / the site's own acumulado)
# - ytd_months starts in JANUARY; full_12m_window spans EXACTLY 12
# - [v2.0.11] a month whose own observation failed to parse poisons
# the window too (dates alone are not continuity — openai 1.5)
#
# Run:  python -m pytest tests/webui/test_ddm_series.py -v
# ══════════════════════════════════════════════════════════════════════════

# ── 1. the annualization compounds (the v2.0.8 round, openai P1) ────────────


def test_the_ddm_merge_never_substitutes_record_date(
        tmp_path, monkeypatch, fake_ddm):
    """The agenda's record_date IS the data-com; a row shipping NO
    ex_date reads data_ex None (every surface reads "—"), and the
    merge's dedupe window guards the None (the pay match alone rides
    it — the old `or record_date` substitute presented the com as the
    data-ex AND indexed the dedupe on the invented date)."""
    import sqlite3
    # the fixture's db plus ONE record_date-only row
    db = fake_ddm
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO dividends VALUES "
        "('PETR4','Rendimento',0.20,'2026-10-06',NULL,"
        "'2026-11-15','2026-11-01')")
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    no_ex = [e for e in events
             if e["source"] == "ddm" and e["rate"] == 0.20]
    assert len(no_ex) == 1
    ev = no_ex[0]
    # the honest empty (None or "" — the engine's _iso form) —
    # record_date never wears the ex costume
    assert ev["data_ex"] in (None, "")
    # the com stays the com (the model's own field)
    assert ev["data_com"] == "2026-10-06"
    # the event anchors on the payment when no ex exists
    assert ev["event_date"] == "2026-11-15"
    # the ex_date alias (the entitlement anchor the surfaces read)
    # reads empty too — the honest "—" everywhere
    assert ev["ex_date"] in (None, "")


def test_ddm_record_date_only_row_survives_and_com_dedupe(
        tmp_path, monkeypatch, fake_ddm):
    """[v2.2.2.5] the merge's two review residues (claude P2 x2):
    (a) an agenda row that ships ONLY a record_date (announced,
    nothing scheduled yet) kept hitting `not event_date: continue`
    and VANISHING from Proximos — event_date falls back to the com
    now; (b) a DDM row without ex_date and a different pay_date could
    duplicate the B3 row of the SAME com — the dedupe compares the
    com anchors too."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "JRS CAP PROPRIO", "BRPETRACNPR6", "2026-05-10",
         "2026-06-04", 0.30, "", "2026-06-30", "AGO 2026"),
    ])
    # extend the fake_ddm db with the two residue rows
    import sqlite3 as _sq
    p = tmp_path / "ddm-dividends.db"
    conn = _sq.connect(p)
    conn.execute(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        ("PETR4", "Dividendo", 1.50, "2027-01-10", None, None,
         "2026-11-01"))      # (a) record_date-ONLY, no ex, no pay
    conn.execute(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        ("PETR4", "JCP", 0.30, "2026-06-05", None, "2027-01-01",
         "2026-11-01"))      # (b) same com as the B3 JCP (±1d), no
                             # ex, a DIFFERENT pay date
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    kinds = [(e["type"], e["ex_date"], round(e["rate"], 4), e["source"])
             for e in events]
    # (a) the record_date-only row SURVIVES — event_date falls back
    # to the com (2027-01-10), ex_date stays the honest None/empty
    row = next(e for e in events
               if (e.get("rate") or 0) == 1.50 and e["source"] == "ddm")
    assert not row["ex_date"]            # no ex on the source
    assert not row["pay_date"]           # no pay on the source
    assert row["event_date"] == "2027-01-10"   # the com fallback
    assert row["data_com"] == "2027-01-10"
    # (b) the same-com twin is a DUPLICATE of the B3 row (dropped) —
    # only ONE JCP around 2026-06-04/05 exists
    jcps = [k for k in kinds if k[0] == "JCP" and k[1] is not None
            and str(k[1]).startswith("2026-06")]
    assert jcps == [("JCP", "2026-06-04", 0.30, "b3")]


def test_two_distinct_same_com_ddm_declarations_survive(
        tmp_path, monkeypatch, fake_ddm):
    """[v2.2.2.6] openai's P2 — the CONVERSE pin the v2.2.2.5 test
    lacked: two DISTINCT near-com DDM declarations must BOTH survive.
    The DDM source's own PRIMARY KEY (ticker, record_date, tipo)
    already forbids literal same-com same-type twins — so the real
    hazard is the com-bridge eating PK-legal rows that DISAGREE with
    each other: a second filing three days apart (its com sits within
    the 5-day window of the first row's ex) and an installment twin
    (the first row's own ex, a later pay). The com-anchor bridge is
    for the B3-vs-DDM twins (the sources disagree on dates BY
    CONVENTION); the same bridge must not eat a DDM-vs-DDM pair that
    disagrees with itself.

    Three rows, one type, one rate, three coms (03-01 · 03-03 · 03-05
    — PK-legal): A (ex 03-02, pay 03-20) · B (ex 03-25, pay 04-20 —
    the second filing) · C (A's own ex 03-02, pay 05-20 — the
    installment twin). All three ride the merged events.

    Without the guard the bridge collapsed B and C into A (B's com
    03-03 within 5d of A's ex; C's ex == A's ex): the agenda
    published three declarations and the merge answered one."""
    import sqlite3
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "JRS CAP PROPRIO", "BRPETRACNPR6", "2026-05-10",
         "2026-06-04", 0.30, "", "2026-06-30", "AGO 2026"),
    ])
    p = fake_ddm
    conn = sqlite3.connect(p)
    conn.executemany(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        [
            # A — the first declaration
            ("PETR4", "Dividendo", 0.40, "2027-03-01", "2027-03-02",
             "2027-03-20", "2026-11-01"),
            # B — the SECOND FILING: its com (03-03) sits 1 day from
            # A's ex — the com bridge alone used to eat it
            ("PETR4", "Dividendo", 0.40, "2027-03-03", "2027-03-25",
             "2027-04-20", "2026-11-01"),
            # C — the INSTALLMENT twin: A's own ex, a different pay —
            # the ex match alone used to eat it too
            ("PETR4", "Dividendo", 0.40, "2027-03-05", "2027-03-02",
             "2027-05-20", "2026-11-01"),
        ])
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    trio = [e for e in events
            if e["source"] == "ddm" and e["rate"] == 0.40]
    # all THREE distinct declarations survive — none collapsed
    assert len(trio) == 3
    exes = sorted(e["ex_date"] for e in trio)
    pays = sorted(e["pay_date"] for e in trio)
    assert exes == ["2027-03-02", "2027-03-02", "2027-03-25"]
    assert pays == ["2027-03-20", "2027-04-20", "2027-05-20"]


def test_a_distinct_ddm_declaration_survives_the_b3_bridge_first(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.0] openai P2 — THE B3-FIRST BYPASS, closed by the
    sibling check: B3 knows event A; the agenda carries A (the DDM
    twin — same ex, same pay: the B3-vs-DDM convention bridge merges
    it) + the distinct installment B (A's own ex and rate, a DIFFERENT
    pay). B matched B3-A FIRST (ex + rate, near) and used to vanish
    before the loop ever reached a DDM twin to disagree with — there
    WAS no appended DDM twin to find (A itself was absorbed). The
    sibling check settles it at the absorption site: B's pay
    disagrees with the B3 twin's own pay while sibling A agrees with
    it — B is the distinct declaration and survives."""
    import sqlite3
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-07-10",
         "2026-08-04", 0.40, "", "2026-08-30", "AGO 2026"),
    ])
    p = fake_ddm
    conn = sqlite3.connect(p)
    conn.executemany(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        [
            # the DDM twin of the B3 event — same ex 08-04, same pay
            # 08-30 (the convention bridge merges it)
            ("PETR4", "Dividendo", 0.40, "2026-08-04", "2026-08-04",
             "2026-08-30", "2026-07-01"),
            # the DISTINCT installment — A's own ex + rate, a
            # different pay: the B3-first absorption is dead
            ("PETR4", "Dividendo", 0.40, "2026-08-06", "2026-08-04",
             "2026-09-30", "2026-07-02"),
        ])
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    ddm = [e for e in events if e["source"] == "ddm" and e["rate"] == 0.40]
    # only the TWIN merged; the distinct installment SURVIVES as its
    # own event (the old loop absorbed it into the B3 row: 1 event)
    assert len(ddm) == 1
    assert ddm[0]["pay_date"] == "2026-09-30"
    # and the B3 twin still answers (enriched, not replaced)
    b3 = [e for e in events if e["source"] == "b3" and e["rate"] == 0.40]
    assert len(b3) == 1


def test_two_com_only_ddm_rows_survive_on_different_record_dates(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.0 → 1.0.0.27] openai's com-only edge, RULE REVERSED (the
    five reviews' convergence — claude 1's P3 on 1.0.0.26 named it,
    openai's P2 + claude 2's mirror made the principle symmetric): two
    DDM rows with near com dates and NO ex/pay at all used to MERGE on
    the com bridge — but the agenda's own PRIMARY KEY (ticker,
    record_date, tipo) makes every PK-legal pair carry DIFFERENT
    record dates, and the source publishes one ROW per declaration
    observation. Two com-only rows with different record dates are two
    declarations until a supersession signal says otherwise (claude 1:
    "merge only when the older row is demonstrably superseded, or
    keep both") — a republication with a corrected record date carries
    the SAME record date and never reaches this pair shape. The
    com bridge for a com-only pair is the identity ONLY on equal com
    dates now; near-com stays TWO events."""
    import sqlite3
    _seed_b3_events(tmp_path, monkeypatch, [])
    p = fake_ddm
    conn = sqlite3.connect(p)
    conn.executemany(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        [
            ("PETR4", "Dividendo", 0.10, "2027-03-01", None, None,
             "2026-11-01"),
            ("PETR4", "Dividendo", 0.10, "2027-03-04", None, None,
             "2026-11-02"),
        ])
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    ddm = [e for e in events if e["source"] == "ddm" and e["rate"] == 0.10]
    # PK-legal near-com pair — BOTH declarations answer now
    assert len(ddm) == 2
    assert sorted(e["event_date"] for e in ddm) == [
        "2027-03-01", "2027-03-04"]


def test_a_missing_pay_defers_to_the_bridge_partial_field_rule(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.0] deepseek LOW, adjudicated — THE PARTIAL-FIELD RULE
    pinned: a DDM pair where one side owns a pay date and the other
    does NOT is NOT a disagreement — the missing field DEFERS to the
    bridge (the same declaration with incomplete data; the richer row
    enriches the poorer per the v2.1.14 ENRICH contract)."""
    import sqlite3
    _seed_b3_events(tmp_path, monkeypatch, [])
    p = fake_ddm
    conn = sqlite3.connect(p)
    conn.executemany(
        "INSERT INTO dividends VALUES (?,?,?,?,?,?,?)",
        [
            # the poorer row: com only, no pay yet
            ("PETR4", "Dividendo", 0.20, "2027-04-01", "2027-04-02",
             None, "2026-12-01"),
            # the richer twin: same ex, a pay date — merges (enriches),
            # never splits
            ("PETR4", "Dividendo", 0.20, "2027-04-03", "2027-04-02",
             "2027-05-10", "2026-12-02"),
        ])
    conn.commit()
    conn.close()
    from webui.services.empresa.proventos import ProventosService
    events = ProventosService()._fetch_events("PETR4")
    ddm = [e for e in events if e["source"] == "ddm" and e["rate"] == 0.20]
    assert len(ddm) == 1


def test_f3_the_distinct_installment_is_order_independent(
        tmp_path, monkeypatch, fake_ddm):
    """minimax F3 (execution-proven on the OLD code): B3 knows event A
    (ex 11-10, pay 12-01); the agenda carries the twin A' (same ex,
    same pay) + the distinct installment B (same rate, ex 2 days off,
    a different pay). The OLD pre-scan's distinct verdict — earned
    against the WRONG twin when B was appended first — made A' skip
    every bridge and duplicate B3-A. The rework answers the same 2
    events whichever physical order the rows sit in the table."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-10-01",
         "2026-11-10", 0.50, "", "2026-12-01", "DEZ 2026"),
    ])
    twin = ("PETR4", "Dividendo", 0.50, "2026-11-09", "2026-11-10",
            "2026-12-01")
    inst = ("PETR4", "Dividendo", 0.50, "2026-11-11", "2026-11-12",
            "2027-01-15")
    for order in (["twin", "inst"], ["inst", "twin"]):
        import sqlite3 as sq
        conn = sq.connect(fake_ddm)
        conn.execute("DELETE FROM dividends")
        conn.commit()
        conn.close()
        _rows(fake_ddm, [twin if order[0] == "twin" else inst,
                         inst if order[0] == "twin" else twin])
        evs = _events(tmp_path, monkeypatch, fake_ddm)
        got = [(e["source"], e["ex_date"], e["pay_date"])
               for e in evs if (e.get("rate") or 0) == 0.50]
        # B3-A (with the twin absorbed) + the distinct installment —
        # never a third (the old B-first order answered 3)
        assert got == [("b3", "2026-11-10", "2026-12-01"),
                      ("ddm", "2026-11-12", "2027-01-15")], order


def test_f4_a_payless_twin_still_protects_the_installment(
        tmp_path, monkeypatch, fake_ddm):
    """minimax F4: the agenda ships the twin with NO payment date — the
    old sibling check required a row whose pay equals the B3 twin's pay
    and found none, so the distinct installment was absorbed and
    VANISHED. The reworked evidence accepts the EX-EXACT twin (the
    agenda's own ex == the B3 entitlement anchor) as the proof."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-10-01",
         "2026-11-10", 0.50, "", "2026-12-01", "DEZ 2026"),
    ])
    _rows(fake_ddm, [
        # the twin: same ex, NO pay date
        ("PETR4", "Dividendo", 0.50, "2026-11-09", "2026-11-10", None),
        # the distinct installment: different ex, different pay
        ("PETR4", "Dividendo", 0.50, "2026-11-11", "2026-11-12",
         "2027-01-15"),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    got = [(e["source"], e["pay_date"]) for e in evs
           if (e.get("rate") or 0) == 0.50]
    assert got == [("b3", "2026-12-01"), ("ddm", "2027-01-15")]


def test_adv_a_missing_rate_exact_ex_sibling_still_evidences(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.2] THE ADVERSARIAL A (openai's five-review edge, PINNED —
    the review's instruction: pin before ever touching the rule): a
    sibling with the B3's EXACT ex, a DIFFERENT pay and a MISSING rate
    still counts as twin evidence — the close-rate check reads a
    missing rate as non-contradiction, and the exact ex carries the
    proof.

    THE PINNED AMBIGUITY, named: the sibling is NOT itself a twin (its
    pay 12-20 disagrees with the B3's 12-01 — it would fail the exact
    twin signature as a candidate) and it ships no rate, yet its exact
    ex "proves" the twin exists. Absence of contradiction is being
    read as positive evidence here — the documented edge the review
    flagged; the verdict below is the CURRENT rule's, order-pinned.

    [1.0.0.3] BOTH PHYSICAL ORDERS (the review of 1.0.0.2's finding:
    adversarial B already ran both row orders — the missing-rate
    sibling's evidence claim rides the SAME determinism contract).
    Whichever row sits first in the physical table, the verdict is
    this one — any future tightening of the evidence rule must keep
    both orders' answer."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-10-01",
         "2026-11-10", 0.50, "", "2026-12-01", "DEZ 2026"),
    ])
    sib = ("PETR4", "Dividendo", None, "2026-11-09", "2026-11-10",
           "2026-12-20")
    inst = ("PETR4", "Dividendo", 0.50, "2026-11-11", "2026-11-12",
            "2027-01-15")
    for order in ((sib, inst), (inst, sib)):
        import sqlite3 as sq
        conn = sq.connect(fake_ddm)
        conn.execute("DELETE FROM dividends")
        conn.commit()
        conn.close()
        _rows(fake_ddm, list(order))
        evs = _events(tmp_path, monkeypatch, fake_ddm)
        got = [(e["source"], e["ex_date"], e["pay_date"]) for e in evs
               if (e.get("rate") or 0) == 0.50]
        # B3-A (with the twin absorbed) + the distinct installment —
        # the same answer whichever row sat first in the table
        assert got == [("b3", "2026-11-10", "2026-12-01"),
                       ("ddm", "2026-11-12", "2027-01-15")], order


def test_adv_b_two_distinct_installments_sharing_the_ex_survive(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.2] THE ADVERSARIAL B (openai's five-review edge, PINNED):
    TWO genuinely distinct installments sharing the B3's ex (and
    similar rates, different pays) — each fails the exact twin
    signature (ex equal, pay disagreeing) and each is "proven distinct"
    by the OTHER installment (the sibling scan finds the sibling's
    exact ex + close rate) — both survive alongside the B3 event.

    THE PINNED AMBIGUITY, named: neither sibling is a twin of the B3
    event, yet each counts as evidence that one exists — absence of
    contradiction, not positive evidence. The SAFE verdict (nothing is
    double-counted; the B3 row keeps its own pay) is pinned in BOTH
    physical orders — any future tightening of the evidence rule must
    keep this exact answer."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-10-01",
         "2026-11-10", 0.50, "", "2026-12-01", "DEZ 2026"),
    ])
    i1 = ("PETR4", "Dividendo", 0.50, "2026-11-11", "2026-11-10",
          "2026-12-15")
    i2 = ("PETR4", "Dividendo", 0.505, "2026-11-12", "2026-11-10",
          "2026-12-20")
    for order in ((i1, i2), (i2, i1)):
        import sqlite3 as sq
        conn = sq.connect(fake_ddm)
        conn.execute("DELETE FROM dividends")
        conn.commit()
        conn.close()
        _rows(fake_ddm, list(order))
        evs = _events(tmp_path, monkeypatch, fake_ddm)
        got = sorted((e["source"], e["ex_date"], e["pay_date"])
                     for e in evs
                     if e["type_key"] == "div"
                     and (e.get("rate") or 0) in (0.50, 0.505))
        # B3-A (its own pay) + BOTH distinct installments — never a
        # fourth, never an absorption (the B3 row keeps 12-01)
        assert got == [("b3", "2026-11-10", "2026-12-01"),
                       ("ddm", "2026-11-10", "2026-12-15"),
                       ("ddm", "2026-11-10", "2026-12-20")], order


def test_p1_6_the_b3_row_gains_the_agendas_payment_date(
        tmp_path, monkeypatch, fake_ddm):
    """minimax P1-6: a B3 twin with NO payment date used to absorb the
    DDM twin and silently LOSE the agenda's real pay date (the event
    read announced-but-unscheduled). The back-fill lands the pay (+
    the disclosure remark) on the B3 row."""
    _seed_b3_events(tmp_path, monkeypatch, [
        # B3 knows the event — payment_date EMPTY (null until scheduled)
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-10-01",
         "2026-11-10", 0.50, "", None, "DEZ 2026"),
    ])
    _rows(fake_ddm, [
        # the agenda twin: the same declaration WITH the pay date
        ("PETR4", "Dividendo", 0.50, "2026-11-09", "2026-11-10",
         "2026-12-15"),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    b3 = [e for e in evs if e["source"] == "b3"
          and (e.get("rate") or 0) == 0.50]
    assert len(b3) == 1
    assert b3[0]["pay_date"] == "2026-12-15"
    assert b3[0]["pagamento"] == "2026-12-15"
    assert "pagamento: Dados de Mercado" in (b3[0]["remarks"] or "")
    # and the one event is ALL that exists (the twin merged, not doubled)
    assert len([e for e in evs if (e.get("rate") or 0) == 0.50]) == 1


def test_p1_4_the_hijack_row_is_not_sibling_evidence(
        tmp_path, monkeypatch, fake_ddm):
    """minimax P1-4: an UNRELATED same-type row that merely shares the
    B3 twin's payment date (its own ex is a month away, its rate 4x
    off) used to hijack the sibling check and flip the TRUE twin into
    a 'distinct' event — the B3 declaration counted TWICE. The
    reworked evidence demands a close rate and no ex contradiction."""
    _seed_b3_events(tmp_path, monkeypatch, [
        ("PETR4", "DIVIDENDO", "BRPETRACNPR6", "2026-07-01",
         "2026-08-04", 0.40, "", "2026-08-30", "AGO 2026"),
    ])
    _rows(fake_ddm, [
        # the TRUE twin: same ex, pay a day off (convention drift)
        ("PETR4", "Dividendo", 0.40, "2026-08-04", "2026-08-04",
         "2026-08-29"),
        # the unrelated row: shares the B3 PAY date, ex 33 days away,
        # rate 4x off — NOT twin evidence
        ("PETR4", "Dividendo", 0.10, "2026-07-02", "2026-07-02",
         "2026-08-30"),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    twins = [e for e in evs if (e.get("rate") or 0) == 0.40]
    # the twin MERGED into the B3 row (no duplicate), the unrelated
    # declaration survives as its own event
    assert len(twins) == 1 and twins[0]["source"] == "b3"
    assert [e for e in evs if (e.get("rate") or 0) == 0.10]


def test_openai_the_missing_ex_never_manufactures_a_disagreement(
        tmp_path, monkeypatch, fake_ddm):
    """openai P2 (the missing-ex case): an existing DDM row with NO ex
    and a pay date; the old guard read its ``event_date`` fallback (the
    PAY) as an ex and compared the candidate's real ex against it —
    a manufactured disagreement split one declaration into two. The
    per-field reads compare ex↔ex only."""
    _seed_b3_events(tmp_path, monkeypatch, [])
    _rows(fake_ddm, [
        # row 1: no ex, pay 08-30, com 07-01
        ("PETR4", "Dividendo", 0.30, "2026-07-01", None, "2026-08-30"),
        # row 2: THE SAME declaration, richer — ex 08-04 (the com's
        # own ex), same pay 08-30, com 07-03
        ("PETR4", "Dividendo", 0.30, "2026-07-03", "2026-08-04",
         "2026-08-30"),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    got = [e for e in evs if e["source"] == "ddm"
           and e["data_com"] in ("2026-07-01", "2026-07-03")]
    # ONE declaration — never two
    assert len(got) == 1
    # the surviving row owns BOTH halves (the back-fill: the poorer
    # row's shape gains the richer's ex)
    assert got[0]["pay_date"] == "2026-08-30"
    assert got[0]["ex_date"] == "2026-08-04"


def test_p2_15_the_ddm_ddm_merge_backfills_the_pay(
        tmp_path, monkeypatch, fake_ddm):
    """minimax P2-15 (first-vs-last asymmetry): the poorer DDM row (no
    pay) appended first used to keep its shape and LOSE the richer
    twin's payment date. The back-fill keeps every field the
    declaration actually owns."""
    _seed_b3_events(tmp_path, monkeypatch, [])
    _rows(fake_ddm, [
        ("PETR4", "Dividendo", 0.20, "2026-04-01", "2026-04-02", None),
        ("PETR4", "Dividendo", 0.20, "2026-04-03", "2026-04-02",
         "2026-05-10"),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    got = [e for e in evs if e["source"] == "ddm"
           and (e.get("rate") or 0) == 0.20]
    assert len(got) == 1
    assert got[0]["pay_date"] == "2026-05-10"


def test_a_record_date_only_ddm_declaration_survives_a_richer_twin(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.26] openai's P2 on the v2.2.2.6 round — the regression
    pair named in the review: an existing DDM declaration with com +
    ex + pay (03-01 · 03-02 · 03-20) and a SECOND DDM declaration of
    the same type/rate that ships ONLY its record date (03-03). The
    03-03 row passed every distinct-event guard (it has neither an ex
    nor a pay to disagree with) and near-com + close rate classified
    it as the same declaration — silently eaten, even though
    [v2.2.2.4] F2 had just made record-date-only rows valid events.
    The com bridge stays the identity for the BOTH-com-only pair (the
    pinned rule one test below); against a scheduled row the com-only
    candidate now survives — pinned in BOTH physical orders."""
    _seed_b3_events(tmp_path, monkeypatch, [])
    rich = ("PETR4", "Dividendo", 0.40, "2027-03-01", "2027-03-02",
            "2027-03-20")
    comonly = ("PETR4", "Dividendo", 0.40, "2027-03-03", None, None)
    for order in ((rich, comonly), (comonly, rich)):
        import sqlite3 as sq
        conn = sq.connect(fake_ddm)
        conn.execute("DELETE FROM dividends")
        conn.commit()
        conn.close()
        _rows(fake_ddm, list(order))
        evs = _events(tmp_path, monkeypatch, fake_ddm)
        got = [e for e in evs if e["source"] == "ddm"
               and (e.get("rate") or 0) == 0.40]
        # BOTH declarations answer — the record-date-only row is its
        # own event (event_date falls back to its com, ex stays honest)
        assert len(got) == 2, order
        by_key = {(e.get("pay_date") or "", e["event_date"]) for e in got}
        assert ("2027-03-20", "2027-03-02") in by_key, order
        assert ("", "2027-03-03") in by_key, order


def test_the_record_date_only_guard_is_symmetric_the_mirror_pair(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.27] claude 2's mirrored repro of openai's P2 — the
    1.0.0.26 guard only covered ONE direction: a com-only CANDIDATE
    arriving against a scheduled ANCHOR. The mirror: the com-only row
    carries the EARLIER record date, so ORDER BY record_date makes IT
    the anchor first, and the SCHEDULED row then arrived as the
    candidate and merged on the near-com bridge — one declaration
    lost all the same (event_date 03-01, pay 03-20, the com-only row
    gone). The symmetric rule answers TWO events here, and the
    original 1.0.0.26 pin (the test above) keeps holding — the
    protection covers both orders now (openai: "preserve both,
    irrespective of which one is the candidate")."""
    _seed_b3_events(tmp_path, monkeypatch, [])
    comonly = ("PETR4", "Dividendo", 0.40, "2027-03-01", None, None)
    rich = ("PETR4", "Dividendo", 0.40, "2027-03-03", "2027-03-04",
            "2027-03-20")
    for order in ((comonly, rich), (rich, comonly)):
        import sqlite3 as sq
        conn = sq.connect(fake_ddm)
        conn.execute("DELETE FROM dividends")
        conn.commit()
        conn.close()
        _rows(fake_ddm, list(order))
        evs = _events(tmp_path, monkeypatch, fake_ddm)
        got = [e for e in evs if e["source"] == "ddm"
               and (e.get("rate") or 0) == 0.40]
        # BOTH declarations answer in BOTH orders — the read's
        # ORDER BY record_date makes the com-only row the anchor, and
        # the scheduled row survives as its own event against it
        assert len(got) == 2, order
        by_key = {(e.get("pay_date") or "", e["event_date"]) for e in got}
        assert ("", "2027-03-01") in by_key, order
        assert ("2027-03-20", "2027-03-04") in by_key, order


def test_both_com_only_ddm_rows_stay_two_events_now(
        tmp_path, monkeypatch, fake_ddm):
    """[1.0.0.26 → 1.0.0.27] the companion pin REVERSED (the [1.0.0.0]
    pinned identity the 1.0.0.26 round kept — claude 1's P3 killed it):
    two com-ONLY DDM rows with near coms and no scheduled dates at all
    stay TWO events — the source's own PK (ticker, record_date, tipo)
    says two different record dates are two declarations, and the
    5-day com bridge alone must not collapse them (the old rule ate a
    real second filing a few days apart with a close rate; without a
    supersession signal the conservative verdict keeps both)."""
    _seed_b3_events(tmp_path, monkeypatch, [])
    _rows(fake_ddm, [
        ("PETR4", "Dividendo", 0.10, "2027-03-01", None, None),
        ("PETR4", "Dividendo", 0.10, "2027-03-04", None, None),
    ])
    evs = _events(tmp_path, monkeypatch, fake_ddm)
    got = [e for e in evs if e["source"] == "ddm"
           and (e.get("rate") or 0) == 0.10]
    assert len(got) == 2
    assert sorted(e["event_date"] for e in got) == [
        "2027-03-01", "2027-03-04"]


def test_the_live_ddm_agenda_has_no_near_com_equal_rate_republications():
    """[1.0.0.28] THE 1.0.0.27 REVERSAL, MEASURED ON THE LIVE AGENDA
    (deepseek's P2-2 + z.ai's P2-2 on the 1.0.0.27 round, both marked
    "verify with the data"): the both-com-only com bridge is now the
    identity ONLY on equal com dates, and the source's own PK
    (ticker, record_date, tipo) makes every PK-legal pair carry
    DIFFERENT record dates — so a republication with a corrected com
    (one declaration, two rows) lands as TWO events and the TTM
    DPA/yield would count it twice. Whether that double-count is REAL
    is a question only the synced agenda can answer: this §16 pin
    counts the pairs it would affect — same ticker AND tipo, |Δ
    record_date| ≤ 5 days, EQUAL per-share rate, both rows com-only
    (no ex_date and no payment_date) — and asserts ZERO.

    Zero → the reversal is harmless on the real data and stays (the
    conservative verdict keeps both rows; the evidence is this pin).
    Non-zero → the failure message lists the pairs: 1.0.0.29 must
    decide (restore a rate-equal near-com merge for the com-only leg,
    or accept the double-count with the disclosure) — the count is the
    decision's evidence. Fresh clones skip (no dividends.db), the §16
    contract."""
    import sqlite3
    from datetime import date as _d, timedelta as _td
    from data_sources.ddm.dividends.catalog import db_path as _ddm_db
    _p = _ddm_db()
    if not _p.exists():
        pytest.skip("dividends.db real ausente — o contrato CI §16: "
                    "o pin roda na máquina sincronizada")
    conn = sqlite3.connect(f"file:{_p}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT ticker, tipo, value, record_date FROM dividends "
            "WHERE (ex_date IS NULL OR ex_date = '') "
            "AND (payment_date IS NULL OR payment_date = '') "
            "ORDER BY ticker, tipo, record_date").fetchall()
    finally:
        conn.close()
    pairs: list[tuple] = []
    # [1.0.0.30] THE VACUOUS-PASS GUARDS (claude 1's P3 · deepseek's
    # P3-5 · openai's Q8 — the 1.0.0.29 skip-on-missing-rate could
    # answer the republication question with ZERO compared pairs, a
    # silent pass): the pin now counts what it could COMPARE. Zero
    # near-com candidate pairs at all → a VISIBLE skip (the agenda
    # genuinely carries nothing to ask). Candidates present but every
    # pair rate-missing → a LOUD failure (the dataset regressed into
    # unanswerable — that is a coverage bug, not a clean verdict).
    _candidates = 0
    _skipped_missing = 0
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if b[0] != a[0] or b[1] != a[1]:
                break               # sorted — a mismatch ends a's block
            try:
                delta = abs((_d.fromisoformat(str(b[3])[:10])
                             - _d.fromisoformat(str(a[3])[:10])).days)
            except ValueError:
                continue
            if delta == 0 or delta > 5:
                continue            # same PK row or plainly distinct
            _candidates += 1
            # [1.0.0.29] openai's P3-4 on 1.0.0.28 — a MISSING rate is
            # not evidence of EQUAL rates: the old predicate counted a
            # pair when either side's value was None, failing the §16
            # pin for records that cannot establish a rate-equivalent
            # republication at all. Pairs with either rate missing are
            # SKIPPED now (outside the count, never a false positive);
            # the tolerance stays explicit — 0,5 mil absolute or 2%
            # relative, whichever is larger.
            if a[2] is None or b[2] is None:
                _skipped_missing += 1
                continue
            if abs(float(a[2]) - float(b[2])) \
                    <= max(0.0005, abs(float(a[2])) * 0.02):
                pairs.append((a[0], a[1], str(a[3])[:10], str(b[3])[:10],
                              a[2]))
    if _candidates == 0:
        pytest.skip(
            f"o agenda DDM sincronizado não carrega NENHUM par near-com "
            f"com-only (0 candidatos, {len(rows)} linhas com-only) — a "
            f"pergunta da republicação não tem com o que responder "
            f"neste conjunto; o pin volta a correr quando o agenda "
            f"ganhar pares")
    assert _candidates - _skipped_missing >= 1, (
        f"{_candidates} par(es) near-com com-only encontrados e TODOS "
        f"sem rate comparável (value NULL) — o pin não pode responder "
        f"a pergunta da republicação sobre um conjunto sem rates: "
        f"verifique a sincronização DDM (as linhas chegam sem value)")
    assert not pairs, (
        f"o merge com-only revertido encontra {len(pairs)} par(es) de "
        f"republicação provável no agenda DDM (mesmo ticker+tipo, "
        f"com a ≤5 dias, rate igual, ambos com-only) que o TTM "
        f"contaria DUAS vezes: {pairs[:8]}{'…' if len(pairs) > 8 else ''} "
        f"— a 1.0.0.29 deve decidir (restaurar o merge rate-equal "
        f"para o com-only, ou aceitar e divulgar o duplo) "
        f"[{_candidates - _skipped_missing} pares comparados, "
        f"{_skipped_missing} sem rate]")


# ── [1.0.0.47] THE BATCHED CANONICAL WALK — its own pins ─────────────────────

def test_the_batched_walk_answers_the_single_walk(div_root):
    """[1.0.0.47] THE EQUIVALENCE PIN — build_canonical_events_many is
    the SAME pipeline the single-ticker walk owns: for every ticker in
    the set (dual-class B3 rows + DDM rows + a name with no data), the
    batch's answer is byte-equal to the single walk's answer (the same
    group resolution, the same ISIN lane, the same merge, the same
    sort). A drift between the two doors is a fabricated difference in
    what the Painel shows versus what the company page shows."""
    from skills.cvm.calculations.engines.dividends import (
        build_canonical_events, build_canonical_events_many)
    names = ["PETR4", "VALE3", "NODATA4"]
    many = build_canonical_events_many(names)
    assert set(many.keys()) == set(names)
    for tk in names:
        assert many[tk] == build_canonical_events(tk), (
            f"a leitura em lote divergiu da leitura única em {tk}")


def test_the_batch_walk_rides_one_round_trip_per_catalog(
        div_root, monkeypatch):
    """[1.0.0.47] THE PERFORMANCE CONTRACT, pinned: the batched walk
    opens each catalog ONCE for the whole set — the per-ticker 3-leg
    walk (dividends + cotahist-ISIN + DDM per name, the cold painel's
    22-30s cards over the external DB) is gone. A connect counter
    proves it; more than one open per catalog fails the pin."""
    import data_sources.b3.dividends.catalog as b3cat
    import data_sources.ddm.dividends.catalog as ddmcat
    import data_sources.b3.cotahist.catalog as cotcat
    from skills.cvm.calculations.engines import dividends as eng
    # the ISIN cache is per-process: clear it so the batch truly walks
    monkeypatch.setattr(eng, "_ISIN_CACHE", {}, raising=True)
    opens = {"b3": 0, "cot": 0, "ddm": 0}

    def _wrap(mod, key, label):
        _orig = mod.connect

        def _connect(read_only=True):
            opens[key] += 1
            return _orig(read_only=read_only)
        monkeypatch.setattr(mod, "connect", _connect, raising=True)

    _wrap(b3cat, "b3", "dividends")
    _wrap(cotcat, "cot", "cotahist")
    _wrap(ddmcat, "ddm", "ddm")
    from skills.cvm.calculations.engines.dividends import (
        build_canonical_events_many)
    many = build_canonical_events_many(
        ["PETR4", "VALE3", "OUTRA4", "MAIS3"])
    assert many, "o lote respondeu vazio sobre um db semeado"
    # ONE open per catalog for the whole set — the batch contract
    assert opens["b3"] == 1, opens
    assert opens["cot"] == 1, opens
    assert opens["ddm"] == 1, opens
    # the second batch re-opens NOTHING (the ISIN cache serves the
    # whole leg-2; the dividends/ddm legs are the walk's own reads)
    before = dict(opens)
    build_canonical_events_many(["PETR4", "VALE3", "OUTRA4", "MAIS3"])
    assert opens["cot"] == before["cot"], (
        "a segunda leitura re-abriu o cotahist — o cache de ISIN "
        "não está servindo (a perna ISIN é o custo por ticker que o "
        "lote devia ter aposentado)")


def test_events_for_many_fills_the_single_ticker_cache(div_root):
    """[1.0.0.47] THE CACHE-SHARE PIN — a ticker the batch answered is
    warm for every single-ticker read (the painel's warm pass and the
    💼 ledger leg share one family; a company page read right after
    the painel must not re-pay the walk)."""
    from webui.services.empresa.proventos import ProventosService
    svc = ProventosService()
    calls = {"n": 0}
    _orig = svc._fetch_events_many

    def _counting(tickers, with_prices=False):
        calls["n"] += 1
        return _orig(tickers, with_prices=with_prices)
    svc._fetch_events_many = _counting
    many = svc.events_for_many(["PETR4", "VALE3"], offline=True,
                               with_prices=False)
    assert calls["n"] == 1
    # the single read serves from the cache the batch filled — no
    # second walk
    single = svc.events_for("PETR4", offline=True, with_prices=False)
    assert calls["n"] == 1, (
        "a leitura única re-pagou o lote — o cache por ticker que o "
        "batch promete compartilhar não está sendo servido")
    assert single == many["PETR4"]


def test_the_isin_cache_serves_the_second_read(div_root, monkeypatch):
    """[1.0.0.47] THE ISIN CACHE PIN — the ticker's ISIN is stable; the
    second _ticker_isin call never re-opens cotahist (the cold walk
    paid one cotahist read per held ticker per card family)."""
    import data_sources.b3.cotahist.catalog as cotcat
    from skills.cvm.calculations.engines import dividends as eng
    monkeypatch.setattr(eng, "_ISIN_CACHE", {}, raising=True)
    opens = {"n": 0}
    _orig = cotcat.connect

    def _connect(read_only=True):
        opens["n"] += 1
        return _orig(read_only=read_only)
    monkeypatch.setattr(cotcat, "connect", _connect, raising=True)
    eng._ticker_isin("PETR4")
    eng._ticker_isin("PETR4")
    eng._ticker_isin("PETR4")
    assert opens["n"] == 1, (
        f"_ticker_isin abriu o cotahist {opens['n']}× para o mesmo "
        "ticker — o cache de ISIN não está servindo")

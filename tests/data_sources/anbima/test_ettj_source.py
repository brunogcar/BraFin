"""tests/data_sources/anbima/test_ettj_source.py — [1.0.0.40] the
ANBIMA ETTJ family's own pins.

The CSV fixture below is VERBATIM from the real endpoint (read live
24/12/2026 through the same POST the fetcher makes — the sandbox can
reach anbima.com.br directly, no WAF): the dated Nelson-Siegel
header, the two NS rows, the main vertices table (PT-BR thousands on
the vertex days — "1.008" is 1008 dias úteis), the Circular 3.361
pref table with the short vertices, and the per-bond error section
the parser must IGNORE.
"""
from __future__ import annotations

import pytest

from data_sources.anbima.fetcher import parse_ettj_csv

# verbatim from the real endpoint (the whole structural skeleton; the
# vertices trimmed but every SHAPE kept: thousands dots, scientific
# notation, the empty long-maturity cells, the two tables, the errors)
_CSV = (
    "24/12/2026;Beta 1;Beta 2;Beta 3;Beta 4;Lambda 1;Lambda 2\r\n"
    "PREFIXADOS;0,126288818443822;1,17135361206621E-02;"
    "-2,84424819569541E-02;5,71515594092545E-02;0,714450569904508;"
    "0,240607957951122\r\n"
    "IPCA;7,01145871439961E-02;-7,48344501460107E-02;"
    "7,04356656343321E-02;1,22561383281594E-02;1,59463056489713;"
    "0,259922526513443\r\n"
    "\r\n"
    "ETTJ Infla\xe7\xe3o Implicita (IPCA)\r\n"
    "Vertices;ETTJ IPCA;ETTJ PREF;Infla\xe7\xe3o Impl\xedcita\r\n"
    "126;3,6079;13,5294;9,5760\r\n"
    "252;5,4960;13,4122;7,5037\r\n"
    "882;7,2177;13,6490;5,9983\r\n"
    "1.008;7,2593;13,7274;6,0303\r\n"
    "2.268;7,3360;14,0547;\r\n"          # implicita empty at the long end
    "2.520;7,3292;;\r\n"                 # only IPCA published
    "8.316;7,1457;;\r\n"
    "\r\n"
    "PREFIXADOS (CIRCULAR 3.361)\r\n"
    "Vertices;Taxa (%a.a.)\r\n"
    "21;13,7412\r\n"
    "42;13,6882\r\n"
    "126;13,5294\r\n"                    # same value as the main table
    "\r\n"
    "Erro T\xedtulo a T\xedtulo\r\n"
    "Titulo;SELIC;Vencimento;Erro (%a.a.)\r\n"
    "LTN;100000;01/04/2027;0,1061\r\n"
    "NTN-B;760199;15/05/2027;0,1807\r\n"
)


def _parse():
    return parse_ettj_csv(_CSV, "2026-12-24")


def test_the_three_curves_parse_with_all_shapes():
    p = _parse()
    obs = p["observations"]
    by_curve: dict[str, dict[int, float]] = {}
    for o in obs:
        by_curve.setdefault(o["curve"], {})[o["vertex_days"]] = o["rate"]

    # the main table's three curves
    assert by_curve["ipca"][126] == 3.6079
    assert by_curve["pref"][252] == 13.4122
    assert by_curve["implicita"][126] == 9.576

    # PT-BR thousands on the vertex days: "1.008" IS 1008
    assert 1008 in by_curve["pref"]
    assert by_curve["ipca"][2520] == 7.3292
    assert by_curve["ipca"][8316] == 7.1457

    # the empty long-end cells never become observations
    assert 2520 not in by_curve["pref"]
    assert 2268 not in by_curve["implicita"]

    # the Circular 3.361 table MERGES into pref (the shared vertices
    # agree; the short ones add)
    assert by_curve["pref"][21] == 13.7412
    assert by_curve["pref"][42] == 13.6882
    assert by_curve["pref"][126] == 13.5294   # the merged value holds


def test_the_nelson_siegel_parameters_parse():
    p = _parse()
    ns = {r["curve"]: r for r in p["ns_params"]}
    assert set(ns) == {"pref", "ipca"}
    assert ns["pref"]["beta_1"] == pytest.approx(0.126288818443822)
    # scientific notation with PT-BR comma decimal
    assert ns["pref"]["beta_2"] == pytest.approx(0.0117135361206621)
    assert ns["ipca"]["lambda_1"] == pytest.approx(1.59463056489713)


def test_the_bond_error_section_is_never_stored():
    """LTN/NTN-B fit errors ride the same CSV — the parser leaves them
    alone (member-grade detail, not charted)."""
    p = _parse()
    assert all(o["vertex_days"] <= 8316 for o in p["observations"])
    assert not any("LTN" in str(o) for o in p["observations"])


# ── the business-day ladder ────────────────────────────────────────

class _FakeResponse:
    def __init__(self, status_code: int, body: str):
        self.status_code = status_code
        self.content = body.encode("iso-8859-1")


def test_the_ladder_walks_back_to_the_published_date(monkeypatch):
    """The endpoint answers an EMPTY 200 for unpublished dates — the
    fetch walks back one business day at a time (max 7) until a
    non-empty body: a Monday sync lands Friday's curve."""
    from datetime import date
    from data_sources.anbima import fetcher as fe

    calls: list[str] = []

    def fake_post(url, data=None, timeout=None, headers=None):
        calls.append(data["Dt_Ref"])
        if len(calls) == 1:
            return _FakeResponse(200, "")      # today: not published
        return _FakeResponse(200, _CSV)

    monkeypatch.setattr(fe.httpx, "post", fake_post)
    res = fe.fetch_ettj_csv(ref=date(2026, 12, 21))
    assert res["status"] == "ok"
    assert res["ref_date"] == "2026-12-18"    # the Friday
    assert len(calls) == 2                    # exactly one walk-back


def test_the_ladder_gives_up_after_seven(monkeypatch):
    from datetime import date
    from data_sources.anbima import fetcher as fe

    monkeypatch.setattr(
        fe.httpx, "post",
        lambda url, data=None, timeout=None, headers=None:
            _FakeResponse(200, ""))
    res = fe.fetch_ettj_csv(ref=date(2026, 12, 21))
    assert res["status"] == "error"
    assert "Nenhum ETTJ" in res["error"]


def test_escolha_2_rides_the_post(monkeypatch):
    """The form's own radio choice — the SAME POST without it answers
    an empty body (verified live: 23/12 answered 0 bytes until
    escolha=2 joined)."""
    from datetime import date
    from data_sources.anbima import fetcher as fe

    seen: dict = {}

    def fake_post(url, data=None, timeout=None, headers=None):
        seen.update(data or {})
        return _FakeResponse(200, _CSV)

    monkeypatch.setattr(fe.httpx, "post", fake_post)
    assert fe.fetch_ettj_csv(ref=date(2026, 12, 24))["status"] == "ok"
    assert seen["escolha"] == "2"
    assert seen["Idioma"] == "PT"
    assert seen["saida"] == "csv"
    assert seen["Dt_Ref"] == "24/12/2026"


# ── the sync + the query layer ─────────────────────────────────────

def test_sync_and_the_family_snapshot(tmp_path, monkeypatch):
    """The full path: sync → ettj.db → the Curvas family's snapshot
    (the newest date, with delta_pb against the date before it)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)

    from data_sources.anbima import sync_engine as se
    from data_sources.anbima.fetcher import parse_ettj_csv

    # two dates: yesterday's curve, then today's (the delta reads it)
    csv_prev = _CSV.replace(
        "126;3,6079;13,5294;9,5760", "126;3,5000;13,4000;9,5000")

    def _fake_fetch(ref=None):
        return {"status": "ok", "csv": _CSV, "ref_date": "2026-12-24"}

    monkeypatch.setattr(se, "fetch_ettj_csv", _fake_fetch)
    assert se.sync_all()["status"] == "ok"
    # land yesterday's curve under its own date, then re-run today's
    monkeypatch.setattr(
        se, "fetch_ettj_csv",
        lambda ref=None: {"status": "ok", "csv": csv_prev,
                          "ref_date": "2026-12-23"})
    assert se.sync_all()["status"] == "ok"
    monkeypatch.setattr(se, "fetch_ettj_csv", _fake_fetch)
    assert se.sync_all()["status"] == "ok"      # idempotent upsert

    from data_sources.anbima.query_engine import family_snapshot
    snap = family_snapshot("pref", dates=1)
    assert snap["status"] == "ok"
    assert [c["ref_date"] for c in snap["curves"]] == ["2026-12-24"]
    obs = snap["curves"][0]["observations"]
    by_days = {o["vertex_days"]: o for o in obs}
    # the 6-month vertex — the fixture's changed one — + its delta
    assert by_days[126]["rate"] == 13.5294
    assert by_days[126]["prev_rate"] == 13.4000
    assert by_days[126]["delta_pb"] == 13.0    # (13.5294−13.4000)×100
    # the untouched vertex carries its own prev too
    assert by_days[252]["prev_rate"] == 13.4122


def test_the_zero_parse_verdict_is_an_error(tmp_path, monkeypatch):
    """A 200 whose body parses to nothing is an ERROR (the format
    changed), never 'ok with 0 rows' — the DDM family's own honesty,
    at birth."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from data_sources.anbima import sync_engine as se

    monkeypatch.setattr(
        se, "fetch_ettj_csv",
        lambda ref=None: {"status": "ok", "csv": "corpo estranho",
                          "ref_date": "2026-12-24"})
    res = se.sync_all()
    assert res["status"] == "error"
    assert "0 observações" in res["error"]


# ── [1.0.0.41] the review battery ──────────────────────────────────

def test_the_circular_section_reset_on_a_reordered_layout():
    """[1.0.0.41] z.ai P2-1 + deepseek P3-2, RAN its repro: with the
    Circular 3.361 section BEFORE the main table, the sticky
    _in_circular flag classified the main "Vertices" header as
    circular too — the main table's IPCA column was stored as
    curve=pref. The flag is CONSUMED by the header it classifies; a
    reordered layout now answers both tables correctly."""
    from data_sources.anbima.fetcher import parse_ettj_csv
    csv = (
        "24/12/2026;Beta 1;Beta 2;Beta 3;Beta 4;Lambda 1;Lambda 2\r\n"
        "PREFIXADOS;0,12;0,01;-0,02;0,05;0,71;0,24\r\n"
        "IPCA;0,07;-0,07;0,07;0,01;1,59;0,25\r\n"
        "\r\n"
        "PREFIXADOS (CIRCULAR 3.361)\r\n"       # FIRST — the reorder
        "Vertices;Taxa (%a.a.)\r\n"
        "21;13,7412\r\n"
        "42;13,6882\r\n"
        "\r\n"
        "Vertices;ETTJ IPCA;ETTJ PREF;Infla\xe7\xe3o Impl\xedcita\r\n"
        "126;3,6079;13,5294;9,5760\r\n"
        "252;5,4960;13,4122;7,5037\r\n")
    p = parse_ettj_csv(csv, "2026-12-24")
    by_curve: dict[str, dict[int, float]] = {}
    for o in p["observations"]:
        by_curve.setdefault(o["curve"], {})[o["vertex_days"]] = o["rate"]
    # the circular table's short vertices are pref (OR IGNORE fill)
    assert by_curve["pref"][21] == 13.7412
    assert by_curve["pref"][42] == 13.6882
    # THE REORDER CASE: the main table's columns land on the right
    # curves — ipca's 126 is NOT pref's
    assert by_curve["ipca"][126] == 3.6079
    assert by_curve["pref"][126] == 13.5294
    assert by_curve["implicita"][126] == 9.576


def test_the_circular_heading_with_no_blank_line_arms():
    """[1.0.0.42] z.ai's P2-1 residual, RAN on the 41 tree: the flag
    could only arm OUTSIDE a vertices section, so a circular heading
    landing DIRECTLY after a main-table row (no blank line) ended
    the section WITHOUT arming — the following Vertices header
    classified MAIN and the circular pref rates landed on the IPCA
    curve (ipca@126 = 99.9999 replacing 3.6079, pref@21 vanishing).
    The section-ending branch arms the flag too now."""
    from data_sources.anbima.fetcher import parse_ettj_csv
    csv = (
        "24/12/2026;Beta 1;Beta 2;Beta 3;Beta 4;Lambda 1;Lambda 2\r\n"
        "PREFIXADOS;0,12;0,01;-0,02;0,05;0,71;0,24\r\n"
        "IPCA;0,07;-0,07;0,07;0,01;1,59;0,25\r\n"
        "\r\n"
        "Vertices;ETTJ IPCA;ETTJ PREF;Infla\xe7\xe3o Impl\xedcita\r\n"
        "126;3,6079;13,5294;9,5760\r\n"
        # NO blank line — the circular heading lands right on the
        # main table's last row (the 42-shape z.ai repro'd)
        "PREFIXADOS (CIRCULAR 3.361)\r\n"
        "Vertices;Taxa (%a.a.)\r\n"
        "21;13,7412\r\n"
        "126;99,9999\r\n")
    p = parse_ettj_csv(csv, "2026-12-24")
    by_curve: dict[str, dict[int, float]] = {}
    for o in p["observations"]:
        by_curve.setdefault(o["curve"], {})[o["vertex_days"]] = o["rate"]
    # the circular table stays PREF (from_circular rows — the sync's
    # OR IGNORE only fills short vertices): 21 lands on PREF, and
    # the corrupted shape (ipca@126 = 99.9999) is gone
    assert by_curve["pref"][21] == 13.7412
    assert by_curve["ipca"][126] == 3.6079
    assert by_curve["ipca"].get(21) is None
    # the shared vertex carries BOTH rows, the circular one MARKED —
    # the sync's OR IGNORE keeps the main table's 13.5294
    both = [o for o in p["observations"]
            if o["curve"] == "pref" and o["vertex_days"] == 126]
    assert {o["rate"] for o in both} == {13.5294, 99.9999}
    assert (all(o.get("from_circular") for o in both
                if o["rate"] == 99.9999)), both


def test_the_scientific_dot_mantissa_parses():
    """[1.0.0.41] deepseek P3-1: a dot-mantissa scientific form
    ('1.2E-03') used to lose its dot ('12E-03' = 0.012 — 10× high).
    The E-form parses its mantissa directly."""
    from data_sources.anbima.fetcher import _br_number
    assert _br_number("1.2E-03") == pytest.approx(0.0012)
    assert _br_number("1,17E-02") == pytest.approx(0.0117)
    assert _br_number("1.582,35") == pytest.approx(1582.35)


def test_the_anchor_is_the_brasilia_day(monkeypatch):
    """[1.0.0.41] deepseek P2-4: the ladder's start is the BRASÍLIA
    day (a UTC host used to ask for "tomorrow" after 21:00 BRT — an
    empty ladder hop at best, the wrong ref_date at worst)."""
    import data_sources.anbima.fetcher as fe

    calls: list[str] = []

    class _Resp:
        status_code = 200

        def __init__(self, body):
            self.content = body.encode("iso-8859-1")

    def fake_post(url, data=None, timeout=None, headers=None):
        calls.append(data["Dt_Ref"])
        return _Resp(_CSV if len(calls) > 1 else "")

    monkeypatch.setattr(fe.httpx, "post", fake_post)
    monkeypatch.setattr(
        "data_sources.b3._br_date.br_today",
        lambda: "2026-12-26", raising=True)     # the pinned BRT day
    res = fe.fetch_ettj_csv()
    assert res["status"] == "ok"
    assert calls[0] == "26/12/2026"            # the BRASÍLIA day, not
    # the host's

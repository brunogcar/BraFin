"""tests/webui/test_book_audit.py — [1.0.0.37 → 1.0.0.38] THE ONE-TICKER
AUDIT'S OWN CONTRACT (the user's GARE12 follow-up: "it was never on my
watch list or in my positions, thats why i said odd" — and then the
1.0.0.38 follow-up: "why im trying to fetch that ticker, since its not
on my carteiras, not in my favoritos?").

The origin ECHO names the FAMILY that feeds the live-walk; the audit
answers with the ROWS — which account holds what qty, which ⭐ row,
which alert (op · price · created_at). A replay residue (a
0.0003-share dust position) and a forgotten price alert are the two
shapes the bare family label could not tell apart. [1.0.0.38] the
PAINEL's own pools join the answer — the 📊 ticker cards setting is a
walk source that is neither carteiras nor favoritos, and the CLI's
subprocess leg pins the hermeticity knob the Windows run proved
missing: the user's own .env (WEBUI_DATA_ROOT set) stomped the test's
env var inside the child — BRAFIN_NO_DOTENV is the child's own truth.
"""
from __future__ import annotations

import subprocess
import sys

import pytest
from pathlib import Path

from tests.webui.conftest import _seed, _tx

REPO = Path(__file__).resolve().parents[2]


def test_explain_book_names_every_row_that_feeds_the_walk(svc):
    """[1.0.0.37] THE AUDIT ITSELF: a held position, a ⭐ watch row and
    an alert each ride their OWN row in the answer, the origins label
    carries the qty/op detail, and the dust position names its
    quantity (a bare 'posição aberta' hid a 0.0003-share residue)."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="GARE12", quantity=0.0003,
               price=10.0)["ok"]
    assert svc.add_watch({"ticker": "VALE3"})["ok"]
    res = svc.add_alert({"ticker": "GARE12", "op": "above",
                         "price": 100.0, "note": "diluição?"})
    assert res.get("ok"), res
    info = svc.explain_book("gare12")
    assert info["ticker"] == "GARE12"
    assert info["in_book"] is True
    # the position row — DUST named in the row and in the origin
    assert len(info["positions"]) == 1
    assert abs(info["positions"][0]["qty"] - 0.0003) < 1e-9
    assert info["positions"][0]["still_open"] is True
    assert any("posição aberta (qty 0.0003)" in o
               for o in info["origins"]), info["origins"]
    # the alert row — op, price and created_at in the label
    assert len(info["alerts"]) == 1
    assert any(o.startswith("alerta ativo (acima de") and
               "criado" in o for o in info["origins"]), info["origins"]
    # the watch row is ticker-scoped: VALE3 has its own answer
    info_v = svc.explain_book("VALE3")
    assert info_v["in_book"] is True
    assert any("observados" in o for o in info_v["origins"])
    assert info_v["alerts"] == []


def test_explain_book_answers_not_in_book_for_an_unknown_name(svc):
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=10,
               price=10.0)["ok"]
    info = svc.explain_book("ZZZZ9")
    assert info["in_book"] is False
    assert info["positions"] == [] and info["alerts"] == []
    assert info["watch"] == [] and info["origins"] == []


def test_explain_book_answers_the_painel_kpis_pool(svc):
    """[1.0.0.38] THE BOOK IS NOT THE WHOLE WALK (the user's own
    report: a ticker in NO book row still rides the Painel's re-pricing
    pools — led by the 📊 ticker cards the layout setting owns).
    ``painel_kpis`` answers whether the name rides home.ticker_kpis:
    the walk source that is neither carteiras nor favoritos."""
    from webui.services.settings import settings_service
    _, aid = _seed(svc)
    assert _tx(svc, aid, ticker="PETR4", quantity=10,
               price=10.0)["ok"]
    # absent from the setting — the flag answers False
    info = svc.explain_book("GARE12")
    assert info["in_book"] is False
    assert info.get("painel_kpis") is False
    # the user adds a 📊 card for the odd name — the flag flips True
    # while the BOOK rows stay empty (the exact GARE12 shape)
    res = settings_service().update({"home.ticker_kpis": "BOVA11 GARE12"})
    assert res.get("ok"), res
    info = svc.explain_book("gare12")
    assert info["in_book"] is False          # still no book row…
    assert info["painel_kpis"] is True       # …but the Painel asks anyway


@pytest.mark.full
def test_the_cli_prints_the_audit(tmp_path, monkeypatch):
    """``python -m webui.book_audit GARE12`` — the user's own machine
    command (subprocess, the real store on the default root — here a
    tmp root with one seeded alert).

    [1.0.0.52] THE TEST DIET — the pin moved to the ``full`` tier: a
    subprocess spawn costs ~1s on linux and 2-6s on the user's
    Windows machine (the marker's own contract: "the release gate
    pays it, the dev loop does not"); the subprocess-free twin above
    (`test_explain_book_names_every_row...`) keeps the dev-loop
    coverage of the audit's logic, the CLI leg stays a release-gate
    leg.

    [1.0.0.38] THE HERMETICITY KNOB (the Windows red the user's own
    run caught): the child process must set BRAFIN_NO_DOTENV — the
    app's convention loads .env with override=True (the Windows
    shadowing fix), so a WEBUI_DATA_ROOT line in the USER'S .env
    stomps the test's throwaway root inside the child and the audit
    answers from the user's REAL book ("nada no book" for a seeded
    alert). The knob predates this round (1.0.0.9); this leg was the
    one caller that never set it."""
    import json
    import os
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    root = tmp_path / "webui_portfolio.json"
    root.write_text(json.dumps({
        "users": [], "accounts": [], "txs": [], "watchlist": [],
        "alerts": [{"id": "a1", "ticker": "GARE12", "op": "above",
                    "price": 100.0, "created_at": "2026-05-04",
                    "note": ""}],
        "funds": [], "recurrences": [],
    }), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "webui.book_audit", "GARE12"],
        cwd=REPO, capture_output=True, text=True, timeout=120,
        env={**os.environ,
             "WEBUI_DATA_ROOT": str(tmp_path),
             "BRAFIN_NO_DOTENV": "1"})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "GARE12" in proc.stdout
    assert "alerta" in proc.stdout.lower() or "SIM" in proc.stdout
    assert "acima de" in proc.stdout
    assert "criado 2026-05-04" in proc.stdout
    # [1.0.0.38] the audit names the ROOT it read — a wrong-root read
    # (the .env pointing at another tree) is visible, not silent
    assert "raiz lida:" in proc.stdout
    assert str(tmp_path) in proc.stdout

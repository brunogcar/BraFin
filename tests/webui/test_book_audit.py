"""tests/webui/test_book_audit.py — [1.0.0.37] THE BOOK AUDIT'S OWN
CONTRACT (the user's GARE12 follow-up: "it was never on my watch
list or in my positions, thats why i said odd").

The origin ECHO names the FAMILY that feeds the live-walk; the
audit answers with the ROWS — which account holds what qty, which ⭐
row, which alert (op · price · created_at). A replay residue (a
0.0003-share dust position) and a forgotten price alert are the two
shapes the bare family label could not tell apart.
"""
from __future__ import annotations

import subprocess
import sys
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


def test_the_cli_prints_the_audit(tmp_path, monkeypatch):
    """``python -m webui.book_audit GARE12`` — the user's own machine
    command (subprocess, the real store on the default root — here a
    tmp root with one seeded alert)."""
    import json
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
        env={**__import__("os").environ,
             "WEBUI_DATA_ROOT": str(tmp_path)})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "GARE12" in proc.stdout
    assert "alerta" in proc.stdout.lower() or "SIM" in proc.stdout
    assert "acima de" in proc.stdout
    assert "criado 2026-05-04" in proc.stdout

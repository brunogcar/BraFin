"""tests/webui/test_carteira_core.py — the money engine's COMPACT
spine ([1.0.0.1] the reduction: the 145-test carteira battery is
retired; what lives here is the core money math — shorts, flip fees,
mixed long+short PM, the store-integrity guards, the HTTP surface's
CSRF contract, and the corp-action re-bases (split · bonus · inplit ·
rights). HAND-COMPUTED values throughout — a refactor that changes
any number here fails before the user's portfolio does.

Run:  python -m pytest tests/webui/test_carteira_core.py -q"""

from __future__ import annotations

from webui.services.carteira.portfolio import PortfolioService
import json
import math
import os
import pytest
import webui.services.carteira.portfolio as pfmod

from tests.webui.conftest import _fake_quotes_factory, _ladder, _raw, _seed, _tx


def test_short_counts_in_totals(svc):
    """Short 100 PETR4 @ 38,00; quote 34,20 → cost −R$ 3.800,00,
    value −R$ 3.420,00, lucro +R$ 380,00 (+10,00%) — and the totals in
    positions() must equal directory()'s (the old >=0 filter dropped the
    negative value while keeping the cost: Patrimônio R$ 0,00 / +100%)."""
    _, aid = _seed(svc)
    svc._test_quotes["PETR4"] = 34.20
    r = _tx(svc, aid, type="sell", quantity=100, price=38.0)
    assert r["ok"], r

    p = svc.positions(f"account:{aid}")
    assert p["status"] == "ok"
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is True
    assert row["qty"] == "-100"
    assert row["cost"] == "-R$ 3.800,00"
    assert row["value"] == "-R$ 3.420,00"
    assert row["profit"] == "+R$ 380,00"
    assert row["profit_pct"] == "+10,00%"

    # The totals signed-sum: shorts ENTER the Patrimônio (hand: −3.420).
    assert p["totals"]["cost"] == "-R$ 3.800,00"
    assert p["totals"]["value"] == "-R$ 3.420,00"
    assert p["totals"]["profit"] == "+R$ 380,00"
    assert p["kpis"][0]["label"] == "Patrimônio"
    assert p["kpis"][0]["value"] == "-R$ 3.420,00"   # NOT "R$ 0,00"

    # Parity with directory() — the B109 repro was two Lucros on one page.
    d = svc.directory()
    du = next(u for u in d["users"])
    assert du["value"] == "-R$ 3.420,00"
    assert du["profit"] == "+R$ 380,00"


def test_flip_buy_fees_split(svc):
    """short 50@20 + buy 100@10 fees 10 → realizado 495 (cover realizes
    50·(20−10) − 5 fee share), PM 10,10 (the excess fee share enters the
    new long: (50·10 + 5)/50)."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, type="sell", quantity=50, price=20.0)["ok"]
    assert _tx(svc, aid, quantity=100, price=10.0, fees=10.0)["ok"]

    p = svc.positions(f"account:{aid}")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is False
    assert row["qty"] == "50"
    assert row["pm"] == "10,10"
    kpi_realizado = next(k for k in p["kpis"] if k["label"] == "Lucro realizado")
    assert kpi_realizado["value"] == "R$ 495,00"   # [v2.2.0.8] unsigned
    assert kpi_realizado["tone"] == "pos"       # green, no plus sign


def test_flip_sell_fees_all_realized(svc):
    """long 50@10 + sell 100@20 fees 10 → realizado 490 (covered 50·(20−10)
    minus the WHOLE fee — sell fees never enter the short's entry price)
    and the short 50 opens at 20,00 (cost −R$ 1.000,00)."""
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=50, price=10.0)["ok"]
    assert _tx(svc, aid, type="sell", quantity=100, price=20.0, fees=10.0)["ok"]

    p = svc.positions(f"account:{aid}")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["short"] is True
    assert row["qty"] == "-50"
    assert row["pm"] == "20,00"
    assert row["cost"] == "-R$ 1.000,00"
    kpi_realizado = next(k for k in p["kpis"] if k["label"] == "Lucro realizado")
    assert kpi_realizado["value"] == "R$ 490,00"   # [v2.2.0.8] unsigned
    assert kpi_realizado["tone"] == "pos"


def test_mixed_long_short_pm_null(svc):
    """100 long @10 in one account + 60 short @20 in another (same user):
    the blended Σ(qty·pm)/Σqty exists in no broker — PM and Lucro % go
    null (mixed flag); value − cost still sums the per-leg profit."""
    u, _ = _seed(svc)
    a1 = svc.create_account({"user_id": u, "name": "Long"})["account"]["id"]
    a2 = svc.create_account({"user_id": u, "name": "Short"})["account"]["id"]
    assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
    assert _tx(svc, a2, type="sell", quantity=60, price=20.0)["ok"]
    svc._test_quotes["PETR4"] = 34.20

    p = svc.positions("all")
    row = next(x for x in p["positions"] if x["ticker"] == "PETR4")
    assert row["mixed"] is True
    assert row["pm"] is None
    assert row["profit_pct"] is None
    assert row["qty"] == "40"
    assert row["cost"] == "-R$ 200,00"          # 100·10 − 60·20
    assert row["value"] == "R$ 1.368,00"        # 40 · 34,20
    assert row["profit"] == "+R$ 1.568,00"      # 1368 − (−200)


def test_parse_br_dot_decimal(svc):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price="3.65")["ok"]
    assert svc._snapshot()["txs"][0]["price"] == pytest.approx(3.65)
    assert _tx(svc, aid, type="sell", quantity=10, price="1.234")["ok"]
    assert svc._snapshot()["txs"][1]["price"] == pytest.approx(1234.0)
    assert _tx(svc, aid, type="sell", quantity=10, price="1.234,56")["ok"]
    assert svc._snapshot()["txs"][2]["price"] == pytest.approx(1234.56)


def test_sell_zero_rejected_buy_zero_ok(svc):
    _, aid = _seed(svc)
    r = _tx(svc, aid, quantity=500, price=0.0)
    assert r["ok"], r                                  # bonificação: a BUY at 0
    # [v1.28.5] A SELL at R$ 0,00 is now legal on a zero-cost position
    # (the worthless-rights expiry — PM 0, covered qty → zero realized,
    # the position just leaves). The pre-v1.28.5 hard refusal is gone
    # for THIS case only.
    r = _tx(svc, aid, type="sell", quantity=1, price=0.0)
    assert r["ok"], r
    # …but the guard lives on where it always mattered: a zero sell
    # beyond the position (would open a short at R$ 0,00)…
    r = _tx(svc, aid, type="sell", quantity=99999, price=0.0)
    assert r["ok"] is False and "price" in r["errors"]
    assert "posição" in r["errors"]["price"].lower()
    # …and a zero sell on a COSTFUL position (the whole cost would
    # book as a phantom realized loss — [v1.22] rule, unchanged).
    r = _tx(svc, aid, quantity=100, price=10.0, date="2026-02-01")
    assert r["ok"], r
    r = _tx(svc, aid, type="sell", quantity=1, price=0.0, date="2026-02-02")
    assert r["ok"] is False and "price" in r["errors"]
    # [v1.22.3] The explanation still points to the price rule.
    assert "r$ 0,00" in r["errors"]["price"].lower()


def test_cross_user_move_blocked(svc):
    u1, a1 = _seed(svc)
    u2 = svc.create_user({"name": "Bruno"})
    a2 = svc.create_account({"user_id": u2["user"]["id"], "name": "Outra"})
    assert _tx(svc, a1, quantity=100, price=10.0)["ok"]
    tx_id = svc._snapshot()["txs"][0]["id"]

    r = svc.update_tx(tx_id, {"account_id": a2["account"]["id"]})
    assert r["ok"] is False
    assert "outro usuário" in r["errors"]["account_id"]

    # Same-user move is allowed.
    a3 = svc.create_account({"user_id": u1, "name": "Mesma pessoa"})
    r = svc.update_tx(tx_id, {"account_id": a3["account"]["id"]})
    assert r["ok"], r


def test_memo_invalidates_on_mutation(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    first = svc._replay_for(aid, txs)[0]["PETR4"]
    rev_before = svc._rev
    # second read: memo hit, same numbers, rev unchanged
    again = svc._replay_for(aid, txs)[0]["PETR4"]
    assert again["qty"] == first["qty"]
    assert svc._rev == rev_before
    # mutation → new rev → new answer
    _tx(svc, aid, quantity=50, price=12.0, date="2026-03-01")
    assert svc._rev == rev_before + 1
    snap = svc._snapshot()
    txs = [t for t in snap["txs"] if t["account_id"] == aid]
    after = svc._replay_for(aid, txs)[0]["PETR4"]
    assert after["qty"] == pytest.approx(150.0)


def test_quoteset_is_immutable(svc):
    svc._refresh_quotes({"PETR4"})
    published = svc._quotes
    assert published is not None
    with pytest.raises(TypeError):
        published["HACK"] = {"close": 1.0}      # MappingProxyType: no write


def test_corrupt_store_quarantine_and_selfheal(svc, tmp_path):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    assert _tx(svc, aid, type="sell", quantity=10, price=11.0)["ok"]  # .bak exists
    path = tmp_path / "webui_portfolio.json"
    assert path.exists()
    assert (tmp_path / "webui_portfolio.json.bak").exists()

    # Corrupt the file on disk. (The explicit utime bumps matter: this
    # suite can write + read inside one filesystem-timestamp tick — the
    # reload is mtime-driven and on coarse-granularity filesystems the
    # ns can collide, including between the two bumps below. NTFS/real
    # disks are fine; tests must not be. Each bump is strictly bigger.)
    bumps = iter(range(1, 10))

    def _bump(p):
        os.utime(p, ns=(p.stat().st_atime_ns,
                        p.stat().st_mtime_ns + next(bumps) * 1_000_000))

    path.write_text("{ this is not json", encoding="utf-8")
    _bump(path)

    # Reads keep serving the LAST GOOD store + the degraded banner.
    st = svc.state()
    assert len(st["users"]) == 1
    assert len(svc._snapshot()["txs"]) == 2
    assert st["store_error"] and "corrompido" in st["store_error"]

    # Writes are refused with a PT-BR 503 — never a silent wipe.
    r = _tx(svc, aid, quantity=5, price=12.0)
    assert r["ok"] is False and r.get("status") == 503

    # The damaged file was quarantined, not overwritten.
    q = list(tmp_path.glob("webui_portfolio.json.corrupt-*"))
    assert len(q) == 1 and "{ this is not json" in q[0].read_text()

    # Self-heal: replace the file with valid JSON (the .bak serves) —
    # the next touch re-parses, clears the error and accepts writes.
    bak = json.loads((tmp_path / "webui_portfolio.json.bak").read_text())
    path.write_text(json.dumps(bak), encoding="utf-8")
    _bump(path)
    st = svc.state()
    assert st["store_error"] is None
    assert _tx(svc, aid, quantity=5, price=12.0)["ok"]


def test_store_string_numbers_normalize(svc, tmp_path):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=10, price=2.0)
    path = pfmod._portfolio_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    data["txs"][0]["quantity"] = "77.5"           # a hand edit left a string
    path.write_text(json.dumps(data), encoding="utf-8")
    svc._loaded_mtime = None
    snap = svc._snapshot()                          # triggers the reload
    assert snap["txs"][0]["quantity"] == 77.5     # canonical float now


def test_txs_filters(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="PETR4", quantity=1, price=10.0,
        date="2026-01-05", note="NC 1 · XP")
    _tx(svc, aid, ticker="VALE3", type="sell", quantity=2, price=60.0,
        date="2026-02-10")
    svc.create_tx({"account_id": aid, "ticker": "VALE3", "type": "corp",
                   "action": "split", "factor": 2.0, "date": "2026-03-01"})
    assert svc.txs_page("all", 1, 50, ticker="VALE3")["total"] == 2
    assert svc.txs_page("all", 1, 50, ttype="corp")["total"] == 1
    assert svc.txs_page("all", 1, 50, ttype="sell")["total"] == 1
    assert svc.txs_page("all", 1, 50,
                        date_from="2026-01-10")["total"] == 2
    assert svc.txs_page("all", 1, 50, date_from="2026-01-10",
                        date_to="2026-02-15")["total"] == 1
    assert svc.txs_page("all", 1, 50, query="nc 1")["total"] == 1


def test_export_restore_roundtrip(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)
    svc.add_alert({"ticker": "PETR4", "op": "above", "price": 12.0})
    exported = svc.export_store()
    assert exported["users"] and exported["txs"] and exported["alerts"]
    # wipe by hand (simulate a disaster) and restore
    svc._store = pfmod._empty_store()
    svc._save()
    assert svc._snapshot()["txs"] == []
    res = svc.restore_store(exported)
    assert res["ok"], res
    assert res["counts"]["txs"] == 1
    snap = svc._snapshot()
    assert snap["alerts"][0]["ticker"] == "PETR4"


def test_http_delete_not_found_is_404(client):
    """The _bad(status=) TypeError made every delete-not-found a 500."""
    r = client.delete("/api/webui/portfolio/txs/deadbeef01")
    assert r.status_code == 404
    assert r.json() == {"ok": False, "_error": "Transação não encontrada."}


def test_http_csrf_guard(client):
    """ONE comprehensive CSRF audit (the engine's v1.22 test + the
    v1.22.3 re-verification on the NEW routes, folded together): every
    cross-site trigger is refused BEFORE any handler runs, and the
    same-origin JSON reaches the handler."""
    B = "/api/webui/portfolio"
    # Cross-site origin → 403, PT-BR, before any handler runs.
    r = client.post(B + "/users", json={"name": "evil"},
                    headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert "entre sites" in r.json()["_error"]
    # text/plain body (the CORS-simple content type that skips the
    # preflight) → rejected before parsing.
    r = client.post(B + "/users", content='{"name": "x"}',
                    headers={"Content-Type": "text/plain"})
    assert r.status_code == 400
    assert "JSON" in r.json()["_error"]
    # Same-origin JSON reaches the handler and succeeds.
    r = client.post(B + "/users", json={"name": "Legítimo"})
    assert r.status_code == 200 and r.json()["ok"] is True
    # Sec-Fetch-Site: cross-site (the v1.22.3 variants, on the new
    # mutation routes — alerts + undo) → 403, the store untouched.
    r = client.post(B + "/alerts",
                    headers={"Content-Type": "application/json",
                             "Sec-Fetch-Site": "cross-site"},
                    json={"ticker": "PETR4", "op": "above", "price": 1.0})
    assert r.status_code == 403
    r = client.post(B + "/undo",
                    headers={"Content-Type": "application/json",
                             "Sec-Fetch-Site": "cross-site"},
                    json={"token": "abc123"})
    assert r.status_code == 403


def test_split_rebases_qty_and_pm_cost_invariant(svc):
    _, aid = _seed(svc)
    assert _tx(svc, aid, quantity=100, price=10.0)["ok"]
    r = svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                       "action": "split", "factor": 2.0,
                       "date": "2026-02-01"})
    assert r["ok"], r
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    assert raw["qty"] == pytest.approx(200.0)
    assert raw["pm"] == pytest.approx(5.0)
    assert raw["qty"] * raw["pm"] == pytest.approx(1000.0)   # custo invariant


def test_bonus_and_group(svc):
    _, aid = _seed(svc)
    _tx(svc, aid, quantity=100, price=10.0)                     # PM 10
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "bonus", "factor": 1.1, "date": "2026-02-01"})
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    # bonificação 10%: 110 shares, PM 10/1.1 — same cost 1000
    assert raw["qty"] == pytest.approx(110.0)
    assert raw["pm"] == pytest.approx(10.0 / 1.1)
    svc.create_tx({"account_id": aid, "ticker": "PETR4", "type": "corp",
                   "action": "group", "factor": 0.1, "date": "2026-03-01"})
    raw = svc._replay_for(aid, [t for t in svc._snapshot()["txs"]
                                if t["account_id"] == aid])[0]["PETR4"]
    # grupamento 10:1: 11 shares, PM ×10 — same cost
    assert raw["qty"] == pytest.approx(11.0)
    assert raw["pm"] == pytest.approx(10.0 / 1.1 / 0.1)
    assert raw["qty"] * raw["pm"] == pytest.approx(1000.0)


def test_inplit_raiz4_to_raiz55(svc):
    """THE user case: 1.000.000 RAIZ4 @ R$0,30 (custo R$300.000) →
    inplit 1:100 (fator 0,01) → 10.000 RAIZ55 @ PM R$30,00 — same
    custo, same patrimônio, no phantom venda/compra."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=1_000_000, price=0.30,
        date="2026-01-05")
    r = svc.create_tx({"account_id": aid, "ticker": "RAIZ4", "type": "corp",
                       "action": "inplit", "factor": 0.01,
                       "new_ticker": "RAIZ55", "date": "2026-02-01"})
    assert r["ok"], r
    raw = _raw(svc, aid)
    assert "RAIZ4" not in raw or raw["RAIZ4"]["qty"] == 0.0
    pos = raw["RAIZ55"]
    assert pos["qty"] == pytest.approx(10_000.0)     # 1.000.000 × 0,01
    assert pos["pm"] == pytest.approx(30.0)          # 0,30 ÷ 0,01
    assert pos["qty"] * pos["pm"] == pytest.approx(300_000.0)  # custo intacto
    assert pos["realized"] == pytest.approx(0.0)     # nothing realized


def test_rights_grant_zero_cost(svc):
    """RAIZ1/RAIZ14/RAIZ16 received de graça alongside the RAIZ4 event:
    each lands on its own ticker at PM R$0,00 — the parent position
    untouched."""
    _, aid = _seed(svc)
    _tx(svc, aid, ticker="RAIZ4", quantity=10_000, price=0.30,
        date="2026-01-05")
    for tk, q in (("RAIZ1", 100), ("RAIZ14", 50), ("RAIZ16", 25)):
        r = svc.create_tx({"account_id": aid, "ticker": tk, "type": "corp",
                           "action": "rights", "quantity": q,
                           "date": "2026-02-01"})
        assert r["ok"], r
    raw = _raw(svc, aid)
    assert raw["RAIZ4"]["qty"] == pytest.approx(10_000.0)   # untouched
    assert raw["RAIZ4"]["pm"] == pytest.approx(0.30)
    for tk, q in (("RAIZ1", 100), ("RAIZ14", 50), ("RAIZ16", 25)):
        assert raw[tk]["qty"] == pytest.approx(q)
        assert raw[tk]["pm"] == pytest.approx(0.0)
        assert raw[tk]["qty"] * raw[tk]["pm"] == pytest.approx(0.0)


# ── [1.0.0.3] THE CAIXA EDIT REGRESSION (the review of 1.0.0.2's gap:
# the fix rode the round but NO test evidenced it — "the commit message
# says both fund-kind directions are pinned; the committed suite shows
# no such pin". The evidence now lives here: an APORTAR and a RETIRADA
# both keep their KIND through an edit, UPDATE in place (same id, same
# row count — the doubling the manual re-selection caused never
# happens), and surface the DISPLAY vocabulary the edit's prefill
# reads — 'aporte'/'retirada', funds_report's own translation of the
# store's 'deposit'/'withdraw') ─────────────────────────────────────────


def test_fund_edit_updates_in_place_both_kinds(svc, tmp_path):
    """[1.0.0.3] THE EDIT CONTRACT (PUT semantics + the vocabulary): an
    existing aporte and an existing retirada each survive an edit with
    their kind intact, ONE row each (same id — never a second), and the
    rows the prefill reads carry the display vocabulary back."""
    _, aid = _seed(svc)
    dep = svc.create_fund({"account_id": aid, "kind": "deposit",
                           "date": "2026-01-10", "amount": 1000.0,
                           "note": "aporte inicial"})
    assert dep["ok"], dep
    wd = svc.create_fund({"account_id": aid, "kind": "withdraw",
                          "date": "2026-02-10", "amount": 200.0,
                          "note": "retirada"})
    assert wd["ok"], wd
    dep_id, wd_id = dep["fund"]["id"], wd["fund"]["id"]

    # the edit: the kind the select already carries (the prefill's own
    # translation answers it — 'aporte'→'deposit', 'retirada'→'withdraw'),
    # a new amount, the same account
    up_dep = svc.update_fund(dep_id, {
        "account_id": aid, "kind": "deposit", "date": "2026-01-10",
        "amount": 1500.0, "note": "aporte editado"})
    assert up_dep["ok"], up_dep
    up_wd = svc.update_fund(wd_id, {
        "account_id": aid, "kind": "withdraw", "date": "2026-02-10",
        "amount": 300.0, "note": "retirada editada"})
    assert up_wd["ok"], up_wd
    assert up_dep["fund"]["id"] == dep_id and up_wd["fund"]["id"] == wd_id

    # ONE row each, SAME ids — the edit NEVER duplicates (the doubling
    # came from the manual re-selection through the CREATE door after the
    # empty-select 400 — the PUT itself was always in place)
    funds = svc._store["funds"]
    assert len(funds) == 2, "the edit duplicated a movement"
    by_id = {f["id"]: f for f in funds}
    assert set(by_id) == {dep_id, wd_id}
    assert by_id[dep_id]["kind"] == "deposit"
    assert by_id[dep_id]["amount"] == 1500.0
    assert by_id[wd_id]["kind"] == "withdraw"
    assert by_id[wd_id]["amount"] == 300.0

    # the rows the edit's prefill READS (funds_report's movements) carry
    # the DISPLAY vocabulary — the prefill's translation source: an
    # 'aporte' row prefills 'deposit', a 'retirada' row prefills 'withdraw'
    from webui.services.carteira.portfolio_perf import funds_report
    rep = funds_report(f"account:{aid}")
    kinds = {m["id"]: m["kind"] for m in rep["movements"]}
    assert kinds[dep_id] == "aporte"
    assert kinds[wd_id] == "retirada"

    # an unknown id answers the honest error — never a silent create
    miss = svc.update_fund("no-such-id", {"account_id": aid,
                                          "kind": "deposit",
                                          "date": "2026-01-10",
                                          "amount": 1.0})
    assert miss == {"ok": False,
                    "_error": "Movimentação não encontrada."}
    assert len(svc._store["funds"]) == 2, "a failed edit never adds a row"

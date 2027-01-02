"""tests/webui/test_market_reads_70.py — the 1.0.0.70 round's pins.

The .70 round's engine + pane asks:
  1. THE CHAIN ENGINE'S TWO NEW EDGES (the frontier reviews on the
     .69: openai's REJECT blocker + deepseek's P2-2/P2-3):
       · the RE-ENTRY REBASE — a name returning from >21 pregões of
         silence books NO return on the re-entry day (the absence
         move stays out; the print seeds a new base);
       · the DAY-START DIVISOR — an entrant's weight joins only the
         pregão AFTER its seed print (the seed day itself is never
         diluted by a name that had no series at its start).
  2. THE SUFFIX-DERIVED TERM VOCABULARY (the user's "still not
     displaying categocia and mercado" report).
  3. THE AFTER-HOURS BDI-SHAPE OHLC FILL (the user's "not displaying
     data in columns ultimo - osc - min - max" report).
"""
from __future__ import annotations

import sqlite3
from datetime import date as _date, timedelta as _td
from pathlib import Path

import pytest

PETR = "33000167000195"
VALE = "33000167000199"
ITUB = "33000167000277"


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The family's own isolation fence (the .69 pattern): the root
    isolated, the env knobs cleared, the class-level walk/memos
    cleared around every test."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    TickersService._maps_memo.clear()
    TickersService._SRC_COUNTS_MEMO.clear()
    TickersService._FF_WEIGHTS_MEMO = {"sig": None, "w": None,
                                        "t2c": None}
    yield
    TickersService._walk_memos.clear()
    TickersService._maps_memo.clear()
    TickersService._SRC_COUNTS_MEMO.clear()
    TickersService._FF_WEIGHTS_MEMO = {"sig": None, "w": None,
                                      "t2c": None}


def _walk(tmp_path: Path) -> dict:
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    return TickersService()._preco_walk()


def _seed(root: Path, *, sessions: int, rows_spec: list) -> None:
    """rows_spec: (symbol, start_session, end_session, price_by_i or
    None for flat) — the bridge/FRE legs answer the three names."""
    b3 = root / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    from data_sources.b3.cotahist.catalog import SCHEMA_SQL
    c = sqlite3.connect(str(b3 / "cotahist.db"))
    c.executescript(SCHEMA_SQL.replace(
        "DROP TABLE IF EXISTS cotahist;\n", ""))
    base = _date(2026, 2, 1)
    rows = []
    for sym, s0, s1, prices in rows_spec:
        for i in range(s0, min(s1 + 1, sessions)):
            d = (base + _td(days=i)).isoformat()
            px = (prices[i] if prices else None) or 10.0
            rows.append((d, sym, px, 1000.0))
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
        [("PETR4", PETR), ("VALE3", VALE), ("ITUB4", ITUB)])
    b.commit()
    b.close()
    from data_sources.cvm.fre.catalog import SCHEMA_SQL as FRE_SCHEMA
    f = sqlite3.connect(str(cvm / "fre.db"))
    f.executescript(FRE_SCHEMA)
    for doc, (cnpj, pct) in enumerate(
            ((PETR, 20.0), (VALE, 40.0), (ITUB, 20.0)), start=1):
        f.execute(
            "INSERT INTO distribuicao_capital (cnpj, id_documento,"
            " data_referencia, versao, pct_total_circulacao)"
            " VALUES (?, ?, '2025-12-31', 1, ?)", (cnpj, doc, pct))
    f.commit()
    f.close()


# ══════════════════════════════════════════════════════════════════════
# 1. the chain engine's two new edges
# ══════════════════════════════════════════════════════════════════════

def test_a_reentry_after_the_grace_books_no_return(tmp_path):
    """openai's REJECT blocker on the .69 + deepseek's P2-3, executed:
    VALE3 (ff 40) prints through session 5, then is SILENT past the
    21-pregão grace, then returns at −30% (30,00 → 21,00). The .69
    booked the WHOLE absence move as one day's return (40 × −30% /
    60 = −20% on the re-entry day). The .70 REBASES: the re-entry
    print seeds a new base — the re-entry day's level does NOT move,
    and the NEXT print's return counts normally (the weight rejoins
    the divisor the following pregão)."""
    _seed(tmp_path, sessions=36,
          rows_spec=[("PETR4", 0, 35, {i: 11.0 for i in range(36)}),
                     ("VALE3", 0, 5, {i: 30.0 for i in range(6)}),
                     ("ITUB4", 0, 35, {i: 33.0 for i in range(36)})])
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    # VALE3 returns at session 30 (2026-03-03) at −30%: 30 → 21
    c.execute(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES ('2026-03-03', 'VALE3', 'X', 2, 10, 21.0, 500,"
        " 100, 'x')")
    # and prints AGAIN the next session (the rebase's own return)
    c.execute(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES ('2026-03-04', 'VALE3', 'X', 2, 10, 22.0, 500,"
        " 100, 'x')")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    i = walk["dates"].index("2026-03-03")
    # THE RE-ENTRY DAY: flat (−20% under the .69 — the whole absence
    # move booked as one day)
    assert walk["closes"][i] == pytest.approx(
        walk["closes"][i - 1], abs=1e-9), (
        "the re-entry print must seed a NEW base — the absence move "
        "stays OUT of the composite (the name was not part of the "
        "index during the gap)")
    # THE NEXT PRINT counts normally — the weight rejoined (divisor
    # 20 + 40 + 20 = 80): 40 × (22/21 − 1) / 80
    j = walk["dates"].index("2026-03-04")
    assert walk["closes"][j] / walk["closes"][i] - 1.0 == \
        pytest.approx(40.0 * (22.0 / 21.0 - 1.0) / 80.0, abs=1e-6)


def test_the_entrants_seed_day_is_never_diluted(tmp_path):
    """deepseek's P2-2, executed: ITUB4 (ff 20) SEEDS at session 10
    and PETR4 moves +10% on that same pregão. The .69's divisor
    counted the day's own prints (ITUB4 in the divisor on its seed
    day — the move read 20×10%/80 = 2,5%). The .70 answers the
    DAY-START universe — the names active at the END of the previous
    pregão — so the seed day reads 20×10%/60 = 3,33% (ITUB4 joins
    the divisor only the pregão AFTER its seed print)."""
    _seed(tmp_path, sessions=14,
          rows_spec=[("PETR4", 0, 13, {**{i: 11.0 for i in range(14)},
                                       10: 12.1}),
                     ("VALE3", 0, 13, {i: 30.0 for i in range(14)}),
                     ("ITUB4", 10, 13, {i: 33.0 for i in range(14)})])
    walk = _walk(tmp_path)
    i = walk["dates"].index("2026-02-11")     # session 10
    day_move = walk["closes"][i] / walk["closes"][i - 1] - 1.0
    assert day_move == pytest.approx(
        20.0 * 0.10 / 60.0, abs=1e-6), (
        f"the seed day's divisor reads the DAY-START universe — the "
        f"move read {day_move:.4%}, the .69 same-day-membership "
        "divisor would read 20×10%/80 = 2,5%")
    # the day AFTER the seed: ITUB4 joined (divisor 80)
    j = walk["dates"].index("2026-02-12")
    nxt = walk["closes"][j] / walk["closes"][i] - 1.0
    assert nxt == pytest.approx(20.0 * (11.0 / 12.1 - 1.0) / 80.0,
                                abs=1e-6), (
        "the entrant joins the divisor the pregão AFTER its seed "
        "print — the revert move counts against the full universe")


def test_the_engine_answers_the_flat_and_empty_contracts():
    """The engine's own doors: an empty input answers the empty
    payload; a flat universe answers a constant level (no steps)."""
    from webui.services.mercado.tickers import TickersService
    empty = TickersService._chain_composite({}, {"A": 10.0})
    assert empty["empty"] is True
    flat = TickersService._chain_composite(
        {"A": {f"2026-02-0{i}": 10.0 for i in range(1, 6)},
         "B": {f"2026-02-0{i}": 20.0 for i in range(1, 6)}},
        {"A": 10.0, "B": 20.0})
    assert flat["empty"] is False
    assert len(set(flat["levels"])) == 1, flat["levels"]
    assert flat["jumped"] == []


# ══════════════════════════════════════════════════════════════════════
# 2. the suffix-derived termo vocabulary
# ══════════════════════════════════════════════════════════════════════

def test_the_suffix_vocab_answers_the_b3_families():
    """The class's own digit family answers the B3 vocabulary the
    catalog would carry: BDR endings (31-39) → BDR/BDR · 11/12 →
    Fundos/B3 · the share endings → Ações/B3."""
    from webui.services.mercado.tickers import TickersService
    v = TickersService._suffix_class_vocab("PETR4")
    assert v["ctgy"] == "Ações" and v["mkt"] == "B3"
    v = TickersService._suffix_class_vocab("XPBR31")
    assert v["ctgy"] == "BDR" and v["mkt"] == "BDR"
    v = TickersService._suffix_class_vocab("MXRF11")
    assert v["ctgy"] == "Fundos" and v["mkt"] == "B3"
    v = TickersService._suffix_class_vocab("HGBS11")
    assert v["ctgy"] == "Fundos" and v["mkt"] == "B3"


# ══════════════════════════════════════════════════════════════════════
# 3. the after-hours BDI-shape OHLC fill
# ══════════════════════════════════════════════════════════════════════

def test_the_after_hours_bdi_shape_fills_ultimo_and_osc(tmp_path):
    """The user's report: "not displaying data in columns ultimo -
    osc - min - max" — the portal-only tape (ConsolidatedTradesRVAfter)
    carries NO OHLC family. The .70 fill: ÚLTIMO ← the session's PM
    (TradAvrgPric), OSC. ← the PM against the SAME pregão's à-vista
    close (cotahist), MÍN/MÁX ← the honest "—" (the tape carries
    none)."""
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    # the à-vista leg (the OSC denominator)
    from data_sources.b3.cotahist.catalog import SCHEMA_SQL
    c = sqlite3.connect(str(b3 / "cotahist.db"))
    c.executescript(SCHEMA_SQL.replace(
        "DROP TABLE IF EXISTS cotahist;\n", ""))
    c.executemany(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES (?, ?, 'X', 2, 10, ?, 100, 100, 'x')",
        [("2026-12-28", "PETR4", 10.0),
         ("2026-12-29", "PETR4", 10.5)])
    c.commit()
    c.close()
    # the after-hours tape — the BDI shape (no OHLC family at all)
    a = sqlite3.connect(str(b3 / "after_hours.db"))
    a.execute("CREATE TABLE after_hours (TckrSymb TEXT, RptDt TEXT,"
              " TradAvrgPric TEXT, FinInstrmQty TEXT, NtlFinVol TEXT)")
    a.executemany(
        "INSERT INTO after_hours VALUES (?,?,?,?,?)",
        [("PETR4", "2026-12-28", "10.2", "1000", "10200"),
         ("PETR4", "2026-12-29", "10.71", "800", "8568")])
    a.commit()
    a.close()
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("after_hours")
    assert out["status"] == "ok", out
    rows = {r["ticker"]: r for r in out["rows"]}
    assert rows["PETR4"]["last_br"] == "10,71", rows["PETR4"]
    # OSC = 10,71 ÷ 10,50 − 1 = +2,0%
    assert rows["PETR4"]["osc_br"] == "2,00%", rows["PETR4"]
    assert rows["PETR4"]["min_br"] == "—", rows["PETR4"]
    assert rows["PETR4"]["max_br"] == "—", rows["PETR4"]
    assert "SUFIXO" not in out.get("src_note", "")  # the AH note only
    assert "ÚLTIMO lê o PM" in out.get("src_note", "")


# ══════════════════════════════════════════════════════════════════════
# 4. the moved families — /webui/mercado → /webui/tendencias
# ══════════════════════════════════════════════════════════════════════

def test_the_old_mercado_urls_redirect_to_tendencias(client):
    """The user's ask: "move Ações and Proventos from /webui/mercado
    to new tab /webui/tendencias" — the family URLs (both spellings:
    the acoes slug AND the dividendos legacy id) + the sub legs +
    the query strings 302 to the new home (the URL contract's own
    bookmark rule)."""
    cases = [
        ("/webui/mercado/acoes", "/webui/tendencias/acoes"),
        ("/webui/mercado/proventos", "/webui/tendencias/proventos"),
        ("/webui/mercado/dividendos", "/webui/tendencias/proventos"),
        ("/webui/mercado/acoes/evolucao",
         "/webui/tendencias/acoes/evolucao"),
        ("/webui/mercado/proventos/calendario",
         "/webui/tendencias/proventos/calendario"),
        ("/webui/mercado/proventos/visao-geral",
         "/webui/tendencias/proventos/b3"),
        ("/webui/mercado/acoes?date=2026-12-29",
         "/webui/tendencias/acoes?date=2026-12-29"),
        ("/webui/mercado/proventos/por-empresa?classe=bdrs",
         "/webui/tendencias/proventos/por-empresa?classe=bdrs"),
    ]
    for old, new in cases:
        r = client.get(old, follow_redirects=False)
        assert r.status_code == 302, old
        assert r.headers["location"] == new, old


def test_the_moved_families_render_under_the_tendencias_host(client):
    """The hosted pages answer the 🧭 Tendências header + the
    EIGHT-pill bar (the user's order — Preço · Ações · Proventos ·
    Empréstimos · Opções · Termo · Stock Future · After Hours), the
    family's own sub pills pointing at the tendencias path family,
    and the 📈 Mercado header/pill bar nowhere in sight."""
    r = client.get("/webui/tendencias/acoes")
    assert r.status_code == 200
    body = r.text
    # the tendencias header (not the mercado one)
    assert "🧭" in body
    assert "oito leituras" in body
    assert "seis famílias" not in body
    # the eight-pill bar, the user's own order
    order = ["preco", "acoes", "proventos", "emprestimos", "opcoes",
             "termo", "stock-future", "after-hours"]
    last = -1
    for slug in order:
        i = body.index(f'href="/webui/tendencias/{slug}"')
        assert i > last, slug
        last = i
    # the family's own sub pills point at the tendencias family
    assert 'href="/webui/tendencias/acoes/evolucao"' in body
    assert 'href="/webui/mercado/acoes"' not in body
    # the plain mercado families' pills are GONE on the hosted page
    assert 'href="/webui/mercado/focus"' not in body
    # the proventos twin: the hosted sub legs + the classe picker
    r2 = client.get("/webui/tendencias/proventos/por-empresa"
                    "?classe=bdrs")
    assert r2.status_code == 200
    assert 'href="/webui/tendencias/proventos/bdrs"' in r2.text
    assert "classe=bdrs" in r2.text


def test_the_plain_mercado_page_lost_the_two_pills(client):
    """The 📈 Mercado page's own bar answers the SIX families that
    stayed — the moved two are gone, their new home named in the
    header."""
    r = client.get("/webui/mercado")
    assert r.status_code == 200
    body = r.text
    assert 'href="/webui/mercado/acoes"' not in body
    assert 'href="/webui/mercado/proventos"' not in body
    assert 'href="/webui/tendencias/acoes"' in body   # the pointer
    assert "seis famílias" in body

"""tests/webui/test_market_reads_69.py — [1.0.0.69] the round's own
pins: the ACTIVE-UNIVERSE DIVISOR + the two-legged EMPRESA name map
+ the 🧭 Tendências navigation.

THE ACTIVE-UNIVERSE DIVISOR (openai's REJECT blocker on the .68 +
deepseek P2-2 + z.ai P3-2 — the three .68 reviews converged):
 · a LATE ENTRANT no longer dilutes the days before its first
   print (openai's repro: A +10% with B unprinted moved a two-name
   universe 5% under the .68's constant whole-span divisor — every
   earlier day's move was scaled by Σ(started w)/Σ(universe w));
 · a name that STOPS printing leaves the divisor after 21 pregões
   of silence (deepseek: "a name that stops printing keeps its
   weight with a zero return forever — the index's future returns
   are shrunk by the missing weight") — the level never steps on
   either edge (the numerator never counted a non-printing name).

THE TWO-LEGGED NAME MAP (the user's report: Empresa "—" on every
market pane — stock futures, termo, after hours, opções — over a
rig whose equities catalog answers no names): the instruments
catalog's CrpnNm map stays leg one, cotahist's corp_name (the last
5 pregões — the one source every install always has) fills the
misses.

THE 🧭 TENDÊNCIAS NAVIGATION (the user's ask): the six market-trend
subs own real URLs; the old ?sub= bookmarks 302.

Run:  python -m pytest tests/webui/test_market_reads_69.py -q
"""
from __future__ import annotations

import sqlite3
from datetime import date as _date, timedelta as _td
from pathlib import Path

import pytest

from tests.webui.test_market_reads_67 import _seed_preco_falling

PETR = "33000167000101"
VALE = "33000167000199"
ITUB = "33000167000277"


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The family's own isolation fence (the .68 pattern): the root
    isolated, the env knobs cleared, the class-level walk AND maps
    memos cleared around every test."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("WEBUI_DB_SOURCE", raising=False)
    monkeypatch.delenv("WEBUI_DB_URL", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    TickersService._maps_memo.clear()
    yield
    TickersService._walk_memos.clear()
    TickersService._maps_memo.clear()


def _walk(tmp_path: Path) -> dict:
    from webui.services.mercado.tickers import TickersService
    TickersService._walk_memos.clear()
    return TickersService()._preco_walk()


def _seed_third_name(root: Path, *, starts_at: int = 10,
                     sessions: int = 30) -> None:
    """The falling rig (PETR4 11 flat · VALE3 30 flat) + a THIRD
    weighted name (ITUB4, ff 20) whose series starts at
    ``starts_at`` — the late entrant (its price never enters the
    base; its weight must only count from its first print)."""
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
        rows.append((d, "PETR4", 11.0, 1000.0))
        rows.append((d, "VALE3", 30.0, 500.0))
        if i >= starts_at:
            rows.append((d, "ITUB4", 33.0, 100.0))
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
# 1. the active-universe divisor (openai's REJECT blocker)
# ══════════════════════════════════════════════════════════════════════

def test_a_late_entrant_no_longer_dilutes_earlier_days(tmp_path):
    """openai's arithmetic repro, executed: PETR4 (ff 20) + VALE3 (ff
    40) print from session 0; ITUB4 (ff 20) only STARTS at session
    10. Under the .68's constant divisor (Σ=80), ITUB4's weight
    diluted every earlier day — a +10% PETR4 move before session 10
    moved the level 20×10%/80 = 2,5%. The active divisor (Σ=60 until
    ITUB4 prints) moves it 20×10%/60 = 3,33% — exactly the
    present-universe math openai demanded."""
    _seed_third_name(tmp_path, starts_at=10, sessions=14)
    # PETR4 +10% on session 5 (2026-02-06), back to 11 the next day
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "UPDATE cotahist SET close = 12.1 WHERE symbol = 'PETR4'"
        " AND refdate = '2026-02-06'")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    i = walk["dates"].index("2026-02-06")
    # the move itself: 20 × (12,1/11 − 1) / 60 = +3,03% on the day
    # (the +10% is the close, the return is 10% exactly)
    day_move = walk["closes"][i] / walk["closes"][i - 1] - 1.0
    assert day_move == pytest.approx(
        20.0 * 0.10 / 60.0, abs=1e-6), (
        "the entrant's weight must NOT dilute the days before it "
        f"prints — the move read {day_move:.4%}, the .68 constant "
        "divisor would read 20×10%/80 = 2,5%")
    # and the day ITSELF is flat relative to a walk WITHOUT the move
    # (nothing else moved): the level before the move is the base
    assert walk["closes"][i - 1] == pytest.approx(
        (20.0 * 11.0 + 40.0 * 30.0) / 60.0, abs=1e-6)


def test_a_stopped_print_leaves_the_divisor_after_the_grace(tmp_path):
    """deepseek's second half: a name that stops printing kept its
    weight against a zero return FOREVER — every later move was
    permanently shrunk by the missing weight. After 21 pregões of
    silence the name leaves the divisor: the survivor's +10% move
    counts in FULL (the level never steps on the leave — the
    numerator never counted the silent name)."""
    # PETR4 prints 35 sessions; VALE3's LAST print is session 5
    _seed_third_name(tmp_path, starts_at=10, sessions=35)
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "DELETE FROM cotahist WHERE symbol = 'VALE3'"
        " AND refdate > '2026-02-06'")
    # PETR4 +10% on session 30 (2026-03-03) — 25 sessions after
    # VALE3's last print (past the 21-pregão grace)
    c.execute(
        "UPDATE cotahist SET close = 12.1 WHERE symbol = 'PETR4'"
        " AND refdate = '2026-03-03'")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    i = walk["dates"].index("2026-03-03")
    day_move = walk["closes"][i] / walk["closes"][i - 1] - 1.0
    # VALE3 left the divisor (silent 25 > 21) and ITUB4 (ff 20) is
    # still printing: the divisor is PETR4 20 + ITUB4 20 = 40 →
    # 20 × 10% / 40 = +5%
    assert day_move == pytest.approx(20.0 * 0.10 / 40.0, abs=1e-6), (
        "a stopped name must leave the divisor after the 21-pregão "
        f"grace — the move read {day_move:.4%}, the whole-span "
        "divisor would read 20×10%/80 = 2,5%")


def test_the_level_never_steps_when_the_silent_name_leaves(tmp_path):
    """The leave itself must not step the level: the day after the
    grace expires, the level is EXACTLY the flat walk's own (the
    divisor only scales FUTURE moves — the numerator never counted
    the silent name, so removing its weight changes nothing on the
    leave day itself)."""
    _seed_third_name(tmp_path, starts_at=10, sessions=35)
    c = sqlite3.connect(str(tmp_path / "b3" / "cotahist.db"))
    c.execute(
        "DELETE FROM cotahist WHERE symbol = 'VALE3'"
        " AND refdate > '2026-02-06'")
    c.commit()
    c.close()
    walk = _walk(tmp_path)
    # all prices are flat: every level equals the base
    base = walk["closes"][0]
    for i, lv in enumerate(walk["closes"]):
        assert lv == pytest.approx(base, abs=1e-9), (
            f"the level stepped at {walk['dates'][i]}: {lv} != {base}")


def test_the_how_to_read_block_answers_five_rules(tmp_path):
    """z.ai's one-thing on the .68: the composite's reading contract
    in ONE block — the payload's how_to_read rides every 💵 Preço
    pane. [1.0.0.70] the block carries SIX rules now (base · divisor
    · no-print · REENTRADA · ≥2× · current weights): the day-start
    membership + the re-entry rebase joined (the frontier reviews'
    findings on the .69)."""
    _seed_preco_falling(tmp_path)
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("preco:4")
    rules = out.get("how_to_read") or []
    assert len(rules) == 6, rules
    joined = " ".join(rules)
    assert "DIVISOR" in joined and "21 pregões" in joined
    assert "INÍCIO do pregão" in joined
    assert "REENTRADA REBASEIA" in joined
    assert "SALTO ≥2×" in joined
    assert "PESOS são os ATUAIS" in joined


# ══════════════════════════════════════════════════════════════════════
# 2. the two-legged Empresa name map (the user's "—" report)
# ══════════════════════════════════════════════════════════════════════

def _seed_nameless_catalog_with_termo(root: Path) -> None:
    """The user's rig shape: an instruments.db whose EQUITIES chapter
    carries no names (an empty equities table + the derivatives
    chapter alive), a derivatives.db with termo rows, and a cotahist
    that carries corp_name (the one source every install owns)."""
    b3 = root / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(b3 / "instruments.db"))
    # the equities chapter EXISTS but carries ZERO rows (the empty /
    # stale sync shape); the derivatives chapter is alive
    c.execute("CREATE TABLE instruments (TckrSymb TEXT, CrpnNm TEXT,"
              " SctyCtgyNm TEXT, SgmtNm TEXT, MktNm TEXT)")
    c.execute("CREATE TABLE instruments_derivatives ("
              "TckrSymb TEXT, CrpnNm TEXT, Asst TEXT, AsstDesc TEXT,"
              " SctyCtgyNm TEXT, SgmtNm TEXT, MktNm TEXT,"
              " UndrlygTckrSymb1 TEXT, XprtnDt TEXT)")
    c.execute("INSERT INTO instruments_derivatives VALUES (?,?,?,?,?,?,?,?,?)",
              ("PETRPF27", "", "PETRP", "Contrato Futuro de PETR4",
               "STOCK FUTURE", "FINANCIAL", "FUTURE", "PETR4",
               "2027-07-30"))
    c.execute("CREATE TABLE sync_state (table_name TEXT, date TEXT,"
              " synced_at TEXT, row_count INTEGER)")
    c.commit()
    c.close()
    # the termo book (PETR4T — the class PETR4 lives in cotahist)
    c = sqlite3.connect(str(b3 / "derivatives.db"))
    c.execute("CREATE TABLE derivatives (TckrSymb TEXT, RptDt TEXT,"
              " SgmtNm TEXT, OpnIntrst TEXT, CurQty TEXT, FwdPric TEXT)")
    c.execute("INSERT INTO derivatives VALUES (?,?,?,?,?,?)",
              ("PETR4T", "2026-02-10T00:00:00", "EQUITY FORWARD",
               "1.234,00", "56.700", "38,45"))
    c.commit()
    c.close()
    # cotahist — the LAST session's corp_name is the fallback leg
    from data_sources.b3.cotahist.catalog import SCHEMA_SQL
    c = sqlite3.connect(str(b3 / "cotahist.db"))
    c.executescript(SCHEMA_SQL.replace(
        "DROP TABLE IF EXISTS cotahist;\n", ""))
    c.executemany(
        "INSERT INTO cotahist (refdate, symbol, corp_name, bdi_code,"
        " market_type, close, volume, trade_count, _ingested_at)"
        " VALUES (?, ?, ?, 2, 10, 30.0, 100.0, 10, 'x')",
        [("2026-02-09", "PETR4",
          "PETROLEO BRASILEIRO S.A. PETROBRAS"),
         ("2026-02-10", "PETR4",
          "PETROLEO BRASILEIRO S.A. PETROBRAS")])
    c.commit()
    c.close()


def test_the_empresa_column_answers_from_cotahist(tmp_path):
    """The two-legged name map: with the equities catalog carrying
    ZERO names (the user's own rig shape), the termo pane's Empresa
    column still answers — cotahist's corp_name fills every root the
    catalog missed (the one source every install ALWAYS has synced).
    The stock futures pane's Empresa answers the same leg."""
    _seed_nameless_catalog_with_termo(tmp_path)
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("termo")
    assert out["status"] == "ok", out.get("error")
    rows = out["rows"]
    assert rows, "the termo book must render"
    assert rows[0]["name"] == "PETROLEO BRASILEIRO S.A. PETROBRAS", (
        rows[0]["name"])
    # the stock futures pane rides the SAME maps (its futures rows
    # carry an empty CrpnNm — the fallback names the issuer)
    out2 = TickersService().extra_section("stock_futures")
    assert out2["status"] == "ok"
    rows2 = out2["rows"]
    assert rows2, "the derivatives chapter's futures must render"
    assert rows2[0]["name"] == "PETROLEO BRASILEIRO S.A. PETROBRAS", (
        rows2[0]["name"])
    # and the ativo-objeto cell carries the ticker palette (the
    # user's color ask rides the payload's own color)
    assert rows2[0]["underlying"] == "PETR4"
    assert rows2[0]["underlying_color"], (
        "the ativo-objeto must carry its palette color")


def test_the_termo_pane_names_its_missing_catalog(tmp_path):
    """The honest empty-catalog note: when the equities chapter
    carries no class vocabulary at all, the termo pane's Categoria/
    Mercado answer the SUFFIX-DERIVED fallback ([1.0.0.70] the
    user's follow-up: "still not displaying categocia and mercado
    data") — the class's own digit family instead of "—" — and the
    note names the fallback AND the source to sync for the full
    B3 vocabulary."""
    _seed_nameless_catalog_with_termo(tmp_path)
    from webui.services.mercado.tickers import TickersService
    out = TickersService().extra_section("termo")
    assert "b3-api-instruments" in out.get("src_note", "")
    assert "Categoria/Mercado pelo vocabulário de SUFIXO" \
        in out.get("src_note", "")
    # the columns ANSWER the fallback now (never "—"): a 3/4-suffix
    # class reads Ações/B3 — the same vocabulary the ticker colors
    # ride
    row = next(r for r in out["rows"] if r["ticker"].endswith("T"))
    assert row["ctgy"] == "Ações", row
    assert row["mkt"] == "B3", row


# ══════════════════════════════════════════════════════════════════════
# 3. the 🧭 Tendências navigation (the user's ask)
# ══════════════════════════════════════════════════════════════════════

def test_the_tendencias_tab_joins_the_drawer_after_tickers():
    """The 🧭 Tendências main tab sits right after 🏷️ Tickers in the
    catalog AND the drawer default (the user's own placement), and
    the settings default rides the SAME list (the no-drift rule)."""
    from webui.nav import (DRAWER_TAB_IDS, TABS, default_tab_ids,
                           drawer_tabs)
    i_ticker = [t["id"] for t in TABS].index("ticker")
    assert TABS[i_ticker + 1]["id"] == "tendencias"
    assert DRAWER_TAB_IDS.index("tendencias") == \
        DRAWER_TAB_IDS.index("ticker") + 1
    assert default_tab_ids() == DRAWER_TAB_IDS
    rendered = [t["id"] for t in drawer_tabs("tendencias")]
    assert rendered.index("tendencias") == rendered.index("ticker") + 1


def test_the_tendencias_slugs_resolve_and_build_urls():
    """The six subs resolve (slug · internal id · underscore) and
    build their canonical URLs — the deep-link legs included (the 💵
    windows and the 🌙 per-paper reading ride the second segment)."""
    from webui.nav import tendencias_href, tendencias_sub_from_slug
    assert tendencias_sub_from_slug("preco")["id"] == "preco"
    assert tendencias_sub_from_slug("emprestimos")["id"] == "lending"
    assert tendencias_sub_from_slug("opcoes")["id"] == "options"
    assert tendencias_sub_from_slug("termo")["id"] == "termo"
    assert tendencias_sub_from_slug("stock-future")["id"] == \
        "stock_futures"
    assert tendencias_sub_from_slug("stock_futures")["id"] == \
        "stock_futures"
    assert tendencias_sub_from_slug("after-hours")["id"] == "after_hours"
    assert tendencias_sub_from_slug("nope") is None
    assert tendencias_href("preco") == "/webui/tendencias/preco"
    assert tendencias_href("lending") == "/webui/tendencias/emprestimos"
    assert tendencias_href("options") == "/webui/tendencias/opcoes"
    assert tendencias_href("termo") == "/webui/tendencias/termo"
    assert tendencias_href("stock_futures") == \
        "/webui/tendencias/stock-future"
    assert tendencias_href("after_hours") == \
        "/webui/tendencias/after-hours"
    assert tendencias_href("preco", "4") == "/webui/tendencias/preco/4"
    assert tendencias_href("after_hours", "PETR4") == \
        "/webui/tendencias/after-hours/PETR4"


def test_the_old_extra_urls_redirect_to_tendencias(client):
    """The URL contract's own bookmark rule: every moved sub's old
    ?sub= URL 302s to its new path — the six bare subs AND the two
    deep-link shapes (the 💵 window and the 🌙 per-paper read)."""
    r = client.get("/webui/ticker/extra?sub=termo",
                   follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/webui/tendencias/termo"
    r = client.get("/webui/ticker/extra?sub=preco:12",
                   follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/webui/tendencias/preco/12"
    r = client.get("/webui/ticker/extra?sub=after_hours:PETR4",
                   follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == \
        "/webui/tendencias/after-hours/PETR4"
    for sub, where in (("preco", "/webui/tendencias/preco"),
                       ("lending", "/webui/tendencias/emprestimos"),
                       ("options", "/webui/tendencias/opcoes"),
                       ("stock_futures",
                        "/webui/tendencias/stock-future")):
        r = client.get(f"/webui/ticker/extra?sub={sub}",
                       follow_redirects=False)
        assert r.status_code == 302, sub
        assert r.headers["location"] == where, sub


def test_the_tendencias_page_renders_its_six_pills(client):
    """The 🧭 page itself renders (the landing + one deep link + one
    window leg), the pills in the user's own order, and the
    canonical-slug 302 for the internal-id spelling.
    [1.0.0.70] THE EIGHT-PILL BAR — 📊 Ações + 💰 Proventos joined
    right after 💵 Preço (the user's ask: "move Ações and Proventos
    from /webui/mercado to new tab /webui/tendencias also add
    emotes to them … place them after 💵 Preço"); the two carry NO
    data-extra-sub (a full load owns their mercado-style body)."""
    r = client.get("/webui/tendencias")
    assert r.status_code == 200
    body = r.text
    assert "tendencias-root" in body
    for slug in ("preco", "acoes", "proventos", "emprestimos",
                 "opcoes", "termo", "stock-future", "after-hours"):
        assert f'href="/webui/tendencias/{slug}"' in body, slug
    # the pills ride the user's own order (Preço first, After Hours last)
    i_first = body.index('href="/webui/tendencias/preco"')
    i_last = body.index('href="/webui/tendencias/after-hours"')
    assert i_first < i_last
    # the two moved-in pills sit BETWEEN Preço and Empréstimos
    i_acoes = body.index('href="/webui/tendencias/acoes"')
    i_prov = body.index('href="/webui/tendencias/proventos"')
    i_lend = body.index('href="/webui/tendencias/emprestimos"')
    assert i_first < i_acoes < i_prov < i_lend
    # they are plain full loads — no data-extra-sub on their pills
    acoes_pill = body[body.index('href="/webui/tendencias/acoes"') - 60:
                      body.index('href="/webui/tendencias/acoes"')]
    assert "data-extra-sub" not in acoes_pill
    r = client.get("/webui/tendencias/termo")
    assert r.status_code == 200
    # the internal-id spelling 302s to the canonical slug
    r = client.get("/webui/tendencias/stock_futures",
                   follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["location"] == "/webui/tendencias/stock-future"
    # the window leg renders with the sub's own arg
    r = client.get("/webui/tendencias/preco/4")
    assert r.status_code == 200
    assert 'data-sub="preco:4"' in r.text


def test_the_settings_default_upgrades_the_six_tab_stored_copy():
    """The virtual migration: a stored ui.tabs copy of the .24–.68
    six-tab default upgrades to the CURRENT seven-tab default (🧭
    Tendências appears in the user's own position); a deliberately
    trimmed list keeps its choice (the .65 rule — no forced
    append)."""
    from webui.services.settings import _DEFAULT_UPGRADES, _upgraded
    from webui.nav import default_tab_ids
    spec = {"default": default_tab_ids()}
    stored = ["dashboard", "ticker", "tools", "carteira", "mercado",
              "macro"]
    up = _upgraded("ui.tabs", stored, spec, {})
    assert up == spec["default"]
    assert up.index("tendencias") == up.index("ticker") + 1
    # a deliberately trimmed list (the user's own removal) rides
    # verbatim — the house rule
    trimmed = ["dashboard", "ticker", "mercado", "macro"]
    assert _upgraded("ui.tabs", trimmed, spec, {}) == trimmed


# ══════════════════════════════════════════════════════════════════════
# 4. the annual juros slice's own year (openai's P3 on the .68)
# ══════════════════════════════════════════════════════════════════════

def test_the_annual_chart_carries_the_services_own_year():
    """The annual chart's config carries current_year (the service's
    Brasília year) — the client's sub-year slice reads the payload's
    year, never the browser's local clock (a user in another timezone
    could pick a different year at the boundary). The functional pin
    rides _month_chart itself; the overview's own wiring is the
    source pin (the br_today import + the annual chart's argument)."""
    from data_sources.b3._br_date import br_today
    from webui.services.mercado.juros import _month_chart
    sec = _month_chart("Média anual — X", [], ["2024", "2025", "2026"],
                       current_year=2026)
    assert sec["chart_data"]["current_year"] == 2026
    assert sec["range_global"] is True
    # the service computes its own year and hands it to the annual chart
    from webui.services.mercado import juros as _j
    src = open(_j.__file__, encoding="utf-8").read()
    assert "from data_sources.b3._br_date import br_today" in src
    assert "current_year=_current_year" in src
    # and the client's stash carries it into the slicer (the JS pin
    # rides the js_smoke harness's own family — here the bundle read)
    js = Path(__file__).parent.parent / "webui_static_root_marker"
    bundle = (Path(__file__).resolve().parents[2]
              / "webui" / "static" / "js" / "modules"
              / "20-company-charts.js").read_text(encoding="utf-8")
    assert "full.current_year != null" in bundle
    assert "cfg.current_year != null" in bundle


# ══════════════════════════════════════════════════════════════════════
# 5. the hoisted global period bar (the user's placement ask)
# ══════════════════════════════════════════════════════════════════════

def test_the_global_period_bar_is_hoisted_below_the_kpis():
    """The user's ask on /mercado/juros and /mercado/acoes/evolucao:
    "period seletor is inside the chart — move it to top outside of
    chart, below the kpis". The .67/.68 bar rendered INSIDE the first
    range_global card; the .69 hoist renders it ONCE above the
    sections (renderMercadoSubtab draws the KPI grid first, so "above
    the sections" IS "below the KPIs") — and the chart cards keep NO
    per-card global bar."""
    js = (Path(__file__).resolve().parents[2]
          / "webui" / "static" / "js" / "modules"
          / "20-company-charts.js").read_text(encoding="utf-8")
    assert "val-range-global-row" in js
    # the pre-scan hoists the FIRST range_global section's bar
    assert "globRange" in js
    # the per-card branch no longer paints a global bar (the hoist
    # owns it) — the chart card keeps only the price_range_selector
    # per-card bar
    assert "if (!sec.range_global && sec.price_range_selector)" in js
    # the CSS row owns the spacing below the KPIs
    css = (Path(__file__).resolve().parents[2]
           / "webui" / "static" / "css" / "app.css").read_text(
               encoding="utf-8")
    assert ".val-range-global-row { margin: 0 0 var(--space-4); }" in css

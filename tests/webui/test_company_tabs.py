"""tests/webui/test_company_tabs.py — [1.0.0.19] THE EMPTY-TAB HIDES.

The user's ask: "if a company doesnt have entries on option or
emprestimos, or each of the individual subtabs on company > extra — hide
that tab or subtab". The round's contract under pin:

  - webui/services/empresa/company_tabs.py — the ONE batched home of the
    existence probes (direct read-only SQL on the SAME tables the panes
    read, one connection per DB, fail-open on every missing/locked DB,
    memoized per ticker + data root);
  - the MAIN bar (company.html) — Opções hides with no chain,
    🤝 Empréstimos hides with no own-ticker lending rows, 🧩 Extra
    hides only when ALL SEVEN of its subtabs are empty (the lending
    probe no longer lights it — the Empréstimos tab is lending's own
    door since [1.0.0.10]);
  - the SUBTAB bar (tab_extra.html, served by /tab/extra) — each button
    renders only when its bucket owns data for the ticker, and the
    family's default boots on the FIRST subtab with data;
  - THE DEEP LINKS STAY LIVE — a hidden tab's URL keeps rendering the
    page's honest empty state (hiding is a NAV affordance, never a
    404 or a redirect loop);
  - FAIL-OPEN — a missing DB is NOT a "no data" verdict: every probe
    answers unknown=True so the tab whose empty names the source to
    sync stays visible.

The seeding rides the suite's own synthetic-SQLite pattern
(test_extra_lending.py's _mk_db — the real catalog machinery, all TEXT,
exactly what the sync engine inserts) plus a raw cotahist_derivatives /
subscriptions pair the b3-api catalogs don't expose an ensure_schema
for.

Run:  python -m pytest tests/webui/test_company_tabs.py -q
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _reset_memos():
    """The visibility probes are MEMOIZED per ticker (the nav renders on
    every company page load — the probes must never own the request);
    every test starts from a pristine memo so a seed inside one test
    re-answers (the same determinism contract conftest's singleton
    sweep owns for the service memos)."""
    import webui.routes.pages as _pages
    _pages._CAPS_MEMO.clear()
    from webui.services.empresa import company_tabs
    company_tabs._MEMO.clear()
    yield
    _pages._CAPS_MEMO.clear()
    company_tabs._MEMO.clear()


def _mk_db(source: str, columns: list[str],
           rows: list[tuple] | None = None) -> None:
    """A synthetic b3/<source>.db through the real catalog machinery
    (test_extra_lending.py's own helper — connect + ensure_schema, all
    TEXT; the source KEY and the TABLE name are not always the same
    string: lending → lending_open_positions …)."""
    from data_sources.b3.api.catalog import B3_TABLES, connect, ensure_schema
    table = B3_TABLES[source]["table"]
    conn = connect(source, read_only=False)
    try:
        ensure_schema(conn, source, columns)
        if rows:
            ph = ", ".join("?" * len(columns))
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(columns)})"
                f" VALUES ({ph})",
                [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


def _mk_cotahist_deriv(rows: list[tuple]) -> None:
    """A synthetic b3/cotahist.db cotahist_derivatives — the chain the
    Opções tab's own subtabs read (underlying = the issuer's root)."""
    from data_sources.b3.cotahist.catalog import db_path
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p))
    try:
        c.execute("""CREATE TABLE IF NOT EXISTS cotahist_derivatives (
            symbol TEXT, refdate TEXT, maturity TEXT, underlying TEXT,
            option_type TEXT, strike REAL)""")
        c.executemany(
            "INSERT INTO cotahist_derivatives (symbol, refdate, maturity,"
            " underlying, option_type, strike) VALUES (?, ?, ?, ?, ?, ?)",
            [tuple(r) for r in rows])
        c.commit()
    finally:
        c.close()


def _mk_dividends_subscriptions(rows: list[tuple]) -> None:
    """A synthetic b3/dividends.db subscriptions — Rights' SECOND
    source (the Histórico de subscrições renders even with zero catalog
    rights)."""
    from data_sources.b3.dividends.catalog import db_path
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p))
    try:
        c.execute("CREATE TABLE IF NOT EXISTS subscriptions ("
                  "ticker TEXT, isin_code TEXT)")
        c.executemany(
            "INSERT INTO subscriptions (ticker, isin_code)"
            " VALUES (?, ?)", [tuple(r) for r in rows])
        c.commit()
    finally:
        c.close()


INSTR_COLS = ["TckrSymb", "UndrlygTckrSymb1", "Asst", "SctyCtgyNm",
              "SgmtNm", "MktNm"]
DERIV_COLS = ["TckrSymb", "Asst", "RptDt", "OpnIntrst", "CurQty",
              "FwdPric", "SgmtNm"]
LEND_COLS = ["RptDt", "TckrSymb", "Company", "Type", "Market",
             "StockBalance", "AvgPric", "Balance", "ISIN"]
PETR_LEND_ROW = ("2026-12-16", "PETR4", "PETROLEO BRASILEIRO S.A.",
                 "DRN", "Neg. Eletrônica D+1", "108000", "35.50",
                 "3834000.00", "BRPETRACNPR6")

# every Extra source exists and answers a REAL empty for PETR4 — the
# one seed shape where hiding is honest (a missing DB is unknown, and
# unknown keeps the tab — the fail-open contract).
EMPTY_ALL_SOURCES = lambda: (   # noqa: E731 — a seed helper, not a def
    _mk_db("instruments", INSTR_COLS,
           [("PETR4", "", "", "SHARES", "CASH", "CASH")]),
    _mk_db("derivatives", DERIV_COLS, []),
    _mk_db("after_hours", ["TckrSymb", "RptDt"], []),
    _mk_dividends_subscriptions([]))


# ── the module's own contract ───────────────────────────────────────────────

def test_the_module_owns_every_check(tmp_path, monkeypatch):
    """One named check per tab/subtab (the user's ask names them all) —
    the batch answers every key in ONE dict (one connection per DB).
    Runs on an ISOLATED empty root (the repo's own database/ tree may
    carry real synced DBs — the fail-open read below needs a root that
    owns none)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    from webui.services.empresa import company_tabs
    for fn in ("has_options", "has_emprestimos", "has_termo",
               "has_after_hours", "has_stock_futures", "has_receipts",
               "has_rights", "has_warrants", "has_block_trading"):
        assert callable(getattr(company_tabs, fn)), fn
    # the empty-root read (no DB at all): db_ok False, every bucket
    # fail-open True — unknown is never "no data"
    caps = company_tabs.extra_sub_caps("ZZZZ9")
    assert caps["db_ok"] is False
    assert set(caps) == {"db_ok", "stock_futures", "receipts", "rights",
                         "warrants", "block_trading", "termo",
                         "after_hours"}
    assert all(caps[s] for s in caps if s != "db_ok")


# ── the MAIN bar: Opções / Empréstimos ──────────────────────────────────────

def test_the_options_tab_hides_without_a_chain(client):
    """No cotahist chain for the root → no 🎛️ Opções button; a root
    with options keeps it; the hidden tab's deep link still renders
    the page (the honest empty owns the story, never a 404)."""
    _mk_cotahist_deriv([
        ("VALEJ80", "2026-12-16", "2027-01-15", "VALE", "CALL", 80.0),
    ])
    r = client.get("/webui/company/VALE4")
    assert r.status_code == 200
    assert "/webui/company/VALE4/opcoes" in r.text
    r2 = client.get("/webui/company/ZZZZ4")
    assert r2.status_code == 200
    assert "/webui/company/ZZZZ4/opcoes" not in r2.text
    # THE DEEP LINK STAYS LIVE — the hidden tab's URL renders the page
    # + boots the pane (data-active-tab), never a redirect
    r3 = client.get("/webui/company/ZZZZ4/opcoes", follow_redirects=False)
    assert r3.status_code == 200
    assert 'data-active-tab="options"' in r3.text


def test_the_emprestimos_tab_hides_without_own_ticker_rows(client):
    """The 🤝 tab's own fence: a SIBLING class's lent shares (PETR3)
    never light PETR4's button; the page's OWN rows do (the honest
    empty stays at the deep link either way)."""
    EMPTY_ALL_SOURCES()
    _mk_db("lending", LEND_COLS, [
        ("2026-12-16", "PETR3", "PETROLEO BRASILEIRO S.A.", "DRN",
         "Neg. Eletrônica D+1", "55000", "36.00", "1980000.00",
         "BRPETRACNPR3"),
    ])
    r = client.get("/webui/company/PETR4")
    assert "/webui/company/PETR4/emprestimos" not in r.text
    deep = client.get("/webui/company/PETR4/emprestimos",
                      follow_redirects=False)
    assert deep.status_code == 200
    assert 'data-active-tab="emprestimos"' in deep.text
    # the OWN ticker lends → the tab lights (the memo re-answers first)
    import webui.routes.pages as _pages
    from webui.services.empresa import company_tabs
    _pages._CAPS_MEMO.clear()
    company_tabs._MEMO.clear()
    _mk_db("lending", LEND_COLS, [PETR_LEND_ROW])
    r2 = client.get("/webui/company/PETR4")
    assert "/webui/company/PETR4/emprestimos" in r2.text


# ── the SUBTAB bar: each Extra subtab gates on its own bucket ──────────────

def test_each_extra_subtab_button_hides_when_its_bucket_is_empty(client):
    """A receipts-only company: the 🧾 Receipts button renders, the
    other six hide — and the family's DEFAULT boots on the first
    subtab WITH data (a hidden 📈 Stock Future no longer owns the
    landing)."""
    EMPTY_ALL_SOURCES()
    _mk_db("instruments", INSTR_COLS, [
        ("PETR4", "", "", "SHARES", "CASH", "CASH"),
        ("PETRRCT", "PETR4", "PETR4", "RECEIPTS", "CASH", "CASH"),
    ])
    r = client.get("/api/webui/company/PETR4/tab/extra")
    assert r.status_code == 200
    assert "/webui/company/PETR4/extra/receipts" in r.text
    for slug in ("stock-future", "rights", "warrants", "block-trading",
                 "termo", "after-hours"):
        assert f"/webui/company/PETR4/extra/{slug}" not in r.text, slug
    # the default subtab is the FIRST one with data (the hidden
    # stock_futures pane renders display:none, not as the landing)
    assert 'data-subtab="receipts"' in r.text
    assert 'id="tab-extra-stock_futures"' in r.text   # the pane stays


def test_the_extra_tab_lights_on_any_single_subtab(client):
    """A termo-only company (no extra instruments at all): the 🧩
    Extra TAB renders (ANY subtab with data lights it) and only the
    🧮 Termo subtab button shows."""
    EMPTY_ALL_SOURCES()
    _mk_db("derivatives", DERIV_COLS, [
        ("PETR4T", "PETR", "2026-12-10", 100.0, 1000.0, 11500.0,
         "EQUITY FORWARD"),
    ])
    page = client.get("/webui/company/PETR4")
    assert "/webui/company/PETR4/extra" in page.text
    frag = client.get("/api/webui/company/PETR4/tab/extra")
    assert "/webui/company/PETR4/extra/termo" in frag.text
    for slug in ("stock-future", "receipts", "rights", "warrants",
                 "block-trading", "after-hours"):
        assert f"/webui/company/PETR4/extra/{slug}" not in frag.text, slug


def test_the_extra_tab_hides_when_every_subtab_is_empty(client):
    """The tab whose subtabs are ALL empty hides entirely — and the
    deep link to a hidden SUBTAB still renders its pane + the honest
    empty (the button hides, the URL stays truthful)."""
    EMPTY_ALL_SOURCES()
    page = client.get("/webui/company/PETR4")
    assert "/webui/company/PETR4/extra" not in page.text
    deep = client.get("/webui/company/PETR4/extra/termo",
                      follow_redirects=False)
    assert deep.status_code == 200
    frag = client.get("/api/webui/company/PETR4/tab/extra?sub=termo")
    assert frag.status_code == 200
    assert 'id="tab-extra-termo"' in frag.text            # the pane
    assert 'data-subtab="termo"' in frag.text             # the boot sub
    assert "/webui/company/PETR4/extra/termo" not in frag.text  # no button


def test_rights_lights_on_subscriptions_alone(client):
    """Rights' SECOND source — the B3 subscriptions history renders the
    subtab even with zero catalog rights rows (the empty-note itself
    says the history 'aparece aqui quando houver')."""
    EMPTY_ALL_SOURCES()
    _mk_dividends_subscriptions([
        ("PETR4", "BRPETRACNPR6"),
        # the issuer-root impostor never rides PETR4's page
        ("PETRAB1", "BRPETRAB1CN0"),
    ])
    frag = client.get("/api/webui/company/PETR4/tab/extra")
    assert "/webui/company/PETR4/extra/rights" in frag.text
    assert "/webui/company/PETR4/extra/warrants" not in frag.text


def test_block_trading_keeps_the_own_class_rule(client):
    """[v2.2.1.18] U3's rule on the button too: only the page's OWN
    class's lots light the subtab (PETR4M/PETR4Q on the PETR4 page —
    a sibling PETR3M is PETR3's page's data)."""
    EMPTY_ALL_SOURCES()
    _mk_db("instruments", INSTR_COLS, [
        ("PETR4", "", "", "SHARES", "CASH", "CASH"),
        ("PETR4M", "PETR4", "PETR4", "SHARES", "EQUITY BLOCK TRADING LOT",
         "CASH"),
        ("PETR3M", "PETR3", "PETR3", "SHARES", "EQUITY BLOCK TRADING LOT",
         "CASH"),
    ])
    frag = client.get("/api/webui/company/PETR4/tab/extra")
    assert "/webui/company/PETR4/extra/block-trading" in frag.text
    frag3 = client.get("/api/webui/company/PETR3/tab/extra")
    assert "/webui/company/PETR3/extra/block-trading" in frag3.text
    # and a WARRANT row lights warrants for the SAME page (any-bucket)
    _mk_db("instruments", INSTR_COLS, [
        ("PETRWRNT", "PETR4", "PETR4", "WARRANT", "CASH", "CASH"),
    ])
    import webui.routes.pages as _pages
    from webui.services.empresa import company_tabs
    _pages._CAPS_MEMO.clear()
    company_tabs._MEMO.clear()
    frag2 = client.get("/api/webui/company/PETR4/tab/extra")
    assert "/webui/company/PETR4/extra/warrants" in frag2.text


# ── fail-open + the batch's shape ───────────────────────────────────────────

def test_fail_open_missing_dbs_keep_every_tab(client):
    """A fresh root with NO DB at all — every probe answers unknown:
    the tabs render (the panes' own honest empties name the sources
    to sync; a bookmark never lands on a missing page)."""
    r = client.get("/webui/company/PETR4")
    assert r.status_code == 200
    for href in ("/opcoes", "/emprestimos", "/extra"):
        assert f"/webui/company/PETR4{href}" in r.text, href


def test_the_batch_is_memoized_per_ticker(client):
    """The probes never own the request: the batch memoizes per ticker
    (+ the data-root signature), and — [1.0.0.67] the .66 review
    round's fix (openai's P2) — the verdicts' OWN SOURCE FILES ride
    the signature: a fresh seed inside the TTL window BUSTS the memo
    (the .66 kept the stale verdict for the rest of the 5-minute TTL
    — a newly synced stock-future tab stayed hidden exactly there).
    Clearing the memo still re-answers from the DBs."""
    EMPTY_ALL_SOURCES()
    from webui.services.empresa import company_tabs
    first = company_tabs.extra_sub_caps("PETR4")
    assert first["db_ok"] is True
    assert first["termo"] is False
    # a new termo row inside the TTL window — the source fingerprint
    # moved with the file, the memo BUSTS, the verdict answers fresh
    _mk_db("derivatives", DERIV_COLS, [
        ("PETR4T", "PETR", "2026-12-10", 100.0, 1000.0, 11500.0,
         "EQUITY FORWARD"),
    ])
    second = company_tabs.extra_sub_caps("PETR4")
    assert second["termo"] is True, (
        "a same-process sync must be visible inside the TTL — the "
        "source fingerprint rides the memo key now")
    # the thin wrappers ride the SAME memoized batch (one read, many
    # answers)
    assert company_tabs.has_termo("PETR4") is True
    # clearing re-answers from the DBs
    company_tabs._MEMO.clear()
    third = company_tabs.extra_sub_caps("PETR4")
    assert third["termo"] is True


# ── the wiring contracts (the house's own string-pin style) ─────────────────

def test_the_wiring_contracts():
    """The nav wiring: pages.py delegates to the batched module (its
    fail-open strings stay), company.html gates the three links,
    tab_extra.html gates every subtab button on its bucket, and
    api.py's fragment passes the caps."""
    pages = _read("webui/routes/pages.py")
    assert "def _company_caps(ticker: str)" in pages
    assert "from webui.services.empresa.company_tabs import" in pages
    # the fail-open contract keeps its literal markers
    assert 'caps["has_proventos"] = True' in pages
    assert 'caps["has_options"] = True' in pages
    assert 'caps["has_extra"] = True' in pages
    assert "caps_res.get(\"db_ok\")" in pages
    tpl = _read("webui/templates/pages/company.html")
    for gate in ("{% if has_proventos %}", "{% if has_options %}",
                 "{% if has_lending %}", "{% if has_extra %}"):
        assert gate in tpl, gate
    extra_tpl = _read("webui/templates/partials/tab_extra.html")
    for sub in ("stock_futures", "receipts", "rights", "warrants",
                "block_trading", "termo", "after_hours"):
        assert ("{% if ec." + sub + " %}") in extra_tpl, sub
    assert 'data-subtab="{{ active_sub }}"' in extra_tpl
    api = _read("webui/routes/api.py")
    assert 'ctx["extra_caps"] = extra_sub_caps(ticker)' in api


# ── [1.0.0.20] the Opções OR: the positions-only company ────────────────────

def test_the_options_tab_lives_on_positions_alone(client):
    """[1.0.0.20] openai's review on 1.0.0.19 (P2): has_options gated
    on the cotahist CHAIN alone, but the tab's Posições/Evolução
    subtabs read the derivatives.db open-positions book — a company
    with a synced positions book and no chain rows lost the whole tab
    (the panes stayed deep-linkable; the nav never offered them). The
    OR lights the tab on either source; the ownership fence holds
    (PETRAB1 never rides PETR4's root), and a REAL-empty on both
    sides still hides."""
    from webui.services.empresa import company_tabs
    # the chain db exists and answers a REAL empty for the roots
    _mk_cotahist_deriv([])
    # the positions book: PETR4's root has open CALL series; the Asst
    # column here carries the CLASS ('PETR4' — the shape the query
    # engine's own comment names for live data), so the root probe
    # finds nothing and the LIKE discovery answers alone ([1.0.0.21]);
    # a foreign root's drift (PETRAB1, Asst 'PETRAB') rides along in
    # this shape ONLY as the fail-open direction (over-show, never a
    # hide) — the root-carrying Asst fence is pinned by the
    # [1.0.0.21] tests below
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRG36", "PETR4", "2026-12-16", "1200", "800", "0",
         "EQUITY CALL"),
        ("PETRAB1", "PETRAB", "2026-12-16", "10", "9", "0",
         "EQUITY PUT"),
    ])
    assert company_tabs.has_options("PETR4") is True
    # a root with NEITHER chain NOR positions (a real-empty on both)
    # still hides — the OR never over-shows on honest empties
    assert company_tabs.has_options("ZZZZ4") is False


def test_the_options_tab_hides_when_both_sources_read_real_empty(client):
    """[1.0.0.20] the composite's honest hide: a READABLE chain with
    no rows AND a READABLE positions book with no EQUITY CALL/PUT
    series for the root → the tab hides (the old chain-only verdict,
    now confirmed by the second source too)."""
    from webui.services.empresa import company_tabs
    _mk_cotahist_deriv([
        ("VALEJ80", "2026-12-16", "2027-01-15", "VALE", "CALL", 80.0),
    ])
    _mk_db("derivatives", DERIV_COLS, [
        # a FINANCIAL-segment row never lights the EQUITY CALL/PUT vote
        ("VALEF38", "VALE", "2026-12-16", "500", "0", "0", "FINANCIAL"),
    ])
    assert company_tabs.has_options("VALE4") is True    # the chain wins
    # ZZZZ: the chain db is readable-empty for the root and the
    # positions book carries no ZZZZ equity series → hidden
    assert company_tabs.has_options("ZZZZ4") is False


# ── [1.0.0.21] the Opções vote reads the REAL series shapes ─────────────────
# Five reviews on the 1.0.0.20 commit (P1): the positions vote read
# TckrSymb GLOB root||'[0-9]*' — root + a DIGIT — and no real B3 equity
# option series has that shape (root + a letter-or-digit + the strike
# digits: PETRG36 · PETRA215 · PETRD271). The vote matches none of them,
# so the Opções tab STILL hid over a real positions book — the 1.0.0.19
# hole the 1.0.0.20 round claimed to close. The fence now mirrors the
# Posições pane's own read (TckrSymb LIKE root% + longer-than-root +
# SgmtNm EQUITY CALL/PUT + the probe-then-filter Asst = root).

def test_the_old_glob_never_matched_a_real_option_series():
    """The review's reproduction, pinned in SQLite itself: the
    1.0.0.20 GLOB pattern answers 0 for every real series shape, while
    the pane's LIKE discovery sees each one (and never the bare root)."""
    c = sqlite3.connect(":memory:")
    try:
        for sym in ("PETRG36", "PETRA215", "PETRD271"):
            assert c.execute("SELECT ? GLOB 'PETR[0-9]*'",
                             (sym,)).fetchone()[0] == 0, sym
            assert c.execute("SELECT ? LIKE 'PETR%'",
                             (sym,)).fetchone()[0] == 1, sym
            assert c.execute("SELECT length(?) > length('PETR')",
                             (sym,)).fetchone()[0] == 1, sym
        # the bare root (the spot stock's own symbol) is never a series
        assert c.execute(
            "SELECT length('PETR') > length('PETR')").fetchone()[0] == 0
    finally:
        c.close()


def test_the_options_tab_lives_on_real_option_series(database_root):
    """PETRG36 + PETRA215 under EQUITY CALL with Asst = the underlying
    ROOT ('PETR') over a readable EMPTY chain → has_options("PETR4") is
    True (and the issuer's sibling class PETR3 reads the same root);
    a VALE series alone never lights PETR4's tab (the LIKE root fence)
    while it lights VALE4's own."""
    from webui.services.empresa import company_tabs
    _mk_cotahist_deriv([])                     # readable, REAL empty
    # a VALE-only book: PETR4 hides (no chain, no PETR series), VALE4
    # lives on its own series
    _mk_db("derivatives", DERIV_COLS, [
        ("VALEG34", "VALE", "2026-12-16", "500", "300", "0", "EQUITY CALL"),
    ])
    assert company_tabs.has_options("PETR4") is False
    assert company_tabs.has_options("VALE4") is True
    # PETR's real series land (the root-carrying Asst shape) → the
    # issuer's pages light, the sibling class included (one root)
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRG36", "PETR", "2026-12-16", "1200", "800", "0", "EQUITY CALL"),
        ("PETRA215", "PETR", "2026-12-16", "10", "9", "0", "EQUITY CALL"),
    ])
    assert company_tabs.has_options("PETR4") is True
    assert company_tabs.has_options("PETR3") is True
    # …and a root with neither source still hides (the OR never
    # over-shows on honest empties)
    assert company_tabs.has_options("ZZZZ4") is False


def test_the_options_vote_ignores_other_segments_and_the_bare_root(database_root):
    """The pane's segment fence: a FINANCIAL row (the 📈 Stock Future
    family) and an EQUITY FORWARD row (the 🧮 Termo pane) for the root
    never light the Opções tab — they are other panes' data; a bare
    root symbol is never a series either."""
    from webui.services.empresa import company_tabs
    _mk_cotahist_deriv([])
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRF38", "PETR", "2026-12-16", "500", "0", "0", "FINANCIAL"),
        ("PETR4T", "PETR", "2026-12-10", "100", "1000", "11500",
         "EQUITY FORWARD"),
        ("PETR", "PETR", "2026-12-16", "1", "1", "0", "EQUITY CALL"),
    ])
    assert company_tabs.has_options("PETR4") is False
    # the first real series lights it
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRD271", "PETR", "2026-12-16", "7", "5", "0", "EQUITY PUT"),
    ])
    assert company_tabs.has_options("PETR4") is True


def test_the_options_vote_rides_the_pane_aligned_fence():
    """The house's own string-pin style: the vote's SQL legs in order —
    the LIKE discovery, the longer-than-root leg, the EQUITY CALL/PUT
    segment — plus the probe-then-filter Asst = root branch (the
    query_engine pattern: never empty the book on an Asst that carries
    something else). The old GLOB root[0-9]* is gone for good.
    [1.0.0.23] THE FULLMATCH TWIN — SQLite GLOB has no repetition
    operator (the trailing ``*`` is ANY-sequence, and it admits a
    zero-digit strike), so the GLOB is only the cheap SQL PREFILTER:
    the candidates walk the exact regex (root + one series letter +
    ONE-OR-MORE strike digits — openai P2 + deepseek P3 on the
    1.0.0.22 commit, together)."""
    src = _read("webui/services/empresa/company_tabs.py")
    # [1.0.0.22] the three discovery legs — LIKE, longer-than-root,
    # and the SERIES-SHAPE GLOB (root + a series letter + the strike
    # digits — openai's root-prefix-neighbour P2) — then the segment
    assert ('shape = root + "[A-Z][0-9]*"' in src)
    assert ('"TckrSymb GLOB ?", seg]' in src)
    assert "length(TckrSymb) > length(?)" in src
    assert 'seg = "SgmtNm IN (\'EQUITY CALL\',\'EQUITY PUT\')"' in src
    # [1.0.0.23] the exact regex — the prefiltered candidates walk it
    assert ('shape_re = _re.compile(_re.escape(root)'
            ' + r"[A-Z][0-9]+")' in src)
    assert "hit = any(shape_re.fullmatch(c) for c in cands)" in src
    assert 'where.append("Asst = ?")' in src
    assert 'if "Asst" in avail:' in src
    # the old vote's executable shape is gone (the docstring may still
    # NAME the finding — the SQL never carries it again)
    assert 'root + "[0-9]*"' not in src
    assert "return bool(_positions_vote(root))" in src


def test_the_options_vote_refuses_a_root_prefix_neighbour(database_root):
    """[1.0.0.22] openai's P2 on the 1.0.0.21 commit: a book holding
    ONLY a root-prefix neighbour (PETRAB1 — root PETR + AB1, Asst
    'PETRAB', so the Asst = root probe finds nothing and cannot vouch)
    over-showed PETR4's tab in 1.0.0.21 (the LIKE discovery matched,
    nothing checked the series shape). The series-shape fence refuses
    it — the letter is there, the strike is not numeric; a real series
    (PETRG36) on the same book still lights the tab (never a hide)."""
    from webui.services.empresa import company_tabs
    _mk_cotahist_deriv([])
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRAB1", "PETRAB", "2026-12-16", "900", "900", "0", "EQUITY CALL"),
    ])
    assert company_tabs.has_options("PETR4") is False
    # the neighbour's own issuer page is unaffected by this vote (its
    # root is PETRAB — a 6-char symbol with no option series here)
    # …and a real series on the same book lights the tab again
    _mk_db("derivatives", DERIV_COLS, [
        ("PETRG36", "PETR", "2026-12-16", "1200", "800", "0", "EQUITY CALL"),
    ])
    assert company_tabs.has_options("PETR4") is True

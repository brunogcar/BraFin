"""tests/data_sources/ddm/test_fluxo_zero_parse_and_stamp.py —
[1.0.0.38] THE FLUXO HONESTY + THE WAF ROUND'S OWN PINS.

The user's own machine (the 1.0.0.38 reports): the /fluxo page
downloads fine, the parser answers ZERO rows under the site redesign,
and the engine masqueraded it as "No new rows to sync" with status ok
— the sync box said "concluída" while the card stayed "desatualizado"
forever (the no-new-rows branch never touched sync_state, so
freshness read the OLD stamp). The same round: the site's WAF started
403-ing the bare ddm-fetcher UA on /indices/* while the Chrome-UA
endpoints kept passing — the five BOT_HEADERS riders moved to
BROWSER_HEADERS, and the failure surfaces that said nothing ("engine
error: ?") now name their reason.

Pinned here:
  - fluxo zero-parse on a fetched page → ERROR verdict, no sync_state
    write (the single-page family's own honesty, finally shared);
  - fluxo genuinely no-new-rows (parse has rows, all old) → ok AND a
    RE-STAMPED sync_state (the check-in is the freshness — the card
    turns atualizado);
  - the fluxo parser's [1.0.0.38] signature fallback: a table with NO
    class and NO id still parses when its rows are date-shaped;
  - the focus parser's year scan reads ANY element (a <div> label),
    not just h2/h3 — the exact shape the redesign broke;
  - sync_multi_page's error/partial verdict carries a top-level
    "error" summary (no more "engine error: ?");
  - the five fetchers ride BROWSER_HEADERS (the WAF is site-wide now).
"""
from __future__ import annotations

import pytest

import data_sources.ddm.fluxo.sync_engine as fse
from data_sources.ddm.fluxo.fetcher import parse_fluxo_table
from data_sources.ddm.fluxo.catalog import connect, ensure_schema
from data_sources.ddm._base.fetcher_base import BROWSER_HEADERS


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The fresh-install machine: an isolated data root (the same
    _isolated_root pattern the DDM suites ride)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


_PAGE_OK = {"status": "ok", "html": "<html>…</html>", "synced_at":
            "2026-12-26T12:00:00+00:00"}

_ROWS = [
    {"ref_date": "2026-12-22", "estrangeiro": -1582.35,
     "institucional": 1029.81, "pessoa_fisica": 42.36,
     "inst_financeira": 519.49, "outros": -9.31},
    {"ref_date": "2026-12-23", "estrangeiro": -1.0,
     "institucional": 2.0, "pessoa_fisica": 3.0,
     "inst_financeira": 4.0, "outros": 5.0},
]


def _sync_state() -> dict:
    conn = None
    try:
        conn = connect(read_only=True)
    except FileNotFoundError:
        return {}          # the db was never created — no stamp, truthfully
    try:
        row = conn.execute(
            "SELECT slug, last_date, synced_at, row_count FROM "
            "sync_state WHERE slug='fluxo'").fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def test_zero_parse_is_an_error_not_an_ok_zero(monkeypatch):
    """[1.0.0.38] A fetched page that parses to ZERO rows is an ERROR
    (layout change, WAF shape) — never "No new rows to sync" with an
    ok face: nothing is checked, the box says FALHOU with the
    diagnostics. [1.0.0.39] the stamp the failure leaves is the
    POISON row — synced_at="" (freshness reads stale IMMEDIATELY, not
    after the stale-hours window the old success's stamp rode),
    last_date/row_count preserved from the prior row when one
    exists: never a fake "synced"."""
    monkeypatch.setattr(fse, "fetch_fluxo_page",
                        lambda force=False: dict(_PAGE_OK))
    monkeypatch.setattr(fse, "parse_fluxo_table", lambda html: [])
    out = fse.sync_all(force=True)
    assert out["status"] == "error", out
    assert "0 observações" in out["error"]
    assert "nada gravado" in out["error"]
    st = _sync_state()
    # THE POISON — the row exists, its synced_at is EMPTY (a source
    # that cannot be refreshed reads stale now), never a stamp that
    # fakes a check-in
    assert st.get("slug") == "fluxo", st
    assert st.get("synced_at") == "", st
    # fresh DB: nothing to preserve, the poison says so honestly
    assert st.get("row_count") == 0 and st.get("last_date") == "", st


def test_no_new_rows_re_stamps_the_check_in(monkeypatch):
    """[1.0.0.38] A genuinely up-to-date run (rows parsed, none new)
    still RE-STAMPS sync_state — the user's card said "desatualizado"
    for days while every sync said "concluída", because this branch
    never touched the stamp freshness reads. The check-in IS the
    freshness: synced_at=now, the table's own COUNT(*), last_date
    kept, and the result carries checked_in."""
    monkeypatch.setattr(fse, "fetch_fluxo_page",
                        lambda force=False: dict(_PAGE_OK))
    monkeypatch.setattr(fse, "parse_fluxo_table",
                        lambda html: list(_ROWS))
    # seed one landing run so latest_in_db exists and is current
    monkeypatch.setattr(fse, "_get_latest_ref_date",
                        lambda: "2026-12-23")
    out = fse.sync_all(force=False)
    assert out["status"] == "ok" and out["rows"] == 0, out
    assert out.get("checked_in") is True, out
    st = _sync_state()
    assert st.get("last_date") == "2026-12-23", st
    assert st.get("row_count") == 0, st      # the empty-table truth
    assert st.get("synced_at"), st           # THE check-in stamp


def test_the_parser_survives_a_markerless_table():
    """[1.0.0.38] THE SIGNATURE FALLBACK: the redesign took the
    class/id anchors off the page — a <table> with no class and no id
    still parses when its rows are date-shaped (the picker scores
    every table and keeps the one with the most date-valid rows)."""
    html = (
        "<html><body>"
        "<table><tr><td>nav</td><td>x</td></tr></table>"
        "<table>"
        "<tr><td>Data</td><td>Estrangeiro</td><td>Institucional</td>"
        "<td>Pessoa fisica</td><td>Inst. Financeira</td>"
        "<td>Outros</td></tr>"
        "<tr><td>22/12/2026</td><td>-1.582,35</td><td>1.029,81</td>"
        "<td>42,36</td><td>519,49</td><td>-9,31</td></tr>"
        "</table>"
        "</body></html>")
    rows = parse_fluxo_table(html)
    assert len(rows) == 1, rows
    assert rows[0]["ref_date"] == "2026-12-22"
    assert rows[0]["estrangeiro"] == -1582.35


def test_the_focus_year_scan_reads_any_element():
    """[1.0.0.38] THE YEAR IS ANYWHERE NOW: the redesign re-labeled
    the yearly tables' headings out of <h2>/<h3> — a <div> (or
    caption/strong/span…) carrying the year still anchors the table,
    which is the exact shape the user's four "no year heading found"
    lines described."""
    from data_sources.ddm.focus.fetcher import parse_focus_tables
    html = (
        "<html><body>"
        "<div class='titulo'>Projeções 2027</div>"
        "<table><tr>"
        "<td>IPCA</td><td>5,151%</td><td>5,150%</td><td>5,200%</td>"
        "<td>▲</td><td>149</td>"
        "</tr></table>"
        "</body></html>")
    rows = parse_focus_tables(html)
    assert len(rows) == 1, rows
    assert rows[0]["year"] == 2027
    assert rows[0]["indicator"] == "IPCA"
    assert rows[0]["today"] == 5.2


def test_a_multipage_failure_carries_its_own_error_summary():
    """[1.0.0.38] NO MORE "engine error: ?" (the user's own log: the
    skills' guard reads result.get(\"error\", \"?\") and the multi-page
    engines put every reason INSIDE results[slug].error — the top level
    carried none). An error/partial verdict now carries its own capped
    summary naming the first failing slugs."""
    from data_sources.ddm._base.sync_base import BaseDDMSyncEngine

    class _E(BaseDDMSyncEngine):
        SOURCE_NAME = "test"

    def _fetch(slug, force):
        return {"status": "error", "slug": slug,
                "error": "ddm.test: Client error '403 Forbidden'"}

    def _parse(html):
        return []

    conn = connect(read_only=False)
    ensure_schema(conn)
    conn.close()
    out = _E.sync_multi_page(
        catalog={"igp-m": (), "ipca": (), "inpc": ()},
        fetch_fn=_fetch, parse_pipeline_fn=_parse,
        connect_fn=lambda read_only=False: connect(
            read_only=read_only),
        ensure_schema_fn=ensure_schema,
        insert_sql="INSERT OR REPLACE INTO fluxo_observations "
                   "(ref_date) VALUES ('x')",
        row_mapper=lambda obs, slug, now: ("x",),
        force=True)
    assert out["status"] == "error", out
    assert "3/3 índices falharam" in out["error"], out["error"]
    assert "403" in out["error"], out["error"]
    assert "igp-m" in out["error"] or "inpc" in out["error"]


@pytest.mark.parametrize("modname", [
    "data_sources.ddm.inflation.fetcher",
    "data_sources.ddm.juros.fetcher",
    "data_sources.ddm.poupanca.fetcher",
    "data_sources.ddm.acoes.fetcher",
    "data_sources.ddm.dividends.fetcher",
])
def test_the_waf_family_rides_the_browser_headers(modname, monkeypatch):
    """[1.0.0.38] THE WAF IS SITE-WIDE (the user's own machine:
    /indices/* answered 403 to the bare ddm-fetcher UA while the
    Chrome-UA endpoints passed) — the five former BOT_HEADERS riders
    now send the same browser shape /fluxo proves passes. One pinned
    read per fetcher: the fetch calls BROWSER_HEADERS."""
    import importlib
    mod = importlib.import_module(modname)
    sent: dict = {}

    class _Resp:
        http_version = "HTTP/2"
        text = "<html>ok</html>"
        headers = {}

        def raise_for_status(self):
            return None

    class _Cli:
        def get(self, url, headers=None):
            sent.update(headers or {})
            return _Resp()

    monkeypatch.setattr(mod._Fetcher, "_client",
                        classmethod(lambda cls: _Cli()))
    for name in dir(mod):
        fn = getattr(mod, name)
        if name.startswith("fetch_") and callable(fn):
            import inspect
            needs_slug = any(
                p.name == "slug" and p.default is p.empty
                for p in inspect.signature(fn).parameters.values())
            out = (fn("igp-m", force=True) if needs_slug
                   else fn(force=True))
            assert out.get("status") == "ok", out
            assert sent.get("User-Agent") == \
                BROWSER_HEADERS["User-Agent"], sent
            return
    pytest.fail(f"no fetch_* entry point found in {modname}")

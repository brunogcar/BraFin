"""tests/data_sources/ddm/test_multipage_zero_obs.py — [1.0.0.9]
deepseek P2-1 — THE MULTI-PAGE ZERO-PARSE HONESTY's own pins.

The user's fresh-install diagnostics carried focus.db "tabela principal
vazia" while the DDM sync showed green — 1.0.0.8 fixed the SINGLE-page
family (focus); the MULTI-page family (inflation/juros/poupanca — the
sync_multi_page walk) had the same hole one level up, and WORSE: a page
that fetched OK but parsed to ZERO observations was silently SKIPPED —
no per_index entry, no sync_state, no error — the outer verdict stayed
"ok" while the source stayed empty forever (the old loop's comment
"Already errored above; skip." was wrong about why the branch fires: a
FETCH error lands in per_index ABOVE; a zero-parse reaching it
unerrored is a parser that found nothing).

Pinned here through the REAL inflation sync_all (the fetcher + the
parser monkeypatched at the engine's own bound names — everything
downstream, the catalog, the row mapper, the sync_state write, is the
production path), against an isolated data root:

  - one slug fetch-ok + parse → []: an ERROR entry in results naming
    "0 observações", index_failed counts it, NO sync_state row for it
    (the table never wears a fake "synced"), and the outer status is
    partial (not ok);
  - the healthy slug still lands its rows + its own sync_state (the
    honesty never costs the real sync);
  - a fetch-error slug keeps its pre-existing behavior (error entry,
    counted, no row).
"""
from __future__ import annotations

import pytest

import data_sources.ddm.inflation.sync_engine as ise
from data_sources.ddm.inflation.catalog import connect, ensure_schema
from data_sources.ddm.inflation.catalog import INDEX_CATALOG


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The fresh-install machine: an isolated data root (the same
    _isolated_root pattern the DDM/b3 suites ride)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _counts() -> tuple[int, int, list[str]]:
    """(index_observations rows, sync_state rows, the sync_state slugs)
    through the REAL inflation catalog — the "nada gravado" claim is a
    table read, not an assumption."""
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        obs = conn.execute(
            "SELECT COUNT(*) FROM index_observations").fetchone()[0]
        st = conn.execute(
            "SELECT slug FROM sync_state").fetchall()
        return obs, len(st), [r["slug"] for r in st]
    finally:
        conn.close()


def test_one_zero_parse_slug_is_an_error_entry_not_a_silent_skip(
        monkeypatch):
    """[1.0.0.9] THE PIN — the ipca page FETCHES (html present) but its
    parse answers ZERO rows: the results dict carries an ERROR entry
    naming "0 observações", indices_failed counts it, the outer status
    is partial — and NO sync_state row lands for the slug (the old
    code vanished it silently with the outer ok). The healthy slug
    still lands its rows and its own sync_state."""
    bad = list(INDEX_CATALOG.keys())[0]
    good = list(INDEX_CATALOG.keys())[1]
    others = [s for s in INDEX_CATALOG if s not in (good, bad)]

    def _fake_fetch(slug, force=False):
        if slug == bad:
            return {"status": "ok", "html": "<html>um layout que o "
                                             "parser nao reconhece</html>"}
        return {"status": "ok", "html": "<html>o layout bom</html>"}

    def _fake_parse(html):
        if "layout bom" in html:
            return [{
                "ref_date": "2026-11", "month_value": 0.5,
                "year_acumulado": 4.2, "acumulado_12m": 4.1,
            }]
        return []                      # the zero-parse the pin hunts

    monkeypatch.setattr(ise, "fetch_index_page", _fake_fetch)
    monkeypatch.setattr(ise, "parse_historical_table", _fake_parse)

    res = ise.sync_all(force=True)

    assert res["status"] == "partial"            # not "ok"
    assert res["indices_failed"] == 1
    # every OTHER slug (good + any others) still lands its row
    assert res["indices_synced"] == len(INDEX_CATALOG) - 1
    err = res["results"][bad]
    assert err["status"] == "error"
    assert "0 observações" in err["error"]
    ok = res["results"][good]
    assert ok["status"] == "ok" and ok["rows"] == 1
    # every healthy slug landed its row; the zero-parse slug wrote NOTHING
    obs, n_state, state_slugs = _counts()
    assert obs == len(INDEX_CATALOG) - 1
    assert n_state == len(INDEX_CATALOG) - 1
    assert bad not in state_slugs
    assert good in state_slugs


def test_the_all_zero_parse_run_is_an_error_never_ok(monkeypatch):
    """The whole-catalog zero-parse (the WAF/layout-change outage): the
    run is an HONEST error — indices_failed counts every slug, the
    outer status is error, and NOTHING is written (no observations, no
    sync_state — the sources keep their unsynced face)."""
    monkeypatch.setattr(
        ise, "fetch_index_page",
        lambda slug, force=False: {"status": "ok", "html": "<html>x</html>"})
    monkeypatch.setattr(
        ise, "parse_historical_table", lambda html: [])

    res = ise.sync_all(force=True)

    assert res["status"] == "error"
    assert res["indices_synced"] == 0
    assert res["indices_failed"] == len(INDEX_CATALOG)
    assert all(r["status"] == "error" and "0 observações" in r["error"]
               for r in res["results"].values())
    obs, n_state, _ = _counts()
    assert (obs, n_state) == (0, 0)

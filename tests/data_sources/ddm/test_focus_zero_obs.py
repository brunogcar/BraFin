"""tests/data_sources/ddm/test_focus_zero_obs.py — [1.0.0.8] THE
ZERO-OBSERVATION HONESTY's own pins.

The user's fresh-install report (the live truth this file guards):
"focus.db (ddm) 32 KB · tabela principal vazia" — the sync RAN, the
page fetch failed-or-parsed-to-zero on their machine, yet the flow
answered ok/0-rows WITH sync_state written: the source read "synced"
while the table stayed empty forever (a silent failure wearing the ok
face — exactly the fresh-install diagnostics the report carried).
Live from the sandbox the same fetch+parse answers 48 observations,
so the failure is environmental — but the flow must SAY so instead
of writing an ok verdict over an empty table.

Pinned here through the REAL focus sync_all (the fetcher + the parser
monkeypatched at the sync_engine's own bound names — everything
downstream, the catalog, the row mapper, the sync_state write, is the
production path), against an isolated data root:

  - fetch ok + html present + parse → []: an ERROR verdict naming "0
    observações", NOTHING in focus_observations — and a POISONED
    sync_state row ([1.0.0.39]: synced_at="" — the source reads stale
    immediately; the old "no row" contract let the last success's
    stamp keep the card green through the stale-hours window);
  - a fetch error page: the upstream error dict returns untouched
    (the pre-existing behavior, preserved);
  - the happy path (2 observations): ok + 2 rows + the sync_state row
    with the row count — the honesty must never cost the real sync.
"""
from __future__ import annotations

import pytest

import data_sources.ddm.focus.sync_engine as fse
from data_sources.ddm.focus.catalog import connect, ensure_schema


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The fresh-install machine: an isolated data root (the report is
    exactly a fresh install's focus.db — the _isolated_root pattern
    from tests/data_sources/b3/api/test_instruments_rescue.py, adapted
    to the DDM catalog chain)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _table_counts() -> tuple[int, int]:
    """(focus_observations rows, sync_state rows) through the REAL
    focus catalog — the "nada gravado" claim is a table read, not an
    assumption."""
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        obs = conn.execute(
            "SELECT COUNT(*) FROM focus_observations").fetchone()[0]
        st = conn.execute(
            "SELECT COUNT(*) FROM sync_state").fetchone()[0]
        return obs, st
    finally:
        conn.close()


def test_zero_parse_is_an_error_not_an_ok_zero(monkeypatch):
    """[1.0.0.8] THE PIN — the page fetches (html present), the parser
    answers ZERO rows: the verdict is ERROR naming "0 observações",
    focus_observations stays at 0, and the sync_state row is the
    [1.0.0.39] POISON — synced_at="" (never a fake "synced"; the
    source reads stale the moment the check-in fails)."""
    monkeypatch.setattr(
        fse, "fetch_focus_page",
        lambda force=False: {"status": "ok", "html": "<html>um documento"
                                                  " que o parser nao "
                                                  "reconhece</html>"})
    monkeypatch.setattr(fse, "parse_focus_tables", lambda html: [])
    # [1.0.0.39] THE QUICK-RETRY LADDER'S 2s×2 SLEEPS ARE PATCHED OUT
    # (the durations round: this pin was the default tier's slowest at
    # 4.00s of PURE wall-clock sleep — the ladder's contract is the
    # CALL PATTERN, not the clock; the ladder pin itself already
    # asserts the sleep schedule against a patched time.sleep)
    import time as _time
    slept: list[float] = []
    monkeypatch.setattr(_time, "sleep", lambda s: slept.append(s))
    # the schema exists (the migration pre-flight would create it too —
    # this keeps the pin independent of that ordering)
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
    finally:
        conn.close()

    res = fse.sync_all(force=True)

    assert res["status"] == "error"
    assert "0 observações" in res["error"]
    assert res["fetched_html_len"] > 0          # the page WAS downloaded
    # focus_observations 0 rows; the poison stamp — synced_at EMPTY
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        assert conn.execute(
            "SELECT COUNT(*) FROM focus_observations").fetchone()[0] == 0
        row = conn.execute(
            "SELECT synced_at FROM sync_state WHERE slug='focus'"
        ).fetchone()
        assert row and row["synced_at"] == ""   # THE poison
    finally:
        conn.close()


def test_upstream_fetch_error_returns_untouched(monkeypatch):
    """The pre-existing contract, preserved: a fetch error page returns
    upstream (the zero-observation verdict is a NEW failure class, not
    a rewrite of the old one)."""
    monkeypatch.setattr(
        fse, "fetch_focus_page",
        lambda force=False: {"status": "error", "error": "WAF bloqueou"})

    res = fse.sync_all(force=True)

    assert res == {"status": "error", "error": "WAF bloqueou"}
    assert _table_counts() == (0, 0)


def test_the_happy_path_still_writes_rows_and_sync_state(monkeypatch):
    """The honesty must never cost the real sync: 2 observations → ok,
    2 focus_observations rows, the sync_state row carrying the count."""
    monkeypatch.setattr(
        fse, "fetch_focus_page",
        lambda force=False: {"status": "ok", "html": "<html>4 tabelas"
                                                  " anuais</html>"})
    monkeypatch.setattr(
        fse, "parse_focus_tables",
        lambda html: [
            {"year": 2026, "indicator": "IPCA", "four_weeks_ago": 3.9,
             "one_week_ago": 3.8, "today": 3.7, "comparison": "down",
             "respondents": 149},
            {"year": 2026, "indicator": "Selic", "four_weeks_ago": 10.5,
             "one_week_ago": 10.4, "today": 10.3, "comparison": "down",
             "respondents": 130},
        ])

    res = fse.sync_all(force=True)

    assert res["status"] == "ok"
    assert res["rows"] == 2
    assert res["ref_date"]                    # the result extra survives
    obs, st = _table_counts()
    assert obs == 2
    assert st == 1
    conn = connect(read_only=False)
    try:
        row = conn.execute(
            "SELECT slug, row_count FROM sync_state").fetchone()
        assert row["slug"] == "focus"
        assert row["row_count"] == 2
    finally:
        conn.close()

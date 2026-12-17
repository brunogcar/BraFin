"""tests/webui/test_engines.py — the data-root + DB-source + sync
contracts, COMPACT ([1.0.0.1] the suite's massive reduction: the
152-test engine battery is retired; what lives here is the ONE data
root chain — renamed to DATABASE_ROOT this round — the DB-source gate,
the preflight inventory drift guard, and the sync/BDRx seed
contracts).

Run:  python -m pytest tests/webui/test_engines.py -q"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.webui.conftest import REPO

from data_sources._base.catalog import (
    DB_SOURCE_EXTERNAL,
    DB_SOURCE_FILE,
    data_file,
    db_source,
    db_url_masked,
    resolve_data_root,
)


# ═════════════════════════════════════════════════════════════════════════════
# THE ONE DATA-ROOT CHAIN — [1.0.0.1] renamed: cfg.database_root reads
# DATABASE_ROOT; the label is "config"; the fallback is cwd/database
# ═════════════════════════════════════════════════════════════════════════════

def _clean(monkeypatch):
    """The ambient environment never leaks in (the contract is
    env-driven — every test starts from the documented default)."""
    for key in ("WEBUI_DB_SOURCE", "WEBUI_DB_URL", "WEBUI_DATA_ROOT"):
        monkeypatch.delenv(key, raising=False)


def test_the_data_root_resolution_is_pinned():
    """The env/config/cwd-fallback chain (external review's
    silent-fork finding) — pinned both ways: the env var BEATS the
    config, and the fallback only fires when core.config is
    unimportable (the loud stderr warning rides along)."""
    import data_sources._base.catalog as catalog

    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("WEBUI_DATA_ROOT", str(Path("/tmp/zzz-root")))
        assert catalog.data_root_source() == "env"
        d = catalog.data_dir("ddm")
        assert str(d) == str(Path("/tmp/zzz-root/ddm"))
        assert d.exists()  # created (idempotent mkdir stays)
    # without the env, the config wins — and the source label is the
    # product's own ("config", the agent heritage name is gone)
    assert catalog.data_root_source() == "config"


def test_env_root_beats_the_config(monkeypatch, tmp_path):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    assert resolve_data_root() == (tmp_path, "env")


def test_the_config_default_is_the_repo_database(monkeypatch):
    """[1.0.0.1] THE RENAMED CHAIN's own pin: with nothing set, the
    root is the repo's database/ (the slim config's default — the
    attribute is cfg.database_root) and the label reads "config"."""
    _clean(monkeypatch)
    from core.config import cfg
    root, src = resolve_data_root()
    assert (root, src) == (Path(cfg.database_root), "config")
    assert root == REPO / "database"


def test_a_machine_wide_database_root_does_not_poison_the_run():
    """[1.0.0.4] THE USER'S OWN FAILURE, PINNED AT THE PROCESS LEVEL:
    the Windows run broke the pin above with a poison riding the
    PROCESS environment — cfg is an IMPORT-TIME singleton, so a
    machine-wide DATABASE_ROOT set for the parent agent project
    (observed: D:\\mcp\\agent\\memory_db) baked the agent's data root
    in before the first test's _clean ever ran. The root conftest
    purges the knob at ITS import time — before any test module — so
    even a dirty shell bakes the default. This reruns the pin above in
    a SUBPROCESS with the poison variable planted, proving the guard
    holds process-wide (the exact failure, now impossible)."""
    import subprocess
    import sys
    env = dict(os.environ)
    env["DATABASE_ROOT"] = "D:/mcp/agent/memory_db"   # the observed leak
    proc = subprocess.run(
        [sys.executable, "-m", "pytest",
         "tests/webui/test_engines.py",
         "-k", "config_default_is_the_repo_database", "-q"],
        cwd=str(REPO), env=env, capture_output=True, text=True,
        timeout=300,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr


def test_the_repo_env_file_can_not_re_poison_the_bake(tmp_path):
    """[1.0.0.5] THE SECOND HALF OF THE USER'S WINDOWS FAILURE: the
    1.0.0.4 purge cleaned the process environment, but core.config
    re-loads the repo's own .env with override=True at ITS import — a
    repo-local DATABASE_ROOT line (the observed machine carried
    D:/mcp/agent/memory_db there) re-inserted the poison AFTER the
    purge, so BOTH pins above kept failing. The root conftest
    neutralizes the loader at ITS import time — before any test module,
    therefore before the first core.config import — so the machine's
    own .env can never re-insert anything (the APP still honors .env;
    the SUITE is hermetic). This pins the mechanism from the suite's
    side: the load_dotenv the conftest installs swallows a REAL
    poison file whole."""
    import dotenv
    poison = tmp_path / "poison.env"
    poison.write_text(
        "DATABASE_ROOT=D:/mcp/agent/memory_db\n"
        "WEBUI_DATA_ROOT=D:/mcp/agent/memory_db\n",
        encoding="utf-8")
    dotenv.load_dotenv(poison, override=True)   # the conftest's patched call
    assert "DATABASE_ROOT" not in os.environ    # nothing re-inserted
    assert "WEBUI_DATA_ROOT" not in os.environ


def test_a_relative_database_root_absolutizes_against_the_repo(
        monkeypatch):
    """[1.0.0.1] openai/claude P2 (adjudicated TRUE): a RELATIVE
    DATABASE_ROOT used to ride the cwd after core.config's own second
    load_dotenv re-overrode the launcher's absolutized value. The
    absolutization now lives INSIDE core.config — the one place.

    [1.0.0.3] THE PLATFORM TRUTH (the user's Windows run broke the
    POSIX-only pin): "absolute" is a PLATFORM verdict, not a string
    prefix — '/opt/…' is THE absolute form on POSIX but a
    drive-RELATIVE path on Windows (it absolutizes onto the repo's own
    drive there), and the Windows drive form 'D:/…' is the absolute
    one on Windows but a two-segment RELATIVE path on POSIX. The pin
    answers each platform's own pair — the suite is green wherever
    pytest runs it."""
    import sys
    _clean(monkeypatch)
    from core.config import _absolutize, _REPO_ROOT
    out = _absolutize("database")
    assert out == (_REPO_ROOT / "database").resolve()
    assert out.is_absolute()
    if sys.platform == "win32":
        # '/opt/…' has a root but NO drive: not absolute on Windows —
        # it rides the repo's own drive prefix when absolutized
        drive = _REPO_ROOT.drive                    # e.g. 'D:'
        assert _absolutize("/opt/brafin-data") == \
            Path(f"{drive}/opt/brafin-data")
        # the Windows drive form IS the absolute one here — untouched
        assert _absolutize("D:/opt/brafin-data") == Path("D:/opt/brafin-data")
    else:
        # POSIX: '/opt/…' rides untouched (the original pin); the
        # Windows drive form is RELATIVE here — no drive, two segments
        assert _absolutize("/opt/brafin-data") == Path("/opt/brafin-data")
        # [1.0.0.4] the comment's own claim, pinned at last (the
        # 1.0.0.3 review's "one small omission"): the drive form has
        # no leading '/' on POSIX — it absolutizes REPO-RELATIVE (two
        # segments under the repo root), never a cwd-relative ride
        assert _absolutize("D:/opt/brafin-data") == \
            (_REPO_ROOT / "D:/opt/brafin-data").resolve()


def test_data_dir_follows_the_same_root(monkeypatch, tmp_path):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    from data_sources._base.catalog import data_dir
    assert data_dir("cvm") == tmp_path / "cvm"
    assert (tmp_path / "cvm").is_dir()   # data_dir keeps its mkdir contract


def test_data_root_source_is_the_label_half(monkeypatch, tmp_path):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    from data_sources._base.catalog import data_root_source
    assert data_root_source() == "env"


# ── the JSON stores follow the ONE chain (the wave-2 fork proof) ────────────

def test_settings_path_honors_webui_data_root(monkeypatch, tmp_path):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    from webui.services.settings import _settings_path
    assert _settings_path() == tmp_path / "webui_settings.json"


def test_portfolio_path_honors_webui_data_root(monkeypatch, tmp_path):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    from webui.services.portfolio import _portfolio_path
    assert _portfolio_path() == tmp_path / "webui_portfolio.json"


def test_data_file_never_mkdirs(monkeypatch, tmp_path):
    # The diagnostics contract: resolving a store's path must never
    # leave an empty tree behind (the preflight panel probes freely).
    _clean(monkeypatch)
    fresh = tmp_path / "fresh-root"
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(fresh))
    assert data_file("webui_settings.json") == fresh / "webui_settings.json"
    assert not fresh.exists()


def test_isin_fetcher_rides_the_one_chain(monkeypatch, tmp_path):
    """[1.0.0.1] minimax P2-11 (adjudicated TRUE): isin_fetcher read
    cfg directly — WEBUI_DATA_ROOT (the documented knob) never moved
    isin_index.db while every other B3 catalog followed it. It rides
    data_dir("b3") now."""
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(tmp_path))
    from data_sources.cvm.bridge.isin_fetcher import isin_db_path
    assert isin_db_path() == tmp_path / "b3" / "isin_index.db"


# ═════════════════════════════════════════════════════════════════════════════
# THE DB-SOURCE CONTRACT (§9b)
# ═════════════════════════════════════════════════════════════════════════════

def test_default_source_is_file(monkeypatch):
    _clean(monkeypatch)
    assert db_source() == (DB_SOURCE_FILE, None)


def test_file_source_with_a_staged_url_returns_it_untouched(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DB_SOURCE", "FILE ")   # case/space folded
    monkeypatch.setenv("WEBUI_DB_URL",
                       "postgresql://u:p@localhost:5432/brafin")
    assert db_source() == (DB_SOURCE_FILE,
                           "postgresql://u:p@localhost:5432/brafin")


def test_external_requires_a_url(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    try:
        db_source()
        raise AssertionError("external without a URL must fail loud")
    except ValueError as e:
        assert "WEBUI_DB_URL" in str(e)


def test_external_is_postgresql_only(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", "mysql://u:p@localhost/db")
    try:
        db_source()
        raise AssertionError("a non-PostgreSQL URL must fail loud")
    except ValueError as e:
        assert "PostgreSQL" in str(e)


def test_external_postgres_url_is_recognized(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", "postgresql://u:p@db:5432/brafin")
    assert db_source() == (DB_SOURCE_EXTERNAL,
                           "postgresql://u:p@db:5432/brafin")
    monkeypatch.setenv("WEBUI_DB_URL", "postgres://u:p@db:5432/brafin")
    assert db_source() == (DB_SOURCE_EXTERNAL,
                           "postgres://u:p@db:5432/brafin")


def test_unknown_source_fails_loud(monkeypatch):
    _clean(monkeypatch)
    monkeypatch.setenv("WEBUI_DB_SOURCE", "externel")   # the typo case
    try:
        db_source()
        raise AssertionError("a typo'd source must fail loud")
    except ValueError as e:
        assert "WEBUI_DB_SOURCE" in str(e)


def test_the_url_never_echoes_credentials():
    assert db_url_masked("postgresql://user:secret@db:5432/brafin") == \
        "postgresql://…@db:5432/brafin"
    assert db_url_masked("postgresql://no-creds/db") == "postgresql://no-creds/db"
    assert db_url_masked(None) == ""


# ═════════════════════════════════════════════════════════════════════════════
# THE PREFLIGHT INVENTORY + THE SYNC CONTRACTS
# ═════════════════════════════════════════════════════════════════════════════

def test_preflight_db_inventory_does_not_drift_from_upstream():
    """preflight.py hand-mirrors the sync engines' DB inventory — this
    pins the mirror: every mirrored (domain, file) must still be a DB
    the data_sources tree references, and every mirrored table must
    still exist upstream. An upstream rename fails HERE first."""
    import re as _re
    from webui.services.preflight import _db_inventory

    src = []
    for dirpath, dirnames, filenames in os.walk(
            Path(__file__).resolve().parents[2] / "data_sources"):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for fn in filenames:
            if fn.endswith(".py"):
                with open(Path(dirpath) / fn,
                          encoding="utf-8-sig") as _fh:
                    src.append(_fh.read())
    upstream = "\n".join(src)

    drift: list[str] = []
    for spec in _db_inventory():
        where = f"{spec['domain']}/{spec['file']}"
        if spec["file"] not in upstream:
            drift.append(f"{where}: the .db file is not referenced by any "
                         f"data_sources module anymore (renamed upstream?)")
        for tbl in spec["tables"]:
            if not _re.search(r"\b" + _re.escape(tbl) + r"\b", upstream):
                drift.append(f"{where}: table '{tbl}' does not exist "
                             f"upstream (renamed?)")
    assert not drift, (
        "preflight's DB inventory drifted from data_sources (update "
        "webui/services/preflight.py's _db_inventory to match "
        "upstream — the panel was about to report phantom 'tabelas "
        "ausentes'):\n  " + "\n  ".join(drift))


def test_sync_all_force_param_reaches_the_service():
    """?force=1 → trigger_sync_all(stale_only=False)."""
    from fastapi.testclient import TestClient
    from webui.app import create_app
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    calls: list[bool] = []

    from webui.routes import sync as syncmod
    orig = syncmod._sync_service.trigger_sync_all

    def _spy(stale_only=True):
        calls.append(stale_only)
        return {"started": [], "skipped_fresh": 0, "already_running": 0,
                "total_sources": 0}

    syncmod._sync_service.trigger_sync_all = _spy
    try:
        assert client.post("/api/webui/sync/all").status_code == 200
        assert client.post("/api/webui/sync/all?force=1").status_code == 200
    finally:
        syncmod._sync_service.trigger_sync_all = orig
    assert calls == [True, False]


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.6] THE B3 FAMILY AT THE SYNC DOORS — the registry, the freshness
# walk and the status table's own union (the user's report: the B3 dbs
# "are not on the option to force sync" — a fresh machine's first sync).
# The two DB-reading pins ride the database_root fixture (an isolated
# empty root — the same discipline the rest of this file keeps).
# ═════════════════════════════════════════════════════════════════════════════

def test_the_b3_family_joins_the_syncable_registry():
    """[1.0.0.6] the four B3 sources the Sync page was missing (the
    user's report: the diagnostics panel lists instruments/trades/
    after_hours/index/isin, but the force-sync table never showed
    them): trades + after-hours join the CSV-family registry, and
    b3-index/b3-isin — the two local-engine sources — join it too."""
    from webui.services.sync import syncable_sources
    src = set(syncable_sources())
    for s in ("b3-api-trades", "b3-api-after-hours", "b3-index",
              "b3-isin", "b3-api-instruments", "b3-api-derivatives"):
        assert s in src, s


def test_freshness_probes_the_b3_family(database_root):
    """[1.0.0.6] the six keys the walk never probed — a key with no
    row meant no Sincronizar button on the Sync page."""
    from skills._freshness import get_freshness
    fresh = get_freshness()
    for k in ("b3-api-instruments", "b3-api-trades", "b3-api-after-hours",
              "b3-api-derivatives", "b3-index", "b3-isin"):
        assert k in fresh, k


def test_the_status_table_unions_every_syncable_source(database_root):
    """[1.0.0.6] the never-synced sources get their row (and their
    button): the rows union the registry now, not the freshness dict
    alone — the first sync of a fresh machine is the whole point."""
    from webui.routes import sync as syncmod
    rows = {r["source"]: r for r in syncmod._status_rows()}
    for s in ("b3-api-trades", "b3-index", "b3-isin"):
        assert s in rows, s
        assert rows[s]["can_sync"] is True
        assert rows[s]["last_sync"] == "—"


class TestBdrxSeed:
    def test_bdrx_tickers_reads_the_index(self, tmp_path, monkeypatch):
        import data_sources.b3.dividends.sync_engine as se
        monkeypatch.setattr(
            "data_sources.b3.index.query_engine.index",
            lambda code: {"status": "ok", "constituents": [
                {"ticker": "AAPL34"}, {"ticker": "MSFT34"},
                {"ticker": "aapl34"}]})
        tks = se._bdrx_tickers()
        assert tks == ["AAPL34", "MSFT34"]      # upper + deduped + sorted

    def test_sync_all_unions_the_bdrx_universe(self, tmp_path, monkeypatch):
        """[1.0.0.8] The BDRX union + the ROOT execution universe: the
        BDRX constituents join the targets as before, but the EXECUTION
        now normalizes to the issuing root (the proventos API answers
        per ROOT — PETR serves PETR3/PETR4/PETR11 at once), so AAPL34
        and PETR4 each fetch as their root exactly once (the [1.0.0.8]
        bulk repair; see tests/data_sources/b3/api/test_dividends_bulk.py
        for the full pin family)."""
        import data_sources.b3.dividends.sync_engine as se
        monkeypatch.setattr(se, "_tracked_tickers", lambda: ["PETR4"])
        monkeypatch.setattr(se, "_acoes_tickers", lambda: [])
        monkeypatch.setattr(se, "_bdrx_tickers",
                            lambda: ["AAPL34", "PETR4"])
        # hermetic catalog read (a machine with instruments.db would
        # otherwise union the whole market into the pin)
        monkeypatch.setattr(se, "_catalog_roots", lambda: [])
        called: list[str] = []

        def _fake_sync(ticker="", force=False, trace_id=""):
            called.append(ticker)
            return {"status": "empty", "ticker": ticker}

        monkeypatch.setattr(se, "sync", _fake_sync)
        res = se.sync_all(force=True)
        assert res["status"] == "ok"
        assert sorted(set(called)) == ["AAPL", "PETR"]
        assert called.count("PETR") == 1
        assert res["catalog_unavailable"] is True

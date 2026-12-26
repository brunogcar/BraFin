"""tests/data_sources/test_pg_external.py — [1.0.0.41] the external
read layer's own pins, over a REAL embedded PostgreSQL.

The rig (`pgserver` + `psycopg`) boots an actual server per session
(the same PostgreSQL the user runs, minus the port); when either
package is missing the module SKIPS cleanly (the suite stays
hermetic; the CI full tier carries the rig). What is proven here is
the chain the user flips on: migrate → verify → dual-read through
the REAL query engines → the write refusal.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

pytestmark = pytest.mark.full

pgserver = pytest.importorskip("pgserver")
pytest.importorskip("psycopg")

import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    """A data root with fluxo.db + ettj.db + the portfolio store, an
    embedded PostgreSQL, and the migrated copy."""
    import os

    root = Path(
        tmp_path_factory.mktemp("pg_rig_root"))
    os.environ["WEBUI_DATA_ROOT"] = str(root)
    os.environ.pop("WEBUI_DB_SOURCE", None)

    ddm = root / "ddm"
    ddm.mkdir(parents=True)
    c = sqlite3.connect(ddm / "fluxo.db")
    c.executescript(
        "CREATE TABLE fluxo_observations ("
        "ref_date TEXT NOT NULL, estrangeiro REAL, institucional REAL,"
        "pessoa_fisica REAL, inst_financeira REAL, outros REAL,"
        "synced_at TEXT, PRIMARY KEY (ref_date));"
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY,"
        "last_date TEXT, synced_at TEXT, row_count INTEGER);")
    for d, e in (("2026-12-21", -407.96), ("2026-12-18", 2556.44)):
        c.execute("INSERT INTO fluxo_observations "
                  "VALUES (?,?,?,?,?,?,?)",
                  (d, e, 100.0, 42.36, 519.49, -9.31, "x"))
    c.execute("INSERT INTO sync_state VALUES "
              "('fluxo','2026-12-21','2026-12-26T10:00:00+00:00',2)")
    c.commit()
    c.close()

    anb = root / "anbima"
    anb.mkdir(parents=True)
    c = sqlite3.connect(anb / "ettj.db")
    c.executescript(
        "CREATE TABLE ettj_observations (ref_date TEXT NOT NULL,"
        "vertex_days INTEGER NOT NULL, curve TEXT NOT NULL, rate REAL,"
        "PRIMARY KEY (ref_date, vertex_days, curve));"
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY,"
        "last_date TEXT, synced_at TEXT, row_count INTEGER);")
    for v in (126, 252, 504):
        c.execute("INSERT INTO ettj_observations "
                  "VALUES ('2026-12-24', ?, 'pref', ?)",
                  (v, 13.0 + v / 100.0))
    c.execute("INSERT INTO sync_state VALUES "
              "('ettj','2026-12-24','2026-12-26T10:00:00+00:00',3)")
    c.commit()
    c.close()
    (root / "webui_portfolio.json").write_text(
        json.dumps({"users": []}), encoding="utf-8")

    server = pgserver.get_server(
        Path(tempfile.mkdtemp(prefix="pg_rig_srv_")))
    url = server.get_uri()

    from database import migrate_pg
    assert migrate_pg.main([url, "--json-stores"]) == 0
    assert migrate_pg.main([url, "--verify"]) == 0

    # flip external for the module's tests (the tests run in the
    # main thread — the per-thread pool rides it)
    old = (os.environ.get("WEBUI_DB_SOURCE"),
           os.environ.get("WEBUI_DB_URL"))
    os.environ["WEBUI_DB_SOURCE"] = "external"
    os.environ["WEBUI_DB_URL"] = url
    from data_sources._base import pg as pgmod
    yield {"url": url, "root": root}

    os.environ["WEBUI_DB_SOURCE"] = old[0] or ""
    if old[0] is None:
        os.environ.pop("WEBUI_DB_SOURCE", None)
    if old[1] is None:
        os.environ.pop("WEBUI_DB_URL", None)
    else:
        os.environ["WEBUI_DB_URL"] = old[1]
    pgmod.close_external_pools()
    os.environ.pop("WEBUI_DATA_ROOT", None)


def test_the_real_engines_read_the_server(rig):
    from data_sources.ddm.fluxo.query_engine import fluxo_data
    res = fluxo_data()
    assert res["status"] == "ok"
    assert res["count"] == 2
    dates = [o["ref_date"] for o in res["observations"]]
    assert dates == ["2026-12-18", "2026-12-21"]
    assert res["observations"][1]["estrangeiro"] == pytest.approx(-407.96)

    from data_sources.anbima.query_engine import family_snapshot
    snap = family_snapshot("pref", dates=1)
    assert snap["status"] == "ok"
    assert len(snap["curves"][0]["observations"]) == 3


def test_the_freshness_probes_read_the_server(rig, monkeypatch):
    # the root conftest's env isolation deletes WEBUI_DATA_ROOT
    # per-test — pin the rig root for THIS walk
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
    from skills._freshness import get_freshness
    fr = get_freshness()
    assert fr.get("ddm-fluxo", "").startswith("2026-12-26"), fr.get("ddm-fluxo")
    assert fr.get("anbima-ettj", "").startswith("2026-12-26"), fr.get("anbima-ettj")


def test_writes_refuse_loudly(rig):
    from data_sources._base.pg import WriteNotSupported
    from data_sources.ddm.fluxo.catalog import connect
    c = connect(read_only=True)
    with pytest.raises(WriteNotSupported):
        c.execute("INSERT INTO fluxo_observations "
                  "VALUES ('x', 1, 1, 1, 1, 1, 'x')")
    with pytest.raises(WriteNotSupported):
        c.execute("DELETE FROM fluxo_observations")


def test_the_translate_layer():
    from data_sources._base.pg import _translate
    assert _translate("SELECT * FROM t WHERE k = ?") == \
        "SELECT * FROM t WHERE k = %s"
    out = _translate(
        "SELECT strftime('%Y-%m', ref_date) AS m FROM t "
        "GROUP BY strftime('%Y-%m', ref_date)")
    assert "to_char((ref_date)::date, 'YYYY-MM')" in out
    assert "strftime" not in out
    out = _translate("SELECT synced_at FROM sync_state "
                     "ORDER BY rowid DESC LIMIT 1")
    assert "ORDER BY ctid DESC LIMIT 1" in out
    out = _translate("PRAGMA busy_timeout=5000")
    assert "PRAGMA" in out            # swallowed by the cursor, not
    # here — the translate layer keeps PRAGMA for the cursor's own
    # no-op branch


def test_the_migration_is_idempotent(rig, monkeypatch):
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    from database import migrate_pg
    assert migrate_pg.main([rig["url"], "--json-stores"]) == 0
    assert migrate_pg.main([rig["url"], "--verify"]) == 0

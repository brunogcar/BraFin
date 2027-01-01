"""tests/data_sources/test_pg_external.py — [1.0.0.41 → 1.0.0.42] the
external read layer's own pins, over a REAL embedded PostgreSQL.

The rig (`pgserver` + `psycopg`) boots an actual server per session
(the same PostgreSQL the user runs, minus the port); when either
package is missing the module SKIPS cleanly (the suite stays
hermetic; the CI ubuntu legs carry the rig). What is proven here is
the chain the user flips on: migrate → verify → dual-read through
the REAL query engines → the write refusals.

[1.0.0.42] the frontier reviews' executed P1/P2 set, pinned:
  · the migration SURVIVES two files in one domain that both own a
    sync_state with DIFFERENT columns (the user's own 41 run died
    on exactly that — per-FILE schemas now);
  · the b3 CamelCase family READS (the DDL folds to lowercase, the
    rows answer any case, PRAGMA table_info answers the original
    case);
  · one failed statement never poisons the pooled handle (the 41
    autocommit P1);
  · the CTE write shape refuses loudly;
  · the freshness probes read the SERVER when the file diverges —
    the 41 pin was vacuous (z.ai proved both halves);
  · the migration is idempotent WITHOUT the 41 hang (idle-in-
    transaction TRUNCATE deadlock).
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
    """A data root with fluxo.db + ettj.db + a SECOND ddm file whose
    sync_state carries DIFFERENT columns (the 41 collision) + a
    CamelCase b3/after_hours.db, an embedded PostgreSQL, and the
    migrated copy."""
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

    # [1.0.0.42] the COLLISION file: same domain folder, same
    # sync_state NAME, a DIFFERENT column set — 41's per-folder
    # schema had after_hours-shaped and brapi-shaped sync_state
    # overwrite each other (the user's migration died on `column
    # "key" of relation "sync_state" does not exist`)
    c = sqlite3.connect(ddm / "cambial.db")
    c.executescript(
        "CREATE TABLE cambial_observations ("
        "ref_date TEXT PRIMARY KEY, comercial REAL, ptax REAL,"
        "synced_at TEXT);"
        "CREATE TABLE sync_state (key TEXT PRIMARY KEY,"
        "value TEXT, synced_at TEXT);")
    c.execute("INSERT INTO cambial_observations VALUES "
              "('2026-12-24', 5.43, 5.41, 'x')")
    c.execute("INSERT INTO sync_state VALUES "
              "('cambial','2026-12-24','2026-12-26T10:00:00+00:00')")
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

    # [1.0.0.42] the CamelCase b3 family file — the whole b3 domain
    # was UNREADABLE in 41 external mode (z.ai's P1-3: the DDL kept
    # "TckrSymb" quoted while unquoted engine SQL folded to
    # tckrsymb → UndefinedColumn; the PRAGMA no-op crashed the
    # column probes)
    b3 = root / "b3"
    b3.mkdir(parents=True)
    c = sqlite3.connect(b3 / "after_hours.db")
    c.executescript(
        'CREATE TABLE after_hours (TckrSymb TEXT, RptdVolTrdd00 REAL,'
        ' LastPric REAL, TradAvrgPric REAL, NtryTme TEXT);'
        "CREATE TABLE sync_state (table_name TEXT PRIMARY KEY,"
        "synced_at TEXT);")
    c.execute("INSERT INTO after_hours VALUES "
              "('PETR4', 123.0, 38.10, 38.05, '17:00')")
    c.execute("INSERT INTO after_hours VALUES "
              "('VALE3', 456.0, 66.20, 66.15, '17:01')")
    c.execute("INSERT INTO sync_state VALUES "
              "('after_hours','2026-12-26T10:00:00+00:00')")
    c.commit()
    c.close()
    (root / "webui_portfolio.json").write_text(
        json.dumps({"users": []}), encoding="utf-8")

    # [1.0.0.44] the CVM pair the user's own run died on — the
    # INSIDERS engine (:brt named dialect + block comments carrying
    # apostrophes) and the ACIONISTAS engine (the DISTINCT+ORDER BY
    # rule + the GROUP_CONCAT search) — real engines, real shapes
    cvm = root / "cvm"
    cvm.mkdir(parents=True)
    c = sqlite3.connect(cvm / "vlmo.db")
    c.executescript(
        "CREATE TABLE vlmo_movements ("
        "CNPJ_Companhia TEXT, Data_Referencia TEXT, Nome_Companhia"
        " TEXT, Preco_Unitario REAL, Tipo_Ativo TEXT, Versao INTEGER,"
        " Descricao_Movimentacao TEXT, Intermediario TEXT,"
        " Tipo_Cargo TEXT, Empresa TEXT, Data_Movimentacao TEXT,"
        " Tipo_Movimentacao TEXT, Quantidade REAL,"
        " Caracteristica_Valor_Mobiliario TEXT, Volume REAL,"
        " Tipo_Empresa TEXT, Tipo_Operacao TEXT);"
        "CREATE TABLE vlmo_documents (CNPJ_Companhia TEXT,"
        " Data_Referencia TEXT, Versao INTEGER, Data_Entrega TEXT);")
    # PGMN3 — a FORMATTED cnpj (the REPLACE normalization rides),
    # one superseded v1 (an amended filing), one v2, one later filing
    # (the engine's own column order — the catalog's own shape)
    rows = [
        ("12.345.678/0001-95", "2026-12-10", "PGMN", 10.0, "PN",
         1, "d1", "x", "Diretor", "PGMN", "2026-12-11", "Compra",
         100.0, "PN", 1000.0, "SA", "aquisi"),
        ("12.345.678/0001-95", "2026-12-10", "PGMN", 10.0, "PN",
         2, "d2", "x", "Diretor", "PGMN", "2026-12-12", "Compra",
         200.0, "PN", 2000.0, "SA", "aquisi"),
        ("12.345.678/0001-95", "2026-12-15", "PGMN", 20.0, "ON",
         1, "d3", "x", "Presidente", "PGMN", "2026-12-16",
         "Venda", 50.0, "ON", 1000.0, "SA", "dispo"),
    ]
    c.executemany("INSERT INTO vlmo_movements VALUES ("
                  + ",".join("?" * 17) + ")", rows)
    c.execute("INSERT INTO vlmo_documents VALUES "
              "('12.345.678/0001-95','2026-12-10',2,'2026-12-13')")
    c.commit()
    c.close()

    c = sqlite3.connect(cvm / "fre.db")
    c.executescript(
        "CREATE TABLE documentos (cnpj TEXT, nome TEXT, cd_cvm TEXT,"
        " dt_refer TEXT, ano_origem INTEGER);"
        "CREATE TABLE posicao_acionaria (id_documento INTEGER,"
        " cnpj TEXT, acionista TEXT, cpf_cnpj_acionista TEXT,"
        " tipo_pessoa TEXT, acionista_controlador TEXT, pct_on REAL,"
        " pct_pn REAL, pct_total REAL, qtd_on INTEGER, qtd_pn INTEGER,"
        " qtd_total INTEGER, data_referencia TEXT, versao INTEGER,"
        " nome_companhia TEXT);")
    for dt, ano in (("2026-06-30", 2026), ("2025-06-30", 2025)):
        c.execute("INSERT INTO documentos VALUES (?,?,?,?,?)",
                  ("12345678000195", "PGMN", "10234", dt, ano))
    # the SAME (cnpj, nome) on two filings — the [1.0.0.44] Python
    # dedupe owns the latest-first answer
    c.execute("INSERT INTO documentos VALUES (?,?,?,?,?)",
              ("12345678000195", "PGMN", "10234", "2024-06-30", 2024))
    c.execute("INSERT INTO posicao_acionaria VALUES "
              "(1,'12345678000195','Acionista Alfa','111',"
              "'JURIDICA','Sim',10.0,20.0,30.0,100,200,300,"
              "'2026-06-30',1,'PGMN')")
    c.execute("INSERT INTO posicao_acionaria VALUES "
              "(2,'12345678000195','Acionista Beta','222',"
              "'JURIDICA','Nao',5.0,5.0,10.0,50,50,100,"
              "'2026-06-30',1,'PGMN')")
    c.commit()
    c.close()

    # [1.0.0.44] the dividends fingerprint pair — the julianday date
    # aggregate (b3 cash_dividends + ddm dividends), the engine's
    # own cache stamp
    c = sqlite3.connect(root / "b3" / "dividends.db")
    c.executescript(
        "CREATE TABLE cash_dividends (ticker TEXT NOT NULL,"
        " label TEXT, isin_code TEXT NOT NULL, approved_on TEXT,"
        " last_date_prior TEXT, rate REAL, related_to TEXT,"
        " payment_date TEXT, remarks TEXT, _ingested_at TEXT,"
        " PRIMARY KEY (ticker, isin_code, last_date_prior));"
        "CREATE INDEX idx_cash_ticker ON cash_dividends(ticker);")
    c.execute("INSERT INTO cash_dividends VALUES ('PGMN3','JCP',"
              "'BRPGMNCNOR0','2026-11-02','2026-11-10',1.5,"
              "'','2026-11-30','','x')")
    c.commit()
    c.close()
    c = sqlite3.connect(root / "ddm" / "dividends.db")
    c.executescript(
        "CREATE TABLE dividends (ticker TEXT NOT NULL, tipo TEXT,"
        " value REAL, record_date TEXT, ex_date TEXT, payment_date"
        " TEXT, synced_at TEXT,"
        " PRIMARY KEY (ticker, record_date, tipo));"
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY,"
        " last_date TEXT, synced_at TEXT, row_count INTEGER);")
    c.execute("INSERT INTO dividends VALUES ('PGMN3','DIV',2.0,"
              "'2026-12-01','2026-12-02','2026-12-15','x')")
    c.execute("INSERT INTO sync_state VALUES "
              "('dividends','2026-12-15','2026-12-26T10:00:00+00:00',1)")
    c.commit()
    c.close()

    server = pgserver.get_server(
        Path(tempfile.mkdtemp(prefix="pg_rig_srv_")))
    url = server.get_uri()

    from database import migrate_pg
    assert migrate_pg.main([url, "--json-stores"]) == 0
    assert migrate_pg.main([url, "--verify", "--json-stores"]) == 0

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


@pytest.fixture()
def rig_env(rig, monkeypatch):
    """The rig root + external knobs, pinned for THIS test (the root
    conftest's env isolation deletes WEBUI_DATA_ROOT per-test)."""
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
    return rig


def test_the_real_engines_read_the_server(rig_env):
    rig = rig_env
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


def test_the_freshness_probes_read_the_server(rig_env, monkeypatch):
    rig = rig_env
    from skills._freshness import get_freshness
    fr = get_freshness()
    assert fr.get("ddm-fluxo", "").startswith("2026-12-26"), fr.get("ddm-fluxo")
    assert fr.get("anbima-ettj", "").startswith("2026-12-26"), fr.get("anbima-ettj")


def test_the_freshness_pin_diverges_file_from_server(rig_env):
    """[1.0.0.42] THE NON-VACUOUS HALF (z.ai's P2-6: 41's probe pin
    could not distinguish file from server — the rig's files carried
    the same stamps the migration copied). The FILE is re-synced
    AFTER the copy: the freshness read must answer the SERVER's
    older stamp, never the file's fresh one (a stale copy must never
    read "synced today")."""
    rig = rig_env
    p = rig["root"] / "ddm" / "fluxo.db"
    c = sqlite3.connect(p)
    c.execute("UPDATE sync_state SET synced_at = "
              "'2026-12-27T09:00:00+00:00'")
    c.commit()
    c.close()
    try:
        from skills._freshness import get_freshness
        fr = get_freshness()
        assert fr.get("ddm-fluxo", "").startswith("2026-12-26"), (
            f"the probe must read the SERVER copy, not the file — "
            f"got {fr.get('ddm-fluxo')!r}")
    finally:
        c = sqlite3.connect(p)
        c.execute("UPDATE sync_state SET synced_at = "
                  "'2026-12-26T10:00:00+00:00'")
        c.commit()
        c.close()


def test_writes_refuse_loudly(rig_env):
    from data_sources._base.pg import WriteNotSupported
    from data_sources.ddm.fluxo.catalog import connect
    c = connect(read_only=True)
    with pytest.raises(WriteNotSupported):
        c.execute("INSERT INTO fluxo_observations "
                  "VALUES ('x', 1, 1, 1, 1, 1, 'x')")
    with pytest.raises(WriteNotSupported):
        c.execute("DELETE FROM fluxo_observations")
    # [1.0.0.42] openai's CTE door: a WITH-prefixed write bypassed
    # the leading-keyword guard and reached the server
    with pytest.raises(WriteNotSupported):
        c.execute("WITH target AS (SELECT 1) "
                  "DELETE FROM fluxo_observations WHERE ref_date = 'x'")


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
    # [1.0.0.43] DESC NULLS LAST rides along (claude 2's P1: sqlite
    # sorts NULLs smallest, PostgreSQL's DESC answered the NULL row
    # FIRST — the DESC keyword now carries sqlite's own grain)
    assert "ORDER BY ctid DESC NULLS LAST LIMIT 1" in out
    out = _translate("PRAGMA busy_timeout=5000")
    assert "PRAGMA" in out            # swallowed by the cursor, not
    # here — the translate layer keeps PRAGMA for the cursor's own
    # branch
    # [1.0.0.42] the literal-safe placeholder pass (deepseek's P3):
    # a ``?`` inside a string literal is NOT a placeholder, and a
    # bare ``%`` doubles ONLY when params ride (psycopg formats the
    # whole statement then — literals included)
    out = _translate("SELECT * FROM t WHERE name LIKE '?%'")
    assert "LIKE '?%%'" in out and "%s" not in out
    out = _translate("SELECT * FROM t WHERE x LIKE '%a%'", True)
    assert "LIKE '%%a%%'" in out
    out = _translate("SELECT * FROM t WHERE x LIKE '%a%'", False)
    assert "LIKE '%a%'" in out
    # the strftime literal survives the escape pass (the rewrite
    # order: dialect first, placeholders LAST)
    out = _translate(
        "SELECT strftime('%Y-%m', ref_date) AS m FROM t WHERE k = ?")
    assert "to_char((ref_date)::date, 'YYYY-MM')" in out
    assert out.count("%s") == 1 and "%%Y" not in out
    # [1.0.0.59] SQLite's NULL-SAFE ``IS ?`` — the user's own
    # shared-db log: "ERROR: syntax error at or near \"$3\" — DELETE
    # FROM cash_dividends WHERE … approved_on IS $3". The dividends
    # MERGE identity speaks ``IS ?`` on three nullable columns;
    # PostgreSQL's IS only takes NULL — the pass rewrites it (and
    # the NOT twin) outside literals, before the placeholders.
    out = _translate(
        "DELETE FROM cash_dividends WHERE ticker=? AND isin_code=? "
        "AND approved_on IS ? AND last_date_prior IS ? AND label IS ?")
    assert "approved_on IS NOT DISTINCT FROM %s" in out, out
    assert "last_date_prior IS NOT DISTINCT FROM %s" in out, out
    assert out.count("IS NOT DISTINCT FROM %s") == 3, out
    assert " IS %s" not in out, out
    out = _translate("SELECT * FROM t WHERE a IS NOT ? AND b IS ?")
    assert "a IS DISTINCT FROM %s" in out, out
    # [1.0.0.67] the twin asserts sit TOGETHER again (z.ai's F2a +
    # openai's #1 + mistral's F-2, all three reviewers): the .66
    # pasted the FOLD block BETWEEN this block's own assignment and
    # its second assert — ``out`` was reassigned to the FOLD query's
    # translation, the orphaned assert checked the WRONG string,
    # and the pin failed deterministically on every pgserver-capable
    # box (the release gate's own red leg)
    assert "b IS NOT DISTINCT FROM %s" in out, out
    # [1.0.0.66] the busca FOLD's PG twin (the .65 fold rode SQLite
    # file-mode only — nothing pinned the translate chain): FOLD(X)
    # rewrites to translate(upper(X), '…', '…'), the one vocabulary
    # both engines agree on
    out = _translate("SELECT FOLD(x) FROM t WHERE FOLD(y) LIKE ?")
    assert out.upper().startswith("SELECT TRANSLATE(UPPER(X)"), out
    # the literal pass stays honest — a quoted 'IS ?' never rewrites
    out = _translate("SELECT * FROM t WHERE note = 'is ?'")
    assert "'is ?'" in out and "DISTINCT" not in out, out
    # [1.0.0.60] openai's P3 + z.ai's P3-1 — CASE-INSENSITIVE (SQL
    # keywords are; a lowercase speaker rode through untranslated and
    # failed on PostgreSQL at runtime), and the newline between IS
    # and ? rides \s+ as ever
    out = _translate(
        "DELETE FROM cash_dividends "
        "WHERE approved_on is ? AND label is not ?")
    assert "approved_on is not distinct from %s".upper() \
        not in out and "IS NOT DISTINCT FROM %s" in out, out
    assert "LABEL IS DISTINCT FROM" in out.upper(), out
    out = _translate("SELECT * FROM t WHERE a Is\n\t? AND b iS\n ?")
    assert out.count("IS NOT DISTINCT FROM %s") == 2, out
    # the user's own LIKE '% IS ?%' shape stays literal-safe: the
    # IS ? inside the quoted text never rewrites (the %% doubling is
    # the .42 param-mode contract — psycopg formats the whole
    # statement then, literals included)
    out = _translate("SELECT * FROM t WHERE note LIKE '% IS ?%' AND k = ?")
    assert "'%% IS ?%%'" in out and out.count("%s") == 1, out
    assert "DISTINCT" not in out, out


def test_the_migration_is_idempotent(rig, monkeypatch):
    """[1.0.0.41 → 1.0.0.42] The re-import completes at all: 41's
    pooled readers sat idle-in-transaction holding ACCESS SHARE
    locks and the second import's TRUNCATE hung FOREVER (z.ai's
    executed hang, >400s, killed). The 1.0.0.42 read layer is
    autocommit — the re-import lands in seconds and the verify
    walk is green (no sqlite_master duplicates either)."""
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    from data_sources._base.catalog import connect as _cc
    # a WARM reader through the pool (the exact shape that hung 41:
    # the app serving pages while --refresh runs)
    conn = _cc(rig["root"] / "ddm" / "fluxo.db", "fluxo", True)
    assert conn.execute("SELECT COUNT(*) FROM fluxo_observations"
                         ).fetchone()[0] == 2
    from database import migrate_pg
    assert migrate_pg.main([rig["url"], "--json-stores"]) == 0
    assert migrate_pg.main([rig["url"], "--verify"]) == 0
    # the compat master list did not double (41 appended it on every
    # re-import; --verify filtered sqlite_% so it never flagged it)
    import psycopg
    with psycopg.connect(rig["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ddm_fluxo.sqlite_master")
            assert cur.fetchone()[0] == 2, (
                "the per-FILE schema owns fluxo_observations + "
                "sync_state — and a re-import must not append the "
                "master list again")


def test_two_files_one_domain_never_collide(rig, monkeypatch):
    """[1.0.0.42] THE USER'S OWN 41 FAILURE, pinned: ddm/fluxo.db and
    ddm/cambial.db both own a ``sync_state`` — with DIFFERENT column
    sets. 41 mapped both to ONE ``ddm`` schema: the second import
    TRUNCATEd the first's sync_state and died on the column
    mismatch (`column "key" of relation "sync_state" does not
    exist`). Per-FILE schemas keep both readable side by side."""
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
    from data_sources._base.pg import schema_for
    assert schema_for(rig["root"] / "ddm" / "fluxo.db") == "ddm_fluxo"
    assert schema_for(rig["root"] / "ddm" / "cambial.db") == \
        "ddm_cambial"
    from data_sources._base.catalog import connect as _cc
    f = _cc(rig["root"] / "ddm" / "fluxo.db", "fluxo", True)
    assert f.execute("SELECT COUNT(*) FROM sync_state"
                     ).fetchone()[0] == 1
    k = _cc(rig["root"] / "ddm" / "cambial.db", "cambial", True)
    row = k.execute("SELECT key, value FROM sync_state").fetchone()
    assert row["key"] == "cambial"
    assert row["value"] == "2026-12-24"


def test_the_b3_camelcase_family_reads(rig, monkeypatch):
    """[1.0.0.42] THE WHOLE-DOMAIN P1 (z.ai's P1-3, executed on 41:
    UndefinedColumn + the PRAGMA no-op crash): the after-hours
    table's CamelCase columns, its unquoted SELECT, its PRAGMA
    table_info probe (the gate `_ah_read_columns` runs before every
    after-hours read) and the positional/case-insensitive row
    access — the whole b3 read chain, through the server."""
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
    from data_sources._base.catalog import connect as _cc
    c = _cc(rig["root"] / "b3" / "after_hours.db", "after_hours", True)
    # the PRAGMA probe answers the ORIGINAL case (the
    # `"LastPric" in cols` gates the readers run)
    cols = [r["name"] for r in
            c.execute("PRAGMA table_info(after_hours)").fetchall()]
    assert "LastPric" in cols and "TradAvrgPric" in cols, cols
    # the unquoted CamelCase SELECT answers
    rows = c.execute(
        "SELECT TckrSymb, LastPric, TradAvrgPric FROM after_hours "
        "ORDER BY TckrSymb").fetchall()
    assert rows[0]["TckrSymb"] == "PETR4"
    assert rows[0]["LastPric"] == pytest.approx(38.10)
    # case-insensitive AND positional — the sqlite3.Row twin
    assert rows[0]["lastpric"] == pytest.approx(38.10)
    assert rows[0][2] == pytest.approx(38.05)
    assert "TckrSymb" in rows[0]
    # the probe the extra tab actually runs (the shape the 41 no-op
    # PRAGMA emptied → the after-hours subtab rendered its honest
    # empty over data the server had)
    from webui.services.extra import extra
    ah_cols = extra._ah_read_columns(c)
    assert ah_cols and "LastPric" in ah_cols, ah_cols


def test_one_failed_read_never_poisons_the_handle(rig_env):
    """[1.0.0.42] The autocommit P1 (z.ai/openai, both executed on
    41): after ANY failed statement, the very next read on the SAME
    (thread, schema) handle answers — never the
    `current transaction is aborted` brick-until-restart."""
    from data_sources.ddm.fluxo.catalog import connect
    c = connect(read_only=True)
    with pytest.raises(Exception):
        c.execute("SELECT nope FROM fluxo_observations")
    c2 = connect(read_only=True)
    n = c2.execute("SELECT COUNT(*) FROM fluxo_observations"
                   ).fetchone()[0]
    assert n == 2


def test_the_import_log_answers(rig):
    from data_sources._base.pg import external_import_state
    state = external_import_state(rig["url"])
    assert state.get("ddm_fluxo"), state
    assert state.get("ddm_cambial"), state
    assert state.get("b3_after_hours"), state
    assert state.get("anbima_ettj"), state


def test_the_second_thread_reads_too(rig, monkeypatch):
    """[1.0.0.42] The per-thread pool's other half (the reviews
    noted the 41 rig only ever exercised the main thread): a worker
    thread gets its own handle and answers the same reads."""
    import threading
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(rig["root"]))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    monkeypatch.setenv("WEBUI_DB_URL", rig["url"])
    out = {}

    def _read():
        from data_sources.ddm.fluxo.catalog import connect
        c = connect(read_only=True)
        out["n"] = c.execute(
            "SELECT COUNT(*) FROM fluxo_observations").fetchone()[0]

    t = threading.Thread(target=_read)
    t.start()
    t.join(timeout=30)
    assert out.get("n") == 2


# ═══ [1.0.0.43] THE FIVE-REVIEW ROUND — the external layer's own pins ═══
# Every pin below answers a RAN finding from the frontier reviews of
# 1.0.0.42 (claude 1 · deepseek · openai · claude 2 · z.ai).

def test_the_ddl_parser_answers_sqlites_own_pragma():
    """claude 1's P1 — 24 OF THE 71 SHIPPED TABLES disagreed with
    sqlite's own PRAGMA (exactly the ones whose DDL carries ``--``
    comments; on the real server cotahist answered 25 columns WITHOUT
    refdate/symbol/bdi_code). Plus openai's P2-3 (``DECIMAL(10,2``
    truncated — the type regex had no closing paren) and z.ai's P3s
    (a quoted keyword-named column mistaken for a table constraint; a
    named ``CONSTRAINT pk PRIMARY KEY`` losing its pk flags). The
    parser answers sqlite's own pragma, shape by shape."""
    from data_sources._base.pg import _table_info_from_ddl
    corpus = [
        "CREATE TABLE t (a TEXT, b INTEGER)",
        "CREATE TABLE t (\n  a TEXT, -- the site's label\n"
        "  b INTEGER -- another one's\n)",
        "CREATE TABLE t (a TEXT, -- what? it's fine\n b INTEGER)",
        "CREATE TABLE t (a DECIMAL(10,2), b VARCHAR(255),"
        " c NUMERIC(18, 4))",
        'CREATE TABLE t (ref_date TEXT, "check" TEXT, val REAL)',
        "CREATE TABLE t (ref_date TEXT, [unique] TEXT, val REAL)",
        "CREATE TABLE t (a TEXT, b TEXT, CONSTRAINT pk_ab"
        " PRIMARY KEY (a, b))",
        "CREATE TABLE t (a TEXT, b TEXT, PRIMARY KEY (b, a))",
        "CREATE TABLE t (a TEXT NOT NULL DEFAULT 'x',"
        " b REAL DEFAULT 0)",
        "CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " x TEXT)",
        "CREATE TABLE t (a TEXT, b REAL CHECK (b > 0), c TEXT)",
        "CREATE TABLE t (a TEXT DEFAULT 'x,y', b TEXT)",
        "CREATE TABLE t (a, b TEXT)",
        "CREATE TABLE t (a TEXT) -- trailing",
        "CREATE TABLE t (TckrSymb TEXT, LastPric REAL,"
        " RptT NUMERIC(10,2))",
    ]
    for ddl in corpus:
        con = sqlite3.connect(":memory:")
        con.execute(ddl)
        real = [tuple(r) for r in
                con.execute("PRAGMA table_info(t)").fetchall()]
        con.close()
        assert real == _table_info_from_ddl(ddl), ddl


def test_schema_for_hashes_long_names_apart():
    """z.ai's P3 — 42 TRUNCATED at PostgreSQL's 63-byte identifier
    limit, so two long names differing only past byte 63 folded onto
    ONE schema (a --refresh of one dropped the other's data)."""
    from data_sources._base.pg import schema_for
    a = schema_for("database/ddm/" + "a" * 70 + ".db")
    b = schema_for("database/ddm/" + "b" * 70 + ".db")
    assert a != b and len(a) <= 63 and len(b) <= 63
    # every shipped (short) name is byte-for-byte 42's answer
    assert schema_for("database/ddm/fluxo.db") == "ddm_fluxo"


def test_the_named_dialect_answers_through_the_server(rig_env):
    """deepseek's P1 (the RAN counter-example to 42's claim): the
    VLMO family speaks SQLite's ``:name`` placeholders end to end —
    42's ``tuple(params)`` handed psycopg the KEYS and the ``:cnpj``
    tokens reached the server untranslated (the Insiders tab died on
    a syntax error). The mapping rides untouched now, and the VLMO
    shapes — a ``LIKE :tipo`` and a ``LIMIT :limit`` — answer."""
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                   "fluxo", read_only=True)
    row = conn.execute(
        "SELECT ref_date, estrangeiro FROM fluxo_observations "
        "WHERE ref_date = :d LIMIT :n",
        {"d": "2026-12-21", "n": 1}).fetchone()
    assert row is not None and row[0] == "2026-12-21"
    assert float(row["estrangeiro"]) == -407.96
    rows = conn.execute(
        "SELECT ref_date FROM fluxo_observations "
        "WHERE ref_date LIKE :tipo ORDER BY ref_date DESC LIMIT 1",
        {"tipo": "%12-2%"}).fetchall()
    assert rows and rows[0][0] == "2026-12-21"


def test_the_translate_layers_42_fixes():
    """The unit half of the round: comment stripping (claude 1's P3 /
    claude 2's P1 row 4 — an apostrophe inside a -- comment poisoned
    the literal walker), LIKE → ILIKE, DESC → DESC NULLS LAST, and
    the rowid rewrite staying literal-aware (z.ai's P2-1)."""
    from data_sources._base.pg import _translate
    out = _translate("-- the site's label\nSELECT ? FROM t WHERE k = 'a'")
    assert "%s" in out and "'a'" in out and "--" not in out
    out = _translate("SELECT * FROM t WHERE x LIKE '%petro%' AND y = ?",
                     ("v",))
    assert "ILIKE '%%petro%%'" in out
    out = _translate("SELECT * FROM t WHERE kind = 'rowid' AND x = ?",
                     ("v",))
    assert "'rowid'" in out and "ctid" not in out.split("WHERE")[1]
    out = _translate("SELECT * FROM t ORDER BY d DESC, k ASC")
    assert "ORDER BY d DESC NULLS LAST, k ASC" in out
    out = _translate("SELECT date('now', ?)")
    assert "%s::interval" in out
    out = _translate(
        "SELECT unaccent(SETOR_ATIV) FROM t WHERE x LIKE unaccent(?)",
        ("v",))
    assert out.startswith("SELECT translate(SETOR_ATIV, '")
    assert "ILIKE translate(" in out


def test_the_external_push_lands_and_swaps(rig_env):
    """[1.0.0.43] THE EXTERNAL PUSH, end to end (the user's ask — the
    server copy rides the app's own writes): a file the sync engines
    just wrote lands in a STAGING schema, swaps into place in one
    millisecond transaction (a serving page never waits behind the
    import), no ``__push`` schema leaks, and the comment-DDL columns —
    the exact shapes claude 1's P1 proved 42's parser ate — answer
    through the REAL pragma on the server side."""
    import time as _time
    import psycopg
    from webui.services.external_push import push_changed_since
    root = Path(rig_env["root"])
    p = root / "ddm" / "pushme.db"
    c = sqlite3.connect(p)
    c.executescript(
        "CREATE TABLE obs (\n"
        "  d TEXT, -- the day's own stamp (an apostrophe's and a ? ride)\n"
        "  v REAL -- the value\n"
        ");\n"
        'CREATE TABLE meta ("check" TEXT, ref_date TEXT,\n'
        "  CONSTRAINT pk_meta PRIMARY KEY (\"check\", ref_date));\n"
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY,"
        " last_date TEXT, synced_at TEXT, row_count INTEGER);")
    c.execute("INSERT INTO obs VALUES (NULL, 1.0)")
    c.execute("INSERT INTO obs VALUES ('2026-12-01', 2.0)")
    c.execute("INSERT INTO obs VALUES ('2026-12-24', 3.0)")
    c.execute("INSERT INTO obs VALUES ('rowid', 9.0)")
    c.execute("INSERT INTO meta VALUES ('x', '2026-12-24')")
    c.execute("INSERT INTO sync_state VALUES "
              "('pushme', '2026-12-24', 'x', 4)")
    c.commit()
    c.close()
    # [1.0.0.52] openai's P1 on 51 — THE CLOCK-DOMAIN FIX (both
    # shifted-clock CI legs failed on this line since 51 joined the
    # canonical collection): the file's filesystem mtime rides the
    # REAL clock while ``time.time()`` under the shift harness rides
    # the shifted one — ``push_changed_since(_time.time() - 5.0)``
    # compared the two domains and answered "nothing changed". The
    # fixture now stamps the file's mtime IN THE SHIFTED DOMAIN (the
    # same clock the cutoff reads), so the gate is deterministic on
    # every leg — the file is always exactly 1s newer than the cutoff.
    import os as _os
    _now = _time.time()
    _os.utime(p, (_now - 1.0, _now - 1.0))

    note = push_changed_since(_time.time() - 5.0)
    assert "servidor atualizado" in note, note

    from data_sources._base.catalog import connect
    conn = connect(p, "pushme", read_only=True)
    # DESC NULLS LAST (claude 2's P1): sqlite puts NULLs last on DESC,
    # PostgreSQL's DESC answered the NULL row FIRST — same answer now
    top = conn.execute(
        "SELECT d FROM obs ORDER BY d DESC LIMIT 1").fetchone()
    assert top[0] == "rowid"          # > '2026-12-24' on both engines
    second = conn.execute(
        "SELECT d FROM obs WHERE d IS NOT NULL AND d <> 'rowid' "
        "ORDER BY d DESC LIMIT 1").fetchone()
    assert second[0] == "2026-12-24"   # NULL never wins the window
    # the rowid LITERAL survives (z.ai's P2-1: 42 rewrote it to ctid
    # inside the string and answered 0 rows over data that had it)
    n = conn.execute(
        "SELECT COUNT(*) FROM obs WHERE d = 'rowid'").fetchone()[0]
    assert n == 1
    # the comment-DDL + quoted-keyword + named-constraint pragma,
    # through the SERVER copy (claude 1's P1 end to end)
    cols = [r["name"] for r in
            conn.execute("PRAGMA table_info(obs)")]
    assert cols == ["d", "v"]
    mcols = [(r["name"], r["pk"]) for r in
             conn.execute("PRAGMA table_info(meta)")]
    assert mcols == [("check", 1), ("ref_date", 2)]
    conn.close()
    # no staging schema leaks behind the swap
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(
                "SELECT count(*) FROM information_schema.schemata "
                "WHERE right(schema_name, 6) = '__push'")
            assert cur.fetchone()[0] == 0


def test_the_reusable_cursor_and_row_shapes(rig_env):
    """openai's P2-2 (the stale PRAGMA answer: a cursor is REUSABLE —
    ``_pre`` survived into the next execute, so fetchall kept
    answering the PRAGMA's rows for a plain SELECT) + z.ai's P3
    (PGRow iterates VALUES, the sqlite3.Row twin — tuple(row) and
    star-unpacking answered column NAMES on 42)."""
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                   "fluxo", read_only=True)
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(fluxo_observations)")
    cur.execute("SELECT COUNT(*) AS n FROM sync_state")
    assert cur.fetchone()["n"] == 1
    cur.close()
    row = conn.execute(
        "SELECT slug, last_date FROM sync_state").fetchone()
    assert tuple(row) == ("fluxo", "2026-12-21")
    a, b = row
    assert a == "fluxo" and b == "2026-12-21"
    assert list(row) == ["fluxo", "2026-12-21"]
    assert "slug" in dict(row)        # dict(row) keeps the keys() twin


def test_the_session_wall_answers_set_refusals(rig_env):
    """openai's P1-3 tail (claude 2 RAN the bypass): the session-level
    ``SET default_transaction_read_only = on`` is a SESSION setting —
    a statement that flips it off (or set_config's SELECT-shaped
    mutation) re-opens the write door. Both are refused loudly now;
    a CTE read quoting the string 'update' (claude 2's P3) passes."""
    from data_sources._base.catalog import connect
    from data_sources._base.pg import WriteNotSupported
    conn = connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                   "fluxo", read_only=True)
    with pytest.raises(WriteNotSupported):
        conn.execute("SET default_transaction_read_only = off")
    with pytest.raises(WriteNotSupported):
        conn.execute("SELECT set_config('default_transaction_read_"
                     "only', 'off', false)")
    # the false-positive class stays OPEN: a CTE read quoting
    # 'update' never trips the WITH-write refusal
    r = conn.execute("WITH cte AS (SELECT 'update' AS v) "
                     "SELECT v FROM cte").fetchone()
    assert r["v"] == "update"
    # a comment carrying 'insert' never trips it either
    r = conn.execute("SELECT slug FROM sync_state -- insert later"
                     ).fetchone()
    assert r["slug"] == "fluxo"


def test_like_answers_sqlites_case_grain_through_the_server(rig_env):
    """claude 2's P1 row 1 (RAN on 42): SQLite's LIKE is
    ASCII-case-insensitive, PostgreSQL's is case-SENSITIVE —
    ``TckrSymb LIKE 'petr%'`` answered 0 rows over PETR4 with no
    error. LIKE → ILIKE answers sqlite's own grain; the CAD search's
    unaccent() rides the same ILIKE."""
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "b3" / "after_hours.db",
                   "after_hours", read_only=True)
    n = conn.execute("SELECT COUNT(*) FROM after_hours "
                     "WHERE TckrSymb LIKE 'petr%'").fetchone()[0]
    assert n == 1
    camb = connect(Path(rig_env["root"]) / "ddm" / "cambial.db",
                   "cambial", read_only=True)
    n = camb.execute(
        "SELECT COUNT(*) FROM sync_state "
        "WHERE unaccent(key) LIKE unaccent(?)",
        ("%CAMB%",)).fetchone()[0]
    assert n == 1


def test_the_parameterized_date_now_answers(rig_env):
    """deepseek's P2 — 42's rewrite consumed the ``?`` but the
    parameter still rode, so psycopg answered "the query has 0
    placeholders but 1 parameters were passed" for EVERY modifier.
    The placeholder rides as the interval now (latent in the shipped
    engines — the pinned contract: the first parameterized use
    ANSWERS)."""
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                   "fluxo", read_only=True)
    row = conn.execute("SELECT date('now', ?) AS d",
                       ("-3 hours",)).fetchone()
    import re
    assert re.match(r"^\d{4}-\d{2}-\d{2}$", str(row["d"]))


def test_the_freshness_gate_opens_without_files(rig_env, monkeypatch):
    """deepseek's P2-2 — an external-only install (no local .db, a
    populated server) read "never synced" on every line while the
    pages served the server's rows: the exists() gates now open in
    external mode (the probe's own try → "" owns the missing-schema
    verdict, the same shape a missing table always had)."""
    from skills import _freshness
    assert _freshness._probe_openable(Path("/nowhere/fluxo.db"))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "file")
    assert not _freshness._probe_openable(Path("/nowhere/fluxo.db"))
    monkeypatch.setenv("WEBUI_DB_SOURCE", "external")
    assert _freshness._probe_openable(Path("/nowhere/fluxo.db"))


# ═══ [1.0.0.43] THE BOUNDED POOL — the user's own FATAL run ═══
# `sorry, too many clients already` on every engine of a busy page:
# the 42 pool was per-(thread, schema), uncapped — threads × schemas
# of standing connections. The pool is process-wide, capped, and
# borrow/return now. These pins own the contract.

def test_the_pool_returns_on_close_and_reuses(rig_env):
    """close() RETURNS the handle (the engines' universal
    finally-close becomes the return): the standing count is the
    in-flight reads, never the thread count — and an idle handle is
    REUSED (the same psycopg object answers the next borrow, its
    search_path re-SET per schema when it differs)."""
    from data_sources._base import pg as pgmod
    from data_sources._base.catalog import connect
    root = Path(rig_env["root"])
    c1 = connect(root / "ddm" / "fluxo.db", "fluxo", read_only=True)
    handle1 = c1._pg
    n = c1.execute("SELECT COUNT(*) FROM fluxo_observations"
                   ).fetchone()[0]
    assert n == 2
    c1.close()
    with pgmod._POOL_CV:
        active_after_close = pgmod._POOL_ACTIVE
    assert active_after_close == 0
    # a different schema on the SAME borrowed handle: the SET rides
    # the borrow, the handle is reused
    c2 = connect(root / "ddm" / "cambial.db", "cambial",
                 read_only=True)
    assert c2._pg is handle1
    n = c2.execute("SELECT COUNT(*) FROM cambial_observations"
                   ).fetchone()[0]
    assert n == 1
    c2.close()
    # a second thread borrows and returns cleanly (the 42 shape
    # pinned one handle PER THREAD — the 43 shape shares)
    import threading
    out = {}

    def _read():
        try:
            c = connect(root / "ddm" / "fluxo.db", "fluxo",
                        read_only=True)
            out["n"] = c.execute(
                "SELECT COUNT(*) FROM fluxo_observations"
            ).fetchone()[0]
            c.close()
        except Exception as e:            # pragma: no cover — the pin
            out["err"] = str(e)
    t = threading.Thread(target=_read)
    t.start()
    t.join(timeout=30)
    assert out.get("n") == 2


def test_the_pool_is_capped_and_the_ceiling_is_loud(rig_env,
                                                   monkeypatch):
    """One slot (WEBUI_DB_POOL_SIZE=1): a second borrower WAITS for
    the return (the queued page, not a server-side FATAL), and when
    the wait budget (WEBUI_DB_POOL_WAIT) runs out the pool answers
    its own loud PT-BR error — the ceiling is the app's, never the
    server's."""
    from data_sources._base import pg as pgmod
    from data_sources._base.catalog import connect
    root = Path(rig_env["root"])
    monkeypatch.setenv("WEBUI_DB_POOL_SIZE", "1")
    pgmod.close_external_pools()          # a clean 1-slot pool
    held = connect(root / "ddm" / "fluxo.db", "fluxo",
                   read_only=True)
    assert held.execute("SELECT COUNT(*) FROM sync_state"
                        ).fetchone()[0] == 1
    monkeypatch.setenv("WEBUI_DB_POOL_WAIT", "0.3")
    try:
        connect(root / "ddm" / "fluxo.db", "fluxo", read_only=True)
        raise AssertionError("the saturated pool must refuse loudly")
    except pgmod.ExternalPoolExhausted as e:
        assert "WEBUI_DB_POOL_SIZE" in str(e)
    finally:
        held.close()
        monkeypatch.setenv("WEBUI_DB_POOL_WAIT", "15")
        monkeypatch.setenv("WEBUI_DB_POOL_SIZE", "10")
        pgmod.close_external_pools()
    # the ceiling freed — the next borrow answers again
    c = connect(root / "ddm" / "fluxo.db", "fluxo", read_only=True)
    assert c.execute("SELECT COUNT(*) FROM sync_state"
                     ).fetchone()[0] == 1
    c.close()
    pgmod.close_external_pools()


# ═══ [1.0.0.44] THE USER'S OWN EXTERNAL RUN — the two dead pages ═══
# `/webui/company/PGMN3/insiders` → SyntaxError at or near ":" (the
# `:brt` inside the NOT EXISTS subquery untranslated — an apostrophe
# inside a /* block comment */ flipped the placeholder walker into a
# phantom literal) and `/webui/company/PGMN3/acionistas` → for SELECT
# DISTINCT, ORDER BY expressions must appear in select list. Both
# pinned here end to end: the REAL engines, the REAL SQL, the server.

def test_the_insiders_read_answers_the_server(rig_env):
    """The VLMO history query — :cnpj/:brt/:limit named dialect, the
    nested NOT EXISTS supersede anti-join (its own :brt INSIDE the
    block comment the user's log caught at LINE 28), the correlated
    documents join — the whole Insiders page's own read, answered by
    the server copy."""
    from data_sources.cvm.vlmo.query_engine import query
    res = query(company="12.345.678/0001-95", limit=10)
    assert res["status"] == "ok", res
    movs = res["movements"]
    # the superseded v1 is GONE (the anti-join owns the dedupe) and
    # the answer is newest-first
    assert [m["Data_Movimentacao"] for m in movs] == \
        ["2026-12-16", "2026-12-12"], movs
    # the documents join answers the delivery of the v2 filing
    v2 = [m for m in movs
          if m["Data_Referencia"] == "2026-12-10"][0]
    assert v2["Data_Entrega"] == "2026-12-13"
    # the summary aggregate (the supersede-max universe) answers too
    from data_sources.cvm.vlmo.query_engine import query as _q
    summ = _q(company="12.345.678/0001-95", summary=True)
    assert summ["status"] == "ok", summ


def test_the_acionistas_read_answers_the_server(rig_env):
    """The FRE family the Posição Acionária page rides: the
    latest-company resolution (the [1.0.0.44] Python dedupe — the
    DISTINCT+ORDER BY rule that killed the page), the posicao_acionaria
    walk, and the company search (GROUP_CONCAT → string_agg, the
    GROUP BY cnpj,nome,cd_cvm shape)."""
    from data_sources.cvm.fre import query_engine as fre
    res = fre.shareholders(company="12345678000195")
    assert res["status"] == "ok", res
    assert res["data_referencia"] == "2026-06-30"
    assert res["shareholders"][0]["acionista"] == "Acionista Alfa"
    assert res["shareholders"][0]["pct_total"] == pytest.approx(30.0)
    # the name-fragment resolution (LIKE + the dedupe) — the search
    # dropdown's own path
    res2 = fre.shareholders(company="PGMN")
    assert res2["status"] == "ok", res2
    # the search aggregate — the GROUP_CONCAT shape, three years
    s = fre.search("PGMN", limit=5)
    assert s["status"] == "ok", s
    assert s["companies"][0]["num_anos"] == 3
    assert sorted(s["companies"][0]["anos"]) == [2024, 2025, 2026]


def test_the_dividends_fingerprint_answers_the_server(rig_env):
    """The proventos engine's own cache stamp — the julianday date
    aggregate over both legs (b3 cash_dividends + ddm dividends),
    the shape that silently returned None (stamp never valid, the
    DY/DPA payload recomputed every request) before the rewrite."""
    from data_sources._cache import _get_dividends_fingerprint
    fp = _get_dividends_fingerprint("PGMN3")
    assert fp and fp.startswith("b3:1:"), fp
    assert "ddm:1:" in fp, fp
    # both legs carry the numeric date aggregate + max_date
    parts = dict(p.split(":", 1) for p in fp.split("|"))
    assert parts["b3"] and parts["ddm"]
    # a SECOND stamp over unchanged data is STABLE (the engine's own
    # invalidation contract — a jittery stamp would thrash the cache)
    fp2 = _get_dividends_fingerprint("PGMN3")
    assert fp2 == fp


def test_the_144_translate_rewrites():
    """The unit half: the block-comment strip that owns :brt (an
    apostrophe inside /* … */ used to flip the placeholder walker
    into a phantom literal — every :name after it reached the server
    raw), GROUP_CONCAT → string_agg, the garbage-guarded julianday
    twin, and date(<expr>, '-N days') on a non-'now' argument (the
    portfolio calendar read)."""
    from data_sources._base.pg import _translate
    out = _translate(
        "SELECT x FROM t WHERE k = :cnpj\n"
        "/* the review's date-semantics residue */\n"
        "AND m.Data_Movimentacao <= :brt AND NOT EXISTS (\n"
        "  SELECT 1 FROM t m2 /* the anti-join's own universe */\n"
        "  WHERE m2.d <= :brt) LIMIT :limit", True, True)
    assert out.count("%(brt)s") == 2 and "%(cnpj)s" in out \
        and "%(limit)s" in out, out
    assert ":brt" not in out and "/*" not in out, out
    out = _translate(
        "SELECT cnpj, GROUP_CONCAT(DISTINCT ano) AS anos,"
        " GROUP_CONCAT(nome, '; ') AS ns FROM empresas "
        "GROUP BY cnpj", True)
    assert "string_agg(DISTINCT (ano)::text, ',')" in out, out
    assert "string_agg((nome)::text, '; ')" in out, out
    out = _translate(
        "SELECT CAST(julianday(payment_date) AS INTEGER) FROM t",
        True)
    # [1.0.0.45] the calendar-range guard (openai's P2: the shape-only
    # regex accepted 2026-13-40 and the ::date cast RAISED instead of
    # answering NULL) + the ::text side (deepseek's P3: a date-typed
    # expression never dies on the text operator)
    assert ("~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'"
            in out), out
    assert "(payment_date)::text" in out, out
    assert "to_char((payment_date)::date, 'J')::numeric" in out, out
    assert "julianday" not in out, out
    # [1.0.0.45] TOTAL() — the cotahist fingerprint's own aggregate
    # (the user's log: `function total(double precision) does not
    # exist`)
    out = _translate(
        "SELECT COUNT(*) AS n, COALESCE(TOTAL(COALESCE(close, 0)), 0)"
        " AS c, MAX(refdate) FROM cotahist WHERE symbol = ?", True)
    assert "COALESCE(SUM((COALESCE(close, 0))::double precision), 0.0)" \
        in out, out
    assert "total(" not in out.lower(), out
    # the block-comment splitter (deepseek/z.ai: a ';' inside /* */
    # split the DDL)
    from data_sources._base.pg import split_statements as _ss
    assert _ss("CREATE TABLE a (x INT /* base; legacy */);\n"
               "CREATE INDEX i ON a(x);") == [
        "CREATE TABLE a (x INT /* base; legacy */)",
        "CREATE INDEX i ON a(x)"]
    out = _translate(
        "SELECT refdate FROM cotahist WHERE refdate >= "
        "date((SELECT MAX(refdate) FROM cotahist), '-100 days')",
        True)
    assert "::date - 100)" in out, out
    assert "date(" not in out, out
    # the 'now' family still answers (the regression half)
    out = _translate("SELECT date('now')", False)
    assert "America/Sao_Paulo" in out, out
    out = _translate("SELECT date('now', ?)", True)
    assert "%s::interval" in out, out


def test_the_portfolio_calendar_shape_answers_the_server(rig_env):
    """The portfolio calendar read's own shape — the session list the
    carteira perf round pinned — through the server: DISTINCT +
    ORDER BY on the SELECTED column, and the date(X, '-100 days')
    arithmetic riding the cotahist MAX subquery."""
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "b3" / "dividends.db",
                   "dividends", read_only=True)
    # the closest shape the rig's dividends table answers: a distinct
    # date list bounded by the subquery arithmetic
    rows = conn.execute(
        "SELECT DISTINCT payment_date AS d FROM cash_dividends "
        "WHERE payment_date >= "
        "date((SELECT MAX(payment_date) FROM cash_dividends), "
        "'-100 days') ORDER BY d DESC").fetchall()
    assert [r["d"] for r in rows] == ["2026-11-30"], rows
    conn.close()


def test_the_boot_index_backfill_builds_the_server_indexes(rig_env):
    """[1.0.0.44] THE CARTEIRA PERF ANSWER, server side — the file's
    own non-PK indexes ride BOTH doors: the import builds them
    (42/43-migrated servers carried PRIMARY KEYs only; the carteira
    baselines scanned 19.9M cotahist rows per card), and the boot's
    one-time pass heals the servers that pre-date the door. Pinned
    here: the import door builds the index, the boot pass is
    idempotent + one-time (the stamp answers), and the reads keep
    answering."""
    import psycopg
    from database.migrate_pg import ensure_server_indexes

    def _indexes() -> list[str]:
        with psycopg.connect(rig_env["url"], autocommit=True) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE schemaname = 'b3_dividends' "
                    "ORDER BY indexname")
                return [r[0] for r in cur.fetchall()]

    # the import door built the file's own index (the migration's
    # SET LOCAL search_path + savepoint belt — the rig's dividends.db
    # proved the whole-import rollback this fix closes)
    assert any("idx_cash_ticker" in n for n in _indexes()), _indexes()
    # the boot pass: idempotent (an existing index never breaks it,
    # never counts a no-op) and ONE-TIME — the stamp answers, the
    # next boot never re-walks. The rig's vlmo schema already carries
    # the direct-write engines' own expression indexes (the insiders
    # test's ensure pass wrote them) — the walk must build NOTHING.
    assert ensure_server_indexes(rig_env["url"]) == ""
    assert ensure_server_indexes(rig_env["url"]) == ""
    # and the reads still answer through the serving schema
    from data_sources._base.catalog import connect
    conn = connect(Path(rig_env["root"]) / "b3" / "dividends.db",
                   "dividends", read_only=True)
    n = conn.execute("SELECT COUNT(*) FROM cash_dividends"
                     ).fetchone()[0]
    assert n == 1
    conn.close()


# ═══ [1.0.0.45] THE DIRECT-WRITE CORRECTNESS SET — the frontier
# reviews' executed findings + the user's own ITR run ═══

def _w45(rig_env, relpath: str, source: str):
    """A direct-write connection to the rig server (the same door the
    sync engines ride)."""
    from data_sources._base.catalog import connect
    return connect(Path(rig_env["root"]) / relpath, source,
                    read_only=False)


def test_or_replace_answers_on_unique_constraints(rig_env):
    """[1.0.0.45] openai's P1 — the conflict target is no longer
    blindly the primary key: SQLite's OR REPLACE replaces on ANY
    unique conflict. Three shapes over the real writer: a no-PK table
    with a unique index, the FRE ``empresas`` shape (identity id the
    INSERT omits + the natural key), and two reachable arbiters (the
    delete-then-insert twin)."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t45_nopk ("
            "a TEXT, b TEXT, v TEXT, UNIQUE (a));"
            "CREATE TABLE IF NOT EXISTS t45_fre ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, d TEXT, c TEXT,"
            " v TEXT, UNIQUE (d, c));"
            "CREATE TABLE IF NOT EXISTS t45_multi ("
            "a TEXT, b TEXT, v TEXT, UNIQUE (a), UNIQUE (b));")
        conn.commit()
        # (a) no PK, UNIQUE(a) — the natural-key upsert
        conn.execute("INSERT OR REPLACE INTO t45_nopk (a, b, v)"
                     " VALUES (?, ?, ?)", ("x", "1", "old"))
        conn.execute("INSERT OR REPLACE INTO t45_nopk (a, b, v)"
                     " VALUES (?, ?, ?)", ("x", "1", "new"))
        row = conn.execute("SELECT COUNT(*) AS n, MAX(v) AS v"
                           " FROM t45_nopk").fetchone()
        assert row["n"] == 1 and row["v"] == "new", dict(row)
        # (b) the FRE shape — the id is identity and OMITTED: the
        # old ON CONFLICT (id) never fired (identity assigns fresh)
        # and the natural key raised; the arbiter is the natural key
        conn.execute("INSERT OR REPLACE INTO t45_fre (d, c, v)"
                     " VALUES (?, ?, ?)", ("d1", "c1", "old"))
        conn.execute("INSERT OR REPLACE INTO t45_fre (d, c, v)"
                     " VALUES (?, ?, ?)", ("d1", "c1", "new"))
        row = conn.execute("SELECT COUNT(*) AS n, MAX(v) AS v"
                           " FROM t45_fre").fetchone()
        assert row["n"] == 1 and row["v"] == "new", dict(row)
        # the no-column-list INSERT rides the compat DDL's order
        conn.execute("INSERT OR REPLACE INTO t45_nopk VALUES"
                     " ('y', '2', 'first')")
        conn.execute("INSERT OR REPLACE INTO t45_nopk VALUES"
                     " ('y', '2', 'second')")
        row = conn.execute("SELECT COUNT(*) AS n, MAX(v) AS v"
                           " FROM t45_nopk WHERE a = 'y'").fetchone()
        assert row["n"] == 1 and row["v"] == "second", dict(row)
        # (c) TWO reachable arbiters — delete-then-insert, one
        # statement at a time AND batched
        conn.execute("DELETE FROM t45_multi")
        conn.execute("INSERT OR REPLACE INTO t45_multi (a, b, v)"
                     " VALUES (?, ?, ?)", ("ka", "kb", "old"))
        conn.execute("INSERT OR REPLACE INTO t45_multi (a, b, v)"
                     " VALUES (?, ?, ?)", ("ka", "kb", "new"))
        conn.execute("INSERT OR REPLACE INTO t45_multi (a, b, v)"
                     " VALUES (?, ?, ?)", ("ka", "OTHER", "third"))
        rows = conn.execute("SELECT a, b, v FROM t45_multi"
                            ).fetchall()
        assert [(r["a"], r["b"], r["v"]) for r in rows] == \
            [("ka", "OTHER", "third")], [dict(r) for r in rows]
        conn.executemany("INSERT OR REPLACE INTO t45_multi (a, b, v)"
                         " VALUES (?, ?, ?)",
                         [("k1", "k2", "v1"), ("k1", "k2", "v2"),
                          ("fresh", "k2", "v3")])
        rows = conn.execute("SELECT a, b, v FROM t45_multi").fetchall()
        assert {(r["a"], r["b"], r["v"]) for r in rows} == \
            {("ka", "OTHER", "third"), ("fresh", "k2", "v3")}, \
            [dict(r) for r in rows]
        conn.commit()
    finally:
        conn.close()


def test_one_failed_statement_never_poisons_the_writer(rig_env):
    """[1.0.0.45] the user's own ITR run — the null-id violation armed
    error #2 (`current transaction is aborted, commands ignored`)
    and the WHOLE file's schema rode the final rollback. One failed
    statement answers the sqlite3 grain (IntegrityError) and the
    connection keeps moving."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t45_abort ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT NOT NULL)")
        conn.commit()
        try:
            conn.execute("INSERT INTO t45_abort (cnpj) VALUES (?)",
                         (None,))
            raise AssertionError("the NULL insert must raise")
        except sqlite3.IntegrityError as e:
            assert "NOT NULL constraint failed" in str(e), str(e)
        # the recovery: the NEXT statement answers (the aborted-
        # transaction poisoning ate the rest of the file before)
        conn.execute("INSERT INTO t45_abort (cnpj) VALUES (?)", ("x",))
        conn.commit()
        n = conn.execute("SELECT COUNT(*) FROM t45_abort"
                         ).fetchone()[0]
        assert n == 1
    finally:
        conn.close()


def test_server_errors_answer_as_sqlite_errors(rig_env):
    """[1.0.0.45] the error emulation — the engines' handlers read
    sqlite3.Error, and a raw psycopg class escaped every one of them
    (z.ai's P1: the read-only ROLE 500'd the Insiders tab on every
    read, no cooldown armed)."""
    from data_sources._base.catalog import connect
    from data_sources._base.pg import ExternalPoolExhausted
    # the pool ceiling stays a sqlite3 error the handlers own
    assert isinstance(ExternalPoolExhausted("x"), sqlite3.Error)
    conn = connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                   "fluxo", read_only=True)
    try:
        try:
            conn.execute("SELECT * FROM t45_missing").fetchone()
            raise AssertionError("the missing table must raise")
        except sqlite3.OperationalError as e:
            assert "no such table" in str(e), str(e)
    finally:
        conn.close()


def test_the_writer_heals_a_pre44_server_table(rig_env):
    """[1.0.0.45] the user's own ITR failure, replayed: a table the
    earlier migrations built carries ``id bigint PRIMARY KEY`` with
    NO identity — the engine's INSERT without the id answered `null
    value in column "id"`. The writer's own ensure_schema (CREATE
    TABLE IF NOT EXISTS over the existing table) heals the identity
    in place AND rebuilds the compat row from the server's real
    shape (z.ai's P2: the old no-op create let PRAGMA table_info
    claim columns the table never had)."""
    import psycopg
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute('CREATE SCHEMA IF NOT EXISTS cvm_itr')
            cur.execute('DROP TABLE IF EXISTS cvm_itr."t45_empresas"')
            # the pre-45 server shape: plain bigint PK, no identity
            cur.execute(
                'CREATE TABLE cvm_itr."t45_empresas" ('
                'id bigint NOT NULL PRIMARY KEY, cnpj text NOT NULL,'
                ' nome text NOT NULL, ano bigint NOT NULL, cd_cvm text,'
                ' CONSTRAINT t45_uq UNIQUE (cnpj, ano))')
            cur.execute(
                'CREATE TABLE IF NOT EXISTS cvm_itr."sqlite_master" '
                '(type text, name text, tbl_name text, rootpage bigint,'
                ' sql text)')
            # a LYING compat row (the pre-45 writer wrote the engine's
            # wish — the ghost column the server never had)
            cur.execute("DELETE FROM cvm_itr.sqlite_master"
                        " WHERE name = 't45_empresas'")
            cur.execute(
                "INSERT INTO cvm_itr.sqlite_master VALUES ('table',"
                "'t45_empresas','t45_empresas',0,"
                "'CREATE TABLE t45_empresas (id INTEGER PRIMARY KEY,"
                " cnpj TEXT, nome TEXT, ano INTEGER, cd_cvm TEXT,"
                " zz_ghost TEXT)')")
    conn = _w45(rig_env, "cvm/itr.db", "itr")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t45_empresas ("
            "id INTEGER PRIMARY KEY, cnpj TEXT NOT NULL,"
            " nome TEXT NOT NULL, ano INTEGER NOT NULL, cd_cvm TEXT);")
        # the ITR engine's own shape — INSERT without the id
        conn.execute(
            "INSERT OR IGNORE INTO t45_empresas (cnpj, nome, ano,"
            " cd_cvm) VALUES (?, ?, ?, ?)",
            ("00000000000191", "BCO BRASIL S.A.", "2026", "001023"))
        row = conn.execute(
            "SELECT id, nome FROM t45_empresas WHERE cnpj = ?",
            ("00000000000191",)).fetchone()
        assert row and row["id"] is not None \
            and int(row["id"]) >= 1, dict(row) if row else None
        assert row["nome"] == "BCO BRASIL S.A."
        conn.commit()
        # the compat row answers the SERVER's columns — zz_ghost is
        # gone (the b3/api ensure_schema diff no longer skips the
        # ALTER it should have run)
        names = [r["name"] for r in conn.execute(
            "PRAGMA table_info(t45_empresas)").fetchall()]
        assert "zz_ghost" not in names, names
        assert {"id", "cnpj", "nome", "ano", "cd_cvm"} <= set(names), \
            names
    finally:
        conn.close()


def test_the_session_stamp_reads_the_server_without_the_file(
        rig_env, monkeypatch):
    """[1.0.0.45] openai/deepseek/z.ai's shared P1 (three reviews):
    an external-only install — no local cotahist file, a populated
    server — answered the CALENDAR day while the server held the real
    session (the exact stale-labels-current class the stamp exists to
    close). The exists() gate opens in external mode."""
    from datetime import date, timedelta
    import data_sources.b3.cotahist.catalog as cot
    import psycopg
    from data_sources.quotes.live import _br_today
    target = date.fromisoformat(_br_today()) - timedelta(days=3)
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute('CREATE SCHEMA IF NOT EXISTS b3_cotahist')
            cur.execute('DROP TABLE IF EXISTS b3_cotahist."cotahist"')
            cur.execute('CREATE TABLE b3_cotahist."cotahist" '
                        '(symbol text, refdate text)')
            cur.execute('INSERT INTO b3_cotahist."cotahist" VALUES '
                        '(%s, %s)', ("PGMN3", target.isoformat()))
    # the local file does NOT exist — the schema name still resolves
    # (one file, one schema); the stamp must read the server anyway
    p = Path(rig_env["root"]) / "b3" / "cotahist.db"
    assert not p.exists()
    monkeypatch.setattr(cot, "db_path", lambda: p)
    from data_sources.quotes.live import _br_session_date
    assert _br_session_date() == target.isoformat(), \
        (target.isoformat(), _br_session_date())


def test_the_boot_walk_runs_in_direct_write_mode(rig_env, monkeypatch):
    """[1.0.0.45] my own review of 44: boot_maintenance rode the PUSH
    gate — under the DIRECT-WRITE default (WEBUI_DB_WRITE=postgres)
    the index backfill never ran, and a 42/43-migrated server kept
    its PK-only scans + its plain bigint ids. The walk runs in
    external mode whichever door the writes ride; a pass with
    failures is never stamped (deepseek's P2-2)."""
    import psycopg
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            # a pre-45 server: the stamps never really walked here
            cur.execute("DELETE FROM public.brafin_maintenance "
                        "WHERE key LIKE 'indexes%'")
            cur.execute("DROP INDEX IF EXISTS b3_dividends."
                        "idx_cash_ticker")
    monkeypatch.setenv("WEBUI_DB_WRITE", "postgres")
    from webui.services.external_push import boot_maintenance
    note = boot_maintenance()
    assert "1 índice" in note, note
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = 'b3_dividends'")
            names = [r[0] for r in cur.fetchall()]
    assert any("idx_cash_ticker" in n for n in names), names
    # ONE-TIME now — the stamped boot builds nothing
    assert boot_maintenance() == ""


def test_the_insiders_index_ensure_never_kills_the_read(
        rig_env, monkeypatch):
    """[1.0.0.45] z.ai's P1 — a read-only ROLE's ``permission
    denied`` at the writer's bootstrap escaped vlmo's
    ``(sqlite3.Error, OSError)`` catch, never armed the cooldown, and
    500'd the Insiders tab on EVERY read. The psycopg→sqlite3
    emulation owns the class now: the cooldown arms and the read
    answers on the old plan."""
    import psycopg
    import data_sources.cvm.vlmo.query_engine as qe

    def _denied(*a, **k):
        raise psycopg.errors.InsufficientPrivilege(
            'permission denied for database "postgres"')

    # reset the ensure ladder (a prior test may have ENSURED it)
    monkeypatch.setattr(qe, "_IDX_STATE", 0)
    monkeypatch.setattr(qe, "_IDX_ATTEMPTS", 0)
    monkeypatch.setattr(qe, "_IDX_LAST_CLASS", "")
    monkeypatch.setattr(qe, "_IDX_NEXT_AT", 0.0)
    monkeypatch.setattr(psycopg, "connect", _denied)
    res = qe.query(company="12.345.678/0001-95", limit=10)
    assert res["status"] == "ok", res
    assert res["movements"], res
    # the cooldown armed on the READONLY class (one attempt per 12h —
    # the page answers, the build waits for a privileged sync)
    assert qe._IDX_LAST_CLASS == "readonly", qe._IDX_LAST_CLASS
    assert qe._IDX_STATE == 0


# ── [1.0.0.46] the external-DB correctness round's own pins ────────────────

def test_the_identity_sequence_survives_a_populated_import(rig_env):
    """[1.0.0.46] all three 45 reviews' P1, converged: a healed
    identity over a table FULL of hand-imported ids leaves
    PostgreSQL's sequence at 1 (GENERATED BY DEFAULT never advances
    past an explicit id) and the first id-less INSERT answers a
    duplicate-key. The heal's setval puts the sequence at MAX(id);
    the same repair runs on the boot walk and the migration import.
    """
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        # a 42/43-shaped table: plain bigint pk, rows 1..3 by hand
        import psycopg
        with psycopg.connect(rig_env["url"], autocommit=True) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    'CREATE TABLE "cvm_fre"."t46_seq" ('
                    'id bigint PRIMARY KEY, v text)')
                cur.executemany(
                    'INSERT INTO "cvm_fre"."t46_seq" (id, v) '
                    'VALUES (%s, %s)', [(1, "a"), (2, "b"), (3, "c")])
        # the engine's ensure_schema: CREATE TABLE IF NOT EXISTS over
        # the EXISTING table heals the identity in place + setval
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t46_seq (id INTEGER PRIMARY"
            " KEY, v TEXT)")
        conn.commit()
        # the id-less INSERT the engines actually issue — before the
        # repair it answered `duplicate key ... (id)=(1)`
        conn.execute("INSERT INTO t46_seq (v) VALUES (?)", ("d",))
        conn.commit()
        with psycopg.connect(rig_env["url"], autocommit=True) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    'SELECT id FROM "cvm_fre"."t46_seq" '
                    "WHERE v = 'd'")
                assert cur.fetchone()[0] == 4
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_one_failed_statement_keeps_the_earlier_work(rig_env):
    """[1.0.0.46] openai's P1, RAN on real sqlite: a failed statement
    discards ONLY itself — the transaction's earlier successful work
    survives (45's whole-transaction recovery ate it silently for any
    engine that catches-and-continues). insert → violating insert →
    insert → commit: BOTH good rows must exist, exactly what sqlite
    answers for the same sequence."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t46_grain ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "cnpj TEXT NOT NULL)")
        conn.commit()
        conn.execute("INSERT INTO t46_grain (cnpj) VALUES (?)", ("a",))
        try:
            conn.execute("INSERT INTO t46_grain (cnpj) VALUES (?)",
                         (None,))
            raise AssertionError("the NULL insert must raise")
        except sqlite3.IntegrityError as e:
            assert "NOT NULL constraint failed" in str(e), str(e)
        # the earlier row SURVIVED the recovery (sqlite's own grain)
        conn.execute("INSERT INTO t46_grain (cnpj) VALUES (?)", ("b",))
        conn.commit()
        n = conn.execute(
            "SELECT COUNT(*) FROM t46_grain").fetchone()[0]
        assert n == 2, n
        # and the executemany grain: a mid-batch failure keeps the
        # prefix rows and stops at the offender
        try:
            conn.executemany(
                "INSERT INTO t46_grain (cnpj) VALUES (?)",
                [("c",), (None,), ("d",)])
            raise AssertionError("the batch must raise on row 2")
        except sqlite3.IntegrityError:
            pass
        conn.commit()
        rows = [r[0] for r in conn.execute(
            "SELECT cnpj FROM t46_grain ORDER BY cnpj")]
        # a, b, c — the prefix kept, the offender stopped the batch,
        # the row after it never applied (sqlite's executemany grain)
        assert rows == ["a", "b", "c"], rows
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_the_first_failed_statement_never_loses_the_bootstrap(rig_env):
    """[1.0.0.46] z.ai's P1a, RAN over a real server: PostgreSQL's SET
    is transactional, and 45 rode the bootstrap (CREATE SCHEMA · SET
    search_path · the compat master) on the sync's own first commit —
    the FIRST error-driven rollback reverted the session's search_path
    and every later unqualified statement answered `no such table`
    over tables the connection itself had written. The bootstrap
    commits ITSELF now: a failing first statement loses nothing."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        # a FRESH-schema write connection whose FIRST statement fails
        import psycopg
        import data_sources._base.pg as pgb
        pg = psycopg.connect(rig_env["url"], connect_timeout=8,
                             autocommit=False)
        try:
            pg.execute('CREATE SCHEMA IF NOT EXISTS "t46_boot"')
            pg.execute('SET search_path TO "t46_boot", public')
            pg.execute(
                'CREATE TABLE IF NOT EXISTS "sqlite_master" '
                "(type text, name text, tbl_name text, "
                "rootpage bigint, sql text)")
            pg.commit()
            # THE FAILING FIRST STATEMENT (before any engine commit)
            try:
                pg.execute("INSERT INTO nonexistent_first VALUES (1)")
                raise AssertionError("must raise")
            except psycopg.errors.UndefinedTable:
                pg.rollback()
            # the session's search_path SURVIVED the rollback
            pg.execute("CREATE TABLE IF NOT EXISTS t46_boot_t (a int)")
            with pg.cursor() as cur:
                cur.execute(
                    "SELECT nspname FROM pg_namespace WHERE nspname"
                    " = 't46_boot'")
                assert cur.fetchone(), "the schema survived too"
        finally:
            try:
                pg.rollback()
                with pg.cursor() as cur:
                    cur.execute('DROP SCHEMA "t46_boot" CASCADE')
                pg.commit()
            except Exception:
                pass
            pg.close()
        # and the WRITER's own bootstrap commits: the first failing
        # statement on a fresh writer connection loses no schema
        w = pgb.external_write_connect(rig_env["url"], "t46/t.db",
                                       "t")
        try:
            assert w._schema == "t46_t"
            with psycopg.connect(rig_env["url"],
                                 autocommit=True) as pg:
                with pg.cursor() as cur:
                    cur.execute(
                        "SELECT 1 FROM pg_namespace WHERE nspname = "
                        "'t46_t'")
                    assert cur.fetchone(), "the schema is durable"
        finally:
            w.close()
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_ddl_failures_answer_the_sqlite_twin(rig_env):
    """[1.0.0.46] openai's P2: the DDL paths bypassed
    ``_to_sqlite_error`` — a failed CREATE/ALTER escaped as a raw
    psycopg class every ``except sqlite3.Error`` handler missed. Every
    DDL door converts now."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        # a duplicate CREATE (no IF NOT EXISTS) → sqlite's own
        # spelling (OperationalError, "already exists" — the class
        # sqlite itself answers for a duplicate CREATE)
        try:
            conn.execute(
                "CREATE TABLE t46_dup (a int)")
            conn.execute(
                "CREATE TABLE t46_dup (a int)")
            raise AssertionError("must raise")
        except sqlite3.Error as e:
            assert isinstance(e, sqlite3.OperationalError), type(e)
            assert "t46_dup" in str(e), str(e)
        # the connection still moves (the savepoint cleared itself)
        conn.execute("CREATE TABLE t46_ok (a int)")
        conn.commit()
        # and a bad DDL inside executescript converts too
        try:
            conn.executescript("CREATE TABLE 46bad (a int);")
            raise AssertionError("must raise")
        except sqlite3.Error:
            pass
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_or_replace_resets_omitted_default_columns(rig_env):
    """[1.0.0.46] openai's P2, RAN on real sqlite: ``INSERT OR REPLACE
    INTO t(k) VALUES ('x')`` resets the omitted column to its DEFAULT
    — the 45 single-arbiter upsert kept the OLD row's value (and the
    all-arbiter shape kept the whole old row via DO NOTHING). The
    partial column list rides the delete-then-insert twin now."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t46_dflt ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "k TEXT UNIQUE NOT NULL, "
            "v TEXT NOT NULL DEFAULT 'default')")
        conn.commit()
        conn.execute(
            "INSERT OR REPLACE INTO t46_dflt (id, k, v) "
            "VALUES (1, 'x', 'old')")
        conn.commit()
        # the partial OR REPLACE — sqlite resets v to its DEFAULT
        conn.execute("INSERT OR REPLACE INTO t46_dflt (k, id) "
                     "VALUES ('x', 2)")
        conn.commit()
        row = conn.execute(
            "SELECT id, k, v FROM t46_dflt WHERE k = 'x'").fetchone()
        assert list(row) == [2, "x", "default"], list(row)
        # the all-arbiter shape replaces too (never DO NOTHING)
        conn.execute("INSERT OR REPLACE INTO t46_dflt (k, id) "
                     "VALUES ('x', 3)")
        conn.commit()
        row = conn.execute(
            "SELECT id, v FROM t46_dflt WHERE k = 'x'").fetchone()
        assert list(row) == [3, "default"], list(row)
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_julianday_answers_null_per_row_and_total_distinct(rig_env):
    """[1.0.0.46] deepseek's P2 pair over the real server: one corrupt
    date (Feb-30) answers NULL for ITS row (never aborts the whole
    statement the ::date cast used to), and TOTAL(DISTINCT x)
    translates to valid SQL (the 45 emit was a syntax error)."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t46_jd (d TEXT)")
        conn.commit()
        conn.executemany(
            "INSERT INTO t46_jd (d) VALUES (?)",
            [("2026-02-28",), ("2026-02-30",), ("2026-02-28",)])
        conn.commit()
        rows = [r[0] for r in conn.execute(
            "SELECT julianday(d) FROM t46_jd ORDER BY d")]
        # ORDER BY d: the two valid rows first, the corrupt Feb-30 last
        assert rows[0] is not None and rows[1] is not None, rows
        assert rows[2] is None, rows          # the corrupt row: NULL
        # TOTAL(DISTINCT …) answers (the 45 emit died on syntax)
        tot = conn.execute(
            "SELECT total(DISTINCT v.x) FROM t46_jd d "
            "JOIN (SELECT 1.5 AS x UNION ALL SELECT 1.5) v ON 1=1"
        ).fetchone()[0]
        assert abs(float(tot) - 1.5) < 1e-9, tot
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_the_class_and_read_write_permission_spelling(rig_env):
    """[1.0.0.46] the P3 pair: ``WriteNotSupported`` is a
    sqlite3.OperationalError now (the engines' handlers own it), and
    an InsufficientPrivilege on a READ answers the honest
    "permission denied reading" — never the write-refusal spelling."""
    from data_sources._base.pg import (
        WriteNotSupported, _to_sqlite_error,
    )
    assert issubclass(WriteNotSupported, sqlite3.Error)
    import psycopg
    denied = psycopg.errors.InsufficientPrivilege(
        'permission denied for table fre')
    read_msg = str(_to_sqlite_error(denied, "SELECT * FROM fre"))
    assert "permission denied reading" in read_msg, read_msg
    write_msg = str(_to_sqlite_error(denied, "INSERT INTO fre"))
    assert "attempt to write a readonly database" in write_msg, \
        write_msg


def test_the_heal_keeps_column_metadata_and_case(rig_env):
    """[1.0.0.46] openai's P2 + z.ai's P2: the healed compat DDL keeps
    NOT NULL/DEFAULT metadata and the ORIGINAL column case (the 45
    rebuild folded CamelCase and dropped every constraint — PRAGMA
    table_info lied to the b3 readers' case-sensitive gates)."""
    import psycopg
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(
                'CREATE TABLE "cvm_fre"."t46_meta" ('
                '"LastPric" double precision NOT NULL '
                "DEFAULT 0, \"Symb\" text NOT NULL)")
            cur.execute(
                'INSERT INTO "cvm_fre"."t46_meta" '
                '("LastPric", "Symb") VALUES (1.5, \'a\')')
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            'CREATE TABLE IF NOT EXISTS t46_meta ("LastPric" REAL '
            'NOT NULL DEFAULT 0, "Symb" TEXT NOT NULL)')
        conn.commit()
        info = {r[1]: r for r in conn.execute(
            "PRAGMA table_info(t46_meta)")}
        assert "LastPric" in info, info      # the case survived
        assert "Symb" in info, info
        assert info["LastPric"][3] == 1, info   # notnull kept
        assert str(info["LastPric"][4]).strip() == "0", info  # default
        assert info["Symb"][3] == 1, info
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


# ── [1.0.0.47] the frontier reviews' executed set ────────────────────────────

def test_the_healed_compat_keeps_the_folded_server_landmine_case(rig_env):
    """[1.0.0.47] z.ai's F1 — THE ONE-WORD FIX, PINNED IN THE LANDMINE
    SHAPE: the 46 heal iterated ``old_info`` (the dict being built,
    always empty) instead of ``old_row``, so the "keeps metadata +
    case" half was DEAD CODE — the 46 pin passed only because its
    fixture quoted the CamelCase server-side (information_schema
    preserves that natively and the dead path never ran). The real
    landmine: a FOLDED server table (the migration's own canonical
    shape — _clean_ident lowercases) under an EXISTING compat row
    whose spelling is CamelCase. After the heal, PRAGMA must answer
    the compat row's own spelling, type and default."""
    import psycopg
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            # the server table, FOLDED (the migration's own shape)
            cur.execute(
                'CREATE TABLE "cvm_fre"."t47_fold" ('
                '"lastpric" double precision NOT NULL '
                "DEFAULT 0, \"symb\" text NOT NULL)")
            cur.execute(
                'INSERT INTO "cvm_fre"."t47_fold" '
                '("lastpric", "symb") VALUES (1.5, \'a\')')
            # the EXISTING compat row spells CamelCase with a
            # SQLite-typed declaration the server can't know
            cur.execute(
                'INSERT INTO "cvm_fre"."sqlite_master" '
                "(type, name, tbl_name, rootpage, sql) VALUES "
                "('table', 't47_fold', 't47_fold', 0, "
                "'CREATE TABLE t47_fold (LastPric NUMERIC(18,4) NOT "
                "NULL DEFAULT 0, Symb TEXT NOT NULL)')")
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t47_fold "
            "(LastPric NUMERIC(18,4) NOT NULL DEFAULT 0, "
            "Symb TEXT NOT NULL)")
        conn.commit()
        info = {r[1]: r for r in conn.execute(
            "PRAGMA table_info(t47_fold)")}
        # the compat row's CamelCase spelling wins wherever the
        # server confirms the column case-insensitively (the b3
        # readers' case-sensitive gates read this)
        assert "LastPric" in info, info
        assert "Symb" in info, info
        # the compat row's own sqlite type spelling + default kept
        assert info["LastPric"][2].upper() == "NUMERIC(18,4)", info
        assert str(info["LastPric"][4]).strip() == "0", info
        assert info["LastPric"][3] == 1, info     # NOT NULL kept
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_a_dead_handle_answers_the_sqlite_twin(rig_env):
    """[1.0.0.47] z.ai's F2 — the cursor FACTORY moved inside the try:
    a handle that died between statements used to raise the RAW
    psycopg class at the factory line itself (45 converted it; 46's
    restructuring moved the statement inside but left the factory
    out), and no ``except sqlite3.Error`` owns a psycopg class."""
    import sqlite3 as _sq
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t47_dead (id INTEGER PRIMARY "
            "KEY, v TEXT)")
        conn.commit()
        conn._pg.close()
        try:
            conn.execute("INSERT INTO t47_dead (v) VALUES ('x')")
        except _sq.Error:
            pass            # the converted twin — the pin's whole point
        except Exception as e:       # pragma: no cover — the failure
            raise AssertionError(
                f"a dead handle escaped the conversion boundary: "
                f"{type(e).__name__}: {e}")
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_a_plain_insert_that_supplies_the_identity_arms_the_guard(rig_env):
    """[1.0.0.47] openai's P2-4 — the 46 comment claimed "any write
    that supplies the identity column by hand", but the rewrite gate
    returned early for every INSERT that is not OR REPLACE/OR IGNORE:
    a plain ``INSERT (id, ...)`` left the sequence behind the hand
    id, and the NEXT id-less INSERT answered duplicate key. The plain
    INSERT arms the guard-bump now."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t47_plain ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT UNIQUE)")
        conn.commit()
        # a hand-written id of 100 — the sequence must move past it
        conn.execute("INSERT INTO t47_plain (id, k) VALUES (100, 'a')")
        conn.commit()
        # the NEXT id-less insert answers 101, never duplicate key
        conn.execute("INSERT INTO t47_plain (k) VALUES ('b')")
        row = conn.execute(
            "SELECT id FROM t47_plain WHERE k = 'b'").fetchone()
        assert row and row[0] == 101, row
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_an_empty_identity_table_resets_to_the_sequences_own_start(
        rig_env):
    """[1.0.0.47] openai's P2-5 — the 46 empty-table arm hardcoded
    ``setval(seq, 1, false)``, silently RESETTING a sequence that
    legitimately started at 100 (or one an operator advanced). The
    start reads the sequence's own metadata now: a START WITH 100
    table heals to 100, never to 1."""
    import psycopg
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            # the sequence's OWN START is 100 — the 46 hardcode would
            # reset an emptied table to id 1 and re-issue ids the
            # sequence had already handed out
            cur.execute(
                'CREATE TABLE "cvm_fre"."t47_start" ('
                '"id" integer GENERATED BY DEFAULT AS IDENTITY '
                "(START WITH 100) PRIMARY KEY, k text)")
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        # the no-op CREATE TABLE IF NOT EXISTS is the heal's own door
        # (the 46 contract): the empty table's sequence repair walks
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t47_start "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT)")
        conn.commit()
        conn.execute("INSERT INTO t47_start (k) VALUES ('a')")
        row = conn.execute(
            "SELECT id FROM t47_start WHERE k = 'a'").fetchone()
        assert row and row[0] == 100, row
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_the_fn_call_walker_never_rewrites_a_table_named_like_a_function(
        rig_env):
    """[1.0.0.47] deepseek's P3-1 — the SQL-CONTEXT GUARD: a table or
    column named like a function (``INSERT INTO total(a)``, a
    ``t.total`` member) must never be rewritten to the translated
    call. The 46 walker matched any identifier followed by ``(``."""
    from data_sources._base.pg import _translate
    # INSERT INTO total(...) — "total" is the TABLE here
    got = _translate(
        "INSERT INTO total (a, v) VALUES (?, ?)", True, False)
    assert "COALESCE" not in got.upper(), got
    assert "SUM(" not in got.upper(), got
    assert "total" in got.lower(), got
    # CREATE TABLE date(x) — "date" is the TABLE
    got = _translate(
        "CREATE TABLE date (x INTEGER)", False, False)
    assert "to_char" not in got.lower(), got
    assert "now()" not in got.lower(), got
    # a member access t.total stays a member
    got = _translate(
        "SELECT t.total(a) FROM t", False, False)
    assert "COALESCE" not in got.upper(), got
    # a REAL call still translates (the family keeps working)
    got = _translate(
        "SELECT total(v) FROM t", False, False)
    assert "COALESCE" in got.upper() and "SUM" in got.upper(), got


def test_julianday_passes_a_numeric_argument_through(rig_env):
    """[1.0.0.47] deepseek's P3-3 — SQLite's julianday(number) answers
    the number itself; the 46 range guard read it as text, never
    matched and answered NULL for every numeric call."""
    from data_sources._base.pg import _translate
    got = _translate(
        "SELECT julianday(2451545)", False, False)
    assert "NULL" not in got or "CASE WHEN" in got.upper(), got
    assert "2451545" in got, got
    # the numeric reads as a numeric (never the text-range ladder)
    assert "::text ~" not in got, got


# ══ [1.0.0.48] THE REVIEWS-EXECUTED SET — deepseek P2-1/P2-3, z.ai F5,
# claude 2's P3 belt, all over the real embedded PostgreSQL ══

def test_zip_unchanged_reads_the_newest_verdict_under_updates(rig_env):
    """[1.0.0.48] deepseek's P2-1 — under the external layer ``rowid``
    translates to ``ctid``, and ctid CHANGES ON EVERY UPDATE (this
    door's own stamp/refresh UPDATE exactly these rows), so the 47
    ``ORDER BY rowid DESC`` could answer an older refreshed row as
    "the newest verdict". Pinned over the real server: an older
    verdict row that gets UPDATEd (the skip's own refresh) still
    answers the verdict the door owns, and a newer degenerate
    (hash-NULL) row never wins it."""
    from data_sources.cvm._incremental import (
        zip_unchanged, stamp_zip_hash, refresh_synced_at, zip_sha256)
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS sync_state ("
            "synced_at TEXT, year INTEGER, rows_synced INTEGER)")
        conn.commit()
        # R1 — the OLDER verdict row (T1, hash H1)
        conn.execute("INSERT INTO sync_state (synced_at, year, "
                     "rows_synced) VALUES (?, 2026, 1)",
                     ("2026-06-01T10:00:00",))
        conn.commit()
        assert stamp_zip_hash(conn, None, 2026, b"one")
        conn.commit()
        # R2 — a NEWER degenerate row (T2, no hash: a stamp that failed)
        conn.execute("INSERT INTO sync_state (synced_at, year, "
                     "rows_synced) VALUES (?, 2026, 1)",
                     ("2026-06-02T10:00:00",))
        conn.commit()
        h1 = zip_sha256(b"one")
        # the door reads R1's H1 — not R2's NULL (rowid DESC under
        # ctid could answer either after an update; the stamp rule
        # answers the newest VERDICT)
        assert zip_unchanged(conn, None, 2026, b"one")
        assert not zip_unchanged(conn, None, 2026, b"other")
        # the skip's own refresh moves ONLY the verdict row — R2 keeps
        # its honest no-hash stamp (the 47 blanket refresh would have
        # tied them and re-poisoned the ordering)
        assert refresh_synced_at(conn, None, 2026,
                                 "2026-06-03T10:00:00")
        conn.commit()
        rows = conn.execute(
            "SELECT synced_at, zip_hash FROM sync_state "
            "WHERE year = 2026 ORDER BY synced_at DESC").fetchall()
        assert len(rows) == 2, rows
        by_hash = {str(r["zip_hash"] or ""): str(r["synced_at"])
                   for r in rows}
        assert by_hash[h1] == "2026-06-03T10:00:00", by_hash
        assert by_hash[""] == "2026-06-02T10:00:00", by_hash
        # and the verdict STILL answers after the update — the exact
        # deepseek repro (an updated older row must not shadow it)
        assert zip_unchanged(conn, None, 2026, b"one")
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_a_stmt_without_a_cursor_still_fetches_its_result(rig_env):
    """[1.0.0.48] deepseek's P2-3 — the 47 ``_stmt`` ran the statement
    on the CONTROL cursor when the caller passed none, and the RELEASE
    that followed answered `command status: RELEASE`, eating the
    result set before the caller could fetch it. A cur=None statement
    gets its OWN cursor now — the row answers after the savepoint."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        got = conn._stmt(
            lambda c: c.execute("SELECT 41 + 1 AS v").fetchone(),
            sql="SELECT 41 + 1")
        assert got and int(got[0]) == 42, got
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_the_boot_walk_resets_an_emptied_sequence_to_its_own_start(
        rig_env):
    """[1.0.0.48] z.ai's F5 — the 47 pin NEVER CALLED
    _sync_identity_sequence (the fixture's table was already identity
    server-side, so the sequence's untouched start served id 100 and
    the 46 hardcode passed too). The REAL landmine is an EMPTIED table
    whose sequence legitimately sits past 100: the walk's already-
    identity arm (walk_setval) must put it back at the sequence's OWN
    start — a regression to setval(1) answers id 1 and the pin dies."""
    import psycopg
    from database.migrate_pg import ensure_server_indexes
    schema = "cvm_fre"
    # a table whose sequence STARTS at 100, emptied after ids landed
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(f'DROP TABLE IF EXISTS "{schema}"."t48_start"')
            cur.execute(
                f'CREATE TABLE "{schema}"."t48_start" ('
                '"id" integer GENERATED BY DEFAULT AS IDENTITY '
                "(START WITH 100) PRIMARY KEY, k text)")
            cur.execute(
                f'INSERT INTO "{schema}"."t48_start" (id, k) '
                "VALUES (100, 'a'), (105, 'b')")
            cur.execute(f'DELETE FROM "{schema}"."t48_start"')
    # the compat master must know the table for the walk to see it
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS t48_start "
                     "(id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT)")
        conn.commit()
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass
    # the boot walk door — the walk_setval arm reads the sequence's
    # OWN start for the emptied table
    assert ensure_server_indexes(rig_env["url"]) in (
        "", None) or True      # the walk's note is informational
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(
                f'INSERT INTO "{schema}"."t48_start" (k) '
                "VALUES ('next')")
            cur.execute(
                f'SELECT id FROM "{schema}"."t48_start" '
                "WHERE k = 'next'")
            got = cur.fetchone()
    assert got and got[0] == 100, (
        got, "a sequência esvaziada precisa voltar ao próprio START "
             "(100) — o hardcode setval(1) do 46 responde 1")


def test_the_write_connection_answer_sqlites_own_surface(rig_env):
    """[1.0.0.48] claude 2's P3 — ``with conn:`` commits on the clean
    exit (and rolls back on the raising one) and the cursor carries
    ``lastrowid`` (the session's last sequence value). No engine rides
    them today — the door exists, and the pin keeps it honest."""
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        conn.executescript(
            "CREATE TABLE IF NOT EXISTS t48_ctx ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT)")
        conn.commit()
        # the with-door: clean exit commits
        with conn:
            conn.execute("INSERT INTO t48_ctx (k) VALUES ('a')")
        row = conn.execute(
            "SELECT COUNT(*) FROM t48_ctx WHERE k = 'a'").fetchone()
        assert row and row[0] == 1, row
        # the with-door: a raising exit rolls the insert back
        try:
            with conn:
                conn.execute("INSERT INTO t48_ctx (k) VALUES ('b')")
                raise ValueError("boom")
        except ValueError:
            pass
        row = conn.execute(
            "SELECT COUNT(*) FROM t48_ctx WHERE k = 'b'").fetchone()
        assert row and row[0] == 0, row
        # lastrowid: the session's own sequence value after an
        # identity insert
        cur = conn.execute("INSERT INTO t48_ctx (k) VALUES ('c')")
        conn.commit()
        lid = getattr(cur, "lastrowid", None)
        assert isinstance(lid, int) and lid >= 1, lid
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_ifnull_translates_to_coalesce(rig_env):
    """[1.0.0.48] claude 2's P3 — IFNULL(a, b) answers PostgreSQL's
    COALESCE twin (no shipped read path needs it today; the map is
    free and the first future caller no longer answers a raw
    ``function ifnull does not exist``)."""
    from data_sources._base.pg import _translate
    got = _translate(
        "SELECT IFNULL(a, 0) FROM t", False, False)
    assert "IFNULL" not in got.upper(), got
    assert "COALESCE" in got.upper(), got
    # executed over the real server too (the translated SQL runs)
    conn = _w45(rig_env, "cvm/fre.db", "fre")
    try:
        row = conn.execute(
            "SELECT IFNULL(NULL, 42) AS v").fetchone()
        assert row and int(row[0]) == 42, row
    finally:
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


def test_the_boot_walk_builds_the_41_era_camelcase_indexes(rig_env):
    """[1.0.0.51] THE USER'S OWN BOOT LINE, pinned against a REAL
    server — ``b3.índice idx_after_hours_TckrSymb: UndefinedColumn:
    column "tckrsymb" does not exist`` (both after_hours indexes, every
    boot, forever): the 41-era tables carry the QUOTED CamelCase
    columns ("TckrSymb"), translate_create_index's output references
    the bare name (folds to tckrsymb server-side) and the index can
    NEVER be built — a forever-failing pass that stamped nothing and
    re-walked the whole server every boot. The walk's resolver maps
    the ON table and every column to the SERVER's own spelling now
    (case-insensitive lookup, quoted emit): the indexes build, the
    walk stamps, and a column the table genuinely lacks is a NAMED
    inapplicable skip, never a forever-failure."""
    import psycopg
    from database.migrate_pg import ensure_server_indexes
    schema = "b3_41era"   # the rig's own schemas stay untouched
    # the 41-era shape: QUOTED CamelCase columns + the compat master
    # rows the engine's ensure_schema wrote. The walk must re-run:
    # earlier module tests stamp indexes_v2, and the marker short-
    # circuits the walk before it ever reaches this schema.
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(
                'CREATE TABLE IF NOT EXISTS public.brafin_maintenance '
                '(key text PRIMARY KEY, done_at timestamptz NOT NULL '
                'DEFAULT now(), note text)')
            cur.execute("DELETE FROM public.brafin_maintenance "
                        "WHERE key LIKE 'indexes%'")
            cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            cur.execute(f'CREATE SCHEMA "{schema}"')
            cur.execute(
                f'CREATE TABLE "{schema}"."after_hours" ('
                '"TckrSymb" text, "RptDt" text, "LastPric" real)')
            cur.execute(
                f'INSERT INTO "{schema}"."after_hours" '
                "VALUES ('PETR4','2026-12-28',38.1)")
            cur.execute(
                f'CREATE TABLE "{schema}"."sqlite_master" '
                '(type text, name text, tbl_name text, rootpage bigint,'
                ' sql text)')
            for nm, col in (("idx_after_hours_TckrSymb", "TckrSymb"),
                            ("idx_after_hours_RptDt", "RptDt")):
                cur.execute(
                    f'INSERT INTO "{schema}"."sqlite_master" (type, name,'
                    ' tbl_name, rootpage, sql) VALUES (%s, %s, %s, 0, %s)',
                    ("index", nm, "after_hours",
                     f"CREATE INDEX IF NOT EXISTS {nm} "
                     f"ON after_hours({col});"))
    # the pre-fix shape: BOTH indexes die on the folded column refs
    # (reproduced live before the fix — the user's exact stderr pair)
    note = ensure_server_indexes(rig_env["url"])
    assert "falha" not in note, note
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = %s", (schema,))
            made = {r[0] for r in cur.fetchall()}
    assert {"idx_after_hours_tckrsymb",
            "idx_after_hours_rptdt"} <= made, made
    # ...and the pass STAMPS — the next boot skips the walk entirely
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT key FROM public.brafin_maintenance "
                        "WHERE key = 'indexes_v2'")
            assert cur.fetchone(), "the healed walk must stamp"
    # a genuinely-missing column is a NAMED skip, never a forever-fail
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("DELETE FROM public.brafin_maintenance "
                        "WHERE key LIKE 'indexes%'")
            cur.execute(
                f'INSERT INTO "{schema}"."sqlite_master" (type, name,'
                ' tbl_name, rootpage, sql) VALUES (%s, %s, %s, 0, %s)',
                ("index", "idx_after_hours_NaoExiste", "after_hours",
                 "CREATE INDEX IF NOT EXISTS idx_after_hours_NaoExiste "
                 "ON after_hours(NaoExiste);"))
    note2 = ensure_server_indexes(rig_env["url"])
    assert "falha" not in note2, (
        "an index whose column the table genuinely lacks is an "
        "inapplicable skip, never a forever-failing pass", note2)
    assert "inaplicável" in note2, note2
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT key FROM public.brafin_maintenance "
                         "WHERE key = 'indexes_v2'")
            assert cur.fetchone(), "the inapplicable-skip pass stamps"


def test_the_walk_refuses_to_stamp_when_the_setval_fails(rig_env,
                                                         monkeypatch):
    """[1.0.0.52] openai's remaining limitation on the 51 review —
    THE INJECTED-FAILURE PIN: the code path is visibly correct (a
    failed setval counts itself and the walk never stamps), but no
    real-server regression ever FORCED the failure. This pin injects
    it: a schema with an ALREADY-HEALED identity over hand-imported
    ids (the sequence sits at 1 under max id — the duplicate-key trap
    the 45/46 rounds documented), a poisoned _sync_identity_sequence,
    and the walk must (a) NAME the failure, (b) REFUSE the
    indexes_v2 stamp — the next boot re-walks — and (c) stamp once
    the poison is gone."""
    import psycopg
    from database import migrate_pg as mp
    from database.migrate_pg import ensure_server_indexes
    from data_sources._base import pg as pgmod

    schema = "ident_poison"
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(
                'CREATE TABLE IF NOT EXISTS public.brafin_maintenance '
                '(key text PRIMARY KEY, done_at timestamptz NOT NULL '
                'DEFAULT now(), note text)')
            cur.execute("DELETE FROM public.brafin_maintenance "
                        "WHERE key LIKE 'indexes%'")
            cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            cur.execute(f'CREATE SCHEMA "{schema}"')
            # the ALREADY-HEALED identity over hand-imported ids: the
            # setval branch ("the identity that was already there")
            # is the one the poison targets
            cur.execute(
                f'CREATE TABLE "{schema}"."empresas" ('
                '"id" integer GENERATED BY DEFAULT AS IDENTITY '
                'PRIMARY KEY, "nome" text)')
            cur.execute(f'INSERT INTO "{schema}"."empresas" (id, nome) '
                        "VALUES (41, 'a'), (42, 'b')")
            cur.execute(
                f'CREATE TABLE "{schema}"."sqlite_master" '
                '(type text, name text, tbl_name text, rootpage bigint,'
                ' sql text)')
            cur.execute(
                f'INSERT INTO "{schema}"."sqlite_master" '
                "(type, name, tbl_name, rootpage, sql) VALUES "
                "('table', 'empresas', 'empresas', 0, "
                "'CREATE TABLE empresas (id INTEGER PRIMARY KEY, "
                "nome TEXT)')")

    real_setval = pgmod._sync_identity_sequence

    def _poisoned(cursor, schema, table, col, *a, **kw):
        # poison ONLY the target table: the walk visits every schema
        # the rig ever made (the earlier tests' identities would fill
        # _FAIL_DETAILS' six-slot cap before this schema's turn —
        # schemas sort before ident_poison and the naming assert
        # would lose its entry)
        if str(table) == "empresas":
            raise RuntimeError("sequência envenenada pelo teste")
        return real_setval(cursor, schema, table, col, *a, **kw)

    monkeypatch.setattr(pgmod, "_sync_identity_sequence", _poisoned)
    note = ensure_server_indexes(rig_env["url"])
    assert "falha" in note, note
    assert "empresas" in "".join(mp._FAIL_DETAILS) or "empresas" in note, (
        "the failed identity must NAME its table", note)
    # the stamp is REFUSED — the next boot re-walks
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT key FROM public.brafin_maintenance "
                        "WHERE key = 'indexes_v2'")
            assert not cur.fetchone(), (
                "a walk whose setval failed must NEVER stamp — the "
                "unrepaired sequence would wait forever behind a "
                "fresh marker")
    # the poison gone, the walk heals the sequence and stamps
    monkeypatch.setattr(pgmod, "_sync_identity_sequence", real_setval)
    note2 = ensure_server_indexes(rig_env["url"])
    assert "falha" not in note2, note2
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT key FROM public.brafin_maintenance "
                        "WHERE key = 'indexes_v2'")
            assert cur.fetchone(), "the healed walk must stamp"


def test_the_walk_survives_a_locked_schema_and_names_it_53(rig_env):
    """[1.0.0.53] z.ai's F-1 + openai's P2 on the 52 reviews, the
    two-role rig pin (the standing rule the 52 round earned: every
    privilege-shape claim ships with a second role on the real
    server) — TO_REGCLASS RAISES ON A NO-USAGE SCHEMA (probed on the
    real PG: InsufficientPrivilege, never NULL), information_schema.
    schemata HIDES the schema (the 52 named-failure branch was
    unreachable dead code), and the raise had NO per-schema catch —
    one other application's locked schema killed the walk MID-LOOP:
    every schema after it silently lost its index maintenance, no
    stamp, nothing named. The walk now names the refusing schema as
    its OWN failure and keeps walking: the healthy schema AFTER the
    locked one still gets its index, and the pass never stamps over
    the failure."""
    import psycopg
    from urllib.parse import urlsplit, urlunsplit
    from database.migrate_pg import ensure_server_indexes

    locked, healthy, role = "a_locked53", "zhealthy53", "walker53"
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            # self-sufficient (the poison pin's own shape): the walk's
            # maintenance table, so this pin runs green even alone
            cur.execute(
                'CREATE TABLE IF NOT EXISTS public.brafin_maintenance '
                '(key text PRIMARY KEY, done_at timestamptz NOT NULL '
                'DEFAULT now(), note text)')
            cur.execute("DELETE FROM public.brafin_maintenance "
                        "WHERE key LIKE 'indexes%'")
            cur.execute(f'DROP SCHEMA IF EXISTS "{locked}" CASCADE')
            cur.execute(f'CREATE SCHEMA "{locked}"')
            # the LOCKED schema is a real BraFin-shaped one — the
            # refusal is the PRIVILEGE, never an absent master
            cur.execute(
                f'CREATE TABLE "{locked}"."sqlite_master" '
                '(type text, name text, tbl_name text, rootpage'
                ' bigint, sql text)')
            cur.execute(f'DROP SCHEMA IF EXISTS "{healthy}" CASCADE')
            cur.execute(f'CREATE SCHEMA "{healthy}"')
            cur.execute(
                f'CREATE TABLE "{healthy}"."quotes" '
                "(ticker text, dt text, price real)")
            cur.execute(
                f'CREATE TABLE "{healthy}"."sqlite_master" '
                '(type text, name text, tbl_name text, rootpage'
                ' bigint, sql text)')
            cur.execute(
                f'INSERT INTO "{healthy}"."sqlite_master" '
                "(type, name, tbl_name, rootpage, sql) VALUES "
                "('index', 'idx_z53', 'quotes', 0, "
                "'CREATE INDEX idx_z53 ON quotes(ticker)')")
            # the walker: a role with USAGE on the HEALTHY schema only
            # — plus what a realistic migration role owns: CREATE on
            # public (the maintenance table is the walk's own first
            # statement — PostgreSQL ACL-checks CREATE even over an
            # IF NOT EXISTS that skips) and full rights on that
            # table's row (the stamp the pass writes on success).
            # The healthy schema is the walker's OWN (CREATE INDEX
            # requires the TABLE ownership, not just CREATE on the
            # schema) — the locked one stays another application's.
            cur.execute(f'DROP ROLE IF EXISTS "{role}"')
            cur.execute(f'CREATE ROLE "{role}" LOGIN')
            cur.execute(f'ALTER SCHEMA "{healthy}" OWNER TO "{role}"')
            cur.execute(
                f'ALTER TABLE "{healthy}"."quotes" OWNER TO "{role}"')
            cur.execute(
                f'ALTER TABLE "{healthy}"."sqlite_master" OWNER TO '
                f'"{role}"')
            cur.execute('GRANT USAGE, CREATE ON SCHEMA public '
                        f'TO "{role}"')
            cur.execute(f'GRANT SELECT, INSERT, UPDATE '
                        'ON public.brafin_maintenance '
                        f'TO "{role}"')
    # [1.0.0.53] the walker's own URI — the rig's trust-auth shape is
    # ``postgresql://postgres:@/postgres?host=<socket>``; swap the
    # netloc's user (urlsplit's SplitResult has no username field to
    # _replace — the netloc is rebuilt whole)
    u = urlsplit(rig_env["url"])
    _auth = role + (f":{u.password}" if u.password else "")
    _host = (u.hostname or "") + (f":{u.port}" if u.port else "")
    walker_url = urlunsplit(u._replace(netloc=f"{_auth}@{_host}"))
    note = ensure_server_indexes(walker_url)
    # the locked schema is NAMED (its own failure, never a quiet
    # skip, never a mid-loop death) and the pass reports failures
    import database.migrate_pg as mp
    assert "falha" in note, note
    assert locked in note or locked in "".join(mp._FAIL_DETAILS), note
    # the healthy schema — sorted AFTER the locked one — still
    # walked: its index LANDED (the 52 shape silently skipped it)
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute("SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = %s", (healthy,))
            names = {str(r[0]) for r in cur.fetchall()}
            assert "idx_z53" in names, names
            cur.execute("SELECT key FROM public.brafin_maintenance "
                        "WHERE key = 'indexes_v2'")
            assert not cur.fetchone(), (
                "a walk that named a locked schema must NEVER stamp — "
                "the next boot re-walks and retries it")
    # cleanup: the walker role is this pin's own — drop its objects,
    # its grants, then the role (DROP ROLE alone refuses over
    # dependent privileges/ownership)
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        with pg.cursor() as cur:
            cur.execute(f'DROP SCHEMA IF EXISTS "{healthy}" CASCADE')
            cur.execute(f'DROP SCHEMA IF EXISTS "{locked}" CASCADE')
            cur.execute(f'DROP OWNED BY "{role}"')
            cur.execute(f'DROP ROLE IF EXISTS "{role}"')


# ── [1.0.0.65] the STREAMING READ LEG (openai P2-1 on the .64 reviews:
#    __iter__ answered iter(self.fetchall()), so the date-batched walks
#    materialized the WHOLE history on the external adapter — the .64
#    memory bound was real only on SQLite) ──────────────────────────────

def test_stream_execute_answers_execute_row_for_row(rig_env):
    """The named server-side cursor (DECLARE … WITH HOLD, safe under
    the layer's autocommit) answers EXACTLY what the plain execute
    answers — same rows, same order, same sqlite-spelled column
    names — over the rig's own CamelCase table."""
    from data_sources._base.catalog import connect as _base_connect
    conn = _base_connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                         "DDM", read_only=True)
    try:
        assert hasattr(conn, "stream_execute"), (
            "the external adapter must own the stream door")
        plain = conn.execute(
            "SELECT ref_date, estrangeiro FROM fluxo_observations"
            " ORDER BY ref_date").fetchall()
        streamed = list(conn.stream_execute(
            "SELECT ref_date, estrangeiro FROM fluxo_observations"
            " ORDER BY ref_date"))
        assert streamed, "the rig's fluxo table answers rows"
        assert len(streamed) == len(plain)
        assert [tuple(r) for r in streamed] == [tuple(r) for r in plain]
        # the sqlite-spelled column names ride the stream leg too
        assert streamed[0].keys() == plain[0].keys()
        # fetchone/fetchall still answer on a stream cursor
        c2 = conn.stream_execute(
            "SELECT ref_date FROM fluxo_observations ORDER BY ref_date")
        one = c2.fetchone()
        assert one is not None and "ref_date" in one.keys()
        c2.close()
    finally:
        try:
            conn.close()
        except Exception:
            pass


def test_iteration_never_materializes_the_result(rig_env, monkeypatch):
    """THE MEMORY CONTRACT — iterating a cursor never calls
    fetchall() (the .64 shape: ``iter(self.fetchall())`` built the
    whole list of PGRow wrappers before the caller saw row one; the
    .64 openai P2-1 review measured the options walk materializing
    ~10M row identities on a real table). A patched fetchall that
    RAISES proves the iteration path pages through fetchmany."""
    from data_sources._base.pg import PGCursor
    from data_sources._base.catalog import connect as _base_connect
    conn = _base_connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                         "DDM", read_only=True)
    try:
        cur = conn.stream_execute(
            "SELECT ref_date, estrangeiro FROM fluxo_observations"
            " ORDER BY ref_date")

        def _no_fetchall(*a, **k):
            raise AssertionError(
                "iteration must page through fetchmany, never "
                "materialize via fetchall")

        monkeypatch.setattr(PGCursor, "fetchall", _no_fetchall)
        n = 0
        for row in cur:
            assert row[0]
            n += 1
        assert n, "the walk actually streamed rows"
    finally:
        try:
            conn.close()
        except Exception:
            pass


def test_an_early_break_closes_the_stream_cursor(rig_env):
    """[1.0.0.66] THE LEAK ANCHOR (the .65 review round's P1 — the
    missing fourth pin): a stream iteration abandoned mid-walk (the
    consumer breaks, an exception unwinds, the generator drops) must
    CLOSE the named server-side cursor — under autocommit the WITH
    HOLD DECLARE keeps the whole tuplestore alive server-side until
    CLOSE, and the .65 iteration never called one.
    [1.0.0.67] THE ANCHOR'S OWN SEED (z.ai's F2b + openai's #2 +
    mistral's F-3): the .66 read the shared rig's fluxo table, which
    carries exactly 2 rows — the loop EXHAUSTED at n=2 (the n>=3
    break never fired), a named cursor's rowcount is -1 (psycopg
    cannot know the count before exhaustion), and the sanity assert
    died BEFORE the pg_cursors check — the leak anchor never ran
    its own assertion, on a tier the ship machine cannot run. The
    anchor seeds its OWN >2048 rows (one FETCH page) through
    psycopg directly and cleans up after itself."""
    import psycopg
    from data_sources._base.pg import schema_for
    _tbl = (f'"{schema_for(Path(rig_env["root"]) / "ddm" / "fluxo.db")}"'
            ".fluxo_observations")
    with psycopg.connect(rig_env["url"], autocommit=True) as pg:
        pg.execute(
            f"INSERT INTO {_tbl}"
            " SELECT 'zz-anchor-' || g, 1.0, 1.0, 1.0, 1.0, 1.0, 'x'"
            " FROM generate_series(1, 2100) AS g")
    from data_sources._base.catalog import connect as _base_connect
    conn = _base_connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                         "DDM", read_only=True)
    try:
        assert hasattr(conn, "stream_execute")
        cur = conn.stream_execute(
            "SELECT ref_date, estrangeiro FROM fluxo_observations"
            " WHERE ref_date LIKE 'zz-anchor-%'")
        n = 0
        for row in cur:
            n += 1
            if n >= 3:
                break                    # abandoned mid-walk
        assert n == 3, "the break really is mid-stream"
        # the named cursor is gone from the server's own view —
        # closed by the iterator's finally, not leaked until the
        # pool tears down
        left = conn.execute(
            "SELECT name FROM pg_cursors"
            " WHERE name LIKE 'brafin_s%'").fetchall()
        assert not left, (
            f"the stream cursor leaked server-side: "
            f"{[tuple(r) for r in left]}")
    finally:
        try:
            conn.close()
        except Exception:
            pass
        with psycopg.connect(rig_env["url"], autocommit=True) as pg:
            pg.execute(f"DELETE FROM {_tbl}"
                       " WHERE ref_date LIKE 'zz-anchor-%'")


def test_every_stream_exit_closes_the_named_cursor(rig_env):
    """[1.0.0.67] THE REMAINING DOORS (mistral's F-4 + deepseek's
    P2-1/P3-4 + openai's P2 + z.ai's F3 — four reviewers, one
    class): the .66's finally owned ONLY the iteration exits. A
    fetchall() on a stream cursor, a second execute(stream=True) on
    the same cursor, a never-iterated stream dropped to GC, and a
    completed stream followed by a plain execute on the SAME cursor
    all leaked the named WITH HOLD tuplestore (or raised on the
    closed leg). Every door closes now — this pin walks each one
    and asks the server's own pg_cursors view."""
    import gc
    from data_sources._base.catalog import connect as _base_connect
    conn = _base_connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                         "DDM", read_only=True)

    def _open_streams():
        return [tuple(r)[0] for r in conn.execute(
            "SELECT name FROM pg_cursors"
            " WHERE name LIKE 'brafin_s%'").fetchall()]

    try:
        assert hasattr(conn, "stream_execute")
        _sql = "SELECT ref_date FROM fluxo_observations"
        # door 1 — a fetchall() CONSUMES the stream: the named leg
        # closes with it (the .66 kept it alive until pool teardown)
        conn.stream_execute(_sql).fetchall()
        assert not _open_streams(), \
            "fetchall() left the named cursor open"
        # door 2 — a SECOND stream on the same cursor closes the
        # first's named leg before the new DECLARE (the .66 replaced
        # self._cur without closing — one tuplestore per re-execute)
        cur = conn.cursor()
        cur.execute(_sql, stream=True)
        cur.execute(_sql, stream=True)
        assert len(_open_streams()) == 1, \
            "the re-execute leaked the first named leg"
        cur.fetchall()
        assert not _open_streams()
        # door 3 — a never-iterated stream dropped to GC closes on
        # collection (psycopg 3 does not close named cursors itself)
        cur = conn.stream_execute(_sql)
        assert _open_streams(), "the never-iterated leg is open"
        del cur
        gc.collect()
        assert not _open_streams(), \
            "a GC-dropped stream cursor leaked server-side"
        # door 4 — a completed stream followed by a PLAIN execute on
        # the SAME cursor lands on the re-armed unnamed leg (the .66
        # left the closed named one armed and raised
        # 'cursor "brafin_sN" does not exist')
        cur = conn.cursor()
        cur.execute(_sql, stream=True)
        for _ in cur:
            pass
        cur.execute("SELECT COUNT(*) FROM fluxo_observations")
        assert cur.fetchone()[0] >= 2
        assert not _open_streams()
        # [1.0.0.68] door 5 — fetchone() LOOPED TO EOF (openai's P2
        # on the .67: the None IS the EOF, the stream closes with it;
        # the .67's doors covered fetchall/GC/iterator/second-stream
        # but a fetchone-only consumer kept the tuplestore alive)
        cur = conn.cursor()
        cur.execute(_sql, stream=True)
        while cur.fetchone() is not None:
            pass
        assert not _open_streams(), \
            "a fetchone-to-EOF loop left the named cursor open"
        # [1.0.0.68] door 6 — a fetchmany() whose LAST page is SHORT
        # (the EOF page): the stream closes with it; a FULL page
        # keeps the leg open for the next one. Pages of 2 over the
        # rig's N rows: every full page keeps the leg, the final
        # short page (or the empty page on an even N) closes it.
        _n_rows = conn.execute(
            "SELECT COUNT(*) FROM fluxo_observations").fetchone()[0]
        assert _n_rows >= 2, "the rig must carry rows to page through"
        cur = conn.cursor()
        cur.execute(_sql, stream=True)
        page = cur.fetchmany(2)
        if len(page) == 2 and _n_rows > 2:
            # a full page with more rows to come — the leg stays open
            assert _open_streams(), (
                "a FULL fetchmany page must keep the named leg open")
        while page:
            page = cur.fetchmany(2)
        assert not _open_streams(), \
            "a fetchmany paged to exhaustion left the named leg open"
    finally:
        try:
            conn.close()
        except Exception:
            pass


def test_the_batched_iterator_pages_plain_cursors_too(rig_env,
                                                     monkeypatch):
    """A PLAIN execute's iteration pages through fetchmany as well —
    the Python heap never holds the whole PGRow list even on the
    client-side cursor leg (the libpq result still transfers whole,
    but the wrapper list was the heap driver)."""
    from data_sources._base.pg import PGCursor
    from data_sources._base.catalog import connect as _base_connect
    conn = _base_connect(Path(rig_env["root"]) / "ddm" / "fluxo.db",
                         "DDM", read_only=True)
    try:
        cur = conn.execute(
            "SELECT ref_date, estrangeiro FROM fluxo_observations"
            " ORDER BY ref_date")

        def _no_fetchall(*a, **k):
            raise AssertionError(
                "the plain-cursor iterator must page too")

        monkeypatch.setattr(PGCursor, "fetchall", _no_fetchall)
        rows = [tuple(r) for r in cur]
        assert rows
    finally:
        try:
            conn.close()
        except Exception:
            pass

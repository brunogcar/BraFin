"""tests/data_sources/cvm/test_bridge_resolve.py — [1.0.0.33] THE
PUBLIC LOCAL RESOLVER's OWN CONTRACT.

openai's Q7/P3-10 on the 1.0.0.32 reviews: the read-side resolver
legs swallow OperationalError into (None, None), so a locked or
malformed db read as "unknown company" — and resolve_company's
auto-sync leg then fired the NETWORK over the same unreadable files.
``resolve_ticker()`` answers the three-way verdict (found ·
not_found · unavailable) and ``resolve_company()`` consults it before
self-healing. Pinned here at the resolver's own seam, local-only by
premise (no network is ever touched — the auto-sync spy proves it).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


def _mk_bridge(tmp_path: Path, rows: list[tuple]) -> Path:
    p = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE ticker_map ("
                 "ticker TEXT PRIMARY KEY, cnpj TEXT, cd_cvm TEXT)")
    conn.executemany("INSERT INTO ticker_map VALUES (?,?,?)", rows)
    conn.commit()
    conn.close()
    return p


def _mk_fca(tmp_path: Path, ticker: str, cnpj: str, cd_cvm: str) -> Path:
    p = tmp_path / "fca.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE fca_valor_mobiliario ("
                 "Codigo_Negociacao TEXT, CNPJ_Companhia TEXT, "
                 "Data_Referencia TEXT, Segmento TEXT)")
    conn.execute("CREATE TABLE fca_geral ("
                 "CNPJ_Companhia TEXT, Codigo_CVM TEXT, "
                 "Data_Referencia TEXT)")
    conn.execute(
        "INSERT INTO fca_valor_mobiliario VALUES (?,?,?,NULL)",
        (ticker, cnpj, "2026-06-30"))
    conn.execute(
        "INSERT INTO fca_geral VALUES (?,?,?)",
        (cnpj, cd_cvm, "2026-06-30"))
    conn.commit()
    conn.close()
    return p


def _mk_dfp(tmp_path: Path) -> sqlite3.Connection:
    """A minimal empresas-carrying dfp-style db for resolve_company."""
    p = tmp_path / "dfp.db"
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE empresas ("
                 "id INTEGER, nome TEXT, cnpj TEXT, cd_cvm TEXT, ano INT)")
    conn.commit()
    return conn


def _no_fca(monkeypatch):
    monkeypatch.setattr("data_sources.cvm._db.fca_db_path",
                        lambda: Path("/nonexistent/fca.db"))


# ── the verdicts ─────────────────────────────────────────────────────────────

def test_the_readability_probe_reads_the_schema_not_a_constant(
        tmp_path):
    """[1.0.0.34] THE PROBE'S OWN CONTRACT (the CI red both reviews
    RAN down): the 1.0.0.33 probe ran ``SELECT 1`` — a constant
    expression SQLite answers without reading the file. On the
    sandbox's SQLite the prepare happened to validate the header (the
    round LOOKED green); on the user's Windows build and both CI
    runners the garbage file PASSED and the verdict said
    not_found. The probe must route through the schema — pinned here
    so no SQLite build can pass a garbage file again."""
    from data_sources.cvm._bridge import _db_readable
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"this is not a sqlite file at all")
    assert _db_readable(bad) is False, (
        "a garbage file must never pass the readability probe")
    good = _mk_bridge(tmp_path, [])          # a valid ticker_map schema
    assert _db_readable(good) is True
    empty = tmp_path / "empty.db"
    conn = sqlite3.connect(str(empty))
    conn.execute("CREATE TABLE t (x)")   # valid schema, one table
    conn.commit()
    conn.close()
    assert _db_readable(empty) is True, (
        "a valid SQLite file is readable even with an unrelated schema")


def test_resolve_ticker_answers_found_via_bridge(tmp_path, monkeypatch):
    _no_fca(monkeypatch)
    p = _mk_bridge(tmp_path, [("PETR4", "33000123000156", "9512")])
    monkeypatch.setattr("data_sources.cvm._bridge.bridge_db_path",
                        lambda: p)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("petr4")
    assert out["status"] == "found"
    assert out["source"] == "bridge"
    assert out["cnpj"] == "33000123000156"
    assert out["cd_cvm"] == "9512"


def test_resolve_ticker_answers_found_via_fca(tmp_path, monkeypatch):
    p = _mk_fca(tmp_path, "VALE3", "33041106000104", "19388")
    monkeypatch.setattr("data_sources.cvm._db.fca_db_path",
                        lambda: p)
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("VALE3")
    assert out["status"] == "found"
    assert out["source"] == "fca"
    assert out["cnpj"] == "33041106000104"
    assert out["cd_cvm"] == "19388"


def test_resolve_ticker_answers_not_found_when_nothing_is_synced(
        tmp_path, monkeypatch):
    """A never-synced local layer is the honest MISS (sync is the
    actionable next step — exactly what resolve_company's
    self-healing leg exists for), never "unavailable"."""
    _no_fca(monkeypatch)
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("ITUB4")
    assert out["status"] == "not_found"
    assert out["cnpj"] is None and out["source"] is None


def test_resolve_ticker_answers_unavailable_for_an_unreadable_db(
        tmp_path, monkeypatch):
    """[1.0.0.33] openai's P3-10 — the verdict the swallowing legs
    could not express: a db that EXISTS but cannot open read-only
    (locked, malformed) is NOT a miss. The resolver must never hand
    the caller "unknown company" for a name the local layer simply
    could not consult."""
    _no_fca(monkeypatch)
    bad = tmp_path / "bridge.db"
    bad.write_bytes(b"this is not a sqlite file at all")
    monkeypatch.setattr("data_sources.cvm._bridge.bridge_db_path",
                        lambda: bad)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "unavailable"
    assert out["cnpj"] is None


def test_a_valid_sqlite_file_without_the_legs_table_answers_unavailable(
        tmp_path, monkeypatch):
    """[1.0.0.35] THE SCHEMA VERDICT (openai's P2-1 + deepseek's P2-2,
    openai RAN the repro; claude 2 re-ran it at HEAD): a VALID SQLite
    file whose ``ticker_map`` never built (a foreign db dropped in
    the path, a sync interrupted before the CREATE) passed the
    1.0.0.34 probe — the leg raised ``no such table``, the swallowing
    except turned it into a MISS, and the verdict said not_found, so
    resolve_company's auto-sync fired over a layer that can never
    answer. The verdict loop's probe now asks for THE TABLE THE LEG
    NEEDS: a readable file without it is ``unavailable`` (schema),
    never a miss."""
    _no_fca(monkeypatch)
    wrong = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(wrong))
    conn.execute("CREATE TABLE some_other_table (x)")   # valid SQLite,
    conn.commit()                                        # wrong schema
    conn.close()
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: wrong)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "unavailable", (
        "a valid SQLite file without ticker_map is a schema failure, "
        "not a lookup miss")
    assert out["reason"] == "schema"


def test_resolve_company_skips_the_network_over_a_wrong_schema_db(
        tmp_path, monkeypatch):
    """[1.0.0.35] The auto-sync must not fire over a schema-broken
    bridge either — the network leg would re-walk and try to write
    through the same file whose table never built (the same rule the
    1.0.0.33 locked/garbage verdict owns, extended to the class
    openai RAN this round)."""
    _no_fca(monkeypatch)
    wrong = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(wrong))
    conn.execute("CREATE TABLE irrelevant (x)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: wrong)
    import data_sources.cvm._bridge as bridge_mod
    sync_calls: list[str] = []
    monkeypatch.setattr(bridge_mod, "_auto_sync_bridge",
                        lambda tk: sync_calls.append(tk) or False)
    monkeypatch.setattr(bridge_mod, "_resolve_via_cad",
                        lambda q: (None, None))
    conn = _mk_dfp(tmp_path)
    try:
        ids, name = bridge_mod.resolve_company(conn, "PETR4",
                                               auto_sync=True)
        assert ids == [] and name == ""
        assert sync_calls == [], (
            "the auto-sync must not fire over a schema-broken db")
    finally:
        conn.close()


def test_a_hash_in_the_data_path_never_cuts_the_uri(
        tmp_path, monkeypatch):
    """[1.0.0.35] claude 1's P2 (RAN by the reviewer, reproduced in
    the round's own sandbox before the fix): ``f"file:{path}?mode=ro"``
    treats ``#`` as a URI fragment start — the path was CUT at the
    hash, ``mode=ro`` was dropped, and SQLite CREATED an empty db at
    the truncated path while the read answered ``no such table`` over
    a database that was never the target. ``#`` is legal in Windows
    and POSIX folder names. The whole tree routes through
    ``ro_uri()`` now; pinned here at the resolver's own seam (the
    row IS found, and NO stray file appears)."""
    _no_fca(monkeypatch)
    hashed = tmp_path / "a#b"                 # the folder name that
    hashed.mkdir()                            # cut the URI open
    p = hashed / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE ticker_map ("
                 "ticker TEXT PRIMARY KEY, cnpj TEXT, cd_cvm TEXT)")
    conn.execute("INSERT INTO ticker_map VALUES "
                 "('PETR4', '33000123000156', '9512')")
    conn.commit()
    conn.close()
    monkeypatch.setattr("data_sources.cvm._bridge.bridge_db_path",
                        lambda: p)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "found", (
        "a # in the data path must not cut the read-only URI")
    assert out["cnpj"] == "33000123000156"
    # and no stray db was created at the truncated path
    strays = [f for f in tmp_path.iterdir()
              if f.is_file() and f.name != "bridge.db"]
    assert strays == [], (
        f"SQLite must never create an empty db at the truncated "
        f"path (found: {strays})")


def test_a_non_ticker_shape_answers_not_found(tmp_path, monkeypatch):
    _no_fca(monkeypatch)
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    from data_sources.cvm._bridge import resolve_ticker
    assert resolve_ticker("Petrobras").get("status") == "not_found"


# ── resolve_company consults the verdict before self-healing ────────────────

def test_resolve_company_skips_the_network_when_the_local_db_is_unreadable(
        tmp_path, monkeypatch):
    """[1.0.0.33] The auto-sync leg fires on "not_found" (the
    self-healing contract) and NEVER on "unavailable": the network
    would re-walk the ticker and try to write through the same
    locked/malformed files it just failed to read."""
    _no_fca(monkeypatch)
    bad = tmp_path / "bridge.db"
    bad.write_bytes(b"not a sqlite db")
    monkeypatch.setattr("data_sources.cvm._bridge.bridge_db_path",
                        lambda: bad)
    sync_calls: list[str] = []

    import data_sources.cvm._bridge as bridge_mod
    monkeypatch.setattr(bridge_mod, "_auto_sync_bridge",
                        lambda tk: sync_calls.append(tk) or False)
    monkeypatch.setattr(bridge_mod, "_resolve_via_cad",
                        lambda q: (None, None))
    conn = _mk_dfp(tmp_path)
    try:
        ids, name = bridge_mod.resolve_company(conn, "PETR4",
                                               auto_sync=True)
        assert ids == [] and name == ""
        assert sync_calls == [], (
            "the auto-sync must not fire over an unreadable local db")
    finally:
        conn.close()


def test_resolve_company_still_self_heals_on_an_honest_miss(
        tmp_path, monkeypatch):
    """The "not_found" verdict keeps the [v1.2] self-healing contract:
    a bridge that never carried the ticker triggers the auto-sync
    (here stubbed — it "lands" the row, as the real sync would) and
    the retried resolution answers through it."""
    _no_fca(monkeypatch)
    p = _mk_bridge(tmp_path, [])          # the honest empty bridge
    monkeypatch.setattr("data_sources.cvm._bridge.bridge_db_path",
                        lambda: p)

    import data_sources.cvm._bridge as bridge_mod
    monkeypatch.setattr(bridge_mod, "_resolve_via_cad",
                        lambda q: (None, None))
    sync_calls: list[str] = []

    def _fake_sync(tk):
        sync_calls.append(tk)
        # the real sync lands the row the retry reads
        c = sqlite3.connect(str(p))
        c.execute("INSERT INTO ticker_map VALUES (?,?,?)",
                  (tk, "00018000141004", "10235"))
        c.commit()
        c.close()
        return True

    monkeypatch.setattr(bridge_mod, "_auto_sync_bridge", _fake_sync)
    conn = _mk_dfp(tmp_path)
    conn.execute("INSERT INTO empresas VALUES "
                 "(1, 'Banco do Brasil', '00018000141004', '10235', 2026)")
    conn.commit()
    try:
        ids, name = bridge_mod.resolve_company(conn, "BBAS3",
                                               auto_sync=True)
        assert sync_calls == ["BBAS3"]
        assert ids == [1] and name == "Banco do Brasil"
    finally:
        conn.close()


def test_a_name_query_never_touches_the_ticker_legs(
        tmp_path, monkeypatch):
    """[1.0.0.34] deepseek's P2-6, adjudicated + pinned: the auto-sync
    block reads ``res`` — assigned inside ``if looks_like_ticker()``.
    The block is INDENTED inside the same branch (verified), so a
    name query never reaches it — but the reviews asked for the pin
    so a future re-indentation cannot reintroduce the UnboundLocalError
    class silently."""
    _no_fca(monkeypatch)
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    import data_sources.cvm._bridge as bridge_mod
    sync_calls: list[str] = []
    monkeypatch.setattr(bridge_mod, "_auto_sync_bridge",
                        lambda tk: sync_calls.append(tk) or False)
    conn = _mk_dfp(tmp_path)
    conn.execute("INSERT INTO empresas VALUES "
                 "(1, 'Petrobras PN', '33000123000156', '9512', 2026)")
    conn.commit()
    try:
        # a NAME query with auto_sync=True: no ticker legs, no
        # UnboundLocalError, no network — the name search answers
        ids, name = bridge_mod.resolve_company(conn, "Petrobras PN",
                                               auto_sync=True)
        assert sync_calls == []
        assert ids == [1] and name == "Petrobras PN"
    finally:
        conn.close()

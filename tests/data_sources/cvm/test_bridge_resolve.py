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


# ── [1.0.0.36] the per-leg schema probe — openai's P2-2 + claude 1's
# P3 + deepseek's P3-1, all on the 1.0.0.35 reviews ──────────────────────────

def test_wrong_columns_in_ticker_map_answer_schema(tmp_path, monkeypatch):
    """[1.0.0.36] OPENAI'S P2-2 REPRO (RAN at 1.0.0.35): a bridge db
    whose ``ticker_map`` exists but carries the WRONG columns passed
    the 1.0.0.35 table-NAME probe, the lookup failed with ``no such
    column`` inside the swallowing except, and the verdict said
    not_found — the auto-sync then fired over a layer that can never
    answer. The probe validates the columns the leg's SQL names."""
    _no_fca(monkeypatch)
    wrong = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(wrong))
    conn.execute("CREATE TABLE ticker_map (wrong_column TEXT)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: wrong)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "unavailable", (
        "a ticker_map without the leg's columns is a schema failure, "
        "not a lookup miss")
    assert out["reason"] == "schema"


def test_a_missing_fca_geral_table_answers_schema(
        tmp_path, monkeypatch):
    """[1.0.0.36] OPENAI'S P2-2, THE FCA HALF: the fca lookup reads
    ``fca_valor_mobiliario`` for the ticker and THEN ``fca_geral``
    for the CD_CVM — but the 1.0.0.35 probe validated only the first
    table, so an fca db carrying the first but not the second passed
    the probe and failed the lookup inside the swallowing except."""
    monkeypatch.setattr(
        "data_sources.cvm._db.fca_db_path",
        lambda: tmp_path / "fca.db")
    p = tmp_path / "fca.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE fca_valor_mobiliario ("
                 "Codigo_Negociacao TEXT, CNPJ_Companhia TEXT, "
                 "Data_Referencia TEXT)")
    conn.execute("INSERT INTO fca_valor_mobiliario VALUES "
                 "('PETR4', '33000123000156', '2026-06-30')")
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "unavailable", (
        "an fca db without fca_geral is a schema failure — the "
        "lookup's second query can never run")
    assert out["reason"] == "schema"


def test_a_corrupt_db_answers_corrupt_not_locked(
        tmp_path, monkeypatch):
    """[1.0.0.36] CLAUDE 1'S P3 (RAN at 1.0.0.35): a corrupt file
    answered ``locked`` — the 1.0.0.35 reason needed a second probe
    and read "locked" whenever BOTH probes failed. The honest reason
    comes from the exception's own text now: a file that is not a
    database says so."""
    _no_fca(monkeypatch)
    bad = tmp_path / "bridge.db"
    bad.write_bytes(b"this is not a sqlite file at all")
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: bad)
    from data_sources.cvm._bridge import resolve_ticker
    out = resolve_ticker("PETR4")
    assert out["status"] == "unavailable"
    assert out["reason"] == "corrupt", (
        "a corrupt file must not read as locked — the reason names "
        "the actionable class")


def test_the_probe_opens_the_db_once_and_validates_the_legs(
        tmp_path):
    """[1.0.0.36] THE PROBE'S OWN CONTRACT (openai's P2-2 + deepseek's
    P3-1): one probe answers both halves — usable-for-the-lookup AND
    the honest reason. A full-valid bridge answers None (usable); a
    missing table answers "schema"; a garbage file answers "corrupt";
    and a db whose tables carry every required COLUMN with ZERO rows
    is usable (the empty-but-valid contract — 0 rows is the honest
    miss, never a schema failure)."""
    from data_sources.cvm._bridge import (_db_probe, _BRIDGE_REQUIRED,
                                          _FCA_REQUIRED)
    good = _mk_bridge(tmp_path, [])      # schema present, ZERO rows
    assert _db_probe(good, _BRIDGE_REQUIRED) is None, (
        "an empty-but-valid bridge is usable — 0 rows is the honest "
        "miss, not a schema failure")
    fca = _mk_fca(tmp_path, "VALE3", "33041106000104", "19388")
    assert _db_probe(fca, _FCA_REQUIRED) is None
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"garbage, not sqlite")
    assert _db_probe(bad, _BRIDGE_REQUIRED) == "corrupt"
    partial = tmp_path / "partial.db"
    conn = sqlite3.connect(str(partial))
    conn.execute("CREATE TABLE ticker_map (ticker TEXT, cnpj TEXT)")
    conn.commit()
    conn.close()
    assert _db_probe(partial, _BRIDGE_REQUIRED) == "schema", (
        "a ticker_map missing cd_cvm is a schema failure")


def test_a_unc_data_root_builds_an_authority_free_uri(tmp_path):
    """[1.0.0.36] CLAUDE 1'S P2 (RAN the shape on 1.0.0.35):
    ``PureWindowsPath(r"\\\\nas\\share\\x.db").as_uri()`` answers
    ``file://nas/share/x.db`` — an AUTHORITY-bearing URI SQLite
    rejects with ``invalid uri authority: nas`` (the old glued-string
    form had no authority at all, so a UNC data root REGRESSED when
    the 1.0.0.35 round moved it to as_uri). The helper widens every
    authority-bearing result to the four-slash form (an EMPTY
    authority), and a UNC STRING answers it directly even on a POSIX
    host (where Path() would flatten the shape). The four-slash form
    itself opens: pinned with a real SQLite connect round-trip."""
    from data_sources._sqlite_uri import ro_uri
    # the shape, both on Windows (a real UNC path) and on POSIX (the
    # string form a mapped-drive resolve() hands back)
    unc = chr(92) * 2 + "nas" + chr(92) + "share" + chr(92) + "x.db"
    out = ro_uri(unc)
    assert out.startswith("file:////"), (
        f"an authority-bearing URI must widen to the empty-authority "
        f"four-slash form (got {out!r})")
    assert "file://nas" not in out, (
        "SQLite rejects a non-empty URI authority on contact")
    assert out.endswith("/nas/share/x.db?mode=ro")
    # drive-letter and POSIX URIs pass through untouched (three slashes)
    assert ro_uri(tmp_path / "x.db").startswith("file:///")
    # the four-slash form itself opens read-only on this host: a real
    # file addressed through the widened shape answers its own row
    # (POSIX treats //path as /path — the same empty-authority shape).
    # [1.0.0.37] THE ROUND-TRIP IS PER-PLATFORM (the user's own Windows
    # run caught 1.0.0.36 red): the POSIX leg glued
    # ``"file:////" + str(p)`` — on Windows str(p) carries BACKSLASHES
    # and a drive letter (``file:////C:\…`` is not a URI any SQLite
    # opens). The POSIX leg keeps its four-slash proof; a Windows host
    # proves the shape the ro_uri() ITSELF builds there (as_uri()'s
    # three-slash drive form round-trips — the widened form's
    # drive-letter sibling does not exist on Windows: ``//C:/…`` is a
    # UNC to host "C", not a drive path).
    import sys as _sys
    p = tmp_path / "unc_roundtrip.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE t (x)")
    conn.commit()
    conn.close()
    if _sys.platform != "win32":
        four_slash = "file:////" + str(p).lstrip("/")
        conn = sqlite3.connect(four_slash + "?mode=ro", uri=True)
        assert conn.execute("SELECT count(*) FROM t").fetchone()[0] == 0
        conn.close()
    else:
        # on a drive-letter host the WIDENED form does not exist
        # (``//C:/…`` is a UNC to host "C"); the honest round-trip is
        # the URI ro_uri() itself builds there — as_uri()'s own
        # three-slash drive form — which must open read-only
        conn = sqlite3.connect(ro_uri(p), uri=True)
        assert conn.execute("SELECT count(*) FROM t").fetchone()[0] == 0
        conn.close()


def test_the_fallback_uri_encodes_the_percent_byte_first(tmp_path):
    """[1.0.0.36] DEEPSEEK'S P3-3: the as_uri-failure fallback encoded
    ``#`` and ``?`` but not ``%`` — a literal ``%23`` in a path decoded
    back to ``#`` at the open, re-cutting the URI the helper exists to
    protect. The escape order is %25 BEFORE %23/%3f (an encoded %
    must never re-decode)."""
    from data_sources._sqlite_uri import _fallback_uri
    from pathlib import Path
    out = _fallback_uri(Path("/tmp/a%23b/x.db"))
    assert "%2523" in out, (
        "a literal %23 must read as %25 23 — the % encoded FIRST, "
        "never re-decodable to a fragment start")
    assert "#" not in out and "?" not in out or out.count("?") == 1
    # and the # / ? bytes still encode
    out2 = _fallback_uri(Path("/tmp/a#b/c?d.db"))
    assert "%23" in out2 and "%3f" in out2


# ══ [1.0.0.37] THE FRONTIER-REVIEWS' PROBE FINDINGS, PINNED ═════════════════
# (minimax P1-3/P2-1/P2-4/P2-5/P2-6 + mistral F7/P2-2 + deepseek P2-3/P3-1 +
# openai P3-7 — all executed against 1.0.0.36)

def test_a_zero_byte_db_is_a_sync_away_not_a_dead_layer(
        tmp_path, monkeypatch):
    """[1.0.0.37] MINIMAX'S P1-3 (RAN the repro): a 0-byte db file —
    the ordinary state of an interrupted sync — probed as "schema" on
    1.0.0.36, resolve_ticker answered "unavailable", and the
    auto-sync gate (status != "unavailable") then NEVER fired: the
    bridge's own self-healing was permanently off for that whole
    class, with no path out but a manual delete. A blank file is its
    own verdict now — "empty" — and it reads as the honest MISS (the
    sync can heal it)."""
    monkeypatch.setattr(
        "data_sources.cvm._db.fca_db_path",
        lambda: tmp_path / "fca.db")
    p = tmp_path / "fca.db"
    p.write_bytes(b"")            # 0 bytes: an interrupted sync
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: Path("/nonexistent/bridge.db"))
    from data_sources.cvm._bridge import _db_probe, _FCA_REQUIRED, \
        resolve_ticker
    assert _db_probe(p, _FCA_REQUIRED) == "empty", (
        "a file with no tables at all is a SYNC away — its own class, "
        "never 'schema'")
    out = resolve_ticker("PETR4")
    assert out["status"] == "not_found", (
        "an empty layer must read as the honest miss so the "
        "self-healing auto-sync can fire over it — never "
        "'unavailable' (the 1.0.0.36 gate disabled the bridge's own "
        "healing for every interrupted sync)")


def test_a_view_with_the_right_columns_is_a_schema_failure(tmp_path):
    """[1.0.0.37] MINIMAX'S P2-1 (RAN): PRAGMA table_info happily
    returns a VIEW's columns, so a ticker_map that is a view passed
    the probe as "usable" — while the tree's writers (DELETE FROM
    ticker_map …) need a real TABLE and the sync failed on every
    run inside a caller that never saw the reason. The probe checks
    sqlite_master's TYPE, not just the columns."""
    from data_sources.cvm._bridge import _db_probe, _BRIDGE_REQUIRED
    p = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE real (ticker TEXT, cnpj TEXT, "
                 "cd_cvm TEXT)")
    conn.execute("CREATE VIEW ticker_map AS SELECT ticker, cnpj, "
                 "cd_cvm FROM real")
    conn.commit()
    conn.close()
    assert _db_probe(p, _BRIDGE_REQUIRED) == "schema", (
        "a view carries the columns but the writers need a table — "
        "'usable' here would lie about every sync")


def test_uppercase_columns_still_serve_the_leg(tmp_path):
    """[1.0.0.37] MINIMAX'S P2-5 (RAN): SQLite matches column names
    case-insensitively (some FCA exports ship UPPERCASE headers) —
    the 1.0.0.36 probe compared exactly, so a serving db answered
    "schema" and the auto-sync disabled over it."""
    from data_sources.cvm._bridge import _db_probe, _BRIDGE_REQUIRED
    p = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE ticker_map (TICKER TEXT, CNPJ TEXT, "
                 "CD_CVM TEXT)")
    conn.commit()
    conn.close()
    assert _db_probe(p, _BRIDGE_REQUIRED) is None, (
        "the probe compares the way SQLite itself compares — a db "
        "the leg's SQL can serve is usable")


def test_the_probe_requires_its_legs_parameter(tmp_path):
    """[1.0.0.37] MINIMAX'S P2-6: the 1.0.0.36 default ``legs=()``
    answered None ("usable") for ANY openable file — a classifier
    that classifies nothing. ``legs`` is required now."""
    from data_sources.cvm._bridge import _db_probe
    p = tmp_path / "any.db"
    p.write_bytes(b"")
    try:
        _db_probe(p)              # the call itself is the pin
    except TypeError:
        return                    # the required-parameter shape
    raise AssertionError(
        "_db_probe without legs classified a 0-byte db as usable — a "
        "classifier must be handed the classes first")


def test_permission_denied_answers_unreadable_not_locked(
        tmp_path):
    """[1.0.0.37] DEEPSEEK'S P2-3 + MINIMAX'S P2-4: a file the
    process may not read answered "locked" on 1.0.0.36 — wait,
    sync, or fix-permissions are three different repairs, and the
    reason token must name the right one."""
    import sys
    if sys.platform == "win32":
        import pytest
        pytest.skip("POSIX permission bits do not map to Windows ACLs")
    from data_sources.cvm._bridge import _db_probe, _BRIDGE_REQUIRED
    p = tmp_path / "bridge.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE ticker_map (ticker TEXT, cnpj TEXT, "
                 "cd_cvm TEXT)")
    conn.commit()
    conn.close()
    import os
    os.chmod(p, 0)
    try:
        assert _db_probe(p, _BRIDGE_REQUIRED) == "unreadable", (
            "a permission-denied file is its own class — never "
            "'locked' (the wait-for-the-lock advice is wrong here)")
    finally:
        os.chmod(p, 0o644)


def test_the_probe_runs_before_the_legs(tmp_path, monkeypatch):
    """[1.0.0.37] DEEPSEEK'S P2-2: the 1.0.0.36 order ran BOTH lookup
    legs before the verdict loop — a locked fca + locked bridge
    stalled the resolver for three 0.5s waits (~1.5s). The probe
    classifies first and a layer that cannot serve never sees its
    leg (the verdict the leg would have swallowed IS the answer)."""
    monkeypatch.setattr(
        "data_sources.cvm._db.fca_db_path",
        lambda: tmp_path / "fca.db")
    monkeypatch.setattr(
        "data_sources.cvm._bridge.bridge_db_path",
        lambda: tmp_path / "bridge.db")
    for f in ("fca.db", "bridge.db"):
        (tmp_path / f).write_bytes(b"garbage, not sqlite")
    from data_sources.cvm import _bridge
    calls = {"n": 0}

    def _must_not_run(ticker):
        calls["n"] += 1
        raise AssertionError(
            "the FCA leg ran over a layer the probe already "
            "classified as broken — the leg must be skipped")

    monkeypatch.setattr(_bridge, "_resolve_via_fca", _must_not_run)
    out = _bridge.resolve_ticker("PETR4")
    assert out["status"] == "unavailable"
    assert out["reason"] == "corrupt"
    assert calls["n"] == 0, "a broken layer's leg must never run"


def test_segmento_is_a_required_column_of_the_fca_leg(tmp_path):
    """[1.0.0.37] MISTRAL'S F7 + MINIMAX'S P3-8: the screener's own
    FCA leg (SELECT Segmento …) sat OUTSIDE the probe's coverage — a
    db missing that column passed and the Segmento filter silently
    disappeared inside the screener's swallowing except."""
    from data_sources.cvm._bridge import _db_probe, _FCA_REQUIRED
    p = tmp_path / "fca.db"
    conn = sqlite3.connect(str(p))
    conn.execute("CREATE TABLE fca_valor_mobiliario ("
                 "Codigo_Negociacao TEXT, CNPJ_Companhia TEXT, "
                 "Data_Referencia TEXT)")      # no Segmento
    conn.execute("CREATE TABLE fca_geral (CNPJ_Companhia TEXT, "
                 "Codigo_CVM TEXT, Data_Referencia TEXT)")
    conn.commit()
    conn.close()
    assert _db_probe(p, _FCA_REQUIRED) == "schema", (
        "the probe names every column every leg's SQL names — the "
        "segmento leg included")


def test_ro_uri_never_raises_on_an_unusable_path():
    """[1.0.0.37] MINIMAX'S P2-13 (executed on 1.0.0.36:
    ``ro_uri('/tmp/a\\x00b.db')`` raised ValueError — ``Path(path)``
    sat outside every try, and the docstring's "never raises" was
    false for exactly the exotic inputs the fallback exists for)."""
    from data_sources._sqlite_uri import ro_uri
    out = ro_uri("/tmp/a\x00b.db")
    assert out.startswith("file:"), (
        "an unusable path answers the escaped form of whatever it "
        "was handed — the caller's connect owns the failure")


# ══ [1.0.0.48] THE SIBLING PASS — z.ai's F1 (the pin the 47 round
# should have shipped: it would have caught the dead-code TypeError
# before the user did) + deepseek's P3-3 (the root-family rule) ══

def _sibling_root(tmp_path: Path, monkeypatch) -> Path:
    """A data root with the three catalogs the sibling pass reads: the
    B3 instruments catalog (the prefix family), cotahist (the papers'
    own ISINs) and dividends (the fallback ISIN source)."""
    from core.config import cfg
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)
    b3 = tmp_path / "b3"
    b3.mkdir(parents=True, exist_ok=True)

    c = sqlite3.connect(str(b3 / "instruments.db"))
    c.execute("CREATE TABLE instruments (TckrSymb TEXT, SgmtNm TEXT,"
              " CrpnNm TEXT)")
    # RAPP4's prefix family: the TRUE sibling (RAPPA4 — a B3 root
    # extension), a digit-mismatched foreigner (RAPTOR3) and the
    # asked name itself
    for tk in ("RAPP4", "RAPPA4", "RAPTOR3", "RAPTOR4", "RAPPA3"):
        c.execute("INSERT INTO instruments VALUES (?,?,?)",
                  (tk, "Segmento", "Nome " + tk))
    c.commit()
    c.close()

    k = sqlite3.connect(str(b3 / "cotahist.db"))
    k.execute("CREATE TABLE cotahist (symbol TEXT, isin TEXT,"
              " refdate TEXT)")
    k.execute("INSERT INTO cotahist VALUES "
              "('RAPPA4','BRRAPPAACNPR4','2026-06-30')")
    k.execute("INSERT INTO cotahist VALUES "
              "('RAPPA3','BRRAPPAACNOR3','2026-06-30')")
    k.execute("INSERT INTO cotahist VALUES "
              "('RAPTOR3','BRRAPTOACNOR3','2026-06-30')")
    k.execute("INSERT INTO cotahist VALUES "
              "('RAPTOR4','BRRAPTOACNPR4','2026-06-30')")
    k.commit()
    k.close()
    return tmp_path


def test_the_sibling_pass_actually_runs_and_answers_the_family(
        tmp_path, monkeypatch):
    """[1.0.0.48] z.ai's F1 — the 47 sibling pass called the b3 api
    catalog's ONE-ARG connect with the THREE-ARG base shape, every ask
    raised ``connect() got multiple values for argument
    'read_only'``, and the except swallowed it: the RAPP4 fix shipped
    as DEAD CODE. The pin seeds the family and asserts the candidates
    actually answer — the exact pin whose absence let the TypeError
    ship."""
    _sibling_root(tmp_path, monkeypatch)
    from data_sources.cvm.bridge.sync_engine import (
        _sibling_isin_candidates)
    out = _sibling_isin_candidates("RAPP4")
    assert out, (
        "a passa dos irmãos respondeu vazia sobre a família semeada — "
        "o TypeError do 47 (connect com assinatura errada) engoliria "
        "exatamente assim")
    names = [sib for sib, _isin in out]
    # the TRUE sibling (the B3 root extension, same class digit)
    # answers; RAPPA3 (same issuer, DIFFERENT class digit) stays out —
    # the issuer resolves through the same-digit lane
    assert "RAPPA4" in names, names
    # the digit-mismatched foreigner NEVER joins the family
    assert "RAPTOR3" not in names, names


def test_the_sibling_pass_is_root_anchored_not_a_raw_prefix(
        tmp_path, monkeypatch):
    """[1.0.0.48] deepseek's P3-3 — a raw ``LIKE 'RAPP%'`` matches
    RAPTOR4 (a prefix-colliding DIFFERENT issuer with the same class
    digit); the root-family rule ranks the true family first and the
    honest tail stays possible but BEHIND it (the log names the
    sibling it used)."""
    _sibling_root(tmp_path, monkeypatch)
    from data_sources.cvm.bridge.sync_engine import (
        _sibling_isin_candidates, _sib_root)
    assert _sib_root("RAPPA4") == ("RAPPA", "4")
    assert _sib_root("BOVA11") == ("BOVA", "11")
    out = _sibling_isin_candidates("RAPP4")
    names = [sib for sib, _ in out]
    # the true family answers FIRST (length order) — RAPPA4 (5+1)
    # sorts before RAPTOR4 (6+1)
    assert names[0] == "RAPPA4", names
    # and RAPTOR3 (digit mismatch) is never a candidate at all
    assert "RAPTOR3" not in names, names


def test_the_auto_sync_never_fires_under_pytest_59(monkeypatch):
    """[1.0.0.59] THE SUITE HERMETICITY GUARD (z.ai's P1-1 + claude
    1's P1 on the 57/58 reviews — the tripwire's 7-8 red CI errors
    all died at this door): under pytest the bridge self-heal NEVER
    fires — a missing-bridge read answers the honest miss instead of
    fetching from the network and writing the REAL data root (the
    meta thread → build_company_header → resolve_snapshot →
    shares_at → _auto_sync_bridge → bridge_sync → _ensure_dividends
    → a real httpx.get against the B3 portal). The empresa proventos
    self-heal owns the same convention since v1.28.6 fix 1."""
    import data_sources.cvm._bridge as bridge_mod
    called = {"sync": 0}

    def _no_sync(*a, **k):
        called["sync"] += 1
        return {"status": "ok"}

    monkeypatch.setattr("data_sources.cvm.bridge.sync_engine.sync",
                        _no_sync)
    assert bridge_mod._auto_sync_bridge("ZZZZ9") is False
    assert called["sync"] == 0, (
        "the suite is hermetic — the self-heal never reaches the "
        "sync engine under PYTEST_CURRENT_TEST")

"""tests/data_sources/test_read_pool.py — [1.0.0.41] the read pool's
own pins.

The pool exists because the user's /webui/carteira + /usuario paid
~60 read-only OPENS of dividends.db on every cold walk (two per held
ticker — the events join), and on the Windows/AV disk class each
open of a multi-megabyte SQLite file costs hundreds of ms (the
measured asymmetry: users/user pages 30s, the conta page riding the
warm cache 3s). These pins run with PYTEST_CURRENT_TEST deliberately
CLEARED so the pool exercises its app-mode behavior.
"""
from __future__ import annotations

import sqlite3

import pytest


@pytest.fixture(autouse=True)
def _app_mode(request, monkeypatch):
    """The pool's app mode. pytest re-asserts PYTEST_CURRENT_TEST
    around every phase (a delenv does not survive into the body), so
    the forced seam is the toggle itself: _pool_enabled → True. The
    real app never carries the variable — the pool serves it.
    The default-behavior test opts out via the no_pool_mode marker
    (it pins the UNPATCHED toggle)."""
    from data_sources._base import catalog
    if "no_pool_mode" in request.keywords:
        yield
        return
    monkeypatch.setattr(catalog, "_pool_enabled", lambda: True,
                        raising=True)
    catalog.close_read_pools()
    yield
    catalog.close_read_pools()


def _db(tmp_path, name="x.db") -> object:
    import sqlite3 as sq
    p = tmp_path / name
    c = sq.connect(p)
    c.execute("CREATE TABLE t (v INTEGER)")
    c.execute("INSERT INTO t VALUES (1)")
    c.commit()
    c.close()
    return p


def test_the_pool_reuses_the_same_handle(tmp_path):
    from data_sources._base import catalog
    p = _db(tmp_path)
    h1 = catalog.connect(p, "X", True)
    h1.close()                     # the no-op release
    h2 = catalog.connect(p, "X", True)
    assert h1 is h2, "a pooled handle must be served, not reopened"
    assert h2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_a_rebuilt_file_reopens_not_serves_stale(tmp_path):
    """The pool key carries (path, mtime_ns, size): a sync rewriting
    the file (the mtime bump) is a MISS — the next read sees the NEW
    generation, never the old inode's stale data. (A same-inode
    external write needs no miss at all: SQLite's own change counter
    makes the pooled handle read the fresh data — verified by this
    same walk below.)"""
    import os
    import time as _t
    from data_sources._base import catalog
    p = _db(tmp_path)
    h1 = catalog.connect(p, "X", True)
    # a same-inode external write: the pooled handle must read the
    # FRESH data (SQLite's change counter owns this — not the pool)
    c = sqlite3.connect(p)
    c.execute("INSERT INTO t VALUES (2)")
    c.commit()
    c.close()
    assert h1.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
    # a REBUILT file (a new inode — the delete+recreate a hand edit
    # can do): the mtime key must miss and force a fresh open
    m = p.stat().st_mtime_ns
    p.unlink()
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE t (v INTEGER)")
    c.execute("INSERT INTO t VALUES (9)")
    c.commit()
    c.close()
    # force a DISTICT mtime (tmpfs can stamp two writes inside one
    # clock tick — os.utime makes the rebuild deterministic)
    os.utime(p, ns=(m + 1_000_000, m + 1_000_000))
    h2 = catalog.connect(p, "X", True)
    assert h2 is not h1, "a rebuilt file must open fresh, not serve the old inode"
    assert h2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_a_missing_file_still_raises_the_honest_error(tmp_path):
    from data_sources._base import catalog
    with pytest.raises(FileNotFoundError):
        catalog.connect(tmp_path / "nope.db", "X", True)


@pytest.mark.no_pool_mode
def test_the_pool_is_off_under_pytest_by_default():
    """The suite's contract: with PYTEST_CURRENT_TEST set (every test
    in a normal run), connect answers the PLAIN connection whose
    close() is real — the open/close semantics the suite always
    exercised, the Windows unlink flows included."""
    import os
    from data_sources._base import catalog
    os.environ["PYTEST_CURRENT_TEST"] = "simulated"
    try:
        assert catalog._pool_enabled() is False
    finally:
        os.environ.pop("PYTEST_CURRENT_TEST", None)
    assert catalog._pool_enabled() is True


def test_the_eviction_is_a_real_close(tmp_path):
    """The LRU cap: past _POOL_MAX_PER_THREAD handles, the oldest is
    REALLY closed (the pool can never grow a thread's file handles
    without bound)."""
    from data_sources._base import catalog
    import sqlite3 as sq
    # fill the pool to the cap with distinct files
    paths = []
    for i in range(catalog._POOL_MAX_PER_THREAD + 2):
        p = _db(tmp_path, f"db{i}.db")
        paths.append(p)
        catalog.connect(p, "X", True)
    pool = getattr(catalog._tls, "pool", {})
    assert len(pool) <= catalog._POOL_MAX_PER_THREAD
    # the first file (the oldest) was evicted — its pool entry is gone
    assert str(paths[0]) not in {k[0] for k in pool}
    # and the newest is served
    h = catalog.connect(paths[-1], "X", True)
    assert h.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_the_write_path_is_never_pooled(tmp_path):
    from data_sources._base import catalog
    p = _db(tmp_path)
    c1 = catalog.connect(p, "X", False)
    assert not isinstance(c1, catalog._PooledConnection)
    c1.close()
    c2 = catalog.connect(p, "X", False)
    assert c2 is not c1, "write connections must open fresh every time"
    c2.close()

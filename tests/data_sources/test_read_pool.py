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
    """The rebuild contract, three legs — Windows-safe (the 41 shape
    died on the user's own machine: ``p.unlink()`` under an OPEN
    pooled handle → ``WinError 32``; a pooled handle never releases
    the file until the pool is cleared, so the delete+recreate
    half of the pin must FIRST release it via close_read_pools()):
    (a) a same-inode external write reads FRESH through the pool
    (SQLite's change counter owns that, not the pool);
    (b) the KEY-MISS contract with NO unlink at all — a stamp bump
    alone (os.utime — the exact signal a rebuild produces) must
    serve a NEW handle, never the old one;
    (c) the real rebuild (delete+recreate, after the pool released
    the old handle) reads the NEW generation."""
    import os
    from data_sources._base import catalog
    p = _db(tmp_path)
    h1 = catalog.connect(p, "X", True)
    # (a) a same-inode external write: the pooled handle must read
    # the FRESH data (SQLite's change counter owns this — not the
    # pool)
    c = sqlite3.connect(p)
    c.execute("INSERT INTO t VALUES (2)")
    c.commit()
    c.close()
    assert h1.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
    # (b) the mtime-key MISS, isolated: bump ONLY the stamp (no
    # unlink — nothing to hold) and the pool must open fresh
    m = p.stat().st_mtime_ns
    os.utime(p, ns=(m + 1_000_000, m + 1_000_000))
    h1b = catalog.connect(p, "X", True)
    assert h1b is not h1, ("a stamp bump must miss the pool key and "
                           "open a fresh handle")
    assert h1b.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2
    # (c) the real rebuild: release the old handle FIRST (Windows:
    # an open pooled handle blocks the delete — the user's own
    # WinError 32), then delete+recreate and read the new generation
    catalog.close_read_pools()
    p.unlink()
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE t (v INTEGER)")
    c.execute("INSERT INTO t VALUES (9)")
    c.commit()
    c.close()
    os.utime(p, ns=(m + 2_000_000, m + 2_000_000))
    h2 = catalog.connect(p, "X", True)
    assert h2 is not h1, ("a rebuilt file must open fresh, not "
                          "serve the old inode")
    assert h2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 1


def test_a_stale_inode_never_serves_a_preserving_restore(tmp_path):
    """[1.0.0.42] The inode half of the key (z.ai's P3, repro'd on
    41): a restore that PRESERVES mtime + size (``cp -p``, rsync
    ``-a``, a backup tool that keeps stamps) rebuilt the file at
    the same path — the (path, mtime, size) key MATCHED and the
    pool kept serving the OLD inode's handle. The key now carries
    (st_ino, st_dev) so the preserved-stamp restore MISSES. POSIX
    only: the atomic replace-under-open-handle is the Linux/macOS
    restore class; on Windows the restore tool itself fails on
    the open handle, so the pin skips there honestly."""
    import os
    import sys
    import sqlite3 as sq
    from data_sources._base import catalog
    if sys.platform == "win32":
        pytest.skip("the replace-under-open-handle flow is the POSIX "
                    "restore class — on Windows the tool fails on "
                    "the open handle, never serving stale data")
    p = _db(tmp_path)
    h1 = catalog.connect(p, "X", True)
    st1 = p.stat()
    # the replacement: same path, same SIZE, same stamps — different
    # content (the 3-row generation), written aside and atomically
    # renamed over (what rsync -a / a restoring backup does)
    alt = tmp_path / "alt.db"
    c = sq.connect(alt)
    c.execute("CREATE TABLE t (v INTEGER)")
    for _ in range(3):
        c.execute("INSERT INTO t VALUES (5)")
    c.commit()
    c.close()
    os.utime(alt, ns=(st1.st_mtime_ns, st1.st_mtime_ns))
    os.replace(alt, p)
    os.utime(p, ns=(st1.st_mtime_ns, st1.st_mtime_ns))
    assert p.stat().st_size == st1.st_size
    h2 = catalog.connect(p, "X", True)
    assert h2 is not h1, ("a same-(path, mtime, size) rebuild is a "
                          "DIFFERENT inode — the pool must miss")
    assert h2.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3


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

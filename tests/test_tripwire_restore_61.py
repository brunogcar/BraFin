"""tests/test_tripwire_restore_61.py — [1.0.0.61] THE TRIPWIRE'S OWN
RESTORE PATHS, PINNED (openai's P1 + P2 + z.ai's P2-2 on the 60
reviews).

The .60 walk restored only files that still EXISTED: a test that
deleted a watched b3 catalog left the user's DB missing while the
shadow held the original bytes — exactly the 1.0.0.40 founding
incident the wire was built for. And a failed quarantine copy still
overwrote the current bytes, killing a concurrent writer's rows
without a trace. Both paths pin green now (the b3 half lives in its
own extracted helper, `_tripwire_b3_teardown`, and the pins drive
it with EXPLICIT sandbox args — never patched globals: the autouse
wire itself reads those at the test's own teardown).
"""
from __future__ import annotations

import shutil as _shutil
from pathlib import Path

import pytest

import tests.conftest as _tc


@pytest.fixture
def wire(tmp_path):
    """A sandboxed tripwire world: two watched files with shadow
    copies + the snapshot the walk compares against."""
    files = []
    for name in ("instruments.db", "dividends.db"):
        p = tmp_path / name
        p.write_bytes(f"original-{name}".encode())
        files.append(p)
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    snaps = {}
    for p in files:
        sh = shadow / p.name
        sh.write_bytes(p.read_bytes())
        st = p.stat()
        snaps[str(p)] = (st.st_size, st.st_mtime_ns, st.st_ino,
                         st.st_dev, sh)
    return files, snaps, shadow


def test_a_deleted_file_gets_its_bytes_back(wire):
    """[1.0.0.61] openai P1 + z.ai P2-2 — the founding case: a test
    deletes a watched DB; the teardown restores it from the shadow
    (the .60 walk never did)."""
    files, snaps, shadow = wire
    files[0].unlink()
    assert not files[0].exists()
    dirty, quarantine, restored_ok, restore_fail = (
        _tc._tripwire_b3_teardown(files, snaps, shadow))
    assert dirty == ["b3/instruments.db"]
    assert files[0].exists()
    assert files[0].read_bytes() == b"original-instruments.db"
    assert restored_ok == [True]
    assert restore_fail == ""


def test_a_modified_file_still_quarantines_and_restores(wire):
    files, snaps, shadow = wire
    files[1].write_bytes(b"test-wrote-this")
    dirty, quarantine, restored_ok, restore_fail = (
        _tc._tripwire_b3_teardown(files, snaps, shadow))
    assert dirty == ["b3/dividends.db"]
    assert files[1].read_bytes() == b"original-dividends.db"
    assert restored_ok == [True]
    # the pre-restore bytes survive in the quarantine copy
    q = Path(quarantine[0])
    assert q.read_bytes() == b"test-wrote-this"
    assert restore_fail == ""


def test_a_failed_quarantine_never_overwrites_the_current_bytes(
        wire, monkeypatch):
    """[1.0.0.61] openai P2 — when the pre-restore bytes cannot be
    preserved (a Windows sharing lock, say), the restore does NOT
    proceed: the concurrent writer's rows stay on disk and the
    message owns the shadow's path for manual recovery."""
    files, snaps, shadow = wire
    files[0].write_bytes(b"a-concurrent-sync-wrote-this")

    _real = _tc._trip_shutil

    class _FailQ:
        @staticmethod
        def copy2(src, dst, *a, **kw):
            if "quarantine-" in str(dst):
                raise OSError("sharing violation")
            return _real.copy2(src, dst, *a, **kw)

    monkeypatch.setattr(_tc, "_trip_shutil", _FailQ)
    dirty, quarantine, restored_ok, restore_fail = (
        _tc._tripwire_b3_teardown(files, snaps, shadow))
    monkeypatch.setattr(_tc, "_trip_shutil", _real)
    assert dirty == ["b3/instruments.db"]
    # the current bytes SURVIVE (never overwritten without a copy)
    assert files[0].read_bytes() == b"a-concurrent-sync-wrote-this"
    assert restored_ok == [False]
    assert "quarentena" in restore_fail and "FALHOU" in restore_fail
    assert "MANTIDOS" in restore_fail


def test_a_clean_world_answers_nothing(wire):
    files, snaps, shadow = wire
    dirty, quarantine, restored_ok, restore_fail = (
        _tc._tripwire_b3_teardown(files, snaps, shadow))
    assert dirty == []
    assert quarantine == []
    assert restore_fail == ""

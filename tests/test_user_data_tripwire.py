"""tests/test_user_data_tripwire.py — [1.0.0.0.41] the deletion's own
pins.

The 1.0.0.40 round shipped a test fixture that wrote a synthetic
portfolio to the REAL data root — the release-verification suite
REPLACED THE USER'S BOOK the moment they ran `python -m pytest -q` on
their own machine. These pins hold the three halves of the fix:

  1. the ROOT CONFTEST carries the user-data tripwire (an autouse
     fixture that snapshots the real root's two user stores at import
     time and fails any test that changes them);
  2. the offending fixture isolates the root (the pattern it skipped);
  3. the STATIC AUDIT — no test file writes a user store through
     `data_file(...)` without isolating the root first (the grep the
     1.0.0.40 round failed to run).
"""
from __future__ import annotations

from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]


def test_the_root_conftest_carries_the_tripwire():
    """The autouse fixture exists, snapshots at import, restores on
    fire — the three properties the deletion taught."""
    src = (_REPO / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "_user_data_tripwire" in src
    assert "TRIPWIRE_SNAPSHOT" in src
    # restore-before-raise (a dirty tripwire that survives the run
    # would be the deletion one run later)
    assert "write_bytes(original)" in src
    # both user stores ride the wire
    assert '"webui_portfolio.json", "webui_settings.json"' in src
    # [1.0.0.42] openai's P1: the wire's own ROOT is the RAW view —
    # captured BEFORE the hermetic purge + the .env neutralization (a
    # root that came from the repo's .env must be guarded, not the
    # default tree), and z.ai's P3-2: the receipts dir rides the
    # wire too
    assert "_TRIPWIRE_RAW_ROOT" in src
    assert "_trip_raw" in src
    assert "webui_receipts" in src


def test_the_offending_fixture_isolates_the_root():
    """The 1.0.0.40 `book` fixture (test_carteira_offline_reads.py)
    wrote the synthetic book to the REAL root — the [1.0.0.41]
    version must isolate like every sibling."""
    src = (_REPO / "tests" / "webui" / "test_carteira_offline_reads.py"
           ).read_text(encoding="utf-8")
    assert 'monkeypatch.setattr(cfg, "database_root", str(tmp_path)' in src


def test_no_test_writes_a_user_store_without_isolation():
    """THE STATIC AUDIT: every WRITING `data_file(` call in tests/
    must sit in a file that also monkeypatches cfg.database_root
    (the _isolated_root pattern) — the grep the 1.0.0.40 round never
    ran.

    A bare `assert data_file(...) == path` (read-only, the config
    resolution pin in test_engines.py) is exempt — the audit hunts
    WRITES: an assignment whose result is written to disk.

    [1.0.0.42] deepseek's P3: the isolation exemption recognizes
    BOTH doors — `monkeypatch.setattr(cfg, "database_root", ...)`
    (the pattern) and `monkeypatch.setenv("WEBUI_DATA_ROOT", ...)`
    (the env knob the resolver chain reads FIRST — a file isolating
    via setenv was a false offender)."""
    offenders: list[str] = []
    for f in (_REPO / "tests").rglob("test_*.py"):
        src = f.read_text(encoding="utf-8")
        writes = [
            ln for ln in src.splitlines()
            if "data_file(" in ln and "assert" not in ln
            and not ln.strip().startswith("#")
        ]
        if writes and 'setattr(cfg, "database_root"' not in src \
                and 'setenv("WEBUI_DATA_ROOT"' not in src:
            offenders.append(str(f.relative_to(_REPO)))
    assert not offenders, (
        "test files WRITING through data_file( without a data-root "
        "isolation (cfg.database_root OR WEBUI_DATA_ROOT — the "
        f"1.0.0.40 deletion class): {offenders}")


def test_the_raw_view_read_the_root_before_the_purge():
    """[1.0.0.42] openai's P1, shape-pinned: the conftest captures the
    RAW root (the same precedence the app reads — repo .env with
    override=True beats the process env, WEBUI_DATA_ROOT beats
    DATABASE_ROOT) BEFORE the hermetic purge, so a user whose real
    root came from .env has THAT root guarded. On this suite's own
    machine the purge owns both vars (no poison) — the capture ran
    before it and answered whatever the machine really resolves."""
    import os
    # the runtime env is clean (the purge + the autouse guard own it)
    for _var in ("WEBUI_DATA_ROOT", "DATABASE_ROOT"):
        assert os.environ.get(_var, "") == ""
    # the raw-view code path exists and ran at import (conftest is
    # imported before any test can touch the environment)
    from tests import conftest as _cf
    assert hasattr(_cf, "_TRIPWIRE_RAW_ROOT")
    assert hasattr(_cf, "_TRIPWIRE_RECEIPTS")
    assert hasattr(_cf, "_tripwire_receipts_snapshot")

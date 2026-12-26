"""tests/webui/test_clock_shift_harness.py — [1.0.0.37] THE
CLOCK-SHIFT HARNESS'S OWN PINS.

The harness (tests/conftest.py — ``BRAFIN_TEST_CLOCK_SHIFT_DAYS``)
starts its travel at the ROOT CONFTEST'S IMPORT now (deepseek's
P2-1 on 1.0.0.36: pytest imports every test module before any
session fixture runs, so a session-start travel never covered
import-time clock reads). These pins hold the two properties the
1.0.0.36 reviews contested:

· IMPORT-TIME COVERAGE — a module-level ``date.today()`` evaluated
  while pytest collects sees the SHIFTED day (deepseek's P2-1). This
  module's own import-time constant is the probe.
· BY-VALUE BINDINGS — minimax's updated P1-5 asserted a module-level
  ``from datetime import datetime`` binding stays UNshifted under
  time-machine ("CPython's datetime is immutable; patching in place
  is impossible; the library must swap module attributes, and a
  by-value binding keeps the original"). EXECUTED here against
  time-machine 2.16.0, that does NOT reproduce: the C extension
  patches the class methods in place, so every binding — by-value
  included — reads the shifted clock. This pin holds that executed
  fact; if a future time-machine changes the mechanism, THIS pin
  goes red, not a reader's reasoning.

Plus the tz-marker gate (deepseek's adjudication ask): the
tz_sensitive set is non-decreasing and carries the two mix-class
tests 1.0.0.37 anchored to the Brasília clock.
"""
from __future__ import annotations

# [1.0.0.38] THE FULL TIER (the suite-bloat round: "still over
# 1700 tests and almost 5 minutes, thats outrageous") — this file
# is repo-hygiene/machine-shape, not app logic, and it is the
# heaviest per-item cost on Windows (subprocess boots, AST sweeps
# of the whole tree). The default `python -m pytest -q` skips it;
# CI runs it (`-m full`), and a pre-release run on your machine
# should too: python -m pytest -q -m full
import pytest as _pytest_full
pytestmark = _pytest_full.mark.full

import os
from datetime import date, datetime

# THE IMPORT-TIME PROBES — evaluated when pytest imports THIS
# module, before any test (including these) runs
_IMPORT_TIME_TODAY = date.today()
_IMPORT_TIME_NOW = datetime.now()

_SHIFT = (os.environ.get("BRAFIN_TEST_CLOCK_SHIFT_DAYS", "")
          or "").strip()


def test_import_time_clock_reads_are_shifted():
    """deepseek's P2-1: the travel starts at the root conftest's
    import, BEFORE pytest collects this module — the import-time
    constants above must already see the shifted calendar (the
    1.0.0.36 session-fixture travel could never cover them). The
    anchor is the conftest's own shift target: both were evaluated
    seconds apart at collection (a fully shifted process has no
    "real" clock to read — that is the point)."""
    if not _SHIFT:
        import pytest
        pytest.skip("only meaningful under "
                    "BRAFIN_TEST_CLOCK_SHIFT_DAYS (the CI +8/+400 "
                    "legs)")
    from tests.conftest import _SHIFT_TARGET
    _target = _SHIFT_TARGET.replace(tzinfo=None)  # host == BRT on the legs
    delta = (_IMPORT_TIME_NOW - _target).total_seconds()
    assert abs(delta) < 3600.0, (
        f"the import-time read saw {_IMPORT_TIME_NOW} — the travel "
        f"did not cover collection (+{_SHIFT}d leg)")


def test_by_value_datetime_bindings_see_the_shifted_clock():
    """minimax's updated P1-5, adjudicated by execution: time-machine
    2.16.0 patches the datetime class methods IN PLACE (its C
    extension) — the module-level ``from datetime import datetime``
    binding THIS module holds is the SAME class object the datetime
    module itself carries, and its .now() answers the shifted clock.
    If a future time-machine instead swaps sys.modules['datetime']'s
    attributes (the freezegun approach), the identity check below
    FAILS — the tripwire that says: add the sys.modules rebind pass
    to tests/conftest.py (every by-value binding in production code
    would silently read the unshifted clock)."""
    if not _SHIFT:
        import pytest
        pytest.skip("only meaningful under "
                    "BRAFIN_TEST_CLOCK_SHIFT_DAYS (the CI +8/+400 "
                    "legs)")
    import datetime as dtmod
    assert datetime is dtmod.datetime, (
        "time-machine no longer patches the class in place — it "
        "swapped the datetime module's attributes; by-value "
        "bindings (``from datetime import datetime`` in any "
        "production module) now read the UNshifted clock: add the "
        "sys.modules rebind pass to tests/conftest.py")
    a = datetime.now()
    b = dtmod.datetime.now()
    assert abs((a - b).total_seconds()) < 5.0, (
        "the by-value binding and the module attribute read "
        "different clocks")
    from tests.conftest import _SHIFT_TARGET
    _target = _SHIFT_TARGET.replace(tzinfo=None)  # host == BRT on the legs
    assert abs((a - _target).total_seconds()) < 3600.0, (
        "the by-value binding's now() is not the shifted clock")


def test_the_tz_sensitive_marker_set_covers_the_known_mix_class():
    """[1.0.0.37] THE MARKER GATE (deepseek's adjudication ask on
    1.0.0.36): a renamed test silently fell out of the old ``-k``
    substring leg once — the marker replaced the substring, but
    nothing pinned the SET. The gate: the marked set never shrinks
    below the 1.0.0.37 floor (12 — the 1.0.0.36 ten plus the two
    mix-class tests anchored to the Brasília clock this round), and
    the two anchors themselves are pinned BY NAME."""
    import subprocess
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parents[2]
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-m", "tz_sensitive",
         "--co", "-p", "no:cacheprovider"],
        cwd=repo, capture_output=True, text=True, timeout=300)
    listed = out.stdout
    total = sum(1 for ln in listed.splitlines()
                if "::" in ln and "deselected" not in ln)
    assert total >= 12, (
        f"the tz_sensitive set shrank to {total} — a renamed or "
        "deleted test fell out of the UTC leg; re-mark it (the set "
        "is non-decreasing by contract)")
    for name in (
            "test_prov_upcoming_puts_the_next_data_ex_dates_first",
            "test_compra_and_venda_twins"):
        assert name in listed, (
            f"{name} lost its tz_sensitive marker — it anchors the "
            "HOST-vs-BRT mix class; the UTC leg must run it")

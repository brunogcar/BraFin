"""tests/data_sources/b3/cotahist/conftest.py — [1.0.0.35] MOVED UP
ONE LEVEL.

The 1.0.0.34 bake-order guard (pre-import + rebind) lived HERE —
directory-scoped, so only the cotahist subtree was covered. The
guard now lives at tests/data_sources/b3/conftest.py (the whole b3
tree) with a DERIVED rebind list, and the session-level pre-import
at tests/conftest.py closes the webui bake window too — see the
b3-level conftest and tests/data_sources/b3/test_conftest_guard.py
for the behavioral pin.

This file stays as an empty anchor so the round ships as a plain
file UPDATE (the packaging flow extracts changed files over the
working tree — a deletion would leave the stale 1.0.0.34 copy
active, and BOTH conftests would register their fixtures).
"""

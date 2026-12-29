"""tests/data_sources/b3/test_conftest_guard.py — [1.0.0.35] the
bake-order guard's own contract, behavioral (deepseek's P2-3: "a
test that enumerates the actual consumers is better than relying on
the full suite's collection order"). The autouse rebind lives in
this tree's conftest; this module pins that IT works.

[1.0.0.36] THE VACUOUS-PIN REWRITE (openai's P2-3 + z.ai's P2-2,
both RAN the probe on 1.0.0.35): the old pin asserted ``qe.db_path
is cat.db_path`` while the catalog patch was STILL LIVE — both sides
of the assertion were the same mock object, green without the rebind
doing anything; its synthetic consumer was named ``tests.*`` — the
very namespace the scan excludes — so it was never even a candidate.
The rewrite asserts AFTER the patch window has closed, against the
REAL catalog function, with the synthetic consumer OUTSIDE the
excluded namespace."""
from __future__ import annotations


def test_the_bake_and_the_rebind(monkeypatch, tmp_path,
                                  cotahist_rebind):
    """[1.0.0.36] THE GUARD'S REAL CONTRACT, post-teardown:

    1. THE BAKE: reload a by-value consumer INSIDE a catalog patch
       window (the exact shape that baked the mock into
       ``query_engine.db_path`` for the process lifetime — the
       1.0.0.34 wart the guard exists for). The window then CLOSES:
       the catalog's own attribute is restored, but the reloaded
       consumer still holds the baked mock — the precondition.
    2. THE REBIND: the known consumer is re-pinned to the catalog's
       LIVE function (the explicit, unconditional half — the mock's
       ``__module__`` is this test's, invisible to any scan).
    3. THE DERIVED SCAN: a module OUTSIDE tests.* holding a by-value
       copy of the catalog's function (the import-time shape a future
       consumer has) is re-pinned to the catalog's CURRENT attribute
       — the scan half, proven by tracking a catalog patch from the
       consumer's side.
    """
    import importlib
    import sys
    import types
    from data_sources.b3.cotahist import catalog as cat

    fake = tmp_path / "baked.db"
    real_db_path = cat.db_path

    # ── 1. the bake, inside a patch window that then CLOSES ──
    with monkeypatch.context() as m:
        m.setattr(cat, "db_path", lambda: fake)
        qe = importlib.reload(
            sys.modules["data_sources.b3.cotahist.query_engine"])
        assert qe.db_path() == fake, (
            "precondition: the reload baked the patched function")
    # the window is closed: the catalog answers the REAL path again,
    # but the reloaded consumer still holds the baked mock — the
    # exact leak the guard exists to repair
    assert cat.db_path is real_db_path
    assert qe.db_path is not cat.db_path, (
        "precondition: the bake survived the window's close")

    # ── 2. a future consumer the hand-list never knew: a module
    #       OUTSIDE tests.* holding the catalog's function by value
    #       (the import-time shape) ──
    probe = types.ModuleType("b3_legit_consumer_probe")
    probe.db_path = cat.db_path          # the REAL function, by value
    sys.modules[probe.__name__] = probe

    # ── 3. the rebind: both halves repair their own class ──
    cotahist_rebind()
    assert qe.db_path is cat.db_path, (
        "the rebind must re-pin the reloaded consumer to the "
        "catalog's LIVE function (the explicit half)")
    assert probe.db_path is cat.db_path, (
        "the DERIVED scan must cover by-value consumers outside the "
        "hand-fixed list — __module__ is the tag")
    sys.modules.pop(probe.__name__, None)

    # ── 4. [1.0.0.39] A STILL-OPEN PATCH WINDOW NEVER RIDES THE REBIND
    #       (claude 1's P1 on the 1.0.0.38 reviews, RAN the repro: the
    #       old rule re-pinned to the catalog's CURRENT attribute, so a
    #       rebind that fired while a fixture's patch was still live
    #       (finalization order is not a contract) pushed THE MOCK into
    #       every consumer for the rest of the process — the
    #       "no such table: cotahist" cross-test bursts). The rebind now
    #       converges to the ORIGINALS captured at conftest import: a
    #       patched catalog must never propagate through this sweep. ──
    with monkeypatch.context() as m:
        m.setattr(cat, "db_path", lambda: fake)
        probe2 = types.ModuleType("b3_track_probe")
        probe2.db_path = real_db_path    # the pre-patch function
        sys.modules[probe2.__name__] = probe2
        try:
            cotahist_rebind()
            assert probe2.db_path is real_db_path, (
                "a still-open catalog patch must never ride the rebind — "
                "the sweep re-pins the CAPTURED ORIGINAL, never the "
                "catalog's current attribute")
            assert cat.db_path is not real_db_path, (
                "precondition: the patch itself is still live here")
        finally:
            sys.modules.pop(probe2.__name__, None)
    # the window closed with the catalog restored: the next rebind is a
    # no-op for a healthy holder (the before-half of the autouse guard
    # owns exactly this)
    probe3 = types.ModuleType("b3_track_probe2")
    probe3.db_path = real_db_path
    sys.modules[probe3.__name__] = probe3
    try:
        cotahist_rebind()
        assert probe3.db_path is cat.db_path is real_db_path
    finally:
        sys.modules.pop(probe3.__name__, None)


def test_the_rebind_never_leaves_a_mock_bound_after_a_live_patch(
        monkeypatch, tmp_path, cotahist_rebind):
    """[1.0.0.39] THE BURST REPRO, MADE A PIN (claude 1's P1): the exact
    intermittent shape the 1.0.0.36–38 rebind produced — a rebind firing
    while a monkeypatch on the catalog is still applied left
    ``query_engine.connect`` (and friends) bound to the fixture's mock
    for the REST of the process, and later tests opened another test's
    cotahist.db. The sequence here is the repro's own: patch, rebind
    (the "late conftest teardown" the ordering accident produces),
    unpatch — then the consumers must hold the ORIGINAL functions, not
    the mock, and the next catalog read answers the real path."""
    from data_sources.b3.cotahist import catalog as cat
    from data_sources.b3.cotahist import query_engine as qe
    from data_sources.b3.cotahist import sync_engine as se

    real_connect = cat.connect
    real_db_path = cat.db_path
    fake = tmp_path / "leaked.db"

    with monkeypatch.context() as m:
        m.setattr(cat, "connect", lambda *a, **k: fake)
        m.setattr(cat, "db_path", lambda: fake)
        # the "teardown-ordering accident": the rebind runs INSIDE the
        # window (the autouse fixture's after-half firing before the
        # test's own monkeypatch unwinds)
        cotahist_rebind()
        assert cat.connect is not real_connect, (
            "precondition: the patch is live inside the window")
    # the window closed — the catalog is restored, and the consumers
    # must hold the ORIGINALS (the 1.0.0.36–38 rule left them bound to
    # `lambda: fake` right here)
    assert qe.connect is real_connect, (
        "query_engine.connect must hold the catalog's ORIGINAL after a "
        "rebind that fired inside a live patch window")
    assert qe.db_path is real_db_path, (
        "query_engine.db_path must hold the original — the cross-test "
        "db bleed started exactly here")
    # sync_engine imports connect/ensure_schema by value (no db_path) —
    # its by-value holds must be the originals too
    assert se.connect is real_connect, (
        "sync_engine.connect must hold the original")
    assert cat.connect is real_connect and cat.db_path is real_db_path


def test_the_bdi_ladder_is_one_constant_not_three_copies():
    """[1.0.0.35] deepseek's honest-notes #1 — "import it, don't copy
    it": the bdi-2-first rung order lived as a literal tuple in
    THREE functions (price_series · price_at · series_range); a
    change in one left the others answering a different predicate
    (the deepseek 1.0.0.33 misread-vs-adjudication round trip showed
    exactly how costly a ladder ambiguity is). The literal now
    appears exactly ONCE (the _BDI_LADDER constant) and the three
    functions reference it."""
    # [1.0.0.50] the read rides a `with` — the bare open().read() left
    # the handle to the GC, and `pytest -W error` (the user's own run)
    # answered PytestUnraisableExceptionWarning on the collected file.
    from pathlib import Path
    src = Path("data_sources/b3/cotahist/query_engine.py").read_text(
        encoding="utf-8")
    assert src.count('("AND bdi_code = 2", "")') == 1, (
        "the ladder literal must appear exactly once — the constant")
    assert '_BDI_LADDER = ("AND bdi_code = 2", "")' in src
    for fn in ("price_series", "price_at", "series_range"):
        assert f"for bdi_filter in _BDI_LADDER" in src, (
            f"{fn} must walk the shared constant")

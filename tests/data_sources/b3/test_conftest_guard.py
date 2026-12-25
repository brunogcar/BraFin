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

    # ── 4. the scan half TRACKS THE CATALOG: patch the catalog's
    #       attribute (a fixture's own seam), rebind, and the
    #       by-value holder follows the catalog's CURRENT attribute ──
    with monkeypatch.context() as m:
        m.setattr(cat, "db_path", lambda: fake)
        probe2 = types.ModuleType("b3_track_probe")
        probe2.db_path = real_db_path    # the pre-patch function
        sys.modules[probe2.__name__] = probe2
        try:
            cotahist_rebind()
            assert probe2.db_path is cat.db_path, (
                "the scan re-pins by-name holders to the catalog's "
                "CURRENT attribute, whatever it is")
        finally:
            sys.modules.pop(probe2.__name__, None)
    # the window closed with the catalog restored: the NEXT rebind
    # walks any by-value holder back to the real function (the
    # before-half of the autouse guard owns exactly this)
    probe3 = types.ModuleType("b3_track_probe2")
    probe3.db_path = real_db_path
    sys.modules[probe3.__name__] = probe3
    try:
        cotahist_rebind()
        assert probe3.db_path is cat.db_path is real_db_path
    finally:
        sys.modules.pop(probe3.__name__, None)


def test_the_bdi_ladder_is_one_constant_not_three_copies():
    """[1.0.0.35] deepseek's honest-notes #1 — "import it, don't copy
    it": the bdi-2-first rung order lived as a literal tuple in
    THREE functions (price_series · price_at · series_range); a
    change in one left the others answering a different predicate
    (the deepseek 1.0.0.33 misread-vs-adjudication round trip showed
    exactly how costly a ladder ambiguity is). The literal now
    appears exactly ONCE (the _BDI_LADDER constant) and the three
    functions reference it."""
    src = open("data_sources/b3/cotahist/query_engine.py",
               encoding="utf-8").read()
    assert src.count('("AND bdi_code = 2", "")') == 1, (
        "the ladder literal must appear exactly once — the constant")
    assert '_BDI_LADDER = ("AND bdi_code = 2", "")' in src
    for fn in ("price_series", "price_at", "series_range"):
        assert f"for bdi_filter in _BDI_LADDER" in src, (
            f"{fn} must walk the shared constant")

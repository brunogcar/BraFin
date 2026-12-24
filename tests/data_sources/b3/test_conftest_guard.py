"""tests/data_sources/b3/test_conftest_guard.py — [1.0.0.35] the
bake-order guard's own contract, behavioral (deepseek's P2-3: "a
test that enumerates the actual consumers is better than relying on
the full suite's collection order"). The autouse rebind lives in
this tree's conftest; this module pins that IT works."""
from __future__ import annotations


def test_the_bake_and_the_rebind(monkeypatch, tmp_path,
                                  cotahist_rebind):
    """[1.0.0.35] reload a by-value consumer INSIDE a catalog patch
    window (the exact shape that baked the mock into
    query_engine.db_path for the process lifetime — the 1.0.0.34
    wart the guard exists for), then run the conftest's own rebind:
    the consumer's name must point at the catalog's LIVE function
    again, and the DERIVED list must cover a consumer the 1.0.0.34
    hand-list never knew (a fresh module that imports by value)."""
    import importlib
    import sys
    import types
    from data_sources.b3.cotahist import catalog as cat

    fake = tmp_path / "baked.db"
    monkeypatch.setattr(cat, "db_path", lambda: fake)
    # reload inside the patch window — the bake happens HERE
    qe = importlib.reload(
        sys.modules["data_sources.b3.cotahist.query_engine"])
    assert qe.db_path() == fake, (
        "precondition: the reload baked the patched function")

    # a consumer the hand-list never knew: a FRESH module importing
    # by value inside the same window
    mod = types.ModuleType("tests._b3_bake_probe")
    mod.db_path = cat.db_path          # by-value copy of the MOCK
    sys.modules[mod.__name__] = mod

    cotahist_rebind()

    assert qe.db_path is cat.db_path, (
        "the rebind must re-pin the reloaded consumer to the "
        "catalog's live function")
    assert mod.db_path is cat.db_path, (
        "the DERIVED rebind must cover consumers beyond the "
        "hand-fixed list — __module__ is the tag")
    sys.modules.pop(mod.__name__, None)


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

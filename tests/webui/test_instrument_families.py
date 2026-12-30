"""tests/webui/test_instrument_families.py — [1.0.0.19] THE
INSTRUMENT-FAMILY REGISTRY's own suite.

The roadmap item (the user's "lets do"): "the instrument-family registry
[tickers] — a routing table for every SctyCtgyNm family (22 categories;
TERM/BDI-26 and the RENDA FIXA family are the real gaps; OPTION ON
INDEX belongs to Opções; FX/forward families belong to a market-wide
derivatives area, never a company page) … one registry entry per family
naming its home surface, its fence and its reader … Result: a new family
lands in one place with its data source and its honest empty state — no
per-page improvisation." — and the user's add: "check this one as now we
use BDI".

The four contract groups (the roadmap's own asks):

  · COMPLETENESS — every REAL SctyCtgyNm value in the synced set has an
    entry (the live db is read whenever it exists — the repo's own CI
    §16 skip pattern — and the frozen vocabulary pins the same 22
    values, so a NEW B3 category fails the suite until its entry lands:
    the registry is designed over REALITY, not prose);
  · THE FIELDS — fence/surface/reader per entry (every shipped family
    names all three; every gap names its FUTURE home honestly);
  · THE NAMED GAPS — TERM/BDI-26 (the surface already shipped —
    extra:termo) and RENDA FIXA (the future aba, honestly named, its
    InstrumentRegistration source named);
  · THE CHOKE POINT — the 🏷️ Tickers page's Extra family resolution
    consults the registry FIRST (the no-drift pin against the local
    _EXTRA_SUBS literals + the one-place routing + today's fail-open
    default preserved) and the wired path answers through the
    registry-provided predicates.

Run:  python -m pytest tests/webui/test_instrument_families.py -q
"""
from __future__ import annotations

import os
import sqlite3
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from webui.services.mercado.instrument_families import (  # noqa: E402
    BY_CTGY,
    CATALOG_VOCABULARY,
    DEFAULT_FAMILY,
    DERIVATIVES_CATALOG_VALUES,
    EQUITIES_CATALOG_VALUES,
    FAMILIES,
    UNCATEGORIZED_VALUE,
    BY_KEY,
    catalog_coverage,
    lookup,
    registry_info,
    resolve_ticker_extra_sub,
    ticker_extra_sub_meta,
)
from webui.services.mercado.tickers import TickersService  # noqa: E402


# ── the real-db helper (the repo's own CI §16 pattern — the live
#    instruments.db read skips honestly when the clone carries no sync) ───────

def _instruments_db() -> Path | None:
    try:
        from data_sources.b3.api.catalog import db_path
        p = db_path("instruments")
        return p if p.exists() else None
    except Exception:
        return None


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone()
    return row is not None


def _live_ctgy_values() -> tuple[list[str], list[str]]:
    """(equities_values, derivatives_values) — the REAL distinct
    SctyCtgyNm sets read from the synced db ("" included).
    [1.0.0.57] z.ai's P1 belt — a file EXISTING is not a sync: a
    PARTIAL catalog (a leaked synthetic file with no tables, the
    1.0.0.56 zoo-leak shape) must skip like an absent one, never
    crash the completeness pins as if it were reality."""
    p = _instruments_db()
    assert p is not None, "instruments.db ausente"
    conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        for _tbl in ("instruments", "instruments_derivatives"):
            if not _table_exists(conn, _tbl):
                raise unittest.SkipTest(
                    f"catálogo parcial: '{_tbl}' ausente no "
                    "instruments.db — este pin exige um sync real "
                    "(o contrato CI §16)")
        eq = [str(r[0]) for r in conn.execute(
            "SELECT DISTINCT SctyCtgyNm FROM instruments")]
        dv = [str(r[0]) for r in conn.execute(
            "SELECT DISTINCT SctyCtgyNm FROM instruments_derivatives")]
    finally:
        conn.close()
    return eq, dv


# ── 1. THE FIELDS — fence/surface/reader per entry ─────────────────────────

class TestTheRegistryShape(unittest.TestCase):
    """Every entry names its home surface, its fence, its reader, its
    source and its honest empty state — the roadmap's own entry shape."""

    def test_every_entry_names_the_five_fields(self):
        for f in FAMILIES:
            for field_name in ("key", "label", "home", "fence", "reader",
                               "source", "empty", "status"):
                self.assertTrue(getattr(f, field_name),
                                f"{f.key}: campo {field_name} vazio")
            self.assertIn(f.status, ("shipped", "gap"),
                          f"{f.key}: status desconhecido")

    def test_shipped_families_name_a_home_fence_and_reader(self):
        shipped = [f for f in FAMILIES if f.status == "shipped"]
        self.assertGreater(len(shipped), 10)   # the bulk of the table
        for f in shipped:
            self.assertTrue(f.fence, f"{f.key}: cerca vazia")
            self.assertTrue(f.reader, f"{f.key}: leitor vazio")
            self.assertTrue(f.home, f"{f.key}: superfície vazia")
            self.assertTrue(f.empty, f"{f.key}: estado vazio vazio")

    def test_gap_families_name_their_future_home_honestly(self):
        gaps = {f.key: f for f in FAMILIES if f.status == "gap"}
        # the two roadmap-named gaps + the FX/DI market-wide families
        self.assertIn("renda_fixa", gaps)
        self.assertIn("fx_forward", gaps)
        for key, f in gaps.items():
            self.assertIn("futur", f.home.lower(),
                          f"{key}: o gap não nomeia a superfície futura")
            self.assertTrue(f.source,
                            f"{key}: a fonte de dados não é nomeada")
            self.assertTrue(f.empty,
                            f"{key}: o estado vazio honesto falta")

    def test_the_keys_are_unique_and_stable(self):
        keys = [f.key for f in FAMILIES]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(BY_KEY), len(FAMILIES))

    def test_registry_info_carries_the_diagnostics_shape(self):
        info = registry_info()
        self.assertEqual(len(info), len(FAMILIES))
        for row in info:
            self.assertEqual(
                set(row) - {"ctgy_values"},
                {"key", "label", "home", "page", "sub", "fence",
                 "reader", "source", "status"})


# ── 2. COMPLETENESS — every real SctyCtgyNm value has an entry ─────────────

class TestCompletenessOverTheRealCatalog(unittest.TestCase):
    """The "22 categories" claim, checked against REALITY: the frozen
    vocabulary IS the live db's set, and every value — live or frozen —
    routes to an entry (never the default)."""

    def test_the_frozen_vocabulary_is_the_real_22(self):
        # 13 equities values + 9 derivatives values; STOCK FUTURE rides
        # both tables → 22 distinct non-empty values (the roadmap's own
        # count, verified against the synced db).
        self.assertEqual(len(EQUITIES_CATALOG_VALUES), 13)
        self.assertEqual(len(DERIVATIVES_CATALOG_VALUES), 9)
        self.assertEqual(
            CATALOG_VOCABULARY,
            frozenset(EQUITIES_CATALOG_VALUES)
            | frozenset(DERIVATIVES_CATALOG_VALUES))
        self.assertEqual(len(CATALOG_VOCABULARY), 22)
        self.assertNotIn(UNCATEGORIZED_VALUE, CATALOG_VOCABULARY)

    def test_every_frozen_value_routes_to_a_named_entry(self):
        missing = catalog_coverage(list(CATALOG_VOCABULARY))
        self.assertEqual(missing, [])
        for v in CATALOG_VOCABULARY:
            self.assertNotEqual(lookup(v).key, DEFAULT_FAMILY.key,
                                f"{v}: roteou para o padrão")

    def test_every_live_value_has_an_entry(self):
        """The LIVE db read — skips honestly when the clone carries no
        sync (the repo's own CI §16 pattern)."""
        if _instruments_db() is None:
            self.skipTest("instruments.db ausente — o contrato CI §16 "
                          "exige um sync real para este pin")
        eq, dv = _live_ctgy_values()
        missing = catalog_coverage(eq + dv)
        self.assertEqual(missing, [],
                         "categorias sem entrada no registro: "
                         f"{missing} — a família merece uma entrada")
        # the uncategorized bucket routes to the honest default
        self.assertEqual(lookup("").key, "uncategorized")

    def test_the_live_vocabulary_is_the_frozen_one(self):
        """A NEW B3 category fails here until its entry lands — the
        registry is designed over reality, and reality is pinned."""
        if _instruments_db() is None:
            self.skipTest("instruments.db ausente — o contrato CI §16 "
                          "exige um sync real para este pin")
        eq, dv = _live_ctgy_values()
        live = {v for v in eq + dv if v.strip()}
        self.assertEqual(live, set(CATALOG_VOCABULARY),
                         "o vocabulário real divergiu do congelado — "
                         "atualize o registro (webui/services/"
                         "instrument_families.py)")


# ── 3. THE NAMED GAPS — TERM + RENDA FIXA + the market-wide rules ────────────

class TestTheNamedGaps(unittest.TestCase):
    """TERM/BDI-26 (shipped as a surface, closed as a registration) and
    RENDA FIXA (the future aba, honestly named) — the roadmap's two real
    gaps, plus the never-a-company-page rules."""

    def test_the_term_family_is_registered_on_its_shipped_surface(self):
        t = BY_KEY["termo"]
        # the REAL catalog value the BDI carries for a termo symbol
        self.assertEqual(t.ctgy_values, ("COMMON EQUITIES FORWARD",))
        self.assertEqual(t.status, "shipped")
        self.assertEqual(t.sub, "extra:termo")
        # the BDI/cotahist vocabulary the fence+reader ride
        self.assertEqual(t.extra["bdi_codes"], "26/74")
        self.assertIn("EQUITY FORWARD", t.extra["sgmt_nm"])
        # the surface exists in the company subtab registry
        from webui.adapters import registry as adapter_registry
        self.assertTrue(adapter_registry.has("extra:termo"))
        # the lookup routes the catalog value home
        self.assertEqual(lookup("COMMON EQUITIES FORWARD").key, "termo")

    def test_the_renda_fixa_family_names_its_future_home(self):
        rf = BY_KEY["renda_fixa"]
        self.assertEqual(rf.status, "gap")
        # honest: the entry says where it WILL land, in the roadmap's
        # own voice — today the ticker ficha shows what the cadastro
        # carries, no reader improvises
        self.assertIn("futura aba Renda Fixa", rf.home)
        self.assertIn("hoje", rf.home)
        # the reader names the REAL synced table (the BDI registration)
        self.assertIn("instrument_registration", rf.reader)
        self.assertIn("InstrumentRegistration", rf.source)

    def test_the_renda_fixa_source_is_real(self):
        """The InstrumentRegistration table exists and carries rows —
        the gap is the SURFACE, never the data."""
        if _instruments_db() is None:
            self.skipTest("instruments.db ausente — o contrato CI §16 "
                          "exige um sync real para este pin")
        p = _instruments_db()
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            # [1.0.0.57] z.ai's P1 belt — a partial catalog (the
            # leaked-file shape) has no registration table: skip,
            # never read a synthetic partial as BDI reality
            if not _table_exists(conn, "instrument_registration"):
                self.skipTest(
                    "catálogo parcial: 'instrument_registration' "
                    "ausente — este pin exige um sync real")
            n = conn.execute(
                "SELECT COUNT(*) FROM instrument_registration").fetchone()
            self.assertGreater(n[0], 0,
                               "instrument_registration vazia — o "
                               "cadastro de renda fixa do BDI falta")
        finally:
            conn.close()

    def test_option_on_index_belongs_to_opcoes(self):
        oi = BY_KEY["option_on_index"]
        self.assertEqual(oi.ctgy_values, ("OPTION ON INDEX",))
        self.assertIn("Opções", oi.home)
        # the roadmap's rule — never a company page
        self.assertIn("nunca", oi.home)

    def test_fx_and_forward_families_never_own_a_company_page(self):
        fx = BY_KEY["fx_forward"]
        self.assertEqual(fx.status, "gap")
        self.assertEqual(fx.page, "derivatives_market")
        self.assertIn("mercado inteiro", fx.fence)
        self.assertIn("nunca", fx.home + fx.fence)
        # the seven REAL derivatives-catalog values the entry owns
        self.assertEqual(
            set(fx.ctgy_values),
            {"EDS DV01", "EDS PU NTR", "EDS DOL DDI", "ROLLOVER",
             "FORWARD RATE AGREEMENT", "FX SWAP", "FORWARD POINTS"})

    def test_the_numeric_61_is_registered_honestly(self):
        di = BY_KEY["di_futures"]
        self.assertEqual(di.ctgy_values, ("61",))
        self.assertEqual(di.status, "gap")
        self.assertEqual(lookup("61").key, "di_futures")

    def test_the_uncategorized_bucket_is_the_default(self):
        self.assertEqual(DEFAULT_FAMILY.key, "uncategorized")
        self.assertEqual(DEFAULT_FAMILY.ctgy_values, ("",))
        # a family the registry never met routes there — never None,
        # never an exception
        self.assertEqual(lookup("BRAND NEW B3 CATEGORY").key,
                         "uncategorized")


# ── 4. THE FAIL-OPEN LOOKUP ─────────────────────────────────────────────────

class TestTheFailOpenLookup(unittest.TestCase):
    """Unknown families fail-open to the honest default with a logged
    note (desconhecido nunca é exceção, e nunca é "sem dados")."""

    def test_unknown_routes_to_the_default_with_a_logged_note(self):
        import io
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            fam = lookup("A CATEGORY THE PORTAL JUST INVENTED")
        self.assertEqual(fam.key, "uncategorized")
        self.assertIn("A CATEGORY THE PORTAL JUST INVENTED", err.getvalue())
        self.assertIn("desconhecido", err.getvalue())

    def test_exact_and_normalized_matches(self):
        self.assertEqual(lookup("SHARES").key, "shares")
        self.assertEqual(lookup("OPTION ON EQUITIES").key,
                         "option_on_equities")
        # the portal's own spacing/case drift rides home
        self.assertEqual(lookup("  stock   future ").key, "stock_future")
        self.assertEqual(lookup("option on index").key, "option_on_index")

    def test_none_and_empty_never_raise(self):
        self.assertEqual(lookup(None).key, "uncategorized")
        self.assertEqual(lookup("").key, "uncategorized")


# ── 5. THE CHOKE POINT — the 🏷️ Tickers page's family resolution ────────────

class TestTheChokePointResolution(unittest.TestCase):
    """extra_section resolves its Extra family through the REGISTRY
    FIRST — one vocabulary (the no-drift pin), the one-place promise,
    and today's fail-open default preserved."""

    def test_the_registry_metas_match_the_local_literals(self):
        """THE NO-DRIFT PIN — the nine registry metas ARE the local
        _EXTRA_SUBS literals, key by key, so the consult changes
        nothing today and the two tables cannot drift apart."""
        reg = ticker_extra_sub_meta()
        loc = TickersService._EXTRA_SUBS
        self.assertEqual(set(reg), set(loc),
                         "o registro e o _EXTRA_SUBS divergiram")
        for k in loc:
            self.assertEqual(reg[k], loc[k],
                             f"meta {k} divergiu do literal local")

    def test_every_known_sub_resolves_through_the_registry(self):
        for sub in TickersService._EXTRA_SUBS:
            s, meta = resolve_ticker_extra_sub(sub, TickersService._EXTRA_SUBS)
            self.assertEqual(s, sub)
            self.assertEqual(meta, TickersService._EXTRA_SUBS[sub])

    def test_the_resolution_uses_the_registry_even_without_the_local(self):
        """THE ONE-PLACE PROMISE — a family that lands in the registry
        routes with its OWN meta even before the local table knows it:
        'a new family lands in one place with its data source and its
        honest empty state — no per-page improvisation'."""
        # a local table that has NOT met warrants yet
        local = {k: v for k, v in TickersService._EXTRA_SUBS.items()
                 if k != "warrants"}
        s, meta = resolve_ticker_extra_sub("warrants", local)
        self.assertEqual(s, "warrants")
        self.assertEqual(meta["label"], "🎟️ Warrants")
        self.assertEqual(meta["ctgy"], "WARRANT")
        # the local table stays the safety net for its own subs
        s2, meta2 = resolve_ticker_extra_sub("termo", local)
        self.assertEqual((s2, meta2["label"]), ("termo", "🧮 Termo"))
        self.assertEqual(meta2["src"], "derivatives")

    def test_unknown_subs_keep_todays_fail_open_default(self):
        s, meta = resolve_ticker_extra_sub("nonsense",
                                           TickersService._EXTRA_SUBS)
        self.assertEqual(s, "stock_futures")
        self.assertEqual(meta, TickersService._EXTRA_SUBS["stock_futures"])
        s2, meta2 = resolve_ticker_extra_sub(None,
                                            TickersService._EXTRA_SUBS)
        self.assertEqual(s2, "stock_futures")

    def test_the_extra_section_source_pins_the_consult(self):
        """The wiring itself — extra_section rides the registry's
        resolver (the source pin the static-convention suite owns)."""
        src = (REPO / "webui" / "services" / "mercado" / "tickers.py").read_text(
            encoding="utf-8")
        self.assertIn("from webui.services.mercado.instrument_families import",
                      src)
        self.assertIn("resolve_ticker_extra_sub", src)
        # the old inline resolution is gone
        self.assertNotIn(
            'sub_id = sub if sub in self._EXTRA_SUBS else "stock_futures"',
            src)


class TestTheWiredPath(unittest.TestCase):
    """The full consumption — extra_section answers through the
    registry-provided predicates on a synthetic root (the house
    fixture pattern), and the unknown sub keeps the fail-open default."""

    def _build_root(self, td: Path) -> None:
        b3 = td / "b3"
        b3.mkdir(parents=True, exist_ok=True)
        cols = ["TckrSymb", "SctyCtgyNm", "CrpnNm", "SgmtNm", "MktNm",
                "ISIN", "Asst", "UndrlygTckrSymb1"]
        c = sqlite3.connect(str(b3 / "instruments.db"))
        c.execute("CREATE TABLE instruments (" + ",".join(cols) + ")")

        def ins(*v):
            c.execute("INSERT INTO instruments VALUES (" +
                      ",".join("?" * len(v)) + ")", v)
        ins("PETR4", "SHARES", "PETROLEO BRASILEIRO S.A. PETROBRAS",
            "CASH", "EQUITY-CASH", "BRPETRACNPR4", "", "")
        ins("PETR12", "WARRANT", "PETROLEO BRASILEIRO S.A. PETROBRAS",
            "CASH", "EQUITY-CASH", "BRPETRACNOR2", "", "")
        ins("PETROQ26", "STOCK FUTURE", "", "FINANCIAL", "FUTURE",
            "BRPETROQ26FUT", "PETR4", "")
        c.commit()
        c.close()

    def test_the_registry_predicates_drive_the_listing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            self._build_root(Path(td))
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                svc = TickersService()
                # the WARRANT sub — its ctgy predicate ('WARRANT')
                # rode the REGISTRY meta (resolve_ticker_extra_sub):
                # the row answers and nothing else does
                out = svc.extra_section(sub="warrants")
                self.assertEqual(out["status"], "ok")
                self.assertEqual(out["sub"], "warrants")
                self.assertEqual(out["label"], "🎟️ Warrants")
                self.assertEqual(out["total"], 1)
                self.assertEqual(out["counts"]["warrants"], 1)
                self.assertEqual(out["rows"][0]["ticker"], "PETR12")
                # the stock-futures sub answers its own count too (the
                # shared five-count pass)
                self.assertEqual(out["counts"]["stock_futures"], 1)
                # the unknown sub fails OPEN to stock_futures — today's
                # behavior, unchanged
                out2 = svc.extra_section(sub="zzz")
                self.assertEqual(out2["sub"], "stock_futures")
                self.assertEqual(out2["label"], "📈 Stock Future")
                self.assertEqual(out2["total"], 1)
                self.assertIn("stock_futures", out2["counts"])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_a_registry_only_family_answers_the_page(self):
        """THE ONE-PLACE PROMISE, LISTING HALF — a TickersService whose
        local table has NOT met a sub still SERVES it: the registry
        resolves the meta (label + ctgy predicate) and the listing
        answers. The BADGE half is the documented follow-up (the counts
        pass rides extra.py's _EXTRA_BUCKETS vocabulary — the do-not-edit
        file — so a registry-only sub paints 0 on the pill bar while its
        table owns rows; no such sub exists today: all nine registry
        subs ARE the local literals)."""
        import tempfile
        # the class-local table WITHOUT warrants — the registry's
        # warrants entry must carry the whole listing alone
        reduced = {k: v for k, v in TickersService._EXTRA_SUBS.items()
                   if k != "warrants"}

        class _ReducedTickers(TickersService):
            _EXTRA_SUBS = reduced

        with tempfile.TemporaryDirectory() as td:
            self._build_root(Path(td))
            os.environ["WEBUI_DATA_ROOT"] = td
            try:
                out = _ReducedTickers().extra_section(sub="warrants")
                self.assertEqual(out["sub"], "warrants")
                self.assertEqual(out["label"], "🎟️ Warrants")
                # the ctgy predicate ('WARRANT') rode the REGISTRY meta
                # — the listing answers
                self.assertEqual(out["shown"], 1)
                self.assertEqual(out["rows"][0]["ticker"], "PETR12")
                # the counts bar carries the registry-resolved sub's own
                # key (the never-raise setdefault) even though the local
                # table never met it
                self.assertIn("warrants", out["counts"])
            finally:
                os.environ.pop("WEBUI_DATA_ROOT", None)

    def test_the_counts_bar_rides_the_registry_vocabulary(self):
        """The five catalog counts are the SAME five the registry
        owns predicates for — the badge can never name a sub the
        registry's metas cannot answer."""
        reg = ticker_extra_sub_meta()
        for sub in ("stock_futures", "receipts", "rights", "warrants",
                    "block_trading"):
            self.assertIn(sub, reg)
            self.assertIsNone(reg[sub].get("src"))
            self.assertTrue(reg[sub]["ctgy"] or reg[sub]["sgmt"])


if __name__ == "__main__":
    unittest.main()

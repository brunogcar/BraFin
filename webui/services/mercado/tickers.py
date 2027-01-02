"""webui/services/mercado/tickers.py — Ticker page data service (DDM/B3, EOD only).

[1.0.0.19] THE INSTRUMENT-FAMILY REGISTRY CONSULT (the roadmap item —
"the instrument-family registry [tickers] … a routing table for every
SctyCtgyNm family … one registry entry per family naming its home
surface, its fence and its reader … a new family lands in one place
with its data source and its honest empty state — no per-page
improvisation"). The page's Extra family resolution now consults the
REGISTRY FIRST — webui/services/mercado/instrument_families.py, the one
routing table over the REAL 22-value SctyCtgyNm set (read from the
synced instruments.db: 13 equities values + 9 derivatives values —
STOCK FUTURE rides the derivatives catalog, the same family the
legacy equities CSV carried) + the non-catalog families
(TERM/BDI-26 — the v2.2.1.9 subtab already owns it; AFTER HOURS;
EMPRÉSTIMOS; RENDA FIXA — the future aba, honestly named; the
uncategorized bucket). extra_section's sub resolution rides
resolve_ticker_extra_sub (the registry's metas first, _EXTRA_SUBS the
safety net — the consistency test in test_instrument_families.py
pins the NINE registry metas to the local literals, so the two can
never drift); the ctgy/sgmt predicates and the src markers follow the
resolved meta as they always did. A new family lands in ONE place
now: the registry entry carries the label, the predicate and the src
marker — this page resolves it without knowing it.

[v2.2.1.14] The file's header dates its LAST round (the repo's own
rule). The round's change (openai's review on v2.2.1.13): the Extra
catalog COUNTS are NULL-SAFE — each bucket counts COUNT(*) over
SELECT DISTINCT <the table's own grouped columns> (the old
COUNT(DISTINCT CASE … THEN col||'|'||col END) dropped every composite
with a NULL SgmtNm/MktNm from the badge while the table's GROUP BY
kept its row — the badge could undercount the table it opens; SELECT
DISTINCT and GROUP BY share the NULLs-equal-NULLs semantics, so the
badge == the table BY CONSTRUCTION), and the predicates ride the
listing's own bare-LIKE forms with the listing's join rule (OR only
when both category and segment ride).

[v2.2.1.13] The deepseek round (on v2.2.1.12): the Extra catalog
COUNTS scan pushes INTO SQLite (five count columns in ONE pass), the
empty-signature state memoizes too (a missing instruments DB never
re-pays the failing PRAGMA/SELECT per src-sub load), the bucket
PREDICATES ride the ONE vocabulary the table's own listing reads
(extra.py's _EXTRA_BUCKETS; badge/table drift is structurally gone),
and the counts memo owns the snapshot memo's prune cap (never
unbounded across roots).

[v2.2.1.12] The round before: the Extra catalog COUNTS are
category-deterministic (openai 2 — the grouping includes SctyCtgyNm,
each bucket counts the SET of composites its rows satisfy) and
MEMOIZED on the instruments DB's (mtime, size) signature (openai 5 +
deepseek 3); every termo/after-hours session key normalizes
substr(RptDt,1,10) at the SOURCE (openai 3 — a mixed-representation
pregão keeps ONE session on the badge, the table and the chart); and
the market termo dedups through the ONE shared _termo_rank +
_keep_ranked pair (openai 6 — never a third drift-prone copy). The
[v2.2.0.13] note (deepseek 3): the listing row's trades/volume reads
keep None in BOTH the display ("—") and the RAW sort field (the
null-last client comparator finally sees the None).

[v2.2.0.9] The 🏷️ Ticker main tab (the user's ask: "a new Main tab
'Ticker'. Inside: sub-tabs Ações, BDR, ETF and FII… Each category has
its KPI 🃏 Rankings from the painel as a grid… Below: rows and columns
listing their companies… Last sub-tab: search — options MktNm
(Mercado), SctyCtgyNm (Categoria), SgmtNm (Segmento B3); results can
be more than just companies — it basically searches Instruments.db").
The tab is the Painel's ranking cards PROMOTED to a page of their own
+ the complete per-category listing + the B3 instruments catalog's
search — the painel's four families (negócios / volumes / altas /
baixas) × this page's four categories (Ações / BDR / ETF / FII).

THE NO-LIVE CONTRACT (the user's explicit rule: "quote (NOT live — do
not stress yahoo/trademap; the list will have hundreds"): every row
ships ``live: False`` / ``stale: False`` — the close and the variação
are the COTAHIST EOD of the last synced pregão, NEVER the b3_quotes
overlay the Painel rides. A page with ~340 Ações + ~736 BDRs + ~234
ETFs + ~317 FIIs listed rows would hammer the live chain once per
symbol; the honest EOD read keeps the page instant and the chain
quiet. The payload says so in ``note``.

Ranking semantics — the SAME rules the Painel's _ranking_cards()
enforces (webui/services/painel/home.py, one semantic per market concept):
  - Universe slices: ações = bdi_code 2, ETF = 14, FII = 12, BDR =
    the shared is_bdr ticker predicate (suffix 34/35/36 — the
    no-forked-predicates rule).
  - Altas/Baixas: liquidity-gated (trade_count >= 100 — an illiquid
    one-lot print would own any instrument's ranking), ranked by
    variation_pct (close vs previous session).
  - Negócios: by trade_count. Volumes: by the session's financial
    volume (quantidade × preço) — neither gated.
  - Row shape: the Painel's standardized ranking row (ticker · extra ·
    price-pill · %), minus the live flags (always False here).

The listing: every category symbol, volume-desc, {ticker, nome,
close, variação, volume} — hundreds of rows is fine (one JSON, no
live quotes to fetch per row).

The 🔍 Busca subtab reads database/b3/instruments.db (the
b3-api-instruments source — InstrumentsConsolidated, 52 CSV columns).
The table's columns are DYNAMIC (a partial/options-focused sync
carries 10 columns, the full one 52 — ISIN may or may not exist), so
every read PRAGMA-checks the column set first and degrades to the
available subset (data_sources/b3/api/query_engine.py's own
convention). filters() feeds the three dropdowns (MktNm /
SctyCtgyNm / SgmtNm — SELECT DISTINCT); search() is the AND-composed
query (q → TckrSymb/CrpnNm LIKE, the dropdowns → exact match) with
LIKE wildcards escaped (the company search's own hardening).

Degradation: cotahist missing (or its DB corrupt — the v2.2.0.10
never-raise sweep) → the four cards carry the Painel's own
_COTAHIST_ERR wording, the listing empties; instruments.db missing →
filters() answers the empty sets + the PT-BR note, search() answers
{"status": "not_synced"} naming the source; a corrupt instruments.db
answers the note/error shapes (never a raise — an
sqlite3.OperationalError used to 500 the route). NEVER raises — every
miss is a payload.
"""
from __future__ import annotations

import time
from typing import Any

# ── the skill's data layer (single source of truth — same queries the
#    static dashboards / the Painel run; no SQL duplication) ─────────────────
from data_sources.b3.cotahist.query_engine import market_snapshot as _market_snapshot
# [v2.2.0.9] the instruments catalog's own connect (mode=ro, raises
# FileNotFoundError when the DB is missing — the preflight contract).
from data_sources.b3.api.catalog import connect as _instruments_connect
# The shared BDR predicate (suffix 34/35/36) — home.py's own rule: ONE
# definition of the BDR cut, never a forked twin.
from skills.ddm.dividends.helpers import is_bdr as _is_bdr
# [v2.2.0.10] the B3 instrument VOCABULARY palette (the user's ask:
# the Busca dropdowns + result cells wear the same scheme the
# company page's Instrumento B3 pills ride — skills/_colors/vocab.py,
# ONE home, the anti-drift rule).
from skills._colors.vocab import (
    # [v2.2.1.2] THE CALM VARIANT — an ISIN paints only when its type
    # code is known (the whole-ISIN hash painted a random rainbow on
    # every extra family — the user's "strange" report).
    isin_type_color_known as _isin_color,
    mkt_name_color as _mkt_color,
    scty_ctgy_color as _ctgy_color,
    sgmt_name_color as _sgmt_color,
    ticker_suffix_color_known as _suffix_color,
    # [v2.2.1.9] THE FAMILY HUES — one color per Extra family (the
    # user's per-sub rules: futures = the month-shade ramp of orange,
    # receipts/rights/warrants/block = the family hue with the F
    # variant surpassing the odd-lot rule, termo = the T hue).
    family_ticker_color as _family_color,
)

# ── formatting (the ONE homes: ports for the compact BRL/int, _fmt for
#    the 2-decimal BRL — the no-forked-numerics rule) ────────────────────────
from webui.ports import fmt_brl, fmt_num
from webui.services._fmt import brl2 as _brl2, fmt_date as _fmt_date
# [v2.2.1.4] the 2-decimal/int BRL formatter for the source-DB Extra
# subs' *_br strings (the same home the payload convention rides).
from webui.services._fmt import fmt_num as _fmt_num
# [v2.2.0.12] the SHARED price color-scheme builder (the user's ask:
# "apply price color scheme to Cotação") — the same 26-range palette
# contract every other main price rides (home.py's own import precedent;
# ONE definition, no forked colors).
from webui.adapters.contract import price_pill as _pill

# Same wording as the Painel's cards (home.py) — one message per source.
_COTAHIST_ERR = ("Cotações do pregão indisponíveis — sincronize a fonte "
                 "cotahist (B3 — COTAHIST) na página Sincronização.")
# The instruments twin (the Sincronização page's own source label).
_INSTRUMENTS_ERR = ("Instrumentos não sincronizados — rode a fonte "
                    "b3-api-instruments (B3 API — instrumentos) na página "
                    "Sincronização.")

# The categories: acoes/bdr/etf/fii (URL slug = internal id — nav.py's
# TICKER_FAMILIES is the one home). BDR has no bdi cut (34/35/36 ride
# the ticker suffix predicate — home.py's own universe rule).
_CATEGORIES: dict[str, dict[str, Any]] = {
    "acoes": {"label": "Ações", "bdi": 2},
    "bdr":   {"label": "BDR",   "bdi": None},
    "etf":   {"label": "ETF",   "bdi": 14},
    "fii":   {"label": "FII",   "bdi": 12},
}

# The Painel's own liquidity gate (home.py _MIN_TRADES) for the altas/
# baixas rankings — an illiquid one-lot print would own any category's
# movers; negócios/volumes never had a gate and keep it that way.
_MIN_TRADES = 100

# Top N per ranking card (the Painel's grid rows).
_TOP = 10

# The four ranking cards, canonical order (gainers, losers, activity,
# money — the user's own listing).
_CARDS: list[tuple[str, str]] = [
    ("altas", "Maiores Altas"),
    ("baixas", "Maiores Baixas"),
    ("negocios", "Mais Negócios"),
    ("volumes", "Maiores Volumes (R$)"),
]

# The EOD note — the no-live contract, said in the payload itself.
_EOD_NOTE = ("Cotações do último pregão (EOD) — sem cotações ao vivo "
             "nesta página.")

# [v2.2.0.9] The instance memo's TTL (seconds) — the section payload
# only changes when a sync runs; four category panes share ONE snapshot
# read per window (market_snapshot() walks the last sessions' CTE, so a
# per-request rebuild would 4× the same walk for one page load).
_SECTION_TTL = 30.0

# [1.0.0.19] THE 🌙 AFTER-HOURS PAPER WINDOW — the "depois do pregão"
# read (the BDI pick ConsolidatedTradesRVAfter — o after-market que o
# cotahist não separa) answers the newest _AH_SESSIONS pregões of the
# paper, through an indexed own-root LIKE capped at _AH_ROW_CAP rows
# (the cheap-by-contract read: after_hours.db is a ~630-row/day
# market-wide table, the cap only fences a runaway source).
_AH_SESSIONS = 12
_AH_ROW_CAP = 120


def _data_root_key() -> str:
    """The resolved data root as a memo-signature component — the
    v2.2.0.9 root-isolation sweep's contract (a WEBUI_DATA_ROOT switch
    mid-process must never serve the PREVIOUS root's payload; the same
    key home.py's Painel memo carries)."""
    try:
        from data_sources._base.catalog import resolve_data_root
        return str(resolve_data_root()[0])
    except Exception:
        return ""


def _signed_pct(v: float | None) -> str | None:
    """11.31 → '+11,31%'; -0.45 → '-0,45%'; None → None (the client
    shows '—') — home.py's own signed-percent shape, verbatim."""
    if v is None:
        return None
    body = fmt_num(abs(v), decimals=2)
    sign = "+" if v > 0 else ("-" if v < 0 else "")
    return f"{sign}{body}%"


def _like_escape(q: str) -> str:
    r"""Escape LIKE wildcards so a literal '%', '_' or '\' in the query
    can't match every row (ESCAPE '\' declares the escape character —
    the company search's own hardening, webui/services/empresa/company.py)."""
    return (q.replace("\\", "\\\\")
             .replace("%", "\\%")
             .replace("_", "\\_"))


def _fold_text(s: str) -> str:
    """[1.0.0.65] THE BUSCA'S OWN FOLD (openai P2-3 + claude P2 + z.ai
    F3 on the .64 reviews, all three RAN the divergence: with
    CrpnNm='PETRÓBRAS' seeded, q='petró' answered 1 row on PostgreSQL
    and 0 on SQLite — SQLite's UPPER only folds ASCII). ONE fold
    vocabulary on BOTH engines now: NFD → strip the combining marks →
    upper ('PETRÓBRAS' and 'petró' both read 'PETROBRAS', so BOTH
    directions the reviews probed match — accented q over unaccented
    data, unaccented q over accented data). The SQL column side rides
    FOLD(col): a registered Python function on SQLite (the CAD
    engine's own unaccent pattern) and a translate(upper(…)) chain on
    the external PostgreSQL adapter (pg._translate's own pass).
    [1.0.0.67] THE BOUNDARY (z.ai's F5 + mistral's F-10 + openai's
    P3, the .65/.66 deferred finding adjudicated SHIP): a character
    uppers ONLY when its upper does not EXPAND — 'ß' stays 'ß'
    (str.upper() would grow it to 'SS' while PostgreSQL's upper
    keeps it, and the two engines would answer different folds)."""
    import unicodedata as _ud
    try:
        nfd = _ud.normalize("NFD", str(s or ""))
        stripped = "".join(
            c for c in nfd if not _ud.combining(c))
        return "".join(
            c.upper() if len(c.upper()) == 1 else c
            for c in stripped)
    except Exception:
        return str(s or "").upper()


def _register_fold(conn) -> None:
    """Register the SQLite FOLD function on a busca connection (the
    external adapter's create_function is a no-op — its SQL layer
    translates FOLD(x) itself, pg._translate's own pass). The
    deterministic flag is best-effort (older sqlite3 builds ignore
    it)."""
    try:
        conn.create_function("FOLD", 1, _fold_text,
                              deterministic=True)
    except TypeError:
        conn.create_function("FOLD", 1, _fold_text)
    except Exception:
        pass


class TickersService:
    """🏷️ Ticker page — 4 category sections + the instruments search."""

    def __init__(self) -> None:
        # {(category, data_root): (monotonic_ts, payload)} — an INSTANCE
        # memo (the registry's singleton shares it across requests), never
        # a module-level cache; the root key is the v2.2.0.9 review rule.
        # No lock: the worst race is two threads computing the same
        # idempotent payload once each (dict ops are GIL-atomic).
        self._section_memo: dict[tuple[str, str], tuple[float, dict]] = {}
        # [v2.2.0.10] fix b — THE SHARED SNAPSHOT MEMO — {data_root:
        # (monotonic_ts, snapshot)}: market_snapshot() walks the last
        # sessions' CTE ONCE per (root, TTL window) and the FOUR
        # category panes share that one read (the section memo is
        # keyed (category, root), so the per-category memo alone made 4
        # categories = 4 identical snapshot walks per page load). The
        # per-category payload memo stays — only the EXPENSIVE read is
        # shared. A DEGRADED snapshot is never stored (fix c — a sync
        # that fixes the DB shows up on the next request, never after a
        # full TTL); past _SNAP_MEMO_MAX_ROOTS the OLDEST entries drop.
        self._snap_memo: dict[str, tuple[float, dict]] = {}
        # [v2.2.1.12] THE CATALOG-COUNTS MEMO (openai 5 + deepseek 3 on
        # v2.2.1.11) — {data_root: (sig, counts)}: the five Extra badge
        # counts are a FULL instruments GROUP BY (~169k rows), and
        # EVERY src-sub load (termo · after_hours) ran it again; the
        # memo keys the instruments DB's own (mtime, size) signature —
        # a sync that replaces the DB busts it, anything else reuses
        # the pass.
        self._counts_memo: dict[str, tuple[tuple, dict[str, int]]] = {}

    # [v2.2.0.10] the shared snapshot memo's prune cap — one root per
    # running WebUI in production, but the tests swap roots per test:
    # past this many roots the oldest entries drop, so the memo can
    # never grow unbounded in a long-lived process.
    _SNAP_MEMO_MAX_ROOTS = 8

    def _shared_snapshot(self, root: str) -> dict[str, Any]:
        """[v2.2.0.10] fix b — market_snapshot() read ONCE per (root,
        _SECTION_TTL): the ONE walk the four category panes share.

        Never raises (fix a): a walk that RAISES (a corrupt or
        partially-replaced DB answers sqlite3.OperationalError on the
        PRAGMA/SELECT) degrades to the error-cards pane — the same
        never-raise contract filters()/search() carry, closed at the
        snapshot read too.
        """
        now = time.monotonic()
        hit = self._snap_memo.get(root)
        if hit and now - hit[0] < _SECTION_TTL:
            return hit[1]
        try:
            snap = _market_snapshot()
        except Exception:
            # [v2.2.0.10] fix a — the never-raise guard: any snapshot
            # miss (corrupt DB, read error) degrades to the caller's
            # error cards — the page renders its boxes, never a 500.
            snap = {}
        if snap.get("status") != "ok":
            # [v2.2.0.10] fix c — a DEGRADED snapshot is never
            # memoized: a sync that fixes the DB shows up on the very
            # next request (a full-TTL cached degradation would pin the
            # error pane for the whole 30s window).
            return snap
        # [v2.2.0.10] fix d — the ROOT VERIFY closes the read end of the
        # TOCTOU window: the walk ran under whatever the catalog chain
        # resolved mid-flight; if the root moved DURING the walk, the
        # snapshot does not belong to the CAPTURED root this memo keys
        # on — answer it, but never store it.
        if _data_root_key() != root:
            return snap
        self._snap_memo[root] = (now, snap)
        if len(self._snap_memo) > self._SNAP_MEMO_MAX_ROOTS:
            # [v2.2.0.10] the prune — the oldest roots drop first.
            for old_root in sorted(
                    self._snap_memo,
                    key=lambda k: self._snap_memo[k][0]
            )[:len(self._snap_memo) - self._SNAP_MEMO_MAX_ROOTS]:
                self._snap_memo.pop(old_root, None)
        return snap

    # ── category section (Ações / BDR / ETF / FII) ──────────────────────────
    def section(self, category: str) -> dict[str, Any]:
        """One category's whole pane payload: the four ranking cards +
        the complete listing (volume-desc) + the EOD session.

        Calls market_snapshot() ONCE per (category, TTL window); a
        degraded snapshot (missing/empty cotahist) still answers
        ``{"status": "ok", ...}`` with the four error cards + an empty
        listing — the page renders its boxes, each card names its own
        missing source (the Painel's own degraded shape).
        """
        cat = _CATEGORIES.get((category or "").strip().lower())
        if cat is None:
            # never raises — an unknown category is the route's 404, but
            # a direct caller gets the canonical error payload.
            return {"status": "error",
                    "error": f"Categoria desconhecida: {category!r}."}
        category = (category or "").strip().lower()

        root = _data_root_key()
        memo = self._section_memo.get((category, root))
        now = time.monotonic()
        if memo and (now - memo[0]) < _SECTION_TTL:
            return memo[1]

        # [v2.2.0.10] fix d — THE ROOT IS PINNED FOR THE WHOLE BUILD: it
        # is captured ONCE (the memo key above) and passed INTO the
        # build (the shared snapshot read keys on the CAPTURED root,
        # never its own re-resolution — the TOCTOU window where the
        # snapshot answered a DIFFERENT root's DB than the memo key
        # claims is closed at the read end)...
        payload, snapshot_ok = self._build_section(category, cat, root)
        # ...and re-verified BEFORE the memo store: if the root moved
        # mid-build the payload is still answered, but never memoized
        # (a later reader under the NEW root must not be served the OLD
        # root's cached pane). fix c rides the same gate — a degraded
        # snapshot is never stored for the section either.
        if snapshot_ok and _data_root_key() == root:
            self._section_memo[(category, root)] = (now, payload)
        return payload

    def _build_section(self, category: str, cat: dict[str, Any],
                       root: str = "") -> tuple[dict[str, Any], bool]:
        """Build one pane from the SHARED snapshot read (fix b). Returns
        (payload, snapshot_ok) — the ok flag tells section() whether the
        walk was healthy (a degraded pane is answered but never
        memoized — fix c; see section's verify-gate).
        """
        # [v2.2.0.10] fix b — the SHARED read: all four categories ride
        # the ONE (root, TTL) snapshot the memo serves (fix a's guard
        # lives in _shared_snapshot — the walk itself never raises).
        snap = self._shared_snapshot(root)
        if snap.get("status") != "ok":
            # Degraded pane — the boxes render, each card names its own
            # missing source (home.py's _ranking_cards convention: the
            # error rides the CARD, never the whole page).
            return ({
                "status": "ok", "category": category,
                "label": cat["label"], "session": None,
                "cards": [{"id": cid, "title": title, "subtitle": "",
                           "error": _COTAHIST_ERR, "rows": []}
                          for cid, title in _CARDS],
                "listing": {"rows": [], "total": 0},
                "note": _EOD_NOTE,
            }, False)

        session_date = snap.get("session_date", "") or ""
        session = _fmt_date(session_date) or "-"
        subtitle = f"Pregão de {session}"

        # The universe slice — home.py's own rule (bdi 2/12/14; BDR by
        # the shared suffix predicate).
        symbols = snap.get("symbols", [])
        if cat["bdi"] is None:            # BDR — the suffix cut
            universe = [s for s in symbols if _is_bdr(s["ticker"])]
        else:                              # acoes/etf/fii — the bdi cut
            universe = [s for s in symbols
                        if s.get("bdi_code") == cat["bdi"]]

        def row(s: dict[str, Any],
                extra: dict[str, Any] | None = None) -> dict[str, Any]:
            # The Painel's standardized ranking row (ticker · extra ·
            # price · %) — with the LIVE flags pinned False (the
            # page's no-live contract; the client never badges here).
            # [v2.2.0.12] TWO reads join every ranking row: the PRICE
            # PILL (the user's ask: "apply price color scheme to
            # Cotação" — the same {pill, text, range} object the
            # Painel's ranking rows carry, the client's homePricePill
            # twin) and the NEGÓCIOS count in the extra slot for the
            # altas/baixas cards too (the user's ask: "Maiores Altas —
            # after name add Negócios" — every card's row answers "how
            # busy was this paper" at a glance).
            if extra is None:
                extra = {"label": "negócios",
                         "text": fmt_num(s["trade_count"], decimals=0)}
            return {
                "ticker": s["ticker"],
                "name": s["name"],
                "value": _brl2(s.get("close")),
                "price": _pill(s.get("close")),   # the color-scheme pill
                "variation": _signed_pct(s.get("variation_pct")),
                "extra": extra,
                "live": False,
                "stale": False,
            }

        # Altas/Baixas — the >= 100-trades liquidity gate (home.py).
        # [v2.2.0.13] a None trade_count (a partial sync's missing
        # column) fails the gate — never a TypeError mid-render.
        liquid = [s for s in universe
                  if s.get("variation_pct") is not None
                  and (s.get("trade_count") or 0) >= _MIN_TRADES]
        gainers = sorted(liquid,
                         key=lambda s: -s["variation_pct"])[:_TOP]
        losers = sorted(liquid,
                        key=lambda s: s["variation_pct"])[:_TOP]
        # Negócios — by trade_count (ungated, the Painel's rule); a
        # None trade_count sorts LAST (the None-coalescing key).
        by_trades = sorted(universe,
                           key=lambda s: -((s.get("trade_count") or 0)
                                           if s.get("trade_count") is not
                                           None else -1))[:_TOP]
        # Volumes — the session's financial volume (ungated).
        by_volume = sorted(universe,
                           key=lambda s: -(s.get("volume") or 0.0))[:_TOP]

        rows_by_id: dict[str, list[dict[str, Any]]] = {
            "altas": [row(s) for s in gainers],
            "baixas": [row(s) for s in losers],
            "negocios": [row(s, {"label": "negócios",
                                 # [v2.2.0.13] the None twin (deepseek
                                 # 2): a MISSING trade_count reads
                                 # "—", never a fabricated "0".
                                 "text": "—"
                                 if s.get("trade_count") is None
                                 else fmt_num(s["trade_count"],
                                              decimals=0)})
                         for s in by_trades],
            "volumes": [row(s, {"label": "volume",
                                # [v2.2.0.10] fix e — a NULL volume
                                # is a MISSING read, not R$ 0,00 (a
                                # session the paper never traded);
                                # the raw numeric stays 0.0 for the
                                # sort, the TEXT says “—”.
                                "text": "—" if s.get("volume") is None
                                else fmt_brl(s["volume"])})
                        for s in by_volume],
        }
        cards = [{"id": cid, "title": title, "subtitle": subtitle,
                  "error": None, "rows": rows_by_id[cid]}
                 for cid, title in _CARDS]

        # The listing — EVERY category symbol, volume-desc, the EOD
        # reads only (hundreds of rows is fine: one JSON, no live chain).
        # [v2.2.0.9] Each row also carries the RAW numerics (close /
        # variation_pct / volume) alongside the pt-BR formatted strings —
        # the page's client-side sort/filter (app.js initTickerPage)
        # orders by VALUE, never by the formatted string ("9,99" would
        # sort above "10,00" under a string compare). None stays None;
        # the client sorts nulls last (the val-table's own convention).
        listing_rows = [
            {
                "ticker": s["ticker"],
                "name": s["name"],
                "close_br": _brl2(s.get("close")),
                "variation_br": _signed_pct(s.get("variation_pct")),
                # [v2.2.0.10] fix e — a NULL volume formats as “—” (the
                # old `or 0.0` fabricated “R$ 0,00” for a paper the
                # session never traded); the RAW numeric keeps the 0.0
                # so the client's numeric sort still orders it last.
                "volume_br": "—" if s.get("volume") is None
                             else fmt_brl(s["volume"]),
                # [v2.2.0.12] the NEGÓCIOS twin rides every listing row
                # too (the user's ask: "add to listagem completa,
                # columns after name — Negócios and Volumes (R$)"), and
                # the Cotação cell wears the SHARED price pill (the
                # user's ask: "apply price color scheme to Cotação").
                # [v2.2.0.13] deepseek 2 (the v2.2.0.12 review) — the
                # NULL ASYMMETRY IS GONE: a None trade_count formats as
                # “—” (the volume line's own v2.2.0.10 fix, mirrored —
                # a MISSING column never reads as a fabricated “0”),
                # and BOTH raw numerics keep None (openai's follow-up:
                # the client's null-last comparator never saw the None
                # the backend zeroed — an ascending sort put the
                # missing rows FIRST).
                "trades_br": "—" if s.get("trade_count") is None
                             else fmt_num(s["trade_count"], decimals=0),
                "price": _pill(s.get("close")),
                "close": s.get("close"),
                "variation_pct": s.get("variation_pct"),
                "volume": s.get("volume"),
                "trades": s.get("trade_count"),
            }
            for s in sorted(universe,
                            key=lambda s: -((s.get("volume") or 0.0)))
        ]

        return ({
            "status": "ok", "category": category,
            "label": cat["label"],
            "session": session_date or None,
            "cards": cards,
            "listing": {"rows": listing_rows, "total": len(listing_rows)},
            "note": _EOD_NOTE,
        }, True)   # [v2.2.0.10] snapshot_ok — section() memoizes

    # ── [v2.2.1.0] the Extra family (the non-common instruments) ─────────
    _EXTRA_SUBS: dict[str, dict[str, Any]] = {
        "stock_futures": {"label": "📈 Stock Future", "ctgy": "STOCK FUTURE",
                          "sgmt": None},
        "receipts": {"label": "🧾 Receipts", "ctgy": "RECEIPT", "sgmt": None},
        "rights": {"label": "⚖️ Rights", "ctgy": "RIGHT", "sgmt": None},
        "warrants": {"label": "🎟️ Warrants", "ctgy": "WARRANT", "sgmt": None},
        "block_trading": {"label": "🧊 Block Trading", "ctgy": "BLOCK",
                          "sgmt": "BLOCK"},
        # [WebUI v2.2.1.4] THE USER'S ASK ("you didnt add after and term
        # like the other extras") — the two v2.2.1.3 company-Extra reads
        # join the Tickers Extra family: 🧮 Termo (derivatives.db —
        # EQUITY FORWARD open positions, market-wide) and 🌙 After Hours
        # (after_hours.db — the post-market session's prints). These do
        # NOT live in the instruments catalog (a PETR4T symbol never
        # rides InstrumentsConsolidated), so they carry a "src" marker
        # and route to their own dedicated readers below.
        "termo": {"label": "🧮 Termo", "ctgy": None, "sgmt": None,
                  "src": "derivatives"},
        "after_hours": {"label": "🌙 After Hours", "ctgy": None, "sgmt": None,
                        "src": "after_hours"},
        # [1.0.0.10] THE USER'S ASK ("lets add 🎛️ Opções here as well
        # just before emprestimo on the subtab") — the market-wide
        # options pane (derivatives.db's EQUITY CALL/PUT positions
        # aggregated per underlying) and the 🤝 Empréstimos pane
        # (lending.db — the BDI chapter, market-wide) join the family;
        # Opções sits JUST BEFORE Empréstimos on the pill bar.
        "options": {"label": "🎛️ Opções", "ctgy": None, "sgmt": None,
                    "src": "options"},
        "lending": {"label": "🤝 Empréstimos", "ctgy": None, "sgmt": None,
                    "src": "lending"},
        # [1.0.0.65] 💵 PREÇO — THE MARKET COMPOSITE (the user's ask:
        # "add new subtab - Preço - add emote as well … you will
        # average by Free float, composite from …/TPIS3/preco/
        # fibonacci from all the companies"): one free-float-weighted
        # price series built from EVERY listed company's main class
        # (cotahist closes), the fibonacci pane's own 4/12/52-week
        # sub-subtabs reading Cotação + LOW/HIGH (período) + M 20 +
        # M 200. "nobadge": the pill count is answered ONLY by the
        # pane's own payload (the companies in the composite) — the
        # count is not a cheap catalog read, so the other pills'
        # renders leave it empty instead of painting a fake 0 (the
        # v2.2.1.11 "pills paint 0" class).
        "preco": {"label": "💵 Preço", "ctgy": None, "sgmt": None,
                  "src": "preco", "nobadge": True},
    }

    def _extra_catalog_counts(self, conn: Any) -> dict[str, int]:
        """[v2.2.1.11] THE FIVE CATALOG COUNTS — ONE shared pass
        (openai's dedup review twin + the user's report: "isnt
        displaying the correct number of entries after the tab name,
        its not 0 on those"). The badge must agree with the table the
        pill opens: the SAME composite GROUP BY (TckrSymb, SgmtNm,
        MktNm — a ticker listed in two segments keeps BOTH honest
        listings) and the SAME five-bucket classification both the
        catalog branch and the source-DB branch (🧮 Termo · 🌙 After
        Hours) read, so the pill bar never paints 0 on a sub that
        owns rows.

        [v2.2.1.12] openai 2 — THE CATEGORY-DETERMINISTIC READ: the
        old pass SELECTed SctyCtgyNm over a GROUP BY that did NOT
        include it, so SQLite answered an ARBITRARY category among a
        composite's duplicate snapshots (a RIGHT row whose other
        snapshot carries WARRANT answered whichever SQLite picked —
        the badge and the table could disagree). The grouping now
        includes the category: every DISTINCT (composite, category)
        pair is its own deterministic row, each bucket counts the
        SET of composite keys any of its rows satisfy — exactly what
        the table's WHERE-predicate listing shows.

        [v2.2.1.12] openai 5 + deepseek 3 — THE MEMO: the counts are a
        full ~169k-row catalog GROUP BY, and EVERY src-sub load
        (🧮 Termo · 🌙 After Hours) re-ran it; the pass is memoized on
        the instruments DB's own (mtime, size) signature — a sync that
        replaces the DB busts the memo, every other load reuses it.

        [v2.2.1.13] THE DEEPSEEK ROUND (on v2.2.1.12): ① the
        empty-signature state (a missing/unstat-able instruments DB)
        memoizes TOO — the fail-open zeros never re-pay the failing
        PRAGMA/SELECT per src-sub load (a DB that appears later
        carries a real (mtime, size) and busts it); ② the scan pushed
        INTO SQLite — five COUNT(DISTINCT composite) CASE columns
        answer in ONE pass over the raw table (the old read fetched
        every grouped row and Python-filtered ~169k of them — the
        memo covers the steady state, the first load after a sync paid
        the whole fetch); ③ the bucket PREDICATES ride the ONE
        vocabulary the table's own listing reads (extra.py's
        _EXTRA_BUCKETS — import-at-call, the lazy pattern this module
        already rides) — the badge and the listing can never drift;
        ④ the memo owns the snapshot memo's own prune cap (roots are
        one in production, one per test in the suite — never
        unbounded).
        """
        # only the FIVE catalog subs — the two source-DB counts
        # (termo · after_hours) are answered by their own DBs
        # (_extra_src_counts) and must survive this update.
        counts = {k: 0 for k in self._EXTRA_SUBS
                  if not self._EXTRA_SUBS[k].get("src")}
        root = _data_root_key()
        sig: tuple = ()
        # [1.0.0.52 → 1.0.0.53] THE SIGNATURE'S OWN THREE LEGS (openai's
        # P2 + P3 + z.ai's F-2 on the 52 reviews): the 52 twin rode
        # the IN-PROCESS events generation — a sync from ANOTHER
        # process (mcp_server.py, a CLI run — doors this repo ships)
        # never bumped it, so direct-write external mode served the
        # counts forever-stale until THIS process finished a sync;
        # and it bumped on EVERY finished sync, so an unrelated
        # DFP/CAD/DDM landing rebuilt the catalog pass for nothing.
        # ONE signature builder owns the story now — the resolved
        # path + the wal-aware file twin + the instruments catalog's
        # own server stamp (external mode only): see
        # _extra_maps_signature (the counts memo keeps its per-root
        # entry on top, the belt the v2.2.1.12 round already owned).
        sig = self._extra_maps_signature()
        hit = self._counts_memo.get(root)
        # [v2.2.1.13] deepseek 2 — the empty signature IS a state: the
        # match rides the comparison alone (no `and sig`), so a missing
        # catalog memoizes its zeros instead of re-running the failing
        # pass on every src-sub load.
        if hit is not None and hit[0] == sig:
            return dict(hit[1])
        ok = False
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments)").fetchall()}
            grp_cols = [c for c in ("TckrSymb", "SgmtNm", "MktNm")
                        if c in avail] or ["TckrSymb"]
            # [v2.2.1.14] openai 3 — NULL-SAFE GROUPED SUBQUERIES: the old
            # pass counted COUNT(DISTINCT CASE WHEN … THEN
            # TckrSymb || '|' || SgmtNm || '|' || MktNm END) — the '||'
            # concatenation is SQL NULL whenever ANY grouped column is
            # NULL, so a row with a NULL SgmtNm/MktNm VANISHED from the
            # badge while the table's own GROUP BY kept its group (the
            # badge could undercount the table it opens). Each bucket now
            # counts COUNT(*) over SELECT DISTINCT <the same grouped
            # columns> — SELECT DISTINCT and GROUP BY share ONE NULL
            # semantics (NULLs equal NULLs), so the badge == the table's
            # row count BY CONSTRUCTION, NULL composites included.
            from webui.services.extra.extra import _EXTRA_BUCKETS as _buckets
            bkt = {b["id"]: b for b in _buckets}
            has_ctgy = "SctyCtgyNm" in avail
            grp = ", ".join(grp_cols)
            # [v2.2.1.15] deepseek 3 — THE ONE-SCAN FORM: the v2.2.1.14
            # NULL-safe rewrite answered five SCALAR subqueries, each
            # its own scan+sort of the ~169k-row table (five full
            # passes on the first load after every sync — the memo
            # covers the steady state only). The five buckets now ride
            # ONE scan as COUNT(DISTINCT CASE WHEN <bucket predicate>
            # THEN <null-safe composite key> END): CASE's implicit ELSE
            # NULL drops the non-matching rows (COUNT skips NULLs).
            # [v2.2.1.16] openai 7 — THE COMPOSITE IS INJECTIVE now: the
            # v2.2.1.15 COALESCE(char(1)) || '|' || … encoding collapsed
            # two different tuples whenever a real value carried the
            # '|' separator, and a real char(1) value was indistinguishable
            # from the NULL sentinel (impossible in today's B3 vocabulary,
            # but the schema never promised it). Each field now rides a
            # TAG + ESCAPE encoding — 'N' for a NULL, 'S' + the value with
            # every '|' doubled — joined by single '|': the decoder is
            # deterministic (a '|' inside a value always arrives doubled;
            # a lone '|' is always the delimiter), so DISTINCT counts
            # exactly the distinct tuples and the badge == the table BY
            # CONSTRUCTION holds for EVERY vocabulary, B3's or not.
            ns_key = " || '|' || ".join(
                f"CASE WHEN {c} IS NULL THEN 'N' "
                f"ELSE 'S' || REPLACE({c}, '|', '||') END"
                for c in grp_cols)
            exprs: list[str] = []
            params: list[str] = []
            for k in counts:
                b = bkt.get(k)
                ctgy = str(b.get("ctgy_like") or "").strip().upper() \
                    if b is not None else ""
                sgmt = str(b.get("sgmt_like") or "").strip().upper() \
                    if b is not None else ""
                conds: list[str] = []
                # [v2.2.1.14] the predicates ride the table listing's OWN
                # forms (bare LIKE — SQLite's LIKE is ASCII-case-blind, so
                # the UPPER() twin matched the same rows; the join rule
                # mirrors the listing's: OR when BOTH ride, else AND).
                if ctgy and has_ctgy:
                    conds.append("SctyCtgyNm LIKE ?")
                    params.append(f"%{ctgy}%")
                if sgmt and "SgmtNm" in grp_cols:
                    conds.append("SgmtNm LIKE ?")
                    params.append(f"%{sgmt}%")
                if not conds:
                    exprs.append("0")
                    continue
                joined = (" OR ".join(conds) if (ctgy and sgmt)
                         else " AND ".join(conds))
                exprs.append(
                    "COUNT(DISTINCT CASE WHEN " + joined
                    + " THEN " + ns_key + " END)")
            row = conn.execute(
                "SELECT " + ", ".join(exprs) + " FROM instruments",
                params).fetchone()
            if row is not None:
                for _k, _v in zip(counts, row):
                    counts[_k] = int(_v or 0)
            # [1.0.0.62] THE FUTURES CHAPTER'S OWN COUNT — the equities
            # scan can never count a stock future (the BDI split the
            # catalog; the futures live in instruments_derivatives — see
            # _futures_chapter_rows), so the badge painted 0 over a
            # chapter full of rows. The derivatives count OVERRIDES the
            # equities scan's stock_futures bucket when the chapter
            # answers (a missing chapter keeps the equities number — a
            # legacy consolidated instruments table still owns its
            # futures there).
            try:
                _fut_n = TickersService._futures_chapter_count()
                if _fut_n is not None:
                    counts["stock_futures"] = _fut_n
            except Exception:
                pass
            ok = True
        except Exception:
            ok = False
        # only a SUCCEEDED pass memoizes (a transient lock/PRAGMA
        # failure answers its zeros without caching them under a
        # healthy signature — the next load retries).
        if ok:
            self._counts_memo[root] = (sig, dict(counts))
            # [v2.2.1.13] deepseek 9 — the snapshot memo's own prune
            # cap, mirrored: never unbounded across roots.
            if len(self._counts_memo) > 64:
                self._counts_memo = dict(
                    list(self._counts_memo.items())[-64:])
        return counts

    @staticmethod
    def _futures_chapter_rows() -> list[dict[str, Any]] | None:
        """[1.0.0.62] THE DERIVATIVES CHAPTER'S OWN MARKET READ — the
        1.0.0.23 company fix's market twin. The BDI split the
        instrument catalog in two (InstrumentsEquities → the
        ``instruments`` table · InstrumentsDerivatives →
        ``instruments_derivatives``), and the stock futures LIVE in
        the derivatives chapter — the market-wide 📈 Stock Future tab
        kept reading the equities half and answered "Nenhum stock
        futures no catálogo" over a derivatives chapter full of rows
        (the user's report; the test fixtures kept passing because
        they seeded the LEGACY consolidated shape).

        Returns the chapter's STOCK FUTURE rows in the market tab's
        own row vocabulary (dicts keyed by the probed columns, the
        date fields normalized [:10] — the derivatives chapter
        carries full timestamps), or ``None`` when the chapter is
        missing/unreadable (a legacy consolidated instruments table
        keeps the equities fallback — never a regression on a vintage
        DB). An existing chapter with zero futures answers ``[]``
        (the honest empty).
        """
        try:
            conn = _instruments_connect("instruments_derivatives",
                                        read_only=True)
        except Exception:
            return None
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments_derivatives)").fetchall()}
            if "TckrSymb" not in avail:
                return None
            want = ("TckrSymb", "CrpnNm", "UndrlygTckrSymb1", "Asst",
                    "AsstDesc", "ISIN", "SctyCtgyNm", "SgmtNm", "MktNm",
                    "ExrcPric", "XprtnDt", "OptnStyle", "OptnTp",
                    "TradgStartDt", "TradgEndDt", "XprtnCd")
            cols = [c for c in want if c in avail]
            raw = conn.execute(
                "SELECT " + ", ".join(cols) + " FROM instruments_derivatives"
                " WHERE SctyCtgyNm LIKE ? ORDER BY TckrSymb",
                ("%STOCK FUTURE%",)).fetchall()
            # the same composite first-seen dedup the equities read
            # rides (a ticker listed in two segments keeps BOTH honest
            # listings; an identical duplicate collapses)
            gi = [i for i, c in enumerate(cols)
                  if c in ("TckrSymb", "SgmtNm", "MktNm")]
            seen: set[tuple] = set()
            out: list[dict[str, Any]] = []
            for r in raw:
                k = tuple(r[i] for i in gi)
                if k in seen:
                    continue
                seen.add(k)
                d = dict(zip(cols, r))
                # the derivatives chapter's full timestamps read the
                # plain date (the same substr([:10]) normalization
                # every B3 date read rides — the market table's own
                # dd/mm/yyyy conversion expects the plain date)
                for c in ("XprtnDt", "TradgStartDt", "TradgEndDt"):
                    if d.get(c):
                        d[c] = str(d[c])[:10]
                out.append(d)
            return out
        except Exception:
            return None
        finally:
            try:
                conn.close()
            except Exception:
                pass

    @staticmethod
    def _futures_chapter_count() -> int | None:
        """[1.0.0.62] The pill badge's futures count — the derivatives
        chapter's own DISTINCT composite count (the same (TckrSymb,
        SgmtNm, MktNm) triple the equities buckets count, applied to
        the chapter that actually carries the futures). ``None`` keeps
        the equities scan's number (the missing-chapter legacy path).
        """
        try:
            conn = _instruments_connect("instruments_derivatives",
                                        read_only=True)
        except Exception:
            return None
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments_derivatives)").fetchall()}
            if "TckrSymb" not in avail or "SctyCtgyNm" not in avail:
                return None
            grp_cols = [c for c in ("TckrSymb", "SgmtNm", "MktNm")
                        if c in avail]
            ns_key = " || '|' || ".join(
                f"CASE WHEN {c} IS NULL THEN 'N' "
                f"ELSE 'S' || REPLACE({c}, '|', '||') END"
                for c in grp_cols)
            row = conn.execute(
                "SELECT COUNT(DISTINCT " + ns_key + ")"
                " FROM instruments_derivatives"
                " WHERE SctyCtgyNm LIKE ?", ("%STOCK FUTURE%",)).fetchone()
            return int(row[0] or 0) if row is not None else None
        except Exception:
            return None
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def extra_section(self, sub: str = "") -> dict[str, Any]:
        """[v2.2.1.0] The 🏷️ Ticker page's Extra family — one subtab per
        non-common category (the user's ask: "make an Extra subtab in
        🏷️Tickers just to show if any company has atm has STOCK FUTURE,
        RECEIPTS, RIGHTS, WARRANT and Block Trading create subtab for
        each and display relevant info for each").

        [v2.2.1.1] THE REAL-DATA PASS (the user's report: "got you real
        exemples from tickers and companies … some of the data seems
        doubled, some data missing"): the rows now ride the SAME
        shared reads the company Extra tab owns (webui/services/
        extra.py — one home): the deduplicated catalog (GROUP BY
        TckrSymb — the B3 instruments CSV is a full daily snapshot and
        the old counts read every instrument 2×/3×), the PROBED
        columns (ISIN · Asst · TradgStartDt · TradgEndDt — the user's
        own listing), the ativo-objeto with the Asst fallback (the
        futures carry their underlying there), the company-name
        fallback for the futures' empty CrpnNm, the trades.db daily
        market read (Último · Osc. % · Vol. R$) and the vocabulary
        color pills (Segmento · Mercado · ISIN). Custom payload — the
        pane's own renderer (initTickerPage's Extra pane), not the
        generic section contract.
        """
        from webui.services.extra.extra import (
            _FUT_SHAPE, _iso2br, _money_br, _norm_root, _root_color,
            _trading_end, _trading_start, _trades_latest,
            _underlying_of,
        )
        # [1.0.0.19] THE REGISTRY CONSULT — the instrument-family
        # registry routes FIRST (the one home: a family that lands in
        # webui/services/mercado/instrument_families.py answers HERE with its
        # own meta — label, ctgy/sgmt predicate, src marker — no
        # per-page improvisation); the local _EXTRA_SUBS stays the
        # safety net (a sub the page knows that the registry has not
        # met keeps today's behavior), and the honest default is the
        # same stock_futures fail-open as before. The registry's NINE
        # metas are the local literals (the consistency pin in
        # test_instrument_families.py — no drift by construction).
        from webui.services.mercado.instrument_families import \
            resolve_ticker_extra_sub as _resolve_sub
        # [1.0.0.19] THE PAPER SUFFIX — the 🌙 After Hours sub's own
        # per-paper deep link (?sub=after_hours:PETR4): the BASE rides
        # the registry consult unchanged (the payload's own "sub" stays
        # the bare id — the client's dispatch gate and the pill bar
        # never learn the suffix), and the :PAPER suffix picks the
        # pane's per-paper "depois do pregão" reading. Any other sub
        # silently drops the suffix (the paper read is after_hours's
        # own door).
        base, _sep, paper = sub.partition(":")
        sub_id, meta = _resolve_sub(base, self._EXTRA_SUBS)
        paper = paper.strip().upper()[:12]
        # [1.0.0.65] 💵 PREÇO'S OWN SUFFIX — the 4/12/52-week sub-sub
        # (?sub=preco:4 · preco:12 · preco:52): the same partition the
        # 🌙 after-hours per-paper deep link rides (the base stays the
        # payload's "sub"; the pane reads the window). An invalid or
        # missing window reads 4 (the first sub-subtab).
        win = 4
        if sub_id == "preco" and paper.isdigit() and int(paper) in (4, 12, 52):
            win = int(paper)
        # [1.0.0.65] the counts bar carries the resolved sub's own key
        # too (a registry-only sub the local table has not met still
        # paints its own pill — the never-raise contract). The 💵 preco
        # sub is "nobadge" — its count is the composite's own company
        # count, answered only by the pane's payload (never a fake 0).
        _counts0: dict[str, Any] = {
            k: 0 for k in self._EXTRA_SUBS
            if not self._EXTRA_SUBS[k].get("nobadge")}
        _counts0.setdefault(sub_id, 0)
        if self._EXTRA_SUBS.get(sub_id, {}).get("nobadge"):
            _counts0.pop(sub_id, None)
        out: dict[str, Any] = {"status": "ok", "sub": sub_id,
                               "label": meta["label"], "rows": [],
                               "total": 0, "companies": 0, "shown": 0,
                               "counts": _counts0}
        # [WebUI v2.2.1.4] the SOURCE-DB subs (termo · after_hours) do
        # not need the instruments catalog to ANSWER — the counts come
        # from their own DBs, and a missing catalog just leaves the
        # Empresa column name-less (the rows still render). The catalog
        # subs keep the fail-closed not_synced read.
        # [v2.2.1.11] THE FIVE CATALOG COUNTS RIDE THE SRC SUBS TOO
        # (the user's report on /ticker/extra: "Stock Future 0 ·
        # Receipts 0 · Rights 0 …" while viewing 🧮 Termo) — the src
        # branch used to answer only its own two counts, so the five
        # catalog pills painted 0 on the very bar that owns them; ONE
        # shared pass now answers all seven (a missing catalog keeps
        # the fail-open 0 contract).
        if meta.get("src"):
            try:
                conn = _instruments_connect("instruments", read_only=True)
            except Exception:
                conn = None
            try:
                name_by_root: dict[str, str] = {}
                mains_by_root: dict[str, list[str]] = {}
                cls_vocab: dict[str, dict[str, str]] = {}
                # [v2.2.1.11] the SOURCE-DB counts answer FIRST and
                # ALWAYS (they never need the catalog — the user's
                # "🧮 Termo 0" twin of the five-zero report: a missing
                # catalog must not zero its own DB's badge); the five
                # catalog counts ride the shared pass only when the
                # catalog answers.
                out["counts"].update(self._extra_src_counts())
                if conn is not None:
                    out["counts"].update(
                        self._extra_catalog_counts(conn))
                    # [1.0.0.52] THE MEMOIZED MAP BUNDLE — the three
                    # builders read the catalog through ONE memoized
                    # snapshot now (the external-DB round: switching
                    # between the seven Extra subtabs re-built every
                    # map from the ~169k-row catalog each time).
                    _maps = self._extra_maps_snapshot(conn)
                    name_by_root = _maps["name"]
                    mains_by_root = _maps["mains"]
                    # [v2.2.1.9] the CLASS VOCAB map — the termo table's
                    # Categoria/Mercado columns read each class symbol's
                    # own instruments row (PETR4T → PETR4's SctyCtgyNm/
                    # MktNm; a termo symbol never rides the catalog).
                    cls_vocab = _maps["cls"]
                if meta["src"] == "derivatives":
                    self._extra_termo_rows(out, name_by_root, mains_by_root,
                                           cls_vocab)
                elif meta["src"] == "options":
                    # [1.0.0.10] 🎛️ Opções — the market-wide options
                    # pane (one row per UNDERLYING: the day's series
                    # count + the CALL/PUT open interest totals).
                    self._extra_options_rows(out, name_by_root,
                                             mains_by_root)
                elif meta["src"] == "lending":
                    # [1.0.0.10] 🤝 Empréstimos — the market-wide
                    # lending pane (lending.db's per-ticker Total rows:
                    # the lent quantity + the financial balance).
                    self._extra_lending_rows(out, name_by_root,
                                             mains_by_root)
                elif meta["src"] == "preco":
                    # [1.0.0.65] 💵 Preço — the free-float market
                    # composite (cotahist closes × CVM FRE free float,
                    # the 4/12/52-week sub-subtabs).
                    self._extra_preco_rows(out, win)
                elif paper and meta["src"] == "after_hours":
                    # [1.0.0.19] THE PER-PAPER READ — the "depois do
                    # pregão" reading of ONE paper (the :PAPER deep
                    # link); the market-wide table above answers the
                    # bare sub.
                    self._extra_after_hours_paper_rows(out, paper)
                else:
                    self._extra_after_hours_rows(out, name_by_root,
                                                mains_by_root)
                if out.get("paper"):
                    # [1.0.0.19] the paper read owns its own header
                    # counts — N sessions of ONE paper (the market
                    # badge stays the pill bar's own).
                    out["total"] = out["shown"] = len(out["rows"])
                    out["companies"] = 1 if out["rows"] else 0
                else:
                    # [1.0.0.65] the 💵 preco pane owns its own header
                    # numbers (the composite's COMPANY count, set by
                    # the builder — its "rows" are the reads table,
                    # not instrument rows, so the generic registro/
                    # empresa counts would answer 7/1 instead of n/n)
                    if meta["src"] != "preco":
                        out["total"] = out["counts"].get(
                            sub_id, 0) or len(out["rows"])
                        out["shown"] = len(out["rows"])
                        out["companies"] = len(
                            {(r.get("name") or r.get("ticker"))
                             for r in out["rows"]})
                out["quoted"] = out["shown"]
                return out
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
        try:
            conn = _instruments_connect("instruments", read_only=True)
        except FileNotFoundError:
            out["status"] = "not_synced"
            out["error"] = _INSTRUMENTS_ERR
            return out
        except Exception as e:
            out["status"] = "error"
            out["error"] = f"Instrumentos indisponíveis — {e}."
            return out
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments)").fetchall()}
            want = ("TckrSymb", "CrpnNm", "UndrlygTckrSymb1", "Asst",
                    "ISIN", "SctyCtgyNm", "SgmtNm", "MktNm", "ExrcPric",
                    "XprtnDt", "OptnStyle", "OptnTp", "TradgStartDt",
                    "TradgEndDt")
            cols = [c for c in want if c in avail] or \
                ["TckrSymb", "SctyCtgyNm", "SgmtNm", "MktNm"]

            # [v2.2.1.1] THE FIVE COUNTS IN ONE DEDUPLICATED PASS —
            # GROUP BY TckrSymb collapses the full-snapshot catalog's
            # duplicate rows first (the old COUNT(*) read every daily
            # insert; the user's "500 instrumentos" was the LIMIT
            # riding the inflation), then one Python classification
            # answers all five pill badges (openai: no five scans).
            # [v2.2.1.2] THE COMPOSITE GROUP KEY (openai #1/#8) —
            # TckrSymb + SgmtNm + MktNm: a ticker carrying two
            # segment/market rows keeps BOTH honest listings while
            # identical duplicates still collapse (GROUP BY TckrSymb
            # alone let SQLite pick arbitrary metadata).
            # [v2.2.1.11] the pass rides the ONE shared helper
            # (_extra_catalog_counts) — the same counts the source-DB
            # subs answer on their own pill bar.
            out["counts"].update(self._extra_catalog_counts(conn))
            # [WebUI v2.2.1.4] the two SOURCE-DATABASE counts join the
            # pill bar (termo/after_hours never ride the instruments
            # catalog — their own DBs answer; fail-open 0 like every
            # other Extra read).
            out["counts"].update(self._extra_src_counts())
            out["total"] = out["counts"].get(sub_id, 0)

            # [1.0.0.52] THE MEMOIZED MAP BUNDLE — the catalog branch's
            # own reads go through the same snapshot the source-DB subs
            # ride (one build, every subtab reuses).
            _maps = self._extra_maps_snapshot(conn)

            # [v2.2.1.2] the row read's own COMPOSITE GROUP KEY (the
            # same TckrSymb+SgmtNm+MktNm triple the shared counts
            # helper rides — one deduplicated listing set everywhere).
            grp_cols = [c for c in ("TckrSymb", "SgmtNm", "MktNm")
                        if c in avail] or ["TckrSymb"]
            grp = ", ".join(grp_cols)

            # the company-name map — the futures rows carry an EMPTY
            # CrpnNm (the user's "Empresa —" report): every named row of
            # the deduplicated catalog lends its name to the issuer's
            # root (PETR4 → PETR → PETROLEO BRASILEIRO…).
            # [v2.2.1.5] openai 3.1 — the SHARED builder (the early
            # source-DB block and this catalog branch read the same
            # maps now; the local third copy is gone).
            # [1.0.0.52] the maps ride the memoized snapshot.
            name_by_root = _maps["name"]

            # [v2.2.1.2] THE MAIN-TICKER MAP (the user's ask: "after
            # Empresa we should try to link to the real company MAIN
            # Ticker not just the TckrSymb for that security — for
            # ABEVO its ABEV3, for ITUB its ITUB3 and ITUB4, for KLBNI
            # its KLBN3, KLBN4 and KLBN11") — one pass over the
            # share-like universe builds issuer-root → the company's
            # own listed tickers (ON/PN/UNIT/FUNDS/BDR, ordered by the
            # numeric suffix: 3, 4, 11 …; ABCB10F-style suffixed rows
            # are NOT mains, a rights BBDC1 is NOT a main).
            mains_by_root = _maps["mains"]

            # [WebUI v2.2.1.4] NOTE — the SOURCE-DB subs (termo ·
            # after_hours) returned EARLY above (their own readers,
            # market-wide); only the catalog subs reach this point.

            # [1.0.0.62] THE FUTURES CHAPTER FIRST — the market-wide 📈
            # Stock Future tab read the EQUITIES catalog since birth,
            # but the BDI split the catalog in two and the futures
            # LIVE in instruments_derivatives (the 1.0.0.23 company
            # fix's own lesson: "the equities half answers no future at
            # all"). The tab answered "Nenhum stock futures no catálogo"
            # over a derivatives chapter full of rows (the user's
            # report). The derivatives read owns the sub; a MISSING
            # chapter (a legacy consolidated instruments table that
            # still carries futures) keeps the equities read below —
            # never a regression on a vintage DB.
            _fut_rows: list[dict[str, Any]] | None = None
            if sub_id == "stock_futures":
                _fut_rows = self._futures_chapter_rows()
            if _fut_rows is not None:
                rows_d = _fut_rows
            else:
                # the CURRENT sub's rows — the same WHERE the
                # classification owns (block trading OR, the others AND
                # the category), deduplicated by TckrSymb, the fallback
                # name resolved after
                ctgy = str(meta["ctgy"] or "").strip().upper()
                sgmt = str(meta["sgmt"] or "").strip().upper()
                conds: list[str] = []
                params: list[Any] = []
                if ctgy:
                    conds.append("SctyCtgyNm LIKE ?")
                    params.append(f"%{ctgy}%")
                if sgmt:
                    conds.append("SgmtNm LIKE ?")
                    params.append(f"%{sgmt}%")
                or_mode = bool(ctgy and sgmt)   # block trading rides OR
                wsql = (" WHERE " + (" OR ".join(conds) if or_mode
                                     else " AND ".join(conds))) if conds else ""
                # [1.0.0.61] THE PG-PORTABLE DEDUP — the .59/.60 rounds'
                # own class (cotahist's bare-column GROUP BY, the user's
                # shared-db log): SQLite tolerates a bare column over a
                # GROUP BY, PostgreSQL refuses ("column
                # instruments.crpnnm must appear in the GROUP BY clause" —
                # the user's own log, the four Extra catalog subs dead in
                # external mode). The composite listing collapse now rides
                # ORDER BY RptDt DESC + a Python first-seen walk: the
                # NEWEST snapshot's row owns the listing (the old GROUP BY
                # picked an arbitrary snapshot — never a contract), every
                # composite (TckrSymb, SgmtNm, MktNm) survives exactly
                # once, both engines agree on the same set.
                _order = (" ORDER BY RptDt DESC" if "RptDt" in avail else "")
                raw = conn.execute(
                    "SELECT " + ", ".join(cols) + " FROM instruments" + wsql
                    + _order, params).fetchall()
                _gi = [i for i, c in enumerate(cols) if c in set(grp_cols)]
                if _gi:
                    _seen: set[tuple] = set()
                    _dedup: list[Any] = []
                    for _r in raw:
                        _k = tuple(_r[i] for i in _gi)
                        if _k in _seen:
                            continue
                        _seen.add(_k)
                        _dedup.append(_r)
                    raw = _dedup
                rows_d = [dict(zip(cols, r)) for r in raw]

            def _issuer_root(d: dict) -> str:
                """The row's ISSUER root — a stock-future's own shape
                (ABEVOQ26 → ABEV — the class letter sits before the
                month code, so a plain strip would keep ABEVO), else
                the underlying's/Asst's/ticker's own root."""
                tk = str(d.get("TckrSymb") or "").strip().upper()
                if tk and _FUT_SHAPE.match(tk):
                    return tk[:-4]
                und = str(d.get("UndrlygTckrSymb1") or "").strip() or \
                    str(d.get("Asst") or "").strip()
                root = _norm_root(und) if und else ""
                if root in name_by_root or root in mains_by_root:
                    return root
                return root or _norm_root(tk)

            def _issuer_name(d: dict, root: str) -> str:
                nm = str(d.get("CrpnNm") or "").strip()
                if nm:
                    return nm
                return name_by_root.get(root, "")

            # [v2.2.1.1] the daily market read — ONE trades.db pass for
            # the whole table (the user's tip: the futures' trading data
            # lives in trades.db — MinPric/MaxPric/TradAvrgPric/
            # LastPric/OscnPctg/RefPric/TradQty/FinInstrmQty/NtlFinVol);
            # [1.0.0.62] rows_d already rides whichever branch built it
            # (the derivatives chapter's dicts or the equities walk).
            trades = _trades_latest(
                [str(d.get("TckrSymb") or "") for d in rows_d])

            companies: set[str] = set()
            out_rows = []
            for d in rows_d:
                root = _issuer_root(d)
                name = _issuer_name(d, root)
                tk = str(d.get("TckrSymb") or "—")
                companies.add(name or tk)
                tr = trades.get(tk) or {}
                last, osc = tr.get("last"), tr.get("osc")
                xpr = str(d.get("XprtnDt") or "").strip()
                if len(xpr) == 10 and xpr[4] == "-" and xpr[7] == "-":
                    xpr = xpr[8:10] + "/" + xpr[5:7] + "/" + xpr[:4]
                # [v2.2.1.2] the MAIN tickers of this row's issuer —
                # ABEVOQ26's Empresa links ABEV3 (the user's own
                # examples: ITUB → ITUB3+ITUB4 · KLBNI → KLBN3/4/11);
                # a BDR's main is its own 3x ticker (AURA → AURA33).
                mains = mains_by_root.get(root) or []
                # [v2.2.1.2] the session read — the pregão date + the
                # block-lot's via provenance ride the payload (the
                # client tooltips them: a stale trades.db must not
                # read as today, a lot's borrowed quote must not read
                # as its own negócio).
                ses_d = str(tr.get("_d") or "")[:10]
                out_rows.append({
                    "ticker": tk,
                    "name": name or "—",
                    "ctgy": d.get("SctyCtgyNm") or "—",
                    "sgmt": d.get("SgmtNm") or "—",
                    "mkt": d.get("MktNm") or "—",
                    # Ativo-objeto — UndrlygTckrSymb1 with the Asst
                    # fallback (the futures carry the underlying on Asst).
                    # [1.0.0.62] _underlying_of rides FIRST (the company
                    # read's own rule): the derivatives chapter's futures
                    # carry Asst as an ASSET code (PETRP — not a share),
                    # and the desc's own ticker token ('Contrato Futuro
                    # de PETR4') names the real share.
                    "underlying": (
                        _underlying_of(d, root)
                        or str(d.get("UndrlygTckrSymb1") or "").strip()
                        or str(d.get("Asst") or "").strip()
                        or "—"),
                    # [1.0.0.69] THE ATIVO-OBJETO TICKER COLORS (the
                    # user's ask: "add ticker color scheme to column
                    # ativo-objeto") — the underlying is a share CLASS
                    # (PETR4), so the SAME suffix palette the Ticker
                    # column rides paints it (3 ON · 4 PN · 11 unit;
                    # a non-share underlying reads no color and the
                    # client renders it plain).
                    "underlying_color": _suffix_color(
                        _underlying_of(d, root)
                        or str(d.get("UndrlygTckrSymb1") or "").strip()
                        or ""),
                    "exercise": _money_br(d.get("ExrcPric")),
                    "expiry": xpr or "—",
                    "opt_style": d.get("OptnStyle") or "—",
                    "opt_type": d.get("OptnTp") or "—",
                    "isin": str(d.get("ISIN") or "").strip() or "—",
                    "ctgy_color": _ctgy_color(d.get("SctyCtgyNm")),
                    # [v2.2.1.2] NEGOCIAÇÃO SPLIT (the user's ask: "split
                    # Negociação into start and end columns instead of
                    # both in negociação") — Início/Fim on their own, the
                    # 31/12/9999 sentinel wearing the honest '—'.
                    "trading_start": _trading_start(d),
                    "trading_end": _trading_end(d),
                    # the trades.db daily read
                    "last_br": (fmt_num(last, decimals=2)
                                if last is not None else "—"),
                    "osc_br": (fmt_num(osc, decimals=2) + "%"
                               if osc is not None else "—"),
                    "osc_dir": (1 if (osc or 0) > 0 else
                                (-1 if (osc or 0) < 0 else 0)),
                    "vol_br": (fmt_num(tr.get("vol"), decimals=0)
                               if tr.get("vol") is not None else "—"),
                    # [v2.2.1.2] the with-quote FILTER'S OWN KEYS (the
                    # user's ask: "i think we should only display if the
                    # entries that has data in Último / Osc. / Vol. (R$)
                    # columns - but also say total of entries") — an OWN
                    # quote counts (a via fallback — the ativo-objeto's
                    # price on a block lot — does NOT: the filter keeps
                    # the honest read).
                    # [v2.2.1.5] openai 5.3 — a direct ticker record
                    # whose EVERY quote field is NULL still counted as
                    # "negotiated" (the dict exists, via is false);
                    # an own quote now requires at least one
                    # meaningful field (last · osc · vol).
                    "has_own_quote": bool(tr) and not tr.get("via") and any(
                        tr.get(k) is not None for k in ("last", "osc", "vol")),
                    "quote_via": bool(tr.get("via")),
                    "session_br": _iso2br(ses_d),
                    # [v2.2.1.1] the vocabulary color pills (the user's
                    # ask: "apply color scheme to Segmento and Mercado /
                    # make new column with ISIN - apply color scheme") —
                    # the same palette homes the Busca pane rides
                    # (skills/_colors/vocab.py — ONE definition).
                    # [v2.2.1.2] THE CALM VARIANTS — isin/ticker paint
                    # ONLY when the vocabulary really owns the value
                    # (the user's report: "solor scheme for Ticker and
                    # ISIN are strange for all extra pages"); the ticker
                    # pill keys the ISSUER ROOT (one hue per family).
                    "sgmt_color": _sgmt_color(d.get("SgmtNm")),
                    "mkt_color": _mkt_color(d.get("MktNm")),
                    "isin_color": _isin_color(d.get("ISIN")
                                              if str(d.get("ISIN") or
                                                     "").strip() else None),
                    "root_color": _root_color(tk),
                    # [v2.2.1.9] THE FAMILY HUE — the user's per-sub
                    # rules: futures paint the month-shade ramp of
                    # orange, receipts/rights/warrants/block paint the
                    # family hue (an F-suffixed symbol paints the F
                    # VARIANT — the shade SURPASSES the global odd-lot
                    # rule); None → the renderer keeps the root hue.
                    "ticker_color": _family_color(tk, sub_id),
                    "mains": mains,
                    # the price-range palette on the MAIN price (the
                    # same {pill, text, range} the Ações Última rides)
                    "last_pill": _pill(last),
                })
            # company order (the fallback name included), then ticker
            out_rows.sort(key=lambda r: (str(r["name"]), str(r["ticker"])))
            SHOWN_CAP = 500
            out["rows"] = out_rows[:SHOWN_CAP]
            out["shown"] = len(out["rows"])
            out["companies"] = len(companies)
            # [v2.2.1.2] the quoted count rides the payload (the
            # client's own filter badge: "N com negócio de M")
            out["quoted"] = sum(1 for r in out["rows"]
                                if r.get("has_own_quote"))
            return out
        except Exception as e:
            out["status"] = "error"
            out["error"] = f"Instrumentos indisponíveis — {e}."
            return out
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ── [WebUI v2.2.1.4] the SOURCE-DB Extra subs (termo · after hours) ────

    @staticmethod
    def _src_connect(which: str):
        """Open derivatives.db / after_hours.db read-only (None on any
        miss — the fail-open contract every Extra read owns)."""
        try:
            from data_sources.b3.api.catalog import connect as _api_connect
            return _api_connect(which, read_only=True)
        except Exception:
            return None

    @staticmethod
    def _walk_cursor(conn: Any, sql: str, params=()):
        """[1.0.0.65] THE ENGINE-AGNOSTIC STREAM DOOR (openai P2-1 on
        the .64 reviews: the date-batched walks iterate a whole
        history, and iterating ``conn.execute(...)`` was lazy on
        SQLite but a MATERIALIZED LIST on the external PostgreSQL
        adapter — the .64 memory bound was real only in file mode).
        The external adapter's ``stream_execute`` rides a NAMED
        server-side cursor (FETCH pages); the SQLite twin answers the
        plain execute (its rows are already lazy). Params ride only
        when a caller passes them — the sqlite3 twin accepts the
        empty tuple for a placeholder-free SQL."""
        se = getattr(conn, "stream_execute", None)
        if se is not None:
            return se(sql, params or ()) if params else se(sql)
        return conn.execute(sql, params) if params else conn.execute(sql)

    # [v2.2.1.5] THE SHARED MAP BUILDERS (openai 3.1 — the early
    # source-DB block re-inlined a third copy of the name/mains logic;
    # one edit could leave the two paths disagreeing — one vocabulary
    # now, consumed by BOTH the catalog branch and the source-DB subs).
    #
    # [1.0.0.52] THE MAPS MEMO (the external-DB round — the audit's top
    # finding: every Extra subtab render rebuilt the three maps from
    # the catalog, and switching between the seven subs re-paid the
    # whole pass each time; the counts pass was already memoized, the
    # maps were not).
    _maps_memo: dict = {}
    # [1.0.0.53] the instruments catalog's own server-stamp memo —
    # 3s (the same window the proventos events stamp rides): keeps
    # the extra round trip at one per window, never one per call.
    _INSTR_STAMP_MEMO: tuple[float, str] = (0.0, "")

    @staticmethod
    def _instruments_server_stamp() -> str:
        """[1.0.0.53] The newest synced_at the INSTRUMENTS catalog
        carries — the cross-process change signal for the external
        leg of the Extra signatures (z.ai's F-2 on the 52 reviews: the
        52 generation counter was in-process only; a sync from
        mcp_server.py or a CLI run never bumped it). The stamp is
        SCOLED to the catalog itself (openai's P3: the counter busted
        the memos on every unrelated DFP/CAD/DDM landing — the stamp
        moves only when the instruments rows actually changed,
        whatever process wrote them). Best-effort by design: a
        catalog that cannot be read answers "" (the file twin still
        owns the local-file story)."""
        import time as _time
        now = _time.monotonic()
        hit_at, hit = TickersService._INSTR_STAMP_MEMO
        if hit and now - hit_at < 3.0:
            return hit
        stamp = ""
        try:
            conn = _instruments_connect("instruments",
                                         read_only=True)
            try:
                row = conn.execute(
                    "SELECT MAX(synced_at) AS m FROM "
                    "sync_state").fetchone()
                stamp = str(row["m"] if row is not None else "")
            finally:
                conn.close()
        except Exception:
            stamp = ""
        TickersService._INSTR_STAMP_MEMO = (now, stamp)
        return stamp

    @staticmethod
    def _extra_maps_signature() -> tuple:
        """(path, wal-mtime, size, server-stamp-or-None) — the maps
        memo's change signal, owned in ONE place (the counts memo
        rides the same legs). [1.0.0.53] the three review asks, one
        signature:
        · THE RESOLVED PATH (openai's P2): the 52 sig had no root
          identity — a data-root switch to another instruments DB
          with the same (mtime, size) served the PREVIOUS root's
          maps. The path leg is the root identity the section memo
          already carried;
        · THE WAL-AWARE FILE TWIN (mtime, size): a replaced DB busts
          it — and the wal-aware mtime catches a sync whose writes
          still ride the -wal sidecar (the 23/24 rounds' own lesson,
          the shared catalog seam);
        · THE SERVER STAMP, in external mode only (z.ai's F-2):
          MAX(synced_at) over the instruments catalog's own
          sync_state — the cross-process, catalog-scoped signal that
          replaces the 52 in-process generation counter (which
          busted on every unrelated sync AND never saw another
          process's write). File mode answers None — the file twin
          owns that story.
        [1.0.0.63] THE DERIVATIVES-CHAPTER LEG (openai's P2 on the
        62 commit): the futures badge override reads the DERIVATIVES
        chapter but this signature only watched the instruments
        catalog — the badge could stay stale after a derivatives-only
        sync. Today both live in one b3/instruments.db file / one PG
        schema, so both legs move together (z.ai measured it live);
        the explicit chapter leg makes that guarantee independent of
        the shared-file accident — the day the chapter moves to its
        own DB, the signature follows it.
        [1.0.0.69] THE COTAHIST LEG (the Empresa two-source round):
        the name map's second source (corp_name) must bust the memo
        on a cotahist sync — the file twin rides (path, wal-mtime,
        size) exactly like the instruments legs; external mode rides
        cotahist's own server stamp (MAX(synced_at) — cotahist keys
        its sync_state by YEAR; MAX still answers the newest stamp
        any year carries, the _preco_walk_signature precedent).
        """
        from pathlib import Path as _Path
        import os as _os
        path = None
        sig: tuple = ()
        try:
            from data_sources.b3.api.catalog import db_path
            p = db_path("instruments")
            path = str(_Path(p).resolve())
            try:
                from data_sources._base.catalog import \
                    wal_aware_mtime_ns
                mtime = wal_aware_mtime_ns(p)
            except Exception:
                mtime = _os.path.getmtime(p)
            sig = (path, mtime, _os.path.getsize(p))
        except Exception:
            sig = (None,)

        def _cot_stamp() -> tuple:
            """cotahist's own (file | server) change leg — the
            _preco_file_stamp / _preco_walk_signature idioms, one
            home for this signature."""
            if _os.environ.get(
                    "WEBUI_DB_SOURCE", "").strip().lower() != "external":
                try:
                    from data_sources.b3.cotahist.catalog import \
                        db_path as _cot_path
                    cp = _cot_path()
                    try:
                        from data_sources._base.catalog import \
                            wal_aware_mtime_ns as _wal
                        cm = _wal(cp)
                    except Exception:
                        cm = _os.path.getmtime(cp)
                    return (str(_Path(cp).resolve()), cm,
                            _os.path.getsize(cp))
                except Exception:
                    return (None,)
            try:
                from data_sources.b3.cotahist.catalog import \
                    connect as _cot_connect
                c = _cot_connect(read_only=True)
                try:
                    row = c.execute(
                        "SELECT MAX(synced_at) AS m FROM sync_state"
                    ).fetchone()
                    return ("srv",
                            str(row["m"] if row is not None
                                and row["m"] is not None else ""))
                finally:
                    try:
                        c.close()
                    except Exception:
                        pass
            except Exception:
                return ("srv", "")

        try:
            if _os.environ.get(
                    "WEBUI_DB_SOURCE", "").strip().lower() == "external":
                return sig + (TickersService
                              ._instruments_server_stamp(),
                              TickersService
                              ._src_server_stamp(
                                  "instruments_derivatives"),
                              _cot_stamp())
            return sig + (None,
                          TickersService._src_file_stamp(
                              "instruments_derivatives"),
                          _cot_stamp())
        except Exception:
            return sig + (None, None, None)

    # [1.0.0.63] THE SOURCE-DB STAMP + WALK MEMO — the .62 reviews'
    # perf pair (claude P2: the Opções pane ~4.5s/render on a 40k-row
    # table; openai P3: the lending twin grows linearly with history
    # and re-reads EVERY row on EVERY render; z.ai measured 2.71s at
    # fresh depth, linear since). The walks stay O(history) ONCE per
    # sync — the stamp-keyed memo answers every render after that.
    # The stamp mirrors the maps signature's own legs: the resolved
    # path, the WAL-aware (mtime, size), and the external-mode
    # server stamp of the source's OWN sync_state (file mode: the
    # file twin owns the story). A missing db answers its zero-stamp
    # (never memoized under a healthy signature — the walk retries).
    _walk_memos: dict[str, dict] = {}
    # [1.0.0.64] the per-source server-stamp TTL window (z.ai P3-4 —
    # the _INSTR_STAMP_MEMO twin, keyed by source)
    _SRC_STAMP_MEMO: dict[str, tuple[float, str]] = {}

    @staticmethod
    def _src_file_stamp(which: str) -> tuple:
        """(path, wal-mtime, size) for a b3 api source db — the
        file-mode twin of the maps signature's first three legs."""
        from pathlib import Path as _Path
        import os as _os
        try:
            from data_sources.b3.api.catalog import db_path
            p = db_path(which)
            try:
                from data_sources._base.catalog import \
                    wal_aware_mtime_ns
                mtime = wal_aware_mtime_ns(p)
            except Exception:
                mtime = _os.path.getmtime(p)
            return (str(_Path(p).resolve()), mtime,
                    _os.path.getsize(p))
        except Exception:
            return (None,)

    @staticmethod
    def _src_server_stamp(which: str) -> str:
        """[1.0.0.63] The newest synced_at the SOURCE's own sync_state
        carries, in external mode (the _instruments_server_stamp twin,
        scoped to the source — never a global generation counter).
        Best-effort "" — the file twin owns the local-file story.
        [1.0.0.64] THE 3s WINDOW (z.ai P3-4): the .53 instruments
        twin rides one; the pane renders now pay their maps sig +
        walk sig round trips through THIS memo — one trip per window
        per source, never one per call."""
        import time as _time
        now = _time.monotonic()
        hit = TickersService._SRC_STAMP_MEMO.get(which)
        if hit and now - hit[0] < 3.0:
            return hit[1]
        try:
            conn = _instruments_connect(which, read_only=True)
            try:
                row = conn.execute(
                    "SELECT MAX(synced_at) AS m FROM sync_state"
                ).fetchone()
                stamp = str(row["m"] if row is not None else "")
            finally:
                conn.close()
        except Exception:
            stamp = ""
        TickersService._SRC_STAMP_MEMO[which] = (now, stamp)
        return stamp

    @classmethod
    def _src_walk_signature(cls, which: str) -> tuple:
        """The source walk memo's own change signal — file twin in
        file mode, the source's server stamp in external mode."""
        import os as _os
        sig = cls._src_file_stamp(which)
        try:
            if _os.environ.get(
                    "WEBUI_DB_SOURCE", "").strip().lower() == "external":
                return sig + (cls._src_server_stamp(which),)
        except Exception:
            pass
        return sig + (None,)

    @classmethod
    def _walk_memo_get(cls, key: str, which: str):
        """A walk-memo hit — (signature, payload) keyed by the pane;
        None on any miss. The payload answers the CALLER's dict
        copies (a caller may mutate its view; the memo's own stays
        pristine — the maps snapshot's own contract)."""
        m = cls._walk_memos.get(key)
        if not m or m.get("sig") != cls._src_walk_signature(which):
            return None
        return m.get("payload")

    @classmethod
    def _walk_memo_put(cls, key: str, which: str, payload,
                       sig: tuple | None = None) -> None:
        """Store a successful walk (a failed walk never memoizes — the
        next render retries), pruned to the same 8-pane cap the maps
        memo's own prune rides.
        [1.0.0.64] THE PRE-READ STAMP (z.ai P2-1 · openai P2 — both
        reviews proved it end-to-end): the .63 put computed the
        stamp AFTER the walk, so a sync committing MID-walk cached
        the PRE-sync payload under the POST-sync stamp — every later
        render served the stale walk until the NEXT sync (the window
        is the walk itself, exactly when "Sincronizar tudo" runs).
        The panes now capture ``sig = _src_walk_signature(which)``
        BEFORE the walk's read and pass it here: a mid-walk sync
        leaves the memo keyed to the PRE-walk stamp, the next
        render's lookup misses, and the walk re-runs — the maps
        memo's own established pattern (_extra_maps_snapshot)."""
        if sig is None:
            sig = cls._src_walk_signature(which)
        cls._walk_memos[key] = {
            "sig": sig, "payload": payload}
        if len(cls._walk_memos) > 8:
            cls._walk_memos = dict(
                list(cls._walk_memos.items())[-8:])

    # [1.0.0.69] THE COTAHIST NAME LEG — the Empresa column's second
    # source (the user's report: Empresa "—" on EVERY market pane —
    # stock futures, termo, after hours, opções — while both file mode
    # and external mode answer names over a healthy catalog in the
    # repros; an empty/stale/name-less equities catalog is the class
    # no catalog-only resolution survives). The daily cotahist carries
    # corp_name for every main that printed — the one source every
    # install ALWAYS has synced — so the name map becomes two-legged:
    # the catalog's CrpnNm wins, cotahist's corp_name fills the
    # misses (never the other way: the catalog is the richer, newer
    # vocabulary).
    @staticmethod
    def _cotahist_name_map() -> dict[str, str]:
        """issuer-root → company name from cotahist (corp_name per
        symbol — EACH SYMBOL'S OWN LAST PRINT, whatever the date: a
        halted paper that last printed weeks ago still answers its
        name; the .69's 5-pregão window left exactly that class
        reading "—" again). Best-effort {} — the catalog leg keeps its
        own story when cotahist misses.

        [1.0.0.70] THE PER-SYMBOL OWN-PRINT READ (deepseek's P2-4 +
        openai's P3 + z.ai's P3-3 on the .69): ordered by (symbol,
        refdate DESC, corp_name) so the walk's first-wins setdefault
        IS the newest non-empty name — engine-independent by
        construction (no GROUP BY picking, no scan-order luck), and a
        same-date rename resolves to the alphabetically-greater name
        deterministically. The sort is the one cost; the map
        memoizes under the signature (once per cotahist change)."""
        from webui.services.extra.extra import _norm_root
        out: dict[str, str] = {}
        try:
            from data_sources.b3.cotahist.catalog import \
                connect as _cot_connect
            conn = _cot_connect(read_only=True)
        except Exception:
            return out
        try:
            # [1.0.0.70] ITERATED, never fetchall'd (the .64/.65
            # streaming lesson — a real cotahist carries millions of
            # named rows; the walk keeps one row in memory at a time)
            for r in conn.execute(
                "SELECT symbol, corp_name FROM cotahist"
                " WHERE corp_name IS NOT NULL"
                " AND TRIM(corp_name) != ''"
                " ORDER BY symbol ASC, refdate DESC, corp_name ASC"
            ):
                root = _norm_root(str(r[0] or ""))
                nm = str(r[1] or "").strip()
                if root and nm and root not in out:
                    out[root] = nm
        except Exception:
            return out
        finally:
            try:
                conn.close()
            except Exception:
                pass
        return out

    @classmethod
    def _extra_maps_snapshot(cls, conn) -> dict:
        """The three catalog maps, memoized — the same bundle every
        Extra subtab reads (name · mains · class vocabulary). A hit is
        a dict copy (the callers may mutate their view; the memo's own
        rows must stay pristine).
        [1.0.0.69] THE NAME LEG IS TWO-SOURCED: the catalog's CrpnNm
        map first, cotahist's corp_name filling every root the catalog
        missed (an empty equities chapter — the user's own rig shape —
        still answers Empresa on every pane; see
        _cotahist_name_map). The cotahist leg rides the same memo
        under the same signature (its own change legs joined below)."""
        sig = cls._extra_maps_signature()
        hit = cls._maps_memo.get("sig")
        if hit == sig:
            snap = cls._maps_memo.get("snap")
            if snap is not None:
                return {"name": dict(snap["name"]),
                        "mains": {k: list(v) for k, v in
                                  snap["mains"].items()},
                        "cls": {k: dict(v) for k, v in
                                snap["cls"].items()}}
        name = cls._extra_name_map(conn)
        # [1.0.0.69] the cotahist leg fills the catalog's misses
        # (catalog names WIN — the richer, newer vocabulary)
        for root, nm in cls._cotahist_name_map().items():
            if nm and root not in name:
                name[root] = nm
        snap = {"name": name,
                "mains": cls._extra_mains_map(conn),
                "cls": cls._extra_class_vocab(conn)}
        cls._maps_memo["sig"] = sig
        cls._maps_memo["snap"] = snap
        return {"name": dict(snap["name"]),
                "mains": {k: list(v) for k, v in
                          snap["mains"].items()},
                "cls": {k: dict(v) for k, v in snap["cls"].items()}}

    @staticmethod
    def _extra_name_map(conn) -> dict[str, str]:
        """issuer-root → company name (every named deduplicated catalog
        row lends its name to the root — PETR4 → PETR → PETROLEO…)."""
        from webui.services.extra.extra import _norm_root
        m: dict[str, str] = {}
        try:
            for r in conn.execute(
                # [1.0.0.61] PG-portable: every SELECTed column rides
                # the GROUP BY (SQLite's bare-column tolerance — the
                # user's shared-db log, the same class the .59
                # cotahist fix owned). CrpnNm joins the key: the
                # map's first-root-wins walk never cared which
                # snapshot lent the name.
                "SELECT TckrSymb, CrpnNm FROM instruments"
                " WHERE CrpnNm IS NOT NULL AND TRIM(CrpnNm) != ''"
                " GROUP BY TckrSymb, SgmtNm, MktNm, CrpnNm"
            ).fetchall():
                root = _norm_root(str(r[0] or ""))
                if root and len(root) >= 4 and root not in m:
                    m[root] = str(r[1] or "").strip()
        except Exception:
            return {}
        return m

    @staticmethod
    def _extra_mains_map(conn) -> dict[str, list[str]]:
        """issuer-root → the company's own MAIN tickers (ON/PN/UNIT/
        FUNDS/BDR, numeric suffix order; ABCB10F-style suffixed rows
        are NOT mains, a rights BBDC1 is NOT a main)."""
        from webui.services.extra.extra import _norm_root
        m: dict[str, list[str]] = {}
        try:
            main_ctgy = {"SHARES", "COMMON EQUITIES", "UNIT", "FUNDS",
                         "BDR"}
            for r in conn.execute(
                "SELECT TckrSymb, SctyCtgyNm FROM instruments"
                " GROUP BY TckrSymb, SctyCtgyNm"
            ).fetchall():
                tk = str(r[0] or "").strip().upper()
                if str(r[1] or "").strip().upper() not in main_ctgy \
                        or not tk:
                    continue
                root = _norm_root(tk)
                if not root or len(root) < 3:
                    continue
                rest = tk[len(root):]
                if not rest or not rest.isdigit():
                    continue    # ABCB10F (suffix letter) is not a main
                lst = m.setdefault(root, [])
                if tk not in lst:
                    lst.append(tk)
            for root, lst in m.items():
                lst.sort(key=lambda t: (int(t[len(root):]), t))
        except Exception:
            return {}
        return m

    @staticmethod
    def _extra_class_vocab(conn) -> dict[str, dict[str, str]]:
        """[v2.2.1.9] class symbol → its instruments-row vocabulary
        (SctyCtgyNm/MktNm + the vocab palette colors) — the termo
        table's Categoria/Mercado columns read each CLASS's own catalog
        row (PETR4T → PETR4), since a termo symbol never rides the
        instruments catalog itself."""
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments)").fetchall()}
            if "SctyCtgyNm" not in avail and "MktNm" not in avail:
                return {}
            m: dict[str, dict[str, str]] = {}
            for r in conn.execute(
                "SELECT TckrSymb, SctyCtgyNm, MktNm FROM instruments"
                " GROUP BY TckrSymb, SctyCtgyNm, MktNm"
            ).fetchall():
                tk = str(r[0] or "").strip().upper()
                if not tk:
                    continue
                ctgy = str(r[1] or "").strip()
                mkt = str(r[2] or "").strip()
                if tk not in m and (ctgy or mkt):
                    m[tk] = {
                        "ctgy": ctgy or "—",
                        "ctgy_color": _ctgy_color(ctgy) if ctgy else "",
                        "mkt": mkt or "—",
                        "mkt_color": _mkt_color(mkt) if mkt else "",
                    }
            return m
        except Exception:
            return {}

    @staticmethod
    def _suffix_class_vocab(cls: str) -> dict[str, str]:
        """[1.0.0.70] THE SUFFIX-DERIVED CLASS VOCABULARY — the
        termo pane's Categoria/Mercado fallback when the instruments
        catalog carries no row for the CLASS (the user's report:
        "still not displaying categocia and mercado data"). The
        class's own digit family answers the B3 vocabulary the
        catalog's SctyCtgyNm/MktNm would carry (the SAME suffix
        vocabulary the ticker colors ride — skills/_colors/vocab.py):
        BDR endings (31-39) → "BDR"/"BDR" · 11/12 (FII/ETF) →
        "Fundos"/"B3" · everything else → "Ações"/"B3". The catalog
        row always WINS when it answers — this fills the misses."""
        t = str(cls or "").strip().upper()
        digits = t[-2:] if len(t) >= 2 else ""
        ctgy, mkt = "Ações", "B3"
        if digits.isdigit():
            n = int(digits)
            if 31 <= n <= 39:
                ctgy, mkt = "BDR", "BDR"
            elif n in (11, 12):
                ctgy, mkt = "Fundos", "B3"
        return {"ctgy": ctgy,
                "ctgy_color": _ctgy_color(ctgy) or "",
                "mkt": mkt,
                "mkt_color": _mkt_color(mkt) or ""}

    # [1.0.0.65] THE SRC-COUNTS MEMO (z.ai F1 on the .64 reviews:
    # _extra_src_counts runs on EVERY render — the termo MAX +
    # DISTINCT, the options MAX + COUNT DISTINCT, the after_hours MAX
    # + DISTINCT, the lending MAX + COUNT: ~5 aggregate scans over a
    # real ~10M-row derivatives table, cold or warm, with no index
    # help on the substr() keys; it was the dominant warm-path cost
    # once the .63/.64 walks themselves memoized). The whole counts
    # dict memoizes on the THREE source signatures — a sync on any of
    # them busts it; the signatures themselves ride the file-stat +
    # 3s server-stamp memos, so a warm render pays stat() and nothing
    # else.
    _SRC_COUNTS_MEMO: dict[str, Any] = {}

    def _extra_src_counts(self) -> dict[str, int]:
        """The termo/after_hours pill counts — the latest session's
        DISTINCT symbols in each source DB (0 on a missing/locked DB —
        the same fail-open 0 every other Extra count answers).

        [1.0.0.10] options + lending join the badge set (their own
        DBs answer their counts — the same fail-open 0 contract).
        [1.0.0.65] MEMOIZED on the three sources' combined signature
        — a warm render answers from memory, a sync on any source
        busts it (the counts follow the newest pregão).
        [1.0.0.66] THE 💵 PIGGYBACK was RETIRED as STALE (the .65
        ride-along keyed on the trio's signature — the composite
        rides cotahist · FRE · bridge, none of which that sig saw).
        [1.0.0.70] IT RETURNS WITH ITS OWN SIGNATURE (the user's
        report: "when its on other tabs 💵 Preço doesnt display the
        number of instruments on tab name — all other tabs display
        the number"): the counts memo now carries the PRECO leg too,
        keyed on the COMPOSITE's own three-source signature, so the
        💵 badge answers EVERY pane and stays fresh — the .66's
        staleness answered by the right key instead of the
        retirement."""
        cls = type(self)
        sig = (cls._src_walk_signature("derivatives"),
               cls._src_walk_signature("after_hours"),
               cls._src_walk_signature("lending"),
               # [1.0.0.70] the composite's own change legs — the 💵
               # count busts with cotahist/FRE/bridge, not the trio
               self._preco_walk_signature())
        hit = cls._SRC_COUNTS_MEMO.get("counts")
        if hit is not None and cls._SRC_COUNTS_MEMO.get("sig") == sig:
            return dict(hit)
        counts: dict[str, int] = {"termo": 0, "after_hours": 0,
                                  "options": 0, "lending": 0,
                                  "preco": 0}
        # [1.0.0.70] the 💵 leg — the composite walk's own company
        # count (memoized under its own signature inside _preco_walk;
        # a missing/empty composite answers the honest 0)
        try:
            _pw = self._preco_walk()
            if _pw:
                counts["preco"] = int(_pw.get("n") or 0)
        except Exception:
            counts["preco"] = 0
        # termo — EQUITY FORWARD open positions
        conn = cls._src_connect("derivatives")
        if conn is not None:
            try:
                # [v2.2.1.12] openai 3 — the session key NORMALIZES to
                # the 10-char date at the SOURCE (substr(RptDt,1,10)):
                # a pregão carrying MIXED representations (date-only
                # rows beside '…T00:00:00' timestamps) made the raw
                # MAX(RptDt) pick the timestamp form while the exact
                # equality match dropped the date-only rows of the
                # same session — the badge/table/chart now share ONE
                # normalized key, the same one the company read
                # normalizes on build.
                row = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM derivatives"
                    " WHERE SgmtNm = 'EQUITY FORWARD' OR SgmtNm = 'FORWARD'"
                ).fetchone()
                if row and row[0]:
                    # [v2.2.1.10] openai 6 — the T-fence rides the COUNT
                    # too (the badge and the table must agree: a non-T
                    # drift inside the segment never rides the table,
                    # so it must not inflate the badge either).
                    # [v2.2.1.11] openai 5 — the fence is the ONE shared
                    # TERM-SHAPE rule now (_is_termo_symbol: root +
                    # class digits + T), the SAME shape the table, the
                    # chart and the company read fence with — a
                    # malformed drift (PETRAT) never rides any surface.
                    from webui.services.extra.extra import (
                        _is_termo_symbol, _norm_root)
                    counts["termo"] = sum(
                        1 for (t,) in conn.execute(
                            "SELECT DISTINCT TckrSymb FROM derivatives"
                            " WHERE (SgmtNm = 'EQUITY FORWARD'"
                            " OR SgmtNm = 'FORWARD')"
                            " AND substr(RptDt, 1, 10) = ?",
                            (row[0],),
                        ).fetchall()
                        if _is_termo_symbol(str(t or "")))
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        # after hours — the post-market session's prints
        conn = cls._src_connect("after_hours")
        if conn is not None:
            try:
                row = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM after_hours"
                ).fetchone()
                if row and row[0]:
                    # the share-class fence in the COUNT too (ROOT+digits
                    # only — a termo PETR4T must not inflate the badge):
                    # DISTINCT symbols are few; the digit-tail test runs
                    # in Python (SQL GLOB can't express 'letters-then-
                    # digits-only').
                    from webui.services.extra.extra import _norm_root
                    n = 0
                    for (t,) in conn.execute(
                        "SELECT DISTINCT TckrSymb FROM after_hours"
                        " WHERE substr(RptDt, 1, 10) = ?", (row[0],),
                    ).fetchall():
                        t = str(t or "").strip().upper()
                        rt = _norm_root(t)
                        if rt and t[len(rt):].isdigit():
                            n += 1
                    counts["after_hours"] = n
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        # [1.0.0.10] 🎛️ Opções — the latest session's underlyings
        # with EQUITY CALL/PUT open positions (derivatives.db, the
        # same connection family the termo count owns).
        conn = cls._src_connect("derivatives")
        if conn is not None:
            try:
                row = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM derivatives"
                    " WHERE SgmtNm = 'EQUITY CALL' OR SgmtNm = 'EQUITY PUT'"
                ).fetchone()
                if row and row[0]:
                    n = conn.execute(
                        "SELECT COUNT(DISTINCT Asst) FROM derivatives"
                        " WHERE (SgmtNm = 'EQUITY CALL'"
                        " OR SgmtNm = 'EQUITY PUT')"
                        " AND substr(RptDt, 1, 10) = ?"
                        " AND Asst IS NOT NULL AND TRIM(Asst) != ''",
                        (row[0],),
                    ).fetchone()
                    counts["options"] = (n[0] if n and n[0] else 0)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        # [1.0.0.10] 🤝 Empréstimos — the latest session's tickers
        # carrying open lending positions (lending.db, the BDI
        # BTBLendingOpenPosition chapter).
        conn = cls._src_connect("lending")
        if conn is not None:
            try:
                row = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM"
                    " lending_open_positions"
                ).fetchone()
                if row and row[0]:
                    n = conn.execute(
                        "SELECT COUNT(DISTINCT TckrSymb) FROM"
                        " lending_open_positions"
                        " WHERE substr(RptDt, 1, 10) = ?",
                        (row[0],),
                    ).fetchone()
                    counts["lending"] = (n[0] if n and n[0] else 0)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        # [1.0.0.66] THE 💵 PIGGYBACK, RETIRED — the pane's own payload
        # owns its count ("answered only by the pane's payload" — the
        # .65 pin's own words; see the docstring above)
        cls._SRC_COUNTS_MEMO = {"sig": sig, "counts": dict(counts)}
        return counts

    def _extra_termo_rows(self, out: dict[str, Any],
                          name_by_root: dict[str, str],
                          mains_by_root: dict[str, list[str]],
                          cls_vocab: dict[str, dict[str, str]] | None = None) -> None:
        """🧮 Termo — the MARKET-WIDE EQUITY FORWARD book, latest session
        (derivatives.db — the same source the company Extra's Termo
        subtab reads; here one row per class symbol, market-wide).

        [WebUI v2.2.1.4] the user's ask: "you didnt add after and term
        like the other extras" — the Tickers Extra family's own 🧮
        Termo sub. Rows carry BOTH the raw numbers (the client's sort)
        and the formatted strings (the payload's own *_br convention).

        [v2.2.1.9] THE VOCABULARY COLUMNS (the user's ask: "also add
        Segmento - categoria - mercado - columns"): derivatives.db
        owns the SEGMENTO (SgmtNm — EQUITY FORWARD/FORWARD); the
        categoria/mercado come from the class symbol's own instruments
        row (PETR4T reads PETR4's SctyCtgyNm/MktNm — a termo symbol
        never rides InstrumentsConsolidated, its CLASS does). The
        ticker pill wears the global T-termo hue (the user's rule:
        "all termo tickers have the same color, doesnt matter if its 3
        or 4 or whatever").
        """
        from skills._colors.vocab import TERMO_COLOR
        from webui.services.extra.extra import (
            _br_float, _is_termo_symbol, _norm_root, _root_color)
        out["src_note"] = ("Fonte derivatives.db (B3 API — "
                           "DerivativesOpenPosition, segmento EQUITY "
                           "FORWARD) — a mesma fonte da aba Termo da "
                           "página da empresa.")
        # [1.0.0.69] THE HONEST EMPTY-CATALOG NOTE (the user's
        # "Categoria — Mercado —" twin of the Empresa report): when
        # the instruments catalog carries NO class vocabulary at all
        # (an empty/stale equities chapter), the columns read "—" on
        # every row — the pane NAMES the source to sync instead of
        # rendering the dash as if it were data.
        # [1.0.0.70] THE SUFFIX-DERIVED SECOND LEG (the user's
        # follow-up: "still not displaying categocia and mercado data
        # it still —"): the columns now answer the class's OWN digit
        # family when the catalog misses (BDR endings 31-39 →
        # BDR/BDR · 11/12 → Fundos/B3 · the rest → Ações/B3 — the
        # same suffix vocabulary the ticker colors ride), so an
        # unsynced catalog keeps honest values instead of "—"; the
        # note still names the catalog as the richer source.
        _vocab_fallback_used = False
        if not cls_vocab:
            _vocab_fallback_used = True
            out["src_note"] += (
                " ⚠️ Categoria/Mercado pelo vocabulário de SUFIXO — o "
                "catálogo de instrumentos (fonte b3-api-instruments) "
                "não carrega as classes: as colunas leem a família de "
                "dígitos da própria classe (31-39 → BDR · 11/12 → "
                "Fundos · demais → Ações; mercado BDR/B3); "
                "sincronize-o na página Sincronização para o "
                "vocabulário completo da B3.")
        cls_vocab = cls_vocab or {}
        conn = self._src_connect("derivatives")
        if conn is None:
            out["db_missing"] = True
            return
        try:
            # [v2.2.1.12] openai 3 — the session key normalizes [:10] at
            # the SOURCE (the same substr the badge owns): a mixed-
            # representation pregão keeps ONE session on every surface.
            mx = conn.execute(
                "SELECT MAX(substr(RptDt, 1, 10)) FROM derivatives"
                " WHERE SgmtNm = 'EQUITY FORWARD' OR SgmtNm = 'FORWARD'"
            ).fetchone()
            latest = (mx[0] if mx else None) or ""
            if not latest:
                return
            out["session_br"] = _fmt_date(latest)
            # [v2.2.1.11] openai 1/4/5 — THE SHARED DEDUP + THE ONE
            # T-FENCE: the source table has NO primary key, so a
            # duplicate (symbol, session) row used to ride the TABLE
            # raw (while the chart deduped its Σ — the badge counted
            # DISTINCT symbols and the three surfaces disagreed). ONE
            # dedup rule now feeds BOTH the table and the chart — the
            # SAME deterministic winner the company read owns: the
            # (OI, CurQty, FwdPric) tuple, the largest wins — and the
            # symbol shape rides the ONE shared validator
            # (_is_termo_symbol: issuer root + class digits + T), so
            # a malformed drift (PETRAT) never rides any surface.
            # [v2.2.1.12] openai 6 — the dedup rides the ONE shared
            # helpers the company read owns (_termo_rank + _keep_ranked
            # — the (OI, qtd, valor) winner rule, never a third copy).
            from webui.services.extra.extra import _keep_ranked, _termo_rank
            best: dict[str, tuple[tuple[float, float, float],
                                  tuple[Any, ...]]] = {}
            for r in conn.execute(
                "SELECT TckrSymb, RptDt, SgmtNm, OpnIntrst, CurQty, FwdPric"
                " FROM derivatives"
                " WHERE (SgmtNm = 'EQUITY FORWARD' OR SgmtNm = 'FORWARD')"
                " AND substr(RptDt, 1, 10) = ?"
                " ORDER BY TckrSymb", (latest,),
            ).fetchall():
                sym = str(r[0] or "").strip().upper()
                if not sym:
                    continue
                if not _is_termo_symbol(sym):
                    continue
                _keep_ranked(best, sym,
                             _termo_rank(_br_float(r[3]) or 0.0,
                                        _br_float(r[4]) or 0.0,
                                        _br_float(r[5])), r)
            rows: list[dict[str, Any]] = []
            for sym, (_rk, r) in best.items():
                cls = sym[:-1]
                root = _norm_root(cls)
                # [v2.2.1.9] the vocabulary columns — the termo's own
                # SgmtNm + the CLASS's instruments row (categoria /
                # mercado) when the catalog carries it.
                # [1.0.0.70] the SUFFIX-DERIVED FALLBACK answers the
                # class's own digit family when the catalog misses
                # (the .69's "—" twin of the Empresa fix — the same
                # second-leg discipline: the catalog WINS, the
                # fallback fills the misses)
                cv = cls_vocab.get(cls) or self._suffix_class_vocab(cls)
                oi = _br_float(r[3]) or 0.0
                qty = _br_float(r[4]) or 0.0
                val = _br_float(r[5])
                per = ((val / qty) if (val is not None and qty > 0)
                       else None)
                sgmt = str(r[2] or "").strip()
                rows.append({
                    "ticker": sym, "cls": cls, "root": root,
                    "name": name_by_root.get(root, ""),
                    "mains": mains_by_root.get(root) or [],
                    "oi": oi, "qty": qty, "val": val, "per": per,
                    "oi_br": _fmt_num(oi, decimals=0),
                    "qty_br": _fmt_num(qty, decimals=0),
                    "val_br": _fmt_num(val, decimals=2),
                    "per_br": (_fmt_num(per, decimals=2)
                               if per is not None else "—"),
                    "root_color": _root_color(sym),
                    # the user's rule — ONE hue for every termo ticker
                    # (T — the 3/4/11 class under it never matters).
                    "ticker_color": TERMO_COLOR,
                    "cls_color": _suffix_color(cls),
                    "sgmt": sgmt or "—",
                    "sgmt_color": _sgmt_color(sgmt),
                    "ctgy": cv.get("ctgy", "—"),
                    "ctgy_color": (cv.get("ctgy_color") or ""),
                    "mkt": cv.get("mkt", "—"),
                    "mkt_color": (cv.get("mkt_color") or ""),
                })
            rows.sort(key=lambda d: (-(d["val"] or 0.0), d["ticker"]))
            out["rows"] = rows
            # [v2.2.1.10] THE MARKET EVOLUTION (the user's uploaded
            # termo 2.png kind — Contratos on the left axis, the value
            # on the right): the market-wide Σ per pregão, every class
            # symbol summed. The (session × symbol) dedup rides the
            # SAME max-(OI, Qtd, Valor) rule the company read AND the
            # market table above own (the source table has no primary
            # key — a duplicate row would double-count the Σ; openai
            # 4: the old (OI, Valor) tie-break could pick a DIFFERENT
            # source row than the table on a same-OI tie — one rule
            # everywhere now).
            # [1.0.0.63] CONTRATOS AS BARS (the user's ask: "make
            # contratos be bar like /webui/company/PTBL3/extra/termo")
            # + THE AÇÕES × COTAÇÃO × PM MARKET TWIN ("also try to make
            # chart like Ações × Cotação × PM") + THE WALK MEMO (the
            # .63 perf pair — the O(history) dedup runs once per
            # derivatives stamp). The winner payload now carries the
            # qty (CurQty) too — the Ações Σ and the weighted PM/Cotação
            # need it; the PM is the market's value-weighted price
            # (Σ valor ÷ Σ ações), the Cotação the qty-weighted à-vista
            # close of the classes cotahist owns (the company chart A's
            # own blue line, weighted by each class's termo position).
            try:
                _walk = self._walk_memo_get("extra_termo", "derivatives")
                if _walk is None:
                    # [1.0.0.64] the PRE-READ stamp (z.ai P2-1/openai
                    # P2 — the walk-memo put's own race fix): captured
                    # BEFORE the walk's read, passed into the put
                    _sig = self._src_walk_signature("derivatives")
                    # [v2.2.1.12] openai 6 — the chart dedup rides the
                    # ONE shared (OI, qtd, valor) helpers too (the old
                    # third copy could pick a different winner on a
                    # same-OI tie).
                    ev: dict[tuple[str, str],
                             tuple[tuple[float, float, float],
                                   tuple[float, float, float]]] = {}
                    for r2 in self._walk_cursor(conn,
                        "SELECT RptDt, TckrSymb, OpnIntrst, CurQty,"
                        " FwdPric"
                        " FROM derivatives"
                        " WHERE SgmtNm = 'EQUITY FORWARD'"
                        " OR SgmtNm = 'FORWARD'"
                    ):
                        d2 = str(r2[0] or "")[:10]
                        sym2 = str(r2[1] or "").strip().upper()
                        if not (d2 and sym2 and _is_termo_symbol(sym2)):
                            continue
                        _keep_ranked(
                            ev, (d2, sym2),
                            _termo_rank(_br_float(r2[2]) or 0.0,
                                        _br_float(r2[3]) or 0.0,
                                        _br_float(r2[4])),
                            (_br_float(r2[2]) or 0.0,
                             _br_float(r2[3]) or 0.0,
                             _br_float(r2[4]) or 0.0))
                    by_date: dict[str, dict[str, float]] = {}
                    by_date_cls: dict[str, dict[str, dict[str, float]]] = {}
                    for (d2, sym2), (_rk2, (oi2, qty2, val2)) in ev.items():
                        acc2 = by_date.setdefault(
                            d2, {"oi": 0.0, "val": 0.0, "qty": 0.0})
                        acc2["oi"] += oi2
                        acc2["val"] += val2
                        acc2["qty"] += qty2
                        # keyed by the CLASS (AXIA3T → AXIA3 — the
                        # cotahist à-vista symbol _spot_closes reads)
                        by_date_cls.setdefault(
                            d2, {})[sym2[:-1] if
                                   sym2.endswith("T") else sym2] = {
                                "qty": qty2, "val": val2}
                    _walk = {"by_date": by_date,
                             "by_date_cls": by_date_cls}
                    self._walk_memo_put("extra_termo", "derivatives",
                                        _walk, sig=_sig)
                else:
                    # [1.0.0.65] THE COPY SYMMETRY (z.ai F6 on the .64
                    # reviews — options got the deep copy in .64; the
                    # termo/after-hours hit paths still handed out
                    # shallow views of the memo's inner dicts, the
                    # "raw payload" law honored only by options): the
                    # hit path copies the SAME depth now (the render
                    # is read-only today; the contract says it stays
                    # that way).
                    _walk = {
                        "by_date": {d: dict(m) for d, m in
                                    _walk["by_date"].items()},
                        "by_date_cls": {
                            d: {c: dict(v) for c, v in m.items()}
                            for d, m in _walk["by_date_cls"].items()}}
                by_date = _walk["by_date"]
                by_date_cls = _walk["by_date_cls"]
                dts = sorted(by_date)
                if len(dts) >= 2:
                    # [1.0.0.70] THE FREE-FLOAT COMPOSITE (the user's
                    # ask: "i want to use compose average with weight
                    # of freefloat to make the data display on chart,
                    # like we did on /webui/tendencias/preco, instead
                    # of Σ"): the market's forward-price COMPOSITE —
                    # the SAME chain engine 💵 Preço rides
                    # (_chain_composite: day-start divisor, re-entry
                    # rebase, ≥2× exclusion), over each class's own
                    # per-share forward price (the day's deduped
                    # winner: Σ FwdPric ÷ Σ CurQty), weighted by the
                    # class's CVM FRE free float. The Σ valor line the
                    # .63/.64 charts carried is retired — the
                    # composite is the market's price read now; the
                    # Σ contratos BARS stay as the market-size context
                    # (eixo esq.).
                    _ffw, _ = self._ff_weights()
                    _cbs: dict[str, dict[str, float]] = {}
                    for d2, m in by_date_cls.items():
                        for cls, v in m.items():
                            if (v.get("qty") or 0.0) > 0 \
                                    and v.get("val") is not None \
                                    and _ffw.get(cls):
                                _cbs.setdefault(cls, {})[d2] = \
                                    (v["val"] / v["qty"])
                    _chain = self._chain_composite(_cbs, _ffw)
                    _comp = None
                    if not _chain.get("empty"):
                        _by_d = dict(zip(_chain["dates"],
                                         _chain["levels"]))
                        _comp = [None if d2 not in _by_d
                                 else round(_by_d[d2], 2)
                                 for d2 in dts]
                    out["chart"] = {
                        "type": "bar",
                        "data": {"labels": dts, "datasets": (
                            [
                                {"label": "Contratos (Σ qtd)",
                                 "type": "bar",
                                 "data": [round(by_date[d2]["oi"], 0)
                                          for d2 in dts],
                                 "borderColor": "#e8c33a",
                                 "borderWidth": 1,
                                 "backgroundColor": "#e8c33a8c",
                                 "yAxisID": "y", "order": 4},
                            ] + (
                                [{"label":
                                  "Composto (free float) — R$",
                                  "type": "line",
                                  "data": _comp,
                                  "borderColor": "#15803d",
                                  "borderWidth": 2,
                                  "pointRadius": 0, "tension": 0.25,
                                  "fill": False, "spanGaps": True,
                                  "yAxisID": "y1", "order": 1}]
                                if _comp else []))}}
                    out["chart_title"] = (
                        "Evolução do termo — composto ponderado por "
                        "free float")
                    out["chart_note"] = (
                        "O mercado a termo por pregão sincronizado: o "
                        "COMPOSTO DO PREÇO A TERMO (LINHA verde, eixo "
                        "dir.) — cada classe ponderada pelo seu free "
                        "float (CVM FRE), encadeado pelos retornos "
                        "diários como o 💵 Preço (sem degraus; quem "
                        "não printa não move o nível; salto ≥2× fica "
                        "fora do dia, nomeado) — e os contratos em "
                        "aberto como COLUNAS amarelas (eixo esq., o "
                        "tamanho do mercado). As classes deduplicadas "
                        "por pregão (o maior (contratos, qtd, valor) "
                        "de cada (símbolo, pregão)); classes sem "
                        "free float declarado ficam fora do composto.")
                    if _comp and _chain.get("jumped"):
                        _jnames = ", ".join(sorted(
                            {f"{_j[0]} ({_j[1]})" for _j
                             in _chain["jumped"][:8]}))
                        out["chart_note"] += (
                            " ⚠️ Salto ≥2× no recorte (o retorno do "
                            "dia fica fora): " + _jnames
                            + ("…" if len(_chain["jumped"]) > 8
                               else "") + ".")
                    # [1.0.0.63] CHART 2 — Ações × Cotação × PM, the
                    # company chart A's market twin: Ações = the Σ of
                    # every class's CurQty (gray bars, eixo esq.);
                    # PM = the market's value-weighted price a termo
                    # (Σ FwdPric ÷ Σ CurQty — the dark red line); and
                    # Cotação = the qty-weighted à-vista close across
                    # the classes (cotahist.db — the blue line), both
                    # on the right axis. The gap between PM and
                    # Cotação is the market's own carrying cost.
                    try:
                        classes = sorted({c for m in by_date_cls.values()
                                          for c in m})
                        from webui.services.extra.extra import (
                            _spot_closes)
                        spot = _spot_closes(classes) if classes else {}
                        cot_series: list[float | None] = []
                        pm_series: list[float | None] = []
                        for d2 in dts:
                            m = by_date_cls.get(d2) or {}
                            wq = wv = wq_cot = w_cot = 0.0
                            for cls, v in m.items():
                                wq += v["qty"]
                                wv += v["val"]
                                close = (spot.get(cls) or {}).get(d2)
                                if close is not None:
                                    wq_cot += v["qty"]
                                    w_cot += v["qty"] * close
                            pm_series.append(round(wv / wq, 2) if wq
                                             else None)
                            cot_series.append(round(w_cot / wq_cot, 2)
                                              if wq_cot else None)
                        if any(p is not None for p in pm_series):
                            ds2: list[dict[str, Any]] = [{
                                "label": "Ações (qtd)", "type": "bar",
                                "data": [round(by_date[d2]["qty"], 0)
                                         for d2 in dts],
                                "borderColor": "#a6a6a6",
                                "backgroundColor": "#a6a6a68c",
                                "borderWidth": 1, "yAxisID": "y",
                                "order": 4,
                            }, {
                                "label": "PM (R$)",
                                "data": pm_series,
                                "borderColor": "#c00000", "borderWidth": 2,
                                "pointRadius": 0, "tension": 0.25,
                                "fill": False, "spanGaps": True,
                                "yAxisID": "y1", "order": 1,
                            }]
                            if any(c is not None for c in cot_series):
                                ds2.append({
                                    "label": "Cotação (R$)",
                                    "data": cot_series,
                                    "borderColor": "#4472c4",
                                    "borderWidth": 2, "pointRadius": 0,
                                    "tension": 0.25, "fill": False,
                                    "spanGaps": True, "yAxisID": "y1",
                                    "order": 0,
                                })
                            # [1.0.0.64] THE ORDER SWAP (the user's
                            # ask: "make Ações × Cotação × PM — mercado
                            # and Evolução do termo — mercado (Σ das
                            # classes) charts side by side in this
                            # order") — Ações × Cotação × PM FIRST, the
                            # Evolução twin second (the client renders
                            # the list side by side now, the first card
                            # on the left)
                            out["charts"] = [
                                {"title": ("Ações × Cotação × PM — "
                                           "mercado"),
                                 "note": (
                                     "A posição a termo de TODO o "
                                     "mercado: a Σ das ações de cada "
                                     "classe (barras cinzas, eixo esq.) "
                                     "contra o PM ponderado pelo valor "
                                     "(Σ valor ÷ Σ ações — linha "
                                     "vermelha) e a cotação à vista "
                                     "ponderada pelo qtd de cada classe "
                                     "(cotahist — linha azul), ambas no "
                                     "eixo dir. — o vão entre o PM e a "
                                     "cotação é o custo de carregamento "
                                     "embutido no mercado a termo."),
                                 "chart": {"type": "line",
                                           "data": {"labels": dts,
                                                    "datasets": ds2}}},
                                {"title": out["chart_title"],
                                 "note": out["chart_note"],
                                 "chart": out["chart"]},
                            ]
                    except Exception:
                        out.pop("charts", None)
            except Exception:
                out.pop("chart", None)
        except Exception as e:
            from webui.services.extra.extra import _market_read_error
            _market_read_error("_extra_termo_rows", e)
            out["rows"] = []
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _ah_fill_ohlc(self, latest_rows: dict[str, dict[str, Any]],
                      session: str = "") -> None:
        """[1.0.0.70] THE BDI SHAPE'S OHLC FILL — in place: ÚLTIMO ←
        the session's PM (TradAvrgPric, the only price the portal-only
        tape carries), OSC. ← the PM against the SAME pregão's à-vista
        close (cotahist); MÍN/MÁX stay None (the tape carries no
        family for them — the honest "—", the src_note owns the why).
        Rows whose table already carries the legacy family (LastPric)
        are untouched — the catalog leg wins, the fill only answers
        the misses."""
        if not latest_rows:
            return
        try:
            from webui.services.extra.extra import _spot_closes
            spot = _spot_closes(sorted(latest_rows))
        except Exception:
            spot = {}
        for t, m in latest_rows.items():
            if m.get("last") is None and m.get("avg") is not None:
                m["last"] = m["avg"]
            if m.get("osc") is None and m.get("avg") is not None:
                closes = spot.get(t) or {}
                d = session or str(m.get("d") or "")[:10]
                if d and closes.get(d) is not None \
                        and closes[d] > 0:
                    m["osc"] = round(
                        (m["avg"] / closes[d] - 1.0) * 100.0, 2)

    def _extra_after_hours_rows(self, out: dict[str, Any],
                               name_by_root: dict[str, str],
                               mains_by_root: dict[str, list[str]]) -> None:
        """🌙 After Hours — the MARKET-WIDE post-market session, latest
        RptDt (after_hours.db — the same source the company Extra's
        After Hours subtab reads; one row per class, market-wide).

        The share-class fence from the company read applies here too:
        ROOT+digits only (PETR3/PETR4/PETR11 — a termo PETR4T or an
        option PETRL260 never rides the read).
        """
        from webui.services.extra.extra import _br_float, _norm_root, _root_color
        out["src_note"] = ("Fonte after_hours.db (B3 API — "
                           "TradeInformationConsolidatedAfterHours — a "
                           "sessão pós-pregão; o mesmo esquema do "
                           "trades.db). [1.0.0.70] a fita do portal "
                           "(ConsolidatedTradesRVAfter) não carrega "
                           "último/osc/mín/máx: o ÚLTIMO lê o PM da "
                           "sessão, a OSC. o PM contra o fechamento à "
                           "vista do mesmo pregão (cotahist) e MÍN/MÁX "
                           "seguem '—' (a fita não os traz — nenhum "
                           "preenchimento honesto existe).")
        conn = self._src_connect("after_hours")
        if conn is None:
            out["db_missing"] = True
            return
        try:
            # [1.0.0.66] MEMO-FIRST (the .64 options/lending race class,
            # closed here too — the .65 review round's finding): the MAX
            # read used to run BEFORE the memo lookup and the stamp
            # capture, and the payload filtered latest_rows by that
            # fresh MAX — a sync committing between the read and the
            # sig capture stored the stale session's table under the
            # post-sync stamp (header and table permanently disagreed
            # until the next sync) and every WARM render paid the
            # aggregate scan. The stamp is captured FIRST now, the MAX
            # rides the miss branch only, and the payload owns its own
            # ``latest`` — a warm hit reads ZERO source queries.
            _walk = self._walk_memo_get("extra_after_hours",
                                        "after_hours")
            if _walk is None:
                # [1.0.0.64] the PRE-READ stamp (the walk-memo put's
                # own race fix — z.ai P2-1/openai P2)
                _sig = self._src_walk_signature("after_hours")
                # [v2.2.1.12] openai 3 — the session key normalizes
                # [:10] here too (the badge's own substr — one session
                # on every surface, never a mixed-representation split).
                mx = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM after_hours"
                ).fetchone()
                latest = (mx[0] if mx else None) or ""
                if not latest:
                    return
                # [1.0.0.63] THE SHAPE SNIFF — the user's parity ask
                # ("qtd colum is with values — try to fix that as it
                # shows on company page"): the market read hardcoded the
                # LEGACY column names, while the company page rides
                # _ah_read_columns/_ah_row (the BDI rescue's 8-column
                # shape serves TradAvrgPric · FinInstrmQty · NtlFinVol —
                # no OHLC family at all). The market read now rides the
                # SAME shape machinery: the QTD column answers
                # COALESCE(TradQty, FinInstrmQty) exactly like the
                # company page, the OHLC family degrades to the honest
                # "—" on the BDI shape, and the SQL never throws "no
                # such column" over a db the company read answers fine.
                from webui.services.extra.extra import (
                    _ah_read_columns, _ah_row)
                _cols = _ah_read_columns(conn)
                if _cols is None:
                    _cols = ["TckrSymb", "RptDt", "TradAvrgPric",
                             "FinInstrmQty", "NtlFinVol"]
                _best: dict[tuple[str, str], tuple[tuple[float, float,
                                                        float, float],
                                                   tuple, dict]] = {}
                # [1.0.0.65] the walk rides the STREAM door (the
                # engine-agnostic cursor — the .64 openai P2-1 class:
                # this read was an explicit .fetchall())
                for r in self._walk_cursor(conn,
                    "SELECT " + ", ".join(_cols) +
                    " FROM after_hours"
                ):
                    t = str(r[0] or "").strip().upper()
                    root = _norm_root(t)
                    rest = t[len(root):] if root else ""
                    # the share-class fence (ROOT+digits)
                    if not (root and rest.isdigit()):
                        continue
                    d = str(r[1] or "")[:10]
                    if not d:
                        continue
                    m = _ah_row(_cols, r)
                    # [v2.2.1.11] THE (symbol × session) DEDUP — the
                    # source table has no primary key; ONE row per
                    # (ticker, session) wins (the largest financial
                    # volume, TradQty as the tie-break — the badge,
                    # the table and the chart read the same set).
                    # [1.0.0.64] THE FULL-RANK TIE-BREAK (z.ai P3-2:
                    # the options pane got it in .63, this twin kept
                    # the weak (vol, qty) rank — two rows sharing it
                    # resolved by arbitrary scan order, and a re-sync
                    # could flip the displayed price): the last/avg
                    # prices join the rank and the raw row's own
                    # string tuple is the final compare — the winner
                    # is deterministic regardless of scan order.
                    _rk = (m["vol"] or 0.0, m["qty"] or 0.0,
                           m["last"] or 0.0, m["avg"] or 0.0)
                    _rkey = tuple("" if x is None else str(x)
                                  for x in r)
                    cur = _best.get((d, t))
                    if (cur is None
                            or (_rk, _rkey) > (cur[0], cur[1])):
                        _best[(d, t)] = (_rk, _rkey, m)
                by_date: dict[str, dict[str, float]] = {}
                for (d, _t), (_rk, _rkey, m) in _best.items():
                    a = by_date.setdefault(
                        d, {"qty": 0.0, "vol": 0.0, "qavg": 0.0,
                            "n": 0})
                    a["qty"] += (m["qty"] or 0.0)
                    a["vol"] += (m["vol"] or 0.0)
                    if m["avg"] is not None and m["qty"]:
                        # the qty-weighted average price accumulator
                        # (the market's preço médio ponderado)
                        a["qavg"] += (m["avg"] * m["qty"])
                        a["n"] += m["qty"]
                # [1.0.0.67] THE WALK'S OWN LATEST (openai's P2 on the
                # .66 — the two-read race): the .66 filtered
                # latest_rows by the MAX(RptDt) read BEFORE the stream
                # walk, so a sync committing between the two served a
                # MIXED payload — badge on the old session while the
                # walk's rows carried the new one. The latest rides
                # the WALK'S OWN ROWS now (the newest session the
                # fenced stream actually saw): badge, table and chart
                # answer ONE view by construction, whichever side of
                # the commit the walk landed on. The memo put keeps
                # the PRE-walk stamp (the .64 semantics — a mid-walk
                # sync self-heals on the next render's miss).
                _latest_seen = max(
                    (d for (d, _t) in _best), default="")
                if _latest_seen:
                    latest = _latest_seen
                # [1.0.0.66] ``latest`` rides the PAYLOAD (the warm
                # badge reads it — never a fresh MAX that could
                # disagree with the memoized table)
                _walk = {"by_date": by_date, "latest": latest,
                         "latest_rows":
                         {t: m for (d, t), (_rk, _rkey, m)
                          in _best.items() if d == latest},
                         # [1.0.0.70] THE PER-TICKER PRICE SERIES —
                         # the free-float composite's own input (each
                         # (ticker, pregão) winner's PM, the shape's
                         # only price), riding the memo so the warm
                         # path answers the composite with ZERO
                         # source queries
                         "px_by_tk": {t: {} for (d, t) in _best}}
                for (d, t), (_rk, _rkey, m) in _best.items():
                    if m.get("avg") is not None:
                        _walk["px_by_tk"].setdefault(t, {})[d] = \
                            m["avg"]
                self._walk_memo_put("extra_after_hours", "after_hours",
                                    _walk, sig=_sig)
            # the payload's own latest — a pre-.66 memo (hot-reload
            # belt) falls back to ONE MAX read, never a KeyError
            latest = str(_walk.get("latest") or "")
            if not latest:
                mx = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM after_hours"
                ).fetchone()
                latest = (mx[0] if mx else None) or ""
                if not latest:
                    return
            out["session_br"] = _fmt_date(latest)
            # [1.0.0.65] THE COPY SYMMETRY (z.ai F6 — the options
            # pane's .64 depth, here too): the hit path hands out
            # DEEP copies of the memo's inner dicts, never shallow
            # views a render could mutate into the memo.
            _walk = {
                "by_date": {d: dict(m) for d, m in
                            _walk["by_date"].items()},
                "latest_rows": {t: dict(m) for t, m in
                                _walk["latest_rows"].items()},
                "px_by_tk": {t: dict(dd) for t, dd in
                             (_walk.get("px_by_tk") or {}).items()}}
            by_date = _walk["by_date"]
            latest_rows = _walk["latest_rows"]
            px_by_tk = _walk.get("px_by_tk") or {}
            # [1.0.0.70] THE BDI SHAPE'S HONEST OHLC FILL (the user's
            # report: "not displaying data in columns ultimo - osc -
            # min - max"): the portal-only tape (ConsolidatedTrades-
            # RVAfter) carries NO LastPric/OscnPctg/MinPric/MaxPric
            # family at all — the honest fill the shape OWNS is:
            # ÚLTIMO lê o PM da sessão pós-pregão (TradAvrgPric, o
            # único preço que a fita carrega), OSC. é o PM contra o
            # FECHAMENTO À VISTA do mesmo pregão (cotahist — a leitura
            # "aonde o after-market fechou contra o pregão regular"),
            # e MÍN/MÁX seguem o honesto "—" (a fita não os carrega —
            # nenhum preenchimento existe, a nota diz por quê).
            try:
                self._ah_fill_ohlc(latest_rows, session=latest)
            except Exception:
                pass
            rows: list[dict[str, Any]] = []
            for t, m in latest_rows.items():
                root = _norm_root(t)
                last, osc, vol = m["last"], m["osc"], m["vol"]
                rows.append({
                    "ticker": t, "root": root,
                    "name": name_by_root.get(root, ""),
                    "mains": mains_by_root.get(root) or [],
                    "last": last, "osc": osc,
                    "min": m["min"], "max": m["max"],
                    "avg": m["avg"], "qty": m["qty"], "vol": vol,
                    "last_br": (_fmt_num(last, decimals=2)
                               if last is not None else "—"),
                    "osc_br": (_fmt_num(osc, decimals=2) + "%"
                               if osc is not None else "—"),
                    "osc_dir": (1 if (osc or 0) > 0 else
                                (-1 if (osc or 0) < 0 else 0)),
                    "min_br": (_fmt_num(m["min"], decimals=2)
                               if m["min"] is not None else "—"),
                    "max_br": (_fmt_num(m["max"], decimals=2)
                               if m["max"] is not None else "—"),
                    "avg_br": (_fmt_num(m["avg"], decimals=2)
                               if m["avg"] is not None else "—"),
                    "qty_br": (_fmt_num(m["qty"], decimals=0)
                               if m["qty"] is not None else "—"),
                    "vol_br": (_fmt_num(vol, decimals=2)
                               if vol is not None else "—"),
                    "root_color": _root_color(t),
                    # [v2.2.1.9] the REGULAR scheme (the user's ask:
                    # "apply regular color schme for tickers, its just
                    # a random rainbow at the moment, apply colors if
                    # its 3,4 unit, bdr, fii, etc") — the class suffix
                    # paints the same 3/4/11/31-39 palette everywhere
                    # else rides; the renderer prefers it over the
                    # root hue (None → neutral, never the rainbow).
                    "suffix_color": _suffix_color(t),
                    "last_pill": _pill(last),
                })
            rows.sort(key=lambda d: (-(d["vol"] or 0.0), d["ticker"]))
            out["rows"] = rows
            # [1.0.0.63 → 1.0.0.70] THE MARKET EVOLUTION CHART — the
            # company chart's own shape, market-wide, with the .70
            # COMPOSITE the user asked for ("i want to use compose
            # average with weight of freefloat to make the data
            # display on chart, like we did on /webui/tendencias/
            # preco, instead of Σ"): the QTD (negócios) Σ stays as the
            # company's teal BAR COLUMNS on the left axis (the
            # market-size context), and the price read is now the
            # CHAIN-LINKED FREE-FLOAT COMPOSITE of the tickers that
            # traded in the after-market (the same engine 💵 Preço
            # rides — each ticker's after-market PM weighted by its
            # CVM FRE free float, chained by daily returns, no
            # steps). The qty-weighted PM line the .63 carried is
            # retired ("instead of Σ").
            dts = sorted(by_date)
            if len(dts) >= 2:
                _ffw, _ = self._ff_weights()
                _cbs: dict[str, dict[str, float]] = {}
                for t2, dd in px_by_tk.items():
                    if _ffw.get(t2):
                        _cbs[t2] = dict(dd)
                _chain = self._chain_composite(_cbs, _ffw)
                _comp = None
                if not _chain.get("empty"):
                    _by_d = dict(zip(_chain["dates"],
                                     _chain["levels"]))
                    _comp = [None if d not in _by_d
                             else round(_by_d[d], 2) for d in dts]
                out["chart"] = {
                    "type": "bar",
                    "data": {"labels": dts, "datasets": (
                        [
                            {"label": "Qtd (negócios) Σ",
                             "type": "bar",
                             "data": [round(by_date[d]["qty"], 0)
                                      for d in dts],
                             "backgroundColor":
                                 "rgba(13,148,136,0.45)",
                             "borderColor": "#0d9488",
                             "borderWidth": 1,
                             "yAxisID": "y", "order": 4},
                        ] + (
                            [{"label": "Composto (free float) — R$",
                              "type": "line",
                              "data": _comp,
                              "borderColor": "#64748b",
                              "borderWidth": 1.5,
                              "borderDash": [6, 4], "pointRadius": 0,
                              "tension": 0.25, "fill": False,
                              "spanGaps": True, "yAxisID": "y1",
                              "order": 1}]
                            if _comp else []))}}
                out["chart_title"] = (
                    "Evolução do pós-pregão — composto ponderado por "
                    "free float")
                out["chart_note"] = (
                    "A sessão pós-pregão de TODO o mercado, um ponto "
                    "por pregão sincronizado (after_hours.db): o "
                    "COMPOSTO do after-market (LINHA tracejada, eixo "
                    "dir.) — o PM de cada papel ponderado pelo seu "
                    "free float (CVM FRE), encadeado pelos retornos "
                    "diários como o 💵 Preço (sem degraus; quem não "
                    "printa não move o nível) — e a Σ da quantidade "
                    "negociada como COLUNAS (eixo esq., o tamanho da "
                    "sessão). Cada (ticker, pregão) deduplicado pelo "
                    "maior (volume, qtd); papéis sem free float "
                    "declarado ficam fora do composto.")
                if _comp and _chain.get("jumped"):
                    _jnames = ", ".join(sorted(
                        {f"{_j[0]} ({_j[1]})" for _j
                         in _chain["jumped"][:8]}))
                    out["chart_note"] += (
                        " ⚠️ Salto ≥2× no recorte (o retorno do dia "
                        "fica fora): " + _jnames
                        + ("…" if len(_chain["jumped"]) > 8 else "")
                        + ".")
        except Exception as e:
            from webui.services.extra.extra import _market_read_error
            _market_read_error("_extra_after_hours_rows", e)
            out["rows"] = []
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _extra_after_hours_paper_rows(self, out: dict[str, Any],
                                      paper: str) -> None:
        """[1.0.0.19] 🌙 After Hours — O DEPOIS DO PREGÃO DO PAPEL (the
        BDI pick "ConsolidatedTradesRVAfter — o after-market que o
        cotahist não separa"): after_hours.db per PAPER, ONE row per
        RECENT SESSION (the pane's ?sub=after_hours:PETR4 deep link —
        the market-wide table above answers the bare sub).

        The fence is the company read's own ([v2.2.1.11]): the LIKE
        rides the issuer ROOT (PETR% — the indexed own-ticker query)
        and the row's ticker must BE the page's paper (PETR3 is
        PETR3's reading; a termo PETR4T or an option PETR4L260 never
        rides either). The session key normalizes [:10] at the source
        (the v2.2.1.13 rule) and the (ticker × session) dedup keeps
        ONE row per session — the largest financial volume, TradQty
        as the tie-break (the same winner rule the market read
        owns). Cheap by contract: the indexed LIKE + LIMIT never
        scans the table, and the window caps the answer at the newest
        _AH_SESSIONS pregões; a paper without after-market prints
        answers the honest EMPTY (the pane's own state, "sem
        after-market para o papel").
        """
        from webui.services.extra.extra import _br_float, _norm_root
        out["paper"] = paper
        out["src_note"] = (
            "Fonte after_hours.db (B3 API — TradeInformationConsolidated"
            "AfterHours, o resgate BDI ConsolidatedTradesRVAfter — o "
            "after-market que o cotahist não separa; a sessão "
            "pós-pregão). Sincronize a fonte b3-api-after-hours na "
            "página Sincronização se faltar dados.")
        root = _norm_root(paper)
        rest = paper[len(root):] if root else ""
        # the share-class shape (ROOT+digits): a malformed drift
        # (PETRAT · PETR4T · PETR4L260) answers the honest empty,
        # never a reading it does not own.
        if not (root and len(root) >= 3 and rest.isdigit()):
            out["rows"] = []
            return
        conn = self._src_connect("after_hours")
        if conn is None:
            out["db_missing"] = True
            out["rows"] = []
            return
        try:
            # [1.0.0.19] THE SCHEMA SNIFF (extra.py's own helper) —
            # after_hours.db wears two shapes (the legacy OHLC route
            # vs the BDI rescue's avg-only); the per-paper read rides
            # the shape the db carries instead of throwing on the
            # columns the rescue table never had.
            from webui.services.extra.extra import _ah_read_columns, _ah_row
            _cols = _ah_read_columns(conn)
            if _cols is None:
                _cols = ["TckrSymb", "RptDt", "TradAvrgPric",
                         "FinInstrmQty", "NtlFinVol"]
            _best: dict[str, tuple[tuple[float, float],
                                   tuple[Any, ...]]] = {}
            for r in conn.execute(
                "SELECT " + ", ".join(_cols) +
                " FROM after_hours WHERE TckrSymb LIKE ?"
                " ORDER BY RptDt DESC LIMIT ?",
                (root + "%", _AH_ROW_CAP),
            ).fetchall():
                t = str(r[0] or "").strip().upper()
                # [v2.2.1.11] THE OWN-TICKER FENCE — the reading is the
                # PAPER's own (a sibling class is its own page's data).
                if t != paper:
                    continue
                d = str(r[1] or "")[:10]
                if not d:
                    continue
                _m = _ah_row(_cols, r)
                _rk = (_m["vol"] or 0.0, _m["qty"] or 0.0)
                cur = _best.get(d)
                if cur is None or _rk > cur[0]:
                    _best[d] = (_rk, _m)
            sessions = sorted(_best, reverse=True)[:_AH_SESSIONS]
            rows: list[dict[str, Any]] = []
            for d in sessions:
                # [1.0.0.19] the row is the SHAPE-MAPPED dict (the raw
                # tuple's indices differ per schema — the legacy OHLC
                # vs the BDI avg-only).
                r = _best[d][1]
                last, osc, vol = r["last"], r["osc"], r["vol"]
                rows.append({
                    "d": d, "d_br": _fmt_date(d),
                    "last": last,
                    "last_br": (_fmt_num(last, decimals=2)
                                if last is not None else "—"),
                    "last_pill": _pill(last),
                    "osc": osc,
                    "osc_br": (_fmt_num(osc, decimals=2) + "%"
                               if osc is not None else "—"),
                    "osc_dir": (1 if (osc or 0) > 0 else
                                (-1 if (osc or 0) < 0 else 0)),
                    "min": r["min"], "max": r["max"],
                    "avg": r["avg"],
                    "qty": r["qty"], "vol": vol,
                    "min_br": (_fmt_num(r["min"], decimals=2)
                               if r["min"] is not None else "—"),
                    "max_br": (_fmt_num(r["max"], decimals=2)
                               if r["max"] is not None else "—"),
                    "avg_br": (_fmt_num(r["avg"], decimals=2)
                               if r["avg"] is not None else "—"),
                    "qty_br": (_fmt_num(r["qty"], decimals=0)
                               if r["qty"] is not None else "—"),
                    "vol_br": (_fmt_num(vol, decimals=2)
                               if vol is not None else "—"),
                })
            if rows:
                out["session_br"] = rows[0]["d_br"]
            out["rows"] = rows
        except Exception:
            out["rows"] = []
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ── [1.0.0.10] 🎛️ Opções + 🤝 Empréstimos — the market-wide panes ──

    def _extra_options_rows(self, out: dict[str, Any],
                            name_by_root: dict[str, str],
                            mains_by_root: dict[str, list[str]]) -> None:
        """[1.0.0.10] 🎛️ Opções — the MARKET-WIDE options book, latest
        session (derivatives.db, segmentos EQUITY CALL/PUT — the same
        source the company Opções tab reads). ONE row per UNDERLYING
        (the Asst root): the day's series count, the CALL and PUT open
        interest (TtlPos) totals, and the coverage split (covered ×
        uncovered) — the market's options landscape in ~195 rows
        (live 2026-12-17: 195 underlyings, 39.5k series).
        """
        from webui.services.extra.extra import _br_float, _norm_root, _root_color
        out["src_note"] = ("Fonte derivatives.db (B3 API — "
                           "DerivativesOpenPosition, segmentos EQUITY "
                           "CALL/PUT) — a mesma fonte da aba Opções da "
                           "página da empresa; um registro por "
                           "ativo-objeto, o pregão mais recente.")
        conn = self._src_connect("derivatives")
        if conn is None:
            out["db_missing"] = True
            return
        try:
            # [1.0.0.65] THE MEMO ANSWERS FIRST (openai P2-2 on the
            # .64 reviews — RAN the sequence: the MAX(substr(RptDt))
            # query ran BEFORE the memo lookup, so every WARM render
            # paid one full derivatives scan AND a sync committing
            # between the two could store the walk under the
            # post-sync stamp while its "latest" still read the
            # pre-sync pregão — the memoized table could then MISS
            # the new session's rows forever). The walk's latest now
            # rides the payload: a warm hit answers ZERO source
            # queries, and the miss branch reads latest AFTER the
            # signature capture — no race window left.
            _walk = self._walk_memo_get("extra_options", "derivatives")
            if _walk is None:
                # [1.0.0.64] the PRE-READ stamp (the walk-memo put's
                # own race fix — z.ai P2-1/openai P2)
                _sig = self._src_walk_signature("derivatives")
                mx = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM derivatives"
                    " WHERE SgmtNm = 'EQUITY CALL'"
                    " OR SgmtNm = 'EQUITY PUT'"
                ).fetchone()
                latest = (mx[0] if mx else None) or ""
                if not latest:
                    return
                # [1.0.0.62 → 1.0.0.63] THE ONE DEDUPED WALK — the
                # source table has NO primary key (the termo pane's
                # own class: a duplicate (symbol, session) row
                # double-counted the table's series and the chart's
                # Σ alike). ONE (date, symbol) winner — the greatest
                # (TtlPos, covered+uncovered, covered, uncovered) —
                # feeds BOTH the latest-session table and the market
                # evolution chart. [1.0.0.63] THE FULL-RANK TIE-BREAK
                # (openai P2 · z.ai P3: the .62 rank could TIE —
                # equal TtlPos and equal covered+uncovered SUM over a
                # DIFFERENT split — and the first row the scan
                # happened to return won; no ORDER BY rides the read,
                # so the scan order itself is arbitrary): the split
                # (covered, then uncovered) joins the rank, and the
                # raw row's own string tuple is the final compare —
                # the winner is deterministic regardless of the
                # table's scan order.
                # [1.0.0.64] THE DATE-BATCHED WALK (openai P2 — the
                # cold walk materialized the WHOLE history: the
                # fetchall list + the best dict + the aggregates, at
                # 250 pregões × ~39.5k series ≈ 10M row identities
                # in Python): the read rides ONE cursor ORDER BY the
                # date and folds ONE DATE'S winners at a time — same-
                # date duplicates stay contiguous (the rank's own
                # winner is untouched), and the peak drops from the
                # whole history to one pregão's rows.
                best: dict[tuple[str, str],
                           tuple[tuple[float, float, float, float],
                                 tuple[Any, ...]]] = {}
                # [1.0.0.65] THE ASST-CONFLICT QUARANTINE (openai
                # P3-5 on the .64 reviews: the dedup identity is
                # (date, symbol) and its final tie-break compared
                # the raw row as strings — two duplicates with equal
                # numeric rank but DISAGREEING Asst answered
                # whichever underlying won a string comparison:
                # deterministic, but not a decision about the DATA.
                # An equal-rank Asst conflict now QUARANTINES the
                # identity (out of the table AND the chart Σ) and
                # the note names it — never a silent assignment).
                asst_conflicts: set[tuple[str, str]] = set()
                # the per-underlying aggregates — Asst carries the
                # underlying root (PETR serves PETR4D271 +
                # PETR4A271…); TtlPos is the open interest per series.
                # The LATEST session's winners own the table.
                agg: dict[str, dict[str, Any]] = {}
                # [1.0.0.62] THE PER-PREGÃO MARKET Σ — the chart's own
                # aggregates (séries + contratos per side, every
                # pregão the sync retained; the termo pane's
                # market-evolution precedent, the company evolucao
                # chart's own idiom).
                by_date: dict[str, dict[str, float]] = {}
                # [1.0.0.70] THE PER-PREGÃO UNDERLYING SETS — the
                # free-float composite's own universe (the .70 ask:
                # the options market read through the price composite
                # of the underlyings that actually CARRY a book that
                # pregão, weighted by each one's CVM FRE free float)
                assts_by_date: dict[str, set] = {}

                def _fold_date(d: str, winners: dict) -> None:
                    """One date's deduped winners → the two
                    aggregates (never holding more than this one
                    date's rank rows). The .65 quarantined identities
                    (an Asst conflict) never ride either aggregate."""
                    m = by_date.setdefault(
                        d, {"call_s": 0.0, "put_s": 0.0,
                            "call_oi": 0.0, "put_oi": 0.0})
                    _as = assts_by_date.setdefault(d, set())
                    if d != latest:
                        for (_dd, _sym), (_rk, r) in winners.items():
                            if (_dd, _sym) in asst_conflicts:
                                continue
                            _as.add(str(r[1] or "").strip().upper())
                            if (str(r[3] or "").strip().upper()
                                    == "EQUITY CALL"):
                                m["call_s"] += 1
                                m["call_oi"] += (_br_float(r[4])
                                                 or 0.0)
                            else:
                                m["put_s"] += 1
                                m["put_oi"] += (_br_float(r[4])
                                                or 0.0)
                        return
                    for (_dd, _sym), (_rk, r) in winners.items():
                        if (_dd, _sym) in asst_conflicts:
                            continue
                        asst = str(r[1] or "").strip().upper()
                        if not asst:
                            continue
                        _as.add(asst)
                        is_call = (str(r[3] or "").strip().upper()
                                   == "EQUITY CALL")
                        ttl = _br_float(r[4]) or 0.0
                        if is_call:
                            m["call_s"] += 1
                            m["call_oi"] += ttl
                        else:
                            m["put_s"] += 1
                            m["put_oi"] += ttl
                        a = agg.setdefault(asst, {
                            "series": 0, "call_oi": 0.0,
                            "put_oi": 0.0, "covd": 0.0, "uncvd": 0.0})
                        a["series"] += 1
                        if is_call:
                            a["call_oi"] += ttl
                        else:
                            a["put_oi"] += ttl
                        a["covd"] += (_br_float(r[5]) or 0.0)
                        a["uncvd"] += (_br_float(r[6]) or 0.0)

                cur_d: str | None = None
                # [1.0.0.65] the walk rides the STREAM door (the
                # engine-agnostic cursor — FETCH pages on the
                # external PostgreSQL, lazy rows on SQLite)
                for r in self._walk_cursor(conn,
                    "SELECT substr(RptDt, 1, 10), Asst, TckrSymb,"
                    " SgmtNm, TtlPos, CvrdQty, UcvrdQty"
                    " FROM derivatives"
                    " WHERE (SgmtNm = 'EQUITY CALL'"
                    "  OR SgmtNm = 'EQUITY PUT')"
                    " AND Asst IS NOT NULL AND TRIM(Asst) != ''"
                    " ORDER BY RptDt"
                ):
                    d = str(r[0] or "")[:10]
                    sym = str(r[2] or "").strip().upper()
                    if not (d and sym):
                        continue
                    if cur_d is None:
                        cur_d = d
                    elif d != cur_d:
                        _fold_date(cur_d, best)
                        best = {}
                        cur_d = d
                    cvrd = _br_float(r[5]) or 0.0
                    uncvrd = _br_float(r[6]) or 0.0
                    rank = (_br_float(r[4]) or 0.0,
                            cvrd + uncvrd, cvrd, uncvrd)
                    # the final compare — the raw row as strings (a
                    # fixed, order-independent key; None rides "")
                    rkey = tuple(("" if x is None else str(x))
                                 for x in r)
                    cur = best.get((d, sym))
                    if (cur is not None and rank == cur[0]
                            and str(r[1] or "").strip().upper()
                            != str(cur[1][1] or "").strip().upper()):
                        # [1.0.0.65] the equal-rank ASST CONFLICT —
                        # quarantine (never the string-compare pick)
                        asst_conflicts.add((d, sym))
                        continue
                    if cur is None or (rank, rkey) > (cur[0], cur[1]):
                        # [1.0.0.65] the stored winner rides the
                        # STRING tuple (the rank-tie compare needs a
                        # tuple on both sides — the .64 stored the
                        # raw row, and a rank tie over SQLite raised
                        # TypeError before the tie-break ever ran:
                        # Row does not compare with tuple; the fold
                        # reads indexes, which both shapes answer)
                        best[(d, sym)] = (rank, rkey)
                if cur_d is not None:
                    _fold_date(cur_d, best)
                    best = {}
                _walk = {"latest": latest, "agg": agg,
                         "by_date": by_date,
                         "assts_by_date": {
                             d: set(s) for d, s in assts_by_date.items()},
                         "asst_conflicts": sorted(asst_conflicts)}
                self._walk_memo_put("extra_options", "derivatives",
                                    _walk, sig=_sig)
            else:
                # [1.0.0.64] THE COPY SYMMETRY (z.ai P2-1's tail): the
                # hit path deep-copied by_date's inner dicts but only
                # shallow-copied agg — both copy the same depth now
                # (the render is read-only today; the contract says it
                # stays that way).
                _walk = {"latest": _walk["latest"],
                         "agg": {k: dict(v) for k, v in
                                 _walk["agg"].items()},
                         "by_date": {d: dict(m) for d, m in
                                     _walk["by_date"].items()},
                         "assts_by_date": {
                             d: set(s) for d, s in
                             (_walk.get("assts_by_date")
                              or {}).items()},
                         "asst_conflicts": list(
                             _walk.get("asst_conflicts") or [])}
            agg = _walk["agg"]
            by_date = _walk["by_date"]
            latest = _walk["latest"]
            # [1.0.0.65] the session header reads the walk's own
            # latest (the memo-first restructure) — a warm hit answers
            # it with zero source queries
            out["session_br"] = _fmt_date(latest)
            # [1.0.0.65] THE ASST-CONFLICT DISCLOSURE (openai P3-5):
            # the quarantined identities name themselves in the pane's
            # own source note — a conflicted series never silently
            # rode a string-compare winner
            _conf = _walk.get("asst_conflicts") or []
            if _conf:
                _names = ", ".join(
                    f"{s} ({d})" for d, s in _conf[:8])
                out["src_note"] = (out.get("src_note", "")
                    + " ⚠️ Séries em quarentena (duplicadas com rank "
                    "igual e ativo-objeto DIVERGENTE — ficam fora da "
                    "tabela e do Σ): " + _names
                    + ("…" if len(_conf) > 8 else ""))
                out["asst_conflicts"] = [f"{s} ({d})"
                                         for d, s in _conf]
            rows: list[dict[str, Any]] = []
            for asst, a in agg.items():
                root = _norm_root(asst) or asst
                total = a["call_oi"] + a["put_oi"]
                # the PC ratio (put/call — the options market's own
                # sentiment read) + the coverage share
                pc = ((a["put_oi"] / a["call_oi"])
                      if a["call_oi"] else None)
                covd_total = a["covd"] + a["uncvd"]
                cov_sh = ((a["covd"] / covd_total * 100.0)
                          if covd_total else None)
                rows.append({
                    "ticker": asst, "root": root,
                    "name": name_by_root.get(root, ""),
                    "mains": mains_by_root.get(root) or [],
                    "series": a["series"],
                    "call_oi": a["call_oi"], "put_oi": a["put_oi"],
                    "total": total, "pc": pc, "cov_sh": cov_sh,
                    "series_br": _fmt_num(a["series"], decimals=0),
                    "call_br": _fmt_num(a["call_oi"], decimals=0),
                    "put_br": _fmt_num(a["put_oi"], decimals=0),
                    "total_br": _fmt_num(total, decimals=0),
                    "pc_br": (_fmt_num(pc * 100.0, decimals=1) + "%"
                              if pc is not None else "—"),
                    "cov_br": (_fmt_num(cov_sh, decimals=1) + "%"
                               if cov_sh is not None else "—"),
                    "root_color": _root_color(asst),
                    "suffix_color": _suffix_color(asst),
                })
            rows.sort(key=lambda d: (-(d["total"]), d["ticker"]))
            out["rows"] = rows
            # [1.0.0.62 → 1.0.0.70] THE MARKET EVOLUTION CHART — the
            # company workbook's combo, market-wide, with the .70
            # COMPOSITE the user asked for ("i want to use compose
            # average with weight of freefloat to make the data
            # display on chart, like we did on /webui/tendencias/
            # preco, instead of Σ"): the price read is the CHAIN-
            # LINKED FREE-FLOAT COMPOSITE of the underlyings that
            # CARRY a book that pregão (each underlying's cotahist
            # close weighted by its CVM FRE free float, chained by
            # daily returns — the same engine 💵 Preço rides), and
            # the CONTRATOS calls/puts lines stay as the market's
            # own context (eixo dir.). The séries bars the .62
            # carried are retired ("instead of Σ").
            dts = sorted(by_date)
            if len(dts) >= 2:
                _comp = None
                _chain = {}
                try:
                    _assts_by_date = _walk.get("assts_by_date") or {}
                    _universe = sorted({a for s in
                                         _assts_by_date.values()
                                         for a in s})
                    if _universe:
                        from webui.services.extra.extra import (
                            _spot_closes)
                        _ffw, _ = self._ff_weights()
                        _spot = _spot_closes([
                            u for u in _universe if _ffw.get(u)])
                        _cbs: dict[str, dict[str, float]] = {}
                        for d2 in dts:
                            for a in (_assts_by_date.get(d2) or ()):
                                close = (_spot.get(a) or {}).get(d2)
                                if close is not None:
                                    _cbs.setdefault(
                                        a, {})[d2] = float(close)
                        _chain = self._chain_composite(_cbs, _ffw)
                        if not _chain.get("empty"):
                            _by_d = dict(zip(_chain["dates"],
                                             _chain["levels"]))
                            _comp = [None if d2 not in _by_d
                                     else round(_by_d[d2], 2)
                                     for d2 in dts]
                except Exception:
                    _comp = None
                _ds: list[dict[str, Any]] = [
                    {"label": "Contratos calls", "type": "line",
                     "data": [by_date[d2]["call_oi"] for d2 in dts],
                     "borderColor": "#22c55e", "pointRadius": 0,
                     "tension": 0.15, "spanGaps": True,
                     "yAxisID": "y", "order": 2},
                    {"label": "Contratos puts", "type": "line",
                     "data": [by_date[d2]["put_oi"] for d2 in dts],
                     "borderColor": "#ef4444", "pointRadius": 0,
                     "tension": 0.15, "spanGaps": True,
                     "yAxisID": "y", "order": 1},
                ]
                if _comp is not None:
                    _ds.append({
                        "label": "Composto ativos-objeto (free "
                                 "float) — R$",
                        "type": "line", "data": _comp,
                        "borderColor": "#0d9488", "borderWidth": 2.5,
                        "pointRadius": 0, "tension": 0.15,
                        "fill": False, "spanGaps": True,
                        "yAxisID": "y1", "order": 0})
                out["chart"] = {
                    "type": "bar",
                    "data": {"labels": dts, "datasets": _ds}}
                out["chart_title"] = (
                    "Opções — composto dos ativos-objeto ponderado "
                    "por free float")
                out["chart_note"] = (
                    "O mercado de opções de TODO o pregão: o COMPOSTO "
                    "DOS ATIVOS-OBJETO (LINHA teal, eixo dir.) — o "
                    "fechamento à vista de cada ativo-objeto com livro "
                    "no pregão, ponderado pelo seu free float (CVM "
                    "FRE) e encadeado pelos retornos diários como o 💵 "
                    "Preço (sem degraus; quem não printa não move o "
                    "nível) — e os contratos em aberto por lado "
                    "(linhas verde = calls · vermelha = puts, eixo "
                    "esq.). Um ponto por pregão sincronizado da fonte "
                    "b3_derivatives; cada (símbolo, pregão) "
                    "deduplicado pelo maior TtlPos; ativos sem free "
                    "float declarado ficam fora do composto.")
                if _comp is not None and _chain.get("jumped"):
                    _jnames = ", ".join(sorted(
                        {f"{_j[0]} ({_j[1]})" for _j
                         in _chain["jumped"][:8]}))
                    out["chart_note"] += (
                        " ⚠️ Salto ≥2× no recorte (o retorno do dia "
                        "fica fora): " + _jnames
                        + ("…" if len(_chain["jumped"]) > 8 else "")
                        + ".")
                # [1.0.0.63] THE RAZÃO CALL/PUT TWIN (the user's ask:
                # "try to also create chart like
                # /webui/company/PTBL3/opcoes/evolucao — Razão
                # Call/Put") — the company workbook's ratio chart,
                # market-wide: ONE column per pregão in the rule's own
                # color (verde > 1 · amarela = 1 · vermelha < 1 — the
                # nº de séries calls ÷ puts, exactly the company's
                # ratio), and the market's own diff (Σ contratos
                # calls − puts, the contracts twin of the company's
                # "diff composto" R$ line) on the right axis.
                from webui.services.opcoes.options import (
                    _COLOR_DIFF, _COLOR_RATIO_G, _COLOR_RATIO_R,
                    _COLOR_RATIO_Y)
                ratios = [
                    (round(by_date[d2]["call_s"] / by_date[d2]["put_s"],
                           2)
                     if by_date[d2]["put_s"] else None)
                    for d2 in dts]
                chart_b = {
                    "type": "bar",
                    "data": {"labels": dts, "datasets": [
                        {"label": "Razão (C/P)", "type": "bar",
                         "data": ratios,
                         # [1.0.0.64] THE COMPANY'S OWN COUNT-COMPARE
                         # (openai P3: the .63 twin keyed the RULE on
                         # the ratio VALUE — a no-puts session read
                         # None and painted RED, "below 1", while the
                         # company page it was copied from compares
                         # the COUNTS and paints it green): the color
                         # now rides call_s vs put_s exactly like the
                         # company chart — calls > puts → verde,
                         # iguais → amarela, calls < puts → vermelha.
                         "backgroundColor": [
                             (_COLOR_RATIO_G
                              if by_date[d2]["call_s"]
                              > by_date[d2]["put_s"]
                              else _COLOR_RATIO_Y
                              if by_date[d2]["call_s"]
                              == by_date[d2]["put_s"]
                              else _COLOR_RATIO_R)
                             for d2 in dts],
                         "yAxisID": "y", "order": 5, "borderWidth": 0},
                        {"label": "Diff contratos (C−P)", "type": "line",
                         "data": [round(by_date[d2]["call_oi"]
                                        - by_date[d2]["put_oi"], 0)
                                  for d2 in dts],
                         "borderColor": _COLOR_DIFF,
                         "yAxisID": "y1", "order": 1,
                         "pointRadius": 0, "pointHoverRadius": 3,
                         "borderWidth": 2, "spanGaps": True},
                    ]},
                    "options": {"scales": {
                        "x": {"ticks": {"maxTicksLimit": 12}},
                        "y": {"beginAtZero": True, "position": "left",
                              "title": {"display": True,
                                        "text": "Razão (C/P)"}},
                        "y1": {"position": "right",
                               "grid": {"drawOnChartArea": False},
                               "title": {"display": True,
                                         "text": "Contratos"}},
                    }},
                }
                out["charts"] = [
                    {"title": out["chart_title"],
                     "note": out["chart_note"],
                     "chart": out["chart"]},
                    {"title": "Razão Call/Put — mercado",
                     "note": (
                         "Uma coluna por pregão na COR DA REGRA (verde "
                         "com mais séries calls que puts, amarela "
                         "empatada, vermelha com mais puts — a mesma "
                         "comparação de contagens da página da "
                         "empresa, eixo esq.) e a diferença de "
                         "contratos em aberto (Σ calls − Σ puts, eixo "
                         "dir.) — a leitura de sentimento do mercado "
                         "de opções inteiro."),
                     "chart": chart_b},
                ]
        except Exception as e:
            from webui.services.extra.extra import _market_read_error
            _market_read_error("_extra_options_rows", e)
            out["rows"] = []
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _extra_lending_rows(self, out: dict[str, Any],
                            name_by_root: dict[str, str],
                            mains_by_root: dict[str, list[str]]) -> None:
        """[1.0.0.10] 🤝 Empréstimos — the MARKET-WIDE securities-lending
        book, latest session (lending.db, the BDI 'Empréstimos de
        ativos' chapter — the same source the company 🤝 Empréstimos
        tab reads). ONE row per TICKER: the Total row's StockBalance
        (the lent quantity) + Balance (the financial position) — the
        [1.0.0.10] total-row semantics (never the components+Total
        double sum), per ticker per session.
        """
        from webui.services.extra.extra import _br_float, _norm_root, _root_color
        out["src_note"] = ("Fonte lending.db (B3 API — BTBLendingOpen"
                           "Position, o capítulo 'Empréstimos de ativos' "
                           "do portal BDI) — a mesma fonte da aba 🤝 "
                           "Empréstimos da página da empresa; um "
                           "registro por ticker, o pregão mais recente. "
                           "O preço médio de cada ticker segue a regra "
                           "de completude da aba 🤝 (a média ponderada "
                           "dos três componentes quando o pregão os "
                           "traz com preço; a razão saldo ÷ qtd da "
                           "linha TOTAL do BDI quando não).")
        conn = self._src_connect("lending")
        if conn is None:
            out["db_missing"] = True
            return
        try:
            # [1.0.0.65] THE MEMO ANSWERS FIRST (openai P2-2 on the
            # .64 reviews — the lending twin of the options pane's
            # fix: the MAX(substr(RptDt)) query ran BEFORE the memo
            # lookup, so every warm render paid a full lending scan
            # and a mid-window sync could store the walk's stale
            # "latest" under the post-sync stamp). The walk's latest
            # rides the payload (it always did — the .64 payload
            # shape keeps it); the miss branch reads latest AFTER the
            # signature capture.
            _walk = self._walk_memo_get("extra_lending", "lending")
            if _walk is None:
                # [1.0.0.64] the PRE-READ stamp (the walk-memo put's
                # own race fix — z.ai P2-1/openai P2)
                _sig = self._src_walk_signature("lending")
                mx = conn.execute(
                    "SELECT MAX(substr(RptDt, 1, 10)) FROM"
                    " lending_open_positions"
                ).fetchone()
                latest = (mx[0] if mx else None) or ""
                if not latest:
                    return
            # [1.0.0.11] THE SHARED TOTAL-ROW RESOLUTION — the combined
            # review's P2-6: this market-wide pane kept whichever Total
            # row the query happened to process LAST (last-wins) while the
            # company pane summed every Total row — the two surfaces could
            # disagree on the same ticker. ONE rule now: the session's
            # Total rows resolve through the SAME pure helper
            # (_resolve_lending_total — identical duplicates collapse,
            # conflicts pick the greatest (qty, val) deterministically),
            # and the PM is the components' quantity-weighted price (the
            # user's own rule, the company pane's exact twin).
            from webui.services.extra.extra import (
                _lending_pm, _norm_market, _resolve_lending_total,
            )
            # [1.0.0.62] THE ALL-DATES WALK — the table reads the
            # LATEST session (one row per ticker, the same shared
            # Total-row resolution); the MARKET CHART (the user's ask:
            # "i want charts like from company option page
            # /webui/company/SAPR4/emprestimos as well") reads EVERY
            # pregão retained — one (date, ticker) resolution per
            # point, the same _resolve_lending_total rule, never a
            # components+Total double sum.
            # the per-(date, ticker) resolved totals
            # [1.0.0.63] THE WALK MEMO — openai P3/z.ai's bench: the
            # all-history walk re-read every lending row per render;
            # it runs ONCE per lending stamp now. The per-date
            # per-ticker resolved quantities keep their OWN bucket
            # (qtys_by_date) — the MEDIAN the user's chart asked for
            # needs the cross-section, not the Σ.
            # [1.0.0.64] THE DEAD PRE-SCAN RETIRED (openai P2: the
            # .63 left a full-table scan + grouping BEFORE the memo
            # lookup — its results were shadowed by the miss branch's
            # own re-scan, so a WARM hit still paid one full history
            # read per render); the DnrAvrgRate taxa walk joins the
            # memo payload too (openai P2's second leg — it re-read
            # loan_balances on every render; a warm hit now answers
            # ZERO historical scans).
            # [1.0.0.65] the lookup itself moved ABOVE (the memo-first
            # restructure) — the miss branch's walk body follows.
            if _walk is None:
                by_dt_tk: dict[tuple[str, str], list[dict]] = {}
                names: dict[str, str] = {}
                # [1.0.0.65] the walk rides the STREAM door (the
                # .64 openai P2-1 twin — this read was an explicit
                # .fetchall() on the external adapter)
                for r in self._walk_cursor(conn,
                    "SELECT substr(RptDt, 1, 10), TckrSymb, Company,"
                    " Market, StockBalance, AvgPric, Balance"
                    " FROM lending_open_positions"
                    " ORDER BY TckrSymb",
                ):
                    d = str(r[0] or "")[:10]
                    tk = str(r[1] or "").strip().upper()
                    if not (d and tk):
                        continue
                    qty = _br_float(r[4]) or 0.0
                    avg = _br_float(r[5])
                    val = _br_float(r[6]) or 0.0
                    by_dt_tk.setdefault((d, tk), []).append(
                        {"market": str(r[3] or "").strip(), "qty": qty,
                         "avg": avg, "val": val})
                    names.setdefault(tk, str(r[2] or "").strip())
                per_tk: dict[str, dict[str, Any]] = {}
                qtys_by_date: dict[str, list[float]] = {}
                mkt_day: dict[str, dict[str, float]] = {}
                # [1.0.0.70] THE PER-(pregão, ticker) PM SERIES — the
                # free-float composite's own input (each ticker's
                # resolved lent-share price per pregão — the Total
                # row's own ratio, the same completeness rule the
                # table's PM rides)
                pm_by_tk: dict[str, dict[str, float]] = {}
                for (d, tk), sess in by_dt_tk.items():
                    comps = [r for r in sess
                             if _norm_market(r["market"]) != "total"]
                    trow, _note = _resolve_lending_total(sess)
                    if trow is not None:
                        qty = trow["qty"] or 0.0
                        val = trow["val"] or 0.0
                    else:
                        qty = sum((r["qty"] or 0.0) for r in comps)
                        val = sum((r["val"] or 0.0) for r in comps)
                    _pm = _lending_pm(comps, trow)[0]
                    if _pm is None and qty:
                        _pm = (val / qty) if qty else None
                    if _pm is not None and qty:
                        pm_by_tk.setdefault(tk, {})[d] = _pm
                    if d == latest:
                        dd = per_tk.setdefault(tk, {
                            "name": names.get(tk, ""), "rows": sess,
                            "qty": qty, "val": val, "has_total":
                                trow is not None, "comps": comps})
                        dd.update({"qty": qty, "val": val,
                                   "has_total": trow is not None})
                    m = mkt_day.setdefault(d, {"qty": 0.0, "val": 0.0})
                    m["qty"] += qty
                    m["val"] += val
                    qtys_by_date.setdefault(d, []).append(qty)
                # the donor-rate aggregates — the chart's right-axis
                # series (BTBLoanBalance, same lending db, same stamp)
                # [1.0.0.70] PER-TICKER RATES — the taxa line reads
                # the FREE-FLOAT-WEIGHTED average now (the user's
                # ask: "use compose average with weight of freefloat
                # … instead of Σ" — the same weights the composite
                # rides), the simple mean kept as the fallback when a
                # ticker carries no declared free float
                taxa_day: dict[str, list[float]] = {}
                taxa_ff: dict[str, dict[str, float]] = {}
                try:
                    # [1.0.0.65] ITERATED, not fetchall'd (the .64
                    # openai P2-1 streaming lesson — the taxa walk
                    # materialized its whole history)
                    for r in conn.execute(
                        "SELECT substr(RptDt, 1, 10), TckrSymb,"
                        " DnrAvrgRate"
                        " FROM loan_balances"
                        " WHERE DnrAvrgRate IS NOT NULL"
                        " AND TRIM(DnrAvrgRate) != ''"
                    ):
                        d = str(r[0] or "")[:10]
                        t = _br_float(r[2])
                        tk = str(r[1] or "").strip().upper()
                        if d and t is not None:
                            taxa_day.setdefault(d, []).append(t)
                            if tk:
                                taxa_ff.setdefault(tk, {})[d] = t
                except Exception:
                    taxa_day = {}
                _walk = {"per_tk": per_tk, "qtys_by_date": qtys_by_date,
                         "mkt_day": mkt_day, "latest": latest,
                         "names": names, "taxa_day": taxa_day,
                         "pm_by_tk": pm_by_tk, "taxa_ff": taxa_ff}
                self._walk_memo_put("extra_lending", "lending", _walk,
                                    sig=_sig)
            else:
                # [1.0.0.65] THE COPY SYMMETRY (z.ai F6 — the .64
                # options depth, here too): the hit path hands out a
                # DEEP copy of the memo payload (per_tk carries lists
                # of raw-row dicts — the comprehension ladder the
                # options pane rides would be three nested levels;
                # deepcopy keeps one honest line, and the payload is
                # the latest session only, a few hundred tickers).
                from copy import deepcopy as _dp
                _walk = _dp(_walk)
            per_tk = _walk["per_tk"]
            qtys_by_date = _walk["qtys_by_date"]
            mkt_day = _walk["mkt_day"]
            # [1.0.0.65] the session header reads the walk's own
            # latest (the memo-first restructure) — a warm hit
            # answers it with zero source queries
            out["session_br"] = _fmt_date(_walk["latest"])
            rows: list[dict[str, Any]] = []
            for tk, d in per_tk.items():
                # [1.0.0.13] the shared normalizer (a padded/NFD
                # "Total" never leaks into the components here either)
                comps = d["comps"]
                trow, _note = _resolve_lending_total(d["rows"])
                root = _norm_root(tk)
                # the PM is computed (the Total row's own AvgPric ships
                # EMPTY — the company read's lesson): the components'
                # quantity-weighted preço médio when the set is complete,
                # the resolved TOTAL's own ratio when it is not (the
                # 1.0.0.12 completeness contract — the company pane's
                # twin, one rule on both surfaces).
                pm = _lending_pm(comps, trow)[0]
                if pm is None and d["qty"]:
                    pm = (d["val"] / d["qty"]) if d["qty"] else None
                rows.append({
                    "ticker": tk, "root": root,
                    "name": d["name"] or name_by_root.get(root, ""),
                    "mains": mains_by_root.get(root) or [],
                    "qty": d["qty"], "val": d["val"], "pm": pm,
                    "qty_br": _fmt_num(d["qty"], decimals=0),
                    "val_br": _fmt_num(d["val"], decimals=2),
                    "pm_br": (_fmt_num(pm, decimals=2)
                              if pm is not None else "—"),
                    "root_color": _root_color(tk),
                    "suffix_color": _suffix_color(tk),
                })
            rows.sort(key=lambda d: (-(d["val"] or 0.0), d["ticker"]))
            out["rows"] = rows
            # [1.0.0.62 → 1.0.0.70] THE MARKET EVOLUTION CHART — the
            # company emprestimos chart's own idiom, market-wide,
            # with the .70 FREE-FLOAT COMPOSITE the user asked for
            # ("still not with the charts like /webui/company/POMO4/
            # emprestimos — i want to use compose average with weight
            # of freefloat to make the data display on chart, like we
            # did on /webui/tendencias/preco, instead of Σ"): the
            # COMPOSTO DO PM (the chain-linked free-float composite
            # of the lent shares' resolved prices — the same engine 💵
            # Preço rides), the Σ quantidade de ações emprestadas as
            # the company chart's own gray BARS (the market-size
            # context, eixo esq.), and the TAXA DOADOR ponderada pelo
            # free float (a LINHA verde tracejada). The .63's mediana
            # is retired ("instead of Σ" — the composite owns the
            # market's price read now).
            try:
                taxa_day = _walk["taxa_day"]
                pm_by_tk = _walk.get("pm_by_tk") or {}
                dts = sorted(qtys_by_date)
                if len(dts) >= 2:
                    _ffw, _ = self._ff_weights()
                    _cbs: dict[str, dict[str, float]] = {}
                    for tk, dd in pm_by_tk.items():
                        if _ffw.get(tk):
                            _cbs[tk] = dict(dd)
                    _chain = self._chain_composite(_cbs, _ffw)
                    _comp = None
                    if not _chain.get("empty"):
                        _by_d = dict(zip(_chain["dates"],
                                         _chain["levels"]))
                        _comp = [None if d not in _by_d
                                 else round(_by_d[d], 2)
                                 for d in dts]
                    # [1.0.0.70] the taxa line — the FREE-FLOAT
                    # weighted average of the day's donor rates (the
                    # simple mean kept as the fallback for a date
                    # whose tickers carry no declared free float)
                    taxa_series = []
                    _taxa_ff = _walk.get("taxa_ff") or {}
                    for d in dts:
                        _wn = _wv = 0.0
                        for tk, rates in _taxa_ff.items():
                            r2 = rates.get(d)
                            if r2 is not None and _ffw.get(tk):
                                _wn += _ffw[tk]
                                _wv += _ffw[tk] * r2
                        if _wn > 0:
                            taxa_series.append(
                                round(_wv / _wn * 100.0, 2))
                        elif taxa_day.get(d):
                            taxa_series.append(round(
                                (sum(taxa_day[d])
                                 / len(taxa_day[d])) * 100.0, 2))
                        else:
                            taxa_series.append(None)
                    qty_series = [
                        round((mkt_day.get(d) or {}).get("qty", 0.0), 0)
                        for d in dts]
                    _ds: list[dict[str, Any]] = [
                        {"label": "Ações emprestadas (Σ qtd)",
                         "type": "bar",
                         "data": qty_series,
                         "borderColor": "#a6a6a6",
                         "backgroundColor": "#a6a6a68c",
                         "borderWidth": 1, "yAxisID": "y",
                         "order": 4},
                        {"label": "Taxa doador (free float) %",
                         "type": "line",
                         "data": taxa_series,
                         "borderColor": "#16a34a",
                         "borderDash": [4, 3], "pointRadius": 0,
                         "borderWidth": 1.5, "tension": 0.25,
                         "fill": False, "spanGaps": True,
                         "yAxisID": "y2", "order": 2},
                    ]
                    if _comp is not None:
                        _ds.append({
                            "label": "Composto PM (free float) — R$",
                            "type": "line", "data": _comp,
                            "borderColor": "#c00000",
                            "borderWidth": 2, "pointRadius": 0,
                            "tension": 0.25, "fill": False,
                            "spanGaps": True, "yAxisID": "y1",
                            "order": 1})
                    out["chart"] = {
                        "type": "bar",
                        "data": {"labels": dts, "datasets": _ds},
                        "options": {"scales": {
                            "y2": {
                                "position": "right",
                                "grid": {"drawOnChartArea": False},
                                "title": {"display": True,
                                          "text": "Taxa (%)"}}}}}
                    out["chart_title"] = (
                        "Empréstimos — composto ponderado por free "
                        "float")
                    out["chart_note"] = (
                        "O mercado de empréstimo de ativos por pregão: "
                        "o COMPOSTO DO PREÇO MÉDIO (LINHA vermelha, "
                        "eixo dir. R$) — o PM de cada papel "
                        "emprestado ponderado pelo seu free float (CVM "
                        "FRE), encadeado pelos retornos diários como o "
                        "💵 Preço (sem degraus; quem não printa não "
                        "move o nível) — a Σ das ações emprestadas "
                        "(COLUNAS cinzas, eixo esq., o tamanho do "
                        "mercado) e a taxa doador PONDERADA pelo free "
                        "float (LINHA verde tracejada, eixo dir. % — "
                        "BTBLoanBalance, a série pede a fonte "
                        "'b3-api-lending-balance'). Cada (ticker, "
                        "pregão) resolvido pela linha TOTAL do BDI; "
                        "papéis sem free float declarado ficam fora do "
                        "composto.")
                    if _comp is not None and _chain.get("jumped"):
                        _jnames = ", ".join(sorted(
                            {f"{_j[0]} ({_j[1]})" for _j
                             in _chain["jumped"][:8]}))
                        out["chart_note"] += (
                            " ⚠️ Salto ≥2× no recorte (o retorno do "
                            "dia fica fora): " + _jnames
                            + ("…" if len(_chain["jumped"]) > 8 else "")
                            + ".")
            except Exception:
                out.pop("chart", None)
        except Exception as e:
            from webui.services.extra.extra import _market_read_error
            _market_read_error("_extra_lending_rows", e)
            out["rows"] = []
        finally:
            try:
                conn.close()
            except Exception:
                pass

    # ── [1.0.0.65] 💵 Preço — the free-float MARKET COMPOSITE ───────────
    # The user's spec: "you will average by Free float, composite from
    # /webui/company/TPIS3/preco/fibonacci from all the companies. we
    # for now will do to each preço (cotação), low and high (for the
    # period), media 20 (price) and media 200 (price)" — ONE series
    # for the whole market: every listed company's price series
    # weighted by its CVM FRE free float. The three sub-subtabs
    # (4 · 12 · 52 semanas) read EXACT weeks now:
    # [1.0.0.67] 28/84/364 calendar days (deepseek's P3-3 + openai's
    # P3 on the .65/.66 reviews — the .65 borrowed the fibonacci
    # pane's 30/90/365, which is 4.29/12.86/52.14 weeks: the label
    # said "semanas" and the window answered something else).
    _PRECO_WINDOWS: dict[int, int] = {4: 28, 12: 84, 52: 364}
    # [1.0.0.68] THE CARRY RETIRED WITH THE CHAIN (claude's one-thing:
    # "that single change … removes the need for a carry window or a
    # quarantine") — a name without a print contributes no return and
    # no cliff now, so the 10-pregão carry window (and its
    # union-calendar counting, openai's P2) left with the spot fold.
    # the base composite spans the WIDEST window's needs: 364 visible
    # days + 364 more for the LOW/HIGH trailing lookback + ~290 for
    # the M 200 warmup (200 pregões) — 850 days covers every window
    # with margin; a cotahist younger than that degrades honestly
    # (fewer points, M 200 null until 200 sessions).
    _PRECO_SPAN_DAYS = 850

    @staticmethod
    def _preco_file_stamp(path) -> tuple:
        """(resolved path, wal-mtime, size) for ANY db file — the
        generic twin of _src_file_stamp (which only knows the b3 api
        catalog's own sources)."""
        import os as _os
        from pathlib import Path as _Path
        try:
            from data_sources._base.catalog import wal_aware_mtime_ns
            mtime = wal_aware_mtime_ns(path)
        except Exception:
            try:
                mtime = _os.path.getmtime(path)
            except Exception:
                mtime = None
        try:
            size = _os.path.getsize(path)
        except Exception:
            size = None
        return (str(_Path(path).resolve()), mtime, size)

    @classmethod
    def _preco_walk_signature(cls) -> tuple:
        """The composite pane's own THREE-source stamp (cotahist ·
        bridge · fre) — a sync on ANY of the three busts the memo
        (the .64 openai P2-2 lesson applied at birth: the signature
        is captured BEFORE the first source read, so a mid-walk sync
        can never cache the pre-sync composite under the post-sync
        stamp). External mode adds each source's own server stamp
        (MAX(synced_at)) — the same leg every walk signature rides;
        a source without the table answers "" (best-effort)."""
        import os as _os
        from data_sources.b3.cotahist.catalog import db_path as _cot_path
        from data_sources.cvm._db import bridge_db_path, fre_db_path
        sig: list = [cls._preco_file_stamp(_cot_path()),
                     cls._preco_file_stamp(bridge_db_path()),
                     cls._preco_file_stamp(fre_db_path())]
        if _os.environ.get(
                "WEBUI_DB_SOURCE", "").strip().lower() != "external":
            return tuple(sig)
        # the external-mode server stamps (each source's own
        # sync_state; cotahist keys by YEAR — MAX(synced_at) still
        # answers the newest stamp any year carries)
        try:
            from data_sources.b3.cotahist.catalog import \
                connect as _cot_connect
            from data_sources.cvm._db import connect_fre as _fre_conn
            from data_sources.cvm.bridge.catalog import \
                connect as _bridge_conn
            for _open in (_cot_connect, _bridge_conn, _fre_conn):
                try:
                    c = _open(read_only=True)
                except Exception:
                    sig.append((None,))
                    continue
                try:
                    row = c.execute(
                        "SELECT MAX(synced_at) AS m FROM sync_state"
                    ).fetchone()
                    sig.append((str(row["m"])
                                if row is not None and row["m"]
                                is not None else "",))
                except Exception:
                    # the bridge rides sync_log (no sync_state) — the
                    # freshest synced_at it carries answers the same
                    # question
                    try:
                        row = c.execute(
                            "SELECT MAX(synced_at) AS m FROM sync_log"
                        ).fetchone()
                        sig.append((str(row["m"])
                                    if row is not None and row["m"]
                                    is not None else "",))
                    except Exception:
                        sig.append(("",))
                finally:
                    try:
                        c.close()
                    except Exception:
                        pass
        except Exception:
            pass
        return tuple(sig)

    # [1.0.0.70] THE SHARED FREE-FLOAT WEIGHTS — the bridge's
    # ticker→CNPJ map + FRE's latest declared free float per CNPJ,
    # the exact pair _preco_walk always rode, ONE memoized home for
    # every composite (💵 Preço + the four tendências composites the
    # .70 round builds — the user's ask: "i want to use compose
    # average with weight of freefloat … like we did on
    # /webui/tendencias/preco"). Memoized on the bridge+FRE change
    # signature (file twins in file mode, server stamps in external
    # mode) — a sync on either busts it.
    _FF_WEIGHTS_MEMO: dict[str, Any] = {"sig": None, "w": None,
                                        "t2c": None}

    @classmethod
    def _ff_weights(cls) -> tuple[dict[str, float], dict[str, str]]:
        """({ticker: free float %}, {ticker: CNPJ}) — never raises
        ({} on a missing/locked source; the composites answer their
        honest empty states)."""
        import os as _os
        try:
            from data_sources.cvm._db import (
                bridge_db_path as _bridge_p, fre_db_path as _fre_p)
            sig: tuple = (cls._preco_file_stamp(_bridge_p()),
                          cls._preco_file_stamp(_fre_p()))
        except Exception:
            return ({}, {})
        if _os.environ.get(
                "WEBUI_DB_SOURCE", "").strip().lower() == "external":
            # the external-mode server stamps (each source's own
            # sync_state; the bridge rides sync_log — the same
            # precedence _preco_walk_signature owns)
            try:
                from data_sources.cvm._db import connect_fre as _fre_c
                from data_sources.cvm.bridge.catalog import \
                    connect as _bridge_c
                for _open in (_bridge_c, _fre_c):
                    try:
                        c = _open(read_only=True)
                    except Exception:
                        sig += (("",),)
                        continue
                    try:
                        try:
                            row = c.execute(
                                "SELECT MAX(synced_at) AS m FROM "
                                "sync_state").fetchone()
                        except Exception:
                            row = c.execute(
                                "SELECT MAX(synced_at) AS m FROM "
                                "sync_log").fetchone()
                        sig += ((str(row["m"]) if row is not None
                                 and row["m"] is not None
                                 else "",),)
                    except Exception:
                        sig += (("",),)
                    finally:
                        try:
                            c.close()
                        except Exception:
                            pass
            except Exception:
                pass
        hit = cls._FF_WEIGHTS_MEMO
        if hit.get("sig") == sig and hit.get("w") is not None:
            return dict(hit["w"]), dict(hit["t2c"])
        weights: dict[str, float] = {}
        tick2cnpj: dict[str, str] = {}
        try:
            from data_sources.cvm._db import connect_fre
            from data_sources.cvm.bridge.catalog import connect \
                as _bridge_connect
            b = _bridge_connect(read_only=True)
            try:
                tick2cnpj = {
                    str(r["ticker"] or "").strip().upper():
                        str(r["cnpj"] or "").strip()
                    for r in b.execute(
                        "SELECT ticker, cnpj FROM ticker_map"
                        " WHERE cnpj IS NOT NULL"
                        " AND TRIM(cnpj) != ''"
                    ).fetchall()}
            finally:
                try:
                    b.close()
                except Exception:
                    pass
            f = connect_fre(read_only=True)
            try:
                ff: dict[str, float] = {}
                for r in f.execute(
                    "SELECT dc.cnpj AS cnpj,"
                    " dc.pct_total_circulacao AS pct"
                    " FROM distribuicao_capital dc"
                    " JOIN (SELECT cnpj, MAX(data_referencia) AS mdr"
                    "   FROM distribuicao_capital GROUP BY cnpj) t"
                    "   ON t.cnpj = dc.cnpj"
                    "  AND t.mdr = dc.data_referencia"
                    " WHERE dc.versao = (SELECT MAX(d2.versao)"
                    "   FROM distribuicao_capital d2"
                    "   WHERE d2.cnpj = dc.cnpj"
                    "    AND d2.data_referencia = t.mdr)"
                    " ORDER BY dc.cnpj, dc.id_documento"
                ).fetchall():
                    try:
                        pct = float(r["pct"])
                    except (TypeError, ValueError):
                        continue
                    if pct > 0:
                        ff.setdefault(
                            str(r["cnpj"] or "").strip(), pct)
            finally:
                try:
                    f.close()
                except Exception:
                    pass
            weights = {tk: ff[cnpj] for tk, cnpj in
                       tick2cnpj.items() if cnpj in ff}
        except Exception:
            weights, tick2cnpj = {}, {}
        cls._FF_WEIGHTS_MEMO = {"sig": sig, "w": weights,
                                "t2c": tick2cnpj}
        return dict(weights), dict(tick2cnpj)

    # [1.0.0.70] THE ONE CHAIN ENGINE — the free-float composite's
    # own rules, ONE home for every pane that rides them (💵 Preço +
    # the .70 tendências composites: empréstimos · opções · termo ·
    # after hours). The .69 walk's semantics with the two edges the
    # frontier reviews flagged squared:
    #   · DAY-START MEMBERSHIP (deepseek's P2-2 + openai's P2): the
    #     divisor of a pregão counts the names that were active at
    #     the END of the PREVIOUS pregão (a first print ≤ yesterday
    #     and silent ≤ the grace yesterday) — the day a grace expires
    #     the universe still answers yesterday's, the day after it
    #     reads the reduced one, and an entrant's weight joins only
    #     the day AFTER its seed print (the sensitivity never flips
    #     inside a session; the level never steps either way).
    #   · THE RE-ENTRY REBASE (openai's REJECT blocker + deepseek's
    #     P2-3): a name that prints again after MORE than the grace
    #     of silence BOOKS NO RETURN on the re-entry day — the print
    #     seeds a NEW base (último = the new close), the weight
    #     rejoins the divisor the next pregão, and the whole
    #     absence move stays out of the composite (the name was not
    #     part of the index during the gap; booking the gap's
    #     accumulated return as one day's move was the cliff the
    #     .68 chain was built to remove).
    # The level: base = the first pregão's own weighted average;
    # each next pregão moves by Σ(w×(close/último−1)) over the
    # names that printed; a ≥2× move on a name's OWN series stays
    # out of THAT day's return (the último resyncs — the jumped
    # tuple carries the magnitudes, the .69 disclosure kept).
    _CHAIN_GRACE = 21

    @classmethod
    def _chain_composite(cls, closes_by_sym: dict[str, dict[str, float]],
                         weights: dict[str, float],
                         grace: int | None = None) -> dict[str, Any]:
        """{dates, levels, jumped, empty} — the chain-linked
        free-float composite over per-symbol price series. Symbols
        without a weight never ride (the caller's exclusion count
        owns that disclosure)."""
        _g = cls._CHAIN_GRACE if grace is None else int(grace)
        all_dates = sorted({d for m in closes_by_sym.values()
                            for d in m})
        if not all_dates:
            return {"dates": [], "levels": [], "jumped": [],
                    "empty": True}
        _idx_of = {d: i for i, d in enumerate(all_dates)}
        last_close: dict[str, float] = {}
        last_seen: dict[str, int] = {}
        jumped: list[tuple[str, str, float, float]] = []
        levels: list[float] = []
        for _i, _d in enumerate(all_dates):
            day_prints = [(s, m[_d]) for s, m in closes_by_sym.items()
                          if _d in m and s in weights]
            if not day_prints:
                if levels:
                    levels.append(levels[-1])
                continue
            if not levels:
                # the BASE: the first pregão's own weighted average
                # (the names printing that day; later entrants join
                # through their returns — their price never enters
                # the base)
                _den0 = sum(weights[s] for s, _c in day_prints)
                if _den0 <= 0:
                    continue
                levels.append(
                    sum(weights[s] * c for s, c in day_prints) / _den0)
                for s, c in day_prints:
                    last_close[s] = c
                    last_seen[s] = _i
                continue
            # the DAY-START divisor — the names active at the END of
            # the previous pregão (membership changes apply from the
            # NEXT session on)
            _den = sum(
                weights[s] for s, li in last_seen.items()
                if (_i - 1) - li <= _g)
            _r_day = 0.0
            for sym, c in day_prints:
                _ls = last_seen.get(sym)
                _lc = last_close.get(sym)
                if _ls is None or _lc is None:
                    # the seed print — its returns ride from the
                    # NEXT print on
                    last_close[sym] = c
                    last_seen[sym] = _i
                    continue
                if _i - _ls > _g:
                    # the RE-ENTRY REBASE — silent past the grace at
                    # the day's start: the absence move stays OUT,
                    # this print seeds a new base, the weight rejoins
                    # tomorrow (the day-start rule above owns it)
                    last_close[sym] = c
                    last_seen[sym] = _i
                    continue
                if c >= 2.0 * _lc or _lc >= 2.0 * c:
                    # salto ≥2×: THIS day's return for the name stays
                    # out, the último resyncs (a split is absorbed; a
                    # genuine ≥2× crash loses one day, named in the
                    # note)
                    jumped.append((sym, _d, _lc, c))
                    last_close[sym] = c
                    last_seen[sym] = _i
                    continue
                _r_day += weights[sym] * (c / _lc - 1.0)
                last_close[sym] = c
                last_seen[sym] = _i
            levels.append(levels[-1] *
                          (1.0 + (_r_day / _den if _den > 0 else 0.0)))
        return {"dates": all_dates, "levels": levels,
                "jumped": jumped,
                "empty": len(levels) < 2}

    def _preco_walk(self) -> dict[str, Any] | None:
        """THE COMPOSITE BASE WALK — one pass over the last ~850 days
        of cotahist (lote padrão equities: market_type=10, bdi_code=2
        — the same share universe the rankings ride), ONE main class
        per company root (the class with the highest Σ financial
        volume in the span — PETR4 over PETR3), each weighted by its
        CVM FRE free float (the latest pct_total_circulacao per CNPJ,
        the highest versao per data_referencia — the engine's own
        amendment rule; ticker→CNPJ via the bridge).

        The composite at each pregão: Σ(ff_i × close_i) ÷ Σ(ff_i)
        over the companies that TRADED that day (the user's "average
        by Free float" — a price index, not a market-cap one). The
        walk memoizes under "extra_preco" on the three-source stamp;
        the M 20 / M 200 SMAs ride the payload (the whole span, not
        just the visible window). None on no usable data.
        """
        sig = self._preco_walk_signature()
        _walk = None
        m = type(self)._walk_memos.get("extra_preco")
        if m and m.get("sig") == sig:
            _walk = m.get("payload")
        if _walk is None:
            from webui.services.extra.extra import _norm_root
            from datetime import date as _date, timedelta as _td
            # [1.0.0.70] THE SHARED WEIGHTS — the bridge+FRE pair moved
            # to _ff_weights (ONE home, memoized on its OWN change
            # signature — the .70 tendências composites read the same
            # weights through it)
            weights, tick2cnpj = self._ff_weights()
            # ── the cotahist walk — one pass, the main class per root
            # resolved from the span's own Σ volume (a second tiny pass
            # over the per-root map, never a per-ticker re-read)
            try:
                from data_sources.b3.cotahist.catalog import connect \
                    as _cot_connect
                conn = _cot_connect(read_only=True)
            except Exception:
                conn = None
            if conn is None:
                return None
            try:
                # [1.0.0.66] THE FLOOR ANCHORS ON THE DATA'S OWN LAST
                # DATE (the fib pane's own [v1.5] lesson — was
                # date.today(): a stale cotahist silently shrank the
                # window, and the seeded tests walked a time bomb —
                # once the host clock passed the seeds + 850 days they
                # flipped to the empty state). One cheap MAX read; the
                # whole walk owns NO host-clock dependency now.
                # [1.0.0.67] THE FLOOR READS THE COMPOSITE'S OWN
                # UNIVERSE (openai's F6 + z.ai's F6 + mistral's note):
                # the bare MAX(refdate) let a newer FII/ETF/BDR/
                # fractional row anchor the floor past the last
                # ELIGIBLE equity session (openai's probe: one
                # market_type=11 leg at 2026-03-20 ate 18 days of
                # headroom; a partial sync with only non-equity tail
                # could empty the whole span). The exact predicate the
                # two scans ride — nothing else anchors the window.
                mx = conn.execute(
                    "SELECT MAX(refdate) FROM cotahist"
                    " WHERE market_type = 10 AND bdi_code = 2"
                    "   AND close IS NOT NULL AND close > 0"
                ).fetchone()
                _last = (str(mx[0])[:10] if mx and mx[0] else "")
                if not _last:
                    return None
                floor = (_date.fromisoformat(_last) - _td(
                    days=self._PRECO_SPAN_DAYS)).isoformat()
                # [1.0.0.65] both passes ITERATE the cursor (never
                # .fetchall() — the span on a real DB is ~180k rows; the
                # .64 openai P2-1 streaming lesson applied at birth).
                # [1.0.0.66] BOTH ORDER BYs DROPPED (the .65 review
                # round): neither pass reads the order — the volume map
                # accumulates order-independently and the fold sorts
                # its own dates in Python — so the ~180k-row sorts were
                # pure dead weight on every cold walk.
                vol_by_root: dict[str, dict[str, float]] = {}
                for r in conn.execute(
                    "SELECT symbol, refdate, close, volume"
                    " FROM cotahist"
                    " WHERE market_type = 10 AND bdi_code = 2"
                    "   AND close IS NOT NULL AND close > 0"
                    "   AND refdate >= ?", (floor,)
                ):
                    sym = str(r[0] or "").strip().upper()
                    if not sym:
                        continue
                    root = _norm_root(sym) or sym
                    m2 = vol_by_root.setdefault(root, {})
                    m2[sym] = m2.get(sym, 0.0) + (float(r[3] or 0.0))
                main_by_root = {
                    root: max(m2, key=lambda s: (round(m2[s], 2), s))
                    for root, m2 in vol_by_root.items() if m2}
                # [1.0.0.67] THE RANKING'S OWN PRECISION (openai's
                # order-independence P3): the Σ volumes accumulate in
                # unordered scan order, so two engines can differ in
                # the last float bits — a near-tie between a root's
                # classes could flip the winner. The key rounds to the
                # CENTAVO (the volume's own data precision) before it
                # ranks, and the symbol string owns the tie — the
                # main-class choice is engine-independent by
                # construction now. (The per-date num/den sums keep
                # their float noise: at ~1e-13 relative it never
                # moves a rendered centavo — the same reviews'
                # "most results round identically" read.)
                #
                # [1.0.0.67] THE CNPJ COLLAPSE (z.ai's F7, ran with
                # hand math on the .66): a root-changing rename (the
                # VIVR3→VIVT3 class) rode TWO mains — the company's
                # free float weighed TWICE (40+40 against the field's
                # 20 — composite 18.40 over the honest 17.00) and "n"
                # read 3 for 2 companies. One root per CNPJ now: the
                # root whose main owns the highest Σ volume keeps
                # the seat; the rename's old root drops. Roots the
                # bridge cannot name stay (no CNPJ — nothing to
                # collapse against).
                _root_cnpj = {root: tick2cnpj[m]
                              for root, m in main_by_root.items()
                              if m in tick2cnpj and tick2cnpj[m]}
                _best_root: dict[str, str] = {}
                # [1.0.0.69] THE STABLE TIE-BREAK (openai's P3 on the
                # .68): two roots of the same CNPJ with EQUAL volume
                # answered whichever root the (unordered) dict scan
                # happened to visit first — order-dependent across
                # engines. The compare rides the stable tuple
                # (round(volume, 2), root symbol): the higher volume
                # wins, an exact tie falls to the alphabetically
                # greater root — deterministic on every engine, every
                # scan order (pinned with the reversed-order twin).
                for _root, _cnpj in _root_cnpj.items():
                    _vol = round((vol_by_root.get(_root) or {}).get(
                        main_by_root[_root], 0.0), 2)
                    _cur = _best_root.get(_cnpj)
                    if _cur is None or (_vol, _root) > (
                            round((vol_by_root.get(_cur) or {}).get(
                                main_by_root.get(_cur, ""), -1.0), 2),
                            _cur):
                        _best_root[_cnpj] = _root
                for _root, _cnpj in _root_cnpj.items():
                    if _best_root.get(_cnpj) != _root:
                        del main_by_root[_root]
                # the composite fold — Σ(ff×close) ÷ Σ(ff) per pregão
                # over the WEIGHTED mains (a company without free
                # float cannot ride: its weight would be arbitrary).
                # [1.0.0.67] TWO-STAGE FOLD: the .66 streamed the rows
                # straight into num/den — but the carry needs each
                # main's own series (a printless day reads the
                # symbol's LAST close), and the .66 dropped the ORDER
                # BY, so the rows arrive in arbitrary order and a
                # streaming carry is impossible. The mains' own
                # prints collect first (~350 symbols × ~850 pregões);
                # the fold walks the union calendar.
                excluded = 0
                main_seen: set[str] = set()
                closes_by_sym: dict[str, dict[str, float]] = {}
                for r in conn.execute(
                    "SELECT symbol, refdate, close"
                    " FROM cotahist"
                    " WHERE market_type = 10 AND bdi_code = 2"
                    "   AND close IS NOT NULL AND close > 0"
                    "   AND refdate >= ?", (floor,)
                ):
                    sym = str(r[0] or "").strip().upper()
                    d = str(r[1] or "")[:10]
                    if not (sym and d):
                        continue
                    root = _norm_root(sym) or sym
                    if main_by_root.get(root) != sym:
                        continue
                    if not weights.get(sym):
                        continue
                    main_seen.add(sym)
                    closes_by_sym.setdefault(sym, {})[d] = float(r[2])
                # [1.0.0.68] THE CHAIN-LINKED COMPOSITE (claude's
                # P2-1/P2-2 — its one-thing: "build that composite
                # from chained daily returns. That single change fixes
                # both findings and removes the need for a carry
                # window or a quarantine"; openai's P2 + its
                # calendar-counting P2; deepseek's P2-2): the .67's
                # SPOT average stepped the level whenever a name left
                # the divisor (claude's repro: VALE3 absent 15
                # pregões → 23,67 → 11,0 → 23,67, the 11,0 a fabricated
                # low) and DROPPED a legitimate crash from the whole
                # history (claude's Americanas −77% — a real session,
                # not a split; openai: B3's legal Vista boundary IS
                # ±100%/−50%). The composite CHAINS the weighted
                # daily returns: the base is the first pregão's own
                # weighted average, and each next pregão moves the
                # level by Σ (w_i × close_i/último_i − 1) over the
                # names that PRINTED — a name without a print
                # contributes no return and no cliff, and a ≥2× move
                # on a name's OWN series excludes only THAT day's
                # return for the name (the último resyncs — a real
                # split is absorbed; a genuine crash loses one day,
                # named in the note as "salto ≥2×").
                # [1.0.0.69] THE ACTIVE-UNIVERSE DIVISOR (openai's
                # REJECT blocker on the .68 + deepseek P2-2 + z.ai
                # P3-2): the divisor counts the names that STARTED
                # and have not been silent longer than the grace
                # (21 pregões — a month), so a late entrant never
                # dilutes the days before it prints and a stopped
                # name stops damping the survivors.
                # [1.0.0.70] THE ENGINE MOVED HOME — the chain now
                # lives in _chain_composite (ONE home for 💵 Preço +
                # the four tendências composites), with the two
                # edges the frontier reviews flagged squared: the
                # DAY-START membership (the divisor reads the
                # universe of the PREVIOUS pregão's close — an
                # entrant joins the day AFTER its seed print, a
                # grace expiring leaves one session later than the
                # .69 boundary) and the RE-ENTRY REBASE (a name
                # returning from >grace of silence books NO return
                # on the re-entry day — the whole absence move stays
                # out, the print seeds a new base; the .69 booked the
                # entire gap as one day's move — openai's REJECT
                # blocker on the .69).
                _chain = self._chain_composite(closes_by_sym, weights)
                all_dates = _chain["dates"]
                levels = _chain["levels"]
                jumped = _chain["jumped"]
                # companies WITH a series but WITHOUT free float stay
                # OUT of the composite (counted + disclosed — the
                # honest "what the composite misses" read); the n is
                # the companies that actually RODE (a bridged class
                # that never became a main counts nowhere)
                for root, m2 in vol_by_root.items():
                    main = main_by_root.get(root)
                    if main and main not in weights:
                        excluded += 1
                dates = list(all_dates)
                closes = levels
                if len(dates) < 2:
                    # [1.0.0.66] THE EMPTY STATE MEMOIZES (the .65
                    # review round's finding): a cotahist that exists
                    # but carries no weighted series (no FRE leg, fewer
                    # than two pregões) used to return WITHOUT the put —
                    # every render of the pane re-paid both full scans.
                    # The explicit empty payload memoizes under the
                    # same sig; the None contract the pane reads stays
                    # (the guard below), the scans do not repeat.
                    _walk = {"dates": [], "closes": [], "m20": [],
                             "m200": [], "n": 0,
                             "n_excluded": excluded,
                             "jumped": [],
                             "first": None, "last": None,
                             "empty": True}
                    self._walk_memo_put("extra_preco", "cotahist",
                                        _walk, sig=sig)
                    return None
                # the M 20 / M 200 SMAs over the composite (None until
                # each window fills — the client's spanGaps carries
                # the warmup honestly)
                def _sma(vals: list[float], n: int) -> list[float | None]:
                    out_s: list[float | None] = []
                    run = 0.0
                    for i, v in enumerate(vals):
                        run += v
                        if i >= n:
                            run -= vals[i - n]
                        out_s.append(run / n if i >= n - 1 else None)
                    return out_s

                _walk = {"dates": dates, "closes": closes,
                         "m20": _sma(closes, 20),
                         "m200": _sma(closes, 200),
                         # [1.0.0.67] n counts COMPANIES (z.ai's F7): a
                         # distinct-CNPJ read over the ridden mains — the
                         # collapse above already guarantees one main
                         # per company, this is the belt to the braces.
                         "n": len({tick2cnpj.get(m) or m
                                    for m in main_seen}),
                         "n_excluded": excluded,
                         "jumped": jumped,
                         "first": dates[0], "last": dates[-1]}
                self._walk_memo_put("extra_preco", "cotahist", _walk,
                                    sig=sig)
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        # [1.0.0.66] the memoized EMPTY payload answers None (the
        # pane's own honest empty names both sources) without the
        # re-walk the .65 paid
        if _walk is None or _walk.get("empty") \
                or len(_walk.get("dates") or []) < 2:
            return None
        return {"dates": list(_walk["dates"]),
                "closes": list(_walk["closes"]),
                "m20": list(_walk["m20"]),
                "m200": list(_walk["m200"]),
                "n": _walk["n"], "n_excluded": _walk["n_excluded"],
                "jumped": list(_walk.get("jumped") or []),
                "first": _walk["first"], "last": _walk["last"]}

    def _extra_preco_rows(self, out: dict[str, Any],
                          win: int = 4) -> None:
        """💵 Preço — the pane's own payload: the composite chart card
        (Cotação · LOW/HIGH do período · M 20 · M 200) + the reads
        table + the 4/12/52-week sub-subtab the client paints. The
        chart window is the sub-subtab's own window (28/84/364
        calendar days — EXACT weeks, the .67 correction); each visible
        point's LOW/HIGH looks BACK the same window over the FULL
        composite (the rollExt rule the company evolution charts
        own)."""
        from datetime import date as _date, timedelta as _td
        lb = self._PRECO_WINDOWS.get(win, 28)
        out["src_note"] = (
            "Fonte cotahist.db (fechamentos à vista, lote padrão) × "
            "bridge.db + fre.db (CVM — o free float da última "
            "distribuição de capital declarada) — o composto encadeia os "
            "RETORNOS diários ponderados pelo free float das principais "
            "classes (a mais negociada do recorte): a base é a média "
            "ponderada do 1º pregão e cada pregão seguinte move o nível "
            "pelos retornos de quem printou (quem não printa não move o "
            "nível — sem degraus). Os pesos são os ATUAIS — a última "
            "distribuição declarada — aplicados a todo o histórico (não "
            "é um índice histórico com rebalanceamentos por data); um "
            "salto ≥2× num pregão (desdobramento ou oscilação) fica fora "
            "do retorno DAQUELE dia, nomeado na nota.")
        walk = self._preco_walk()
        if walk is None:
            out["db_missing"] = True
            out["empty_note"] = (
                "Sem séries para compor — sincronize as fontes "
                "cotahist (B3) e cvm-fre + cvm-bridge (CVM) na página "
                "Sincronização; o composto precisa das duas.")
            out["rows"] = []
            out["window"] = win
            return
        dates: list[str] = walk["dates"]
        closes: list[float] = walk["closes"]
        m20: list[float | None] = walk["m20"]
        m200: list[float | None] = walk["m200"]
        last_date = _date.fromisoformat(dates[-1])
        vis_floor = (last_date - _td(days=lb)).isoformat()
        vis = [i for i, d in enumerate(dates) if d >= vis_floor]
        if len(vis) < 2:
            out["empty_note"] = (
                "Histórico curto demais para a janela de "
                f"{win} semanas — sincronize mais pregões do "
                "cotahist.")
            out["rows"] = []
            out["window"] = win
            return
        # the trailing LOW/HIGH over the full composite (each point
        # looks back lb calendar days — never just the visible slice:
        # a fresh point's channel reads the history before it)
        lows: list[float] = []
        highs: list[float] = []
        for i in vis:
            lim = (_date.fromisoformat(dates[i])
                   - _td(days=lb)).isoformat()
            j = i
            mn, mx = closes[i], closes[i]
            while j >= 0 and dates[j] >= lim:
                if closes[j] < mn:
                    mn = closes[j]
                if closes[j] > mx:
                    mx = closes[j]
                j -= 1
            lows.append(mn)
            highs.append(mx)
        vis_dates = [dates[i] for i in vis]
        vis_closes = [round(closes[i], 2) for i in vis]
        vis_m20 = [None if m20[i] is None else round(m20[i], 2)
                   for i in vis]
        vis_m200 = [None if m200[i] is None else round(m200[i], 2)
                    for i in vis]
        # [1.0.0.67] THE LOW CARD READS THE LOW (mistral's F-1 +
        # openai's P2 + claude's P2, all three on the .65/.66
        # reviews, RAN by every reviewer): the .65 shipped
        # ``max(range(len(lows)), ...)`` — the LARGEST of the
        # window's rolling minima (the floor of the best window), so
        # on any falling or V-shaped series the LOW card answered
        # the HIGH card's own number ("R$ 23,67" over an honest
        # R$ 23,33). The pin missed it: its seed is a RISING series,
        # where the largest rolling-min happens to be the honest low.
        # min(), the HIGH's own tie-break mirrored (earliest hit).
        lo_i = min(range(len(lows)), key=lambda k: (lows[k], k))
        hi_i = max(range(len(highs)), key=lambda k: (highs[k], -k))
        # the chart card (one card — the side-by-side grid is for 2+)
        out["charts"] = [{
            "title": (f"Preço — mercado composto por free float · "
                      f"{win} semanas"),
            "note": (
                "O composto do mercado: o fechamento de cada "
                "companhia ponderado pelo seu free float (CVM FRE), "
                f"um ponto por pregão — a janela de {win} semanas "
                "com o canal LOW/HIGH do período (mín/máx do "
                f"composto nos {lb} dias corridos terminando em cada "
                "ponto — a mesma regra dos gráficos de evolução da "
                "página de preço da empresa) e as médias móveis "
                "M 20 e M 200 sobre a série COMPOSTA. Nível encadeado "
                "pelos retornos diários ponderados por free float "
                "ATUAL: a base é a média ponderada do 1º pregão e uma "
                "companhia sem pregão no dia simplesmente não move o "
                "nível (sem degrau de divisão)."),
            "chart": {
                "type": "line",
                "data": {"labels": vis_dates, "datasets": [
                    {"label": "Cotação", "type": "line",
                     "data": vis_closes, "borderColor": "#334155",
                     "borderWidth": 2.5, "pointRadius": 0,
                     "tension": 0.15, "spanGaps": True, "order": 0},
                    {"label": f"LOW {win} sem.", "type": "line",
                     "data": [round(v, 2) for v in lows],
                     "borderColor": "#dc2626", "borderDash": [7, 4],
                     "borderWidth": 1.5, "pointRadius": 0,
                     "tension": 0, "spanGaps": True, "order": 1},
                    {"label": f"HIGH {win} sem.", "type": "line",
                     "data": [round(v, 2) for v in highs],
                     "borderColor": "#16a34a", "borderDash": [7, 4],
                     "borderWidth": 1.5, "pointRadius": 0,
                     "tension": 0, "spanGaps": True, "order": 2},
                    {"label": "M 20", "type": "line",
                     "data": vis_m20, "borderColor": "#f5c211",
                     "borderWidth": 1.8, "pointRadius": 0,
                     "tension": 0.15, "spanGaps": True, "order": 3},
                    {"label": "M 200", "type": "line",
                     "data": vis_m200, "borderColor": "#3b82f6",
                     "borderWidth": 1.8, "pointRadius": 0,
                     "tension": 0.15, "spanGaps": True, "order": 4},
                ]},
                "options": {"scales": {"y": {"title": {
                    "display": True, "text": "R$"}}},
                    "tooltipUnit": " R$"},
            }}]
        # the reads table — the pane's own one-page answer
        cur = vis_closes[-1]
        rows: list[dict[str, Any]] = [
            {"label": "Cotação (composto)", "value": _brl2(cur),
             "tip": f"O composto free-float no último pregão "
                    f"({vis_dates[-1]})"},
            {"label": f"LOW {win} semanas",
             "value": _brl2(lows[lo_i]),
             "tip": f"A mínima do composto na janela "
                    f"({vis_dates[lo_i]})"},
            {"label": f"HIGH {win} semanas",
             "value": _brl2(highs[hi_i]),
             "tip": f"A máxima do composto na janela "
                    f"({vis_dates[hi_i]})"},
            {"label": "M 20 (composto)",
             "value": (_brl2(vis_m20[-1])
                       if vis_m20[-1] is not None else "—"),
             "tip": "A média móvel de 20 pregões sobre a série "
                    "composta ('—' até 20 pregões)"},
            {"label": "M 200 (composto)",
             "value": (_brl2(vis_m200[-1])
                       if vis_m200[-1] is not None else "—"),
             "tip": "A média móvel de 200 pregões sobre a série "
                    "composta ('—' até 200 pregões — sincronize mais "
                    "histórico)"},
            {"label": "Companhias no composto", "value": str(walk["n"]),
             "tip": "Companhias com free float declarado (CVM FRE) e "
                    "série de fechamentos no recorte — a principal "
                    "classe de cada uma (a mais negociada)"},
            {"label": "Sem free float (fora do composto)",
             "value": str(walk["n_excluded"]),
             "tip": "Companhias com série mas SEM free float "
                    "declarado no FRE — ficam de fora (um peso "
                    "arbitrário seria pior)"},
        ]
        # [1.0.0.68] THE JUMP-DAY DISCLOSURE row — the honest "who
        # lost a day and why" read (only when someone did): a ≥2×
        # move on a name's own series excludes only THAT day's return
        # (the .67 quarantined the whole span — claude's Americanas:
        # a legitimate crash is real price action, not a split).
        # [1.0.0.69] THE MAGNITUDES JOIN (deepseek P2-3 + openai P2:
        # "show the omitted percentage move and direction, not only
        # ticker/date — a skipped takeover move and a split should
        # not look identical"): every entry reads the close before,
        # the close of the day, and the % move — a takeover premium
        # and a split read apart at a glance.
        if walk.get("jumped"):
            _by_sym: dict[str, list[str]] = {}
            for _j in walk["jumped"]:
                _s, _d, _prev, _new = (_j[0], _j[1], _j[2], _j[3])
                _mv = ((_new / _prev - 1.0) * 100.0
                       if _prev else None)
                _mv_br = (f"{_mv:+.1f}%".replace(".", ",")
                          if _mv is not None else "?")
                _by_sym.setdefault(_s, []).append(
                    f"{_d}: {fmt_num(_prev, decimals=2)} → "
                    f"{fmt_num(_new, decimals=2)} ({_mv_br})")
            rows.append({
                "label": "Salto ≥2× no recorte",
                "value": str(len(_by_sym)),
                "tip": ("Companhias com salto ≥2× entre os próprios "
                        "fechamentos (desdobramento ou oscilação — o "
                        "cotahist é à vista, sem fator de ajuste): o "
                        "retorno DO dia do salto fica fora do composto, "
                        "os demais dias seguem normais — "
                        + "; ".join(
                            f"{s} ({'; '.join(ds)})"
                            for s, ds in sorted(_by_sym.items()))
                        + ".")})
        out["rows"] = rows
        # [1.0.0.69] "COMO LER ESTE ÍNDICE" (z.ai's one-thing on the
        # .68 reviews — the composite's reading contract threaded
        # across one block: the chain changed what the NUMBER means
        # and that meaning was spread over three surfaces). Every
        # rule the level's meaning rides, ONE home, rendered as the
        # pane's own 📖 box (30-ticker-tools.js).
        out["how_to_read"] = [
            "A BASE é a média ponderada pelo free float do 1º pregão "
            "do recorte — o composto é um índice encadeado de "
            "RETORNOS diários, não uma cotação média.",
            "O DIVISOR é o universo ATIVO do INÍCIO do pregão (quem "
            "printou no pregão anterior e não passou de 21 pregões "
            "de silêncio): uma classe que entra tarde pesa a partir "
            "do pregão SEGUINTE ao seu primeiro fechamento (o dia da "
            "semente nunca é diluído por quem ainda não tinha série) "
            "e uma classe que para de printar sai do divisor após a "
            "grácia — o nível nunca dá degrau em nenhuma das bordas.",
            "QUEM NÃO PRINTA não move o nível: sem negócio no "
            "pregão, a classe não contribui retorno — cada papel lê "
            "o SEU último fechamento, não um calendário comum.",
            "A REENTRADA REBASEIA: uma classe que volta a printar "
            "após mais de 21 pregões de silêncio NÃO contabiliza o "
            "movimento da ausência — o print de volta semeia uma "
            "base NOVA (o último = o novo fechamento) e o peso volta "
            "ao divisor no pregão seguinte (a classe estava fora do "
            "índice durante a ausência; o retorno do intervalo nunca "
            "entrou).",
            "SALTO ≥2× (desdobramento ou oscilação real): o retorno "
            "DAQUELE dia fica fora do composto e o último "
            "sincroniza — o dia nomeado e a amplitude ficam na "
            "linha 'Salto ≥2×' da tabela.",
            "Os PESOS são os ATUAIS (a última distribuição de "
            "capital declarada na CVM) aplicados a todo o histórico "
            "— não é um índice histórico com rebalanceamentos por "
            "data.",
        ]
        out["window"] = win
        out["counts"] = dict(out.get("counts") or {})
        out["counts"]["preco"] = walk["n"]
        out["total"] = walk["n"]
        out["companies"] = walk["n"]
        out["shown"] = walk["n"]
        out["session_br"] = _fmt_date(walk["last"])
        out["span_note"] = (
            f"Composto de {walk['first']} a {walk['last']} "
            f"({len(dates)} pregões no recorte de ~"
            f"{self._PRECO_SPAN_DAYS // 365} anos; a janela visível é "
            f"a dos últimos {lb} dias corridos).")
    # ── the 🔍 Busca dropdowns ──────────────────────────────────────────────
    def filters(self) -> dict[str, Any]:
        """The three search dropdowns' options — SELECT DISTINCT of the
        instruments table's MktNm / SctyCtgyNm / SgmtNm columns.

        A missing/unsynced DB answers the EMPTY sets + the note (the
        pane renders its dropdowns with just the "(todos)" default and
        names the source to run); a column that a partial sync never
        carried answers [] for the same reason.
        [v2.2.0.10] fix a — the NEVER-RAISE contract is complete: a
        corrupt or partially-replaced DB answers sqlite3.OperationalError
        on the PRAGMA/SELECT (the connect guard only caught
        FileNotFoundError, so the route 500'd); every miss now answers
        the empty-sets payload with the note carrying the reason —
        "ok" + note is the one shape the client's loadFilters renders
        (it throws on status != ok and paints .error — the pane would
        lose its dropdown placeholders entirely).
        """
        try:
            conn = _instruments_connect("instruments", read_only=True)
        except FileNotFoundError:
            return {"status": "ok", "mkts": [], "ctgys": [], "sgmts": [],
                    "note": _INSTRUMENTS_ERR}
        except Exception as e:
            # [v2.2.0.10] fix a — connect itself raising (locked/corrupt
            # DB) degrades to the same empty-sets + note shape.
            return {"status": "ok", "mkts": [], "ctgys": [], "sgmts": [],
                    "note": f"Instrumentos indisponíveis — {e}."}
        try:
            cols = {r["name"] for r in conn.execute(
                "PRAGMA table_info(instruments)").fetchall()}
            out: dict[str, list[str]] = {}
            for key, col in (("mkts", "MktNm"), ("ctgys", "SctyCtgyNm"),
                             ("sgmts", "SgmtNm")):
                if col in cols:
                    out[key] = [
                        r[0] for r in conn.execute(
                            f"SELECT DISTINCT {col} FROM instruments "
                            f"WHERE {col} IS NOT NULL AND TRIM({col}) != '' "
                            f"ORDER BY {col}").fetchall()
                    ]
                else:
                    out[key] = []
            # [v2.2.0.10] THE VOCAB COLORS (the user's ask: the three
            # dropdowns' options and the results table's cells wear the
            # MktNm/SctyCtgyNm/SgmtNm scheme — the same palette the
            # company page's Instrumento B3 pills ride). One map per
            # vocabulary rides the payload; the client paints the
            # <option> backgrounds and the table's v-pills from it.
            out["mkt_colors"] = {v: _mkt_color(v) for v in out["mkts"]}
            out["ctgy_colors"] = {v: _ctgy_color(v) for v in out["ctgys"]}
            out["sgmt_colors"] = {v: _sgmt_color(v) for v in out["sgmts"]}
            return {"status": "ok", **out}
        except Exception as e:
            # [v2.2.0.10] fix a — the operational-error guard (corrupt
            # DB / PRAGMA miss): the empty-sets + note shape, never a
            # raise. The note rides the results area (loadFilters' own
            # degraded render path).
            return {"status": "ok", "mkts": [], "ctgys": [], "sgmts": [],
                    "note": f"Instrumentos indisponíveis — {e}."}
        finally:
            conn.close()

    # ── the 🔍 Busca query ─────────────────────────────────────────────────
    def search(self, q: str = "", mkt: str = "", ctgy: str = "",
               sgmt: str = "", limit: int = 200) -> dict[str, Any]:
        """The instruments catalog search — TckrSymb + whatever of the
        relevant columns the synced table carries (PRAGMA-checked: the
        CSV schema is DYNAMIC, 10 to 52 columns).

        ``q`` → TckrSymb LIKE %q% OR CrpnNm LIKE %q% (wildcards
        escaped); ``mkt``/``ctgy``/``sgmt`` → exact match on MktNm /
        SctyCtgyNm / SgmtNm (the dropdowns' own values). ORDER BY
        TckrSymb, LIMIT clamped 1..200. An empty q + no filter answers
        the EMPTY rows (the table holds ~169K instruments — a bare
        "dump everything" is never what the pane wants).
        [v2.2.0.10] THE ISIN TWIN (the user's ask: "make it search by
        ticker, name and isin as well") — a q also probes ISIN LIKE
        when the synced table carries the column (the PRAGMA gate
        keeps a partial 10-column sync honest).
        [1.0.0.62] THE VOCABULARY TWIN (the user's report: "you
        excluded EQUITY-DERIVATE - OPTION ON EQUITIES from the
        search") — a q also probes MktNm/SctyCtgyNm/SgmtNm now: the
        family's own phrase answers its instruments (the phrase is
        not a ticker/name/ISIN, so the free-text q widened).
        [v2.2.0.10] fix a — the NEVER-RAISE contract is complete: an
        sqlite3.OperationalError (corrupt/partially-replaced DB) used
        to escape the FileNotFoundError-only connect guard and 500
        the route; every miss now answers the structured error payload
        ("status": "error" — runSearch renders non-ok/not_synced as
        the error box, never a crash).
        """
        try:
            limit = max(1, min(200, int(limit)))
        except (TypeError, ValueError):
            limit = 200

        try:
            conn = _instruments_connect("instruments", read_only=True)
        except FileNotFoundError:
            return {"status": "not_synced", "error": _INSTRUMENTS_ERR,
                    "columns": [], "rows": []}
        except Exception as e:
            # [v2.2.0.10] fix a — connect itself raising (locked/corrupt
            # DB): the structured error payload, never a raise.
            return {"status": "error",
                    "error": f"Instrumentos indisponíveis — {e}.",
                    "columns": [], "rows": []}

        try:
            col_rows = conn.execute(
                "PRAGMA table_info(instruments)").fetchall()
            cols = {r["name"] for r in col_rows}
            # TckrSymb is the one column that must exist (it's the
            # table's pk); the rest ride if the sync carried them.
            # [v2.2.0.11] THE ORDER SWAP (the user's ask: Mercado -
            # Categoria - Segmento, was Categoria - Segmento - Mercado)
            # — the payload's columns drive BOTH the dropdown order and
            # the results table's headers.
            wanted = ["TckrSymb", "CrpnNm", "MktNm", "SctyCtgyNm",
                      "SgmtNm", "ISIN"]
            select_cols = [c for c in wanted if c in cols]
            if "TckrSymb" not in select_cols:
                # A table without the pk column is not the instruments
                # catalog we know — degrade to the same not_synced read.
                return {"status": "not_synced", "error": _INSTRUMENTS_ERR,
                        "columns": [], "rows": []}

            q = (q or "").strip()
            mkt = (mkt or "").strip()
            ctgy = (ctgy or "").strip()
            sgmt = (sgmt or "").strip()
            if not q and not (mkt or ctgy or sgmt):
                # don't dump the table — the pane asks, then receives.
                return {"status": "ok", "columns": select_cols, "rows": []}

            where: list[str] = []
            params: list[Any] = []
            if q:
                # [1.0.0.65] THE FOLD replaces the UPPER pair (the .64
                # fix closed the ASCII-case hole; the accent hole
                # stayed — openai P2-3/claude P2/z.ai F3 all RAN it:
                # SQLite's UPPER is ASCII-only, so 'petró' missed
                # 'PETRÓBRAS' on one engine and matched on the other).
                # The pattern folds ONCE in Python (_fold_text — the
                # same vocabulary the column side answers); the column
                # rides FOLD(col) — the registered Python function on
                # SQLite, the translate(upper(…)) chain on the
                # external PostgreSQL (pg._translate's own pass).
                # Case AND accents fold together on both engines,
                # both sides (so 'petro' finds 'PETRÓBRAS' too).
                _register_fold(conn)
                like = f"%{_fold_text(_like_escape(q))}%"
                conds = ["FOLD(TckrSymb) LIKE ? ESCAPE '\\'"]
                params.append(like)
                if "CrpnNm" in select_cols:
                    conds.append("FOLD(CrpnNm) LIKE ? ESCAPE '\\'")
                    params.append(like)
                # [v2.2.0.10] the ISIN twin — a q probes ISIN too (when
                # the column rides the synced schema).
                if "ISIN" in select_cols:
                    conds.append("FOLD(ISIN) LIKE ? ESCAPE '\\'")
                    params.append(like)
                # [1.0.0.62] THE VOCABULARY TWIN — a q probes the three
                # vocabulary columns too (PRAGMA-gated like ISIN): the
                # family phrase IS a search term ("OPTION ON EQUITIES",
                # "EQUITY-DERIVATE", "FORWARD"…) — the user's report
                # ("you excluded EQUITY-DERIVATE - OPTION ON EQUITIES
                # from the search") read a q that never matched: the
                # phrase is not a ticker/name/ISIN. The dropdown
                # filters keep their exact-match contract; only the
                # free-text q widens.
                for _vcol in ("MktNm", "SctyCtgyNm", "SgmtNm"):
                    if _vcol in select_cols:
                        conds.append(
                            f"FOLD({_vcol}) LIKE ? ESCAPE '\\'")
                        params.append(like)
                where.append("(" + " OR ".join(conds) + ")")
            for col, val in (("MktNm", mkt), ("SctyCtgyNm", ctgy),
                             ("SgmtNm", sgmt)):
                if val and col in select_cols:
                    where.append(f"{col} = ?")
                    params.append(val)

            sql = ("SELECT " + ", ".join(select_cols)
                   + " FROM instruments")
            if where:
                sql += " WHERE " + " AND ".join(where)
            # [1.0.0.63] THE RELEVANCE RANK (deepseek P3-4 · openai P3
            # — the .62 vocabulary widening answered every match with
            # the same weight: a query matching a family phrase and a
            # query matching a ticker treated equally, the first 200
            # ALPHABETICAL rows winning "OPTION ON EQUITIES" while
            # the user's own ticker rode under the cap). The free-text
            # q ranks now: the EXACT ticker first, the ticker PREFIX
            # next, then the name/ISIN matches, the vocabulary-only
            # matches last — TckrSymb the stable tiebreak, the SAME
            # escape the WHERE rides. A dropdown-only search (no q)
            # keeps the plain alphabetical order.
            where_params = list(params)
            if q:
                ql = _fold_text(_like_escape(q))
                rank_terms: list[str] = []
                rank_params: list[Any] = []
                # [1.0.0.65] the rank rides the SAME fold the WHERE
                # owns (an accented q ranks its accented ticker first
                # — a bare UPPER would have ranked nothing)
                rank_terms.append("FOLD(TckrSymb) = ?")
                rank_params.append(_fold_text(q))
                rank_terms.append(
                    "FOLD(TckrSymb) LIKE ? ESCAPE '\\'")
                rank_params.append(_fold_text(_like_escape(q)) + "%")
                _txt = []
                if "CrpnNm" in select_cols:
                    _txt.append("FOLD(CrpnNm) LIKE ? ESCAPE '\\'")
                    rank_params.append("%" + ql + "%")
                if "ISIN" in select_cols:
                    _txt.append("FOLD(ISIN) LIKE ? ESCAPE '\\'")
                    rank_params.append("%" + ql + "%")
                if _txt:
                    rank_terms.append("(" + " OR ".join(_txt) + ")")
                sql += (" ORDER BY CASE "
                        + " ".join(f"WHEN {t} THEN {i}"
                                   for i, t in enumerate(rank_terms))
                        + f" ELSE {len(rank_terms)} END"
                        + ", TckrSymb LIMIT ?")
                params = where_params + rank_params + [limit]
            else:
                sql += " ORDER BY TckrSymb LIMIT ?"
                params = where_params + [limit]
            rows = conn.execute(sql, params).fetchall()
            # [1.0.0.63] THE CAP DISCLOSURE (z.ai's surface note on
            # the .62 review): a q that matched more instruments than
            # the limit serves (the vocabulary families match
            # thousands) used to answer silently truncated — the pane
            # never said. The COUNT runs ONLY on the capped boundary
            # (rows == limit), the same WHERE, and the payload carries
            # the true total for the client's own note.
            total = len(rows)
            if q and len(rows) >= limit:
                try:
                    csql = "SELECT COUNT(*) FROM instruments"
                    if where:
                        csql += " WHERE " + " AND ".join(where)
                    crow = conn.execute(csql, where_params).fetchone()
                    total = int(crow[0] or len(rows))
                except Exception:
                    total = len(rows)
            # [v2.2.0.10] THE VOCAB COLORS — the same MktNm/Categoria/
            # Segmento palette rides the results (one map per column of
            # the DISTINCT values the page carries — smaller than a
            # per-cell color and the client caches it for the next
            # search's render too).
            def _vocab_maps() -> dict[str, dict[str, str]]:
                maps: dict[str, dict[str, str]] = {}
                for col, fn in (("MktNm", _mkt_color),
                                ("SctyCtgyNm", _ctgy_color),
                                ("SgmtNm", _sgmt_color)):
                    if col in select_cols:
                        vals = {str(r[col]) for r in rows
                                if r[col] not in (None, "")}
                        maps[col] = {v: fn(v) for v in vals}
                return maps
            return {"status": "ok", "columns": select_cols,
                    "colors": _vocab_maps(),
                    "count": len(rows), "total": total,
                    "rows": [dict(r) for r in rows]}
        except Exception as e:
            # [v2.2.0.10] fix a — the operational-error guard (corrupt
            # DB / PRAGMA miss / SELECT on a half-replaced file): the
            # structured error payload — runSearch renders non-ok as the
            # pane's error box, never a 500.
            return {"status": "error",
                    "error": f"Instrumentos indisponíveis — {e}.",
                    "columns": [], "rows": []}
        finally:
            conn.close()

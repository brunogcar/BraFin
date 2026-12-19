"""webui/services/company_tabs.py — [1.0.0.19] THE EMPTY-TAB HIDES.

The user's ask: "if a company doesnt have entries on option or
emprestimos, or each of the individual subtabs on company > extra — hide
that tab or subtab". The company page's honest-visibility rule
([v2.2.1.0] — the not-common tabs hide ONLY when there is no data) had
two holes this round closes:

  · THE MAIN TABS — Opções and 🤝 Empréstimos already owned probes, but
    they lived inline in routes/pages.py's _company_caps reading the
    ExtraService capabilities; the Extra TAB lit on LENDING data alone
    ([1.0.0.8]'s any-verdict) — a company whose seven Extra subtabs are
    ALL empty still saw the 🧩 button;
  · THE SUBTABS — company > Extra renders every one of its seven
    subtab buttons unconditionally (a receipts-only company showed
    📈 Stock Future ⚖️ Rights 🎟️ Warrants 🧊 Block Trading 🧮 Termo 🌙
    After Hours — six empty panes deep-linked from the nav itself).

THE CONTRACT (three rules, ONE home):
  1. CHEAP — every check is an EXISTENCE read (SELECT 1 … LIMIT 1, or
     the one issuer-root scan the ExtraService read itself rides) on
     the SAME table the tab's pane reads, one connection per DB,
     batched in this module so a company-page render pays each DB at
     most once (the nav renders on EVERY company page load — the probes
     must never own the request);
  2. FAIL-OPEN — a missing/locked DB is NOT a "no data" verdict: every
     probe answers True on unknown (the tab stays visible; the pane's
     own honest empty names the source to sync — deepseek #1 / openai
     P1's contract, generalized to every check);
  3. THE DEEP LINKS STAY LIVE — hiding is a NAV affordance only: the
     routes keep rendering the honest empty state at every URL (a
     bookmark never 404s and never redirect-loops).

THE READS (one per tab/subtab — the same fence the pane's own read owns):
  has_options(t)     → b3/cotahist.db cotahist_derivatives, underlying =
                       the issuer ROOT (PETR4 → PETR — the chain read
                       the Opções tab's Cadeia/Volume/IV subtabs ride)
                       OR [1.0.0.20] the derivatives.db open-positions
                       book (SgmtNm EQUITY CALL/PUT, the Posições/
                       Evolução read); no chain AND no positions → no
                       Opções tab at all;
  has_emprestimos(t) → b3/lending.db lending_open_positions, the page's
                       OWN ticker (the 🤝 tab's own fence — a sibling
                       class PETR3 is PETR3's page's data);
  extra_sub_caps(t)  → the company > Extra subtabs, BATCHED:
                       stock_futures / receipts / warrants → the
                       instruments.db issuer-root scan (SctyCtgyNm
                       substrings) + the ownership fence;
                       rights → the same scan + dividends.db
                       subscriptions (the subtab renders the Histórico
                       de subscrições even with zero catalog rights —
                       the ISIN-family fallback included, as a SUPERSET
                       probe that can only over-show, never hide);
                       block_trading → the scan's BLOCK rows with the
                       OWN-CLASS rule (PETR4 page → PETR4M/PETR4Q,
                       never a sibling PETR3M);
                       termo → derivatives.db (SgmtNm EQUITY FORWARD /
                       FORWARD, TckrSymb = the page's class + 'T');
                       after_hours → after_hours.db, the page's own
                       ticker.

The per-subtab thin wrappers (has_termo, has_receipts, …) ride the
SAME memoized batch — one scan, seven answers (the ExtraService's own
one-read-many-answers rule, [v2.2.1.1] openai Finding B, applied to the
nav). The fences below MIRROR webui/services/extra.py's _root_of/
_norm_root/_row_in_root (this module never imports another task's
privates; the mirror is documented here so the integrator can re-unify
them — the probes and the tables must keep agreeing).
"""
from __future__ import annotations

import re

# ── the issuer-root shapes (extra.py's mirror — see the module header) ──────
# PETR4 → PETR: strip the trailing share-class digits (units keep their
# 11, BDRs keep their 3x — PETR11 → PETR, AAPL34 → AAPL).
_FUT_SHAPE = re.compile(r"^[A-Z]{3,6}[A-Z][FGHJKMNQUVXZ]\d{2}$")
_FUT_REST = re.compile(r"^[A-Z][FGHJKMNQUVXZ]\d{2}$")


def _root_of(ticker: str) -> str:
    t = (ticker or "").strip().upper()
    i = len(t)
    while i > 0 and t[i - 1].isdigit():
        i -= 1
    return t[:i] if i else t


def _is_termo_symbol(sym: str) -> bool:
    """ISSUER ROOT + class digits + terminal T (PETR4T · AXIA3T · TIET11T)."""
    s = str(sym or "").strip().upper()
    if not s.endswith("T") or len(s) < 3:
        return False
    cls = s[:-1]
    i = len(cls)
    while i > 0 and cls[i - 1].isdigit():
        i -= 1
    return 3 <= i < len(cls) and cls[:i].isalpha()


def _norm_root(ticker: str) -> str:
    """The ISSUER root of an instrument ticker (extra.py's mirror):
    futures keep ROOT+class-letter (ABEVOQ26 → ABEV), a termo symbol
    strips its T (PETR4T → PETR), then trailing digits and the one
    market-suffix letter after a digit (F/M/Q/D/E) go (BBDC1F → BBDC,
    PETR4D → PETR)."""
    t = (ticker or "").strip().upper()
    if _FUT_SHAPE.match(t):
        return t[:-4]
    if _is_termo_symbol(t):
        return _norm_root(t[:-1])
    t = t.rstrip("0123456789")
    while len(t) > 1 and t[-1] in "FMQDE" and t[-2].isdigit():
        t = t[:-1].rstrip("0123456789")
    return t


def _row_in_root(tk_sym: str, und: str, asst: str, root: str) -> bool:
    """The issuer-ownership fence (extra.py's mirror): the row belongs
    to the issuer when its ticker, underlying or Asst really roots to
    the root, or (the futures' own shape) ROOT + one class letter +
    month code + YY. A prefix alone is discovery, never ownership
    (PETRAB1 never rides PETR4's nav)."""
    if not root:
        return False
    for v in (tk_sym, und, asst):
        v = str(v or "").strip().upper()
        if v and _norm_root(v) == root:
            return True
    if tk_sym and _FUT_SHAPE.match(tk_sym) \
            and tk_sym[:len(root)] == root \
            and _FUT_REST.match(tk_sym[len(root):]):
        return True
    return False


# ── the shared connect/close/read plumbing (every probe's own fence) ────────

def _root_sig() -> str:
    """The memo's data-root signature ("" when the root can't resolve —
    the same _caps_sig contract routes/pages.py owns)."""
    try:
        from data_sources._base.catalog import resolve_data_root
        return str(resolve_data_root()[0])
    except Exception:
        return ""


def _one(db: str, sql: str, params: tuple) -> bool | None:
    """ONE indexed existence read against a B3-api DB — True (row),
    False (real empty) or None (unknown: no DB, no table, a locked
    file — the fail-open signal, never a false 'no data')."""
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect(db, read_only=True)
    except Exception:
        return None
    try:
        hit = conn.execute(sql, params).fetchone()
        return hit is not None
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ── the main-tab probes ─────────────────────────────────────────────────────

def has_options(ticker: str) -> bool:
    """The Opções tab — [1.0.0.20] the OR of the tab's TWO data
    sources (openai's review on 1.0.0.19, P2): the cotahist
    derivatives CHAIN for the issuer's root (the Cadeia/Volume/Vol.
    Implícita read) OR the derivatives.db open-positions book (the
    Posições/Evolução read — a different source the tab also owns).
    The old chain-only gate hid the whole tab — Posições and Evolução
    included — for a company whose open-interest book was synced but
    whose chain never landed (the positions pane stayed deep-linkable
    but the nav never offered it).

    THE COMPOSITE'S OWN FAILO-OPEN REFINEMENT: an UNKNOWN chain db
    keeps the tab exactly as ever (the primary source is unreadable —
    never a hide); but when a READABLE chain answers a real-empty, the
    positions book's own UNKNOWN does not resurrect the tab (the
    primary's verdict wins; the deep link stays live and the 5-minute
    memo re-answers after a sync) — only REAL positions data does.
    """
    tk = (ticker or "").strip().upper()
    root = _root_of(tk)
    chain = _one_cotahist(
        "SELECT 1 FROM cotahist_derivatives WHERE underlying = ? LIMIT 1",
        (root,))
    if chain is None or chain:
        # unknown chain db (fail-open) or a real chain → the tab lives
        return True
    # the chain is a real-empty: the positions book gets its own vote
    # (SgmtNm EQUITY CALL/PUT, the issuer root's own series — GLOB
    # ROOT[0-9]* keeps the ownership fence: PETRAB1 never rides PETR4)
    pos = _one(
        "derivatives",
        "SELECT 1 FROM derivatives WHERE SgmtNm IN"
        " ('EQUITY CALL','EQUITY PUT')"
        " AND TckrSymb GLOB ? LIMIT 1",
        (root + "[0-9]*",))
    return bool(pos)


def has_emprestimos(ticker: str) -> bool:
    """The 🤝 Empréstimos tab — the page's OWN ticker's rows in
    lending.db (the tab's own fence: a sibling class PETR3 is PETR3's
    page's data). A missing lending.db stays fail-open."""
    tk = (ticker or "").strip().upper()
    hit = _one("lending",
               "SELECT 1 FROM lending_open_positions"
               " WHERE TckrSymb = ? LIMIT 1", (tk,))
    return True if hit is None else hit


def _one_cotahist(sql: str, params: tuple) -> bool | None:
    """The cotahist twin of _one (a different catalog module)."""
    try:
        from data_sources.b3.cotahist.catalog import connect as _cot
        conn = _cot(read_only=True)
    except Exception:
        return None
    try:
        hit = conn.execute(sql, params).fetchone()
        return hit is not None
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ── the Extra-subtab batch ──────────────────────────────────────────────────

# the five catalog buckets — id, the SctyCtgyNm substring, the SgmtNm
# substring (block_trading rides BOTH; extra.py's _EXTRA_BUCKETS mirror).
_CATALOG_BUCKETS = (
    ("stock_futures", "STOCK FUTURE", ""),
    ("receipts", "RECEIPT", ""),
    ("rights", "RIGHT", ""),
    ("warrants", "WARRANT", ""),
    ("block_trading", "BLOCK", "BLOCK"),
)

# every company > Extra subtab (nav.py's Extra entry, in bar order).
EXTRA_SUBS = ("stock_futures", "receipts", "rights", "warrants",
              "block_trading", "termo", "after_hours")

_MEMO: dict[str, tuple[float, str, dict[str, bool]]] = {}
_TTL = 300.0


def _catalog_caps(tk: str, root: str) -> dict[str, bool]:
    """The five instruments-catalog buckets + db_ok — ONE issuer-root
    scan (the same discovery WHERE the ExtraService read rides), the
    same ownership fence and the same bucket predicates; EXISTENCE
    only (the table read's dedup never turns a row into a zero). A
    missing/locked catalog answers db_ok=False with every bucket True
    (the fail-open read — unknown is never "no data")."""
    fail = {"db_ok": False, **{b[0]: True for b in _CATALOG_BUCKETS}}
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect("instruments", read_only=True)
    except Exception:
        return fail
    try:
        avail = {r[1] for r in conn.execute(
            "PRAGMA table_info(instruments)").fetchall()}
        if not avail:
            return fail
        where = ["TckrSymb LIKE ?", "UndrlygTckrSymb1 LIKE ?"]
        params: list = [root + "%", root + "%"]
        if "Asst" in avail:
            # the futures carry their underlying on Asst (Undrlyg reads
            # empty for them) — the same OR chain the service rides.
            where.append("Asst LIKE ?")
            params.append(root + "%")
        rows = conn.execute(
            "SELECT TckrSymb, UndrlygTckrSymb1, Asst, SctyCtgyNm, SgmtNm"
            " FROM instruments WHERE " + " OR ".join(where),
            params).fetchall()
    except Exception:
        return fail
    finally:
        try:
            conn.close()
        except Exception:
            pass
    caps = {"db_ok": True, **{b[0]: False for b in _CATALOG_BUCKETS}}
    for r in rows:
        if not _row_in_root(str(r[0] or ""), str(r[1] or ""),
                            str(r[2] or ""), root):
            continue
        ctgy = str(r[3] or "").strip().upper()
        sgmt = str(r[4] or "").strip().upper()
        sym = str(r[0] or "").strip().upper()
        for sub, c_like, s_like in _CATALOG_BUCKETS:
            in_ctgy = bool(c_like and c_like in ctgy)
            in_sgmt = bool(s_like and s_like in sgmt)
            if sub == "block_trading":
                # [v2.2.1.18] U3 — the OWN-CLASS rule: only the page's
                # own class's lots light its button (PETR4M/PETR4Q on
                # the PETR4 page, never a sibling PETR3M).
                if (in_ctgy or in_sgmt) and sym.startswith(tk):
                    caps[sub] = True
            elif in_ctgy:
                caps[sub] = True
    return caps


def _has_subscriptions(tk: str, root: str) -> bool:
    """Rights' SECOND source — the B3 dividends subscriptions history
    (the subtab renders the Histórico de subscrições even with zero
    catalog rights). The SUPERSET probe (ticker LIKE root% OR the exact
    ticker OR the BR+root ISIN family — the service's own two-path
    read, unfenced): it can only over-show, never hide data."""
    try:
        from data_sources.b3.dividends.catalog import connect as _div
        conn = _div(read_only=True)
    except Exception:
        return True   # unknown — the fail-open read
    try:
        hit = conn.execute(
            "SELECT 1 FROM subscriptions"
            " WHERE ticker LIKE ? OR ticker = ? OR isin_code LIKE ?"
            " LIMIT 1", (root + "%", tk, "BR" + root + "%")).fetchone()
        return hit is not None
    except Exception:
        return True
    finally:
        try:
            conn.close()
        except Exception:
            pass


def extra_sub_caps(ticker: str) -> dict[str, bool]:
    """The batched company > Extra subtab verdicts — {db_ok,
    stock_futures, receipts, rights, warrants, block_trading, termo,
    after_hours} — ONE read per DB (instruments · derivatives ·
    after_hours · dividends), memoized per ticker + data root for 5
    minutes (the nav renders on every company page load AND every
    Extra fragment fetch; one memo answers both). The returned dict is
    SHARED (callers read, never mutate)."""
    import time as _time
    tk = (ticker or "").strip().upper()
    root = _root_of(tk)
    now = _time.monotonic()
    sig = _root_sig()
    hit = _MEMO.get(tk)
    if hit and now - hit[0] < _TTL and hit[1] == sig:
        return hit[2]
    caps = _catalog_caps(tk, root)
    # termo — the page's OWN class contract (PETR4T on the PETR4 page;
    # a sibling class's forward is its own page's data).
    hit_t = _one("derivatives",
                 "SELECT 1 FROM derivatives"
                 " WHERE (SgmtNm = 'EQUITY FORWARD' OR SgmtNm = 'FORWARD')"
                 " AND TckrSymb = ? LIMIT 1", (tk + "T",))
    caps["termo"] = True if hit_t is None else hit_t
    # after-hours — the page's OWN ticker (the user's rule: "only the
    # same ticker as the company").
    hit_ah = _one("after_hours",
                  "SELECT 1 FROM after_hours WHERE TckrSymb = ? LIMIT 1",
                  (tk,))
    caps["after_hours"] = True if hit_ah is None else hit_ah
    # rights' second source — only when the catalog answered a real
    # empty (the fail-open verdicts above never re-read).
    if not caps["rights"]:
        caps["rights"] = _has_subscriptions(tk, root)
    if len(_MEMO) >= 64:
        _MEMO.clear()
    _MEMO[tk] = (now, sig, caps)
    return caps


# ── the per-subtab thin wrappers (one scan, seven answers — the
#    wrappers ride the memoized batch so every caller shares the read) ──────

def has_stock_futures(ticker: str) -> bool:
    return extra_sub_caps(ticker)["stock_futures"]


def has_receipts(ticker: str) -> bool:
    return extra_sub_caps(ticker)["receipts"]


def has_rights(ticker: str) -> bool:
    return extra_sub_caps(ticker)["rights"]


def has_warrants(ticker: str) -> bool:
    return extra_sub_caps(ticker)["warrants"]


def has_block_trading(ticker: str) -> bool:
    return extra_sub_caps(ticker)["block_trading"]


def has_termo(ticker: str) -> bool:
    return extra_sub_caps(ticker)["termo"]


def has_after_hours(ticker: str) -> bool:
    return extra_sub_caps(ticker)["after_hours"]

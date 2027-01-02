"""webui/services/empresa/company_tabs.py — [1.0.0.19] THE EMPTY-TAB HIDES.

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
                       Evolução read; [1.0.0.21] fenced like the pane
                       itself — TckrSymb LIKE root% + longer-than-root
                       + the probe-then-filter Asst = root, see
                       _positions_vote — the GLOB root[0-9]* of
                       1.0.0.20 matched no real series); no chain AND
                       no positions → no Opções tab at all;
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
nav). The fences below MIRROR webui/services/extra/extra.py's _root_of/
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

# [1.0.0.69] THE SIG'S OWN TTL WINDOW (openai's P3 + z.ai's P3-3 on
# the .68): _root_sig() answered THREE external connections
# (instruments · derivatives · after_hours MAX(synced_at)) on EVERY
# call — and extra_caps() computes the sig BEFORE checking _MEMO, so
# even a warm capability verdict paid the round trips. The
# _IDX_SIG_MEMO pattern (portfolio_views.py) rides here now: 3s
# monotonic cache on the sig itself — a same-process sync still
# invalidates the verdict promptly (the MEMBERSHIP memo's own 300s
# TTL is what holds the shape; the sig only feeds its key).
_ROOT_SIG_MEMO: tuple[float, str] = (0.0, "")


def _root_sig() -> str:
    """The memo's data-root signature ("" when the root can't resolve —
    the same _caps_sig contract routes/pages.py owns).
    [1.0.0.67] THE SOURCES' OWN FINGERPRINTS JOIN THE KEY (openai's
    P2 on the .66): the key was the data-root STRING alone, so a
    same-process sync NEVER busted the memo — a newly available
    stock-future tab stayed hidden for the rest of the 5-minute TTL.
    The verdicts' own source files (instruments — the derivatives
    chapter rides inside it — · derivatives · after_hours) join with
    their (WAL-aware mtime, size) stamps: a sync rewrites the file
    and busts the key by construction, the same signal every walk
    signature in the tree already rides.
    [1.0.0.68] THE EXTERNAL HALF (mistral's F-2 on the .67 — the
    .67 shipped this exact class for the MEMBERSHIP memo and missed
    it here): _one() routes through the external adapter (the server
    is the source of truth) but the fingerprints above stat the
    LOCAL files — which on an external-only box do not exist (a
    CONSTANT ":-" key) or exist and are not what the server reads.
    A same-process server-side sync that adds a stock-future chapter
    never busted the key, and the new tab stayed hidden for the whole
    TTL. External mode now keys on each source's server
    MAX(synced_at) — the same five lines the membership memo's
    _idx_memo_sig owns, one branch.
    [1.0.0.69] THE 3s TTL: the sig answers from the window when the
    root is unchanged — the three connection round trips ride once
    per window, never once per call."""
    import time as _time
    import os as _os
    _now = _time.monotonic()
    _hit_at, _hit_sig = _ROOT_SIG_MEMO
    try:
        from data_sources._base.catalog import resolve_data_root
        _root = str(resolve_data_root()[0])
    except Exception:
        return ""
    # [1.0.0.69] THE TTL FAST PATH IS EXTERNAL-ONLY: the window saves
    # the THREE server round trips the external branch pays — in file
    # mode the fingerprint is three cheap stat() calls, and the .67
    # contract (a reseeded file inside the TTL must BUST the memo)
    # reads the fresh stats every call.
    _external = _os.environ.get(
        "WEBUI_DB_SOURCE", "").strip().lower() == "external"
    if _external and _hit_sig and _hit_at \
            and _hit_sig.startswith(_root + "|") \
            and (_now - _hit_at) < 3.0:
        return _hit_sig
    out = [_root]
    if _os.environ.get(
            "WEBUI_DB_SOURCE", "").strip().lower() == "external":
        # the server owns the story — each source's own newest
        # synced_at busts the key on a server-side sync
        try:
            from data_sources.b3.api.catalog import connect as _connect
            for _src in ("instruments", "derivatives",
                         "after_hours"):
                try:
                    c = _connect(_src, read_only=True)
                except Exception:
                    out.append(f"{_src}:srv:-")
                    continue
                try:
                    try:
                        row = c.execute(
                            "SELECT MAX(synced_at) AS m FROM sync_state"
                        ).fetchone()
                        out.append(f"{_src}:srv:"
                                   + str(row["m"]
                                         if row is not None
                                         and row["m"] is not None
                                         else ""))
                    except Exception:
                        out.append(f"{_src}:srv:")
                finally:
                    try:
                        c.close()
                    except Exception:
                        pass
        except Exception:
            pass
        sig = "|".join(out)
        _store_root_sig_memo(sig)
        return sig
    try:
        from data_sources.b3.api.catalog import db_path
        try:
            from data_sources._base.catalog import wal_aware_mtime_ns
        except Exception:
            wal_aware_mtime_ns = None
        for _src in ("instruments", "derivatives", "after_hours"):
            try:
                _p = db_path(_src)
                if wal_aware_mtime_ns is not None:
                    try:
                        _m = wal_aware_mtime_ns(_p)
                    except Exception:
                        _m = _os.path.getmtime(_p)
                else:
                    _m = _os.path.getmtime(_p)
                out.append(f"{_src}:{_m}:{_os.path.getsize(_p)}")
            except Exception:
                out.append(f"{_src}:-")
    except Exception:
        pass
    sig = "|".join(out)
    _store_root_sig_memo(sig)
    return sig


def _store_root_sig_memo(sig: str) -> None:
    """The TTL window's own put ([1.0.0.69] — the _IDX_SIG_MEMO
    pattern): module-level, monotonic-stamped, read by _root_sig's
    fast path. A module function so the tests can clear it."""
    global _ROOT_SIG_MEMO
    import time as _t
    _ROOT_SIG_MEMO = (_t.monotonic(), sig or "")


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

def _positions_vote(root: str) -> bool | None:
    """The derivatives.db open-positions book's own vote for the issuer
    root — [1.0.0.21] THE FENCE ALIGNED WITH THE PANE (five reviews on
    the 1.0.0.20 commit, P1): the 1.0.0.20 vote read
    ``TckrSymb GLOB root || '[0-9]*'`` (root + a DIGIT), a shape NO real
    B3 equity option series has — the series are root + a letter-or-digit
    + the strike digits (PETRG36 · PETRA215 · PETRD271), so
    ``'PETRG36' GLOB 'PETR[0-9]*'`` answers 0 and the Opções tab kept
    hiding over a REAL positions book: the very 1.0.0.19 hole the
    1.0.0.20 round claimed to close. The vote now fences the way the
    Posições pane's own read does (data_sources/b3/api/query_engine.py
    open_positions — the same table, the same filters):

      · ``TckrSymb LIKE root || '%' AND length(TckrSymb) > length(root)``
        — the pane's LIKE discovery plus the "longer than the root" leg
        (the root itself — the spot stock's own symbol — is never an
        option series);
      · ``SgmtNm IN ('EQUITY CALL','EQUITY PUT')`` — the pane's segment
        filter (a FINANCIAL/forward row is another tab's data);
      · ``Asst = root`` — ONLY when the derivatives table carries an
        ``Asst`` column AND a probe finds rows for ``Asst = root`` (the
        derivatives.db Asst column carries the underlying ROOT, e.g.
        'PETR' — the same probe-then-filter pattern open_positions and
        open_positions_history ride, never emptying the book on an Asst
        that carries something else). A root-carrying Asst is the
        ownership fence: PETRAB1 (Asst 'PETRAB') never rides PETR4's
        vote when the root's own rows are there to answer; an Asst the
        probe can't answer (class-carrying, empty, absent) leaves the
        LIKE discovery to the series-shape fence below — over-show is
        the fail-open direction, a hide never is.
      · ``TckrSymb GLOB root || '[A-Z][0-9]*'`` — [1.0.0.22] the
        series SHAPE (openai's P2 on the 1.0.0.21 commit): a real B3
        series is the root + a series letter (A–L calls · M–X puts) +
        the strike digits (PETRG36 · PETRA215); a root-prefix NEIGHBOUR
        such as PETRAB1 (the letter is there, the strike is not
        numeric) is refused when the Asst probe cannot vouch for the
        root — the 1.0.0.21 vote over-showed the tab on that neighbour
        alone.
        [1.0.0.23] THE GLOB'S OWN GAPS (openai P2 + deepseek P3 on the
        1.0.0.22 commit, together): SQLite GLOB has NO repetition
        operator — the trailing ``*`` is ANY-sequence, not
        ``[0-9]``-repetition, so ``PETRG3ABC`` matched (G + 3 + any);
        and the ``*`` admits ZERO strike digits, so ``PETRG`` matched
        too. The GLOB stays as the SQL PREFILTER (index-friendly),
        and the candidates walk a Python ``re.fullmatch`` — root +
        ONE series letter + ONE-OR-MORE strike digits, exactly the
        documented shape.

    ONE connection for the probe AND the vote (the pane's own shape).
    Answers True (rows), False (a real empty — the chain's real-empty
    verdict then wins, the 1.0.0.20 composite contract) or None
    (unknown: no DB, no table, a locked file — fail-closed for the
    SECONDARY source exactly as before; the primary chain's unknown
    keeps the tab).
    """
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect("derivatives", read_only=True)
    except Exception:
        return None
    seg = "SgmtNm IN ('EQUITY CALL','EQUITY PUT')"
    like = root + "%"
    try:
        avail = {r[1] for r in conn.execute(
            "PRAGMA table_info(derivatives)").fetchall()}
        # [1.0.0.22] THE SERIES-SHAPE FENCE (openai's P2 on the 1.0.0.21
        # commit — the root-prefix neighbour): the LIKE discovery finds
        # CANDIDATES; the shape says whether a candidate is an option
        # SERIES of this root at all. A real B3 equity series is the
        # root + a series letter (A–L calls · M–X puts) + the strike
        # digits (PETRG36 · PETRA215 · PETRD271) — so the GLOB
        # root||'[A-Z][0-9]*' admits every real series and refuses a
        # root-prefix NEIGHBOUR such as PETRAB1 (root PETR + AB1: the
        # letter is there, the strike is not numeric). The Asst probe
        # below stays the ownership fence when it can answer; this
        # shape leg answers when it cannot (no Asst column · a
        # class-carrying Asst · a book with no row for Asst = root),
        # where the 1.0.0.21 vote over-showed the tab on a neighbour
        # alone. Never a hide: a real series always passes the shape.
        # [1.0.0.23] THE PYTHON FULLMATCH TWIN — the GLOB's own gaps
        # (the ``*`` matches ANY sequence, not digit-repetition, and
        # admits a zero-digit strike — see the docstring) mean the
        # GLOB is only the cheap SQL prefilter now: the ONE row the
        # probe asks for is validated by the exact regex — root + a
        # series letter + one-or-more strike digits.
        import re as _re
        shape_re = _re.compile(_re.escape(root) + r"[A-Z][0-9]+")
        shape = root + "[A-Z][0-9]*"
        where = ["TckrSymb LIKE ?", "length(TckrSymb) > length(?)",
                 "TckrSymb GLOB ?", seg]
        params: list = [like, root, shape]
        if "Asst" in avail:
            # the probe — never empty the book on an Asst that does not
            # carry the root (query_engine's own rule, [v2.1.14])
            probe = conn.execute(
                "SELECT TckrSymb FROM derivatives WHERE TckrSymb LIKE ?"
                f" AND Asst = ? AND {seg} LIMIT 20",
                (like, root)).fetchall()
            # the probe's candidates ride the same fullmatch (the row
            # that satisfies BOTH the shape and the Asst fence wins;
            # when no probed candidate carries the shape, the probe
            # leg falls away and the discovery's own fullmatch owns
            # the vote)
            if probe is not None and any(
                    shape_re.fullmatch(str(r[0] or "").strip().upper())
                    for r in probe):
                where.append("Asst = ?")
                params.append(root)
        cands = [str(r[0] or "").strip().upper() for r in conn.execute(
            "SELECT TckrSymb FROM derivatives WHERE " + " AND ".join(where)
            + " LIMIT 200", tuple(params)).fetchall()]
        hit = any(shape_re.fullmatch(c) for c in cands)
        return hit
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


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

    [1.0.0.21] THE POSITIONS VOTE READS THE REAL SERIES SHAPES — see
    _positions_vote (the 1.0.0.20 GLOB root[0-9]* matched no real B3
    option ticker; the vote now mirrors the pane's LIKE + segment +
    probe-then-filter Asst fence). The composite's fail-open /
    fail-closed semantics and the memo are untouched.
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
    # (SgmtNm EQUITY CALL/PUT, the issuer root's own series — the
    # pane-aligned fence in _positions_vote keeps the ownership rule)
    return bool(_positions_vote(root))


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


def _deriv_futures_in_root(root: str) -> bool | None:
    """[1.0.0.66] THE DERIVATIVES CHAPTER'S OWN FUTURES PROBE — the
    user's report ("company extra doesn't even display the stock
    future tab, as it doesn't recognize petr4 has it").

    The BDI split the instrument catalog in two (InstrumentsEquities →
    the ``instruments`` table · InstrumentsDerivatives →
    ``instruments_derivatives``) and the stock futures LIVE in the
    derivatives chapter — the market-wide tab's own [1.0.0.62] fix and
    the company pane's own [1.0.0.23] read both walked it, but THIS
    capability scan kept reading the equities half alone, which
    "answers no future at all": every company's 📈 Stock Future subtab
    hid over a derivatives chapter full of rows (PETR4 → PETRPF27 ·
    PETRPG27 …).

    True/False when the chapter answers (a fenced root-future row
    exists or a real empty), None when it is missing/unreadable —
    the caller then keeps the equities verdict (a legacy consolidated
    instruments table still owns its futures there; a vintage DB never
    regresses). The probe rides the same discovery (TckrSymb · Asst ·
    Undrlyg LIKE root%) + the same ownership fence the pane's own
    _deriv_rows_for_root read owns."""
    if not root:
        return None
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect("instruments_derivatives", read_only=True)
    except Exception:
        return None
    try:
        avail = {r[1] for r in conn.execute(
            "PRAGMA table_info(instruments_derivatives)").fetchall()}
        if "TckrSymb" not in avail:
            return None
        where = ["TckrSymb LIKE ?"]
        params: list = [root + "%"]
        if "Asst" in avail:
            where.append("Asst LIKE ?")
            params.append(root + "%")
        if "UndrlygTckrSymb1" in avail:
            where.append("UndrlygTckrSymb1 LIKE ?")
            params.append(root + "%")
        rows = conn.execute(
            "SELECT TckrSymb, UndrlygTckrSymb1, Asst, SctyCtgyNm"
            " FROM instruments_derivatives"
            " WHERE (" + " OR ".join(where) + ")"
            " AND SctyCtgyNm LIKE ?"
            " ORDER BY TckrSymb",
            (*params, "%STOCK FUTURE%")).fetchall()
        for r in rows:
            if _row_in_root(str(r[0] or ""), str(r[1] or ""),
                            str(r[2] or ""), root):
                return True
        return False
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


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
    # [1.0.0.66] THE FUTURES CHAPTER OWNS THE VERDICT when the equities
    # half answers none — the split catalog keeps its stock futures in
    # instruments_derivatives (the pane's own read walks it since
    # [1.0.0.23]); a None probe (missing/locked chapter) keeps the
    # equities answer — a legacy consolidated instruments table still
    # owns its futures there, a vintage DB never regresses.
    if not caps["stock_futures"]:
        _deriv = _deriv_futures_in_root(root)
        if _deriv is not None:
            caps["stock_futures"] = _deriv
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

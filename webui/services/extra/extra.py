"""webui/services/extra/extra.py — the company page's Extra tab data service.

[v2.2.1.16] THE STOCK-FUTURE/RIGHTS/RECEIPTS-WARRANTS MARKET ROUND (the
roadmap's three extra items — the market read BEYOND the catalog):
  · 📈 Stock Future gains the ROLL CALENDAR (maturity × Último × the
    countdown), the VOLUME/OI RANKINGS (trades.db's daily NtlFinVol +
    the DERIVATIVES-open-position OI — OpnIntrst owns the open
    interest; FinInstrmQty/TradQty are TRADED quantities and never
    present as OI) and the BASIS vs spot (future − spot, annualized
    252/dias, the honest '—' when a leg is missing);
  · ⚖️ Rights' subscriptions gain TERP = (P + r·S)/(1+r), the
    theoretical V_right = (P − S)/(1+r) (P = the event class's own
    cotahist à-vista close — a REFERENCE read, labeled referência
    (fechamento), never live), the deadline countdown and the market
    Último vs the theoretical arbitrage;
  · 🧾 Receipts gain the premium/desconto over the underlying ONLY
    with a CONFIRMED conversion ratio (the PRAGMA-probed CnvrsnFact-
    style column — a missing ratio reads '—' with the note, NEVER an
    assumed 1:1) and 🎟️ Warrants the moneyness read (strike × spot ×
    the confirmed multiplier — missing multiplier reads '—').
Every new cell owns the honest '—' contract (a missing DB/column/row/
sentinel date answers '—', never a fabricated leg).

[1.0.0.8] THE LENDING SUBTAB (the user's ask: "is there any available
related to lending?" — the BDI 'Empréstimos de ativos' chapter):
ExtraService.lending() reads lending.db (BTBLendingOpenPosition) for
the page's OWN ticker (the after_hours fence), capabilities() gains
the own-ticker lending probe (a lent-shares-only company still lights
the tab), and the payload answers BOTH renderers (the FLAT kpis/
sections + the source-sub vocabulary the tickers renderer rides).

[v2.2.1.13] The file's header dates its LAST round. The round's
changes (openai 5 + deepseek 5 on v2.2.1.12): the COMPANY after-hours
read normalizes every RptDt to its [:10] SESSION KEY at the source
(openai 5 — a mixed-representation pregão (a date row beside a
timestamp row) used to survive the dedup as TWO sessions while the
chart truncated both to one date and summed the volumes twice; the
dedup, the KPI, the table and the chart share ONE key now), and
_norm_root delegates the TERMO shape to _is_termo_symbol (deepseek 5 —
PETR4T's root is PETR, never PETR4T; the two half-rules for one symbol
family are one).

[v2.2.1.0] THE NON-COMMON INSTRUMENTS TAB (the user's ask: "i want to
add an Extra (actuall name) tab page, for non common situations have
subtabs, where we have from SctyCtgyNm STOCK FUTURE, RECEIPTS, RIGHTS,
WARRANT and Block Trading with SgmtNm = CASH. also from SgmtNm Equity
Block Trading Lot is another non common case").

[v2.2.1.1] THE FIRST-PASS REWORK (the user's real-data report: "got
you real exemples from tickers and companies, so you can refine the
pages, some of the data seems doubled, some data missing"):

  · THE DOUBLED/TRIPLED ROWS — the B3 instruments CSV is a FULL
    DAILY SNAPSHOT and the old sync never deleted the previous day's
    rows (see data_sources/b3/api/sync_engine.py's full-snapshot
    repair), so the same instrument read 2×/3×; every read here now
    GROUPs BY TckrSymb (identical duplicates collapse) AND stays
    correct against an as-yet-un-resynced catalog.
  · THE MISSING COLUMNS — the catalog carries far more than the ten
    columns v1 read: ISIN, Asst (the derivative's own underlying —
    the ativo-objeto the futures were showing "—" for), TradgStartDt
    and TradgEndDt (the user's own listing: "important columns in
    instruments that Asst TradgStartDt TradgEndDt ISIN"); the reads
    PROBE the available columns (PRAGMA) so an older/fixture DB with
    a subset keeps working.
  · THE DAILY MARKET DATA — "some of the trading data might be on
    trades.db … MinPric MaxPric TradAvrgPric LastPric OscnPctg
    RefPric TradQty FinInstrmQty NtlFinVol" — every subtab now
    joins trades.db's LATEST RptDt row per ticker (Último · Osc. %
    · Vol. R$), the honest "no trades this session" read staying "—".
  · THE ROOT BOUNDARY (deepseek #7 / openai Finding A — "does PETR
    accidentally own PETRAB1-style foreign roots?") — the SQL keeps
    the prefix discovery, but a post-filter accepts a row only when
    the issuer's ROOT really owns it: the ticker's own root (strips
    trailing digits AND the odd-lot/block-lot suffix letters —
    BBDC1F → BBDC, AGXY3M → AGXY), the underlying's root, the Asst
    root, or the stock-future ticker shape (ROOT + type-letter +
    month-code + YY — PETRAB1 fails the month-code/digit test).
  · THE FAIL-OPEN CAPABILITY (deepseek #1 / openai P1 — a missing or
    locked instruments DB hid the whole tab, inverting the honest-
    visibility rule) — capabilities() now answers db_ok=False and
    routes/pages.py keeps the tab VISIBLE (the pane's own empty
    owns the story).
  · THE COLOR SCHEMES (the user's ask: "apply color scheme to
    Segmento and Mercado / make new column with ISIN - apply color
    scheme") — Segmento/Mercado/ISIN cells ride the vocabulary
    palette homes (skills/_colors/vocab.py) as {text, pill} cells,
    and Último wears the price-range palette (contract.price_pill).
  · THE MONEY PARSER (deepseek #2) — a dot-decimal "26.00" read
    R$ 2.600,00 (100× the strike): numeric-first, the comma-PT-BR
    string second.
  · THE RIGHTS HISTORY (deepseek #5 / openai Finding D — the table
    over-included sibling classes AND hid which class) — the event's
    own ticker (the class) is now the first column, the rows
    deduplicate, and the LIKE-root match stays only for the
    company's own root.

The B3 instruments catalog (``memory_db/b3/instruments.db`` — the
b3-api-instruments source) carries every listed instrument with its
``SctyCtgyNm`` (security category) and ``SgmtNm`` (segment). The
COMMON read (SHARES / BDR / UNIT / FUNDS / ETF …) is served by the
other company tabs; this service collects the NON-COMMON situations
that share the company's underlying root:

  stock_futures → SctyCtgyNm 'STOCK FUTURE'
  receipts      → SctyCtgyNm 'RECEIPTS'
  rights        → SctyCtgyNm 'RIGHTS' (+ the B3 subscriptions events
                  history: %, preço de subscrição, prazos)
  warrants      → SctyCtgyNm 'WARRANT'
  block_trading → the SgmtNm case: 'Equity Block Trading Lot' (and any
                  SctyCtgyNm/SgmtNm carrying BLOCK — category OR
                  segment, the user's ask named both)

HONEST VISIBILITY (the user's rule): the tab itself only RENDERS when
the company has instruments in ANY bucket (``capabilities()``); each
SUBTAB renders its own honest empty when its bucket is empty. The deep
links stay live either way (a bookmark never 404s — the fragment
endpoint answers the honest "nenhum … encontrado" payload).

Every subtab returns the v1.7 FLAT contract payload
(``{"ticker", "status": "ok", "kpis"?, "sections"}``) and renders
through the generic renderer (loadExtraSubtab → PageGrids.kpis +
valSectionsHtml in app.js) — no custom client code beyond the loader.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from webui.adapters.contract import (
    chart_section,
    error_payload,
    kpi,
    price_pill as _price_pill,
    table_section,
)
from webui.services._fmt import fmt_date as _fmt_date, fmt_num as _fmt_num

# ── the data layer ─────────────────────────────────────────────────────────
from data_sources.b3.api.catalog import connect as _instruments_connect

# ── the vocabulary palette homes (ONE definition, no forked colors —
#    the company page's Instrumento B3 pills ride the same source) ──
# [v2.2.1.2] THE CALM VARIANTS — the plain isin_type_color hashed the
#    WHOLE ISIN on an unknown type, so every extra family's code (a
#    future's BRABEV380038, a receipt's BRABCBR21PR7 …) painted a
#    different bright hue — the random rainbow the user's report
#    called "strange for all extra pages". The KNOWN variants answer a
#    color only when the vocabulary really owns the value (else None
#    → the neutral mono text); the ticker pills key the ISSUER ROOT
#    (one hue per family — ABEVOQ26 and ABEV3 read as AMBEV).
from skills._colors.vocab import (
    isin_type_color_known as _isin_color,
    issuer_root_color as _root_color,
    mkt_name_color as _mkt_color,
    sgmt_name_color as _sgmt_color,
    # [v2.2.1.10] the user's ask ("add color scheme to categoria") —
    # the SctyCtgyNm vocabulary paints the Categoria cells the same
    # way Segmento/Mercado already paint.
    scty_ctgy_color as _ctgy_color,
    ticker_suffix_color_known as _suffix_color,
    # [v2.2.1.9] the per-family hues (the T termo rule + the user's
    # per-sub colors — futures month-shade orange, receipts/rights/
    # warrants/block single hues with the F variant surpassing the
    # odd-lot rule).
    family_ticker_color as _family_color,
    TERMO_COLOR as _TERMO_COLOR,
)

# [1.0.0.19] THE DERIVATIVES MARKET-SIZE CONTEXT — the shared
# "Tamanho do mercado" builder (the daily-averages régua table) lives in
# the Opções service: the spin-off boundary's ONE licensed home for the
# query_engine reader doors it calls. The 🧮 Termo payload borrows it
# through this cross-service import — one home, no forked copies.
# [1.0.0.25] the MtM KPI builder left this import (the KPI row it
# served left the termo page with the widgets — the user's own
# verdict); the builder stays exported for the Opções family's own
# KPI rows.
from webui.services.opcoes.options import (
    derivatives_market_size_section,
)


# The five buckets — id, the PT-BR label, the SctyCtgyNm match, and the
# SgmtNm match (block_trading rides BOTH: the user's ask named the
# category AND the 'Equity Block Trading Lot' segment twin).
_EXTRA_BUCKETS: list[dict[str, Any]] = [
    {"id": "stock_futures", "label": "📈 Stock Future",
     "ctgy_like": "STOCK FUTURE", "sgmt_like": None,
     "empty": "Nenhum stock future encontrado para esta companhia — "
              "sincronize a fonte b3-api-instruments (B3 API — "
              "instrumentos) se faltar catálogo."},
    {"id": "receipts", "label": "🧾 Receipts",
     "ctgy_like": "RECEIPT", "sgmt_like": None,
     "empty": "Nenhum recibo (receipt) encontrado para esta companhia."},
    {"id": "rights", "label": "⚖️ Rights",
     "ctgy_like": "RIGHT", "sgmt_like": None,
     "empty": "Nenhum direito de subscrição (right) encontrado para esta "
              "companhia — o histórico de eventos de subscrição (B3 "
              "dividendos) também aparece aqui quando houver."},
    {"id": "warrants", "label": "🎟️ Warrants",
     "ctgy_like": "WARRANT", "sgmt_like": None,
     "empty": "Nenhum warrant encontrado para esta companhia."},
    {"id": "block_trading", "label": "🧊 Block Trading",
     "ctgy_like": "BLOCK", "sgmt_like": "BLOCK",
     "empty": "Nenhum instrumento de block trading (lote) encontrado "
              "para esta companhia."},
]
_BUCKET_IDS = [b["id"] for b in _EXTRA_BUCKETS]
_BUCKET_BY_ID = {b["id"]: b for b in _EXTRA_BUCKETS}

# [v2.2.1.1] the columns the Extra tables read — every entry PROBED
# (the catalog's real CSV carries all of them; the test fixtures and
# older DBs carry the ten v1 read — the SELECT asks for the
# intersection, never a "no such column").
_WANT_COLS = ("TckrSymb", "CrpnNm", "UndrlygTckrSymb1", "Asst", "ISIN",
              "SctyCtgyNm", "SgmtNm", "MktNm", "ExrcPric", "XprtnDt",
              "OptnStyle", "OptnTp", "TradgStartDt", "TradgEndDt")

# [v2.2.1.16] THE CONVERSION-RATIO CANDIDATES — the receipts' premium
# and the warrants' multiplier read a CONFIRMED ratio the instruments
# catalog may or may not carry (B3's own column is CnvrsnFact-shaped;
# the vintage here is a PARTIAL sync — the house PRAGMA rule, never
# assume). The candidates join _WANT_COLS: a catalog that carries one
# answers its per-row value, a catalog that carries none reads the
# honest '—' with the "razão de conversão não confirmada" note — NEVER
# an assumed 1:1.
# [1.0.0.23] PRICFCTR JOINS THE CANDIDATES, LAST — the BDI catalog
# (InstrumentsEquities, the shape every fresh install carries since
# the legacy CSV retired) grows none of the legacy ratio columns; its
# OWN price factor (PricFctr — verified live: '1' on every receipts/
# rights/warrant row) is the catalog's own confirmed ratio, so the
# premium tables read a REAL factor on BDI shapes too (the legacy
# columns still win when present — the older catalog's richer names).
_RATIO_COLS = ("CnvrsnFact", "ConvFact", "ConversionFactor",
               "ConversionFact", "ConvrsoRto", "ConversionRatio",
               "PricFctr")
_WANT_COLS = _WANT_COLS + _RATIO_COLS

# [1.0.0.23] the BDI equities shape's own description column — the
# class-parsable asset description (_underlying_of's source)
_WANT_COLS = _WANT_COLS + ("AsstDesc",)

# [v2.2.1.16] the trades.db market columns the daily read may carry —
# every entry PROBED (a vintage DB lacking FinInstrmQty/TradQty/
# NtlFinVol keeps answering the columns it does own; the rankings'
# traded-quantity column degrades to the honest '—').
_TRADE_COLS = ("LastPric", "OscnPctg", "NtlFinVol", "TradQty",
               "FinInstrmQty")

# the stock-future ticker shape: ROOT + type-letter + MONTH-CODE + YY
# (ABEVOQ26 · ABEVOU26 · ABEVOV26 — the user's real examples). The
# month-code fence keeps a PETRAB1-style foreign root OUT (B is not a
# month code and the year is 2 digits — deepseek #7's exact probe).
# [v2.2.1.2] Z JOINS THE SET — the user's own B3 table ("Janeiro F …
# Dezembro Z"): the v2.2.1.1 set omitted December, so a legitimate
# ABEVOZ26 failed the fence (openai's find).
_FUT_SHAPE = re.compile(r"^[A-Z]{3,6}[A-Z][FGHJKMNQUVXZ]\d{2}$")
# [v2.2.1.2] THE EXACT-ROOT REMAINDER — ONE class letter + month + YY
# after the KNOWN root (deepseek #2/openai: `startswith` alone let a
# PETROQ26 ride issuer PETR — a prefix is discovery, never ownership;
# the remainder test accepts PETR+O+Q+26 (Petrobras' own ON future)
# and rejects a two-letter drift — PETRRQ26 is not PETR's).
_FUT_REST = re.compile(r"^[A-Z][FGHJKMNQUVXZ]\d{2}$")

# [v2.2.2.0] U6 — THE MONTH THE TICKER IS FOR (the user's ask on the
# stock-future page: "instead of ultimo, say the month the ticker is
# for based on the info i already provided with leters and months" +
# "on Instrumentos table, add after vencimento a column with month as
# well"): the B3 month-code letters (F..Z, the user's own table) → the
# PT-BR month; the label rides the chart legend AND the Instrumentos
# Mês column ("ago/26").
_FUT_MONTHS = {"F": "jan", "G": "fev", "H": "mar", "J": "abr",
               "K": "mai", "M": "jun", "N": "jul", "Q": "ago",
               "U": "set", "V": "out", "X": "nov", "Z": "dez"}


def _fut_month_label(ticker: str) -> str:
    """The stock-future ticker's own MONTH ("ago/26") — the month-code
    letter + the two-digit year ("based on the info i already provided
    with letters and months"); '' when the ticker doesn't carry the
    future shape (block lots · rights — those keep their own labels)."""
    t = (ticker or "").strip().upper()
    if not _FUT_SHAPE.match(t):
        return ""
    m = _FUT_MONTHS.get(t[-3])
    return f"{m}/{t[-2:]}" if m else ""


def _root_of(ticker: str) -> str:
    """PETR4 → PETR (the issuer's root — the options/forwards
    convention: strip the trailing digit-suffix; units keep their 11
    (PETR11 → PETR), BDRs keep their 3x (AAPL34 → AAPL)."""
    t = (ticker or "").strip().upper()
    i = len(t)
    while i > 0 and t[i - 1].isdigit():
        i -= 1
    return t[:i] if i else t


def _norm_root(ticker: str) -> str:
    """[v2.2.1.1] the ISSUER root of an instrument ticker — strips
    the trailing digits AND the market suffix letters the non-common
    families carry (the odd-lot F: BBDC1F → BBDC · the block-lot
    M/Q: AGXY3M → AGXY · GFSA15F → GFSA). The plain digit strip alone
    left BBDC1F's root as BBDC1F (a trailing letter stops the strip —
    the whole Extra family mis-bucketed before).
    [v2.2.1.2] D (direito — a rights ticker's own suffix) and E join
    the strip set (deepseek #1: PETR4D's root stayed PETR4D, so the
    fence threw the very row the Rights subtab exists to serve).
    [v2.2.1.2] the stock-future SHAPE takes its own root (ABEVOQ26 →
    ABEV — the class letter sits before the month code; a plain strip
    would keep ABEVO)."""
    t = (ticker or "").strip().upper()
    if _FUT_SHAPE.match(t):
        return t[:-4]
    # [v2.2.1.13] deepseek 5 — THE TERMO SHAPE (PETR4T → PETR): a
    # termo symbol's root read used to keep the terminal T (T ∉ the
    # FMQDE strip set), so any future caller running _row_in_root over
    # a termo row would drop it — two half-rules for ONE symbol family
    # (_is_termo_symbol was the other half). The shape validator owns
    # the whole family now: a valid termo symbol's root is its class
    # digits stripped (PETR4T → PETR, TIET11T → TIET).
    if _is_termo_symbol(t):
        return _norm_root(t[:-1])
    t = t.rstrip("0123456789")
    # one market-suffix letter (F/M/Q/D/E) sitting right after a digit
    while len(t) > 1 and t[-1] in "FMQDE" and len(t) > 1 and t[-2].isdigit():
        t = t[:-1].rstrip("0123456789")
    return t


def _is_termo_symbol(sym: str) -> bool:
    """[v2.2.1.11] openai 5 — THE ONE TERM-SHAPE VALIDATOR every
    termo surface rides (the company read · the company probe · the
    market table · the market badge · the market chart). A termo
    symbol is ISSUER ROOT + share-class DIGITS + the terminal T
    (PETR4T · AXIA3T · TIET11T); a bare ``endswith("T")`` let a
    malformed drift (PETRAT — letters straight to the T) ride the
    market-wide table and badge while the company read's own
    root-relative fence rejected it — one shape rule everywhere
    now."""
    s = str(sym or "").strip().upper()
    if not s.endswith("T") or len(s) < 3:
        return False
    cls = s[:-1]
    i = len(cls)
    while i > 0 and cls[i - 1].isdigit():
        i -= 1
    # [v2.2.1.12] deepseek 7 — the ROOT-LENGTH guard: B3 issuer roots
    # carry at least three letters, so a malformed 1-2-letter drift
    # ("A3T" · "AB3T") the docstring exists to reject never rides (the
    # guard stays conservative — the mains map's own len>=3 cut).
    return 3 <= i < len(cls) and cls[:i].isalpha()


def _termo_rank(oi: float, qty: float, val: float | None) -> tuple:
    """[v2.2.1.12] openai 6 — THE ONE (OI, qtd, valor) RANKING TUPLE
    every termo session-dedup rides (the company read · the market
    table · the market chart — the old three independent reducers
    could drift around null-value handling; one rule everywhere now).
    A None value ranks below any real one (a missing FwdPric never
    beats a present one on the same OI/qty tie)."""
    return (float(oi or 0.0), float(qty or 0.0),
            float(val) if val is not None else float("-inf"))


def _keep_ranked(best: dict, key, rank, payload) -> None:
    """[v2.2.1.12] openai 6 — the keep-the-largest-rank reducer every
    (session × symbol) termo dedup rides: the payload whose rank tuple
    is the largest wins (a FULL tie is two identical rows — the first
    one kept, deterministically)."""
    cur = best.get(key)
    if cur is None or rank > cur[0]:
        best[key] = (rank, payload)


def _row_in_root(r: dict[str, Any], root: str) -> bool:
    """[v2.2.1.1] the issuer-ownership fence (deepseek #7 / openai
    Finding A — "does PETR accidentally own PETRAB1-style foreign
    roots?"): the row belongs to the issuer when the issuer's root
    really owns the ticker, the underlying, the Asst, or (the futures'
    own shape) the ROOT+month-code ticker. A 4-letter prefix alone is
    discovery, never ownership.
    [v2.2.1.2] THE EXACT-ROOT REMAINDER — the old branch kept the raw
    `tk.startswith(root)`, so a PETROQ26 (a foreign 5-letter root's
    own future) rode issuer PETR: the remainder after the KNOWN root
    must be EXACTLY one class letter + month code + YY (PETR + OQ26 ✓
    — Petrobras' own ON future; PETR + ROQ26 ✗ — a two-letter drift)."""
    if not root:
        return False
    for col in ("TckrSymb", "UndrlygTckrSymb1", "Asst"):
        v = str(r.get(col) or "").strip().upper()
        if v and _norm_root(v) == root:
            return True
    tk = str(r.get("TckrSymb") or "").strip().upper()
    if tk and _FUT_SHAPE.match(tk) and _FUT_REST.match(tk[len(root):]) \
            and tk[:len(root)] == root:
        return True
    return False


def _like(v: str | None) -> str:
    return "%" + " ".join(str(v or "").strip().upper().split()) + "%"


def _iso2br(v: Any) -> str:
    """ISO 'YYYY-MM-DD' → dd/mm/yyyy (pass-through otherwise).
    [v2.2.1.2] a TIMESTAMP first loses its time half (deepseek #7 —
    '2026-12-10T00:00:00' shipped raw because the length test
    guarded the whole string; the date slice owns the parse)."""
    s = str(v or "").strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            return _dt.date(int(s[:4]), int(s[5:7]), int(s[8:10])) \
                .strftime("%d/%m/%Y")
        except ValueError:
            return str(v or "").strip()
    return str(v or "").strip()


def _ah_read_columns(conn) -> list[str] | None:
    """[1.0.0.19] THE AFTER-HOURS SCHEMA SNIFF — after_hours.db has
    worn TWO shapes: the legacy 15-column route
    (TradeInformationConsolidatedAfterHours — LastPric · OscnPctg ·
    MinPric · MaxPric · TradQty) and, since the 1.0.0.9 BDI rescue,
    the 8-column ConsolidatedTradesRVAfter (TradAvrgPric ·
    FinInstrmQty · NtlFinVol — no last/min/max/osc columns at all).
    The readers SELECTed the legacy column names unconditionally, so
    every BDI-rescued db answered the honest-EMPTY over data that WAS
    there (a row for the ticker, unread). The sniff names the shape
    and the caller maps the row accordingly — the legacy db keeps its
    full read; the BDI db reads what it carries (the average price
    and the volume; last/min/max/osc answer None and render "—").

    [1.0.0.20] THE MIXED TABLE (three reviews on 1.0.0.19 — claude 2
    · deepseek 2 · openai): ``ensure_schema`` grows a legacy table
    with the BDI rescue's columns (``ALTER TABLE ADD COLUMN``), so a
    db that lived BOTH eras carries BOTH families in ONE table — the
    legacy branch won the sniff (LastPric is present) and the BDI
    days' quantity read NULL over a FinInstrmQty that WAS there
    (their TradQty is the never-written grown-in column). The legacy
    SELECT now reads ``COALESCE(TradQty, FinInstrmQty)`` when the
    table carries both families — the legacy rows keep their own
    TradQty, the BDI rows answer theirs — and every column the table
    never grew selects NULL in its own slot (the honest "—", never a
    "no such column" on a minimal legacy shape)."""
    try:
        cols = [str(r[1]) for r in conn.execute(
            "PRAGMA table_info(after_hours)").fetchall()]
    except Exception:
        return None
    if "LastPric" in cols:
        # the legacy shape — the full OHLC read. The QTY column
        # COALESCEs when the BDI family grew in (the mixed table);
        # a column the table never carried reads NULL (position kept).
        qty = ("COALESCE(TradQty, FinInstrmQty)"
               if ("TradQty" in cols and "FinInstrmQty" in cols)
               else ("TradQty" if "TradQty" in cols else "FinInstrmQty"))
        return [c if (c in cols or c.startswith("COALESCE")) else "NULL"
                for c in ("TckrSymb", "RptDt", "LastPric", "OscnPctg",
                          "MinPric", "MaxPric", "TradAvrgPric", qty,
                          "NtlFinVol")]
    if "TradAvrgPric" in cols:
        # the BDI rescue shape — the average price + qty + volume
        return ["TckrSymb", "RptDt", "TradAvrgPric", "FinInstrmQty",
                "NtlFinVol"]
    return None


def _ah_row(cols: list[str], r: Any) -> dict[str, Any]:
    """[1.0.0.19] THE SHAPE-MAPPED AFTER-HOURS ROW — one row dict for
    both schemas (the BDI half answers None for the columns its table
    never carried; every downstream render already treats None as
    the honest "—")."""
    if "LastPric" in cols:
        return {
            "tk": str(r[0] or "").strip().upper(),
            "d": str(r[1] or "")[:10],
            "last": _br_float(r[2]),
            "osc": _br_float(r[3]),
            "min": _br_float(r[4]),
            "max": _br_float(r[5]),
            "avg": _br_float(r[6]),
            "qty": _br_float(r[7]),
            "vol": _br_float(r[8]),
        }
    return {
        "tk": str(r[0] or "").strip().upper(),
        "d": str(r[1] or "")[:10],
        "last": None, "osc": None, "min": None, "max": None,
        "avg": _br_float(r[2]),
        "qty": _br_float(r[3]),
        "vol": _br_float(r[4]),
    }


def _br_float(v: Any, thousands: bool = False) -> float | None:
    """[v2.2.1.1] the shared BR-number parser — numeric-first (a
    sqlite float, an API number, a dot-decimal "26.00"), the
    comma-PT-BR string second ("1.234,56"). The old _money_br stripped
    the dots BEFORE parsing, so a plain "26.00" read 2600 — a 100×
    exercise price (deepseek #2).
    [v2.2.1.2] THE THOUSANDS RULE (deepseek #4/openai) — a single dot
    with EXACTLY three digits after it and a non-empty integer part
    ("1.234") reads as PT-BR thousands (1234), not 1.234: B3 prices
    carry two decimals, so a 3-decimal dot on a CURRENCY field is a
    thousands separator in disguise. Applied only when thousands=True
    (_money_br — the currency fields); volumes/percentages keep the
    plain numeric-first read (they can honestly carry 3 decimals)."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    # the CURRENCY thousands rule runs BEFORE the plain float parse
    # (float("1.234") succeeds — the rule would never see it after)
    if thousands:
        parts = s.split(".")
        if (len(parts) == 2 and parts[0].isdigit() and int(parts[0]) > 0
                and len(parts[1]) == 3 and parts[1].isdigit()
                and "," not in s):
            return float(parts[0] + parts[1])   # "1.234" → 1234
    try:
        return float(s)
    except ValueError:
        pass
    try:
        return float(s.replace(".", "").replace(",", "."))
    except ValueError:
        return None


# [1.0.0.63] THE SHARED MARKET-READ ERROR PATH — the .62 trades read
# taught the lesson (a swallowed engine crash wears the no-data
# costume), and .62's own reviews generalized it (deepseek P3-5,
# openai's stderr section): every market read that fails a chunk
# answers its partial result but MUST say so, with context, bounded
# to once per (reader, error class) — a persistent shared-db fault
# fires per REQUEST, and the unbounded version of this print is its
# own log-spam defect. stderr (not logging) is deliberate: the
# syslog StdoutTee captures it into the in-app drawer with the
# source badge, and the server log keeps every byte.
_MARKET_READ_ERR_SEEN: set[tuple[str, str]] = set()


def _market_read_error(where: str, e: BaseException, ctx: str = "") -> None:
    import sys as _sys
    key = (where, type(e).__name__)
    if key in _MARKET_READ_ERR_SEEN:
        return
    _MARKET_READ_ERR_SEEN.add(key)
    tail = f" ({ctx})" if ctx else ""
    print(f"[webui] {where} failed{tail}: {e!r}", file=_sys.stderr)


# [1.0.0.64] THE RANKING DIGIT CAP — B3's ranking columns (NtlFinVol
# · LastPric · TradQty · OpnIntrst) never approach 15 digits, and a
# 15-digit integer stays exact in a double (2^53 ≈ 9.0e15): anything
# longer answers NULL BEFORE the CAST (z.ai's P3 on the 63 reviews —
# SQLite's CAST read "9"×309 as +inf while PostgreSQL RAISED "out of
# range for type double precision", and one such cell killed the whole
# chunk-read on the shared-db — the exact blast radius this family of
# guards exists to close, one level deeper).
_NUM_ORD_MAX_DIGITS = 15


def _num_ord(col: str, alias: str = "t") -> str:
    """[1.0.0.62 → 1.0.0.63 → 1.0.0.64] THE COMMA-SAFE SQL ORDER KEY —
    the shared ORDER BY expression the trades/derivatives ranking
    tie-breaks ride (the user's shared-db log: ``invalid input syntax
    for type real: "11,25"`` — PostgreSQL's CAST rejects a PT-BR comma
    decimal, and the whole chunk-read died on ONE comma value, taking
    the "com negócio" counts of every Extra tab to a silent zero;
    SQLite's CAST never raises but parses only the prefix before the
    comma — "11,25" read 11.0, a mis-sorted tie-break). A value WITH a
    comma reads dot-as-thousands first ("1.234,56" → 1234.56 — the B3
    PT-BR shape); a comma-free value keeps the plain cast (integers
    and dot-decimals parse unchanged — "1.234" reads 1.234, the
    documented volumes-can-carry-3-decimals contract, pinned).

    [1.0.0.63] THE MALFORMED-SHAPE GUARD (claude P2 · deepseek P2-2 ·
    openai P2 — three reviews, one class): the .62 expression still
    let a NON-NUMERIC shape reach the CAST — ``"-"``, ``"n/d"``,
    ``"abc,1"``, ``"11,25,00"`` — where SQLite silently invents a
    number (prefix parse / 0.0: a garbage row could WIN a ranking)
    and PostgreSQL raises (one dirty cell killed the whole chunk —
    the same blast radius the comma fix closed, one level deeper).
    The guard is a portable SHAPE TEST, one expression both engines.
    A malformed shape answers NULL on BOTH engines — never a raise,
    never an invented number — and sorts last (the sites ride
    ``DESC NULLS LAST``; PostgreSQL's own DESC default is NULLS
    FIRST, SQLite's NULLS LAST — the explicit token makes the two
    engines agree, and the .60 DESC-rewrite pass's NULLS-lookahead
    leaves the explicit token untouched).
    UNSIGNED by contract: the four ranking columns are unsigned B3
    exports — a leading ``-`` fails the digit test and answers NULL.

    [1.0.0.64] THE GROUPING GRAMMAR (openai P2 · deepseek P2-2/P3-3 ·
    z.ai P3 — three reviews again, one class deeper): the .63 guard
    validated the NORMALIZED candidate, so a misplaced thousands
    separator still slipped through as a plausible number —
    ``"1.2.3,45"`` read 123.45, ``"12.34,56"`` read 1234.56, a
    padded ``" 11,25"`` read NULL, and the US shape ``"1,234.56"``
    read 1.23456 on both engines. The v3 grammar validates the
    ORIGINAL representation, TRIMMED, before any normalization:
      · COMMA VALUES — exactly ONE comma, no dot after it, ≥1 digit
        on each side, and the integer part is either dot-free digits
        or a CORRECTLY GROUPED ``d{1,3}(.d{3})+`` (the grouping rides
        an explicit LIKE enumeration — with the dot COUNT pinned to
        the pattern's own group count, every dot lands on a pattern
        dot and each ``_`` can only match a digit);
      · COMMA-FREE — pure digits, or the pinned one-dot decimal
        ("1.234" → 1.234), or a correctly grouped dot-thousands
        integer ("1.234.567" → 1234567 — deepseek's P3-2: the .63
        read NULL and a large-volume row silently lost its ranking);
      · every shape under the ≤15-digit cap (z.ai's P3 — the float8
        overflow raise, one guard earlier);
    so the malformed zoo answers NULL on BOTH engines — ``"-"``,
    ``"n/d"``, ``"abc,1"``, ``"11,25,00"``, ``"1.2.3,45"``,
    ``"12.34,56"``, ``"1.23,45"``, ``"1,234.56"``, ``"1.234,"``,
    ``",5"``, ``"9"×309`` — while ``"11,25"`` → 11.25,
    ``"1.234,56"`` → 1234.56, ``"2.981.442,75"`` → 2981442.75,
    ``" 7,68 "`` → 7.68 and ``"1.234.567"`` → 1234567."""
    c = f"TRIM({alias}.{col})"
    nd = f"REPLACE({c}, '.', '')"
    dg = f"REPLACE({nd}, ',', '')"
    ndots = f"(LENGTH({c}) - LENGTH({nd}))"
    # the content test — every char is a digit, a dot or the one
    # comma; at least one digit; and never more digits than a double
    # can carry exactly (the overflow raise, answered one guard early)
    base = (f"LENGTH({dg}) > 0"
            f" AND LENGTH({dg}) <= {_NUM_ORD_MAX_DIGITS}"
            f" AND LTRIM({dg}, '0123456789') = ''")
    # the grouping enumeration — head of 1-3 digits then k dot-groups
    # of EXACTLY 3 digits (k rides the digit cap: 3 + 4×3 = 15). The
    # dot-count conjunct pins every candidate dot onto a pattern dot,
    # so the pattern's ``_`` fills can only ever match a digit.
    def _shapes(k: int, tail: str) -> str:
        alts = " OR ".join(
            f"{c} LIKE '{'_' * f}{'.___' * k}{tail}'"
            for f in (1, 2, 3))
        return f"({ndots} = {k} AND ({alts}))"
    grp = " OR ".join(_shapes(k, ",%") for k in range(1, 5))
    grp_plain = " OR ".join(_shapes(k, "") for k in range(1, 5))
    # the comma branch: ONE comma, all dots before it, an integer part
    # on both sides (never ",5", never "1.234,"), and the integer part
    # dot-free or correctly grouped
    comma_ok = (f"LENGTH(REPLACE({c}, ',', '')) = LENGTH({c}) - 1"
                f" AND {c} NOT LIKE '%,%.%'"
                f" AND {c} NOT LIKE '%,'"
                f" AND {c} NOT LIKE ',%'"
                f" AND ({ndots} = 0 OR {grp})")
    # the comma-free branch: a dot-free integer, the pinned one-dot
    # decimal ("1.234" → 1.234), or a correctly grouped dot-thousands
    # integer (dots removed before the cast — the grouped value is an
    # INTEGER, never "1.234.567" through a dot-decimal CAST)
    plain_ok = f"({ndots} = 0 OR {ndots} = 1 OR {grp_plain})"
    plain_val = (f"CASE WHEN {ndots} >= 2 THEN REPLACE({c}, '.', '')"
                 f" ELSE {c} END")
    comma_val = f"REPLACE({nd}, ',', '.')"
    return (
        f"(CASE WHEN {c} IS NULL OR {c} = '' THEN NULL"
        f" WHEN {c} LIKE '%,%' THEN"
        f" CASE WHEN {base} AND {comma_ok} THEN"
        f" CAST({comma_val} AS DOUBLE PRECISION)"
        f" ELSE NULL END"
        f" ELSE CASE WHEN {base} AND {plain_ok} THEN"
        f" CAST({plain_val} AS DOUBLE PRECISION)"
        f" ELSE NULL END END)"
    )


# ── [1.0.0.11] THE SHARED LENDING TOTAL-ROW RESOLUTION ─────────────────────
# The combined review's P2-5/P2-6: the company pane summed EVERY Total
# row (duplicates double-counted), the market-wide pane kept whichever
# Total row the query happened to process LAST (last-wins) — the two
# surfaces could disagree on the same ticker. ONE pure helper, both
# consumers: the session's Total rows resolve to a SINGLE
# deterministic row.

def _resolve_lending_total(session_rows: list[dict]) -> tuple[dict | None, str]:
    """[1.0.0.11] Resolve ONE deterministic Total row for a session.

    Input: the session's rows (dicts carrying 'market', 'qty', 'val').
    Output: (resolved_total_row_or_None, quality_note).

      - no Total row → (None, "") — the component sum is the caller's
        own fallback;
      - identical duplicate Total rows (same qty + val) → they
        collapse into one, no note;
      - conflicting duplicate Total rows → the row with the greatest
        (qty, val) wins deterministically, with a data-quality note
        disclosing the conflict (never a silent double-sum).
    """
    totals = [r for r in session_rows
              if _norm_market(r.get("market")) == "total"]
    if not totals:
        return None, ""
    if len(totals) == 1:
        return totals[0], ""
    # [1.0.0.12] deepseek #5 — the distinct check normalizes to FLOAT
    # first: one Total row read as a float and its twin as a numeric
    # STRING (SQLite affinity) were "conflicting" — a spurious note
    # over two identical rows (the winner was always deterministic,
    # only the disclosure lied).
    def _f(v: Any) -> float:
        try:
            return float(v or 0.0)
        except (TypeError, ValueError):
            return 0.0
    distinct = {(_f(r.get("qty")), _f(r.get("val"))) for r in totals}
    if len(distinct) == 1:
        return totals[0], ""
    winner = max(totals, key=lambda r: (_f(r.get("qty")), _f(r.get("val"))))
    note = (f"{len(totals)} linhas TOTAL conflitantes na mesma sessão "
            "— a maior (qtd, saldo) vence (duplicata da fonte BDI)")
    return winner, note


# [1.0.0.12] THE COMPONENT SET — the BDI's own three-market
# vocabulary the lending chapter publishes per session (verified
# live 2026-12-18 across all 1.021 tickers with a Total row: every
# one carries exactly these three + the Total).
_LENDING_COMPONENT_MARKETS = (
    "neg. eletrônica d+0", "neg. eletrônica d+1", "registro")


def _norm_market(m: Any) -> str:
    """[1.0.0.13] The market-name normalizer the lending comparisons
    ride — NFC (a decomposed accent must not fragment the vocabulary)
    + whitespace collapse (an inner double space must not either) +
    casefold, in one place (claude's 1.0.0.12 P3: the literal
    ``.strip().lower()`` comparison degraded a "Neg. Eletrônica D + 0"
    to the total-ratio path — benign numbers, misleading note).
    [1.0.0.14] THE SPACED-PLUS CLOSURE (z.ai's 1.0.0.13 P3-2 — the
    review's own example "Neg. Eletrônica D + 0" normalized to
    "neg. eletrônica d + 0", which still missed the "d+0" vocabulary):
    whitespace collapse alone never removes the spaces AROUND the plus,
    so the D + 0 / D + 1 spellings still fragmented. The normalizer
    now squeezes every `+`'s flanking whitespace too — "d + 0" and
    "d+0" are the same market."""
    import re
    import unicodedata
    s = unicodedata.normalize(
        "NFC", " ".join(str(m or "").strip().split())).lower()
    return re.sub(r"\s*\+\s*", "+", s)


def _lending_pm_complete(components: list[dict]) -> bool:
    """[1.0.0.12 → 1.0.0.13] THE COMPLETENESS GUARD — True when the
    session's component set is the BDI's full three-market family
    (D+0 · D+1 · Registro) AND every component that carries a quantity
    also carries its own preço médio (claude's 1.0.0.12 P2-4:
    "complete" meant PRESENT, not PRICED — a three-market set with one
    AvgPric empty answered a two-market weighted average wearing the
    "components" label). An unpriced component makes the set
    incomplete → the callers fall to the resolved TOTAL row's own
    saldo ÷ qtd (verified live: the Total IS the sum of the three
    components for qtd AND saldo, so the ratio is the TRUE weighted
    price even then)."""
    present = {_norm_market(r.get("market")) for r in components}
    if not all(m in present for m in _LENDING_COMPONENT_MARKETS):
        return False
    # every priced-eligible component (a qty > 0) must own an avg —
    # a missing AvgPric on any of the three is NOT a complete set.
    for r in components:
        if (r.get("qty") or 0.0) > 0 and r.get("avg") is None:
            return False
    return True


def _lending_pm(components: list[dict],
                total_row: dict | None = None) -> tuple[float | None, str]:
    """[1.0.0.11 → 1.0.0.12] THE PREÇO MÉDIO — the user's own rule
    ("calculate the preço médio from Neg. Eletrônica D+0 - Neg.
    Eletrônica D+1 - Registro from preço médio e qnt (ações) as total
    has -"): the components' quantity-weighted average of their own
    preço médios — Σ(preço médio × qtd) ÷ Σ(qtd). The Total row's own
    AvgPric ships empty (the BDI publishes no price for it); the price
    is always computed.

    [1.0.0.12] THE COMPLETENESS CONTRACT (openai's P2): a COMPLETE
    component set keeps the user's weighted rule (verified live: the
    weighted PM equals the Total's own saldo ÷ qtd within 0.1% on
    every one of the 1.021 tickers — the two roads agree); an
    INCOMPLETE set with a resolved Total row reads the TOTAL's own
    ratio instead — the honest total, never a plausible-but-partial
    weighted average (the second return says which rule answered,
    for the tooltips' own disclosure); an incomplete set with no
    Total keeps the partial weighted average with its sources
    disclosure (the honest degrade — real data, named).

    Returns (pm_or_None, rule) where rule ∈ {"components",
    "total-ratio", "partial"}."""
    complete = _lending_pm_complete(components)
    if complete:
        w = wr = 0.0
        for r in components:
            q = r.get("qty")
            a = r.get("avg")
            if q and a is not None:
                w += q
                wr += q * a
        if w:
            return wr / w, "components"
    elif total_row is not None:
        tq = total_row.get("qty")
        tv = total_row.get("val")
        try:
            if tq and tv is not None and float(tq) > 0:
                return float(tv) / float(tq), "total-ratio"
        except (TypeError, ValueError):
            pass
    # the honest degrade: the partial weighted average (disclosed by
    # the callers through _lending_pm_sources).
    w = wr = 0.0
    for r in components:
        q = r.get("qty")
        a = r.get("avg")
        if q and a is not None:
            w += q
            wr += q * a
    if w:
        return wr / w, "partial"
    val = sum((r.get("val") or 0.0) for r in components)
    qty = sum((r.get("qty") or 0.0) for r in components)
    return ((val / qty) if qty else None), "partial"


def _lending_pm_sources(components: list[dict]) -> str:
    """[1.0.0.11] The PM's own disclosure — WHICH component rows fed
    the weighted average ("Neg. Eletrônica D+0 · D+1 · Registro"), the
    honest partial-set guard (the combined review's P2-7: a partial
    component set must not silently produce a plausible PM — the
    tooltip names exactly what rode)."""
    names = [str(r.get("market") or "").strip() for r in components]
    return " · ".join(n for n in names if n) or "—"


def _lending_taxa_med(lb_session: list[dict]) -> float | None:
    """[1.0.0.11] THE TAXA DOADOR (MÉD.) — the user's simplification
    ("taxa to simplify lets use taxa doador (méd.) on the chart"): the
    session's DnrAvrgRate SIMPLE mean (never the contract-weighted
    average the old code computed — the disclosure reads "méd." in
    the BDI's own vocabulary). Rows without a doador rate never ride
    the denominator."""
    vals = [r.get("dnr_rate") for r in lb_session
            if r.get("dnr_rate") is not None]
    return (sum(vals) / len(vals)) if vals else None


def _money_br(v: Any) -> str:
    """B3 sends exercise prices as comma-decimal strings ('26,00') —
    and the file/sqlite read can also be a plain float (26.0) or a
    dot-decimal ('26.00'): numeric-first (the _br_float rule) with
    the [v2.2.1.2] CURRENCY thousands rule ('1.234' → 1234 — B3
    prices carry two decimals, so a 3-decimal dot is thousands)."""
    n = _br_float(v, thousands=True)
    if n is None:
        return "—" if v is None or str(v).strip() == "" else str(v)
    return "R$ " + _fmt_num(n, decimals=2)


def _pill(text: str, color: str | None, tooltip: str = "") -> dict[str, Any]:
    """A vocabulary pill cell — {text, pill} (the ins-pill contract:
    the hue's border + text, the same hue at ~8% alpha background)."""
    out: dict[str, Any] = {"text": text}
    if color:
        out["pill"] = color
    if tooltip:
        out["tooltip"] = tooltip
    return out


def _trades_latest(tickers: list[str]) -> dict[str, dict[str, Any]]:
    """[v2.2.1.1] the DAILY market read — trades.db
    (TradeInformationConsolidated) joined per TckrSymb, keeping each
    ticker's LATEST RptDt row: LastPric (último) · OscnPctg (oscilação)
    · NtlFinVol (volume R$) · TradQty. The user's own tip: "some of
    the trading data might be on trades.db for future as it has
    columns TckrSymb and ISIN to link and MinPric MaxPric
    TradAvrgPric LastPric OscnPctg RefPric TradQty FinInstrmQty
    NtlFinVol". A missing/locked DB answers {} (every column reads
    the honest '—', never a crash).

    [v2.2.1.2] THREE REVIEW FENCES (deepseek #6 · openai #4):
      · THE LATEST ROW MOVES INTO SQL — a MAX(RptDt) join per chunk
        replaces the fetch-every-history-row-then-pick read (the cost
        grew with the stored sessions, not the 500 shown).
      · THE BLOCK-LOT FALLBACK — AGXY3M (a block lot) is its OWN
        TckrSymb and often never trades in the consolidated tape;
        when the exact ticker has no row, the BASE ticker's quote
        answers marked "_via" (the UI tooltips it as the
        ativo-objeto's price — never the lot's own negocio).
      · THE SESSION DATE RIDES THE ENTRY ("_d") — a stale trades.db
        must not read as today's session (the tooltip names the
        pregão).

    [v2.2.1.16] THE PROBED MARKET COLUMNS — the SELECT asks only for
    the _TRADE_COLS the table really owns (a vintage DB without
    FinInstrmQty/TradQty/NtlFinVol answers the columns it has; the
    absent ones read the honest '—', never a failing SQL sinking the
    whole read). FinInstrmQty rides as "fin_qty" — a TRADED quantity
    the volume/OI rankings label as such (never presented as OI)."""
    out: dict[str, dict[str, Any]] = {}
    tks = sorted({str(t).strip().upper() for t in tickers if t})
    if not tks:
        return out
    try:
        from data_sources.b3.api.catalog import connect as _tr_connect
        conn = _tr_connect("trades", read_only=True)
    except Exception:
        return out
    # [v2.2.1.16] THE PROBED COLUMN SET — this vintage's trades.db can
    # LACK FinInstrmQty/TradQty/NtlFinVol (the volume/OI rankings round's
    # own probe): the SELECT asks ONLY for the market columns the table
    # really owns (the same PRAGMA rule _rows_for_root rides), an absent
    # column reading the honest None ('—' downstream) — never a failing
    # SQL that would sink the WHOLE daily read with it. FinInstrmQty
    # rides the entry as "fin_qty" (a TRADED quantity — never presented
    # as open interest).
    try:
        _avail = {r[1] for r in conn.execute(
            "PRAGMA table_info(trades)").fetchall()}
    except Exception:
        _avail = set()
    reads = [c for c in _TRADE_COLS if c in _avail]
    if not reads or "TckrSymb" not in _avail or "RptDt" not in _avail:
        try:
            conn.close()
        except Exception:
            pass
        return out

    def _read_chunk(chunk: list[str], via: bool) -> None:
        ph = ",".join("?" * len(chunk))
        # [v2.2.1.4] THE DETERMINISTIC TIE-BREAK (openai #9C · deepseek
        # Part B 9): two same-ticker/same-date rows answered arbitrarily
        # (the MAX(RptDt) join kept both; the first-wins guard then
        # picked whichever SQLite returned first). The biggest financial
        # volume wins now — a documented business tie-break, one row per
        # (ticker, date), reproducible.
        sel = "SELECT t.TckrSymb, t.RptDt" + \
            "".join(f", t.{c}" for c in reads) + " FROM trades t"
        # [v2.2.1.16] the tie-break clauses ride ONLY the columns the
        # table owns (an absent column never joins the ORDER BY either).
        order = " ORDER BY t.TckrSymb,"
        if "NtlFinVol" in reads:
            # [1.0.0.62→1.0.0.63] the comma-safe key (the shared-db
            # real-cast crash — see _num_ord); DESC NULLS LAST spelled
            # out so both engines drop the malformed/NULL shapes at
            # the same end (deepseek P2-1)
            order += "  " + _num_ord("NtlFinVol", "t") + " DESC NULLS LAST,"
        # [v2.2.1.5] openai 5.4 — the STABLE SECONDARY ordering: two
        # rows sharing (ticker, date, NtlFinVol) still answered
        # arbitrarily (the source table has no primary key); the
        # biggest price, then the biggest quantity, then the symbol
        # itself make the pick reproducible.
        if "LastPric" in reads:
            order += "  " + _num_ord("LastPric", "t") + " DESC NULLS LAST,"
        if "TradQty" in reads:
            order += "  " + _num_ord("TradQty", "t") + " DESC NULLS LAST,"
        order += "  t.TckrSymb ASC"
        rows = conn.execute(
            sel
            + " JOIN (SELECT TckrSymb, MAX(RptDt) mx FROM trades"
            f"  WHERE TckrSymb IN ({ph}) GROUP BY TckrSymb) m"
            " ON t.TckrSymb = m.TckrSymb AND t.RptDt = m.mx"
            f" WHERE t.TckrSymb IN ({ph})"
            + order,
            chunk + chunk).fetchall()
        for r in rows:
            tk = str(r[0] or "").strip().upper()
            if not tk or tk in out:
                continue
            d = str(r[1] or "")
            vals = dict(zip(reads, r[2:]))
            ent: dict[str, Any] = {
                "_d": d,
                "last": _br_float(vals.get("LastPric")),
                "osc": _br_float(vals.get("OscnPctg")),
                "vol": _br_float(vals.get("NtlFinVol")),
                "qty": _br_float(vals.get("TradQty")),
                "via": via,
            }
            # [v2.2.1.16] FinInstrmQty (a TRADED financial quantity —
            # the rankings' own probe) rides ONLY when the column
            # exists; an absent column keeps the entry without the key
            # (both read the honest '—').
            if "FinInstrmQty" in vals:
                ent["fin_qty"] = _br_float(vals.get("FinInstrmQty"))
            out[tk] = ent

    try:
        for i in range(0, len(tks), 200):
            _read_chunk(tks[i:i + 200], False)
        # the block-lot fallback — the exact symbol missed: the BASE
        # ticker (suffix F/M/Q stripped) answers with "via" marked.
        # [v2.2.1.4] D/E JOIN THE STRIP (deepseek P2 #3, carried from
        # the v2.2.1.2 review): a rights lot PETR4D/PETR1D missed the
        # exact TckrSymb, the fallback re-looked PETR4D (nothing), and
        # Último/Osc./Vol. read "—" — _norm_root accepts D/E ("FMQDE"),
        # so the strip mirrors it.
        # [v2.2.1.5] openai 5.5 + deepseek #2 — the strip removes EXACTLY
        # ONE trailing suffix now: rstrip("FMQDE") could eat MULTIPLE
        # trailing chars (a hypothetical PETR4FM would read PETR4's
        # quote "via"), and a stray suffix-stack never should. A base
        # that ends in a digit is the honest share-class shape.
        # [v2.2.1.6] openai 6.4 — the CONTRACT is "exactly one":
        # PETR4D→PETR4 AND PETR4DD→PETR4D (never a stack — one char
        # per call). The old `t[-2].isdigit()` guard kept PETR4DD
        # whole; the digit gate rides the CALLER now (a base that
        # doesn't end in a digit is not a quote base — PETR4DD strips
        # to PETR4D which then answers as a rights lot of its own).
        def _strip_one_suffix(t: str) -> str:
            if len(t) >= 2 and t[-1] in "FMQDE":
                return t[:-1]
            return t
        misses = [t for t in tks if t not in out]
        bases = []
        for t in misses:
            b = _strip_one_suffix(t)
            if b != t and b and b[-1].isdigit() and b not in out:
                bases.append(b)
        bases = sorted(set(bases) - {t for t in tks})
        for i in range(0, len(bases), 200):
            _read_chunk(bases[i:i + 200], True)
        # map the via answers back onto the missing suffixed tickers
        if bases:
            for t in misses:
                b = _strip_one_suffix(t)
                hit = out.get(b)
                if hit and hit.get("via") and not hit.get("_mapped"):
                    out[t] = {**hit}
                    out[t]["via"] = True
                    out[t]["_mapped"] = True
    except Exception as e:
        # [1.0.0.62] THE SILENT-ZERO COSTUME IS GONE — the .61-era
        # swallow read as "0 com negócio" on every Extra tab while the
        # shared-db log carried the real crash (the comma-real CAST):
        # a DEFECT must never wear the no-data costume. The partial
        # read still answers (the never-raise contract stands), but
        # the engine error rides stderr for the server log — the
        # _vlmo_empty_msg philosophy, the trades twin.
        # [1.0.0.63] deepseek P3-5/openai — CONTEXT and the once-per-
        # error-class rate-limit (a persistent shared-db fault repeats
        # per request; the log-spam shape is its own defect). The
        # stderr print feeds the syslog drawer (StdoutTee) exactly
        # as before — no new logging surface, just a bounded one.
        _market_read_error("_trades_latest", e, f"{len(tks)} tickers")
        return out
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return out


# ── [v2.2.1.16] THE MARKET READS BEYOND THE CATALOG ─────────────────────
# (the roadmap's three extra items — the roll calendar · the volume/OI
#  rankings · the basis/TERP/moneyness reads share FOUR helpers: the
#  derivatives open-interest read, the cotahist spot read (the termo
#  precedent's own pattern), the countdown and the ratio probe).

def _today() -> _dt.date:
    """[1.0.0.36] THE ONE CLOCK SEAM (the five reviews' shared P1,
    second half): the countdown read the HOST-local date — on a
    non-BRT host every prazo/roll countdown rolled three hours early,
    and the calendar-pinned fixtures had no seam to freeze (the
    shifted-clock runs' bombs). The ``portfolio_perf._brazil_today``
    pattern: the port first, the host date as the fallback; the
    tests patch THIS name."""
    try:
        from webui.ports import brazil_now
        now = brazil_now()
        if now is not None:
            return now.date()
    except Exception:
        pass
    # [1.0.0.37] THE FIXED −3 OFFSET, NEVER THE HOST DAY (minimax's
    # P2-16 on the 1.0.0.36 reviews — see proventos' own seam note):
    # the seam's degraded read still answers the Brasília day on a
    # non-BRT host, never the host-local date the seam exists to
    # retire.
    return (_dt.datetime.now(_dt.timezone.utc)
            - _dt.timedelta(hours=3)).date()


def _days_until(iso: Any) -> int | None:
    """[v2.2.1.16] THE COUNTDOWN READ — an ISO 'YYYY-MM-DD' minus HOJE
    (XprtnDt − hoje on the roll calendar, subscription_date − hoje on
    the rights' prazo). The honest None on a missing/malformed date or
    the '9999-12-31' sentinel (the caller renders '—'); a negative
    answer is an honest PAST date (the caller reads it 'encerrado' on
    the subscriptions prazo)."""
    s = str(iso or "").strip()[:10]
    if len(s) == 10 and s[4] == "-" and s[7] == "-" \
            and s not in ("9999-12-31", "1900-01-01"):
        try:
            d = _dt.date(int(s[:4]), int(s[5:7]), int(s[8:10]))
        except ValueError:
            return None
        return (d - _today()).days
    return None


def _fut_oi_for(tickers: list[str]) -> dict[str, float | None]:
    """[v2.2.1.16] THE STOCK-FUTURE OPEN INTEREST — the
    DerivativesOpenPosition read (derivatives.db, SgmtNm 'FINANCIAL'):
    the LATEST RptDt row per contract, OpnIntrst parsed off its PT-BR
    number string ('446.700' → 446700 — the _br_float numeric-first
    rule). FinInstrmQty/TradQty are TRADED quantities and NEVER present
    as OI; OpnIntrst owns the open interest. A missing/locked DB, an
    absent column or a row-less contract answers nothing for that
    ticker (the caller renders the honest '—')."""
    out: dict[str, float | None] = {}
    tks = sorted({str(t).strip().upper() for t in tickers if t})
    if not tks:
        return out
    try:
        from data_sources.b3.api.catalog import connect as _d_connect
        conn = _d_connect("derivatives", read_only=True)
    except Exception:
        return out
    try:
        avail = {r[1] for r in conn.execute(
            "PRAGMA table_info(derivatives)").fetchall()}
        if not {"TckrSymb", "RptDt", "OpnIntrst", "SgmtNm"} <= avail:
            return out
        for i in range(0, len(tks), 200):
            chunk = tks[i:i + 200]
            ph = ",".join("?" * len(chunk))
            # the LATEST normalized session per contract — the same
            # substr(RptDt,1,10) key the termo/market reads ride (the
            # derivatives source can carry full timestamps).
            rows = conn.execute(
                "SELECT d.TckrSymb, d.OpnIntrst FROM derivatives d"
                " JOIN (SELECT TckrSymb, MAX(substr(RptDt, 1, 10)) mx"
                "  FROM derivatives WHERE SgmtNm = 'FINANCIAL'"
                f"  AND TckrSymb IN ({ph}) GROUP BY TckrSymb) m"
                " ON d.TckrSymb = m.TckrSymb"
                " AND substr(d.RptDt, 1, 10) = m.mx"
                " WHERE d.SgmtNm = 'FINANCIAL'"
                f" AND d.TckrSymb IN ({ph})"
                " ORDER BY d.TckrSymb,"
                "  " + _num_ord("OpnIntrst", "d") + " DESC NULLS LAST,"
                "  d.TckrSymb ASC",
                chunk + chunk).fetchall()
            for r in rows:
                tk = str(r[0] or "").strip().upper()
                if not tk or tk in out:
                    continue
                # a present-but-empty OpnIntrst rides None (the honest
                # '—'), a parsed string rides the float.
                out[tk] = _br_float(r[1])
        return out
    except Exception as e:
        # [1.0.0.63] openai P2 — the .62 twin of the trades swallow
        # (a malformed OpnIntrst erased a futures OI chunk with NO
        # stderr signal); the same context-bearing, rate-limited
        # error path the trades read rides.
        _market_read_error("_fut_oi_for", e, f"{len(tks)} tickers")
        return out
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _spot_closes(symbols: list[str]) -> dict[str, dict[str, float]]:
    """[v2.2.1.16] THE SHARED SPOT READ — cotahist.db's à-vista closes
    (market_type 10) for the given symbols, {symbol: {iso_date: close}}
    — the termo Cotação precedent (one home now): the basis read (stock
    futures), the TERP/V_right reference (rights) and the warrants
    moneyness all ride it. A missing/locked DB answers {} (every
    derived leg reads the honest '—')."""
    syms = sorted({str(s).strip().upper() for s in symbols if s})
    out: dict[str, dict[str, float]] = {}
    if not syms:
        return out
    try:
        from data_sources.b3.cotahist.catalog import connect as _cot_connect
        cot = _cot_connect(read_only=True)
    except Exception:
        return out
    try:
        for i in range(0, len(syms), 200):
            chunk = syms[i:i + 200]
            ph = ",".join("?" * len(chunk))
            # [1.0.0.29] THE UNIVERSE GUARDS (the 1.0.0.29 interactions
            # audit's P1): this raw read was the ONE cotahist consumer
            # without the family's own DIR/REC exclusion and close>0
            # rule (query_engine's _NOT_DIRREC — "a stub-priced right row
            # owned the 52-week MIN") — during a subscription window
            # the DIR/REC stub (R$ 0,40–0,60 on PETR4) could win the
            # {date: close} map's last-write and ride every derived
            # "spot" read (after-hours fechamento · futures basis ·
            # TERP/premium · moneyness). The ORDER BY (refdate, volume)
            # also makes the same-day duplicate resolve deterministically
            # to the day's MOST-traded print — the closes_on_or_before
            # tie-break, never an arbitrary row order.
            for row in cot.execute(
                "SELECT symbol, refdate, close FROM cotahist"
                " WHERE market_type = 10"
                "   AND close IS NOT NULL AND close > 0"
                "   AND (spec_code IS NULL OR"
                "        UPPER(TRIM(spec_code)) NOT LIKE 'DIR/REC%')"
                "   AND symbol IN (" + ph + ")"
                " ORDER BY symbol, refdate, volume",
                chunk).fetchall():
                d = str(row[1] or "")[:10]
                if d and row[2] is not None:
                    out.setdefault(str(row[0] or "").upper(), {})[d] = \
                        float(row[2])
        return out
    except Exception:
        return out
    finally:
        try:
            cot.close()
        except Exception:
            pass


def _spot_close(spot: dict[str, dict[str, float]], sym: str,
                on_or_before: str = "") -> float | None:
    """[v2.2.1.16] the last à-vista close for the symbol — ON-OR-BEFORE
    the given pregão date when one is given (the termo precedent's own
    fallback), else the LATEST close the source owns. The EOD reference
    every derived read rides (basis · TERP · moneyness); None → the
    caller's honest '—'."""
    m = spot.get(str(sym or "").strip().upper()) or {}
    if not m:
        return None
    d = str(on_or_before or "")[:10]
    if d:
        if d in m:
            return m[d]
        cands = [k for k in m if k <= d]
        if cands:
            return m[max(cands)]
        # [1.0.0.29] NO CLOSE LOOKS AHEAD (the 1.0.0.29 interactions
        # audit's P3): a pregão OLDER than the earliest synced close
        # used to fall through to the LATEST close — a FUTURE EOD price
        # presented as that session's "fechamento" (the tooltip only
        # ever promised the fallback for pregões not yet in cotahist,
        # the forward direction). The honest answer is None — the
        # caller's own '—'.
        return None
    return m[max(m)]


def _spot_candidates(und: str, root: str) -> list[str]:
    """[v2.2.1.16] the à-vista close CANDIDATES for a derivative's
    underlying — the row's own underlying first (UndrlygTckrSymb1 with
    the Asst fallback), then the issuer's own share classes (root + the
    ON/PN/UNIT digits — 'the underlying root's ON/PN class close'); the
    first candidate the cotahist owns wins, ordered and deduplicated."""
    out: list[str] = []
    for s in (str(und or "").strip().upper(), (root or "") + "3",
              (root or "") + "4", (root or "") + "11"):
        if s and s not in out:
            out.append(s)
    return out


# [1.0.0.23] THE BDI CATALOG'S CLASS VOCABULARY — the AsstDesc tokens
# that name the share class an extra family's row mirrors (the legacy
# catalog carried the class on UndrlygTckrSymb1; the BDI shape carries
# the class only inside the free-text asset description):
#   'BRB BANCO   PN  REC'  → PN  → root+4 (BSLI10, a PN receipt)
#   'PETROBRAS   PN      N2' → PN  → root+4 (PETR4M, a PN block lot)
#   'AMERICANAS  BNS ORD NM' → ORD → ON → root+3 (AMER11, a BNS warrant)
#   'ASSAI       DO    7,52' → no class token → the candidates walk
# [1.0.0.24 → 1.0.0.26] THE LETTERED PREFERRED CLASSES, OFF BY ONE NO
# MORE (claude 1's + claude 2's shared P2 — the 1.0.0.24 map read
# PNA→4 · PNB→5 · PNC→6 · PND→7): B3's own suffix convention is
# 3 ON · 4 PN (the single, unlettered preferred) · 5 PNA · 6 PNB ·
# 7 PNC · 8 PND · 11 UNT — the repo itself says so in TWO other homes
# (screener.py's "4=PN, 3=ON, 6=PNB, 5=PNA" preference table and
# test_empresa_proventos' "4-8 = PN classes A-D"), and the live
# tickers settle it: ELET5 is PNA and ELET6 is PNB, BRKM5 PNA ·
# BRKM6 PNB · BRKM7 PNC. The old map read every lettered class ONE
# digit low, so a PNB receipt's parity compared against the PNA share
# (ELET6 futures resolved ELET5 — a real paper, so the premium read
# silently WRONG, never a missing-data '—'). PNA is no longer a
# synonym of PN (the [1.0.0.24] synonym fold): PN is 4, PNA is 5 —
# a desc carrying BOTH now answers the ambiguity '' (the candidate
# walk), the honest verdict for two different series.
_CLASS_DIGITS = {"ON": "3", "ORD": "3", "ONM": "3",
                 "PN": "4", "PNM": "4",
                 "PNA": "5", "PNB": "6", "PNC": "7", "PND": "8",
                 "UNT": "11", "UNIT": "11"}


def _underlying_of(row: dict[str, Any], root: str) -> str:
    """[1.0.0.23] the row's own UNDERLYING SHARE ticker — the honest
    ativo-objeto every premium/moneyness/basis read rides: (1) the
    row's own UndrlygTckrSymb1 when it carries a real ticker (the
    legacy catalog's own column); (2) the CLASS parsed from the BDI's
    AsstDesc (the PN/ON/UNT token names the class the instrument
    mirrors — root + the class digits); (3) the plain Asst when it is
    itself a share shape (the BDI rides the issuer root there — PETRP
    for PETR4's futures — which is NOT a share, so only a digit-ending
    Asst qualifies). '' when nothing resolves (the caller walks the
    class candidates as before). The old read ALWAYS walked root+3
    first, so a PN receipt's parity compared against the ON share —
    the 'missing data' the user reported on the premium tables.

    [1.0.0.24] EXPLICIT TICKER FIRST + THE AMBIGUITY TOKEN (the
    reviews' find, same class of wrong-parity bug): a desc carrying
    the share's FULL ticker ('Contrato Futuro de PETR4') is the
    strongest signal there is — it now outranks the class tokens, so
    a 'FUTURO DE VALE5 … PN' description resolves VALE5 (the ticker
    it names), never root+4; and a desc carrying CONFLICTING class
    tokens (an 'ON PN' both — the free-text descriptions are not
    curated) answers '' (the caller's candidate walk, never a coin
    flip on which token came first — the ambiguity verdict)."""
    und = str(row.get("UndrlygTckrSymb1") or "").strip().upper()
    if und and und[-1:].isdigit():
        return und
    desc = str(row.get("AsstDesc") or "").replace(",", " ")
    # [1.0.0.24] the desc's own TICKER TOKEN FIRST — the explicit
    # root+digits names the share outright (the class tokens only
    # CONSTRUCT one); the futures descriptions carry it in full
    # ('Contrato Futuro de PETR4' · 'FUTURO DE ABEV3')
    if root:
        for tok in desc.split():
            t = tok.strip().upper()
            if t.startswith(root) and t[len(root):].isdigit():
                return t
    # the CLASS TOKENS — every one found in the desc, not just the
    # first: agreeing tokens (ON + ORD — synonyms of the same class)
    # confirm the digit; CONFLICTING tokens (an ON and a PN in one
    # description, or [1.0.0.26] a PN and a lettered PN — two
    # DIFFERENT series since the off-by-one fix) are the ambiguity
    # that answers ''
    classes: set[str] = set()
    for tok in desc.split():
        t = tok.strip().upper()
        d = _CLASS_DIGITS.get(t)
        if d:
            classes.add(d)
    if len(classes) == 1 and root:
        return root + classes.pop()
    if len(classes) > 1:
        # [1.0.0.25] THE CONFLICT IS THE UNCONDITIONAL AMBIGUITY (the
        # 1.0.0.24 reviews' P3): the docstring always said conflicting
        # tokens answer '' — but the code fell through to the Asst leg
        # below, so a row carrying BOTH an 'ON PN' description and a
        # digit-ending Asst answered the Asst anyway (the ambiguity
        # verdict was conditional on the Asst's own shape). The '' is
        # absolute now: a conflicting description is a coin-flip the
        # read refuses, whatever else the row carries.
        return ""
    asst = str(row.get("Asst") or "").strip().upper()
    if asst and asst[-1:].isdigit() and asst != (root or ""):
        return asst
    return ""


def _ratio_of_row(r: dict[str, Any]) -> tuple[float | None, str]:
    """[v2.2.1.16] the row's CONFIRMED conversion ratio — the probed
    ratio column's own value, parsed and strictly positive. A catalog
    without any ratio column, or a present-but-empty/non-positive value,
    answers (None, col) — the caller renders the honest '—' with the
    'razão de conversão não confirmada' note, NEVER an assumed 1:1 (the
    receipts' premium and the warrants' multiplier ride the same
    resolution).

    [1.0.0.24] THE NULL SKIP (the reviews' find): the first candidate
    column PRESENT in the row used to end the scan even when its
    value was empty — a payload carrying a NULL first ratio column
    and a VALID second answered the honest-'—' over a confirmable
    ratio. A NULL leg is not a verdict now: the scan continues down
    the candidates, and the FIRST PRESENT column still names the
    'não confirmada' note when nothing parses anywhere."""
    first_present = ""
    for c in _RATIO_COLS:
        if c not in r:
            continue
        if not first_present:
            first_present = c
        v = _br_float(r.get(c))
        if v is not None and v > 0:
            return v, c
    return None, first_present


def _fut_contracts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """[v2.2.1.16] ONE row per CONTRACT ticker (a TckrSymb carrying two
    listings keeps the NEWEST — the same TradgStartDt/XprtnDt rank the
    classified scan's composite dedup rides), sorted by MATURITY
    (XprtnDt ascending — the roll calendar's own order; a missing or
    sentinel maturity rides LAST)."""
    best: dict[str, dict[str, Any]] = {}
    for r in rows:
        tk = str(r.get("TckrSymb") or "").strip().upper()
        if not tk:
            continue
        cur = best.get(tk)
        rank = (str(r.get("TradgStartDt") or "").strip(),
                str(r.get("XprtnDt") or "").strip())
        if cur is None or rank > (str(cur.get("TradgStartDt") or "").strip(),
                                  str(cur.get("XprtnDt") or "").strip()):
            best[tk] = r

    def _maturity_key(r: dict[str, Any]) -> tuple[str, str]:
        x = str(r.get("XprtnDt") or "").strip()[:10]
        # a missing/malformed/sentinel maturity rides LAST (never a
        # fabricated date)
        if not (len(x) == 10 and x[4] == "-" and x[7] == "-") \
                or x == "9999-12-31":
            x = "9999-12-31"
        return (x, str(r.get("TckrSymb") or ""))
    return sorted(best.values(), key=_maturity_key)


# [v2.2.1.2] THE 9999/1900 SENTINELS — B3 records 'no date' as
# 31/12/9999 (an open-ended trading window) and 'never' as 01/01/1900;
# both read as the honest '—' (the user's ABCB10 row carried
# '31/12/9999 → 31/12/9999' — meaningless as a window).
_NO_DATE = {"31/12/9999", "01/01/1900"}


def _trading_start(r: dict[str, Any]) -> str:
    """[v2.2.1.2] TradgStartDt as its own read — the user's ask: 'split
    Negociação into start and end columns instead of both in
    negociação'."""
    s = _iso2br(r.get("TradgStartDt"))
    return "—" if (not s or s in _NO_DATE) else s


def _trading_end(r: dict[str, Any]) -> str:
    """[v2.2.1.2] TradgEndDt as its own read (31/12/9999 = '—', the
    open-ended window)."""
    s = _iso2br(r.get("TradgEndDt"))
    return "—" if (not s or s in _NO_DATE) else s


class ExtraService:
    """🧩 Extra tab — the non-common B3 instruments per company."""

    # [v2.2.1.2] THE MEMO GAINS A FRESHNESS CONTRACT (openai #3 — the
    # five-minute _CAPS_MEMO TTL guaranteed nothing: the service-side
    # memo had NO TTL and NO sync invalidation, so a previously-empty
    # company stayed empty until a process restart — and a cached
    # db_ok=False outlived the DB becoming available). Every entry now
    # carries (sig, monotonic_ts, the instruments DB's own mtime_ns,
    # classified, db_ok, company): a TTL of 300s AND an mtime change
    # (a fresh b3-api-instruments sync rewrites the file) both
    # invalidate the memo — a sync completes, the next read re-answers.
    _SCAN_TTL = 300.0

    def __init__(self) -> None:
        # {root: (root_signature, mono_ts, mtime_ns, classified, db_ok,
        #         company)} — a tiny INSTANCE
        # memo (the registry's singleton shares it); the root key is the
        # v2.2.0.9 root-isolation rule (a WEBUI_DATA_ROOT switch must
        # never serve the previous root's probes). [v2.2.1.1] the memo
        # keeps the NEWEST entries (the old [:64] slice kept the OLDEST
        # — deepseek #4: once full, the entry just added sat at the
        # tail and was dropped by the very next insert, pinning the
        # first 64 tickers forever) and the classified scan is shared
        # by the capability probe AND every subtab payload (one read,
        # five answers — openai Finding B's five-scans probe).
        self._scan_memo: dict[str, tuple[str, float, int, dict[str, list], bool, str]] = {}

    @staticmethod
    def _instruments_mtime() -> int:
        """The instruments DB file's own mtime (0 when unreadable) —
        the memo's sync-triggered invalidation (a full-snapshot sync
        rewrites the file; the stamp changes with it).

        [1.0.0.23] the derivatives chapter's own catalog joins the
        stamp — a stock-futures landing rewrites instruments.db too
        (the BDI catalog file both tables share), so the memo still
        invalidates honestly."""
        import os
        try:
            from data_sources.b3.api.catalog import db_path
            return os.stat(db_path("instruments")).st_mtime_ns
        except Exception:
            return 0

    # ── the catalog read ───────────────────────────────────────────────
    def _rows_for_root(self, root: str) -> tuple[list[dict[str, Any]], bool]:
        """Every instrument row whose Ticker, UNDERLYING or ASST starts
        with the issuer's root — ONE scan, grouped by TckrSymb (the
        full-snapshot catalog's duplicate rows collapse), post-fenced
        by the issuer-ownership rule (_row_in_root). Returns (rows,
        db_ok): a missing/locked DB answers ([], False) — the honest
        'unavailable' signal the visibility rule reads (never an
        empty-that-looks-like-no-data).

        [1.0.0.23] THE BDI-SHAPE READ FIXED — the WHERE asked
        ``UndrlygTckrSymb1 LIKE ?`` unconditionally, but the BDI-born
        catalog (InstrumentsEquities — the shape every fresh install
        has carried since the legacy CSV retired) grows NO such
        column: the whole SELECT raised "no such column" under the
        blanket net and EVERY extra subtab rendered empty over a
        catalog full of rows — the receipts/rights/warrants/block
        tables, the premium/moneyness reads and the capabilities probe
        all read the same false empty. The discovery columns now ride
        ONLY when the table really owns them (the same PRAGMA probe
        the SELECT list rides)."""
        if not root:
            return [], True
        try:
            conn = _instruments_connect("instruments", read_only=True)
        except Exception:
            return [], False
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments)").fetchall()}
            cols = [c for c in _WANT_COLS if c in avail] or \
                ["TckrSymb", "SctyCtgyNm", "SgmtNm", "MktNm"]
            # [v2.2.1.1] ASST JOINS THE DISCOVERY — the futures carry
            # their underlying on Asst (UndrlygTckrSymb1 reads empty for
            # them — the user's 'Ativo-objeto —' report); the OR chain
            # stays cheap (one scan) and the boundary post-filter owns
            # the ownership test. [1.0.0.23] each OR leg rides ONLY
            # when the probed shape owns the column (a BDI-born table
            # carries no UndrlygTckrSymb1 — the leg would sink the
            # whole read; see the docstring).
            where = ["TckrSymb LIKE ?"]
            params: list[Any] = [root + "%"]
            if "UndrlygTckrSymb1" in avail:
                where.append("UndrlygTckrSymb1 LIKE ?")
                params.append(root + "%")
            if "Asst" in avail:
                where.append("Asst LIKE ?")
                params.append(root + "%")
            # [v2.2.1.2] THE COMPOSITE GROUP KEY (openai #1/#8 — GROUP BY
            # TckrSymb alone let SQLite choose ARBITRARY metadata for a
            # ticker carrying two segment/market rows; TckrSymb + SgmtNm
            # + MktNm keeps genuinely distinct listings — a ticker in
            # the cash AND the block segment is TWO honest rows — while
            # identical duplicates still collapse).
            # [v2.2.1.4] THE COMPLETE-ROW DEDUP (openai #10A — deepseek
            # Part B 10): the selected BUSINESS columns (ISIN · Asst ·
            # ExrcPric …) were NOT in the group key, so SQLite could
            # still pick arbitrary values among rows sharing
            # ticker+segment+market but differing in ISIN/strike. The
            # group key now carries EVERY selected business column —
            # a genuinely different instrument/listing row survives;
            # a true duplicate (the full-snapshot catalog's daily
            # re-insert) still collapses.
            grp = ", ".join(c for c in cols
                            if c != "_ingested_at") or "TckrSymb"
            rows = conn.execute(
                "SELECT " + ", ".join(cols) + " FROM instruments"
                " WHERE " + " OR ".join(where) +
                f" GROUP BY {grp} ORDER BY TckrSymb",
                params).fetchall()
            out = [dict(zip(cols, r)) for r in rows]
            # the issuer-ownership fence (PETRAB1 never rides PETR4)
            out = [r for r in out if _row_in_root(r, root)]
            return out, True
        except Exception:
            return [], False
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _deriv_rows_for_root(self, root: str) -> tuple[list[dict[str, Any]], bool]:
        """[1.0.0.23] THE DERIVATIVES CHAPTER'S OWN READ — the stock
        futures LIVE in instruments_derivatives (InstrumentsDerivatives
        — PETRPF27 · ABEVOG27 …, SctyCtgyNm 'STOCK FUTURE'), NOT in the
        equities catalog: the legacy InstrumentsConsolidated file
        carried them all in ONE table, but the BDI split the catalog in
        two and the equities half answers no future at all — the
        📈 Stock Future subtab went EMPTY over a derivatives chapter
        full of rows (the user's report: "either instruments are not
        complete or we are querying it wrong" — we were querying the
        wrong half). This read walks the SAME root-fenced discovery
        over the derivatives shape (TckrSymb · Asst — PETRP starts
        with PETR; the futures' own shape root+class-letter+month
        strips to the issuer root through _norm_root's _FUT_SHAPE
        branch), maps the columns the subtab's table vocabulary reads,
        and leaves the classify step to _classified (the same buckets,
        the same dedup, the same fence)."""
        if not root:
            return [], True
        want = ("TckrSymb", "Asst", "AsstDesc", "SgmtNm", "MktNm",
                "SctyCtgyNm", "XprtnDt", "XprtnCd", "TradgStartDt",
                "TradgEndDt", "ISIN", "ExrcPric", "UndrlygTckrSymb1",
                "CtrctMltplr")
        try:
            conn = _instruments_connect("instruments_derivatives",
                                         read_only=True)
        except Exception:
            return [], False
        try:
            avail = {r[1] for r in conn.execute(
                "PRAGMA table_info(instruments_derivatives)"
            ).fetchall()}
            cols = [c for c in want if c in avail]
            if "TckrSymb" not in cols:
                return [], True
            where = ["TckrSymb LIKE ?"]
            params: list[Any] = [root + "%"]
            if "Asst" in avail:
                where.append("Asst LIKE ?")
                params.append(root + "%")
            if "UndrlygTckrSymb1" in avail:
                where.append("UndrlygTckrSymb1 LIKE ?")
                params.append(root + "%")
            grp = ", ".join(c for c in cols if c != "_ingested_at") \
                or "TckrSymb"
            rows = conn.execute(
                "SELECT " + ", ".join(cols) +
                " FROM instruments_derivatives"
                " WHERE " + " OR ".join(where) +
                f" GROUP BY {grp} ORDER BY TckrSymb",
                params).fetchall()
            out = [dict(zip(cols, r)) for r in rows]
            out = [r for r in out if _row_in_root(r, root)]
            return out, True
        except Exception:
            return [], False
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _classified(self, ticker: str) -> tuple[dict[str, list], bool, str]:
        """One scan, five buckets + the shared company-name fallback —
        the memoized read both capabilities() and every subtab ride.
        Returns (buckets, db_ok, company_name).
        [v2.2.1.2] the memo hit requires the data-root signature AND
        the TTL AND an unchanged instruments mtime (openai #3 — a
        fresh sync must re-answer, not wait for a restart)."""
        root = _root_of((ticker or "").strip().upper())
        try:
            from data_sources._base.catalog import resolve_data_root
            sig = str(resolve_data_root()[0])
        except Exception:
            sig = ""
        import time as _time
        now = _time.monotonic()
        hit = self._scan_memo.get(root)
        if hit and hit[0] == sig and (now - hit[1]) < self._SCAN_TTL \
                and hit[2] == self._instruments_mtime():
            return hit[3], hit[4], hit[5]
        rows, db_ok = self._rows_for_root(root)
        # [1.0.0.23] THE DERIVATIVES CHAPTER JOINS THE SCAN — the stock
        # futures live in instruments_derivatives (see
        # _deriv_rows_for_root); the equities half of the split catalog
        # answers no future at all. The derivatives read rides its own
        # db_ok — an equities-catalog failure keeps its own honest
        # signal (both reads failing still answers db_ok=False).
        drows, d_ok = self._deriv_rows_for_root(root)
        db_ok = bool(db_ok and d_ok)
        # the company-name fallback — the futures/receipts rows can
        # carry an empty CrpnNm while the SAME scan carries the
        # company's own share rows with the name (the user's
        # 'Empresa —' report on Stock Future); any row of this
        # root-fenced scan names the issuer.
        company = ""
        for r in rows:
            nm = str(r.get("CrpnNm") or "").strip()
            if nm:
                company = nm
                break
        buckets: dict[str, list] = {b["id"]: [] for b in _EXTRA_BUCKETS}
        for r in rows:
            c = str(r.get("SctyCtgyNm") or "").strip().upper()
            s = str(r.get("SgmtNm") or "").strip().upper()
            for b in _EXTRA_BUCKETS:
                ctgy = str(b["ctgy_like"] or "").strip().upper()
                sgmt = str(b["sgmt_like"] or "").strip().upper()
                # [v2.2.1.1] the predicates read PLAIN substrings (the
                # old %%-wrapped _like made in_sgmt vacuously True when
                # a bucket had no segment rule — deepseek #6)
                in_ctgy = bool(ctgy and ctgy in c)
                in_sgmt = bool(sgmt and sgmt in s)
                if b["id"] == "block_trading":
                    if in_ctgy or in_sgmt:
                        buckets[b["id"]].append(r)
                elif in_ctgy:
                    buckets[b["id"]].append(r)
        # the derivatives chapter's rows ride the SAME classifier (the
        # STOCK FUTURE bucket — the BDI derivatives shape carries its
        # own SctyCtgyNm/SgmtNm/MktNm vocabulary); a legacy equities
        # catalog that still carries its own futures keeps them (the
        # composite dedup below collapses the cross-chapter duplicate
        # listings — same TckrSymb + segment + market).
        for r in drows:
            c = str(r.get("SctyCtgyNm") or "").strip().upper()
            ctgy = "STOCK FUTURE"
            if ctgy in c:
                buckets["stock_futures"].append(r)
        # [v2.2.1.11] THE COMPOSITE DEDUP (the user's report: "double
        # entries" — AXIA3M twice on the company's 🧊 Block Trading
        # table, the catalog carrying the same (TckrSymb, SgmtNm,
        # MktNm) listing on two TradgStartDt rows; "might be the
        # same for other extra"). ONE row per (TckrSymb, SgmtNm,
        # MktNm) composite — the SAME honest-listing rule the
        # Tickers twin's GROUP BY owns — keeping the NEWEST listing
        # (the latest TradgStartDt, XprtnDt as the tie-break): the
        # table, the KPI count and the capabilities count all read
        # the same deduplicated set now.
        def _listing_rank(r: dict[str, Any]) -> tuple[str, str]:
            return (str(r.get("TradgStartDt") or "").strip(),
                    str(r.get("XprtnDt") or "").strip())
        for b in _EXTRA_BUCKETS:
            best: dict[tuple[str, str, str], dict[str, Any]] = {}
            for r in buckets[b["id"]]:
                k = (str(r.get("TckrSymb") or "").strip().upper(),
                     str(r.get("SgmtNm") or "").strip().upper(),
                     str(r.get("MktNm") or "").strip().upper())
                cur = best.get(k)
                if cur is None or _listing_rank(r) > _listing_rank(cur):
                    best[k] = r
            buckets[b["id"]] = list(best.values())
        # the memo keeps the NEWEST entries (deepseek #4)
        self._scan_memo = dict(list(self._scan_memo.items())[-63:])
        self._scan_memo[root] = (sig, now, self._instruments_mtime(),
                                 buckets, db_ok, company)
        return buckets, db_ok, company

    def _bucket_rows(self, ticker: str, bucket_id: str) -> list[dict]:
        buckets, _, _ = self._classified(ticker)
        return list(buckets.get(bucket_id) or [])

    # ── capabilities (the tab's own visibility probe) ──────────────────
    def capabilities(self, ticker: str) -> dict[str, Any]:
        """Which buckets have data — the page route's ONE cheap read
        (the Extra TAB renders only when any bucket answers).

        [v2.2.1.1] THE FAIL-OPEN CONTRACT (deepseek #1 / openai P1):
        a missing/locked instruments DB answers ``db_ok=False`` with
        ``any=None`` — the page route keeps the tab VISIBLE (the old
        fail-closed read hid the very tab whose empty message names
        the source to sync).

        [v2.2.1.3] THE TWO NON-CATALOG PROBES — a company with no
        extra INSTRUMENTS can still own term contracts (PETR4T answers
        in derivatives.db) and/or after-hours trades: they light the
        tab too (a missing DB stays fail-open — the honest-visibility
        contract: unknown is never "no data").

        [1.0.0.8] THE LENDING PROBE JOINS THEM — lending.db's own-ticker
        rows (the BDI 'Empréstimos de ativos' chapter) light the tab
        too (the same fail-open read)."""
        tk = (ticker or "").strip().upper()
        buckets, db_ok, _company = self._classified(tk)
        if not db_ok:
            return {"any": None, "db_ok": False,
                    **{b["id"]: True for b in _EXTRA_BUCKETS},
                    # [1.0.0.8] the lending probe's own fail-open key
                    # (unknown is never "no data" — the buckets' rule)
                    "lending": True,
                    **{b["id"] + "_count": 0 for b in _EXTRA_BUCKETS}}
        caps: dict[str, Any] = {"any": False, "db_ok": True}
        for b in _EXTRA_BUCKETS:
            n = len(buckets.get(b["id"]) or [])
            # [v2.2.1.18] U3 — the block-trading count reads the SAME
            # own-class filter the subtab's table rides (a PETR4 lot
            # never lights the PETR3 page's tab; the count the
            # capability answers is the count the table renders).
            if b["id"] == "block_trading":
                n = sum(1 for r in (buckets.get("block_trading") or [])
                        if str(r.get("TckrSymb") or "").strip().upper()
                        .startswith(tk))
            caps[b["id"]] = n > 0
            caps[b["id"] + "_count"] = n
            if n:
                caps["any"] = True
        # the termo probe — the page's OWN class contract (PETR4T on
        # the PETR4 page). [v2.2.1.4] the two-shape fence (Asst root
        # OR TckrSymb LIKE) is now [v2.2.1.11] the exact-class read:
        # the user's rule — "on AXIA3 just display info for AXIA3T"
        # — the termo tab lights ONLY when the page's own class
        # owns contracts (a sibling AXIA7T is AXIA7's page's data,
        # never this page's empty-table tab).
        root = _root_of(tk)
        try:
            from data_sources.b3.api.catalog import \
                connect as _fwd_connect
            conn = _fwd_connect("derivatives", read_only=True)
            try:
                hit = conn.execute(
                    "SELECT 1 FROM derivatives"
                    " WHERE (SgmtNm = 'EQUITY FORWARD'"
                    " OR SgmtNm = 'FORWARD')"
                    " AND TckrSymb = ?"
                    " LIMIT 1", (tk + "T",)).fetchone()
                caps["termo"] = hit is not None
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        except Exception:
            caps["termo"] = True   # unknown — the fail-open read
        if caps["termo"]:
            caps["any"] = True
        # the after-hours probe — the page's OWN ticker (the user's
        # rule: "only the same ticker as the company so no place for
        # AXIA7 in link for AXIA3"): the sibling classes never light
        # this page's tab alone. A missing DB stays fail-open — the
        # honest-visibility contract: unknown is never "no data".
        caps["after_hours"] = False
        try:
            from data_sources.b3.api.catalog import \
                connect as _ah_connect
            conn = _ah_connect("after_hours", read_only=True)
            try:
                hit = conn.execute(
                    "SELECT 1 FROM after_hours"
                    " WHERE TckrSymb = ? LIMIT 1", (tk,)).fetchone()
                caps["after_hours"] = hit is not None
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        except Exception:
            caps["after_hours"] = True   # unknown — the fail-open read
        if caps["after_hours"]:
            caps["any"] = True
        # [1.0.0.8] THE LENDING PROBE — the page's OWN ticker's rows in
        # lending.db (the BDI 'Empréstimos de ativos' chapter): a company
        # with zero extra instruments but lent shares still lights the
        # tab. A missing DB stays fail-open — the honest-visibility
        # contract: unknown is never "no data".
        caps["lending"] = False
        try:
            from data_sources.b3.api.catalog import \
                connect as _lend_connect
            conn = _lend_connect("lending", read_only=True)
            try:
                hit = conn.execute(
                    "SELECT 1 FROM lending_open_positions"
                    " WHERE TckrSymb = ? LIMIT 1", (tk,)).fetchone()
                caps["lending"] = hit is not None
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        except Exception:
            caps["lending"] = True    # unknown — the fail-open read
        if caps["lending"]:
            caps["any"] = True
        return caps

    # ── the subtab payloads (FLAT contract) ────────────────────────────
    def _subtab(self, ticker: str, bucket_id: str) -> dict[str, Any]:
        tk = (ticker or "").strip().upper()
        b = _BUCKET_BY_ID.get(bucket_id)
        if not b:
            return error_payload(tk, "Subseção extra desconhecida.")
        _buckets, _db_ok, company = self._classified(tk)
        rows = list(_buckets.get(bucket_id) or [])
        # [v2.2.1.18] U3 — BLOCK TRADING IS THE CURRENT TICKER'S OWN
        # (the user's report: "on PETR4 page no need to display PETR3
        # block trades" — the lots ride the ROOT + CLASS + month-code
        # shape (PETR3M/PETR3Q/PETR4M/PETR4Q), and the root-fenced
        # scan naturally carried EVERY class's lots). The filter keeps
        # only the lots whose ticker STARTS WITH the page's own ticker
        # (PETR4 page → PETR4M/PETR4Q; PETR3 page → PETR3M/PETR3Q);
        # the empty-note below answers honestly when a class carries
        # no lot of its own.
        if bucket_id == "block_trading":
            own = tk
            rows = [r for r in rows
                    if str(r.get("TckrSymb") or "").strip().upper()
                    .startswith(own)]

        # [v2.2.1.1] the daily market read — ONE trades.db pass for
        # the whole table (Último · Osc. % · Vol. R$)
        trades = _trades_latest([str(r.get("TckrSymb") or "") for r in rows])

        # [1.0.0.23] THE WIDGETS ARE GONE — the user's own verdict on
        # every one of these subtabs ("useless widget for all of those
        # tabs — you can remove them all"): the count/categoria/
        # vencimento/negociados pills restated what the tables below
        # already say, one honest row at a time. The 🤝 Empréstimos
        # page's own KPIs stay (the family the user named the good
        # example); these five catalog subtabs render table-first.
        kpis: list[dict[str, Any]] = []

        sections: list[dict[str, Any]] = []

        # [v2.2.1.2] NEGOCIAÇÃO SPLIT INTO ITS OWN COLUMNS (the user's
        # ask: "split Negociação into start and end columns instead of
        # both in negociação") — Início (TradgStartDt) and Fim
        # (TradgEndDt) read on their own, the 31/12/9999 sentinel
        # wearing the honest '—'. The table is SORTABLE (the user's
        # ask: "make the tables sortable" — the generic renderer's own
        # val-sortable headers ride initValTableSort).
        # [v2.2.1.10] THE COMPANY-EXTRA COLUMN SET (the user's ask:
        # "add column categoria for the subtitles if is there segmento
        # and mercado columns, between them, if already added just move
        # and add color scheme to categoria. remove columns exercicio -
        # tipo and estilo — those instructions are for all company
        # extra pages"): CATEGORIA now sits BETWEEN Segmento and
        # Mercado (the same order the Tickers-Extra table rides) and
        # wears the SctyCtgyNm vocabulary pill; Exercício/Tipo/Estilo
        # are GONE from every company-Extra table (Vencimento stays —
        # it was not in the removal list).
        # [v2.2.2.0] U6 — the STOCK-FUTURE page carries its own MÊS
        # column right after Vencimento ("add after vencimento a column
        # with month as well" — the ticker's month-code letter + YY,
        # e.g. PETR4Q26 → ago/26); the other families keep the shared
        # set (their tickers carry no month code).
        # [1.0.0.23] THE EMPRESA COLUMN IS GONE — the user's ask on the
        # extra tabs ("delete the Empresa column from all of those
        # tables"): the whole page IS the company's, the column read
        # the same name on every row, and the width it cost the table
        # was pure loss.
        _fut_cols = bucket_id == "stock_futures"
        columns = ["Ticker", "Segmento", "Categoria", "Mercado",
                   "Vencimento"] + (["Mês"] if _fut_cols else []) + \
                  ["Ativo-objeto", "ISIN", "Início",
                   "Fim", "Último", "Osc.", "Vol. (R$"]
        trows = []
        for r in rows:
            # [v2.2.1.16] THE ROW-TICKER LOCAL (row_tk) — the loop used
            # to REBIND the page's own ``tk`` (the last row's TckrSymb
            # survived the loop), so the rights branch's subscriptions
            # read and the Instrumentos note interpolated the LAST ROW's
            # ticker instead of the page's — a page whose last rights
            # row carries a D/F/M/Q suffix (PETR4D) silently lost the
            # Histórico de subscrições entirely (the suffix rides the
            # root fence: _root_of('PETR4D') is 'PETR4D', never 'PETR').
            # The page's own ticker keeps its name now.
            row_tk = str(r.get("TckrSymb") or "—")
            tr = trades.get(row_tk) or {}
            # [v2.2.1.1] Ativo-objeto — UndrlygTckrSymb1 with the Asst
            # fallback (the futures carry their underlying on Asst).
            # [1.0.0.23] _underlying_of rides first — the CLASS-parsed
            # share (the BDI desc's ON/PN/UNT token) beats the plain
            # Asst root (PETRP is an asset code, not a share; the
            # desc's 'Contrato Futuro de PETR4' / 'PN REC' names the
            # real share).
            _root = _root_of(tk)
            und = (_underlying_of(r, _root)
                   or str(r.get("UndrlygTckrSymb1") or "").strip()
                   or str(r.get("Asst") or "").strip() or "—")
            # the desc rides the tooltip when the resolved ticker and
            # the catalog's own description both carry the story
            und_tip = str(r.get("AsstDesc") or "").strip()
            und_cell = ({"text": und, "tooltip": und_tip}
                        if (und_tip and und not in ("—", und_tip))
                        else und)
            last = tr.get("last")
            osc = tr.get("osc")
            # [v2.2.1.2] the session read — the price's own pregão date
            # and the block-lot's via provenance ride the tooltip (a
            # stale trades.db must not read as today; a lot's borrowed
            # underlying quote must not read as its own negócio).
            ses_tip = ""
            if tr:
                d = _iso2br(str(tr.get("_d") or "")) \
                    if str(tr.get("_d") or "")[:10].count("-") == 2 else ""
                ses_tip = ("Pregão de " + d + " — a última sessão "
                           "sincronizada da fonte b3-api-trades."
                           if d else "") + \
                          (" Preço do ATIVO-OBJETO (o lote não tem "
                           "negócio próprio no pregão)."
                           if tr.get("via") else "")
            row = [
                # [v2.2.1.2] the ticker pill keys the ISSUER ROOT (one
                # hue per family — ABEVOQ26 and ABEV3 read as AMBEV;
                # the whole-ticker hash painted a rainbow before).
                # [v2.2.1.9] THE FAMILY HUE FIRST (the user's per-sub
                # rules: the futures paint the month-shade orange ramp,
                # the receipts/rights/warrants/block paint the family
                # hue — the F variant surpasses the odd-lot rule); the
                # issuer root stays the fallback.
                _pill(row_tk, _family_color(row_tk, bucket_id)
                      or _root_color(row_tk),
                      "A família do instrumento pinta a cor (a regra "
                      "própria da categoria — a rampa de meses nos "
                      "futures, a cor única da família no resto)."),
                _pill(str(r.get("SgmtNm") or "—"),
                      _sgmt_color(r.get("SgmtNm")),
                      "SgmtNm — o segmento de negociação (o vocabulário "
                      "de segmentos da B3 pinta o valor)."),
                # [v2.2.1.10] the Categoria column — BETWEEN Segmento
                # and Mercado (the user's ask) and painted with the
                # SctyCtgyNm vocabulary palette (the "add color scheme
                # to categoria" half of the ask; it was plain text
                # before).
                _pill(str(r.get("SctyCtgyNm") or "—"),
                      _ctgy_color(r.get("SctyCtgyNm")),
                      "SctyCtgyNm — a categoria do instrumento (o "
                      "vocabulário de categorias da B3 pinta o valor)."),
                _pill(str(r.get("MktNm") or "—"),
                      _mkt_color(r.get("MktNm")),
                      "MktNm — o mercado (o vocabulário de mercados da "
                      "B3 pinta o valor)."),
                _iso2br(r.get("XprtnDt")),
                und_cell,
                # [v2.2.1.2] the ISIN paints ONLY when the type code is
                # known (ACNOR/ACNPR/…/BDR/CTF — else the neutral mono
                # text; the whole-ISIN hash rainbow is gone).
                _pill(str(r.get("ISIN") or "—"),
                      _isin_color(r.get("ISIN")),
                      "ISIN — o código do instrumento (a paleta por tipo "
                      "pinta o valor quando o código carrega um tipo "
                      "conhecido)."),
                _trading_start(r),
                _trading_end(r),
                ({"text": _fmt_num(last, decimals=2),
                  "price": _price_pill(last),
                  "tooltip": ses_tip}
                 if last is not None else "—"),
                ({"text": _fmt_num(osc, decimals=2) + "%",
                  "cls": ("val-pos" if osc > 0 else
                          "val-neg" if osc < 0 else ""),
                  "tooltip": ses_tip}
                 if osc is not None else "—"),
                ({"text": _fmt_num(tr.get("vol"), decimals=0),
                  "tooltip": ses_tip}
                 if tr.get("vol") is not None else "—"),
            ]
            if _fut_cols:
                # [v2.2.2.0] U6 — the futures' own MÊS cell (right after
                # Vencimento): the month-code letter + YY the ticker
                # itself carries (PETR4Q26 → ago/26 — "the info i
                # already provided with leters and months"); the honest
                # '—' when the row's ticker doesn't carry the future
                # shape.
                m_lbl = _fut_month_label(row_tk)
                row.insert(5, (
                    {"text": m_lbl,
                     "tooltip": "O MÊS de vencimento que o próprio ticker "
                                "carrega (a letra do código de meses da "
                                "B3 + o YY — ex.: Q26 = ago/26)."}
                    if m_lbl else "—"))
            trows.append(row)
        if trows:
            sections.append(table_section(
                "Instrumentos", columns, trows,
                sortable=True,
                note="Catálogo B3 (InstrumentsConsolidated) deduplicado "
                     "por ticker + segmento — o ticker, o ativo-objeto ou "
                     "o Asst pertence à companhia "
                     f"({tk}); Último · Osc. % · "
                     "Vol. R$ vêm do último pregão da fonte b3-api-trades "
                     "(trades.db) quando o instrumento negociou."))
        else:
            sections.append(table_section(
                "Instrumentos", columns, [], sortable=True,
                note=b["empty"]))

        # [v2.2.1.16] THE MARKET READS BEYOND THE CATALOG (the roadmap's
        # three extra items) — the stock futures gain the ROLL CALENDAR ·
        # the VOLUME/OI RANKINGS · the BASIS read, the receipts the
        # premium/desconto over the underlying (a CONFIRMED conversion
        # ratio only) and the warrants the moneyness read. Each family's
        # own reader below owns the honest '—' contract; a bucket with
        # no catalog rows keeps its single honest empty above (three
        # more empty tables would be noise, not honesty).
        if rows:
            if bucket_id == "stock_futures":
                sections.extend(self._fut_market_sections(tk, rows, trades))
            elif bucket_id == "receipts":
                sec = self._receipt_premium_section(tk, rows, trades)
                if sec:
                    sections.append(sec)
            elif bucket_id == "warrants":
                sec = self._warrant_moneyness_section(tk, rows, trades)
                if sec:
                    sections.append(sec)

        # [v2.2.1.0] RIGHTS carries the subscriptions events — the B3
        # dividends DB's own table (the richest per-event read: %, preço
        # de subscrição, períodos). The page's own Proventos tab reads
        # the same source; here it is the RIGHTS context.
        # [v2.2.1.1] the event's own CLASS rides the first column and
        # the rows deduplicate (the user's BBDC3 example showed every
        # event 3× — the share classes each carry the same event and
        # the plain root-LIKE read them all without naming which class).
        # [v2.2.1.2] PERÍODO DE NEGOCIAÇÃO SPLIT INTO Início/Fim (the
        # user's ask) and the ISIN emitido wears the type palette (the
        # user's ask: "apply color scheme to ISIN").
        # [v2.2.1.16] the trades.db daily read joins the build (the
        # market Último vs the theoretical V_right arbitrage) and the
        # row gains TERP · Teórico · Prazo · Arbitragem.
        if bucket_id == "rights":
            sub_rows = self._subscriptions_for(tk, trades)
            if sub_rows:
                sections.append(table_section(
                    "Histórico de subscrições (B3)",
                    ["Classe", "Aprovado em", "Data com", "Proporção",
                     "Preço/sub", "Prazo final", "Neg. início",
                     "Neg. fim", "ISIN emitido",
                     # [v2.2.1.16] THE THEORETICAL READ (the roadmap's
                     # rights item): TERP · V_right · the prazo countdown
                     # · the market-vs-theoretical arbitrage — every one
                     # a REFERência (fechamento) read, labeled as such
                     # (never live).
                     "TERP (ref.)", "Teórico (ref.)", "Prazo",
                     "Arbitragem"],
                    sub_rows,
                    sortable=True,
                    note="Eventos de subscrição da companhia — a tabela "
                         "subscriptions da fonte dividendos (B3); a "
                         "Classe é o ativo-objeto do evento (ON/PN/UNIT) "
                         "e a proporção é o % do posicionamento que "
                         "subscreve (ex.: 20% = 1 direito a cada 5 "
                         "ações). TERP = (P + r·S)/(1+r) e o Teórico = "
                         "(P − S)/(1+r) com P = o fechamento à vista da "
                         "classe (cotahist — referência, EOD, nunca "
                         "tempo real), r = a proporção/100 e S = o preço "
                         "de subscrição; o Prazo = prazo final − hoje "
                         "(encerrado quando negativo); a Arbitragem = o "
                         "Último do direito no mercado (trades.db) contra "
                         "o teórico — '—' quando qualquer perna falta."))

        # [WebUI v2.2.1.4] THE EVOLUTION CHARTS (the user's ask on the
        # company Extra page: "you didnt add charts to show evolution of
        # those extra") — the family's own per-session history from
        # trades.db: Σ Vol. R$ per pregão (the family's activity) +
        # Último lines for the top-3 traded symbols of the last session.
        chart = self._trades_history_chart(rows, trades, bucket_id)
        if chart:
            sections.append(chart)

        # [1.0.0.23] THE PER-DATE RECORD — the user's own gap report on
        # these pages ("its not recording the entries by date, so we
        # cant have evolution later"): the catalog is a replaced
        # snapshot, so the listings had NO per-date record anywhere.
        # The extra_catalog/futures_catalog tables ([1.0.0.23] — one
        # append per pregão, the 21-session backfill) now answer the
        # record: per session, how many of the family's instruments
        # were listed, which ones entered and which left, and the Σ Vol.
        # R$ the family printed that session.
        hist = self._catalog_history_section(tk, bucket_id)
        if hist:
            sections.append(hist)

        return {"ticker": tk, "status": "ok", "kpis": kpis,
                "sections": sections}

    # ── [1.0.0.23] THE PER-PREGÃO RECORD (the entries-by-date table) ───

    def _catalog_history_section(self, tk: str,
                                 bucket_id: str) -> dict[str, Any] | None:
        """[1.0.0.23] The family's own RECORD BY DATE — one row per
        pregão the per-date catalog-history tables carry: how many of
        the family's instruments were listed, which ones were NEW (not
        listed on the previous recorded pregão), which ones LEFT, and
        the Σ Vol. R$ the family printed that session (trades.db — the
        same read the evolution chart rides).

        The user's own ask on these pages: "its not recording the
        entries by date, so we cant have evolution later" — the
        instruments catalog is a replaced snapshot (yesterday's
        listings are gone the moment the sync lands), so nothing
        answered "what was listed on that pregão" before. The
        extra_catalog/futures_catalog tables record it now (one append
        per pregão, the same 21-session backfill every per-date table
        rides).

        Honesty contract: a missing/locked db answers None (the page
        renders without the section — the record is a bonus, never a
        wedge); an empty table answers the honest note naming the sync
        source; the family's rows ride the SAME classifier + dedup +
        fences the live Instrumentos table owns (the counts agree with
        the table above by construction).

        [1.0.0.24] TWO COUNT-BEARING FIXES (the reviews' find): (a) THE
        COMPOSITE LISTING KEY — the per-date sets keyed TckrSymb alone
        while the live table's dedup owns (TckrSymb, SgmtNm, MktNm),
        so a ticker carrying two listings counted ONE here and TWO
        there (the "agrees by construction" claim was false on any
        double listing); the sets now carry the same composite key.
        (b) THE VOLUME INTERSECT — Σ Vol. per pregão summed the whole
        union-set's prints on each date; it now sums only the
        instruments LISTED on that date (the date's own set — the
        volume read intersects the per-date record, never a
        union-attribution).

        The FAMILY predicate rides the same unified classifier the
        INGESTION owns (catalog.extra_family_keep / stock_future_keep
        — [1.0.0.24] made them one home): what the filter kept is what
        the history records, by construction."""
        b = _BUCKET_BY_ID.get(bucket_id)
        if not b:
            return None
        # the record's own source — the futures live in the
        # derivatives chapter's table, the other four families in the
        # equities chapter's
        src = ("futures_catalog" if bucket_id == "stock_futures"
               else "extra_catalog")
        root = _root_of(tk)
        if not root:
            return None
        try:
            conn = _instruments_connect(src, read_only=True)
        except Exception:
            return None
        # [1.0.0.24] the unified family predicate — the SAME function
        # the ingestion's row filter rides (one vocabulary, both
        # sides; the bucket split below is the page's own display
        # concern, the family membership is the shared contract)
        from data_sources.b3.api.catalog import (
            extra_family_keep as _fam_keep,
            stock_future_keep as _fut_keep)
        _fut = (bucket_id == "stock_futures")
        by_date: dict[str, set[tuple[str, str, str]]] = {}
        try:
            avail = {r[1] for r in conn.execute(
                f"PRAGMA table_info({src})").fetchall()}
            if "TckrSymb" not in avail or "RptDt" not in avail:
                return None
            cols = ["TckrSymb", "SctyCtgyNm", "SgmtNm", "MktNm", "Asst"]
            cols = [c for c in cols if c in avail]
            where = ["TckrSymb LIKE ?"]
            params: list[Any] = [root + "%"]
            if "Asst" in avail:
                where.append("Asst LIKE ?")
                params.append(root + "%")
            rows = conn.execute(
                "SELECT " + ", ".join(cols) +
                f", substr(RptDt,1,10) FROM {src}"
                " WHERE " + " OR ".join(where), params).fetchall()
            for r in rows:
                d = dict(zip(cols + ["d"], r))
                # the SAME root-fence + family predicate the ingest
                # rides (the counts must agree with the table above —
                # and with what the filter kept, by construction)
                if not _row_in_root(d, root):
                    continue
                c = str(d.get("SctyCtgyNm") or "").strip().upper()
                s = str(d.get("SgmtNm") or "").strip().upper()
                if _fut:
                    if not _fut_keep(c, s):
                        continue
                else:
                    if not _fam_keep(c, s):
                        continue
                    # the bucket split — the page's own read-side
                    # vocabulary (the live table's classifier)
                    ctgy_rule = str(b["ctgy_like"] or "").strip().upper()
                    sgmt_rule = str(b["sgmt_like"] or "").strip().upper()
                    in_ctgy = bool(ctgy_rule and ctgy_rule in c)
                    in_sgmt = bool(sgmt_rule and sgmt_rule in s)
                    if bucket_id == "block_trading":
                        if not (in_ctgy or in_sgmt):
                            continue
                        # [v2.2.1.18] the OWN-CLASS fence — the same rule
                        # the live table rides
                        if not str(d.get("TckrSymb") or "").upper() \
                                .startswith(tk):
                            continue
                    elif not in_ctgy:
                        continue
                t = str(d.get("TckrSymb") or "").strip().upper()
                if t:
                    # [1.0.0.24] THE COMPOSITE LISTING KEY — the same
                    # (TckrSymb, SgmtNm, MktNm) the live table's dedup
                    # owns: a ticker carrying two listings counts TWO
                    # here exactly as it renders TWO rows there
                    by_date.setdefault(
                        str(d.get("d") or ""), set()).add(
                        (t,
                         str(d.get("SgmtNm") or "").strip().upper(),
                         str(d.get("MktNm") or "").strip().upper()))
        except Exception:
            return None
        finally:
            try:
                conn.close()
            except Exception:
                pass
        dates = sorted(d for d in by_date if d)
        if not dates:
            # the honest empty — the section rides only when the source
            # owns the family (a bucket the live table serves but the
            # history never synced answers the note; a bucket with NO
            # live rows answers nothing — the caller's own empty owns
            # the page)
            return table_section(
                "Histórico por pregão (registro por data)",
                ["Pregão", "Instrumentos", "Novos", "Retirados",
                 "Σ Vol. (R$)"], [], sortable=True,
                note="Ainda sem histórico por pregão gravado para esta "
                     "família — a fonte " + src + ".db (o registro por "
                     "data, [1.0.0.23]) responde no primeiro pregão "
                     "sincronizado (a fonte b3-api-extra-catalog / "
                     "b3-api-futures-catalog na página de Sincronização).")
        # the family's Σ Vol. per session — the same trades.db read the
        # evolution chart rides (one pass, the union of the dates'
        # tickers), INTERSECTED with each date's own listing set
        # ([1.0.0.24] — a print only sums to the pregões the instrument
        # was listed on, never the whole union's volume on a date)
        # [1.0.0.25] THE DISTINCT-TICKER SUM (the 1.0.0.24 reviews' P2:
        # the loop rode the COMPOSITE listing set, so a ticker carrying
        # two listings on one date had its ONE trades.db volume counted
        # TWICE — the listing COUNT is the composite's, the volume's
        # never was: Σ Vol. sums the DISTINCT tickers of the date's
        # set — the composite count and the distinct-ticker tooltips
        # keep their own contracts).
        syms = sorted({t for s in by_date.values()
                       for (t, _sg, _mk) in s})
        hist = self._trades_history(syms) if syms else {}
        vol_by_date = {
            d: sum((hist.get(d) or {}).get(t, {}).get("vol") or 0.0
                   for t in {t for (t, _sg, _mk) in by_date[d]})
            for d in dates}
        trows: list[list[Any]] = []
        for i in range(len(dates) - 1, -1, -1):
            d = dates[i]
            cur = by_date[d]
            prev = by_date[dates[i - 1]] if i > 0 else set()
            novos = sorted(cur - prev)
            fora = sorted(prev - cur)
            # the display names the DISTINCT tickers of the composite
            # diffs (a double-listed ticker shows once, counts twice)
            novos_tk = sorted({t for (t, _sg, _mk) in novos})
            fora_tk = sorted({t for (t, _sg, _mk) in fora})
            # [1.0.0.70] THE LISTS GO INLINE (the user's ask: "columns
            # instrumentos - remove the tool tip; instead of the number
            # of instruments, list the instruments … column novos …
            # list the items that are in the tooltip, with this there
            # is no need for tooltip … retirados" the same): the
            # {text, lines} cell carries the count as its lead and the
            # tickers as stacked rows — the tooltips RETIRE (nothing
            # hides behind a hover anymore).
            def _list_cell(items: list[str], lead: str) -> Any:
                if not items:
                    return "—"
                return {"text": lead, "lines": items}
            cur_tk = sorted({t for (t, _sg, _mk) in cur})
            trows.append([
                {"text": _iso2br(d),
                 "tooltip": "O pregão do registro (RptDt — a leitura "
                            "por data da fonte " + src + ")."},
                _list_cell(cur_tk,
                           f"{len(cur)} instrumentos"
                           + (" · " + str(len(cur_tk)) + " tickers"
                              if len(cur_tk) != len(cur) else "")),
                _list_cell(novos_tk, f"{len(novos)} novos"),
                _list_cell(fora_tk, f"{len(fora)} retirados"),
                ({"text": _fmt_num(vol_by_date.get(d), decimals=2),
                  "tooltip": "O Σ Vol. R$ que os instrumentos da família "
                             "negociaram no pregão (trades.db — a mesma "
                             "leitura do gráfico Evolução por pregão)."}
                 if (vol_by_date.get(d) or 0.0) > 0 else "—"),
            ])
        return table_section(
            "Histórico por pregão (registro por data)",
            ["Pregão", "Instrumentos", "Novos", "Retirados",
             "Σ Vol. (R$)"], trows, sortable=True,
            note="O REGISTRO POR DATA da família — cada pregão gravado "
                 "pela fonte " + src + ".db ([1.0.0.23]: um append por "
                 "pregão no catálogo histórico, o mesmo que substitui "
                 "o catálogo vivo a cada sync): os INSTRUMENTOS "
                 "listados, quais ENTRARAM (Novos) e quais SAÍRAM "
                 "(Retirados) naquele pregão — [1.0.0.70] as LISTAS "
                 "em linha, um por linha (o número lidera a célula; "
                 "os tooltips saíram: nada morre atrás de um hover) — "
                 "e o Σ Vol. R$ negociado (trades.db). A janela é a "
                 "mesma dos 21 pregões do backfill — a evolução que "
                 "faltava.")

    # ── [v2.2.1.16] THE MARKET READS BEYOND THE CATALOG ─────────────────
    # (the three roadmap items' own section builders — every cell the
    #  honest '—' when its read is missing: no DB, no column, no row, a
    #  sentinel date)

    def _fut_market_sections(self, tk: str, rows: list[dict],
                             trades: dict[str, dict]) -> list[dict]:
        """[v2.2.1.16] 📈 Stock Future's three reads BEYOND the catalog:
        the ROLL CALENDAR (maturity × Último × the countdown), the
        VOLUME/OI RANKINGS (trades.db's daily volume + the DerivativesOpen
        Position OI — OpnIntrst owns the open interest; the traded
        FinInstrmQty/TradQty are LABELLED traded, never OI) and the BASIS
        vs the spot close (annualized on the days left; the EOD label).
        The contract list is the bucket's own rows (ONE row per
        contract, maturity-sorted); every market leg joins per contract
        and reads '—' honestly when its source does not answer."""
        root = _root_of(tk)
        contracts = _fut_contracts(rows)
        if not contracts:
            return []
        oi = _fut_oi_for([str(r.get("TckrSymb") or "") for r in contracts])
        # the spot read — ONE cotahist pass over every contract's
        # underlying candidates (the termo precedent's own pattern).
        # [1.0.0.23] _underlying_of rides first — the BDI futures carry
        # the class only inside AsstDesc ('Contrato Futuro de PETR4');
        # the plain Asst (PETRP) is an asset code, not a share, so the
        # old walk read the first class the cotahist owned (PETR3 on a
        # PETR4 page) — the wrong basis leg
        cands: list[str] = []
        for r in contracts:
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            for s in _spot_candidates(u, root):
                if s not in cands:
                    cands.append(s)
        spot = _spot_closes(cands)

        def _und_close(r: dict) -> float | None:
            """the contract's own spot leg — the first candidate the
            cotahist owns (on-or-before the trades session when the
            contract owns one; '—' when nothing answers)."""
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            tr = trades.get(str(r.get("TckrSymb") or "").strip().upper()) or {}
            d = str(tr.get("_d") or "")[:10]
            for s in _spot_candidates(u, root):
                v = _spot_close(spot, s, d)
                if v is not None:
                    return v
            return None

        # (a) THE ROLL CALENDAR — one row per contract, maturity order
        cal_rows: list[list[Any]] = []
        for r in contracts:
            ctk = str(r.get("TckrSymb") or "—")
            tr = trades.get(ctk) or {}
            last = tr.get("last")
            days = _days_until(r.get("XprtnDt"))
            vx = _iso2br(r.get("XprtnDt"))
            cal_rows.append([
                _pill(ctk, _family_color(ctk, "stock_futures")
                      or _root_color(ctk),
                      "O contrato (a família do future pinta a cor — a "
                      "rampa de meses)."),
                # a missing/sentinel maturity reads the honest '—'
                {"text": "—" if (not vx or vx in _NO_DATE) else vx,
                 "tooltip": "XprtnDt — o vencimento do contrato."},
                ({"text": _fmt_num(last, decimals=2),
                  "price": _price_pill(last),
                  "tooltip": "O Último do último pregão sincronizado "
                             "(trades.db) — '—' quando o contrato não "
                             "negociou."}
                 if last is not None else "—"),
                ({"text": str(days),
                  "tooltip": "XprtnDt − hoje — a contagem regressiva ao "
                             "vencimento (a janela de rolagem)."}
                 if days is not None else "—"),
            ])
        # (b) THE VOLUME/OI RANKINGS — sorted DESCENDING by the volume
        rank_rows: list[tuple[tuple, list[Any]]] = []
        for r in contracts:
            ctk = str(r.get("TckrSymb") or "—")
            tr = trades.get(ctk) or {}
            vol = tr.get("vol")
            # the TRADED quantity — FinInstrmQty first, TradQty second
            # (both probed; a present-but-null reads '—'); never the OI
            qty = tr.get("fin_qty") if tr.get("fin_qty") is not None \
                else tr.get("qty")
            c_oi = oi.get(str(ctk or "").strip().upper())
            rank_rows.append((
                ((vol is None), -(vol or 0.0), -(c_oi or 0.0), str(ctk)),
                [
                    _pill(ctk, _family_color(ctk, "stock_futures")
                          or _root_color(ctk),
                          "O contrato (a família do future pinta a cor)."),
                    ({"text": _fmt_num(vol, decimals=0),
                      "tooltip": "NtlFinVol — o volume financeiro do "
                                 "último pregão (trades.db)."}
                     if vol is not None else "—"),
                    ({"text": _fmt_num(qty, decimals=0),
                      "tooltip": "A quantidade NEGOCIADA no pregão "
                                 "(FinInstrmQty/TradQty — negociada, "
                                 "NÃO o interesse aberto; o OI é o "
                                 "OpnIntrst)."}
                     if qty is not None else "—"),
                    ({"text": _fmt_num(c_oi, decimals=0),
                      "tooltip": "OpnIntrst — o interesse aberto do "
                                 "contrato (derivatives.db, "
                                 "DerivativesOpenPosition, segmento "
                                 "FINANCIAL); '—' quando a fonte não "
                                 "responde."}
                     if c_oi is not None else "—"),
                ]))
        rank_rows.sort(key=lambda p: p[0])
        # (c) THE BASIS READ — future Último − the underlying's à-vista
        # close (EOD, labeled as such); the annualized form when the
        # countdown answers
        basis_rows: list[list[Any]] = []
        for r in contracts:
            ctk = str(r.get("TckrSymb") or "—")
            tr = trades.get(ctk) or {}
            last = tr.get("last")
            sc = _und_close(r)
            days = _days_until(r.get("XprtnDt"))
            basis = (last - sc) if (last is not None and sc is not None) \
                else None
            ann = None
            if basis is not None and sc is not None and sc > 0 \
                    and days is not None and days > 0:
                ann = basis / sc * (252.0 / days) * 100.0
            basis_rows.append([
                _pill(ctk, _family_color(ctk, "stock_futures")
                      or _root_color(ctk),
                      "O contrato (a família do future pinta a cor)."),
                ({"text": _fmt_num(last, decimals=2),
                  "price": _price_pill(last),
                  "tooltip": "O Último do futuro (trades.db — último "
                             "pregão)."}
                 if last is not None else "—"),
                ({"text": _fmt_num(sc, decimals=2),
                  "tooltip": "A cotação à vista do ativo-objeto (cotahist, "
                             "mercado à vista — referência de FECHAMENTO, "
                             "EOD, nunca tempo real)."}
                 if sc is not None else "—"),
                ({"text": _fmt_num(basis, decimals=2),
                  "tooltip": "Basis = Último do futuro − o fechamento à "
                             "vista do ativo-objeto — o prêmio (ou "
                             "desconto) do future sobre a vista."}
                 if basis is not None else "—"),
                ({"text": _fmt_num(ann, decimals=2) + "%",
                  "tooltip": "Basis anualizado = basis ÷ spot × (252 ÷ "
                             "dias restantes) — o custo de carregamento "
                             "embutido por ano; '—' quando o spot, o "
                             "Último ou a contagem falta."}
                 if ann is not None else "—"),
            ])
        return [
            # [v2.2.1.18] U2 — the three market reads sit SIDE BY SIDE (the
            # user's ask: "make tables side by side — Calendário de
            # rolagem / Volume e OI / Basis vs spot") — the SAME
            # layout='side-by-side' mechanism the macro Juros/Inflação
            # tables ride; three consecutive marked tables share one
            # responsive grid row (val-side-grid), stacking on narrow
            # screens.
            table_section(
                "Calendário de rolagem",
                ["Ticker", "Vencimento", "Último", "Dias restantes"],
                cal_rows, sortable=True, layout="side-by-side",
                note="Os contratos da companhia ordenados pelo vencimento "
                     "(XprtnDt) — a janela de rolagem; o Último vem do "
                     "último pregão da fonte b3-api-trades (trades.db) e "
                     "lê '—' quando o contrato não negociou; Dias "
                     "restantes = XprtnDt − hoje ('—' sem vencimento)."),
            table_section(
                "Volume e OI (último pregão)",
                ["Ticker", "Vol. (R$)", "Qtd. negociada",
                 "Contratos (qtd)"],
                [row for _k, row in rank_rows], sortable=True,
                layout="side-by-side",
                note="Ranking por volume financeiro (NtlFinVol, trades.db — "
                     "último pregão). A Qtd. é a quantidade NEGOCIADA no "
                     "pregão (FinInstrmQty/TradQty — negociada, NÃO o "
                     "interesse aberto); a coluna Contratos (qtd) é o "
                     "interesse aberto "
                     "(OpnIntrst, derivatives.db — DerivativesOpenPosition, "
                     "segmento FINANCIAL), '—' quando a fonte não responde "
                     "(DB ausente, coluna ausente ou sem linha)."),
            table_section(
                "Basis vs spot (fechamento)",
                ["Ticker", "Último (futuro)", "Spot (fech.)",
                 "Basis (R$)", "Basis anualizado"],
                basis_rows, sortable=True, layout="side-by-side",
                note="Basis = Último do futuro − a cotação à vista do "
                     "ativo-objeto (cotahist, mercado à vista — "
                     "REFERÊNCIA de fechamento, EOD, nunca tempo real); o "
                     "basis anualizado = basis ÷ spot × (252 ÷ dias "
                     "restantes) quando spot > 0 e há dias restantes — "
                     "'—' quando qualquer perna falta."),
        ]

    def _receipt_premium_section(self, tk: str, rows: list[dict],
                                 trades: dict[str, dict]) -> dict | None:
        """[v2.2.1.16] 🧾 Receipts' premium/desconto over the underlying —
        ONLY with a CONFIRMED conversion ratio (the PRAGMA-probed
        ratio column's own value; a missing/unconfirmed ratio reads '—'
        with the 'razão de conversão não confirmada' note, NEVER an
        assumed 1:1). The parity = spot × ratio; the premium =
        (Último − paridade) ÷ paridade.

        [1.0.0.23] THE BDI-SHAPE READS FIXED — two legs of the 'missing
        data' the user reported: (1) the ratio — the BDI catalog grows
        none of the legacy ratio columns; its OWN PricFctr (verified
        live: '1' on every receipts row) joins the candidates as a
        REAL confirmed factor, so the parity computes on BDI shapes
        too; (2) the UNDERLYING — the old candidates walk always read
        root+3 first, so a PN receipt (BSLI10 — 'PN REC' over BSLI4)
        compared against the ON share; _underlying_of parses the class
        from the BDI's AsstDesc first (PN → root+4, ON → root+3) and
        the parity reads the RIGHT share."""
        root = _root_of(tk)
        contracts = _fut_contracts(rows)
        if not contracts:
            return None
        # [1.0.0.23] the per-row UNDERLYING rides the candidates — the
        # class-parsed share (the BDI desc's ON/PN/UNT token) with the
        # plain ticker columns as the fallback; ONE _spot_closes pass
        # for the union
        cands: list[str] = []
        for r in contracts:
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            for s in _spot_candidates(u, root):
                if s not in cands:
                    cands.append(s)
        spot = _spot_closes(cands)
        # the probe's own verdict — any contract's row that carries a
        # ratio column names the column (a catalog without any rides
        # the unconfirmed note)
        ratio_col = ""
        for r in contracts:
            _v, c = _ratio_of_row(r)
            if c:
                ratio_col = c
                break
        prem_rows: list[list[Any]] = []
        for r in contracts:
            ctk = str(r.get("TckrSymb") or "—")
            tr = trades.get(ctk) or {}
            last = tr.get("last")
            ratio, rc = _ratio_of_row(r)
            # [1.0.0.23] the per-row underlying — the CLASS-parsed share
            # first (a PN receipt reads the PN close, an ON receipt the
            # ON — the old walk always read root+3)
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            sc = None
            for s in _spot_candidates(u, root):
                v = _spot_close(spot, s, str(tr.get("_d") or "")[:10])
                if v is not None:
                    sc = v
                    break
            parity = (sc * ratio) if (sc is not None
                                      and ratio is not None) else None
            prem = None
            if parity is not None and parity > 0 and last is not None:
                prem = (last - parity) / parity * 100.0
            prem_rows.append([
                _pill(ctk, _family_color(ctk, "receipts")
                      or _root_color(ctk),
                      "O recibo (a família dos receipts pinta a cor)."),
                ({"text": _fmt_num(last, decimals=2),
                  "price": _price_pill(last),
                  "tooltip": "O Último do recibo no último pregão "
                             "(trades.db)."}
                 if last is not None else "—"),
                ({"text": _fmt_num(sc, decimals=2),
                  "tooltip": "O fechamento à vista do subjacente "
                             "(cotahist — referência EOD; um subjacente "
                             "estrangeiro fora do cotahist lê '—')."}
                 if sc is not None else "—"),
                ({"text": _fmt_num(ratio, decimals=2),
                  "tooltip": "A razão de conversão CONFIRMADA (" + (rc or
                             "—") + " do catálogo — leitura por PRAGMA); "
                             "'—' = razão de conversão não confirmada "
                             "(nunca um 1:1 assumido)."}
                 if ratio is not None else
                 {"text": "—",
                  "tooltip": "Razão de conversão não confirmada — a "
                             "coluna " + (ratio_col or "de conversão")
                             + " não responde para este recibo; NUNCA um "
                             "1:1 assumido."}),
                ({"text": _fmt_num(parity, decimals=2),
                  "tooltip": "Paridade = fechamento do subjacente × a "
                             "razão de conversão."}
                 if parity is not None else "—"),
                ({"text": _fmt_num(prem, decimals=2) + "%",
                  "cls": ("val-pos" if prem > 0 else
                          "val-neg" if prem < 0 else ""),
                  "tooltip": "Prêmio/desconto = (Último − paridade) ÷ "
                             "paridade — o quanto o recibo cobra acima "
                             "(+ ) ou abaixo (−) do subjacente convertido."}
                 if prem is not None else "—"),
            ])
        note = ("O prêmio/desconto do recibo sobre o subjacente — SOMENTE "
                "com a razão de conversão CONFIRMADA (" + (ratio_col or
                "a coluna de conversão do catálogo")
                + ", leitura por PRAGMA); razão de conversão não "
                "confirmada lê '—' — NUNCA um 1:1 assumido. O Último é "
                "do último pregão (trades.db) e o subjacente é o "
                "fechamento à vista (cotahist — referência EOD).")
        return table_section(
            "Prêmio vs subjacente (conversão)",
            ["Ticker", "Último (mercado)", "Subjacente (fech.)",
             "Razão de conversão", "Paridade (R$)", "Prêmio/desconto"],
            prem_rows, sortable=True, note=note)

    def _warrant_moneyness_section(self, tk: str, rows: list[dict],
                                   trades: dict[str, dict]) -> dict | None:
        """[v2.2.1.16] 🎟️ Warrants' moneyness read — the strike (ExrcPric)
        against the underlying's à-vista close (cotahist, EOD): spot −
        strike, the intrinsic ((spot − strike) floored at 0 × the
        CONFIRMED multiplier — the same PRAGMA-probed ratio resolution;
        a missing multiplier reads '—', never an assumed 1) and the
        market Último's premium over the intrinsic.

        [1.0.0.23] THE STRIKELESS VARIANT — the BDI era's WARRANT
        family is the BNS (bônus nominalmente subscrito — AMER11 ·
        AZUL11 · AVLL12 …): the catalog carries NO ExrcPric and no
        XprtnDt on them, so the strike/intrinsic columns can never
        compute — the old table answered one '—' after another (the
        user's "missing data" report). The section now reads its own
        shape: when NO row carries a strike, the PREMIUM-over-parity
        read rides instead (the same table the receipts own — Último ×
        subjacente × multiplicador (PricFctr) × paridade × prêmio); a
        catalog that DOES carry strikes keeps the full moneyness table
        (each strikeless row reads its honest '—' inside it). The
        per-row UNDERLYING rides _underlying_of (the class-parsed
        share — the old walk always read root+3 first)."""
        root = _root_of(tk)
        contracts = _fut_contracts(rows)
        if not contracts:
            return None
        # the strike probe — the family's own shape decides the table
        has_strike = any(
            _br_float(r.get("ExrcPric"), thousands=True) is not None
            for r in contracts)
        # [1.0.0.23] the per-row UNDERLYING rides the candidates —
        # the class-parsed share (the BDI desc's ON/PN/UNT token) with
        # the plain ticker columns as the fallback
        cands: list[str] = []
        for r in contracts:
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            for s in _spot_candidates(u, root):
                if s not in cands:
                    cands.append(s)
        spot = _spot_closes(cands)
        mult_col = ""
        for r in contracts:
            _v, c = _ratio_of_row(r)
            if c:
                mult_col = c
                break
        mny_rows: list[list[Any]] = []
        for r in contracts:
            ctk = str(r.get("TckrSymb") or "—")
            tr = trades.get(ctk) or {}
            last = tr.get("last")
            # the strike — the [v2.2.1.2] CURRENCY thousands rule (a
            # dot-decimal '26.00' reads 26, never 2600)
            strike = _br_float(r.get("ExrcPric"), thousands=True)
            mult, mc = _ratio_of_row(r)
            u = (_underlying_of(r, root)
                 or str(r.get("UndrlygTckrSymb1") or "").strip()
                 or str(r.get("Asst") or "").strip())
            sc = None
            for s in _spot_candidates(u, root):
                v = _spot_close(spot, s, str(tr.get("_d") or "")[:10])
                if v is not None:
                    sc = v
                    break
            if not has_strike:
                # [1.0.0.23] THE PREMIUM VARIANT — the BNS read: the
                # paridade = fechamento × multiplicador CONFIRMADO, o
                # prêmio = (Último − paridade) ÷ paridade (the receipts'
                # own vocabulary; every cell the honest '—' when its
                # leg is missing)
                parity = (sc * mult) if (sc is not None
                                         and mult is not None) else None
                prem = None
                if parity is not None and parity > 0 \
                        and last is not None:
                    prem = (last - parity) / parity * 100.0
                mny_rows.append([
                    _pill(ctk, _family_color(ctk, "warrants")
                          or _root_color(ctk),
                          "O warrant/BNS (a família pinta a cor)."),
                    ({"text": _fmt_num(last, decimals=2),
                      "price": _price_pill(last),
                      "tooltip": "O Último do warrant no último pregão "
                                 "(trades.db)."}
                     if last is not None else "—"),
                    ({"text": _fmt_num(sc, decimals=2),
                      "tooltip": "O fechamento à vista do ativo-objeto "
                                 "(cotahist — referência EOD)."}
                     if sc is not None else "—"),
                    ({"text": _fmt_num(mult, decimals=2),
                      "tooltip": "O multiplicador CONFIRMADO (" + (mc or
                                 "—") + " do catálogo — leitura por "
                                 "PRAGMA); '—' = multiplicador não "
                                 "confirmado (nunca um 1 assumido)."}
                     if mult is not None else
                     {"text": "—",
                      "tooltip": "Multiplicador não confirmado (a coluna "
                                 + (mult_col or "de conversão")
                                 + " não responde) — NUNCA um 1 assumido."}),
                    ({"text": _fmt_num(parity, decimals=2),
                      "tooltip": "Paridade = fechamento do subjacente × "
                                 "o multiplicador CONFIRMADO."}
                     if parity is not None else "—"),
                    ({"text": _fmt_num(prem, decimals=2) + "%",
                      "cls": ("val-pos" if prem > 0 else
                              "val-neg" if prem < 0 else ""),
                      "tooltip": "Prêmio/desconto = (Último − paridade) ÷ "
                                 "paridade — o quanto o warrant cobra "
                                 "acima (+) ou abaixo (−) do subjacente "
                                 "convertido."}
                     if prem is not None else "—"),
                ])
                continue
            # the moneyness/intrinsic read — GATED on the confirmed
            # multiplier (the conversion/multiplier resolution FIRST; a
            # missing multiplier reads '—', never an assumed 1 — the
            # roadmap's own contract: both the per-share moneyness and
            # the intrinsic stay '—' unconfirmed)
            diff = None
            intr = None
            prem = None
            if mult is not None:
                diff = (sc - strike) if (sc is not None
                                         and strike is not None) else None
                if diff is not None:
                    intr = max(diff, 0.0) * mult
                    if intr > 0 and last is not None:
                        prem = (last - intr) / intr * 100.0
            mny_rows.append([
                _pill(ctk, _family_color(ctk, "warrants")
                      or _root_color(ctk),
                      "O warrant (a família pinta a cor)."),
                ({"text": _fmt_num(strike, decimals=2),
                  "tooltip": "ExrcPric — o strike do warrant (o preço de "
                             "exercício)."}
                 if strike is not None else "—"),
                ({"text": _fmt_num(sc, decimals=2),
                  "tooltip": "O fechamento à vista do ativo-objeto "
                             "(cotahist — referência EOD)."}
                 if sc is not None else "—"),
                ({"text": _fmt_num(diff, decimals=2),
                  "tooltip": "Spot − strike — o moneyness por ação (o "
                             "vão entre o subjacente e o exercício)."}
                 if diff is not None else "—"),
                ({"text": _fmt_num(intr, decimals=2),
                  "tooltip": "Intrínseco = máx(spot − strike, 0) × o "
                             "multiplicador CONFIRMADO (" + (mc or "—") +
                             " — leitura por PRAGMA); '—' quando o "
                             "multiplicador não está confirmado (nunca "
                             "um 1 assumido)."}
                 if intr is not None else
                 {"text": "—",
                  "tooltip": "Multiplicador não confirmado (a coluna "
                             + (mult_col or "de conversão") + " não "
                             "responde) — o intrínseco lê '—', nunca um "
                             "1 assumido."}),
                ({"text": _fmt_num(last, decimals=2),
                  "price": _price_pill(last),
                  "tooltip": "O Último do warrant no último pregão "
                             "(trades.db)."}
                 if last is not None else "—"),
                ({"text": _fmt_num(prem, decimals=2) + "%",
                  "tooltip": "Prêmio sobre o intrínseco = (Último − "
                             "intrínseco) ÷ intrínseco — o valor temporal "
                             "que o mercado cobra além do valor interno."}
                 if prem is not None else "—"),
            ])
        if not has_strike:
            # [1.0.0.23] the strikeless family's own title + note (the
            # BNS premium read — the receipts' vocabulary)
            return table_section(
                "Prêmio vs subjacente (multiplicador)",
                ["Ticker", "Último (mercado)", "Subjacente (fech.)",
                 "Multiplicador", "Paridade (R$)", "Prêmio/desconto"],
                mny_rows, sortable=True,
                note="A família WARRANT do catálogo BDI é o BNS (o bônus "
                     "nominalmente subscrito — AMER11 · AZUL11 · AVLL12): "
                     "sem strike (ExrcPric) e sem vencimento, o intrínseco "
                     "não existe; a leitura útil é o PRÊMIO sobre a "
                     "paridade — fechamento à vista do ativo-objeto "
                     "(cotahist — referência EOD) × o multiplicador "
                     "CONFIRMADO (" + (mult_col or "a coluna de conversão "
                     "do catálogo") + ", leitura por PRAGMA; nunca um 1 "
                     "assumido), contra o Último do próprio warrant "
                     "(trades.db) — '—' quando qualquer perna falta.")
        note = ("ExrcPric (o strike) contra o fechamento à vista do "
                "ativo-objeto (cotahist — REFERÊNCIA de fechamento, EOD); "
                "o intrínseco = máx(spot − strike, 0) × o multiplicador "
                "CONFIRMADO (" + (mult_col or "a coluna de conversão do "
                "catálogo") + ", leitura por PRAGMA) — multiplicador não "
                "confirmado lê '—', nunca um 1 assumido; o prêmio = "
                "(Último − intrínseco) ÷ intrínseco, '—' quando qualquer "
                "perna falta.")
        return table_section(
            "Moneyness vs subjacente",
            ["Ticker", "Strike", "Spot (fech.)", "Spot − strike",
             "Intrínseco", "Último (mercado)", "Prêmio s/ intrínseco"],
            mny_rows, sortable=True, note=note)

    # ── [WebUI v2.2.1.4] the per-session history read (trades.db) ──────

    @staticmethod
    def _trades_history(symbols: list[str],
                        max_sessions: int = 30) -> dict[str, dict[str, dict]]:
        """Every session's prints for the given symbols — {date:
        {symbol: {last, vol}}} from trades.db (the LAST
        ``max_sessions`` sessions; a missing/locked DB answers {}).
        The chart read behind the Extra evolution charts."""
        syms = sorted({str(s).strip().upper() for s in symbols if s})
        if not syms:
            return {}
        out: dict[str, dict[str, dict]] = {}
        try:
            from data_sources.b3.api.catalog import connect as _tr_connect
            conn = _tr_connect("trades", read_only=True)
        except Exception:
            return {}
        try:
            # the last N sessions that actually carry the family's rows
            dates = [str(r[0] or "") for r in conn.execute(
                "SELECT DISTINCT RptDt FROM trades WHERE RptDt IN ("
                " SELECT RptDt FROM trades WHERE TckrSymb IN (" +
                ",".join("?" * len(syms)) + ")"
                " GROUP BY RptDt ORDER BY RptDt DESC LIMIT ?)",
                (*syms, max_sessions)).fetchall()]
            if not dates:
                return {}
            ph = ",".join("?" * len(syms))
            dph = ",".join("?" * len(dates))
            for r in conn.execute(
                "SELECT RptDt, TckrSymb, LastPric, NtlFinVol FROM trades"
                f" WHERE TckrSymb IN ({ph}) AND RptDt IN ({dph})"
                " ORDER BY RptDt", (*syms, *dates)).fetchall():
                d = str(r[0] or "")[:10]
                s = str(r[1] or "").strip().upper()
                if not d or not s:
                    continue
                out.setdefault(d, {})[s] = {
                    "last": _br_float(r[2]),
                    "vol": _br_float(r[3]),
                }
            return out
        except Exception:
            return {}
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _trades_history_chart(
            self, rows: list[dict], trades: dict[str, dict],
            bucket_id: str = "") -> dict | None:
        """The catalog subtab's evolution chart — Σ Vol. R$ per pregão
        (the family's activity line) + the top-3 traded symbols' Último
        lines (one hue each).

        [v2.2.1.5] openai 4.1 — the honest EMPTY STATES: the old None
        hid three different truths behind one silence. The chart
        section now ANSWERS as a note when the family never printed
        ("sem histórico sincronizado") vs printed exactly ONE session
        ("apenas um pregão — sem trajetória ainda"); only a real
        2+session history renders lines.

        [v2.2.1.11] THE F-FRACTION NEVER RIDES THE CHART (the user's
        ask on the Rights/Warrants pages: "no need to add the fraction
        security F to the chart") — a digit+F ticker (BBDC13F) is the
        fractional mirror of the family's own lot, not an instrument
        of its own: the Σ Vol line, the Último lines AND the session
        window read the non-fraction family only (the TABLE keeps
        every row — the fraction stays listed, just never charted).

        [v2.2.2.0] U4/U6 — THE VOLUME IS A STEPPED AREA NOW (the
        user's ask on the block-trading page: "instead of line to
        volume, do stepped area"): the Σ Vol. dataset rides stepped +
        fill (a session's total holds across the day — the step is the
        honest shape for a per-pregão total, a smooth curve invented
        readings between sessions), and the price lines' labels read
        the MONTH the ticker is for ("ago/26 — PETR4Q26", the
        month-code letters the user already provided) instead of the
        bare "Último —".
        [v2.2.2.1] U-C — THE STOCK-FUTURE PAGE'S OWN SHAPE (the user's
        ask there: "remove from chart volume da familia" + "make the
        volumes just columns instead of stepped areas"): the family Σ
        dataset is GONE from that page, the top-3 contracts' volumes
        ride as BAR COLUMNS (a translucent fill of each contract's own
        line color — a column per session, the honest per-pregão
        read), and the month-labeled price lines keep the right axis.
        The OTHER family pages (block trading, rights, warrants) keep
        the v2.2.2.0 Σ stepped area — that ask is untouched.
        """
        # the odd-lot shape — a digit immediately before the final F
        # (the same rule tkFamilyColor's F variant rides)
        def _is_odd_lot(s: str) -> bool:
            return (len(s) >= 2 and s[-1] == "F" and s[-2].isdigit())
        syms = sorted({str(r.get("TckrSymb") or "").strip().upper()
                       for r in rows
                       if str(r.get("TckrSymb") or "").strip()
                       and not _is_odd_lot(
                           str(r.get("TckrSymb") or "").strip().upper())})
        # [v2.2.1.6] no instruments at all → no chart section (the
        # zero-session note below is a family WITH instruments whose
        # trades history never synced — an empty catalog is a different
        # silence the caller's own empty-state owns).
        if not syms:
            return None
        hist = self._trades_history(syms)
        dates = sorted(hist.keys())
        # [v2.2.1.6] openai 6.6 — the ZERO-session case answers too
        # (the docstring promised "sem histórico sincronizado" but the
        # code returned None — the same silence as the error path):
        # no session ever synced is its own honest sentence, distinct
        # from "one session only".
        if len(dates) < 2:
            # [v2.2.1.5] the distinguishing note — one honest sentence
            # per case, rendered by the same sections pipeline.
            # [1.0.0.23] THE CONTRACT-COMPLIANT EMPTY SHAPE — the
            # public-API contract (docs/webui/API.md: every chart
            # section carries ``chart_data {type: str, data: …}``)
            # was violated by the old ``"chart_data": None`` empty
            # states (the user's own probe caught them: sections[2]
            # of the receipts/warrants payloads). The empty state now
            # answers the WELL-FORMED empty chart — labels and datasets
            # both empty — and the client's renderer skips the canvas
            # for a chart with no datasets (the [1.0.0.23] twin).
            _empty_cd = {"type": "line",
                         "data": {"labels": [], "datasets": []}}
            if len(dates) == 1:
                return {"type": "chart", "title": "Evolução por pregão",
                        "description": (
                            "A família negociou em apenas UM pregão "
                            "sincronizado (" + _iso2br(dates[0])
                            + ") — sem trajetória para desenhar ainda; "
                              "o gráfico aparece no segundo pregão com "
                              "negócio da família."),
                        "chart_data": _empty_cd}
            return {"type": "chart", "title": "Evolução por pregão",
                    "description": (
                        "Sem histórico sincronizado para a família — "
                        "nenhum pregão com negócio na fonte b3-api-trades "
                        "(TradeInformationConsolidated); o gráfico aparece "
                        "no primeiro pregão sincronizado."),
                    "chart_data": _empty_cd}
        # the top symbols by the LAST session's volume
        last = hist.get(dates[-1]) or {}
        ranked = sorted(
            ((s, (last.get(s) or {}).get("vol") or 0.0) for s in last),
            key=lambda p: -p[1])
        top = [s for s, _v in ranked[:3]]
        labels = [_iso2br(d) for d in dates]
        # [v2.2.2.0] U4 — the STEPPED AREA shape shared by every volume
        # dataset below: stepped + fill + a translucent background of
        # the line's own hue (the "lighter shade" the user asked for on
        # the per-ticker ones); Chart.js paints the border at the same
        # hue so the step reads as the area's own edge.
        def _vol_dataset(label: str, data: list, hue: str,
                         rgba: str, width: float = 2.0) -> dict:
            return {
                "label": label, "data": data,
                "borderColor": hue, "borderWidth": width,
                "backgroundColor": rgba, "stepped": True, "fill": True,
                "pointRadius": 0, "yAxisID": "y",
            }
        # [v2.2.2.1] U-C — the stock-future page's own COLUMN shape (the
        # user's ask: "make the volumes just columns instead of stepped
        # areas"): a bar dataset on the same left R$ axis — the column
        # IS the honest per-pregão read there (one bar per contract per
        # session, no invented readings between sessions). The generic
        # family pages (block trading, rights, warrants) KEEP the Σ
        # stepped area — that ask stays.
        def _vol_column(label: str, data: list, hue: str,
                        rgba: str) -> dict:
            return {
                "type": "bar", "label": label, "data": data,
                "backgroundColor": rgba, "borderColor": hue,
                "borderWidth": 1, "yAxisID": "y",
            }
        # [v2.2.2.0] U6 — the stock-future price lines' labels read the
        # MONTH the ticker is for ("ago/26 — PETR4Q26"); the other
        # families keep their own "Último —" label.
        _fut = bucket_id == "stock_futures"
        datasets: list[dict[str, Any]] = []
        if not _fut:
            # the generic family read — the Σ stepped area (v2.2.2.0 U4)
            datasets.append(_vol_dataset(
                "Σ Vol. (R$) da família",
                [round(sum((v.get("vol") or 0.0)
                           for v in hist[d].values()), 2)
                 for d in dates],
                "#0d9488", "rgba(13,148,136,0.16)"))
        palette = ["#f59e0b", "#6366f1", "#e11d48"]
        # [v2.2.2.1] U-C — the PER-TICKER VOLUME COLUMNS (the
        # stock-future page's own read: one COLUMN SET per top-3
        # contract, each a translucent fill of that contract's own
        # line color, on the SAME left R$ axis — the user's "make the
        # volumes just columns instead of stepped areas" + "remove
        # from chart volume da familia" on the stock-future page).
        if _fut:
            for i, s in enumerate(top):
                hue = palette[i % len(palette)]
                r, g, b = (int(hue[j:j + 2], 16) for j in (1, 3, 5))
                datasets.append(_vol_column(
                    f"Vol. (R$) — {s}",
                    [round((hist[d].get(s) or {}).get("vol") or 0.0, 2)
                     for d in dates],
                    hue, f"rgba({r},{g},{b},0.45)"))
        for i, s in enumerate(top):
            lbl = (f"{_fut_month_label(s)} — {s}"
                   if _fut and _fut_month_label(s) else f"Último — {s}")
            datasets.append({
                "label": lbl,
                "data": [((hist[d].get(s) or {}).get("last"))
                         for d in dates],
                "borderColor": palette[i % len(palette)], "borderWidth": 1.5,
                "pointRadius": 0, "tension": 0.25, "fill": False,
                "yAxisID": "y1",
            })
        desc = (
            "A atividade da família nos últimos pregões sincronizados "
            "da fonte b3-api-trades (trades.db) — Σ Vol. R$ (eixo "
            "esq., ÁREA ESCALONADA — o total do pregão vale o pregão "
            "inteiro) e o Último dos instrumentos mais negociados da "
            "última sessão (eixo dir.). Linhas quebradas = sem "
            "negócio no pregão.")
        if _fut:
            # [v2.2.2.1] U-C — the stock-future page's own read: the
            # per-contract volume COLUMNS (no Σ da família on this page)
            desc = (
                "A atividade da família nos últimos pregões sincronizados "
                "da fonte b3-api-trades (trades.db) — o Vol. R$ de cada "
                "contrato do top-3 (eixo esq., COLUNAS com o preenchimento "
                "translúcido da própria cor de cada linha) e o Último dos "
                "contratos mais negociados da última sessão (eixo dir. — "
                "cada linha rotulada com o MÊS de vencimento do contrato, "
                "ex. ago/26 = letra Q + 26). Linhas quebradas = sem "
                "negócio no pregão.")
        return {
            "type": "chart",
            "title": "Evolução por pregão",
            "description": desc,
            "chart_data": {
                "type": "line",
                "data": {"labels": labels, "datasets": datasets},
                },
        }

    def _subscriptions_for(self, ticker: str,
                           trades: dict[str, dict] | None = None
                           ) -> list[list[Any]]:
        """[v2.2.1.2] THE HARDENED READ (the user's report: BBDC4's
        Histórico vanished while AZEV4's shows — "this no longer shows
        at the company table for that company, but it shows in other
        companies, investigate"): the WHERE is unchanged (the ticker
        LIKE rides the issuer root) but TWO fences and ONE fallback now
        own it:
          · THE ISSUER-ROOT POST-FENCE (openai — a PETRAB1-style
            sibling ticker must not ride the root LIKE);
          · THE ISIN-FAMILY FALLBACK — when the ticker path answers
            NOTHING, the events keyed by their ISIN family answer
            instead (`isin_code LIKE 'BR'||root||'%'`: the class ISINs
            carry BR+root — BRBBDCACNOR3 reads BBDC's ON share). A
            re-sync that re-keys or re-names the event tickers can no
            longer hide the company's own history.
        Período de negociação ('04/05/2026 a 28/05/2026') splits into
        Início/Fim and the ISIN emitido wears the type palette; the
        31/12/9999 sentinel reads the honest '—'.

        [v2.2.1.16] THE THEORETICAL READ (the roadmap's rights item) —
        every row gains FOUR columns: TERP = (P + r·S)/(1+r) and the
        theoretical V_right = (P − S)/(1+r) with P = the event class's
        own cotahist à-vista close (a REFERENCE read — fechamento EOD,
        labeled as such, never live), r = percentage/100, S =
        price_unit; the Prazo countdown (subscription_date − hoje; the
        '9999-12-31' sentinel reads '—'; a negative answer reads
        'encerrado'); and the Arbitragem — the right's own market
        Último (trades.db, the class + 'D' direito symbol) against the
        theoretical value, '—' when either leg is missing. The caller's
        trades dict (the rights bucket's own daily read) rides in; the
        direito tickers it misses get their own one-shot read."""
        root = _root_of(ticker)
        try:
            from data_sources.b3.dividends.catalog import connect as _div_connect
        except Exception:
            return []
        try:
            conn = _div_connect(read_only=True)
        except Exception:
            return []
        try:
            rows = conn.execute(
                "SELECT DISTINCT ticker, approved_on, last_date_prior,"
                " percentage, price_unit, subscription_date,"
                " trading_period, asset_issued, isin_code"
                " FROM subscriptions"
                " WHERE ticker LIKE ? OR ticker = ?"
                " ORDER BY approved_on DESC,"  # [1.0.0.44] COALESCE OUT — PG's
                " ticker, asset_issued",  # DISTINCT rule (NULLs land last on DESC in both)
                (root + "%", ticker),
            ).fetchall()
        except Exception:
            rows = []
        # [v2.2.1.2] the issuer-root post-fence (PETRAB1 never rides
        # PETR) — a row whose event ticker belongs to another issuer is
        # discovery noise, never the company's event.
        rows = [r for r in rows
                if _norm_root(str(r[0] or "")) == root
                or str(r[0] or "").strip().upper() == ticker.strip().upper()]
        if not rows:
            # the ISIN-family fallback (see the docstring) — events
            # keyed by their class ISINs (BR + root …) still answer.
            # [v2.2.1.4] THE ISIN-SHAPE FENCE (openai #9A / deepseek
            # Part B 9): 'BR'||root||'%' is a PREFIX discovery, not an
            # issuer identity check — a sibling issuer (or a fixture
            # impostor) whose isin merely SHARES the prefix could ride
            # the page as this company's event. The fence: the row's
            # own isin_code must be a WELL-FORMED B3 ISIN of exactly
            # this issuer family — 12 chars, BR + root + a type
            # segment (letters) + a digit check char. A re-keyed event
            # (the ticker column carries junk — the user's BBDC case)
            # answers because its ISIN is well-formed; a sibling's
            # truncated/prefix-sharing junk never does.
            # [v2.2.1.5] THE ISSUER-IDENTITY FENCE (openai 5.1 — the
            # shape fence is a malformed-data filter, not an identity
            # one: a genuine sibling whose root EXTENDS this issuer's
            # root — PETRAB beside PETR — passes every shape test; the
            # B3 ISIN layout cannot tell the two families apart by
            # form alone): the instruments CATALOG is the authority —
            # the family's own tickers' ISINs form the exact accept
            # set. A sibling's ISIN is never in it (its root differs,
            # the catalog lists it under its OWN family). A missing
            # catalog degrades to the shape fence (fail-open, the
            # re-keyed-event case still answers).
            # [v2.2.1.6] openai 6.2 — THE THREE CATALOG STATES (the
            # old `_shape_ok = bool(fam_isins)` fail-opened on MORE
            # than a missing catalog: a readable catalog whose family
            # row set came back EMPTY also degraded to shape, letting
            # a well-formed sibling ISIN through on a live catalog).
            # The states now: (1) catalog UNREADABLE → the shape
            # fence (the documented fail-open — the re-keyed BBDC
            # case still answers); (2) readable + family ISINs →
            # exact membership; (3) readable but the family ABSENT
            # from a populated catalog → NO ISIN-based acceptance
            # (a real catalog lists every listed issuer — an event
            # ISIN outside the family set is not this family's).
            fam_isins: set[str] = set()
            catalog_ok = False
            try:
                from data_sources.b3.api.catalog import (
                    connect as _ins_connect,
                )
                ic = _ins_connect("instruments", read_only=True)
                try:
                    for r in ic.execute(
                        "SELECT TckrSymb, isin FROM instruments"
                        " WHERE isin IS NOT NULL AND TRIM(isin) != ''"
                    ).fetchall():
                        tk = str(r[0] or "").strip().upper()
                        v = str(r[1] or "").strip().upper()
                        if (len(v) == 12 and v.startswith("BR" + root)
                                and _norm_root(tk) == root):
                            fam_isins.add(v)
                    catalog_ok = True
                finally:
                    try:
                        ic.close()
                    except Exception:
                        pass
            except Exception:
                fam_isins = set()
            try:
                rows = conn.execute(
                    "SELECT DISTINCT ticker, approved_on, last_date_prior,"
                    " percentage, price_unit, subscription_date,"
                    " trading_period, asset_issued, isin_code"
                    " FROM subscriptions"
                    " WHERE isin_code LIKE ?"
                    " ORDER BY approved_on DESC,"
                    " ticker, asset_issued",
                    ("BR" + root + "%",),
                ).fetchall()
            except Exception:
                rows = []
            def _isin_family(isin: str) -> bool:
                """A well-formed B3 ISIN of THIS issuer's family: 12
                chars · BR + root + <type letters> + <check digit>."""
                v = str(isin or "").strip().upper()
                if len(v) != 12 or not v.startswith("BR" + root):
                    return False
                rest = v[2 + len(root):]          # type + check digit
                return (len(rest) >= 2
                        and rest[:-1].isalpha() and rest[-1].isdigit())
            def _isin_own(isin: str) -> bool:
                """The EXACT identity read: the catalog says this ISIN
                belongs to the family (the accept set above)."""
                return str(isin or "").strip().upper() in fam_isins
            # the state machine: shape ONLY when the catalog itself
            # could not be read (state 1) — a readable catalog is the
            # authority for states 2/3 (exact membership; state 3's
            # empty set answers False for every ISIN).
            _shape_ok = not catalog_ok
            rows = [r for r in rows
                    if _norm_root(str(r[0] or "")) == root
                    or str(r[0] or "").strip().upper() == ticker.strip().upper()
                    or (_isin_own(r[8]) if not _shape_ok
                        else _isin_family(r[8]))]
        try:
            conn.close()
        except Exception:
            pass
        # [v2.2.1.16] THE THEORETICAL READ'S OWN LEGS — the class
        # closes (cotahist à-vista, the EOD reference P) and the direito
        # market Últimos (trades.db — the class + 'D' symbol the house's
        # own D/E strip vocabulary names): both one-shot reads over the
        # rows the dividends read already answered; every missing leg
        # reads the honest '—' downstream (a missing cotahist, a right
        # that never traded).
        cls_tks = sorted({str(r[0] or "").strip().upper()
                          for r in rows if r and r[0]})
        spot = _spot_closes(cls_tks)
        rt = dict(trades or {})
        right_tks = [t + "D" for t in cls_tks]
        misses = [t for t in right_tks if t not in rt]
        if misses:
            rt.update(_trades_latest(misses))
        out = []
        for r in rows:
            pct = r[3]
            pct_br = _fmt_num(pct, decimals=2) + "%" if pct is not None else "—"
            # '04/05/2026 a 28/05/2026' (the B3 read) or an ISO pair
            # ('2026-08-06 a 2026-09-01' — a fixture/sync variant)
            # → (início, fim); the 9999 sentinel reads '—'
            period = str(r[6] or "")
            bits = [p.strip() for p in period.split(" a ")] \
                if " a " in period else [period.strip(), ""]
            per_s = _iso2br(bits[0]) if bits[0] else "—"
            per_e = _iso2br(bits[1]) if len(bits) > 1 and bits[1] else "—"
            if per_s in _NO_DATE:
                per_s = "—"
            if per_e in _NO_DATE:
                per_e = "—"
            # [v2.2.1.16] TERP/V_right — P = the event class's own last
            # à-vista close (the EOD reference), r = percentage/100,
            # S = price_unit; the honest '—' when any leg is missing
            # (a class the cotahist never answered, a null percentage
            # or preço/sub).
            cls = str(r[0] or "").strip().upper()
            P = _spot_close(spot, cls)
            # r = the proportion as a FRACTION (percentage/100 — the
            # subscriptions column carries the % that subscribes: 20 = 20%)
            _pct = _br_float(pct)
            r_pct = (_pct / 100.0) if _pct is not None else None
            S = _br_float(r[4])
            terp = v_right = None
            if P is not None and r_pct is not None and S is not None \
                    and (1.0 + r_pct) != 0.0:
                terp = (P + r_pct * S) / (1.0 + r_pct)
                v_right = (P - S) / (1.0 + r_pct)
            # the prazo countdown — subscription_date − hoje (the
            # 9999 sentinel reads '—'; a negative answer reads
            # 'encerrado')
            days = _days_until(r[5])
            if days is None:
                prazo = "—"
            elif days < 0:
                prazo = "encerrado"
            else:
                prazo = str(days)
            # the arbitrage — the right's own market Último (the class
            # + 'D' direito symbol) against the theoretical V_right;
            # the honest '—' when either leg is missing or the
            # theoretical is non-positive (a % over a non-positive
            # teórico is a lie)
            mkt = (rt.get(cls + "D") or {}).get("last")
            arb_txt = "—"
            arb_tip = ("O Último do direito no mercado (trades.db) contra "
                       "o valor teórico — '—' quando o direito não negociou "
                       "ou o teórico não responde.")
            if v_right is not None and v_right > 0 and mkt is not None:
                dev = (mkt - v_right) / v_right * 100.0
                arb_txt = _fmt_num(dev, decimals=2) + "%"
                arb_tip = ("O Último do direito no mercado ("
                           + _fmt_num(mkt, decimals=2)
                           + ", trades.db) contra o teórico de "
                           + _fmt_num(v_right, decimals=2)
                           + " — o desvio percentual; positivo = o mercado "
                             "cobra acima do teórico, negativo = abaixo.")
            elif mkt is not None and v_right is not None:
                arb_tip = ("O Último do direito no mercado ("
                           + _fmt_num(mkt, decimals=2)
                           + ", trades.db) existe mas o teórico ("
                           + _fmt_num(v_right, decimals=2)
                           + ") não é positivo — o desvio percentual "
                             "não é honesto, lê '—'.")
            out.append([
                # [v2.2.1.2] the Classe wears its OWN suffix palette when
                # known (AZEV3 = ON hue, AZEV11 = unit hue — else the
                # neutral text), and the ISIN emitido the type palette.
                _pill(str(r[0] or "—"),
                      _suffix_color(str(r[0] or "")),
                      "A classe do evento (ON/PN/UNIT — a paleta por "
                      "sufixo pinta quando é conhecido)."),
                _iso2br(r[1]),
                _iso2br(r[2]),
                pct_br,
                _money_br(r[4]),
                _iso2br(r[5]),
                per_s,
                per_e,
                _pill(str(r[7] or "—"),
                      _isin_color(r[7]),
                      "O código do ativo emitido (a paleta por tipo pinta "
                      "quando o código carrega um tipo conhecido)."),
                # [v2.2.1.16] the theoretical reads — every one a
                # REFERÊNCIA (fechamento) read, labeled as such (never
                # live)
                ({"text": _fmt_num(terp, decimals=2),
                  "tooltip": "TERP = (P + r·S)/(1+r) com P = o "
                             "FECHAMENTO à vista da classe (cotahist — "
                             "referência, EOD), r = a proporção/100 e "
                             "S = o preço de subscrição — o preço teórico "
                             "ex-direitos ('—' quando qualquer perna "
                             "falta)."}
                 if terp is not None else "—"),
                ({"text": _fmt_num(v_right, decimals=2),
                  "tooltip": "V_right = (P − S)/(1+r) — o valor teórico "
                             "do direito (P = o FECHAMENTO à vista da "
                             "classe, cotahist — referência, EOD; "
                             "'—' quando qualquer perna falta; negativo "
                             "= o exercício está fora do dinheiro)."}
                 if v_right is not None else "—"),
                ({"text": prazo,
                  "tooltip": "Prazo final − hoje — a contagem regressiva "
                             "para exercer/subscrever ('—' sem prazo; "
                             "'encerrado' = o prazo passou)."}),
                ({"text": arb_txt,
                  "tooltip": arb_tip}),
            ])
        return out

    # the registry's bound methods (register("extra:<sub>", …))
    def stock_futures(self, ticker: str) -> dict[str, Any]:
        return self._subtab(ticker, "stock_futures")

    def receipts(self, ticker: str) -> dict[str, Any]:
        return self._subtab(ticker, "receipts")

    def rights(self, ticker: str) -> dict[str, Any]:
        return self._subtab(ticker, "rights")

    def warrants(self, ticker: str) -> dict[str, Any]:
        return self._subtab(ticker, "warrants")

    def block_trading(self, ticker: str) -> dict[str, Any]:
        return self._subtab(ticker, "block_trading")

    # ── [v2.2.1.3] THE TWO NON-CATALOG SUBTABS (the user's ask:
    #    "Termo uses derivatives.db — the same source the Opções tab
    #    reads; After Hours uses after_hours.db — the after-market
    #    session's negócios"). They are NOT instruments-catalog buckets
    #    (a termo symbol PETR4T never rides InstrumentsConsolidated),
    #    so they own dedicated methods instead of _subtab()'s catalog
    #    scan — every read is fail-open (a missing/locked DB answers
    #    the honest empty, never a crash).

    def termo(self, ticker: str) -> dict[str, Any]:
        """🧮 Termo — the company's EQUITY FORWARD book (derivatives.db).

        The termo de ações contracts live in the B3 API's
        DerivativesOpenPosition file (segment 'EQUITY FORWARD'; the
        symbol is the share class + 'T' — PETR4T is PETR4's forward).
        The same DB the Opções tab's positions read owns; the term
        skill's own forward_positions() reads the same table. The
        read: the latest session's open contracts per class + the
        recent sessions' history (contratos em aberto · quantidade ·
        valor financeiro · preço a termo por ação = FwdPric ÷
        CurQty)."""
        tk = (ticker or "").strip().upper()
        root = _root_of(tk)
        # [v2.2.1.11] THE PAGE'S OWN CLASS (the user's rule: "on AXIA3
        # just display info for AXIA3T for the tables and charts, you
        # added extra charts for non AXIA3 like AXIA7T data") — the
        # whole page (snapshot · history · charts · KPIs) reads the
        # page's own class symbol only; a sibling class's termo
        # (AXIA7T) is AXIA7's page's data.
        page_t = tk + "T" if tk[-1:].isdigit() else None
        kpis: list[dict[str, Any]] = []
        sections: list[dict[str, Any]] = []
        rows_by_sym: dict[str, list[dict[str, Any]]] = {}
        db_note = ("Fonte derivatives.db (B3 API — "
                   "DerivativesOpenPosition, segmento EQUITY FORWARD); "
                   "a mesma fonte de posições que a aba Opções lê.")
        try:
            from data_sources.b3.api.catalog import \
                connect as _fwd_connect
            conn = _fwd_connect("derivatives", read_only=True)
        except Exception:
            conn = None
        try:
            if conn is not None:
                # the ownership fence — Asst carries the issuer ROOT
                # (PETR); a TckrSymb LIKE alone would let a foreign
                # root's drift ride the page (the discovery-then-fence
                # contract every Extra read owns).
                for r in conn.execute(
                    "SELECT TckrSymb, Asst, RptDt, OpnIntrst, CurQty,"
                    " FwdPric, SgmtNm FROM derivatives"
                    " WHERE (SgmtNm = 'EQUITY FORWARD' OR SgmtNm = 'FORWARD')"
                    " AND (Asst = ? OR TckrSymb LIKE ?)"
                    # [v2.2.1.4] the deterministic same-day tie-break —
                    # the largest open interest wins (openai #4: two
                    # same (symbol, RptDt) rows were non-deterministic).
                    " ORDER BY RptDt DESC, TckrSymb, OpnIntrst DESC",
                    (root, root + "%"),
                ).fetchall():
                    sym = str(r[0] or "").strip().upper()
                    asst = str(r[1] or "").strip().upper()
                    # the fence: the Asst answers the root, or the
                    # symbol itself is root+class+T
                    if asst and asst != root:
                        continue
                    if not sym.startswith(root):
                        continue
                    # [v2.2.1.5] THE T-SHAPE FENCE (openai 3.2) and
                    # [v2.2.1.11] THE OWN-CLASS FENCE (the user's rule)
                    # — the one symbol this page owns is the page's
                    # ticker + T (AXIA3T on the AXIA3 page); a sibling
                    # class's forward (AXIA7T) never rides the read.
                    if page_t is None or sym != page_t:
                        continue
                    if not _is_termo_symbol(sym):
                        continue
                    qty = _br_float(r[4]) or 0.0
                    val = _br_float(r[5])
                    rows_by_sym.setdefault(sym, []).append({
                        "sym": sym,
                        # [v2.2.1.11] openai 2 — RptDt NORMALIZED to the
                        # 10-char date ON BUILD (the derivatives source
                        # can carry full timestamps — '2026-11-28T00:00:
                        # 00' — which broke the cotahist spot join and
                        # the renderer's ISO date axis): the same
                        # normalized key now rides the dedup, the spot
                        # join, the KPI and the chart labels.
                        "d": str(r[2] or "")[:10],
                        "oi": _br_float(r[3]) or 0.0,
                        "qty": qty,
                        "val": val,
                        "per": ((val / qty) if (val is not None
                                and qty > 0) else None),
                        # [v2.2.1.10] the termo's OWN SgmtNm (the
                        # snapshot table's Segmento column — the user's
                        # ask rides the same vocabulary the tickers
                        # twin carries).
                        "sgmt": str(r[6] or "").strip() or "—",
                    })
        except Exception:
            rows_by_sym = {}
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        # [v2.2.1.5] THE (symbol × session) DEDUP (openai 3.3 — the
        # source table has NO primary key, so a duplicate (sym, RptDt)
        # row made the badge's count disagree with the rendered rows
        # and double-counted the history/chart sums): one row per
        # (symbol, session) — the largest OI wins.
        # [v2.2.1.6] openai 6.3 — a TIE ON OI IS DETERMINISTIC NOW: the
        # old `r["oi"] > cur[0]` kept whichever row SQLite happened
        # to return first (the SQL's own OpnIntrst DESC ordering stops
        # at the tie); the reducer compares the (oi, qty, valor)
        # tuple — a full tie is two identical rows and either wins.
        deduped: dict[str, list[dict[str, Any]]] = {}
        for sym, lst in rows_by_sym.items():
            best: dict[tuple, tuple] = {}
            for r in lst:
                # [v2.2.1.12] openai 6 — the ONE shared (OI, qtd, valor)
                # reducer (the market table + the market chart ride the
                # same helpers — never three drift-prone copies).
                _keep_ranked(best, (sym, r["d"]),
                             _termo_rank(r["oi"], r["qty"], r["val"]), r)
            deduped[sym] = [best[k][1] for k in best]
            deduped[sym].sort(key=lambda r: r["d"], reverse=True)
        rows_by_sym = deduped
        if not rows_by_sym:
            # [1.0.0.25] the widget row left the page (the user's own
            # verdict — the KPI restated the empty state the table's
            # own note already owns); the honest empty table stays.
            return {"ticker": tk, "status": "ok", "kpis": [],
                    "sections": [table_section(
                        "Termo (posições em aberto)",
                        ["Termo", "Classe", "Pregão", "Contratos (qtd)",
                         "Qtd (ações)", "Valor (R$)", "Preço/ação"],
                        [], sortable=True,
                        note="Nenhum contrato a termo (EQUITY FORWARD) "
                             "em aberto para a classe " + (page_t or tk)
                             + " — o termo de ações é roteado ao Balcão "
                             "Organizado e a posição aparece aqui quando "
                             "houver. " + db_note)]}
        # the LATEST session per symbol (the snapshot table)
        latest_by_sym = {s: v[0] for s, v in rows_by_sym.items()}
        latest_dates = sorted({r["d"] for r in latest_by_sym.values()},
                              reverse=True)
        latest = latest_dates[0] if latest_dates else ""
        # [v2.2.1.10] THE CLASS VOCABULARY (the user's v2.2.1.10 ask —
        # the company page's own termo table now carries the
        # Segmento/Categoria/Mercado columns like the Tickers twin):
        # the CLASS's instruments row (PETR4T reads PETR4's
        # SctyCtgyNm/MktNm — a termo symbol never rides the catalog,
        # its class does).
        cls_vocab: dict[str, dict[str, str]] = {}
        try:
            for r in (self._rows_for_root(root)[0]):
                sym = str(r.get("TckrSymb") or "").strip().upper()
                if sym and sym not in cls_vocab:
                    cls_vocab[sym] = {
                        "ctgy": str(r.get("SctyCtgyNm") or "").strip(),
                        "mkt": str(r.get("MktNm") or "").strip(),
                    }
        except Exception:
            cls_vocab = {}
        # [v2.2.1.10] THE SPOT SERIES (the user's uploaded termo.png /
        # termo 2.png — the Cotação line): cotahist.db's daily closes
        # (market_type 10 — à vista) for every class the company's
        # termos reference, over the window the derivatives history
        # spans. A missing cotahist degrades to no Cotação line (the
        # Ações/PM/Contratos charts still render).
        spot_by_cls: dict[str, dict[str, float]] = {}
        try:
            from data_sources.b3.cotahist.catalog import \
                connect as _cot_connect
            cot = _cot_connect(read_only=True)
            try:
                syms = sorted({(s[:-1] if s.endswith("T") else s)
                               for s in rows_by_sym})
                if syms:
                    for row in cot.execute(
                        # [1.0.0.29] THE UNIVERSE GUARDS (_spot_closes'
                        # own fix, applied to the twin read): the
                        # DIR/REC exclusion + close>0 + the
                        # deterministic same-day tie-break — a
                        # subscription-window stub (R$ 0,40–0,60) must
                        # never own the Cotação line.
                        "SELECT symbol, refdate, close FROM cotahist"
                        " WHERE market_type = 10"
                        "   AND close IS NOT NULL AND close > 0"
                        "   AND (spec_code IS NULL OR"
                        "        UPPER(TRIM(spec_code))"
                        "        NOT LIKE 'DIR/REC%')"
                        "   AND symbol IN ("
                        + ",".join("?" * len(syms)) + ")"
                        " ORDER BY symbol, refdate, volume",
                        syms).fetchall():
                        d = str(row[1] or "")[:10]
                        if d and row[2] is not None:
                            spot_by_cls.setdefault(
                                str(row[0] or "").upper(), {}
                            )[d] = float(row[2])
            finally:
                cot.close()
        except Exception:
            spot_by_cls = {}
        # [1.0.0.25] THE WIDGETS ARE GONE (the user's own verdict on the
        # single-tab page — "the widgets are useless as there is just
        # one tab, delete them"): the own-class fence means the page
        # carries ONE termo symbol, so the KPI row restated the one
        # table row's own numbers five ways. The page renders
        # table-first now (the snapshot table, the user's two chart
        # pairs, the market-size régua, the Histórico); the premium
        # the PM ÷ Cotação KPI used to carry lives in the chart's own
        # read — the vão between the PM (vermelho) and the Cotação
        # (azul) lines of "Ações × Cotação × PM" IS the premium over
        # the spot.
        kpis: list[dict[str, Any]] = []
        snap_rows = []
        for sym in sorted(latest_by_sym):
            r = latest_by_sym[sym]
            cls = sym[:-1] if sym.endswith("T") else sym
            cv = cls_vocab.get(cls) or {}
            ctgy = cv.get("ctgy") or "—"
            mkt = cv.get("mkt") or "—"
            sgmt = r.get("sgmt") or "—"
            snap_rows.append([
                # [v2.2.1.9] ONE hue for every termo ticker (the user's
                # rule: "all termo tickers have the same color, doesnt
                # matter if its 3 or 4 or whatever, if it ends with T
                # its termo") — the T global rule, not the issuer root.
                _pill(sym, _TERMO_COLOR,
                      "O contrato a termo da classe " + cls +
                      " — toda a família do termo partilha a mesma cor "
                      "(a regra do T)."),
                _pill(cls, _suffix_color(cls),
                      "A classe-objeto (ON/PN/UNIT — a paleta por sufixo "
                      "pinta quando é conhecida)."),
                # [v2.2.1.10] the vocabulary columns — the termo's own
                # SgmtNm + the class's Categoria/Mercado (the same
                # trio the Tickers-Extra termo table carries).
                _pill(sgmt, _sgmt_color(sgmt),
                      "SgmtNm — o segmento do próprio termo (EQUITY "
                      "FORWARD / FORWARD)."),
                _pill(ctgy, _ctgy_color(ctgy),
                      "SctyCtgyNm — a categoria da classe-objeto (o "
                      "vocabulário de categorias da B3 pinta o valor)."),
                _pill(mkt, _mkt_color(mkt),
                      "MktNm — o mercado da classe-objeto (o vocabulário "
                      "de mercados da B3 pinta o valor)."),
                {"text": _iso2br(r["d"]),
                 "tooltip": "O pregão da leitura (RptDt)."},
                _fmt_num(r["oi"], decimals=0),
                _fmt_num(r["qty"], decimals=0),
                _fmt_num(r["val"], decimals=2),
                (_fmt_num(r["per"], decimals=2)
                 if r["per"] is not None else "—"),
            ])
        sections.append(table_section(
            "Posições em aberto — último pregão",
            ["Termo", "Classe", "Segmento", "Categoria", "Mercado",
             "Pregão", "Contratos (qtd)", "Qtd (ações)", "Valor (R$)",
             "Preço/ação"],
            snap_rows, sortable=True,
            note="A posição a termo em aberto da classe da página ("
            + (page_t or tk) + ") no último pregão sincronizado ("
            + _iso2br(latest) + "). " + db_note))
        # the HISTORY — every (symbol × session), newest first
        hist_pairs: list[tuple[str, list[Any]]] = []
        for sym in sorted(rows_by_sym):
            for r in rows_by_sym[sym]:
                hist_pairs.append((r["d"], [
                    # [v2.2.1.9] the T rule here too — one hue for
                    # every termo ticker on the history table.
                    _pill(sym, _TERMO_COLOR,
                          "O contrato a termo — toda a família do termo "
                          "partilha a mesma cor (a regra do T)."),
                    {"text": _iso2br(r["d"]),
                     "tooltip": "O pregão da leitura (RptDt)."},
                    _fmt_num(r["oi"], decimals=0),
                    _fmt_num(r["qty"], decimals=0),
                    _fmt_num(r["val"], decimals=2),
                    (_fmt_num(r["per"], decimals=2)
                     if r["per"] is not None else "—"),
                ]))
        # [1.0.0.25] THE SORT RIDES THE RAW ISO DATE (the user's report:
        # "Histórico por pregão table is sorted by pregão oldest to
        # newer — i want newer to oldest"): the old key was the PT-BR
        # CELL STRING ("DD/MM/YYYY"), whose lexicographic order sorts by
        # DAY-OF-MONTH first — "31/12/2026" rode above "02/01/2027" and
        # the months interleaved. The pairs carry the ISO date; the
        # sort descends on it — the true newest-first.
        hist_pairs.sort(key=lambda pair: pair[0], reverse=True)
        hist_rows: list[list[Any]] = [row for _d, row in hist_pairs]
        # [v2.2.1.12] THE CHARTS FIRST (the user's ask: "move charts
        # AXIA3T — Ações × Cotação × PM and AXIA3T — Contratos × Ratio
        # before the table Histórico por pregão") — the per-class pair
        # renders right under the snapshot table; the Histórico rides
        # after the charts.
        hist_section = table_section(
            "Histórico por pregão",
            ["Termo", "Pregão", "Contratos (qtd)", "Qtd (ações)",
             "Valor (R$)", "Preço/ação"],
            hist_rows, sortable=True,
            note="Cada pregão sincronizado da posição a termo — os "
                 "contratos em aberto, a quantidade, o valor financeiro "
                 "e o preço por ação de cada classe. " + db_note)
        # [v2.2.1.10] THE USER'S TERM CHARTS (the two uploaded images —
        # termo.png: Ações (gray, eixo esq.) × Cotação (azul) × PM
        # (vermelho), ambos no eixo dir.; termo 2.png: Contratos (área
        # amarela) × Ratio (verde)) — one PAIR per class symbol,
        # straight off the SAME deduplicated history the Histórico
        # table renders. The old Σ OI × Σ Valor evolution chart is
        # retired (its numbers live in the KPIs and the history table;
        # the user's two charts take its place).
        for sym in sorted(rows_by_sym):
            cls = sym[:-1] if sym.endswith("T") else sym
            hist = sorted(rows_by_sym[sym], key=lambda r: r["d"])
            if len(hist) < 2:
                continue
            dates = [r["d"] for r in hist]
            spot = spot_by_cls.get(cls) or {}
            # CHART A — Ações (eixo esq.) × Cotação + PM (eixo dir.)
            # [1.0.0.19] AÇÕES AS BARS (the user's ask: "make ações
            # (qtd) bar instead of line — pay attention to not
            # obfuscate lines pm and cotação"): the quantity rides the
            # SAME gray family as a BAR now, semi-transparent (alpha
            # ~0.55 — #a6a6a68c) so the price lines stay unmistakably
            # readable; the dual-axis semantics stay untouched (qtd no
            # eixo esq., R$ no dir.). Chart.js draws the LOWEST
            # `order` LAST (on top) — the 1.0.0.13 draw-order
            # contract the Contratos × Ratio twin pinned: the lines
            # own the lower orders (Cotação 0 · PM 1), the bar the
            # higher (4), so the bars paint BEHIND the lines.
            if any(r.get("per") is not None for r in hist):
                _ds: list[dict[str, Any]] = [{
                    "label": "Ações (qtd)",
                    "type": "bar",
                    "data": [r.get("qty") for r in hist],
                    "borderColor": "#a6a6a6",
                    "backgroundColor": "#a6a6a68c",
                    "borderWidth": 1, "yAxisID": "y", "order": 4,
                }, {
                    "label": "PM (R$)",
                    "data": [r.get("per") for r in hist],
                    "borderColor": "#c00000", "borderWidth": 2,
                    "pointRadius": 0, "tension": 0.25,
                    "fill": False, "yAxisID": "y1", "order": 1,
                }]
                # the Cotação line only when cotahist actually owns
                # the class's closes (a missing source never paints a
                # flat dead legend entry)
                if any(d in spot for d in dates):
                    _ds.append({
                        "label": "Cotação (R$)",
                        "data": [spot.get(d) for d in dates],
                        "borderColor": "#4472c4", "borderWidth": 2,
                        "pointRadius": 0, "tension": 0.25,
                        "fill": False, "yAxisID": "y1", "order": 0,
                    })
                sections.append({
                    "type": "chart",
                    # [1.0.0.14] THE TICKER LEFT THE TITLE (the user's
                    # consistency ask: "also remove PETR4T — ") — the
                    # page header already names the company; the class
                    # symbol rides the DESCRIPTION instead (a second
                    # T class would render two same-titled sections
                    # otherwise).
                    "title": "Ações × Cotação × PM",
                    "description": (
                        f"A posição a termo da classe {sym} em cada "
                        "pregão "
                        "sincronizado: a quantidade de ações (CurQty — "
                        "barras cinzas, eixo esq.) contra o preço a "
                        "termo (PM = FwdPric ÷ CurQty) e a cotação à "
                        "vista da classe "
                        "(cotahist.db, mercado à vista), ambas no eixo "
                        "dir. — o vão entre o PM e a cotação é o custo "
                        "de carregamento embutido no termo."),
                    "chart_data": {"type": "line",
                                   "data": {"labels": dates,
                                            "datasets": _ds}},
                })
            # CHART B — Contratos (barras) × Razão (ações ÷ contratos)
            # [1.0.0.17] THE RATIO BECOMES THE QNT (the user's ask: the
            # price-ratio line — PM ÷ Cotação × 10 mil, v2.2.1.11's own
            # strictly-positive guard — makes room for the QNT RATIO:
            # how many shares each open contract carries, CurQty ÷
            # OpnIntrst per session). The Paridade (10.000) reference
            # line retired with it (10.000 only meant parity of the
            # price-ratio — it says nothing about a quantity). The
            # premium's own home is the chart's own read ([1.0.0.25]
            # the PM ÷ Cotação KPI left with the widget row — the vão
            # between the twin chart's PM and Cotação lines).
            # Strictly positive sides only, the family's guard: a
            # missing or non-positive OI or qty answers None (a gap).
            qnt_ratio: list[float | None] = []
            for r in hist:
                oi = r.get("oi")
                qty = r.get("qty")
                qnt_ratio.append((round(qty / oi, 2)
                                  if (qty is not None and qty > 0
                                      and oi is not None and oi > 0)
                                  else None))
            if any(v is not None for v in qnt_ratio):
                sections.append({
                    "type": "chart",
                    # [1.0.0.14] same rename — the class symbol rides
                    # the description, the title stays the chart's own
                    # name (the user's ask).
                    "title": "Contratos × Ratio",
                    "description": (
                        f"Os contratos a termo em aberto da classe {sym} "
                        "(OpnIntrst — "
                        "barras amarelas, eixo esq.) contra a RAZÃO — "
                        "ações ÷ contratos (linha verde, "
                        "eixo dir. — a quantidade de ações (CurQty) ÷ os "
                        "contratos em aberto (OpnIntrst) de cada pregão: "
                        "quantas ações cada contrato a termo carrega). "
                        "O prêmio PM ÷ Cotação lê-se no vão entre as "
                        "linhas PM e Cotação do gráfico gêmeo."
                    ),
                    "chart_data": {"type": "line",
                        "data": {"labels": dates, "datasets": [
                            # [1.0.0.13] THE DRAW ORDER FLIPPED (the
                            # user's report: "Ratio line is too light
                            # in the contrast with yellow bars"): Chart.js
                            # draws the LOWEST `order` LAST (on top) — with
                            # no order pins the bars (dataset 0) painted
                            # OVER the line, washing it out. The Ratio
                            # (order 0) paints above the bars (order 2).
                            # [1.0.0.14] THE SECOND PASS ON THE SAME
                            # REPORT ("make opacacity 100%" — the draw
                            # order alone did not read as enough contrast
                            # against the yellow): the Ratio line is now
                            # UNMISTAKABLY solid — the brighter green
                            # (#16a34a — the dark #15803d read washed
                            # against the yellow in the dark theme), a
                            # full-opacity backgroundColor (the triangle
                            # points' own fills — the translucent default
                            # was part of the "light" look), a 3px stroke
                            # (was 2.5) and radius-2 points. No alpha
                            # anywhere on the line.
                            {"type": "bar",
                             "label": "Contratos (qtd)",
                             "data": [r.get("oi") for r in hist],
                             "borderColor": "#e8c33a", "borderWidth": 1,
                             "backgroundColor": "#e8c33acc",
                             "yAxisID": "y", "order": 2},
                            # [1.0.0.19] THE VOCABULARY ROUND — the
                            # twin datasets read like the tables now:
                            # "Contratos (qtd)" (was "Contratos
                            # (OI)" — the same OpnIntrst count) and
                            # "Razão (ações ÷ contratos)" (was "Qnt
                            # (ações ÷ contratos)" — a razão, never
                            # the "qnt" of anything).
                            {"label": "Razão (ações ÷ contratos)",
                             "data": qnt_ratio,
                             "borderColor": "#16a34a",
                             "backgroundColor": "#16a34a",
                             "borderWidth": 3, "pointRadius": 2,
                             "pointStyle": "triangle", "tension": 0.25,
                             "fill": False, "yAxisID": "y1",
                             "order": 0},
                        ]}},
                })
        # [1.0.0.19] THE DERIVATIVES MARKET-SIZE CONTEXT (the user's BDI
        # pick: "o MtM diário das famílias de derivativos + as médias
        # diárias dão o 'tamanho do mercado' que falta ao lado dos seus
        # reads de posição em aberto — a régua que diz se o seu
        # termo/opção é gota ou oceano"): the market-WIDE daily
        # averages table lands between the position charts and the
        # Histórico, beside the position reads it sizes. [1.0.0.25] the
        # MtM curve's own headline (the one-line Σ Valor de mercado the
        # KPI row used to carry) left WITH the widget row — the
        # régua's own numbers (com/sem minis, per período) carry the
        # market-size context; the curve itself never owned a second
        # table and now owns no headline. ONE reader call per build;
        # the honest empty states name the fontes inside the builders.
        sections.append(derivatives_market_size_section(
            "o termo da página"))
        # the Histórico table AFTER the charts (the user's own order)
        sections.append(hist_section)
        return {"ticker": tk, "status": "ok", "kpis": kpis,
                "sections": sections}

    def after_hours(self, ticker: str) -> dict[str, Any]:
        """🌙 After Hours — the company's after-market negócios.

        after_hours.db (the B3 API's
        TradeInformationConsolidatedAfterHours — the same schema as
        the regular-session trades): the leilão de fechamento and the
        post-market session's prints, per class. The user's ask: "the
        after-market operations — closing positions etc.". The fence:
        the row's ticker is one of the company's own share classes
        (ROOT + digits — PETR3/PETR4/PETR11)."""
        tk = (ticker or "").strip().upper()
        root = _root_of(tk)
        kpis: list[dict[str, Any]] = []
        sections: list[dict[str, Any]] = []
        rows: list[dict[str, Any]] = []
        db_note = ("Fonte after_hours.db (B3 API — "
                   "TradeInformationConsolidatedAfterHours, o mesmo "
                   "esquema do trades.db — a sessão pós-pregão).")
        try:
            from data_sources.b3.api.catalog import \
                connect as _ah_connect
            conn = _ah_connect("after_hours", read_only=True)
        except Exception:
            conn = None
        try:
            if conn is not None:
                # [1.0.0.19] THE SCHEMA SNIFF — the SELECT rides the
                # shape the db actually carries (legacy OHLC vs the
                # BDI rescue's avg-only; the unconditional legacy
                # SELECT threw "no such column: LastPric" on every
                # BDI-rescued db and the read answered empty over
                # data that was there).
                _cols = _ah_read_columns(conn)
                if _cols is None:
                    _cols = ["TckrSymb", "RptDt", "TradAvrgPric",
                             "FinInstrmQty", "NtlFinVol"]
                for r in conn.execute(
                    "SELECT " + ", ".join(_cols) +
                    " FROM after_hours WHERE TckrSymb LIKE ?"
                    " ORDER BY RptDt DESC, TckrSymb",
                    (root + "%",),
                ).fetchall():
                    t = str(r[0] or "").strip().upper()
                    # [v2.2.1.11] THE OWN-TICKER FENCE (the user's
                    # rule: "again only the same ticker as the company
                    # so no place for AXIA7 in link for AXIA3") — the
                    # page reads ITS OWN ticker's after-market prints;
                    # a sibling class (AXIA7) is AXIA7's page's data,
                    # and a fraction (AXIA3F) or a termo (AXIA3T) never
                    # rides either.
                    if t != tk:
                        continue
                    # [v2.2.1.13] openai 5 — THE SESSION KEY NORMALIZED
                    # AT THE SOURCE ([:10]): a mixed-representation
                    # source (a date row AND a timestamp row for the
                    # same ticker/session) used to survive the dedup
                    # below as TWO sessions — the KPI picked one
                    # representation while the chart truncated BOTH to
                    # the same date and summed the volumes twice. Every
                    # downstream read (the dedup, the KPI's latest, the
                    # table, the chart) now shares ONE session key.
                    rows.append(_ah_row(_cols, r))
        except Exception:
            rows = []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        # [v2.2.1.11] THE (ticker × session) DEDUP — the source table
        # has no primary key, so a duplicate (TckrSymb, RptDt) row
        # would double-render a session; ONE row per session wins, the
        # largest financial volume first (NtlFinVol, TradQty as the
        # tie-break — the same deterministic-winner contract the termo
        # read's (oi, qty, valor) rule owns).
        _best: dict[str, dict[str, Any]] = {}
        for r in rows:
            cur = _best.get(r["d"])
            if cur is None or ((r["vol"] or 0.0), (r["qty"] or 0.0)) \
                    > ((cur["vol"] or 0.0), (cur["qty"] or 0.0)):
                _best[r["d"]] = r
        rows = sorted(_best.values(), key=lambda r: r["d"], reverse=True)
        # [1.0.0.28] THE CLOSING-PRICE COLUMN (the user's ask: "before
        # column preço medio, add column with preço (fechamento)") —
        # the reference EOD read the receipts page owns: the cotahist
        # à-vista close of the SAME pregão (on-or-before, the same join
        # the termo/rights pages ride), so the after-market prints read
        # against the regular session they follow. Every row rides tk
        # (the own-ticker fence above), one lookup serves them all.
        spot = _spot_closes([tk])
        if not rows:
            # [1.0.0.29] THE EMPTY TABLE WEARS THE DB'S OWN SHAPE (the
            # 1.0.0.29 interactions audit's A4): the zero-row early
            # return used to ship the full 10-column legacy header
            # unconditionally — on a BDI-rescued (avg-price-only) db
            # that painted four OHLC columns no row could ever fill,
            # exactly the permanent-'—' noise the shape logic exists
            # to avoid. The empty answer reads the same column-family
            # gate the populated table owns (best-effort: a read that
            # failed before the sniff keeps the lean six).
            try:
                _empty_ohlc = bool(_cols) and "LastPric" in _cols
            except Exception:
                _empty_ohlc = False
            _empty_cols = (["Ticker", "Pregão", "Último", "Osc.", "Mín",
                            "Máx", "Preço (fechamento)", "Preço médio",
                            "Qtd", "Vol. (R$)"] if _empty_ohlc else
                           ["Ticker", "Pregão", "Preço (fechamento)",
                            "Preço médio", "Qtd", "Vol. (R$)"])
            return {"ticker": tk, "status": "ok", "kpis": [],
                    "sections": [table_section(
                        "After Hours (negócios pós-pregão)",
                        _empty_cols, [], sortable=True,
                        note="Nenhum negócio da sessão pós-pregão para "
                             + tk + " — o after-market é um leilão de "
                             "baixa liquidez; a maioria dos tickers não "
                             "negocia. " + db_note)]}
        # [1.0.0.23] THE WIDGETS ARE GONE HERE TOO — the user's verdict
        # on the after-hours page's three pills ("widgets 没用 — 全删"):
        # the ticker count restated the own-ticker fence, the pregão and
        # the volume ride the table's own first row. The page renders
        # chart + table only, like the rest of the Extra family.
        kpis: list[dict[str, Any]] = []
        # [1.0.0.23] THE TABLE'S OWN SHAPE — the columns answer the data
        # the db really carries (the user's "check if can be found in
        # trade": the equities after-hours OHLC exists in NO source —
        # the BDI successor serves the average-price family only, and
        # the legacy file's tape is the DERIVATIVES after-market). A
        # db with no OHLC row drops the four columns (a table of
        # permanent '—' is noise, not honesty) and names the why in
        # the note; a legacy-era db keeps them (those rows answer).
        _has_ohlc = any(r.get("last") is not None
                        or r.get("osc") is not None
                        or r.get("min") is not None
                        or r.get("max") is not None
                        for r in rows)
        ah_cols = (["Ticker", "Pregão", "Último", "Osc.", "Mín",
                    "Máx", "Preço (fechamento)", "Preço médio",
                    "Qtd", "Vol. (R$)"]
                   if _has_ohlc else
                   ["Ticker", "Pregão", "Preço (fechamento)",
                    "Preço médio", "Qtd", "Vol. (R$)"])
        trows: list[list[Any]] = []
        for r in rows:
            osc_cls = ("val-pos" if (r["osc"] or 0) > 0 else
                       "val-neg" if (r["osc"] or 0) < 0 else "")
            # [1.0.0.28] the closing price, read ONCE (the cell below
            # checks None and formats the same value)
            _close = _spot_close(spot, r["tk"], r["d"])
            full = [
                _pill(r["tk"], _suffix_color(r["tk"]),
                      "A classe que negociou no after-market (a paleta "
                      "por sufixo pinta quando é conhecida)."),
                {"text": _iso2br(r["d"]),
                 "tooltip": "O pregão da leitura (RptDt)."},
                ({"text": _fmt_num(r["last"], decimals=2),
                  "price": _price_pill(r["last"]),
                  "tooltip": "O último negócio da sessão pós-pregão."}
                 if r["last"] is not None else "—"),
                ({"text": _fmt_num(r["osc"], decimals=2) + "%",
                  "cls": osc_cls,
                  "tooltip": "A oscilação da sessão pós-pregão."}
                 if r["osc"] is not None else "—"),
                _fmt_num(r["min"], decimals=2) if r["min"] is not None
                    else "—",
                _fmt_num(r["max"], decimals=2) if r["max"] is not None
                    else "—",
                # [1.0.0.28] the closing price sits BEFORE the average —
                # the regular session's reference the after-market
                # prints read against (a pregão the cotahist still
                # misses reads the last close ON-OR-BEFORE it, the
                # tooltip names the fallback)
                ({"text": _fmt_num(_close, decimals=2),
                  "tooltip": "O fechamento à vista do pregão regular "
                             "(cotahist — referência EOD); a leitura cai "
                             "no último fechamento conhecido quando o "
                             "pregão ainda não está no cotahist."}
                 if _close is not None else "—"),
                _fmt_num(r["avg"], decimals=2) if r["avg"] is not None
                    else "—",
                _fmt_num(r["qty"], decimals=0) if r["qty"] is not None
                    else "—",
                _fmt_num(r["vol"], decimals=2) if r["vol"] is not None
                    else "—",
            ]
            # the shape decides which cells ride (the OHLC family is
            # cells 2–5 — kept only when some row answers them)
            trows.append(full if _has_ohlc
                         else full[:2] + full[6:])
        # [v2.2.1.12] THE CHART FIRST (the user's ask: "make chart
        # Evolução do after-market por sessão before table Negócios da
        # sessão pós-pregão") — the table section is built here and
        # appended AFTER the chart below.
        # [1.0.0.23] the note answers the shape's own why (the OHLC
        # columns dropped name the source's own family)
        _shape_note = (
            ""
            if _has_ohlc else
            " As colunas Último · Osc. · Mín · Máx não existem nesta "
            "fonte — o sucessor BDI (ConsolidatedTradesRVAfter) serve "
            "a família de preço MÉDIO apenas; o arquivo legado "
            "(TradeInformationConsolidatedAfterHours) é a fita do "
            "after-market de DERIVATIVOS, não das ações.")
        trades_section = table_section(
            "Negócios da sessão pós-pregão",
            ah_cols,
            trows, sortable=True,
            note="Cada negócio after-market do ticker da página ("
                 + tk + ") — "
                 "o leilão de fechamento e a sessão pós-pregão (as "
                 "operações de fechamento de posição e ajuste que o "
                 "usuário nomeou). " + db_note + _shape_note)
        # [WebUI v2.2.1.4] THE EVOLUTION CHART (the user's ask on the
        # Extra page: "you didnt add charts to show evolution of those
        # extra").
        # [1.0.0.23] THE CHART, REDONE — the user's own spec ("i want
        # line with regular price and line with preço medio and bar
        # with qtd"): the volume area is GONE; the page's OWN ticker's
        # Último line + Preço médio (dashed) line read the right axis
        # and the QTD (quantidade negociada) rides as BAR COLUMNS on the
        # left axis — the same mixed shape the 📈 Stock Future page
        # owns. The title renames itself after the shape: "Evolução do
        # pós-pregão — preço × quantidade" (the vocabulary the tab
        # itself carries — pós-pregão, never the mixed "after-market").
        vol_by_date: dict[str, float] = {}
        last_by_date: dict[str, dict[str, float]] = {}
        avg_by_date: dict[str, dict[str, float]] = {}
        qty_by_date: dict[str, float] = {}
        for r in rows:
            d = str(r.get("d") or "")[:10]
            if not d:
                continue
            vol_by_date[d] = vol_by_date.get(d, 0.0) + (r.get("vol") or 0.0)
            qty_by_date[d] = qty_by_date.get(d, 0.0) + (r.get("qty") or 0.0)
            if r.get("last") is not None:
                last_by_date.setdefault(d, {})[r["tk"]] = r["last"]
            if r.get("avg") is not None:
                avg_by_date.setdefault(d, {})[r["tk"]] = r["avg"]
        dates = sorted(vol_by_date.keys())
        if len(dates) >= 2:
            # the page's OWN ticker's series (the own-ticker fence above
            # already guarantees every row rides tk — the class maps
            # collapse to one)
            labels = [_iso2br(d) for d in dates]
            datasets: list[dict[str, Any]] = []
            # [1.0.0.19] the price lines ride only when the column
            # exists in the shape (a BDI db without OHLC keeps its
            # honest médio-only chart; a legacy db keeps both).
            if last_by_date:
                datasets.append({
                    "label": f"Último — {tk}",
                    "data": [((last_by_date.get(d) or {}).get(tk))
                             for d in dates],
                    "borderColor": "#f59e0b", "borderWidth": 1.5,
                    "pointRadius": 0, "tension": 0.25, "fill": False,
                    "yAxisID": "y1",
                })
            if avg_by_date:
                datasets.append({
                    "label": f"Preço médio — {tk}",
                    "data": [((avg_by_date.get(d) or {}).get(tk))
                             for d in dates],
                    "borderColor": "#64748b", "borderWidth": 1.5,
                    "borderDash": [6, 4],
                    "pointRadius": 0, "tension": 0.25, "fill": False,
                    "yAxisID": "y1",
                })
            # the QTD bars — the traded quantity per sessão pós-pregão
            # (eixo esq.; the volume's successor on this chart, per the
            # user's own spec)
            datasets.append({
                "type": "bar",
                "label": f"Qtd (negócios) — {tk}",
                "data": [round(qty_by_date.get(d) or 0.0, 0)
                         for d in dates],
                "backgroundColor": "rgba(13,148,136,0.45)",
                "borderColor": "#0d9488", "borderWidth": 1,
                "yAxisID": "y",
            })
            sections.append({
                "type": "chart",
                "title": "Evolução do pós-pregão — preço × quantidade",
                "description": (
                    "A sessão pós-pregão do ticker da página ("
                    + tk + ") em cada pregão sincronizado "
                    "(after_hours.db) — o Último e o Preço médio do "
                    "próprio ticker (eixo dir., o médio tracejado) e a "
                    "Qtd negociada da sessão (eixo esq., COLUNAS). "
                    "Linhas quebradas = sem negócio na sessão (o "
                    "pós-pregão é um leilão de baixa liquidez); as "
                    "colunas zeradas = a sessão teve negócio sem "
                    "quantidade publicada."),
                "chart_data": {
                    "type": "line",
                    "data": {"labels": labels, "datasets": datasets},
                },
            })
        # the table AFTER the chart (the user's own order)
        sections.append(trades_section)
        return {"ticker": tk, "status": "ok", "kpis": kpis,
                "sections": sections}

    # ── [1.0.0.8] 🤝 Empréstimos — the BDI lending open positions ──────────

    def lending(self, ticker: str) -> dict[str, Any]:
        """[1.0.0.8] THE LENDING SUBTAB — 🤝 Empréstimos de ativos (the
        user's ask: "is there any available related to lending?" — the
        BDI portal's 'Empréstimos de ativos' chapter, the table
        BTBLendingOpenPosition).

        lending.db (the b3-api-lending source): the securities-lending
        OPEN POSITION per ticker per session — the borrowed/loaned
        share balance (StockBalance), the average price (AvgPric) and
        the financial balance in R$ (Balance), per Company/Type/Market.
        THE OWN-TICKER FENCE (the after_hours rule — only the page's
        OWN ticker's rows; a sibling class PETR3 is PETR3's page's
        data, never PETR4's).

        THE SUPERSET CONTRACT — the payload answers BOTH renderers the
        after_hours family owns: the FLAT ``kpis`` + ``sections`` the
        company page's generic adapter rides (the registry binding
        ``extra:lending``; validate_payload and the client renderer
        both ignore the extra keys), plus the source-sub vocabulary the
        ticker-tools renderer reads (``sub`` · ``label`` · ``rows`` ·
        ``session_br`` · ``db_missing`` · ``src_note`` · ``counts``) —
        rows carry the raw numbers (``qty`` · ``avg`` · ``val``) and
        their ``*_br`` formatted strings, one dict per session record,
        newest first.
        """
        tk = (ticker or "").strip().upper()
        kpis: list[dict[str, Any]] = []
        sections: list[dict[str, Any]] = []
        rows: list[dict[str, Any]] = []
        db_note = ("Fonte lending.db (B3 API — "
                   "BTBLendingOpenPosition, o capítulo 'Empréstimos "
                   "de ativos' do portal BDI).")
        try:
            from data_sources.b3.api.catalog import \
                connect as _lend_connect
            conn = _lend_connect("lending", read_only=True)
        except Exception:
            conn = None
        db_missing = conn is None
        try:
            if conn is not None:
                for r in conn.execute(
                    "SELECT TckrSymb, RptDt, Company, Type, Market,"
                    " StockBalance, AvgPric, Balance"
                    " FROM lending_open_positions WHERE TckrSymb = ?"
                    " ORDER BY RptDt DESC, TckrSymb", (tk,),
                ).fetchall():
                    t = str(r[0] or "").strip().upper()
                    # [1.0.0.8] THE OWN-TICKER FENCE (the after_hours
                    # own rule — "only the same ticker as the company"):
                    # the page reads ITS OWN ticker's lent balances; a
                    # sibling class (PETR3) is PETR3's page's data.
                    if t != tk:
                        continue
                    qty = _br_float(r[5])
                    avg = _br_float(r[6])
                    val = _br_float(r[7])
                    rows.append({
                        "tk": t,
                        "name": str(r[2] or "").strip() or "—",
                        # the session key normalized [:10] at the source
                        # (the mixed-representation rule every B3 read
                        # rides — a timestamp row and a date row are ONE
                        # session).
                        "d": str(r[1] or "")[:10],
                        "type": str(r[3] or "").strip() or "—",
                        "market": str(r[4] or "").strip() or "—",
                        "qty": qty, "avg": avg, "val": val,
                        "qty_br": (_fmt_num(qty, decimals=0)
                                   if qty is not None else "—"),
                        "avg_br": (_fmt_num(avg, decimals=2)
                                   if avg is not None else "—"),
                        "val_br": (_fmt_num(val, decimals=2)
                                   if val is not None else "—"),
                    })
        except Exception:
            rows = []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        # the source-sub vocabulary (the tickers renderer's own keys —
        # the company renderer reads only kpis/sections)
        src_note = db_note
        sub = "lending"
        label = "🤝 Empréstimos"
        # [1.0.0.9] the counts disclose BOTH sources up front (the
        # early empty path included — lending_balance: 0 is the honest
        # "not landed", the same disclosure the populated path ships)
        # [1.0.0.13] the tape counts left with the tape tables (the
        # user's ask: the BTBTrade/Renewals tables are gone; the counts
        # name what the payload carries, and it carries two sources).
        counts = {"lending": len(rows), "lending_balance": 0}
        if not rows:
            # [1.0.0.25] the widget row left this page too (the user's
            # own verdict — the honest empty table's own note owns the
            # empty state the card used to carry)
            return {"ticker": tk, "status": "ok",
                    "sub": sub, "label": label, "rows": [],
                    "session_br": None, "db_missing": db_missing,
                    "src_note": src_note, "counts": counts,
                    "kpis": [],
                    "sections": [table_section(
                        "Empréstimos de ativos (posições em aberto)",
                        # [1.0.0.21] the Empresa column left (the user's
                        # ask: "dont need colum Empresa" — the page header
                        # already names the company; every row is the
                        # page's own ticker)
                        ["Ticker", "Pregão", "Tipo", "Mercado",
                         "Qtd (ações)", "Preço médio", "Saldo (R$)"],
                        [], sortable=True, layout="side-by-side",
                        note="Nenhuma posição em aberto no capítulo "
                             "'Empréstimos de ativos' (BDI — "
                             "BTBLendingOpenPosition) para " + tk + " — "
                             "as posições aparecem aqui quando houver. "
                             + db_note)]}

        # [1.0.0.9] THE SECOND SOURCE — BTBLoanBalance ("Empréstimos
        # registrados"): the day's CONTRACTS (QtyCtrctsDay) and the
        # doador/tomador rate triples (DnrAvrgRate/TkrAvrgRate) — the
        # user's old LoanBalance half ("there used to be taxa as well,
        # usually in another db table"). Same lending.db, its own
        # per-date table; read defensively (the table rides only since
        # the b3-api-lending-balance source exists).
        lb_rows: list[dict[str, Any]] = []
        try:
            conn2 = _lend_connect("lending", read_only=True)
            try:
                for r in conn2.execute(
                    "SELECT RptDt, TckrSymb, Company, Market,"
                    " QtyCtrctsDay, ValCtrctsDay, DnrAvrgRate,"
                    " DnrMaxRate, TkrAvrgRate, BRLValue"
                    " FROM loan_balances WHERE TckrSymb = ?"
                    " ORDER BY RptDt DESC", (tk,),
                ).fetchall():
                    t2 = str(r[1] or "").strip().upper()
                    if t2 != tk:
                        continue
                    lb_rows.append({
                        "d": str(r[0] or "")[:10],
                        "name": str(r[2] or "").strip() or "—",
                        "market": str(r[3] or "").strip() or "—",
                        "contracts": _br_float(r[4]),
                        "value": _br_float(r[5]),
                        "dnr_rate": _br_float(r[6]),
                        "dnr_max": _br_float(r[7]),
                        "tkr_rate": _br_float(r[8]),
                        "brl": _br_float(r[9]),
                    })
            finally:
                conn2.close()
        except Exception:
            lb_rows = []
        counts["lending_balance"] = len(lb_rows)

        # the LATEST session (rows are RptDt DESC — the first row owns it)
        latest = max(r["d"] for r in rows)
        latest_rows = [r for r in rows if r["d"] == latest]
        session_br = _fmt_date(latest)
        # [1.0.0.10 → 1.0.0.11] THE TOTAL-ROW SEMANTICS — the session's
        # rows carry the three component markets (Neg. Eletrônica
        # D+0/D+1, Registro) PLUS the BDI's own Total row; the Total row
        # owns the numbers when it rides (its Balance/StockBalance are
        # the sums the BDI publishes), the component sum is the
        # no-Total fallback. [1.0.0.11] the resolution is the SHARED
        # helper now (the combined review's P2-5/P2-6: duplicate Total
        # rows double-counted here while the market pane kept the last
        # one — the two surfaces could disagree); the conflict note
        # rides the table's own footer.
        latest_components = [r for r in latest_rows
                             if _norm_market(r["market"]) != "total"]
        # the shared Total-row resolution of the LATEST session — the
        # table note's own conflict disclosure rides it (total_note)
        total_row, total_note = _resolve_lending_total(latest_rows)
        # [1.0.0.25] THE WIDGETS ARE GONE (the user's own verdict on the
        # single-tab page — "the widgets are useless as there is just
        # one tab, delete them"): the six KPI cards restated what the
        # tables below say one honest row at a time (the TOTAL row's
        # saldo/qtd, the components-weighted PM, the day's contracts
        # and taxa — the positions table and the registrations table
        # own every number). The KPI-only aggregates (the latest
        # session's PM/taxa/contratos sums) left with the row; the
        # per-session reads the table/chart own are untouched.
        kpis: list[dict[str, Any]] = []
        # [1.0.0.11] THE TABLE SHOWS ONLY THE TOTAL ROWS (the user's
        # ask: "just display the entries with column mercado = TOTAL,
        # but will need to calculate the preço médio from Neg.
        # Eletrônica D+0 - Neg. Eletrônica D+1 - Registro from preço "
        # "médio e qtd (ações) as total has -"): one row per SESSION
        # (the resolved Total row — the shared helper's deterministic
        # winner), the Preço médio cell carrying the session's own
        # components-weighted PM (the Total row's own AvgPric ships
        # empty). A session without the BDI's own Total row rides the
        # component sum with the "(soma)" marker (the honest fallback
        # the KPIs own too).
        by_date: dict[str, list[dict]] = {}
        for r in rows:
            by_date.setdefault(r["d"], []).append(r)
        trows: list[list[Any]] = []
        for d in sorted(by_date, reverse=True):
            sess = by_date[d]
            comps = [r for r in sess
                     if _norm_market(r["market"]) != "total"]
            trow, _note = _resolve_lending_total(sess)
            if trow is not None:
                mkt_cell = "TOTAL"
                qty, val = trow["qty"], trow["val"]
            else:
                mkt_cell = "TOTAL (soma)"
                qty = sum((r["qty"] or 0.0) for r in comps) or None
                val = sum((r["val"] or 0.0) for r in comps) or None
            s_pm, s_rule = _lending_pm(comps, trow)
            # [1.0.0.13] THE PM CELL NAMES ITS OWN RULE (openai's
            # 1.0.0.12 P3: the historical table discarded _s_rule — a
            # table that can MIX complete and incomplete sessions
            # disclosed only the generic family, never the line's own
            # verdict; the KPI owned the disclosure alone). The same
            # phrasing the KPI's pm_rule_note rides, per session.
            s_rule_note = (
                "a média ponderada de Neg. Eletrônica D+0 · D+1 · "
                "Registro pelo qtd (ações)"
                if s_rule == "components" else
                ("o TOTAL do BDI ÷ qtd (componentes incompletos no "
                 "pregão)" if s_rule == "total-ratio"
                 else "a média parcial das linhas presentes"))
            trows.append([
                _pill(tk, _suffix_color(tk),
                      "A classe com posição de empréstimo em aberto (a "
                      "paleta por sufixo pinta quando é conhecida)."),
                {"text": _iso2br(d),
                 "tooltip": "O pregão da leitura (RptDt)."},
                (comps[0]["type"] if comps else
                 (trow["type"] if trow else "—")),
                mkt_cell,
                _fmt_num(qty, decimals=0) if qty is not None else "—",
                {"text": (_fmt_num(s_pm, decimals=2)
                          if s_pm is not None else "—"),
                 "tooltip": ("O preço médio do pregão — " + s_rule_note
                             + ". A linha Total do BDI traz o AvgPric "
                             "vazio, o preço é calculado.")},
                _fmt_num(val, decimals=2) if val is not None else "—",
            ])
        # [1.0.0.21] THE LAYOUT (the user's ask: "move table Empréstimos
        # de ativos (posições em aberto) to below chart Empréstimos ×
        # Cotação and make side by side with Empréstimos registrados
        # (contratos e taxas) below Contratos × Ratio chart"): the two
        # tables are built here and assembled AFTER the charts — each
        # chart carries pair_with_next so the generic renderer stacks
        # the chart + its own table in ONE column, the two columns side
        # by side (fin-col-grid); with a single session (no charts)
        # the tables ride the side-by-side layout grid themselves.
        tbl_pos = table_section(
            "Empréstimos de ativos (posições em aberto)",
            ["Ticker", "Pregão", "Tipo", "Mercado",
             "Qtd (ações)", "Preço médio", "Saldo (R$)"],
            trows, sortable=True, layout="side-by-side",            note="As posições de empréstimos de ativos em aberto do "
                 "ticker da página (" + tk + ") — apenas as linhas "
                 "TOTAL por pregão; o preço médio é a média ponderada "
                 "das linhas Neg. Eletrônica D+0 · D+1 · Registro pelo "
                 "qtd (ações) quando o pregão traz as três (o TOTAL "
                 "do BDI ÷ qtd quando não traz — verificado ao vivo: o "
                 "TOTAL é a soma das três); a linha TOTAL do BDI não "
                 "publica preço próprio. " + (total_note + " ")
                 + db_note)

        # ── [1.0.0.9 → 1.0.0.11] THE CHART — the user's own
        #    emprestimo.png: Cotação + PM on the R$ right axis, Qtd
        #    (ações) GREEN on the left (the user's ask: "contratos =
        #    qtd (ações) and use green for that line" — the series IS
        #    the total lent quantity, from the session's TOTAL row),
        #    Taxa % on its own right axis. The series ride whatever
        #    sessions the sources have landed (the lending tables are
        #    per-date appends — the chart grows a point per synced
        #    day). [1.0.0.11] the per-date read rides the SHARED
        #    Total-row resolution (duplicate Totals can never double
        #    or last-win a chart point), the PM series is each
        #    session's components-weighted price (the user's own PM
        #    rule), and the Taxa series is the TAXA DOADOR (MÉD.) —
        #    the session's DnrAvrgRate simple mean (the user's
        #    simplification).
        pos_by_date: dict[str, dict[str, Any]] = {}
        for d, sess in by_date.items():
            comps = [r for r in sess
                     if _norm_market(r["market"]) != "total"]
            trow, _note = _resolve_lending_total(sess)
            if trow is not None:
                qty = trow["qty"] or 0.0
                val = trow["val"] or 0.0
            else:
                qty = sum((r["qty"] or 0.0) for r in comps)
                val = sum((r["val"] or 0.0) for r in comps)
            pos_by_date[d] = {"qty": qty, "val": val,
                              "pm": _lending_pm(comps, trow)[0]}
        lb_by_date: dict[str, dict[str, Any]] = {}
        for r in lb_rows:
            a = lb_by_date.setdefault(r["d"], {"rates": [],
                                                 "contracts": 0.0})
            a["contracts"] += (r["contracts"] or 0.0)
            if r["dnr_rate"] is not None:
                a["rates"].append(r["dnr_rate"])
        dates = sorted(set(pos_by_date) | set(lb_by_date))
        closes: dict[str, float] = {}
        if dates:
            try:
                from data_sources.b3.cotahist.query_engine import \
                    daily_closes
                res = daily_closes([tk], dates[0])
                closes = (res.get("symbols") or {}).get(tk) or {}
            except Exception:
                closes = {}
        labels = list(dates)   # ISO labels — the client renders dd/mm
        cotacao = [closes.get(d) for d in dates]
        # [1.0.0.11 → 1.0.0.12] the PM per pregão is each session's
        # own rule (the complete components' quantity-weighted price
        # Σ preço médio × qtd ÷ Σ qtd when the three markets ride; the
        # resolved Total's own Balance ÷ StockBalance when they do
        # not — the same completeness contract the table's PM cell and
        # the KPI read).
        pm_series = []
        for d in dates:
            p = pos_by_date.get(d)
            if not p:
                pm_series.append(None)
                continue
            pm_series.append(p["pm"] if p["pm"] is not None else
                             ((p["val"] / p["qty"]) if p.get("qty")
                              else None))
        # [1.0.0.11] QTD (AÇÕES) — the session's resolved TOTAL lent
        # quantity (the shared helper's row — the same number the
        # Quantidade KPI reads), GREEN, on the left axis.
        qtd_series = [
            (pos_by_date[d]["qty"] if pos_by_date.get(d, {}).get("qty")
             else None)
            for d in dates
        ]
        # [1.0.0.11] THE TAXA DOADOR (MÉD.) — the user's simplification
        # ("taxa to simplify lets use taxa doador (méd.) on the chart"):
        # the session's DnrAvrgRate simple mean (was the contract-
        # weighted average).
        taxa_series = [
            ((sum(lb_by_date[d]["rates"]) / len(lb_by_date[d]["rates"]))
             * 100.0)
            if lb_by_date.get(d, {}).get("rates") else None
            for d in dates
        ]
        # [1.0.0.22] the twin's sentinel (z.ai's P3 on the 1.0.0.21
        # commit — `"sec_b" in dir()` worked but probed the namespace);
        # the assembly below asks `sec_b is not None`
        sec_b = None
        if len(dates) > 1:
            note_taxa = ("Taxa % = taxa doador (méd.) — a média simples "
                         "das DnrAvrgRate do dia (BTBLoanBalance — "
                         "fonte b3-api-lending-balance).") if lb_rows else (
                         "Sem BTBLoanBalance sincronizado — a série "
                         "Taxa pede a fonte "
                         "'b3-api-lending-balance'.")
            # [1.0.0.14] THE TERMO FAMILY'S OWN PALETTE (the user's
            # consistency ask: "look more like PETR4T — Ações × Cotação
            # × PM … use the same colors and legend from termo chart
            # into emprestimo chart") — the gray/blue/dark-red trio the
            # termo chart A owns rides here too, the SAME legend labels
            # ("Ações (qtd)" · "Cotação (R$)" · "PM (R$)"), and the
            # title drops the ticker (the page header already names it).
            # The TAXA % line stays the way it was (yellow, dashed) but
            # rides the SAME right axis the prices own — "having 3 axis
            # is confusing": two axes, like the termo chart. Its honest
            # scale lives in the taxa KPIs + the registrations table
            # ([1.0.0.17] the Contratos × Ratio twin no longer owns a
            # taxa axis — the ratio line took its place).
            sec = chart_section(
                "Empréstimos × Cotação",
                {
                    "type": "line",
                    "data": {"labels": labels, "datasets": [
                        # Ações (qtd) — [1.0.0.19] the termo chart
                        # A's own gray now as a semi-transparent BAR
                        # (alpha ~0.55 — the price lines stay
                        # unmistakably readable), the LEFT axis — the
                        # session's total lent quantity, the Total
                        # row's StockBalance; order 4 keeps the bar
                        # BEHIND the price lines (the lines own the
                        # lower orders — Cotação 0 · PM 1 · Taxa 2 —
                        # the 1.0.0.13 draw-order contract).
                        {"label": "Ações (qtd)", "type": "bar",
                         "data": qtd_series,
                         "borderColor": "#a6a6a6",
                         "backgroundColor": "#a6a6a68c",
                         "borderWidth": 1, "yAxisID": "y", "order": 4},
                        # PM (R$) — the termo chart's dark red (the
                        # total's weighted price per pregão)
                        {"label": "PM (R$)", "type": "line",
                         "data": pm_series,
                         "borderColor": "#c00000", "pointRadius": 0,
                         "borderWidth": 2, "tension": 0.25,
                         "spanGaps": True, "yAxisID": "y1", "order": 1},
                        # Cotação (R$) — the termo chart's blue
                        {"label": "Cotação (R$)", "type": "line",
                         "data": cotacao,
                         "borderColor": "#4472c4", "pointRadius": 0,
                         "borderWidth": 2, "tension": 0.25,
                         "spanGaps": True, "yAxisID": "y1", "order": 0},
                        # Taxa % a.a. — [1.0.0.16] the GREEN of its
                        # then-twin (the user's ask: the taxa line
                        # wearing the same green in both charts — the
                        # color stays), dashed as ever — it rides the
                        # SAME right axis as the prices (a % on the R$
                        # scale; the dash is the honest marker, the
                        # real scale lives in the KPI and the table —
                        # [1.0.0.17] the twin's taxa line retired for
                        # the razão (ações ÷ contratos))
                        {"label": "Taxa %", "type": "line",
                         "data": taxa_series,
                         "borderColor": "#16a34a",
                         "borderDash": [4, 3],
                         "pointRadius": 0, "borderWidth": 1.5,
                         "tension": 0.25, "spanGaps": True,
                         "yAxisID": "y1", "order": 2},
                    ]},
                    # [1.0.0.14] NO SCALES BLOCK — the termo chart A
                    # ships none either (the renderer builds the y/y1
                    # pair itself): one family, one look.
                },
                # [1.0.0.22] ONE LINE (the user's read: "hights are a
                # little bit off making charts and tables not align,
                # because of the text on the charts, multiple lines,
                # make both just 1 line, with simple description") — the
                # long rule text moved into the chart's own tooltip
                # (chart_desc below): the two chart cards now share one
                # height (375px canvas + one description line), so the
                # tables under them start at the same y.
                description=(
                    "Ações emprestadas (barras, eixo esq.) × PM e cotação "
                    "em R$ (eixo dir.)."
                ),
            )
            sec["chart_desc"] = (
                "Barras cinzas: o StockBalance da linha Total do BDI "
                "(eixo esquerdo). Linha vermelha: o preço médio da "
                "posição; linha azul: a cotação (eixo R$ à direita). "
                "Linha verde tracejada: a taxa doador (méd.) — escala "
                "honesta na tabela de registrados. " + note_taxa
                + " O PM de cada pregão segue a regra de completude "
                "(média ponderada de Neg. Eletrônica D+0 · D+1 · "
                "Registro pelo qtd quando o pregão traz os três "
                "componentes com preço; a razão saldo ÷ qtd da linha "
                "TOTAL do BDI quando não."
            )
            sec["chart_height"] = 375
            # [1.0.0.21] the chart + the positions table share ONE column
            sec["pair_with_next"] = True
            # [1.0.0.14 → 1.0.0.17] THE TWIN — born "Contratos × Taxa"
            # ("make for emprestimo similar chart like from … PETR4T —
            # Contratos × Ratio … side by side with the existing one"),
            # the twin now wears the TERM'S OWN RATIO (the user's ask:
            # the taxa line makes room for the QNT RATIO — ações ÷
            # contratos, the same line the termo twin reads): the
            # session's total contracts (the SAME sum the summarized
            # table's Contratos reads — Σ across the three markets) as
            # the yellow BARS, against the shares-per-contract ratio
            # (the page's own Ações series — the session's resolved
            # Total StockBalance — ÷ the same Σ contracts) as the GREEN
            # line with its own right axis. The taxa doador keeps its
            # homes: the dashed Taxa % line above, the KPI and the
            # registrations table. Consecutive chart sections share
            # the fin-charts-grid: side by side on desktop, stacked on
            # the narrow phone.
            contracts_series = [
                (lb_by_date[d]["contracts"]
                 if lb_by_date.get(d, {}).get("contracts") else None)
                for d in dates
            ]
            # [1.0.0.17] THE QNT RATIO — ações ÷ contratos per pregão:
            # the session's resolved TOTAL lent quantity (the sibling
            # chart's own gray series) over the Σ registered contracts
            # (the bars themselves). A missing side (or a zero-
            # contracts day) answers None — a gap in the line, never a
            # lying point. ([1.0.0.19] the line's label reads Razão
            # (ações ÷ contratos) now.)
            qnt_ratio_series = [
                (round(q / c, 2)
                 if (q is not None and c is not None and c > 0 and q > 0)
                 else None)
                for q, c in zip(qtd_series, contracts_series)
            ]
            if any(v is not None for v in contracts_series):
                sec_b = chart_section(
                    "Contratos × Ratio",
                    {
                        "type": "line",
                        "data": {"labels": labels, "datasets": [
                            # Contratos (barras) — yellow, left axis,
                            # order 2 (the line paints on top — the
                            # termo twin's own draw-order contract).
                            # [1.0.0.19] THE VOCABULARY ROUND — the
                            # bars read "Contratos (qtd)" now (was
                            # "Contratos (dia)": the same Σ contracts,
                            # the same label the termo twin and the
                            # tables own).
                            {"type": "bar",
                             "label": "Contratos (qtd)",
                             "data": contracts_series,
                             "borderColor": "#e8c33a", "borderWidth": 1,
                             "backgroundColor": "#e8c33acc",
                             "yAxisID": "y", "order": 2},
                            # Razão (ações ÷ contratos) — the solid green
                            # line, right axis, order 0 (on top of the
                            # bars) — the termo twin's own styling
                            # ([1.0.0.19] was "Qnt (ações ÷
                            # contratos)" — the razão, same line)
                            {"label": "Razão (ações ÷ contratos)",
                             "data": qnt_ratio_series,
                             "borderColor": "#16a34a",
                             "backgroundColor": "#16a34a",
                             "borderWidth": 3, "pointRadius": 2,
                             "pointStyle": "triangle", "tension": 0.25,
                             "fill": False, "yAxisID": "y1", "order": 0},
                        ]},
                    },
                    # [1.0.0.22] ONE LINE (the same ask — see the
                    # twin above); the full rule text rides chart_desc
                    description=(
                        "Contratos registrados no pregão (barras, eixo "
                        "esq.) × razão ações ÷ contratos (linha, eixo dir.)."
                    ),
                )
                sec_b["chart_desc"] = (
                    "Barras amarelas: a soma dos três mercados "
                    "(Registro + Neg. Eletrônica D+0 + D+1) — o mesmo "
                    "número da coluna Contratos da tabela abaixo. "
                    "Linha verde: a RAZÃO — o saldo de ações "
                    "emprestadas em aberto do pregão (as barras "
                    "cinzas do gráfico ao lado) ÷ os contratos "
                    "registrados no dia — o gêmeo de empréstimo do "
                    "gráfico Contratos × Ratio da aba Termo: quantas "
                    "ações cada contrato do pregão carrega, em "
                    "média. A taxa doador segue na "
                    "tabela abaixo (a coluna Taxa doador (méd.))."
                )
                sec_b["chart_height"] = 375
                # [1.0.0.21] the twin + the registrations table share
                # the SECOND column
                sec_b["pair_with_next"] = True

        # ── [1.0.0.9 → 1.0.0.13] THE CONTRACTS/TAXA TABLE — ONE LINE
        #    PER PREGÃO (the user's ask: "no need to have 3 lines for
        #    Eletrônica D+0 + Neg. Eletrônica D+1 + Registro —
        #    summarize with 1 line and sum contratos and qnt/valor"):
        #    the loan_balances rows group by date — Contratos and
        #    Qtd/valor are the SUMS across the session's three markets
        #    (Registro · D+0 · D+1); the taxas read the same
        #    simple-mean family the KPI owns (Taxa doador (méd.) = the
        #    session's DnrAvrgRate simple mean — the SAME number the
        #    KPI card shows, one number across surfaces), the máx. is
        #    the session's greatest DnrMaxRate, and the tomador (méd.)
        #    is the session's TkrAvrgRate simple mean.
        if lb_rows:
            lb_by_date_rows: dict[str, list[dict]] = {}
            for r in lb_rows:
                lb_by_date_rows.setdefault(r["d"], []).append(r)
            lbrows: list[list[Any]] = []
            for d in sorted(lb_by_date_rows, reverse=True):
                sess = lb_by_date_rows[d]
                contracts = sum((r["contracts"] or 0.0) for r in sess)
                value = sum((r["value"] or 0.0) for r in sess)
                name = next((r["name"] for r in sess
                             if r["name"] and r["name"] != "—"), "—")
                dnr_rates = [r["dnr_rate"] for r in sess
                             if r["dnr_rate"] is not None]
                dnr_maxes = [r["dnr_max"] for r in sess
                             if r["dnr_max"] is not None]
                tkr_rates = [r["tkr_rate"] for r in sess
                             if r["tkr_rate"] is not None]
                lbrows.append([
                    # [1.0.0.21] THE TICKER COLUMN (the user's ask: "add
                    # ticker to column before pregão") — the page's own
                    # ticker pill, the same one the positions table rides
                    _pill(tk, _suffix_color(tk),
                          "O ticker da página — o registro é dele."),
                    {"text": _iso2br(d),
                     "tooltip": "O pregão do registro (RptDt)."},
                    _fmt_num(contracts, decimals=0)
                    if contracts else "—",
                    _fmt_num(value, decimals=0)
                    if value else "—",
                    _fmt_num((sum(dnr_rates) / len(dnr_rates)) * 100.0,
                             decimals=2) + "%"
                    if dnr_rates else "—",
                    _fmt_num(max(dnr_maxes) * 100.0, decimals=2) + "%"
                    if dnr_maxes else "—",
                    _fmt_num((sum(tkr_rates) / len(tkr_rates)) * 100.0,
                             decimals=2) + "%"
                    if tkr_rates else "—",
                ])
            tbl_lb = table_section(
                "Empréstimos registrados (contratos e taxas)",
                # [1.0.0.21] Ticker before Pregão, the Empresa column gone
                ["Ticker", "Pregão", "Contratos",
                 "Qtd/valor (contratos)", "Taxa doador (méd.)",
                 "Taxa doador (máx.)", "Taxa tomador (méd.)"],
                lbrows, sortable=True, layout="side-by-side",
                note="Os contratos registrados no dia e as taxas "
                     "doador/tomador — UMA linha por pregão: a soma "
                     "dos contratos e do qtd/valor dos mercados "
                     "Registro · Neg. Eletrônica D+0 · D+1 (as taxas "
                     "méd. são a média simples dos mercados do dia; a "
                     "máx. é a maior) — BTBLoanBalance, o 'Empréstimos "
                     "registrados' do capítulo BDI (fonte "
                     "b3-api-lending-balance).")

        # ── [1.0.0.21] THE ASSEMBLY — chart + table per column, the two
        #    columns side by side (the user's own placement); the
        #    registration table joins even when the twin chart has no
        #    contracts to draw (an honest table never depends on a chart)
        if len(dates) > 1 and sec.get("chart_data"):
            if lb_rows and sec_b is not None:
                sections.extend([sec, tbl_pos, sec_b, tbl_lb])
            else:
                sections.extend([sec, tbl_pos])
                if lb_rows:
                    sections.append(tbl_lb)
        else:
            sections.append(tbl_pos)
            if lb_rows:
                sections.append(tbl_lb)

        # ── [1.0.0.13] THE TAPE TABLES LEFT (the user's ask: "we
        #    dont need tables Negócios de empréstimo do pregão
        #    (BTBTrade) and Renovações de empréstimos do pregão
        #    (Renewals)") — the 1.0.0.12 per-contract/renewal
        #    tables and their reads are gone from the payload (all
        #    three doors: the company tab, the ticker/extra page).
        #    The SOURCES stay in the registry (b3-api-lending-trades
        #    / b3-api-lending-renewals keep syncing lending.db —
        #    the data is one query away if a surface ever wants it
        #    back); the counts no longer carry the tape keys.
        return {"ticker": tk, "status": "ok",
                "sub": sub, "label": label, "rows": rows,
                "session_br": session_br, "db_missing": False,
                "src_note": src_note, "counts": counts,
                "kpis": kpis, "sections": sections}

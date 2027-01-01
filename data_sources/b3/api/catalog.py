"""data_sources/b3/api/catalog.py -- Schema constants for B3 API sub-domain.

[v2.0] B3's paginated JSON API (20 rows/page, 2,283 pages for derivatives)
was fundamentally limited: 4 columns only, 22-minute sync time, server-side
throttling, and 504 timeouts on ~40% of pages. Replaced with the 2-step
CSV bulk download API:

  Step 1: GET /api/download/requestname?fileName={tableName}&date={date}
    → {"token": "...", "file": {"name": "...", "extension": ".csv"}}

  Step 2: GET /api/download/?token={token}
    → Full CSV file (semicolon-separated, ALL columns, ALL rows)

This reduces sync time from ~1,331s (22 min) to ~1-3s per table and
returns the full column set (17-52 columns vs the JSON API's 4).

API base: https://arquivos.b3.com.br

[1.0.0.7] THE INSTRUMENTS FILE IS RETIRED from that endpoint (verified
live 2026-12-16: requestname answers HTTP 400 for InstrumentsConsolidated
on EVERY date — including dates it served until 2026-11-14 — while
TradeInformationConsolidated still answers tokens). The successor is the
BDI portal (https://arquivos.b3.com.br/bdi/tabelas — "Cadastro de
instrumentos", the InstrumentsEquities table, 31 columns of the same
family); the BDI paging client + the cotahist fresh-install compose live
in data_sources/b3/api/instruments_bdi.py.

[1.0.0.8] THE BDI EXPANSION — the portal's full catalog (enumerated
live 2026-12-16 via GET /bdi/table/classifications) registers three
more families this repo now syncs, all through the paged→export ladder
(instruments_bdi.py): InstrumentsDerivatives ("Derivativos de bolsa >
Cadastro de instrumentos" — 9.6k rows, 39 cols; the CONTRACT SPECS of
futures/options: maturity, base code, conversion…), InstrumentRegistration
("Renda fixa > Cadastro de instrumentos" — ~270k rows: COE/CDB/LCI/LFV
with Issuer, Indexer, Maturity), and BTBLendingOpenPosition ("Empréstimos
de ativos > Posições em aberto" — the securities-lending daily balances
per ticker+company). NOTE the relationships: InstrumentsDerivatives
REGISTERS the derivatives instruments — it complements, not replaces,
the DerivativesOpenPosition file (derivatives below — the DAILY open
interest); the lending chapter also carries BTBLoanBalance (registered
loans), Renewals and BTBTrade — the open-position table is the one
synced here (the daily balance, the one the company pages read).

[1.0.0.9] THE LENDING COMPLETION — the chapter's SECOND table joins the
sync: BTBLoanBalance ("Empréstimos de ativos > Empréstimos registrados",
18 cols — verified live 2026-12-17: QtyCtrctsDay, ValCtrctsDay, the
DOADOR/TOMADOR rate triples DnrMinRate/DnrAvrgRate/DnrMaxRate +
TkrMinRate/TkrAvrgRate/TkrMaxRate, BRLValue) lands as the
loan_balances table in the SAME lending.db — the user's old project's
own LoanBalance half ("there used to be taxa as well, usually in
another db table — they used to be called LendingOpenPosition and
LoanBalance, i guess you combined both"): the taxa and the day's
contracts the 🤝 Empréstimos chart needs.

[1.0.0.9] THE LEGACY CSV 401 — verified live 2026-12-17: the download
step (/api/download/?token=…) of the 2-step CSV flow answers HTTP 401
for a bare client (the token still issues; the download refuses). The
BDI successors for the trades family (content-verified live against
the legacy files' own column families): trades →
ConsolidatedTradesEquities ("Resumo de ações > Negócios consolidados do
pregão", 22 cols, PETR4 rows verified), after_hours →
ConsolidatedTradesRVAfter ("…pregão não regular", 8 cols). Both ride
as a RESCUE: the legacy CSV flow stays the primary (it may work again
— instruments' file came back once); only a failed token/CSV attempt
falls to the BDI ladder, through the same _upsert_table (per-date
append semantics preserved — the rows carry RptDt).

[1.0.0.12] THE DERIVATIVES RESCUE — OpenPositionsEquities ("Derivativos
de bolsa > Posições em aberto") is the DerivativesOpenPosition
successor, columns-verified live 2026-12-18 (the legacy 17-col family:
same columns minus RptDt plus LockedQty/UnlockedQty; SgmtNm vocabulary
identical — EQUITY CALL/PUT/FORWARD · FINANCIAL · AGRIBUSINESS). The
same rescue contract as trades: the legacy CSV stays primary; a failed
token/CSV attempt falls to the BDI ladder. The BDI table carries NO
RptDt — the ladder's winning date is INJECTED (bdi_inject_rptdt) so
the per-date append delete and the readers' one-snapshot contract keep
working. The chapter's OPEN-INTEREST flip (BDI primary) waits for the
legacy endpoint to actually die, exactly as instruments did.

[1.0.0.12] THE LENDING CHAPTER, COMPLETE — BTBTrade (the per-contract
tape; 90.923 rows verified live for 2026-12-16) and Renewals (the
contract renewals; 35.650 rows for 2026-12-17) join lending.db as
bdi_only sources. Both verified columns live (15 cols each; no
session-date column of their own — the injected RptDt unifies the
per-date convention across the chapter's four tables).

Tables:
  InstrumentsConsolidated          → instruments (52 cols, ~169K rows) [RETIRED]
  TradeInformationConsolidated     → trades (15 cols, ~162K rows)
  TradeInformationConsolidatedAfterHours → after_hours (15 cols, ~630 rows)
  DerivativesOpenPosition          → derivatives (17 cols, ~46K rows)

CSV format: semicolon-separated (;), ISO-8859-1 encoding.
3 of the 4 CSV-family tables have a "Status do Arquivo: Final" line before the header
(derivatives does NOT — its first line IS the header).

Storage: database/b3/{table}.db

FUTURE: B3 announced that the public data pages (cotações, dados públicos)
were decommissioned on 2026-03-31 and migrated to the BDI portal
(https://arquivos.b3.com.br/bdi/tabelas). The "Quadro Analítico das
Posições em Aberto" (analytical open positions table) is expected on BDI
from 2026-06-30. If the /api/download endpoint is decommissioned, the
BDI portal should be investigated as the replacement. See ChatGPT's
research from the 2026-08-24 code review.
"""

from __future__ import annotations

# ── API base ─────────────────────────────────────────────────────────────────

API_BASE = "https://arquivos.b3.com.br"
DOWNLOAD_TOKEN_URL = f"{API_BASE}/api/download/requestname"
DOWNLOAD_CSV_URL = f"{API_BASE}/api/download/"

# ── Table registry ───────────────────────────────────────────────────────────

B3_TABLES = {
    "instruments": {
        "api_name":   "InstrumentsConsolidated",
        # [1.0.0.7] RETIRED from the legacy endpoint (see the header) —
        # the bdi_table successor + the cotahist compose ride
        # instruments_bdi.py; the api_name stays (the legacy flow keeps
        # trying it first — if B3 ever restores the file, it wins again).
        "bdi_table":  "InstrumentsEquities",
        "db_file":    "instruments.db",
        "table":      "instruments",
        "pk":         "TckrSymb",
        # [v2.2.1.1] FULL SNAPSHOT — the CSV carries the WHOLE catalog
        # every day (not a per-date delta), so the sync REPLACES the
        # table wholesale (the old RptDt-keyed DELETE never matched an
        # instruments row — the file carries no RptDt — and every daily
        # sync re-INSERTed the full ~169K rows: each instrument read
        # twice, three times … on the WebUI's Extra tables, exactly
        # the user's report: "some of the data seems doubled").
        "full_snapshot": True,
        "description": "Master instrument reference: all listed securities with company info, segment, governance",
        "indexes":    ["TckrSymb", "ISIN", "SgmtNm", "CrpnNm"],
    },
    "trades": {
        "api_name":   "TradeInformationConsolidated",
        # [1.0.0.9] THE BDI RESCUE — the legacy CSV download started
        # answering HTTP 401 for a bare client (verified live
        # 2026-12-17); the portal's ConsolidatedTradesEquities is the
        # content successor (same column family, PETR4 rows verified).
        # The CSV flow stays primary — only its failure falls here.
        "bdi_table":  "ConsolidatedTradesEquities",
        # [1.0.0.23] THE HISTORICAL BACKFILL JOINS THE PRINTS' TABLE —
        # the 1.0.0.20 walk covered the lending family, the market-size
        # trio and the derivatives/after_hours rescue twins, but trades
        # itself was left out: the prints' table accumulated ONE day at
        # a time, so every Extra family's "Evolução por pregão" chart
        # (and the block-trading pages' histories) read 1–2 sessions on
        # a fresh install — exactly the user's report ("isnt recording
        # the entries by date, so we cant have evolution later"). 21
        # pregões, the app's own convention (~12K rows/day — a walk of
        # ~250K rows total, the same ladder every per-date table rides).
        "bdi_history": 21,
        "db_file":    "trades.db",
        "table":      "trades",
        "pk":         None,  # composite: TckrSymb + RptDt
        "description": "Daily regular session trade stats: prices, volume, VWAP per ticker",
        "indexes":    ["TckrSymb", "ISIN", "RptDt"],
    },
    "after_hours": {
        "api_name":   "TradeInformationConsolidatedAfterHours",
        # [1.0.0.9] THE BDI RESCUE — ConsolidatedTradesRVAfter (the
        # not-regular session's consolidated trades; 8 columns,
        # content-verified live).
        # [1.0.0.23] THE BDI IS PRIMARY FOR THIS TABLE — the legacy
        # file came BACK live (verified 2026-12-20: tokens + Final
        # CSVs for any date), but its tape is the DERIVATIVES after-
        # market (BGIF27 · CCMH27 · ETHZ27 — 55 rows/day of IBOV/CDI/
        # ETH/ICF/SJC futures with full OHLC), NOT the equities after-
        # hours this table owns (~340 rows/day — PETR4 · PETR3 · the
        # whole equity tape, the BDI's avg-price family only). Landing
        # the file here would DELETE each date's equities rows and
        # replace them with the futures tape; the bdi_preferred flag
        # routes the sync straight to the portal (the CSV stays a
        # future derivatives-after-hours table's own door, if that
        # product ever ships).
        "bdi_preferred": True,
        "bdi_table":  "ConsolidatedTradesRVAfter",
        # [1.0.0.20] the backfill rides the rescue's own ladder (the
        # BDI rows carry RptDt natively; the mixed-table qty read owns
        # the COALESCE — extra.py's [1.0.0.20] sniff)
        "bdi_history": 21,
        "db_file":    "after_hours.db",
        "table":      "after_hours",
        "pk":         None,
        # [1.0.0.24] THE ROUTING DISCLOSED (the reviews' find — the
        # flag lived in the comments alone): the description says WHY
        # this table never touches the legacy file — its tape is the
        # DERIVATIVES after-market, landing it here would wipe the
        # equities rows of every date.
        "description": "After-hours equity trades (portal-only: the "
                       "legacy file serves the DERIVATIVES after-market "
                       "tape — bdi_preferred, never landed here)",
        "indexes":    ["TckrSymb", "RptDt"],
    },
    "derivatives": {
        "api_name":   "DerivativesOpenPosition",
        # [1.0.0.12] THE BDI RESCUE — OpenPositionsEquities is the
        # columns-verified successor (live 2026-12-18: the legacy file
        # answers RptDt;TckrSymb;ISIN;Asst;XprtnCd;SgmtNm;OpnIntrst;
        # VartnOpnIntrst;DstrbtnId;CvrdQty;TtlBlckdPos;UcvrdQty;TtlPos;
        # BrrwrQty;LndrQty;CurQty;FwdPric — 17 cols; the BDI table
        # answers the SAME family, 18 cols: RptDt out (the request's
        # own date — bdi_inject_rptdt owns it), LockedQty/UnlockedQty
        # in; SgmtNm identical: EQUITY CALL 20.304 · EQUITY PUT 19.573
        # · EQUITY FORWARD 371 · FINANCIAL 1.025 · AGRIBUSINESS 711
        # rows on 2026-12-17; 41.984 rows the same day). The legacy CSV
        # stays PRIMARY (it still serves — the user's own check);
        # only a failed token/CSV attempt falls to the BDI ladder, the
        # same rescue trades/after_hours own.
        "bdi_table":  "OpenPositionsEquities",
        "bdi_inject_rptdt": True,   # the BDI table carries no RptDt —
                                    # the ladder's winning date rides
                                    # the rows (the per-date delete key
                                    # + the one-snapshot reads need it)
        # [1.0.0.20] THE HISTORICAL BACKFILL on the rescue path too —
        # the 🧮 Termo page's "Histórico por pregão" reads THIS table
        # (RptDt-keyed per-date appends), so the backfill fills the
        # termo history the same way the lending family's fills theirs
        "bdi_history": 21,
        "db_file":    "derivatives.db",
        "table":      "derivatives",
        "pk":         None,
        "description": "Derivatives open interest: futures and options positions, daily variation",
        # [1.0.0.65] RptDt JOINS the index set (z.ai F2 on the .64
        # reviews: derivatives was the ONLY large source table without
        # one, while the .64 date-batched options walk ORDERs BY RptDt
        # and the badge/MAX reads scan it — a ~10M-row table sorted on
        # every cold walk, both engines). ensure_schema's .65 repair
        # leg creates it on EXISTING databases at the next sync, and
        # the external push copies the index server-side (the import's
        # own sqlite_master index walk).
        "indexes":    ["TckrSymb", "ISIN", "Asst", "RptDt"],
    },
    # [1.0.0.8] THE BDI EXPANSION — three BDI-only tables (no legacy CSV
    # file ever existed for them; the bdi_only flag routes sync() past
    # the legacy token walk straight to the paged→export ladder).
    "instruments_derivatives": {
        "bdi_table":  "InstrumentsDerivatives",
        "bdi_only":   True,
        "db_file":    "instruments.db",
        "table":      "instruments_derivatives",
        "pk":         "TckrSymb",
        "full_snapshot": True,
        "description": "Derivatives instrument catalog (BDI — Cadastro): futures/options specs, maturities, base codes",
        "indexes":    ["TckrSymb", "ISIN", "Asst"],
    },
    "instrument_registration": {
        "bdi_table":  "InstrumentRegistration",
        "bdi_only":   True,
        "db_file":    "instruments.db",
        "table":      "instrument_registration",
        "pk":         "TckrSymb",
        "full_snapshot": True,
        "description": "Fixed income instrument registry (BDI — Cadastro): issuer, indexer, maturity, quantity issued",
        "indexes":    ["TckrSymb", "Issuer"],
    },
    "lending": {
        "bdi_table":  "BTBLendingOpenPosition",
        "bdi_only":   True,
        # [1.0.0.20] THE HISTORICAL BACKFILL DEPTH — the portal serves
        # ANY date's rows, but the daily sync lands ONE day at a time;
        # a table with fewer distinct RptDt pregões than this target
        # backfills the missing business days on the next successful
        # sync (the user's ask: "doesnt bdi have historical data to
        # fill the tables and specially the db?"). 21 pregões — the
        # app's own 21-session convention, a real month of history.
        "bdi_history": 21,
        "db_file":    "lending.db",
        "table":      "lending_open_positions",
        "pk":         None,
        "description": "Securities lending open positions (BDI — Empréstimos de ativos): daily balances per ticker/company",
        "indexes":    ["TckrSymb", "RptDt"],
    },
    # [1.0.0.9] THE LENDING COMPLETION — the chapter's second table:
    # BTBLoanBalance ("Empréstimos registrados") — the day's CONTRACTS
    # (QtyCtrctsDay) and the DOADOR/TOMADOR rate triples the 🤝 chart's
    # Taxa series needs (the user's old LoanBalance half, restored).
    # Same lending.db, its own per-date append table.
    "lending_balance": {
        "bdi_table":  "BTBLoanBalance",
        "bdi_only":   True,
        "bdi_history": 21,
        "db_file":    "lending.db",
        "table":      "loan_balances",
        "pk":         None,
        "description": "Securities lending registered loans (BDI — Empréstimos de ativos): contracts, values and rates per ticker/day",
        "indexes":    ["TckrSymb", "RptDt"],
    },
    # [1.0.0.12] THE LENDING CHAPTER, COMPLETE — the third and fourth
    # tables, both columns-verified live 2026-12-18:
    #   BTBTrade — the chapter's own per-CONTRACT tape (15 cols:
    #   TckrSymb · Quantity · Rate · TradeId · MarketBTB · EntryDate ·
    #   EntryTime · EntrySeller · EntrySellerNm · EntryBuyer ·
    #   EntryBuyerNm · UpdateAction · TradeSessionId · Seller · Buyer —
    #   the 1.0.0.10 live verification: 90.923 rows for 2026-12-16; the
    #   paged route 500s on it and the export route answers it — today
    #   the export 500s too (the portal's own instability; the ladder
    #   fails honestly and the next sync retries). NO session-date
    #   column → bdi_inject_rptdt rides the ladder's winning date.
    #   Renewals — the contract RENEWALS table (15 cols: DtRef ·
    #   TckrSymb · AssetObjectISIN · BTBContractQuantity ·
    #   BTBContractFinancialValue · RemunerationRatePercent ·
    #   TradeNumber · MarketType · RenewalType · LenderParticipantCode/
    #   Name · BorrowerParticipantCode/Name · Borrower · Lender —
    #   live-verified 2026-12-18: 35.650 rows for 2026-12-17; DtRef
    #   stays its own column, the injected RptDt unifies the per-date
    #   convention across lending.db).
    "lending_trades": {
        "bdi_table":  "BTBTrade",
        "bdi_only":   True,
        "bdi_inject_rptdt": True,
        "bdi_history": 21,
        "db_file":    "lending.db",
        "table":      "lending_trades",
        "pk":         None,
        "description": "Securities lending per-trade tape (BDI — Empréstimos de ativos): each contract of the session, rates and counterparties",
        "indexes":    ["TckrSymb", "RptDt"],
    },
    "lending_renewals": {
        "bdi_table":  "Renewals",
        "bdi_only":   True,
        "bdi_inject_rptdt": True,
        "bdi_history": 21,
        "db_file":    "lending.db",
        "table":      "lending_renewals",
        "pk":         None,
        "description": "Securities lending contract renewals (BDI — Empréstimos de ativos): renewed contracts, quantities, values and counterparties",
        "indexes":    ["TckrSymb", "RptDt"],
    },
    # [1.0.0.19] THE BDI MARKET-SIZE EXPANSION — three more portal
    # tables, the user's own picks from the BDI opportunity analysis
    # (docs/webui/ROADMAP.md's enumerated menu). All three verified LIVE
    # 2026-12-19 (the paged route + the export route, columns AND rows):
    #
    #   SharesInvesVolum ("Tipos de investidores" — the session's volume
    #   by INVESTOR TYPE: Institucionais · Instituições Financeiras ·
    #   Investidor Estrangeiro · Investidores Individuais · Outros; 5
    #   cols — TckrSymb/Purchase/Sales/Partmil/PartPer, 5 rows/day, no
    #   own date column). NOTE the paged DRP route answers this one
    #   with metadata + ZERO rows on every date probed (the portal's own
    #   mid-December instability, live-verified again 2026-12-19) while
    #   the EXPORT route serves the full 5 rows — the ladder's export
    #   fallback is the winning path, exactly as the big catalogs.
    #
    #   DerivativesMtM ("Derivativos - Mark to Market" — the daily MtM
    #   of the derivatives curve: one row per series, 6 cols — TckrSymb/
    #   XprtnDt/ClnrDays/AdjstdQtTax/SwpDscntFctr/MktVal; 5 rows on
    #   2026-12-18, the SCS futures family).
    #
    #   DailyAverageDerivatives2 ("Derivativos" — the market's DAILY
    #   AVERAGES by period: Dia · Mês · Mês anterior · Trimestre · … ·
    #   Ano anterior; 4 cols — TckrSymb/TotalWithMinis/TotalNoMinis/
    #   ColOrder; 9 rows, ColOrder is the portal's own ordering).
    #
    # None of the three carries a session-date column of its own (the
    # date lives in the REQUEST, not the payload) → bdi_inject_rptdt
    # rides the ladder's winning date on every row. SharesInvesVolum is
    # the equities story → its own db, the after_hours naming pattern;
    # the two derivatives tables share the market-size chapter file
    # derivatives_summary.db (one TABLE per BDI table, the lending.db
    # chapter pattern), each named honestly after its own BDI table.
    "investor_volume": {
        "bdi_table":  "SharesInvesVolum",
        "bdi_only":   True,
        "bdi_inject_rptdt": True,
        "bdi_history": 21,
        "db_file":    "investor_volume.db",
        "table":      "investor_volume",
        "pk":         None,
        "description": "Market volume by investor type (BDI — SharesInvesVolum): compras/vendas R$ mil + share % per investor type",
        "indexes":    ["RptDt"],
    },
    "derivatives_mtm": {
        "bdi_table":  "DerivativesMtM",
        "bdi_only":   True,
        "bdi_inject_rptdt": True,
        "bdi_history": 21,
        "db_file":    "derivatives_summary.db",
        "table":      "derivatives_mtm",
        "pk":         None,
        "description": "Daily mark-to-market of the derivatives curve (BDI — DerivativesMtM): series, maturity, market rate, discount factor, market value",
        "indexes":    ["RptDt", "TckrSymb"],
    },
    "derivatives_daily_average": {
        "bdi_table":  "DailyAverageDerivatives2",
        "bdi_only":   True,
        "bdi_inject_rptdt": True,
        "bdi_history": 21,
        "db_file":    "derivatives_summary.db",
        "table":      "derivatives_daily_average",
        "pk":         None,
        "description": "Derivatives market daily averages by period (BDI — DailyAverageDerivatives2): totals with and without mini contracts",
        "indexes":    ["RptDt"],
    },
    # [1.0.0.23] THE EXTRA FAMILIES' OWN PER-DATE RECORD — the user's
    # report on the receipts/rights/warrants/block pages: "its not
    # recording the entries by date, so we cant have evolution later".
    # The instruments catalog is a FULL SNAPSHOT (replaced whole every
    # day — yesterday's listings are gone the moment the sync lands),
    # so the Extra families' listings had NO history anywhere: the
    # pages could never answer "what was listed on that pregão". TWO
    # new per-date append tables record them:
    #   extra_catalog   — the EQUITIES chapter's extra families
    #     (SctyCtgyNm RECEIPTS · RIGHTS · WARRANT + every BLOCK listing
    #     — the category OR the 'Equity Block Trading Lot' segment),
    #     from the SAME InstrumentsEquities pages the instruments
    #     snapshot rides (~3.3K of the ~79K daily rows);
    #   futures_catalog — the DERIVATIVES chapter's stock futures
    #     (SctyCtgyNm 'STOCK FUTURE' — PETRPF27 · ABEVOG27 …), from
    #     InstrumentsDerivatives (~126 rows/day), the roll calendar's
    #     own per-session record.
    # The bdi_row_filter flag names the ingest-side predicate (applied
    # in sync_engine's landing paths — the fetch walks the whole
    # catalog either way, the filter bounds what lands); the 21-pregão
    # bdi_history backfill fills a fresh install's window, the same
    # walk every per-date table rides.
    "extra_catalog": {
        "bdi_table":  "InstrumentsEquities",
        "bdi_only":   True,
        "bdi_row_filter": "extra_families",
        "bdi_history": 21,
        "db_file":    "extra_catalog.db",
        "table":      "extra_catalog",
        "pk":         None,
        "description": "Per-pregão record of the extra families' listings (BDI — InstrumentsEquities): receipts, rights, warrants and block-trading lots, one append per session",
        "indexes":    ["RptDt", "TckrSymb"],
    },
    "futures_catalog": {
        "bdi_table":  "InstrumentsDerivatives",
        "bdi_only":   True,
        "bdi_row_filter": "stock_future",
        "bdi_history": 21,
        "db_file":    "extra_catalog.db",
        "table":      "futures_catalog",
        "pk":         None,
        "description": "Per-pregão record of the stock-futures listings (BDI — InstrumentsDerivatives): the roll calendar as it stood each session",
        "indexes":    ["RptDt", "TckrSymb"],
    },
}

# ── DB path ──────────────────────────────────────────────────────────────────

# [1.0.0.24] THE UNIFIED INGEST/READ CLASSIFIER — the family vocabulary
# the ingest-side row filter (sync_engine._bdi_row_filter_rows) and the
# read-side history predicate (the Extra page's per-pregão record) MUST
# agree on, now in ONE home: what the filter KEEPS is what the history
# records, by construction. [1.0.0.23] had two hand-maintained copies —
# the ingest's exact-equality set (ctgy in ("RECEIPTS", "RIGHTS",
# "WARRANT")) and the page's substring vocabulary ("RECEIPT" in ctgy)
# — equal on today's B3 spellings but free to drift apart on the next
# level-suffixed category ("RECEIPTS NIVEL II" would land on the page's
# live table and NEVER on the per-date record). Both sides now ride
# these predicates — the substring semantics (the read side's own, the
# superset), same answer on the live vocabulary, future-proof together.
def extra_family_keep(ctgy: str, sgmt: str) -> bool:
    """The EQUITIES chapter's extra families — receipts · rights ·
    warrants (the category legs) + every block-trading listing (the
    category OR the segment — the 'Equity Block Trading Lot' shape).
    Inputs are the row's own SctyCtgyNm / SgmtNm (any case)."""
    c = str(ctgy or "").strip().upper()
    s = str(sgmt or "").strip().upper()
    return ("RECEIPT" in c or "RIGHT" in c or "WARRANT" in c
            or "BLOCK" in c or "BLOCK" in s)


def stock_future_keep(ctgy: str, sgmt: str) -> bool:
    """The DERIVATIVES chapter's stock futures (SctyCtgyNm 'STOCK
    FUTURE' — PETRPF27 · ABEVOG27 …). Inputs as above."""
    return "STOCK FUTURE" in str(ctgy or "").strip().upper()


# [1.0.0.26] THE FROZEN CATALOG VOCABULARY, IN THE DATA LAYER — the
# 22 non-empty SctyCtgyNm values the live syncs carry (live-verified
# against instruments.db / instruments_derivatives; the webui's
# instrument-family registry kept its own copy until this round —
# ONE home now, the registry imports them). Two jobs:
#   (a) the registry's COMPLETENESS contract — every real category
#       has a family entry (a NEW B3 category fails the suite until
#       its entry lands);
#   (b) [1.0.0.26] THE DRIFT GUARD (claude 2's P2 suggestion, with
#       deepseek's truncation residual): the ingest-side family
#       filter refuses to record a "zero-listing" session on a
#       payload whose category vocabulary it does not know AT ALL —
#       a wholesale portal rename would otherwise land the honest-
#       looking zero. When the filter answers [] but the payload
#       still carries at least one KNOWN category, the substrate is
#       intact and the family's zero is genuine.
EQUITIES_CATALOG_VALUES: tuple[str, ...] = (
    "SHARES", "BDR", "ETF EQUITIES", "ETF FOREIGN INDEX", "FUNDS",
    "UNIT", "INDEX", "OPTION ON EQUITIES", "OPTION ON INDEX",
    "RECEIPTS", "RIGHTS", "WARRANT", "COMMON EQUITIES FORWARD",
)
DERIVATIVES_CATALOG_VALUES: tuple[str, ...] = (
    "STOCK FUTURE", "EDS DV01", "EDS PU NTR", "EDS DOL DDI", "ROLLOVER",
    "FORWARD RATE AGREEMENT", "FX SWAP", "FORWARD POINTS", "61",
)
# spec name (the bdi_row_filter flag) → the vocabulary that payload rides
BDI_FILTER_VOCABULARY: dict[str, frozenset[str]] = {
    "extra_families": frozenset(EQUITIES_CATALOG_VALUES),
    "stock_future": frozenset(DERIVATIVES_CATALOG_VALUES),
}


def b3_data_dir():
    """Return the B3 data directory.

    [Phase 4 C4] Delegates to data_sources._base.catalog.data_dir("b3").
    """
    from data_sources._base.catalog import data_dir
    return data_dir("b3")


def db_path(table_name: str):
    """Return the SQLite DB path for a table."""
    return b3_data_dir() / B3_TABLES[table_name]["db_file"]


def connect(table_name: str, read_only: bool = True):
    """Open a SQLite connection for a B3 table.

    [Phase 4 C4] Delegates to data_sources._base.catalog.connect.
    """
    from data_sources._base.catalog import connect as _base_connect
    return _base_connect(db_path(table_name), "B3", read_only)


def ensure_schema(conn, table_name: str, columns: list[str]):
    """Create table if it doesn't exist, or add missing columns via ALTER TABLE.

    [v2.0] Columns now come from the CSV header (17-52 columns) instead of
    the JSON API response (4 columns). All columns are TEXT (B3 sends
    everything as strings in the CSV).

    [v2.1 fix] If the table already exists with the old 4-column JSON API
    schema, ALTER TABLE ADD COLUMN is used to add the missing columns
    instead of failing with "no such column". This handles the migration
    from the old paginated JSON API to the new CSV bulk download.
    """
    table = B3_TABLES[table_name]["table"]

    # Check if the table already exists
    existing_cols = [
        r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()
    ]

    if existing_cols:
        # Table exists — check for missing columns and add them via ALTER TABLE.
        # SQLite ALTER TABLE ADD COLUMN can only add one column at a time,
        # and can't add columns that already exist.
        import re
        for col in columns:
            if col not in existing_cols:
                # [v3 fix] Sanitize column name — only allow alphanumeric + underscore.
                # B3 controls the data, but a stray character would produce a
                # confusing SQL error. (Claude 2 review finding.)
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", col):
                    _progress_msg(f"[b3_sync] WARNING: Skipping invalid column name '{col}' in {table}")
                    continue
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
                _progress_msg(f"[b3_sync] Added column '{col}' to {table} (schema migration)")
        # Also ensure _ingested_at exists
        if "_ingested_at" not in existing_cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN _ingested_at TEXT")
        # [1.0.0.65] THE EXISTING TABLE'S OWN INDEX REPAIR (z.ai F2
        # on the .64 reviews — the .64 date-batched walks ORDER BY
        # RptDt, and derivatives was the only large table without an
        # RptDt index): the old branch returned BEFORE the index
        # block, so an "indexes" entry only ever landed on a FRESH
        # database — the user's existing derivatives.db could never
        # gain one. CREATE INDEX IF NOT EXISTS is idempotent and
        # one-shot (the first creation sorts the table once; every
        # later sync answers it in microseconds) — and the external
        # push copies the index DDL server-side on its next run (the
        # import's own sqlite_master index walk).
        for idx_col in B3_TABLES[table_name].get("indexes", []):
            if idx_col in existing_cols or idx_col in columns:
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS "
                    f"idx_{table}_{idx_col} ON {table}({idx_col})")
        conn.commit()
        return

    # Table doesn't exist — create it fresh with all columns.
    col_defs = ",\n    ".join(f"{c} TEXT" for c in columns)
    col_defs += ",\n    _ingested_at TEXT"

    indexes = B3_TABLES[table_name].get("indexes", [])

    sql = f"""
    CREATE TABLE IF NOT EXISTS {table} (
        {col_defs}
    );
    """
    for idx_col in indexes:
        if idx_col in columns:
            sql += f"\n    CREATE INDEX IF NOT EXISTS idx_{table}_{idx_col} ON {table}({idx_col});"

    sql += """
    CREATE TABLE IF NOT EXISTS sync_state (
        table_name  TEXT,
        date        TEXT,
        synced_at   TEXT,
        row_count   INTEGER DEFAULT 0,
        page_count  INTEGER DEFAULT 0,
        last_page   INTEGER DEFAULT 0,
        PRIMARY KEY (table_name, date)
    );
    """
    conn.executescript(sql)
    conn.commit()


def _progress_msg(msg: str) -> None:
    """Print a progress message to stderr (used by ensure_schema for migration)."""
    import sys
    print(msg, file=sys.stderr, flush=True)

<- Back to [API Overview](../API.md)

# B3 API — INSTRUCTIONS

Rules of engagement for the B3 API sub-domain. Read before editing.
**[1.0.0.42] FULL REWRITE** — the old file taught the retired v1.0
paginated-JSON flow (`/tabelas/table/{name}/{date}/{page}`,
`ThreadPoolExecutor(10)` workers, and a first NEVER that FORBADE the
CSV download — the exact inverse of the shipped code). The three real
doors, in routing order:

1. **the CSV bulk door** (PRIMARY for the CSV family) — Step 1 `GET
   /api/download/requestname?fileName={api_name}&date={date}` →
   `{"token": ...}`; Step 2 `GET /api/download/?token={token}` → the
   whole CSV (semicolon-separated, ISO-8859-1, 15–52 columns, ~1–10s);
2. **the BDI paged route** (the ladder's first rung) — `POST
   /bdi/table/{name}/{date}/{dateFn}/{page}/{take}`, `take=500`;
3. **the BDI export route** (the ladder's fallback rung) — `POST
   /bdi/table/export` (the download button's own GetCompleteTable
   flow, body `{Name, Date, FinalDate, ClientId, Filters}`).

The routing flags live in `catalog.py`'s `B3_TABLES` (the 15-table
registry); every flow lands through the ONE `_upsert_table`
(`sync_engine.py`); the ladder client is `instruments_bdi.py`. The
portal family's own doc is [BDI.md](../BDI.md) — read it for the
chapter-by-chapter table registry, the freshness keys and the
market-size trio.

## NEVER DO

1. **NEVER resurrect the v1.0 paginated-JSON flow.**
   `/tabelas/table/{name}/{date}/{page}` is gone (20 rows/page,
   4 columns, 2,283 pages, 22-minute syncs, server-side throttling)
   — and its machinery went with it: no `ThreadPoolExecutor(10)`, no
   `BATCH_SIZE=500` page commits, no `last_page >= page_count`
   resume. A bulk landing is ATOMIC, so `sync_state.row_count > 0`
   IS the honest "already synced" check now (the v1.0.4 lesson
   inverted; `force=True` re-downloads). And a requestname 400 means
   "no data for this date" — for instruments, since 2026-11-14, it
   means "retired" — never "the endpoint is dead".

2. **NEVER invert the routing.** The file is FIRST for trades ·
   derivatives · instruments (a failed token/CSV attempt falls to
   the paged→export ladder — the file came back once after its
   retirement era, so the CSV stays a preference, never a
   dependency); `bdi_preferred` (after_hours — the legacy file
   serves the DERIVATIVES after-market tape; landing it would DELETE
   each date's equities rows) NEVER asks the file; `bdi_only` (the 11
   born-BDI tables) goes straight to the ladder. instruments' own
   rescue is the BDI successor (InstrumentsEquities) first, the
   cotahist compose for a fresh install (rows carry
   `_fallback = 'cotahist-compose'` — the degraded mode is NAMED in
   the data).

3. **NEVER mangle the CSV door.** The download URL is
   `/api/download/` WITH the trailing slash — without it B3 serves
   an HTML consent page instead of the CSV. Decode as ISO-8859-1,
   parse with `csv.reader` (never a naive `split(";")` — the
   52-column file embeds semicolons in quoted fields), and NEVER
   land a "Parcial" file: the "Status do Arquivo" line (3 of the 4
   CSV-family tables carry it; derivatives' first line IS the
   header) marks intraday snapshots — landing one would DELETE the
   previous Final day. The answer is `skipped_partial`, the Final
   day preserved.

4. **NEVER confuse the answered-empty export with a down portal.**
   The down-vs-empty split (live-verified 2026-12-17): HTTP 200 + a
   valid dict + valid columns + an EMPTY list-valued `values` is
   `_BDI_ANSWERED_EMPTY` — a DATE signal ("o dia simplesmente não
   está publicado ainda"), the PRIMARY walk-back trigger. Only a
   transport failure (≠200 / exception / non-dict) is the DOWN
   signal; a malformed 200 (no columns / `values` not a list / a
   proxy's error object) is a FAILURE — never a walk-back signal (a
   schema change must surface, not masquerade as an unpublished
   date).

5. **NEVER ask the paged route for more than 500 rows.** The portal
   CAPS the take (take=1000 → HTTP 500; take≥2000 → HTTP 400 — the
   old `_BDI_TAKE=5000` always transport-failed), so `_BDI_TAKE=500`
   and `_BDI_MAX_PAGES=80` (the 40k-row cap): a catalog beyond the
   cap abstains and falls to the export route — a partial catalog is
   worse than none. Same verdict for a page walk that fails midway.

6. **NEVER walk more dates after TWO consecutive export transport
   failures — or past the 600s budget.** The streak rule: two in a
   row means "o portal está fora" and more dates are wasted time
   (None; the paged route's own take-cap 400s made ITS failures
   meaningless as a down signal — only the export's are trustworthy).
   The budget rule: the whole ladder rides a ~600s wall-clock budget
   (`_BDI_LADDER_BUDGET_S`) — a hung portal costs 120s (paged) +
   300s (export) per date; past the budget the honest answer is None
   and the next sync retries. The backfill walk
   (`bdi_history=21`, business days only, the legacy CSV first per
   date when it answers — `bdi_preferred` never asks the file) owns
   its own shared 600s budget and a three-silent-business-days
   breaker; a user-specified date never backfills.

7. **NEVER land a no-own-date BDI table without the injected RptDt.**
   The tables whose payloads carry NO session-date column (the date
   lives in the request, not the payload — derivatives' successor
   OpenPositionsEquities, the lending chapter's BTBTrade/Renewals,
   the market-size trio) ride `bdi_inject_rptdt`: the ladder's
   WINNING date is prepended as an `RptDt` column on every row — the
   per-date replace key and the readers' one-snapshot contract
   (`max(RptDt)` + the equality filter) both need it.

8. **NEVER probe a shared db file's freshness unfiltered.** The
   registry's grain is (database, table_name): lending.db carries
   FOUR tables, instruments.db three, derivatives_summary.db and
   extra_catalog.db two each — an un-filtered read answers whichever
   table synced LAST for every source in the file. Every table
   registers its own `b3-api-*` key and the probe reads `sync_state`
   filtered by `table_name` (the Sincronização page's Cobertura
   column derives the portal table from the same kwargs).

9. **NEVER parse a BDI number with the PT-BR comma parser.** The BDI
   stringify lands JSON numbers as DOT-decimals ("49257.5019928") —
   `parse_br_number` would read "13.48" as 1348.0 (the dot is a
   thousands separator there). The BDI readers parse DOT-first
   (`query_engine._bdi_float`), the comma shape only as the fallback.

10. **NEVER land a payload the family filter refuses.** The flagged
    catalog-history tables (extra_catalog · futures_catalog) fail
    CLOSED: a payload that cannot be filtered (missing
    SCTYCTGYNM/SGMTNM, an unregistered spec, the catalog answering
    zero rows, a zero-family verdict over an unknown vocabulary)
    NEVER reaches the DELETE — the day is preserved
    (`skipped_partial`) and the operator's escape is the exact-date
    forced sync, copy-pasteable from the fence's own message
    (`sync('extra_catalog', force=True, date_str='2026-12-17')`).

11. **NEVER violate the standing project rules.** No `.bak` files;
    surgical edits only (never rewrite entire files); never print to
    stdout (MCP stdio corruption — `_progress` prints to stderr,
    flushed); never run network calls in tests (the pins ride
    monkeypatched `httpx.post` responses and stubbed ladders —
    `test_bdi_expansion.py`, `test_bdi_market_size.py`,
    `test_bdi_backfill.py`).

## ALWAYS DO

1. **ALWAYS use `from __future__ import annotations`** at the top of
   every `.py` file (the project convention).

2. **ALWAYS land every flow through the ONE `_upsert_table`.** The
   CSV sync, the bdi_only path, the rescue, the backfill — one
   landing path (the family filter, the RptDt injection and the
   honest `sync_state` row all ride it). The full-snapshot tables
   replace ATOMICALLY (a Final non-empty payload first, then DELETE +
   INSERT in ONE transaction, rollback on failure); the per-date
   tables delete by the RptDt PREFIX (every shape starts with the
   ISO date — a leading `%` could never use an index).

3. **ALWAYS let the payload own the schema.** Columns are created
   from the CSV header / the portal's `table.columns`
   (`ensure_schema`, with ALTER TABLE ADD COLUMN migration); the
   readers discover them via PRAGMA. Never a hardcoded column list.

4. **ALWAYS record an honest `sync_state` row per (table, date)** —
   the LANDED count, never the raw payload size (a family-filtered
   landing announces its kept rows, not the 79K-row catalog it
   walked), zero-listing sessions included: the recorded row_count=0
   is the answer to "what was listed on that pregão", and the
   backfill's have-gate reads those dates too (or it re-walks them
   forever).

5. **ALWAYS honor a user-specified date exactly** (`max_back=1` — the
   exact-date contract) and stamp the WINNING date — the day whose
   payload actually landed, never the requested one. The defaults
   walk back: the CSV token walk 7 days; the bdi_only family 8 (the
   portal publishes after the close — today's row lands in the
   evening); the instruments rescue and the CSV-family fallback 5.

6. **ALWAYS keep the market-size trio's own shapes** ([1.0.0.19]):
   `investor_volume` (SharesInvesVolum) is 5 rows/day, one per
   investor type (Institucionais · Instituições Financeiras ·
   Investidor Estrangeiro · Investidores Individuais · Outros), in
   its own db; `derivatives_mtm` (DerivativesMtM) is the per-series
   curve, ordered by `ClnrDays` ascending (the portal's own
   ordering); `derivatives_daily_average`
   (DailyAverageDerivatives2) is 9 period rows in `ColOrder`'s
   order — `TckrSymb` carries the PERIOD there, not a ticker. None
   of the three carries a session date → the injected `RptDt`; the
   two derivatives tables share derivatives_summary.db (one TABLE
   per BDI table, the lending.db chapter pattern).

7. **ALWAYS send the browser-shaped headers.** B3's WAF rejects bare
   bot UAs with HTTP 400 — the Chrome 127 shape + `Origin`/
   `Referer` (`_HEADERS` in both clients) on every request.

8. **ALWAYS stringify every BDI cell on the way in.** The values may
   carry ints/floats/nulls and BOTH row shapes (the positional list
   AND the dict keyed by column name) — every cell lands as a string
   (`None → ""`, `108 → "108"`), the sync engine's own insert
   contract. One null semantics per table, not two.

9. **ALWAYS use PT-BR for the log and user-facing lines** — and
   every walk line names its OWN table and the date that just FAILED
   (`[b3_sync] lending_balance: no data for 2026-12-19, trying
   2026-12-18` — four force-syncs walk in PARALLEL on startup, a
   bare line belongs to whichever thread printed last), the budget
   lines say "orçamento de 600s esgotado — retoma na próxima sync".

10. **ALWAYS run `py_compile` on changed files before declaring
    done** (`python3 -c "import py_compile;
    py_compile.compile('<file>', doraise=True)"`).

11. **ALWAYS update these docs when a door, a route or the landing
    semantics change** — the docs are part of the contract; the
    portal family's home is [BDI.md](../BDI.md).

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — file map + the CSV flow +
  the ONE landing path.
- [`API.md`](API.md) — the 15-table registry + the zero-session
  fences + the sync commands.
- [`BDI.md`](../BDI.md) — the BDI portal family's own doc: the
  paged→export ladder, the per-(database, table_name) freshness
  keys, the market-size trio.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
- [`B3.md`](../../B3.md) — the domain index + the Sync Routing rules.

---

*Last updated: 2026-12-27 ([1.0.0.42] — full rewrite: the retired
v1.0 paginated-JSON rules out, the CSV bulk + BDI ladder rules in).*

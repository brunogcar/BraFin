"""core/version.py — [1.0.0.47] THE ONE VERSION STAMP.

[1.0.0.47] THE PAINEL-SPEED + THE-REVIEWS-EXECUTED ROUND — the
user's own reports (the Painel "usually timing out to load, getting
worse and worse", the second load still 15-20s; the 💼 port card's
ledger leg 29.5s and 💰 Últimos proventos 22.8s on the same boot; the
bridge's RAPP4 fallthrough "i never even checked RAPPA4 as well";
GARE12 asked again after every restart; PGMN3's heatmap Margens and
Solvência · Renda boxes still blank) + the three frontier reviews of
the 46 commit (openai REJECT · deepseek APPROVE-WITH-FIXES · z.ai
APPROVE-WITH-FIXES — every finding executed and pinned over the real
embedded PostgreSQL, green on all four legs).

THE BATCHED EVENTS WALK (the painel's own root cause — the user's
priority: "priority is external DB for now, make it more efficient,
faster"): the cold painel paid dividends + cotahist-ISIN + DDM per
HELD TICKER per EVENTS WALK, through TWO cache families — the cards
read events_for (with_prices=True default) while the 💼 ledger leg
read with_prices=False, so the same walk was paid TWICE per cold
painel, sequentially inside the card loop, and the cards that do not
render yield-at-ex still paid the full-history cotahist price scan
per ticker. The engine now owns ONE batched walk —
build_canonical_events_many: ONE dividends read (ticker IN), ONE
cotahist-ISIN read (symbol IN), ONE DDM read (ticker IN) for the
WHOLE set, each row-group through the SAME pipeline the single walk
owns (pinned byte-equal); ProventosService.events_for_many serves
the per-ticker cache FIRST (a batch answer warms every single read
and vice versa — pinned), every painel card + the ledger's
_dividend_cashflows + the Proventos view's four joins + the warm
pass ride the batch with with_prices=False (no card renders the
yield), the ISIN read is process-cached (a stable property — the
second read never re-opens cotahist), and the walk's two queries
gained FULL deterministic ORDER BYs (the bench caught two unordered
DISTINCT queries answering different ISINs for the same symbol —
different class lanes, different kept rows). MEASURED over the real
embedded PostgreSQL: the 10-name book's events walk 405ms → 25ms
(16×) — and the user's WAN server pays 3 round trips instead of 3×N
per card family. THE EXTERNAL EVENTS GENERATION: in external mode
the events cache's signature read the LOCAL file mtimes (stale at
best, "?" at worst — an external-only install keeps no files), so
the whole cache served under a 60s TTL and the painel re-paid the
walk every minute (the "second load takes 15-20 seconds"); a finished
sync now bumps a generation counter (webui/services/sync.py's own
finish funnel) that rides the signature — the honest invalidation —
and external mode never downgrades to the 60s "?" TTL. THE CARDS
DISPATCH IN PARALLEL (4 workers, the user's own 💼 order preserved):
the 46 sequential loop answered 22s + 32s + 7s serially for one grid
(the "usually timing out" report); the shared caches (events, ladder
memos, quotes copy-and-swap, snapshots under lock) were already
concurrent-route safe, and the per-card error net + the slow-card
line keep their exact shapes. THE WARM PASS IS ONE BATCH now (the
per-ticker 3-worker executor retired with the batching).

THE CVM DOOR'S THREE 46 DEFECTS (openai's P2-2 + z.ai's F3, both
repro'd): the single-year engines (fca · vlmo · cgvn) CLOSED the
read connection BEFORE zip_unchanged ran (a closed-handle error
swallowed into False — the door that never fires under pytest, and
a use-after-pool-return in production), stamped the zip hash
BEFORE the sync_state INSERT (a FIRST sync had no row to update and
every pass re-parsed), and left the append-only state rows unordered
(zip_unchanged could read the newest row's still-NULL hash). The
door keeps its connection open through the comparison, the stamp
follows the INSERT it belongs to, the reads order by rowid DESC, and
the stamp itself is never fatal (a refused ALTER no longer rolls the
engine's state write back while the parsed rows stay committed —
deepseek's P2-3). DEEPSEEK'S P2-1 (the freshness contract): the 46
skip branch wrote NOTHING, so synced_at froze at the last PARSE and
the Sincronização page called a verified-unchanged year
"desatualizado" the day after the ZIP stopped moving, the boot
auto-sync re-fired it and every "Sincronizar" re-downloaded — a
verified-unchanged check IS a successful sync now: the stamp moves
with the check (all seven engines: dfp · itr · fre · ipe · fca ·
vlmo · cgvn — pinned). OPENAI'S P1 (the destructive empty year): a
structurally valid ZIP whose required CSV carried only a header
parsed to ZERO rows, the engine DELETED the year's data first and
then stamped the ZIP as processed — the year was gone and the door
would skip over its own damage forever. The whole replacement rides
ONE transaction with the zero-row gate: the required CSV either
carries rows or the sync refuses (rollback preserves the old year,
the old hash and the old stamp; the error names it — pinned over the
real FCA engine). THE ROW-COUNT GUARD (openai's P2-6 + deepseek's
P2-2 — the user's own ask: "make sure all the tables are saved
properly to display info on the webui"): the hash proves the ZIP was
parsed, never that the rows it wrote are still there; a hand-deleted
or partially restored year now re-parses instead of skipping over
missing data (the single-year engines stamp rows_synced for every
table the parse wrote — the guard compares COUNTs; pinned).

THE 46 WRITE-LAYER RESIDUALS: z.ai's F1 — the healed compat row's
"keeps metadata + case" was DEAD CODE (the loop iterated the dict
being built, never the fetched rows; the 46 pin passed because its
fixture quoted the CamelCase server-side, which information_schema
preserves natively) — one word (old_row), the folded-server
landmine pinned (the compat row's spelling, NUMERIC(18,4) type text
and default all survive the heal over a FOLDED server table now,
including the column NAME emission); z.ai's F2 — the cursor FACTORY
sat outside the conversion belt (_stmt · executemany's grain · the
write connection's execute/cursor doors · _table_info), so a handle
that died between statements answered the RAW psycopg class no
``except sqlite3.Error`` owns — every factory rides the belt now
(pinned: a closed handle answers the sqlite twin); openai's P2-4 —
the identity guard's own comment claimed "any write that supplies
the identity column by hand" but the rewrite gate returned early for
every INSERT that is not OR REPLACE/OR IGNORE (a plain
``INSERT (id, …)`` left the sequence behind and the NEXT id-less
INSERT answered duplicate key) and the identity probe read
``attidentity IS NOT NULL`` (an empty value is a NON-identity column
in PostgreSQL — the probe could name the wrong column); plain
INSERTs arm the guard, the probe reads attidentity IN ('a','d'), and
both are pinned; openai's P2-5 — the empty-table sequence repair
hardcoded setval(1, false), silently RESETTING a sequence that
legitimately started at 100; the start reads the sequence's own
metadata now (a START WITH 100 table heals to 100 — pinned).
DEEPSEEK'S P3 SET: the fn-call walker never rewrites a table/column
named like a function (INSERT INTO total(...) · t.total members —
the context guard), the privilege head reads the comment-stripped
statement (a ``-- ...`` opener read as a WRITE), julianday(number)
passes the number through (SQLite's own contract), strftime never
silently drops a third argument (the exact-2 gate — verbatim rides
PG's loud error), and date('now', 'localtime') answers Brasília's
today. Z.AI'S F8: the walk's already-healed setval rides its own
savepoint (a refusal poisoned the whole boot's transaction before).
OPENAI'S P3-7: the freshness walk snapshots the running set BEFORE
the DB read too — a job that finished inside the walk re-reads once
(verdicts belong to one generation).

THE USER'S RUNTIME LIST: the BRIDGE's ISIN fallback reads cotahist's
own ISIN for the paper (a name that trades but never paid still
resolves) and the SIBLING pass (the RAPP4/RAPPA4 report: "i never
even checked RAPPA4 as well") — the B3 instruments catalog's prefix
family answers the candidate spellings and each sibling's ISIN rides
the same isin→cnpj index, named in the log line; GARE12's terminal
verdict now PERSISTS (a 7-day JSON beside the data — the 46 filter
was in-memory, so every restart re-asked the dead codes once before
the filter could see them; the re-price pools skip them from the
boot now, the displayed cards keep their own asks); PGMN3's BLANK
BOXES have their honest why — the probe (scripts/r47_valuation_probe
.py) proved the external layer answers BYTE-IDENTICAL metrics over
identical data over a real embedded PostgreSQL, so a blank Margens/
Solvência cell is a DATA shape (the TTM derivation needs the PRIOR
year's DFP annual + the year's ITR quarters for THAT account —
receita = DRE 3.01, dívida = BPE 2.01.04+2.02.01 — while the snapshot
metrics (ROE · ROA · P/L) answer over the same filing): every "—"
cell carries its own tooltip naming the input it misses and where to
sync it, and scripts/r47_pgnx_probe.py answers the whole per-input
map for any ticker against the live server; THE DCF+TIR TABLE WEARS
THE HEATMAP'S OWN BOXES (the user's clarification: "i meant the
boxes that were added to that table on each of those sets of
columns") — Intrínseco vs Preço · Retorno · Âncoras are each its own
bordered card now (the same heatmap_boxes renderer + grid), the 46
verdict coloring rides the flattened {bg, color} cell shape, the
anchors keep their chips (the renderer's value cell learned chips),
the bank fence blanks a pair in place, and the payload namespace
bumped (valuation_intrinsic_v5). The JS family bumps to ?v=222
(app.css stays ?v=209 — no css change this round). THE ⚖️ MUDANÇAS
ZERO CELL (z.ai's F4): a Δ of exactly 0 (both sides declared, the
class unchanged) reads NEUTRAL now, never "−0,00 p.p." in red; the
base.html history comment tells 45's bump truth again (z.ai's F5).

The pg_external rig grew the 47 set (the folded-server compat
landmine; the dead handle at every factory door; the plain-INSERT
identity arm; the sequence's own START; the fn-call context guard;
julianday's numeric pass-through) — 50 pins over the real server; the
incremental file grew the single-year door's own set (the door
fires under pytest; the skip moves synced_at; the row-count guard
rebuilds a hand-deleted year; the header-only ZIP preserves the
year; the ITR skip refresh) — 9 pins; the merge file grew the batch
family (equivalence · one-open-per-catalog · the cache-share · the
ISIN cache) — 29; the suite is 1722 green on the default tier, 1782
on the not-slow tier, 50 on the pgserver tier, 12 tz-sensitive, ruff
clean. NOT TAKEN, ON THE RECORD (z.ai's F6): the chunk-replay
sub-chunking stays (the per-row savepoints are the CORRECTNESS
contract — a failing chunk at row 999 on a WAN server is slow, never
wrong; 64-row sub-chunks can ride a later round if the user ever
sees it); openai's ITR/DFP row-count guard stays un-shipped (contas
carries no year column — the count is neither cheap nor well-defined
there; the repair door is "Forçar reprocessar", and the three
single-year engines — the tables the WebUI reads directly — own the
automatic guard); the two-cursors-one-connection identity-mark race
(openai's P2-4 #3) stays as-is (statements on one psycopg connection
are serialized by psycopg itself — a same-connection concurrent
execute fails loudly in psycopg, it never interleaves; no engine
shares a writer across threads — z.ai's verified analysis).
"""
__version__ = "1.0.0.47"

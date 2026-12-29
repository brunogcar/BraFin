"""core/version.py — [1.0.0.48] THE ONE VERSION STAMP.

[1.0.0.48] THE REVIEWS-EXECUTED + THE-USER'S-CARTEIRA-LIST ROUND — the
user's own reports (the startup's RAPP4 fetch "no idea why"; the Qtd
decimals, the R$/ação colors, the sortable columns, the chart options)
+ FIVE frontier reviews of the 47 commit (claude 1 · deepseek ·
openai REJECT · claude 2 · z.ai APPROVE-WITH-FIXES — every finding
executed and pinned over the real embedded PostgreSQL, green on all
four legs), with the external DB still the standing priority.

THE 47 COMMIT'S OWN GATE REPAIRED (four reviews converged, one line):
the 47 commit shipped the tracked top-level ``scripts/`` probes
without teaching ``EXPECTED_TOP`` — every fresh clone of it went RED
on the not-slow and full legs while the commit message claimed green
(claude 1's P2-1 · openai's P1 · claude 2's P2 · z.ai's F3, all RAN
their repros). The allowlist learns ``scripts`` — the probes are good
diagnostics and stay. THE PARITY LEAK claude 1 named rides with it:
``_B3_TERM_DISK``/``_B3_TERM_MTIME``/``_B3_TERM_DIRTY`` join the
conftest reset tuple (the full-tier parity pin caught the leak and
passed alone).

THE DEAD-CODE CLASS (z.ai's F1 + F2 — the round's own headline): the
47 sibling pass for the user's RAPP4 report called the b3 api
catalog's ONE-ARG ``connect(table_name)`` with the THREE-arg base
shape, every ask raised ``connect() got multiple values for argument
'read_only'``, and the except swallowed it — the fix the round
SHIPPED never ran on any install. Same bug, same round, ten lines
away: ``_b3_catalog_hints``'s ticker hints, dead since 44. Both fixed
by the catalog's own one-arg contract, both pinned with seeded
instruments dbs (the pin whose absence let the TypeError ship — the
root family rule rides with it: deepseek's P3-3, a sibling is the
same ROOT or a root EXTENSION with the same class digit, never a raw
``LIKE 'RAPP%'`` that matches RAPTOR3). THE USER'S OWN STARTUP ASK
(the "[b3_div] Fetching RAPP4… no idea why"): the boot's portfolio-
metadata backfill resolves every held ticker through the bridge's
light door, and a genuinely unresolvable code re-fetched on EVERY
boot (the no_cvm verdict never stamped the map row fresh). The light
door now owns a quiet skip — a no_cvm verdict from the last 24h
answers the honest skip (the explicit Sincronizar and the bulk walk
keep their retries; the sibling fix resolves RAPP4 on the first
retry that matters).

THE ONE THING TO SHIP DIFFERENTLY (z.ai's F4): the 47 determinism
fix ordered the ISIN reads alphabetically — and the alphabetically-
first ISIN of a dual-class symbol is systematically the ON lane
(class digit 3 sorts before 4/5/6), so a -4 (PN) ticker kept the ON
class row (wrong rate) and the DDM merge then counted the JCP
declaration TWICE (0.50 + 0.81 over the honest 0.80 — money-visible
in every 12m-received, TTM DPA and cash-projection surface). The
pick owns the _pick_class_row discipline now: the ticker's own class
lane first (OR/PR/UN), the most recent refdate among equals, the
alphabet only as the final tiebreak — pinned with the dual-class
fixture whose per-class rates differ. THE BATCH'S OWN NET (claude 1's
P2-3): the 47 loop had no per-ticker try, and every caller's
catch-all answered ZERO events for the WHOLE held set when one
ticker's pipeline raised (the page read "no dividends" over a single
bad row); one ticker's failure answers [] for THAT ticker, named in
the log. THE SINGLE-FLIGHT BATCH (openai's P2-3): the 47 parallel
card dispatch could put several workers in the miss branch at once —
each paying its own three-catalog walk before any of them populated
the cache; the misses are RE-CHECKED under a lock now (a barrier of
four workers pays ONE walk — pinned). THE ISIN CACHE'S OWN HONESTY
(three reviews, one seam — deepseek P2-4 · openai P2-4 · z.ai F10):
the key carries the data root (the un-rooted module caches BraFin
has already shipped twice), a FAILED read parks under a 10-minute
NEGATIVE window instead of the process lifetime (a catalog that
comes back a minute later answers — pinned), and a failed chunk
never caches None for its names while earlier chunks' answers
SURVIVE (the 47 shape threw them away with ``got = {}``).

THE CROSS-PROCESS INVALIDATION (deepseek's P2-2 + claude 2's P2,
converged): the 47 external events generation counter is IN-PROCESS
— a sync from ANOTHER process or machine writing the same server
(mcp_server.py, a CLI run) never bumped it, and an external-only
install keeps no local mtime to fall back on. The signature now
rides the SERVER's own newest synced_at across the three events
catalogs (memoized 3s — one read per window, never one per key),
and the finish bump rides EVERY verdict (z.ai's F12 — a job that
dies mid-run may have landed real rows; "failed" without the bump
served 30 minutes of stale over rows that just landed).

THE ROWID→CTID SEAM (deepseek's P2-1 — the one architectural seam
every SQLite pin passed while the user's WAN server misbehaved):
under the external layer ``rowid`` translates to ``ctid``, and ctid
MOVES ON EVERY UPDATE — this very module UPDATEs those rows (the
skip's own stamp refresh), so an older refreshed row could answer
its STALE hash as "the newest verdict". The newest-verdict reads
order by the STAMP now (hash-carrying rows only — a degenerate
stamp-less row never owns the door), the refresh moves ONLY the
newest verdict row (the 47 blanket tied them and re-poisoned
itself), a NULL synced_at heals (deepseek's P3-1 — ``NULL < ?`` was
never true and the boot auto-sync kept re-downloading), a zero-row
stamp answers False and SAYS why (deepseek's P3-2 — the 47 shape
answered True in silence), and the freshness walk's own newest-row
probes order by the stamp too. THE ROW-COUNT GUARD'S OWN ONE-
DEFINITION (openai's P2-2 + z.ai's F9): the 47 guard summed every
table into ONE number (a damaged table compensated by another
passed it) while the STAMP counted every row the parse wrote and the
GUARD counted only the year's rows (a ZIP row carrying a prior-year
reference made count < stamped FOREVER — the engine re-parsed on
every sync). The per-table JSON stamp (rows_json) rides the same
transaction, both sides read the guard's own filtered predicate, and
one damaged table fails the door open to the parse — pinned with
the compensating-damage case. THE _stmt CONTROL-CURSOR HAZARD
(deepseek's P2-3): a cur=None caller's SELECT executed on the
control cursor and the RELEASE that followed answered ``command
status: RELEASE`` — the result set was discarded before the caller
could fetch it; a cur=None statement gets its OWN cursor now, pinned.
CLAUDE 2's P3 BELT: ``with conn:`` owns sqlite's own semantics
(commit on the clean exit, rollback on the raising one), the write
cursor answers ``lastrowid`` (the session's last sequence value),
and ``IFNULL`` translates to its COALESCE twin (no shipped read path
needs either today — the doors exist so the next one that does does
not find a missing attribute). THE TERMINAL SET'S OWN HYGIENE (z.ai's
F8 + deepseek's P3-4): the flush owns EXACTLY the names it read when
it started (the loser's ``.clear()`` of a concurrent pool build
dropped the winner's unflushed verdict), a SUCCESS forgets the
persisted 7-day verdict in the same pass (a code that becomes
quotable heals immediately — the displayed cards were never
filtered), and the whole mechanism now owns its pins (z.ai's F6
audit: it shipped with none).

THE VACUOUS-PIN REBUILD (z.ai's F5 — three of the 47 round's own
"pinned" claims would not have caught their regressions): the two
synced_at pins BACKDATED the clock so the refresh's own guard
no-opped (the assert passed on the original parse stamp) — the
clock moves FORWARD now (parse at T0, skip at T1, the stamp must
EQUAL T1); the sequence-START pin never called the repair (the
fixture's untouched start served id 100 — the 46 hardcode passed
too) — the pin drives the boot walk over an EMPTIED table whose
sequence legitimately sits past 100 and asserts the next id is 100.
THE EQUIVALENCE PIN'S OWN FIXTURE (z.ai's F7): the 47 pin walked
names the fixture never seeded ([] == [], a self-delegation besides)
— it drives the SEEDED dual-class shape now, the lane choice itself
a contract.

THE USER'S CARTEIRA LIST: the Qtd columns render WHOLE shares
(decimals=0 always — the is_integer()/tolerance shapes answered
"3.300,00" over a split-factor float residue; "on brazilian exchange
there no fraction of stock"); the R$/ação cells wear the DPA chip on
the Agenda, the Recebimentos and the Eventos recebidos (the same
salmon → blues range every proventos table wears); the Situação
headers align RIGHT with their own data (the td:last-child rule they
never matched); the presumido ✓ became the yellow ⚠️ (not confirmed
yet — the green ✓ belongs to CONFERIDO and the conferir button's own
checkmark); EVERY listed table gained sortable columns (the 📅
Próximas datas, the 📥 Recebimentos, the 📅 Mês a mês, the 📋 Eventos
recebidos, the 🪙 Por ativo, the Sustentabilidade, the Atribuição,
the Insiders, the 💰 Caixa, the Projeção 90d — the generic
val-sortable delegated listener with its PT-BR parsers, one class
per header); the Maiores contribuições header aligns right and every
ticker in the data wears the ticker pill. THE CHART OPTIONS: the
evolução-live-mensal pane owns a granularity bar — 📅 Diário (the
per-pregão series of always) and ⚡ Intradiário (the month's 15-minute
bars, every day continuous — one Yahoo range=1mo call per symbol
over the book's own qty-at-date grid, the gêmeos applied from the
month's first bar, its own lazy payload and disclosed basis); the
evolucao-live-anual pane owns the period selector (Tudo · 10A · 5A ·
4A · 3A · 2A · 1A — the walk's own window, the header naming it).
THE PGMN3 HEATMAP (the user's "STILL BLANK, no data, nothing, seems
you deleted when you created the boxes"): the Margens and Solvência
· Renda cells now fall back to the LATEST period where the metric
answers — the TTM derivation reads the metric's own accounts across
the prior-year DFP annual + the current ITR quarters, and when
those quarters are not synced the 47 cell read "—" over data the
CLOSED years carry; the box fills with the most recent period that
answers, the cell's tooltip naming it (never a silent
TTM-presented-as-current).

The pg_external rig grew the 48 set (the ctid-proof verdict read
under UPDATEs; the cur=None statement's own cursor; the boot walk's
emptied-sequence start; the write connection's own surface; the
IFNULL translation) — 55 pins over the real server; the incremental
file grew the per-table guard set (the compensating damage; the
prior-year reference; the NULL heal; the zero-row stamp) — 13; the
merge file grew the concurrency family (the single-flight batch; the
per-ticker net; the external sig's server stamp; the ISIN negative
window; the class-affine pick; the batch equivalence over the
seeded dual-class shape) — 39; the bridge file owns the sibling
pins; the static file owns the user's carteira lines; the offline
file owns the agenda payload + the window + the month-intraday
shape. The suite is 1744 green on the default tier, 1804 on the
not-slow tier, 55 on the pgserver tier, 12 tz-sensitive, ruff clean.
The JS family bumps to ?v=223 (app.css stays ?v=209 — no css change
this round). NOT TAKEN, ON THE RECORD: deepseek's P3-5 sub-chunk
replay (the per-row savepoints are the CORRECTNESS contract — the
WAN tail can ride a later round if the user ever sees it); COLLATE
NOCASE's general translation stays (43 already removed the only
shipped call; a general pass risks more than it buys); claude 2's
CVM repair tools stay file-bound (nothing calls them automatically
and the recovery door is the migration's own --refresh).
"""
__version__ = "1.0.0.48"

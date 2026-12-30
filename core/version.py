"""core/version.py — [1.0.0.55] THE ONE VERSION STAMP.

[1.0.0.55] THE USER'S-OWN-RULES + THE TWO-FRONTIER-REVIEWS BUG HUNT —
the user's own reports (the Posições foot "Totals are not aligned
with columns … not all columns should have total at the bottom" —
qtd · PM (the composite average by the quantity of stocks) · total
original · total hoje · lucro · div. (12m) · div. (total); the
proventos "i received more proventos and bar to goals, didnt get
updated"; the radar's second styling round — "colors are too bright
in column nota, just display the score like 35 or 100 and tooltip
with boa, fraca neutra" + "Métrica-chave column, instead of heatmap
here, apply individual color schemes for the metrics if applied,
like p/l, roe, etc"; the export "isnt seting font colors like on
the table for the columns i set with positive green and negative
red"; the macro card's third round — "i want that card to fit the
data in 2 col 2,5 rows, that should be default size for that
card … right now if its smaller than 4 cols it moves the 3rd row
and so on downwards"; the two PNGs the user uploaded) + the TWO
frontier reviews of the 54 commit (openai REJECT over the CAD
restart path · z.ai read-only with withheld verdict — every
P1/P2/P3 executed whole, each finding its own pin) + the general
bug hunt the round asked for.

THE POSIÇÕES FOOT'S OWN RULES: every total renders UNDER ITS OWN
column (one td per visible column, exactly the head's own shape —
the 53/54 foot packed the totals as a trailing block after a
colspan label, so they sat under the LAST columns whatever the
visible set), and ONLY the columns a sum MEANS something on own a
total — Qtd · PM (the composite average by quantity: Σcost ÷ Σqty,
never the average of the per-row PMs) · Total Original · Total Hoje
· Lucro $ · Div. (12m) · Div. (Total). The per-share price, every
% column, YOC and Peso stay blank — a sum there would lie. The
server sends the same keys the POS_COLS catalog owns, and the 💾
exports carry the SAME columns under their own headers.

THE PROVENTOS GOAL BARS: the math is verified to MOVE with new paid
events (the round's own repro pin — received_12m/pct/ytd/pct all
shift with a second paid event), so the page's OWN staleness owned
the report: the pane loaded ONCE per view switch and a page left
open never saw a payment date pass or a dividends sync land. The
pane owns a 60s tick now (ONE interval, the 49 liveHist rule — a
re-render replaces, never adds; it self-clears when the view moves
on and skips while the tab is backgrounded).

THE RADAR TABLE'S SECOND ROUND: the Nota cell is PLAIN score text —
no fill, no suffix — and the faixa (Boa/Neutra/Fraca) rides the
tooltip with the régua; the métrica-chave value wears the metric's
OWN Google-Sheets ladder (P/L → the multiples hill · ROE → the
profitability blues · Liq. corrente → liquidity · D/E → leverage ·
Marg. líq. → margins — negative equity paints NOTHING, "Baixa
dívida" over a NEGATIVE patrimônio would read exactly backwards;
Receita 1A owns no ladder and stays plain, "if applied"), the same
chips the Comparação grid wears, with the ladder's range on the
tooltip.

THE EXPORT'S OWN COLORS + THE REVIEWS' EXPORT FIXES: the XLSX and
the HTML paint the sign colors the table wears (the signed family —
Lucro $ · Lucro % · Div. % · YOC — +green/−red; the plain money
family only −red), the HTML renders percent columns as percentages
(a profit_pct_raw of 0.125 read "0,1250" where the table reads
"12,50%" — openai's P2), every text cell is html-escaped (openai's
P2), fmt is VALIDATED (a ?fmt=csv answered XLSX bytes under an
.html filename — openai's P3), ?cols= de-dupes (z.ai's F1), the
all-totals export owns its label again (XLSX: a separate bold
label row so the numbers keep their cells; HTML: the "Total: "
prefix — openai's P2), a service-level _error answers as the error
(z.ai's F4) and the header reads the page's own pretty scope label
(z.ai's F5 — "Usuário a1b2c3d4e5" retired).

THE MACRO CARD'S THIRD ROUND: the default size is 2 cols × 2,5 rows
(server seed + client mirror + the ⚙️ manager's new-widget
inheritance), and the internal grid rides THREE columns at EVERY
card width — the 53 two-column grid wrapped each family's third
cell under the first whenever the card read under ~4 dashboard
columns, pushing the rows down past the band; the spacing tightened
with it (gap 2px, the dividers' own padding) so the four family rows
fit the 2×2,5 band whole.

THE CAD LEDGER ACROSS RESTARTS (openai's P1, the round's REJECT):
the terminal ledger is in-memory, so a cad that FAILED in a previous
process left no trace and a boot-clean service answered "ready" to
a bridge click — the engine's existence gate then read the
populated-but-stale cad.db and the bulk marker stamped the source
fresh over data the failed refresh never wrote. When the ledger is
SILENT for a dependency, the dependency's OWN durable freshness
marker answers now (get_freshness + the sync.stale_hours window):
stale or absent → the honest "dep_stale" defer ("sincronize o CAD
primeiro", never "FALHOU" — nothing failed in THIS process); fresh
→ ready (the skipped-but-current cad and the fresh-skip chain case
never see a spurious 15-minute defer). A process-local verdict
still wins over the marker. THE FORCE-FAIL LEDGER (openai's P2): a
persistently-raising _finish_job sent the unwind down the direct
fallback, which freed the registry but never wrote the terminal
ledger — a cad failure that rode it read "ready" at the barrier;
the fallback writes the ledger under the same lock now. THE
DIAGNOSTIC CLASSIFICATION (openai's P3): a raising external
sqlite_master read answered "tabelas ausentes" (the empty-catalog
costume); it answers the honest "leitura do catálogo falhou" now —
an EMPTY schema still reads missing-tables, only a RAISING read
detours. THE DCF UNIT (openai's P2): the blocker says "leituras
TTM" — the dates the walk counts are the TTM observations each
ITR/DFP filing date carries, never calendar-annual samples, and the
median's contract names its window. THE DEAD-BRANCH DETECTOR
(openai's P3): the literal-only contract — `if (false)` · `if
(true)` · `if (!0)` · `if (!1)` · `if (0)` · `if (1)`, the literal
ALONE inside the parens — `if (true && ready)` is a LIVE condition
and reads clean again (the false-positive counterexample carries
its own pin). THE WINDOWS DECODE (openai's CI caveat): the stamp
pin's git read decodes UTF-8 with replace — the CP1252 reader
thread's UnicodeDecodeError warning is gone.

THE FOUR HONEST-UNBUILT ITEMS STAY UNBUILT (the user's "did you add
those?"): the ETF policy rung and the bank DRE mapping still wait
on source data the syncs don't carry (CVM's fundos tables · the
banks' DF Consolidado line codes — building the UI first would
render question marks dressed as numbers), the OData catalog door
still waits on the external-DB round that precedes it, and the
browser-level panel tests still contradict the suite-shrink policy
(the JS gate + the payload contract walks own the coverage) — all
four stay on the record, none hidden.

[1.0.0.54] THE DOCKER-QUIET + POSIÇÕES-EXPORT + THREE-REVIEWS ROUND —
the user's own reports (the docker log's three lines — ``relation
"contas" does not exist`` on every company page, ``column "row_count"
does not exist`` on every painel load, the ``invalid length of
startup packet`` noise; the posições export asks — "remove
(recomendado)", "remove jpg", "add export to xslx", "add export as
html", "to export exclude the 🔍✅❌", "💾 add text to icon -
Exportar", "also add 🗑️ to hide column", the ⠿ drag rows "make like
the ⚙️", the header's own drag; the intradiário axis report "you
removed all the dates but the first 01/12, i want the dates, i just
didnt want the clock 10:00"; the radar table's "colors are too
bright in column nota — make the color scheme like the heatmap", the
Métrica-chave "name align left and data align right … also apply
respective color scheme to the data VALUE", the pair's boxes "same
size as Radar de Valuação"; the Windows CI flake the user's own
runner caught) + the THREE frontier reviews of the 53 commit
(claude 1 · claude 2 · z.ai — every one APPROVE-WITH-FIXES, every
finding executed whole, each with its own pin).

THE DOCKER QUIET PROBES (the user's own docker log — PostgreSQL LOGS
the failed statement, SQLite answered the miss silently): only DFP and
ITR carry a ``contas`` table, so the all-eight probe raised six
server-side ERROR lines per company page — the six contas-less
sources answer "" without a query now and dfp/itr pre-check the
table through the compat ``sqlite_master`` before the MAX; a server
whose ``sync_state`` was written by an older schema (the table
exists, the ``row_count`` column does not) answered one ERROR line
per painel load — the column is pre-checked through the compat
``PRAGMA table_info`` in BOTH modes (the external twin with it). The
``invalid length of startup packet`` line is the server naming a
NON-PG client on its port (an HTTP healthcheck/proxy/monitor —
BraFin's own connections all ride psycopg's wire protocol; the only
raw socket in the repo is pg_probe's one-shot TCP leg, which sends
zero bytes) — explained on the delivery page with the fix.

THE POSIÇÕES EXPORT ROUND: the 💾 menu carries PNG · XLSX · HTML
(JPG retired, "(recomendado)" retired) — the XLSX rides openpyxl
with REAL numbers (the payload's raw twins — an Excel text-paste
would kill the user's own sums), per-column number formats, the
Total row, the scope + date in the header; the HTML is a
self-contained styled table that opens anywhere; both ride the SAME
positions() payload the table renders (one source of truth) and the
client passes ITS visible column list — the actions column 🔍✅❌ is
not a column of the 🧱 catalog and never rides. The 🧱 popover gains
the 🗑️ (the same lane as unchecking, the same last-column guard) and
the ⠿ drag rows (the ⚙️ Colunas manager's own grammar — the handle
stays fixed, the label slides), the table's OWN header is draggable,
and the sort state SURVIVES the rebuild (the rebuild's wipe of
data-sort-col was the 53 shape). The all-totals foot rides the
label INSIDE the first total cell when every visible column is a
total column (the off-by-one the 53 Math.max papered over), and an
EMPTY store is never saved (unchecking the last column fell back to
the FULL default — the boundary inverted).

THE INTRADIÁRIO DATES BACK: the 53 running-dedupe consumed the dates
autoSkip's hidden ticks never painted (only 01/12 survived) and its
``_lastIntraDate`` never reset between redraw cycles (a single-date
month lost its only label on resize). The axis reads the DATES the
way the Fechamento chart always did — one date label per bar via the
labels' own map, autoSkip spacing them, the clock staying on the
tooltip's full stamp.

THE RADAR TABLE'S OWN ROUND: the Nota cells drop the 52 SOLID chip
fills for the heatmap's own translucent palette (rgba(…,0.2) bg +
the saturated text — the same color language the Heatmap de Valuação
speaks), the métrica-chave cell is a NAME/VALUE pair (the indicator
name LEFT, the value RIGHT in one justified line, the value wearing
the metric's own heat — {kv: {label, value, heat}} over the radar
ledger's thresholds), and the pair's chart+table boxes stretch to
the same height (the explanation card reads as the chart card's
equal, not a box that quits early).

THE THREE REVIEWS, EXECUTED WHOLE (claude 1 · claude 2 · z.ai, all
APPROVE-WITH-FIXES on the 53 commit 3ead672):
· claude 1's P2 + z.ai's F2 — THE LEDGER OWNS THE ANSWER, NOT THE
  CLOCK: the 53 verdict gated on ``term[1] >= since`` (the bridge
  job's own registration stamp), so a cad that failed BEFORE the
  manual click read "ready" and the click built bridge over the
  stale cad.db (the engine's availability gate checks EXISTENCE,
  not freshness — the bulk marker stamped the source fresh over
  data the failed refresh never wrote). The ledger is LAST-OUTCOME:
  a failed/deferred tail defers whatever the clock says, a later
  success overwrites it; the ``since`` stamp and its _job_reg
  registry retired with the rule that needed them. Pinned: the
  two-row table (fail-after-queue defers, fail-before-click defers
  too) + the overwrite half (a later cad success lets the next
  click RUN).
· claude 1's P2 + claude 2's P2 — THE FLAKY PIN (each RAN it, full
  -run red, green alone): the class patch caught calls from a
  LEFTOVER worker of an EARLIER test's SyncService whose engine run
  landed in the pin's counter. The fake ignores every call that does
  not belong to THIS service. And the user's own Windows CI runner
  caught the same class in the disk verdict read — time.time() ticks
  at ~15.6ms there, the 47 filter demanded a STRICTLY positive
  ``wall - epoch``, and a write+read inside one tick dropped the
  very verdict it had just flushed (the restart read answered
  set()). The window is the REAL-epoch junk guard + the TTL's own
  bound, both directions. Pinned with the frozen clock.
· claude 1's P3 + claude 2's P2 + z.ai's F6 (three reviewers, one
  finding) — THE DCF FALLBACK LABEL LIED: the 53 tag said
  "histórico < 5 anos" but the model also refuses when 5 years of
  history carry fewer than 3 POSITIVE-FCF periods (a cyclical
  loss-maker) and when the inputs are missing. The walk ANSWERS ITS
  BLOCKER now (normalized_fcf_blocker_at — "menos de 3 períodos
  anuais em 5 anos" · "menos de 3 períodos com FCF positivo em 5
  anos" · "ações/FCO/FCI indisponíveis") and every fallback label
  reads it; intrinsic.py's opening names the branch it rides.
· claude 1's P3 — THE COLUMN STORE'S OWN KEYS: v.filter(k =>
  POS_COLS[k]) let "toString"/"constructor" and DUPLICATES through —
  hasOwnProperty + de-dupe.
· claude 2's P3 — THE DEAD-BRANCH DETECTOR: ``if (false) { … }``
  inside a renderer passed all 8 gate tests (a paste hidden where
  no ledger can see it). The harness walks the MASKED source and
  names every literal-true/literal-false condition — a shipped
  module carries none.
· z.ai's F1 — THE TWO BELTS THE 53 ROUND MISSED (+ the ship-it
  differently's own grep, which found a SIXTH): _run_file_chain's
  except and trigger_sync_all's chain-start unwind still called
  _finish_job directly (a throwing _finish_job killed the belt —
  the remaining members stranded "queued" — and the route-handler
  thread re-raised it as a raw 500, the exact 1.0.0.33 contract
  violation). _fail_owned_members owns both now: one member's throw
  never kills the rest, never re-raises out of the route. And the
  grep rule found the tail the two belts hid — _run_sync's OWN
  except-path rode _finish_job directly too, so a dead primitive
  escaped into the member's caller and left THAT one "running" (the
  stranded class); it rides _force_fail_job now. Pinned three ways.
· z.ai's F3 — THE KEYWORD BRANCH ON KEYWORD-NAMED PROPERTIES:
  ``x.return / 2`` and ``x.void/2`` masked as REGEXES (the
  dot-clear of the run was undone when the run completed at the
  space). A wordIsProp flag suppresses the keyword verdict for
  property runs. Pinned in the harness's own self-test.
· z.ai's F4-a — THE DESTRUCTURING DEFAULT DROPPED THE WHOLE
  PATTERN: ``const {a, b = 2, ...rest} = x`` declared NOTHING (the
  lazy default-strip ate the head). The pattern regex runs first
  now; the claimTarget counterexample joins the self-test.
· z.ai's F4-b — THE DOUBLE FETCH, BRANCHED AT THE CALL SITE: every
  non-tick loadLiveHistory('mensal') fetched the daily payload and
  THEN delegated in intradiário mode; and the mode click
  replaceState'd where the commit said "pushed" — the click PUSHES
  now (Back walks the two mode URLs the 53 round promised).
· z.ai's F7-d — THE STAMP-WRITE SWALLOW: a failed migrate_pg stamp
  write answered "nada a fazer" on the next boot (a lie) — the
  failure is named on stderr from the belt.

The suite: default tier green, the not-slow tier green, both
clock-shift legs green, ruff 0.17.7 clean, the JS gate green (9
files parse, the runs + the self-test + the dead-branch detector).
The JS family bumps to ?v=229, app.css to ?v=213 (the static pins
own the discipline).

[1.0.0.53] THE REVERT-AND-REVIEWS + THE POSIÇÕES-COLUMNS ROUND — the
user's own reports ("you created subtabs, i dont think thats necessary
for that page, i just asked you to color code and aligh one table —
with those changes still aplied, revert to just 1 page"; the posições
table's column settings + the dividend/peso columns + the image
exports; the evolução-live 💾 + the Fechamento/Intradiário URLs + the
date-only intradiário axis; the painel list — the Simular dot moved to
the LEFT, the macro card's own 2×4 flat grid; the roadmap pick #4 —
"DCF — one model, not two"; "explain better each of the Honorable
mentions not picked"; "check the other LLMs reviews, asked more
frontier models this time"; "i also want you to review the commit";
"now its general bug hunt and improvements") + the TWO frontier
reviews of the 52 commit (openai REJECT · z.ai APPROVE-WITH-FIXES —
every P1/P2/P3 executed whole, each finding its own pin) — see the
1.0.0.53 commit message for the full account.
"""

__version__ = "1.0.0.55"

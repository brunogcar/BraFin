"""core/version.py — [1.0.0.53] THE ONE VERSION STAMP.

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
every P1/P2/P3 executed whole, each finding its own pin).

THE VALUATION REVERT: the 52 tabs are GONE (the payload is FLAT
again — no tabs key, the renderer walks the one page, the contract
walk retired the shape with its own label bug) while the 52 STYLING
the ask was actually about stays — the radar's explanation table
beside the chart, the Nota heat cells, the Por quê left column, the
pair's card surface. The cache namespace bumps v9 → v10.

THE DCF, ONE MODEL (roadmap #4): the headline "DCF Valor Intrínseco"
and the sensitivity table's Base scenario are ONE number now — the
5Y-median normalized FCF model is CANONICAL, TTM-FCF the LABELED
fallback (< 5Y of history), the model's core moved into the metrics
module (dcf_intrinsic_value.py — the headline, the financials
indicadores and the dashboard all read the same functions, so they
can never drift apart again), and the margin of safety follows (it
reads this value).

THE POSIÇÕES TABLE'S OWN ROUND: the 🧱 column settings (show/hide +
order arrows, localStorage-persisted — the ⭐ Colunas manager's own
grammar) + FIVE new columns (Div. (12m) · Div. (12m) % ÷ Total
Hoje · Div. (Total) · Div. (Total) % ÷ custo · Peso — the allocation
report's own LONG base) in the user's own default order, the 🟢
live-dot moved BEFORE the price pill, the dynamic Total foot, and
💾 the table as PNG/JPG (a canvas painter over the theme's own
colors — the price pills' bands and the ticker pills' hues).

THE EVOLUÇÃO-LIVE ROUND: 💾 on every live chart (⚡ Diário · 📅
Mensal · ⚡ Intradiário · 🗓️ Anual — the Chart.js canvas over the
theme's background, PNG preferred), the 📅 Fechamento and ⚡
Intradiário modes reach the URL (evolucao-live-mensal-fechamento /
-intradiario — the perf:live family's fourth level, pushed on the
pill click and honored on load/Back/Forward), and the intradiário
axis shows the DATE only (01/12 — the clock retired from the axis,
kept on the tooltip).

THE PAINEL ROUND: the 🧪 Simular card's price provenance dot LEADS
the price (the muted "informado" text stays after — it is a label,
never a dot); the 📊 Indicadores macro widget rides a FLAT cell grid
(two internal columns — no per-family row wrapping a dangling third
cell under the first), the number fonts a step smaller (the whole
twelve-cell read fits), and the card's DEFAULT SIZE is the user's
own 2 cols × 4 rows.

THE TWO REVIEWS, EXECUTED WHOLE:
· openai's P1 — A FAILED CAD SATISFIED THE BARRIER (the release
  blocker): _finish_job frees the running mapping on EVERY terminal
  outcome, so a FAILED cad read "not live" and bridge ran against
  the stale cad.db, its bulk marker stamping the source fresh over
  data the failed refresh never wrote. The barrier answers VERDICTS
  now (ready · timeout · dep_failed) over a terminal LEDGER (each
  source's last outcome + monotonic stamp): a dependency that failed
  after the bridge job's own registration DEFERS the leg (the
  engine never runs a byte, the marker is never touched), a partial
  cad lands rows and PROCEEDS (the three-way verdict's own rule).
  Pinned: the failed-cad defers, the registry frees for the retry.
· openai's P2 — THE BARRIER WAITED HOLDING THE LOCKS: the wait
  happened INSIDE _run_sync, after the manual door took the host
  slot and the file lock, so a bridge waiting up to 15 min on the
  CVM chain's cad blocked manual b3-isin on the SHARED isin_index.db
  lock and the listados portal's manual slot. The wait moved BEFORE
  every lock (manual door: before the slot; chain turn: before the
  member's file lock; promotion: refuses instead of promoting),
  _run_sync keeps only an INSTANT recheck (the dispatch-registration
  window — a cad that started in it defers the leg, never a wait
  holding the locks). Pinned: a waiting bridge blocks NOBODY (the
  isin sibling's engine runs while it waits).
· z.ai's F-7 — THE DEFER READ AS FALHOU: the 52 defer painted the
  red FALHOU over a retry notice; the deferred leg is its OWN
  verdict now (deferred — the SSE line, the blue tone, the honest
  ADIADA label; the marker untouched, the stale-only pass retries).
· z.ai's F-1 + openai's P2 — THE WALK DIED MID-LOOP (PROBED on a
  real PG 17 by z.ai: to_regclass RAISES InsufficientPrivilege on a
  no-USAGE schema, never NULL; information_schema.schemata HIDES
  the schema; the raise had no per-schema catch): one other
  application's locked schema killed the walk — every schema after
  it silently lost its index maintenance, no stamp, nothing named.
  A schema that refuses the probe is its OWN named failure now and
  the walk keeps walking; the dead 52 schemata probe retired for
  pg_catalog.pg_namespace (the catalog that ALWAYS lists the
  schema). Pinned by the TWO-ROLE RIG (the standing rule this round
  earns: every privilege-shape claim ships with a second role on
  the real server — a locked schema names itself AND the healthy
  schema after it still gets its index).
· z.ai's F-2 + openai's P2/P3 — THE MEMO'S SIGNATURE: the 52 twin
  rode the IN-PROCESS events generation (a sync from mcp_server.py
  or a CLI run never bumped it — forever-stale in direct-write
  external mode) and busted on EVERY finished sync (an unrelated
  DFP/CAD/DDM landing rebuilt the ~169k-row maps for nothing). ONE
  builder owns the story now: the resolved PATH (a root switch with
  the same mtime/size served the previous root's maps), the
  WAL-AWARE file twin, and the instruments catalog's OWN server
  stamp (external mode only — cross-process, catalog-scoped).
  Pinned: hit/copy, no-bust-on-unrelated, root identity, stamp.
· z.ai's F-3 — THE BATCHED LIQUIDITY READ HAD NO PIN: the 52
  rewrite's equivalence was proven by probes OUTSIDE the suite.
  Pinned against hand-computed windows (a twin-shared date + an
  F-solo date + a DIR/REC-only session + a zero-volume print + a
  70-only leilão session + two 60-only sessions: vol20 = 3300/20,
  traded20 = 17 of 20, the days trio, the thin flag).
· openai's P2 + z.ai's F-4 — THE JS GATE'S DEAD BRANCH: the 52
  keyword condition gated on prev === ' ', but prev is only ever
  assigned NON-whitespace — a regex after return read as division,
  its quotes/braces mis-bounding the extracted body (two PRODUCTION
  sites carry the shape today, passing by luck). The keyword branch
  reads the NEAREST identifier run now (a dot clears it — property
  access stays division); pinned with a quote inside the class
  right after return.
· openai's P3 — THE DESTRUCTURING OVER-CLAIM: the 52 walk claimed
  EVERY identifier in a pattern, so a property KEY ({labels:
  localLabels} claimed labels too) HID a genuine free reference
  from the ledger. The parser is CONSTRAINED now (the value side of
  key: target, the shorthands, the rests, the left of a default,
  nested patterns; anything unparsed is SKIPPED — under-claiming is
  the safe direction). Pinned both directions.
· openai's P3 + z.ai's F-5 — THE BELT'S OWN BLIND SPOT: a
  _finish_job that PERSISTENTLY raises left the job "running" (the
  swallow answered the stranded dict, every later click
  already_running until restart). The unwinds ride _force_fail_job
  (the direct under-the-lock stamp when the primitive cannot land).
  Pinned by fault injection.

THE HONORABLE MENTIONS, EXPLAINED BETTER (the user's ask) — on the
delivery page: the ETF policy rung + the bank DRE mapping (source
data the syncs don't carry yet — honest unbuilt, not effort), the
OData catalog UI door, the browser-level panel tests.

The suite: default tier 1802 green (50.8s), the not-slow tier 1921
green (91.8s — the full tier rides the real embedded PostgreSQL, 58
pins in the external file), BOTH clock-shift legs green (+8: 1802 ·
+400: 1802), the tz-sensitive smoke 12 green, ruff 0.17.7 clean,
the JS gate green over two modules. The JS family bumps to ?v=228,
app.css to ?v=212.
"""

__version__ = "1.0.0.53"

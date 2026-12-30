"""core/version.py — [1.0.0.52] THE ONE VERSION STAMP.

[1.0.0.52] THE TABS + THE FIVE-REVIEWS + THE EXTERNAL-DB-MAPS
ROUND — the user's own reports ("page still confusing without tabs
to each section, to split the content, its harder to check one big
page, i prefer with tabs, with everything in their place, i asked
you last time and you didnt do"; the painel list — the Simular
card's "instead of ao vivo, use dots with colors like the other
cards on painel", the macro card's delta "below the %" + "swap
places of the (12m) and (ano)" + "try make that card fit on 2
cols"; the radar table's box/Por quê-left/Nota-color asks; the
anual legend "now the letters font are black, and since im in dark
theme, normally i think is grey"; "check the other LLMs reviews,
asked more frontier models this time"; "i also want you to review
the commit"; "priority still is external DB for now, make it more
efficient"; "still almost 1800 tests and over 4 minutes, still
alot"; "lint / pytest errors") + the FIVE frontier reviews of the
50+51 commits (claude · deepseek · openai · claude 2 · z.ai — the
widest review round yet) executed whole, with every P1/P2 the
reviews agreed on closed and pinned.

THE VALUATION TABS (the user's SECOND ask on the same page — the
51 side-by-side boxes stayed, the page itself stayed one huge
scroll): the overview payload carries ``tabs`` now — Indicadores
(the four heatmap boxes) · Radar (the chart + its explanation
table, the 51 pair intact inside its own pane) · Mercado &
Resultado (the five 49 boxes) · Balanço & Ações (the 51 pair) —
rendered through the SAME val-subnav pills the Múltiplos/
Fundamentos subnavs own (KPI cards stay above the pills, the
page's summary always visible). The FLAT ``sections`` list stays
in the payload byte-for-byte (the public API contract is
unchanged); the contract walk validates the tabs shape; the JS
gate grew a SECOND MODULE (renderValSubtab runs with both payload
shapes); the cache namespace bumps v8 → v9. The radar's own
explanation table wears the styling the user asked: the Nota cell
rides the heat contract with the band's status colors (Boa green
· Neutra amber · Fraca red — solid fills, white text, high
contrast on both themes), the Por quê column reads LEFT (the
{left: true} contract — and the cell vocabulary finally admits the
``left`` key the 1.0.0.42 round shipped without whitelisting), and
the pair's table side owns the CARD surface (bg-card · border ·
radius — the box the other tables wear).

THE PAINEL ROUND: the Simular card's price provenance joins the
app's live-dot vocabulary (green ● = the live chain answered, red
○ = the last close, the muted "informado" text stays for a typed
price — the "ao vivo"/"último fechamento" text suffixes the user
asked to retire); the macro widget's delta rides its OWN block
line under the value (the inline suffix bloated the cell past the
2-column card width — the card fits its painel-w-medium again)
and the inflation families read mês · ano · 12m (the user's own
swap; the juros trio keeps its order).

THE ANUAL LEGEND + THE EMPTY-YEAR SELECTOR: the 51 custom
generateLabels painted its items BLACK on the dark themes —
Chart.js 4.4 draws each custom legend item's text with the item's
OWN fontColor (a custom generator that omits it paints the canvas
default), and every custom item carries the theme grey now; the
51 empty-anual read lost the Tudo·10A…1A selector exactly when it
was the way OUT of the empty year (z.ai's F-2) — both bars render
in every state.

THE FIVE REVIEWS, EXECUTED WHOLE:
· THE PROMOTION'S OWN START-FAILURE UNWIND (all four reviews that
  read the 51 promotion named it — deepseek's P1, openai's P2,
  claude's P2, z.ai's F-1, three RAN the shape): the 51 promotion
  flipped the job to running BEFORE Thread.start() and its except
  only released the locks and RE-RAISED — on a start failure the
  job sat "running" with no worker, every later click answered
  already_running, the chain skipped the member, and the raise
  escaped into the route as a raw 500. The 1.0.0.33 contract owns
  the promotion door now: fail the job honestly, tell the SSE
  stream, release both locks, never re-raise (a belt covers the
  whole promotion; the pinned class-ownership test injects the
  exact start failure and asserts the retry works).
· THE BARRIER IS THE WORKER'S OWN PRECONDITION (claude's "one
  precondition that both the chain and the promotion go through"):
  the 51 await lived only in the chain worker, so a manual click or
  a PROMOTED bridge skipped it and ran against a mid-refresh cad —
  the barrier moved INSIDE _run_sync (manual · promoted · chain
  doors all go through the one check), and the timeout FAILS
  CLOSED (openai's P2 + claude's P3: the 51 wait returned
  silently after 15 minutes and the availability gate checks that
  CAD EXISTS, not that the refresh FINISHED): the timed-out leg
  DEFERS with the named PT-BR line, the engine never runs a byte,
  the marker is never touched, the stale-only pass retries later.
  Both hardenings are pinned (the 51 barrier pin grew to drive the
  REAL _run_sync — its old fake pinned only the call it had placed
  itself, the dead-pin class).
· NEGATIVE EQUITY NEVER SCORES ABOVE 100 (claude 2's P1, RAN: a
  D/E of −4.0 answered 233/100 and the band read "Boa" while the
  table beside it said more debt means a lower score): ONE
  clamped, sign-aware inverse normalizer shared by the chart and
  its ledger — a negative D/E is NEGATIVE EQUITY (debt above the
  entire book), the worst read on the axis: score 0, band Fraca,
  and the why names the patrimônio negativo.
· THE JS GATE'S OWN GAPS (deepseek's P3 + openai's P2 + claude's
  P2 + z.ai's F-3, every one RAN or read against the 51 harness):
  the mask now knows REGEX LITERALS (a /}/ flipped it into string
  mode and mis-bounded the extracted body) and NESTED TEMPLATE
  LITERALS (interpolations ride a stack); the declared-names walk
  claims the SECOND+ declarator of a var list and every
  destructuring pattern identifier; the scope's set trap RECORDS
  writes (the read-only ledger let an undeclared write pass all
  three gate tests); and the gate grew its SECOND MODULE — the
  valuation renderer (renderValSubtab) runs with both the flat and
  the tabs payloads. Four class-ownership pins inject the exact
  shapes (the mispaste, the undeclared write, the regex+template
  body, the multi-declarator) and assert the gate names them.
· THE WALK'S BLIND SIDES (deepseek's P3 + claude's P3 + openai's
  remaining limitation): to_regclass answers NULL not only when
  the relation is ABSENT but also when the role cannot SEE it —
  a schema that exists without USAGE is a NAMED failure now (the
  quiet "no master" skip over a refusing schema is gone); the
  index resolver PRESERVES the ASC/DESC tail it used to strip; the
  identity walk has its injected-failure pin (a poisoned setval
  must NAME the table, REFUSE the indexes_v2 stamp, and heal once
  the poison is gone — over the real embedded PostgreSQL); the CVM
  downloader honors an explicit smaller read timeout (the 51 floor
  forced 120s on a caller asking 15s); and openai's shifted-clock
  CI red is fixed at the fixture (the file's mtime stamps the
  SHIFTED domain — the two domains the push gate compared never
  agreed under the harness).

THE EXTERNAL-DB EFFICIENCY ROUND (the standing priority, driven
by a full read-side audit — every webui service walked for N+1
query shapes, whole-table Python filters, per-call connections
and repeated identical reads): the audit's top finding closed —
the Extra subtabs rebuilt the three catalog maps (name · mains ·
class vocabulary) from the ~169k-row instruments catalog on EVERY
render, so switching between the seven subtabs re-paid the whole
pass each time; the maps ride ONE memoized snapshot now, and BOTH
the maps memo and the counts memo carry the EXTERNAL GENERATION
twin (in DIRECT-WRITE mode the file's mtime never moves — the 47
round's own lesson — so the mtime key alone served stale maps
forever after every sync; the counter bumps on every finished sync
and busts both). The audit's #4 closed with it: the Alocação
card's Liquidez/Prazo-de-Saída read ran TWO cotahist aggregates
per LONG ticker on the render path (a 30-name book paid 60
sequential round trips against the 19.9M-row server table per
view) — ONE (symbol, refdate)-grouped query fetches every
ticker's whole 60-session window in a single round trip and the
per-window sums + the combined-distinct-date traded counts fold
in Python over the same rows (the twin-symbol semantics preserved
exactly). NOT TAKEN, ON THE RECORD: the COPY import door —
MEASURED at parity with psycopg3's pipelined executemany over the
real embedded server (300k rows: 3.25s vs 3.16s, 1.0x — the 46
round's chunked executemany already rides the pipeline; a
needless door not shipped); the performance/live-history
per-ticker price_series batch and the Insiders portfolio memo
(the audit's #2/#3 — the _PX_TTL 120s memo covers the steady
state, and the batched rewrite crosses the BDI-ladder fallback
logic — a round of its own, not a tail of this one).

THE TEST DIET (the user's "still almost 1800 tests and over 4
minutes, still alot"): the book-audit CLI leg moved to the full
tier (a subprocess spawn costs 2-6s on the user's Windows box —
the marker's own contract: the release gate pays it, the dev loop
does not; the subprocess-free twin keeps the dev-loop coverage),
and the barrier's poll step became a class constant the registry
pins shrink (the 51 pin paid the real 1s poll twice per wait:
2.0s of pure sleeping on every run — the sync-registry file
itself runs 10.3s → 3.9s measured). NO test was deleted.

The suite: default tier green, the full tier green over the real
embedded PostgreSQL (57 pins), the JS gate green over TWO modules,
ruff clean. The JS family bumps to ?v=227, app.css to ?v=211.
"""
__version__ = "1.0.0.52"

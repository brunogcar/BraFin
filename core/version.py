"""core/version.py — [1.0.0.51] THE ONE VERSION STAMP.

[1.0.0.51] THE PG-WALK CASE-FIX ROUND + THE REVIEWS-EXECUTED +
THE VALUATION LAYOUT — the user's own reports (the boot line
naming itself at last: `b3.índice idx_after_hours_TckrSymb /
idx_after_hours_RptDt: UndefinedColumn: column "tckrsymb" does not
exist` — the 50 failure-ledger did its job and named the two
forever-failures; "everytime you change the page its for the
worse, now you did a single huge page without tabs"; the valuation
layout list — the Radar's explanation table, the Mercado|Resultado
and Balanço|Valores pairs, all 5 boxes; the mensal pills "inside
the 📅 Acumulado do mês chart"; the anual legend that "is red or
green depending on the first entry"; the anual selector "not
default like /company/PGMN3 — Cotação Histórica"; "priority still
is external DB for now, make it more efficient") + the three
frontier reviews of the 49+50 commits (deepseek · openai · z.ai)
executed whole.

THE PG-WALK CASE-FOLD ROOT CAUSE (reproduced against a real
embedded PostgreSQL before the fix — the user's exact stderr pair):
the 41-era tables carry the QUOTED CamelCase columns ("TckrSymb")
while translate_create_index's output references the bare name
(folds to tckrsymb server-side) — the index could NEVER be built,
every boot re-walked the whole server and stamped nothing. The
walk's own resolver maps the ON table and every column to the
SERVER's spelling (case-insensitive information_schema lookup,
quoted emit); a column the table genuinely lacks is a NAMED
inapplicable skip that still stamps (never a forever-failure).
THE AUTOCOMMIT TRUTH (found while pinning the walk over the real
rig): the walk's connection is autocommit, and the 47 savepoint
belt answered NoActiveSqlTransaction there — the silent swallow
hid that the setval repair NEVER RAN on this walk (the exact
50-class silent success). openai's P1 rides on it: the identity
branches count and name their failures now (a failed repair never
stamps indexes_v2 — no silent success over an unrepaired sequence
again), the savepoints open only on transaction-mode connections,
and the master's own existence owns the skip verdicts (a REFUSED
read is a named failure, never the quiet "no master").

THE REVIEWS, EXECUTED: deepseek's P1 (the queue-dedupe wait — a
manual click on a member the chain already registered still waited
for the chain's turn) → THE PROMOTION: when the member's own FILE
lock is free the click promotes the queued job to running under
its own lock and the chain worker skips it (it always skipped
claimed jobs); deepseek's P3 + openai's P2 (several manual clicks
on one portal = several concurrent connections) → THE MANUAL HOST
SLOT: each portal carries a 1-slot semaphore only the manual door
(and the promotion) take — boot chain + at most ONE manual
connection per portal, the "Na fila do portal" line honest;
openai's P2 (the lock fallback's mixed case — b3-api-lending
falling back to the host key while lending-balance kept the file
key = two locks, one lending.db) → THE FAIL-CLOSED RESOLUTION: the
b3-api exec key resolves once (cached) and an unresolvable source
fails its job with a NAMED error, never a third lock namespace;
z.ai's P2 (the isin_index.db seam — bridge's ISIN fallback
bulk-writes the file b3-isin owns) → bridge and b3-isin share ONE
exec key; openai's P2 (the bridge/CAD cross-chain race — bridge
linking against a missing cad.db answered ok and stamped the
source fresh) → THE BARRIER (the bridge leg waits for the cad leg
of the same pass, dispatch-in-flight aware) + THE MARKER GATE (a
pass whose cad.db is missing/EMPTY does not stamp, whatever the
counts say); openai's P2 (the streamed CVM retry responses never
closed) + the connect/read timeout SPLIT (30s connect — one dead
listener burned 120s of connect phase per attempt, 374s inside the
boot chain); openai's P2 (three ladders, three transport policies)
→ THE ONE POLICY: transient connect/read/timeout errors retry,
deterministic request-construction errors (InvalidURL & family)
fail FAST on every door (the CVM ladder stopped paying 4s+10s on a
malformed URL; the B3 dividends catch narrowed from `except
Exception` to httpx.HTTPError); the dividends 404+valid-[]
direction pinned (the 404 is the endpoint's own answer, never the
errors counter).

THE JS SMOKE GATE (z.ai's "one thing I would ship differently" —
its P1 shipped because NO test executes JavaScript): the suite now
parses every module (node --check), extracts and RUNS the carteira
live-family renderers against real fixtures (mensal/anual healthy,
no_data, the intradiário payload, the intradiário-mode delegation),
and pins each renderer's FREE-VARIABLE LEDGER — the golden set of
names its closure really provides. The 50 mispaste class (a
`which` that belongs to a SIBLING function's scope) is owned: the
regression pin injects the exact 50 paste into a doctored copy and
asserts the gate names it.

THE VALUATION LAYOUT (the user's list): the radar's own EXPLANATION
TABLE rides SIDE BY SIDE with the chart — one row per axis (the
nota 0-100 + conceito, the métrica-chave, and WHY the grade is
what it is — the same normalization and thresholds that draw the
chart, Boa ≥ 70 · Neutra 40-69 · Fraca < 40); the four boxes pair
by their own groups (Métricas de Mercado | Resultado (TTM) — all
5 boxes — and Balanço Patrimonial | Valores por Ação) on the
renderer's own responsive side-by-side rows (phone: tabs); the
overview cache bumps _v8 (the stacked layout never serves again).
THE CARTEIRA LIVE ROUND: the mensal granularity pills ride OUT of
the chart card (the pane's own row, between the widgets and the
chart — the 49 ask, finally outside the chart's box); the anual
period selector wears the COMPANY Cotação Histórica's own chips
(.range-selector pills-row + .range-btn/.active — one selector
language); the anual legend names BOTH colors (▲ ganho verde · ▼
perda vermelha + the yellow patrimônio line when it rides — the
swatch no longer mirrors the first bar's color); the force flag
rides the intradiário delegation (z.ai's P3).

The suite on the dev box: 1781 green on the default tier (-W
error, 48s), 1897 on the not-slow tier at TZ=UTC (88s), 116 on
the full leg (61 of them over the REAL embedded PostgreSQL — the
walk's case-resolver and the autocommit truth both verified
against a live server, plus the new after_hours pin reproducing
the user's exact stderr pair), both clock-shift legs (+8 · +400)
and the 12 tz-sensitive pins green, ruff clean. The external PG
file joins the canonical testpaths (openai's CI evidence: the
55-pin pgserver run was never a CI leg).


[1.0.0.50] THE REVIEWS-EXECUTED ROUND + THE TWO-KEY LOCKS + THE
NO-DATA CONTRACT + THE TEST DIET — the user's own reports (the
`pytest -W error` failure over an unclosed file; the boot line
"servidor PostgreSQL: 0 índice(s) + 0 identidade(s) criados; 2
falha(s) — o próximo boot repete o pass" naming NOTHING; "tests are
almost 1800 and taking over 5 minutes … some that takes really
long, some useless tests"; the delivery-page asks — zip = only the
changed files + .git-commit-message.txt, the git commands as ONE
copyable block) + the three frontier reviews of the 48+49 commits
(openai REJECT/REJECT · deepseek APPROVE-WITH-FIXES · z.ai
APPROVE-WITH-FIXES) executed whole, with the external DB still the
standing priority.

THE TWO-KEY LOCKS (z.ai's F-1 + openai's P2, both RAN the 49 tree):
the 49 host chains keyed the EXECUTION lock on the host key too, so
a manual click on one b3-api table waited behind every unrelated
member of the arquivos chain while the 49 docstring promised the
opposite — the promise is the code now: the CHAIN key groups what
runs back-to-back at boot (one thread per host), the EXEC key a
dispatch acquires is per db FILE (lending.db × 4 share one lock —
the 1.0.0.31 "database is locked" discipline, restored); a manual
click waits only on ITS own file, never on unrelated chain members,
and the queued line says the honest "segue a cadeia do portal"
instead of the 49 "compartilha o arquivo db" over eight DIFFERENT
files. THE b3-api PREFIX RULE rides before the registry lookup
(z.ai's F-4: an exception in the B3_TABLES lookup de-chained the
family into fifteen standalone boot threads — the 48 burst
restored by an accident nobody sees; the lookup stays for the exec
key, where its failure fails SAFE on the host key). THE CVM CHAIN
(openai's P2 — the portal whose ipe fetch the user's own report
named 403 was the one left ungated): dfp · itr · fre · ipe · fca ·
vlmo · cgvn · cad ride host:dados.cvm.gov.br, ONE chain back-to-back
(unchanged ZIPs skip in seconds — the chain only runs long when
CVM ships data, exactly when serialization is wanted). THE BRIDGE
JOINS THE LISTADOS CHAIN (its ISIN pages fetch the same portal
b3_dividends/b3-index/b3-isin ride — the 49 chain missed it because
the source lives under the cvm tree).

THE NO-DATA CONTRACT (openai's P1, the shifted-clock CI legs' own
failure): the walk's no-data branch returned WITHOUT the period
metadata, so the UI lost the Tudo·10A…1A selector and the
granularity bar along with the chart — and a mensal pane already in
intradiário mode stayed on the daily empty state when the daily
endpoint answered no_data. The API's no_data shape carries
years/window_label/year/month_ym now (pinned hermetically, the
shifted-clock flake made deterministic), the intradiário delegation
rides BEFORE the no-data return, and the mensal pane owns ONE shared
generation token (openai's P2 — the 49 shape kept two independent
counters, so a response from the mode the user just left could
still render over the pane).

THE LADDERS, ONE PREDICATE (z.ai's F-3 + openai's P2): the 49 round
shipped three retry ladders with three verdict sets — DDM retried
{403,429,502,503,504} (no 500!) and failed transport errors FAST.
data_sources/_retry.py (NEW) owns the ONE family predicate —
403/429 + every 5xx + transport errors ride the same 4s · 10s
ladder in all three doors. THE DIVIDENDS MARKER (openai's P2): a
walk with hard ROOT ERRORS can no longer stamp the source fresh —
the stale-only startup pass retries exactly the failed roots (the
incremental skip owns the healthy ones); the 17 degraded-tail
contract stays intact (answers stamp, failures don't). THE
FALLBACK CANDIDATES (z.ai's F-2): the y−1 quarter-ends outrank the
y−2 annual (the 49 order answered a year-old annual over a fresher
quarter, contradicting its own comment; the trailing duplicate is
gone). THE SHORT-ROW PAD (z.ai's F-5): a heatmap row carrying the
label but missing the value emits the honest "—" instead of
dropping the pair (the 49 guard left the pad unreachable). THE
PER-TABLE GUARD (openai's 48-review P2): a table the walk counts
but the stamp never carried answers −1 now — the fail-open
re-parse, never a KeyError. THE ISIN MARKER (openai's 48-review
P2): the shared substring parser reads the ticker-EMBEDDED ISIN
shapes the fixed [9:11] slice missed — a PN ticker's own lane wins
even when its PN ISIN is ticker-embedded and the ON twin is newer.

THE STARTUP PG WALK (the user's own "2 falha(s)" boot line): every
failed item now NAMES itself — schema + item + error ride stderr
and the note (capped), so the next boot's log answers WHICH two
items fail and WHY (the walk itself verified CLEAN over the full
current DDL universe on a real embedded server — 60 tables across
every engine family, twice; the failures are state-specific to the
user's server, and the detail names them). The walk also skips
information_schema now (BraFin's own schemas only).

THE TEST DIET (the user's "over 5 minutes"): the two dividends
ladder pins recorded their sleeps instead of paying them (28s +
14s of pure time.sleep), the two pg_probe unreachable-host pins
shrink the connect wait (16s), and test_extra_tab's 122 tests read
their source files ONCE per class instead of once per test
(setUp → setUpClass — the biggest hidden cost on a Windows box).
The incremental-guard file joins the canonical testpaths (13 pins
that ran in NO tier — the exact dead-pin class this repo documents
as a bug).

[1.0.0.49] THE STARTUP-SYNC ROUND + THE VALUATION BOXES + THE
CARTEIRA-LIVE ROUND — the user's own reports ("some dont update at
startup, i have to manually sync" with the desatualizado page
naming ipe · b3_dividends ("Último Sync —" forever) ·
b3-api-lending-renewals · the five ddm sheets; the PGMN3 stderr
line `sections[0]: unknown type 'heatmap_boxes'` with Margens /
Solvência · Renda STILL blank for the third report; the boxes list
("pay attention to actually make display all 3 boxes"); the
evolucao-live anual/mensal asks) + the 48 commit's own review (the
dead-code seam found and fixed), with the external DB still the
standing priority.

THE STARTUP-SYNC ROUND (the boot burst, three portals, one
discipline): the boot's auto pass fired ~14 CONCURRENT groups and
each upstream portal rate-limited the wall of connections —
dados.cvm.gov.br answered the ipe fetch 403 while its seven CVM
siblings landed fine, dadosdemercado.com.br's WAF cut the ddm burst
mid-family (the first members landed, the rest stayed desatualizado
for the day — a manual per-source click works because it is ONE
fetch), and sistemaswebb3-listados answered b3_dividends'
6-worker issuer walk with the all-403 wall → the __bulk_run__ poison
row → "Último Sync —" forever, the user's own page line. THE ONE CVM
DOWNLOADER (data_sources/cvm/_download.py, NEW): every CVM ZIP
engine (dfp · itr · fre · ipe · fca · vlmo · cgvn — bridge keeps its
own doors) rides ONE download_zip — the FULL browser-shape header
set (a real Chrome navigation; the bare requests UA is its own bot
tell) + THE RETRY LADDER (a 403/429/5xx or transport error retries
twice with the growing 4s · 10s sleep, then raises the honest
attempts-naming error) — a transient rate-limit verdict recovers
INSIDE the same sync instead of failing the source for the day.
THE DDM LADDER rides the fetcher base (the same family discipline,
the same 4s · 10s). THE B3 DIVIDENDS LADDER + BROWSER SHAPE: the
listedCompanies fetch and the half-open probe wear the full portal
shape the ISIN door proved passes (Referer/Origin — the bare
"Mozilla/5.0" UA was its own bot tell) and retry a 403/429/5xx
twice; the 400/404 no-proventos semantic stays the ENDPOINT's own
answer, never a WAF's. THE SAME-HOST CHAINS (_shared_db_key, the
grouping the boot pass reads): the eight ddm-* sources own their own
db files so the per-FILE rule never chained them — they group by
HOST now (host:dadosdemercado.com.br, ONE chain back-to-back);
sistemaswebb3-listados.b3.com.br serves b3_dividends' ~200-root
walk, b3-index's constituents and b3-isin's ISIN pages as three
independent file groups — all three ride ONE chain now; and
arquivos.b3.com.br serves every b3-api table, so the eight per-FILE
chains (lending.db × 4 · instruments.db × 3 · derivatives_summary.db
× 2 · extra_catalog.db × 2 · after_hours · derivatives ·
investor_volume · trades) collapse into the ONE host chain (the
per-file serialization is subsumed; a manual click still waits only
on ITS own file, never the whole chain — the per-file locks keep
their keys). cotahist rides bvmf.bmfbovespa.com.br alone, its own
group as ever. THE START STAGGER: every dispatch group's WORKER waits ~1.2s ×
its dispatch order (capped 20s) before its first network byte — the
dispatch itself stays instant (the button answers with the full
queue immediately), the job's line reads the honest "Partida
espaçada (~Ns) — anti-rajada de sync", and trigger_sync_all's
response carries dispatch_stagger_s so the SSE stream can name the
pacing; the same total parallelism stands once everyone is up, just
no zero-second wall of connections against one host family at a
time.

THE PGMN3 CONTRACT ROUND (the user's stderr line, two releases
late): 'heatmap_boxes' has rendered client-side since 45 (the
heatmap's four groups) and the 47 DCF+TIR boxes ride it too, but
SECTION_TYPES never named it — EVERY valuation:overview dispatch
logged `unknown type 'heatmap_boxes'` (the exact line the user
pasted). The contract names 'heatmap_boxes' AND the round's own
'kpi_boxes' now, with the boxes' cell vocabulary documented (the
métrica labels carry ``metric``; the DCF+TIR value cells carry
``chip``) — the real shapes validate CLEAN and a defect still
reports. THE REAL ROOT CAUSE OF THE THREE-REPORT BLANK BOXES (found
by the round's own smoke probe, the P1 the whole arc hid behind):
the 45 `_heatmap_boxes` converter walks the label columns TWO AT A
TIME (gi = 0, 2, 4, 6 — each group's own label-column index) but
read the cells at row[2·gi] (0, 4, 8, 12): the "Rentabilidade" box
carried the MARGENS cells mislabeled, and the "Margens" +
"Solvência · Renda" boxes read past the row's own end and rendered
EMPTY — the user's blank boxes, three reports running, while every
pin passed because the cells were collected into a FLAT dict
(whichever box carried them). The converter reads row[gi] ·
row[gi+1] now, and the pins own the box → row-set contract directly
(Rentabilidade = ROE/ROA/ROIC · Margens = the three margens ·
Solvência · Renda = D/E · Liquidez · DY, every box non-empty) plus
the converter pin itself (its own groups, the short-row padding,
the column-less None). THE 48 DEAD-CODE SEAM (the mask that never
ran, found by the review of the 48 commit): the 48 latest-available
fallback (the Margens/Solvência boxes) reads
``ratios_dict["ticker"]`` to walk the *_at readers, but the ratios
MODE carries the ticker on the OUTER payload only and _ratios()
returns the inner dict — ``_tk`` answered "" and ``_latest``
returned (None, "") BEFORE ITS FIRST CANDIDATE DATE: the fallback
never ran in production while the 48 pin passed (its fixture
carried the ticker by hand). The SERVICE now injects the ticker into
the ratios dict (r.setdefault("ticker", tk) — the production seam),
and the pin drives it the way production does: a ticker-LESS ratios
dict through _build_overview. THE HEATMAP'S OWN CACHE NAMESPACE
rides the bump (valuation_overview_v6 → _v7 — a pre-bump cached row
would keep serving the shifted boxes).

THE VALUATION BOXES (the user's own list, every box rendered — "pay
attention to actually make display all 3 boxes"): the Métricas de
Mercado table split into THREE kpi_boxes — "Valor da Empresa" (Market
Cap · Dívida Líquida · EV), "Múltiplos" (P/L · P/VPA · EV/EBITDA) and
"Renda" (Dividend Yield · PSR · DPA (TTM)); the Resultado (TTM) into
TWO — "Resultado" (Receita Líquida · EBITDA · Lucro Líquido) and
"Rentabilidade" (ROE · ROA · ROIC); the Balanço Patrimonial and the
Valores por Ação into boxes too, NO split (each keeps its whole row
set inside ONE box — the section's own title is the header). THE NEW
METRIC: Dívida Líquida rides the Métricas de Mercado box with its
own tooltip ("Dívida Líquida = Dívida Bruta − Caixa e Equivalentes
(BPE 2.01.04 + 2.02.01 − BPA 1.01.01). A dívida que realmente pesa:
o que a empresa deve menos o dinheiro imediato que ela tem.") — the
value was computed in the ratios walk since v2.2 but only its
ev_ebitda ratio ever shipped; ratios_result["divida_liquida"] rides
the payload now. The kpi_boxes section carries the SAME two_column
row shape (label · value · tooltip · chip), so every chip/ladder the
rows already wear survives the move; the bank fence drops a fenced
row from its box and keeps the rest (the fence rule the two_column
branch always owned); the client owns ONE kpi_boxes renderer
(20-company-charts.js — the val-table row shape, the box grid never
hiding a box) and app.css grows .val-kpi-boxes (3-across on wide
panes, 2 medium, 1 narrow).

THE CARTEIRA-LIVE ROUND (the user's five asks): the ANUAL period
selector rides UNDER the chart's own title ("🗓️ Ganho por pregão —
2026", inside the chart card — not above the chart); the MENSAL
widgets answer right under the LIVE tab bar with the granularity
pills under the chart's title (the same order as the Anual pane);
the 📅 Diário subtab is renamed 📅 Fechamento (never confused with
the ⚡ Diário main tab again — "Um ponto por pregão do mês
(fechamentos)"); the ⚡ Intradiário chart speaks the 📅 Fechamento
language — ⚡ Acumulado do mês, every series subtracting ITS OWN
first bar so Carteira · IBOV · S&P 500 all START AT ZERO and diverge
from there, and all three wear the filled area (the carteira series
was the only filled one — the other two were bare stepped lines);
and THE RELOAD BUG — the 48 arm parked a NEW 60s interval on every
render without clearing the previous one, so a pane that stayed open
stacked one more timer per cycle (five minutes in, the mensal pane
reloaded every ~12 seconds) — the arm owns exactly ONE interval at a
time now, the tick is MODE-AWARE (the intradiário mode refetches ITS
OWN payload — the 48 tick fed the per-pregão read to the intradiário
renderer and the chart answered the empty state, the data
"disappearing" every few seconds), and the intradiário delegation
fetches its own lazy payload instead of re-rendering the diário
shape.

The sync-registry file owns the host-chain pins (the ddm family; the
two B3 portals — b3_dividends + b3-index + b3-isin one chain, all 17
b3-api tables one chain, cotahist its own) + the CVM downloader
ladder + the DDM fetcher ladder + the dispatch stagger;
test_webui_core owns the contract-names-the-box-types pin (the
user's own stderr line in the docstring); the valuation file owns
the boxes pins (the three/two/one-one shapes, the Dívida Líquida
row + tooltip, the ticker-inject seam at the service); the dividends
bulk file owns the ladder pins (the transient-403 recovery with the
4s · 10s ladder under the browser shape, the honest ceiling — the
verdict that survives the ladder answers, the transport error
raises); the static file owns the family bump. The suite is 1768
green on the default tier, 1828 on the not-slow tier, 55 on
the pgserver tier, 12 tz-sensitive, ruff clean. The JS family bumps
to ?v=224, app.css to ?v=210 (the kpi_boxes renderer + the
.val-kpi-boxes grid). NOT TAKEN, ON THE RECORD: a global cross-host
scheduler (the stagger + the host chains + the ladders own the
reported burst class; a token-bucket scheduler across every portal
is a machine the WAFs have not asked for yet); the b3-index and
b3-isin fetchers keep their own minimal retry posture (they ride the
ONE chain now — the burst exposure is gone, and the ladder class
lands once in _fetch_listed if their portals ever tighten); the DDM
eight stay one chain even though focus is a BCB mirror (the portal's
own WAF discipline owns the rule, not the data's origin).
"""
__version__ = "1.0.0.51"

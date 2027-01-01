"""core/version.py — [1.0.0.67] THE ONE VERSION STAMP.

[1.0.0.67] THE FIVE-REVIEW + THE BOUNDARY ROUND — the user's own
eleven asks (the startup banner: "on server startup display commit
version like 1.0.0.65"; the Evolução's legend: "Evolução da
Distribuição — % do Total — legend is under the chart, move to the
top like Evolução — % por Faixa"; the Calendário's reorder: "move
dividendos (R$/ação) and jcp (R$/ação) to after valor BDR" +
"before them add dividendos and jcp with quantity of each" + the
BDR column's own report: "valor BDR (R$/ação) display just
0,000000 — it doesnt display the values that i can see in
proventos/bdrs"; the Resumo's boundary report: "is worse than
before — now every data is R$ 0,00 or —" + the % trio's own re-ask;
the Histórico's selector: "you didnt do what i asked — add global
period selector for each page with 1A, 3A and 5A"; the Alocação's
URLs: "add urls for 🏭 Por setor, 🎯 Por ativo, 💧 Liquidez / prazo
de saída, 🗺️ Índices" + "Papéis por índice — use ticker color
scheme and links to each company pages from the tickers"; the
Liquidez table: "remove Pregões 20d column · move % do vol. 20d to
after Vol. médio 20d"; the Índices page: "Presença em índices —
ticker column color scheme the tickers"; the mercado/focus line
colors: "colors for the lines repeat after a while — line in
focus/fiscal that goes until 2035 — make those line colors unique
and consistent thru out those pages for the years"; the Juros page:
"add a 3rd chart side by side with anual data + make perior
selector global for those 3 charts — Tudo, 20A, 10A, 5A, 1A, 6M,
3M, 1M"; the Evolução twin: "make period selection global as well
for those charts"), PLUS the FIVE-partner review of the .65/.66
commits executed (mistral · claude · deepseek · openai · z.ai — the
user's standing ask: "check the other LLMs reviews, asked more
frontier models this time, so you will have a better source to fix
things they point · i also want you to review the commit · now its
general bug hunt and improvements and efficiency"):

  · THE PERIOD BAR THAT NEVER RENDERED (z.ai's F1 — the round's P1,
    and the user's own report "you didnt do what i asked"): the .66
    wired the 1A/3A/5A pill bar into loadValSubtab — the VALUATION
    loader, whose endpoints never carry ``periods`` — so the gate
    could never open and there was nothing to click; the insertion
    now lives in loadHistSubtab (the loader that serves the
    Histórico panes), the premature active-pill toggle is gone (the
    bar paints the payload's own active_period when the fetch
    COMMITS — z.ai's F8: the .66 toggle fired before the flight and
    the _loading guard could drop it, the bar claiming a window the
    pane never rendered), and a failed PERIOD refetch restores the
    last good render + a Tentar novamente line instead of stranding
    the pane on a wiped error with no route back (openai's P2 —
    _loaded stayed true and the lazy loader refused the retry);
  · THE LOW CARD READS THE LOW (mistral's F-1 + openai's P2 +
    claude's P2 — every reviewer reproduced it): the .65 shipped
    ``max`` over the window's rolling minima, so on any falling or
    V-shaped series the LOW card answered the HIGH card's own
    number ("R$ 23,67" over an honest "R$ 23,33"); min() lands with
    the HIGH's own earliest-hit tie-break, and a FALLING-series pin
    (the .65 seed's rising series could never discriminate) lands
    in test_market_reads_67;
  · THE TWO RED PINS THAT BROKE THE GATE (z.ai's F2 + openai's
    reject verdict + mistral's F-2/F-3): the .66 pasted its FOLD
    translate pin BETWEEN an assertion block's own assignment and
    its second assert (the orphaned assert then checked the FOLD
    string and failed deterministically on every pgserver-capable
    box), and its early-break leak anchor read the shared rig's
    2-row table (the loop exhausted at n=2, a named cursor's
    rowcount is -1, and the sanity assert died BEFORE the
    pg_cursors check — the anchor never ran its own assertion): the
    pin block sits after the IS-family closes, the anchor seeds its
    OWN 2,100 rows through psycopg (one FETCH page, the break
    really mid-stream) and cleans up after itself;
  · THE STREAM LIFECYCLE'S REMAINING DOORS (mistral's F-4 +
    deepseek's P2-1/P3-4 + openai's P2 + z.ai's F3 — four
    reviewers, one class): the .66's finally owned ONLY the
    iteration exits — a fetchall() on a stream cursor, a second
    execute(stream=True) on the same cursor, a fetch error
    mid-stream, and a fetchone-only or never-iterated consumer
    dropped to GC all leaked the named WITH HOLD tuplestore
    server-side, and a plain execute after a COMPLETED stream raised
    "cursor does not exist" (the finally closed the named leg
    without re-arming a live unnamed one). Every door now routes
    through _close_stream() — close + re-arm — the iterator owns the
    cursor it was HANDED (a replaced leg's iterator fails honestly
    on its next FETCH, never the .66's silent cross-read of the new
    leg's rows), fetchall closes with its consumption, and __del__
    is the GC net psycopg never was. The whole contract is pinned
    door by door over the real embedded PostgreSQL;
  · THE MEMBERSHIP MEMO'S OWN KEY (mistral's F-5 + openai's P2 +
    deepseek's P2-3): the .66 keyed the Alocação's index-membership
    memo on the index DB's bare (mtime, size) — two data roots
    swapping in one process could COLLIDE on it and serve the other
    root's members, a same-process WAL commit never touched the main
    file's stamp until checkpoint (the memo served pre-sync
    members), and in external mode the local stat keyed a file the
    server never reads. The resolved PATH joins the key, the mtime
    reads the WAL sidecar (wal_aware_mtime_ns — the house idiom),
    external mode keys on the SERVER's own MAX(synced_at), and the
    3s TTL window is ROOT-SCOPED (a root switch inside the window
    recomputes). The cross-root collision is pinned with both
    stamps forced equal;
  · THE COMPOSITE'S OWN HONESTY PASS (claude's P1 + z.ai's F7 +
    openai's F6 + deepseek's P3-3 + openai's order-independence P3):
    a missing print no longer DROPS the name from the day's divisor
    (claude's reproduced jump — 23,67 → 11,0 → 23,67: the carry
    keeps the last close at the frozen weight for up to 10 pregões,
    the index practice); a root-changing rename (VIVR3→VIVT3) no
    longer rides TWICE (the CNPJ collapse keeps one root per
    company — the highest-Σ-volume one — and the count reads
    companies); the 850-day floor fences to the composite's own
    universe (a fractional leg 18 days past the last equity session
    no longer eats the window's headroom); the main-class ranking
    rounds to the centavo before it ranks (the unordered scan's
    float bits cannot flip a near-tie between engines); the
    4/12/52-week windows read EXACT weeks (28/84/364 days — the
    .65 borrowed the fibonacci 30/90/365, which is 4.29/12.86/52.14
    weeks); a ≥2× single-session move quarantines the main (the
    split/inplit class — the composite rides unadjusted closes and
    no adjustment-factor source exists in the tree; the honest
    empty seat beats a fabricated crash, disclosed in the pane's
    note), and the src_note/chart note SAY the weights are the
    LATEST free floats applied to the whole history (deepseek's
    look-ahead P2-2 — a price index of the current portfolio, not a
    historical rebalanced one);
  · THE HISTÓRICO WINDOW'S OWN CALENDAR (openai's P2): the .66
    sliced the last N OBSERVATIONS, so a sparse series stretched
    "1A" over more than a year (12 observations spanning 18 months);
    the cutoff rides the LAST OBSERVATION'S OWN month now (the
    user's "último ano" is the last 12 calendar months of history),
    pinned with a sparse series;
  · THE AFTER-HOURS WALK'S OWN LATEST (openai's P2): the .66 filtered
    latest_rows by the MAX(RptDt) read BEFORE the stream walk, so a
    sync committing between the two served a MIXED payload (badge on
    the old session, rows carrying the new one) — the latest rides
    the WALK'S OWN ROWS now: badge, table and chart answer ONE view
    by construction, and the memo put keeps the pre-walk stamp (the
    .64 self-healing semantics);
  · THE FUTURES MEMO'S OWN STALE WINDOW (openai's P2): the Extra
    subtab verdicts memoized on the data-root STRING alone — a
    same-process sync never busted the key, so a newly available
    stock-future tab stayed hidden for the rest of the 5-minute
    TTL; the verdicts' own source files (instruments — the
    derivatives chapter rides inside it — · derivatives ·
    after_hours) join the key with their WAL-aware stamps, and the
    pin drives a fresh seed INSIDE the TTL window to a fresh
    verdict;
  · THE CALENDÁRIO'S OWN CLOCK (openai's P2): the paid/upcoming
    split read the host wall clock (a UTC server classified a
    payment wrong at the boundary) — both _dt.now() sites in the
    family read the Brasília clock now (webui.ports.brazil_now, the
    house seam);
  · THE P3 BATCH, each a one-liner or a pin: the fold's Ÿ joins the
    curated set and ß rides VERBATIM on both engines (z.ai's F5 +
    mistral's F-10: Python's upper EXPANDS ß→SS while PostgreSQL's
    keeps it — the Python fold uppers only when the upper does not
    expand, both engines pinned over the real PG); the
    never-rendered review.html template is GONE from the tree (z.ai
    F4 — the .65 changelog claimed it and the file shipped; a
    hygiene pin keeps the class dead, and the .67 one-line command
    deletes the USER's copy the zip cannot reach); _br_date
    validates real ISO dates (openai's P3 — "2026-99-99" no longer
    becomes "99/99/26"); the day's top payers aggregate BY TICKER
    before the top-6 cut (openai's P3 — PETR4's two same-day events
    owned two of the six seats); the helpers' comment stops claiming
    Rendimento sums anywhere (z.ai's F8); the PNG export paints the
    FULL pill treatment (openai's P3 — the rounded background and
    border, not just the font color); the closure note's else-branch
    names BOTH exclusion reasons (z.ai's F8 — a dark edge or a
    trailing dark tail); the host-clock lint gate owns
    datetime.now()/utcnow() (mistral's F-8 — the .65 vocabulary let
    the naive-now class escape, the by-design mirrors are
    allowlisted with their reasons); and the release template's own
    script blocks parse under node --check (mistral's F-11 — the
    .60 and .65 generated pages both shipped SyntaxErrors and
    nothing in the tree ever executed a block).

THE USER'S OWN BOUNDARY BUG (found by no reviewer — the reports ran
green at the .66): the Resumo opened on the CALENDAR year, and on
January 1st a book whose last settled flow is in December answers
an all-zero year — "every data is R$ 0,00 or —", exactly the user's
report. The default is the LATEST YEAR WITH DATA now (a year owns
the default when it carries sessions or money of its own — a fresh
year's carried-forward zero rows do not): the payload rides
``default_year``, the client prefers it, and the boundary is pinned
at the Jan-5th clock over a December book.

THE GATES GREW THEIR OWN TEETH (z.ai's one-thing on the .66, two
gates shipped): the JS smoke harness now DRIVES the boot loaders —
the real loadHistSubtab over a synchronous-thenable fetch stub
asserts the period bar paints FIRST with the payload's own periods
(the exact class the .66 shipped green), and _histFail's run
asserts the restore + retry line; the extractor reads
``window.NAME = function`` too (the loaders export that way — no
gate had ever driven one). The PG pins' server-free translate layer
rides the rig tier where it always ran, and the .67's own tier
story is below, in the delivery round.

THE ELEVEN ASKS' OWN SURFACES: the startup banner carries the one
version stamp; the Evolução's % do Total legend rides the top (the
% por Faixa twin's own position) and the page's two charts share
ONE global period bar (a click slices both — the range-global
grammar, valChartRange's global leg); the Juros page's third chart
reads the ANNUAL data (one line per taxa, one point per ANO — the
year's arithmetic mean of its monthly rates, YYYY labels slicing
with the year-prefix rule) and all three charts share one global
Tudo/20A/10A/5A/1A/6M/3M/1M bar; the Calendário's columns read
[Data · Eventos · BDRs · Valor Total · Valor BDR · Dividendos ·
JPC · Dividendos (R$/ação) · JPC (R$/ação) · Pagadores] with the
BDR columns reading the WHOLE agenda (the .66 computed them from
the classe-filtered rows — the default b3 view answered dead zeros
on every row, the user's own report); the Alocação's four panes own
their URLs (…/alocacao-setor · -ativo · -liquidez · -indices — the
proventos-subtab grammar, readView arms st.allocTab, the pills are
anchors and a switch pushes its own URL) and the Papéis por índice
chips wear the ticker pill + link to each company's page; the
Liquidez table lost the Pregões 20d column and the % do vol. 20d
rides right after the volume it divides; the Índices page's
Presença tickers wear the tkPill + the company link (the generic
{tk, href} cell the shared renderer paints); and the Focus family's
per-year lines own TWELVE distinct hues anchored from 2024 — the
fiscal chart's 2035 line no longer wears 2029's color, and the
same year reads the same hue on every focus page.

THE REVIEW LEDGER (the standing ask, executed): every P1/P2 from
all five reviews of the .65/.66 landed above; the deferred
judgements stand (the two-pass cotahist merge stays deferred — the
cold path is memoized; the WITH HOLD per-active-stream tuplestore
is the documented autocommit discipline; the composite
capture→put window stays self-healing per the .64 lesson, now with
the walk's own consistent view). The reviews' own blind spot — the
tier counts the ship machine cannot run — closes with the
delivery: this round's numbers below ran on a rig-equipped box,
PG tier included, and the zip carries only the changed files +
the commit message the user's own one-line command consumes.

THE DELIVERY PAGE'S OWN ROUND: the full-detail page (the .66
standard) with the ONE command the user asked for — extract + git
add + commit + push + cleanup in a single line, plus the review
prompt block for the next round's frontier models.
"""

__version__ = "1.0.0.67"

__version__ = "1.0.0.67"

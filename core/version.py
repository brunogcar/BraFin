"""core/version.py — [1.0.0.66] THE ONE VERSION STAMP.

[1.0.0.66] THE EIGHT-ASK + THE COMMIT-REVIEW ROUND — the user's own
eight asks (the Evolução reorder: "move chart Evolução — % por Faixa
to before table Distribuição por data"; the Calendário's type
columns: "after BDRs add columns with data for Dividendos and JPC"
+ "principais pagadores — make it display up to 6, atm its up to 3";
the Curvas' BR dates: "make charts legends display datas in the BR
format dd/mm/aa"; the Resumo's % trio back as PILLS: "like the
ticker color scheme, but just with red if negative and green if
positive and yellow in case its 0"; the insiders' Por Tipo: "Saldo
Inicial shouldnt be part of table or charts"; the company Extra's
stock futures: "it doesnt even display stock future tab, as it
doesnt recognize petr4 has it"; the Histórico's selector: "rename
Valuation 5A to just Valuation · remove from chart names 5A · add
global period selector for each page with 1A, 3A and 5A like
financeiro/trajetoria with Anual/Trimestral"; and the Alocação:
"Mudanças de composição header aligned right · rename Papéis do
livro to Papéis por índice · display all the tickers, if needed
break new line"), PLUS the .65 commit's own four-partner review
executed (the standing ask: "general bug hunt and improvements and
efficiency while you check the code for other things"):

  · THE STREAM CURSOR'S OWN FINALLY (the review's P1 — an abandoned
    stream iteration NEVER closed the named server-side cursor: under
    autocommit the WITH HOLD DECLARE keeps its whole tuplestore
    alive server-side until CLOSE, so an early break, a walk-body
    exception or a GC-dropped generator leaked one per event): the
    iterator's finally closes it on every exit path, the fetch
    surface joins execute's sqlite-twin error belt, a plain execute
    after a stream one returns to the unnamed cursor, and the
    missing early-break anchor + the FOLD translate pin land in
    test_pg_external;
  · THE AFTER-HOURS MEMO-FIRST RESTRUCTURE (the one pane the .65
    round left on the .64 race shape — the MAX read ran before the
    memo lookup and the stamp, so a mid-window sync stored a stale
    "latest" under the post-sync stamp and every warm render paid
    the aggregate scan): the stamp is captured FIRST, the MAX rides
    the miss branch only, the payload owns its ``latest`` — a warm
    render pays ZERO source queries;
  · THE ALOCAÇÃO'S SHARED GATE (two partners landed it): ``if
    shared`` collapsed "<2 indexes answered" and "every index
    answered with no overlap" into the same None — the JS's 'nenhum'
    branch was dead code and a fully-answered book read "fonte sem
    resposta". The gate is the ANSWERED COUNT now; the six
    rank_history calls also ride ONE (mtime, size)-keyed membership
    memo — a warm render pays ZERO index queries;
  · THE LIT-YEAR-WITH-TAIL CLOSURE (a lit year whose December run
    went dark kept promising "volta a fechar com a linha do ano"
    over an R$ 200 gap): tailed years stay OUT of the closure list,
    the tail note owns their legs;
  · THE COMPANY EXTRA'S FUTURES VERDICT reads the derivatives
    chapter (the .65 review of the .23 read's own blind spot — the
    capability scan kept reading the equities half alone): the probe
    fences the root like the pane's own walk, a missing chapter
    keeps the equities verdict (a vintage DB never regresses);
  · THE COMPOSITE'S OWN POLISH: the empty state memoizes (no more
    two full scans per render on a cotahist without the CVM leg),
    the floor anchors on the DATA's last date (no host-clock
    dependency — the seeded tests walked a time bomb), both
    ORDER BYs drop (the passes accumulate order-independently),
    the FRE query gains its deterministic tie-break, and the 💵
    piggyback retires (the .65 pin's own words: "answered only by
    the pane's payload");
  · THE HOUSEKEEPING: the dead nav_tabs render leg (no template has
    rendered the WebUI 2.0 top bar — every page paid the compute +
    a double ui.tabs read), the retired /review route answering
    honest HTML (was raw JSON on an HTML bookmark), the stale
    "IBOV/SMLL" tooltip, the release-page template's false
    "ships in-app on 🤖 Revisão LLM" claims, SPINOFF.md's mangled
    b3 row, the orphaned nav.main_aria key, and the index catalog's
    count drift (26 entries · 6 active);

[1.0.0.65] THE COMPOSITE + THE THREE-REVIEWS-EXECUTED ROUND — the
user's own asks (the 🤖 Revisão LLM tab retired: "it has nothing to
do with project, its about the review for the development, shouldnt
be there"; the Alocação's index rows riding EVERY index the catalog
activates — "all indexes we add here should include into the
alocacao"; and 💵 Preço, the free-float MARKET COMPOSITE — "you
will average by Free float, composite from …/TPIS3/preco/fibonacci
from all the companies … to each preço (cotação), low and high (for
the period), media 20 (price) and media 200 (price)" — with the
4/12/52-week sub-subtabs), plus the executed findings of the .64
reviews (claude · openai · z.ai):

  · THE PG STREAMING LEG (openai P2-1 — PGCursor.__iter__ answered
    iter(fetchall()), so the .64 date-batched walks' memory bound
    was real only on SQLite): the batched iterator pages through
    fetchmany and the new stream_execute door rides a NAMED
    server-side cursor (DECLARE … WITH HOLD, autocommit-safe) —
    FETCH pages server→client, the options/lending/termo/after-hours
    walks all ride it through the engine-agnostic _walk_cursor;
  · THE MEMO-FIRST RESTRUCTURE (openai P2-2 — the MAX(substr(RptDt))
    read ran BEFORE the memo lookup, so every warm render paid a
    full scan and a mid-window sync could store the walk's stale
    "latest" under the post-sync stamp): the options and lending
    panes answer the memo first, the latest rides the payload, and a
    warm hit pays ZERO source queries;
  · THE BUSCA FOLD (openai P2-3 · claude P2 · z.ai F3 — all three
    RAN it: 'petró' over 'PETRÓBRAS' matched on PostgreSQL and
    missed on SQLite, UPPER is ASCII-only there): ONE fold
    vocabulary on both engines — the pattern folds in Python, the
    column rides FOLD(col) (a registered Python function on
    SQLite, the translate(upper(…)) chain on the external adapter);
  · THE DERIVATIVES RptDt INDEX (z.ai F2) + the ensure_schema repair
    leg that lands it on EXISTING databases (the old branch
    returned before the index block — an "indexes" entry only ever
    landed on a fresh DB);
  · THE SRC-COUNTS MEMO (z.ai F1 — ~5 aggregate scans per render on
    the ~10M-row derivatives table, cold or warm), the termo/
    after-hours/lending deep-copy symmetry (z.ai F6), the host-
    clock lint gate (claude's "ship differently": ban date.today()
    in tests — the two UTC-new-year reds fixed at their seam), the
    Resumo's trailing-dark carry note (openai P3-4) + the guarded
    closure clause (z.ai F4), the honest calendar-day stale-quote
    label (openai P3-6), the options Asst-conflict quarantine
    (openai P3-5 — plus the latent rank-tie crash it surfaced: the
    raw-row compare raised TypeError on SQLite), and the run-start
    index precompute (openai's efficiency note);

[1.0.0.63] THE SLICE-ANCHOR + THE FOUR-CHART ROUND — the user's own
log (``[webui] _trades_latest failed: unhashable type: 'slice'`` —
the .61 comma-CAST crash had MASKED PGRow's missing slice leg; .62
fixed the SQL and the slice surfaced, killing every Extra tab's
badge on the shared-db PostgreSQL while the SQLite tier stayed
green), ITAG ("you said you added that indice, but it doesnt
display on tabs" — the pane/pill never landed in the template), the
Resumo reorder ("reorganizing the columns isnt working neither from
config or from the table"), the four chart asks (options Razão
Call/Put · lending mediana composta · termo Ações × Cotação × PM ·
after-hours evolution), and THE EXECUTED FINDINGS of the .62
frontier reviews (claude · deepseek · openai · z.ai — the slice
anchor over the embedded PostgreSQL, the malformed-shape guard,
the deterministic options tie, the derivatives-chapter stamp in
the counts signature, the walk memos, the busca relevance rank,
and claude's two Resumo books re-verified wrong at HEAD):

  · THE PGROW SLICE LEG (data_sources/_base/pg.py) — sqlite3.Row
    answers r[2:] with a tuple; PGRow answered ``unhashable type:
    'slice'``. One leg, both engines, the external-mode trades read
    anchored over a real embedded PostgreSQL;
  · _num_ord v2 — the malformed-shape guard (LTRIM charset +
    dot-count, one portable expression): "-", "n/d", "abc,1",
    "11,25,00" answer NULL on BOTH engines (SQLite stopped
    INVENTING numbers, PostgreSQL stopped raising), DOUBLE
    PRECISION, and DESC NULLS LAST spelled out (PG's DESC default
    is NULLS FIRST — the blank row could WIN a tie);
  · ITAG'S OWN PANE — nav/service/adapter were not enough: the
    hardcoded mercado.html subtab row gains the pill + the
    tab-indices-itag pane, and the nav↔template consistency pin
    closes the class;
  · THE RESUMO HEADER DRAG — the Posições twin lands on the
    Resumo table (drag a TH, the drop commits by KEY), and a
    cancelled drag re-renders from the store (the DOM never shows
    an order that was never saved — very plausibly the user's own
    "isnt working" shape);
  · THE FOUR MARKET CHARTS — the options pane's Razão Call/Put
    (the company workbook's rule-colored twin), the lending
    pane's MEDIANA COMPOSTA (the saldo line retired, per the
    user's spec), the termo pane's Contratos-as-bars + the Ações ×
    Cotação × PM market twin, and the after-hours pane's own
    evolution (Qtd Σ bars × preço médio ponderado) — every pane
    on the multi-chart card, every walk under a stamp-keyed memo
    (the O(history) walk runs once per sync);
  · THE DETERMINISTIC OPTIONS TIE — the full rank (TtlPos ·
    covered+uncovered · covered · uncovered) + the raw row as the
    final compare: the coverage share never flips with the scan
    order;
  · THE DERIVATIVES-CHAPTER STAMP — the futures badge's signature
    watches the chapter it reads (openai's stale-badge P2 made
    explicit, not shared-file-accidental);
  · THE BUSCA RELEVANCE RANK — exact ticker > prefix > name/ISIN >
    vocabulary, and the capped answer DISCLOSES the true total;
  · THE RESUMO ANCHOR CHOICE (claude's re-verified books) — a run
    that began inside the edge's own year opens AT COST (the
    months telescope into the year: Mar 200 + Dez 100 = 300), a run
    that predates the year over a never-quoted series keeps the
    .60 first-close anchor (EDGE4/F6ED4), and a stale-quote gap
    answers '—' (never a fabricated 0,00 over the dark years);
  · THE 🕰️ COTAÇÕES ATRASADAS CARD — claude's quote-freshness
    painel card: the held ticker whose last close lags the book's
    newest pregão by ~5 sessions flags BEFORE any year answers a
    fabricated number.

[1.0.0.62] THE SHARED-DB COMMA-REAL + THE WRONG-CHAPTER ROUND — the
user's own reports that seeded it: the shared-db log's own shape
(``invalid input syntax for type real: "11,25"`` over the trades
ranking), the four Extra tabs blank ("Nenhum stock futures no
catálogo" · Receipts/Rights/Warrants/Block Trading "0 com negócio de
N instrumentos · 0 empresas" — Block Trading "had data before"), the
[webui-adapters] contract violations on valuation:fundamentals
(SAPR4 items' unknown keys 'key'/'value_raw'), the Busca report
("you excluded EQUITY-DERIVATE - OPTION ON EQUITIES from the
search"), ITAG ("asked you last round and you didnt add" — exact:
the .61 round activated the SYNC alone), and the two chart asks
(options like the company opcoes/evolucao · lending like the
company emprestimos, "adapted same way it was done to termo") + THE
EXECUTED FINDINGS:

  · THE COMMA-SAFE RANKING KEYS (_num_ord — webui/services/extra/
    extra.py): the trades tie-break CAST'd raw PT-BR comma decimals
    and PostgreSQL killed the whole chunk read — every Extra tab's
    "com negócio" badge read a silent zero while the log carried the
    crash (SQLite parsed only the prefix: "11,25" read 11.0, a
    mis-sorted tie-break — both engines wrong, one loudly). A value
    WITH a comma reads dot-as-thousands first ("1.234,56" → 1234.56);
    a comma-free value keeps the plain cast; ONE portable expression
    at all four ranking sites (NtlFinVol · LastPric · TradQty · the
    futures OpnIntrst), audited across the repo (the ddm focus
    migration casts are a one-time TEXT→REAL migration over BCB
    dot-decimal numerics — not the class);
  · THE SILENT-ZERO COSTUME IS GONE — _trades_latest's swallow now
    prints the engine error to stderr (the _vlmo_empty_msg
    philosophy, the trades twin): a DEFECT must never read as
    "0 com negócio" with no console signal;
  · THE WRONG CHAPTER, FIXED AT LAST — the market-wide 📈 Stock
    Future tab read the EQUITIES catalog since birth, but the BDI
    split the catalog and the futures LIVE in
    instruments_derivatives (the 1.0.0.23 company fix's own
    lesson, never extended to the market tab): the tab answered
    "Nenhum stock futures no catálogo" over a chapter full of rows
    — the fixtures kept passing because they seeded the LEGACY
    consolidated shape. _futures_chapter_rows + the pill badge's own
    derivatives count own the sub now (a missing chapter keeps the
    equities fallback — never a regression on a vintage DB); the
    ativo-objeto reads the desc's own ticker token
    ('Contrato Futuro de PETR4' → PETR4), the timestamps normalize
    [:10], and the badge == the table by construction;
  · THE BUSCA VOCABULARY TWIN — the free-text q probes
    MktNm/SctyCtgyNm/SgmtNm now (PRAGMA-gated like ISIN): searching
    the family's own phrase ("OPTION ON EQUITIES" ·
    "EQUITY-DERIVATE" · "FORWARD") answers its instruments — the
    options were never excluded; the phrase never matched a
    ticker/name/ISIN. The dropdown filters keep their exact-match
    contract; only the free-text q widens;
  · THE ITAG LEG, COMPLETE — nav sub · service method · adapter ·
    the sync docstring (the .61 round's INDEX_CATALOG active=True
    alone never surfaced a page: "asked you last round and you
    didnt add" was exact);
  · THE KPI WHITELIST — ratio_grid items' key/value_raw join
    _KPI_KEYS (the chart builders read the same item dicts they
    land; the issuer-policy question sets ride 'key' too — the
    v2.0.11 value_num/spec precedent: the guard learns what the
    SERVER actually emits; the violations surfaced when the .61
    SAPR4 fix made the fundamentals build actually RUN);
  · THE MARKET CHARTS (the user's asks, the termo adaptation's own
    shape): 🎛️ Opções — the company evolucao's main combo,
    market-wide (Séries calls blue bars · Séries puts stepped
    yellow area on the left; Contratos calls/puts green/red on the
    right), ONE deduped walk feeding the table AND the chart (the
    no-PK duplicate class the termo pane already fixed — the
    max-TtlPos winner owns each (símbolo, pregão), never a
    double-counted Σ); 🤝 Empréstimos — Σ qtd (ações) green area ·
    Σ saldo (R$) on the right + the taxa doador (méd.) dashed
    yellow (BTBLoanBalance), every (ticker, pregão) resolved
    through the BDI TOTAL row's own rule; the chart card's JS
    renderer generalizes from the termo pane to all three
    (tk-extra-src-chart);
  · THE COMMIT SELF-REVIEW (the user's ask) — the .61 diff walked
    in full: the ITAG gap (doc-only activation — fixed above), the
    whitelist gap (surfaced by the SAPR4 unlock — fixed above) and
    the pre-existing classes this round's hunt found (the
    comma-real crash · the wrong chapter) are the round's own
    findings; the openai 60-review's nine findings all hold their
    .61 pins (test_tripwire_restore_61 · test_resumo_math_61 ·
    test_socket_belt_61 · test_filer_pg_61 — re-verified in this
    round's gates), and z.ai's 61 review never ran (its own
    sandbox failed to start — its queued checklist folded into
    this round's verification instead).

[1.0.0.61] THE FIVE-FRONTIER-REVIEWS-EXECUTED + THE SAPR4 ROUND —
the user's own reports that seeded it: the instruments shared-db
GROUP BY error ("column instruments.crpnnm must appear in the GROUP
BY clause" — the four Extra catalog subs dead in external mode),
the SAPR4/SAPR3/SAPR11 wall (SANEPAR files only demonstrações
INDIVIDUAIS: financeiro all "—", demonstrações "No data found",
valuation "no data from calculations engines", rentabilidade "sem
séries", and the Por Cargo insiders page "Sem movimentações" while
its sibling tabs worked), the Busca options rainbow ("EQUITY-DERIVATE
- OPTION ON EQUITIES … all have different random color"), the 📋
Ações header's unbalanced spacing, the ITAG ask (📊 Índices), the 34
hermetic-kwarg thread warnings in the suite, and the two frontier
reviews of the 60 commit (z.ai APPROVE-WITH-FIXES · openai REJECT —
every finding executed or disclosed) + THE EXECUTED FINDINGS:

  · THE SAPR4 WALL, END TO END — consolidado_pref/consolidado_
    wanted/statement_basis (data_sources/cvm/_db): the 71 engine
    sites + _desc_match + the five financials fetcher seams read
    the FILER'S OWN SHAPE (an individual-only filer's statements
    answer instead of the empty wall — a mixed filer keeps the
    consolidated read, never an open door closed); the payload
    carries its basis and the Demonstrações page SAYS which version
    it shows (the basis_note banner);
  · THE POR CARGO PG WALL — _query_by_role ordered by ARITHMETIC
    over output ALIASES (SQLite allows, PostgreSQL refuses) and
    the swallowed exception wore the "sincronize a fonte" costume
    while Movimentações worked on the same CNPJ; the ORDER BY
    spells the aggregates now, and the insiders service's honest
    empty (_vlmo_empty_msg) surfaces engine errors as errors — a
    defect never reads as sync advice;
  · THE INSTRUMENTS PORTABLE READS — the .59/.60 GROUP BY class,
    both sites (the row read + the name map): the composite
    listing collapse rides ORDER BY RptDt DESC + a Python
    first-seen walk (the NEWEST snapshot owns the listing — never
    SQLite's arbitrary pick);
  · THE RESUMO MATH (the 60 reviews' books, all pinned):
    z.ai P2-1 + openai's split repro — the dark-window veto is
    SYMMETRIC (|run_qty| catches a short COVER; a short ADD no
    longer false-vetoes) and a factor-carrying corp action
    (split/group/bonus) inside the window poisons the fallback (a
    pre-action state can't be marked at a post-action close);
    z.ai P3-2 — the dark badge/note names EVERY darkening ticker
    (the .60 early-return stopped the walk at the first); z.ai P3-8
    — Custo reads the CLOSE-FREE walk (Σ q×PM needs no cotação; a
    dark END edge no longer blanks the cost basis); z.ai P3-9a —
    the Pregões window disclosure; the ONE declarative signed
    palette (YRLY_SIGNED → payload.columns[].signed → the table,
    the exports AND the PNG painter read the same flag — the .60
    exports signed DARF/Pregões/Custo the table left neutral);
  · THE SYNC ROUND — "Forçar sincronização" arms QUEUED jobs too
    (z.ai P3-5 + openai P2: the arm rides BEFORE the dedupe
    early-return, and the grouped chain arms the members it does
    not own); the b3_dividends errors tolerance scales with the
    ATTEMPTED set (z.ai Q3: a retry-tail walk that hard-fails its
    every attempt can no longer stamp fresh behind its skipped
    roots — it poisons and heals itself) while the .17 minority-
    canary contract stays (openai's 7/91/2 counterexample stamped
    — the USER'S own 2-ok/73-degraded machine shape owns the
    contract; a real outage trips the 15-consecutive breaker, and
    the detail discloses the split by name);
  · THE TRIPWIRE'S FOUNDING CASE (openai P1 + z.ai P2-2) — a test
    that DELETES a watched b3 file gets its bytes BACK (the .60
    walk restored only files that still existed); a FAILED
    quarantine copy never overwrites the current bytes (openai
    P2); the b3 half lives in its own extracted helper so the
    suite pins the restore paths directly;
  · THE BELT'S STANDARD SHAPES (z.ai P3-4 + openai P3) — sendmsg's
    optional args, the connected-socket no-address sendto lets the
    REAL error surface (CPython requires the address — a TypeError
    must read as the bug it is, never the belt's refusal), the
    AF_UNIX datagram owns the family exemption;
  · THE CLIENT — the anchor toolbar's two mismatched tags (z.ai
    P3-1), the modifier-click guard RETURNS before switchView (z.ai
    P3-6 + openai P2: Ctrl-click used to open the tab AND switch
    the current one), the Busca options family (one rose for the
    whole family — the strike digits never match the suffix
    palette, every option fell to the whole-ticker hash), the
    compound category value reads the longest vocabulary entry it
    contains, the listing header's balanced chrome, and ITAG joins
    the ACTIVE indices (the user's ask);
  · THE INFRA — the js-smoke gate rides CI as its OWN job (openai:
    the harness only rode a skipping pytest module — a node-less
    runner served green while the JS gate never executed), the two
    stale test stubs accept the hermetic kwarg (34 swallowed
    thread warnings — real exceptions hid behind the noise), the
    240→365 docstring drift + the IRRF/DARF numeric pins (openai
    P3), and the delivery page becomes the TEMPLATE (docs/release/
    release-page-template.html + RELEASE_PAGE.md — the .60 page's
    copy buttons died on one stray bracket in the script block;
    the template's hardened copy engine catches the clipboard
    rejection and falls back).

[1.0.0.60] THE FOUR-REVIEWS-EXECUTED + THE USER'S-OWN-SYNC-ROUND —
the user's own asks (the four-frontier-LLM reviews of the 59 commit
— claude · mistral · openai · z.ai, every finding executed or
disclosed; the shared-db startup report: the 1317-ok walk that
still read "desatualizado", the 81-emitter manual re-walk, and the
"check the sync buttons and also Sincronizar tudo and Forçar
sincronização"; the 📋 Resumo asks: R$ on Proventos too, the /posicoes
URL ON THE TAB LINKS, more columns "suggest more columns to be
added, hide them at first, so i can choose which ones i actually
want to display", the Ano switch on the LEFT (the .cart-year-picker
far-edge push centered it inside .pos-tools), and the exports
carrying the table's own zebra + TOTAL highlight "with bigger font,
different background and bold data"; the lint/pytest report — 94
Windows failures, every one the new socket belt's unconditional
``socket.AF_UNIX`` read) + THE EXECUTED REVIEW FINDINGS:

  · P1 WINDOWS — the belt reads AF_UNIX via getattr(None) now
    (openai's P1: 93 CI failures + the user's own 94 — the fixture
    itself crashed on Windows before a single test ran) and the UDP
    door closes with it (sendto/sendmsg ride the loopback policy —
    openai's P2 ran the repro: a datagram to 192.0.2.1 left the
    process untouched);
  · THE SYNC ROUND — the marker's errors clause learns the REAL-
    machine tolerance (≤2% capped at 25 hard errors still stamp:
    the 1317-ok/7-errors startup walk left the source
    "desatualizado" and every boot re-walked 1398 emitters; the
    errored roots keep no row so the incremental pass retries
    exactly them); "Forçar sincronização" reaches the BULK engines
    as force=True (the 59 path dispatched b3_dividends force=False
    — "Forçar" re-walked the stale roots and the no-op advice
    pointed at a button that ALSO walked incremental); the seeded
    label means only the empty-sync_state bootstrap ("81 emissores
    (seeded)" was the stale-retry set); openai's P2 — the CAD
    barrier fails CLOSED on an unreadable freshness walk, the CAD
    CSV validates required headers + a meaningful CD_CVM population
    BEFORE the table is replaced, and the bridge's availability gate
    demands a USABLE record (not any single row);
  · THE RESUMO MATH (the four reviews' books, all executed): the
    dark-start fallback anchors at bisect_LEFT (z.ai's P2-2: a
    close ON the period's first day is inside it — the year row
    contradicted its own months), reads the START-EDGE state
    (mistral F6 + claude: the 59 read took the state AT the
    fallback close and silently dropped an intra-window buy's known
    gain), answers '—' on a SELL inside the dark window (openai's
    P2: a partial sale mixes a known realized gain with an unknowable
    opening), and the STALENESS GATE (365 dias — claude's P2: a
    2-year-old close no longer anchors an edge; the whole-dark year
    answers '—' and the gap gain stops landing in the next year);
    MAX/MIN close the window at the last HELD date (z.ai's P3-3: a
    book that exited in June answered MIN R$ 0); the dark note
    collects the tickers that actually darkened a read (mistral F3)
    and carries the telescope disclosure (mistral's F2); the IR read
    rides the SAME snapshot as the walk (openai's P2) and an
    unrecognized engine month LOGS (z.ai's P3-8);
  · THE RESUMO TAB — the 🧱 reorder ACTUALLY reorders (mistral F1 +
    openai's P2 + z.ai's P2-1, all three: the 59 stored order was
    only a membership set — the drag/▲▼ reorganized nothing; both
    the table AND the export route order by the client's own list
    now); Proventos wears R$ (the user's ask) and joins the SIGNED
    palette (a short payer's debit reads red — mistral's polish);
    SIX NEW COLUMNS hidden by default (Custo · Valor · Patrim.
    médio · IRRF · DARF · Pregões — the user's ask, ticked via 🧱);
    the row badges its own dark tickers (z.ai's one-thing); the
    exports carry zebra + the TOTAL highlight (bigger font,
    different background, bold — the user's ask) and the date stamps
    read Brasília (openai's P3 + z.ai's P3-6);
  · THE TABS — every carteira pill is an ANCHOR with its deep link
    (/posicoes included — the user's ask), a plain click keeps the
    in-app switch and the URL follows;
  · THE PG LAYER — the ``IS ?`` translation is case-insensitive
    (openai's P3 + z.ai's P3-1: a lowercase speaker rode through
    untranslated); the tripwire promises a restore only when the
    bytes went back (mistral F5 + openai's P2 + z.ai's P3-4) and a
    live file that can't be backed up fails the session up front;
    the meta backfill sequencer captures the pytest verdict BEFORE
    its staggered sleeps (openai's P2: a child spawned between tests
    read a blank environment and fetched for real); the instrument
    classifier picks the dominant BDI first, then the spec within it
    (claude + openai + z.ai: the 59 dominant-PAIR query could flip
    the class — openai ran the 90+80-vs-100 shape);
  · THE ROADMAP — the painel-card registry grows by the four
    reviews' suggestions (liquidity · IR headroom · dividend
    reliability · fundamental deterioration · macro pulse · cash
    drag · turnover · correlation · yield-on-cost · seasonality ·
    pending corp-actions · beta · realized-vs-paper · worst/best
    days · IRRF · earnings risk · rebalance radar · simulation-to-
    goal), organized by category, plus the fixes to the registered
    eight (the benchmark card's IPCA/SELIC reads, the concentration
    card's net long/short, the volatility card's wealth-curve basis,
    the TWR disclosure).

[1.0.0.59] THE SIX-FRONTIER-REVIEWS-EXECUTED + THE RESUMO'S-OWN-TABLE
ROUND — the user's own asks (the shared-db PostgreSQL errors pasted
verbatim — the cash/stock dividends DELETE "syntax error at or near
\"$3\"" and the cotahist "must appear in the GROUP BY clause"; the
📋 Resumo table's own read — right-aligned headers and data, R$ on
Realizado · Taxas · IR · Compra · Venda · Aporte, no font color on
% Total · % Lucro · % Prov · MAX · MIN, alternating row colors, the
TOTAL row standing out (lighter in dark themes, darker in light
ones, a bigger font), the Ano switch LEFT with 🧱 Colunas + a
renamed 💾 Exportar on the RIGHT, the export pop closing on an
outside click, the 🧱 Colunas manager "so we can hide, add new
columns, reorganize, not just up and down", and the /posicoes URL
beside /resumo; "lint / pytest errors"; "check the other LLMs
reviews, asked more frontier models this time"; "review the commit";
"check if the formulas to calculate the lucro, etc on 📋 Resumo are
correct"; the painel-cards roadmap ask; the general bug hunt) + the
SIX frontier reviews of the 57+58 commits (mistral · claude 1 ·
deepseek · openai · claude 2 · z.ai — the widest review round yet:
two of them RAN the tiers, all six converged on the same two release
blockers) executed whole.

THE TWO RELEASE BLOCKERS, DEAD: (1) the 58 sheet rewrite re-forked
`_pct` at module level and the ONE-HOME pin failed deterministically
on every `-m "not slow"` leg (all four RAN-capable reviews caught it)
— the variant is genuine (None → '—' + the ±0,005 zero-snap) and is
REGISTERED now (the pin's own documented path), with the matching
line in _fmt.py's variant list; (2) the suite wrote the REAL data
root from inside tests and called B3 for real (the meta thread →
build_company_header → resolve_snapshot → shares_at →
_auto_sync_bridge → bridge_sync → _ensure_dividends → a real
httpx.get; z.ai root-caused v212's spawn end to end with a thread
dump) — the bridge self-heal owns the proventos self-heal's own
PYTEST hermeticity guard, the meta worker owns the SPAWN-TIME
capture (PYTEST_CURRENT_TEST is absent BETWEEN tests — a leaked
daemon waking in the gap used to run anyway), and the conftest
refuses every non-loopback socket (claude 2's own ask — loopback
stays open for the pgserver tier; BRAFIN_TESTS_ALLOW_NET=1 is the
deliberate-online escape hatch).

THE POSTGRESQL PORTABILITY PAIR (the user's own shared-db log): the
dividends MERGE identity speaks SQLite's NULL-safe `IS ?` (three
call sites) and PostgreSQL refuses it — the PG layer now translates
`IS ?` → `IS NOT DISTINCT FROM ?` (and the NOT twin) outside
literals, the same family the LIKE/DESC/rowid rewrites own; and the
BDI classifier's dominant-spec query grouped by bdi_code alone with
spec_code bare in the SELECT (SQLite tolerates; PostgreSQL refuses)
— GROUP BY bdi_code, spec_code now, the dominant pair answering the
same bdi on every real series.

THE RESUMO MATH, ADJUDICATED BY THE REVIEWS (the user's own
question, answered): mistral EXECUTED the boundary math against
hand-computed books — the 58 Δ (strict start · inclusive end, the
period's own edges) is exact, the months telescope, the identity
holds row for row. The four real defects the round fixes: (a) the
DARK WINDOW (claude 2 seeded it: a 2024 buy over a series that
starts in 2025 answered Lucro 0,00 for 2024 and booked the whole
move in 2025) — a held leg with no close at an edge is UNKNOWN,
never a fabricated zero, the period answers '—' with a note naming
the ticker (the start edge may fall back to the series' first close
INSIDE the period, provided the leg survives it — the dark window's
own gain stays unbooked forever, honestly); (b) the SHORT DEBIT
(deepseek P2-1: max(0.0, qty) vanished a short payer's debit and
the sheet answered a gross receipt that never happened) — the join
is SIGNED, the ledger's own contract; (c) the IR UNAVAILABLE read
(claude P2-3 + openai P3: a failed engine answered a real-looking
0,00) — both failure shapes (the raised exception AND ok=False)
answer '—' and LOG, the month key is normalized, and a numeric IR
pin owns the engine's own key; (d) the % divisor's caixa leg
(mistral F6 + openai P2 + deepseek P2-4: a failed ledger quietly
degraded the divisor to equity-only while the note said "ações +
caixa") — the % answers '—' with the note owning the fallback, and
the pregões-only averaging is disclosed. Plus openai's inplit
destinations (a position that migrated A→B with no later B tx was
invisible — the ladder/price/event ticker sets carry new_ticker
now), openai's net-zero MAX/MIN day (a long+short book offsetting
to exactly 0,00 on its first quoted day skipped a genuine
valuation — held-ANYTHING owns the window now, never the net
equity's magnitude), and the JS column map (openai's P2 + z.ai's
P3-7: the tab re-declared all 14 pairs by hand) — the service ships
the serialized YRLY_COLUMNS and the tab renders FROM the payload.

THE ONE CLOCK, TRULY COMPLETED: the IR engine (mistral's F4 + z.ai's
P3-4 — ir_helper's two host reads) and the portfolio service's own
validation/stamps (claude 2's P3 — a UTC host late in the Brasília
evening accepted a transaction dated "tomorrow" that the Resumo's
settled seam then left out) read Brasília now, and the three
clock-pairing test seams (offline_reads' window labels · the IR
in-progress month · the v212 twin) read the service's own clock.

THE INFRA FINDINGS: the freshness memo's signature stat'd only the
main db while these DBs run WAL — a commit lands in the -wal, the
pooled readers block the checkpoint, and the memo served the
pre-write stamp over fresh data (mistral F2 EXECUTED the mechanism;
openai's external twin: a LEFTOVER local file must never lend its
frozen stat to a server read) — the sidecars' (mtime_ns, size) join
the signature and external mode rides the TTL regardless; the
tripwire (mistral F3 + openai P2 + z.ai P3-1/P3-2) — the inode and
device the 57 claim promised join the compare, the pre-restore
bytes are QUARANTINED beside the shadow, and the message owns the
rollback and the concurrent-writer possibility (it used to blame
the test whose teardown fired while silently rolling back a live
sync's rows); the CAD barrier (claude 2's P3) — a failed ledger is
not forever: the durable marker answers for the failure too (a
fresh marker means data landed within the window, bridge runs; the
54 pin's table grows the third row); and the Resumo PNG painter's
fixed colW=96 overflowed at R$ 1M+ (z.ai's P3-6 measured it) — every
column is MEASURED now (header + every cell, its own font).

[1.0.0.58] THE RESUMO-TAB'S-OWN-SPREADSHEET-STRUCTURE ROUND — the
user's own ask, verbatim: "check the pdfs i want for all the years and
for each year, with a selection to choose the desired year, current
should be default … i want it the way its structured on the pdfs as i
had on my spreadsheet" — the two uploaded PDFs (ALL.pdf · YEAR.pdf,
"JNC - Controle de Ações") are the tab's own blueprint now, read from
the files themselves this round (the 57 shape was built from
inference and the user called it: "you kinda did what i wanted, but
not fully").

THE SHEET'S OWN 14 COLUMNS, both views, in the sheet's own order and
the sheet's own number shapes: Total ('R$ 72.950,58') · % Total
('38,29%') · Lucro ('73.944,00') · % Lucro · Proventos · % Prov ·
Realizado · Taxas · IR · Compra ('810.599', integer) · Venda · Aporte
(signed, aportes − retiradas) · MAX ('R$ 75.767') · MIN ('-R$ 200')
— one shape map (YRLY_COLUMNS), the service formatting the raws, the
route and the tab and every export reading the SAME map, never a
second hand-maintained copy.

THE TWO VIEWS + THE YEAR SELECTOR: the ALL.pdf walk (one row per
ANO, first column 'Ano', a Total row at the bottom) and the YEAR.pdf
walk (one row per mês Jan..Dez, first column header the year itself,
its own Total row) — the selector rides the tab's toolbar ('Todos os
anos' + one option per year, the CURRENT year the default), a switch
re-renders from the cached payload, and the 💾 export quartet
(💾 Exportar a tabela · 🖼️ PNG · 📊 XLSX · 📄 HTML) serves the VISIBLE
view (the year param rides the server legs; the 15-column PNG painter
measures the table's own column count).

THE MATH, EACH COLUMN'S OWN HONEST READ (the sheet's identity Total =
Lucro + Proventos − Taxas holds row for row — pinned): LUCRO is
realizado + the mark-to-market Δ NÃO realizada, BRUTO de taxas (the
fee-free PM ladder — the same _ticker_ladder, never a forked
numeric); [1.0.0.58] the Δ reads the book's state at the period's
OWN edges (qty · PM · close at the period's start, strictly before
it, and at its end, inclusive) so a sell between pregões lands its
realized leg in the month it happened — the pre-58 walk re-used the
last walk-date's state and answered Fev −50 for a book that had
actually earned +50 that month, the wrong split on every month after
a sell (the months still summed, but the sheet's own month story
lied); REALIZADO off the fee-free ladder; PROVENTOS the gross PAID
entitlement (rate × qty at the data com, pay date inside the period);
TAXAS the txs' own fees; IR the IR tab's own estimate engine; COMPRA/
VENDA the traded money; APORTE net deposits; MAX/MIN the patrimônio
extremes over the period's pregões (a period without pregões answers
'—', never a made-up 0); % over the period's average total wealth
(ações + caixa).

THE 58 BUG HUNT — the div12 flake on the 57 commit: the 57 round
moved every 'today' in portfolio_provents to the Brasília clock (the
ONE CLOCK completion) but the positions foot test still seeded its
"paid today" event on the HOST clock — on any host whose local date
runs ahead of Brasília (a UTC+8 box between 21:00Z and midnight, the
CI's own timezone legs) the event landed as a FUTURE ex-date and the
entitlement join honestly dropped it (div12 None, the red the 58
round caught while re-running the 57 suite). The test seeds its
dates on the service's ONE CLOCK now.

[1.0.0.57] THE FOUR-FRONTIER-REVIEWS-EXECUTED + THE USER'S-NEW-REPORTS
ROUND — the user's own asks (the new 📋 Resumo tab BEFORE 📌 Posições
"to show Resumo" — the spreadsheet's own columns, "MAX and MIN are the
patrimonio, the rest i guess you can figure out whats what and how to
calc it", "instead of color background, use the colors to the font",
"also add 💾 Exportar a tabela 🖼️ PNG 📊 XLSX 📄 HTML to those
tables"; the b3_dividends "[b3_div] never finishes as it tries to
fetch everything and its slow" + the PETR4 probe warning "check fix
or remove this warning, PETR - PETR3 - PETR4 i dont know what should
you look for in that db"; the delivery page "again page got worse,
less info, less tables, less emotes" + the split install commands +
"and tests"; the README update) + the FOUR frontier reviews of the
56 commit (mistral · deepseek · openai · z.ai — every P1/P2/P3
executed, adjudicated or pinned) + the review of the 56 commit + the
general bug hunt the round asked for.

Z.AI'S P1 — THE ZOO LEAK, DEAD (the round's only REJECT): the 56
round's raising-ladder pin called _ZOO() without the database_root
fixture, so its synthetic instruments.db went to the PRODUCTION root
— a fresh clone went 3-RED on every tier (the completeness pins read
a table-less partial file as a real sync) and a real-catalog box grew
8 zoo rows per suite run. The fixture joins (one word), the
completeness pins skip on a partial catalog (a file existing is not
a sync), the tripwire watches the b3 catalogs themselves now (shadow
copy + shape compare + restore — the dividends twin that pre-existed
at 55 rides the same belt).

MISTRAL'S F1 + OPENAI'S P2-1 + DEEPSEEK'S P2-2 + Z.AI'S P3, CONVERGED
— THE ONE CLOCK, COMPLETED: the 56 round moved the 🎯 Meta mensal
bar's MONTH KEY to brazil_now() but left the paid filter on the HOST
clock, so a UTC host (docker's default) disagreed with its own bar
for ~3h every day — mistral EXECUTED the seam (card 200,00 vs bars
0,00 at 2027-01-01T02:00Z) and all four reviews named it. Every
'today' in portfolio_provents reads Brasília now (the _today()
helper), the pin's min(host, BRT) crutch is RETIRED, and the pin
carries the tz_sensitive marker (the TZ=UTC CI leg owns exactly this
seam). The boundary repro runs through the real rig: the card and
the bars agree on BOTH sides of the Brasília midnight.

OPENAI'S P2-2 + MISTRAL'S F2 + MISTRAL'S TICK NOTE — THE PROVENTOS
TICK'S OWN HONESTY ROUND: the 56 shape destroyed both charts at
fetch START (a slow tick left the canvases BLANK — the charts now
die only when the new pane replaces the old one, after the
generation check), a tick that answered an error/empty payload
replaced the working pane with the error box (a refresh never blanks
a working view — the PROV_ERR harness run executes the guard), and
the old boot's 60s interval + document-level visibilitychange
listener leaked forever across HTMX re-entries (the frozen st.view
kill-check never fired while its $() found the NEW pane — the BOOT
EPOCH on window retires both, and the listener REMOVES ITSELF). The
sort twin keys the TABLE inside the pane now (deepseek's P3-3 —
same-named columns can never cross-restore).

DEEPSEEK'S P2-1 — THE PURE-SHORT COMPOSITE: "any short → —" threw
away the one honest number a pure-short book owns (Σcost ÷ Σqty with
both negative = the average SHORT price). The guard is the MIXED
book's alone now: pure-long keeps its composite, pure-short finally
gets its own, mixed stays "—" — the pure-short pin rides beside the
56 mixed one.

THE B3 STRAGGLER PIN'S THREE KNOBS (z.ai's P3 + openai's P2-3 +
deepseek's P3-1): the 0.25s submit gate is a module constant now
(_SUBMIT_FLOOR — the pin shrinks all three knobs together, the
machine-speed margin ~0.10s → ~0.29s), and the publication wait is
on the OBSERVABLE (the cache itself, bounded), never a fixed 300ms
sleep.

THE DEAD-BRANCH DETECTOR'S OWN GRAMMAR (mistral's F4 + openai's
P3-4 + z.ai's #9): `for (; 0; )` flags now (the cond-slot literal
the 56 regex missed), `do { … } while (0)` is SPARED (its body runs
once — the 56 verdict was wrong for the form), and the supported
grammar is NAMED exactly in the harness (the falsy loop literals,
the if mispaste shapes, and what stays outside: 0.0 · 0x0 · 0n ·
!true · while (null) · compounds — a parser's job, on the record).

THE FRESHNESS WALK'S PER-FILE MEMO (mistral's F5 + openai's P3-5 +
deepseek's P3-4 + z.ai's #7): the barrier's success path walked
~25 catalogs with a read-only connection each on every bridge click
— verdicts that only change when a DB is WRITTEN. Each probe keys
its file's own (mtime, size, inode) now: an unchanged file answers
from memory, a sync that lands re-probes exactly that db (the
signature IS the invalidation — no TTL window in file mode).

THE USER'S OWN TWO — the b3_dividends walk and the 📋 Resumo tab:
the walk's retry ladder never rides a TIMEOUT again (the ladder was
built for the portal's 403/429 rate-limits — a hung source retried
TWICE with the family sleeps: 3×8s + 4s + 10s = 38s per root, ×15
roots ÷ 6 workers ≈ two-and-a-half minutes before the breaker could
trip; a timeout raises after the first attempt now and a dead
source aborts in ~25s), and the health probe's notes lead with the
SOURCE-level read ("a fonte não está respondendo (sonda de saúde:
…)") — the ticker that confused the user leaves the messages, and
the abort detail no longer repeats it. The Resumo tab is the FIRST
carteira tab: one row per year (aportes · retiradas · compras ·
vendas · proventos · patrimônio fim · MAX · MIN · variação), the
sign colors on the FONT, the 💾 PNG/XLSX/HTML export quartet, the
/resumo deep link, and its own service + routes + pins
(portfolio_yearly.py — the ladder's own run_qty × the cotahist
close at each pregão, the proventos entitlement join, the Caixa
ledger).

THE DELIVERY PAGE'S OWN ROUND: the 56 page was thinner than the 54
one ("again page got worse, less info, less tables, less emotes") —
the 57 page restores the full detail + the tables + the emotes, and
the commands split into THREE blocks each with its own copy button
(install+run · git · tests), plus the review prompt block.
"""

__version__ = "1.0.0.66"

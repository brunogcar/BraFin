"""core/version.py — [1.0.0.45] THE ONE VERSION STAMP.

[1.0.0.45] THE EXTERNAL-DB CORRECTNESS ROUND — the user's own ITR
run caught the direct-write layer's first real failure chain
(``null value in column "id" of relation "empresas"`` →
``current transaction is aborted`` → the whole file's schema rode
the rollback → ``relation "contas" does not exist`` on the pages
afterwards), and three frontier reviews (openai · deepseek · z.ai)
converged on the same seams. The answers: the rowid-alias identity
in BOTH doors + the in-place heal on a no-op CREATE (the 42/43-
migrated servers carry plain bigint ids); the aborted-transaction
recovery (one failed statement no longer eats the file — and the
44 rollback's own status read was a silent no-op, the attribute
lives on pgconn and IDLE is 0, not 1); the psycopg→sqlite3 error
emulation (the engines' except sqlite3.Error handlers ARE the app's
error UX — a raw psycopg class 500'd the page and never armed the
cooldowns); total(); the OR REPLACE arbiter across EVERY unique
constraint (openai's P1) + the bare table-level PRIMARY KEY/UNIQUE
the 44 parser silently dropped; the boot's index/identity walk
gated on EXTERNAL MODE, not the push door (it never ran in
direct-write mode — the carteira's PK-only scans and the user's
plain bigint ids); the three-review P1 set (the external-only
session stamp, the block-comment splitter, the julianday calendar
guard, the ±hours paren, WEBUI_DB_WRITE failing loud, the FRE
window that grows); and the UI
round the stale ?v cache hid for two releases — the bump itself,
the pills under the title, the heatmap's four boxes, the restored
DCF+TIR table, the De→Para split into % Total · % ON · % PN, and
the 🤖 Revisão LLM tab.

[1.0.0.44] THE EXTERNAL-DATABASE ROUND — the user's own architecture,
in their own words: "from the moment we select external and set db,
its there where it would update with the run of webui, not the
files… the external db will be the only and truth place for data".
With WEBUI_DB_SOURCE=external the sync engines now write DIRECTLY to
PostgreSQL — the files stop being the ingestion buffer — and the
round closed every break the user's own production run caught, page
by page. The answers:

· THE DIRECT-WRITE LAYER (the architecture the user asked for from
  the start): data_sources/_base/pg.py grew the WRITE twin the sync
  engines speak — PGWriteConnection/PGWriteCursor emulating the
  sqlite3 surface they already ride (CREATE TABLE/INDEX translated,
  ``AUTOINCREMENT`` → identity, FKs/COLLATE dropped, identifiers
  folded), ``INSERT OR REPLACE/IGNORE`` → ``ON CONFLICT (the real
  PK from pg_index, ordered) DO UPDATE/NOTHING`` upserts, PRAGMA
  table_info from the compat master, ALTER TABLE splicing the compat
  DDL, executescript's DDL door) — one bounded WRITE SLOT SEMAPHORE
  (WEBUI_DB_WRITE_POOL_SIZE, default 8) serializes the writers the
  way SQLite's own file lock always did. ``WEBUI_DB_WRITE=file``
  keeps 43's files+push contract as the RECOVERY door (a torn
  direct-write server, a --refresh); the sync verdict answers its
  own honest "gravado direto no servidor" and never pushes what the
  engines already wrote. .env.example stays an EXAMPLE — never a
  config source.
· THE SETTINGS LATCH SPLIT (the .bak discipline's own residue): a
  PARSE-latch (corrupt JSON, last-good in memory — the save IS the
  heal) never again blocks the write-back the way a stat-latch (AV
  lock, boot-on-corrupt) legitimately does; both pinned.
· THE TWO DEAD PAGES (the user's own run, PGMN3): the Insiders tab
  died on ``syntax error at or near ':'`` — an apostrophe inside a
  /* block comment */ flipped the placeholder walker into a phantom
  literal and every ``:brt`` after it reached PostgreSQL
  untranslated (block comments strip BEFORE every pass now); the
  Posição Acionária tab died on ``for SELECT DISTINCT, ORDER BY
  expressions must appear in select list`` — the FRE resolver rides
  its own Python dedupe (dt_refer joins the SELECT, first-sight
  dedup, the same answer both engines always gave).
· THE SWEEP BEHIND THEM (one construct short, four more classes
  found): GROUP_CONCAT → string_agg with the ::text cast (the four
  CVM company-search aggregates — dfp/itr/ipe/fre — plus their
  ``GROUP BY cnpj, nome, cd_cvm`` shape PostgreSQL demands),
  julianday → the regex-guarded 'J' Julian day number (the proventos
  fingerprint's own date aggregate — garbage text answers NULL the
  SQLite grain, never a crash), and date(<expr>, '-N days') on a
  NON-'now' argument → the to_char round-trip (the portfolio
  calendar read; SQLite's date() answers TEXT, the twin must land on
  the same type or the comparison dies on text-vs-date).
· THE dict(row) PARITY: PostgreSQL folds unquoted identifiers to
  lowercase, so the engines' CamelCase reads answered folded keys —
  PGRow's case-insensitive twin kept ``row["Data_Movimentacao"]``
  answering but every engine's ``dict(row)`` rebuild died on the
  lookup. PGCursor now answers sqlite's OWN column spelling
  (_sqlite_col_names: alias when one rides, the bare identifier's
  last component, else the item's own text — the sqlite naming
  rule); ``*``/``t.*`` expansions keep PostgreSQL's description
  (never worse, only equal).
· THE INDEX DOORS (the carteira baselines' 70s+ per card): the
  migration IMPORT now builds the file's own CREATE INDEX statements
  (SET LOCAL search_path — the unqualified index DDL searched
  public and died; a SAVEPOINT belt — a caught error does NOT
  un-poison a PostgreSQL transaction, the whole import rolled back),
  and the boot's ONE-TIME walk (ensure_server_indexes, stamped in
  public.brafin_maintenance) heals the servers 42/43 migrated with
  PKs only — counting only what it genuinely builds (an IF NOT
  EXISTS no-op never reads "created"), plus the AUTOINCREMENT
  identity backfill. A migrated server heals itself on the next
  boot; a fresh sync's own ensure_schema owns its indexes from day
  one.
· THE LIVE-QUOTE SESSION STAMP'S OWN TYPE ERROR (the 44 draft's
  residue, caught by the pin): _br_session_date called the domain
  catalog's one-arg connect with the base catalog's three-arg shape
  — TypeError on every probe, silently swallowed, the stamp degraded
  to the calendar day (the exact stale-labels-current class the
  session-of-record rewrite exists to close).
· THE USER'S UI LIST: the period pills (Anual/Trimestral/Mensal)
  ride their OWN LINE under the chart title (Preço's "Início vs
  Fim" + Financeiro's "Conversão da Receita em Lucro"); the
  valor-intrínseco layout the user called one ugly split column is
  the nine-metric KPI card grid with its own data legs; the posição
  acionária "Mudanças" table reads its Δ p.p. by SIGN (green
  positive, red negative) and the Leitura column splits into the
  movement data beside the prose; the proventos-sustentabilidade
  walk parallelizes (the "⏳ Calculando…" that never finished) and
  the Lucro 12m column colors by VALUE (the formatted-string sign
  parse missed the "R$ -1,2 mi" shape — a losing payer read
  green); the Diagnóstico panel shows its warning DETAIL inline
  (the header counted "1 avisos" the body never showed — the
  lending.db 645.7MB/6d warning is visible under its row now).
· THE LAUNCHER: run.py auto-installs dependency drift (verify →
  pip install -r requirements.txt → re-verify, fail-open) — the
  SD.Next discipline the user asked for: nobody reads a changelog
  to learn a requirements.txt line moved.

[1.0.0.43] THE CARTEIRA/EXTERNAL ROUND — five frontier reviews of
1.0.0.42 (claude 1 · deepseek · openai · claude 2 · z.ai — four RAN
their repros) found the external layer three engines short of its
own claim, and the user (already RUNNING external mode in
production) asked for the honest automation: "from the moment we
select external and set db… we dont have to sync every time". The
1.0.0.43 answers:

· THE BOUNDED POOL (the user's own FATAL run — `sorry, too many
  clients already` under a busy valuation page, every engine
  failing at once): the 42 layer pooled one psycopg handle PER
  (THREAD, SCHEMA), uncapped and never evicted — a rotating web
  thread pool × one schema per engine × a page that opens one
  engine per metric grew the standing count into the hundreds.
  ONE process-wide pool now: capped (WEBUI_DB_POOL_SIZE, default
  10), shared by every thread, BORROWED per engine read and
  RETURNED on the engine's own finally-close (the standing count
  is the in-flight reads, never the thread count); a saturated
  pool queues (WEBUI_DB_POOL_WAIT) and answers its own loud PT-BR
  error instead of a server-side FATAL; a broken handle is
  discarded on return, never pooled; the JSON mirrors carry a 60s
  cooldown so a down server never taxes every portfolio mutation
  with a connect timeout; the import path got its own
  connect_timeout. docs/webui/POSTGRES.md §"The connection
  budget" owns the math (pool + 1 push + 1 boot ≤ the server's
  max_connections).
· THE EXTERNAL PUSH (the user's own ask): every sync verdict that
  landed data pushes the files it wrote to the server copy — a
  STAGING schema + one millisecond DROP+RENAME swap (a serving page
  never waits behind a 20M-row import; a failed push never touches
  the serving copy) — and every portfolio/settings save mirrors
  its one JSON document. WEBUI_EXTERNAL_PUSH=0 keeps 42's manual
  --refresh contract; run.py's boot line tells the new truth.
· THREE ENGINES THAT DIED IN EXTERNAL MODE, FIXED: the focus family
  (COLLATE NOCASE → lower() both sides — the collation does not
  exist in PostgreSQL), the VLMO/Insiders family (SQLite's :name
  placeholders translated to %(name)s + the mapping rides
  untouched — 42's tuple(params) handed psycopg the KEYS), and the
  CAD search (the unaccent() custom function translated to
  translate() + create_function answers a no-op on PGConnection).
· THE TRANSLATOR'S SILENT-WRONG-ANSWER CLASS, CLOSED (claude 2's
  RAN table): LIKE → ILIKE (SQLite's LIKE is ASCII-case-insensitive;
  PostgreSQL's answered 0 rows over data that existed), DESC →
  DESC NULLS LAST (the NULL row won every ORDER BY … DESC LIMIT 1),
  rowid → ctid is literal-aware now (a 'rowid' LITERAL became
  'ctid' and answered 0 rows), -- comments strip before every pass
  (an apostrophe inside a comment poisoned the literal walker),
  date('now', ?) keeps its placeholder (the modifier rides as the
  interval).
· THE PRAGMA PARSER IS SQLITE'S OWN ANSWER AGAIN (claude 1's P1 —
  24 OF THE 71 SHIPPED TABLES disagreed, exactly the ones whose DDL
  carries -- comments; cotahist answered 25 columns without
  refdate/symbol/bdi_code): comments strip, quoted keyword-named
  columns ("check") are always columns, DECIMAL(10,2) keeps its
  closing paren, CONSTRAINT pk PRIMARY KEY (a, b) arms its pk
  positions — pinned differential against sqlite's own PRAGMA,
  shape by shape, plus the end-to-end push test.
· THE MIGRATION'S OWN TWO P1s (openai): the source snapshot rides
  an explicit BEGIN (a sync committing between two table reads gave
  the import a MIXED generation), and both manual sqlite URIs ride
  ro_uri() (a # in the path opened the WRONG database and reported
  success); --verify --json-stores compares the DOCUMENTS (a stale
  copy passed a row count), a corrupt store reports instead of
  tracebacking.
· THE WALLS DEEPEN (openai's P1-3 tail, claude 2 RAN the bypass):
  SET/RESET/set_config mutations refuse loudly at the cursor (the
  session read-only flag was a setting away from off); the DURABLE
  boundary — a dedicated read-only ROLE for WEBUI_DB_URL — is
  documented in docs/webui/POSTGRES.md.
· THE TRIPWIRE'S OWN THREE HOLES (openai's P1-4 + P2-1, z.ai's
  P2-2): the raw-root capture rides python-dotenv's own parser
  (a ${BRAFIN_HOME} line snapshotted the literal), expanduser runs
  before the absolutize (a ~-shaped root guarded a nonexistent
  tree), and the .BAK siblings join the watched surface (a dirty
  save could destroy the previous recovery copy).
· THE RESIDUAL READ SITES ROUTED (claude 1's P2 + z.ai's scope
  note): the bridge connector and the _bridge resolver legs, the
  financials ticker-map read, the backtest window, and the
  screener's mis-scoped import — no page reads the files in
  external mode anymore; the freshness exists-gates open in
  external mode (a file-less install read "never synced" over a
  populated server — deepseek's P2).
· THE POLISH: the settings .bak validates before it copies (a
  corrupt primary never destroys the good backup — claude 1's
  P2-3), the probe masks query-string passwords (claude 1's
  P2-4), cambial's twelve-month seat demands the number AND the
  unit ("Últimos 12 dias" and "Últimos 120 dias" no longer win —
  openai's P2 — and the spelled "Últimos doze meses" reads too),
  compute_monthly_returns takes a None date without crashing (the
  pin's own battery found it) and carries the pins its quarterly
  twin always had, schema_for hashes the over-cap tail (two long
  names never fold onto one schema), the PGCursor resets its
  stale PRAGMA answer, and PGRow iterates VALUES (the sqlite3.Row
  twin contract, whole).

The carteira lens the round was named for: the insiders tab, the
bridge-resolved company links, the backtest window and the quotes
baselines all ride the external layer now — the same pages, both
modes, one truth.

[1.0.0.42] THE EXTERNAL-LAYER ROUND + THE USER'S UI LIST — three
frontier reviews (deepseek · openai · z.ai — two of them RAN their
repros against the pushed 4582c80) found the 1.0.0.41 external READ
layer unsafe to flip: the migration collapsed every b3/*.db onto ONE
schema (the user's own run died on `column "key" of relation
"sync_state" does not exist`), the pooled psycopg handle sat
idle-in-transaction holding ACCESS SHARE locks (the --refresh
TRUNCATE hung forever), one failed statement poisoned the handle
until restart, and the PRAGMA no-op emptied every b3 column probe.
The 1.0.0.42 answers: autocommit + a session-level read-only wall
PostgreSQL itself enforces; ONE SCHEMA PER FILE (b3_brapi ·
b3_after_hours…), the migration atomic per file with a 15s
lock_timeout and an import log (public.brafin_import_log); the DDL
folds to lowercase and the rows answer ANY case (the b3 CamelCase
family reads through the case-insensitive PGRow, PRAGMA table_info
parses the compat master's original DDL); the freshness probes ride
the same catalog the pages ride (a stale server copy can never read
"synced today" — the rig pins the divergence); the write refusals
cover the CTE door; and CI's ubuntu legs carry the embedded rig so
the external pins run for real. Plus the user's UI list: the DPA
cards read 2 decimals again, the histogram's current-price bar wears
an R$ marker inside it, Início vs Fim gained MENSAL, the period
pills sit LEFT of the charts they drive, the Valuation heatmap sits
in four métrica+valor groups (with Margem Bruta joining), the DCF
summary in three, the prose columns (O que significa · Leitura ·
Detalhe e análise) read left-aligned, the /ano chart reads
oldest-first with its PTAX line anchored on the year end (the bare
year ref never matched a month key), Lucro 12m reads its sign, the
Anual pane carries the yellow patrimônio line on its own axis, the
Por Cargo chart carries the blue NET bar, clicking Curvas loads its
first subtab without F5 (the catalog default was a hardcoded
"overview" curvas never had), the Fontes config table fits its
drawer exactly (the compact-button rule targeted a class the
partial never wore), and the carteira round proper: every leg of
directory()/positions() is named in _timings, the settings store
keeps its own .bak, the bridge/FCA reads ride the catalog (external
mode answers them too), and the 20M-row rig proves the whole read
stack sub-second at real scale.

[1.0.0.41] THE CARTEIRA ROUND — the user asked for "carteira in
general, focusing on debugging… how it interacts with data_sources
and databases… to make those pages more efficient", and the round
answers on four fronts:

(1) **THE DELETION, FIXED STRUCTURALLY.** The 1.0.0.40 suite shipped
one test fixture that wrote its synthetic book to the REAL data root
— the release-verification run replaced the user's carteira with a
2-ticker store (their .bak saved them). Three halves now: the
fixture isolates like every sibling; the ROOT CONFTEST carries a
USER-DATA TRIPWIRE (the two JSON stores are snapshotted at import
time and re-read after EVERY test — a test that changes either one
FAILS BY NAME, and the original bytes are RESTORED before the
failure raises, so even a buggy test can never leave damage behind
it); and a static audit pins that no test file ever writes a user
store through data_file( without an isolation in the same file.

(2) **THE 30-SECOND PAGES, CLOSED AT THE CONNECTION LAYER.** The
measured cause: the users/usuario payloads paid ~60 READ-ONLY
OPENS of dividends.db on every cold walk (two per held ticker — the
events join; a fresh service = every load past the events cache,
which a sync's mtime bump re-colds), and on the Windows/AV disk
class each open of a multi-megabyte SQLite file costs hundreds of
ms — the exact reported asymmetry (users/user pages 30s; the conta
page, riding the warm cache, 3s). The [1.0.0.41] READ POOL
(data_sources/_base/catalog.py): read-only connects serve a
per-thread pooled handle keyed on (path, mtime_ns, size) — the
first open per thread pays, the rest ride the same handle; a
rebuilt file reopens; the pool is OFF under pytest (the suite's
open/close semantics — the Windows unlink flows included — stay
exactly as they always were). Plus every state/directory/positions
payload carries ``_timings`` (its own legs) and a slow-read line
names the legs in the syslog drawer when a read exceeds 2s — the
next report self-diagnoses.

(3) **THE 1.0.0.40 REVIEWS, EXECUTED.** deepseek · openai · claude 1
· claude 2 · z.ai reviewed the 1.0.0.39 + 1.0.0.40 commits (openai
REJECTED 39 on the anchored-table bypass; claude 1 checked the 40
fluxo rule before it shipped and found the positive-word hole; z.ai
RAN a psycopg2 stub against the probe). Everything converged landed
pinned: the fluxo anchored path joins the picker (an aggregate table
keeping the legacy class/id anchor can no longer bypass the title
guard); the daily vocabulary is DIÁRIO-only (variação/histórico were
positive words — "Variação acumulada no ano" and "Histórico anual"
still won their mixed titles) with anual/mensal/semanal on the
aggregate side and the density gap 10→6 (a 7-day-spaced WEEKLY table
passed); the caption lookup is bounded to the table's own block (a
captionless table inherited the NEXT table's caption); a single-date
daily table is dense; the ANBIMA circular flag is consumed by the
header it classifies (a reordered layout swapped IPCA values into
PREF) + the ladder anchor is the Brasília day + the dot-mantissa
scientific form parses; core.pg_probe's psycopg2 branch holds the
cursor (it chained .fetchone() on execute()'s None — a raw crash
right after a successful auth) and every driver message is
credential-scrubbed; the cambial classifier consults _summary_key
before giving up (a reordered "Ano de 2026" summary dropped) and a
tbody-less table's bare header row never classifies (the shared
first_data_row guard — fluxo's hardest-won lesson, born into the
new parser) + the summary week range validates its dates;
attribution_report's events join rides offline (the one path the
1.0.0.40 sweep missed); docs/DATABASES.md's map is complete (b3/ 12
DBs — investor_volume · derivatives_summary · extra_catalog rows
added; the ddm header count corrected); the poison check-in UPDATEs
(a future column survives) instead of REPLACE; br_today's fallback
keeps the −3 arithmetic instead of the host clock; and the
stamp-movement pin (full-tier, git-read) ends the 1.0.0.39 class
(a round that ships stamped as its parent fails by name).

(4) **THE EXTERNAL READ LAYER IS LIVE.** The user's PostgreSQL
server probed all green, and the ask ("lets implement the
external") is answered: data_sources/_base/pg.py translates the
engines' SQLite dialect on the fly (placeholders · strftime · rowid
· the date('now') family · sqlite_master via a compat table) over
one psycopg connection per (thread, schema) — WEBUI_DB_SOURCE=
external routes every READ through the server, the SYNCS keep
writing the files (they own the writes), writes REFUSE loudly on
the external layer (WriteNotSupported), and the copy is refreshed
BY COMMAND, never automatically (the user's explicit ask): ``python
-m database.migrate_pg <url>`` imports (DDL per domain schema +
copy + the two JSON stores as JSONB), ``--verify`` counts both
sides table by table, ``--refresh`` re-syncs the copy, ``--dry-run``
shows the DDL — the boot pre-checks the server (driver +
connection) and the preflight panel probes it live. The .env is
rewritten top-to-bottom (every knob, in boot order, with what each
DOES); docs/webui/POSTGRES.md is the command runbook. The whole
path is pinned over a REAL embedded PostgreSQL (pgserver) in the
full tier: migrate → verify → dual-read through the real engines →
write-refusal.

Plus the user's own reports: the Curvas family's blank pane (the
route hardcoded the first sub as "overview" — a pane that does not
exist on that family; the boot now resolves the family's REAL first
sub), the Cambial Semana/Ano charts carry the Total/Comercial/
Financeiro bars + the PTAX line like Visão Geral/Mês, the two new
sources answer Cobertura (the static map never learned them), the
settings-panel Fontes table fits its width (fixed layout + wrapped
coverage — no scrollbar), and the release page carries
copy-markdown buttons. Verified: ruff clean · default 1682 · full
tier green (+ the embedded-PG pins) · clock-shift +8 green ·
TZ=UTC tz_sensitive 12 passed.

[1.0.0.40] THE MERCADO-FAMILIES ROUND — the user asked for mercado
"in general" ("focusing on debuging, and improving also how it
interacts with skills and data_sources, check if anything needs to be
reorganized, lots of new dbs, docs, etc, find bugs, edge cases, things
we missed") and the round answers with four fronts: (1) **THE
CROSS-LLM REVIEWS EXECUTED** (deepseek · openai · z.ai reviewed the
1.0.0.38 + 1.0.0.39 commits — two of them RAN adversarial batteries
against the shipped parsers and the suite, and every converged
finding landed pinned: the fluxo picker went TWO-SIDED — positive
daily vocabulary vs aggregate vocabulary, dense-dates structural
class under the titles, the feminine "acumulada" and the "Saldo…"
aggregate and the untitled-10-row-aggregate-beats-2-row-daily shape
all pinned; the focus backward year scan is BOUNDED to the region
after the previous table (a bare table no longer inherits the year
of the table before it); the freshness probe is POISON-AWARE (any
empty synced_at reads stale — a healthy sibling synced after a
poisoned slug no longer masks it); the multi-page sync COMMITS PER
SLUG (a later slug's crash never unwinds an earlier poison or
success); the dump pruner takes the .reason.txt twins with their
HTML; year_in_text strips every common date shape (ISO, dotted);
row_cells_raw carries the cell's own opening tag so a data-value on
the <td> is actually readable; the b3 conftest re-pin covers every
ORIGINALS name, not two tags; the zero-parse log says the truth
about whether the poison landed; BOT_HEADERS docstrings tell the
retired truth; pytest.ini states the slow-only tier contract).
(2) **TWO NEW MERCADO FAMILIES**: Fluxo Cambial (the DDM
/fluxo-cambial page — the summary + Semana/Mês/Ano histórico tables,
the shape-classified parser, the cambial.db family, and the
mercado page family with the monthly saldo chart + the PTAX
month-end line the BCB layer already owns) and Curvas de Juros (the
official ANBIMA ETTJ source — the public CZ-down.asp CSV, the
business-day ladder, the ettj.db with vertices + Nelson-Siegel
parameters per curve, and the mercado family with
Prefixada/IPCA+/Inflação implícita subtabs; DDM's page is a
republisher of the same ETTJ, the source note says so).
(3) **THE DATABASE/POSTGRES READINESS**: the .env documents the
file/postgres options honestly (WEBUI_DB_SOURCE=file today,
WEBUI_DB_URL reserved + validated with a pointer to the migration
doc), ``python -m core.pg_probe`` tests a PostgreSQL URL
(connectivity, auth, the CREATE/INSERT/SELECT/DROP rights the
migration needs) with zero new hard dependencies, and
docs/webui/POSTGRES.md is the operator's runbook (the probe ·
staging the URL · §9b's five steps). (4) **THE CARTEIRA SLOWNESS,
CLOSED** (the user's own 40-second
report on /webui/carteira + /webui/carteira/usuario): the page
loads walked the b3-dividends SELF-HEAL network sync per data-less
held ticker (sequentially, up to a 30s timeout each) — the ledger
family's read paths (cash_ledger · the received-12m/adjusted-cost
joins · the agenda) never said ``offline`` and inherited the
network default. The v2.1.9 contract ("the grid waits on local
SQLite only; the sync happens where the user asked for it — the
Sincronização page / the company page") now covers every ledger
walk by default, the deliberate 🪙 Proventos tab + the per-ticker
drill keep the heal, and the carteira levels wear the spinner +
elapsed loading card every other page already wore ("this page
doesnt show carregando and time like most of the others"). A
synthetic 16-ticker book: positions() 9.9s → 0.03s. Plus the
repo-reorg inventory (docs/DATABASES.md maps every db file to its
owner module — no file moves, the naming discipline holds) and
run.py's sdnext-style dependency automation verified green (no
requirements change this round — the pg probe is stdlib-first by
design).

[1.0.0.39] THE DDM-REDESIGN-RECOVERY ROUND (the retroactive stamp —
z.ai's P2-1 caught that this round SHIPPED with the 1.0.0.38 stamp:
the agreement pin checks that every reader agrees, not that the
number moved, so /api/v1/health and the MCP handshake advertised
1.0.0.38 for 1.0.0.39 code; the stamp discipline is back in-commit):
the user's own machine zero-parsed every redesigned DDM page
("página baixada porém parser respondeu 0 observações" on all
indices + focus + fluxo) and the round rebuilt the whole parse
floor: shared walks (table_blocks / row_cells / row_cells_raw — td
AND th alike), signature table picks (header-shape selection, the
year now read from the table's own thead cell-by-cell), the
fluxo/focus title readers, the zero-parse EVIDENCE DUMP
(<data_root>/ddm_dumps/, ``python -m data_sources.ddm.dump``), the
poisoned sync_state check-in (synced_at="" so freshness reads
stale immediately), parse_mes_ano's widened labels, the
BROWSER_HEADERS widening to the full Chrome shape, the b3 conftest
_ORIGINALS rebind fix, the CP1252-safe CLI stdio, and the suite's
full-tier split — 1618 default / 60 full at the reviews' runs.

[1.0.0.38] THE MERCADO/WAF ROUND — the user's own machine filed three
reports at once and the round answers all three with the source open:
(1) **THE GARE12 WALK MYSTERY, CLOSED** ("why im trying to fetch that
ticker, since its not on my carteiras, not in my favoritos?"): the book
audit honestly said NÃO because the ask NEVER CAME FROM THE BOOK — the
Painel's live re-pricing walk owns its own pools (📊 ticker_kpis cards ·
⭐ carteiras · 📈 índices Top 10 · altas/baixas · negócios/volumes), and
its failure line never named its requester. Now b3_quotes carries an
``origin_by_ticker`` map and the negative log line answers itself
("… · pedido por: 📊 cards de ticker do Painel (home.ticker_kpis)"),
``explain_book`` answers ``painel_kpis`` (the 📊 setting is a walk
source invisible to every book-shaped question), and
``python -m webui.book_audit GARE12`` prints the ROOT IT READ (a
wrong-root read is the #1 false "nada no book") + the Painel pools +
the cotahist liquidity gate. The Windows red in the shipped CLI test
was the same story one level down: the user's .env WEBUI_DATA_ROOT
stomped the test's env var inside the subprocess
(load_dotenv override=True) — the child now sets BRAFIN_NO_DOTENV.
(2) **THE DDM OUTAGE, HONEST AND FIXED**: the WAF went site-wide —
/indices/* now 403s the bare ddm-fetcher UA while the Chrome-UA
endpoints keep passing, so the five BOT_HEADERS riders (acoes ·
dividends · inflation · juros · poupanca) moved to BROWSER_HEADERS
(the lean Chrome set /fluxo proves passes); the redesigned pages lost
the normal-table class (focus) and the class/id anchors (fluxo) — the
focus year scan now reads ANY preceding element (h1-h6/caption/
strong/b/div/span/p/li/th — the four real tables the user's log
showed were skipped by an <h[23]>-only pattern) and fluxo gained a
signature fallback (every <table> parsed, the one with the most
date-shaped rows wins) plus the single-page family's zero-parse
honesty (a fetched page that parses to 0 rows is an ERROR, never "No
new rows"); a genuinely up-to-date fluxo run RE-STAMPS sync_state
(the user's card read "desatualizado" for days while every sync said
"concluída" — the no-new-rows branch never touched the stamp
freshness reads); sync_multi_page logs each per-slug fetch error and
carries a top-level error summary, and the WebUI box/syslog line
rides the reason (the bare "engine error: ?" / "sincronização FALHOU"
with no why are dead). (3) **THE SUITE SLIMMED AND TIERED** ("still
over 1700 tests and almost 5 minutes, thats outrageous"): the
105-case inventory family and the carteira parametrize families are
ONE loop + ONE fixture each (the same pins, a fraction of the boot
cost), and the new ``full`` marker owns the repo-hygiene/machine-
shape/subprocess tier (boundary sweeps · lint gates · launcher boots
· census legs · the slowest race pins) — the default
``python -m pytest -q`` deselects it (1594 items vs 1764, and the
Windows-heavy subprocess/AST files are out of the dev loop entirely),
CI runs BOTH tiers (the Windows job: default then ``-m full``; the
zone/clock legs: ``-m "not slow"``), and the release run on the
user's machine is documented: ``python -m pytest -q -m full``.

[1.0.0.37] THE FRONTIER-REVIEWS-EXECUTED ROUND — four frontier models
(minimax ×2 · mistral · deepseek · openai, three of them RAN their
repros against the 1.0.0.36 tree) reviewed the 1.0.0.36 commit, the
user's own Windows run caught TWO red tests in the shipped pins, and
the user's GARE12 follow-up ("it was never on my watch list or in my
positions, thats why i said odd") sharpened the book's own answer.
What executed: (1) **THE TWO WINDOWS REDS, FIXED**: the cotahist
ladder pin wrote a PYTHON numeric literal inside its SQL string
("5_000_000" — SQLite answers "unrecognized token"; plain digits
now), and the UNC round-trip leg glued "file:////" + a Windows
str(p) (backslashes + a drive letter — not a URI any SQLite opens;
the leg is per-platform now: the four-slash proof on POSIX, the
ro_uri()-built three-slash drive form on Windows). (2) **THE PRE-WARM
IS THE WORKERS' OWN IMPORT SET NOW** (minimax P1-1 + mistral F1 +
openai P2-1, all three RAN censuses: the 1.0.0.36 warm left EIGHT
worker-path modules cold — financials/dividends summaries, quarterly,
comparison fetchers/helpers, skills._base, the cache façade): the
warm list is 16 modules driven through importlib, per-module try with
the failure NAMED on stderr, and a SUBPROCESS CENSUS PIN walks the
five worker-path files' function-level imports and fails on any cold
one — "the request path only reads sys.modules" is executed, not
prose. The suite's conftest warm calls the product's own function
(one list, one behavior — minimax P2-9), the lifespan entered by a
test for the first time (minimax P2-12 — ISOLATED: a bare lifespan
walks the checkout's own database/ and force-syncs into it, learned
live in this round's sandbox), and the "tracing import wrapper" root
cause is reworded to what was observed (minimax P2-10 — the tree
carries no import-system hook). (3) **THE B3 VERDICTS GATE BOTH
HALVES** (minimax P1-2 + mistral F4, both RAN: an older straggler
FAILURE overwrote a newer request's failure verdict — the GARE12
"log storm" reborn through the back door): _B3_FAIL carries the
failure half of the generation gate, a SUCCESS pops it, the TV-miss
verdict claims ONLY what ran (a TV outage reads "tradingview
indisponível", never "the sources do not carry this code" — mistral
F2/openai P2-2, both executed), the log dedup keys on the RUNG + the
story class instead of the volatile error text (minimax P2-3), the
dedup read/write sits under _lock (mistral F5), and the catalog hint
is ONE 0.25s-timeout batched lookup for the whole log pass that
caches only REAL answers (openai P2-2 + mistral F6 + minimax P3-2/3
— the 1.0.0.36 shape opened the instruments db per ticker on the
catalog's 5s busy timeout AFTER the budget, and cached a transient
"unavailable" forever). (4) **THE PROBE FINISHED** (minimax P1-3 +
P2-1/P2-4/P2-5/P2-6 + deepseek P2-3 + openai P3-7): a 0-byte db is
its own verdict "empty" — a SYNC away, never "schema"→"unavailable"
with the bridge's self-healing permanently off; a VIEW with the right
columns is "schema" (the writers need a real table); columns compare
CASE-FOLDED; the PRAGMA's table name is quoted; permission-denied is
"unreadable", not "locked"; ``legs`` is required (the default ()
answered "usable" for any openable file); the probe runs BEFORE the
legs (deepseek P2-2 — locked layers paid 1.5s, now 0.5s + skipped
legs); Segmento joins the FCA required set (mistral F7 — the
screener's segment filter no longer disappears silently); the FCA
leg closes its connection on the exception path (minimax P3-9); and
ro_uri never raises on ANY input (minimax P2-13 — Path() sat outside
every try). (5) **THE CLOCK HARNESS COVERS COLLECTION** (deepseek
P2-1): the +8/+400 travel starts at the ROOT CONFTEST'S IMPORT —
import-time clock reads ride the shift now — with a timezone-aware
target (deepseek P3-4), the tm by-value-binding question is SETTLED
BY EXECUTION and pinned (minimax's updated P1-5 did NOT reproduce:
time-machine 2.16.0 patches the class in place — the pin is the
tripwire if a future version swaps the mechanism), a FULL TZ=UTC CI
leg joins the matrix (minimax P1-4ii — the zone axis; verified green
here: 1741 passed at TZ=UTC), the two host-vs-BRT mix anchors (the
painel upcoming filter + the governança cluster twins) read the
production clock, and the tz_sensitive set is gated (non-decreasing,
the two mix tests pinned by name). The five SQL ``date('now')`` reads
are PARAMETERS now (mistral F3 — SQLite's own UTC wall clock was
unshiftable and three hours off the BRT calendar), the proventos
overview reads _today() ONCE (openai P3-5), and the two unfrozen
proventos tests ride the frozen seam (openai P3-4). (6) **THE FAÇADE
HAS NO PRIVATE DOOR** (minimax P2-7/P3-1 + deepseek P2-4 + openai
P3-6): the implementation resolves INSIDE __getattr__ (importlib),
__dir__ answers the public surface, a parity pin holds __all__ against
the implementation's own defined names, and the boundary rule is
AST-based over all production trees (webui · skills · core · run.py ·
mcp_server.py — a line-prefix text scan could not see a multi-line
import or the façade's own _impl leak; tests stay exempt BY DESIGN,
stated in the message). (7) **THE BOOK AUDIT** (the user's GARE12
follow-up): ``python -m webui.book_audit GARE12`` prints every store
row that puts a name in the live-walk book — the account+qty of every
"open" position (a 0.0003-share replay residue keeps one alive
forever; the origin label names the qty now), the ⭐ row, the full
alert row (op · price · created_at). (8) **THE DEPENDENCY AUTO-CHECK**
(the user's own ask — "automated with run.py like on sdnext so users
dont have to read all the changelogs"): run.py verifies the venv
against requirements.txt (== pins exactly, the rest by presence) and
reinstalls from the file on drift, fail-open with the manual command,
--no-dep-check / BRAFIN_NO_DEP_CHECK=1 to opt out (core/dep_check.py).
(9) **THE NOISE**: the 2226-warning green run is quiet — the
cotahist rebind scan's typing.io/typing.re deprecation spam (the
sweep getattr()s arbitrary module state) is filtered at the scan
itself; the hygiene test no longer warns for gitignored scratch.
(10) **THE PACKAGE DERIVES THE STAMP** (minimax P2-14): pyproject
declares dynamic = ["version"] and reads core.version.__version__ —
the two-literals drift class is dead. Also: the state-reset fixture
covers every ticker-keyed container the quotes module owns (minimax
P2-17 + deepseek P3-2 — _B3_FAIL, the generic quotes caches, the
Yahoo bootstrap, the intraday cache), pinned by parity.

[1.0.0.36] THE FIVE-REVIEWS-EXECUTED + WEBUI-DEBUG ROUND — five LLMs
reviewed the 1.0.0.35 COMMIT itself (openai · deepseek · claude 1 ·
claude 2 · z.ai, four of them RAN their repros), the user's own
startup log rode along (the GARE12 line), and the round's own
shifted-clock runs enumerated the suite's calendar bombs. What
executed: (1) **THE P1 — THE SUITE IS CALENDAR-TIED NO MORE**: the
fresh-clone 1717-pass claim was true for ONE DAY (the time-bomb test
pinned 2026-12-08 against a real-clock 30-day window and went red at
midnight; the +8/+90/+400 shifted runs exposed THIRTEEN calendar-tied
tests across painel · empresa_proventos · empresa_fundamentos ·
carteira's baseline gates · extra_tab · cotahist). Every one is
frozen at its own clock seam now — proventos and extra read the ONE
``_today()`` seam (the BRT port, the portfolio_perf pattern — the
old host-local date.today() windows rolled three hours early on a
non-BRT host besides), painel and the gates pin brazil_now, and the
prevention legs are permanent: ``BRAFIN_TEST_CLOCK_SHIFT_DAYS``
(tests/conftest.py, time-machine) + the CI matrix at +8/+400 days +
the tz_sensitive marker replacing the drifted substring selector
(the UTC leg's -k never selected the TradingView observation-date
pin — openai's P3-6). (2) **THE B3 VERDICTS TRACK THE SUCCESS HALF**
(claude 2's P2 + openai's Q2 hole + z.ai's P2-1, all three RAN): the
1.0.0.35 single last-published stamp let a newer REQUEST's failure
throw away an older request's measured price, let the SAME request's
Yahoo straggler failure park over its own TradingView success once
the 60s TTL lapsed, and let every in-flight request publish its own
failure — one transient outage at 0.3s polls × 4s timeouts walked
all FIVE ladder rungs in a single storm (a 24h park from one bad
minute). The rules now: a SUCCESS publishes unless a strictly newer
success already has (real data beats a newer failure's "I found
nothing" — the poll-storm pin flipped with it, documented); a
FAILURE publishes only strictly newer than the last published
success; the ladder's escalation is WINDOW-SCOPED (one rung per
park window, never per request). (3) **THE GARE12 ANSWER, IN THE
LOG ITSELF**: GARE12 is FII Guardian's subscription-RIGHTS token
(GARE11's 8ª emissão — B3 lists it; Yahoo/TradingView do not carry
rights), and the failure line now says so — the walk's terminal
verdict is published by the TV leg (a TV miss used to publish
nothing, and the line read the meaningless "nenhuma fonte
respondeu"), the B3 instruments catalog names the code's identity in
the line ("no catálogo B3 como <segmento> — os provedores de cotação
não cobrem este código" / "NÃO consta no catálogo B3"), and the line
is DEDUPED per ladder rung (a dead code tells its whole story in ~5
lines per session, not one per park expiry). (4) **THE PROBE
VALIDATES THE SCHEMA THE LEG'S SQL NAMES** (openai's P2-2, RAN): a
ticker_map with wrong columns or an fca db without fca_geral passed
the 1.0.0.35 table-NAME probe and failed the lookup inside the
swallowing except — not_found, auto-sync over a layer that can
never answer. One probe per leg now (PRAGMA table_info, both fca
tables, the columns the SQL names) with the HONEST reason from that
probe's own exception: locked · corrupt · schema (claude 1's P3 — a
corrupt file no longer answers "locked"; deepseek's P3-1 — one
open, not two). (5) **THE CONFTEST REBIND REBINDS** (deepseek P2-2 +
openai P2-3 + z.ai P2-2, RAN the probe): the 1.0.0.35 derived scan
skipped the exact ``data_sources.b3.cotahist.*`` prefix containing
the four consumers it existed to re-pin, and its behavioral pin
asserted while the patch was still live (both sides of every
assertion the same mock — vacuously green). The scan covers the
consumers now, the four known ones re-pin UNCONDITIONALLY after
every test (a baked mock's __module__ is the fixture's — invisible
to any scan), the rebind runs BEFORE each test too (teardown
ordering is no longer load-bearing), and the rewritten pin asserts
after the window has closed, with its synthetic consumer outside
the tests.* namespace. The B3 quote state (cache · negative ·
generations · log keys) resets per test in the root conftest
(claude 1's P3). (6) **THE CACHE FAÇADE** (openai + claude 1 +
claude 2 converged): ~40 WebUI import sites of the PRIVATE
``data_sources._cache`` now go through ``data_sources.cache`` — a
DELEGATING façade (PEP 562: attributes resolve against the live
implementation at access time, so the suite's monkeypatch seams
survive the door), pinned by the boundary rule that nothing under
webui/ or skills/ imports the private module. (7) **THE SMALL
CONTRACTS**: the exempt-month flag requires actual Ação SWING
volume (deepseek P2-2 + openai P3-4 — a day-trade-only month was
counting as exempt); ``txs_rev`` is keyword-only REQUIRED (openai
P3-7 — the "required" the docstring claimed, finally enforced);
the cotahist dedup ladder is (volume, trade_count, close) on all
three reads (openai P3-8 — close-as-tiebreak was an upward price
bias); ro_uri survives UNC data roots (four-slash form — claude 1's
P2) and the fallback encodes % FIRST (deepseek P3-3); the
``_schema_retry`` recovery covers the unlinked-inode class
(readonly + the path's identity changed — openai's P3-5, never a
blanket readonly-retry) and the maintenance writers ride it too.
(8) **THE FLAKY SCREENER HANG, ROOT-CAUSED**: the ferramentas file
could deadlock at the screener block (reproduced at 1.0.0.34's own
tree — timing, not diff): the thread pool lazily imports the skills
valuation chain, and two workers racing the same half-imported
module under a tracing import wrapper deadlock on the import locks.
The chains pre-warm ONCE at boot (the app lifespan, through
screener.prewarm_request_imports — the executor's owner) and in the
suite's session conftest; the request path only reads sys.modules.
(9) **THE PARALLEL-SYNC LOG LINES NAME THEIR TABLE** (the user's
startup log: four force-syncs interleaved into an unreadable braid —
every walk line carries its table now). CI: ruff · the Windows
suite · the TZ=UTC marker leg · the two shifted-clock legs. The
suite: 1733 passed / 8 skipped at the real clock AND at +8/+90/
+180/+270/+400 days.

[1.0.0.35] THE FIVE-FRONTIER-REVIEWS ROUND — five LLMs reviewed
1.0.0.34 (openai · deepseek · claude 1 · claude 2 · z.ai, three of
them RAN the repros), and their converged P2s are all executed: (1)
**THE `#`-IN-PATH URI SWEEP** (claude 1's top P2, RAN): 42 read-only
connects glued ``?mode=ro`` onto a plain string — a path containing
``#`` (legal in Windows and POSIX folder names) was CUT at the
fragment byte, ``mode=ro`` was dropped, and SQLite CREATED an empty
db at the truncated path while the read answered "no such table"
over a database that was never the target. Every ro connect in the
tree routes through ``ro_uri()`` (``Path.as_uri`` percent-encodes
the fragment/query bytes) — pinned with an a#b bridge test. (2)
**THE B3 STARVATION FIX** (claude 1 + claude 2, both RAN): the
1.0.0.34 newest-REQUEST rule dropped every completion that arrived
after a newer poll started, so a caller polling faster than the
upstream answers NEVER filled the cache (every 60s refresh re-paid
the fetch). The LAST-PUBLISHED generation rule fills it during the
storm while preserving both 1.0.0.33/34 straggler guards — pinned
with the poll-storm behavioral test. (3) **THE SCHEMA-AWARE PROBE**
(openai P2-1 + deepseek P2-2 + claude 2 P3, openai RAN the repro):
a valid SQLite file without ticker_map passed the 1.0.0.34 probe and
read not_found, firing auto-sync over a layer that can never answer.
The probe now asks for THE TABLE THE LEG NEEDS, the verdict carries
a reason ("locked" | "schema"), and the resolver's LOOKUP legs carry
the 0.5s budget too (the 5s-default legs openai/deepseek both timed
— the "unavailable in half a second" contract was only ever true of
the probe). (4) **THE _SCHEMA_ONCE RECOVERY ON EVERY WRITE PATH**
(openai P2-3): the batch writers (the engine_cache_scope flush, the
main batch engine leg) and set_cached_periods opened their own
connections and swallowed the post-deletion no-such-table — the
recovery now rides every write entry point, with a parameterized
recovery test, and the latch clear is SCOPED to the failing path.
(5) **THE TWO-PREDICATE BDR SPLIT** (the deferred list's #4, both
reviews' design): is_bdr is the CLASSIFICATION predicate and widens
to the vocab's own 31-39 range (XPBR31 · AURA33 stop classifying as
natives); is_acao_for_tax is the Lei 11.033 R$ 20k gate and stays
AÇÃO-ONLY, pinned so the widening can never leak into the exempt
bucket (BDRs leave the "Ação" fallback — the under-claim direction,
the honest error). Plus: the conftest bake-guard moved up one level
with a DERIVED rebind list (deepseek P2-3), the TZ=UTC ubuntu smoke
leg joined CI (deepseek P2-4), the bdi-2 ladder became ONE constant
with deterministic tiebreaks (openai Q5 P3 + deepseek's
honest-notes), the baselines shelf requires BOTH legs (claude 2
P3), txs_rev is required (claude 2), the price.py degrades go to
stderr (deepseek P3), and the TV session-date provenance limit is
documented where it lives (openai P2-4, adjudicated as a deferred
design item — the scanner carries no per-symbol timestamp).

[1.0.0.34] THE PROBE-AND-BUDGET ROUND — the user's two reports (the
CI reds the 1.0.0.33 probe shipped with · the duplicated CI suite),
both 1.0.0.33 reviews (openai · deepseek) executed, the deferred list
asked about and dug, and the seam audit's second sweep: (1) **THE
READABILITY PROBE READ THE SCHEMA** (both CI jobs, both the user's
Windows run — the 1.0.0.33 ``SELECT 1`` probe is a constant expression
SQLite answers without reading the file: on the user's and the CI
runners' SQLite builds a garbage file PASSED, the verdict said
not_found, and resolve_company auto-synced over the unreadable layer
— the exact case the three-way verdict exists to stop; the sandbox's
own SQLite happened to validate at prepare, which is why the round
looked green here — the same environment-sensitivity class as the
clock-0 reds). ``sqlite_master`` + a 0.5s busy timeout + the
stat-based existence half now; the probe's own contract is pinned so
no SQLite build can pass a garbage file again. (2) **THE ONE-SUITE
CI** (the user's ask: "2 of 3 lint tests run the same command"): the
ubuntu pytest job is retired — the Windows job owns
``python -m pytest -q`` plus the launcher pins, and the lint-gates
pin asserts the one-suite contract. (3) **openai's P2s, executed**:
the B3 publication is generation-owned BOTH directions (a late
SUCCESS can no longer erase a newer request's failure ladder nor
re-stamp a fresh TTL on older data — the row now expires from the
OBSERVATION, not the landing); the medians' SQLite write rides a
PER-SECTOR publication lock (a busy payload cache can no longer hold
the GLOBAL fence guard for its 10s timeout — cross-sector pollers
never wait on I/O they never asked for); the TradingView rows stamp
the SESSION OF RECORD (cotahist's last session ≤ today — a Saturday
fetch's Friday close no longer reads as a Saturday quote, and no
base row can post-date the stamp, so the guard's stale-safety holds
on both ends); price_at is an INDEXED point lookup (the 1.0.0.33
delegation paid a full-history read per distinct date). (4)
**deepseek's set**: the adapter degrades print one honest line; the
name-query res-scope is pinned (not a bug — the block is inside the
ticker branch); the series_range rung claim is a misread (the series
family's own ladder IS ("AND bdi_code = 2", "") — verified at the
source). (5) **THE BATCH-ORDER WART, ROOT-CAUSED AND KILLED**: the
b3 cotahist fixtures patch catalog + query_engine with the same
monkeypatch, but query_engine imports catalog's names BY VALUE — a
module FIRST-imported inside a test whose fixture already patched
catalog BAKES the mock in forever (the undo restores catalog's
attribute, never the baked copy; the full suite passed only because
tests/webui imports query_engine first — collection order as an
accident). The b3 tree pre-imports every by-value consumer and
rebinds them after each test. (6) **THE SEAM AUDIT, SECOND SWEEP**:
the TV session stamp now rides the CHUNK (was one SQLite open per
ticker); the engine-cache's documented delete-the-file recovery
actually recovers (the _SCHEMA_ONCE latch no longer eats the
rebuild — a "no such table" write clears it and retries, pinned
end-to-end); routes/sync's B3 import rides the guard (no more raw
500s over a broken catalog); the three freshness handlers are sync
(the ~30-DB walk leaves the event loop); the CORS regex accepts
[::1]; ARCHITECTURE/SPINOFF drift fixed (the /api/v1 prefix, the
ghost backtest entry, the content-type gate's real home, the mcp
path, the 4-vs-6 consumer row). (7) **THE DEFERRED, DUG AND PARTLY
EXECUTED** (the user asked the LLMs — both answered): ir_helper's
BDR fork is DEAD (imports is_bdr — identical semantics; the 31-39
unification is a tax-relevant DECISION with the XPBR31/AURA33
evidence in the release notes); selic's cwd fallback is gone; the
BDR generation-counter migration sketch, the 7-function façade
surface with the exact INVENTORY/doc rows to move, and the four
dead skills' per-subtree decision material are all written down.

[1.0.0.33] THE CLOCK-0 + SEAM-AUDIT ROUND — the user's three reports
(CI reds · the proventos cards' UI), both 1.0.0.32 reviews (openai ·
z.ai) executed, and the webui↔skills↔data_sources seam audit: (1)
**THE CLOCK-0 SENTINEL CLASS (both CI reds, RAN twice)**: the origin
echo's ``get(tk, 0.0)`` made "never echoed" the clock VALUE 0.0 — on
any machine up for less than the 30-min window (a CI runner booted
minutes before the job; the user's own fresh boot) the FIRST echo
was silently suppressed, and the medians fence-lease test's lone
negative stamp lost to the falsy 0.0 default. None is the real
sentinel; the test seeds BOTH keys; the 0.0 convention is written
down where the next reviewer will read it. (2) **THE PROVENTOS
CARDS' THREE UI REPORTS** (💰 Últimos / 📅 Próximos): the 1.0.0.30
track widening bottomed the row out at 316px — past a 2-unit painel
card (~305px) — and .home-card-scroll's overflow-y:auto computed
overflow-x to auto: the SIDE SCROLLBAR; the DPA chip clamped to its
track and ellipsized to exactly the "R$ 0,0…" the user quoted; and
the chip rode the 12px line's baseline a couple of pixels HIGH. The
family rides 40px badge · 4px gaps · 10px sides (~300px floor), the
DPA reads ONE decimal (the user's ask, the full rate in the
tooltip), and the chip cells are flex-centered. (3) **openai's P2
SET, EXECUTED**: the B3 straggler's late failure can no longer
poison a newer success (the two-sided publication guard, module-
level and behaviorally pinned — a first attempt deadlocked on the
non-reentrant _lock and the direct repro caught it); the medians
publication is generation-ATOMIC (probe + publish + failure entry
in ONE guard section — the TOCTOU the 1.0.0.32 gate left); the
TradingView B3 fallback carries its OWN observation date (the fetch
day — the scanner answered seconds ago) so the fail-closed session
guard stops structurally rejecting one of the two live providers;
the sync chain's thread-start failure no longer strands a whole
file group queued forever (the honest unwind: every owned job
fails, the registry frees, never a 500). (4) **z.ai's SET**: the
thread-start sweep reached trigger_sync + the portfolio backfill/
meta-refresh spawns (the 500s and the stranded inflight keys); the
chain runs ONLY its owned members (the double-sync window closed);
the "chain" pseudo-job is gone from the started list. (5) **THE SEAM
AUDIT (the user's ask — the webui in general)**: the skills price
engine now DELEGATES to the promoted clean-series reader (the
DIR/REC stubs and ISIN-variant duplicates reached the Trajetória
Anual and yield-at-ex reads); the public ``resolve_ticker()`` ships
the three-way verdict (found · not_found · unavailable — a locked db
is never a miss; resolve_company never auto-syncs over an
unavailable local layer); the evolucao-taxas deep link lands on the
Evolução view (the slug-map drift); extra_catalog.db joins the
Diagnóstico inventory; the caps probe's connection finally closes
on the exception path; the colors-registry anti-drift guard SHIPPED
(the three citations named a test that never existed); the conftest
map is the tree again.

[1.0.0.32] THE USER-REPORTS + REVIEWS-EXECUTED ROUND — the user's
three 1.0.0.31 reports, both 1.0.0.31 reviews (openai · z.ai)
executed, and the two Q7 seam promotions: (1) **THE 💼 CARD'S OWN
CRASH** (the user's report: "card error: alert:port: AttributeError:
'dict' object has no attribute 'monotonic'"): the 1.0.0.31
catalog-index loop walked the book as ``for _t in snap["txs"]`` —
shadowing the card's own ``import time as _t`` leg clock — so every
build over a non-empty book rebound the alias to a tx dict and the
closing ``_t.monotonic()`` raised; the error card painted over the
Carteira resumo on EVERY render (recovered only by the client's own
/resumo fetch). The walker is ``_ctx_tx`` now, and an end-to-end pin
builds the card over a real book. (2) **THE GARE12 REPORT, BOTH
HALVES** ("keeps trying to get info for this ticker, dont know from
where its trying"): the live walk now ECHOES a dead name's ORIGIN
once per half hour (posição aberta · ⭐ observados · alerta ativo —
the log answers "where is this coming from?" by itself), and the B3
negative cache ESCALATES its backoff (2 min → 10 min → 30 min → 2 h
→ 24 h per consecutive strike — a delisted code was re-asked ~720×/
day; one success resets the ladder; the failure line says when the
next attempt lands). The straggler double-publish (as_completed +
the immediate callback) is gone too. (3) **z.ai's P1-1 — THE CAD
MISS-vs-ERROR SPLIT**: a locked cad.db read as a MISS, and the
no_cad tail then WIPED the linked row's cnpj/names/sector + stamped
it fresh for the TTL (z.ai RAN'd it end-to-end). The lookups RAISE
now; all three no_cad tails never stamp and never wipe; the base
catalog + bridge connect carry busy_timeout=5000 (readers WAIT
instead of raising). (4) **THE CONCURRENCY SET, ALL THREE**:
medians fence generations (a reclaimed fence's late worker neither
publishes over nor clears the replacement — the 1.0.0.31 "harmless"
comment was wrong, openai's P2/z.ai's P3-1, RAN-pinned two
generations); the financials force shadow rides the consume's own
lock section (the print-gap shelf serve is closed, z.ai's P2-2) and
a failed follow-up pops the superseded row (P2-3); the sync chain
registers its whole file group UP FRONT behind per-FILE locks every
entry point shares (a second "Sincronizar tudo" starts nothing —
z.ai's RAN'd double-run; a manual click WAITS, never races). (5)
**THE STAMPS**: every dividend DATE column fingerprints
independently (the COALESCE chain hid record_date revisions and
payment moves under an earlier chain head — openai's P2/z.ai's
P3-3), the live overlay fails CLOSED on an unverifiable session
(openai's P2), overview()'s account filter is one-pass, and the
data-root pin is portable (the Windows CI failure, tmp_path). (6)
**THE Q7 PROMOTIONS**: the cotahist money-path series
(price_series · series_range · total_volume) and the index engine's
bdrx_tickers() are public query-engine reads — the three tools'
private ``_cotahist_db`` copies and the BDRs agenda's sync-engine
import retired, with the boundary pin keeping them retired.

[1.0.0.31] THE REVIEWS-ADJUDICATED + SEAM-AUDIT ROUND — the two
1.0.0.30 reviews (openai · z.ai), both read end-to-end and
adjudicated against the code, plus the webui↔skills↔data_sources
seam audit, all answered: (1) **THE BRIDGE'S REAL MAJORITY GATE**
(openai's P2-1 — CONFIRMED, z.ai's P3-1 doc note taken): the
1.0.0.30 rule ``errors < len(walked)`` stamped the pass fresh with
1 linked / 818 errors — "not everything failed" dressed as a healthy
pass. ``errors * 2 < walked`` decides now, the marker's detail row
carries the counts (walked/linked/errors/skipped_fresh/total), and
z.ai's RAN probe of the error tail closed the worst shape it found:
the no_cvm path stamped synced_at=now on a FAILED ticker (fresh for
24h, exactly when a retry was honest) AND a forced relink that hit
the tail WIPED an existing linked row — the tail never stamps and
never wipes now. The per-ticker door is AGE-aware (openai's P2-2 —
the skills ensure-freshness path skipped years-old links), the bulk
universe is the UNION with acoes.db (P2-3 — a new ticker walks THIS
pass, not someday), the TTL follows the sync.stale_hours setting
(P2-4 — a 6h Limite means 6h links, never 6h no-op passes; future
stamps read stale), and _bulk_targets' freshness filter rejects
clock-skewed future stamps. (2) **P2-10 ADJUDICATED — openai RIGHT,
z.ai WRONG**: the generic /sections/ route's view=full default DID
reach the synchronous fp-less full build (the registry's
generic=False only picks the renderer — has() serves every key);
the default is main now, full stays explicit opt-in. (3) **THE
FORCED-FOLLOW-UP POLL RACE CLOSED** (openai's P2-12): the retry
client's un-forced polls could serve the just-parked UNFORCED
payload and stop polling before the forced generation landed — the
FORCE SHADOW answers building to ordinary polls while a forced
build is pending/inflight, the shelf row dies with a FAILED forced
build, and the pending-force/inflight transitions are ATOMIC under
one lock (the orphaned-pending window is gone). (4) **THE MEDIANS'
ROOT-SCOPED SHELF + FENCE LEASE** (P2-11 + P2-9): the fp-less shelf,
fence and failure keys carry the resolved data root (a root switch
is a different shelf, never a cross-root serve or a stale fence),
the fence owns a 15-minute lease (a hung worker's fence is
reclaimed and re-kicked — the 12-minute client budget finally meets
a self-recovering server), the sector fence NORMALIZES (z.ai's
P3-4 — a CAD-vs-bridge casing divergence defeated it), the
thread-start failure parks the READABLE fp-less key (z.ai's P3-3 —
the 1.0.0.30 write parked under a dead None), the medians poller
and fetchWithBudget own REAL AbortController budgets (a wedged
request aborts at 30s, the poller ends honestly, the transfer
cancels), and the JS family bumps v=216. (5) **THE 💼 CARD'S LAST
QUADRATIC + THE QUOTE GENERATION** (openai's P2-5/P2-6/P2-7): the
per-account tx filtering (replay + catalog + ledger) is ONE
one-pass index per rebuild now, the cash-only branch rides the
card's own snapshot (a concurrent deposit can no longer split the
card into two generations), and the quote map's 30s TTL is
GENERATION-gated (path + wal-aware mtime — a cotahist sync inside
the window can no longer pair NEW baselines with OLD closes).
(6) **THE CONTENT STAMPS' MISSING HALVES** (z.ai's P2-1, openai's
P2-13/P2-14): cotahist's stamp carries TOTAL(close) (a same-date
close correction with unchanged volume was invisible — the 1.0.0.30
comment overclaimed), and both dividends legs carry the DATE
aggregate (a payment/ex-date revision below the MAX was invisible —
ex-dates drive entitlements). (7) **THE SEAM AUDIT'S OWN P2s**:
Sincronizar tudo SERIALIZES per db file (lending.db × 4 sources
raced the 5s busy timeout — a healthy source answered FALHOU via
"database is locked"; the queue shows on the Sincronização page),
WEBUI_DATA_ROOT is normalized before use (a relative value forked
the whole tree against the cwd — run.py's rule now shared by every
entry point, ``~`` expands), the payload-cache retry is NARROWED to
transient opens (openai's Q4 — schema/corruption errors never paid
the 0.25s nap twice), ITR never submits to the HEAD pool it ignores,
and the CI stub guard catches the EMPTY $real (z.ai's P3-7 — the
store stub prints nothing to stdout). (8) **THE PINS**: the
bridge's 1/818 poison, the age-aware door, the union, the TTL, the
force-shadow (real-threaded), the payload-attempt unit trio (z.ai's
P3-6), the EXPLAIN pins run the PRODUCTION SQL (z.ai's P3-5 — the
stand-ins omitted _NOT_DIRREC/bdi IN/close>0), the R$ pin FAILS on
a both-DBs zero overlap (openai's Q8), and the baseline ledger
reads 1657/8 (the off-by-one the z.ai review caught, closed).

[1.0.0.30] THE ROOT-CAUSE + INCREMENTAL ROUND — the user's four
reports + the four 1.0.0.29 reviews (claude 1 · deepseek · openai ·
claude 2), all answered: (1) **THE SLOW 💼 CARD'S ROOT CAUSE, FOUND**
(the user's FOURTH straight report — 12.8s → 12.3s → 14.1s → the
baselines leg pinned at 10.5s): recent_sessions' DISTINCT over the
IN-list built a TEMP B-TREE over the WHOLE table before the LIMIT
could stop it (EXPLAIN's own words), and closes_on_or_before's
outer join walked the full market_type×bdi index probing the
co-routine — both O(table) per call, ~10.5s per card rebuild on a
real cotahist, the shelf never had a chance. The per-bdi GROUP BY
streams the index and stops at n sessions (0.92s → 0.02s on a
3.2M-row bench); the per-symbol two-seek read answers the question,
never the table (1.5s → 0.000s). (2) **THE INCREMENTAL BRIDGE** (the
user's ask: "fetch just what changed, instead of syncing all one by
one every time"): the bulk walk re-linked ALL ~819 tickers with
force=True on every stale pass — each ticker's dividends ensure
re-fetching ([b3_div] Fetching ×819, a ~14-minute WAL-churning pass).
A ticker whose link is <24h now SKIPS; b3.dividends' own per-root
cache decides the fetch; the __bulk_run__ marker (the b3_dividends
1.0.0.11 contract, ported) stamps the PASS — a no-op run is honestly
fresh, a failed majority stays stale. (3) **CI GREEN AGAIN, ALL
THREE**: the baselines-shelf and after-hours tests now run
HERMETICALLY (they depended on the machine's own DBs — the user's
synced Windows run failed exactly there), the Windows medians
cold-miss failure gets the payload-cache's transient-open RETRY
(a just-created engine_cache.db reopened can hit an AV/lock hold —
swallowed into a silent miss before) and the bg build's park is
HONEST now (set_webui_payload's None is checked — "landed" never
logs over a row that was never stored). (4) **THE REVIEWS' P2s**:
the fp-less force that arrived during an inflight build registers a
PENDING follow-up (never swallowed — the real-threaded pin the
reviews asked for), the medians park at the SECTOR level + the
sector-level inflight fence (a moving fingerprint can no longer
spawn one walk per poll; PETR3 rides PETR4's row re-labelled, and
the subject's double-counted sibling class left the medians' own
membership), the dividends fingerprint carries COUNT+SUM (an
older-dated announcement, a corrected rate, a retracted row — all
detected, never stale DY/DPA), the ladder memo rides the snapshot's
own rev, fp=None answers building on the route (the in-memory
shelf), run.ps1's never-started boot answers 1 (never a stale 0) +
the equals-form on boolean flags drops the tail (never "--port 1")
+ -host joins the hostname lane, the §16 pins refuse the vacuous
pass (compared-count guards), the leg stamp is request-local with
an "other" leg, and the Windows CI parse step rides the real
Parser::ParseFile (the tokenizer found token errors, not parser
errors) with a stub-proof shim capture. (5) **THE PROVENTOS DATES**:
the highlighted "Data pag." read "30/12/2…" — both date tracks are
FIXED 64px now (the DPA chip, which ellipsizes by design, owns the
elastic track; no font grows), and a credit landing TODAY rides the
💰 Últimos card (the strict < excluded exactly the payday — the
HOJE highlight could never fire on the one day it means something).
(6) **ONE SNAPSHOT PER CARD BUILD** (openai's Q1): resumo_report ·
cash_ledger · the account catalog shared three copies of the whole
tx list per rebuild — the card takes ONE and hands it down.

[1.0.0.29] THE TABS-WRAP + MEDIANAS-BUILDING + 💼-CARD-TELEMETRY
ROUND — the user's five reports + the two 1.0.0.28 reviews (openai's
P2-1/P2-2 + z.ai's P2-1/P2-2, both answered) + the skills/ audit's
own four finds: (1) **THE 📅 CARD'S TABS WRAPPED** (the user's
"scroll to reach the last" — .home-alert-tabs was the ONE tab row in
the app without flex-wrap; every range bar joined it) and the HOJE
date's 64px ex track ("22/12/2…" — bold + padding ate the year on the
highlighted cell). (2) **THE FINANCEIRO FIRST-VISIT'S LAST SYNCHRONOUS
LEG** (openai's P2-1): the sector medians' cold build answers
building:true IMMEDIATELY + ONE background kick deduped on the
sector's fingerprint — the client polls (the medians column FILLS IN;
"Visão Geral" renders the moment the overview lands) and the pane's
other fetches ride the shared fetchWithBudget (z.ai's P3-2, the
red_flags fetch included). (3) **THE SLOW 💼 CARD'S OWN TELEMETRY**
(the user's third straight report): the baselines shelf (60s TTL —
the calendar + closes reads only move on a sync) + the ladder
rev-memo (the _replay_for guard shape) + the >1s line naming the
INNER leg (replay · baselines · quotes · ledger · catalog) — the next
report points at the offender directly. (4) **THE SKILLS/ AUDIT'S
FINDS**: the shadowed _get_dividends_fingerprint twin (the [v2.1.6]
intent never ran — merged, one definition), the raw spot read's
DIR/REC + close>0 universe guards (a stub-priced right row could own
every derived "spot" read), the no-look-ahead rule (a pregão older
than the earliest synced close answered the LATEST — a future EOD as
that session's "fechamento"), and the empty after-hours table wearing
the DB's own shape. (5) **THE RUN.PS1 LADDER'S EAP WINDOW** (z.ai's
P2-2, machine-verified by the new noisy-interpreter CI leg): the
probes' `2>$null` under EAP=Stop skipped a noisy-but-healthy ≥3.11
interpreter without reading $LASTEXITCODE — "No Python found" on a
broken-but-working install. Plus the fp-less force contract (openai's
P2-2: the RETRY re-builds, never a shelf serve), the literal
self-heal + the root-isolated shelf key (P3-1), the thread-safe
shared_service() (P3-2), the DDM pin's missing-rate predicate (P3-4 —
a missing rate is not evidence of equal rates), and the R$ mil pin
asserting EVERY measured pregão (z.ai's P2-1) with the band's
rationale, never a frozen measurement.

[1.0.0.28] THE SKILLS-INTERACTIONS + HANGS ROUND — the user's own
focus ("lets continue on focusing on debuging, and improving
skills/ … the interations with the data_sources and webui … find
bugs, edge cases, things we missed") + the five 1.0.0.27 reviews +
the user's four reports: (1) **THE R$ MIL SETTLED WITH THE PORTAL'S
OWN DATA** (the user's red §16 pin, ratio 18.920 — the ground-truth
probe of 2026-12-23 fetched SharesInvesVolum from the BDI export
route AND B3's own COTAHIST for the same six pregões: the ×1000
re-denomination is RIGHT (B3's own column metadata: "Compras (R$)
mil") but the table's UNIVERSE is the WHOLE EXCHANGE — the measured
bilateral ran 6.0-18.9× the cash-only volume, moving with the day's
cash/derivatives mix; the pin now holds the 5-rows-per-date landing
contract + a universe-aware [0.5, 100] order-of-magnitude band with
the ratio printed, and the page's copy names the basis everywhere an
R$ figure appears). (2) **THE POMO4 FINANCEIRO HANG** (the 3-minute
watchdog), three legs: the fp=None path builds SYNCHRONOUSLY under
the lock — the scoped views now answer building:true + park the
finished payload on an in-memory shelf (self-healing the moment the
bridge resolves); the read-path bridge auto-sync fired a 120s ISIN
ZIP download inside the page read — light=True serves any cached
index and never downloads (the full ZIP stays with Sincronização);
the sector-median fingerprint returned None on ONE unresolvable
peer, so every visit rebuilt the 40-peer walk — the unresolved peer
rides the composite as a deterministic "tk:none" marker now, and the
client's medians fetch owns a 180s timeout. (3) **THE SLOW 💼
CARTERIA (resumo) CARD** (12.8s): the Painel's prov cards and the
carteira's cash-leg walked TWO private ProventosService instances
(one module-level shared_service() now), the offline-empty events
verdict was cached NOWHERE (every rebuild re-paid the full canonical
walk per no-event ticker — a 60s negative window now), and the cash
leg pays the yield-at-ex full-history price scan it never consumed
(with_prices=False rides the engine's price_map=None path). (4)
**THE PROVENTOS/AFTER-HOURS TABLES** (the user's POMO4 report): the
.prov-table badge-column CSS rule leaked into the secondary tables'
numeric 4th cells (Fator · Preço/Unit centered under right-aligned
th-num headers — :not(.val-val) now), the Bonificações Tipo header
aligns with its badge cell, and the after-hours Negócios table gains
the "Preço (fechamento)" column before the Preço médio (the cotahist
EOD reference read, the same join the termo/rights pages own). (5)
**THE LAUNCHER/CI LESSONS FROM RUN #23** (z.ai's P1, machine-read:
the Windows job went red for real): the boot line died on run.py's
own [startup] stderr banner under $ErrorActionPreference="Stop" in
any redirected launch — the boot alone relaxes EAP and restores it;
the launcher steps now ride shell:cmd (no pwsh wrapper — the old
assertion was structurally red-on-success), the --help boot pins the
.venv rung with the deps pip already installed (no second pip for
the py -3 rung the ladder used to pick), the propagation pins assert
run.py's EXACT argparse exit 2 through both doors, and the BRT clock
is set with tzutil (the TZ env is a no-op on Windows Python). (6)
**THE FENCES' PROMISED ESCAPE** (z.ai's P2): the exact-date forced
sync now PIERCES the rows-is-None verdicts (the drift-guard's own
log line and API.md always promised it; the pinned operator command
answered skipped_partial again, forever). (7) **THE BELT + THE
REGISTRY** (openai's P3s): a block comment now leaves whitespace
behind in the SQL splitter (CREATE/*c*/INDEX used to become
CREATEINDEX and the index was silently skipped), the boot pre-print
compares only the belts whose TABLES exist (a cotahist without
cotahist_derivatives printed the one-time building line on every
boot), and the BDI filter implementation registry fails closed (a
spec with vocabulary but no classifier branch used to fail OPEN).
(8) **THE HONEST-MAP SWEEP, skills/**: the two copy-pasted B3 test
citations (bcb · cvm routers), the _freshness 6-db/old-module
stale map, and the live-DDM republication evidence pin
(deepseek's P2-2 + z.ai's P2-2, both "verify with the data" — the
§16 pin counts near-com equal-rate pairs and asserts zero). Also
run.ps1: the ≥3.11 version probe on every rung (openai's P3-4), the
-port=7860 equals form (deepseek's P3-1) and the --hostname lane
(z.ai's P3-3). deepseek's P2-1 (the SUSPEITO SQL) verified a FALSE
POSITIVE — the landed code is correct and already pinned.

[1.0.0.26] THE DEBUGGING + data_sources ROUND — the user's own focus
("lets do another round of focusing on debuging, and improving
data_sources/ … find bugs, edge cases, things we missed") + the
five 1.0.0.25 reviews + the user's three reports: (1) **THE LAUNCHER
PAIR** (the user's reproduced error — run.bat's "Missing closing '}'"
at run.ps1:86 was never a brace problem: Windows PowerShell 5.1 reads
a BOM-less script as cp1252, and the file's UTF-8 em dashes carried
the 0x94 byte, a typographic quote that TERMINATED the Write-Host
string early; the pair is now PURE ASCII — pinned by the hygiene
suite — the `py -3` rung keeps exe and args SEPARATE (claude 1's P2:
"& py -3" looked for a command literally named "py -3"), and
.gitattributes pins both to text eol=crlf). (2) **THE SLOW 💼
CARTERIA CARD, THE SECOND HALF** (the user's 17.3s — the 1.0.0.24/25
index round fixed the SQLite leg; what remained was the LIVE quote
chain riding the card build synchronously with its 15s whole-call
budget against a blocked network: the walk now runs on a daemon
thread, the card answers on the base closes at once and the overlay
merges on the next render). (3) **THE LETTERED CLASSES OFF BY ONE**
(claude 1's + claude 2's shared P2 — the map read PNA→4 · PNB→5 ·
PNC→6 · PND→7, one digit low on every series: a PNB receipt resolved
the PNA share, a REAL paper, so the premium read silently wrong; B3's
own convention — 4 PN · 5 PNA · 6 PNB · 7 PNC · 8 PND — now pinned on
the live tickers ELET5/6 · BRKM5/6/7, and PNA is no longer a synonym
of PN). (4) **THE PARTICIPAÇÃO B3 R$ MIL** (z.ai's P1 — the portal's
own column metadata says "Compras (R$) mil": every R$ figure on the
page read 1000x low, the KPI's "R$ 737,5 mi" standing for a true
R$ 737,5 bi; one ×1000 normalization at the read, the db keeps the
portal's raw values). (5) **THE ZERO-SESSION FENCES** (claude 1's
P3-4 · claude 2's P2 · deepseek's P2 — the 1.0.0.25 residual: a
valid-empty on a date that already carried rows ran the DELETE and
recorded a zero the have-gate owned forever, indistinguishable from
a truncated page or a renamed category): the zero-on-a-populated-day
GUARD keeps the day (skipped_partial, the next sync retries; the
operator's escape is the exact-date forced sync) and the DRIFT GUARD
refuses a [] whose payload carries no known BDI category at all —
the frozen 22-value vocabulary moved to the data layer (ONE home:
the ingest filter, the drift guard and the webui family registry
read the same set). (6) **THE DDM RECORD-DATE-ONLY DECLARATION**
(openai's P2 — a same-source candidate with neither ex nor pay was
eaten by the near-com bridge; it survives as its own event now, both
physical orders pinned, while the both-com-only pair keeps the pinned
merge). (7) **THE HONEST INDEX BELT** (z.ai's P2 — the AVISO
promised a repair no code path performs; it names the manual one
now) + expression/partial tolerance and the quote-aware statement
split (deepseek's P3s) + the boot's pre-print when a build is due
(claude 1's P3). (8) **THE P3s** — the mercado alias redirects carry
the full query string (claude 2: ?classe= died at the 302);
default_tab_ids IS DRAWER_TAB_IDS (z.ai: one list, not two copies);
the walk's landing log reports the LANDED count, never the raw
payload; the insider memo's lookup is an atomic .get (claude 1's
re-check residue). (9) **THE data_sources REORG** — DATA_SOURCES.md
moves to docs/ (the user's ask; the back-links always pointed there)
with ~40 broken links of the 1.0.0.24 port repaired (the domain
tables pointed at sub-docs without their directory prefixes).

[1.0.0.25] THE DATA_SOURCES/BDI ROUND — the user's own focus ("lets
now focus on the data_sources/ as we introduced BDI … find bugs, edge
cases, things we missed") + the backlog the 1.0.0.24 reviews left:
(1) **THE TWO NEW SOURCES FINALLY READ** — b3-api-extra-catalog and
b3-api-futures-catalog never joined skills/_freshness's B3 API probe
loop: a successful sync stamped a sync_state the walk never read, so
the Sync page's rows answered "—" and "desatualizado" FOREVER (the
user's report: "are not synced at all") and the Diagnóstico's
"Fontes jamais sincronizadas" — the same dict — could never name them
either. The walk now covers every registry key (pinned: no registry
key invisible to the freshness dict). (2) **THE HONEST ZERO-LISTING
SESSION** (the 1.0.0.24 reviews' shared P2 — "preserving old data and
recording a valid empty session are two different requirements"):
the family filter's verdicts split — ``None`` (fail-closed: the
filter's columns are missing, or the catalog answered no rows at all —
a portal anomaly, the catalogs are never empty) keeps the day
preserved and skipped_partial; ``[]`` (the columns were there, the
family genuinely had nothing listed that session) LANDS as a
recorded row_count=0 session — the per-date delete takes the day's
stale rows, sync_state carries the zero-row record, the history can
answer "what was listed that pregão" with the honest empty, the final
Retirados event survives, and the backfill's have-gate (which now
reads the row_count=0 sync_state rows too) never re-walks a recorded
empty. (3) **THE INDEX BELT GOES COLUMN-AWARE** (openai's P2 — the
reproduced ``no such column: symbol``): each CREATE INDEX statement
runs only when every column it indexes exists on the live table shape
(PRAGMA table_info, per statement) — a partial/legacy cotahist table
skips only the indexes it cannot build (a loud stderr line each) and
never aborts the cotahist_derivatives belt it used to take down with
it; the composite's "covering index" wording retired with the truth
(the read still filters spec_code in the table — the composite bounds
the scan). (4) **THE PROVENTOS EMPTY-CLASS EDGE** (openai's P2 —
`groups.get(classe) or groups["b3"]`): a valid-but-empty BDR class
now answers the honest empty page, never the NATIVE B3 rows
masquerading as BDRs (the unknown-value fallback keeps its dict
default). (5) **THE DISTINCT-TICKER VOLUME** (openai's P2): Σ Vol.
per pregão sums the DISTINCT tickers of the date's composite listing
set — a double-listed ticker's ONE trades.db print counted once, the
listing COUNT staying the composite's. (6) **THE UNCONDITIONAL
AMBIGUITY** (openai's P3): a conflicting class-token description
answers '' whatever else the row carries (the old fall-through let a
digit-ending Asst overrule the conflict — the review's exact case,
pinned with it). (7) **THE PARENT-REPOSITORY GUARD** (deepseek's P3 —
`git rev-parse --show-toplevel` must BE this repo before ``git
ls-files`` is trusted; a different root is the no-git fallback,
fail-closed). (8) **THE USER'S UI BACKLOG**: the 🤝 Empréstimos and 🧮
Termo pages' KPI rows deleted (the single-tab verdict — the tables,
charts and market-size régua own every number; the MtM headline left
with the termo row), the Termo "Histórico por pregão" sorted on the
RAW ISO date (the old PT-BR string key sorted by day-of-month — the
true newest-first the user asked for), the Sync page's COVERAGE
column after Fonte (every row names what it actually reads — the
b3-api family its own BDI portal table derived from the catalog, the
b3_dividends row the live BDRX seed note the old under-row line
carried) + the CVM · B3 · BCB · DDM group bands (the two new sources
land inside B3, right after the daily-average row — the user's own
placement ask), the 📊 KPIs tickers cards carrying the icones-b3
company icon left of the ticker line (the identity card's own base,
onerror-degraded), and the Windows launchers (run.ps1 + run.bat — the
sdnext vocabulary: venv discovery, the uvicorn dependency gate with
auto-install, arg passthrough; README's Quick start documents them).
(9) **THE HERMETIC PROVENTOS TEST** (the user's own local failure —
the only red in their 1591-test run, green on CI's clean clone): the
events-cache key carries the source files' WAL-aware mtimes, and the
failing test uniquely seeded the cache then called mensal() AND
overview() — on a machine with a real database/ the signature drifts
between the two calls, the seeded key misses, the real fetch answers
empty and overview() returns the error shape (the KeyError 'sections').
The signature is frozen for the test's body (monkeypatched constant).
(10) **THE ROUND'S OWN CLOSURE** (the seven loose ends the unverified
mid-round stamp left, answered before the commit): the health pin
re-agreed with the one stamp (1.0.0.25), the coverage column's two
seam edges inventoried (the catalog import into INVENTORY + the
registry's module_path string into DYNAMIC_INVENTORY — SPINOFF.md
§4.6's own twin row), the two stale Termo tests followed the KPI
row's deletion (the chart's own OI/qty guards stay pinned; the
price-guard pair left with the row), the MtM builder's name left
the comment the one-home pin forbids, and the empty-class pin read
the canonical error shape ({ticker, _error} — never the status/error
pair the service never owned). Tests: 1593 passed / 6 skipped —
verified on BOTH the clean clone and the synced tree (the
machine-independent green the hermetic round owns) · ruff clean ·
JS ?v=212 / app.css ?v=201.

[1.0.0.24] THE SKILLS-DOCS + MENU + B3-CLASSES ROUND (the user's own
list + the five LLM reviews of 1.0.0.23 answered): (1) **THE
SKILLS-DOCS PORT** — the agent repo's docs/skills (commit 7581b5f8,
the pre-trim state BraFin was spun off from) ported into BraFin as
docs/skills/ (121 files + the SKILLS.md index): the skills-layer
documentation the spin-off carried the CODE for but never the docs —
the agent-platform specifics removed (the dispatcher · the
Hub-and-Spoke · core.tracer · WORKSPACE_ROOT), every webui/services
path remapped to the 1.0.0.23 per-tab layout, the investsite family
honored as "Not in BraFin" (it never came in the spin-off), and the
agent-repo's own test files honestly prefixed `agent-repo:` (the
spin-off carried the docs, not those tests). (2) **THE MENU REORDER**
— the ☰ drawer reads the user's own order (Painel · Tickers ·
Ferramentas · Carteira · Mercado · Macro): DRAWER_TAB_IDS +
default_tab_ids + the ui.tabs virtual migration's third step (a
stored copy of the v2.2.0.9 six-tab default upgrades; a deliberately
edited list still rides verbatim). (3) **PROVENTOS' OWN B3 SPLIT** —
the Visão Geral subtab is B3 (the slug + the visao-geral alias), and
Por Empresa + Calendário carry the B3 · BDRs · Todas pills (?classe=
— the dispatch contract rides the date precedent: only the adapters
that declare it read it); the agenda tables sort by EX DATE desc with
the "ex date" column, and the charts got useful (the Top-10 DPA
color-scale single dataset + the Dividendo/JCP stacked mix + the
Calendário's own four-lifecycle chart — Anunciado · Data ex · Pago ·
A pagar, the same colors the pills own). (4) **INVESTIDORES INTO
FLUXO** — the ninth family folded into its natural home: "Participação
B3", the Fluxo's fifth subtab (the old URLs 302 with ?date= preserved;
investidores:overview stays as an alias key one more version), the
table gains the Líquido column (val-pos/val-neg) and REAL per-side
percentages (each column sums 100% — the portal's own percentages are
name-shifted halves, recalculated and disclosed), and the KPI reads
the per-side share (57,85% of the BUYS, never 28,92% of everything).
(5) **THE SLOW 💼 CARTEIRA CARD** — 2.1s root-caused to the cotahist
INDEX BELT: CREATE INDEX only ran at table creation, so a cotahist.db
born under an older schema ran every next_session_on_or_after (once
per holding per render) as a FULL TABLE SCAN — the belt now lives in
its own constants (the new idx_cotahist_mt_bdi_date composite among
them), ensure_indexes runs on EVERY ensure_schema, and run.py's
startup WAL pass rides it on the live db (the one guaranteed write
visit of the boot — [startup] cotahist.db indexes built: …); the
read itself is MIN(refdate) over the covering index (never a temp
B-tree). (6) **THE USER-SIDE PYTEST FAILURES** — the repo-hygiene
pins now read the COMMITTED tree (git ls-files): the apply step's
own local scratch (the zip · .git-commit-message.txt · a BraFin/
folder) warns with the cleanup command attached, never fails; a
TRACKED stray still fails with the git rm line (the 1.0.0.20
accident's own contract); no .git → the filesystem walk, fail-closed.
(7) **THE REVIEWS ANSWERED** — the filtered-empty landing guard (a
family filter that empties a payload NEVER reaches the DELETE — the
day is preserved, fail-closed on missing filter columns, the walk
counts the filter-empty date as a silent miss), WAL-aware cache
stamps (wal_aware_mtime_ns — the -wal sidecar's mtime; the VLMO
stamp carries the db's own PATH, and the insider memo's entries key
on the signature so the clear's check-then-act race can't serve a
stale walk), the lettered preferred classes (PNB/PNC/PND → 5/6/7 —
the parity of a PN-B receipt reads root+5, the explicit ticker token
outranks the class tokens and CONFLICTING tokens answer '' — the
ambiguity verdict), the ratio's NULL skip (a present-but-empty leg
is not a verdict — the scan continues), the dangling-comma strike
shape out, the catalog-history's COMPOSITE LISTING KEY (the same
(TckrSymb, SgmtNm, MktNm) the live table dedups on — the counts
agree by construction now) + the volume read INTERSECTED with each
date's own listing set, the unified ingest/read classifier
(catalog.extra_family_keep / stock_future_keep — ONE vocabulary,
both sides, the [1.0.0.23] exact-set vs substring drift closed), the
b3/index skill's REQUIRED_SOURCES reading the registry's own key
(b3-index) + the cvm/dividends declaration carrying ipe (the
announcements mode's own source) + the bdi_preferred routing
DISCLOSED (the catalog description + the B3.md routing table). (8)
**THE DATA_SOURCES SWEEP** — the docs/data_sources layer catches the
BDI era: memory_db → database (147 refs), the agent-repo venv paths
out, the 15-table registry + the routing rules table + the BDI-portal
section rewritten as the PRESENT in b3/API.md, and the DATA_SOURCES.md
index created (every domain doc's back-link has pointed at it since
the spin-off — the file itself never came over). Tests: 1585 passed /
6 skipped on a clean clone · ruff clean · JS ?v=211 / app.css ?v=200.

[1.0.0.23] THE ENTRIES-BY-DATE + EXTRA-SWEEP ROUND (the user's own
list + the three LLM reviews of 1.0.0.22 answered): (1) **THE
ENTRIES-BY-DATE RECORD** — the user's gap report on the extra tabs
("isnt recording the entries by date, so we cant have evolution
later"): the instruments catalog is a replaced SNAPSHOT, so the
receipts/rights/warrants/block families' listings had NO per-date
record anywhere; TWO new per-date append tables record them now
(extra_catalog — the equities chapter's extra families from
InstrumentsEquities, the ingest-side family filter bounds what
lands; futures_catalog — the stock futures' own roll calendar per
session, from InstrumentsDerivatives), both riding the same 21-pregão
bdi_history backfill every per-date table owns, both with their own
sync-page sources (b3-api-extra-catalog · b3-api-futures-catalog),
and every extra subtab reads its own "Histórico por pregão" table
(the listings · the Novos/Retirados deltas · the Σ Vol. R$ the
family printed that session). (2) **THE PRINTS' OWN BACKFILL** —
trades itself never carried bdi_history (the 1.0.0.20 walk left it
out), so every family's "Evolução por pregão" chart read 1-2
sessions on a fresh install; trades joins the walk (and the walk
prefers the legacy FILE per date — back live and richer/stabler than
the flaky portal export: verified, the file answers ANY published
date). (3) **THE BDI-SHAPE READ FIXED** — the extra scan asked
UndrlygTckrSymb1 unconditionally, but the BDI-born catalog (the
shape every fresh install carries) grows NO such column: the whole
SELECT raised under the blanket net and EVERY extra subtab rendered
EMPTY over a catalog full of rows. (4) **THE STOCK FUTURES' OWN
HOME** — the BDI split the catalog in two and the futures live in
instruments_derivatives (PETRPF27 · ABEVOG27), NOT the equities
half the reader walked: the user's "either instruments are not
complete or we are querying it wrong" answered — we were querying
the wrong half; the derivatives chapter joins the scan (and
after_hours carries bdi_preferred: the legacy file's tape is the
DERIVATIVES after-market, 55 futures rows/day — landing it in the
equities table would DELETE each date's rows; the portal stays the
source). (5) **THE AFTER-HOURS REWORK** — the widgets are gone (the
user's own verdict), the chart is the user's own spec (the Último
line + the Preço médio dashed line + the QTD bar columns, renamed
"Evolução do pós-pregão — preço × quantidade"), and the OHLC columns
answer the shape honestly: the equities after-hours OHLC exists in
NO source (the BDI successor serves the average-price family only),
so a db without OHLC rows DROPS the four columns with the note
naming why (the user's "check if can be found in trade": it can't —
a table of permanent '—' is noise, not honesty). (6) **THE
PREMIUM/MONEYNESS REWORK** — the "missing data" legs fixed: PricFctr
joins the ratio candidates (the BDI's own confirmed factor), the
UNDERLYING reads the class the AsstDesc carries (a PN receipt's
parity reads the PN close — the old walk always read root+3), and
the strikeless WARRANT family (the BNS — AMER11 · AZUL11) rides the
premium-over-parity variant (the moneyness columns can never compute
without a strike). (7) **THE PERFORMANCE ROUND** — the user's four
slow cards: closes_on_or_before rides a
MAX(refdate) join (the old read pulled EVERY historical print of
every held ticker — the 💼 Carteira's own 8.6s), the per-ticker
events cache keys the source files' mtimes (a sync is the only
invalidation — the 💰 proventos cards stop re-paying the walk every
60s), and the 🏢 cluster card's windowed reads memo on the VLMO
db's own mtime. (8) **THE REVIEWS** — openai/deepseek/z.ai on
1.0.0.22: the strike shapes tightened ([0-9] only — unicode digits
out; the both-separators shape demands exact groups of three; the
defensive try), the GLOB's own gaps (SQLite GLOB has no repetition
operator — the '*' is any-sequence and admits a zero-digit strike;
the vote's candidates walk the exact re.fullmatch), pyyaml joins the
test extra, the chart tooltip's accessible twin (aria-label), the
chart-grids' one-line descriptions (the ≤1100px alignment drift),
and CurQty's format-aware belt. (9) **THE PER-TAB ORGANIZATION** —
the user's ask ("organize the files per tabs with subfolders as
there are over 40 files already"): webui/services' 37 tab-owned
files moved into eight family folders (painel · carteira · mercado
· macro · tools · empresa · opcoes · extra — the nine shared/infra
services stay at the root), every import path rewritten across the
repo, the suite green on the new layout. The 🤝 Empréstimos page
stays the good example its KPIs own.

[1.0.0.20] THE HISTORICAL-BACKFILL + PAINEL-POLISH ROUND (the user's
own list + the four LLM reviews of 1.0.0.19 answered): (1) **THE BDI
HISTORICAL BACKFILL** — the user's question ("doenst bdi have
historical data to fill the tables and specially the db?") answered
in the engine: every per-date BDI table (the lending family's four ·
the market-size trio · the derivatives/after_hours rescue twins)
carries a bdi_history target (21 pregões — the app's own 21-session
convention); a successful sync whose table still lacks the pregões
walks the missing BUSINESS days back and lands each through the same
_upsert_table (idempotent per date; an exact-date ask never walks —
the [1.0.0.9] contract; trades stays out — its per-trade tape alone
would be tens of millions of rows); (2) **THE PAINEL POLISH** — the
📊 KPIs tickers' 52-week chart wears the DAY'S OWN COLOR (red on a
negative day, green on a positive one), the 🃏 ranking rows carry the
⭐-CARTEIRAS badge (● RAIZ55 ⭐ RAIZEN — the ⭐ rides when the paper
is held in one of the ⭐ accounts) and the dot gains its breathing
room (● RAIZ55, 6px), the 💼 Carteira (resumo) reads its width-aware
font (≤2 columns shrink a notch, ≥3 keep the full size), and the ☰
menu's ACTIVE hover deepens on every family (86% → 78% brand on the
drawer; the same treatment now rides the tab bar and the subtab
pills — openai's finding that only the drawer ever got it); (3) **THE
EVOLUÇÃO CHART'S OWN COLORS** — the "Strike médio composto ×
Cotação" cotação line wears the Empréstimos chart's blue #4472c4
(the old slate drowned on the dark themes) and the "Razão Call/Put"
diff composto line wears PINK; (4) **THE SLOW CARD** — the 💼
Carteira (resumo)'s own 2.2s report root-caused to the dividend
cashflows walk's QUADRATIC shape (the whole tx list re-scanned per
ticker × account pair): ONE pass groups the txs by account and names
the real (account, ticker) pairs — the ladder calls and the
entitlement walk stay byte-for-byte, only the never-traded pairs
stop paying for nothing; (5) **THE 1.0.0.19 REVIEWS ANSWERED** — the
mixed after-hours table's quantity reads COALESCE(TradQty,
FinInstrmQty) with NULL-filled slots (three reviews, one fix — a
legacy table grown by the BDI rescue never loses a BDI day's quantity
again), the Opções tab lights on positions data alone (the OR of the
chain probe and the derivatives.db book — openai's P2), the disabled
theme separator can never become a saved value (the validator skips
the disabled options — claude 2's reproduced PUT), the P/C charts'
"Volume Calls"/"Volume Puts" legends read plain "Calls"/"Puts" (the
round's own claim, deepseek 2's P3), the Investidores KPI names its
own basis ("Volume bilateral (R$)" — openai's recommendation), the
grid manager's boot reset owns BOTH lists and the page tag carries
the company identity (openai's lifecycle edge — an old issuer's
registrations can never answer another issuer's manager); (6) **THE
LINT/CI GATES** — ruff gains the F601/F602 repeated-dict-key pair and
the F704/F707 unreachable-statement pair (the first catch retired
_CARTEIRA_VIEW_SLUGS' own duplicate "proventos" key), and the CI
workflow is REPAIRED (the push trigger's mangled `branches: ain]`
filter meant the gate only ever ran on pull requests — and this
repo's commits land directly on main, so CI NEVER RAN; the trigger
matches [main] again and the pytest fresh-clone suite joined CI as
its own job).

Tests: 1528 passed / 6 skipped on a fresh clone (the 1.0.0.20 docs
said 1523 — five tests early; the count was reconciled by the
1.0.0.21 reviews: openai · deepseek · z.ai). ruff: all checks
passed (with the two new rule pairs). Statics: JS ?v=207 /
app.css ?v=197.


[1.0.0.21] THE LAYOUT + THE STRIKE ROUND (the user's own list + the
five LLM reviews of 1.0.0.20 answered — claude 1 · claude 2 · openai
· deepseek · z.ai): (1) **THE 90× STRIKE** (the user's read on the
Evolução chart: "pmc calls and pmc puts are composite average PRICE,
not the number of contracts … should normally be a number over and
under cotação") — the KPIs read "Strike médio Calls R$ 3.523,90" over
a R$ 39,12 cotação because the engine's instruments join parsed the
DOT-DECIMAL ExrcPric B3 ships ("211.48") with the PT-BR number parser,
which reads that dot as a thousands separator (21148); mixed with
integer-strike series the composite landed ~90× the price, the PMC
lines dragged the right axis to 4.000 and the cotação line went flat
at the bottom (the real reason the line "couldn't be seen" in
1.0.0.20 — the color was never the problem). query_engine gains the
format-aware `_strike_float` (numeric-first · both-separators PT-BR ·
comma decimal · dot decimal · the 3-dot thousands guard) at BOTH
join sites (the chain's strike + the evolução's PMC): PETR4 reads
R$ 44,49 calls / R$ 40,04 puts over the cotação again; (2) **THE 🤝
EMPRÉSTIMOS LAYOUT** (the user's placement): the Empresa column
leaves both tables, the registrations table gains the Ticker column
before Pregão, and the positions table moves UNDER the "Empréstimos ×
Cotação" chart — each chart pairs with its own table in ONE column
(`pair_with_next` on a chart section → the renderer's fin-col-grid:
chart · table per column, the two columns side by side on the
desktop, stacked on the phone); (3) **THE PAINEL LINKS** — every row
of 💰 Últimos proventos and 📅 Próximos proventos links to ITS OWN
company's Proventos page (/webui/company/PETR4/proventos — the
per-item href the client renderer already honors), never the carteira
(the user's ask); (4) **THE RANKING ROW'S TICKER SLOT** — the ⭐
badge (1.0.0.20) rides after the pill on a 74px column sized for
dot + pill, so the inline-flex SHRANK the pill ("VA...", "PET...") and
the star overprinted the company name: the ticker slot widens to 90px
(the name starts a little further right — the user's own suggestion)
and the pill refuses to shrink (flex: 0 0 auto); (5) **THE 1.0.0.20
REVIEWS ANSWERED** — the nested `BraFin/` copy (33 files, all five
reviews' shared P1) is `git rm`'d and two repo-shape pins keep the
tree flat; the BDI backfill gains ONE shared wall-clock budget
(600s), a cross-date circuit breaker (3 silent pregões), an honest
landed count (only a successful landing counts — a failed one stops
the walk), the recent-window early exit (21 OLD dates never satisfy
the "last 21 pregões" contract again), the prefix per-date delete and
the answered-date guard; the `has_options` positions vote fences on
the underlying root (LIKE root% + the Asst probe + the EQUITY
segment — real series like PETRG36/PETRA215 never matched the old
`ROOT[0-9]*` GLOB); the orphaned staged-row wedge dies (a building hit
with no worker in `_SWR_INFLIGHT` is a MISS — one kick, no orphaned
partial; `_staged_at` + a 600s TTL); the PageGrids manager keeps its
registrations across ordinary HTMX settles (the catalog resets only
when the page identity changes); the select validator never hashes an
unhashable value; the CI-gates pins join the pytest collection; (6)
the stale 1.0.0.20 test count (1523 → 1528) is reconciled in
README/DETAILS/this stamp.

Tests: 1557 passed / 6 skipped on a fresh clone. ruff: all checks
passed. Statics: JS ?v=208 / app.css ?v=198.


[1.0.0.22] THE ALIGNMENT + HARDENING ROUND (the user's list + the five
LLM reviews of 1.0.0.21 answered — openai · deepseek · claude 1 · claude
2 · z.ai): (1) **THE 🤝 EMPRÉSTIMOS ALIGNMENT** (the user's read: "hights
are a little bit off making charts and tables not align, because of the
text on the charts, multiple lines, make both just 1 line"): both chart
descriptions are ONE line now ("Ações emprestadas (barras, eixo esq.) ×
PM e cotação em R$ (eixo dir.)." · "Contratos registrados no pregão
(barras, eixo esq.) × razão ações ÷ contratos (linha, eixo dir.).") — the
full rule text rides the title's own tooltip (chart_desc + the ⓘ
marker), so the two chart cards share one height and the tables under
them start at the same y (verified in the DOM: both table tops at
954px); (2) **THE MACHINE-DEPENDENT PINS FIXED** (the user's own red
run — 4 failed on a synced tree): the red-flags FCO fallback and the
valuation door's offline probe now BUILD the empty shape they describe
(the single-fetch annual pass + the 12 engines answer None/empty on any
machine) instead of assuming it — the two §16-adjacent pins are
machine-independent now; the two nested-copy pins the user also saw red
were the stale BraFin/ folder on their tree, which their own 1.0.0.21
commit then deleted (51,879 deletions); (3) **THE CI FAILURE FIXED**
(openai's P1 — the GitHub run the user linked): tests/test_lint_gates.py
imports yaml but requirements.txt never carried PyYAML — the CI pytest
job died with ModuleNotFoundError; pyyaml joins the test extra with
the story; (4) **THE STRIKE PARSER'S THREE CORRECTIONS** (openai P1 ·
deepseek P2 · claude 1 · claude 2): dot-only strings are a DECIMAL
whatever the fraction length (the 1.0.0.21 "1.234" → 1234 thousands
guess is gone — checked against the live instruments.db: 6,768 distinct
strikes, no 3-decimal dot shape, no comma, no R$, no negative, max 2
decimals); negatives, nan/inf and booleans answer None (B3's ExrcPric
minInclusive = 0); a leading R$ is stripped (deepseek's P3); (5) **THE
SAME PARSER OWNS THE FORWARD PRICE** (claude 1's finding — the three
FwdPric reads still rode the PT-BR parser while the derivatives.db ships
BOTH shapes: 6,156 BDI rows dot-decimal "133658.74" and 363 legacy-CSV
rows "260000,00"): every BDI-sourced forward price on the 🧮 Termo pane
read 100× (133658.74 → 13365874) — the three sites join the strike sites
on _strike_float; (6) **THE POSITIONS VOTE'S SERIES-SHAPE FENCE**
(openai P2): the LIKE discovery finds candidates, the new GLOB
root||'[A-Z][0-9]*' leg says whether a candidate is an option SERIES of
the root at all — a root-prefix neighbour (PETRAB1, Asst 'PETRAB') no
longer over-shows the tab when the Asst probe cannot vouch for the
root; (7) **THE BACKFILL'S TWO HARDENINGS** (openai P2 · claude 2 P2):
the recent-window gate is bounded on both sides (a future-dated record
never counts toward the target), and the answered-date guard finds the
native RptDt column by NAME (the 1.0.0.21 r[0] guard dropped every row of
a RptDt-second answer — reproduced by claude 2) and an all-foreign-date
answer counts toward the breaker; the soft budget (one in-flight
attempt's overshoot) is documented, the "sec_b" namespace probe became
a sentinel.

Tests: 1572 passed / 6 skipped on a fresh clone. ruff: all checks
passed. Statics: JS ?v=209 / app.css ?v=198.


[1.0.0.19] THE CHART VOCABULARY + THE GRIDS + THE BDI MARKET-SIZE
ROUND (the user's list, the four LLM reviews of 1.0.0.18 answered,
and the BDI picks): (1) **THE CHART VOCABULARY** — the Contratos ×
Ratio twins rename their ratio line to "Razão (ações ÷ contratos)"
and their bars to "Contratos (qtd)" (the dia/OI pair), the termo
tables' "OI (contratos)" columns become "Contratos (qtd)", and the
Ações × Cotação × PM charts on both pages render Ações (qtd) as
SEMI-TRANSPARENT BARS behind the price lines (the lines own the lower
orders — the 1.0.0.13 draw-order contract); (2) **THE OPÇÕES PAGE
RETIRES THE JARGON** — the ticker suffix leaves every title
("Interesse Aberto por Strike — PETR" → "Contratos em Aberto por
Strike"), the legends read plain "Calls"/"Puts", and OI vocabulary
becomes contratos everywhere (KPIs "Contratos em aberto", columns
"Contratos (qtd)", prose "contratos em aberto" — the cadeia and the
posições surfaces follow); (3) **THE COMPANY GRIDS** — every company
page's widgets default 1 col × 1 row (saved layouts untouched — ♻️
owns the path), the 🧩 Gerenciar Grid lists EVERY view's cards (the
eager catalog registration — the intermittent missing cards die), the
drag's own-claim fix makes LEFT moves work, and the manager's card
rows ride ONE line (the dead .pg-manage-body CSS block comes alive);
the transactional reset lands its two open edges (the parked saves
ride the restore + the ownership generations fence concurrent
resets' refreshes); (4) **THE MENU + THE THEME SELECTOR** — the
global a:hover underline leak dies on the drawer/tab links and the
ACTIVE tab's hover reads a bit darker on every theme (color-mix over
the brand), while 🎨 Tema opens with the Claro/Escuro pair + a
disabled -------- separator line before the rest; (5) **THE HIDE OF
THE EMPTY TABS** — a company with no options/empréstimos data hides
the tab, and each empty Extra subtab hides its own button (the
deep-link URLs stay truthful — the panes render their honest empty
states); (6) **THE BDI MARKET-SIZE TRIO** — SharesInvesVolum lands as
the Mercado page's Investidores family (the market-wide volume by
investor type — a dado NO other fonte had) and DerivativesMtM +
DailyAverageDerivatives2 land as the "Tamanho do mercado" context on
the Termo and Opções pages (the régua that says gota or oceano),
with the Ticker page's 🌙 After Hours pane gaining the per-paper
reading (the after-market the cotahist never separated — and the
live proof caught BOTH after-hours readers SELECTing the legacy
15-column route's LastPric/OscnPctg on the 8-column table the BDI
rescue writes today: the SCHEMA SNIFF now reads the shape the db
carries and maps the row accordingly — the BDI half rides the
average price + qty + volume, None for the columns its table never
had; the company subtab's own read rides the same sniff) — 32 → 35
fontes; (7) **THE ROADMAP PICKS** — the Bank/FII/BDR valuation
policies (a bank's page stops showing EV/EBITDA as a category error;
a FII answers its own question set; a BDR never runs BR DFP
formulas), the instrument-family registry (every real SctyCtgyNm
family's home surface + fence + reader in ONE place — 20 entries
over the 22 live values, TERM registered, RENDA FIXA and FX/forward
as the named gaps), the simulator's SHORT-COVERING breakdown (a
covering buy reads as the close it is — "fechou X de Y · abriu W")
and the DATE-AWARE prices (the provenance badge ao vivo · último
fechamento · informado beside every sim price input); (8) **THE
1.0.0.18 REVIEWS ANSWERED** — the payback years ride the walk's own
NET SURVIVING-lot 12m pace (partial sells and the JCP withholding
stop inflating the estimate ~10×), a failed financials build
INVALIDATES its staged row (the poller surfaces the _error instead
of spinning on building:true — and _swr_serve never serves a
building row as final stale), the sim panel's stale note replays
when the section opens (with the scope-checked clear), the
prefilter's verified-fresh skips seed the healthy canary, the
http-empty alive-branch resets every streak, the fluxo poison row
carries the TABLE's own count, the DDM snapshot dir keys by the
RESOLVED root, ?mark_visit=true parses as a bool, and the
deepseek-unverified purge order/staged-door claims are
verified-disclosed.

Tests: 1506 passed / 6 skipped on a fresh clone (1512 with the
synced DBs). ruff: all checks passed. Statics: JS ?v=206 /
app.css ?v=196.


[1.0.0.18] THE USER'S-PICKS ROUND + THE 1.0.0.17 REVIEWS ANSWERED
(the user's own "lets do" list — six roadmap items, all shipped and
all verified before leaving the file): (1) **DIVIDEND PAYBACK** —
📌 Posições gains the CUSTO COBERTO column (the accumulated dividends
received on the position, JCP net of the 15% IRRF, ÷ its adjusted
cost — how much of the cost the dividend already paid back) with the
years-to-payback tooltip (the same trailing-12m pace, how many years
until the dividends pay the whole position; a fully-covered position
answers "já pago — os dividendos cobriram a posição INTEIRA");
(2) **THE EXPLICITLY-EMPTY DESTINATION** (openai 2 —
the never-overwrite contract's last edge) — settings.py's grid
normalizer now always rides a LEGITIMATE list value, empty or not, so
a stored `tab-macro-focus_ipca: []` (a pane the user deliberately
emptied) can't be silently dropped and overwritten by the legacy
Focus pane's copy in the migration below; (3) **THE FAILED-TICK
STALENESS MARKER** — 🧪 Simular's auto-price cadence: a failed price
refresh now RE-ARMS the cadence (a failed refresh is a refresh that
happened) and both surfaces wear the staleness note (the prices
stopped refreshing — said so); (4) **THE MOBILE TABBED VIEW** —
below 640px the side-by-side monthly pairs (Macro Juros/Inflação,
the Mercado twins) render as TABS (IPCA | IGP-M; Selic | CDI | …)
instead of a lost vertical stack — the desktop grid untouched; (5)
**MULTIPLE THEMES** — solarized, midnight and high-contrast join
webui/themes/ (the registry lists itself; all dark-family with the
UA-native color-scheme rows); (6) **THE COLD-BUILD PROGRESSIVE
ANSWER** — the background build writes STAGED rows (the body-so-far
under `partial` + `sections_done`) as each section group lands; the
3s poller paints what arrived (the KPI row first, the note says
what's still coming) and keeps polling until the final row replaces
the staged one.

The 1.0.0.17 review round (deepseek + openai + z.ai — the commit
5451827 reviews) is answered in the same engine: the STALE-ROOT
CANARY (openai P1-A — a root the prefilter selected as stale is
FORCE-fetched now; sync()'s age-blind skip can't answer "skipped"
over an expired row and stamp the source fresh on a ghost), the
HEALTHY CANARY (openai's finding — an http-marked 400/404 empty
still counted in the ok bucket: the marker now demands a genuinely
healthy answer — real data, a prefilter-verified skip, or a valid
[]), the POOL-EXIT PURGE (openai P1-B + z.ai P2 + deepseek P2/P3 —
the purge runs AFTER the executor exits, over the union of the
drained ledger and the never-drained stragglers, under _WRITE_LOCK,
with a failure that LOGS instead of swallowing), the ABORT-TIME
SNAPSHOT + FINAL DRAIN (openai P1-C + z.ai P1 — a future that
completes DURING the probe's own window is snapshotted and drained;
completed + in_flight + not_started keeps the identity under real
probe latency), the NO-DATA FRESHNESS CONTRACT (deepseek P2 — a
400/404 over a root that HAS data leaves the row completely
untouched: a failed refresh never reads as fresh), the ROOT STRIP
(deepseek P3 — the predicate's own normalization rides the stored
row too), and the LENDING TWIN rides the REST/MCP surface (the
public API's lending payload carries BOTH chart configs now — the
1.0.0.17 docstring's own promise). The PAINEL's two bottom slots
(the 💼 Minhas Carteiras widget and the collapsed Fonte dos dados
box) left the page at the user's ask — the box's one live check
moved INTO the Diagnóstico line as the X de Y atualizadas badge
(the same _status_rows walk the Sync page serves). The P3s:
README/DETAILS' dated test counts finally name their own round, the
DETAILS backlink points at the real WEBUI.md, and the ROADMAP's
eight mangled `[Mercado]` tags ride again. The prune: six items out
on cited code — 45 → 39 open.

[1.0.0.17] THE PERMANENT-DEGRADED ROUND + THE CHARTS' OWN QNT (the
user's own two reports): the 14:51 dividends walk — 2 ok / 73
degraded / 0 errors, 4 probe revivals — still left the source reading
"desatualizado" ("with that, b3_dividends will always be like that,
always there will be a warning" — the machine's no-proventos issuers
answer the '""' payload PERMANENTLY, so 1.0.0.16's healthy-MAJORITY
gate could never pass and the diagnostic's 1 warning would never
clear): the marker now stamps when the walk COMPLETED (breaker never
fired) with at least ONE healthy answer — the canary that proves the
source itself is alive — alongside the three 1.0.0.16 review rounds'
own findings (deepseek's non-destructive stamp — a transient 400/404
on a root that HAS data never zeroes its counts; openai's all-404
purge — the http-empty stamps of an aborted endpoint-changed run
never outlive the abort — plus the non-list body answering error and
the no-op arm's guarded stamp; z.ai's honest abort accounting — the
cancelled-before-start futures join breaker_left and the abort batch
DRAINS into the counts, with the drain's own half: a future already
done at abort time joins the drain's completed, never in_flight). The
two chart asks ride the same round: the 🤝 Empréstimos twin "Contratos
× Ratio" trades its taxa line for the QNT RATIO — ações ÷ contratos
(the open lent shares ÷ the day's registered contracts; the taxa
doador keeps its homes: the dashed Taxa % line, the KPI and the
registrations table) — and the 🧮 Termo "Contratos × Ratio" line
becomes the SAME qnt (CurQty ÷ OpnIntrst, how many shares each open
contract carries; the Paridade (10.000) reference retired with the
price-ratio it named, and the PM ÷ Cotação KPI keeps the premium's
own home). The 💼 Carteira > 📈 Evolução reads LIVE-FIRST (the pulse
dot opens the pill bar, the bare evolucao URL arms the LIVE family,
and the granularity bar flips to Diário - Mensal - Anual). The
ROADMAP's open 47 verified against the code this round (the
methodology the user asked about): the before/after completeness
split and the "/" search shortcut were already shipped (the two
stale items closed), and the agent chat tab — a retirement describing
itself as open — moved to Deferred.

[1.0.0.16] the fresh-install walk round — the dividends source stops
reading "jamais sincronizada" over a full database: the marker stamps
COMPLETED healthy-majority walks (ok ≥ degraded + errors, breaker
never fired — the unhealthy roots keep no row and retry on the next
pass), an HTTP 400/404 or [] answer writes its OWN per-root row (the
no-proventos issuer is fresh for 24h instead of re-walked forever),
the walk's universe passes a ROOT-SHAPE GATE (four alphanumeric
characters with at least one letter — the legacy junk roots
"8011"/"0000"/"2ª N"/"468-" never burn their 8s timeouts again), and
the half-open probe wears the LIQUID TICKER (PETR4 — whose issuing
root PETR builds the same request every walk fetch builds; the log now
names the ticker the user reads). The 🤝 Empréstimos × Cotação
chart's Taxa line wears the GREEN of its Contratos × Taxa twin (the
user's consistency ask), DETAILS.md moves to docs/ (the README links
follow), the ROADMAP drops its shipped registers (open work only —
the CHANGELOG owns history), and the README's review round lands:
the cross-platform Quick start (both activations, cotahist named as
the first sync, the section moved up between the screenshots and the
casca), the honest network wording (the ticker-symbols exception in
the hero itself), 30→32 fontes, the Apache-2.0 badge, the
fundamental-analysis wording, the proventos gloss, the dated test
count, the MCP.md "7 tools" typo, and pyproject agrees with the badge
(requires-python >= 3.11).


[1.0.0.14] the no-proventos round — the OLD-db walk finishes (the
user's report: "with that, that bd will never finish, lots of tickers
dont have proventos, it will always fail"): HTTP 400/404 answers
"empty" (the issuer the endpoint itself does not know is a real
no-data answer, never an error), and the circuit breaker goes
HALF-OPEN — at trip time one probe on PETR asks whether the SOURCE is
still answering; alive resets the streaks and the walk CONTINUES to
the end (a junk-root wall flows through, the all-404 endpoint-change
signature still aborts honestly). The emprestimos chart wears the
TERMO family's own palette (the title drops the ticker, the legend
labels and gray/blue/dark-red colors match Ações × Cotação × PM, the
Taxa % line rides the prices' own right axis — three axes was
confusing) with the NEW twin "Contratos × Taxa" (yellow bars + the
solid green taxa line, side by side in the consecutive-charts grid),
the termo charts' titles drop the class prefix (the description
carries it), the Ratio line is unmistakably solid (brighter green,
full-opacity point fills, 3px stroke), the 🧪 Simular widget loses
its "(what-if)" tail, the PAINEL LIVE CADENCE repaints the ⭐ cards'
day-gain strips and ticker rows + the 💼 resumo + the Carteira widget
every 30s while visible (the same no-reload the Simular cadence owns),
the MCP grows its eighth tool `termo` (with the REST twin
/api/v1/company/{t}/termo), and the README slims to the essential
with the detail moved to docs/.


[1.0.0.13] the hardening round — the four reviews' own P2s answered
(the SWR flake's race is dead: the background rebuild parks on a gate
the test opens after its asserts), the sync box's THREE-WAY VERDICT
(the user's breaker report: "2 ok, 16 degraded, 0 errors" answered
FALHOU — partial runs now answer PARCIAL with the counts, the DDM
degraded-snapshot answers DEGRADADA with its note, only a real error
is FALHOU), the lending registrations table SUMMARIZED (one line per
pregão — contratos and qtd/valor are the sums of Registro + D+0 + D+1,
the same simple-mean taxa family the KPI reads), the BTBTrade/Renewals
tape tables LEFT the 🤝 payload (the user's ask; the sources stay in
the registry), the lending PM contract's "complete" now means PRESENT
and PRICED (a three-market set with an unpriced component reads the
Total's own ratio — claude's P2) with the per-session rule named in
the table cell, the chart description and the market pane's src_note,
the market vocabulary normalizes NFC + whitespace (a decomposed
accent never fragments the set), the binary classifier counts C1
controls (a latin-1-decoded gzip body can no longer leak as "text"),
the degraded-snapshot poison row carries the TABLE's own COUNT(*)
(never the snapshot's parse count over a deleted DB — focus joins the
count via table_name), the MCP stdin reconfigures with errors=replace
+ stdout with newline="\n" (an invalid byte answers Parse error
instead of killing the loop; no CRLF on Windows), the brotli probe
also accepts brotlicffi, the _ISIN_TICKERS cache keys by the RESOLVER
chain (WEBUI_DATA_ROOT first — two roots in one process never share a
map), the slow-card log NAMES the card (the title beside the key),
the termo Contratos × Ratio chart paints the line ABOVE the yellow
bars (the "too light" line was UNDER the 80%-alpha bars — Chart.js
draws the lowest order last), the sync page's tabs' own air finally
REACHES the browsers (app.css ?v=194 — the 1.0.0.12 round changed the
CSS without the bump, so every visitor kept the cached file; the
JS family rides ?v=202), and tests/data_sources/ddm joins the
canonical pytest collection (the 1.0.0.11/.12 headline pins never ran
under `python -m pytest -q` — one command, one number now).


[1.0.0.12] the focus-decode round — the ddm-focus outage root-caused
(the header advertised br without a brotli decoder; it now never
advertises a codec the process can't decode, and a binary/undecoded
body classifies and answers by name), the DDM snapshot fallback NEVER
re-writes old data with a fresh ref_date (the honest degraded
verdict: nothing re-written, the poison sync_state row, the
snapshot's own age in the note), the derivatives BDI rescue
registered (OpenPositionsEquities — columns-verified live; the
legacy CSV stays primary), the lending chapter COMPLETE (BTBTrade +
Renewals join lending.db and the 🤝 Empréstimos tab gains the
per-trade and renewal tables), the lending PM completeness contract
(the three-market weighted rule when complete; the resolved TOTAL's
own ratio when not — verified live: the Total IS the sum of the
three), the dividends breaker's shared not-ok counter (an alternating
error/degraded outage trips at 15), the marker-aware freshness probe
reads the newest __bulk_run__ row explicitly, the _ISIN_TICKERS
cache is root-keyed, the MCP stdio reconfigures UTF-8 (Windows
cp1252 pipes), /api/v1/painel is read-only by default (?mark_visit=1
opts in), and h2 + brotli join the packaging dependencies.

[1.0.0.11] the honest-marker round — the dividends freshness marker
stamps ONLY fully-OK runs (a partial/error run's poison row makes the
source read stale and retry), the per-company PETR4 row never marks
its PETR root fresh, the breaker never resets on degraded + walks
with lazy submission (the honest completed/in_flight/not_started
counts), the lending Total row resolves through ONE shared helper on
BOTH surfaces (duplicate Totals collapse; the table shows only the
TOTAL rows with the components-weighted preço médio; the chart's taxa
is the taxa doador (méd.)), the freshness probes key by (database,
table_name) — the lending pair's shared-file lie is dead, the DDM
fetch rides the h2 client + Sec-Fetch headers with the challenge
fingerprints + the 5s/15s/45s backoff + the last-good snapshot, the
sync page carries its own 📋 Fontes / 🩺 Diagnóstico tabs, the alerts
configs gate to the Painel and repaint the widgets live, the rankings'
hidden cards group by category (Ações · ETFs · FIIs · BDRs · Índices),
and the Simular/macro widgets default 2×3,5 / 3×2,5.

[1.0.0.10] the never-ending-bulk round — the dividends universe cut to
the proventos-paying classes (bridge ∪ acoes ∪ BDRX ∪ ETF, the circuit
breaker + the 8s timeout + the incremental skip with the __bulk_run__
marker), the DDM zero-parse retry, the lending Total-row semantics (the
KPIs' double-count died, the chart's Qtd (ações) line is green from
the Total row, the PM is the D+1+Registro weighted average), the
missing extra:lending registration (the 1.0.0.9 pane's 404), the
ticker/extra 🎛️ Opções + 🤝 Empréstimos panes, the KPIs-tickers 2×2,5
default, the próximos-proventos next-data-ex-first sort, and
WEBUI_PORT (.env.example).

The 1.0.0.5→.6 external reviews both caught the drift: BRAFIN_VERSION
lived as a second hard-coded copy in webui/services/public_api.py while
pyproject.toml still carried its own stratum — the next bump could leave
/api/v1/health and the MCP handshake advertising the old number while
the package claims the new one. This module is now the ONE importable
source; pyproject.toml's version field is kept in sync by a test
(tests/webui/test_version_agreement.py pins: core.version.__version__
== public_api.BRAFIN_VERSION == mcp_server's advertised version ==
pyproject's version — the drift is dead).

Import anywhere:  from core.version import __version__
"""
__version__ = "1.0.0.45"

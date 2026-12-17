<- Back to [WebUI Overview](../WEBUI.md)

# 🔍 REVIEW-PROMPT-1008 — the two-commit review request (1.0.0.7 + 1.0.0.8)

> The standing demand: every commit gets reviewed by the external
> LLMs, and every finding gets adjudicated at file:line before any
> fix. This is the ready-to-paste request for the round that covers
> BOTH commits — paste everything below the line to the reviewer.

---

## CONTEXTO

Repo: **github.com/brunogcar/BraFin** (local-first Brazilian financial
data workbench — FastAPI + SQLite, read-only `/api/v1` REST door +
MCP stdio door, deterministic test suite, `python -m pytest -q` =
**1194 passed / 2 skipped** on a fresh clone; `ruff check .` green).

Review the last TWO commits TOGETHER — they are consecutive rounds of
the same casca:

**1.0.0.7 — "THE INSTRUMENTS ROOT-CAUSED, THE MCP WITH ITS OWN NAME,
AND THE TWO REVIEWS ANSWERED"**

- The `InstrumentsConsolidated` file is RETIRED by B3 (verified live:
  the requestname route answers HTTP 400 for it on every date while
  the trades family still answers tokens); the successor is the BDI
  portal (`arquivos.b3.com.br/bdi`, InstrumentsEquities). The sync
  became a ladder: legacy file → BDI paged POST → the fresh-install
  cotahist compose (`_fallback='cotahist-compose'`, honest
  sync_state; an existing catalog is preserved when both fail).
- The MCP tool set renamed to the user's own naming, no `brafin_`
  prefix: `quote · financeiro · valuation · proventos · macro ·
  mercados`; the REST twin grows `/api/v1/company/{t}/financeiro` and
  `/api/v1/mercados`; the MCP boundary validates the SAME
  `webui.validators` ticker rule the REST door pins (-32602 where
  REST answers 422); the stdout guard around every `tools/call`
  (`redirect_stdout(sys.stderr)`); the version is ONE
  (`core/version.py`, agreement pinned across pyproject /
  public_api / MCP handshake); the CI checkout went manual
  (SHA-256 object format — `git init --object-format=sha256` + the
  event ref + the exact sha + assert); the settings defaults
  migration gained provenance (`_saved_keys`).

**1.0.0.8 — "THE BDI EXPANSION"**

- **The export route**: the paged DRP query answers metadata with
  ZERO rows (B3's own backend instability) while
  `POST /bdi/table/export` serves the COMPLETE table (verified live:
  InstrumentsEquities 70,900 rows @ 2026-12-15); the paged→export
  ladder now lands the instruments catalog for fresh AND existing
  installs — the stale-since-14/11 source ends.
- **Three new sources** (the user's ask: "which other files are
  available? any related to lending?"):
  `b3-api-instruments-derivatives` (InstrumentsDerivatives — the
  derivatives registrations, 9.6k rows),
  `b3-api-instrument-registration` (InstrumentRegistration — the
  fixed-income registry, ~270k rows) and `b3-api-lending`
  (BTBLendingOpenPosition — the "Empréstimos de ativos" chapter,
  lending.db). The sync registry 26 → 29 fontes, all BDI-only (the
  `bdi_only` flag routes them past the legacy CSV walk), landing
  through the same `_upsert_table`.
- **[b3_div] repaired**: 6 parallel workers (the serial 0.1s-paced
  loop is dead), the universe = tracked ∪ acoes ∪ BDRX ∪ the catalog's
  issuing roots (~2,045 roots — the whole market; parity with the old
  agent-era ~80k rows), every DB write serialized under a module
  lock, and the guard's `b3_dividends` lambda now passes the company
  (the latent per-company "ticker is required" error).
- **focus honesty (ddm)**: a page that fetches but parses to ZERO
  observations now answers an error and writes NO sync_state — the
  "tabela principal vazia" ok-face is dead.
- **The walk-back log names the date that just FAILED** (every line
  used to read the original date).
- **🤝 Empréstimos subtab** (company + ticker pages) reading
  lending.db; **🚀 the fresh-install first-load banner**
  (server-rendered on `/` when no core DBs exist; auto-starts
  "Sincronizar tudo" once per install); preflight: lending.db row +
  the "sem sync_state" note only for DBs that own one; docs: MCP.md
  split from API.md; statics v=198/193.

The house rules the review must respect: the suite is the spec, the
docs are written to be read by an agent, and every claim you make
must be verified at file:line BEFORE you report it — a fetch-capped
read of a 1k-line file is a finding to VERIFY, not a finding to fix
(the recorded lesson from the v2.2.2.0 round: deepseek's HIGH on
"absent" helpers that lived 400 lines past the read cap).

## AS ARESTAS ADVERSARIAIS (where to hunt)

Hunt these edges specifically — each one is a real seam in the two
commits:

**(a) The export-route ladder's down-vs-empty distinction** —
`data_sources/b3/api/instruments_bdi.py`
(`_fetch_catalog_dated`/`fetch_bdi_catalog`): when BOTH routes
transport-fail (HTTP ≠ 200 / exception) the ladder stops immediately
("B3 is down, not the date"); when they answer-but-empty it walks
dates back. Is the immediate-stop on both-down RIGHT (can it misread
a transient 502 as "down" and give up a date that exists)? The
answered-empty signature rides the paged probe's own progress text
(`_BDI_EMPTY_SIGIL = "respondeu vazio"`) — is string-tapping a
progress channel a sound signal, or a fragile side channel? Can the
ladder loop too long (max_back up to 8 on the default path, 1 on a
user date — each attempt pays a paged probe + possibly a 300s export
timeout)? Is the `_BDI_MAX_PAGES = 80` cap on the paged walk right
(80 × 5000 = 400k rows — does InstrumentRegistration's ~270k stay
under it, and what happens if a table ever exceeds it)?

**(b) The bdi_only sync path** —
`data_sources/b3/api/sync_engine.py::_bdi_only_sync`: does it honor a
user-specified date exactly (max_back=1)? Does lending's per-date
replace DELETE by the ACTUAL data date the ladder won (the rows' own
RptDt — `_fetch_catalog_dated` returns the winning date for exactly
this), or could a walk-back leave the requested date's old rows
behind / delete the wrong day? The full-snapshot tables
(instruments_derivatives, instrument_registration) take the
requested date — is that coherent with `full_snapshot: True`'s
whole-table replace?

**(c) The parallel dividends run** —
`data_sources/b3/dividends/sync_engine.py`: 6 workers
(`ThreadPoolExecutor`?), the module-level `_WRITE_LOCK`, every DB
touch inside it and the fetch outside. Thread-safety of the sqlite
writes (the connection is per-thread — is that actually guaranteed by
the code path, or by hope?); the lock COVERAGE (do all four `_store_*`
writes + the sync_state INSERT + the commit + the skip-read ride it?);
httpx thread-safety (each worker builds its own request — shared
client or per-call?); the universe regex `^[A-Z]{4}[0-9]{1,2}$` over
the catalog's TckrSymb — what does it MISS (11-char units? `A-Z` only
— no digits-in-stem? BDR endings like `34` are 2 digits — but what
about 3-digit-suffix units like PETR11?) and what does it WRONGLY
INCLUDE (a fixed-income `TckrSymb` from InstrumentRegistration would
match the shape — does the universe read only the equities
instruments table, or any table sharing the db_file)?

**(d) The 0-observation error path** —
`data_sources/ddm/_base/sync_base.py`: a page that fetches but parses
to ZERO observations answers `status: "error"` and writes no
sync_state. Can a legitimately-empty page (a series the source truly
has nothing for that window) now read as FAILURE — and does that
poison the sync box / freshness for a source that was fine before?

**(e) The first-load banner** — `webui/routes/pages.py` (the
`first_load` flag) + `webui/templates/pages/dashboard.html` +
`webui/static/js/modules/30-ticker-tools.js::initFirstLoadBanner`:
fresh = NONE of the four family roots' core DBs (cvm/dfp.db ·
b3/cotahist.db · bcb/sgs.db · ddm/acoes.db). False positives on
partially-populated trees (two of four synced — no banner, right? and
is that the honest answer)? The localStorage guard
(`brafin.firstRunStarted`) — once per INSTALL or once per
BROWSER-PROFILE (a second machine/browser on the same data root
auto-starts again — is that acceptable)? try/catch on every
localStorage touch (private mode) — does the guard fail OPEN there,
and is that the right failure direction?

**(f) The lending subtab** — `webui/services/extra.py::lending` +
the `extra:lending` registry binding + the tickers renderer: the
own-ticker FENCE (only the page's own ticker's rows — a sibling class
PETR3 is PETR3's page's data; is the fence actually enforced in the
SQL WHERE and the post-read `if t != tk: continue` double-check?);
the KPI latest-session sums (Σ Balance R$ / Σ StockBalance read the
LATEST session only — never a cross-session sum that would double
the balance; is "latest" computed by RptDt string max, and are the
mixed timestamp/date representations normalized [:10] at the
source?); the capabilities probe cost (the own-ticker lending probe
runs a SQL `... WHERE TckrSymb = ? LIMIT 1` on every extra-family
page — is it indexed (`indexes: ["TckrSymb", "RptDt"]` in the
catalog) and fail-open (unknown is never "no data")?).

**(g) Version/docs drift** — the ONE stamp (`core/version.py` =
1.0.0.8 = pyproject = public_api.BRAFIN_VERSION = the MCP handshake;
`tests/webui/test_version_agreement.py`); the docs' own truths after
this round: README (the 29 fontes list, the export-route paragraph,
the MCP.md pointers, the 1194/2 count), `docs/webui/MCP.md` (the new
file — does every fact it carries still match `mcp_server.py`: the
six tools, the protocol versions, the -32602/-32601/-32700
vocabulary, the register JSON, the stdout guard), `docs/webui/API.md`
(the pointer section left behind by the split), `docs/webui/
CHANGELOG.md` (the 1.0.0.8 row's claims vs the code). Any count,
path or version that drifted between the two commits is a finding.

**(h) Test honesty** — do the new pins actually pin BEHAVIOR or just
implementation details? `tests/data_sources/b3/api/test_bdi_expansion.py`,
`tests/webui/test_first_load_banner.py`,
`tests/webui/test_extra_lending.py`,
`tests/webui/test_sync_registry.py` (the 29-entry coverage + the
three new signatures),
`tests/data_sources/ddm/test_focus_zero_obs.py`,
`tests/data_sources/b3/dividends/test_dividends_bulk.py`: which pins
would survive a legitimate refactor, and which would break on a
rename (a pin that breaks on a rename is a changelog, not a spec)?
Also: is anything the two commits claim to have fixed still
reachable in a way no test exercises?

## O PEDIDO (the ask)

- Read the two commits' diffs (and the working tree where noted) and
  hunt the eight edges above — but do not stop at them: anything
  else you find in the two commits is in scope.
- Report findings as **P1 / P2 / P3**, each with **file:line
  evidence** (the exact line you read, not the line you assume) and,
  for each finding, your **verdict per claim: TRUE / FALSE /
  PARTIAL** — the repo adjudicates every finding at file:line before
  acting, so a finding without a readable line is noise.
- Verify before you report: files here are long (extra.py is 3,272
  lines, 30-ticker-tools.js is 4,160) — a claim past your read cap
  must be marked UNVERIFIED, not stated as fact.
- Do NOT propose rewrites; the house style is minimal, evidence-led
  fixes. Findings first, verdicts attached.
- You may run: `python -m pytest -q` (expect 1194 passed /
  2 skipped) and `python -m ruff check .` (expect clean) — a red run
  is itself a P1.

The previous rounds' format (deepseek/openai on 1.0.0.5–.7) is the
model: numbered findings, each graded, each with the file:line, each
adjudicated here in the docs after the round (see SPINOFF.md §10 /
§12.2 for how the verdicts landed).

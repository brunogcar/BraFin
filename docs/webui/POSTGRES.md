# PostgreSQL — the external read layer + the migration runbook

> [1.0.0.42] The 41 copy on your server is SUPERSEDED: the schema
> mapping changed (one schema per **file**, not per folder) and the
> read layer went `autocommit + read-only session`. If you ran the
> 1.0.0.41 migration, see **Cleaning up a 1.0.0.41 attempt** below —
> two commands, then re-import.

## The model in one paragraph

`WEBUI_DB_SOURCE=external` routes every **read** through your
PostgreSQL server — and, since **1.0.0.44**, every **sync write
too**: the sync engines write the server DIRECTLY (the files stop
being the ingestion buffer — "the external db will be the only and
truth place for data"). The sync verdict says what landed
(`concluído · gravado direto no servidor`).

`WEBUI_DB_WRITE=file` in `.env` returns 1.0.0.43's contract (the
syncs write the SQLite files and every verdict pushes them to the
server — the recovery door for a torn server or a manual `--refresh`).

[1.0.0.42] The read session is `autocommit` + **read-only at the
server** (`SET default_transaction_read_only = on`): no pooled read
can ever hold a lock (the 41 idle-in-transaction deadlock is
structurally gone), a failed statement never poisons the next read,
and PostgreSQL itself refuses any write the read cursor's own guard
might miss. The WRITE side rides its own connections (below), not
the read pool.

[1.0.0.44] The boot also heals the server once: `run.py` runs the
one-time index backfill (`public.brafin_maintenance`) — a server
migrated by 42/43 carries the data with PRIMARY KEYs only, and the
carteira baselines scanned 19.9M cotahist rows per card. The next
boot builds every missing index and never re-walks a healed server.

## The write side — [1.0.0.44] the engines themselves

The sync engines already speak the sqlite3 API end to end; in
external mode `catalog.connect(read_only=False)` answers the write
twin (a psycopg connection that TRANSLATES on the fly: `CREATE
TABLE`/`CREATE INDEX` DDL, `AUTOINCREMENT` → identity,
`INSERT OR REPLACE` → `ON CONFLICT … DO UPDATE` upserts keyed on the
real `pg_index` PK, `PRAGMA table_info` from the compat master,
`ALTER TABLE`, `executescript`). The writers serialize on a bounded
slot semaphore (`WEBUI_DB_WRITE_POOL_SIZE`, default 8) the way
SQLite's own file lock always did; the compat `sqlite_master` (the
PRAGMA/DDL probes the engines run) is maintained BY the writer, so a
schema created by a direct-write sync is byte-for-byte the shape the
migration imports.

The two JSON user stores (portfolio, settings) stay file + server:
the save writes the local file (the write-ahead copy) and mirrors
the one document to the server's JSONB row; a machine with no local
file pulls its stores from the server on the first boot.

## The commands (in order)

```powershell
# 0 · the one-time driver install — [1.0.0.42] NOT needed anymore:
#     psycopg rides requirements.txt, and run.py's dependency check
#     (core/dep_check.py — the sdnext-style automation) installs it
#     on the next boot. Only a manual venv needs the line:
pip install "psycopg[binary]"

# 1 · probe the server (you already did — all green)
python -m core.pg_probe "postgresql://user:senha@URL:PORT/DB"

# 2 · SEE what the import would create (DDL only, nothing written)
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --dry-run

# 3 · IMPORT everything — [1.0.0.42] ONE PG SCHEMA PER FILE:
#     database/b3/brapi.db → schema b3_brapi, database/b3/after_hours.db
#     → schema b3_after_hours, … (the 41 per-FOLDER mapping collapsed
#     two sync_state tables with different columns onto each other
#     and the import died mid-walk; one file, one schema, no
#     collisions). Tables keep their names, columns fold to
#     lowercase (the engines' unquoted SQL folds in PostgreSQL; the
#     rows answer any case, the way sqlite always did), the two JSON
#     stores become JSONB. Each file imports in ONE transaction — a
#     failed file is reported and the walk CONTINUES (nothing
#     half-truncated stays behind).
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --json-stores

# 4 · VERIFY — every table counted on both sides, divergences listed
#     (a missing table reports ITSELF now; the walk never aborts on
#     the first miss the way your 41 run did)
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --verify --json-stores

# 5 · FLIP the reads (edit .env, restart run.py)
#     WEBUI_DB_SOURCE=external
#     WEBUI_DB_URL=postgresql://user:senha@URL:PORT/DB
```

## Cleaning up a 1.0.0.41 attempt (one-time, if you ran the 41 import)

The 41 attempt left per-**folder** schemas (`b3`, `ddm`, `cvm`, …)
half-imported on your server. The 42 migration never touches them
(it only drops/recreates its own per-file schemas), so drop the
leftovers once — then re-import:

```powershell
# list what is there (psql, or any client)
#   SELECT schema_name FROM information_schema.schemata;
# drop the 41 per-folder schemas your run created:
python -c "import psycopg; c=psycopg.connect('postgresql://user:senha@URL:PORT/DB', autocommit=True); [c.execute(f'DROP SCHEMA IF EXISTS \"{s}\" CASCADE') for s in ('b3','bcb','cvm','ddm','anbima')]; print('limpo')"

# then re-import with the 42 mapping (step 3 above) and verify
```

## After the flip — [1.0.0.43] the push (now the RECOVERY door)

**With the default `WEBUI_DB_WRITE` there is nothing to push** — the
engines wrote the server directly and the files never moved. This
section is the `WEBUI_DB_WRITE=file` contract (and the manual
recovery commands):

- the syncs write the SQLite files, and every sync verdict that
  landed data pushes them (same atomic per-file import the migration
  owns, landed in a **staging schema** and swapped into place in one
  millisecond transaction — a serving page never waits behind a
  20M-row import, and a failed push never touches the copy that
  serves);
- every portfolio/settings save mirrors its one JSON document to
  the server's JSONB copy (the file stays the write-ahead local
  copy — the server is never more than one save behind);
- the job's own verdict says what landed: `concluído · servidor
  atualizado (1 arquivo · 247 linhas — ddm/fluxo.db)`.

The manual command still works (recovery, or after editing a file
by hand):

```powershell
python -m database.migrate_pg --refresh    # reads WEBUI_DB_URL from .env
python -m database.migrate_pg --verify     # always verify after a manual refresh
```

Kill switch: `WEBUI_EXTERNAL_PUSH=0` in `.env` returns the manual
contract (nothing pushes; `--refresh` is yours again).

`--refresh` DROPs each file's schema and re-imports it (idempotent —
running it twice is safe); `--domain ddm` scopes it to one family.
Every import (and every automatic push) stamps
`public.brafin_import_log` (schema, moment, tables, rows) — the
copy's own age, one query away:

```sql
SELECT schema_name, imported_at, rows FROM brafin_import_log
  ORDER BY imported_at DESC;
```

## The connection budget — [1.0.0.43] the bounded pool

The user's own run answered this one for the round (`FATAL: sorry,
too many clients already` under a busy valuation page, every engine
failing at once): the 42 read layer pooled one psycopg handle **per
(thread, schema)** — uncapped, never evicted. A rotating web thread
pool × one schema per engine × a page that opens one engine per
metric grew the standing count into the hundreds, and the server
refused the page whole. Raising `max_connections` is headroom, not
a fix (the gemini recommendation, executed):

- **ONE process-wide pool, capped and shared by every thread.** A
  connection is borrowed per engine read and **returned on the
  engine's own `finally: conn.close()`** — the standing count is
  the *in-flight reads*, never the thread count.
- **The app's whole budget** (read side): `WEBUI_DB_POOL_SIZE`
  (default **10**) connections, **+ 1** while a push/mirror runs
  (its own write connection), **+ 1** momentary at boot. Give the
  server `max_connections` ≥ that plus every other client
  (pgAdmin, psql, the migration runs…).
- **A saturated pool queues, never FATALs**: a reader waits
  (`WEBUI_DB_POOL_WAIT`, default 15s) and, past the budget, gets
  the app's own loud PT-BR error naming the knobs — the ceiling is
  the app's, not the server's.
- One `SET search_path` rides each borrow (skipped when the idle
  handle already carries the schema — the valuation page's
  parallel metric engines reuse the same dfp/itr handles back to
  back).
- A handle that dies mid-borrow (server restart, dropped TCP) is
  **discarded on return, never pooled**; a GC backstop returns
  the one engine that forgets `close()`.
- The JSON mirrors carry a 60s **cooldown** on failure — a down
  server must never tax every portfolio mutation with a connect
  timeout.

```ini
# .env — optional knobs (the defaults fit a 4-8 core home server)
WEBUI_DB_POOL_SIZE=20      # read connections the app may hold ([1.0.0.46] 10 → 20: a saturated proventos-sustentabilidade page answered ExternalPoolExhausted)
WEBUI_DB_POOL_WAIT=15      # seconds a reader waits when they're all busy
# [1.0.0.44] the write side
WEBUI_DB_WRITE_POOL_SIZE=8 # concurrent direct-write sync slots
WEBUI_DB_WRITE_POOL_WAIT=120  # seconds a writer waits when the slots are busy
WEBUI_DB_WRITE=postgres    # default; "file" returns 43's files+push contract
```

[1.0.0.45] **The default `max_connections=100` fits — no server
change needed.** The app's whole standing footprint is the read pool
(10) + the direct-write slots (8, only while syncs run) + 1-2
momentary connects (boot probe, migration): ~20 of 100, the rest is
headroom for psql/pgAdmin/other clients. If you still want more
headroom (several app instances against one server), raise it in the
compose `command` — your `max_connections=300` is harmless, purely
unused headroom now:

```yaml
# docker compose — only if you run SEVERAL app instances
command: >
  postgres -c shared_buffers=2GB -c effective_cache_size=4GB -c
  maintenance_work_mem=512MB -c work_mem=32MB -c max_connections=300
```

## The durable boundary — separate ROLEs (recommended)

[1.0.0.43] The read layer's walls are three deep: the session
`SET default_transaction_read_only = on`, the cursor's refusal of
`SET`/`RESET`/`set_config` mutations, and the CTE/verb guards.
[1.0.0.44] changed the fourth wall's shape: with the sync engines
writing DIRECTLY, the WebUI's `WEBUI_DB_URL` needs write privileges
on its schemas — the read-only-role recipe moved to the
`WEBUI_DB_WRITE=file` contract (where the WebUI itself only ever
reads). For the default direct-write mode, the durable boundary is
TWO roles: a writer for the app, a reader for every other client —

```sql
-- the app's own writer (the WebUI's URL): its schemas only
CREATE ROLE brafin_app WITH LOGIN PASSWORD '…';
GRANT USAGE, CREATE ON SCHEMA public TO brafin_app;
-- (per-file schemas: CREATE on the database lets the app create
--  them as syncs bring new files; scope tighter if you prefer)

-- everyone else reads
CREATE ROLE brafin_read WITH LOGIN PASSWORD '…';
GRANT USAGE ON SCHEMA public, "b3_cotahist", "cvm_dfp" /* every */ TO brafin_read;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO brafin_read;
```

Under `WEBUI_DB_WRITE=file` the 1.0.0.43 recipe still holds: point
`WEBUI_DB_URL` at `brafin_read` and the worst a translator miss
can ever do is a loud `permission denied`.

## What is read externally, what stays on files

| Surface | Mode |
| --- | --- |
| Every WebUI read (pages, APIs, the freshness lines, the preflight 🗄️ rows) | **the server** |
| The sync engines (writing) | **the server** (`WEBUI_DB_WRITE=file`: the files, pushed every verdict) |
| The carteira book (`webui_portfolio.json`) | **the file** (you edit it through the UI; the JSONB copy is a backup) |
| `python -m database.migrate_pg` | reads the files, writes the server (recovery: rebuild any torn schema) |

If a source looks stale under `external` with the default write
target, that is a real sync gap (the server IS the store) — run the
sync again; under `WEBUI_DB_WRITE=file`, run `--refresh`.

## The honest limits (read once)

- **The dialect layer translates the SQL the engines actually
  speak** (placeholders — literal-safe, `strftime`, `rowid`,
  the `date('now')` family, `PRAGMA table_info` — answered from the
  compat table's original DDL, `sqlite_master` via the compat table).
  Anything outside the translated set fails **loudly** (a
  PostgreSQL error naming the query) — never silently-wrong data.
- **Writes refuse TWICE** on the external layer: the cursor's own
  `WriteNotSupported` (CTE-shaped writes included) AND the
  session-level read-only flag PostgreSQL enforces. There is no
  path that would half-write the server while the files own the
  truth.
- **`rowid` → `ctid`** preserves insertion order on a read-only
  import; a VACUUM can reorder ctids after maintenance — a
  re-import restores the fresh order (the freshness reads take the
  newest STAMP row, not the physically last one, so the exposure
  is cosmetic).
- **The embedded-PostgreSQL test rig** (pgserver) runs the whole
  path in CI's full tier — the ubuntu legs: import → verify →
  dual-read through the real query engines (the b3 CamelCase
  family included) → write-refusal (CTE included) → the migration
  idempotence + the freshness divergence — the same guarantees
  your server gets.

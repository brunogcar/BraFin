# PostgreSQL — the external read layer + the migration runbook

> [1.0.0.41] The external READ path is LIVE (§9b's step-4 flip).
> Your probe run was all green — this page is the rest of the way.

## The model in one paragraph

`WEBUI_DB_SOURCE=external` routes every **read** through your
PostgreSQL server; the **syncs keep writing the SQLite files** (they
own the writes); and the server copy is refreshed **by command,
never automatically** (your explicit ask): re-run the migration's
`--refresh` after syncing. The boot pre-checks the server (driver +
connection) and refuses to start with a PT-BR error naming the fix.

## The commands (in order)

```powershell
# 0 · the one-time driver install (the app's only new soft dep)
pip install "psycopg[binary]"

# 1 · probe the server (you already did — all green)
python -m core.pg_probe "postgresql://user:senha@URL:PORT/DB"

# 2 · SEE what the import would create (DDL only, nothing written)
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --dry-run

# 3 · IMPORT everything (one PG schema per data folder: cvm · b3 ·
#     bcb · ddm · anbima; tables keep their names; the two JSON
#     stores become JSONB)
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --json-stores

# 4 · VERIFY — every table counted on both sides, divergences listed
python -m database.migrate_pg "postgresql://user:senha@URL:PORT/DB" --verify

# 5 · FLIP the reads (edit .env, restart run.py)
#     WEBUI_DB_SOURCE=external
#     WEBUI_DB_URL=postgresql://user:senha@URL:PORT/DB
```

## After the flip — the refresh loop

```powershell
# you synced on the Sincronização page (the files moved) — update the copy:
python -m database.migrate_pg --refresh          # reads WEBUI_DB_URL from .env
python -m database.migrate_pg --verify           # always verify after a refresh
```

`--refresh` TRUNCATEs and re-copies each table (idempotent — running
it twice is safe); `--domain ddm` scopes it to one family.

## What is read externally, what stays on files

| Surface | Mode |
| --- | --- |
| Every WebUI read (pages, APIs, the freshness lines, the preflight 🗄️ rows) | **the server** |
| The sync engines (writing) | **the files** |
| The carteira book (`webui_portfolio.json`) | **the file** (you edit it through the UI; the JSONB copy is a backup) |
| `python -m database.migrate_pg` | reads the files, writes the server |

If a source looks stale under `external`, that is the COPY being
stale: run `--refresh` — the freshness lines read the server's
`sync_state` (the imported stamps), so they honestly report the
copy's age.

## The honest limits (read once)

- **The dialect layer translates the SQL the engines actually
  speak** (placeholders, `strftime`, `rowid`, the `date('now')`
  family, `sqlite_master` via a compat table). Anything outside the
  translated set fails **loudly** (a PostgreSQL error naming the
  query) — never silently-wrong data.
- **Writes refuse loudly** on the external layer
  (`WriteNotSupported`): there is no path that would half-write the
  server while the files own the truth.
- **The embedded-PostgreSQL test rig** (pgserver) runs the whole
  path in CI's full tier: import → verify → dual-read through the
  real query engines → write-refusal — the same guarantees your
  server gets.

## The probe (unchanged, still the first stop)

```powershell
python -m core.pg_probe "postgresql://brafin:SENHA@192.168.1.12:5432/brafin"
```

URL shape → TCP → driver → auth → server version → the exact
CREATE/INSERT/SELECT/DROP rights the migration needs. Credentials
masked everywhere.

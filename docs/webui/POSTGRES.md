# PostgreSQL — the migration runbook

> [1.0.0.40] The user is standing up a server
> (`postgresql://brafin:…@192.168.1.12:5432/brafin`). This page is the
> honest map of where the PostgreSQL work stands, what you can verify
> TODAY on your own machine, and exactly what the migration phase
> ships. The DESIGN contract lives in `docs/webui/SPINOFF.md` §9b
> (the decision record: why PostgreSQL won, what `external` refuses
> and why, the freeze/verify/flip shape). This runbook is the
> operator's page — no design is repeated here, only the steps.

## Where things stand

| What | Status |
| --- | --- |
| The DB-source gate (`WEBUI_DB_SOURCE` / `WEBUI_DB_URL`) | **Shipped** (v1.28.14) — `file` works; `external` is recognized, validated, and **refuses to start** (the external read path arrives with the migration phase — a flag that lies is worse than no flag). |
| The URL validator | **Shipped** — unknown values, `external` without a URL, and non-PostgreSQL URLs all fail loud at boot; credentials never echo (`db_url_masked`). |
| The probe (`python -m core.pg_probe <url>`) | **Shipped this round** — tests your server end to end (below). |
| The migration phase (DDL translation, one-shot import, external read paths, dual-read verification) | **Next round** — the shape is §9b's five steps; nothing to run yet. |

## Probe your server today

From the repo root, on the machine that will run BraFin:

```powershell
pip install "psycopg[binary]"          # the driver (none ships as a hard dependency)
python -m core.pg_probe "postgresql://brafin:teclado1@192.168.1.12:5432/brafin"
```

The probe answers, in order:

1. **the URL's shape** (user/host/port/db parsed out — the password is
   masked in every line it prints);
2. **TCP reachability** — a plain socket connect, no driver needed:
   if this fails the server or the firewall is the problem, not BraFin;
3. **the driver** — psycopg v3, psycopg2 or pg8000, whichever you
   installed;
4. **connect + authenticate** with the URL's own credentials;
5. **the exact rights the migration needs**: `CREATE TABLE`,
   `INSERT`, `SELECT`, `DROP TABLE` on a throwaway
   `brafin_probe_<timestamp>` table it cleans up after itself.

Exit code `0` = every leg green (a missing driver alone still exits 0
— the TCP leg answered and the driver is a one-line install).

## Stage the URL now (optional)

You can put the server in `.env` today — it is **validated and
ignored** while `WEBUI_DB_SOURCE=file` (a warning rides the boot and
the preflight panel names it):

```ini
WEBUI_DB_SOURCE=file
WEBUI_DB_URL=postgresql://brafin:teclado1@192.168.1.12:5432/brafin
```

The day the migration phase ships, `WEBUI_DB_SOURCE=external` flips
the read path to that URL — and the gate that refuses today is the
same gate that will refuse to read anything else.

## What the migration phase will do (§9b's five steps, condensed)

1. **DDL per domain** — the 26 SQLite catalogs' `CREATE TABLE`s
   translated (the two JSON stores — `webui_portfolio.json`,
   `webui_settings.json` — become JSONB tables);
2. **a one-shot import** from a checksummed freeze of the SQLite
   slice (pgloader or a small importer — the freeze step is what makes
   the import reproducible);
3. **the engines' external read paths** — per-domain psycopg
   connections behind the same query-engine doors the WebUI reads
   today, with a **dual-read verification** (files vs server, every
   table, before anything switches);
4. **the flip** — `WEBUI_DB_SOURCE=external` stops refusing;
5. backups become `pg_dump` (the compose file ships with the phase).

**Until step 4: `external` refusing to start is the contract, not a
bug** — a silent half-fork (the WebUI reading the files while you
believe the server answers) is exactly the failure the gate exists to
kill.

## The data that will move (the inventory the probe's checklist rides)

The `database/` tree, one schema per domain after the import —
`docs/DATABASES.md` maps every file to its owner module (the
preflight panel's inventory walks the same list live).

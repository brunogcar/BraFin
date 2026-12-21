<- Back to [API Overview](../API.md)

# 🏗️ Architecture

## 🔗 Source Code Reference

| File | Purpose |
|---|---|
| `data_sources/b3/api/__init__.py` | MANIFEST + route — sub-domain hub, 5 modes |
| `data_sources/b3/api/catalog.py` | Schema constants: API base, the 15-table B3_TABLES registry, the routing flags (bdi_only · bdi_preferred · bdi_row_filter · bdi_history · full_snapshot), the unified family predicates ([1.0.0.24]), DB path/connect helpers, dynamic schema creation + migration (ALTER TABLE ADD COLUMN) |
| `data_sources/b3/api/sync_engine.py` | The CSV bulk API (2-step: token → CSV) + the BDI paged→export ladder → one `_upsert_table` landing path → SQLite. The 21-pregão historical backfill; the ingest-side family filter (fail-closed [1.0.0.24]) |
| `data_sources/b3/api/instruments_bdi.py` | [1.0.0.8+] The BDI portal client — the paged route, the export route (GetCompleteTable), `fetch_bdi_catalog` (the max_back-honoring walk), `_fetch_catalog_dated` (the backfill's own ladder) |
| `data_sources/b3/api/query_engine.py` | Query: query(), lookup_ticker(), search_company(), open_positions(), open_positions_history(), forward_positions(), investor_volume(), derivatives_mtm(), derivatives_daily_average() — dynamically discovers columns via PRAGMA table_info |
| `data_sources/b3/api/status_reporter.py` | Status: sync statistics for all B3 tables |

## API Flow (v2.1 — CSV Bulk Download + Hardening; the BDI ladder rides the same landing path)

```
Step 1: GET /api/download/requestname?fileName={tableName}&date={date}
  ↓ (3-attempt retry with 1s/2s backoff)
JSON: {"token": "...", "file": {"name": "...", "extension": ".csv"}}

Step 2: GET /api/download/?token={token}
  ↓ (3-attempt retry with 2s/4s backoff)
Full CSV file (semicolon-separated, ISO-8859-1, 15-52 columns)
  ↓
Parse CSV via csv.reader (not naive split — handles quoted semicolons)
  ↓
Check status: "Final" → proceed | "Parcial" → skip (keep previous)
  ↓
ensure_schema: CREATE TABLE IF NOT EXISTS (all columns)
  OR  ALTER TABLE ADD COLUMN (with name validation: alphanumeric + underscore only)
  ↓
DELETE old rows for this date
COMMIT (close DELETE transaction)
INSERT all rows via executemany
COMMIT
  ↓
Record sync_state
```

## Design Decisions

- **CSV bulk download**: The paginated JSON API (v1.0) was fundamentally limited (4 columns, 2,283 pages, 22-minute sync, server-side throttling). The CSV bulk download returns ALL rows + ALL columns in 1 request (~1-10 seconds). Discovered by gemini + mistral + qwen during the 2026-08-24 multi-LLM code review.
- **2-step token flow**: B3 requires a token (Step 1) before downloading (Step 2). The token is valid for ~5 minutes. CRITICAL: the download URL requires a trailing slash (`/api/download/`).
- **Retry with backoff** [v2.1]: Both HTTP calls (token request + CSV download) have 3-attempt retry with exponential backoff. Handles transient failures + token expiry on large downloads. (Claude 2 review finding.)
- **CSV parser** [v2.1]: Uses `csv.reader` instead of naive `split(";")` to handle potential semicolons inside quoted fields (e.g. company names in the 52-column instruments table). (Claude 1 review finding.)
- **Partial data skip** [v2.1]: B3 marks intraday snapshots as "Parcial" and end-of-day as "Final". If "Parcial", the sync skips and keeps the previous Final data. Prevents partial market-hours data from overwriting complete end-of-day data.
- **Column name sanitization** [v2.1]: Column names from the CSV header are validated (alphanumeric + underscore only) before `ALTER TABLE ADD COLUMN`. Skips invalid names with a warning. (Claude 2 review finding.)
- **Dynamic schema**: Table columns are created from the CSV header on first sync. This makes it resilient to B3 schema changes — no hardcoded column lists.
- **Schema migration**: If upgrading from the old 4-column JSON API schema, `ensure_schema` uses `ALTER TABLE ADD COLUMN` to add the missing columns without losing existing data.
- **One DB per table** (mostly): instruments.db, trades.db, etc. — but the registry's own grain is (database, table): instruments.db carries THREE tables, lending.db FOUR, derivatives_summary.db and extra_catalog.db TWO each. The freshness walk keys every table separately ([1.0.0.11]).
- **Date-based replace**: Each sync deletes old rows for the same date before inserting. Idempotent re-syncs. The full-snapshot tables replace ATOMICALLY (DELETE + INSERT in one transaction — the v2.2.1.2 rule).
- **The BDI ladder** [1.0.0.8+]: the paged route first (capped take — 500/200 rows per page), the portal's own export route when the pages misbehave; an answered-but-empty `values: []` is a DATE signal (the day is not published), only transport failures count toward the two-failure streak.
- **The backfill walk** [1.0.0.20+]: every per-date table carries `bdi_history=21` — a successful landing whose table is short walks the missing business days back (the file FIRST for the CSV family, [1.0.0.23]; the portal for the born-BDI tables), one shared wall-clock budget per walk, a three-silent-days breaker. A user-specified date never backfills.
- **The family filter** [1.0.0.23 → 1.0.0.24]: the flagged catalog-history tables keep only their own families' rows (`catalog.extra_family_keep` / `stock_future_keep` — the SAME predicate the reads ride); a payload that can't be filtered (missing columns) or filters to zero lands NOTHING (fail-closed — the day is preserved, never a silent wipe).
- **ISO-8859-1 encoding**: B3 CSVs use Latin-1 encoding (Portuguese accents). The parser decodes via `resp.content.decode("iso-8859-1")`.
- **Status line detection**: 3 of the 4 CSV-family tables (instruments, trades, after_hours) have a `Status do Arquivo: Final/Parcial` line before the header. Derivatives does NOT. The parser auto-detects this and extracts the status.

## Performance Comparison

| Table | Rows | Columns | Old (JSON) | New (CSV) | Speedup |
|---|---|---|---|---|---|
| derivatives | 45,653 | 17 | 1,331s | ~1.3s | 1,024x |
| instruments | 146,255 | 52 | ~3,600s (est.) | ~10.5s | ~343x |
| trades | 161,855 | 15 | ~2,600s (est.) | ~2.6s | ~1,000x |
| after_hours | 633 | 15 | ~60s | ~0.4s | ~150x |

---

*Last updated: 2026-12-20 (v1.0.0.24 — the 15-table registry, the BDI
ladder + the backfill + the family filter in the same landing path).*

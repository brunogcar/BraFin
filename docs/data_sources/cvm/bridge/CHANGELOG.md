<- Back to [BRIDGE Overview](../BRIDGE.md)

# 🗺️ Changelog

## ✅ Completed

### 📝 Version History

| Version | Date | Summary |
|---------|------|---------|
| **1.0.0.31** | 2026-12-23 | **The reviews-adjudicated round (openai P2-1/2/3/4 + z.ai P3-1/2).** The bulk ok-gate is a REAL strict majority now (``errors * 2 < walked`` — the 1.0.0.30 rule ``errors < len(walked)`` stamped the pass fresh with 1 linked / 818 errors); the marker's detail row carries the counts (walked/linked/errors/skipped_fresh/total). The no_cvm error tail never STAMPS (a failed ticker read fresh-for-24h, hiding a transient outage exactly when a retry was honest) and never WIPES (a forced relink that hit the tail overwrote a linked row with the empty partial). The per-ticker door is AGE-aware (``_stamp_fresh`` shared with the bulk filter — a years-old link re-walks on force=False; a FUTURE stamp reads stale). The bulk universe is the UNION with acoes.db (a ticker added after the first seed walks THIS pass). The per-ticker TTL follows the caller's setting (sync_all(ttl_hours=…); the WebUI hands sync.stale_hours down — a 6h Limite de desatualização means 6h links). Pins: the 1/818 poison marker, the no-wipe/no-stamp tail, the age-aware door, the union, the TTL. |
| **1.0.0.30** | 2026-12-22 | **The incremental walk.** Fresh (<24h) tickers SKIP the bulk pass; the dividends ensure rides force=False (b3.dividends' own per-root cache decides the fetch); the ``__bulk_run__`` marker stamps the PASS (the Sincronização row answers the pass, never the last per-ticker log row — the b3_dividends 1.0.0.10→12 probe, ported). |
| v1.2.1 | 2026-07-23 | **P1 hotfix: CNPJ format mismatch.** DFP/ITR sync stored CNPJ raw (formatted "33.000.167/0001-01") but bridge/resolver use normalized ("33000167000101") — caused every ticker query to return `not_found` from DFP/ITR. Fix: (1) `_bridge.py` resolver now uses `REPLACE(REPLACE(REPLACE(cnpj,'.',''),'/',''),'-','')` in all 4 CNPJ queries to normalize on-the-fly (works with both formats, no re-sync needed). (2) DFP sync_engine + ITR sync_engine now import + use `cnpj_digits()` to normalize CNPJ at ingest time (future re-syncs will be clean). FRE/IPE already used `cnpj_digits()` — unaffected. 2 new tests (formatted CNPJ in dfp.db + direct CNPJ query). 34 total tests. |
| v1.2 | 2026-07-23 | **ISIN fallback + auto-sync-on-demand.** (1) Added `isin_fetcher.py` — downloads B3 ISIN ZIP (confirmed alive: 300k ISIN→CNPJ entries), caches in `database/b3/isin_index.db` (24h TTL). When dividends returns no codeCVM, sync_engine falls back: dividends.db ISIN → ISIN ZIP → CNPJ → CAD by cnpj. New sync_log action `linked_isin`. (2) `_bridge.py` resolver now auto-syncs the bridge when a ticker isn't in bridge.db (`auto_sync=True` default) — first query for any ticker populates it transparently. 5 new tests (3 ISIN fallback + 2 auto-sync). 32 total tests. |
| v1.0 | 2026-07-23 | **Initial implementation.** Replaces legacy `skills/b3/b3_cvm/` (4-source join: instruments.db + B3 ISIN ZIP + CVM CSV + dfp_itr.db). New approach: 2-source chain via dividends per-ticker API (ticker → codeCVM) + CAD (cd_cvm → CNPJ + names). No bulk downloads, no ISIN ZIP, no instruments.db dependency, no mkt_cap. 4 modes: sync (per-ticker or list), status, lookup (ticker/cnpj/cd_cvm), resolve (fuzzy name). `ticker_map` table (11 columns) + `sync_log`. Resolver (`_bridge.py`) updated: `_resolve_via_bridge` returns (cnpj, cd_cvm) with cd_cvm fallback for DFP/ITR empresas. 27 tests (10 sync + 12 query + 5 resolver). |

---

*Last updated: 2026-12-23 (1.0.0.31).*

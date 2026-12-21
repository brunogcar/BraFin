<- Back to [Skills Overview](SKILLS.md)

# 🧠 CVM Skills

Analytical skills that combine CVM + B3 data sources with domain reasoning.

**Key characteristics:**
- **Read-only** — no sync. Skills call data_source query engines directly.
- **Force-sync guard** — every CVM skill declares `required_sources` in `__init__.py`. The `route()` wrapper HEAD-checks CVM's server before EVERY dispatch (see below).
- **Bridge auto-sync** — first ticker query auto-syncs the bridge transparently.
- **Combine multiple sources** — each skill merges data from DFP, ITR, FRE, IPE, B3 dividends, etc.

## 🔄 Force Sync (HEAD Check)

Every CVM skill declares `REQUIRED_SOURCES` in its `__init__.py`. When you call
`route(mode=..., company=...)`, the `route()` wrapper (from `skills/_base/route.py`,
the `make_route()` factory) calls `ensure_fresh(REQUIRED_SOURCES)` (defined in
`skills/_base/sync_guard.py`) BEFORE dispatching to the mode function.

**CVM sources ALWAYS get a HEAD check** against CVM's server — not just a 24h
freshness window. This catches new quarterly filings published within the 24h
window. The 8 CVM sources and their HEAD-check URLs:

| Source | HEAD URL |
|--------|----------|
| `dfp` | `dados.cvm.gov.br/.../DFP/DADOS/dfp_cia_aberta_{year}.zip` |
| `itr` | `dados.cvm.gov.br/.../ITR/DADOS/itr_cia_aberta_{year}.zip` |
| `fca` | `dados.cvm.gov.br/.../FCA/DADOS/fca_cia_aberta_{year}.zip` |
| `fre` | `dados.cvm.gov.br/.../FRE/DADOS/fre_cia_aberta_{year}.zip` |
| `ipe` | `dados.cvm.gov.br/.../IPE/DADOS/ipe_cia_aberta_{year}.zip` |
| `vlmo` | `dados.cvm.gov.br/.../VLMO/DADOS/vlmo_cia_aberta_{year}.zip` |
| `cgvn` | `dados.cvm.gov.br/.../CGVN/DADOS/cgvn_cia_aberta_{year}.zip` |
| `cad` | `dados.cvm.gov.br/.../CAD/DADOS/cad_cia_aberta.csv` |

**How it works** (visible in stderr):
```
  [sync] Checking CVM dfp HEAD...
  [sync] dfp HEAD: up to date (no sync needed)       ← Last-Modified ≤ last sync
  [sync] Checking CVM itr HEAD...
  [sync] itr HEAD: new data available → force-sync   ← Last-Modified > last sync
  [sync] Force-syncing itr (kwargs: {...})...
  [sync] itr done.
```

If the HEAD request fails (network error, timeout), it syncs anyway (safer to
sync than skip). Non-CVM sources in `REQUIRED_SOURCES` (e.g., `cotahist`,
`bridge`) use a 24h freshness window — see [B3.md](B3.md) and
[BCB.md](BCB.md) for those.

**Escape hatches:** `CVM_SKIP_SYNC=1` env var (used in tests) or
`skip_sync=True` kwarg.

**Re-entrancy:** `ensure_fresh()` runs at most once per top-level `route()`
call. If `dashboard()` internally calls `annual()` (which calls `route()`),
the inner call skips the sync check — it's already been done by the outer call.

## 📄 WebUI Rendering

Every CVM skill's `route(mode="dashboard", ...)` returns the dashboard
payload (KPIs + `tabs` of sections) as a dict. In BraFin the rendering side
is the WebUI: the company-page services under `webui/services/empresa/`
import the skill's modes/helpers directly and render the Jinja2 tabs
(`/webui/company/{ticker}/...`). `route()` never writes files — the agent
repo's auto-HTML layer (`html_path` pointing at
`workspace/reports/{company}_{skill}_dashboard.html`, `CVM_SKIP_HTML`)
stayed behind in the spin-off [1.0.0.24].

## 🗄️ Engine Result Cache

Engine `*_at(company, date)` results are cached persistently in
`database/cache/engine_cache.db` (via `data_sources/_cache.py`). This eliminates
redundant engine computation across skills — when valuation computes
`revenue_at("PETR4", "2024-06-30")` and then financials computes the same, the
second call is a cache hit.

**3-layer cache** (in `@engine_cached` decorator, `skills/_base/engine_cache.py`):
1. **In-memory** (ContextVar `engine_cache_scope`) — within one `route()` call
2. **DB cache** (persistent) — cross-skill, cross-process
3. **Real engine fn** — queries DFP/ITR/COTAHIST/SGS

**Invalidation is per-company** via fingerprint:
- DFP/ITR engines: `MAX(versao) + MAX(data_fim_exerc)` for that CNPJ
- COTAHIST engines: `MAX(refdate)` for that ticker
- BCB SGS engines: `MAX(ref_date)` for the series
- FRE engines: `MAX(data_referencia)` for that CNPJ

If CVM publishes a new filing (new `versao` or new period), the fingerprint
changes → cache miss → recompute. This is more precise than the HEAD-check
timestamp (which is per-source, not per-company).

**Escape hatch:** `CVM_SKIP_DB_CACHE=1` env var (set automatically in tests).

See [`data_sources/_cache.py`](../../data_sources/_cache.py) for
the cache architecture details.

## Skills

| Skill | Modes | Data Sources |
|-------|-------|--------------|
| [**financials**](cvm/FINANCIALS.md) | quarterly (default), annual, complete, summary, dashboard | DFP (annual) + ITR (quarterly cumulative) + DVA (proventos) — rapina-style |
| [**shareholders**](cvm/SHAREHOLDERS.md) | shareholders, free_float, equity_structure, summary, dashboard | FRE (named shareholders, free float) + DFP (equity structure in BRL) |
| [**dividends**](cvm/DIVIDENDS.md) | history, annual, payable, announcements, summary, dashboard | B3 (individual events) + DFP DVA (annual totals) + DFP BPP (payable) + IPE (filings) |
| [**valuation**](cvm/VALUATION.md) | ratios, summary, dashboard | b3 price + DFP/ITR TTM financials + FRE shares — P/L, P/VPA, EV, ROIC, Graham Number |
| [**comparison**](cvm/COMPARISON.md) | side_by_side (default), summary, growth, dashboard | Orchestrates financials + valuation + dividends per ticker — multi-ticker compare |
| [**screener**](cvm/SCREENER.md) | sector, compare, dashboard | Orchestrates CAD + bridge + valuation + financials + FCA (listing segment) — sector peers + medians |
| [**insider**](cvm/INSIDER.md) | history, by_role, summary, dashboard | VLMO (insider trading disclosures) — insider buy/sell + sentiment |
| [**governance**](cvm/GOVERNANCE.md) | practices, score, by_chapter, dashboard | CGVN (governance practices) — % adopted, chapter breakdown |

All CVM skills use `core/br_validator` for BRL/date/ticker parsing.

## 📊 WebUI Integration (v1.2)

CVM skills return nested JSON (KPIs + tabs of table/chart sections). In
BraFin the rendering side is the WebUI itself: the company-page services
(`webui/services/empresa/*.py`) and the tools page
(`webui/services/tools/*.py`) import the skill's modes/helpers directly
(no forked numerics) and render the Jinja2 pages
(`/webui/company/{ticker}/financeiro`, `/webui/tools`, ...). Number
formatting (BRL, %) rides the shared spec vocabulary in
`skills/_base/formats.py` — skills emit spec tags, never pre-formatted
strings (the `fmt` Jinja filter honours them).

| Skill | WebUI consumer |
|-------|----------------|
| financials | `webui/services/empresa/financials.py` (Financeiro tab) |
| shareholders | `webui/services/empresa/shareholders.py` |
| dividends | `webui/services/empresa/proventos.py` (Proventos tab) |
| valuation | `webui/services/empresa/valuation.py` (Valuation tab) |
| comparison | `webui/services/tools/comparison.py` (Ferramentas page) |
| screener | `webui/services/tools/screener.py` (Ferramentas page) |
| insider | `webui/services/empresa/insiders.py` (Insiders tab) |
| governance | `webui/services/empresa/governance.py` (Governança tab) |
| historical | `webui/services/empresa/historical.py` (Histórico tab) |
| backtest | `webui/services/tools/backtest.py` (Ferramentas page) |
| calculations | every consumer above (the metric/engines layer) |

## Quick Start

```
# Financial statements + ratios (quarterly default — analyze new releases)
from skills.cvm.financials import route
route(mode="quarterly", company="PETR4")

# Named shareholders
from skills.cvm.shareholders import route as shareholders_skill
shareholders_skill(mode="shareholders", company="PETR4")

# Dividend events + annual totals
from skills.cvm.dividends import route as dividends_skill
dividends_skill(mode="summary", company="PETR4")

# Valuation ratios (P/L, P/VPA, EV, Div Yield)
from skills.cvm.valuation import route as valuation_skill
valuation_skill(mode="ratios", company="PETR4")
```

Ou pelo hub de domínio (`skills/cvm/__init__.py`):

```
from skills.cvm import route as cvm_skills
cvm_skills(sub_domain="financials", mode="quarterly", company="PETR4")
```

## 🔧 Prerequisite Sync Commands

CVM skills are read-only — they need CVM data sources synced first. Run
one-liners from the repo root:

```bash
# CAD (company register — needed for bridge)
python -c "from data_sources.cvm.cad.sync_engine import sync; print(sync())"

# Bridge (ticker → CNPJ → CD_CVM — needed for all CVM skills)
python -c "from data_sources.cvm.bridge.sync_engine import sync; print(sync(ticker='PETR4'))"

# DFP (annual financials — needed for financials, shareholders, dividends, valuation)
python -c "from data_sources.cvm.dfp.sync_engine import sync; print(sync())"

# ITR (quarterly financials — needed for financials quarterly mode)
python -c "from data_sources.cvm.itr.sync_engine import sync; print(sync())"

# FRE (governance + shares — needed for shareholders, valuation)
python -c "from data_sources.cvm.fre.sync_engine import sync; print(sync())"

# IPE (material events — needed for dividends announcements)
python -c "from data_sources.cvm.ipe.sync_engine import sync; print(sync())"
```

See [CVM Data Sources](../data_sources/CVM.md) for per-sub-domain details, and [B3 Data Sources](../data_sources/B3.md) for B3 sync commands (needed by dividends + valuation skills).

## Architecture

```
WebUI (webui/services/empresa + tools — imports direto dos modos/helpers)
  └→ skills/cvm/__init__.py route(sub_domain=..., mode=...)
     └→ skills/cvm/<skill>/__init__.py route(mode)
        │
        ├─ ALL 10 CVM skills now use the modular pattern (financials v1.6, valuation v1.4,
        │    backtest v1.1, comparison v1.5, dividends v1.1, governance v1.1, historical v1.2,
        │    screener v1.4, shareholders v1.1, insider v1.1):
        │    └→ skills/cvm/<skill>/modes/<mode>.py  (auto-discovered via _registry.py)
        │       └→ helpers.py + report.py (+ fetchers.py / metrics.py where needed)
        │          └→ data_source query engines + calculations engines
        │
        └─ (no CVM skills remain on the single-file pattern — all migrated)
```

**All 10 CVM skills** now use the **modular `modes/ + _registry.py` pattern** (auto-discovery via `importlib` on `modes/*.py`, mirroring `skills/cvm/calculations/_registry.py`): `financials` (v1.6), `valuation` (v1.4), `backtest` (v1.1), `comparison` (v1.5), `dividends` (v1.1), `governance` (v1.1), `historical` (v1.2), `screener` (v1.4), `shareholders` (v1.1), `insider` (v1.1). Adding a new mode = drop a file in `modes/` + `@register_mode(...)`; no edits to `__init__.py`. Every CVM skill also has a `dashboard` mode rendered by its WebUI consumer service.

---

*Last updated: 2026-09-15, ported to BraFin em [1.0.0.24] (dispatcher/auto-HTML/report-tool do agent repo removidos; exemplos chamam `route()` direto; consumer = WebUI services). Prior: Phase 3 doc sweep — `_base/` package modules. Prior: v1.8 — screener/shareholders/insider modular splits + dashboard modes.*

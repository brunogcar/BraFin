<- Back to [B3 Skills](../B3.md)

# 📊 INDEX — B3 Index Analytics Skill

The `index` skill combines B3 INDEX (composition + history) + B3 API instruments to produce index analytics: dashboard, comparison, and ticker reverse-lookup.

**Key characteristics:**
- **5 active indices** — IBOV (Ibovespa), SMLL (Small Cap), BDRX (BDRs), IFIX (FIIs), IDIV (Dividendos). 26 catalogued.
- **Three analytical modes** — dashboard (single-index deep dive), compare (side-by-side multi-index), ticker (reverse-lookup: which indices contain a given ticker + weight).
- **Full-composition views (v1.1)** — the dashboard's chart is a doughnut with ALL constituents (was a top-15 bar) and its table lists EVERY row (was capped at 20); numerics are PT-BR ("10,886%", "3.535.764.048") and B3's padded specs collapse ("ON NM"). Rendered in the WebUI as the Mercado/Índices family (v1.14).
- **Modular file structure (v1.0)** — `_registry.py` + `modes/` (3 files: dashboard, compare, ticker) + `helpers.py` + `report.py`. `__init__.py` auto-discovers modes via importlib.
- **Read-only** — no sync. Calls INDEX query engines directly.
- **Sync guard integration (v1.0)** — `__init__.py` declares `REQUIRED_SOURCES = ["index"]` + passes it to `make_route()`. The `route()` wrapper calls `ensure_fresh()` before dispatch — force-syncs `index.db` if older than 24h.

---

## 🚀 Quick Start

```
# Index dashboard (IBOV)
from skills.b3.index import route
route(mode="dashboard", index="IBOV")

# Compare IBOV vs SMLL
route(mode="compare", indices=["IBOV", "SMLL"])

# Which indices does PETR4 belong to?
route(mode="ticker", ticker="PETR4")
```

---

## ⚙️ Configuration

No skill-specific config. Read-only over already-synced data sources:
- `data_sources/b3/index` (index.db — composition + history)
- `data_sources/b3/api` (instruments.db — ticker segment metadata, optional)
- `data_sources/cvm/bridge` (bridge.db — ticker→CNPJ, auto-syncs on ticker query)

---

## 📊 WebUI Rendering

The `index` payload (KPIs + tabs of table/chart sections) is consumed by
the WebUI's Mercado page — `webui/services/mercado/indexes.py` (the
Índices family, `/webui/mercado/indices`) imports the skill's helpers
and modes directly; `webui/services/painel/home.py` reuses
`format_pct` for the Painel's weights. No forked numerics — one
bucketing, one formatting set [1.0.0.24].

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](index/ARCHITECTURE.md) | File map, mode → source mapping, sync guard wiring |
| [API.md](index/API.md) | 3 modes: dashboard, compare, ticker |
| [CHANGELOG.md](index/CHANGELOG.md) | Version history (v1.0) |
| [ROADMAP.md](index/ROADMAP.md) | Backlog + priorities (P2/P3) |
| [INSTRUCTIONS.md](index/INSTRUCTIONS.md) | AI editing rules — what NOT to break |

---

*Last updated: 2026-08-05 (v1.0), ported to BraFin em [1.0.0.24] (rendering = WebUI consumer, não mais o report tool).*

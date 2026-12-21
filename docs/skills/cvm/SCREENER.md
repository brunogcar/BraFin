<- Back to [CVM Skills](../CVM.md)

# 🔍 SCREENER — Sector Screener Skill

The `screener` skill lists companies in a sector and computes sector medians (P/L, ROE, EV/EBITDA) so the user can ask "is SUZB3 cheap vs its sector?".

**Key characteristics:**
- **3 modes** — sector (list peers + medians), compare (is ticker X cheap/expensive vs sector), dashboard (multi-tab composition for the WebUI's Ferramentas page)
- **Modular layout (v1.4)** — split into `_registry.py` + `modes/{sector,compare,dashboard}.py` + `helpers.py` + `report.py`. Auto-discovery via `@register_mode`.
- **Orchestration only** — calls CAD + bridge + valuation internally. No own database, no sync.
- **Best-effort** — companies without a ticker (not in bridge) or with failed valuation are skipped, not fatal.
- **Sorted by P/L** — peers table is sorted cheapest-first so the user sees value opportunities immediately.
- **Sector medians** — P/L, P/VPA, EV/EBITDA, ROE, Div Yield, Market Cap medians computed from peers. [v1.2] Also ROA, Marg. Líquida, Dívida/PL medians (sourced from calculations metrics via valuation.ratios).
- **Calculations integration (v1.2)** — since Phase 2B, `valuation.ratios()` returns `roe` directly (computed by `calculations.metrics.roe_at`). The `_roe_from_ratios()` helper was simplified to `ratios.get("roe")` — no more lucro_liquido/patrimonio_liquido division. Peer dicts + medians + comparison now also include `roa`, `margem_liquida`, `divida_pl` from the calculations metrics surfaced in valuation.ratios.

---

## 🚀 Quick Start

```
# List all companies in "Papel e Celulose" sector + medians
from skills.cvm.screener import route
route(mode="sector", setor="Papel e Celulose")

# Is SUZB3 cheap vs its sector?
route(mode="compare", company="SUZB3")
```

---

## ⚙️ Configuration

No skill-specific config. Requires:
- `data_sources/cvm/cad` synced (CAD — company register + sectors)
- `data_sources/cvm/bridge` synced (ticker ↔ CNPJ ↔ CD_CVM)
- `data_sources/cvm/dfp` + `fre` synced (for valuation.ratios)
- b3 trades/cotahist (price — fetched from the local DBs by valuation)

---

## 📊 WebUI Rendering

No BraFin o payload é consumido pela página **Ferramentas** —
`webui/services/tools/screener.py` importa os modos deste skill direto
(`/webui/tools`): screening setorial com medianas dos pares [1.0.0.24].

See [CVM Skills — WebUI Integration](../CVM.md#-webui-integration-v12).

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](screener/ARCHITECTURE.md) | Data flow, median computation, comparison logic |
| [API.md](screener/API.md) | 3 modes: sector, compare, dashboard |
| [CHANGELOG.md](screener/CHANGELOG.md) | Version history + roadmap |
| [ROADMAP.md](screener/ROADMAP.md) | Backlog + priorities |
| [INSTRUCTIONS.md](screener/INSTRUCTIONS.md) | AI editing rules — what NOT to break |

---

*Last updated: 2026-08-04 (v1.2 — dashboard overhaul with sidebar groups + company header + price chart + freshness footer; see CHANGELOG.md).*

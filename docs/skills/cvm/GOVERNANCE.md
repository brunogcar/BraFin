<- Back to [CVM Skills](../CVM.md)

# ⚖️ GOVERNANCE — Governance Practices Analysis Skill

The `governance` skill analyzes CGVN disclosures — which recommended governance practices companies adopt.

**Key characteristics:**
- **4 modes** — practices (all practices), score (% adopted), by_chapter (grouped by chapter), dashboard (multi-tab overview)
- **Read-only** — calls cgvn.query_engine directly
- **Bridge auto-sync** — first ticker query auto-syncs the bridge
- **Data freshness** — includes data_freshness field
- **Modular layout (v1.1)** — `_registry.py` + `modes/` (4 mode files) + `report.py` auto-discovered via `@register_mode`. Mirrors the `financials`/`valuation`/`comparison`/`backtest`/`dividends` modular pattern.

---

## 🚀 Quick Start

```
from skills.cvm.governance import route
route(mode="score", company="PETR4")
route(mode="practices", company="PETR4")
route(mode="by_chapter", company="PETR4")
route(mode="dashboard", company="PETR4")
```

---

## 📊 WebUI Rendering

No BraFin o payload é consumido pela aba **Governança** da página Empresa —
`webui/services/empresa/governance.py` importa os modos deste skill direto
(`/webui/company/{ticker}/governanca`): práticas, score e por capítulo
[1.0.0.24].

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [CHANGELOG.md](governance/CHANGELOG.md) | Version history |
| [ROADMAP.md](governance/ROADMAP.md) | Backlog + priorities |
| [INSTRUCTIONS.md](governance/INSTRUCTIONS.md) | AI editing rules |

---

*Last updated: 2026-08-04 (v1.2 — dashboard overhaul with sidebar groups + company header + price chart + freshness footer; see CHANGELOG.md).*


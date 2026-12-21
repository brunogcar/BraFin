<- Back to [CVM Skills](../CVM.md)

# 🔍 INSIDER — Insider Trading Analysis Skill

The `insider` skill analyzes VLMO disclosures — when directors, officers, or controlling shareholders buy or sell company securities.

**Key characteristics:**
- **4 modes** — history (recent transactions), by_role (grouped by role), summary (net buy/sell per month + sentiment), dashboard (multi-tab composition for the WebUI's Insiders tab)
- **Modular layout (v1.1)** — split into `_registry.py` + `modes/{history,by_role,summary,dashboard}.py` + `report.py`. Auto-discovery via `@register_mode`.
- **Read-only** — calls vlmo.query_engine directly
- **Bridge auto-sync** — first ticker query auto-syncs the bridge
- **Data freshness** — includes data_freshness field showing last sync timestamps

---

## 🚀 Quick Start

```
# Recent insider transactions
from skills.cvm.insider import route
route(mode="history", company="PETR4")

# By role (directors vs officers vs shareholders)
route(mode="by_role", company="PETR4")

# Monthly net buy/sell + sentiment
route(mode="summary", company="PETR4")
```

---

## ⚙️ Configuration

No skill-specific config. Requires:
- `data_sources/cvm/vlmo` synced (vlmo.db)
- `data_sources/cvm/bridge` synced (auto-syncs on ticker query)

---

## 📊 WebUI Rendering

No BraFin o payload é consumido pela aba **Insiders** da página Empresa —
`webui/services/empresa/insiders.py` importa os modos deste skill direto
(`/webui/company/{ticker}/insiders`): histórico, por papel, sentimento
[1.0.0.24].

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](insider/ARCHITECTURE.md) | Data flow, sentiment computation |
| [API.md](insider/API.md) | 4 modes: history, by_role, summary, dashboard |
| [CHANGELOG.md](insider/CHANGELOG.md) | Version history |
| [ROADMAP.md](insider/ROADMAP.md) | Backlog + priorities |
| [INSTRUCTIONS.md](insider/INSTRUCTIONS.md) | AI editing rules |

---

*Last updated: 2026-08-04 (v1.2 — dashboard overhaul with sidebar groups + company header + price chart + freshness footer; see CHANGELOG.md).*

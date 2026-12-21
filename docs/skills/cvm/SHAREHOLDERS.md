<- Back to [CVM Skills](../CVM.md)

# 👥 SHAREHOLDERS — Shareholder + Equity Structure Skill

The `shareholders` skill combines FRE (named shareholders, free float) + DFP (equity structure in BRL) into a unified shareholder view.

**Key characteristics:**
- **Named shareholders** — FRE `posicao_acionaria` provides individual shareholder names + ownership % (ON/PN/total), controlling status. Not available in DFP.
- **Free float** — FRE `distribuicao_capital` provides circulation % + shareholder counts (PF/PJ/institutional).
- **Equity structure in BRL** — DFP BPP 2.03.* provides total equity + components (capital social, reservas, lucros acumulados, minority interest) over N periods.
- **5 modes** — shareholders, free_float, equity_structure, summary, dashboard.
- **Modular layout (v1.1)** — split into `_registry.py` + `modes/{shareholders,free_float,equity_structure,summary,dashboard}.py` + `report.py`. Auto-discovery via `@register_mode`.
- **Read-only** — no sync. Calls data_source query engines directly.

---

## 🚀 Quick Start

```
# Named shareholders
from skills.cvm.shareholders import route
route(mode="shareholders", company="PETR4")

# Equity structure (5 years)
route(mode="equity_structure", company="PETR4")

# Combined summary
route(mode="summary", company="PETR4")
```

---

## ⚙️ Configuration

No skill-specific config. Read-only over already-synced data sources:
- `data_sources/cvm/fre` (fre.db)
- `data_sources/cvm/dfp` (dfp.db)
- `data_sources/cvm/bridge` (bridge.db — auto-syncs on ticker query)

---

## 📊 WebUI Rendering

No BraFin o payload é consumido pela aba **Acionistas** da página Empresa —
`webui/services/empresa/shareholders.py` importa os modos deste skill direto
(`/webui/company/{ticker}/acionistas`): named shareholders, free float e
estrutura de capital [1.0.0.24].

See [CVM Skills — WebUI Integration](../CVM.md#-webui-integration-v12).

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](shareholders/ARCHITECTURE.md) | Data flow, mode → source mapping, design decisions |
| [API.md](shareholders/API.md) | 5 modes: shareholders, free_float, equity_structure, summary, dashboard |
| [CHANGELOG.md](shareholders/CHANGELOG.md) | Version history (v1.0 → v1.1) |
| [ROADMAP.md](shareholders/ROADMAP.md) | Backlog + priorities |
| [INSTRUCTIONS.md](shareholders/INSTRUCTIONS.md) | AI editing rules — what NOT to break |

---

*Last updated: 2026-08-04 (v1.2 — dashboard overhaul with sidebar groups + company header + price chart + freshness footer; see CHANGELOG.md).*

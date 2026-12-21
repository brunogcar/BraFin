<- Back to [GOVERNANCE Overview](../GOVERNANCE.md)

# 📝 API Reference

## Modes

### `mode="practices"` (default)
All governance practices for the latest filing (recommended vs adopted).

| Param | Type | Default | Description |
|---|---|---|---|
| `company` | `str` | (required) | Ticker, name, or CNPJ |

### `mode="score"`
Governance score: % of practices adopted (Sim), partial (Parcialmente), not adopted (Não).

| Param | Type | Default | Description |
|---|---|---|---|
| `company` | `str` | (required) | Ticker, name, or CNPJ |

Returns: `{status, company, total_practices, adopted_sim, adopted_nao, adopted_parcialmente, score_pct, partial_pct, not_adopted_pct, data_freshness}`

### `mode="by_chapter"`
Practices grouped by chapter (Capitulo) with adoption counts.

| Param | Type | Default | Description |
|---|---|---|---|
| `company` | `str` | (required) | Ticker, name, or CNPJ |

### `mode="dashboard"` (v1.1)
Multi-tab dashboard payload. Consumed by the WebUI's Governança tab (`webui/services/empresa/governance.py`), which renders tabs: Overview (score KPIs) + Practices + By Chapter.

| Param | Type | Default | Description |
|---|---|---|---|
| `company` | `str` | (required) | Ticker, name, or CNPJ |

## Tool Invocation

```python
from skills.cvm.governance import route
route(mode="practices", company="PETR4")
route(mode="score", company="PETR4")
route(mode="by_chapter", company="PETR4")
route(mode="dashboard", company="PETR4")
```

## WebUI Rendering

| Source mode | What the Governança tab renders |
|---|---|
| practices | Practices table (item, chapter, recommended, adopted, explanation) |
| score | KPI strip (score %, adopted, partial, not adopted) + summary table |
| by_chapter | Per-chapter adoption table (total, adopted, partial, not adopted, score %) |
| dashboard (v1.1) | **Multi-tab dashboard** (Overview KPIs + Practices + By Chapter). Thin pass-through of the `governance.dashboard()` tab payload |

---

*Last updated: 2026-07-30 (v2.0 — `skills/_base/` extraction; modes + params + return shapes unchanged). See [ARCHITECTURE.md](ARCHITECTURE.md) for the updated source code reference.*

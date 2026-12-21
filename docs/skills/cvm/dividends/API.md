<- Back to [DIVIDENDS Overview](../DIVIDENDS.md)

# 📖 API Reference — dividends skill

## skills.cvm.dividends.route(...)

### mode="history"

Individual dividend events from B3 (rate, dates, label).

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | yes | B3 ticker (PETR4) |
| limit | int | no | Max events. Default: 50 |

```json
{
  "status": "ok",
  "ticker": "PETR4",
  "count": 2,
  "dividends": [
    {"label": "JCP", "approved_on": "2024-08-15", "rate": 0.35,
     "payment_date": "2024-09-15", "related_to": "2T2024"}
  ]
}
```

### mode="annual"

Annual declared totals from DFP DVA 7.08.04.* per fiscal year.

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | yes | Ticker, name, or CNPJ |
| periods | int | no | Number of fiscal years. Default: 5 |

### mode="payable"

Dividends declared but not yet paid (DFP BPP 2.01.05.02.01).

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | yes | Ticker, name, or CNPJ |
| periods | int | no | Number of fiscal years. Default: 5 |

### mode="announcements"

Official CVM IPE filings related to dividends (keyword "dividendo").

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | no | Company name, CNPJ, or ticker. Empty = all |
| limit | int | no | Max results. Default: 20 |

### mode="summary"

Combined: recent events + annual trend + last payable. Best-effort.

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | yes | Ticker preferred (covers all sources) |

### mode="dashboard" (v1.1)

Multi-tab dashboard payload. Consumed by the WebUI's Proventos tab (`webui/services/empresa/proventos.py`), which renders tabs: Overview (KPIs) + Events + Annual + Payable + Filings.

| Param | Type | Required | Description |
|-------|------|----------|-------------|
| company | str | yes | Ticker preferred (covers all sources) |

---

## Examples

```
from skills.cvm.dividends import route
route(mode="history", company="PETR4")
route(mode="annual", company="PETR4")
route(mode="summary", company="VALE3")
route(mode="dashboard", company="PETR4")
```

---

*Last updated: 2026-07-30 (v2.0 — `skills/_base/` extraction; modes + params + return shapes unchanged). See [ARCHITECTURE.md](ARCHITECTURE.md) for the updated source code reference.*

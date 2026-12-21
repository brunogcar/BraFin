<- Back to [B3 Skills](../B3.md)

# 📊 OPTIONS — B3 Options Analytics Skill

The `options` skill produces a 6-tab options (derivatives) dashboard for any
B3-listed underlying: options chain + put/call ratio + volume by strike +
exercise of calls/puts + implied volatility (Black-Scholes) + open positions
(open interest by strike + position breakdown).

**Key characteristics:**
- **Single mode** — `dashboard` (6-tab deep dive). No `quote` mode (options
  don't have a single "latest" snapshot that's useful standalone).
- **Four data sources** — `data_sources/b3/cotahist` (the
  `cotahist_derivatives` + `cotahist` equities tables in the shared
  `cotahist.db`) + `data_sources/bcb/sgs` (the `sgs.db` Selic rate for the
  IV tab) + `data_sources/b3/api` (`derivatives.db` open positions +
  `instruments.db` option metadata, both populated by the B3 API CSV bulk
  download). No CVM joins, no brapi. Pure derivatives analytics.
- **Shared + dedicated DBs** — derivatives + equities live in the SAME
  `cotahist.db` (populated during the standard COTAHIST sync pass). The IV
  tab also reads the Selic rate from `sgs.db` (BCB SGS series 432). The new
  Posições em Aberto tab (v1.3) reads from `b3/derivatives.db` +
  `b3/instruments.db` (B3 API CSV bulk download). So
  `REQUIRED_SOURCES = ["cotahist", "sgs", "b3-api-derivatives",
  "b3-api-instruments"]` — the sync guard triggers all four.
- **Underlying normalization** — accepts both `"PETR"` (4-letter code) and
  `"PETR4"` (full ticker). Trailing digits are stripped before querying.
- **Option ticker legend** — [v2] 2-column CALLS|PUTS table in the
  Cadeia de Opções tab showing both month-code systems side by side. Call
  month codes A-L (Jan-Dec), Put month codes M-X (Jan-Dec). Strike encoded
  as integer; trailing `5` = half-point (e.g. `215` → R$ 21,50).
- **Black-Scholes IV engine** — [v1.2] Pure-Python `engines.py` (no scipy,
  no numpy). Newton-Raphson + bisection fallback, clamp [0.01, 5.0] vol.
  Risk-free rate = Selic from BCB SGS series 432 ("Meta Selic Copom", % a.a.)
  converted to continuous compounding.
- **Open positions (v1.3)** — new "Posições em Aberto" tab uses the B3 API
  CSV bulk download (`derivatives.db` 17 cols + `instruments.db` 52 cols
  joined on TckrSymb) for open interest by strike (the options "wall"
  chart), CALL vs PUT summary (Coberta/Travada/Descoberta/Total/Titulares/
  Lançadores), and a per-option detail table with strike + expiration +
  days_to_expiration. Also enriches Tab 1 (Cadeia de Opções) with OI /
  Coberta / Descoberta columns from derivatives.db.
- **Accent colors** — Calls = green (`#22c55e`), Puts = red (`#ef4444`),
  P/C reference line at 1.0 = dashed grey (`#9ca3af`).
- **Column alignment** — [v2] R$ + numeric columns in all tables are
  right-aligned with `font-variant-numeric: tabular-nums` so digits line
  up. Text columns stay left-aligned.
- **Graceful degradation** — if the derivatives table is missing or empty,
  the dashboard stays `status=ok` with error sections (so other tabs still
  render). Mirrors the CVM financials + bcb/macro contract.

---

## 🚀 Quick Start

```
# 6-tab dashboard (options chain + P/C ratio + volume by strike + exercise + IV + open positions)
from skills.b3.options import route
route(mode="dashboard", underlying="PETR4")

# Also accepts the 4-letter code directly
route(mode="dashboard", underlying="PETR")
```

No BraFin o payload é consumido pela WebUI — a aba Opções
(`webui/services/opcoes/options.py`) importa os helpers e o modo dashboard
deste skill direto; `route()` não escreve arquivos (a camada auto-HTML do
agent repo ficou de fora do spin-off [1.0.0.24]).

---

## ⚙️ Configuration

Read-only over already-synced data sources:
- `data_sources/b3/cotahist` (`cotahist_derivatives` + `cotahist` equities
  tables in the shared `cotahist.db` — populated during the standard
  COTAHIST sync).
- `data_sources/bcb/sgs` (`sgs.db` — Selic rate from BCB SGS series 432,
  populated during the standard BCB SGS sync).
- `data_sources/b3/api` (`derivatives.db` DerivativesOpenPosition +
  `instruments.db` InstrumentsConsolidated — populated by the B3 API CSV
  bulk download sync_engine).

Sync commands (run once before first use):
```bash
# Cotahist (equities + derivatives in one pass)
python -c "from data_sources.b3.cotahist.sync_engine import sync; print(sync(year=2025))"

# BCB SGS (Selic rate for the IV tab)
python -c "from data_sources.bcb.sgs.sync_engine import sync_series; print(sync_series(432))"

# B3 API CSV bulk download (open positions for the Posições em Aberto tab)
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='derivatives'))"
python -c "from data_sources.b3.api.sync_engine import sync; print(sync(table='instruments'))"
```

Escape hatch (set automatically in tests):
- `CVM_SKIP_SYNC=1` — bypass sync guard (no freshness check, no force-sync)

---

## 📊 WebUI Rendering

The `options` payload is consumed by the WebUI's Opções tab —
`webui/services/opcoes/options.py` imports this skill's helpers and the
dashboard mode directly and renders the Jinja2 tab
(`/webui/company/{ticker}/opcoes`). No forked numerics [1.0.0.24].

---

## 📁 Subfile Directory

| File | Purpose |
|------|---------|
| [ARCHITECTURE.md](options/ARCHITECTURE.md) | File map, data flow, query-engine inventory, design decisions |
| [API.md](options/API.md) | dashboard mode signature + response shape + error responses |
| [CHANGELOG.md](options/CHANGELOG.md) | Version history (v1.0 → v1.3) |
| [INSTRUCTIONS.md](options/INSTRUCTIONS.md) | AI editing rules — what NOT to break, ALWAYS DO |
| [ROADMAP.md](options/ROADMAP.md) | Backlog: futures skill, price-dashboard Opções tab (P1 + P2 done; Posições em Aberto done in v1.3) |

> **Note on `COMPONENT.md`:** this project uses the uppercase skill name
> (`OPTIONS.md`) as the landing page instead of `COMPONENT.md` — see
> `PRICE.md` and `INDEX.md` for the established convention. No
> `COMPONENT.md` is created.

---

*Last updated: 2026-09-08 (v1.3 — Posições em Aberto tab via B3 API CSV + Cadeia de Opções OI/Coberta/Descoberta enrichment), ported to BraFin em [1.0.0.24] (rendering = WebUI Opções tab).*

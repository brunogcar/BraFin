"""core/version.py — [1.0.0.12] THE ONE VERSION STAMP.

[1.0.0.12] the focus-decode round — the ddm-focus outage root-caused
(the header advertised br without a brotli decoder; it now never
advertises a codec the process can't decode, and a binary/undecoded
body classifies and answers by name), the DDM snapshot fallback NEVER
re-writes old data with a fresh ref_date (the honest degraded
verdict: nothing re-written, the poison sync_state row, the
snapshot's own age in the note), the derivatives BDI rescue
registered (OpenPositionsEquities — columns-verified live; the
legacy CSV stays primary), the lending chapter COMPLETE (BTBTrade +
Renewals join lending.db and the 🤝 Empréstimos tab gains the
per-trade and renewal tables), the lending PM completeness contract
(the three-market weighted rule when complete; the resolved TOTAL's
own ratio when not — verified live: the Total IS the sum of the
three), the dividends breaker's shared not-ok counter (an alternating
error/degraded outage trips at 15), the marker-aware freshness probe
reads the newest __bulk_run__ row explicitly, the _ISIN_TICKERS
cache is root-keyed, the MCP stdio reconfigures UTF-8 (Windows
cp1252 pipes), /api/v1/painel is read-only by default (?mark_visit=1
opts in), and h2 + brotli join the packaging dependencies.

[1.0.0.11] the honest-marker round — the dividends freshness marker
stamps ONLY fully-OK runs (a partial/error run's poison row makes the
source read stale and retry), the per-company PETR4 row never marks
its PETR root fresh, the breaker never resets on degraded + walks
with lazy submission (the honest completed/in_flight/not_started
counts), the lending Total row resolves through ONE shared helper on
BOTH surfaces (duplicate Totals collapse; the table shows only the
TOTAL rows with the components-weighted preço médio; the chart's taxa
is the taxa doador (méd.)), the freshness probes key by (database,
table_name) — the lending pair's shared-file lie is dead, the DDM
fetch rides the h2 client + Sec-Fetch headers with the challenge
fingerprints + the 5s/15s/45s backoff + the last-good snapshot, the
sync page carries its own 📋 Fontes / 🩺 Diagnóstico tabs, the alerts
configs gate to the Painel and repaint the widgets live, the rankings'
hidden cards group by category (Ações · ETFs · FIIs · BDRs · Índices),
and the Simular/macro widgets default 2×3,5 / 3×2,5.

[1.0.0.10] the never-ending-bulk round — the dividends universe cut to
the proventos-paying classes (bridge ∪ acoes ∪ BDRX ∪ ETF, the circuit
breaker + the 8s timeout + the incremental skip with the __bulk_run__
marker), the DDM zero-parse retry, the lending Total-row semantics (the
KPIs' double-count died, the chart's Qtd (ações) line is green from
the Total row, the PM is the D+1+Registro weighted average), the
missing extra:lending registration (the 1.0.0.9 pane's 404), the
ticker/extra 🎛️ Opções + 🤝 Empréstimos panes, the KPIs-tickers 2×2,5
default, the próximos-proventos next-data-ex-first sort, and
WEBUI_PORT (.env.example).

The 1.0.0.5→.6 external reviews both caught the drift: BRAFIN_VERSION
lived as a second hard-coded copy in webui/services/public_api.py while
pyproject.toml still carried its own stratum — the next bump could leave
/api/v1/health and the MCP handshake advertising the old number while
the package claims the new one. This module is now the ONE importable
source; pyproject.toml's version field is kept in sync by a test
(tests/webui/test_version_agreement.py pins: core.version.__version__
== public_api.BRAFIN_VERSION == mcp_server's advertised version ==
pyproject's version — the drift is dead).

Import anywhere:  from core.version import __version__
"""
__version__ = "1.0.0.12"

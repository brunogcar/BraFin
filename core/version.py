"""core/version.py — [1.0.0.10] THE ONE VERSION STAMP.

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
__version__ = "1.0.0.10"

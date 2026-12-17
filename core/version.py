"""core/version.py — [1.0.0.9] THE ONE VERSION STAMP.

[1.0.0.9] the reviews round — the dividends identity fix (the ISIN
class-ticker storage), the honest verdicts (the degraded proventos
answer, the BDI malformed-200), the lending completion (BTBLoanBalance
+ the 🤝 Empréstimos company tab with the evolution chart), the CSV 401
rescue (the BDI successors for trades/after-hours), and the MCP's own
seventh tool (emprestimos).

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
__version__ = "1.0.0.9"

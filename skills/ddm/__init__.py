"""skills/ddm/__init__.py -- the DDM domain root.

[1.0.0.27] THE HONEST MAP (the skills round's audit): ddm was the only
domain package WITHOUT an __init__.py -- an implicit namespace package
since the port, while its 7 sub-skills (dividends · fluxo · juros ·
poupanca · acoes · focus · inflation) are imported directly by the
WebUI's mercado services. Unlike skills/b3 and skills/cvm there is no
domain router here: the WebUI never dispatches through a ddm route(),
so this file is a plain package marker + the map (the per-skill
route()/MANIFEST layer each sub-skill owns is the agent-era contract,
exercised by tests/ and documented in docs/skills/ddm/).
"""

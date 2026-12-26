"""data_sources/anbima/__init__.py — the ANBIMA family.

[1.0.0.40] The user's ask (the curvas-de-juros round): "ANBIMA might
be the real source, check and possible add new data_source" — it IS:
DDM's /curvas-de-juros page itself credits "a estrutura a termo de
taxas de juros (ETTJ) divulgada pela ANBIMA", and ANBIMA's own site
serves the ETTJ PUBLICLY (no auth, no WAF — verified live from this
sandbox, HTTP 200):

  POST https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp
  form: escolha=2 · Idioma=PT · Dt_Ref=<dd/mm/yyyy> · saida=csv

  → ISO-8859-1 semicolon CSV: the Nelson-Siegel parameters per curve
    (PREFIXADOS, IPCA) + the vertices table (ETTJ IPCA · ETTJ PREF ·
    Inflação Implícita) + the per-bond fit errors (LTN/NTN-F/NTN-B —
    not stored: not charted, member-grade detail).

This module owns the ONE direct ANBIMA surface the app reads; DDM's
republishing of the same ETTJ stays where it is (the DDM family).
"""

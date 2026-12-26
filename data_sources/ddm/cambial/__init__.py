"""data_sources/ddm/cambial/__init__.py — DDM Fluxo Cambial (foreign
exchange flow).

[1.0.0.40] The user's ask: "https://www.dadosdemercado.com.br/
fluxo-cambial — check tabs on chart Saldo por mês e dólar (Total /
Comercial / Financeiro) also Histórico table (Semana / Mês / Ano)".
Scraped from the /fluxo-cambial page (same DDM family, same
CloudFront discipline). The page's OWN dollar line is chart-only
JavaScript (no table behind it) — the WebUI's dólar line reads the
official BCB PTAX month-end instead (data_sources/bcb/sgs series 1).
"""
from data_sources.ddm.cambial.catalog import cambial_url

__all__ = ["cambial_url"]

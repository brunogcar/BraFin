"""data_sources/ddm/cambial/catalog.py -- Schema + URL for DDM Cambial.

DDM Cambial = the Brazilian foreign-exchange flow (fluxo cambial):
the US$ millions that entered/left the commercial and financial FX
buckets, scraped from dadosdemercado.com.br/fluxo-cambial.

[1.0.0.40] The page's real shape (read live via the fetch service —
the sandbox IP is CloudFront-blocked, the page's own text answered
the inventory):

  1. "Fluxo cambial" summary — ONE table, 5 period rows:
       18/12/2026                      (hoje — the day's flow)
       Semana de 14/12 a 18/12/2026    (the week)
       Dezembro de 2026                (the month so far)
       Ano de 2026                     (the year so far)
       Últimos 12 meses                (trailing 12m)
     Columns: Período | Total | Comercial | Financeiro.
  2-4. "Histórico" — THREE tables behind Semana/Mês/Ano tabs, same
     column shape:
       Semana: "14/12 a 18/12/2026" ranges (~100 rows)
       Mês:    "Dezembro de 2026" full month names (~100 rows, back
               to Setembro de 2016)
       Ano:    "2026" … "2008 (desde 01/09/2008)" (18 rows)

The parser classifies each table by its FIRST data row's own label
SHAPE (a date-range label IS the weekly table; a full month name IS
the monthly one) — no class/id anchors, no tab order assumptions (the
same anchor-free discipline the 1.0.0.39 DDM redesign taught).

Storage: database/ddm/cambial.db (per-subdomain DB, mirrors the
fluxo/juros/poupanca layout). Values normalized to REAL (US$
millions) at the fetcher boundary.
"""

from __future__ import annotations

from data_sources.ddm._base.catalog_base import API_BASE, BaseDDMCatalog

CAMBIAL_URL = f"{API_BASE}/fluxo-cambial"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cambial_observations (
    scope          TEXT NOT NULL,     -- 'semana' | 'mes' | 'ano'
    ref            TEXT NOT NULL,     -- semana: period_start ISO ·
                                     -- mes: YYYY-MM · ano: YYYY
    period_label   TEXT,              -- the page's own label (evidence)
    period_start   TEXT,              -- semana only (ISO)
    period_end     TEXT,              -- semana only (ISO)
    total          REAL,
    comercial      REAL,
    financeiro     REAL,
    synced_at      TEXT,
    PRIMARY KEY (scope, ref)
);

CREATE INDEX IF NOT EXISTS idx_cambial_scope_ref
    ON cambial_observations(scope, ref);

CREATE TABLE IF NOT EXISTS cambial_summary (
    period_key     TEXT PRIMARY KEY,  -- hoje|semana|mes|ano|doze_meses
    period_label   TEXT,
    ref_date       TEXT,              -- the row's own anchor when it
                                      -- carries one ('' for 12m)
    total          REAL,
    comercial      REAL,
    financeiro     REAL,
    synced_at      TEXT
);

CREATE TABLE IF NOT EXISTS sync_state (
    slug          TEXT PRIMARY KEY,    -- always 'cambial'
    last_date     TEXT,                -- the page's "Dados até dd/mm/yyyy"
    synced_at     TEXT,
    row_count     INTEGER
);
"""


class _Catalog(BaseDDMCatalog):
    """Cambial-specific catalog config."""

    DB_FILENAME = "cambial.db"
    SOURCE_NAME = "cambial"
    SCHEMA_SQL = SCHEMA_SQL
    INDEX_CATALOG = {}
    CATALOG_TABLE = ""


db_path = _Catalog.db_path
connect = _Catalog.connect
ensure_schema = _Catalog.ensure_schema


def cambial_url() -> str:
    """Return the canonical Fluxo Cambial URL."""
    return CAMBIAL_URL

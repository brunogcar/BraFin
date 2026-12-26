"""data_sources/anbima/catalog.py -- Schema + URL for the ANBIMA ETTJ.

ETTJ = Estrutura a Termo das Taxas de Juros (the Brazilian sovereign
yield curve), estimated and published daily by ANBIMA. The classic
public endpoint (est-termo/CZ-down.asp — the page behind
"Curvas de Juros" on anbima.com.br) answers a semicolon CSV for the
last ~5 business days.

Storage: database/anbima/ettj.db

  ettj_observations  one row per (ref_date, vertex_days, curve):
                     curve ∈ ('pref', 'ipca', 'implicita'); rate in
                     % a.a. (the CSV's own unit — 13,5294 = 13.5294%)
  ettj_ns_params     one row per (ref_date, curve): the Nelson-Siegel
                     betas + lambdas (the model behind the curve — the
                     "way more data than the table" the DDM page hides)
  sync_state         the family's own stamp (slug='ettj')
"""

from __future__ import annotations

from data_sources._base.catalog import connect as _base_connect
from data_sources._base.catalog import data_dir

# The classic public ETTJ download (the form the "Curvas de Juros" page
# posts to). escolha=2 is REQUIRED — the same POST without it answers
# an EMPTY body (verified live: 24/12 answers 2.9KB, 23/12 answers
# 0 bytes without the field).
ETTJ_URL = "https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ettj_observations (
    ref_date      TEXT NOT NULL,     -- YYYY-MM-DD (the curve's date)
    vertex_days   INTEGER NOT NULL,  -- business days (252/year:
                                     -- 252 = 1 ano, 126 = 6 meses…)
    curve         TEXT NOT NULL,     -- 'pref' | 'ipca' | 'implicita'
    rate          REAL,             -- % a.a. (13.5294 = 13.5294%)
    synced_at     TEXT,
    PRIMARY KEY (ref_date, vertex_days, curve)
);

CREATE INDEX IF NOT EXISTS idx_ettj_date ON ettj_observations(ref_date);
CREATE INDEX IF NOT EXISTS idx_ettj_curve
    ON ettj_observations(curve, ref_date);

CREATE TABLE IF NOT EXISTS ettj_ns_params (
    ref_date      TEXT NOT NULL,
    curve         TEXT NOT NULL,     -- 'pref' | 'ipca'
    beta_1        REAL,
    beta_2        REAL,
    beta_3        REAL,
    beta_4        REAL,
    lambda_1      REAL,
    lambda_2      REAL,
    synced_at     TEXT,
    PRIMARY KEY (ref_date, curve)
);

CREATE TABLE IF NOT EXISTS sync_state (
    slug          TEXT PRIMARY KEY,   -- always 'ettj'
    last_date     TEXT,
    synced_at     TEXT,
    row_count     INTEGER
);
"""


def anbima_data_dir():
    """The ANBIMA data directory (database/anbima/ — created if
    missing; a module-level wrapper because the family's tests
    monkeypatch it directly, the bcb_data_dir precedent)."""
    return data_dir("anbima")


def db_path():
    """Return the path to ettj.db."""
    return anbima_data_dir() / "ettj.db"


def connect(read_only: bool = True):
    """Open ettj.db (read-only URI when read_only=True)."""
    return _base_connect(db_path(), "ANBIMA ETTJ", read_only)


def ensure_schema(conn) -> None:
    """Create the tables if missing (idempotent)."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()

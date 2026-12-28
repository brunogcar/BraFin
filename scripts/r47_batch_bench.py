"""scripts/r47_batch_bench.py — [1.0.0.47] THE BATCHED EVENTS WALK,
measured: the cold painel paid dividends + cotahist-ISIN + DDM per
held ticker per events walk (the user's own log: the 💼 ledger leg
29.5s · 💰 Últimos proventos 22.8s). The batch is ONE round trip per
catalog for the whole set. This bench times both shapes over a REAL
embedded PostgreSQL in external mode, over a seeded dividends +
cotahist + DDM set shaped like a 10-name book.

Usage:  python scripts/r47_batch_bench.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

TICKERS = ["PETR4", "VALE3", "ITUB4", "BBDC4", "BBAS3",
           "ABEV3", "WEGE3", "MGLU3", "HGLG11", "SMAL11"]


def _seed(root: Path) -> None:
    cvm = root / "cvm"
    cvm.mkdir(parents=True, exist_ok=True)
    b3 = root / "b3"
    b3.mkdir(parents=True, exist_ok=True)
    ddm = root / "ddm"
    ddm.mkdir(parents=True, exist_ok=True)

    c = sqlite3.connect(b3 / "dividends.db")
    c.executescript(
        "CREATE TABLE cash_dividends (ticker TEXT, label TEXT, "
        "isin_code TEXT, approved_on TEXT, last_date_prior TEXT, "
        "rate TEXT, related_to TEXT, payment_date TEXT, remarks TEXT);"
        "CREATE INDEX ix_cd ON cash_dividends(ticker);")
    rows = []
    for i, tk in enumerate(TICKERS):
        isin = f"BRTICKER{i:02d}ACNPR4"
        for y in range(2010, 2027):
            for m in (3, 6, 9, 12):
                rows.append((tk, "DIVIDENDO", isin,
                             f"{y}-02-1{m % 10}", f"{y}-02-15",
                             "1.00", "", f"{y}-03-15", ""))
    c.executemany("INSERT INTO cash_dividends VALUES (?,?,?,?,?,?,?,"
                  "?,?)", rows)
    c.commit()
    c.close()

    c = sqlite3.connect(b3 / "cotahist.db")
    c.executescript(
        "CREATE TABLE cotahist (symbol TEXT, isin TEXT, refdate TEXT, "
        "close REAL);"
        "CREATE INDEX ix_cot_sym ON cotahist(symbol);")
    rows = []
    for i, tk in enumerate(TICKERS):
        isin = f"BRTICKER{i:02d}ACNPR4"
        for d in range(2000):
            rows.append((tk, isin, f"2019-01-0{1 + d % 9}", 10.0 + d))
    c.executemany("INSERT INTO cotahist VALUES (?,?,?,?)", rows)
    c.commit()
    c.close()

    c = sqlite3.connect(ddm / "dividends.db")
    c.executescript(
        "CREATE TABLE dividends (ticker TEXT, tipo TEXT, value REAL, "
        "record_date TEXT, ex_date TEXT, payment_date TEXT, "
        "PRIMARY KEY (ticker, record_date, tipo));")
    rows = [(tk, "Dividendo", 1.0, f"2026-06-0{1 + i % 9}",
             f"2026-06-1{i % 9}", "2026-06-30")
            for i, tk in enumerate(TICKERS)]
    c.executemany("INSERT INTO dividends VALUES (?,?,?,?,?,?)", rows)
    c.commit()
    c.close()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="r47_bench_"))
    _seed(tmp)
    pgserver = __import__("pgserver")
    pg = pgserver.get_server(tmp / "pg")
    url = pg.get_uri()
    os.environ.update({
        "WEBUI_DATA_ROOT": str(tmp),
        "WEBUI_DB_SOURCE": "external",
        "WEBUI_DB_URL": url,
        "CVM_SKIP_SYNC": "1",
    })
    import subprocess
    rc = subprocess.run(
        [sys.executable, "-m", "database.migrate_pg", url],
        capture_output=True, text=True,
        env={**os.environ, "WEBUI_DB_SOURCE": ""},
        cwd=str(REPO)).returncode
    if rc != 0:
        print("MIGRATION FAILED")
        return 1

    # ── the walk, timed: per-ticker (the 46 shape) vs batch ────────
    from skills.cvm.calculations.engines.dividends import (
        build_canonical_events, build_canonical_events_many)
    from webui.services.empresa.proventos import ProventosService

    # the SINGLE walk, N times (the 46 painel shape)
    t0 = time.perf_counter()
    single = {}
    for tk in TICKERS:
        single[tk] = build_canonical_events(tk)
    t_single = time.perf_counter() - t0

    from skills.cvm.calculations.engines import dividends as eng
    eng._ISIN_CACHE.clear()

    # the BATCH walk, once (the 47 shape)
    t0 = time.perf_counter()
    many = build_canonical_events_many(TICKERS)
    t_batch = time.perf_counter() - t0

    same = all(many.get(tk) == single.get(tk) for tk in TICKERS)
    svc = ProventosService()
    t0 = time.perf_counter()
    warm = svc.events_for_many(TICKERS, offline=True,
                               with_prices=False)
    t_svc_warm = time.perf_counter() - t0
    t0 = time.perf_counter()
    svc2 = ProventosService()
    cold2 = svc2.events_for_many(TICKERS, offline=True,
                                 with_prices=False)
    t_svc_cold2 = time.perf_counter() - t0

    n_events = sum(len(v) for v in many.values())
    print(f"tickers: {len(TICKERS)} · events: {n_events}")
    print(f"per-ticker walk (46 shape): {t_single*1000:.0f} ms "
          f"({t_single/len(TICKERS)*1000:.0f} ms/ticker)")
    print(f"batch walk (47 shape):      {t_batch*1000:.0f} ms")
    print(f"speedup: {t_single/max(t_batch,1e-9):.1f}×")
    print(f"events_for_many (cache warm): {t_svc_warm*1000:.1f} ms")
    print(f"events_for_many (2nd svc, cache shared): "
          f"{t_svc_cold2*1000:.1f} ms")
    print("batch == per-ticker answers:", same)
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""scripts/r47_valuation_probe.py — [1.0.0.47] THE PGMN3 VALUATION
PROBE: run the ratios mode over the SAME seeded DFP/ITR data in file
mode and over a REAL embedded PostgreSQL in external mode, then diff
every metric key — the user's report is the heatmap's Margens +
Solvência·Renda boxes blank on PGMN3 while Múltiplos and Rentabilidade
answer, so the question is whether the external read layer answers a
DIFFERENT metric set than file mode over identical data (a translation
bug) or the same one (a data shape on the user's server).

Usage:  python scripts/r47_valuation_probe.py [--child <mode> <root>]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def _child(mode: str, root: str) -> int:
    os.environ["WEBUI_DATA_ROOT"] = root
    os.environ["CVM_SKIP_SYNC"] = "1"
    if mode == "file":
        os.environ.pop("WEBUI_DB_SOURCE", None)
    else:
        os.environ["WEBUI_DB_SOURCE"] = "external"
    root_p = Path(root)
    if mode == "file":
        from tests.skills.cvm.financials.conftest import (
            _make_dfp_db, _make_itr_db)
        cvm = root_p / "cvm"
        cvm.mkdir(parents=True, exist_ok=True)
        _make_dfp_db(cvm)
        _make_itr_db(cvm)
    import skills.cvm.calculations.snapshot as snap_mod
    _fake = {
        "price": 10.0, "price_date": "2024-06-30",
        "price_source": "probe", "shares": 1_000_000,
        "total_shares": 1_000_000, "market_cap": 10_000_000.0,
        "enterprise_value": 10_000_000.0, "unit_ticker": False,
    }
    snap_mod.resolve_snapshot = lambda tk: dict(_fake)
    from skills.cvm.valuation.modes import ratios as ratios_mod
    ratios_mod.resolve_snapshot = snap_mod.resolve_snapshot
    out = ratios_mod.ratios("PETR4", offline=True)
    print(json.dumps({k: v for k, v in (out.get("ratios") or {}).items()
                      if isinstance(v, (int, float, str, type(None)))}))
    return 0


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="r47_probe_"))

    def _run(mode: str, url: str = "") -> dict:
        env = dict(os.environ)
        env["WEBUI_DATA_ROOT"] = str(tmp)
        env["CVM_SKIP_SYNC"] = "1"
        env.pop("WEBUI_DB_SOURCE", None)
        if mode == "external":
            env["WEBUI_DB_SOURCE"] = "external"
            env["WEBUI_DB_URL"] = url
        r = subprocess.run(
            [sys.executable, str(Path(__file__)), "--child", mode,
             str(tmp)],
            capture_output=True, text=True, env=env, cwd=str(REPO))
        for line in (r.stderr or "").splitlines():
            if "[valuation] engine" in line:
                print("  |", line[:150])
        try:
            return json.loads(
                (r.stdout or "").strip().splitlines()[-1])
        except Exception:
            print("  | CHILD FAILED:",
                  (r.stdout or "")[-300:], (r.stderr or "")[-300:])
            return {}

    # 1 · file mode over the seed
    print("── file mode ──")
    r_file = _run("file")

    # 2 · migrate the same files to an embedded PostgreSQL
    pgserver = __import__("pgserver")
    pg = pgserver.get_server(tmp / "pg")
    url = pg.get_uri()
    env = dict(os.environ)
    env["WEBUI_DATA_ROOT"] = str(tmp)
    env.pop("WEBUI_DB_SOURCE", None)
    rc = subprocess.run(
        [sys.executable, "-m", "database.migrate_pg", url],
        capture_output=True, text=True, env=env, cwd=str(REPO)
    ).returncode
    if rc != 0:
        print("MIGRATION FAILED rc=", rc)
        return 1

    # 3 · external mode over the migrated copy
    print("── external mode (real embedded PostgreSQL) ──")
    r_ext = _run("external", url)

    # 4 · diff the metric keys the heatmap reads
    KEYS = ["p_l", "p_vpa", "ev_ebitda", "roe", "roa", "roic",
            "net_margin", "gross_margin", "ebitda_margin",
            "debt_equity", "current_ratio", "dividend_yield"]
    bad = 0
    print(f"{'metric':<18}{'file':>16}{'external':>16}")
    for k in KEYS:
        a, b = r_file.get(k), r_ext.get(k)
        flag = ""
        if (a is None) != (b is None):
            flag = "  <-- DIVERGENT"
            bad += 1
        av = f"{a:.4f}" if isinstance(a, (int, float)) else a
        bv = f"{b:.4f}" if isinstance(b, (int, float)) else b
        print(f"{k:<18}{str(av):>16}{str(bv):>16}{flag}")
    print()
    print("DIVERGENT METRICS:", bad)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "--child":
        raise SystemExit(_child(sys.argv[2], sys.argv[3]))
    raise SystemExit(main())

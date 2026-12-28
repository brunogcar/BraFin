"""scripts/r47_pgnx_probe.py — [1.0.0.47] THE COMPANY VALUATION
DIAGNOSTIC (the user's PGMN3 report: the heatmap's Margens and
Solvência · Renda boxes blank while Múltiplos and Rentabilidade
answer). Runs the REAL ratios mode for ONE ticker against YOUR data
root (external mode included — set WEBUI_DB_SOURCE/WEBUI_DB_URL in
.env or the environment) and answers, per engine input:

  · the value the engine answered (or None),
  · which heatmap metrics it feeds,
  · the DATA-SHAPE verdict (the probe over identical data proved the
    external layer answers byte-identical metrics — a None here is a
    missing account ROW in the years the TTM derivation reads, never
    a removed feature).

Usage:
  python scripts/r47_pgnx_probe.py PGMN3
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

FEEDS = {
    "lucro": "P/L · ROE · ROA · Margem Líquida · Earnings Yield",
    "receita": "Margem Líquida · Margem EBITDA",
    "ebit": "EV/EBITDA · Margem EBITDA",
    "da": "EV/EBITDA · Margem EBITDA",
    "pl": "P/VPA · ROE · D/E",
    "debt": "D/E (Dívida/PL)",
    "cash": "EV (valor da firma)",
    "ativo_total": "ROA · P/Ativo",
    "shares": "market cap · per-share rows",
    "dpa": "Dividend Yield · DPA",
    "fco": "P/FCO · FCO per-share",
    "fci": "P/FCI",
}


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    ticker = sys.argv[1].strip().upper()
    os.environ.setdefault("CVM_SKIP_SYNC", "1")
    from skills.cvm.valuation.modes.ratios import ratios
    out = ratios(ticker, offline=True)
    r = out.get("ratios") or {}
    if out.get("status") != "ok":
        print("status:", out.get("status"), "·", out.get("error"))
        return 1
    print(f"── {ticker} · ratios mode over the CURRENT data root "
          f"(mode: {os.environ.get('WEBUI_DB_SOURCE', 'file')}) ──")
    print()
    print(f"{'input':<14}{'value':>22}   feeds")
    for k, label in FEEDS.items():
        v = r.get(k)
        if k in ("lucro", "receita", "ebit", "pl", "debt", "cash",
                 "ativo_total"):
            v = r.get(k)
        txt = (f"{v:,.0f}" if isinstance(v, (int, float))
               else ("—" if v is None else str(v)))
        print(f"{k:<14}{txt:>22}   {label}")
    print()
    heat = {
        "P/L": "p_l", "P/VPA": "p_vpa", "EV/EBITDA": "ev_ebitda",
        "ROE": "roe", "ROA": "roa", "ROIC": "roic",
        "Margem Líquida": "net_margin", "Margem Bruta": "gross_margin",
        "Margem EBITDA": "ebitda_margin", "D/E": "debt_equity",
        "Liquidez Corrente": "current_ratio",
        "Dividend Yield": "dividend_yield",
    }
    print("── the four heatmap boxes ──")
    groups = {"Múltiplos": ("P/L", "P/VPA", "EV/EBITDA"),
              "Rentabilidade": ("ROE", "ROA", "ROIC"),
              "Margens": ("Margem Líquida", "Margem Bruta",
                          "Margem EBITDA"),
              "Solvência · Renda": ("D/E", "Liquidez Corrente",
                                    "Dividend Yield")}
    for g, keys in groups.items():
        cells = []
        for label in keys:
            v = r.get(heat[label])
            cells.append(f"{label}: "
                         + ("—" if v is None else f"{v:.4f}"))
        print(f"{g:<18}{cells[0]}")
        for c in cells[1:]:
            print(f"{'':<18}{c}")
    print()
    print("LEITURA: um '—' acima significa que AS LINHAS DA CONTA que "
          "a métrica lê (o DFP do ano anterior + o ITR do ano, por "
          "conta — ex.: receita = DRE 3.01) não estão no servidor "
          "para essa empresa — a camada externa responde métricas "
          "idênticas sobre dados idênticos (comprovado em "
          "scripts/r47_valuation_probe.py). Sincronize o DFP/ITR dos "
          "anos que a derivação TTM lê (a Sincronização → DFP/ITR "
          "com os anos, ou Forçar reprocessar) e a caixa preenche.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

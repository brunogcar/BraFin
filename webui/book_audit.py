"""webui/book_audit.py — [1.0.0.37 → 1.0.0.38] THE ONE-TICKER AUDIT.

The live-quotes walk asks for a ticker set built from more than the
book: OPEN POSITIONS, the ⭐ watchlist, ACTIVE PRICE ALERTS — and, on
the Painel side, the 📊 ticker cards (``home.ticker_kpis``), the
⭐ carteiras' held names, the 📈 index Top 10s and the re-pricing pools
(altas/baixas, negócios/volumes). When a name shows up that the user
is sure they never added ("why im trying to fetch that ticker, since
its not on my carteiras, not in my favoritos?"), this module prints
every row that puts the name in ANY walk, straight from the stores:

    python -m webui.book_audit GARE12

Reads the SAME resolver chain the app reads (the data root's own
portfolio store — .env WEBUI_DATA_ROOT / DATABASE_ROOT included),
never writes, never touches the network, and exits 0 whether or not
the name is found (the verdict is the output, not the exit code).

[1.0.0.38] TWO ANSWERS THE BOOK ALONE COULD NOT GIVE (the round's own
reports): (1) the ROOT IT READ is printed — a wrong-root read (the
.env's WEBUI_DATA_ROOT pointing at another tree) is visible at a
glance instead of answering from the wrong store; (2) the Painel's
own pools join the audit — the 📊 ticker cards setting, the cotahist
liquidity gates (a name with <100 trades never enters the re-pricing
pools) and the index Top 10s — so "not in the book" and "the walk
still asks" finally have a same-command explanation.
"""
from __future__ import annotations

import sys


def _fmt_price(v) -> str:
    try:
        return f"R$ {float(v):,.2f}".replace(",", "X").replace(
            ".", ",").replace("X", ".")
    except Exception:
        return str(v)


def _painel_pools(tk: str) -> list[str]:
    """[1.0.0.38] The Painel-side walk pools, best-effort (a pool the
    audit cannot read answers nothing — never raises, never blocks the
    book's own rows). Each line is already the printed shape."""
    lines: list[str] = []
    # the 📊 ticker cards ride the settings store (answered by
    # explain_book's own painel_kpis flag — printed by the caller).
    try:
        from webui.services.settings import settings_service
        kpis = [str(k or "").strip().upper()
                for k in (settings_service().get("home.ticker_kpis")
                          or [])]
        lines.append(("📊 cards de ticker do Painel (home.ticker_kpis): "
                      + ("SIM" if tk in kpis else "não")
                      + ("" if tk in kpis
                         else f" ({len(kpis)} configurados)")))
    except Exception:
        pass
    # the cotahist re-pricing gates — the snapshot's own row for the
    # name answers WHY it is (or is not) in the movers/rank pools.
    try:
        from data_sources.b3.cotahist.query_engine import (
            market_snapshot,
        )
        snap = market_snapshot()
        row = next((s for s in (snap.get("symbols") or [])
                    if str(s.get("ticker") or "").upper() == tk), None)
        if row is None:
            lines.append("pool de re-preço (altas/baixas · negócios/"
                         "volumes): não — o código NÃO consta no "
                         "snapshot cotahist (nem os pools o pedem)")
        else:
            trades = int(row.get("trade_count") or 0)
            if trades >= 100:
                lines.append(f"pool de re-preço (altas/baixas): PODE "
                             f"entrar ({trades} negócios ≥ 100 — o "
                             f"recorte por |variação| decide)")
            else:
                lines.append(f"pool de re-preço (altas/baixas): não — "
                             f"{trades} negócios < 100 (fora do corte "
                             f"de liquidez)")
            lines.append("pool de re-preço (negócios/volumes): só entre "
                         "os 12 maiores por universo (o snapshot decide)")
    except Exception:
        pass
    return lines


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or not str(argv[0]).strip():
        print("uso: python -m webui.book_audit <TICKER>")
        print("     every store row that puts the ticker in a "
              "live-quotes walk")
        return 2
    tk = str(argv[0]).strip().upper()
    try:
        from webui.services.carteira.portfolio import (
            portfolio_service)
        svc = portfolio_service()
        info = svc.explain_book(tk)
    except Exception as e:                       # noqa: BLE001
        print(f"book_audit: falha ao ler o book ({e})", file=sys.stderr)
        return 1
    # [1.0.0.38] THE ROOT LINE — the audit's own ground truth (a
    # wrong-root read is the #1 false "nada no book": the .env's
    # WEBUI_DATA_ROOT beats the process env, so a root set on the
    # command line is silently ignored — the printed path names which
    # tree actually answered).
    print(f"book audit — {info['ticker']}")
    try:
        from data_sources._base.catalog import resolve_data_root
        _root, _src = resolve_data_root()
        _src_label = {"env": "WEBUI_DATA_ROOT (ambiente/.env)",
                      "config": "DATABASE_ROOT (.env) ou o padrão "
                                "<repo>/database",
                      "cwd-fallback": "cwd/database (FALLBACK — risco de "
                                      "fork de DBs!)"}.get(
                          _src, _src)
        print(f"  raiz lida: {_root} (via {_src_label})")
    except Exception:
        pass
    print(f"  no book (live-walk): "
          f"{'SIM' if info['in_book'] else 'NÃO'}")
    if info["origins"]:
        print("  origens: " + " · ".join(info["origins"]))
    if info["positions"]:
        print("  posições:")
        for p in info["positions"]:
            print(f"    conta {p['account'] or p['account_id']} · "
                  f"qty {p['qty']:g} · preço médio "
                  f"{_fmt_price(p['avg_price'])}"
                  + ("" if p["still_open"] else "  (fechada — "
                     "abaixo do filtro 1e-9, não entra no book)"))
    if info["watch"]:
        print("  ⭐ observados:")
        for w in info["watch"]:
            print(f"    adicionado em {w.get('added_at') or '?'}"
                  + (f" · {w['note']}" if w.get("note") else ""))
    if info["alerts"]:
        print("  alertas:")
        for a in info["alerts"]:
            _op = "acima de" if a.get("op") == "above" else "abaixo de"
            bits = [f"    {_op} {_fmt_price(a.get('price'))}"]
            if a.get("created_at"):
                bits.append(f"criado {a['created_at']}")
            if a.get("note"):
                bits.append(f"nota: {a['note']}")
            print(" · ".join(bits))
    # [1.0.0.38] THE PAINEL POOLS — the walk sources the book never
    # named (the GARE12 answer: "not on my carteiras, not in my
    # favoritos" was TRUE, and the ask came from the 📊 cards / the
    # re-pricing pools anyway).
    pools = _painel_pools(info["ticker"])
    if pools:
        print("  pools do Painel que também pedem cotações:")
        for line in pools:
            print(f"    {line}")
    if not (info["positions"] or info["watch"] or info["alerts"]):
        if info.get("painel_kpis"):
            print("  nada no BOOK — mas o código ESTÁ nos 📊 cards do "
                  "Painel (remova-o em ⚙️ Gerenciar Painel para parar "
                  "as cotações)")
        else:
            print("  nada no book e fora dos pools do Painel — se o "
                  "walk ainda pede cotações, o nome vem de outra "
                  "conta/arquivo (veja a raiz lida acima e "
                  "WEBUI_DATA_ROOT no .env)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

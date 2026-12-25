"""webui/book_audit.py — [1.0.0.37] THE ONE-TICKER BOOK AUDIT (the
user's GARE12 follow-up: "it was never on my watch list or in my
positions, thats why i said odd").

The live-quotes walk asks for a ticker set built from OPEN POSITIONS,
the ⭐ watchlist and ACTIVE PRICE ALERTS — and when a name shows up
that the user is sure they never added, the half-hour origin echo
names the FAMILY ("está no book via: alerta ativo") but not the ROW
(WHICH alert? created when? at what price?). This module prints every
row that puts the name in the book, straight from the store:

    python -m webui.book_audit GARE12

Reads the SAME resolver chain the app reads (the data root's own
portfolio store — .env WEBUI_DATA_ROOT / DATABASE_ROOT included),
never writes, never touches the network, and exits 0 whether or not
the name is in the book (the verdict is the output, not the exit
code).
"""
from __future__ import annotations

import sys


def _fmt_price(v) -> str:
    try:
        return f"R$ {float(v):,.2f}".replace(",", "X").replace(
            ".", ",").replace("X", ".")
    except Exception:
        return str(v)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or not str(argv[0]).strip():
        print("uso: python -m webui.book_audit <TICKER>")
        print("     every store row that puts the ticker in the "
              "live-quotes book")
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
    print(f"book audit — {info['ticker']}")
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
    if not (info["positions"] or info["watch"] or info["alerts"]):
        print("  nada no book para este código — se o walk ainda "
              "pede cotações, o nome vem de outra conta/arquivo "
              "(veja WEBUI_DATA_ROOT no .env)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

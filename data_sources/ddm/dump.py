"""data_sources/ddm/dump.py -- [1.0.0.39] THE ONE-COMMAND EVIDENCE
PAGE (``python -m data_sources.ddm.dump``).

The user's own machine is the only ground truth the DDM parsers have
(the sandbox's IP is WAF-blocked; the reviews' sandboxes too). When a
sync answers "A página foi baixada porém o parser respondeu 0
observações", this command fetches every problem page FRESH, parses it
with the REAL parsers, prints the verdict table, and dumps every page
to ``<data_root>/ddm_dumps/`` — the folder you zip and paste back when
the next layout change needs pinning.

    python -m data_sources.ddm.dump

Reads the same resolver chain the app reads (WEBUI_DATA_ROOT /
DATABASE_ROOT / the default), never writes to the databases, exits 0
whatever the parsers answer (the report is the output, not the exit
code). Each line answers: the page, its size, the transport (HTTP/2?
compression?), how many observations the CURRENT parser reads, and
the dump file it wrote.
"""
from __future__ import annotations

import sys


def _safe_stdio() -> None:
    """[1.0.0.39] The same CP1252 discipline book_audit rides — a
    stock Windows console must never kill the report over a glyph."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")   # type: ignore[attr-defined]
        except Exception:
            pass


def _count_obs(parsed) -> int:
    """Observations in a parser's answer: a list counts its rows; a
    matrix dict counts its non-empty cells (the juros/poupanca
    pipeline's own grain)."""
    if isinstance(parsed, list):
        return len(parsed)
    if isinstance(parsed, dict):
        matrix = parsed.get("matrix") or {}
        return sum(1 for row in matrix.values()
                   for v in (row or {}).values() if v is not None)
    return -1


def main() -> int:
    _safe_stdio()
    from data_sources.ddm._base.dump import dump_page
    from data_sources.ddm.inflation.fetcher import (
        clear_cache as clear_inflation, fetch_index_page,
        parse_historical_table,
    )
    from data_sources.ddm.juros.fetcher import (
        clear_cache as clear_juros, parse_matrix_only,
    )
    from data_sources.ddm.poupanca.fetcher import (
        clear_cache as clear_poupanca,
        fetch_poupanca_page,
    )
    from data_sources.ddm.poupanca.fetcher import (
        parse_matrix_only as parse_matrix_only_poupanca,
    )
    from data_sources.ddm.fluxo.fetcher import (
        clear_cache as clear_fluxo, fetch_fluxo_page, parse_fluxo_table,
    )
    from data_sources.ddm.focus.fetcher import (
        clear_cache as clear_focus, fetch_focus_page, parse_focus_tables,
    )

    # [1.0.0.39] the root line — the same ground-truth book_audit
    # prints (a dump written to the WRONG tree is the #1 false lead).
    try:
        from data_sources._base.catalog import resolve_data_root
        root, src = resolve_data_root()
        print(f"raiz lida: {root} (via {src})")
    except Exception as e:
        print(f"raiz lida: ? ({e})")

    # the juros/poupanca parse pipelines are module-private composites
    # (parse_matrix_only + flatten); their column reads through the
    # shared matrix reader — the historical-row shape inflation rides.
    jobs: list[tuple[str, object, object]] = [
        (f"indices/igp-m", lambda: fetch_index_page("igp-m", force=True),
         parse_historical_table),
        (f"indices/ipca", lambda: fetch_index_page("ipca", force=True),
         parse_historical_table),
        (f"indices/inpc", lambda: fetch_index_page("inpc", force=True),
         parse_historical_table),
        (f"indices/selic", lambda: fetch_index_page("selic", force=True),
         parse_matrix_only),
        (f"indices/meta-selic",
         lambda: fetch_index_page("meta-selic", force=True),
         parse_matrix_only),
        (f"indices/cdi", lambda: fetch_index_page("cdi", force=True),
         parse_matrix_only),
        # [1.0.0.40] deepseek P3-6: the poupanca row rides poupanca's
        # OWN fetcher (the same URL/headers inflation's parameterized
        # call would hit — f"{API_BASE}/indices/poupanca" — but the
        # job now reads like the source it names; a future poupanca
        # URL move lands here for free).
        (f"indices/poupanca",
         lambda: fetch_poupanca_page("poupanca", force=True),
         parse_matrix_only_poupanca),
        ("boletim-focus", lambda: fetch_focus_page(force=True),
         parse_focus_tables),
        ("fluxo", lambda: fetch_fluxo_page(force=True),
         parse_fluxo_table),
    ]
    for clear in (clear_inflation, clear_juros, clear_poupanca,
                  clear_fluxo, clear_focus):
        clear()

    print()
    failures = 0
    for label, fetch, parse in jobs:
        page = fetch()
        if page.get("status") != "ok":
            failures += 1
            print(f"{label:22s} FALHOU NA BUSCA — "
                  f"{str(page.get('error', '?'))[:120]}")
            continue
        html = page.get("html", "") or ""
        try:
            n = _count_obs(parse(html))
        except Exception as e:
            n = -1
            print(f"{label:22s} parse ERRO — {str(e)[:120]}")
        transport = (f"{page.get('http_version', '?')}/"
                     f"{page.get('content_encoding', 'sem compressão')}")
        reason = (f"rows={n if n >= 0 else 'erro'} · {len(html)} chars · "
                  f"dump do comando manual")
        path = dump_page(label.replace("/", "_"), html, reason)
        ok = isinstance(n, int) and n > 0
        if not ok:
            failures += 1
        print(f"{label:22s} {'OK ' if ok else 'ZERO'} "
              f"{n if n >= 0 else '?':>6} obs · {len(html):>7} chars · "
              f"{transport}"
              + (f" · dump: {path}" if path else " · dump: desligado"))
    print()
    print(("tudo OK — os dumps de prova estão em <raiz>/ddm_dumps/"
           if failures == 0 else
           f"{failures} página(s) com problema — os dumps estão em "
           "<raiz>/ddm_dumps/ (envie a pasta inteira junto com o "
           "relatório quando um layout novo precisar de pin)."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

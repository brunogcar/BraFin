"""data_sources/anbima/fetcher.py -- HTTP fetcher + CSV parser for
the ANBIMA ETTJ.

The endpoint is a classic-ASP form POST (the page's own "Download"
button):

    POST https://www.anbima.com.br/informacoes/est-termo/CZ-down.asp
    escolha=2 · Idioma=PT · Dt_Ref=<dd/mm/yyyy> · saida=csv

Answered shape (ISO-8859-1, `;` separator, PT-BR comma decimals,
CRLF — verified live 24/12/2026, 2.9KB):

    24/12/2026;Beta 1;Beta 2;Beta 3;Beta 4;Lambda 1;Lambda 2
    PREFIXADOS;0,126…;1,17E-02;-2,84E-02;5,71E-02;0,714;0,240
    IPCA;0,07…;-7,48E-02;…
    <blank>
    ETTJ Inflação Implícita (IPCA)
    Vertices;ETTJ IPCA;ETTJ PREF;Inflação Implícita
    126;3,6079;13,5294;9,5760
    252;5,4960;13,4122;7,5037
    …
    <blank + the per-bond fit errors (LTN/NTN-F/NTN-B — not stored)>

The business-day ladder: today answers EMPTY until ANBIMA publishes
(the service carries ~5 business days); the fetch walks back one
business day at a time (max 7) until a non-empty body — a Monday sync
lands Friday's curve when the weekend page is not up yet.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx

from data_sources.anbima.catalog import ETTJ_URL

_TIMEOUT = httpx.Timeout(20.0)
_MAX_LADDER = 7        # business-day walk-back attempts


def _br_number(s: str) -> float | None:
    """PT-BR comma decimal, dot thousands, scientific notation
    ('1,17E-02' → 0.0117) — the CSV's own shapes.

    [1.0.0.41] deepseek P3-1: a DOT-MANTISSA scientific form
    ('1.2E-03' — not the observed comma form, but another ANBIMA
    export uses it) used to have its dot stripped BEFORE the float
    parse ('12E-03' = 0.012, 10× high). The E-form parses its
    mantissa directly now."""
    if s is None:
        return None
    s = s.strip()
    if not s or s in ("--", "-"):
        return None
    if "e" in s.lower():
        # scientific: the mantissa carries a comma decimal only
        # (a dot mantissa never survives the thousands strip anyway)
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _prev_business_day(d: date) -> date:
    d = d - timedelta(days=1)
    while d.weekday() >= 5:            # Sat/Sun
        d = d - timedelta(days=1)
    return d


def fetch_ettj_csv(ref: date | None = None) -> dict:
    """POST the download form for one reference date (ladder back to
    the last PUBLISHED business day when the date answers empty).

    Returns {"status": "ok", "csv": <str>, "ref_date": "YYYY-MM-DD"}
    or {"status": "error", "error": <str>}.

    [1.0.0.41] deepseek P2-4 + z.ai P3-4: the anchor is the BRASÍLIA
    day (the codebase's own one-clock rule — a UTC host flips the day
    at 21:00–03:00 BRT and asks for "tomorrow", an empty ladder hop).
    """
    if ref is None:
        try:
            from data_sources.b3._br_date import br_today
            ref = date.fromisoformat(br_today())
        except Exception:
            ref = date.today()
    cur = ref
    last_err = ""
    for _ in range(_MAX_LADDER):
        body = {
            "escolha": "2", "Idioma": "PT",
            "Dt_Ref": cur.strftime("%d/%m/%Y"), "saida": "csv",
        }
        try:
            r = httpx.post(ETTJ_URL, data=body, timeout=_TIMEOUT,
                           headers={
                               "User-Agent": (
                                   "Mozilla/5.0 (Windows NT 10.0; "
                                   "Win64; x64) AppleWebKit/537.36 "
                                   "(KHTML, like Gecko) "
                                   "Chrome/127.0.0.0 Safari/537.36"),
                               "Content-Type":
                                   "application/x-www-form-urlencoded",
                           })
        except httpx.HTTPError as e:
            return {"status": "error",
                    "error": f"ETTJ POST falhou: {e}"}
        if r.status_code != 200:
            return {"status": "error",
                    "error": f"ETTJ HTTP {r.status_code}"}
        text = r.content.decode("iso-8859-1", errors="replace")
        if text.strip():
            return {"status": "ok", "csv": text,
                    "ref_date": cur.strftime("%Y-%m-%d")}
        # an empty 200 = not published for this date — walk back one
        # business day (the endpoint's own availability window)
        last_err = cur.strftime("%d/%m/%Y")
        cur = _prev_business_day(cur)
    return {"status": "error",
            "error": ("Nenhum ETTJ publicado nos últimos "
                      f"{_MAX_LADDER} dias úteis (última tentativa: "
                      f"{last_err})")}


def parse_ettj_csv(csv: str, ref_date: str) -> dict:
    """Parse the ETTJ CSV.

    Returns {"observations": [{"ref_date", "vertex_days", "curve",
    "rate"}…], "ns_params": [{"ref_date", "curve", "beta_1"…"lambda_2"}…]}.
    """
    out: dict = {"observations": [], "ns_params": []}
    if not csv or not ref_date:
        return out
    lines = [ln.strip() for ln in csv.replace("\r\n", "\n").split("\n")]

    # Pass 2 — the vertices tables (two sections; see below).
    _in_circular = False

    def _cells(line: str) -> list[str]:
        return [c.strip() for c in line.split(";")]

    # Pass 1 — the Nelson-Siegel rows: "<curve label>;<b1>;…;<l2>"
    # directly under the dated header.
    for ln in lines:
        cells = _cells(ln)
        if len(cells) != 7:
            continue
        label = cells[0].strip().upper()
        if label not in ("PREFIXADOS", "IPCA"):
            continue
        nums = [_br_number(c) for c in cells[1:]]
        if any(v is None for v in nums):
            continue
        row = {"ref_date": ref_date,
               "curve": "pref" if label == "PREFIXADOS" else "ipca",
               "beta_1": nums[0], "beta_2": nums[1], "beta_3": nums[2],
               "beta_4": nums[3], "lambda_1": nums[4], "lambda_2": nums[5]}
        out["ns_params"].append(row)

    # Pass 2 — the vertices tables. TWO sections:
    #   "Vertices;ETTJ IPCA;ETTJ PREF;Inflação Implícita" → the
    #     main table (126..8316 days; from ~2520 on only IPCA is
    #     published — the other cells are empty and skip);
    #   "Vertices;Taxa (%a.a.)" under "PREFIXADOS (CIRCULAR 3.361)"
    #     → the pref curve again at the short vertices 21/42/63/…
    #     (same values at the shared vertices — INSERT OR REPLACE
    #     merges cleanly).
    # Vertex days carry PT-BR thousands: "1.008" is 1008 days,
    # "8.316" is 8316 (33 years) — the dots strip before the digit
    # check.
    in_vertices = ""           # '' | 'main' | 'circular'
    for ln in lines:
        cells = _cells(ln)
        if not cells or not cells[0]:
            in_vertices = ""
            continue
        head = cells[0].strip().lower()
        days_raw = head.replace(".", "")
        if head == "vertices":
            # [1.0.0.41] deepseek P3-2 + z.ai P2-1: the circular flag
            # is CONSUMED by the header it classifies — the old flag
            # was sticky for the rest of the parse, so a reordered or
            # repeated layout classified every later Vertices table
            # as circular (its IPCA column stored as curve=pref).
            in_vertices = ("circular" if _in_circular else "main")
            _in_circular = False
            continue
        if not in_vertices:
            if "circular" in head and "prefix" in head:
                _in_circular = True
            continue
        if not days_raw.isdigit():
            # the section ended (bond-error tables follow).
            # [1.0.0.42] z.ai's P2-1 (RAN on 41): a
            # `PREFIXADOS (CIRCULAR …)` heading can land DIRECTLY
            # after a main-table row (no blank line — the layout
            # churn the state machine exists for) — the
            # section-ending branch must ARM the flag too, or the
            # following Vertices header classifies MAIN and the
            # circular table's pref rates land on the IPCA curve
            # (repro'd: ipca@126 = 99.9999 replacing 3.6079, with
            # duplicate keys and pref@21 vanishing).
            if "circular" in head and "prefix" in head:
                _in_circular = True
            in_vertices = ""
            continue
        days = int(days_raw)
        if in_vertices == "circular":
            rate = _br_number(cells[1]) if len(cells) > 1 else None
            if rate is not None:
                out["observations"].append({
                    "ref_date": ref_date, "vertex_days": days,
                    "curve": "pref", "rate": rate,
                    # [1.0.0.40] the MAIN table wins a disagreement —
                    # the sync INSERTs circular rows with OR IGNORE so
                    # they only FILL the short vertices the main table
                    # does not carry (the real file agrees at every
                    # shared vertex; the flag exists so a future
                    # disagreement cannot silently flip the curve).
                    "from_circular": True})
            continue
        vals = cells[1:4]
        while len(vals) < 3:
            vals.append("")
        for curve, raw in zip(("ipca", "pref", "implicita"), vals):
            rate = _br_number(raw)
            if rate is None:
                continue
            out["observations"].append({
                "ref_date": ref_date, "vertex_days": days,
                "curve": curve, "rate": rate})
    return out

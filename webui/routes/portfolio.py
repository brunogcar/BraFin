"""webui/routes/portfolio.py — the Carteira (portfolio) REST surface.

[v1.21] User-owned data (users / accounts / transactions / watchlist) +
the computed views (positions with the PM engine, the Painel overview
widget). The system.py precedent: ONE dedicated router per feature
surface, service singleton below.

Routes (all under /api/webui/portfolio):
  GET    /state                        → users + accounts + watchlist +
                                         ticker metadata (manage UI +
                                         selectors; no computation)
  GET    /directory                    → [fix 1] users → accounts tree
                                         with live KPIs (the Carteira
                                         landing + user pages)
  GET    /positions?scope=all|user:ID|account:ID
                                      → KPI cards + position rows (PM
                                         method) + totals + recent txs
  GET    /overview                     → the Painel widget payload
                                         (watched accounts grouped by
                                         user + watchlist tickers)
  POST   /users                        → create  {name}
  PUT    /users/{id}                   → rename
  DELETE /users/{id}                   → cascade (accounts + txs)
  POST   /accounts                     → create  {user_id, name, broker,
                                                  watch}
  PUT    /accounts/{id}                → update (any field incl. watch)
  DELETE /accounts/{id}                → cascade (txs)
  POST   /txs                          → create  {account_id, ticker,
                                                  type, quantity, price,
                                                  fees?, date, note?}
  PUT    /txs/{id}                     → update (same-user accounts
                                         only; warnings when the edit
                                         leaves shorts open)
  DELETE /txs/{id}                     → delete (PM/lucro recalculated
                                         by the replay; warnings when
                                         the delete leaves shorts open)
  POST   /watchlist                    → add ticker {ticker}
  DELETE /watchlist/{ticker}           → remove ticker
  POST   /tickers/{ticker}/refresh     → re-fetch CVM name/sector

Handler style follows api.py/system.py: GETs are plain `def` (the
positions/overview GETs run the cotahist snapshot — threadpool, never
the event loop); mutations are `async def` (the body must be awaited;
the write itself is a sub-millisecond atomic replace of a tiny JSON —
the put_settings precedent). Validation is all-or-nothing with PT-BR
errors per field ({"_error": summary, "errors": {field: message}}).
"""
from __future__ import annotations

import math
import re
from typing import Annotated

from fastapi import APIRouter, Path, Request
from fastapi.responses import Response, JSONResponse
from starlette.concurrency import run_in_threadpool

from webui.services.carteira.portfolio import portfolio_service
# [v1.22] ONE ticker definition (webui/validators.py) — the local copy
# had drifted into rejecting B3SA3/BDRs, same as api.py's.
from webui.validators import TICKER_PATTERN

router = APIRouter(prefix="/api/webui/portfolio", tags=["webui-portfolio"])

_svc = portfolio_service()

# [v2.0.10] The /price lookup's date guard (the service re-validates the
# ticker against the house B3 pattern).
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Path-param shapes validated at the boundary (the api.py posture —
# garbage never reaches the store or the engines). ANNOTATED types, the
# api.py pattern — a SHARED Path(...) default gets its alias mutated per
# route by FastAPI (the txs route started demanding "user_id"), so the
# plain-default form is off limits here.

# scope: "all" | "user:<10-hex>" | "account:<10-hex>"
_SCOPE_RE = re.compile(r"^(all|user:[a-f0-9]{10}|account:[a-f0-9]{10})$")

Id = Annotated[str, Path(pattern=r"^[a-f0-9]{10}$")]
Ticker = Annotated[str, Path(pattern=TICKER_PATTERN)]


def _bad(body: dict, status_code: int = 400) -> JSONResponse:
    """Validation-failure response (the settings.py error shape).

    [v1.22] The parameter used to be ``status`` while four callers
    passed ``status_code=`` → TypeError → HTTP 500 on every
    delete-not-found (stale tab / double click). The name now matches
    the callers (and JSONResponse itself).
    """
    return JSONResponse(body, status_code=status_code)


async def _json_body(request: Request) -> dict | None:
    # [v1.22 CSRF] request.json() parses ANY content type — a
    # cross-site page can POST text/plain (a CORS-SIMPLE request, no
    # preflight) and still have the body parsed. Demanding
    # application/json forces the preflight, which the localhost-only
    # CORS allow-list rejects. (The app-level CrossSiteGuardMiddleware
    # covers Sec-Fetch-Site/Origin for every router.)
    if "application/json" not in (request.headers.get("content-type")
                                   or "").lower():
        return None
    try:
        body = await request.json()
    except Exception:
        return None
    return body if isinstance(body, dict) else None


# [v1.22.3] THE THREADPOOL RULE (roadmap 8): a mutation handler stays
# async ONLY to await the body — the service call (file I/O under the
# store lock + the replay) runs via run_in_threadpool, so the event
# loop never blocks on a write. The GETs are plain `def` (FastAPI's
# own threadpool) — the posture api.py/system.py already had.


# ── reads ────────────────────────────────────────────────────────────────────

@router.get("/state")
def get_state():
    """Users + accounts + watchlist + ticker metadata — the manage UI."""
    return JSONResponse(_svc.state())


@router.get("/directory")
def get_directory():
    """[v1.21 fix 1] Users → accounts tree with live KPIs.

    Powers the Carteira landing page (user cards) and the user page
    (account cards). Per-USER sums only — never across users.
    """
    return JSONResponse(_svc.directory())


@router.get("/positions")
def get_positions(scope: str = "all"):
    """PM positions + KPIs + totals + recent transactions for a scope."""
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    return JSONResponse(_svc.positions(scope))


# ── [1.0.0.54] THE POSIÇÕES EXPORT — 💾 XLSX / HTML ────────────────────────
# The user's ask ("💾 Exportar a tabela … add export to xslx; add export as
# html; to export exclude the 🔍✅❌"): the export rides the SAME
# positions() payload the table renders (one source of truth — the
# numbers can never drift), the client passes ITS visible column list
# (the 🧱 catalog's keys — the actions column 🔍✅❌ is not a column of
# the catalog and never rides), and the RAW twins answer as REAL
# numbers (the formatted *_br strings stay display-only — an Excel
# text-paste would kill the user's own sums).
#   fmt=xlsx → an openpyxl workbook (numbers + per-column formats,
#              a Total row, the scope + date in the header)
#   fmt=html → a self-contained styled table (opens anywhere, no
#              assets, the theme's own colors inline)
_POS_EXPORT_COLS: dict[str, tuple[str, str, str]] = {
    # key → (header, raw-key, number-format) — the client catalog's
    # own titles/order mirror; the formats are Excel's own (the
    # locale paints the separators).
    "ticker":        ("Ticker", "ticker", "text"),
    "name":          ("Nome", "name", "text"),
    "sector":        ("Setor", "sector", "text"),
    "qty":           ("Qtd", "raw_qty", "#,##0.####"),
    "pm":            ("PM", "pm_raw", "#,##0.0000"),
    "pm_adj":        ("PM Ajustado", "pm_adj_raw", "#,##0.0000"),
    "covered":       ("Custo Coberto", "covered", "0.0%"),
    "price":         ("Valor Hoje", "price_raw", "#,##0.0000"),
    "cost":          ("Total Original", "cost_raw", "#,##0.00"),
    "value":         ("Total Hoje", "value_raw", "#,##0.00"),
    "profit":        ("Lucro $", "profit_raw", "#,##0.00"),
    "profit_pct":    ("Lucro %", "profit_pct_raw", "0.00%"),
    "div12":         ("Div. (12m)", "div12", "#,##0.00"),
    "div12_pct":     ("Div. (12m) %", "div12_pct", "0.00%"),
    "div_total":     ("Div. (Total)", "div_total", "#,##0.00"),
    "div_total_pct": ("Div. (Total) %", "div_total_pct", "0.00%"),
    "yoc12":         ("YOC 12m", "yoc_12m", "0.00%"),
    "peso":          ("Peso", "peso", "0.0%"),
}
_POS_EXPORT_DEFAULT = ["ticker", "name", "sector", "qty", "pm", "cost",
                       "price", "value", "profit", "profit_pct", "div12",
                       "div12_pct", "peso"]
_POS_EXPORT_TOTALS: dict[str, str] = {
    # [1.0.0.55] THE USER'S OWN FOOT RULE, EXPORTED — the Total row
    # carries the SAME columns the table's foot owns (Qtd · PM
    # composite · Total Original · Total Hoje · Lucro $ · Div. (12m)
    # · Div. (Total)), each total UNDER ITS OWN column; a per-share
    # price or a % column never owns a total (the sum would lie).
    "qty": "qty_raw",
    "pm": "pm_raw",
    "cost": "cost_raw",
    "value": "value_raw",
    "profit": "profit_raw",
    "div12": "div12_raw",
    "div_total": "div_total_raw",
}
# [1.0.0.55] THE TABLE'S OWN GREEN/RED MIRROR (the user's ask:
# "exporting isnt seting font colors like on the table for the
# columns i set with positive green and negative red"): the SIGNED
# family (Lucro $ · Lucro % · Div. % · YOC — signedHtml / the %
# branch of valNumHtml) wears +green/−red; the plain money family
# (PM · Total Original · Total Hoje · Div.) paints only NEGATIVES
# red; Nome/Setor/Qtd never carry a color (the table's own rule).
_POS_EXPORT_SIGNED = {"profit", "profit_pct", "div12_pct",
                      "div_total_pct", "yoc12"}
_POS_EXPORT_MONEY = {"pm", "pm_adj", "price", "cost", "value",
                     "div12", "div_total"}
_POS_GREEN, _POS_RED = "1A7F37", "CF222E"   # the light theme's own


def _pos_export_color(k: str, v) -> str | None:
    """The 💾 export's font color for one cell — the table's own
    sign rule (see ``_POS_EXPORT_SIGNED`` above); None = the
    workbook/table default."""
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v == 0:
        return None
    if k in _POS_EXPORT_SIGNED:
        return _POS_GREEN if v > 0 else _POS_RED
    if k in _POS_EXPORT_MONEY:
        return _POS_RED if v < 0 else None
    return None


def _pos_export_num_ptbr(v: float, fmt: str) -> str:
    """[1.0.0.55] The standalone HTML's own pt-BR read — the column's
    own number format decides (a percent column ×100 + "%"; the
    per-share 4-decimals; the qty integer-first rule). The 54 HTML
    branch pushed every float through one generic ``.2f``, so a
    ``profit_pct_raw`` of 0.125 read "0,1250" where the table reads
    "12,50%" (openai's P2) — the export mirrors the screen now."""
    if fmt.endswith("%"):
        return (f"{v * 100:,.2f}".replace(",", "@")
                .replace(".", ",").replace("@", ".") + "%")
    if fmt == "#,##0.####":
        dec = 0 if abs(v - round(v)) < 0.005 else 4
        return (f"{v:,.{dec}f}".replace(",", "@")
                .replace(".", ",").replace("@", "."))
    dec = 4 if fmt == "#,##0.0000" else 2
    return (f"{v:,.{dec}f}".replace(",", "@")
            .replace(".", ",").replace("@", "."))


@router.get("/positions/export")
def get_positions_export(scope: str = "all", cols: str = "",
                         fmt: str = "xlsx"):
    """[1.0.0.54] The 💾 export — xlsx (openpyxl, real numbers) or a
    self-contained HTML table, over the SAME payload the table
    renders. ``cols`` is the client's visible list (the 🧱 catalog's
    keys, comma-separated); unknown keys drop, repeats de-dupe, an
    empty list falls to the default order. The actions column
    (🔍✅❌) never rides — it is not a column of the catalog.
    [1.0.0.55] ``fmt`` is VALIDATED (the 54 shape served XLSX bytes
    under an .html filename for any other value — openai's P3), the
    HTML escapes every text cell (its P2), percent columns render as
    percentages, the Total row owns the user's own foot columns, and
    both formats paint the sign colors the table wears (green
    positive / red negative on the signed columns)."""
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    if fmt not in ("xlsx", "html"):
        return JSONResponse(
            {"_error": "Formato inválido — use xlsx ou html."},
            status_code=400)
    keys = [k.strip() for k in (cols or "").split(",") if k.strip()]
    keys = [k for k in keys if k in _POS_EXPORT_COLS]
    # [1.0.0.55] z.ai's F1 — de-dupe (``?cols=ticker,ticker,qty``
    # exported the Ticker column twice; the client's own store got
    # the same discipline in 54, the URL surface did not)
    keys = list(dict.fromkeys(keys))
    if not keys:
        keys = list(_POS_EXPORT_DEFAULT)
    data = _svc.positions(scope)
    # [1.0.0.55] a service-level error answers as the error, never
    # as a header + empty Total row (z.ai's F4)
    if data.get("_error"):
        return JSONResponse({"_error": data["_error"]}, status_code=503)
    rows = data.get("positions") or []
    totals = data.get("totals") or {}
    # the header label — the page's own pretty scope label (the 54
    # shape printed the raw hex id: "Usuário a1b2c3d4e5")
    label = data.get("scope_label") or scope
    for prefix, pretty in (("user:", "Usuário "), ("account:", "Conta ")):
        if scope.startswith(prefix) and label == scope:
            label = pretty + scope[len(prefix):]

    # [1.0.0.60] openai's P3 + z.ai's P3-6 — ONE CLOCK: the export's
    # filename/stamp reads Brasília like the service (a UTC host in
    # the Brasília evening used to stamp tomorrow's date).
    from webui.services.carteira.portfolio import _br_today
    stamp = _br_today().strftime("%Y-%m-%d")
    fname = f"posicoes-{stamp}." + fmt

    if fmt == "html":
        from html import escape as _he

        def _td(v, k):
            if v is None:
                return "<td>—</td>"
            cellfmt = _POS_EXPORT_COLS[k][2]
            if cellfmt == "text":
                # [1.0.0.55] ESCAPED (openai's P2 — a name carrying
                # markup rode straight into the downloaded document)
                return f"<td>{_he(str(v))}</td>"
            color = _pos_export_color(k, v)
            style = f' style="color:#{color}"' if color else ""
            return (f'<td class="num"{style}>'
                    f"{_pos_export_num_ptbr(float(v), cellfmt)}</td>")
        ths = "".join(f"<th>{_he(_POS_EXPORT_COLS[k][0])}</th>"
                      for k in keys)
        trs = "".join(
            "<tr>" + "".join(
                _td(r.get(_POS_EXPORT_COLS[k][1]), k) for k in keys)
            + "</tr>" for r in rows)
        # the Total row — each total UNDER ITS OWN column; the label
        # rides the first column that owns NO total (a reordered list
        # can put a total column first). When EVERY visible column is
        # a total (label_i == −1 — the 🧱 popover can build that),
        # the label prefixes the FIRST total cell — the 54 client
        # foot's own rule (openai's P2: the 54 export lost the label
        # entirely here).
        label_i = next((i for i, k in enumerate(keys)
                        if k not in _POS_EXPORT_TOTALS), -1)
        tot_tds = []
        for i, k in enumerate(keys):
            if k in _POS_EXPORT_TOTALS:
                v = totals.get(_POS_EXPORT_TOTALS[k])
                if v is None:
                    tot_tds.append("<td>—</td>")
                    continue
                color = _pos_export_color(k, v)
                style = f' style="color:#{color}"' if color else ""
                prefix = ("Total: " if i == 0 and label_i == -1 else "")
                tot_tds.append(
                    f'<td class="num"{style}>{prefix}'
                    + _pos_export_num_ptbr(float(v),
                                           _POS_EXPORT_COLS[k][2])
                    + "</td>")
            else:
                tot_tds.append("<td>Total</td>" if i == label_i
                               else "<td></td>")
        html = (
            "<!DOCTYPE html><html lang=\"pt-BR\"><head><meta charset="
            "\"utf-8\"><title>Posições — BraFin</title><style>"
            "body{font:14px system-ui,sans-serif;margin:24px;"
            "background:#f6f7f9;color:#1c2430}"
            "h1{font-size:18px;margin:0 0 2px}"
            ".sub{color:#5b6675;font-size:12px;margin-bottom:14px}"
            "table{border-collapse:collapse;background:#fff;"
            "box-shadow:0 1px 3px rgba(0,0,0,.12)}"
            "th,td{padding:6px 12px;border-bottom:1px solid #e4e8ee;"
            "text-align:left;white-space:nowrap}"
            "th{background:#eef1f5;font-size:12px}"
            "td.num,th.num{text-align:right;font-variant-numeric:"
            "tabular-nums}"
            "tbody tr:nth-child(even){background:#f2f5f9}"
            "tfoot td{font-weight:700;background:#e4e9f2;"
            "font-size:15px;border-top:2px solid #c9d3e3}"
            "</style></head><body>"
            f"<h1>Posições</h1>"
            f"<div class=\"sub\">{_he(label)} · gerado em {stamp} · "
            "BraFin</div>"
            f"<table><thead><tr>{ths}</tr></thead>"
            f"<tbody>{trs}</tbody>"
            f"<tfoot><tr>{''.join(tot_tds)}"
            "</tr></tfoot></table></body></html>")
        return Response(
            content=html, media_type="text/html; charset=utf-8",
            headers={"Content-Disposition":
                     f'attachment; filename="{fname}"'})

    # fmt == xlsx (the default)
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = "Posições"
    head_font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="EEF1F5")
    ws.append([f"Posições — {label} — gerado em {stamp}"])
    ws["A1"].font = Font(bold=True, size=13)
    # [1.0.0.56] the =-neutralizer's own belt (the label is USER
    # data — an account name; the title f-string prefixes "Posições"
    # today, but the guard is one line and the shape stays closed
    # whatever the prefix becomes)
    if ws["A1"].data_type == "f":
        ws["A1"].data_type = "s"
    ws.append([])
    ws.append([_POS_EXPORT_COLS[k][0] for k in keys])
    for cell in ws[ws.max_row]:
        cell.font = head_font
        cell.fill = head_fill
    for r in rows:
        out = []
        for k in keys:
            v = r.get(_POS_EXPORT_COLS[k][1])
            out.append(None if v is None else
                       (str(v) if _POS_EXPORT_COLS[k][2] == "text"
                        else float(v)))
        ws.append(out)
        # [1.0.0.55] THE SIGN COLORS — the same green/red the table
        # wears (see _pos_export_color), applied per cell so the
        # workbook matches the screen
        for i, k in enumerate(keys, start=1):
            cell = ws.cell(row=ws.max_row, column=i)
            # [1.0.0.56] THE =-NEUTRALIZER (three reviews converged —
            # the 55 round closed the HTML sibling, the XLSX path rode
            # raw): openpyxl auto-detects an =-leading string as a
            # LIVE FORMULA cell (demonstrated through the real route:
            # a cadastro name '=1+1' answered data_type 'f' — the
            # workbook carries an executable cell and shows the
            # evaluated result, not the name). A text-format column's
            # cell always types as a string now — the value rides as
            # the visible text it is. (The + - @ prefixes never
            # auto-detect in openpyxl — verified 3.1.5; only the
            # =-leading shape does.)
            if (_POS_EXPORT_COLS[k][2] == "text"
                    and cell.data_type == "f"):
                cell.data_type = "s"
            col = _pos_export_color(k, cell.value)
            if col:
                cell.font = Font(color=col)
    # the Total row — only the columns that own one; the label rides
    # the first column that owns NO total (a reordered list can put
    # a total column first — the foot's own rule)
    label_i = next((i for i, k in enumerate(keys)
                    if k not in _POS_EXPORT_TOTALS), -1)
    tot_row: list = []
    for i, k in enumerate(keys):
        if k in _POS_EXPORT_TOTALS:
            v = totals.get(_POS_EXPORT_TOTALS[k])
            tot_row.append(None if v is None else float(v))
        else:
            tot_row.append("Total" if i == label_i else None)
    filter_last = ws.max_row          # the last DATA row
    if label_i == -1:
        # [1.0.0.55] every visible column is a total — a separate
        # bold label ROW names the strip (the numbers keep their own
        # cells, so Excel's own sums stay alive; the 54 shape shipped
        # a filled, bolded, anonymous numbers row)
        ws.append(["Total"] + [None] * (len(keys) - 1))
        for cell in ws[ws.max_row]:
            cell.font = head_font
            cell.fill = PatternFill("solid", fgColor="F2F4F7")
    ws.append(tot_row)
    for cell in ws[ws.max_row]:
        col = None
        if cell.column <= len(keys):
            col = _pos_export_color(keys[cell.column - 1], cell.value)
        cell.font = (Font(bold=True, color=col) if col
                     else Font(bold=True))
        cell.fill = PatternFill("solid", fgColor="F2F4F7")
    # the per-column formats + widths + freeze
    from openpyxl.utils import get_column_letter
    for i, k in enumerate(keys, start=1):
        fmt = _POS_EXPORT_COLS[k][2]
        letter = get_column_letter(i)
        ws.column_dimensions[letter].width = max(
            9, len(_POS_EXPORT_COLS[k][0]) + 4)
        if fmt == "text":
            ws.column_dimensions[letter].width = max(
                12, len(_POS_EXPORT_COLS[k][0]) + 6)
            continue
        for row_i in range(4, ws.max_row + 1):
            ws[f"{letter}{row_i}"].number_format = fmt
            ws[f"{letter}{row_i}"].alignment = Alignment(
                horizontal="right")
    ws.freeze_panes = "A4"
    # [1.0.0.55] the filter range EXCLUDES the Total row — and the
    # label row the all-totals case appended (filter_last was taken
    # before either)
    ws.auto_filter.ref = (f"A3:{get_column_letter(len(keys))}"
                          f"{filter_last}")
    buf = BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type=("application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet"),
        headers={"Content-Disposition":
                 f'attachment; filename="{fname}"'})


@router.get("/txs")
def get_txs(scope: str = "all", page: int = 1, per_page: int = 50,
            ticker: str = "", type: str = "",
            date_from: str = "", date_to: str = "", q: str = ""):
    """[v1.22.3] The paginated/filtered ledger (roadmap 7).

    Filters: ticker (PREFIX — "KL" matches KLBN4/KLBN11 while you're
    still typing; [v1.22.4] the old 4-8 full-ticker rule 400'd on
    every partial keystroke and nuked the whole view), type
    (buy|sell|corp), date window (ISO), q (free text over ticker +
    note). Pages are NEWEST-last (page 1 = the most recent per_page
    rows, oldest-first inside the page — the ledger reading order).
    """
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    per_page = max(1, min(per_page, 200))
    page = max(1, page)
    if ticker and not re.match(r"^[A-Za-z0-9]{1,8}$", ticker):
        return JSONResponse({"_error": "Ticker inválido."}, status_code=400)
    if date_from and not re.match(r"^\d{4}-\d{2}-\d{2}$", date_from):
        return JSONResponse({"_error": "Data inicial inválida."},
                            status_code=400)
    if date_to and not re.match(r"^\d{4}-\d{2}-\d{2}$", date_to):
        return JSONResponse({"_error": "Data final inválida."},
                            status_code=400)
    res = _svc.txs_page(scope, page, per_page,
                        ticker=ticker.strip().upper(), ttype=(type or "").strip(),
                        date_from=date_from, date_to=date_to,
                        query=(q or "")[:80])
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# [v2.0.19] The ⭐ fundamentals lazy map — the 14 fundamentals columns
# the watch table can show (P/L, LPA, P/VP, VPA, ROE, ROA, ROIC,
# margins, DY, DPA, liquidity, DL/EBITDA); fetched by the client AFTER
# the Painel's first paint (the ratios walk is heavier than the quote
# read) and merged into the ⭐ table cells.
@router.get("/watch_fundamentals")
def get_watch_fundamentals():
    return JSONResponse(_svc.watch_fundamentals())


@router.get("/overview")
def get_overview():
    """The Painel widget: watched accounts + watchlist tickers, live."""
    return JSONResponse(_svc.overview())


# ── users ────────────────────────────────────────────────────────────────────

@router.post("/users")
async def create_user(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.create_user, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.put("/users/{user_id}")
async def update_user(request: Request, user_id: Id):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.update_user, user_id, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/users/{user_id}")
def delete_user(user_id: Id):
    res = _svc.delete_user(user_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── accounts ─────────────────────────────────────────────────────────────────

@router.post("/accounts")
async def create_account(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.create_account, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.put("/accounts/{account_id}")
async def update_account(request: Request, account_id: Id):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.update_account, account_id, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/accounts/{account_id}")
def delete_account(account_id: Id):
    res = _svc.delete_account(account_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── transactions ─────────────────────────────────────────────────────────────

@router.post("/txs")
async def create_tx(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.create_tx, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.put("/txs/{tx_id}")
async def update_tx(request: Request, tx_id: Id):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.update_tx, tx_id, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/txs/{tx_id}")
def delete_tx(tx_id: Id):
    res = _svc.delete_tx(tx_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── fund movements — aportes/retiradas [v2.0.9] ───────────────────────────────

@router.get("/funds")
def get_funds(scope: str = "all"):
    """The 💰 Caixa view: movements + the ledger KPIs (saldo, aportes,
    retiradas, proventos creditados, compras, vendas)."""
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    from webui.services.carteira.portfolio_perf import funds_report
    return JSONResponse(funds_report(scope))


# [v2.2.1.12] THE 💼 CARTEIRA (RESUMO) WIDGET'S OWN ROUTE (the user's
# ask: the resumo card "add selection like Simular (what-if)" — the
# account select re-scopes the six headline numbers through this
# endpoint; the Painel card's initial body seeds consolidated "all").
@router.get("/resumo")
def get_resumo(scope: str = "all"):
    """Patrimônio · resultado (dia · mês · ano · total) · caixa for the
    scope (all · user:{id} · account:{id})."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import resumo_report
    return _report(resumo_report, scope)


# [1.0.0.58] THE 📋 RESUMO TAB, THE SPREADSHEET'S OWN SHAPE (the
# user's ask: "check the pdfs i want for all the years and for each
# year, with a selection to choose the desired year, current should
# be default … i want it the way its structured on the pdfs as i had
# on my spreadsheet") — the ALL.pdf walk (one row per ANO + a Total
# row) and the YEAR.pdf walk (one row per mês Jan..Dez + a Total
# row), the sheet's own 14 columns both views own (the service's
# YRLY_COLUMNS — ONE source of truth for the label, the raw key and
# the number shape, never a second hand-maintained map here).
@router.get("/yearly-summary")
def get_yearly_summary(scope: str = "all"):
    """The 📋 Resumo tab — the ALL walk (one row per year) + the
    per-year mês walks (Jan..Dez + Total), the sheet's 14 columns,
    the year selector's own list (current year first)."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_yearly import (
        yearly_summary_report,
    )
    return _report(yearly_summary_report, scope)


@router.get("/yearly-summary/export")
def get_yearly_summary_export(scope: str = "all", year: str = "",
                              fmt: str = "xlsx", cols: str = ""):
    """[1.0.0.58] the Resumo table's own 💾 export — the SAME payload
    the tab renders for the CURRENT view (the year selector's read
    rides the year param: '' is the ALL walk, 'YYYY' the mês walk),
    real numbers on the xlsx, escaped cells on the html, the sign
    colors riding the FONT (the user's ask), the sheet's own Total
    row at the bottom. The =-neutralizer belt rides every cell (the
    56 rule).
    [1.0.0.59] the 🧱 Colunas contract rides here too (the user's
    ask — the export follows the VISIBLE columns, the same rule the
    📌 Posições export owns): ``cols`` carries the client's own
    visible key list (comma-joined); every key is validated against
    the service's YRLY_COLUMNS (an unknown key is dropped, never a
    500) and an EMPTY list means the full sheet (the last-column
    guard the client enforces can never empty the export)."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    if fmt not in ("xlsx", "html"):
        return JSONResponse(
            {"_error": "Formato inválido — use xlsx ou html."},
            status_code=400)
    from webui.services.carteira.portfolio_yearly import (
        YRLY_COLUMNS, yearly_summary_report,
    )
    # the 🧱 visible-columns contract — validated, and ORDERED BY THE
    # CLIENT'S OWN LIST (mistral's F1 + openai's P2 + z.ai's P2-1 on
    # the 59 reviews: the 59 membership filter preserved the server's
    # canonical order, so the 🧱 drag/▲▼ reorganized NOTHING and the
    # `len(_wanted) < len(_all_keys)` guard even dropped a pure
    # reorder of every column back to the default order — pop-only
    # theater). The wanted list's own order owns the sheet now; an
    # empty list still means the full default.
    _all_keys = [k for _, k, _ in YRLY_COLUMNS]
    _wanted = [k.strip() for k in (cols or "").split(",") if k.strip()]
    _wanted = [k for k in _wanted if k in _all_keys]
    # [1.0.0.60] the dedupe rides the wanted order's own first
    # occurrence (the 59 membership filter deduped implicitly — the
    # order-based rewrite must own it explicitly)
    _dedup: list[str] = []
    for _k in _wanted:
        if _k not in _dedup:
            _dedup.append(_k)
    _wanted = _dedup
    _by_key = {c[1]: c for c in YRLY_COLUMNS}
    columns = ([_by_key[k] for k in _wanted]
               if _wanted else list(YRLY_COLUMNS))
    data = yearly_summary_report(scope)
    if data.get("_error"):
        return JSONResponse({"_error": data["_error"]}, status_code=503)
    if data.get("empty"):
        return JSONResponse(
            {"_error": "Nada para exportar — o livro está vazio."},
            status_code=400)
    year = (year or "").strip()
    if year:
        block = (data.get("by_year") or {}).get(year)
        if block is None:
            return JSONResponse(
                {"_error": "Ano inválido — use o seletor da aba "
                           "Resumo."}, status_code=400)
        rows, tot_row = block["rows"], block["total"]
        first_col, head = year, "📋 Resumo " + year
        fname_stem = f"resumo-{year}-mensal"
    else:
        all_block = data.get("all") or {}
        rows = all_block.get("rows") or []
        tot_row = all_block.get("total") or {}
        first_col, head = "Ano", "📋 Resumo anual"
        fname_stem = "resumo-anual"
    label = data.get("scope_label") or scope
    # [1.0.0.60] openai's P3 + z.ai's P3-6 — ONE CLOCK (the export's
    # stamp reads Brasília, the same helper the service owns — a UTC
    # host in the Brasília evening used to stamp tomorrow's date)
    from webui.services.carteira.portfolio import _br_today
    stamp = _br_today().strftime("%Y-%m-%d")
    fname = f"{fname_stem}-{stamp}." + fmt
    keys = [k for _, k, _ in columns]
    GREEN, RED = "16A34A", "DC2626"
    # [1.0.0.61] THE ONE DECLARATIVE PALETTE (z.ai P2-3 + the-one-thing
    # + openai's P2 on the 59 reviews, finally executed): the .60
    # export's _NEUTRAL allowlist signed EVERYTHING else — a positive
    # DARF (tax due) read green, Pregões (a count) read green, a short
    # book's negative Custo read red — six columns the table left
    # neutral. The export now reads the payload's OWN ``signed`` flag
    # (YRLY_SIGNED server-side): exactly the columns that can gain or
    # lose paint, the SAME flag the table and the PNG painter read.
    _signed = {str(c.get("key")) for c in (data.get("columns") or [])
               if c.get("signed")}
    # [1.0.0.66] THE % PILL TRIO — the export reads the payload's own
    # ``pct_pill`` flag (the same one-flag grammar ``signed`` owns):
    # % Total · % Lucro · % Prov paint green positive / red negative /
    # YELLOW at zero — the user's ask ("like the ticker color scheme,
    # but just with red if negative and green if positive and yellow
    # in case its 0"). The exports carry the FONT colors (their own
    # standing rule — pills live in the table).
    _pct = {str(c.get("key")) for c in (data.get("columns") or [])
            if c.get("pct_pill")}
    YELLOW = "B45309"   # the app's warn hue (val-warn's own fallback)

    def _color(k: str, v) -> str | None:
        """The FONT colors (the user's ask — never the background):
        the SIGNED money columns green/red by their own sign; the %
        pill trio green/red/yellow (% Total · % Lucro · % Prov — the
        1.0.0.66 ask, yellow at zero); every other column (MAX/MIN ·
        taxas · custo · counts) stays neutral — the payload's own
        signed/pct_pill flags own the palette (the table's identical
        contract, never a second copy)."""
        if v is None:
            return None
        if k in _pct:
            return GREEN if v > 0 else (RED if v < 0 else YELLOW)
        if k not in _signed:
            return None
        return GREEN if v > 0 else (RED if v < 0 else None)

    if fmt == "html":
        from html import escape as _he

        def _td(k: str, r):
            # the {key}_br string the TAB renders — the SAME read; the
            # color rides the RAW value's own sign (never the string)
            v = r.get(k + "_raw")
            br = r.get(k + "_br")
            if v is None or br is None:
                return "<td class='num'>—</td>"
            col = _color(k, v)
            style = " style='color:#" + col + "'" if col else ""
            return ("<td class='num'" + style + ">"
                    + _he(str(br)) + "</td>")

        def _row_html(r, bold: bool):
            cells = ("<td><b>" + _he(str(r.get("label"))) + "</b></td>"
                     + "".join(_td(k, r) for k in keys))
            # the {key}_br strings the TAB renders — the SAME read
            if bold:
                return ("<tr style='font-weight:700;"
                        "background:#f2f4f7'>" + cells + "</tr>")
            return "<tr>" + cells + "</tr>"
        # [1.0.0.59] the headers align right, the table's own read
        ths = ("<th>" + _he(first_col) + "</th>" + "".join(
            "<th class='num'>" + _he(h) + "</th>"
            for h, _, _ in columns))
        html = (
            "<!DOCTYPE html><html lang='pt-BR'><head><meta charset="
            "'utf-8'><title>" + _he(head) + " — BraFin</title><style>"
            "body{font:14px system-ui,sans-serif;margin:24px;"
            "background:#f6f7f9;color:#1c2430}"
            "h1{font-size:18px;margin:0 0 2px}"
            ".sub{color:#5b6675;font-size:12px;margin-bottom:14px}"
            "table{border-collapse:collapse;background:#fff;"
            "box-shadow:0 1px 3px rgba(0,0,0,.12)}"
            "th,td{padding:6px 10px;border-bottom:1px solid #e4e8ee;"
            "text-align:left;white-space:nowrap}"
            "th{background:#eef1f5;font-size:12px}"
            "th.num{text-align:right}"
            "td.num,th.num{text-align:right;font-variant-numeric:"
            "tabular-nums}"
            # [1.0.0.60] the user's ask — the exports carry the
            # table's own zebra + the TOTAL row's highlight (bigger
            # font, different background, bold data)
            "tbody tr:nth-child(even){background:#f2f5f9}"
            "tfoot td{font-weight:700;background:#e4e9f2;"
            "font-size:15px;border-top:2px solid #c9d3e3}"
            "</style></head><body>"
            "<h1>" + _he(head) + "</h1>"
            "<div class='sub'>" + _he(label) + " · gerado em " + stamp
            + " · BraFin</div>"
            "<table><thead><tr>" + ths + "</tr></thead><tbody>"
            + "".join(_row_html(r, False) for r in rows)
            + "</tbody><tfoot>" + _row_html(tot_row, True)
            + "</tfoot></table></body></html>")
        return Response(
            content=html, media_type="text/html; charset=utf-8",
            headers={"Content-Disposition":
                     f'attachment; filename="{fname}"'})

    # fmt == xlsx
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    # the sheet's own number shapes (the service's map, one read)
    xl_num = {"rs2": "#,##0.00", "n2": "#,##0.00", "n0": "#,##0",
              "rs0": "#,##0", "pct": '0.00"%"'}
    wb = Workbook()
    ws = wb.active
    ws.title = head.replace("📋 ", "")
    head_font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="EEF1F5")
    # [1.0.0.60] the user's ask — the exports carry the table's own
    # ZEBRA and the TOTAL row's highlight: alternate row fills, and
    # the Total row bold + its own background + a BIGGER font (14)
    zebra_fill = PatternFill("solid", fgColor="F2F5F9")
    total_fill = PatternFill("solid", fgColor="E4E9F2")
    ws.append([f"{head} — {label} — gerado em {stamp}"])
    ws["A1"].font = Font(bold=True, size=13)
    # [1.0.0.56] the =-neutralizer's own belt (the label is USER
    # data — an account name; the guard is one line)
    if ws["A1"].data_type == "f":
        ws["A1"].data_type = "s"
    ws.append([])
    ws.append([first_col] + [h for h, _, _ in columns])
    for cell in ws[ws.max_row]:
        cell.font = head_font
        cell.fill = head_fill
    for _ri, r in enumerate(rows):
        lab = str(r.get("label"))
        out = [int(lab) if lab.isdigit() else lab]
        for _, k, _shape in columns:
            v = r.get(k + "_raw")
            out.append(None if v is None else float(v))
        ws.append(out)
        # [1.0.0.60] the zebra — every second body row carries the
        # tint (the 2nd, 4th, ... body row)
        if _ri % 2 == 1:
            for _c in ws[ws.max_row]:
                _c.fill = zebra_fill
        for i, (_, k, shape) in enumerate(columns, start=2):
            cell = ws.cell(row=ws.max_row, column=i)
            if cell.data_type == "f":
                cell.data_type = "s"
            if cell.value is not None:
                cell.number_format = xl_num[shape]
            col = _color(k, cell.value)
            if col:
                cell.font = Font(color=col)
    out = [str(tot_row.get("label") or "Total")]
    for _, k, _shape in columns:
        v = tot_row.get(k + "_raw")
        out.append(None if v is None else float(v))
    ws.append(out)
    for i, (_, k, shape) in enumerate(columns, start=2):
        cell = ws.cell(row=ws.max_row, column=i)
        if cell.data_type == "f":
            cell.data_type = "s"
        if cell.value is not None:
            cell.number_format = xl_num[shape]
        col = _color(k, cell.value)
        # [1.0.0.60] the TOTAL row's own highlight — bold + the fill
        # + a BIGGER font (the user's ask, the same read the table
        # and the HTML export own)
        cell.font = Font(bold=True, size=14,
                         **({"color": col} if col else {}))
        cell.fill = total_fill
    # the label cell wears the same TOTAL highlight
    _lab = ws.cell(row=ws.max_row, column=1)
    _lab.font = Font(bold=True, size=14)
    _lab.fill = total_fill
    # the width pass — the BRL strings are wide
    from openpyxl.utils import get_column_letter
    ws.column_dimensions["A"].width = 14
    for i in range(2, len(columns) + 2):
        ws.column_dimensions[get_column_letter(i)].width = 15
    bio = BytesIO()
    wb.save(bio)
    return Response(
        content=bio.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument"
                   ".spreadsheetml.sheet",
        headers={"Content-Disposition":
                 f'attachment; filename="{fname}"'})


# [v2.1.10] THE 90-DAY CASH-FLOW PROJECTION (roadmap — the 💰 Caixa's
# Projeção subtab): the projected balance walk (recurrences + dated
# dividend receipts) for the scope.
@router.get("/projection")
def get_projection(scope: str = "all"):
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    from webui.services.carteira.portfolio_perf import cash_projection
    return JSONResponse(cash_projection(scope))


@router.post("/funds")
async def create_fund(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.create_fund, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.put("/funds/{fund_id}")
async def update_fund(request: Request, fund_id: Id):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.update_fund, fund_id, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/funds/{fund_id}")
def delete_fund(fund_id: Id):
    res = _svc.delete_fund(fund_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── notas de corretagem — import (PDF → preview → commit) [v1.22.2] ──────────

@router.post("/import/nota")
async def import_nota_preview(request: Request):
    """base64 PDF → parsed preview (NO store write — the dry-run).

    Body: {pdf_b64}. The response merges the dedup pre-check
    (advisory) — the commit endpoint re-checks under the lock.
    """
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    from webui.services.carteira.nota_import import preview_from_b64
    # [v1.22.3] The PDF parse is the heaviest call in the router —
    # threadpool, never the event loop.
    out = await run_in_threadpool(
        preview_from_b64, str(body.get("pdf_b64") or ""))
    if not out.get("ok"):
        return _bad(out, status_code=400)
    dedup = _svc.nota_dedup_status(out.get("broker_cnpj") or "",
                                   out.get("nota") or "",
                                   out.get("pregao") or "")
    out["dedup"] = dedup
    return JSONResponse(out)


@router.post("/import/commit")
async def import_nota_commit(request: Request):
    """Parsed nota (mapped by the user in the preview) → txs, one save."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.import_nota, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.get("/import/notas")
def get_imported_notas(account_id: str | None = None):
    """The imported-notas registry (dedup/undo UI) — optionally one account."""
    return JSONResponse(_svc.notas_registry(account_id))


@router.delete("/import/nota/{nota_id}")
def undo_import(nota_id: Id):
    """Undo an import: removes the nota's txs + registry row."""
    res = _svc.undo_import(nota_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── planilha (CSV/XLSX) import [v2.0.11 fix 1] — the user's ask: import the
#    Transaçoes.csv/xlsx buys BESIDES the nota PDF (preview → commit, the
#    nota's own two-step contract). ───────────────────────────────────────────

@router.post("/import/spreadsheet")
async def import_spreadsheet_preview(request: Request):
    """base64 CSV/XLSX → parsed preview (NO store write — the dry-run).

    Body: {file_b64, filename}. The response carries one row per sheet
    line (ticker, date, qty, price, total — each with its PT-BR twin)
    + the per-row errors + the summary (counts, tickers, period).
    """
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    from webui.services.carteira.sheet_import import preview_spreadsheet
    out = await run_in_threadpool(
        preview_spreadsheet, str(body.get("file_b64") or ""),
        str(body.get("filename") or ""))
    if not out.get("ok"):
        return _bad(out, status_code=400)
    return JSONResponse(out)


@router.post("/import/spreadsheet/commit")
async def import_spreadsheet_commit(request: Request):
    """Parsed planilha rows → txs, one atomic save (the nota commit's
    twin: every row re-validates BEFORE any write; the registry row
    makes the import undoable + the same file refusable)."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.import_spreadsheet, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# ── IR / DARF helper [v1.22.2] ───────────────────────────────────────────────

@router.get("/ir")
def get_ir(scope: str = "all", year: str = ""):
    """Month-by-month swing × day-trade IR estimate per user (CPF).

    [v2.0.19] ``year`` (YYYY) filters the month rows to one calendar
    year (the Tudo/ano selector; '' = every year).
    [v2.1.1] every month row rides ``darf_paid`` — the "DARF
    liquidado" registry's flag (the month table's toggle writes it;
    the paid months read ✓ and the ⚠️ Painel card skips them).
    """
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    from webui.services.carteira.ir_helper import attach_darf_payments, ir_report
    out = ir_report(scope, year=year)
    if out.get("ok"):
        # [v2.1.1] the ✓ liquidado flags + [v2.1.4] the FULL LIFECYCLE
        # read (the status ladder + the payment records) — one derived
        # view, every month row carrying both.
        attach_darf_payments(out, _svc.ir_darfs_paid(),
                             _svc.ir_darf_payments())
    return JSONResponse(out if out.get("ok") else out,
                        status_code=200 if out.get("ok") else 400)


@router.get("/ir/detail")
def get_ir_detail(scope: str = "all", month: str = ""):
    """[v2.1.4] The IR memória de cálculo por venda — one month's EVERY
    sale (ticker, BDI class, day/swing, qty, avg cost, proceeds, fees,
    realized, IRRF estimate, loss carry) + the month's own aggregate
    row — reconcile the estimate against the broker notes (the 🔍
    vendas drill-down on the IR month table).
    """
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    from webui.services.carteira.ir_helper import ir_detail
    out = ir_detail(scope, month)
    return JSONResponse(out if out.get("ok") else out,
                        status_code=200 if out.get("ok") else 400)


@router.post("/ir/darf_paid")
async def set_ir_darf_paid(request: Request):
    """[v2.1.1] The "DARF liquidado" toggle — {user, month, paid}.

    Marks one user's month as DARF-paid (or unmarks — the toggle is
    its own undo): the IR month table's ✓ button, the ⚠️ Painel card
    and the year summary's DARF counts all read the registry.
    """
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    # [v2.1.14] qwen v2.1.13.1 verify — STRICT WRITE-PATH ID TYPING.
    # The DARF registries key on STRING ids (the store's user uuids,
    # the payment hexes), but the old ``str(body.get(...) or "")``
    # REPAIRED a numeric id (7 → "7") instead of rejecting it — the
    # boundary's own posture (garbage never reaches the store) was
    # left to downstream membership checks that only 400 by accident.
    # A hand-edited webui_portfolio.json with a numeric id (or a
    # hand-crafted POST) now hits an explicit 400 BEFORE any write:
    # the id/identifier must be present AND a non-empty string.
    user = body.get("user")
    month = body.get("month")
    if not isinstance(user, str) or not user.strip():
        return _bad({"_error": "Usuário inválido — o id deve ser um "
                          "texto não vazio."})
    if not isinstance(month, str) or not month.strip():
        return _bad({"_error": "Mês inválido — use AAAA-MM."})
    user = user.strip()
    month = month.strip()
    paid = body.get("paid")
    if paid is not True and paid is not False:
        return _bad({"_error": "Flag 'paid' deve ser true ou false."})
    try:
        res = await run_in_threadpool(
            _svc.set_darf_paid, user, month, paid)
    except ValueError as e:
        return _bad({"_error": str(e)})
    # [v2.1.1 · the ratio rework] the ⚠️ card reads the SAME registry —
    # bust the home memo so the card refetch (the ✓ toggle's own follow-
    # up) recomputes instead of serving the stale alarm for the TTL's
    # remainder.
    try:
        from webui.adapters.registry import service
        from webui.services.painel.home import HomeService
        service(HomeService).bust()
    except Exception:
        pass
    return res


@router.post("/ir/darf_payment")
async def set_ir_darf_payment(request: Request):
    """[v2.1.4] The DARF payment registry — the full lifecycle's write.

    Body: {user, month, action: "add"|"remove", id?, amount?, date?,
    reference?, note?, receipt_b64?, receipt_filename?}. "add" records
    one payment (amount null/absent = "the estimate"); "remove" deletes
    the id's record (its receipt file goes too). The derived status
    (aguardando · pago parcialmente · divergência · vencido · pago)
    lives in the GET /ir rows.
    """
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    # [v2.1.14] qwen v2.1.13.1 verify — the same STRICT ID TYPING as
    # /ir/darf_paid above (the registry keys on STRING ids; the old
    # str() coercion repaired a numeric one instead of refusing it).
    user = body.get("user")
    month = body.get("month")
    if not isinstance(user, str) or not user.strip():
        return _bad({"_error": "Usuário inválido — o id deve ser um "
                          "texto não vazio."})
    if not isinstance(month, str) or not month.strip():
        return _bad({"_error": "Mês inválido — use AAAA-MM."})
    user = user.strip()
    month = month.strip()
    action = str(body.get("action") or "").strip()
    if action not in ("add", "remove"):
        return _bad({"_error": "action deve ser add ou remove."})
    amount = body.get("amount")
    if amount is not None:
        try:
            amount = float(str(amount).replace(",", ".")
                           .replace("R$", "").strip())
        except (TypeError, ValueError):
            return _bad({"_error": "Valor pago inválido."})
    # [v2.1.14] …and the payment id itself: "remove" deletes BY id,
    # so the id must be present AND a non-empty string (a numeric/
    # missing id 400s here — never a str()-repaired lookup that
    # writes against a corrupted registry row).
    if action == "remove":
        pid = body.get("id")
        if not isinstance(pid, str) or not pid.strip():
            return _bad({"_error": "Id do pagamento inválido — deve ser "
                              "um texto não vazio."})
        pid = pid.strip()
    try:
        if action == "add":
            res = await run_in_threadpool(
                _svc.add_darf_payment, user, month, amount,
                str(body.get("date") or ""), str(body.get("reference") or ""),
                str(body.get("note") or ""), str(body.get("receipt_b64") or ""),
                str(body.get("receipt_filename") or ""))
        else:
            res = await run_in_threadpool(
                _svc.remove_darf_payment, user, pid)
    except ValueError as e:
        return _bad({"_error": str(e)})
    try:
        from webui.adapters.registry import service
        from webui.services.painel.home import HomeService
        service(HomeService).bust()
    except Exception:
        pass
    return res


@router.get("/ir/receipt")
def get_ir_receipt(user: str, month: str, file: str):
    """[v2.1.4] Serve one DARF payment's receipt (the registry's own
    file — no free-form path reads; the (user, month) must own it)."""
    try:
        path, mime = _svc.darf_receipt_file(user, month, file)
    except FileNotFoundError as e:
        return _bad({"_error": str(e)}, status_code=404)
    return Response(path.read_bytes(), media_type=mime,
                    headers={"Content-Disposition":
                             f'inline; filename="{file}"'})


# ── undo / export / restore / alerts [v1.22.3] ───────────────────────────────

@router.post("/undo")
async def undo_mutation(request: Request):
    """Undo-toast restore: {token} from a mutation response."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    token = str(body.get("token") or "").strip()
    if not re.match(r"^[a-f0-9]{6,16}$", token):
        return _bad({"_error": "Token inválido."})
    res = await run_in_threadpool(_svc.undo_mutation, token)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


@router.get("/export")
def export_store():
    """The whole store JSON (the Gerenciar download button)."""
    return JSONResponse(_svc.export_store())


@router.post("/restore")
async def restore_store(request: Request):
    """Replace the whole store from a JSON file (validate-then-swap)."""
    if "application/json" not in (request.headers.get("content-type")
                                  or "").lower():
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON "
                               "(o arquivo exportado)."})
    try:
        payload = await request.json()
    except Exception:
        return _bad({"_error": "JSON ilegível — o arquivo pode estar "
                               "corrompido."})
    res = await run_in_threadpool(_svc.restore_store, payload)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.get("/alerts")
def get_alerts():
    """Every alert + its live evaluation against the quote map."""
    return JSONResponse(_svc.alerts_status())


@router.post("/alerts")
async def add_alert(request: Request):
    """Create a price alert {ticker, op: above|below, price, note?}."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.add_alert, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: Id):
    res = _svc.delete_alert(alert_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── proventos / position detail / performance / allocation [v1.22.3] ─────────

def _scope_or_400(scope: str | None):
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    return None


def _report(get, *args, **kwargs):
    """[v1.22.4] Run a report builder, JSON on ANY failure.

    The v1.22.3 report GETs computed straight into JSONResponse — an
    unexpected data-shaped bug escaped as Starlette's PLAIN-TEXT 500,
    which the client's r.json() then blew up on ("Erro: Unexpected
    token 'I'"). The compute bugs are fixed (the TWR complex-power
    guard), but the belt stays: these endpoints always answer JSON
    (ok:false + the exception class server-logged), so the UI can
    always render a PT-BR error instead of a parse crash.
    """
    try:
        out = get(*args, **kwargs)
        # [1.0.0.30] the request-local leg clocks (resumo_report's
        # telemetry for the Painel card's slow line) are INTERNAL —
        # never serialized into the HTTP payload.
        if isinstance(out, dict):
            out.pop("_legs", None)
        return JSONResponse(out)
    except Exception as e:  # noqa: BLE001 — the never-plain-text-500 rule
        import sys
        print(f"[webui] report {getattr(get, '__name__', get)} failed: "
              f"{e!r}", file=sys.stderr)
        return JSONResponse(
            {"ok": False,
             "_error": "Falha ao calcular este relatório "
                       f"({type(e).__name__}). Verifique o log do sistema."},
            status_code=500)


@router.get("/proventos")
def get_proventos(scope: str = "all", year: str = ""):
    """Proventos per position / yield-on-cost (roadmap 2).

    [v2.0.19] ``year`` (YYYY) filters the 📋 Eventos recebidos table to
    one payment year (the Tudo/ano selector that replaced the inner
    scroll — the user's ask).
    """
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_provents import proventos_report
    return _report(proventos_report, scope, year=year)


@router.get("/position-detail")
def get_position_detail(scope: str = "all", ticker: str = ""):
    """The PM ladder drawer for one ticker (roadmap 7)."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    if not re.match(r"^[A-Za-z0-9]{4,8}$", ticker or ""):
        return JSONResponse({"_error": "Ticker inválido."}, status_code=400)
    from webui.services.carteira.portfolio_provents import position_detail
    return _report(position_detail, scope, ticker.upper())


@router.get("/performance")
def get_performance(scope: str = "all"):
    """TWR/XIRR vs CDI/IBOV/S&P500 + the patrimônio curve (roadmap 4).

    [v2.0.9] The total-return twins (TWR/XIRR + proventos + caixa) ride
    the same payload; the price cards stay beside them.
    """
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import performance_report
    return _report(performance_report, scope)


@router.post("/provents/receipt")
async def set_prov_receipt(request: Request):
    """[v2.1.4] The Agenda's dividend receipt reconciliation — the
    user's default flipped the semantics: everything the pay date
    passed is RECEIVED ("funds went to my account"); this endpoint
    records the exceptions the user acts on:
      {key, status: "confirmed", date?, amount?}  — "conferir" (the
        ACTUAL credit date + amount vs the expected);
      {key, status: "missing"}                    — "não recebi" (the
        row stays pending in the Agenda until reconciled);
      {key, status: ""}                           — back to presumed.
    """
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    key = str(body.get("key") or "").strip()
    status = str(body.get("status") or "").strip()
    if not key:
        return _bad({"_error": "Evento inválido."})
    amount = body.get("amount")
    if amount is not None:
        try:
            txt = str(amount).replace("R$", "").strip()
            if "," in txt:
                amount = float(txt.replace(".", "").replace(",", "."))
            else:
                amount = float(txt)
        except (TypeError, ValueError):
            return _bad({"_error": "Valor inválido."})
    try:
        res = await run_in_threadpool(
            _svc.set_prov_receipt, key, status,
            str(body.get("date") or ""), amount,
            str(body.get("note") or ""))
    except ValueError as e:
        return _bad({"_error": str(e)})
    try:
        from webui.adapters.registry import service
        from webui.services.painel.home import HomeService
        service(HomeService).bust()
    except Exception:
        pass
    return res


@router.get("/agenda")
def get_agenda(scope: str = "all"):
    """[v2.0.9] The 📅 Agenda — upcoming ex-dates + payment dates with
    the estimated gross/net amounts per account and ticker (roadmap's
    dividend-cashflow-calendar item).
    [v2.0.10] The 🔁 agendamentos (recurrences) ride the same payload
    (filtered by scope) — the Agenda view renders them as one block,
    one request."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_provents import agenda_report
    res = _report(agenda_report, scope)
    if hasattr(res, "body"):
        import json as _json
        try:
            data = _json.loads(res.body)
        except Exception:
            data = {}
        rules = _svc.recurrences_public()
        if scope and scope.startswith("account:"):
            aid = scope.split(":", 1)[1]
            rules = [r for r in rules if r.get("account_id") == aid]
        elif scope and scope.startswith("user:"):
            uid = scope.split(":", 1)[1]
            accs = {a["id"] for a in _svc.state().get("accounts", [])
                    if a.get("user_id") == uid}
            rules = [r for r in rules if r.get("account_id") in accs]
        data["recurrences"] = rules
        return JSONResponse(data)
    return res


@router.get("/projecao12")
def get_projecao12(scope: str = "all"):
    """[v2.1.14] 📅 Agenda → 📊 Projeção 12m — the recurring-income
    12-month projection (qwen's v2.1.13 review): per-position payment
    pattern history → projected monthly income with low/high bands.
    Same walk the Painel's 📊 Renda projetada 12m card reads."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_provents import projection_12m
    return _report(projection_12m, scope)


# ── [v2.0.10] 🔁 recurrences — the monthly Movimentação/Transação rules ──────

@router.get("/recurrences")
def get_recurrences(scope: str = "all"):
    """Every 🔁 agendamento (public rows: next date, label, enabled)."""
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    rules = _svc.recurrences_public()
    if scope.startswith("account:"):
        aid = scope.split(":", 1)[1]
        rules = [r for r in rules if r.get("account_id") == aid]
    elif scope.startswith("user:"):
        uid = scope.split(":", 1)[1]
        accs = {a["id"] for a in _svc.state().get("accounts", [])
                if a.get("user_id") == uid}
        rules = [r for r in rules if r.get("account_id") in accs]
    return JSONResponse({"recurrences": rules})


@router.post("/recurrences")
async def create_recurrence(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.create_recurrence, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# [v2.0.18] The 🔁 dry-run preview — READ-ONLY (the occurrence-generation +
# ordering logic replayed without booking anything): the next N
# materialization dates, amounts, accounts and projected cash, with ⚠️
# warnings for underfunded same-day buys (openai #2 + deepseek F1).
# [v2.1.0] ``scope`` — the preview is SCOPED like the rest of the
# Agenda (the user's report: it used to read the whole store on every
# account/user view; the account's own rules never had a private
# preview). ``all`` keeps the store-wide read.
@router.get("/recurrences/preview")
def get_recurrence_preview(n: int = 10, scope: str = "all"):
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    return JSONResponse(_svc.recurrence_preview(n, scope))


@router.put("/recurrences/{rule_id}")
async def update_recurrence(request: Request, rule_id: Id):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.update_recurrence, rule_id, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/recurrences/{rule_id}")
def delete_recurrence(rule_id: Id):
    res = _svc.delete_recurrence(rule_id)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── [v2.0.10] the ➕ Transação form's price lookup (ticker + date) ───────────

@router.get("/price")
def get_price(ticker: str = "", date: str = ""):
    """Price for ``ticker`` at ``date`` (ISO): the live quote when the
    date is today, else the last cotahist close on/before the date —
    the ➕ Transação prefill ("get the price for that asset for the
    date, if user wants can input new value")."""
    if not _ISO_DATE_RE.match(date or ""):
        return _bad({"_error": "Data inválida — use AAAA-MM-DD."})
    res = _svc.price_for_date(ticker, date)
    return res if res.get("ok") else _bad(res, status_code=400)


@router.get("/allocation")
def get_allocation(scope: str = "all"):
    """Per-setor/per-ticker concentration + HHI (roadmap 6)."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_views import allocation_report
    return _report(allocation_report, scope)


# [v2.1.15.1] THE 🎯 META ROUTE IS RETIRED (the user's call: "i
# actually didnt like this meta feature at all, we can retry to add in
# another way someother day, but lets remove it for now") — the pane,
# the planner and the write path are all gone this round.

# [v2.1.15] 📅 Evolução → Diário — the intraday patrimônio walk (the
# user's ask: "a chart to follow how carteira evolves intra day and by
# patrimonio we can calculate and compare with IBOV and SP500"). Live
# intraday series per held ticker (Yahoo .SA, 15-minute bars) + the
# IBOV/S&P 500 twins — the "if applied" comparison in R$.
@router.get("/intraday")
def get_intraday(scope: str = "all"):
    """The DAY's carteira: value per 15-minute bar + the indexed
    benchmarks (the same money applied to IBOV and S&P 500)."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import intraday_report
    return _report(intraday_report, scope)


# [v2.1.15.4] THE 🔴 LIVE TAB — the Diário subtab grew into a family
# (Anual - Mensal - Diário, the user's ask). The HISTORY endpoint serves
# the two NEW reads: the year's per-pregão final gains (Anual) + the
# current month's cumulative (Mensal) — EOD basis, weekends/holidays
# naturally absent, today's live gain riding the tail when the intraday
# chain answers.
@router.get("/live-history")
def get_live_history(scope: str = "all", force: int = 0,
                    years: int = 1):
    """The 🔴 LIVE tab's Anual/Mensal series — the daily final gain of
    every pregão of the window + the current month's cumulative.
    [v2.1.15.5] force=1 bypasses the 90s walk memo (the 🔄 Atualizar
    button — a manual refresh must re-walk).
    [1.0.0.48] years — THE ANUAL PERIOD SELECTOR (the user's ask:
    Tudo · 10A · 5A · 4A · 3A · 2A · 1A): the walk's own window; 1
    keeps the year-at-a-time shape the pane always owned."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    try:
        years = int(years or 1)
    except (TypeError, ValueError):
        years = 1
    if years not in (1, 2, 3, 4, 5, 10, 30):
        years = 1
    from webui.services.carteira.portfolio_perf import live_history_report
    return _report(live_history_report, scope, force=bool(force),
                   years=years)


# [1.0.0.48] THE MENSAL PANE'S INTRAMENSAL READ (the user's ask: "an
# option to have intraday for the month like from diario, but for
# everyday continuous") — the month's 15m bars, the book's value walk
# + the gêmeos aplicados from the month's first bar.
@router.get("/live-month-intraday")
def get_live_month_intraday(scope: str = "all", force: int = 0):
    """The month's carteira value at 15-minute granularity (every day
    continuous) + the IBOV/S&P 500 applied twins."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import (
        live_month_intraday_report)
    return _report(live_month_intraday_report, scope,
                    force=bool(force))


# [v2.1.5] 🏢 Eventos corporativos — the audit timeline (beside the
# Agenda): every split/group/bonus/inplit/rights that touched the PM,
# with before/after, the cost-preservation check and the warnings.
@router.get("/events")
def get_corp_events(scope: str = "all"):
    """A Central de eventos corporativos — one auditable row per
    corporate action in the scope's book."""
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_provents import corp_events_report
    return _report(corp_events_report, scope)


# [v2.1.5] 🪙 Sustentabilidade — the per-ticker coverage badges for
# the currently-held book (payout vs lucro vs FCO, weighted).
@router.get("/sustentabilidade")
def get_sustainability(scope: str = "all"):
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_provents import sustainability_report
    return _report(sustainability_report, scope)


# [v2.1.5] 📈 Atribuição — the per-ticker return split (price +
# realizado + proventos, in R$ and p.p.).
@router.get("/attribution")
def get_attribution(scope: str = "all"):
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import attribution_report
    return _report(attribution_report, scope)


# [v2.1.15.9] 💸 Taxas — the brokerage-fee drag analyzer (the roadmap's
# fees per broker/account/month, fees ÷ volume, the fee impact on the
# realized profit — the data already in the store).
@router.get("/fees")
def get_fees(scope: str = "all"):
    bad = _scope_or_400(scope)
    if bad:
        return bad
    from webui.services.carteira.portfolio_perf import fees_report
    return _report(fees_report, scope)


@router.post("/simulate")
async def simulate(request: Request):
    """What-if simulator — hypothetical trades, NOTHING written."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON "
                               "{scope, trades: [{ticker, type, quantity, "
                               "price}]}."})
    from webui.services.carteira.portfolio_views import simulate as _simulate
    trades = body.get("trades")
    if not isinstance(trades, list):
        return _bad({"_error": "Informe a lista 'trades' "
                               "(ticker, tipo, quantidade, preço)."})
    scope = str(body.get("scope") or "all")
    if not _SCOPE_RE.match(scope):
        return _bad({"_error": "Escopo inválido — use all, user:<id> ou "
                               "account:<id>."})
    res = await run_in_threadpool(_simulate, scope, trades[:10])
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# ── watchlist ────────────────────────────────────────────────────────────────

@router.post("/watchlist")
async def add_watch(request: Request):
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON."})
    res = await run_in_threadpool(_svc.add_watch, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# [v2.2.0.3] mistral F1 — the position drawer's 📓 Tese ✏️ client was
# POSTing here since v2.2.0.2 but the route was never registered: the
# first save read "Resposta inválida do servidor (HTTP 404)". The
# service method (svc.set_thesis) existed and was unit-tested, only
# the HTTP surface was missing.
@router.post("/thesis")
async def set_thesis(request: Request):
    """[v2.2.0.2] 📓 Tese por papel — note + target price (the position
    drawer's own ✏️). Validation and the atomic save live in the
    service (svc.set_thesis)."""
    body = await _json_body(request)
    if body is None:
        return _bad({"_error": "Corpo inválido — esperado um objeto JSON "
                               "{ticker, note, target}."})
    res = await run_in_threadpool(_svc.set_thesis, body)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


@router.delete("/watchlist/{ticker}")
def remove_watch(ticker: Ticker):
    res = _svc.remove_watch(ticker)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 404))


# ── ticker metadata ──────────────────────────────────────────────────────────

@router.post("/tickers/{ticker}/refresh")
def refresh_ticker(ticker: Ticker):
    """Re-fetch the CVM name/sector for one ticker (background thread)."""
    res = _svc.refresh_ticker_meta(ticker)
    return res if res.get("ok") else _bad(res, status_code=res.get("status", 400))


# [v2.2.2.2] THE 💼 CARTEIRA'S 🕵️ INSIDERS TAB (the user's ask: the
# insiders actions — the weekly clusters — for the companies the
# carteira holds; "besides clusters for now lets do just clusters").
# Both sides (compra ∥ venda), chronological, the honest REGISTROS
# label; the service walks the scope's held tickers through the
# windowed VLMO reads (the expression-indexed twins — no full-history
# hang ever again).
@router.get("/insiders")
def get_insiders(scope: str = "all"):
    """Insider weekly clusters (compra ∥ venda) for the scope's held
    tickers — the last 90 days, chronological."""
    if not _SCOPE_RE.match(scope or ""):
        return JSONResponse(
            {"_error": "Escopo inválido — use all, user:<id> ou "
                       "account:<id>."}, status_code=400)
    from webui.services.empresa.insiders import InsiderService
    out = InsiderService().portfolio_clusters(scope)
    if out.get("status") == "error":
        return JSONResponse({"_error": out.get("_error")},
                            status_code=500)
    return JSONResponse(out)

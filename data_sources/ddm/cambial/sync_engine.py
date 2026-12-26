"""data_sources/ddm/cambial/sync_engine.py -- Sync DDM cambial to SQLite.

Single-page engine (the /fluxo-cambial page IS the whole source):
fetch → parse_cambial_page → upsert the three histórico grains + the
summary table + sync_state.

The 1.0.0.38/39 honesty contracts ride the whole flow:
  - a fetched page that parses to ZERO observations (no summary row,
    no histórico row) is an ERROR, never "ok with 0 rows" — layout
    change or block, named in the error;
  - the evidence dump lands under <data_root>/ddm_dumps/cambial_*.html;
  - the sync_state row is POISONED (synced_at="") on that verdict so
    freshness reads stale immediately;
  - a genuinely up-to-date run RE-STAMPS (checked_in=True — the
    check-in is the freshness).
"""
from __future__ import annotations

import re

from data_sources.ddm._base.sync_base import (
    BaseDDMSyncEngine,
    _poison_sync_state,
    _zero_parse_evidence,
)
from data_sources.ddm.cambial.catalog import connect, ensure_schema
from data_sources.ddm.cambial.fetcher import (
    fetch_cambial_page,
    parse_cambial_page,
)


class _SyncEngine(BaseDDMSyncEngine):
    """Cambial-specific sync engine config (SOURCE_NAME for log prefix)."""

    SOURCE_NAME = "cambial"


def _html_title(html: str) -> str:
    m = re.search(r"<title[^>]*>([\s\S]*?)</title>", html or "", re.I)
    if not m:
        return ""
    from data_sources.ddm._parsers import strip_html
    return strip_html(m.group(1)).strip()


def sync_all(force: bool = False) -> dict:
    """Sync the /fluxo-cambial page into cambial.db.

    Returns: {"status": "ok"|"error", "rows": <int>, "last_date":
    <str>, "synced_at": <iso>}
    """
    page = fetch_cambial_page(force=force)
    if page.get("status") != "ok":
        return page

    parsed = parse_cambial_page(page.get("html", ""))
    now = _SyncEngine._now()
    obs = parsed.get("observations") or []
    summary = parsed.get("summary") or {}
    last_date = parsed.get("last_date") or ""

    if not obs and not summary:
        # THE ZERO-PARSE HONESTY (the 1.0.0.38 fluxo contract, wired
        # here at birth): nothing recognized — error + dump + poison.
        title = _html_title(page.get("html", ""))
        snippet = re.sub(
            r"\s+", " ", (page.get("html", "") or "")[:200]).strip()
        dump_path = _zero_parse_evidence(
            "cambial", page.get("html", "") or "",
            f"zero-parse (cambial): "
            f"{len(page.get('html') or '')} chars, título="
            f"{title or '(sem título)'}")
        try:
            conn = connect(read_only=False)
            try:
                ensure_schema(conn)
                _poison_sync_state(conn, "cambial")
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass
        return {
            "status": "error",
            "error": ("A página foi baixada porém o parser respondeu "
                      "0 observações (layout mudou? bloqueio?) — nada "
                      "gravado; o sync_state carimba vazio (a fonte lê "
                      "desatualizada AGORA)."),
            "fetched_html_len": len(page.get("html") or ""),
            "html_title": title,
            "dump": dump_path,
        }

    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        try:
            # the three histórico grains — full upsert (the page is
            # the whole history each time; ~220 small rows)
            for o in obs:
                conn.execute(
                    "INSERT OR REPLACE INTO cambial_observations "
                    "(scope, ref, period_label, period_start, "
                    " period_end, total, comercial, financeiro, "
                    "synced_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (o["scope"], o["ref"], o.get("period_label", ""),
                     o.get("period_start", ""), o.get("period_end", ""),
                     o.get("total"), o.get("comercial"),
                     o.get("financeiro"), now))
            # the five summary rows (full replace — the page's own
            # current picture; a missing key clears, never ghosts)
            conn.execute("DELETE FROM cambial_summary")
            for key in ("hoje", "semana", "mes", "ano", "doze_meses"):
                row = summary.get(key)
                if not row:
                    continue
                conn.execute(
                    "INSERT INTO cambial_summary "
                    "(period_key, period_label, ref_date, total, "
                    " comercial, financeiro, synced_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (key, row.get("label", ""), row.get("ref_date", ""),
                     row.get("total"), row.get("comercial"),
                     row.get("financeiro"), now))
            row_count = conn.execute(
                "SELECT COUNT(*) AS n FROM cambial_observations"
            ).fetchone()["n"]
            _SyncEngine._record_sync_state(
                conn, "cambial", last_date, row_count, now)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()

    _SyncEngine._progress(
        f"[ddm.cambial] sync_all: {len(obs)} observações + "
        f"{len(summary)} linhas de resumo"
        + (f" (last_date={last_date})" if last_date else ""))
    return {
        "status": "ok",
        "rows": len(obs),
        "summary_rows": len(summary),
        "last_date": last_date,
        "synced_at": now,
        "checked_in": True,
    }

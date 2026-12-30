"""webui/services/empresa/valuation.py — valuation data service.

[WebUI v1.4] Valuation tab data. Direct imports from skills/cvm — NOT
through the MCP dispatcher. Mirrors webui/services/empresa/financials.py.

Architecture: the static dashboard's report builders
(skills/cvm/valuation/report/*) return ready-made "section" dicts
(type: table / two_column / ratio_grid / chart / heatmap). This service
serializes them straight to JSON — the client renders them with ONE
generic section renderer (renderValSection in app.js). Improving a
subtab later = adding sections server-side, zero client rework.

Subtabs (one lazy endpoint each — client fetches on first click):
  - overview()     → KPI cards + heatmap + radar + Mercado/Resultado/
                     Balanço/Per-share two-column blocks
  - multiples()    → grouped multiple tables (Preço/EBIT/EBITDA/EV/menos
                     comuns) + comparativo charts + 5Y history chart
                     (P/L, P/VP, EV/EBITDA — monthly downsampled)
  - intrinsic()    → DCF + TIR summary table + sensitivity table +
                     intrinsic-value-vs-terminal-g curve chart
  - fundamentals() → Rentabilidade (Retornos + Margens + 5Y trends) /
                     Liquidez e Alavancagem / Eficiência e Crescimento
  - all_metrics()  → every ratio grouped by category, PT-BR labels

Ratios come from the valuation ratios MODE (not raw compute_all_ratios):
the mode restores the true per-share values that compute_all_ratios
overwrites (lpa→P/E, vpa→P/VPA, dpa→DY, rps→P/S) and adds the manual
market ratios (P/L, P/VPA, EV, PSR, market_cap, dividend_yield,
divida_liquida_ebitda).

[1.0.0.19] THE ISSUER-CLASSIFICATION POLICY GATE — the roadmap's
"Bank/FII/BDR valuation policies" round: every build above asks
webui/services/empresa/issuer_policy.py what the ticker's class reads. A bank
gets the corporate EV/EBITDA · EV/EBIT · EV · net-debt multiples FENCED
with the honest note (P/VP · ROE · NIM · cost-to-income read); a FII or
BDR answers its OWN question set on every subtab (the corporate DFP
ratios walk never runs on it — a FII files via FNET, a BDR's issuer is
foreign); a corporate keeps today's full set byte-unchanged (the
fail-open default). Every payload carries the ``issuer_policy`` field
(class · source · question_set · fenced · note — honest provenance).
"""
from __future__ import annotations

from datetime import date
from typing import Any


# ── [v2.0.14] the red-flags subtab's formatters (module-level — the
# _build_red_flags walk reads them without a self) ──────────────────────────
def _rf_brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "@@").replace(".", ",") \
                          .replace("@@", ".")


def _rf_x(v: float) -> str:
    return f"{v:,.2f}\u00d7".replace(",", "@@").replace(".", ",") \
                          .replace("@@", ".")


def _rf_pct(v: float) -> str:
    return f"{v * 100:,.2f}%".replace(",", "@@").replace(".", ",") \
                             .replace("@@", ".")


class ValuationService:
    """Valuation data service — wraps valuation modes + report builders."""

    # ── shared: ratios dict from the valuation ratios mode ──────────────────

    # [v2.2.1.16] the mode's price-less error rides the skills layer in
    # English ("Price unavailable for PETR4 (b3 trades + cotahist
    # failed)" — the skills contracts pin the prefix); the WEBUI's house
    # rule is PT-BR user-facing strings, so both ratios surfaces
    # (ValuationService._ratios + CompanyService.ratios) translate the
    # prefix HERE — never at the mode (the skills tests pin the English).
    @staticmethod
    def _pt_price_error(err: str | None) -> str | None:
        """Translate the mode's English price-chain error prefix to the
        PT-BR house form ("Preço indisponível — <rest>")."""
        if not (isinstance(err, str) and err.startswith("Price unavailable")):
            return err
        rest = err[len("Price unavailable"):].lstrip(":").strip()
        # "for PETR4 (…)" -> "PETR4 (…)" — the PT-BR form carries the
        # ticker straight after the dash.
        if rest.lower().startswith("for "):
            rest = rest[4:]
        return f"Preço indisponível — {rest}" if rest else "Preço indisponível"

    def _ratios(self, ticker: str) -> dict[str, Any]:
        """Full ratios dict via the valuation ratios mode (NO cache scope —
        callers wrap the whole method in engine_cache_scope so the engine
        cache also covers the section builders that follow)."""
        try:
            from skills.cvm.valuation.modes.ratios import ratios as _ratios_mode
            out = _ratios_mode(ticker)
        except Exception as e:
            return {"_error": str(e)}
        if not isinstance(out, dict) or out.get("status") != "ok":
            err = out.get("error") if isinstance(out, dict) else None
            return {"_error": err or "sem dados de valuation"}
        r = out.get("ratios")
        if not isinstance(r, dict) or "status" in r:
            # Error/partial path inside ratios (e.g. price unavailable).
            note = (r.get("note") or r.get("error")) if isinstance(r, dict) else None
            err = note or "preço ou fundamentos indisponíveis"
            # [v1.4 fix1] PT-BR for the price-chain error prefix (the
            # [v2.2.1.16] prefix match widened: the mode's snapshot-based
            # shape is "Price unavailable for <tk> (…)", no colon).
            err = self._pt_price_error(err)
            return {"_error": err}
        return r

    # ── [1.0.0.19] THE ISSUER-CLASSIFICATION POLICY GATE ─────────────────────
    # The roadmap's "Bank/FII/BDR valuation policies" round: the
    # corporate DFP question set ran over EVERY issuer — a bank wore an
    # EV/EBITDA that is a category error (the bank balance sheet does
    # not separate operational debt), a FII got the DFP walk it never
    # files (FIIs report via FNET, not DFP/ITR), and a BDR got BR DFP
    # formulas over a foreign issuer. The registry lives in
    # webui/services/empresa/issuer_policy.py (ONE home); this gate is the
    # Valuation side of it:
    #   · bank       → the corporate EV/EBITDA · EV/EBIT · EV · net-debt
    #                  multiples are FENCED with the honest note (P/VP ·
    #                  ROE · NIM · cost-to-income read);
    #   · fii · bdr  → the class's OWN question set answers every
    #                  subtab (the BR DFP ratios walk never runs);
    #   · corporate  → today's full set, byte-unchanged (the fail-open
    #                  default — an unknown issuer never loses the
    #                  ratios it reads today).
    # Every payload carries the ``issuer_policy`` field (class · source
    # · question_set · fenced · note — the honest provenance).

    @staticmethod
    def _issuer_policy(tk: str) -> dict[str, Any]:
        """The policy read — NEVER raises (the registry's own floor is
        the corporate fail-open; this is the belt under it for an
        import-time failure)."""
        try:
            from webui.services.empresa.issuer_policy import issuer_policy_for
            return issuer_policy_for(tk)
        except Exception:
            return {"class": "corporate", "label": "Empresa",
                    "source": "fail-open:unknown",
                    "question_set": [], "fenced": [], "note": ""}

    @staticmethod
    def _cell_label(cell: Any) -> str:
        """A table/heatmap first-column cell's label ({"text"} dicts and
        plain strings — the two col-0 shapes the builders emit)."""
        if isinstance(cell, dict):
            return str(cell.get("text") or "")
        return str(cell or "") if cell is not None else ""

    @classmethod
    def _fence_chart(cls, sec: dict, fence: frozenset[str]) -> dict:
        """A chart section's labels + datasets filtered pairwise (the
        comparativo charts ride the fenced labels as their dataset
        names — the EV/EBITDA bar drops with the family)."""
        cd = sec.get("chart_data")
        if not isinstance(cd, dict):
            return sec
        data = cd.get("data")
        if not isinstance(data, dict):
            return sec
        labels, datasets = data.get("labels"), data.get("datasets")
        if (not isinstance(labels, list) or not isinstance(datasets, list)
                or len(labels) != len(datasets) or len(labels) < 2):
            return sec
        keep = [i for i, lb in enumerate(labels)
                if cls._cell_label(lb) not in fence]
        if len(keep) == len(labels):
            return sec
        sec = {**sec, "chart_data": {
            **cd, "data": {
                **data,
                "labels": [labels[i] for i in keep],
                "datasets": [datasets[i] for i in keep],
            }}}
        return sec

    @classmethod
    def _blank_fenced_pairs(cls, row: list, fence: frozenset[str]) -> list:
        """[1.0.0.42] The grouped-heatmap fence: a fenced metric cell
        (metric-flagged, on any column) blanks its label + value PAIR
        in place — the row's other groups keep their cards."""
        out: list = []
        skip_value = False
        for cell in row:
            if skip_value:
                skip_value = False
                continue                    # the fenced pair's value
            if (isinstance(cell, dict) and cell.get("metric")
                    and cls._cell_label(cell) in fence):
                out.append({"text": "—", "metric": True})
                out.append({"text": "—", "bg": "", "color": ""})
                skip_value = True
                continue
            out.append(cell)
        return out

    @classmethod
    def _fence_sections(cls, sections: list[dict],
                        fence: frozenset[str]) -> list[dict]:
        """The generic fence pass over one section list — table rows,
        heatmap rows, ratio_grid items, two_column rows and chart
        labels/datasets each drop their fenced entries (a fenced
        section that empties out disappears whole).

        [1.0.0.42] THE GROUPED-HEATMAP HALF: the Valuation overview's
        heatmap is now FOUR métrica+valor groups side by side
        (metric-flagged label cells on the even columns) — a fenced
        label there blanks its OWN pair in place instead of dropping
        the row (the old drop took ROIC, Margem EBITDA and Dividend
        Yield down with a bank's EV/EBITDA)."""
        out: list[dict] = []
        for sec in sections:
            t = sec.get("type")
            if t in ("table", "heatmap") and isinstance(
                    sec.get("rows"), list):
                rows = []
                for r in sec["rows"]:
                    if not (isinstance(r, list) and r):
                        rows.append(r)
                        continue
                    grouped = any(isinstance(c, dict) and c.get("metric")
                                  for c in r)
                    if grouped:
                        rows.append(cls._blank_fenced_pairs(r, fence))
                    elif cls._cell_label(r[0]) in fence:
                        continue        # the classic shape — drop row
                    else:
                        rows.append(r)
                if len(rows) != len(sec["rows"]) or any(
                        a is not b for a, b in zip(rows, sec["rows"])):
                    sec = {**sec, "rows": rows}
            elif t == "heatmap_boxes" and isinstance(
                    sec.get("boxes"), list):
                # [1.0.0.47] THE DCF+TIR TABLE'S OWN BOXES — a fenced
                # label blanks ITS OWN pair in place (the grouped
                # heatmap's rule, ported to the boxed shape)
                boxes = []
                for b in sec["boxes"]:
                    if not isinstance(b, dict):
                        boxes.append(b)
                        continue
                    brows = []
                    for row in (b.get("rows") or []):
                        if (isinstance(row, list) and row
                                and isinstance(row[0], dict)
                                and cls._cell_label(
                                    row[0].get("text")) in fence):
                            brows.append([{"text": "—",
                                           "metric": True}, "—"])
                        else:
                            brows.append(row)
                    boxes.append({**b, "rows": brows})
                sec = {**sec, "boxes": boxes}
            elif t == "ratio_grid" and isinstance(
                    sec.get("categories"), list):
                cats = []
                for cat in sec["categories"]:
                    items = (cat.get("items") or []) if isinstance(
                        cat, dict) else []
                    kept = [it for it in items
                            if not (isinstance(it, dict)
                                    and cls._cell_label(
                                        it.get("label")) in fence)]
                    cats.append({**cat, "items": kept}
                                 if isinstance(cat, dict) else cat)
                sec = {**sec, "categories": cats}
            elif t == "two_column":
                for side in ("left_rows", "right_rows"):
                    rows = sec.get(side)
                    if isinstance(rows, list):
                        kept = [r for r in rows
                                if not (isinstance(r, dict)
                                        and cls._cell_label(
                                            r.get("label")) in fence)]
                        if len(kept) != len(rows):
                            sec = {**sec, side: kept}
            elif t == "kpi_boxes" and isinstance(
                    sec.get("boxes"), list):
                # [1.0.0.49] THE BOXES ROUND'S OWN FENCE — the same
                # drop-the-row rule two_column owns (a fenced KPI row
                # disappears from its box; the box keeps the rest)
                boxes = []
                for b in sec["boxes"]:
                    if not isinstance(b, dict):
                        boxes.append(b)
                        continue
                    rows = b.get("rows")
                    if isinstance(rows, list):
                        kept = [r for r in rows
                                if not (isinstance(r, dict)
                                        and cls._cell_label(
                                            r.get("label")) in fence)]
                        b = {**b, "rows": kept}
                    boxes.append(b)
                sec = {**sec, "boxes": boxes}
            elif t == "chart":
                sec = cls._fence_chart(sec, fence)
            out.append(sec)
        return out

    def _policy_note_section(self, pol: dict[str, Any],
                             r: dict[str, Any] | None = None) -> dict:
        """The honest one-line note AS a section — the class's question
        set (value when computable, fonte when not) + the fenced family
        ("não se aplica" + the why). Renders with the generic table
        renderer, zero client work."""
        rows: list[list[Any]] = []
        seen: set[str] = set()
        for q in pol.get("question_set") or []:
            label, fonte = q.get("label", ""), q.get("fonte", "")
            raw = (r or {}).get(q.get("key", ""))
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                from skills.cvm.valuation.report._helpers import _fmt
                spec = "pct" if q.get("key") == "roe" else "num"
                cell: Any = _fmt(raw, spec)
            else:
                cell = "—"
            rows.append([{"text": label, "tooltip": "Fonte: " + fonte},
                         cell, fonte])
            seen.add(label)
        for f in pol.get("fenced") or []:
            if f.get("label") in seen:
                continue   # one row per displayed family label
            seen.add(f["label"])
            rows.append([{"text": f.get("label", ""),
                          "tooltip": f.get("why", "")},
                         "— Não aplicável", f.get("why", "")])
        return {
            "type": "table",
            "title": f"Política de avaliação — {pol.get('label', '')}",
            "description": pol.get("note") or "",
            "columns": ["Leitura", "Valor", "Fonte / Por quê"],
            "rows": rows,
        }

    # ── [1.0.0.19] the FII/BDR question-set payloads (every subtab
    # answers the class's OWN set — the corporate DFP ratios walk never
    # runs on these issuers) ───────────────────────────────────────────────
    def _class_question_set_payload(self, tk: str, pol: dict[str, Any],
                                     sub: str) -> dict[str, Any]:
        """Shape the class question set per subtab renderer: FLAT
        (kpis + sections) for overview/intrinsic/red_flags, GROUPED for
        multiples/fundamentals, the metrics variant for all."""
        if pol["class"] == "fii":
            kpis, sections = self._fii_question_set(tk, pol)
        else:
            kpis, sections = self._bdr_question_set(tk, pol)
        name = f"O que ler — {pol['label']}"
        if sub in ("multiples", "fundamentals"):
            return {"ticker": tk, "status": "ok", "issuer_policy": pol,
                    "groups": [{"name": name, "sections": sections}]}
        if sub == "all":
            metrics = [{"label": k.get("label", ""),
                        "value": k.get("value", ""),
                        "tooltip": k.get("tooltip", "")}
                       for k in kpis]
            return {"ticker": tk, "status": "ok", "issuer_policy": pol,
                    "groups": [{"name": name, "metrics": metrics}]}
        return {"ticker": tk, "status": "ok", "issuer_policy": pol,
                "kpis": kpis, "sections": sections}

    def _fii_question_set(self, tk: str,
                          pol: dict[str, Any]) -> tuple[list, list]:
        """The FII's own reads: P/VP · DY (12M) · NAV · vacância — the two
        the repo can answer honestly TODAY (cotação + proventos B3) are
        computed; the FNET-sourced ones render the honest empty naming
        the fonte (no FNET surface exists in the repo yet — the roadmap
        wires it when the source lands)."""
        from skills.cvm.valuation.report._helpers import _fmt
        price = price_br = dpa = dy = None
        try:
            from skills.cvm.calculations.snapshot import resolve_snapshot
            snap = resolve_snapshot(tk) or {}
            price = snap.get("price")
            price_br = snap.get("price_date_br") or None
        except Exception:
            price = price_br = None
        try:
            from datetime import date as _d
            from skills.cvm.calculations.engines.dividends import (
                dividends_at)
            dpa = dividends_at(tk, _d.today().isoformat())
        except Exception:
            dpa = None
        if isinstance(dpa, (int, float)) and price:
            dy = dpa / price

        def _v(raw, spec):
            return _fmt(raw, spec) if raw is not None else "—"

        kpis = [
            {"label": "Preço", "value": _v(price, "brl_full"),
             "tooltip": "Cotação do fundo — último fechamento disponível"
                        + (f" ({price_br})" if price_br else "") + "."},
            {"label": "Dividend Yield (12M)", "value": _v(dy, "pct"),
             "tooltip": self._BASIS_TOOLTIPS.get(
                 "dpa", "Rendimentos 12M ÷ preço — janela ancorada na "
                        "data com, só renda, ajustada por desdobramentos.")},
            {"label": "P/VP", "value": "—",
             "tooltip": "P/VP = Preço ÷ valor patrimonial por cota "
                        "(NAV). Fonte: relatório gerencial/FNET — ainda "
                        "não sincronizada no BraFin."},
        ]
        sections = [
            {"type": "table",
             "title": f"O que se lê em um FII — {tk}",
             "description": pol.get("note") or "",
             "columns": ["Leitura", "Valor", "Fonte"],
             "rows": [
                 ["P/VP", "—",
                  "Relatório gerencial/FNET — ainda não sincronizada no "
                  "BraFin"],
                 ["Dividend Yield (12M)", _v(dy, "pct"),
                  "Proventos B3 + cotações"],
                 ["NAV por cota", "—",
                  "FNET — ainda não sincronizada no BraFin"],
                 ["Vacância", "—",
                  "FNET — ainda não sincronizada no BraFin"],
             ]},
            {"type": "table",
             "title": "Por que não há múltiplos corporativos aqui",
             "description": (
                 "O conjunto corporativo (P/L, EV/EBITDA, EV/EBIT, "
                 "dívida líquida/EBITDA, margens e giros) descreve uma "
                 "operadora — um fundo imobiliário não publica DFP/ITR, "
                 "e essas fórmulas nunca rodam sobre ele."),
             "columns": ["Leitura", "Status"],
             "rows": [
                 ["P/L · EV/EBITDA · EV/EBIT · Dív. Líq./EBITDA",
                  "— Não aplicável a FII"],
             ]},
        ]
        return kpis, sections

    def _bdr_question_set(self, tk: str,
                          pol: dict[str, Any]) -> tuple[list, list]:
        """The BDR's own reads: the underlying + sibling classes + the
        receipt's own quotes/proventos. The BR DFP formulas never run on
        the foreign issuer (the roadmap's rule) — and the underlying's
        fundamentals honestly say they are out of the repo's scope."""
        from skills.cvm.valuation.report._helpers import _fmt
        price = price_br = None
        try:
            from skills.cvm.calculations.snapshot import resolve_snapshot
            snap = resolve_snapshot(tk) or {}
            price = snap.get("price")
            price_br = snap.get("price_date_br") or None
        except Exception:
            price = price_br = None
        und = pol.get("underlying") or "—"
        corp = pol.get("corp_name") or ""
        siblings = pol.get("siblings") or []
        und_txt = f"{corp} ({und})".strip() if corp else und

        def _v(raw, spec):
            return _fmt(raw, spec) if raw is not None else "—"

        kpis = [
            {"label": "Subjacente", "value": und_txt,
             "tooltip": "O ativo estrangeiro que o recibo representa "
                        "(Cadastro de instrumentos B3)."},
            {"label": "Classes BDR", "value": str(len(siblings) + 1),
             "tooltip": "Classes BDR do mesmo subjacente no catálogo "
                        "da B3 (incluindo esta)."},
            {"label": "Preço do BDR", "value": _v(price, "brl_full"),
             "tooltip": "Cotação do recibo — último fechamento "
                        "disponível"
                        + (f" ({price_br})" if price_br else "") + "."},
        ]
        rows: list[list[Any]] = [
            ["Ativo subjacente", und_txt,
             "Cadastro de instrumentos B3 (instruments.db)"],
            ["Classes BDR do mesmo subjacente", tk + " (esta classe)",
             "Cadastro de instrumentos B3 (instruments.db)"],
        ]
        for sib in siblings:
            rows.append([
                "↳ Classe BDR irmã",
                {"text": sib["ticker"], "link": f"/webui/company/{sib['ticker']}"},
                sib.get("corp") or "Cadastro de instrumentos B3",
            ])
        rows.append(["Cotação do recibo (BDR)", _v(price, "brl_full"),
                     "Cotações B3"])
        rows.append(["Proventos pagos ao BDR",
                     {"text": "Ver aba Proventos",
                      "link": f"/webui/company/{tk}/proventos"},
                     "Proventos B3"])
        rows.append(["Fundamentos do subjacente", "— fora do escopo",
                     "Sem fonte internacional sincronizada no BraFin"])
        sections = [
            {"type": "table",
             "title": f"O que se lê em um BDR — {tk}",
             "description": pol.get("note") or "",
             "columns": ["Leitura", "Valor", "Fonte"],
             "rows": rows},
        ]
        return kpis, sections

    # ── [v1.28.9] payload cache (the financials v1.26.1 pattern) ──────────
    # ValuationService had NO payload cache — unlike FinancialsService
    # (_NS_OVERVIEW) or the comparison/screener webui_payloads caches —
    # so every visit re-ran the full 37-metric ratios walk (softened
    # only by the per-engine DB cache, which the ITR/DFP-fingerprint
    # mixup kept invalidating — see data_sources/_cache.py [v1.28.9]).
    # Now every subtab payload is stored whole under the composite
    # DFP+ITR × COTAHIST fingerprint: repeat visits are a single row
    # read, and new demonstrações or cotações rebuild automatically.

    @staticmethod
    def _fingerprint(tk: str) -> str | None:
        """Composite DFP+ITR × COTAHIST fingerprint (None → skip cache)."""
        try:
            from data_sources import cache as _dc
            return _dc.webui_fingerprint(tk)
        except Exception:
            return None

    @staticmethod
    def _cache_note(cached_at: str | None) -> str | None:
        """PT-BR provenance line for a cache hit (None when not a hit)."""
        if not cached_at:
            return None
        ts = str(cached_at)
        try:
            from datetime import datetime as _dt
            ts = _dt.fromisoformat(ts).strftime("%d/%m/%Y %H:%M")
        except Exception:
            pass
        return (f"Pré-calculado em {ts} — os indicadores só mudam com "
                "novas demonstrações (DFP/ITR) ou cotações; recalculam "
                "automaticamente após a sincronização.")

    def _cached_payload(self, namespace: str, ticker: str, build) -> dict[str, Any]:
        """webui_payloads read-through for one subtab payload.

        Hit → the stored JSON + the ⚡ cache_note; miss → build() and
        store (only when the build carries no _error — errors are never
        cached, so a transient failure always retries).
        """
        tk = (ticker or "").upper()
        fp = self._fingerprint(tk)
        if fp:
            try:
                from data_sources import cache as _dc
                cached = _dc.get_webui_payload(namespace, tk, fp)
            except Exception:
                cached = None
            if cached is not None:
                note = self._cache_note(cached.pop("_cached_at", None))
                if note:
                    cached["cache_note"] = note
                return cached
        result = build()
        if fp and isinstance(result, dict) and "_error" not in result:
            try:
                from data_sources import cache as _dc
                _dc.set_webui_payload(namespace, tk, fp, result)
            except Exception:
                pass
        return result

    # ── subtab 1: Visão Geral ───────────────────────────────────────────────

    # KPI label → tooltip (labels come from build_overview_kpis).
    _KPI_TOOLTIPS = {
        "P/L": "lpa", "P/VPA": "vpa", "EV/EBITDA": "ev_ebitda",
        "Dividend Yield": "dpa", "ROE": "roe",
    }

    def overview(self, ticker: str) -> dict[str, Any]:
        """KPI cards + heatmap + radar + two-column blocks.

        [v1.28.9] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload.
        """
        # [WebUI 2.0.1] Namespace bumped (valuation_overview → _v2): the
        # payload's shape changed (the Dividend Yield row's yield-ladder
        # chip + the heatmap's ROA row and metric-name formula tooltips),
        # and every pre-2.0.1 cached row is stale by shape — a hit would
        # serve the old chip-less/ROA-less payload (the DPA-chip-missing
        # report was exactly this class of staleness).
        # [WebUI 2.0.3] Namespace bumped again (_v2 → _v3): the KPI cards'
        # P/L · P/VPA · EV/EBITDA + the Mercado rows' P/L · P/VPA ·
        # EV/EBITDA · PSR + the Per-share LPA · VPA rows gained the
        # multiples-family chips — pre-2.0.3 cached payloads are chip-less
        # for those rows.
        # [WebUI 2.0.4] Bumped again (_v3 → _v4): the Dividend Yield KPI
        # card + the Per-share RPA row gained their chips (the yield
        # ladder + the new RPA ladder).
        # [v2.0.9] Bumped again (_v4 → _v5): value_num + spec on the
        # KPI cards (the .xlsx export's Visão Geral sheet writes NATIVE
        # numeric cells now, the review round's finding — the workbook
        # opened all-text).
        # [1.0.0.19] Bumped again (_v5 → _v6): the issuer-classification
        # policy gate — every payload carries ``issuer_policy`` and the
        # bank fence drops the EV/EBITDA-family surfaces (a pre-bump
        # cached bank row would keep serving the fenced-out cards).
        # [1.0.0.49] Bumped again (_v6 → _v7): THE BOXES ROUND — the
        # two two_column blocks became FOUR kpi_boxes sections (the
        # Métricas de Mercado three boxes + the new Dívida Líquida
        # row, the Resultado TTM two boxes, the Balanço/Valores
        # single boxes) and the ticker now rides the ratios dict (the
        # heatmap's latest-available fallback actually runs — a
        # pre-bump cached row would keep serving the blank Margens/
        # Solvência boxes and the two_column tables).
        # [1.0.0.51] Bumped again (_v7 → _v8): THE LAYOUT ROUND — the
        # radar's explanation table (a NEW section beside the chart),
        # the side-by-side markers the renderer reads (Mercado |
        # Resultado, Balanço | Valores — the user's own pairs), and
        # the radar's side_by_side_next flag. A pre-bump cached row
        # would serve the stacked layout with no explanation table.
        # [1.0.0.52] Bumped (_v8 → _v9): THE TABS ROUND.
        # [1.0.0.53] Bumped again (_v9 → _v10): THE TABS ROUND, REVERTED
        # — the user's own follow-up ("you created subtabs, i dont
        # think thats necessary for that page, i just asked you to
        # color code and aligh one table — with those changes still
        # applied, revert to just 1 page"): the payload is FLAT again
        # (no ``tabs`` key — the renderer walks the one page), the
        # 52 styling keeps (the Nota heat cells, the Por quê left
        # column, the pair's card surface). A pre-bump cached row
        # would still carry the 52 tabs shape.
        return self._cached_payload("valuation_overview_v10", ticker,
                                    lambda: self._build_overview(ticker))

    def _build_overview(self, ticker: str) -> dict[str, Any]:
        """KPI cards + heatmap + radar + two-column blocks (the build)."""
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE — a FII/BDR answers its OWN
        # question set (the corporate DFP ratios walk never runs on it);
        # a bank gets the fence below; corporate is byte-today.
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "overview")
        try:
            from skills._base import engine_cache_scope
            from skills.cvm._shared_report.tooltips import get_tooltip as _gt
            from skills.cvm.valuation.report.overview import (
                build_overview_kpis,
                build_overview_sections,
                build_valuation_radar,
                build_valuation_heatmap,
            )
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
                # [1.0.0.49] THE TICKER RIDES THE RATIOS DICT — the 48
                # latest-available fallback (the PGMN3 Margens/Solvência
                # boxes) reads ``ratios_dict["ticker"]`` to walk the
                # *_at readers, but the ratios MODE carries the ticker
                # on the OUTER payload only and _ratios() returns the
                # inner dict — ``_tk`` answered "" and ``_latest``
                # returned (None, "") BEFORE ITS FIRST CANDIDATE DATE
                # (the 48 test passed because its fixture dict carried
                # the ticker by hand; production never injected it —
                # the boxes stayed blank exactly as the user reported).
                r.setdefault("ticker", tk)
                kpis = build_overview_kpis(r)
                blocks = build_overview_sections(r) or []
                radar = build_valuation_radar(r)
                heatmap = build_valuation_heatmap(r)
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        # [v2.0.9] The .xlsx export pair on the overview KPI cards —
        # the same value_num + spec the all-metrics rows ride (the
        # Visão Geral sheet of the workbook goes numeric).
        _OVERVIEW_NUM = {"P/L": ("p_l", "num"), "P/VPA": ("p_vpa", "num"),
                         "EV/EBITDA": ("ev_ebitda", "num"),
                         "Dividend Yield": ("dividend_yield", "pct"),
                         "Market Cap": ("market_cap", "brl"),
                         "ROE": ("roe", "pct")}
        for k in kpis:
            pair = _OVERVIEW_NUM.get(k.get("label", ""))
            if not pair:
                continue
            raw = r.get(pair[0])
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                k["value_num"] = raw
                k["spec"] = pair[1]

        # [WebUI v1.4 fix1] Tooltips on KPI cards (hover → formula).
        for k in kpis:
            if k.get("tooltip"):
                continue
            tip_key = self._KPI_TOOLTIPS.get(k.get("label", ""))
            if tip_key:
                k["tooltip"] = _gt(tip_key)
            elif k.get("label") == "Market Cap":
                k["tooltip"] = "Market Cap = Preço × Total de Ações. Valor de mercado da empresa."

        sections = [s for s in (heatmap, radar) if s] + blocks
        if not sections:
            return {"ticker": tk, "_error": "sem dados de valuation"}

        # [1.0.0.51] THE RADAR'S OWN EXPLANATION TABLE (the user's
        # ask: "create a table explaining the values of the 6 points
        # in the Radar de Valoração — Visão Multidimensional, why
        # each got good or bad grades") — rides SIDE BY SIDE with
        # the chart (the renderer's side_by_side_next flag on the
        # radar + this table right after it)
        _radar_tbl = self._radar_explanation_table(radar)
        if _radar_tbl is not None and radar is not None:
            _ridx = next((i for i, s in enumerate(sections)
                          if s is radar), None)
            if _ridx is not None:
                radar["side_by_side_next"] = True
                sections.insert(_ridx + 1, _radar_tbl)

        # [1.0.0.51] THE SIDE-BY-SIDE PAIRS (the user's layout list:
        # "Métricas de Mercado and Resultado (TTM) tables and boxes,
        # side by side - all 5 boxes" · "Balanço Patrimonial and
        # Valores por Ação boxes side by side") — the renderer's own
        # layout mechanism (the same one the macro families ride),
        # grouped by pair so each row carries exactly its two
        # sections (and collapses to tabs on the phone)
        _SBS_PAIRS = {"Métricas de Mercado": "mercado-resultado",
                      "Resultado (TTM)": "mercado-resultado",
                      "Balanço Patrimonial": "balanco-valores",
                      "Valores por Ação": "balanco-valores"}
        for s in blocks:
            g = _SBS_PAIRS.get(str(s.get("title") or ""))
            if g:
                s["layout"] = "side-by-side"
                s["sbs_group"] = g

        # [1.0.0.19] THE BANK FENCE — the EV/EBITDA-family cards, rows
        # and heatmap entries drop with the honest note naming what a
        # bank reads instead (corporate: the fence is empty, nothing
        # moves — the payload below is byte-today + the policy field).
        from webui.services.empresa.issuer_policy import fenced_labels
        fence = fenced_labels(pol)
        if fence:
            kpis = [k for k in kpis
                    if k.get("label") not in fence]
            sections = self._fence_sections(sections, fence)
            sections.insert(0, self._policy_note_section(pol, r))
        # [1.0.0.45] THE FOUR BOXES (the user's ask: the heatmap's four
        # column groups are EACH ITS OWN BOX — the continuous
        # 8-column table read as one squeezed grid). The fence above
        # blanks its pairs FIRST; the split keeps whatever survived.
        sections = [self._heatmap_boxes(s) if s and s.get("type")
                    == "heatmap" else s for s in sections]
        # [1.0.0.52] THE VALUATION PAGE'S OWN TABS (the user's ask,
        # second round — "page still confusing without tabs to each
        # section, to split the content, its harder to check one big
        # page, i prefer with tabs, with everything in their place"):
        # the overview payload rode as TABS (Indicadores · Radar ·
        # Mercado & Resultado · Balanço & Ações).
        # [1.0.0.53] THE REVERT — the user's own follow-up ("you
        # created subtabs, i dont think thats necessary for that
        # page, i just asked you to color code and aligh one table —
        # with those changes still applied, revert to just 1 page"):
        # the TABS key is GONE, the flat sections list is the whole
        # payload again, and the 52 STYLING stays (the radar table's
        # Nota heat cells, the Por quê left column, the pair's card
        # surface — the parts of the round the ask was actually
        # about).
        payload = {"ticker": tk, "status": "ok", "kpis": kpis,
                   "sections": sections, "issuer_policy": pol}
        return payload

    @staticmethod
    def _radar_explanation_table(radar: dict | None) -> dict | None:
        """[1.0.0.51 → 1.0.0.52] the radar's own explanation table — one
        row per axis: the nota (0-100 + conceito), the métrica-chave
        behind it and WHY the grade is what it is (the same
        normalization and thresholds that draw the chart —
        build_valuation_radar's own ledger). None when the radar
        carries no ledger (the builder predates the key or the axes
        answered nothing).

        [1.0.0.52] THE USER'S STYLING ROUND ("make like a box like the
        other tables with grey background etc"; "column Por quê header
        and data are aligned right, make it left"; "color code column
        Nota"): (a) the Nota cell rides the HEAT cell contract — the
        SAME green/amber/red backgrounds the Heatmap de Valuação owns
        (Boa ≥ 70 · Neutra 40-69 · Fraca < 40), so the table reads in
        the page's own color language; (b) the Por quê column rides
        the ``{left: true}`` contract — the header drops the
        right-aligned th-num and the text aligns left under it (the
        long explanation reads as a paragraph, never pushed to the
        far right).

        [1.0.0.54] THE USER'S OWN STYLING ROUND ON THE ROUND ("table
        colors are too bright in column nota — make the color scheme
        like the heatmap, no need to actually set as heatmap with
        explanation to explanation, just the color scheme"; "Métrica-
        chave column, make the indicator name align left and data
        align right like P/L 3,5 / ROE 9,9% / Receita 1A 11,1% — also
        apply respective color scheme to the data VALUE if applied,
        like p/l, roe, etc"): (a) the Nota cells drop the 52 SOLID
        chip fills — the heatmap's own translucent palette rides
        (rgba(…,0.2) bg + the saturated text), the exact scheme the
        Heatmap de Valuação — Indicadores Coloridos wears; (b) the
        métrica-chave cell is a NAME/VALUE pair now — the indicator
        name LEFT, the value RIGHT in one justified line, and the
        VALUE wears the metric's own heat ({kv: {label, value,
        heat}} — the thresholds are the heatmap's, from the radar
        ledger's metric_* keys).

        [1.0.0.55] THE SECOND ROUND ON THE SAME TABLE ("table colors
        are too bright in column nota — just display the score like 35
        or 100 and tooltip with boa, fraca neutra"; "Métrica-chave
        column, instead of heatmap here, apply individual color
        schemes for the metrics if applied, like p/l, roe, etc"):
        (a) the Nota cell is PLAIN text now — no background, no suffix
        — the score alone, and the faixa rides the TOOLTIP
        (Boa/Neutra/Fraca + the régua the chart reads);
        (b) the métrica-chave value wears the metric's OWN
        Google-Sheets ladder (P/L → multiples' hill, ROE → the
        profitability blues, Liq. corrente → liquidity, D/E →
        leverage, Marg. líq. → margins; Receita 1A owns no ladder and
        stays plain — "if applied"), the same chips the Comparação
        grid wears, with the ladder's range on the tooltip.

        [1.0.0.56] THE USER'S OWN CORRECTION ON THE 55 READ ("keep
        nota with heatmap color scheme, i didnt say to remove it, i
        said just to display the score and add tooltip"; "no need of
        tooltip for column eixo"): BOTH live together now — the Nota
        cell keeps the 55 SCORE-ONLY text + tooltip AND wears the 54
        translucent heatmap palette again (the same {bg, color} the
        Heatmap de Valuação wears — Boa ≥ 70 green · Neutra 40-69
        amber · Fraca < 40 red), and the Eixo column drops its
        tooltip ("O eixo do radar" said nothing the column's own name
        didn't)."""
        if not radar or not radar.get("explanation"):
            return None
        # [1.0.0.56] THE HEATMAP PALETTE IS BACK ON THE NOTA CELL —
        # the 55 round over-read "just display the score" as "drop the
        # color too"; the user's own words this round: "keep nota with
        # heatmap color scheme, i didnt say to remove it". The 54
        # translucent scheme (rgba bg + the saturated text) rides WITH
        # the 55 score-only text + the faixa tooltip — the score, the
        # band AND the régua all readable at once.
        _BAND_HEAT = {
            "Boa":   {"bg": "rgba(34,197,94,0.2)", "color": "#16a34a"},
            "Neutra": {"bg": "rgba(245,158,11,0.2)", "color": "#d97706"},
            "Fraca": {"bg": "rgba(220,38,38,0.2)", "color": "#dc2626"},
        }
        rows: list[list] = []
        for e in radar["explanation"]:
            nota = str(e.get("score", "—"))
            band = str(e.get("band") or "—")
            heat = _BAND_HEAT.get(band)
            nota_cell = {
                "text": nota,
                "tooltip": (band + " — a régua do radar: "
                            "Boa ≥ 70 · Neutra 40-69 · Fraca < 40"),
            }
            if heat:
                nota_cell["heat"] = heat
            # [1.0.0.54] the métrica-chave cell — NAME LEFT, VALUE
            # RIGHT. [1.0.0.55] the value wears the metric's OWN
            # ladder (the 54 round painted the radar's own
            # green/amber/red; the user asked for the individual
            # schemes "like p/l, roe, etc" — the same chips the
            # Comparação grid wears), and the ladder's own range rides
            # the tooltip so the pastel explains itself.
            _lbl = e.get("metric_label")
            _val = e.get("metric_value")
            _heat = e.get("metric_heat")
            if _lbl is not None and _val is not None:
                metric_cell = {
                    "text": f"{_lbl} {_val}",
                    "left": True,
                    "kv": {"label": str(_lbl), "value": str(_val),
                           "heat": _heat,
                           "range": (_heat.get("range")
                                     if isinstance(_heat, dict) else None)},
                }
            else:
                metric_cell = str(e.get("metric", "—"))
            rows.append([
                # [1.0.0.56] THE EIXO TOOLTIP IS GONE (the user: "no
                # need of tooltip for column eixo" — the column's own
                # name says what it is)
                {"text": str(e.get("axis", "")), "metric": True},
                nota_cell,
                metric_cell,
                # [1.0.0.52] the Por quê column reads LEFT — the
                # explanation is a paragraph, never a right-aligned
                # number (the {left: true} contract the generic table
                # renderer already owns)
                {"text": str(e.get("why", "")), "left": True},
            ])
        return {
            "type": "table",
            "title": "Radar — por que cada nota",
            "description": (
                "A mesma régua do gráfico: Boa ≥ 70 · Neutra 40-69 · "
                "Fraca < 40. Cada eixo escala a métrica-chave até o seu "
                "teto — a nota diz onde a empresa caiu na régua."),
            "columns": ["Eixo", "Nota", "Métrica-chave", "Por quê"],
            "rows": rows,
        }

    def _heatmap_boxes(self, heat: dict | None) -> dict | None:
        """[1.0.0.45] the grouped heatmap → four one-group boxes
        (``type: "heatmap_boxes"``): each métrica+valor column pair of
        the 44 table becomes its own card the renderer grids — the
        fence already ran over the original rows.
        [1.0.0.49] THE DOUBLE-MULTIPLIED INDEX, fixed — the pair loop
        walks the columns TWO AT A TIME (gi = 0, 2, 4, 6 — each
        group's LABEL column index), so a group's cells sit at
        row[gi] and row[gi+1]; the 45 shape read row[2·gi] (0, 4, 8,
        12): the second box carried the THIRD group's cells
        mislabeled, and the third and fourth boxes read past the
        row's own end and rendered EMPTY. That is the user's
        three-report blank Margens / Solvência · Renda exactly —
        the "Rentabilidade" box showed the Margens cells, "Margens"
        and "Solvência · Renda" showed nothing at all — and the 48
        latest-available fallback never ran to mask it (the
        ticker seam, fixed this round too)."""
        if not heat:
            return None
        cols = list(heat.get("columns") or [])
        boxes: list[dict] = []
        for gi in range(0, len(cols) - 1, 2):
            rows = []
            for row in heat.get("rows") or []:
                # [1.0.0.50] z.ai's F-5 on the 49 reviews — the guard
                # asks only for the LABEL column: a row carrying the
                # label but missing the value emits the pair with the
                # honest "—" (the 49 guard `<= gi + 1` dropped the
                # whole pair and left the `else "—"` pad below
                # unreachable — a short row was a MISSING row)
                if not isinstance(row, list) or len(row) <= gi:
                    continue
                m = row[gi]
                v = row[gi + 1] if len(row) > gi + 1 else "—"
                rows.append([m, v])
            boxes.append({"label": cols[gi], "rows": rows})
        if not boxes:
            return None
        out = {k: v for k, v in heat.items()
               if k not in ("type", "columns", "rows")}
        out["type"] = "heatmap_boxes"
        out["boxes"] = boxes
        return out

    # ── subtab 2: Múltiplos ─────────────────────────────────────────────────

    # [WebUI v1.4 fix2] Section title prefix → subtab group (mirrors the
    # static dashboard's multiples split). Unmatched sections land in a
    # trailing "Outros" group so future builder sections still render.
    # [v1.7.2] New prefixes: the per-group history chart titles
    # ("P/L, LPA, …", "Preço/Balanço", "Ativo/Preço …") and the per-share
    # sections, so leftover bucketing still routes them correctly.
    _MULTIPLES_GROUPS = ["Preço", "EBIT/EBITDA", "EV", "Menos Comuns"]

    @classmethod
    def _multiples_group_of(cls, title: str) -> str:
        t = (title or "").lower()
        if (t.startswith("múltiplos de preço") or t.startswith("histórico")
                or t.startswith("p/l, lpa") or t.startswith("valores por ação")
                or t.startswith("per-share")):
            return "Preço"
        if t.startswith("múltiplos ebit"):  # covers EBIT and EBITDA
            return "EBIT/EBITDA"
        if t.startswith("múltiplos ev"):
            return "EV"
        if (t.startswith("múltiplos menos comuns") or t.startswith("preço/balanço")
                or t.startswith("ativo/preço")):
            return "Menos Comuns"
        return "Outros"

    def multiples(self, ticker: str) -> dict[str, Any]:
        """Grouped multiple tables + comparativo charts + 5Y history charts.

        [v1.28.9] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload. The build details live on
        _build_multiples.
        [WebUI 2.0.3] Namespace bumped (valuation_multiples → _v2): the
        Preço/EBIT/EBITDA/EV tables' Valor cells + the Per-share LPA/
        VPA/DPA rows gained the multiples-family chips.
        [WebUI 2.0.4] Bumped again (_v2 → _v3): P/FCO + P/FCF gained
        their designed hills, the Per-share table's columns read
        straight (the rbpa/cgpa/dbpa/apa/ppa swap fix — Valor (R$) now
        the TRUE per-share, Preço/Valor the P/ multiple with its chip)
        + the DPA row's Preço/Valor became the Dividend Yield.
        [WebUI v2.0.5] Bumped again (_v3 → _v4): the EV table's EV/Sales
        + EV/FCF rows gained their designed hills + the Per-share
        table's Valor (R$) cells gained the per-share ladders (CGPA the
        p_capital_giro.png hill, the user's reference for the row).
        [1.0.0.19] Bumped again (_v4 → _v5): the issuer-classification
        policy gate — ``issuer_policy`` on the payload + the bank fence
        on the EBIT/EBITDA + EV groups and their rows (a FII/BDR
        answers its own question set here too).
        """
        return self._cached_payload("valuation_multiples_v5", ticker,
                                    lambda: self._build_multiples(ticker))

    def _build_multiples(self, ticker: str) -> dict[str, Any]:
        """The multiples build (see multiples() for the payload layout).

        [WebUI v1.4 fix2] Payload grouped for the client's nested subtabs
        — Preço (table + comparativo chart + 5Y history), EBIT/EBITDA
        (EBIT + EBITDA tables), EV (table + chart), Menos Comuns —
        matching the static dashboard's organization.
        [WebUI v1.7.2] Static-dashboard parity for the missing pieces:
        the per-group 5Y HISTORY charts (Preço: "P/L, LPA, P/VP, VPA" +
        "Múltiplos de Preço" dual-axis; EBIT/EBITDA: "Múltiplos EBIT" +
        "Múltiplos EBITDA"; Menos Comuns: "Preço/Balanço" +
        "Ativo/Preço e Alavancagem") AND the Per-share Values (R$) table
        + Valores por Ação — Comparativo chart (build_per_share_sections
        — was missing from the WebUI payload entirely). Layout pairing is
        explicit (see _assemble_multiples_groups); the old monthly-
        downsampled "Histórico 5 Anos" chart is GONE (superseded — every
        metric it showed now has a richer per-group history chart, and
        the reference dashboard has no such chart).
        """
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE (see _build_overview).
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "multiples")
        try:
            from skills._base import engine_cache_scope
            from skills.cvm.valuation.report.multiples import (
                build_multiples_sections, build_per_share_sections)
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
                sections = build_multiples_sections(r) or []
                per_share = build_per_share_sections(r) or []
                hists = self._multiples_history_charts(tk)
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        groups = self._assemble_multiples_groups(sections, per_share, hists)
        if not groups:
            return {"ticker": tk, "_error": "sem dados de múltiplos"}

        # [1.0.0.19] THE BANK FENCE — the whole EBIT/EBITDA and EV
        # groups drop (a bank's EBITDA is not an operating measure);
        # the remaining groups' fenced ROWS drop too (the Preço table's
        # P/EBIT · P/EBITDA rows) and the honest policy note rides
        # FIRST as its own group. Corporate: nothing moves.
        from webui.services.empresa.issuer_policy import (
            fenced_groups as _fg, fenced_labels as _fl)
        fence_groups, fence = _fg(pol), _fl(pol)
        if fence_groups or fence:
            groups = [g for g in groups
                      if g.get("name") not in fence_groups]
            for g in groups:
                g["sections"] = self._fence_sections(
                    g.get("sections") or [], fence)
            groups = [g for g in groups if g.get("sections")]
            groups.insert(0, {
                "name": "Política",
                "sections": [self._policy_note_section(pol, r)]})
        return {"ticker": tk, "status": "ok", "groups": groups,
                "issuer_policy": pol}

    # The 6 per-group history builders (skills/cvm/valuation/report/
    # history_charts.py). Each returns None when the company lacks history
    # for that metric family — dropped per chart, the rest still renders.
    _HISTORY_CHART_BUILDERS = (
        ("pl_lpa", "build_pl_lpa_pvp_vpa_history_chart"),
        ("price_multiples", "build_price_multiples_history_chart"),
        ("ebit", "build_ebit_multiples_history_chart"),
        ("ebitda", "build_ebitda_multiples_history_chart"),
        ("price_balance", "build_price_to_balance_history_chart"),
        ("asset_price", "build_asset_to_price_history_chart"),
    )

    def _multiples_history_charts(self, tk: str) -> dict[str, dict]:
        """5Y history chart sections per group (static dashboard parity).

        The builders also emit `price_full_labels` / `price_full_datasets`
        / `price_full_data` — full-array duplicates the static dashboard's
        filterPriceChart needs because it MUTATES chart_data. The WebUI
        client filters from chart_data itself (valChartRange keeps its own
        full copy at mount), so those keys are STRIPPED here — roughly
        halving the JSON payload for these charts.
        `price_range_selector` stays as the flag that renders the
        Tudo/10A/…/1M bar client-side.
        """
        out: dict[str, dict] = {}
        try:
            from skills.cvm.valuation.report import history_charts
        except ImportError:
            return out
        for key, fn_name in self._HISTORY_CHART_BUILDERS:
            fn = getattr(history_charts, fn_name, None)
            if fn is None:
                continue
            try:
                sec = fn(tk)
            except Exception:
                sec = None
            if not sec:
                continue
            for k in ("price_full_labels", "price_full_datasets", "price_full_data"):
                sec.pop(k, None)
            out[key] = sec
        return out

    @classmethod
    def _assemble_multiples_groups(
        cls,
        sections: list[dict],
        per_share: list[dict],
        hists: dict[str, dict],
    ) -> list[dict]:
        """Explicit per-group section order — the reference layout.

        Preço:        [P/L,LPA,P/VP,VPA chart | Múltiplos de Preço chart]
                      [Múltiplos de Preço table | Per-share Values table]
                      [Preço Comparativo chart | Valores por Ação chart]
        EBIT/EBITDA:  [Múltiplos EBIT chart | Múltiplos EBITDA chart]
                      [Múltiplos EBIT table | Múltiplos EBITDA table]
        EV:           [EV table] [EV Comparativo chart]
        Menos Comuns: [Preço/Balanço chart | Ativo/Preço chart] [table]

        Charts pair automatically client-side (consecutive chart sections
        flow into the 2-col fin-charts-grid); TABLE pairs carry
        `pair_with_next` on the first table so the client's val-pair-grid
        renders them side by side. Missing builders (None) degrade
        gracefully — pairs simply render unpaired. Any section the
        explicit takes didn't claim keeps the old prefix bucketing (the
        EV table + comparativo land there).
        """
        def take(secs: list[dict], title: str) -> dict | None:
            for i, s in enumerate(secs):
                if (s.get("title") or "") == title:
                    return secs.pop(i)
            return None

        preco: list[dict] = []
        for key in ("pl_lpa", "price_multiples"):
            if hists.get(key):
                preco.append(hists[key])
        tbl = take(sections, "Múltiplos de Preço")
        ps_tbl = take(per_share, "Per-share Values (R$)")
        if tbl and ps_tbl:
            tbl["pair_with_next"] = True
        if tbl:
            preco.append(tbl)
        if ps_tbl:
            preco.append(ps_tbl)
        comp = take(sections, "Múltiplos de Preço — Comparativo")
        vpa_comp = take(per_share, "Valores por Ação — Comparativo")
        if comp:
            preco.append(comp)
        if vpa_comp:
            preco.append(vpa_comp)

        ebit_group: list[dict] = []
        for key in ("ebit", "ebitda"):
            if hists.get(key):
                ebit_group.append(hists[key])
        ebit_tbl = take(sections, "Múltiplos EBIT")
        ebitda_tbl = take(sections, "Múltiplos EBITDA")
        if ebit_tbl and ebitda_tbl:
            ebit_tbl["pair_with_next"] = True
        if ebit_tbl:
            ebit_group.append(ebit_tbl)
        if ebitda_tbl:
            ebit_group.append(ebitda_tbl)

        menos: list[dict] = []
        for key in ("price_balance", "asset_price"):
            if hists.get(key):
                menos.append(hists[key])
        mc_tbl = take(sections, "Múltiplos Menos Comuns")
        if mc_tbl:
            menos.append(mc_tbl)

        # Leftovers → prefix bucketing (EV table + EV comparativo today;
        # future builder sections stay visible instead of vanishing).
        buckets: dict[str, list[dict]] = {g: [] for g in cls._MULTIPLES_GROUPS}
        buckets["Outros"] = []
        for s in sections + per_share:
            buckets.setdefault(cls._multiples_group_of(s.get("title", "")), []).append(s)
        preco.extend(buckets.pop("Preço"))
        ebit_group.extend(buckets.pop("EBIT/EBITDA"))
        ev_group = buckets.pop("EV", [])
        menos.extend(buckets.pop("Menos Comuns"))
        outros = buckets.pop("Outros", [])

        groups: list[dict] = []
        for name, secs in (("Preço", preco), ("EBIT/EBITDA", ebit_group),
                           ("EV", ev_group), ("Menos Comuns", menos),
                           ("Outros", outros)):
            if secs:
                groups.append({"name": name, "sections": secs})
        return groups

    # ── subtab 3: Valor Intrínseco ──────────────────────────────────────────

    def intrinsic(self, ticker: str) -> dict[str, Any]:
        """DCF + TIR summary + sensitivity table + curve chart.

        [v1.28.9] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload.
        [WebUI 2.0.3] Namespace bumped (valuation_intrinsic → _v2): the
        summary table's P/L · EV/EBITDA rows gained their chips.
        [1.0.0.19] Bumped again (_v2 → _v3): the issuer-classification
        policy gate — ``issuer_policy`` on the payload + the bank fence
        on the summary's EV/EBITDA row (a FII/BDR answers its own
        question set here too).
        """
        # [1.0.0.46] bumped (_v3 → _v4): the Margem de Segurança · TIR ·
        # Earnings Yield cells gained the heatmap heat contract
        # [1.0.0.53] Bumped (_v5 → _v6): ONE MODEL, NOT TWO — the
        # headline DCF now rides the sensitivity Base scenario's
        # 5Y-median normalized model (TTM the labeled fallback) and
        # the row tooltip names the base; a pre-bump cached row
        # would keep serving the old two-number card.
        return self._cached_payload("valuation_intrinsic_v6", ticker,
                                    lambda: self._build_intrinsic(ticker))

    def _build_intrinsic(self, ticker: str) -> dict[str, Any]:
        """The DCF + TIR build (see intrinsic() for the payload layout).

        [1.0.0.45] THE TABLE IS BACK — the user's own report ("you
        deleted the table Valor Intrínseco — DCF + TIR and datas,
        restore it"): the 44 KPI-card layout is gone, the three-group
        table returns (Intrínseco vs Preço · Retorno · Âncoras), now
        with the groups visually separated (``val-grouped`` — a rule
        between the column sets, "3 sets of columns" reading as
        three sets)."""
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE (see _build_overview).
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "intrinsic")
        today = date.today().isoformat()
        try:
            from skills._base import engine_cache_scope
            from skills.cvm.valuation.report.intrinsic import (
                build_dcf_sensitivity_section,
            )
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
                sections: list[dict] = []
                # [1.0.0.53] ONE MODEL, NOT TWO (roadmap #4 — the
                # headline DCF card and the sensitivity table's Base
                # scenario are the SAME number now: the 5Y-median
                # normalized FCF model is canonical, TTM-FCF the
                # LABELED fallback). The label rides the headline
                # row's tooltip — the card names which base it used.
                from skills.cvm.calculations.metrics. \
                    dcf_intrinsic_value import (
                        normalized_fcf_per_share_at,
                        normalized_fcf_blocker_at)
                try:
                    _norm_ok = (normalized_fcf_per_share_at(tk, today)
                                is not None)
                except Exception:
                    _norm_ok = False
                # [1.0.0.54] the fallback names its BLOCKER (claude 1
                # + claude 2 + z.ai on the 53 reviews: the old
                # "histórico < 5 anos" tag was false for the cyclical
                # loss-maker — 5 years of history, fewer than 3
                # POSITIVE-FCF periods — and for the missing-inputs
                # case; the model answers its reason now)
                _blocker = None
                if not _norm_ok:
                    try:
                        _blocker = normalized_fcf_blocker_at(tk, today)
                    except Exception:
                        _blocker = None
                dcf_base = ("5Y mediana normalizada" if _norm_ok
                            else "TTM (fallback — "
                                 f"{_blocker or 'modelo indisponível'})")
                summary = self._intrinsic_summary(r, dcf_base)
                if summary:
                    sections.append(summary)
                sections.extend(build_dcf_sensitivity_section(tk, today) or [])
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        if not sections:
            return {"ticker": tk,
                    "_error": "DCF indisponível (sem FCF/WACC/ações)"}

        # [1.0.0.19] THE BANK FENCE — the summary's EV/EBITDA row drops
        # with the honest policy note in front. Corporate: nothing moves.
        from webui.services.empresa.issuer_policy import fenced_labels
        fence = fenced_labels(pol)
        if fence:
            sections = self._fence_sections(sections, fence)
            sections.insert(0, self._policy_note_section(pol, r))
        return {"ticker": tk, "status": "ok", "sections": sections,
                "issuer_policy": pol}

    def _intrinsic_summary(self, r: dict[str, Any],
                           dcf_base: str = "") -> dict | None:
        """DCF + TIR summary table from the registry's intrinsic metrics.

        [1.0.0.42] THREE GROUPS, SIDE BY SIDE (the user's ask — the
        nine-metric ladder became three métrica+valor sets across the
        card's width):
          Intrínseco vs Preço  DCF · Preço Atual · Margem de Segurança
          Retorno              TIR · Earnings Yield · WACC
          Âncoras              Graham Number · P/L · EV/EBITDA
        [1.0.0.45] restored (the 44 KPI-card round took it away — the
        user's own report: "you deleted the table … restore it"), with
        the ``val-grouped`` class separating the column sets.
        """
        from skills.cvm._shared_report.tooltips import get_tooltip as _gt
        from skills.cvm.valuation.report._helpers import _fmt, _safe_get

        # (label, ratio key, fmt spec, tooltip key or literal text)
        groups: list[tuple[str, list[tuple]]] = [
            ("Intrínseco vs Preço", [
                ("DCF Valor Intrínseco", "dcf_intrinsic_value",
                 "brl_full", ("k", "dcf_intrinsic_value")),
                ("Preço Atual", "price", "brl_full",
                 ("t", "Preço da ação — último fechamento disponível.")),
                ("Margem de Segurança", "dcf_margin_of_safety",
                 "pct", ("k", "dcf_margin_of_safety")),
            ]),
            ("Retorno", [
                ("TIR (ao preço atual)", "irr", "pct", ("k", "irr")),
                ("Earnings Yield", "earnings_yield", "pct",
                 ("t", "Earnings Yield = LPA / Preço = 1/(P/L). "
                       "Retorno anual teórico ao preço atual.")),
                ("WACC", "wacc", "pct", ("k", "wacc")),
            ]),
            ("Âncoras", [
                ("Graham Number", "graham_number", "brl_full",
                 ("k", "graham_number")),
                ("P/L", "p_l", "num", ("k", "lpa")),
                ("EV/EBITDA", "ev_ebitda", "num", ("k", "ev_ebitda")),
            ]),
        ]
        any_val = False
        rows: list[list] = []

        # [1.0.0.46] THE HEAT CELLS — the user's ask ("make it look
        # like what you did in Heatmap de Valuação — Indicadores
        # Coloridos"): the VALUE cells paint their whole background
        # the same {bg, color} way the heatmap's do, one verdict per
        # row (the same palette the heatmap's _heat uses — green
        # good · yellow neutral · red bad). The prices stay uncolored
        # (a price is not a verdict); the ANCHORS keep their chips;
        # every VERDICT cell — Margem de Segurança, TIR vs WACC,
        # Earnings Yield — reads its own threshold.
        _HEAT_G = {"bg": "rgba(34,197,94,0.2)", "color": "#16a34a"}
        _HEAT_Y = {"bg": "rgba(245,158,11,0.2)", "color": "#d97706"}
        _HEAT_R = {"bg": "rgba(220,38,38,0.2)", "color": "#dc2626"}

        def _heat_cell(text: str, heat: dict | None,
                       tooltip: str = "") -> dict:
            # [1.0.0.47] FLATTENED to the heatmap cell's own
            # {text, bg, color, tooltip} shape — the boxes render
            # through the SAME renderer the heatmap's four boxes own
            out = {**{"bg": "", "color": ""}, **(heat or {}),
                   "text": text}
            if tooltip:
                out["tooltip"] = tooltip
            return out

        wacc = _safe_get(r, "wacc")

        def _verdict_cell(key: str, v) -> Any:
            """the row's colored VALUE — the heatmap's own rule,
            per metric."""
            if v is None:
                return "—"
            txt = _fmt(v, spec_of(key))
            if key == "dcf_margin_of_safety":
                if v >= 0.20:
                    h = _HEAT_G
                elif v > 0.0:
                    h = _HEAT_Y
                else:
                    h = _HEAT_R
                return _heat_cell(
                    txt, h,
                    "Margem de Segurança = (DCF − Preço) ÷ Preço — "
                    "verde ≥ 20%, amarelo > 0, vermelho < 0 (o preço "
                    "excede o intrínseco).")
            if key == "irr":
                if wacc is None:
                    return txt
                h = (_HEAT_G if v > float(wacc)
                     else _HEAT_Y if abs(v - float(wacc)) < 0.02
                     else _HEAT_R)
                return _heat_cell(
                    txt, h,
                    "TIR ao preço atual vs WACC — verde: o retorno "
                    "supera o custo de capital; vermelho: não supera.")
            if key == "earnings_yield":
                if v >= 0.08:
                    h = _HEAT_G
                elif v >= 0.04:
                    h = _HEAT_Y
                else:
                    h = _HEAT_R
                return _heat_cell(
                    txt, h,
                    "Earnings Yield = 1/(P/L) — verde ≥ 8%, amarelo "
                    "≥ 4%, vermelho < 4% (comparável à renda fixa).")
            return txt

        def spec_of(key: str) -> str:
            for _, specs in groups:
                for lbl, k, sp, _t in specs:
                    if k == key:
                        return sp
            return "num"

        # [1.0.0.47] THE THREE BOXES (the user's clarification: "when i
        # asked to make it look like what you did in Heatmap de Valuação
        # i meant the BOXES that were added to that table on each of
        # those sets of columns") — the same heatmap_boxes shape the
        # four-group heatmap wears: each column-set is its own bordered
        # card, gridded side by side. The cells keep the 46 verdict
        # coloring ({bg, color} on the whole cell) and the anchors keep
        # their chips; the fence blanks a pair in place, exactly the
        # grouped heatmap's own rule.
        def _pair(label: str, key: str, spec: str, tip: str):
            v = _safe_get(r, key)
            nonlocal any_val
            if v is not None:
                any_val = True
            if key in ("dcf_margin_of_safety", "irr", "earnings_yield"):
                cell = _verdict_cell(key, v)
            elif v is not None:
                chip = self._multiples_chip_for(key, v)
                cell = ({"text": _fmt(v, spec), "chip": chip}
                        if chip else _fmt(v, spec))
            else:
                cell = "—"
            return ({"text": label, "tooltip": tip, "metric": True},
                    cell)

        boxes = []
        for glabel, specs in groups:
            brows = []
            for label, key, spec, (tip_kind, tip_src) in specs:
                tip = _gt(tip_src) if tip_kind == "k" else tip_src
                # [1.0.0.53] the headline DCF row NAMES its base — the
                # 5Y median (canonical) or the TTM fallback — the
                # same label the sensitivity table's note carries
                if key == "dcf_intrinsic_value" and dcf_base:
                    tip = f"{tip} Base FCF: {dcf_base}."
                brows.append(list(_pair(label, key, spec, tip)))
            boxes.append({"label": glabel, "rows": brows})
        if not any_val:
            return None
        return {
            "title": "Valor Intrínseco — DCF + TIR",
            "description": (
                "DCF: fluxo de caixa descontado a 5 anos + valor terminal "
                "(crescimento = IPCA). TIR: taxa de retorno anualizada ao "
                "preço atual."
            ),
            "type": "heatmap_boxes",
            "boxes": boxes,
        }

    def fundamentals(self, ticker: str) -> dict[str, Any]:
        """Rentabilidade / Liquidez e Alavancagem / Eficiência e Crescimento.

        [v1.28.9] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload. The build details live on
        _build_fundamentals.
        [WebUI 2.0.3] Namespace bumped (valuation_fundamentals → _v2):
        the Crescimento 3M/1Y/5Y tables' values gained the margins-ladder
        chips (the user's "also can be applied to crescimento" round).
        [WebUI 2.0.4] Bumped again (_v2 → _v3): the Liquidez/Alavancagem/
        Eficiência labels went Portuguese + the Liquidez items gained
        the uploaded 4-band ladder (Quick Ratio included).
        [WebUI v2.0.5] Bumped again (_v3 → _v4): the Alavancagem grid's
        every row + the Alavancagem Detalhada + the Índices de
        Eficiência table gained their family ladders (the user's round)
        + the Detalhada's Interpretação column now reads the chip's own
        verdict (the old bands contradicted the ladders).
        [1.0.0.19] Bumped again (_v4 → _v5): the issuer-classification
        policy gate — ``issuer_policy`` on the payload + the bank fence
        on the Endividamento grids/charts (a FII/BDR answers its own
        question set here too).
        """
        return self._cached_payload("valuation_fundamentals_v5", ticker,
                                    lambda: self._build_fundamentals(ticker))

    def _build_fundamentals(self, ticker: str) -> dict[str, Any]:
        """The fundamentos build (see fundamentals() for the layout).

        [WebUI v1.4 fix2] Groups render as the client's nested subtabs —
        one pill per group, one sub-pill per subsection:
          - Rentabilidade: Retornos | Margens (each grid+chart + 5Y trend)
          - Liquidez e Alavancagem: Liquidez | Endividamento
          - Eficiência e Crescimento: Eficiência | Crescimento (with the
            3M/1A/5A growth evolution charts)
        """
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE (see _build_overview).
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "fundamentals")
        try:
            from skills._base import engine_cache_scope
            from skills.cvm.valuation.report.profitability import (
                build_profitability_section,
                build_margin_trend_chart,
            )
            from skills.cvm.valuation.report.history_charts import (
                build_roe_trend_chart,
                build_growth_evolution_charts,
            )
            from skills.cvm.valuation.report.liquidity import (
                build_liquidity_leverage_sections,
            )
            from skills.cvm.valuation.report.efficiency import (
                build_efficiency_growth_sections,
            )
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
                prof = build_profitability_section(r) or []
                roe_trend = build_roe_trend_chart(tk)
                margin_trend = build_margin_trend_chart(tk)
                liq_lev = build_liquidity_leverage_sections(r) or []
                # [WebUI v1.5] Annual periods for the growth FALLBACK — the
                # old build_efficiency_growth_sections(r, None) disabled it,
                # so growth rows whose ratios keys were None stayed "—"
                # instead of being computed from the financial statements
                # (the static dashboard always passes the periods).
                annual_periods: list[dict] = []
                try:
                    from skills.cvm.financials.modes.annual import annual as _annual
                    _ap = _annual(company=tk, periods=5)
                    if isinstance(_ap, dict) and _ap.get("status") == "ok":
                        annual_periods = _ap.get("periods") or []
                except Exception:
                    annual_periods = []
                eff_grow = build_efficiency_growth_sections(r, annual_periods) or []
                grow_charts = build_growth_evolution_charts(tk) or []
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        # Profitability builder order: [retornos grid, retornos chart,
        # margens grid, margens chart].
        ret_secs = list(prof[:2])
        if roe_trend:
            ret_secs.append(roe_trend)
        mar_secs = list(prof[2:])
        if margin_trend:
            mar_secs.append(margin_trend)

        def _split_at(sections: list[dict], keyword: str) -> tuple[list[dict], list[dict]]:
            head: list[dict] = []
            tail: list[dict] = []
            split = False
            for s in sections:
                if not split and keyword in (s.get("title") or "").lower():
                    split = True
                (tail if split else head).append(s)
            return head, tail

        liq_secs, lev_secs = _split_at(liq_lev, "alavancagem")
        eff_secs, grow_secs = _split_at(eff_grow, "crescimento")
        grow_secs.extend(grow_charts)

        # [1.0.0.19] THE BANK FENCE — the Endividamento subtab's
        # Dív. Líq./EBITDA · Dív. Líq./EBIT grid items and the Detalhada
        # table's rows drop with the honest policy note at the head of
        # the first subsection. Corporate: nothing moves.
        from webui.services.empresa.issuer_policy import fenced_labels
        fence = fenced_labels(pol)
        if fence:
            ret_secs = self._fence_sections(ret_secs, fence)
            mar_secs = self._fence_sections(mar_secs, fence)
            liq_secs = self._fence_sections(liq_secs, fence)
            lev_secs = self._fence_sections(lev_secs, fence)
            eff_secs = self._fence_sections(eff_secs, fence)
            grow_secs = self._fence_sections(grow_secs, fence)
            for secs in (ret_secs, liq_secs, eff_secs):
                if secs:
                    secs.insert(0, self._policy_note_section(pol, r))
                    break

        groups: list[dict] = []
        if ret_secs or mar_secs:
            groups.append({"name": "Rentabilidade", "subsections": [
                {"name": "Retornos", "sections": ret_secs},
                {"name": "Margens", "sections": mar_secs},
            ]})
        if liq_secs or lev_secs:
            groups.append({"name": "Liquidez e Alavancagem", "subsections": [
                {"name": "Liquidez", "sections": liq_secs},
                {"name": "Endividamento", "sections": lev_secs},
            ]})
        if eff_secs or grow_secs:
            groups.append({"name": "Eficiência e Crescimento", "subsections": [
                {"name": "Eficiência", "sections": eff_secs},
                {"name": "Crescimento", "sections": grow_secs},
            ]})

        if not groups:
            return {"ticker": tk, "_error": "sem dados de fundamentos"}
        return {"ticker": tk, "status": "ok", "groups": groups,
                "issuer_policy": pol}

    # ── subtab 5: Todas as métricas ─────────────────────────────────────────

    # PT-BR display labels for every ratio key (registry + manual).
    # [WebUI 2.0.3] The registry's per-share-shaped keys that the ratios
    # mode actually fills with the RATIO value (apa = P/Ativo, ppa =
    # P/Passivo, dbpa = P/Dívida Bruta, rbpa = P/RB, cgpa = P/CG — the
    # compute_all_ratios overwrite the manual per-share restores never
    # covered) finally say what they carry: the P/ labels. They display
    # as multiples ("num"), not R$ per-share — the old "Ativo por Ação"
    # labels showed "R$ 0,87" under a per-share name.
    _LABELS: dict[str, str] = {
        # manual — mercado
        "price": "Preço Atual", "market_cap": "Market Cap",
        "ev": "Enterprise Value", "total_shares": "Total de Ações",
        "eps": "LPA (EPS)",
        # manual — resultado TTM
        "receita_liquida": "Receita Líquida", "ebit": "EBIT",
        "ebitda": "EBITDA", "lucro_liquido": "Lucro Líquido",
        "fco": "FCO", "fci": "FCI", "fcf": "FCF",
        "annual_dividends": "Dividendos Totais (BRL)",
        # manual — balanço
        "ativo_total": "Ativo Total", "caixa": "Caixa",
        "divida_bruta": "Dívida Bruta",
        "patrimonio_liquido": "Patrimônio Líquido",
        # manual — valuation extras
        "p_l": "P/L", "p_vpa": "P/VPA", "psr": "PSR",
        "dividend_yield": "Dividend Yield",
        "divida_liquida_ebitda": "Dívida Líq. / EBITDA",
        # valuation (registry)
        "dcf_intrinsic_value": "DCF Valor Intrínseco",
        "dcf_margin_of_safety": "Margem de Segurança (DCF)",
        "earnings_yield": "Earnings Yield", "ev_ebit": "EV/EBIT",
        "ev_ebitda": "EV/EBITDA", "ev_fcf": "EV/FCF",
        "ev_sales": "EV/Receita", "graham_number": "Graham Number",
        "irr": "TIR", "magic_number": "Magic Number",
        "p_ebit": "P/EBIT", "p_ebitda": "P/EBITDA", "p_ev": "P/EV",
        "p_fcf": "P/FCF", "p_fco": "P/FCO",
        "price_to_tangible_book": "P/Book Tangível", "wacc": "WACC",
        # profitability
        "dupont": "ROE (DuPont)", "ebitda_margin": "Margem EBITDA",
        "fcf_margin": "Margem FCF", "gross_margin": "Margem Bruta",
        "net_margin": "Margem Líquida", "ocf_margin": "Margem FCO",
        "operating_margin": "Margem Operacional", "roa": "ROA",
        "roe": "ROE", "roi": "ROI", "roic": "ROIC",
        # growth
        "revenue_growth_3m": "Crescimento Receita 3M",
        "revenue_growth_1y": "Crescimento Receita 1A",
        "revenue_growth_5y": "Crescimento Receita 5A",
        "gross_profit_growth_3m": "Cresc. Lucro Bruto 3M",
        "gross_profit_growth_1y": "Cresc. Lucro Bruto 1A",
        "gross_profit_growth_5y": "Cresc. Lucro Bruto 5A",
        "net_income_growth_3m": "Cresc. Lucro Líquido 3M",
        "net_income_growth_1y": "Cresc. Lucro Líquido 1A",
        "net_income_growth_5y": "Cresc. Lucro Líquido 5A",
        "revenue_cagr_3m": "Receita CAGR 3M", "revenue_cagr_1y": "Receita CAGR 1A",
        "revenue_cagr_5y": "Receita CAGR 5A",
        "gross_profit_cagr_3m": "Lucro Bruto CAGR 3M",
        "gross_profit_cagr_1y": "Lucro Bruto CAGR 1A",
        "gross_profit_cagr_5y": "Lucro Bruto CAGR 5A",
        "earnings_cagr_3m": "Lucro Líquido CAGR 3M",
        "earnings_cagr_1y": "Lucro Líquido CAGR 1A",
        "earnings_cagr_5y": "Lucro Líquido CAGR 5A",
        "retention_ratio": "Taxa de Retenção",
        "sustainable_growth": "Crescimento Sustentável",
        # liquidity
        "cash_ratio": "Liquidez Imediata", "current_ratio": "Liquidez Corrente",
        "quick_ratio": "Liquidez Seca", "working_capital": "Capital de Giro",
        # leverage
        "altman_z": "Altman Z-Score", "cash_flow_to_debt": "FCO / Dívida Total",
        # [WebUI v2.0.5] BUG FIXED: this key always carried Dívida BRUTA /
        # PL (the debt engine sums 2.01.04 + 2.02.01 — same value as
        # gross_debt_equity), but the label claimed "Dívida Líquida / PL"
        # — the grid's own "Dívida/PL" name, matching the registry's
        # ratio_label, is the honest one.
        "debt_equity": "Dívida / PL", "dl_ebit": "Dívida Líq. / EBIT",
        "financial_leverage": "Multiplicador de Alavancagem (Ativo/PL)",
        "gross_debt_equity": "Dívida Bruta / PL",
        "interest_coverage": "Cobertura de Juros",
        "net_debt_ebitda": "Dívida Líq. / EBITDA",
        # efficiency
        "asset_turnover": "Giro do Ativo",
        "capex_revenue": "CapEx / Receita",
        "fixed_asset_turnover": "Giro do Ativo Fixo",
        "inventory_turnover": "Giro de Estoques",
        "receivables_turnover": "Giro de Contas a Receber",
        # market
        "beta": "Beta", "coe": "Custo do Capital Próprio (Ke)",
        # per-share
        "apa": "P/Ativos", "cgpa": "P/Capital de Giro",
        "dbpa": "P/Dívida Bruta", "dpa": "Dividendos por Ação",
        "lpa": "Lucro por Ação", "ppa": "P/Passivos",
        "rbpa": "P/Receita Bruta", "rps": "Receita por Ação",
        "vpa": "Valor Patrimonial por Ação",
        # cash flow
        "fcl": "Fluxo de Caixa Livre", "fct": "Fluxo de Caixa Total",
        # tax
        "effective_tax_rate": "Taxa de Tributação Efetiva",
    }

    # Format spec sets (skills/_base/formats.apply_fmt specs).
    _PCT_KEYS = {
        "roe", "roa", "roi", "roic", "dupont", "earnings_yield",
        "dividend_yield", "effective_tax_rate", "capex_revenue",
        "retention_ratio", "sustainable_growth", "wacc", "coe", "irr",
        "dcf_margin_of_safety",
    }
    _PS_KEYS = {  # per-share / per-stock BRL
        "lpa", "vpa", "dpa", "rps",
        "eps", "price", "dcf_intrinsic_value", "graham_number",
    }
    _BRL_KEYS = {
        "market_cap", "ev", "receita_liquida", "ebit", "ebitda",
        "lucro_liquido", "fco", "fci", "fcf", "fcl", "fct",
        "annual_dividends", "ativo_total", "caixa", "divida_bruta",
        "patrimonio_liquido", "working_capital",
    }

    # Registry category → display group (ordered below).
    _REGISTRY_GROUP = {
        "valuation": "Valuation", "profitability": "Rentabilidade",
        "growth": "Crescimento", "liquidity": "Liquidez",
        "leverage": "Alavancagem", "efficiency": "Eficiência",
        "per_share": "Valores por Ação", "cash_flow": "Fluxo de Caixa",
        "market": "Risco de Mercado", "tax": "Impostos",
    }
    # Manual (non-registry) keys → display group.
    _MANUAL_GROUP = {
        "price": "Mercado", "market_cap": "Mercado", "ev": "Mercado",
        "total_shares": "Mercado", "eps": "Mercado",
        "receita_liquida": "Resultado (TTM)", "ebit": "Resultado (TTM)",
        "ebitda": "Resultado (TTM)", "lucro_liquido": "Resultado (TTM)",
        "fco": "Resultado (TTM)", "fci": "Resultado (TTM)",
        "fcf": "Resultado (TTM)", "annual_dividends": "Resultado (TTM)",
        "ativo_total": "Balanço", "caixa": "Balanço",
        "divida_bruta": "Balanço", "patrimonio_liquido": "Balanço",
        "p_l": "Valuation", "p_vpa": "Valuation", "psr": "Valuation",
        "dividend_yield": "Valuation",
        "divida_liquida_ebitda": "Alavancagem",
    }

    # [WebUI v1.4 fix1] Tooltip lookup for manual keys (shared registry
    # covers registry keys via get_tooltip(key, spec)). Aliased keys point
    # at the shared registry entry that holds the matching formula.
    _MANUAL_TOOLTIPS = {
        "price": "Preço da ação — último fechamento disponível (trades B3 → COTAHIST).",
        "market_cap": "Market Cap = Preço × Total de Ações. Valor de mercado da empresa.",
        "ev": "Enterprise Value = Market Cap + Dívida Líquida. Valor total da empresa.",
        "total_shares": "Total de ações outstanding (FRE/CVM).",
        "eps": "Lucro por Ação (EPS) reportado pela companhia.",
        "receita_liquida": "Receita total após deduções e devoluções (DRE 3.01). TTM.",
        "ebit": "EBIT = Resultado antes de juros e impostos (DRE 3.05). TTM.",
        "ebitda": "EBITDA = EBIT + Depreciação e Amortização. Geração operacional. TTM.",
        "lucro_liquido": "Lucro/Prejuízo Consolidado do Período (DRE 3.11). TTM.",
        "fco": "Fluxo de Caixa Operacional — caixa gerado pelas operações. TTM.",
        "fci": "Fluxo de Caixa de Investimentos — CapEx e aplicações. TTM.",
        "fcf": "Fluxo de Caixa Livre = FCO − CapEx. Caixa disponível aos acionistas. TTM.",
        "annual_dividends": "Dividendos + JCP pagos nos últimos 12 meses (total em BRL).",
        "ativo_total": "Ativo Total — soma de todos os ativos (BPA 1).",
        "caixa": "Caixa e Equivalentes de Caixa (BPA 1.01.01).",
        "divida_bruta": "Empréstimos e Financiamentos, Circ + Não Circ (2.01.04 + 2.02.01).",
        "patrimonio_liquido": "Patrimônio Líquido — capital próprio dos acionistas (BPP 2.03).",
        "p_l": ("alias", "lpa"),
        "p_vpa": ("alias", "vpa"),
        "psr": ("alias", "rps"),
        "dividend_yield": ("alias", "dpa"),
        "divida_liquida_ebitda": ("alias", "net_debt_ebitda"),
    }

    # [v2.2.1.16] THE DPA/DY BASIS LABEL (the roadmap's gross-vs-net JCP
    # ask): the tooltip the dpa/dividend_yield rows wear — the ONE basis
    # the unified dividends engine documents (its module docstring is the
    # single source): a data-com-anchored 12-month window, income-only,
    # split-adjusted — with JCP counted at its GROSS per-share value (the
    # net discounts the 15% IRRF on the nota; the Proventos tab's 12M
    # card and the Carteira's credit read the SAME basis).
    _BASIS_TOOLTIPS = {
        "dpa": ("DPA TTM: janela de 12 meses ancorada na data-ex (data com), "
                "só renda (exclui Restituição de Capital), ajustado por "
                "desdobramentos/grupamentos. JCP pelo valor BRUTO por ação "
                "— o líquido desconta o IRRF de 15% na nota da corretora."),
    }
    _GROUP_ORDER = [
        "Mercado", "Resultado (TTM)", "Balanço", "Valuation",
        "Rentabilidade", "Crescimento", "Liquidez", "Alavancagem",
        "Eficiência", "Valores por Ação", "Fluxo de Caixa",
        "Risco de Mercado", "Impostos",
    ]
    # Meta/source keys and PT backward-compat aliases — never displayed.
    _SKIP_KEYS = {
        "price_date", "price_source", "market_cap_source", "unit_ticker",
        "ebitda_method", "roic_tax_rate", "p_l_source", "status",
        "margem_bruta", "margem_operacional", "margem_liquida",
        "divida_pl", "giro_ativos", "liquidez_corrente",
    }

    def _spec_for(self, key: str) -> str:
        if key in self._PCT_KEYS:
            return "pct"
        # [WebUI v1.5] Growth/CAGR keys end in _3m/_1y/_5y (revenue_growth_3m,
        # revenue_cagr_5y, …) — the old endswith("_growth")/("_cagr") checks
        # NEVER matched, so "Todas as métricas" rendered 0.05 instead of
        # 5,00% and sign coloring silently didn't apply.
        import re
        if re.search(r"_(growth|cagr)_(3m|1y|5y)$", key):
            return "pct"
        if key.endswith("_margin") or key.endswith("_growth") or key.endswith("_cagr"):
            return "pct"
        if key in self._PS_KEYS:
            return "brl_full"
        if key in self._BRL_KEYS:
            return "brl"
        if key == "total_shares":
            return "int"
        return "num"

    # [v1.28.9] The ROIC/ROE/ROA scheme chip for the all-metrics rows
    # (skills/_colors/profitability.py — the same scheme the Comparação
    # grid, the Retornos grid/chart and the overview rows wear).
    _PROF_KEYS = {"roe", "roa", "roic"}
    # [v1.28.9] The DPA range chip for the all-metrics dpa row
    # (skills/_colors/dpa.py — the same DPA.png ladder the overview's
    # DPA (TTM) row and the proventos tables wear).
    _DPA_KEYS = {"dpa"}
    # [WebUI v2.0.4] The liquidity ladder chip for the all-metrics
    # Liquidez rows (skills/_colors/liquidity.py — the same uploaded
    # 4-band ladder the Fundamentos Liquidez items wear).
    _LIQ_KEYS = {"current_ratio", "quick_ratio", "cash_ratio"}
    # [WebUI 2.0.3] The margins-ladder chip for the crescimento/CAGR
    # rows (upload/Margem-bruta-liquida-ebit-ebitda.png — "also can be
    # applied to crescimento and CAGR") and the multiples-family chips
    # for the five new sheets (skills/_colors/multiples.py — the key
    # router: P/L · PSR · P/VP · P/EV · P/DB · P/Ativos · P/Passivos ·
    # VPA · P/EBIT · P/EBITDA · EV/EBIT · EV/EBITDA · DL/EBIT ·
    # DL/EBITDA · LPA).
    # The five registry keys whose ratios-mode values are the P/
    # multiples (apa/ppa/dbpa/rbpa/cgpa — see _LABELS) move to the
    # Valuation group: they read as multiples there, not per-share BRL.
    _MULTIPLE_KEY_GROUP = {
        "apa": "Valuation", "ppa": "Valuation", "dbpa": "Valuation",
        "rbpa": "Valuation", "cgpa": "Valuation",
    }

    @classmethod
    def _prof_chip_for(cls, key: str, val: Any) -> dict | None:
        if key not in cls._PROF_KEYS or val is None:
            return None
        try:
            from skills._colors.profitability import profitability_range_color
            c = profitability_range_color(float(val))
        except Exception:
            return None
        return {"bg": c["bg"], "color": c["color"], "range": c["range"]} if c.get("bg") else None

    @classmethod
    def _dpa_chip_for(cls, key: str, val: Any) -> dict | None:
        if key not in cls._DPA_KEYS or val is None:
            return None
        try:
            from skills._colors.dpa import dpa_range_color
            c = dpa_range_color(float(val))
        except Exception:
            return None
        return {"bg": c["bg"], "color": c["color"], "range": c["range"]} if c.get("bg") else None

    # [WebUI v2.0.4] The liquidity ladder chip for the all-metrics
    # Liquidez rows (upload/liquidez corrente- liquide imediata.png —
    # the same 4-band ladder the Fundamentos Liquidez items wear).
    @classmethod
    def _liq_chip_for(cls, key: str, val: Any) -> dict | None:
        if key not in cls._LIQ_KEYS or val is None:
            return None
        try:
            from skills._colors.liquidity import liquidity_range_color
            c = liquidity_range_color(float(val))
        except Exception:
            return None
        return {"bg": c["bg"], "color": c["color"], "range": c["range"]} if c.get("bg") else None

    # [WebUI 2.0.3] The multiples-family + growth/CAGR chips (the five
    # uploaded sheets + the margins ladder's "also applies to" note) —
    # one router call per row; None when the key has no family.
    @staticmethod
    def _multiples_chip_for(key: str, val: Any) -> dict | None:
        if val is None:
            return None
        try:
            from skills._colors.multiples import (
                multiples_chip as _mc, growth_chip as _gc)
            return _mc(key, val) or _gc(key, val)
        except Exception:
            return None

    # [WebUI v2.0.5] The leverage + efficiency family chips (the user's
    # round: Dívida/PL · FCO/Dívida · Multiplicador · Cobertura de Juros
    # · COE · Beta · the Giros · CapEx/Receita) — rides the chain after
    # the multiples router (None when the key has no family).
    @staticmethod
    def _family_chip_for(key: str, val: Any) -> dict | None:
        if val is None:
            return None
        try:
            from skills._colors.leverage import leverage_chip as _lc
            from skills._colors.efficiency import efficiency_chip as _ec
            return _lc(key, val) or _ec(key, val)
        except Exception:
            return None

    def _tooltip_for(self, key: str, spec: Any = None) -> str:
        """Tooltip for a ratio key: basis overrides → shared registry →
        manual map → "".

        [v2.2.1.16] the BASIS overrides answer FIRST (the dpa/dividend_
        yield rows wear the unified DPA basis note — bruto JCP + the
        documented window — ahead of the generic shared formula). Registry
        keys resolve via get_tooltip(key, spec) (curated dict first, then
        the MetricSpec.tooltip set at registration). Manual keys use
        _MANUAL_TOOLTIPS; ("alias", k) tuples redirect to the shared entry
        that holds the matching formula (p_l → lpa's P/L tooltip).
        """
        basis = self._BASIS_TOOLTIPS.get(key)
        if basis:
            return basis
        from skills.cvm._shared_report.tooltips import get_tooltip as _gt
        tip = _gt(key, spec)
        if tip:
            return tip
        manual = self._MANUAL_TOOLTIPS.get(key)
        if isinstance(manual, tuple) and manual and manual[0] == "alias":
            # [v2.2.1.16] an alias into a basis-carrying key keeps the
            # basis note too (dividend_yield → the dpa basis).
            basis = self._BASIS_TOOLTIPS.get(manual[1])
            if basis:
                return basis
            return _gt(manual[1])
        return manual or ""

    def all_metrics(self, ticker: str) -> dict[str, Any]:
        """Every ratio in the ratios dict, grouped, PT-BR labels.

        [v1.28.9] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload.
        [WebUI 2.0.3] Namespace bumped (valuation_all → _v2): the rows
        gained the multiples-family/growth chips + the apa/ppa/dbpa/
        rbpa/cgpa labels/specs became the honest P/ multiples.
        [WebUI 2.0.4] Bumped again (_v2 → _v3): the P/FCO · P/FCF ·
        P/Capital de Giro · Receita por Ação rows gained their new
        ladders + the Liquidez rows gained the liquidity ladder.
        [WebUI v2.0.5] Bumped again (_v3 → _v4): the leverage +
        efficiency rows gained their family chips + the debt_equity
        label became the honest "Dívida / PL" (it always carried
        dívida bruta).
        [v2.0.8] Bumped again (_v4 → _v5): value_num + spec on every
        row (the .xlsx export's native numeric cells).
        [v2.0.9] Bumped again (_v5 → _v6): provenance on every row
        (the "Como foi calculado?" drilldown).
        [v2.1.0] Bumped again (_v6 → _v7): the provenance field is
        GONE (the user's call — the ⓘ tooltip already carries the
        formula; the drilldown was its duplicate).
        [1.0.0.19] Bumped again (_v7 → _v8): the issuer-classification
        policy gate — ``issuer_policy`` on the payload + the bank
        fence on the EV/EBITDA-family keys (a FII/BDR answers its own
        question set here too).
        """
        return self._cached_payload("valuation_all_v8", ticker,
                                    lambda: self._build_all_metrics(ticker))

    def _build_all_metrics(self, ticker: str) -> dict[str, Any]:
        """The every-ratio build (see all_metrics() for the layout)."""
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE (see _build_overview).
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "all")
        from webui.services.empresa.issuer_policy import fenced_keys
        fence_keys = fenced_keys(pol)
        try:
            from skills._base import engine_cache_scope
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
                from skills.cvm.calculations._registry import METRICS
                from skills.cvm.valuation.report._helpers import _fmt
                groups: dict[str, list[dict]] = {}
                for key, val in r.items():
                    if key in self._SKIP_KEYS or val is None:
                        continue
                    if not isinstance(val, (int, float)) or isinstance(val, bool):
                        continue
                    # [1.0.0.19] THE BANK FENCE — the fenced keys never
                    # reach the walk's groups (corporate: empty set,
                    # every ratio rides — byte-today).
                    if key in fence_keys:
                        continue
                    meta = METRICS.get(key)
                    if meta is not None:
                        grp = self._REGISTRY_GROUP.get(meta.category, "Outros")
                    else:
                        grp = self._MANUAL_GROUP.get(key)
                        if grp is None:
                            continue
                    # [WebUI 2.0.3] The P/-labeled registry keys sit with
                    # the multiples they are, not under per-share BRL.
                    grp = self._MULTIPLE_KEY_GROUP.get(key, grp)
                    groups.setdefault(grp, []).append({
                        "key": key,
                        "label": self._LABELS.get(key, key),
                        "value": _fmt(val, self._spec_for(key)),
                        # [v2.0.8] The .xlsx export pair — the RAW numeric
                        # value + its spec (the minimax review's finding:
                        # the export wrote every value as an Excel TEXT
                        # cell, so the column sorted "12,34" before
                        # "8,00" and could not be summed; the house
                        # report_ops (excel_format/is_numeric_spec) turns
                        # these into native numeric cells).
                        "value_num": val,
                        "spec": self._spec_for(key),
                        "tooltip": self._tooltip_for(key, meta),
                        # [v1.28.9] ROE/ROA/ROIC + DPA chips;
                        # [WebUI 2.0.3] the multiples-family + growth/CAGR
                        # chips (the five new sheets + the margins ladder's
                        # "also can be applied to" note);
                        # [WebUI 2.0.4] the Liquidez rows' ladder (the
                        # uploaded 4-band sheet);
                        # [WebUI v2.0.5] the leverage + efficiency families
                        # (Dívida/PL · FCO/Dívida · Multiplicador ·
                        # Cobertura · COE · Beta · Giros · CapEx/Receita).
                        "chip": self._prof_chip_for(key, val)
                                or self._dpa_chip_for(key, val)
                                or self._liq_chip_for(key, val)
                                or self._multiples_chip_for(key, val)
                                or self._family_chip_for(key, val),
                        # [v2.0.9→v2.1.0] the "provenance" drilldown came
                        # and went: the ⓘ tooltip carries the formula —
                        # the duplicate is gone (the user's call).
                    })
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        payload = [{"name": g, "metrics": groups[g]}
                   for g in self._GROUP_ORDER if groups.get(g)]
        if not payload:
            return {"ticker": tk, "_error": "sem métricas disponíveis"}
        # [1.0.0.19] THE BANK FENCE — the honest policy note rides FIRST
        # as its own collapsible group (the same Leitura/Valor shape the
        # metrics rows read). Corporate: no extra group.
        if fence_keys:
            note_sec = self._policy_note_section(pol, r)
            note_metrics = []
            for row in note_sec["rows"]:
                note_metrics.append({
                    "label": self._cell_label(row[0]),
                    "value": row[1] if isinstance(row[1], str) else str(row[1]),
                    "tooltip": row[0].get("tooltip", "")
                    if isinstance(row[0], dict) else note_sec["description"],
                })
            payload.insert(0, {"name": "Política de avaliação — "
                                      + pol.get("label", ""),
                               "metrics": note_metrics})
        return {"ticker": tk, "status": "ok", "groups": payload,
                "issuer_policy": pol}

    # ── [v2.0.14] subtab 6: Red Flags ─────────────────────────────────────
    # The user's ask ("possibly create a valuation red flag subtab as well"):
    # the Financeiro tab's Red Flags read the ACCOUNTING identities; this
    # one reads the VALUATION + risk identities the ratios dict already
    # carries — losses, negative equity/EBITDA, leverage, liquidity,
    # payout sustainability, growth and the price-vs-DCF gap. Each row:
    # Verificação | Leitura (with the family ladder chip where one reads
    # the value) | Status (✓ OK / ⚠ atenção / — sem dado) | O que
    # significa.

    def red_flags(self, ticker: str) -> dict[str, Any]:
        """Valuation red flags — one row per check, chipped + explained.

        [v2.0.14] Payload-cached (webui_payloads, the financials
        pattern) — see _cached_payload.
        """
        # [v2.0.17] openai 3 — the namespace bumps with the payload's
        # SHAPE, never with its readers: the v2.0.16 round added the
        # fourth "Sem dado" KPI and the Altman Z score (no "×"), but a
        # daily user with an UNCHANGED CVM/quote fingerprint would
        # keep serving the old three-card payload forever (the
        # fingerprint tracks source data, not code). Same pattern as
        # the financials twin (financials_red_flags_v2).
        # [v2.1.3] v3 — the Red Flags round changed the rows' shape (the
        # tri-state ℹ Não aplicável/Não verificável statuses, the DFC row,
        # the BPP relabel): same pattern as the financials twin.
        # [v2.1.5] v4 — the dead-branch round changed the rows again (the
        # raw-input ⚠ warnings, the P/L sem-sentido guard, the new Cotação
        # row) + the payload gained price_date_br/price_source: bump or a
        # user with an unchanged fingerprint keeps the old dead-branch
        # payload forever.
        # [1.0.0.19] v5 — the issuer-classification policy gate:
        # ``issuer_policy`` on the payload + the bank fence (the
        # EV/EBITDA · Dívida Líq./EBITDA checks read "Não aplicável",
        # the note rides the section; a FII/BDR answers its own question
        # set here too).
        return self._cached_payload("valuation_red_flags_v5", ticker,
                                    lambda: self._build_red_flags(ticker))

    def _build_red_flags(self, ticker: str) -> dict[str, Any]:
        tk = ticker.upper()
        # [1.0.0.19] THE POLICY GATE (see _build_overview).
        pol = self._issuer_policy(tk)
        if pol["class"] in ("fii", "bdr"):
            return self._class_question_set_payload(tk, pol, "red_flags")
        from webui.services.empresa.issuer_policy import fenced_labels
        fence = fenced_labels(pol)
        try:
            from skills._base import engine_cache_scope
            with engine_cache_scope():
                r = self._ratios(tk)
                if "_error" in r:
                    return {"ticker": tk, "_error": r["_error"]}
        except Exception as e:
            return {"ticker": tk, "_error": str(e)}

        def _num(k: str) -> float | None:
            v = r.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return None
            return float(v)

        def _chip(key: str, val: Any) -> dict | None:
            """The family ladder chip for a ratios key (the all-metrics
            router — multiples/leverage/liquidity/profitability)."""
            return (self._prof_chip_for(key, val)
                    or self._dpa_chip_for(key, val)
                    or self._liq_chip_for(key, val)
                    or self._multiples_chip_for(key, val)
                    or self._family_chip_for(key, val))

        OK, WARN, NODATA = "✓ OK", "⚠ Atenção", "— Sem dado"

        def _row(label: str, key: str, raw: Any, value: Any, status: str,
                 detail: str) -> list[Any]:
            """One check row — the chip paints ``raw`` (the ladder
            reads the number), the cell shows ``value`` (the formatted
            read). [1.0.0.42] the "O que significa" cell rides the
            {left: true} contract — prose reads left-aligned now (the
            user's ask: right-aligned prose on a wide screen is a
            squint)."""
            cell = value
            if raw is not None and value != "—":
                c = _chip(key, raw)
                if c:
                    cell = {"text": value, "chip": c}
            return [label, cell, status,
                    {"text": detail, "left": True}]

        rows: list[list[Any]] = []

        # ── 0. Cotação (the price every read below hangs on) ──
        # [v2.1.5] minimax VF-2 + deepseek V5 — the ratios payload already
        # carried price_date + price_source (hidden in _SKIP_KEYS from the
        # all-metrics walk); Red Flags had no read on HOW STALE the price
        # under every multiple is. ≤ 7 dias = atualizada; older = defasada
        # (N dias); absent = sem cotação.
        _price_date = r.get("price_date")
        _price_source = r.get("price_source")
        _pd_br: str | None = None
        _age_days: int | None = None
        if isinstance(_price_date, str) and _price_date:
            try:
                from datetime import datetime as _dt
                _pd = _dt.fromisoformat(_price_date).date()
                _pd_br = _pd.strftime("%d/%m/%Y")
                _age_days = (date.today() - _pd).days
            except ValueError:
                _pd_br = _price_date
        _src_labels = {"b3_trades": "negócios B3", "cotahist": "COTAHIST"}
        _src_lbl = _src_labels.get(str(_price_source),
                                    str(_price_source or "?"))
        if _pd_br is None or _age_days is None:
            rows.append(_row(
                "Cotação", "price", None, "—", "— Sem cotação",
                "Sem data de cotação: os múltiplos desta aba não têm lastro "
                "de preço — sincronize cotações (B3/COTAHIST) antes de ler "
                "qualquer verificação."))
        else:
            rows.append(_row(
                "Cotação", "price", None, f"{_pd_br} · {_src_lbl}",
                "✓ atualizada" if _age_days <= 7
                else f"⚠ Preço defasado ({_age_days} dias)",
                "A cotação que sustenta todos os múltiplos desta aba. Mais "
                "de 7 dias e P/L, P/VPA e EV carregam um preço velho — "
                "sincronize cotações para renovar as leituras."
                if _age_days > 7 else
                "A data do último preço usado nos múltiplos desta aba "
                "(fonte: " + _src_lbl + ")."))

        # ── 1. Lucro por ação (the root read every multiple hangs on) ──
        lpa = _num("lpa")
        rows.append(_row(
            "Lucro por ação (LPA)", "lpa", lpa,
            None if lpa is None else _rf_brl(lpa),
            NODATA if lpa is None else
            (WARN if lpa <= 0 else OK),
            "A raiz de todo múltiplo: com LPA negativo (prejuízo), o P/L "
            "perde o sentido — preço ÷ prejuízo não diz nada, e o P/VPA e "
            "os demais passam a carregar a leitura sozinhos."
            if lpa is not None and lpa <= 0 else
            "Com LPA positivo, o P/L pode ser lido como preço ÷ lucro. "
            "O LPA negativo é o alerta de prejuízo em si."
            if lpa is not None else "Sem lucro por ação disponível."))

        # ── 2. P/L ──
        pl = _num("p_l")
        lucro = _num("lucro_liquido")
        if lpa is not None and lpa <= 0:
            rows.append(_row("P/L", "p_l", None, "—", "— Sem sentido",
                             "Com prejuízo, o P/L sai da leitura (números "
                             "negativos ou absurdos) — as casas de análise "
                             "o publicam como 'NM' (não significativo)."))
        elif (pl is not None and pl < 0
              or (pl is None and lucro is not None and lucro < 0)):
            # [v2.1.5] minimax VF-1c + mistral V3 — dead-branch fix: with
            # lpa absent (sem shares / UNIT ticker sem market cap), a
            # NEGATIVE p_l fell through to "✓ OK" — the loss read as
            # healthy. Negative P/L — or P/L missing with a known loss
            # underneath (the UNIT case) — is "sem sentido", never OK.
            rows.append(_row(
                "P/L", "p_l", None, "—", "— Sem sentido (prejuízo)",
                "P/L negativo ou sem base (prejuízo): preço ÷ prejuízo não "
                "diz nada — a leitura corrente é 'NM' (não significativo), "
                "como as casas de análise publicam."))
        else:
            rows.append(_row(
                "P/L", "p_l", pl,
                None if pl is None else _rf_x(pl),
                NODATA if pl is None else
                (WARN if pl > 50 else OK),
                "O P/L carrega o risco do crescimento: acima de 50, o preço "
                "paga meio século de lucro ATUAL — só se sustenta com "
                "crescimento forte e duradouro."
                if pl is not None and pl > 50 else
                "Preço em múltiplos do lucro atual."
                if pl is not None else "Sem P/L disponível."))

        # ── 3. P/VPA (equity) ──
        # [v2.1.5] minimax VF-1a + mistral V3 — dead-branch fix: ratios.py
        # None-guards p_vpa when PL <= 0, so "pvpa < 0" NEVER fired — the
        # negative-equity company read "— Sem dado" instead of the warning
        # this row was written to flag. Read the RAW patrimonio_liquido.
        pvpa = _num("p_vpa")
        pl_bpp = _num("patrimonio_liquido")
        if pl_bpp is not None and pl_bpp <= 0:
            rows.append(_row(
                "P/VPA", "p_vpa", None, _rf_brl(pl_bpp),
                "⚠ Patrimônio negativo",
                "P/VPA negativo = patrimônio líquido negativo (passivo maior "
                "que ativo — reservas consumidas, prejuízos acumulados ou "
                "recompras acima do PL). O ROE perde o sentido junto."))
        elif pvpa is None:
            rows.append(_row(
                "P/VPA", "p_vpa", None, "—", NODATA,
                "Sem P/VPA disponível."))
        else:
            rows.append(_row(
                "P/VPA", "p_vpa", pvpa, _rf_x(pvpa), OK,
                "Preço sobre o valor patrimonial por ação."))

        # ── 4. EV/EBITDA (operational) ──
        # [v2.1.5] minimax VF-1d + mistral V3 — dead-branch fix: the
        # registry None-guards ev_ebitda when EBITDA <= 0, so the
        # "⚠ EBITDA negativo" branch NEVER fired (the row read "— Sem
        # dado"). Read the RAW ebitda the ratios dict carries.
        ev_ebitda = _num("ev_ebitda")
        ebitda = _num("ebitda")
        if ebitda is not None and ebitda <= 0:
            rows.append(_row(
                "EV/EBITDA", "ev_ebitda", None, _rf_brl(ebitda),
                "⚠ EBITDA negativo",
                "EBITDA negativo = a operação em si queima caixa antes de "
                "juros, impostos e depreciação — o EV/EBITDA sai da leitura e "
                "a dívida passa a ser medida contra receita e caixa."))
        elif ev_ebitda is None:
            rows.append(_row(
                "EV/EBITDA", "ev_ebitda", None, "—", NODATA,
                "Sem EV/EBITDA disponível."))
        else:
            rows.append(_row(
                "EV/EBITDA", "ev_ebitda", ev_ebitda, _rf_x(ev_ebitda), OK,
                "O valor da firma em múltiplos do resultado operacional."))

        # ── 5. Dívida líquida / EBITDA ──
        # [v2.1.5] minimax VF-1e + mistral V3 — dead-branch fix: negative
        # EBITDA × positive net debt = a NEGATIVE ratio that only failed
        # the > 3.0 threshold → "✓ OK" — the most leveraged read of all.
        # The row now reads the registry's net_debt_ebitda (correctly None
        # when EBITDA <= 0) + the RAW ebitda/net-debt; the > 3.0 threshold
        # applies only when EBITDA > 0.
        dl = _num("net_debt_ebitda")
        if dl is None and ebitda is not None and ebitda > 0:
            dl = _num("divida_liquida_ebitda")
        _db, _cx = _num("divida_bruta"), _num("caixa")
        net_debt = (_db - _cx) if (_db is not None and _cx is not None) else None
        if ebitda is not None and ebitda <= 0:
            if net_debt is not None and net_debt > 0:
                rows.append(_row(
                    "Dívida líquida / EBITDA", "net_debt_ebitda", None,
                    _rf_brl(net_debt), "⚠ EBITDA ≤ 0 com dívida líquida",
                    "Dívida líquida com EBITDA não positivo: não há resultado "
                    "operacional para pagá-la — a régua muda para caixa, "
                    "receita e cobertura de juros."))
            else:
                rows.append(_row(
                    "Dívida líquida / EBITDA", "net_debt_ebitda", None,
                    _rf_brl(net_debt) if net_debt is not None else "—",
                    "— Sem sentido (EBITDA não positivo)",
                    "EBITDA não positivo: a razão dívida/EBITDA perde o "
                    "sentido (divisão por zero ou negativo)."))
        elif dl is None:
            rows.append(_row(
                "Dívida líquida / EBITDA", "net_debt_ebitda", dl, "—", NODATA,
                "Sem dívida líquida/EBITDA disponível."))
        else:
            rows.append(_row(
                "Dívida líquida / EBITDA", "net_debt_ebitda", dl, _rf_x(dl),
                WARN if dl > 3.0 else OK,
                "Acima de 3×, anos inteiros de resultado operacional pagam a "
                "dívida — o caixa vira refém dos credores antes dos "
                "acionistas (a régua usual do mercado: >3 pesada, >4 grave)."
                if dl > 3.0 else
                "Dívida líquida em anos de EBITDA."))

        # ── 6. Cobertura de juros ──
        # [v2.1.5] minimax VF-1f + mistral V3 — dead-branch fix: the
        # registry None-guards interest_coverage when EBIT <= 0, so the
        # "abaixo de 1×" copy was unreachable (the row read "— Sem
        # dado"). Read the RAW ebit.
        cov = _num("interest_coverage")
        ebit_v = _num("ebit")
        if ebit_v is not None and ebit_v <= 0:
            rows.append(_row(
                "Cobertura de juros", "interest_coverage", None,
                _rf_brl(ebit_v), "⚠ EBIT ≤ 0 (juros não cobertos)",
                "EBIT não positivo: o resultado operacional não paga nem "
                "os juros — a cobertura é negativa por definição, e cada "
                "juro vira prejuízo direto no resultado."))
        else:
            rows.append(_row(
                "Cobertura de juros", "interest_coverage", cov,
                None if cov is None else _rf_x(cov),
                NODATA if cov is None else
                (WARN if cov < 2.0 else OK),
                "EBIT/juros abaixo de 2×: o resultado operacional mal cobre "
                "os juros — qualquer queda na margem engole o lucro (abaixo "
                "de 1×, a operação não paga nem os juros)."
                if cov is not None and cov < 2.0 else
                "Quantas vezes o resultado operacional paga os juros."
                if cov is not None else "Sem cobertura de juros disponível."))

        # ── 7. Liquidez corrente ──
        # [v2.0.15] Explicit None fallback (the openai review's P2): the
        # `or` twin treated a LEGITIMATE 0.0 (zero current assets — the
        # worst possible liquidity) as missing and rendered "— Sem dado"
        # instead of flagging the < 1.0 warning.
        liq = _num("liquidez_corrente")
        if liq is None:
            liq = _num("current_ratio")
        rows.append(_row(
            "Liquidez corrente", "liquidez_corrente", liq,
            None if liq is None else _rf_x(liq),
            NODATA if liq is None else
            (WARN if liq < 1.0 else OK),
            "Ativo circulante < passivo circulante: obrigações de curto "
            "prazo sem lastro no curto prazo — depende de rolagem de "
            "dívida ou de capital de giro novo."
            if liq is not None and liq < 1.0 else
            "Lastro do curto prazo sobre o curto prazo."
            if liq is not None else "Sem liquidez corrente disponível."))

        # ── 8. Altman Z ──
        z = _num("altman_z")
        # [v2.0.16] mistral F-O3 (carried from Round F) — the Altman Z is
        # a SCORE, not a multiple: it never wore "×" (the _rf_x multiple
        # form reads "2,61×"; the score reads "2,61").
        rows.append(_row(
            "Altman Z-Score", "altman_z", z,
            None if z is None else
            f"{z:,.2f}".replace(",", "@@").replace(".", ",")
                           .replace("@@", "."),
            NODATA if z is None else
            ("⚠ Distress" if z < 1.81 else
             "⚠ Zona cinzenta" if z < 2.99 else OK),
            "Z < 1,81 é a zona de risco de crédito/distress clássica; "
            "1,81–2,99 é a zona cinzenta; ≥ 3 lê-se segura."
            if z is not None else "Sem Altman Z disponível."))

        # ── 9. ROE ──
        # [v2.1.5] minimax VF-1b + mistral V3 — dead-branch fix: the
        # registry None-guards roe when earnings <= 0, so "ROE negativo"
        # NEVER fired. Read the RAW lucro_liquido.
        roe = _num("roe")
        if lucro is not None and lucro < 0:
            rows.append(_row(
                "ROE", "roe", None, _rf_brl(lucro),
                "⚠ Prejuízo (ROE sem sentido)",
                "Prejuízo líquido: o retorno sobre o patrimônio não se lê "
                "(o PL encolhe — o sinal carrega a leitura, não a "
                "magnitude do ROE)."))
        else:
            rows.append(_row(
                "ROE", "roe", roe,
                None if roe is None else _rf_pct(roe),
                NODATA if roe is None else
                (WARN if roe < 0 else OK),
                "Retorno negativo sobre o patrimônio — o PL encolhe ano a ano "
                "na taxa do ROE."
                if roe is not None and roe < 0 else
                "O retorno que o patrimônio gera."
                if roe is not None else "Sem ROE disponível."))

        # ── 10. Margem líquida ──
        # [v2.0.15] Explicit None fallback (same class as the liquidez
        # fix): a genuine 0.0 net margin is a VALUE, not "no data".
        nm = _num("net_margin")
        if nm is None:
            nm = _num("margem_liquida")
        rows.append(_row(
            "Margem líquida", "net_margin", nm,
            None if nm is None else _rf_pct(nm),
            NODATA if nm is None else
            (WARN if nm < 0 else OK),
            "Margem negativa: cada real vendido destrói valor — a "
            "escala só piora o buraco."
            if nm is not None and nm < 0 else
            "Quanto de cada real vendido vira lucro."
            if nm is not None else "Sem margem líquida disponível."))

        # ── 11. Payout (DPA ÷ LPA) ──
        dpa, lpa_pos = _num("dpa"), (lpa if lpa is not None and lpa > 0
                                      else None)
        payout = (dpa / lpa_pos) if (dpa is not None and lpa_pos) else None
        rows.append(_row(
            "Payout (DPA/LPA)", "payout", payout,
            None if payout is None else _rf_pct(payout),
            NODATA if payout is None else
            (WARN if payout > 1.0 else OK),
            "Distribui mais do que lucra — o dividendo sustenta-se em "
            "caixa patrimonial ou endividamento, não no resultado; sem "
            "corte, o pagamento come a força de crescimento (ou a "
            "própria manutenção)."
            if payout is not None and payout > 1.0 else
            "A parte do lucro que vira provento."
            if payout is not None else
            "Sem payout legível (DPA ou LPA indisponível)."))

        # ── 12. Crescimento da receita ──
        g1 = _num("revenue_growth_1y")
        rows.append(_row(
            "Crescimento da receita (1 ano)", "revenue_growth_1y", g1,
            None if g1 is None else _rf_pct(g1),
            NODATA if g1 is None else
            (WARN if g1 < 0 else OK),
            "Receita caindo no último ano — múltiplos de crescimento "
            "perdem a base e o P/L alto vira fragilidade."
            if g1 is not None and g1 < 0 else
            "A variação da receita no último ano."
            if g1 is not None else "Sem crescimento de receita disponível."))

        # ── 13. FCF ──
        fcf = _num("fcf")
        rows.append(_row(
            "Fluxo de caixa livre", "fcf", fcf,
            None if fcf is None else _rf_brl(fcf),
            NODATA if fcf is None else
            (WARN if fcf < 0 else OK),
            "FCF negativo: após capex, sobra caixa negativo — dividendos "
            "e recompras passam a vir de dívida ou de saldo."
            if fcf is not None and fcf < 0 else
            "O caixa que sobra após o investimento."
            if fcf is not None else "Sem FCF disponível."))

        # ── 14. Preço vs valor intrínseco (DCF) ──
        # [v2.1.5] minimax VF-1g + mistral V3 — every mos >= 0 read "OK";
        # a margin ABOVE 100% prices the intrinsic value at MORE THAN
        # DOUBLE the price — an implausible model, worth its own flag.
        mos = _num("dcf_margin_of_safety")
        rows.append(_row(
            "Preço vs valor intrínseco (DCF)", "dcf_margin_of_safety",
            mos, None if mos is None else _rf_pct(mos),
            NODATA if mos is None else
            ("⚠ Modelo implausível (margem > 100%)" if mos > 1.0 else
             WARN if mos < 0 else OK),
            "Margem de segurança acima de 100%: o DCF estima o valor "
            "intrínseco MAIS QUE O DOBRO do preço — WACC terminal baixo "
            "demais ou fluxos otimistas; o modelo perde credibilidade antes "
            "de virar tese."
            if mos is not None and mos > 1.0 else
            "Margem de segurança negativa: o preço está ACIMA do valor "
            "intrínseco do DCF — o mercado já embute crescimento (ou o "
            "WACC caído) além do que o modelo calcula."
            if mos is not None and mos < 0 else
            "A margem de segurança do DCF (quanto o preço está abaixo "
            "do valor intrínseco)."
            if mos is not None else
            "Sem DCF disponível para este ticker."))

        n_warn = sum(1 for row in rows if str(row[2]).startswith("⚠"))
        # [v2.1.5] minimax VF-2 — "✓ atualizada" (the new Cotação row's
        # fresh status) is a ✓ verdict too: counting only the literal
        # "✓ OK" left it in the "Sem dado" remainder bucket.
        n_ok = sum(1 for row in rows if str(row[2]).startswith("✓"))

        # [1.0.0.19] THE BANK FENCE — the EV/EBITDA and Dívida líquida/
        # EBITDA checks are category errors on a bank: each fenced row
        # reads ONE honest "Não aplicável" verdict (the tri-state ℹ the
        # v2.1.3 round introduced), the section's description names the
        # policy. Corporate: the fence is empty, nothing moves.
        _pol_desc = ""
        if fence:
            fenced_rows = [row for row in rows
                          if isinstance(row[0], str) and row[0] in fence]
            rows = [row for row in rows
                    if not (isinstance(row[0], str) and row[0] in fence)]
            if fenced_rows:
                rows.append([
                    "EV/EBITDA · Dívida Líq./EBITDA", "—", "ℹ Não aplicável",
                    {"text": "Não se aplica a bancos — o balanço bancário "
                             "não separa a dívida operacional (o depósito "
                             "é matéria-prima do negócio, não dívida "
                             "corporativa). A leitura de um banco: P/VP, "
                             "ROE, NIM e eficiência.",
                     "left": True},
                ])
            _pol_desc = (" Política de avaliação — banco: " + pol["note"])

        # [v2.0.16] mistral F-O2 (carried from Round F) — the trio did
        # not sum: "— Sem dado"/"— Sem sentido" rows left Com atenção +
        # OK short of Verificações (14 / 3 / 8 with 3 missing read as a
        # bug). The fourth card names the missing reads; it only
        # renders when there are any.
        # [v2.0.17] deepseek 4/11 — the "Sem dado" bucket is the
        # REMAINDER by construction, so the trio can never undercount:
        # a future check that adds a status outside {OK, ⚠, —} falls
        # here automatically (exactly the normalize-unknown→"Sem dado"
        # contract the review asked for). No assertion needed — the
        # arithmetic is the invariant.
        n_nodata = len(rows) - n_warn - n_ok
        kpis = [
            {"label": "Verificações", "value": str(len(rows)),
             "tooltip": "Checagens de valuation e risco sobre os "
                        "indicadores calculados da companhia."},
            {"label": "Com atenção", "value": str(n_warn),
             "tooltip": "Verificações que apontaram alerta — a tabela "
                        "abaixo explica cada uma (passe o mouse na "
                        "leitura e no status)."},
            {"label": "OK", "value": str(n_ok),
             "tooltip": "Verificações sem alerta."},
        ]
        if n_nodata:
            kpis.append({
                "label": "Sem dado", "value": str(n_nodata),
                "tooltip": "Verificações que não puderam ser lidas — o "
                           "indicador não existe para esta companhia "
                           "(ou é '— Sem sentido', como o P/L com "
                           "prejuízo). Sincronize CVM (DFP/ITR) para "
                           "renovar os dados."})

        return {"ticker": tk, "status": "ok",
                # [v2.1.5] minimax VF-2 + deepseek V5 — price provenance,
                # first-class on the payload (price_date_br dd/mm/aaaa +
                # the raw source key) so the client can show where/when
                # the price under every multiple came from.
                "price_date_br": _pd_br,
                "price_source": _price_source if _price_source else None,
                "kpis": kpis, "sections": [{
            "type": "table",
            "title": "Red Flags de Valuation e Risco",
            "description": (
                "Leituras de valuation, alavancagem, liquidez e "
                "sustentabilidade sobre os mesmos indicadores das outras "
                "abas. ⚠ = atenção (o detalhe explica o porquê); "
                "— = sem dado para a leitura. Os chips pintam a faixa "
                "da mesma família que pinta o valor nas outras abas — "
                "o ⚠ diz quando a faixa em si é um problema." + _pol_desc
            ),
            "columns": ["Verificação", "Leitura", "Status",
                        "O que significa"],
            "rows": rows,
            "formats": {},
            "note": "Leituras calculadas sobre o último exercício/fechamento "
                    "disponíveis — sincronize CVM (DFP/ITR) e cotações para "
                    "renovar.",
        }],
        # [1.0.0.19] the policy field rides the payload (class · source
        # · question_set · fenced — the honest provenance).
        "issuer_policy": pol}



    # ── [v2.1.5] THE SUSTENTABILIDADE DE PROVENTOS read ─────────────────────
    # The user's ask: "payout vs. lucro/FCO, DPA history vs. earnings
    # growth, a per-ticker coverage badge ... each payer wears a badge —
    # 'distribui dentro do que ganha' vs 'pagando mais do que lucra'".
    # One cached read per ticker shared by TWO surfaces: the company
    # Proventos tab and the Carteira's 🪙 Proventos Sustentabilidade
    # (the same numbers, one derivation — they can never disagree).
    def sustainability(self, ticker: str) -> dict[str, Any]:
        """Payout vs lucro vs FCO + the coverage badge (cached, the
        ratios walk's own numbers — payout = DPA/LPA, distribuição
        estimada = payout × lucro, cobertura de caixa = distribuição ÷
        FCO)."""
        tk = (ticker or "").upper()
        return self._cached_payload(
            "valuation_sust_v1", tk,
            lambda: self._build_sustainability(tk))

    def _build_sustainability(self, tk: str) -> dict[str, Any]:
        out: dict[str, Any] = {"ticker": tk}
        from skills._base import engine_cache_scope
        with engine_cache_scope():
            r = self._ratios(tk)
            if "_error" in r:
                return {"ticker": tk, "_error": r["_error"]}
            lucro = r.get("lucro_liquido")
            fco = r.get("fco")
            dpa = r.get("dpa")
            lpa = r.get("lpa")
            # [v2.1.6] mistral 1 — THE DEAD `payout` KEY. The ratios
            # dict NEVER carries a "payout" key (payout is only an
            # ALIAS of the dpa metric in the registry — compute_all_
            # ratios emits canonical names only), so the old
            # `r.get("payout")` was structurally always None and the
            # whole screen read "Sem dados" forever. Computed locally
            # now, exactly like the Red Flags Payout row (see :1424):
            # payout = DPA ÷ LPA (None when LPA is missing/≤ 0 —
            # payout is meaningless with no positive per-share
            # earnings).
            payout = ((dpa / lpa)
                      if (dpa is not None and lpa is not None and lpa > 0)
                      else None)
        out["payout"] = payout
        out["payout_br"] = _rf_pct(payout) if payout is not None else None
        out["lucro_liquido"] = lucro
        out["lucro_liquido_br"] = (_rf_brl(lucro)
                                   if lucro is not None else None)
        out["fco"] = fco
        out["fco_br"] = _rf_brl(fco) if fco is not None else None
        # a distribuição estimada (payout × lucro — o DVA total
        # aproximado pelo próprio payout que o DVA/LPA produz)
        dist = (payout * lucro
                if (payout is not None and lucro is not None) else None)
        out["distribuicao_est"] = dist
        out["distribuicao_est_br"] = (_rf_brl(dist)
                                      if dist is not None else None)
        cover = (dist / fco if (dist is not None and fco) else None)
        out["cobertura_fco"] = cover
        out["cobertura_fco_br"] = (_rf_pct(cover)
                                   if cover is not None else None)
        # the badge — the one-line answer a daily investor reads first
        if payout is None:
            badge = None
            note = "Sem dados de payout (DVA/LPA) — sincronize as fontes CVM."
        elif payout > 1.0:
            badge = "vermelho"
            if cover is not None and cover > 1.0:
                note = ("⚠️ Pagando MAIS do que lucra E mais do que o "
                        "caixa operacional gera — a distribuição vem de "
                        "caixa antigo ou dívida.")
            else:
                note = "⚠️ Pagando mais do que lucra — a distribuição excede o resultado."
        elif payout > 0.9:
            badge = "amarelo"
            note = ("No limite — distribui quase tudo o que lucra "
                    "(payout acima de 90%).")
        else:
            badge = "verde"
            note = "✓ Distribui dentro do que ganha."
        out["badge"] = badge
        out["note"] = note
        out["dpa"] = dpa
        out["lpa"] = lpa
        return out

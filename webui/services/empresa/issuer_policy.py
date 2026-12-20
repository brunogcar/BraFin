"""webui/services/empresa/issuer_policy.py — [1.0.0.19] THE ISSUER-CLASSIFICATION
POLICY REGISTRY (the roadmap's "Bank/FII/BDR valuation policies" round —
REVIEW-6 + the v2.2.1.5 review's #5/#6).

THE PROBLEM this module owns: the company page's Valuation tab ran ONE
question set — the corporate DFP one (EV/EBITDA, EV/EBIT, Dívida Líquida/
EBITDA, giros, margens) — over EVERY issuer. A bank got an EV/EBITDA
card that is a category error (the bank balance sheet does not separate
operational debt — deposits are raw material, not corporate debt); a
FII got the corporate DFP walk it never files (FIIs report via CVM
Res. 4.381 / FNET, not DFP/ITR); a BDR got Brazilian DFP formulas over
a FOREIGN issuer the bridge has no CNPJ for.

THE POLICY: classify the issuer ONCE (cheap, fail-open), and every
Valuation surface asks the registry what its class reads:

  bank       → P/VP (P/BV) · ROE · NIM · cost-to-income — the corporate
               EV/EBITDA / EV/EBIT / EV / net-debt multiples are FENCED
               with the honest one-line note;
  fii        → P/VP · Dividend Yield · NAV · vacância (FNET when synced
               — the honest empty names the fonte today);
  bdr        → the BDR's OWN question set — the underlying + sibling
               classes + the receipt's own quotes/proventos; the BR DFP
               formulas NEVER run on the foreign issuer;
  corporate  → today's full set, byte-unchanged (the fail-open default).

THE PAYLOAD FIELD: every Valuation payload carries ``issuer_policy`` —
{"class": "bank"|"fii"|"bdr"|"corporate", "label", "source", "question_set":
[{"key", "label", "fonte"}], "fenced": [{"key", "label", "why"}], "note"} —
and the source is the HONEST provenance of the verdict:

  "instruments:SctyCtgyNm=BDR"    — the B3 instruments catalog (the BDI
                                     portal's Cadastro — the same table
                                     the Extra/company_tabs probes read)
  "instruments:SctyCtgyNm=FUNDS"  — the FII certificates family
  "curated:bank-roots:ITUB"        — the CURATED bank root list (below —
                                     the roadmap's last-resort lane,
                                     marked as such, fail-open: a bank
                                     NOT on the list keeps today's full
                                     corporate set)
  "cotahist:bdi=12" / "=34"        — the BDI code on the ticker's own
                                     cotahist rows (2=Ação 12=FII
                                     34/35/36=BDR — cotahist's
                                     instrument_class, the AUTHORITATIVE
                                     class the market-cap lane reads)
  "suffix:BDR(34/35/36)"           — the ticker suffix predicate (the
                                     shared is_bdr cut home)
  "fail-open:unknown"              — nothing resolved: corporate, today's
                                     behavior exactly

THE CONTRACT (company_tabs.py's own three rules, applied to the policy):
  1. CHEAP — one indexed read per DB (TckrSymb is the instruments PK),
     memoized per (data root, ticker) for 5 minutes;
  2. FAIL-OPEN — a missing/locked DB is never an error verdict: every
     miss degrades to "corporate" (today's behavior exactly — an
     unknown issuer never loses the ratios it reads today);
  3. NEVER RAISES — the policy read is a payload field, not a gate a
     broken DB can close.
"""
from __future__ import annotations

import re
import time
from typing import Any

# ── the issuer-root shape (company_tabs.py's _root_of mirror — this
#    module never imports another task's privates; the mirror is
#    documented so the integrator can re-unify them) ──────────────────────
def _root_of(ticker: str) -> str:
    """The issuer ROOT (PETR4 → PETR, BPAC11 → BPAC, AAPL34 → AAPL):
    strip the trailing share-class digits (BDR program levels 31–36 and
    units' 11 included)."""
    t = (ticker or "").strip().upper()
    i = len(t)
    while i > 0 and t[i - 1].isdigit():
        i -= 1
    return t[:i] if i else t


# ── [1.0.0.19] THE CURATED BANK ROOTS — the LAST-RESORT lane, MARKED ──────
# The honest truth: no synced source in the repo names "bank" as an
# instrument class (instruments.db's SctyCtgyNm says SHARES for Itaú the
# same as for Klabin; CVM CAD would carry SETOR_ATIV "…/Bancos" but CAD
# is optional to sync — a machine without it must still classify a bank
# honestly). So the bank lane is a small CURATED list of B3 deposit-taking
# issuer roots, clearly marked: the provenance string says
# "curated:bank-roots:<ROOT>", the note says the list is curated, and the
# read is FAIL-OPEN — a bank NOT on the list keeps today's full corporate
# set (never a fenced payload on a guess). Holdings that own banks but
# are not deposit-takers (ITSA — Itaúsa; BDLL — Bardella) are
# deliberately absent: their balance sheets read the corporate way.
BANK_ROOTS = frozenset({
    "ITUB",   # Itaú Unibanco
    "BBDC",   # Bradesco
    "BBAS",   # Banco do Brasil
    "SANB",   # Santander Brasil
    "BPAC",   # BTG Pactual
    "BPAN",   # Banco Pan
    "BRSR",   # Banrisul
    "BIDI",   # Inter&Co (banco digital)
    "BEES",   # Banestes
})

# The clean BDR class shape (ROOT + the 2-digit program level — 31–36).
# The M/Q/F market variants (AAPL34M odd-lot / AAPL34Q block) share the
# root but are not sibling CLASSES; the display set keeps the clean ones.
_BDR_CLASS_SHAPE = re.compile(r"^[A-Z0-9]{3,7}\d{2}$")

# ── THE POLICY REGISTRY (one per class — the static half) ────────────────

# The bank fence: the corporate EV/EBITDA family + the EBIT/EBITDA
# multiples + the net-debt multiples. Keys fence the ratios-keyed
# surfaces (Todas as métricas walk); labels fence the PT-BR-labeled
# surfaces (KPI cards, heatmap rows, Mercado rows, the Múltiplos tables,
# the intrinsic summary, the Red Flags rows, the Fundamentos grids);
# groups fence the Múltiplos groups ("EBIT/EBITDA", "EV").
BANK_FENCED_KEYS = frozenset({
    "ev", "ev_ebit", "ev_ebitda", "ev_sales", "ev_fcf",
    "p_ebit", "p_ebitda",
    "net_debt_ebitda", "dl_ebit", "divida_liquida_ebitda",
})

BANK_FENCED_LABELS = frozenset({
    "EV", "Enterprise Value", "EV/EBITDA", "EV/EBIT", "EV/Receita",
    "EV/FCF", "P/EBIT", "P/EBITDA",
    "Dívida Líq. / EBITDA", "Dívida Líq. / EBIT",
    "Dív. Líq./EBITDA", "Dív. Líq./EBIT",
    "Dívida líquida / EBITDA",
    "EBIT/EBITDA",   # the Múltiplos group name
})

BANK_FENCED_GROUPS = ("EBIT/EBITDA", "EV")

_BANK_NOTE = (
    "EV/EBITDA, EV/EBIT, EV e Dívida Líquida/EBITDA não se aplicam a "
    "bancos — o balanço bancário não separa a dívida operacional: o "
    "depósito é matéria-prima do negócio, não dívida corporativa. A "
    "leitura de um banco: P/VP (P/BV), ROE, NIM e eficiência "
    "(despesas/receita). Classificação: lista curada de raízes bancárias "
    "(fail-open — banco fora da lista lê o conjunto corporativo de hoje)."
)

_FII_NOTE = (
    "FII não publica DFP/ITR — os indicadores corporativos (P/L, "
    "EV/EBITDA, endividamento, margens) não descrevem um fundo "
    "imobiliário. As leituras certas: P/VP, Dividend Yield, NAV e "
    "vacância (fonte: relatórios gerenciais/FNET — ainda não "
    "sincronizada no BraFin)."
)

_BDR_NOTE = (
    "BDR é recibo de uma ação estrangeira — as fórmulas brasileiras "
    "(DFP/ITR) nunca rodam sobre o emissor estrangeiro. O que se lê "
    "aqui: o subjacente, as classes BDR do mesmo subjacente, a "
    "cotação do recibo e os proventos pagos ao BDR (B3). Os "
    "fundamentos do subjacente exigem uma fonte internacional — fora "
    "do escopo do BraFin hoje."
)

# The question sets — key · PT-BR label · the honest fonte. "fonte" is
# what a daily investor needs when the value reads "—": WHERE it comes
# from, and (the honest part) when the repo does not carry the source
# yet, the fonte names it ("ainda não sincronizada no BraFin").
_BANK_QUESTION_SET = (
    {"key": "p_vpa", "label": "P/VP (P/BV)", "fonte": "Cotações B3 + DFP"},
    {"key": "roe", "label": "ROE", "fonte": "DFP"},
    {"key": "nim", "label": "NIM (margem financeira)",
     "fonte": "DRE bancária — layout não mapeado no BraFin"},
    {"key": "cost_to_income", "label": "Eficiência (despesas/receita)",
     "fonte": "DRE bancária — layout não mapeado no BraFin"},
)

_FII_QUESTION_SET = (
    {"key": "p_vp", "label": "P/VP", "fonte": "Cotações B3 + relatório "
     "gerencial (FNET — ainda não sincronizada no BraFin)"},
    {"key": "dividend_yield", "label": "Dividend Yield (12M)",
     "fonte": "Proventos B3 + cotações"},
    {"key": "nav", "label": "NAV por cota",
     "fonte": "FNET — ainda não sincronizada no BraFin"},
    {"key": "vacancy", "label": "Vacância",
     "fonte": "FNET — ainda não sincronizada no BraFin"},
)

_BDR_QUESTION_SET = (
    {"key": "underlying", "label": "Ativo subjacente",
     "fonte": "Cadastro de instrumentos B3 (instruments.db)"},
    {"key": "siblings", "label": "Classes BDR do mesmo subjacente",
     "fonte": "Cadastro de instrumentos B3 (instruments.db)"},
    {"key": "price", "label": "Cotação do recibo (BDR)",
     "fonte": "Cotações B3"},
    {"key": "bdr_dividends", "label": "Proventos pagos ao BDR",
     "fonte": "Proventos B3 (aba Proventos)"},
    {"key": "underlying_fundamentals", "label": "Fundamentos do subjacente",
     "fonte": "Fora do escopo do BraFin — sem fonte internacional "
     "sincronizada"},
)

_POLICIES: dict[str, dict[str, Any]] = {
    "bank": {
        "class": "bank", "label": "Banco",
        "note": _BANK_NOTE,
        "question_set": list(_BANK_QUESTION_SET),
        "fenced": [
            {"key": k, "label": lbl,
             "why": "não se aplica a bancos — o balanço bancário não "
                    "separa a dívida operacional"}
            for k, lbl in (
                ("ev", "EV"), ("ev_ebit", "EV/EBIT"),
                ("ev_ebitda", "EV/EBITDA"), ("ev_sales", "EV/Receita"),
                ("ev_fcf", "EV/FCF"), ("p_ebit", "P/EBIT"),
                ("p_ebitda", "P/EBITDA"),
                ("net_debt_ebitda", "Dívida Líq. / EBITDA"),
                ("dl_ebit", "Dívida Líq. / EBIT"),
                ("divida_liquida_ebitda", "Dívida Líq. / EBITDA"),
            )
        ],
    },
    "fii": {
        "class": "fii", "label": "FII",
        "note": _FII_NOTE,
        "question_set": list(_FII_QUESTION_SET),
        "fenced": [],
    },
    "bdr": {
        "class": "bdr", "label": "BDR",
        "note": _BDR_NOTE,
        "question_set": list(_BDR_QUESTION_SET),
        "fenced": [],
    },
    "corporate": {
        # THE FAIL-OPEN DEFAULT — today's full corporate set, byte for
        # byte: no fence, no question-set swap, the policy field rides
        # the payload as provenance only.
        "class": "corporate", "label": "Empresa",
        "note": "",
        "question_set": [],
        "fenced": [],
    },
}

# ── the memo (company_tabs.py's own shape: root-signed, TTL, capped) ──────
_MEMO: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_TTL = 300.0
_MEMO_CAP = 256


def _root_sig() -> str:
    """The memo's data-root signature ("" when the root can't resolve —
    company_tabs.py's _root_sig contract)."""
    try:
        from data_sources._base.catalog import resolve_data_root
        return str(resolve_data_root()[0])
    except Exception:
        return ""


def _instruments_row(tk: str) -> dict[str, str] | None:
    """The ticker's OWN instruments.db row — SctyCtgyNm · Asst · CrpnNm
    (one indexed read; None when the catalog is missing/unknown — never
    an exception)."""
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect("instruments", read_only=True)
    except Exception:
        return None
    try:
        row = conn.execute(
            "SELECT SctyCtgyNm, Asst, CrpnNm FROM instruments"
            " WHERE UPPER(TRIM(TckrSymb)) = ?", (tk,)).fetchone()
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass
    if row is None:
        return None
    return {"ctgy": str(row[0] or "").strip().upper(),
            "asst": str(row[1] or "").strip().upper(),
            "corp": str(row[2] or "").strip()}


def _bdr_siblings(tk: str, root: str) -> list[dict[str, str]]:
    """The OTHER clean BDR classes of the same underlying (AAPL34's page
    links AAPL35…) — the index-driven TckrSymb prefix scan fenced by the
    issuer-root rule (a prefix alone is discovery, never ownership)."""
    try:
        from data_sources.b3.api.catalog import connect as _connect
        conn = _connect("instruments", read_only=True)
    except Exception:
        return []
    try:
        rows = conn.execute(
            "SELECT TckrSymb, CrpnNm FROM instruments"
            " WHERE TckrSymb LIKE ? AND UPPER(TRIM(SctyCtgyNm)) = 'BDR'",
            (root + "%",)).fetchall()
    except Exception:
        return []
    finally:
        try:
            conn.close()
        except Exception:
            pass
    out: list[dict[str, str]] = []
    for sym, corp in rows:
        s = str(sym or "").strip().upper()
        if s == tk or not _BDR_CLASS_SHAPE.match(s):
            continue
        if _root_of(s) != root:
            continue   # a prefix impostor never rides the page
        out.append({"ticker": s, "corp": str(corp or "").strip()})
    out.sort(key=lambda d: d["ticker"])
    return out


def classify(ticker: str) -> dict[str, Any]:
    """The classification ladder (memoized per data root + ticker, 5 min):

    1. instruments.db SctyCtgyNm — BDR / FUNDS (the FII certificates
       family);
    2. the CURATED bank roots (the marked last-resort lane — a bank
       read this way keeps the honest "curated:" provenance);
    3. the cotahist BDI code (12 = FII · 34/35/36 = BDR — the same
       authoritative instrument_class the market-cap lane reads);
    4. the BDR suffix predicate (the shared is_bdr cut);
    5. corporate — the fail-open default, with the source that says
       WHY (a catalog SHARES row, a cotahist bdi 2, or "fail-open:
       unknown" when nothing resolved).

    Never raises; every miss degrades to corporate.
    """
    tk = (ticker or "").strip().upper()
    root = _root_of(tk)
    if not tk:
        return {"class": "corporate", "source": "fail-open:unknown"}
    sig = _root_sig()
    hit = _MEMO.get((sig, tk))
    now = time.monotonic()
    if hit and now - hit[0] < _TTL:
        return hit[1]

    out = _classify_now(tk, root)
    if len(_MEMO) >= _MEMO_CAP:
        _MEMO.clear()
    _MEMO[(sig, tk)] = (now, out)
    return out


def _classify_now(tk: str, root: str) -> dict[str, Any]:
    """One pass of the ladder (classify's uncached twin)."""
    # 1 — the B3 instruments catalog
    row = _instruments_row(tk)
    if row is not None:
        ctgy = row["ctgy"]
        if ctgy == "BDR":
            return {
                "class": "bdr",
                "source": "instruments:SctyCtgyNm=BDR",
                "underlying": row["asst"] or None,
                "corp_name": row["corp"] or None,
                "siblings": _bdr_siblings(tk, root),
            }
        if ctgy == "FUNDS":
            return {"class": "fii",
                    "source": "instruments:SctyCtgyNm=FUNDS",
                    "corp_name": row["corp"] or None}

    # 2 — the curated bank roots (the MARKED last-resort lane)
    if root in BANK_ROOTS:
        return {"class": "bank",
                "source": f"curated:bank-roots:{root}"}

    # 3 — the cotahist BDI code (the authoritative instrument class)
    try:
        from data_sources.b3.cotahist.query_engine import (
            instrument_class as _instr_class)
        cls = _instr_class(tk) or {}
        bdi = cls.get("bdi")
        if bdi == 12:
            return {"class": "fii", "source": "cotahist:bdi=12"}
        if bdi in (34, 35, 36):
            return {"class": "bdr", "source": f"cotahist:bdi={bdi}",
                    "underlying": None, "corp_name": None,
                    "siblings": []}
    except Exception:
        pass

    # 4 — the BDR suffix predicate (the shared is_bdr cut home)
    try:
        from skills.ddm.dividends.helpers import is_bdr as _is_bdr
        if _is_bdr(tk):
            return {"class": "bdr", "source": "suffix:BDR(34/35/36)",
                    "underlying": None, "corp_name": None,
                    "siblings": []}
    except Exception:
        pass

    # 5 — corporate, with the source that says why
    if row is not None:
        return {"class": "corporate",
                "source": f"instruments:SctyCtgyNm={row['ctgy'] or '—'}"}
    try:
        from data_sources.b3.cotahist.query_engine import (
            instrument_class as _instr_class)
        bdi = (_instr_class(tk) or {}).get("bdi")
        if bdi is not None:
            return {"class": "corporate",
                    "source": f"cotahist:bdi={bdi}"}
    except Exception:
        pass
    return {"class": "corporate", "source": "fail-open:unknown"}


def issuer_policy_for(ticker: str) -> dict[str, Any]:
    """The payload field — the registry policy + the ticker's own
    classification, one honest dict (never raises; the corporate
    fail-open is the floor)."""
    tk = (ticker or "").strip().upper()
    try:
        verdict = classify(tk)
    except Exception:
        verdict = {"class": "corporate", "source": "fail-open:unknown"}
    cls = verdict.get("class")
    base = _POLICIES.get(cls, _POLICIES["corporate"])
    pol: dict[str, Any] = {
        "class": base["class"],
        "label": base["label"],
        "source": verdict.get("source", "fail-open:unknown"),
        "question_set": [dict(q) for q in base["question_set"]],
        "fenced": [dict(f) for f in base["fenced"]],
        "note": base["note"],
    }
    if cls == "bdr":
        pol["underlying"] = verdict.get("underlying")
        pol["corp_name"] = verdict.get("corp_name")
        pol["siblings"] = list(verdict.get("siblings") or [])
    if cls == "fii":
        pol["corp_name"] = verdict.get("corp_name")
    return pol


# ── the fence readers (the ONE vocabulary home — valuation.py asks the
#    registry, never re-lists the keys/labels itself) ─────────────────────
def fenced_keys(policy: dict[str, Any] | None) -> frozenset[str]:
    """The fenced RATIO KEYS (empty for corporate — today's set rides)."""
    if not policy or policy.get("class") != "bank":
        return frozenset()
    return BANK_FENCED_KEYS


def fenced_labels(policy: dict[str, Any] | None) -> frozenset[str]:
    """The fenced PT-BR LABELS across the label-keyed surfaces (empty
    for corporate)."""
    if not policy or policy.get("class") != "bank":
        return frozenset()
    return BANK_FENCED_LABELS


def fenced_groups(policy: dict[str, Any] | None) -> tuple[str, ...]:
    """The fenced Múltiplos GROUP names (empty for corporate)."""
    if not policy or policy.get("class") != "bank":
        return ()
    return BANK_FENCED_GROUPS

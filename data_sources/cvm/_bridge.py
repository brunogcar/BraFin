"""data_sources/cvm/_bridge.py -- Shared company resolution for ALL cvm sub-domains.

Resolves a user-provided company identifier (B3 ticker, name fragment, or CNPJ)
into empresa IDs in the DFP/ITR databases.

RESOLUTION ORDER
----------------
1. B3 ticker pattern (PETR4, VALE3) → bridge.db lookup (fast, unambiguous)
2. 14-digit CNPJ → direct DB query (no bridge needed)
3. Name fragment → CAD (cad.db) lookup first, then LIKE search in empresas.nome

[v1.0.1 P2 fix] Step 3 now guards against ambiguous name fragments matching
multiple DIFFERENT companies (different CNPJs). If multiple distinct CNPJs match,
returns a disambiguation error instead of silently merging data.

[v1.0.1 P2 fix] CAD (cad.db) is now the primary name resolver. When cad.db
exists, name lookups go through it first (exact DENOM_COMERC → exact DENOM_SOCIAL
→ LIKE search), returning a single CNPJ. This avoids the ambiguous-fragment
problem at the source. If cad.db doesn't exist, falls back to empresas.nome LIKE.

The bridge (step 1) is optional — if bridge.db doesn't exist or the ticker
isn't found, we fall through to CNPJ or name search. This means all cvm data
sources work without the bridge, just with slightly less convenient input.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from typing import Any

from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]
from data_sources.cvm._db import cnpj_digits, dfp_db_path, itr_db_path, bridge_db_path, cad_db_path


# [v1.28.6] THE TICKER RE — one shape everywhere (the same fix the
# WebUI validators.py got in v1.22, now applied to the data-layer
# copies that had drifted letters-only and rejected B3's OWN ticker
# B3SA3 — a digit in the stem is legal B3 symbology — and BDRs like
# A1MD34). Letter + 3-5 alphanumerics + 1-2 digits + optional letter.
_TICKER_RE = re.compile(r"^[A-Z][A-Z0-9]{3,5}\d{1,2}[A-Z]?$")

# [v1.4] CNPJ is normalized to 14 plain digits at the data level (all 8 sync
# engines use cnpj_digits() at ingest since v1.1). _find_empresa_ids() now tries
# direct equality first (uses UNIQUE(cnpj, ano) index — fast), falling back to
# the REPLACE chain only if no results (covers any DB not yet repaired).
_CNPJ_NORM = "REPLACE(REPLACE(REPLACE(cnpj, '.', ''), '/', ''), '-', '')"


def _find_empresa_ids(conn, cnpj: str) -> list:
    """Find empresa IDs by CNPJ — direct equality first (index), REPLACE fallback.

    Tries `WHERE cnpj = ?` first (uses the UNIQUE(cnpj, ano) index — <1ms).
    Falls back to the REPLACE(REPLACE(REPLACE(...))) chain only if no results,
    covering any DB that hasn't been through the normalize_cnpj repair script.
    """
    # Fast path: direct equality (uses index)
    rows = conn.execute(
        "SELECT id, nome FROM empresas WHERE cnpj = ? ORDER BY ano DESC",
        (cnpj,),
    ).fetchall()
    if rows:
        return rows
    # Fallback: REPLACE chain for un-repaired legacy DBs
    return conn.execute(
        f"SELECT id, nome FROM empresas WHERE {_CNPJ_NORM} = ? ORDER BY ano DESC",
        (cnpj,),
    ).fetchall()


def looks_like_ticker(s: str) -> bool:
    """Check if a string looks like a B3 ticker (PETR4, VALE3, etc.)."""
    if not s:
        return False
    s = s.strip().upper()
    return bool(_TICKER_RE.match(s))


def _db_readable(path, required_table: str | None = None) -> bool:
    """[1.0.0.36] THE READABILITY HALF, KEPT FOR ITS 1.0.0.34 PIN (the
    probe's own contract test still rides it): a db file that exists
    AND opens read-only with the schema read routed through the file —
    never ``SELECT 1``, the constant expression that let a garbage
    file pass on Windows SQLite (the CI red both 1.0.0.33 reviews ran
    down). The VERDICT loop below no longer calls this — openai's
    P2-2 on 1.0.0.35 (RAN the repro) proved a table-NAME probe still
    accepts wrong columns, so the loop rides ``_db_probe`` (the
    per-leg schema validator) instead; this stays as the readability
    primitive with its own pinned test."""
    try:
        conn = sqlite3.connect(ro_uri(path), uri=True,
                               timeout=0.5)
        try:
            if required_table is None:
                conn.execute(
                    "SELECT count(*) FROM sqlite_master").fetchone()
            else:
                hit = conn.execute(
                    "SELECT count(*) FROM sqlite_master "
                    "WHERE type = 'table' AND name = ?",
                    (required_table,)).fetchone()
                if not hit or not hit[0]:
                    return False
        finally:
            conn.close()
        return True
    except Exception:
        return False


# [1.0.0.36] THE PER-LEG REQUIRED SCHEMA (openai's P2-2 on the 1.0.0.35
# reviews, RAN the repro): the 1.0.0.35 probe asked only whether the
# leg's table NAME existed — a ``ticker_map`` with wrong columns, or an
# fca db carrying ``fca_valor_mobiliario`` but not ``fca_geral``
# (which the fca lookup's SECOND query needs), passed the probe and
# failed the leg inside the swallowing except → ``not_found`` →
# auto-sync over a layer that can never answer. The probe validates
# the COLUMNS each leg's SQL actually names, via PRAGMA table_info (a
# schema-only read — the empty-but-valid-table contract is untouched:
# 0 rows is still the honest miss, only a missing table/column is a
# schema failure).
# [1.0.0.37] SEGMENTO JOINS THE REQUIRED SET (mistral's F7 + minimax's
# P3-8 on the 1.0.0.36 reviews): the screener's own FCA leg
# (``_resolve_via_fca_segmento`` — ``SELECT Segmento FROM
# fca_valor_mobiliario …``) sits OUTSIDE the probe's coverage — a db
# missing that column passed the probe and failed inside the
# screener's swallowing except → the Segmento filter silently
# disappeared. The probe now names every column every leg's SQL
# names, the segmento leg included.
_FCA_REQUIRED = (
    ("fca_valor_mobiliario",
     ("Codigo_Negociacao", "CNPJ_Companhia", "Data_Referencia",
      "Segmento")),
    ("fca_geral",
     ("CNPJ_Companhia", "Codigo_CVM", "Data_Referencia")),
)
_BRIDGE_REQUIRED = (("ticker_map", ("ticker", "cnpj", "cd_cvm")),)


def _sqlite_error_class(e: Exception) -> str:
    """[1.0.0.36] The honest reason for a failed probe — from the
    exception's OWN text (claude 1's P3 + deepseek's P3-1 on 1.0.0.35:
    the reason needed a SECOND probe that doubled the open, and a
    corrupt file still answered "locked" because both probes fail).
    "corrupt" for a file that is not a database, "locked" for a
    busy/locked db, "unreadable" for a file the process cannot open
    ([1.0.0.37] — deepseek's P2-3 + minimax's P2-4 on 1.0.0.36: a
    permission-denied file, an unopenable directory or a missing
    parent used to answer "locked" — three different situations with
    three different repairs, and the safe catch-all hid two of them).
    "locked" stays the final catch-all (never a miss)."""
    msg = str(e).lower()
    if "not a database" in msg or "malformed" in msg \
            or "encrypted" in msg:
        return "corrupt"
    if ("permission denied" in msg or "access denied" in msg
            or "unable to open database file" in msg
            or "disk i/o error" in msg):
        return "unreadable"
    return "locked"


def _db_probe(path, legs: tuple) -> str | None:
    """[1.0.0.36] ONE probe, the honest reason: ``None`` = the db
    serves the legs (opens read-only, and every leg's table carries
    the columns its SQL names); otherwise the reason token "locked" |
    "corrupt" | "unreadable" | "schema" | "empty". The old verdict loop
    probed TWICE (once for the table, again for the reason — deepseek's
    P3-1 cost note) and the table half only asked the NAME (openai's
    P2-2); this probe opens the file once and classifies from that
    open's own exception.

    [1.0.0.37] THE THREE RESIDUAL CLASSES THE REVIEWS CONVERGED ON
    (minimax's P1-3 + P2-1 + P2-5 + P2-6, mistral's P2-2, deepseek's
    P3-1, openai's P3-7 — all on 1.0.0.36):
    · ``"empty"`` — a file with NO tables at all (a 0-byte file, the
      ordinary state of an interrupted sync): a SYNC away, not a dead
      layer. The caller treats it exactly like an absent file (the
      auto-sync fires); the 1.0.0.36 probe answered "schema" and the
      bridge's self-healing was permanently off for that whole class.
    · a VIEW with the right columns no longer passes — the writers
      (``DELETE FROM fca_valor_mobiliario`` …) need a real TABLE; the
      probe checks sqlite_master's type, not just the columns.
    · the column comparison is CASE-FOLDED (SQLite's own SQL matches
      column names case-insensitively; some FCA exports ship
      UPPERCASE headers), the PRAGMA's table name is QUOTED (a
      future table name with a special character must fail
      honestly, not parse as something else), and ``legs`` is a
      REQUIRED parameter (the default ``()`` answered "usable" for
      ANY openable file — a classifier that classifies nothing)."""
    try:
        conn = sqlite3.connect(ro_uri(path), uri=True,
                               timeout=0.5)
    except Exception as e:                      # the OPEN itself failed
        return _sqlite_error_class(e)
    try:
        _names = {
            str(r[0] or "").strip().casefold()
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()}
        if not _names:
            return "empty"    # no tables at all — a sync away
        for table, cols in legs:
            _quoted = '"' + str(table).replace('"', '""') + '"'
            kind = conn.execute(
                "SELECT type FROM sqlite_master WHERE name = ?",
                (str(table),)).fetchone()
            if not kind or str(kind[0]).lower() != "table":
                return "schema"    # absent — or a VIEW where the
                # writers need a real table
            rows = conn.execute(
                f"PRAGMA table_info({_quoted})").fetchall()
            have = {str(r[1] or "").strip().casefold() for r in rows}
            if not have:
                return "schema"
            if any(str(c).casefold() not in have for c in cols):
                return "schema"
        return None
    except Exception as e:                     # the read failed
        return _sqlite_error_class(e)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _path_present(path) -> bool:
    """[1.0.0.34] deepseek's P3-3 — the existence half of the
    verdict: ``Path.exists()`` answers False for an OSError (a db
    under a permission-denied directory reads as ABSENT → the honest
    miss → the auto-sync fires over the unreadable layer). ``stat()``
    distinguishes "not there" from "there, but we cannot even look" —
    an unstatable path counts as PRESENT (the verdict loop then
    probes readability, which answers honestly)."""
    try:
        path.stat()
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return True     # present but unstatable — let the probe decide


def _external_mode() -> bool:
    """[1.0.0.43] Whether the PostgreSQL read layer owns the reads
    (the resolver's legs branch on it — see _leg_connect)."""
    try:
        from data_sources._base.catalog import db_source
        return db_source()[0] == "external"
    except Exception:
        return False


def _leg_connect(path, source: str):
    """[1.0.0.43] The resolver's read seam (claude 1's P2 on the
    42 reviews, RAN): the 0.5s DIRECT handle in file mode — the probe
    budget a locked db fails fast inside, and the catalog's pooled
    handles must never inherit a downgraded busy_timeout — and the
    CATALOG seam in external mode, where the legs kept answering
    from the FILES while every page served the server copy (a
    post-sync resolution divergence). A PGConnection's close() is a
    pool release; the legs' own finally/close shapes ride as-is."""
    if _external_mode():
        from data_sources._base.catalog import connect
        return connect(path, source, read_only=True)
    return sqlite3.connect(ro_uri(path), uri=True, timeout=0.5)


def resolve_ticker(ticker: str) -> dict:
    """[1.0.0.33] THE PUBLIC LOCAL RESOLVER (openai's Q7 seam
    recommendation on the 1.0.0.32 reviews): ticker → CNPJ/CD_CVM
    with the THREE-WAY verdict the private legs could not express —
    the read-side legs (``_resolve_via_bridge`` · ``_resolve_via_fca``
    · ``_resolve_via_cad``) swallow every OperationalError into
    (None, None), so a locked or malformed db was indistinguishable
    from a genuinely unknown company (openai's P3-10).

    Returns ``{"status": "found" | "not_found" | "unavailable",
    "cnpj": str | None, "cd_cvm": str | None, "source":
    "fca" | "bridge" | None, "reason": str | None}``:

    - ``found`` — a local source answered (cnpj preferred join key).
    - ``not_found`` — the local layer was consulted and missed (a
      never-synced db counts: the actionable next step is a sync,
      which is exactly what resolve_company's auto-sync leg owns).
    - ``unavailable`` — a db EXISTS but could not be read (locked,
      malformed, or — [1.0.0.35] — a valid SQLite file whose
      expected table never built): NOT a miss — the caller must
      not translate this into "unknown company" nor pointlessly
      re-sync over the layer. ``reason`` names which ("locked" |
      "corrupt" | "schema" — [1.0.0.36] the corrupt token is its
      own class now, from the probe's own exception) for the
      report; None on every other verdict (additive — consumers
      that ignore it are unchanged).

    LOCAL ONLY, no network, no auto-sync (the resolution contract
    Proventos' ``_ipe_announcements()`` deliberately imports
    ``_resolve_via_bridge`` for): ``resolve_company()`` stays the
    network-owning orchestrator above and consults this verdict to
    decide whether its auto-sync leg should fire at all."""
    tk = (ticker or "").strip().upper()
    out: dict = {"status": "not_found", "cnpj": None,
                 "cd_cvm": None, "source": None, "reason": None}
    if not looks_like_ticker(tk):
        return out
    from data_sources.cvm._db import fca_db_path
    fca = fca_db_path()
    bridge = bridge_db_path()
    # [1.0.0.37] THE PROBE RUNS BEFORE THE LEGS (deepseek's P2-2 on the
    # 1.0.0.36 reviews): the 1.0.0.36 order ran BOTH lookup legs first
    # (each paying its own 0.5s against a locked db) and only then
    # probed for the reason — a locked fca + locked bridge stalled the
    # resolver ~1.5s before the verdict. The probe now classifies each
    # layer up front and a layer that cannot serve is SKIPPED (the
    # verdict the leg would have swallowed into not_found is the
    # honest answer). The FIRST broken layer's reason still owns the
    # verdict (single token — the pinned contract; a second broken
    # layer changes nothing actionable), and an "empty" layer never
    # blocks anything (minimax's P1-3: a 0-byte/interrupted-sync file
    # is a SYNC away — the auto-sync fires over it exactly as over an
    # absent file, instead of the 1.0.0.36 "schema"→"unavailable" that
    # permanently disabled the bridge's own self-healing).
    verdict: str | None = None
    fca_usable = False
    if _path_present(fca):
        reason = _db_probe(fca, _FCA_REQUIRED)
        fca_usable = reason is None
        if reason is not None and reason != "empty":
            verdict = reason
    bridge_usable = False
    if _path_present(bridge):
        reason = _db_probe(bridge, _BRIDGE_REQUIRED)
        bridge_usable = reason is None
        if reason is not None and reason != "empty" and verdict is None:
            verdict = reason
    # the FCA leg (primary, local) — only over a layer that serves
    cnpj, cd_cvm = (None, None)
    if fca_usable:
        cnpj, cd_cvm = _resolve_via_fca(tk)
        if cnpj:
            out.update(status="found", cnpj=cnpj, cd_cvm=cd_cvm,
                       source="fca")
            return out
    # the bridge leg (cached from a prior dividends/CAD sync) — same
    # rule. [1.0.0.35] the legs carry the 0.5s budget (openai's P2-2 +
    # deepseek's P2-1, both RAN the 5s default): a locked db must fail
    # FAST, not eventually.
    if bridge_usable:
        try:
            conn = _leg_connect(bridge, "Bridge")
            try:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    "SELECT cnpj, cd_cvm FROM ticker_map "
                    "WHERE ticker = ?", (tk,)).fetchone()
            finally:
                conn.close()
            if row and (row["cnpj"] or row["cd_cvm"]):
                out.update(status="found",
                           cnpj=(row["cnpj"] or None),
                           cd_cvm=(row["cd_cvm"] or None),
                           source="bridge")
                return out
        except Exception:
            pass
    # nothing answered: not_found vs unavailable — a db that EXISTS
    # but cannot open read-only was never actually consulted (the
    # OperationalError the swallowing legs hid); a db that is absent,
    # EMPTY, or readable-and-missing is the honest miss (sync is
    # actionable). The verdict here is the probe's own token: locked ·
    # corrupt · unreadable · schema ([1.0.0.37] "unreadable" is its
    # own class now, and "empty" never reaches this branch).
    if verdict is not None:
        out["status"] = "unavailable"
        out["reason"] = verdict
    return out


def _resolve_via_bridge(ticker: str) -> tuple[str | None, str | None]:
    """Resolve a B3 ticker to (cnpj, cd_cvm).

    RESOLUTION ORDER (v1.3):
    1. FCA (fca.db) — local query, no network. ticker → CNPJ + CD_CVM directly
       from fca_valor_mobiliario + fca_geral tables. Fastest path. Also provides
       listing segment (Novo Mercado, etc.) — see _resolve_via_fca().
    2. bridge.db (ticker_map) — cached from a prior B3 dividends API + CAD sync.
       This is the original bridge resolution path.
    3. B3 dividends API → CAD (via _auto_sync_bridge) — network fallback when
       both FCA and bridge.db miss. See _auto_sync_bridge().

    Returns:
        (cnpj, cd_cvm) — both may be None/empty if all resolution paths fail.
        cnpj is preferred for DFP/ITR joins; cd_cvm is a fallback.
    """
    ticker = ticker.strip().upper()

    # [v1.3] Step 1: FCA (fca.db) — primary source, local query, no network
    fca_cnpj, fca_cd_cvm = _resolve_via_fca(ticker)
    if fca_cnpj:
        return fca_cnpj, fca_cd_cvm

    # Step 2: bridge.db (ticker_map) — cached from prior sync
    bridge = bridge_db_path()
    if not bridge.exists() and not _external_mode():
        return None, None

    try:
        # [1.0.0.35] the 0.5s budget (openai's P2-2 / deepseek's P2-1):
        # this leg feeds Proventos' ``_ipe_announcements`` too — a
        # locked bridge must not stall a page read for the default 5s.
        # [1.0.0.43] the seam is _leg_connect (the catalog in
        # external mode — claude 1's P2)
        conn = _leg_connect(bridge, "Bridge")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT cnpj, cd_cvm FROM ticker_map WHERE ticker = ?",
            (ticker,),
        ).fetchone()
        conn.close()
        if row:
            return row["cnpj"] or None, row["cd_cvm"] or None
    except Exception:
        pass
    return None, None


def _resolve_via_fca(ticker: str) -> tuple[str | None, str | None]:
    """[v1.3] Resolve a B3 ticker via FCA (fca.db) — primary bridge source.

    FCA's fca_valor_mobiliario table maps Codigo_Negociacao (ticker) → CNPJ.
    fca_geral table provides CD_CVM. Both are local SQLite queries — no network.

    Returns:
        (cnpj, cd_cvm) — both may be None if fca.db doesn't exist, the ticker
        isn't found, or CD_CVM isn't available.
    """
    from data_sources.cvm._db import fca_db_path
    fca = fca_db_path()
    if not fca.exists() and not _external_mode():
        return None, None

    try:
        # [1.0.0.35] the 0.5s budget (the resolver's legs are probes
        # too — see resolve_ticker's own note).
        # [1.0.0.37] THE CONNECTION CLOSES ON EVERY PATH (minimax's
        # P3-9 on 1.0.0.36): the success paths closed it, the
        # exception path leaked it — a locked db under a page read
        # leaked one handle per swallowed miss.
        # [1.0.0.43] the seam is _leg_connect (the catalog in
        # external mode — claude 1's P2)
        conn = _leg_connect(fca, "FCA")
        try:
            conn.row_factory = sqlite3.Row

            # Get CNPJ from fca_valor_mobiliario (latest filing)
            row = conn.execute(
                "SELECT CNPJ_Companhia FROM fca_valor_mobiliario "
                "WHERE UPPER(Codigo_Negociacao) = ? "
                "ORDER BY Data_Referencia DESC LIMIT 1",
                (ticker,),
            ).fetchone()

            if not row or not row["CNPJ_Companhia"]:
                return None, None

            cnpj = cnpj_digits(row["CNPJ_Companhia"])
            if not cnpj:
                return None, None

            # Get CD_CVM from fca_geral (latest filing for this CNPJ)
            cvm_row = conn.execute(
                "SELECT Codigo_CVM FROM fca_geral "
                "WHERE REPLACE(REPLACE(REPLACE(CNPJ_Companhia,'.',''),'/',''),'-','') = ? "
                "ORDER BY Data_Referencia DESC LIMIT 1",
                (cnpj,),
            ).fetchone()

            cd_cvm = cvm_row["Codigo_CVM"] if cvm_row and cvm_row["Codigo_CVM"] else None
            return cnpj, cd_cvm
        finally:
            conn.close()
    except Exception:
        return None, None


def _resolve_via_fca_segmento(ticker: str) -> str | None:
    """[v1.3] Get the listing segment (Novo Mercado, Nível 1, etc.) for a ticker.

    Returns the Segmento string or None if FCA not synced or ticker not found.
    Used by the screener skill to filter "only Novo Mercado companies".
    """
    from data_sources.cvm._db import fca_db_path
    fca = fca_db_path()
    if not fca.exists() and not _external_mode():
        return None

    try:
        # [1.0.0.35] the 0.5s budget (the resolver's legs are probes
        # too — see resolve_ticker's own note).
        conn = _leg_connect(fca, "FCA")
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT Segmento FROM fca_valor_mobiliario "
            "WHERE UPPER(Codigo_Negociacao) = ? "
            "ORDER BY Data_Referencia DESC LIMIT 1",
            (ticker.strip().upper(),),
        ).fetchone()
        conn.close()
        if row and row["Segmento"]:
            return row["Segmento"]
        return None
    except Exception:
        return None


def _resolve_via_cad(name: str) -> tuple[str | None, str | None]:
    """[v1.0.1] Resolve a name fragment to a single CNPJ via cad.db.

    Tries exact DENOM_COMERC → exact DENOM_SOCIAL → LIKE search.
    Returns (cnpj, company_name) if exactly 1 distinct CNPJ matches.
    Returns (None, None) if 0 matches or if multiple distinct CNPJs match
    (ambiguous — caller should ask for disambiguation).
    """
    cad = cad_db_path()
    if not cad.exists() and not _external_mode():
        return None, None

    try:
        # [1.0.0.35] the 0.5s budget (the resolver's legs are probes
        # too — see resolve_ticker's own note).
        conn = _leg_connect(cad, "CAD")
        conn.row_factory = sqlite3.Row

        # Try exact commercial name first
        row = conn.execute(
            "SELECT CNPJ_CIA, DENOM_SOCIAL FROM cia_aberta "
            "WHERE UPPER(DENOM_COMERC) = ? AND SIT = 'ATIVO' LIMIT 1",
            (name.upper(),),
        ).fetchone()
        if row:
            cnpj = cnpj_digits(row["CNPJ_CIA"])
            conn.close()
            return cnpj, row["DENOM_SOCIAL"]

        # Try exact social name
        row = conn.execute(
            "SELECT CNPJ_CIA, DENOM_SOCIAL FROM cia_aberta "
            "WHERE UPPER(DENOM_SOCIAL) = ? AND SIT = 'ATIVO' LIMIT 1",
            (name.upper(),),
        ).fetchone()
        if row:
            cnpj = cnpj_digits(row["CNPJ_CIA"])
            conn.close()
            return cnpj, row["DENOM_SOCIAL"]

        # LIKE search — check if multiple distinct CNPJs match
        rows = conn.execute(
            "SELECT DISTINCT REPLACE(REPLACE(REPLACE(CNPJ_CIA,'.',''),'/',''),'-','') as cnpj, "
            "DENOM_SOCIAL FROM cia_aberta "
            "WHERE (UPPER(DENOM_SOCIAL) LIKE ? OR UPPER(DENOM_COMERC) LIKE ?) "
            "AND SIT = 'ATIVO' LIMIT 5",
            (f"%{name.upper()}%", f"%{name.upper()}%"),
        ).fetchall()
        conn.close()

        if len(rows) == 1:
            return rows[0]["cnpj"], rows[0]["DENOM_SOCIAL"]
        # 0 matches or 2+ distinct CNPJs — ambiguous
        return None, None

    except Exception:
        return None, None


# [v2.1.6] ONE auto-sync attempt per ticker per PROCESS. The read path
# (compute_all_ratios runs its engines in a thread pool) used to fire a
# live B3 fetch from EVERY parallel engine call for a ticker that can
# never resolve — an FII's bridge row is PARTIAL (no CNPJ: FIIs are not
# CVM-registered companhias), so `shares_at` re-fetched on every call,
# forever, and a whole-book walk (the 🌱 Sustentabilidade read) took
# minutes of pure network stampede. The tried-set dedupes the attempt
# itself; a failed/partial attempt NEVER retries this process (the
# explicit sync routes still re-sync — they call the engine directly).
_auto_sync_tried: set[str] = set()
_auto_sync_lock = threading.Lock()


def _auto_sync_bridge(ticker: str) -> bool:
    """[v1.2] Auto-sync a ticker into bridge.db. Returns True on success.

    [1.0.0.59] THE SUITE HERMETICITY GUARD (z.ai's P1-1 + claude 1's
    P1 on the 57/58 reviews, the 57 tripwire's 7-8 red CI errors all
    died here): under pytest the self-heal NEVER fires — the missing
    bridge reads the honest miss instead of fetching from the network
    and writing the REAL data root. The empresa proventos self-heal
    owns the same convention (v1.28.6 fix 1); the bridge is the other
    in-test entry (the meta thread → build_company_header →
    resolve_snapshot → shares_at → HERE → bridge_sync →
    _ensure_dividends → a real httpx.get against the B3 portal).

    Called by resolve_company when a ticker isn't in bridge.db. Delegates to
    bridge.sync_engine.sync, which: fetches dividends (if needed) → CAD join →
    upserts bridge.db. If the sync fails (network error, etc.), returns False
    and the resolver falls through to other resolution methods.

    Wrapped in a try/except so resolver failures never crash the caller.
    [v2.1.6] ONE attempt per ticker per process (the _auto_sync_tried set
    above) — the check-and-set sits under one lock so parallel engine
    calls can't stampede the same ticker (the first caller fetches, the
    rest see the attempt already made and fall through instantly).
    """
    tk = (ticker or "").strip().upper()
    if not tk:
        return False
    import os as _os
    if "PYTEST_CURRENT_TEST" in _os.environ:
        return False              # the suite stays hermetic — no heal
    with _auto_sync_lock:
        if tk in _auto_sync_tried:
            return False
        _auto_sync_tried.add(tk)
    try:
        from data_sources.cvm.bridge.sync_engine import sync as bridge_sync
        # [1.0.0.28] THE LIGHT READ-PATH BUDGET (the financeiro hang's
        # network half): the auto-sync rides inside a PAGE READ, and
        # the ISIN fallback's full-ZIP download (up to 120s) used to
        # push a first visit past the client's 3-minute watchdog — the
        # POMO4 page hung on exactly this storm (dividends probe +
        # fetch + the 120s ZIP, once per process). light=True keeps
        # the storm bounded (~15s worst case): a cached isin index
        # answers, no cache reads as an honest miss, and the FULL
        # download stays with the explicit Sincronização routes.
        result = bridge_sync(ticker=tk, force=False, light=True)
        return result.get("status") == "ok"
    except Exception:
        return False


def resolve_company(
    conn: sqlite3.Connection,
    query: str,
    auto_sync: bool = True,
) -> tuple[list[int], str]:
    """Resolve a company identifier to empresa IDs in the connected DB.

    Args:
        conn: SQLite connection to dfp.db or itr.db.
        query: B3 ticker, CNPJ, or company name fragment.
        auto_sync: [v1.2] If True (default), auto-sync the bridge when a ticker
            isn't in bridge.db. This makes the first query for a new ticker
            slower (network fetch) but all subsequent queries instant. Set to
            False for batch operations or tests.

    Returns:
        (empresa_ids, company_name) — list of IDs + the best-matching name.
        ([], "") if not found.

    [v1.0.1 P2] If a name fragment matches multiple distinct companies
    (different CNPJs), returns ([], "") — the caller should surface a
    disambiguation error. This prevents silently merging data from
    unrelated companies.

    [v1.2] Auto-sync-on-demand: when a ticker isn't in bridge.db, the resolver
    calls bridge.sync_engine.sync(ticker=...) transparently, then retries.
    This means you can query DFP/ITR/FRE/IPE with any ticker without pre-syncing
    the bridge — the first query populates it.
    """
    if not query or not query.strip():
        return [], ""

    query = query.strip()

    # Step 1: B3 ticker → bridge → (cnpj, cd_cvm)
    if looks_like_ticker(query):
        # [1.0.0.33] THE VERDICT-BEARING TWIN (openai's P3-10/Q7 on
        # the 1.0.0.32 reviews): resolve_ticker() answers the same
        # local legs as _resolve_via_bridge() plus the THREE-WAY
        # verdict — a locked/malformed local db is "unavailable", not
        # a miss, and the auto-sync below must NOT fire over it (the
        # network would re-walk and try to write through the same
        # locked files). "not_found" keeps the self-healing contract.
        res = resolve_ticker(query)
        cnpj, cd_cvm = res.get("cnpj"), res.get("cd_cvm")
        # 1a. Try CNPJ first (preferred join key)
        # [v1.4] Uses _find_empresa_ids() — direct equality (index) + REPLACE fallback
        if cnpj:
            rows = _find_empresa_ids(conn, cnpj)
            if rows:
                ids = [r["id"] for r in rows]
                return ids, rows[0]["nome"]
        # 1b. [v1.1] Fallback: try cd_cvm (empresas has a cd_cvm column).
        #     This handles the case where the bridge has cd_cvm but no CNPJ
        #     (CAD miss / stale cad.db / very new listing).
        if cd_cvm:
            rows = conn.execute(
                "SELECT id, nome FROM empresas WHERE cd_cvm = ? ORDER BY ano DESC",
                (str(cd_cvm).strip(),),
            ).fetchall()
            if rows:
                ids = [r["id"] for r in rows]
                return ids, rows[0]["nome"]
        # 1c. [v1.2] Auto-sync-on-demand: if the ticker isn't in bridge.db at all
        #     (both cnpj and cd_cvm are None), automatically sync the bridge for
        #     this ticker, then retry. This makes the bridge self-healing — the
        #     first time a ticker is queried, it's fetched + bridged transparently.
        #     Subsequent queries hit the cache (instant).
        #     Disabled when auto_sync=False (e.g., tests, batch operations).
        #     [1.0.0.33] "unavailable" skips the sync: the local dbs exist
        #     but cannot be READ — the network leg cannot fix that, and
        #     the CNPJ/name steps below still get their shot.
        if (auto_sync and cnpj is None and cd_cvm is None
                and res.get("status") != "unavailable"):
            synced = _auto_sync_bridge(query)
            if synced:
                cnpj, cd_cvm = _resolve_via_bridge(query)
                if cnpj:
                    rows = _find_empresa_ids(conn, cnpj)
                    if rows:
                        ids = [r["id"] for r in rows]
                        return ids, rows[0]["nome"]
                if cd_cvm:
                    rows = conn.execute(
                        "SELECT id, nome FROM empresas WHERE cd_cvm = ? ORDER BY ano DESC",
                        (str(cd_cvm).strip(),),
                    ).fetchall()
                    if rows:
                        ids = [r["id"] for r in rows]
                        return ids, rows[0]["nome"]

    # Step 2: CNPJ (14 digits)
    # [v1.4] Uses _find_empresa_ids() — direct equality (index) + REPLACE fallback
    cnpj = cnpj_digits(query)
    if cnpj:
        rows = _find_empresa_ids(conn, cnpj)
        if rows:
            ids = [r["id"] for r in rows]
            return ids, rows[0]["nome"]

    # Step 3a: [v1.0.1] Name → CAD (cad.db) → single CNPJ → DB
    # [v1.4] Uses _find_empresa_ids() — direct equality (index) + REPLACE fallback
    cad_cnpj, cad_name = _resolve_via_cad(query)
    if cad_cnpj:
        rows = _find_empresa_ids(conn, cad_cnpj)
        if rows:
            ids = [r["id"] for r in rows]
            return ids, rows[0]["nome"]
        # CNPJ found in CAD but not in DFP/ITR — company may not have filings
        return [], cad_name or ""

    # Step 3b: [v1.0.1] Fallback — LIKE search in empresas.nome (no CAD available)
    # Guard against ambiguous matches (multiple distinct CNPJs)
    rows = conn.execute(
        "SELECT id, nome, cnpj FROM empresas WHERE nome LIKE ? ORDER BY ano DESC LIMIT 50",
        (f"%{query}%",),
    ).fetchall()
    if rows:
        # Check if all rows belong to the same CNPJ (same company, different years)
        distinct_cnpjs = set(r["cnpj"] for r in rows)
        if len(distinct_cnpjs) > 1:
            # [v1.0.1 P2] Ambiguous — multiple different companies matched.
            # Return empty to signal disambiguation needed.
            company_names = list(set(r["nome"] for r in rows))[:5]
            return [], f"AMBIGUOUS: '{query}' matches {len(distinct_cnpjs)} companies: {company_names}. Use CNPJ or a more specific name."

        # Single company — return all year IDs
        ids = [r["id"] for r in rows]
        return ids, rows[0]["nome"]

    return [], ""


def not_found_message(query: str) -> str:
    """Return a helpful error message for a not-found company."""
    if looks_like_ticker(query):
        return (
            f"Company '{query}' not found. Ticker resolution requires the B3-CVM "
            f"bridge database (bridge.db). Sync it with: "
            f"data_source(domain='cvm', sub_domain='bridge', mode='sync', "
            f"params='{{\"ticker\":\"{query}\"}}'). "
            f"Or search by company name instead: mode='search', "
            f"params='{{\"query\":\"{query}\"}}'"
        )
    return f"Company '{query}' not found in the database."

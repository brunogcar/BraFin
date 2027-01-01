"""run.py — BraFin's single-process launcher (the WebUI at the cut).

[1.0.0.0 THE CUT — docs/webui/SPINOFF.md §5/§6 Phase 3, executed] This is
the agent repo's ``webui.py`` launcher with the agent heritage removed:

  - the AGENT GATEWAY MOUNT IS GONE: ``webui/app.py`` ships without the
    ``core.gateway_backend.routes`` try-block (the §4.1 cut line) —
    /chat, /task, /ws do not exist here, unauthenticated or otherwise;
    there is no --standalone smoke flag because there is nothing to
    skip;
  - the DATA ROOT DEFAULTS TO ``<repo>/database`` (§5's rename — the
    agent's memory_db name stays with the agent repo): the ONE resolver
    chain (data_sources/_base/catalog.resolve_data_root()) answers
    through the precedence .env WEBUI_DATA_ROOT > DATABASE_ROOT
    (cfg.database_root — a RELATIVE value is absolutized against the
    repo root inside core.config, the one normalization every consumer
    shares) > the database/ default;
  - everything else rides as-is: the DB-source gate (WEBUI_DB_SOURCE —
    file, or external over the [1.0.0.41] PostgreSQL read layer),
    the SQLite WAL pass over
    the resolved root, and the uvicorn factory boot.

Lineage: the agent repo's WebUI v2.2.2.6 (github.com/brunogcar/BraFin
is the spin-off destination this file was planned for — the CHANGELOG's
1.0.0.0 row records the cut).

Usage:
    python run.py                    # 127.0.0.1:8000, startup freshness check on
    python run.py --port 7860        # custom port (beats WEBUI_PORT for one run)
    python run.py --reload           # dev mode (auto-restart on change)
    python run.py --no-sync          # skip the startup freshness walk
    python run.py --no-dep-check     # [1.0.0.37] skip the requirements check

[1.0.0.10] WEBUI_PORT — the .env var that owns the DEFAULT port (8000
when unset; the same value the example .env documents). ``--port``
still overrides it for one run.

[1.0.0.37] THE DEPENDENCY AUTO-CHECK (the user's own ask — "it needs
to be automated with run.py like on sdnext so users dont have to read
all the changelogs"): before anything else, run.py verifies the
venv against requirements.txt (pinned lines exactly, unpinned by
presence) and — on drift — reinstalls from the file itself. A
release that bumps a pin heals the user's environment on the next
boot, silently; failures warn + print the manual command and the
boot continues (fail-open — a dep check must never be the reason
the app does not start). ``--no-dep-check`` / BRAFIN_NO_DEP_CHECK=1
opt out (core/dep_check.py owns the contract and its pins).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# ── Bootstrap sys.path (same as the old launcher) ──────────────────────────
_REPO_ROOT = Path(__file__).resolve().parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# ── .env first (the old config's import-time convention, kept): the
# launcher itself reads WEBUI_DATA_ROOT / WEBUI_DB_SOURCE (DATABASE_ROOT
# lines from the repo's .env, with override=True — .env beats the
# process environment (the Windows shadowing fix the agent shipped).
try:
    from dotenv import load_dotenv
    load_dotenv(_REPO_ROOT / ".env", override=True)
except Exception:
    pass

# ── A RELATIVE data root rides the REPO root, not the boot cwd ──────────────
# (the sandbox-verified convention: `WEBUI_DATA_ROOT=database` in .env means
# <repo>/database however the process was started). [1.0.0.1] core.config
# absolutizes DATABASE_ROOT itself (the second load_dotenv could otherwise
# put a relative string back); the launcher's own absolutize stays for
# WEBUI_DATA_ROOT, which core.config deliberately does not touch.
_raw_root = (os.environ.get("WEBUI_DATA_ROOT") or "").strip()
if _raw_root and not os.path.isabs(_raw_root):
    os.environ["WEBUI_DATA_ROOT"] = str((_REPO_ROOT / _raw_root).resolve())


def _data_source_gate() -> int:
    """[v1.28.14 heritage] Validate the DB source contract BEFORE anything
    touches the data (SPINOFF.md §9b). Returns 0 to proceed; 2 = refuse
    (fail-loud beats a half-configured start)."""
    from data_sources._base.catalog import DB_SOURCE_EXTERNAL, db_source, db_url_masked
    try:
        source, url = db_source()
    except ValueError as e:
        print(f"[startup] ERRO: {e}", file=sys.stderr)
        return 2
    if source == DB_SOURCE_EXTERNAL:
        # [1.0.0.41] THE GATE FLIPS — the external layer is live
        # (data_sources/_base/pg.py): every read routes through
        # PostgreSQL, the writes stay on the files (the syncs own
        # them), and the server copy is refreshed by the migration
        # command — never autorun (the user's explicit ask). The
        # honest pre-flight: can the app actually REACH the server?
        import httpx
        try:
            import psycopg
        except ImportError:
            print("[startup] ERRO: WEBUI_DB_SOURCE=external precisa do "
                  "driver — pip install \"psycopg[binary]\" "
                  "(docs/webui/POSTGRES.md).", file=sys.stderr)
            return 2
        try:
            c = psycopg.connect(url, connect_timeout=8)
            c.execute("SELECT 1")
            c.close()
        except Exception as e:
            print(f"[startup] ERRO: a leitura externa não conectou em "
                  f"{db_url_masked(url)} — {e}", file=sys.stderr)
            return 2
        # [1.0.0.44] THE ARCHITECTURE THE USER ASKED FOR — the
        # external DB is the only and truth place for data: reads
        # AND the syncs' writes go to the server (the files are no
        # longer the ingestion buffer). WEBUI_DB_WRITE=file
        # returns 43's files+push contract (the recovery door).
        from data_sources._base.catalog import external_write_target
        if external_write_target() == "postgres":
            print(f"[startup] PostgreSQL é a fonte e o destino — "
                  f"leitura e escrita em {db_url_masked(url)} "
                  "(os syncs gravam DIRETO no servidor; os arquivos "
                  "locais não são mais usados como intermediários — "
                  "docs/webui/POSTGRES.md).", file=sys.stderr)
        else:
            print(f"[startup] leitura externa LIGADA — "
                  f"{db_url_masked(url)} (WEBUI_DB_WRITE=file: os "
                  "syncs gravam os arquivos e o push os copia para o "
                  "servidor a cada veredito — o contrato do 1.0.0.43).",
                  file=sys.stderr)
        return 0
    if url:
        print(f"[startup] AVISO: WEBUI_DB_URL definido ({db_url_masked(url)}) "
              "mas WEBUI_DB_SOURCE=file — a URL fica guardada para o dia "
              "da migração (docs/webui/POSTGRES.md); as leituras seguem "
              "nos arquivos SQLite.", file=sys.stderr)
    return 0


def _index_post_hooks() -> dict:
    """[1.0.0.24] THE COTAHIST INDEX BELT'S RIDE — the startup WAL pass
    opens EVERY db under the data root once; that one guaranteed write
    visit is the boot's window to reach dbs that only ever get OPENED
    (the read-only readers never call ensure_schema, so a cotahist.db
    born under an older schema could full-table-scan forever — the
    2.1s 💼 Carteira (resumo) card the user's profile caught).

    THE WIRING (composition root — core/db_wal stays data-source-
    agnostic, data_sources doesn't know about the boot pass): run.py
    hands enable_wal_on_all_dbs a {filename → hook} map; the cotahist
    hook runs catalog.ensure_indexes(conn) and prints the belt it
    BUILT (only when something was actually missing — the first boot
    after the upgrade says what it added, the quiet boots say
    nothing). A failed hook is logged by db_wal, never fatal (the WAL
    pass stands on its own).
    """
    try:
        from data_sources.b3.cotahist.catalog import ensure_indexes
    except Exception as e:
        print(f"[startup] AVISO: index belt indisponível ({e})",
              file=sys.stderr)
        return {}

    def _cotahist_hook(conn) -> None:
        def _belt_names() -> set[str]:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND "
                "(name LIKE 'idx_cotahist%' OR name LIKE 'idx_deriv%')"
            ).fetchall()
            return {str(r[0]) for r in rows}

        # [1.0.0.26] THE PRE-PRINT (claude 1's P3-5): the belt ran
        # BEFORE the server listens with no output at all, so a
        # missing composite on a LARGE cotahist (years of prints) sat
        # in silence for as long as the one-time CREATE INDEX took.
        # When the table exists and anything is missing the boot says
        # so FIRST — the operator sees a build in progress, never a
        # hang (a fresh install without the table says nothing: the
        # sync's own ensure_schema owns its indexes).
        # [1.0.0.27] DERIVED, NOT HAND-COPIED (z.ai's P3-3 + openai's
        # P3-5 on the 1.0.0.26 round): the set used to hand-copy the
        # five idx_cotahist_* names and MISS the six idx_deriv_* ones
        # — a cotahist already indexed with only the derivatives build
        # due stayed silent through a potentially expensive CREATE.
        # INDEX_BELT_NAMES is derived from the two SQL constants
        # themselves: a seventh index added to either belt can never
        # miss the pre-print again.
        # [1.0.0.28] TABLE-AWARE EXPECTED SET (openai's P3-1 on the
        # 1.0.0.27 round): the pre-print used to compare the WHOLE
        # 11-name belt while only checking that the cotahist table
        # exists — a db with cotahist but no cotahist_derivatives
        # answered "always missing the six idx_deriv_*" and printed
        # the one-time building line on EVERY boot, though
        # ensure_indexes itself correctly skipped the absent half.
        # The expected set is now the union of exactly the BELTS WHOSE
        # TABLES EXIST (INDEX_BELT_BY_TABLE).
        from data_sources.b3.cotahist.catalog import INDEX_BELT_BY_TABLE
        _present = {
            t for t in INDEX_BELT_BY_TABLE
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND "
                "name=?", (t,)).fetchone()}
        _expected = (set().union(*(INDEX_BELT_BY_TABLE[t]
                                   for t in _present))
                     if _present else set())
        if _expected - _belt_names():
            print("[startup] building cotahist.db indexes (one-time — "
                  "may take a moment on a large db)…",
                  file=sys.stderr, flush=True)
        before = _belt_names()
        ensure_indexes(conn)
        built = sorted(_belt_names() - before)
        if built:
            print(f"[startup] cotahist.db indexes built: {', '.join(built)}",
                  file=sys.stderr, flush=True)

    return {"cotahist.db": _cotahist_hook}


def main() -> None:
    import argparse
    # [1.0.0.10] the DEFAULT port reads WEBUI_PORT (the .env var —
    # loaded above with override=True, so the line beats the process
    # environment; 8000 when unset). --port overrides it for one run.
    _env_port: str | int = os.environ.get("WEBUI_PORT", "") or 8000
    try:
        _env_port = int(_env_port)
    except (TypeError, ValueError):
        print(f"[startup] WARNING: WEBUI_PORT '{_env_port}' is not an "
              f"integer — using 8000", file=sys.stderr)
        _env_port = 8000
    parser = argparse.ArgumentParser(description="BraFin — the Brazilian financial data WebUI")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=_env_port,
                        help=f"Port (default: {_env_port} — WEBUI_PORT from .env)")
    parser.add_argument("--reload", action="store_true", help="Dev mode: auto-restart on file change")
    parser.add_argument("--no-sync", action="store_true", help="Skip startup freshness check / auto-sync")
    parser.add_argument("--no-dep-check", action="store_true",
                        help="Skip the requirements.txt dependency check")
    args = parser.parse_args()

    # ── [1.0.0.37] THE DEPENDENCY AUTO-CHECK — BEFORE the uvicorn
    # import (a fresh clone with no deps heals itself right here,
    # before any ImportError can name them) — fail-open, opt-out-able.
    from core.dep_check import dep_check_enabled, ensure_dependencies
    if dep_check_enabled():
        ensure_dependencies(_REPO_ROOT / "requirements.txt")

    try:
        import uvicorn
    except ImportError:
        print("uvicorn not installed. Run: pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(1)

    # ── The DB source gate — BEFORE any data access ────────────────────────
    if (rc := _data_source_gate()) != 0:
        raise SystemExit(rc)

    # ── Critical: SQLite WAL mode BEFORE any request ────────────────────────
    # Concurrent reads (WebUI) + background sync writes need WAL or you get
    # `database is locked`. Idempotent — safe to run on every startup.
    # The root comes from the ONE catalog chain (the launcher's WAL pass
    # walks the same tree the app reads — the v1.28.14 fix, kept).
    # [1.0.0.44] EXTERNAL MODE: the files are no longer the write
    # target — the WAL pass walks a tree nothing writes anymore. The
    # boot's one server-side visit replaces it: the JSON bootstrap
    # (a populated server seeds a fresh machine's stores) + the
    # ONE-TIME index backfill (a server migrated by 42/43 carries
    # PRIMARY KEYs and nothing else — the carteira baselines' 70s
    # cards). Background thread, never blocking the boot.
    try:
        from data_sources._base.catalog import (
            db_source, resolve_data_root,
        )
        _mode, _url = db_source()
    except Exception:
        _mode, _url = "file", None
    if _mode == "external":
        import threading

        def _server_boot() -> None:
            try:
                from webui.services.external_push import (
                    boot_maintenance, bootstrap_json_store,
                )
                for name in ("webui_portfolio.json",
                             "webui_settings.json"):
                    note = bootstrap_json_store(name)
                    if note:
                        print(f"[startup] {name}{note}",
                              file=sys.stderr, flush=True)
                boot_maintenance()
            except Exception as e:
                print(f"[startup] AVISO: o pass externo falhou ({e})",
                      file=sys.stderr)
            # [1.0.0.46] THE PAINEL WARM PASS (the user's own slow-card
            # pair: 💰 Últimos proventos 22.2s · 💼 Carteira's ledger
            # leg 11.9s — the cold per-ticker events walk paid on the
            # FIRST render): the boot thread warms the proventos cache
            # in the background so the first Painel of the day answers
            # from memory. Never blocks the boot; file mode reads fast
            # enough that the pass is external-only.
            try:
                from webui.services.painel.home import HomeService
                note = HomeService.warm_proventos_cache()
                if note:
                    print(f"[startup] {note}", file=sys.stderr,
                          flush=True)
            except Exception as e:
                print(f"[startup] AVISO: o aquecimento do Painel "
                      f"falhou ({e})", file=sys.stderr)

        threading.Thread(target=_server_boot, daemon=True,
                         name="external-boot").start()
    else:
        try:
            from core.db_wal import enable_wal_on_all_dbs
            _wal_root, _root_label = resolve_data_root()
            enabled, already, failed = enable_wal_on_all_dbs(
                database_root=_wal_root, post_hooks=_index_post_hooks())
            print(f"[startup] SQLite WAL: {enabled} enabled, {already} already "
                  f"WAL, {failed} failed (root: {_wal_root})", file=sys.stderr)
            if failed:
                print(f"[startup] WARNING: {failed} DBs failed WAL setup (may be read-only or locked)",
                      file=sys.stderr)
        except Exception as e:
            print(f"[startup] WARNING: WAL setup failed: {e}", file=sys.stderr)

    # ── Launch ────────────────────────────────────────────────────────────────
    # --no-sync must reach create_app(), but uvicorn factory mode can't take
    # arguments — and with --reload the app runs in a child process. An env
    # var is the one channel that survives both. Consumer: webui/app.py.
    if args.no_sync:
        os.environ["WEBUI_NO_SYNC"] = "1"
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    if args.host not in ("127.0.0.1", "localhost", "::1") and os.environ.get("WEBUI_ALLOW_LAN") != "1":
        print("[startup] WARNING: non-loopback bind requires WEBUI_ALLOW_LAN=1 — "
              "TrustedHostMiddleware will reject requests.", file=sys.stderr)
    # [1.0.0.67] THE VERSION RIDES THE BANNER (the user's ask: "on
    # server startup display commit version like 1.0.0.65") — the one
    # version stamp (core/version.py) prints on the first startup
    # line, so the console always names the build it is running.
    try:
        from core.version import __version__ as _app_version
        _ver = f" (v{_app_version})" if _app_version else ""
    except Exception:
        _ver = ""
    print(f"[startup] BraFin{_ver} on http://{display_host}:{args.port}", file=sys.stderr)
    print(f"[startup] Docs:   http://{display_host}:{args.port}/docs", file=sys.stderr)
    print(f"[startup] WebUI:  http://{display_host}:{args.port}/webui", file=sys.stderr)
    print(f"[startup] Startup freshness check: {'disabled' if args.no_sync else 'enabled'}", file=sys.stderr)

    uvicorn.run(
        "webui.app:create_app",
        host=args.host,
        port=args.port,
        factory=True,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()

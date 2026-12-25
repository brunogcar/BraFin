"""webui/app.py — FastAPI app factory for the WebUI.

[WebUI v1] Creates the FastAPI app. Mounts:
  - /webui/*         → HTML pages (server-rendered Jinja2)
  - /api/webui/*     → JSON data + HTMX partials
  - /api/webui/sync/* → sync status + SSE stream
  - /api/v1/*        → [1.0.0.5] the casca — the versioned read-only
                       JSON surface for non-browser consumers (the MCP
                       server wraps the same builders)
  - /static/*        → CSS, JS, vendor (HTMX, Alpine, Chart.js)

[1.0.0.0 THE CUT] The agent gateway mount (/chat, /task, /ws, /health,
…) does NOT exist here — the WebUI's own surface above is the whole
app (one process, one port, loopback-only). There is no MCP bridge, no
agent tool execution, and no WebSocket anywhere (the live-connection
surface is SSE).

[WebUI v1.5] HARDENING:
  - TrustedHostMiddleware: loopback-only by default (127.0.0.1, localhost,
    ::1) — the whole app answers without authentication, so binding
    --host 0.0.0.0 requires WEBUI_ALLOW_LAN=1 (the accidental-LAN hole
    stays closed at the cut).
  - CORS: origin regex covers any localhost port (was hardcoded to
    :8000/:3000 — a custom --port silently broke the allow-list).
  - --no-sync is honored via the WEBUI_NO_SYNC env var (set by webui.py;
    survives uvicorn's factory + --reload subprocess boundaries).
  - The lifespan uses the routes' SyncService singleton (was a 3rd
    instance) and its freshness check is skipped when --no-sync is set.

[v1.20] THE SYSTEM SURFACE:
  - RequestLoggingMiddleware (pure ASGI — SSE-safe) feeds every request
    (method/path/status/duration) into the system log ring buffer; a
    RingBufferHandler on the root logger captures WARNING+ Python
    records (unhandled ASGI exceptions included). Both live in
    webui/services/syslog.py with the 📜 drawer's data.
  - webui/routes/system.py mounts /api/webui/logs(+/stream) and
    /api/webui/settings(+/PUT) — the schema-driven settings store
    (webui/services/settings.py, memory_db/webui_settings.json).
  - The lifespan now ALSO: logs its steps to the system log, honors
    sync.auto_on_startup (sync the stale sources at boot — the
    "Sincronizar tudo" semantics), and starts the periodic auto-sync
    scheduler (sync.schedule_hours; 0 = off) unless --no-sync.

[v1.22] CrossSiteGuardMiddleware (pure ASGI): cross-site MUTATIONS
(POST/PUT/DELETE/PATCH) are rejected at the gate — browsers send
"simple" cross-site requests (text/plain bodies) with no CORS
preflight, and request.json() parses any content type, so any web
page could create users/transactions on a loopback-bound server.
Sec-Fetch-Site: cross-site is always rejected; a non-loopback Origin
is rejected unless WEBUI_ALLOW_LAN=1 (an explicit trust decision).
"""
from __future__ import annotations

import json
import os
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles


def _allow_lan() -> bool:
    return os.environ.get("WEBUI_ALLOW_LAN", "") == "1"


# ── [v1.22] CSRF guard ─────────────────────────────────────────────────────

class CrossSiteGuardMiddleware:
    """Reject cross-site MUTATIONS before they reach any route.

    Browsers send "simple" cross-site requests (POST with text/plain or
    form bodies) WITHOUT a CORS preflight, and Starlette's
    request.json() parses any content type — so any web page could
    create users/accounts/transactions on a loopback-bound server (the
    response is unreadable cross-origin, but the WRITE is not). Two
    signals close it:
      - ``Sec-Fetch-Site: cross-site`` → always reject (modern
        browsers; the WebUI's own fetches are same-origin);
      - ``Origin`` present and not loopback → reject unless
        WEBUI_ALLOW_LAN=1 (a LAN-exposed instance is an explicit trust
        decision; LAN browsers navigate same-origin and pass).
    Non-browser clients (curl, the gateway SDKs) send neither header
    and pass untouched. GET/HEAD are never touched — SSE included.
    Pure ASGI (the RequestLoggingMiddleware posture — no
    BaseHTTPMiddleware event-loop tax).
    """

    _MUTATING = frozenset({"POST", "PUT", "DELETE", "PATCH"})
    _LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("method") in self._MUTATING:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                       for k, v in scope.get("headers", [])}
            if headers.get("sec-fetch-site", "").lower() == "cross-site":
                await self._forbid(send)
                return
            origin = headers.get("origin") or ""
            if origin and not _allow_lan():
                host = origin.split("//", 1)[-1].split("/", 1)[0].strip()
                if host.startswith("["):                 # http://[::1]:8000
                    host = host[1:host.find("]")] if "]" in host else host
                else:
                    host = host.split(":", 1)[0]
                if host.lower() not in self._LOOPBACK:
                    await self._forbid(send)
                    return
        await self.app(scope, receive, send)

    @staticmethod
    async def _forbid(send) -> None:
        body = json.dumps(
            {"_error": "Requisição entre sites bloqueada — abra o WebUI "
                      "diretamente em http://127.0.0.1:8000/webui."}
        ).encode("utf-8")
        await send({
            "type": "http.response.start",
            "status": 403,
            "headers": [(b"content-type", b"application/json; charset=utf-8"),
                        (b"content-length", str(len(body)).encode("ascii"))],
        })
        await send({"type": "http.response.body", "body": body})


def _syslog():
    """Lazy import — avoids import cycles during package init."""
    from webui.services.syslog import syslog
    return syslog


def _settings():
    from webui.services.settings import settings_service
    return settings_service()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan: startup schema self-heal + freshness check + shutdown.

    The freshness check never syncs (logs stale sources only).
    WEBUI_NO_SYNC=1 (set by `python webui.py --no-sync`) skips it.
    """
    # [1.0.0.36] THE IMPORT PRE-WARM (the sandbox's flaky-hang class,
    # reproduced at 1.0.0.34 too — the timing, not the diff): the
    # screener/comparison dispatch their fetches to a THREAD POOL, and
    # the first request could race two workers into the same lazily-
    # imported skills chain (snapshot.resolve_snapshot's own "lazy so
    # it never cycles" imports) — a first-import race on the pool. The
    # chains import ONCE here, in the boot thread, before any worker
    # exists: the request path never imports, it only reads
    # sys.modules. The warm list lives with its owner (the screener's
    # own executor seam) — this stays a call, not a second inventory.
    # [1.0.0.37] THE CLAIM IS EXECUTED, NOT PROSE (minimax's P1-1 +
    # mistral's F1 + openai's P2-1 on the 1.0.0.36 reviews): the warm
    # list is the workers' OWN import set now (16 modules — the
    # 1.0.0.36 list warmed 4), each entry carries its own try, and
    # tests/webui/test_screener_prewarm.py's census subprocess fails
    # if any worker-path lazy import is missing from it. The earlier
    # wording blamed "a tracing import wrapper" — a wrapper the tree
    # does not carry (minimax's P2-10); what was observed was a
    # first-import race on the worker threads, and the warm is its
    # mitigation.
    try:
        from webui.services.tools.screener import prewarm_request_imports
        prewarm_request_imports()
    except Exception:  # pragma: no cover — never block startup
        pass

    # [v1.18] Startup schema self-heal for the acoes evolution store.
    # v1.17 added stocks_history to the acoes catalog's CREATE TABLE IF NOT
    # EXISTS script — but the table only materialized on the first ddm-acoes
    # SYNC after the upgrade, so the preflight panel kept showing "tabelas
    # ausentes: stocks_history" on DBs last synced by a pre-v1.17 process
    # (a stale server that was never restarted can even re-sync without
    # creating it — the running code is the old one). Ensuring the schema
    # AT BOOT closes the gap: the table exists as soon as the server
    # starts, the diagnostic clears without a sync, and the NEXT sync
    # fills it (the v2 sync engine still preserves the previous `stocks`
    # snapshot into it on the way). Idempotent (CREATE IF NOT EXISTS,
    # ~5ms); only runs when the DB already exists (a fresh install keeps
    # the "arquivo não encontrado" preflight message — that's a sync
    # hint, not a migration case); failures log to stderr and never block
    # startup (the preflight panel remains the reporter).
    try:
        from data_sources.ddm.acoes.catalog import (
            connect as _acoes_connect, db_path as _acoes_db_path,
            ensure_schema as _acoes_ensure_schema,
        )
        if _acoes_db_path().exists():
            _conn = _acoes_connect(read_only=False)
            try:
                _acoes_ensure_schema(_conn)
            finally:
                _conn.close()
            print("[webui] Startup: acoes schema ensured (stocks_history)",
                  file=sys.stderr)
    except Exception as e:  # pragma: no cover — never block startup
        print(f"[webui] Startup: acoes schema ensure skipped ({e})",
              file=sys.stderr)

    if os.environ.get("WEBUI_NO_SYNC", "") == "1":
        print("[webui] Startup freshness check skipped (--no-sync)", file=sys.stderr)
        _syslog().log("info", "startup",
                      "WebUI iniciado (verificação e agenda de sync desligadas — --no-sync)")
    else:
        print("[webui] Startup: freshness check", file=sys.stderr)
        _syslog().log("info", "startup", "WebUI iniciado — verificando fontes…")

        def _check():
            try:
                # Reuse the sync router's service instance (the app used to
                # create a 3rd SyncService here — routes had two more).
                from webui.routes.sync import _sync_service
                fresh = _sync_service.freshness()
                stale = [k for k, v in fresh.items() if v.get("stale")]
                if stale:
                    msg = f"{len(stale)} fontes desatualizadas: {', '.join(stale)}"
                    print(f"[webui] {msg}", file=sys.stderr)
                    _syslog().log("warning", "startup", msg)
                    # [v1.20] sync.auto_on_startup — the "Sincronizar tudo"
                    # semantics at boot (stale sources only, background
                    # threads, deduped per source). Off by default.
                    if _settings().get("sync.auto_on_startup", False):
                        res = _sync_service.trigger_sync_all(stale_only=True)
                        n = len(res.get("started", []))
                        _syslog().log("info", "startup",
                                      f"Sincronização automática ao iniciar: {n} fonte(s)"
                                      f" em andamento")
                else:
                    print("[webui] All sources fresh", file=sys.stderr)
                    _syslog().log("info", "startup", "Todas as fontes atualizadas")
            except Exception as e:
                print(f"[webui] Freshness check failed: {e}", file=sys.stderr)
                _syslog().log("error", "startup", f"Falha na verificação de fontes: {e}")

        # [1.0.0.34] THE START-UP WRAPS (openai's P3 on the 1.0.0.33
        # reviews): a RuntimeError from Thread.start() (thread/memory
        # exhaustion — the same class the request-path unwinds own)
        # escaped the lifespan BEFORE yield and the WebUI never
        # finished booting. These workers are OPTIONAL — a failed
        # start logs and the app still serves (the freshness check
        # reruns on the next boot; the recurrence page ticks cover
        # the loop).
        try:
            threading.Thread(target=_check, daemon=True).start()
        except Exception as e:  # pragma: no cover — resource exhaustion
            print(f"[webui] Startup: freshness-check thread failed to "
                  f"start ({e}) — the panel's own freshness lines still "
                  f"answer", file=sys.stderr)

        # [v1.20] Periodic auto-sync scheduler (sync.schedule_hours; 0 =
        # off). Daemon thread with an Event-based stop; the interval is
        # re-read every cycle so a settings change applies without a
        # restart. Skipped entirely under --no-sync.
        from webui.routes.sync import _sync_service
        _sync_service.start_scheduler()

    # [v2.0.10] 🔁 The recurrence loop — the monthly Movimentação/
    # Transação agendamentos materialize on their day even when nobody
    # opens the app (the page-load ticks still cover restarts; this
    # daemon catches the due days in between). One pass at boot + a
    # hourly re-check (a date compare per rule when nothing is due).
    def _recurrence_boot():
        try:
            from webui.services.carteira.portfolio import portfolio_service
            made = portfolio_service().run_recurrences()
            if made:
                _syslog().log("info", "agendamentos",
                              f"{made} agendamento(s) materializado(s) no "
                              "início do dia")
        except Exception as e:  # never block startup
            print(f"[webui] recurrence boot failed: {e}", file=sys.stderr)

    _rec_stop = threading.Event()

    def _recurrence_loop():
        while not _rec_stop.wait(3600.0):    # hourly, event-interruptible
            try:
                from webui.services.carteira.portfolio import portfolio_service
                portfolio_service().run_recurrences()
            except Exception:
                pass                          # the boot/page ticks retry

    # [1.0.0.34] THE START-UP WRAPS (see the freshness-check note): a
    # failed Thread.start() must never abort the lifespan — the
    # recurrence rules materialize on the next boot/page tick.
    try:
        threading.Thread(target=_recurrence_boot, daemon=True).start()
    except Exception as e:  # pragma: no cover — resource exhaustion
        print(f"[webui] Startup: recurrence boot thread failed to "
              f"start ({e})", file=sys.stderr)
    try:
        threading.Thread(target=_recurrence_loop, daemon=True,
                         name="portfolio-recurrences").start()
    except Exception as e:  # pragma: no cover — resource exhaustion
        print(f"[webui] Startup: recurrence loop failed to start ({e})",
              file=sys.stderr)

    yield

    print("[webui] Shutdown", file=sys.stderr)
    _syslog().log("info", "startup", "WebUI encerrado")
    try:
        from webui.routes.sync import _sync_service
        _sync_service.stop_scheduler()
    except Exception:
        pass


def create_app() -> FastAPI:
    """Create and configure the WebUI FastAPI app."""
    app = FastAPI(
        title="Brazilian Financial Data WebUI",
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ── Trusted hosts: loopback-only unless WEBUI_ALLOW_LAN=1 ───────────────
    # The mounted gateway routes (/task, /chat, /ws) run agent tools with no
    # auth; DNS-rebinding and accidental `--host 0.0.0.0` are closed off.
    # "0.0.0.0" is kept as a Host value (browsing http://0.0.0.0:PORT works).
    if _allow_lan():
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["*"])
    else:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=["127.0.0.1", "localhost", "0.0.0.0", "::1"],
        )

    # ── CORS (any localhost port — the old hardcoded :8000/:3000 list broke
    #    silently on custom --port) ─────────────────────────────────────────
    # [1.0.0.34] the IPv6 loopback joins the regex (the seam sweep's
    # P4): TrustedHost and the cross-site guard both already accept
    # ::1 — a browser on http://[::1]:8000 was the one loopback form
    # the CORS layer rejected.
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=(
            r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    # ── Static files (CSS, JS, vendor) ──────────────────────────────────────
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # ── [v1.22] CSRF guard: cross-site mutations rejected at the gate ─────
    # Added BEFORE the logging middleware so rejections are logged too
    # (add_middleware prepends: last added = outermost).
    app.add_middleware(CrossSiteGuardMiddleware)

    # ── [v1.20] System log capture: requests + Python logging WARNING+ ──────
    # Outermost middleware (last added = first to see the request) so even
    # TrustedHost rejections are logged. Pure ASGI — SSE streams untouched.
    # [v1.28.1] + the print() tee — every [ratios]/[webui] line the
    # terminal prints also lands in the 📜 drawer (the "powershell logs"
    # ask); uvicorn's own INFO banners are hooked in too.
    from webui.services.syslog import (
        RequestLoggingMiddleware, attach_logging_handler, attach_print_tee,
    )
    app.add_middleware(RequestLoggingMiddleware)
    attach_logging_handler()
    attach_print_tee()

    # ── WebUI routes ─────────────────────────────────────────────────────────
    from webui.routes import (pages, api, sync, preflight, system,
                               portfolio, public)
    app.include_router(pages.router)
    app.include_router(api.router)
    app.include_router(sync.router)
    app.include_router(preflight.router)  # [v1.7] pre-flight checks
    app.include_router(system.router)     # [v1.20] logs + settings
    app.include_router(portfolio.router)  # [v1.21] carteira (portfolio)
    # [1.0.0.5] THE CASCA'S REST DOOR — the versioned, read-only JSON
    # surface for non-browser consumers (agents, scripts, LM Studio;
    # the MCP server's mcp_server.py wraps the same builders). Loopback
    # posture unchanged — the same TrustedHost/CORS/CSRF guards ride.
    app.include_router(public.router)

    # ── [1.0.0.0 THE CUT] The agent gateway mount is GONE ────────────────────
    # The agent repo's webui/app.py carried the §4.1 CUT LINE here — the
    # try-block mounting the agent's MCP gateway routers (/chat, /task,
    # /ws — unauthenticated agent tools) so the WebUI could also drive
    # the agent.
    # The standalone ships WITHOUT it (SPINOFF.md §6 Phase 3: the block
    # DROPS, it does not move): the routes do not exist here, and the
    # security posture of the standalone is simply loopback-only by
    # default (the /chat //task //ws warnings of the old docs describe
    # routes that are gone).

    # ── Root redirect to /webui ─────────────────────────────────────────────
    from fastapi.responses import RedirectResponse

    @app.get("/", include_in_schema=False)
    async def root_redirect():
        return RedirectResponse(url="/webui", status_code=302)

    return app

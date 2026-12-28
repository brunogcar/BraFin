"""data_sources/_base/catalog.py — Cross-domain SQLite catalog helpers.

Shared infrastructure for all data_source domains (bcb, b3, cvm, ddm).
Centralizes the connect/db_path/data_dir pattern that was duplicated
across 4 domains (7+ copies of the same 18-line connect() function).

[Phase 4 C1] Extracted per code review — the catalog layer is the only
genuinely cross-domain concern (SQLite connection plumbing). Sync/fetcher
patterns stay domain-specific (DDM scrapes HTML, CVM downloads ZIPs, etc.).

[Phase 4 C4] Adopted by all 4 domains (DDM, BCB, B3, CVM). The per-domain
`*_data_dir()` / `*_db_path()` / `connect_*()` helpers are now thin
wrappers that delegate to `data_dir(domain)` / `connect(...)` here.

[v1.28.14] THE data-root + DB-source contract lives here (one home):
``resolve_data_root()`` is the ONE authoritative chain — the per-domain
dirs, the WebUI's JSON stores (``webui_settings.json`` /
``webui_portfolio.json`` via ``data_file()``), the preflight panel and
the launcher's WAL pass all resolve through it (the wave-2 external
reviews proved the private copies drift: WEBUI_DATA_ROOT moved the
SQLite DBs and left the JSON stores behind, silently forking
settings/portfolio at the handoff); ``db_source()`` is the
file-today/external-later contract (docs/webui/SPINOFF.md §9b).

Functions:
  - resolve_data_root()  -> (Path, str)  [v1.28.14] the ONE chain (root +
                            source label from the same call — no consumer
                            can ever disagree about which rule won)
  - data_dir(domain)     -> Path  (database/<domain>/ via resolve_data_root)
  - data_file(filename)  -> Path  [v1.28.14] a root-level data file (the
                            JSON stores) — no mkdir (diagnostics contract)
  - db_path(domain, filename) -> Path
  - connect(path, source_name, read_only=True) -> sqlite3.Connection
  - db_source()          -> (str, str | None)  [v1.28.14] the DB source
                            contract — WEBUI_DB_SOURCE (file|external) +
                            WEBUI_DB_URL, fail-loud on every bad shape
                            (SPINOFF.md §9b)
  - db_url_masked(url)   -> str   [v1.28.14] the URL for display/logs —
                            credentials never echo
  - data_root_source()   -> str   the label alone (resolve_data_root()[1];
                            kept for the preflight panel + the pinned tests)
"""
from __future__ import annotations

import os
import sqlite3
import sys
import threading
import time
from pathlib import Path
from data_sources._sqlite_uri import ro_uri  # [1.0.0.35]


# [1.0.0.31] the repo root for the env-root normalization (see
# resolve_data_root): data_sources/_base/catalog.py → repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


# ── the DB source contract (v1.28.14 — docs/webui/SPINOFF.md §9b) ────────────
DB_SOURCE_FILE = "file"           # the SQLite files under the data root (today)
DB_SOURCE_EXTERNAL = "external"   # an external DB via WEBUI_DB_URL (PostgreSQL
                                   # — the decided engine; the external READ
                                   # path arrives with the migration phase)
_EXTERNAL_URL_PREFIXES = ("postgresql://", "postgres://")


def db_source() -> tuple[str, str | None]:
    """[v1.28.14] The DB source contract — what the data layer reads.

    Returns ``(source, url)``: ``("file", None)`` — the SQLite files
    under the data root; ``("external", url)`` — the PostgreSQL READ
    layer ([1.0.0.41]: ``data_sources/_base/pg.py`` answers every
    ``connect(read_only=True)`` through a translated-dialect psycopg
    connection; the WRITES stay on the files — the syncs own them —
    and the server copy is refreshed by ``python -m
    database.migrate_pg --refresh`` (never autorun; the user's
    explicit ask). SPINOFF.md §9b records the full plan; the
    migration phase's step-4 flip is THIS flag going live.

    Fail-loud on every bad shape (ValueError, PT-BR): an unknown
    ``WEBUI_DB_SOURCE`` (the typo case), ``external`` without
    ``WEBUI_DB_URL``, or a non-PostgreSQL URL (PostgreSQL is the decided
    engine — §9b records why the others lost). A URL set while the source
    is ``file`` is returned untouched — the caller warns (the knob is
    staged for the migration, ignored until then).
    """
    raw = (os.environ.get("WEBUI_DB_SOURCE") or DB_SOURCE_FILE).strip().lower()
    if raw not in (DB_SOURCE_FILE, DB_SOURCE_EXTERNAL):
        raise ValueError(
            f"WEBUI_DB_SOURCE inválido: {raw!r} — use 'file' (os arquivos "
            "SQLite do data root) ou 'external' (WEBUI_DB_URL; a leitura "
            "externa chega com a fase de migração — SPINOFF.md §9b).")
    url = (os.environ.get("WEBUI_DB_URL") or "").strip() or None
    if raw == DB_SOURCE_EXTERNAL:
        if not url:
            raise ValueError(
                "WEBUI_DB_SOURCE=external exige WEBUI_DB_URL "
                "(postgresql://…) — veja SPINOFF.md §9b.")
        if not url.startswith(_EXTERNAL_URL_PREFIXES):
            got = url.split("://", 1)[0]
            raise EnvKnobError(
                "WEBUI_DB_URL deve ser PostgreSQL (postgresql://…) — a "
                "decisão de engine está registrada no SPINOFF.md §9b "
                f"(recebido: {got}://…).")
    return raw, url


class EnvKnobError(sqlite3.OperationalError, ValueError):
    """[1.0.0.46] z.ai's P3 on 45: a misspelled WEBUI_DB_WRITE /
    WEBUI_DB_SOURCE knob raised a bare ValueError that escaped every
    ``except sqlite3.Error`` handler the engines own — the sync
    trigger 500'd instead of surfacing the PT-BR message in the app's
    own error UX. Dual-base keeps BOTH worlds: the sqlite-shaped
    catches own it now, and any ValueError reader keeps working."""


def external_write_target() -> str:
    """[1.0.0.44] Where the sync engines' WRITES land when
    ``WEBUI_DB_SOURCE=external``: ``"postgres"`` (the default — the
    direct-write layer; the server is the single source of truth, the
    user's own ask) or ``"file"`` (``WEBUI_DB_WRITE=file`` — 43's
    contract: the files stay the ingestion buffer and the external
    push copies them after every verdict). In file mode the answer is
    ``"file"`` regardless (the knob only exists for external).

    [1.0.0.45] z.ai's P3 — UNKNOWN VALUES FAIL LOUD: ``fille``,
    ``psql``, ``truee`` silently meant "postgres" and the user
    believed they had engaged the recovery door while the direct
    writes kept flowing. The known vocabulary answers; anything else
    raises the same PT-BR shape ``db_source()`` owns."""
    raw = (os.environ.get("WEBUI_DB_WRITE") or "postgres").strip().lower()
    if raw in ("", "postgres", "pg", "true", "1", "yes", "on"):
        return "postgres"
    if raw in ("file", "0", "false", "no", "off"):
        return "file"
    raise EnvKnobError(
        f"WEBUI_DB_WRITE inválido: {raw!r} — use 'postgres' (os syncs "
        "escrevem o servidor direto — o padrão) ou 'file' (o contrato "
        "1.0.0.43: os arquivos seguem o buffer e o push copia; a porta "
        "de recuperação).")


def db_url_masked(url: str | None) -> str:
    """[v1.28.14] The URL for display — credentials never echo to logs
    or panels (postgresql://user:pass@host/db → postgresql://…@host/db).

    [1.0.0.43] claude 1's P2-4 (RAN on 42): a query-string credential
    — ``postgresql://localhost/brafin?user=bruno&password=s3cret`` —
    carries no ``@`` and echoed UNMASKED to the console. The
    query-string password/pass secrets are masked on every shape now
    (the masked display keeps the host/bank readable)."""
    if not url:
        return ""
    out = url
    if "://" in out and "@" in out:
        scheme, rest = out.split("://", 1)
        _creds, _sep, hostpart = rest.rpartition("@")
        out = f"{scheme}://…@{hostpart}"
    if "?" in out:
        base, _sep, query = out.partition("?")
        parts = []
        for kv in query.split("&"):
            key = kv.partition("=")[0].strip().lower()
            if key in ("password", "pass", "pwd") and "=" in kv:
                k, _eq, _v = kv.partition("=")
                parts.append(f"{k}=…")
            else:
                parts.append(kv)
        out = base + "?" + "&".join(parts)
    return out


def resolve_data_root() -> tuple[Path, str]:
    """[v1.28.14] THE one authoritative data-root chain — (root, source
    label) from the SAME call, so the engines, the JSON stores, the
    preflight panel and the launcher's WAL pass can never disagree about
    which rule won (the wave-2 reviews proved the private copies drift).

    Resolution order (the copies die, not the chain):
      1. ``WEBUI_DATA_ROOT`` env var — the explicit, fail-closed knob
         ([v1.28.12] the standalone spin-off's documented data root; it
         beats everything so a wrong cwd/env can never shadow it).
      2. ``core.config.cfg.database_root`` (canonical — set via the
         ``DATABASE_ROOT`` env var in .env, absolutized against the repo
         root when relative; defaults to ``<repo>/database`` — the
         product's own name, [1.0.0.1] the agent-era root attribute
         heritage renamed).
      3. ``cwd / "database"`` (fallback when ``core.config`` can't be
         imported — e.g. standalone scripts without the package on
         sys.path) — WARNS LOUDLY once per process: a cwd-resolved
         root is the #1 silent-DB-fork risk (empty app, forked syncs)
         and must never pass silently.

    Does NOT mkdir (the preflight contract: diagnostics must never leave
    empty trees behind) — ``data_dir()`` creates what it needs.

    Precedence note (documented in §9b): ``core.config`` loads .env with
    ``override=True`` (the agent's Windows shadowing fix), so a
    ``WEBUI_DATA_ROOT`` line in .env ALSO beats the process environment
    — the real precedence is .env-first, not process-env-first.
    """
    env_root = os.environ.get("WEBUI_DATA_ROOT")
    if env_root:
        # [1.0.0.31] the seam audit's P2 — NORMALIZED BEFORE USE: the
        # raw value rode as-is, so a RELATIVE value (``WEBUI_DATA_ROOT=database``
        # via ``uvicorn webui.app`` instead of run.py, which normalizes)
        # silently forked the whole DB tree against the CWD — and the
        # env rule WINS, so the loud cwd-fallback warning below never
        # fired. Strip, expand ``~`` (the audit's P3: a literal
        # ``<repo>/~/data`` directory is a silent wrong root), and
        # absolutize relative values against the REPO ROOT (run.py's
        # own rule, now shared by every entry point).
        env_root = os.path.expanduser(env_root.strip())
        p = Path(env_root)
        if not p.is_absolute():
            p = _REPO_ROOT / p
        return p, "env"
    try:
        from core.config import cfg
        database_root = getattr(cfg, "database_root", None)
    except Exception:
        database_root = None
    if database_root:
        return Path(database_root), "config"
    # the last resort: warn LOUDLY, once per process (a silent cwd root
    # is how the DBs fork — see data_root_source's docstring)
    if not getattr(resolve_data_root, "_warned_cwd_fallback", False):
        resolve_data_root._warned_cwd_fallback = True  # type: ignore[attr-defined]
        print(
            "[data_sources] AVISO: core.config indisponível — resolvendo o "
            "data root a partir do DIRETÓRIO ATUAL ("
            + str(Path.cwd() / "database") + "). Set WEBUI_DATA_ROOT para "
            "fixar o caminho. Um cwd errado significa DBs vazios/forkados "
            "— veja docs/webui/SPINOFF.md §9b.",
            file=sys.stderr)
    return Path.cwd() / "database", "cwd-fallback"


def data_root_source() -> str:
    """[v1.28.12] Which resolution rule wins for the data root — the
    preflight panel shows this so a cwd-fallback root is VISIBLE, not
    silent. Returns one of ``env`` / ``config`` / ``cwd-fallback``.

    External review proved the fork scenario: run from a directory with
    no ``database/`` and the cwd fallback mkdirs a fresh EMPTY tree —
    the app then shows empty pages, and a sync writes to a FORKED set of
    DBs. The fallback stays (standalone scripts without the agent
    package rely on it) but it is never silent again.

    [v1.28.14] Thin wrapper over ``resolve_data_root()`` — the ONE chain
    (new callers want the (root, label) pair from a single call; the
    preflight panel + the pinned tests keep this label-only entry point).
    """
    return resolve_data_root()[1]


def data_dir(domain: str) -> Path:
    """Return the data directory for a domain.

    Resolution: ``resolve_data_root()`` — the ONE chain ([v1.28.12] the
    chain was born here; [v1.28.14] the last private copies — preflight's
    private data-root copies and the JSON stores' own — route through it
    too, so
    a ``WEBUI_DATA_ROOT`` can never again move the SQLite DBs and leave
    ``webui_settings.json`` / ``webui_portfolio.json`` behind).

    Creates the directory if it doesn't exist (idempotent — safe to call
    on every read or write path).

    [Phase 4 C4 bugfix, kept for the record] This function used to
    consult a ``MEMORY_DB_ROOT`` env var that nothing ever set (tests
    patching ``cfg.database_root`` were silently ignored); the chain has
    been unified on the config's data-root attribute ever since
    (``cfg.database_root`` since [1.0.0.1]).
    """
    d = resolve_data_root()[0] / domain
    d.mkdir(parents=True, exist_ok=True)
    return d


def data_file(filename: str) -> Path:
    """[v1.28.14] Path of a root-level data file — the WebUI's JSON
    stores (``webui_settings.json`` / ``webui_portfolio.json``): the
    stores' half of the ONE chain (same resolver, no domain subdir).

    No mkdir — the diagnostics contract: probes may resolve without
    ever creating anything (the writers' atomic_write runs where the
    root already exists — any ``data_dir()`` call creates it).
    """
    return resolve_data_root()[0] / filename


def db_path(domain: str, filename: str) -> Path:
    """Return the path to <domain>/<filename> in the data root."""
    return data_dir(domain) / filename


def wal_aware_mtime_ns(path) -> int:
    """[1.0.0.24] THE WAL-AWARE STAMP — the max mtime over a db file
    and its WAL sidecars (``-wal`` · ``-shm``), the honest "the data
    moved" tick.

    THE PROBLEM (the 1.0.0.23 reviews' shared finding): every
    mtime-keyed cache/memo in the app watched the db FILE alone, but
    the boot pass runs every db in WAL mode (core/db_wal), and in WAL
    a sync's writes ride the ``-wal`` sidecar — the main file's mtime
    only moves when a CHECKPOINT folds the log back (whenever SQLite
    feels like it, possibly hours later). A memo keyed on the plain
    st_mtime could serve stale reads over freshly-synced data for the
    whole gap. The sidecars' mtimes move on every writer commit, so
    the max of the three is the stamp that never misses a write.

    Missing sidecars contribute nothing (a checkpointed or fresh db);
    a missing db answers 0 (the caller's own not-synced path owns
    that verdict — never an invented stamp here).
    """
    try:
        p = Path(path)
        best = p.stat().st_mtime_ns
    except OSError:
        return 0
    for suffix in ("-wal", "-shm"):
        try:
            side = p.parent / (p.name + suffix)
            best = max(best, side.stat().st_mtime_ns)
        except OSError:
            continue
    return best


def connect(path: Path, source_name: str, read_only: bool = True) -> sqlite3.Connection:
    """Open a SQLite connection with the standard mode=ro pattern.

    Args:
        path:        Full path to the .db file.
        source_name: Human-readable name for error messages (e.g. "sgs").
        read_only:   True uses SQLite URI mode=ro (fails if DB missing).
                     False opens (or creates) the DB for writes.

    Returns:
        A sqlite3.Connection with row_factory = sqlite3.Row.

    [1.0.0.41] THE READ POOL — the user's carteira report closed at
    the right layer: /webui/carteira and /usuario paid ~60 read-only
    OPENS of dividends.db on every cold walk (two per held ticker —
    the events join), and on the Windows/AV disk class each open of
    a multi-megabyte SQLite file costs hundreds of ms (the measured
    asymmetry: the users/user pages = many opens = 30s; the conta
    page, riding the warm events cache = 3s). A read-only connect now
    serves a PER-THREAD pooled connection keyed on
    (path, mtime_ns, size, inode) — [1.0.0.42] the inode joined the
    key (z.ai's P3, repro'd): a rebuild that PRESERVES the mtime
    and size (a copy2/rsync -a restore) served the old inode's
    handle forever; (st_ino, st_dev) close that door. The first
    open per thread pays, every later read rides the same handle;
    a rebuilt file (mtime bump) misses the key and reopens; a
    missing file still raises the honest FileNotFoundError. The pool is OFF under pytest
    (PYTEST_CURRENT_TEST is read per-call): the suite keeps
    exercising exactly the open/close semantics it always did — the
    Windows unlink flows included — while the user's app gets the
    reuse. Callers' ``finally: conn.close()`` is a NO-OP on pooled
    handles (the pool owns the lifetime; an LRU eviction is the
    real close — see _PooledConnection).
    """
    # [1.0.0.41] THE EXTERNAL READ BRANCH — WEBUI_DB_SOURCE=external
    # routes every READ through the PostgreSQL layer (schema per
    # FILE — [1.0.0.42]; the SQL translated on the fly).
    # [1.0.0.44] THE WRITE BRANCH JOINS IT — the user's own ask
    # ("its not to save locally then sync with DB"): with external on,
    # the sync engines' WRITE connections answer the PostgreSQL writer
    # too (the DDL/INSERT dialect translated, the compat
    # sqlite_master maintained — data_sources/_base/pg.py's write
    # layer). The files stop being the ingestion buffer; the server IS
    # the data. ``WEBUI_DB_WRITE=file`` returns 43's contract (files +
    # the push) — the recovery door.
    if os.environ.get("WEBUI_DB_SOURCE", "").strip().lower() \
            == DB_SOURCE_EXTERNAL:
        from data_sources._base.pg import external_connect
        url = (os.environ.get("WEBUI_DB_URL") or "").strip()
        if not url:
            raise ValueError(
                "WEBUI_DB_SOURCE=external exige WEBUI_DB_URL "
                "(postgresql://…) — veja docs/webui/POSTGRES.md.")
        if not read_only:
            if external_write_target() != "postgres":
                # WEBUI_DB_WRITE=file — the 43 contract (files first,
                # the push after every verdict)
                pass
            else:
                from data_sources._base.pg import external_write_connect
                return external_write_connect(url, path, source_name)
        else:
            return external_connect(url, path, source_name)

    if not path.exists():
        if read_only:
            raise FileNotFoundError(
                f"{source_name} database not found at {path}. Run sync first."
            )
        # For write mode, create the parent dir if missing.
        path.parent.mkdir(parents=True, exist_ok=True)

    if read_only:
        pooled = _pool_acquire(path)
        if pooled is not None:
            return pooled
        if _pool_enabled():
            conn = sqlite3.connect(ro_uri(path), uri=True,
                                   factory=_PooledConnection)
        else:
            # under pytest: the plain connection, the REAL close —
            # the suite's open/close semantics stay exactly as they
            # always were
            conn = sqlite3.connect(ro_uri(path), uri=True)
    else:
        conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    # [1.0.0.32] BUSY_TIMEOUT (z.ai's P1-1 long-term note on the
    # 1.0.0.31 review): a reader used to RAISE "database is locked"
    # the instant another source's write txn held the file —
    # "Sincronizar tudo" runs several sources in parallel over shared
    # SQLite files, and the bridge's per-ticker CAD reads hitting the
    # CAD sync's DELETE+INSERT window came back as swallowed errors
    # that wiped linked rows (the no_cad tails this round close). A
    # reader WAITS now (up to 5s; every honest wait here is
    # sub-second — the ceiling only bounds pathological cases).
    try:
        conn.execute("PRAGMA busy_timeout=5000")
    except sqlite3.Error:
        pass
    if read_only and _pool_enabled():
        _pool_register(path, conn)
    return conn


# ── [1.0.0.41] THE READ POOL (see connect's own docstring) ──────────────────
_POOL_MAX_PER_THREAD = 32


class _PooledConnection(sqlite3.Connection):
    """A read-only connection whose close() is a pool release, not a
    close: the engines' universal ``finally: conn.close()`` keeps its
    shape and the pooled handle stays valid for the next read."""

    def close(self) -> None:            # noqa: D102 — deliberate no-op
        return None


def _pool_enabled() -> bool:
    """The pool serves the APP, never the suite (a pooled handle can
    outlive a test's tmp file — the Windows unlink flows stay exactly
    as they always were under pytest)."""
    return os.environ.get("PYTEST_CURRENT_TEST") is None


_tls = threading.local()


def _pool_acquire(path: Path) -> sqlite3.Connection | None:
    """This thread's pooled handle for the file's CURRENT generation,
    or None (a fresh open + register follows)."""
    if not _pool_enabled():
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    pool = getattr(_tls, "pool", None)
    if not pool:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size,
           st.st_ino, st.st_dev)
    entry = pool.get(key)
    if entry is None:
        return None
    pool[key] = (entry[0], time.monotonic())       # the LRU touch
    return entry[0]


def _pool_register(path: Path, conn: sqlite3.Connection) -> None:
    """Pool a fresh read-only handle for this thread."""
    try:
        st = path.stat()
    except OSError:
        return                       # unpooled is always safe
    if not hasattr(_tls, "pool"):
        _tls.pool = {}
    pool: dict = _tls.pool
    key = (str(path), st.st_mtime_ns, st.st_size,
           st.st_ino, st.st_dev)
    pool[key] = (conn, time.monotonic())
    while len(pool) > _POOL_MAX_PER_THREAD:
        oldest = min(pool.items(), key=lambda kv: kv[1][1])[0]
        handle, _ = pool.pop(oldest)
        try:
            sqlite3.Connection.close(handle)   # the REAL close on evict
        except sqlite3.Error:
            pass


def close_read_pools() -> None:
    """Close every pooled handle on THIS thread (tools/tests that need
    the files genuinely closed — the app never has to)."""
    pool = getattr(_tls, "pool", None)
    if not pool:
        return
    for handle, _ in pool.values():
        try:
            sqlite3.Connection.close(handle)
        except sqlite3.Error:
            pass
    _tls.pool = {}

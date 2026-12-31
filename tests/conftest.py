"""tests/conftest.py — [1.0.0.3] THE ROOT-LEVEL CONFTEST.

The review of 1.0.0.2's finding: the [1.0.0.2] autouse env guard lived
in tests/webui/conftest.py — but pytest.ini's testpaths collect FOUR
trees (tests/webui, tests/data_sources/cvm/vlmo, tests/data_sources/b3,
tests/skills/b3) and only the webui tree inherited the fixture. The
guard's own docstring claimed it cleared the variable for "every
collected test" — narrower than that in truth. It lives HERE now: the
root conftest's autouse fixtures run for every test pytest collects
under tests/, whichever tree it came from — the claim and the scope
are the same thing again.

[1.0.0.4] THE IMPORT-TIME PURGE rides above the fixture: the user's own
Windows run broke the config-default pin with the poison arriving
BEFORE any fixture could run — cfg is an IMPORT-TIME singleton (the
first import of core.config constructs it from whatever the process
environment carries, and collection imports the module long before the
first test's setup), so a machine-wide DATABASE_ROOT set for the parent
agent project (observed: D:\\mcp\\agent\\memory_db) baked the AGENT's
data root into cfg and the per-test delenv below only cleaned up
afterward. The purge at THIS file's import time — pytest imports the
root conftest before any test module — makes the bake deterministic
on every machine; the subprocess pin in tests/webui/test_engines.py
reruns the config-default test with the poison variable planted and
proves the guard holds process-wide.

(The agent era's parent conftest — the dependency guard the webui
docstring used to reference — died with the cut; this file is its
first BraFin-native successor, born for the env guard alone. Keep it
MINIMAL: anything a single tree needs belongs in that tree's own
conftest; what belongs here is what every collected test needs.)
"""
from __future__ import annotations

import os

import pytest

# ── [1.0.0.42 → 1.0.0.43] THE TRIPWIRE'S RAW VIEW — captured BEFORE
# the purge ──
# openai's P1 on the 41 reviews: the tripwire below resolved its
# root AFTER this purge + the .env neutralization, so a user whose
# real root came from the repo's own .env (a DATABASE_ROOT=… line)
# had the wire snapshot the DEFAULT <repo>/database instead — the
# WRONG tree, exactly the guard-misses-the-book class the wire
# exists to close. The raw view is captured HERE (the same
# precedence the app itself reads: the repo-root .env loaded with
# override=True BEATS the process env; WEBUI_DATA_ROOT beats
# DATABASE_ROOT; a relative value absolutizes against the repo
# root) — before anything below touches the environment.
#
# [1.0.0.43] THE DOTENV SEMANTICS PAIR (openai's P1 + z.ai's P2-2,
# both RAN their shapes against 42's capture):
#   · python-dotenv's own parser answers the .env read now
#     (42's hand-rolled split had no ${VAR} interpolation, no
#     ``export `` prefix handling, no BOM tolerance — a
#     ``DATABASE_ROOT=${BRAFIN_HOME}/database`` line snapshotted
#     the LITERAL ``${BRAFIN_HOME}/database`` as a relative path,
#     the app itself resolved the REAL root, and the wire guarded
#     the wrong tree with _TRIPWIRE_RAW_ROOT set — the resolver
#     fallback 42 added for exactly this case never ran);
#   · ``expanduser`` runs BEFORE the absolutize (the app's own
#     resolve_data_root does — a ``~``-shaped root left the
#     capture pointing at a ``<repo>/~`` tree that does not exist).
_TRIPWIRE_RAW_ROOT = None
try:
    from pathlib import Path as _RawP
    import os as _os
    _trip_repo = _RawP(__file__).resolve().parent.parent
    _trip_envfile: dict[str, str] = {}
    _trip_env_path = _trip_repo / ".env"
    if _trip_env_path.exists():
        try:
            from dotenv import dotenv_values
            _trip_envfile = {
                k: v for k, v in dotenv_values(
                    _trip_env_path, interpolate=True).items()
                if v is not None}
        except Exception:
            # python-dotenv missing/failed: the honest fallback — the
            # raw line parse (better a rough value than no wire)
            for _tline in _trip_env_path.read_text(
                    encoding="utf-8-sig",
                    errors="replace").splitlines():
                _tline = _tline.strip()
                if (not _tline or _tline.startswith("#")
                        or "=" not in _tline):
                    continue
                _tk, _tv = _tline.split("=", 1)
                _tk = _tk.strip()
                if _tk.startswith("export "):
                    _tk = _tk[7:].strip()
                _trip_envfile[_tk] = _tv.strip().strip('"').strip("'")

    def _trip_raw(key: str) -> str | None:
        v = _trip_envfile.get(key)          # .env beats the process env
        if not v:
            v = _os.environ.get(key)
        return (v or "").strip() or None

    _trip_rawval = (_trip_raw("WEBUI_DATA_ROOT")
                    or _trip_raw("DATABASE_ROOT"))
    if _trip_rawval:
        _tp = _RawP(_os.path.expanduser(_trip_rawval))
        _TRIPWIRE_RAW_ROOT = (_tp if _tp.is_absolute()
                               else _trip_repo / _tp)
except Exception:                       # pragma: no cover — no root
    _TRIPWIRE_RAW_ROOT = None

# ── [1.0.0.4] THE IMPORT-TIME PURGE (see the raw-view capture above
# — the tripwire reads the world BEFORE this runs; the suite's own
# hermeticity starts here) ─────────────────────────────────────────────
for _var in ("DATABASE_ROOT", "WEBUI_DATA_ROOT",
             # [1.0.0.43] the external pair joins the purge: the user
             # now RUNS WEBUI_DB_SOURCE=external — a shell that
             # exported it would send the whole default suite's reads
             # to the real server (and the push's writes behind
             # them). The suite is hermetic; the pgserver rig sets the
             # pair per test, explicitly.
             "WEBUI_DB_SOURCE", "WEBUI_DB_URL"):
    os.environ.pop(_var, None)

# ── [1.0.0.5] THE .ENV NEUTRALIZATION — the purge's missing half ─────────────
# The 1.0.0.4 purge cleaned the PROCESS environment — but the user's own
# Windows run still failed BOTH pins: core.config re-loads the repo's own
# .env (override=True — the machine's APP-level contract, kept) at ITS
# import, so a repo-local line (the observed machine carried a
# DATABASE_ROOT=D:/mcp/agent/memory_db leftover in its .env) re-inserted
# the poison AFTER the purge and cfg baked the agent's root again. The
# .env stays the machine's own file for the APP; the SUITE is hermetic
# instead: the loader is neutralized HERE, before any test module — and
# therefore before the first core.config import — can read the file.
# The pin lives in tests/webui/test_engines.py (the poison-file test).
import dotenv as _dotenv


def _hermetic_load_dotenv(*_args, **_kwargs):
    """A no-op stand-in: the suite never reads the machine's .env."""
    return False


_dotenv.load_dotenv = _hermetic_load_dotenv


@pytest.fixture(autouse=True)
def _isolate_database_root_env(monkeypatch):
    """[1.0.0.2 → root 1.0.0.3 → both knobs 1.0.0.4] THE SUITE-WIDE
    DATA-ROOT ENV GUARD (the 1.0.0.2 review's P1): WEBUI_DATA_ROOT
    beats EVERY patched cfg.database_root — the ONE resolver chain
    reads the env var first — so an ambient export (the committed
    .env's live agent path among them, or any shell export) silently
    bypassed every fixture that only patched cfg: sector_root, client,
    svc, fake_ddm… each rode the machine's real data root instead of
    its temporary one.

    [1.0.0.4] DATABASE_ROOT joins the sweep — the import-time
    singleton's OWN knob (the poison observed on the user's machine:
    a machine-wide DATABASE_ROOT from the parent agent project baked
    the agent's memory_db into cfg before any fixture ran). The
    fixture keeps the RUNTIME reads clean per test; the import-time
    purge above keeps the BAKE clean for the whole process — the
    dedicated tests that deliberately exercise either knob set it
    explicitly in the test body (a later monkeypatch.setenv wins over
    this delenv)."""
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.delenv("DATABASE_ROOT", raising=False)


# ── [1.0.0.41] THE USER-DATA TRIPWIRE — never again ───────────────────────────
# The 1.0.0.40 round shipped a test fixture (test_carteira_offline_
# reads.py's `book`) that wrote its synthetic portfolio to the REAL
# resolved data root — `data_file("webui_portfolio.json")` with no
# isolation — so the release-verification suite REPLACED THE USER'S
# BOOK with a 2-ticker store the moment they ran `python -m pytest -q`
# on their own machine (their .bak saved them). The fixture is fixed;
# this tripwire is the structural half of the promise: the REAL root's
# two user stores are snapshotted ONCE at import time (before any
# test can patch anything) and re-read after EVERY test — any test
# that creates, modifies or replaces either file FAILS BY NAME. The
# invariant it pins is real: every legitimate test isolates the root,
# so the real stores never change during a suite run.
from pathlib import Path as _TripPath

# [1.0.0.42] the RAW view wins (openai's P1 — see the capture above
# the purge); the resolver chain is the fallback (no env, no .env:
# the default <repo>/database, the same answer the app reads)
if _TRIPWIRE_RAW_ROOT is not None:
    _TRIPWIRE_ROOT = _TripPath(_TRIPWIRE_RAW_ROOT)
else:
    try:
        from data_sources._base.catalog import (
            resolve_data_root as _trip_resolve,
        )
        _TRIPWIRE_ROOT = _TripPath(_trip_resolve()[0])
    except Exception:                   # pragma: no cover — no root
        _TRIPWIRE_ROOT = None
_TRIPWIRE_FILES = tuple(
    _TRIPWIRE_ROOT / name for name in
    # [1.0.0.43] openai's P2-1: the .BAK SIBLINGS join the watched
    # surface — 42's settings save copies the current file over the
    # backup BEFORE the wire could veto it, so a dirty test could
    # destroy the previous recovery copy while the wire restored
    # the main file (the snapshot keys the same file-by-file bytes
    # discipline: absent at snapshot time = must be ABSENT after).
    ("webui_portfolio.json", "webui_settings.json",
     "webui_portfolio.json.bak", "webui_settings.json.bak")
) if _TRIPWIRE_ROOT is not None else ()
_TRIPWIRE_SNAPSHOT = {
    str(p): (p.read_bytes() if p.exists() else None) for p in
    _TRIPWIRE_FILES
}

# [1.0.0.42] z.ai's P3-2: webui_receipts/ — the user's uploaded DARF
# receipts — joins the watched surface (the 1.0.0.40 deletion class
# through add_darf_payment escaped BOTH the runtime wire and the
# static audit). Receipts are few, small and BINARY — the wire keeps
# a shadow COPY (the whole tree's bytes) so a dirty run restores
# them, not just reports.
_TRIPWIRE_RECEIPTS = ((_TRIPWIRE_ROOT / "webui_receipts")
                     if _TRIPWIRE_ROOT is not None else None)


def _tripwire_receipts_snapshot() -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    if _TRIPWIRE_RECEIPTS is None or not _TRIPWIRE_RECEIPTS.is_dir():
        return out
    for _rf in sorted(_TRIPWIRE_RECEIPTS.iterdir()):
        if _rf.is_file():
            try:
                out[_rf.name] = _rf.read_bytes()
            except OSError:
                out[_rf.name] = b""          # unreadable — watch the NAME
    return out


_TRIPWIRE_RECEIPTS_SNAPSHOT = _tripwire_receipts_snapshot()


# ── [1.0.0.57] THE B3-CATALOG TWINS JOIN THE WIRE (z.ai's P1 belt on
# the 56 reviews) — the second leak surface through the real root. The
# 56 round shipped a test whose _ZOO() seeded a synthetic catalog
# through the REAL machinery (connect read_only=False + ensure_schema)
# with no root isolation: a fresh clone's run left a table-less partial
# instruments.db that the completeness pins then read as a real sync
# (3-RED on every tier), and on a box whose root carries a REAL catalog
# the run APPENDED 8 zoo rows to the user's production instruments.db.
# A pre-existing twin left database/b3/dividends.db the same way. The
# JSON stores and the receipts were already wired; the b3 catalogs are
# now the third watched surface: each watched catalog is shadow-COPIED
# once at import (restore, not just report — the 40-round promise),
# and its (size, mtime_ns) shape is compared after EVERY test. Same
# concurrent-writer contract as above: close the app while the suite
# runs, or an innocent test fails by name while a live sync's rows are
# rolled back.
import atexit as _trip_atexit
import shutil as _trip_shutil
import tempfile as _trip_tempfile

_TRIPWIRE_B3_NAMES = ("instruments.db", "dividends.db")
_TRIPWIRE_B3_FILES = tuple(
    _TRIPWIRE_ROOT / "b3" / _n
    for _n in _TRIPWIRE_B3_NAMES
) if _TRIPWIRE_ROOT is not None else ()
_TRIPWIRE_B3_SHADOW_DIR = (
    _trip_tempfile.mkdtemp(prefix="brafin-tripwire-b3-")
    if _TRIPWIRE_B3_FILES else None)
if _TRIPWIRE_B3_SHADOW_DIR is not None:          # pragma: no cover
    _trip_atexit.register(
        _trip_shutil.rmtree, _TRIPWIRE_B3_SHADOW_DIR, True)


def _tripwire_b3_snapshot() -> dict:
    """{(path): (size, mtime_ns, ino, dev, shadow_path|None)} — the
    shadow copy rides for the restore; a copy failure degrades to
    report-only. [1.0.0.59] mistral's F3 + openai's P2 + z.ai's P3-1
    on the 58 reviews: the 57 claim said "(size, mtime, inode)" but
    the compare only ever read (size, mtime_ns) — a same-size rewrite
    that restores the mtime (the copy2 class the sibling freshness
    memo documents) slipped the wire. The inode AND device join the
    snapshot now, the exact key the freshness memo owns.
    [1.0.0.60] mistral's F5 + openai's P2 on the 59 reviews — THE
    SNAPSHOT-TIME FAILURE: a live file whose shadow copy FAILS
    (Windows lock, permissions) used to ride on with shadow=None,
    so a later mutation had NO backup to restore from while the
    teardown message still claimed "O conteúdo original foi
    restaurado". A file that EXISTS but cannot be backed up fails
    the session HONESTLY right here — never a restore promise the
    suite cannot keep."""
    out: dict = {}
    for p in _TRIPWIRE_B3_FILES:
        if not p.exists():
            out[str(p)] = None
            continue
        shadow = None
        try:
            shadow = _TripPath(_TRIPWIRE_B3_SHADOW_DIR) / p.name
            _trip_shutil.copy2(p, shadow)
        except OSError as e:
            raise RuntimeError(
                f"TRIPWIRE: não consegui copiar {p.name} para a sombra "
                f"({type(e).__name__}) — sem backup o suite não pode "
                "prometer a restauração. Feche o app (ele segura o "
                "arquivo) e rode de novo.") from e
        st = p.stat()
        out[str(p)] = (st.st_size, st.st_mtime_ns, st.st_ino,
                       st.st_dev, str(shadow) if shadow else None)
    return out


_TRIPWIRE_B3_SNAPSHOT = _tripwire_b3_snapshot()


def _tripwire_b3_teardown(files=None, snapshot=None, shadow_dir=None) \
        -> tuple[list, list, list, str]:
    """[1.0.0.61] THE B3 HALF, EXTRACTED (openai's P1 + z.ai's P2-2 +
    openai's quarantine P2 on the 60 reviews — all executed):

    · a test that DELETES a watched file gets its bytes BACK — the
      .60 walk restored only files that still existed, so the shadow
      held the original bytes while the user's DB stayed missing
      (exactly the 1.0.0.40 founding incident the wire was built for;
      copy2 creates the destination, no quarantine needed for a file
      that isn't there to preserve);
    · a FAILED quarantine copy never overwrites the current bytes —
      the .60 shape quarantined best-effort and restored anyway, so a
      concurrent legit writer's rows died without a trace; the
      current bytes stay, the message owns the path to the shadow.

    Returns (dirty, quarantine, restored_ok, restore_fail) — the
    caller raises with the honest ledger. Extracted so the suite can
    pin the restore paths DIRECTLY (test_tripwire_restore_61): the
    optional args point the walk at a sandbox (the production call
    reads the module globals; the pins NEVER patch them — the
    autouse wire itself would see the sandbox at teardown).
    """
    files = _TRIPWIRE_B3_FILES if files is None else files
    snapshot = (_TRIPWIRE_B3_SNAPSHOT if snapshot is None
                else snapshot)
    shadow_dir = (_TRIPWIRE_B3_SHADOW_DIR if shadow_dir is None
                  else shadow_dir)
    dirty: list[str] = []
    quarantine: list[str] = []
    restored_ok: list[bool] = []
    restore_fail = ""
    for p in files:
        snap = snapshot.get(str(p))
        st_now = p.stat() if p.exists() else None
        if snap is None:
            if st_now is not None:
                try:
                    p.unlink()
                except OSError:
                    pass
                dirty.append(f"b3/{p.name}")
            continue
        if st_now is None or (st_now.st_size, st_now.st_mtime_ns,
                              st_now.st_ino, st_now.st_dev) != (
                snap[0], snap[1], snap[2], snap[3]):
            # [1.0.0.60] mistral's F5 + openai's P2 + z.ai's P3-4 on
            # the 59 reviews — THE HONEST RESTORE: the message claims
            # success ONLY when the bytes actually went back.
            restored = False
            if snap[4]:
                if p.exists():
                    _ok_q = False
                    try:
                        _q = _TripPath(shadow_dir) / (
                            "quarantine-" + p.name)
                        _trip_shutil.copy2(p, _q)
                        quarantine.append(str(_q))
                        _ok_q = True
                    except OSError as _qe:
                        # [1.0.0.61] openai's P2 — the pre-restore
                        # bytes could NOT be preserved: NEVER
                        # overwrite them (a concurrent legit writer's
                        # rows stay on disk, the shadow's path rides
                        # the message for manual recovery)
                        restore_fail += (
                            f" a quarentena de {p.name} FALHOU "
                            f"({type(_qe).__name__}) — os bytes atuais "
                            f"foram MANTIDOS; a cópia original está "
                            f"em: {snap[4]}")
                    if _ok_q:
                        try:
                            _trip_shutil.copy2(snap[4], p)
                            restored = True
                        except OSError as _re:
                            restore_fail += (
                                f" a restauração de {p.name} FALHOU "
                                f"({type(_re).__name__}) — a cópia "
                                f"original está em: {snap[4]}")
                else:
                    # [1.0.0.61] THE DELETED FILE — copy2 creates the
                    # destination: the shadow's bytes go back (openai
                    # P1 + z.ai P2-2 — the .60 walk never restored a
                    # deletion, exactly the 1.0.0.40 incident class)
                    try:
                        _trip_shutil.copy2(snap[4], p)
                        restored = True
                    except OSError as _re:
                        restore_fail += (
                            f" a restauração de {p.name} (apagado) "
                            f"FALHOU ({type(_re).__name__}) — a cópia "
                            f"original está em: {snap[4]}")
            else:
                restore_fail += (" não havia cópia sombra de "
                                 f"{p.name} para restaurar")
            dirty.append(f"b3/{p.name}")
            restored_ok.append(restored)
    return dirty, quarantine, restored_ok, restore_fail


@pytest.fixture(autouse=True)
def _user_data_tripwire(request):
    """Any test that touches the real root's user stores fails here —
    the offending test's id rides the message (the 1.0.0.40 deletion
    class can never ship silently again). The ORIGINAL bytes are
    RESTORED before the failure raises: even a buggy test can never
    leave the user's file damaged behind it (a dirty tripwire that
    survives the suite would just be the deletion, one run later).

    [1.0.0.42] THE CONCURRENT-WRITER CAVEAT (z.ai's P3-3, demonstrated
    on 41): a write made by anything OTHER than the suite mid-run
    (the app itself, a sync worker) is silently rolled back and an
    innocent test fails by name. Close the app while the suite runs
    — the wire pins the run's own authorship of every change."""
    yield
    dirty: list = []
    for p in _TRIPWIRE_FILES:
        original = _TRIPWIRE_SNAPSHOT[str(p)]
        now = p.read_bytes() if p.exists() else None
        if now == original:
            continue
        try:
            if original is None:
                if p.exists():
                    p.unlink()
            else:
                p.write_bytes(original)
        except OSError:
            pass               # best-effort — the failure below still fires
        dirty.append(p.name)
    # [1.0.0.42] the receipts half: names + BYTES compared against
    # the shadow copy, restored from it, then the by-name failure
    if _TRIPWIRE_RECEIPTS is not None:
        now_receipts = _tripwire_receipts_snapshot()
        if now_receipts != _TRIPWIRE_RECEIPTS_SNAPSHOT:
            try:
                if _TRIPWIRE_RECEIPTS.is_dir():
                    for _rf in _TRIPWIRE_RECEIPTS.iterdir():
                        if _rf.is_file():
                            _rf.unlink()
                if _TRIPWIRE_RECEIPTS_SNAPSHOT:
                    _TRIPWIRE_RECEIPTS.mkdir(parents=True,
                                             exist_ok=True)
                    for _name, _bytes in (
                            _TRIPWIRE_RECEIPTS_SNAPSHOT.items()):
                        (_TRIPWIRE_RECEIPTS / _name).write_bytes(_bytes)
                else:
                    # the dir was absent at snapshot time — a test
                    # that created it loses it back to absence
                    _TRIPWIRE_RECEIPTS.rmdir()   # empty now, or OSError
            except OSError:
                pass
            dirty.append("webui_receipts/")
    # [1.0.0.57] the b3-catalog half — shape compared (size · mtime ·
    # INODE · device, the 59 widening), bytes restored from the
    # import-time shadow copy (a leaked synthetic catalog is deleted
    # back to absence; an appended zoo row is rolled back)
    # [1.0.0.59] THE QUARANTINE + THE HONEST MESSAGE (mistral's F3 +
    # openai's P2 + z.ai's P3-2): the restore used to overwrite the
    # live file silently — if the writer was a CONCURRENT LEGIT SYNC
    # (the app running beside the suite, a single-user Windows box),
    # its rows were rolled back with no trace and the message blamed
    # the test whose teardown happened to fire. The pre-restore bytes
    # are QUARANTINED beside the shadow now and the message owns the
    # rollback and the external-writer possibility.
    _b3_dirty, quarantine, _restored_ok, restore_fail = (
        _tripwire_b3_teardown())
    dirty.extend(_b3_dirty)
    if dirty:
        _q_note = (""
                   if not quarantine else
                   " O conteúdo de antes da restauração foi guardado em: "
                   + "; ".join(quarantine) + ".")
        # [1.0.0.60] the restore claim rides the per-file truth —
        # never an unconditional "foi restaurado"
        if _restored_ok and all(_restored_ok):
            _r_note = " O conteúdo original foi restaurado."
        elif any(_restored_ok):
            _r_note = (" A restauração funcionou para parte dos "
                       "arquivos — veja abaixo.")
        else:
            _r_note = ""
        raise AssertionError(
            f"TRIPWIRE: {request.node.nodeid} modificou o(s) arquivo(s) "
            f"do usuário {', '.join(dirty)} na raiz de dados REAL "
            f"({_TRIPWIRE_ROOT}). ⚠️ Se o app estiver aberto, um sync "
            "DELE pode ser o autor (o teardown atribui à prova que "
            "estava rodando) — e a restauração abaixo reverteu esses "
            "bytes. Nenhum teste pode escrever nos stores do usuário "
            "— isole a raiz (monkeypatch cfg.database_root, o padrão "
            "_isolated_root) ou use tmp_path." + _r_note + restore_fail
            + _q_note + " Este tripwire existe porque a "
            "1.0.0.40 apagou o book do usuário com exatamente esse "
            "descuido.")


# [1.0.0.35] THE EXPLICIT PRE-IMPORT (deepseek's P2-3, second half):
# tests/webui's own cotahist_db fixture patches the catalog, and the
# by-value consumers (query_engine · sync_engine · status_reporter ·
# derivatives_query) must be imported BEFORE any patch window opens —
# the full suite only passed because collection order (tests/webui
# first) happened to import them first. The accident is now a
# contract: the session root imports the cotahist family BEFORE the
# first test runs, so no fixture in ANY tree can bake a mock into a
# consumer's module-level name.

# [1.0.0.39] THE TRAVEL STARTS ABOVE THE PRE-IMPORT (deepseek's P2
# on the 1.0.0.38 reviews): the [1.0.0.37] claim — "the shift owns
# import-time constants" — was textually false for exactly these
# five imports: the pre-import sat ABOVE the travel block at the
# file's tail, so any module-level clock constant in the cotahist
# family baked at the REAL clock even on the shifted legs. The
# travel now starts before them (a 1.0.0.37 walk verified the five
# date('now') SQL sites already bind at call time — this closes the
# ordering hole for any FUTURE module-level constant the same
# guard owes the legs).
_CLOCK_SHIFT_DAYS = os.environ.get("BRAFIN_TEST_CLOCK_SHIFT_DAYS", "").strip()

if _CLOCK_SHIFT_DAYS:
    import datetime as _dt
    from zoneinfo import ZoneInfo as _ZoneInfo

    import time_machine as _time_machine

    try:
        _zone = _ZoneInfo("America/Sao_Paulo")
    except Exception:                     # pragma: no cover — no tzdata
        _zone = _dt.timezone.utc
    _SHIFT_TARGET = _dt.datetime.now(_zone) + _dt.timedelta(
        days=float(_CLOCK_SHIFT_DAYS))
    _time_machine.travel(_SHIFT_TARGET, tick=True).start()
    # no .stop(): the leg is a terminal CI process — the shift owns
    # the whole session, import-time constants included.

from data_sources.b3.cotahist import catalog as _catalog  # noqa: F401, E402
from data_sources.b3.cotahist import query_engine as _query_engine  # noqa: F401, E402
from data_sources.b3.cotahist import sync_engine as _sync_engine  # noqa: F401, E402
from data_sources.b3.cotahist import status_reporter as _status_reporter  # noqa: F401, E402
from data_sources.b3.cotahist import derivatives_query as _derivatives_query  # noqa: F401, E402

@pytest.fixture(autouse=True)
def _reset_b3_quote_state():
    """[1.0.0.36] THE SHARED LIVE-QUOTE STATE RESET (claude 1's P3 on
    the 1.0.0.35 reviews): the b3_quotes module state (_B3_CACHE ·
    _B3_NEG · _B3_REQ · _B3_OK · _B3_LOGGED · _B3_CATALOG_HINT) is
    process-global, and only SOME of the tests that touch it rebind
    the dicts (monkeypatch.setattr) — the rest read whatever the
    previous test left behind (a parked negative from a ladder test
    silently answering a freshness window, a published generation
    leaking into the next publication check). Every test starts from
    the empty state now; the tests that rebind the dicts themselves
    keep working unchanged (their setattr replaces the same objects
    this fixture just emptied).

    [1.0.0.37] THE RESET COVERS THE WHOLE MODULE SURFACE NOW (minimax's
    P2-17 + deepseek's P3-2 on the 1.0.0.36 reviews): the 1.0.0.36
    tuple cleared the six _B3_* dicts but left the module's OTHER
    process-global containers alive across tests — the generic
    quotes() caches (``_cache``/``_neg``), the Yahoo bootstrap state
    (``_yahoo_state`` — an opener booted by one test's stubbed chain
    rides the next test), the intraday cache (``_INTRADAY_CACHE``)
    and the new ``_B3_FAIL`` stamp (the 1.0.0.37 failure gate — a
    leftover generation would suppress the NEXT test's failures).
    The tuple is now every ticker/global-keyed dict the module owns,
    pinned by test_the_b3_state_reset_covers_every_module_dict in
    tests/webui/test_carteira.py (a future container joins this
    tuple in the same commit or the pin goes red)."""
    import data_sources.quotes.live as _live
    # [1.0.0.48] THE TERMINAL-PERSISTENCE STATE JOINS THE RESET (claude
    # 1's P2-2 on the 47 reviews): the 47 persisted-verdict set rides
    # three MORE module globals — _B3_TERM_DIRTY (the unflushed names)
    # and the _B3_TERM_DISK/_B3_TERM_MTIME memo pair — and none of them
    # are dicts the loop below empties (the parity pin caught the leak
    # in the full tier and passed alone). The dirty set clears like the
    # dicts; the disk memo pair resets to the never-loaded state so the
    # next test re-reads its own fixture's file, never the previous
    # test's.
    _live._B3_TERM_DIRTY.clear()
    _live._B3_TERM_DEL.clear()
    _live._B3_TERM_DISK = None
    _live._B3_TERM_MTIME = None
    for _d in (_live._B3_CACHE, _live._B3_NEG, _live._B3_REQ,
               _live._B3_OK, _live._B3_FAIL, _live._B3_LOGGED,
               _live._B3_CATALOG_HINT, _live._cache, _live._neg,
               _live._INTRADAY_CACHE,
               # [1.0.0.39] the two new containers (openai's P2-1 /
               # P3-1): a leftover terminal-phase stamp would refuse
               # the NEXT test's straggler publications, and a leftover
               # requester label would silence the parked-requester
               # line — both belong to the same "every module dict"
               # contract the pin below holds.
               _live._B3_TERM, _live._B3_REQ_ORIGIN):
        _d.clear()
    _live._yahoo_state["opener"] = None
    _live._yahoo_state["boot"] = 0.0
    yield
    _live._B3_TERM_DIRTY.clear()
    _live._B3_TERM_DEL.clear()
    _live._B3_TERM_DISK = None
    _live._B3_TERM_MTIME = None
    for _d in (_live._B3_CACHE, _live._B3_NEG, _live._B3_REQ,
               _live._B3_OK, _live._B3_FAIL, _live._B3_LOGGED,
               _live._B3_CATALOG_HINT, _live._cache, _live._neg,
               _live._INTRADAY_CACHE,
               _live._B3_TERM, _live._B3_REQ_ORIGIN):
        _d.clear()
    _live._yahoo_state["opener"] = None
    _live._yahoo_state["boot"] = 0.0


# ── [1.0.0.36] THE CLOCK-SHIFT HARNESS (the five reviews' shared P1) ──────
# The 1.0.0.35 suite went red on main the day after it shipped:
# test_prov_last_orders_by_data_ex_newest_first pinned a 2026-12-08
# calendar against home.py's REAL-clock 30-day window, and the fixture's
# oldest event fell off the card at midnight. The prevention leg the
# reviewers asked for ("a CI leg that runs the suite shifted +8 and
# +400 days", claude 1; "the date a year ahead", claude 2): set
# BRAFIN_TEST_CLOCK_SHIFT_DAYS=N and every test in this session runs
# with the wall clock N days ahead (time-machine shifts time.time,
# datetime.now and date.today process-wide; tick=True keeps the clock
# running from the shifted start so "now"-relative logic stays live).
# The .github/workflows/lint.yml clock-shift job sets the variable;
# locally the same command reproduces it:
#   BRAFIN_TEST_CLOCK_SHIFT_DAYS=8 python -m pytest -q
#
# [1.0.0.37] THE TRAVEL STARTS AT THIS FILE'S IMPORT, NOT AT SESSION
# START (deepseek's P2-1 on the 1.0.0.36 reviews): pytest imports
# every test module — and therefore every module-level
# ``date.today()``/``datetime.now()`` constant and every module-level
# ``from datetime import datetime`` binding — BEFORE any session
# fixture runs, so the +8/+400 legs could never see import-time
# clock reads. The conftest itself imports before all of them: the
# travel now starts HERE (see the block above the cotahist pre-import
# — [1.0.0.39] moved it there so the pre-imported family bakes under
# the shift too), guarded by the env var, and covers collection too.
# (minimax's 1.0.0.36-updated P1-5 claimed a by-value
# ``from datetime import datetime`` binding stays UNshifted under
# travel — EXECUTED here against time-machine 2.16.0, it does not
# reproduce: the C extension patches the class methods in place, so
# every by-value binding sees the shifted clock. The harness's own
# pin (test_the_travel_covers_import_time_and_by_value_bindings in
# tests/webui/test_clock_shift_harness.py) holds that executed fact
# green; if a future time-machine changes the mechanism, that pin —
# not a reader's reasoning — goes red first.) The target is
# TIMEZONE-AWARE (deepseek's P3-4): a naive ``datetime.now()`` target
# under a leg whose TZ differs from the build machine's reads a
# different instant than intended; the shift target carries Brasília
# explicitly.


# ── [1.0.0.59] THE OUTBOUND-SOCKET BELT (claude 2's own ask on the
# 58 reviews: "a conftest that refuses any socket connection would
# have caught P1 #1 before the tripwire had to") ─────────────────────
# The suite must never touch the network. The structural guards own
# the two known self-heal doors (the proventos one since v1.28.6, the
# bridge one this round); this belt owns every FUTURE door — any
# engine that slips a real fetch into a test now answers an instant
# ConnectionRefusedError instead of a slow, flaky, real-data write.
# LOOPBACK stays open (the pgserver tier boots a real local
# PostgreSQL; a local app/fixture is not the internet). Escape hatch:
# BRAFIN_TESTS_ALLOW_NET=1 restores the raw sockets (a deliberate
# online debugging run).
# [1.0.0.60] openai's P1 on the 59 reviews — WINDOWS: the 59 belt
# read ``_socket.AF_UNIX`` UNCONDITIONALLY and Windows Python has no
# AF_UNIX, so the fixture itself crashed and 93 tests failed on the
# user's machine (the CI's Linux legs never saw it). The attribute is
# read with getattr(None) now — a belt that installs everywhere.
# [1.0.0.60] openai's P2 + claude's P3 — UDP: connect/connect_ex are
# patched but ``sendto`` left the process — an unconnected UDP socket
# to 192.0.2.1 sent its datagram with NO patched method ever firing
# (openai RAN the repro). sendto/sendmsg ride the same loopback policy
# now (sendmsg only exists on POSIX — guarded the same way).
@pytest.fixture(autouse=True, scope="session")
def _no_outbound_sockets():
    import os as _os
    import socket as _socket

    if _os.environ.get("BRAFIN_TESTS_ALLOW_NET") == "1":
        yield
        return

    # [1.0.0.60] THE WINDOWS-SAFE READS — AF_UNIX (absent on Windows)
    # and sendmsg (POSIX-only) both degrade to None
    _af_unix = getattr(_socket, "AF_UNIX", None)
    _has_sendmsg = hasattr(_socket.socket, "sendmsg")
    _real_connect = _socket.socket.connect
    _real_connect_ex = _socket.socket.connect_ex
    _real_sendto = _socket.socket.sendto
    _real_sendmsg = (_socket.socket.sendmsg if _has_sendmsg else None)

    def _loopback(address) -> bool:
        host = address[0] if (address and isinstance(
            address, (tuple, list)) and address) else ""
        return (host in ("localhost", "::1")
                or (isinstance(host, str) and host.startswith("127.")))

    def _blocked(self, address):
        af = getattr(self, "family", _socket.AF_INET)
        if _af_unix is not None and af == _af_unix:
            return _real_connect(self, address)
        if _loopback(address):
            return _real_connect(self, address)
        raise ConnectionRefusedError(
            f"a test tried to reach {address!r} — the suite is "
            "hermetic (loopback only). If this is a deliberate "
            "online run: BRAFIN_TESTS_ALLOW_NET=1. The engine that "
            "fetched here needs a mocked transport or a pytest "
            "guard (see _auto_sync_bridge / proventos self-heal).")

    def _blocked_ex(self, address):
        # connect_ex's own contract: an errno, never an exception
        af = getattr(self, "family", _socket.AF_INET)
        if _af_unix is not None and af == _af_unix:
            return _real_connect_ex(self, address)
        if _loopback(address):
            return _real_connect_ex(self, address)
        import errno
        return errno.ECONNREFUSED

    def _peer_address(self, address):
        """[1.0.0.61] z.ai P3-4 + openai P3 — the CONNECTED-socket
        shapes' own address: the peer the patched connect already
        vetted (getpeername), or None when there is none (an
        unconnected socket lets the REAL call raise its real
        ENOTCONN, never the belt's refusal)."""
        if address is None:
            try:
                return self.getpeername()
            except OSError:
                return None
        return address

    def _blocked_sendto(self, data, *args, **kwargs):
        # [1.0.0.60] an unconnected UDP datagram rides the same
        # loopback policy as connect (openai's repro: sendto on a
        # raw AF_INET socket to 192.0.2.1 left the process). Both
        # call shapes ride it: sendto(data, address) and
        # sendto(data, flags, address) — the address is the LAST
        # positional either way.
        # [1.0.0.61] THE STANDARD CALL SHAPES:
        # · a CONNECTED socket's sendto(data) — no address at all —
        #   used to read addr None and refuse with "a datagram to
        #   None" while the peer had already passed the patched
        #   connect (z.ai RAN the repro); the peer answers via
        #   getpeername now;
        # · an AF_UNIX datagram's sendto(data, "/path") — the
        #   connect exemption's own twin (the family owns the
        #   policy, never the address's shape).
        af = getattr(self, "family", _socket.AF_INET)
        if _af_unix is not None and af == _af_unix:
            return _real_sendto(self, data, *args, **kwargs)
        addr = args[-1] if args else kwargs.get("address")
        if addr is None or not isinstance(addr, (tuple, list, str)):
            addr = _peer_address(self, addr)
            if addr is None:
                # no address and no peer — the real call raises the
                # real error (ENOTCONN), never the belt's costume
                return _real_sendto(self, data, *args, **kwargs)
        if _loopback(addr):
            return _real_sendto(self, data, *args, **kwargs)
        raise ConnectionRefusedError(
            f"a test tried to send a datagram to {addr!r} — the "
            "suite is hermetic (loopback only). BRAFIN_TESTS_ALLOW_"
            "NET=1 for a deliberate online run.")

    def _blocked_sendmsg(self, buffers, ancdata=(), flags=0,
                         address=None, *args, **kwargs):
        # [1.0.0.61] openai P3 — the REAL signature: ancdata/flags/
        # address are all OPTIONAL (sock.sendmsg([b"x"]) used to
        # TypeError inside the belt before the policy ever ran).
        # The connected-socket twin rides _peer_address, the AF_UNIX
        # exemption rides the family — the sendto contract exactly.
        af = getattr(self, "family", _socket.AF_INET)
        if _af_unix is not None and af == _af_unix:
            return _real_sendmsg(self, buffers, ancdata, flags,
                                 address, *args, **kwargs)
        addr = _peer_address(self, address)
        if addr is None:
            return _real_sendmsg(self, buffers, ancdata, flags,
                                 address, *args, **kwargs)
        if _loopback(addr):
            return _real_sendmsg(self, buffers, ancdata, flags,
                                 address, *args, **kwargs)
        raise ConnectionRefusedError(
            f"a test tried to send a message to {addr!r} — the "
            "suite is hermetic (loopback only). BRAFIN_TESTS_ALLOW_"
            "NET=1 for a deliberate online run.")

    _socket.socket.connect = _blocked
    _socket.socket.connect_ex = _blocked_ex
    _socket.socket.sendto = _blocked_sendto
    if _has_sendmsg:
        _socket.socket.sendmsg = _blocked_sendmsg
    try:
        yield
    finally:
        _socket.socket.connect = _real_connect
        _socket.socket.connect_ex = _real_connect_ex
        _socket.socket.sendto = _real_sendto
        if _has_sendmsg:
            _socket.socket.sendmsg = _real_sendmsg

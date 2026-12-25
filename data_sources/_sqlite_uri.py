"""data_sources/_sqlite_uri.py — [1.0.0.35] THE ONE READ-ONLY URI
BUILDER (claude 1's P2 on the 1.0.0.34 reviews, RAN by the reviewer
and reproduced here before the fix):

    ``f"file:{path}?mode=ro"`` is not a URI builder — it is a string
    with a URI glued on. SQLite parses ``#`` as a fragment start and
    ``?`` as the query start, so a path containing either is CUT at
    that byte: ``.../a#b/x.db?mode=ro`` opens the file ``.../a`` (an
    unrelated path — SQLite CREATES it, empty, in ro-less mode),
    drops ``mode=ro`` whole, and the read answers ``no such table``
    over a database that was never the target. ``%`` sequences decode
    too (a literal ``%23`` in a path re-reads as ``#``). ``#`` is a
    legal character in Windows and POSIX folder names (a ``C#``
    project dir, ``a#b``), and the repo carried 42 call sites of this
    shape across data_sources · skills · webui — none used
    ``Path.as_uri()``.

The helper: ``Path(path).resolve().as_uri() + "?mode=ro"`` —
``as_uri()`` percent-encodes ``#``, ``?`` and non-ASCII per the URI
spec, yields the ``file:///`` absolute form SQLite accepts, and
keeps ``mode=ro`` attached to a path that is the REAL target.
Relative paths resolve against the CWD exactly as the raw string
did (SQLite resolved them the same way); symlinks resolve to their
targets (equivalent for a read).

[1.0.0.36] THE TWO RESIDUALS the five 1.0.0.35 reviews converged on
(claude 1's P2 — UNC, deepseek's P3-3 — the fallback's ``%``):
    · UNC: ``PureWindowsPath(r"\\\\nas\\share\\x.db").as_uri()`` yields
      ``file://nas/share/x.db`` — an AUTHORITY-bearing URI SQLite
      rejects on contact (``invalid uri authority``); on Windows a
      mapped drive (``Z:``) can resolve to its UNC form too, so the
      helper widens every authority-bearing result to the four-slash
      form SQLite accepts (``file:////nas/share/x.db`` — an EMPTY
      authority, the share path itself).
    · the as_uri-failure fallback encoded ``#`` and ``?`` but not
      ``%``: a literal ``%23`` in a path still DECODED to ``#`` at
      the open. ``%`` is encoded FIRST now (the escape-order rule:
      %25 before %23/%3f, never after).
"""
from __future__ import annotations

from pathlib import Path, PureWindowsPath


def _unc_widened(uri: str) -> str:
    """``file://nas/share/…`` → ``file:////nas/share/…`` — SQLite
    rejects a non-empty URI authority (``invalid uri authority: nas``);
    the four-slash form is an EMPTY authority with the share path as
    the path. Drive-letter (``file:///C:/…``) and POSIX
    (``file:///home/…``) URIs carry three slashes already and pass
    through untouched."""
    if uri.startswith("file://") and not uri.startswith("file:///"):
        return "file:////" + uri[len("file://"):]
    return uri


def _fallback_uri(resolved) -> str:
    """The exotic-path fallback (as_uri refused): percent-encode the
    URI-significant bytes by hand — ``%`` FIRST (a later ``%25`` would
    otherwise re-decode), then ``#`` and ``?``."""
    s = str(resolved)
    s = s.replace("%", "%25").replace("#", "%23").replace("?", "%3f")
    return _unc_widened("file:" + s) + "?mode=ro"


def ro_uri(path) -> str:
    """The read-only SQLite URI for ``path`` (fragment/query-safe).

    Never raises for a plain unusable path — the caller's connect
    owns that verdict (FileNotFoundError / locked / garbage-file are
    the caller's contract, unchanged by this helper).
    [1.0.0.37] the contract now holds for EVERY input (minimax's
    P2-13 on 1.0.0.36, executed: ``ro_uri("/tmp/a\\x00b.db")`` raised
    ValueError — ``Path(path)`` sat outside every try, and the
    "caller owns the verdict" sentence was false for exactly the
    exotic inputs the fallback exists for). An unusable path answers
    the hand-escaped form of whatever string it was handed — the
    connect then fails on it, as promised.
    """
    # a Windows UNC string survives even on a POSIX host: Path() there
    # is PurePosixPath and treats "\\\\nas\\share\\x.db" as a relative
    # name — the UNC shape is detected BEFORE the flavor-local resolve
    # flattens it
    s = str(path)
    if s.startswith("\\\\") or s.startswith("//"):
        wp = PureWindowsPath(s)
        parts = [p for p in wp.parts if p not in ("\\",)]
        # parts[0] == '\\\\nas\\share' (the UNC root), rest = the path
        if parts:
            host_share = parts[0].replace("\\", "/").strip("/")
            rest = "/".join(parts[1:])
            joined = host_share + ("/" + rest if rest else "")
            from urllib.parse import quote
            return _unc_widened(
                "file://" + quote(joined)) + "?mode=ro"
    try:
        p = Path(path)
        try:
            resolved = p.resolve()
        except (OSError, ValueError):     # pragma: no cover — exotic fs
            resolved = p.absolute()
        try:
            return _unc_widened(resolved.as_uri()) + "?mode=ro"
        except ValueError:                # pragma: no cover — non-path
            return _fallback_uri(resolved)
    except (OSError, ValueError):
        # the path itself is unusable (an embedded null byte, a
        # non-string-ish object's str()): answer the escaped form of
        # the raw text — the caller's connect owns the failure
        return _fallback_uri(s)

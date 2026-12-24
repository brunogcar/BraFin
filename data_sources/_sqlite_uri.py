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

Every read-only connect in the tree routes here now (the
``a#b`` regression lives beside the bridge tests).
"""
from __future__ import annotations

from pathlib import Path


def ro_uri(path) -> str:
    """The read-only SQLite URI for ``path`` (fragment/query-safe).

    Never raises for a plain unusable path — the caller's connect
    owns that verdict (FileNotFoundError / locked / garbage-file are
    the caller's contract, unchanged by this helper).
    """
    p = Path(path)
    try:
        resolved = p.resolve()
    except OSError:                      # pragma: no cover — exotic fs
        resolved = p.absolute()
    try:
        return resolved.as_uri() + "?mode=ro"
    except ValueError:                   # pragma: no cover — non-path
        return "file:" + str(resolved).replace("#", "%23"
                                                ).replace("?", "%3f"
                                                ) + "?mode=ro"

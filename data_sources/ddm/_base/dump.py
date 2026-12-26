"""data_sources/ddm/_base/dump.py -- [1.0.0.39] THE ZERO-PARSE EVIDENCE
DUMP.

The round's own lesson, twice in a row now: the sandbox is IP-blocked
by the site's WAF (403 to every endpoint, every header set — verified
again this round), and the user's machine is the ONLY ground truth for
what the redesigned pages really look like. A zero-parse that only
says "layout mudou?" burns another round guessing; a dump of the exact
HTML that failed answers it in one paste.

THE CONTRACT:
  - ``dump_page(slug, html, reason)`` writes
    ``<data_root>/ddm_dumps/<slug>_<YYYYmmdd-HHMMSS>.html`` and keeps
    the newest ``_MAX_PER_SLUG`` dumps per slug (an hourly failing sync
    cannot grow the folder unbounded — 3 × ~300KB × 12 pages is the
    ceiling).
  - Never raises (the dump is a diagnostic, not a step); returns the
    written path, or "" when it could not write (the caller prints
    whatever it got, or nothing).
  - Off-switch: ``BRAFIN_DDM_DUMP=0`` disables every write (a machine
    where disk is the constraint keeps the honesty, loses the file).

The zero-parse verdicts name the dump path they wrote, so the sync
box / the syslog line / the CLI all point at the evidence.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

_MAX_PER_SLUG = 3


def dumps_enabled() -> bool:
    """The off-switch (BRAFIN_DDM_DUMP=0)."""
    return (os.environ.get("BRAFIN_DDM_DUMP", "1").strip()
            not in ("0", "false", "no"))


def _safe_slug(slug: str) -> str:
    """A filesystem-safe slug (the index slugs are already safe; the
    guard exists so a future slug cannot write outside the folder)."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(slug or "page"))[:80]


def prune_dumps(slug: str, keep: int = _MAX_PER_SLUG) -> None:
    """Keep only the newest ``keep`` dumps for the slug (mtime order).

    [1.0.0.40] The ``.reason.txt`` TWIN is pruned with its HTML
    (z.ai P3-1 + deepseek P3-1, both RAN it: 5 dumps left 3 HTMLs
    but all 5 twins — the reason file is one per zero-parse, so an
    hourly failing sync grew the folder ~50 bytes/slug/hour forever,
    the exact unbounded growth this pruner exists to cap)."""
    folder = _dump_dir()
    if folder is None:
        return
    prefix = f"{_safe_slug(slug)}_"
    dumps = sorted((p for p in folder.glob(f"{prefix}*.html")
                    if p.is_file()),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    for old in dumps[keep:]:
        try:
            old.unlink()
        except OSError:
            pass
        try:
            old.with_suffix("").with_suffix(".reason.txt").unlink(
                missing_ok=True)
        except OSError:
            pass


def _dump_dir() -> Path | None:
    """The resolved dumps folder (the ONE data-root chain the app
    reads), or None when it cannot be resolved (never raises)."""
    try:
        from data_sources._base.catalog import resolve_data_root
        root, _src = resolve_data_root()
        folder = Path(root) / "ddm_dumps"
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    except Exception:
        return None


def dump_page(slug: str, html: str, reason: str) -> str:
    """Write the evidence page. Returns the written path ("" when
    disabled or unwritable — the caller's verdict never depends on
    the dump)."""
    if not dumps_enabled() or not html:
        return ""
    folder = _dump_dir()
    if folder is None:
        return ""
    try:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = folder / f"{_safe_slug(slug)}_{stamp}.html"
        n = 0
        while path.exists():          # two zero-parses inside one second
            n += 1
            path = folder / f"{_safe_slug(slug)}_{stamp}-{n}.html"
        path.write_text(html, encoding="utf-8", errors="replace")
        # the reason rides beside the page, one file per dump (a .txt
        # twin keeps the HTML byte-identical to what the parser saw)
        (folder / (path.stem + ".reason.txt")).write_text(
            f"{slug}: {reason}\n", encoding="utf-8", errors="replace")
        prune_dumps(slug)
        return str(path)
    except Exception:
        return ""

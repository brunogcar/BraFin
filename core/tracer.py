"""core/tracer.py — BraFin's null-object tracer (the §4.7 compat stub).

The agent repo's tracer was a facade over the observability engine
(structlog + the trace store). The 8 sync-engine importers in the
moving trees use exactly two members — ``tracer.step(tid, group, msg)``
and ``tracer.warning(tid, group, msg)`` — as progress breadcrumbs.
BraFin ships the NULL OBJECT: every method is a no-op, nothing is
logged, stored, or printed, and no call site changes. A real tracer,
if one ever lands in BraFin, replaces this file alone.
"""
from __future__ import annotations

from typing import Any, Callable


class _NullTracer:
    """Every attribute access answers a callable no-op — the sync
    engines' breadcrumbs (step/warning) and any future member stay
    silent by construction."""

    def __getattr__(self, name: str) -> Callable[..., Any]:
        def _noop(*args: Any, **kwargs: Any) -> Any:
            return None
        return _noop

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return None


tracer = _NullTracer()

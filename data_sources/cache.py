"""data_sources/cache.py — [1.0.0.36] THE PUBLIC CACHE FAÇADE.

The five 1.0.0.35 reviews' converged adjudication (openai's façade
recommendation — "data_sources/cache.py: stable shared engine-cache
API used by skills and WebUI"; claude 1's "give data_sources a small
public payload_cache module that re-exports what the WebUI uses";
claude 2's "add a boundary-test rule forbidding other
data_sources._cache imports"): the WebUI carried ~40 import sites of
the PRIVATE ``data_sources._cache`` module — every consumer reached
through the implementation's own private name, so any internal
reshape of _cache (a renamed helper, a moved seam) silently became a
WebUI-wide churn, and the private/public boundary existed nowhere but
in convention.

This module is the boundary — a DELEGATING façade (PEP 562), not a
copy: every public attribute resolves against the live ``_cache``
module at ACCESS time, so the suite's monkeypatch seams on the
implementation keep working through the public door (a copied
re-export would freeze the bindings and silently detach the tests
that patch them — the exact class of drift the façade exists to
prevent). ``data_sources._cache`` stays the private implementation;
``__all__`` below is the public API surface, and nothing else
resolves through the façade.

[1.0.0.37] THE PRIVATE SURFACE IS NOT AN ATTRIBUTE OF THE FAÇADE
(deepseek's P2-4 + openai's P3-6 + minimax's P2-7/P3-1, all executed
on 1.0.0.36): ``from data_sources import _cache as _impl`` left the
implementation module bound as ``data_sources.cache._impl`` — a real
module attribute the boundary rule's text scan could not see, one
``from data_sources.cache import _impl`` away from every consumer
(the docstring's "nothing else resolves through the façade" was
false). The implementation is resolved INSIDE ``__getattr__`` now
(importlib, per access) — the façade module's own namespace carries
only this docstring and the public tuple — and ``__dir__`` answers
the public surface (``dir()`` and autocomplete used to show none of
the 22 names). The parity pin (tests/webui/test_boundary.py) holds
the tuple against the implementation: a public name added to _cache
without joining ``__all__`` fails the suite, not a consumer.
"""
from __future__ import annotations

import importlib

__all__ = (
    # paths + the connection seam
    "cache_data_dir", "db_path", "connect", "is_enabled",
    # CNPJ resolution (the engine joins' key)
    "resolve_cnpj",
    # the engine result cache (at-values + periods)
    "get_cached", "set_cached", "set_cached_batch",
    "get_cached_periods", "set_cached_periods",
    "set_cached_periods_batch", "is_valid",
    # fingerprints (the freshness identity)
    "get_current_fingerprint", "get_current_fingerprint_uncached",
    "webui_fingerprint", "webui_fingerprint_statements",
    # the WebUI payload cache (whole-section payloads)
    "get_webui_payload", "get_webui_payload_stale",
    "set_webui_payload",
    # maintenance
    "clear_webui_payloads", "clear_cache", "cache_stats",
)


def __getattr__(name: str):
    """Delegate the public API to the live implementation module
    (access-time resolution: a monkeypatched seam on _cache answers
    through the façade; an unknown name raises AttributeError). The
    implementation module is resolved HERE, per access — the façade
    namespace itself never carries it (import-time binding left it
    one import away from every consumer on 1.0.0.36)."""
    if name in __all__:
        _impl = importlib.import_module("data_sources._cache")
        return getattr(_impl, name)
    raise AttributeError(f"module {__name__!r} has no attribute "
                         f"{name!r}")


def __dir__() -> list[str]:
    """The public surface, introspectable (deepseek's P2-4: the PEP
    562 delegation without ``__dir__`` answered an empty list —
    ``from data_sources.cache import *`` worked while ``dir()`` and
    autocomplete showed none of the names)."""
    return list(__all__)

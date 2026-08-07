"""Architectural guards for the dual-router setup.

``api/routes/__init__.py`` mounts a set of modular routers plus the monolithic
legacy router (``api/_routes_legacy.py``).  These tests enforce the invariants
that keep that setup safe:

1. No two *modular* routers may register the same (path, method): FastAPI
   silently serves the first match, so a duplicate would hide one
   implementation (previously the case for /experience/record,
   /evolution/self-train, /evolution/auto-train and /identity/summary).
2. The legacy router must be the *last* entry in the ``routers`` list: it is a
   fallback, and if it were included earlier it would shadow the modular
   implementations for every overlapping path.
"""

from api._routes_legacy import router as legacy_router
from api.routes import routers as ordered_routers


def _route_keys(route):
    path = getattr(route, "path", None)
    if path is None:
        return set()
    methods = set(getattr(route, "methods", None) or set())
    methods -= {"HEAD", "OPTIONS"}
    if not methods:
        methods = {"*"}
    return {(path, method.lower()) for method in methods}


def _all_keys(router):
    keys = set()
    for route in router.routes:
        keys |= _route_keys(route)
    return keys


def test_no_modular_router_duplicates_path_method():
    modular = [router for router in ordered_routers if router is not legacy_router]
    owners = {}
    for router in modular:
        for key in _all_keys(router):
            owners.setdefault(key, set()).add(id(router))
    ambiguous = {key: len(owners) for key, owners in owners.items() if len(owners) > 1}
    assert not ambiguous, (
        "Same (path, method) registered by multiple modular routers; FastAPI "
        "silently serves only the first. Remove the duplicate: "
        f"{sorted(ambiguous)}"
    )


def test_legacy_router_is_last_resort():
    try:
        position = ordered_routers.index(legacy_router)
    except ValueError:
        return
    modular_after = [r for r in ordered_routers[position + 1:] if r is not legacy_router]
    assert not modular_after, (
        "legacy_router is included before other modular routers; for "
        "overlapping (path, method) FastAPI would serve the legacy handler, "
        f"silently hiding the modular implementation ({len(modular_after)} "
        "modular routers after legacy). Move legacy_router to the end of "
        "`routers` in api/routes/__init__.py."
    )


def test_no_legacy_route_uses_baked_api_v1_prefix():
    baked = {key for key in _all_keys(legacy_router) if key[0].startswith("/api/v1/")}
    assert not baked, (
        "Legacy routes must be relative: the aggregated router is mounted "
        "under /api/v1, so baked prefixes produce dead /api/v1/api/v1/... "
        f"paths. Remove: {sorted(baked)}"
    )

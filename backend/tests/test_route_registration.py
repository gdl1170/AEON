"""Architectural guards for the router setup.

``api/routes/__init__.py`` mounts the modular routers. The monolithic legacy
router (``api/_routes_legacy.py``) was removed on 2026-12-05: every one of its
251 operations was served by a modular router registered before it. These
tests enforce the invariants that keep the setup safe:

1. No two modular routers may register the same (path, method): FastAPI
   silently serves the first match, so a duplicate would hide one
   implementation (previously the case for /experience/record,
   /evolution/self-train, /evolution/auto-train and /identity/summary).
2. The legacy router does not come back.
3. No route bakes the /api/v1 prefix (the aggregate router is mounted under
   /api/v1, so a baked prefix produces a dead /api/v1/api/v1/... path).
"""

import importlib.util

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
    modular = list(ordered_routers)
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


def test_the_legacy_router_is_gone():
    assert importlib.util.find_spec("api._routes_legacy") is None
    assert all(getattr(r, "__module__", "") != "api._routes_legacy" for r in ordered_routers)
    for router in ordered_routers:
        for route in router.routes:
            ep = getattr(route, "endpoint", None)
            assert getattr(ep, "__module__", "") != "api._routes_legacy", route


def test_no_route_uses_baked_api_v1_prefix():
    baked = {key for router in ordered_routers for key in _all_keys(router)
             if key[0].startswith("/api/v1/")}
    assert not baked, (
        "Routes must be relative: the aggregated router is mounted under "
        "/api/v1, so baked prefixes produce dead /api/v1/api/v1/... paths. "
        f"Remove: {sorted(baked)}"
    )

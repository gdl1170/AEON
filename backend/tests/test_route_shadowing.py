"""A fixed path is never declared after a parameter path that captures it.

Probe 2026-11-07: GET /procedures/search, /simulation/counterfactuals and
/snapshots/origin answered 404 because /procedures/{proc_id},
/simulation/{sim_id} and /snapshots/{snapshot_id} came first in their router.
"""
from fastapi.routing import APIRoute

from api.routes import routers as ordered_routers


def _shadowed(routes):
    out = []
    for i, r in enumerate(routes):
        if not isinstance(r, APIRoute) or "{" in r.path:
            continue
        for m in r.methods - {"HEAD", "OPTIONS"}:
            hit = next((p for p in routes[:i] if isinstance(p, APIRoute) and m in p.methods
                        and "{" in p.path and p.path_regex.match(r.path)), None)
            if hit is not None:
                out.append(f"{m} {r.path} <- {hit.path}")
    return out


def test_no_modular_router_shadows_its_own_fixed_paths():
    found = []
    for router in ordered_routers[:-1]:  # the legacy fallback is last and not served first
        found += _shadowed(list(router.routes))
    assert found == []


def test_the_scan_detects_a_shadowed_path():
    from fastapi import APIRouter
    r = APIRouter()
    r.get("/x/{item}")(lambda item: item)
    r.get("/x/list")(lambda: [])
    assert _shadowed(list(r.routes)) == ["GET /x/list <- /x/{item}"]


def test_the_three_paths_are_reachable():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import api.routes.advanced as adv
    import api.routes.ontology as ont
    import api.routes.snapshots as snap
    app = FastAPI()
    for mod in (adv, ont, snap):
        app.include_router(mod.router, prefix="/api/v1")
    c = TestClient(app)
    assert "counterfactuals" in c.get("/api/v1/simulation/counterfactuals").json()
    assert "results" in c.get("/api/v1/procedures/search", params={"q": "x"}).json()
    assert "origin" in c.get("/api/v1/snapshots/origin").json()

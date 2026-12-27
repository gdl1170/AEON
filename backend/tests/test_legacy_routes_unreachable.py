"""The legacy router is gone and none of its operations was lost.

``api/_routes_legacy.py`` (4176 lines) was removed on 2026-12-05. Before the
removal, a probe on the real route selection of ``main.app`` (first FULL
match through FastAPI's included-router chain) showed that every one of its
251 (method, path) operations was served by a modular handler registered
before it; the same probe selected legacy 251/251 when legacy came first, so
it was not vacuous. The 251 operations and the module that served each one
were recorded in ``legacy_operations_2026_12_05.json``.

This module checks that the file stays gone and that each recorded operation
is still served by the same modular module.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re

import fastapi.routing as fr
from starlette.routing import Match

HERE = os.path.dirname(os.path.abspath(__file__))
LEGACY = "api._routes_legacy"
RECORD = os.path.join(HERE, "legacy_operations_2026_12_05.json")


def _contexts(app):
    for r in app.router.routes:
        if isinstance(r, fr._IncludedRouter):
            yield from r.effective_route_contexts()


def _endpoint(ctx):
    return ctx.endpoint or getattr(ctx.original_route, "endpoint", None)


def _select(app, method, path):
    """The endpoint FastAPI routes a request to: first FULL match."""
    scope = {"type": "http", "path": path, "method": method, "root_path": "",
             "query_string": b"", "headers": []}
    for r in app.router.routes:
        if isinstance(r, fr._IncludedRouter):
            node = r
            while True:
                m, _, route, ctx = node._match(scope)
                if m != Match.FULL:
                    break
                if isinstance(route, fr._IncludedRouter):
                    node = route
                    continue
                return ctx.endpoint if ctx and ctx.endpoint else getattr(route, "endpoint", None)
            continue
        m, _ = r.matches(scope)
        if m == Match.FULL:
            return getattr(r, "endpoint", None)
    return None


def _sample(path):
    return re.sub(r"\{([^}:]+)(?::([^}]+))?\}",
                  lambda m: "1" if (m.group(2) or "") in ("int", "float") else "x", path)


def test_the_legacy_module_does_not_exist():
    assert importlib.util.find_spec(LEGACY) is None


def test_no_route_comes_from_the_legacy_module():
    import main

    mods = {getattr(_endpoint(c), "__module__", "") for c in _contexts(main.app)}
    assert LEGACY not in mods


def test_every_recorded_operation_is_served_by_the_same_module():
    import main

    with open(RECORD, encoding="utf-8") as fh:
        record = json.load(fh)["legacy_operations"]
    assert len(record) == 251
    moved = []
    for op in record:
        ep = _select(main.app, op["method"], _sample(op["path"]))
        mod = getattr(ep, "__module__", None)
        if mod != op["served_by"]:
            moved.append((op["method"], op["path"], op["served_by"], mod))
    assert moved == []


def test_the_selection_probe_is_not_vacuous():
    """A route that does not exist selects nothing; a known one selects its module."""
    import main

    assert _select(main.app, "GET", "/api/v1/this-path-does-not-exist-xyz") is None
    ep = _select(main.app, "POST", "/api/v1/ask")
    assert getattr(ep, "__module__", None) == "api.routes.ask"

"""The /reset route must keep the route module's lazy state proxies.

``api.routes.state`` binds its components from ``api.routes._shared`` as
``_LazyAttr`` proxies that resolve ``get_state()`` on every access. The reset
endpoint used to overwrite those module globals with the concrete objects of
the state it had just reset, so any later state reset (test epochs, a second
reset, runtime reload) left every route in that module serving the stale
objects: /api/v1/evolution reported the old counters while the observatory,
which reads ``_sm`` lazily, reported the live ones.
"""

from __future__ import annotations

import asyncio
import types

import api.routes.state as state_routes
from api.routes._shared import _LazyAttr
from core.state_manager import get_state


def test_reset_route_does_not_bind_stale_state_objects(tmp_path):
    request = types.SimpleNamespace(client=types.SimpleNamespace(host="127.0.0.1"))
    out = asyncio.run(state_routes.reset(confirm=True, request=request, _user={}))
    assert out["status"] == "reset_complete"

    sm = get_state()
    sm.reset(epoch_dir=str(tmp_path))
    # The module keeps lazy proxies and they resolve to the CURRENT state
    # after a new reset (not to the concrete objects of the prior reset).
    assert isinstance(state_routes.state, _LazyAttr)
    assert isinstance(state_routes.engine, _LazyAttr)
    sm.state.total_questions = 7
    evo = asyncio.run(state_routes.get_evolution())["system_state"]
    assert evo["total_questions"] == 7
    assert evo["neuron_count"] == len(sm.engine.neurons)
    assert state_routes._sm.scanner is sm.scanner

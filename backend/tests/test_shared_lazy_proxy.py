"""Route proxies follow the live state and write through to it.

Before: the proxy cached the first object it resolved and kept attribute
writes on itself, so ``state.total_questions += 1`` in /ask never reached the
state, and after a reset or snapshot load the routes kept the old components.
"""
from types import SimpleNamespace

from api.routes._shared import _LazyAttr


def test_a_write_reaches_the_component():
    target = SimpleNamespace(total_questions=0)
    proxy = _LazyAttr(lambda: target)
    proxy.total_questions += 1
    proxy.total_questions += 1
    assert target.total_questions == 2
    assert "total_questions" not in vars(proxy)


def test_a_replaced_component_is_followed():
    holder = {"state": SimpleNamespace(n=1)}
    proxy = _LazyAttr(lambda: holder["state"])
    assert proxy.n == 1
    holder["state"] = SimpleNamespace(n=7)
    assert proxy.n == 7
    proxy.n = 9
    assert holder["state"].n == 9


def test_a_cached_proxy_builds_its_object_once():
    calls = []
    proxy = _LazyAttr(lambda: calls.append(1) or SimpleNamespace(x=1), cache=True)
    assert proxy.x == 1 and proxy.x == 1
    assert len(calls) == 1


def test_the_ask_counter_is_the_state_counter():
    from api.routes import _shared
    from core.state_manager import get_state
    before = get_state().state.total_questions
    _shared.state.total_questions += 1
    assert get_state().state.total_questions == before + 1
    _shared.state.total_questions -= 1

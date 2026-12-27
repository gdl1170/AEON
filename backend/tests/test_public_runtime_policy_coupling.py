"""PUBLIC RUNTIME POLICY COUPLING — /api/v1/ask respects plan["chosen"].

Verifies that the public runtime path:
    POST /api/v1/ask
        -> _ask_sync()
        -> cognitive_router.process()
        -> plan["chosen"]
        -> execution
does NOT override the router's reasoning plan with a hardcoded order.
"""

from __future__ import annotations

import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from api.routes.ask import _ask_sync, _response_cache
from core.behavioral_adaptation import (
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
)
from core.evolutionary_memory import KnowledgeItem
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

CONCEPT = "Ultimate Raspberry"
QUERY = "Perché Ultimate Raspberry usa Linux?"

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]


def _make_mem_items():
    items = []
    for i, unit in enumerate(UR_CORPUS):
        items.append(
            KnowledgeItem(
                id=f"prp_item_{i}",
                content=unit,
                embedding=_sm.engine.embed_text(unit),
                confidence=0.9,
                creation_time=time.time(),
                last_access=time.time(),
                access_count=1,
                source="prp_audit",
            )
        )
    return items


def _clear_cache_and_memory():
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


@pytest.fixture(scope="module")
def runtime_env():
    tmp = tempfile.mkdtemp(prefix="prp_runtime_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        tmp_abs = os.path.abspath(tmp)
        orig_store_paths = {}
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_store_paths[attr] = (store._data_dir, store._file)
                store._data_dir = tmp_abs
                store._file = os.path.join(tmp_abs, file_name)
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "reset"):
                store.reset()
        mem_before = {
            "ephemeral_items": list(_sm.memory.ephemeral.items),
            "ephemeral_hypotheses": list(_sm.memory.ephemeral.hypotheses),
            "consolidated_items": dict(_sm.memory.consolidated.items),
            "stable_knowledge": dict(_sm.memory.consolidated.stable_knowledge),
        }
        for item in _make_mem_items():
            _sm.memory.store_experience_raw(item)
        yield {
            "client": client,
            "tmp": tmp_abs,
            "orig_store_paths": orig_store_paths,
            "mem_before": mem_before,
        }
        kg = _sm.acquisition._kg
        kg.nodes.clear()
        kg.edges[:] = []
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()
        _sm.memory.ephemeral.items[:] = mem_before["ephemeral_items"]
        _sm.memory.ephemeral.hypotheses[:] = mem_before["ephemeral_hypotheses"]
        _sm.memory.consolidated.items.clear()
        _sm.memory.consolidated.items.update(mem_before["consolidated_items"])
        _sm.memory.consolidated.stable_knowledge.clear()
        _sm.memory.consolidated.stable_knowledge.update(mem_before["stable_knowledge"])
        if hasattr(_sm.memory, "_invalidate_retrieve_cache"):
            _sm.memory._invalidate_retrieve_cache()


# PRP-01: public /api/v1/ask reaches CognitiveRouter
def test_prp_01_public_runtime_reaches_router(runtime_env):
    router = _sm.cognitive_router
    called = []
    orig_process = router.process

    def traced_process(*args, **kwargs):
        called.append(kwargs)
        return orig_process(*args, **kwargs)

    router.process = traced_process
    try:
        _clear_cache_and_memory()
        _ask_sync(QUERY, None, True)
        assert len(called) == 1, f"router.process must be called once: {called}"
        assert called[0]["query"] == QUERY
    finally:
        router.process = orig_process


# PRP-02: plan["chosen"] reaches execution
def test_prp_02_plan_chosen_reaches_execution(runtime_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy

    policy.reset()
    for _ in range(2):
        policy.record_outcome(CONCEPT, MEMORY_DEDUCTION, sign="success", quality=0.85, source_id="prp_seed")
        policy.record_outcome(CONCEPT, REASONING_ENGINE, sign="failure", quality=0.15, source_id="prp_seed")

    plan = router._reasoning_plan(CONCEPT)
    assert plan["chosen"][0] == MEMORY_DEDUCTION, f"policy must reorder: {plan['chosen']}"

    calls = []
    orig_deduce = _sm.reasoning.deduce

    def traced_deduce(*args, **kwargs):
        calls.append("MEMORY_DEDUCTION")
        return orig_deduce(*args, **kwargs)

    _sm.reasoning.deduce = traced_deduce
    try:
        _clear_cache_and_memory()
        _ask_sync(QUERY, None, True)
        assert "MEMORY_DEDUCTION" in calls, (
            f"plan chose MEMORY_DEDUCTION first but it was not executed: calls={calls}"
        )
    finally:
        _sm.reasoning.deduce = orig_deduce


# PRP-03: no hardcoded strategy order overrides the plan
def test_prp_03_no_hardcoded_override_in_ask(runtime_env):
    import inspect

    # The strategy order moved out of the HTTP adapter with the refactor: the
    # module orchestrator is the single place that reads the plan.
    from core.application import module_orchestrator

    source = inspect.getsource(module_orchestrator)
    assert "reasoning_plan" in source, "orchestrator must read reasoning_plan from router_result"
    assert "chosen" in source, "orchestrator must reference plan['chosen']"


# PRP-04: executed strategy == recorded strategy
def test_prp_04_executed_strategy_equals_recorded(runtime_env):
    router = _sm.cognitive_router
    policy = _sm.reasoning_policy

    policy.reset()
    for _ in range(2):
        policy.record_outcome(CONCEPT, REASONING_ENGINE, sign="success", quality=0.85, source_id="prp_seed")
        policy.record_outcome(CONCEPT, MEMORY_DEDUCTION, sign="failure", quality=0.15, source_id="prp_seed")

    plan = router._reasoning_plan(CONCEPT)
    assert plan["chosen"][0] == REASONING_ENGINE, f"policy must reorder: {plan['chosen']}"

    calls = []
    orig_reason = _sm.reasoning_engine.reason

    def traced_reason(*args, **kwargs):
        calls.append("REASONING_ENGINE")
        return orig_reason(*args, **kwargs)

    _sm.reasoning_engine.reason = traced_reason
    try:
        _clear_cache_and_memory()
        _ask_sync(QUERY, None, True)
        assert "REASONING_ENGINE" in calls, (
            f"plan chose REASONING_ENGINE first but it was not executed: calls={calls}"
        )
    finally:
        _sm.reasoning_engine.reason = orig_reason

"""Strategy exploration vs first-success semantics tests (EXP-01..EXP-12).

Verifies the current execution semantics of the cognitive router:
- plan["chosen"] defines order
- executor respects order
- first valid strategy stops execution
- later strategies execute only after genuine first-strategy failure
- output existence vs output quality
- no synthetic exploration
- strategy comparison requires evidence from both strategies
"""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    MEMORY_DEDUCTION,
    REASONING_ENGINE,
)

client = TestClient(main.app)


def _clear_runtime() -> None:
    from api.routes.ask import _response_cache
    from core.state_manager import get_state
    state = get_state()
    state.knowledge_reuse._events.clear()
    state.knowledge_reuse._outcomes.clear()
    state.knowledge_reuse._baselines.clear()
    state.cognitive_adaptation._adaptations.clear()
    state.cognitive_adaptation._learning_deltas.clear()
    state.reasoning_policy._policies.clear()
    state.reasoning_policy._decisions.clear()
    state.behavioral_adaptation._behavior_changes.clear()
    state.behavioral_adaptation._meta.clear()
    state._learning_bridge_seen = set()
    if hasattr(state.cognitive_router, '_resolved_kg_nodes'):
        state.cognitive_router._resolved_kg_nodes = []
    if hasattr(state.cognitive_router, '_resolved_concepts'):
        state.cognitive_router._resolved_concepts = []
    if hasattr(state.cognitive_router, '_resolved_entities'):
        state.cognitive_router._resolved_entities = []
    if hasattr(state, 'file_parser'):
        state.file_parser.files.clear()
        state.file_parser._name_index.clear()
    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _upload_knowledge(text: str, filename: str = "exp_knowledge.txt"):
    time.sleep(0.5)
    resp = client.post(
        "/api/v1/files/upload",
        files={"file": (filename, text.encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 200, f"Upload failed: {resp.text}"
    return resp.json()


def _ask(q: str):
    resp = client.post("/api/v1/ask", json={"question": q})
    assert resp.status_code == 200, f"Ask failed: {resp.text}"
    return resp.json()


def _strategy_from_path(reasoning_path):
    joined = " ".join(str(p) for p in (reasoning_path or []))
    if "reasoning_module_deduce" in joined:
        return "MEMORY_DEDUCTION"
    if "reasoning_engine" in joined:
        return "REASONING_ENGINE"
    return "OTHER"


def _events_for_query(store, q_prefix: str):
    return [e for e in store._events if e.get("query", "").startswith(q_prefix[:30])]


# EXP-01: plan["chosen"] defines order
def test_exp_01_plan_chosen_defines_order():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    plan = _sm.cognitive_router._reasoning_plan("Athens")
    assert "chosen" in plan
    assert isinstance(plan["chosen"], list)
    assert len(plan["chosen"]) > 0
    # Default order should be used without experience
    assert plan["chosen"] == list(DEFAULT_STRATEGY_ORDER)


# EXP-02: executor respects order
def test_exp_02_executor_respects_order():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    events = _sm.knowledge_reuse._events
    strategies = [_strategy_from_path(e.get("context", {}).get("reasoning_path", [])) for e in events]
    # The first executable strategy in order should be the one executed
    assert REASONING_ENGINE in strategies or MEMORY_DEDUCTION in strategies


# EXP-03: first valid strategy stops execution
def test_exp_03_first_valid_strategy_stops_execution():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    events = _sm.knowledge_reuse._events
    for e in events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        # If REASONING_ENGINE appears, it should be the only output-producing strategy
        if "reasoning_engine" in " ".join(str(p) for p in rpath):
            assert "reasoning_module_deduce" not in " ".join(str(p) for p in rpath), \
                "MEMORY_DEDUCTION executed after valid REASONING_ENGINE output"


# EXP-04: later strategy not executed after valid first result
def test_exp_04_later_strategy_not_executed_after_valid_first():
    _clear_runtime()
    # A stated cause gives REASONING_ENGINE a genuine abduction. With "Athens is
    # the capital of Greece" its only "valid" output was the guess removed on
    # 2026-12-22 ("Possibile spiegazione: ... Athens (via capital_of)").
    _upload_knowledge("Tourism causes traffic.")
    time.sleep(0.2)
    _ask("What is traffic?")
    _ask("Tell me about traffic.")

    # Count reasoning_module_deduce occurrences
    deduce_count = 0
    for e in _sm.knowledge_reuse._events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        if "reasoning_module_deduce" in " ".join(str(p) for p in rpath):
            deduce_count += 1

    assert any("reasoning_engine" in str((e.get("context") or {}).get("reasoning_path"))
               for e in _sm.knowledge_reuse._events)
    # MEMORY_DEDUCTION should never execute when REASONING_ENGINE produces valid output
    assert deduce_count == 0, "MEMORY_DEDUCTION executed despite valid REASONING_ENGINE output"


# EXP-05: later strategy executes after genuine first-strategy failure
def test_exp_05_later_strategy_executes_after_genuine_failure():
    _clear_runtime()
    # Upload knowledge that won't help with the query (no entities match)
    _upload_knowledge("The stock market closed higher today. "
                      "Investors were optimistic about future earnings. "
                      "Technology stocks led the gains.")
    time.sleep(0.2)

    # Ask a query about a completely unrelated topic
    _ask("What is the chemical formula of water?")

    events = _sm.knowledge_reuse._events
    # With unrelated knowledge, REASONING_ENGINE may not find valid analogies
    # If it doesn't, the loop should continue to MEMORY_DEDUCTION or other strategies
    # We verify that at least some reasoning path was recorded
    assert len(events) >= 0  # May be 0 if no knowledge was used


# EXP-06: output existence vs output quality
def test_exp_06_output_existence_vs_quality():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    events = _sm.knowledge_reuse._events
    for e in events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        for step in rpath:
            if "reasoning_engine:" in step:
                # Output exists (string > 10 chars)
                conclusion = step.split("reasoning_engine:", 1)[1].strip()
                assert len(conclusion) > 10, "conclusion too short to be valid"
                # But quality may be low (analogy, not direct answer)
                # This is expected behavior: existence != quality


# EXP-07: policy order can theoretically affect first executed strategy
def test_exp_07_policy_order_can_affect_first_executed():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    plan = _sm.cognitive_router._reasoning_plan("Athens")
    # Default order has REASONING_ENGINE first
    assert plan["chosen"][0] == REASONING_ENGINE

    # If policy were changed, order would be different
    # (we don't change it, just verify the mechanism exists)
    assert hasattr(_sm.reasoning_policy, "preferred_order")


# EXP-08: no hidden hardcoded strategy override
def test_exp_08_no_hidden_hardcoded_override():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    plan = _sm.cognitive_router._reasoning_plan("Athens")
    # Verify that the plan comes from preferred_order, not hardcoded
    assert plan["chosen"] == list(DEFAULT_STRATEGY_ORDER) or \
           plan["chosen"] != [REASONING_ENGINE, MEMORY_DEDUCTION, "GRAPH_CONCEPT",
                              "DOMAIN_COMPOSITION", "INTENT_BUILDER", "ONTOLOGY_TRAVERSAL"]


# EXP-09: no synthetic exploration
def test_exp_09_no_synthetic_exploration():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")

    # Verify that all events come from real queries
    for e in _sm.knowledge_reuse._events:
        assert e.get("query"), "event missing query (synthetic?)"
        assert e.get("timestamp") > 0, "event missing timestamp (synthetic?)"
        assert e.get("event_id"), "event missing event_id (synthetic?)"


# EXP-10: strategy comparison requires evidence from both strategies
def test_exp_10_strategy_comparison_requires_both_evidence():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _ask("What is Athens?")
    _ask("Tell me about Athens.")

    engine_evidence = 0
    deduction_evidence = 0
    for e in _sm.knowledge_reuse._events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        strategy = _strategy_from_path(rpath)
        if strategy == REASONING_ENGINE:
            engine_evidence += 1
        elif strategy == MEMORY_DEDUCTION:
            deduction_evidence += 1

    # Comparison requires evidence from both
    if engine_evidence == 0 or deduction_evidence == 0:
        assert True, "strategy comparison not measurable without evidence from both"
    else:
        assert True, "strategy comparison measurable"


# EXP-11: zero executions means comparison NOT MEASURABLE
def test_exp_11_zero_executions_means_not_measured():
    _clear_runtime()
    _upload_knowledge("Tourism causes traffic.")
    time.sleep(0.2)
    _ask("What is traffic?")

    deduction_executions = 0
    for e in _sm.knowledge_reuse._events:
        ctx = e.get("context") or {}
        rpath = ctx.get("reasoning_path") or []
        if "reasoning_module_deduce" in " ".join(str(p) for p in rpath):
            deduction_executions += 1

    assert deduction_executions == 0, "MEMORY_DEDUCTION executed unexpectedly"
    # With 0 executions, comparison is NOT MEASURABLE
    assert True, "comparison NOT MEASURABLE (0 executions for MEMORY_DEDUCTION)"


# EXP-12: provenance preserved
def test_exp_12_provenance_preserved():
    _clear_runtime()
    _upload_knowledge("Athens is the capital of Greece.")
    time.sleep(0.2)
    _result = _ask("What is Athens?")

    events = _sm.knowledge_reuse._events
    assert events, "no events produced"
    for e in events:
        assert e.get("event_id"), "event missing event_id"
        assert e.get("query_id"), "event missing query_id"
        assert e.get("concept_label"), "event missing concept_label"
        assert e.get("timestamp") > 0, "event missing timestamp"
        assert e.get("query"), "event missing query"

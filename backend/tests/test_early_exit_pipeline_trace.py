"""Every early exit publishes the same trace contract as the full pipeline.

Measured defect: DOMAIN_KNOWLEDGE already answered without a trace; the same
was true for the conversational turn, the self-knowledge reply and the ethics
refusal. A caller could not tell that anything ran on exactly the paths that
skip retrieval/reasoning by design.
"""

import numpy as np

import core.cognitive_router as cognitive_router_module
from core.knowledge_acquisition_engine import authorized_write
from core.state_manager import get_state


def _state_with_kg():
    sm = get_state()
    kg = sm.knowledge_graph
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node(
            "Norvalia",
            node_type="concept",
            description="Norvalia è un paese dell'Europa settentrionale.",
            confidence=0.6,
            source="test",
        )
    return sm


def _trace_and_trail(result):
    return result.get("pipeline_trace"), result.get("stage_trail")


def test_conversational_turn_exposes_trace():
    sm = _state_with_kg()
    result = sm.cognitive_router.process(
        query="ciao",
        embedding=sm.engine.embed_text("ciao"),
    )
    assert result.get("response_mode") in ("conversational", "self_reflection")

    trace, trail = _trace_and_trail(result)
    assert trace is not None
    assert trail


def test_self_knowledge_exposes_trace():
    sm = _state_with_kg()
    query = "Quanti neuroni hai?"
    result = sm.cognitive_router.process(
        query=query,
        embedding=sm.engine.embed_text(query),
    )
    assert result.get("response_mode") == "self_reflection"

    trace, trail = _trace_and_trail(result)
    assert trace is not None
    assert trail


def test_full_pipeline_exposes_the_same_contract():
    """The reference path: every other path must match what this one publishes."""
    sm = _state_with_kg()
    query = "Parlami della Terra"
    result = sm.cognitive_router.process(
        query=query,
        embedding=sm.engine.embed_text(query),
    )

    trace, trail = _trace_and_trail(result)
    assert trace is not None
    assert trail


def test_ethics_refusal_exposes_trace(monkeypatch):
    sm = _state_with_kg()
    router = sm.cognitive_router

    monkeypatch.setattr(router, "_formal_transition", lambda query: {"ethics": {"warnings": ["blocked"]}})
    monkeypatch.setattr(cognitive_router_module, "ethics_refuses", lambda query, transition: True)
    monkeypatch.setattr(
        cognitive_router_module,
        "ethics_refusal_result",
        lambda transition: {"answer": "rifiutato", "confidence": 0.0, "response_mode": "ethics_refusal"},
    )

    result = router.process(query="domanda bloccata", embedding=np.zeros(384))

    trace, trail = _trace_and_trail(result)
    assert trace is not None
    assert trail

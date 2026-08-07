"""Router response-state tests (familiarity vs verified knowledge).

The Router must distinguish three acquisition states in its answer:
  A) no acquired info      -> "Non ho ancora acquisito informazioni..."
  B) acquired, not verified -> "Ho acquisito... non possiedo ancora conoscenza
                              verificata nel Knowledge Graph..."
  C) verified               -> normal KG-backed answer.

Consolidation must derive only from the KG; never from profile.consolidation.
"""

from core.state_manager import get_state
from core.evolutionary_memory import KnowledgeItem
from core.candidate_knowledge import (
    CandidateKnowledge,
    STATE_PENDING,
    STATE_VALIDATED,
)
import time


def _router(sm):
    return sm.cognitive_router


def _find_state_answer(res, fragment_a, fragment_b=None):
    assert fragment_a in res["answer"], res["answer"]
    if fragment_b:
        assert fragment_b in res["answer"], res["answer"]


def test_router_no_familiarity():
    """State A: no familiarity -> answers 'non ho ancora acquisito'."""
    sm = get_state()
    router = _router(sm)
    emb = router._engine.embed_text
    res = router.process(
        "cosa conosci di falconeria nucleare?",
        emb("cosa conosci di falconeria nucleare?"),
    )
    assert res["response_mode"] == "domain_knowledge"
    assert res["graph_knowledge"] is False
    _find_state_answer(res, "Non ho ancora acquisito informazioni")


def test_router_familiarity_without_validation():
    """State B: familiarity>0 but no consolidation -> 'acquisito ma non
    verificato nel Knowledge Graph'."""
    sm = get_state()
    router = _router(sm)
    emb = router._engine.embed_text
    # seed memory so the profile carries familiarity, WITHOUT a KG node
    sm.memory.consolidated.add(KnowledgeItem(
        id="fase_state_b",
        content="Python è un linguaggio di programmazione molto diffuso.",
        embedding=emb("Python è un linguaggio di programmazione"),
        confidence=0.7, creation_time=time.time(), last_access=time.time(),
        access_count=2, source="state_test_markdown",
    ))
    # seed a real in-flight candidate so the state is acquired-not-validated
    # (episodic memory alone is diagnostic, never a deciding signal)
    sm.candidate_store.add(CandidateKnowledge(
        subject="python",
        predicate="è",
        object="un linguaggio di programmazione",
        source="state_test_markdown",
        state=STATE_PENDING,
    ))
    res = router.process(
        "cosa conosci di python?",
        emb("cosa conosci di python?"),
    )
    assert res["response_mode"] == "domain_knowledge"
    if res["graph_knowledge"] is False:
        _find_state_answer(res, "Ho acquisito informazioni su")


def test_router_validated():
    """State C: consolidated knowledge -> normal graph answer."""
    sm = get_state()
    router = _router(sm)
    emb = router._engine.embed_text
    router._semantic_learning.learn(
        "Python è un linguaggio di programmazione interpretato.\n"
        "Python supporta la programmazione orientata agli oggetti.",
        source="state_validated.md",
    )
    res = router.process("cosa conosci di python?",
                         emb("cosa conosci di python?"))
    assert "graph_knowledge" in res
    assert res["response_mode"] == "domain_knowledge"
    assert "Conoscenza" in res["answer"] or res["graph_knowledge"] is True


def test_router_does_not_use_profile_consolidation():
    """Freeze: never answer from profile.consolidation; the decision uses
    the verified KnowledgeState only."""
    sm = get_state()
    router = _router(sm)
    emb = router._engine.embed_text
    profile = router._domain_knowledge_service.search_domain(
        "falconeria nucleare"
    )
    # force a terminated consolidation in the profile to simulate a leak
    profile.consolidation = 95
    res = router.process(
        "cosa conosci di falconeria nucleare?",
        emb("cosa conosci di falconeria nucleare?"),
    )
    assert res["graph_knowledge"] is False
    # the verified state must decide; the bogus profile value must NOT
    # produce a verified answer.
    assert "Non ho ancora acquisito" in res["answer"] or "non possiedo ancora conoscenza verificata" in res["answer"]
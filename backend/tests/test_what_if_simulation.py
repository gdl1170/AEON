"""What-if questions are simulated on extracted graph relations, or refused.

Real KnowledgeGraph, real census classifier. The contract: every consequence is
an existing extracted edge; a premise without a known concept, or a concept with
no causal/dependency edge, gets an abstention, never an invented outcome.
"""
from __future__ import annotations

import pytest

from core.cognitive_router import CognitiveRouter
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_explanation import ABSTENTION_LEAD
from core.simulation_module import SimulationModule
from core.what_if import (
    ABSENCE,
    COMPLETE,
    INCOMPLETE,
    PRESENCE,
    build_what_if,
    parse_what_if,
    premise_polarity,
)


def _graph(*triples, rule=True):
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        for index, (subject, predicate, obj, evidence) in enumerate(triples):
            source = kg.add_node(subject)
            target = kg.add_node(obj)
            assert kg.add_edge(source, target, predicate, confidence=0.6 - index * 0.01,
                               source="file:doc.txt", evidence=[evidence],
                               rules=[f"validated:c{index}"] if rule else []) is not None
    return kg


SUN = (
    ("Sole", "produces", "luce", "Il Sole produce la luce."),
    ("luce", "enables", "fotosintesi", "La luce permette la fotosintesi."),
    ("pianta", "requires", "Sole", "La pianta richiede il Sole."),
    ("Sole", "is_a", "stella", "Il Sole è una stella."),
)


@pytest.mark.parametrize("query, premise", [
    ("Cosa succederebbe se il Sole sparisse?", "il Sole sparisse"),
    ("cosa accadrebbe se mancasse la luce?", "mancasse la luce"),
    ("Se il Sole sparisse, cosa succederebbe?", "il Sole sparisse"),
    ("What would happen if the Sun disappeared?", "the Sun disappeared"),
])
def test_premise_is_parsed(query, premise):
    assert parse_what_if(query) == premise


@pytest.mark.parametrize("query", ["Cos'è il Sole?", "Perché il Sole è caldo?", "", "se"])
def test_other_questions_are_not_what_ifs(query):
    assert parse_what_if(query) is None


def test_polarity():
    assert premise_polarity("il Sole sparisse") == ABSENCE
    assert premise_polarity("non ci fosse la luce") == ABSENCE
    assert premise_polarity("il Sole fosse più caldo") == PRESENCE


def test_consequences_follow_extracted_edges_forward_and_dependencies_backward():
    result = build_what_if("Cosa succederebbe se il Sole sparisse?", _graph(*SUN))
    assert result.status == COMPLETE
    assert result.subject == "Sole" and result.polarity == ABSENCE
    targets = [c.target for c in result.consequences]
    # luce (1 hop), pianta via "requires" (1 hop), fotosintesi through luce (2 hops)
    assert set(targets) == {"luce", "pianta", "fotosintesi"}
    by_target = {c.target: c for c in result.consequences}
    assert by_target["fotosintesi"].hops == 2
    assert "stella" not in targets  # is_a is not a consequence
    assert result.hops == 2


def test_answer_cites_every_step_and_never_exceeds_the_weakest_edge():
    kg = _graph(*SUN)
    result = build_what_if("Cosa succederebbe se il Sole sparisse?", kg)
    text = result.answer()
    assert "Il Sole produce la luce." in text
    assert "La luce permette la fotosintesi." in text
    assert "luce" in text and "fotosintesi" in text and "pianta" in text
    edge_confidences = [e.confidence for e in kg.edges]
    assert result.confidence() <= max(edge_confidences)
    assert result.confidence() == min(c.confidence() for c in result.consequences)


def test_concept_without_causal_edges_is_refused_not_invented():
    kg = _graph(("Sole", "is_a", "stella", "Il Sole è una stella."))
    result = build_what_if("Cosa succederebbe se il Sole sparisse?", kg)
    assert result.status == INCOMPLETE
    assert result.answer().startswith(ABSTENTION_LEAD)
    assert result.consequences == []


def test_unknown_premise_does_not_apply():
    assert build_what_if("Cosa succederebbe se Zorgon esplodesse?", _graph(*SUN)) is None


def test_generated_or_unmarked_edges_are_not_consequences():
    kg = _graph(("Sole", "produces", "luce", "Il Sole produce la luce."), rule=False)
    result = build_what_if("Cosa succederebbe se il Sole sparisse?", kg)
    assert result is None or result.status == INCOMPLETE


def test_memory_simulation_is_reported_but_adds_no_consequence():
    class _Mem:
        def retrieve(self, emb, top_k=8):
            return []
    sim = SimulationModule(_Mem()).simulate("il Sole sparisse")
    result = build_what_if("Cosa succederebbe se il Sole sparisse?", _graph(*SUN), sim)
    assert result.simulation["confidence"] == pytest.approx(0.3)
    assert "Verifica in memoria" in result.answer()
    assert {c.target for c in result.consequences} == {"luce", "pianta", "fotosintesi"}


def test_router_calls_the_simulator_with_text_context_only():
    calls = []

    class _Sim:
        def simulate(self, hypothesis, context=None):
            calls.append((hypothesis, context))
            return None

    router = CognitiveRouter.__new__(CognitiveRouter)
    router._simulation = _Sim()
    router._run_simulation("Cosa succederebbe se il Sole sparisse?", object())
    assert calls == [("Cosa succederebbe se il Sole sparisse?", None)]


def test_router_applies_the_simulation_as_the_answer():
    router = CognitiveRouter.__new__(CognitiveRouter)
    router._kg = _graph(*SUN)
    router._build_documentary_evidence = lambda concepts, _x: []
    router._attach_kg_provenance = lambda result, concepts, query: None
    result = {"answer": "x", "response_mode": "no_knowledge"}
    what_if = router._run_what_if("Cosa succederebbe se il Sole sparisse?", None)
    answer, confidence = router._apply_what_if(what_if, result, "q", 0.4)
    assert result["what_if"]["status"] == COMPLETE
    assert result["response_mode"] == "domain_knowledge"
    assert "fotosintesi" in answer
    assert confidence == what_if.confidence()


def test_simulation_answer_without_graph_is_an_abstention():
    router = CognitiveRouter.__new__(CognitiveRouter)
    answer, confidence, doubt = router._build_simulation_answer(
        "Cosa succederebbe se Zorgon esplodesse?", None, [], [], [], None, {}, {}, {}, "general")
    assert answer.startswith(ABSTENTION_LEAD)
    assert "factors" not in answer and confidence < 0.5


def test_deterministic():
    kg = _graph(*SUN)
    a = build_what_if("Cosa succederebbe se il Sole sparisse?", kg).to_dict()
    b = build_what_if("Cosa succederebbe se il Sole sparisse?", kg).to_dict()
    assert a == b


def test_a_what_if_on_a_known_concept_skips_the_domain_description():
    import inspect
    src = inspect.getsource(CognitiveRouter.process)
    gate = src.index("parse_what_if(query) is not None")
    assert gate < src.index("if is_domain_query and domain_result is not None:\n")

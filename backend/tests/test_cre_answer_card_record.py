"""The CRE record behind the chat card describes THIS answer and the real graph."""
from types import SimpleNamespace

import pytest

from core.cognitive_response_engine import CognitiveResponseEngine
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write


def _evidence(source_type, name, content="x", confidence=0.5):
    return SimpleNamespace(source_type=source_type, source_name=name, content=content,
                           confidence=confidence, reason="r")


def _structured(evidence=(), gaps=(), doubts=()):
    return SimpleNamespace(evidence=list(evidence), knowledge_gaps=list(gaps), doubt_reasons=list(doubts))


def _kg_evidence(concept):
    return _evidence("knowledge_graph", f"knowledge_graph:{concept}", "Conoscenza consolidata", 0.4)


def _build(engine, question, answer, structured, reasoning=None, confidence=0.4, doubt=0.2):
    return engine.build(
        question=question, answer=answer, confidence=confidence, doubt=doubt, structured=structured,
        evaluator_output=SimpleNamespace(doubt=doubt), engine_state={}, memory_state={}, ontology_state={},
        identity_state={}, progression=None, autonomy=None, reasoning_output=reasoning,
        simulation_result=None, curiosity_questions=["Why is x important?"], neuron_count=1,
        connection_count=1, concept_count=99, relation_count=99,
    )


@pytest.fixture
def graph():
    kg = EnhancedKnowledgeGraph()
    with authorized_write(responsible_module="knowledge_acquisition_engine"):
        foglia = kg.add_node("foglia", "concept", source="file:bio.pdf")
        clorofilla = kg.add_node("clorofilla", "concept", source="file:bio.pdf")
        verde = kg.add_node("luce verde", "concept", source="file:bio.pdf")
        altro = kg.add_node("radice", "concept", source="file:bio.pdf")
        kg.add_edge(foglia, clorofilla, "contains", confidence=0.8, source="file:bio.pdf",
                    evidence=["La foglia contiene la clorofilla."], rules=["validated:a1"])
        kg.add_edge(clorofilla, verde, "reflects", confidence=0.7, source="file:bio.pdf",
                    evidence=["La clorofilla riflette la luce verde."], rules=["validated:a2"])
        kg.add_edge(foglia, altro, "part_of", confidence=0.6, source="file:bio.pdf",
                    evidence=["Foglia e radice."], rules=["validated:a3"])
    return kg


def _candidate(subject, predicate, obj):
    return SimpleNamespace(subject=subject, predicate=predicate, object=obj, source="file:b.pdf",
                           state="conflicting", contradictions=[{"verdict": "conflicting"}])


class _Store:
    def __init__(self, items=()):
        self.items = list(items)

    def list_by_state(self, state, limit=100):
        return self.items


def _engine(kg, store=None):
    return CognitiveResponseEngine(knowledge_provider=lambda: (kg, store or _Store()))


ANSWER = "La foglia contiene clorofilla, e la clorofilla riflette la luce verde."


def test_state_comes_from_the_graph_not_from_confidence(graph):
    high = _build(_engine(graph), "q?", ANSWER, _structured([_kg_evidence("foglia")]), confidence=0.2, doubt=0.9)
    assert high.knowledge_state.status == "confirmed"
    assert high.knowledge_state.label == "Conoscenza confermata"


def test_high_confidence_without_graph_answer_is_incomplete(graph):
    r = _build(_engine(graph), "Chi vincerà il prossimo campionato?", "Non lo so.",
               _structured([_evidence("file", "doc.pdf")]), confidence=0.95, doubt=0.0)
    assert r.knowledge_state.status == "incomplete"
    assert r.knowledge_state.label == "Conoscenza incompleta"


def test_steps_are_the_relations_this_answer_states(graph):
    r = _build(_engine(graph), "Perché le foglie sono verdi?", ANSWER, _structured([_kg_evidence("foglia")]))
    texts = [s.inference for s in r.reasoning_steps]
    assert [s.step for s in r.reasoning_steps] == list(range(1, len(texts) + 1))
    assert any("foglia → contiene → clorofilla" == t for t in texts)
    assert any(t.startswith("clorofilla →") and t.endswith("luce verde") for t in texts)
    assert not any("radice" in t for t in texts)
    assert "2 relazioni con evidenza estratta" in texts[-1]
    assert r.knowledge_used.num_relations == 2


def test_unrelated_reasoning_conclusion_is_not_a_step(graph):
    stale = SimpleNamespace(conclusion="Pattern: entity:custom includes clorofilla contains foglia",
                            confidence=0.33, reasoning_type="induction")
    r = _build(_engine(graph), "q?", ANSWER, _structured([_kg_evidence("foglia")]), reasoning=stale)
    assert not any("Pattern" in s.inference for s in r.reasoning_steps)
    assert not any(s.input == "default" for s in r.reasoning_steps)


def test_reasoning_conclusion_stated_by_the_answer_is_a_step(graph):
    used = SimpleNamespace(conclusion="la clorofilla riflette la luce verde", confidence=0.7, reasoning_type="deduction")
    r = _build(_engine(graph), "q?", ANSWER, _structured([_kg_evidence("foglia")]), reasoning=used)
    step = next(s for s in r.reasoning_steps if s.rule == "inferenza")
    assert step.input == "deduction"
    assert step.confidence == 0.7


def test_generated_edge_is_not_confirmed_nor_a_source():
    kg = EnhancedKnowledgeGraph()
    with authorized_write(responsible_module="knowledge_acquisition_engine"):
        a = kg.add_node("Bruno", "concept", source="file:a.pdf")
        b = kg.add_node("Persone", "concept", source="file:a.pdf")
        kg.add_edge(a, b, "is_a", confidence=0.5, source="file:a.pdf",
                    evidence=["«Bruno» è un concetto emergente rilevato nel contenuto analizzato."],
                    rules=["validated:g1"])
    r = _build(_engine(kg), "chi è Bruno?", "Bruno: relazioni con Persone.", _structured([_kg_evidence("Bruno")]))
    assert r.knowledge_state.status == "hypothesis"
    assert not any(s.source_type == "extracted" for s in r.sources)
    assert "0 relazioni con evidenza estratta, 1 non verificata" in r.reasoning_steps[-1].inference


def test_step_does_not_assert_is_a_the_source_sentence_does_not_say():
    kg = EnhancedKnowledgeGraph()
    with authorized_write(responsible_module="knowledge_acquisition_engine"):
        a = kg.add_node("Python", "concept", source="file:a.pdf")
        b = kg.add_node("Ultimate Raspberry", "concept", source="file:a.pdf")
        kg.add_edge(a, b, "is_a", confidence=0.5, source="file:a.pdf",
                    evidence=["Python è il linguaggio principale per programmare Ultimate Raspberry."],
                    rules=["validated:p1"])
    r = _build(_engine(kg), "cos'è il Python?", "Python è in relazione con Ultimate Raspberry.",
               _structured([_kg_evidence("Python")]))
    assert any(s.inference == "Python → è in relazione con → Ultimate Raspberry" for s in r.reasoning_steps)


def test_graph_answer_drops_retrieved_excerpts_it_did_not_use(graph):
    s = _structured([_kg_evidence("foglia"), _evidence("file", "altro.pdf", "testo a caso")])
    r = _build(_engine(graph), "q?", ANSWER, s)
    assert {x.name for x in r.sources} == {"file:bio.pdf"}
    assert "La foglia contiene la clorofilla." in {x.excerpt for x in r.sources}
    assert r.cer.num_sources == len(r.sources)


def test_declared_conflict_reaches_contradictions(graph, monkeypatch):
    monkeypatch.setattr("core.conflict_verdicts.effective_conflict", lambda c, ontology=None: True)
    store = _Store([_candidate("foglia", "same_as", "petalo")])
    r = _build(_engine(graph, store), "q?", ANSWER, _structured([_kg_evidence("foglia")]))
    assert r.knowledge_state.status == "contradictory"
    assert len(r.contradictions) == 1
    assert "petalo" in r.contradictions[0].statement_b


def test_superseded_conflict_declares_nothing(graph, monkeypatch):
    monkeypatch.setattr("core.conflict_verdicts.effective_conflict", lambda c, ontology=None: False)
    store = _Store([_candidate("foglia", "is_a", "petalo")])
    r = _build(_engine(graph, store), "q?", ANSWER, _structured([_kg_evidence("foglia")]))
    assert r.contradictions == []
    assert r.knowledge_state.status == "confirmed"


def test_greeting_asserts_nothing(graph):
    r = _build(_engine(graph), "ciao", "Ciao.", _structured([_evidence("file", "doc.pdf")], gaps=["x"]), confidence=1.0)
    assert r.knowledge_state.status == "conversational"
    assert r.sources == [] and r.reasoning_steps == [] and r.missing_information == []


def test_curiosity_templates_are_not_missing_information(graph):
    r = _build(_engine(graph), "q?", "Non lo so.", _structured(gaps=["lacuna reale"]))
    assert r.missing_information == ["lacuna reale"]


def test_no_live_state_is_not_an_error():
    r = _build(CognitiveResponseEngine(knowledge_provider=lambda: (None, None)), "q?", "a",
               _structured([_kg_evidence("foglia")]))
    assert r.knowledge_state.status == "incomplete"

from __future__ import annotations

from core.cognitive_router import CognitiveRouter
from core.internal_thought_engine import InternalThoughtEngine


class _FakeView:
    def __init__(self, definition, facts):
        self.exists = True
        self.definition = definition
        self.known_facts = facts
        self.relations = []
        self.derived_knowledge = []
        self.code_examples = []
        self.examples = []
        self.reasonings = []
        self.procedures = []
        self.overall_confidence = 0.9
        self.consolidation = 100


class _FakeKG:
    def find_node(self, topic):
        return {"id": "x"}


class _FakeMemorySystem:
    def __init__(self, view):
        self._view = view

    def get(self, topic):
        return self._view


def _router_with(definition, facts):
    r = object.__new__(CognitiveRouter)
    r._kg = _FakeKG()
    r._semantic_memory = _FakeMemorySystem(_FakeView(definition, facts))
    return r


def test_graph_concept_answer_drops_definition_subsumed_facts():
    definition = (
        "Python è un linguaggio di programmazione di alto livello, interpretato "
        "e orientato agli oggetti, ampiamente utilizzato per calcolo scientifico, "
        "analisi dati, machine learning e automazione."
    )
    facts = [
        {"content": "Python è un linguaggio di programmazione ampiamente utilizzato"},
        {"content": "Python è un linguaggio interpretato, eseguito da un interprete e non compilato"},
        {"content": "Python è un linguaggio di programmazione orientato agli oggetti"},
        {"content": "Python è ampiamente usato nel calcolo scientifico e nell'analisi dei dati"},
        {"content": "Python è ampiamente usato nel machine learning"},
        {"content": "Python dispone di un modulo di test integrato e mai usato altrove nel progetto"},
    ]
    r = _router_with(definition, facts)
    result = r._graph_concept_answer("python")
    assert result is not None
    intro, conf, doubt = result
    body = intro.lower()
    # Subsumed (token-overlap >= 0.75) facts must be dropped:
    assert "ampiamente utilizzato" in definition.lower()
    assert body.count("ampia") <= 1 + 1  # definition has "ampiamente utilizzato", subsumed facts dropped
    # The non-subsumed fact must be preserved (it adds a real distinct detail):
    assert "modulo di test integrato" in body
    assert body.count("orientato agli oggetti") <= 1
    assert body.count("machine learning") <= 1


def test_thought_engine_dedupes_identical_content():
    """Identical content is emitted once, not once per generation.

    Uses the knowledge-gap branch: the error-rate branch was removed on
    purpose (a moving average is a measurement, not a hypothesis — see
    ``generate_thoughts``), so driving the dedupe assertion through it would
    have re-tested a producer that no longer exists.
    """
    def _generate():
        eng = InternalThoughtEngine(memory=None)
        eng.generate_thoughts(
            curiosity_score=0.5,
            knowledge_gaps=["missing source for Python"],
            avg_confidence=0.9,
            error_rate=0.57,
            neuron_count=100,
        )
        eng._last_generation = 0.0
        eng.generate_thoughts(
            curiosity_score=0.5,
            knowledge_gaps=["missing source for Python"],
            avg_confidence=0.9,
            error_rate=0.57,
            neuron_count=100,
        )
        return eng

    eng = _generate()
    gap_thoughts = [
        t for t in eng.thoughts
        if t.content.startswith("Knowledge gap identified:")
    ]
    assert len(gap_thoughts) == 1
    assert len(eng.thoughts) == 1


def test_thought_engine_never_emits_the_error_rate_measurement():
    """The error rate is a measurement of recent strategies and is rendered on
    its own axis. Emitting it as a Thought made a moving average accumulate as
    one permanent insight per ``:.2f`` value."""
    eng = InternalThoughtEngine(memory=None)
    for value in (0.31, 0.34, 0.42):
        eng._last_generation = 0.0
        eng.generate_thoughts(
            curiosity_score=0.5,
            knowledge_gaps=[],
            avg_confidence=0.9,
            error_rate=value,
            neuron_count=100,
        )

    assert [t for t in eng.thoughts if "Error rate" in t.content] == []
    assert [t for t in eng.thoughts if t.category == "self_evaluation"] == []

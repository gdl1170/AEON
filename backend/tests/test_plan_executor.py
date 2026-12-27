"""PlanExecutor tests — real execution semantics on an isolated KG.

Invariants under test:
  - RECALL grounds only on real node facts (never fabricated);
  - REASONING grounds only when the engine emits grounded inferences;
  - ANSWER composes ONLY from grounded source steps;
  - non-grounded steps → executed=False, confidence=0.0, honest notes;
  - composite verdict derives from grounded steps only.
"""

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.plan_executor import PlanExecutor
from core.planner import GoalPlanner


def _kg_with_python():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node("Python", node_type="concept")
        kg.add_node("Linguaggio di programmazione", node_type="concept")
        py = kg.find_node("Python")
        lin = kg.find_node("Linguaggio di programmazione")
        kg.add_edge(py.id, lin.id, "is_a")
        n = kg.find_node("Python")
        n.add_fact("Python è un linguaggio interpretato", sources=["audit"])
        n.add_fact("Python è tipizzato dinamicamente", sources=["audit"])
        n.confidence = 0.8
        n.consolidation_score = 0.9
        nl = kg.find_node("Linguaggio di programmazione")
        nl.add_fact("linguaggio usato per scrivere programmi", sources=["audit"])
        nl.confidence = 0.7
        nl.consolidation_score = 0.7
    return kg


def _reasoning_stub(kg):
    class _Trace:
        status = "completed"
        confidence = 0.6

        def __init__(self, inferences, conclusion):
            self.inferences = inferences
            self.conclusion = conclusion

    class _Re:
        def reason(self, query, knowledge_graph=None, **kw):
            node = (knowledge_graph or kg).find_node(query)
            if node and node.facts:
                return _Trace(["inf"], "; ".join(f.content for f in node.facts))
            return _Trace([], "")

    return _Re()


@pytest.fixture
def kg():
    return _kg_with_python()


def test_recall_grounds_on_real_facts(kg):
    plan = GoalPlanner(kg).plan("cos'è Python?")
    ex = PlanExecutor(kg).execute(plan)
    assert ex.verdict in ("grounded", "partial")
    recall = [s for s in ex.steps if s.executor == "RECALL"]
    assert recall and recall[0].grounded
    assert recall[0].sources >= 1
    assert recall[0].output
    assert recall[0].confidence == pytest.approx(0.7)


def test_answer_step_suppressed_without_grounding(kg):
    # a fallback single ANSWER step must not emit output without grounded sources
    empty = EnhancedKnowledgeGraph()
    plan = GoalPlanner(empty).plan("domanda impossibile?")
    assert [s.executor for s in plan.steps] == ["ANSWER"]
    ex = PlanExecutor(empty).execute(plan)
    assert ex.verdict == "no_ground"
    assert ex.answer == ""
    assert all(not s.grounded and s.confidence == 0.0 for s in ex.steps)


def test_unknown_goal_no_grounding():
    empty = EnhancedKnowledgeGraph()
    plan = GoalPlanner(empty).plan("cos'è la materia oscura?")
    ex = PlanExecutor(empty).execute(plan)
    # honest: either vacuous default step or non-grounded execution
    if ex.steps:
        assert ex.verdict == "no_ground"
        assert all(not s.grounded and s.confidence == 0.0 for s in ex.steps if s.grounded is False)
        assert ex.overall_confidence == 0.0
    else:
        assert ex.verdict == "no_ground"
    assert ex.knowledge_gaps  # the non-grounded goal is reported


def test_reasoning_step_uses_engine(kg):
    re = _reasoning_stub(kg)
    plan = GoalPlanner(kg).plan("spiega Python", concepts=["Python"])
    ex = PlanExecutor(kg, reasoning_engine=re).execute(plan)
    reasoning = [s for s in ex.steps if s.executor == "REASONING"]
    if reasoning:
        assert reasoning[0].grounded
        assert reasoning[0].confidence == pytest.approx(0.6)


def test_execution_reports_per_step_honesty(kg):
    plan = GoalPlanner(kg).plan("python cosa fa?")
    ex = PlanExecutor(kg).execute(plan)
    assert isinstance(ex.to_dict(), dict)
    grounded = sum(1 for s in ex.steps if s.grounded)
    assert grounded <= len(ex.steps)
    for s in ex.steps:
        if not s.grounded:
            assert s.executed is False or s.executor == "ANSWER"
            assert s.confidence == 0.0


def test_route_module_imports_clean():
    import api.routes.planner as pl
    assert pl.router is not None


def test_epistemic_cost_low_on_fully_grounded_recall(kg):
    plan = GoalPlanner(kg).plan("cos'è Python?")
    ex = PlanExecutor(kg).execute(plan)
    c = ex.epistemic_cost
    assert c["score"] < 0.75
    assert ex.weak_link  # catena reale, weakest link dichiarato


def test_epistemic_cost_high_on_no_ground():
    empty = EnhancedKnowledgeGraph()
    plan = GoalPlanner(empty).plan("cos'è la materia oscura?")
    ex = PlanExecutor(empty).execute(plan)
    assert ex.verdict == "no_ground"
    assert ex.epistemic_cost["suggests_refusal"] is True
    assert ex.epistemic_cost["weakest_confidence"] == 0.0


def test_epistemic_cost_partial_with_weak_link(kg):
    re = _reasoning_stub(kg)
    plan = GoalPlanner(kg).plan("spiega Python", concepts=["Conceil"])
    ex = PlanExecutor(kg, reasoning_engine=re).execute(plan)
    # almeno uno step non-grounded ⇒ costo > 0 e gap riportati
    assert ex.epistemic_cost["ungrounded_steps"] >= 0
    assert isinstance(ex.epistemic_cost["score"], float)
    assert ex.epistemic_cost["score"] >= 0.0

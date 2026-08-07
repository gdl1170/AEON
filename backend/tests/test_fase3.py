from __future__ import annotations

import time
import numpy as np
from core.knowledge_validation import KnowledgeValidationEngine
from core.evolutionary_memory import EvolutionaryMemory
from core.time_engine import TimeEngine
from core.experience_engine import ExperienceEngine
from core.stability_engine import StabilityEngine
from core.maturity_engine import MaturityEngine
from core.truth_engine import TruthEngine
from core.coherence_engine import CoherenceEngine
from models.state import KnowledgeStatus


def test_knowledge_validation_register():
    mem = EvolutionaryMemory()
    kv = KnowledgeValidationEngine(mem)
    nid = kv.register_knowledge("test_1", "The sky is blue", "observation", 0.5, np.zeros(64))
    assert nid == "test_1"
    assert kv.knowledge_nodes["test_1"].status == KnowledgeStatus.OBSERVATION


def test_knowledge_validation_validate():
    mem = EvolutionaryMemory()
    kv = KnowledgeValidationEngine(mem)
    kv.register_knowledge("test_1", "test knowledge", "source", 0.5, np.zeros(64))
    status = kv.validate("test_1", "new evidence", supports=True, source_confidence=0.8)
    assert status is not None


def test_knowledge_validation_get_state():
    mem = EvolutionaryMemory()
    kv = KnowledgeValidationEngine(mem)
    state = kv.get_state()
    assert "total_nodes" in state
    assert state["total_nodes"] == 0


def test_time_engine():
    te = TimeEngine()
    td = te.register("item_1", decay_lambda=0.01)
    assert td.decay_lambda == 0.01
    te.access("item_1")
    val = te.get_value("item_1")
    assert 0.0 < val <= 1.0
    state = te.get_state()
    assert state["total_tracked"] == 1


def test_time_engine_decay():
    te = TimeEngine()
    te.register("item_1")
    te.register("item_2")
    result = te.decay_knowledge(["item_1", "item_2"], {"item_1": 1.0, "item_2": 0.8})
    assert "item_1" in result
    assert "item_2" in result


def test_experience_engine():
    mem = EvolutionaryMemory()
    ee = ExperienceEngine(mem)
    eid = ee.record_experience("test event", "test context", "test decision", "success", 0.8)
    assert eid != ""
    state = ee.get_state()
    assert state["total_experiences"] == 1


def test_experience_engine_retrieve():
    mem = EvolutionaryMemory()
    ee = ExperienceEngine(mem)
    ee.record_experience("meeting", "work", "accept", "good", 0.9)
    results = ee.retrieve_similar("meeting at work", top_k=5)
    assert len(results) >= 1


def test_stability_engine():
    se = StabilityEngine()
    stab = se.compute_stability(identity_stability=0.8, history_length=50,
                                 progression_composite=0.6)
    assert 0.0 <= stab <= 1.0
    se.record_change("test", "test change", 0.3)
    assert se.stability.recent_changes == 1
    state = se.get_state()
    assert "stability" in state


def test_stability_evaluate_change():
    se = StabilityEngine()
    result = se.evaluate_change(benefit=0.5, cost=0.1, risk=0.1)
    assert "accepted" in result
    assert "net_benefit" in result


def test_maturity_engine():
    me = MaturityEngine()
    score = me.compute_maturity(knowledge_count=50, experience_count=20,
                                 autonomy_level=0.6, stability=0.8,
                                 reflection_cycles=10, progression_composite=0.5)
    assert 0.0 <= score <= 1.0
    assert me.can_transition_to("assisted")
    state = me.get_state()
    assert "maturity_score" in state


def test_maturity_engine_growth():
    me = MaturityEngine()
    me.compute_maturity(50, 20, 0.6, 0.8, 10, 0.5)
    me.compute_maturity(60, 25, 0.7, 0.8, 12, 0.6)
    rate = me.get_growth_rate()
    # Rate could be negative or positive
    assert isinstance(rate, float)


def test_truth_engine():
    te = TruthEngine()
    te.register_statement("stmt_1", 0.5)
    result = te.add_evidence("stmt_1", "supporting evidence", supports=True)
    assert result["probability"] > 0.5
    truth = te.get_truth("stmt_1")
    assert truth is not None
    assert truth["confirmations"] > 0


def test_truth_engine_uncertainty():
    te = TruthEngine()
    te.register_statement("stmt_1", 0.5)
    assert te.resolve_uncertainty("stmt_1") == "uncertain"
    for _ in range(20):
        te.add_evidence("stmt_1", "evidence", supports=True)
    assert te.resolve_uncertainty("stmt_1") in ("confirmed", "likely")


def test_truth_engine_compare():
    te = TruthEngine()
    te.register_statement("a", 0.8)
    te.register_statement("b", 0.3)
    cmp = te.compare_statements("a", "b")
    assert "prob_a" in cmp
    assert cmp["prob_a"] > cmp["prob_b"]


def test_coherence_engine():
    ce = CoherenceEngine()
    score = ce.compute_coherence(knowledge_consistency=0.8,
                                  identity_stability=0.9,
                                  contradictions_unresolved=1,
                                  recent_decisions=[{"score": 0.6}, {"score": 0.7}])
    assert 0.0 <= score <= 1.0
    state = ce.get_state()
    assert "coherence" in state


def test_coherence_engine_impact():
    ce = CoherenceEngine()
    ce.compute_coherence(0.8, 0.9, 0, [{"score": 0.6}])
    impact = ce.get_coherence_impact(current_autonomy=0.6, current_progression=0.5)
    assert "effective_autonomy" in impact
    assert "effective_progression" in impact


def test_truth_engine_set_statement():
    te = TruthEngine()
    te.set_statement("test", 0.75, ["evidence1", "evidence2"])
    assert te.statements["test"].probability == 0.75
    assert te.statements["test"].confirmations > 0


def test_stability_engine_decay():
    se = StabilityEngine()
    se.stability.recent_changes = 5
    se.decay_recent_changes(decay_rate=1)
    assert se.stability.recent_changes == 4


def test_maturity_engine_phase_req():
    me = MaturityEngine()
    assert me.get_phase_requirement("formation") == 0.0
    assert me.get_phase_requirement("reflective") == 0.75

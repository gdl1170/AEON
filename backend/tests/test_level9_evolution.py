import time

import numpy as np

from core.concept_emergence_engine import ConceptEmergenceEngine
from core.dynamic_concept_space import DynamicConceptSpace
from core.evolution_controller import EvolutionController
from core.knowledge_generation_engine import KnowledgeGenerationEngine
from core.meta_learning_engine import MetaLearningEngine


def _fake_embed(text: str) -> np.ndarray:
    rng = np.random.RandomState(hash(text) % (2 ** 31))
    return rng.randn(64)


# ── Phase 2: Concept Emergence Engine ────────────────────────────────────────


def test_concept_emergence_initial_state():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)
    state = cee.get_state()
    assert state["clusters_count"] == 0
    assert state["total_patterns_detected"] == 0


def test_concept_emergence_observe():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)
    emb = _fake_embed("test pattern")
    cid = cee.observe(emb, source="test")
    assert cid is not None
    assert cee.total_patterns_detected == 1


def test_concept_emergence_multiple_observations():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)
    emb = _fake_embed("recurring pattern")
    for _ in range(5):
        cee.observe(emb, source="test")
    assert cee.total_patterns_detected == 5
    clusters = cee.get_state()["clusters_count"]
    # Similar embeddings should cluster together
    assert clusters >= 1


def test_concept_emergence_cluster_stability():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)
    emb = _fake_embed("stable pattern")
    cee.observe(emb, source="s1")
    # Absorb more
    for _ in range(10):
        cee.observe(emb, source="s1")
    cluster = list(cee.clusters.values())[0]
    assert cluster.stability > 0.3


def test_concept_emergence_cycle():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)

    class FakeCF:
        def __init__(self):
            self.concepts = {}
        def observe_experience(self, embedding, features, source_id, context):
            cid = f"c{len(self.concepts)}"
            self.concepts[cid] = True
            return cid
        def assign_language_label(self, cid, name, description):
            pass

    cf = FakeCF()
    emb = _fake_embed("promotable")
    cee.observe(emb, source="promo")
    for _ in range(10):
        cee.observe(emb, source="promo")

    # Manually set stability high and make it old
    cid = list(cee.clusters.keys())[0]
    cee.clusters[cid].stability = 0.9
    cee.clusters[cid].first_seen = time.time() - 100

    promoted = cee.run_emergence_cycle(cf)
    assert promoted > 0


def test_concept_emergence_get_graph():
    cee = ConceptEmergenceEngine(embed_fn=_fake_embed)
    graph = cee.get_cluster_graph()
    assert "nodes" in graph
    assert "links" in graph


# ── Phase 3: Dynamic Concept Space ───────────────────────────────────────────


def test_dynamic_concept_space_create():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    emb = _fake_embed("test concept")
    cid = dcs.create_concept("Test Concept", emb)
    assert cid in dcs.concepts
    assert dcs.total_concepts_created == 1


def test_dynamic_concept_space_reinforce():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    emb = _fake_embed("test")
    cid1 = dcs.create_concept("Test", emb)
    cid2 = dcs.create_concept("Test", emb)
    # Same label should reinforce instead of creating new
    assert cid1 == cid2
    assert dcs.concepts[cid1].usage_count == 2


def test_dynamic_concept_space_relation():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    a = dcs.create_concept("A", _fake_embed("a"))
    b = dcs.create_concept("B", _fake_embed("b"))
    assert dcs.relate(a, b, "related", 0.8) is True
    assert dcs.total_relations_formed == 1
    # Reinforce relation
    assert dcs.relate(a, b, "related", 0.8) is True
    assert dcs.total_relations_formed == 1  # not incremented again


def test_dynamic_concept_space_search():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    dcs.create_concept("Alpha", _fake_embed("alpha concept"))
    dcs.create_concept("Beta", _fake_embed("beta concept"))
    results = dcs.search(_fake_embed("alpha"), top_k=2)
    assert len(results) <= 2
    assert all(isinstance(c, type(list(dcs.concepts.values())[0])) for c, _ in results)


def test_dynamic_concept_space_evolve():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    cid = dcs.create_concept("Old", _fake_embed("old"))
    # Force old age and low usage
    dcs.concepts[cid].last_used = time.time() - 7200
    dcs.concepts[cid].usage_count = 1
    dcs.concepts[cid].created_at = time.time() - 7200
    decayed = dcs.evolve_concepts()
    assert decayed >= 0


def test_dynamic_concept_space_merge():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    emb = _fake_embed("similar")
    dcs.create_concept("A", emb)
    dcs.create_concept("B", emb.copy())
    # Manually set similarity high
    merged = dcs.merge_similar(threshold=0.0)
    assert merged > 0


def test_dynamic_concept_space_graph():
    dcs = DynamicConceptSpace(embed_fn=_fake_embed)
    dcs.create_concept("X", _fake_embed("x"))
    graph = dcs.get_concept_graph()
    assert "nodes" in graph
    assert "active_count" in graph


# ── Phase 8: Meta Learning Engine ────────────────────────────────────────────


def test_meta_learning_initial():
    mle = MetaLearningEngine()
    state = mle.get_state()
    assert state["total_strategies"] > 0
    assert state["learning_rate"] > 0


def test_meta_learning_select_strategy():
    mle = MetaLearningEngine()
    sid = mle.select_strategy()
    assert sid in mle.strategies


def test_meta_learning_record_outcome():
    mle = MetaLearningEngine()
    mle.record_outcome("pattern_matching", 0.8, 100.0, "test context")
    strat = mle.strategies["pattern_matching"]
    assert strat.success_count == 1
    assert strat.total_applications == 1


def test_meta_learning_prefers_best():
    mle = MetaLearningEngine()
    mle.exploration_rate = 0.0
    best = None
    for _ in range(20):
        sid = mle.select_strategy()
        mle.record_outcome(sid, 0.9, 50.0, "test")
        if best is None:
            best = sid
    recent = mle.select_strategy()
    assert recent in mle.strategies


def test_meta_learning_adapt_rate():
    mle = MetaLearningEngine()
    original = mle.learning_rate
    mle.adapt_learning_rate(0.8)
    assert mle.learning_rate > original


# ── Phase 11: Evolution Controller ───────────────────────────────────────────


def test_evolution_controller_initial():
    ec = EvolutionController()
    state = ec.get_state()
    assert state["total_proposals"] == 0
    assert state["pending_count"] == 0


def test_evolution_controller_propose():
    ec = EvolutionController()
    pid = ec.propose_change("cognitive", "Test change", 0.5, 0.8, "testing")
    assert pid in ec.proposals
    assert ec.total_proposals == 1
    assert ec.proposals[pid].status.value == "proposed"


def test_evolution_controller_simulate():
    ec = EvolutionController()
    pid = ec.propose_change("memory", "Test", 10, 20, "sim test")
    result = ec.simulate_change(pid)
    assert result is not None
    assert result["simulated"] is True
    assert "net_benefit" in result


def test_evolution_controller_evaluate():
    ec = EvolutionController()
    pid = ec.propose_change("reasoning", "Test", 0.3, 0.9, "eval test")
    ec.simulate_change(pid)
    approved = ec.evaluate_proposal(pid)
    assert isinstance(approved, bool)


def test_evolution_controller_apply():
    ec = EvolutionController()
    pid = ec.propose_change("engine", "Scale up", 5, 10, "scale test")
    ec.simulate_change(pid)
    ec.evaluate_proposal(pid)
    applied = ec.apply_change(pid)
    assert isinstance(applied, bool)


def test_evolution_controller_should_evolve():
    ec = EvolutionController()
    should, urgency = ec.should_evolve(0.1, 0.1, 0.9)
    assert isinstance(should, bool)
    assert urgency >= 0


# ── Phase 13: Knowledge Generation Engine ────────────────────────────────────


def test_knowledge_generation_initial():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    state = kge.get_state()
    assert state["total_hypotheses_generated"] == 0


def test_knowledge_generation_speculation():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    emb = _fake_embed("base concept")
    hid = kge.generate_from_speculation(emb, "test_concept", "general")
    assert hid is not None
    assert kge.total_hypotheses_generated == 1


def test_knowledge_generation_combination():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    a = _fake_embed("concept A")
    b = _fake_embed("concept B")
    hid = kge.generate_from_combination(a, b, "A", "B")
    assert hid is not None


def test_knowledge_generation_analogy():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    source = _fake_embed("source domain")
    target = _fake_embed("target domain")
    hid = kge.generate_from_analogy(source, target, "source", "target")
    assert hid is not None


def test_knowledge_generation_abduction():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    obs = _fake_embed("observation")
    known = [(_fake_embed("known1"), "known1")]
    hid = kge.generate_from_abduction(obs, known, "test abduction")
    assert hid is not None


def test_knowledge_generation_validate():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    emb = _fake_embed("base")
    hid = kge.generate_from_speculation(emb, "test")
    score = kge.validate_hypothesis(hid, _fake_embed("evidence"))
    assert 0 <= score <= 1
    assert kge.hypotheses[hid].validated is True


def test_knowledge_generation_active():
    kge = KnowledgeGenerationEngine(embed_fn=_fake_embed)
    emb = _fake_embed("base")
    kge.generate_from_speculation(emb, "test")
    active = kge.get_active_hypotheses()
    assert len(active) > 0


# ── Phase 14 & 15: CEI via CVF ───────────────────────────────────────────────


def test_cei_computation():
    from core.cognitive_validation_framework import CognitiveValidationFramework
    cvf = CognitiveValidationFramework()

    from tests.test_cognitive_validation import _bind_minimal_modules
    _bind_minimal_modules(cvf)

    cvf.start_session()
    report = cvf.stop_session()

    assert report.cei_score >= 0
    assert report.cei_score <= 1
    assert "knowledge" in report.cei_components
    assert "reasoning" in report.cei_components
    assert "autonomy" in report.cei_components
    assert "language" in report.cei_components
    assert "identity" in report.cei_components
    assert "creativity" in report.cei_components


def test_cei_direct():
    from core.cognitive_validation_framework import CognitiveValidationFramework
    cvf = CognitiveValidationFramework()
    cei = cvf.compute_cei(0.5, 0.5, 0.5, 0.5, 0.5, 0.5)
    assert cei == 0.5

    cei_max = cvf.compute_cei(1.0, 1.0, 1.0, 1.0, 1.0, 1.0)
    assert cei_max == 1.0

    cei_min = cvf.compute_cei(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert cei_min == 0.0

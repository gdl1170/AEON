import numpy as np

from core.collective_intelligence import CollectiveIntelligence
from core.concept_space_engine import ConceptSpaceEngine
from core.language_evolution_engine import LanguageEvolutionEngine
from core.neural_population_engine import NeuralPopulationEngine
from core.self_organization_engine import SelfOrganizationEngine
from models.cognitive_state import CognitiveState


def _fake_embed(text: str) -> np.ndarray:
    rng = np.random.RandomState(abs(hash(text)) % (2**31))
    return rng.randn(64)


def test_neural_population_initial_state():
    npe = NeuralPopulationEngine()
    state = npe.get_state()
    assert state["total_populations"] == 0
    assert state["total_formations"] == 0


def test_neural_population_create():
    npe = NeuralPopulationEngine()
    pid = npe.create_population(["n1", "n2", "n3"], label="test_pop", specialization="vision")
    assert pid is not None
    assert npe.get_state()["total_populations"] == 1
    assert npe.specializations.get("vision") == 1


def test_neural_population_no_create_single():
    npe = NeuralPopulationEngine()
    pid = npe.create_population(["n1"], label="single")
    assert pid is None


def test_neural_population_activate():
    npe = NeuralPopulationEngine()
    pid = npe.create_population(["n1", "n2"], label="pop1", specialization="general")
    npe.populations[pid].centroid = _fake_embed("test")
    vec = _fake_embed("test")
    act = npe.activate(pid, vec)
    assert isinstance(act, float)
    assert 0.0 <= act <= 1.0


def test_neural_population_activate_parallel():
    npe = NeuralPopulationEngine()
    for i in range(3):
        pid = npe.create_population([f"n{i*2}", f"n{i*2+1}"], label=f"pop{i}")
        npe.populations[pid].centroid = _fake_embed(f"concept{i}")
    results = npe.activate_parallel(_fake_embed("concept0"), threshold=0.0)
    assert len(results) > 0


def test_neural_population_compete():
    npe = NeuralPopulationEngine()
    for i in range(5):
        pid = npe.create_population([f"n{i*2}", f"n{i*2+1}"], label=f"pop{i}")
        npe.populations[pid].centroid = _fake_embed(f"concept{i}")
    winners = npe.compete(_fake_embed("concept2"), top_k=3)
    assert len(winners) <= 3


def test_neural_population_reinforce():
    npe = NeuralPopulationEngine()
    pid = npe.create_population(["n1", "n2"])
    npe.reinforce(pid, 0.1)
    assert npe.populations[pid].fitness > 0.5


def test_neural_population_prune():
    npe = NeuralPopulationEngine()
    pid = npe.create_population(["n1", "n2"])
    npe.populations[pid].fitness = 0.01
    npe.populations[pid].last_active = 0
    pruned = npe.prune(min_fitness=0.1, max_age=0)
    assert pruned >= 1


def test_neural_population_merge():
    npe = NeuralPopulationEngine()
    p1 = npe.create_population(["n1", "n2"], label="a")
    npe.populations[p1].centroid = np.ones(64)
    p2 = npe.create_population(["n3", "n4"], label="b")
    npe.populations[p2].centroid = np.ones(64)
    merged = npe.merge_similar(threshold=0.5)
    assert merged >= 1


def test_concept_space_engine_initial():
    cse = ConceptSpaceEngine()
    state = cse.get_state()
    assert state["total_concepts"] == 0


def test_concept_space_engine_create():
    cse = ConceptSpaceEngine()
    cid = cse.create_concept("AI", _fake_embed("AI"), abstraction=0.8)
    assert cid is not None
    assert cse.get_state()["total_concepts"] == 1


def test_concept_space_engine_relation():
    cse = ConceptSpaceEngine()
    a = cse.create_concept("A", _fake_embed("A"))
    b = cse.create_concept("B", _fake_embed("B"))
    assert cse.add_relation(a, b, "related")
    assert len(cse.concepts[a].relations["related"]) == 1


def test_concept_space_engine_search():
    cse = ConceptSpaceEngine()
    cse.create_concept("machine learning", _fake_embed("machine learning"))
    cse.create_concept("deep learning", _fake_embed("deep learning"))
    cse.create_concept("cooking", _fake_embed("cooking"))
    results = cse.search(_fake_embed("machine learning"), top_k=2)
    assert len(results) == 2


def test_concept_space_engine_reinforce():
    cse = ConceptSpaceEngine()
    cid = cse.create_concept("test", _fake_embed("test"))
    cse.reinforce(cid, 0.2)
    assert cse.concepts[cid].confidence > 0.5


def test_concept_space_engine_decay():
    cse = ConceptSpaceEngine()
    cid = cse.create_concept("old", _fake_embed("old"))
    cse.concepts[cid].last_updated = 0
    cse.concepts[cid].usage_count = 0
    decayed = cse.decay(rate=0.5, threshold=0.5)
    assert decayed >= 0


def test_concept_space_engine_merge():
    cse = ConceptSpaceEngine()
    cse.create_concept("a", np.ones(64) * 0.5)
    cse.create_concept("b", np.ones(64) * 0.5)
    merged = cse.merge_similar(threshold=0.5)
    assert merged >= 1


def test_concept_space_engine_graph():
    cse = ConceptSpaceEngine()
    a = cse.create_concept("A", _fake_embed("A"))
    b = cse.create_concept("B", _fake_embed("B"))
    cse.add_relation(a, b)
    g = cse.get_graph()
    assert len(g["nodes"]) == 2
    assert len(g["edges"]) >= 1


def test_language_evolution_initial():
    lee = LanguageEvolutionEngine()
    state = lee.get_state()
    assert state["total_symbols"] == 0


def test_language_evolution_link():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("AI", "cpt_1")
    assert lee.get_state()["total_symbols"] == 1


def test_language_evolution_find_symbol():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("AI", "cpt_1")
    assert lee.find_symbol("cpt_1") == "AI"


def test_language_evolution_find_concept():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("AI", "cpt_1")
    assert lee.find_concept("AI") == "cpt_1"


def test_language_evolution_drift():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("old", "cpt_1")
    lee.record_semantic_drift("cpt_1", "old", "new", 0.3)
    evos = lee.get_state()["recent_evolutions"]
    assert len(evos) >= 1
    assert evos[-1]["current_meaning"] == "new"


def test_language_evolution_disambiguate():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("bank", "cpt_finance")
    lee.link_concept_to_symbol("bank", "cpt_river")
    result = lee.disambiguate("bank", ["cpt_finance"])
    assert result == "cpt_finance"


def test_self_organization_initial():
    soe = SelfOrganizationEngine()
    state = soe.get_state()
    assert state["total_changes_proposed"] == 0


def test_self_organization_analyze():
    soe = SelfOrganizationEngine()
    metrics = {"neuron_utilization": 0.1, "concept_coherence": 0.2}
    reports = soe.analyze(metrics)
    assert len(reports) >= 2


def test_self_organization_propose():
    soe = SelfOrganizationEngine()
    from core.self_organization_engine import InefficiencyReport
    report = InefficiencyReport(area="concept", metric="coherence", value=0.2, threshold=0.4, severity=0.5)
    change = soe.propose_change(report)
    assert change.id is not None
    assert soe.get_state()["total_changes_proposed"] == 1


def test_self_organization_simulate():
    soe = SelfOrganizationEngine()
    report = soe.analyze({"neuron_utilization": 0.1})[0]
    change = soe.propose_change(report)
    result = soe.simulate_change(change.id)
    assert result is not None
    assert -1.0 <= result <= 1.0


def test_self_organization_evaluate():
    soe = SelfOrganizationEngine()
    report = soe.analyze({"neuron_utilization": 0.1})[0]
    change = soe.propose_change(report)
    eval_result = soe.evaluate_change(change.id)
    assert "score" in eval_result
    assert "applicable" in eval_result


def test_self_organization_apply():
    np.random.seed(0)
    soe = SelfOrganizationEngine()
    report = soe.analyze({"neuron_utilization": 0.1})[0]
    change = soe.propose_change(report)
    soe.simulate_change(change.id)
    soe.evaluate_change(change.id)
    assert soe.apply_change(change.id)
    assert soe.get_state()["total_changes_applied"] == 1


def test_self_organization_revert():
    soe = SelfOrganizationEngine()
    report = soe.analyze({"neuron_utilization": 0.1})[0]
    change = soe.propose_change(report)
    soe.simulate_change(change.id)
    soe.evaluate_change(change.id)
    soe.apply_change(change.id)
    assert soe.revert_change(change.id)
    assert soe.get_state()["total_changes_reverted"] == 1


def test_collective_intelligence_initial():
    ci = CollectiveIntelligence()
    state = ci.get_state()
    assert state["total_entities"] == 0


def test_collective_intelligence_register():
    ci = CollectiveIntelligence()
    ci.register_entity("aeon_2", domains=["reasoning"])
    assert ci.get_state()["total_entities"] == 1


def test_collective_intelligence_share():
    ci = CollectiveIntelligence()
    contrib = ci.share_knowledge("AI is evolving", "general", 0.8)
    assert contrib.id is not None
    assert ci.get_state()["total_contributions"] == 1


def test_collective_intelligence_receive():
    ci = CollectiveIntelligence()
    cid = ci.receive_knowledge("aeon_2", "New knowledge", "science", 0.6)
    assert cid is not None
    assert ci.known_entities["aeon_2"].total_contributions == 1


def test_collective_intelligence_consensus():
    ci = CollectiveIntelligence()
    ci.receive_knowledge("aeon_1", "Truth", "philosophy", 0.9)
    ci.receive_knowledge("aeon_2", "Truth", "philosophy", 0.8)
    ci.receive_knowledge("aeon_3", "Truth", "philosophy", 0.7)
    consensus = ci.reach_consensus("philosophy", min_endorsements=2)
    assert len(consensus) >= 1


def test_collective_intelligence_reliability():
    ci = CollectiveIntelligence()
    ci.register_entity("aeon_X")
    rel = ci.compute_entity_reliability("aeon_X")
    assert 0 <= rel <= 1


def test_cognitive_state_initial():
    cs = CognitiveState()
    d = cs.to_dict()
    assert "timestamp" in d
    assert d["cei"] == 0.0


def test_cognitive_state_update():
    cs = CognitiveState()
    cs.update({
        "network": {"stability": 0.8},
        "memory": {"stability": 0.7},
        "cei": 0.75,
        "cei_components": {"knowledge": 0.8},
    })
    assert cs.network["stability"] == 0.8
    assert cs.cei == 0.75


def test_cognitive_state_composite_health():
    cs = CognitiveState()
    cs.update({
        "network": {"stability": 0.9},
        "memory": {"stability": 0.8},
        "concepts": {"stability": 0.7},
        "language": {"stability": 0.6},
        "identity": {"stability": 0.5},
        "autonomy": {"stability": 0.4},
    })
    health = cs.composite_health()
    assert 0 < health <= 1


def test_concept_space_engine_reset():
    cse = ConceptSpaceEngine()
    cse.create_concept("test", _fake_embed("test"))
    cse.reset()
    assert cse.get_state()["total_concepts"] == 0


def test_neural_population_reset():
    npe = NeuralPopulationEngine()
    npe.create_population(["a", "b"])
    npe.reset()
    assert npe.get_state()["total_populations"] == 0


def test_language_evolution_reset():
    lee = LanguageEvolutionEngine()
    lee.link_concept_to_symbol("x", "cpt")
    lee.reset()
    assert lee.get_state()["total_symbols"] == 0


def test_self_organization_reset():
    soe = SelfOrganizationEngine()
    soe.analyze({"neuron_utilization": 0.1})
    soe.reset()
    assert soe.get_state()["total_changes_proposed"] == 0


def test_collective_intelligence_reset():
    ci = CollectiveIntelligence()
    ci.register_entity("other")
    ci.reset()
    assert ci.get_state()["total_entities"] == 0


def test_evolution_convergence_full_cycle():
    npe = NeuralPopulationEngine()
    cse = ConceptSpaceEngine(embed_fn=_fake_embed)
    lee = LanguageEvolutionEngine()
    soe = SelfOrganizationEngine()
    ci = CollectiveIntelligence()
    cs = CognitiveState()

    pop_id = npe.create_population(["n1", "n2"], label="convergence", specialization="test")
    npe.populations[pop_id].centroid = _fake_embed("test")

    cid = cse.create_concept("evolution", _fake_embed("evolution"))
    lee.link_concept_to_symbol("evolution", cid)

    ci.share_knowledge("AEON converges", "evolution", 0.9)

    metrics = {
        "neuron_utilization": 0.5,
        "concept_coherence": 0.6,
        "memory_hit_rate": 0.7,
    }
    soe.analyze(metrics)

    cs.update({
        "network": npe.get_state(),
        "concepts": cse.get_state(),
        "language": lee.get_state(),
        "experience": ci.get_state(),
        "cei": 0.85,
        "cei_components": {"knowledge": 0.9, "reasoning": 0.8, "stability": 0.85},
    })

    assert cs.cei == 0.85
    assert cs.concepts["total_concepts"] == 1

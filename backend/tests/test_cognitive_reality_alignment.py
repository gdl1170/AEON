"""AEON Cognitive Reality Alignment — verify the cognitive runtime implements
the foundational cognitive model:

    esperienza -> concetto -> significato -> simbolo
    Pensiero != Linguaggio  (internal symbols are not language)
    evoluzione neurale reale (substrate, not response cache)
    self-training reale (delta di apprendimento osservabile)

Invarianti I-CRA-1..11 sono coperte da 15 test. Tutti i test guidano i
COMPONENTI REALI esposti dallo state manager (nessun mock, nessuna API
generativa esterna).
"""

import json
import os
import time

import numpy as np
import pytest

from core.concept_space import ConceptSpace
from core.state_manager import get_state
from models.neuron import Neuron


@pytest.fixture(scope="module")
def sm():
    return get_state()


@pytest.fixture
def engine(sm):
    return sm.engine


@pytest.fixture
def memory(sm):
    return sm.memory


# ── I-CRA-1 (TEST_01): esperienza -> concetto ─────────────────────────

def test_01_experience_to_concept(sm, engine):
    sle = sm.semantic_language_engine
    text = "il concetto zorbionfio rappresenta una entita astratta"
    emb = engine.embed_text(text)
    res = sle.understand_sentence(text, emb, language="it")
    assert res["words_found"] >= 1, "sentence must be processed word by word"
    node = sm.concept_space.find_concept("zorbionfio", language="it")
    assert node is not None, "experience must map to a concept in concept_space"
    assert node.language_symbols.get("it") == "zorbionfio"
    assert node.vector and len(node.vector) > 0, "concept must carry a position vector"


# ── I-CRA-2 (TEST_02): concetti collegati da relazioni ────────────────

def test_02_concept_relations(sm, engine):
    cs = sm.concept_space
    a = cs.create_concept("entita_alpha", vector=engine.embed_text("entita alpha"),
                          language="it", symbol="entita_alpha")
    b = cs.create_concept("entita_beta", vector=engine.embed_text("entita beta"),
                          language="it", symbol="entita_beta")
    before = len(cs.relations)
    cs.relate(a, b, relation_type="is_related_to", weight=0.8, reason="test_02")
    assert len(cs.relations) == before + 1, "relation must be recorded in K=(C,R)"
    rel = cs.relations[-1]
    assert rel["source"] == a and rel["target"] == b
    assert rel["type"] == "is_related_to" and rel["weight"] == 0.8
    assert any(r["target"] == b for r in cs.concepts[a].relations)
    assert any(r["target"] == a for r in cs.concepts[b].relations)


# ── I-CRA-3 (TEST_03): esperienza persistita in memoria ───────────────

def test_03_experience_to_memory(sm, engine, memory):
    ctrl = sm.learning_controller
    before = len(memory.get_all())
    content = "il motore termico converte calore in lavoro meccanico"
    item = ctrl.process_experience(
        content,
        engine.embed_text(content),
        source="test_03", source_quality=0.8,
    )
    assert item is not None, "valid experience must be stored"
    assert len(memory.get_all()) > before, "memory must grow with the experience"
    states = {getattr(i, "knowledge_state", "observation") for i in memory.get_all()}
    assert states.intersection({"observation", "hypothesis", "validated"})


# ── I-CRA-4 (TEST_04): retriieval per concetto ────────────────────────

def test_04_concept_retrieval(sm, engine):
    cs = sm.concept_space
    emb = engine.embed_text("ricerca concetto di gravita")
    cid = cs.create_concept("gravita", vector=emb, language="it", symbol="gravita")
    results = cs.search(emb, top_k=5)
    assert results, "search must return results"
    top = results[0][0]
    assert top.id == cid or top.label.lower() == "gravita"


# ── I-CRA-5 (TEST_05): simboli interni (Pensiero != Linguaggio) ───────

def test_05_internal_symbols(sm, engine):
    cs = sm.concept_space
    cid = cs.create_concept("esperienza_marcatore",
                            vector=engine.embed_text("esperienza marcatore"))
    sym = cs.create_internal_symbol(cid)
    assert sym is not None and sym.startswith("AEON:")
    assert cs.find_concept(sym) is not None, "internal symbol must resolve to the concept"
    assert cs.state.internal_symbols_count >= 1


# ── I-CRA-6 (TEST_06): evoluzione neurale reale ───────────────────────

def test_06_neural_evolution_real(engine):
    np.random.seed(7)
    anchor = Neuron.create(engine.n_dims)
    engine.neurons[anchor.id] = anchor
    before_ids = set(engine.neurons.keys())
    emb = engine.embed_text("evoluzione neurale reale del substrato")
    evolved = engine.learn_from_experience(emb, error=0.8, doubt=0.2)
    assert evolved is True, "high error must trigger real neural evolution"
    new_ids = set(engine.neurons.keys()) - before_ids
    assert len(new_ids) == 1, "exactly one new neuron must be created"
    neuron = engine.neurons[next(iter(new_ids))]
    sim = float(np.dot(neuron.internal_state, emb) / (
        np.linalg.norm(neuron.internal_state) * np.linalg.norm(emb) + 1e-8
    ))
    assert sim > 0.5, "new neuron must encode the experience (real substrate change)"
    assert len(neuron.connections) >= 1, "new neuron must link into the existing substrate"
    assert any(s["reason"].startswith("new_neuron_") for s in engine.evolution_history)


# ── I-CRA-7 (TEST_07): plasticita neurale ─────────────────────────────

def test_07_neural_plasticity(engine):
    n = Neuron.create(engine.n_dims, specialization="general")
    assert n.processing_type == "general", "processing_type default must be 'general'"
    n2 = Neuron.create(engine.n_dims, specialization="reasoning")
    n2.processing_type = "concept"
    assert n2.processing_type == "concept"
    valid_specializations = {"general", "memory", "language", "reasoning",
                             "attention", "simulation", "concept", "self"}
    v = np.random.randn(engine.n_dims) * 0.1
    n.activate(v)
    n.local_learn(v, error=0.6, reward=0.2)
    n.update_specialization()
    assert n.specialization_profile, "specialization profile must be populated"
    assert n.specialization in valid_specializations
    assert n.processing_type == "general", "processing_type must survive activation"


# ── I-CRA-8 (TEST_08): pruning parametrizzato e surrogate deterministico

def test_08_pruning_parametrized(engine):
    engine.neurons.clear()
    np.random.seed(11)
    old_time = time.time() - 1000.0
    for _ in range(4):
        n = Neuron.create(engine.n_dims)
        n.creation_time = old_time
        n.last_activation = 0.0
        engine.neurons[n.id] = n
    for _ in range(2):
        fresh = Neuron.create(engine.n_dims)
        engine.neurons[fresh.id] = fresh
    assert len(engine.neurons) == 6

    removed = engine.prune_weak_neurons(threshold=0.02, min_age=30.0, minimum_neurons=2)
    assert removed == 4, f"expected 4 pruned, got {removed}"
    assert len(engine.neurons) == 2, "minimum_neurons floor must be respected"

    survivors = list(engine.neurons.values())
    a, b = survivors[0], survivors[1]
    assert any(c.target_id == b.id for c in a.connections), "deterministic surrogate link a->b"
    assert any(c.target_id == a.id for c in b.connections), "deterministic surrogate link b->a"
    assert any(s["reason"] == "pruned_4_neurons" for s in engine.evolution_history)


# ── I-CRA-9 (TEST_09): formula meta di decisione ──────────────────────

def test_09_meta_decision_formula(sm):
    meta = sm.meta
    error, doubt, stress, perf, budget = 0.5, 0.4, 0.3, 0.7, 0.8
    meta.last_change = 0.0  # no cooldown inhibition
    change = meta.compute_change(error, doubt, stress, perf, budget)
    expected = (error * 0.3 + doubt * 0.2 + stress * 0.2 +
                (1.0 - perf) * 0.2 + (1.0 - budget) * 0.1)
    assert change == pytest.approx(expected, abs=1e-6)
    decision = meta.decide_change(error, doubt, stress, perf, budget)
    assert "should_change" in decision
    assert "magnitude" in decision and "budget_allocation" in decision


# ── I-CRA-10 (TEST_10): self-training reale ───────────────────────────

def test_10_self_training_real(sm):
    from api.routes.evolution import TrainingTrace, _execute_self_train_question
    trace = _execute_self_train_question("Tell me about cognitive science")
    assert isinstance(trace, TrainingTrace)
    assert trace.question and trace.topic
    assert trace.answer, "self-training must produce an answer"
    assert 0.0 <= trace.confidence <= 1.0
    assert trace.verdict in ("certain", "probable", "doubtful", "needs_verification")
    assert trace.learning_decision in ("change", "no_change")
    assert trace.neurons_created >= 0 and trace.neurons_removed >= 0
    assert trace.connections >= 0
    assert trace.concepts == len(sm.concept_space.concepts)
    assert trace.timestamp > 0
    assert trace.persisted is False
    d = trace.to_dict()
    assert d["topic"] == trace.topic
    assert "identity_delta" in d and "linguistic_mappings" in d


# ── I-CRA-11 (TEST_11): identita con modulazione sigma ────────────────

def test_11_identity_sigma_modulation(sm):
    idm = sm.identity
    before = len(idm.history)
    np.random.seed(3)
    exp = np.random.randn(32) * 0.1
    delta = idm.update(exp, error=0.2, change_rate=0.2, sigma=0.5)
    assert len(idm.history) == before + 1
    entry = idm.history[-1]
    assert entry["sigma"] == 0.5
    assert entry["identity_delta"] == pytest.approx(delta, abs=1e-9)
    assert delta >= 0.0
    max_mu = min(idm.max_mutation_rate, idm.critical_mutation_rate)
    assert idm.mutation_rate <= entry["mutation_rate"] <= max_mu + 1e-12
    assert entry["mutation_rate"] > idm.mutation_rate, "sigma must raise mutation above baseline"
    assert idm.stability == pytest.approx(1.0 - entry["mutation_rate"], abs=1e-12)


# ── (TEST_12): round-trip serialize/restore di ConceptSpace ──────────

def test_12_concept_space_roundtrip(engine):
    cs = ConceptSpace(embed_fn=engine.embed_text)
    a = cs.create_concept("memoria_persistente",
                          vector=engine.embed_text("concetto di memoria persistente"),
                          language="it", symbol="memoria")
    b = cs.create_concept("oblio", vector=engine.embed_text("oblio"),
                          language="it", symbol="oblio")
    cs.relate(a, b, relation_type="contrasts", weight=0.7, reason="roundtrip")
    sym = cs.create_internal_symbol(a)
    assert sym is not None

    data = cs.serialize()
    assert "concepts" in data and "relations" in data and "state" in data

    cs2 = ConceptSpace(embed_fn=engine.embed_text)
    cs2.restore(data)
    assert set(cs2.concepts.keys()) == set(cs.concepts.keys())
    assert cs2.find_concept("memoria_persistente").label == "memoria_persistente"
    assert len(cs2.relations) == 1 and cs2.relations[0]["type"] == "contrasts"
    assert cs2.concepts[a].internal_symbol == sym
    assert cs2.concepts[a].language_symbols.get("it") == "memoria"


# ── (TEST_13): persistenza di concept_space attraverso lo state manager

def test_13_concept_space_persistence(sm, engine):
    from core.persistence import SAVE_PATH
    label = "persistito_da_stato"
    sm.concept_space.create_concept(label,
                                    vector=engine.embed_text(label),
                                    language="it", symbol=label)
    sm.persist(force=True)
    sm.flush(timeout=30)
    assert os.path.exists(SAVE_PATH), "force persist must write the state artifact"
    with open(SAVE_PATH) as f:
        data = json.load(f)
    cs_data = data.get("concept_space", {})
    assert cs_data, "concept_space must be serialized into the state artifact"
    assert any(c.get("label") == label for c in cs_data["concepts"].values())

    sm.concept_space.concepts.clear()
    sm.restore()
    restored = sm.concept_space.find_concept(label)
    assert restored is not None, "concept must be restored from the artifact"


# ── (TEST_14): simboli multilingua ────────────────────────────────────

def test_14_multilingual_symbols(sm, engine):
    cs = sm.concept_space
    emb = engine.embed_text("acqua")
    cid = cs.create_concept("acqua", vector=emb, language="it", symbol="acqua")
    cs.create_concept("acqua", vector=emb, language="en", symbol="water")
    node = cs.find_concept("water", language="en")
    assert node is not None and node.id == cid, "EN symbol must resolve to the same concept"
    assert node.language_symbols.get("it") == "acqua"
    assert node.language_symbols.get("en") == "water"
    assert len(node.language_symbols) >= 2


# ── (TEST_15): nessuna API generativa esterna nel runtime cognitivo ──

def test_15_no_external_generative_api(sm, engine):
    forbidden = ("openai", "anthropic", "generativeai", "litellm", "gpt-", "claude-")
    targets = [
        "core/cognitive_engine.py",
        "core/concept_space.py",
        "core/semantic_language_engine.py",
        "core/identity_module.py",
        "core/meta_network.py",
        "core/internal_representation.py",
        "api/routes/evolution.py",
        "api/routes/ask.py",
    ]
    repo_root = os.path.join(os.path.dirname(__file__), "..")
    for rel in targets:
        path = os.path.join(repo_root, rel)
        with open(path, encoding="utf-8", errors="ignore") as f:
            src = f.read()
        for token in forbidden:
            assert token not in src, f"{rel} must not reference {token!r}"

    emb = engine.embed_text("test of the internal cognitive runtime")
    assert isinstance(emb, np.ndarray) and emb.size > 0

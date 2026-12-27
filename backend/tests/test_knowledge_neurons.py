"""One neuron per consolidated concept, wired as the graph relates them.

The neurons come only from concepts the KAE consolidated: no concept, no
neuron. A concept already represented anchors the existing neuron. Anchored
neurons survive pruning. Deterministic and never persisted.
"""
from __future__ import annotations

import numpy as np

from core.cognitive_engine import KNOWLEDGE_NOVELTY_MAX, CognitiveEngine


def _engine():
    engine = CognitiveEngine(n_neurons=4, embedding_mode="hash")
    engine.ensure_typed_population()
    return engine


def _concepts(engine, labels):
    return [(label, engine.embed_text(label), 0.6) for label in labels]


LABELS = ["Sole", "luce", "fotosintesi", "pianta", "ossigeno"]
RELS = [("Sole", "luce", 0.6), ("luce", "fotosintesi", 0.55), ("fotosintesi", "ossigeno", 0.5)]


def test_one_neuron_per_new_concept():
    engine = _engine()
    before = len(engine.neurons)
    out = engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    assert out["added"] + out["anchored_existing"] == len(LABELS)
    assert len(engine.neurons) == before + out["added"]
    anchors = sorted(n.concept_anchor for n in engine.neurons.values() if n.concept_anchor)
    assert anchors == sorted(LABELS)


def test_relations_become_connections():
    engine = _engine()
    engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    by = {n.concept_anchor: n for n in engine.neurons.values() if n.concept_anchor}
    assert any(c.target_id == by["luce"].id for c in by["Sole"].connections)
    assert any(c.target_id == by["Sole"].id for c in by["luce"].connections)


def test_seeding_twice_adds_nothing():
    engine = _engine()
    engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    count = len(engine.neurons)
    out = engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    assert out["added"] == 0 and len(engine.neurons) == count


def test_no_knowledge_no_neurons():
    engine = _engine()
    count = len(engine.neurons)
    assert engine.seed_from_knowledge([])["added"] == 0
    assert len(engine.neurons) == count


def test_wrong_dimension_embeddings_are_ignored():
    engine = _engine()
    out = engine.seed_from_knowledge([("Sole", np.ones(engine.n_dims + 1), 0.6)])
    assert out["added"] == 0


def test_an_existing_representative_is_anchored_not_duplicated():
    engine = _engine()
    target = next(iter(engine.neurons.values()))
    out = engine.seed_from_knowledge([("Sole", target.internal_state.copy(), 0.6)])
    assert out["added"] == 0 and out["anchored_existing"] == 1
    assert target.concept_anchor == "Sole"
    assert KNOWLEDGE_NOVELTY_MAX < 1.0


def test_anchored_neurons_survive_pruning():
    engine = _engine()
    engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    for n in engine.neurons.values():
        n.creation_time -= 10_000
    engine.prune_weak_neurons(minimum_neurons=0)
    anchors = {n.concept_anchor for n in engine.neurons.values() if n.concept_anchor}
    assert anchors == set(LABELS)


def test_deterministic():
    def snapshot():
        engine = _engine()
        engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
        return sorted((n.concept_anchor, round(float(np.sum(n.internal_state)), 6), len(n.connections))
                      for n in engine.neurons.values() if n.concept_anchor)
    assert snapshot() == snapshot()


def test_the_anchor_is_not_serialised():
    engine = _engine()
    engine.seed_from_knowledge(_concepts(engine, LABELS))
    assert all("concept_anchor" not in n.to_dict() for n in engine.neurons.values())


def test_a_persisted_knowledge_neuron_is_reused_after_a_restart():
    engine = _engine()
    engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    for n in engine.neurons.values():
        n.concept_anchor = ""          # what a reload from disk looks like
    count = len(engine.neurons)
    out = engine.seed_from_knowledge(_concepts(engine, LABELS), RELS)
    assert out["added"] == 0 and len(engine.neurons) == count
    assert {n.concept_anchor for n in engine.neurons.values() if n.concept_anchor} == set(LABELS)

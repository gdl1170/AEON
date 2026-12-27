"""C7: over the C_h threshold the background cycle gives birth to a neuron.

The birth is seeded by a real experience (a processed question) that the
current neurons do not already represent; it is never spontaneous, never a
duplicate, and the seed is consumed so growth stops when questions stop.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from core.cognitive_engine import BACKGROUND_NOVELTY_MAX, CognitiveEngine


@pytest.fixture
def engine():
    return CognitiveEngine(n_neurons=6, n_dims=16, embedding_mode="legacy")


def _novel(engine, seed=7):
    vec = np.random.default_rng(seed).normal(size=engine.n_dims)
    return vec / np.linalg.norm(vec)


def test_below_threshold_nothing_is_born(engine):
    engine.process_question(_novel(engine))
    before = len(engine.neurons)
    out = engine.grow_on_change(0.10, 0.15)
    assert out["born"] is False and out["reason"] == "below_threshold"
    assert len(engine.neurons) == before


def test_without_experience_nothing_is_born(engine):
    before = len(engine.neurons)
    out = engine.grow_on_change(0.40, 0.15)
    assert out["born"] is False and out["reason"] == "no_pending_experience"
    assert len(engine.neurons) == before


def test_over_threshold_a_novel_experience_seeds_one_connected_neuron(engine):
    engine.process_question(_novel(engine))
    before = set(engine.neurons)
    out = engine.grow_on_change(0.40, 0.15)
    assert out["born"] is True and out["reason"] == "threshold_crossed"
    born = set(engine.neurons) - before
    assert born == {out["neuron_id"]}
    assert out["connections"] >= 2
    neuron = engine.neurons[out["neuron_id"]]
    # Connected both ways, so the new neuron is part of the network.
    for conn in neuron.connections:
        assert any(c.target_id == neuron.id for c in engine.neurons[conn.target_id].connections)


def test_the_seed_is_consumed_so_growth_stops_without_new_questions(engine):
    engine.process_question(_novel(engine))
    assert engine.grow_on_change(0.40, 0.15)["born"] is True
    out = engine.grow_on_change(0.40, 0.15)
    assert out["born"] is False and out["reason"] == "no_pending_experience"


def test_an_already_represented_experience_does_not_duplicate_a_neuron(engine):
    existing = next(iter(engine.neurons.values())).internal_state.copy()
    engine.process_question(existing)
    before = len(engine.neurons)
    out = engine.grow_on_change(0.40, 0.15)
    assert out["born"] is False and out["reason"] == "already_represented"
    assert out["novelty"] <= round(1.0 - BACKGROUND_NOVELTY_MAX, 6) + 1e-9
    assert len(engine.neurons) == before


def test_the_least_represented_experience_is_chosen(engine):
    represented = next(iter(engine.neurons.values())).internal_state.copy()
    novel = _novel(engine, seed=11)
    engine.process_question(represented)
    engine.process_question(novel)
    out = engine.grow_on_change(0.40, 0.15)
    assert out["born"] is True
    state = engine.neurons[out["neuron_id"]].internal_state
    cos = float(state @ novel / (np.linalg.norm(state) * np.linalg.norm(novel)))
    assert cos > 0.9


def test_birth_is_deterministic():
    outs = []
    for _ in range(2):
        eng = CognitiveEngine(n_neurons=6, n_dims=16, embedding_mode="legacy")
        eng.process_question(_novel(eng))
        out = eng.grow_on_change(0.40, 0.15)
        outs.append((out["connections"], out["novelty"],
                     np.round(eng.neurons[out["neuron_id"]].internal_state, 8).tolist()))
    assert outs[0] == outs[1]


def test_runtime_publishes_the_birth_when_the_threshold_is_crossed(engine):
    from core.cognitive_runtime import CognitiveRuntime

    rt = CognitiveRuntime.__new__(CognitiveRuntime)
    published = []
    rt._publish = lambda event_type, data, *a, **k: published.append((event_type, data))
    rt._acos_ref = None
    rt._concept_formation = None
    rt._reality_alignment = None
    rt._neural_plasticity = None
    rt._neural_specialization = None
    rt._memory_ref = None
    rt._engine_ref = engine
    rt._evaluator_ref = SimpleNamespace(error_history=[0.8] * 10, doubt_history=[0.7] * 10)
    rt._meta_ref = SimpleNamespace(change_threshold=0.15,
                                   compute_stress=lambda *a, **k: 0.5,
                                   compute_change=lambda **k: 0.6)
    rt._budget_fraction = lambda: 1.0
    rt._bridge_evolution_to_thinking = lambda *a: None
    rt._update_coherence = lambda: None
    from models.state import CognitiveCycleState
    rt.state = CognitiveCycleState()

    engine.process_question(_novel(engine))
    try:
        rt._run_evolution_sync()
    except AttributeError:
        # Later sections of the cycle need modules this unit test does not build;
        # the birth happens before them.
        pass
    births = [d for t, d in published if t == "neuron.born"]
    assert len(births) == 1
    assert births[0]["cause"] == "change_threshold_crossed"
    assert rt.state.total_neurons_born == 1
    assert rt.last_change["birth"]["born"] is True

"""prune_weak_neurons must never take the engine below minimum_neurons.

The floor used to be checked against len(self.neurons) while candidates were
only being collected, so the count never moved during the loop. An engine one
neuron above the floor could lose every weak neuron in a single pass.
"""
import time

import numpy as np
import pytest

from core.cognitive_engine import MINIMUM_NEURONS, CognitiveEngine, Neuron

FLOOR = MINIMUM_NEURONS


def test_floor_is_one_full_typed_set():
    assert FLOOR == 36


def _engine(strong: int, weak: int, dims: int = 16) -> CognitiveEngine:
    engine = CognitiveEngine(n_neurons=0, n_dims=dims, embedding_mode="legacy")
    engine.neurons.clear()
    old = time.time() - 10_000
    for i in range(strong + weak):
        neuron = Neuron.create(dims, seed=("floor", i))
        neuron.creation_time = old
        neuron.connections = []
        if i < strong:
            neuron.activation_count = 400
            neuron.confidence = 0.98
            neuron.weight = 1.0
            neuron.last_activation = time.time()
        else:
            neuron.activation_count = 0
            neuron.confidence = 0.01
            neuron.weight = 0.01
            neuron.last_activation = 0.0
        engine.neurons[neuron.id] = neuron
    return engine


@pytest.mark.parametrize("start", [FLOOR + 1, FLOOR + 5, FLOOR + 20, 100])
def test_floor_holds_when_every_neuron_is_weak(start):
    engine = _engine(strong=0, weak=start)
    removed = engine.prune_weak_neurons(threshold=1.0)
    assert len(engine.neurons) == FLOOR
    assert removed == start - FLOOR


def test_engine_at_the_floor_loses_nothing():
    engine = _engine(strong=0, weak=FLOOR)
    assert engine.prune_weak_neurons(threshold=1.0) == 0
    assert len(engine.neurons) == FLOOR


def test_engine_below_the_floor_loses_nothing():
    engine = _engine(strong=0, weak=16)
    assert engine.prune_weak_neurons(threshold=1.0) == 0
    assert len(engine.neurons) == 16


def test_the_weakest_neurons_go_first():
    engine = _engine(strong=1, weak=FLOOR + 2)
    strong_id = next(iter(engine.neurons))
    ids = list(engine.neurons)
    expected_kept = [strong_id] + ids[4:]

    assert engine.prune_weak_neurons(threshold=1.0) == 3
    assert set(engine.neurons) == set(expected_kept)
    assert strong_id in engine.neurons


def test_strong_neurons_above_the_floor_are_not_removed():
    engine = _engine(strong=FLOOR + 5, weak=2)
    assert engine.prune_weak_neurons(threshold=0.1) == 2
    assert len(engine.neurons) == FLOOR + 5


def test_young_neurons_are_kept_even_when_weak():
    engine = _engine(strong=0, weak=FLOOR + 10)
    now = time.time()
    for neuron in engine.neurons.values():
        neuron.creation_time = now
    assert engine.prune_weak_neurons(threshold=1.0) == 0
    assert len(engine.neurons) == FLOOR + 10


def test_removed_neurons_leave_no_dangling_connections():
    engine = _engine(strong=0, weak=FLOOR + 5)
    ids = list(engine.neurons)
    for nid in ids:
        for other in ids[:5]:
            if other != nid:
                engine.neurons[nid].add_connection(other, 0.2)
    engine.prune_weak_neurons(threshold=1.0)
    alive = set(engine.neurons)
    for neuron in engine.neurons.values():
        assert all(c.target_id in alive for c in neuron.connections)


def test_ties_go_in_insertion_order_not_by_random_id():
    engine = _engine(strong=0, weak=FLOOR + 5)
    ids = list(engine.neurons)
    engine.prune_weak_neurons(threshold=1.0)
    assert list(engine.neurons) == ids[5:]


def test_clock_jitter_does_not_reorder_nearly_equal_neurons(monkeypatch):
    engine = _engine(strong=FLOOR + 3, weak=0)
    ids = list(engine.neurons)
    values = {nid: 0.5 - offset * 1e-9 for offset, nid in enumerate(ids)}
    monkeypatch.setattr(Neuron, "compute_utility", lambda self: values[self.id])
    engine.prune_weak_neurons(threshold=1.0)
    assert list(engine.neurons) == ids[3:]


def test_floor_holds_after_real_growth_from_a_restored_size():
    engine = _engine(strong=0, weak=32)
    for i in range(10):
        embedding = np.full(engine.n_dims, 0.1 + i * 0.01)
        engine.learn_from_experience(embedding, error=0.9, doubt=0.9)
    assert len(engine.neurons) == 42
    for neuron in engine.neurons.values():
        neuron.creation_time = time.time() - 10_000
    engine.prune_weak_neurons(threshold=1.0)
    assert len(engine.neurons) == FLOOR


def test_repeated_passes_stay_at_the_floor():
    engine = _engine(strong=0, weak=FLOOR + 20)
    for _ in range(5):
        engine.prune_weak_neurons(threshold=1.0)
    assert len(engine.neurons) == FLOOR

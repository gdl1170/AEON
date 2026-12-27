"""Proof that all six ``aeon_core`` neural networks collaborate on one experience.

Before this change ``CognitiveRuntime.process_experience`` invoked only
``language_network`` and ``concept_network``; the attention, associative-memory,
prediction and abstraction networks were instantiated but dormant.  They are now
wired to the shared workspace and contribute on every experience.  This test
demonstrates the full assembly runs and that the collaboration is observable
through ``last_network_outputs`` / ``network_contributions``.
"""

from __future__ import annotations

from aeon_core.models.cognitive_object import (
    CognitiveObject,
    ObjectType,
    Relation,
    RelationType,
)
from aeon_core.models.experience import Experience
from aeon_core.runtime.cognitive_runtime import CognitiveRuntime

ALL_NETWORKS = {
    "language_network",
    "concept_network",
    "attention_network",
    "associative_memory",
    "prediction_network",
    "abstraction_network",
}


def _near_identical_vector(bias: float) -> list[float]:
    """A 64-dim vector; small bias keeps the three concepts highly similar."""
    return [0.5 + bias for _ in range(64)]


def _seed(runtime: CognitiveRuntime) -> list[CognitiveObject]:
    """Seed three similar concepts with relations so every network has material."""
    acqua = CognitiveObject(
        object_type=ObjectType.CONCEPT,
        label="acqua",
        vector=_near_identical_vector(0.00),
        confidence=0.7,
        importance=0.7,
    )
    fuoco = CognitiveObject(
        object_type=ObjectType.CONCEPT,
        label="fuoco",
        vector=_near_identical_vector(0.01),
        confidence=0.7,
        importance=0.7,
    )
    terra = CognitiveObject(
        object_type=ObjectType.CONCEPT,
        label="terra",
        vector=_near_identical_vector(0.02),
        confidence=0.7,
        importance=0.7,
    )
    # A strong relation (so prediction walks it) and inherited properties on the
    # related concept (so prediction has something to propose).
    fuoco.add_relation("caldo", RelationType.HAS_PROPERTY, weight=1.0, confidence=0.8)
    acqua.add_relation(fuoco.object_id, RelationType.RELATED_TO, weight=1.0, confidence=0.8)

    objects = [acqua, fuoco, terra]
    for obj in objects:
        runtime.objects[obj.object_id] = obj
        runtime.graph.add_object(obj)
    return objects


def test_all_six_networks_are_invoked_on_one_experience():
    runtime = CognitiveRuntime()
    _seed(runtime)

    # One experience that names the seeded concepts (language can bind labels).
    results = runtime.process_experience(
        Experience.from_text("acqua fuoco terra sono elementi naturali.")
    )

    # The protocol still returns a result (the wiring did not break the cycle).
    assert results is not None

    ran = set(runtime.last_network_outputs.keys())
    assert ran == ALL_NETWORKS, f"expected all six networks, got {sorted(ran)}"

    contributions = runtime.network_contributions()
    assert set(contributions.keys()) == ALL_NETWORKS
    for name, out in runtime.last_network_outputs.items():
        assert contributions[name]["activations"] == len(out.activations)
        assert contributions[name]["proposals"] == len(out.proposals)


def test_dormant_networks_now_contribute():
    runtime = CognitiveRuntime()
    _seed(runtime)
    runtime.process_experience(
        Experience.from_text("acqua fuoco terra sono elementi naturali.")
    )
    contributions = runtime.network_contributions()

    contributing = [
        name
        for name, c in contributions.items()
        if c["activations"] > 0 or c["proposals"] > 0
    ]
    # language (token proposals / activations), concept, attention, prediction
    # and abstraction all contribute here; associative participates via its
    # Hebbian matrix (below).  Require at least four distinct contributors.
    assert len(contributing) >= 4, contributions

    # attention actually executed its scoring path (not an early return).
    attn = runtime.last_network_outputs["attention_network"]
    assert "attention_distribution" in attn.metadata

    # associative memory ran on >= 2 active objects (Hebbian key created).
    assoc = runtime.last_network_outputs["associative_memory"]
    assert assoc.metadata.get("association_count", 0) >= 1

    # activations were fed back into the shared workspace.
    assert len(runtime.workspace.active_ids) > 0


def test_language_and_concept_behaviour_is_preserved():
    """The pre-existing two-network behaviour still works (no regression)."""
    runtime = CognitiveRuntime()
    _seed(runtime)
    runtime.process_experience(Experience.from_text("acqua e' un liquido."))

    lang = runtime.last_network_outputs["language_network"]
    assert lang.metadata.get("tokens")
    assert lang.metadata.get("token_count") == len(lang.metadata["tokens"])

    # concept ran because the experience carried an embedding.
    assert "concept_network" in runtime.last_network_outputs

"""Induced patterns must be about concepts, not about function-word fragments.

Reproduced on the live state (2026-12-13): asking "che cosa conosci" made the
reasoning engine answer with

    Pattern: entity:custom includes che cosa, Che cosa noti, che non

because ingestion had stored interrogation fragments ("che non", "che cosa",
"ciò che", "quello che") as ``entity:custom`` ontology nodes, and
``_inductive_reasoning`` grouped the top search hits by ``node_type:kind``
without checking that the labels mean anything. The pattern is shown to the
user through ``POST /reasoning/reason`` and the reasoning trace, so the fix is
in the presentation of the induction, not in the stored state.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from core.reasoning_engine import ReasoningEngine


class _Ontology:
    def __init__(self, nodes):
        self.nodes = nodes

    def search(self, embedding, top_k=8):
        return self.nodes[:top_k]


def _node(name: str, confidence: float = 0.55, kind: str = "location"):
    # A classified kind: since 2026-12-17 the fallback "custom" never induces
    # a pattern (it is the type given when nothing classified the node).
    return SimpleNamespace(
        id=f"n_{abs(hash(name)) % 100000}",
        name=name,
        node_type="entity",
        kind=kind,
        confidence=confidence,
        embedding=np.zeros(4),
    )


def _engine():
    return ReasoningEngine(embed_fn=lambda text: np.zeros(4))


def _inductive(nodes):
    return _engine()._inductive_reasoning(
        "che cosa conosci", _Ontology(nodes), np.zeros(4))


def _conclusions(inferences):
    return [i.conclusion for i in inferences]


def test_function_word_fragments_never_become_an_induced_pattern():
    inferences = _inductive([_node("che cosa"), _node("Che cosa noti"),
                             _node("che non"), _node("ciò che"),
                             _node("quello che"), _node("dato che")])
    assert _conclusions(inferences) == []


def test_pattern_names_only_labels_that_pass_concept_validation():
    inferences = _inductive([_node("che non"), _node("Python"),
                             _node("Java"), _node("Gemini"),
                             _node("nel vol")])
    joined = " ".join(_conclusions(inferences))
    assert "che non" not in joined
    assert "nel vol" not in joined
    assert "Python" in joined and "Java" in joined


def test_a_legitimate_cluster_still_induces_its_pattern():
    inferences = _inductive([_node("Roma"), _node("Milano"), _node("Torino")])
    assert len(inferences) == 1
    assert inferences[0].conclusion == "Pattern: entity:location includes Roma, Milano, Torino"
    assert inferences[0].reasoning_type == "inductive"


def test_a_single_valid_label_is_not_a_pattern():
    assert _inductive([_node("che cosa"), _node("Python")]) == []

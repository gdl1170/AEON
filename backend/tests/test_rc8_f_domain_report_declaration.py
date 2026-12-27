"""RC-8 / FASE F — the DOMAIN_COMPOSITION report declares connection evidence.

The conversational factual answer path is pinned by
``test_rc8_f_answer_evidence_declaration.py``. This module pins the SECOND
reachable answer surface found by the F-1 alternative-surface sweep:
``DomainKnowledgeService.domain_report`` — the text emitted by the
``DOMAIN_COMPOSITION`` producer when the learned order promotes it to lead.

Its "## Concetti collegati" section lists neighbour LABELS (not typed
relations), so it cannot go through the relation-dict channel. It must still
not imply that a connection resting on generated prose is verified: a label
backed by an extracted phrase is listed plainly, any other is DECLARED.

The evidence class is read from the SINGLE census classifier (no local rule),
so this module goes red if a second classifier is introduced, and the marker
text comes from the module constant (no string duplication).
"""

from __future__ import annotations

import time

import numpy as np

from core import evidence_census as ec
from core.domain_knowledge import (
    RELATION_UNBACKED_NOTE,
    DomainKnowledgeService,
)
from core.evolutionary_memory import KnowledgeItem
from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX
from core.knowledge_extraction import DESCRIPTION_TEMPLATE_EMERGENT

# ── minimal fakes (no singleton, no live canonical) ─────────────────────────

class _Store:
    def __init__(self):
        self.items = {}


class _StoreEphemeral:
    def __init__(self):
        self.items = []


class _FakeMemory:
    def __init__(self):
        self.consolidated = _Store()
        self.ephemeral = _StoreEphemeral()


class _FakeConcepts:
    def __init__(self, items):
        self.concepts = items


class _FakeNode:
    def __init__(self, label, node_id, confidence=0.6, description="",
                 source="file:doc.txt", verified=False):
        self.label = label
        self.id = node_id
        self.confidence = confidence
        self.description = description
        self.source = source
        self.verified = verified
        self.sources = [source]


class _FakeEdge:
    def __init__(self, source_id, target_id, evidence, rules):
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = "is_a"
        self.confidence = 0.8
        self.evidence = list(evidence)
        self.rules = list(rules)


class _FakeKG:
    def __init__(self, nodes, edges=None):
        self.nodes = {n.id: n for n in nodes}
        self.edges = edges or []

    def get_edges(self, node_id):
        return [e for e in self.edges
                if e.source_id == node_id or e.target_id == node_id]


class _FakeProcedural:
    def __init__(self, procedures):
        self.procedures = procedures

    def get_all(self):
        return list(self.procedures.values())


def _item(content, conf, source="documento"):
    return KnowledgeItem(
        id=f"it_{abs(hash(content)) % 99999}",
        content=content,
        embedding=np.zeros(64),
        confidence=conf,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source=source,
    )


def _service(edges):
    """Subject 'Kappa' with the given outgoing edges."""
    memory = _FakeMemory()
    memory.consolidated.items["a"] = _item("Kappa è un sistema di prova.", 0.8)
    nodes = [
        _FakeNode("Kappa", "k1", confidence=0.75, description="sistema di prova"),
        _FakeNode("Alfa", "a1"),
        _FakeNode("Beta", "b1"),
    ]
    kg = _FakeKG(nodes, edges=edges)
    return DomainKnowledgeService(
        concept_formation=_FakeConcepts({}),
        knowledge_graph=kg,
        memory=memory,
        procedural_memory=_FakeProcedural({}),
        embed_fn=lambda x: np.zeros(64),
    )


def _extracted_edge():
    return _FakeEdge(
        "k1", "a1",
        ["Kappa comprende Alfa."],
        [f"{VALIDATED_RULE_PREFIX}fdr_extracted"],
    )


def _generated_edge():
    return _FakeEdge(
        "k1", "b1",
        [DESCRIPTION_TEMPLATE_EMERGENT.format(label="Kappa")],
        [f"{VALIDATED_RULE_PREFIX}fdr_generated"],
    )


# ── the contract ────────────────────────────────────────────────────────────

def test_backed_neighbour_is_plain_and_unbacked_neighbour_is_declared():
    service = _service([_extracted_edge(), _generated_edge()])
    report = service.domain_report("Kappa")
    assert "- Alfa" in report
    assert f"- Alfa ({RELATION_UNBACKED_NOTE})" not in report
    assert f"- Beta ({RELATION_UNBACKED_NOTE})" in report
    assert "- Beta\n" not in report and not report.rstrip().endswith("- Beta")


def test_profile_separates_extracted_from_unbacked_neighbours():
    service = _service([_extracted_edge(), _generated_edge()])
    profile = service.search_domain("Kappa")
    assert set(profile.related_concepts) == {"Alfa", "Beta"}
    assert profile.related_extracted == ["Alfa"]
    assert "Beta" not in profile.related_extracted


def test_class_is_the_census_class_not_a_local_rule():
    # The profile's "extracted" set must agree with the SINGLE classifier.
    edges = [_extracted_edge(), _generated_edge()]
    service = _service(edges)
    profile = service.search_domain("Kappa")
    expected = {("Alfa" if e.target_id == "a1" else "Beta")
                for e in edges if ec.classify_edge(e)[0] == ec.EXTRACTED}
    assert set(profile.related_extracted) == expected
    # and the classifier really does see a difference here
    assert ec.classify_edge(edges[0])[0] == ec.EXTRACTED
    assert ec.classify_edge(edges[1])[0] == ec.GENERATED


def test_a_concept_item_only_neighbour_is_declared_unbacked():
    # No graph edge -> no evidence class -> conservatively declared.
    service = _service([])
    service._concepts = _FakeConcepts({
        "c1": type("C", (), {
            "linguistic_name": "Kappa", "label": "Kappa", "confidence": 0.7,
            "properties": {"linguistic_name": "Kappa"},
            "relations": [{"target": "Gamma", "type": "related"}],
            "to_dict": lambda self: {
                "id": "c1", "label": "Kappa", "linguistic_name": "Kappa",
                "confidence": 0.7, "properties": {"linguistic_name": "Kappa"},
                "relations": [{"target": "Gamma", "type": "related"}],
            },
        })(),
    })
    report = service.domain_report("Kappa")
    assert f"- Gamma ({RELATION_UNBACKED_NOTE})" in report


def test_unknown_domain_still_abstains_without_invention():
    service = _service([_extracted_edge()])
    report = service.domain_report("QwertyNessuno")
    assert "Non ho conoscenza registrata" in report
    assert RELATION_UNBACKED_NOTE not in report


def test_to_dict_exposes_the_extracted_subset():
    service = _service([_extracted_edge(), _generated_edge()])
    profile = service.search_domain("Kappa")
    d = profile.to_dict()
    assert d["related_extracted"] == ["Alfa"]
    assert set(d["related_concepts"]) == {"Alfa", "Beta"}


def test_report_is_stable_across_calls():
    service = _service([_extracted_edge(), _generated_edge()])
    assert service.domain_report("Kappa") == service.domain_report("Kappa")

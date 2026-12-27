"""R6/R7 — semantic conflict buckets exposed by /knowledge/what-i-learned.

The report must keep the four semantic positions distinct (R10): a
demonstrated contradiction, an unresolved suspicion, compatible
multi-valued knowledge, and a plain rejection are four different things.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def report(client):
    def _get():
        r = client.get("/api/v1/knowledge/what-i-learned")
        assert r.status_code == 200
        body = r.json()
        assert "conflitti_semantici" in body
        return body["conflitti_semantici"]

    return _get


def test_report_exposes_the_four_distinct_buckets(report):
    data = report()
    assert set(data["buckets"]) == {
        "conflicting", "potential_conflicts", "compatible", "rejected",
    }
    assert set(data["counts"]) == set(data["buckets"])
    assert all(isinstance(v, int) for v in data["counts"].values())


def test_report_exposes_the_five_metrics(report):
    metrics = report()["metrics"]
    assert set(metrics) >= {
        "true_conflict_rate", "false_conflict_rate", "conflict_precision",
        "conflict_recall", "compatibility_rate",
    }
    for key in ("true_conflict_rate", "false_conflict_rate", "compatibility_rate"):
        assert 0.0 <= metrics[key] <= 1.0, key


def test_empty_state_is_honest_not_invented(report):
    """An empty store must report zero, never a fabricated denominator."""
    data = report()
    assert data["totals"]["assessed"] == 0
    assert data["metrics"]["comparisons"] == 0
    assert data["metrics"]["true_conflict_rate"] == 0.0
    assert data["metrics"]["false_conflict_rate"] == 0.0
    assert data["counts"]["conflicting"] == 0


def test_buckets_are_separate_from_the_r9_volume_buckets(client):
    body = client.get("/api/v1/knowledge/what-i-learned").json()
    # the legacy R9 buckets are untouched
    assert body["candidati_totali"] >= 0
    assert body["acquisizioni"] >= 0
    assert "quality" in body
    # the semantic buckets are additive, not a replacement
    assert "conflitti_semantici" in body


def test_conflicting_and_compatible_are_never_the_same_bucket():
    """Structural guarantee: the classifier cannot collapse the two."""
    from core.conflict_semantics import ConflictVerdict

    assert ConflictVerdict.CONFLICTING is not ConflictVerdict.COMPATIBLE
    assert ConflictVerdict.CONFLICTING.value != ConflictVerdict.COMPATIBLE.value


def _seeded_engine():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.graph_ingestion import safe_add_edge
    from core.knowledge_acquisition_engine import (
        VALIDATED_RULE_PREFIX,
        KnowledgeAcquisitionEngine,
        authorized_write,
    )
    from tests.semantic_fixtures import lifecycle_ontology

    kg = EnhancedKnowledgeGraph()
    labels = ("EntX", "animale", "linguaggio", "Ultimate Raspberry",
              "piccolo computer a scheda singola", "basato su Linux")
    with authorized_write("knowledge_acquisition_engine"):
        for label in labels:
            if not kg.find_node(label):
                kg.add_node(label=label, node_type="concept")
        safe_add_edge(kg, "EntX", "animale", "is_a", confidence=0.9,
                      source="doc", rules=[f"{VALIDATED_RULE_PREFIX}seed"])
        safe_add_edge(kg, "Ultimate Raspberry", "piccolo computer a scheda singola",
                      "is_a", confidence=0.9, source="doc",
                      rules=[f"{VALIDATED_RULE_PREFIX}seed"])
    return KnowledgeAcquisitionEngine(knowledge_graph=kg,
                                      ontology=lifecycle_ontology())


def test_real_conflict_lands_in_conflicting_and_blocks_consolidation():
    """A demonstrated contradiction must be reported AND block consolidation."""
    kae = _seeded_engine()
    c = kae.submit_candidate(subject="EntX", predicate="is_a",
                             object="linguaggio", source="file:d.py",
                             extraction_confidence=0.9, evidence=["d 1"])
    kae.validate_candidate(c.id)
    assert kae.candidates.get(c.id).state == "conflicting"

    from core.conflict_semantics_report import conflict_bucket_report
    data = conflict_bucket_report(kg=kae._kg, candidates=kae.candidates,
                                  acquisition=kae)
    assert data["counts"]["conflicting"] == 1
    entry = data["buckets"]["conflicting"][0]
    assert entry["object_relation"] == "disjoint"
    assert entry["blocks_consolidation"] is True
    assert entry["existing"] == "animale" and entry["candidate"] == "linguaggio"
    assert entry["evidence_a"] or entry["evidence_b"]


def test_reported_false_conflict_is_now_compatible_and_validated():
    """The exact false conflict from the report: it must validate, not conflict."""
    kae = _seeded_engine()
    c = kae.submit_candidate(subject="Ultimate Raspberry", predicate="is_a",
                             object="basato su Linux", source="file:d.py",
                             extraction_confidence=0.9, evidence=["d 2"])
    kae.validate_candidate(c.id)
    assert kae.candidates.get(c.id).state == "validated"

    from core.conflict_semantics_report import conflict_bucket_report
    data = conflict_bucket_report(kg=kae._kg, candidates=kae.candidates,
                                  acquisition=kae)
    assert data["counts"]["conflicting"] == 0
    assert data["counts"]["compatible"] >= 1
    assert data["metrics"]["false_conflict_rate"] == 0.0
    entry = next(x for x in data["buckets"]["compatible"]
                 if x["subject"] == "Ultimate Raspberry"
                 and x["existing"] == "piccolo computer a scheda singola")
    assert entry["exclusivity"] == "non_exclusive"
    assert entry["blocks_consolidation"] is False


def test_both_kinds_coexist_in_one_report():
    kae = _seeded_engine()
    for subject, obj in (("EntX", "linguaggio"),
                         ("Ultimate Raspberry", "basato su Linux")):
        c = kae.submit_candidate(subject=subject, predicate="is_a", object=obj,
                                 source="file:d.py", extraction_confidence=0.9,
                                 evidence=["d"])
        kae.validate_candidate(c.id)

    from core.conflict_semantics_report import conflict_bucket_report
    data = conflict_bucket_report(kg=kae._kg, candidates=kae.candidates,
                                  acquisition=kae)
    assert data["counts"]["conflicting"] == 1
    assert data["counts"]["compatible"] >= 1
    assert data["totals"]["blocking"] == 1
    assert data["metrics"]["comparisons"] >= 2
    # no ground truth was declared, so precision/recall stay honest zeros
    assert data["metrics"]["conflict_precision"] == 0.0
    assert data["metrics"]["conflict_recall"] == 0.0

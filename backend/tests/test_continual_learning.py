"""M — catastrophic-forgetting audit tests.

Key honesty invariants under test:
  - retention is always computed from the real KG state (no recomputation);
  - the audit can DETECT real loss (it is not vacuous);
  - control condition (no episode) must be identity;
  - with no baseline facts the retention rate is 0.0 (never a claim).
"""

import pytest

from core.continual_learning import ContinualLearningAudit
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
)


def _mini_kg():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        kg.add_node("Python", node_type="concept")
        kg.add_node("Linguaggio di programmazione", node_type="concept")
        pyn = kg.find_node("Python")
        lin = kg.find_node("Linguaggio di programmazione")
        kg.add_edge(pyn.id, lin.id, "is_a")
        node = kg.find_node("Python")
        node.add_fact("Python è un linguaggio interpretato", sources=["audit"])
        node.add_fact("Python è tipizzato dinamicamente", sources=["audit"])
    return kg


def _mini_kae(kg):
    return KnowledgeAcquisitionEngine(knowledge_graph=kg)


def _stmts(*triples):
    return [f"{s} {p} {o}" for s, p, o in triples]


@pytest.fixture
def audit_kg():
    return _mini_kg()


@pytest.fixture
def audit(audit_kg):
    return ContinualLearningAudit(audit_kg)


def test_baseline_fingerprint_reads_real_kg(audit_kg, audit):
    fp = audit.fingerprint(focus_labels=["Python"])
    assert "Python" in fp
    assert "linguaggio interpretato" in fp["Python"].facts[0]
    assert fp["Python"].edges and "is_a->" in (fp["Python"].edges[0] or "")


def test_episodic_learning_additive_no_forgetting(audit_kg, audit):
    kae = _mini_kae(audit_kg)
    before = audit.fingerprint(focus_labels=["Python"])
    with authorized_write("knowledge_acquisition_engine"):
        summary = audit.learn(kae, _stmts(
            ("Django", "is_a", "framework web"),
            ("Flask", "is_a", "framework web"),
        ))
    res = audit.retention(before)
    assert res.total_facts > 0
    assert res.retained_facts == res.total_facts
    assert res.lost_facts == 0
    assert res.retention_rate == pytest.approx(1.0)
    assert res.interference_signal == pytest.approx(0.0)
    assert any(k in ("validated", "VALIDATED") for k in summary
               if k not in ("rejected", "pending", "conflicting", "unsplit")), summary


def test_audit_detects_real_loss(audit_kg, audit):
    """The audit is not vacuous: it must flag an actual removal."""
    before = audit.fingerprint(focus_labels=["Python"])
    with authorized_write("knowledge_acquisition_engine"):
        pyn = audit_kg.find_node("Python")
        audit_kg.remove_node(pyn.id)
    res = audit.retention(before)
    assert res.removed_nodes == 1
    assert res.retained_facts == 0
    assert res.retention_rate < 1.0
    assert res.interference_signal > 0.0


def test_control_condition_unchanged_kg(audit, audit_kg):
    """No episode + re-fingerprint = identity (the honest control)."""
    before = audit.fingerprint(focus_labels=["Python"])
    with authorized_write("knowledge_acquisition_engine"):
        # reading again must not change anything
        pass
    res = audit.retention(before)
    assert res.retention_rate == pytest.approx(1.0)
    assert res.interference_signal == pytest.approx(0.0)


def test_no_baseline_facts_no_claim(audit):
    empty = {}
    res = audit.retention(empty)
    assert res.retention_rate == 0.0
    assert res.total_facts == 0
    assert res.total_edges == 0


def test_shared_node_strengthening_not_loss(audit_kg, audit):
    """Re-stating the SAME fact (a shared node touched by the episode)
    is strengthening, not forgetting: facts and edges must survive."""
    kae = _mini_kae(audit_kg)
    before = audit.fingerprint(focus_labels=["Python"])
    with authorized_write("knowledge_acquisition_engine"):
        audit.learn(kae, _stmts(("Python", "is_a", "Linguaggio di programmazione")))
    res = audit.retention(before)
    assert res.retained_facts == res.total_facts
    assert res.retained_edges == res.total_edges


def test_run_reports_episode_and_evidence(audit_kg, audit):
    kae = _mini_kae(audit_kg)
    report = audit.run(kae, focus_labels=["Python"], statements=_stmts(
        ("Django", "is_a", "framework web"),
    ))
    assert report["focus_labels"] == ["Python"]
    assert report["episode"] is not None
    assert report["retention"]["retention_rate"] == pytest.approx(1.0)
    assert report["control_identical"] is True
    assert report["evidence_size"] == 1

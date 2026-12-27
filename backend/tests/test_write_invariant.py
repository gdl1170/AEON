"""Write invariant: the Knowledge Graph rejects any mutation that is not
executed under the KAE write authorization (phase 1).

Part 1 asserts the guard that IS enforced today (any `add_node` outside
`authorized_write()` -> PermissionError).
Part 2 is marked xfail: the KAE-level gate `ingest_node` requiring a
ValidationResult is a later, explicitly deferred phase (Step 1.3) and is NOT
touched in phase 1.
"""
from __future__ import annotations

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    authorized_write,
    is_write_authorized,
)


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def test_standalone_graph_denies_write_without_guard():
    """Test 1 — istanza senza guard configurata: una `EnhancedKnowledgeGraph()`
    standalone deve rifiutare la scrittura (behavior uniformato a default-deny)."""
    g = EnhancedKnowledgeGraph()
    with pytest.raises(PermissionError):
        g.add_node("Python", node_type="concept")
    with pytest.raises(PermissionError):
        g.remove_node("whatever")
    assert g.write_guard_violations()


def test_standalone_graph_accepts_write_under_authorized_write():
    """Test 2 — contesto autorizzato: `authorized_write()` deve continuare a
    funzionare anche su un'istanza standalone (default guard = KAE authorizer)."""
    g = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        nid = g.add_node("Python", node_type="concept")
    assert nid is not None


def test_standalone_graph_record_usage_denied_after_context_exit():
    g = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        nid = g.add_node("Python", node_type="concept")
    with pytest.raises(PermissionError):
        g.record_usage(nid)


def test_kg_rejects_mutation_outside_kae_authorization():
    g = _guarded_graph()
    with pytest.raises(PermissionError):
        g.add_node("Python", node_type="concept")


def test_kg_accepts_mutation_under_authorized_write():
    g = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        nid = g.add_node("Python", node_type="concept")
    assert nid is not None


def test_authorization_context_is_scoped():
    g = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        pass  # context exits
    with pytest.raises(PermissionError):
        g.add_node("Python2", node_type="concept")


@pytest.mark.xfail(
    reason="KAE.ingest_node senza ValidationResult => gate previsto nello Step 1.3 "
           "(fuori scope fase 1: non modifichiamo la KAE in questa fase)",
    strict=False,
)
def test_ingest_node_requires_validation_result():
    """Futuro gate (Step 1.3): ingest_node senza ValidationResult deve fallire.

    Oggi `ingest_node` scrive sotto `authorized_write()` (la KAE è l'unico
    writer), ma non richiede ancora un ValidationResult. Il gate verrà introdotto
    in una fase successiva; qui documentiamo l'intento senza caricare il sistema.
    """
    pytest.skip(
        "Gate KAE.ingest_node su ValidationResult => Step 1.3, fuori scope fase 1. "
        "Nessuna modifica alla KAE in questa fase."
    )

"""FASE 0 — Baseline RED: consolidamento senza validazione.

Congela il comportamento ATTUALE: un KnowledgeObject con documenti, alta
confidence e accessi multipli produce `consolidation > 0` ANCHE quando non
esiste alcun CandidateStore / nessuna ValidationResult / nessun nodo KG
verificato.

Intenzionalmente RED: dopo la migrazione KnowledgeState questo scenario
dovrà produrre `familiarity > 0` ma `consolidation == 0` perché il
consolidamento non è stato validato.

Il test seguente documenta la baseline attuale (supera ora); le asserzioni
sul futuro sono espresse come XFAIL per segnare il punto di inversione.
"""
from __future__ import annotations

import uuid

import pytest

from core.knowledge_levels import consolidation_pct
from core.knowledge_object import KnowledgeObject, KnowledgeObjectStore


def _high_familiarity_object(n_docs: int = 6, confidence: float = 0.9):
    """KnowledgeObject con visita alta e documenti, senza NESSUNA validazione.

    Nota: `source_documents` alimenta sia la confidence che l'access_bonus,
    ma NON presuppone alcun nodo verificato / rel-validata / CandidateStore.
    """
    return KnowledgeObject(
        id=f"ko_{uuid.uuid4().hex[:8]}",
        title="python",
        category="linguaggi",
        domain="python",
        concepts=[],
        vocabulary=[],
        relations=[],
        summary="familiarità alta senza validazione",
        explanation="",
        examples=[],
        confidence=confidence,
        consolidation=0.0,  # lo ricalco attivamente sotto
        state="emergente",
        level="conoscenza",
        origin="documenti",
        source_documents=[f"doc_{i}" for i in range(n_docs)],
    )


class TestNoFalseConsolidationBaseline:
    """Baseline: la consolidazione oggi NON richiede validazione."""

    def test_documents_and_high_confidence_give_positive_consolidation(self):
        store = KnowledgeObjectStore()
        obj = _high_familiarity_object(6, 0.9)
        obj._recompute()
        store.add_or_integrate(obj)
        # oggelli
        assert obj.consolidation > 0
        assert obj.consolidation >= 60.0

    def test_consolidation_is_positive_without_candidate_store(self):
        # nessuna CandidateStore, nessuna validazione: solo memoria+accessi
        obj = _high_familiarity_object(5, 0.85)
        obj._recompute()
        assert obj.consolidation > 0

    def test_relation_and_node_empty_dont_block_consolidation(self):
        # zero relazioni e zero concept validati: non blocca il valore
        obj = _high_familiarity_object(8, 0.9)
        obj._recompute()
        assert obj.consolidation > 0
        assert obj.relations == []

    @pytest.mark.xfail(reason="FASE-0-BASELINE: dopo KnowledgeState migration "
                              "dovrà diventare familiarity>0 e consolidation==0",
                       strict=False)
    def test_future_no_false_consolidation_without_validation(self):
        """Target FUTURO (RED ora, verde dopo migrazione):
        senza validazione il consolidamento deve essere 0,
        la familiarità deve restare > 0."""
        obj = _high_familiarity_object(6, 0.9)
        obj._recompute()
        # familiarità: resta positiva (derivata da documenti+accessi)
        assert consolidation_pct(obj.confidence, access_count=6) > 0
        # consolidamento: senza validazione DEVE essere 0 (oggi > 0)
        assert obj.consolidation == 0


# re-export pubblico per convenienza import (test_domain_knowledge usa `_item`)

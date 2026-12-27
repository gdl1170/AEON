"""FASE 0 — Knowledge State Migration baseline freeze.

Congela il comportamento ATTUALE del ranking di dominio, PRIMA di qualsiasi
riallineamento delle metriche di conoscenza.

Documenta (senza giudicarlo) che oggi:

  * "python" produce un KnowledgeObject con `consolidation` alto (> 80%),
    derivato dalla confidence media della memoria + un access_bonus sul
    numero di fonti;
  * NON viene richiesto alcun nodo KG verificato / nessuna relazione
    validata per quel risultato.

Questo test fotografa il comportamento esistente anche se architetturalmente
sovrasta la familiarità sulla consolidation. È il riferimento prima/dopo per
le future fasi di migrazione.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from core.domain_knowledge import DomainKnowledgeService
from core.evolutionary_memory import KnowledgeItem
from core.knowledge_object import KnowledgeObjectStore


class _Store:
    def __init__(self):
        self.items = {}

    def get_all(self):
        return list(self.items.values())


class _Memory:
    def __init__(self):
        self.consolidated = _Store()
        self.ephemeral = []


def _item(content: str, confidence: float, n: int):
    return KnowledgeItem(
        id=f"it_{abs(hash(content)) % 99999}_{n}",
        content=content,
        embedding=np.zeros(64),
        confidence=confidence,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source="documento",
    )


def _service_with(term: str, confidence: float, n: int = 10):
    """DomainKnowledgeService con SOLA memoria (nessun KG/concept/procedure)."""
    memory = _Memory()
    for i in range(n):
        memory.consolidated.items[f"{term}_{i}"] = _item(
            f"documento su {term} numero {i}: {term} è un argomento rilevante",
            confidence,
            i,
        )
    return DomainKnowledgeService(
        concept_formation=None,
        knowledge_graph=None,
        memory=memory,
        procedural_memory=None,
        embed_fn=lambda x: np.zeros(64),
    )


def _find_object(store, domain: str):
    found = [o for o in store.list() if o.title == domain]
    assert found, f"nessun KnowledgeObject per '{domain}'"
    return found[0]


class TestPythonBaseline:
    """Documenta il valore attuale del ranking per il dominio 'python'."""

    def test_python_knowledge_object_present_with_85_consolidation(self):
        service = _service_with("python", confidence=0.9, n=10)
        store = KnowledgeObjectStore()
        profile = service.search_domain("python")
        obj = service.build_knowledge_object("python", store, profile)
        assert obj is not None
        # baseline: consolidation > 80
        assert obj.consolidation > 80.0

    def test_python_consolidation_comes_from_knowledge_object(self):
        service = _service_with("python", confidence=0.9, n=10)
        store = KnowledgeObjectStore()
        profile = service.search_domain("python")
        service.build_knowledge_object("python", store, profile)
        obj = _find_object(store, "python")
        # la sorgente del valore è `KnowledgeObject.consolidation`
        assert hasattr(obj, "consolidation")
        assert obj.consolidation > 0
        # il profilo presta quella confidence; senza KG
        assert profile.consolidation == pytest.approx(obj.consolidation, abs=1)

    def test_python_no_kg_verified_required_in_metric(self):
        # memoria-only: nessun nodo KG verificato e zero relazioni
        service = _service_with("python", confidence=0.85, n=10)
        profile = service.search_domain("python")
        # oggi il valore esiste senza alcuna verifica sul grafo
        assert profile.consolidation > 0
        assert profile.counts.get("relazioni", 0) == 0
        assert profile.counts.get("competenze", 0) == 0


class TestAiBaselineSnapshot:
    """Valore di ranking 'ai' — analoga fotografia."""

    def test_ai_knowledge_object_present_with_high_consolidation(self):
        service = _service_with("ai", confidence=0.95, n=10)
        store = KnowledgeObjectStore()
        profile = service.search_domain("ai")
        obj = service.build_knowledge_object("ai", store, profile)
        assert obj is not None
        assert obj.consolidation > 80.0
        assert profile.consolidation > 0.0

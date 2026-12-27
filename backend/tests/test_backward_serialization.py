"""FASE 0 — Baseline: round-trip di serializzazione KnowledgeObject.

Congela il contratto di persistenza ATTUALE: un KnowledgeObject
serializzato con `to_dict()` deve essere ricostruibile 1:1 passando il
dizionario al costruttore, e ricercabile tramite `KnowledgeObjectStore`.

Questa è la baseline su cui la futura KnowledgeState migration dovrà
aggiungere i nuovi campi (`familiarity`, `acquisition`, `validation`)
SENZA rompere il round-trip esistente.
"""
from __future__ import annotations

import uuid

from core.knowledge_object import KnowledgeObject, KnowledgeObjectStore


def _sample(**overrides) -> KnowledgeObject:
    kw = dict(
        id=f"ko_{uuid.uuid4().hex[:8]}",
        title="python",
        category="linguaggi",
        domain="python",
        concepts=["for", "dizionario", "list comprehension"],
        vocabulary=["iterable", "key"],
        relations=[{"source": "a", "relation": "r", "target": "b"}],
        summary="conoscenza operativa su python",
        explanation="posso scrivere script e manipolare strutture dati",
        examples=["l = [i for i in range(10)]"],
        confidence=0.9,
        consolidation=90.0,
        state="consolidata",
        level="conoscenza",
        origin="documenti",
        source_documents=[{"id": "doc1", "title": "guida"}],
        version=3,
        evolution=[{"type": "integrazione", "detail": "x", "timestamp": 1.0}],
    )
    kw.update(overrides)
    return KnowledgeObject(**kw)


class TestBackwardSerialization:
    def test_dict_roundtrip_preserves_all_fields(self):
        obj = _sample()
        data = obj.to_dict()
        restored = KnowledgeObject(**data)
        assert restored.id == obj.id
        assert restored.title == obj.title
        assert restored.category == obj.category
        assert restored.domain == obj.domain
        assert restored.concepts == obj.concepts
        assert restored.vocabulary == obj.vocabulary
        assert restored.relations == obj.relations
        assert restored.summary == obj.summary
        assert restored.explanation == obj.explanation
        assert restored.examples == obj.examples
        assert restored.confidence == obj.confidence
        assert restored.consolidation == obj.consolidation
        assert restored.state == obj.state
        assert restored.level == obj.level
        assert restored.origin == obj.origin
        assert restored.timestamp == obj.timestamp
        assert restored.source_documents == obj.source_documents
        assert restored.version == obj.version
        assert restored.evolution == obj.evolution

    def test_json_serializable_dict(self):
        import json
        data = _sample().to_dict()
        # il contratto di persistenza è JSON-serializzabile
        payload = json.dumps(data)
        restored = KnowledgeObject(**json.loads(payload))
        assert restored.title == "python"
        assert restored.consolidation == 90.0

    def test_store_roundtrip_and_lookup(self):
        store = KnowledgeObjectStore()
        store.add_or_integrate(_sample(title="python"))
        found = store.get_by_title("python")
        assert found is not None
        assert found.domain == "python"
        assert found.consolidation == 90.0
        # search by title sub-string
        assert [o.title for o in store.search("python")] == ["python"]

    def test_recompute_keeps_roundtrip_contract(self):
        obj = _sample(confidence=0.5, consolidation=50.0, state="emergente")
        obj._recompute()
        restored = KnowledgeObject(**obj.to_dict())
        assert restored.confidence == obj.confidence
        assert restored.consolidation == obj.consolidation
        assert restored.state == obj.state
        assert restored.level == obj.level

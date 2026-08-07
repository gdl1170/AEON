"""KnowledgeObject + KnowledgeObjectStore + knowledge_levels tests.

Verifies the structured knowledge record (spec v6.0 s.2), the
confronta→integra→versiona→ricalcola cycle (s.17) and the 7-level
cognitive scale (s.1).
"""

import numpy as np
import pytest

from core.knowledge_levels import (
    COGNITIVE_LEVEL_COMPETENCE,
    COGNITIVE_LEVEL_CONCEPT,
    COGNITIVE_LEVEL_DOCUMENT,
    COGNITIVE_LEVEL_KNOWLEDGE,
    COGNITIVE_LEVEL_META,
    COGNITIVE_LEVEL_RELATION,
    COGNITIVE_LEVEL_VOCABULARY,
    STATE_CONSOLIDATED,
    STATE_EMERGENT,
    STATE_EXPERT,
    STATE_FORGOTTEN,
    STATE_LEARNING,
    STATE_OBSOLETE,
    consolidation_pct,
    consolidation_state,
    level_from_abstraction,
    level_from_domain_level,
    level_rank,
)
from core.knowledge_object import KnowledgeObject, KnowledgeObjectStore


class TestKnowledgeLevels:
    def test_seven_levels_in_order(self):
        assert level_rank(COGNITIVE_LEVEL_DOCUMENT) == 0
        assert level_rank(COGNITIVE_LEVEL_VOCABULARY) == 1
        assert level_rank(COGNITIVE_LEVEL_CONCEPT) == 2
        assert level_rank(COGNITIVE_LEVEL_RELATION) == 3
        assert level_rank(COGNITIVE_LEVEL_KNOWLEDGE) == 4
        assert level_rank(COGNITIVE_LEVEL_COMPETENCE) == 5
        assert level_rank(COGNITIVE_LEVEL_META) == 6

    def test_mapping_from_existing_scales(self):
        assert level_from_abstraction("token") == COGNITIVE_LEVEL_VOCABULARY
        assert level_from_abstraction("term") == COGNITIVE_LEVEL_VOCABULARY
        assert level_from_abstraction("concept") == COGNITIVE_LEVEL_CONCEPT
        assert level_from_abstraction("knowledge") == COGNITIVE_LEVEL_KNOWLEDGE
        assert level_from_domain_level("memoria") == COGNITIVE_LEVEL_CONCEPT
        assert level_from_domain_level("conoscenza") == COGNITIVE_LEVEL_KNOWLEDGE
        assert level_from_domain_level("capacita") == COGNITIVE_LEVEL_COMPETENCE

    def test_consolidation_states(self):
        assert consolidation_state(0.1) == STATE_EMERGENT
        assert consolidation_state(0.4) == STATE_LEARNING
        assert consolidation_state(0.7) == STATE_CONSOLIDATED
        assert consolidation_state(0.9, verified=True) == STATE_EXPERT
        assert consolidation_state(0.9, obsolete=True) == STATE_OBSOLETE
        assert consolidation_state(0.9, forgotten=True) == STATE_FORGOTTEN

    def test_consolidation_pct(self):
        assert consolidation_pct(0.5) == 50.0
        assert consolidation_pct(0.8, access_count=20, verified=True) == 95.0
        assert consolidation_pct(0.2, access_count=0) == 20.0


class TestKnowledgeObject:
    def test_full_fieldset(self):
        obj = KnowledgeObject(
            id="ko1",
            title="Python",
            domain="programmazione",
            concepts=["classi", "funzioni"],
            vocabulary=["def", "return"],
            relations=[{"source": "Python", "relation": "usa", "target": "classi"}],
            summary="Conoscenza su Python",
            explanation="Python usa classi",
            examples=["esempio"],
            confidence=0.7,
            source_documents=[{"title": "doc1", "source": "web"}],
        )
        data = obj.to_dict()
        assert data["id"] == "ko1"
        assert data["title"] == "Python"
        assert data["concepts"] == ["classi", "funzioni"]
        assert data["relations"][0]["relation"] == "usa"
        assert data["version"] == 1
        assert "source_documents" in data
        assert "evolution" in data

    def test_integrate_versions_and_recomputes(self):
        store = KnowledgeObjectStore()
        first = store.create(
            title="Python",
            domain="programmazione",
            concepts=["variabili"],
            confidence=0.5,
            source_documents=[{"title": "doc1", "source": "web"}],
        )
        second = store.create(
            title="Python",
            domain="programmazione",
            concepts=["classi", "OOP"],
            relations=[{"source": "Python", "relation": "usa", "target": "classi"}],
            confidence=0.6,
            source_documents=[{"title": "doc2", "source": "web"}],
        )
        assert second.id == first.id
        assert second.version == 2
        assert "classi" in second.concepts
        assert len(second.relations) == 1
        assert second.consolidation > 50.0
        assert second.evolution[-1]["type"] == "integrazione"

    def test_integrate_without_new_data_keeps_version(self):
        store = KnowledgeObjectStore()
        store.create(title="Python", concepts=["a"], confidence=0.5)
        dup = store.create(title="Python", concepts=["a"], confidence=0.5)
        assert dup.version == 1

    def test_recompute_promotes_to_knowledge_level(self):
        store = KnowledgeObjectStore()
        obj = store.create(
            title="Python",
            domain="programmazione",
            concepts=["variabili", "liste", "funzioni", "classi"],
            relations=[
                {"source": "Python", "relation": "usa", "target": "classi"},
                {"source": "classe", "relation": "contiene", "target": "metodi"},
            ],
            confidence=0.7,
            source_documents=[{"title": "d1", "source": "web"}],
        )
        assert obj.level == COGNITIVE_LEVEL_KNOWLEDGE

    def test_mark_obsolete(self):
        store = KnowledgeObjectStore()
        obj = store.create(title="Python", concepts=["a"], confidence=0.7)
        obj.mark_obsolete("superato")
        assert obj.state == STATE_OBSOLETE

    def test_store_crud_and_search(self):
        store = KnowledgeObjectStore()
        store.create(title="Python", domain="programmazione", concepts=["classi"], confidence=0.6)
        store.create(title="Java", domain="programmazione", concepts=["classi"], confidence=0.5)
        store.create(title="Politica", domain="attualita", concepts=["governo"], confidence=0.4)
        assert store.counts()["total"] == 3
        assert len(store.list(domain="programmazione")) == 2
        assert len(store.search("Python")) == 1
        assert store.get_by_title("python") is not None
        obj = store.get(store.list()[0].id)
        assert obj is not None

    def test_unknown_object_id_returns_none(self):
        store = KnowledgeObjectStore()
        assert store.get("nope") is None

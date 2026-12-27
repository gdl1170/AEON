"""Self-knowledge ranking tests (spec v6.0 s.15).

Queries like "quali sono i tuoi domini più sviluppati", "concetto più
evoluto", "quali relazioni hai creato", "quali competenze possiedi",
"conoscenza più consolidata", "quali documenti hai usato" are detected
and answered from real internal data only.
"""


from core.cognitive.self_knowledge import (
    SELF_KNOWLEDGE_RANKING,
    MetaCognitiveQueryDetector,
    SelfKnowledgeLayer,
)


class _FakeConsolidated:
    def __init__(self, items):
        self.items = {f"i{i}": it for i, it in enumerate(items)}


class _FakeEphemeral:
    def __init__(self, items):
        self.items = list(items)


class _FakeMemory:
    def __init__(self, consolidated=None, ephemeral=None):
        self.consolidated = _FakeConsolidated(consolidated or [])
        self.ephemeral = _FakeEphemeral(ephemeral or [])


class _FakeConcept:
    def __init__(self, label, confidence=0.8, stability=0.5):
        self.linguistic_name = label
        self.label = label
        self.confidence = confidence
        self.stability = stability
        self.is_emergent = False
        self.formed_at = 0.0


class _FakeConcepts:
    def __init__(self, items):
        self.concepts = {f"c{i}": c for i, c in enumerate(items)}


class _FakeNode:
    def __init__(self, label, node_id):
        self.label = label
        self.id = node_id


class _FakeKG:
    def __init__(self, nodes, edges=0):
        self.nodes = {n.id: n for n in nodes}
        self.edges = [object() for _ in range(edges)]


class TestRankingDetection:
    def _detector(self):
        return MetaCognitiveQueryDetector(embed_fn=None)

    def test_detects_most_developed_domains(self):
        cat, conf, terms = self._detector().detect("quali sono i tuoi domini più sviluppati")
        assert cat == SELF_KNOWLEDGE_RANKING
        assert conf > 0.3
        assert terms

    def test_detects_most_evolved_concept(self):
        cat, conf, _ = self._detector().detect("qual è il tuo concetto più evoluto")
        assert cat == SELF_KNOWLEDGE_RANKING

    def test_detects_relations_created(self):
        cat, conf, _ = self._detector().detect("quali relazioni hai creato")
        assert cat == SELF_KNOWLEDGE_RANKING

    def test_detects_competences(self):
        cat, conf, _ = self._detector().detect("quali competenze possiedi")
        assert cat == SELF_KNOWLEDGE_RANKING

    def test_detects_most_consolidated(self):
        cat, conf, _ = self._detector().detect("qual è la tua conoscenza più consolidata")
        assert cat == SELF_KNOWLEDGE_RANKING

    def test_detects_source_documents(self):
        cat, conf, _ = self._detector().detect("quali documenti hanno creato questa conoscenza")
        assert cat == SELF_KNOWLEDGE_RANKING


class TestRankingAnswer:
    def _layer(self, with_store=True):
        memory = _FakeMemory()
        layer = SelfKnowledgeLayer(
            memory=memory,
            concept_formation=_FakeConcepts([
                _FakeConcept("python", confidence=0.9, stability=0.8),
                _FakeConcept("classe", confidence=0.5, stability=0.2),
            ]),
            knowledge_graph=_FakeKG([_FakeNode("python", "n1")], edges=3),
        )
        if with_store:
            from core.knowledge_object import KnowledgeObjectStore
            store = KnowledgeObjectStore()
            store.create(
                title="Python",
                domain="programmazione",
                concepts=["variabili", "liste", "funzioni", "classi", "oop"],
                relations=[{"source": "Python", "relation": "usa", "target": "classi"},
                           {"source": "classe", "relation": "contiene", "target": "metodi"}],
                confidence=0.82,
                source_documents=[{"title": "documento python.pdf", "source": "web"}],
            )
            layer.knowledge_object_store = store
        return layer

    def test_answer_contains_ranking_sections(self):
        layer = self._layer()
        response = layer.answer("quali sono i tuoi domini più sviluppati")
        assert response is not None
        assert response.category == SELF_KNOWLEDGE_RANKING
        text = response.answer
        assert "Domini conosciuti" in text
        assert "Python" in text
        assert "Conoscenza consolidata verificata" in text
        assert "Documenti" in text
        assert response.confidence > 0.3

    def test_answer_mentions_consolidated_level(self):
        layer = self._layer()
        response = layer.answer("qual è la tua conoscenza più consolidata")
        assert response is not None
        assert "Conoscenza consolidata verificata" in response.answer
        assert "Python" in response.answer
        assert "%" in response.answer

    def test_relations_line_declares_snapshot_not_delta(self):
        # The count is len(kg.edges): a SNAPSHOT of the graph, not a per-run
        # delta. The label must not claim creation ("Relazioni create").
        layer = self._layer()
        text = layer.answer("quali relazioni hai creato").answer
        assert "Relazioni nel grafo (istantanea)" in text
        assert "Relazioni create" not in text

    def test_answer_without_store_falls_back_to_memory(self):
        layer = self._layer(with_store=False)
        response = layer.answer("quali competenze possiedi")
        assert response is not None
        assert response.category == SELF_KNOWLEDGE_RANKING

    def test_non_self_query_returns_none(self):
        layer = self._layer()
        assert layer.answer("qual è la capitale dell'Italia") is None

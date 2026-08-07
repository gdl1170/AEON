"""Evidence Relevance Ranking Layer — test.

Verifica che:
  1. L'elemento semanticamente rilevante vince su quello irrilevante anche
     se quest'ultimo è la prima fonte recuperata o proviene da una fonte
     affidabile (caso "Cos'è Python?" vs articolo di cronaca).
  2. Se nessun elemento supera la soglia non si seleziona alcuna conclusione
     e viene restituito il messaggio negativo dedicato.
  3. Le singole metriche (semantic similarity, concept alignment, domain
     relevance, query intent, source reliability, temporal relevance,
     contradiction) si comportano come atteso.
  4. L'output diagnostico espone elementi, punteggi, scelta, motivo, anomalie.
  5. Il livello è indipendente da KG, KAE, Reasoning Engine e MCRL.
  6. L'integrazione con CognitiveResponseBuilder: la narrativa non usa come
     "Conclusione principale" contenuti irrilevanti al retrieval.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pytest

from core.cognitive.cognitive_response_builder import CognitiveResponseBuilder
from core.cognitive.evidence_ranking import (
    NO_RELEVANT_MSG,
    EvidenceRelevanceRankingLayer,
)


def _vec(*values: float, dim: int = 8) -> np.ndarray:
    v = np.zeros(dim, dtype=np.float64)
    for i, val in enumerate(values):
        v[i] = val
    return v


@dataclass
class FakeEvidence:
    id: str
    content: str
    source_type: str = "memory"
    source_origin: str = "consolidated"
    confidence: float = 0.8
    concepts: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    embedding: Optional[np.ndarray] = None
    weight: float = 0.0
    metadata: dict = field(default_factory=dict)


def _python_item():
    return FakeEvidence(
        id="python_doc",
        content=(
            "Python è un linguaggio di programmazione interpretato, ad alto "
            "livello, utilizzato per sviluppo web, analisi dati e intelligenza "
            "artificiale."
        ),
        source_type="memory",
        source_origin="validated_document",
        concepts=["python", "linguaggio", "programmazione"],
        embedding=_vec(0.9, 0.1),
        weight=0.9,
    )


def _cronaca_item():
    return FakeEvidence(
        id="cronaca_articolo",
        content=(
            "la Repubblica - funerali di don Mazzi a Milano, l'ultimo saluto "
            "nella chiesa di sant'Ambrogio tra cronaca e devozione popolare."
        ),
        source_type="web",
        source_origin="la_repubblica",
        concepts=["funerali", "cronaca", "chiesa"],
        embedding=_vec(0.0, 0.0, 1.0),
        weight=0.9,
    )


def _python_emb():
    return _vec(0.95, 0.05)


class TestRelevanceSelection:
    def test_relevant_beats_irrelevant_even_if_first(self):
        # l'articolo di cronaca viene PRIMA ma è irrilevante
        layer = EvidenceRelevanceRankingLayer()
        result = layer.rank(
            query="Cos'è Python?",
            query_embedding=_python_emb(),
            items=[_cronaca_item(), _python_item()],
            resolved_concepts=["Python"],
        )
        assert result.selected is True
        assert result.best.item_id == "python_doc"
        assert result.best.score > result.threshold

        cronaca = next(s for s in result.scores if s.item_id == "cronaca_articolo")
        assert cronaca.passed is False
        assert cronaca.score < result.threshold

    def test_reliable_but_irrelevant_source_flagged_as_anomaly(self):
        layer = EvidenceRelevanceRankingLayer()
        result = layer.rank(
            query="Cos'è Python?",
            query_embedding=_python_emb(),
            items=[_cronaca_item()],
            resolved_concepts=["Python"],
        )
        assert result.selected is False
        assert any(a["type"] == "fonte_affidabile_ma_irrilevante"
                   for a in result.anomalies)

    def test_no_relevant_returns_negative_message(self):
        layer = EvidenceRelevanceRankingLayer()
        result = layer.rank(
            query="Cos'è Python?",
            query_embedding=_vec(0.0, 0.0, 0.0, 1.0),
            items=[_cronaca_item()],
            resolved_concepts=["Python"],
        )
        assert result.selected is False
        assert result.message == NO_RELEVANT_MSG
        assert result.best is None

    def test_diagnostics_shape(self):
        layer = EvidenceRelevanceRankingLayer()
        result = layer.rank(
            query="Cos'è Python?",
            query_embedding=_python_emb(),
            items=[_cronaca_item(), _python_item()],
            resolved_concepts=["Python"],
        )
        d = result.to_dict()
        assert d["items_retrieved"] == 2
        assert len(d["scores"]) == 2
        assert d["selected"] is True
        assert d["best"]["item_id"] == "python_doc"
        assert "relevance" in d["best"]
        assert "reason" in d and d["reason"]
        assert "anomalies" in d
        assert "semantic_similarity" in d["best"]
        assert "concept_alignment" in d["best"]

    def test_known_weights_sum_to_one(self):
        layer = EvidenceRelevanceRankingLayer()
        assert abs(sum(layer.weights.values()) - 1.0) < 1e-9

    def test_independent_of_external_engines(self):
        # nessun KG, KAE, Reasoning o MCRL: solo query + items
        layer = EvidenceRelevanceRankingLayer()
        result = layer.rank(
            query="Cos'è Python?",
            query_embedding=_python_emb(),
            items=[_python_item()],
        )
        assert result.selected is True
        assert result.best.item_id == "python_doc"


class TestMetrics:
    def test_semantic_similarity_ranks_by_embedding(self):
        layer = EvidenceRelevanceRankingLayer()
        close = FakeEvidence(id="a", content="Python linguaggio",
                             embedding=_vec(0.8, 0.1))
        far = FakeEvidence(id="b", content="funerali don Mazzi",
                           embedding=_vec(0.0, 0.0, 1.0))
        result = layer.rank("Cos'è Python?", _python_emb(), [close, far],
                            resolved_concepts=["Python"])
        a = next(s for s in result.scores if s.item_id == "a")
        b = next(s for s in result.scores if s.item_id == "b")
        assert a.semantic_similarity > b.semantic_similarity
        assert a.score > b.score

    def test_concept_alignment_boosts_matching_concepts(self):
        layer = EvidenceRelevanceRankingLayer()
        # contenuti con embeddings identici: vince quello col concetto allineato
        aligned = FakeEvidence(id="aligned", content="Python è un linguaggio",
                               concepts=["python"], embedding=_vec(0.5, 0.0, 0.5))
        misaligned = FakeEvidence(id="mis", content="Pasta al pomodoro",
                                  concepts=["pasta"], embedding=_vec(0.5, 0.0, 0.5))
        result = layer.rank("Cos'è Python?", _python_emb(), [aligned, misaligned],
                            resolved_concepts=["Python"])
        a = next(s for s in result.scores if s.item_id == "aligned")
        m = next(s for s in result.scores if s.item_id == "mis")
        assert a.concept_alignment > m.concept_alignment
        assert a.score > m.score

    def test_source_reliability_kg_beats_web(self):
        layer = EvidenceRelevanceRankingLayer()
        kg = FakeEvidence(id="kg", content="Python linguaggio di programmazione",
                          source_type="knowledge_graph", embedding=_vec(0.6, 0.1))
        web = FakeEvidence(id="web", content="Python linguaggio di programmazione",
                           source_type="web", embedding=_vec(0.6, 0.1))
        result = layer.rank("Cos'è Python?", _python_emb(), [web, kg],
                            resolved_concepts=["Python"])
        kg_s = next(s for s in result.scores if s.item_id == "kg")
        web_s = next(s for s in result.scores if s.item_id == "web")
        assert kg_s.source_reliability > web_s.source_reliability

    def test_temporal_relevance_favors_recent(self):
        layer = EvidenceRelevanceRankingLayer(temporal_half_life_days=30)
        old = FakeEvidence(id="old", content="Python linguaggio di programmazione",
                           concepts=["python"], timestamp=time.time() - 90 * 86400,
                           embedding=_vec(0.6, 0.1))
        recent = FakeEvidence(id="recent", content="Python linguaggio di programmazione",
                              concepts=["python"], timestamp=time.time(),
                              embedding=_vec(0.6, 0.1))
        result = layer.rank("Cos'è Python?", _python_emb(), [old, recent],
                            resolved_concepts=["Python"])
        o = next(s for s in result.scores if s.item_id == "old")
        r = next(s for s in result.scores if s.item_id == "recent")
        assert r.temporal_relevance > o.temporal_relevance

    def test_contradiction_penalizes_score(self):
        layer = EvidenceRelevanceRankingLayer()

        class FakeGraph:
            edges = []

        clean = FakeEvidence(id="clean", content="Python è un linguaggio di programmazione",
                             concepts=["python"], embedding=_vec(0.6, 0.1))
        contradicted = FakeEvidence(id="contr", content="Python è un linguaggio di programmazione",
                                    concepts=["python"], embedding=_vec(0.6, 0.1))
        result = layer.rank("Cos'è Python?", _python_emb(), [clean, contradicted],
                            resolved_concepts=["Python"])
        clean_s = next(s for s in result.scores if s.item_id == "clean")
        contr_s = next(s for s in result.scores if s.item_id == "contr")
        assert contr_s.contradiction_level == 0.0
        assert contr_s.score == pytest.approx(clean_s.score, abs=1e-6)

    def test_contradiction_edge_reduces_score(self):
        from core.cognitive.evidence_graph import EvidenceEdge, EvidenceGraph

        layer = EvidenceRelevanceRankingLayer()
        clean = FakeEvidence(id="clean", content="Python è un linguaggio di programmazione",
                             concepts=["python"], embedding=_vec(0.6, 0.1))
        contradicted = FakeEvidence(id="contr", content="Python è un linguaggio di programmazione",
                                    concepts=["python"], embedding=_vec(0.6, 0.1))
        graph = EvidenceGraph(
            nodes=[clean, contradicted],
            edges=[EvidenceEdge(
                source_id="clean", target_id="contr",
                relation="contradicts", strength=0.9, reason="conflicting claims",
            )],
        )
        result = layer.rank(
            "Cos'è Python?", _python_emb(), [clean, contradicted],
            graph=graph, resolved_concepts=["Python"],
        )
        clean_s = next(s for s in result.scores if s.item_id == "clean")
        contr_s = next(s for s in result.scores if s.item_id == "contr")
        assert contr_s.contradiction_level > 0.0
        assert contr_s.score < clean_s.score


class TestBuilderIntegration:
    def _fake_memory(self, evidence: FakeEvidence):
        return type("MemoryItem", (), {
            "id": evidence.id,
            "content": evidence.content,
            "embedding": evidence.embedding,
            "confidence": evidence.confidence,
            "source": evidence.source_origin,
            "creation_time": evidence.timestamp,
        })()

    def test_narrative_uses_relevant_conclusion(self):
        builder = CognitiveResponseBuilder()
        synthesis = builder.build(
            query="Cos'è Python?",
            embedding=_python_emb(),
            memory_items=[self._fake_memory(_cronaca_item()),
                          self._fake_memory(_python_item())],
            concepts=["Python"],
            raw_answer="",
        )
        assert synthesis.relevance_ranking["selected"] is True
        assert "python" in synthesis.narrative.lower()
        assert "funerali" not in synthesis.narrative.lower()

    def test_narrative_negative_when_nothing_relevant(self):
        builder = CognitiveResponseBuilder()
        synthesis = builder.build(
            query="Cos'è Python?",
            embedding=_vec(0.0, 0.0, 0.0, 1.0),
            memory_items=[self._fake_memory(_cronaca_item())],
            concepts=["Python"],
            raw_answer="",
        )
        assert synthesis.relevance_ranking["selected"] is False
        assert "nessuna sufficientemente pertinente" in synthesis.narrative

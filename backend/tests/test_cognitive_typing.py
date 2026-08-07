"""Tests for the cognitive typing refactoring (additive, conservative).

Covers: artifact types, promotion rules, unified source classification,
artifact metadata, confidence breakdown extension, composer learning
signals, curiosity grounding filter and observatory artifact recording.
"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.cognitive.typing import (  # noqa: E402
    CognitiveArtifactType,
    PROMOTION_ORDER,
    TEMPORARY_SOURCES,
    ArtifactMetadata,
    annotate,
    can_promote,
    classify_source,
    is_temporary_source,
    next_stage,
)
from core.cognitive.response_composer import (  # noqa: E402
    CognitiveComposition,
    compose,
)
from core.cognitive.confidence_engine import ConfidenceEngine  # noqa: E402


class TestPromotionRules:
    def test_pipeline_order(self):
        assert [t.value for t in PROMOTION_ORDER] == [
            "observation",
            "pattern",
            "candidate_knowledge",
            "validated_knowledge",
            "knowledge",
        ]

    def test_no_skipping(self):
        assert next_stage(CognitiveArtifactType.OBSERVATION) == CognitiveArtifactType.PATTERN
        assert next_stage(CognitiveArtifactType.PATTERN) == CognitiveArtifactType.CANDIDATE_KNOWLEDGE
        assert next_stage(CognitiveArtifactType.CANDIDATE_KNOWLEDGE) == CognitiveArtifactType.VALIDATED_KNOWLEDGE
        assert next_stage(CognitiveArtifactType.VALIDATED_KNOWLEDGE) == CognitiveArtifactType.KNOWLEDGE
        assert next_stage(CognitiveArtifactType.KNOWLEDGE) is None
        assert can_promote(CognitiveArtifactType.OBSERVATION)
        assert can_promote(CognitiveArtifactType.CANDIDATE_KNOWLEDGE)
        assert can_promote(CognitiveArtifactType.VALIDATED_KNOWLEDGE)
        assert not can_promote(CognitiveArtifactType.KNOWLEDGE)

    def test_pattern_only_kae(self):
        assert not can_promote(CognitiveArtifactType.PATTERN)
        assert not can_promote(CognitiveArtifactType.PATTERN, "curiosity_engine")
        assert can_promote(CognitiveArtifactType.PATTERN, "knowledge_acquisition_engine")

    @pytest.mark.parametrize("t", [
        CognitiveArtifactType.RESPONSE,
        CognitiveArtifactType.RETRIEVAL_CONTEXT,
        CognitiveArtifactType.EPISODIC_MEMORY,
        CognitiveArtifactType.CACHE,
    ])
    def test_never_promotable(self, t):
        assert not can_promote(t)
        assert next_stage(t) is None


class TestSourceClassification:
    def test_temporary_sources_are_context(self):
        for s in ("conversation", "conversazioni", "llm_answer", "cache",
                  "memory_ephemeral", "user_statement", "working_memory"):
            assert classify_source(s) == "context"
            assert is_temporary_source(s)

    def test_documentary_sources_are_evidence(self):
        for s in ("manual_pdf", "document.docx", "articolo_peer_review",
                  "repository_github", "dataset", "database_schema"):
            assert classify_source(s) == "evidence"

    def test_learning_signals(self):
        for s in ("pattern", "hypothesis", "curiosity", "knowledge_gap"):
            assert classify_source(s) == "learning_signal"

    def test_shared_sets_identical(self):
        import core.cognitive_router as router
        import core.cognitive.response_composer as composer
        assert router._EVIDENCE_SOURCE_NAMES == TEMPORARY_SOURCES
        assert composer._TEMPORARY_SOURCES == TEMPORARY_SOURCES


class TestArtifactMetadata:
    def test_annotate_additive(self):
        item = {"source": "manual_pdf", "confidence": 0.8}
        annotate(item, CognitiveArtifactType.VALIDATED_KNOWLEDGE,
                 producer="semantic_query_understanding", memory="knowledge_graph",
                 validation_level="validated")
        assert item["source"] == "manual_pdf"
        md = item["cognitive_metadata"]
        assert md["artifact_type"] == "validated_knowledge"
        assert md["producer"] == "semantic_query_understanding"
        assert md["validation_level"] == "validated"
        assert md["confidence"] == 0.8
        assert md["provenance"] == "manual_pdf"

    def test_artifact_metadata_to_dict(self):
        md = ArtifactMetadata(CognitiveArtifactType.RESPONSE, producer="ask",
                              confidence=0.42)
        d = md.to_dict()
        assert d["artifact_type"] == "response"
        assert d["producer"] == "ask"
        assert d["confidence"] == 0.42


class TestConfidenceExtension:
    def test_new_fields_present_with_defaults(self):
        from core.cognitive.confidence_engine import ConfidenceBreakdown
        b = ConfidenceBreakdown()
        assert b.documentary_confidence == 0.0
        assert b.kg_confidence == 0.0
        assert b.inferential_confidence == 0.0
        assert b.response_confidence == 0.0
        d = b.to_dict()
        for k in ("documentary_confidence", "kg_confidence",
                  "inferential_confidence", "response_confidence"):
            assert k in d

    def test_compute_derives_levels_without_touching_overall(self):
        engine = ConfidenceEngine()
        b = engine.compute(
            np.zeros(16),
            [],
            kg_nodes=[],
            concepts=[],
            knowledge_available=False,
        )
        assert b.overall <= 0.15
        assert 0.0 <= b.response_confidence == b.overall
        assert 0.0 <= b.documentary_confidence <= 1.0
        assert 0.0 <= b.kg_confidence <= 1.0
        assert b.inferential_confidence == 0.0  # no reasoning performed


class TestComposerLearningSignals:
    def test_learning_signals_separated_from_evidence(self):
        router_result = {
            "confidence": 0.3,
            "answer": "Non lo so.",
            "unresolved_terms": ["rmi"],
            "registered_knowledge_gaps": ["gap_1"],
            "context": [],
            "evidence": [],
            "source_trace": [],
        }
        comp = compose(router_result, query="cos'è rmi?", question_type="knowledge")
        assert isinstance(comp, CognitiveComposition)
        types = [s.get("type") for s in comp.learning_signals]
        assert "knowledge_gap" in types
        assert "unresolved_term" in types
        for s in comp.learning_signals:
            md = s.get("cognitive_metadata", {})
            assert md.get("artifact_type") == "learning_signal"
        assert "learning_signals" in comp.to_dict()


class TestCuriosityGrounding:
    def _fake_memory(self):
        class FakeItem:
            def __init__(self, content, source, confidence=0.7):
                self.content = content
                self.source = source
                self.confidence = confidence
                self.embedding = np.zeros(16)

        class FakeMem:
            def __init__(self, items):
                self.items = items

            def retrieve(self, embedding, top_k=5):
                return self.items[:top_k]

        return FakeMem([
            FakeItem("conversazione effimera con l'utente", "conversation"),
            FakeItem("risposta generata dal sistema", "llm_answer"),
            FakeItem("documento tecnico di calibrazione quantistica", "manual_pdf"),
            FakeItem("ipotesi non verificata sul campo magnetico", "hypothesis"),
        ])

    def test_grounded_items_filters_episodic(self):
        from core.curiosity_engine import CuriosityEngine
        ce = CuriosityEngine(memory=self._fake_memory(), embed_fn=lambda t: np.zeros(16))
        kept = ce._grounded_items(ce.memory.retrieve(np.zeros(16), top_k=8))
        sources = sorted(getattr(i, "source", "") for i in kept)
        assert sources == ["hypothesis", "manual_pdf"]
        assert all(s not in sources for s in ("conversation", "llm_answer"))

    def test_generate_with_grounded_topics(self):
        from core.curiosity_engine import CuriosityEngine
        ce = CuriosityEngine(memory=self._fake_memory(), embed_fn=lambda t: np.zeros(16))
        qs = ce.generate_internal_questions(
            np.zeros(16), "contesto di prova", max_questions=2,
            grounded_topics=["calibrazione quantistica"],
        )
        assert len(qs) <= 2
        all_topics = " ".join(qs).lower()
        assert "conversazione" not in all_topics
        assert "risposta" not in all_topics

    def test_generate_without_grounding_keeps_legacy_behavior(self):
        from core.curiosity_engine import CuriosityEngine
        ce = CuriosityEngine(memory=self._fake_memory(), embed_fn=lambda t: np.zeros(16))
        qs = ce.generate_internal_questions(np.zeros(16), "contesto di prova", max_questions=1)
        assert isinstance(qs, list)


class TestObservatoryArtifacts:
    def test_record_and_read_artifact(self):
        from core.observatory import AEONObservatory
        obs = AEONObservatory()
        eid = obs.record_artifact({
            "source": "manual_pdf",
            "confidence": 0.7,
            "cognitive_metadata": {
                "artifact_type": "validated_knowledge",
                "producer": "semantic_query_understanding",
                "memory": "knowledge_graph",
                "validation_level": "validated",
                "confidence": 0.7,
                "provenance": "manual_pdf",
            },
        })
        assert eid
        arts = obs.get_artifact_trajectory()
        assert len(arts) >= 1
        assert arts[-1]["artifact_type"] == "validated_knowledge"
        assert arts[-1]["producer"] == "semantic_query_understanding"
        assert arts[-1]["provenance"] == "manual_pdf"

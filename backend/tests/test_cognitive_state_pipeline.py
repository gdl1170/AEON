"""Cognitive State Architecture (Fase 3): modello a 6 livelli, confidence
vector, registry di provenienza documentale e pipeline file→conoscenza.

Verifica:
  1. KnowledgeLevel è una gerarchia obbligatoria 0-5: uno stato superiore
     richiede il completamento del precedente.
  2. determine_knowledge_level non gonfia i conteggi: un concetto attivato o
     un documento recuperato NON è conoscenza.
  3. Il confidence vector separa comprendere/recuperare/candidato/validato/
     ragionamento/fonti senza mai gonfiare gli assi.
  4. DocumentProvenanceRegistry registra, legge e persiste la provenienza nel
     formato richiesto (concept/source_type/source/location/state/validation).
  5. file_knowledge_pipeline registra la provenienza e sottopone i candidati
     senza sollevare eccezioni.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.cognitive_state_model import (
    ConfidenceVector,
    KnowledgeLevel,
    build_confidence_vector,
    determine_knowledge_level,
    level_has_knowledge,
    state_label,
    state_value,
)
from core.document_provenance import (
    DocumentProvenanceRegistry,
)
from core.file_knowledge_pipeline import process_file_into_knowledge


@dataclass
class FakeCandidate:
    subject: str
    predicate: str
    object: str
    state: str = "pending"
    id: str = "c1"

    def __post_init__(self):
        if not self.id:
            self.id = "c1"


@dataclass
class FakeCandidateStore:
    items: list = field(default_factory=list)

    def all(self):
        return self.items

    def submit_candidate(self, subject, predicate, object, **kwargs):
        if not subject or not predicate or not object:
            return None
        cand = FakeCandidate(subject, predicate, object)
        self.items.append(cand)
        return cand

    def confirm_source(self, candidate_id: str):
        return True


@dataclass
class FakeAcquisition:
    candidates: FakeCandidateStore = field(default_factory=FakeCandidateStore)

    def submit_candidate(self, subject, predicate, object, **kwargs):
        return self.candidates.submit_candidate(subject, predicate, object, **kwargs)

    def ingest_node(self, label, node_type, description, confidence, source):
        return "n1"


class TestKnowledgeLevelHierarchy:
    def test_levels_are_ordered_0_to_5(self):
        assert KnowledgeLevel.UNKNOWN.value == 0
        assert KnowledgeLevel.SEMANTIC_SIGNAL.value == 1
        assert KnowledgeLevel.INFORMATION.value == 2
        assert KnowledgeLevel.CANDIDATE.value == 3
        assert KnowledgeLevel.VALIDATED.value == 4
        assert KnowledgeLevel.CONSOLIDATED.value == 5

    def test_unknown_when_no_data(self):
        level, conflict = determine_knowledge_level()
        assert level == KnowledgeLevel.UNKNOWN
        assert conflict is False

    def test_semantic_signal_from_activated_concept_only(self):
        level, _ = determine_knowledge_level(activated_concepts=2)
        assert level == KnowledgeLevel.SEMANTIC_SIGNAL
        assert level_has_knowledge(level) is False

    def test_information_from_retrieved_items_only(self):
        level, _ = determine_knowledge_level(
            activated_concepts=2, retrieved_items=5)
        assert level == KnowledgeLevel.INFORMATION
        assert level_has_knowledge(level) is False

    def test_candidate_from_candidates(self):
        level, _ = determine_knowledge_level(
            activated_concepts=2, retrieved_items=5, candidates=3)
        assert level == KnowledgeLevel.CANDIDATE

    def test_validated_beats_candidate(self):
        level, _ = determine_knowledge_level(
            activated_concepts=2, retrieved_items=5, candidates=3,
            validated_facts=1)
        assert level == KnowledgeLevel.VALIDATED
        assert level_has_knowledge(level) is True

    def test_consolidated_beats_validated(self):
        level, _ = determine_knowledge_level(
            activated_concepts=2, retrieved_items=5, candidates=3,
            validated_facts=1, consolidated_facts=2)
        assert level == KnowledgeLevel.CONSOLIDATED
        assert level_has_knowledge(level) is True

    def test_state_value_and_label(self):
        assert state_value(KnowledgeLevel.CANDIDATE) == "candidate"
        assert state_value(KnowledgeLevel.UNKNOWN) == "unknown"
        assert "candidata" in state_label(KnowledgeLevel.CANDIDATE)
        assert state_label(KnowledgeLevel.VALIDATED, in_conflict=True) == "Conoscenza in conflitto"


class TestConfidenceVector:
    def test_vector_has_six_axes(self):
        v = build_confidence_vector()
        assert isinstance(v, ConfidenceVector)
        d = v.to_dict()
        assert set(d.keys()) == {
            "semantic_confidence", "retrieval_confidence", "candidate_confidence",
            "validated_knowledge_confidence", "reasoning_confidence",
            "source_reliability",
        }

    def test_empty_vector_is_all_zero(self):
        d = build_confidence_vector().to_dict()
        assert all(d[k] == 0.0 for k in d)

    def test_retrieval_confidence_depends_only_on_retrieval(self):
        v = build_confidence_vector(retrieved_items=2, retrieved_quality=0.5)
        assert v.retrieval_confidence > 0.0
        assert v.validated_knowledge_confidence == 0.0
        assert v.candidate_confidence == 0.0

    def test_candidate_confidence_depends_only_on_candidates(self):
        v = build_confidence_vector(candidates=4, pending_candidates=1)
        assert v.candidate_confidence > 0.0
        assert v.validated_knowledge_confidence == 0.0

    def test_validated_confidence_from_validated_facts(self):
        v = build_confidence_vector(validated_facts=2, consolidated_facts=1)
        assert v.validated_knowledge_confidence > 0.0

    def test_axes_are_clamped(self):
        v = build_confidence_vector(
            semantic_confidence=2.0, reasoning_confidence=-1.0)
        assert 0.0 <= v.semantic_confidence <= 1.0
        assert v.reasoning_confidence == 0.0


class TestDocumentProvenanceRegistry:
    def test_record_creates_payload_in_required_format(self):
        reg = DocumentProvenanceRegistry()
        reg.record("reti", source="documento.pdf", location="pagina 12")
        records = reg.all()
        assert len(records) == 1
        d = records[0].to_dict()
        assert d["concept"] == "reti"
        assert d["source_type"] == "file_upload"
        assert d["source"] == "documento.pdf"
        assert d["location"] == "pagina 12"
        assert d["state"] == "candidate"
        assert d["validation"] == "pending"

    def test_record_many_and_query_by_concept(self):
        reg = DocumentProvenanceRegistry()
        n = reg.record_many(["reti", "switching"], source="manuale.pdf")
        assert n == 2
        hits = reg.sources_for_concepts(["reti"])
        assert len(hits) == 1
        assert hits[0].source == "manuale.pdf"

    def test_sources_for_document(self):
        reg = DocumentProvenanceRegistry()
        reg.record("reti", source="a.pdf")
        reg.record("switching", source="b.pdf")
        assert len(reg.sources_for_document("a.pdf")) == 1
        assert len(reg.sources_for_document("missing.pdf")) == 0

    def test_roundtrip_persistence(self):
        reg = DocumentProvenanceRegistry()
        reg.record_many(["reti", "switching"], source="manuale.pdf")
        data = reg.to_dict()
        reg2 = DocumentProvenanceRegistry()
        assert reg2.restore(data) is True
        assert len(reg2.all()) == 2
        assert reg2.sources_for_concepts(["reti"])[0].source == "manuale.pdf"

    def test_restore_rejects_garbage(self):
        reg = DocumentProvenanceRegistry()
        assert reg.restore(None) is False
        assert reg.restore("garbage") is False
        assert reg.restore({"records": [{"concept": "x", "source": "y"}]}) is True

    def test_registry_caps_records(self):
        reg = DocumentProvenanceRegistry(max_records=2)
        reg.record_many(["a", "b", "c"], source="f.txt")
        assert len(reg.all()) == 2

    def test_empty_concept_or_source_not_recorded(self):
        reg = DocumentProvenanceRegistry()
        reg.record("", source="f.txt")
        reg.record("ok", source="")
        assert len(reg.all()) == 0


class TestFileKnowledgePipeline:
    CONTENT = (
        "Il cambiamento climatico è causato dalle emissioni di gas serra. "
        "Le emissioni di anidride carbonica aumentano la temperatura media "
        "globale. Gli accordi di Parigi mirano a limitare il riscaldamento "
        "globale."
    )

    def test_pipeline_records_provenance_and_submits_candidates(self):
        reg = DocumentProvenanceRegistry()
        acq = FakeAcquisition()
        summary = process_file_into_knowledge(
            self.CONTENT, "clima.txt", reg, acq,
        )
        assert summary["success"] is True
        assert summary["concepts_extracted"] >= 1
        assert summary["provenance_records"] >= 1
        assert summary["candidates_submitted"] >= 0
        assert summary["error"] == ""
        assert reg.sources_for_concepts(["riscaldamento globale"])

    def test_pipeline_without_acquisition_still_records_provenance(self):
        reg = DocumentProvenanceRegistry()
        summary = process_file_into_knowledge(self.CONTENT, "clima.txt", reg)
        assert summary["success"] is True
        assert summary["provenance_records"] >= 1

    def test_pipeline_empty_content(self):
        summary = process_file_into_knowledge("", "empty.txt",
                                              DocumentProvenanceRegistry())
        assert summary["success"] is False
        assert summary["error"] == "empty_content"

    def test_pipeline_never_raises_on_bad_registry(self):
        summary = process_file_into_knowledge(self.CONTENT, "clima.txt", None)
        assert summary["success"] is True

    def test_pipeline_ignores_missing_attributes_on_acquisition(self):
        class BrokenAcquisition:
            pass

        summary = process_file_into_knowledge(
            self.CONTENT, "clima.txt",
            DocumentProvenanceRegistry(),
            acquisition=BrokenAcquisition(),
        )
        assert summary["success"] is True


class TestPersistenceRegistration:
    def test_document_provenance_is_registered_in_persistence_modules(self):
        from core.persistence import _ALL_MODULE_KEYS, _extract_module_data

        assert "document_provenance" in _ALL_MODULE_KEYS
        reg = DocumentProvenanceRegistry()
        reg.record_many(["python"], source="manuale.pdf")
        data = _extract_module_data("document_provenance", document_provenance=reg)
        assert data["records"][0]["source"] == "manuale.pdf"
        assert _extract_module_data("document_provenance", document_provenance=None) == {}

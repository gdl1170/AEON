from __future__ import annotations
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional

from ..models.cognitive_object import CognitiveObject, ObjectType, RelationType, SourceInfo
from ..models.cognitive_state import CognitiveState
from ..models.memory import Memory, MemoryLevel
from ..models.knowledge_graph import KnowledgeGraph

from ..protocol.cognitive_protocol import CognitiveProtocol
from ..protocol.protocol_phases import PhaseResults

from ..ethics.ethical_core import EthicalCore

from .knowledge_models import KnowledgeSourceExperience, SourceMetadata, SourceType, ProcessingStatus
from .document_processor import DocumentProcessor, DocumentFragment
from .concept_extractor import ConceptExtractor, CandidateConcept
from .ontology_builder import OntologyBuilder, OntologyRelation
from .knowledge_validator import KnowledgeValidator, ValidationResult, ConflictInfo
from .consolidation_manager import ConsolidationManager, KnowledgeLevel


@dataclass
class AcquisitionResult:
    source: KnowledgeSourceExperience
    fragments: list[DocumentFragment] = field(default_factory=list)
    candidates: list[CandidateConcept] = field(default_factory=list)
    validated: list[CognitiveObject] = field(default_factory=list)
    rejected: list[CandidateConcept] = field(default_factory=list)
    relations: list[OntologyRelation] = field(default_factory=list)
    integrated_count: int = 0
    success: bool = False
    summary: str = ""

    def to_dict(self) -> dict:
        return {
            "source_id": self.source.metadata.source_id,
            "filename": self.source.metadata.filename,
            "fragments": len(self.fragments),
            "candidates": len(self.candidates),
            "validated": len(self.validated),
            "rejected": len(self.rejected),
            "relations": len(self.relations),
            "integrated": self.integrated_count,
            "success": self.success,
            "summary": self.summary,
        }


class AcquisitionEngine:

    def __init__(
        self,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        memory: Memory,
        state: CognitiveState,
        protocol: CognitiveProtocol,
        ethical: EthicalCore,
    ):
        self.objects = objects
        self.graph = graph
        self.memory = memory
        self.state = state
        self.protocol = protocol
        self.ethical = ethical

        self.doc_processor = DocumentProcessor()
        self.concept_extractor = ConceptExtractor()
        self.ontology_builder = OntologyBuilder()
        self.validator = KnowledgeValidator()
        self.consolidation = ConsolidationManager()

    def acquire(self, source: KnowledgeSourceExperience) -> AcquisitionResult:
        result = AcquisitionResult(source=source)

        self.consolidation.register_source(source)
        source.processing_status = ProcessingStatus.REGISTERED

        fragments = self.doc_processor.process(source)
        result.fragments = fragments

        if not fragments:
            source.processing_status = ProcessingStatus.FAILED
            result.summary = "Nessun frammento estratto"
            return result

        all_candidates: list[CandidateConcept] = []
        for frag in fragments:
            candidates = self.concept_extractor.extract(frag, source.metadata)
            all_candidates.extend(candidates)

        result.candidates = all_candidates

        source.processing_status = ProcessingStatus.CONCEPTS_EXTRACTED

        validated_objects: list[CognitiveObject] = []
        rejected: list[CandidateConcept] = []

        for candidate in all_candidates:
            temp_obj = self._candidate_to_object(candidate, source.metadata)
            validation = self.validator.validate(temp_obj, self.graph, source.metadata.reliability)

            if validation.approved:
                temp_obj.confidence = validation.adjusted_confidence
                validated_objects.append(temp_obj)
            else:
                rejected.append(candidate)

            for warning in validation.warnings:
                pass

        result.validated = validated_objects
        result.rejected = rejected
        source.validated_count = len(validated_objects)

        for obj in validated_objects:
            self.objects[obj.object_id] = obj
            self.graph.add_object(obj)
            self.memory.store(obj.object_id, MemoryLevel.WORKING, obj.confidence, obj.importance)

        source.processing_status = ProcessingStatus.VALIDATED

        all_objects = list(validated_objects)
        existing_objects = [
            o for o in validated_objects
            if any(g_o.object_id != o.object_id for g_o in self.graph.objects.values())
        ]
        relations = self.ontology_builder.build_relations(validated_objects, self.objects)
        result.relations = relations

        for rel in relations:
            obj = self.objects.get(rel.source_id)
            if obj:
                obj.add_relation(rel.target_id, rel.relation_type, rel.weight, rel.confidence)
                self.state.update(relation_count=sum(len(o.relations) for o in self.objects.values()))

        if relations:
            source.processing_status = ProcessingStatus.CONCEPTS_EXTRACTED

        self.consolidation.update_concept_count(source.metadata.source_id, len(validated_objects))

        for obj in validated_objects:
            if obj.confidence > self.consolidation.promotion_confidence_threshold:
                obj_meta = self.graph.get_object(obj.object_id)
                if obj_meta:
                    level = MemoryLevel.SEMANTIC if obj.confidence > 0.6 else MemoryLevel.WORKING
                    self.memory.store(obj.object_id, level, obj.confidence, obj.importance)

        self.consolidation.promote(
            source.metadata.source_id,
            sum(obj.confidence for obj in validated_objects) / max(len(validated_objects), 1),
        )

        result.integrated_count = len(validated_objects)
        self.state.update(
            object_count=len(self.objects),
            average_confidence=sum(o.confidence for o in self.objects.values()) / max(len(self.objects), 1),
            average_importance=sum(o.importance for o in self.objects.values()) / max(len(self.objects), 1),
        )

        source.processing_status = ProcessingStatus.CONSOLIDATED
        result.success = True
        result.summary = (
            f"Acquisiti {len(fragments)} frammenti → {len(all_candidates)} candidati "
            f"→ {len(validated_objects)} validati ({len(rejected)} rifiutati) "
            f"→ {len(relations)} relazioni ontologiche"
        )

        return result

    def _candidate_to_object(self, candidate: CandidateConcept, meta: SourceMetadata) -> CognitiveObject:
        obj = CognitiveObject(
            label=candidate.label,
            object_type=candidate.object_type,
            confidence=candidate.confidence,
            importance=candidate.importance,
            properties={
                **candidate.properties,
                "domain": candidate.domain,
                "fragment_id": candidate.fragment_id,
                "source_filename": meta.filename,
                "source_reliability": meta.reliability,
            },
            source=SourceInfo(
                source_id=meta.source_id,
                source_type=meta.source_type.value,
                reliability=meta.reliability,
            ),
        )
        return obj

    def knowledge_level(self, source_id: str) -> KnowledgeLevel:
        return self.consolidation.knowledge_level(source_id)

    def source_stats(self) -> dict:
        return self.consolidation.source_stats()

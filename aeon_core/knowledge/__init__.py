from .acquisition_engine import AcquisitionEngine, AcquisitionResult
from .document_processor import DocumentProcessor, DocumentFragment, ProcessingStatus
from .concept_extractor import ConceptExtractor, CandidateConcept
from .ontology_builder import OntologyBuilder, OntologyRelation
from .knowledge_validator import KnowledgeValidator, ValidationResult, ConflictInfo
from .consolidation_manager import ConsolidationManager, SourceRecord, KnowledgeLevel
from .knowledge_models import KnowledgeSourceExperience, SourceMetadata, SourceType
from .knowledge_state import KnowledgeState, KnowledgeProfile
from .knowledge_awareness import KnowledgeAwareness, SelfKnowledge, AwarenessReport
from .knowledge_query import KnowledgeQueryEngine
from .domain_classifier import DomainClassifier
from .knowledge_gap import KnowledgeGap, detect_knowledge_gaps

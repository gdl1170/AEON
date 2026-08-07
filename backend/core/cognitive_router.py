from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import math

from core.cognitive.confidence_engine import ConfidenceEngine, ConfidenceBreakdown
from core.cognitive.typing import (
    CognitiveArtifactType,
    TEMPORARY_SOURCES as _EVIDENCE_SOURCE_NAMES,
    annotate,
)
from core.cognitive.response_modes import ResponseMode, ResponseModeSelector
from core.cognitive.consensus_layer import ConsensusLayer
from core.cognitive.knowledge_fusion import KnowledgeFusion
from core.cognitive.explainability import ExplainabilityEngine, ExplanationMetadata
from core.cognitive.auto_learning import AutoLearningEngine
from core.cognitive.dynamic_thresholds import DynamicThresholds
from core.cognitive.cognitive_response_builder import CognitiveResponseBuilder
from core.cognitive.self_knowledge import (
    SelfKnowledgeLayer,
    SELF_REFLECTION_MODE,
    SELF_EVOLUTION,
    SELF_EVOLUTION_MODE,
)
from core.domain_knowledge import DomainKnowledgeService
from core.knowledge_composer import KnowledgeComposer
from core.knowledge_intent_classifier import (
    KnowledgeIntentCategory,
    KnowledgeIntentClassifier,
)
from core.cognitive.query_normalizer import QueryNormalizer as CognitiveQueryNormalizer
from core.cognitive.knowledge_gate import (
    GateResult,
    KnowledgeAvailabilityGate,
    KnowledgeSource,
)
from core.causal_reasoning.causal_engine import CausalEngine
from core.causal_reasoning.models import CausalReasoningTrace
from core.execution_trace import ExecutionTrace
from core.knowledge_grounding.grounding_engine import GroundingEngine
from core.knowledge_grounding.models import GroundingResult
from core.knowledge_relevance.models import RelevanceIntent, RelevantKnowledgeResult
from core.knowledge_relevance.relevance_filter import RelevanceFilter
from core.knowledge_retrieval_trace import KnowledgeRetrievalTrace
from core.query_normalizer import QueryNormalizer
from core.relevance.models import KnowledgeGap, RetrievalValidationReport
from core.relevance.semantic_relevance_validator import SemanticRelevanceValidator
from core.utils import safe_confidence
from models.query_intent import IntentResult, IntentType, NormalizedQuery
from models.state import (
    CognitiveKnowledgeState,
    StructuredResponse,
    EvidenceItem,
)

log = logging.getLogger("aeon")

DOMAIN_KNOWLEDGE_MODE = "domain_knowledge"
KNOWLEDGE_COMPOSITION_MODE = "knowledge_composition"


class CognitiveRouter:
    """Single decision point for all cognitive queries.

    Pipeline:
    Language → Intent → QueryNormalization → EntityResolution → ConceptExtraction
    → Sufficiency → Memory → KG → Reasoning/Simulation → AnswerPlanning → Reflection → CRE
    """

    def __init__(self, language_cognition=None, concept_formation=None,
                 sufficiency_engine=None, memory=None, knowledge_graph=None,
                 ontology=None, reasoning_engine=None, reasoning_module=None,
                 simulation_module=None, reflection_engine=None,
                 creative_synthesis=None, cognitive_response_engine=None,
                 engine=None, evaluator=None, event_bus=None,
                 intent_classifier=None, query_normalizer=None,
                 relevance_filter=None, grounding_engine=None,
                 causal_engine=None, semantic_relevance_validator=None,
                 memory_of_change=None, thought_engine=None, acos=None,
                 observatory=None, self_model=None, world_model=None,
                 knowledge_summarizer=None,
                 cognitive_evolution_observatory=None,
                 knowledge_intent_classifier=None,
                 domain_knowledge_service=None,
                 knowledge_composer=None,
                 procedural_memory=None,
                 knowledge_object_store=None,
                 competence_engine=None,
                 knowledge_coverage_service=None,
                  reasoning_memory=None,
                  semantic_query_understanding=None,
                  gap_store=None,
                  candidate_store=None,
                  knowledge_query_service=None):
        self._lang = language_cognition
        self._concepts = concept_formation
        self._sufficiency = sufficiency_engine
        self._memory = memory
        self._kg = knowledge_graph
        self._candidate_store = candidate_store
        from core.knowledge_query_service import KnowledgeQueryService
        self._knowledge_query_service = (
            knowledge_query_service
            or KnowledgeQueryService(
                knowledge_graph=knowledge_graph,
                candidate_store=candidate_store,
            )
        )
        self._ontology = ontology
        self._reasoning_engine = reasoning_engine
        self._reasoning_module = reasoning_module
        self._simulation = simulation_module
        self._reflection = reflection_engine
        self._creativity = creative_synthesis
        self._cre = cognitive_response_engine
        self._engine = engine
        self._evaluator = evaluator
        self._event_bus = event_bus
        self._cognitive_evolution_observatory = cognitive_evolution_observatory
        self._intent_classifier = intent_classifier
        self._normalizer = query_normalizer
        self._relevance_filter = relevance_filter or RelevanceFilter()
        self._grounding_engine = grounding_engine or GroundingEngine()
        self._causal_engine = causal_engine or CausalEngine(
            ontology=ontology, knowledge_graph=knowledge_graph)
        self._semantic_relevance_validator = semantic_relevance_validator
        self._trace = ExecutionTrace()
        self._retrieval_trace = KnowledgeRetrievalTrace()
        self._srv_report: Optional[RetrievalValidationReport] = None
        self._srv_gap: Optional[KnowledgeGap] = None

        # ── New cognitive framework ──
        self._confidence_engine = ConfidenceEngine()
        self._response_mode_selector = ResponseModeSelector()
        self._consensus_layer = ConsensusLayer()
        self._knowledge_fusion = KnowledgeFusion()
        self._explainability = ExplainabilityEngine()
        self._auto_learning = AutoLearningEngine(
            memory=memory, event_bus=event_bus,
        )
        self._dynamic_thresholds = DynamicThresholds()
        self._response_builder = CognitiveResponseBuilder()

        # ── Self-knowledge & calibration ──
        embed_fn = None
        if self._engine is not None and hasattr(self._engine, "embed_text"):
            embed_fn = self._engine.embed_text

        # ── Knowledge domain & composition ──
        self._procedural_memory = procedural_memory

        # ── Knowledge Object v6.0 (spec s.2/s.7/s.12) ──
        if knowledge_object_store is None:
            from core.knowledge_object import KnowledgeObjectStore
            knowledge_object_store = KnowledgeObjectStore()
        self._knowledge_object_store = knowledge_object_store
        if competence_engine is None:
            from core.competence_engine import CompetenceEngine
            competence_engine = CompetenceEngine()
        self._competence_engine = competence_engine
        self._knowledge_coverage_service = knowledge_coverage_service
        if knowledge_coverage_service is None:
            from core.knowledge_coverage import KnowledgeCoverageService
            self._knowledge_coverage_service = KnowledgeCoverageService()
        self._knowledge_intent_classifier = knowledge_intent_classifier or KnowledgeIntentClassifier()
        from core.domain_answer_validator import DomainAnswerValidator
        self._domain_answer_validator = DomainAnswerValidator()
        if domain_knowledge_service is None:
            domain_knowledge_service = DomainKnowledgeService(
                concept_formation=concept_formation,
                knowledge_graph=knowledge_graph,
                memory=memory,
                procedural_memory=procedural_memory,
                embed_fn=embed_fn,
            )
        self._domain_knowledge_service = domain_knowledge_service
        if self._knowledge_coverage_service is not None:
            self._knowledge_coverage_service._domain_service = domain_knowledge_service
            self._knowledge_coverage_service._memory = self._memory
            self._knowledge_coverage_service._kg = self._kg
            self._knowledge_coverage_service._concepts = self._concepts
        self._knowledge_composer = knowledge_composer or KnowledgeComposer(
            domain_service=domain_knowledge_service,
        )

        # ── Semantic memory & learning layer (graph as primary memory) ──
        from core.semantic_memory import SemanticMemorySystem
        from core.semantic_learning_layer import SemanticLearningLayer
        from core.reasoning_memory import ReasoningMemory
        self._reasoning_memory = reasoning_memory or ReasoningMemory()
        self._semantic_memory = SemanticMemorySystem(
            knowledge_graph=self._kg,
            memory=self._memory,
            ontology=self._ontology,
            reasoning_memory=self._reasoning_memory,
        )
        self._semantic_learning = SemanticLearningLayer(
            knowledge_graph=self._kg,
            ontology=self._ontology,
            embed_fn=embed_fn,
            reasoning_memory=self._reasoning_memory,
        )

        if knowledge_summarizer is None:
            from core.cognitive.knowledge_summarizer import KnowledgeSummarizer
            knowledge_summarizer = KnowledgeSummarizer(
                memory=self._memory,
                concept_formation=self._concepts,
                memory_of_change=memory_of_change,
                thought_engine=thought_engine,
                knowledge_graph=self._kg,
                engine=self._engine,
                language_cognition=self._lang,
                embed_fn=embed_fn,
            )
        self._knowledge_summarizer = knowledge_summarizer
        self._self_knowledge = SelfKnowledgeLayer(
            memory=self._memory,
            concept_formation=self._concepts,
            memory_of_change=memory_of_change,
            thought_engine=thought_engine,
            acos=acos,
            engine=self._engine,
            knowledge_graph=self._kg,
            language_cognition=self._lang,
            self_model=self_model,
            world_model=world_model,
            observatory=observatory,
            embed_fn=embed_fn,
            summarizer=knowledge_summarizer,
            evolution_observatory=cognitive_evolution_observatory,
            knowledge_object_store=self._knowledge_object_store,
            domain_knowledge_service=self._domain_knowledge_service,
            competence_engine=self._competence_engine,
        )
        self._cognitive_normalizer = CognitiveQueryNormalizer()
        self._knowledge_gate = KnowledgeAvailabilityGate()

        # ── Semantic Query Understanding & Knowledge Gap Store ──
        from core.semantic_query_understanding import SemanticQueryUnderstanding
        from core.knowledge_gap_store import KnowledgeGapStore
        self._squ = semantic_query_understanding or SemanticQueryUnderstanding(
            knowledge_graph=self._kg, ontology=self._ontology,
        )
        self._gap_store = gap_store or KnowledgeGapStore()
        self._last_resolution = None

    @property
    def trace(self) -> ExecutionTrace:
        return self._trace

    @property
    def retrieval_trace(self) -> KnowledgeRetrievalTrace:
        return self._retrieval_trace

    def process(self, query: str, embedding: np.ndarray,
                question_type: str = "general",
                memory_items: Optional[List] = None,
                conversation_context: Optional[str] = None,
                **kwargs) -> Dict[str, Any]:
        """Execute the full cognitive pipeline for a query.

        Returns a dict with answer, confidence_breakdown, pipeline_trace, etc.
        """
        trace_id = self._trace.begin(query)
        audit_id = ""
        result: Dict[str, Any] = {
            "answer": "",
            "confidence_breakdown": {
                "source": 0.0,
                "evidence": 0.0,
                "coherence": 0.0,
                "reasoning": 0.0,
            },
            "knowledge_status": "unknown",
            "source_trace": [],
            "reasoning_path": [],
            "reasoning_status": "",
            "related_concepts": [],
            "uncertainties": [],
            "pipeline_trace": None,
            "response_id": "",
        }

        # ═══════════ PHASE 1: Language Understanding ═══════════
        _t_start = time.time()
        try:
            lang_result = self._run_language(query, embedding)
            self._trace.step(trace_id, "language_engine", "completed",
                             {"concepts": lang_result.get("concepts", [])[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "language_engine", str(e))
            lang_result = {}
        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("perception", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 1b: Domain Knowledge Check ═══════════
        # Runs BEFORE self-knowledge so "cosa conosci di Python?" is a
        # DOMAIN_QUERY, not a SELF_LEARNING/self-knowledge report.
        is_domain_query, domain_result = self._check_domain_knowledge(query)
        if is_domain_query and domain_result is not None:
            result.update(domain_result)
            self._trace.step(trace_id, "domain_knowledge", "completed",
                             {"domain": result.get("entities", [None])[0],
                              "mode": result.get("response_mode")})
            self._trace.end(trace_id)
            return result

        # ═══════════ PHASE 1c: Self-Knowledge Check ═══════════
        is_self_query, self_response = self._check_self_knowledge(query)
        if is_self_query and self_response is not None:
            self_mode = (
                SELF_EVOLUTION_MODE
                if self_response.category == SELF_EVOLUTION
                else SELF_REFLECTION_MODE
            )
            result["answer"] = self_response.answer
            result["confidence"] = self_response.confidence
            result["response_mode"] = self_mode
            result["response_mode_explanation"] = "Query relativa allo stato interno del sistema"
            result["entities"] = []
            result["concepts"] = []
            result["knowledge_status"] = "self_knowledge"
            result["source_trace"] = [{"source": "self_knowledge", "relevance": 1.0}]
            result["reasoning_path"] = ["Self-knowledge layer consultato"]
            result["reasoning_status"] = "self_knowledge"
            result["cognitive_synthesis"] = self_response.to_dict()
            result["intent"] = self_response.category
            result["curiosity_questions"] = list(self_response.curiosity_questions)
            result["confidence_breakdown"] = {
                "source": round(self_response.confidence, 4),
                "evidence": 0.0,
                "coherence": 0.0,
                "reasoning": 0.0,
                "overall": round(self_response.confidence, 4),
            }
            result["self_model_confidence"] = round(float(self_response.self_model_confidence), 3)
            result["knowledge_confidence"] = round(float(self_response.knowledge_confidence), 3)
            result["external_sources"] = int(self_response.external_sources)
            result["reasoning_required"] = bool(self_response.reasoning_required)
            result["related_concepts"] = self._self_response_concepts(self_response)
            result["self_reflection"] = {
                "mode": self_mode,
                "category": self_response.category,
                "self_model_confidence": result["self_model_confidence"],
                "knowledge_confidence": result["knowledge_confidence"],
                "external_sources": result["external_sources"],
                "reasoning_required": result["reasoning_required"],
            }
            self._trace.step(trace_id, "self_reflection", "completed",
                             {"category": self_response.category,
                              "mode": self_mode,
                              "external_layers_skipped": [
                                  "external_retrieval", "web_search",
                                  "knowledge_insufficiency_gate",
                                  "generic_reasoning"]})
            self._trace.end(trace_id)
            return result

        # ═══════════ PHASE 2: Intent Classification ═══════════
        intent_result = IntentResult(intent=IntentType.GENERAL)
        try:
            if self._intent_classifier:
                intent_result = self._intent_classifier.analyze(query)
            self._trace.step(trace_id, "intent_classifier", "completed",
                             {"intent": intent_result.intent.value,
                              "entities": intent_result.entities[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "intent_classifier", str(e))

        # ═══════════ PHASE 3: Query Normalization ═══════════
        normalized: Optional[NormalizedQuery] = None
        try:
            normalizer = self._normalizer or QueryNormalizer(
                ontology=self._ontology, knowledge_graph=self._kg)
            normalized = normalizer.normalize(query, intent_result)
            audit_id = self._retrieval_trace.begin(query, normalized)
            self._retrieval_trace.step(audit_id, "query_normalizer",
                                       input_data=query,
                                       output_data=f"entities={normalized.entities}, excluded={normalized.excluded_terms}",
                                       details={"entities": normalized.entities, "search_terms": normalized.search_terms})
            self._trace.step(trace_id, "query_normalizer", "completed",
                             {"entities": normalized.entities[:3],
                              "excluded": normalized.excluded_terms[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "query_normalizer", str(e))

        # ═══════════ PHASE 4: Entity Resolution ═══════════
        entities: List[str] = []
        try:
            entities = self._run_entity_resolution(normalized)
            self._retrieval_trace.step(audit_id, "entity_resolution",
                                       input_data=str(normalized.entities if normalized else []),
                                       output_data=f"resolved={entities}",
                                       items_found=len(entities))
            self._trace.step(trace_id, "entity_resolution", "completed",
                             {"entities": entities[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "entity_resolution", str(e))
            entities = normalized.entities if normalized else []

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("entity_recognition", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 5: Concept Extraction ═══════════
        try:
            concepts = self._run_concept_extraction(query, lang_result, intent_result, normalized)
            self._retrieval_trace.step(audit_id, "concept_extraction",
                                       input_data=query,
                                       output_data=f"concepts={concepts}",
                                       items_found=len(concepts))
            self._trace.step(trace_id, "concept_extraction", "completed",
                             {"concepts": concepts[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "concept_extraction", str(e))
            concepts = (normalized.search_terms if normalized else [])[:20] or entities[:20]

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("semantic_learning", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 5.5: Semantic Query Understanding ═══════════
        # Query -> Concept Resolution -> Entity Linking. The Knowledge Graph
        # is queried exclusively on canonical resolved concepts, never on
        # the raw query string; unresolved terms become Knowledge Gaps,
        # never new concepts (query path is strictly read-only).
        try:
            resolution = self._squ.resolve(
                query=query,
                entities=entities,
                concepts=concepts,
            )
            self._last_resolution = resolution
            self._trace.step(trace_id, "semantic_query_understanding", "completed",
                             {"resolved": resolution.canonical_concepts[:5],
                              "unresolved": resolution.unresolved_terms[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "semantic_query_understanding", str(e))
            resolution = None
        resolved_concepts: List[str] = (
            resolution.canonical_concepts if resolution is not None else []
        )
        unresolved_terms: List[str] = (
            list(resolution.unresolved_terms) if resolution is not None else []
        )

        # ═══════════ PHASE 6: Knowledge Sufficiency ═══════════
        try:
            sufficiency = self._run_sufficiency(query, embedding, concepts, normalized)
            self._retrieval_trace.step(audit_id, "knowledge_sufficiency",
                                       input_data=str(concepts[:5]),
                                       output_data=sufficiency.get("recommended_action", ""),
                                       items_found=len(sufficiency.get("candidate_knowledge_found", [])),
                                       confidence=sufficiency.get("confidence", 0),
                                       details={"knowledge_available": sufficiency.get("knowledge_available", False),
                                                "missing": sufficiency.get("missing_information", [])})
            self._trace.step(trace_id, "knowledge_sufficiency", "completed",
                             {"confidence": sufficiency.get("confidence", 0),
                              "available": sufficiency.get("knowledge_available", False)})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_sufficiency", str(e))
            sufficiency = {"knowledge_available": False, "confidence": 0.0,
                           "missing_information": []}

        # ═══════════ PHASE 7: Memory Retrieval ═══════════
        mem_items = memory_items or []
        if intent_result.requires_memory:
            try:
                mem_items = self._run_memory_retrieval(
                    embedding, entities, concepts, normalized)
                self._retrieval_trace.step(audit_id, "memory_retrieval",
                                           input_data=f"entities={entities}, concepts={concepts[:3]}",
                                           output_data=f"items={len(mem_items)}",
                                           items_found=len(mem_items))
                self._trace.step(trace_id, "memory_retrieval", "completed",
                                 {"items_found": len(mem_items)})
            except Exception as e:
                self._trace.fail(trace_id, "memory_retrieval", str(e))

        # ═══════════ PHASE 8: Knowledge Graph ═══════════
        kg_result: Dict[str, Any] = {"nodes": [], "edges": []}
        try:
            kg_result = self._run_knowledge_graph(
                entities, resolved_concepts or concepts)
            self._retrieval_trace.step(audit_id, "knowledge_graph",
                                       input_data=str((resolved_concepts or entities)[:3]),
                                       output_data=f"nodes={len(kg_result.get('nodes', []))}, edges={len(kg_result.get('edges', []))}",
                                       items_found=len(kg_result.get("nodes", [])))
            self._trace.step(trace_id, "knowledge_graph", "completed",
                             {"nodes": len(kg_result.get("nodes", [])),
                              "edges": len(kg_result.get("edges", []))})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_graph", str(e))

        # ═══════════ PHASE 9: Knowledge Relevance Filter ═══════════
        relevance_result: Optional[RelevantKnowledgeResult] = None
        try:
            relevance_result = self._run_relevance_filter(
                query, mem_items, intent_result)
            if relevance_result and relevance_result.has_selected:
                mem_items = relevance_result.selected_items
            self._trace.step(trace_id, "knowledge_relevance_filter", "completed",
                             {"selected": len(relevance_result.selected_items if relevance_result else []),
                              "rejected": len(relevance_result.rejected_items if relevance_result else []),
                              "noise_ratio": relevance_result.noise_ratio if relevance_result else 0.0})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_relevance_filter", str(e))

        # ═══════════ PHASE 9.5: Semantic Relevance Validation ═══════════
        srv_report: Optional[RetrievalValidationReport] = None
        srv_gap: Optional[KnowledgeGap] = None
        try:
            concepts_for_srv = (normalized.search_terms if normalized else []) or concepts
            srv_report, srv_gap = self._run_semantic_relevance_validation(
                query=query,
                resolved_concepts=concepts_for_srv,
                retrieved_chunks=mem_items,
            )
            if srv_report:
                self._srv_report = srv_report
                self._srv_gap = srv_gap
                validated = self._map_validated_chunks(mem_items, srv_report)
                if validated:
                    mem_items = validated
                elif srv_report.validated_documents:
                    mem_items = srv_report.validated_documents
                elif srv_report.rejected_documents:
                    mem_items = []
            self._trace.step(trace_id, "semantic_relevance_validation", "completed",
                             {"accepted": len(srv_report.validated_documents) if srv_report else 0,
                              "rejected": len(srv_report.rejected_documents) if srv_report else 0,
                              "avg_score": srv_report.average_score if srv_report else 0.0,
                              "action": srv_report.recommended_action if srv_report else "unknown"})
        except Exception as e:
            self._trace.fail(trace_id, "semantic_relevance_validation", str(e))

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("validation", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 10: Knowledge Grounding ═══════════
        grounding_result: Optional[GroundingResult] = None
        try:
            grounding_result = self._run_knowledge_grounding(
                query, mem_items)
            if grounding_result and grounding_result.has_accepted:
                mem_items = grounding_result.accepted_items
            self._trace.step(trace_id, "knowledge_grounding", "completed",
                             {"accepted": len(grounding_result.accepted_items if grounding_result else []),
                              "rejected": len(grounding_result.rejected_items if grounding_result else []),
                              "hallucination_risk": grounding_result.hallucination_risk if grounding_result else 0.0})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_grounding", str(e))

        # ═══════════ PHASE 11: Causal Reasoning ═══════════
        causal_trace: Optional[CausalReasoningTrace] = None
        is_causal = (intent_result.intent == IntentType.CAUSAL_REASONING
                     or self._causal_engine.is_causal_query(query))
        if is_causal:
            try:
                causal_entities = entities if isinstance(entities, list) else []
                causal_trace = self._run_causal_reasoning(
                    query=query, mem_items=mem_items,
                    entities=causal_entities,
                    grounding_result=grounding_result,
                )
                self._trace.step(trace_id, "causal_reasoning",
                                 causal_trace.status,
                                 {"domain": causal_trace.domain,
                                  "confidence": causal_trace.confidence,
                                  "chain_depth": len(causal_trace.causal_chain),
                                  "verification": causal_trace.verification.value})
            except Exception as e:
                self._trace.fail(trace_id, "causal_reasoning", str(e))

        # ═══════════ PHASE 12: Reasoning / Simulation ═══════════
        reasoning_output = None
        reasoning_path: List[str] = []
        reasoning_status = "NOT_REQUIRED"
        reasoning_confidence = 0.0
        cognitive_reasoning: Dict[str, Any] = {}

        if intent_result.requires_reasoning and (
            sufficiency.get("knowledge_available", False)
            or bool(kg_result.get("nodes"))
            or bool(resolved_concepts)
        ):
            try:
                reasoning_output, reasoning_path = self._run_reasoning(
                    query, embedding, concepts, mem_items, kg_result)
                _regions = getattr(self, "region_registry", None)
                if _regions is not None:
                    _regions.activate("reasoning", (time.time() - _t_start) * 1000.0)
                conclusion = ""
                if reasoning_output is not None:
                    conclusion = str(getattr(reasoning_output, 'conclusion', '') or '')
                if conclusion and len(conclusion.strip()) > 10:
                    reasoning_status = "completed"
                    reasoning_confidence = 0.5
                else:
                    reasoning_status = "no_output"
                    reasoning_confidence = 0.0
                cognitive_reasoning = self._build_cognitive_reasoning(
                    query=query,
                    resolved_concepts=resolved_concepts,
                    unresolved_terms=unresolved_terms,
                    kg_result=kg_result,
                    reasoning_output=reasoning_output,
                    reasoning_status=reasoning_status,
                )
                self._trace.step(trace_id, "reasoning", reasoning_status,
                                 {"path_length": len(reasoning_path)})
            except Exception as e:
                reasoning_status = "failed"
                self._trace.fail(trace_id, "reasoning", str(e))
        else:
            reason = (f"intent={intent_result.intent.value}"
                      if not intent_result.requires_reasoning
                      else "insufficient_knowledge")
            reasoning_status = "NOT_REQUIRED"
            cognitive_reasoning = self._build_cognitive_reasoning(
                query=query,
                resolved_concepts=resolved_concepts,
                unresolved_terms=unresolved_terms,
                kg_result=kg_result,
                reasoning_output=None,
                reasoning_status=reasoning_status,
            )
            self._trace.step(trace_id, "reasoning", "skipped",
                             {"reason": reason})

        # ═══════════ PHASE 13: Simulation ═══════════
        simulation_result = None
        if intent_result.requires_simulation:
            try:
                simulation_result = self._run_simulation(query, embedding)
                self._trace.step(trace_id, "simulation", "completed",
                                 {"result": str(simulation_result)[:100] if simulation_result else "none"})
            except Exception as e:
                self._trace.fail(trace_id, "simulation", str(e))

        # ═══════════ PHASE 14: Answer Planning ═══════════
        answer, confidence, doubt = self._build_answer(
            query, embedding, concepts, entities, mem_items, reasoning_output,
            sufficiency, lang_result, kg_result, question_type, intent_result, normalized,
            resolved_concepts=resolved_concepts,
            unresolved_terms=unresolved_terms,
        )

        # ═══════════ PHASE 14: Reflection ═══════════
        reflection_result = {}
        try:
            reflection_result = self._run_reflection(
                query, embedding, answer, confidence, doubt,
                reasoning_output, mem_items, sufficiency)
            allowed = reflection_result.get("answer_allowed", True)
            self._trace.step(trace_id, "reflection", "completed",
                             {"approved": allowed,
                              "state": reflection_result.get("knowledge_state", "unknown")})
        except Exception as e:
            self._trace.fail(trace_id, "reflection", str(e))
            reflection_result = {"answer_allowed": True,
                                 "knowledge_state": "unknown",
                                 "warnings": []}

        # ═══════════ Final response assembly ═══════════
        k_status = self._compute_knowledge_status(
            sufficiency, mem_items, confidence, reflection_result)

        # ── NEW: Consensus Layer ──
        consensus_result = self._consensus_layer.evaluate(
            activated_neuron_ids=getattr(self._engine, '_last_activated_ids', []),
            engine=self._engine,
            query_embedding=embedding,
        )

        # ── NEW: Knowledge Fusion ──
        kg_nodes = kg_result.get("nodes", []) if kg_result else []
        kg_edges = kg_result.get("edges", []) if kg_result else []
        fused_knowledge = self._knowledge_fusion.fuse(
            query_embedding=embedding,
            memory_items=mem_items,
            kg_nodes=kg_nodes,
            kg_edges=kg_edges,
            reasoning_output=reasoning_output,
            grounded_items=grounding_result.accepted_items if grounding_result and grounding_result.has_accepted else None,
            concepts=concepts,
        )

        # ── NEW: Multi-factor confidence via ConfidenceEngine ──
        start_time = time.time() - (float(result.get("response_latency", 0)) / 1000.0
                                     if "response_latency" in result else 0.0)
        activated_ids = getattr(self._engine, '_last_activated_ids', [])

        # ── Knowledge Availability Gate ──
        gate_result = self._knowledge_gate.evaluate(
            memory_items=mem_items,
            is_self_query=is_self_query,
            self_knowledge_response=self_response,
            reasoning_available=reasoning_output is not None,
        )

        # ── NEW: KG-aware gate adapter ──
        # Consolidated Knowledge Graph nodes are evidence: a response
        # grounded on resolved graph nodes must not be capped at the
        # no-evidence ceiling (coverage ≠ certainty, but KG support
        # raises the ceiling like a documentary source).
        if (kg_nodes and not gate_result.has_evidence
                and getattr(gate_result, "source_type", None) is not None
                and gate_result.source_type.value == "none"):
            gate_result = GateResult(
                has_evidence=True,
                has_self_knowledge=False,
                source_type=KnowledgeSource.MEMORY,
                memory_item_count=gate_result.memory_item_count,
                confidence_ceiling=0.65,
                skip_external_memory=False,
                reasoning=(
                    f"Knowledge Graph support ({len(kg_nodes)} node(s) resolved): "
                    "consolidated evidence available, ceiling raised"
                ),
            )

        breakdown = self._confidence_engine.compute(
            query_embedding=embedding,
            memory_items=mem_items,
            activated_neuron_ids=activated_ids,
            engine=self._engine,
            kg_nodes=kg_nodes,
            concepts=concepts,
            resolved_concepts=resolved_concepts,
            reasoning_output=reasoning_output,
            sufficiency=sufficiency,
            knowledge_status=k_status,
            confidence_ceiling=gate_result.confidence_ceiling,
            knowledge_available=gate_result.has_evidence or is_self_query,
        )

        # ── NEW: KG-backed coherence adapter ──
        # When the response is grounded on consolidated Knowledge Graph
        # nodes (resolved concepts) with no episodic memory items, the
        # confidence must be coherent with KG coverage: node retrieval,
        # documentary source quality and KG evidence are the drivers,
        # not the (empty) episodic profile. This only raises the floor;
        # it never inflates confidence above the gate ceiling.
        if kg_nodes and not mem_items:
            kg_level = float(np.clip(
                max(breakdown.kg_evidence, 0.45), 0.0, 1.0))
            if breakdown.overall < kg_level * 0.6:
                breakdown.semantic_similarity = max(
                    breakdown.semantic_similarity, kg_level)
                breakdown.retrieval_quality = max(
                    breakdown.retrieval_quality, kg_level)
                breakdown.source_quality = max(breakdown.source_quality, 0.5)
                breakdown.source_count = max(breakdown.source_count, 1.0)
                breakdown.component_scores = {
                    **breakdown.component_scores,
                    "semantic_similarity": breakdown.semantic_similarity,
                    "retrieval_quality": breakdown.retrieval_quality,
                    "source_count": breakdown.source_count,
                    "source_quality": breakdown.source_quality,
                }
                breakdown.overall = self._confidence_engine._geometric_combine(
                    breakdown.component_scores)

        # Apply consensus boost
        breakdown.overall = float(np.clip(
            breakdown.overall + consensus_result.confidence_boost, 0.01, 0.99
        ))

        # Re-enforce confidence ceiling after boost (consensus must not bypass the gate)
        breakdown.overall = min(breakdown.overall, gate_result.confidence_ceiling)
        breakdown.overall = float(np.clip(breakdown.overall, 0.01, 0.99))

        # ── NEW: Dynamic thresholds ──
        dynamic_thresh = self._dynamic_thresholds.get_thresholds(
            n_sources=len(mem_items),
            retrieval_quality=breakdown.retrieval_quality,
            domain_complexity=intent_result.complexity if intent_result else 0.5,
            question_novelty=breakdown.novelty_factor,
        )

        # ── NEW: Response Mode selection ──
        mode_result = self._response_mode_selector.select(
            breakdown=breakdown,
            memory_items=mem_items,
            reasoning_output=reasoning_output,
            has_knowledge=sufficiency.get("knowledge_available", False),
        )
        self._dynamic_thresholds.record_interaction(breakdown.overall)

        # ── OLD: "insufficient knowledge" override → REPLACED ──
        # Previously: if no knowledge + no mem_items → force "unable to process"
        # Now: ResponseMode handles all cases gracefully
        # Only override if TRULY nothing exists (no memory, no KG, no reasoning)
        if (not sufficiency.get("knowledge_available", False)
                and not mem_items
                and not reasoning_output
                and breakdown.overall < 0.05):
            if not answer or len(answer) < 20:
                missing = self._get_meaningful_missing(sufficiency, entities, concepts)
                answer = self._build_graceful_no_knowledge_answer(missing, entities, mode_result)
                k_status = "observation"
                confidence = breakdown.overall
                doubt = 1.0 - confidence

        # Even in NO_KNOWLEDGE mode, never answer from raw document chunks:
        # the Knowledge Graph is the only knowledge source (spec section 9).
        if (not answer or len(answer) < 20) and mode_result.mode == ResponseMode.NO_KNOWLEDGE:
            if fused_knowledge.fused_answer_fragments:
                answer = self._build_from_fragments(fused_knowledge, mode_result)
            else:
                topic = self._infer_topic(query) if not (entities or concepts) else \
                    (entities[0] if entities else concepts[0])
                missing = self._get_meaningful_missing(sufficiency, entities, concepts)
                # Segnali parziali: memoria o candidati in attesa di validazione
                # → stato "preliminare", non "nessuna conoscenza".
                partial_signals = bool(mem_items)
                if topic:
                    answer = self._build_clean_insufficient_answer(
                        [topic], [topic], partial_signals=partial_signals)
                elif missing:
                    answer = self._build_clean_insufficient_answer(
                        missing, entities, partial_signals=partial_signals)
                else:
                    answer = self._build_graceful_no_knowledge_answer(
                        [], entities, mode_result)

        # Override confidence/doubt with new breakdown
        confidence = breakdown.overall
        doubt = 1.0 - confidence

        cb = breakdown.to_dict()
        try:
            cb.update(self._compute_confidence_breakdown(
                sufficiency, mem_items, reasoning_output, lang_result, reasoning_status,
            ))
        except Exception:
            pass

        # ── Evidence (documentary) vs Context (consultation) ──
        evidence_list = self._build_documentary_evidence(
            resolved_concepts, kg_result)
        context_list = self._build_consultation_context(
            mem_items, query, normalized)

        result.update({
            "answer": answer,
            "confidence_breakdown": cb,
            "confidence": round(confidence, 4),
            "doubt": round(doubt, 4),
            "knowledge_status": k_status,
            "response_mode": mode_result.mode.value,
            "response_mode_explanation": mode_result.explanation,
            "consensus": consensus_result.to_dict(),
            "fused_knowledge": fused_knowledge.to_dict(),
            "source_trace": self._build_source_trace(mem_items, query_plan=normalized.query_plan if normalized else None),
            "evidence": evidence_list,
            "context": context_list,
            "reasoning_path": reasoning_path,
            "reasoning_status": reasoning_status,
            "reasoning_conclusion": (
                str(getattr(reasoning_output, 'conclusion', ''))[:300]
                if reasoning_output is not None else None
            ),
            "cognitive_reasoning": cognitive_reasoning,
            "resolved_concepts": resolved_concepts,
            "unresolved_terms": unresolved_terms,
            "related_concepts": resolved_concepts or (normalized.concepts if normalized else concepts)[:10],
            "entities": entities[:5],
            "uncertainties": sufficiency.get("missing_information", []) + reflection_result.get("warnings", []),
            "intent": intent_result.intent.value if intent_result else "GENERAL",
            "complexity": intent_result.complexity if intent_result else 0.0,
            "relevance_filter": relevance_result.to_dict() if relevance_result else None,
            "semantic_relevance_validation": srv_report.to_dict() if srv_report else None,
            "knowledge_gap": srv_gap.to_dict() if srv_gap else None,
            "knowledge_grounding": grounding_result.to_dict() if grounding_result else None,
            "causal_reasoning": causal_trace.to_dict() if causal_trace else None,
        })

        # ── NEW: Explainability ──
        knowledge_gaps = []
        if srv_gap:
            knowledge_gaps.append(srv_gap.reason if hasattr(srv_gap, 'reason') else str(srv_gap))
        knowledge_gaps.extend(sufficiency.get("missing_information", []))

        # ── Normalize knowledge gaps ──
        normalized_gaps = self._cognitive_normalizer.normalize_for_gap_detection(
            query, available_concepts=concepts,
        )
        for gap in normalized_gaps:
            if gap not in knowledge_gaps and len(gap) > 3:
                knowledge_gaps.append(gap)

        explanation_meta = self._explainability.build(
            breakdown=breakdown,
            mode_result=mode_result,
            memory_items=mem_items,
            reasoning_output=reasoning_output,
            knowledge_gaps=knowledge_gaps,
            start_time=start_time,
        )
        result["explanation"] = explanation_meta.to_dict()

        # ── CognitiveResponseBuilder (evidence → inference → narrative) ──
        # Evidence gate: the narrative may replace the router answer only
        # when it is grounded on consolidated evidence (validated documents,
        # KG nodes, consolidated knowledge). Temporary/learning signals
        # (hypotheses, patterns, ephemeral memory) never become the visible
        # answer, and never appear in the narrative's evidence.
        consolidated_items = self._consolidated_evidence_items(mem_items)
        try:
            cognitive_synthesis = self._response_builder.build(
                query=query,
                embedding=embedding,
                memory_items=consolidated_items,
                raw_answer=answer,
                reasoning_output=reasoning_output,
                kg_result=kg_result,
                entities=entities,
                concepts=concepts,
                consensus_result=consensus_result,
                fused_knowledge=fused_knowledge,
                confidence_breakdown=breakdown,
                response_mode_result=mode_result,
                causal_reasoning=causal_trace,
                activated_neuron_ids=getattr(self._engine, '_last_activated_ids', []),
                engine=self._engine,
                sufficiency=sufficiency,
                language_analysis=lang_result,
            )
            # Replace raw answer with cognitive narrative — only when the
            # narrative is evidence-grounded (consolidated sources only:
            # hypotheses/patterns/ephemeral memory never produce a
            # narrative, and never appear in its evidence).
            if (cognitive_synthesis.narrative and len(cognitive_synthesis.narrative) > 15
                    and consolidated_items):
                answer = cognitive_synthesis.narrative
                result["answer"] = answer
            result["cognitive_synthesis"] = cognitive_synthesis.to_dict()
        except Exception as e:
            log.debug(f"CognitiveResponseBuilder error: {e}")

        # 13. Generate CognitiveResponse via CRE
        response_id = ""
        if self._cre:
            try:
                cr = self._cre.build(
                    question=query,
                    answer=answer,
                    confidence=confidence,
                    doubt=doubt,
                    structured=None,
                    evaluator_output=None,
                    engine_state={},
                    memory_state={},
                    ontology_state={},
                    identity_state={},
                    progression=None,
                    autonomy=None,
                    reasoning_output=reasoning_output,
                    simulation_result=simulation_result,
                    curiosity_questions=[],
                    neuron_count=0,
                    connection_count=0,
                    concept_count=len(concepts),
                    relation_count=0,
                    reflection_result=reflection_result,
                )
                response_id = cr.response_id
            except Exception as e:
                log.debug(f"CRE build error: {e}")

        result["response_id"] = response_id

        # ── NEW: Explicit certainty rationale ──
        # When memory/context coverage is high but no consolidated knowledge
        # supports the response, the low certainty must be explicitly
        # motivated instead of appearing as an unexplained "unknown".
        result["certainty_rationale"] = self._build_certainty_rationale(
            k_status=k_status,
            confidence=breakdown.overall,
            mem_items=mem_items,
            sufficiency=sufficiency,
            kg_nodes=kg_nodes,
            resolved_concepts=resolved_concepts,
        )

        # NaN-safe guard on all confidence values before returning
        for key in ("answer", "knowledge_status", "intent", "reasoning_status"):
            if key not in result:
                result[key] = "" if key in ("answer",) else "unknown"
        cb = result.get("confidence_breakdown", {})
        for k in list(cb.keys()):
            val = cb.get(k)
            if isinstance(val, dict):
                for sk in list(val.keys()):
                    val[sk] = safe_confidence(val.get(sk, 0.0))
            elif isinstance(val, (int, float)):
                cb[k] = safe_confidence(val)
        result["confidence_breakdown"] = cb

        # Ensure top-level confidence/doubt are safe
        result["confidence"] = safe_confidence(result.get("confidence", 0.5))
        result["doubt"] = safe_confidence(result.get("doubt", 0.5))

        pipeline_summary = {
            "modules_executed": len(self._trace.get_trace(trace_id).get("pipeline", []))
            if self._trace.get_trace(trace_id) else 0,
            "knowledge_available": sufficiency.get("knowledge_available", False),
            "reasoning_performed": reasoning_output is not None,
            "reasoning_status": reasoning_status,
            "reflection_approved": reflection_result.get("answer_allowed", False),
        }
        self._trace.end(trace_id, "completed", summary=pipeline_summary)
        result["pipeline_trace"] = self._trace.get_trace(trace_id)
        self._retrieval_trace.end(audit_id)
        result["audit"] = {
            "trace_id": audit_id,
            "diagnosis": self._retrieval_trace.diagnose_failure(audit_id),
        }
        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("decision")
            _regions.activate("response_generation")

        # ── Knowledge Gap registration (query path is read-only) ──
        # Unresolved terms become persistent Knowledge Gaps, never concepts.
        registered_gaps: List[str] = []
        try:
            mode = result.get("response_mode", "")
            if (unresolved_terms and self._kg is not None
                    and mode not in ("self_reflection", "self_evolution", "domain_knowledge")):
                for term in unresolved_terms[:5]:
                    gap = self._gap_store.register(
                        term,
                        related_to=resolved_concepts[0] if resolved_concepts else None,
                        query=query,
                    )
                    if gap is not None:
                        registered_gaps.append(gap.gap_id)
                result["registered_knowledge_gaps"] = registered_gaps
            else:
                result["registered_knowledge_gaps"] = []
        except Exception:
            log.debug("Knowledge gap registration failed", exc_info=True)
            result["registered_knowledge_gaps"] = []
        return result

    # ── Pipeline steps ──

    @staticmethod
    def _self_response_concepts(self_response: Any) -> List[str]:
        """Extract real concept labels from a self-knowledge response so the
        response composer can render them without any internal ID."""
        labels: List[str] = []
        try:
            cs = getattr(self_response, "to_dict", lambda: {})()
            for obj in (cs.get("memory_objects", {}) or {}).values():
                for item in (obj.get("items") or [])[:12]:
                    label = str(item.get("label", ""))
                    if label and label not in labels:
                        labels.append(label)
            ks = (cs.get("state_snapshot", {}) or {}).get("knowledge_summary", {})
            for c in (ks.get("new_concepts") or [])[:12]:
                label = str(c.get("label", ""))
                if label and label not in labels:
                    labels.append(label)
        except Exception:
            pass
        return labels[:12]

    def _check_self_knowledge(self, query: str) -> tuple:
        """Check if the query is about AEON's own state."""
        try:
            category = self._self_knowledge.classify_self_query(query)
            if category is None:
                return False, None

            # Build runtime_state from available subsystems (_runtime_state doesn't exist)
            runtime_state = {"phase": "cold", "uptime_seconds": 0, "sleep_mode": "active"}

            if self._engine:
                total_neurons = len(self._engine.neurons)
                active = getattr(self._engine, '_last_activated_ids', [])
                n_connections = sum(
                    len(n.connections) for n in self._engine.neurons.values()
                    if hasattr(n, 'connections')
                )
                runtime_state["neurons"] = {
                    "total": total_neurons,
                    "active": len(active),
                    "sleeping": max(0, total_neurons - len(active)),
                }
                runtime_state["network"] = {"total": n_connections}
                runtime_state["vocab"] = {"size": len(getattr(self._engine, 'vocab', {}))}
                runtime_state["language"] = {"vocab_size": len(getattr(self._engine, 'vocab', {}))}
                runtime_state["concepts"] = {
                    "total": len(getattr(self._engine, 'vocab', {})),
                    "evolved": 0,
                    "emergent": 0,
                }

            if self._memory:
                mem_count = 0
                if hasattr(self._memory, 'ephemeral') and hasattr(self._memory.ephemeral, 'items'):
                    if isinstance(self._memory.ephemeral.items, list):
                        mem_count += len(self._memory.ephemeral.items)
                if hasattr(self._memory, 'consolidated') and hasattr(self._memory.consolidated, 'items'):
                    if isinstance(self._memory.consolidated.items, dict):
                        mem_count += len(self._memory.consolidated.items)
                if mem_count > 0:
                    runtime_state["concepts"] = {
                        "total": runtime_state.get("concepts", {}).get("total", 0) + mem_count,
                        "evolved": min(mem_count, runtime_state.get("concepts", {}).get("evolved", 0) + mem_count // 2),
                        "emergent": mem_count // 4,
                    }

            if self._kg:
                try:
                    kg_nodes = len(self._kg.nodes) if hasattr(self._kg, 'nodes') else 0
                except TypeError:
                    kg_nodes = 0
                if kg_nodes > 0:
                    runtime_state["knowledge_graph"] = {"nodes": kg_nodes}

            observatory_state = None
            meta_network_state = None
            self_model_state = None
            meta_cognitive_state = None

            response = self._self_knowledge.answer(
                query=query,
                runtime_state=runtime_state,
                observatory_state=observatory_state,
                meta_network_state=meta_network_state,
                self_model_state=self_model_state,
                meta_cognitive_state=meta_cognitive_state,
            )

            if response is not None:
                return True, response
            return False, None
        except Exception:
            return False, None

    # ── Domain Knowledge Check (before self-knowledge, DOMAIN_QUERY wins) ──

    def _has_validated_knowledge(self, domain: str, profile) -> bool:
        """KnowledgeState Gate (FASE 3): un KnowledgeObject nasce solo se esiste
        conoscenza acquisita/verificata (KG verified + provenance), mai dalla
        sola familiarità/memoria non validata.

        Read-only: usa KnowledgeStateBuilder (adapter) e non scrive nulla.
        """
        try:
            state = self._build_knowledge_state(domain, profile)
            return state.acquisition > 0 or state.consolidation > 0
        except Exception:
            # Fail-open only for genuine infra errors; the default path of the
            # caller keeps building the report/answer, but no KnowledgeObject
            # is created unless this method explicitly returns True.
            return False

    def _build_knowledge_state(self, domain: str, profile):
        """Build a read-only KnowledgeState for a domain (adapter).

        Used only to distinguish the user-facing response across the three
        acquisition states (no knowledge / acquired-not-validated / verified).
        Never writes, never lowers any gate, never uses profile.consolidation
        as proof of verified knowledge.
        """
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            return KnowledgeStateBuilder.build(
                domain,
                profile=profile,
                candidate_store=None,
                knowledge_graph=self._kg,
            )
        except Exception:
            return None

    def _domain_diagnostic_answer(self, view) -> str:
        """Render a user-facing diagnostic from a KnowledgeView (read-only).

        All read consumers of domain knowledge must go through this single
        source of truth. The message reflects exactly one status per domain
        (UNKNOWN → CONSOLIDATED) and is generated from the current status:
          - SEMANTIC_SIGNAL   -> riconosco il concetto, nessuna conoscenza
          - CANDIDATE_AVAILABLE -> candidati non ancora validati
          - VALIDATED         -> fatti validati in attesa del KG
          - ACQUIRED          -> conoscenza acquisita (non consolidata)
          - CONSOLIDATED      -> conoscenza consolidata nel KG
        Never reads profile.consolidation / object.consolidation.
        """
        try:
            s = view.status_value
            name = view.domain or "questo dominio"
            signal_present = "presente" if (view.signal_count or 0) > 0 else "assente"
            pct = lambda x: f"{int(round(float(x) * 100))}%"
            detail = "\n".join([
                "Dettaglio:",
                "",
                "Stato:",
                s,
                "",
                "Segnale semantico:",
                signal_present,
                "",
                "Candidati:",
                str(view.candidate_count or 0),
                "",
                "Validati:",
                str(view.validated_count or 0),
                "",
                "Nodi Knowledge Graph:",
                str(view.node_count or 0),
                "",
                "Relazioni Knowledge Graph:",
                str(view.relation_count or 0),
                "",
                "Acquisizione:",
                pct(view.acquisition or 0),
                "",
                "Consolidamento:",
                pct(view.consolidation or 0),
                "",
                "Motivazione:",
                "",
                f'"{view.reason}"',
            ])
            if s == "UNKNOWN":
                return f"Non ho ancora acquisito informazioni su {name}."
            if s == "CONSOLIDATED":
                return (
                    f"Possiedo conoscenza consolidata su {name}.\n\n"
                    + detail
                )
            if s == "ACQUIRED":
                return (
                    f"Possiedo conoscenza acquisita su {name}.\n\n"
                    + detail
                )
            if s == "VALIDATED":
                return (
                    f"Esistono fatti validati su {name} in attesa di "
                    "acquisizione nel Knowledge Graph.\n\n"
                    + detail
                )
            if s == "CANDIDATE_AVAILABLE":
                return (
                    f"Ho acquisito informazioni su {name}, non ancora "
                    "validate.\n\n"
                    + detail
                )
            # SEMANTIC_SIGNAL
            return (
                f"Non ho ancora acquisito conoscenza verificata su {name}.\n\n"
                + detail
            )
        except Exception:
            return f"Non ho ancora acquisito informazioni su {getattr(view, 'domain', 'questo dominio')}."

    def _check_domain_knowledge(self, query: str) -> tuple:
        """Handle queries about a specific domain ("cosa conosci di Python?").

        Returns (is_domain_query, result_dict) where result_dict is a
        fully-formed router result for DOMAIN_KNOWLEDGE_MODE /
        KNOWLEDGE_COMPOSITION_MODE.
        """
        try:
            intent = self._knowledge_intent_classifier.classify(query)
            if intent.confidence < 0.3 or not intent.domain:
                return False, None

            known_in_graph = (
                self._kg is not None
                and self._kg.find_node(intent.domain) is not None
            )
            if intent.category == KnowledgeIntentCategory.DOMAIN_QUERY or (
                intent.category == KnowledgeIntentCategory.EXPLANATION_QUERY
                and known_in_graph
            ):
                profile = self._domain_knowledge_service.search_domain(intent.domain)
                node = self._kg.find_node(intent.domain) if self._kg else None
                if profile.sources and self._has_validated_knowledge(
                    intent.domain, profile
                ):
                    self._domain_knowledge_service.build_knowledge_object(
                        intent.domain, self._knowledge_object_store, profile
                    )
                report = self._domain_knowledge_service.domain_report(
                    intent.domain, profile
                )
                evolution = self._domain_knowledge_service.evolution_link(
                    intent.domain, self._cognitive_evolution_observatory
                )
                if evolution and evolution.get("report"):
                    report += "\n\n## Evoluzione di " + intent.domain + " nella mia memoria\n" + evolution["report"]
                validation = self._domain_answer_validator.validate(
                    query, report, intent.domain, profile.related_concepts
                )
                answer = report
                graph_answer = None
                if node is not None:
                    graph_answer = self._graph_concept_answer(intent.domain, query)
                    if graph_answer is not None:
                        answer = f"# Conoscenza su {intent.domain}\n\n" + graph_answer[0]
                if node is None:
                    # Single source of truth for read diagnostics, never
                    # profile.consolidation as a decision factor.
                    view = self._knowledge_query_service.query(
                        intent.domain, profile=profile
                    )
                    answer = self._domain_diagnostic_answer(view)
                elif not validation["valid"] and graph_answer is None:
                    answer = (
                        "Non posso fornire una risposta pertinente: " +
                        validation["reason"]
                    )
                self_memory = None
                if node is not None:
                    view = self._semantic_memory.get(intent.domain)
                    self_memory = view.to_dict()
                    # Read-only response path: no reasoning/consolidation
                    # writes here (separation of learning and response).
                    # Usage counters are telemetry and are updated by the
                    # Knowledge Acquisition Engine during consolidation.
                result = {
                    "answer": answer,
                    "confidence": (
                        graph_answer[1] if graph_answer is not None
                        else max(0.3, profile.confidence)
                    ),
                    "response_mode": DOMAIN_KNOWLEDGE_MODE,
                    "response_mode_explanation": (
                        "Query relativa alla conoscenza di un dominio specifico"
                    ),
                    "knowledge_status": "domain_knowledge",
                    "source_trace": (
                        [{"source": "knowledge_graph", "relevance": 1.0}]
                        if graph_answer is not None
                        else [{"source": "domain_knowledge", "relevance": 1.0}]
                    ),
                    "reasoning_path": [
                        "DomainKnowledgeService: profilazione conoscenza per dominio",
                        "KnowledgeGraph: nodo di dominio come memoria primaria",
                    ],
                    "reasoning_status": "domain_knowledge",
                    "entities": [intent.domain],
                    "concepts": [intent.domain] + profile.related_concepts[:5],
                    "intent": intent.category.value,
                    "domain_knowledge": profile.to_dict(),
                    "related_concepts": profile.related_concepts,
                    "knowledge_level": profile.level,
                    "domain_validation": validation,
                    "domain_evolution": evolution,
                    "self_memory": self_memory,
                    "graph_knowledge": node is not None,
                    "resolved_concepts": [intent.domain] if node is not None else [],
                    "unresolved_terms": [] if node is not None else [intent.domain],
                    "evidence": (
                        self._build_documentary_evidence(
                            [intent.domain], None)
                        if node is not None else []
                    ),
                    "context": self._build_consultation_context([], query),
                }
                return True, result

            if intent.category == KnowledgeIntentCategory.CREATION_QUERY:
                profile = self._domain_knowledge_service.search_domain(intent.domain)
                if profile.sources and self._has_validated_knowledge(
                    intent.domain, profile
                ):
                    self._domain_knowledge_service.build_knowledge_object(
                        intent.domain, self._knowledge_object_store, profile
                    )
                capability = self._knowledge_composer.capability_check(
                    intent.domain, profile
                )
                artifact = self._knowledge_composer.compose_course(intent.domain)
                text = artifact.to_text()
                if artifact.modules and capability.get("available"):
                    text = (
                        self._knowledge_composer.capability_answer(
                            intent.domain, profile
                        )
                        + "\n\n"
                        + text
                    )
                validation = self._domain_answer_validator.validate(
                    query, text, intent.domain, artifact.sources
                )
                if not validation["valid"]:
                    text = (
                        "Non posso comporre il corso richiesto: " +
                        validation["reason"]
                    )
                result = {
                    "answer": text,
                    "confidence": max(0.3, artifact.confidence),
                    "response_mode": KNOWLEDGE_COMPOSITION_MODE,
                    "response_mode_explanation": (
                        "Query di composizione: corso strutturato da conoscenza reale"
                    ),
                    "knowledge_status": "knowledge_composition",
                    "source_trace": [{"source": "knowledge_composer", "relevance": 1.0}],
                    "reasoning_path": [
                        "KnowledgeComposer: strutturazione corso base→avanzato",
                        "CompetenceEngine: verifica soglia consolidamento",
                    ],
                    "reasoning_status": "knowledge_composition",
                    "entities": [intent.domain],
                    "concepts": [intent.domain] + artifact.modules[0].concepts[:5]
                    if artifact.modules else [intent.domain],
                    "intent": intent.category.value,
                    "knowledge_artifact": artifact.to_dict(),
                    "domain_validation": validation,
                    "capability": capability,
                }
                return True, result

            return False, None
        except Exception as e:
            log.warning(f"Domain knowledge check failed: {e}")
            return False, None

    def _run_language(self, query: str, embedding: np.ndarray) -> Dict[str, Any]:
        result: Dict[str, Any] = {"understood": False, "concepts": []}
        if self._lang:
            try:
                understanding = self._lang.understand(query, embedding)
                if understanding:
                    result["understood"] = True
                    result["concepts"] = list(set(
                        str(k) for k in (understanding.keys() if isinstance(understanding, dict) else [])
                    )[:10])
            except Exception as e:
                log.debug(f"language understanding error: {e}")
        return result

    def _run_entity_resolution(self, normalized: Optional[NormalizedQuery]) -> List[str]:
        entities: List[str] = []
        excluded_set: set = set()
        if normalized and normalized.excluded_terms:
            excluded_set = {e.lower() for e in normalized.excluded_terms}
        if normalized and normalized.entities:
            for e in normalized.entities:
                el = e.lower()
                if el not in excluded_set and el not in _LINGUISTIC_OPERATORS:
                    entities.append(e)
        if self._ontology and entities:
            for e in entities[:5]:
                try:
                    if hasattr(self._ontology, 'resolve_entity'):
                        resolved = self._ontology.resolve_entity(e)
                        if resolved and str(resolved) != e:
                            entities.append(str(resolved))
                except Exception:
                    pass
        return list(dict.fromkeys(entities))[:10]

    def _run_concept_extraction(self, query: str, lang_result: Dict[str, Any],
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> List[str]:
        concepts: List[str] = []
        excluded_lower = set(w.lower() for w in (normalized.excluded_terms if normalized else []))
        excluded_lower.update(_LINGUISTIC_OPERATORS)
        if normalized:
            for c in normalized.concepts:
                if c.lower() not in excluded_lower:
                    concepts.append(c)
            for s in normalized.search_terms:
                if s.lower() not in excluded_lower:
                    concepts.append(s)
        if lang_result.get("concepts"):
            for c in lang_result["concepts"]:
                cl = c.lower()
                if cl not in excluded_lower and cl not in [x.lower() for x in concepts]:
                    concepts.append(c)
        if intent_result:
            for e in intent_result.entities:
                if e.lower() not in excluded_lower and e not in concepts:
                    concepts.append(e)
            for c in intent_result.concepts:
                if c.lower() not in excluded_lower and c not in concepts:
                    concepts.append(c)
        # Raw query fallback: only words NOT in excluded terms
        for word in query.lower().split():
            clean = word.strip(".,!?;:()[]{}\"'")
            if len(clean) > 2 and clean not in excluded_lower and clean not in _STOP_WORDS:
                if clean not in concepts:
                    concepts.append(clean)
        return list(dict.fromkeys(concepts))[:20]

    def _run_sufficiency(self, query: str, embedding: np.ndarray,
                         concepts: List[str],
                         normalized: Optional[NormalizedQuery] = None) -> Dict[str, Any]:
        if self._sufficiency:
            return self._sufficiency.evaluate(query, embedding, normalized_query=normalized)
        return {"knowledge_available": False, "confidence": 0.0,
                "missing_information": concepts[:5]}

    def _run_memory_retrieval(self, embedding: np.ndarray,
                              entities: List[str], concepts: List[str],
                              normalized: Optional[NormalizedQuery] = None,
                              existing_items: Optional[List] = None) -> List:
        items = list(existing_items) if existing_items else []
        label_matches: List = []
        if self._memory:
            try:
                mem = self._memory.retrieve(embedding, top_k=10)
                for m in mem:
                    if m not in items:
                        items.append(m)
                # Entity-based matching (label matches get priority)
                search_terms = (normalized.search_terms if normalized else []) or entities or concepts
                for term in search_terms[:5]:
                    try:
                        if hasattr(self._memory, 'search_by_label'):
                            matched = self._memory.search_by_label(term)
                            if matched:
                                for m in (matched if isinstance(matched, list) else [matched]):
                                    if m not in items and m not in label_matches:
                                        label_matches.append(m)
                    except Exception:
                        pass
                # Semantic ranking by relevance score
                query_plan = normalized.query_plan if normalized else None
                all_candidates = list(dict.fromkeys(label_matches + items))
                scored = [(self._score_item_relevance(m, entities, concepts, query_plan), m)
                          for m in all_candidates]
                scored.sort(reverse=True, key=lambda x: x[0])
                items = [m for _, m in scored]
                # Ontology-based relation expansion
                if self._ontology:
                    for entity in entities[:3]:
                        try:
                            if hasattr(self._ontology, 'get_relations'):
                                rels = self._ontology.get_relations(entity)
                                if rels:
                                    for r in rels[:3]:
                                        target = getattr(r, 'target', getattr(r, 'concept', None))
                                        if target:
                                            label = str(target)
                                            if hasattr(self._memory, 'search_by_label'):
                                                matched = self._memory.search_by_label(label)
                                                if matched:
                                                    for m in (matched if isinstance(matched, list) else [matched]):
                                                        if m not in items:
                                                            items.append(m)
                        except Exception:
                            pass
            except Exception as e:
                log.debug(f"memory retrieval error: {e}")
        return items

    def _score_item_relevance(self, item, entities: List[str],
                               concepts: List[str],
                               query_plan) -> float:
        """Score a memory item's relevance using semantic priority ranking.

        Priority order:
        1. Entity match     (weight 1.0)
        2. Topic match      (weight 0.8)
        3. Relation match   (weight 0.6)
        4. Confidence       (weight 0.4)
        5. Embedding sim    (weight 0.2)
        """
        score = 0.0
        content_lower = (getattr(item, 'content', '') or '').lower()
        item_conf = safe_confidence(getattr(item, 'confidence', 0.0))

        # 1. Entity match (highest priority)
        for e in entities:
            if e.lower() in content_lower:
                score += 1.0
                break

        # 2. Topic / concept match
        for c in concepts[:5]:
            if c.lower() in content_lower:
                score += 0.8
                break

        # 3. Relation match (if query_plan has a target_type)
        if query_plan:
            tt = getattr(query_plan, 'target_type', '')
            if tt and tt.lower() in content_lower:
                score += 0.6

        # 4. Confidence of item
        score += item_conf * 0.4

        # 5. entity_type match on KnowledgeItem
        item_type = getattr(item, 'entity_type', '')
        if query_plan and item_type:
            tt = getattr(query_plan, 'target_type', '')
            if tt and item_type.lower() == tt.lower():
                score += 0.5

        return score

    def _run_relevance_filter(self, query: str, mem_items: List,
                               intent_result: Optional[IntentResult]) -> RelevantKnowledgeResult:
        """Run the Knowledge Relevance Filter on retrieved items."""
        if not self._relevance_filter or not mem_items:
            return RelevantKnowledgeResult(
                selected_items=mem_items,
                rejected_items=[],
                query_intent=RelevanceIntent.UNKNOWN,
                noise_ratio=0.0,
                avg_relevance=1.0,
            )
        q_intent = RelevanceIntent.UNKNOWN
        if intent_result:
            intent_val = intent_result.intent.value if intent_result else "GENERAL"
            q_intent = self._map_intent_to_relevance(intent_val)

        return self._relevance_filter.filter(
            query=query,
            items=mem_items,
            intent=q_intent,
        )

    def _run_semantic_relevance_validation(
        self, query: str, resolved_concepts: List[str],
        retrieved_chunks: List,
    ) -> Tuple[Optional[RetrievalValidationReport], Optional[KnowledgeGap]]:
        if not self._semantic_relevance_validator or not retrieved_chunks:
            return None, None
        return self._semantic_relevance_validator.validate(
            query=query,
            resolved_concepts=resolved_concepts,
            retrieved_chunks=retrieved_chunks,
        )

    def _map_validated_chunks(
        self, chunks: List, report: Optional[RetrievalValidationReport]
    ) -> List:
        """Map SRV-validated documents back to the original retrieved chunks.

        SemanticRelevanceResult only stores content[:500], so we match on the
        content prefix to preserve full chunk objects (.content, .embedding,
        .confidence, .source) for the downstream pipeline.
        """
        if not report or not report.validated_documents:
            return []
        accepted_contents = {
            str(r.document_content).strip().lower()
            for r in report.validated_documents
        }
        mapped = []
        for chunk in chunks:
            content = str(getattr(chunk, 'content', '') or '')
            if not content:
                continue
            prefix = content[:500].strip().lower()
            if prefix in accepted_contents or any(
                accepted in content.lower() for accepted in accepted_contents
            ):
                mapped.append(chunk)
        return mapped

    def _run_knowledge_grounding(self, query: str, mem_items: List) -> GroundingResult:
        """Run the Knowledge Grounding Layer on retrieved items."""
        if not self._grounding_engine or not mem_items:
            return GroundingResult(
                accepted_items=mem_items,
                rejected_items=[],
                grounding_confidence=1.0,
            )
        return self._grounding_engine.ground(query=query, items=mem_items)

    def _run_causal_reasoning(self, query: str,
                               mem_items: List,
                               entities: Optional[List[str]] = None,
                               grounding_result: Optional[GroundingResult] = None
                               ) -> CausalReasoningTrace:
        """Run the Causal Reasoning Engine. Returns a trace even on failure."""
        if not self._causal_engine:
            return CausalReasoningTrace(query=query, status="causal_engine_unavailable")
        return self._causal_engine.reason(
            query=query,
            knowledge_items=mem_items,
            entities=entities,
            grounding_result=grounding_result,
        )

    def _map_intent_to_relevance(self, intent_str: str) -> RelevanceIntent:
        """Map the existing AEON IntentType to a RelevanceIntent."""
        mapping = {
            "KNOWLEDGE_EXPLANATION": RelevanceIntent.EXPLANATION,
            "KNOWLEDGE_LIST": RelevanceIntent.LIST,
            "KNOWLEDGE_COUNT": RelevanceIntent.COUNT,
            "KNOWLEDGE_INVENTORY": RelevanceIntent.GENERAL,
            "FACT_LOOKUP": RelevanceIntent.DEFINITION,
            "COMPARISON": RelevanceIntent.COMPARISON,
            "CAUSAL_REASONING": RelevanceIntent.REASONING,
            "DEDUCTION": RelevanceIntent.REASONING,
            "SIMULATION": RelevanceIntent.CREATIVE,
            "HYPOTHESIS_GENERATION": RelevanceIntent.REASONING,
            "LEARNING_REQUEST": RelevanceIntent.LEARNING,
            "GENERAL": RelevanceIntent.GENERAL,
        }
        return mapping.get(intent_str, RelevanceIntent.UNKNOWN)

    def _run_knowledge_graph(self, entities: List[str], concepts: List[str]) -> Dict[str, Any]:
        result: Dict[str, Any] = {"nodes": [], "edges": []}
        kg = self._kg
        if kg:
            try:
                all_terms = list(dict.fromkeys([t for t in entities + concepts if t]))
                node_ids: List[str] = []
                for term in all_terms:
                    node = None
                    if hasattr(kg, 'find_node'):
                        try:
                            node = kg.find_node(term)
                        except Exception:
                            node = None
                    if node is None and hasattr(kg, 'nodes'):
                        node = next(
                            (n for n in kg.nodes.values()
                             if term.lower() in (getattr(n, 'label', '') or '').lower()),
                            None,
                        )
                    if node is not None:
                        label = getattr(node, 'label', getattr(node, 'name', ''))
                        if label and label not in result["nodes"]:
                            result["nodes"].append(label)
                            node_ids.append(getattr(node, 'id', '') or '')
                if hasattr(kg, 'get_neighbors'):
                    for nid in node_ids[:5]:
                        neighbors = kg.get_neighbors(nid, max_depth=1)
                        for info in (neighbors or {}).values():
                            neighbor = info.get("node", {})
                            label = neighbor.get("label", "") if isinstance(neighbor, dict) else getattr(neighbor, "label", "")
                            if label and label not in result["edges"]:
                                result["edges"].append(label)
            except Exception as e:
                log.debug(f"knowledge graph error: {e}")
        return result

    def _run_reasoning(self, query: str, embedding: np.ndarray,
                       concepts: List[str], mem_items: List,
                       kg_result: Dict[str, Any]) -> Tuple[Optional[Any], List[str]]:
        reasoning_path: List[str] = []
        reasoning_output = None

        if self._reasoning_engine:
            try:
                reasoning_output = self._reasoning_engine.reason(
                    query, concepts,
                    ontology=self._ontology,
                    knowledge_graph=self._kg,
                )
                if reasoning_output:
                    if hasattr(reasoning_output, 'conclusion'):
                        reasoning_path.append(f"reasoning_engine: {str(reasoning_output.conclusion)[:100]}")
            except Exception as e:
                log.debug(f"reasoning engine error: {e}")

        if reasoning_output is None and self._reasoning_module and mem_items:
            try:
                premises = [(getattr(i, 'content', '') or '')[:100] for i in mem_items[:3]]
                if premises:
                    res = self._reasoning_module.deduce(premises, query)
                    if res:
                        reasoning_path.append(f"reasoning_module_deduce: {str(res)[:100]}")
                        reasoning_output = res
            except Exception as e:
                log.debug(f"reasoning module error: {e}")

        for c in concepts[:5]:
            if self._ontology:
                try:
                    rels = self._ontology.get_relations(c)
                    if rels:
                        for r in rels[:2]:
                            rtype = getattr(r, 'relation_type', 'related')
                            reasoning_path.append(f"ontology:{c} -{rtype}-> ...")
                except Exception:
                    pass

        return reasoning_output, reasoning_path

    def _run_simulation(self, query: str, embedding: np.ndarray) -> Optional[Any]:
        if self._simulation:
            try:
                if hasattr(self._simulation, 'simulate'):
                    return self._simulation.simulate(query, embedding)
                return self._simulation(query, embedding)
            except Exception as e:
                log.debug(f"simulation error: {e}")
        return None

    def _build_answer(self, query: str, embedding: np.ndarray,
                      concepts: List[str], entities: List[str],
                      mem_items: List, reasoning_output: Any,
                      sufficiency: Dict[str, Any],
                      lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                      question_type: str,
                      intent_result: Optional[IntentResult] = None,
                      normalized: Optional[NormalizedQuery] = None,
                      resolved_concepts: Optional[List[str]] = None,
                      unresolved_terms: Optional[List[str]] = None) -> Tuple[str, float, float]:
        """Build answer from all available sources, using normalized terms."""
        intent = intent_result.intent if intent_result else IntentType.GENERAL

        # Knowledge Query Engine: when the query is about a single concept,
        # answer from the Knowledge Graph (never from raw document chunks).
        if intent in (IntentType.KNOWLEDGE_EXPLANATION, IntentType.FACT_LOOKUP):
            topic = (resolved_concepts or [None])[0] or (entities[0] if entities else concepts[0] if concepts else "")
            if not topic:
                topic = self._infer_topic(query)
            if topic:
                graph_ans = self._graph_concept_answer(topic, query)
                if graph_ans is not None:
                    return graph_ans
                return (
                    self._build_clean_insufficient_answer(
                        unresolved_terms or [topic], entities,
                        resolved_concepts=resolved_concepts,
                        unresolved_terms=unresolved_terms,
                    ),
                    0.1, 0.9,
                )

        # Handler map: every IntentType has a dedicated builder
        handlers = {
            IntentType.KNOWLEDGE_EXPLANATION: self._build_explanation_answer,
            IntentType.KNOWLEDGE_LIST: self._build_list_answer,
            IntentType.KNOWLEDGE_COUNT: self._build_count_answer,
            IntentType.KNOWLEDGE_INVENTORY: self._build_inventory_answer,
            IntentType.FACT_LOOKUP: self._build_fact_lookup_answer,
            IntentType.COMPARISON: self._build_comparison_answer,
            IntentType.CAUSAL_REASONING: self._build_causal_answer,
            IntentType.DEDUCTION: self._build_deduction_answer,
            IntentType.SIMULATION: self._build_simulation_answer,
            IntentType.HYPOTHESIS_GENERATION: self._build_hypothesis_answer,
            IntentType.LEARNING_REQUEST: self._build_learning_answer,
        }

        handler = handlers.get(intent)
        if handler:
            return handler(query, embedding, concepts, entities, mem_items,
                           reasoning_output, sufficiency, lang_result, kg_result,
                           question_type, intent_result, normalized)

        return self._build_general_answer(query, embedding, concepts, entities, mem_items,
                                          reasoning_output, sufficiency, lang_result, kg_result,
                                          question_type, intent_result, normalized,
                                          resolved_concepts=resolved_concepts,
                                          unresolved_terms=unresolved_terms)

    def _self_knowledge_scope(self, query: str, entities: List[str]) -> Optional[str]:
        """Detects questions about AEON's own knowledge store.

        Returns "concepts", "entities" or "knowledge"; None when the query is
        about an external subject (entities present) or unrelated. Only
        triggers so that count/list of internal knowledge read the concept
        store instead of raw memory items.
        """
        if entities:
            return None
        q = query.lower()
        if "concett" in q or "concept" in q:
            return "concepts"
        if "entit" in q:
            return "entities"
        if any(w in q for w in (
            "cosa sai", "cose sai", "cosa conosci", "cose conosci",
            "cosa so", "cose che conosco", "conoscenze", "hai imparato",
            "argomenti", "temi", "sai",
        )):
            return "knowledge"
        return None

    def _self_knowledge_labels(self, scope: str) -> List[str]:
        labels: List[str] = []
        if scope == "entities" and self._ontology is not None:
            nodes = getattr(self._ontology, "nodes", {})
            for node in nodes.values():
                name = getattr(node, "name", "") or ""
                kind = getattr(node, "node_type", "") or ""
                if name and (not kind or kind == "entity"):
                    labels.append(str(name))
            return sorted(set(labels))[:20]
        store = getattr(self._concepts, "concepts", None) if self._concepts else None
        if not store:
            return labels
        for c in sorted(store.values(), key=lambda c: c.confidence, reverse=True):
            label = getattr(c, "label", "") or getattr(c, "linguistic_name", "") or ""
            if label:
                labels.append(str(label))
        return labels[:20]

    def _count_self_knowledge(self, scope: str) -> Optional[Tuple[str, float, float]]:
        labels = self._self_knowledge_labels(scope)
        total = len(labels)
        if total == 0:
            return "Non ho ancora formato conoscenze su questo.", 0.3, 0.7
        conf = min(0.6, 0.4 + 0.02 * total)
        label = "entità" if scope == "entities" else "concetti"
        return f"Ho {total} {label}.", conf, 1.0 - conf

    def _build_list_answer(self, query: str, embedding: np.ndarray,
                           concepts: List[str], entities: List[str],
                           mem_items: List, reasoning_output: Any,
                           sufficiency: Dict[str, Any],
                           lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                           question_type: str,
                           intent_result: Optional[IntentResult] = None,
                           normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        target = entities[0].capitalize() if entities else "questo argomento"
        scope = self._self_knowledge_scope(query, entities)
        if scope:
            labels = self._self_knowledge_labels(scope)
            if labels:
                conf = min(0.8, 0.5 + 0.02 * len(labels))
                title = "Ecco le entità che conosco:" if scope == "entities" else "Ecco i concetti che ho formato:"
                return title + "\n" + "\n".join(f"- {l}" for l in labels), conf, 1.0 - conf
            return f"Non ho ancora formato concetti.", 0.3, 0.7
        if not mem_items:
            return f"Non ho trovato elementi specifici su {target}.", 0.2, 0.8
        items = []
        seen = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            if content and len(content) > 5 and content not in seen:
                items.append(content)
                seen.add(content)
        if not items:
            return f"Non ho trovato elementi specifici su {target}.", 0.2, 0.8
        if len(items) == 1:
            return items[0], 0.7, 0.1
        list_item = max(items, key=lambda x: x.count(",") + x.count(":") if len(x) < 300 else 0)
        if list_item and list_item.count(",") >= 3:
            return list_item, 0.7, 0.1
        numbered = "\n".join(f"{i+1}. {item}" for i, item in enumerate(items[:10]))
        return f"Ecco gli elementi su {target}:\n{numbered}", 0.7, 0.1

    def _build_count_answer(self, query: str, embedding: np.ndarray,
                            concepts: List[str], entities: List[str],
                            mem_items: List, reasoning_output: Any,
                            sufficiency: Dict[str, Any],
                            lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                            question_type: str,
                            intent_result: Optional[IntentResult] = None,
                            normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        target = entities[0].capitalize() if entities else ""
        query_plan = normalized.query_plan if normalized else None

        # ── STEP 0: Questions about AEON's own knowledge → concept store ──
        scope = self._self_knowledge_scope(query, entities)
        if scope:
            count_result = self._count_self_knowledge(scope)
            if count_result:
                return count_result

        # ── STEP 1: Try explicit fact retrieval ──
        fact_result = self._find_explicit_count_fact(
            query, entities, concepts, mem_items, query_plan)
        if fact_result:
            return fact_result

        # ── STEP 2: Knowledge Graph structured query ──
        kg_count_result = self._count_from_knowledge_graph(
            entities, concepts, query_plan)
        if kg_count_result:
            return kg_count_result

        # ── STEP 3: Fallback to filtered memory content ──
        subject = getattr(query_plan, 'subject', '') if query_plan else ''
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''

        items = []
        seen = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            if content and len(content) > 5 and content not in seen:
                items.append(content)
                seen.add(content)

        # Filter by target_type if known
        if target_type:
            filtered = [c for c in items if target_type.lower() in c.lower()]
            if filtered:
                items = filtered

        list_items = [i for i in items if i.count(",") >= 2]
        if list_items and not target_type:
            best = max(list_items, key=lambda x: x.count(","))
            count = best.count(",") + 1
            conf = min(0.5, 0.3 + 0.02 * count)
            entity_label = subject.capitalize() if subject else target
            return f"{entity_label} contiene {count} elementi." if entity_label else f"Sono stati trovati {count} elementi.", conf, 1.0 - conf

        count = len(items)
        if count == 0:
            entity_label = subject.capitalize() if subject else target
            if entity_label:
                return (f"Non ho trovato elementi da contare su {entity_label}."), 0.2, 0.8
            return "Non ho trovato elementi.", 0.2, 0.8
        conf = min(0.5, 0.3 + 0.02 * count)
        entity_label = subject.capitalize() if subject else target
        return f"{entity_label} contiene {count} elementi." if entity_label else f"Sono stati trovati {count} elementi.", conf, 1.0 - conf

    def _find_explicit_count_fact(self, query: str, entities: List[str],
                                   concepts: List[str], mem_items: List,
                                   query_plan) -> Optional[Tuple[str, float, float]]:
        """Search for an explicit factual statement containing a count.

        Looks for patterns like:
          "Il sistema solare contiene otto pianeti"
          "There are 8 planets in the solar system"
        """
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''
        subject = getattr(query_plan, 'subject', '') if query_plan else ''

        # Italian/English number words
        number_words = {
            "zero": 0, "uno": 1, "una": 1, "un": 1, "due": 2, "tre": 3,
            "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
            "nove": 9, "dieci": 10, "undici": 11, "dodici": 12,
            "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10, "eleven": 11, "twelve": 12,
        }
        digit_pattern = re.compile(r'\b(\d+)\b')

        for item in mem_items:
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''
            item_conf = safe_confidence(getattr(item, 'confidence', 0.0), 0.5)
            content_lower = content.lower()

            # Relevance check: subject or target_type must appear
            if subject and subject.lower() not in content_lower:
                if target_type and target_type.lower() not in content_lower:
                    continue

            # Try to find a number (digit or word)
            number = None
            digit_match = digit_pattern.search(content)
            if digit_match:
                try:
                    number = int(digit_match.group(1))
                except ValueError:
                    pass
            else:
                counting_verbs = (
                    r'\b(ha|hanno|contiene|contengono|ci\s+sono|c[íì]\s+sono|'
                    r'has|have|contains|contain|there\s+are|there\s+is|'
                    r'con|with|composto\s+da|formato\s+da)\b'
                )
                has_counting_verb = re.search(counting_verbs, content_lower)
                for word, val in number_words.items():
                    if len(word) <= 1 and val == 1:
                        continue
                    if word in ("un", "uno") and val == 1:
                        continue
                    if word == "una" and val == 1 and not has_counting_verb:
                        continue
                    pattern = r'\b' + word + r'\b'
                    if re.search(pattern, content_lower):
                        number = val
                        break

            if number is not None and number > 0:
                # Build a rich answer
                name_map = {
                    "pianeta": "pianeti",
                    "planet": "planets",
                    "satellite": "satelliti",
                    "stella": "stelle",
                    "star": "stars",
                    "moon": "lune",
                    "luna": "lune",
                }
                plural_type = name_map.get(target_type, target_type + "i" if target_type else "")
                if not plural_type:
                    plural_type = target_type

                entity_label = subject.capitalize() if subject else entities[0].capitalize() if entities else ""
                if entity_label:
                    answer = f"{entity_label} contiene {number} {plural_type if plural_type else 'elementi'}."
                else:
                    answer = f"Sono {number} {plural_type if plural_type else 'elementi'}."

                conf = min(0.95, item_conf + 0.2)
                return answer, conf, 1.0 - conf

        return None

    def _count_from_knowledge_graph(self, entities: List[str],
                                     concepts: List[str],
                                     query_plan) -> Optional[Tuple[str, float, float]]:
        """Query the Knowledge Graph for typed count results."""
        kg = self._kg
        if not kg:
            return None

        subject = getattr(query_plan, 'subject', '') if query_plan else ''
        relation = getattr(query_plan, 'relation', '') if query_plan else ''
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''

        if not subject:
            return None

        try:
            if hasattr(kg, 'get_related'):
                related = kg.get_related(subject=subject, relation=relation,
                                         target_type=target_type)
                if related:
                    count = len(related)
                    names = [r.get("node", {}).get("label", "") for r in related
                             if r.get("node", {}).get("label", "")]
                    names = [n for n in names if n]

                    if names:
                        name_list = ", ".join(names[:8])
                        if count > 8:
                            name_list += f" e altri {count - 8}"
                        answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}: {name_list}."
                    else:
                        answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}."
                    return answer, 0.95, 0.05

            # Fallback: search nodes by type and check relation
            if hasattr(kg, 'find_nodes_by_type') and target_type:
                typed_nodes = kg.find_nodes_by_type(target_type)
                if subject and hasattr(kg, 'find_node'):
                    subject_node = kg.find_node(subject)
                    if subject_node and hasattr(kg, 'get_neighbors'):
                        neighbors = kg.get_neighbors(subject_node.id)
                        typed_related = [
                            n for nid, n in neighbors.items()
                            if n.get("node", {}).get("type", "") == target_type
                        ]
                        count = len(typed_related)
                        if count > 0:
                            answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}."
                            return answer, 0.90, 0.10
        except Exception as e:
            log.debug(f"KG count error for '{subject}': {e}")

        return None

    def _build_inventory_answer(self, query: str, embedding: np.ndarray,
                                concepts: List[str], entities: List[str],
                                mem_items: List, reasoning_output: Any,
                                sufficiency: Dict[str, Any],
                                lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                question_type: str,
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        """Build a knowledge inventory from memory and KG."""
        domains = set()
        known_entities = set()
        sources = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            source = getattr(m, 'source', '') or ''
            if source:
                sources.add(source)
            # Extract potential domain labels from content
            if content and len(content) > 3:
                words = content.split()
                if len(words) <= 5:
                    known_entities.add(content)
                elif ":" in content:
                    domain = content.split(":")[0].strip()
                    if domain:
                        domains.add(domain)

        kg_nodes = kg_result.get("nodes", [])
        for node in kg_nodes:
            label = node.get("label", node.get("id", ""))
            if label:
                known_entities.add(label)

        if not domains and not known_entities:
            return "Non ho ancora conoscenze memorizzate. Chiedimi qualcosa o insegnami nuovi concetti.", 0.3, 0.7

        parts = []
        if domains:
            parts.append("Domini: " + ", ".join(sorted(domains)[:10]))
        if known_entities:
            parts.append("Entità: " + ", ".join(sorted(known_entities)[:15]))
        if sources:
            parts.append("Fonti: " + ", ".join(sorted(sources)[:5]))

        answer = "Ecco cosa conosco:\n" + "\n".join(parts)
        conf = min(0.95, 0.5 + 0.05 * len(known_entities))
        return answer, conf, max(0.05, 1.0 - conf)

    def _build_fact_lookup_answer(self, query: str, embedding: np.ndarray,
                                   concepts: List[str], entities: List[str],
                                   mem_items: List, reasoning_output: Any,
                                   sufficiency: Dict[str, Any],
                                   lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                   question_type: str,
                                   intent_result: Optional[IntentResult] = None,
                                   normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = getattr(reasoning_output, 'conclusion', None) or str(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else ""
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_comparison_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = getattr(reasoning_output, 'conclusion', None) or str(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), 0.7, 0.1
        if entities:
            a, b = entities[0], entities[1] if len(entities) > 1 else ""
            ans_a = self._graph_concept_answer(a, query)
            ans_b = self._graph_concept_answer(b, query) if b else None
            if ans_a is not None or ans_b is not None:
                lines = []
                if ans_a is not None:
                    lines.append(f"**{a.capitalize()}**\n{ans_a[0]}")
                if ans_b is not None:
                    lines.append(f"**{b.capitalize()}**\n{ans_b[0]}")
                missing = [t for t in (a, b) if t and not
                           (self._kg and self._kg.find_node(t))]
                if missing:
                    lines.append(
                        f"Non ho ancora appreso conoscenze su {', '.join(missing)}.")
                conf = max(0.3, ans_a[1] if ans_a is not None else ans_b[1])
                return "Confronto:\n" + "\n\n".join(lines), conf, 1.0 - conf
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _reasoning_conclusion_text(self, reasoning_output: Any) -> str:
        """Extract a real reasoning conclusion.

        Never returns the object repr: a ReasoningTrace without a
        conclusion is not an answer, so a "perché X?" query without
        sufficient relational knowledge falls back to the Knowledge
        Graph explanation instead of dumping the trace object."""
        if reasoning_output is None:
            return ""
        conclusion = getattr(reasoning_output, "conclusion", None)
        if isinstance(conclusion, str) and len(conclusion.strip()) > 10:
            return conclusion.strip()
        if isinstance(reasoning_output, str) and len(reasoning_output.strip()) > 10:
            return reasoning_output.strip()
        return ""

    def _build_causal_answer(self, query: str, embedding: np.ndarray,
                              concepts: List[str], entities: List[str],
                              mem_items: List, reasoning_output: Any,
                              sufficiency: Dict[str, Any],
                              lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                              question_type: str,
                              intent_result: Optional[IntentResult] = None,
                              normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._reasoning_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else ""
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_deduction_answer(self, query: str, embedding: np.ndarray,
                                 concepts: List[str], entities: List[str],
                                 mem_items: List, reasoning_output: Any,
                                 sufficiency: Dict[str, Any],
                                 lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                 question_type: str,
                                 intent_result: Optional[IntentResult] = None,
                                 normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._reasoning_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else "this"
        return f"Per deduzione logica, partendo dalle premesse disponibili su {topic}, la conclusione più probabile è...", 0.5, 0.3

    def _build_simulation_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        topic = (entities[0] if entities else concepts[0] if concepts else "this scenario")
        answer = (
            f"If we consider {topic}, the likely outcome would depend on "
            f"several interacting factors. A simulation would need to account "
            f"for initial conditions, environmental parameters, and feedback loops."
        )
        return answer, 0.5, 0.3

    def _build_hypothesis_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = getattr(reasoning_output, 'conclusion', None) or str(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else "this"
        return f"Possibile ipotesi su {topic}: sulla base delle informazioni disponibili, si può formulare l'ipotesi che...", 0.4, 0.4

    def _build_learning_answer(self, query: str, embedding: np.ndarray,
                                concepts: List[str], entities: List[str],
                                mem_items: List, reasoning_output: Any,
                                sufficiency: Dict[str, Any],
                                lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                question_type: str,
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        topic = entities[0] if entities else concepts[0] if concepts else ""
        if topic:
            return f"Ho memorizzato le informazioni su {topic}. Posso utilizzarle per rispondere a domande future.", 0.8, 0.05
        return "Ho appreso la nuova informazione. Puoi chiedermi qualcosa in proposito.", 0.8, 0.05

    def _build_explanation_answer(self, query: str, embedding: np.ndarray,
                                   concepts: List[str], entities: List[str],
                                   mem_items: List, reasoning_output: Any,
                                   sufficiency: Dict[str, Any],
                                   lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                   question_type: str,
                                   intent_result: Optional[IntentResult] = None,
                                   normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._reasoning_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else ""
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        if sufficiency.get("knowledge_available", False) and (concepts or entities):
            topic = entities[0] if entities else concepts[0]
            return f"Ecco cosa so su {topic}: ...", 0.4, 0.3
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_general_answer(self, query: str, embedding: np.ndarray,
                               concepts: List[str], entities: List[str],
                               mem_items: List, reasoning_output: Any,
                               sufficiency: Dict[str, Any],
                               lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                               question_type: str,
                               intent_result: Optional[IntentResult] = None,
                               normalized: Optional[NormalizedQuery] = None,
                               resolved_concepts: Optional[List[str]] = None,
                               unresolved_terms: Optional[List[str]] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._reasoning_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = (resolved_concepts or [None])[0] or (entities[0] if entities else concepts[0] if concepts else "")
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return (
                self._build_clean_insufficient_answer(
                    unresolved_terms or [topic], entities,
                    resolved_concepts=resolved_concepts,
                    unresolved_terms=unresolved_terms,
                ),
                0.1, 0.9,
            )
        if sufficiency.get("knowledge_available", False) and (concepts or entities):
            topic = entities[0] if entities else concepts[0]
            return f"Based on available knowledge, {topic} is a concept in the knowledge base.", 0.4, 0.3
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(
            missing, entities,
            resolved_concepts=resolved_concepts,
            unresolved_terms=unresolved_terms,
        ), 0.1, 0.9

    def _infer_topic(self, query: str) -> str:
        """Extract the likely concept topic from a bare "cos'è X?" query."""
        q = query.strip().strip("?¿!.")
        if not q:
            return ""
        q = re.sub(
            r"^(cos'?\s*è|che\s+cos'?\s*è|cosa\s+(?:è|e'|e)\s+|che\s+cosa\s+è\s+|"
            r"what\s+is\s+|what's\s+|what\s+are\s+|explain\s+|spiegami\s+|"
            r"spiega\s+|mi\s+spieghi\s+|descrivi\s+|definisci\s+)",
            "", q, flags=re.I,
        )
        q = q.strip()
        if not q:
            return ""
        tokens = [t for t in q.split() if len(t) > 2]
        if not tokens:
            return q
        stop = {"della", "delle", "degli", "del", "dello", "che", "per", "come",
                "cosa", "quale", "quali", "con", "senza", "anche", "nel", "nella"}
        meaningful = [t for t in tokens if t.lower() not in stop]
        candidate = meaningful[-1] if meaningful else tokens[-1]
        return candidate.strip(".,;:!?")

    def _graph_concept_answer(self, topic: str,
                              query: str = "") -> Optional[Tuple[str, float, float]]:
        """Knowledge Query Engine: answer from the Knowledge Graph only.

        Composes definition, relations, facts, inferences, examples, code,
        reasonings and procedures from the SelfMemoryView. Hypotheses are
        never included. Each section carries its own sources. Returns None
        when the concept does not exist in the graph (the caller must not
        invent knowledge).
        """
        if not topic or self._kg is None or self._semantic_memory is None:
            return None
        node = self._kg.find_node(topic)
        if node is None:
            return None
        view = self._semantic_memory.get(topic)
        if not view.exists:
            return None
        has_substance = any([
            view.definition,
            view.known_facts,
            view.relations,
            view.derived_knowledge,
            view.code_examples,
            view.examples,
            view.reasonings,
            view.procedures,
        ])
        if not has_substance:
            return None
        parts = [f"{topic.upper()}"]

        def _fmt_sources(source_list):
            names = [s.get("source") or s.get("url") or s.get("author")
                     for s in source_list if s]
            names = [n for n in names if n]
            if not names:
                return ""
            return f" [Fonti: {', '.join(dict.fromkeys(names))}]"

        if view.definition:
            parts.append(
                f"Definizione: {view.definition}"
                + _fmt_sources(view.sources_detail[:5]))
        elif not view.known_facts:
            parts.append("Definizione: nessuna definizione memorizzata")

        if view.known_facts:
            fact_lines = []
            for f in view.known_facts[:10]:
                line = f"  - {f['content'][:220]}"
                fs = _fmt_sources(f.get("sources", []))
                line += f" (conf. {f.get('confidence', 0):.2f})" + fs
                fact_lines.append(line)
            parts.append(f"Fatti ({len(view.known_facts)}):\n" + "\n".join(fact_lines))

        if view.relations:
            rels = "\n".join(
                f"  - {r['relation_type']} → {r['target']}"
                for r in view.relations[:12])
            parts.append(f"Relazioni ({view.connections}):\n{rels}")

        if view.derived_knowledge:
            inf_lines = []
            for d in view.derived_knowledge[:5]:
                line = f"  - {d['content'][:220]} (conf. {d.get('confidence', 0):.2f})"
                if d.get("rules"):
                    line += " [regole: " + ", ".join(d["rules"][:2]) + "]"
                if d.get("premises"):
                    line += " [da: " + ", ".join(str(p)[:60] for p in d["premises"][:2]) + "]"
                inf_lines.append(line)
            parts.append("Conoscenza derivata:\n" + "\n".join(inf_lines))

        if view.code_examples:
            parts.append(
                "Codice:\n" + "\n".join(f"  {c}" for c in view.code_examples[:3]))
        if view.examples:
            parts.append(
                "Esempi:\n" + "\n".join(f"  - {e[:160]}" for e in view.examples[:3]))
        if view.reasonings:
            parts.append(
                "Ragionamenti:\n" + "\n".join(
                    f"  - {r[:160]}" for r in view.reasonings[:3]))
        if view.procedures:
            parts.append(
                "Procedure:\n" + "\n".join(
                    f"  - {p[:160]}" for p in view.procedures[:3]))
        parts.append(
            f"Consolidamento: {view.consolidation:.0f}% "
            f"(livello {view.tier}), {view.connections} connessioni, "
            f"usi: {view.uses} | Confidenza: concetto {view.concept_confidence:.2f}, "
            f"fonti {view.source_confidence:.2f}, "
            f"inferenze {view.inference_confidence:.2f}, "
            f"globale {view.overall_confidence:.2f}")
        conf = max(0.3, min(0.95, view.overall_confidence or view.consolidation / 100.0))
        return "\n".join(parts), conf, 1.0 - conf

    def _get_meaningful_missing(self, sufficiency: Dict[str, Any],
                                entities: List[str], concepts: List[str]) -> List[str]:
        """Return missing terms excluding linguistic operators."""
        raw = sufficiency.get("missing_information", concepts)
        return [t for t in raw if t.lower() not in _LINGUISTIC_OPERATORS and len(t) > 2]

    def _build_clean_insufficient_answer(self, missing: List[str], entities: List[str],
                                         resolved_concepts: Optional[List[str]] = None,
                                         unresolved_terms: Optional[List[str]] = None,
                                         partial_signals: bool = False) -> str:
        """Distinguish Missing Knowledge from Unknown Knowledge.

        - Domain known (canonical concept resolved) but relation/term
          unknown: 'Conosco il concetto X, ma ...'
        - Domain unknown: nothing resolved at all.
        - Partial signals present (memory items / candidates in progress):
          the state is 'preliminary', not 'no knowledge'.
        """
        known = [c for c in (resolved_concepts or []) if c]
        unknown = [u for u in (unresolved_terms or []) if u]
        payload = [p for p in (unknown or missing or entities) if p]

        if known and payload:
            known_str = ", ".join(known[:3])
            unknown_str = ", ".join(payload[:3])
            return (
                f"Conosco il concetto {known_str}, ma non possiedo ancora "
                f"conoscenza consolidata relativa a {unknown_str} né relazioni "
                f"validate tra {known_str} e {unknown_str}."
            )
        if known and not payload:
            known_str = ", ".join(known[:3])
            return (
                f"Conosco il concetto {known_str}, ma la conoscenza consolidata "
                f"disponibile non è sufficiente per rispondere alla richiesta."
            )
        if payload:
            concepts_str = ", ".join(payload[:3])
            if partial_signals:
                return (
                    f"La conoscenza su {concepts_str} è ancora preliminare: "
                    f"esistono segnali parziali (memoria o candidati in attesa "
                    f"di validazione) ma nessuna conoscenza consolidata "
                    f"sufficiente per rispondere con certezza."
                )
            return (
                f"Non possiedo ancora conoscenza consolidata su {concepts_str}."
            )
        return (
            "Non possiedo ancora conoscenza sufficiente per rispondere."
        )

    def _build_graceful_no_knowledge_answer(
        self, missing: List[str], entities: List[str],
        mode_result: Any,
    ) -> str:
        """Build a graceful answer when no knowledge exists, using ResponseMode context."""
        payload = entities or missing
        topic = ", ".join(payload[:3]) if payload else "questo argomento"

        if mode_result and hasattr(mode_result, 'mode'):
            mode = mode_result.mode
            if mode == ResponseMode.EXPLORATORY:
                return (
                    f"Non ho ancora conoscenza consolidata su {topic}, "
                    f"ma posso esplorare il concetto basandomi su segnali parziali. "
                    f"Cercherò di costruire una risposta utile nonostante l'incertezza."
                )
            elif mode == ResponseMode.LOW_CONFIDENCE:
                return (
                    f"La conoscenza disponibile su {topic} e limitata, "
                    f"ma posso fornire una risposta esplorativa con le informazioni parziali a disposizione."
                )

        return (
            f"Sto ancora costruendo la mia conoscenza su {topic}. "
            f"Ecco cosa ho trovato finora:"
        )

    def _build_from_fragments(self, fused_knowledge: Any, mode_result: Any) -> str:
        """Build answer from fused knowledge fragments when direct answer generation fails."""
        fragments = fused_knowledge.fused_answer_fragments if hasattr(fused_knowledge, 'fused_answer_fragments') else []
        evidence = fused_knowledge.evidence if hasattr(fused_knowledge, 'evidence') else []

        if not fragments and not evidence:
            return ""

        parts = []
        if fragments:
            parts.append(fragments[0][:300])

        if evidence:
            top_evidence = evidence[0]
            content = getattr(top_evidence, 'content', '')
            if content and content not in parts[0] if parts else True:
                parts.append(content[:200])

        return " ".join(parts)[:500] if parts else ""

    def _run_reflection(self, query: str, embedding: np.ndarray,
                        answer: str, confidence: float, doubt: float,
                        reasoning_output: Any, mem_items: List,
                        sufficiency: Dict[str, Any]) -> Dict[str, Any]:
        if self._reflection:
            return self._reflection.reflect(
                question=query,
                embedding=embedding,
                candidate_answer=answer,
                confidence=confidence,
                doubt=doubt,
                reasoning_output=reasoning_output,
                memory_items=mem_items,
            )
        return {"answer_allowed": True, "knowledge_state": "unknown",
                "warnings": []}

    def _compute_confidence_breakdown(
        self, sufficiency: Dict[str, Any], mem_items: List,
        reasoning_output: Any, lang_result: Dict[str, Any],
        reasoning_status: str = "",
    ) -> Dict[str, float]:
        source_conf = safe_confidence(sufficiency.get("confidence", 0.0))
        confs = [safe_confidence(getattr(i, 'confidence', 0.5)) for i in mem_items]
        evidence_conf = float(np.mean(confs)) if confs else 0.0
        coherence_conf = safe_confidence((source_conf + evidence_conf) / 2) if mem_items else source_conf
        reasoning_conf = 0.0
        if reasoning_output is not None:
            rc = safe_confidence(getattr(reasoning_output, 'confidence', None))
            if rc is not None:
                reasoning_conf = rc

        return {
            "source": round(source_conf, 4),
            "evidence": round(evidence_conf, 4),
            "coherence": round(coherence_conf, 4),
            "reasoning": round(reasoning_conf, 4),
        }

    def _build_source_trace(self, mem_items: List, query_plan=None) -> List[Dict]:
        """Build a detailed source trace with confidence per item.

        Returns a list of dicts with source, fact, and confidence.
        """
        trace: List[Dict] = []
        for item in mem_items[:5]:
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''
            conf = safe_confidence(getattr(item, 'confidence', 0.0))
            trace.append(annotate(
                {
                    "source": source,
                    "fact": content[:200] if content else "",
                    "confidence": conf,
                },
                CognitiveArtifactType.RETRIEVAL_CONTEXT,
                producer="cognitive_router",
                memory="retrieval",
                validation_level="",
                confidence=conf,
                provenance=source,
            ))
        return trace

    def _build_documentary_evidence(self, resolved_concepts: List[str],
                                    kg_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evidence = verifiable origin of consolidated knowledge.

        Only document-like sources qualify (documents, books, articles,
        PEPs, manuals, repositories, datasets, official documentation).
        Temporary data (ephemeral memory, hypotheses, web cache,
        conversations) never appears here.
        """
        evidence: List[Dict[str, Any]] = []
        seen: set = set()
        try:
            if self._squ is not None:
                for label in (resolved_concepts or [])[:5]:
                    for item in self._squ.concept_evidence(label, limit=4):
                        name = item.get("source", "")
                        if not name or name.lower() in seen:
                            continue
                        seen.add(name.lower())
                        annotate(
                            item,
                            CognitiveArtifactType.VALIDATED_KNOWLEDGE,
                            producer="semantic_query_understanding",
                            memory="knowledge_graph",
                            validation_level="validated",
                            confidence=item.get("confidence"),
                            provenance=name,
                        )
                        evidence.append(item)
                        if len(evidence) >= 8:
                            return evidence
        except Exception:
            log.debug("documentary evidence build failed", exc_info=True)
        if not evidence:
            # Fallback: a validated Knowledge Graph node without detailed
            # sources is still consolidated evidence (node + provenance).
            for label in (resolved_concepts or [])[:5]:
                node = self._kg.find_node(label) if self._kg else None
                if node is None:
                    continue
                src_name = str(getattr(node, "source", "") or "").strip()
                if not src_name:
                    src_name = "knowledge_graph"
                if src_name.lower() in seen:
                    continue
                seen.add(src_name.lower())
                content = str(getattr(node, "description", "") or "").strip() or label
                evidence.append(annotate(
                    {
                        "source": src_name,
                        "source_type": "knowledge_graph",
                        "confidence": round(
                            float(getattr(node, "confidence", 0.5)), 3),
                        "content": content[:200],
                    },
                    CognitiveArtifactType.VALIDATED_KNOWLEDGE,
                    producer="semantic_query_understanding",
                    memory="knowledge_graph",
                    validation_level="validated",
                    confidence=getattr(node, "confidence", 0.5),
                    provenance=src_name,
                ))
                if len(evidence) >= 8:
                    return evidence
        return evidence

    def _consolidated_evidence_items(self, mem_items: List) -> List:
        """Evidence gate: only consolidated sources (validated documents,
        knowledge graph, consolidated knowledge) qualify as narrative
        evidence. Temporary/learning signals (hypotheses, patterns,
        ephemeral memory, curiosity, previous queries) are excluded."""
        if not mem_items:
            return []
        kept: List = []
        for item in mem_items:
            source = str(getattr(item, "source", "") or "")
            if not source or source.lower() in _EVIDENCE_SOURCE_NAMES:
                continue
            kept.append(item)
        return kept

    def _build_consultation_context(self, mem_items: List,
                                    query: str = "",
                                    normalized: Optional[NormalizedQuery] = None) -> List[Dict[str, Any]]:
        """Context = elements used during consultation: query terms,
        episodic/temporary memory, cache, conversation state. Context
        supports reasoning but is never evidence."""
        context: List[Dict[str, Any]] = []
        if query:
            context.append(annotate(
                {"type": "query", "content": query[:120]},
                CognitiveArtifactType.RETRIEVAL_CONTEXT,
                producer="cognitive_router",
                memory="query",
                validation_level="",
            ))
        if normalized is not None:
            for term in (getattr(normalized, "search_terms", None) or [])[:5]:
                context.append(annotate(
                    {"type": "query_term", "content": str(term)[:80]},
                    CognitiveArtifactType.RETRIEVAL_CONTEXT,
                    producer="query_normalizer",
                    memory="query",
                    validation_level="",
                ))
        for item in (mem_items or [])[:5]:
            source = str(getattr(item, "source", "") or "")
            if not source or source.lower() in _EVIDENCE_SOURCE_NAMES:
                continue
            context.append(annotate(
                {
                    "type": "temporary_memory",
                    "source": source,
                    "content": (str(getattr(item, "content", "")) or "")[:150],
                },
                CognitiveArtifactType.EPISODIC_MEMORY,
                producer="evolutionary_memory",
                memory="episodic",
                validation_level="",
                confidence=getattr(item, "confidence", 0.0),
                provenance=source,
            ))
        return context[:10]

    def _build_cognitive_reasoning(self, query: str,
                                   resolved_concepts: List[str],
                                   unresolved_terms: List[str],
                                   kg_result: Dict[str, Any],
                                   reasoning_output: Any = None,
                                   reasoning_status: str = "NOT_REQUIRED") -> Dict[str, Any]:
        """Reasoning as an understandable cognitive process: premises,
        inference, conclusion. Never debug messages."""
        premises: List[str] = []
        inference: str = ""
        conclusion: str = ""

        for label in (resolved_concepts or [])[:3]:
            node = None
            try:
                node = self._kg.find_node(label) if self._kg else None
            except Exception:
                node = None
            if node is None:
                continue
            description = (str(getattr(node, "description", "")) or "").strip()
            if description:
                premises.append(f"{label} è un concetto consolidato: {description[:140]}")
            facts = getattr(node, "facts", None) or []
            for fact in facts[:2]:
                content = str(getattr(fact, "content", "") or "").strip()
                if content:
                    premises.append(f"{label}: {content[:140]}")
        if not premises and resolved_concepts:
            premises.append(
                f"{', '.join(resolved_concepts[:3])} è presente nella memoria semantica consolidata."
            )
        if unresolved_terms:
            premises.append(
                f"La query riguarda {', '.join(unresolved_terms[:3])}."
            )

        if reasoning_output is not None:
            rule = "inferenza deduttiva dalle premesse estratte dalla memoria consolidata"
            conclusion = str(getattr(reasoning_output, "conclusion", "") or "")
            inference = (
                "Il ragionamento ha prodotto una conclusione basata sulle "
                "premesse estratte dalla memoria consolidata."
            )
        elif resolved_concepts and unresolved_terms:
            rule = "composizione parziale: dominio noto con relazione mancante verso i termini"
            known = ", ".join(resolved_concepts[:3])
            unknown = ", ".join(unresolved_terms[:3])
            inference = (
                f"La richiesta riguarda un dominio conosciuto ({known}), "
                f"ma la relazione con {unknown} non è presente nella memoria consolidata."
            )
            conclusion = (
                f"Le informazioni richieste su {unknown} non sono presenti nella "
                f"memoria consolidata; è stato registrato un Knowledge Gap per "
                f"acquisizione futura."
            )
        elif resolved_concepts:
            rule = "riconoscimento del dominio dalle premesse consolidate"
            known = ", ".join(resolved_concepts[:3])
            inference = (
                f"La richiesta riguarda un dominio conosciuto ({known})."
            )
            conclusion = (
                "La conoscenza consolidata disponibile non è sufficiente per "
                "una risposta completa."
            )
        elif unresolved_terms:
            rule = "riconoscimento di termini non risolti"
            unknown = ", ".join(unresolved_terms[:3])
            inference = (
                "La richiesta riguarda termini che non risolvono ad alcun "
                "concetto consolidato."
            )
            conclusion = (
                f"Non è presente conoscenza consolidata relativa a {unknown}; "
                f"è stato registrato un Knowledge Gap per acquisizione futura."
            )
        else:
            rule = "assenza di concetti risolti"
            inference = (
                "La richiesta non ha prodotto riferimenti a concetti consolidati."
            )
            conclusion = (
                "Non è possibile formulare un giudizio di conoscenza senza "
                "concetti risolti nella memoria semantica."
            )

        return annotate(
            {
                "premises": premises[:6],
                "rule": rule,
                "inference": inference,
                "conclusion": conclusion[:400],
                "status": reasoning_status,
            },
            CognitiveArtifactType.REASONING_TRACE,
            producer="reasoning_engine",
            memory="none",
            validation_level="",
            confidence=getattr(reasoning_output, "confidence", 0.0)
            if reasoning_output is not None else 0.0,
            provenance="",
        )

    def _compute_knowledge_status(
        self, sufficiency: Dict[str, Any], mem_items: List,
        confidence: float, reflection_result: Dict[str, Any],
    ) -> str:
        k_status = reflection_result.get("knowledge_state", "unknown")
        safe_conf = safe_confidence(confidence)
        if sufficiency.get("knowledge_available", False) and safe_conf >= 0.7:
            k_status = "validated"
        elif safe_conf >= 0.4:
            k_status = "hypothesis"
        else:
            k_status = "observation"
        return k_status

    def _build_certainty_rationale(
        self, k_status: str, confidence: float,
        mem_items: List, sufficiency: Dict[str, Any],
        kg_nodes: List, resolved_concepts: List[str],
    ) -> Optional[str]:
        """Explicit motivation when certainty is low despite coverage.

        High memory/context coverage with low consolidated support must
        never surface as an unexplained low/unknown certainty."""
        if k_status == "validated":
            return None
        has_signals = bool(mem_items) or bool(kg_nodes) or bool(resolved_concepts)
        if not has_signals:
            return None
        n_consolidated = len(self._consolidated_evidence_items(mem_items))
        if k_status == "observation":
            if not kg_nodes and not resolved_concepts and n_consolidated == 0:
                return (
                    f"La copertura della memoria e completa "
                    f"({len(mem_items)} elementi consultati), ma nessuna fonte "
                    "consolidata (nodi del Knowledge Graph o documenti validati) "
                    "supporta la risposta: la certezza resta bassa senza "
                    "conoscenza verificata."
                )
            return (
                "La certezza e osservativa: gli elementi consultati non "
                "raggiungono la soglia di consolidamento richiesta."
            )
        if k_status == "hypothesis":
            return (
                "La certezza e ipotetica: le evidenze disponibili non "
                "raggiungono la soglia di validazione consolidata."
            )
        return None

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True, "total_traces": len(self._trace.get_all_traces())}


_STOP_WORDS = {
    "il", "lo", "la", "i", "gli", "le", "del", "dello", "della",
    "dei", "degli", "delle", "un", "uno", "una", "con", "su",
    "per", "tra", "fra", "che", "cosa", "come", "quando", "dove",
    "perche", "perché", "quale", "quali", "the", "a", "an", "is",
    "are", "was", "were", "do", "does", "did", "what", "which",
    "how", "where", "when", "why", "di", "a", "da", "in", "e",
    "è", "non", "se", "mi", "ti", "si", "ci", "vi",
}

_LINGUISTIC_OPERATORS = {
    "parlami", "dimmi", "spiegami", "raccontami", "descrivi",
    "illustrami", "fammi", "sapere",
    "tell", "explain", "describe", "show", "tell me",
    "quali", "quale", "qual", "come", "quanti", "quanto", "quanta",
    "cos", "cos'", "cos'è", "chi", "che", "cosa", "dove", "quando",
    "perché", "perche", "elenca", "elenco", "lista",
    "what", "which", "how", "why", "list", "count",
}

# Temporary/consultation sources that must never appear as evidence.
# Shared definition lives in core/cognitive/typing.py (imported above).

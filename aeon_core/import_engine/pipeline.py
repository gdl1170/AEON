from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .cognitive_event import CognitiveEvent
from .concept_extractor import ConceptExtractor, ConceptExtractionResult
from .contradiction import ContradictionDetector
from .document_parsers import DocumentParserFactory, ParseResult
from .ethical_evaluator import EthicalEvaluator
from .event_generator import CognitiveEventGenerator
from .evolution_controller import EvolutionController, EvolutionState
from .evolution_report import EvolutionReport, EvolutionReportGenerator
from .inference_engine import InferenceEngine
from .knowledge_graph_builder import KnowledgeGraphBuilder
from .language_understanding import LanguageUnderstanding, LanguageUnderstandingResult
from .memory_updater import MemoryUpdater
from .metacognition import MetacognitionModule
from .scheduler import CognitiveScheduler, ProgressInfo
from .aec_format import AECContent, AECFormat


@dataclass
class PipelineConfig:
    similarity_threshold: float = 0.75
    batch_size: int = 100
    reflection_every: int = 5
    consolidation_every: int = 10
    sleep_every: int = 20
    enable_ethics: bool = True
    enable_inference: bool = True
    enable_metacognition: bool = True
    enable_evolution: bool = True
    enable_scheduler: bool = True
    enable_aec_export: bool = False
    aec_export_path: str = ""


@dataclass
class PipelineResult:
    success: bool = False
    document: str = ""
    format: str = ""
    total_events: int = 0
    new_concepts: int = 0
    new_relations: int = 0
    merged_count: int = 0
    contradiction_count: int = 0
    approved_events: int = 0
    blocked_events: int = 0
    deductions: int = 0
    coherence: float = 1.0
    evolution: Optional[EvolutionState] = None
    report: Optional[EvolutionReport] = None
    aec_path: str = ""
    cognitive_events: List[CognitiveEvent] = field(default_factory=list)
    inference_events: List[CognitiveEvent] = field(default_factory=list)
    metacognition_events: List[CognitiveEvent] = field(default_factory=list)
    evolution_events: List[CognitiveEvent] = field(default_factory=list)
    memory_events: List[CognitiveEvent] = field(default_factory=list)
    error: str = ""
    concepts: List = field(default_factory=list)
    relations: List = field(default_factory=list)
    attributes: List = field(default_factory=list)


class ImportPipeline:
    def __init__(self, config: Optional[PipelineConfig] = None,
                 existing_knowledge: Optional[Dict] = None,
                 evolution_state: Optional[EvolutionState] = None):
        self.config = config or PipelineConfig()
        self.existing_knowledge = existing_knowledge or {"concepts": {}, "relations": []}

        self.language = LanguageUnderstanding()
        self.concept_extractor = ConceptExtractor()
        self.graph_builder = KnowledgeGraphBuilder()
        self.event_generator = CognitiveEventGenerator()
        self.ethics = EthicalEvaluator()
        self.memory_updater = MemoryUpdater(similarity_threshold=self.config.similarity_threshold)
        self.contradiction = ContradictionDetector()
        self.inference = InferenceEngine()
        self.metacognition = MetacognitionModule()
        self.evolution = EvolutionController(state=evolution_state)
        self.report_generator = EvolutionReportGenerator()
        self.scheduler = CognitiveScheduler(batch_size=self.config.batch_size)

        self._on_stage: Optional[Callable[[str, Any], None]] = None
        self._on_progress: Optional[Callable[[ProgressInfo], None]] = None

    def on_stage(self, callback: Callable[[str, Any], None]) -> None:
        self._on_stage = callback

    def on_progress(self, callback: Callable[[ProgressInfo], None]) -> None:
        self._on_progress = callback

    def _stage(self, name: str, data: Any = None) -> None:
        if self._on_stage:
            self._on_stage(name, data)

    def import_file(self, filepath: str, origin: str = "document_import") -> PipelineResult:
        result = PipelineResult(document=os.path.basename(filepath))

        self._stage("Upload Document")

        parse_result = DocumentParserFactory.parse(filepath)
        if not parse_result.success:
            result.success = False
            result.error = parse_result.error or "Errore durante il parsing"
            return result

        result.format = parse_result.format
        return self._process_text(
            text=parse_result.text,
            origin=origin,
            document=os.path.basename(filepath),
            result=result,
        )

    def import_text(self, text: str, document_name: str = "text_input",
                    origin: str = "text_input") -> PipelineResult:
        result = PipelineResult(document=document_name, format="txt")
        return self._process_text(
            text=text,
            origin=origin,
            document=document_name,
            result=result,
        )

    def import_aec(self, filepath: str) -> PipelineResult:
        content = AECFormat.unpack(filepath)
        result = PipelineResult(
            document=content.manifest.package_name or os.path.basename(filepath),
            format="aec",
        )
        result.cognitive_events = content.events
        result.total_events = len(content.events)
        result.success = True
        return result

    def _process_text(self, text: str, origin: str, document: str,
                      result: PipelineResult) -> PipelineResult:
        if not text or not text.strip():
            result.success = False
            result.error = "Testo vuoto"
            return result

        self._stage("Document Parser", {"format": result.format, "size": len(text)})

        self._stage("Language Understanding")
        language_result: LanguageUnderstandingResult = self.language.process(text)

        self._stage("Concept Extraction")
        concept_result: ConceptExtractionResult = self.concept_extractor.extract(
            text, language_result.sentences,
        )

        self._stage("Knowledge Graph Builder")
        graph_result = self.graph_builder.build(
            concept_result.concepts, concept_result.relations,
        )

        self._stage("Cognitive Event Generator")
        generation_result = self.event_generator.generate(
            text, origin, document,
            language_result, concept_result, graph_result,
        )

        all_events = generation_result.events

        self._stage("Ethical Evaluation")
        if self.config.enable_ethics:
            ethical_result = self.ethics.evaluate_events(all_events, concept_result.domain)
            all_events = self.ethics.filter_events(all_events, ethical_result)
            result.approved_events = ethical_result.approved_count
            result.blocked_events = ethical_result.blocked_count
        else:
            result.approved_events = len(all_events)

        self._stage("Contradiction Detection")
        contradiction_result = self.contradiction.check_relations(
            concept_result.relations,
            self.existing_knowledge.get("concepts", {}),
            self.event_generator,
            origin,
        )
        all_events.extend(contradiction_result.contradictions)
        result.contradiction_count = contradiction_result.count

        self._stage("Memory Update")
        memory_result = self.memory_updater.update(
            all_events, self.existing_knowledge, self.event_generator,
        )
        result.memory_events = memory_result.events
        result.merged_count = memory_result.merged_count

        final_events = all_events + memory_result.events

        self._stage("Inference Engine")
        if self.config.enable_inference:
            inference_result = self.inference.process(final_events, self.existing_knowledge)
            result.inference_events = inference_result.events
            result.deductions = inference_result.count
            final_events.extend(inference_result.events)
        else:
            result.deductions = 0

        self._stage("Metacognition")
        if self.config.enable_metacognition:
            meta_result = self.metacognition.evaluate(
                final_events,
                self.evolution.state.coherence,
            )
            result.metacognition_events = meta_result.events
            result.coherence = meta_result.coherence_score
            final_events.extend(meta_result.events)

        self._stage("Evolution Controller")
        if self.config.enable_evolution:
            evolution_result = self.evolution.process(
                final_events,
                new_concepts=len(concept_result.concepts),
                new_relations=len(concept_result.relations),
                merged_count=memory_result.merged_count,
                contradiction_count=contradiction_result.count,
            )
            result.evolution_events = evolution_result.events
            result.evolution = evolution_result.evolution
            final_events.extend(evolution_result.events)

        result.total_events = len(final_events)
        result.new_concepts = len(concept_result.concepts)
        result.new_relations = len(concept_result.relations)
        result.concepts = concept_result.concepts
        result.relations = concept_result.relations
        result.attributes = concept_result.attributes
        result.cognitive_events = final_events

        self._stage("Evolution Report")
        new_categories = self._count_new_categories(concept_result.concepts)
        result.report = self.report_generator.generate(
            document=document,
            evolution=self.evolution.state,
            new_concepts=result.new_concepts,
            new_relations=result.new_relations,
            new_categories=new_categories,
            contradictions=result.contradiction_count,
            merges=result.merged_count,
            fitness_delta=self.evolution.state.fitness - 0.5,
            coherence_delta=self.evolution.state.coherence - 1.0,
            curiosity_delta=self.evolution.state.curiosity - 0.5,
        )

        self._stage("Persistenza dello Stato Cognitivo")
        if self.config.enable_scheduler:
            self.scheduler.schedule(final_events)

        if self.config.enable_aec_export:
            self._stage("Export .aec")
            aec_content = AECFormat.create(
                events=final_events,
                ontology={"domain": concept_result.domain, "concepts": [c.to_dict() for c in concept_result.concepts]},
                graph=self.graph_builder.to_dict(graph_result) if hasattr(self.graph_builder, 'to_dict') else {},
                metadata={"language": language_result.language, "document": document},
                package_name=document.replace(".", "_"),
                language=language_result.language,
            )
            export_path = self.config.aec_export_path or f"{document}.aec"
            result.aec_path = AECFormat.pack(aec_content, export_path)

        result.success = True
        return result

    def _count_new_categories(self, concepts: list) -> int:
        domains = set()
        for c in concepts:
            if c.domain:
                domains.add(c.domain)
        return len(domains)

    def get_progress(self) -> ProgressInfo:
        return self.scheduler.get_progress()

    def get_evolution_state(self) -> EvolutionState:
        return self.evolution.state

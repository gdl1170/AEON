"""CognitiveResponseBuilder: orchestrates evidence → inference → narrative.

The top-level module that connects EvidenceGraph, InferenceEngine,
EvidenceSynthesizer, NarrativeBuilder, InferenceQualityScorer,
HypothesisEngine, CognitiveEvaluator, and KnowledgeEvolution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from .cognitive_evaluator import CognitiveEvaluator, MetacognitiveState
from .evidence_graph import EvidenceGraph, EvidenceGraphBuilder
from .evidence_ranking import EvidenceRankingResult, EvidenceRelevanceRankingLayer
from .evidence_synthesizer import EvidenceSynthesizer, SynthesizedEvidence
from .hypothesis_engine import Hypothesis, HypothesisEngine
from .inference_engine import Conflict, Inference, InferenceEngine
from .inference_quality import InferenceQualityScorer, QualityBreakdown
from .knowledge_evolution import KnowledgeEvolution
from .narrative_builder import NarrativeBuilder, NarrativeResult


@dataclass
class CognitiveSynthesis:
    narrative: str = ""
    confidence: float = 0.0
    certainty_distribution: Dict[str, int] = field(default_factory=dict)
    evidence_count: int = 0
    evidence_sources: List[str] = field(default_factory=list)
    primary_evidence: str = "none"
    inference_count: int = 0
    inference_depth: int = 0
    inference_types: List[str] = field(default_factory=list)
    neuron_agreement: float = 0.0
    neuron_count: int = 0
    majority_specialization: str = "unknown"
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    conflict_details: List[Dict] = field(default_factory=list)
    knowledge_gaps: List[str] = field(default_factory=list)
    uncertainty_level: str = "moderate"
    reasoning_steps: List[str] = field(default_factory=list)
    confidence_breakdown: Dict[str, float] = field(default_factory=dict)
    pipeline_summary: List[str] = field(default_factory=list)
    # New fields
    quality_score: Optional[Dict[str, Any]] = None
    hypotheses: List[Dict[str, Any]] = field(default_factory=list)
    metacognitive: Optional[Dict[str, Any]] = None
    evolution_summary: Optional[Dict[str, Any]] = None
    structured_narrative: Dict[str, Any] = field(default_factory=dict)
    relevance_ranking: Optional[Dict[str, Any]] = None
    inferences: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "narrative": self.narrative,
            "confidence": self.confidence,
            "certainty_distribution": self.certainty_distribution,
            "evidence_count": self.evidence_count,
            "evidence_sources": self.evidence_sources,
            "primary_evidence": self.primary_evidence,
            "inference_count": self.inference_count,
            "inference_depth": self.inference_depth,
            "inference_types": self.inference_types,
            "neuron_agreement": self.neuron_agreement,
            "neuron_count": self.neuron_count,
            "majority_specialization": self.majority_specialization,
            "conflicts_detected": self.conflicts_detected,
            "conflicts_resolved": self.conflicts_resolved,
            "conflict_details": self.conflict_details,
            "knowledge_gaps": self.knowledge_gaps,
            "uncertainty_level": self.uncertainty_level,
            "reasoning_steps": self.reasoning_steps,
            "confidence_breakdown": self.confidence_breakdown,
            "pipeline_summary": self.pipeline_summary,
            "quality_score": self.quality_score,
            "hypotheses": self.hypotheses,
            "metacognitive": self.metacognitive,
            "evolution_summary": self.evolution_summary,
            "structured_narrative": self.structured_narrative,
            "relevance_ranking": self.relevance_ranking,
            "inferences": self.inferences,
        }
        return d


class CognitiveResponseBuilder:
    """Orchestrates the full evidence → inference → narrative pipeline."""

    def __init__(self):
        self.graph_builder = EvidenceGraphBuilder()
        self.inference_engine = InferenceEngine()
        self.synthesizer = EvidenceSynthesizer()
        self.narrative_builder = NarrativeBuilder()
        self.quality_scorer = InferenceQualityScorer()
        self.hypothesis_engine = HypothesisEngine()
        self.cognitive_evaluator = CognitiveEvaluator()
        self.knowledge_evolution = KnowledgeEvolution()
        self.ranking = EvidenceRelevanceRankingLayer()

    def build(
        self,
        query: str,
        embedding: np.ndarray,
        memory_items: list,
        raw_answer: str = "",
        reasoning_output: Any = None,
        kg_result: Any = None,
        entities: Optional[List[str]] = None,
        concepts: Optional[List[str]] = None,
        consensus_result: Any = None,
        fused_knowledge: Any = None,
        confidence_breakdown: Any = None,
        response_mode_result: Any = None,
        causal_reasoning: Any = None,
        activated_neuron_ids: Optional[List[str]] = None,
        engine: Any = None,
        sufficiency: Any = None,
        language_analysis: Any = None,
    ) -> CognitiveSynthesis:

        # 1. Build Evidence Graph
        graph = self.graph_builder.build(
            query=query,
            embedding=embedding,
            memory_items=memory_items,
            fused_knowledge=fused_knowledge,
            reasoning_output=reasoning_output,
            kg_result=kg_result,
            entities=entities,
            concepts=concepts,
            consensus=consensus_result,
            activated_neuron_ids=activated_neuron_ids or [],
            engine=engine,
        )

        # 2. Classify certainty for each node
        for node in graph.nodes:
            node.certainty_label = InferenceEngine.classify_certainty(node, graph)

        # 2.5 Evidence Relevance Ranking Layer: filtro cognitivo tra
        # informazione recuperata e rappresentazione dello stato. Nessun
        # elemento diventa conclusione solo perché recuperato/primo/affidabile:
        # deve superare la soglia di pertinenza rispetto alla domanda. Gli
        # elementi irrilevanti vengono esclusi dal grafo (quindi da
        # sintesi, inferenze, conflitti e narrative).
        ranking_result = self.ranking.rank(
            query=query,
            query_embedding=embedding,
            items=graph.nodes,
            graph=graph,
            resolved_concepts=concepts,
        )
        relevant_ids = {s.item_id for s in ranking_result.scores if s.passed}
        if relevant_ids:
            graph.nodes = [n for n in graph.nodes if n.id in relevant_ids]
        else:
            graph.nodes = []
        retrieved_irrelevant = (
            ranking_result.items_retrieved > 0 and not ranking_result.selected
        )

        # 3. Apply knowledge evolution (decay old evidence)
        self.knowledge_evolution.apply_decay(graph, elapsed_seconds=3600)

        # 4. Run Inference Engine
        inferences, conflicts = self.inference_engine.run(graph, concepts)
        # KG relations are structured premises, not merely labels.  Preserve
        # proof-backed transitive conclusions in the response diagnostics.
        if isinstance(kg_result, dict):
            premises = []
            for relation in kg_result.get("relations", []):
                if not isinstance(relation, dict):
                    continue
                premises.append({
                    **relation,
                    "predicate": relation.get("predicate") or relation.get("relation_type"),
                })
            # No concept in the question, nothing to infer about: trying every
            # pair of the graph never ended.
            query_terms = {str(term).strip().casefold() for term in (concepts or []) if term}
            subjects = {
                str(r.get("subject")) for r in premises
                if r.get("subject") and str(r.get("subject")).strip().casefold() in query_terms
            }
            objects = {
                str(r.get("object")) for r in premises
                if r.get("object") and str(r.get("object")).strip().casefold() in query_terms
            }
            for predicate in {str(r.get("predicate")) for r in premises if r.get("predicate")}:
                for subject in subjects:
                    for object_ in objects:
                        if subject == object_:
                            continue
                        inferred = self.inference_engine.infer_transitive_relations(
                            premises, subject, predicate, object_, max_depth=5
                        )
                        if inferred and inferred.metadata.get("depth", 0) > 1:
                            inferences.append(inferred)
        resolved_conflicts = InferenceEngine.resolve_conflicts(conflicts)

        # 5. Generate hypotheses
        hypotheses = self.hypothesis_engine.generate(graph, activated_neuron_ids)

        # 6. Synthesize evidence
        synthesized = self.synthesizer.synthesize(graph, inferences, resolved_conflicts)

        # 7. Score inference quality
        neuron_agreement = 0.5
        if consensus_result:
            if hasattr(consensus_result, "agreement_score"):
                neuron_agreement = consensus_result.agreement_score
            elif isinstance(consensus_result, dict):
                neuron_agreement = consensus_result.get("agreement_score", 0.5)

        quality = self.quality_scorer.score_conclusion(
            graph=graph,
            inference_count=len(inferences),
            neuron_agreement=neuron_agreement,
            query_concepts=concepts,
            conflicts=conflicts,
        )

        # 8. Metacognitive evaluation
        overall_confidence = 0.5
        if confidence_breakdown is not None:
            if hasattr(confidence_breakdown, "overall"):
                overall_confidence = confidence_breakdown.overall
            elif isinstance(confidence_breakdown, dict):
                overall_confidence = confidence_breakdown.get("overall", 0.5)

        metacognitive = self.cognitive_evaluator.evaluate(
            graph=graph,
            inferences=inferences,
            conflicts=conflicts,
            final_confidence=overall_confidence,
            query_concepts=concepts,
            neuron_agreement=neuron_agreement,
        )

        # 9. Build narrative (new structured format)
        overall_doubt = 1.0 - overall_confidence
        narrative_result = self.narrative_builder.build(
            synthesis=synthesized,
            response_mode=response_mode_result,
            confidence=overall_confidence,
            doubt=overall_doubt,
            query=query,
            quality_breakdown=quality,
            metacognitive=metacognitive,
            hypotheses=hypotheses,
            evolution_summary=self.knowledge_evolution.get_evolution_summary(),
            retrieved_irrelevant=retrieved_irrelevant,
        )

        # 10. Compose CognitiveSynthesis
        synthesis = self._compose_synthesis(
            narrative_result=narrative_result,
            synthesized=synthesized,
            inferences=inferences,
            conflicts=conflicts,
            resolved_conflicts=resolved_conflicts,
            graph=graph,
            consensus_result=consensus_result,
            confidence_breakdown=confidence_breakdown,
            response_mode_result=response_mode_result,
            sufficiency=sufficiency,
            raw_answer=raw_answer,
            quality=quality,
            hypotheses=hypotheses,
            metacognitive=metacognitive,
            ranking_result=ranking_result,
        )

        return synthesis

    def _compose_synthesis(
        self,
        narrative_result: NarrativeResult,
        synthesized: SynthesizedEvidence,
        inferences: List[Inference],
        conflicts: List[Conflict],
        resolved_conflicts: List[Conflict],
        graph: EvidenceGraph,
        consensus_result: Any,
        confidence_breakdown: Any,
        response_mode_result: Any,
        sufficiency: Any,
        raw_answer: str,
        quality: QualityBreakdown,
        hypotheses: List[Hypothesis],
        metacognitive: MetacognitiveState,
        ranking_result: EvidenceRankingResult,
    ) -> CognitiveSynthesis:

        overall_confidence = 0.5
        if confidence_breakdown is not None:
            if hasattr(confidence_breakdown, "overall"):
                overall_confidence = confidence_breakdown.overall
            elif isinstance(confidence_breakdown, dict):
                overall_confidence = confidence_breakdown.get("overall", 0.5)

        sources = list(dict.fromkeys(n.source_type for n in graph.nodes))
        primary_source = "none"
        if sources:
            source_counts = {}
            for n in graph.nodes:
                source_counts[n.source_type] = source_counts.get(n.source_type, 0) + 1
            if source_counts:
                primary_source = max(source_counts, key=source_counts.get)

        neuron_agreement = 0.0
        neuron_count = 0
        majority_spec = "unknown"
        if consensus_result:
            if hasattr(consensus_result, "agreement_score"):
                neuron_agreement = consensus_result.agreement_score
            elif isinstance(consensus_result, dict):
                neuron_agreement = consensus_result.get("agreement_score", 0.0)
            if hasattr(consensus_result, "total_neurons"):
                neuron_count = consensus_result.total_neurons
            elif isinstance(consensus_result, dict):
                neuron_count = consensus_result.get("total_neurons", 0)
            if hasattr(consensus_result, "majority_specialization"):
                majority_spec = consensus_result.majority_specialization
            elif isinstance(consensus_result, dict):
                majority_spec = consensus_result.get("majority_specialization", "unknown")

        conflicts_resolved = sum(1 for c in resolved_conflicts if c.resolution != "unresolved")
        gaps = synthesized.knowledge_gaps[:]
        if sufficiency:
            if hasattr(sufficiency, "get"):
                gaps.extend(sufficiency.get("missing_information", []))
            elif hasattr(sufficiency, "missing_information"):
                gaps.extend(sufficiency.missing_information)
        gaps = list(dict.fromkeys(gaps))[:5]

        cb_dict = {}
        if confidence_breakdown:
            if hasattr(confidence_breakdown, "to_dict"):
                cb_dict = confidence_breakdown.to_dict()
            elif isinstance(confidence_breakdown, dict):
                cb_dict = confidence_breakdown

        reasoning_steps = self._compose_reasoning_steps(graph, inferences, synthesized)
        pipeline_summary = self._compose_pipeline_summary(graph, inferences, conflicts)
        uncertainty_level = self._compute_uncertainty_level(overall_confidence, len(conflicts), gaps)

        return CognitiveSynthesis(
            narrative=narrative_result.narrative,
            confidence=overall_confidence,
            certainty_distribution=narrative_result.certainty_distribution,
            evidence_count=synthesized.total_evidence,
            evidence_sources=sources,
            primary_evidence=primary_source,
            inference_count=len(inferences),
            inference_depth=max((i.strength for i in inferences), default=0),
            inference_types=list(dict.fromkeys(i.type for i in inferences)),
            neuron_agreement=neuron_agreement,
            neuron_count=neuron_count,
            majority_specialization=majority_spec,
            conflicts_detected=len(conflicts),
            conflicts_resolved=conflicts_resolved,
            conflict_details=[
                {
                    "resolution": c.resolution,
                    "explanation": c.explanation,
                }
                for c in resolved_conflicts
            ],
            knowledge_gaps=gaps,
            uncertainty_level=uncertainty_level,
            reasoning_steps=reasoning_steps,
            confidence_breakdown=cb_dict,
            pipeline_summary=pipeline_summary,
            quality_score=quality.to_dict(),
            hypotheses=[{"statement": h.statement, "confidence": h.confidence, "level": h.certainty_level} for h in hypotheses],
            metacognitive=metacognitive.to_dict(),
            evolution_summary=self.knowledge_evolution.get_evolution_summary(),
            structured_narrative=narrative_result.structured,
            relevance_ranking=ranking_result.to_dict(),
            inferences=[
                {
                    "type": i.type,
                    "conclusion": i.conclusion,
                    "confidence": i.confidence,
                    "basis": i.basis,
                    "strength": i.strength,
                    "metadata": i.metadata,
                }
                for i in inferences
            ],
        )

    @staticmethod
    def _compose_reasoning_steps(
        graph: EvidenceGraph,
        inferences: List[Inference],
        synthesized: SynthesizedEvidence,
    ) -> List[str]:
        steps = []
        steps.append(f"Grafo delle evidenze: {len(graph.nodes)} nodi, {len(graph.edges)} connessioni")
        steps.append("Propagazione dell'attivazione: 3 round con convergenza")
        steps.append(f"Infereze generate: {len(inferences)}")
        for inf in inferences[:3]:
            steps.append(f"  - {inf.type}: {inf.conclusion[:80]}")
        steps.append(f"Conflitti: {synthesized.total_evidence} evidenze, {len(synthesized.conflicts)} conflitti")
        return steps

    @staticmethod
    def _compose_pipeline_summary(
        graph: EvidenceGraph,
        inferences: List[Inference],
        conflicts: List[Conflict],
    ) -> List[str]:
        modules_used = []
        if graph.nodes:
            modules_used.append("EvidenceGraph")
        if inferences:
            modules_used.append("InferenceEngine")
        if conflicts:
            modules_used.append("ConflictResolver")
        modules_used.extend([
            "InferenceQualityScorer",
            "HypothesisEngine",
            "CognitiveEvaluator",
            "KnowledgeEvolution",
            "NarrativeBuilder",
        ])
        return modules_used

    @staticmethod
    def _compute_uncertainty_level(confidence: float, conflict_count: int, gaps: List[str]) -> str:
        if confidence >= 0.7 and conflict_count == 0 and not gaps:
            return "low"
        elif confidence >= 0.4 and conflict_count <= 1:
            return "moderate"
        else:
            return "high"

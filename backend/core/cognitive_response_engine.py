"""Cognitive Response Engine — builds full cognitive response objects from AEON state."""

import hashlib
import time
from typing import Any, Dict, List, Optional

from models.state import (
    CognitiveResponse,
    CognitiveVersion,
    CognitiveEvidenceReport,
    CognitiveKnowledgeState,
    KnowledgeState,
    SourceInfo,
    EvidenceDetail,
    ReasoningStep,
    KnowledgeUsed,
    KnowledgeProduced,
    KnowledgeEvolution,
    ContradictionEntry,
)


class CognitiveResponseEngine:
    """Builds a complete CognitiveResponse from the live AEON state after each ask."""

    def __init__(self):
        self._responses: Dict[str, CognitiveResponse] = {}

    def build(
        self,
        question: str,
        answer: str,
        confidence: float,
        doubt: float,
        structured,
        evaluator_output,
        engine_state: dict,
        memory_state: dict,
        ontology_state: dict,
        identity_state: dict,
        progression,
        autonomy,
        reasoning_output,
        simulation_result,
        curiosity_questions: list,
        neuron_count: int,
        connection_count: int,
        concept_count: int,
        relation_count: int,
        reflection_result: Optional[dict] = None,
    ) -> CognitiveResponse:
        response_id = hashlib.md5(f"{question}{time.time()}".encode()).hexdigest()[:12]

        conf_level = self._confidence_level(confidence)
        exec_summary = self._build_executive_summary(answer, confidence, doubt, structured)

        knowledge_state = self._build_knowledge_state(confidence, doubt, structured)

        sources = self._build_sources(structured)

        evidence_details = self._build_evidence_details(structured)

        reasoning_steps = self._build_reasoning_steps(reasoning_output)

        knowledge_used = KnowledgeUsed(
            num_concepts=concept_count,
            num_relations=relation_count,
            num_sources=len(structured.evidence) if structured else 0,
            num_documents=0,
            num_inferences=len(reasoning_steps),
        )

        knowledge_produced = KnowledgeProduced(
            memory_updated=bool(evaluator_output and evaluator_output.doubt > 0.3),
        )

        knowledge_evolution = KnowledgeEvolution(
            memory_changed=True,
            ontology_changed=False,
            world_model_changed=True,
            capabilities_changed=False,
            identity_changed=bool(identity_state and identity_state.get("stability", 1.0) < 0.99),
            before=f"neurons={neuron_count}, conns={connection_count}",
            after=f"neurons={engine_state.get('neuron_count', neuron_count)}, conns={engine_state.get('connection_count', connection_count)}",
        )

        missing = self._build_missing_information(structured, curiosity_questions)

        contradictions = self._build_contradictions(structured)

        cognitive_version = CognitiveVersion(
            state_id=f"S({engine_state.get('total_questions', 0)})",
            knowledge_version=f"K({concept_count})",
            ontology_version=f"O({ontology_state.get('version', 0)})",
            memory_version=f"M({memory_state.get('item_count', 0)})",
            timestamp=time.time(),
        )

        cer = self._build_cer(confidence, structured, reasoning_steps, concept_count, relation_count, doubt)

        # Enhanced fields from reflection
        k_status = "validated" if confidence >= 0.7 else ("hypothesis" if confidence >= 0.4 else "observation")
        if reflection_result:
            k_status = reflection_result.get("knowledge_state", k_status)
            if reflection_result.get("warnings"):
                k_status = "hypothesis" if k_status == "validated" else k_status

        source_trace = [s.name for s in sources] if sources else []
        reasoning_path = [f"{s.rule}: {s.inference}" for s in reasoning_steps] if reasoning_steps else []

        related_concepts = []
        if structured:
            related_concepts = [ev.source_name for ev in structured.evidence[:5] if ev.source_name]

        memory_impact = "knowledge_already_consolidated"
        if knowledge_produced and knowledge_produced.memory_updated:
            memory_impact = "memory_updated"
        if knowledge_produced and (knowledge_produced.new_concepts > 0 or knowledge_produced.new_entities > 0):
            memory_impact = "new_knowledge_created"

        cr = CognitiveResponse(
            response_id=response_id,
            question=question,
            answer=answer,
            executive_summary=exec_summary,
            confidence_score=round(confidence, 4),
            confidence_level=conf_level,
            confidence_motivation=self._confidence_motivation(confidence, doubt, structured),
            knowledge_state=knowledge_state,
            sources=sources,
            evidence_details=evidence_details,
            reasoning_steps=reasoning_steps,
            knowledge_used=knowledge_used,
            knowledge_produced=knowledge_produced,
            knowledge_evolution=knowledge_evolution,
            missing_information=missing,
            contradictions=contradictions,
            cognitive_version=cognitive_version,
            cer=cer,
            timestamp=time.time(),
            # Enhanced fields
            knowledge_status=k_status,
            source_trace=source_trace,
            reasoning_path=reasoning_path,
            uncertainties=missing[:3] if missing else [],
            related_concepts=related_concepts,
            memory_impact=memory_impact,
        )

        self._responses[response_id] = cr
        return cr

    def get_response(self, response_id: str) -> Optional[CognitiveResponse]:
        return self._responses.get(response_id)

    def get_all_response_ids(self) -> List[str]:
        return list(self._responses.keys())

    def get_recent(self, n: int = 10) -> List[CognitiveResponse]:
        return list(self._responses.values())[-n:]

    # ── internal builders ──

    def _confidence_level(self, confidence: float) -> str:
        if confidence >= 0.9: return "\u2605\u2605\u2605\u2605\u2605 Molto alta"
        if confidence >= 0.75: return "\u2605\u2605\u2605\u2605 Alta"
        if confidence >= 0.5: return "\u2605\u2605\u2605 Media"
        if confidence >= 0.25: return "\u2605\u2605 Bassa"
        return "\u2605 Molto bassa"

    def _confidence_motivation(self, confidence: float, doubt: float, structured) -> str:
        parts = []
        if structured and len(structured.evidence) >= 3:
            parts.append("numerose fonti concordanti")
        elif structured and len(structured.evidence) == 1:
            parts.append("una sola fonte disponibile")
        if doubt > 0.4:
            parts.append("presenza di informazioni contrastanti")
        if structured and structured.knowledge_gaps:
            parts.append("ipotesi non ancora confermate")
        return "; ".join(parts) if parts else "confidenza basata sulla consistenza interna"

    def _build_executive_summary(self, answer: str, confidence: float, doubt: float, structured) -> str:
        short = answer[:200].strip()
        if structured and structured.doubt_reasons:
            limitations = "; ".join(structured.doubt_reasons[:2])
            return f"{short}... | Confidenza: {confidence:.0%} | Limitazioni: {limitations}"
        return f"{short}... | Confidenza: {confidence:.0%}"

    def _build_knowledge_state(self, confidence: float, doubt: float, structured) -> KnowledgeState:
        if structured and structured.knowledge_gaps:
            return KnowledgeState("incomplete", "Informazione incompleta", "Mancano dati per una conclusione definitiva")
        if doubt > 0.5:
            return KnowledgeState("hypothesis", "Ipotesi", "Non ancora confermata")
        if confidence > 0.8:
            return KnowledgeState("confirmed", "Confermata", "Conoscenza verificata")
        return KnowledgeState("evolving", "In evoluzione", "La conoscenza si sta consolidando")

    def _build_sources(self, structured) -> List[SourceInfo]:
        sources = []
        if not structured:
            return sources
        for ev in structured.evidence:
            sources.append(SourceInfo(
                name=ev.source_name or ev.source_type,
                source_type=ev.source_type,
                reliability=round(ev.confidence, 3),
                relevance=round(ev.confidence, 3),
                excerpt=ev.content[:200],
                selection_reason=ev.reason,
            ))
        return sources

    def _build_evidence_details(self, structured) -> List[EvidenceDetail]:
        details = []
        if not structured:
            return details
        for ev in structured.evidence:
            details.append(EvidenceDetail(
                origin=ev.source_type,
                concepts=[],
                weight=round(ev.confidence, 3),
                reliability=round(ev.confidence, 3),
                source=ev.source_name,
            ))
        return details

    def _build_reasoning_steps(self, reasoning_output) -> List[ReasoningStep]:
        if not reasoning_output:
            return []
        steps = [
            ReasoningStep(step=1, rule="comprensione", input="domanda", inference="analisi semantica", confidence=0.8),
        ]
        if hasattr(reasoning_output, 'conclusion') and reasoning_output.conclusion:
            steps.append(ReasoningStep(
                step=2, rule="inferenza",
                input=getattr(reasoning_output, 'rule_used', 'default'),
                inference=str(reasoning_output.conclusion)[:200],
                confidence=getattr(reasoning_output, 'confidence', 0.5),
            ))
        return steps

    def _build_missing_information(self, structured, curiosity_questions: list) -> List[str]:
        missing = []
        if structured and structured.knowledge_gaps:
            missing.extend(structured.knowledge_gaps[:5])
        if curiosity_questions:
            missing.extend([f"possibile approfondimento: {q[:100]}" for q in curiosity_questions[:3]])
        return missing

    def _build_contradictions(self, structured) -> List[ContradictionEntry]:
        if not structured:
            return []
        entries = []
        for reason in structured.doubt_reasons or []:
            if "contradd" in reason.lower() or "conflict" in reason.lower():
                entries.append(ContradictionEntry(
                    statement_a=reason,
                    severity="medium",
                    detected_at=time.time(),
                ))
        return entries

    def _build_cer(self, confidence: float, structured, reasoning_steps: list,
                   concept_count: int, relation_count: int, doubt: float) -> CognitiveEvidenceReport:
        if confidence >= 0.9: reliability = "Molto alta"
        elif confidence >= 0.75: reliability = "Alta"
        elif confidence >= 0.5: reliability = "Media"
        elif confidence >= 0.25: reliability = "Bassa"
        else: reliability = "Molto bassa"

        return CognitiveEvidenceReport(
            reliability=reliability,
            num_sources=len(structured.evidence) if structured else 0,
            num_evidence=len(structured.evidence) if structured else 0,
            num_concepts=concept_count,
            num_relations=relation_count,
            num_inferences=len(reasoning_steps),
            quality=round(confidence * (1 - doubt), 4),
            coverage=round(1.0 - (len(structured.knowledge_gaps) * 0.1 if structured else 0), 4),
            uncertainty_areas=structured.doubt_reasons if structured else [],
        )

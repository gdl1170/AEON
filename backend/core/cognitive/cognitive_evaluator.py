"""CognitiveEvaluator: metacognitive self-evaluation layer.

Answers:
- Why this conclusion?
- Which evidence supports it?
- What alternatives exist?
- What's missing to increase confidence?
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .evidence_graph import EvidenceGraph, EvidenceNode, CertaintyLevel
from .inference_engine import Inference, Conflict
from .inference_quality import InferenceQualityScorer, QualityBreakdown


@dataclass
class EvaluationQuestion:
    question: str
    answer: str
    supporting_ids: List[str] = field(default_factory=list)


@dataclass
class MetacognitiveState:
    quality_score: QualityBreakdown
    questions: List[EvaluationQuestion]
    missing_evidence: List[str]
    recommended_actions: List[str]
    confidence_delta: float
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "quality": self.quality_score.to_dict(),
            "questions": [{"question": q.question, "answer": q.answer} for q in self.questions],
            "missing_evidence": self.missing_evidence,
            "recommended_actions": self.recommended_actions,
            "confidence_delta": round(self.confidence_delta, 4),
            "summary": self.summary,
        }


class CognitiveEvaluator:
    """Self-evaluates the quality of a cognitive synthesis."""

    def evaluate(
        self,
        graph: EvidenceGraph,
        inferences: List[Inference],
        conflicts: List[Conflict],
        final_confidence: float,
        query_concepts: Optional[List[str]] = None,
        neuron_agreement: float = 0.5,
    ) -> MetacognitiveState:
        scorer = InferenceQualityScorer()

        quality = scorer.score_conclusion(
            graph=graph,
            inference_count=len(inferences),
            neuron_agreement=neuron_agreement,
            query_concepts=query_concepts,
            conflicts=conflicts,
        )

        questions = self._build_questions(graph, inferences, conflicts, final_confidence, quality)
        missing = self._identify_missing(graph, query_concepts, final_confidence)
        actions = self._recommend_actions(quality, conflicts, missing, final_confidence)
        delta = self._compute_confidence_delta(quality, missing, conflicts)
        summary = self._build_summary(quality, len(inferences), len(conflicts), final_confidence, delta)

        return MetacognitiveState(
            quality_score=quality,
            questions=questions,
            missing_evidence=missing,
            recommended_actions=actions,
            confidence_delta=delta,
            summary=summary,
        )

    def _build_questions(
        self,
        graph: EvidenceGraph,
        inferences: List[Inference],
        conflicts: List[Conflict],
        confidence: float,
        quality: QualityBreakdown,
    ) -> List[EvaluationQuestion]:
        questions = []

        # Q1: Why this conclusion?
        support_evidence = [n for n in graph.nodes if n.certainty_label in (CertaintyLevel.CONFIRMED, CertaintyLevel.PROBABLE)]
        if support_evidence:
            reasons = [f"- {n.content[:80]} (fiducia: {n.confidence:.0%})" for n in support_evidence[:5]]
            questions.append(EvaluationQuestion(
                question="Perche questa conclusione?",
                answer="Le seguenti evidenze supportano la conclusione:\n" + "\n".join(reasons),
                supporting_ids=[n.id for n in support_evidence],
            ))
        else:
            questions.append(EvaluationQuestion(
                question="Perche questa conclusione?",
                answer="La conclusione si basa su evidenze indirette o con bassa fiducia.",
                supporting_ids=[],
            ))

        # Q2: Which evidence supports it?
        if inferences:
            inf_descs = [f"- {infr.conclusion[:80]} (confidenza: {infr.confidence:.0%})" for infr in inferences[:5]]
            all_basis = []
            for infr in inferences:
                all_basis.extend(infr.basis)
            questions.append(EvaluationQuestion(
                question="Quali evidenze supportano la risposta?",
                answer="Inferenze logiche generate:\n" + "\n".join(inf_descs),
                supporting_ids=all_basis[:10],
            ))

        # Q3: What alternatives exist?
        if conflicts:
            alt_descs = [f"- {c.claim_a[:40]} vs {c.claim_b[:40]} (risolto: {c.resolution})" for c in conflicts[:3]]
            questions.append(EvaluationQuestion(
                question="Quali alternative o conflitti esistono?",
                answer="Sono stati rilevati conflitti:\n" + "\n".join(alt_descs),
                supporting_ids=[],
            ))
        else:
            questions.append(EvaluationQuestion(
                question="Quali alternative o conflitti esistono?",
                answer="Nessun conflitto rilevato tra le evidenze disponibili.",
                supporting_ids=[],
            ))

        # Q4: What's missing?
        if quality.overall < 0.6:
            questions.append(EvaluationQuestion(
                question="Cosa manca per aumentare la confidence?",
                answer=self._missing_explanation(quality, graph),
                supporting_ids=[],
            ))

        return questions

    @staticmethod
    def _missing_explanation(quality: QualityBreakdown, graph: EvidenceGraph) -> str:
        gaps = []
        if quality.evidence_count_score < 0.4:
            gaps.append("Mancano evidenze dirette. Caricare documenti o effettuare ricerche aggiuntive.")
        if quality.source_independence_score < 0.4:
            gaps.append("Le fonti non sono sufficientemente indipendenti. Cercare prospettive diverse.")
        if quality.neuron_agreement_score < 0.4:
            gaps.append("I neuroni non convergono. La conoscenza potrebbe essere contraddittoria.")
        if quality.concept_coverage_score < 0.4:
            gaps.append("La copertura dei concetti e bassa. Specificare meglio la domanda.")
        if not gaps:
            gaps.append("La qualita e accettabile, ma ulteriori evidenze possono migliorare la precisione.")
        return " ".join(gaps)

    def _identify_missing(
        self,
        graph: EvidenceGraph,
        query_concepts: Optional[List[str]],
        confidence: float,
    ) -> List[str]:
        missing = []
        all_concepts = set()
        for n in graph.nodes:
            all_concepts.update(c.lower() for c in n.concepts)

        if query_concepts:
            for c in query_concepts:
                if c.lower() not in all_concepts:
                    missing.append(f"Nessuna evidenza per il concetto '{c}'")

        if len(graph.nodes) < 3:
            missing.append("Poche evidenze disponibili (meno di 3 fonti)")
        if confidence < 0.4:
            missing.append("Confidenza complessiva bassa - servono fonti aggiuntive")
        return missing

    def _recommend_actions(
        self,
        quality: QualityBreakdown,
        conflicts: List[Conflict],
        missing: List[str],
        confidence: float,
    ) -> List[str]:
        actions = []
        if quality.evidence_count_score < 0.4:
            actions.append("Caricare documenti sull'argomento")
        if quality.source_independence_score < 0.3:
            actions.append("Aggiungere fonti indipendenti")
        if conflicts:
            actions.append("Risolvere i conflitti tra fonti contraddittorie")
        if confidence < 0.3:
            actions.append("Espandere la ricerca con termini piu specifici")
        if not actions:
            actions.append("Mantenere lo stato attuale - qualita sufficiente")
        return actions

    @staticmethod
    def _compute_confidence_delta(
        quality: QualityBreakdown,
        missing: List[str],
        conflicts: List[Conflict],
    ) -> float:
        potential = 0.0
        if quality.evidence_count_score < 0.5:
            potential += 0.15
        if quality.source_independence_score < 0.5:
            potential += 0.12
        if quality.neuron_agreement_score < 0.5:
            potential += 0.10
        if conflicts:
            potential += len(conflicts) * 0.05
        if len(missing) > 2:
            potential += 0.08
        return min(0.4, potential)

    @staticmethod
    def _build_summary(
        quality: QualityBreakdown,
        inference_count: int,
        conflict_count: int,
        confidence: float,
        delta: float,
    ) -> str:
        level = "alta" if quality.overall >= 0.7 else "media" if quality.overall >= 0.4 else "bassa"
        parts = [
            f"Qualita complessiva: {level} ({quality.overall:.0%})",
            f"Inferenze generate: {inference_count}",
        ]
        if conflict_count > 0:
            parts.append(f"Conflitti rilevati: {conflict_count}")
        if delta > 0.05:
            parts.append(f"Potenziale di miglioramento: +{delta:.0%}")
        return ". ".join(parts) + "."

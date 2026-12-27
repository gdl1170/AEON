from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.error_handling import log_silent_error
from core.evolutionary_memory import KnowledgeItem

log = logging.getLogger("aeon")


@dataclass
class CognitiveProcessingResult:
    answer: str
    confidence: float
    doubt: float
    activated_concepts: List[str]
    cognitive_process: str
    knowledge_state: str
    reasoning_trace: Optional[Any] = None
    simulation_trace: Optional[Any] = None
    sources: List[str] = field(default_factory=list)
    premises: List[str] = field(default_factory=list)
    inference_steps: List[str] = field(default_factory=list)


def _extract_key_concepts(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z]\w{2,}", text.lower())
    stopwords = {
        "che", "con", "per", "una", "uno", "della", "delle", "degli", "nella",
        "negli", "sulla", "sulle", "dagli", "dalle", "nello", "sullo",
        "quale", "quali", "come", "cosa", "quando", "dove", "perché",
        "quanto", "quanti", "questa", "questo", "queste", "questi",
        "quella", "quelle", "quelli", "molto", "maggior", "minore",
        "sono", "era", "stato", "stata", "stati", "state", "essere",
        "avere", "può", "posso", "possono", "deve", "dovrebbe", "viene",
        "vengono", "fatto", "fare", "detto", "detta", "detto",
        "parte", "modo", "tempo", "caso", "cosa", "ogni", "altra",
        "altri", "altro", "stessa", "stesso", "stesse", "stessi",
        "primo", "prima", "vero", "vero", "falsa", "falso",
        "senza", "anche", "solo", "sempre", "mai", "già", "più",
        "poi", "dopo", "prima", "ancora", "mentre", "oppure",
    }
    return list(dict.fromkeys(t for t in tokens if t not in stopwords))


def _compute_knowledge_state(
    reasoning_confidence: float,
    has_inferences: bool,
    memory_confidence: float,
    contradiction_detected: bool,
) -> str:
    if contradiction_detected:
        return "Contradicted"
    if reasoning_confidence > 0.7 and has_inferences:
        return "Known"
    if reasoning_confidence > 0.4 or memory_confidence > 0.5:
        return "Hypothesis"
    return "Unknown"


class CognitiveOrchestratorV2:
    def __init__(
        self,
        engine,
        memory,
        ontology,
        knowledge_graph,
        reasoning_engine,
        reasoning_module,
        simulation_module,
        simulation_engine,
        language_cognition,
        semantic_graph,
        creativity=None,
    ):
        self._engine = engine
        self._memory = memory
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph
        self._reasoning_engine = reasoning_engine
        self._reasoning_module = reasoning_module
        self._simulation_module = simulation_module
        self._simulation_engine = simulation_engine
        self._language_cognition = language_cognition
        self._semantic_graph = semantic_graph
        self._creativity = creativity

    def process(
        self,
        question: str,
        embedding: np.ndarray,
        question_type: str,
        memory_items: List[KnowledgeItem],
        neural_answer: str,
        neural_confidence: float,
        neural_doubt: float,
        num_activated: int,
    ) -> CognitiveProcessingResult:
        concepts = _extract_key_concepts(question)
        activated_concepts: List[str] = []
        concept_scores: Dict[str, float] = {}

        for c in concepts:
            node = self._ontology.find_node(c) if self._ontology else None
            if node:
                label = f"{node.name} ({node.node_type})"
                activated_concepts.append(label)
                concept_scores[c] = node.confidence
            else:
                concept_scores[c] = 0.15

        _ontology_context = None
        if activated_concepts and self._ontology:
            for c in concepts:
                node = self._ontology.find_node(c)
                if node:
                    rels = self._ontology.get_relations(node.id)
                    if rels:
                        _ontology_context = node
                        break

        concept_relevance = float(np.mean(list(concept_scores.values()))) if concept_scores else 0.0

        intent = self._resolve_intent(question, question_type, concepts)

        # ── Module Selection & Execution ──
        answer = neural_answer
        confidence = neural_confidence
        doubt = neural_doubt
        reasoning_trace = None
        simulation_trace = None
        cognitive_process = "language"
        premises: List[str] = []
        inference_steps: List[str] = []

        if intent == "reasoning" and self._reasoning_engine:
            trace = self._reasoning_engine.reason(
                query=question,
                context={"question_type": question_type, "concepts": concepts},
                ontology=self._ontology,
                knowledge_graph=self._knowledge_graph,
                procedural_memory=self._memory,
            )
            reasoning_trace = trace
            if trace and trace.inferences:
                cognitive_process = "reasoning"
                inf_texts = []
                for inf in trace.inferences[:5]:
                    step = f"{inf.reasoning_type}: {inf.conclusion}"
                    inf_texts.append(step)
                    premises.extend(inf.premises)
                inference_steps = inf_texts

                if trace.final_conclusion:
                    answer = trace.final_conclusion
                    confidence = trace.overall_confidence
                else:
                    combined = self._build_reasoning_answer(trace, question)
                    if combined:
                        answer = combined
                        confidence = trace.overall_confidence

        elif intent == "reasoning" and self._reasoning_module:
            cognitive_process = "reasoning"
            try:
                ro = self._reasoning_module.deduce(
                    premises=[m.content for m in memory_items[:3] if len(m.content) > 10] or [question],
                    query=question,
                )
                if ro and ro.conclusion and ro.confidence > 0.3:
                    answer = ro.conclusion
                    confidence = ro.confidence
                    premises = ro.premises
                    inference_steps = [f"deduction: {ro.conclusion}"]
            except Exception as exc:
                log_silent_error("cognitive_orchestrator_v2", "internal", exc=exc)

        elif intent == "simulation" and self._simulation_module:
            cognitive_process = "simulation"
            try:
                sr = self._simulation_module.simulate(question)
                if sr and sr.predicted_outcome and sr.confidence > 0.3:
                    answer = sr.predicted_outcome
                    confidence = sr.confidence
                    simulation_trace = sr
            except Exception as exc:
                log_silent_error("cognitive_orchestrator_v2", "internal", exc=exc)

        elif intent == "exploration" and self._creativity:
            cognitive_process = "creativity"
            try:
                cr = self._creativity.generate(question)
                if cr:
                    answer = cr
            except Exception as exc:
                log_silent_error("cognitive_orchestrator_v2", "internal", exc=exc)

        elif intent in ("knowledge", "information") and reasoning_trace is None:
            cognitive_process = "language"

        # ── Enhanced Confidence ──
        reasoning_validity = 1.0
        if reasoning_trace and reasoning_trace.inferences:
            reasoning_validity = reasoning_trace.overall_confidence

        source_reliability = 0.5
        if memory_items:
            source_reliability = float(np.mean([m.confidence for m in memory_items[:5]]))

        _memory_relevance = 0.5
        if memory_items:
            sims = []
            for m in memory_items[:5]:
                s = float(np.dot(embedding, m.embedding) / (
                    np.linalg.norm(embedding) * np.linalg.norm(m.embedding) + 1e-8
                ))
                sims.append(s)
            if sims:
                _memory_relevance = float(np.mean(sims))

        confidence = (
            neural_confidence * max(0.2, concept_relevance) *
            reasoning_validity * source_reliability
        )
        confidence = float(np.clip(confidence, 0.01, 0.99))
        doubt = float(np.clip(1.0 - confidence, 0.01, 0.99))

        contradiction_detected = self._detect_contradiction(memory_items)
        knowledge_state = _compute_knowledge_state(
            reasoning_confidence=confidence,
            has_inferences=bool(reasoning_trace and reasoning_trace.inferences),
            memory_confidence=source_reliability,
            contradiction_detected=contradiction_detected,
        )

        sources = list(dict.fromkeys(
            m.source for m in memory_items[:8] if m.source
        ))

        return CognitiveProcessingResult(
            answer=answer,
            confidence=confidence,
            doubt=doubt,
            activated_concepts=activated_concepts,
            cognitive_process=cognitive_process,
            knowledge_state=knowledge_state,
            reasoning_trace=reasoning_trace,
            simulation_trace=simulation_trace,
            sources=sources,
            premises=premises,
            inference_steps=inference_steps,
        )

    def _resolve_intent(self, question: str, question_type: str, concepts: List[str]) -> str:
        intent_map = {
            "reasoning": "reasoning",
            "knowledge": "knowledge",
            "creativity": "exploration",
        }
        base = intent_map.get(question_type, "knowledge")

        reasoning_keywords = {
            "deriva", "inferenza", "deduzione", "conclusione", "premessa",
            "logica", "ragionamento", "conseguenza", "implica",
            "se", "allora", "perché", "causa", "effetto",
            "validità", "verità", "falso", "vero", "dimostra",
        }
        lang = question.lower()
        if base != "reasoning":
            if any(kw in lang for kw in reasoning_keywords):
                return "reasoning"

        if base == "reasoning":
            return "reasoning"

        simulation_words = {"simula", "prevedi", "ipotizza", "cosa succederebbe", "scenario"}
        if any(kw in lang for kw in simulation_words):
            return "simulation"

        return base

    def _build_reasoning_answer(self, trace, question: str) -> Optional[str]:
        if not trace or not trace.inferences:
            return None
        parts = []
        for inf in trace.inferences[:5]:
            parts.append(f"- {inf.conclusion} ({inf.justification_level}, conf: {inf.confidence:.2f})")
        if parts:
            return "\n".join(parts)
        return trace.final_conclusion

    def _detect_contradiction(self, memory_items: List[KnowledgeItem]) -> bool:
        if len(memory_items) < 2:
            return False
        texts = [m.content.lower() for m in memory_items[:6]]
        contradiction_pairs = [
            ("vero", "falso"),
            ("sì", "no"),
            ("positivo", "negativo"),
            ("aumenta", "diminuisce"),
            ("vero", "non vero"),
        ]
        for a, b in contradiction_pairs:
            found_a = any(a in t for t in texts)
            found_b = any(b in t for t in texts)
            if found_a and found_b:
                return True
        return False

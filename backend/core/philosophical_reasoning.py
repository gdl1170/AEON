from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List

import numpy as np

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.philosophical_reasoning")


class EpistemicState(str, Enum):
    SUPPORTED = "supported"
    PLAUSIBLE = "plausible"
    UNCERTAIN = "uncertain"
    CONTESTED = "contested"
    SPECULATIVE = "speculative"
    UNDECIDABLE = "undecidable"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


@dataclass
class PhilosophicalArgument:
    id: str
    claim: str
    premises: List[str]
    evidence: List[str]
    conclusion: str
    epistemic_state: str
    confidence: float
    counterarguments: List[str]
    assumptions: List[str]
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id[:8],
            "claim": self.claim[:120],
            "premises": self.premises[:5],
            "evidence": self.evidence[:5],
            "conclusion": self.conclusion[:120],
            "epistemic_state": self.epistemic_state,
            "confidence": round(self.confidence, 3),
            "counterarguments": self.counterarguments[:3],
            "assumptions": self.assumptions[:3],
        }


class PhilosophicalReasoning:
    def __init__(self, embed_fn=None, memory=None, reasoning_engine=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.memory = memory
        self.reasoning_engine = reasoning_engine
        self.arguments: List[PhilosophicalArgument] = []
        self.epistemic_index: Dict[str, str] = {}

    def analyze_question(self, question: str) -> Dict[str, Any]:
        q_emb = self.embed_fn(question)
        concepts = self._extract_concepts(question)
        assumptions = self._identify_assumptions(question, concepts)
        knowledge = self._retrieve_knowledge(concepts, q_emb)
        hypotheses = self._generate_hypotheses(question, concepts, knowledge)
        arguments = self._construct_arguments(question, concepts, knowledge, hypotheses)
        counterarguments = self._construct_counterarguments(arguments)
        epistemic_states = self._assign_epistemic_states(arguments, knowledge)

        result = {
            "question": question,
            "concepts": concepts,
            "assumptions": assumptions,
            "knowledge_used": knowledge[:5],
            "hypotheses": hypotheses[:3],
            "arguments": [a.to_dict() for a in arguments],
            "counterarguments": counterarguments[:3],
            "epistemic_states": epistemic_states,
            "overall_confidence": float(np.mean([a.confidence for a in arguments])) if arguments else 0.3,
            "undecidable": any(s == EpistemicState.UNDECIDABLE.value for s in epistemic_states.values()),
            "reasonable_doubt": any(s in (
                EpistemicState.UNCERTAIN.value,
                EpistemicState.CONTESTED.value,
                EpistemicState.SPECULATIVE.value,
                EpistemicState.INSUFFICIENT_EVIDENCE.value,
            ) for s in epistemic_states.values()),
        }
        for arg in arguments:
            self.arguments.append(arg)
            self.epistemic_index[arg.id] = arg.epistemic_state
        if len(self.arguments) > 200:
            self.arguments = self.arguments[-100:]
        return result

    def _extract_concepts(self, text: str) -> List[str]:
        words = [w.strip(".,!?;:") for w in text.lower().split() if len(w.strip(".,!?;:")) > 3]
        stop = {"cosa", "come", "quando", "perché", "perche", "quale", "quali", "chi", "dove",
                "what", "how", "when", "why", "which", "who", "where", "that", "this", "there"}
        return [w for w in words if w not in stop][:8]

    def _identify_assumptions(self, question: str, concepts: List[str]) -> List[str]:
        assumptions = []
        assumption_patterns = [
            "supponendo", "assuming", "se", "if", "ipoteticamente", "hypothetically",
            "in teoria", "in theory", "per definizione", "by definition",
        ]
        q_lower = question.lower()
        for pat in assumption_patterns:
            if pat in q_lower:
                assumptions.append(f"Assunzione implicita: '{pat}'")
        for concept in concepts[:3]:
            assumptions.append(f"Concetto accettato come dato: '{concept}'")
        return assumptions[:5]

    def _retrieve_knowledge(self, concepts: List[str], embedding: np.ndarray) -> List[str]:
        knowledge = []
        if self.memory is not None and hasattr(self.memory, "retrieve"):
            try:
                hits = self.memory.retrieve(embedding, top_k=5)
                for h in hits:
                    c = str(getattr(h, "content", "") or "").strip()
                    if c and len(c) > 5:
                        knowledge.append(c)
            except Exception:
                log_silent_error("philosophical_reasoning", "memory", exc=True)
        return knowledge

    def _generate_hypotheses(self, question: str, concepts: List[str], knowledge: List[str]) -> List[str]:
        hypotheses = []
        if not concepts:
            return hypotheses
        main_concept = concepts[0]
        templates = [
            f"Forse {main_concept} dipende da fattori non ancora considerati",
            f"È possibile che {main_concept} sia vero solo in contesti specifici",
            f"Potrebbe esistere una controevidenza a {main_concept} non ancora analizzata",
            "Forse la domanda presuppone un'antitesi che non è stata esplicitata",
        ]
        for t in templates[:3]:
            hypotheses.append(t)
        return hypotheses

    def _construct_arguments(self, question: str, concepts: List[str],
                             knowledge: List[str], hypotheses: List[str]) -> List[PhilosophicalArgument]:
        arguments = []
        if not concepts:
            return arguments
        claim = f"Analisi di: {question}"
        premises = [f"Concetto rilevante: {c}" for c in concepts[:3]]
        if knowledge:
            premises.append(f"Evidenza disponibile: {knowledge[0][:100]}")
        evidence = knowledge[:3]
        conclusion = self._synthesize_conclusion(question, concepts, knowledge, hypotheses)
        confidence = 0.4 if not knowledge else 0.6
        if hypotheses:
            confidence = min(confidence, 0.7)
        arg = PhilosophicalArgument(
            id=str(uuid.uuid4())[:8],
            claim=claim,
            premises=premises,
            evidence=evidence,
            conclusion=conclusion,
            epistemic_state=EpistemicState.PLAUSIBLE.value,
            confidence=confidence,
            counterarguments=[],
            assumptions=[],
        )
        arguments.append(arg)
        return arguments

    def _construct_counterarguments(self, arguments: List[PhilosophicalArgument]) -> List[str]:
        counterarguments = []
        for arg in arguments:
            counterarguments.append(
                f"Controargomento: la conclusione di '{arg.claim[:50]}' potrebbe "
                f"non considerare evidenze contrarie o presupposti non dichiarati."
            )
        return counterarguments

    def _assign_epistemic_states(self, arguments: List[PhilosophicalArgument],
                                 knowledge: List[str]) -> Dict[str, str]:
        states = {}
        for arg in arguments:
            if not knowledge:
                states[arg.id] = EpistemicState.INSUFFICIENT_EVIDENCE.value
            elif arg.confidence >= 0.7:
                states[arg.id] = EpistemicState.PLAUSIBLE.value
            elif arg.confidence >= 0.5:
                states[arg.id] = EpistemicState.SPECULATIVE.value
            else:
                states[arg.id] = EpistemicState.UNCERTAIN.value
        return states

    def _synthesize_conclusion(self, question: str, concepts: List[str],
                               knowledge: List[str], hypotheses: List[str]) -> str:
        if not knowledge and not hypotheses:
            return (
                "La domanda non può essere determinata con l'evidenza attualmente disponibile. "
                "Risultato: NOT DETERMINABLE WITH AVAILABLE EVIDENCE."
            )
        parts = []
        if concepts:
            parts.append(f"I concetti chiave sono: {', '.join(concepts[:3])}.")
        if knowledge:
            parts.append(f"L'evidenza disponibile suggerisce: {knowledge[0][:100]}.")
        if hypotheses:
            parts.append(f"Ipotesi alternative: {hypotheses[0][:100]}.")
        parts.append("Il ragionamento preserva il dubbio epistemico ragionevole.")
        return " ".join(parts)

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_arguments": len(self.arguments),
            "epistemic_distribution": {
                state: sum(1 for s in self.epistemic_index.values() if s == state)
                for state in [e.value for e in EpistemicState]
            },
        }

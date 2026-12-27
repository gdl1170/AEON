from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from core.error_handling import log_silent_error

log = logging.getLogger("aeon.argumentative_text")


@dataclass
class ArgumentativeStructure:
    thesis: str
    premises: List[str]
    evidence: List[str]
    deductions: List[str]
    counterarguments: List[str]
    limitations: List[str]
    synthesis: str
    final_answer: str
    epistemic_tags: List[str]
    confidence: float = 0.5
    reasoning_trace: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "thesis": self.thesis[:200],
            "premises": self.premises[:5],
            "evidence": self.evidence[:5],
            "deductions": self.deductions[:3],
            "counterarguments": self.counterarguments[:3],
            "limitations": self.limitations[:3],
            "synthesis": self.synthesis[:200],
            "final_answer": self.final_answer[:200],
            "epistemic_tags": self.epistemic_tags,
            "confidence": round(self.confidence, 3),
            "reasoning_trace": self.reasoning_trace[:5],
        }


class ArgumentativeTextGenerator:
    def __init__(self, embed_fn=None, memory=None, reasoning_engine=None,
                 knowledge_graph=None, semantic_memory=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.memory = memory
        self.reasoning_engine = reasoning_engine
        self.knowledge_graph = knowledge_graph
        self.semantic_memory = semantic_memory
        self._generated: List[ArgumentativeStructure] = []

    def generate(self, question: str, embedding: np.ndarray) -> Dict[str, Any]:
        concepts = self._extract_concepts(question)
        knowledge = self._gather_knowledge(question, concepts, embedding)
        evidence = self._gather_evidence(concepts, embedding)
        premises = self._build_premises(question, concepts, knowledge)
        deductions = self._run_deductions(question, concepts, knowledge)
        counterarguments = self._build_counterarguments(question, concepts, knowledge, deductions)
        limitations = self._identify_limitations(question, knowledge)
        synthesis = self._synthesize(question, concepts, knowledge, deductions, counterarguments)
        final_answer = self._final_answer(question, synthesis, knowledge)
        confidence = self._estimate_confidence(knowledge, deductions, counterarguments)
        epistemic_tags = self._tag_epistemic(knowledge, deductions, counterarguments)

        structure = ArgumentativeStructure(
            thesis=question,
            premises=premises,
            evidence=evidence,
            deductions=deductions,
            counterarguments=counterarguments,
            limitations=limitations,
            synthesis=synthesis,
            final_answer=final_answer,
            epistemic_tags=epistemic_tags,
            confidence=confidence,
            reasoning_trace=list(deductions),
        )
        self._generated.append(structure)
        if len(self._generated) > 200:
            self._generated = self._generated[-100:]
        return structure.to_dict()

    def _extract_concepts(self, text: str) -> List[str]:
        words = [w.strip(".,!?;:") for w in text.lower().split() if len(w.strip(".,!?;:")) > 3]
        stop = {"cosa", "come", "quando", "perché", "perche", "quale", "quali", "chi", "dove",
                "what", "how", "when", "why", "which", "who", "where", "that", "this", "there",
                "è", "sono", "era", "ha", "hanno", "essere", "avere"}
        return [w for w in words if w not in stop][:6]

    def _gather_knowledge(self, question: str, concepts: List[str], embedding: np.ndarray) -> List[str]:
        knowledge = []
        if self.memory is not None and hasattr(self.memory, "retrieve"):
            try:
                hits = self.memory.retrieve(embedding, top_k=5)
                for h in hits:
                    c = str(getattr(h, "content", "") or "").strip()
                    if c and len(c) > 5:
                        knowledge.append(c)
            except Exception:
                log_silent_error("argumentative_text", "memory", exc=True)
        if self.knowledge_graph is not None and hasattr(self.knowledge_graph, "search"):
            try:
                nodes = self.knowledge_graph.search(embedding, top_k=5)
                for n in (nodes or [])[:3]:
                    desc = str(getattr(n, "description", "") or getattr(n, "label", "") or "").strip()
                    if desc and desc not in knowledge:
                        knowledge.append(desc)
            except Exception:
                log_silent_error("argumentative_text", "kg", exc=True)
        return knowledge

    def _gather_evidence(self, concepts: List[str], embedding: np.ndarray) -> List[str]:
        evidence = []
        if self.semantic_memory is not None and hasattr(self.semantic_memory, "get"):
            for concept in concepts[:3]:
                try:
                    view = self.semantic_memory.get(concept)
                    if view and view.exists:
                        evidence.append(view.definition or view.label or concept)
                except Exception as exc:
                    log_silent_error("argumentative_text", "semantic_memory", exc=exc)
        return evidence[:5]

    def _build_premises(self, question: str, concepts: List[str], knowledge: List[str]) -> List[str]:
        premises = []
        for c in concepts[:3]:
            premises.append(f"Il concetto '{c}' è rilevante per la domanda.")
        for k in knowledge[:2]:
            premises.append(f"Evidenza: {k[:100]}")
        return premises

    def _run_deductions(self, question: str, concepts: List[str], knowledge: List[str]) -> List[str]:
        """Run the real reasoning engine and render each inference as a
        source-cited premise line (S6). The reasoning trace carries
        conclusions, premises, justification level, confidence and the KG
        node ids they rest on; every line quotes the premise and the resolved
        source label — the differential against an opaque LLM answer."""
        deductions = []
        if self.reasoning_engine is not None and hasattr(self.reasoning_engine, "reason"):
            try:
                trace = self.reasoning_engine.reason(question, context={"concepts": concepts})
                for inf in (trace.inferences or [])[:3]:
                    sources = self._resolve_sources(inf.source_ids)
                    line = (
                        f"{inf.reasoning_type} ({inf.justification_level}, "
                        f"conf={float(inf.confidence or 0.0):.2f}): {inf.conclusion}"
                    )
                    if inf.premises:
                        line += f" — premessa: {str(inf.premises[0])[:80]}"
                    if sources:
                        line += f" — fonte: {sources[:120]}"
                    deductions.append(line)
            except Exception:
                log_silent_error("argumentative_text", "reasoning", exc=True)
        return deductions

    def _resolve_sources(self, source_ids: Optional[List[str]]) -> str:
        """Map inference KG node ids to readable labels for citation."""
        if not source_ids:
            return ""
        labels: List[str] = []
        kg = self.knowledge_graph
        nodes = getattr(kg, "nodes", None) if kg is not None else None
        for sid in list(source_ids)[:3]:
            label = None
            if isinstance(nodes, dict):
                node = nodes.get(str(sid))
                if node is not None:
                    label = (getattr(node, "label", None)
                             or getattr(node, "description", None)
                             or getattr(node, "id", None))
            if label is None and kg is not None and hasattr(kg, "get_node"):
                try:
                    node = kg.get_node(str(sid))
                    label = (getattr(node, "label", None)
                             or getattr(node, "description", None)
                             or getattr(node, "id", None))
                except Exception:
                    label = None
            labels.append(str(label or sid)[:40])
        return ", ".join(labels)

    def _build_counterarguments(self, question: str, concepts: List[str],
                                knowledge: List[str], deductions: List[str]) -> List[str]:
        counterarguments = []
        if not knowledge:
            counterarguments.append("Mancano evidenze sufficienti per supportare la conclusione.")
        if not deductions:
            counterarguments.append("Il ragionamento non ha prodotto inferenze valide.")
        for concept in concepts[:2]:
            counterarguments.append(f"La rilevanza di '{concept}' potrebbe essere sovrastimata.")
        return counterarguments

    def _identify_limitations(self, question: str, knowledge: List[str]) -> List[str]:
        limitations = []
        if len(knowledge) < 2:
            limitations.append("Knowledge base limitata per questa query.")
        limitations.append("Le conclusioni dipendono dalla conoscenza attualmente disponibile.")
        limitations.append("Possibili contraddizioni non ancora rilevate.")
        return limitations

    def _synthesize(self, question: str, concepts: List[str], knowledge: List[str],
                    deductions: List[str], counterarguments: List[str]) -> str:
        parts = []
        if concepts:
            parts.append(f"Analizzando {', '.join(concepts[:3])},")
        if deductions:
            parts.append(f"il ragionamento indica: {deductions[0][:120]}.")
        if counterarguments:
            parts.append(f"Tuttavia, {counterarguments[0][:120]}.")
        if knowledge:
            parts.append("L'evidenza supporta parzialmente la tesi.")
        return " ".join(parts) if parts else "Sintesi non disponibile."

    def _final_answer(self, question: str, synthesis: str, knowledge: List[str]) -> str:
        if not knowledge:
            return (
                "Non ho informazioni sufficienti per rispondere approfonditamente. "
                "Carica file o esegui scansioni web per aggiungere conoscenza."
            )
        return f"{synthesis}"

    def _estimate_confidence(self, knowledge: List[str], deductions: List[str],
                             counterarguments: List[str]) -> float:
        base = 0.3
        if knowledge:
            base += 0.2 * min(1.0, len(knowledge) / 5.0)
        if deductions:
            base += 0.2 * min(1.0, len(deductions) / 3.0)
        if counterarguments:
            base -= 0.1 * min(1.0, len(counterarguments) / 3.0)
        return float(np.clip(base, 0.1, 0.9))

    def _tag_epistemic(self, knowledge: List[str], deductions: List[str],
                       counterarguments: List[str]) -> List[str]:
        tags = []
        if not knowledge:
            tags.append("INSUFFICIENT_EVIDENCE")
        elif counterarguments:
            tags.append("CONTESTED")
        elif deductions:
            tags.append("SUPPORTED")
        else:
            tags.append("SPECULATIVE")
        tags.append("PARTIALLY_VERIFIED")
        return tags

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_generated": len(self._generated),
            "last_structure": self._generated[-1].to_dict() if self._generated else None,
        }

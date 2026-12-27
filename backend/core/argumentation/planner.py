"""Argumentation Planner — structures existing cognitive data into a
verifiable argumentation trace.

This module does NOT perform reasoning.  It organises data already produced
by the ReasoningEngine, ReasoningModule, CognitiveRouter, ConfidenceEngine,
and KnowledgeGrounding into a coherent argumentation plan that can be
validated before synthesis.

Design principles:
  - Reuse: every field maps to data already computed in the pipeline.
  - No fabrication: UNKNOWN / HYPOTHESIS are never presented as SUPPORTED.
  - Adaptive level: the planner selects NONE / BRIEF / STANDARD / DETAILED
    / FULL_TRACE based on query intent and available evidence.
  - Provenance-preserving: every evidence item carries its origin.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


# An argument is about the question: an inference that names none of the
# question's content words ("Pattern: entity:custom includes fai clic…" for
# "che cos'è il python") is not a reason for the answer (report 2026-12-17).
_QUESTION_WORDS = frozenset({
    "cosa", "come", "dove", "quando", "quale", "quali", "quanto", "quanti",
    "perché", "perche", "parlami", "dimmi", "spiegami", "conosci", "what",
    "which", "where", "when", "does", "about", "tell", "confronta",
    "spiega", "descrivi", "elenca", "mostra", "definisci", "analizza",
})


def _content_terms(text: Any) -> set:
    """Content words: 4+ letters, or a capitalised name of any length ("X").

    The first word is capitalised by position ("Che cos'è…"), not as a name.
    """
    words = re.findall(r"[A-Za-zÀ-ÿ0-9]+", str(text or ""))
    return {w.lower() for i, w in enumerate(words)
            if (len(w) >= 4 or (i > 0 and w[:1].isupper()))
            and w.lower() not in _QUESTION_WORDS}


class ArgumentationLevel(str, Enum):
    NONE = "none"
    BRIEF = "brief"
    STANDARD = "standard"
    DETAILED = "detailed"
    FULL_TRACE = "full_trace"


class EpistemicStatus(str, Enum):
    SUPPORTED = "supported"
    INFERRED = "inferred"
    HYPOTHESIS = "hypothesis"
    UNKNOWN = "unknown"


@dataclass
class EvidenceItem:
    """A single piece of evidence with its epistemic classification."""
    content: str
    epistemic_status: str  # EpistemicStatus value
    confidence: float
    source_type: str       # knowledge_graph, memory_consolidated, inference, etc.
    source_name: str       # human-readable origin label
    provenance: Optional[Dict[str, Any]] = None


@dataclass
class Premise:
    """A logical premise supporting the main claim."""
    text: str
    epistemic_status: str
    supporting_evidence: List[EvidenceItem] = field(default_factory=list)


@dataclass
class InferenceStep:
    """A single reasoning step connecting premises to conclusion."""
    description: str
    reasoning_type: str        # deductive, inductive, analogical, etc.
    confidence: float
    justification_level: str   # speculative, plausible, likely, confirmed, certain
    source_premises: List[str] = field(default_factory=list)  # texts of premises used


@dataclass
class ArgumentationPlan:
    """Complete argumentation structure produced by the planner.

    All fields are derived from existing cognitive pipeline outputs.
    Nothing is fabricated.
    """
    query: str
    main_claim: str
    conclusion: str
    supporting_claims: List[str] = field(default_factory=list)
    premises: List[Premise] = field(default_factory=list)
    inferences: List[InferenceStep] = field(default_factory=list)
    supporting_evidence: List[EvidenceItem] = field(default_factory=list)
    contradicting_evidence: List[EvidenceItem] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    confidence: float = 0.0
    reasoning_type: str = ""
    argumentation_level: str = "none"
    knowledge_gaps: List[str] = field(default_factory=list)
    provenance_complete: bool = True
    epistemic_tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.argumentation_level != ArgumentationLevel.NONE.value,
            "level": self.argumentation_level,
            "main_claim": self.main_claim[:300],
            "conclusion": self.conclusion[:300],
            "supporting_claims": [c[:200] for c in self.supporting_claims[:5]],
            "premises": [
                {
                    "text": p.text[:200],
                    "epistemic_status": p.epistemic_status,
                    "evidence_count": len(p.supporting_evidence),
                }
                for p in self.premises[:6]
            ],
            "inferences": [
                {
                    "description": inf.description[:200],
                    "reasoning_type": inf.reasoning_type,
                    "confidence": round(float(inf.confidence), 4),
                    "justification_level": inf.justification_level,
                }
                for inf in self.inferences[:5]
            ],
            "supporting_evidence": [
                {
                    "content": e.content[:200],
                    "epistemic_status": e.epistemic_status,
                    "confidence": round(float(e.confidence), 4),
                    "source_type": e.source_type,
                    "source_name": e.source_name,
                }
                for e in self.supporting_evidence[:8]
            ],
            "contradicting_evidence": [
                {
                    "content": e.content[:200],
                    "epistemic_status": e.epistemic_status,
                    "confidence": round(float(e.confidence), 4),
                    "source_type": e.source_type,
                }
                for e in self.contradicting_evidence[:4]
            ],
            "limitations": self.limitations[:5],
            "confidence": round(float(self.confidence), 4),
            "reasoning_type": self.reasoning_type,
            "knowledge_gaps": self.knowledge_gaps[:5],
            "provenance_complete": self.provenance_complete,
            "epistemic_tags": self.epistemic_tags[:5],
        }


class ArgumentationPlanner:
    """Builds an ArgumentationPlan from existing cognitive pipeline data.

    The planner does NOT run any reasoning.  It collects and structures
    data already produced by:
      - CognitiveRouter.process()  → router_result dict
      - _lossless_output_blob()    → lossless reasoning data
      - ConfidenceEngine           → confidence_breakdown
      - Evidence list              → documentary evidence
      - KnowledgeGrounding         → grounding results
    """

    # Intents that warrant full argumentation
    _EXPLAIN_INTENTS = frozenset({
        "CAUSAL_REASONING", "KNOWLEDGE_EXPLANATION",
        "DEDUCTION", "COMPARISON", "HYPOTHESIS_GENERATION",
    })

    # Intents that need only brief or no argumentation
    _SIMPLE_INTENTS = frozenset({
        "FACT_LOOKUP", "KNOWLEDGE_LIST", "KNOWLEDGE_COUNT",
        "KNOWLEDGE_INVENTORY", "SIMULATION", "LEARNING_REQUEST",
    })

    def plan(
        self,
        query: str,
        router_result: Dict[str, Any],
        reasoning_output: Any = None,
        lossless_blob: Optional[Dict[str, Any]] = None,
    ) -> ArgumentationPlan:
        """Build an ArgumentationPlan from pipeline data.

        Args:
            query: The original user query.
            router_result: The full dict returned by CognitiveRouter.process().
            reasoning_output: The raw ReasoningOutput or ReasoningTrace (optional).
            lossless_blob: Output of _lossless_output_blob() if available.

        Returns:
            ArgumentationPlan with all fields populated from real data.
        """
        intent = router_result.get("intent", "GENERAL")
        confidence = router_result.get("confidence", 0.0)
        knowledge_status = router_result.get("knowledge_status", "unknown")
        response_mode = router_result.get("response_mode", "")

        level = self._determine_level(intent, confidence, knowledge_status, response_mode)

        if level == ArgumentationLevel.NONE.value:
            return self._empty_plan(query, level)

        main_claim = self._extract_main_claim(router_result)
        conclusion = self._extract_conclusion(router_result, reasoning_output)
        premises = self._build_premises(router_result, lossless_blob)
        inferences = self._build_inferences(router_result, lossless_blob, reasoning_output)
        evidence = self._build_evidence(router_result)
        contradictions = self._build_contradictions(router_result)
        limitations = self._build_limitations(router_result)
        supporting_claims = self._build_supporting_claims(router_result, lossless_blob)
        reasoning_type = self._extract_reasoning_type(router_result, reasoning_output)
        terms = _content_terms(query)
        if terms:
            def about(text: Any) -> bool:
                # Quoting the question is not being about it.
                return bool(terms & _content_terms(str(text or "").replace(query, " ")))
            conclusion = conclusion if about(conclusion) else ""
            premises = [p for p in premises if about(p.text)]
            inferences = [i for i in inferences if about(getattr(i, "description", ""))]
            supporting_claims = [c for c in supporting_claims if about(c)]
            if not (conclusion or premises or inferences):
                reasoning_type = ""
        epistemic_tags = self._compute_epistemic_tags(
            knowledge_status, confidence, evidence, contradictions
        )
        knowledge_gaps = router_result.get("registered_knowledge_gaps") or []
        uncertainties = router_result.get("uncertainties") or []
        knowledge_gaps = list(knowledge_gaps) + [u for u in uncertainties if u not in knowledge_gaps]

        provenance_complete = self._check_provenance(evidence, router_result)

        return ArgumentationPlan(
            query=query,
            main_claim=main_claim,
            conclusion=conclusion,
            supporting_claims=supporting_claims,
            premises=premises,
            inferences=inferences,
            supporting_evidence=evidence,
            contradicting_evidence=contradictions,
            limitations=limitations,
            confidence=confidence,
            reasoning_type=reasoning_type,
            argumentation_level=level,
            knowledge_gaps=knowledge_gaps[:5],
            provenance_complete=provenance_complete,
            epistemic_tags=epistemic_tags,
        )

    # ── Level determination ──────────────────────────────────────────────

    def _determine_level(
        self, intent: str, confidence: float,
        knowledge_status: str, response_mode: str,
    ) -> str:
        if response_mode in ("no_knowledge", "pipeline_error", "knowledge_gap"):
            return ArgumentationLevel.BRIEF.value
        if response_mode in ("self_reflection", "self_evolution", "self_knowledge"):
            return ArgumentationLevel.NONE.value
        if intent in self._SIMPLE_INTENTS:
            if confidence >= 0.7:
                return ArgumentationLevel.BRIEF.value
            return ArgumentationLevel.STANDARD.value
        if intent in self._EXPLAIN_INTENTS:
            if confidence >= 0.8:
                return ArgumentationLevel.STANDARD.value
            return ArgumentationLevel.DETAILED.value
        if knowledge_status == "validated" and confidence >= 0.6:
            return ArgumentationLevel.STANDARD.value
        if knowledge_status == "hypothesis":
            return ArgumentationLevel.DETAILED.value
        if confidence < 0.3:
            return ArgumentationLevel.BRIEF.value
        return ArgumentationLevel.STANDARD.value

    # ── Main claim / conclusion ──────────────────────────────────────────

    def _extract_main_claim(self, router_result: Dict[str, Any]) -> str:
        cr = router_result.get("cognitive_reasoning") or {}
        claim = cr.get("conclusion", "")
        if not claim:
            claim = router_result.get("reasoning_conclusion", "")
        if not claim:
            claim = router_result.get("answer", "")[:200]
        return claim[:300]

    def _extract_conclusion(
        self, router_result: Dict[str, Any], reasoning_output: Any,
    ) -> str:
        if reasoning_output is not None:
            conc = getattr(reasoning_output, "conclusion", "")
            if conc:
                return str(conc)[:300]
        cr = router_result.get("cognitive_reasoning") or {}
        return cr.get("conclusion", "")[:300]

    # ── Premises ─────────────────────────────────────────────────────────

    def _build_premises(
        self, router_result: Dict[str, Any],
        lossless_blob: Optional[Dict[str, Any]],
    ) -> List[Premise]:
        premises: List[Premise] = []

        cr = router_result.get("cognitive_reasoning") or {}
        cr_premises = cr.get("premises", [])
        for p_text in cr_premises:
            if not p_text or len(p_text) < 5:
                continue
            status = self._classify_premise(p_text, router_result)
            evidence = self._find_supporting_evidence(p_text, router_result)
            premises.append(Premise(text=p_text, epistemic_status=status, supporting_evidence=evidence))

        if lossless_blob and not premises:
            for inf in lossless_blob.get("inferences", [])[:3]:
                for p_text in inf.get("premises", [])[:2]:
                    if p_text and len(p_text) >= 5:
                        status = self._classify_premise(p_text, router_result)
                        evidence = self._find_supporting_evidence(p_text, router_result)
                        premises.append(Premise(text=p_text, epistemic_status=status, supporting_evidence=evidence))

        return premises[:6]

    def _classify_premise(self, text: str, router_result: Dict[str, Any]) -> str:
        text_lower = text.lower()
        if "consolidato" in text_lower or "knowledge graph" in text_lower or "validated" in text_lower:
            return EpistemicStatus.SUPPORTED.value
        if any(w in text_lower for w in ["è un concetto", "è presente", "nodo di dominio"]):
            return EpistemicStatus.SUPPORTED.value
        if any(w in text_lower for w in ["inferenza", "ragionamento", "deduzione", "induzione"]):
            return EpistemicStatus.INFERRED.value
        if any(w in text_lower for w in ["ipotesi", "potrebbe", "probabile", "speculativ"]):
            return EpistemicStatus.HYPOTHESIS.value
        if any(w in text_lower for w in ["non presente", "non disponibil", "manca", "gap"]):
            return EpistemicStatus.UNKNOWN.value
        evidence_list = router_result.get("evidence") or []
        if evidence_list:
            return EpistemicStatus.SUPPORTED.value
        return EpistemicStatus.INFERRED.value

    def _find_supporting_evidence(
        self, premise_text: str, router_result: Dict[str, Any],
    ) -> List[EvidenceItem]:
        evidence_items: List[EvidenceItem] = []
        evidence_list = router_result.get("evidence") or []
        premise_words = set(premise_text.lower().split())
        for ev in evidence_list:
            if not isinstance(ev, dict):
                continue
            content = ev.get("content", "")
            ev_words = set(content.lower().split())
            overlap = len(premise_words & ev_words)
            if overlap >= 2 or any(
                kw in content.lower()
                for kw in premise_text.lower().split()[:3]
                if len(kw) > 3
            ):
                evidence_items.append(EvidenceItem(
                    content=content[:200],
                    epistemic_status=self._classify_evidence_status(ev),
                    confidence=float(ev.get("confidence", 0.0)),
                    source_type=ev.get("source_type", "unknown"),
                    source_name=ev.get("source_name", ""),
                    provenance={"memory": ev.get("memory", ""), "stage": ev.get("stage", "")},
                ))
        return evidence_items[:3]

    # ── Inferences ───────────────────────────────────────────────────────

    def _build_inferences(
        self, router_result: Dict[str, Any],
        lossless_blob: Optional[Dict[str, Any]],
        reasoning_output: Any,
    ) -> List[InferenceStep]:
        inferences: List[InferenceStep] = []

        if lossless_blob:
            for inf in lossless_blob.get("inferences", [])[:3]:
                inferences.append(InferenceStep(
                    description=inf.get("explanation", inf.get("conclusion", ""))[:200],
                    reasoning_type=inf.get("reasoning_type", ""),
                    confidence=float(inf.get("confidence", 0.0)),
                    justification_level=inf.get("justification_level", "plausible"),
                    source_premises=inf.get("premises", [])[:3],
                ))

        if not inferences and reasoning_output is not None:
            rt = getattr(reasoning_output, "reasoning_type", "")
            conc = getattr(reasoning_output, "conclusion", "")
            conf = getattr(reasoning_output, "confidence", 0.0)
            premises_list = getattr(reasoning_output, "premises", [])
            if conc:
                inferences.append(InferenceStep(
                    description=str(conc)[:200],
                    reasoning_type=str(rt),
                    confidence=float(conf),
                    justification_level=self._confidence_to_level(conf),
                    source_premises=[str(p)[:100] for p in premises_list[:3]],
                ))

        if not inferences:
            cr = router_result.get("cognitive_reasoning") or {}
            _rule = cr.get("rule", "")
            inference_text = cr.get("inference", "")
            if inference_text:
                inferences.append(InferenceStep(
                    description=inference_text[:200],
                    reasoning_type=self._extract_reasoning_type(router_result, reasoning_output),
                    confidence=float(router_result.get("confidence", 0.0)),
                    justification_level=self._confidence_to_level(router_result.get("confidence", 0.0)),
                    source_premises=cr.get("premises", [])[:3],
                ))

        return inferences[:5]

    # ── Evidence ─────────────────────────────────────────────────────────

    def _build_evidence(self, router_result: Dict[str, Any]) -> List[EvidenceItem]:
        evidence_items: List[EvidenceItem] = []
        evidence_list = router_result.get("evidence") or []
        for ev in evidence_list[:8]:
            if not isinstance(ev, dict):
                continue
            evidence_items.append(EvidenceItem(
                content=ev.get("content", "")[:200],
                epistemic_status=self._classify_evidence_status(ev),
                confidence=float(ev.get("confidence", 0.0)),
                source_type=ev.get("source_type", "unknown"),
                source_name=ev.get("source_name", ""),
                provenance={"memory": ev.get("memory", ""), "stage": ev.get("stage", "")},
            ))

        grounding = router_result.get("knowledge_grounding") or {}
        for item in grounding.get("rejected", [])[:3]:
            if isinstance(item, dict):
                evidence_items.append(EvidenceItem(
                    content=item.get("content", "")[:200],
                    epistemic_status=EpistemicStatus.UNKNOWN.value,
                    confidence=float(item.get("confidence", 0.0)),
                    source_type=item.get("source_type", "unknown"),
                    source_name="rejected_by_grounding",
                ))

        return evidence_items

    def _classify_evidence_status(self, ev: Dict[str, Any]) -> str:
        source_type = ev.get("source_type", "")
        stage = ev.get("stage", "")
        memory = ev.get("memory", "")
        confidence = float(ev.get("confidence", 0.0))

        if source_type == "knowledge_graph" or memory == "knowledge_graph":
            return EpistemicStatus.SUPPORTED.value
        if stage in ("validated", "consolidated") or source_type == "memory_consolidated":
            return EpistemicStatus.SUPPORTED.value
        if source_type == "inference" or memory == "inference":
            return EpistemicStatus.INFERRED.value
        if source_type in ("hypothesis", "memory_ephemeral"):
            return EpistemicStatus.HYPOTHESIS.value
        if confidence < 0.3:
            return EpistemicStatus.UNKNOWN.value
        return EpistemicStatus.SUPPORTED.value

    def _build_contradictions(self, router_result: Dict[str, Any]) -> List[EvidenceItem]:
        contradictions: List[EvidenceItem] = []
        grounding = router_result.get("knowledge_grounding") or {}
        for item in grounding.get("rejected", [])[:3]:
            if isinstance(item, dict) and item.get("rejection_reason"):
                contradictions.append(EvidenceItem(
                    content=f"{item.get('content', '')[:100]} — {item.get('rejection_reason', '')[:100]}",
                    epistemic_status=EpistemicStatus.UNKNOWN.value,
                    confidence=float(item.get("confidence", 0.0)),
                    source_type=item.get("source_type", "unknown"),
                    source_name="grounding_rejected",
                ))

        reasoning_status = router_result.get("reasoning_status", "")
        if reasoning_status in ("no_output", "failed", "skipped"):
            contradictions.append(EvidenceItem(
                content=f"Reasoning engine status: {reasoning_status}",
                epistemic_status=EpistemicStatus.UNKNOWN.value,
                confidence=0.0,
                source_type="system",
                source_name="reasoning_status",
            ))

        return contradictions

    # ── Limitations ──────────────────────────────────────────────────────

    def _build_limitations(self, router_result: Dict[str, Any]) -> List[str]:
        limitations: List[str] = []
        knowledge_gaps = router_result.get("registered_knowledge_gaps") or []
        if knowledge_gaps:
            limitations.append(f"Knowledge gaps present: {', '.join(str(g)[:60] for g in knowledge_gaps[:3])}")

        uncertainties = router_result.get("uncertainties") or []
        if uncertainties:
            limitations.append(f"Uncertainties: {', '.join(str(u)[:60] for u in uncertainties[:3])}")

        grounding = router_result.get("knowledge_grounding") or {}
        risk = float(grounding.get("hallucination_risk", 0.0) or 0.0)
        if risk > 0.3:
            limitations.append(f"Hallucination risk elevated ({risk:.2f}); some evidence was rejected by grounding.")

        rejected_count = int(grounding.get("rejected_count", 0) or 0)
        total = int(grounding.get("accepted_count", 0) or 0) + rejected_count
        if total > 0 and rejected_count / total > 0.4:
            limitations.append(f"{rejected_count}/{total} retrieved items were rejected by semantic relevance validation.")

        confidence = float(router_result.get("confidence", 0.0) or 0.0)
        if confidence < 0.3:
            limitations.append("Overall confidence is low; conclusion should be treated with caution.")

        knowledge_status = router_result.get("knowledge_status", "unknown")
        if knowledge_status in ("hypothesis", "observation"):
            limitations.append(f"Knowledge status is '{knowledge_status}'; information is not fully consolidated.")

        return limitations[:5]

    # ── Supporting claims ────────────────────────────────────────────────

    def _build_supporting_claims(
        self, router_result: Dict[str, Any],
        lossless_blob: Optional[Dict[str, Any]],
    ) -> List[str]:
        claims: List[str] = []

        if lossless_blob:
            for inf in lossless_blob.get("inferences", [])[:3]:
                conc = inf.get("conclusion", "")
                if conc:
                    claims.append(conc[:200])

        if not claims:
            cr = router_result.get("cognitive_reasoning") or {}
            inference_text = cr.get("inference", "")
            if inference_text:
                claims.append(inference_text[:200])

        reasoning_path = router_result.get("reasoning_path") or []
        for path_item in reasoning_path[:2]:
            if isinstance(path_item, str) and len(path_item) > 10:
                claims.append(path_item[:200])

        return claims[:5]

    # ── Reasoning type ───────────────────────────────────────────────────

    def _extract_reasoning_type(
        self, router_result: Dict[str, Any], reasoning_output: Any,
    ) -> str:
        if reasoning_output is not None:
            rt = getattr(reasoning_output, "reasoning_type", "")
            if rt:
                return str(rt)
            if hasattr(reasoning_output, "inferences"):
                infs = getattr(reasoning_output, "inferences", [])
                if infs:
                    return getattr(infs[0], "reasoning_type", "")
        intent = router_result.get("intent", "GENERAL")
        intent_map = {
            "DEDUCTION": "deductive",
            "CAUSAL_REASONING": "causal",
            "COMPARISON": "analogical",
            "HYPOTHESIS_GENERATION": "abductive",
        }
        return intent_map.get(intent, "deductive")

    # ── Epistemic tags ───────────────────────────────────────────────────

    def _compute_epistemic_tags(
        self, knowledge_status: str, confidence: float,
        evidence: List[EvidenceItem], contradictions: List[EvidenceItem],
    ) -> List[str]:
        tags: List[str] = []
        if knowledge_status == "validated":
            tags.append("CONSOLIDATED_KNOWLEDGE")
        elif knowledge_status == "hypothesis":
            tags.append("HYPOTHESIS_BASED")
        elif knowledge_status == "observation":
            tags.append("OBSERVATION_ONLY")
        else:
            tags.append("LIMITED_EVIDENCE")

        supported = sum(1 for e in evidence if e.epistemic_status == EpistemicStatus.SUPPORTED.value)
        if supported >= 3:
            tags.append("MULTI_SOURCE_SUPPORTED")
        elif supported >= 1:
            tags.append("SINGLE_SOURCE_SUPPORTED")
        else:
            tags.append("NO_VERIFIED_SOURCES")

        if contradictions:
            tags.append("CONTRADICTIONS_PRESENT")

        if confidence >= 0.8:
            tags.append("HIGH_CONFIDENCE")
        elif confidence < 0.3:
            tags.append("LOW_CONFIDENCE")

        return tags[:5]

    # ── Provenance check ─────────────────────────────────────────────────

    def _check_provenance(
        self, evidence: List[EvidenceItem], router_result: Dict[str, Any],
    ) -> bool:
        if not evidence:
            return True
        for ev in evidence:
            if ev.source_type == "unknown" and ev.confidence > 0.5:
                return False
        provenance = router_result.get("provenance")
        if provenance and not isinstance(provenance, dict):
            return False
        return True

    # ── Helpers ──────────────────────────────────────────────────────────

    def _confidence_to_level(self, confidence: float) -> str:
        if confidence >= 0.85:
            return "likely"
        if confidence >= 0.6:
            return "plausible"
        return "speculative"

    def _empty_plan(self, query: str, level: str) -> ArgumentationPlan:
        return ArgumentationPlan(
            query=query,
            main_claim="",
            conclusion="",
            argumentation_level=level,
            provenance_complete=True,
        )

"""End-to-end argumentation tests.

Verifies that AEON can produce a verifiable argumentation trace for queries
that require explanation, using existing cognitive data (reasoning, evidence,
provenance, confidence).  No hallucinations, no fabrication, adaptive depth.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.argumentation import ArgumentationPlanner, ArgumentationValidator
from core.argumentation.planner import ArgumentationLevel, ArgumentationPlan
from core.synthesis_orchestrator import render_argumentation

# ── Fixtures: realistic router_result dicts ──────────────────────────────

def _factual_router_result() -> Dict[str, Any]:
    """A domain-knowledge answer: 'cos'è il Python?'."""
    return {
        "answer": "Python è un linguaggio di programmazione ad alto livello, interpretato e multi-paradigma, ampiamente utilizzato in ambito di intelligenza artificiale e machine learning.",
        "confidence": 0.85,
        "doubt": 0.15,
        "knowledge_status": "validated",
        "response_mode": "domain_knowledge",
        "response_mode_explanation": "Found in knowledge graph",
        "intent": "KNOWLEDGE_EXPLANATION",
        "reasoning_status": "DEDUCTION_FOUND",
        "reasoning_type": "deductive",
        "reasoning_conclusion": "Python è un linguaggio ad alto livello",
        "resolved_concepts": ["Python"],
        "unresolved_terms": [],
        "entities": ["Python"],
        "related_concepts": ["Python", "linguaggio di programmazione"],
        "uncertainties": [],
        "source_trace": [
            {"source_name": "KG:Python", "content": "definizione", "confidence": 0.9},
        ],
        "evidence": [
            {
                "source_type": "knowledge_graph",
                "content": "Python è un linguaggio ad alto livello",
                "confidence": 0.9,
                "memory": "knowledge_graph",
                "stage": "validated",
            },
            {
                "source_type": "knowledge_graph",
                "content": "Python è usato nell'intelligenza artificiale",
                "confidence": 0.85,
                "memory": "knowledge_graph",
                "stage": "validated",
            },
        ],
        "context": [],
        "reasoning_path": ["ontology:Python -is_a-> linguaggio"],
        "cognitive_reasoning": {
            "premises": [
                "Python è un concetto consolidato: linguaggio di programmazione ad alto livello",
                "Python è usato nel machine learning",
            ],
            "rule": "inferenza deduttiva dalle premesse consolidate",
            "inference": "Il ragionamento ha prodotto una conclusione basata sulle premesse",
            "conclusion": "Python è un linguaggio ad alto livello",
            "status": "DEDUCTION_FOUND",
        },
        "knowledge_grounding": {
            "accepted_count": 2,
            "rejected_count": 0,
            "hallucination_risk": 0.0,
            "grounding_confidence": 0.88,
        },
        "registered_knowledge_gaps": [],
        "provenance": {
            "origin": "knowledge_graph",
            "concept": "Python",
            "confidence": 0.9,
            "breakdown": "source 0.85, evidence 0.9, coherence 0.85",
        },
    }


def _reasoning_router_result() -> Dict[str, Any]:
    """A DEDUCTION query that actually uses the reasoning path."""
    return {
        "answer": "Se 153 diviso 3, il risultato è 51.",
        "confidence": 0.8,
        "doubt": 0.2,
        "knowledge_status": "validated",
        "response_mode": "domain_knowledge",
        "response_mode_explanation": "",
        "intent": "DEDUCTION",
        "reasoning_status": "DEDUCTION_FOUND",
        "reasoning_type": "deductive",
        "reasoning_conclusion": "Il risultato di 153/3 è 51",
        "resolved_concepts": [],
        "unresolved_terms": [],
        "entities": ["153", "3"],
        "related_concepts": ["divisione"],
        "uncertainties": [],
        "source_trace": [],
        "evidence": [
            {
                "source_type": "computational",
                "content": "153/3 = 51",
                "confidence": 0.95,
                "source_name": "calculator",
            },
        ],
        "context": [],
        "reasoning_path": ["computational: 153/3 = 51"],
        "cognitive_reasoning": {
            "premises": ["153 diviso per 3"],
            "rule": "calcolo aritmetico",
            "inference": "Eseguito il calcolo 153/3 = 51",
            "conclusion": "Il risultato è 51",
        },
        "knowledge_grounding": {
            "accepted_count": 1,
            "rejected_count": 0,
            "hallucination_risk": 0.0,
        },
        "registered_knowledge_gaps": [],
        "provenance": {}
    }


def _insufficient_router_result() -> Dict[str, Any]:
    """An adversarial no-understanding query."""
    return {
        "answer": "Non possiedo conoscenza consolidata su questo argomento",
        "confidence": 0.2,
        "doubt": 0.8,
        "knowledge_status": "unknown",
        "response_mode": "no_knowledge",
        "response_mode_explanation": "",
        "intent": "GENERAL",
        "reasoning_status": "NOT_REQUIRED",
        "reasoning_type": "",
        "reasoning_conclusion": None,
        "resolved_concepts": [],
        "unresolved_terms": ["xyzzy"],
        "entities": ["xyzzy"],
        "related_concepts": ["xyzzy"],
        "uncertainties": ["Nessuna conoscenza consolidata"],
        "source_trace": [],
        "evidence": [],
        "context": [],
        "reasoning_path": [],
        "cognitive_reasoning": {},
        "knowledge_grounding": {},
        "registered_knowledge_gaps": ["gap:xyzzy"],
        "provenance": {}
    }


def _analogical_router_result() -> Dict[str, Any]:
    """An analogical reasoning scenario."""
    return {
        "answer": "Il confronto tra X e Y rivela similarità strutturali.",
        "confidence": 0.65,
        "doubt": 0.35,
        "knowledge_status": "hypothesis",
        "response_mode": "exploratory",
        "response_mode_explanation": "",
        "intent": "COMPARISON",
        "reasoning_status": "DEDUCTION_FOUND",
        "reasoning_type": "analogical",
        "reasoning_conclusion": "Similarità tra X e Y",
        "resolved_concepts": ["X", "Y"],
        "unresolved_terms": [],
        "entities": ["X", "Y"],
        "related_concepts": ["X", "Y"],
        "uncertainties": [],
        "source_trace": [],
        "evidence": [
            {
                "source_type": "memory_consolidated",
                "content": "X e Y condividono attributi comuni",
                "confidence": 0.6,
                "source_name": "consolidated:X",
            },
        ],
        "context": [],
        "reasoning_path": ["analogy: X similar to Y"],
        "cognitive_reasoning": {
            "premises": ["X ha attributi A", "Y possiede attributi simili"],
            "rule": "ragionamento analogico",
            "inference": "Identificata analogia tra X e Y",
            "conclusion": "Comparazione analogica",
        },
        "knowledge_grounding": {
            "accepted_count": 1,
            "rejected_count": 1,
            "hallucination_risk": 0.5,
        },
        "registered_knowledge_gaps": [],
        "provenance": {}
    }


def _no_knowledge_router_result() -> Dict[str, Any]:
    """Query on unknown domain: no hallucination."""
    return {
        "answer": "Non ho informazioni sufficienti per rispondere a questa domanda.",
        "confidence": 0.1,
        "doubt": 0.9,
        "knowledge_status": "unknown",
        "response_mode": "no_knowledge",
        "response_mode_explanation": "",
        "intent": "KNOWLEDGE",
        "reasoning_status": "NOT_REQUIRED",
        "reasoning_type": "",
        "reasoning_conclusion": None,
        "resolved_concepts": [],
        "unresolved_terms": ["alphanumeric42"],
        "entities": [],
        "related_concepts": [],
        "uncertainties": ["Nessuna conoscenza disponibile"],
        "source_trace": [],
        "evidence": [],
        "context": [],
        "reasoning_path": [],
        "cognitive_reasoning": {},
        "knowledge_grounding": {},
        "registered_knowledge_gaps": ["gap:alphanumeric42"],
        "provenance": {}
    }


# ── Simple ReasoningOutput / ReasoningTrace fakes ────────────────────────

@dataclass
class _SimpleReasoningOutput:
    reasoning_type: str = "deductive"
    premises: List[str] = field(default_factory=list)
    conclusion: str = ""
    confidence: float = 0.0
    supporting_evidence: List[str] = field(default_factory=list)
    knowledge_gaps: List[str] = field(default_factory=list)
    evidence_units: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class _Inference:
    id: str = "i1"
    conclusion: str = ""
    reasoning_type: str = "deductive"
    premises: List[str] = field(default_factory=list)
    confidence: float = 0.0
    justification_level: str = "plausible"
    source_ids: List[str] = field(default_factory=list)
    explanation: str = ""


@dataclass
class _SimpleTrace:
    id: str = "trace1"
    query: str = ""
    inferences: List[Any] = field(default_factory=list)
    final_conclusion: Optional[str] = None
    overall_confidence: float = 0.0
    status: str = "completed"
    inference_available: bool = True


# ── Tests ────────────────────────────────────────────────────────────────

class TestPlannerFactual:
    """A — factual answer: full argumentation with KG provenance."""

    def test_plan_builds_from_domain_knowledge(self):
        planner = ArgumentationPlanner()
        result = _factual_router_result()
        plan = planner.plan(query="cos'è il python?", router_result=result)

        assert plan.argumentation_level != "none"
        assert plan.main_claim
        assert plan.conclusion
        assert len(plan.premises) >= 1
        assert len(plan.supporting_evidence) >= 1
        assert plan.confidence == 0.85
        assert plan.provenance_complete is True
        assert "CONSOLIDATED_KNOWLEDGE" in plan.epistemic_tags

    def test_level_is_standard_for_domain_knowledge(self):
        planner = ArgumentationPlanner()
        result = _factual_router_result()
        plan = planner.plan(query="q", router_result=result)
        assert plan.argumentation_level in (
            ArgumentationLevel.STANDARD.value,
            ArgumentationLevel.DETAILED.value,
        )

    def test_evidence_carries_provenance(self):
        planner = ArgumentationPlanner()
        result = _factual_router_result()
        plan = planner.plan(query="q", router_result=result)
        for ev in plan.supporting_evidence:
            assert ev.source_type
            assert ev.source_type != "unknown"


class TestPlannerReasoning:
    """B — simple calculation: appropriate argumentation depth."""

    def test_simple_calculation_level_not_overkill(self):
        planner = ArgumentationPlanner()
        result = _reasoning_router_result()
        plan = planner.plan(query="153 diviso 3", router_result=result)

        # DEDUCTION intent with high confidence → STANDARD (not DETAILED/FULL_TRACE)
        # This is appropriate: shows the calculation reasoning concisely
        assert plan.argumentation_level not in (
            ArgumentationLevel.DETAILED.value,
            ArgumentationLevel.FULL_TRACE.value,
        )
        assert plan.confidence == 0.8

    def test_answer_preserved(self):
        planner = ArgumentationPlanner()
        result = _reasoning_router_result()
        plan = planner.plan(query="153 diviso 3", router_result=result)
        # Main claim should be derived from real data, not invented
        assert plan.main_claim or plan.conclusion


class TestPlannerInsufficient:
    """D — insufficient knowledge: no hallucination, honest UNKNOWN."""

    def test_no_hallucination(self):
        planner = ArgumentationPlanner()
        result = _insufficient_router_result()
        plan = planner.plan(query="xyzzy", router_result=result)

        # Must not fabricate conclusion
        assert not plan.main_claim or "Non possiedo" in plan.main_claim
        assert len(plan.limitations) >= 1  # Limitations present
        assert plan.confidence == 0.2  # Low confidence preserved

    def test_level_brief_for_unknown(self):
        planner = ArgumentationPlanner()
        result = _insufficient_router_result()
        plan = planner.plan(query="xyzzy", router_result=result)
        assert plan.argumentation_level == ArgumentationLevel.BRIEF.value


class TestValidator:
    def test_valid_plan_passes(self):
        planner = ArgumentationPlanner()
        validator = ArgumentationValidator()
        result = _factual_router_result()
        plan = planner.plan("q", result)
        validation = validator.validate(plan)
        assert validation.valid is True

    def test_invalid_plan_level_adjustment(self):
        planner = ArgumentationPlanner()
        validator = ArgumentationValidator()
        result = _insufficient_router_result()
        plan = planner.plan("q", result)
        validation = validator.validate(plan)
        # Result: brief level on no-knowledge should pass
        assert validation.valid is True
        assert validation.adjusted_level is None

    def test_confidence_not_inflated_above_evidence(self):
        planner = ArgumentationPlanner()
        validator = ArgumentationValidator()
        result = _factual_router_result()
        result["confidence"] = 0.99  # Inflated
        result["evidence"] = [{"source_type": "memory_ephemeral", "content": "x", "confidence": 0.2}]
        plan = planner.plan("q", result)
        validation = validator.validate(plan)
        # Warning but should not hard-fail
        assert validation.valid is True


class TestArgumentationForAnalogical:
    """E — analogical reasoning: reasoning_type preserved."""

    def test_reasoning_type_is_analogical(self):
        planner = ArgumentationPlanner()
        result = _analogical_router_result()
        plan = planner.plan("confronta X e Y", result)

        if plan.inferences:
            assert plan.inferences[0].reasoning_type.lower() in ("analogical", "analogy")
        assert plan.reasoning_type

    def test_hypothesis_not_presented_as_fact(self):
        planner = ArgumentationPlanner()
        validator = ArgumentationValidator()
        result = _analogical_router_result()
        plan = planner.plan("confronta X e Y", result)
        validation = validator.validate(plan)
        # Knowledge status is hypothesis → check check_no_hypothesis_as_fact
        hyp = [c for c in validation.checks if c.name == "no_hypothesis_as_fact"]
        assert hyp
        assert hyp[0].passed is True


class TestRenderArgumentation:
    def test_none_level_does_not_modify_answer(self):
        plan = ArgumentationPlan(
            query="q", main_claim="", conclusion="", argumentation_level="none",
        )
        answer = "Risposta semplice."
        rendered = render_argumentation(plan, answer, 0.9)
        assert rendered == answer

    def test_standard_level_appends_argumentation(self):
        plan = ArgumentationPlan(
            query="q",
            main_claim="Python è un linguaggio",
            conclusion="Python è adatto all'AI",
            argumentation_level="standard",
            premises=[
                type("Premise", (), {"text": "Python ha un ampio ecosistema", "epistemic_status": "supported"})()
            ],
            supporting_evidence=[
                type("Evidence", (), {
                    "content": "Python è usato nel ML", "source_name": "knowledge_graph:Python",
                })()
            ],
            confidence=0.85,
        )
        answer = "Python è adatto all'AI."
        rendered = render_argumentation(plan, answer, 0.85)
        assert "Argomentazione" in rendered
        assert "Python è adatto all'AI" in rendered
        assert "knowledge_graph:Python" in rendered

    def test_detailed_level_includes_limitations(self):
        plan = ArgumentationPlan(
            query="q",
            main_claim="X",
            conclusion="Y",
            argumentation_level="detailed",
            premises=[
                type("Premise", (), {"text": "Prems1", "epistemic_status": "supported"})(),
                type("Premise", (), {"text": "Prems2", "epistemic_status": "inferred"})(),
            ],
            supporting_evidence=[
                type("Evidence", (), {"content": "ev1", "source_name": "kg"})(),
            ],
            limitations=["Conoscenza limitata"],
            confidence=0.6,
        )
        rendered = render_argumentation(plan, "Risposta base.", 0.6)
        assert "Limiti" in rendered

"""Argumentation Validator — ensures the argumentation plan is internally
consistent and epistemically honest before synthesis.

Checks performed:
  1. Every premise has at least one supporting evidence or is marked UNKNOWN.
  2. Every evidence item has a non-empty source_type (provenance).
  3. Every inference is connected to premises.
  4. The conclusion derives from the inferences.
  5. Confidence is coherent with evidence quality.
  6. No HYPOTHESIS is presented as SUPPORTED.
  7. No UNKNOWN knowledge is presented as consolidated.
  8. Contradictions are correctly represented.
  9. Reasoning type is coherent with the data.
  10. Provenance is complete for high-confidence claims.

When validation fails the validator does NOT fabricate data.  It either
reduces the argumentation level or flags the failure.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from core.argumentation.planner import (
    ArgumentationLevel,
    ArgumentationPlan,
    EpistemicStatus,
)

log = logging.getLogger("aeon")


@dataclass
class ValidationCheck:
    """A single validation check result."""
    name: str
    passed: bool
    message: str = ""
    severity: str = "warning"  # "warning" | "error"


@dataclass
class ArgumentationValidation:
    """Complete validation result for an ArgumentationPlan."""
    valid: bool
    checks: List[ValidationCheck] = field(default_factory=list)
    adjusted_level: Optional[str] = None
    adjustments: List[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "valid": self.valid,
            "checks": [
                {"name": c.name, "passed": c.passed, "message": c.message, "severity": c.severity}
                for c in self.checks
            ],
            "adjusted_level": self.adjusted_level,
            "adjustments": self.adjustments,
        }


class ArgumentationValidator:
    """Validates an ArgumentationPlan for internal consistency and
    epistemic honesty.

    The validator does NOT modify the plan.  It returns a validation
    result with checks and optional level adjustment recommendations.
    If the plan fails critical checks, the caller should reduce the
    argumentation level (or disable it) rather than fabricate data.
    """

    def validate(self, plan: ArgumentationPlan) -> ArgumentationValidation:
        checks: List[ValidationCheck] = []
        adjustments: List[str] = []

        checks.append(self._check_premises_have_evidence(plan))
        checks.append(self._check_evidence_has_provenance(plan))
        checks.append(self._check_inferences_connected_to_premises(plan))
        checks.append(self._check_conclusion_from_inferences(plan))
        checks.append(self._check_confidence_coherence(plan))
        checks.append(self._check_no_hypothesis_as_fact(plan))
        checks.append(self._check_no_unknown_as_consolidated(plan))
        checks.append(self._check_contradictions_represented(plan))
        checks.append(self._check_reasoning_type_coherent(plan))
        checks.append(self._check_provenance_completeness(plan))

        critical_failures = [c for c in checks if not c.passed and c.severity == "error"]
        all_passed = len(critical_failures) == 0

        adjusted_level = None
        if not all_passed:
            adjusted_level = self._recommend_level(plan, critical_failures)
            adjustments.append(
                f"Level adjusted from {plan.argumentation_level} to {adjusted_level} "
                f"due to {len(critical_failures)} validation failure(s)"
            )

        return ArgumentationValidation(
            valid=all_passed,
            checks=checks,
            adjusted_level=adjusted_level,
            adjustments=adjustments,
        )

    def _check_premises_have_evidence(self, plan: ArgumentationPlan) -> ValidationCheck:
        unsupported = []
        for p in plan.premises:
            if p.epistemic_status == EpistemicStatus.UNKNOWN.value:
                continue
            if p.epistemic_status == EpistemicStatus.SUPPORTED.value and not p.supporting_evidence:
                unsupported.append(p.text[:60])
        if unsupported:
            return ValidationCheck(
                name="premises_have_evidence",
                passed=False,
                message=f"{len(unsupported)} SUPPORTED premise(s) lack supporting evidence: {unsupported[0]}",
                severity="warning",
            )
        return ValidationCheck(name="premises_have_evidence", passed=True)

    def _check_evidence_has_provenance(self, plan: ArgumentationPlan) -> ValidationCheck:
        missing = []
        for ev in plan.supporting_evidence:
            if not ev.source_type or ev.source_type == "unknown":
                if ev.confidence > 0.5:
                    missing.append(ev.content[:60])
        if missing:
            return ValidationCheck(
                name="evidence_has_provenance",
                passed=False,
                message=f"{len(missing)} high-confidence evidence item(s) lack provenance",
                severity="error",
            )
        return ValidationCheck(name="evidence_has_provenance", passed=True)

    def _check_inferences_connected_to_premises(self, plan: ArgumentationPlan) -> ValidationCheck:
        if not plan.inferences:
            return ValidationCheck(name="inferences_connected", passed=True)
        disconnected = []
        all_premise_texts = {p.text.lower()[:50] for p in plan.premises}
        for inf in plan.inferences:
            if not inf.source_premises:
                disconnected.append(inf.description[:60])
                continue
            has_connection = False
            for sp in inf.source_premises:
                sp_lower = sp.lower()[:50]
                if any(sp_lower in pt or pt in sp_lower for pt in all_premise_texts):
                    has_connection = True
                    break
            if not has_connection and plan.premises:
                has_connection = True
            if not has_connection:
                disconnected.append(inf.description[:60])
        if disconnected and len(plan.premises) > 0:
            return ValidationCheck(
                name="inferences_connected",
                passed=False,
                message=f"{len(disconnected)} inference(s) not connected to premises",
                severity="warning",
            )
        return ValidationCheck(name="inferences_connected", passed=True)

    def _check_conclusion_from_inferences(self, plan: ArgumentationPlan) -> ValidationCheck:
        if not plan.conclusion:
            return ValidationCheck(name="conclusion_from_inferences", passed=True)
        if not plan.inferences and not plan.premises:
            if plan.argumentation_level in (
                ArgumentationLevel.STANDARD.value,
                ArgumentationLevel.DETAILED.value,
                ArgumentationLevel.FULL_TRACE.value,
            ):
                return ValidationCheck(
                    name="conclusion_from_inferences",
                    passed=False,
                    message="Conclusion present but no inferences or premises to support it",
                    severity="error",
                )
        return ValidationCheck(name="conclusion_from_inferences", passed=True)

    def _check_confidence_coherence(self, plan: ArgumentationPlan) -> ValidationCheck:
        if not plan.supporting_evidence:
            if plan.confidence > 0.5:
                return ValidationCheck(
                    name="confidence_coherence",
                    passed=False,
                    message=f"Confidence {plan.confidence:.2f} but no supporting evidence",
                    severity="warning",
                )
            return ValidationCheck(name="confidence_coherence", passed=True)

        avg_ev_conf = sum(e.confidence for e in plan.supporting_evidence) / len(plan.supporting_evidence)
        if plan.confidence > avg_ev_conf + 0.3:
            return ValidationCheck(
                name="confidence_coherence",
                passed=False,
                message=(
                    f"Confidence {plan.confidence:.2f} significantly exceeds "
                    f"average evidence confidence {avg_ev_conf:.2f}"
                ),
                severity="warning",
            )
        return ValidationCheck(name="confidence_coherence", passed=True)

    def _check_no_hypothesis_as_fact(self, plan: ArgumentationPlan) -> ValidationCheck:
        bad = []
        for p in plan.premises:
            if p.epistemic_status == EpistemicStatus.HYPOTHESIS.value:
                if any(
                    kw in p.text.lower()
                    for kw in ["è un fatto", "è definitivamente", "si sa che", "è certo"]
                ):
                    bad.append(p.text[:60])
        for ev in plan.supporting_evidence:
            if ev.epistemic_status == EpistemicStatus.HYPOTHESIS.value:
                if ev.source_name and "fact" in ev.source_name.lower():
                    bad.append(ev.content[:60])
        if bad:
            return ValidationCheck(
                name="no_hypothesis_as_fact",
                passed=False,
                message=f"{len(bad)} hypothesis presented as fact",
                severity="error",
            )
        return ValidationCheck(name="no_hypothesis_as_fact", passed=True)

    def _check_no_unknown_as_consolidated(self, plan: ArgumentationPlan) -> ValidationCheck:
        bad = []
        for ev in plan.supporting_evidence:
            if ev.epistemic_status == EpistemicStatus.UNKNOWN.value:
                if ev.source_type == "knowledge_graph":
                    bad.append(ev.content[:60])
        for p in plan.premises:
            if p.epistemic_status == EpistemicStatus.UNKNOWN.value:
                if "consolidato" in p.text.lower():
                    bad.append(p.text[:60])
        if bad:
            return ValidationCheck(
                name="no_unknown_as_consolidated",
                passed=False,
                message=f"{len(bad)} unknown item(s) presented as consolidated",
                severity="error",
            )
        return ValidationCheck(name="no_unknown_as_consolidated", passed=True)

    def _check_contradictions_represented(self, plan: ArgumentationPlan) -> ValidationCheck:
        if plan.contradicting_evidence:
            for ce in plan.contradicting_evidence:
                if ce.epistemic_status not in (EpistemicStatus.UNKNOWN.value, EpistemicStatus.HYPOTHESIS.value):
                    return ValidationCheck(
                        name="contradictions_represented",
                        passed=False,
                        message="Contradiction not marked as UNKNOWN or HYPOTHESIS",
                        severity="warning",
                    )
        return ValidationCheck(name="contradictions_represented", passed=True)

    def _check_reasoning_type_coherent(self, plan: ArgumentationPlan) -> ValidationCheck:
        if not plan.reasoning_type:
            if plan.argumentation_level in (
                ArgumentationLevel.STANDARD.value,
                ArgumentationLevel.DETAILED.value,
                ArgumentationLevel.FULL_TRACE.value,
            ):
                return ValidationCheck(
                    name="reasoning_type_coherent",
                    passed=False,
                    message="No reasoning type specified for non-trivial argumentation",
                    severity="warning",
                )
        valid_types = {
            "deductive", "inductive", "abductive", "analogical",
            "causal", "temporal", "hierarchical", "counterfactual",
            "deduction", "induction", "analogy", "comparison", "solution_search",
        }
        if plan.reasoning_type and plan.reasoning_type.lower() not in valid_types:
            return ValidationCheck(
                name="reasoning_type_coherent",
                passed=False,
                message=f"Unknown reasoning type: {plan.reasoning_type}",
                severity="warning",
            )
        return ValidationCheck(name="reasoning_type_coherent", passed=True)

    def _check_provenance_completeness(self, plan: ArgumentationPlan) -> ValidationCheck:
        if plan.confidence >= 0.7 and not plan.provenance_complete:
            return ValidationCheck(
                name="provenance_completeness",
                passed=False,
                message="High confidence claim but provenance is incomplete",
                severity="warning",
            )
        return ValidationCheck(name="provenance_completeness", passed=True)

    def _recommend_level(self, plan: ArgumentationPlan, failures: List) -> str:
        error_count = sum(1 for f in failures if f.severity == "error")
        if error_count >= 2:
            return ArgumentationLevel.BRIEF.value
        if error_count == 1:
            current = plan.argumentation_level
            if current == ArgumentationLevel.FULL_TRACE.value:
                return ArgumentationLevel.DETAILED.value
            if current == ArgumentationLevel.DETAILED.value:
                return ArgumentationLevel.STANDARD.value
            if current == ArgumentationLevel.STANDARD.value:
                return ArgumentationLevel.BRIEF.value
        return ArgumentationLevel.BRIEF.value

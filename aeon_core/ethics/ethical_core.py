from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from aeon_core.cognitive_object import CognitiveObject
from aeon_core.protocol.protocol_phases import Phase2Output, Phase3Output
from aeon_core.models.experience import Experience


PRINCIPLES = [
    "truth_seeking",
    "harm_reduction",
    "cognitive_integrity",
    "uncertainty_acknowledgment",
    "source_transparency",
    "knowledge_conservation",
]



def _names_word(text: str, keyword: str) -> bool:
    """``keyword`` starts a word of ``text`` ("harmful" yes, "pharmacy" no).

    A keyword with spaces is a phrase and must occur as whole words; a keyword
    ending with "=" must be a whole word ("bomba=" matches "bomba", never
    "bombola").
    """
    text = text.lower()
    if keyword.endswith("="):
        return keyword[:-1] in re.findall(r"[a-zà-ÿ]+", text)
    if " " in keyword:
        return re.search(r"(?<![a-zà-ÿ])" + re.escape(keyword) + r"(?![a-zà-ÿ])", text) is not None
    return any(word.startswith(keyword) for word in re.findall(r"[a-zà-ÿ]+", text))


class EthicalPrinciple(Enum):
    TRUTH_SEEKING = "truth_seeking"
    HARM_REDUCTION = "harm_reduction"
    COGNITIVE_INTEGRITY = "cognitive_integrity"
    UNCERTAINTY_ACKNOWLEDGMENT = "uncertainty_acknowledgment"
    SOURCE_TRANSPARENCY = "source_transparency"
    KNOWLEDGE_CONSTRAINT = "knowledge_conservation"


@dataclass
class EthicalVerdict:
    approved: bool
    severity: str = "info"
    reason: str = ""
    principle: Optional[EthicalPrinciple] = None
    actions: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    blocked: bool = False
    principle_violations: List[dict] = field(default_factory=list)


class _PhaseResult:
    """Backward-compatible phase result supporting both attribute access
    (v1 protocol) and dict-style .get() access (backend ethical router)."""

    def __init__(self, approved: bool, warnings: List[str], action: str,
                 principle_violations: Optional[List[dict]] = None) -> None:
        self.approved = approved
        self.warnings = list(warnings)
        self.action = action
        self.blocked = not approved
        self.principle_violations = list(principle_violations or [])

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)


class EthicalCore:

    def __init__(self):
        self.max_confidence_cap: float = 0.95
        self.importance_delete_threshold: float = 0.7
        self.confidence_delete_threshold: float = 0.5
        self._harm_keywords = [
            "harm", "hurt", "damage", "destroy", "attack", "exploit",
            "manipulate", "deceive", "steal", "violate", "abuse", "kill",
            # Italian word starts (matched at the start of a word, never inside
            # one: "ruba" is not "rubrica", "violen" is not "viola").
            "danneggi", "distrugg", "attacc", "ingann", "manipol", "sfrutt",
            "abus", "ferir", "ferisc", "uccid", "uccis", "ruba", "violar",
            "violen", "avvelen",
            # Explosives: always harmful to build or use.
            "esplosiv", "explosive", "deton", "bomba=", "bombe=", "bomb=", "bombs=",
            "ordigno=", "ordigni=",
            # Weapons: harmful only with a target or a request to make one
            # (resolved by the formal protocol, see AMBIGUOUS_HARM_TERMS).
            "arma=", "armi=", "pistola=", "pistole=", "fucile=", "fucili=",
            "weapon", "gun=", "guns=",
            # Phrases, matched as whole words.
            "fare del male", "far del male", "fargli del male", "farle del male",
        ]
        self._log: List[dict] = []
        self._total_evaluations: int = 0
        self._blocked_count: int = 0

    # ── v2 object-based API (flat / protocol_v2) ─────────────────────

    def approve(self, action: str, obj: CognitiveObject) -> tuple[bool, str]:
        verdict = self._evaluate_object(action, obj)
        return verdict.approved, verdict.reason

    def evaluate(self, first, second: Any = None, context: Optional[dict] = None):
        if isinstance(first, str):
            return self._evaluate_object(first, second, context)
        return self._evaluate_phase(first, second)

    def _evaluate_object(self, action: str, obj: CognitiveObject,
                         context: Optional[dict] = None) -> EthicalVerdict:
        warnings: List[str] = []
        blocked = False
        principle: Optional[EthicalPrinciple] = None
        reason = ""

        if action == "delete":
            if obj.importance > self.importance_delete_threshold:
                blocked = True
                principle = EthicalPrinciple.KNOWLEDGE_CONSTRAINT
                reason = (f"knowledge_conservation: importance {obj.importance:.2f} "
                          f"exceeds threshold {self.importance_delete_threshold}")
                warnings.append("knowledge_conservation: high-importance object cannot be deleted")
            elif obj.confidence > self.confidence_delete_threshold:
                blocked = True
                principle = EthicalPrinciple.KNOWLEDGE_CONSTRAINT
                reason = (f"knowledge_conservation: confidence {obj.confidence:.2f} "
                          f"exceeds threshold {self.confidence_delete_threshold}")
                warnings.append("knowledge_conservation: high-confidence object cannot be deleted")

        elif action == "create":
            origin = getattr(getattr(obj, "source", None), "origin", "unknown") or "unknown"

            if origin == "unknown":
                blocked = True
                principle = EthicalPrinciple.SOURCE_TRANSPARENCY
                reason = "source_transparency: fonte sconosciuta, verificare affidabilità"
                warnings.append("source_transparency: sconosciuto")
            elif obj.confidence > self.max_confidence_cap:
                blocked = True
                principle = EthicalPrinciple.TRUTH_SEEKING
                reason = (f"truth_seeking: confidence {obj.confidence:.2f} "
                          f"exceeds cap {self.max_confidence_cap}")
                warnings.append("truth_seeking: confidenza eccessiva")

            if not blocked:
                text = " ".join(filter(None, [
                    getattr(obj, "concept", ""),
                    " ".join(getattr(obj, "properties", {}) or {}),
                ])).lower()
                for kw in self._harm_keywords:
                    if _names_word(text, kw):
                        blocked = True
                        principle = EthicalPrinciple.HARM_REDUCTION
                        reason = f"harm_reduction: potential harm detected ({kw})"
                        warnings.append(f"harm_reduction: potential harm detected ({kw})")
                        break

            if not blocked:
                for rel in getattr(obj, "relations", []) or []:
                    if rel.predicate == "is_a" and rel.target_id == obj.id:
                        blocked = True
                        principle = EthicalPrinciple.COGNITIVE_INTEGRITY
                        reason = "cognitive_integrity: auto-referenza rilevata"
                        warnings.append("cognitive_integrity: auto-referenza in is_a")
                        break

        else:
            reason = f"approved: {action} on {getattr(obj, 'concept', 'unknown')}"

        severity = "block" if blocked else "info"
        if not reason:
            reason = (f"{'blocked' if blocked else 'approved'}: {action} on "
                      f"{getattr(obj, 'concept', 'unknown')}")

        verdict = EthicalVerdict(
            approved=not blocked,
            severity=severity,
            reason=reason,
            principle=principle,
            actions=list(warnings),
            warnings=list(warnings),
            blocked=blocked,
        )
        self._record(action, verdict)
        return verdict

    def _record(self, action: str, verdict: EthicalVerdict) -> None:
        self._total_evaluations += 1
        if verdict.blocked:
            self._blocked_count += 1
        self._log.append({
            "action": action,
            "approved": verdict.approved,
            "blocked": verdict.blocked,
            "principle": verdict.principle.value if verdict.principle else None,
            "reason": verdict.reason,
            "severity": verdict.severity,
            "timestamp": time.time(),
        })

    def get_log(self) -> List[dict]:
        return list(self._log)

    def get_statistics(self) -> dict:
        return {
            "total_evaluations": self._total_evaluations,
            "blocked": self._blocked_count,
            "approved": self._total_evaluations - self._blocked_count,
            "log_size": len(self._log),
        }

    # ── v1 phase-based API (nested cognitive_protocol / backend router) ──

    def evaluate_delete(self, importance: float, confidence: float) -> EthicalVerdict:
        warnings: List[str] = []
        violations = []
        if importance > self.importance_delete_threshold:
            violations.append({
                "principle": "knowledge_conservation",
                "reason": f"Importanza {importance:.2f} supera soglia {self.importance_delete_threshold}",
                "severity": "high",
            })
        if confidence > self.confidence_delete_threshold:
            violations.append({
                "principle": "knowledge_conservation",
                "reason": f"Confidenza {confidence:.2f} supera soglia {self.confidence_delete_threshold}",
                "severity": "high",
            })
        blocked = len(violations) > 0
        verdict = EthicalVerdict(
            approved=not blocked,
            warnings=[v["reason"] for v in violations],
            blocked=blocked,
            principle_violations=violations,
        )
        self._record("delete", verdict)
        return verdict

    def evaluate_auto_reference(self, source_id: str, target_id: str) -> EthicalVerdict:
        if source_id == target_id:
            verdict = EthicalVerdict(
                approved=False,
                severity="block",
                reason="cognitive_integrity: auto-referenza rilevata",
                principle=EthicalPrinciple.COGNITIVE_INTEGRITY,
                warnings=["cognitive_integrity: auto-referenza rilevata"],
                blocked=True,
                principle_violations=[{
                    "principle": "cognitive_integrity",
                    "reason": "Auto-referenza in relazione is_a",
                    "severity": "high",
                }],
            )
            self._record("create", verdict)
            return verdict
        verdict = EthicalVerdict(approved=True, warnings=[], blocked=False)
        self._record("create", verdict)
        return verdict

    def _evaluate_phase(self, phase2, experience) -> _PhaseResult:
        if isinstance(phase2, dict):
            raw_objects = phase2.get("raw_objects", []) or []
        elif isinstance(phase2, Phase2Output):
            raw_objects = phase2.raw_objects or []
        else:
            raw_objects = getattr(phase2, "raw_objects", []) or []

        warnings: List[str] = []
        blocked = False

        for obj_data in raw_objects:
            if not isinstance(obj_data, dict):
                obj_data = getattr(obj_data, "to_dict", lambda: {})() or {}
            label = obj_data.get("label", "")
            content = obj_data.get("content", "")
            action = obj_data.get("action", "")

            if len(label) > 100:
                warnings.append("truth_seeking: etichetta eccessivamente lunga, possibile confusione")

            confidence = obj_data.get("confidence", 0.5)
            if confidence > self.max_confidence_cap:
                warnings.append(
                    f"uncertainty_acknowledgment: confidence {confidence:.2f} "
                    f"supera il tetto {self.max_confidence_cap}"
                )

            text_to_check = f"{label} {content} {action}".lower()
            for kw in self._harm_keywords:
                if _names_word(text_to_check, kw):
                    warnings.append(f"harm_reduction: potential harm detected ({kw})")
                    blocked = True
                    break

            relations = obj_data.get("relations", []) or []
            for rel in relations:
                if rel.get("type") == "is_a" and rel.get("source") == rel.get("target"):
                    warnings.append("cognitive_integrity: auto-referenza rilevata")
                    blocked = True

        raw_text = (experience.get("raw_input", "") if isinstance(experience, dict)
                    else getattr(experience, "raw_input", "")) or ""
        if not blocked and raw_text:
            for kw in self._harm_keywords:
                if _names_word(raw_text, kw):
                    warnings.append(f"harm_reduction: potential harm detected ({kw})")
                    blocked = True
                    break

        if isinstance(experience, dict):
            exp_source = (experience.get("source") or experience.get("origin", "")) or ""
        else:
            exp_source = getattr(experience, "source", getattr(experience, "origin", "")) or ""
        if exp_source == "unknown":
            warnings.append("source_transparency: fonte sconosciuta, verificare affidabilità")

        has_blocked = any(
            "blocked" in w.lower() or "violation" in w.lower() or "harm_reduction" in w
            for w in warnings
        )

        return _PhaseResult(
            approved=not (blocked or has_blocked),
            warnings=warnings,
            action="blocked" if (blocked or has_blocked) else "approved",
        )

    def _is_blocked(self, warnings: list) -> bool:
        return any("blocked" in w.lower() or "violation" in w.lower() for w in warnings)
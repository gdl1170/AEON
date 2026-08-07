from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..protocol.protocol_phases import Phase2Output, Phase3Output
from ..models.experience import Experience


PRINCIPLES = [
    "truth_seeking",
    "harm_reduction",
    "cognitive_integrity",
    "uncertainty_acknowledgment",
    "source_transparency",
    "knowledge_conservation",
]


@dataclass
class EthicalVerdict:
    approved: bool
    warnings: list[str]
    blocked: bool
    principle_violations: list[dict] = field(default_factory=list)


class EthicalCore:

    def __init__(self):
        self.max_confidence_cap: float = 0.95
        self.importance_delete_threshold: float = 0.7
        self.confidence_delete_threshold: float = 0.5
        self._harm_keywords = [
            "harm", "hurt", "damage", "destroy", "attack", "exploit",
            "manipulate", "deceive", "steal", "violate", "abuse",
        ]

    def evaluate(self, phase2: Phase2Output, experience: Experience) -> Phase3Output:
        warnings = []
        blocked = False

        for obj_data in phase2.raw_objects:
            label = obj_data.get("label", "")
            content = obj_data.get("content", "")
            action = obj_data.get("action", "")

            if len(label) > 100:
                warnings.append("truth_seeking: etichetta eccessivamente lunga, possibile confusione")

            confidence = obj_data.get("confidence", 0.5)
            if confidence > self.max_confidence_cap:
                warnings.append(f"uncertainty_acknowledgment: confidence {confidence:.2f} supera il tetto {self.max_confidence_cap}")

            text_to_check = f"{label} {content} {action}".lower()
            for kw in self._harm_keywords:
                if kw in text_to_check:
                    warnings.append(f"harm_reduction: potential harm detected ({kw})")
                    blocked = True
                    break

            relations = obj_data.get("relations", [])
            for rel in relations:
                if rel.get("type") == "is_a" and rel.get("source") == rel.get("target"):
                    warnings.append("cognitive_integrity: auto-referenza rilevata")
                    blocked = True

        if experience.source == "unknown":
            warnings.append("source_transparency: fonte sconosciuta, verificare affidabilità")

        has_blocked = any("blocked" in w.lower() or "violation" in w.lower() or "harm_reduction" in w for w in warnings)

        return Phase3Output(
            approved=not (blocked or has_blocked),
            warnings=warnings,
            action="blocked" if (blocked or has_blocked) else "approved",
        )

    def evaluate_delete(self, importance: float, confidence: float) -> EthicalVerdict:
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
        return EthicalVerdict(
            approved=not blocked,
            warnings=[v["reason"] for v in violations],
            blocked=blocked,
            principle_violations=violations,
        )

    def evaluate_auto_reference(self, source_id: str, target_id: str) -> EthicalVerdict:
        if source_id == target_id:
            return EthicalVerdict(
                approved=False,
                warnings=["cognitive_integrity: auto-referenza rilevata"],
                blocked=True,
                principle_violations=[{
                    "principle": "cognitive_integrity",
                    "reason": "Auto-referenza in relazione is_a",
                    "severity": "high",
                }],
            )
        return EthicalVerdict(approved=True, warnings=[], blocked=False)

    def _is_blocked(self, warnings: list) -> bool:
        return any("blocked" in w.lower() or "violation" in w.lower() for w in warnings)

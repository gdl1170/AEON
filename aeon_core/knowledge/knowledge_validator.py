from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject, ObjectType
from ..models.knowledge_graph import KnowledgeGraph


@dataclass
class ConflictInfo:
    existing_id: str = ""
    existing_label: str = ""
    candidate_label: str = ""
    similarity: float = 0.0
    property_conflicts: list[str] = field(default_factory=list)
    severity: str = "low"


@dataclass
class ValidationResult:
    approved: bool = False
    confidence: float = 0.5
    adjusted_confidence: float = 0.5
    conflicts: list[ConflictInfo] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    recommendation: str = ""

    def to_dict(self) -> dict:
        return {
            "approved": self.approved,
            "confidence": self.confidence,
            "adjusted_confidence": self.adjusted_confidence,
            "conflicts_count": len(self.conflicts),
            "warnings_count": len(self.warnings),
            "recommendation": self.recommendation,
        }


@dataclass
class ValidationStats:
    total_validated: int = 0
    total_approved: int = 0
    total_rejected: int = 0
    total_warnings: int = 0
    average_confidence: float = 0.0


class KnowledgeValidator:

    def __init__(self):
        self.max_conflict_similarity: float = 0.85
        self.min_source_reliability: float = 0.2
        self.auto_approve_threshold: float = 0.7

    def validate(
        self,
        candidate: CognitiveObject,
        graph: KnowledgeGraph,
        source_reliability: float = 0.5,
    ) -> ValidationResult:
        warnings: list[str] = []
        conflicts: list[ConflictInfo] = []

        base_confidence = candidate.confidence
        adjusted = base_confidence

        if source_reliability < self.min_source_reliability:
            adjusted *= 0.7
            warnings.append(f"Affidabilità fonte bassa ({source_reliability:.2f})")

        existing = graph.find_by_label(candidate.label, exact=True)
        for existing_obj in existing:
            sim = candidate.similarity(existing_obj)
            if sim > self.max_conflict_similarity:
                property_conflicts = []
                shared_keys = set(candidate.properties) & set(existing_obj.properties)
                for key in shared_keys:
                    if candidate.properties[key] != existing_obj.properties[key]:
                        property_conflicts.append(key)
                severity = "high" if property_conflicts else "low"
                conflicts.append(ConflictInfo(
                    existing_id=existing_obj.object_id,
                    existing_label=existing_obj.label,
                    candidate_label=candidate.label,
                    similarity=sim,
                    property_conflicts=property_conflicts,
                    severity=severity,
                ))
                if property_conflicts:
                    adjusted *= 0.6
                    warnings.append(f"Conflitto proprietà con '{existing_obj.label}': {property_conflicts}")
                elif sim > 0.95:
                    adjusted *= 0.3
                    warnings.append(f"Duplicato quasi perfetto di '{existing_obj.label}' (sim={sim:.2f})")
                else:
                    adjusted *= 0.8
                    warnings.append(f"Similarità alta con '{existing_obj.label}' ({sim:.2f})")

        if not candidate.label or len(candidate.label) < 2:
            adjusted *= 0.5
            warnings.append("Etichetta troppo corta o vuota")

        if candidate.object_type == ObjectType.CONCEPT:
            if len(candidate.label.split()) > 8:
                adjusted *= 0.85
                warnings.append("Concetto con etichetta lunga, potrebbe essere composto")

        approved = adjusted >= self.auto_approve_threshold or (
            adjusted >= 0.4 and source_reliability >= 0.6
        )

        if conflicts and any(c.severity == "high" for c in conflicts):
            approved = False

        recommendation = ""
        if approved:
            recommendation = f"Integrare con confidenza {adjusted:.2f}"
        elif adjusted < 0.3:
            recommendation = "Rifiutare: confidenza troppo bassa"
        elif conflicts:
            recommendation = f"Riesaminare: {len(conflicts)} conflitto/i rilevato/i"
        else:
            recommendation = "Richiedere validazione supplementare"

        return ValidationResult(
            approved=approved,
            confidence=base_confidence,
            adjusted_confidence=max(0.05, min(0.95, adjusted)),
            conflicts=conflicts,
            warnings=warnings,
            recommendation=recommendation,
        )

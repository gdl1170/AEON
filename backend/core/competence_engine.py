from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.knowledge_levels import (
    COGNITIVE_LEVEL_COMPETENCE,
    consolidation_pct,
    level_rank,
)


# ── Competence kinds (spec v6.0 section 11) ──
COMPETENCE_EXPLAIN = "spiegare"
COMPETENCE_CODE = "scrivere_codice"
COMPETENCE_DEBUG = "debugging"
COMPETENCE_TEACH = "insegnare"
COMPETENCE_EXERCISES = "creare_esercizi"
COMPETENCE_DOCS = "scrivere_documentazione"
COMPETENCE_TUTORIAL = "creare_tutorial"

DEFAULT_COMPETENCE_KINDS = [
    COMPETENCE_EXPLAIN,
    COMPETENCE_CODE,
    COMPETENCE_DEBUG,
    COMPETENCE_TEACH,
    COMPETENCE_EXERCISES,
    COMPETENCE_DOCS,
    COMPETENCE_TUTORIAL,
]

# Minimum consolidation percentage for a competence to be usable
COMPETENCE_THRESHOLD = 60.0

# What each competence requires (level of evidence)
_COMPETENCE_REQUIREMENTS: Dict[str, Dict[str, float]] = {
    COMPETENCE_EXPLAIN: {"definition": 1.0, "concepts": 3, "examples": 1},
    COMPETENCE_CODE: {"procedures": 1, "examples": 1},
    COMPETENCE_DEBUG: {"procedures": 1, "concepts": 3},
    COMPETENCE_TEACH: {"concepts": 5, "relations": 2, "procedures": 1},
    COMPETENCE_EXERCISES: {"concepts": 4, "examples": 2},
    COMPETENCE_DOCS: {"concepts": 3, "definition": 1.0},
    COMPETENCE_TUTORIAL: {"concepts": 5, "relations": 3, "procedures": 1},
}


@dataclass
class CompetenceRecord:
    domain: str
    competence: str
    level: float = 0.0
    available: bool = False
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "competence": self.competence,
            "level": round(float(self.level), 1),
            "available": self.available,
            "evidence": self.evidence,
        }


class CompetenceEngine:
    """Evaluates which competencies AEON really holds for a domain.

    A competence is not checked by the existence of the word "corso": it is
    derived from consolidation level + evidence (concepts, relations,
    procedures, examples) (spec v6.0 sections 10-11).
    """

    def __init__(self, threshold: float = COMPETENCE_THRESHOLD) -> None:
        self._threshold = threshold

    def evaluate(self, domain: str, profile) -> List[CompetenceRecord]:
        """Evaluate all competencies for a domain from its KnowledgeProfile."""
        records = []
        evidence = self._collect_evidence(profile)
        for kind in DEFAULT_COMPETENCE_KINDS:
            level = self._score(kind, profile, evidence)
            available = level >= self._threshold and profile.confidence > 0.3
            records.append(CompetenceRecord(
                domain=domain,
                competence=kind,
                level=round(level, 1),
                available=available,
                evidence=evidence,
            ))
        return records

    def can_do(self, domain: str, profile, competence: str = COMPETENCE_EXPLAIN) -> Dict[str, Any]:
        """Check a single competence with an explicit consolidation threshold."""
        for record in self.evaluate(domain, profile):
            if record.competence == competence:
                return {
                    "domain": domain,
                    "competence": competence,
                    "available": record.available,
                    "level": record.level,
                    "threshold": self._threshold,
                    "consolidation": profile.consolidation if hasattr(profile, "consolidation") else profile.confidence * 100,
                }
        return {
            "domain": domain,
            "competence": competence,
            "available": False,
            "level": 0.0,
            "threshold": self._threshold,
            "consolidation": profile.confidence * 100,
        }

    # ── internals ──

    @staticmethod
    def _collect_evidence(profile) -> Dict[str, Any]:
        concepts = getattr(profile, "related_concepts", None) or []
        if not concepts and hasattr(profile, "concepts"):
            concepts = profile.concepts
        sources = getattr(profile, "sources", None) or []
        procedures = [s for s in sources if s.get("type") == "procedura"]
        examples = getattr(profile, "examples", None) or []
        relations = getattr(profile, "relations", None) or []
        return {
            "concepts": list(concepts),
            "relations": list(relations),
            "procedures": procedures,
            "examples": list(examples),
            "definition": bool(getattr(profile, "definition", "")),
            "sources_count": len(sources),
        }

    @staticmethod
    def _count(evidence: Dict[str, Any], key: str) -> float:
        value = evidence.get(key)
        if isinstance(value, bool):
            return 1.0 if value else 0.0
        if isinstance(value, (list, tuple, set)):
            return float(len(value))
        return float(value or 0.0)

    def _score(self, kind: str, profile, evidence: Dict[str, Any]) -> float:
        reqs = _COMPETENCE_REQUIREMENTS.get(kind, {})
        if not reqs:
            return 0.0
        base = (getattr(profile, "consolidation", None)
                if hasattr(profile, "consolidation")
                else consolidation_pct(profile.confidence))
        satisfied = 0.0
        total = 0.0
        for key, needed in reqs.items():
            total += 1.0
            got = self._count(evidence, key)
            if got >= needed:
                satisfied += 1.0
        if total == 0:
            return 0.0
        coverage = satisfied / total
        return round(base * (0.6 + 0.4 * coverage), 1)

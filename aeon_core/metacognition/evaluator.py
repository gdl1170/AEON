from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from aeon_core.cognitive_object import CognitiveObject, ObjectType


@dataclass
class EvaluationReport:
    conclusion: str = ""
    confidence: float = 0.5
    importance: float = 0.5
    sources: List[dict] = field(default_factory=list)
    uncertainty: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    knowledge_level: str = "hypothesis"


class MetacognitiveEvaluator:
    def __init__(self):
        self._history: List[dict] = []

    def evaluate(self, obj: CognitiveObject, context: Optional[dict] = None) -> Dict[str, Any]:
        report = EvaluationReport(
            conclusion=f"evaluation of {obj.concept}",
            sources=self._assess_sources(obj),
            conflicts=self._detect_self_conflicts(obj),
        )
        source_conf = self._source_confidence(obj)
        structural_conf = self._structural_confidence(obj)
        temporal_conf = self._temporal_confidence(obj)
        report.confidence = round(0.5 * source_conf + 0.3 * structural_conf + 0.2 * temporal_conf, 4)
        report.importance = round(0.4 * self._concept_centrality(obj) + 0.3 * obj.confidence
                                  + 0.3 * (obj.access_count / (obj.access_count + 5)), 4)
        report.uncertainty = self._assess_uncertainty(obj, report)
        report.knowledge_level = self._classify_knowledge(obj, report)
        report.gaps = self._assess_gaps(obj)

        self._history.append({
            "object_id": obj.id, "concept": obj.concept,
            "confidence": report.confidence, "knowledge_level": report.knowledge_level,
            "timestamp": time.time(),
        })
        return {
            "confidence": report.confidence, "importance": report.importance,
            "sources": report.sources, "uncertainty": report.uncertainty,
            "conflicts": report.conflicts, "knowledge_level": report.knowledge_level,
            "gaps": report.gaps,
        }

    def _source_confidence(self, obj: CognitiveObject) -> float:
        origin_map = {"text_input": 0.5, "inference": 0.6, "merge": 0.7, "user": 0.8, "verified_knowledge": 0.95}
        base = origin_map.get(obj.source.origin, 0.5)
        access_boost = min(obj.access_count * 0.05, 0.3)
        evo_boost = min(len([e for e in obj.evolution_history if e.event_type in ("merged", "verified")]) * 0.1, 0.2)
        return min(base + access_boost + evo_boost, 1.0)

    def _structural_confidence(self, obj: CognitiveObject) -> float:
        score = 0.3
        if obj.properties:
            score += min(len(obj.properties) * 0.1, 0.3)
        if obj.relations:
            score += min(len(obj.relations) * 0.08, 0.2)
        if obj.evolution_history:
            score += min(len(obj.evolution_history) * 0.05, 0.2)
        return min(score, 1.0)

    def _temporal_confidence(self, obj: CognitiveObject) -> float:
        age = time.time() - obj.creation_time
        if age < 60:
            return 0.3
        if age < 3600:
            return 0.5
        if age < 86400:
            return 0.7
        return 0.9

    def _concept_centrality(self, obj: CognitiveObject) -> float:
        return min(len(obj.relations) * 0.15, 0.8)

    def _assess_sources(self, obj: CognitiveObject) -> List[dict]:
        sources = [{"origin": obj.source.origin, "timestamp": obj.source.timestamp or obj.creation_time,
                    "raw_text": obj.source.raw_text[:100] if obj.source.raw_text else ""}]
        for ev in obj.evolution_history:
            if ev.event_type == "merged":
                sources.append({"origin": "merge", "timestamp": ev.timestamp, "description": ev.description[:100]})
        return sources

    def _detect_self_conflicts(self, obj: CognitiveObject) -> List[str]:
        conflicts = []
        props_seen: Dict[str, Any] = {}
        for k, v in obj.properties.items():
            if k in props_seen and props_seen[k] != v:
                conflicts.append(f"{obj.concept}: property '{k}' has conflicting values ({props_seen[k]} vs {v})")
            props_seen[k] = v
        return conflicts

    def _assess_uncertainty(self, obj: CognitiveObject, report: EvaluationReport) -> List[str]:
        uncertainty = []
        if report.confidence < 0.3:
            uncertainty.append("Confidenza molto bassa — necessaria verifica")
        elif report.confidence < 0.6:
            uncertainty.append("Confidenza moderata — potrebbe essere impreciso")
        if obj.source.origin == "text_input" and not obj.source.raw_text:
            uncertainty.append("Fonte non documentata — impossibile verificare origine")
        if not obj.relations:
            uncertainty.append("Oggetto isolato — nessuna relazione ontologica")
        if obj.type in (ObjectType.HYPOTHESIS, ObjectType.DEDUCTION):
            uncertainty.append("Conoscenza non direttamente osservata")
        return uncertainty

    def _classify_knowledge(self, obj: CognitiveObject, report: EvaluationReport) -> str:
        if report.conflicts:
            return "contradictory"
        if report.confidence >= 0.8 and obj.access_count >= 5:
            return "consolidated"
        if report.confidence >= 0.6 and obj.access_count >= 2:
            return "validated"
        if obj.type == ObjectType.DEDUCTION:
            return "inferred"
        return "hypothesis"

    def _assess_gaps(self, obj: CognitiveObject) -> List[str]:
        gaps = []
        if obj.type == ObjectType.CONCEPT and not obj.properties:
            gaps.append(f"{obj.concept}: nessuna proprietà associata")
        if obj.type == ObjectType.CONCEPT and not obj.relations:
            gaps.append(f"{obj.concept}: nessuna relazione con altri concetti")
        return gaps

    def detect_conflicts(self, objects: List[CognitiveObject]) -> List[str]:
        conflicts: List[str] = []
        fact_map: Dict[str, List[CognitiveObject]] = {}
        for obj in objects:
            sub = obj.properties.get("subject", "").lower()
            if sub:
                fact_map.setdefault(sub, []).append(obj)
        for subject, facts in fact_map.items():
            for i in range(len(facts)):
                for j in range(i + 1, len(facts)):
                    a, b = facts[i], facts[j]
                    pa = a.properties.get("predicate")
                    pb = b.properties.get("predicate")
                    if pa and pb and pa == pb:
                        va = a.properties.get("value")
                        vb = b.properties.get("value")
                        if va is not None and vb is not None and va != vb:
                            conflicts.append(f"CONFLICT: {subject}.{pa} = {va} (conf={a.confidence}) vs {vb} (conf={b.confidence})")
        return conflicts

    def assess_gaps(self, text: str, objects: List[CognitiveObject]) -> List[str]:
        gaps: List[str] = []
        known_concepts = {o.concept.lower() for o in objects}
        words = set(re.findall(r'\b[a-zàèéìòù]{4,}\b', text.lower()))
        stop_words = {"dello", "della", "degli", "delle", "questo", "quello", "nella", "nello", "sulla", "sullo"}
        for w in words - known_concepts - stop_words:
            if w not in known_concepts:
                gaps.append(f"GAP: '{w}' menzionato ma non rappresentato")
        return gaps

    def get_history(self) -> List[dict]:
        return self._history[-100:]

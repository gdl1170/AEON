from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Optional

from ..models.cognitive_object import CognitiveObject
from ..models.cognitive_state import CognitiveState
from ..models.knowledge_graph import KnowledgeGraph
from ..models.memory import Memory
from ..models.identity import Identity
from ..belief.belief_state import BeliefState
from ..understanding.understanding_state import UnderstandingState, UnderstandingLevel, ObjectUnderstanding
from ..understanding.understanding_evaluator import UnderstandingEvaluator
from ..understanding.explanation_tracker import ExplanationTracker

from .knowledge_state import KnowledgeState, KnowledgeProfile
from .knowledge_gap import KnowledgeGap, detect_knowledge_gaps
from .domain_classifier import DomainClassifier
from .consolidation_manager import ConsolidationManager, KnowledgeLevel


@dataclass
class SelfKnowledge:
    identity_label: str = ""
    identity_stability: float = 1.0
    capabilities: list[str] = field(default_factory=lambda: [
        "linguaggio", "ragionamento", "apprendimento", "memoria",
        "curiosità", "riflessione", "astrazione",
    ])
    limitations: list[str] = field(default_factory=list)
    learning_history_count: int = 0
    knowledge_profile: Optional[dict] = None
    confidence_profile: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "identity_label": self.identity_label,
            "identity_stability": self.identity_stability,
            "capabilities": self.capabilities,
            "limitations": self.limitations,
            "learning_history": self.learning_history_count,
            "knowledge_profile": self.knowledge_profile,
            "confidence_profile": self.confidence_profile,
        }


@dataclass
class AwarenessReport:
    consolidated: list[dict] = field(default_factory=list)
    partial: list[dict] = field(default_factory=list)
    uncertain: list[dict] = field(default_factory=list)
    gaps: list[KnowledgeGap] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    profile: Optional[KnowledgeProfile] = None
    self_knowledge: Optional[SelfKnowledge] = None
    summary: str = ""

    def format(self) -> str:
        lines = ["Il mio stato cognitivo contiene:\n"]
        p = self.profile
        if p:
            lines.append(f"Conoscenza consolidata:")
            lines.append(f"- {p.consolidated} CognitiveObject consolidati")
            lines.append(f"- {p.validated} validati")
            lines.append(f"- {p.structured} strutturati")
            lines.append(f"- {p.total_objects} oggetti cognitivi totali")
            lines.append(f"- domini: {', '.join(self.domains[:7])}")
            lines.append("")
        if self.partial:
            lines.append("Conoscenza parziale:")
            for item in self.partial[:5]:
                lines.append(f"- {item.get('label', '?')} (conf: {item.get('confidence', 0):.2f})")
            lines.append("")
        if self.uncertain:
            lines.append("Conoscenza incerta:")
            for item in self.uncertain[:5]:
                lines.append(f"- {item.get('label', '?')} (conf: {item.get('confidence', 0):.2f})")
            lines.append("")
        if self.gaps:
            lines.append("Lacune conosciute:")
            for gap in self.gaps[:5]:
                lines.append(f"- {gap.description}")
        return "\n".join(lines)


class KnowledgeAwareness:

    def __init__(
        self,
        objects: dict[str, CognitiveObject],
        graph: KnowledgeGraph,
        state: CognitiveState,
        memory: Memory,
        identity: Identity,
        consolidation: ConsolidationManager,
        belief_state: BeliefState = None,
        understanding_state: UnderstandingState = None,
    ):
        self.objects = objects
        self.graph = graph
        self.state = state
        self.memory = memory
        self.identity = identity
        self.consolidation = consolidation
        self.belief_state = belief_state or BeliefState()
        self.understanding_state = understanding_state or UnderstandingState()
        self.understanding_evaluator = UnderstandingEvaluator(self.understanding_state)
        self.explanation_tracker = ExplanationTracker()
        self.knowledge_state = KnowledgeState()
        self.domain_classifier = DomainClassifier()
        self.self_knowledge = SelfKnowledge()

    def update(self):
        gaps = detect_knowledge_gaps(self.objects, self.graph, self.state)
        self.knowledge_state.build(self.objects, self.graph, self.state, self.memory, gaps)

        for obj in self.objects.values():
            if obj.domain == "general" and obj.label:
                detected = self.domain_classifier.classify(obj)
                if detected != "general":
                    obj.domain = detected

        self._update_self_knowledge(gaps)

    def what_do_i_know(self) -> AwarenessReport:
        self.update()
        report = AwarenessReport()
        report.profile = self.knowledge_state.profile
        report.domains = self.knowledge_state.domains
        report.gaps = self.knowledge_state.gaps
        report.self_knowledge = self.self_knowledge

        all_objects = list(self.objects.values())
        for obj in all_objects:
            entry = {"label": obj.label, "confidence": obj.confidence,
                     "domain": obj.domain, "level": obj.knowledge_level}
            if obj.knowledge_level in ("consolidated", "validated"):
                report.consolidated.append(entry)
            elif obj.knowledge_level in ("extracted", "referenced", "structured"):
                report.partial.append(entry)
            if obj.confidence < 0.4:
                report.uncertain.append(entry)

        report.summary = (
            f"Conosco {len(all_objects)} oggetti cognitivi in "
            f"{len(report.domains)} domini. "
            f"Confidenza media: {self.state.average_confidence:.2f}. "
            f"{len(report.gaps)} lacune identificate."
        )
        return report

    def what_do_i_not_know(self) -> list[KnowledgeGap]:
        self.update()
        return self.knowledge_state.gaps

    def knowledge_by_domain(self, domain: str) -> list[CognitiveObject]:
        return [o for o in self.objects.values() if o.domain == domain]

    def knowledge_confidence(self) -> dict:
        confs = [o.confidence for o in self.objects.values()]
        if not confs:
            return {"mean": 0.0, "min": 0.0, "max": 0.0, "distribution": {}}
        dist = {"<0.2": 0, "0.2-0.4": 0, "0.4-0.6": 0, "0.6-0.8": 0, "0.8-1.0": 0}
        for c in confs:
            if c < 0.2: dist["<0.2"] += 1
            elif c < 0.4: dist["0.2-0.4"] += 1
            elif c < 0.6: dist["0.4-0.6"] += 1
            elif c < 0.8: dist["0.6-0.8"] += 1
            else: dist["0.8-1.0"] += 1
        return {"mean": sum(confs)/len(confs), "min": min(confs),
                "max": max(confs), "distribution": dist}

    def knowledge_about(self, source_id: str) -> dict:
        level = self.consolidation.knowledge_level(source_id)
        related = [o for o in self.objects.values()
                   if o.source and o.source.source_id == source_id]
        return {
            "source_id": source_id,
            "knowledge_level": level.value,
            "objects_count": len(related),
            "average_confidence": sum(o.confidence for o in related) / max(len(related), 1),
        }

    def estimate_confidence(self, obj: CognitiveObject) -> float:
        source_reliability = obj.source.reliability if obj.source else 0.5
        validation_factor = 1.0 if obj.knowledge_level in ("validated", "consolidated") else 0.7
        age_factor = max(0.5, 1.0 - (time.time() - obj.created) / (86400 * 30))
        usage_factor = min(1.0, 0.3 + obj.access_count * 0.1)
        return (
            obj.confidence * 0.3 +
            source_reliability * 0.2 +
            validation_factor * 0.2 +
            age_factor * 0.15 +
            usage_factor * 0.15
        )

    def what_do_i_understand(self) -> str:
        if not self.understanding_state.objects:
            return "Nessuna valutazione di comprensione disponibile."
        levels = self.understanding_state.level_distribution()
        avg = self.understanding_state.average_level()
        lines = [
            "Valutazione della comprensione:\n",
            f"Livello medio: {avg:.2f}",
            f"Oggetti valutati: {self.understanding_state.stats()['total']}",
            "",
        ]
        for lvl_val, count in sorted(levels.items()):
            label = UnderstandingLevel(lvl_val).name
            if count > 0:
                lines.append(f"- {label}: {count}")
        gaps = self.understanding_evaluator.find_understanding_gaps(self.objects)
        if gaps:
            lines.append("")
            lines.append(f"Lacune identificate: {len(gaps)}")
            for g in gaps[:3]:
                lines.append(f"- {g.get('label', '?')}: {g['gap']}")
        return "\n".join(lines)

    def what_do_i_only_know(self) -> list[dict]:
        results = []
        for obj in self.objects.values():
            ou = self.understanding_state.get(obj.object_id)
            ul = ou.understanding_level.value if ou else 0
            if obj.knowledge_level in ("consolidated", "validated") and ul < 3:
                results.append({
                    "object_id": obj.object_id,
                    "label": obj.label,
                    "knowledge_level": obj.knowledge_level,
                    "understanding_level": ul,
                    "gap": "structured_or_above",
                })
        return results

    def understanding_gaps(self) -> list[dict]:
        return self.understanding_evaluator.find_understanding_gaps(self.objects)

    def _update_self_knowledge(self, gaps: list[KnowledgeGap]):
        self.self_knowledge.identity_label = self.identity.label
        self.self_knowledge.identity_stability = self.identity.stability()
        self.self_knowledge.learning_history_count = self.state.total_experiences
        self.self_knowledge.knowledge_profile = self.knowledge_state.profile.to_dict()
        self.self_knowledge.confidence_profile = self.knowledge_confidence()

        limitations = []
        if self.state.average_confidence < 0.4:
            limitations.append("confidenza media bassa")
        if len(gaps) > 5:
            limitations.append(f"{len(gaps)} lacune di conoscenza")
        if self.state.knowledge_gaps_count > 10:
            limitations.append("molte lacune identificate")
        if not limitations:
            limitations.append("in fase di crescita")

        u_gaps = len(self.understanding_evaluator.find_understanding_gaps(self.objects))
        if u_gaps > 3:
            limitations.append(f"{u_gaps} lacune di comprensione")
        self.self_knowledge.limitations = limitations

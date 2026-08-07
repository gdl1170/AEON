from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from typing import Optional
from ..models.cognitive_object import CognitiveObject, ObjectType
from ..models.cognitive_state import CognitiveState
from ..models.knowledge_graph import KnowledgeGraph


@dataclass
class KnowledgeGap:
    gap_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    domain: str = ""
    description: str = ""
    importance: float = 0.5
    urgency: float = 0.5
    gap_type: str = ""
    suggested_action: str = ""
    related_objects: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "gap_id": self.gap_id,
            "domain": self.domain,
            "description": self.description,
            "importance": self.importance,
            "urgency": self.urgency,
            "type": self.gap_type,
            "suggested_action": self.suggested_action,
        }


GAP_MIN_OBJECTS_PER_DOMAIN = 3
GAP_MIN_CONFIDENCE = 0.4
GAP_ISOLATION_THRESHOLD = 0.1


def detect_knowledge_gaps(
    objects: dict[str, CognitiveObject],
    graph: KnowledgeGraph,
    state: CognitiveState,
) -> list[KnowledgeGap]:
    gaps: list[KnowledgeGap] = []
    all_objects = list(objects.values())

    domain_counts: dict[str, int] = {}
    for obj in all_objects:
        dom = obj.domain or "general"
        domain_counts[dom] = domain_counts.get(dom, 0) + 1

    for dom, count in domain_counts.items():
        if count < GAP_MIN_OBJECTS_PER_DOMAIN and dom != "general":
            gaps.append(KnowledgeGap(
                domain=dom,
                description=f"Dominio '{dom}' ha solo {count} oggetti",
                importance=0.3 + 0.2 * (1.0 - count / GAP_MIN_OBJECTS_PER_DOMAIN),
                urgency=0.4,
                gap_type="underrepresented_domain",
                suggested_action=f"Acquisire più conoscenza su {dom}",
            ))

    type_counts: dict[str, int] = {}
    for obj in all_objects:
        t = obj.object_type.value
        type_counts[t] = type_counts.get(t, 0) + 1
    avg_per_type = len(all_objects) / max(len(type_counts), 1)
    for t, count in type_counts.items():
        if count < avg_per_type * 0.3 and count < 2:
            gaps.append(KnowledgeGap(
                domain="general",
                description=f"Tipo '{t}' sottorappresentato ({count} oggetti, media {avg_per_type:.1f})",
                importance=0.5,
                urgency=0.3,
                gap_type="underrepresented_type",
                suggested_action=f"Creare più oggetti di tipo {t}",
            ))

    isolated = [o for o in all_objects if len(o.relations) == 0 and o.confidence > 0.3]
    if len(isolated) > 5:
        gaps.append(KnowledgeGap(
            domain="general",
            description=f"{len(isolated)} oggetti isolati senza relazioni",
            importance=0.4,
            urgency=0.3,
            gap_type="isolated_objects",
            suggested_action="Creare relazioni per gli oggetti isolati",
            related_objects=[o.object_id for o in isolated[:5]],
        ))

    if len(all_objects) >= 2:
        low_conf = [o for o in all_objects if o.confidence < GAP_MIN_CONFIDENCE]
        if len(low_conf) > len(all_objects) * 0.3:
            gaps.append(KnowledgeGap(
                domain="general",
                description=f"{len(low_conf)} oggetti ({len(low_conf)/len(all_objects)*100:.0f}%) con confidenza < {GAP_MIN_CONFIDENCE}",
                importance=0.6,
                urgency=0.5,
                gap_type="low_confidence",
                suggested_action="Validare o consolidare oggetti a bassa confidenza",
            ))

    if state.curiosity_score > 0.6:
        known_domains = set(domain_counts.keys())
        all_domains = {"linguistics", "mathematics", "computer_science", "psychology",
                       "philosophy", "biology", "physics", "neuroscience", "literature", "history"}
        missing = all_domains - known_domains
        for dom in missing:
            gaps.append(KnowledgeGap(
                domain=dom,
                description=f"Dominio '{dom}' completamente assente",
                importance=0.3 + state.curiosity_score * 0.3,
                urgency=0.2 + state.curiosity_score * 0.3,
                gap_type="missing_domain",
                suggested_action=f"Esplorare dominio {dom}",
            ))

    gaps.sort(key=lambda g: g.importance + g.urgency, reverse=True)
    return gaps

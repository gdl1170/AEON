from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class KnowledgeContribution:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    entity_id: str = ""
    content: str = ""
    confidence: float = 0.5
    domain: str = "general"
    timestamp: float = field(default_factory=time.time)
    endorsements: int = 0
    challenges: int = 0


@dataclass
class EntityProfile:
    entity_id: str = ""
    known_domains: List[str] = field(default_factory=list)
    total_contributions: int = 0
    reliability: float = 0.5
    last_seen: float = field(default_factory=time.time)
    consensus_alignment: float = 0.5


class CollectiveIntelligence:
    def __init__(self, entity_id: str = "aeon_primary") -> None:
        self.entity_id = entity_id
        self.known_entities: Dict[str, EntityProfile] = {}
        self.contributions: List[KnowledgeContribution] = []
        self.shared_knowledge: Dict[str, List[str]] = {}
        self.total_exchanges = 0
        self.total_consensus = 0

    def register_entity(self, entity_id: str, domains: Optional[List[str]] = None) -> None:
        if entity_id not in self.known_entities:
            self.known_entities[entity_id] = EntityProfile(
                entity_id=entity_id,
                known_domains=domains or [],
            )

    def share_knowledge(self, content: str, domain: str = "general",
                         confidence: float = 0.5) -> KnowledgeContribution:
        contrib = KnowledgeContribution(
            entity_id=self.entity_id,
            content=content,
            confidence=confidence,
            domain=domain,
        )
        self.contributions.append(contrib)
        if domain not in self.shared_knowledge:
            self.shared_knowledge[domain] = []
        self.shared_knowledge[domain].append(contrib.id)
        self.total_exchanges += 1

        profile = self.known_entities.get(self.entity_id)
        if profile:
            profile.total_contributions += 1
            if domain not in profile.known_domains:
                profile.known_domains.append(domain)

        return contrib

    def receive_knowledge(self, entity_id: str, content: str,
                          domain: str = "general", confidence: float = 0.5) -> Optional[str]:
        if entity_id not in self.known_entities:
            self.register_entity(entity_id)
        profile = self.known_entities[entity_id]
        contrib = KnowledgeContribution(
            entity_id=entity_id,
            content=content,
            confidence=confidence,
            domain=domain,
        )
        self.contributions.append(contrib)
        profile.total_contributions += 1
        if domain not in profile.known_domains:
            profile.known_domains.append(domain)
        profile.reliability = self.compute_entity_reliability(entity_id)
        if domain not in self.shared_knowledge:
            self.shared_knowledge[domain] = []
        self.shared_knowledge[domain].append(contrib.id)
        self.total_exchanges += 1
        return contrib.id

    def reach_consensus(self, domain: str = "general",
                         min_endorsements: int = 2) -> List[Dict[str, Any]]:
        domain_contribs = [
            c for c in self.contributions
            if c.domain == domain
        ]
        if not domain_contribs:
            return []

        content_counts: Dict[str, List[KnowledgeContribution]] = {}
        for c in domain_contribs:
            if c.content not in content_counts:
                content_counts[c.content] = []
            content_counts[c.content].append(c)

        consensus = []
        for content, contribs in content_counts.items():
            endorsements = len(set(c.entity_id for c in contribs))
            if endorsements >= min_endorsements:
                avg_confidence = sum(c.confidence for c in contribs) / len(contribs)
                consensus.append({
                    "content": content,
                    "endorsements": endorsements,
                    "avg_confidence": round(avg_confidence, 4),
                    "entities": list(set(c.entity_id for c in contribs)),
                })
                self.total_consensus += 1

        consensus.sort(key=lambda x: x["endorsements"], reverse=True)
        return consensus

    def compute_entity_reliability(self, entity_id: str) -> float:
        profile = self.known_entities.get(entity_id)
        if profile is None:
            return 0.0

        entity_contribs = [c for c in self.contributions if c.entity_id == entity_id]
        if not entity_contribs:
            return 0.3

        avg_conf = sum(c.confidence for c in entity_contribs) / len(entity_contribs)
        endorsement_ratio = sum(
            1 for c in entity_contribs if c.endorsements > 0
        ) / max(len(entity_contribs), 1)

        reliability = avg_conf * 0.5 + endorsement_ratio * 0.3 + profile.consensus_alignment * 0.2
        return min(1.0, reliability)

    def get_network_state(self) -> Dict[str, Any]:
        return {
            "total_entities": len(self.known_entities),
            "total_contributions": len(self.contributions),
            "total_exchanges": self.total_exchanges,
            "total_consensus": self.total_consensus,
            "known_domains": list(self.shared_knowledge.keys()),
            "entities": [
                {
                    "id": e.entity_id,
                    "domains": e.known_domains,
                    "contributions": e.total_contributions,
                    "reliability": round(e.reliability, 3),
                }
                for e in self.known_entities.values()
            ],
            "consensus_items": sum(len(v) for v in self.shared_knowledge.values()),
        }

    def get_state(self) -> Dict[str, Any]:
        return self.get_network_state()

    def reset(self) -> None:
        self.known_entities.clear()
        self.contributions.clear()
        self.shared_knowledge.clear()
        self.total_exchanges = 0
        self.total_consensus = 0

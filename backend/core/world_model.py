from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem


class WorldEntity:
    def __init__(self, name: str, entity_type: str = "concept",
                 description: str = "", source: str = "perception",
                 reliability: float = 0.5):
        self.id = str(uuid.uuid4())[:8]
        self.name = name
        self.entity_type = entity_type
        self.description = description
        self.source = source
        self.reliability = reliability
        self.confirmation_level = 0.1
        self.observations: List[str] = []
        self.relations: Dict[str, float] = {}
        self.created_at = time.time()
        self.last_updated = time.time()

    def add_observation(self, observation: str, source: str) -> None:
        self.observations.append(f"[{source}] {observation}")
        self.last_updated = time.time()
        self.confirmation_level = min(1.0, self.confirmation_level + 0.1)

    def relate(self, other_id: str, relation: str, strength: float = 0.5) -> None:
        key = f"{relation}:{other_id}"
        self.relations[key] = min(1.0, self.relations.get(key, 0) + strength * 0.2)


class WorldModel:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.entities: Dict[str, WorldEntity] = {}
        self.hypotheses: List[Dict[str, Any]] = []
        self.causal_links: List[Dict[str, Any]] = []
        self.event_log: List[Dict[str, Any]] = []
        self.creation_time = time.time()

    def incorporate(self, content: str, embedding: np.ndarray, source: str,
                    confidence: float) -> Optional[str]:
        items = self.memory.retrieve(embedding, top_k=3)
        name = content[:40].strip()
        if name in self.entities:
            entity = self.entities[name]
            entity.add_observation(content, source)
            entity.reliability = (entity.reliability + confidence) / 2
            return entity.id

        entity = WorldEntity(name=name, source=source, reliability=confidence)
        entity.add_observation(content, source)
        if items:
            for item in items:
                related_name = item.content[:40].strip()
                if related_name in self.entities:
                    sim = float(np.dot(embedding, item.embedding) / (
                        np.linalg.norm(embedding) * np.linalg.norm(item.embedding) + 1e-8
                    ))
                    entity.relate(self.entities[related_name].id, "related", sim)
                    self.entities[related_name].relate(entity.id, "related", sim)
        self.entities[name] = entity
        return entity.id

    def add_hypothesis(self, description: str, supporting_evidence: List[str],
                        confidence: float = 0.2) -> str:
        hid = str(uuid.uuid4())[:8]
        hypothesis = {
            "id": hid,
            "description": description,
            "supporting_evidence": supporting_evidence,
            "confidence": confidence,
            "status": "hypothesis",
            "created_at": time.time(),
        }
        self.hypotheses.append(hypothesis)
        return hid

    def confirm_hypothesis(self, hypothesis_id: str, new_confidence: float) -> bool:
        for h in self.hypotheses:
            if h["id"] == hypothesis_id:
                h["confidence"] = (h["confidence"] + new_confidence) / 2
                if h["confidence"] > 0.7:
                    h["status"] = "confirmed"
                return True
        return False

    def record_event(self, event_type: str, description: str,
                      entities: List[str], outcome: str = "") -> None:
        self.event_log.append({
            "timestamp": time.time(),
            "type": event_type,
            "description": description,
            "entities": entities,
            "outcome": outcome,
        })
        if len(self.event_log) > 500:
            self.event_log = self.event_log[-200:]

    def query(self, entity_name: str) -> Optional[Dict[str, Any]]:
        entity = self.entities.get(entity_name)
        if not entity:
            return None
        return {
            "name": entity.name,
            "type": entity.entity_type,
            "reliability": round(entity.reliability, 3),
            "confirmation_level": round(entity.confirmation_level, 3),
            "observations": entity.observations[-5:],
            "relations": dict(entity.relations),
        }

    def get_state(self) -> Dict[str, Any]:
        return {
            "entity_count": len(self.entities),
            "hypotheses_count": len(self.hypotheses),
            "confirmed_hypotheses": sum(1 for h in self.hypotheses if h["status"] == "confirmed"),
            "event_count": len(self.event_log),
            "recent_entities": [
                {"name": e.name, "type": e.entity_type, "reliability": round(e.reliability, 2)}
                for e in list(self.entities.values())[-10:]
            ],
            "recent_hypotheses": [
                {"description": h["description"][:60], "confidence": round(h["confidence"], 2),
                 "status": h["status"]}
                for h in self.hypotheses[-5:]
            ],
        }

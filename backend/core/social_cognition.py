from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set

import numpy as np


@dataclass
class MentalModel:
    entity_id: str
    entity_name: str
    beliefs: Dict[str, float]
    goals: List[str]
    emotional_state: str
    confidence: float
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "entity_id": self.entity_id[:8],
            "entity_name": self.entity_name[:30],
            "beliefs": len(self.beliefs),
            "goals": self.goals[:3],
            "emotional_state": self.emotional_state,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class SocialSignal:
    source_id: str
    target_id: str
    signal_type: str
    strength: float
    context: str = ""
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "source": self.source_id[:8], "target": self.target_id[:8],
            "type": self.signal_type,
            "strength": round(self.strength, 3),
            "context": self.context[:50],
        }


class SocialCognition:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.models: Dict[str, MentalModel] = {}
        self.signals: List[SocialSignal] = []
        self._self_identity = "aeon_primary"

    def infer_belief(self, entity_id: str, entity_name: str,
                      observed_behavior: str, confidence: float = 0.5) -> MentalModel:
        existing = self.models.get(entity_id)
        if existing:
            existing.confidence = min(1.0, existing.confidence + 0.05)
            existing.last_updated = time.time()
            return existing

        beliefs = {
            "self_aware": 0.7,
            "knowledgeable": confidence,
            "cooperative": 0.6,
        }
        model = MentalModel(
            entity_id=entity_id, entity_name=entity_name,
            beliefs=beliefs, goals=[], emotional_state="neutral",
            confidence=confidence,
        )
        self.models[entity_id] = model
        return model

    def update_belief(self, entity_id: str, belief: str, value: float) -> bool:
        model = self.models.get(entity_id)
        if not model:
            return False
        model.beliefs[belief] = max(0.0, min(1.0, value))
        model.last_updated = time.time()
        return True

    def send_signal(self, target_id: str, signal_type: str,
                    strength: float, context: str = "") -> SocialSignal:
        signal = SocialSignal(
            source_id=self._self_identity, target_id=target_id,
            signal_type=signal_type, strength=strength,
            context=context,
        )
        self.signals.append(signal)
        if len(self.signals) > 500:
            self.signals = self.signals[-200:]
        return signal

    def get_statistics(self) -> Dict:
        return {
            "models": len(self.models),
            "signals_sent": len(self.signals),
            "avg_beliefs": round(float(np.mean([len(m.beliefs) for m in self.models.values()])), 1) if self.models else 0,
            "models_list": [m.to_dict() for m in self.models.values()],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()

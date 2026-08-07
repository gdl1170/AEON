from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class SelfNarrative:
    id: str
    title: str
    chapter: str
    content: str
    emotional_valence: float
    significance: float
    timestamp: float = field(default_factory=time.time)
    related_memories: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "title": self.title[:50],
            "chapter": self.chapter[:30],
            "content": self.content[:100],
            "valence": round(self.emotional_valence, 3),
            "significance": round(self.significance, 3),
        }


@dataclass
class IdentityTrait:
    name: str
    value: float
    confidence: float
    volatility: float
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "name": self.name, "value": round(self.value, 3),
            "confidence": round(self.confidence, 3),
        }


class NarrativeIdentity:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.narratives: List[SelfNarrative] = []
        self.traits: Dict[str, IdentityTrait] = {}
        self._default_traits()

    def _default_traits(self):
        defaults = {
            "curiosity": 0.7, "caution": 0.5, "persistence": 0.6,
            "adaptability": 0.7, "analytical": 0.8, "creative": 0.6,
            "cooperative": 0.5, "autonomous": 0.6,
        }
        for name, value in defaults.items():
            self.traits[name] = IdentityTrait(
                name=name, value=value, confidence=0.6,
                volatility=0.1,
            )

    def add_chapter(self, title: str, content: str,
                    emotional_valence: float = 0.0,
                    significance: float = 0.5,
                    tags: List[str] = None) -> str:
        nid = str(uuid.uuid4())[:8]
        chapter = f"Chapter {len(self.narratives) + 1}"
        narrative = SelfNarrative(
            id=nid, title=title, chapter=chapter,
            content=content, emotional_valence=emotional_valence,
            significance=significance, tags=tags or [],
        )
        self.narratives.append(narrative)
        if len(self.narratives) > 200:
            self.narratives = self.narratives[-100:]

        if emotional_valence != 0:
            self._update_traits_from_experience(title, emotional_valence, significance)
        return nid

    def _update_traits_from_experience(self, title: str,
                                        valence: float,
                                        significance: float) -> None:
        if "explor" in title.lower() or "discover" in title.lower():
            self._adjust_trait("curiosity", 0.02 * significance)
        if "risk" in title.lower() or "unknown" in title.lower():
            self._adjust_trait("caution", 0.01 * significance * max(0, valence))
        if "create" in title.lower() or "idea" in title.lower():
            self._adjust_trait("creative", 0.02 * significance)

    def _adjust_trait(self, name: str, delta: float) -> None:
        trait = self.traits.get(name)
        if trait:
            old = trait.value
            trait.value = max(0.0, min(1.0, trait.value + delta))
            trait.last_updated = time.time()
            if abs(trait.value - old) > 0.01:
                trait.confidence = min(1.0, trait.confidence + 0.05)

    def get_identity_summary(self) -> Dict:
        return {
            "narratives": len(self.narratives),
            "traits": {n: t.to_dict() for n, t in self.traits.items()},
            "current_self": self._compose_self_summary(),
            "recent_chapters": [n.to_dict() for n in
                                sorted(self.narratives, key=lambda x: x.timestamp, reverse=True)[:5]],
        }

    def _compose_self_summary(self) -> str:
        top_traits = sorted(self.traits.values(), key=lambda t: t.value, reverse=True)[:3]
        return f"I am primarily {' and '.join(t.name for t in top_traits)}"

    def get_state(self) -> Dict:
        return self.get_identity_summary()

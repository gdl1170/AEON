from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np


class AttentionMode(str, Enum):
    BOTTOM_UP = "bottom_up"
    TOP_DOWN = "top_down"
    EXPLORATORY = "exploratory"
    EXPLOITATIVE = "exploitative"


class SalienceLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    IGNORE = "ignore"


@dataclass
class Focus:
    id: str
    target_type: str
    target_id: str
    target_label: str
    salience: float
    level: str
    mode: str
    source: str
    duration: float = 0.0
    created_at: float = field(default_factory=time.time)
    last_updated: float = field(default_factory=time.time)
    attention_count: int = 0
    context: Dict = field(default_factory=dict)
    decay_rate: float = 0.05

    def update(self) -> None:
        self.attention_count += 1
        self.last_updated = time.time()
        self.salience = min(1.0, self.salience * 1.1)
        self.duration = time.time() - self.created_at

    def decay(self) -> None:
        elapsed = time.time() - self.last_updated
        decay = np.exp(-self.decay_rate * elapsed)
        self.salience *= decay
        self._update_level()

    def _update_level(self) -> None:
        if self.salience > 0.8:
            self.level = SalienceLevel.CRITICAL.value
        elif self.salience > 0.5:
            self.level = SalienceLevel.HIGH.value
        elif self.salience > 0.2:
            self.level = SalienceLevel.MEDIUM.value
        elif self.salience > 0.05:
            self.level = SalienceLevel.LOW.value
        else:
            self.level = SalienceLevel.IGNORE.value

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "target_type": self.target_type,
            "target_label": self.target_label[:50],
            "salience": round(self.salience, 3),
            "level": self.level,
            "mode": self.mode,
            "source": self.source,
            "duration": round(self.duration, 1),
            "attention_count": self.attention_count,
        }


@dataclass
class SalienceSignal:
    source: str
    target_type: str
    target_id: str
    target_label: str
    strength: float
    context: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "source": self.source,
            "target_type": self.target_type,
            "target_label": self.target_label[:50],
            "strength": round(self.strength, 3),
        }


class AttentionMechanism:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.foci: Dict[str, Focus] = {}
        self._active_mode: str = AttentionMode.EXPLORATORY.value
        self._signals: List[SalienceSignal] = []
        self._history: List[Dict] = []
        self._capacity: int = 50
        self._novelty_threshold: float = 0.15

    def attend(self, target_type: str, target_id: str, target_label: str,
               salience: float = 0.5, mode: Optional[str] = None,
               source: str = "internal", context: Dict = None) -> str:
        key = f"{target_type}:{target_id}"
        if key in self.foci:
            focus = self.foci[key]
            focus.update()
            return focus.id

        fid = str(uuid.uuid4())[:8]
        level = self._compute_level(salience)
        focus = Focus(
            id=fid, target_type=target_type, target_id=target_id,
            target_label=target_label, salience=salience,
            level=level, mode=mode or self._active_mode,
            source=source, context=context or {},
        )
        self.foci[key] = focus
        self._prune_if_needed()
        self._history.append({
            "timestamp": time.time(), "action": "attend",
            "target": target_label[:50], "salience": salience,
        })
        return fid

    def signal(self, source: str, target_type: str, target_id: str,
               target_label: str, strength: float,
               context: Dict = None) -> None:
        signal = SalienceSignal(
            source=source, target_type=target_type,
            target_id=target_id, target_label=target_label,
            strength=strength, context=context or {},
        )
        self._signals.append(signal)
        self._process_signal(signal)
        if len(self._signals) > 500:
            self._signals = self._signals[-200:]

    def _process_signal(self, signal: SalienceSignal) -> None:
        key = f"{signal.target_type}:{signal.target_id}"
        if key in self.foci:
            self.foci[key].salience = min(1.0, self.foci[key].salience + signal.strength * 0.3)
            self.foci[key].last_updated = time.time()
        else:
            self.attend(signal.target_type, signal.target_id,
                        signal.target_label, signal.strength * 0.5,
                        source=signal.source)

    def set_mode(self, mode: str) -> None:
        if mode in AttentionMode._value2member_map_:
            self._active_mode = mode
            self._history.append({
                "timestamp": time.time(), "action": "set_mode",
                "mode": mode,
            })

    def get_current_focus(self, top_k: int = 10) -> List[Focus]:
        self._decay_all()
        active = [f for f in self.foci.values()
                  if f.level != SalienceLevel.IGNORE.value]
        active.sort(key=lambda f: f.salience, reverse=True)
        return active[:top_k]

    def get_focus_by_type(self, target_type: str) -> List[Focus]:
        return [f for f in self.foci.values()
                if f.target_type == target_type
                and f.level != SalienceLevel.IGNORE.value]

    def get_focus(self, target_type: str, target_id: str) -> Optional[Focus]:
        return self.foci.get(f"{target_type}:{target_id}")

    def compute_salience(self, embedding: np.ndarray, known_embeddings: List[np.ndarray]) -> float:
        if not known_embeddings:
            return 1.0
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return 0.0
        similarities = []
        for ke in known_embeddings:
            ke_norm = np.linalg.norm(ke)
            if ke_norm > 1e-8:
                sim = float(np.dot(embedding, ke) / (emb_norm * ke_norm))
                similarities.append(sim)
        if not similarities:
            return 1.0
        max_sim = max(similarities)
        novelty = 1.0 - max_sim
        return novelty if novelty > self._novelty_threshold else 0.0

    def focus_on_novel(self, embeddings: List[np.ndarray],
                       labels: List[str], ids: List[str],
                       target_type: str = "concept") -> List[str]:
        known = []
        for f in self.foci.values():
            if f.target_type == target_type and f.salience > 0.1:
                known.append(f)
        known_embs = []
        for f in known:
            pass
        created = []
        for i, (emb, label, tid) in enumerate(zip(embeddings, labels, ids)):
            sal = self.compute_salience(emb, known_embs)
            if sal > self._novelty_threshold:
                self.attend(target_type, tid, label, sal,
                           source="novelty_detection")
                created.append(tid)
        return created

    def _decay_all(self) -> None:
        to_remove = []
        for key, focus in self.foci.items():
            focus.decay()
            if focus.level == SalienceLevel.IGNORE.value:
                to_remove.append(key)
        for key in to_remove:
            self.foci.pop(key, None)

    def _prune_if_needed(self) -> None:
        if len(self.foci) <= self._capacity:
            return
        sorted_foci = sorted(
            self.foci.values(), key=lambda f: f.salience
        )
        to_remove = [f"{f.target_type}:{f.target_id}"
                     for f in sorted_foci[:len(self.foci) - self._capacity]]
        for key in to_remove:
            self.foci.pop(key, None)

    def _compute_level(self, salience: float) -> str:
        if salience > 0.8:
            return SalienceLevel.CRITICAL.value
        elif salience > 0.5:
            return SalienceLevel.HIGH.value
        elif salience > 0.2:
            return SalienceLevel.MEDIUM.value
        elif salience > 0.05:
            return SalienceLevel.LOW.value
        return SalienceLevel.IGNORE.value

    def get_signals(self, source: Optional[str] = None,
                    limit: int = 20) -> List[SalienceSignal]:
        signals = self._signals
        if source:
            signals = [s for s in signals if s.source == source]
        return signals[-limit:]

    def get_statistics(self) -> Dict:
        self._decay_all()
        levels = {}
        for f in self.foci.values():
            levels[f.level] = levels.get(f.level, 0) + 1
        active = [f for f in self.foci.values()
                  if f.level != SalienceLevel.IGNORE.value]
        return {
            "active_foci": len(active),
            "total_foci_tracked": len(self.foci),
            "capacity": self._capacity,
            "current_mode": self._active_mode,
            "salience_levels": levels,
            "total_signals": len(self._signals),
            "recent_history": self._history[-10:],
            "top_foci": [f.to_dict() for f in active[:10]],
            "avg_salience": round(
                float(np.mean([f.salience for f in active])), 3
            ) if active else 0,
        }

    def get_state(self) -> Dict:
        return self.get_statistics()

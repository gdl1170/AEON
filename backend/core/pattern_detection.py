from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class DetectedPattern:
    id: str
    features: List[str]
    frequency: int
    stability: float
    avg_embedding: np.ndarray
    source_ids: List[str]
    first_seen: float
    last_seen: float
    is_anomaly: bool = False
    anomaly_score: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "features": self.features[:5],
            "frequency": self.frequency,
            "stability": round(self.stability, 3),
            "anomaly": self.is_anomaly,
            "anomaly_score": round(self.anomaly_score, 3),
            "source_count": len(self.source_ids),
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }


class PatternDetectionEngine:
    def __init__(self, similarity_threshold: float = 0.65,
                 min_occurrences: int = 2) -> None:
        self.patterns: Dict[str, DetectedPattern] = {}
        self.similarity_threshold = similarity_threshold
        self.min_occurrences = min_occurrences
        self._total_events_analyzed: int = 0

    def analyze_event(self, embedding: np.ndarray,
                      features: Optional[List[str]] = None,
                      source_id: str = "",
                      context: str = "") -> Optional[DetectedPattern]:
        self._total_events_analyzed += 1
        features = features or []
        matched = None
        best_sim = self.similarity_threshold

        for p in self.patterns.values():
            sim = float(np.dot(embedding, p.avg_embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(p.avg_embedding) + 1e-8
            ))
            if sim > best_sim:
                best_sim = sim
                matched = p

        if matched:
            matched.frequency += 1
            matched.last_seen = time.time()
            matched.stability = matched.frequency / (matched.frequency + 1)
            n = matched.frequency
            matched.avg_embedding = (matched.avg_embedding * (n - 1) + embedding) / n
            if source_id and source_id not in matched.source_ids:
                matched.source_ids.append(source_id)
            for f in features:
                if f not in matched.features:
                    matched.features.append(f)
            return matched

        pid = str(uuid.uuid4())[:8]
        pattern = DetectedPattern(
            id=pid,
            features=features[:],
            frequency=1,
            stability=0.5,
            avg_embedding=embedding.copy(),
            source_ids=[source_id] if source_id else [],
            first_seen=time.time(),
            last_seen=time.time(),
        )
        self.patterns[pid] = pattern
        return pattern

    def detect_anomaly(self, embedding: np.ndarray,
                       threshold: float = 0.3) -> Tuple[bool, float]:
        if not self.patterns:
            return True, 1.0
        max_sim = 0.0
        for p in self.patterns.values():
            if p.frequency < self.min_occurrences:
                continue
            sim = float(np.dot(embedding, p.avg_embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(p.avg_embedding) + 1e-8
            ))
            if sim > max_sim:
                max_sim = sim
        score = 1.0 - max_sim
        return (score > threshold, score)

    def find_recurring(self, min_freq: int = 3) -> List[DetectedPattern]:
        return [p for p in self.patterns.values() if p.frequency >= min_freq]

    def get_common_features(self, pattern_ids: List[str]) -> List[str]:
        feature_sets = []
        for pid in pattern_ids:
            p = self.patterns.get(pid)
            if p:
                feature_sets.append(set(p.features))
        if not feature_sets:
            return []
        common = feature_sets[0]
        for fs in feature_sets[1:]:
            common = common & fs
        return list(common)

    def get_state(self) -> Dict:
        return {
            "total_patterns": len(self.patterns),
            "total_events_analyzed": self._total_events_analyzed,
            "recurring_patterns": len(self.find_recurring()),
            "recent_patterns": [
                p.to_dict() for p in sorted(
                    self.patterns.values(), key=lambda x: x.last_seen, reverse=True,
                )[:10]
            ],
            "thresholds": {
                "similarity": self.similarity_threshold,
                "min_occurrences": self.min_occurrences,
            },
        }

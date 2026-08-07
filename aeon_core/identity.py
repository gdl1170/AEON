from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class Identity:
    creation_time: float = field(default_factory=time.time)
    last_update_time: float = field(default_factory=time.time)
    cognitive_preferences: Dict[str, float] = field(default_factory=lambda: {
        "novelty_seeking": 0.5,
        "certainty_seeking": 0.5,
        "complexity_tolerance": 0.5,
        "reflection_depth": 0.5,
    })
    cognitive_style: str = "balanced"
    values: List[str] = field(default_factory=lambda: [
        "truth_seeking",
        "coherence",
        "transparency",
        "openness",
    ])
    statistics: Dict[str, float] = field(default_factory=dict)
    experience_level: str = "beginner"
    history: List[dict] = field(default_factory=list)
    version: int = 1

    def update(self, delta: Dict[str, Any]) -> List[dict]:
        changes: List[dict] = []
        for key, value in delta.items():
            if key == "cognitive_preferences" and isinstance(value, dict):
                for pref, val in value.items():
                    if pref in self.cognitive_preferences:
                        old = self.cognitive_preferences[pref]
                        self.cognitive_preferences[pref] = max(0.0, min(1.0, val))
                        if abs(old - self.cognitive_preferences[pref]) > 0.01:
                            changes.append({"field": f"preference.{pref}", "old": old, "new": self.cognitive_preferences[pref]})
            elif key == "cognitive_style":
                if value in ("balanced", "analytical", "exploratory", "conservative"):
                    old = self.cognitive_style
                    self.cognitive_style = value
                    changes.append({"field": "cognitive_style", "old": old, "new": value})
            elif key == "values" and isinstance(value, list):
                old = list(self.values)
                self.values = list(set(value))
                changes.append({"field": "values", "old": old, "new": self.values})
            elif key == "experience_level":
                if value in ("beginner", "intermediate", "advanced", "expert"):
                    old = self.experience_level
                    self.experience_level = value
                    changes.append({"field": "experience_level", "old": old, "new": value})
            elif key == "statistics" and isinstance(value, dict):
                for stat_key, stat_val in value.items():
                    old = self.statistics.get(stat_key, 0.0)
                    self.statistics[stat_key] = float(stat_val)
                    changes.append({"field": f"stat.{stat_key}", "old": old, "new": float(stat_val)})
        if changes:
            self.last_update_time = time.time()
            self.version += 1
            self.history.append({"timestamp": self.last_update_time, "changes": changes})
            if len(self.history) > 200:
                self.history = self.history[-200:]
        return changes

    def snapshot(self) -> dict:
        return {
            "creation_time": self.creation_time,
            "last_update_time": self.last_update_time,
            "version": self.version,
            "cognitive_preferences": dict(self.cognitive_preferences),
            "cognitive_style": self.cognitive_style,
            "values": list(self.values),
            "statistics": dict(self.statistics),
            "history_count": len(self.history),
        }

    def to_dict(self) -> dict:
        return {
            "creation_time": self.creation_time,
            "last_update_time": self.last_update_time,
            "version": self.version,
            "cognitive_preferences": self.cognitive_preferences,
            "cognitive_style": self.cognitive_style,
            "values": self.values,
            "statistics": self.statistics,
            "history": self.history[-100:],
        }

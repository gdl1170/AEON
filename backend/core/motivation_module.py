from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple


class MotivationModule:
    def __init__(self) -> None:
        self.drives: Dict[str, float] = {
            "knowledge_acquisition": 0.3,
            "error_reduction": 0.3,
            "efficiency_improvement": 0.2,
            "exploration": 0.2,
        }
        self.activity_queue: List[Dict[str, Any]] = []
        self.decision_history: List[Dict[str, Any]] = []
        self.creation_time = time.time()

    def update_drives(self, error: float, doubt: float, avg_confidence: float,
                       progression_composite: float, curiosity: float,
                       goal_priority: float, autonomy_level: float) -> None:
        if error > 0.3:
            self.drives["error_reduction"] = min(1.0, self.drives["error_reduction"] + 0.05)
        else:
            self.drives["error_reduction"] = max(0.1, self.drives["error_reduction"] - 0.02)

        if doubt > 0.4:
            self.drives["knowledge_acquisition"] = min(1.0, self.drives["knowledge_acquisition"] + 0.04)
        elif avg_confidence > 0.7:
            self.drives["knowledge_acquisition"] = max(0.1, self.drives["knowledge_acquisition"] - 0.01)

        self.drives["exploration"] = float(0.2 + curiosity * 0.3 + autonomy_level * 0.2)
        self.drives["efficiency_improvement"] = float(0.2 + (1.0 - progression_composite) * 0.3)

        total = sum(self.drives.values())
        if total > 0:
            for k in self.drives:
                self.drives[k] /= total

    def evaluate_activity(self, activity: str, benefit: float, cost: float,
                           alignment: float) -> float:
        if cost <= 0:
            return benefit * alignment
        return (benefit * alignment) / cost

    def select_best_activity(self, activities: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not activities:
            return None
        scored = []
        for act in activities:
            score = self.evaluate_activity(
                act.get("name", "unknown"),
                act.get("benefit", 0.1),
                act.get("cost", 0.1),
                act.get("alignment", 0.5),
            )
            scored.append((score, act))
        scored.sort(key=lambda x: x[0], reverse=True)
        best = scored[0][1]
        self.decision_history.append({
            "timestamp": time.time(),
            "selected": best.get("name", "unknown"),
            "score": scored[0][0],
            "alternatives": [s[1].get("name", "?") for s in scored[:3]],
        })
        if len(self.decision_history) > 100:
            self.decision_history = self.decision_history[-50:]
        return best

    def get_dominant_drive(self) -> Tuple[str, float]:
        if not self.drives:
            return ("none", 0.0)
        dominant = max(self.drives, key=self.drives.get)
        return (dominant, self.drives[dominant])

    def get_state(self) -> Dict[str, Any]:
        dominant, val = self.get_dominant_drive()
        return {
            "drives": {k: round(v, 4) for k, v in self.drives.items()},
            "dominant_drive": dominant,
            "dominant_value": round(val, 4),
            "recent_decisions": self.decision_history[-5:],
            "queue_size": len(self.activity_queue),
        }

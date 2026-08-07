from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import StabilityState


class StabilityEngine:
    def __init__(self) -> None:
        self.stability = StabilityState()
        self.change_log: List[Dict[str, Any]] = []
        self.max_change_log = 200

    def compute_stability(self, identity_stability: float,
                           history_length: int,
                           progression_composite: float,
                           recent_changes_window: int = 10) -> float:
        identity_factor = identity_stability * 0.3
        history_factor = min(1.0, history_length / 100.0) * 0.2
        progression_factor = progression_composite * 0.2
        change_penalty = max(0, self.stability.recent_changes - 1) / \
            max(recent_changes_window, 1) * 0.3
        change_penalty = min(change_penalty, 0.9)

        raw = identity_factor + history_factor + progression_factor - change_penalty
        self.stability.stability = float(np.clip(raw, 0.05, 1.0))
        return self.stability.stability

    def evaluate_change(self, benefit: float, cost: float,
                         risk: float) -> Dict[str, Any]:
        stability_loss = 1.0 - self.stability.stability
        total_cost = cost + risk + stability_loss * 0.2
        net = benefit - total_cost
        accepted = net > 0.05

        return {
            "benefit": round(benefit, 4),
            "cost": round(cost, 4),
            "risk": round(risk, 4),
            "stability_loss": round(stability_loss * 0.2, 4),
            "total_cost": round(total_cost, 4),
            "net_benefit": round(net, 4),
            "accepted": accepted,
        }

    def record_change(self, module: str, description: str,
                       impact: float) -> None:
        self.stability.recent_changes += 1
        self.stability.last_modification = time.time()
        self.change_log.append({
            "timestamp": time.time(),
            "module": module,
            "description": description[:100],
            "impact": impact,
            "stability_after": self.stability.stability,
        })
        if len(self.change_log) > self.max_change_log:
            self.change_log = self.change_log[-self.max_change_log // 2:]

    def decay_recent_changes(self, decay_rate: float = 0.1) -> None:
        if self.stability.recent_changes > 0:
            self.stability.recent_changes = max(
                0, self.stability.recent_changes - 1
            )

    def get_state(self) -> Dict[str, Any]:
        return {
            "stability": round(float(self.stability.stability), 4),
            "recent_changes": self.stability.recent_changes,
            "last_modification_ago": time.time() - self.stability.last_modification
            if self.stability.last_modification > 0 else -1,
            "total_changes_logged": len(self.change_log),
            "recent_changes_log": self.change_log[-10:],
        }

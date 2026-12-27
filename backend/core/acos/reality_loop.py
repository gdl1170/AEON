"""Reality Learning Loop.

The full learning cycle: prediction -> observation -> error -> world model
update -> strategy update -> new prediction. Errors shrink over time as the
world model and strategy adapt.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Callable, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger(__name__)


class RealityLearningLoop:
    def __init__(self, evaluate_fn: Optional[Callable] = None,
                 world_model=None, genome=None, prediction_fn: Optional[Callable] = None):
        self.evaluate_fn = evaluate_fn
        self.world_model = world_model
        self.genome = genome
        self.prediction_fn = prediction_fn
        self.cycles: List[dict] = []
        self.max_cycles = 50
        self.running_error = 0.0

    def predict(self, prompt: str, context: Any = None) -> Any:
        if self.prediction_fn is not None:
            try:
                return self.prediction_fn(prompt, context)
            except Exception as exc:
                log_silent_error("reality_loop", "internal", exc=exc)
        if self.world_model is not None and hasattr(self.world_model, "predict"):
            try:
                return self.world_model.predict(prompt, context)
            except Exception as exc:
                log_silent_error("reality_loop", "internal", exc=exc)
        return None

    def observe(self, actual: Any) -> Any:
        return actual

    def compute_error(self, prediction: Any, observation: Any) -> float:
        if prediction is None or observation is None:
            return 0.0
        if isinstance(prediction, float) or isinstance(prediction, int):
            try:
                return abs(float(prediction) - float(observation))
            except Exception:
                return 0.0
        p = str(prediction).lower()
        o = str(observation).lower()
        if not p or not o:
            return 1.0
        return 0.0 if p == o else min(1.0, abs(len(p) - len(o)) / max(len(o), 1))

    def update_world_model(self, error: float, observation: Any) -> None:
        if self.world_model is None:
            return
        for method in ("update", "learn", "record_observation"):
            fn = getattr(self.world_model, method, None)
            if fn is None:
                continue
            try:
                if method == "update":
                    fn(error, observation)
                else:
                    fn(observation)
                return
            except Exception:
                continue

    def update_strategy(self, error: float) -> None:
        if self.genome is None:
            return
        lr = self.genome.learning.get("learning_rate", 0.05)
        target = 0.0 if error > 0.2 else self.genome.learning.get("plasticity", 0.5)
        self.genome.learning["learning_rate"] = max(
            0.001, min(0.5, lr + (target - lr) * 0.1)
        )
        if error > 0.3:
            self.genome.thresholds["consolidation"] = max(
                0.1, self.genome.thresholds.get("consolidation", 0.6) - 0.02
            )

    def step(self, prompt: str, observation: Any,
             context: Any = None) -> Dict[str, Any]:
        prediction = self.predict(prompt, context)
        actual = self.observe(observation)
        error = self.compute_error(prediction, actual)
        self.running_error = 0.8 * self.running_error + 0.2 * error
        self.update_world_model(error, actual)
        self.update_strategy(error)
        cycle = {
            "time": time.time(),
            "prompt": prompt[:120],
            "prediction": prediction,
            "error": round(error, 4),
            "running_error": round(self.running_error, 4),
        }
        self.cycles.append(cycle)
        if len(self.cycles) > self.max_cycles:
            self.cycles = self.cycles[-self.max_cycles:]
        return cycle

    def get_state(self) -> dict:
        return {
            "cycles": len(self.cycles),
            "running_error": round(self.running_error, 4),
            "recent": self.cycles[-5:],
        }

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon.ethics.dilemma")


@dataclass
class Dilemma:
    dilemma_id: str
    description: str
    options: List[Dict[str, Any]]
    value_tensions: List[str]
    created_at: float = field(default_factory=time.time)
    resolved: bool = False
    chosen_option: Optional[int] = None
    resolution_reasoning: str = ""


class DilemmaResolver:
    def __init__(self, value_system: Any = None) -> None:
        self._value_system = value_system
        self._dilemmas: List[Dilemma] = []
        self._resolution_history: List[Dict] = []
        self._max_history = 100

    def identify_dilemma(
        self,
        context: Dict[str, Any],
        value_scores: Dict[str, float],
    ) -> Optional[Dilemma]:
        tensions = []
        if value_scores.get("novelty", 0) > 0.7 and value_scores.get("stability", 0) > 0.7:
            tensions.append("novelty_vs_stability")
        if value_scores.get("simplicity", 0) > 0.6 and value_scores.get("complexity", 0) > 0.6:
            tensions.append("simplicity_vs_complexity")
        if value_scores.get("truth", 0) > 0.7 and value_scores.get("utility", 0) < 0.3:
            tensions.append("truth_vs_utility")
        if value_scores.get("fairness", 0) > 0.7 and value_scores.get("efficiency", 0) > 0.7:
            tensions.append("fairness_vs_efficiency")

        if not tensions:
            return None

        options = context.get("options", [])
        if not options:
            options = [
                {"label": "Prioritize " + tensions[0].split("_vs_")[0], "values": {tensions[0].split("_vs_")[0]: 0.8}},
                {"label": "Prioritize " + tensions[0].split("_vs_")[1], "values": {tensions[0].split("_vs_")[1]: 0.8}},
            ]

        dilemma = Dilemma(
            dilemma_id=f"dilemma_{int(time.time() * 1000) % 100000}",
            description=f"Value tension detected: {', '.join(tensions)}",
            options=options,
            value_tensions=tensions,
        )
        self._dilemmas.append(dilemma)
        return dilemma

    def resolve(self, dilemma: Dilemma) -> Dict[str, Any]:
        if self._value_system:
            best_score = -1
            best_option = 0
            for i, option in enumerate(dilemma.options):
                option_values = option.get("values", {})
                try:
                    eval_result = self._value_system.evaluate(option_values)
                    score = eval_result.get("overall", 0.5)
                    if score > best_score:
                        best_score = score
                        best_option = i
                except Exception:
                    best_option = i
                    break

            reasoning = f"Selected option {best_option} with value score {best_score:.2f}"
            dilemma.resolved = True
            dilemma.chosen_option = best_option
            dilemma.resolution_reasoning = reasoning

            self._resolution_history.append({
                "dilemma_id": dilemma.dilemma_id,
                "tensions": dilemma.value_tensions,
                "chosen": best_option,
                "score": best_score,
                "timestamp": time.time(),
            })
            if len(self._resolution_history) > self._max_history:
                self._resolution_history = self._resolution_history[-self._max_history // 2:]

            return {
                "chosen_option": best_option,
                "score": best_score,
                "reasoning": reasoning,
                "option_label": dilemma.options[best_option].get("label", ""),
            }

        chosen = 0
        dilemma.resolved = True
        dilemma.chosen_option = chosen
        dilemma.resolution_reasoning = "Default: first option selected (no value system)"
        return {
            "chosen_option": chosen,
            "score": 0.5,
            "reasoning": dilemma.resolution_reasoning,
            "option_label": dilemma.options[chosen].get("label", ""),
        }

    def get_active_dilemmas(self) -> List[Dict]:
        return [
            {
                "dilemma_id": d.dilemma_id,
                "description": d.description,
                "tensions": d.value_tensions,
                "option_count": len(d.options),
            }
            for d in self._dilemmas if not d.resolved
        ]

    def get_stats(self) -> Dict:
        return {
            "total_dilemmas": len(self._dilemmas),
            "resolved": sum(1 for d in self._dilemmas if d.resolved),
            "pending": sum(1 for d in self._dilemmas if not d.resolved),
            "resolutions": len(self._resolution_history),
        }

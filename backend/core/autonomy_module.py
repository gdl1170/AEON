from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import AutonomyPhase, ProgressionVector, ProgressionVectorAdvanced


class AutonomyModule:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.phase = AutonomyPhase.FORMATION
        self.autonomy_level = 0.0
        self.maturity = 0.0
        self.reliability = 0.0
        self.phase_history: List[Dict[str, Any]] = []
        self.allowed_modules: List[str] = []
        self.creation_time = time.time()
        self.reflective_insights: List[str] = []
        self.self_modification_count: int = 0
        self.meta_awareness: float = 0.0

    def update(self, progression: Optional[ProgressionVector],
               avg_confidence: float, avg_doubt: float,
               total_questions: int, avg_error: float) -> None:
        self.maturity = min(1.0, total_questions / 200.0)
        self.reliability = max(0.0, avg_confidence * (1.0 - avg_doubt))
        self.meta_awareness = self.reliability * 0.5 + self.maturity * 0.3 + (1.0 - avg_error) * 0.2

        if progression:
            prog_score = progression.composite()
        else:
            prog_score = 0.1

        self.autonomy_level = float(np.clip(
            self.maturity * 0.3 + self.reliability * 0.3 + prog_score * 0.4,
            0.0, 1.0,
        ))

        old_phase = self.phase
        if self.autonomy_level < 0.3 or total_questions < 20:
            new_phase = AutonomyPhase.FORMATION
            self.allowed_modules = []
        elif self.autonomy_level < 0.6:
            new_phase = AutonomyPhase.ASSISTED
            if "exploration" not in self.allowed_modules:
                self.allowed_modules.extend(["exploration", "reasoning"])
        elif self.autonomy_level < 0.8:
            new_phase = AutonomyPhase.EVOLUTIONARY
            full_modules = [
                "exploration", "reasoning", "simulation",
                "memory_consolidation", "strategy_creation",
                "connection_adaptation", "neural_creation",
            ]
            for m in full_modules:
                if m not in self.allowed_modules:
                    self.allowed_modules.append(m)
        else:
            new_phase = AutonomyPhase.REFLECTIVE
            all_modules = [
                "exploration", "reasoning", "simulation",
                "memory_consolidation", "strategy_creation",
                "connection_adaptation", "neural_creation",
                "self_modification", "meta_analysis",
                "goal_creation", "curiosity_driven_exploration",
            ]
            for m in all_modules:
                if m not in self.allowed_modules:
                    self.allowed_modules.append(m)

        if new_phase != old_phase:
            self.phase = new_phase
            self.phase_history.append({
                "timestamp": time.time(),
                "from_phase": old_phase.value,
                "to_phase": new_phase.value,
                "autonomy_level": self.autonomy_level,
                "maturity": self.maturity,
                "reliability": self.reliability,
            })

    def can_self_modify(self, module: str) -> bool:
        if self.phase == AutonomyPhase.FORMATION:
            return False
        if self.phase == AutonomyPhase.ASSISTED:
            return module in self.allowed_modules
        return True

    def can_explore_autonomously(self) -> bool:
        return self.phase in (AutonomyPhase.ASSISTED, AutonomyPhase.EVOLUTIONARY)

    def can_create_strategies(self) -> bool:
        return self.phase == AutonomyPhase.EVOLUTIONARY

    def can_self_modify_architecture(self) -> bool:
        return self.phase == AutonomyPhase.REFLECTIVE

    def can_create_goals(self) -> bool:
        return self.phase in (AutonomyPhase.EVOLUTIONARY, AutonomyPhase.REFLECTIVE)

    def can_curiosity_drive(self) -> bool:
        return self.phase == AutonomyPhase.REFLECTIVE

    def record_reflective_insight(self, insight: str) -> None:
        self.reflective_insights.append(insight)
        if len(self.reflective_insights) > 50:
            self.reflective_insights = self.reflective_insights[-25:]

    def get_state(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.value,
            "autonomy_level": round(float(self.autonomy_level), 4),
            "maturity": round(float(self.maturity), 4),
            "reliability": round(float(self.reliability), 4),
            "meta_awareness": round(float(self.meta_awareness), 4),
            "allowed_modules": self.allowed_modules,
            "phase_transitions": self.phase_history[-10:],
            "age_seconds": time.time() - self.creation_time,
            "reflective_insights": self.reflective_insights[-5:],
            "self_modification_count": self.self_modification_count,
        }

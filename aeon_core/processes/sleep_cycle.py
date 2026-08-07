from __future__ import annotations
import time
from enum import Enum
from dataclasses import dataclass, field


class SleepPhase(Enum):
    ACTIVE = "ACTIVE"
    ACQUISITION = "ACQUISITION"
    VALIDATION = "VALIDATION"
    ONTOLOGY_UPDATE = "ONTOLOGY_UPDATE"
    CONSOLIDATION = "CONSOLIDATION"
    REFLECTION = "REFLECTION"
    LEARNING = "LEARNING"
    SELF_EVALUATION = "SELF_EVALUATION"


PHASE_CYCLE = [
    SleepPhase.ACTIVE,
    SleepPhase.ACQUISITION,
    SleepPhase.VALIDATION,
    SleepPhase.ONTOLOGY_UPDATE,
    SleepPhase.CONSOLIDATION,
    SleepPhase.REFLECTION,
    SleepPhase.LEARNING,
    SleepPhase.SELF_EVALUATION,
]


@dataclass
class SleepState:
    current_phase: SleepPhase = SleepPhase.ACTIVE
    phase_start_time: float = field(default_factory=time.time)
    cycles_completed: int = 0
    tick_count: int = 0

    def phase_duration(self) -> float:
        return time.time() - self.phase_start_time

    def elapsed_ticks(self) -> int:
        return self.tick_count


class SleepCycle:

    def __init__(self):
        self.ticks_per_phase: int = 10
        self.min_tick_interval: float = 3.0
        self.max_tick_interval: float = 15.0
        self.transition_cooldown: float = 5.0

    def tick(self, state: SleepState) -> SleepPhase:
        state.tick_count += 1

        if state.tick_count >= self.ticks_per_phase:
            next_phase = self._next_phase(state.current_phase)
            state.current_phase = next_phase
            state.phase_start_time = time.time()
            state.tick_count = 0
            if next_phase == SleepPhase.ACTIVE:
                state.cycles_completed += 1

        return state.current_phase

    def _next_phase(self, current: SleepPhase) -> SleepPhase:
        idx = PHASE_CYCLE.index(current)
        return PHASE_CYCLE[(idx + 1) % len(PHASE_CYCLE)]

    def should_tick(self, state: SleepState) -> bool:
        return state.phase_duration() >= self.min_tick_interval

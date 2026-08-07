from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .cognitive_event import CognitiveEvent


@dataclass
class SchedulerState:
    total_events: int = 0
    processed_events: int = 0
    current_batch: int = 0
    total_batches: int = 0
    batch_size: int = 100
    is_processing: bool = False
    is_paused: bool = False
    reflection_cycles: int = 0
    consolidation_cycles: int = 0
    sleep_cycles: int = 0


@dataclass
class ProgressInfo:
    fraction: float = 0.0
    processed: int = 0
    total: int = 0
    batch: int = 0
    batches: int = 0
    is_complete: bool = False
    is_paused: bool = False


class CognitiveScheduler:
    def __init__(self, batch_size: int = 100):
        self.state = SchedulerState(batch_size=batch_size)
        self._on_batch_complete: Optional[Callable] = None
        self._on_reflection: Optional[Callable] = None
        self._on_consolidation: Optional[Callable] = None
        self._on_sleep: Optional[Callable] = None

    def on_batch_complete(self, callback: Callable) -> None:
        self._on_batch_complete = callback

    def on_reflection(self, callback: Callable) -> None:
        self._on_reflection = callback

    def on_consolidation(self, callback: Callable) -> None:
        self._on_consolidation = callback

    def on_sleep(self, callback: Callable) -> None:
        self._on_sleep = callback

    def schedule(self, events: List[CognitiveEvent]) -> List[List[CognitiveEvent]]:
        self.state.total_events = len(events)
        self.state.processed_events = 0
        self.state.current_batch = 0
        self.state.is_processing = True
        self.state.is_paused = False

        batches = []
        for i in range(0, len(events), self.state.batch_size):
            batch = events[i:i + self.state.batch_size]
            batches.append(batch)

        self.state.total_batches = len(batches)
        return batches

    def process_batch(self, batch: List[CognitiveEvent]) -> List[CognitiveEvent]:
        if self.state.is_paused:
            return []

        self.state.current_batch += 1
        self.state.processed_events += len(batch)

        if self._on_batch_complete:
            self._on_batch_complete(self.get_progress())

        return batch

    def do_reflection(self) -> None:
        self.state.reflection_cycles += 1
        if self._on_reflection:
            self._on_reflection(self.state)

    def do_consolidation(self) -> None:
        self.state.consolidation_cycles += 1
        if self._on_consolidation:
            self._on_consolidation(self.state)

    def do_sleep(self) -> None:
        self.state.sleep_cycles += 1
        if self._on_sleep:
            self._on_sleep(self.state)

    def pause(self) -> None:
        self.state.is_paused = True

    def resume(self) -> None:
        self.state.is_paused = False

    def get_progress(self) -> ProgressInfo:
        return ProgressInfo(
            fraction=self.state.processed_events / max(self.state.total_events, 1),
            processed=self.state.processed_events,
            total=self.state.total_events,
            batch=self.state.current_batch,
            batches=self.state.total_batches,
            is_complete=self.state.processed_events >= self.state.total_events,
            is_paused=self.state.is_paused,
        )

    def complete(self) -> None:
        self.state.is_processing = False

    def run_cycle(self, callback: Callable[[List[CognitiveEvent]], Any],
                  events: List[CognitiveEvent],
                  reflection_every: int = 5,
                  consolidation_every: int = 10,
                  sleep_every: int = 20) -> None:
        batches = self.schedule(events)

        for i, batch in enumerate(batches):
            if self.state.is_paused:
                break

            processed = self.process_batch(batch)
            if processed:
                callback(processed)

            if (i + 1) % reflection_every == 0:
                self.do_reflection()

            if (i + 1) % consolidation_every == 0:
                self.do_consolidation()

            if (i + 1) % sleep_every == 0:
                self.do_sleep()
                time.sleep(0.1)

        self.complete()

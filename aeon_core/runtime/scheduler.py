from __future__ import annotations
import time
import heapq
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass(order=True)
class ScheduledTask:
    next_run: float
    interval: float
    task_id: str = field(compare=False)
    callback: str = field(compare=False)

    def is_due(self) -> bool:
        return time.time() >= self.next_run

    def reschedule(self):
        self.next_run = time.time() + self.interval


class Scheduler:

    def __init__(self):
        self._tasks: list[ScheduledTask] = []
        self._callbacks: dict[str, Callable] = {}

    def register(self, task_id: str, callback: Callable, interval: float):
        self._callbacks[task_id] = callback
        task = ScheduledTask(
            next_run=time.time() + interval,
            interval=interval,
            task_id=task_id,
            callback=task_id,
        )
        heapq.heappush(self._tasks, task)

    def unregister(self, task_id: str):
        self._tasks = [t for t in self._tasks if t.task_id != task_id]
        heapq.heapify(self._tasks)
        self._callbacks.pop(task_id, None)

    def tick(self) -> list[tuple[str, float]]:
        executed = []
        now = time.time()
        while self._tasks and self._tasks[0].is_due():
            task = heapq.heappop(self._tasks)
            callback = self._callbacks.get(task.task_id)
            if callback:
                callback()
            task.reschedule()
            heapq.heappush(self._tasks, task)
            executed.append((task.task_id, task.next_run - now))
        return executed

    def pending_count(self) -> int:
        return len(self._tasks)

    def clear(self):
        self._tasks.clear()
        self._callbacks.clear()

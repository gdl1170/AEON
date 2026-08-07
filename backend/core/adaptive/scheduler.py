"""Adaptive Cognitive Scheduler.

A small priority/weighted executor that schedules cognitive tasks against a
worker pool whose size comes from the active runtime profile.
"""

from __future__ import annotations

import heapq
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional

log = logging.getLogger(__name__)


class CognitiveTask:
    __slots__ = ("task_id", "name", "fn", "priority", "scheduled_at", "started_at")

    def __init__(self, name: str, fn: Callable, priority: float = 0.5):
        self.task_id = str(uuid.uuid4())[:8]
        self.name = name
        self.fn = fn
        self.priority = priority
        self.scheduled_at = time.time()
        self.started_at: Optional[float] = None

    def __lt__(self, other: "CognitiveTask") -> bool:
        return self.priority > other.priority


class CognitiveScheduler:
    def __init__(self, pool_size: int = 1):
        self.pool_size = pool_size
        self._executor: Optional[ThreadPoolExecutor] = None
        self._queue: List[CognitiveTask] = []
        self._lock = threading.Lock()
        self._completed: List[dict] = []
        self._started = False

    def _ensure_pool(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=max(1, self.pool_size), thread_name_prefix="acos-sched"
            )
        return self._executor

    def resize(self, pool_size: int) -> None:
        self.pool_size = max(1, pool_size)

    def submit(self, name: str, fn: Callable, priority: float = 0.5) -> str:
        task = CognitiveTask(name, fn, priority)
        with self._lock:
            self._ensure_pool()
            heapq.heappush(self._queue, task)
        self._drain()
        return task.task_id

    def _drain(self) -> None:
        with self._lock:
            while self._queue:
                task = heapq.heappop(self._queue)
                task.started_at = time.time()
                self._executor.submit(self._run, task)

    def _run(self, task: CognitiveTask) -> None:
        try:
            task.fn()
        except Exception:
            log.exception("Cognitive task %s failed", task.name)
        finally:
            self._completed.append(
                {
                    "task_id": task.task_id,
                    "name": task.name,
                    "priority": task.priority,
                    "duration_s": round(time.time() - task.started_at, 4),
                }
            )
            if len(self._completed) > 500:
                self._completed = self._completed[-500:]

    def shutdown(self) -> None:
        if self._executor is not None:
            self._executor.shutdown(wait=False)
            self._executor = None

    def get_state(self) -> dict:
        return {
            "pool_size": self.pool_size,
            "queued": len(self._queue),
            "completed": len(self._completed),
            "recent": list(reversed(self._completed[-20:])),
        }

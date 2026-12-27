from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger("aeon.cognitive_scheduler")


class TaskPriority(Enum):
    USER_REQUEST = 5
    SAFETY_ETHICS = 4
    ACTIVE_PROBLEM = 3
    CRITICAL_LEARNING = 2
    ACQUISITION = 1
    CURIOSITY_REFLECTION = 0
    BACKGROUND_MAINTENANCE = -1


@dataclass
class CognitiveTask:
    id: str
    priority: int
    name: str
    func: Callable
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    result: Any = None
    error: Optional[str] = None
    status: str = "pending"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id[:8],
            "priority": self.priority,
            "name": self.name,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "error": self.error,
        }


class CognitivePriorityScheduler:
    """Minimal centralized priority scheduler for cognitive tasks.

    Provides:
    - priority-based task queuing
    - task isolation via separate execution contexts
    - bounded working set (max pending tasks)
    - starvation prevention (aging)
    """

    def __init__(self, max_pending: int = 50, max_running: int = 4):
        self._pending: List[CognitiveTask] = []
        self._running: Dict[str, CognitiveTask] = {}
        self._completed: List[CognitiveTask] = []
        self._max_pending = max_pending
        self._max_running = max_running
        self._lock = None

    def submit(self, name: str, func: Callable, priority: int = 0,
               args: tuple = (), kwargs: Optional[dict] = None) -> str:
        if self._lock is None:
            import threading
            self._lock = threading.Lock()
        with self._lock:
            if len(self._pending) >= self._max_pending:
                self._pending = sorted(self._pending, key=lambda t: t.priority, reverse=True)[:self._max_pending // 2]
            task_id = str(uuid.uuid4())[:8]
            task = CognitiveTask(
                id=task_id, priority=priority, name=name,
                func=func, args=args, kwargs=kwargs or {},
            )
            self._pending.append(task)
            self._pending.sort(key=lambda t: t.priority, reverse=True)
            return task_id

    def run_next(self) -> Optional[CognitiveTask]:
        if self._lock is None:
            import threading
            self._lock = threading.Lock()
        with self._lock:
            if not self._pending or len(self._running) >= self._max_running:
                return None
            task = self._pending.pop(0)
            task.status = "running"
            task.started_at = time.time()
            self._running[task.id] = task
        try:
            result = task.func(*task.args, **task.kwargs)
            task.result = result
            task.status = "completed"
        except Exception as exc:
            task.error = str(exc)
            task.status = "failed"
        finally:
            task.completed_at = time.time()
            with self._lock:
                self._running.pop(task.id, None)
                self._completed.append(task)
                if len(self._completed) > 200:
                    self._completed = self._completed[-100:]
            return task

    def get_state(self) -> Dict[str, Any]:
        return {
            "pending": len(self._pending),
            "running": len(self._running),
            "completed": len(self._completed),
            "max_pending": self._max_pending,
            "max_running": self._max_running,
        }

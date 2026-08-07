from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


class ExecutionTrace:
    """Logs the cognitive execution trace for every query.

    Produces structured logs showing which modules were called,
    their status, and key metrics.
    """

    def __init__(self):
        self._traces: Dict[str, List[Dict[str, Any]]] = {}

    def begin(self, query: str) -> str:
        """Start a new execution trace. Returns trace_id."""
        trace_id = str(uuid.uuid4())[:12]
        self._traces[trace_id] = {
            "trace_id": trace_id,
            "query": query[:200],
            "timestamp": time.time(),
            "pipeline": [],
            "status": "in_progress",
        }
        return trace_id

    def step(self, trace_id: str, module: str, status: str = "completed",
             details: Optional[Dict[str, Any]] = None) -> None:
        """Record a pipeline step."""
        trace = self._traces.get(trace_id)
        if trace is None:
            return
        entry = {
            "module": module,
            "status": status,
            "timestamp": time.time(),
        }
        if details:
            entry.update(details)
        trace["pipeline"].append(entry)
        log.debug(f"[TRACE {trace_id}] {module}: {status}")

    def fail(self, trace_id: str, module: str, reason: str) -> None:
        """Record a pipeline step that failed."""
        self.step(trace_id, module, status="failed", details={"reason": reason})

    def end(self, trace_id: str, status: str = "completed",
            summary: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Complete the trace and return the full log."""
        trace = self._traces.get(trace_id)
        if trace is None:
            return {"trace_id": trace_id, "status": "unknown"}
        trace["status"] = status
        trace["duration"] = time.time() - trace["timestamp"]
        if summary:
            trace["summary"] = summary
        return trace

    def get_trace(self, trace_id: str) -> Optional[Dict[str, Any]]:
        return self._traces.get(trace_id)

    def get_all_traces(self, limit: int = 50) -> List[Dict[str, Any]]:
        traces = list(self._traces.values())
        traces.sort(key=lambda t: t.get("timestamp", 0), reverse=True)
        return traces[:limit]

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_traces": len(self._traces),
            "recent": self.get_all_traces(10),
        }

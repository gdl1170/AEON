from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RetrievalStep:
    module: str = ""
    input: str = ""
    output: str = ""
    items_found: int = 0
    confidence: float = 0.0
    duration_ms: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


class KnowledgeRetrievalTrace:
    """Tracks every retrieval step in the knowledge pipeline.

    Records what was searched, what was found, and where the pipeline
    succeeded or failed for each query.
    """

    def __init__(self):
        self._traces: Dict[str, Dict[str, Any]] = {}
        self._start_times: Dict[str, float] = {}

    def begin(self, query: str, normalized_query: Optional[Any] = None) -> str:
        trace_id = f"audit_{int(time.time() * 1000000) % 1000000}"
        nq_dict = {}
        if normalized_query:
            nq_dict = {
                "entities": normalized_query.entities,
                "concepts": normalized_query.concepts,
                "search_terms": normalized_query.search_terms,
                "excluded_terms": normalized_query.excluded_terms,
            }
        self._traces[trace_id] = {
            "query": query,
            "normalized_query": nq_dict,
            "retrieval_steps": [],
            "started_at": time.time(),
        }
        self._start_times[trace_id] = time.time()
        return trace_id

    def step(
        self,
        trace_id: str,
        module: str,
        input_data: str = "",
        output_data: str = "",
        items_found: int = 0,
        confidence: float = 0.0,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        if trace_id not in self._traces:
            return
        start = self._start_times.get(trace_id, time.time())
        duration_ms = round((time.time() - start) * 1000, 2)
        step = RetrievalStep(
            module=module,
            input=input_data[:200],
            output=output_data[:200],
            items_found=items_found,
            confidence=confidence,
            duration_ms=duration_ms,
            details=details or {},
        )
        self._traces[trace_id]["retrieval_steps"].append({
            "module": step.module,
            "input": step.input,
            "output": step.output,
            "items_found": step.items_found,
            "confidence": step.confidence,
            "duration_ms": step.duration_ms,
            "details": step.details,
        })
        self._start_times[trace_id] = time.time()

    def end(self, trace_id: str) -> Optional[Dict[str, Any]]:
        if trace_id not in self._traces:
            return None
        trace = self._traces[trace_id]
        trace["duration_ms"] = round((time.time() - trace.get("started_at", time.time())) * 1000, 2)
        trace.pop("started_at", None)
        if trace_id in self._start_times:
            del self._start_times[trace_id]
        return trace

    def get_trace(self, trace_id: str) -> Optional[Dict[str, Any]]:
        return self._traces.get(trace_id)

    def get_all_traces(self, limit: int = 50) -> List[Dict[str, Any]]:
        sorted_traces = sorted(
            self._traces.values(),
            key=lambda t: t.get("started_at", 0) if "started_at" in t else t.get("duration_ms", 0),
            reverse=True,
        )
        return sorted_traces[:limit]

    def diagnose_failure(self, trace_id: str) -> Dict[str, Any]:
        """Identify where in the pipeline knowledge was lost."""
        trace = self._traces.get(trace_id)
        if not trace:
            return {"error": "trace not found"}

        steps = trace.get("retrieval_steps", [])
        # Only flag retrieval modules (not normalization/preprocessing steps)
        retrieval_modules = {
            "knowledge_sufficiency", "memory_retrieval", "knowledge_graph",
            "reasoning", "simulation", "entity_resolution",
        }
        failures = []
        for s in steps:
            module = s.get("module", "")
            if module in retrieval_modules:
                if s.get("items_found", 0) == 0 and s.get("confidence", 0) == 0:
                    failures.append({
                        "module": module,
                        "diagnosis": f"No items found in {module}",
                    })

        missing_entities = []
        if trace.get("normalized_query", {}).get("entities"):
            for e in trace["normalized_query"]["entities"]:
                found_in_steps = False
                for s in steps:
                    if e.lower() in s.get("output", "").lower():
                        found_in_steps = True
                        break
                if not found_in_steps:
                    missing_entities.append(e)

        return {
            "query": trace.get("query"),
            "total_steps": len(steps),
            "failed_steps": failures,
            "missing_entities": missing_entities,
            "last_successful_module": next(
                (s.get("module") for s in reversed(steps) if s.get("items_found", 0) > 0),
                None,
            ),
            "first_failed_module": next(
                (s.get("module") for s in steps if s.get("items_found", 0) == 0),
                None,
            ),
        }

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True, "total_audits": len(self._traces)}

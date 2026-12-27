from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np


@dataclass
class ProcedureStep:
    id: str
    description: str
    order: int
    preconditions: List[str] = field(default_factory=list)
    postconditions: List[str] = field(default_factory=list)
    expected_duration: float = 0.0
    dependencies: List[str] = field(default_factory=list)
    embedding: Optional[np.ndarray] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "description": self.description[:100],
            "order": self.order,
            "preconditions": self.preconditions[:3],
            "postconditions": self.postconditions[:3],
            "expected_duration": round(self.expected_duration, 2),
            "dependencies": self.dependencies[:5],
        }


@dataclass
class Procedure:
    id: str
    name: str
    description: str
    category: str
    steps: List[ProcedureStep]
    tags: List[str] = field(default_factory=list)
    embedding: Optional[np.ndarray] = None
    confidence: float = 0.5
    success_rate: float = 0.0
    execution_count: int = 0
    avg_duration: float = 0.0
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    version: int = 1
    source: str = "manual"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "name": self.name,
            "description": self.description[:100],
            "category": self.category,
            "steps": len(self.steps),
            "tags": self.tags[:5],
            "confidence": round(self.confidence, 3),
            "success_rate": round(self.success_rate, 3),
            "execution_count": self.execution_count,
            "avg_duration": round(self.avg_duration, 2),
            "version": self.version,
            "source": self.source,
            "age": round(time.time() - self.created_at, 1),
        }


@dataclass
class ExecutionRecord:
    id: str
    procedure_id: str
    start_time: float
    end_time: Optional[float] = None
    success: Optional[bool] = None
    steps_completed: int = 0
    total_steps: int = 0
    error: str = ""
    context: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8],
            "procedure_id": self.procedure_id[:8],
            "start_time": self.start_time,
            "end_time": self.end_time,
            "success": self.success,
            "steps_completed": self.steps_completed,
            "total_steps": self.total_steps,
            "duration": round(self.end_time - self.start_time, 2) if self.end_time else None,
            "error": self.error[:100] if self.error else "",
        }


#: Procedures recording how AEON itself answered; never retrieved as domain content.
ANSWER_PROCEDURE_CATEGORY = "answer_strategy"


class ProceduralMemory:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.procedures: Dict[str, Procedure] = {}
        self._name_index: Dict[str, str] = {}
        self._category_index: Dict[str, List[str]] = {}
        self._tag_index: Dict[str, List[str]] = {}
        self.execution_history: List[ExecutionRecord] = []

    def add_procedure(self, name: str, description: str, category: str,
                      steps: List[Dict], tags: List[str] = None,
                      confidence: float = 0.5, source: str = "manual") -> str:
        existing = self._name_index.get(name.lower().strip())
        if existing:
            proc = self.procedures[existing]
            proc.version += 1
            proc.updated_at = time.time()
            proc.confidence = min(1.0, proc.confidence + 0.05)
            if description:
                proc.description = description
            return existing

        pid = str(uuid.uuid4())[:8]
        proc_steps = []
        for i, s in enumerate(steps):
            emb = self.embed_fn(s.get("description", ""))
            proc_steps.append(ProcedureStep(
                id=str(uuid.uuid4())[:8],
                description=s.get("description", ""),
                order=s.get("order", i),
                preconditions=s.get("preconditions", []),
                postconditions=s.get("postconditions", []),
                expected_duration=s.get("expected_duration", 0.0),
                dependencies=s.get("dependencies", []),
                embedding=emb,
            ))
        emb = self.embed_fn(f"{name} {description}")
        proc = Procedure(
            id=pid, name=name, description=description,
            category=category, steps=proc_steps,
            tags=tags or [], embedding=emb,
            confidence=confidence, source=source,
        )
        self.procedures[pid] = proc
        self._name_index[name.lower().strip()] = pid
        self._category_index.setdefault(category, []).append(pid)
        for tag in (tags or []):
            self._tag_index.setdefault(tag.lower(), []).append(pid)
        return pid

    def get_procedure(self, proc_id: str) -> Optional[Procedure]:
        return self.procedures.get(proc_id)

    def find_procedure(self, name: str) -> Optional[Procedure]:
        nid = self._name_index.get(name.lower().strip())
        if nid:
            return self.procedures.get(nid)
        for p in self.procedures.values():
            if name.lower() in p.name.lower():
                return p
        return None

    def find_by_category(self, category: str) -> List[Procedure]:
        return [self.procedures[pid] for pid in self._category_index.get(category, [])
                if pid in self.procedures]

    def find_by_tag(self, tag: str) -> List[Procedure]:
        return [self.procedures[pid] for pid in self._tag_index.get(tag.lower(), [])
                if pid in self.procedures]

    def search(self, query: str, top_k: int = 10) -> List[Procedure]:
        q = query.lower()
        results = []
        for p in self.procedures.values():
            if q in p.name.lower() or q in p.description.lower():
                results.append(p)
            elif any(q in t for t in p.tags):
                results.append(p)
        return results[:top_k]

    def search_semantic(self, embedding: np.ndarray, top_k: int = 10,
                        category: Optional[str] = None) -> List[Procedure]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return []
        scored = []
        for p in self.procedures.values():
            if category and p.category != category:
                continue
            sim = float(np.dot(embedding, p.embedding) / (
                emb_norm * np.linalg.norm(p.embedding) + 1e-8
            ))
            scored.append((sim * p.confidence, p))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [p for _, p in scored[:top_k]]

    def record_execution(self, procedure_id: str, success: bool,
                         steps_completed: int = 0, error: str = "",
                         context: Dict = None) -> str:
        proc = self.procedures.get(procedure_id)
        if not proc:
            return ""
        eid = str(uuid.uuid4())[:8]
        record = ExecutionRecord(
            id=eid, procedure_id=procedure_id,
            start_time=time.time() - 1,
            end_time=time.time(),
            success=success, steps_completed=steps_completed,
            total_steps=len(proc.steps), error=error,
            context=context or {},
        )
        self.execution_history.append(record)
        proc.execution_count += 1
        if success:
            proc.success_rate = (
                (proc.success_rate * (proc.execution_count - 1) + 1.0)
                / proc.execution_count
            )
        else:
            proc.success_rate = (
                (proc.success_rate * (proc.execution_count - 1))
                / proc.execution_count
            )
        if len(self.execution_history) > 1000:
            self.execution_history = self.execution_history[-500:]
        return eid

    def remove_procedure(self, proc_id: str) -> bool:
        if proc_id not in self.procedures:
            return False
        _proc = self.procedures.pop(proc_id)
        self._name_index = {k: v for k, v in self._name_index.items() if v != proc_id}
        self._category_index = {k: [v for v in vs if v != proc_id]
                                for k, vs in self._category_index.items()}
        self._tag_index = {k: [v for v in vs if v != proc_id]
                           for k, vs in self._tag_index.items()}
        return True

    def get_statistics(self) -> Dict:
        categories = {}
        for p in self.procedures.values():
            categories[p.category] = categories.get(p.category, 0) + 1
        recent_execs = sorted(
            self.execution_history, key=lambda r: r.start_time, reverse=True,
        )[:10]
        return {
            "total_procedures": len(self.procedures),
            "categories": categories,
            "avg_confidence": round(
                float(np.mean([p.confidence for p in self.procedures.values()])), 3
            ) if self.procedures else 0,
            "avg_success_rate": round(
                float(np.mean([p.success_rate for p in self.procedures.values()])), 3
            ) if self.procedures else 0,
            "total_executions": len(self.execution_history),
            "recent_executions": [r.to_dict() for r in recent_execs],
            "top_procedures": sorted(
                [p.to_dict() for p in self.procedures.values()],
                key=lambda x: x["execution_count"], reverse=True,
            )[:5],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()

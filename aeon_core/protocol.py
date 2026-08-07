from __future__ import annotations

from typing import Any, Dict, List, Optional

from aeon_core.core import AeonCore


class CognitiveProtocol:
    def __init__(self, core: AeonCore) -> None:
        self._core = core

    def ingest(self, text: str) -> List[dict]:
        return self._core.process_text(text)

    def recall(self, concept: str) -> Optional[dict]:
        return self._core.query(concept)

    def evaluate(self, concept: str) -> Optional[dict]:
        obj = self._core.memory.retrieve(concept)
        if obj:
            return self._core.evaluator.evaluate(obj)
        obj = self._core.graph.find_by_concept(concept)
        if obj:
            return self._core.evaluator.evaluate(obj)
        return None

    def deduce(self, concept: str) -> List[dict]:
        obj = self._core.memory.retrieve(concept)
        if not obj:
            obj = self._core.graph.find_by_concept(concept)
        if obj:
            all_objects = self._core.graph.get_all()
            deductions = self._core.inference.deduce(all_objects)
            results = []
            for d in deductions:
                approved, reason = self._core.ethics.approve("create", d)
                if approved:
                    self._core.memory.store(d)
                    self._core.graph.add_object(d)
                    results.append({"deduction": d, "approved": True})
                else:
                    results.append({"deduction": d, "approved": False, "reason": reason})
            return results
        return []

    def stats(self) -> dict:
        return self._core.get_statistics()

    def history(self) -> List[dict]:
        return self._core.get_history()

    @property
    def _memory(self):
        return self._core.memory

    @property
    def _ontology(self):
        return self._core.graph

    @property
    def _ethics(self):
        return self._core.ethics

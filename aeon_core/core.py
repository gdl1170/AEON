from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from aeon_core.cognitive_object import CognitiveObject, EvolutionEvent, ObjectType
from aeon_core.cognitive_state import CognitiveState
from aeon_core.experience import Experience, ExperienceType
from aeon_core.events import CognitiveEvent
from aeon_core.protocol_v2 import CognitiveProtocol
from aeon_core.identity import Identity
from aeon_core.neural.language_network import LanguageNetwork as NaiveLanguageNetwork
from aeon_core.neural.concept_network import ConceptNetwork as NaiveConceptNetwork
from aeon_core.memory.memory_system import MemorySystem, WorkingMemory, SemanticMemory, EpisodicMemory
from aeon_core.ontology.knowledge_graph import KnowledgeGraph
from aeon_core.reasoning.inference_engine import InferenceEngine
from aeon_core.metacognition.evaluator import MetacognitiveEvaluator
from aeon_core.ethics.ethical_core import EthicalCore


def create_default_core(**kwargs: Any) -> AeonCore:
    return AeonCore(**kwargs)


class AeonCore:
    def __init__(
        self,
        language: Optional[NaiveLanguageNetwork] = None,
        concepts: Optional[NaiveConceptNetwork] = None,
        working: Optional[WorkingMemory] = None,
        semantic: Optional[SemanticMemory] = None,
        episodic: Optional[EpisodicMemory] = None,
        memory: Optional[MemorySystem] = None,
        graph: Optional[KnowledgeGraph] = None,
        inference: Optional[InferenceEngine] = None,
        evaluator: Optional[MetacognitiveEvaluator] = None,
        ethics: Optional[EthicalCore] = None,
        identity: Optional[Identity] = None,
    ) -> None:
        self._protocol = CognitiveProtocol(
            language=language, concepts=concepts,
            working=working, semantic=semantic, episodic=episodic,
            memory=memory, graph=graph, inference=inference,
            evaluator=evaluator, ethics=ethics, identity=identity,
        )
        self._state = self._protocol.state
        self._history: List[dict] = []

    @property
    def protocol(self) -> CognitiveProtocol:
        return self._protocol

    @property
    def state(self) -> CognitiveState:
        return self._state

    @property
    def language(self) -> NaiveLanguageNetwork:
        return self._protocol.language

    @property
    def concepts(self) -> NaiveConceptNetwork:
        return self._protocol.concepts

    @property
    def memory(self) -> MemorySystem:
        return self._protocol.memory

    @property
    def graph(self) -> KnowledgeGraph:
        return self._protocol.graph

    @property
    def inference(self) -> InferenceEngine:
        return self._protocol.inference

    @property
    def evaluator(self) -> MetacognitiveEvaluator:
        return self._protocol.evaluator

    @property
    def ethics(self) -> EthicalCore:
        return self._protocol.ethics

    @property
    def identity(self) -> Identity:
        return self._protocol.identity

    def process_text(self, text: str) -> List[dict]:
        experience = Experience(
            raw_input=text,
            origin="text_input",
            type=ExperienceType.TEXT_INPUT,
        )
        new_state, events = self._protocol.process_experience(experience)
        self._state = new_state

        all_objects = self.graph.get_all()
        results = []
        for obj in all_objects[-len(events):]:
            if obj.source.origin == "text_input":
                eval_result = self.evaluator.evaluate(obj)
                results.append({"object": obj, "evaluation": eval_result, "deductions": []})

        deductions = [o for o in all_objects if o.type == ObjectType.DEDUCTION]

        latest = self._protocol.get_history()
        if latest:
            entry = latest[-1]
            self._log_event("processed", text, {
                "objects_created": entry.get("objects_created", len(results)),
                "deductions": entry.get("deductions", len(deductions)),
                "events": entry.get("events", len(events)),
            })

        return results

    def query(self, concept: str) -> Optional[dict]:
        obj = self.memory.retrieve(concept)
        if obj:
            eval_result = self.evaluator.evaluate(obj)
            return {"object": obj, "evaluation": eval_result}
        obj = self.graph.find_by_concept(concept)
        if obj:
            eval_result = self.evaluator.evaluate(obj)
            return {"object": obj, "evaluation": eval_result}
        return None

    def get_statistics(self) -> dict:
        stats = self._protocol.get_statistics()
        stats["graph"] = {"size": stats.get("graph_size", 0)}
        return stats

    def get_history(self) -> List[dict]:
        hist = self._protocol.get_history()
        return hist[-200:] if hist else self._history[-200:]

    def _log_event(self, event: str, concept: str, detail: Any) -> None:
        self._history.append({
            "event": event, "concept": concept, "detail": detail, "timestamp": time.time(),
        })

    def process_event(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        if event_type == "create_object":
            from aeon_core.cognitive_object import CognitiveObject, SourceInfo
            obj = CognitiveObject(
                concept=data.get("concept", "unknown"),
                type=ObjectType(data.get("type", "concept")),
                source=SourceInfo(origin=data.get("origin", "system")),
                confidence=data.get("confidence", 0.5),
            )
            ev, result = self._protocol.create_object(obj)
            return {"success": result is not None, "object_id": obj.id if result else None, "events": [e.to_dict() for e in ev]}
        elif event_type == "trigger_inference":
            ev, deductions = self._protocol.trigger_inference()
            return {"success": True, "deductions": [d.to_dict() for d in deductions], "events": [e.to_dict() for e in ev]}
        elif event_type == "forget":
            ev, removed = self._protocol.forget_objects()
            return {"success": True, "removed": removed, "events": [e.to_dict() for e in ev]}
        elif event_type == "get_state":
            return {"state": self._state.snapshot(), "events": self._protocol.event_log.to_dict(50)}
        return {"success": False, "error": f"Unknown event type: {event_type}"}

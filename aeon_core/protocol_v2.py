from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from aeon_core.cognitive_object import (
    CognitiveObject, ObjectStatus, ObjectType, SourceInfo, EvolutionEvent, Relation,
)
from aeon_core.cognitive_state import CognitiveState, EthicalState, Goals, MetacognitiveState
from aeon_core.experience import Experience, ExperienceType
from aeon_core.events import CognitiveEvent, EventLog, EventType
from aeon_core.identity import Identity
from aeon_core.neural.language_network import LanguageNetwork as NaiveLanguageNetwork
from aeon_core.neural.concept_network import ConceptNetwork as NaiveConceptNetwork
from aeon_core.memory.memory_system import (
    MemorySystem, WorkingMemory, SemanticMemory, EpisodicMemory,
)
from aeon_core.ontology.knowledge_graph import KnowledgeGraph
from aeon_core.reasoning.inference_engine import InferenceEngine
from aeon_core.metacognition.evaluator import MetacognitiveEvaluator
from aeon_core.ethics.ethical_core import EthicalCore


@dataclass
class EthicalAssessment:
    score: float = 1.0
    approved: bool = True
    warnings: List[str] = field(default_factory=list)
    principles: List[str] = field(default_factory=list)
    notes: str = ""
    severity: str = "info"

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "approved": self.approved,
            "warnings": self.warnings,
            "principles": self.principles,
            "notes": self.notes,
            "severity": self.severity,
        }


class CognitiveLog:
    def __init__(self) -> None:
        self._entries: List[str] = []

    def write(self, line: str) -> None:
        ts = time.strftime("%H:%M:%S", time.localtime())
        self._entries.append(f"[{ts}] {line}")

    def get(self, n: int = 50) -> List[str]:
        return self._entries[-n:]

    def clear(self) -> None:
        self._entries.clear()

    def snapshot(self) -> List[str]:
        return list(self._entries)


class CognitiveProtocol:
    EPOCH_CYCLE = 10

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
        self._language = language or NaiveLanguageNetwork()
        self._concepts = concepts or NaiveConceptNetwork(self._language)
        self._working = working or WorkingMemory()
        self._semantic = semantic or SemanticMemory()
        self._episodic = episodic or EpisodicMemory()
        self._memory = memory or MemorySystem(self._working, self._semantic, self._episodic)
        self._graph = graph or KnowledgeGraph(self._language)
        self._inference = inference or InferenceEngine()
        self._evaluator = evaluator or MetacognitiveEvaluator()
        self._ethics = ethics or EthicalCore()
        self._identity = identity or Identity()
        self._event_log = EventLog()
        self._cognitive_log = CognitiveLog()
        self._state = CognitiveState(
            working_memory=self._working,
            semantic_memory=self._semantic,
            episodic_memory=self._episodic,
            memory=self._memory,
            graph=self._graph,
            ethics=self._ethics,
            identity=self._identity,
        )
        self._history: List[dict] = []

    @property
    def state(self) -> CognitiveState:
        return self._state

    @property
    def event_log(self) -> EventLog:
        return self._event_log

    @property
    def cognitive_log(self) -> CognitiveLog:
        return self._cognitive_log

    # ── Primary entry point ──────────────────────────────────────────

    def process(self, state: Optional[CognitiveState] = None,
                 experience: Optional[Experience] = None) -> Tuple[CognitiveState, List[CognitiveEvent]]:
        if experience is None:
            experience = Experience(raw_input="", origin="internal")
        if state is not None:
            self._state = state
        return self.process_experience(experience)

    def process_experience(self, experience: Experience) -> Tuple[CognitiveState, List[CognitiveEvent]]:
        events: List[CognitiveEvent] = []
        phase_timings: Dict[str, float] = {}
        t0 = time.time()

        self._state.cycle_count += 1
        self._state.last_experience_time = time.time()
        self._cognitive_log.write(f"Experience: {experience.raw_input[:60]}")

        # Phase 1 ─ Language analysis
        tokens, entities = self._language.analyze(experience.input)
        self._cognitive_log.write(f"  Language: {len(tokens)} tokens, {len(entities)} entities")
        phase_timings["language"] = time.time() - t0
        t1 = time.time()

        # Phase 2 ─ Concept extraction
        existing = self._graph.get_all()
        raw_objects = self._concepts.extract(tokens, entities, existing)
        phase_timings["concept_extraction"] = time.time() - t1
        t2 = time.time()

        # Phase 3 ─ Ethical evaluation (advisory)
        created_objects: List[CognitiveObject] = []
        approved_count = 0
        blocked_count = 0
        for obj in raw_objects:
            obj.source.timestamp = experience.timestamp
            d_ev, approved_obj = self._evaluate_ethics("create", obj, experience)
            events.extend(d_ev)
            if approved_obj is not None:
                created_objects.append(approved_obj)
                approved_count += 1
            else:
                blocked_count += 1
                events.append(CognitiveEvent(
                    type=EventType.ETHICS_REJECTED,
                    source="cognitive_protocol",
                    object_id=obj.id,
                    object_concept=obj.concept,
                    description=f"Object rejected by ethics: {obj.concept}",
                ))
        self._cognitive_log.write(f"  Ethics: {approved_count} approved, {blocked_count} blocked")
        self._state.ethical_state.total_evaluations += len(raw_objects)
        self._state.ethical_state.blocked += blocked_count
        phase_timings["ethics"] = time.time() - t2
        t3 = time.time()

        # Phase 4 ─ Memory store + Graph update
        stored_ids: List[str] = []
        for obj in created_objects:
            store_ev, stored = self._store_object(obj)
            events.extend(store_ev)
            stored_ids.append(obj.id)
            link_ev = self._link_to_experience(obj, experience)
            events.extend(link_ev)
        self._cognitive_log.write(f"  Storage: {len(created_objects)} objects stored")
        phase_timings["storage"] = time.time() - t3
        t4 = time.time()

        # Phase 5 ─ Inference → candidate objects
        all_objects = self._graph.get_all()
        candidates = self._inference.deduce(all_objects)

        accepted_deductions: List[CognitiveObject] = []
        for d in candidates:
            candidate_id = d.id
            d.id = ""
            d.id = candidate_id
            d.source.timestamp = experience.timestamp
            d.evolution_history.append(EvolutionEvent(
                timestamp=time.time(),
                event_type="deduced",
                description=f"deduced from {experience.input[:50]}",
            ))
            approve_ev, approved = self._evaluate_ethics("create", d, experience)
            events.extend(approve_ev)
            if approved:
                store_ev, _ = self._store_object(d)
                events.extend(store_ev)
                accepted_deductions.append(d)
                self._state.total_deductions += 1
                events.append(CognitiveEvent(
                    type=EventType.INFERENCE_GENERATED,
                    source="cognitive_protocol",
                    object_id=d.id,
                    object_concept=d.concept,
                    description=f"Inference generated: {d.concept}",
                    details={"rule": d.properties.get("rule", "")},
                ))
            else:
                events.append(CognitiveEvent(
                    type=EventType.OBJECT_REJECTED,
                    source="cognitive_protocol",
                    object_id=d.id,
                    object_concept=d.concept,
                    description=f"Inference rejected by ethics: {d.concept}",
                ))
        self._cognitive_log.write(f"  Inference: {len(accepted_deductions)} accepted, {len(candidates) - len(accepted_deductions)} rejected")
        phase_timings["inference"] = time.time() - t4
        t5 = time.time()

        # Phase 6 ─ Consolidation (every EPOCH_CYCLE)
        if self._state.cycle_count % self.EPOCH_CYCLE == 0:
            merge_events = self._consolidate()
            events.extend(merge_events)
            self._cognitive_log.write(f"  Consolidation: {len(merge_events)} actions")

        # Phase 7 ─ Metacognitive evaluation (advisory)
        eval_events = self._update_metacognition()
        events.extend(eval_events)
        phase_timings["metacognition"] = time.time() - t5
        t6 = time.time()
        self._cognitive_log.write(f"  Metacognition: evaluated {self._graph.size()} objects")

        # Phase 8 ─ Identity update
        ident_events = self._update_identity()
        events.extend(ident_events)
        phase_timings["identity"] = time.time() - t6

        # Phase 9 ─ Update state statistics
        self._update_statistics()

        # Protocol completed event
        events.append(CognitiveEvent(
            type=EventType.PROTOCOL_COMPLETED,
            source="cognitive_protocol",
            object_id=experience.id,
            description=f"Protocol completed for experience {experience.id[:8]}",
            details={
                "cycle": self._state.cycle_count,
                "objects_created": len(created_objects),
                "inferences_accepted": len(accepted_deductions),
                "total_events": len(events),
                "phase_timings": phase_timings,
            },
        ))

        # Log experience event
        events.append(CognitiveEvent(
            type=EventType.EXPERIENCE_LOGGED,
            source="cognitive_protocol",
            object_id=experience.id,
            description=f"Experience processed: {experience.raw_input[:60]}",
            details={
                "objects_created": len(created_objects),
                "inferences_accepted": len(accepted_deductions),
                "phase_timings": phase_timings,
            },
        ))

        for ev in events:
            self._event_log.append(ev)
            self._state.total_events += 1

        self._cognitive_log.write(f"  State: cycle={self._state.cycle_count}, objects={self._state.total_objects_created}, events={self._state.total_events}")
        self._log_history(experience, created_objects, accepted_deductions, events, phase_timings)

        return self._state, events

    # ── Primitive operations ─────────────────────────────────────────

    def create_object(self, obj: CognitiveObject, experience: Optional[Experience] = None) -> Tuple[List[CognitiveEvent], Optional[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        d_ev, approved = self._evaluate_ethics("create", obj, experience)
        events.extend(d_ev)
        if not approved:
            return events, None
        store_ev, stored = self._store_object(obj)
        events.extend(store_ev)
        events.append(CognitiveEvent(
            type=EventType.OBJECT_CREATED,
            source="primitive",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Object created: {obj.concept}",
        ))
        return events, obj

    def update_object(self, obj_id: str, delta: Dict[str, Any]) -> Tuple[List[CognitiveEvent], Optional[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        obj = self._graph.get(obj_id)
        if not obj:
            obj = self._memory.retrieve(obj_id)
            if not obj:
                all_objs = self._memory.retrieve_all()
                for o in all_objs:
                    if o.id == obj_id:
                        obj = o
                        break
        if not obj:
            events.append(CognitiveEvent(
                type=EventType.OBJECT_REJECTED,
                source="primitive",
                object_id=obj_id,
                description=f"Object {obj_id} not found for update",
            ))
            return events, None

        for key, value in delta.items():
            if key == "properties" and isinstance(value, dict):
                obj.properties.update(value)
            elif key == "confidence":
                obj.confidence = max(0.0, min(1.0, float(value)))
            elif key == "importance":
                obj.importance = max(0.0, min(1.0, float(value)))

        obj.evolution_history.append(EvolutionEvent(
            timestamp=time.time(),
            event_type="updated",
            description=f"Updated fields: {', '.join(delta.keys())}",
        ))

        events.append(CognitiveEvent(
            type=EventType.OBJECT_UPDATED,
            source="primitive",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Object updated: {obj.concept}",
            details={"updated_fields": list(delta.keys())},
        ))
        return events, obj

    def merge_objects(self, target_id: str, source_id: str) -> Tuple[List[CognitiveEvent], Optional[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        target = self._graph.get(target_id)
        source = self._graph.get(source_id)
        if not target or not source:
            events.append(CognitiveEvent(
                type=EventType.OBJECT_REJECTED,
                source="primitive",
                description=f"Merge failed: target={target_id} found={target is not None}, source={source_id} found={source is not None}",
            ))
            return events, None

        self._graph._merge_into(target, source)
        self._graph.remove_object(source.id)

        events.append(CognitiveEvent(
            type=EventType.OBJECT_MERGED,
            source="primitive",
            object_id=target.id,
            object_concept=target.concept,
            description=f"Merged {source.concept} into {target.concept}",
            details={"source_id": source.id, "source_concept": source.concept},
        ))
        return events, target

    def split_object(self, obj_id: str, split_points: List[str]) -> Tuple[List[CognitiveEvent], List[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        obj = self._graph.get(obj_id)
        if not obj:
            return events, []
        children: List[CognitiveObject] = []
        for i, prop_key in enumerate(split_points):
            val = obj.properties.pop(prop_key, None)
            if val is None:
                continue
            child = CognitiveObject(
                concept=f"{obj.concept}_{prop_key}",
                type=obj.type,
                properties={prop_key: val},
                source=SourceInfo(origin="split", timestamp=time.time()),
                confidence=obj.confidence * 0.9,
                importance=obj.importance * 0.5,
            )
            child.relations.append(Relation(
                predicate="part_of", target_id=obj.id, confidence=1.0, source="cognitive_protocol",
            ))
            self._store_object(child)
            children.append(child)
            events.append(CognitiveEvent(
                type=EventType.OBJECT_SPLIT,
                source="cognitive_protocol",
                object_id=child.id,
                object_concept=child.concept,
                description=f"Object split from {obj.concept}: {prop_key}",
                details={"parent_id": obj.id, "property": prop_key, "value": val},
            ))
        obj.revision += 1
        obj.last_update = time.time()
        return events, children

    def remove_relation(self, source_id: str, predicate: str, target_id: str) -> Tuple[List[CognitiveEvent], bool]:
        events: List[CognitiveEvent] = []
        source = self._graph.get(source_id)
        if not source:
            return events, False
        before = len(source.relations)
        source.relations = [
            r for r in source.relations
            if not (r.predicate == predicate and r.target_id == target_id)
        ]
        if len(source.relations) < before:
            source.revision += 1
            source.last_update = time.time()
            events.append(CognitiveEvent(
                type=EventType.RELATION_REMOVED,
                source="cognitive_protocol",
                object_id=source_id,
                object_concept=source.concept,
                description=f"Relation removed: {predicate} -> {target_id}",
                details={"predicate": predicate, "target_id": target_id},
            ))
            return events, True
        return events, False

    def mark_object(self, obj_id: str) -> Tuple[List[CognitiveEvent], bool]:
        events: List[CognitiveEvent] = []
        obj = self._graph.get(obj_id)
        if not obj:
            all_objs = self._memory.retrieve_all()
            for o in all_objs:
                if o.id == obj_id:
                    obj = o
                    break
        if not obj:
            return events, False
        obj.mark()
        events.append(CognitiveEvent(
            type=EventType.OBJECT_UPDATED,
            source="cognitive_protocol",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Object marked: {obj.concept} -> {ObjectStatus.MARKED.value}",
            details={"status": obj.status.value},
        ))
        return events, True

    def link_objects(self, source_id: str, predicate: str, target_id: str, confidence: float = 1.0) -> Tuple[List[CognitiveEvent], bool]:
        events: List[CognitiveEvent] = []
        source = self._graph.get(source_id)
        target = self._graph.get(target_id)
        if not source or not target:
            events.append(CognitiveEvent(
                type=EventType.OBJECT_REJECTED,
                source="primitive",
                description=f"Link failed: source={source_id} or target={target_id} not found",
            ))
            return events, False

        source.relations.append(Relation(
            predicate=predicate, target_id=target_id, confidence=confidence, source="cognitive_protocol",
        ))
        events.append(CognitiveEvent(
            type=EventType.RELATION_CREATED,
            source="primitive",
            object_id=source_id,
            object_concept=source.concept,
            description=f"Relation {predicate} from {source.concept} to {target.concept}",
            details={"predicate": predicate, "target_id": target_id, "target_concept": target.concept},
        ))
        return events, True

    def unlink_objects(self, source_id: str, predicate: str, target_id: str) -> Tuple[List[CognitiveEvent], bool]:
        events: List[CognitiveEvent] = []
        source = self._graph.get(source_id)
        if not source:
            return events, False
        before = len(source.relations)
        source.relations = [
            r for r in source.relations
            if not (r.predicate == predicate and r.target_id == target_id)
        ]
        if len(source.relations) < before:
            events.append(CognitiveEvent(
                type=EventType.OBJECT_UNLINKED,
                source="primitive",
                object_id=source_id,
                object_concept=source.concept,
                description=f"Removed relation {predicate} from {source.concept}",
                details={"predicate": predicate, "target_id": target_id},
            ))
            return events, True
        return events, False

    def validate_object(self, obj_id: str) -> Tuple[List[CognitiveEvent], Optional[Dict[str, Any]]]:
        events: List[CognitiveEvent] = []
        obj = self._graph.get(obj_id)
        if not obj:
            return events, None
        result = self._evaluator.evaluate(obj)
        events.append(CognitiveEvent(
            type=EventType.OBJECT_VALIDATED,
            source="primitive",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Object validated: {obj.concept}",
            details={"knowledge_level": result.get("knowledge_level"), "confidence": result.get("confidence")},
        ))
        return events, result

    def evaluate_ethics(self, action: str, obj: CognitiveObject, context: Optional[dict] = None) -> Tuple[List[CognitiveEvent], bool]:
        return self._evaluate_ethics(action, obj, None, context)

    def evaluate_confidence(self, obj_id: str) -> Tuple[List[CognitiveEvent], Optional[float]]:
        events: List[CognitiveEvent] = []
        obj = self._graph.get(obj_id)
        if not obj:
            all_objs = self._memory.retrieve_all()
            for o in all_objs:
                if o.id == obj_id:
                    obj = o
                    break
        if not obj:
            return events, None
        result = self._evaluator.evaluate(obj)
        conf = result.get("confidence", obj.confidence)
        events.append(CognitiveEvent(
            type=EventType.OBJECT_VALIDATED,
            source="primitive",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Confidence evaluated: {conf:.3f}",
            details={"confidence": conf},
        ))
        return events, conf

    def consolidate_memory(self) -> Tuple[CognitiveState, List[CognitiveEvent]]:
        return self._consolidate_full()

    def forget_objects(self) -> Tuple[List[CognitiveEvent], int]:
        events: List[CognitiveEvent] = []
        removed = self._memory.decay()
        if removed > 0:
            events.append(CognitiveEvent(
                type=EventType.MEMORY_DECAYED,
                source="cognitive_protocol",
                description=f"Memory decay removed {removed} objects",
                details={"removed_count": removed},
            ))
            events.append(CognitiveEvent(
                type=EventType.OBJECT_FORGOTTEN,
                source="cognitive_protocol",
                description=f"{removed} objects forgotten by memory decay",
                details={"removed_count": removed},
            ))
        return events, removed

    def trigger_inference(self, seed_concept: Optional[str] = None) -> Tuple[List[CognitiveEvent], List[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        all_objects = self._graph.get_all()
        candidates = self._inference.deduce(all_objects)

        accepted: List[CognitiveObject] = []
        for d in candidates:
            approve_ev, approved = self._evaluate_ethics("create", d, None)
            events.extend(approve_ev)
            if approved:
                store_ev, _ = self._store_object(d)
                events.extend(store_ev)
                accepted.append(d)
                events.append(CognitiveEvent(
                    type=EventType.INFERENCE_GENERATED,
                    source="cognitive_protocol",
                    object_id=d.id,
                    object_concept=d.concept,
                    description=f"Inference produced: {d.concept}",
                ))

        return events, accepted

    def trigger_simulation(self, seed_concept: str) -> Tuple[List[CognitiveEvent], List[Dict[str, Any]]]:
        events: List[CognitiveEvent] = []
        events.append(CognitiveEvent(
            type=EventType.INFERENCE_GENERATED,
            source="cognitive_protocol",
            description="Simulation requested but not implemented in v0.2",
            details={"seed_concept": seed_concept},
        ))
        return events, []

    def update_identity(self, delta: Optional[Dict[str, Any]] = None) -> Tuple[List[CognitiveEvent], List[dict]]:
        if delta is None:
            delta = {}
        events: List[CognitiveEvent] = []
        changes = self._identity.update(delta)
        for c in changes:
            events.append(CognitiveEvent(
                type=EventType.IDENTITY_UPDATED,
                source="cognitive_protocol",
                description=f"Identity changed: {c['field']} from {c.get('old')} to {c.get('new')}",
                details=c,
            ))
        return events, changes

    def update_goals(self) -> Tuple[List[CognitiveEvent], List[dict]]:
        events: List[CognitiveEvent] = []
        events.append(CognitiveEvent(
            type=EventType.GOAL_UPDATED,
            source="cognitive_protocol",
            description="Goal update cycle (placeholder in v0.2)",
        ))
        return events, []

    def update_metacognition(self) -> Tuple[List[CognitiveEvent], Dict[str, Any]]:
        events: List[CognitiveEvent] = []
        result = self._run_metacognition()
        events.extend(result.get("_events", []))
        return events, result

    def register_experience(self, experience: Experience) -> List[CognitiveEvent]:
        log_event = CognitiveEvent(
            type=EventType.EXPERIENCE_LOGGED,
            source="cognitive_protocol",
            object_id=experience.id,
            description=f"Experience registered: {experience.type.value} from {experience.origin}",
            details={"type": experience.type.value, "origin": experience.origin},
        )
        self._event_log.append(log_event)
        self._state.total_events += 1
        self._cognitive_log.write(f"Register: {experience.type.value} from {experience.origin}")
        return [log_event]

    log_experience = register_experience

    # ── Internal helpers ─────────────────────────────────────────────

    def _evaluate_ethics(self, action: str, obj: CognitiveObject,
                          experience: Optional[Experience] = None,
                          context: Optional[dict] = None) -> Tuple[List[CognitiveEvent], Optional[CognitiveObject]]:
        events: List[CognitiveEvent] = []
        ctx = context or {}
        if experience:
            ctx["experience_id"] = experience.id
            ctx["experience_type"] = experience.type.value
        verdict = self._ethics.evaluate(action, obj, ctx)

        assessment = EthicalAssessment(
            approved=verdict.approved,
            severity=verdict.severity,
            notes=verdict.reason,
        )
        if verdict.principle:
            assessment.principles.append(verdict.principle.value)
        if verdict.actions:
            assessment.warnings.extend(verdict.actions)
        if not verdict.approved:
            assessment.score = 0.0 if verdict.severity == "block" else 0.3
            event_type = EventType.ETHICS_REJECTED if verdict.severity == "block" else EventType.ETHICS_WARNING
            events.append(CognitiveEvent(
                type=event_type,
                source="ethical_core",
                object_id=obj.id,
                object_concept=obj.concept,
                description=f"Ethics: {verdict.reason}",
                details={"action": action, "principle": verdict.principle.value if verdict.principle else None,
                         "severity": verdict.severity, "assessment": assessment.to_dict()},
            ))
            if verdict.severity == "block":
                return events, None
        else:
            assessment.score = 1.0
            events.append(CognitiveEvent(
                type=EventType.ETHICS_EVALUATION_COMPLETED,
                source="ethical_core",
                object_id=obj.id,
                object_concept=obj.concept,
                description=f"Ethics passed: {action} on {obj.concept}",
                details={"assessment": assessment.to_dict()},
            ))
        return events, obj

    def _store_object(self, obj: CognitiveObject) -> Tuple[List[CognitiveEvent], CognitiveObject]:
        events: List[CognitiveEvent] = []
        self._memory.store(obj)
        self._graph.add_object(obj)
        self._state.total_objects_created += 1
        events.append(CognitiveEvent(
            type=EventType.OBJECT_CREATED,
            source="cognitive_protocol",
            object_id=obj.id,
            object_concept=obj.concept,
            description=f"Stored: {obj.concept} ({obj.type.value})",
            details={"type": obj.type.value, "confidence": obj.confidence},
        ))
        return events, obj

    def _link_to_experience(self, obj: CognitiveObject, experience: Experience) -> List[CognitiveEvent]:
        events: List[CognitiveEvent] = []
        obj.evolution_history.append(EvolutionEvent(
            timestamp=experience.timestamp,
            event_type="experienced",
            description=f"From: {experience.input[:80]}",
        ))
        obj.source.timestamp = experience.timestamp
        obj.source.origin = experience.origin
        return events

    def _consolidate(self) -> List[CognitiveEvent]:
        events: List[CognitiveEvent] = []
        merged = self._graph.merge_similar(0.85)
        for m in merged:
            events.append(CognitiveEvent(
                type=EventType.OBJECT_MERGED,
                source="cognitive_protocol",
                description=f"Auto-merged similar objects: {m}",
                details={"merged_id": m},
            ))
        decayed = self._memory.decay()
        if decayed > 0:
            events.append(CognitiveEvent(
                type=EventType.MEMORY_DECAYED,
                source="cognitive_protocol",
                description=f"Decayed {decayed} objects",
                details={"removed": decayed},
            ))
        if events:
            events.insert(0, CognitiveEvent(
                type=EventType.MEMORY_CONSOLIDATED,
                source="cognitive_protocol",
                description=f"Consolidation cycle ({len(events)} actions)",
            ))
        return events

    def _consolidate_full(self) -> Tuple[CognitiveState, List[CognitiveEvent]]:
        events = self._consolidate()
        return self._state, events

    def _update_metacognition(self) -> List[CognitiveEvent]:
        events: List[CognitiveEvent] = []
        all_objects = self._graph.get_all()
        for obj in all_objects[-20:]:
            result = self._evaluator.evaluate(obj)

        conflicts = self._evaluator.detect_conflicts(all_objects)
        for c in conflicts:
            events.append(CognitiveEvent(
                type=EventType.CONFLICT_DETECTED,
                source="metacognitive_evaluator",
                description=c,
                details={"conflict": c},
            ))

        events.append(CognitiveEvent(
            type=EventType.METACOGNITION_UPDATED,
            source="cognitive_protocol",
            description=f"Metacognition evaluated {len(all_objects)} objects, {len(conflicts)} conflicts",
            details={"total_objects": len(all_objects), "conflicts": len(conflicts)},
        ))
        return events

    def _update_identity(self) -> List[CognitiveEvent]:
        events: List[CognitiveEvent] = []
        stats = {
            "total_objects": float(self._state.total_objects_created),
            "total_deductions": float(self._state.total_deductions),
            "avg_confidence": self._state.average_confidence,
            "graph_size": float(self._graph.size()),
            "cycles": float(self._state.cycle_count),
        }
        ident_events, changes = self.update_identity({"statistics": stats})
        events.extend(ident_events)
        return events

    def _update_statistics(self) -> None:
        all_objects = self._graph.get_all()
        if all_objects:
            self._state.average_confidence = round(
                sum(o.confidence for o in all_objects) / len(all_objects), 4
            )
        else:
            self._state.average_confidence = 0.0

    def _run_metacognition(self) -> Dict[str, Any]:
        all_objects = self._graph.get_all()
        conflicts = self._evaluator.detect_conflicts(all_objects)
        return {
            "total_objects": len(all_objects),
            "conflicts": conflicts,
            "conflict_count": len(conflicts),
            "memory_stats": self._memory.statistics(),
            "timestamp": time.time(),
            "_events": [],
        }

    def _log_history(self, experience: Experience, created: List[CognitiveObject],
                      deductions: List[CognitiveObject], events: List[CognitiveEvent],
                      phase_timings: Dict[str, float]) -> None:
        self._history.append({
            "cycle": self._state.cycle_count,
            "experience_id": experience.id,
            "input": experience.input[:100],
            "objects_created": len(created),
            "deductions": len(deductions),
            "events": len(events),
            "phase_timings": phase_timings,
            "timestamp": time.time(),
        })
        if len(self._history) > 500:
            self._history = self._history[-500:]

    def get_history(self) -> List[dict]:
        return list(self._history)

    def get_statistics(self) -> dict:
        return {
            "state": self._state.snapshot(),
            "graph_size": self._graph.size(),
            "memory": self._memory.statistics(),
            "ethics": self._ethics.get_statistics(),
            "event_log_size": self._event_log.size(),
        }

    # ── Module accessors (for backward compatibility) ────────────────

    @property
    def language(self) -> NaiveLanguageNetwork:
        return self._language

    @property
    def concepts(self) -> NaiveConceptNetwork:
        return self._concepts

    @property
    def memory(self) -> MemorySystem:
        return self._memory

    @property
    def graph(self) -> KnowledgeGraph:
        return self._graph

    @property
    def inference(self) -> InferenceEngine:
        return self._inference

    @property
    def evaluator(self) -> MetacognitiveEvaluator:
        return self._evaluator

    @property
    def ethics(self) -> EthicalCore:
        return self._ethics

    @property
    def identity(self) -> Identity:
        return self._identity

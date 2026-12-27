from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from aeon_core.cognitive_object import (
    CognitiveObject, ObjectType, Relation, SourceInfo, EvolutionEvent,
)


class InferenceRule:
    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        raise NotImplementedError


class IsATransitiveRule(InferenceRule):
    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        is_a_chain: Dict[str, List[Tuple[str, float]]] = {}
        for obj in objects:
            for rel in obj.relations:
                if rel.predicate == "is_a":
                    sub = obj.concept.lower()
                    sup = self._find_concept(rel.target_id, objects)
                    if sup:
                        is_a_chain.setdefault(sub, []).append((sup.lower(), rel.confidence))
        deductions: List[CognitiveObject] = []
        for obj in objects:
            concept = obj.concept.lower()
            ancestors = self._walk_isa(concept, is_a_chain, set())
            for ancestor, conf in ancestors:
                if not self._has_relation(obj, "is_a", ancestor, objects):
                    deduction = CognitiveObject(
                        concept=f"{concept}_is_a_{ancestor}",
                        type=ObjectType.DEDUCTION,
                        properties={"rule": "is_a_transitive", "subject": concept,
                                    "predicate": "is_a", "object": ancestor},
                        confidence=conf,
                        source=SourceInfo(origin="inference"),
                        importance=0.3,
                    )
                    obj2 = CognitiveObject(concept=ancestor)
                    obj2.id = ""
                    deduction.add_relation("is_a", obj2, confidence=conf)
                    deductions.append(deduction)
        return deductions

    def _walk_isa(self, concept: str, chain: Dict[str, List[Tuple[str, float]]],
                  visited: Set[str]) -> List[Tuple[str, float]]:
        if concept in visited:
            return []
        visited.add(concept)
        results: List[Tuple[str, float]] = []
        for parent, conf in chain.get(concept, []):
            results.append((parent, conf))
            for grandparent, gconf in self._walk_isa(parent, chain, visited):
                results.append((grandparent, conf * gconf))
        return results

    def _find_concept(self, obj_id: str, objects: List[CognitiveObject]) -> Optional[str]:
        for o in objects:
            if o.id == obj_id:
                return o.concept
        return None

    def _has_relation(self, obj: CognitiveObject, predicate: str,
                      target_concept: str, objects: List[CognitiveObject]) -> bool:
        for rel in obj.relations:
            if rel.predicate == predicate:
                tgt = self._find_concept(rel.target_id, objects)
                if tgt and tgt.lower() == target_concept:
                    return True
        return False


class PropertyInheritanceRule(InferenceRule):
    INHERITANCE_DISCOUNT = 0.9

    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        is_a_map: Dict[str, List[str]] = {}
        property_map: Dict[str, List[Tuple[str, any, float]]] = {}
        for obj in objects:
            for rel in obj.relations:
                if rel.predicate == "is_a":
                    is_a_map.setdefault(obj.concept.lower(), []).append(rel.target_id)
            for rel in obj.relations:
                if rel.predicate == "property_of":
                    target_concept = self._resolve_concept(rel.target_id, objects)
                    if target_concept:
                        for k, v in obj.properties.items():
                            if k not in ("subject", "predicate"):
                                property_map.setdefault(target_concept.lower(), []).append((k, v, obj.confidence * rel.confidence))
        deductions = []
        for obj in objects:
            concept = obj.concept.lower()
            parents = is_a_map.get(concept, [])
            for pid in parents:
                parent_concept = self._resolve_concept(pid, objects)
                if parent_concept:
                    props = property_map.get(parent_concept.lower(), [])
                    for prop_name, prop_val, conf in props:
                        if prop_name in obj.properties:
                            continue
                        inherited_conf = conf * self.INHERITANCE_DISCOUNT
                        deduction = CognitiveObject(
                            concept=f"{concept}_inherits_{prop_name}",
                            type=ObjectType.DEDUCTION,
                            properties={"rule": "property_inheritance", "subject": concept,
                                        "predicate": prop_name, "value": prop_val,
                                        "inherited_from": parent_concept},
                            confidence=inherited_conf,
                            source=SourceInfo(origin="inference"),
                            importance=0.25,
                        )
                        deductions.append(deduction)
        return deductions

    def _resolve_concept(self, obj_id: str, objects: List[CognitiveObject]) -> Optional[str]:
        for o in objects:
            if o.id == obj_id:
                return o.concept
        return None


class ContradictionRule(InferenceRule):
    OPPOSITE_VERBS = {"congela": "bolle", "bolle": "congela",
                      "solidifica": "fonde", "fonde": "solidifica",
                      "freezes": "boils", "boils": "freezes"}

    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        by_subject: Dict[str, List[CognitiveObject]] = {}
        for obj in objects:
            sub = obj.properties.get("subject", "").lower()
            if sub:
                by_subject.setdefault(sub, []).append(obj)
        deductions = []
        for subject, facts in by_subject.items():
            for i in range(len(facts)):
                for j in range(i + 1, len(facts)):
                    a, b = facts[i], facts[j]
                    pred_a = a.properties.get("predicate", "")
                    pred_b = b.properties.get("predicate", "")
                    val_a = a.properties.get("value")
                    val_b = b.properties.get("value")
                    if pred_a == pred_b and val_a is not None and val_b is not None and val_a != val_b:
                        deductions.append(self._make_conflict(subject, pred_a, val_a, val_b, a, b,
                                                               f"same predicate '{pred_a}', different values"))
                    if pred_a in self.OPPOSITE_VERBS and self.OPPOSITE_VERBS[pred_a] == pred_b:
                        deductions.append(self._make_conflict(subject, pred_a, val_a, val_b, a, b,
                                                               f"opposite predicates: {pred_a} vs {pred_b}"))
        return deductions

    def _make_conflict(self, subject: str, predicate: str, val_a, val_b, source_a, source_b, reason: str) -> CognitiveObject:
        return CognitiveObject(
            concept=f"conflict_{subject}_{predicate}",
            type=ObjectType.DEDUCTION,
            properties={"rule": "contradiction_detection", "subject": subject,
                        "predicate": predicate, "value_a": val_a, "value_b": val_b, "reason": reason},
            confidence=min(source_a.confidence, source_b.confidence) * 0.8,
            source=SourceInfo(origin="inference"),
            importance=0.5,
        )


class InductiveReasoningRule(InferenceRule):
    MIN_PROPERTIES = 2
    MIN_INSTANCES = 2

    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        concept_props: Dict[tuple, List[CognitiveObject]] = {}
        for obj in objects:
            if obj.type != ObjectType.CONCEPT:
                continue
            key = tuple(sorted(obj.properties.keys()))
            concept_props.setdefault(key, []).append(obj)

        deductions: List[CognitiveObject] = []
        for props_key, group in concept_props.items():
            if len(group) < self.MIN_INSTANCES or len(props_key) < self.MIN_PROPERTIES:
                continue

            labels = [c.concept for c in group]
            category_concept = f"categoria_{'_'.join(labels[:2])}"

            for obj in group:
                if self._has_relation(obj, "is_a", category_concept, objects):
                    continue

                deduction = CognitiveObject(
                    concept=f"{obj.concept}_is_a_{category_concept}",
                    type=ObjectType.DEDUCTION,
                    properties={"rule": "inductive_generalization", "subject": obj.concept,
                                "predicate": "is_a", "object": category_concept,
                                "instances": labels},
                    confidence=0.6,
                    source=SourceInfo(origin="inference"),
                    importance=0.3,
                )
                cat_obj = CognitiveObject(concept=category_concept)
                cat_obj.id = ""
                deduction.add_relation("is_a", cat_obj, confidence=0.6)
                deductions.append(deduction)

        return deductions

    def _has_relation(self, obj: CognitiveObject, predicate: str,
                      target_concept: str, objects: List[CognitiveObject]) -> bool:
        for rel in obj.relations:
            if rel.predicate == predicate:
                tgt = self._find_concept(rel.target_id, objects)
                if tgt and tgt.lower() == target_concept:
                    return True
        return False

    def _find_concept(self, obj_id: str, objects: List[CognitiveObject]) -> Optional[str]:
        for o in objects:
            if o.id == obj_id:
                return o.concept
        return None


class AnalogicalReasoningRule(InferenceRule):
    MIN_COMMON_PROPERTIES = 2

    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        candidates = [o for o in objects if o.type in (ObjectType.CONCEPT, ObjectType.FACT)]
        deductions: List[CognitiveObject] = []

        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                a, b = candidates[i], candidates[j]
                common = set(a.properties.keys()) & set(b.properties.keys()) - {"subject", "predicate"}
                if len(common) < self.MIN_COMMON_PROPERTIES:
                    continue

                if self._has_relation(a, "analogous_to", b.concept, objects):
                    continue
                if self._has_relation(b, "analogous_to", a.concept, objects):
                    continue

                deduction = CognitiveObject(
                    concept=f"analogy_{a.concept}_{b.concept}",
                    type=ObjectType.DEDUCTION,
                    properties={"rule": "analogical_reasoning", "subject": a.concept,
                                "predicate": "analogous_to", "object": b.concept,
                                "common_properties": sorted(common)},
                    confidence=min(a.confidence, b.confidence) * 0.7,
                    source=SourceInfo(origin="inference"),
                    importance=0.3,
                )
                b_obj = CognitiveObject(concept=b.concept)
                b_obj.id = ""
                deduction.add_relation("analogous_to", b_obj, confidence=min(a.confidence, b.confidence) * 0.7)
                deductions.append(deduction)

        return deductions

    def _has_relation(self, obj: CognitiveObject, predicate: str,
                      target_concept: str, objects: List[CognitiveObject]) -> bool:
        for rel in obj.relations:
            if rel.predicate == predicate:
                tgt = self._find_concept(rel.target_id, objects)
                if tgt and tgt.lower() == target_concept:
                    return True
        return False

    def _find_concept(self, obj_id: str, objects: List[CognitiveObject]) -> str | None:
        for o in objects:
            if o.id == obj_id:
                return o.concept
        return None


CONSTRAINT_PREDICATES = {
    "is_equal_to",
    "is_not_equal_to",
    "is_ordered_before",
    "depends_on",
    "mutually_exclusive_with",
    "requires",
}


class ConstraintReasoningRule(InferenceRule):
    def apply(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        constraints = []
        for obj in objects:
            for rel in obj.relations:
                if rel.predicate in CONSTRAINT_PREDICATES:
                    target_obj = self._find_object(rel.target_id, objects)
                    if target_obj is not None:
                        constraints.append((obj, target_obj, rel.predicate, rel.confidence))

        deductions: List[CognitiveObject] = []
        for a, b, predicate, conf in constraints:
            status = self._evaluate(a, b, predicate, objects)
            if status == "UNKNOWN":
                continue
            deductions.append(
                CognitiveObject(
                    concept=f"constraint_{a.concept}_{predicate}_{b.concept}",
                    type=ObjectType.DEDUCTION,
                    properties={
                        "rule": "constraint_reasoning",
                        "subject": a.concept,
                        "predicate": predicate,
                        "object": b.concept,
                        "status": status,
                        "evidence": self._evidence(a, b, predicate),
                    },
                    confidence=conf * 0.9,
                    source=SourceInfo(origin="inference"),
                    importance=0.4,
                )
            )
        return deductions

    def _evaluate(self, a: CognitiveObject, b: CognitiveObject, predicate: str, objects: List[CognitiveObject]) -> str:
        if predicate == "is_equal_to":
            return self._check_equal(a, b)
        if predicate == "is_not_equal_to":
            return self._check_not_equal(a, b)
        if predicate == "is_ordered_before":
            return self._check_ordered_before(a, b)
        if predicate == "depends_on":
            return self._check_depends_on(a, b)
        if predicate == "mutually_exclusive_with":
            return self._check_mutually_exclusive(a, b)
        if predicate == "requires":
            return self._check_requires(a, b)
        return "UNKNOWN"

    def _common_properties(self, a: CognitiveObject, b: CognitiveObject) -> dict[str, tuple[object, object]]:
        ignore = {"subject", "predicate", "rule", "status", "evidence", "object"}
        return {
            k: (a.properties[k], b.properties[k])
            for k in a.properties.keys() & b.properties.keys()
            if k not in ignore
        }

    def _check_equal(self, a: CognitiveObject, b: CognitiveObject) -> str:
        common = self._common_properties(a, b)
        if not common:
            return "UNKNOWN"
        for va, vb in common.values():
            if va != vb:
                return "VIOLATED"
        return "SATISFIED"

    def _check_not_equal(self, a: CognitiveObject, b: CognitiveObject) -> str:
        common = self._common_properties(a, b)
        if not common:
            return "UNKNOWN"
        for va, vb in common.values():
            if va == vb:
                return "VIOLATED"
        return "SATISFIED"

    def _check_ordered_before(self, a: CognitiveObject, b: CognitiveObject) -> str:
        av = a.properties.get("value")
        bv = b.properties.get("value")
        if av is None or bv is None:
            return "UNKNOWN"
        if not isinstance(av, (int, float)) or not isinstance(bv, (int, float)):
            return "UNKNOWN"
        if av < bv:
            return "SATISFIED"
        if av > bv:
            return "VIOLATED"
        return "UNKNOWN"

    def _check_depends_on(self, a: CognitiveObject, b: CognitiveObject) -> str:
        bs = b.properties.get("status")
        if bs is None:
            return "UNKNOWN"
        if bs in {"failed", "missing", "error"}:
            return "VIOLATED"
        if bs in {"active", "ready", "completed"}:
            return "SATISFIED"
        return "UNKNOWN"

    def _check_mutually_exclusive(self, a: CognitiveObject, b: CognitiveObject) -> str:
        as_ = a.properties.get("status")
        bs = b.properties.get("status")
        if as_ is None or bs is None:
            return "UNKNOWN"
        if as_ == "active" and bs == "active":
            return "VIOLATED"
        return "SATISFIED"

    def _check_requires(self, a: CognitiveObject, b: CognitiveObject) -> str:
        bs = b.properties.get("status")
        if bs is None:
            return "UNKNOWN"
        if bs in {"missing", "absent", "failed"}:
            return "VIOLATED"
        if bs in {"active", "ready", "present"}:
            return "SATISFIED"
        return "UNKNOWN"

    def _evidence(self, a: CognitiveObject, b: CognitiveObject, predicate: str) -> dict:
        return {
            "subject_id": a.id,
            "object_id": b.id,
            "common_properties": sorted(self._common_properties(a, b).keys()),
        }

    def _find_concept(self, obj_id: str, objects: List[CognitiveObject]) -> str | None:
        for o in objects:
            if o.id == obj_id:
                return o.concept
        return None

    def _find_object(self, obj_id: str, objects: List[CognitiveObject]) -> CognitiveObject | None:
        for o in objects:
            if o.id == obj_id:
                return o
        return None


class InferenceEngine:
    def __init__(self):
        self._rules: List[InferenceRule] = []
        self._register_default_rules()

    def _register_default_rules(self) -> None:
        self._rules.append(IsATransitiveRule())
        self._rules.append(PropertyInheritanceRule())
        self._rules.append(ContradictionRule())
        self._rules.append(InductiveReasoningRule())
        self._rules.append(AnalogicalReasoningRule())
        self._rules.append(ConstraintReasoningRule())

    def deduce(self, objects: List[CognitiveObject]) -> List[CognitiveObject]:
        deductions: List[CognitiveObject] = []
        for rule in self._rules:
            try:
                deductions.extend(rule.apply(objects))
            except Exception:
                continue
        return deductions

    def validate_deduction(self, deduction: CognitiveObject, premises: List[CognitiveObject]) -> float:
        if not premises:
            return 0.0
        conf = 1.0
        for p in premises:
            conf *= p.confidence
        return min(conf, 1.0)

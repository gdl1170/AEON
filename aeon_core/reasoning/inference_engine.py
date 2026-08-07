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


class InferenceEngine:
    def __init__(self):
        self._rules: List[InferenceRule] = []
        self._register_default_rules()

    def _register_default_rules(self) -> None:
        self._rules.append(IsATransitiveRule())
        self._rules.append(PropertyInheritanceRule())
        self._rules.append(ContradictionRule())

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

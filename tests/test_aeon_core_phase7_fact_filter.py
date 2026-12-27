"""Phase 7 compares only FACT objects, and its output is unchanged.

A conflict is recorded only for two FACT objects whose similarity exceeds
0.9. Phase 7 used to compute the similarity of EVERY pair before checking
the type; the runtime held no FACT objects at all (measured: 322 CONCEPT,
57 DEDUCTION, 11 EXPERIENCE after 300 questions), so all that work was
wasted and per-question latency grew with uptime
(ADR docs/plans/aeon_core_double_stack_adr_2026-12-05.md, §2.1).

The reference implementation below is the pre-fix loop, kept verbatim, so
equivalence is checked against what the code did before, not against a
re-derivation of it.
"""
import random

from aeon_core.models.cognitive_object import CognitiveObject, ObjectType
from aeon_core.protocol.cognitive_protocol import CognitiveProtocol


def _protocol(objects):
    proto = CognitiveProtocol.__new__(CognitiveProtocol)
    proto.objects = {o.object_id: o for o in objects}
    return proto


def _reference_conflicts(objects):
    conflicts = []
    objects_list = list(objects)
    for i in range(len(objects_list)):
        for j in range(i + 1, len(objects_list)):
            o1, o2 = objects_list[i], objects_list[j]
            sim = o1.similarity(o2)
            if sim > 0.9 and o1.object_type == ObjectType.FACT and o2.object_type == ObjectType.FACT:
                p1 = set(o1.properties.keys())
                p2 = set(o2.properties.keys())
                common = p1 & p2
                for key in common:
                    if o1.properties[key] != o2.properties[key]:
                        conflicts.append({
                            "object_a": o1.object_id,
                            "object_b": o2.object_id,
                            "property": key,
                            "value_a": o1.properties[key],
                            "value_b": o2.properties[key],
                            "severity": "medium",
                        })
    return conflicts


def _objects(seed, n=60):
    rng = random.Random(seed)
    types = [ObjectType.FACT, ObjectType.CONCEPT, ObjectType.DEDUCTION, ObjectType.EXPERIENCE]
    base = [rng.uniform(-1, 1) for _ in range(8)]
    out = []
    for i in range(n):
        # half the vectors sit near one direction so similarity > 0.9 occurs
        if rng.random() < 0.5:
            vec = [b + rng.uniform(-0.05, 0.05) for b in base]
        else:
            vec = [rng.uniform(-1, 1) for _ in range(8)]
        props = {k: rng.choice(["x", "y"]) for k in rng.sample(["a", "b", "c"], 2)}
        out.append(CognitiveObject(object_id=f"o{i:03d}", object_type=rng.choice(types),
                                   vector=vec, properties=props,
                                   confidence=rng.uniform(0, 1)))
    return out


def test_no_fact_objects_means_no_similarity_is_computed(monkeypatch):
    calls = []
    original = CognitiveObject.similarity

    def counting(self, other):
        calls.append(1)
        return original(self, other)

    monkeypatch.setattr(CognitiveObject, "similarity", counting)
    objs = [o for o in _objects(1) if o.object_type != ObjectType.FACT]
    out = _protocol(objs)._phase7_metacognitive(None)
    assert out.conflicts == []
    assert calls == []


def test_only_fact_pairs_are_compared(monkeypatch):
    calls = []
    original = CognitiveObject.similarity

    def counting(self, other):
        calls.append((self.object_type, other.object_type))
        return original(self, other)

    monkeypatch.setattr(CognitiveObject, "similarity", counting)
    objs = _objects(2)
    n_fact = sum(1 for o in objs if o.object_type == ObjectType.FACT)
    _protocol(objs)._phase7_metacognitive(None)
    assert len(calls) == n_fact * (n_fact - 1) // 2
    assert all(a == ObjectType.FACT and b == ObjectType.FACT for a, b in calls)


def test_output_is_identical_to_the_pre_fix_loop():
    found_any = False
    for seed in range(20):
        objs = _objects(seed)
        out = _protocol(objs)._phase7_metacognitive(None)
        ref = _reference_conflicts(objs)
        assert out.conflicts == ref
        found_any = found_any or bool(ref)
        confs = [o.confidence for o in objs]
        assert out.confidence == sum(confs) / len(confs)
    assert found_any, "fixture must produce at least one conflict to be a real check"


def test_empty_protocol_is_unchanged():
    out = _protocol([])._phase7_metacognitive(None)
    assert out.conflicts == [] and out.confidence == 0.5

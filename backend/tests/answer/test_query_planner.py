"""R12 — planner: decomposizione, answer_mode, limits e sub-queries
deterministiche (spec R12 §4, §8, §45)."""

import pytest

from core.answer import planner
from core.answer.models import MAX_BRANCHING, MAX_EVIDENCE, MAX_HOPS, MAX_INFERENCE_STEPS
from core.answer.query_understanding import understand


def _plan_for(q, entities=None):
    return planner.plan(understand(q, entities or []))


def test_steps_for_unknown_no_entities():
    p = _plan_for("che cos'è la robaccia inesistente?")
    assert p.steps == ["UNKNOWN"]
    assert p.mode == "abstain"


def test_plan_direct_factual():
    p = _plan_for("cos'è X?", ["X"])
    assert p.steps == ["single_hop"]
    assert p.mode == "direct"
    assert p.answer_mode == "direct"


def test_plan_multihop_answer_mode():
    p = _plan_for("in che modo X è collegato a Y?", ["X", "Y"])
    assert p.needs_multi_hop is True
    assert "multi_hop" in p.mode
    assert p.answer_mode == "explanatory"


def test_plan_ids_deterministic():
    a = _plan_for("cos'è la Ultimate Raspberry?", ["Ultimate Raspberry"])
    b = _plan_for("cos'è la Ultimate Raspberry?", ["Ultimate Raspberry"])
    assert a.plan_id == b.plan_id
    assert a.query_id == b.query_id
    assert a.query_id != b.plan_id


def test_plan_limits_default():
    p = _plan_for("cos'è X?", ["X"])
    assert p.limits["max_hops"] <= MAX_HOPS
    assert p.limits["max_branching"] <= MAX_BRANCHING
    assert p.limits["max_evidence"] <= MAX_EVIDENCE
    assert p.limits["max_inference_steps"] <= MAX_INFERENCE_STEPS


def test_plan_limits_override_capped():
    p = planner.plan(
        understand("in che modo X è collegato a Y?", ["X", "Y"]),
        limit_overrides={"max_hops": 9, "max_branching": 99},
    )
    assert p.limits["max_hops"] == MAX_HOPS  # capped al canonico
    assert p.limits["max_branching"] == MAX_BRANCHING


def test_plan_limits_override_exact():
    p = planner.plan(
        understand("in che modo X è collegato a Y?", ["X", "Y"]),
        limit_overrides={"max_hops": 2},
    )
    assert p.limits["max_hops"] == 2


def test_sub_queries_multihop():
    p = _plan_for("in che modo X è collegato a Y?", ["X", "Y"])
    assert len(p.sub_queries) == 2
    # id stable + parent link
    names = sorted([s.entities[0] for s in p.sub_queries])
    assert names == ["x", "y"]
    for s in p.sub_queries:
        assert s.parent_query_id == p.query_id
        assert s.hops >= 1


def test_sub_queries_not_for_direct():
    p = _plan_for("cos'è X?", ["X"])
    assert p.sub_queries == []


def test_plan_to_dict_roundtrip():
    p = _plan_for("in che modo X è collegato a Y?", ["X", "Y"])
    d = p.to_dict()
    assert d["needs_multi_hop"] is True
    assert d["mode"] == "multi_hop"
    assert d["answer_mode"] == "explanatory"
    assert len(d["sub_queries"]) == 2
    assert set(d) >= {"steps", "plan_id", "query_id", "limits", "sub_queries"}
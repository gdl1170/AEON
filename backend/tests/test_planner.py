"""GoalPlanner tests — real KG grounding only, no fabricated subgoals."""

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.planner import GoalPlanner, PlanResult


def _seed_kg() -> EnhancedKnowledgeGraph:
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        a = kg.add_node("Python", node_type="concept", confidence=0.9)
        b = kg.add_node("Programming", node_type="concept", confidence=0.8)
        c = kg.add_node("Syntax", node_type="concept", confidence=0.7)
        d = kg.add_node("Interpreter", node_type="concept", confidence=0.6)
        kg.add_edge(a, b, "is_a", confidence=0.85)
        kg.add_edge(a, c, "has_part", confidence=0.75)
        kg.add_edge(b, d, "related_to", confidence=0.65)
        kg.add_edge(c, d, "related_to", confidence=0.55)
    return kg


def _label(node) -> str:
    return getattr(node, "label", "") or ""


def _ids(kg) -> dict:
    return {getattr(n, "label", ""): str(i)
            for i, n in enumerate(kg.nodes.values())}


def _embed(q: str):
    rng = np.random.default_rng(sum(ord(ch) for ch in q))
    return rng.standard_normal(384)


class TestConceptResolution:
    def test_plan_decomposes_two_concepts_via_path(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("spiega Python rispetto a Programming",
                         concepts=["Python", "Programming"])
        assert isinstance(r, PlanResult)
        assert r.decomposed is True
        assert len(r.steps) >= 2
        # every goal is a real KG label
        labels = set(getattr(n, "label", "") for n in kg.nodes.values())
        for s in r.steps:
            assert s.goal in labels, f"fabricated goal {s.goal!r}"

    def test_unknown_concepts_single_honest_answer_step(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("descrivi la foglia quercia veloce",
                         concepts=["UnlikeAnyNode"])
        assert r.decomposed is False
        assert len(r.steps) == 1
        assert r.steps[0].executor == "ANSWER"
        assert r.steps[0].confidence == 0.0
        assert r.steps[0].grounding == []

    def test_empty_goal_returns_no_plan(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("")
        assert r.decomposed is False
        assert r.steps == []

    def test_semantic_search_grounds_single_node(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("che cos'è Python", concepts=[])
        assert r.steps
        # grounded steps reference real KG node ids
        known_ids = set(kg.nodes.keys())
        for s in r.steps:
            assert s.source_ids, "step must cite KG source ids"
            assert all(sid in known_ids for sid in s.source_ids)

    def test_label_match_from_goal_text(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        # no external concepts; the goal text names a real KG label
        r = planner.plan("parlami di Syntax")
        # Syntax exists in the KG → always grounds on it (last step is the root)
        assert r.steps
        assert r.steps[-1].goal == "Syntax"
        assert r.steps[-1].source_ids[0] in kg.nodes


class TestGroundedDecomposition:
    def test_path_steps_cover_real_chain(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python come Programmazione", concepts=["Python"])
        if r.decomposed:
            # every intermediate came from the real path
            for s in r.steps:
                assert s.source_ids[0] in kg.nodes

    def test_hierarchy_decomposition_is_bottom_up(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            root = kg.add_node("Language", node_type="concept", confidence=0.9)
            py = kg.add_node("Python", node_type="concept", confidence=0.8)
            js = kg.add_node("JavaScript", node_type="concept", confidence=0.7)
            kg.add_edge(py, root, "is_a", confidence=0.8)
            kg.add_edge(js, root, "is_a", confidence=0.8)
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("spiega Language", concepts=["Language"])
        assert r.decomposed is True
        labels = [s.goal for s in r.steps]
        assert "Python" in labels and "JavaScript" in labels
        assert "Language" in labels  # root resolved last
        assert r.steps[-1].goal == "Language"

    def test_neighbor_decomposition_drops_non_existent_edges(self):
        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            root = kg.add_node("Engineering", node_type="concept", confidence=0.8)
            sub = kg.add_node("Mechanics", node_type="concept", confidence=0.7)
            kg.add_edge(root, sub, "has_part", confidence=0.7)
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("ingegneria meccanica", concepts=["Engineering"])
        assert r.decomposed is True
        assert r.steps[0].goal == "Mechanics"
        assert r.steps[-1].goal == "Engineering"

    def test_confidence_comes_from_real_nodes(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python vs Syntax", concepts=["Python", "Syntax"])
        for s in r.steps:
            nid = s.source_ids[0]
            node = kg.nodes[nid]
            expected = getattr(node, "confidence", 0.0)
            assert abs(s.confidence - expected) < 1e-6


class TestReplan:
    def test_replan_removes_failed_steps(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python vs Programming", concepts=["Python", "Programming"])
        if len(r.steps) > 1:
            n = len(r.steps)
            r2 = planner.replan("Python vs Programming", r, [0])
            assert len(r2.steps) == n - 1
            # step_ids are preserved from the original plan (execution tracking)
            assert 0 not in [s.step_id for s in r2.steps]
            if n > 2:
                assert r2.decomposed is True

    def test_replan_all_failed_to_answer(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python vs Programming", concepts=["Python", "Programming"])
        r2 = planner.replan("Python vs Programming", r, list(range(len(r.steps))))
        assert r2.decomposed is False
        assert r2.steps[0].executor == "ANSWER"

    def test_replan_with_no_failures_is_unchanged(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python vs Programming", concepts=["Python", "Programming"])
        r2 = planner.replan("Python vs Programming", r, [])
        assert len(r2.steps) == len(r.steps)
        assert [s.goal for s in r2.steps] == [s.goal for s in r.steps]


class TestPlanSerialization:
    def test_to_dict_round_trip(self):
        kg = _seed_kg()
        planner = GoalPlanner(kg, embed_fn=_embed)
        r = planner.plan("Python vs Programming", concepts=["Python", "Programming"])
        d = r.to_dict()
        assert d["goal"]
        assert "decomposed" in d and "steps" in d
        assert d["steps"]
        for s in d["steps"]:
            assert set(s) >= {"step_id", "goal", "executor",
                              "grounding", "source_ids", "confidence"}

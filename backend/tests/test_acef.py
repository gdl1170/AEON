from __future__ import annotations

import pytest
import time
from core.acef_engine import AdaptiveCognitiveEducationFramework
from models.acef_models import (
    ConceptMastery,
    EducationGoal,
    KnowledgeGap,
    LearningStrategy,
    LearningTask,
    CurriculumNode,
    EducationPhase,
    ACEFMetrics,
)

from core.evolutionary_memory import EvolutionaryMemory
from core.ontology_engine import OntologyEngine
from core.kacf_engine import KACFEngine
from core.goal_manager import GoalManager


def _make_acef():
    memory = EvolutionaryMemory()
    ontology = OntologyEngine(embed_fn=lambda x: [0.0] * 384)
    kg = type("KG", (), {"add_node": lambda *a, **kw: None, "add_edge": lambda *a, **kw: None})()
    fp = type("FP", (), {"parse": lambda *a, **kw: None})()
    ee = type("EE", (), {"record_experience": lambda *a, **kw: None})()
    kacf = KACFEngine(memory, ontology, kg, fp, ee, embed_fn=lambda x: [0.0] * 384)

    reasoning = type("R", (), {
        "deduce": lambda *a, **kw: type("o", (), {"confidence": 0.7})(),
    })()
    simulation = type("S", (), {
        "simulate": lambda *a, **kw: type("o", (), {"confidence": 0.6})(),
    })()
    goal_manager = GoalManager()
    curiosity = type("C", (), {
        "identify_knowledge_gaps": lambda *a, **kw: [],
        "compute_curiosity": lambda *a, **kw: 0.5,
        "knowledge_gaps": [],
        "generate_internal_questions": lambda *a, **kw: [],
    })()
    evaluator = type("E", (), {"error_history": [0.1, 0.2, 0.15]})()
    embed_fn = lambda x: [0.0] * 384

    return AdaptiveCognitiveEducationFramework(
        memory=memory,
        ontology=ontology,
        reasoning=reasoning,
        simulation=simulation,
        goal_manager=goal_manager,
        curiosity_engine=curiosity,
        kacf_engine=kacf,
        evaluator=evaluator,
        embed_fn=embed_fn,
    )


def test_acef_creation():
    acef = _make_acef()
    assert acef.metrics.total_cycles == 0
    assert acef.get_state()["metrics"]["total_cycles"] == 0


def test_analyze_profile():
    acef = _make_acef()
    profile = acef.analyze_profile("mathematics")
    assert profile.domain == "mathematics"
    assert 0.0 <= profile.knowledge_level <= 1.0
    assert profile.to_dict()["domain"] == "mathematics"


def test_build_curriculum():
    acef = _make_acef()
    nodes = acef.build_curriculum("physics")
    assert len(nodes) > 0
    curriculum = acef.get_curriculum("physics")
    assert len(curriculum) == len(nodes)


def test_create_goal():
    acef = _make_acef()
    goal = acef.create_goal("mathematics", "Learn calculus", 0.8, 0.7)
    assert goal.domain == "mathematics"
    assert goal.description == "Learn calculus"
    assert goal.active
    assert acef.metrics.total_goals == 1
    assert acef.metrics.active_goals == 1


def test_get_goals():
    acef = _make_acef()
    acef.create_goal("physics", "Learn mechanics", 0.8, 0.5)
    goals = acef.get_goals()
    assert len(goals) == 1
    assert goals[0]["domain"] == "physics"


def test_detect_gaps():
    acef = _make_acef()
    gaps = acef.detect_gaps()
    assert isinstance(gaps, list)


def test_knowledge_gap_model():
    gap = KnowledgeGap(concept="linear_algebra", expected_level=0.8, current_level=0.3)
    assert gap.gap == 0.5
    assert gap.severity == 0.5
    d = gap.to_dict()
    assert d["gap"] == 0.5
    assert d["concept"] == "linear_algebra"


def test_concept_mastery():
    m = ConceptMastery(concept="gravity", understanding=0.9, application=0.7, reasoning=0.8, confidence=0.85)
    assert 0.0 < m.mastery_index < 1.0
    d = m.to_dict()
    assert d["mastery_index"] > 0.7


def test_learning_task():
    task = LearningTask(
        task_id="t1",
        topic="calculus",
        domain="mathematics",
        strategy=LearningStrategy.PROBLEM_SOLVING,
    )
    assert task.status == "pending"
    d = task.to_dict()
    assert d["strategy"] == "problem_solving"


def test_curriculum_node():
    node = CurriculumNode(
        node_id="n1",
        topic="mechanics",
        domain="physics",
        depth=0,
        importance=0.8,
    )
    assert node.status == "pending"
    d = node.to_dict()
    assert d["topic"] == "mechanics"


def test_education_goal():
    goal = EducationGoal(goal_id="g1", domain="cs", description="Learn algorithms")
    assert goal.active
    d = goal.to_dict()
    assert d["description"] == "Learn algorithms"


def test_acef_metrics():
    m = ACEFMetrics()
    m.total_cycles = 5
    m.total_tasks = 20
    m.completed_tasks = 15
    m.avg_mastery = 0.72
    d = m.to_dict()
    assert d["total_cycles"] == 5
    assert d["completed_tasks"] == 15


def test_learning_priority():
    acef = _make_acef()
    priority = acef.compute_learning_priority(0.8, 0.6, 0.9)
    assert 0.0 < priority < 1.0


def test_recommend_next():
    acef = _make_acef()
    acef.create_goal("physics", "Master physics", 0.8, 0.7)
    recs = acef.recommend_next()
    assert isinstance(recs, list)


def test_tutor_basic():
    acef = _make_acef()
    result = acef.tutor("gravity")
    assert "action" in result
    assert "current_mastery" in result


def test_generate_material():
    acef = _make_acef()
    material = acef.generate_material("calculus", "mathematics", "exercise")
    assert material.material_type == "exercise"
    d = material.to_dict()
    assert d["topic"] == "calculus"
    assert acef.metrics.materials_created == 1


def test_get_materials():
    acef = _make_acef()
    acef.generate_material("algebra", "mathematics", "test")
    materials = acef.get_materials("algebra")
    assert len(materials) == 1


def test_evolve_curriculum():
    acef = _make_acef()
    count = acef.evolve_curriculum("physics")
    assert count >= 0


def test_get_progress():
    acef = _make_acef()
    goal = acef.create_goal("cs", "Learn data structures", 0.8, 0.6)
    progress = acef.get_progress(goal.goal_id)
    assert progress["goal_id"] == goal.goal_id


def test_learning_memory():
    acef = _make_acef()
    assert acef.get_learning_history("calculus") == []

    acef.record_error("calculus", "wrong derivative")
    history = acef.get_learning_history("calculus")
    assert len(history) == 1
    assert history[0]["errors"] == 1


def test_education_phases():
    assert EducationPhase.GOAL.value == "goal"
    assert EducationPhase.PLANNING.value == "planning"
    assert EducationPhase.ACQUISITION.value == "acquisition"


def test_learning_strategies():
    assert LearningStrategy.DOCUMENT_ACQUISITION.value == "document_acquisition"
    assert LearningStrategy.PROBLEM_SOLVING.value == "problem_solving"
    assert LearningStrategy.TUTORIAL.value == "tutorial"


def test_evaluate_all_mastery():
    acef = _make_acef()
    masteries = acef.evaluate_all_mastery()
    assert isinstance(masteries, list)


def test_get_state():
    acef = _make_acef()
    state = acef.get_state()
    assert "metrics" in state
    assert "curriculum_nodes" in state
    assert "gaps" in state


@pytest.mark.asyncio
async def test_education_cycle():
    acef = _make_acef()
    goal = acef.create_goal("physics", "Learn mechanics", 0.5, 0.5)
    record = await acef.run_education_cycle(goal.goal_id)
    assert record is not None
    assert record.cycle_id is not None
    assert record.knowledge_gain >= 0.0
    assert record.completed_at is not None

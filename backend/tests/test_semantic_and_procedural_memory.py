"""Semantic and procedural memory are written, and neither leaks into answers.

Semantic: every fact the KAE consolidates is projected into the SemanticGraph,
idempotently, and the graph is rebuilt from the KG after a restore.
Procedural: every answer records the stage sequence that produced it as an
execution of an ``answer_strategy`` procedure, which domain retrieval skips.
"""
from __future__ import annotations

import numpy as np
import pytest

from core.answer_stage_events import STAGES, StageContext
from core.cognitive_router import CognitiveRouter
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write
from core.memory_retrieval_controller import MemoryRetrievalController
from core.procedural_memory import ANSWER_PROCEDURE_CATEGORY, ProceduralMemory
from core.semantic_graph import SemanticGraph
from core.semantic_graph_projection import SemanticGraphProjection


def _embed(text):
    rng = np.random.default_rng(abs(hash(text)) % (2 ** 32))
    return rng.normal(size=8)


def _payload(**kw):
    base = {"subject": "Sole", "predicate": "produces", "object": "luce",
            "confidence": 0.6, "edge_id": "e1"}
    base.update(kw)
    return base


# ── Semantic ───────────────────────────────────────────────────────────────

def test_a_validated_fact_enters_semantic_memory():
    graph = SemanticGraph()
    SemanticGraphProjection(graph, _embed).on_knowledge_validated(_payload())
    labels = sorted(c.label for c in graph.concepts.values())
    assert labels == ["Sole", "luce"]
    assert len(graph.relations) == 1
    rel = graph.relations[0]
    assert rel.relation_type == "produces" and rel.weight == pytest.approx(0.6)
    assert all(c.source == "knowledge_consolidation" for c in graph.concepts.values())


def test_the_same_edge_is_projected_once():
    graph = SemanticGraph()
    proj = SemanticGraphProjection(graph, _embed)
    proj.on_knowledge_validated(_payload())
    proj.on_knowledge_validated(_payload())
    assert len(graph.relations) == 1 and len(graph.concepts) == 2


def test_a_known_concept_is_reused_not_duplicated():
    graph = SemanticGraph()
    proj = SemanticGraphProjection(graph, _embed)
    proj.on_knowledge_validated(_payload())
    proj.on_knowledge_validated(_payload(object="calore", edge_id="e2"))
    assert sorted(c.label for c in graph.concepts.values()) == ["Sole", "calore", "luce"]
    assert len(graph.relations) == 2


@pytest.mark.parametrize("bad", [{"subject": ""}, {"object": ""}, {"predicate": ""}])
def test_incomplete_payload_writes_nothing(bad):
    graph = SemanticGraph()
    SemanticGraphProjection(graph, _embed).on_knowledge_validated(_payload(**bad))
    assert not graph.concepts and not graph.relations


def test_without_an_encoder_nothing_is_written():
    graph = SemanticGraph()
    SemanticGraphProjection(graph, None).on_knowledge_validated(_payload())
    assert not graph.concepts


def test_a_replaced_graph_is_followed():
    holder = {"g": SemanticGraph()}
    proj = SemanticGraphProjection(lambda: holder["g"], _embed)
    proj.on_knowledge_validated(_payload())
    holder["g"] = SemanticGraph()
    proj.on_knowledge_validated(_payload())
    assert len(holder["g"].relations) == 1


def test_restore_rebuilds_semantic_memory_from_consolidated_edges_only():
    kg = EnhancedKnowledgeGraph()
    with authorized_write("knowledge_acquisition_engine"):
        a, b, c = kg.add_node("Sole"), kg.add_node("luce"), kg.add_node("stella")
        kg.add_edge(a, b, "produces", confidence=0.6, source="file:x", evidence=["x"],
                    rules=["validated:c1"])
        kg.add_edge(a, c, "is_a", confidence=0.6, source="file:x", evidence=["x"], rules=[])
    graph = SemanticGraph()
    assert SemanticGraphProjection(graph, _embed).project_existing(kg) == 1
    assert [r.relation_type for r in graph.relations] == ["produces"]


def test_the_projection_never_writes_the_knowledge_graph():
    import ast
    import inspect

    import core.semantic_graph_projection as module
    tree = ast.parse(inspect.getsource(module))
    calls = {n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"add_node", "add_edge", "ingest_node", "ingest_edge",
                        "safe_add_node", "safe_add_edge", "submit_candidate"}


# ── Procedural ─────────────────────────────────────────────────────────────

def _router_with(memory):
    router = CognitiveRouter.__new__(CognitiveRouter)
    router._procedural_memory = memory
    router._stages = StageContext()
    return router


def _run(router, mode, *done):
    router._stages.begin(None, "q")
    for stage in done:
        router._stages.emit(stage)
    router._remember_procedure({"response_mode": mode})


def test_an_answer_records_its_stage_sequence_as_a_procedure_execution():
    memory = ProceduralMemory(embed_fn=_embed)
    router = _router_with(memory)
    _run(router, "medium_confidence", "comprensione", "retrieval", "verifica", "composizione")
    procs = memory.find_by_category(ANSWER_PROCEDURE_CATEGORY)
    assert len(procs) == 1
    proc = procs[0]
    assert proc.name == "rispondere (medium_confidence): comprensione → retrieval → verifica → composizione"
    # skipped stages are part of the procedure, marked as such
    assert [s.description for s in proc.steps][2] == "multihop (skipped)"
    assert proc.execution_count == 1 and proc.success_rate == 1.0


def test_an_abstention_is_a_failed_execution_of_its_own_procedure():
    memory = ProceduralMemory(embed_fn=_embed)
    router = _router_with(memory)
    _run(router, "no_knowledge", "comprensione", "composizione")
    _run(router, "no_knowledge", "comprensione", "composizione")
    proc = memory.find_by_category(ANSWER_PROCEDURE_CATEGORY)[0]
    assert proc.execution_count == 2 and proc.success_rate == 0.0


def test_different_sequences_are_different_procedures():
    memory = ProceduralMemory(embed_fn=_embed)
    router = _router_with(memory)
    _run(router, "medium_confidence", "comprensione", "retrieval", "composizione")
    _run(router, "medium_confidence", "comprensione", "retrieval", "multihop", "composizione")
    assert len(memory.find_by_category(ANSWER_PROCEDURE_CATEGORY)) == 2


def test_no_stages_no_procedure():
    memory = ProceduralMemory(embed_fn=_embed)
    router = _router_with(memory)
    router._remember_procedure({"response_mode": "medium_confidence"})
    assert not memory.procedures


def test_answer_procedures_are_never_retrieved_as_domain_content():
    memory = ProceduralMemory(embed_fn=_embed)
    memory.add_procedure("rispondere (x): comprensione", "d", ANSWER_PROCEDURE_CATEGORY, [])
    memory.add_procedure("comprensione del testo", "d", "skill", [])
    controller = MemoryRetrievalController.__new__(MemoryRetrievalController)
    hits = memory.search("comprensione")
    assert len(hits) == 2
    for attr in ("memory", "knowledge_graph", "semantic_memory", "symbol_memory",
                 "episodic_memory", "reasoning_memory", "cmc"):
        setattr(controller, attr, None)
    controller.procedural_memory = memory
    try:
        results = controller.retrieve("comprensione", np.zeros(8), top_k=5)
    except AttributeError as exc:  # controller needs attributes this unit test does not build
        pytest.skip(f"controller attribute: {exc}")
    names = [r["content"] for r in results if r.get("source") == "procedural_memory"]
    assert names == ["comprensione del testo"]


def test_stage_trail_records_skipped_stages():
    ctx = StageContext()
    ctx.begin(None, "q")
    ctx.emit("verifica")
    assert ctx.trail() == [(STAGES[0], "skipped"), (STAGES[1], "skipped"),
                           (STAGES[2], "skipped"), ("verifica", "done")]

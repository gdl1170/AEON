from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import (
    _sm, engine, memory, learning, ontology, knowledge_graph,
    procedural_memory, adaptation_tracker,
    reasoning_engine, attention, simulation_engine,
    meta_cognition, value_system, goal_generator, decision_engine,
    creative_synthesis, social_cognition, narrative_identity,
    cognitive_economy, global_workspace, observatory,
    cre, orchestrator_v2,
    meta, evaluator, budget, identity, state,
    reasoning, simulation, autonomy, exploration, progression,
    self_model, goal_manager, world_model, curiosity_engine, motivation,
    reflection, knowledge_validation, time_engine, experience_engine,
    stability_engine, maturity_engine, truth_engine, coherence_engine,
    runtime, scheduler, message_bus, thought_engine,
    semantic_graph, language_cognition, language_generator, language_learning,
    internal_language, concept_formation, concept_space,
    internal_representation, multilingual_mapper, semantic_language_engine,
    language_acquisition, grammar_engine, language_state,
    language_evolution_state, reality_alignment, concept_emergence,
    dynamic_concept_space, meta_learning, evolution_controller,
    knowledge_generation, user_model, user_interface, explanation_engine,
    neural_specialization, neural_plasticity, neural_population,
    concept_space_engine, language_evolution, self_organization,
    collective_intelligence, cognitive_state, validation,
    kacf_engine, kacf_orchestrator, acef_engine, cmc, fabric,
)

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


# ── Ontology API ──

class AddEntityRequest(BaseModel):
    name: str
    entity_type: str = "custom"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"
    aliases: List[str] = []


class AddConceptRequest(BaseModel):
    name: str
    concept_type: str = "custom"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"
    aliases: List[str] = []


class RelateRequest(BaseModel):
    source_id: str
    target_id: str
    relation_type: str = "related"
    weight: float = 0.5
    confidence: float = 0.5
    evidence: List[str] = []


@router.get("/ontology/summary")
async def ontology_summary():
    return ontology.get_evolution_summary()


@router.post("/ontology/entity")
async def add_entity(req: AddEntityRequest):
    nid = ontology.add_entity(
        req.name, req.entity_type, description=req.description,
        confidence=req.confidence, source=req.source, aliases=req.aliases,
    )
    return {"id": nid}


@router.post("/ontology/concept")
async def add_concept(req: AddConceptRequest):
    nid = ontology.add_concept(
        req.name, req.concept_type, description=req.description,
        confidence=req.confidence, source=req.source, aliases=req.aliases,
    )
    return {"id": nid}


@router.get("/ontology/node/{node_id}")
async def get_ontology_node(node_id: str):
    node = ontology.get_node(node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.get("/ontology/find")
async def find_ontology_node(name: str = Query(...)):
    node = ontology.find_node(name)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.get("/ontology/search")
async def search_ontology(q: str = Query(...)):
    return {"results": [n.to_dict() for n in ontology.search_by_name(q)]}


@router.post("/ontology/relate")
async def relate(req: RelateRequest):
    rid = ontology.relate(req.source_id, req.target_id, req.relation_type,
                           req.weight, req.confidence, "manual", req.evidence)
    if not rid:
        raise HTTPException(400, "Invalid source or target ID")
    return {"id": rid}


@router.get("/ontology/relations/{node_id}")
async def ontology_relations(node_id: str, relation_type: Optional[str] = None):
    return {"relations": [r.to_dict() for r in ontology.get_relations(node_id, relation_type)]}


@router.get("/ontology/neighbors/{node_id}")
async def ontology_neighbors(node_id: str, max_depth: int = Query(default=2, le=4)):
    return ontology.get_neighbors(node_id, max_depth)


@router.get("/ontology/path")
async def ontology_path(source: str = Query(...), target: str = Query(...)):
    path = ontology.find_path(source, target)
    return {"path": [r.to_dict() for r in path], "length": len(path)}


@router.get("/ontology/hierarchy/{node_id}")
async def ontology_hierarchy(node_id: str):
    return ontology.get_hierarchy(node_id)


@router.delete("/ontology/node/{node_id}")
async def delete_ontology_node(node_id: str):
    if not ontology.remove_node(node_id):
        raise HTTPException(404, "Node not found")
    return {"status": "deleted"}


# ── Knowledge Graph API ──

class AddGraphNodeRequest(BaseModel):
    label: str
    node_type: str = "concept"
    description: str = ""
    confidence: float = 0.5
    source: str = "manual"


class AddGraphEdgeRequest(BaseModel):
    source_id: str
    target_id: str
    relation_type: str = "related"
    weight: float = 0.5
    confidence: float = 0.5
    evidence: List[str] = []


class KGQueryRequest(BaseModel):
    query_type: str
    params: Dict = {}


@router.get("/knowledge-graph/summary")
async def kg_summary():
    stats = knowledge_graph.get_statistics()
    stats["fase5"] = _fase5_state()
    return stats


def _fase5_state() -> Dict:
    """FASE-5 mirror read-only: la catena candidate → validated → KG
    verified → KnowledgeState, esposta senza scrivere su alcun modulo.

    Candidate store + Knowledge Graph sono le uniche sorgenti; nessun
    consumer esistente viene modificato (risposta additiva).
    """
    candidate_store = getattr(getattr(_sm, "acquisition", None), "candidates", None)
    candidate_counts = {
        "total": 0, "validated": 0, "rejected": 0,
    }
    if candidate_store is not None:
        try:
            candidate_counts["total"] = int(candidate_store.total())
        except Exception:
            candidate_counts["total"] = 0
        try:
            candidate_counts["validated"] = int(candidate_store.validated())
        except Exception:
            candidate_counts["validated"] = 0
        try:
            candidate_counts["rejected"] = int(candidate_store.rejected())
        except Exception:
            candidate_counts["rejected"] = 0

    kg = knowledge_graph
    verified_nodes = 0
    if kg is not None:
        try:
            nodes = getattr(kg, "nodes", None) or {}
            verified_nodes = sum(
                1 for n in nodes.values() if getattr(n, "verified", False)
            )
        except Exception:
            verified_nodes = 0

    try:
        from core.knowledge_state import KnowledgeStateBuilder
        ks = KnowledgeStateBuilder.build(
            domain="global",
            candidate_store=candidate_store,
            knowledge_graph=kg,
        )
        knowledge_state = ks.to_dict()
    except Exception:
        knowledge_state = {
            "domain": "global", "familiarity": 0.0, "acquisition": 0.0,
            "validation": 0.0, "consolidation": 0.0,
            "competence": {}, "metadata": {"source": "unavailable"},
        }

    return {
        "candidates": candidate_counts,
        "kg_verified_nodes": verified_nodes,
        "knowledge_state": knowledge_state,
    }


@router.post("/knowledge-graph/node")
async def add_graph_node(req: AddGraphNodeRequest):
    nid = _sm.acquisition.ingest_node(
        req.label,
        node_type=req.node_type,
        description=req.description,
        confidence=req.confidence,
        source=req.source or "manual",
    )
    return {"id": nid}


@router.get("/knowledge-graph/node/{node_id}")
async def get_graph_node(node_id: str):
    node = knowledge_graph.get_node(node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.post("/knowledge-graph/edge")
async def add_graph_edge(req: AddGraphEdgeRequest):
    src = knowledge_graph.get_node(req.source_id)
    tgt = knowledge_graph.get_node(req.target_id)
    if not src or not tgt:
        raise HTTPException(400, "Invalid source or target ID")
    eid = _sm.acquisition.ingest_edge(
        src.label, req.relation_type, tgt.label,
        confidence=req.confidence,
        source="manual",
        evidence=req.evidence or None,
    )
    if not eid:
        raise HTTPException(400, "Edge creation failed")
    return {"id": eid}


@router.get("/knowledge-graph/neighbors/{node_id}")
async def kg_neighbors(node_id: str, relation_type: Optional[str] = None,
                        max_depth: int = Query(default=2, le=5)):
    return knowledge_graph.get_neighbors(node_id, relation_type, max_depth)


@router.get("/knowledge-graph/path")
async def kg_path(source: str = Query(...), target: str = Query(...)):
    path = knowledge_graph.find_path(source, target)
    return {"path": [e.to_dict() for e in path], "length": len(path)}


@router.get("/knowledge-graph/subgraph/{node_id}")
async def kg_subgraph(node_id: str, max_depth: int = Query(default=3, le=5)):
    return knowledge_graph.get_subgraph(node_id, max_depth=max_depth)


@router.get("/knowledge-graph/hierarchy/{node_id}")
async def kg_hierarchy(node_id: str):
    return knowledge_graph.get_hierarchy(node_id)


@router.post("/knowledge-graph/query")
async def kg_query(req: KGQueryRequest):
    return knowledge_graph.query(req.query_type, req.params)


@router.delete("/knowledge-graph/node/{node_id}")
async def delete_graph_node(node_id: str):
    if not _sm.acquisition.remove_node(node_id):
        raise HTTPException(404, "Node not found")
    return {"status": "deleted"}


@router.delete("/knowledge-graph/edge/{edge_id}")
async def delete_graph_edge(edge_id: str):
    if not _sm.acquisition.remove_edge(edge_id):
        raise HTTPException(404, "Edge not found")
    return {"status": "deleted"}


# ── Procedural Memory API ──

class AddProcedureRequest(BaseModel):
    name: str
    description: str = ""
    category: str = "general"
    steps: List[Dict] = []
    tags: List[str] = []
    confidence: float = 0.5
    source: str = "manual"


class RecordExecutionRequest(BaseModel):
    procedure_id: str
    success: bool
    steps_completed: int = 0
    error: str = ""
    context: Dict = {}


@router.get("/procedures/summary")
async def pm_summary():
    return procedural_memory.get_statistics()


@router.post("/procedures")
async def add_procedure(req: AddProcedureRequest):
    pid = procedural_memory.add_procedure(
        req.name, req.description, req.category, req.steps,
        req.tags, req.confidence, req.source,
    )
    return {"id": pid}


@router.get("/procedures/{proc_id}")
async def get_procedure(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return proc.to_dict()


@router.get("/procedures/{proc_id}/steps")
async def get_procedure_steps(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return {"steps": [s.to_dict() for s in proc.steps]}


@router.get("/procedures/find/name")
async def find_procedure(name: str = Query(...)):
    proc = procedural_memory.find_procedure(name)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    return proc.to_dict()


@router.get("/procedures/find/category")
async def find_procedures_by_category(category: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.find_by_category(category)]}


@router.get("/procedures/find/tag")
async def find_procedures_by_tag(tag: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.find_by_tag(tag)]}


@router.get("/procedures/search")
async def search_procedures(q: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.search(q)]}


@router.post("/procedures/execute")
async def record_execution(req: RecordExecutionRequest):
    eid = procedural_memory.record_execution(
        req.procedure_id, req.success, req.steps_completed,
        req.error, req.context,
    )
    if not eid:
        raise HTTPException(404, "Procedure not found")
    return {"execution_id": eid}


@router.get("/procedures/{proc_id}/history")
async def procedure_execution_history(proc_id: str):
    proc = procedural_memory.get_procedure(proc_id)
    if not proc:
        raise HTTPException(404, "Procedure not found")
    history = [r.to_dict() for r in procedural_memory.execution_history
               if r.procedure_id == proc_id]
    return {"history": history}


@router.delete("/procedures/{proc_id}")
async def delete_procedure(proc_id: str):
    if not procedural_memory.remove_procedure(proc_id):
        raise HTTPException(404, "Procedure not found")
    return {"status": "deleted"}


# ── Adaptation Tracker API ──

class RecordAdaptationRequest(BaseModel):
    target_system: str
    target_id: str
    target_name: str
    adaptation_type: str = "modified"
    previous_state: Dict = {}
    new_state: Dict = {}
    reason: str = ""
    outcome: Optional[float] = None
    context: Dict = {}


@router.get("/adaptations/summary")
async def adaptation_summary():
    return adaptation_tracker.get_evolutionary_trends()


@router.post("/adaptations")
async def record_adaptation(req: RecordAdaptationRequest):
    aid = adaptation_tracker.record_adaptation(
        req.target_system, req.target_id, req.target_name,
        req.adaptation_type, req.previous_state, req.new_state,
        req.reason, req.outcome, req.context,
    )
    return {"id": aid}


@router.get("/adaptations")
async def get_adaptations(target_system: Optional[str] = None,
                           target_id: Optional[str] = None,
                           limit: int = Query(default=50, le=200)):
    return {
        "adaptations": [a.to_dict() for a in adaptation_tracker.get_adaptations(
            target_system, target_id, limit,
        )]
    }


@router.get("/adaptations/fitness/{target_system}/{target_id}")
async def compute_fitness(target_system: str, target_id: str):
    scores = adaptation_tracker.compute_fitness(
        target_system, target_id,
        ontology if target_system == "ontology" else None,
        knowledge_graph if target_system == "knowledge_graph" else None,
        procedural_memory if target_system == "procedural" else None,
    )
    return {"scores": {k: v.to_dict() for k, v in scores.items()}}


@router.get("/adaptations/lineage/{target_system}/{target_id}")
async def get_lineage(target_system: str, target_id: str):
    lineage = adaptation_tracker.get_lineage(target_system, target_id)
    if not lineage:
        raise HTTPException(404, "Lineage not found")
    return lineage.to_dict()


@router.post("/adaptations/prune")
async def prune_low_fitness(threshold: float = Query(default=0.2, ge=0, le=1)):
    pruned = adaptation_tracker.prune_low_fitness(
        threshold=threshold,
        ontology=ontology, knowledge_graph=knowledge_graph,
        procedural_memory=procedural_memory,
    )
    return {"pruned": pruned, "threshold": threshold}

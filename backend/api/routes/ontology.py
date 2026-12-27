from __future__ import annotations

import logging
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import (
    _sm,
    adaptation_tracker,
    knowledge_graph,
    ontology,
    procedural_memory,
)
from core.auth import require_poweruser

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
async def add_entity(req: AddEntityRequest, _user: dict = Depends(require_poweruser)):
    nid = ontology.add_entity(
        req.name, req.entity_type, description=req.description,
        confidence=req.confidence, source=req.source, aliases=req.aliases,
    )
    return {"id": nid}


@router.post("/ontology/concept")
async def add_concept(req: AddConceptRequest, _user: dict = Depends(require_poweruser)):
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
async def relate(req: RelateRequest, _user: dict = Depends(require_poweruser)):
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
async def delete_ontology_node(node_id: str, _user: dict = Depends(require_poweruser)):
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
    return knowledge_graph.get_statistics()


@router.post("/knowledge-graph/node")
async def add_graph_node(req: AddGraphNodeRequest, _user: dict = Depends(require_poweruser)):
    acquisition = _sm.acquisition
    candidate = acquisition.submit_candidate(
        subject=req.label,
        predicate="is_a",
        object=req.node_type or "concept",
        source=req.source or "manual",
        extraction_confidence=req.confidence if req.confidence else 0.5,
        context=req.description or "",
    )
    if candidate is None:
        raise HTTPException(400, "candidate submission failed")
    state = acquisition.validate_candidate(candidate.id)
    return {
        "candidates_submitted": 1,
        "candidate_ids": [candidate.id],
        "validated": [candidate.id] if state == "validated" else [],
        "state": state,
    }


@router.get("/knowledge-graph/node/{node_id}")
async def get_graph_node(node_id: str):
    node = knowledge_graph.get_node(node_id)
    if not node:
        raise HTTPException(404, "Node not found")
    return node.to_dict()


@router.post("/knowledge-graph/edge")
async def add_graph_edge(req: AddGraphEdgeRequest, _user: dict = Depends(require_poweruser)):
    src = knowledge_graph.get_node(req.source_id)
    tgt = knowledge_graph.get_node(req.target_id)
    if not src or not tgt:
        raise HTTPException(400, "Invalid source or target ID")
    acquisition = _sm.acquisition
    candidate = acquisition.submit_candidate(
        subject=src.label,
        predicate=req.relation_type,
        object=tgt.label,
        source="manual",
        extraction_confidence=req.confidence if req.confidence else 0.5,
        evidence=req.evidence or None,
    )
    if candidate is None:
        raise HTTPException(400, "candidate submission failed")
    state = acquisition.validate_candidate(candidate.id)
    return {
        "candidates_submitted": 1,
        "candidate_ids": [candidate.id],
        "validated": [candidate.id] if state == "validated" else [],
        "state": state,
    }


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
async def kg_query(req: KGQueryRequest, _user: dict = Depends(require_poweruser)):
    return knowledge_graph.query(req.query_type, req.params)


@router.delete("/knowledge-graph/node/{node_id}")
async def delete_graph_node(node_id: str, _user: dict = Depends(require_poweruser)):
    if not _sm.acquisition.remove_node(node_id):
        raise HTTPException(404, "Node not found")
    return {"status": "deleted"}


@router.delete("/knowledge-graph/edge/{edge_id}")
async def delete_graph_edge(edge_id: str, _user: dict = Depends(require_poweruser)):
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


@router.get("/procedures/search")
async def search_procedures(q: str = Query(...)):
    return {"results": [p.to_dict() for p in procedural_memory.search(q)]}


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
        kg_remove=_sm.acquisition.remove_node,
    )
    return {"pruned": pruned, "threshold": threshold}

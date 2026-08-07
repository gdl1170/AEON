"""AEON Domain Knowledge & Knowledge Composition API.

Endpoints:
    - GET /knowledge/domain/{domain}          → domain KnowledgeProfile + report
    - GET /knowledge/domain/{domain}/evolution → per-domain evolution (Evolution Lens link)
    - GET /knowledge/domain/{domain}/coverage  → per-subtopic coverage percentages
    - GET /knowledge/domain/{domain}/competences → competencies for the domain
    - GET /knowledge/domain/{domain}/capability → can AEON teach this domain?
    - GET /knowledge/domain/{domain}/timeline  → cognitive timeline of the domain
    - POST /knowledge/compose                 → compose a knowledge artifact (course/explanation/synthesis)
    - GET /knowledge/objects                  → list stored KnowledgeObjects
    - GET /knowledge/objects/{object_id}      → single KnowledgeObject

Everything is derived from real stored knowledge. No generative content.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from api.routes._shared import _sm

router = APIRouter()


def _router():
    return getattr(_sm, "cognitive_router", None)


def _domain_service():
    r = _router()
    if r is None or not hasattr(r, "_domain_knowledge_service"):
        raise HTTPException(status_code=503, detail="Domain knowledge not initialized")
    return r._domain_knowledge_service


def _composer():
    r = _router()
    if r is None or not hasattr(r, "_knowledge_composer"):
        raise HTTPException(status_code=503, detail="Knowledge composer not initialized")
    return r._knowledge_composer


def _object_store():
    r = _router()
    if r is None or not hasattr(r, "_knowledge_object_store"):
        raise HTTPException(status_code=503, detail="KnowledgeObject store not initialized")
    return r._knowledge_object_store


def _coverage_service():
    r = _router()
    if r is None or not hasattr(r, "_knowledge_coverage_service"):
        raise HTTPException(status_code=503, detail="Coverage service not initialized")
    return r._knowledge_coverage_service


def _competence_engine():
    r = _router()
    if r is None or not hasattr(r, "_competence_engine"):
        raise HTTPException(status_code=503, detail="Competence engine not initialized")
    return r._competence_engine


def _semantic_memory():
    r = _router()
    if r is None or not hasattr(r, "_semantic_memory"):
        raise HTTPException(status_code=503, detail="Semantic memory not initialized")
    return r._semantic_memory


def _semantic_learning():
    r = _router()
    if r is None or not hasattr(r, "_semantic_learning"):
        raise HTTPException(status_code=503, detail="Semantic learning layer not initialized")
    return r._semantic_learning


@router.get("/knowledge/domain/{domain}")
def domain_profile(domain: str):
    service = _domain_service()
    profile = service.search_domain(domain)
    report = service.domain_report(domain, profile)
    return {
        "domain": domain,
        "profile": profile.to_dict(),
        "report": report,
    }


@router.get("/knowledge/domain/{domain}/evolution")
def domain_evolution(domain: str):
    service = _domain_service()
    obs = getattr(_sm, "cognitive_evolution_observatory", None)
    evolution = service.evolution_link(domain, obs)
    if not evolution:
        return {
            "domain": domain,
            "evolution": {},
            "report": f"Nessuna traccia di evoluzione memorizzata per {domain}.",
        }
    return evolution


@router.get("/knowledge/domain/{domain}/coverage")
def domain_coverage(domain: str, subtopics: str = ""):
    service = _coverage_service()
    profile = _domain_service().search_domain(domain)
    topics = [t.strip() for t in subtopics.split(",") if t.strip()] or None
    return service.coverage(domain, profile=profile, subtopics=topics)


@router.get("/knowledge/domain/{domain}/competences")
def domain_competences(domain: str):
    service = _domain_service()
    engine = _competence_engine()
    profile = service.search_domain(domain)
    records = engine.evaluate(domain, profile)
    return {
        "domain": domain,
        "competences": [r.to_dict() for r in records],
        "available": [r.competence for r in records if r.available],
    }


@router.get("/knowledge/domain/{domain}/capability")
def domain_capability(domain: str):
    composer = _composer()
    profile = _domain_service().search_domain(domain)
    capability = composer.capability_check(domain, profile)
    capability["answer"] = composer.capability_answer(domain, profile)
    return capability


@router.get("/knowledge/domain/{domain}/timeline")
def domain_timeline(domain: str):
    obs = getattr(_sm, "cognitive_evolution_observatory", None)
    if obs is None or not hasattr(obs, "concept_traces"):
        return {"domain": domain, "timeline": []}
    try:
        traces = obs.concept_traces(domain)
        return {"domain": domain, "timeline": traces or []}
    except Exception:
        return {"domain": domain, "timeline": []}


@router.post("/knowledge/compose")
def compose_knowledge(payload: dict):
    domain = str(payload.get("domain", "")).strip()
    kind = str(payload.get("kind", "course")).strip().lower()
    if not domain:
        raise HTTPException(status_code=400, detail="Campo 'domain' obbligatorio")
    if kind not in ("course", "explanation", "synthesis"):
        raise HTTPException(status_code=400, detail="kind deve essere course|explanation|synthesis")
    composer = _composer()
    artifact = composer.compose(domain, kind=kind)
    return {"artifact": artifact.to_dict(), "text": artifact.to_text()}


@router.get("/knowledge/objects")
def knowledge_objects(domain: str = "", level: str = "", state: str = ""):
    store = _object_store()
    objs = store.list(
        domain=domain or None,
        level=level or None,
        state=state or None,
    )
    return {
        "total": len(objs),
        "objects": [o.to_dict() for o in objs],
        "counts": store.counts(),
    }


@router.get("/knowledge/objects/{object_id}")
def knowledge_object_detail(object_id: str):
    store = _object_store()
    obj = store.get(object_id)
    if obj is None:
        raise HTTPException(status_code=404, detail=f"Nessun KnowledgeObject con id {object_id}")
    return {"object": obj.to_dict()}


@router.get("/knowledge/concepts")
def knowledge_concepts(q: str = "", limit: int = 50):
    memory = _semantic_memory()
    if q.strip():
        results = memory.search(q, limit=limit)
    else:
        kg = getattr(_router(), "_kg", None)
        if kg is None:
            raise HTTPException(status_code=503, detail="Knowledge graph not initialized")
        results = [
            {"name": n.label, "type": n.node_type, "score": n.consolidation_score}
            for n in kg.nodes.values()
        ]
        results.sort(key=lambda r: r["score"], reverse=True)
        results = results[:limit]
    return {"total": len(results), "concepts": results}


@router.get("/knowledge/concepts/{name}")
def knowledge_concept_detail(name: str):
    memory = _semantic_memory()
    view = memory.get(name)
    if not view.exists:
        raise HTTPException(
            status_code=404,
            detail=f"Non ho ancora appreso conoscenze su {name}.",
        )
    return {"concept": view.to_dict()}


@router.get("/knowledge/concepts/{name}/relations")
def knowledge_concept_relations(name: str):
    memory = _semantic_memory()
    view = memory.get(name)
    if not view.exists:
        raise HTTPException(
            status_code=404,
            detail=f"Non ho ancora appreso conoscenze su {name}.",
        )
    kg = getattr(_router(), "_kg", None)
    node = kg.find_node(name) if kg else None
    incoming = []
    if node is not None:
        for e in kg.edges:
            if e.target_id == node.id:
                other = kg.nodes.get(e.source_id)
                incoming.append({
                    "source": other.label if other else "?",
                    "relation_type": e.relation_type,
                    "target": name,
                    "confidence": round(e.confidence, 2),
                })
    return {
        "concept": name,
        "relations": view.relations,
        "incoming": incoming,
        "total": len(view.relations) + len(incoming),
    }


@router.get("/knowledge/self-memory")
def knowledge_self_memory(tier: str = "", q: str = "", limit: int = 200):
    memory = _semantic_memory()
    kg = getattr(_router(), "_kg", None)
    if kg is None:
        raise HTTPException(status_code=503, detail="Knowledge graph not initialized")
    consolidation = memory._consolidation
    rows = []
    for node in kg.nodes.values():
        if tier and consolidation.tier_for(node.consolidation_score).value != tier:
            continue
        label = node.label
        if q and q.lower() not in label.lower():
            continue
        rows.append({
            "id": node.id,
            "name": label,
            "type": node.node_type,
            "category": node.node_type,
            "definition": node.description,
            "tier": consolidation.tier_for(node.consolidation_score).value,
            "consolidation": round(node.consolidation_score * 100.0, 1),
            "connections": len(kg.get_edges(node.id)),
            "uses": node.conversation_uses,
            "verified": node.verified,
            "first_learned": node.created_at,
            "last_updated": node.updated_at,
        })
    rows.sort(key=lambda r: r["consolidation"], reverse=True)
    total = len(rows)
    rows = rows[:limit]
    return {
        "total": total,
        "tiers": consolidation.summary(kg),
        "self_memory": rows,
    }


@router.post("/knowledge/learn")
def knowledge_learn(payload: dict):
    text = str(payload.get("text", "")).strip()
    source = str(payload.get("source", "api_upload")).strip()
    if not text:
        raise HTTPException(status_code=400, detail="Campo 'text' obbligatorio")
    layer = _semantic_learning()
    report = layer.learn(text, source=source)
    return report


@router.get("/knowledge/consolidation")
def knowledge_consolidation():
    memory = _semantic_memory()
    kg = getattr(_router(), "_kg", None)
    return {
        "separation": memory.separation_report(),
        "tiers": memory._consolidation.summary(kg) if kg else {},
    }


@router.get("/knowledge/acquisition")
def knowledge_acquisition_stats():
    """Architecture: separation of learning and response. The KAE is the
    single write gateway; this endpoint reports episodic events and
    candidate knowledge states."""
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        return {"error": "KnowledgeAcquisitionEngine not wired"}
    return acquisition.stats()


@router.get("/knowledge/candidates")
def knowledge_candidates(state: str = "", limit: int = 100):
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        return {"candidates": []}
    store = acquisition.candidates
    if state:
        items = store.list_by_state(state, limit=limit)
    else:
        items = store.all()[-limit:]
    return {
        "total": store.count(),
        "candidates": [c.to_dict() for c in items],
    }


@router.post("/knowledge/candidates")
def knowledge_candidates_submit(payload: dict):
    """Submit a candidate fact: it enters the CandidateKnowledgeStore as
    'pending' and never touches the KG until validated (no self-
    reinforcement)."""
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    candidate = acquisition.submit_candidate(
        subject=str(payload.get("subject", "")).strip(),
        predicate=str(payload.get("predicate", "")).strip(),
        object=str(payload.get("object", "")).strip(),
        source=str(payload.get("source", "api")).strip(),
        extraction_confidence=float(payload.get("extraction_confidence", 0.5)),
        evidence=[str(e) for e in (payload.get("evidence") or [])],
        context=str(payload.get("context", "")),
    )
    if candidate is None:
        raise HTTPException(status_code=400, detail="Candidato non valido")
    return {"id": candidate.id, "state": candidate.state,
            "confidence": candidate.confidence}


@router.post("/knowledge/candidates/{candidate_id}/validate")
def knowledge_candidates_validate(candidate_id: str):
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    state = acquisition.validate_candidate(candidate_id)
    candidate = acquisition.candidates.get(candidate_id)
    return {
        "id": candidate_id,
        "state": state,
        "reason": candidate.state_reason if candidate else "",
        "confidence": candidate.confidence if candidate else 0.0,
    }


@router.get("/cognitive/regions")
def cognitive_regions_snapshot():
    """Distributed cognitive model: the 9 functional regions, their bound
    components and the write-guard invariants (no weight sharing, only the
    KAE writes the Knowledge Graph)."""
    from api.routes._shared import _sm
    registry = getattr(_sm, "region_registry", None)
    if registry is None:
        raise HTTPException(status_code=503, detail="Region registry not initialized")
    violations = []
    kg = getattr(_sm, "knowledge_graph", None)
    if kg is not None and hasattr(kg, "write_guard_violations"):
        violations = kg.write_guard_violations()
    return registry.snapshot(kg_violations=violations)

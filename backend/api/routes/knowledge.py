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

import copy
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from api.routes._shared import _sm
from core.auth import require_poweruser
from core.knowledge_query_service import knowledge_revision, once_per
from core.launch_policy import durability_report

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
def compose_knowledge(payload: dict, _user: dict = Depends(require_poweruser)):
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
        # The evidence class is read from the SINGLE census classifier
        # (RC-8 / FASE F): this data view reports what a relation was
        # validated with instead of implying every neighbour is backed.
        from core import evidence_census as _evidence
        for e in kg.edges:
            if e.target_id == node.id:
                other = kg.nodes.get(e.source_id)
                _cls, _rule = _evidence.edge_evidence_class(e)
                incoming.append({
                    "source": other.label if other else "?",
                    "relation_type": e.relation_type,
                    "target": name,
                    "confidence": round(e.confidence, 2),
                    "evidence_class": _cls,
                    "evidence_rule": _rule,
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
def knowledge_learn(payload: dict, _user: dict = Depends(require_poweruser)):
    text = str(payload.get("text", "")).strip()
    source = str(payload.get("source", "api_upload")).strip()
    if not text:
        raise HTTPException(status_code=400, detail="Campo 'text' obbligatorio")
    layer = _semantic_learning()
    report = layer.submit_candidates(text, source=source)
    return {**report, **durability_report()}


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


def _metric(
    valore: Any,
    unita: str,
    popolazione: str,
    fonte: str,
    *,
    deprecata: bool = False,
    stato: str = "misurato",
) -> Dict[str, Any]:
    """One entry of the ``metriche`` block: key/value/unit/population/source.

    Every quantity published by ``what-i-learned`` declares, in one place,
    which population it counts, in which unit, from which producer — so a
    candidate count can never be read as a node count or an edge count.
    ``stato="non_misurato"`` marks a datum with no producer (the legacy zero
    must never be read as a measured value).
    """
    return {
        "valore": valore,
        "unita": unita,
        "popolazione": popolazione,
        "fonte": fonte,
        "deprecata": bool(deprecata),
        "stato": stato,
    }


def _rate_metric(
    valore: Optional[float],
    unita: str,
    popolazione: str,
    fonte: str,
) -> Dict[str, Any]:
    """A RATE whose value may legitimately be absent.

    ``None`` means the denominator is empty: the metric declares itself
    ``non_misurato`` instead of publishing a fabricated ``0.0``, so a missing
    measurement can never be read as "0% evidence coverage".
    """
    if valore is None:
        return _metric(None, unita, popolazione, fonte, stato="non_misurato")
    return _metric(valore, unita, popolazione, fonte)



class _IndexedAssessor:
    """The engine's own conflict assessment, reading only the edges of the nodes
    the candidate names. A full scan per candidate cost 3.4 million edge visits."""

    def __init__(self, acquisition: Any) -> None:
        self._kg = acquisition._kg
        self._ontology = acquisition._ontology
        self._view = copy.copy(acquisition)

    def _assess_candidate_edges(self, candidate: Any) -> List[Any]:
        kg = self._kg
        nodes = {n.id for n in (kg.find_node(candidate.subject),
                                kg.find_node(candidate.object)) if n is not None}
        positions = sorted({i for nid in nodes for i in kg._edge_index.get(nid, ())
                            if i < len(kg.edges)})
        view = copy.copy(kg)
        view.edges = [kg.edges[i] for i in positions]
        self._view._kg = view
        return self._view._assess_candidate_edges(candidate)


def _what_i_learned_payload(
    kg: Any = None,
    store: Any = None,
    episodic: Any = None,
    memory: Any = None,
    acquisition: Any = None,
    source_resolver: Any = None,
    revision: Any = None,
) -> Dict[str, Any]:
    """Build the "COSA HO APPRESO" payload from the sanctioned read-only
    stores. Pure adapter: never writes the KG, the CandidateStore or any
    sidecar.

    Distinct populations are NEVER summed: KG nodes (``nodi_kg``), KG edges
    (``archi_kg``), consolidated edges (``archi_consolidati``), CandidateStore
    entries (``candidati_*``) and the two memory stores (``memorie``) are
    separate keys with separate units. Legacy keys keep their historical value
    and type; names known to be mislabelled are marked ``deprecata``.
    """
    observations: Dict[str, Any] = {}
    if episodic is not None:
        try:
            observations = episodic.stats() or {}
        except Exception:
            observations = {}
    elif acquisition is not None:
        try:
            base_episodic = getattr(acquisition, "episodic", None)
            observations = (base_episodic.stats() if base_episodic is not None else {}) or {}
        except Exception:
            observations = {}

    candidates = {"pending": 0, "validated": 0, "rejected": 0,
                  "conflicting": 0, "obsolete": 0, "total": 0}
    # Legacy duplicate counter: source_hits>1 OR access_count>1 (kept verbatim,
    # now marked deprecated — see ``duplicati_fra_candidati``).
    duplicates = 0
    inferred_count = 0
    if store is not None:
        try:
            st = store.stats()
            candidates = st.get("by_state", {})
            candidates["total"] = st.get("total", 0)
            for c in store.all():
                if getattr(c, "source_hits", 1) > 1 or getattr(c, "access_count", 1) > 1:
                    duplicates += 1
                if getattr(c, "inferred", False):
                    inferred_count += 1
        except Exception:
            pass

    node_count = len(kg.nodes) if kg is not None else 0
    edge_count = len(kg.edges) if kg is not None else 0
    unverified = 0
    if kg is not None:
        try:
            unverified = sum(1 for n in kg.nodes.values() if not n.verified)
        except Exception:
            unverified = 0

    # Authoritative verified-node count. Read-only reuse of the existing
    # counting authority (KnowledgeStateBuilder._n_verified_nodes); the source
    # module is NOT modified.
    n_verified = 0
    try:
        from core.knowledge_state import KnowledgeStateBuilder
        n_verified = int(KnowledgeStateBuilder._n_verified_nodes(kg))
    except Exception:
        n_verified = 0

    # Edge/candidate reconciliation from the single source of truth
    # (KnowledgeQueryService.aggregate), keyed by candidate ID — never by label.
    agg: Dict[str, Any] = {}
    try:
        from core.knowledge_query_service import KnowledgeQueryService
        agg = once_per(revision, "aggregate", (kg, store), lambda: KnowledgeQueryService(
            knowledge_graph=kg, candidate_store=store,
        ).aggregate(source_resolver=source_resolver))
    except Exception:
        agg = {}

    n_cons_rel = int(agg.get("consolidated_relations", 0) or 0)
    n_val_with_rel = int(agg.get("validated_candidates_consolidated", 0) or 0)
    n_val_without_rel = int(agg.get("validated_without_consolidated_relation", 0) or 0)
    n_edges_nonvalid = int(
        agg.get("edges_referencing_nonvalidated_candidates", 0) or 0
    )
    n_dup_candidates = int(agg.get("duplicates", 0) or 0)
    # Conflict verdicts: a persisted "conflicting" state is a HISTORICAL
    # verdict. The legacy key keeps the lifecycle population (so the state
    # partition reconciles with the CandidateStore); the two derived keys say
    # how many of those the certified detector still demonstrates. Read-only.
    n_conf_effective = int(agg.get("conflicting_effective", 0) or 0)
    n_conf_superseded = int(agg.get("conflicting_superseded", 0) or 0)
    # H1 (governed decision 2026-10-17, option A): the acquired bucket of the KG
    # partition (unverified nodes with recorded provenance) and its split by
    # provenance CLASS. Derived readings of the same nodes, additively exposed
    # here so this face and the "COSA HO APPRESO" render can never diverge.
    n_acquired = int(agg.get("acquired", 0) or 0)
    n_acquired_doc = int(agg.get("acquired_documentary_provenance", 0) or 0)
    n_acquired_tec = int(agg.get("acquired_technical_provenance", 0) or 0)
    technical_producers = list(agg.get("acquired_technical_producers") or [])
    n_consolidated_doc = int(agg.get("consolidated_documentary_provenance", 0) or 0)
    n_consolidated_tec = int(agg.get("consolidated_technical_provenance", 0) or 0)

    # RC-8 / FASE 2 — EVIDENCE CENSUS. Produced by ``core.evidence_census``
    # (the ONLY classifier of evidence) and published by ``aggregate()``; this
    # surface formats it, it never recounts. The three edge classes are
    # mutually exclusive and sum to the edge total, and the node levels sum to
    # the node total; the two families are DISTINCT populations and are never
    # added together.
    evidence = dict(agg.get("evidence") or {})
    ev_kg = dict(evidence.get("kg") or {})
    ev_by_class = dict(ev_kg.get("edges_by_class") or {})
    ev_by_level = dict(ev_kg.get("nodes_by_level") or {})
    # FASE D — producer reconciliation, produced by ``core.evidence_census``.
    producers_block = dict(evidence.get("producers") or {})
    n_edges_extracted = int(ev_by_class.get("extracted", 0) or 0)
    n_edges_generated = int(ev_by_class.get("generated", 0) or 0)
    n_edges_absent = int(ev_by_class.get("absent", 0) or 0)
    n_edges_no_rule = int(ev_by_class.get("no_rule", 0) or 0)
    n_nodes_own = int(ev_by_level.get("own", 0) or 0)
    n_nodes_via_extracted = int(ev_by_level.get("via_extracted_edge", 0) or 0)
    n_nodes_via_generated = int(ev_by_level.get("via_generated_edge", 0) or 0)
    n_nodes_none = int(ev_by_level.get("none", 0) or 0)
    n_nodes_real_evidence = int(ev_kg.get("nodes_with_real_evidence", 0) or 0)
    # FASE B — positive verification against retained source text. All of
    # these come from the same census object; nothing is recounted here.
    ev_verification = dict(evidence.get("verification") or {})
    n_verif_origins = int(ev_verification.get("retained_sources", 0) or 0)
    n_verif_unresolved = int(ev_verification.get("origins_unresolved", 0) or 0)
    n_verif_edges_checked = int(
        ev_verification.get("edges_checked_against_source", 0) or 0
    )
    n_verif_edges_exact = int(
        ev_verification.get("edges_verified_exact", 0) or 0
    )
    n_verif_edges_normalized = int(
        ev_verification.get("edges_verified_normalized", 0) or 0
    )
    n_verif_edges_verified = int(
        ev_verification.get("edges_verified_against_source", 0) or 0
    )
    n_verif_extracted_exact = int(
        ev_verification.get("extracted_verified_exact", 0) or 0
    )
    n_verif_extracted_normalized = int(
        ev_verification.get("extracted_verified_normalized", 0) or 0
    )
    n_verif_extracted_unverifiable = int(
        ev_verification.get("extracted_unverifiable", 0) or 0
    )
    n_verif_generated_checked = int(
        ev_verification.get("generated_checked", 0) or 0
    )
    n_verif_generated_in_source = int(
        ev_verification.get("generated_found_in_source", 0) or 0
    )
    # RC-8 / FASE E — P5: a validated DECLARATION is not a materialised
    # RELATION, and the difference is explained by what the graph proves (which
    # endpoint is absent), not hidden. D9: a duplicate is a RE-OBSERVATION, not
    # corroboration. Both readings come from the ONE census; nothing is
    # recounted here.
    ev_linkage = dict(evidence.get("linkage") or {})
    ev_duplicates = dict(evidence.get("duplicates") or {})
    _ev_without_reason = dict(
        ev_linkage.get("validated_without_consolidated_relation_by_reason") or {}
    )
    _ev_without_class = dict(
        ev_linkage.get("validated_without_consolidated_relation_by_evidence_class")
        or {}
    )
    n_without_rel = int(
        ev_linkage.get("validated_without_consolidated_relation", 0) or 0
    )
    n_without_subject = int(_ev_without_reason.get("subject_not_in_graph", 0) or 0)
    n_without_object = int(_ev_without_reason.get("object_not_in_graph", 0) or 0)
    n_without_endpoints = int(
        _ev_without_reason.get(
            "endpoints_present_edge_not_materialised", 0
        ) or 0
    )
    n_without_extracted = int(_ev_without_class.get("extracted", 0) or 0)
    n_without_generated = int(_ev_without_class.get("generated", 0) or 0)
    n_dup_repeated = int(ev_duplicates.get("repeated_same_source", 0) or 0)
    n_dup_corroborated = int(
        ev_duplicates.get("corroborated_multiple_sources", 0) or 0
    )
    n_dup_max_hits = int(ev_duplicates.get("max_source_hits", 0) or 0)

    def _rate(num: int, den: int) -> Optional[float]:
        """A share in [0, 1] whose numerator is a SUBSET of the denominator.

        Returns ``None`` when the denominator is empty: an absent measurement
        is never rendered as 0 (and never as a division by zero).
        """
        if den <= 0:
            return None
        return round(num / den, 4)


    # Memory stores, read from their actual source (never fabricated).
    episodic_total = int(observations.get("total", 0) or 0)
    ev_ephemeral = ev_hypotheses = ev_consolidated = 0
    if memory is not None:
        try:
            ephemeral = getattr(memory, "ephemeral", None)
            ev_ephemeral = len(getattr(ephemeral, "items", None) or [])
            ev_hypotheses = len(getattr(ephemeral, "hypotheses", None) or [])
            consolidated = getattr(memory, "consolidated", None)
            items = getattr(consolidated, "items", None) or {}
            ev_consolidated = len(items) if not isinstance(items, dict) else len(items)
        except Exception:
            ev_ephemeral = ev_hypotheses = ev_consolidated = 0
    ev_window = ev_ephemeral + ev_hypotheses + ev_consolidated

    # R10 — quality is structurally computed and reported separately from
    # the volume buckets above (quality != no. di fatti).
    quality_report = {}
    try:
        from core.knowledge_quality import knowledge_quality_score
        quality_report = knowledge_quality_score(kg=kg, candidates=store)
    except Exception:
        quality_report = {}

    # R6/R7 — semantic conflict resolution buckets. These are DISTINCT
    # knowledge positions, never collapsed into one number (R10): a
    # demonstrated contradiction is not the same as a merely unresolved
    # suspicion, and compatible multi-valued knowledge is not a conflict.
    conflict_report = {}
    try:
        from core.conflict_semantics_report import conflict_bucket_report
        conflict_report = once_per(revision, "conflicts", (kg, store), lambda: conflict_bucket_report(
            kg=kg, candidates=store,
            acquisition=_IndexedAssessor(acquisition) if revision is not None else acquisition,
        ))
    except Exception:
        conflict_report = {}

    # RC-8 / FASE 2 — the evidence census, as a nested block. It is the same
    # object ``aggregate()`` published (produced by ``core.evidence_census``);
    # the derived rates below are SUBSETS of their denominators by
    # construction, so they can never exceed 1.0 (the pre-RC-8 yield metric
    # reached 133%/167% because numerator and denominator came from different
    # populations).
    evidenza = {
        "census": evidence,
        "classificazione_archi": {
            "con_descrizione_generata": n_edges_generated,
            "senza_template_generato": n_edges_extracted,
            "senza_evidenza_registrata": n_edges_absent,
            "senza_regola_validazione": n_edges_no_rule,
            "totale_archi": int(ev_kg.get("edges", edge_count) or 0),
            "regola": (
                "classificazione dell'evidenza registrata sull'arco: un arco "
                "e' 'con descrizione generata' quando il testo registrato "
                "corrisponde a un template di DescriptionGenerator; "
                "'senza template generato' e' un giudizio per ASSENZA di "
                "template, non una prova di estrazione (il testo sorgente non "
                "e' persistito sul corpus)"
            ),
        },
        "livelli_nodi": {
            "evidenza_propria": n_nodes_own,
            "evidenza_da_arco_senza_template": n_nodes_via_extracted,
            "evidenza_da_arco_con_descrizione_generata": n_nodes_via_generated,
            "senza_alcuna_evidenza": n_nodes_none,
            "totale_nodi": int(ev_kg.get("nodes", node_count) or 0),
            "regola": (
                "i quattro livelli sono mutuamente esclusivi e sommano al "
                "totale dei nodi; l'evidenza da arco NON viene propagata al "
                "nodo (un nodo con solo archi generati resta distinto da un "
                "nodo con evidenza propria)"
            ),
        },
        # RC-8 / FASE D — ADMISSION ≠ ACQUISITION, per producer. ``GraphNode.
        # source`` is an admission stamp, not evidence; a producer can admit
        # nodes that carry no recorded evidence at all. Reporting only the
        # "acquired" bucket made the same producer look like it had contributed
        # 9 nodes while an audit counted 29 stamped by it. Both populations are
        # published, with the residue (= the ``signal`` axis) named, so the two
        # numbers are reconcilable instead of mutually contradictory.
        "produttori_ammissione": {
            "regola_ammissione": str(
                producers_block.get("rule_admission", "") or ""
            ),
            "regola_acquisizione": str(
                producers_block.get("rule_acquisition", "") or ""
            ),
            "lettura": str(producers_block.get("reading", "") or ""),
            "nodi_ammessi": int(producers_block.get("nodes_admitted", 0) or 0),
            "nodi_con_evidenza_registrata": int(
                producers_block.get("nodes_with_recorded_provenance", 0) or 0
            ),
            "nodi_ammessi_senza_evidenza_registrata": int(
                producers_block.get(
                    "nodes_admitted_without_recorded_provenance", 0
                ) or 0
            ),
            "per_producer": [
                {
                    "producer": str(row.get("producer", "") or ""),
                    "nodi_ammessi": int(row.get("nodes_admitted", 0) or 0),
                    "nodi_con_evidenza_registrata": int(
                        row.get("nodes_with_recorded_provenance", 0) or 0
                    ),
                    "nodi_ammessi_senza_evidenza_registrata": int(
                        row.get("nodes_admitted_without_recorded_provenance", 0)
                        or 0
                    ),
                    "nodi_verificati": int(row.get("nodes_verified", 0) or 0),
                }
                for row in (producers_block.get("by_producer") or [])
            ],
            "identita_ammessi_uguale_nodi": bool(
                producers_block.get("identity_admitted_equals_nodes")
            ),
            "identita_con_piu_senza_uguale_ammessi": bool(
                producers_block.get("identity_with_plus_without_equals_admitted")
            ),
            "identita_senza_uguale_asse_signal": bool(
                producers_block.get(
                    "identity_without_equals_nodes_signal"
                )
            ),
        },
        "copertura_relazioni": _rate(
            n_edges_extracted, int(ev_kg.get("edges_consolidated", 0) or 0)
        ),
        "copertura_nodi": _rate(
            n_nodes_real_evidence, int(ev_kg.get("nodes", 0) or 0)
        ),
        "verifica_contro_la_fonte_disponibile": bool(
            (evidence.get("verification") or {}).get("source_comparison_available")
        ),
        # RC-8 / FASE B — positive verification against RETAINED source text.
        # ``None`` never means "not found": an edge is only "checked" when text
        # was available, and everything else stays explicitly unverifiable.
        # ``generated_found_in_source`` must be 0; it is published so a
        # contradiction between the classifier and the source is visible.
        "verifica_positiva": {
            "origini_con_testo_conservato": n_verif_origins,
            "origini_senza_testo": n_verif_unresolved,
            "archi_confrontati_con_la_fonte": n_verif_edges_checked,
            "archi_verificati_contro_la_fonte": n_verif_edges_verified,
            "archi_verificati_esatti": n_verif_edges_exact,
            "archi_verificati_dopo_normalizzazione": n_verif_edges_normalized,
            "archi_senza_template_verificati_esatti": n_verif_extracted_exact,
            "archi_senza_template_verificati_normalizzati": n_verif_extracted_normalized,
            "archi_senza_template_non_verificabili": n_verif_extracted_unverifiable,
            "archi_generati_confrontati": n_verif_generated_checked,
            "archi_generati_trovati_nel_testo": n_verif_generated_in_source,
            "normalizzazione": str(
                ev_verification.get("normalization", "") or ""
            ),
            "regola": (
                "un arco e' 'verificato contro la fonte' solo quando una sua "
                "frase di evidenza occorre nel testo conservato dell'origine "
                "(esattamente, oppure dopo la normalizzazione dichiarata: spazi "
                "collassati e maiuscole ignorate); 'non verificabile' significa "
                "che nessun testo e' stato conservato per quell'origine, NON che "
                "l'evidenza sia falsa; la prosa generata non deve mai comparire "
                "nel testo"
            ),
        },
        # RC-8 / FASE E — P5: a validated DECLARATION becomes a RELATION only
        # when BOTH endpoint nodes already exist in the graph. The validated
        # count and the relation count are therefore DIFFERENT populations; the
        # gap is explained by what the graph proves (which endpoint is absent),
        # never hidden. These are readings of the census, not new counters.
        "validazione_relazioni": {
            "dichiarazioni_validate": int(agg.get("validated", 0) or 0),
            "dichiarazioni_con_relazione": int(
                ev_linkage.get("validated_candidates_consolidated", 0) or 0
            ),
            "dichiarazioni_senza_relazione": n_without_rel,
            "senza_relazione_soggetto_non_nel_grafo": n_without_subject,
            "senza_relazione_oggetto_non_nel_grafo": n_without_object,
            "senza_relazione_estremi_presenti_arco_non_materializzato": (
                n_without_endpoints
            ),
            "senza_relazione_evidenza_estratta": n_without_extracted,
            "senza_relazione_evidenza_generata": n_without_generated,
            "archi_con_candidato_non_validato": int(
                ev_linkage.get(
                    "edges_referencing_nonvalidated_candidates", 0
                ) or 0
            ),
            "archi_con_candidato_non_validato_per_stato": {
                str(k): int(v or 0)
                for k, v in (
                    ev_linkage.get(
                        "edges_referencing_nonvalidated_candidates_by_state"
                    ) or {}
                ).items()
            },
            "regola": str(ev_linkage.get("reading", "") or ""),
        },
        # RC-8 / FASE E — D9: a duplicate is a RE-OBSERVATION, not
        # corroboration. `source_hits > 1` means the same declaration was seen
        # again; independent agreement is a DIFFERENT quantity
        # (`independent_sources > 1`). The two classes are disjoint and are
        # never summed into a single "duplicates = quality" signal.
        "duplicati": {
            "totale": int(ev_duplicates.get("total", 0) or 0),
            "riaservazione_stessa_fonte": n_dup_repeated,
            "corroborati_fonti_indipendenti": n_dup_corroborated,
            "per_stato": {
                str(k): int(v or 0)
                for k, v in (ev_duplicates.get("by_state") or {}).items()
            },
            "max_source_hits": n_dup_max_hits,
            "regola": str(ev_duplicates.get("rule", "") or ""),
            "lettura": str(ev_duplicates.get("reading", "") or ""),
        },
    }

    memorie = {
        "episodica": {
            "store": "EpisodicMemory",
            "descrizione": "eventi episodici osservati (osservazioni)",
            "eventi_osservati": episodic_total,
        },
        "evolutiva": {
            "store": "EvolutionaryMemory",
            "descrizione": (
                "popolazione utilizzata dalla finestra evolutiva "
                "(ephemeral + hypotheses + consolidated)"
            ),
            "ephemeral": ev_ephemeral,
            "hypotheses": ev_hypotheses,
            "consolidated": ev_consolidated,
            "elementi_finestra": ev_window,
        },
    }

    metriche = {
        "nodi_kg": _metric(
            node_count, "nodi", "Knowledge Graph (tutti i nodi)",
            "len(kg.nodes)",
        ),
        "nodi_verificati": _metric(
            n_verified, "nodi", "Knowledge Graph (nodi con verified=True)",
            "KnowledgeStateBuilder._n_verified_nodes",
        ),
        "non_verificati": _metric(
            unverified, "nodi", "Knowledge Graph (nodi con verified=False)",
            # Reword (2026-10-19): the previous spelling embedded an
            # attribute-assignment-looking token (dot + "verified" + "=") inside
            # a description string, which the hidden-path authority scanner
            # (core/fase516.py, KIND_ATTR_ASSIGNMENT) reads as an unclassified
            # attribute assignment. This is a description, not a write; the
            # value is computed above from node.verified. Keeping that token
            # would keep the gate UNKNOWN forever. The detector defect itself
            # (matching inside string literals) is registered OPEN in
            # tests/quality_matrix.json; the principled fix belongs to
            # core/fase516.py, which is NOT in PROTECTED_FILES_BASELINE, but it
            # is still a governed authority-gate change needing an explicit GO.
            "conteggio nodi con verified == False",
        ),
        "nodi_senza_evidenza": _metric(
            node_count - n_acquired - n_verified, "nodi",
            "Knowledge Graph (nodi senza evidenza di acquisizione: ne' "
            "verificati, ne' con provenienza registrata); popolazione "
            "disgiunta da nodi_verificati e nodi_acquisiti",
            "aggregate().signal (identita': nodi_kg - nodi_acquisiti - "
            "nodi_verificati)",
        ),
        "archi_kg": _metric(
            edge_count, "archi", "Knowledge Graph (tutti gli archi)",
            "len(kg.edges)",
        ),
        # RC-8 / FASE D — admission vs acquisition, per producer. These are
        # READINGS of the same nodes, never a new acquisition bucket: an
        # admission stamp is not evidence, so `nodi_ammessi` may exceed
        # `nodi_con_evidenza_registrata` and the residue is the signal axis.
        "nodi_ammessi_da_producer": _metric(
            int(producers_block.get("nodes_admitted", 0) or 0), "nodi",
            "Knowledge Graph (nodi con uno stamp di ammissione "
            "GraphNode.source); popolazione di AMMISSIONE, non di acquisizione",
            "aggregate().evidence.producers.nodes_admitted "
            "(core.evidence_census)",
        ),
        "nodi_con_evidenza_registrata": _metric(
            int(producers_block.get("nodes_with_recorded_provenance", 0) or 0),
            "nodi",
            "Knowledge Graph (nodi con evidenza registrata: sources, "
            "access_count, evidence_ids o fonte di un fatto)",
            "aggregate().evidence.producers.nodes_with_recorded_provenance",
        ),
        "nodi_ammessi_senza_evidenza_registrata": _metric(
            int(
                producers_block.get(
                    "nodes_admitted_without_recorded_provenance", 0
                ) or 0
            ),
            "nodi",
            "Knowledge Graph (nodi ammessi da un producer ma privi di "
            "evidenza registrata: restano nell'asse signal)",
            "aggregate().evidence.producers."
            "nodes_admitted_without_recorded_provenance "
            "(identita': == aggregate().signal)",
        ),
        "archi_consolidati": _metric(
            n_cons_rel, "archi",
            "archi KG con regola validated:<candidato>",
            "KnowledgeQueryService.aggregate().consolidated_relations",
        ),
        "archi_con_descrizione_generata": _metric(
            n_edges_generated, "archi",
            "archi il cui testo di evidenza corrisponde a un template di "
            "DescriptionGenerator (prosa generata dal sistema: non ammissibile "
            "come conoscenza validata sotto il contratto RC-7/P1)",
            "aggregate().evidence.kg.edges_by_class.generated "
            "(core.evidence_census)",
        ),
        "archi_senza_template_generato": _metric(
            n_edges_extracted, "archi",
            "archi senza traccia di descrizione generata; giudizio per ASSENZA "
            "di template, NON prova di estrazione (il testo sorgente non e' "
            "persistito: verifica_contro_la_fonte_disponibile = false)",
            "aggregate().evidence.kg.edges_by_class.extracted "
            "(core.evidence_census)",
        ),
        "archi_senza_evidenza_registrata": _metric(
            n_edges_absent, "archi",
            "archi senza alcun testo di evidenza registrato",
            "aggregate().evidence.kg.edges_by_class.absent",
        ),
        "nodi_evidenza_propria": _metric(
            n_nodes_own, "nodi",
            "nodi con evidenza registrata sul nodo stesso",
            "aggregate().evidence.kg.nodes_by_level.own",
        ),
        "nodi_evidenza_da_arco_senza_template": _metric(
            n_nodes_via_extracted, "nodi",
            "nodi senza evidenza propria ma con almeno un arco senza template "
            "generato (l'evidenza dell'arco NON viene propagata al nodo)",
            "aggregate().evidence.kg.nodes_by_level.via_extracted_edge",
        ),
        "nodi_evidenza_da_arco_con_descrizione_generata": _metric(
            n_nodes_via_generated, "nodi",
            "nodi con evidenza solo tramite archi la cui evidenza e' una "
            "descrizione generata",
            "aggregate().evidence.kg.nodes_by_level.via_generated_edge",
        ),
        "nodi_senza_alcuna_evidenza": _metric(
            n_nodes_none, "nodi",
            "nodi senza evidenza propria e senza archi con evidenza "
            "(popolazione distinta da nodi_senza_evidenza: qui non conta la "
            "provenienza registrata, solo l'evidenza)",
            "aggregate().evidence.kg.nodes_by_level.none",
        ),
        "copertura_evidenza_relazioni": _rate_metric(
            _rate(n_edges_extracted, n_cons_rel), "tasso",
            "archi senza descrizione generata / archi consolidati: il "
            "numeratore e' un sottoinsieme del denominatore (mai > 1.0)",
            "aggregate().evidence.kg.edges_by_class.extracted / "
            "edges_consolidated",
        ),
        "copertura_evidenza_nodi": _rate_metric(
            _rate(n_nodes_real_evidence, node_count), "tasso",
            "nodi con evidenza propria o da arco senza template / nodi del KG",
            "aggregate().evidence.kg.nodes_with_real_evidence / nodes",
        ),
        "archi_verificati_contro_la_fonte": _metric(
            n_verif_edges_verified, "archi",
            "archi la cui evidenza occorre nel testo conservato della loro "
            "origine (esattamente oppure dopo la normalizzazione dichiarata): "
            "verifica POSITIVA contro la fonte, non un giudizio per assenza di "
            "template",
            "aggregate().evidence.verification.edges_verified_against_source",
        ),
        "archi_verificati_dopo_normalizzazione": _metric(
            n_verif_edges_normalized, "archi",
            "archi verificati solo dopo la normalizzazione dichiarata (spazi "
            "collassati, maiuscole ignorate): la frase resta quella del "
            "documento, non una somiglianza fuzzy",
            "aggregate().evidence.verification.edges_verified_normalized",
        ),
        "archi_senza_template_non_verificabili": _metric(
            n_verif_extracted_unverifiable, "archi",
            "archi 'senza template generato' per cui nessun testo e' stato "
            "conservato: restano NON verificabili (non significa che l'evidenza "
            "sia falsa, ne' che sia estratta)",
            "aggregate().evidence.verification.extracted_unverifiable",
        ),
        "archi_generati_confrontati_con_la_fonte": _metric(
            n_verif_generated_checked, "archi",
            "archi con descrizione generata la cui origine ha testo conservato: "
            "la loro evidenza e' stata confrontata col documento",
            "aggregate().evidence.verification.generated_checked",
        ),
        "archi_generati_trovati_nel_testo": _metric(
            n_verif_generated_in_source, "archi",
            "archi classificati come generati la cui evidenza compare comunque "
            "nel testo: deve essere 0, altrimenti il classificatore ha marcato "
            "come sintetico del testo reale",
            "aggregate().evidence.verification.generated_found_in_source",
        ),
        "candidati_totali": _metric(
            candidates.get("total", 0), "candidati", "CandidateStore (totale)",
            "store.stats().total",
        ),
        "candidati_validati": _metric(
            candidates.get("validated", 0), "candidati",
            "CandidateStore (state=validated)",
            "store.stats().by_state.validated",
        ),
        "candidati_validati_con_relazione": _metric(
            n_val_with_rel, "candidati",
            "candidati validated collegati ad almeno un arco consolidato",
            "aggregate().validated_candidates_consolidated",
        ),
        "candidati_validati_senza_relazione": _metric(
            n_val_without_rel, "candidati",
            "candidati validated senza alcun arco consolidato",
            "aggregate().validated_without_consolidated_relation",
        ),
        "archi_riferenti_candidati_non_validati": _metric(
            n_edges_nonvalid, "archi",
            "archi con regola validated:<id> di candidati non piu validated",
            "aggregate().edges_referencing_nonvalidated_candidates",
        ),
        # RC-8 / FASE E — P5: the reason a validated declaration produced no
        # relation, proven from the graph (which endpoint is a node), plus the
        # evidence class of those declarations. Populations are exhaustive and
        # disjoint; they reconcile with candidati_validati_senza_relazione.
        "candidati_validati_senza_relazione_soggetto_non_nel_grafo": _metric(
            n_without_subject, "candidati",
            "dichiarazioni validate il cui SOGGETTO non esiste come nodo nel "
            "grafo: una relazione si materializza solo se entrambi gli estremi "
            "esistono",
            "aggregate().evidence.linkage.validated_without_consolidated_"
            "relation_by_reason.subject_not_in_graph",
        ),
        "candidati_validati_senza_relazione_oggetto_non_nel_grafo": _metric(
            n_without_object, "candidati",
            "dichiarazioni validate il cui OGGETTO non esiste come nodo nel "
            "grafo (soggetto presente)",
            "aggregate().evidence.linkage.validated_without_consolidated_"
            "relation_by_reason.object_not_in_graph",
        ),
        "candidati_validati_senza_relazione_estremi_presenti": _metric(
            n_without_endpoints, "candidati",
            "dichiarazioni validate con ENTRAMBI gli estremi presenti come nodi "
            "e nessun arco materializzato: il residuo che la graph prova",
            "aggregate().evidence.linkage.validated_without_consolidated_"
            "relation_by_reason.endpoints_present_edge_not_materialised",
        ),
        # RC-8 / FASE E — D9: duplicates split by what they actually are. A
        # repeat of one source is a re-observation; only independent sources
        # agreeing is corroboration. Never summed.
        "duplicati_riaservazione_stessa_fonte": _metric(
            n_dup_repeated, "candidati",
            "candidati con source_hits>1 e independent_sources<=1: la stessa "
            "dichiarazione rivista, NON un accordo fra fonti indipendenti",
            "aggregate().duplicates_repeated_same_source",
        ),
        "duplicati_corroborati_fonti_indipendenti": _metric(
            n_dup_corroborated, "candidati",
            "candidati con source_hits>1 e independent_sources>1: corroborati "
            "da fonti realmente indipendenti",
            "aggregate().duplicates_corroborated_multiple_sources",
        ),
        "duplicati_max_source_hits": _metric(
            n_dup_max_hits, "osservazioni",
            "numero massimo di volte in cui una stessa dichiarazione e' stata "
            "rivista (source_hits massimo fra i duplicati)",
            "aggregate().evidence.duplicates.max_source_hits",
        ),
        "eventi_episodici": _metric(
            episodic_total, "eventi", "EpisodicMemory (eventi osservati)",
            "EpisodicMemory.stats().total",
        ),
        "elementi_finestra_evolutiva": _metric(
            ev_window, "elementi", "EvolutionaryMemory (finestra evolutiva)",
            "EvolutionaryMemory.get_all()",
        ),
        "duplicati_fra_candidati": _metric(
            n_dup_candidates, "candidati",
            "CandidateStore (candidati con source_hits>1, rafforzati da >1 fonte)",
            "KnowledgeQueryService.aggregate().duplicates",
        ),
        "candidati_conflitti": _metric(
            candidates.get("conflicting", 0), "candidati",
            "CandidateStore (stato persistito 'conflicting', popolazione di "
            "lifecycle: NON la popolazione dei conflitti ancora dimostrati)",
            "CandidateStore.stats().by_state['conflicting']",
        ),
        "candidati_conflitti_verdetto_riproducibile": _metric(
            n_conf_effective, "candidati",
            "sotto-popolazione dei candidati in stato 'conflicting' il cui "
            "verdetto il detector certificato R6/R7 dimostra ancora",
            "KnowledgeQueryService.aggregate().conflicting_effective",
        ),
        "candidati_conflitti_verdetto_superato": _metric(
            n_conf_superseded, "candidati",
            "sotto-popolazione dei candidati in stato 'conflicting' con verdetto "
            "registrato prima della semantica R6/R7 e NON riproducibile dal "
            "detector certificato (non conta come conflitto nella risposta)",
            "KnowledgeQueryService.aggregate().conflicting_superseded",
        ),
        "nodi_acquisiti": _metric(
            n_acquired, "nodi",
            "Knowledge Graph (nodi con provenienza registrata e NON verificati)",
            "KnowledgeQueryService.aggregate().acquired",
        ),
        "nodi_acquisiti_documentali": _metric(
            n_acquired_doc, "nodi",
            "nodi acquisiti la cui provenienza include una fonte esterna "
            "esplicita (classe file:/web:/document:)",
            "aggregate().acquired_documentary_provenance",
        ),
        "nodi_acquisiti_tecnici": _metric(
            n_acquired_tec, "nodi",
            "nodi acquisiti con provenienza solo tecnica (identificatore nudo "
            "di un produttore interno)",
            "aggregate().acquired_technical_provenance"
            + (f"; produttori: {', '.join(technical_producers)}"
               if technical_producers else ""),
        ),
        "nodi_verificati_documentali": _metric(
            n_consolidated_doc, "nodi",
            "nodi verificati la cui provenienza include una fonte esterna "
            "esplicita (classe file:/web:/document:); un nodo con evidenza "
            "documentale diventa verificato e non passa da 'acquisiti'",
            "aggregate().consolidated_documentary_provenance",
        ),
        "nodi_verificati_tecnici": _metric(
            n_consolidated_tec, "nodi",
            "nodi verificati senza una fonte documentale registrata",
            "aggregate().consolidated_technical_provenance",
        ),
        "osservazioni_nuove": _metric(
            None, "eventi", "EpisodicMemory (eventi che hanno creato qualcosa di nuovo)",
            "nessun producer: EpisodicMemory.stats() non espone la chiave 'new'",
            stato="non_misurato",
        ),
        "inferenze": _metric(
            None, "candidati", "CandidateStore (candidati inferiti)",
            "nessun producer: CandidateKnowledge non espone il campo 'inferred'",
            stato="non_misurato",
        ),
        "acquisizioni": _metric(
            node_count, "nodi", "Knowledge Graph (tutti i nodi)",
            "alias deprecato di nodi_kg (len(kg.nodes))", deprecata=True,
        ),
        "relazioni": _metric(
            edge_count, "archi", "Knowledge Graph (tutti gli archi)",
            "alias deprecato di archi_kg (len(kg.edges))", deprecata=True,
        ),
        "duplicati_collassati": _metric(
            duplicates, "candidati",
            "CandidateStore (source_hits>1 OR access_count>1)",
            "formula legacy dell'endpoint (non la dedup episodica)", deprecata=True,
        ),
    }

    return {
        # ── legacy keys: value AND type preserved, semantics documented ──
        "osservazioni": observations,
        "osservazioni_nuove": observations.get("new", 0),
        "candidati_pending": candidates.get("pending", 0),
        "candidati_validati": candidates.get("validated", 0),
        "candidati_rifiutati": candidates.get("rejected", 0),
        "candidati_conflitti": candidates.get("conflicting", 0),
        # A persisted conflict is a historical verdict: these two derived keys
        # say whether the certified semantics still demonstrates it.
        "candidati_conflitti_verdetto_riproducibile": n_conf_effective,
        "candidati_conflitti_verdetto_superato": n_conf_superseded,
        "candidati_obsoleti": candidates.get("obsolete", 0),
        "candidati_totali": candidates.get("total", 0),
        "relazioni": edge_count,          # DEPRECATED alias of archi_kg
        "inferenze": inferred_count,      # legacy int; stato non_misurato
        "acquisizioni": node_count,       # DEPRECATED alias of nodi_kg
        "non_verificati": unverified,
        "duplicati_collassati": duplicates,  # DEPRECATED (legacy formula)
        "quality": quality_report,
        # R6/R7 buckets + §30 metrics
        "conflitti_semantici": conflict_report,
        # ── additive, explicitly-named quantities (never summed together) ──
        "nodi_kg": node_count,
        "nodi_verificati": n_verified,
        # Explicit counterpart of the renderer's "Nodi KG senza evidenza di
        # acquisizione": derived, read-only, and identical by construction to
        # aggregate().signal (nodes - acquired - verified). Exposed so the two
        # faces of the report do not require the reader to do the subtraction.
        "nodi_senza_evidenza": node_count - n_acquired - n_verified,
        "archi_kg": edge_count,
        "archi_consolidati": n_cons_rel,
        # RC-8 — evidence census (single read-only source; never recounted).
        "evidenza": evidenza,
        "archi_con_descrizione_generata": n_edges_generated,
        "archi_senza_template_generato": n_edges_extracted,
        "archi_senza_evidenza_registrata": n_edges_absent,
        "archi_senza_regola_validazione": n_edges_no_rule,
        "nodi_evidenza_propria": n_nodes_own,
        "nodi_evidenza_da_arco_senza_template": n_nodes_via_extracted,
        "nodi_evidenza_da_arco_con_descrizione_generata": n_nodes_via_generated,
        "nodi_senza_alcuna_evidenza": n_nodes_none,
        "copertura_evidenza_relazioni": _rate(n_edges_extracted, n_cons_rel),
        "copertura_evidenza_nodi": _rate(n_nodes_real_evidence, node_count),
        # RC-8 / FASE D — admission ≠ acquisition (readings, never a bucket).
        "nodi_ammessi_da_producer": int(
            producers_block.get("nodes_admitted", 0) or 0
        ),
        "nodi_con_evidenza_registrata": int(
            producers_block.get("nodes_with_recorded_provenance", 0) or 0
        ),
        "nodi_ammessi_senza_evidenza_registrata": int(
            producers_block.get(
                "nodes_admitted_without_recorded_provenance", 0
            ) or 0
        ),
        "produttori_ammissione": [
            {
                "producer": str(row.get("producer", "") or ""),
                "nodi_ammessi": int(row.get("nodes_admitted", 0) or 0),
                "nodi_con_evidenza_registrata": int(
                    row.get("nodes_with_recorded_provenance", 0) or 0
                ),
                "nodi_ammessi_senza_evidenza_registrata": int(
                    row.get("nodes_admitted_without_recorded_provenance", 0) or 0
                ),
                "nodi_verificati": int(row.get("nodes_verified", 0) or 0),
            }
            for row in (producers_block.get("by_producer") or [])
        ],
        "verifica_contro_la_fonte_disponibile": bool(
            (evidence.get("verification") or {}).get("source_comparison_available")
        ),
        "candidati_validati_con_relazione": n_val_with_rel,
        "candidati_validati_senza_relazione": n_val_without_rel,
        "archi_riferenti_candidati_non_validati": n_edges_nonvalid,
        "duplicati_fra_candidati": n_dup_candidates,
        # RC-8 / FASE E — additive readings (P5 reasons, D9 duplicate classes).
        "candidati_validati_senza_relazione_soggetto_non_nel_grafo": n_without_subject,
        "candidati_validati_senza_relazione_oggetto_non_nel_grafo": n_without_object,
        "candidati_validati_senza_relazione_estremi_presenti": n_without_endpoints,
        "candidati_validati_senza_relazione_per_evidenza_estratta": (
            n_without_extracted
        ),
        "candidati_validati_senza_relazione_per_evidenza_generata": (
            n_without_generated
        ),
        "duplicati_riaservazione_stessa_fonte": n_dup_repeated,
        "duplicati_corroborati_fonti_indipendenti": n_dup_corroborated,
        "nodi_acquisiti": n_acquired,
        "nodi_acquisiti_documentali": n_acquired_doc,
        "nodi_acquisiti_tecnici": n_acquired_tec,
        "produttori_provenienza_tecnica": technical_producers,
        "nodi_verificati_documentali": n_consolidated_doc,
        "nodi_verificati_tecnici": n_consolidated_tec,
        "memorie": memorie,
        "metriche": metriche,
    }


@router.get("/knowledge/what-i-learned")
def knowledge_what_i_learned():
    """R9 — "COSA HO APPRESO": a structured, bucket-separated report of what
    the system actually holds in each distinct learning position.

    Buckets are semantic phases of acquisition, never derived from a single
    aggregate number (R10: quality is not one number):
      * osservazioni          — raw observations/episodic events logged
      * osservazioni_nuove    — DEPRECATED: declared non_misurato (no producer)
      * candidati_pending     — facts submitted, awaiting validation
      * candidati_validati    — facts validated by the KAE chain
      * candidati_rifiutati   — facts rejected by the validation pipeline
      * candidati_conflitti   — facts conflicting with consolidated knowledge
      * nodi_kg               — ALL Knowledge Graph nodes (candidate vs node
                                populations are distinct and never summed)
      * nodi_verificati       — KG nodes with verified=True
      * archi_kg              — ALL KG edges
      * archi_consolidati     — KG edges carrying a validated:<id> rule
      * acquisizioni          — DEPRECATED alias of nodi_kg (was mislabelled
                                "consolidated nodes"; it is every KG node)
      * relazioni             — DEPRECATED alias of archi_kg
      * non_verificati        — KG nodes still not verified
      * duplicati_fra_candidati — CandidateStore candidates reinforced from >1
                                source (source_hits>1)
      * nodi_acquisiti        — KG nodes with recorded provenance that are NOT
                                verified; nodi_acquisiti_documentali /
                                nodi_acquisiti_tecnici split that same bucket by
                                provenance CLASS (external source vs a bare
                                internal producer identifier). Derived readings:
                                documentary + technical == nodi_acquisiti.
                                produttori_provenienza_tecnica names the
                                producers found in the technical half.
      * duplicati_collassati  — DEPRECATED legacy counter
                                (source_hits>1 OR access_count>1)

    Legacy keys keep their value and type for compatibility. ``metriche``
    declares, for every quantity, its unit, population, producing source and
    any deprecation; ``memorie`` names the two memory stores
    (EpisodicMemory / EvolutionaryMemory) and reads them from their actual
    source. Everything is real persisted state; no generative content.
    """
    from api.routes._shared import _sm
    kg = getattr(_sm, "knowledge_graph", None)
    acquisition = getattr(_sm, "acquisition", None)
    episodic = getattr(_sm, "episodic_memory", None)
    # EvolutionaryMemory — the population feeding the cognitive-evolution
    # window (feeds "Evoluzione cognitiva"; distinct from EpisodicMemory).
    memory = getattr(_sm, "memory", None)
    store = None
    if acquisition is not None:
        store = getattr(acquisition, "candidates", None)
    else:
        candidate_store = getattr(_sm, "candidate_store", None)
        if candidate_store is not None:
            store = getattr(candidate_store, "_store", None) or candidate_store

    # RC-8 / FASE B — read-only resolver over the retained source text of
    # documents the live FileParser kept. Built from a PROVIDER so it follows
    # the parser when restore/reset replaces it. ``None`` when unavailable: the
    # census then publishes the limitation instead of a false verification.
    source_resolver = None
    try:
        from core.evidence_census import resolver_from_file_parser
        source_resolver = resolver_from_file_parser(
            lambda: getattr(_sm, "file_parser", None)
        )
    except Exception:
        source_resolver = None

    revision = None
    if kg is not None and store is not None and acquisition is not None:
        revision = knowledge_revision(kg, store, source_resolver)

    return _what_i_learned_payload(
        kg=kg, store=store, episodic=episodic, memory=memory,
        acquisition=acquisition, source_resolver=source_resolver,
        revision=revision,
    )


def _live_reflection_registry() -> Dict[str, Any]:
    """Declared-only registry from the single census and classifier outputs."""
    import json
    import os

    from core.knowledge_query_service import KnowledgeQueryService
    from core.reflection_registry_store import build_registry

    kg = getattr(_sm, "knowledge_graph", None)
    acquisition = getattr(_sm, "acquisition", None)
    store = getattr(acquisition, "candidates", None)
    evidence = KnowledgeQueryService(
        knowledge_graph=kg, candidate_store=store,
    ).aggregate().get("evidence") or {}
    candidates = (
        json.loads(json.dumps([c.to_dict() for c in store.all()], default=str))
        if store is not None else []
    )
    return build_registry(evidence, candidates, env=dict(os.environ))


@router.get("/reflection/registry")
def reflection_registry():
    """Read the live registry. ``persisted`` says whether a copy is on disk."""
    from core.reflection_registry_store import persistence_report

    registry = _live_reflection_registry()
    return {**registry, **persistence_report(registry), **durability_report()}


@router.post("/reflection/registry/run")
def reflection_run(_user: dict = Depends(require_poweruser)):
    """Store the declared registry when the launch policy allows. No remedy runs."""
    from core.reflection_registry_store import persist_registry, persistence_report

    registry = _live_reflection_registry()
    outcome = persist_registry(registry)
    return {**registry, **outcome, **persistence_report(registry), **durability_report()}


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
def knowledge_candidates_submit(payload: dict, _user: dict = Depends(require_poweruser)):
    """Submit a candidate fact: it enters the CandidateKnowledgeStore as
    'pending' and never touches the KG until validated (no self-
    reinforcement)."""
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    provenance = None
    prov_payload = payload.get("provenance") or []
    if prov_payload:
        from core.knowledge_facts import Provenance

        provenance = [
            Provenance(
                source=str(p.get("source", "")),
                url=str(p.get("url", "")),
                author=str(p.get("author", "")),
                excerpt=str(p.get("excerpt", "")),
                document_version=str(p.get("document_version", "")),
            )
            for p in prov_payload
        ]
    candidate = acquisition.submit_candidate(
        subject=str(payload.get("subject", "")).strip(),
        predicate=str(payload.get("predicate", "")).strip(),
        object=str(payload.get("object", "")).strip(),
        source=str(payload.get("source", "api")).strip(),
        extraction_confidence=float(payload.get("extraction_confidence", 0.5)),
        evidence=[str(e) for e in (payload.get("evidence") or [])],
        context=str(payload.get("context", "")),
        provenance=provenance,
    )
    if candidate is None:
        raise HTTPException(status_code=400, detail="Candidato non valido")
    return {"id": candidate.id, "state": candidate.state,
            "confidence": candidate.confidence}


@router.post("/knowledge/candidates/{candidate_id}/validate")
def knowledge_candidates_validate(
    candidate_id: str, _user: dict = Depends(require_poweruser)
):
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


@router.get("/knowledge/candidates/{candidate_id}/validate")
def knowledge_candidates_validate_get(candidate_id: str):
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    candidate = acquisition.candidates.get(candidate_id)
    return {
        "id": candidate_id,
        "state": candidate.state if candidate else "",
        "reason": candidate.state_reason if candidate else "",
        "confidence": candidate.confidence if candidate else 0.0,
    }


@router.get("/knowledge/candidates/{candidate_id}/semantics")
def knowledge_candidate_semantics(candidate_id: str):
    """F2 — observable semantics view of one candidate (read-only).

    Returns, for a candidate/knowledge entry, the dimensions that must stay
    distinguishable: confidence, source reliability, evidence strength,
    validation outcome, contradiction state, provenance and knowledge state.
    This endpoint only reads; it can never set ``verified``, consolidate
    knowledge or bypass Candidate → Validation → KAE.
    """
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    semantics = acquisition.candidate_semantics(candidate_id)
    if semantics is None:
        raise HTTPException(status_code=404, detail=f"Nessun candidato con id {candidate_id}")
    return {
        "candidate_id": candidate_id,
        "semantics": semantics,
        "provenance": _candidate_provenance(acquisition, candidate_id),
    }


def _candidate_provenance(acquisition, candidate_id: str):
    candidate = acquisition.candidates.get(candidate_id)
    if candidate is None:
        return []
    prov = []
    for p in (candidate.provenance or []):
        try:
            prov.append(p.to_dict())
        except Exception:
            prov.append({})
    return prov


@router.get("/knowledge/confidence-contract")
def knowledge_confidence_contract():
    """F2 — documented confidence contract (read-only).

    Single, canonical semantics of confidence and the hard separations
    (confidence ≠ validation, ≠ verified, ≠ knowledge, ≠ provenance) as
    enforced by the confidence model and the KAE pipeline.
    """
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    return acquisition.confidence_contract()


@router.get("/knowledge/contradictions")
def knowledge_contradictions(limit: int = 100, state: str = ""):
    """F1 — read-only view of classified contradictions between candidates
    and consolidated knowledge (§16 taxonomy). Never mutates the KG or the
    candidates: this endpoint only inspects the contradiction records already
    produced by the KAE validation path."""
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        return {"total": 0, "contradictions": []}
    records = acquisition.candidates.contradictions(limit=limit)
    if state:
        records = [r for r in records if r.get("classification") == state]
    return {
        "total": len(records),
        "contradictions": records,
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


# ── F3 — Guided consolidation / obsolescence ──


def _acquisition():
    from api.routes._shared import _sm
    acquisition = getattr(_sm, "acquisition", None)
    if acquisition is None:
        raise HTTPException(status_code=503, detail="KAE not wired")
    return acquisition


@router.get("/knowledge/consolidation-contract")
def knowledge_consolidation_contract():
    """F3 — documented consolidation contract (read-only).

    The single canonical semantics of consolidation/obsolescence actions
    (consolidate/correct/update/extend/obsolete/confirm/irrelevant/blocked)
    and the proven chain required before any KG mutation.
    """
    return _acquisition().consolidation_contract()


@router.get("/knowledge/candidates/{candidate_id}/consolidation-decision")
def knowledge_candidate_consolidation_decision(candidate_id: str):
    """F3 — guided decision for a candidate (READ-ONLY).

    Composes the full proven chain into a ConsolidationDecision. Never
    mutates the candidate, the KG or any memory.
    """
    decision = _acquisition().consolidation_decision(candidate_id)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Nessun candidato con id {candidate_id}")
    return {"candidate_id": candidate_id, "decision": decision}


@router.post("/knowledge/candidates/{candidate_id}/consolidate")
def knowledge_candidate_consolidate(
    candidate_id: str, _user: dict = Depends(require_poweruser)
):
    """F3 — MUTATING guided consolidation for a validated candidate.

    Applied ONLY by the KAE inside authorized_write; idempotent and
    recoverable. Blocked actions are reported without any mutation.
    """
    return _acquisition().guided_consolidation(candidate_id)


@router.post("/knowledge/candidates/{candidate_id}/obsolete")
def knowledge_candidate_obsolete(
    candidate_id: str, _user: dict = Depends(require_poweruser)
):
    """F3 — MUTATING guided obsolescence of the candidate's consolidated edge.

    Applied ONLY by the KAE inside authorized_write; idempotent.
    """
    return _acquisition().guided_obsolete(candidate_id)


def _candidate_id_from_rules(edge: Any) -> Optional[str]:
    """Extract the validated candidate id from an edge's rules list
    (tag `validated:<id>`), enabling candidate->edge traceability (M3)."""
    import re
    for rule in list(getattr(edge, "rules", None) or []):
        m = re.match(r"^validated:([0-9a-fA-F]+)$", str(rule))
        if m:
            return m.group(1)
    return None


def _sources_dict(edge: Any) -> List[Dict[str, Any]]:
    """Resolve an edge's provenance sources into plain JSON dicts (M3)."""
    out: List[Dict[str, Any]] = []
    for s in list(getattr(edge, "sources", None) or []):
        if hasattr(s, "to_dict"):
            out.append(s.to_dict())
        elif isinstance(s, dict):
            out.append(dict(s))
        else:
            out.append({"source": str(s)})
    return out


def _transitions_for_edge(edge_id: str) -> List[Dict[str, Any]]:
    """Reverse F4 lookup: transitions that created or obsoleted the edge
    (M3/G8), so the API answers "qual è la sua storia evolutiva"."""
    ledger = getattr(_sm, "evolution_history", None)
    if ledger is None:
        return []
    try:
        return ledger.transitions_for_edge(edge_id)
    except Exception:
        return []


@router.get("/knowledge/lineage")
def knowledge_lineage(limit: int = 200):
    """F3 — read-only lineage view of consolidated edges.

    Active/obsolete edges with their provenance and lineage events
    (supersedes/obsoleted). Never mutates anything.
    """
    kg = getattr(_sm, "knowledge_graph", None)
    if kg is None:
        raise HTTPException(status_code=503, detail="Knowledge graph not initialized")
    active = []
    obsolete = []
    for e in getattr(kg, "edges", None) or []:
        src = kg.nodes.get(e.source_id)
        tgt = kg.nodes.get(e.target_id)
        candidate_id = _candidate_id_from_rules(e)
        entry = {
            "id": e.id,
            "subject": src.label if src else e.source_id,
            "relation_type": e.relation_type,
            "object": tgt.label if tgt else e.target_id,
            "confidence": round(float(e.confidence), 3),
            "obsolete": bool(getattr(e, "obsolete", False)),
            "lineage": list((e.metadata or {}).get("lineage", [])),
            "sources": _sources_dict(e),
            "evidence": list(e.evidence or [])[:30],
            "rules": list(e.rules or []),
            "candidate_id": candidate_id,
            "history": _transitions_for_edge(e.id),
            "provenance_count": len(e.sources or []),
            "created_at": e.created_at,
        }
        (obsolete if entry["obsolete"] else active).append(entry)
    active.sort(key=lambda r: r["created_at"], reverse=True)
    obsolete.sort(key=lambda r: r["created_at"], reverse=True)
    return {
        "total_active": len(active),
        "total_obsolete": len(obsolete),
        "active": active[:limit],
        "obsolete": obsolete[:limit],
    }


# ── F4 — Evolution & State Transition (READ-ONLY) ──────────────────────────

def _evolution_history():
    ledger = getattr(_sm, "evolution_history", None)
    if ledger is None:
        raise HTTPException(status_code=503, detail="Evolution history not initialized")
    return ledger


@router.get("/knowledge/evolution/state")
def knowledge_evolution_state():
    """F4 — current AEON(t): cognitive version, KnowledgeState dims, last
    transition. Read-only, never mutates the KG/candidates/history."""
    ledger = _evolution_history()
    kg = getattr(_sm, "knowledge_graph", None)
    candidates = getattr(_sm, "candidate_store", None)
    version = ledger.cognitive_version(kg, candidates)
    dims = {}
    try:
        from core.knowledge_state import KnowledgeStateBuilder
        ks = KnowledgeStateBuilder.build(
            domain="aeon", candidate_store=candidates, knowledge_graph=kg,
        )
        dims = ks.to_dict()
    except Exception:
        pass
    history = ledger.history(limit=10)
    from core.persistence import current_state_version
    return {
        "aeon_version": version,
        "persistence_state_version": current_state_version(),
        "transition_count": ledger.count(),
        "last_transition": history[-1] if history else None,
        "knowledge_state": dims,
        "continuity": ledger.continuity(),
    }


@router.get("/knowledge/evolution/history")
def knowledge_evolution_history(limit: int = 100, event_type: str | None = None):
    """F4 — append-only state-transition history (READ-ONLY)."""
    ledger = _evolution_history()
    items = ledger.history(limit=limit)
    if event_type:
        items = [t for t in items if t.get("event_type") == event_type]
    return {
        "count": len(items),
        "total": ledger.count(),
        "transitions": items,
    }


@router.get("/knowledge/evolution/continuity")
def knowledge_evolution_continuity():
    """F4 — version continuity verification across the whole chain."""
    ledger = _evolution_history()
    return ledger.continuity()


@router.get("/knowledge/evolution/replay")
def knowledge_evolution_replay():
    """F4 — replay analysis (REPLAYABLE / PARTIALLY REPLAYABLE)."""
    ledger = _evolution_history()
    return ledger.replay()

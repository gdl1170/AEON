from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from api.routes._shared import _sm, bootstrap
from models.cognitive_bootstrap import (
    DomainPack,
    FoundationConcept,
    MaturityLevel,
    OrganizationPack,
)

log = logging.getLogger("aeon")
router = APIRouter()


@router.get("/bootstrap/status")
async def get_bootstrap_status():
    return bootstrap.get_state()


@router.get("/bootstrap/foundation")
async def get_foundation(domain: Optional[str] = Query(None), detail: bool = Query(False)):
    if domain:
        d = bootstrap.foundation_domains.get(domain)
        if not d:
            raise HTTPException(status_code=404, detail=f"Domain '{domain}' not found")
        return d.to_dict() if not detail else {
            "domain": d.domain,
            "concept_count": len(d.concepts),
            "avg_understanding": d.avg_understanding,
            "coverage": d.coverage,
            "concepts": [c.to_dict() for c in d.concepts],
        }
    return bootstrap.get_foundation_summary()


@router.get("/bootstrap/domains")
async def list_domains():
    return {
        "domains": list(bootstrap.foundation_domains.keys()),
        "count": len(bootstrap.foundation_domains),
    }


@router.get("/bootstrap/genome")
async def get_genome():
    return {"genome": bootstrap.genome.to_dict()}


@router.get("/bootstrap/domain-packs")
async def list_domain_packs():
    return {
        "packs": [p.to_dict() for p in bootstrap.domain_packs.values()],
        "count": len(bootstrap.domain_packs),
    }


class InstallPackRequest(BaseModel):
    name: str
    version: str = "1.0.0"
    domain: str
    description: str = ""
    concepts: List[Dict[str, Any]] = []
    sources: List[str] = []


@router.post("/bootstrap/install-pack")
async def install_domain_pack(request: InstallPackRequest):
    concepts = []
    for c in request.concepts:
        concepts.append(FoundationConcept(
            name=c.get("name", ""),
            domain=c.get("domain", request.domain),
            description=c.get("description", ""),
            knowledge_level=c.get("knowledge_level", "validated"),
            understanding_level=c.get("understanding_level", 3),
            confidence=c.get("confidence", 0.8),
            importance=c.get("importance", 0.6),
            sources=c.get("sources", request.sources),
        ))
    pack = DomainPack(
        name=request.name,
        version=request.version,
        domain=request.domain,
        description=request.description,
        concepts=concepts,
        sources=request.sources,
    )
    bootstrap.install_domain_pack(pack)
    return {"status": "installed", "pack_id": pack.pack_id, "concepts": len(concepts)}


@router.post("/bootstrap/remove-pack")
async def remove_domain_pack(pack_id: str = Query(...)):
    ok = bootstrap.remove_domain_pack(pack_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Pack '{pack_id}' not found")
    return {"status": "removed", "pack_id": pack_id}


@router.get("/bootstrap/organization-packs")
async def list_organization_packs():
    return {
        "packs": [p.to_dict() for p in bootstrap.organization_packs.values()],
        "count": len(bootstrap.organization_packs),
    }


class InstallOrgPackRequest(BaseModel):
    name: str
    version: str = "1.0.0"
    organization: str
    description: str = ""
    concepts: List[Dict[str, Any]] = []
    procedures: List[Dict[str, Any]] = []
    regulations: List[str] = []


@router.post("/bootstrap/install-org-pack")
async def install_org_pack(request: InstallOrgPackRequest):
    concepts = []
    for c in request.concepts:
        concepts.append(FoundationConcept(
            name=c.get("name", ""),
            domain=c.get("domain", "organization"),
            description=c.get("description", ""),
            confidence=c.get("confidence", 0.8),
        ))
    pack = OrganizationPack(
        name=request.name,
        version=request.version,
        organization=request.organization,
        description=request.description,
        concepts=concepts,
        procedures=request.procedures,
        regulations=request.regulations,
    )
    bootstrap.install_organization_pack(pack)
    return {"status": "installed", "pack_id": pack.pack_id}


@router.post("/bootstrap/remove-org-pack")
async def remove_org_pack(pack_id: str = Query(...)):
    ok = bootstrap.remove_organization_pack(pack_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Pack '{pack_id}' not found")
    return {"status": "removed", "pack_id": pack_id}


class BootstrapRunRequest(BaseModel):
    level: str = "scholar"


@router.post("/bootstrap/run")
async def run_bootstrap(request: BootstrapRunRequest):
    try:
        level = MaturityLevel(request.level)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid level: {request.level}")
    continuum = getattr(_sm, "source_continuum", None)
    result = bootstrap.bootstrap(level, acquire_sources=continuum)
    return {"status": "ok" if result.passed else "failed", "validation": result.to_dict()}


@router.post("/bootstrap/validate")
async def validate_bootstrap():
    result = bootstrap.validate_bootstrap()
    return {"validation": result.to_dict()}


@router.post("/bootstrap/create-snapshot")
async def create_snapshot():
    snap = bootstrap.create_snapshot()
    return {"snapshot_id": snap.snapshot_id, "timestamp": snap.timestamp, "fitness": snap.cognitive_fitness.to_dict() if snap.cognitive_fitness else None}


@router.post("/bootstrap/load-snapshot")
async def load_snapshot(snapshot_id: str = Query(...)):
    for s in bootstrap.snapshots:
        if s.snapshot_id == snapshot_id:
            bootstrap.load_snapshot(s)
            return {"status": "loaded", "snapshot_id": snapshot_id}
    raise HTTPException(status_code=404, detail=f"Snapshot '{snapshot_id}' not found")


@router.get("/bootstrap/snapshots")
async def list_snapshots():
    return {
        "snapshots": [{"snapshot_id": s.snapshot_id, "timestamp": s.timestamp, "maturity_level": s.maturity_level.value, "fitness_overall": s.cognitive_fitness.overall if s.cognitive_fitness else 0} for s in bootstrap.snapshots],
        "count": len(bootstrap.snapshots),
    }


@router.get("/bootstrap/cognitive-fitness")
async def get_cognitive_fitness():
    fitness = bootstrap.compute_fitness()
    trend = bootstrap.get_fitness_trend()
    return {
        "fitness": fitness.to_dict(),
        "trend": trend,
        "history": [f.to_dict() for f in bootstrap.fitness_history[-50:]],
    }


@router.post("/bootstrap/upgrade")
async def upgrade_bootstrap(target_level: str = Query(...)):
    try:
        level = MaturityLevel(target_level)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid level: {target_level}")

    current_idx = list(MaturityLevel).index(bootstrap.current_maturity)
    target_idx = list(MaturityLevel).index(level)
    if target_idx <= current_idx:
        raise HTTPException(status_code=400, detail=f"Already at or above {target_level}")

    result = bootstrap.bootstrap(level)
    return {
        "status": "upgraded",
        "from": bootstrap.current_maturity.value,
        "to": level.value,
        "validation": result.to_dict(),
    }


@router.get("/bootstrap/foundation-knowledge")
async def get_foundation_knowledge(search: Optional[str] = Query(None)):
    results = []
    for domain_name, domain in bootstrap.foundation_domains.items():
        for c in domain.concepts:
            if search and search.lower() not in c.name.lower() and search.lower() not in c.description.lower():
                continue
            results.append(c.to_dict())
    return {"results": results[:100], "total": len(results), "query": search}

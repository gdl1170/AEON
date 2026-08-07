from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from api.routes._shared import _sm, bootstrap
from models.cognitive_bootstrap import CognitiveFitness, MaturityLevel
from models.cognitive_lineage import (
    BirthConfig,
    BirthReason,
    CognitiveMergeResult,
    DOMAIN_EXPERT_PROFILES,
    DomainExpertProfile,
    EnhancedCognitiveSnapshot,
    SnapshotDiff,
    SnapshotType,
)

log = logging.getLogger("aeon")
router = APIRouter(prefix="/lineage", tags=["lineage"])


@router.get("/birth-options")
async def get_birth_options() -> Dict:
    return {
        "options": [
            {
                "type": "empty",
                "name": "Età 0",
                "description": "Empty cognitive state with genome and metacognition only",
                "cognitive_level": 0.1,
                "domains": 0,
                "concepts": 0,
                "fitness": 0.1,
                "size_estimate_kb": 2,
            },
            {
                "type": "foundation",
                "name": "Foundation",
                "description": "Foundation knowledge across all 13 domains with basic understanding",
                "cognitive_level": 0.3,
                "domains": 13,
                "concepts": 105,
                "fitness": 0.35,
                "size_estimate_kb": 50,
            },
            {
                "type": "scholar",
                "name": "Scholar",
                "description": "Consolidated general culture with mid-high understanding and cognitive strategies",
                "cognitive_level": 0.6,
                "domains": 13,
                "concepts": 105,
                "fitness": 0.55,
                "size_estimate_kb": 120,
            },
            {
                "type": "domain_expert",
                "name": "Domain Expert",
                "description": "Specialized expertise in one or more domains",
                "cognitive_level": 0.8,
                "domains": 13,
                "concepts": 200,
                "fitness": 0.75,
                "size_estimate_kb": 300,
                "profiles": [p.to_dict() for p in DOMAIN_EXPERT_PROFILES],
            },
            {
                "type": "enterprise",
                "name": "Enterprise",
                "description": "Full enterprise-ready cognitive state with organization packs and business goals",
                "cognitive_level": 0.85,
                "domains": 13,
                "concepts": 300,
                "fitness": 0.8,
                "size_estimate_kb": 500,
            },
        ],
        "last_snapshot": _get_last_snapshot_info(),
    }


@router.post("/birth")
async def cognitive_birth(config: BirthConfig) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    if lineage.root_snapshot_id and lineage.active_snapshot_id:
        return {
            "message": "AEON already has a birth state",
            "active_snapshot_id": lineage.active_snapshot_id,
            "lineage_id": lineage.lineage_id,
            "already_initialized": True,
        }

    # Bootstrap to the matching level
    maturity_map = {
        SnapshotType.EMPTY: MaturityLevel.SEED,
        SnapshotType.FOUNDATION: MaturityLevel.SCHOLAR,
        SnapshotType.SCHOLAR: MaturityLevel.SCHOLAR,
        SnapshotType.DOMAIN_EXPERT: MaturityLevel.PROFESSIONAL,
        SnapshotType.ENTERPRISE: MaturityLevel.ENTERPRISE,
    }
    target = maturity_map.get(config.birth_type, MaturityLevel.SEED)
    bootstrap.bootstrap(target)

    fitness = bootstrap.compute_fitness()
    snap = lineage.create_birth_snapshot(
        birth_config=config,
        genome=bootstrap.genome,
        foundation=bootstrap.foundation_domains,
        fitness=fitness,
    )

    lineage.record_learning_event(f"AEON born as {config.birth_type.value}")
    lineage.record_identity_change(f"Initial identity: {config.birth_type.value}")

    return {
        "message": f"AEON born as {config.birth_type.value}",
        "snapshot_id": snap.snapshot_id,
        "lineage_id": lineage.lineage_id,
        "snapshot": snap.to_dict(),
    }


@router.get("/snapshots")
async def list_snapshots() -> Dict:
    lineage = _sm.lineage
    if not lineage:
        return {"snapshots": [], "total": 0}
    return {
        "snapshots": [s.to_dict() for s in lineage.snapshots.values()],
        "total": len(lineage.snapshots),
    }


@router.get("/snapshots/{snapshot_id}")
async def get_snapshot(snapshot_id: str) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=404, detail="No lineage engine")
    snap = lineage.snapshots.get(snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found")
    return snap.to_dict()


@router.post("/snapshots/create")
async def create_snapshot(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")
    if not lineage.active_snapshot_id:
        raise HTTPException(status_code=400, detail="No active snapshot; perform birth first")

    fitness = bootstrap.compute_fitness()
    snap = lineage.create_snapshot(
        name=data.get("name", ""),
        description=data.get("description", ""),
        reason=data.get("reason", "evolution"),
        genome=bootstrap.genome,
        foundation=bootstrap.foundation_domains,
        domain_packs=bootstrap.domain_packs,
        org_packs=bootstrap.organization_packs,
        fitness=fitness,
    )
    return {"snapshot_id": snap.snapshot_id, "snapshot": snap.to_dict()}


@router.post("/snapshots/load")
async def load_snapshot(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    snapshot_id = data.get("snapshot_id", data.get("id", ""))
    if not snapshot_id:
        raise HTTPException(status_code=400, detail="snapshot_id required")

    success, snap = lineage.load_snapshot(snapshot_id)
    if not success or not snap:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found or load failed")

    return {
        "message": f"Snapshot {snap.name} loaded",
        "snapshot_id": snapshot_id,
        "snapshot": snap.to_dict(),
    }


@router.get("/timeline")
async def get_timeline() -> Dict:
    lineage = _sm.lineage
    if not lineage:
        return {"timeline": []}
    return {"timeline": lineage.get_timeline(), "lineage_id": lineage.lineage_id}


@router.get("/tree")
async def get_lineage_tree() -> Dict:
    lineage = _sm.lineage
    if not lineage:
        return {"nodes": [], "total_nodes": 0, "lineage_id": ""}
    return lineage.get_lineage_tree()


@router.get("/compare/{snapshot_a}/{snapshot_b}")
async def compare_snapshots(snapshot_a: str, snapshot_b: str) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    diff = lineage.compare(snapshot_a, snapshot_b)
    if not diff:
        raise HTTPException(status_code=404, detail="Snapshots not found or comparison failed")

    return {"diff": diff.to_dict(), "status": "compared"}


@router.post("/branch")
async def branch_snapshot(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    source_id = data.get("source_snapshot_id", data.get("snapshot_id", ""))
    if not source_id:
        raise HTTPException(status_code=400, detail="source_snapshot_id required")

    branch = lineage.branch(
        source_snapshot_id=source_id,
        branch_name=data.get("name", ""),
        reason=data.get("reason", "user_request"),
    )
    if not branch:
        raise HTTPException(status_code=404, detail=f"Source snapshot {source_id} not found")

    return {
        "message": f"Branch created from {source_id}",
        "snapshot_id": branch.snapshot_id,
        "lineage_id": branch.lineage_id,
        "snapshot": branch.to_dict(),
    }


@router.post("/merge")
async def merge_snapshots(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    a_id = data.get("snapshot_a_id", "")
    b_id = data.get("snapshot_b_id", "")
    if not a_id or not b_id:
        raise HTTPException(status_code=400, detail="Both snapshot_a_id and snapshot_b_id required")

    result = lineage.merge(
        a_id, b_id,
        genome=bootstrap.genome,
        foundation=bootstrap.foundation_domains,
    )
    return {"result": result.to_dict()}


@router.post("/export/{snapshot_id}")
async def export_snapshot(snapshot_id: str) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    export = lineage.export_snapshot(snapshot_id)
    if not export:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found")

    return {"snapshot_id": snapshot_id, "export": export, "format": "aeon_snapshot_v1"}


@router.post("/import")
async def import_snapshot(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    export_data = data.get("export", {})
    if not export_data:
        raise HTTPException(status_code=400, detail="export data required")

    success, snap = lineage.import_snapshot(export_data)
    if not success or not snap:
        raise HTTPException(status_code=400, detail="Import failed: integrity check or parsing error")

    return {
        "message": "Snapshot imported successfully",
        "snapshot_id": snap.snapshot_id,
        "snapshot": snap.to_dict(),
    }


@router.get("/expert-profiles")
async def get_expert_profiles() -> Dict:
    return {"profiles": [p.to_dict() for p in DOMAIN_EXPERT_PROFILES]}


@router.post("/record-learning-event")
async def record_learning_event(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    event = data.get("event", "")
    if event:
        lineage.record_learning_event(event)
    return {"recorded": True, "total_events": len(lineage.major_learning_events)}


@router.post("/record-identity-change")
async def record_identity_change(data: Dict) -> Dict:
    lineage = _sm.lineage
    if not lineage:
        raise HTTPException(status_code=500, detail="Lineage engine not available")

    change = data.get("change", "")
    if change:
        lineage.record_identity_change(change)
    return {"recorded": True, "total_changes": len(lineage.identity_change_log)}


def _get_last_snapshot_info() -> Optional[Dict]:
    lineage = getattr(_sm, "lineage", None)
    if not lineage or not lineage.active_snapshot_id:
        return None
    snap = lineage.snapshots.get(lineage.active_snapshot_id)
    if not snap:
        return None
    return {
        "snapshot_id": snap.snapshot_id,
        "name": snap.name,
        "snap_type": snap.snap_type.value,
        "creation_date": snap.creation_date,
        "lineage_id": snap.lineage_id,
        "fitness": snap.cognitive_fitness.get("overall", 0),
    }

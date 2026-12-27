from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.routes._shared import bootstrap, capability, lineage
from core.snapshot_library import SnapshotLibrary, SnapshotRegistry, compute_state_hash
from models.snapshot_library import BIRTH_CATEGORY_GROUPS, SnapshotCategory

log = logging.getLogger("aeon")

router = APIRouter(prefix="/snapshots", tags=["snapshots"])

_registry = SnapshotRegistry()
_library = SnapshotLibrary.get_instance()


@router.get("")
async def list_snapshots(category: Optional[str] = None, group: Optional[str] = None):
    if group:
        snapshots = _library.get_snapshots_by_group(group)
    elif category:
        try:
            cat = SnapshotCategory(category)
            snapshots = _library.get_by_category(cat)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid category: {category}")
    else:
        snapshots = _library.list_all()
    return {
        "snapshots": [s.to_dict() for s in snapshots],
        "total": len(snapshots),
        "categories": _library.get_categories(),
    }


@router.get("/categories")
async def get_categories():
    return {"categories": _library.get_categories()}


@router.get("/origin")
async def get_origin():
    origin = _registry.get_origin()
    if not origin:
        return {"origin": None, "message": "No genesis event recorded yet"}
    return {"origin": origin}


@router.get("/{snapshot_id}")
async def get_snapshot(snapshot_id: str):
    snap = _library.get(snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found")
    return snap.to_dict()


@router.get("/{snapshot_id}/preview")
async def preview_snapshot(snapshot_id: str):
    preview = _library.get_preview(snapshot_id)
    if not preview:
        raise HTTPException(status_code=404, detail=f"Snapshot {snapshot_id} not found")
    return preview


class LoadSnapshotRequest(BaseModel):
    snapshot_id: str
    user_choice: str = ""


@router.post("/load")
async def load_snapshot(req: LoadSnapshotRequest):
    snap = _library.get(req.snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail=f"Snapshot {req.snapshot_id} not found")

    if _registry.active_snapshot_id:
        return {
            "message": f"AEON already initialized as {_registry.active_snapshot_id}",
            "already_initialized": True,
        }

    if snap.category.value == "continuation":
        from api.routes._shared import _sm as sm_ref
        existing_lineage = getattr(sm_ref, 'lineage', None)
        if existing_lineage and existing_lineage.active_snapshot_id:
            restored_snap = existing_lineage.snapshots.get(existing_lineage.active_snapshot_id)
            if restored_snap:
                _registry.active_snapshot_id = existing_lineage.active_snapshot_id
                return {
                    "message": f"AEON resumed from {restored_snap.name}",
                    "snapshot_id": restored_snap.snapshot_id,
                    "lineage_id": existing_lineage.lineage_id,
                    "snapshot": restored_snap.to_dict(),
                    "resumed": True,
                }
        # A state that was never born from a snapshot is still the last state.
        nodes = len(getattr(getattr(sm_ref, "knowledge_graph", None), "nodes", None) or ())
        if nodes:
            return {"message": f"AEON riprende dallo stato attuale ({nodes} concetti)",
                    "snapshot_id": snap.snapshot_id, "resumed": True}
        raise HTTPException(status_code=400, detail="Nessuno stato precedente da riprendere")

    # Map category to maturity key for capability initialization
    from models.cognitive_bootstrap import MaturityLevel
    from models.cognitive_capability import SNAPSHOT_MATURITY_MAP
    level_map = {
        "empty": MaturityLevel.SEED,
        "early_cognition": MaturityLevel.SEED,
        "general": MaturityLevel.SCHOLAR,
        "academic": MaturityLevel.SCHOLAR,
        "research": MaturityLevel.PROFESSIONAL,
        "business": MaturityLevel.PROFESSIONAL,
        "science": MaturityLevel.PROFESSIONAL,
        "engineering": MaturityLevel.PROFESSIONAL,
        "medicine": MaturityLevel.EXPERT,
        "legal": MaturityLevel.PROFESSIONAL,
        "finance": MaturityLevel.PROFESSIONAL,
        "education": MaturityLevel.SCHOLAR,
        "enterprise": MaturityLevel.ENTERPRISE,
        "creative": MaturityLevel.SCHOLAR,
        "autonomous": MaturityLevel.EXPERT,
        "continuation": MaturityLevel.ENTERPRISE,
    }
    target = level_map.get(snap.category.value, MaturityLevel.SEED)

    # CCL: initialize capabilities FIRST, then bootstrap knowledge
    cat_val = snap.category.value
    cap_key = "empty"
    for group_name, members in BIRTH_CATEGORY_GROUPS.items():
        if cat_val in members:
            cap_key = SNAPSHOT_MATURITY_MAP.get(group_name, "empty")
            break
    capability.initialize(cap_key)
    bootstrap.bootstrap(target)

    # Create birth snapshot in lineage engine
    from models.cognitive_lineage import BirthConfig, SnapshotType
    st_map = {
        "empty": SnapshotType.EMPTY,
        "early_cognition": SnapshotType.FOUNDATION,
        "general": SnapshotType.FOUNDATION,
        "academic": SnapshotType.SCHOLAR,
        "research": SnapshotType.DOMAIN_EXPERT,
        "business": SnapshotType.DOMAIN_EXPERT,
        "science": SnapshotType.DOMAIN_EXPERT,
        "engineering": SnapshotType.DOMAIN_EXPERT,
        "medicine": SnapshotType.DOMAIN_EXPERT,
        "legal": SnapshotType.DOMAIN_EXPERT,
        "finance": SnapshotType.DOMAIN_EXPERT,
        "education": SnapshotType.SCHOLAR,
        "enterprise": SnapshotType.ENTERPRISE,
        "creative": SnapshotType.SCHOLAR,
        "autonomous": SnapshotType.DOMAIN_EXPERT,
        "continuation": SnapshotType.ENTERPRISE,
    }
    snap_type = st_map.get(snap.category.value, SnapshotType.EMPTY)

    config = BirthConfig(
        birth_type=snap_type,
        name=snap.name,
        description=snap.description[:200],
        domain_expertise=snap.domains[0] if snap.domains else None,
    )
    fitness_obj = bootstrap.compute_fitness()
    bsnap = lineage.create_birth_snapshot(
        birth_config=config,
        genome=bootstrap.genome,
        foundation=bootstrap.foundation_domains,
        fitness=fitness_obj,
    )

    # Override fitness with the library snapshot's values for the origin record
    bsnap.cognitive_fitness["knowledge"] = snap.knowledge_level
    bsnap.cognitive_fitness["understanding"] = snap.understanding_level
    bsnap.cognitive_fitness["overall"] = snap.cognitive_fitness

    # Store the library metadata
    bsnap.metadata["library_snapshot_id"] = snap.snapshot_id
    bsnap.metadata["library_name"] = snap.name
    bsnap.metadata["library_category"] = snap.category.value
    bsnap.metadata["cognitive_age"] = snap.cognitive_age

    lineage.record_learning_event(f"AEON born as {snap.name}")
    lineage.record_identity_change(f"Initial identity: {snap.name} ({snap.category.value})")

    # Register genesis event
    state_hash = compute_state_hash(bsnap.to_dict())
    event = _registry.register_loading(
        entry=snap,
        user_choice=req.user_choice or snap.name,
        initial_fitness=snap.cognitive_fitness,
        initial_hash=state_hash,
        lineage_id=lineage.lineage_id,
    )
    _registry.active_snapshot_id = bsnap.snapshot_id

    return {
        "message": f"AEON born as {snap.name}",
        "snapshot_id": bsnap.snapshot_id,
        "lineage_id": lineage.lineage_id,
        "snapshot": bsnap.to_dict(),
        "genesis_event": event.to_dict(),
        "library_entry": snap.to_dict(),
    }


@router.get("/events/genesis")
async def get_genesis_events(limit: int = 10):
    return {"events": [e.to_dict() for e in _registry.get_genesis_events(limit)]}


class CloneSnapshotRequest(BaseModel):
    snapshot_id: str
    name: str = ""
    description: str = ""


@router.post("/clone")
async def clone_snapshot(req: CloneSnapshotRequest):
    original = _library.get(req.snapshot_id)
    if not original:
        raise HTTPException(status_code=404, detail=f"Snapshot {req.snapshot_id} not found")

    import uuid

    from models.snapshot_library import SnapshotLibraryEntry
    cloned = SnapshotLibraryEntry(
        snapshot_id=f"snap_cloned_{str(uuid.uuid4())[:8]}",
        name=req.name or f"{original.name} (Clone)",
        description=req.description or original.description,
        version=original.version,
        category=original.category,
        cognitive_age=original.cognitive_age,
        parent_snapshot=original.snapshot_id,
        knowledge_level=original.knowledge_level,
        understanding_level=original.understanding_level,
        autonomy_level=original.autonomy_level,
        curiosity_level=original.curiosity_level,
        simulation_level=original.simulation_level,
        prediction_accuracy=original.prediction_accuracy,
        cognitive_fitness=original.cognitive_fitness,
        domains=list(original.domains),
        capabilities=list(original.capabilities),
        active_subsystems=list(original.active_subsystems),
    )
    return {"snapshot": cloned.to_dict(), "message": f"Cloned from {original.name}"}


@router.get("/compare/{a_id}/{b_id}")
async def compare_snapshots(a_id: str, b_id: str):
    result = _library.compare(a_id, b_id)
    if result is None:
        raise HTTPException(status_code=404, detail="One or both snapshots not found")
    return {"comparison": result}

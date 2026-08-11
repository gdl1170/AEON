from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from core.dcf.distributed_cognition_engine import DistributedCognitionEngine
from core.dcf.config import DCFConfig

log = logging.getLogger("aeon.api.dcf")

router = APIRouter(prefix="/dcf", tags=["dcf"])

# Wire-level listener: peers (NetworkManager._peer_url) POST to the bare
# ``/dcf/message`` path (no /api/v1 prefix), so the same endpoint is also
# exposed at the top level.
message_router = APIRouter(tags=["dcf"])

_engine: Optional[DistributedCognitionEngine] = None


def get_engine() -> DistributedCognitionEngine:
    if _engine is None:
        raise HTTPException(status_code=503, detail="DCF engine not initialized")
    return _engine


def init_dcf_engine(
    aeon_id: str,
    config: Optional[DCFConfig] = None,
    event_bus=None,
    knowledge_graph=None,
    memory=None,
    self_model=None,
    truth_engine=None,
    genome=None,
) -> DistributedCognitionEngine:
    global _engine
    cfg = config or DCFConfig.from_env()
    _engine = DistributedCognitionEngine(
        aeon_id=aeon_id,
        config=cfg,
        event_bus=event_bus,
        knowledge_graph=knowledge_graph,
        memory=memory,
        self_model=self_model,
        truth_engine=truth_engine,
        genome=genome,
    )
    return _engine


@router.get("/status")
async def get_status(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.get_network_status()


@router.get("/peers")
async def get_peers(
    status: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    if status == "online":
        return {"peers": engine.get_online_peers()}
    return {"peers": engine.get_peers()}


@router.post("/connect")
async def connect_peer(
    hostname: str,
    port: int = 9100,
    aeon_id: str = "",
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    result = await engine.connect_peer(hostname, port, aeon_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Connection failed"))
    return result


@router.post("/disconnect")
async def disconnect_peer(
    aeon_id: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    result = await engine.disconnect_peer(aeon_id)
    if not result.get("success"):
        raise HTTPException(status_code=404, detail=result.get("error", "Peer not found"))
    return result


@router.post("/share")
async def share_artifact(
    artifact: Dict[str, Any],
    target_peers: Optional[List[str]] = Body(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    return await engine.share_artifact(artifact, target_peers)


@router.post("/request")
async def request_knowledge(
    peer_id: str = Query(...),
    artifact_types: Optional[List[str]] = Query(None),
    domain: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    return await engine.request_knowledge(peer_id, artifact_types, domain)


@router.get("/trust")
async def get_trust(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"trust": engine.get_trust()}


@router.get("/artifacts")
async def get_artifacts(
    status: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    return {"artifacts": engine.get_artifacts(status)}


@router.get("/statistics")
async def get_statistics(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.get_statistics()


@router.get("/history")
async def get_history(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"events": engine.get_history()}


@router.post("/sync")
async def sync_peers(
    peer_ids: Optional[List[str]] = Body(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    return await engine.sync_peers(peer_ids)


@router.post("/discovery")
async def discover_peers(
    hostname: str,
    port: int = 9100,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    result = await engine.connect_peer(hostname, port)
    return result


@router.post("/peers/export")
async def export_peers(
    filepath: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    count = engine.export_peers(filepath)
    return {"success": True, "exported": count, "filepath": filepath}


@router.post("/peers/import")
async def import_peers(
    filepath: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    peers = engine.import_peers(filepath)
    return {"success": True, "imported": len(peers)}


@router.get("/config")
async def get_config(engine: DistributedCognitionEngine = Depends(get_engine)):
    from core.dcf.distributed_configuration import DistributedConfiguration
    dcf_config = DistributedConfiguration(engine._config)
    return dcf_config.get_config_panel()


@router.post("/config")
async def update_config(
    updates: Dict[str, Any],
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    from core.dcf.distributed_configuration import DistributedConfiguration
    dcf_config = DistributedConfiguration(engine._config)
    applied = dcf_config.update(updates)
    return {"success": True, "applied": applied}


@router.post("/config/profile")
async def set_profile(
    profile: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    from core.dcf.distributed_configuration import DistributedConfiguration
    dcf_config = DistributedConfiguration(engine._config)
    if dcf_config.set_profile(profile):
        return {"success": True, "profile": profile}
    raise HTTPException(
        status_code=400,
        detail=f"Invalid profile. Available: {dcf_config.get_available_profiles()}",
    )


@router.post("/message")
async def receive_message(
    payload: Dict[str, Any],
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    """Inbound DCF message listener.

    Peers POST their serialized ``DCMessage`` here (see
    ``NetworkManager.send_message``). This is the HTTP endpoint that makes
    the DCF network bidirectional: without it, heartbeat/discovery traffic
    from peers had nowhere to land and peers were always marked offline.
    """
    return await _dispatch_message(payload, engine)


@message_router.post("/dcf/message")
async def receive_message_wire(
    payload: Dict[str, Any],
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    """Top-level alias of ``POST /dcf/message`` (wire-level peer endpoint)."""
    return await _dispatch_message(payload, engine)


async def _dispatch_message(
    payload: Dict[str, Any],
    engine: DistributedCognitionEngine,
) -> Dict[str, Any]:
    from core.dcf.network_manager import DCMessage

    try:
        message = DCMessage.from_dict(payload)
    except Exception as exc:
        log.warning("Invalid DCF message payload: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid DCF message payload")
    reply = await asyncio.to_thread(engine._handle_network_message, message)
    if reply is None:
        return {}
    return reply.to_dict()


@router.post("/start")
async def start_engine(engine: DistributedCognitionEngine = Depends(get_engine)):
    await engine.start()
    return {"success": True, "status": "started"}


@router.post("/stop")
async def stop_engine(engine: DistributedCognitionEngine = Depends(get_engine)):
    await engine.stop()
    return {"success": True, "status": "stopped"}

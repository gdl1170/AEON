from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from api.routes.dcf import get_engine as _dcf_engine
from core.dcf.ccsf.models import AuditEventType
from core.dcf.distributed_cognition_engine import DistributedCognitionEngine

log = logging.getLogger("aeon.api.ccsf")

router = APIRouter(prefix="/dcf/ccsf", tags=["dcf", "ccsf"])


def get_engine(engine: DistributedCognitionEngine = Depends(_dcf_engine)):
    return engine


@router.get("/status")
async def get_ccsf_status(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.get_ccsf_status()


@router.get("/identity")
async def get_ccsf_identity(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.get_ccsf_identity()


@router.post("/identity/initialize")
async def init_ccsf_identity(
    aeon_id: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    identity = engine.ccsf.initialize_identity(aeon_id)
    return {"success": True, "identity": identity.to_secure_dict()}


@router.post("/identity/rotate")
async def rotate_keys(engine: DistributedCognitionEngine = Depends(get_engine)):
    identity = engine.ccsf.identity.rotate_keys()
    if not identity:
        raise HTTPException(status_code=400, detail="No identity to rotate")
    return {"success": True, "identity": identity.to_secure_dict()}


@router.get("/identity/certificates")
async def get_certificates(
    aeon_id: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    if aeon_id:
        certs = engine.ccsf.identity.get_peer_certificates(aeon_id)
    else:
        certs = engine.ccsf.identity.get_all_certificates()
    return {"certificates": [c.to_dict() for c in certs]}


@router.post("/identity/certificates/register")
async def register_certificate(
    aeon_id: str, public_key: str, certificate: str,
    issuer: str = "", expires_at: float = 0.0,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    cert = engine.ccsf.identity.register_peer_certificate(aeon_id, public_key, certificate, issuer, expires_at)
    return {"success": True, "certificate": cert.to_dict()}


@router.post("/identity/certificates/revoke")
async def revoke_certificate(
    fingerprint: str, reason: str = "",
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    ok = engine.ccsf.identity.revoke_certificate(fingerprint, reason)
    if not ok:
        raise HTTPException(status_code=404, detail="Certificate not found")
    return {"success": True, "fingerprint": fingerprint}


@router.get("/trust")
async def get_trust_scores(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"scores": engine.get_ccsf_trust_scores()}


@router.post("/trust/update")
async def update_trust(
    peer_id: str, delta: float, reason: str = "",
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    score = engine.ccsf.evaluate_trust(peer_id, delta, reason)
    return {"success": True, "peer_id": peer_id, "new_score": score}


@router.get("/trust/statistics")
async def get_trust_stats(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.ccsf.trust.get_statistics()


@router.get("/sandbox")
async def get_sandbox(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"entries": engine.get_ccsf_sandbox()}


@router.post("/sandbox")
async def sandbox_peer(
    aeon_id: str, reason: str = "",
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    entry = engine.ccsf.sandbox_peer(aeon_id, reason=reason)
    return {"success": True, "entry": entry.to_dict()}


@router.post("/sandbox/release")
async def release_peer(
    aeon_id: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    ok = engine.ccsf.sandbox.release_peer(aeon_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Peer not found in sandbox")
    return {"success": True}


@router.post("/sandbox/validate")
async def validate_peer(
    aeon_id: str, validator_id: str,
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    status, msg = engine.ccsf.sandbox.validate_peer(aeon_id, validator_id)
    return {"success": True, "status": str(status.value) if hasattr(status, "value") else str(status), "message": msg}


@router.get("/threats")
async def get_threats(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"threats": engine.get_ccsf_threats()}


@router.post("/threats/resolve")
async def resolve_threat(
    event_id: str, resolution: str = "",
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    ok = engine.ccsf.threat_detector.resolve_threat(event_id, resolution)
    if not ok:
        raise HTTPException(status_code=404, detail="Threat not found")
    return {"success": True}


@router.get("/threats/indicators")
async def get_indicators(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"indicators": [i.to_dict() for i in engine.ccsf.threat_detector.get_indicators()]}


@router.get("/ids")
async def get_ids_events(engine: DistributedCognitionEngine = Depends(get_engine)):
    return {"events": engine.get_ccsf_ids_events()}


@router.get("/ids/statistics")
async def get_ids_stats(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.ccsf.ids.get_statistics()


@router.get("/audit")
async def get_audit(
    limit: int = Query(50, ge=1, le=500),
    event_type: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    et = None
    if event_type:
        try:
            et = AuditEventType(event_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid event_type: {event_type}")
    entries = engine.ccsf.audit.query(event_type=et, source=source, severity=severity, limit=limit)
    return {"entries": [e.to_dict() for e in entries], "count": len(entries)}


@router.get("/audit/recent")
async def get_audit_recent(
    limit: int = Query(50, ge=1, le=500),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    return {"entries": [e.to_dict() for e in engine.get_ccsf_audit(limit)]}


@router.get("/policy")
async def get_policies(
    domain: Optional[str] = Query(None),
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    if domain:
        return {"policy": engine.ccsf.policy.get_policy(domain)}
    return {"policies": engine.ccsf.policy.get_all_policies()}


@router.post("/policy")
async def update_policy(
    domain: str, rules: Dict[str, Any],
    engine: DistributedCognitionEngine = Depends(get_engine),
):
    ok = engine.ccsf.policy.update_policy(domain, rules)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Domain {domain} not found")
    return {"success": True}


@router.get("/statistics")
async def get_ccsf_statistics(engine: DistributedCognitionEngine = Depends(get_engine)):
    return engine.get_ccsf_status()


@router.post("/save")
async def save_ccsf_state(engine: DistributedCognitionEngine = Depends(get_engine)):
    engine.ccsf.save_state()
    return {"success": True}


@router.post("/load")
async def load_ccsf_state(engine: DistributedCognitionEngine = Depends(get_engine)):
    engine.ccsf.load_state()
    return {"success": True}

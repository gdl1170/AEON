from __future__ import annotations

import logging
import os
import tempfile
from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from core.auth import require_poweruser
from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.engine import AEMLEngine

log = logging.getLogger("aeon.api.aeml")

router = APIRouter(prefix="/dcf/aeml", tags=["dcf", "aeml"])

_engine: Optional[AEMLEngine] = None


def get_engine() -> AEMLEngine:
    global _engine
    if _engine is None:
        _engine = AEMLEngine(AEMLConfig.from_env())
    return _engine


@router.get("/status")
async def get_full_status(engine: AEMLEngine = Depends(get_engine)):
    return engine.get_full_status()


@router.get("/evolution/status")
async def get_evolution_status(engine: AEMLEngine = Depends(get_engine)):
    return engine.get_evolution_status()


@router.get("/evolution/certificate")
async def get_evolution_certificate(engine: AEMLEngine = Depends(get_engine)):
    cert = engine.generate_certificate()
    return {"certificate": cert}


@router.post("/export/create")
async def create_export(
    request: Request,
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    user = _user.get("sub", "poweruser")
    aeon_id = body.get("aeon_id")
    result = engine.create_export(user=user, aeon_id=aeon_id)
    if result is None:
        raise HTTPException(status_code=400, detail="Export not available — AERI below threshold or parameters too low")
    return {"success": True, "export": result}


@router.get("/export/list")
async def list_exports(engine: AEMLEngine = Depends(get_engine)):
    return {"exports": engine.list_exports(), "total": len(engine.list_exports())}


@router.get("/export/read")
async def read_export(
    export_id: str = Query(..., description="Export ID"),
    engine: AEMLEngine = Depends(get_engine),
):
    result = engine.read_export(export_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Export not found")
    return {"export": result}


@router.get("/export/download")
async def download_export(
    export_id: str = Query(..., description="Export ID"),
    engine: AEMLEngine = Depends(get_engine),
):
    data = engine.read_export_data(export_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Export file not found")
    export = engine.read_export(export_id)
    filename = export.get("filename", "export.aeon") if export else "export.aeon"
    return Response(content=data, media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.delete("/export/delete")
async def delete_export(
    export_id: str = Query(..., description="Export ID"),
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    user = _user.get("sub", "poweruser")
    result = engine.delete_export(export_id, user=user)
    if not result:
        raise HTTPException(status_code=404, detail="Export not found")
    return {"success": True, "message": "Export deleted"}


@router.post("/export/verify")
async def verify_export(
    export_id: str = Query(..., description="Export ID"),
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    return engine.verify_export(export_id)


@router.post("/export/duplicate")
async def duplicate_export(
    export_id: str = Query(..., description="Export ID"),
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    result = engine.duplicate_export(export_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Export not found")
    return {"success": True, "export": result}


@router.get("/export/history")
async def get_export_history(engine: AEMLEngine = Depends(get_engine)):
    return {"history": engine.get_export_history()}


@router.post("/import/validate")
async def validate_import(
    file: UploadFile = File(...),
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".aeon")
    try:
        content = await file.read()
        tmp.write(content)
        tmp.close()
        result = engine.validate_import(tmp.name)
        return result
    finally:
        os.unlink(tmp.name)


@router.post("/import/load")
async def import_aeon(
    file: UploadFile = File(...),
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    user = _user.get("sub", "poweruser")
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".aeon")
    try:
        content = await file.read()
        tmp.write(content)
        tmp.close()
        result = engine.import_aeon(tmp.name, user=user)
        if result is None:
            raise HTTPException(status_code=400, detail="Import failed — invalid or corrupted .aeon file")
        return {"success": True, "import": result}
    finally:
        os.unlink(tmp.name)


@router.post("/parameters/update")
async def update_parameters(
    params: Dict[str, float],
    _user: dict = Depends(require_poweruser),
    engine: AEMLEngine = Depends(get_engine),
):
    return {"status": engine.update_parameters(params)}


@router.get("/vault")
async def get_vault(engine: AEMLEngine = Depends(get_engine)):
    return {
        "entries": engine.get_vault_entries(),
        "stats": engine.get_vault_stats(),
    }


@router.get("/audit")
async def get_audit_log(
    limit: int = Query(50, ge=1, le=500),
    engine: AEMLEngine = Depends(get_engine),
):
    return {"entries": engine.get_audit_log(limit=limit)}




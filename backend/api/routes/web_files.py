from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from api.routes import _shared as _routes_shared
from api.routes._shared import (
    _sm,
    autonomy,
    budget,
    concept_emergence,
    concept_formation,
    curiosity_engine,
    document_provenance,
    engine,
    evaluator,
    exploration,
    file_parser,
    goal_manager,
    grammar_engine,
    identity,
    knowledge_graph,
    language_acquisition,
    memory,
    meta_cognition,
    motivation,
    ontology,
    progression,
    reasoning,
    scanner,
    self_model,
    simulation,
    world_model,
)
from core.file_import_integration import (
    process_file_through_concept_learning,
    process_file_through_pipeline,
)
from core.file_knowledge_router import FileKnowledgeRouter
from core.security import validate_file_upload
from core.web_scanner import COUNTRIES, SCAN_INTERVALS

log = logging.getLogger("aeon")
router = APIRouter()


def _persist():
    _sm.persist()


def _is_binary(text: str) -> bool:
    if not text:
        return True
    control_chars = 0
    for c in text:
        o = ord(c)
        if o < 9 or (13 < o < 32):
            control_chars += 1
    return control_chars / max(len(text), 1) > 0.10


def _store_web_knowledge(content: str, embedding: np.ndarray, confidence: float, source: str):
    if _is_binary(content):
        return
    from core.web_ingestion import store_web_knowledge
    store_web_knowledge(content, embedding, confidence, source)


scanner.set_store_callback(_store_web_knowledge)


def _feed_file_to_memory(content: str, filename: str, embed_fn,
                         file_info: Optional[Any] = None) -> Dict:
    if file_info and file_info.chunks:
        chunks = file_info.chunks
    else:
        chunks = [content[i:i+2000] for i in range(0, len(content), 2000)]
    # ── FASE 5.11: flag-protected routing. OFF → identical legacy behaviour;
    # ON → document chunks go to ephemeral/candidates only (never directly to
    # consolidated) and flow through CandidateStore → ValidationPipeline → KAE.
    router = FileKnowledgeRouter()
    created = 0
    chunk_embeddings = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk or _is_binary(chunk):
            chunk_embeddings.append(None)
            continue
        chunk_emb = embed_fn(chunk)
        chunk_embeddings.append(chunk_emb)
        router.store_chunk(
            chunk=chunk,
            embedding=chunk_emb,
            memory=memory,
            filename=filename,
        )
        created += 1

    try:
        pipeline_result = process_file_through_pipeline(
            text=content,
            filename=filename,
            engine=engine,
            memory=memory,
            ontology_engine=ontology,
            knowledge_graph=knowledge_graph,
            concept_formation=concept_formation,
            language_acquisition=language_acquisition,
            embed_fn=embed_fn,
        )
    except Exception as exc:
        log.warning("Pipeline failed for '%s': %s — falling back to base processing", filename, exc)
        pipeline_result = {
            "success": False, "error": str(exc), "new_concepts": 0, "new_relations": 0,
            "total_events": 0, "coherence": 1.0, "contradictions": 0, "deductions": 0,
            "concepts_onto_added": 0, "kg_nodes": 0, "kg_edges": 0, "concepts_formed": 0,
            "error_value": 0.2, "doubt_value": 0.2,
        }

    try:
        cle_result = process_file_through_concept_learning(
            text=content,
            filename=filename,
            concept_formation=concept_formation,
            ontology_engine=ontology,
            grammar_engine=grammar_engine,
            concept_emergence=concept_emergence,
            knowledge_graph=knowledge_graph,
            memory=memory,
            embed_fn=embed_fn,
            acquisition=_sm.acquisition,
        )
        pipeline_result["concept_learning"] = cle_result
    except Exception as exc:
        log.warning("ConceptLearningEngine pipeline failed: %s", exc)
        pipeline_result["concept_learning"] = {"success": False, "error": str(exc)}

    if file_info is not None:
        file_info.set_pipeline_result(pipeline_result)

    for i, chunk in enumerate(chunks):
        chunk_emb = chunk_embeddings[i]
        if chunk_emb is None:
            continue
        engine.learn_from_experience(
            chunk_emb,
            error=pipeline_result.get("error_value", 0.2),
            doubt=pipeline_result.get("doubt_value", 0.2),
        )

    # ── Cognitive state pipeline (provenance + candidates, spec §4) ──
    # Ogni documento caricato registra la propria provenienza e sottopone le
    # relazioni estratte come candidati in attesa di validazione: i file
    # diventano visibili nel ciclo cognitivo (knowledge explanation).
    knowledge_pipeline = router.run_knowledge_pipeline(
        content=content,
        filename=filename,
        provenance_registry=document_provenance,
        acquisition=getattr(_sm, "acquisition", None),
    )

    return {
        "memory_items_count": created,
        "knowledge_pipeline": knowledge_pipeline,
        **pipeline_result,
    }


# ── Web endpoints ──

class WebScanRequest(BaseModel):
    query: str = ""
    country: str = "IT"
    max_results: int = 5
    use_custom_urls: bool = False


class WebScanScheduleRequest(BaseModel):
    interval: str = "every_1h"
    countries: List[str] = ["IT"]
    use_custom_urls: bool = False


class WebSourcesRequest(BaseModel):
    urls: List[str]


@router.post("/web/scan")
async def web_scan(request: WebScanRequest):
    query = request.query if request.query else "news"
    country = request.country if request.country in COUNTRIES else "IT"
    result = await scanner.scan(
        query=query, country=country,
        max_results=request.max_results,
        use_custom_urls=request.use_custom_urls,
    )
    _persist()
    return {
        "scan_id": result.id,
        "query": result.query,
        "country": result.country,
        "sources": result.sources,
        "articles": result.articles,
        "confidence": round(float(result.confidence), 3),
        "error": round(float(result.error), 3),
        "memory_items_created": result.memory_items_created,
        "duration_ms": round(result.duration_ms, 1),
        "timestamp": result.timestamp,
    }


@router.post("/web/schedule")
async def web_schedule(request: WebScanScheduleRequest):
    if request.interval not in SCAN_INTERVALS:
        raise HTTPException(status_code=400, detail=f"Invalid interval. Options: {list(SCAN_INTERVALS.keys())}")
    valid_countries = [c for c in request.countries if c in COUNTRIES]
    if not valid_countries:
        valid_countries = ["IT"]
    scanner.configure_schedule(request.interval, valid_countries, request.use_custom_urls)
    # A scheduled scan is dead without the perception loop: ensure the loop
    # is running whenever a schedule is activated.
    _pm = _routes_shared.perception
    if _pm is not None and not _pm.is_running():
        try:
            await _pm.start()
        except Exception:
            log.exception("Failed to start perception loop after schedule")
    _persist()
    return {
        "status": "scheduled" if scanner.schedule and scanner.schedule.active else "manual_only",
        "interval": request.interval,
        "interval_seconds": SCAN_INTERVALS[request.interval],
        "countries": valid_countries,
        "use_custom_urls": request.use_custom_urls,
        "schedule": {
            "active": scanner.schedule.active if scanner.schedule else False,
            "interval_seconds": SCAN_INTERVALS[request.interval],
            "countries": valid_countries,
            "total_scans": scanner.schedule.total_scans if scanner.schedule else 0,
        } if scanner.schedule else None,
    }


@router.get("/web/status")
async def web_status():
    return scanner.get_status()


@router.get("/web/history")
async def web_history():
    return {"scans": scanner.get_scan_history(), "total": len(scanner.scan_history)}


@router.post("/web/stop")
async def web_stop():
    scanner.stop_schedule()
    return {"status": "stopped"}


@router.post("/web/perception/start")
async def web_perception_start():
    """Start the perception (web scanner) background loop explicitly."""
    perception = _routes_shared.perception
    if perception is None:
        raise HTTPException(status_code=503, detail="Perception manager not available")
    await perception.start()
    return {"status": "running", "state": perception.status()}


@router.post("/web/perception/stop")
async def web_perception_stop():
    """Stop the perception background loop and deactivate the schedule."""
    perception = _routes_shared.perception
    if perception is None:
        raise HTTPException(status_code=503, detail="Perception manager not available")
    await perception.stop()
    return {"status": "stopped", "state": perception.status()}


@router.get("/web/perception/status")
async def web_perception_status():
    perception = _routes_shared.perception
    if perception is None:
        raise HTTPException(status_code=503, detail="Perception manager not available")
    return perception.status()


@router.get("/web/countries")
async def web_countries():
    return {"countries": {k: {"name": v["name"], "lang": v["lang"]} for k, v in COUNTRIES.items()},
            "intervals": SCAN_INTERVALS}


@router.post("/web/sources")
async def web_add_sources(request: WebSourcesRequest):
    if not request.urls:
        raise HTTPException(status_code=400, detail="No URLs provided")
    valid_urls = [u for u in request.urls if scanner._validate_url(u)]
    if not valid_urls:
        raise HTTPException(status_code=400, detail="No valid URLs provided (private IPs and invalid schemes blocked)")
    added = scanner.add_urls(valid_urls)
    _persist()
    return {"status": "ok", "added": added, "total": len(scanner.custom_urls), "urls": scanner.custom_urls}


@router.get("/web/sources")
async def web_list_sources():
    return {"urls": scanner.custom_urls, "count": len(scanner.custom_urls)}


@router.delete("/web/sources")
async def web_remove_source(url: str = Query(...)):
    if not url:
        raise HTTPException(status_code=400, detail="URL parameter required")
    removed = scanner.remove_url(url)
    if not removed:
        raise HTTPException(status_code=404, detail="URL not found")
    _persist()
    return {"status": "removed", "url": url, "total": len(scanner.custom_urls)}


# ── Work directory endpoints ──

class WorkDirRequest(BaseModel):
    path: str

@router.get("/files/work-dir")
def get_work_dir():
    return {"path": file_parser.get_work_dir()}

@router.post("/files/work-dir")
def set_work_dir(req: WorkDirRequest):
    if not req.path or not req.path.strip():
        raise HTTPException(status_code=400, detail="Path cannot be empty")
    path = req.path.strip()
    if not os.path.isabs(path):
        raise HTTPException(status_code=400, detail="Path must be absolute")
    try:
        normalized = file_parser.set_work_dir(path)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    _persist()
    return {"status": "ok", "path": normalized}


# ── Files endpoints ──

@router.post("/files/upload")
async def upload_file(file: UploadFile = File(...), save_to_disk: bool = Query(True)):
    from core.security import MAX_UPLOAD_SIZE
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename")
    if file.size is not None and file.size > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"File too large: {file.size} bytes (max {MAX_UPLOAD_SIZE} bytes)",
        )
    data = await file.read()
    err = validate_file_upload(file.filename, len(data))
    if err:
        raise HTTPException(status_code=400, detail=err)
    try:
        info = await asyncio.to_thread(
            file_parser.save_and_parse, data, file.filename, save_to_disk
        )
    except FileExistsError:
        existing_id = file_parser.find_by_name(file.filename)
        return {
            "status": "duplicate",
            "file_id": existing_id,
            "name": file.filename,
            "message": f"File '{file.filename}' already exists",
        }
    try:
        feed_result = await asyncio.to_thread(
            _feed_file_to_memory, info.content, info.original_name, engine.embed_text, file_info=info
        )
    except Exception as exc:
        log.warning("Feed to memory failed for '%s': %s — cleaning up file", file.filename, exc)
        file_parser.remove_file(info.id)
        raise HTTPException(status_code=500, detail=f"File processing failed: {exc}")
    _sm.mark_dirty()
    _persist()
    return {
        "status": "ok",
        "file_id": info.id,
        "name": info.original_name,
        "ext": info.ext,
        "size": info.size,
        "size_formatted": file_parser._format_size(info.size),
        "chunks": len(info.chunks),
        "char_count": len(info.content),
        "memory_items_created": feed_result["memory_items_count"],
        "semantic": info.semantic_report or {},
        "pipeline": {
            "success": feed_result["success"],
            "new_concepts": feed_result["new_concepts"],
            "new_relations": feed_result["new_relations"],
            "total_events": feed_result["total_events"],
            "coherence": feed_result["coherence"],
            "contradictions": feed_result["contradictions"],
            "deductions": feed_result["deductions"],
            "concepts_onto_added": feed_result.get("concepts_onto_added", 0),
            "kg_nodes": feed_result.get("kg_nodes", 0),
            "kg_edges": feed_result.get("kg_edges", 0),
            "concepts_formed": feed_result.get("concepts_formed", 0),
        },
        "concept_learning": feed_result.get("concept_learning", {}),
        "knowledge_pipeline": feed_result.get("knowledge_pipeline", {}),
    }


@router.post("/files/upload-batch")
async def upload_files(files: List[UploadFile] = File(...), save_to_disk: bool = Query(True)):
    from core.security import MAX_UPLOAD_SIZE
    results = []
    errors = []
    duplicates = []
    for file in files:
        if not file.filename:
            continue
        if file.size is not None and file.size > MAX_UPLOAD_SIZE:
            errors.append({
                "name": file.filename,
                "error": f"File too large: {file.size} bytes (max {MAX_UPLOAD_SIZE} bytes)",
            })
            continue
        data = await file.read()
        err = validate_file_upload(file.filename, len(data))
        if err:
            errors.append({"name": file.filename, "error": err})
            continue
        try:
            info = await asyncio.to_thread(file_parser.save_and_parse, data, file.filename, save_to_disk)
        except FileExistsError:
            existing_id = file_parser.find_by_name(file.filename)
            duplicates.append({"name": file.filename, "file_id": existing_id})
            continue
        except Exception as exc:
            log.warning("save_and_parse failed for '%s': %s", file.filename, exc)
            errors.append({"name": file.filename, "error": f"Save failed: {exc}"})
            continue
        try:
            feed_result = await asyncio.to_thread(
                _feed_file_to_memory, info.content, info.original_name, engine.embed_text, info
            )
        except Exception as exc:
            log.warning("Feed to memory failed for '%s': %s — cleaning up file", file.filename, exc)
            await asyncio.to_thread(file_parser.remove_file, info.id)
            errors.append({"name": file.filename, "error": f"Processing failed: {exc}"})
            continue
        results.append({
            "status": "ok",
            "file_id": info.id,
            "name": info.original_name,
            "ext": info.ext,
            "size": info.size,
            "size_formatted": file_parser._format_size(info.size),
            "chunks": len(info.chunks),
            "char_count": len(info.content),
            "memory_items_created": feed_result["memory_items_count"],
            "pipeline": {
                "success": feed_result["success"],
                "new_concepts": feed_result["new_concepts"],
                "new_relations": feed_result["new_relations"],
                "total_events": feed_result["total_events"],
                "coherence": feed_result["coherence"],
                "contradictions": feed_result["contradictions"],
                "deductions": feed_result["deductions"],
                "concepts_onto_added": feed_result.get("concepts_onto_added", 0),
                "kg_nodes": feed_result.get("kg_nodes", 0),
                "kg_edges": feed_result.get("kg_edges", 0),
                "concepts_formed": feed_result.get("concepts_formed", 0),
            },
            "knowledge_pipeline": feed_result.get("knowledge_pipeline", {}),
        })
    _sm.mark_dirty()
    await asyncio.to_thread(_persist)
    return {"files": results, "errors": errors, "total": len(results), "duplicates": duplicates}


@router.get("/files/sources/stats")
async def external_sources_stats():
    scan_history = scanner.get_scan_history()
    total_articles = sum(s.get("article_count", 0) for s in scan_history)
    total_scan_memory = sum(s.get("memory_items", 0) for s in scan_history)
    total_scans = len(scan_history)

    files = file_parser.list_files() if hasattr(file_parser, "list_files") else []
    total_files = len(files)
    total_file_chunks = sum(f.get("chunks", 0) for f in files)

    return {
        "web_scans": {
            "total_scans": total_scans,
            "total_articles": total_articles,
            "total_memory_items": total_scan_memory,
        },
        "files": {
            "total_files": total_files,
            "total_chunks": total_file_chunks,
        },
        "total_sources": total_scans + total_files,
        "total_knowledge_items": total_scan_memory + total_file_chunks,
    }


@router.get("/files")
async def list_files():
    return {"files": file_parser.list_files(), "total": len(file_parser.files)}


@router.get("/files/{file_id}")
async def get_file_detail(file_id: str):
    info = file_parser.get_file(file_id)
    if not info:
        raise HTTPException(status_code=404, detail="File not found")
    return {
        "id": info.id,
        "name": info.original_name,
        "ext": info.ext,
        "size": info.size,
        "size_formatted": file_parser._format_size(info.size),
        "chunks": len(info.chunks),
        "char_count": len(info.content),
        "timestamp": info.timestamp,
        "pipeline": info.pipeline_result or {},
    }


@router.delete("/files/{file_id}")
async def delete_file(file_id: str):
    removed = await asyncio.to_thread(file_parser.remove_file, file_id)
    if not removed:
        raise HTTPException(status_code=404, detail="File not found")
    _sm.mark_dirty()
    _persist()
    return {"status": "removed", "file_id": file_id}

"""Health checks for AEON components.

Every check returns a component dict whose first key is a status in
``healthy`` / ``degraded`` / ``failed``, followed by component-specific
details. ``collect()`` assembles the per-component map served by ``/health``
(added as the ``components`` field, keeping the pre-existing top-level
fields unchanged for API compatibility).
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict

log = logging.getLogger("aeon.health")

HEALTHY = "healthy"
DEGRADED = "degraded"
FAILED = "failed"
VALID_STATUSES = {HEALTHY, DEGRADED, FAILED}

# A saved state older than this many seconds means saves have stalled.
_SAVE_STALE_SECONDS = 120.0


def _failed(exc: Exception) -> Dict[str, Any]:
    return {"status": FAILED, "detail": f"{type(exc).__name__}: {exc}"}


def cognitive_runtime_status(state: Any) -> Dict[str, Any]:
    """CognitiveRuntime health: running + alive = healthy, stopped = failed."""
    try:
        runtime = getattr(state, "runtime", None)
        if runtime is None:
            return {"status": FAILED, "detail": "runtime not initialized"}
        running = bool(getattr(runtime, "_running", False))
        cycle_state = getattr(runtime, "state", None)
        alive = bool(getattr(cycle_state, "alive", False)) if cycle_state is not None else False
        if running and alive:
            status = HEALTHY
        elif running:
            status = DEGRADED
        else:
            status = FAILED
        return {
            "status": status,
            "running": running,
            "alive": alive,
            "phase": str(getattr(runtime, "phase", "unknown")),
            "cycle_count": int(getattr(cycle_state, "cycle_count", 0)) if cycle_state else 0,
            "uptime_seconds": (
                round(float(getattr(cycle_state, "uptime_seconds", 0.0) or 0.0), 1) if cycle_state else 0.0
            ),
            "pending_messages": int(getattr(cycle_state, "pending_messages", 0)) if cycle_state else 0,
        }
    except Exception as exc:
        return _failed(exc)


def knowledge_graph_status(state: Any) -> Dict[str, Any]:
    """Knowledge graph health: write-guard violations degrade the graph."""
    try:
        kg = getattr(state, "knowledge_graph", None)
        if kg is None:
            return {"status": FAILED, "detail": "knowledge graph not initialized"}
        nodes = getattr(kg, "nodes", None) or {}
        edges = getattr(kg, "edges", None) or []
        guard_violations = getattr(kg, "_guard_violations", None) or []
        return {
            "status": HEALTHY if not guard_violations else DEGRADED,
            "nodes": len(nodes),
            "edges": len(edges),
            "guard_violations": len(guard_violations),
        }
    except Exception as exc:
        return _failed(exc)


def crypto_signing_status() -> Dict[str, Any]:
    """Crypto signing health, derived from crypto_health_check()."""
    try:
        from core.dcf.aeml.certificate import crypto_health_check
        check = crypto_health_check()
        ok = check.get("status") == "ok" and check.get("sign_roundtrip")
        pynacl_available = bool(check.get("pynacl_available"))
        if ok:
            status = HEALTHY
        elif pynacl_available:
            status = DEGRADED
        else:
            status = FAILED
        return {
            "status": status,
            "algorithm": check.get("algorithm", "unknown"),
            "pynacl_available": pynacl_available,
            "sign_roundtrip": bool(check.get("sign_roundtrip")),
            "error": check.get("error", ""),
        }
    except Exception as exc:
        return _failed(exc)


def perception_status(perception: Any = None) -> Dict[str, Any]:
    """Perception health: idle-by-design is healthy; autostart wanted but not
    running degrades; a broken manager fails."""
    try:
        if perception is None:
            return {"status": DEGRADED, "detail": "perception manager not available", "running": False}
        status = perception.status()
        running = bool(status.get("running", False))
        autostart = bool(status.get("autostart", False))
        if autostart and not running:
            comp_status = DEGRADED
        else:
            comp_status = HEALTHY
        return {
            "status": comp_status,
            "running": running,
            "autostart": autostart,
            "schedule_active": bool(status.get("schedule_active", False)),
            "total_scans": int(status.get("total_scans", 0) or 0),
        }
    except Exception as exc:
        return _failed(exc)


def persistence_status(state: Any) -> Dict[str, Any]:
    """Persistence health: state file must exist, be non-empty and fresh."""
    try:
        from core.persistence import SAVE_PATH
        exists = os.path.exists(SAVE_PATH)
        size = os.path.getsize(SAVE_PATH) if exists else 0
        mtime = os.path.getmtime(SAVE_PATH) if exists else 0.0
        last_save = float(getattr(state, "_last_save_time", 0.0) or 0.0)
        dirty = int(getattr(state, "_dirty", 0) or 0)
        last_activity = max(last_save, mtime)
        age = max(0.0, time.time() - last_activity)
        if (exists and size == 0) or getattr(state, "load_incomplete", False):
            status = FAILED
        elif not exists or age > _SAVE_STALE_SECONDS:
            status = DEGRADED
        else:
            status = HEALTHY
        return {
            "status": status,
            "path": str(SAVE_PATH),
            "exists": exists,
            "size_bytes": size,
            "last_save_age_seconds": round(age, 1),
            "dirty": dirty,
        }
    except Exception as exc:
        return _failed(exc)


def encoder_status(state: Any) -> Dict[str, Any]:
    """Whether the encoder can read the neurons (see dimension_status)."""
    try:
        status = state.engine.dimension_status()
        return {"status": "healthy" if status["coherent"] else "degraded", **status}
    except Exception as exc:
        return _failed(exc)


def collect(state: Any, perception: Any = None) -> Dict[str, Dict[str, Any]]:
    """Assemble the /health ``components`` map (additive, compatible)."""
    return {
        "cognitive_runtime": cognitive_runtime_status(state),
        "knowledge_graph": knowledge_graph_status(state),
        "crypto_signing": crypto_signing_status(),
        "perception": perception_status(perception),
        "persistence": persistence_status(state),
        "encoder": encoder_status(state),
    }

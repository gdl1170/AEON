import asyncio
import logging
import os
import time
from collections import OrderedDict, defaultdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from api.routes import router
from core.auth import AUTH_COOKIE_NAME, decode_token
from core.dcf.aeml.certificate import crypto_health_check
from core.error_handling import make_error, metrics_collector
from core.perception import PerceptionManager
from core.rate_limit_store import RateLimitStore
from core.security import (
    AEON_ENV,
    ALLOWED_ORIGINS,
    IS_PRODUCTION,
    RESET_RATE_LIMIT,
    RESET_RATE_WINDOW,
    is_auth_required,
    verify_api_key,
)
from core.state_manager import get_state, setup_logging

setup_logging()
log = logging.getLogger("aeon")

gs = get_state()

# Perception lifecycle owner (inert until start(); boot is independent from
# external acquisition unless AEON_PERCEPTION_AUTOSTART=true).
perception = PerceptionManager(
    scanner_provider=lambda: gs.scanner,
    event_bus=gs.event_bus,
    observatory=gs.observatory,
)
# Expose the manager to the API routes so /web/schedule can start the scan
# loop on demand (the manager is boot-idle by design).
from api.routes import _shared as _routes_shared

_routes_shared.perception = perception

RATE_LIMIT = 60
RATE_WINDOW = 60.0
_rate_hits: dict = defaultdict(list)
# Reset hits survive restarts and are shared across workers (SQLite-backed).
reset_store = RateLimitStore()

# ── Response cache for GET requests ──
_response_cache: OrderedDict = OrderedDict()
_RESPONSE_CACHE_TTL = 2.0
_RESPONSE_CACHE_MAX = 100


def _cache_key(request: Request) -> str:
    """Cache key = path + canonical query string.

    GET endpoints are cached per-path by default; including the normalized
    query string prevents different parameter sets from receiving stale
    responses for a different URL (e.g. ``/peers?status=online``)."""
    path = request.url.path
    q = request.url.query
    if not q:
        return path
    parts = sorted(q.split("&"))
    return path + "?" + "&".join(parts)


async def response_cache_middleware(request: Request, call_next):
    if request.method == "GET":
        key = _cache_key(request)
        cached = _response_cache.get(key)
        if cached and (time.time() - cached["time"]) < _RESPONSE_CACHE_TTL:
            metrics_collector.record_cache(True)
            return JSONResponse(content=cached["data"])
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200 and not isinstance(
        response, StreamingResponse
    ):
        try:
            body = await response.json()
            _response_cache[_cache_key(request)] = {"data": body, "time": time.time()}
            if len(_response_cache) > _RESPONSE_CACHE_MAX:
                _response_cache.popitem(last=False)
        except Exception:
            pass
    return response


async def timing_middleware(request: Request, call_next):
    t0 = time.time()
    response = await call_next(request)
    metrics_collector.record_request(
        path=request.url.path,
        method=request.method,
        status=response.status_code,
        duration_ms=(time.time() - t0) * 1000,
    )
    origin = request.headers.get("origin", "")
    if origin and origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
    elif not origin:
        response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Credentials"] = "true"
    return response


async def rate_limit_middleware(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/"):
        now = time.time()
        ip = request.client.host if request.client else "unknown"

        if request.url.path.endswith("/reset"):
            if not reset_store.check_and_record(ip, RESET_RATE_WINDOW, RESET_RATE_LIMIT):
                log.warning("Reset rate limit hit for %s", ip)
                metrics_collector.record_reset()
                return JSONResponse(status_code=429, content=make_error(
                    "rate_limit", "Reset limited to 3 per 5 minutes", component="main"
                ).to_dict())

        hits = _rate_hits[ip]
        cutoff = now - RATE_WINDOW
        while hits and hits[0] < cutoff:
            hits.pop(0)
        if len(hits) >= RATE_LIMIT:
            return JSONResponse(status_code=429, content=make_error(
                "rate_limit", "Too many requests", component="main"
            ).to_dict())
        hits.append(now)
    return await call_next(request)


NO_AUTH_PATHS = {
    "/health",
    "/metrics",
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/stream/cognitive",
    "/api/v1/stream/state",
    "/api/v1/stream/statistics",
    "/api/v1/accf/statistics",
}

POWERUSER_ONLY_PATHS = {
    "/api/v1/reset",
    "/api/v1/web/scan",
    "/api/v1/web/schedule",
    "/api/v1/web/stop",
    "/api/v1/web/perception/start",
    "/api/v1/web/perception/stop",
    "/api/v1/web/sources",
    "/api/v1/stream/inject",
    "/api/v1/dcf/start",
    "/api/v1/dcf/stop",
    "/api/v1/dcf/connect",
    "/api/v1/dcf/disconnect",
    "/api/v1/dcf/sync",
    "/api/v1/dcf/discovery",
}

POWERUSER_PREFIXES = (
    "/api/v1/snapshots/delete/",
    "/api/v1/dcf/ccsf/",
    "/api/v1/dcf/aeml/",
    "/api/v1/accf/thinking/create-note",
    "/api/v1/accf/telling/publish",
)


async def auth_middleware(request: Request, call_next):
    if request.method == "OPTIONS":
        origin = request.headers.get("origin", "")
        if origin and origin in ALLOWED_ORIGINS:
            allow_origin = origin
        elif not origin:
            allow_origin = "*"
        else:
            allow_origin = ALLOWED_ORIGINS[0] if ALLOWED_ORIGINS else "*"
        return Response(status_code=204, content=b"", headers={
            "Access-Control-Allow-Origin": allow_origin,
            "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, PATCH, OPTIONS",
            "Access-Control-Allow-Headers": "*",
            "Access-Control-Allow-Credentials": "true",
            "Access-Control-Max-Age": "600",
        })
    path = request.url.path
    if path in NO_AUTH_PATHS:
        return await call_next(request)

    auth_header = request.headers.get("Authorization", "")
    user_info = None

    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        payload = decode_token(token)
        if payload:
            user_info = {"username": payload["sub"], "role": payload["role"]}

    if not user_info:
        cookie_token = request.cookies.get(AUTH_COOKIE_NAME, "")
        if cookie_token:
            payload = decode_token(cookie_token)
            if payload:
                user_info = {"username": payload["sub"], "role": payload["role"]}

    if not user_info:
        if is_auth_required(path) and not verify_api_key(request):
            return JSONResponse(status_code=401, content=make_error(
                "auth", "Missing or invalid token. Provide Authorization: Bearer <token> or X-API-Key header.",
                component="main"
            ).to_dict())
        user_info = {"username": "apiuser", "role": "user"}

    if user_info["role"] != "poweruser":
        if path in POWERUSER_ONLY_PATHS or any(path.startswith(p) for p in POWERUSER_PREFIXES):
            return JSONResponse(status_code=403, content=make_error(
                "auth", "Poweruser role required for this operation.",
                component="main"
            ).to_dict())

    request.state.user = user_info
    return await call_next(request)


async def periodic_save_loop():
    while True:
        await asyncio.sleep(5)
        try:
            gs.persist()
        except Exception:
            log.exception("periodic_save_loop: persist failed")


def _run_memory_consolidation() -> None:
    if hasattr(gs, 'cmc') and gs.cmc:
        gs.cmc.consolidate(min_importance=0.3)
        gs.cmc.forget(threshold=0.15)
        gs.cmc.decay_step()
    if hasattr(gs, 'memory') and hasattr(gs.memory, 'ephemeral'):
        to_consolidate = []
        for item in gs.memory.ephemeral.items:
            if item.confidence > 0.6 and item.access_count > 3:
                to_consolidate.append(item)
        for item in to_consolidate:
            gs.memory.promote_to_consolidated(item.id)
    if hasattr(gs, 'memory') and hasattr(gs.memory, 'semantic_consolidation'):
        gs.memory.semantic_consolidation()
    if hasattr(gs, 'conversation_learning') and gs.conversation_learning:
        gs.conversation_learning.consolidate_knowledge()


async def memory_consolidation_loop():
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(300)
        try:
            # Consolidation is CPU-bound: run it off the event loop so it
            # never stalls request handling.
            await loop.run_in_executor(None, _run_memory_consolidation)
        except Exception:
            log.exception("Memory consolidation cycle failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from core.auth import ensure_admin_user
    ensure_admin_user()

    crypto_check = crypto_health_check()
    if crypto_check["status"] != "ok":
        if IS_PRODUCTION:
            raise RuntimeError(
                f"Crypto subsystem unavailable at startup: {crypto_check['error']}"
            )
        log.warning(
            "Crypto subsystem degraded (AEON_ENV=%s): %s",
            AEON_ENV, crypto_check["error"],
        )

    observatory = getattr(gs, "observatory", None)
    if observatory is not None:
        try:
            observatory.record_system_security_check(
                status="ok" if is_auth_required("/api/v1/ask") else "degraded",
                environment=AEON_ENV,
                production=bool(IS_PRODUCTION),
                rate_limit_per_minute=RATE_LIMIT,
                auth_required=is_auth_required("/api/v1/ask"),
                allowed_origins=len(ALLOWED_ORIGINS),
            )
            observatory.record_crypto_health_check(
                status="ok" if crypto_check.get("status") == "ok" else "failed",
                algorithm=crypto_check.get("algorithm", "unknown"),
                pynacl_available=crypto_check.get("pynacl_available", False),
                sign_roundtrip=bool(crypto_check.get("sign_roundtrip")),
                error=crypto_check.get("error", ""),
            )
        except Exception:
            log.debug("Observatory startup events failed", exc_info=True)

    try:
        gs.restore()
    except Exception:
        log.exception("State restore at startup failed")
    runtime_task = asyncio.create_task(gs.runtime.start(), name="aeon:runtime")

    if perception.autostart:
        await perception.start()
        log.info("PerceptionManager started (AEON_PERCEPTION_AUTOSTART=true)")
    else:
        log.info(
            "PerceptionManager idle — external acquisition disabled "
            "(AEON_PERCEPTION_AUTOSTART=false); start it manually when needed"
        )

    asyncio.create_task(periodic_save_loop(), name="aeon:save")
    asyncio.create_task(memory_consolidation_loop(), name="aeon:consolidation")

    try:
        import api.routes.aeml as aeml_routes
        from core.dcf.aeml.config import AEMLConfig
        from core.dcf.aeml.engine import AEMLEngine
        aeml_routes._engine = AEMLEngine(AEMLConfig.from_env())
        log.info("AEML engine initialized")
    except Exception:
        log.warning("AEML engine not available — skipping")

    try:
        from api.routes.dcf import init_dcf_engine
        from core.dcf.config import DCFConfig
        dcf_cfg = DCFConfig.from_env()
        if dcf_cfg.enabled:
            engine = init_dcf_engine(
                aeon_id=dcf_cfg.aeon_id or f"aeon_{os.uname().nodename}",
                config=dcf_cfg,
                event_bus=gs.event_bus,
                knowledge_graph=gs.knowledge_graph,
                memory=gs.memory,
                self_model=gs.self_model,
                truth_engine=gs.truth_engine,
            )
            engine.load_state()
            await engine.start()
            log.info("DCF engine started (aeon_id=%s)", dcf_cfg.aeon_id or f"aeon_{os.uname().nodename}")
    except Exception:
        log.warning("DCF engine not available or disabled — skipping")

    try:
        if getattr(gs, "accf_thinking", None) and gs.accf_config.enabled:
            asyncio.create_task(gs.accf_thinking.start(), name="aeon:accf_thinking")
            asyncio.create_task(gs.accf_telling.start(), name="aeon:accf_telling")
            log.info("ACCF Engines started (Thinking + Telling)")
    except Exception:
        log.warning("ACCF not available — skipping")

    log.info("CognitiveRuntime started — continuous life cycle active")
    yield

    from core.shutdown import ordered_shutdown
    try:
        report = await ordered_shutdown(perception=perception)
        log.info("Ordered shutdown complete: %s", report)
    except Exception:
        log.exception("Ordered shutdown failed")
    gs.persist()
    # Wait for the background save daemon to finish (else it dies mid-write
    # when the process exits, leaving a truncated/corrupt state.json).
    gs.flush(timeout=10.0)


app = FastAPI(
    title="AEON - Adaptive Evolutionary Ontological Network",
    version="1.0.0",
    description="A dynamic AI platform that learns from conversations and evolves over time.",
    lifespan=lifespan,
)


@app.middleware("http")
async def catch_all_errors(request: Request, call_next):
    try:
        async def _chain(req):
            resp = await auth_middleware(req, lambda r: rate_limit_middleware(r, lambda r2: response_cache_middleware(r2, call_next)))
            return resp
        return await timing_middleware(request, _chain)
    except Exception as exc:
        log.exception("Unhandled error in %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content=make_error(
                "internal", "Internal server error",
                component=request.url.path,
                exc_info=exc,
            ).to_dict(),
        )




@app.get("/health")
async def health():
    from core.health import collect as collect_health
    crypto_check = crypto_health_check()
    observatory = getattr(gs, "observatory", None)
    if observatory is not None and hasattr(observatory, "record_crypto_health_check"):
        try:
            observatory.record_crypto_health_check(
                status="ok" if crypto_check.get("status") == "ok" else "failed",
                algorithm=crypto_check.get("algorithm", "unknown"),
                pynacl_available=bool(crypto_check.get("pynacl_available")),
                sign_roundtrip=bool(crypto_check.get("sign_roundtrip")),
                error=crypto_check.get("error", ""),
            )
        except Exception:
            log.debug("Observatory crypto event failed", exc_info=True)
    return {
        "status": "alive",
        "system": "AEON",
        "crypto": crypto_check,
        "perception": perception.status(),
        "components": collect_health(gs, perception),
    }


@app.get("/metrics")
async def metrics():
    stats = metrics_collector.get_stats()
    stats["crypto"] = crypto_health_check()
    return stats


@app.get("/api/v1/system/process-info")
async def system_process_info():
    import asyncio
    import os
    import time
    try:
        import psutil
        proc = psutil.Process(os.getpid())
        mem = proc.memory_info()
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        loop = asyncio.get_running_loop()
        proc.cpu_percent(None)
        cpu_pct = await loop.run_in_executor(None, proc.cpu_percent)
        return {
            "pid": os.getpid(),
            "cpu_percent": cpu_pct,
            "rss_bytes": mem.rss,
            "vms_bytes": mem.vms,
            "rss_mb": round(mem.rss / 1024 / 1024, 1),
            "system_total_ram_mb": round(vm.total / 1024 / 1024, 0),
            "system_used_ram_pct": vm.percent,
            "system_used_ram_mb": round(vm.used / 1024 / 1024, 0),
            "disk_total_gb": round(disk.total / 1024 / 1024 / 1024, 1),
            "disk_used_gb": round(disk.used / 1024 / 1024 / 1024, 1),
            "disk_percent": disk.percent,
            "num_threads": proc.num_threads(),
            "uptime_seconds": time.time() - psutil.boot_time(),
            "python_version": f"{os.sys.version_info.major}.{os.sys.version_info.minor}.{os.sys.version_info.micro}",
            "platform": os.name,
        }
    except ImportError:
        import sys
        return {
            "pid": os.getpid(),
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "platform": os.name,
            "note": "Install psutil for detailed metrics: pip install psutil",
        }


app.include_router(router, prefix="/api/v1")

# Wire-level DCF listener: peers POST to the bare ``/dcf/message`` path
# (see DCF NetworkManager._peer_url), so expose it without the /api/v1
# prefix as well.
from api.routes.dcf import message_router as dcf_message_wire_router

app.include_router(dcf_message_wire_router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

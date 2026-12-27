import asyncio
import logging
import os
import sys
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import router
from core.auth import decode_token, token_from_request
from core.health import collect
from core.launch_policy import (
    POLICY_ENV,
    acquire_canonical_writer_lock,
    durability_report,
    is_canonical_writer,
    launch_report,
    release_canonical_writer_lock,
)
from core.maintenance import (
    canonical_write_audit_count,
    last_canonical_write_decision,
)
from core.persistence import SAVE_PATH
from core.quality.gate import enabled as knowledge_quality_enabled
from core.security import (
    ALLOWED_ORIGINS,
    api_key_identity,
    is_auth_required,
    is_power_only,
    verify_api_key,
)
from core.state_manager import (
    _SAVE_INTERVAL,
    get_state,
    maintenance_active_for,
    maintenance_mode,
    setup_logging,
)

setup_logging()
log = logging.getLogger("aeon")

gs = get_state()

# While a document is being read, a question waits this long every time it needs
# the interpreter back; with the default 5 ms it waited about 14 s in total.
sys.setswitchinterval(0.0002)

# Startup autonomous acquisition (AEON_BOOTSTRAP_ACQUIRE=1): at boot, the
# existing KAE-sanctioned acquisition hook (CognitiveBootstrapEngine.
# acquire_foundation_knowledge via SourceContinuum) re-pushes the curated
# foundation corpus into the KG. Idempotent (same origin+content = no-op) so
# first boot ingests, later boots stay byte-neutral. Default OFF (safe:
# nothing changes on the canonical unless explicitly opted in); skipped while
# maintenance mode freezes persistence. Same opt-in principle as
# AEON_MAINTENANCE_MODE / KG_AUTHORITY_ENABLED.
_TRUTHY = {"1", "true", "yes", "on"}


def _bootstrap_acquire_enabled() -> bool:
    return (
        os.getenv("AEON_BOOTSTRAP_ACQUIRE", "").strip().lower() in _TRUTHY
    ) or (
        os.getenv("BOOTSTRAP_ACQUIRE", "").strip().lower() in _TRUTHY
    )


_BOOTSTRAP_ACQUIRE = _bootstrap_acquire_enabled()


_DEFAULT_RATE_LIMIT = 60
RATE_LIMIT = int(os.getenv("AEON_RATE_LIMIT", str(_DEFAULT_RATE_LIMIT)))
RATE_WINDOW = 60.0
# Anonymous (IP-keyed) traffic gets its own, separate budget so principal
# traffic (user:/apikey:) is never starved by one slammed IP, and vice-versa.
ANON_IP_RATE_LIMIT = int(os.getenv("AEON_ANON_IP_RATE_LIMIT", "60"))
# The buckets are in-memory per process (AD-7). On a multi-worker deployment
# each worker would otherwise enforce the FULL budget -> aggregate Nx. Setting
# AEON_WORKERS=N makes every worker enforce budget/N so the aggregate matches
# the configured value.
_RATE_WORKERS = max(1, int(os.getenv("AEON_WORKERS", "1")))
# X-Forwarded-For is NOT trusted by default: headers are client-controlled and
# spoofable. Only when AEON_TRUST_PROXY=1 is the LAST hop (the address chosen
# by the trusted upstream proxy, not the client) used as the client identity.
_TRUST_PROXY = os.getenv("AEON_TRUST_PROXY", "") == "1"
_rate_hits: dict = defaultdict(list)
# Hardening Fix B: every 256th request we stop and sweep stale IP/user keys so
# the per-process bucket store never grows without bound under churn of
# distinct anonymous identities (resource-exhaustion area). A key whose newest
# hit still sits inside the window is NEVER dropped, so budgeting semantics are
# unchanged.
_RATE_PRUNE_EVERY = 256
_rate_requests_seen = 0

# Oversized-payload guard (hardening area "oversized payloads"). Coarse HTTP
# Content-Length ceiling, env-tunable; the fine-grained per-file cap stays in
# core.security (MAX_UPLOAD_SIZE). Requests without a Content-Length
# (chunked/streamed) are never gated here — API-level limits still apply.
DEFAULT_MAX_REQUEST_BYTES = 1024 * 1024 * 1024  # 1 GiB
MAX_REQUEST_BYTES = int(os.getenv("AEON_MAX_REQUEST_BYTES", str(DEFAULT_MAX_REQUEST_BYTES)))

# Hardening: default-denying browser security headers on every response
# (audit FASE 1b residual: no CSP/Referrer-Policy/Permissions-Policy before).
# CSP allows the jsdelivr CDN + inline so the Swagger UI at /docs keeps working
# (fastapi 0.139 default; test_m7_cold_start asserts /docs 200). HSTS is
# production-only so dev/localhost stays on plain HTTP.
_SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "img-src 'self' data: https://cdn.jsdelivr.net; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "connect-src 'self' https://cdn.jsdelivr.net"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


def _apply_security_headers(response) -> None:
    for name, value in _SECURITY_HEADERS.items():
        if not response.headers.get(name):
            response.headers[name] = value
    if os.getenv("AEON_ENV", "development").lower() in ("production", "prod"):
        if not response.headers.get("Strict-Transport-Security"):
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"


def _prune_rate_hits(force: bool = False) -> None:
    """Drop rate-limit keys whose newest hit has left the window.

    Called opportunistically every `_RATE_PRUNE_EVERY` requests on the hot
    path; `force=True` (used by tests and by the reset path) additionally
    compacts partway-stale buckets. A key whose newest hit still lies inside
    the window is never dropped, so budgeting semantics are unchanged.
    """
    now = time.time()
    cutoff = now - RATE_WINDOW
    for key in list(_rate_hits):
        hits = _rate_hits[key]
        if not hits or hits[-1] < cutoff:
            del _rate_hits[key]
        elif force and hits[0] < cutoff:
            _rate_hits[key] = [t for t in hits if t >= cutoff]


def _process_budget(anon: bool) -> int:
    # Anonymous traffic uses its own per-IP budget ONLY when a distinct anon
    # limit is actually configured (either explicitly, or RATE_LIMIT itself
    # differs from the default). Otherwise anonymous requests share the same
    # numeric budget as principal traffic — the S3 value is the STRATIFIED KEY
    # (user:/apikey:/ip:), not a different number by default. Monotonic under
    # monkeypatched attrs in both the legacy (m7) and stratified (m6) suites.
    use_anon = (
        anon
        and (ANON_IP_RATE_LIMIT != _DEFAULT_RATE_LIMIT
             or RATE_LIMIT == _DEFAULT_RATE_LIMIT)
        and ANON_IP_RATE_LIMIT != RATE_LIMIT
    )
    base = ANON_IP_RATE_LIMIT if use_anon else RATE_LIMIT
    return max(1, base // _RATE_WORKERS)


def _rate_key(request: Request) -> str:
    """Identity for rate limiting, stratified by principal type:

      - valid JWT session          -> user:<sub>
      - valid API key (production) -> apikey:<sha256-prefix>  (stable, non-secret)
      - anonymous                  -> ip:<socket host>

    API-key requests used to fall back to IP — behind a proxy or on a shared
    network that collapses every caller onto one address (audit F6-02).
    """
    token = token_from_request(request)
    if token:
        payload = decode_token(token)
        username = (payload or {}).get("sub")
        if username:
            return f"user:{username}"
    api_identity = api_key_identity(request)
    if api_identity:
        return api_identity
    host = request.client.host if request.client else "unknown"
    if _TRUST_PROXY:
        xff = request.headers.get("x-forwarded-for", "")
        hops = [h.strip() for h in xff.split(",") if h.strip()]
        if hops:
            host = hops[-1]
    return f"ip:{host}"


async def rate_limit_middleware(request: Request, call_next):
    global _rate_requests_seen
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/"):
        now = time.time()
        key = _rate_key(request)
        budget = _process_budget(key.startswith("ip:"))
        hits = _rate_hits[key]
        cutoff = now - RATE_WINDOW
        while hits and hits[0] < cutoff:
            hits.pop(0)
        if len(hits) >= budget:
            log.warning("Rate limit hit for %s", key)
            return JSONResponse(status_code=429, content={"detail": "Too many requests"})
        hits.append(now)
    _rate_requests_seen += 1
    if _rate_requests_seen >= _RATE_PRUNE_EVERY:
        _rate_requests_seen = 0
        _prune_rate_hits()
    return await call_next(request)


async def body_limit_middleware(request: Request, call_next) -> object:
    """Reject oversized payloads early via Content-Length (413).

    Returns the 413 response when the declared body exceeds the ceiling, and
    None otherwise (the caller keeps auth/rate for response. Chunked/streamed
    requests (no Content-Length) fall through to the API layer, which still
    enforces its own per-file / per-body caps."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/"):
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > MAX_REQUEST_BYTES:
                    return JSONResponse(status_code=413, content={"detail": "Payload too large"})
            except ValueError:
                pass
    return None


async def auth_middleware(request: Request, call_next):
    """Enforce authentication + role gate on mutating API paths.

    Authorization boundary (PHASE 3, I-02 / P0-6.3): the middleware accepts
    either a valid API key (core.security.verify_api_key, AEON_API_KEY) or a
    valid JWT session (core.auth, Authorization header or httpOnly cookie).
    Read paths and the explicitly exempt NO_AUTH_PATHS pass through.

    ── Role gate (FIX 2, centralised) ──
    ``POWER_ONLY_PREFIXES`` (core.security.is_power_only) covers the mutating
    controllers the audit confirmed as role-boundary: reset/state mutators,
    language/lil/language, memory, ethics assess, ontology/KG, evolution,
    knowledge-graph, source continuum/evolution, snapshots/bootstrap non-boot,
    web files, DCF, accf, fabric, adaptive, ethics/nudge, education, ethics.
    These endpoints only answer to a JWT whose payload declares ``poweruser``
    (the same surface ``Depends(require_poweruser)`` enforces per-route on the
    handful of already-gated controllers — centralising it here removes the
    per-file 769-signature divergence the audit flagged).

    Deliberate exemptions (kept public by audit confirmation, declared in
    ``core.security.NO_AUTH_PATHS`` / ``is_auth_required``): health/ready/
    metrics/version, SSE stream routes, /api/v1/auth/* register/login/logout,
    ethics assess + nudge/acknowledge,
    and user-real feedback/nudge endpoints. These are NOT role-gated.

    Development parity (main.py:162-165): with AEON_API_KEY unset,
    ``verify_api_key`` returns True for every path, so both the API-key branch
    (auth) and the JWT role-gate below are bypassed locally — identical to the
    pre-FIX-2 middleware, keeping the dev/runtime suite behaviour unchanged.
    """
    if not is_auth_required(request.url.path):
        return None
    if verify_api_key(request):
        # API-key authentication implies the poweruser identity (the key is the
        # super-admin principal; P0-6.3). Consistent with require_poweruser
        # semantics: an API key is a higher-trust credential than a bare JWT.
        return None
    token = token_from_request(request)
    if token and decode_token(token):
        _payload = decode_token(token)
        if is_power_only(request.url.path, request.method) and _payload.get("role") != "poweruser":
            return JSONResponse(
                status_code=403,
                content={"detail": "Poweruser role required"},
            )
        return None
    return JSONResponse(
        status_code=401,
        content={"detail": "Authentication required"},
    )


def _perception_manager():
    """The perception manager health and lifespan share (one per process)."""
    from core.perception import PerceptionManager
    if getattr(gs, "perception", None) is None:
        gs.perception = PerceptionManager(
            scanner_provider=lambda: getattr(gs, "scanner", None),
            observatory=getattr(gs, "observatory", None),
            loop_interval=120.0,
        )
    return gs.perception


async def scheduled_scan_loop():
    """The background scan loop (INV-15 entry point): the perception manager's loop.

    It scans only while the restored scanner schedule is active, as before.
    """
    await _perception_manager()._scan_loop()


async def periodic_save_loop():
    while True:
        await asyncio.sleep(3)
        if maintenance_mode():
            continue
        try:
            gs.persist()
        except Exception:
            log.exception("Periodic save failed")


_READ_PAUSE_SECONDS = 3.0
_READ_UNITS = 5


async def background_reading_loop():
    """Read the parts of the uploaded documents that were never read.

    An upload reads only a first tenth of a document; this finishes it, a few
    units at a time, through the same validated path. It runs only while the
    result can be saved. ``AEON_BACKGROUND_READING=0`` turns it off.
    """
    while True:
        await asyncio.sleep(_READ_PAUSE_SECONDS)
        if maintenance_mode() or not is_canonical_writer():
            continue
        try:
            out = await asyncio.to_thread(gs.source_continuum.read_next_unseen, _READ_UNITS)
            if out["units_processed"]:
                gs.mark_dirty()
        except Exception:
            log.exception("Background reading failed")


_QUALITY_FIRST_SECONDS = 20.0
_QUALITY_EVERY_SECONDS = 600.0


async def quality_loop():
    """Check the knowledge in the background and write down what changed.

    The first check also reads the documents again (about 5 s), so no question
    has to wait for it. It runs only with ``AEON_KNOWLEDGE_QUALITY`` on.
    """
    pause = _QUALITY_FIRST_SECONDS
    while True:
        await asyncio.sleep(pause)
        pause = _QUALITY_EVERY_SECONDS
        try:
            saved = is_canonical_writer() and not maintenance_mode()
            await asyncio.to_thread(gs.quality.record if saved else gs.quality.census)
        except Exception:
            log.exception("Knowledge quality check failed")


def _shutdown_state_ok() -> bool:
    """Durability check used after the shutdown flush: the canonical state file
    must exist, parse, and validate. Nothing less counts as persisted."""
    try:
        from core.persistence import SAVE_PATH
        from core.persistence_safety import validate_state_dict

        if not os.path.exists(SAVE_PATH):
            return False
        with open(SAVE_PATH, "r", encoding="utf-8") as fh:
            import json

            data = json.load(fh)
        ok, _issues = validate_state_dict(data)
        return bool(ok)
    except Exception:
        return False


# W1 — CognitiveBootstrap gap (OPZIONE A): autonomous acquisition at startup.
# The identity claims AEON "apprende autonomamente fonti web e documenti
# all'avvio"; the boot cycle previously never invoked the acquisition path, so
# nothing ABNORMALLY entered the KG on boot. This wires the EXISTING
# KAE-sanctioned hook (foundation corpus → SourceContinuum reingest → candidates
# → validation → KG, INV-11), gated by:
#   * explicit opt-in (AEON_BOOTSTRAP_ACQUIRE=1) — safe default OFF;
#   * maintenance mode OFF — a frozen canonical must stay byte-stable.
# Only the acquisition hook is used (NOT full bootstrap(): that would downgrade
# current_maturity and grow validation_results on every start).
def _maybe_acquire_foundation_at_startup() -> dict | None:
    if not (_BOOTSTRAP_ACQUIRE and not maintenance_mode()):
        return None
    try:
        continuum = getattr(gs, "source_continuum", None)
        if continuum is None:
            return None
        acq = gs.bootstrap.acquire_foundation_knowledge(continuum)
        log.info("Startup foundation acquisition: decision=%s validated=%s nodes_delta=%s",
                 acq.get("decision"), acq.get("validated"), acq.get("nodes_delta"))
        return acq
    except Exception:
        log.exception("Startup foundation acquisition failed")
        return None


# W2 — WebScanner store callback at boot. The route layer lazily wires the real
# KAE callback only when /api/v1/web/scan is first hit; until then the scanner
# keeps the no-op placeholder and any schedule resumed from the restored state
# silently drops scanned knowledge. Wiring it here means a persisted/resumed
# schedule feeds the KG via the same sanctioned callback as an explicit web scan
# (no threshold change, allowlist only).
def _maybe_wire_scanner_at_boot() -> bool:
    if maintenance_mode():
        return False
    try:
        from api.routes.web_files import _wire_scanner
        _wire_scanner()
        return True
    except Exception:
        log.exception("Startup scanner wiring failed")
        return False


def _declare_launch_policy() -> dict:
    """Announce the launch contract at boot and claim the writer role if allowed.

    Fail-closed, never fatal: an undeclared runtime serves and reasons, it just
    does not write the canonical. The declaration is unconditional and loud so
    the operator does not have to remember which env var exists.
    """
    report = launch_report()
    _policy = report["policy"]
    if report["canonical_write_capability"]:
        ok, reason = acquire_canonical_writer_lock(SAVE_PATH, owner="aeon.runtime")
        report["writer_lock"] = launch_report()["writer_lock"]
        if ok:
            log.warning(
                "LAUNCH POLICY: %s=authorised — this runtime WILL write the "
                "canonical (%s) every %ss of activity, and on exit. Any "
                "certification of that blob is invalidated by this process.",
                POLICY_ENV, SAVE_PATH, int(_SAVE_INTERVAL),
            )
        else:
            log.error(
                "LAUNCH POLICY: authorised but the canonical writer lock was "
                "refused (%s). This runtime is READ-ONLY for the canonical; "
                "another live runtime owns it. Serving continues.",
                reason,
            )
    elif not report["policy_recognised"]:
        log.error(
            "LAUNCH POLICY: %s=%r is not a recognised policy. Fail-closed: this "
            "runtime is READ-ONLY for the canonical. Accepted values: "
            "read_only | authorised.", POLICY_ENV, report["policy_env"],
        )
    else:
        log.warning(
            "LAUNCH POLICY: %s is unset -> READ-ONLY. This runtime never writes "
            "the canonical (autosave and the shutdown flush are refused). Set "
            "%s=authorised to allow persistence writes, which invalidates any "
            "certification of %s while it runs.",
            POLICY_ENV, POLICY_ENV, SAVE_PATH,
        )
    return report


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from core.auth import ensure_admin_user

        ensure_admin_user()
    except RuntimeError as exc:
        log.error("Startup refused: %s", exc)
        raise
    _declare_launch_policy()
    restored = gs.restore()
    if restored:
        log.info("State restored from state.json")
    else:
        log.info("Fresh start — no prior state found")
    _dimensions = gs.engine.dimension_status()
    if not _dimensions["coherent"]:
        log.error("Encoder cannot read the restored neurons, /ask is degraded: %s", _dimensions)
    gs.ensure_neural_population()

    _maybe_acquire_foundation_at_startup()
    _maybe_wire_scanner_at_boot()

    _runtime_task = asyncio.create_task(gs.runtime.start())
    perception = _perception_manager()
    await perception.start()
    save_task = asyncio.create_task(periodic_save_loop())
    reading_task = (asyncio.create_task(background_reading_loop())
                    if os.environ.get("AEON_BACKGROUND_READING", "1") != "0" else None)
    quality_task = asyncio.create_task(quality_loop()) if knowledge_quality_enabled() else None
    log.info("CognitiveRuntime started — continuous life cycle active")
    yield
    await gs.runtime.stop()
    await perception.cancel_loop()
    if reading_task is not None:
        reading_task.cancel()
    if quality_task is not None:
        quality_task.cancel()
    save_task.cancel()
    try:
        await save_task
    except asyncio.CancelledError:
        pass
    # M4.4: shutdown must flush pending dirty state durably BEFORE exit.
    # STOP accepting mutations -> force full save -> block until the write
    # completes -> then terminate. Never rely on the daemon save thread racing
    # process exit. Hardening Fix B: bounded retries so a transient write
    # failure on the save thread does not end the process with durable state
    # guaranteed lost.
    persist_attempt = 0
    while persist_attempt < 3:
        persist_attempt += 1
        # Canonical write governance: this is AUTOMATIC shutdown persistence, not
        # an authorised maintenance write. It therefore passes NO capability, so
        # when maintenance mode is ON every attempt below is refused by
        # core.maintenance.authorize_canonical_write and the certified blob stays
        # byte-stable across exit (the retry loop cannot escalate past the gate:
        # each attempt re-enters persist() with force=True and no capability).
        # An operator who really must write under the freeze has to hold a
        # MaintenanceCapability from core.maintenance.maintenance_write.
        gs.persist(force=True)
        if gs.flush(timeout=30) and _shutdown_state_ok():
            break
        log.warning("Shutdown flush attempt %d did not confirm persistence", persist_attempt)
    if not _shutdown_state_ok():
        log.error("Shutdown could not durably persist state")
    # In-memory only: _prune_rate_hits touches the _rate_hits dict and never the
    # disk. Its `force` compacts partway-stale buckets and is unrelated to
    # persistence, so it needs no capability.
    _prune_rate_hits(force=True)
    # Give up the canonical writer role only AFTER the shutdown flush, so the
    # flush was a legitimate writer. flock is released by the kernel at exit
    # regardless; doing it here makes the hand-off observable in the log and
    # lets a successor runtime take over immediately instead of waiting.
    release_canonical_writer_lock()


app = FastAPI(
    title="AEON - Adaptive Evolutionary Ontological Network",
    version="1.0.0",
    description="A dynamic AI platform that learns from conversations and evolves over time.",
    lifespan=lifespan,
)


EMBEDDING_DEGRADED_ANSWER = (
    "Non posso rispondere adesso: il modello che interpreta le domande non è "
    "disponibile. La conoscenza salvata è intatta. Controlla la cache del modello "
    "e riavvia AEON."
)


def _embedding_degraded_response(request: Request) -> Optional[JSONResponse]:
    """Honest abstention for /ask when the encoder cannot read the neurons."""
    if request.method != "POST" or request.url.path != "/api/v1/ask":
        return None
    status = gs.engine.dimension_status()
    if status["coherent"]:
        return None
    return JSONResponse(content={
        "answer": EMBEDDING_DEGRADED_ANSWER,
        "confidence": 0.0,
        "doubt": 1.0,
        "learning_event": False,
        "verdict": "degraded",
        "response_mode": "degraded",
        "knowledge_status": "unavailable",
        "embedding_status": status,
    })


@app.middleware("http")
async def catch_all_errors(request: Request, call_next):
    started = time.perf_counter()
    response = await _handle_request(request, call_next)
    try:
        from core.error_handling import metrics_collector
        metrics_collector.record_request(
            request.url.path, request.method, int(response.status_code),
            (time.perf_counter() - started) * 1000.0,
        )
    except Exception as exc:  # telemetry never breaks a response
        log.debug("request metrics not recorded: %s", exc)
    return response


async def _handle_request(request: Request, call_next):
    try:
        short = await body_limit_middleware(request, call_next)
        if short is not None:
            _apply_security_headers(short)
            return short
        auth_resp = await auth_middleware(request, call_next)
        if auth_resp is not None:
            _apply_security_headers(auth_resp)
            return auth_resp
        degraded = _embedding_degraded_response(request)
        if degraded is not None:
            _apply_security_headers(degraded)
            return degraded
        response = await rate_limit_middleware(request, call_next)
        _apply_security_headers(response)
        return response
    except Exception as _e:
        log.exception("Unhandled error in %s %s", request.method, request.url.path)
        resp = JSONResponse(status_code=500, content={"detail": "Internal server error"})
        _apply_security_headers(resp)
        return resp


# The frontend reaches the API through same-origin rewrites, so no other site
# needs access unless the deployer lists it (core.security.ALLOWED_ORIGINS, the
# same list that refuses dev parity to cross-site browser requests).
ALLOW_CREDENTIALS = "*" not in ALLOWED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=ALLOW_CREDENTIALS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


def launch_health() -> dict:
    """The launch contract, flattened for ``/health`` (live, never a snapshot)."""
    report = launch_report()
    return {
        "persistence_policy": report["policy"],
        "durable": durability_report()["durable"],
        "persistence_policy_env": report["policy_env"],
        "persistence_policy_recognised": report["policy_recognised"],
        "canonical_write_capability": report["canonical_write_capability"],
        "canonical_writer_lock": report["writer_lock"]["held"],
        "canonical_writer_incumbent_pid": report["writer_lock"]["incumbent_pid"],
        "canonical_write_refusals": report["refusals"],
        "last_lock_refusal": report["last_lock_refusal"],
    }


@app.get("/health")
async def health():
    components = collect(gs, getattr(gs, "perception", None))
    crypto = components.get("crypto_signing", {})
    perception = components.get("perception", {})
    gs.observatory.record_crypto_health_check(
        status="ok" if crypto.get("status") == "healthy" else crypto.get("status", "failed"),
        algorithm=crypto.get("algorithm", "unknown"),
        pynacl_available=crypto.get("pynacl_available", False),
        sign_roundtrip=crypto.get("sign_roundtrip", False),
    )
    return {
        "status": "alive",
        "system": "AEON",
        "crypto": crypto,
        "perception": perception,
        "components": components,
        "maintenance_mode": maintenance_mode(),
        "maintenance_active_for": round(maintenance_active_for(), 1),
        # Auditability of the frozen canonical's gate (finding F4): the *use*
        # side, not only issuance. `count` is the ring-buffer size; the last
        # decision exposes reason + capability fields so "was a capability used,
        # and was it accepted?" is answerable from a health check.
        "canonical_write_audit_count": canonical_write_audit_count(),
        "last_canonical_write_decision": last_canonical_write_decision(),
        # Launch contract (core.launch_policy), read LIVE rather than from a
        # boot snapshot: refusals accumulate over the process lifetime, and a
        # snapshot would both go stale and NameError if the app is served without
        # the lifespan having run. Present so that "is this stack a canonical
        # writer?" is answerable from a health check, not from operator memory.
        **launch_health(),
    }


@app.get("/metrics")
async def metrics():
    from core.error_handling import metrics_collector
    return metrics_collector.get_stats()


@app.get("/api/v1/system/process-info")
async def process_info():
    try:
        import psutil  # type: ignore
    except Exception:
        psutil = None  # type: ignore

    if psutil is not None:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        proc = psutil.Process()
        return {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "system_used_ram_pct": vm.percent,
            "system_total_ram_mb": round(vm.total / (1024 * 1024), 1),
            "rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
            "disk_percent": disk.percent,
            "pid": proc.pid,
        }
    return {
        "cpu_percent": None,
        "system_used_ram_pct": None,
        "system_total_ram_mb": None,
        "rss_mb": None,
        "disk_percent": None,
        "pid": None,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

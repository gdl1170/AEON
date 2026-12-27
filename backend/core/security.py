from __future__ import annotations

import logging
import os
import time
from typing import Optional

log = logging.getLogger("aeon")

# ── Runtime environment ──
# AEON_ENV controls how credentials are enforced at startup:
#   development -> temporary bootstrap admin may be generated
#   production  -> startup FAILS without explicit AEON_ADMIN_USER/AEON_ADMIN_PASS
AEON_ENV = os.getenv("AEON_ENV", "development").strip().lower()
IS_PRODUCTION = AEON_ENV in ("production", "prod")
IS_DEVELOPMENT = AEON_ENV in ("development", "dev")

# ── API Key Authentication ──
# Set AEON_API_KEY env var to enable. Empty = auth disabled (development).
# In production an empty API key is treated as "no valid key" and startup
# is refused unless AEON_API_KEY is provided.
API_KEY = os.getenv("AEON_API_KEY", "")

# Paths exempt from auth. This is an explicit ALLOWLIST, not a prefix rule:
# a blanket "/api/v1/stream/" exemption would also de-protect the mutating
# test injector POST /stream/inject. Public stream routes are declared
# individually so any future stream route defaults to auth-required.
NO_AUTH_PATHS = {
    "/health",
    "/api/v1/stream/cognitive",
    "/api/v1/stream/state",
    "/api/v1/stream/statistics",
}

_AUTH_PREFIX_EXEMPTIONS = (
    "/api/v1/auth",
)

# ── Role-boundary prefixes (FIX 2, centralised) ──
# P0-6.3: only aeml/dcf enforced ``require_poweruser``; the remaining 277+ mutating
# endpoints accepted ANY authenticated principal. Rather than sprinkling
# ``Depends(require_poweruser)`` across 40 files (769 signatures), the middleware
# applies the role gate centrally by prefix. The mutating controllers reachable under
# these prefixes only respond to the ``poweruser`` role.
#
# Deliberate exemptions (kept public per audit confirmation):
#   - /api/v1/auth/*                     register/login/logout (identity bootstrap)
#   - /api/v1/stream/* (NO_AUTH_PATHS)   cognitive SSE, declaratively public
#   - /health, /ready, /metrics, /version (read-only)
#   - /api/v1/ethics/{assess,nudge/acknowledge} + ethics feedback (user real)
# These are NOT in POWER_ONLY_PREFIXES and stay open even in production.
POWER_ONLY_PREFIXES = (
    "/api/v1/reset",
    "/api/v1/state/reset",
    "/api/v1/state/feedback",
    "/api/v1/state/user/",
    "/api/v1/state/teach",
    "/api/v1/state/mode",
    "/api/v1/state/context",
    "/api/v1/state/reflect",
    "/api/v1/state/hypothesis/",
    "/api/v1/state/reality/",
    "/api/v1/state/problem/",
    "/api/v1/state/abstract/",
    "/api/v1/state/aeon/",
    "/api/v1/state/truth/",
    "/api/v1/state/progress/",
    "/api/v1/state/sufficiency/",
    "/api/v1/state/learning/",
    "/api/v1/state/cognitive/",
    "/api/v1/state/evolution/",
    "/api/v1/state/validation/",
    "/api/v1/state/reasoning/",
    "/api/v1/state/simulation/",
    "/api/v1/language/",
    "/api/v1/semantic-language/",
    "/api/v1/concept/",
    "/api/v1/knowledge/",
    "/api/v1/knowledge-reuse/",
    "/api/v1/memory/",
    "/api/v1/lil/",
    "/api/v1/kacf/",
    "/api/v1/ontology/",
    "/api/v1/knowledge-graph/",
    "/api/v1/advanced/",
    "/api/v1/ethics/assess",
    "/api/v1/source-continuum/",
    "/api/v1/source-evolution/",
    "/api/v1/esai/",
    "/api/v1/snapshots/create",
    "/api/v1/web/",
    "/api/v1/files/",
    "/api/v1/lineage/",
    "/api/v1/web-files/",
    "/api/v1/education/",
    "/api/v1/planner/",
    "/api/v1/adaptive/",
    "/api/v1/behavioral-adaptation/",
    "/api/v1/cognitive-adaptation/",
    "/api/v1/cognitive-cycle/",
    "/api/v1/cognitive-continuity/",
    "/api/v1/simulation/",
    "/api/v1/stream/inject",
)

# Reads stay open to any authenticated user (the birth screen reads bootstrap
# status); only writes need the role. Revoked 2026-10-31: with open registration
# the former exemption let anyone install packs, load snapshots and run bootstrap.
POWER_ONLY_WRITE_PREFIXES = (
    "/api/v1/bootstrap/",
    "/api/v1/snapshots/load",
    "/api/v1/snapshots/clone",
)
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Writes are poweruser by default (decision 2026-10-31, closing the 141 routes
# frozen in tests/user_reachable_mutations.json). A plain user keeps only the
# chat and their own session; a new route is closed until it is listed here.
USER_WRITE_ALLOWLIST = (
    "/api/v1/ask",
    "/api/v1/auth/",
    "/api/v1/feedback",
    "/api/v1/conversation/",
    "/api/v1/user/mode",
    "/api/v1/user/context",
    "/api/v1/user/feedback",
    "/api/v1/ethics/",
    "/api/v1/experimental/",
)


def is_power_only(path: str, method: str = "POST") -> bool:
    """True when the path sits behind the central role boundary.

    Reads are open unless listed in ``POWER_ONLY_PREFIXES``. Writes under
    ``/api/v1/`` need the role unless listed in ``USER_WRITE_ALLOWLIST``, so a
    future write route starts closed. ``method`` defaults to a write, so a
    caller that omits it fails closed.
    """
    for prefix in POWER_ONLY_PREFIXES:
        if path.startswith(prefix):
            return True
    if method.upper() not in _READ_METHODS:
        for prefix in POWER_ONLY_WRITE_PREFIXES:
            if path.startswith(prefix):
                return True
        if path.startswith("/api/v1/") and not path.startswith(USER_WRITE_ALLOWLIST):
            return True
    return False

def is_auth_required(path: str) -> bool:
    if path in NO_AUTH_PATHS:
        return False
    for prefix in _AUTH_PREFIX_EXEMPTIONS:
        if path.startswith(prefix):
            return False
    return True


# ── Dev-parity bypass gate (FIX-3/ROAD FASE 1) ──
# The dev bypass must no longer be enabled by a SINGLE silent default (the
# absence of an API key + non-production), exactly like the opt-in gates for
# KG authority, maintenance mode and bootstrap acquire: a staging box that
# merely forgot ``AEON_ENV`` must not silently serve every mutating endpoint
# without credentials. Two conditions keep the genuine-local bypass:
#   (a) the request arrives from a loopback client (127.0.0.0/8, ::1 →
#       ``localhost``) — a real developer hitting the sandbox from the same
#       box keeps the old behaviour byte-for-byte; or
#   (b) the operator explicitly opts in with ``AEON_ALLOW_DEV_BYPASS=1``
#       (the staging/dev-runtime escape hatch, opt-in like the other gates).
# Production always refuses (see ``IS_PRODUCTION`` — enforced at boot and here
# belt-and-suspenders).
_DEV_BYPASS_FLAG = os.getenv("AEON_ALLOW_DEV_BYPASS", "").strip().lower() in (
    "1", "true", "yes", "on",
)

# Origins the browser frontend is served from; also the CORS allow-list (main.py).
ALLOWED_ORIGINS = [o.strip().rstrip("/") for o in (
    os.getenv("AEON_ALLOWED_ORIGINS")
    or os.getenv("ALLOWED_ORIGINS")
    or "http://localhost:3000,http://127.0.0.1:3000"
).split(",") if o.strip()]

_LOOPBACK_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}


def _hostname(value: str) -> str:
    """Host name of a Host header value ("[::1]:8000" -> "::1")."""
    value = value.strip().lower()
    if value.startswith("["):
        return value[1:].split("]", 1)[0]
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def _browser_cross_site(request) -> bool:
    """True when a browser sent the request from a page outside the frontend.

    A website the user opens can make the browser POST to the loopback API;
    browsers then send ``Origin`` / ``Sec-Fetch-Site`` (never forgeable from a
    page). Non-browser local clients send neither.
    """
    headers = getattr(request, "headers", None)
    if headers is None:
        return False
    origin = (headers.get("origin") or "").strip().rstrip("/")
    if origin and "*" not in ALLOWED_ORIGINS and origin not in ALLOWED_ORIGINS:
        return True
    return (headers.get("sec-fetch-site") or "").strip().lower() == "cross-site"


def _rebound_host(request) -> bool:
    """True when a loopback request names a foreign host (DNS rebinding)."""
    headers = getattr(request, "headers", None)
    if headers is None:
        return False
    for name in ("x-forwarded-host", "host"):
        value = headers.get(name)
        if value and _hostname(value) not in _LOOPBACK_HOSTNAMES:
            return True
    return False


def auth_dev_parity(request=None) -> bool:
    """True when development parity bypasses auth.

    FIX-3 closing (ROAD FASE 1): with no API key configured and the runtime
    not in production, authentication was disabled for *every* principal as
    long as ``AEON_ENV`` was not explicitly ``production`` — so a box
    deployed "tipo-staging" (left on the development default, reachable on a
    non-loopback address, no key) was wide open by configuration default.
    The bypass is now restricted (never deleted for genuine local dev):
      * loopback client  → old dev-parity behaviour (the runtime suite's
        ``TestClient`` exercises real loopback-free hosts only through the
        explicit opt-in below, keeping the dev/runtime suite gate identical);
      * ``AEON_ALLOW_DEV_BYPASS=1`` → explicit opt-in for a non-loopback dev
        box (test/dev-runtime host).
    Mirrors ``auth_dev_parity`` (with the loopback+flag gate) so the
    middleware (main.py) and the per-route ``Depends(require_poweruser)``
    gate stay congruent — a staging box cannot silently re-open the door by
    using the per-route path.
    """
    if API_KEY or IS_PRODUCTION:
        return False
    if _browser_cross_site(request):
        return False
    if _is_loopback_request(request):
        return not _rebound_host(request)
    return _DEV_BYPASS_FLAG


def _is_loopback_request(request) -> bool:
    """True when the request principal originates on the loopback interface."""
    if request is None:
        return False
    try:
        client = getattr(request, "client", None)
        if client is None:
            return False
        host = getattr(client, "host", "") or ""
        host = host.lower()
        if host in ("localhost", "127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return True
        if host.startswith("127."):
            _octets = host.split(".")
            return len(_octets) == 4 and all(o.isdigit() for o in _octets) and int(_octets[0]) == 127
        return False
    except Exception:
        return False

def verify_api_key(request) -> bool:
    if not API_KEY:
        # Development: auth disabled by configuration — but ONLY under the same
        # loopback/dev-bypass gate as ``auth_dev_parity`` (FIX-3 / ROAD FASE 1:
        # a staging/dev box left on the development default must not be wide
        # open by configuration). Production always refuses (belt-and-suspenders
        # here on top of the boot-time gate).
        return auth_dev_parity(request)
    key = request.headers.get("X-API-Key", "")
    import hmac
    return hmac.compare_digest(key, API_KEY)



def api_key_identity(request) -> Optional[str]:
    """Stable non-secret identity for an API-key-authenticated request, or None.

    Used by rate limiting (S3): API-key traffic gets its own bucket so it is
    no longer collapsed on the client IP (audit F6-02). Returns a truncated
    SHA-256 of the configured key — a stable principal id, never the secret.
    """
    if not API_KEY:
        return None  # key auth disabled (development)
    key = request.headers.get("X-API-Key", "")
    import hashlib
    import hmac
    if not key or not hmac.compare_digest(key, API_KEY):
        return None
    return "apikey:" + hashlib.sha256(API_KEY.encode("utf-8")).hexdigest()[:16]

# ── File Upload Limits ──
MAX_UPLOAD_SIZE = int(os.getenv("AEON_MAX_UPLOAD_SIZE", str(50 * 1024 * 1024)))  # 50 MB

ALLOWED_UPLOAD_EXTENSIONS = {
    ".txt", ".md", ".rst", ".json", ".csv", ".xml", ".yaml", ".yml", ".toml",
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp", ".h", ".hpp",
    ".rs", ".go", ".rb", ".php", ".swift", ".kt",
    ".html", ".css", ".scss", ".less",
    ".sh", ".bash",
    ".sql", ".r", ".m", ".pl", ".lua",
    ".rtf", ".tex", ".log", ".ipynb", ".graphql", ".proto",
    ".pdf", ".docx", ".doc", ".odt",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg",
    ".zip", ".tar", ".gz",
    ".mp3", ".wav", ".flac", ".ogg",
    ".mp4", ".avi", ".mkv", ".mov",
}

def validate_file_upload(filename: str, size: int) -> Optional[str]:
    if size > MAX_UPLOAD_SIZE:
        return (
            f"File too large: {size} bytes (max {MAX_UPLOAD_SIZE} bytes, "
            f"~{MAX_UPLOAD_SIZE / 1024 / 1024:.0f} MB)"
        )
    ext = os.path.splitext(filename)[1].lower()
    if not ext:
        return "File must have an extension"
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        return f"File type '{ext}' is not allowed"
    return None

# ── Web Scanner Security ──
SCAN_TIMEOUT = int(os.getenv("AEON_SCAN_TIMEOUT", "15"))  # seconds
SCAN_ALLOWED_DOMAINS = os.getenv("AEON_SCAN_ALLOWED_DOMAINS", "")

def is_allowed_scan_url(url: str) -> bool:
    if not SCAN_ALLOWED_DOMAINS:
        # Default-deny: with no allowlist configured, outbound scanning is only
        # permitted in development. Production refuses SSRF-prone scans unless
        # AEON_SCAN_ALLOWED_DOMAINS is explicitly set.
        return IS_DEVELOPMENT
    from urllib.parse import urlparse
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    allowed = [d.strip() for d in SCAN_ALLOWED_DOMAINS.split(",") if d.strip()]
    for domain in allowed:
        if hostname == domain or hostname.endswith("." + domain):
            return True
    return False

# ── Rate Limit Overrides ──
RESET_RATE_LIMIT = int(os.getenv("AEON_RESET_RATE_LIMIT", "3"))  # max 3 per window
RESET_RATE_WINDOW = int(os.getenv("AEON_RESET_RATE_WINDOW", "300"))  # 5 min

_reset_window_hits: dict = {}
_reset_prune_counter = 0


def reset_rate_allowed(identity: str = "self") -> bool:
    """Sliding-window guard for destructive /reset endpoints (per identity).

    Uses the AEON_RESET_RATE_LIMIT / AEON_RESET_RATE_WINDOW configuration.
    Returns False when the caller (identified by the given identity string,
    typically the client IP) exceeds the allowed resets in the window.
    In-process on purpose: the reset endpoints are global-state operations
    and the M7 rate-limit middleware contract is per-process by design.

    Hardening Fix B: every 64 calls the per-identity store is swept so stale
    identities cannot grow without bound under churn of reset callers. Actual
    window pruning for the active identity runs per call as before.
    """
    global _reset_prune_counter
    now = time.time()
    cutoff = now - RESET_RATE_WINDOW
    _reset_prune_counter += 1
    if _reset_prune_counter >= 64:
        _reset_prune_counter = 0
        for key in list(_reset_window_hits):
            hits = _reset_window_hits[key]
            if not hits or hits[-1] < cutoff:
                del _reset_window_hits[key]
    hits = _reset_window_hits.setdefault(identity, [])
    hits[:] = [t for t in hits if t >= cutoff]
    if len(hits) >= RESET_RATE_LIMIT:
        return False
    hits.append(now)
    return True

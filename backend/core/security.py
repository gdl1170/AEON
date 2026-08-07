from __future__ import annotations

import logging
import os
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

# Paths exempt from auth
NO_AUTH_PATHS = {
    "/health",
    "/api/v1/stream/cognitive",
    "/api/v1/stream/state",
}

def is_auth_required(path: str) -> bool:
    if path in NO_AUTH_PATHS:
        return False
    if path.startswith("/api/v1/stream/"):
        return False
    return True

def verify_api_key(request) -> bool:
    if not API_KEY:
        # Development: auth disabled by configuration.
        # Production: refusing boot is enforced at startup; belt-and-suspenders
        # here so no request ever passes without a configured key.
        return not IS_PRODUCTION
    key = request.headers.get("X-API-Key", "")
    import hmac
    return hmac.compare_digest(key, API_KEY)

# ── CORS Configuration ──
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "AEON_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if o.strip()
]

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
        return True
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

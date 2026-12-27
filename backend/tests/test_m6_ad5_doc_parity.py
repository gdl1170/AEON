"""M6 — AD-5: API documentation parity.

The endpoint table in ``frontend/locales/{it,en}.ts`` must reference paths that
actually exist in the live FastAPI OpenAPI contract. Historically the docs
listed `/api/v1/chat`, `/api/v1/language`, `/api/v1/identity`, `/api/v1/scan`,
`/api/v1/upload`, `/api/v1/dcf/aeml/evolution` and `/api/v1/dcf/aeml/aeri`,
none of which (or with a different path) the backend publishes.
"""


import pytest
from fastapi.testclient import TestClient

from main import app

# (documented path, expected real path)
DOCUMENTED_TO_REAL = [
    ("/api/v1/chat", "/api/v1/ask"),
    ("/api/v1/language", "/api/v1/language/state"),
    ("/api/v1/identity", "/api/v1/identity/summary"),
    ("/api/v1/scan", "/api/v1/web/scan"),
    ("/api/v1/upload", "/api/v1/files/upload"),
    ("/api/v1/dcf/aeml/evolution", "/api/v1/dcf/aeml/evolution/status"),
    ("/api/v1/dcf/aeml/aeri", "/api/v1/dcf/aeml/evolution/status"),
]

# Real paths the corrected docs now reference and that must exist.
REAL_PATHS = [
    "/api/v1/ask",
    "/api/v1/state",
    "/api/v1/evolution",
    "/api/v1/language/state",
    "/api/v1/memory",
    "/api/v1/network",
    "/api/v1/reset",
    "/api/v1/identity/summary",
    "/api/v1/web/scan",
    "/api/v1/files/upload",
    "/api/v1/dcf/start",
    "/api/v1/dcf/peers",
    "/api/v1/dcf/aeml/evolution/status",
    "/api/v1/dcf/aeml/export/create",
    "/api/v1/dcf/aeml/vault",
    "/api/v1/dcf/ccsf/status",
    "/api/v1/dcf/ccsf/audit",
    "/api/v1/kacf/status",
]

# Paths that must NOT appear as literal endpoint references in the locales docs
# (they were the historical drift).
OBSOLETE_PATHS = [
    "/api/v1/chat",
    "/api/v1/dcf/aeml/aeri",
    "`/api/v1/scan`",
    "`/api/v1/upload`",
    "`/api/v1/language` |",
    "`/api/v1/identity` |",
]


@pytest.fixture(scope="module")
def openapi_paths():
    with TestClient(app) as client:
        spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    for documented, real in DOCUMENTED_TO_REAL:
        assert real in paths, f"real path {real} (replaces {documented}) missing"
    return paths


def test_documented_paths_exist(openapi_paths):
    for p in REAL_PATHS:
        assert p in openapi_paths, f"documented path missing: {p}"


def test_process_info_endpoint_exists(openapi_paths):
    assert "/api/v1/system/process-info" in openapi_paths
    with TestClient(app) as client:
        r = client.get("/api/v1/system/process-info")
    assert r.status_code == 200
    data = r.json()
    for key in ("cpu_percent", "system_used_ram_pct", "rss_mb", "disk_percent"):
        assert key in data


def test_locales_no_obsolete_paths():
    from pathlib import Path

    base = Path(__file__).resolve().parent.parent.parent / "frontend" / "locales"
    for lang in ("it.ts", "en.ts"):
        src = (base / lang).read_text(encoding="utf-8")
        for obsolete in OBSOLETE_PATHS:
            assert obsolete not in src, f"{lang} still references {obsolete}"

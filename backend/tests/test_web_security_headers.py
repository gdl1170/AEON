"""FASE 1b — browser security headers on every HTTP response (hardening).

Before this middleware the backend emitted NO CSP / X-Content-Type-Options /
X-Frame-Options / Referrer-Policy / Permissions-Policy / HSTS headers (audit
residual). A previous session audited CORS separately (test_admin_security).

The header set is additive (never overwrites an existing header) and must not
disturb: the Swagger UI CDN at /docs, SSE streaming, or auth 401/403/413 error
responses that bypass the route handler.
"""

import json
import os
import subprocess
import sys
import tempfile

_PROBE = r"""
import os, sys, json
tmp = sys.argv[1]
os.environ["AEON_ENV"] = "production"
os.environ["AEON_ADMIN_USER"] = "admin"
os.environ["AEON_ADMIN_PASS"] = "AdminProbe123!"
sys.path.insert(0, os.path.join(os.getcwd(), "tests"))
import m8_isolation as iso
iso.isolate(tmp)

import main
from fastapi.testclient import TestClient

EXPECTED = {
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
}

resp = {}
with TestClient(main.app) as c:
    ok = c.get("/health")
    resp["health"] = ok.status_code
    resp["health_headers"] = {k: v for k, v in ok.headers.items()
                              if k.lower() in EXPECTED}

    # SSE family route (statistics returns immediately; the long-poll
    # /stream/cognitive stream cannot be read to EOF without hanging)
    sse = c.get("/api/v1/stream/statistics")
    resp["sse_status"] = sse.status_code
    resp["sse_headers"] = {k: v for k, v in sse.headers.items()
                           if k.lower() in EXPECTED}

    # unauth error path: auth middleware 401 must still carry the headers
    unauth = c.post("/api/v1/reset", json={})
    resp["unauth"] = unauth.status_code
    resp["unauth_headers"] = {k: v for k, v in unauth.headers.items()
                              if k.lower() in EXPECTED}

    # in production the auth middleware gates /docs (401 = not externally
    # exposed); the 401 response must still carry the security headers
    docs = c.get("/docs")
    resp["docs"] = docs.status_code
    resp["docs_headers"] = {k: v for k, v in docs.headers.items()
                            if k.lower() in EXPECTED}

print(json.dumps(resp))
with open(os.path.join(tmp, "headers.json"), "w") as f:
    json.dump(resp, f)
"""


def _run_probe(tmp):
    r = subprocess.run(
        [sys.executable, "-c", _PROBE, tmp],
        capture_output=True, text=True, timeout=300, cwd=os.getcwd(),
    )
    assert r.returncode == 0, r.stderr[-4000:]
    out = os.path.join(tmp, "headers.json")
    assert os.path.exists(out), r.stdout[-2000:]
    with open(out) as f:
        return json.load(f)


def test_security_headers_on_all_response_types():
    with tempfile.TemporaryDirectory(prefix="m7_headers_") as tmp:
        res = _run_probe(tmp)
    assert res["health"] == 200
    assert res["docs"] == 401  # auth middleware gates /docs in production
    assert res["unauth"] == 401
    assert res["sse_status"] == 200

    expected = {"content-security-policy", "x-content-type-options",
                "x-frame-options", "referrer-policy", "permissions-policy"}
    for key in ("health_headers", "sse_headers", "unauth_headers", "docs_headers"):
        missing = expected - set(res[key])
        assert not missing, f"{key} missing headers: {sorted(missing)}"

    for key in ("health_headers", "sse_headers", "docs_headers"):
        csp = res[key].get("content-security-policy", "")
        assert "cdn.jsdelivr.net" in csp, f"{key} CSP lacks swagger CDN"
    assert res["sse_headers"]["x-content-type-options"] == "nosniff"

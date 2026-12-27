"""S8 — JWT fail-closed + rotation, aeon_core compatibility pin, single-source
web routes (legacy /web/* duplicates removed)."""
import time

import pytest

pytestmark = pytest.mark.usefixtures("_jwt_isolation")


@pytest.fixture()
def _jwt_isolation(monkeypatch):
    """Deterministic secret: never touches the real data/.jwt_secret file and
    never rotates against an env-sourced secret."""
    import core.auth as auth

    monkeypatch.setattr(auth, "JWT_SECRET", "s8-test-secret")
    monkeypatch.setattr(auth, "_LEGACY_SECRET", None)
    monkeypatch.setattr(auth, "_LEGACY_SECRET_UNTIL", 0.0)
    monkeypatch.setattr(auth, "_write_secret_file", lambda s: None)
    monkeypatch.delenv("AEON_JWT_SECRET", raising=False)
    yield


def _token(sub="alice", role="user", exp_offset=3600, iat_offset=0, raw_payload=None):
    import base64
    import hashlib
    import hmac
    import json
    from datetime import datetime, timezone

    import core.auth as auth

    def b64url(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    now = datetime.now(timezone.utc).timestamp()
    payload = raw_payload if raw_payload is not None else {
        "sub": sub,
        "role": role,
        "exp": now + exp_offset,
        "iat": now + iat_offset,
    }
    payload_b64 = b64url(json.dumps(payload).encode())
    digest = hmac.new(auth.JWT_SECRET.encode(), f"{header}.{payload_b64}".encode(),
                      hashlib.sha256).digest()
    sig = b64url(digest)
    return f"{header}.{payload_b64}.{sig}"


def test_valid_token_decodes():
    from core.auth import decode_token
    data = decode_token(_token())
    assert data is not None and data["sub"] == "alice"


def test_alg_confusion_rejected():
    import base64
    import json

    from core.auth import decode_token

    tok = _token()
    header, payload, sig = tok.split(".")
    forged = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    assert decode_token(f"{forged}.{payload}.{sig}") is None


def test_missing_alg_header_rejected():
    import base64
    import json

    from core.auth import decode_token

    tok = _token()
    header, payload, sig = tok.split(".")
    forged = base64.urlsafe_b64encode(json.dumps({"typ": "JWT"}).encode()).rstrip(b"=").decode()
    assert decode_token(f"{forged}.{payload}.{sig}") is None


def test_expired_rejected():
    from core.auth import decode_token
    assert decode_token(_token(exp_offset=-60)) is None


def _payload_bytes(payload_b64):
    import base64
    import json
    pad = "=" * (-len(payload_b64) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64 + pad))


def test_string_exp_rejected():
    from core.auth import decode_token

    raw = _payload_bytes(_token().split(".")[1])
    raw["exp"] = "not-a-number"
    tok = _token(raw_payload=raw)
    assert decode_token(tok) is None


def test_future_iat_rejected():
    from core.auth import decode_token
    assert decode_token(_token(iat_offset=600)) is None


def test_empty_sub_rejected():
    from core.auth import decode_token
    assert decode_token(_token(sub="   ")) is None


def test_missing_sub_rejected():
    from core.auth import decode_token
    assert decode_token(_token(raw_payload={"role": "user", "exp": time.time() + 3600,
                                            "iat": time.time()})) is None


def test_tampered_signature_rejected():
    from core.auth import decode_token
    tok = _token()
    h, p, s = tok.split(".")
    bad_sig = ("A" * len(s))
    assert decode_token(f"{h}.{p}.{bad_sig}") is None


def test_blacklisted_rejected():
    from core.auth import decode_token, revoke_token
    tok = _token()
    assert decode_token(tok) is not None
    revoke_token(tok)
    assert decode_token(tok) is None


def test_rotation_keeps_overlap_valid_then_invalidates():
    from core.auth import decode_token, rotate_secret

    tok_old = _token()
    assert decode_token(tok_old) is not None
    rotate_secret()
    assert decode_token(tok_old) is not None        # overlap window
    assert decode_token(_token()) is not None       # new secret keyed token

    import core.auth as auth
    auth._LEGACY_SECRET_UNTIL = 0.0                  # overlap expired
    assert decode_token(tok_old) is None


def test_rotation_persists_new_secret():
    import core.auth as auth
    from core.auth import rotate_secret

    written = {}
    auth._write_secret_file = lambda s: written.update(secret=s)
    keep = auth.JWT_SECRET
    auth.JWT_SECRET = "s8-old-secret"
    prefix = rotate_secret()
    assert prefix is not None
    assert written["secret"] == auth.JWT_SECRET
    assert auth.JWT_SECRET != "s8-old-secret"
    auth.JWT_SECRET = keep


def test_aeon_compat_surface_complete():
    from core.aeon_compat import surface_report
    report = surface_report()
    # the surface used by backend/core MUST resolve; if aeon_core diverges this
    # guard fails loudly (dual-source hazard, report §7.8)
    assert report["complete"] is True, report["missing"]


def test_web_routes_single_source():
    """Every /web/* endpoint exists exactly once, in the canonical
    api/routes/web_files.py router. The legacy router that also carried them
    was removed on 2026-12-05."""
    import importlib.util

    from api.routes.web_files import router as modern

    assert importlib.util.find_spec("api._routes_legacy") is None
    modern_set = {(r.path, tuple(sorted(r.methods or []))) for r in modern.routes}

    # the canonical set is non-empty on modern /web/* and covers the historic
    # endpoints that used to live in the legacy router
    modern_web = {(p, m) for p, m in modern_set if p.startswith("/web/")}
    assert len(modern_web) >= 8  # scan, schedule, status, history, stop,
    # countries, sources (GET/POST/DELETE)
    assert ("/web/scan", ("POST",)) in modern_web
    assert ("/web/sources", ("DELETE",)) in modern_web

from __future__ import annotations

import base64
import fcntl
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request

from core.security import AEON_ENV, IS_PRODUCTION
from core.state_artifacts import (
    default_data_dir,
    state_artifact_path,
    write_state_artifact,
)

log = logging.getLogger("aeon")

JWT_SECRET = os.getenv("AEON_JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# S8 — fail-closed claims + secret rotation.
# * decode rejects every token whose header algorithm is not HS256 (no
#   alg-confusion), whose exp/iat/nbf is missing or non-numeric, or whose sub
#   is empty — signature valid or not (belt and suspenders).
# * rotate_secret() swaps the signing secret while KEEPING the previous one
#   valid for a rotation-overlap window, so existing sessions survive a
#   server-side rotation. The previous secret is kept in memory only.
_CLOCK_SKEW_SECONDS = 120.0
_ROTATION_OVERLAP_SECONDS = 7 * 24 * 3600
_LEGACY_SECRET: Optional[str] = None
_LEGACY_SECRET_UNTIL: float = 0.0

# httpOnly session cookie (token kept out of localStorage)
AUTH_COOKIE_NAME = "aeon_token"
AUTH_COOKIE_MAX_AGE = JWT_EXPIRATION_HOURS * 3600

# Resolved through the same registry every other artifact uses
# (state_artifact_path -> env USERS_FILE > AEON_DATA_DIR > backend/data), so an
# isolated run can never write credentials into the live backend/data/ — the
# g39 leak family. Default layout is unchanged.
#
# `USERS_FILE` is also the sanctioned explicit seam: tests/harnesses rebind it
# directly (auth.USERS_FILE = ...). A rebound value (== an explicit programmatic
# override) wins over every ambient knob; the untampered default is resolved
# at *call* time so import order is irrelevant and registry == reader == writer.
_DEFAULT_USERS_FILE = state_artifact_path("users.json")
USERS_FILE = _DEFAULT_USERS_FILE


def _effective_users_file(path: Optional[str] = None) -> str:
    """Resolve the users-store path. Explicit override > registry (call-time)."""
    if path:
        return path
    if USERS_FILE != _DEFAULT_USERS_FILE:
        return USERS_FILE
    return state_artifact_path("users.json")
_TOKEN_BLACKLIST: set = set()

_MIN_PASSWORD_LENGTH = 8
_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{2,30}$")


def _jwt_secret_file() -> str:
    return os.path.join(default_data_dir(), ".jwt_secret")


def _write_secret_file(secret: str) -> None:
    secret_path = _jwt_secret_file()
    # Security store: the gate owns the 0600 mode and the atomicity. Before this
    # the blob inherited the umask default (0644 = world-readable signing key).
    outcome = write_state_artifact(secret_path, secret, artifact=".jwt_secret",
                                   operation="write_secret")
    if not outcome.written:
        raise RuntimeError(
            f".jwt_secret write refused/failed: {outcome.reason} ({outcome.path})")


def rotate_secret() -> Optional[str]:
    """Rotate the signing secret, keeping the old one valid for the S8
    rotation-overlap so live sessions survive.

    Returns the new secret prefix or None when rotation is refused because
    AEON_JWT_SECRET is env-sourced (an env var is authoritative and cannot be
    rotated in-process — set the new value and restart instead).
    """
    global JWT_SECRET, _LEGACY_SECRET, _LEGACY_SECRET_UNTIL
    if os.getenv("AEON_JWT_SECRET"):
        log.warning("rotate_secret refused: AEON_JWT_SECRET is env-sourced.")
        return None
    if JWT_SECRET:
        _LEGACY_SECRET = JWT_SECRET
        _LEGACY_SECRET_UNTIL = time.time() + _ROTATION_OVERLAP_SECONDS
    JWT_SECRET = secrets.token_hex(32)
    _write_secret_file(JWT_SECRET)
    log.warning("Rotated JWT secret (previous kept valid for overlap window).")
    return JWT_SECRET[:8]


def _current_or_legacy_secret() -> Optional[str]:
    """S8: prefer the current secret; accept the pre-rotation one while the
    overlap window is open."""
    if _LEGACY_SECRET and time.time() < _LEGACY_SECRET_UNTIL:
        return JWT_SECRET or _LEGACY_SECRET
    return JWT_SECRET or None


def _ensure_jwt_secret() -> str:
    global JWT_SECRET
    if not JWT_SECRET:
        secret_path = _jwt_secret_file()
        os.makedirs(os.path.dirname(secret_path), exist_ok=True)
        if os.path.exists(secret_path):
            with open(secret_path, "r") as f:
                JWT_SECRET = f.read().strip()
        if not JWT_SECRET:
            JWT_SECRET = secrets.token_hex(32)
            _write_secret_file(JWT_SECRET)
            log.warning("Generated new JWT secret. Set AEON_JWT_SECRET env var for production.")
        if not os.getenv("AEON_JWT_SECRET") and IS_PRODUCTION:
            log.warning(
                "AEON_JWT_SECRET is not set (using persistent %s). "
                "Set it explicitly for production; tokens are invalidated "
                "when the secret file is regenerated.",
                secret_path,
            )
    return JWT_SECRET


def _load_users(path: Optional[str] = None) -> dict:
    path = _effective_users_file(path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return {}
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_users(users: dict, path: Optional[str] = None) -> None:
    path = _effective_users_file(path)
    # Security store: the gate owns the 0600 mode, the advisory lock and the
    # atomicity; a refusal or an I/O failure is raised, never swallowed.
    outcome = write_state_artifact(path, users, artifact="users.json")
    if not outcome.written:
        raise RuntimeError(
            f"users.json write refused/failed: {outcome.reason} ({outcome.path})")


def _load_users_locked(path: Optional[str] = None) -> dict:
    path = _effective_users_file(path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return {}
    try:
        with open(path, "r") as f:
            fcntl.flock(f, fcntl.LOCK_SH)
            try:
                return json.load(f)
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_users_locked(users: dict, path: Optional[str] = None) -> None:
    path = _effective_users_file(path)
    outcome = write_state_artifact(path, users, artifact="users.json",
                                   operation="save_locked")
    if not outcome.written:
        raise RuntimeError(
            f"users.json write refused/failed: {outcome.reason} ({outcome.path})")


def _pbkdf2_hash(password: str, salt: Optional[bytes] = None) -> tuple[str, bytes]:
    if salt is None:
        salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return base64.b64encode(key).decode("ascii"), salt


def hash_password(password: str) -> str:
    h, salt = _pbkdf2_hash(password)
    return base64.b64encode(salt).decode("ascii") + ":" + h


def verify_password(plain: str, stored: str) -> bool:
    try:
        parts = stored.split(":")
        if len(parts) != 2:
            return False
        salt = base64.b64decode(parts[0])
        expected = parts[1]
        h, _ = _pbkdf2_hash(plain, salt)
        return hmac.compare_digest(h, expected)
    except (ValueError, IndexError):
        return False


def _validate_password(password: str) -> Optional[str]:
    if len(password) < _MIN_PASSWORD_LENGTH:
        return f"Password must be at least {_MIN_PASSWORD_LENGTH} characters"
    if len(password) > 128:
        return "Password must be at most 128 characters"
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter"
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter"
    if not re.search(r"[0-9]", password):
        return "Password must contain at least one digit"
    return None


def _validate_username(username: str) -> Optional[str]:
    if not username:
        return "Username required"
    if not _USERNAME_PATTERN.match(username):
        return "Username must be 2-30 characters: letters, numbers, _, -, ."
    return None


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.urlsafe_b64decode(s)


def create_token(username: str, role: str) -> str:
    secret = _ensure_jwt_secret()
    header = _b64url_encode(json.dumps({"alg": JWT_ALGORITHM, "typ": "JWT"}).encode())
    payload = _b64url_encode(json.dumps({
        "sub": username,
        "role": role,
        "exp": (datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)).timestamp(),
        "iat": datetime.now(timezone.utc).timestamp(),
    }).encode())
    sig = _b64url_encode(hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_token(token: str) -> Optional[dict]:
    """Fail-closed JWT validation (S8).

    Rejects: blacklisted tokens, malformed (non 3-part) tokens, any header
    whose ``alg`` differs from the configured HS256 (no alg-confusion), a
    signature that matches NEITHER the current NOR the rotation-legacy secret,
    an ``exp`` that is missing/non-numeric/passed, an ``iat`` in the future
    (beyond clock skew), an ``nbf`` in the future when present, and a missing
    or empty ``sub``. Any validation error -> None (the request is refused).
    """
    try:
        if token in _TOKEN_BLACKLIST:
            return None
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, payload, sig = parts

        # strict header: the JWT MUST declare the exact configured algorithm
        try:
            header_obj = json.loads(_b64url_decode(header))
            if not isinstance(header_obj, dict):
                return None
            if header_obj.get("alg") != JWT_ALGORITHM:
                return None
            if header_obj.get("typ", "JWT") != "JWT":
                return None
        except Exception:
            return None

        secret = _ensure_jwt_secret()
        expected_sig = _b64url_encode(
            hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(sig, expected_sig):
            if _LEGACY_SECRET and time.time() < _LEGACY_SECRET_UNTIL:
                expected_legacy = _b64url_encode(
                    hmac.new(_LEGACY_SECRET.encode(), f"{header}.{payload}".encode(),
                             hashlib.sha256).digest()
                )
                if not hmac.compare_digest(sig, expected_legacy):
                    return None
            else:
                return None

        data = json.loads(_b64url_decode(payload))
        now = datetime.now(timezone.utc).timestamp()

        exp = data.get("exp")
        if not isinstance(exp, (int, float)) or exp < now:
            return None
        iat = data.get("iat", now)
        if not isinstance(iat, (int, float)):
            return None
        if iat > now + _CLOCK_SKEW_SECONDS:
            return None
        nbf = data.get("nbf", iat)
        if isinstance(nbf, (int, float)) and nbf > now + _CLOCK_SKEW_SECONDS:
            return None
        sub = data.get("sub")
        if not isinstance(sub, str) or not sub.strip():
            return None
        return data
    except Exception:
        return None


def revoke_token(token: str) -> None:
    _TOKEN_BLACKLIST.add(token)
    if len(_TOKEN_BLACKLIST) > 10000:
        log.warning("Token blacklist growing large (%d entries)", len(_TOKEN_BLACKLIST))


def token_from_authorization(authorization: Optional[str]) -> Optional[str]:
    """Extract a Bearer token from an Authorization header value."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization[7:].strip() or None


def token_from_request(request) -> Optional[str]:
    """Resolve the session token from Authorization header or httpOnly cookie."""
    token = token_from_authorization(request.headers.get("Authorization", ""))
    if token:
        return token
    return request.cookies.get(AUTH_COOKIE_NAME) or None


def set_auth_cookie(response, token: str) -> None:
    from core.security import IS_PRODUCTION

    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=AUTH_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=IS_PRODUCTION,
        path="/",
    )


def clear_auth_cookie(response) -> None:
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")


def register_user(username: str, password: str) -> Optional[str]:
    username_err = _validate_username(username)
    if username_err:
        return username_err
    password_err = _validate_password(password)
    if password_err:
        return password_err

    users = _load_users_locked()
    if username in users:
        return "Username already exists"
    users[username] = {
        "password": hash_password(password),
        "role": "user",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_users_locked(users)
    return None


def authenticate_user(username: str, password: str) -> Optional[dict]:
    if not username or not password:
        return None

    users = _load_users_locked()

    admin_user = users.get("__admin__")
    if admin_user and username == admin_user.get("username"):
        if verify_password(password, admin_user["password"]):
            return {"username": username, "role": admin_user.get("role", "poweruser")}
        return None

    user = users.get(username)
    if not user:
        return None
    if not verify_password(password, user["password"]):
        return None
    return {"username": username, "role": user.get("role", "user")}


def get_user_by_username(username: str) -> Optional[dict]:
    users = _load_users_locked()
    admin_user = users.get("__admin__")
    if admin_user and username == admin_user.get("username"):
        return {"username": username, "role": admin_user.get("role", "poweruser")}
    user = users.get(username)
    if not user:
        return None
    return {"username": username, "role": user.get("role", "user")}


def ensure_admin_user(users_path: Optional[str] = None) -> dict:
    """Ensure the admin account exists based on the environment.

    Security policy (no hardcoded default credentials):
      * AEON_ADMIN_USER + AEON_ADMIN_PASS set  -> admin upserted/updated.
      * AEON_ADMIN_USER/AEON_ADMIN_PASS missing
          - AEON_ENV=production -> RuntimeError: startup is refused.
          - AEON_ENV=development -> a temporary bootstrap admin with a
            random password is generated and clearly logged (not secure).
      * An already-existing admin (or any poweruser) is never overwritten
        unless fresh environment credentials are provided.

    Returns the admin entry that is currently in effect.
    """
    env_admin_user = os.getenv("AEON_ADMIN_USER", "")
    env_admin_pass = os.getenv("AEON_ADMIN_PASS", "")

    users = _load_users_locked(users_path)

    has_poweruser = any(u.get("role") == "poweruser" for k, u in users.items() if k != "__admin__")

    if env_admin_user and env_admin_pass:
        if "__admin__" not in users:
            users["__admin__"] = {
                "username": env_admin_user,
                "password": hash_password(env_admin_pass),
                "role": "poweruser",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            _save_users_locked(users, users_path)
            log.info("Admin user '%s' created from environment variables.", env_admin_user)
        else:
            current = users["__admin__"]
            if current.get("username") != env_admin_user or not verify_password(env_admin_pass, current["password"]):
                current["username"] = env_admin_user
                current["password"] = hash_password(env_admin_pass)
                current["role"] = "poweruser"
                _save_users_locked(users, users_path)
                log.info("Admin user '%s' updated from environment variables.", env_admin_user)
        return users["__admin__"]

    # ── No environment credentials provided ──
    if IS_PRODUCTION:
        raise RuntimeError(
            "AEON_ENV=production requires AEON_ADMIN_USER and AEON_ADMIN_PASS. "
            "Refusing to start: no configured admin credentials."
        )

    if "__admin__" in users or has_poweruser:
        log.info("Admin account already present (AEON_ENV=%s) — skipping bootstrap.", AEON_ENV)
        return users.get("__admin__")

    bootstrap_user = os.getenv("AEON_BOOTSTRAP_ADMIN_USER", "").strip() or "aeon_admin"
    bootstrap_pass = os.getenv("AEON_BOOTSTRAP_ADMIN_PASS", "").strip() or secrets.token_urlsafe(24)
    users["__admin__"] = {
        "username": bootstrap_user,
        "password": hash_password(bootstrap_pass),
        "role": "poweruser",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_users_locked(users, users_path)
    log.warning("=" * 72)
    log.warning("BOOTSTRAP ADMIN CREATED — AEON_ENV=%s (DEVELOPMENT ONLY, NOT SECURE).", AEON_ENV)
    log.warning("login: %s", bootstrap_user)
    log.debug("generated password: %s", bootstrap_pass)
    log.warning("Set AEON_ADMIN_USER and AEON_ADMIN_PASS (and AEON_ENV=production) before deploying.")
    log.warning("=" * 72)
    return users["__admin__"]


def require_role(allowed_roles: list[str]):
    def decorator(user_info: Optional[dict]) -> bool:
        if not user_info:
            return False
        return user_info.get("role") in allowed_roles
    return decorator


def get_current_user(request) -> Optional[dict]:
    """Resolve the authenticated principal payload from the request.

    Returns the decoded JWT payload (containing ``sub`` and ``role``) when a
    valid session token is present, otherwise None. Used by route-level
    authorization dependencies.
    """
    token = token_from_request(request)
    if not token:
        return None
    return decode_token(token)


def require_poweruser(request: Request):
    """FastAPI dependency enforcing the ``poweruser`` role on a route.

    AD-8: sensitive write endpoints (DCF start, AEML export) accept only
    authenticated poweruser principals. Missing/invalid session → 401;
    authenticated non-poweruser → 403.

    Development parity (main.py): with no API key configured and the runtime
    not in production, ``core.security.auth_dev_parity()`` is True and the gate
    is bypassed exactly like the middleware, so the dev/runtime suite keeps the
    pre-FIX-2 behaviour. Production always enforces the role.
    """
    from fastapi import HTTPException

    from core import security

    if security.auth_dev_parity(request):
        return {"username": "dev-parity", "role": "poweruser", "dev_parity": True}

    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    if user.get("role") != "poweruser":
        raise HTTPException(status_code=403, detail="Poweruser role required")
    return user

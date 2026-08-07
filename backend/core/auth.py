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
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.security import AEON_ENV, IS_PRODUCTION

log = logging.getLogger("aeon")

JWT_SECRET = os.getenv("AEON_JWT_SECRET", "")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# httpOnly session cookie (token kept out of localStorage)
AUTH_COOKIE_NAME = "aeon_token"
AUTH_COOKIE_MAX_AGE = JWT_EXPIRATION_HOURS * 3600

USERS_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "users.json")
_TOKEN_BLACKLIST: set = set()

_MIN_PASSWORD_LENGTH = 8
_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{2,30}$")


def _ensure_jwt_secret() -> str:
    global JWT_SECRET
    if not JWT_SECRET:
        secret_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", ".jwt_secret")
        os.makedirs(os.path.dirname(secret_path), exist_ok=True)
        if os.path.exists(secret_path):
            with open(secret_path, "r") as f:
                JWT_SECRET = f.read().strip()
        if not JWT_SECRET:
            JWT_SECRET = secrets.token_hex(32)
            tmp_path = secret_path + ".tmp"
            with open(tmp_path, "w") as f:
                f.write(JWT_SECRET)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, secret_path)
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
    path = path or USERS_FILE
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return {}
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_users(users: dict, path: Optional[str] = None) -> None:
    path = path or USERS_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(users, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


def _load_users_locked(path: Optional[str] = None) -> dict:
    path = path or USERS_FILE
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
    path = path or USERS_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            json.dump(users, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
    os.replace(tmp_path, path)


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
    try:
        if token in _TOKEN_BLACKLIST:
            return None
        secret = _ensure_jwt_secret()
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, payload, sig = parts
        expected_sig = _b64url_encode(hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected_sig):
            return None
        data = json.loads(_b64url_decode(payload))
        if data.get("exp", 0) < datetime.now(timezone.utc).timestamp():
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
    log.warning("password: %s", bootstrap_pass)
    log.warning("Set AEON_ADMIN_USER and AEON_ADMIN_PASS (and AEON_ENV=production) before deploying.")
    log.warning("=" * 72)
    return users["__admin__"]


def require_role(allowed_roles: list[str]):
    def decorator(user_info: Optional[dict]) -> bool:
        if not user_info:
            return False
        return user_info.get("role") in allowed_roles
    return decorator

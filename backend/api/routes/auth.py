from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Deque, Dict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.auth import (
    authenticate_user,
    clear_auth_cookie,
    create_token,
    decode_token,
    get_user_by_username,
    register_user,
    revoke_token,
    set_auth_cookie,
    token_from_request,
)
from core.error_handling import make_error

log = logging.getLogger("aeon")

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    username: str
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


def _auth_response(token: str, username: str, role: str) -> JSONResponse:
    response = JSONResponse(content={"token": token, "username": username, "role": role})
    set_auth_cookie(response, token)
    return response


def _is_production() -> bool:
    return os.getenv("AEON_ENV", "development").lower() in ("production", "prod")


def registration_allowed() -> bool:
    """AEON_ALLOW_REGISTRATION wins; otherwise open except in production."""
    value = os.getenv("AEON_ALLOW_REGISTRATION", "").strip().lower()
    if value:
        return value in ("1", "true", "yes", "on")
    return not _is_production()


_AUTH_WINDOW_SECONDS = 60.0
_auth_hits: Dict[str, Deque[float]] = {}
_auth_hits_lock = threading.Lock()


def _auth_rate_limit() -> int:
    """Attempts per IP and per minute. 0 disables; default 10 in production only."""
    raw = os.getenv("AEON_AUTH_RATE_LIMIT", "").strip()
    if raw:
        try:
            return max(0, int(raw))
        except ValueError:
            log.warning("AEON_AUTH_RATE_LIMIT invalid: %r", raw)
    return 10 if _is_production() else 0


def _enforce_auth_rate_limit(request: Request) -> None:
    limit = _auth_rate_limit()
    if limit <= 0:
        return
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _auth_hits_lock:
        for key in [k for k, q in _auth_hits.items() if q and now - q[-1] > _AUTH_WINDOW_SECONDS]:
            del _auth_hits[key]
        hits = _auth_hits.setdefault(ip, deque())
        while hits and now - hits[0] > _AUTH_WINDOW_SECONDS:
            hits.popleft()
        if len(hits) >= limit:
            retry = max(1, int(_AUTH_WINDOW_SECONDS - (now - hits[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail=make_error("auth", "Too many attempts, retry later", component="auth").to_dict(),
                headers={"Retry-After": str(retry)},
            )
        hits.append(now)


@router.post("/register")
async def register(body: RegisterRequest, request: Request):
    _enforce_auth_rate_limit(request)
    if not registration_allowed():
        raise HTTPException(
            status_code=403,
            detail=make_error("auth", "Registration is disabled", component="auth").to_dict(),
        )
    err = register_user(body.username.strip(), body.password)
    if err:
        raise HTTPException(status_code=400, detail=make_error("auth", err, component="auth").to_dict())
    token = create_token(body.username.strip(), "user")
    return _auth_response(token, body.username.strip(), "user")


@router.post("/login")
async def login(body: LoginRequest, request: Request):
    _enforce_auth_rate_limit(request)
    user = authenticate_user(body.username.strip(), body.password)
    if not user:
        raise HTTPException(status_code=401, detail=make_error("auth", "Invalid credentials", component="auth").to_dict())
    token = create_token(user["username"], user["role"])
    return _auth_response(token, user["username"], user["role"])


@router.post("/logout")
async def logout(request: Request):
    token = token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail=make_error("auth", "Missing token", component="auth").to_dict())
    payload = decode_token(token)
    if payload:
        revoke_token(token)
    response = JSONResponse(content={"ok": True})
    clear_auth_cookie(response)
    return response


@router.get("/me")
async def me(request: Request):
    token = token_from_request(request)
    if not token:
        raise HTTPException(status_code=401, detail=make_error("auth", "Missing token", component="auth").to_dict())
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail=make_error("auth", "Invalid or expired token", component="auth").to_dict())
    user = get_user_by_username(payload["sub"])
    if not user:
        return {"username": payload["sub"], "role": payload.get("role", "user")}
    return {"username": user["username"], "role": user["role"]}

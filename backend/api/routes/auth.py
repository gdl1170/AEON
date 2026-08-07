from __future__ import annotations

import logging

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


@router.post("/register")
async def register(body: RegisterRequest):
    err = register_user(body.username.strip(), body.password)
    if err:
        raise HTTPException(status_code=400, detail=make_error("auth", err, component="auth").to_dict())
    token = create_token(body.username.strip(), "user")
    return _auth_response(token, body.username.strip(), "user")


@router.post("/login")
async def login(body: LoginRequest):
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

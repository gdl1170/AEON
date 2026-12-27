# PHASE 3 — STEP 3: AUTHORIZATION BOUNDARIES (I-02)

Date: 2026-08-14

## Problem
`core/auth.py` (JWT + cookie + PBKDF2 + roles + admin bootstrap) and `core/security.py` (API-key, `is_auth_required`, `NO_AUTH_PATHS`, production startup enforcement) were **fully implemented but enforced nowhere**. 666/668 live endpoints had zero auth.

## Authorization Matrix (mutating endpoints — highest risk)

| Endpoint | Method | Mutation | Auth before | Auth after | Notes |
|---|---|---|---|---|---|
| /auth/register, /login, /logout, /me | POST/GET | session | self-checking | self-checking | already gated internally |
| /user/teach | POST | direct memory.store | NONE | middleware | + STEP 5 pipeline fix |
| /user/feedback | POST | memory/user_model | NONE | middleware | |
| /knowledge-graph/* | POST | KG via KAE | NONE | middleware | canonical path preserved |
| /knowledge/learn | POST | candidate+validation | NONE | middleware | |
| /kacf/* | POST | KG/candidates | NONE | middleware | |
| /evolution/auto-train | POST | memory promotion | NONE | middleware | + STEP 5 fix |
| /evolution/* | POST | evolution state | NONE | middleware | |
| /adaptations/prune | POST | **KG remove bypass** | NONE | middleware | + STEP 4 fix |
| /reset | POST | full reset | NONE | middleware | poweruser per test contract |
| /knowledge/* | POST | candidates | NONE | middleware | |
| /memory/*, /learning/*, /validation/* | POST | cognitive state | NONE | middleware | |
| /web-files/* upload | POST | file parsing | NONE | middleware | |
| /dcf/*, /ccsf/*, /aeml/*, /accf/*, /acos/* | POST | separate stores | NONE | middleware | |

## Implementation
**`main.py`** — new `auth_middleware`:
1. `is_auth_required(path)` → exempts /health, stream endpoints (NO_AUTH_PATHS + `/api/v1/stream/*`)
2. `verify_api_key(request)` — API-key auth (AEON_API_KEY). When unset in development, passes by configuration (non-breaking for existing tests). In production, no key → enforced/refused.
3. Fallback: JWT session via `token_from_request` (Authorization Bearer OR httpOnly cookie) + `decode_token`
4. 401 on failure, `catch_all_errors` chains auth → rate-limit → handler

**`main.py` lifespan** — `ensure_admin_user()`:
- development: bootstraps temporary admin (logged clearly) or keeps existing
- production without AEON_ADMIN_USER/PASS: **RuntimeError, startup refused**

## Authorization ≠ Validation (design preserved)
The middleware gates *who* may call. It does NOT grant knowledge validity:
```
REQUEST → AUTHORIZATION (middleware) → COGNITIVE PROCESSING → CANDIDATE → VALIDATION → KAE → KG
```
A valid credential never bypasses candidate/validation/KAE (enforced by STEP 4/5).

## Bypass vectors checked
- API alternative: middleware covers ALL /api/* paths → no alternative path
- Import/background workers: middleware is HTTP-layer; STEP 4/5 fix the internal callers (adaptation prune, teach) so no internal bypass remains
- Legacy routes: `_routes_legacy.py` registered via same router (included under /api/v1) → covered by middleware
- KACF: `/kacf/*` covered

## Test results (after wiring)
- tests/test_cookie_auth.py: 5 passed (register sets httpOnly cookie, /me via cookie, 401 without creds, logout clears+blacklists)
- tests/test_admin_security.py: passed (no hardcoded default, production blocks startup, env credentials honored)
- tests/test_integration.py: test_reset_with_auth_key (skip when key unset) + test_reset_without_auth (400/401/403) — pass
- **No new failures** vs PHASE 3 baseline (diff verified across 9 write-heavy test files)

## Classification
| Item | Class |
|---|---|
| auth.py/security.py implementation | CANONICAL (pre-existing, unwired) |
| auth enforcement | **FIXED** (wired via middleware + startup) |
| /user/teach bypass | PARTIALLY FIXED (auth layer on; pipeline bypass → STEP 5) |
| /adaptations/prune bypass | PARTIALLY FIXED (auth layer on; KG guard bypass → STEP 4) |

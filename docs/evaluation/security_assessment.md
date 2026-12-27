# AEON — Security Assessment

**Status: NOT PRODUCED.** This pass did not perform a security audit. What
follows is what was checked and what was not; it is not an assessment result.

## Checked in this pass (grep / read level only)

- No `exec(` or `eval(` in `backend/core/`; arithmetic uses an AST allow-list
  (`_safe_eval` in `core/cognitive_query_router.py`) that accepts only numeric
  constants and `+ - * / % **` with unary signs.
- `subprocess` appears only in `core/fase518.py` (test governance),
  `core/dcf/ccsf/threat.py`, `core/adaptive/hardware_profiler.py` — not in a
  code-execution path reachable from `/ask`.
- `core/security.py` has a single gated `auth_dev_parity(request)`; the loopback
  bypass requires `AEON_ALLOW_DEV_BYPASS` and a loopback peer.
- `/api/v1/bootstrap/*` is a documented public exemption
  (`core/security.py:46-55`).
- `core/launch_policy.py` documents why the writer lock is a sidecar
  (`os.replace` changes the inode) and why a directory `flock` was rejected
  (measured: not mutually exclusive on this filesystem).

## Not checked (any claim would be invented)

- Prompt injection: untrusted document/KG text reaching an instruction channel.
- Path traversal on upload/scan routes.
- Rate limiting and auth behaviour under load; per-principal budget correctness.
- Secret handling in logs; telemetry payload contents.
- Dependency vulnerability review.
- CORS and security-header correctness against a browser client.
- SQL injection (the persistence layer is JSON files; the SQL question applies
  only to auxiliary stores and was not examined).

## Prerequisite before a security claim

A dedicated pass with: route inventory (47 modules), auth matrix per route,
untrusted-input flow (documents → extraction → KG → answer), and an abuse test
for each write route. Until then the readiness report says
**security: NON VERIFICATA**.

# M7 — RUNTIME / E2E CONTRACT HARDENING — Certified Baseline

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Phase:** M7 (Runtime / E2E Contract Hardening)
**Design:** `recovery/development/M7/00_DESIGN.md`

## Process / Server State (AD-10)

| Item | Status |
| ---- | ------ |
| AEON backend process | STOPPED (no uvicorn/main running) — verified at M7 start and end |
| Frontend | STOPPED (no next dev/start) — verified |
| Certified pre-M7 baseline | IMMUTABLE during M7 — never used as SAVE_PATH by any runtime/test (conftest redirect + subprocess SAVE_PATH isolato) |

## Persistent State — Audit Delta

| Metric | Pre-M7 baseline | Post-M7 | Delta |
| ------ | --------------- | ------- | ----- |
| state.json sha256 (frozen) | `28a4dc2eadffd6f0...` | `28a4dc2eadffd6f0...` | **0 (byte-identical)** |
| manifest sha256 (frozen) | `11de6092fdaa89e7...` | `11de6092fdaa89e7...` | **0 (byte-identical)** |

M7 modifies TEST + DOC ONLY. The persistent state is byte-identical to the
certified pre-M7 baseline. No knowledge change, no schema change, no state
mutation.

## Runtime `backend/state.json` note

- At M7 session start the runtime work artifact had drifted from the M6
  recorded value (`330801e012...` → `d8287569...`) as a side effect of the
  M7.6 production auth probe running before the USERS_FILE/SAVE_PATH isolation
  fix.
- **Finding M7-TEST-002 (fixed in M7):** the production middleware probe in
  `test_m7_auth_roles.py` booted the app with the real `SAVE_PATH`, so on
  shutdown lifespan it persisted to `backend/state.json`. Fixed by redirecting
  `persistence.SAVE_PATH` to a tempdir in the probe.
- After the fix, `backend/state.json` was restored byte-exact to the frozen
  baseline and re-verified byte-exact after the full regression suite.

## M7 Baseline Snapshot

`recovery/development/M7/baseline/`:
- `state.json.m7_baseline` sha256 `28a4dc2eadffd6f0...` (byte-identical to pre-M7)
- `state.json.manifest.m7_baseline` sha256 `11de6092fdaa89e7...`

Because M7 is runtime/contract verification with no state mutation, the M7
baseline snapshot is byte-identical to the pre-M7 certified baseline. The
pre-M6/M4 baseline (`recovery/phase4/baseline/state.json.baseline_live`,
hash `28a4dc2eadffd6f0`) is retained as the historical reference.

## Code Delta (M7)

| Area | Files | Change |
| ---- | ----- | ------ |
| Test M7 — E2E critical | `tests/test_m7_e2e_critical.py` | health/docs/openapi/system + 57 GET critici + mutazioni (work-dir, dcf status, memory consolidate, validation stop, web stop, bootstrap snapshot, lineage list, feedback) |
| Test M7 — /ask | `tests/test_m7_ask_e2e.py` | schema minimo, IT/EN, computational, neural_lm, conversation context, persistenza post-risposta, no-500 |
| Test M7 — error contract | `tests/test_m7_error_contract.py` | 4xx deterministici su input invalidi, error body `{"detail":...}` |
| Test M7 — auth/roles | `tests/test_m7_auth_roles.py` | 5 identità (anon/invalid/user/poweruser/api-key), dcf/start 401/403/200, flusso register/login/me/logout, subprocess production middleware |
| Test M7 — rate limit | `tests/test_m7_rate_limit.py` | contratto M6: same-user/IP, budget indipendenti, GET exempt, path non-api exempt, sliding window |
| Test M7 — realtime | `tests/test_m7_realtime.py` | SSE cognitive/observatory/metrics (generator async), JSON polling state/statistics, inject, no-WS contract |
| Test M7 — cold start | `tests/test_m7_cold_start.py` | subprocess boot: import/health/docs/openapi/ask, shutdown persist(force)+flush, restart restore |
| Test M7 — recovery | `tests/test_m7_recovery.py` | fail-closed senza backup, recovery con backup valido |
| Fix M7 (isolation) | `tests/test_m7_auth_roles.py`, `test_m7_cold_start.py`, `test_m7_recovery.py` | USERS_FILE + SAVE_PATH isolati in tempdir (I-R5/AD-10) — vedi M7-TEST-001/002 |
| Docs M7 | `recovery/development/M7/*.md` | design, API matrix, error matrix, realtime report, auth matrix, post-audit, final report |

No protected file (fase518 `PROTECTED_FILES_BASELINE`) was modified.

## Gate Results

| # | Gate | Result |
| - | ---- | ------ |
| 1 | Server STOPPED (AD-10) | PASS |
| 2 | Pre-M7 baseline SHA-256 intact | PASS (`28a4dc2eadffd6f0`) |
| 3 | M7 test suite (8 file, 136 test) | PASS (136/136) |
| 4 | Full backend suite | **2863 passed**, 2 skipped, 2 xfailed, **0 failed**, coverage 68.60% ≥ 60% |
| 5 | Baseline byte-exact after full suite | PASS |
| 6 | fase518 integrity | PASS (no protected file modified) |
| 7 | Recovery (corrupt state fail-closed) | PASS |
| 8 | Ruff: 0 errori sui file M7 | PASS |
| 9 | Secret scan pulito / frontend tsc exit 0 / Jest 23/23 | PASS |
| 10 | Audit delta: state byte-identical, test+doc-only delta | PASS |

## Conclusion

M7 gate finale all PASS. Il runtime reale di AEON è stato verificato
end-to-end sui contratti: API parity 211/211, error contract 4xx deterministici,
auth/role 401≠403, rate-limit per-utente, SSE + fallback polling, cold-start,
shutdown/persistence (RPO ≤30s + flush), recovery fail-closed. Baseline
immutabile throughout; nuova baseline M7 certificata (byte-identical al
riferimento pre-M7 per assenza di mutazione di stato).
# FINAL_REPORT — M8 SUITE TEST HYGIENE & BASELINE HARDENING

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M7 PASS (`d9002e01`); baseline `28a4dc2eadffd6f0` byte-exact; server STOPPED.

---

## A. Scope

1. TD-011 — isolamento suite-level `core.auth.USERS_FILE`
2. TD-014 — untrack `frontend/tsconfig.tsbuildinfo` + `.gitignore`
3. M8-N1 — isolamento `FileParser.upload_dir`
4. M8-N2 — isolamento `knowledge_gaps.json`
5. M8-N3 — isolamento `telemetry_cache.json`
6. Subprocess isolation gate formalizzato (`m8_isolation.py`)
7. TD-013 — DEFERRED (decisione C)
8. TD-015 — registrato, fuori scope implementativo

## B. Modifiche

- `backend/tests/conftest.py` — redirect import-time di USERS_FILE, upload_dir,
  knowledge_gaps, telemetry (pattern TD-001).
- `backend/tests/m8_isolation.py` (nuovo) — helper di bootstrap per subprocess.
- `backend/tests/test_m8_artifact_isolation.py` (nuovo) — test matrix M8.7.
- `backend/tests/test_m7_{cold_start,recovery,auth_roles}.py` — subprocess su
  helper condiviso (chiude I-T4).
- `.gitignore` — `*.tsbuildinfo`; `frontend/tsconfig.tsbuildinfo` untracked.
- `TECHNICAL_DEBT_REGISTER.md` — TD-011/014 RISOLTO, TD-013 DEFERRED, TD-015 OPEN.

**Nessuna modifica al codice applicativo; comportamento production invariato.**

## C. Test

- Backend: **2870 passed / 0 failed** (2 skipped, 2 xfailed), coverage **68.61%**.
- M8 matrix (A–F): USERS_FILE, upload_dir, knowledge_gaps, telemetry, subprocess
  gate, baseline immutability — **tutti PASS** (REAL SHA BEFORE == AFTER).
- Frontend: **23/23**; TypeScript: **PASS** (exit 0).
- Ruff: **PASS**; secret scan: **PASS**; fase518: **85 passed**.

## D. Artifact matrix pre/post

| Artifact | Pre | Post | Stato |
|----------|-----|------|-------|
| `state.json` | `28a4dc2e…` | `28a4dc2e…` | invariato |
| `state.json.manifest` | `11de6092…` | `11de6092…` | invariato |
| `data/users.json` | `76ec5348…` | `76ec5348…` | invariato |
| `data/knowledge_gaps.json` | `16e62507…` | `16e62507…` | invariato |
| `data/telemetry_cache.json` | `98af051e…` | `98af051e…` | invariato |
| `uploads/` | 203 | 203 | invariato |

Nessun UNEXPECTED. Contaminazione pre-M8 documentata (non riprodotta).

## E. Subprocess gate

PASS — helper condiviso `m8_isolation.isolate()` installa SAVE_PATH/USERS/
ASSET/knowledge_gaps/telemetry/upload prima di `import main`; 4 subprocess
app-boot conforme; nessun orfano; nessun listener residuo.

## F. Baseline verification

`shasum -a 256 backend/state.json backend/state.json.manifest` =
`28a4dc2eadffd6f0…` / `11de6092fdaa89e7…` byte-exact pre/post suite. Server
STOPPED per tutto il ciclo.

## G. TD status

- **TD-011 = RISOLTO** — conftest redirect `USERS_FILE`; `data/users.json`
  immutato.
- **TD-014 = RISOLTO** — untrack + gitignore; `tsc --noEmit` PASS; working tree
  pulito dal rumore.
- **TD-013 = DEFERRED** — decisione C (behavioral gap, non hygiene).
- **TD-015 = OPEN** — `RateLimitStore` unwired, fuori scope M8.

## H. Rollback

Revert a file unico per conftest/helper/test; `git restore --staged` per
tsbuildinfo + rimozione riga `.gitignore`; baseline mai toccata (restore
byte-exact disponibile da `recovery/phase4/baseline/`).

## I. Server / git

- Server: **STOPPED**; listener 8000/3000 liberi; nessun processo AEON.
- Git: commit atomico `M8: harden test artifact isolation` (M8.13).

**VERDICT: PASS.**
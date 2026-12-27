# PHASE 4 — STEP 21: LEGACY REMOVAL ASSESSMENT

Date: 2026-08-14

Objective: determine, per master prompt §21, which legacy artifacts can be
removed safely and which must be kept (with documented rationale). Rule from
STEP 1 gap matrix: "do NOT delete without proof; verify no caller via import
graph."

## Artifact-by-artifact decision

| Artifact | Live? | Proof | Decision |
|----------|-------|-------|----------|
| `api/routes.py` (monolithic, 4591 lines) | DEAD | `main.py:12 from api.routes import router` resolves to package `api/routes/__init__.py`; no import of the module file anywhere in core/ api/ main.py tests/; only mention is `fase516.py:372-377` which documents it as "shadowed by the active package" | **KEEP as documented dead artifact.** No caller exists; deleting gains nothing and loses historical record. Not a live writer (its direct KG writes unreachable). |
| `api/_routes_legacy.py` (live router, 193KB) | LIVE | `api/routes/__init__.py:42 from api._routes_legacy import router as legacy_router`; `test_route_registration.py:16` imports it; registered under same router with dedup (OpenAPI hides duplicate ops) | **KEEP.** It IS the live implementation for legacy endpoints; only the /api/v1 paths it publishes are reachable. Removing it would delete 200+ routes. |
| `aeon_core/` (181 files) | LIVE (2 integrations) | state_manager.py:692 EthicalCore; file_import_integration.py:25-34 ImportPipeline | **KEEP** (STEP 14). |
| `backend/observatory.db` | DEAD (0 rows, no code) | no code/docs reference; observatory state in state.json | **KEEP as LEGACY artifact** (STEP 20) — harmless empty file; do not populate. |
| Separate stores (dcf/ccsf/acos/adaptive/gap) | LIVE (isolated) | write their own files, never SAVE_PATH | **KEEP**, documented isolated stores (G2). |

## Import-graph proof for api/routes.py

- `grep "from api.routes import"` in main.py → `router` (package). 
- `grep "import routes|from api import routes|api.routes.routes"` → empty
  except fase516 audit comment.
- `grep in tests/` → empty.
- Python resolution: `from api.routes import router` matches the package
  first (module `api/routes.py` is shadowed). Confirmed via route
  registration test set which passes with the modular routers.

## Conclusion

**Nothing is removed in STEP 21.** Every candidate is either live
(`_routes_legacy.py`, aeon_core, separate stores) or a documented dead/legacy
artifact (`api/routes.py`, `observatory.db`) whose removal would be
destructive without benefit. The 39 legacy tests are NOT deleted — they are
migrated to the canonical pipeline in STEP 22 (gap matrix G1). This honors
the master prompt's "no artificial green, no deletion without proof"
constraints.

## Classification
| Item | Status |
|------|--------|
| Legacy removal | NO-OP (all artifacts verified live or documented-dead) |
| Import-graph proof for api/routes.py | VERIFIED |
| _routes_legacy.py live | VERIFIED |
| No legacy production writer (INV-16 input) | VERIFIED |
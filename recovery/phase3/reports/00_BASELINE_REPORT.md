# PHASE 3 — STEP 0: BASELINE REPORT

Date: 2026-08-14

## Git state
- Branch: `main`, HEAD `d58c8d4f` (feat: neural observatory + Graphics cognitive tab)
- Huge untracked worktree: 469 meaningful changed/untracked files (excluding pycache/.coverage)
  - ~160+ untracked `backend/core/*.py`, ~90 untracked tests, ~181 files in `aeon_core/`
- PHASE 2/2.5 files present: `core/persistence_safety.py`, `tests/test_phase2_persistence_safety.py`, `tests/test_state_restore_resilience.py`, `recovery/phase2/`, `recovery/phase2_5/` (RUNTIME_VERIFICATION_REPORT PASS WITH WARNINGS)
- Pre-existing ruff issues in `persistence.py`/`state_manager.py` (F821/F841/I001) — documented PHASE 2, untouched.

## Persistent state (NOT modified during baseline)
- `state.json`: hash `b72a5247dcb6c56e` (1.16 MB), `_meta.schema_version=2`, `state_version=2`
- Cognitive counts: nodes 0, edges 0, candidates 0, consolidated 0, ephemeral 0 (VALID_EMPTY)
- `state.json.manifest.json`: hash `9f8e3910ad44f117`
- Protected backups (hashes unchanged from PHASE 2.5):
  - `state.json.bak.1783707990` `062ec4625bbe313e`
  - `state.json.bak.1783715491` `0d75b4e90e1c6e97`
  - `state.json.bak.1786541308` `4e28b41a65e0f7ab` (knowledge-rich 12-08: 1352/1306/2000/817/50)
- `state.json.recovery_artifacts.json`: 3 protected hashes

## Test baseline (full suite)
```
2477 collected, 2434 passed, 39 failed, 2 skipped, 2 xfailed in 102.34s
```

### Failure classification (39 total)
All failing tests are **untracked worktree tests** (pre-existing, not created/modified by PHASE 2/2.5). Dominant cause: `PermissionError: KG write denied` — tests performing **direct KG writes bypassing KAE**, now correctly rejected by the write-guard (`enhanced_knowledge_graph.py:221`). These are legacy-bypass tests, directly in scope for PHASE 3 STEP 4 (I-04 KG bypass elimination).

| File | Count | Nature |
|---|---|---|
| test_knowledge_retrieval_correction.py | 9 | canonical concept resolution, KG queries |
| test_knowledge_count.py | 6 | KG write denied during test setup |
| test_relation_quality_gate.py | 5 | safe_add_node/edge direct KG writes |
| test_fase518_release_candidate.py | 3 | release candidate invariants |
| test_self_knowledge_ranking.py | 2 | ranking answer sections |
| test_router_response_states.py | 2 | router response states |
| test_quality_contract.py | 2 | safe_add_node/edge direct KG writes |
| test_self_queries.py | 1 | router domain query |
| test_observatory_system_events.py | 1 | health endpoint crypto event |
| test_no_silent_except.py | 1 | silent except pass remains |
| test_knowledge_explanation_routing.py | 1 | known concept routing |
| test_integration.py | 1 | integration |
| test_health_checks.py | 1 | health endpoint compatibility |
| test_graph_response_engine.py | 1 | graph response engine |
| test_fase53_legacy_bypass_inventory.py | 1 | legacy bypass inventory |
| test_fase52_adapters.py | 1 | adapters |
| test_fase510_cutover_preparation.py | 1 | cutover preparation |

### Key observation
The 39 failures are dominated by tests that attempt **direct KG mutation** (legacy bypass). Under PHASE 3 mandates (KAE single gateway, INV-10 KG write guard, INV-01 KAE gateway), these tests encode pre-refactoring behavior. They must be **migrated to the canonical pipeline (Candidate → Validation → KAE → authorized_write)**, not deleted, and not made to bypass the guard.

## Safety record
- No persistent state modified during baseline.
- All 3 protected backup hashes unchanged.
- Server not running (port 8000 free, per PHASE 2.5 end state).

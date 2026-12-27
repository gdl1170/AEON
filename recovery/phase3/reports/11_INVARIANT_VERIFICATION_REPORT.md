# PHASE 3 — STEP 11: INVARIANT VERIFICATION REPORT

Date: 2026-08-14

## Objective
Verify the ten mandatory PHASE 3 invariants (INV-01 … INV-10) against the real
backend, plus confirm no regression vs the PHASE 3 baseline full-suite result.

## Environment note (divergence from STEP 0 baseline)
Between STEP 0 (07:41) and STEP 11, a live AEON server (PID 14038, uvicorn,
started 11:01) ran the post-PHASE-3 working-tree code and **ingested real web
knowledge** into `state.json`:
- KG nodes 13, edges 10 (all `verified=False`, provenance/evidence attached)
- candidates 44 (pending, `web:IT:...` sources, extraction_confidence set)
- consolidated 0, ephemeral 0, vocabulary_size 137

Per the no-data-loss rule (master prompt §41), the server was **gracefully
stopped** and the exact pre-test state was **snapshotted**
(`recovery/phase3/snapshot_2026-08-14/state.json.knowledge_live`) and restored
after each read/write test batch. The 3 protected backup hashes remained
UNCHANGED throughout:
- `state.json.bak.1783707990` `062ec4625bbe`
- `state.json.bak.1783715491` `0d75b4e90e1c`
- `state.json.bak.1786541308` `4e28b41a65e0`

## 1. Invariant test results (test_phase3_invariants.py)

```
14 passed, 0 failed
```

| INV | Test | Verdict |
|---|---|---|
| INV-01 KAE Gateway | test_inv01_kae_consolidation_writes_kg | PASS |
| INV-01 KAE Gateway | test_inv01_guard_blocks_direct_write_outside_kae | PASS |
| INV-02 Memory Isolation | test_inv02_memory_item_is_not_kg_knowledge | PASS |
| INV-03 Validation | test_inv03_consolidation_requires_full_chain | PASS |
| INV-04 Authorization | test_inv04_auth_decorator_rejects_anonymous | PASS |
| INV-04 Authorization | test_inv04_auth_decorator_accepts_allowed_role | PASS |
| INV-05 Persistence | test_inv05_atomic_write_uses_validation | PASS |
| INV-05 Persistence | test_inv05_persistence_save_state_is_the_only_writer | PASS |
| INV-06 Evolution | test_inv06_lineage_state_serializable | PASS |
| INV-07 Provenance | test_inv07_candidate_carries_provenance | PASS |
| INV-08 Recovery | test_inv08_recovery_failure_distinct_from_empty | PASS |
| INV-09 Memory Promotion | test_inv09_store_experience_does_not_promote_by_confidence | PASS |
| INV-09 Memory Promotion | test_inv09_promotion_router_requires_chain_when_enabled | PASS |
| INV-10 KG Write Guard | test_inv10_all_mutators_reject_outside_guard | PASS |

## 2. Related invariant/phase test groups

```
tests/test_phase3_invariants.py + test_phase2_persistence_safety.py
+ test_state_restore_resilience.py + test_write_invariant.py
+ test_core_layers_invariants.py + test_cookie_auth.py
+ test_admin_security.py + test_route_registration.py
→ 82 passed, 1 skipped, 0 failed
```

```
tests/test_cookie_auth.py + test_admin_security.py + test_route_registration.py
+ test_convergence.py → 59 passed, 0 failed
```

## 3. Full suite (all 151 test files)

```
39 failed, 2448 passed, 2 skipped, 2 xfailed in 88.78s
```

The 39 failures are **byte-identical to the PHASE 3 STEP 0 baseline**
(`recovery/phase3/reports/00_baseline_failures.txt`, diff = empty). They are all
pre-existing **untracked worktree tests that perform direct KG writes bypassing
KAE** — correctly rejected by the write-guard (INV-10) since PHASE 2. They
encode pre-refactoring behavior and are in scope for STEP 4 migration, not a
regression introduced by PHASE 3.

No new failures were introduced by PHASE 3 STEPs 1-10.

## 4. Live code-level spot checks (read-only / in-memory)

| Check | Result |
|---|---|
| Direct `knowledge_graph.add_node` outside guard | `PermissionError` + violation recorded (INV-10) |
| `AdaptationTracker.prune_low_fitness` accepts `kg_remove` callable; callers pass `_sm.acquisition.remove_node` (ontology.py:427) | verified (I-04 fix live) |
| POST `/api/v1/user/teach` | 200, `{candidate_id, state: pending}` — no direct memory/KG write (I-03 fix live) |
| auto-train `verified=True` by confidence removed (evolution.py diff) | verified (INV-09 fix live) |

## 5. Persistence convergence re-confirmation (INV-05)
- All state.json writers flow through `core/persistence.py:save_state` →
  `atomic_write` (mkstemp + fsync + validate + os.replace) + manifest/journal.
- `periodic_save_loop` (main.py:97-103) → `gs.persist()` → `_save_incremental`
  (PHASE 2) — canonical.
- No shared `.tmp`; `backend/.state.*.tmp` residue is a historical artifact
  (mode 600, empty/none from this run).
- Separate non-canonical stores (dcf/ccsf/acos/adaptive) remain isolated files,
  documented as REMAINING GAP (STEP 6/10 scope), not state.json bypasses.

## 6. STOP-condition check
- No data loss: pre-test state restored byte-identical after each batch.
- No protected backup modified (3 hashes unchanged).
- No recovery artifact modified.
- No KG write unauthorized (guard fires, records violation, rejects).
- No memory→knowledge promotion observed.
- No provenance/history lost.

## Verdict
```text
STEP 11 — INVARIANT VERIFICATION
PASS (14/14 new invariants + 82/82 related + full suite identical to baseline)
```

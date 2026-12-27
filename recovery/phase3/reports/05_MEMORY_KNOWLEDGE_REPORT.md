# PHASE 3 — STEP 5: MEMORY ≠ KNOWLEDGE ENFORCEMENT (I-03)

Date: 2026-08-14

## Objective
Enforce `MEMORY != KNOWLEDGE` (INV-02) and `MEMORY CANNOT BECOME VERIFIED KNOWLEDGE THROUGH CONFIDENCE ALONE` (INV-09). Block any promotion not flowing through Candidate → Validation → KAE → authorized_write.

## Confusions found
| Location | Behavior | Class | Status |
|---|---|---|---|
| **api/routes/evolution.py:341-350 (auto-train)** | set `item.verified = True` on all memory items with confidence > 0.6 | INV-09 VIOLATION | **FIXED** |
| **api/routes/state.py:883 (/user/teach)** | direct `memory.store(item)` bypassing candidate/validation/KAE | I-03 BYPASS + broken | **FIXED** |
| evolutionary_memory.store_experience:540 | `verified = error < 0.2` | memory-level flag (not KG) | GATED (documented) |
| evolutionary_memory.consolidate:253 / advanced_consolidation | sets verified=True after `_promotion_router.verified_promotion_allowed` gate | memory promotion, KG-isolated | GATED |
| cognitive_learning_controller.promote_knowledge:201 | `verified=True` on VALIDATED promotion | memory-level, explicit endpoint | GATED (memory only, no KG) |
| conversation_knowledge_router / file_knowledge_router | legacy `consolidated.add` | flag-gated (default OFF) | GATED |

## Fix 1 — auto-train (evolution.py)
Removed the block that set `verified=True` on consolidated/ephemeral memory items by confidence. Memory stays memory; verification only results from the canonical chain. The auto-train loop still stores experiences and runs learning; it no longer silently promotes memory to verified knowledge.

## Fix 2 — /user/teach (state.py)
The endpoint was **broken** (500: `KnowledgeItem.__init__() got an unexpected keyword argument 'metadata'`) and, when it did store, wrote directly to memory bypassing the pipeline. Rewritten:
1. Preferred path: `acquisition.submit_statement(...)` → candidate enters canonical pipeline as **pending** → Validation → KAE → KG. Returns `{status: ok, candidate_id, state: pending}`. Nothing written to memory or KG directly.
2. Fallback (no acquisition engine): store as explicit observation (`knowledge_state="observation"`, NOT verified) via `store_experience_raw`.

Verified: endpoint now returns 200 with `candidate_id` + `state: pending`; no KG write occurs (candidate stays pending).

## What was NOT changed (deliberately)
- `evolutionary_memory` verified flags remain (memory-level; the write-guard prevents memory from reaching KG; existing tests `test_memory_not_equal_consolidation` already prove memory.consolidated ≠ KnowledgeState.consolidation).
- Feature gates (`MEMORY_ENABLED`, promotion router) kept as-is — they default OFF (legacy) but the router's KNOWLEDGE mode already requires the full chain when enabled.

## Test results
- test_route_registration.py: 3 passed
- /user/teach now returns 200 (was 500)
- Candidate isolation verified: pending candidate, no KG mutation

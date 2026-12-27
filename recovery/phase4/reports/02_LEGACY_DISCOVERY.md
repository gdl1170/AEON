# PHASE 4 — STEP 2: LEGACY DISCOVERY (RE-SCAN)

Date: 2026-08-14

Re-scanned all legacy/deprecated/bypass/direct-write/memory-promotion paths in
the current working tree (post-PHASE 3). Full CALLER → FUNCTION → MUTATION →
PERSISTENCE reconstruction.

## A. Direct KG mutators (nodes/edges/properties/verification)

| # | Caller | Function | Guard? | Class |
|---|--------|----------|--------|-------|
| 1 | KAE (all acquire/ingest/consolidate/remove paths) | `authorized_write()` context | YES | CANONICAL |
| 2 | `graph_ingestion.safe_add_node/safe_add_edge/safe_add_fact` | `kg.add_node/add_edge` | called only inside KAE `authorized_write` or explicit context | CANONICAL (layer) |
| 3 | `knowledge_consolidation.update_node/boost` | `kg.set_consolidation/register_source/add_example` | `with authorized_write()` | CANONICAL |
| 4 | `persistence.py:1914,1954` KG restore | `kg.add_node/add_edge` | `with authorized_write()` (1886-1888) | CANONICAL (restore) |
| 5 | `adaptation_memory.prune_low_fitness` | `knowledge_graph.remove_node` fallback | callers pass `kg_remove=KAE.remove_node`; direct fallback fail-closed | CANONICAL (fixed in PHASE 3) |
| 6 | `api/routes.py` monolithic (routes.py:3725-3789) | direct `add_node/add_edge` | never imported (dead) | DEAD |
| 7 | `test_*.py` (39 legacy tests) | direct `kg.add_node/add_edge` in fixtures | guard blocks → PermissionError | TEST-ONLY (needs migration, STEP 22) |

## B. Memory → verified/knowledge promotion paths

| # | Path | Gate | Class |
|---|------|------|-------|
| 1 | `evolutionary_memory.consolidate/advanced_consolidation` `verified=True` | `_promotion_router.verified_promotion_allowed` (OFF→legacy; ON→full chain required) | GATED |
| 2 | `cognitive_learning_controller.promote_knowledge` `verified=True` | explicit VALIDATED target endpoint, memory-level only | GATED |
| 3 | `memory_promotion_router.promote` | `promotion_allowed` KNOWLEDGE mode requires chain | GATED |
| 4 | `file_knowledge_router.store_chunk` `verified=True` | `consolidation_allowed()` flag (default OFF→legacy) | GATED |
| 5 | `conversation_knowledge_router` `consolidated.add` | flag-gated (default OFF) | GATED |
| 6 | `evolution.py /evolution/auto-train` | PHASE 3 fix: NO `verified=True` by confidence | FIXED |
| 7 | `state.py /user/teach` | canonical pipeline (submit_statement → pending); fallback = observation, not verified | FIXED |
| 8 | `reasoning_memory.record` `verified=True` | KAE-only `record_reasoning`; inference chain, not KG | CANONICAL (acquisition) |

No `Memory → confidence → verified=True → Knowledge/KG` path exists without
Candidate → Validation → KAE (INV-09 holds).

## C. Persistence writers

| # | Writer | Persistence | Class |
|---|--------|-------------|-------|
| 1 | `persistence.save_state` (all state.json) | `atomic_write` + manifest/journal | CANONICAL |
| 2 | `main.py` periodic_save_loop, scheduled_scan_loop, shutdown | → `gs.persist()` → save_state | CANONICAL |
| 3 | ~80 route-level `_persist()`/`bg_persist()` | → `_sm.persist()` → save_state | CANONICAL |
| 4 | `state_manager.persist()` + `aeon-persist` thread | → save_state | CANONICAL |
| 5 | dcf_state.json / ccsf_state.json / acos_state.json | dedicated files, non-atomic | SEPARATE STORE (isolated) |
| 6 | gap store, gzip archive, cognitive_algebra `_save_state` | dedicated files | SEPARATE STORE (isolated) |
| 7 | `api/routes.py` | never imported | DEAD |

## D. Background workers (INV-15 audit)

| Worker | KG write outside KAE? | State write path |
|--------|----------------------|------------------|
| `main.py` periodic_save_loop | none (pure persist) | CANONICAL |
| `main.py` scheduled_scan_loop | scanner store callback → `store_web_knowledge` → KAE submit_candidate/validate | CANONICAL |
| `cognitive_runtime` continuous/sleep/evolution/heartbeat loops | none (read-only bridge logic) | no writes |
| `cognitive_fabric` tick/snapshot/worker loops | none (no KG refs) | — |
| `observatory_neural` SSE loops | none (keepalive fanout) | — |
| `perception._scan_loop` | none found | — |
| `kacf_orchestrator._cycle_loop` | `run_periodic_maintenance` (must verify) | — |
| `state_manager` aeon-persist thread | none | CANONICAL |

## E. Legacy files / dead code

| Item | Status |
|------|--------|
| `api/routes.py` (191KB monolithic) | DEAD (shadowed by package) — keep as documented artifact |
| `api/_routes_legacy.py` | registered, first-match-wins; only 3 routes live; persistence canonical |
| Separate stores (dcf/ccsf/acos/adaptive/gap/algebra) | ACTIVE SEPARATE STORES (isolated files, not state.json) |
| `aeon_core/` full stack | PARALLEL LIBRARY (2 live integrations: ethics, import) |

## Conclusion

No NEW bypass, no new memory→knowledge promotion, no new persistence bypass
appeared since PHASE 3. The 39 legacy tests remain the single actionable
test-path item (STEP 22 migration). Separate stores remain isolated and
documented. `kacf_orchestrator._cycle_loop` → `run_periodic_maintenance` must
be audited for KG writes in STEP 3/17.
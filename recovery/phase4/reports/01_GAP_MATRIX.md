# PHASE 4 — STEP 1: PHASE 3 GAP VERIFICATION MATRIX

Date: 2026-08-14

Source: `recovery/phase3/reports/FINAL_REPORT.md` section M (Remaining Gaps),
cross-checked against the current working tree (verified before any change).

Legend: FIXED / VERIFIED / PARTIALLY FIXED / NOT FIXED / OUT OF SCOPE

| ID | Problem (PHASE 3 M) | State PHASE 3 | State real (re-checked) | File | Component | Risk | Proposed action | Test required |
|----|--------------------|---------------|--------------------------|------|-----------|------|-----------------|---------------|
| G1 | 39 legacy-bypass tests (direct KG writes) | PARTIALLY FIXED | CONFIRMED — still 39 failing, byte-identical to baseline; all direct `kg.add_node/add_edge` rejected by INV-10 guard | tests/test_knowledge_count.py, test_relation_quality_gate.py, test_quality_contract.py, test_self_*.py, etc. | test suite | MEDIUM | Migrate tests to canonical pipeline: fixture graphs via `authorized_write()`/KAE, or assert guard rejection where that is the intent. Not delete, not weaken guard | full suite + INV-11..18 |
| G2 | Separate non-canonical stores (dcf/ccsf/acos/adaptive) | NOT FIXED (out of PHASE 3 scope) | CONFIRMED — code writes `data/dcf/*`, `data/acos_state.json`, gzip archive, gap store, cognitive_algebra `_save_state` | core/dcf/distributed_cognition_engine.py:485-501, core/dcf/ccsf/engine.py:199-219, core/acos/acos.py:40-42, core/knowledge_gap_store.py, core/adaptive/memory_tiers.py, core/cognitive_algebra_engine.py | separate stores | LOW (isolated, no state.json) | Verify none writes state.json; document as isolated sub-system stores; add negative test that they never touch SAVE_PATH | INV-12 (persistence) |
| G3 | `api/routes.py` monolithic dead code | NOT FIXED | CONFIRMED DEAD — `main.py:12 from api.routes import router` resolves to package `api/routes/__init__.py`; no live import of monolithic file; its direct KG writes (routes.py:3725-3789) unreachable | api/routes.py | legacy artifact | LOW | Keep as documented legacy artifact (never imported); do NOT delete without proof; verify no caller via import graph | route registration test |
| G4 | `aeon_core/` full parallel stack | NOT FIXED | CONFIRMED — 2 live backend integrations (EthicalCore in state_manager, ImportPipeline in file_import_integration); `AeonCore` full stack only used by root tests | aeon_core/ | parallel library | LOW | Keep (deleting breaks runtime); contract: backend core/ is canonical; aeon_core cannot write backend cognitive state | INV-16 |
| G5 | concept_formation writes same label to ontology + KG (no reconciliation) | NOT FIXED | CONFIRMED — concept_learning_engine.py:482 adds to OntologyEngine AND :505-557 ingests to KG via KAE | core/concept_learning_engine.py:470-557 | duplication | MEDIUM | Assess: OntologyEngine is separate parallel store; KG write is via KAE (canonical). Optionally add reconciliation check or document as dual-store design. NOT removing either store | INV-11 + KG convergence |
| G6 | OntologyEngine has no write guard | NOT FIXED | CONFIRMED — no `_check_write`/guard in ontology_engine.py | core/ontology_engine.py | parallel store | LOW | Document it is not the canonical KG; KG guard already prevents bypass. Add INV-13 semantic separation test (ontology ≠ KG) | INV-13 |
| G7 | `state_version` resets per process | OUT OF SCOPE (PHASE 3) | CONFIRMED — `_state_version_counter` is module-global starting at 0 each process (persistence.py:83); not loaded from disk; manifest records it | core/persistence.py:83,930-947 | state version | MEDIUM | STEP 19: decide PROCESS vs PERSISTENT. Fix: persist monotonic version, or document as process-local journal counter. Add restart/recovery/concurrent tests | INV-14 + restart test |
| G8 | `observatory.db` empty/schema-only | OUT OF SCOPE (PHASE 3) | CONFIRMED — 5 tables, 0 rows; observatory state lives in state.json | observatory.db | observatory | LOW | STEP 20: classify DOCUMENTATION ONLY / LEGACY / OPTIONAL; correct docs if needed; do not populate artificially | — |
| G9 | `loky` semaphore warning at shutdown | OUT OF SCOPE | cosmetic (W4) | — | joblib | LOW | Document, not a code defect | — |

## Additional PHASE 4 target areas (from master prompt STEP 1-28)

| ID | Area | Current state (verified) | Action |
|----|------|--------------------------|--------|
| A1 | KAE single gateway (INV-11) | KAE `_consolidate`/ingest_* are sole KG writers; `authorized_write` gates; adaptation prune fixed via `kg_remove` | Add INV-11 explicit test enumerating all production KG writers |
| A2 | Single persistence path (INV-12) | All state.json writes → save_state → atomic_write | Add INV-12 negative test that separate stores never write SAVE_PATH |
| A3 | Semantic separation (INV-13) | Information/Candidate/Knowledge/Memory distinct types | Add INV-13 test asserting distinct classes + no interchange |
| A4 | Evolution lineage (INV-14) | lineage/bootstrap/capability now serialized | Add INV-14 test that persisted evolution state references predecessor |
| A5 | Background bypass (INV-15) | periodic_save_loop, scheduled_scan_loop, cognitive_runtime cycle, observatory_neural loop | Audit each worker for KG writes outside KAE; add INV-15 |
| A6 | No legacy production writer (INV-16) | api/routes.py dead; separate stores isolated | Add INV-16 test |
| A7 | KnowledgeState integrity (INV-17) | KnowledgeState read-only builder; consolidation gate requires full chain | Add INV-17 test |
| A8 | Representation consistency (INV-18) | GraphNode canonical; no silent replacement | Add INV-18 test |

## Conclusion

No PHASE 3 FIXED item shows a concrete regression. The PARTIALLY FIXED / NOT FIXED
items are all re-confirmed in the current code. PHASE 4 focuses on:
1. Migrating the 39 legacy-bypass tests to the canonical pipeline (STEP 22).
2. Adding invariants INV-11..INV-18 (STEP 34).
3. Resolving the state_version semantics (STEP 19).
4. Classifying observatory.db (STEP 20).
5. Negative/security tests (STEP 23).
6. Runtime verification, snapshot/restore, full suite (STEP 25-28).
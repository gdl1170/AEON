# PHASE 3 — STEP 1: ARCHITECTURE + WRITER INVENTORY

Date: 2026-08-14

## A. Architecture Map — canonical cognitive chain

Verified pipeline (matches PHASE 2/2.5 findings):

```
Extraction (knowledge_extraction.py, web_ingestion.py, file_knowledge_pipeline.py)
   ↓
CandidateKnowledgeStore (candidate_knowledge.py: pending→validated|rejected|conflicting|obsolete)
   ↓
ValidationPipeline (validation_pipeline.py)
   ↓
KAE (knowledge_acquisition_engine.py: submit_candidate 235, validate_candidate 470)
   ↓
authorized_write (KAE:79-87) — single gateway, installs KG write-guard (KAE:118-120)
   ↓
KnowledgeGraph (enhanced_knowledge_graph.py, guard _check_write 204-225)
   ↓
KnowledgeState / consolidation (knowledge_consolidation.py, cognitive_runtime.py)
   ↓
Memory / cognitive state (evolutionary_memory.py, episodic_memory.py)
```

### Component ownership matrix
| Domain | Primary module | Persistent state |
|---|---|---|
| Extraction | core/knowledge_extraction.py, web_ingestion.py, file_knowledge_pipeline.py | candidates via KAE |
| Candidate | core/candidate_knowledge.py | state.json (candidate_knowledge) |
| Validation | core/validation_pipeline.py, concept_validation_layer.py | state.json |
| KAE | core/knowledge_acquisition_engine.py | state.json (KAE module) |
| Knowledge Graph | core/enhanced_knowledge_graph.py | state.json (knowledge_graph) |
| Knowledge State | core/knowledge_state.py | derived/builder (read-only) |
| Memory | core/evolutionary_memory.py, episodic_memory.py | state.json (evolutionary_memory) |
| Evolution | core/evolutionary_memory.py, evolution_controller.py, cognitive_runtime.py | state.json |
| Persistence | core/persistence.py:save_state (946) + persistence_safety.py | state.json + manifest + backups |
| Authorization | core/auth.py, core/security.py | **ENFORCED NOWHERE** |

## B. Write Path Map — all state writers

### B.1 state.json writers (CANONICAL — all via _sm.persist() → persistence.py:save_state)
| writer | trigger | persistence_safety | class |
|---|---|---|---|
| main.py:72-78 periodic_save_loop (gs.persist, ~3s) | background | YES | CANONICAL |
| main.py:40-69 scheduled_scan_loop | background | YES | CANONICAL |
| state_manager.persist (1083) + aeon-persist thread (1168) | on-demand | YES | CANONICAL |
| api/routes/*.py `_persist()`/`bg_persist()` (~80 sites) | after mutation | YES | CANONICAL |
| main.py:99 shutdown gs.persist() | shutdown | YES | CANONICAL |

Secondary stores (NON state.json, NOT canonical atomic):
| writer | file | class |
|---|---|---|
| dcf/distributed_cognition_engine.py:485-501 | dcf_state.json (non-atomic) | SEPARATE STORE |
| dcf/ccsf/engine.py:71/198-213 | ccsf_state.json | SEPARATE STORE |
| acos/acos.py:190-270 | acos_state.json | SEPARATE STORE |
| knowledge_gap_store.py:114 | gap store | SEPARATE STORE |
| adaptive/memory_tiers.py:197-209 | gzip archive | SEPARATE STORE |
| cognitive_algebra_engine.py:335-426 | _save_state | SEPARATE STORE |

### B.2 KG writers
**CANONICAL (via KAE authorized_write / _sm.acquisition):**
- KAE _consolidate 576-603, ingest_node 739-768, ingest_edge 770-807, ingest_fact 809-836, consolidate_node 838-861, remove_node 906-914, remove_edge 916-924
- knowledge_consolidation.py:93-109, concept_learning_engine.py:505-560, kacf_engine.py:611-630
- persistence.py KG restore 1875-1954 (wrapped authorized_write 1886-1888)
- API: ontology.py:185/209/249/256, _routes_legacy.py:3740/3767/3813/3820 (all _sm.acquisition.*)

**BYPASS (guard-blocked, raises PermissionError):**
- **core/adaptation_memory.py:227** `knowledge_graph.remove_node(tid)` in prune_low_fitness — reached via prune endpoints (ontology.py:421-428, _routes_legacy.py:3986) WITHOUT authorized_write. **PRIMARY LIVE BYPASS** (I-04).

**DEAD CODE (shadowed, not live):**
- api/routes.py (191KB monolithic) — shadowed by api/routes/ package. Direct KG writes at routes.py:3725-3789 are dead.

### B.3 Memory writers
| writer | behavior | class |
|---|---|---|
| evolutionary_memory.store_experience (523-547) | verified=error<0.2 at 540 | LEGACY (memory only) |
| evolutionary_memory.consolidate (242-256) | verified_promotion_allowed gate, verified=True 253 | GATED |
| evolutionary_memory.advanced_consolidation (258-290) | verified 274/280 | GATED |
| memory_promotion_router.promotion_allowed (144-207) | KNOWLEDGE mode requires kg_verified chain | GATED |
| cognitive_memory_router (103-140) | consolidation_allowed gate | GATED |
| cognitive_learning_controller.promote_knowledge (174-210) | **verified=True 201, confidence boost 200** | RISK (I-03) |
| conversation_knowledge_router.store_item (143-185) | LEGACY consolidated.add 162 | LEGACY |
| file_knowledge_router.py:104-120 | LEGACY_CHUNK_CONFIDENCE 0.8 | LEGACY |
| api/routes/state.py:883 /user/teach | **direct memory.store bypassing candidate/validation/KAE** | HIGH RISK (I-02/I-03) |

### B.4 Background workers
- main.py periodic_save_loop (72-78), scheduled_scan_loop (40-69)
- cognitive_runtime.py:start 394-409 (continuous cycle, consolidation 520-531, learning cycle 620-652)
- cognitive_fabric.py _tick_loop 512, _snapshot_loop 520-526
- observatory_neural.py:121/184 while True
- perception.py _scan_loop 108-134
- state_manager.py aeon-persist thread 1168
- ask.py:456 bg_persist BackgroundTasks

### B.5 Import paths
- file_import_integration.py _feed_to_knowledge_graph 99-178: uses acquisition.ingest_node/ingest_edge (CANONICAL), fallback authorized_write+safe_add (authorized)
- _feed_concepts_to_ontology 64-96: OntologyEngine (not KG)
- NO live shared temp file (persistence_safety.atomic_write uses mkstemp)

## C. API surface (668 live routes under /api/v1)
- Auth implemented (core/auth.py JWT+cookie, core/security.py API-key) but **ENFORCED NOWHERE** — 666/668 endpoints have zero auth. require_role/verify_api_key are dead code.
- HIGH-RISK mutating endpoints: POST /user/teach (state.py:883 direct memory.store), /reset, /kacf/*, /evolution/auto-train, KG prune.
- Feature gates: KNOWLEDGE_PIPELINE_*_ENABLED default OFF (legacy behavior dominant), DCF_* default ON.
- Legacy: _routes_legacy.py registered (shadowed except 3 routes: /validation/snapshots, /validation/snapshot/{id}, /test-body); api/routes.py never imported.

## Key classifications (BYPASS / LEGACY / DUP / DEAD)
1. **BYPASS**: adaptation_memory.py:227 remove_node without authorized_write (guard-blocked, live endpoint) — FIX IN STEP 4
2. **BYPASS**: POST /user/teach direct memory.store — bypasses candidate/validation/KAE — FIX IN STEP 3/5
3. **LEGACY**: api/routes.py monolithic — DEAD (shadowed) — document, do not touch
4. **LEGACY**: conversation_knowledge_router / file_knowledge_router consolidated.add paths — GATED (default OFF)
5. **DUPLICATE/SEPARATE**: dcf/ccsf/acos/adaptive stores — distinct non-canonical persistence (I-05 scope)
6. **DUPLICATE**: cognitive_learning_controller.promote_knowledge sets verified=True — I-03 scope

## Next steps (STEP 2+)
- STEP 2: Legacy Persistence Convergence — periodic_save_loop already canonical; verify evolution.py/state.py persist sites; confirm api/routes.py dead; migrate any legacy save paths.
- STEP 3: Authorization — enforce core/auth.py + core/security.py on mutating endpoints.
- STEP 4: Fix adaptation_memory.py:227 bypass; verify file_import paths.
- STEP 5: Fix /user/teach + cognitive_learning_controller promotion + auto-train.

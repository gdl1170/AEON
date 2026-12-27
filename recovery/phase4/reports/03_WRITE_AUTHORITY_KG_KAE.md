# PHASE 4 — STEP 3-5: SINGLE COGNITIVE WRITE AUTHORITY + KG CONVERGENCE + KAE CONTRACT

Date: 2026-08-14

## STEP 3 — Single Cognitive Write Authority

Verified: the only authority for `Candidate → Validation → Knowledge
Acquisition → KAE → authorized_write` is the **KnowledgeAcquisitionEngine**
(`core/knowledge_acquisition_engine.py`). No equivalent direct path exists:

| Hypothetical path | Exists? | Evidence |
|-------------------|---------|----------|
| Candidate → KG | NO | `_consolidate` (KAE:576) is the only candidate→KG mutator |
| Memory → KG | NO | memory writes are memory-level; KG guard rejects |
| Import → KG | via KAE | `file_import_integration` uses `acquisition.ingest_*` or `authorized_write` |
| API → KG | via KAE | `ontology.py`/`_routes_legacy.py` use `_sm.acquisition.*` |
| Training → KG | NO | `evolution.py` auto-train no longer sets verified |
| Admin → KG | via KAE | all admin KG routes use `_sm.acquisition.*` |
| Storage → KG | restore path | `persistence.py:1875-1954` wrapped in `authorized_write` |

## STEP 4 — Complete KG Convergence

Inventoried every mutation of `nodes/edges/properties/verification/provenance/status`:

### Production mutators — ALL guarded
| Mutator | Guard | Class |
|---------|-------|-------|
| KAE `_consolidate`, `ingest_node/edge/fact`, `consolidate_node`, `remove_node/edge`, `mark_verified`, `register_source`, `add_example` | `authorized_write()` | CANONICAL |
| `graph_ingestion.safe_add_node/safe_add_edge` | rely on `kg.add_node/add_edge` `_check_write` | CANONICAL |
| `knowledge_consolidation.update_node/boost` | `with authorized_write()` | CANONICAL |
| `kg_authority_router.write_node/write_edge` (KNOWLEDGE mode) | `with authorized_write()` | CANONICAL |
| `persistence.py` KG restore | `with authorized_write()` (1886-1888) | CANONICAL (restore) |
| `adaptation_memory.prune_low_fitness` | `kg_remove=KAE.remove_node` | CANONICAL |
| `kacf_engine` | `acquisition.ingest_edge` or `authorized_write`+`safe_add_edge` | CANONICAL |
| `concept_learning_engine` | `acquisition.ingest_node/edge` or `authorized_write`+`safe_add_*` | CANONICAL |
| `semantic_learning_layer` | `acquisition.ingest_*` or `authorized_write` | CANONICAL |
| `file_import_integration` | `acquisition.ingest_*` or `authorized_write`+`safe_add_*` | CANONICAL |

### PHASE 4 hardening applied (this phase)
**Gap found & FIXED**: `safe_add_fact` / `GraphNode.add_fact` was the ONLY KG
mutation not routed through the write guard — a caller with a `kg` reference
could attach facts to nodes outside the KAE / `authorized_write()`.

- `core/graph_ingestion.py` `safe_add_fact` now checks `is_write_authorized()`
  and raises `PermissionError` (records a guard violation) outside the
  authorized context — fail-closed, consistent with node/edge mutations.
- `core/semantic_learning_layer.py` `_w_fact` fallback now routes through
  `safe_add_fact` inside `authorized_write()` (was direct `node.add_fact`).

Impact: no new failures (diff vs baseline = empty). KAE `ingest_fact` and
`semantic_learning_layer` acquisition path already ran inside `authorized_write`,
so production behavior is unchanged; only the previously unguarded escape
hatch is closed.

### Test/migration paths (still failing by design, STEP 22)
Direct `kg.add_node/add_edge/safe_add_*` in test fixtures (39 baseline tests)
are correctly rejected by the guard — to be migrated to `authorized_write()`
or KAE fixtures.

## STEP 5 — KAE Contract

| Aspect | Contract |
|--------|----------|
| Input | SPO triple or statement (`submit_candidate`/`submit_statement`) |
| Preconditions | subject/predicate/object non-empty; relation validated; noise gate; quality-contract gate |
| Validation state | candidate is `pending` until `validate_candidate` via `ValidationPipeline` |
| Authorization | only `authorized_write()` context may reach KG |
| Provenance | candidate carries `provenance`, merged on duplicate |
| Write operation | `safe_add_edge` inside `authorized_write` → GraphNode |
| Postconditions | candidate → `validated`; KG node/edge updated; reasoning + gaps addressed; manifest dirty |
| Failure behavior | invalid input → `None` (rejected, logged); invalid KG write → `PermissionError` fail-closed |

**No `force=True`, `skip_validation=True`, `trusted=True`, `admin=True` or
`internal=True` generalized bypass parameters exist** (re-scanned). The only
authorization switch is the thread-local `authorized_write()` context, which
is the KAE's own gate — never exposed as a general-purpose bypass flag.

## Verification
- Full suite after hardening: **39 failed / 2448 passed / 2 skipped / 2 xfailed** — byte-identical to baseline.
- Invariants + persistence + convergence groups: 104 passed.
- No knowledge changed (restored baseline state).

## Classification
| Item | Status |
|------|--------|
| Single cognitive write authority (KAE) | VERIFIED |
| KG convergence (all mutators guarded) | VERIFIED + fact-mutation gap FIXED |
| KAE contract | VERIFIED (no bypass flags exist) |

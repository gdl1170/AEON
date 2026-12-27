# PHASE 3 — STEP 6: COGNITIVE PERSISTENCE (I-05)

Date: 2026-08-14

## Objective
Serialization contract for every registered cognitive module — the PHASE 1 gap: `cognitive_lineage`, `cognitive_bootstrap`, `cognitive_capability` were **registered but never serialized**.

## Gap analysis (confirmed)
| Module | In _ALL_MODULE_KEYS | Passed to save_state | Restore handler | **Extractor** |
|---|---|---|---|---|
| cognitive_lineage | ✓ (persistence.py:231) | ✓ (state_manager.py:1021) | ✓ load_state (persistence.py:2154) | **MISSING** |
| cognitive_bootstrap | ✓ | ✓ | ✓ load_state (2158) | **MISSING** |
| cognitive_capability | ✓ | ✓ | ✓ load_state (2162) | **MISSING** |

The extractors dict (`_extract_module_data`) had NO entry for these three → they were always `{}` on save → restore was a no-op → **cognitive evolution/lineage state was never persisted**.

## Fix applied
Added three extractors in `core/persistence.py` (after the cognitive_evolution_observatory entry):

```python
"cognitive_lineage": lambda: lineage.get_state() if lineage else {},
"cognitive_bootstrap": lambda: bootstrap.get_state() if bootstrap else {},
"cognitive_capability": lambda: capability.get_state() if capability else {},
```

Sizes at runtime: lineage 233B, bootstrap 40KB, capability 2.4KB — all bounded, serializable via existing `get_state()`.

## Verified
- Extraction round-trip: all three produce non-empty serializable state (233/40459/2386 bytes)
- `gs.persist()` runs cleanly (canonical path: save_state → atomic_write → manifest)
- state.json valid, `_meta` regenerated (sv=2, state_version per-process counter)
- **STOP-condition checks PASSED**:
  - 3 protected backups HASH UNCHANGED (`062ec462…`, `0d75b4e9…`, `4e28b41a…`)
  - recovery_artifacts.json intact (3 protected hashes)
  - knowledge counts stable: nodes 0, edges 0, candidates 0, consolidated 0, ephemeral 0
- No data loss. state.json hash change is only `_meta.written_at` + per-process `state_version`.

## Classification
| Item | Status |
|---|---|
| cognitive_lineage/bootstrap/capability serialization | **FIXED** |
| Persistence contract (PERSISTENT vs EPHEMERAL) | modules have explicit get_state/load_state → PERSISTENT contract now honored |
| Separate non-canonical stores (dcf/ccsf/acos/adaptive) | NOT FIXED (out of scope — distinct files, isolated; documented in STEP 1) |

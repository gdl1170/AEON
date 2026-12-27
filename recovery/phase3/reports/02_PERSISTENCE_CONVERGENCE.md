# PHASE 3 — STEP 2: LEGACY PERSISTENCE CONVERGENCE

Date: 2026-08-14

## Objective
Verify `ALL STATE WRITES → CANONICAL PERSISTENCE SAFETY` — eliminate the legacy persistence write-path demonstrated in PHASE 2.5 (the frozen pre-PHASE-2 process wrote state.json without `_meta`/journal).

## Finding: convergence is already COMPLETE on disk

The PHASE 2.5 "legacy write" was caused by a **frozen process running pre-PHASE-2 code in memory** (booted 13 Aug before PHASE 2 edits landed on disk). The **code on disk is already fully converged**:

### 1. periodic_save_loop — CANONICAL
```
main.py:72-78 periodic_save_loop → gs.persist()  (every 3s)
  → core/state_manager.py:1083 persist()
  → core/persistence.py:946 save_state()
  → atomic_write(SAVE_PATH, ..., validator=validate_state_dict, validate_raw=True)  (persistence.py:925)
  → _cleanup_old_backups() + record_write() manifest/journal  (persistence.py:931-936)
```
- `_meta` envelope (schema_version=2, state_version, written_at) regenerated each full save (persistence.py:919-923)
- Unique temp via mkstemp; NO shared `state.json.tmp` (only historical comments at persistence.py:882, persistence_safety.py:6)

### 2. All route-level `_persist()` — CANONICAL
Every route module (`_routes_legacy.py`, `kacf.py`, `evolution.py`, `state.py`, `web_files.py`, `advanced.py`, `ask.py`) calls `_sm.persist()` → same canonical `save_state()` path. No route bypasses.

### 3. Dead monolithic api/routes.py — NOT live
- `main.py:12` imports `from api.routes import router` → resolves to the **`api/routes/` package** (`__init__.py:88`), NOT the 191KB monolithic `api/routes.py`
- The monolithic file (containing legacy direct KG writes at routes.py:3725-3789) is **never imported** (fase516.py:373 confirms "retained as a legacy source artifact... not an active runtime route")
- Classification: **DEAD CODE** — document, do not touch

### 4. Legacy routes registered but shadowed
- `api/_routes_legacy.py` registered at `__init__.py:88` (`include_in_schema=False`), after modular routers
- First-match-wins → shadowed except 3 routes: GET /validation/snapshots, GET /validation/snapshot/{id}, POST /test-body
- Its `_persist()` calls use canonical path — no persistence divergence

## Non-canonical writers (SEPARATE STORES — NOT state.json)
These write their own dedicated files with **non-atomic** `open("w")` + `json.dump`. They do NOT touch state.json and are out of the main persistence convergence, but are documented as I-05/aeon_core scope:

| Store | File | Write | Classification |
|---|---|---|---|
| dcf/distributed_cognition_engine.py:485-501 | dcf_state.json | non-atomic | SEPARATE STORE |
| dcf/ccsf/engine.py:71,198-213 | ccsf_state.json | non-atomic | SEPARATE STORE |
| acos/acos.py:231-245 | acos_state.json | non-atomic | SEPARATE STORE |
| adaptive/memory_tiers.py:197-209 | gzip archive | — | SEPARATE STORE |
| knowledge_gap_store.py:114 | gap store | — | SEPARATE STORE |
| cognitive_algebra_engine.py:335-426 | _save_state | non-atomic | SEPARATE STORE |

## Conclusion
- **Persistence Invariant (INV-05) HOLDS for state.json**: all writes flow through `save_state` → `atomic_write` + manifest/journal. No legacy state.json writer remains on disk.
- The PHASE 2.5 legacy-write root cause (stale in-memory process) is a deployment/restart concern, already documented; the disk code path is converged.
- Separate stores (dcf/ccsf/acos/adaptive) remain non-canonical but are isolated files — recorded as gap for STEP 6/10, not a state.json bypass.

## STOP-condition check
- No data loss, no backup touched, no recovery artifact modified. PASS.

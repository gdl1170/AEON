# PHASE 4 — STEP 18-20: PERSISTENCE UNIFICATION + STATE VERSION + OBSERVATORY

Date: 2026-08-14

## STEP 18 — Single Persistence Authority (INV-12 / INV-15)

The canonical cognitive state file `backend/state.json` has exactly ONE
writer: `core/persistence.py` (`save_state` → `_save_incremental` →
`atomic_write` with `validate_state_dict` + journal record).

Verified: every file matching `state.json` in `core/` either
- is the persistence module itself (`persistence.py`, `persistence_safety.py`), or
- writes a SEPARATE isolated store, NOT the canonical cognitive state:

| Module | File written | Cognitive state? |
|--------|--------------|------------------|
| `acos.py` | `acos_state.json` | separate store (isolated) |
| `dcf/distributed_cognition_engine.py` | `dcf_state.json` | separate store |
| `dcf/ccsf/engine.py` | `ccsf_state.json` | separate store |
| `dcf/aeml/export_manager.py` | export `.zip` (JSON inside) | export artifact |
| `conversation_learning.py` | (docstring only) | none |

No dual-write of the canonical cognitive state exists. The `aeon-persist`
background thread calls the same `persist()` → `save_state` path (canonical).

## STEP 19 — State Version Semantics (G7 FIXED)

**Before:** `_state_version_counter` was a module-global starting at 0 each
process; every restart of the backend reset `_meta.state_version` to 1, so the
manifest's state_version was useless for cross-restart tracing.

**Why:** state_version is the journal counter that correlates the manifest
with the persisted snapshot; a resetting counter breaks restart/recovery
tracing (INV-14).

**Change (small, reversible):**
- `core/persistence.py` adds `_seed_state_version(data)`, called on load:
  seeds `_state_version_counter` from persisted `_meta.state_version`
  (PERSISTENT semantics). Missing/garbage meta → seeds 0 (first full save = 1).
- Added `TestStateVersionRestartSemantics` (3 tests): seed-from-persisted,
  default-to-zero, ignore-garbage.

**Test:** `tests/test_phase2_persistence_safety.py` → 33 passed (3 new).
Full suite re-run happens in STEP 28.

**Verify:** current baseline state_version 10 is preserved on reload; restart
now continues 11, 12, … (verified by unit semantics; runtime re-verification
in STEP 25-27).

## STEP 20 — observatory.db Classification (G8)

`backend/observatory.db` (32 KB SQLite, 5 tables, **0 rows**):
- No code references it (`grep observatory.db` over backend/ + docs/ → empty).
- Not in git history (never tracked).
- Observatory state lives in `state.json` (`observatory` + `cognitive_evolution_observatory` keys, verified present with real data).

Classification: **LEGACY** (pre-refactor leftover of the SQLite observatory
subsystem). It is not a live persistence path. **Do not populate** (no
artificial green). Decision per master prompt §20: leave the file untouched
(harmless, empty), document as LEGACY. No code change required.

## Classification
| Item | Status |
|------|--------|
| Single persistence authority (canonical state) | VERIFIED |
| Separate stores documented, not cognitive state | VERIFIED |
| state_version PERSISTENT (G7) | FIXED (change + tests) |
| observatory.db (G8) | CLASSIFIED LEGACY (no action) |
| Restart/recovery semantics tests | ADDED |
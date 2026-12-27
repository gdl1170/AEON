# M4 — PERSISTENCE / DIRTY CONSOLIDATION — Certified Baseline

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Phase:** M4 (AD-1 + AD-2 + AD-10) — Persistence/Dirty Consolidation
**Design:** `recovery/development/M4/00_DESIGN.md`

## Process / Server State (AD-10)

| Item | Status |
| ---- | ------ |
| AEON backend process | STOPPED (no uvicorn/main running) — verified at M4 start |
| Frontend | not involved in M4 |
| Certified pre-M4 baseline | IMMUTABLE during M4 — never used as SAVE_PATH by any runtime/test |

## Persistent State — Audit Delta

| Metric | Pre-M4 baseline | Post-M4 | Delta |
| ------ | --------------- | ------- | ----- |
| state.json sha256 | `28a4dc2eadffd6f0...` | `28a4dc2eadffd6f0...` | **0 (byte-identical)** |
| manifest sha256 | `11de6092fdaa89e7...` | `11de6092fdaa89e7...` | **0 (byte-identical)** |

M4 modifies CODE ONLY; the persistent state is byte-identical to the certified
pre-M4 baseline. No knowledge change, no schema change, no state mutation.

## M4 Baseline Snapshot

`recovery/development/M4/baseline/`:
- `state.json.m4_baseline` sha256 `28a4dc2eadffd6f0...`
- `state.json.manifest.m4_baseline` sha256 `11de6092fdaa89e7...`

The pre-M4 baseline (`recovery/phase4/baseline/state.json.baseline_live`,
hash `28a4dc2eadffd6f0`) is retained as the historical reference and is NOT
replaced.

## Code Delta (M4)

| File | Change | sha256 (full) |
| ---- | ------ | ------------- |
| `backend/core/persistence.py` | M4.1/M4.2/M4.3: `mark_dirty("*")`, `is_dirty()`, `_save_incremental(kwargs, force_full)`, `_full_state_cache` removed, `save_state(force_full)` | `1a02deab55dc0a52da4c...` |
| `backend/core/state_manager.py` | M4.1: `persist(force)`, `mark_dirty()`→`mark_dirty("*")`, `self._dirty` removed, `flush()` confirmed | `c3e58aa92d8f2190b0bd...` |
| `backend/main.py` | M4.4: lifespan shutdown `persist(force=True)` + `flush(timeout=30)` | `9d880b92216f2ee6bc80...` |
| `backend/core/fase518.py` | Protected hash for persistence.py updated `d3d092809ba5cc83`→`1a02deab55dc0a52` | `999ba31f9c745677b652...` |
| `backend/tests/conftest.py` | TD-001: module-level SAVE_PATH redirect to temp dir (baseline immutability) | `382237188e42ba2d4eec...` |
| `backend/tests/test_benchmark.py` | TD-001: `isolated_save_path` fixture (autouse) | `fa6e4f275f5c8c390780...` |
| `backend/tests/test_m4_persistence_consolidation.py` | M4.5: 12 crash/flush contract tests | `229cdf12c1572845c211...` |
| `backend/tests/test_m4_runtime_e2e.py` | M4.6: runtime E2E + recovery (3 tests) | `d26b196d8602a630e910...` |

## Gate Results

| # | Gate | Result |
| - | ---- | ------ |
| 1 | Server STOPPED (AD-10: lsof/ps check) | PASS |
| 2 | Pre-M4 baseline SHA-256 intact | PASS |
| 3 | M4 test suite (15 tests: 12 crash/flush + 3 E2E/recovery) | PASS |
| 4 | Full backend suite | **2700 passed**, 2 skipped, 2 xfailed, coverage 67.50% ≥ 60% |
| 5 | Baseline byte-exact after full suite | PASS (TD-001 resolved) |
| 6 | Recovery check (corrupt state fail-closed) | PASS |
| 7 | Single dirty authority grep (`_dirty_modules` only; `self._dirty`/`_full_state_cache` absent) | PASS |
| 8 | No test writes to baseline (conftest module-level redirect) | PASS |
| 9 | E2E with temp SAVE_PATH | PASS |
| 10 | Audit delta: state byte-identical, code-only delta | PASS |

## Known Remaining Debt (post-M4, registered)

- AD-3..AD-9 remain REGISTERED (per user verdict, not addressed in M4).

## Conclusion

M4 gate finale all PASS. Single dirty source `_dirty_modules` active, RPO ≤30s
declared, shutdown flush confirmed, baseline immutable throughout, new M4
baseline certified without replacing the pre-M4 reference.
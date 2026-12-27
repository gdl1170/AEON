# PHASE 4 — STEP 0 Baseline

**Date:** 2026-08-14
**Repository:** /Users/g_dl/AEON (branch `main`)
**Commit:** d58c8d4f (working tree contains PHASE 3 changes, uncommitted)

## Process / Server State

| Item | Status |
| ---- | ------ |
| AEON backend process | Running at baseline capture (uvicorn main:app :8000), gracefully stopped before tests |
| Frontend | Running (next dev :3000), stopped after backend |
| Active ports post-stop | 8000/3000 free |

## Persistent State (backend/state.json)

| Metric | Value |
| ------ | ----- |
| KG nodes | 13 |
| KG edges | 10 |
| Candidates | 44 |
| Consolidated memory | 0 |
| Ephemeral memory | 0 |
| Embeddings | 0 |
| Vocabulary size | 631 |
| schema_version | 2 |
| state_version | 10 (process-local, resets on restart — see STEP 19) |
| state hash | `28a4dc2eadffd6f0...` |
| manifest hash | `11de6092fdaa89e7...` |

## Manifest

- 108 writes recorded; last write: writer `aeon-persist`, validated=True, activated=True
- Content hash coherent with state.json at capture

## Backups (protected, PHASE 1/2/3 artifacts)

| File | Hash (sha256, first 12) | Status |
| ---- | ----------------------- | ------ |
| state.json.bak.1783707990 | `062ec4625bbe` | unchanged |
| state.json.bak.1783715491 | `0d75b4e90e1c` | unchanged |
| state.json.bak.1786541308 | `4e28b41a65e0` | unchanged |

recovery_artifacts.json lists exactly these three hashes, coherent.

## PHASE 3 Snapshot

`recovery/phase3/snapshot_2026-08-14/` present:
- state.json.knowledge_live sha256 `5ead295a58b3ab78...`
- state.json.manifest.json sha256 `69f637d9b769d48f...`

## Baseline Tests

Command: `cd backend && .venv/bin/python -m pytest -q`

```
39 failed, 2448 passed, 2 skipped, 2 xfailed, 6 warnings in 90.14s
```

Failure list byte-identical to `recovery/phase3/reports/00_baseline_failures.txt` (39 entries). No new regressions.

## Post-test state integrity

- After test run: KG 13/10, candidates 44, memory 0/0, backups unchanged (state.json rewritten by TestClient lifespan, state_version reset to 1 — expected PHASE 3 known behavior).
- Baseline state restored afterwards (state_version 10, hash `28a4dc2eadffd6f0`).

## Conclusion

PHASE 4 STEP 0 baseline clean. No knowledge loss, no backup change, no regression vs PHASE 3. Ready for STEP 1.

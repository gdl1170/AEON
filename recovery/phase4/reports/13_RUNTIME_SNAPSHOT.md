# PHASE 4 — STEP 25-27: RUNTIME TEST + SNAPSHOT + RESTORE

Date: 2026-08-14

## STEP 25 — Runtime test (AEON started from PHASE 4 state)

Started `./run.sh` (backend uvicorn :8000 + frontend Next :3000) from the
PHASE 4 baseline. Verified:

| Check | Result |
|-------|--------|
| `/health` | 200 — `{status, system, crypto, perception, components}`; crypto healthy (ed25519, sign_roundtrip), cognitive_runtime healthy |
| `/metrics` | 200 — `{total_requests, cache, errors, ...}` (re-added route works live) |
| `/knowledge/learn` "Nord America / quokka" | canonical pipeline: created candidate → validated → KAE → authorized_write → KG. `Nord America` + `Australia Occidentale` became KG nodes (13 → 15), **no bypass** |
| `/ask` unknown topic | honest no-knowledge answer (verified state, not profile leak) |
| Candidate store | 44 candidates preserved (10 validated, 34 rejected) |
| Manifest | writes advanced 108 → 126, last writer `aeon-persist` |

## STEP 26 — state_version live continuity (G7 FIXED at runtime)

`_meta.state_version` progressed **10 → 14** across the restart + multiple
saves (seed-from-persisted fix verified in a live process, not just unit
tests). The manifest recorded matching versions. PERSISTENT semantics hold.

## STEP 27 — Snapshot + Restore test

Pre-runtime snapshot taken BEFORE any mutation (mandated):
`recovery/phase4/snapshot_2026-08-14/state.json.knowledge_live`
(hash `28a4dc2eadffd6f0`, 13 nodes, state_version 10) +
`state.json.manifest.live`.

- **Snapshot integrity**: byte-identical to the PHASE 4 baseline.
- **Restore test**: copied snapshot back over live state → hash
  `28a4dc2eadffd6f0`, 13 nodes, meta restored — **byte-identical restore**.
- **Post-runtime snapshot**: `state.json.post_runtime` (15 nodes,
  state_version 14) + manifest captured for the record.
- **Protected backups**: all 3 unchanged
  (062ec4625bbe / 0d75b4e90e1c / 4e28b41a65e0) — no data loss anywhere.
- Knowledge learned at runtime (Nord America, Australia Occidentale) is
  preserved in the post-runtime snapshot.

## Classification
| Item | Status |
|------|--------|
| Runtime boots clean from PHASE 4 state | VERIFIED |
| Knowledge pipeline canonical at runtime (no bypass) | VERIFIED |
| state_version persistent across restarts | FIXED + VERIFIED LIVE |
| /health + /metrics functional | VERIFIED |
| Snapshot → restore byte-identical | VERIFIED |
| No data loss (backups + knowledge) | VERIFIED |
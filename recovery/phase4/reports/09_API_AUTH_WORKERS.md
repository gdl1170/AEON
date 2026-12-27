# PHASE 4 — STEP 15-17: API SEMANTICS + AUTHORIZATION + BACKGROUND WORKERS

Date: 2026-08-14

## STEP 15 — API Semantics

The API reflects the cognitive model (endpoints grouped by cognitive layer):

| Layer | Endpoints | Behavior | Canonical? |
|-------|-----------|----------|------------|
| Acquisition | /knowledge/learn, /knowledge/candidates (POST), /web-files upload | `_semantic_learning().learn()` / KAE `submit_candidate` | YES |
| Retrieval | /knowledge/candidates (GET), /knowledge/acquisition, /ask, /knowledge/query | read-only | YES |
| Candidate creation | /knowledge/candidates POST | pending candidate | YES |
| Validation | /validation/* | validation pipeline | YES |
| KG query | /knowledge-graph/* | read/write via KAE | YES |
| Memory | /memory/* | memory-level | YES (isolated) |
| Evolution | /evolution/* | lineage/evolution state | YES |
| Administration | /reset, /admin/*, /auth/* | gated | YES |
| Separate stores | /ccsf/save, /dcf/*, /acos/* | isolated dedicated files | SEPARATE (documented) |

**Ambiguous endpoints** (per §20):
- `/knowledge/learn` — name suggests LLM-learning, but real behavior = canonical
  pipeline (text → extraction → candidate → validation → KAE). Behavior is
  correct; kept for compatibility, semantics documented (no rename → no
  breaking change).
- `/user/teach` — real behavior = canonical candidate pipeline (submit_statement
  → pending). Kept for compatibility, correct internally (PHASE 3 fix).
- `/reset` — full state reset requiring `confirm=true`, auth-gated (poweruser).
- `/ccsf/save` — separate-store save, not backend cognitive state.

No endpoint silently crosses multiple cognitive layers with ambiguous
behavior; all mutation endpoints route through their canonical layer.

## STEP 16 — Authorization Hardening

Verified in current code (`main.py:42` `auth_middleware` via
`@app.middleware("http")` `catch_all_errors`):

- `is_auth_required(path)`: `/health` + `/api/v1/stream/*` exempt; everything
  else under `/api/v1` (all 668+ routes, 384 POST/PUT/DELETE/PATCH mutators)
  requires API-key (X-API-Key) OR JWT/cookie session.
- Dev (no AEON_API_KEY): `verify_api_key` returns `not IS_PRODUCTION` → pass
  through by configuration. Production (IS_PRODUCTION): key mandatory,
  `ensure_admin_user()` refuses boot without AEON_ADMIN_USER/PASS.
- Legacy `_routes_legacy.py` registered under the same router → covered.
- KACF `/kacf/*`, `/evolution/*`, `/adaptations/prune`, `/knowledge/*`,
  `/memory/*`, `/web-files/*`, `/dcf/*`, `/ccsf/*`, `/aeml/*`, `/accf/*`,
  `/acos/*` all covered by the single global middleware.

**Authorization ≠ Validation**: credentials never bypass candidate/validation/
KAE (middleware only gates *who* calls).

## STEP 17 — Background Workers (INV-15)

| Worker | KG write outside KAE? | State write path | Invariant |
|--------|------------------------|------------------|-----------|
| `periodic_save_loop` (main.py:97) | none | `gs.persist()` → save_state | CANONICAL |
| `scheduled_scan_loop` (main.py:65) | none | scanner → `_store_web_knowledge` → `web_ingestion.store_web_knowledge` → KAE submit/validate | CANONICAL |
| `aeon-persist` thread (state_manager:1168) | none | `_run_save` → persist | CANONICAL |
| `cognitive_runtime` cycles | none (read-only bridge) | — | no writes |
| `cognitive_fabric` loops | none (no KG refs) | — | no writes |
| `observatory_neural` SSE loops | none (keepalive) | — | no writes |
| `kacf_orchestrator._cycle_loop` | none (run_periodic_maintenance → engine cycles; KG via `_acquisition`) | — | CANONICAL |
| `perception._scan_loop` | none | — | no writes |

**No `HTTP path = safe / worker path = bypass` exists.** Every background
worker that touches cognitive state flows through KAE or `authorized_write`,
and every persistence write flows through `save_state`.

## Classification
| Item | Status |
|------|--------|
| API semantics reflect cognitive model | VERIFIED |
| Ambiguous endpoint behavior corrected internally | VERIFIED (teach/learn) |
| Authorization hardening (all mutators) | VERIFIED |
| Background workers obey same invariants | VERIFIED |
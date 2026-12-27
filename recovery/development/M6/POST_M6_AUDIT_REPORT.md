# M6 — POST-M6 AUDIT REPORT

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Audit type:** verifica indipendente post-M6 (contratto M6, AD-3..AD-8)
**Reference:** M6 design (`recovery/development/M6/00_DESIGN.md`), M6 baseline,
Costituzione §11.5/§19

---

## REGOLA 0 — Protezione baseline

| Check | Result |
| ----- | ------ |
| Server backend/frontend attivi | **STOPPED** (nessun processo uvicorn/next) |
| Baseline congelata `recovery/phase4/baseline/state.json.baseline_live` sha256 | `28a4dc2eadffd6f0...` = pre-M6 ✓ |
| Baseline `recovery/development/M4/baseline/state.json.m4_baseline` sha256 | `28a4dc2eadffd6f0...` = pre-M6 ✓ |
| Baseline M6 | `recovery/development/M6/baseline/state.json.m6_baseline` = `28a4dc2eadffd6f0...` ✓ |
| `backend/state.json` runtime | gitignored, non tracked (AD-9 risolto in M5); work artifact evoluto da TestClient/lifespan (manifest `11de6092fdaa89e7` invariato) — nessuna violazione |

---

## AD-3 — Eager loading `_shared.py`

| Check | Evidence |
| ----- | -------- |
| `STATE` lazy in `core/state_manager.py` | `_STATE = None`; `get_state()` costruisce al primo accesso (`test_state_manager_lazy_construction` in subprocess: `sm._STATE is None` dopo import) |
| `_shared.py` lazy | `_sm = _LazyState()`, `cre`/`orchestrator_v2`/13 alias = `_LazyAttr`, `__getattr__` fallback `_ALIAS_SET`; nessun alias risolto all'import (test subprocess) |
| Import router senza init | `import api.routes` 0.69s senza "Loading weights" (prima ~4s) |
| Eager init rimosso | `_routes_legacy.py` `_sm = get_state()`/`restore()` rimossi; restore spostato al lifespan di `main.py` |
| Consumer coerenti | `web_files.py` `_wire_scanner()` lazy; `ask.py` `bg_persist` ripristinato (fix FASE 3) |
| Costituzione | nessuna nuova authority; import leggero conforme IM6-3 |

**AD-3: PASS** (5 test `test_m6_ad3_lazy_import.py`)

---

## AD-4 — Legacy API consolidation

| Check | Evidence |
| ----- | -------- |
| Matrice route | 682 modulari / 261 legacy (264→261); 261 collisioni shadowed (inerti); 3 legacy uniche trattate |
| Migrazione | GET `/validation/snapshots` + GET `/validation/snapshot/{id}` → `api/routes/validation.py` (7 route) |
| Eliminazione | POST `/test-body` eliminata (orphan, nessun consumer) |
| `api/routes.py` (4591) | artefatto C conservato: richiesto da `test_phase4_invariants.py:143`, escluso da `fase516._ingest_file:381`, scanner 0 findings |
| Gate anti-collisione | attivo in `test_route_registration.py` (copia legacy non può shadoware) |
| Consumer | nessun frontend/test per le 3 uniche; route migrate conservano contract |

**AD-4: PASS** (verificato `test_route_registration.py` + fase511 191 test)

---

## AD-5 — Documentation drift

| Check | Evidence |
| ----- | -------- |
| Path reali verificati | `/api/v1/ask`, `/language/state`, `/identity/summary`, `/web/scan`, `/files/upload`, `/dcf/aeml/evolution/status`, `/dcf/ccsf/status`, ecc. |
| `it.ts`/`en.ts` corretti | chat→ask, language→language/state, identity→identity/summary, scan→web/scan, upload→files/upload, evolution→evolution/status, aeri→nota; curl aggiornati |
| `GET /api/v1/system/process-info` | implementato in `main.py` (consumato da `SystemMonitor.tsx:266`, prima inesistente); 200 verificato |
| Parity report | `docs/backend_frontend_parity_report.md` aggiornato (addendum M6 AD-5 + decisione) |
| AERI | nessun endpoint `/dcf/aeml/aeri` (0 path); esposto via `evolution/status` (`engine.get_evolution_status()` → `aeri.evaluate()`) |

**AD-5: PASS** (3 test `test_m6_ad5_doc_parity.py`)

---

## AD-6 — Snapshot semantics

| Check | Evidence |
| ----- | -------- |
| `CognitiveLineage.load_snapshot` | NON fa restore (attiva snapshot) → rinominata **`activate_snapshot`** (core + log) |
| Consumer lineage | `api/routes/lineage.py:183` → `lineage.activate_snapshot`; route `POST /lineage/snapshots/activate` (prima `/load`); nessun consumer frontend/test del vecchio path |
| `CognitiveBootstrap.load_snapshot` | FA restore vero → nome corretto, INVARIATA (`bootstrap.py:188`) |
| `snapshots.py:68` `/load` (SnapshotLibrary) | birth/init (non restore); consumer `CognitiveBirthScreen.tsx:122` → **NON rinominata** (semantica birth documentata) |
| def `load_snapshot` residui | solo `cognitive_bootstrap.py:456` (restore vero) |

**AD-6: PASS** (5 test `test_m6_ad6_snapshot_semantics.py`)

---

## AD-7 — Rate limiting

| Check | Evidence |
| ----- | -------- |
| Key rate-limit | `user:<sub>` (JWT sub) con fallback `ip:<host>` in `main.py` `_rate_key` |
| Budget | 60 mutazioni POST/PUT/DELETE/PATCH / 60s (invariato) |
| Fail-safe | 429 su superamento; mai fail-open (verificato) |
| Exemption | solo mutating path sotto `/api/`; GET/health/stream non rate-limited |
| `RateLimitStore` SQLite | resta per reset-limit, non wired (single-instance non richiesto) — documentato TD-005 |
| Redis | nessuna infrastruttura introdotta |

**AD-7: PASS** (4 test `test_m6_ad7_rate_limit.py`)

---

## AD-8 — Poweruser authorization

| Check | Evidence |
| ----- | -------- |
| JWT `role` fonte unica | `auth.py create_token:186` (`sub`/`role`); `require_poweruser` usa solo `decode_token` payload |
| Dependency | `core.auth.require_poweruser` (FastAPI `Request`): 401 se nessun token, 403 se role ≠ poweruser |
| Enforcement | `dcf/start` + AEML write (export/create, export/delete, export/verify, export/duplicate, import/validate, import/load, parameters/update) |
| Fix preesistente | `delete_export`/`import_aeon`: `request: Request = None` + `user` duplicato → user derivato dal token reale |
| Frontend | `ExportStatus.tsx` mostra "Poweruser role required" su 403 |
| Costituzione | §3.5 coerente; nessuna nuova authority; IM6-6 rispettato |

**AD-8: PASS** (7 test `test_m6_ad8_poweruser.py`)

---

## FASE — Regressione e gate

| Gate | Result |
| ---- | ------ |
| Test mirati AD-3..AD-8 | **27/27 PASS** |
| Suite completa | **2724 passed, 2 skipped, 2 xfailed, 0 failed** |
| Coverage | 67.82% ≥ 60% |
| fase518 integrity | PASS (baseline `web_files.py` aggiornata a `55d35a979621318d`) |
| Recovery (stato corrotto) | FAIL-CLOSED PASS |
| Ruff | 0 nuovi errori (203 vs 209 baseline sui file AD; `_routes_legacy.py` 83 import `_shared` → `# noqa: E402` documentate) |
| Secret scan | pulito (nessun secret nei file M6) |
| Frontend tsc --noEmit | exit 0 |
| Baseline byte-exact post-suite | PASS (`28a4dc2eadffd6f0`) |

---

## Reproducibility / Git

| Item | Valore |
| ---- | ------ |
| File tracked modificati | 17 (backend 12, frontend 2, docs 1, recovery) |
| File untracked nuovi | 6 (5 test M6 + dir `recovery/development/M6/`) |
| `backend/state.json` | non tracked (AD-9 risolto M5); manifest invariato |
| Secret scan | nessun segreto reale |
| Baseline | immutabile, mai usata come SAVE_PATH |

---

## VERDICT

### PASS

- Tutti e sei i finding AD-3..AD-8 trattati con evidenza di codice + test dedicati (27 test M6).
- Regressione completa: **2724 passed, 0 failed**, coverage 67.82% ≥ 60%.
- fase518 integrity PASS; recovery FAIL-CLOSED PASS; ruff 0 nuovi; secret scan pulito; frontend tsc OK.
- Baseline pre-M6 e M6 byte-intatte e immutabili; server STOPPED.
- Nessuna regressione; nessuna nuova authority di scrittura; nessuna infrastruttura introdotta.
- `import api.routes` senza init stato/embedding (0.69s).

**Verdict: PASS** — M6 consolidata. AD-3..AD-8 risolti e registrati nel
`TECHNICAL_DEBT_REGISTER.md` (TD-005 RISOLTO, TD-006..TD-010 aggiunte RISOLTO).

---

## Deliverable

1. `recovery/development/M6/00_DESIGN.md`
2. `recovery/development/M6/POST_M6_AUDIT_REPORT.md` (questo file)
3. `recovery/development/M6/baseline/M6_BASELINE_REPORT.md`
4. `recovery/development/M6/baseline/state.json.m6_baseline` (+ manifest)
5. Aggiornamento `recovery/development/TECHNICAL_DEBT_REGISTER.md` (TD-005→RISOLTO, TD-006..010)
6. `recovery/development/M6/FINAL_REPORT.md` (verdetto finale)
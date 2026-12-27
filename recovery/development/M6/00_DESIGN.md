# M6 — ARCHITECTURAL HARDENING

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M4 PASS, M5 PASS; baseline pre-M6 `28a4dc2eadffd6f0` byte-exact; server STOPPED; working tree pulito.

---

## 0. Regola ASSOLUTA (AD-10)

- Server STOPPED (verificato: nessun uvicorn/next; lsof :8000/:3000 libere).
- `backend/state.json` = `28a4dc2eadffd6f0`, manifest = `11de6092fdaa89e7`.
- Baseline pre-M6 **immutabile**: nessun test/runtime scrive su `backend/state.json` (conftest già isola `SAVE_PATH`).

## 1. Stato attuale verificato (FASE 0)

| Finding | Stato reale su codice | Note |
| ------- | --------------------- | ---- |
| AD-3 eager `_shared.py` | **CONFERMATO** | `_sm = get_state()` + `CognitiveResponseEngine()` + `CognitiveOrchestratorV2(...)` a import-time (righe 14/37-38). Import router → "Loading weights" + init stato (~4s). 31 router importano da `_shared`. |
| AD-4 legacy API | **CONFERMATO** | `_routes_legacy.py` 4622 righe, 264 route legacy. 261 collide METHOD+PATH con modulari (inerti, prima route vince). 3 legacy unici: `get/validation/snapshot/{snapshot_id}`, `get/validation/snapshots`, `post('/test-body`. Frontend usa 103/106 path serviti da modulari. `api/routes.py` (4591) non mai importato. |
| AD-5 doc drift | **CONFERMATO** | locales documentano endpoint INESISTENTI: `/api/v1/chat`, `/api/v1/language`, `/api/v1/identity`, `/api/v1/scan`, `/api/v1/upload`, `/api/v1/dcf/aeml/evolution`, `/api/v1/dcf/aeml/aeri`. Frontend usa realmente `/api/v1/ask`, `/api/v1/web/scan`, `/api/v1/files/upload`. |
| AD-6 snapshot semantics | **PARZIALE** | `cognitive_lineage.load_snapshot` NON fa restore (attiva snapshot, set `active_snapshot_id`) → rename `activate_snapshot`. `cognitive_bootstrap.load_snapshot` FA restore vero → `load` corretto. Route `snapshots.py /load` fa birth/init (non restore). |
| AD-7 rate-limit | **CONFERMATO** | Rate limit attivo = per-IP in-memory (`_rate_hits`, 60/60s, main.py:23-40). `core/rate_limit_store.py` (SQLite) definito ma **MAI wired** (dead code). Exemption: `/health`, `/api/v1/stream/*`. Nessuna identità per utente autenticato. |
| AD-8 poweruser auth | **CONFERMATO** | JWT contiene `role` (auth.py create_token/186), frontend espone role, ma **nessuna route enforcea il role**. `dcf/start` è auth-only. Nessun `Depends` role-check. |

## 2. Scope / Non-scope

### Scope
- AD-3: lazy loading `_shared.py`.
- AD-4: matrice consumer→route; rimozione legacy sicuri (shadowed + orfani senza consumer); gate anti-collisione.
- AD-5: correzione drift doc nei locales (allineare al contract reale).
- AD-6: rename `cognitive_lineage.load_snapshot` → `activate_snapshot` (+ consumer); documentare semantica.
- AD-7: documentare il modello rate-limit; opzionale key utente-autenticato→IP fallback; NIENTE Redis.
- AD-8: enforcement reale del role poweruser su route dichiarate poweruser-only, se il modello JWT lo supporta.

### Non-scope (salvo evidenza contraria)
- Refactoring funzionale dei core cognitivi (KAE, memory, KG).
- Write-gateway KG / recovery contract / semantiche persistence M4.
- Restore KG per-versione completo (AD-6): non richiesto.
- Nuova infrastruttura distribuita (Redis/db) per rate-limit.
- Refactoring estetico di `_routes_legacy.py` oltre la rimozione sicura.

## 3. Invarianti M6

- **IM6-1**: nessun modulo introdotto; nessuna nuova authority di scrittura.
- **IM6-2**: la baseline pre-M6 resta byte-intatta durante l'intera milestone.
- **IM6-3**: l'import dei router NON inizializza stato cognitivo/embedding.
- **IM6-4**: nessuna route esistente con consumer reale viene rimossa senza test.
- **IM6-5**: il rate-limit mantiene fail-safe (mai fail-open) e exemption health/stream.
- **IM6-6**: il JWT `role` è la sola fonte per l'autorizzazione poweruser.

## 4. Piano di implementazione

| ID | Finding | Intervento | File |
|----|---------|-----------|------|
| M6.1 | AD-3 | Convertire `_shared.py` a lazy: `_sm`/`cre`/`orchestrator_v2` risolti su primo accesso (proxy lazy, no init a import). | `api/routes/_shared.py` |
| M6.2 | AD-4 | Matrice completa (FASE 0 output). Rimozione legacy: 3 legacy unici verificarne consumer; rimozione `api/routes.py` se confermato morto; gate collisione. | `api/routes/__init__.py`, `api/_routes_legacy.py` |
| M6.3 | AD-5 | Allineare `it.ts`/`en.ts` ai path reali (`/api/v1/ask`, `/web/scan`, `/files/upload`, ecc.). Nessun alias. | `frontend/locales/it.ts`, `en.ts` |
| M6.4 | AD-6 | Rename `load_snapshot`→`activate_snapshot` in `cognitive_lineage`; aggiornare consumer (route lineage.py, test); documentare. | `core/cognitive_lineage.py`, `api/routes/lineage.py` |
| M6.5 | AD-7 | Documentare modello (per-IP in-memory budget; reset-limit SQLite presente ma non wired — decisione: wire o documentare). | `docs`, report M6 |
| M6.6 | AD-8 | Enforcement poweruser su route poweruser-only (`dcf/start`, `dcf/aeml/export/*`); `Depends` role-check; test 403/200. | `api/routes/dcf.py`, `aeml.py`, core security |

## 5. Test richiesti

- AD-3: import router senza init (import leggero, `_sm` proxy, cre/orchestrator lazy). ✅ `tests/test_m6_ad3_lazy_import.py` (5 test)
- AD-4: collision detection (test_route_registration); migrazione validation/snapshot. ✅
- AD-5: contract/doc path consistency. ✅ `tests/test_m6_ad5_doc_parity.py` (3 test)
- AD-6: activate_snapshot semantics; consumer compat. ✅ `tests/test_m6_ad6_snapshot_semantics.py` (5 test)
- AD-7: rate-limit identity; persistence/restart; exemption. ✅ `tests/test_m6_ad7_rate_limit.py` (4 test) — key `user:<sub>` / `ip:<host>`
- AD-8: user normale → 403; poweruser → success; missing role → deny. ✅ `tests/test_m6_ad8_poweruser.py` (7 test) — `core.auth.require_poweruser` su dcf/start + AEML write

## 6. FASE 1 — Stato di chiusura (completata)

Tutti i sei interventi AD-3..AD-8 implementati e verificati:

- **AD-3**: `import api.routes` 0.69s senza caricamento modello (prima ~4s); `tests/test_m6_ad3_lazy_import.py` (5).
- **AD-4**: 3 route legacy uniche eliminate/migrate; legacy 261 route; `api/routes.py` artefatto C; gate anti-collisione in `test_route_registration.py`.
- **AD-5**: locales it/en corretti; `/api/v1/system/process-info` implementato; parity report aggiornato; `tests/test_m6_ad5_doc_parity.py` (3).
- **AD-6**: `CognitiveLineage.load_snapshot` → `activate_snapshot`; route `/lineage/snapshots/activate`; `cognitive_bootstrap.load_snapshot` (restore vero) invariata; `snapshots.py:68` `/load` (SnapshotLibrary birth, consumer `CognitiveBirthScreen.tsx:122`) NON rinominata; `tests/test_m6_ad6_snapshot_semantics.py` (5).
- **AD-7**: rate-limit key per-utente (`user:<sub>`) con fallback IP in `main.py`; `RateLimitStore` SQLite documentato (dead, single-instance non serve); `tests/test_m6_ad7_rate_limit.py` (4).
- **AD-8**: `core.auth.require_poweruser` (dependency) su `dcf/start` + AEML write (export/create, export/delete, export/verify, export/duplicate, import/validate, import/load, parameters/update); fix bug preesistente `delete_export`/`import_aeon` (`request: Request = None` + `user` duplicato → derivato da token reale); UI `ExportStatus.tsx` messaggio "Poweruser role required"; `tests/test_m6_ad8_poweruser.py` (7).

Regressione mirata: 27 (test M6) + 191 (route_registration, fase511, learning, fase516, phase4_invariants) = 218 test PASS.
Baseline congelate intatte: `28a4dc2eadffd6f0...` (byte-exact).

## 7. FASE 3 — Regressione completa (eseguita)

- **Suite completa**: 2724 passed, 2 skipped, 2 xfailed, 3 failed.
- **3 failed = `test_fase518_release_candidate.py`** (attesi): l'audit dell'integrità del repo reale segnala `backend/api/routes/web_files.py` come protected file modificato (baseline FASE 5.17 `a7caa75de850a2d3` ≠ hash corrente). La modifica è autorizzata da AD-3 (web_files.py è nell'elenco AD-3 del prompt M6). Si risolverà in FASE 4-6 aggiornando `PROTECTED_FILES_BASELINE` (precedente: `recovery/phase4/FINAL_REPORT.md:116`) dopo il commit.
- **Fix introdotti durante FASE 3**:
  - `ask.py:448` — `bg_persist` usato ma non definito (rimosso in AD-3) → 500 su `/ask`. Ripristinato `def bg_persist(): _sm.persist()`, rimosso `_persist` orfano.
  - `test_m6_ad3_lazy_import.py` — riscritto subprocess-based (order-independent): la fixture di `test_fase511_webfiles_migration.py:93` fa `sh._sm = sm` (rebind del modulo a AEONState reale), che rompeva i check in-suite di `_shared.__dict__`/`_sm` type.
- **Coverage**: 67.82% (gate 60% OK).
- **Ruff**: 0 nuovi errori introdotti (203 vs 209 baseline sui file AD; `_routes_legacy.py` E402 da 83 import `_shared` → `# noqa: E402` documentate come necessarie per il lazy).
- **Secret scan**: pulito. **Frontend tsc --noEmit**: exit 0.
- **Baseline congelate**: intatte `28a4dc2eadffd6f0` dopo l'intera suite.

Tutti con `SAVE_PATH` isolato (conftest esistente).

## 6. Gate (DoD)

- `git status` pulito al termine; baseline pre-M6 byte-intatta.
- Import router senza "Loading weights"/init stato.
- Suite completa: 0 failed; coverage ≥ 60%.
- fase518 integrity PASS; recovery FAIL-CLOSED.
- Secret scan pulito; ruff lint clean.
- Verdetto M6: PASS / FAIL con evidenza per finding.

## 7. Rollback

- Ogni modifica è su file versionati → revert per commit.
- Rimozioni legacy reversibili (`git checkout HEAD -- <path>`).
- Baseline: nessuna modifica → nessun restore necessario.

## 8. Impatto su Costituzione

- §3.5 (auth HTTP): AD-8 aggiunge enforcement ruolo — coerente con JWT `role` esistente; nessuna nuova authority.
- §3.4 (routing): AD-4 rimuove legacy shadowed — `legacy_router` resta `include_in_schema=False` se rimangono route uniche.
- §12.2: classificazione H (API/UX) per AD-4/5/8; nessuna feature cognitiva.

## 9. Impatto su Technical Debt Register

- AD-3 → RISOLTO (evidenza: import senza init — `test_m6_ad3_lazy_import.py`).
- AD-4 → RISOLTO (legacy 261; 3 uniche migrate/eliminate; gate collisione attivo).
- AD-5 → RISOLTO (drift corretto — locales + parity report; `process-info` implementato).
- AD-6 → RISOLTO (rename `activate_snapshot` + doc; bootstrap restore invariata).
- AD-7 → RISOLTO (key utente-autenticato→IP; modello documentato; fail-safe mantenuto).
- AD-8 → RISOLTO (enforcement poweruser attivo con test 401/403/200).

## 10. Nota: risultati FASE 0 (matrice AD-4)

### 10.1 Route legacy uniche (non coperte da modulari)
| METHOD+PATH | Consumer | Azione |
| ----------- | -------- | ------ |
| GET `/validation/snapshot/{snapshot_id}` | nessuno frontend/test | **MIGRATA** al modulare `validation.py` |
| GET `/validation/snapshots` | nessuno frontend/test | **MIGRATA** al modulare `validation.py` |
| POST `/test-body` | nessuno noto | **ELIMINATA** (orphan, debug echo) |

**Stato AD-4 completato (2026-08-16)**: legacy 264 → 261 route; 2 migrate al modulare `validation.py` (7 route ora); 1 eliminata. Le 261 shadowed restano montate come fallback `include_in_schema=False` (consolidato in M5, comportamento documentato). `api/routes.py` (4591 righe) = C (artefatto legacy conservato, escluso da `fase516._ingest_file` riga 381). Gate anti-collisione attivo in `test_route_registration.py`.

### 10.2 Frontend 3 path non in modulari
`/api/v1/accf`, `/api/v1/dcf` = BASE URL con subpath (mai root) → OK, serviti da subpath modulari. `/api/v1/system/process-info` = **chiamato ma inesistente** → drift consumer (AD-5) o endpoint mancante; va verificato.
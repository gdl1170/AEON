# M8 — SUITE TEST HYGIENE & BASELINE HARDENING

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M7 PASS (commit `d9002e01`); baseline certificata
`28a4dc2eadffd6f0` / manifest `11de6092fdaa89e7` byte-exact; server STOPPED;
working tree: solo residuo noto `frontend/tsconfig.tsbuildinfo`.

---

## 0. Regola ASSOLUTA (AD-10)

- Server STOPPED (verificato: nessun processo uvicorn/next; `lsof :8000/:3000`
  vuote).
- Baseline certificata `28a4dc2eadffd6f0` / `11de6092fdaa89e7` **IMMUTABILE**
  per tutta la milestone; ogni analisi/verifica la preserva byte-exact.
- M8 è una milestone di **TEST HYGIENE / REPRODUCIBILITY**: non refactoring del
  core. Qualsiasi problema applicativo non necessario all'igiene della suite
  viene registrato e lasciato fuori scope.
- Nessuna modifica alla baseline, nessun runtime persistente, nessun commit
  nella fase DESIGN/AUDIT.

## 1. Obiettivo

Eliminare i residui di contaminazione del filesystem emersi in M6/M7 e rendere
la suite complessiva **incapace di modificare gli artifact runtime reali**.

Principio architetturale:

```text
Un test non deve poter modificare lo stato runtime persistente del repository.
```

La baseline certificata deve rimanere byte-exact per tutta la milestone.

## 2. Scope

- **TD-011** — isolamento suite-level di `core.auth.USERS_FILE` (analogo TD-001).
- **TD-014** — untrack di `frontend/tsconfig.tsbuildinfo` + regola `.gitignore`.
- **M8-N1** — isolamento della work-dir di upload (`file_parser.upload_dir`).
- **M8-N2** — isolamento di `backend/data/knowledge_gaps.json`
  (`KnowledgeGapStore` default).
- **M8-N3** — isolamento di `backend/data/telemetry_cache.json`
  (`MetricsCollector._PERSIST_PATH`).
- **Subprocess isolation gate** — checklist automatizzabile, estensione AD-10 a
  ogni subprocess che avvia AEON (già conforme in M7, formalizzare il gate).
- **TD-013** — decisione documentata (vedi §7).

## 3. Non-scope

- Refactoring funzionale del core cognitivo (KAE, memory, KG, aeml, dcf).
- Modifica del modello auth/rate-limit (gap runtime FASE 6 → TD-015, non si
  implementa in M8 senza evidenza).
- Audit approfondito dei ~261 endpoint legacy shadowed (nessun finding).
- Modifiche alla baseline; modifiche a `backend/state.json`.
- Modifiche al comportamento production (isolamento SOLO lato test).

## 4. Baseline

| Item | SHA-256 | Stato |
| ---- | ------- | ----- |
| `backend/state.json` | `28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e` | byte-exact (FASE 0) |
| `backend/state.json.manifest` | `11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206` | byte-exact (FASE 0) |
| HEAD | `d9002e01` (M7) | server STOPPED; porta 8000/3000 libere |

Inventario iniziale artifact runtime (FASE 0): 9 `.state.*.tmp` + 10
`.vocab_*.tmp` residui di scrittura atomica pre-suite (gitignored), `uploads/`
(205 file), `data/users.json` (791 utenti), `observatory.db`/`rate_limit.db`
(stale/isolato), `data/*.json` runtime (telemetry_cache, knowledge_gaps,
acos_state).

## 5. Invarianti M8 (I-T*)

- **I-T1** — Nessun test modifica un artifact runtime reale (nuovi gap chiusi).
- **I-T2** — `USERS_FILE` sempre isolato nei test mutanti.
- **I-T3** — `SAVE_PATH` sempre isolato nei test mutanti.
- **I-T4** — i subprocess ereditano esclusivamente artifact path isolati.
- **I-T5** — baseline SHA-256 invariata pre/post suite.
- **I-T6** — working tree pulito dopo la suite, salvo artifact esplicitamente
  consentiti.
- **I-T7** — production behavior invariato.
- **I-T8** — clean clone riproducibile (suite → suite, tree pulito).

## 6. Threat model — contaminazione test

1. **Scrittura reale tramite API/route** (TestClient): `register` →
   `users.json`; `upload` → `uploads/`; query cognitive → `knowledge_gaps.json`
   via `state_manager.gap_store` / `cognitive_router._gap_store`.
2. **Scrittura tramite singleton costruiti a default** durante il boot dell'app
   nei test: `KnowledgeGapStore()` → `backend/data`; `MetricsCollector._PERSIST_PATH`
   hardcoded → `backend/data/telemetry_cache.json`.
3. **Ereditarietà nei subprocess**: un child che `import main` senza patchare i
   path prima dell'import eredita i path reali.
4. **Collection-order**: import a livello di modulo (`from main import app`)
   avviene PRIMA di ogni fixture → il redirect deve avvenire a conftest import
   time (lezione TD-001).
5. **File temporanei di scrittura atomica** (`.tmp`) orfani se il processo viene
   ucciso a metà scrittura.
6. **Artifact gitignored ≠ innocui**: l'accumulo silenzioso (es. utenti di test
   in `users.json`, file di test in `uploads/`) corrompe la riproducibilità.

## 7. TD-011 — USERS_FILE ISOLATION

### Evidenza (FASE 1)

- `core/auth.py:30`: `USERS_FILE` = modulo-global, letto a **call-time**
  (`path or USERS_FILE` in `_load_users/_save_users/_load_users_locked/
  _save_users_locked`). Nessun env, nessun singleton/cache del path. → **patchabile
  a runtime senza cambiare production behavior**.
- `tests/conftest.py` redirige `persistence.SAVE_PATH` e
  `persistence._ASSET_DIR` a `_TMP` (TD-001) ma **NON** `auth.USERS_FILE` →
  gap confermato.
- Writer non isolato (unico in-process): **`test_cookie_auth.py`** — 4
  registrazioni API per run via `TestClient(main.app)` (import a module level).
  Evidenza: `data/users.json` 779→791 durante la suite M7 (closeout); utente
  `m7roleprobe` dal run M7 pre-fix.
- Writer isolati già conformi: `test_admin_security.py` (monkeypatch
  `auth.USERS_FILE` per-test), M7 tests (tempdir + `M7_USERS_FILE`).
- Reader senza scrittura: `test_phase3_invariants`, `test_m6_ad8_poweruser`,
  `test_m6_ad7_rate_limit` (solo `create_token`), `test_api` (solo
  `create_token`).

### Remediation proposta (analoga TD-001)

In `tests/conftest.py`, dopo il redirect SAVE_PATH (import-time, PRIMA di ogni
module import):

```python
import core.auth as auth  # noqa: E402
auth.USERS_FILE = f"{_TMP}/users.json"
```

- Suite-level (session), collection-time: copre `test_cookie_auth` (module-level
  import di `main`).
- `test_admin_security` resta compatibile (monkeypatch per-test = override
  locale).
- Nessun mock fragile: patch di un modulo-global già letto a call-time.
- Subprocess: pattern M7 già conforme (child setta `auth.USERS_FILE` prima di
  `import main`); il gate §10 lo rende obbligatorio.

### Test che dimostrano la chiusura

```text
test → registrazione utente (API register) → modifica users.json in _TMP
repository data/users.json → SHA-256 invariato pre/post
```

## 8. TD-014 — TSCONFIG BUILD ARTIFACT

### Evidenza (FASE 2)

- `frontend/tsconfig.tsbuildinfo` (354 KB, JSON): aggiunto nel **initial commit**
  (`d371416b`), mai intenzionale.
- Generato automaticamente a ogni `tsc --noEmit` / `next build`: `tsconfig.json`
  ha `"incremental": true` + `"noEmit": true` → cache di tipo rigenerata a ogni
  typecheck (evidenza: file modificato dopo ogni gate tsc).
- NON necessario al build: è una cache; `tsc --noEmit`/`next build` la
  rigenerano.
- `.gitignore` ha `dist/`, `build/`, `.next/` ma **NON** `*.tsbuildinfo`.
- Altri artifact frontend analoghi: `.next/` (gitignored), `node_modules/.cache`
  (non tracked). Nessun altro `*.tsbuildinfo` tracked.

### Remediation proposta (NON eseguita in design)

1. `git rm --cached frontend/tsconfig.tsbuildinfo`
2. Aggiungere `*.tsbuildinfo` a `.gitignore`
3. Verifiche: `tsc --noEmit` exit 0; working tree pulito; clean clone →
   `npm ci` → `tsc --noEmit` → `npm test` riproducibile.

## 9. TD-013 — RESET WORK-DIR (E-CONTRACT-001)

### Evidenza (FASE 3)

- Frontend `FileUploader.tsx:361-376` `handleUnlinkDir`: azione viva "unlink
  work directory" → pulizia locale + POST best-effort
  `{path:""}` verso `/files/work-dir`.
- Backend `web_files.py` POST `/files/work-dir`: `path` vuoto → 400 "Path cannot
  be empty"; `set_work_dir` richiede path assoluto non vuoto; il server **non ha
  concetto di reset** (l'`upload_dir` resta l'ultimo path impostato).
- Frontend ingoia il 400 (`catch {}`) e mostra "Files will be stored on server
  only" — messaggio semanticamente falso (il server non torna a `backend/uploads`).
- Default `upload_dir` = `backend/uploads` (`file_parser.py:85`, auto-creato).
- Il percorso frontend **NON è morto**: è l'azione unlink attiva.

### Decisione

**C — Mantenere TD-013 DEFERRED con motivazione documentata.**

Motivazione:
1. È un **behavioral contract gap** frontend↔backend, non un problema di hygiene
   della suite.
2. Eliminare il percorso morto (opzione B) cambierebbe il contratto UX (l'utente
   perde il best-effort reset e il messaggio "server only") senza guadagno di
   riproducibilità.
3. Contrattualizzare il reset (opzione A) richiede una decisione semantica sul
   default post-reset dell'`upload_dir` → appartiene a una milestone di
   comportamento runtime, fuori dallo scope hygiene di M8.
4. Registrato con status DEFERRED e rationale; nessuna azione in M8.

## 10. ARTIFACT ISOLATION MATRIX (FASE 4)

| Artifact | Production path | Test writer | Isolated? | Mechanism | Risk |
| -------- | --------------- | ----------- | --------- | --------- | ---- |
| state.json + manifest (baseline) | `backend/state.json` (+manifest) | conftest redirect SAVE_PATH (TD-001) | **SI** | patch import-time `persistence.SAVE_PATH` → `_TMP` | Low |
| state_assets (vocab) | `backend/state_assets/` | conftest `_ASSET_DIR` + `test_benchmark` | **SI** | patch import-time `persistence._ASSET_DIR` → `_TMP` | Low |
| recovery_artifacts | `state.json.recovery_artifacts.json` | derivato da SAVE_PATH | **SI** | path derivato da `SAVE_PATH` rediretto | Low |
| **users.json** | `backend/data/users.json` | `test_cookie_auth` (4/run) | **NO** | nessuno → **TD-011** | Medium |
| **uploads/** | `backend/uploads/` | `test_api.test_upload_file` | **NO** | nessuno → **M8-N1** | Low-Med |
| **knowledge_gaps.json** | `backend/data/knowledge_gaps.json` | `KnowledgeGapStore()` default (state_manager/cognitive_router) | **NO** | nessuno → **M8-N2** | Medium |
| **telemetry_cache.json** | `backend/data/telemetry_cache.json` | `MetricsCollector._PERSIST_PATH` hardcoded | **NO** | nessuno → **M8-N3** | Low-Med |
| acos_state.json | `backend/data/acos_state.json` | `test_acos` | **SI** | env `ACOS_STATE_PATH` → tmp_path | Low |
| rate_limit.db | `backend/rate_limit.db` | `test_rate_limit_store` | **SI** | `db_path` esplicito → tmp | Low |
| observatory.db | `backend/observatory.db` | nessuno (mtime Jul 12, stale) | **EXPLICITLY READ-ONLY** | nessun writer | None |
| .jwt_secret | `backend/data/.jwt_secret` | nessuno (esiste; scritto solo se assente) | **EXPLICITLY READ-ONLY** | `_ensure_jwt_secret` legge | None |
| data/*.json (language, learning, terra) | `backend/data/*.json` | nessuno | **EXPLICITLY READ-ONLY** | nessun writer | None |

**Gap totali: 4 (TD-011, M8-N1, M8-N2, M8-N3).**

### Remediation per i gap (solo design)

- **M8-N1 (uploads)**: in conftest, dopo la costruzione dello stato
  (fixture module `_aeon_state_isolation`), reindirizzare
  `get_state().file_parser.upload_dir = f"{_TMP}/uploads"`. `_feed_file_to_memory`
  (test_fase511) non scrive su disco → nessun altro writer.
- **M8-N2 (knowledge_gaps)**: in conftest (import-time), patch
  `core.knowledge_gap_store.DEFAULT_DATA_DIR` → `_TMP` (o `GAP_FILE_NAME` path).
  `KnowledgeGapStore(data_dir or DEFAULT_DATA_DIR)` legge il global a
  construction time → copre `state_manager.gap_store` e
  `cognitive_router._gap_store` (i test già passano `tmp_path` esplicito).
- **M8-N3 (telemetry)**: in conftest (import-time), patch
  `core.error_handling.MetricsCollector._PERSIST_PATH` → `f"{_TMP}/telemetry_cache.json"`.

## 11. SUBPROCESS ISOLATION CONTRACT (FASE 5)

Ogni subprocess che avvia AEON (`import main` o entry point) DEVE:

1. settare `persistence.SAVE_PATH` e `persistence._ASSET_DIR` in tempdir;
2. settare `auth.USERS_FILE` in tempdir;
3. settare `_sm.file_parser.upload_dir` in tempdir (se usa uploads);
4. `cwd` controllato e determinato;
5. environment controllato (niente `AEON_RATE_LIMIT_DB`/path reali in scrittura);
6. shutdown deterministico (timeout, `SystemExit`, nessun listener residuo);
7. nessun processo orfano (wait con timeout, verifica post).

### Stato attuale (audit)

| Test | Boot app? | SAVE_PATH | USERS_FILE | ASSET | upload_dir | cwd | Orfani |
| ---- | --------- | --------- | ---------- | ----- | ---------- | --- | ------ |
| test_m7_cold_start | SI | tmp ✓ | tmp ✓ | tmp ✓ | n/a | os.getcwd() | nessuno |
| test_m7_recovery | SI | tmp ✓ | tmp ✓ | via SAVE_PATH | n/a | cwd | nessuno |
| test_m7_auth_roles | SI | tmp ✓ | tmp (env M7_USERS_FILE) ✓ | n/a | n/a | os.getcwd() | nessuno |
| test_m6_ad3_lazy_import | NO (import only) | n/a | n/a | n/a | n/a | "." | nessuno |
| test_phase2_persistence_safety | NO (scrive su tmp) | tmp ✓ | n/a | n/a | n/a | default | nessuno |
| test_shutdown_cleanup | NO | n/a | n/a | n/a | n/a | BACKEND_ROOT | nessuno |

**Stato: PASS** — nessun subprocess scrive artifact reali. Formalizzare come
gate automatizzabile (checklist §10 + test dedicato di verifica post-suite).

## 12. GAP RUNTIME (FASE 6 — SOLO AUDIT)

1. **Multi-worker rate-limit semantics / wiring `rate_limit_store.py`**:
   `main.py` usa un budget process-local (`_rate_hits`, 60/60s); il
   `RateLimitStore` (SQLite, restart-proof, multi-worker, reset-limit 3/5min) è
   **implementato e testato ma NON cablato** nell'app. Il docstring del modulo
   dichiara il rischio (restart bypass del reset-limit). Evidenza concreta del
   rischio: media. Però è una **feature runtime** (wiring), fuori dallo scope
   hygiene di M8. → **registrare come TD-015 (candidato, out-of-scope M8)**.
2. **Deep error-path ~261 legacy endpoint** (`api/_routes_legacy.py`, shadowed):
   nessuna evidenza di bug; M7 ha già coperto gli error contract sulle route
   vive. → **NON un finding**; non creare debt artificiale.

## 13. PIANO DI IMPLEMENTAZIONE (per la fase implementation, NON eseguita)

1. conftest: redirect `auth.USERS_FILE` (+ M8-N2, M8-N3 patch) e
   `file_parser.upload_dir` (fixture module).
2. Test proof di chiusura per TD-011/M8-N1/N2/N3 (SHA pre/post artifact reali).
3. `git rm --cached frontend/tsconfig.tsbuildinfo` + `.gitignore` `*.tsbuildinfo`.
4. Formalizzare subprocess isolation gate (checklist + test).
5. Regressione completa (backend 2863+, frontend 23, tsc, ruff).
6. TD register: TD-011/014 → RISOLTO; TD-013 DEFERRED motivato; TD-015 OPEN.

## 14. TEST GATES (fase implementation)

- Suite backend completa: `2863+ passed / 0 failed`, coverage ≥60%.
- Frontend: Jest `23/23`, `tsc --noEmit` exit 0.
- Ruff: 0 errori.
- Secret scan: pulito.
- Baseline byte-exact pre/post (`28a4dc2e` / `11de6092`).
- Artifact reali immutati pre/post suite (users.json, uploads/, knowledge_gaps,
  telemetry_cache).
- Working tree pulito post-suite (salvo residuo consentito).

## 15. ROLLBACK

- Il fix di conftest è a un solo file: revert = ripristino del file precedente.
- `git rm --cached tsconfig.tsbuildinfo` + `.gitignore`: revert = `git restore
  --staged` + rimozione riga.
- Baseline non viene mai toccata; rollback sempre possibile con restore
  byte-exact dalla baseline certificata.

## 16. DEFINITION OF DONE

CODE ✓ (solo test/conftest/gitignore) TEST ✓ INVARIANTS (I-T1..I-T8) ✓
RUNTIME ✓ PERSISTENCE ✓ (baseline immutata) RESTART ✓ SNAPSHOT ✓ RESTORE ✓
AUDIT ✓ DOCUMENTATION ✓ (00_DESIGN + report + TD register).

## 17. RELAZIONE CON LA COSTITUZIONE

- **§11.5** (Immutabilità baseline durante audit): fondamento di AD-10; M8
  estende l'obbligo di destinazione isolata da SAVE_PATH a **tutti** gli artifact
  runtime persistenti (users, uploads, knowledge_gaps, telemetry).
- **§12** (Development Rules): lifecycle obbligatorio; classificazione; livelli
  di test 1-4; DoD; regola di STOP (§12.5).
- **§19** (M4 — persistence/dirty consolidation): precedente strutturale —
  TD-001 (isolamento SAVE_PATH) risolto in M4 con il pattern "redirect a
  conftest import-time". M8 applica lo **stesso pattern** agli altri artifact
  (TD-011, M8-N1/N2/N3).
- **AD-10**: regola assoluta, invariata.

## 18. SCOPE FINALE M8 (proposta)

1. TD-011: isolamento `USERS_FILE` suite-level (conftest) + test di chiusura.
2. TD-014: untrack `tsconfig.tsbuildinfo` + `.gitignore`.
3. M8-N1: isolamento `file_parser.upload_dir` nei test.
4. M8-N2: isolamento `knowledge_gaps.json` nei test.
5. M8-N3: isolamento `telemetry_cache.json` nei test.
6. Subprocess isolation gate formalizzato (checklist + test).
7. TD-013: decisione C (DEFERRED motivato) — nessuna azione.
8. TD-015: registrato (RateLimitStore unwired), **fuori** dall'implementazione M8.
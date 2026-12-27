# M7 — POST_M7_AUDIT_REPORT

**Data:** 2026-08-16
**Milestone:** M7 — Runtime / E2E Contract Hardening
**Audit:** indipendente dai test M7 (verifica di secondo livello sui deliverable, sul runtime reale e sulle evidenze prodotte)
**Preflight M7:** M6 PASS certificato; baseline pre-M7 `28a4dc2eadffd6f0` / manifest `11de6092fdaa89e7` byte-exact; server STOPPED.

---

## 0. Metodo

L'audit verifica i deliverable M7 (design, matrici, test, baseline) e il
comportamento reale del runtime con evidenza riproducibile:

- rilettura delle matrici prodotte (API_CONTRACT_MATRIX, ERROR_CONTRACT_MATRIX,
  REALTIME_REPORT, AUTH_ROLE_MATRIX);
- spot-check dei caller frontend dichiarati (authStore, aeonStream, neuralStore)
  e delle route backend (OpenAPI);
- esecuzione dei 8 file di test M7 (136 test) e della regressione completa;
- verifica baseline byte-exact pre/post suite (AD-10);
- fase518 integrity, ruff sui file M7, secret scan, frontend tsc/jest.

---

## 1. Verifica per area

### 1.1 API contract (I-R1)
- Matrice reale prodotta: 211 chiamate frontend (127 GET, 78 POST, 3 DELETE,
  3 SSE) → **211/211 match** con route modulari documentate (OpenAPI 672 path,
  esclusi legacy shadowed). 0 MISS, 0 endpoint frontend critici su legacy.
- Spot-check in audit: `stores/authStore.ts:37` → `/api/v1/auth/login` OK;
  `services/aeonStream.ts` → `/api/v1/stream/cognitive` OK;
  `stores/neuralStore.ts:243` → `/api/v1/observatory/metrics/stream` OK;
  backend route presenti (auth.py, stream.py, observatory_neural.py).
- OpenAPI reale: `/api/v1/ask`, `/auth/login`, `/stream/cognitive`,
  `/observatory/metrics/stream`, `/lineage/snapshots`, `/lineage/snapshots/activate`,
  `/dcf/start`, `/dcf/aeml/parameters/update`, `/health`, `/metrics` tutti presenti.
- **Verdetto: PASS.**

### 1.2 Frontend/backend parity (I-R2)
- Nessun mismatch silenzioso tra frontend service/client ↔ route FastAPI.
- WebSocket (`aeonWebSocket.ts`) documentato come fuori contratto reale
  (WS_URL default vuoto, nessun consumer): fallback polling HTTP verificato.
- **Verdetto: PASS.**

### 1.3 Auth (I-R3)
- Matrice 5 identità verificata (subprocess AEON_ENV=production + API-key):
  anonymous POST → 401; invalid token → 401; API-key errata → 401; API-key
  valida → 200; JWT poweruser → 200; `/health` NO_AUTH → 200.
- Flusso register→login→me→logout→token-revocato: PASS.
- **Verdetto: PASS.**

### 1.4 Role (I-R4 authorization boundary)
- `dcf/start`: 401 senza token, 403 per user, 200/503 per poweruser
  (503 = engine non inizializzato, contratto M6).
- AEML write (parameters/update) enforced `require_poweruser`.
- `require_poweruser` unit: 401 senza session.
- **Verdetto: PASS.**

### 1.5 Rate limit (contratto AD-7/M6)
- Key `user:<sub>` fallback `ip:<host>`; 60/60s; sliding window;
  GET e path non-api exempt; `/stream/inject` (POST su /api/*) limitata.
- 8 test dedicati (unit sul middleware reale).
- **Verdetto: PASS.**

### 1.6 Realtime (I-R7)
- SSE vero: `/stream/cognitive`, `/observatory/stream`,
  `/observatory/metrics/stream` (frame `connected` + eventi `data:` dal bus).
- Fallback polling JSON: `/stream/state`, `/stream/statistics`.
- `/stream/inject` pubblica `concept.created` ricevuto dal generator.
- WebSocket: 0 path WS in OpenAPI, nessun consumer → fuori contratto (documentato).
- 9 test dedicati.
- **Verdetto: PASS.**

### 1.7 /ask (G5)
- Schema minimo, IT, EN, computational, neural_lm, conversation context,
  persistenza post-risposta (bg_persist), no-500 su input casuali.
- Cold-start probe subprocess: POST /ask → 200.
- **Verdetto: PASS.**

### 1.8 Persistence / shutdown (I-R9, contratto M4)
- Subprocess: boot → /ask (muta stato) → `persist(force)` + `flush(30)` → file
  scritto e JSON valido; restart → restore con continuità (RPO ≤30s + flush
  shutdown). SAVE_PATH isolato.
- **Verdetto: PASS.**

### 1.9 Recovery (I-R10)
- Stato corrotto senza backup → boot fail-closed (no boot silenzioso).
- Stato corrotto con backup valido → `recover_state()` ripristina (JSON valido).
- SAVE_PATH isolato.
- **Verdetto: PASS.**

### 1.10 KAE authority (I-R6)
- Nessun test M7 o endpoint bypassa la write authority. Le mutazioni passano
  dalle route (che passano dalla KAE/state manager) o dal gateway `persist`.
- Nessun codice M7 introduce mutazioni KG dirette.
- **Verdetto: PASS.**

### 1.11 State isolation (I-R5) / AD-10
- conftest reindirizza `persistence.SAVE_PATH` per tutta la suite.
- Subprocess M7 (cold start, recovery, auth) isolano `SAVE_PATH` + `USERS_FILE`
  in tempdir dopo i fix M7-TEST-001/002.
- **Verdetto: PASS (dopo fix, vedi §3).**

### 1.12 Startup / cold start (I-R8)
- Subprocess: import → TestClient boot → `/health` 200, `/docs` 200,
  `/openapi.json` 200, `/api/v1/ask` 200. Deterministico.
- **Verdetto: PASS.**

### 1.13 Shutdown (I-R9)
- Nessun deadlock; `persist(force=True)` + `flush(timeout=30)` eseguiti;
  nessun processo AEON residuo (ps/lsof vuoti).
- **Verdetto: PASS.**

### 1.14 Git
- Working tree: solo file M7 (8 test) + `recovery/development/M7/` untracked;
  `frontend/tsconfig.tsbuildinfo` residuo noto M6 (tracked).
- **Verdetto: PASS (con residuo noto).**

### 1.15 Baseline (I-R12 / G13)
- Pre-M7 frozen `28a4dc2eadffd6f0` byte-exact; post-suite byte-exact.
- Nuova baseline M7 creata in `recovery/development/M7/baseline/`
  (byte-identical, assenza di mutazione di stato).
- **Verdetto: PASS.**

---

## 2. Evidenze quantitative

| Metric | Valore |
| ------ | ------ |
| Test M7 dedicati | 136 (8 file) |
| Regressione completa backend | **2863 passed / 0 failed / 2 skipped / 2 xfailed** |
| Coverage | **68.60%** (≥ 60%) |
| fase518 integrity | PASS (0 protected file modified) |
| Ruff (file M7) | 0 errori |
| Secret scan | pulito (nessun secret reale nei file M7) |
| Frontend tsc --noEmit | exit 0 |
| Frontend Jest | 23/23 |
| Baseline pre-M7 | byte-exact |
| Server | STOPPED |

---

## 3. Findings

### M7-F-001 — Isolamento `USERS_FILE` mancante nei test M7 auth (RISOLTO in M7)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-001 |
| SEVERITY | **High** |
| EVIDENCE | `test_m7_auth_roles.py` registrava utenti su `backend/data/users.json` reale (gitignored runtime artifact): ri-run → `400 "Username already exists"` (utente `m7roleprobe`). |
| IMPACT | Inquinamento del file utenti di runtime; test non idempotente (fail al secondo run). |
| CAUSE | `core.auth.USERS_FILE` non reindirizzato in test (conftest isola solo `SAVE_PATH`); pattern di isolamento usato solo da `test_admin_security.py`. |
| INVARIANT | I-R5 (state isolation) / AD-10 (nessun runtime file mutato dai test). |
| REMEDIATION | Fixture module-scoped in `test_m7_auth_roles.py` che isola `auth.USERS_FILE` in tempdir + seed admin; subprocess production redirect via env `M7_USERS_FILE`. |
| PRIORITY | Alta — RISOLTO, verifica: 9/9 test auth PASS, `data/users.json` non modificato dal run. |

### M7-F-002 — Probe production scriveva su `backend/state.json` reale (RISOLTO in M7)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-002 |
| SEVERITY | **High** |
| EVIDENCE | Il probe subprocess di `test_m7_auth_roles.py` (AEON_ENV=production) bootava l'app senza reindirizzare `persistence.SAVE_PATH`; su shutdown lifespan `persist(force)+flush` scriveva su `backend/state.json` (runtime hash `d8287569…` → `f8eb07c7…`). |
| IMPACT | Violazione AD-10: processo di test che scriveva il file di stato di runtime. |
| CAUSE | `SAVE_PATH` non isolato nel probe (a differenza di cold_start/recovery). |
| INVARIANT | I-R5 / AD-10 / G13. |
| REMEDIATION | Redirect `persistence.SAVE_PATH` + `_ASSET_DIR` in tempdir nel probe; ripristino `backend/state.json` byte-exact alla baseline certificata (`28a4dc2eadffd6f0`); verifica post-fix: hash invariato dopo run. |
| PRIORITY | Alta — RISOLTO, verifica: state.json `28a4dc2eadffd6f0` invariato dopo suite completa. |

### M7-F-003 — Contaminazione pre-sessione del runtime `backend/state.json` (documentato)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-003 |
| SEVERITY | Medium |
| EVIDENCE | All'avvio della sessione M7 il runtime `backend/state.json` era `d8287569…` (≠ valore M6 `330801e012…`) — conseguenza di run precedenti con probe non isolato (stesso difetto M7-F-002). |
| IMPACT | Nessuno sul sistema (file gitignored, non baseline); ha comunque reso non verosimile la claim "invariato da M6". |
| CAUSE | Probe auth production della sessione precedente senza isolamento SAVE_PATH. |
| INVARIANT | G13 (baseline), AD-10. |
| REMEDIATION | Ripristino `backend/state.json` byte-exact alla baseline certificata; fix M7-F-002 impedisce future mutazioni. |
| PRIORITY | Media — RISOLTO (restore + fix). |

### M7-F-004 — Debito preesistente: `backend/data/users.json` accumula utenti di test nell'intera suite (OPEN)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-004 |
| SEVERITY | Low |
| EVIDENCE | `backend/data/users.json` contiene 779 utenti (perftest, cookie_user_*, user, ecc.) accumulati dai run della suite storica; solo `test_admin_security.py` e (da M7) `test_m7_auth_roles.py` isolano `USERS_FILE`. |
| IMPACT | File runtime cresce; nessun impatto su baseline/segreti; igiene dei test non omogenea. |
| CAUSE | `USERS_FILE` non isolato a livello di conftest di sessione (solo `SAVE_PATH` lo è). |
| INVARIANT | I-R5 (esteso agli artifact runtime). |
| REMEDIATION | (futuro) redirect `core.auth.USERS_FILE` in `tests/conftest.py` per l'intera suite. |
| PRIORITY | Bassa — OPEN, registrato in TD register (TD-011). |

### M7-F-005 — Behavioral gap frontend↔backend: reset work-dir (E-CONTRACT-001, DEFERRED)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-005 |
| SEVERITY | Low |
| EVIDENCE | `FileUploader.tsx` invia `{path:""}` per azzerare la work-dir; il backend risponde 400 ("Path cannot be empty"); il frontend ingoia l'errore (catch vuoto). Documentato in ERROR_CONTRACT_MATRIX (E-CONTRACT-001). |
| IMPACT | Intent "reset" non supportato lato backend; nessun crash. |
| CAUSE | Semantica di reset non contrattualizzata. |
| INVARIANT | I-R4 (error contract) — il 400 è deterministico, nessun FAIL di contract. |
| REMEDIATION | (futuro backlog) contrattualizzare reset work-dir o rimuovere il percorso frontend morto. |
| PRIORITY | Bassa — DEFERRED. |

### M7-F-006 — Input acceptance lenient su /ask, /lineage/birth, /algebra/integrate (INFO)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-006 |
| SEVERITY | Info |
| EVIDENCE | `{question:""}` su /ask → 200 (risposta gap-aware); `{}` su birth/integrate → 200 con default/delta-zero. Mai 500. Documentato (E-CONTRACT-002). |
| IMPACT | Nessuno; comportamento cognitivo deliberato (lenient). |
| CAUSE | Design. |
| INVARIANT | I-R4 — nessun FAIL (200 con output valido ≠ errore). |
| REMEDIATION | Nessuna. |
| PRIORITY | — Documentato. |

### M7-F-007 — Deviazione minore dal piano test del design (DOC)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-007 |
| SEVERITY | Info |
| EVIDENCE | `00_DESIGN.md` §11 elenca `test_m7_api_contract.py` e `test_m7_shutdown_persistence.py`; la copertura reale è fornita da `test_m7_e2e_critical.py` (contract parity) e `test_m7_cold_start.py` (shutdown/persistence). |
| IMPACT | Nessuno funzionale; coerenza doc/test da riallineare. |
| CAUSE | Piano test scritto prima della realizzazione. |
| INVARIANT | G1/G7 — copertura presente, solo nomenclatura diversa. |
| REMEDIATION | Aggiornare §11 del design o aggiungere i 2 file come alias (non necessario). |
| PRIORITY | Bassa — DOC note. |

### M7-F-008 — Residuo M6 noto: `frontend/tsconfig.tsbuildinfo` tracked (OPEN, preesistente)

| Campo | Valore |
| ----- | ------ |
| ID | M7-F-008 |
| SEVERITY | Low |
| EVIDENCE | File tracked che si rigenera a ogni `tsc` (working tree: `M frontend/tsconfig.tsbuildinfo`). |
| IMPACT | Rumore nel working tree; nessun impatto funzionale. |
| CAUSE | Tracked erroneamente in passato (pre-M5). |
| INVARIANT | — |
| REMEDIATION | (futuro) `git rm --cached` + `.gitignore`. |
| PRIORITY | Bassa — OPEN, già noto a M6. |

---

## 4. Conclusione audit

Tutti i gate critici M7 (G1..G14) risultano PASS con evidenza riproducibile.
Due finding High (M7-F-001, M7-F-002) identificati e risolti in M7 con fix
minimo di isolamento test (nessun refactoring applicativo). Nessun 500 da input
invalido; nessun mismatch contract critico; baseline byte-exact; server STOPPED.

**Audit verdict: M7 — PASS.**
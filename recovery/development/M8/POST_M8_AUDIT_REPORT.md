# POST-M8 AUDIT REPORT — Suite Test Hygiene & Baseline Hardening

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M8 DESIGN READY (approvato); baseline `28a4dc2eadffd6f0` /
`11de6092fdaa89e7` byte-exact; server STOPPED.

---

## 1. Baseline lock (pre-implementazione)

| Check | Risultato |
|-------|-----------|
| Server | STOPPED (nessun uvicorn/next/python AEON) |
| Listener 8000/3000 | liberi |
| `backend/state.json` | `28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e` ✓ |
| `backend/state.json.manifest` | `11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206` ✓ |
| Git status | `M frontend/tsconfig.tsbuildinfo` + `?? recovery/development/M8/` |
| HEAD | `d9002e01` (M7) |

## 2. Modifiche implementate

| File | Modifica |
|------|----------|
| `backend/tests/conftest.py` | Redirect suite-level (import-time): `auth.USERS_FILE` → `_TMP/users.json` (TD-011); `knowledge_gap_store.DEFAULT_DATA_DIR` → `_TMP` (M8-N2); `MetricsCollector._PERSIST_PATH` → `_TMP/telemetry_cache.json` (M8-N3); default `FileParser.upload_dir` → `_TMP/uploads` (M8-N1) |
| `backend/tests/m8_isolation.py` | **NUOVO** helper condiviso per subprocess: `isolate(tmp)` installa tutti i redirect prima di `import main` (contratto I-T4) |
| `backend/tests/test_m8_artifact_isolation.py` | **NUOVO** test matrix M8.7 (A–F + redirect installato) |
| `backend/tests/test_m7_cold_start.py` | Subprocess rifattorizzati su `m8_isolation.isolate()` (SAVE_PATH/ASSET/USERS + knowledge_gaps + telemetry + upload) |
| `backend/tests/test_m7_recovery.py` | Idem (2 script) |
| `backend/tests/test_m7_auth_roles.py` | Idem (probe production) |
| `.gitignore` | Aggiunto `*.tsbuildinfo` (TD-014) |
| `frontend/tsconfig.tsbuildinfo` | `git rm --cached` (TD-014) |
| `recovery/development/TECHNICAL_DEBT_REGISTER.md` | TD-011/014 RISOLTO; TD-013 DEFERRED (decisione C); TD-015 OPEN |

**Nessuna modifica al codice applicativo (`core/`, `api/`, `main.py`), alla baseline o al comportamento production.**

## 3. Finding risolti

| Finding | Remediation | Evidenza |
|---------|-------------|----------|
| TD-011 (users.json) | conftest redirect `USERS_FILE` | `data/users.json` `76ec5348…` invariato pre/post suite; `test_a` registra → solo temp |
| M8-N1 (uploads/) | default `FileParser.upload_dir` → temp | `uploads/` 203 entry invariato; `test_b` upload → file in temp |
| M8-N2 (knowledge_gaps) | `DEFAULT_DATA_DIR` → temp (in-process + subprocess via helper) | `data/knowledge_gaps.json` `16e62507…` invariato post-suite |
| M8-N3 (telemetry) | `MetricsCollector._PERSIST_PATH` → temp | `data/telemetry_cache.json` `98af051e…` invariato |
| TD-014 (tsbuildinfo) | untrack + gitignore | `tsc --noEmit` PASS; file rigenerato e ignorato |

## 4. Gap residuo trovato durante l'audit e chiuso

Durante la prima regressione la suite completa modificava `data/knowledge_gaps.json`
(contaminazione 17:37): i subprocess M7 che colpiscono `/api/v1/ask` registravano
knowledge gap sul path reale (I-T4 violato). Risolto con l'helper `m8_isolation.py`
e il refactor dei 3 file subprocess M7. Verificato: SHA invariato dopo la suite.

La contaminazione `data/knowledge_gaps.json` registrata alle 16:52/17:37 è
**preexisting** (suite pre-M8); il file è sigillato dalle suite future.

## 5. Artifact matrix pre/post

| Artifact | Pre (SHA/valore) | Post (SHA/valore) | Classificazione |
|----------|-------------------|--------------------|-----------------|
| `backend/state.json` | `28a4dc2e…` | `28a4dc2e…` | PREEXISTING (byte-exact) |
| `backend/state.json.manifest` | `11de6092…` | `11de6092…` | PREEXISTING |
| `backend/data/users.json` | `76ec5348…` (791) | `76ec5348…` | PREEXISTING |
| `backend/data/knowledge_gaps.json` | `16e62507…` | `16e62507…` | PREEXISTING (contaminazione pre-M8 sigillata) |
| `backend/data/telemetry_cache.json` | `98af051e…` | `98af051e…` | PREEXISTING |
| `backend/uploads/` | 203 file | 203 file | PREEXISTING |
| `.state.*.tmp` | 8 residui | invariati | PREEXISTING |
| `frontend/tsconfig.tsbuildinfo` | rigenerato | ignorato | M8-EXPECTED (TD-014) |

**UNEXPECTED: 0.**

## 6. Subprocess isolation gate

| Subprocess | Bootstrap | SAVE_PATH | USERS | ASSET | knowledge_gaps | telemetry | upload | Orfani |
|------------|-----------|-----------|-------|-------|----------------|-----------|--------|--------|
| M7 cold_start (2 script) | `m8_isolation.isolate` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | nessuno |
| M7 recovery (2 script) | `m8_isolation.isolate` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | nessuno |
| M7 auth_roles prod probe | `m8_isolation.isolate` | ✓ | ✓ (M7_USERS_FILE) | ✓ | ✓ | ✓ | ✓ | nessuno |
| M8 gate (test_e) | `m8_isolation.isolate` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | nessuno |
| M6 ad3 lazy import | n/a (read-only) | — | — | — | — | — | — | nessuno |
| phase2 persistence_safety | tmp_path esplicito | ✓ | — | — | — | — | — | nessuno |
| shutdown_cleanup | n/a (no app boot) | — | — | — | — | — | — | nessuno |

**GATE: PASS** — nessun subprocess può scrivere un artifact persistente reale.

## 7. Gate di qualità

| Gate | Risultato |
|------|-----------|
| Backend suite | **2870 passed / 0 failed** (2 skipped, 2 xfailed) |
| Coverage | **68.61%** (≥60%) |
| Frontend Jest | **23/23** |
| TypeScript `tsc --noEmit` | **PASS** (exit 0) |
| Ruff (file M8 + M7 modificati) | **PASS** (0 errori) |
| Secret scan | **PASS** |
| fase518 | **85 passed** |
| Baseline | **PASS** (byte-exact pre/post) |
| Artifact sweep | **PASS** (0 UNEXPECTED) |

## 8. Status TD

- TD-011 → **RISOLTO in M8**
- TD-014 → **RISOLTO in M8**
- TD-013 → **DEFERRED** (decisione C, motivazione invariata)
- TD-015 → **OPEN** (`RateLimitStore` unwired, fuori scope M8)

## 9. Rollback

- conftest/helper/test: revert a file unico; l'isolamento è un patch di test,
  nessun effetto su production.
- TD-014: `git restore --staged frontend/tsconfig.tsbuildinfo` + rimozione riga
  `.gitignore`.
- Baseline: mai toccata; restore byte-exact sempre disponibile da
  `recovery/phase4/baseline/`.

## 10. Server / git

- Server: **STOPPED**; listener 8000/3000 liberi; nessun processo AEON.
- Working tree post-implementazione: modifiche M8 in corso di commit (M8.13).
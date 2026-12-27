# M7 — RUNTIME / E2E CONTRACT HARDENING

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M6 PASS; baseline pre-M7 `28a4dc2eadffd6f0` byte-exact; server STOPPED; working tree pulito (solo `frontend/tsconfig.tsbuildinfo` residuo noto M6).

---

## 0. Regola ASSOLUTA (AD-10)

- Server STOPPED (verificato: nessun uvicorn/next; lsof :8000/:3000 vuote).
- Baseline congelata `28a4dc2eadffd6f0` / manifest `11de6092fdaa89e7` **immutabile**; runtime `backend/state.json` è un work artifact gitignored (non tracked da M5), invariato da M6.
- M7 NON tocca la baseline; ogni test runtime usa SAVE_PATH isolato.

## 1. Obiettivo

Dimostrare che l'architettura consolidata in M4–M6 funziona come sistema runtime: contratto API frontend↔backend, error contract, auth/role, rate-limit, realtime, cold-start, shutdown/persistence, recovery. M7 NON è refactoring architetturale: prima verificare, poi classificare, solo poi correggere (minimamente).

## 2. Scope

- API contract matrix (frontend chiamate → backend route reali).
- E2E endpoint critici realmente consumati dal frontend + authority/security.
- Error contract matrix (4xx/5xx deterministici).
- `/api/v1/ask` cognitivo E2E (inclusa la regressione `bg_persist` M6).
- Realtime SSE (cognitive/state/statistics/observatory) + fallback polling; WebSocket documentato (out of scope pratico).
- Auth/role matrix (anonymous/invalid/user/poweruser/API-key).
- Rate-limit contract M6 (`user:<sub>` / `ip:<host>`, 60/60s, fail-safe).
- Cold-start, shutdown/persistence, recovery in ambiente isolato.
- Bug fix solo minimo con regression test (policy §14).

## 3. Non-scope

- Refactoring funzionale core cognitivi (KAE, memory, KG).
- Nuove autorizzazioni / cambio del modello auth.
- Modifica del modello rate-limit se il contratto è soddisfatto.
- Test indiscriminato dei ~261 endpoint legacy shadowed.
- Modifiche alla baseline; modifiche a `backend/state.json`.

## 4. Stato verificato del runtime (FASE 0 esplorativa)

| Area | Stato reale |
| ---- | ----------- |
| Router | 35 modulari + `legacy_router` (261 route shadowed, `include_in_schema=False`); `api/routes.py` morto (C) |
| Auth | middleware `auth_middleware` (main.py:43): API-key → JWT/cookie → 401; `is_auth_required` esenta `/health` + `/api/v1/stream/*` |
| Rate-limit | `rate_limit_middleware` (main.py): `user:<sub>` fallback `ip:<host>`, 60 mutazioni/60s, 429 |
| Poweruser | `core.auth.require_poweruser` su `dcf/start` + AEML write (M6) |
| SSE reali | `/api/v1/stream/cognitive`, `/api/v1/stream/state`, `/api/v1/stream/statistics` (SSEManager); `/api/v1/observatory/stream`, `/api/v1/observatory/metrics/stream` (observatory_neural) |
| WebSocket | frontend `aeonWebSocket.ts` con `NEXT_PUBLIC_AEON_WS_URL` default vuoto → fallback polling; **nessun consumer reale** |
| `/ask` | route `ask.py` (modulare), `bg_persist` ripristinato in M6; `_ask_executor` (executor di thread) |
| Persistence | M4 contract: `_dirty_modules` unica authority, RPO ≤30s, shutdown `persist(force)+flush(30)` |
| Recovery | fail-closed (`NoValidBackup`), test M4 |
| Runtime state.json | gitignored work artifact, manifest invariato |

## 5. Contratti runtime da testare

| Contratto | Invariante | Evidenza |
| --------- | ---------- | -------- |
| API contract | I-R1 | matrice endpoint + E2E |
| Frontend/backend parity | I-R2 | matrice caller→route |
| Authorization | I-R3 | 401/403/200 |
| Error contract | I-R4 | 4xx deterministici, 500 solo errore reale |
| State isolation | I-R5 | SAVE_PATH isolato |
| KAE authority | I-R6 | nessuna mutazione KG diretta |
| Realtime | I-R7 | SSE connect/events/disconnect/fallback |
| Cold-start | I-R8 | import/startup/health/docs/ask |
| Shutdown | I-R9 | persist+flush, no deadlock, no processi residui |
| Recovery | I-R10 | fail-closed, backup preservato |
| Reproducibility | I-R11 | clone pulito → boot (contratto M5) |
| Baseline immutability | I-R12 | SHA-256 byte-exact |

## 6. Matrice endpoint (FASE M7.1 output)

Vedi `recovery/development/M7/API_CONTRACT_MATRIX.md` (generato nella fase M7.1).

## 7. Matrice realtime (FASE M7.5 output)

Vedi `recovery/development/M7/REALTIME_REPORT.md`.

## 8. Matrice auth (FASE M7.6 output)

Identità: anonymous, invalid token, normal user, poweruser, API-key.
Endpoint: public (`/health`), authenticated (read), write-sensitive (`/dcf/start`, AEML write), knowledge mutation.

## 9. Matrice error contract (FASE M7.3 output)

Vedi `recovery/development/M7/ERROR_CONTRACT_MATRIX.md`. Regola: 500 da input invalido = FAIL.

## 10. Piano E2E (FASE M7.2/M7.4)

Endpoint critici testati con TestClient (SAVE_PATH isolato via conftest):

| Gruppo | Endpoint |
| ------ | -------- |
| Health/docs | `GET /health`, `GET /docs` |
| Auth | login, protetto senza credenziali, credenziali valide/invalide |
| Core | `POST /api/v1/ask` (min, italiano, inglese, invalido, persist) |
| Knowledge | read endpoint, candidate/ingestion, critico |
| Memory | memory read, memory write |
| Observatory | status, stream |
| Lineage | snapshot list, snapshot activate |
| DCF | `dcf/start` (user vs poweruser) |
| AEML | read, write con role |
| Files | upload, upload-batch (se usato) |
| Web | `web/scan` (se usato) |
| Evolution | endpoint critici consumati |

## 11. Test richiesti

- `tests/test_m7_e2e_critical.py` — E2E endpoint critici frontend (health/docs/system, 57 GET, mutazioni) = contratto API.
- `tests/test_m7_error_contract.py` — 4xx/5xx per endpoint critici.
- `tests/test_m7_ask_e2e.py` — `/ask` E2E (validità, lingua, persistenza, schema).
- `tests/test_m7_realtime.py` — SSE connect/event/disconnect + fallback.
- `tests/test_m7_auth_roles.py` — matrix auth/role (401≠403) + probe production.
- `tests/test_m7_rate_limit.py` — contratto M6 (stesso user / IP diversi / 61ª / exempt).
- `tests/test_m7_cold_start.py` — cold-start + shutdown/persistence in subprocess isolato.
- `tests/test_m7_recovery.py` — fail-closed su stato corrotto (isolato).

## 12. Gate (DoD) — G1..G14

| Gate | Criterio |
| ---- | -------- |
| G1 API contract | tutti gli endpoint frontend critici hanno parity |
| G2 Error contract | nessun mismatch critico 4xx/5xx |
| G3 Auth | 401/403/200 corretti |
| G4 Role | poweruser enforcement corretto |
| G5 Ask | `/ask` E2E funziona |
| G6 Realtime | SSE/fallback funzionano |
| G7 Persistence | dirty/flush/shutdown ok (isolato) |
| G8 Recovery | fail-closed preservato |
| G9 Startup | cold-start deterministico |
| G10 Frontend | tsc + test OK |
| G11 Full regression | 0 failed, coverage ≥60% |
| G12 Security | secret scan pulito, auth invariata/corretta |
| G13 Baseline | pre-M7 SHA-256 invariato |
| G14 Server | server STOPPED alla fine |

## 13. Rollback

- Nessuna baseline toccata → restore non necessario per lo stato.
- Fix M7: revert per commit all'ultimo stato M6 certificato (`c2e096ae`/`301d10f8`).
- Rollback completo solo quando: baseline byte-exact, server STOPPED, M6 gate PASS.

## 14. Bug fix policy (FASE M7.11)

Classificazione: M7 blocker / regression / pre-existing / documentation / out-of-scope.
Fix minimo + regression test + regressione completa se tocca runtime/core/API. Nessun refactoring opportunistico.

## 15. Criteri PASS/FAIL

PASS solo se tutti i gate G1..G14 PASS, baseline pre-M7 byte-exact, nuova baseline M7 creata, server STOPPED, POST_M7_AUDIT + FINAL_REPORT + debt register aggiornati. Un solo gate critico FAIL = M7 FAIL.
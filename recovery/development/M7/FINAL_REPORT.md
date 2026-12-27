# M7 — FINAL_REPORT.md

## FINAL REPORT — MILESTONE 7: RUNTIME / E2E CONTRACT HARDENING

**Data:** 2026-08-16
**Verdict:** PASS

---

## A. Obiettivo

Verificare e consolidare il comportamento reale end-to-end di AEON dopo M4/M5/M6,
senza aprire una nuova fase di refactoring architetturale: contratto
frontend↔backend, error contract, auth/role, rate-limit, realtime, cold-start,
shutdown/persistence, recovery. M7 è una milestone runtime: prima verificare,
poi classificare, solo poi correggere (minimamente).

## B. Cosa è stato fatto

| Fase | Deliverable | Esito |
| ---- | ----------- | ----- |
| M7.1 | `API_CONTRACT_MATRIX.md` — 211 chiamate frontend → route reali | **211/211 match (100%)**, 0 MISS |
| M7.2 | `test_m7_e2e_critical.py` — health/docs/openapi/system + 57 GET critici + mutazioni | 73 PASS |
| M7.3 | `ERROR_CONTRACT_MATRIX.md` + `test_m7_error_contract.py` | **24 test, nessun 500 da input invalido** |
| M7.4 | `test_m7_ask_e2e.py` — /ask cognitivo E2E | 10 PASS (IT/EN/computational/persist/no-500) |
| M7.5 | `REALTIME_REPORT.md` + `test_m7_realtime.py` | SSE cognitive+observatory, fallback polling, inject — 9 PASS |
| M7.6 | `AUTH_ROLE_MATRIX.md` + `test_m7_auth_roles.py` | 5 identità, 401≠403, flusso completo — 9 PASS |
| M7.7 | `test_m7_rate_limit.py` | contratto AD-7 (user/ip, 60/60s, exempt) — 8 PASS |
| M7.8 | `test_m7_cold_start.py` | cold-start deterministico (subprocess) — PASS |
| M7.9 | `test_m7_cold_start.py` (shutdown/persistence) | persist(force)+flush(30), restart restore — PASS |
| M7.10 | `test_m7_recovery.py` | fail-closed senza backup; recovery con backup — 2 PASS |
| M7.11 | Bug fix policy | 2 finding High di isolamento test risolti (M7-F-001/002) |
| M7.12 | Regressione completa | **2863 passed / 0 failed**, coverage 68.60% |

## C. Risultati chiave

- **API contract**: 211/211 chiamate frontend risolvono a route modulari
  documentate; WebSocket fuori contratto reale (fallback polling).
- **Error contract**: input invalidi → 4xx deterministici (`{"detail":...}`);
  zero 500 da input invalido.
- **Auth/Role**: 401 (assente/invalido) ≠ 403 (non autorizzato); poweruser
  enforced su dcf/start + AEML write; flusso register→login→me→logout ok.
- **Rate limit**: `user:<sub>` fallback `ip:<host>`, 60/60s, sliding window,
  GET/path non-api exempt.
- **Realtime**: SSE veri (cognitive, observatory, metrics) + polling JSON;
  nessun path WS spurio.
- **Cold start / shutdown / persistence**: boot deterministico (health/docs/ask
  200); shutdown `persist(force)+flush(30)`; restart con continuità (RPO ≤30s).
- **Recovery**: fail-closed preservato; backup valido ripristinato.
- **Isolamento runtime**: fix M7-F-001/002 — i test M7 non toccano più
  `users.json` né `state.json`; `backend/state.json` ripristinato byte-exact.
- **Baseline immutabile**: `28a4dc2eadffd6f0` byte-exact pre/post; nuova
  baseline M7 certificata (byte-identical, nessuna mutazione di stato).

## D. Verifica

- Test M7 dedicati: **136/136 PASS** (8 file).
- Suite completa backend: **2863 passed / 0 failed / 2 skipped / 2 xfailed**,
  coverage **68.60%** ≥ 60% (M6: 2724 / 67.82% — nessuna regressione).
- fase518 integrity: **PASS** (0 protected file modificati).
- Ruff sui file M7: **0 errori** (standard M6).
- Secret scan: pulito (nessun secret reale).
- Frontend: `tsc --noEmit` exit 0; Jest **23/23**.
- Baseline byte-exact post-suite; server STOPPED; git status solo file M7 +
  residuo noto `tsconfig.tsbuildinfo`.

## E. Finding & debito residuo

- **M7-F-001/002 (High, RISOLTO in M7)**: isolamento `USERS_FILE`/`SAVE_PATH`
  nei test auth (probe production scriveva su runtime). Fix minimo + restore.
- **M7-F-003 (Medium, RISOLTO)**: runtime `state.json` contaminato pre-sessione
  → ripristino byte-exact.
- **M7-F-004 (Low, OPEN)**: `backend/data/users.json` accumula utenti di test
  nell'intera suite → TD-011 registrato.
- **M7-F-005 (Low, DEFERRED)**: reset work-dir non contrattualizzato
  (E-CONTRACT-001).
- **M7-F-008 (Low, OPEN)**: `frontend/tsconfig.tsbuildinfo` tracked (residuo M6).
- Preesistenti documentati: `api/routes.py` (C), `_routes_legacy.py` 261
  shadowed, `rate_limit_store.py` dead code, E501/E402 cosmetici.

## F. Conclusione

M7 dimostra che l'architettura consolidata in M4–M6 funziona come sistema
runtime: tutti i contratti critici (API, error, auth, role, rate-limit,
realtime, persistence, recovery, startup/shutdown) verificati end-to-end con
evidenza riproducibile. **Verdict: PASS.**

## G. Dichiarazione di closeout (M7)

- **M7 VERDICT = PASS**
- **Baseline pre-M7 byte-exact**: `28a4dc2eadffd6f0` / manifest
  `11de6092fdaa89e7` invariati (pre/post regressione).
- **Runtime state byte-exact**: `backend/state.json` =
  `28a4dc2eadffd6f0` (ripristinato dalla baseline certificata dopo il finding
  M7-F-002 e verificato invariato dopo la suite completa).
- **Server STOPPED**: nessun processo AEON/uvicorn/next, nessun listener
  8000/3000.
- **M7-F-001 (USERS_FILE isolamento) = RISOLTO**.
- **M7-F-002 (SAVE_PATH isolamento probe) = RISOLTO**.
- **TD-012 (subprocess isolation) = RISOLTO**.
- **TD-011 (users.json suite-wide) = OPEN** (non chiuso senza evidenza:
  il file accumula utenti di test dai test preesistenti non isolati).
- **TD-013 (reset work-dir) = DEFERRED** (decisione esplicita).
- **TD-014 (tsconfig.tsbuildinfo tracked) = OPEN** (residuo M6 noto).

## Deliverable

1. `recovery/development/M7/00_DESIGN.md`
2. `recovery/development/M7/API_CONTRACT_MATRIX.md`
3. `recovery/development/M7/ERROR_CONTRACT_MATRIX.md`
4. `recovery/development/M7/REALTIME_REPORT.md`
5. `recovery/development/M7/AUTH_ROLE_MATRIX.md`
6. `recovery/development/M7/POST_M7_AUDIT_REPORT.md`
7. `recovery/development/M7/baseline/M7_BASELINE_REPORT.md` (+ state/manifest)
8. `recovery/development/M7/FINAL_REPORT.md` (questo file)
9. Test M7 dedicati (8 file, 136 test)
10. `TECHNICAL_DEBT_REGISTER.md` (TD-011..014)
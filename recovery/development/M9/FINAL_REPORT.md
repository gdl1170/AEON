# FINAL_REPORT — M9 ARCHITECTURAL & OPERATIONAL HARDENING

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Stato partenza:** M8 PASS (`7af86e20`); design M9 READY.

---

## A. Baseline pre/post

| Check | Pre | Post |
|-------|-----|------|
| `backend/state.json` | `28a4dc2eadffd6f0…` | `28a4dc2eadffd6f0…` (byte-exact) |
| `backend/state.json.manifest` | `11de6092fdaa89e7…` | `11de6092fdaa89e7…` (byte-exact) |
| Server | STOPPED | STOPPED |
| Listener 8000/3000 | liberi | liberi |

## B. Modifiche effettive

- `backend/core/file_parser.py` — costante `DEFAULT_UPLOAD_DIR` (valore invariato).
- `backend/api/routes/web_files.py` — contratto reset work-dir (200 reset / 400 relativo / 200 assoluto).
- `backend/core/fase518.py` — hash protected `web_files.py` aggiornato (F4).
- `backend/core/rate_limit_store.py` — docstring: prototipo NON WIRED (nessuna policy reset-limit attiva).
- `backend/tests/test_m9_workdir_contract.py` — NUOVO (6 test, I-M9-1..6).
- `backend/tests/test_m7_e2e_critical.py` — roundtrip work-dir aggiornato (400→200 reset).
- `frontend/components/FileUploader.tsx` — `handleUnlinkDir`: 200 reset, no catch vuoto, error surfacing.
- `docs/AEON_ARCHITECTURE_CONSTITUTION.md` §3.5 — rate limit per-utente (fallback IP).
- `docs/backend_architecture_audit.md` — I-17 SUPERSEDED (decisione M6).
- `recovery/development/TECHNICAL_DEBT_REGISTER.md` — TD-013 RISOLTO, TD-015 DEFERRED.
- `recovery/development/M7/ERROR_CONTRACT_MATRIX.md` — E-CONTRACT-001 formalizzato.

## C. Invarianti I-M9-1..I-M9-11

| Invariante | Verifica | Esito |
|---|---|---|
| I-M9-1 | `POST {"path":""}` → 200 reset + DEFAULT | PASS |
| I-M9-2 | path relativo → 400 | PASS |
| I-M9-3 | path assoluto → 200 | PASS |
| I-M9-4 | reset non modifica `|files|` | PASS |
| I-M9-5 | reset non elimina byte fisici | PASS |
| I-M9-6 | reset → persist → restore mantiene DEFAULT | PASS |
| I-M9-7 | Costituzione §3.5 non dichiara più "per IP" | PASS |
| I-M9-8 | `rate_limit_store.py` non dichiara reset-limit production attivo | PASS |
| I-M9-9 | TD-013 RISOLTO; TD-015 DEFERRED | PASS |
| I-M9-10 | baseline byte-exact + server STOPPED + delta M9 | PASS |
| I-M9-11 | `handleUnlinkDir` senza catch vuoto; TypeScript PASS | PASS |

## D. Gate

- **Backend**: 2876 passed / 0 failed (2 skipped, 2 xfailed); coverage **68.62%**.
- **Frontend**: Jest **23/23**; `tsc --noEmit` PASS.
- **Ruff**: file nuovi 0 errori; nessun errore nuovo sui file modificati (67 preesistenti su HEAD, non toccati).
- **Secret scan**: PASS.
- **fase518**: **85 passed**.
- **`git diff --check`**: PASS.
- **Artifact sweep**: state/manifest/users/knowledge_gaps/telemetry/rate_limit.db/`uploads` (203) — tutti invariati.

## E. TD

- **TD-013 = RISOLTO in M9** — contratto reset formalizzato (E-CONTRACT-001), test 6/6 + roundtrip M7 aggiornato.
- **TD-015 = DEFERRED** — `RateLimitStore` non wired; "reset-limit 3/5min" mai implementato; rate-limit generale process-local per design single-worker (M6); nessuna nuova policy in M9; shared/multi-worker rate limiting richiede decisione architetturale separata. NON chiuso.

## F. Finding residui

1. Race persistenza asincrona nei test (mitigata con retry in I-M9-6; nota test-env).
2. Lazy proxy `_shared` congelato (M6) — riallineato nel test module; preesistente.
3. Lint preesistente su `web_files.py`/`file_parser.py` (non introdotto, non corretto per evitare refactoring opportunistico).
4. Byte orfani post-reset — GC fuori scope M9 (documentato).

## G. Git / working tree

- Commit atomico: `M9: formalize work-dir reset contract`.
- Working tree post-commit: CLEAN.
- Baseline byte-exact; server STOPPED; artifact invariati.

## H. Rollback

Revert a file unico (web_files, file_parser, fase518 hash, FileUploader, docs, test); nessuna migrazione; reset non cancella dati; baseline mai toccata (restore byte-exact da `recovery/phase4/baseline/`).

**VERDICT: PASS.**
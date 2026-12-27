# POST-M9 AUDIT REPORT — Architectural & Operational Hardening

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Base:** M8 PASS (`7af86e20`); M9 DESIGN READY (`recovery/development/M9/00_DESIGN.md`).

---

## 1. Baseline lock (pre-implementazione)

| Check | Risultato |
|-------|-----------|
| Server | STOPPED |
| Listener 8000 / 3000 | liberi |
| `backend/state.json` | `28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e` ✓ |
| `backend/state.json.manifest` | `11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206` ✓ |
| HEAD | `7af86e20` |
| Working tree | `?? recovery/development/M9/` (solo design) |

## 2. Modifiche effettive

| File | Modifica |
|------|----------|
| `backend/core/file_parser.py` | Estratta costante `DEFAULT_UPLOAD_DIR` (valore invariato = `<backend>/uploads`); usata in `FileParser.__init__` |
| `backend/api/routes/web_files.py` | Contratto reset: `{"path":""}`/whitespace → 200 `{"status":"reset","path":DEFAULT_UPLOAD_DIR}`; path relativo → 400 invariato; path assoluto → 200 invariato; import `DEFAULT_UPLOAD_DIR` |
| `backend/core/fase518.py` | `PROTECTED_FILES_BASELINE.web_files.py` aggiornato `55d35a979621318d`→`f88875a0e20499de` (procedura F4, come M3/M4/M6) |
| `backend/tests/test_m7_e2e_critical.py` | `test_files_workdir_roundtrip`: `{path:""}` 400→200 reset |
| `backend/tests/test_m9_workdir_contract.py` | **NUOVO** — contratto reset (I-M9-1..I-M9-6, 6 test) |
| `backend/core/rate_limit_store.py` | Solo docstring: prototipo NON WIRED; nessuna policy reset-limit attiva (I-M9-8) |
| `docs/AEON_ARCHITECTURE_CONSTITUTION.md` | §3.5: "60 mutazioni / 60s / utente autenticato (fallback IP)" (I-M9-7) |
| `docs/backend_architecture_audit.md` | I-17 annotato SUPERSEDED (decisione M6/single-worker) |
| `frontend/components/FileUploader.tsx` | `handleUnlinkDir`: accetta 200 reset, catch vuoto rimosso, error surfacing (I-M9-11) |
| `recovery/development/TECHNICAL_DEBT_REGISTER.md` | TD-013 RISOLTO in M9; TD-015 DEFERRED motivato (I-M9-9) |
| `recovery/development/M7/ERROR_CONTRACT_MATRIX.md` | E-CONTRACT-001 → FORMALIZZATO in M9 |

**Parity it/en**: verificato — nessun riferimento a work-dir nei locales; il messaggio di unlink è stringa hardcoded non localizzata → nessuna modifica.

## 3. Finding risolti / gestiti

- **TD-013 → RISOLTO** — contratto reset formalizzato (Opzione A del design); test 6/6; roundtrip M7 aggiornato.
- **TD-015 → DEFERRED** — nessun wiring; "reset-limit 3/5min" mai implementato (solo docstring, ora corretto); budget process-local single-worker per design.
- **F4 hash protected**: `web_files.py` era in `PROTECTED_FILES_BASELINE`; hash aggiornato con procedura documentata (precedenti M3/M4/M6).

## 4. Finding residui (out-of-scope / documentati)

1. **Race persistenza asincrona nei test**: `persist()` usa thread con `_save_lock` e stato ~88MB → una `persist(force)` può tornare prima che la scrittura sia su disco. Nel test I-M9-6 mitigato con retry bounded sulla lettura del file persistito. **Nota di test-env, nessun impatto production** (in production il valore resta deterministico perché l'upload_dir non cambia fuori dal contratto).
2. **Lazy proxy `_shared` congelato** (M6): `web_files.file_parser` è un `_LazyAttr` che congela l'istanza al primo accesso → in suite completa può divergere da `get_state().file_parser` dopo i `reset()` per-modulo. Riallineato nel test module (fixture test-only). Preesistente, non introdotto da M9.
3. **Lint preesistente** su `web_files.py`/`file_parser.py` (F401/F821/I001): non introdotto da M9 (verificato: 67 errori identici su HEAD); NON corretti per evitare refactoring opportunistico (proibito). File nuovi ruff-clean.
4. **Byte orfani post-reset**: i file fisici nel precedente upload_dir restano intatti ma non più raggiungibili da `remove_file`; GC esplicitamente fuori scope M9 (documentato).

## 5. Artifact matrix pre/post

| Artifact | Pre | Post | Classificazione |
|----------|-----|------|-----------------|
| `state.json` | `28a4dc2e…` | `28a4dc2e…` | INVARIATO |
| `state.json.manifest` | `11de6092…` | `11de6092…` | INVARIATO |
| `data/users.json` | `76ec5348…` | `76ec5348…` | INVARIATO |
| `data/knowledge_gaps.json` | `16e62507…` | `16e62507…` | INVARIATO |
| `data/telemetry_cache.json` | `98af051e…` | `98af051e…` | INVARIATO |
| `uploads/` | 203 | 203 | INVARIATO |
| `rate_limit.db` | `c8101bce…` (mtime 12 ago) | `c8101bce…` | INVARIATO (nessun test istanzia su default path) |

## 6. Gate di qualità

| Gate | Risultato |
|------|-----------|
| Backend suite | **2876 passed / 0 failed** (2 skipped, 2 xfailed) |
| Coverage | **68.62%** (≥60%) |
| Frontend Jest | **23/23** |
| TypeScript `tsc --noEmit` | **PASS** (exit 0) |
| Ruff | File nuovi: **0 errori**; file modificati: nessun errore nuovo (67 preesistenti su HEAD, non toccati) |
| Secret scan | **PASS** |
| fase518 | **85 passed** (hash protected aggiornato via F4) |
| `git diff --check` | **PASS** |
| Baseline | **PASS** (byte-exact pre/post) |
| Artifact sweep | **PASS** (0 variazioni) |

## 7. Architecture gates

- Nessuna mutazione KG diretta ✓
- Nessuna nuova authority per `upload_dir` (`DEFAULT_UPLOAD_DIR` è costante read-only; scrittura resta in `file_parser.set_work_dir` + persistenza esistente) ✓
- Nessun bypass auth (POST sotto middleware auth) ✓
- Nessuna modifica poweruser ✓
- Nessuna modifica rate-limit runtime ✓
- Nessun wiring `RateLimitStore` ✓
- Nessuna modifica multi-worker ✓
- Nessuna migrazione dati ✓
- Nessun refactoring opportunistico ✓

## 8. Rollback

- Backend: revert di `web_files.py` + `file_parser.py` + `fase518.py` (hash di nuovo a `55d35a…`); nessuna migrazione.
- Frontend: revert di `FileUploader.tsx`.
- Docs/test/register: revert file.
- Baseline mai toccata; restore byte-exact sempre disponibile.
- Reset non cancella dati → rollback senza perdita.
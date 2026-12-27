# POST-CERTIFICATION TECHNICAL DEBT REGISTER

> Registro dei debiti tecnici rilevati dopo la certificazione F1–F5.
> Ogni voce: classificazione, impatto, causa, piano di risoluzione.
> Un debito registrato qui NON è una modifica: la risoluzione avviene solo
> con procedura milestone (audit → design → implement → test → runtime →
> snapshot → restore → STOP).

---

## TD-001 — Isolamento della suite: `test_benchmark.py` scrive su `SAVE_PATH` reale

| Campo | Valore |
|---|---|
| Data rilevamento | M2 (COGNITIVE SEMANTICS), STEP 10 |
| File | `backend/tests/test_benchmark.py::test_persistence_roundtrip` |
| Causa | il test chiama `save_state(...)` su `get_state()` reale senza monkeypatch di `SAVE_PATH` → scrive su `backend/state.json` (contaminazione dello stato persistente certificato) |
| Impatto | **CRITICAL per integrità del ciclo milestone**: eseguire la full suite sporca la baseline (`state_version` 10→13+, `evolution_history` introdotta, KG/candidates modificati). Richiede restore manuale a fine ciclo. |
| Introdotto da M2? | NO — preesistente (non correlato al fix G1, che marca solo dirty) |
| Princiance | I test devono essere **incapaci di contaminare lo stato persistente certificato del runtime**. |
| Piano di risoluzione | (futuro work) monkeypatch di `persistence.SAVE_PATH` a un path temporaneo in `test_persistence_roundtrip`, o fixture di sessione che isola `SAVE_PATH`; verificare nessun altro test scriva sul path reale (audit completo dei `save_state` nei test) |
| Priorità | ALTA (prima della prossima milestone con Runtime E2E) |
| Status | **RISOLTO in M4** — `tests/test_benchmark.py` ora usa fixture `autouse` `isolated_save_path` (monkeypatch `persistence.SAVE_PATH` + `_ASSET_DIR` a temp path). Verificato: baseline `28a4dc2eadffd6f0` byte-exact pre/post suite (state_version 10). |

---

## TD-002 — Persistenza fisica solo a full-save (30s): il save "incrementale" non scrive su disco

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-1**).
> **Confermato dinamicamente**: durante l'audit un uvicorn vivo (PID 27333) riscriveva
> `state.json` a ogni full-save; journal manifest con 200 scritture a delta **30.0s esatti**
> (nessuna scrittura a 3s/10s).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit, 15 ago 2026) |
| File | `backend/core/persistence.py` — `_save_incremental` (:916-981), `_full_state_cache` (:269/:924/:977) |
| Causa | `_save_incremental` nel branch non-full costruisce `full_json` e lo assegna a `_full_state_cache` (mai letto) **senza `atomic_write`**; il force-save a `_FORCE_SAVE_INTERVAL=30.0` (:267) è l'unico garante della scrittura fisica. |
| Impatto | **Contract mismatch**: il loop chiama `persist()` ogni 3s (`main.py:100-104`), ma la persistenza è un batching a 30s. Crash/stop tra due full-save (fino a 30s) perde le mutazioni non flushate. La terminologia "incrementale" è falsa; `_full_state_cache` è dead code. |
| Introdotto da M2? | NO — preesistente (M2/M3 hanno sfruttato il force-save senza toccare il path incrementale) |
| Princiance | Se il design è "incrementale a 3s" → è un bug; se è "full-save batch a 30s" → va dichiarato come contratto, eliminando terminologia fuorviante e dead code. |
| Piano di risoluzione | Milestone **M4** (Persistence/Dirty Consolidation): definire il contratto di durevolezza, correggere `_save_incremental` (o rimuovere il ramo nominale), eliminare `_full_state_cache`, aggiungere `flush()` allo shutdown, test di crash/flush. |
| Priorità | **P1 — consolidamento architetturale** |
| Status | **RISOLTO in M4** — `_save_incremental` corretto (`force_full`), `_full_state_cache` rimosso, RPO ≤30s dichiarato nel contratto (`recovery/development/M4/00_DESIGN.md`), shutdown `flush()` bloccante. Verificato da 12 test crash/flush + E2E. |

---

## TD-003 — Doppio meccanismo "dirty" non sincronizzato (StateManager counter vs persistence set)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-2**).
> **Root cause tecnica**: il sistema non possiede una semantica unica per determinare
> quando lo stato deve essere persistito.

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit, 15 ago 2026) |
| File | `backend/core/state_manager.py` — `persist()` (:1093-1104) usa solo `self._dirty` (counter, `mark_dirty()` :1090); `backend/core/persistence.py` — `mark_dirty(module)` (:272) popola `_dirty_modules` (set) senza toccare il counter |
| Causa | Due canali di dirty evoluti separatamente: `_sm.mark_dirty()` usato dalle route API (state.py:1165/1225/1244, web_files.py:394/489/548); `persistence.mark_dirty(module_key)` usato dai core (KAE:62, CMC:1095, evolution_history:47, kg_authority_router:335, semantic_learning_layer:374/459). Nessun collegamento bidirezionale. |
| Impatto | Mutazioni solo-core (consolidamento automatico KAE, knowledge_consolidation) senza route che chiamino `_sm.mark_dirty()` → `persist()` può tornare `return` (:1101/:1104) senza salvare; la scrittura è rimandata al force-save (30s). Allunga la finestra di perdita di TD-002 fino a ~60s nel peggiore dei casi. |
| Introdotto da M2? | NO — preesistente (il force-save a 30s maschera il difetto) |
| Princiance | Una sola sorgente di verità per "c'è qualcosa da salvare" (o il set, o il counter, non entrambi senza sincronizzazione). |
| Piano di risoluzione | Milestone **M4**: unificare (`persistence.mark_dirty` deve anche incrementare il counter, oppure `persist()` deve guardare anche `_dirty_modules`); test che verifica: mutazione KAE senza route → persist() scrive entro <30s. |
| Priorità | **P1 — consolidamento architetturale** |
| Status | **RISOLTO in M4** — unica authority `persistence._dirty_modules`; `persist()` guarda `is_dirty()`; `self._dirty` rimosso; `mark_dirty("*")` unifica route+core. Test: mutazione KAE senza route → `persist(force)` scrive (E2E). |

---

## TD-004 — Repository non riproducibile: 26k+ generati/runtime tracked (AD-9)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md`
> (finding **AD-9**). Confermato nel POST-M4 audit (FASE 5).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) / confermato POST-M4 |
| File | repo intero — 26.765 file tracked: 26.368 `node_modules`, 8.037 `dist/`, 100 `.pyc`, 37 `.next`, 1 `.coverage`, `backend/state.json` + 2 `.bak` |
| Causa | `git add -A` / commit massivi iniziali: generati e runtime state versionati, `.gitignore` con gap (`.state.*.tmp`, `state.json.manifest`, `recovery_artifacts.json`, `.lock`, `core/data/` non coperti) |
| Impatto | checkout non riproducibile, runtime state in storia, repo gigante, segreti a rischio |
| Piano di risoluzione | Milestone **M5**: classificazione, `.gitignore` completo, `git rm --cached` dei generati/runtime, commit per categoria, clean-checkout smoke |
| Priorità | **ALTA — consolidamento operativo** |
| Status | **RISOLTO in M5** — 1.138 file tracked (solo source/test/docs/recovery/config); runtime state mai versionato (I-R1); `.gitignore` completo con negazioni per baseline/manifest; secret `recovery/phase1/original/data__users.json` IGNORED; clean clone → install → boot smoke → suite key PASS; commit `218bd6dd` + `e19527b1`. |

---

## TD-005 — Rate-limit: budget generale process-local, semantica multi-process non documentata (AD-7)

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | backend rate-limit (budget generale) + reset-limit per-IP |
| Causa | il reset limit per-IP è persistente su SQLite (evoluzione pre-M4); il budget generale resta in memoria, process-local, assumendo single-worker |
| Impatto | con più worker/istanze il budget generale non è condiviso; semantica restart non documentata |
| Piano di risoluzione | Fuori scope M5 (documentazione dello stato effettivo solo). Milestone futura: budget condiviso (Redis/SQLite) o documentazione esplicita single-worker + restart semantics |
| Priorità | MEDIA |
| Status | **RISOLTO in M6** — AD-7: il rate-limit in `main.py` ora usa una key per-utente (`user:<sub>` dal JWT) con fallback IP; budget 60 mutazioni/60s invariato (single-worker documentato); `RateLimitStore` SQLite resta per il reset-limit ma non wired (single-instance non richiesto); fail-safe mantenuto; test `test_m6_ad7_rate_limit.py` (4). |

---

## TD-006 — Eager loading: import dei router costruisce stato cognitivo + embedding (AD-3)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-3**).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | `backend/api/routes/_shared.py` — `_sm = get_state()`, `cre`, `orchestrator_v2` a import-time |
| Causa | il modulo `_shared` costruiva lo stato globale (e caricava SentenceTransformer "Loading weights" ~4s) al momento dell'import, propagato da 31 router |
| Impatto | bootstrap lento, side-effect su import, impossibile importare le route senza avviare il runtime |
| Piano di risoluzione | Milestone **M6 (AD-3)**: proxy lazy `_LazyState`/`_LazyAttr` |
| Priorità | ALTA |
| Status | **RISOLTO in M6** — `_shared.py` convertito a proxy lazy (`_LazyState` per `_sm`, `_LazyAttr` per `cre`/`orchestrator_v2`/13 alias + `__getattr__` fallback `_ALIAS_SET`); `import api.routes` 0.69s senza "Loading weights" (prima ~4s); test `test_m6_ad3_lazy_import.py` (5, subprocess-based). |

---

## TD-007 — API legacy shadowed: 261 route inerti montate come fallback (AD-4)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-4**).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | `backend/api/_routes_legacy.py` (261 route), `backend/api/routes.py` (artefatto 4591 righe) |
| Causa | strato API legacy evoluto in parallelo: 261 route collidono con le modulari (prima route vince), 3 erano uniche |
| Impatto | superficie API duplicata, ambiguo quale implementazione serve, audit di sicurezza diviso |
| Piano di risoluzione | Milestone **M6 (AD-4)**: matrice consumer; migrare/eliminare le 3 uniche; gate anti-collisione |
| Priorità | ALTA |
| Status | **RISOLTO in M6** — 3 legacy uniche migrate/eliminate (2 snapshot → `validation.py`, 1 `test-body` eliminata); legacy 264→261; gate anti-collisione attivo in `test_route_registration.py`; `api/routes.py` conservato come artefatto C (escluso da `fase516._ingest_file`, richiesto da `test_phase4_invariants.py:143`, scanner 0 findings). |

---

## TD-008 — Documentation drift: locales documentano endpoint inesistenti (AD-5)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-5**).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | `frontend/locales/it.ts`, `en.ts` (apiContent), `docs/backend_frontend_parity_report.md` |
| Causa | documentazione di API (`/chat`, `/language`, `/identity`, `/scan`, `/upload`, `/dcf/aeml/evolution`, `/dcf/aeml/aeri`) non corrispondente al contract reale; endpoint `process-info` chiamato dal frontend ma inesistente |
| Impatto | utenti/developer seguiti su endpoint errati; consumer rotto per `process-info` |
| Piano di risoluzione | Milestone **M6 (AD-5)**: allineare i locales al contract reale; implementare endpoint mancante |
| Priorità | MEDIA |
| Status | **RISOLTO in M6** — locales it/en corretti (chat→ask, language→language/state, identity→identity/summary, scan→web/scan, upload→files/upload, evolution→evolution/status, aeri→nota); `GET /api/v1/system/process-info` implementato in `main.py` (consumato da `SystemMonitor.tsx:266`); parity report aggiornato; test `test_m6_ad5_doc_parity.py` (3). |

---

## TD-009 — Semantica snapshot: `load_snapshot` che non ripristina (AD-6)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-6**).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | `backend/core/cognitive_lineage.py` (`load_snapshot`), `backend/core/cognitive_bootstrap.py` (`load_snapshot` restore vero) |
| Causa | due metodi omonimi con semantiche diverse: lineage attiva senza ripristinare; bootstrap ripristina davvero |
| Impatto | confusione di contract; un consumer che si aspetta restore otterrebbe solo attivazione |
| Piano di risoluzione | Milestone **M6 (AD-6)**: rename del metodo non-restore in `activate_snapshot`; documentare la semantica |
| Priorità | MEDIA |
| Status | **RISOLTO in M6** — `CognitiveLineage.load_snapshot` → `activate_snapshot` (core + route `POST /lineage/snapshots/activate`); `CognitiveBootstrap.load_snapshot` (restore vero) invariata; `snapshots.py:68` `/load` (SnapshotLibrary birth, consumer `CognitiveBirthScreen.tsx:122`) NON rinominata (semantica birth documentata); test `test_m6_ad6_snapshot_semantics.py` (5). |

---

## TD-010 — Autorizzazione: nessuna route enforcea il ruolo poweruser (AD-8)

> Fonte: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md` (finding **AD-8**).

| Campo | Valore |
|---|---|
| Data rilevamento | M4-0 (Architecture Audit) |
| File | `backend/core/auth.py` (JWT `role`), `backend/api/routes/dcf.py`, `aeml.py` |
| Causa | il JWT contiene `role` ma nessuna route lo verifica; `dcf/start` e le scritture AEML accettano qualsiasi utente autenticato |
| Impatto | utenti normali possono eseguire operazioni privilegiate (avvio DCF, export/import AEML) |
| Piano di risoluzione | Milestone **M6 (AD-8)**: dependency `require_poweruser`; enforcement su route poweruser-only; test 401/403/200 |
| Priorità | ALTA |
| Status | **RISOLTO in M6** — `core.auth.require_poweruser` (dependency) applicata a `dcf/start` + AEML write (export/create, export/delete, export/verify, export/duplicate, import/validate, import/load, parameters/update); fix bug preesistente `delete_export`/`import_aeon` (`request: Request = None` + `user` duplicato); UI `ExportStatus.tsx` mostra "Poweruser role required"; test `test_m6_ad8_poweruser.py` (7). |

---

## TD-011 — Isolamento `USERS_FILE` non a livello suite: `data/users.json` accumula utenti di test

> Fonte: M7 (POST_M7_AUDIT_REPORT, finding **M7-F-004**).

| Campo | Valore |
|---|---|
| Data rilevamento | M7 (2026-08-16) |
| File | `backend/data/users.json` (runtime artifact gitignored), `backend/tests/conftest.py` |
| Causa | `tests/conftest.py` reindirizza solo `persistence.SAVE_PATH`; `core.auth.USERS_FILE` resta sul path reale → ogni suite accumula utenti (perftest, cookie_user_*, user): 779 entry al momento dell'audit. Solo `test_admin_security.py` e (da M7) `test_m7_auth_roles.py` isolano `USERS_FILE`. |
| Impatto | File runtime cresce; test auth non idempotenti se usano username fissi; nessun impatto su baseline/segreti. |
| Piano di risoluzione | (futuro) redirect `core.auth.USERS_FILE` a tempdir in `tests/conftest.py` per l'intera suite, coerente con il redirect `SAVE_PATH` (TD-001 pattern). |
| Priorità | Bassa |
| Status | **RISOLTO in M8** — redirect suite-level `core.auth.USERS_FILE` → `_TMP/users.json` a conftest import-time (pattern TD-001); writer storico `test_cookie_auth.py` ora incapace di toccare `data/users.json`; test di chiusura `test_m8_artifact_isolation.py::test_a` (SHA reale invariato). `data/users.json` `76ec5348…` immutato pre/post suite M8. |

---

## TD-012 — Subprocess probe non isolavano `SAVE_PATH`/`USERS_FILE` → contaminazione runtime (M7-F-001/002/003)

> Fonte: M7 (POST_M7_AUDIT_REPORT, finding **M7-F-001/002/003**).

| Campo | Valore |
|---|---|
| Data rilevamento | M7 (2026-08-16) |
| File | `backend/tests/test_m7_auth_roles.py` (probe subprocess production) |
| Causa | Il probe AEON_ENV=production bootava l'app senza reindirizzare `persistence.SAVE_PATH` → su shutdown lifespan scriveva su `backend/state.json` reale; inoltre `USERS_FILE` non isolato → utente di test persistente (`400 Username already exists` al secondo run). |
| Impatto | Violazione AD-10/I-R5: processo di test che scrive il file di stato di runtime (hash runtime mutato `d8287569…→f8eb07c7…`); test auth non idempotente. |
| Piano di risoluzione | Redirect `SAVE_PATH` + `_ASSET_DIR` + `USERS_FILE` in tempdir in ogni subprocess che boota l'app; restore `backend/state.json` byte-exact alla baseline certificata. |
| Priorità | Alta |
| Status | **RISOLTO in M7** — probe corretto (tempdir SAVE_PATH + `M7_USERS_FILE`), test auth 9/9 PASS, `backend/state.json` `28a4dc2eadffd6f0` invariato post-suite; stessa protezione applicata ai subprocess di cold-start/recovery. |

---

## TD-013 — Behavioral gap frontend↔backend: reset work-dir (E-CONTRACT-001)

> Fonte: M7 (ERROR_CONTRACT_MATRIX E-CONTRACT-001; POST_M7_AUDIT M7-F-005).

| Campo | Valore |
|---|---|
| Data rilevamento | M7 (2026-08-16) |
| File | `frontend/components/FileUploader.tsx` (invia `{path:""}` per reset), `backend/api/routes/web_files.py` (`POST /files/work-dir` → 400 "Path cannot be empty") |
| Causa | Semantica "reset work-dir" non contrattualizzata: il frontend esprime intent reset con path vuoto, il backend lo rifiuta; il frontend ingoia l'errore (catch vuoto). |
| Impatto | Intent reset non supportato; nessun crash. Il 400 è deterministico (nessun FAIL di error contract). |
| Piano di risoluzione | (futuro backlog) contrattualizzare il reset work-dir lato backend o rimuovere il percorso frontend morto. |
| Priorità | Bassa |
| Status | **RISOLTO in M9** — contratto di reset formalizzato (design M9 §7, Opzione A): `POST /files/work-dir` con `{"path": ""}`/whitespace → `200 {"status":"reset","path":<DEFAULT_UPLOAD_DIR>}`; il reset NON cancella/sposta file né metadata (byte orfani documentati, GC fuori scope); `DEFAULT_UPLOAD_DIR` estratto come costante in `core/file_parser.py` (valore invariato); frontend `handleUnlinkDir` senza catch vuoto; test `test_m9_workdir_contract.py` (6, I-M9-1..6) + roundtrip M7 aggiornato; persist → restore mantiene il default (semantica restart). |

---

## TD-014 — `frontend/tsconfig.tsbuildinfo` tracked (residuo M6)

> Fonte: M6 (noto) / M7 (POST_M7_AUDIT M7-F-008).

| Campo | Valore |
|---|---|
| Data rilevamento | M6 (residuo noto) |
| File | `frontend/tsconfig.tsbuildinfo` |
| Causa | File generato da `tsc` tracked in passato (pre-M5); si rigenera a ogni `tsc --noEmit` → working tree `M` permanente. |
| Impatto | Rumore nel working tree; nessun impatto funzionale. |
| Piano di risoluzione | (futuro) `git rm --cached frontend/tsconfig.tsbuildinfo` + entry `.gitignore`. |
| Priorità | Bassa |
| Status | **RISOLTO in M8** — `git rm --cached frontend/tsconfig.tsbuildinfo` + `.gitignore` `*.tsbuildinfo`; il file si rigenera a ogni `tsc --noEmit` (incremental cache) ed è ora ignorato; working tree pulito dal rumore; `tsc --noEmit` PASS post-cleanup. |

---

## TD-015 — `RateLimitStore` implementato ma non wired (reset-limit restart-bypass)

> Fonte: M8 (00_DESIGN §12, FASE 6 audit — solo audit, nessun fix).

| Campo | Valore |
|---|---|
| Data rilevamento | M8 (2026-08-16) |
| File | `backend/core/rate_limit_store.py` (implementato + testato, `test_rate_limit_store.py`), `backend/main.py` (`_rate_hits` process-local) |
| Causa | Il budget generale è process-local di design (deployment single-worker documentato); il `RateLimitStore` SQLite (restart-proof, multi-worker, reset-limit 3/5min) è disponibile ma **non cablato** nell'app → il reset-limit è aggirabile con un restart. Rischio dichiarato nel docstring del modulo. |
| Impatto | Bypass del reset-limit dopo restart; semantica multi-worker non applicata. Nessuna evidenza di exploit reale registrata. |
| Piano di risoluzione | (futuro, NON M8) wiring selettivo del `RateLimitStore` sul reset-limit, con decisione architetturale su multi-worker e test di regressione. |
| Priorità | Media |
| Status | **DEFERRED** (decisione M9, audit 2026-08-16) — `RateLimitStore` NON è wired in production (nessun import nel codice applicativo); il "reset-limit 3/5min" NON è mai stato implementato (esiste solo nel docstring, ora corretto); il rate-limit generale resta process-local per design single-worker (M6/TD-005); nessuna nuova policy introdotta in M9; eventuale shared/multi-worker rate limiting richiede una decisione architetturale separata (evidenza deployment multi-process: UNKNOWN). |

---

## Procedure di riferimento

- Baseline certificata: `recovery/phase4/baseline/` (`state.json.baseline_live` = `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`).
- Ripristino: `cp recovery/phase4/baseline/state.json.baseline_live backend/state.json` + manifest.
- Verifica: `shasum -a 256 backend/state.json backend/state.json.manifest`.
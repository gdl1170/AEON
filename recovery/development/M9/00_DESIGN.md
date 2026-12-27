# M9 — DESIGN / ARCHITECTURAL & OPERATIONAL HARDENING

**Stato:** DESIGN ONLY — nessuna implementazione.
**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Base:** M8 VERDICT PASS, commit `7af86e20`.

---

## 1. Executive Summary

M9 parte dall'audit dello stato reale, non da assunzioni. L'audit ha accertato:

1. **TD-013 (reset work-dir)**: contratto comportamentale frontend↔backend
   realmente rotto — il frontend esprime un intent "unlink" che il backend non
   supporta (`{path:""}` → 400 ingoiato). Il contratto è sufficientemente chiaro
   per essere formalizzato con un intervento minimo, a rischio zero di perdita
   dati. **→ Obiettivo principale M9.**
2. **TD-015 (RateLimitStore unwired)**: l'audit dimostra che il **reset-limit
   "3 per 5 minuti" citato da TD-015 non è mai stato implementato né wired in
   nessun punto del codice** — esiste solo nel docstring del modulo. Il budget
   generale (60/60s) è process-local per decisione documentata (M6/TD-005,
   single-worker). Nessuna protezione attiva è aggirabile da un client.
   **→ DEFER con decisione architetturale registrata.**
3. **Drift documentale** (nuovo, non nel register): la Costituzione §3.5
   documenta ancora "Rate limit: 60 mutazioni / 60s / IP", mentre il codice
   (da M6) è chiavato per-utente con fallback IP. Il docstring di
   `rate_limit_store.py` dichiara un "reset-limit" attivo che non esiste.
   **→ sub-task di coerenza documentale M9.**
4. **Autorizzazione/poweruser**: TD-010 confermato CHIUSO nel codice
   (`require_poweruser` su dcf/start + 8 route AEML). Nessuna azione.
5. **Multi-worker**: deployment single-worker documentato (README,
   M6/TD-005). Nessuna evidenza di deployment multi-process. **→ UNKNOWN,
   fuori scope.**

Scope M9 (minimo e coerente):
- **MUST**: formalizzare il contratto di reset del work-dir (TD-013) +
  allineamento documentale rate-limit (Costituzione §3.5, docstring
  `rate_limit_store.py`, decisione TD-015 DEFER).
- **SHOULD**: aggiornamento matrice error contract + parity locale.
- **DEFER**: wiring di un rate-limit condiviso / nuova politica reset-limit.

---

## 2. Pre-flight evidence

| Check | Risultato |
|-------|-----------|
| Server | STOPPED (nessun uvicorn/next/AEON) |
| Listener 8000 / 3000 | liberi |
| `backend/state.json` | `28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e` ✓ |
| `backend/state.json.manifest` | `11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206` ✓ |
| HEAD | `7af86e20` (M8) |
| Working tree | CLEAN |
| Artifact runtime | users.json `76ec5348…`, knowledge_gaps `16e62507…`, telemetry `98af051e…`, uploads 203 — baseline coerente |

Nessuna modifica al repository durante la fase di analisi (sola lettura).

---

## 3. Current-state audit

### 3.1 TD-013 — Reset work-dir (E-CONTRACT-001)

**Codice rilevante**
- `backend/api/routes/web_files.py:352-364` — `POST /files/work-dir`:
  `path` vuoto → 400 "Path cannot be empty"; non assoluto → 400; valido →
  `file_parser.set_work_dir(path)` + `_persist()`.
- `backend/core/file_parser.py:335-342` — `set_work_dir` muta solo
  `self.upload_dir` (crea la dir, `os.makedirs`); `get_work_dir` =
  `abspath(upload_dir)`.
- `backend/core/file_parser.py:82-91` — default `upload_dir` =
  `<backend>/uploads`.
- `backend/core/persistence.py:203,1708-1710` — `upload_dir` persistito nello
  stato e ripristinato a `load` (`os.makedirs(upload_dir, exist_ok=True)`).
- `backend/core/state_manager.py:1212,1256-1258` — il reset di sistema
  conserva `old_upload_dir` e lo ri-applica al nuovo `FileParser`.
- `frontend/components/FileUploader.tsx:361-376` — `handleUnlinkDir`: pulisce
  dir handle + localStorage, poi `POST /files/work-dir {"path":""}` in try/catch
  vuoto; messaggio "Files will be stored on server only".
- `frontend/components/FileUploader.tsx:334-359` — `handleSetPath` (path
  esplicito) → 200, funziona.
- `frontend/components/FileUploader.tsx:161-173` — `fetchWorkDir` (GET) →
  mostra path corrente.

**Semantica effettiva**
- "Reset" non esiste: l'unica operazione è "cambia `upload_dir`" (path
  assoluto) o 400. Il path vuoto del frontend non azzera nulla.
- `upload_dir` sopravvive al restart (persistito) e al reset di sistema
  (conservato). Dopo un reset proposto, `upload_dir` tornerebbe al default
  `<backend>/uploads`.

**Rischio perdita dati — analizzato (nessuno visibile all'utente)**
- `FileInfo` salva `filename` (safe_name = `<id><ext>`), NON il path assoluto;
  il byte path è derivato a runtime: `os.path.join(upload_dir corrente, filename)`
  (`file_parser.py:128,306`).
- Un cambio/azzeramento di `upload_dir` rende irraggiungibili i byte fisici nel
  vecchio path: `remove_file` (`file_parser.py:302-315`) fa `os.path.exists`
  → skippa in silenzio i byte orfani. Nessun endpoint serve i byte grezzi da
  disco (il contenuto `info.content` è in memoria/stato).
- **Conclusione**: un reset che NON cancella nulla non produce perdita di
  conoscenza; produce solo byte orfani su disco (igiene minore, GC fuori scope).

**Test che dipendono dal comportamento attuale**
- `backend/tests/test_m7_e2e_critical.py:127-133`
  (`test_files_workdir_roundtrip`): asserisce `{path:""}` → 400 e `/tmp` → 200.
  **Da aggiornare nello stesso milestone** (il 400 diventa il reset documentato).
- `backend/tests/test_m7_error_contract.py:63`: path relativo → 400 (INVARIATO).

### 3.2 TD-015 — RateLimitStore (solo audit)

**Implementazione** (`backend/core/rate_limit_store.py`, 133 righe)
- SQLite stdlib, WAL (`PRAGMA journal_mode=WAL`, `synchronous=NORMAL`).
- `prune_and_count`, `record`, `check_and_record` (BEGIN IMMEDIATE, check-then-act
  atomico; fail-OPEN su contention → mai 500).
- `_DEFAULT_DB = backend/rate_limit.db`; overridabile via `AEON_RATE_LIMIT_DB`.
- Lock `threading.Lock` per istanza (protezione intra-process).

**Consumer**: **NESSUNO in produzione.** Grep completo: il modulo è importato
solo da `tests/test_rate_limit_store.py`. Nessun `import` in `core/`, `api/`,
`main.py`, infra.

**Stato del rate limiter reale** (`backend/main.py`)
- `main.py:23-25`: `RATE_LIMIT=60`, `RATE_WINDOW=60.0`, `_rate_hits`
  `defaultdict(list)` **process-local**.
- `main.py:28-42` `_rate_key`: chiave per-utente `user:<sub>` dal JWT, fallback
  IP (decisone M6/AD-7); key API → IP.
- `main.py:45-57` `rate_limit_middleware`: applicato a POST/PUT/DELETE/PATCH
  sotto `/api/`; GET/health/stream exempt; 429 dopo 60 hit/60s.
- **Reset-limit "3 per 5 minuti": INESISTENTE nel codice.** Grep su reset,
  429, 5 minuti: unica occorrenza nel docstring del modulo.

**Semantica restart**
- Il budget generale muore a ogni restart. MA il bypass richiede di poter
  riavviare il server: **non è sfruttabile da un client** (l'attaccante non
  riavvia il processo). Severità pratica: bassa/teorica.
- `backend/rate_limit.db` esiste su disco (gitignored, `*.db`), 1 riga residua
  da un prototipo del 12 ago — coerente con "mai wired".

**Single vs multi-process**
- Single-worker documentato: README `uvicorn main:app --port 8000`; M6/TD-005
  RISOLTO ("single-worker documentato"); POST_M6 line 89 ("single-instance non
  richiesto"). Nessuna config multi-worker (gunicorn/docker compose) trovata.

**Atomicità/concorrenza**
- Attuale: dict in-memory sotto asyncio single-thread → nessuna race.
- `check_and_record` sarebbe atomico cross-worker (BEGIN IMMEDIATE), ma
  aggiunge una scrittura SQLite sincrona a ogni richiesta mutante (costo).

**Cleanup/TTL**: `DELETE FROM rate_limit_hits WHERE hit_at < cutoff` a ogni
chiamata (full-scan tabella — accettabile alla scala attuale).

**Failure mode**: fail-open su contention; `record`/`prune_and_count` non hanno
il try/except di `check_and_record` (potrebbero propagare OperationalError —
irrilevante oggi perché non wired).

**Rapporto con AD-7**: AD-7 (rate-limit per-IP in-process) già risolto in M6
(per-utente + single-worker documentato). TD-005 RISOLTO in M6.

**Mismatch doc/codice/runtime**:
1. Costituzione §3.5:280 "60 mutazioni / 60s / **IP**" vs codice per-utente.
2. `rate_limit_store.py:1-11` docstring: dichiara reset-limit 3/5min attivo e
   rischio "restart bypass della protezione" — la protezione non esiste.
3. `docs/backend_architecture_audit.md` I-17 (riga 245): raccomandazione "usare
   il store sqlite" — superata dalla decisione M6 (single-worker).

**CLASSIFICAZIONE TD-015: DEFER (decisione architetturale).**
Motivazione: (a) la protezione "reset-limit" non è mai esistita → nulla da
aggirare e nulla da wired senza prima definire una nuova policy; (b) il wiring
del budget generale su SQLite contraddice il contratto single-worker documentato
e aggiunge un costo di scrittura per-request; (c) il bypass del budget con
restart non è sfruttabile da un client; (d) un eventuale hardening richiede una
decisione di prodotto su multi-worker (evidenza: UNKNOWN). Il solo debito reale
è documentale → gestito dal sub-task di coerenza.

### 3.3 Multi-worker / rate-limit (Audit C)

| Punto | Stato |
|---|---|
| App prevista multi-worker? | **NO** — single-worker documentato (README, M6/TD-005) |
| Rate-limit shared? | NO — process-local per design |
| SQLite sufficiente? | Sì atomicamente (BEGIN IMMEDIATE), ma non serve oggi |
| Race conditions | Nessuna (single-thread asyncio) |
| Consistency model | Non applicabile (single instance) |
| Fail-open/fail-closed | Fail-open su contention (RateLimitStore), 429 deterministico nel middleware |
| Restart persistence | Nessuna (solo documentata: budget muore) |
| Compatibilità multiprocess | Budget = N×60/60s con N worker — incompatibile col contratto ma NON è un difetto (single-worker) |
| Evidenza deployment multiprocess | UNKNOWN — nessuna config trovata |

**Classificazione: OUT-OF-SCOPE** (richiede decisione di prodotto; evidenza UNKNOWN).

### 3.4 Authorization / poweruser (Audit D)

- `core/auth.py:402-416` `require_poweruser` → 401 senza sessione, 403 se
  ruolo ≠ poweruser. Confermato nel codice.
- Applicato: `dcf/start` (`dcf.py:202`) + 8 route AEML write
  (`aeml.py:48,96,109,118,135,152,172`).
- Test: `test_m6_ad8_poweruser.py` (7). Register: TD-010 **RISOLTO in M6**.
- **Stato: CHIUSO** — nessuna azione M9.

### 3.5 Backlog complessivo (Audit E)

Register completo: TD-001→TD-012, TD-014 RISOLTI (M4/M5/M6/M7/M8); TD-013
DEFERRED; TD-015 OPEN. Unici debiti aperti: **TD-013 e TD-015**.
Altri finding INFO (M7-F-006 lenient input — design; M7-F-007 nota doc) →
nessuna azione.

---

## 4. Backlog / debt matrix

| Finding | Stato reale | Evidenza | Rischio | Candidate M9 | Motivo |
|---|---|---|---|---|---|
| TD-013 reset work-dir | DEFERRED | `web_files.py:352-364`, `FileUploader.tsx:361-376`, E-CONTRACT-001 | Basso (intent UI non supportato, nessun crash) | **MUST — obiettivo principale** | Contratto chiaro, fix minimo, zero perdita dati |
| TD-015 RateLimitStore unwired | OPEN | import solo in test; `main.py` budget process-local; reset-limit mai implementato | Basso/teorico (non sfruttabile da client) | **DEFER + decisione** | Wiring = feature con decisione multi-worker; solo drift doc reale |
| Drift Costituzione §3.5 | NUOVO (non nel register) | `§3.5:280` "60s / IP" vs codice per-utente (M6) | Trascurabile (doc) | **MUST — sub-task doc** | Correttore fattuale del comportamento M6 implementato |
| Drift docstring `rate_limit_store.py` | NUOVO | `:1-11` dichiara reset-limit attivo inesistente | Basso (fuorviante) | **MUST — sub-task doc** | Rimuovere la falsa protezione dichiarata |
| Racc. stale I-17 audit | NUOVO | `docs/backend_architecture_audit.md:245` | Trascurabile | SHOULD | Superata da M6 |
| TD-010 poweruser | CHIUSO | `auth.py:402-416`, 9 route, test 7 | — | no | Verificato risolto |
| Multi-worker | UNKNOWN | nessuna config; single-worker doc | — | OUT-OF-SCOPE | Decisione di prodotto |
| M7-F-006 lenient input | DESIGN | 200 gap-aware / default | nessuno | no | Documentato |
| Legacy 261 endpoint | NON-FINDING | nessuna evidenza (M7/M8) | — | no | No debt artificiale |

---

## 5. M9 scope proposto

**Obiettivo principale (MUST): TD-013 — formalizzare il contratto di reset del
work-dir** (E-CONTRACT-001 → contratto formale).

Contratto proposto (Opzione A, raccomandata — superficie minima):
- `POST /api/v1/files/work-dir` body `{"path": ""}` (o whitespace) =
  **reset**: `upload_dir` torna al default `<backend>/uploads`; risposta
  `200 {"status": "reset", "path": <default>}`.
- Path non vuoto assoluto → invariato (200 set).
- Path non assoluto → 400 (invariato).
- **Reset NON cancella né sposta alcun file** (nessuna perdita dati): i
  metadata `files` restano; i byte fisici nel vecchio path restano orfani
  (documentato; GC fuori scope M9).
- Frontend `handleUnlinkDir`: accetta 200 reset, elimina il try/catch vuoto
  (superficie errore: mostra `err.detail`), messaggio invariato
  ("server only") — ora veritiero.

**Sub-task MUST (coerenza documentale rate-limit):**
- Costituzione §3.5:280 → "Rate limit: 60 mutazioni / 60s / utente autenticato
  (fallback IP)." (correzione fattuale del comportamento M6; NON cambiamento
  di policy).
- `rate_limit_store.py` docstring → dichiarare il modulo **prototipo non wired,
  riservato a un futuro hardening multi-worker**; rimuovere la clausola
  "restart bypass della protezione" riferita a una protezione inesistente.
- `docs/backend_architecture_audit.md` I-17 → annotazione "superseded by M6
  (single-worker decision)".
- Decisione TD-015 registrata: **DEFER** con motivazione (in register, in fase
  di implementation — NON ora).

**SHOULD:**
- Matrice error contract (`recovery/development/M7/ERROR_CONTRACT_MATRIX.md`):
  E-CONTRACT-001 → "FORMALIZZATO in M9" con il nuovo contratto.
- Parity locale `it.ts`/`en.ts` se citano work-dir (verifica in implementazione).

**DEFER:**
- Wiring di un rate-limit condiviso / nuova policy reset-limit (decisione
  multi-worker richiesta).
- GC dei byte orfani dopo reset (igiene, milestone futura).

## 6. Explicit out-of-scope

- Nessun cambiamento a `RateLimitStore` (nessuna wiring, nessuna nuova policy).
- Nessuna decisione multi-worker (evidenza UNKNOWN, decisione di prodotto).
- Nessuna modifica ad auth/poweruser (TD-010 chiuso).
- Nessun refactoring opportunistico di `file_parser`, `state_manager`,
  `web_files`, `main.py` oltre il contratto reset.
- Nessuna modifica a DCF rate limiter (`core/dcf/network_security.py`).
- Nessuna modifica alle route legacy (261) — non-finding.
- Nessuna migrazione dati.

## 7. Formal contract — work-dir

```
GET  /api/v1/files/work-dir
  → 200 {"path": <upload_dir attuale>}            (invariato)

POST /api/v1/files/work-dir
  body {"path": "..."}
  → path vuoto/whitespace     200 {"status":"reset","path":<DEFAULT_UPLOAD_DIR>}
  → path assoluto valido      200 {"status":"ok","path":<normalized>}   (invariato)
  → path relativo             400 "Path must be absolute"                (invariato)
  → errore fs                 500 (invariato)

Auth: POST sotto /api/ → auth richiesta dal middleware (invariato).
Persistenza: upload_dir scritto su stato (persist() → RPO ≤ 30s o flush).
Reset: NON cancella/sposta byte; NON altera i metadata files.
Restart: upload_dir resta persistito; default al primo avvio = <backend>/uploads.
```

`DEFAULT_UPLOAD_DIR = <backend>/uploads` (path già usato da
`file_parser.__init__:85`; da estrarre come costante condivisa per il contratto,
senza cambiarne il valore).

## 8. Invariants I-M9-*

Verificabili automaticamente:

```
I-M9-1  POST /files/work-dir {"path":""} → 200 {"status":"reset"}; get_work_dir() == DEFAULT
I-M9-2  POST /files/work-dir {"path":"rel/path"} → 400 (invariato)
I-M9-3  POST /files/work-dir {"path":"/tmp/x"} → 200; get_work_dir() == /tmp/x (invariato)
I-M9-4  reset: |files| invariata prima/dopo (nessuna perdita di metadata)
I-M9-5  reset: nessun file fisico eliminato nel precedente upload_dir
I-M9-6  reset → persist → restore: upload_dir == DEFAULT (semantica restart)
I-M9-7  Costituzione §3.5 NON contiene più "60s / IP" (grep) e dichiara per-utente
I-M9-8  docstring rate_limit_store.py NON dichiara un reset-limit attivo in production
I-M9-9  Register: TD-015 = DEFER con motivazione; TD-013 = RISOLTO in M9
I-M9-10 baseline byte-exact pre/post; server STOPPED; working-tree delta = soli file M9
I-M9-11 frontend handleUnlinkDir: nessun catch vuoto (surfacing errore) — tsc PASS
```

## 9. Implementation plan (step-by-step)

1. **Pre-flight**: server STOPPED, listener liberi, baseline byte-exact,
   working tree pulito.
2. **Backend**: estrarre `DEFAULT_UPLOAD_DIR` (costante, valore invariato) in
   `file_parser`; in `web_files.py:352-364` gestire `path` vuoto/whitespace →
   `file_parser.set_work_dir(DEFAULT_UPLOAD_DIR)` + `_persist()` + risposta
   `{"status":"reset","path":...}`.
3. **Test**: aggiornare `test_m7_e2e_critical.py::test_files_workdir_roundtrip`
   (reset → 200, set → 200, invariante I-M9-1/2/3); nuovo `test_m9_workdir_contract.py`
   (I-M9-1..I-M9-6: reset, relativo 400, set, no-data-loss metadata, no-byte-delete,
   restart roundtrip con persist/restore su tempdir).
4. **Frontend**: `handleUnlinkDir` — niente catch vuoto; su `res.ok` gestisce
   `status==="reset"`; su errore mostra `err.detail`.
5. **Docs**: Costituzione §3.5 (correzione per-utente); docstring
   `rate_limit_store.py` (prototipo non wired); `docs/backend_architecture_audit.md`
   I-17 (superseded); matrice error contract (E-CONTRACT-001 formalizzato);
   parity locale se necessario.
6. **TD register** (fase implementation): TD-013 → RISOLTO in M9; TD-015 →
   DEFER motivato.
7. **Regressione completa** (gate §11) + artifact sweep (§12).
8. **Commit atomico** `M9: formalize work-dir reset contract` + verdetto finale.

## 10. Test strategy

- **Unit/contract** (`test_m9_workdir_contract.py`, tempdir via conftest M8):
  reset 200 + default, relativo 400, set 200, `|files|` invariata, byte non
  eliminati, restart roundtrip.
- **E2E aggiornato**: `test_m7_e2e_critical.py` roundtrip work-dir adeguato al
  nuovo contratto (il vecchio 400 è ora reset documentato).
- **Doc invariants** (grep-based, in `test_m9_*` o check dedicato): I-M9-7/8.
- **Frontend**: `tsc --noEmit` exit 0 + Jest 23/23 (nessun test componente
  FileUploader esistente; modifica limitata a error-handling).
- **Regressione**: suite backend completa (2870+ / 0 failed), coverage ≥60%,
  fase518 (85), ruff, secret scan.

## 11. Regression gates

- Backend: **2870+ passed / 0 failed** (il vecchio comportamento 400 non è più
  atteso per path vuoto; test M7 aggiornato di pari passo).
- Coverage ≥ 60%.
- Frontend: Jest **23/23**; `tsc --noEmit` exit 0.
- Ruff: 0 errori; secret scan: pulito.
- fase518: 85 passed (invarianza manifest/baseline).
- Baseline byte-exact pre/post (`28a4dc2e…` / `11de6092…`).

## 12. Artifact / baseline protection gates

- Nessun test istanzia `RateLimitStore` sul path di default
  (`backend/rate_limit.db` non deve essere creato/modificato dalla suite →
  i test usano tmp path, come già `test_rate_limit_store.py`).
- Artifact reali immutati pre/post suite: `state.json` (+manifest) byte-exact;
  `users.json` `76ec5348…`; `knowledge_gaps` `16e62507…`; `telemetry`
  `98af051e…`; `uploads/` 203.
- I nuovi test del work-dir usano upload_dir tempdir (conftest M8) → il default
  non viene mai scritto realmente.
- Server STOPPED a inizio/fine (AD-10, Costituzione §11.5).

## 13. Security / secret gates

- Nessuna nuova superficie auth (POST resta sotto middleware auth).
- Nessun secret introdotto; secret scan su diff pre-commit.
- Reset non è un bypass di sicurezza (stesso ruolo auth delle mutazioni).

## 14. Multi-process / restart semantics

- Contratto single-worker invariato (README, M6/TD-005). Il reset work-dir è
  restart-persistent (upload_dir nello stato) — invariante I-M9-6.
- Con N worker lo stato file è già condiviso per file (assunzione single-worker
  esistente, invariata). Nessun cambiamento introdotto da M9.

## 15. Rollback

- Backend: revert di `web_files.py` (1 file) + eventuale costante in
  `file_parser.py`; nessuna migrazione.
- Test: revert dei 2 file test.
- Frontend: revert di `FileUploader.tsx` (1 file).
- Docs: revert dei file documentali.
- Baseline mai toccata; restore byte-exact sempre disponibile da
  `recovery/phase4/baseline/`.
- Nessuna cancellazione dati: il reset non cancella nulla → rollback senza
  perdita.

## 16. Definition of Done

```
CODE ✓  TEST ✓  INVARIANTS (I-M9-1..11) ✓  RUNTIME ✓  PERSISTENCE ✓
RESTART ✓  SNAPSHOT ✓  RESTORE ✓  AUDIT ✓  DOCUMENTATION ✓
NO NEW AUTHORITY  NO BYPASS  NO DATA LOSS  NO SEMANTIC COLLISION  NO LLM REFRAMING
```

## 17. Failure / STOP conditions

- Baseline non byte-exact a pre-flight o post-suite → **STOP, BLOCKED**.
- Server/worker vivo durante il ciclo → **STOP** (Costituzione §11.5/AD-10).
- Qualsiasi test che istanzi `RateLimitStore` sul path di default → **STOP**.
- Working-tree delta oltre i file M9 (incluso artifact runtime modificato) →
  **STOP**.
- Un nuovo writer di `state.json` diverso da `core/persistence.py`
  (INV-12) → **STOP**.
- Test M7 che ancora asseriscono 400 per path vuoto non aggiornati → **STOP**
  (contratto incoerente).

## 18. Relazione con AD e Costituzione

- **§11.5 / AD-10**: immutabilità baseline; server STOPPED; verdetto baseline
  valido solo con SHA coincidenti.
- **§12 (Development Rules)**: lifecycle obbligatorio, classificazione (H — API/UX),
  livelli di test 1-4, DoD, regola di STOP.
- **§19 (M4)**: precedente di pattern (isolamento + contratti formali); il
  reset work-dir segue la stessa disciplina (contratto → test → doc).
- **AD-7**: rate-limit per-utente + single-worker — base della decisione
  DEFER di TD-015 e della correzione §3.5.
- **AD-8**: poweruser — verificato chiuso, nessun impatto.
- **§3.5**: oggetto della correzione documentale (fatto, non policy).

## 19. Open questions / decisions required

1. **Forma del reset**: Opzione A `{path:""}` → reset (raccomandata, nessuna
   modifica strutturale frontend) vs Opzione B nuovo `DELETE /files/work-dir`
   (RESTful, richiede modifica frontend). → default: **A**.
2. **Byte orfani post-reset**: lasciarli (zero-data-loss, GC fuori scope) —
   raccomandato — vs cleanup best-effort nel reset. → default: **lasciarli**.
3. **Costituzione §3.5**: correzione fattuale in-scope (raccomandata) vs
   congelare il documento e correggere solo nei report. → default: **in-scope**.
4. **TD-015**: conferma decisione **DEFER** (senza wiring). → default: sì.
5. **Frontend**: mantenere messaggio "server only" (veritiero post-reset) vs
   riformularlo. → default: invariato.
6. **Test M7 E2E**: aggiornare l'asserzione 400→reset nello stesso commit M9
   (raccomandato) vs introdurre una transizione. → default: aggiornare.

---

*Documento di sola progettazione. Nessuna modifica al repository durante la
stesura. Baseline immutata; server STOPPED.*
# AEON — ARCHITECTURE AUDIT REPORT

> Audit architetturale condotto sul **codice reale** del repository `/Users/g_dl/AEON`
> (non solo ricognizione): verifica diretta via grep/call-graph su `backend/core`,
> `backend/api`, `frontend`, `aeon_core`.
>
> Baseline di riferimento: `backend/state.json` sha256 `28a4dc2eadffd6f0` (state_version 10,
> KG 13 nodes/10 edges, candidates 44, server STOPPED).
>
> Formato per finding: `ID → severità → evidenza → impatto → causa → invariante → remediation → priorità`.
> Priorità finale P0 (blocca baseline) / P1 (consolidamento architetturale) / P2 (hardening) / P3 (cleanup).

---

## A. Contesto e perimetro

| Area | Dimensione |
|---|---|
| `backend/core/` | 357 file `.py`, 100.535 righe |
| `backend/api/` | 40 file, 21.293 righe, 35 router modulari |
| `backend/tests/` | 158 file, 36.061 righe |
| `frontend/` | 140 file `.ts/.tsx`, 30.756 righe (Next.js 14 Pages Router, React 18, TS strict, Tailwind, zustand, d3-force, react-three-fiber, recharts) |
| `aeon_core/` | 171 file `.py`, 17.012 righe (v1.2.0, editable nel venv backend) |
| Endpoint totali | ~684 (35 modulari + 264 legacy `api/_routes_legacy.py`) |

Verifiche eseguite: dependency graph core/aeon_core, authority map e gateway KG,
StateManager (singleton/circolarità), persistence (atomicità/journal/versioning),
lineage/evolution (ledger/snapshot/replay), API (modulari vs legacy vs doc),
frontend/backend contract, realtime (SSE), security (auth/rate-limit), git/reproducibility.

---

## B. Verifiche PASS (nessuna azione richiesta)

### B.1 Confine architetturale backend ⇄ aeon_core — PULITO
- aeon_core è consumato dal backend in **2 soli bridge lazy**: `core/state_manager.py:695`
  (EthicalCore) e `core/file_import_integration.py:25-34` (import_engine).
- Nessun import `backend → aeon_core` top-level: entrambi i bridge sono import ritardati.
- Nessun import `aeon_core → backend`. Direzione unica e senza accoppiamento ciclico.

### B.2 Authority map / KAE write-gateway — PULITO
- Mutatori KG reali solo in: `enhanced_knowledge_graph`, `graph_ingestion` (`safe_add_*`),
  `knowledge_acquisition_engine` (KAE), `persistence` (restore), `knowledge_consolidation`
  (`authorized_write`), `semantic_learning_layer` (`authorized_write`).
- Tutti i callers di `safe_add_*` (`concept_learning_engine`, `kacf_engine:626-630`,
  `file_import_integration:106-165`) operano dentro `authorized_write`/`is_write_authorized`.
- `enhanced_knowledge_graph.py:191-205`: write-guard fail-closed (`_check_write`); nessun bypass.
- KAE confermato unico write-gateway: ogni mutazione KG degli endpoint attivi passa per
  `ingest_*`/`submit_candidate`/`validate_candidate` (verifica POST_F5 §G riconfermata).

### B.3 StateManager: singleton e circolarità di import — PULITO
- `STATE = AEONState()` (state_manager.py:1621), `get_state()` (state_manager.py:1624).
- Tutti gli import di `get_state` nei core sono **lazy** (KAE:218, evolution_history:53,
  CMC:1100, knowledge_extraction:345, web_ingestion:27). Nessuna circolarità a livello modulo.

### B.4 Lineage/evolution: ledger e replay — PULITO (limite documentato)
- `evolution_history.continuity()` e `replay()` (evolution_history.py:314-348) ricostruiscono
  la catena versioni esatta; la mancanza di KG storico per-version è **dichiarata onestamente**
  come "PARTIALLY REPLAYABLE" (append-only deltas + state.json backups + cognitive_lineage).
- Journal manifest: 200 scritture, state_version 306→505 **continui, senza gap**.

### B.5 Recovery fail-closed — PULITO
- `recovery_transaction` (persistence_safety.py:506-560): detect→validate→preserve→candidate→
  stage→verify→activate, HALT su RecoveryRequired/NoValidBackup; mai stato vuoto da recovery.
- Promesse F1–F5/M2/M3 di recovery rispettate; baseline `28a4dc2eadffd6f0` ripristinata byte-exact.

### B.6 Realtime SSE — PULITO (pattern coerente)
- `api/routes/stream.py`: SSE su `_sse_clients` + `SSEManager` + `threadsafe_sse.fanout/bind_loop`;
  autenticazione bypassata solo per `/api/v1/stream/*` (security.py:33-34). Niente WebSocket.

---

## C. FINDING — report dettagliato

---

### AD-1 — Persistenza fisica solo a full-save (30s): il save "incrementale" non scrive su disco

| Campo | Valore |
|---|---|
| **Severità** | ALTA |
| **Evidenza** | `core/persistence.py:916-981`: `_save_incremental` nel branch non-full costruisce `full_json` e lo assegna a `_full_state_cache` (riga 977) **ma non chiama `atomic_write`**; `_full_state_cache` è **mai letto** da nessuna parte (definito :269, assegnato :924/:977, zero letture). Journal reale: 200 scritture, **delta inter-scrittura 30.0s esatti** (184×30.0, 12×30.1, 2×29.9, 1×30.2) — nessuna scrittura a 3s/10s. |
| **Impatto** | La persistenza è un **batching da 30s**, non incrementale. Un crash/stop tra due full-save (fino a 30s) perde le mutazioni non ancora flushate; il modello mentale "save incrementale a 3s" (loop `main.py:100-104`) è falso. |
| **Causa** | `_save_incremental` fu scritto con l'intento di preparare JSON in cache per il full-save successivo (`_module_json_cache`), ma il ramo finale non persiste; `_full_state_cache` è un residuo morto; il timer di force-save (30s) è l'unico garante della scrittura. |
| **Invariante violata** | Persistenza durevole dello stato autorizzato: le mutazioni devono essere persistite, non solo tenute in memoria fino al prossimo full-save. |
| **Remediation** | (1) Far scrivere davvero il branch incrementale (atomic_write del delta o del full_json) oppure rimuovere il nome "incrementale" e documentare il batching a 30s come contratto; (2) rimuovere `_full_state_cache` (dead) o riutilizzarlo per la scrittura; (3) `flush()` in `lifespan` shutdown (main.py:132) per evitare la race del thread daemon. |
| **Priorità** | **P1 — consolidamento architetturale** (data-loss window ≤30s è accettabile come contratto dichiarato, ma la dicitura "incrementale" e il codice morto no) |

---

### AD-2 — Doppio meccanismo "dirty" non sincronizzato (StateManager counter vs persistence set)

| Campo | Valore |
|---|---|
| **Severità** | MEDIA-ALTA |
| **Evidenza** | `state_manager.persist()` (state_manager.py:1093-1104) guarda **solo** `self._dirty` (counter, incrementato da `mark_dirty()` :1090). Le mutazioni core (KAE:62, CMC:1095, evolution_history:47, kg_authority_router:335, semantic_learning_layer:374/459) chiamano `persistence.mark_dirty(module_key)` (persistence.py:272) che popola `_dirty_modules` **senza toccare `self._dirty`**. Le route API invece chiamano `_sm.mark_dirty()` (state.py:1165/1225/1244, web_files.py:394/489/548). |
| **Impatto** | Se una mutazione avviene **solo via modulo core** (es. consolidamento automatico KAE, knowledge_consolidation) senza una route API che chiami `_sm.mark_dirty()`, `persist()` può tornare `return` a riga 1101/1104 senza salvare: la scrittura è rimandata al prossimo force-save (30s) — allungando la finestra di perdita di AD-1 fino a ~60s nel peggiore dei casi. Il sistema "funziona" solo perché il force-save ogni 30s copre il caso. |
| **Causa** | Due canali di dirty evoluti separatamente: il set per-modulo (persistence) e il counter globale (state_manager); nessun collegamento bidirezionale. |
| **Invariante violata** | Ogni mutazione autorizzata deve marcare il sistema come "dirty" nel canale osservato dal save-loop. |
| **Remediation** | (1) Unificare: `persistence.mark_dirty` dovrebbe anche incrementare il counter dello StateManager (o `persist()` deve guardare anche `_dirty_modules`); (2) test che verifica: mutazione KAE senza route → persist() entro <30s scrive su disco. |
| **Priorità** | **P1** (collegata ad AD-1) |

---

### AD-3 — Eager loading dello stato completo via `api/routes/_shared.py`

| Campo | Valore |
|---|---|
| **Severità** | MEDIA |
| **Evidenza** | `api/routes/_shared.py:14` `_sm = get_state()` + `:37` `cre = CognitiveResponseEngine()` + `:38` `orchestrator_v2 = CognitiveOrchestratorV2(...)` **a livello di modulo**. 32 file route importano `_shared` (routes/__init__.py:3). Importare una qualunque route carica l'intero state + modello embedding. |
| **Impatto** | Ogni processo che importa un router (test, tooling, worker) materializza il singleton completo: memoria/CPU a startup, dipendenza da embedding model anche per route che non lo usano, `get_state()` anticipato che può falsare test di bootstrap. |
| **Causa** | Convenzione storica "get_state globale condiviso", non necessaria a livello di import. |
| **Invariante violata** | Separazione dei contesti: le route devono dipendere dallo state al momento della chiamata, non all'import. |
| **Remediation** | (1) `_sm`/`cre`/`orchestrator_v2` risolti lazy dentro le funzioni route (o via `Depends`); (2) `_shared` espone solo helper puri; (3) verificare import-time contro test che importano i router. |
| **Priorità** | **P2 — hardening** (non è un bug runtime, ma degrada startup e testabilità) |

---

### AD-4 — Legacy API: 264 route live ma escluse da OpenAPI, con path duplicati

| Campo | Valore |
|---|---|
| **Severità** | MEDIA |
| **Evidenza** | `api/_routes_legacy.py` (4.622 righe): **264 route** montate con `include_in_schema=False` (routes/__init__.py:42-43). Path che **duplicano** i modulari: `POST /ask` (legacy:282 vs ask.py:448), `GET /network` (legacy:2029 vs state.py:425), `POST /reset` (legacy:2139 vs state.py:521), `POST /web/scan` (legacy:2239 vs web_files.py:236), `GET /evolution` (legacy:590), `POST /evolution/auto-train` (legacy:1140), `POST /feedback` (legacy:2124), `GET /memory` (legacy:585 — **esiste solo nel legacy**, il modulare memory.py espone solo `/memory/*`). |
| **Impatto** | Superficie API doppia: i path duplicati sono risolti dalla prima route registrata (modulare vince per ordine), ma la presenza del legacy crea: (a) endpoint orfani funzionanti ma non documentati (`GET /memory`, `/reasoning/*`, `/self/*`, `/goals/*`); (b) rischio di divergenza se l'ordine cambia; (c) manutenzione doppia. |
| **Causa** | Migrazione monolitico→modulari incompleta: il legacy è tenuto "per backward-compat" senza piano di rimozione. |
| **Invariante violata** | Un solo contratto pubblico canonicamente documentato (OpenAPI). |
| **Remediation** | (1) Inventario endpoint legacy realmente consumati (frontend/curl/worker); (2) rimozione in milestone dedicata dei path non consumati e dei duplicati vinti dai modulari; (3) test di collisione path che fallisce se due router registrano lo stesso metodo+path. |
| **Priorità** | **P2** |

---

### AD-5 — Doc drift: `/api/v1/chat`, `/api/v1/upload`, `/api/v1/scan` citati ma inesistenti

| Campo | Valore |
|---|---|
| **Severità** | BASSA |
| **Evidenza** | `frontend/locales/it.ts:773` ed `en.ts:773` documentano all'utente `POST /api/v1/chat`, `POST /api/v1/upload`, `POST /api/v1/scan`. Nel backend: `/chat` **nessun match**; upload reale = `POST /files/upload` (web_files.py:360) e `POST /files/upload-batch` (:425); scan reale = `POST /web/scan` (web_files.py:236). Il codice frontend usa correttamente `/api/v1/ask` (ChatInterface.tsx:135, AeonInterface.tsx:804) — nessun break runtime. |
| **Impatto** | Utenti che seguono la doc interna ricevono 404 (o 401) su endpoint inesistenti; percezione di API rotta. |
| **Causa** | Doc scritte su una versione precedente del contratto, mai aggiornate al routing modulare. |
| **Invariante violata** | La documentazione esposta all'utente deve riflettere il contratto reale servito. |
| **Remediation** | Correggere `it.ts`/`en.ts` ai path reali (`/api/v1/ask`, `/api/v1/files/upload`, `/api/v1/web/scan`). |
| **Priorità** | **P3 — cleanup** |

---

### AD-6 — `load_snapshot` non ripristina alcun sottosistema (snapshot "soft")

| Campo | Valore |
|---|---|
| **Severità** | MEDIA (gap noto, già documentato come fuori-scope M3) |
| **Evidenza** | `core/cognitive_lineage.py:238-263`: `load_snapshot` imposta solo `self.active_snapshot_id` e ritorna l'oggetto snapshot; **non** ripristina KG, memoria, candidate, stato cognitivo. Nessuna chiamata a restore/engine nei 45 righe del metodo (verifica grep). |
| **Impatto** | Un chiamante si aspetta "load snapshot = ripristino", ma ottiene solo una selezione di un id; il ripristino reale richiede il percorso persistence restore (intero stato) — i due meccanismi non sono allineati. |
| **Causa** | Progettato come snapshot del lineage cognitivo (metadata), non come restore point architetturale; gap dichiarato onestamente nel design M3 (fuori scope). |
| **Invariante violata** | Coerenza semantica API: "load" deve significare "ripristina" o essere rinominato. |
| **Remediation** | (1) Rinominare in `select_snapshot`/`activate_snapshot` e documentare che non ripristina lo stato; (2) o (futuro milestone) collegare load_snapshot al ripristino per-version reale. |
| **Priorità** | **P3** (gap documentato, non silenzioso) |

---

### AD-7 — Rate-limit solo per IP con memoria in-process; nessun limit per path/utente

| Campo | Valore |
|---|---|
| **Severità** | BASSA-MEDIA |
| **Evidenza** | `main.py:28-40`: `rate_limit_middleware` applica 60 req/min per **IP** (solo metodi mutanti `/api/`), memoria `_rate_hits` in-process (perde su restart, nessun backend condiviso); `/api/v1/stream/*` e `/health` sono exempt (security.py:24-28). Nessun rate-limit per-path né per-utente autenticato. |
| **Impatto** | In produzione dietro un solo host: tutti i client dietro NAT condividono l'IP → falso 429 collettivo o, al contrario, un singolo client autenticato può abusare senza limite per-path. |
| **Causa** | Rate-limit "belt-and-suspenders" per dev, non progettato per multi-tenant. |
| **Invariante violata** | Equità e resilienza dell'autenticazione/autorizzazione sotto carico. |
| **Remediation** | Rate-limit per (utente|API key|IP) con backend condiviso opzionale; escludere chiaramente i path pubblici; documentare il modello. |
| **Priorità** | **P3** (non blocca: default-deny auth presente) |

---

### AD-8 — `dcf/start` documentato "poweruser-only" ma il middleware accetta qualsiasi JWT valido

| Campo | Valore |
|---|---|
| **Severità** | BASSA |
| **Evidenza** | `frontend/locales/it.ts:773`/`en.ts:773` dichiarano `POST /api/v1/dcf/start` come "richiede token poweruser". Nel codice: `dcf/start` (dcf.py:199-201) non ha `Depends` su ruolo; `auth_middleware` (main.py:43-63) accetta **qualsiasi** JWT valido o API key (`decode_token` non verifica `role`), senza distinguere `poweruser`. |
| **Impatto** | La promessa di privilege separation "poweruser" non è enforced: qualsiasi utente autenticato (o, con `AEON_API_KEY` unica, chiunque con la key) può avviare DCF. |
| **Causa** | Ruolo nel token è scritto ma mai consultato nel middleware/route per path "poweruser". |
| **Invariante violata** | Autorizzazione fine (role-based) dove dichiarata. |
| **Remediation** | (1) Verificare `role == "poweruser"` per i path documentati poweruser (dall'elenco `it.ts`); (2) o rimuovere la dicitura poweruser dalla doc se il modello è "auth semplice". |
| **Priorità** | **P3** (single-instance dev; default-deny presente) |

---

### AD-9 — Git/reproducibility: 2 soli commit, gran parte del codice untracked

| Campo | Valore |
|---|---|
| **Severità** | MEDIA (rischio operativo) |
| **Evidenza** | `git log` → 2 commit (`d58c8d4f`, `d371416b`); la maggioranza di `backend/core`, `aeon_core`, `frontend` è **untracked**; baseline certificata vive in `recovery/phase4/baseline/` fuori dal track. |
| **Impatto** | Nessun punto di ripristino git per il codice: un errore distruttivo su file untracked non è recuperabile via VCS; la reproducibility del build è affidata a path locali. |
| **Causa** | Repository mai committato sistematicamente (solo commit di "snapshot" sporadici). |
| **Invariante violata** | Il codice sorgente e la configurazione di build devono essere versionati e riproducibili. |
| **Remediation** | Commit strutturato del baseline attuale (sorgenti + `requirements*.txt` + venv spec), poi milestone di versioning regolare. |
| **Priorità** | **P2** |

---

### AD-10 — Baseline immutabile: una baseline certificata non deve mai essere `SAVE_PATH` di un processo vivo

| Campo | Valore |
|---|---|
| **Severità** | MEDIA (rischio procedurale) |
| **Evidenza** | Durante questo stesso audit, un `uvicorn main:app` avviato alle 19:14 ha riscritto `backend/state.json` (full-save ogni 30s) mentre la baseline certificata `28a4dc2eadffd6f0` era il contenuto atteso del file: hash passato a `40f85c4a…`, dimensione 6.4MB vs 2.1MB, journal fino a state_version 505. Gli operatori dell'audit erano read-only; la contaminazione è stata causata dal runtime. |
| **Impatto** | Qualsiasi audit/milestone che verifica la baseline mentre un runtime è vivo produce un falso negativo (baseline "PASS") o una falsa contaminazione (restore non necessario) — entrambi corrompono la fiducia nel ciclo certificazione→verifica. In questo caso ha **invertito il verdetto del report** (da "PASS, server STOPPED" a "contaminata"), richiedendo stop + restore. |
| **Causa** | Il processo milestone (§11.4) prescriveva lo stop del server ma non rendeva **impossibile** l'uso del path baseline da parte di un runtime già avviato fuori dal ciclo (es. sessioni precedenti, server dimenticati). |
| **Invariante violata** | Una baseline certificata deve essere **immutabile durante audit e verifiche**; nessun runtime può avere come destinazione di persistenza il file della baseline durante tali operazioni. |
| **Remediation** | (1) Nuova regola operativa normativa in Costituzione §11 (es. §11.5): "baseline immutabile durante audit/verifiche; verifica obbligatoria `lsof -i :8000`/`:3000` e `ps` prima di dichiarare lo stato di partenza; nessun runtime con `SAVE_PATH` = baseline"; (2) strumento di verifica: `check_no_runtime()` eseguito a inizio e fine milestone; (3) TD-002/003 correlati: lo shutdown deve `flush()` per non lasciare finestre di scrittura residue. |
| **Priorità** | **P2 — hardening di processo** (non è un bug del runtime, ma prevenzione della contaminazione della baseline) |

---

## D. Sintesi e conclusioni

### Nessuna violazione P0
L'audit **non ha trovato** violazioni di blocco della baseline (P0): il confine
architetturale aeon_core⇄backend è pulito, il write-gateway KG (KAE) è rispettato
senza bypass, il recovery è fail-closed, il ledger di evoluzione è continuo e la
baseline certificata `28a4dc2eadffd6f0` resta intatta.

### Classificazione per priorità

| Priorità | Finding | Natura |
|---|---|---|
| **P0** | — | nessun blocco della baseline |
| **P1** | AD-1 persistenza solo full-save 30s (data-loss window + codice morto) | consolidamento architetturale |
| **P1** | AD-2 doppio dirty non sincronizzato (allunga la finestra di AD-1) | consolidamento architetturale |
| **P2** | AD-3 eager loading `_shared.py` | hardening |
| **P2** | AD-4 legacy API 264 route live non documentate + path duplicati | hardening |
| **P2** | AD-9 git/reproducibility (2 commit, untracked) | hardening |
| **P2** | AD-10 baseline immutabile (regola operativa) | hardening di processo |
| **P3** | AD-5 doc drift chat/upload/scan | cleanup |
| **P3** | AD-6 `load_snapshot` soft (gap documentato) | cleanup |
| **P3** | AD-7 rate-limit per-IP in-process | cleanup |
| **P3** | AD-8 "poweruser" non enforced | cleanup |

### Note di prioritizzazione (verdetto utente, M4-0)

> Consolidamento consigliato: **solo AD-1 + AD-2 (+ AD-10 come regola operativa)**
> nella milestone **M4 — Persistence/Dirty Consolidation**. AD-3/4/5/6/7/8/9 sono
> debito valido ma non il collo di bottiglia architetturale; verranno riesaminati
> dopo M4 con un audit breve per verificare il nuovo contratto di persistenza.

### Invarianti da consolidare (per i P1)
1. **Persistenza durevole**: ogni mutazione autorizzata è su disco entro un intervallo
   dichiarato (o è un contratto "batching 30s" esplicito), con `flush()` allo shutdown.
2. **Dirty unificato**: una sola sorgente di verità per "c'è qualcosa da salvare".
3. **Baseline immutabile (AD-10)**: nessun runtime può avere la baseline come `SAVE_PATH`
   durante audit/verifiche; check `check_no_runtime()` a inizio/fine milestone.

### Note metodologiche
- TD-001 (isolamento `test_benchmark.py` da `SAVE_PATH` reale) resta REGISTERED come
  prerequisito delle prossime milestone con Runtime E2E.
- Le verifiche B.1–B.6 confermano l'audit POST_F5 §G: nessun anti-pattern
  MEMORY→KNOWLEDGE/KG, nessun bypass KAE, `api/routes.py` (monolitico 4.591 righe)
  è dead code (il package `api/routes/` è il contratto attivo).

---

## E. Stato finale e correzione live

> **Correzione post-audit (verifica 23:26):** durante l'audit il server backend
> (`uvicorn main:app`, PID 27333, avviato 19:14) era **in esecuzione** e ha
> riscritto `backend/state.json` a ogni full-save (30s). La baseline certificata
> `28a4dc2eadffd6f0` **non è più** il contenuto live del file: hash attuale
> `40f85c4a…` (6.4MB vs 2.1MB, journal fino a state_version 505).
> Questo è la **conferma live di AD-1/AD-2** (persistenza a batching 30s e
> riscrittura continua). Gli operatori dell'audit (grep/letture JSON) sono stati
> **read-only**; lo scrittore è il processo uvicorn.

- Baseline: **RIPRISTINATA byte-exact** (`28a4dc2eadffd6f0` / manifest `11de6092`),
  server uvicorn+next fermati dopo l'audit. Stato finale: server STOPPED, baseline intatta.
- Verdict audit: **COMPLETED — nessun P0; 2×P1, 5×P2, 4×P3** (AD-1..AD-10;
  AD-10 aggiunto a chiusura audit come regola operativa).
- Prossimo passo: **M4 — Persistence/Dirty Consolidation** (AD-1+AD-2+AD-10) secondo
  l'ordine concordato: congelare baseline → registrare TD (fatto) → definire il contratto
  di durevolezza → una sola sorgente di verità per dirty → correggere `_save_incremental`
  → eliminare `_full_state_cache` → test crash/flush → E2E → recovery → nuova baseline.
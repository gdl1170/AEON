# AEON — ARCHITECTURE CONSTITUTION

> **POST-CERTIFICATION DEVELOPMENT** — documento normativo di riferimento.
>
> Stato del documento: **MILESTONE 1 — ARCHITECTURAL CONSTITUTION**.
> Ogni futura modifica di AEON deve essere conforme a questo documento.
> Ogni modifica che violi una sezione qui normativa richiede una **revisione
> architetturale esplicita** prima di essere implementata.

---

## 0. Preambolo e stato di partenza

### 0.1 Natura del documento

Questa non è una descrizione estetica del sistema. È il **CONSTITUTIONAL
LAYER**: le sezioni contrassegnate come `[NORMATIVO]` sono vincolanti; le
sezioni `[DESCRITTIVO]` riportano lo stato reale verificato sul codice e
costituiscono la base fattuale su cui le regole normative si applicano.

### 0.2 Baseline certificata (F1–F5, POST-F5 AUDIT)

Le fasi di remediation sono concluse e **non vengono riaperte**:

```text
PHASE 1        Recovery                         ✓ PASS
PHASE 2        Persistence Safety               ✓ PASS
PHASE 2.5      Runtime Safety                   ✓ PASS
PHASE 3        Canonical Cognitive Chain         ✓ PASS
PHASE 4        Architecture Integrity            ✓ PASS

F1             Contradiction                     ✓ PASS
F2             Confidence Semantics              ✓ PASS
F3             Consolidation / Obsolescence      ✓ PASS
F4             Evolution / Continuity            ✓ PASS
F5             Memory Maturation                 ✓ PASS

POST-F5 AUDIT                                   ✓ PASS
```

Baseline certificata registrata in `recovery/development/AUDIT/POST_F5_MASTER_AUDIT.md`:

| Artefatto | Hash sha256 | Stato |
|---|---|---|
| `backend/state.json` | `28a4dc2eadffd6f0…` | state_version 10, KG 13/10, memoria 0 |
| `backend/state.json.manifest` | `11de6092fdaa89e7…` | 108 write, ultima write v10 |
| Server | nessun uvicorn su porta 8000 | STOPPED |
| Full suite | `2656 passed / 2 skipped / 2 xfailed` | rieseguito e coincidente |
| fase516 | `3 chain=True, unsafe=0, unknown=0, coverage 100%` | `READY_FOR_CUTOVER` |
| fase518 | `integrity_pass=True, protected_files_modified=[]` | `READY_FOR_PUBLICATION` |

Unica sorgente di restore della baseline:

```text
recovery/phase4/baseline/state.json.baseline_live
recovery/phase4/baseline/state.json.manifest.baseline_live
```

> **NOTA SULLO SCHEMA VERSION**: la roadmap dichiarava `schema v10`. Il
> codice reale definisce `_STATE_SCHEMA_VERSION = 2`
> (`backend/core/persistence.py:82`). Il valore `v10` nei report F2/F4 si
> riferiva alla **`state_version`** del file (contatore journal, non lo
> schema dell'envelope). Da ora la coppia autorevole è:
> `schema_version = 2` + `state_version` monotona. **Nessun nuovo documento
> deve riusare `v10` come versione di schema.**

### 0.3 Condizione di partenza effettiva (drift rilevato)

Verifica eseguita al momento della redazione di questo documento:

| File | Stato reale su disco |
|---|---|
| `backend/state.json` | hash `4a69bb65…`, **state_version 58**, KG 258 nodi / 124 edge, 122 candidati, 340 voci memoria consolidata |
| `backend/state.json.manifest` | `11de6092fdaa89e7…` (108 write, v10) — **coincide con la baseline** |
| `backend/state.json.manifest.json` | `8fc07ffe…` (200 write, journal attivo, ultima write v58) |
| Server | **uvicorn IN ESECUZIONE** (PID 91648, porta 8000) + `next dev` (PID 91686, porta 3000) |

**Interpretazione**: la baseline certificata è integra e preservata; ma il
file live è stato riscritto dal boot del server (evento identico a quello
già documentato in apertura sessione del POST-F5 audit, §B). Questo NON è un
incidente: è il comportamento atteso di `_save_incremental` quando il server
scrive dopo un restore. Tuttavia, **prima di ogni milestone**, lo stato di
lavoro deve essere ricondotto alla baseline certificata (§11 Recovery Rules).

### 0.4 Regola di fondo

> Non si assume che una futura modifica sia corretta solo perché i test
> precedenti passano. Ogni milestone deve dimostrare di **non degradare la
> baseline certificata** (§12 Development Rules, Definition of Done).

---

## 1. Identity `[NORMATIVO]`

### 1.1 Definizione

AEON è un **sistema cognitivo artificiale evolutivo** composto da componenti
computazionali, reti neurali, moduli cognitivi e sistemi di memoria
cooperanti. Non è un LLM, non è un chatbot, non è un wrapper di un modello
linguistico, non è un sistema RAG.

### 1.2 Invariante identitario

```text
I-15: AEON non è un LLM.
```

Ogni componente esterno di tipo generativo, se mai introdotto, è
classificato come **source/componente computazionale**, non come identità di
AEON. L'introduzione richiede una revisione architetturale separata
(§14 LLM / AI Technology Policy).

### 1.3 Fonte canonica

- `docs/AEON_VISIONE.md` — visione.
- `ARCHITECTURE.md`, `architettura-aeon.md` — descrizione architetturale.
- `README.md` (:3, :161-163) — dichiarazione esplicita di non-LLM.
- Locale frontend `frontend/locales/it.ts` / `en.ts` — stessa dichiarazione.
- Endpoint `/identity/state` e `/capabilities` — identità e capacità
  pubblicate a runtime (19 capability, knowledge matrix).

---

## 2. Cognitive Pipeline (catena canonica) `[NORMATIVO]`

### 2.1 Catena unica di creazione della conoscenza

Ogni conoscenza verificata nasce **solo** attraverso questa catena:

```text
SOURCE
  ↓
ACQUISITION
  ↓
INFORMATION
  ↓
REPRESENTATION
  ↓
COGNITIVE OBJECT
  ↓
CANDIDATE
  ↓
VALIDATION
  ↓
KAE (Knowledge Acquisition Engine)
  ↓
AUTHORIZED WRITE
  ↓
KG (Knowledge Graph)
  ↓
KNOWLEDGE STATE
  ↓
EVOLUTION
```

### 2.2 Divieti di bypass `[NORMATIVO]`

- Nessun componente può scrivere conoscenza nel KG al di fuori del KAE
  dentro `authorized_write()`.
- La memoria può rientrare nella catena **solo** come CANDIDATE
  (`MEMORY → REACTIVATION → CANDIDATE`), mai direttamente come Knowledge.
- `verified=True` non viene mai impostato da un componente che non sia il KAE
  a valle di una validazione; la confidence non è mai autorizzazione.

### 2.3 Mappa moduli reali (catena → implementazione)

| Stadio | Modulo reale | Note verificate |
|---|---|---|
| Acquisition | `core/web_ingestion.py`, `core/file_knowledge_pipeline.py`, `core/knowledge_extraction.py` | 3-tier extract→submit→validate; entità→`is_a` candidate; dup→`confirm_source` |
| Candidate | `core/candidate_knowledge.py` | store, `max_size=2000` |
| Validation | `core/validation_pipeline.py`, `core/cognitive_validation_framework.py` | `ValidationContext`, pipeline a stadi |
| KAE | `core/knowledge_acquisition_engine.py` (1529 righe) | unico gateway cognitivo di scrittura (INV-11) |
| KG | `core/enhanced_knowledge_graph.py`, `core/graph_ingestion.py` | mutazioni solo dentro `authorized_write()` |
| Knowledge State | `core/knowledge_state.py` | read-only; "consolidata" esiste SOLO dopo la catena completa |
| Evolution | `core/evolution_history.py`, `core/cognitive_evolution_observatory.py` | ledger append-only, `cognitive_version` SHA256 deterministico |

### 2.4 KAE — API di scrittura autorizzata

Percorso: `backend/core/knowledge_acquisition_engine.py`.

Costanti reali:

```text
VALIDATION_THRESHOLD    = 0.55
MAX_CONFLICTS           = 1
QUALITY_GATE_THRESHOLD  = 0.35
```

Metodi mutanti (tutti sotto `authorized_write()` + `_mark_dirty`):
`submit_candidate` (:310), `submit_statement` (:423), `validate_candidate`
(:544), `validate_pending` (:611), `_consolidate` (:738), `ingest_node`
(:901), `ingest_edge` (:932), `ingest_fact` (:971), `consolidate_node`
(:1000), `record_usage` (:1025), `register_source` (:1035), `add_example`
(:1046), `mark_verified` (:1057), `remove_node` (:1068), `remove_edge`
(:1078), `guided_consolidation` (:1328), `guided_obsolete` (:1479).

Flusso di scrittura:

```text
submit_candidate
  → RelationValidator → noise gate → quality contract (fail-open)
  → find_equivalent + merge → compute → add
validate_candidate
  → pipeline.run
  → STATUS_VALIDATED → _consolidate (authorized_write → safe_add_edge kind="fact",
     rules=[validated:id], provenance[0]) → _notify_knowledge_validated
  → STATUS_CONFLICTING → _record_candidate_contradictions (F1 classifier)
```

### 2.5 Guardia di scrittura `[NORMATIVO]`

- `authorized_write()` (threading.local `_write_auth`) è l'unico contesto in
  cui le mutazioni KG sono consentite.
- `is_write_authorized()` è la guardia; le violazioni sono registrate in
  `_guard_violations`.
- `EnhancedKnowledgeGraph` standalone applica la stessa guardia.
- I callers autorizzati noti: `api/routes/knowledge.py` (:341 submit_candidate,
  :516 guided_consolidation, :525 guided_obsolete), `api/routes/ontology.py`
  (ingest/remove node/edge), `core/semantic_learning_layer.py` (`_w_*`
  :182-249), `core/web_ingestion.py`, `core/file_knowledge_pipeline.py`,
  `core/knowledge_extraction.py` (:1428 submit_extracted_knowledge).

---

## 3. Authority Model `[NORMATIVO]`

### 3.1 Principio

Nessun modulo può introdurre una nuova authority senza una revisione
architetturale esplicita. Ogni modulo dichiara:

```text
OWNER
READ AUTHORITY
WRITE AUTHORITY
PERSISTENCE AUTHORITY
SEMANTIC ROLE
```

### 3.2 Matrice delle authority (registro reale)

| Modulo | read | write | conoscenza (KG) | persistenza |
|---|---|---|---|---|
| **KAE** (`knowledge_acquisition_engine.py`) | candidate, validation | sì | **SI — unico gateway** | no |
| **KnowledgeGraph** (`enhanced_knowledge_graph.py`, `graph_ingestion.py`) | sì | sì (solo dentro guard) | autorizzato dal KAE | no |
| **Validation** (`validation_pipeline.py`, `cognitive_validation_framework.py`) | candidate, evidence | esito validazione | **NO** | no |
| **Memory** (`evolutionary_memory.py`, `memory_maturation.py`, `cognitive_reactivation.py`, `memory_promotion_router.py`) | sì | stato mnestico | **NO** | no |
| **Persistence** (`persistence.py`) | stato intero | sì (unica autorità di scrittura su `state.json`) | — | **SI** |
| **Evolution** (`evolution_history.py`) | stato/lineage | ledger append-only | **NO** (nessuna autorizzazione KG) | no |
| **State Manager** (`state_manager.py`) | stato | snapshot/restore | no | delegato a Persistence |
| **API Routes** (`api/routes/__init__.py`) | stato | orchestrano | via KAE solamente | no |

### 3.3 Invarianti di authority (PHASE 4)

```text
INV-11  Single Cognitive Write Gateway: solo il KAE scrive conoscenza.
INV-12  Single Persistence Authority: solo core/persistence.py scrive state.json
        (dcf/ccsf/acos persistono sui propri *_state.json, separati).
INV-13  Semantic Separation: candidate/validation/knowledge/memory distinti.
INV-14  Evolution Lineage + state_version monotono.
INV-15  I background worker non bypassano le guardie.
INV-16  Nessun writer legacy in produzione (api/routes.py monolitico è morto).
```

### 3.4 Routing reale (verificato a runtime)

- `api/routes/__init__.py` — 35 router modulari + `legacy_router` da
  `api/_routes_legacy.py` (4622 righe) esposto con `include_in_schema=False`.
- `api/routes.py` (4591 righe) **non viene mai importato** (file morto
  shadowed dal pacchetto).
- `api/routes/_shared.py` — hub singleton con ~150 alias verso i moduli core
  (NON è una authority: è solo un aggregatore di riferimenti).

### 3.5 Autenticazione / autorizzazione HTTP

- Middleware in `main.py`: `is_auth_required` esenta solo `/health` e
  `/api/v1/stream/*`; poi API-key (`verify_api_key`) → JWT/cookie → 401.
- `ensure_admin_user()` allo startup.
- **384 route mutanti** (POST/PUT/DELETE/PATCH) richiedono auth.
- Rate limit: 60 mutazioni / 60s / utente autenticato (fallback IP).

---

## 4. Memory Boundary `[NORMATIVO]`

### 4.1 Il confine

```text
MEMORY → RETRIEVAL → COGNITIVE REACTIVATION → CANDIDATE
```

mai:

```text
MEMORY → KNOWLEDGE
```

F5 ha formalizzato il confine (INV-F5-01): la memoria cambia stato mnestico;
la conoscenza nasce solo nella catena canonica del KAE.

### 4.2 Architettura mnestica reale (tre livelli, non unificati)

| Livello | Modulo reale | Semantica |
|---|---|---|
| Dinamica | `EvolutionaryMemory.ephemeral`, CMC `_working_memory` | stato temporaneo/operativo (TTL) |
| Stato cognitivo | CMC `_semantic/_episodic/_concept_store`, `EvolutionaryMemory.consolidated` | rappresentazioni e stato mnestico (STRONG→WEAK→LATENT→INACTIVE) |
| Secondaria | `EpisodicMemory`, `EvolutionaryMemory.historical`, provenance/conflicts | persistenza, audit, provenance |

### 4.3 Lifecycle mnestico

Gradiente a 4 stati (esistente): `decay_step`, `reactivate`, `forget`
(eviction non-distruttiva solo INACTIVE non-validated), `consolidate`
(promozione flag-protetta dietro router).

Stati osservazionali F5:

```text
CREATED → ACTIVE → REINFORCED → STABLE → DECAYING → DORMANT → ARCHIVED
```

- `REINFORCED`: access_count ≥ 2 o reactivation_count > 0.
- `STABLE`: activation STRONG/WEAK e reactivation_count > 0 e access_count ≥ 5.
- `DORMANT`: activation LATENT/INACTIVE e latent_since ≥ 86400s.
- `ARCHIVED`: flag F5 non distruttivo (mai cancellazione, provenance preservata).

### 4.4 Router di autorizzazione

`memory_promotion_router` (flag OFF di default), `memory_consolidation_router`,
`evolutionary_memory_router`. La promozione memoria→conoscenza è **sempre**
sotto controllo esplicito e mai automatica.

### 4.5 Regole operative `[NORMATIVO]`

- `I-04 Memory ≠ Knowledge`, `I-12 Memory maturation ≠ Knowledge
  consolidation`, `I-13 Memory reactivation → Candidate`.
- Il miglioramento della memoria (Track D) non deve mai convertirla in una
  seconda knowledge engine.

---

## 5. Knowledge Boundary `[NORMATIVO]`

### 5.1 Definizione operativa

Esiste conoscenza **verificata** solo dopo la catena:

```text
Extraction → CandidateStore → ValidationPipeline → KAE → KG (verified)
```

`KnowledgeState` (`core/knowledge_state.py`) è read-only e NON usa
`access_count`, familiarità da memory, né `KnowledgeObject.consolidation`.

### 5.2 Invarianti `[NORMATIVO]`

```text
I-01  Candidate ≠ Knowledge
I-02  Validation ≠ Knowledge
I-03  Confidence ≠ Knowledge
I-05  Retrieval ≠ Knowledge
I-07  KG ≠ source of truth per l'intero stato cognitivo
```

### 5.3 Contratti di qualità (F1–F3)

- F1 `contradiction_classifier.py`: classi CONFIRM / CONTRADICT / EXTEND /
  CORRECT / OBSOLETE / UPDATE / IRRELEVANT.
- F2 `confidence_model.py`: formula + `CONFIDENCE_CONTRACT`; la confidence
  non è mai autorizzazione alla scrittura.
- F3 `consolidation_controller.py`: `GuidedConsolidation.decide`,
  `find_conflicting_edge`, `find_edge_for_candidate`, `CONSOLIDATION_CONTRACT`.

### 5.4 Distinzioni di confidence `[NORMATIVO]`

Le quattro confidence sono distinte e non devono collassare in un unico
numero:

```text
confidence of candidate
confidence of evidence
confidence of source
confidence of knowledge
```

### 5.5 Contraddizione e obsolescenza

- `_record_candidate_contradictions` usa F1 e **scarta `irrelevant`**.
- `guided_consolidation` applica obsolescenza `superseded` PRIMA della
  consolidazione, registra lineage `"supersedes"` e marca il candidato
  obsoleto. Tutto sotto `authorized_write()`.

---

## 6. Evolution Model `[NORMATIVO]`

### 6.1 Principio

```text
AEON(t) → AEON(t+1)  deve rimanere tracciabile (I-14)
```

### 6.2 Meccanica reale

- `evolution_history.py`: ledger **append-only**, `cognitive_version` SHA256
  deterministico, invarianti di continuity / idempotency / determinism,
  `_EMPTY_VERSION = "0"*16`.
- `persistence._state_version_counter` è un contatore journal **monotono e
  persistente** (`_seed_state_version`): viene seminato dall'ultimo
  `_meta.state_version` al load, quindi sopravvive al restart.
- `evolution_history.transitions` (max 5000) e
  `cognitive_evolution_observatory.traces`.

### 6.3 Separazione dei delti `[NORMATIVO]`

```text
Knowledge evolution  ≠  Memory evolution  ≠  Capability evolution  ≠  System evolution
```

### 6.4 API di evoluzione

`api/routes/evolution.py` e `api/routes/knowledge.py` (F4): `cognitive_version`,
`KnowledgeStateBuilder`, `current_state_version`, history, continuity, replay.
`verified=True` non viene mai impostato dalla sola auto-train (la confidence
non verifica mai).

---

## 7. Persistence Model `[NORMATIVO]`

### 7.1 Fatti di base (verificati)

| Parametro | Valore |
|---|---|
| `SAVE_PATH` | `backend/state.json` |
| `_STATE_SCHEMA_VERSION` | **2** |
| `_state_version_counter` | monotono, persistente, seed da `_meta.state_version` |
| `_ALL_MODULE_KEYS` | 80 chiavi top-level (verificato su `core/persistence.py:314`, R12 §34) |
| `_FORCE_SAVE_INTERVAL` | 30.0 s |
| Journal sidecar | `state.json.manifest.json` (`persistence_safety.record_write`) |
| Manifest baseline (storico) | `state.json.manifest` (108 write, v10) |

### 7.2 Strategia di salvataggio

`_save_incremental` esegue:

- full-save se nessun modulo è dirty;
- full-save se `_FORCE_SAVE_INTERVAL` è scaduto;
- full-save se `SAVE_PATH` mancante.

Scrive `_meta` con `schema_version`, `state_version`, `written_at`, e
registra l'entry nel journal `state.json.manifest.json` con `content_hash`,
`validated`, `activated`.

### 7.3 Moduli con persistenza esterna separata `[DESCRITTIVO]`

`dcf`, `ccsf`, `acos` persistono sui propri `*_state.json`, separati da
`state.json`. Non sono authority sullo state cognitivo principale.

### 7.4 Invariante `[NORMATIVO]`

```text
INV-12: solo core/persistence.py scrive state.json.
```

Qualsiasi nuovo writer dello stato deve passare una revisione architetturale
esplicita (§12 Development Rules).

---

## 8. Invariants (CONSTITUTIONAL LAYER) `[NORMATIVO]`

### 8.1 Invarianti fondamentali

```text
I-01  Candidate ≠ Knowledge
I-02  Validation ≠ Knowledge
I-03  Confidence ≠ Knowledge
I-04  Memory ≠ Knowledge
I-05  Retrieval ≠ Knowledge
I-06  KAE = unico gateway cognitivo di scrittura
I-07  KG ≠ source of truth per l'intero stato cognitivo
I-08  Provenance deve sopravvivere alla conoscenza
I-09  Lineage deve sopravvivere al restart
I-10  Evolution deve essere ricostruibile
I-11  Recovery failure ≠ empty state
I-12  Memory maturation ≠ Knowledge consolidation
I-13  Memory reactivation → Candidate (mai → Knowledge)
I-14  AEON(t) → AEON(t+1) tracciabile
I-15  AEON non è un LLM
```

### 8.2 Invarianti verificati da test

- PHASE 3: INV-01..10 — `tests/test_phase3_invariants.py` (14/14 PASS).
- PHASE 4: INV-11..16 (scrittura/persistenza/autorità) +
  `tests/test_phase4_invariants.py` (11/11 PASS).
- F1..F5: `test_f1_contradiction.py`, `test_f2_confidence_semantics.py`,
  `test_f3_consolidation_obsolescence.py`,
  `test_f4_evolution_state_transition.py`,
  `test_f5_memory_maturation.py`.

### 8.3 Evoluzione degli invarianti

Gli invarianti non devono essere "evoluti" da una feature ordinaria. Ogni
cambiamento richiede una **procedura costituzionale** esplicita.

---

## 9. Provenance Rules `[NORMATIVO]`

### 9.1 Obiettivo

AEON deve poter rispondere a ogni domanda:

```text
Da dove arriva questa conoscenza?
Quale candidato l'ha generata?
Quale validazione l'ha autorizzata?
Quale evidenza la supportava?
Quali trasformazioni ha subito?
In quale AEON(t) è entrata?
```

### 9.2 Catena di provenienza (target end-to-end)

```text
SOURCE → INFORMATION → COGNITIVE OBJECT → CANDIDATE → VALIDATION
→ KAE → KNOWLEDGE → KG → EVOLUTION
```

### 9.3 Meccanica reale

- Le mutazioni KG registrano `rules=[validated:id]` e `provenance[0]`.
- `core/document_provenance.py` — record di provenienza documentale
  (`max_records=5000`, attualmente 36 record).
- `core/cognitive_lineage.py` — lineage con `lineage_id`, `birth_type`,
  `active_snapshot_id`, `root_snapshot_id`, snapshots, nodes,
  `major_learning_events`, `identity_change_log`.
- `core/cognitive_transparency.py`, `core/knowledge_explanation.py`,
  `core/knowledge_retrieval_trace.py` — tracciabilità di retrieval.
- `api/routes/knowledge.py` — endpoint `lineage` e `provenance`.

### 9.4 Regola `[NORMATIVO]`

```text
I-08: La provenance deve sopravvivere alla conoscenza.
```

L'obsolescenza (`mark_obsolete`, `guided_obsolete`) non deve cancellare la
provenance: l'edge viene marcato obsoleto, non rimosso, e la cronologia resta
in `evolution_history` e `document_provenance`.

---

## 10. Lineage Rules `[NORMATIVO]`

### 10.1 Principio

```text
I-09: Il lineage deve sopravvivere al restart.
I-10: L'evoluzione deve essere ricostruibile.
```

### 10.2 Meccanica reale

- `cognitive_lineage.py` persiste nel `state.json` (top-level
  `cognitive_lineage`), quindi sopravvive al restart.
- `evolution_history.py` persiste i transitions nel `state.json`
  (`evolution_history.transitions`).
- `_meta.state_version` monotono in `state.json` è la base di confronto
  tra stati: `AEON(t)` vs `AEON(t+1)`.
- `state.json.manifest.json` (journal) permette di verificare che ogni
  write sia `validated` e `activated`.

### 10.3 Verifica di continuità

Gli endpoint F4 (`/evolution/state`, history, continuity, replay) verificano
la continuità della catena di versioni. La `cognitive_version` SHA256
deterministica rende il confronto riproducibile.

---

## 11. Recovery Rules `[NORMATIVO]`

### 11.1 Principio

```text
I-11: Recovery failure ≠ empty state.
```

Il recovery è **fail-closed**: se lo stato è corrotto e non recuperabile, il
sistema non parte con uno stato vuoto silenzioso.

### 11.2 Meccanica reale

- `persistence.recover_state()` + `persistence_safety.py`:
  - stato corrotto → rinominato `.bak.<ts>` e registrato in
    `state.json.recovery_artifacts.json` (kind `PHASE1_RECOVERY_ARTIFACT`);
  - `_find_latest_backup()` seleziona il backup valido;
  - `_register_artifact` protegge i file registrati dalla sovrascrittura.
- `StateOutcome.CORRUPTED` → restore → `StateOutcome.VALID`.

### 11.3 Lezioni dalle fasi passate

- **PHASE 1**: un backup con prefisso JSON valido + garbage fu scartato da
  `_find_latest_backup` (parse completo fallito) → fu scelto un backup
  vecchio → perdita silenziosa. Da quel momento: verifica hash, register
  artifacts, fail-closed.
- **PHASE 2.5**: un processo pre-PHASE-2 in stato sospeso (SIGSTOP) riscrisse
  `state.json` senza validazione. Da quel momento: runtime safety, journal,
  verifica scrittore (`writer: aeon-persist`), shutdown pulito.

### 11.4 Procedura di partenza milestone `[NORMATIVO]`

Prima di ogni milestone:

```text
1. Stop server (verifica nessun uvicorn su porta 8000).
2. Snapshot dello stato corrente (conservato come evidenza).
3. Restore baseline certificata da recovery/phase4/baseline/.
4. Verifica byte-exact: state.json = 28a4dc2eadffd6f0,
   manifest = 11de6092fdaa89e7, state_version 10.
5. Run test suite baseline.
6. Lavorare sulla milestone.
7. Verifica di non-degradazione + restore finale della baseline.
```

### 11.5 Immutabilità della baseline durante audit e verifiche `[NORMATIVO]`

Una baseline certificata è **immutabile** durante audit, audit-verification e milestone:

```text
1. Nessun runtime (uvicorn/next/worker/test) può avere come destinazione di
   persistenza (SAVE_PATH) il file della baseline certificata durante audit
   o verifiche.
2. Prima di dichiarare lo stato di partenza o il verdetto di un audit, è
   OBBLIGATORIO verificare assenza di runtime vivi:
   - `lsof -i :8000` e `lsof -i :3000` (backend e frontend)
   - `ps aux | grep -E "uvicorn|next dev"` (processi residui)
3. Se un runtime risulta vivo, il ciclo si ARRESTA: stop del processo,
   restore byte-exact della baseline, ripetizione della verifica.
4. Il verdetto "baseline PASS" è valido SOLO con server STOPPED e
   `shasum -a 256 backend/state.json backend/state.json.manifest` coincidente
   con i valori certificati (28a4dc2eadffd6f0 / 11de6092fdaa89e7).
5. Origine: finding AD-10 (Architecture Audit, 15 ago 2026) — un uvicorn vivo
   ha contaminato la baseline durante l'audit, invertendo il verdetto del report.
```

---

## 12. Development Rules `[NORMATIVO]`

### 12.1 Feature lifecycle obbligatorio

```text
PROPOSAL → ARCHITECTURE REVIEW → DESIGN → IMPLEMENTATION
→ UNIT TEST → INVARIANT TEST → INTEGRATION TEST → RUNTIME E2E
→ SNAPSHOT → RESTORE → AUDIT → REPORT → MERGE
```

Non saltare da `idea → codice`.

### 12.2 Classificazione obbligatoria

Ogni nuova funzionalità è classificata prima dell'implementazione:

```text
A — Cognitive capability        F — Observability
B — Knowledge capability        G — Infrastructure
C — Memory capability           H — API / UX
D — Evolution capability        I — Research / experimental
E — Source / acquisition
```

### 12.3 Livelli di test obbligatori

```text
Level 1 — Unit          funzione
Level 2 — Invariant     invarianti (I-01..I-15, INV-*)
Level 3 — Integration   catena end-to-end
Level 4 — Runtime       RUN → SAVE → STOP → RESTART → RECOVER
```

### 12.4 Definition of Done

```text
CODE ✓  TEST ✓  INVARIANTS ✓  RUNTIME ✓  PERSISTENCE ✓  RESTART ✓
SNAPSHOT ✓  RESTORE ✓  AUDIT ✓  DOCUMENTATION ✓
```

e obbligatoriamente:

```text
NO NEW AUTHORITY
NO BYPASS
NO DATA LOSS
NO SEMANTIC COLLISION
NO LLM REFRAMING
```

### 12.5 Regola di STOP `[NORMATIVO]`

La feature viene **STOPPATA** (non si procede con workaround) se viene
scoperto:

```text
CRITICAL ARCHITECTURAL GAP
NEW KNOWLEDGE WRITE PATH
MEMORY → KNOWLEDGE BYPASS
PERSISTENCE INTEGRITY FAILURE
LOSS OF PROVENANCE / LINEAGE
```

Si apre una remediation specifica separata.

---

## 13. Authority Registry (registro dei nuovi moduli)

Ogni nuovo modulo deve dichiarare la propria matrice (§3.1). Esempio di
registro da compilare per ogni feature:

| Modulo | read | write | conoscenza | persistenza | semantic role |
|---|---|---|---|---|---|
| `experimental/*` | locale | locale | NO | NO | NON può diventare authority semplicemente perché funziona |
| `research/*` | locale | locale | NO | NO | promozione solo via AUDIT → INVARIANT CERTIFICATION → ARCHITECTURE REVIEW → CORE |

Struttura dei sorgenti:

```text
core/           codice autorizzato (subject a constitution)
experimental/   ricerca non autorizzata ad authority
research/       ricerca sperimentale
```

Promozione a `core/` solo dopo: `EXPERIMENTAL → AUDIT → INVARIANT
CERTIFICATION → ARCHITECTURE REVIEW → CORE`.

---

## 14. LLM / AI Technology Policy `[NORMATIVO]`

- AEON non deve essere trasformato in una pipeline LLM.
- Un eventuale componente neurale/generativo, se mai studiato, è
  classificato per **funzione reale**: source/componente computazionale,
  mai identità cognitiva di AEON.
- `AI model ≠ AEON cognition`.
- La decisione di introdurre un tale componente richiede una **revisione
  architetturale separata** e non può avvenire dentro una feature ordinaria.
- Sorgente `llm_answer` mappata a reliability 0.5 con guard di
  self-reinforcement (F5 §M).

---

## 15. Priorità post-certification

```text
P0 — Architectural Constitution        ← questo documento
P1 — Provenance / Lineage
P2 — Cognitive Object / Information semantics
P3 — Evidence & Validation
P4 — Knowledge evolution
P5 — Memory quality
P6 — Source acquisition
P7 — Observability
P8 — Performance
P9 — API / UX
P10 — Research / experimental
```

Traiettoria milestone:

```text
ARCHITECTURE CONSTITUTION
→ COGNITIVE SEMANTICS
→ PROVENANCE / LINEAGE
→ EVIDENCE / VALIDATION
→ KNOWLEDGE EVOLUTION
→ MEMORY QUALITY
→ SOURCE ACQUISITION
→ OBSERVABILITY
→ PERFORMANCE / API
→ RESEARCH
```

---

## 16. Verifica finale del documento

Questo documento è stato redatto verificando i fatti sul codice e sui
report delle fasi certificate. F1–F5 non vengono riaperti; restano il
**foundation layer certificato**.

Qualsiasi discrepanza tra quanto qui dichiarato e il codice reale deve
essere registrata come **erratum costituzionale** e corretta con procedura
costituzionale, non con una feature.

---

## 17. Milestone M2 — COGNITIVE SEMANTICS (completata)

> Riferimento: `recovery/development/M2/` (01_AUDIT.md, 02_SEMANTIC_MODEL.md,
> 03_REPRESENTATION_MATRIX.md, 04_AUTHORITY_MATRIX.md, 05_GAP_ANALYSIS.md,
> 06_DESIGN.md, FINAL_REPORT.md).

### 17.1 Modello semantico canonico

La semantica dei concetti fondamentali è stata verificata contro il codice
reale e formalizzata in `recovery/development/M2/02_SEMANTIC_MODEL.md`.
Riepilogo:

```text
INFORMATION   ≠ KNOWLEDGE          (acquisizione ≠ consolidamento)
CANDIDATE     ≠ KNOWLEDGE          (proposta ≠ fatto consolidato)
EVIDENCE      ≠ CANDIDATE ≠ CONFIDENCE
VALIDATION    ≠ KNOWLEDGE          (autorizza via KAE, non scrive)
MEMORY        ≠ KNOWLEDGE          (F5; reactivation → candidate, mai → KG)
KNOWLEDGE STATE read-only          (KnowledgeStateBuilder non muta)
EVOLUTION STATE durevole           (ledger F4 persistito)
PROVENANCE / LINEAGE   durevoli    (sopravvivono al restart)
```

Il codice reale è l'autorità: nessuna delle distinzioni sopra è stata
modificata; la semantica è stata resa **esplicita e verificabile**.

### 17.2 Fix implementato (G1)

`core/evolution_history.py`: `StateTransitionLedger.record()` ora marca
`evolution_history` dirty tramite `_mark_dirty()` (pattern identico a
KAE/CMC): persiste ogni transizione F4 al save incrementale, non solo al
full-save 30s. Nessuna nuova authority; idempotenza conservata.

### 17.3 Authority aggiornata

La matrice completa delle transizioni (FROM → TO | AUTHORIZED | CONDITION)
è in `recovery/development/M2/04_AUTHORITY_MATRIX.md`. Nessun nuovo modulo
di scrittura è stato introdotto.

### 17.4 Stato di partenza dopo M2

Baseline certificata ripristinata e verificata dopo il ciclo M2:
state `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`, schema_version 2,
state_version 10, KG 13/10, candidates 44, memory 0/0. Server STOPPED.

## 18. Milestone M3 — PROVENANCE & LINEAGE (completata)

> Riferimento: `recovery/development/M3/` (01_AUDIT.md, 02_SEMANTIC_MODEL.md,
> 03_REPRESENTATION_MATRIX.md, 04_AUTHORITY_MATRIX.md, 05_GAP_ANALYSIS.md,
> 06_DESIGN.md, FINAL_REPORT.md).

### 18.1 Modello di tracciabilità epistemica

Per ogni conoscenza il sistema risponde alle 9 domande epistemiche:

```text
CHI l'ha originata?          → provenance.author (mai vuoto: "unknown")
DA QUALE informazione?       → provenance.source/url/excerpt + evidence
DA QUALE candidata?          → edge.rules tag `validated:<candidate_id>`
CON QUALE evidenza?          → edge.evidence + premises
CON QUALE validazione?       → rules `validated:<id>` (stato validated)
QUANDO consolidata?          → transizione F4 (affected_edge_ids)
QUANDO cambiata?             → transizioni F4 successive
QUANDO obsoleta?             → metadata obsoleted_at / superseded_by
qual è la sua storia?        → ledger.transitions_for_edge(edge_id)
```

### 18.2 Fix implementati (G1-G9, G12)

- **G1 multi-provenance**: `safe_add_edge` accetta una lista di Provenance;
  `_consolidate` propaga tutte le fonti (non solo `provenance[0]`).
- **G2 statement provenance**: `submit_statement` accetta evidence/author e
  costruisce provenance di fallback.
- **G3 registry wired**: `submit_extracted_knowledge` registra i concept nel
  `DocumentProvenanceRegistry` (guardato, non rompe l'acquisizione).
- **G4 author**: `build_provenance` accetta `author`, default `"unknown"`.
- **G5 KAE → lineage**: `_notify_lineage` registra un learning event
  knowledge-scoped dopo consolidamento/obsolescenza.
- **G6 refs JSON**: `_record_evolution` serializza `provenance_refs`/
  `lineage_refs` come dict risolvibili (via `_provenance_ref`).
- **G7/G8 API lineage**: `/knowledge/lineage` espone sources/evidence/rules/
  candidate_id + `history` (reverse `transitions_for_edge`).
- **G9 obsolescenza strutturata**: metadata `obsoleted_at`/`superseded_by`.
- **G12 no-bypass**: `GraphEdge.to_dict()` NON modificato; vista dedicata
  `_sources_dict`/`_candidate_id_from_rules` in `api/routes/knowledge.py`.

### 18.3 Authority aggiornata

Nessun nuovo modulo di scrittura: tutti i fix restano dentro gli scrittori
esistenti (KAE, GraphIngestion, DocumentProvenanceRegistry, ledger F4).
`fase518.PROTECTED_FILES_BASELINE` aggiornato per `knowledge_acquisition_engine.py`
(il KAE era un protected file; procedura F4).

### 18.4 Stato di partenza dopo M3

Baseline certificata ripristinata e verificata dopo il ciclo M3:
state `28a4dc2eadffd6f0`, state_version 10, KG 13/10, candidates 44.
Server STOPPED.

## 19. Milestone M4 — PERSISTENCE / DIRTY CONSOLIDATION (completata)

> Riferimento: `recovery/development/M4/` (00_DESIGN.md,
> baseline/M4_BASELINE_REPORT.md).
> Findings: AD-1 (contratto di persistenza), AD-2 (doppia sorgente dirty),
> AD-10 (baseline immutabile). Register: TD-002, TD-003.

### 19.1 Contratto di durevolezza

- RPO dichiarato ≤ 30 secondi: ogni mutazione autorizzata è durevole entro
  30s o al flush di shutdown.
- Persistenza fisica SOLO via `atomic_write` + `record_write` (full-save o
  shutdown flush); nessuna scrittura parziale.
- Shutdown bloccante: `lifespan` termina solo dopo `flush()` confermato.

### 19.2 Unica sorgente dirty (I-P1)

- `persistence._dirty_modules` è l'UNICA authority per lo sporco.
- `state_manager.persist()` delega a `mark_dirty("*")`; il counter
  `self._dirty` è rimosso.
- `_dirty_modules` viene svuotata SOLO dopo write riuscita; su failure il
  dirty resta per il retry (nessuna perdita silenziosa).
- `_full_state_cache` rimosso (dead code).

### 19.3 Authority aggiornata

Nessun nuovo modulo di scrittura. Fix interni a `persistence.py`,
`state_manager.py`, `main.py` (lifespan shutdown).
`fase518.PROTECTED_FILES_BASELINE` aggiornato per `backend/core/persistence.py`
(era un protected file; procedura F4): hash `d3d092809ba5cc83` →
`1a02deab55dc0a52`.

### 19.4 TD-001 risolto (isolamento test)

`tests/conftest.py` redirige `persistence.SAVE_PATH` a una dir temporanea a
livello di modulo (prima della collection), così la baseline certificata resta
immutabile durante l'intera suite. `test_benchmark.py` ha fixture autouse
dedicata. Verificato: baseline byte-exact dopo la full suite.

### 19.5 Verifica finale M4

- Full suite: **2700 passed**, 2 skipped, 2 xfailed, coverage 67.50% ≥ 60%.
- M4 suite: 12 test crash/flush + 3 E2E/recovery, tutti verdi.
- Audit delta: stato byte-identical alla baseline pre-M4 (solo codice).
- Nuova baseline M4 certificata: `recovery/development/M4/baseline/`
  (state `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`), senza sostituire
  il riferimento pre-M4.
- Server STOPPED (AD-10).

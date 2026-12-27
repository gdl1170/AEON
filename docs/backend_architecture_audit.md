# AEON — BACKEND ARCHITECTURE AUDIT & REDESIGN

**Metodo:** audit dell'implementazione reale del repository (`/Users/g_dl/AEON`). Nessuna
architettura teorica è stata presupposta. Ogni conclusione è marcata come:

- **FACT** — verificato nel codice / nel file di stato;
- **INFERENCE** — dedotto dal comportamento osservato;
- **ARCHITECTURAL GAP** — concetto necessario ma non implementato (o non collegato);
- **RECOMMENDATION** — proposta di redesign.

Vincolo rispettato: **AEON è trattato esclusivamente come sistema cognitivo artificiale
evolutivo composto da reti neurali, moduli computazionali e sistemi di memoria
cooperanti.** Nessun componente è stato descritto come LLM, RAG o chatbot. Le reti
neurali presenti (`backend/core/neural_*.py`, `models/neuron.py`) sono analizzate come
componenti funzionali, non come identità del sistema.

---

## A. REPOSITORY ARCHITECTURE MAP (mappa dell'implementazione attuale)

### A.1 Struttura di livello superiore

```
/Users/g_dl/AEON
├── backend/                  ← server FastAPI ATTIVO (stack principale, tracked)
│   ├── main.py               entrypoint FastAPI (rate-limit middleware, lifespan, router)
│   ├── api/routes/           ← 37 router modulari + _shared.py (contratto pubblico)
│   ├── api/routes.py         ← router monolitico legacy (191 KB, ~270 endpoint)
│   │                            SHADOWED dal package api/routes/ — NON montato (FACT)
│   ├── api/_routes_legacy.py ← duplicati legacy montati con include_in_schema=False
│   ├── core/                 ← ~200 moduli runtime (cognitive pipeline, memorie, neural)
│   ├── models/               ← dataclass/Pydantic (state, epistemic, neuron, lineage...)
│   ├── services/             ← interfacce + DI container (service_container.py)
│   ├── state.json            ← persistenza monolitica (61 chiavi, ~1.1 MB oggi)
│   ├── state_assets/         ← sidecar vocab + file-content (30 MB)
│   ├── data/                 ← acos_state, knowledge_gaps, users, language, telemetry
│   ├── observatory.db        ← SQLite DOCUMENTATO ma VUOTO e non collegato (FACT)
│   ├── rate_limit.db         ← SQLite attivo solo per rate-limit
│   └── tests/                ← 148 file di test (invarianti FASE 5.x inclusi)
├── aeon_core/                ← libreria cognitiva PARALLELA (181 file, NON tracked in git)
├── tests/                    ← suite parallela aeon_core (7 file, non in CI)
├── frontend/                 ← UI React
├── docs/                     ← documentazione tecnica (feature_flags, pipeline, migration...)
├── pyproject.toml            ← progetto aeon_core (editable)
├── Makefile, docker-compose*, nginx.conf, install/setup/run
└── *.md                      ← audit/documenti esistenti (AUDIT_REPORT, ARCHITECTURE, ...)
```

### A.2 Due stack paralleli (FACT)

| Dimensione | `backend/` | `aeon_core/` |
|---|---|---|
| Ruolo reale | server FastAPI attivo; runtime | libreria cognitiva (affective, drives, global_workspace, simulation, counterfactual, multi_memory, protocol 30 fasi) |
| Git | tracked | **0 file tracked** (`git ls-files aeon_core/` = 0) |
| Wiring col backend | — | solo 2 punti: `state_manager.py:691` `EthicalCore`; `file_import_integration.py:25` `ImportPipeline` (lazy import, try/except fallback) |
| Installazione | — | editable non pinato in `.venv`, assente da `requirements.txt` |
| Test | `backend/tests/` (148) | `/tests/` (7 file, ~142 test) NON in CI |
| Commenti audit esistenti | — | `AUDIT_REPORT.md:19,37,199`; `AUDIT_TECNICO_2026.md:40-52` |

**INFERENCE:** i due stack sono evoluzioni parallele dello stesso dominio (stesso commit
iniziale `d371416b`), non derivazione l'uno dall'altro. `aeon_core` è un riferimento
ricco ma sostanzialmente scollegato; `backend/core` è lo stack operativo.

**Architectural gap interno ad aeon_core:** doppie definizioni (`aeon_core/cognitive_object.py`
vs `aeon_core/models/cognitive_object.py`; `protocol_v2.py` vs `protocol/cognitive_protocol.py`;
`memory/memory_system.py` vs `models/memory.py`) — almeno due generazioni prototipali
sovrapposte (FACT).

### A.3 Componenti chiave del backend e loro responsabilità reale

| Componente | Posizione | Responsabilità reale (verificata) | Persistenza |
|---|---|---|---|
| `KnowledgeAcquisitionEngine` (KAE) | `core/knowledge_acquisition_engine.py:90` | unico gateway di scrittura autorizzato per KG + episodic + reasoning | `mark_dirty` su KG/candidates/episodic/reasoning |
| `EnhancedKnowledgeGraph` | `core/enhanced_knowledge_graph.py:153` | grafo condiviso con write-guard (`_check_write:204`, `_resolve_guard:180`) | dentro `state.json` (nodi/edge/facts) |
| `graph_ingestion` | `core/graph_ingestion.py` | `safe_add_node/edge/fact` — porte uniformi con Quality Contract + ConceptValidationLayer + RelationValidator | — |
| `CandidateKnowledgeStore` | `core/candidate_knowledge.py:198` | store candidati SPO con stato pending/validated/rejected/conflicting/obsolete; `_trim` evicta a 2000 | `state.json` |
| `ValidationPipeline` | `core/validation_pipeline.py:374` | 9 validatori (Schema, Semantic, Relation, Source, Duplicate, Consistency, Category, Procedure, ConfidenceAggregator); mai muta il candidato | — |
| `KnowledgeStateBuilder` | `core/knowledge_state.py:107` | build read-only di KnowledgeState da profile+candidate+KG; **nessun consumer (FACT)** | non persistito |
| `EvolutionaryMemory` | `core/evolutionary_memory.py` | store vettoriale KnowledgeItem (ephemeral/consolidated/stable/identity/historical) | `state.json` (solo full-save) |
| `MemoryOfChange` | `core/memory_of_change.py:34` | belief store con revisioni v1→v2, anti-auto-conferma (FACT richiede ≥2 sorgenti esterne) | via `cognitive_cycle.persist()` |
| `CognitiveMemoryController` (CMC) | `core/cognitive_memory_controller.py` | memoria parallela MemoryEntry con decay/forgetting/conflict | `state.json` (cmc) |
| `KGWriteRouter` | `core/kg_authority_router.py:93` | gate di autorità KG per scritture non-KAE; flag default OFF → legacy | audit/metrics opzionali |
| `state_manager.AEONState` | `core/state_manager.py:117` | istanzia 100+ componenti; persist/restore/reset | `state.json` |
| `persistence` | `core/persistence.py` | registry 70 moduli, estrazione incrementale, atomic replace, backup `.bak` | `state.json` |

---

## B. DOMAIN MODEL (modello degli oggetti cognitivi e relazioni)

### B.1 Concetti richiesti dall'audit vs realtà

| Concetto | Esiste? | Implementazione reale | Stato |
|---|---|---|---|
| **Source** | Sì, parziale | `Provenance.source/url/author/date/...` (`knowledge_facts.py:26`); `SourceInfo` (solo aeon_core); `SourceType` (aeon_core knowledge_models) | distribuito, 2 modelli disconnessi (`Provenance` vs `models/epistemic_models.ProvenanceSource`) |
| **Information** | **ARCHITECTURAL GAP** | non esiste un'entità "informazione grezza ricevuta"; il materiale grezzo vive in `episodic_memory` e nelle stringhe di `KnowledgeItem.content` | manca il confine Information≠Knowledge |
| **CognitiveObject** | **ARCHITECTURAL GAP nel backend** | 0 match di `CognitiveObject` in `backend/`; l'analogo `KnowledgeObject` (`knowledge_object.py:18`) ha semantica diversa (merge per title, version/evolution) | manca la rappresentazione `Information→CognitiveObject→Candidate` |
| **Candidate** | Sì | `CandidateKnowledge` + `CandidateKnowledgeStore` (SPO, provenance, confidence, fingerprint, lifecycle) | presente e collegato |
| **Validation** | Sì | `ValidationPipeline` (9 validatori) + `KnowledgeValidationEngine` (`knowledge_validation.py:12`, secondo motore OBSERVATION/CONTRADICTION/CONSOLIDATED) | **due motori di validazione paralleli e non unificati (FACT)** |
| **Knowledge** | Sì, frammentata | KG (GraphNode/GraphEdge), `KnowledgeObject`, `KnowledgeItem` (memoria), `models/state.KnowledgeNode` | 4+ rappresentazioni parallele (vedi B.2) |
| **Relation** | Sì | `RELATION_TAXONOMY` (`enhanced_knowledge_graph.py:24`), `RelationValidator` | presente, ben definita |
| **KnowledgeState** | Sì (builder) | `core/knowledge_state.py` read-only, **mai consumato**; `consolidation_write_allowed` gate presente | AUTHORITY non collegata al runtime |
| **Memory** | Sì (molteplici) | EvolutionaryMemory, CMC, Episodic, Reasoning, Procedural, SemanticMemorySystem (proiezione read-only), MemoryOfChange, AdaptationTracker | vedi C |
| **Provenance** | Sì, parziale | `Provenance` per fact/candidate; `DocumentProvenanceRegistry`; cappata a 50 fact/nodo in persistenza | parziale |
| **Evolution** | Sì, incompleto | `EvolutionaryMemory` (history), `cognitive_lineage` (SnapshotLineageEngine), `evolution_controller`, `MemoryOfChange` revisions | **lineage/evoluzione NON persistita (FACT)** |
| **Embedding** | Sì | `models/neuron`, `embedding_provider`, vettori su nodi/memorie | presente (non è knowledge) |
| **Confidence** | Sì | `ConfidenceModel`, `confidence` su candidate/nodo/fact/memoria | presente (≠ validation) |

### B.2 Rappresentazioni parallele dello stesso concetto (FACT)

| Concetto | Rappresentazioni esistenti | Convergenza |
|---|---|---|
| Nodo di conoscenza | `GraphNode` (KG), `KnowledgeObject` (store), `KnowledgeItem` (memoria), `KnowledgeNode` (models/state.py:367), `CognitiveObject` (solo aeon_core) | **5 forme, 3 persistite** |
| Stato di conoscenza | `KnowledgeState` (core), `KnowledgeLevel` (cognitive_state_model), `CognitiveState` (models/cognitive_state + models/neuron), `CognitiveKnowledgeState` (models/state.py:762) | 4 forme |
| Fact epistemico | `KIND_FACT/INFERENCE/HYPOTHESIS` (`knowledge_facts.py`), `EpistemicKind` (models/epistemic_models.py:9) | duplicazione enums |
| KnowledgeStatus | `models/state.KnowledgeStatus` (OBSERVATION/CONTRADICTION/HYPOTHESIS/CONSOLIDATED/OBSOLETE) vs `candidate_knowledge.VALID_STATES` (pending/validated/rejected/conflicting/obsolete) | 2 vocabolari di stato |
| Provenance | `Provenance` (core), `ProvenanceSource` (models) | 2 modelli |
| Lifecycle consolidazione | `consolidation_state()` (knowledge_levels.py:94), `KnowledgeStatus`, `CandidateKnowledge.state`, `state_from_consolidation()` | 4 scale sovrapposte |

**FACT supplementare:** `models/state.py` contiene classi duplicate nello stesso file
(`ConceptFormationState` :482/537, `Observation` :428/549, `Hypothesis` :439/560,
`RealityState` :453/617) e un `@dataclass` orfano :632.

---

## C. CURRENT PIPELINE (pipeline realmente implementata oggi)

### C.1 Percorso canonico (corretto) — FACT

```
Source (web/file/conversazione)
   │  web_ingestion.store_web_knowledge (core/web_ingestion.py:96)
   │  knowledge_extraction.extract_knowledge / submit_extracted_knowledge
   ▼
Information / statement
   │  KAE.submit_candidate / submit_statement (knowledge_acquisition_engine.py:235/349)
   ▼
CandidateKnowledgeStore  (stato pending; MAI nel KG)
   │  KAE.validate_candidate (:470) → ValidationPipeline.run
   ▼
ValidationResult (validated | rejected | conflicting | pending)
   │  KAE._consolidate (:576)  dentro authorized_write()
   ▼
safe_add_edge → EnhancedKnowledgeGraph  (rules=["validated:<id>"], provenance)
   │  KAE._record_inference → ReasoningMemory
   │  KAE._notify_knowledge_validated → event_bus + hook
   ▼
KnowledgeStateBuilder.build (solo lettura; nessun consumer)
```

**Guad reali verificati:**
- Write-guard sul KG: `EnhancedKnowledgeGraph._check_write` alza `PermissionError` fuori
  da `authorized_write()` (`enhanced_knowledge_graph.py:204-225`); guard di default =
  `is_write_authorized` della KAE.
- `authorized_write()` è un contesto thread-local (`knowledge_acquisition_engine.py:79-87`).
- KAE resta l'unico modulo con accesso ai 3 canali KG/episodic/reasoning
  (`cognitive_regions.py:105`).

### C.2 Percorsi secondari autorizzati ma SENZA Candidate→Validation (FACT)

`KAE.ingest_node / ingest_edge / ingest_fact` (`knowledge_acquisition_engine.py:739/770/809`)
scrivono nel KG dentro `authorized_write()` e dopo i quality gate di `graph_ingestion`
(Quality Contract + ConceptValidationLayer + RelationValidator), **ma non passano per
CandidateStore né per ValidationPipeline**. Sono usati da:

- `semantic_learning_layer.learn()` (`semantic_learning_layer.py:174,195,215`);
- `cognitive_learning_controller` (`cognitive_learning_controller.py:428,340`);
- `kacf_engine.build_ontology` (`kacf_engine.py:612`);
- `concept_learning_engine.py:521,559`;
- `file_import_integration.py:123-166` (`authorized_write()` + `safe_add_node/edge`).

**Classificazione:** percorsi di ingestione "verified-in-place". Non violano il
write-guard, ma bypassano la catena canonica Candidate→Validation. Per la regola
dell'audit §9 (validation obbligatoria) sono **bypass parziali**.

### C.3 Percorsi bypass ATTIVI per default (legacy flags OFF) — FACT

Tutti i gate della catena verificata sono **feature-flag con default OFF**:

| Flag | Gate | Default | Effetto legacy attivo |
|---|---|---|---|
| `KNOWLEDGE_PIPELINE_MEMORY_ENABLED` | `cognitive_memory_router` | OFF | `confidence>0.6 → consolidated` (legacy) |
| `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED` | `memory_promotion_router` | OFF | promozione a consolidata per soglia |
| `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED` | `file_knowledge_router` | OFF | chunk file → memoria consolidata `verified=True` |
| `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED` | `conversation_knowledge_router` | OFF | conversazione → memoria consolidata |
| `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED` | `kg_authority_router` | OFF | scritture KG non-KAE forwarding legacy |

**Punti di creazione di "conoscenza" senza validation (FACT):**
1. `EvolutionaryMemory.consolidate/advanced_consolidation/store_experience`
   (`evolutionary_memory.py:242-288,523-547`): soglie di confidence pongono `item.verified = True`
   senza catena validata.
2. `POST /evolution/auto-train` (`api/routes/evolution.py:287-295`): imposta
   `item.verified = True` su ogni item memoria con confidence>0.6.
3. `POST /user/teach` (`state.py:883-907`): `KnowledgeItem` diretto in memoria.
4. `POST /files/upload` chunk (`web_files.py:126-143`): legacy `verified=True` → consolidated.
5. `POST /conversation/consolidate` (`conversation_learning.py:336-371`).
6. `POST /kacf/*` `_store_to_memory` (`kacf_engine.py:806-825`).

---

## D. TARGET PIPELINE (pipeline desiderata)

```
LAYER 1  SOURCES        web / file / API / conversazione / input utente / sensor
LAYER 2  ACQUISITION    acquisizione → normalizzazione → informazione (nuova entità InformationEntity)
LAYER 3  COGNITIVE OBJ  CognitiveObject (concetto/fact/relazione) con provenance + stato
LAYER 4  CANDIDATE      CandidateKnowledgeStore (pending, conflitti, dedup, fingerprint)
LAYER 5  VALIDATION     ValidationPipeline (UNICO motore; il secondo KnowledgeValidationEngine unificato)
LAYER 6  ACQUISITION    KAE — unico gateway: _consolidate dentro authorized_write()
LAYER 7  KNOWLEDGE GRAPH EnhancedKnowledgeGraph con write-guard (solo KAE + verificati)
LAYER 8  KNOWLEDGE STATE KnowledgeStateBuilder → autorità PERSISTITA e consumata dai router
LAYER 9  MEMORY         Dynamic (candidati, episodica) / Cognitive (KG, reasoning) / Secondary (eventi, audit)
LAYER 10 EVOLUTION      AEON(t)→AEON(t+1): lineage, snapshot, revisioni, delta (persistiti)
```

Regola di confine: nessun componente esterno al percorso KAE può scrivere KG o creare
KnowledgeState. Le scritture `ingest_*` delle pipeline secondarie devono o passare per
Candidate→Validation oppure essere classificate esplicitamente come "verified ingestion"
con provenance completa e persistita.

---

## E. INCONSISTENCY MATRIX (classificazione dei problemi)

Legenda severità: **CRITICAL** (viola principio o consente bypass) · **HIGH** (incoerenza
di dominio/stato forte) · **MEDIUM** (accoppiamento/duplicazione/ambiguità) · **LOW**.

| ID | Sev | Location | Comportamento attuale | Expected | Perché è sbagliato | Principio violato | Fix raccomandato | Impatto migrazione |
|---|---|---|---|---|---|---|---|---|
| **I-01** | **CRITICAL** | `state.json` (13 ago) vs `state.json.bak.1786541308` (12 ago) | KG: 1352→**0** nodi, 1306→0 edge; candidates 2000→0; consolidated 817→0 | continuità AEON(t)→AEON(t+1) | perdita quasi totale della conoscenza consolidata; backup più grande corrotto (434 KB garbage in coda, `_find_latest_backup` lo salterebbe) | Invariant 10 (storia ricostruibile) | freeze scritture, audit di `reset()`/`load_state()`, recovery guidata, test di non-regressione sulla persistenza | critico immediato |
| **I-02** | **CRITICAL** | `api/routes/*`, `main.py` | 0 endpoint con auth enforcement; token emessi ma mai verificati sulle rotte che scrivono KG | rotte di scrittura knowledge autenticate | chiunque può scrivere KG/creare candidate/memorizzare | Invariant 7/9 (nessun bypass, KG non autorizzato) | guard su rotte di scrittura (auth middleware + per-scope) | alto |
| **I-03** | **CRITICAL** | `evolutionary_memory.py:242-288,523-547`; `api/routes/evolution.py:287-295`; `state.py:883`; `web_files.py:126-143`; `conversation_learning.py:336` | memoria → consolidated/`verified=True` per soglia confidence, senza Candidate→Validation (gate default OFF) | memoria ≠ conoscenza; consolidata solo via catena validata | la memoria diventa knowledge senza validazione | Invariant 2 (Memory≠Knowledge), Invariant 4 | invertire default dei flag, passare per candidate/validation, o marcare `knowledge_state` come non-consolidata | medio (flag invertibile) |
| **I-04** | **CRITICAL** | `api/routes/ontology.py:183-217`; `knowledge.py:282`; `learning.py:41-70`; `kacf.py:61-202`; `file_import_integration.py:123-166` | KG scritto via `ingest_*`/`safe_add_*` senza Candidate→Validation (pur con quality gate e write-guard) | ogni scrittura KG dalla pipeline cognitiva | bypass parziale della validation canonica | Invariant 9 (KG non accetta scritture non autorizzate), §9 validation obbligatoria | canalizzare via submit_candidate→validate_candidate oppure dichiarare "verified ingestion" con provenance e audit obbligatori | medio |
| **I-05** | **CRITICAL** | `persistence.py` registry (70 chiavi) | 9 moduli registrati MAI serializzati: `cognitive_lineage`, `cognitive_bootstrap`, `cognitive_capability`, `concept_space`, `language_state`, `internal_representation`, `multilingual_mapper`, `semantic_language_engine`, `language_acquisition` | snapshot/lineage/evoluzione persistiti | la storia evolutiva (lineage) e lo stato cognitivo non sopravvivono al riavvio | Invariant 10 (evoluzione tracciabile), Invariant 8 | estrazione e restore per i 9 moduli; test roundtrip | medio |
| **I-06** | **HIGH** | `core/domain_knowledge.py:257-271` | profilo dominio = consolidated + **ephemeral** memory | profilo basato su conoscenza verificata | memoria non validata presentata come conoscenza di dominio | Invariant 2 | separare ephemeral (familiarità) da verified | medio |
| **I-07** | **HIGH** | `knowledge_sufficiency_engine.py:115` | `has_knowledge = len(memory_results) >= MIN_ITEMS_TO_ANSWER(1)` | sufficienza basata su conoscenza verificata | un singolo item di memoria consente la risposta | Invariant 2 | usare KG verified/candidates validated | medio |
| **I-08** | **HIGH** | `cognitive_router.py:818-833,2648` + `knowledge_fusion.py:85-99` | in modalità NO_KNOWLEDGE gli item memoria diventano frammenti di risposta | risposta da conoscenza o esplicito "non so" | memoria non validata entra nel testo di risposta | Invariant 2 | annotare e filtrare sorgenti memoria non verificate nella risposta | medio |
| **I-09** | **HIGH** | 5 gate `*_router` FASE 5.x | intera catena verificata è codice latente (default OFF) | autorità pipeline attiva | l'architettura invariante esiste ma non opera | Invariant 7 | rollout graduale per dominio + shadow mode | alto |
| **I-10** | **HIGH** | `observatory.db` (docs PLATFORM_ANALYSIS.md:885, architettura-aeon.md:577) | db documentato, 0 righe, 0 riferimenti; osservabilità in `state.json`/memoria | storico metriche persistito | divario documentazione/implementazione | — | scegliere sqlite o JSON e rendere coerente | medio |
| **I-11** | **HIGH** | `knowledge_facts.py` vs `models/epistemic_models.py`; `knowledge_validation.py` vs `validation_pipeline.py`; `models/state.py` | 2 motori di validazione, 2 modelli provenance, 2 vocabolari di stato, classi duplicate in models/state.py | modello unico | ambiguità di dominio, drift | Invariant coerenza dominio | unificare o deprecare uno dei due motori; dedupe models/state.py | alto |
| **I-12** | **HIGH** | `aeon_core/` (181 file untracked) + `tests/` | stack parallelo, wired solo su ethics+import, non pinato, non in CI | un solo stack cognitivo | doppio mondo con drift, rischio dipendenza implicita | Invariant coerenza | decidere il destino (adottare come reference o deprecare) | alto |
| **I-13** | **MEDIUM** | `persistence.py:1109` | provenance per fact cappata a 50 fact/nodo; `candidate_knowledge._trim` evicts a 2000; `kg.add_edge` evicts 2000 edge a >10000 | nessuna perdita silenziosa | perdita di provenance/storia senza audit | Invariant 8/10 | archiviare i troncati (audit log), o rendere i limiti espliciti | medio |
| **I-14** | **MEDIUM** | `evolutionary_memory` | nessun `mark_dirty` → solo full-save ogni 30s; finestra di perdita fino a 30s | persistenza incrementale | crash = perdita di memoria recente | Invariant 10 | mark_dirty sui mutazioni | basso |
| **I-15** | **MEDIUM** | `api/routes.py` (191 KB, 270 endpoint) shadowed + `api/_routes_legacy.py` | codice morto montato ma nascosto (duplicati raggiungibili) | un solo contratto API | superficie d'attacco e drift | — | rimuovere/migrare e poi eliminare legacy | medio |
| **I-16** | **MEDIUM** | `core/cognitive_state_model.py`, `models/cognitive_state.py`, `models/neuron.py` | 3 classi CognitiveState con semantica diversa | un solo stato cognitivo | ambiguità | — | rinomina/aliasing | basso |
| **I-17** | **MEDIUM** | `main.py:25-37` | rate-limit in-process `defaultdict` per worker (60 req/min/IP) | rate-limit distribuito | incoerente con `rate_limit.db` esistente | — | ~~usare il store sqlite~~ **SUPERSEDED — decisione M6 (TD-005): deployment single-worker documentato; budget process-local per design; `RateLimitStore` resta prototipo non wired (vedi M9 audit).** | basso |
| **I-18** | **LOW** | naming | `"llm_answer"` in `SOURCE_RELIABILITY` (`candidate_knowledge.py:40`), commenti IT/EN misti, `.DS_Store` committato | terminologia coerente | — | — | renaming progressivo | trascurabile |

---

## F. ARCHITECTURE INVARIANTS (invarianti che il backend deve rispettare)

| # | Invariante | Stato attuale |
|---|---|---|
| 1 | Information ≠ Knowledge | **GAP**: nessuna entità Information separata (I-… B.1) |
| 2 | Memory ≠ Knowledge | **VIOLATO** attivamente (I-03, I-06, I-07, I-08) |
| 3 | Embedding ≠ Knowledge | **FACT rispettato**: vettori non sono promossi automaticamente |
| 4 | Confidence ≠ Validation | **VIOLATO** in modalità legacy (soglie confidence promuovono) |
| 5 | Document ≠ Knowledge | **VIOLATO** in legacy upload (chunk→consolidated verified) |
| 6 | Persistence ≠ Consolidation | **VIOLATO** parzialmente (memoria consolidata persiste senza validazione) |
| 7 | Nessun componente esterno crea KnowledgeState bypassando la pipeline | **GAP**: KnowledgeState è authority non collegata; nessun consumer la crea |
| 8 | Ogni Knowledge consolidata possiede provenance verificabile | **PARZIALE**: provenance esistente ma cappata e non universale |
| 9 | Il KG non accetta scritture non autorizzate | **FACT**: write-guard reale; **ma** `ingest_*` delle pipeline secondarie bypassano la validation canonica |
| 10 | L'evoluzione mantiene una storia ricostruibile | **VIOLATO**: lineage non persistita (I-05), perdita knowledge (I-01) |
| 11 | Una rete neurale è componente funzionale, non identità del sistema | **FACT rispettato**: reti neurali sono sottomoduli (`models/neuron`, `core/neural_*`) |

---

## G. TARGET ARCHITECTURE (architettura backend proposta)

Mapping layer → componenti reali (o **NUOVO** per gap):

```
LAYER 1  SOURCES / ACQUISITION
         web_ingestion, file pipeline (web_files, file_knowledge_*), conversation_learning,
         KAE.submit_candidate/submit_statement, episodic recording
LAYER 2  INFORMATION PROCESSING
         knowledge_extraction, relation_validator, quality_contract, concept_validation_layer
         [NUOVO] InformationEntity (id, raw, source_ref, acquired_at, status) come confine
LAYER 3  COGNITIVE OBJECTS
         [NUOVO nel backend] CognitiveObject distinto da Knowledge: KnowledgeObject attuale
         ri-semantizzato, provenance + lifecycle + stato (non modificato dopo acquisizione)
LAYER 4  CANDIDATE KNOWLEDGE
         CandidateKnowledgeStore (dedup/fingerprint/merge/conflitti) — esistente
LAYER 5  VALIDATION
         ValidationPipeline (unico) — deprecare/assorbire KnowledgeValidationEngine
LAYER 6  KNOWLEDGE ACQUISITION
         KAE (unico gateway) + authorized_write + KGWriteRouter ON — esistente, attivare
LAYER 7  KNOWLEDGE GRAPH
         EnhancedKnowledgeGraph + graph_ingestion — esistente
LAYER 8  KNOWLEDGE STATE
         KnowledgeStateBuilder → PERSISTITO come authority; consumer: router risposta,
         sufficiency, domain_knowledge — [NUOVO wiring]
LAYER 9  MEMORY
         Dynamic: CandidateStore, EpisodicMemory, ReasoningMemory, CMC working
         Cognitive: EnhancedKnowledgeGraph, EvolutionaryMemory(consolidated SOLO verified)
         Secondary: event bus, audit, provenance, lineage — esistente/da persistere
LAYER 10 EVOLUTION
         cognitive_lineage (persistere), MemoryOfChange revisions, evolution_controller,
         observatory — esistente/da persistere
```

Regole: (1) KG scrivibile solo da KAE dentro `authorized_write()`; (2) le pipeline
secondarie passano per Candidate→Validation oppure sono "verified ingestion" con
provenance e audit; (3) la memoria non verrà mai presentata come knowledge senza
etichetta di stato.

---

## H. DATA MODEL CHANGES (modifiche necessarie al modello dati)

1. **Persistenza KnowledgeState**: aggiungere modulo `knowledge_state` al registry di
   `persistence.py` con estrazione/restore; collegare il builder al runtime.
2. **Persistenza lineage/evoluzione**: estrazione + restore per `cognitive_lineage`,
   `cognitive_bootstrap`, `cognitive_capability` (e decidere per gli altri 6 moduli orfani).
3. **Confine Information/CognitiveObject**: nuovi tipi (o riuso di `KnowledgeObject`) con
   `acquired_at`, `state`, `provenance_ref` — nessun override del passato.
4. **Provenance non distruttiva**: rimuovere i cap di troncamento silenzioso
   (50 fact/nodo, 2000 candidates, 2000 edge) spostando i troncati in un audit store.
5. **Unificazione KnowledgeItem.state**: un solo vocabolario di stato (pending/validated/
   rejected/conflicting/obsolete) per candidate, memoria consolidata e KG verified.
6. **Modello di dominio**: dedupe di `models/state.py`; risolvere le 4+ rappresentazioni
   del "nodo di conoscenza" in un modello canonico (GraphNode come source of truth,
   KnowledgeObject come proiezione).
7. **Rollback/recovery**: `recover_state()` deve gestire file con garbage in coda e
   registrare l'esito in un audit log; snapshot versionati.

Schema attuale → problemi → target → strategia (vedi §20 audit):
- **Current**: 1×`state.json` monolitico + sidecar; niente migration; sqlite solo rate-limit.
- **Problems**: perdita dati (I-01), 9 moduli non serializzati (I-05), cap distruttivi (I-13).
- **Target**: introduzione progressiva di store dedicati (knowledge_state, lineage) senza
  rompere il formato esistente; keep state.json come storage operativo con estrazione
  per i nuovi moduli.
- **Migration strategy**: additive-only; ogni nuovo modulo in `_ALL_MODULE_KEYS` con
  extractor/restore e test roundtrip; nessuna migrazione di massa in un colpo.

---

## I. API BOUNDARY CHANGES (modifiche necessarie alle API)

1. **Auth obbligatoria** sulle rotte di scrittura: `/knowledge/*`, `/knowledge-graph/*`,
   `/learning/*`, `/kacf/*`, `/memory/*`, `/user/teach`, `/conversation/consolidate`,
   `/evolution/auto-train`, `/files/upload*`, `/ontology/*`.
2. **`POST /knowledge-graph/node`, `/edge`** (ontology.py:183/203): rimuovere o forzare la
   catena Candidate→Validation; oppure renderli read-only e spostare la scrittura su
   `/knowledge/candidates`.
3. **`POST /knowledge/learn`, `/learning/promote`, `/kacf/consolidate`**: canalizzare via
   submit_candidate/validate_candidate oppure restituire `block_reason` quando la catena
   non è completa (KGWriteRouter in modalità KNOWLEDGE).
4. **`POST /user/teach`** → creare candidate (non KnowledgeItem diretto).
5. **`POST /files/upload` chunk** → pipeline canonica di default (`UPLOAD_ENABLED` ON).
6. **Rimozione legacy**: smantellare `api/routes.py` (shadowed) e `_routes_legacy.py`
   dopo la migrazione; rendere unico il contratto.
7. **Endpoint osservabilità**: `POST /memory/epistemic/store` non deve poter marcarsi
   VALIDATED senza catena.

Endpoint semanticamente pericolosi identificati (FACT): `/knowledge-graph/node`,
`/knowledge-graph/edge`, `/knowledge/learn`, `/learning/process`, `/learning/promote`,
`/kacf/acquire*`, `/kacf/consolidate`, `/kacf/cycle`, `/user/teach`, `/files/upload*`,
`/conversation/consolidate`, `/evolution/auto-train`, `/evolution/self-train`,
`/memory/store`, `/memory/epistemic/store`.

---

## J. MIGRATION PLAN (sequenza ordinata, determinata dai problemi reali)

```
PHASE 0  — Repository Audit                     [QUESTO DOCUMENTO]
PHASE 1  — Knowledge Loss Recovery (I-01)       1. freeze scritture; 2. recovery dal .bak
                                                  valido con check di integrità; 3. root cause
                                                  del reset; 4. test roundtrip persistenza
PHASE 2  — Persistence Completeness (I-05)      estrazione+restore per 9 moduli orfani;
                                                  persistenza KnowledgeState (H.1)
PHASE 3  — Domain Model Alignment (I-11, H.6)   dedupe models/state.py; vocabolario unico
                                                  di stato; deprecare KnowledgeValidationEngine
PHASE 4  — Memory Separation (I-03, I-06..08)   invertire flag FASE 5.x per dominio (shadow);
                                                  memoria non verificata non entra in risposta
PHASE 5  — Candidate/Validation Pipeline (I-04) canalizzare ingest_* secondarie via
                                                  submit_candidate→validate_candidate
PHASE 6  — Knowledge State (G L8)               collegare KnowledgeStateBuilder al runtime;
                                                  single authority consumata dai router
PHASE 7  — Provenance & Evolution (I-13, H.4)   audit store non distruttivo; lineage persistita
PHASE 8  — API Boundary Hardening (I-02, §I)    auth sulle rotte di scrittura; rimozione
                                                  endpoint pericolosi
PHASE 9  — Observability (I-10)                 decidere sqlite vs JSON per observatory
PHASE 10 — Legacy Removal (I-15)                smantellare api/routes.py + _routes_legacy;
                                                  decisione aeon_core (adottare/deprecare)
```

---

## K. TEST STRATEGY (test necessari per garantire gli invarianti)

**Test esistenti che già coprono invarianti (FACT, passano):**
- `test_write_invariant.py` — guard KG deny fuori `authorized_write()`
- `test_validation_required_for_new_knowledge.py` — validation prima di scrittura KG
- `test_memory_not_equal_consolidation.py` — memoria ≠ KnowledgeState
- `test_no_false_consolidation.py` — nessuna consolidazione senza validazione
- `test_candidate_flow.py`, `test_knowledge_state_builder.py`, `test_core_layers_invariants.py`
- `test_fase53_*`, `test_fase54_*` … `test_fase518_*` — catena di rollout pipeline

**Gap da colmare:**
1. **Recovery**: test su `recover_state()` con file corrotto (garbage in coda).
2. **Persistence completeness**: test roundtrip per i 9 moduli orfani (I-05).
3. **API bypass**: test che `/user/teach`, `/files/upload` legacy, `/knowledge/learn`,
   `/knowledge-graph/node` producano candidate (non knowledge diretta).
4. **Memory in risposta**: test che item memoria non-verified non entrino nel testo di
   risposta (I-08).
5. **Sufficiency**: test che `MIN_ITEMS_TO_ANSWER` conti solo conoscenza verificata (I-07).
6. **Evoluzione**: test che AEON(t)→AEON(t+1) sia tracciabile via lineage persistita.
7. **KnowledgeState authority**: test che nessun consumer possa creare KnowledgeState
   bypassando la pipeline.

**Osservazione su tooling**: i test richiedono `python -m pytest` dalla dir backend
(conftest importa `core`); il target di coverage 60% non è raggiunto (25%) — il gap di
coverage coincide con i moduli non persisti/legacy.

---

## L. RISK ASSESSMENT (rischi tecnici della migrazione)

| Rischio | Prob. | Impatto | Mitigazione |
|---|---|---|---|
| **Perdita conoscenza** durante recovery di I-01 | alta | critico | copia forense dei .bak; recovery in read-only; test roundtrip; root-cause del reset prima di qualsiasi scrittura |
| **Flag flip** (legacy→knowledge) rompe comportamento risposta | media | alto | rollout per dominio, shadow mode, metriche di regressione (`test_fase56-59`) |
| **Migrazione modello dati** su state.json condiviso | media | alto | additive-only; ogni modulo nuovo con extractor/restore e test; no migrazione di massa |
| **Dual stack aeon_core** non deciso → drift | alta | medio | decisione esplicita; se adottato, pin e CI; altrimenti deprecazione dichiarata |
| **Auth aggiunta** rompe client frontend | media | medio | fasi: token opzionale → obbligatorio; aggiornare frontend in parallelo |
| **Persistenza KnowledgeState** cambia letture dei router | media | medio | proiezione read-only prima, autorità dopo |
| **Recovery errato** di backup corrotto | media | alto | `_find_latest_backup` deve validare (non solo `json.load`) e registrare l'esito |

---

## Note di metodo

- Tutte le affermazioni sono verificabili con i riferimenti `file:line` nel testo.
- Le evidenze di stato (I-01, I-05) sono state lette direttamente da `backend/state.json`
  e `backend/state.json.bak.1786541308`.
- La suite di invarianti citata in K è stata eseguita (22 passed, 1 skipped, 1 xfailed).
- Nessuna riga di codice è stata modificata: questo documento è l'output richiesto
  (A–L) prima di qualsiasi refactoring.

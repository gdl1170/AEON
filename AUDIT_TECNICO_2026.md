# Audit Tecnico Completo — AEON Core

Data: 2026-08-04 · Modalità: **solo analisi** (nessuna modifica al codice, nessuna feature, nessuna ottimizzazione)
Scope: `backend/core` (214 moduli), `backend/api` (40), `backend/models` (17), `backend/services` (4), `aeon_core` (171), `frontend` (153), `data/`, `state.json`.

> Sommario esecutivo: l'architettura è **molto solida come design** (write-gateway unico, validazione multi-stadio, persistence atomica incrementale, SSE bounded, OPSSCAM assegnata) ma soffre di **3 vulnerabilità strutturali**: (1) blob JSON di stato da 71 MB che accumula embeddings e file grezzi, riscritto integralmente a ogni full-save; (2) pipeline di acquisizione conoscenza a **copertura quasi nulla** (KG=44 nodi / 0 relazioni nonostante 15 MB ingeriti); (3) doppio stack coesistente `backend/core` + `aeon_core` con sola importazione parziale.

---

## 1. Riepilogo delle fasi

| Fase | Oggetto | Stato | Esito |
|------|---------|-------|-------|
| 1 | Mapping strutturale | ✅ | Top-level, conteggi file, sizing state, identità aeon_core |
| 2 | Inventory 16 layer | ✅ | 214 moduli mappati su 16 layer |
| 3 | Dependency graph | ✅ | Hub: get_state/DI, _shared, event_bus; no circolarità critica |
| 4 | Flusso cognitivo | ✅ | CognitiveRouter → pipeline multi-fase cmv |
| 5 | Memoria | ✅ | state.json 71 MB; embeddings+file nel blob |
| 6 | Acquisizione conoscenza | ✅ | KAE write-gateway; dedup/validation; copertura ~0 |
| 7 | Performance | ✅ | SSE bounded; full-save 71 MB bloccante ogni 30s |
| 8 | Matrice | ✅ | Vedi sotto |
| 9 | Qualità | ✅ | Suite 1465 pass/1 skip; tsc 5 benign; jest 22 |
| 10 | Report finale + piano | ✅ | Questo documento |

---

## 2. Fase 1 — Struttura

```
/Users/g_dl/AEON
├── backend/              FastAPI moderno
│   ├── core/             214 moduli .py (hub di stato)
│   ├── api/              40 moduli (routes.py, _routes_legacy.py 4613 righe, routes/ 37 router, _shared.py 146 export)
│   ├── models/           17
│   ├── services/         4
│   ├── tests/            85
│   ├── main.py           chain auth→rate_limit→cache→timing
│   ├── state.json        71 MB + 3 backup (25M / 1.4M / 36M)
│   └── observatory.db    32K (evolution_events, event_subscriptions, snapshots, cei_history, sqlite_sequence)
├── aeon_core/            171 moduli — PACKAGE VIVO (non legacy)
├── frontend/             153 file (excl node_modules) — tab neural/3D/replay
├── data/                 aeml/ + dcf/
├── tests/                test aeon_core (top-level)
└── doc progettazione     16 file .md (API.md, ARCHITECTURE.md, AUDIT_REPORT.md…)
```

**Rapporto `aeon_core`/`backend/core`** (find non scontato):
- `aeon_core` è installato come package editabile e **importato in 2 punti reali**:
  - `backend/core/state_manager.py:689` → `from aeon_core.ethics.ethical_core import EthicalCore` (lazy, per impulso etico)
  - `backend/core/file_import_integration.py:25-34` → `import_engine` (concept_extractor, CognitiveEvent)
- Offre un'intera second assembly (models/protocol/neural/processes/runtime/ethics/executive).
- → **Architettura a 2 package coesistenti**, con l'intero `aeon_core.…(executive, runtime, processes, neural)` che resta sostanzialmente inutilizzato dal runtime moderno.

---

## 3. Fase 2 — Inventory 16 layer (mappatura sintetica)

| # | Layer | Moduli rappresentativi (core/) | Note |
|---|-------|-------------------------------|------|
| 1 | Perception | perception, web_scanner, file_parser, web_ingestion, graph_ingestion | ingresso multi-canale |
| 2 | Language | language_acquisition_engine, language_evolution_engine, language_generator, grammar_engine, internal_language, semantic_language_engine, neural_lm | ricco |
| 3 | Attention | attention_mechanism, global_workspace, neural_scheduler, neural_specialization | |
| 4 | Memory | episodic_memory, semantic_memory, reasoning_memory, procedural_memory, evolutionary_memory, local_memory, memory_of_change, memory_tiers (adaptive) | |
| 5 | Knowledge Graph | knowledge_graph, enhanced_knowledge_graph, ontology_engine, semantic_graph, knowledge_object_store | **quasi vuoto a runtime** |
| 6 | Reasoning | reasoning_engine, reasoning_module, cognitive_problem_solver, abstract_reasoning_layer, dilemma_resolver | |
| 7 | Simulation | simulation_engine, simulation_module, counterfactuali | |
| 8 | Decision | decision_engine, goal_generator, goal_manager, executive_decision_engine, autonomy_module | |
| 9 | Validation | knowledge_validation, truth_engine, confidence_model, relation_validator, domain_answer_validator, quality_gate, reality_alignment | robusto |
| 10 | Learning | learning_engine, concept_learning_engine, concept_formation_engine, meta_learning_engine, feedback_learner, language_learning | ricco |
| 11 | MetaCognition | meta_cognition, meta_cognitive_monitor, meta_network, reflection_module, reflection_engine | |
| 12 | Identity | identity_module, narrative_identity, social_cognition, identity_evolution_engine | |
| 13 | Evolution | evolution_controller, cognitive_lineage, neural_plasticity, self_organization_engine, stability_engine, maturity_engine, coherence_engine, competence_engine | |
| 14 | Ethics | ethical_nudge, ethical_router, ethics_review_board, truth_engine, dilemma_resolver + EthicalCore (aeon_core) | presenza dedicata |
| 15 | Orchestration | state_manager (singleton DI), cognitive_orchestrator_v2, cognitive_router, cognitive_response_engine, interaction_orchestrator, event_bus | hub |
| 16 | API/Frontend | api/routes/* (37 router, 661 path), _shared.py, frontend neural/3D/replay | |

Volume: `backend/core` 214 moduli; `adaptive/` 12 (auto_config, engine, load_manager, memory_tiers, scheduler…) — supervisione prestazioni/adattamento (AWS-style).

---

## 4. Fase 3 — Dependency graph

- **Hub centrali**:
  - `state_manager.get_state()` → DI/singleton (usato da tests + web_ingestion; `_init_service_layer:823`; `get_state():1575`). **SPOF**: un modulo inietta lo stesso singleton a tutto il sistema; errori di init all'avvio si propagano ovunque (P1).
  - `api/routes/_shared.py` → 146 component condivisi montati sui router (**SPOF di superficie API**).
  - `event_bus.py` → publish/subscribe globale + bridge neural observatory (3 importer diretti; indiretto molto più ampio).
- **Registrazione router**: `_routes_legacy.py` (4613 righe) registrato **prima** degli altri e **oscura** i path duplicati (es. `/observatory/event`, `/ask`, `/memory`, `/evolution`, `/network`, `/state`). È un **shadowing strutturale**: guasti/maintenance in quel file impattano endpoint che non gli apparterrebbero (P1, già oggetto di fix /observatory/event lo scorso turno).
- **Circolarità**: nessuna circolarità di import critica rilevata; importer lazy usati nei punti a rischio (aeon_core, state_manager dentro web_ingestion) riducono coupling a init.
- **Double-stack**: `aeon_core`(ethics/import) innestato al volo dentro `backend/core` → dipendenza nascosta da package esterno per funzioni di sicurezza (ethics) (P2, vedi Top10).

---

## 5. Fase 5 — Memoria (criticità principale)

| Stato persistito | Dim (JSON) | Contenuto |
|---|---|---|
| `cognitive_engine` | **40.6 MB** | vocab 5000 embeddings × 384d + evoluzione |
| `file_parser` | **15.5 MB** | contenuto raw file + chunks (17 file, max 3.98 MB) |
| `evolutionary_memory` | **10.2 MB** | consolidated=1000, ephemeral=50 |
| `web_scanner` | 3.4 MB | 50 scan (articles/provenance) |
| resto | < 1 MB ciascuno | — |

**TOTALE = 71 MB in un singolo file JSON.**

Flusso di save (`persistence.py`):
- Incrementale per-modulo (JSON cache di modulo) — **buono**.
- **Full save** forzato ogni `_FORCE_SAVE_INTERVAL=30s` (o a primo scatto). Il full save **riscrive tutto il blob 71 MB atomicamente** (`tmp` + fsync + `os.replace`) **sincrono** sull'event loop. → **P0** di I/O/CPU sotto carico.
- Backup rotation presente (`os.rename` → .bak, cleanup old) — **buona**.

**Giudizio**: embeddings (40 MB) e contenuti file (15 MB) **non appartengono a un JSON di stato**; andrebbero in store separati (DB/filestore/vettoriale) lasciando in state solo riferimenti + advisory state. Dimensione non collegata alla conoscenza effettiva (vedi Fase 6).

---

## 6. Fase 6 — Acquisizione conoscenza (KAE)

- `KnowledgeAcquisitionEngine` (924 righe) = **write-gateway unico**:
  - `authorized_write()` context + `set_write_guard(is_write_authorized)` sul KG.
  - Soglie: `VALIDATION_THRESHOLD=0.55`, `QUALITY_GATE=0.35`, `MAX_CONFLICTS=1`.
  - Reject noise (stopword UI/menu), split triple via `RelationValidator.known_predicates`, fallback `has_statement`.
  - Dedup/merge via `find_equivalent` sul candidate_store.
  - Confidence via `ConfidenceModel.compute(source, independent_sources, extraction_confidence…)`.
- **Design: solido.** È il percorso corretto di scrittura protetta.

**Ma a runtime la pipeline non sta alimentando il KG:**
- `knowledge_graph` = **44 nodi, 0 edge**; `ontology` = **0/0**; `reasoning_memory` = **0**; `candidate_knowledge` = **0**.
- Nonostante **15.5 MB di file parser + 3.4 MB di web scan** → potenziale acquisito non consolidato. Copertura acquisizione **pressoché nulla**.
- → Divario investimento→output: 214 moduli costruiscono il rigore; il collo è l'**alimentazione** (imperative, scarse sorgenti indipendenti per superare il threshold 0.55/1 addetto alla VALIDATION e MAX_CONFLICTS).

---

## 7. Fase 7 — Performance

- **SSE**: code bollate e non bloccanti — activity `maxsize=64`, metrics `256` — `QueueFull` → **drop** (no OOM, ma perdita dati sotto carico: P3 accettato, documentato).
- **Middleware chain**: auth → rate_limit → response_cache (guard StreamingResponse) → timing. Ordinamento coerente.
- **EventBus**: publish/subscribe globale con bridge verso neural observatory (attivazione regioni), non bloccante.
- **Blocco principale**: full-save 71 MB sincrono ogni 30s (Fase 5) + serializzazione JSON di embeddings/file.
- **Legacy shadow**: `/observatory/event` gestito da `_routes_legacy.py` e mirrorato (fix turno scorso) — doppio percorso di evento osservato.

---

## 8. Fase 8 — Matrice layer × requisiti

Legenda: ✅ solido · ⚠️ ok/addirittura rischio · 🔴 critico

| Layer | Estensione | Rigore | Impatto/perf | Integrazione | Stato |
|---|---|---|---|---|---|
| Perception | ✅ | ✅ | ⚠️ file 15MB in state | ✅ | ⚠️ |
| Language | ✅ | ✅ | ⚠️ embeddings 40MB | ✅ | ⚠️ |
| Attention | ✅ | ⚠️ | ✅ | ⚠️ | ✅ |
| Memory | ✅ | ✅ | 🔴 71MB blob | ⚠️ | 🔴 |
| Knowledge Graph | ⚠️ | ✅ | ✅ | 🔴 copertura ~0 | 🔴 |
| Reasoning | ✅ | ✅ | ✅ | ✅ | ✅ |
| Simulation | ✅ | ✅ | ✅ | ⚠️ | ✅ |
| Decision | ✅ | ✅ | ✅ | ✅ | ✅ |
| Validation | ✅ | ✅ | ✅ | ✅ | ✅ |
| Learning | ✅ | ✅ | ⚠️ meta volumi | ✅ | ✅ |
| MetaCognition | ✅ | ✅ | ✅ | ⚠️ | ✅ |
| Identity | ✅ | ✅ | ✅ | ✅ | ✅ |
| Evolution | ✅ | ✅ | ✅ | ⚠️ | ✅ |
| Ethics | ✅ | ✅ | ✅ | ⚠️ dip da aeon_core | ⚠️ |
| Orchestration | ✅ | ✅ | 🔴 full-save sync | ✅ | 🔴 |
| API/Frontend | ✅ | ✅ | ⚠️ legacy shadow | ⚠️ | ⚠️ |

**Aree critiche**: Memoria (persistenza 71MB), Knowledge Graph (copertura), Orchestration (save bloccante), API (legacy shadow).

---

## 9. Fase 9 — Qualità del repository

- **Backend suite**: ✅ **1468 passed / 1 skipped** (pytest); 1 failure ordine-dipendente pre-esistente (`test_knowledge_explanation_routing.py::test_query_then_import_then_query_not_poisoned`) — vedi §12.
- **Frontend**: tsc → **5 errori benigni pre-esistenti** in `components/AeonInterface.tsx` (317,325,333,341,349); jest **22 passed / 5 suite**.
- **Observability**: `neural_observatory` (COGNITIVE_REGIONS=10, _MODULE_REGION/_TYPE_REGION, EventBus bridge), `neural_metrics` (Activation/Memory/Reasoning), endpoint activity/stats/modules/stream + metrics → copertura di telemetria **buona**.
- **Dimensione tecnica**: 857+ file di codice; 214 moduli core; documentazione abbondante (16 md).

---

## 10. Fase 10 — Report finale

### Punteggi per dimensione (0–10)

| Dimensione | Punteggio | Commento |
|---|---|---|
| Coerenza architetturale | **8.5** | 16-layer ben delineati, orchestrazione chiara |
| Robustezza (write-gateway, validation) | **8.5** | KAE & chain middleware solidi |
| Persistenza/performance | **4.0** | full-save 71MB bloccante; embeddings/file nel JSON |
| Copertura conoscenza (output reale) | **3.0** | KG/ontologia/reasoning quasi vuoti |
| Manutenibilità (shadow legacy, doppio stack) | **6.0** | `_routes_legacy` 4613 righe oscurante; aeon_core parzialmente innestato |
| Osservabilità/tests | **9.0** | 1465 test, telemetria neural completa |
| **Media pesata** | **≈ 6.5 / 10** | architettura forte, output/gestione dati deboli |

### Top 10 rischi (per priorità)

1. **P0 — state.json 71MB**: embeddings + file grezzi nel blob; full-save sincrono ogni 30s → I/O bloccante (Fase 5/7). → **Risolto**: sidecar + save asincrono (§12).
2. **P1 — Copertura acquisizione ~0**: 15MB ingeriti → 0 candidate/KG-edge/relation (Fase 6). Collo nella convalida/peso indipendente, non nella conoscenza. → **Risolta lato estrazione** (§12); resta il confidence-gate web del KAE come limite residuo.
3. **P1 — `_routes_legacy.py` (4613 righe) oscura path moderni**: shadowing strutturale di endpoint; rischio manutenzione/regressione silente (Fase 3).
4. **P1 — SPOF orchestratore**: `get_state()` singleton DI: errore d'init propagato a tutto il sistema; nessun fallback/availability per layer (Fase 3).
5. **P2 — Doppio stack `aeon_core`+`backend/core`**: `EthicalCore`/`import_engine` importati lazy; resto dell'assembly (executive/runtime/processes/neural) inutilizzato → duplicazione concettuale e debt (Fase 1/3).
6. **P2 — Embedding vocab cache ricomputato/persistito nel JSON**: 40MB ri-serializzati a ogni full save; nessuna separazione dato caldo/freddo (Fase 5/7).
7. **P2 — File content inline**: `file_parser` persiste contenuto raw + chunks nel JSON di stato; la validità va riferita a store esterno (Fase 5).
8. **P3 — SSE drop-on-full**: perdita telemetria sotto carico (code 64/256), accettabile ma da strumentare (Fase 7).
9. **P3 — `aeon_core` come dipendenza di sicurezza implicita**: ethics via import esterno non-pinato esplicitamente(in virtualenv editable) — tracciabilità supply-chain (Fase 1/3).
10. **P3 — Dual-path `/observatory/event` (legacy + mirror)**: doppio writing; rischio divergenza eventi se il mirror va in deriva (Fase 3/7).

### Piano P0–P3 (progettuale, NON applicato in questo audit)

**P0 — Separazione stato ↔ dati pesanti**
- Estrarre embeddings (`cognitive_engine`) e contenuti file (`file_parser`) dal JSON verso store o archivi separati (vettoriale/filestore/db); in `state.json` conservare solo chiavi + riferimenti + advisory state.
- Render il save **asincrono/off-load** (worker/thread + WAL) mantenendo l'atomicità (`tmp`+fsync+`replace`) già corretta.
- Obiettivo stato "snello" (< 5 MB) e full-save non bloccante.

**P1 — Ricollegare la pipeline di alimentazione**
- Audit dei call-site di `submit_candidate`/`submit_statement` (web_scanner, file_pipeline, graph_ingestion, conversation_learning): verificare il percorso che oggi non produce candidate.
- Rendere il rigore esistente (threshold 0.55, MAX_CONFLICTS, dedup) operativo: più sorgenti indipendenti, cross-verifica, riporto di "pending" invece di scarto silente.

**P1 — De-shadowing API legacy**
- Migrare i path ospitati da `_routes_legacy.py` nella gerarchia `api/routes/`, disattivando il registro legacy (check di collisione path auto per prevenire regressioni silenti).

**P1 — Tolleranza orchestratore**
- Init modulare con per-module health e start degradato per layer non essenziali; disponibilità per-scope invece del singolo singleton.

**P2 — Consolidare il doppio stack**
- Decidere un'unica casa: o promuovere completamente `aeon_core` (ethics/import) come dipendenza first-class documentata, o portare terreni viventi dentro `backend/core` e ritirare l'assemblaggio inutilizzato.

**P3 — Operatività telemetria**
- Strumentare i drop on-full; aggiungere contatori; una soglia per la divergenza del mirror `/observatory/event`; pin della dipendenza `aeon_core`.

---

## 11. Non verificabile (documentato)

- Comportamento preciso di codici mantenuti sotto `_save_lock` con salvataggi concorrenti sotto load reale (i double-writer non simulati).
- Metriche runtime reali dell'event-loop sotto carico (full-save 71MB misurabile solo con run uvicorn live, non via httpx ASGITransport per gli stream SSE infiniti).
- Eventuali thread di background non esposti in header/init (es. scheduler `adaptive/`) in esecuzione effettiva.

*Audit solo-analisi: nessun file di produzione modificato; solo letture + verifica test esistenti.*

---

## 12. Esito post-audit — Criticità 2 (pipeline acquisizione)

**Fix applicati** in `backend/core/knowledge_extraction.py` (helper di estrazione, non orchestratore — nel perimetro consentito):

1. **`clean_web_content` per-riga** (root cause): la normalizzazione pre-loop collassava le righe in un'unica stringa → una riga URL/copyright scartava l'**intero documento** → 0 paragrafi → 0 relazioni → 0 candidate. Ora si filtrano le righe fisiche singolarmente.
2. **Predicati inglesi** in `_VERB_PREDICATES`: uses/has/contains/produces/requires/enables/improves/causes/depends_on/supports/part_of/associated_with/is_a (+ copula EN), mappati su predicati canonici del `RelationValidator`.
3. **Fallback `_tighten_label` in `record()`**: le triple SPO non erano mai registrate se gli estremi non matchavano concetti/entità noti (che su prosa reale sono sparsi) → relazioni sempre 0. Ora il capture grezzo viene normalizzato/compattato e usato come estremo; i guard di noise/lunghezza restano.
4. **Regex soggetto-verbo rilassata** (non-is_a): ammette sostantivi non-capitalizzati tra soggetto e verbo (es. "The CISSP exam requires…").

**Verifica end-to-end (in-memory, senza toccare state.json)**:
- Estrazione su prosa reale: **4-5 relazioni** per documento (prima 0).
- `submit_extracted_knowledge` → **candidate fluiscono** (5/doc) con dedup e corroborazione multi-fonte funzionanti.
- Con sorgente `document` (reliability 0.9) + 3 fonti indipendenti: candidate **validate** → **KG: 8 nodi, 4 edge** (es. `CISSP exam -requires- five years of experience`, `Python -uses- classes`). Prima: 0 nodi/0 edge.

**Limite residuo (non toccabile per vincolo — KAE off-limits)**: il confidence-gate di validazione è **irraggiungibile per ingestione web**. Con `source_reliability("web")=0.5`, `extraction_confidence=0.65`, `independent_sources_factor(1)=0.65` → confidenza **0.33 < soglia 0.55**. Per superarla servirebbe e≥0.95 **e** 4+ fonti indipendenti: irrealistico per ingestione web mono-doc. Raccomandazione P2 (decisione di design KAE): alzare l'extraction-confidence delle sole relazioni che superano il `RelationValidator`, o rivedere reliability web/soglia; oppure tenere i pending come "in attesa di corroborazione" invece del rigetto chiuso.

**Flaky pre-esistente documentato**: `test_query_then_import_then_query_not_poisoned` fallisce solo in suite completa — la query risolve il nodo-garbage **"La"** (person, conf 0.9, `web:IT:ilsole24ore.com`) presente in `state.json`, creato dal vecchio pipeline rumoroso (sintomo stesso della criticità 2). Il test non importa `knowledge_extraction` → non correlato ai fix; il nodo va rimosso da `state.json` (pulizia dati produzione) per riportare la suite a verde. → **Fatto**: rimossi via `KAE.remove_node` i nodi-garbage `La`/`Borse`/`Giunta`/`Mondiale` (con `state.json.cleanup.bak`), suite **1469 passed / 1 skipped**.

---

## 13. Esito post-audit — P0 persistenza (bench)

**Bench misurato** (`state.json.pre_sidecar.bak` vs stato attuale):

| Metrica | Pre-sidecar (71MB) | Post-sidecar (ora) |
|---|---|---|
| `state.json` | **73.5 MB** | **14.6 MB** (−79%) |
| Full-save `json.dump` | **1.41 s sincrono** (bloccante, ogni 30s) | async worker non bloccante |
| `persist()+flush()` | — | 1.27 s (off-load, I/O fuori dall'event-loop) |
| `restore()` | — | 0.65 s |
| embeddings | inline nel blob (40MB ri-serializzati) | `state_assets/vocab_<sig>.json` (38MB, scritto solo se cambia la key-set) |
| contenuti file | inline (15MB) | `state_assets/files/<hash>.json` (dedup per hash) |
| backward-compat | — | dict inline ancora caricati |

**Risultato**: save non più bloccante, `state.json` snello (~1/5 dell'originale), asset pesanti scritti solo al cambiamento. L'obiettivo "< 5 MB" non è ancora raggiunto (14.6 MB restano: stato cognitivo + memoria + metadati web).

**Nota P3**: in `state_assets/` sono presenti **due** `vocab_*.json` da 38MB (sigle diverse) — il sidecar non garbage-collecta gli asset orfani dopo un cambio di signature; aggiungere una pulizia degli asset non referenziati.

## 14. Quality Contract Layer (QCL) — validazione semantica all'ingresso

**Obiettivo**: bloccare alla fonte concetti rumorosi (es. `La`, `Live`, `Programma`, `Class`, `App`) e relazioni/statement estratti da menu/breadcrumb/HTML, tramite un unico chokepoint di validazione ACCEPT/REJECT/PENDING con `ReasonCode` strutturato, senza aggiungere nuovi layer cognitivi né alterare i formati dati.

### Implementazione

| Elemento | Dettaglio |
|---|---|
| `core/quality_contract.py` | `Outcome`/`ReasonCode` (15 codici), `QualityDecision` frozen dataclass, dataclass `ConceptCandidate`/`RelationCandidate`/`ProcedureCandidate`/`StatementCandidate`, `QualityContractLayer` (gate iniettati lazy fail-open, `_screened_label` con `use_cvl=False` per procedure, `record_decision` ring buffer thread-safe), `_FailOpenQualityContractLayer` proxy, singleton `get_quality_contract_layer()` (su errore → fail-open) |
| Hook E1/E2 | `KAE.submit_candidate`/`submit_statement` dopo `_reject_noise`, prima di `time.time()` |
| Hook E5 (chokepoint) | `graph_ingestion.safe_add_node`/`safe_add_edge`, anteposti a CVL/`RelationValidator` (E3/E4 `ingest_node`/`ingest_edge` transitano dal chokepoint) |
| Hook E6 (restore) | `persistence.load_state` (KG restore): i nodi REJECT sono saltati insieme agli edge che li riferiscono; il KG in-memory resta pulito indipendentemente da `state.json` |
| Fix root-cause CVL | articoli IT/EN + pronomi personali aggiunti a `_NOISE_TOKENS`; regola uppercase subordinata allo stopword check (`if low in self.stopwords: return 0.1`) |
| Fix root-cause onorifici | `EntityExtractor` guard `low_name in _LEAD_ARTICLES or low_name in _STOPWORDS` (blocca "La" come persona dopo onorifico) |

### Comportamento

- REJECT → `None` (fail-open sui gate non disponibili); `concept_allowed`/`relation_allowed` mappano REJECT→False, PENDING/ACCEPT→True.
- Riuso di `is_noise_label`, CVL e `RelationValidator` — nessun layer cognitivo aggiuntivo.
- Procedure: `use_cvl=False` (la CVL dava falsi negativi su nomi procedura come "Installazione" score 0.555).

### Verifiche

- `tests/test_quality_contract.py` (30+ test) + `tests/test_concept_validation_layer.py`: **39 passed**.
- E2E: `safe_add_node` rifiuta `La/Live/Programma/Class/App`→None; `safe_add_edge` rifiuta soggetto noise, accetta `(Roma, has, Italia)`; `submit_candidate`/`submit_statement` rifiutano noise e accettano prose.
- Onorifici: `"il prof. La Rosa"`→nessuna entità; `"professore Rossi"`→`Rossi/persona`.

### Fix flaky storico (`test_query_then_import_then_query_not_poisoned`)

Causa: il path di **restore** in `persistence.load_state` chiamava `knowledge_graph.add_node` direttamente, bypassando il QCL → i nodi rumorosi presenti in `state.json` rientravano nel KG in-memory a ogni avvio. Con l'hook E6 (gate sul restore) il KG in-memory resta pulito anche se il file su disco è ancora sporco; inoltre il `reset()` dello state manager non ricostruiva il KG (lo preservava), perpetuando lo stato sporco tra moduli.

**Esito**: full suite **1500 passed / 1 skipped** in due run consecutivi (stabile).

**Nota residua (P2/P3)**: il save asincrono di `state.json` (`state_manager.persist` → thread daemon) può scrivere un snapshot stantio concorrente alla pulizia del file; è un artefatto di persistenza pre-esistente, ora innocuo per il KG in-memory grazie all'hook E6.
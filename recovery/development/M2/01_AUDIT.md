# M2 — 01_AUDIT.md

## AUDIT DEL CODICE REALE — CONCETTI COGNITIVI

> STEP 1-2 del Master Prompt M2. Solo lettura; nessun file modificato.
> Baseline verificata: state `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`,
> schema_version=2, state_version=10, server STOPPED.

---

## A. Informazioni generali

Ogni concetto è stato cercato nel repository (backend + aeon_core) e mappato
a: file, classe/dataclass/enum, writer, reader, persistenza, API, test.
Lo status usa: CANONICAL / PARTIAL / DUPLICATED / LEGACY / DEAD / MISSING /
AMBIGUOUS.

---

## B. Matrice CONCEPT → REPRESENTATION

### B1. INFORMATION

| Campo | Valore |
|---|---|
| Status | **PARTIAL** |
| Rappresentazioni reali | `ExtractedConcept/Entity/Relation/ExtractionResult` (`core/knowledge_extraction.py:591-645`), `ScanResult` (`core/web_scanner.py`), `EpisodicEvent` (`core/episodic_memory.py:36`), `Observation` (`models/state.py:428`), `ConversationTurn/Session` (`core/conversation_learning.py`), `DocumentProvenance` (`core/document_provenance.py`), `file_parser` |
| Owner | acquisizione (web_ingestion, file_knowledge_pipeline, perception, episodic_memory, conversation_learning) |
| Read path | `extract_knowledge()` (`knowledge_extraction.py:1308`) |
| Write path | `submit_extracted_knowledge()` (`:1428`) → candidati; `episodic_memory.record`; `experience_engine.record_experience` |
| Persistenza | chiavi `web_scanner`, `file_parser`, `episodic_memory`, `conversation_learning`, `document_provenance` |
| API | `POST /knowledge/learn`, `GET /cognitive/experiences`, `POST /experience/record` |
| Test | `test_perception_lifecycle.py`, `test_candidate_flow.py` |

**Osservazione**: NON esiste una classe unica `Information`. L'informazione
è rappresentata da più strutture di acquisizione. La semantica
`INFORMATION ≠ KNOWLEDGE` è rispettata: nulla di acquisito consolida
direttamente conoscenza.

### B2. COGNITIVE OBJECT

| Campo | Valore |
|---|---|
| Status | **DUPLICATED / AMBIGUOUS** |
| Rappresentazioni reali | `GraphNode` (KG, `enhanced_knowledge_graph.py:60`), `GraphEdge` (`:123`), `CognitiveObject` (`aeon_core/cognitive_object.py:49`, variante 1), `CognitiveObject` (`aeon_core/models/cognitive_object.py:72`, variante 2 INCOMPATIBILE: ObjectType/RelationType diversi), `KnowledgeObject` (`core/knowledge_object.py:18`), `KnowledgeNode` (`models/state.py:367`), `KnowledgeFact` (`core/knowledge_facts.py`), `InternalSymbol` (`core/internal_representation.py:12`) |
| Owner | KAE per KG; knowledge_object_store per KnowledgeObject; ARL per relazioni |
| Write path | `KAE._consolidate()` (`:738`), `knowledge_object_store.add_or_integrate()` |
| Persistenza | `knowledge_graph`, `knowledge_object_store`, `cmc`, `lil`, `internal_representation` |
| API | `GET /knowledge/objects`, `GET /knowledge/domain/{domain}`, `POST /knowledge/compose` |
| Test | `test_knowledge_object.py`, `test_knowledge_object_gate.py`, `test_abstract_reasoning_layer.py` |

**Osservazione**: esistono **6+ rappresentazioni** con semantica sovrapposta.
Le due varianti `CognitiveObject` in `aeon_core/` sono INCOMPATIBILI tra
loro. `knowledge_object_store` è vuoto su disco (0 oggetti). `KnowledgeNode`
(in `models/state.py`) e `GraphNode` (KG) sono distinti ma semanticamente
affini. Gap da formalizzare (non eliminare senza piano di migrazione).

### B3. CANDIDATE / CANDIDATE KNOWLEDGE

| Campo | Valore |
|---|---|
| Status | **CANONICAL** |
| Classe | `CandidateKnowledge` (`core/candidate_knowledge.py:80`) |
| Campi | `subject, predicate, object, id(uuid hex12), source, extraction_confidence, evidence:List[str], context, state, state_reason, confidence, source_reliability, independent_sources, created_at, updated_at, provenance:List[Provenance], validated_at, fingerprint, access_count, last_seen, source_hits, contradictions:List[Dict] (F1), validation_history:List[Dict] (in-memory, NON persistito)` |
| Stati | `STATE_PENDING / VALIDATED / REJECTED / CONFLICTING / OBSOLETE` |
| Store | `CandidateKnowledgeStore` (`:205`) con `add/merge/get/update_state/mark_obsolete/record_contradiction/...`, `max_size=2000` |
| Writer | `KAE.submit_candidate()` (`knowledge_acquisition_engine.py:310`), `submit_extracted_knowledge()`, ARL |
| Reader | `KAE.validate_candidate()` (`:544`), `candidate_semantics()`, `confidence_contract()` |
| Persistenza | chiave `candidate_knowledge` → `{max_size, candidates}` |
| API | `GET/POST /knowledge/candidates`, `POST/GET /knowledge/candidates/{id}/validate`, `/semantics`, `/contradictions`, `/confidence-contract`, `/acquisition` |
| Test | `test_candidate_flow.py`, `test_candidate_revalidation_safe.py`, `test_validation_required_for_new_knowledge.py` |

**Osservazione**: il Candidate è la rappresentazione più completa e
formale. `CANDIDATE ≠ KNOWLEDGE` è strutturale.

### B4. EVIDENCE

| Campo | Valore |
|---|---|
| Status | **PARTIAL** |
| Rappresentazioni | `EvidenceItem` (`models/state.py:12`), `EvidenceNode/Edge/Graph` (`core/cognitive/evidence_graph.py:35-62`), `EvidenceRelevanceRankingLayer` (`core/evidence_ranking.py:181`), `SynthesizedEvidence` (`core/evidence_synthesizer.py`), `TruthValue.evidence:List[str]` (`models/state.py:263`), `ShadowEvidenceRecord` (`core/fase58.py`), `CandidateKnowledge.evidence:List[str]` |
| Writer | KAE F1 contradictions, `KnowledgeValidationEngine`, `TruthValue.update`, `EvidenceGraphBuilder`, fase58 shadow |
| Read path | `EvidenceRelevanceRankingLayer`, `EvidenceSynthesizer`, `CognitiveRouter` |
| Persistenza | evidence serializzata dentro candidate/TruthValue; evidence graph **NON ha chiave propria** in state.json |
| API | `POST /validate`, `POST /truth/evidence`, `POST /hypothesis/evidence`, `EvidenceItemOut` |
| Test | `test_evidence_ranking.py`, `test_fase58_shadow_evidence.py` |

**Osservazione**: l'evidence esiste come campo e come grafo in-memory, ma
non ha una rappresentazione persistente dedicata. `EVIDENCE ≠ CANDIDATE` è
sostanzialmente rispettata.

### B5. VALIDATION

| Campo | Valore |
|---|---|
| Status | **CANONICAL** |
| Classe | `ValidationResult/ValidationContext/ValidatorResult` (`core/validation_pipeline.py:53-84`) |
| Validatori | 9 (`DEFAULT_VALIDATORS:361`): Schema, Semantic, Relation, Source (obbligatori); Duplicate, Consistency, Category, Procedure, ConfidenceAggregator (opzionali) |
| Decisione | `run()` (`:409`): conflicting > rejected > pending |
| Contratto | validatori read-only (mai mutano il candidato) |
| Altri | `KnowledgeValidationEngine` (`core/knowledge_validation.py`), `CognitiveValidationFramework`, `ConceptValidationLayer` |
| KAE | `validate_candidate()` (`:544`) mappa `ValidationResult` → stato candidato; su validated → `_consolidate()` nel KG |
| Persistenza | nessuna chiave dedicata; storico in-memory su `candidate.validation_history` (NON persistito) |
| API | `POST /validation/start|stop`, `GET /validation/state|report|history` |
| Test | `test_validation_pipeline.py`, `test_validation_pipeline_recovery.py`, `test_fase53_revalidation_idempotent.py` |

**Osservazione**: `VALIDATION ≠ KNOWLEDGE` strutturale; la validazione
autorizza il passaggio via KAE, non scrive il KG.

### B6. KNOWLEDGE

| Campo | Valore |
|---|---|
| Status | **CANONICAL** |
| Rappresentazioni | `GraphNode` (`enhanced_knowledge_graph.py:60`, `verified=False` di default), `GraphEdge` (`:123`), `KnowledgeObject` (`knowledge_object.py:18`), `KnowledgeFact` (`knowledge_facts.py`), `KnowledgeNode` (`models/state.py:367`) |
| Writer | KAE `_consolidate()` (authorized_write → `safe_add_edge` kind="fact", rules=[validated:id], provenance[0]) |
| Verified | `mark_verified()` solo in test; `verified=True` solo su item in-memory e `ReasoningEntry` |
| Persistenza | chiave `knowledge_graph` → `{nodes, edges}` |
| API | `/knowledge/concepts`, `/knowledge/domain/{domain}`, `/knowledge/objects` |
| Test | `test_knowledge_object.py`, `test_knowledge_object_gate.py` |

**Osservazione**: la conoscenza consolidata vive nel KG (GraphNode/Edge).
`KNOWLEDGE ≠ MEMORY` e `KNOWLEDGE ≠ CANDIDATE` rispettate.

### B7. KNOWLEDGE STATE

| Campo | Valore |
|---|---|
| Status | **PARTIAL** |
| Classe | `KnowledgeState` + `KnowledgeStateBuilder` (`core/knowledge_state.py:42,107`) |
| Natura | read-only; `consolidation_write_allowed()` restituisce bool, NON scrive |
| Owner | KnowledgeStateBuilder (adapter) |
| Consumers | `api/routes/knowledge.py:584` (endpoint `/knowledge/evolution/state`), `core/fase515.py`, `core/cognitive/self_knowledge.py`, `core/memory_maturation.py` |
| Persistenza | **NON persistita** (derivata al volo dai read-only source) |
| API | `/knowledge/evolution/state` (F4) |
| Test | `test_knowledge_state_baseline.py`, `test_knowledge_state_builder.py` |

**Osservazione**: builder read-only, corretto per design (INV-13: non è
una nuova authority). Consumer minimi ma reali.

### B8. MEMORY

| Campo | Valore |
|---|---|
| Status | **CANONICAL** (F5) |
| Rappresentazioni | `EvolutionaryMemory` (ephemeral/consolidated/historical), CMC store, `EpisodicMemory`, `ReasoningMemory`, `LocalMemory`, `SemanticMemory`, `memory_maturation`, `cognitive_reactivation` |
| Lifecycle | `decay_step` (STRONG→WEAK→LATENT→INACTIVE), `reactivate`, `forget` (non-distruttiva), `consolidate` (flag-protetta) |
| Router | `memory_promotion_router` (flag OFF default), `memory_consolidation_router`, `evolutionary_memory_router` |
| Reactivation | `MEMORY → CANDIDATE` (mai → Knowledge) |
| Persistenza | chiavi `evolutionary_memory`, `episodic_memory`, `reasoning_memory`, `cmc`, `lil`, `conversation_learning` |
| API | `/memory/*`, `/cognitive/memories` |
| Test | `test_f5_memory_maturation.py`, `test_memory_not_equal_consolidation.py`, `test_no_false_consolidation.py` |

**Osservazione**: il confine F5 è rispettato e testato. Nessun
`MEMORY → KG` diretto.

### B9. COGNITIVE STATE

| Campo | Valore |
|---|---|
| Status | **PARTIAL / AMBIGUOUS** |
| Rappresentazioni | `CognitiveKnowledgeState` (`models/state.py`), `KnowledgeLevel` (`cognitive_state_model.py:33`), `ConfidenceVector` (`:166`), `state_value/state_label` (`:133/147`), `SystemState` (`models/state.py:494`), `cognitive_engine.state` |
| Consumers | `api/routes/learning.py:62` (`CognitiveKnowledgeState`), `core/knowledge_explanation.py` |
| Persistenza | `system_state` in state.json; `CognitiveKnowledgeState` non persistito come tale |
| Test | `test_cognitive_metrics_integrity.py`, `test_self_knowledge_state_ranking.py` |

**Osservazione**: "cognitive state" è rappresentato da più strutture con
nomi diversi. Necessita di formalizzazione semantica (distinguere
memory state / knowledge state / cognitive state / evolution state).

### B10. EVOLUTION STATE

| Campo | Valore |
|---|---|
| Status | **CANONICAL** (F4) / persistenza PARTIAL |
| Classe | `StateTransitionLedger` (`core/evolution_history.py:176`) |
| Metodi | `record()` (`:186`), `cognitive_version()` (`:236`), `get_state()` (`:318`), `restore()` (`:324`) |
| Cognitive version | SHA256 deterministico content-addressed (`cognitive_version()` `:39`) |
| Persistenza | extractor in `persistence.py:901-902` + `_ALL_MODULE_KEYS` (`:264`); **nessun `mark_dirty("evolution_history")`** → la chiave è assente dal baseline v10 (transizioni solo in-memory se non forzato un full-save) |
| API | `/evolution/*`, `/knowledge/evolution/state` (F4) |
| Test | `test_f4_evolution_state_transition.py` |

**Osservazione**: il ledger esiste ed è wired, ma la persistenza è
**condizionata al full-save** (30s o nessun modulo dirty), non ad un
`mark_dirty` esplicito. Gap di persistenza da formalizzare.

### B11. PROVENANCE

| Campo | Valore |
|---|---|
| Status | **CANONICAL** |
| Rappresentazioni | `DocumentProvenance` (`core/document_provenance.py`), `Provenance` su `CandidateKnowledge` e `KnowledgeFact`, `provenance[0]` sugli edge KG |
| Persistenza | chiave `document_provenance` (36 record), provenance serializzata in candidate |
| API | `/knowledge/lineage`, `/knowledge/objects/{id}` |
| Test | `test_fase53_provenance_chain.py`, `test_document_provenance.py` |

### B12. LINEAGE

| Campo | Valore |
|---|---|
| Status | **CANONICAL** |
| Rappresentazione | `core/cognitive_lineage.py` (`lineage_id`, `birth_type`, `active_snapshot_id`, `root_snapshot_id`, snapshots, nodes, `major_learning_events`, `identity_change_log`) |
| Persistenza | chiave `cognitive_lineage` in state.json (sopravvive al restart) |
| API | `/lineage/*` |
| Test | `test_cognitive_lineage` (via test suite) |

---

## C. STEP 2 — Rappresentazioni parallele

| Struttura | Semantica reale | Giudizio |
|---|---|---|
| `GraphNode` (KG) | knowledge node consolidata | **canonica** |
| `KnowledgeNode` (models/state.py) | rappresentazione conoscenza in `knowledge_validation` | vista derivata |
| `KnowledgeObject` | oggetto dominio | **duplicato concettuale**, store vuoto |
| `KnowledgeFact` | fatto/inferenza con provenance | **canonica** per fatti |
| `CognitiveObject` (aeon_core ×2) | oggetto cognitivo generico | **duplicato/incompatibile** |
| `CandidateKnowledge` | candidate | **canonica** |
| `EvidenceNode` (evidence_graph) | evidence in-memory | **partial** (non persistita) |
| `KnowledgeState` (builder) | stato conoscenza derivato | **read-only canonico** |
| `EvolutionaryMemory` | memoria | **canonica** |

Nessuna rappresentazione viene eliminata in M2. I duplicati sono registrati
come gap con piano di migrazione (futuro), non rimossi ora.

---

## D. Scoperte chiave (per Gap Analysis)

1. **Information**: nessuna classe unica — PARTIAL (rappresentazioni di
   acquisizione sufficienti).
2. **CognitiveObject**: 6+ rappresentazioni, due incompatibili in aeon_core —
   DUPLICATED/AMBIGUOUS.
3. **Candidate**: CANONICAL, struttura completa.
4. **Evidence**: PARTIAL — evidence graph non persistito.
5. **Validation**: CANONICAL, validatori read-only, `validation_history`
   NON persistito.
6. **Knowledge**: CANONICAL (KG).
7. **KnowledgeState**: PARTIAL — read-only, consumer minimi.
8. **Memory**: CANONICAL (F5).
9. **CognitiveState**: PARTIAL/AMBIGUOUS — più strutture con nomi diversi.
10. **EvolutionState**: CANONICAL (F4) ma persistenza condizionata
    (nessun `mark_dirty("evolution_history")`).
11. **Provenance/Lineage**: CANONICAL.

# AEON Platform Analysis

> **AEON** (Adaptive Evolutionary Ontological Network) — cognitive AI platform with ~128,000 backend lines (Python/FastAPI, ~19,000 tests) and ~30,000 frontend lines (TypeScript/Next.js). ~670 API endpoints, 89 backend test files.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Backend Structure](#2-backend-structure)
3. [Frontend Structure](#3-frontend-structure)
4. [Core Algorithm: Ask Pipeline](#4-core-algorithm-ask-pipeline)
5. [KACF Pipeline (Knowledge Acquisition)](#5-kacf-pipeline-knowledge-acquisition--concept-formation)
6. [Cognitive Algebra Engine](#6-cognitive-algebra-engine)
7. [Memory System (CMC)](#7-memory-system-cmc)
8. [Cognitive Lineage & Birth](#8-cognitive-lineage--birth)
9. [Evolution & Auto-Training](#9-evolution--auto-training)
10. [Persistence & State Management](#10-persistence--state-management)
11. [Deep-Dive: Weak Points & Improvements](#11-deep-dive-weak-points--improvements)

---

## 1. Architecture Overview

```
┌──────────────────────────────────────────────────────────┐
│                    main.py (FastAPI)                      │
│                   prefix /api/v1                         │
│          lifespan: runtime + scan + persist              │
└────────────┬──────────────────────────────┬──────────────┘
             │                              │
    ┌────────┴────────┐          ┌──────────┴──────────┐
    │ api/routes.py   │          │  api/routes/         │
    │ legacy, 4596 ln │          │  22 sub-routers      │
    │ (attualmente    │          │  (refactoring in     │
    │  montato)       │          │   corso, non montati)│
    └────────┬────────┘          └──────────┬──────────┘
             │                              │
             └──────────┬───────────────────┘
                        ▼
            ┌───────────────────────┐
            │    _shared.py         │
            │  (riferimenti stato)  │
            └──────────┬────────────┘
                       ▼
            ┌───────────────────────┐
            │  state_manager.py     │
            │  GlobalState singleton│
            └──────────┬────────────┘
                       │
        ┌──────────────┼──────────────────┐
        │              │                   │
        ▼              ▼                   ▼
 ┌────────────┐ ┌────────────┐  ┌──────────────────┐
 │   core/    │ │  models/   │  │   services/      │
 │ 87 engine  │ │ 15 file    │  │  DI container    │
 │ cognitivi  │ │ dataclass  │  │  & protocolli    │
 └────────────┘ └────────────┘  └──────────────────┘
```

### Frontend Architecture

```
pages/_app.tsx → pages/index.tsx (unica pagina, tab routing client-side)
  → 57 componenti React
  → Zustand store (cognitiveStore.ts)
  → SSE streaming (aeonStream.ts) + WebSocket fallback (aeonWebSocket.ts)
  → Three.js/React Three Fiber per visualizzazioni 3D
  → Recharts per grafici
  → i18n: EN + IT (locale context)
```

---

## 2. Backend Structure

### Directory Tree

```
backend/
├── main.py                    # Entry point (139 ln)
├── state.json                 # Stato persistito
├── observatory.db             # SQLite metriche
├── api/
│   ├── routes.py              # Router legacy (4596 ln)
│   └── routes/                # 22 router modulari (~6380 ln tot)
│       ├── __init__.py        # Aggregatore
│       ├── _shared.py         # Riferimenti stato globali
│       ├── ask.py             # Query principale (683 ln)
│       ├── state.py           # Stato sistema (1032 ln)
│       ├── evolution.py       # Self/auto train (1276 ln)
│       ├── language.py        # Linguaggio (504 ln)
│       ├── ontology.py        # Ontologia + knowledge graph (419 ln)
│       ├── web_files.py       # File upload + web scan (405 ln)
│       ├── lineage.py         # Birth + lineage (345 ln)
│       ├── algebra.py         # Algebra engine (200 ln)
│       ├── kacf.py            # KACF pipeline (245 ln)
│       ├── bootstrap.py       # Bootstrap (241 ln)
│       ├── identity.py        # Identità (194 ln)
│       ├── learning.py        # Apprendimento (189 ln)
│       ├── education.py       # ACEF (187 ln)
│       ├── memory.py          # CMC (168 ln)
│       ├── fabric.py          # Fabric (115 ln)
│       ├── observatory.py     # Observatory (246 ln)
│       ├── observatory_v2.py  # Observatory v2 (172 ln)
│       ├── stream.py          # SSE streaming (173 ln)
│       ├── validation.py      # Validazione (57 ln)
│       ├── capabilities.py    # Capacità (41 ln)
│       └── advanced.py        # Route legacy avanzate (1775 ln)
├── core/                      # 87 engine cognitivi (~28,000+ ln tot)
│   ├── cognitive_engine.py           # Neuroni, embedding (594 ln)
│   ├── cognitive_router.py           # Routing richieste (1371 ln)
│   ├── cognitive_memory_controller.py # Memoria (693 ln)
│   ├── kacf_engine.py                # Knowledge pipeline (1478 ln)
│   ├── acef_engine.py                # Education framework (862 ln)
│   ├── cognitive_algebra_engine.py   # Algebra (481 ln)
│   ├── cognitive_bootstrap.py        # Bootstrap (517 ln)
│   ├── cognitive_lineage.py          # Lineage (290 ln models)
│   ├── cognitive_runtime.py          # Lifecycle runtime (478 ln)
│   ├── cognitive_fabric.py           # Fabric orchestration (525 ln)
│   ├── cognitive_learning_controller.py # Learning (388 ln)
│   ├── cognitive_validation_framework.py # Validazione (969 ln)
│   ├── cognitive_response_engine.py  # Response builder
│   ├── cognitive_orchestrator_v2.py  # Orchestrator
│   ├── cognitive_state_analyzer.py   # State analysis
│   ├── persistence.py                # Persistenza JSON (1582 ln)
│   ├── state_manager.py              # Stato globale (735 ln)
│   ├── evolution_controller.py       # Evoluzione
│   ├── evolutionary_memory.py        # Memoria evolutiva (538 ln)
│   ├── neural_lm.py                  # Language model (574 ln)
│   ├── semantic_language_engine.py   # Semantica (580 ln)
│   ├── identity_evolution_engine.py  # Identità (657 ln)
│   ├── ontology_engine.py            # Ontologia (454 ln)
│   ├── enhanced_knowledge_graph.py   # Knowledge graph (379 ln)
│   ├── concept_formation_engine.py   # Formazione concetti (442 ln)
│   ├── query_normalizer.py           # Normalizzazione (407 ln)
│   ├── web_scanner.py                # Web scanning (396 ln)
│   ├── observatory.py                # Observatory (381 ln)
│   ├── causal_reasoning/             # Ragionamento causale (7 file)
│   ├── knowledge_grounding/          # Knowledge grounding (6 file)
│   ├── knowledge_relevance/          # Rilevanza (5 file)
│   ├── language/                     # Morfologia, fonologia, sintassi
│   ├── reflection_module.py          # Riflessione
│   ├── reasoning_engine.py           # Ragionamento
│   ├── simulation_engine.py          # Simulazione
│   ├── curiosity_engine.py           # Curiosità
│   ├── truth_engine.py               # Verità
│   ├── coherence_engine.py           # Coerenza
│   ├── self_model.py                 # Self-model
│   └── ... (50+ moduli minori)
├── models/                      # 15 file dati (~3700 ln tot)
│   ├── state.py                 # SystemState, QuestionAnalysis (755 ln)
│   ├── neuron.py                # Neuron, Connection, SynapticTrace (732 ln)
│   ├── kacf_models.py           # KACF phases, validation (330 ln)
│   ├── acef_models.py           # Education models (327 ln)
│   ├── cognitive_lineage.py     # Snapshot, birth (290 ln)
│   ├── cognitive_bootstrap.py   # Genome, maturity (255 ln)
│   ├── acal.py                  # Algebra types (248 ln)
│   ├── cmc_models.py            # Memory types (244 ln)
│   ├── language_models.py       # Token, grammar (239 ln)
│   ├── identity_evolution.py    # Identity (206 ln)
│   ├── cognitive_capability.py  # Capability state (155 ln)
│   ├── snapshot_library.py      # Snapshot library (120 ln)
│   ├── query_intent.py          # Intent types (59 ln)
│   └── cognitive_state.py       # CognitiveState (58 ln)
├── services/                    # 4 file (~770 ln)
│   ├── service_container.py     # DI container (441 ln)
│   ├── interfaces.py            # Protocolli (296 ln)
│   └── module_registry.py       # Registro moduli
├── language/                    # Dizionari, grammatiche
├── data/                        # Dizionari, test data
├── tests/                       # 29 file (~6400 ln tot)
└── uploads/                     # Upload destinazione
```

---

## 3. Frontend Structure

### Componenti (57 file, ~17,000 ln)

| Componente | Lines | Ruolo |
|---|---|---|
| `NeuralNetwork3D.tsx` | 1,510 | Visualizzazione 3D neurale |
| `FileUploader.tsx` | 793 | File manager + workdir |
| `KACFDashboard.tsx` | 765 | Knowledge pipeline dashboard |
| `AeonInterface.tsx` | 751 | Interfaccia chat principale |
| `CognitiveDashboard.tsx` | 723 | Dashboard cognitiva |
| `CognitiveEvolutionDashboard.tsx` | 640 | Dashboard evoluzione |
| `LanguageEvolutionDashboard.tsx` | 554 | Dashboard linguaggio |
| `EvolutionDashboard.tsx` | 533 | Dashboard evolutiva |
| `HowTo.tsx` | 522 | Guida utente |
| `WebScanner.tsx` | 502 | Scanner web |
| `ValidationDashboard.tsx` | 494 | Dashboard validazione |
| `FilePipelineAnimation3D.tsx` | 413 | Animazione 3D pipeline |
| `CognitiveLifeDashboard.tsx` | 402 | Dashboard vita cognitiva |
| `ConceptEvolutionDashboard.tsx` | 385 | Dashboard concetti |
| `NetworkGraph.tsx` | 378 | Grafo rete |
| `CognitiveResponse.tsx` | 376 | Risposta cognitiva |
| `RealityAlignmentDashboard.tsx` | 370 | Allineamento realtà |
| `EvolutionObservatoryDashboard.tsx` | 346 | Observatory |
| `LineageExplorer.tsx` | 312 | Explorer lineage |
| `FabricDashboard.tsx` | 303 | Fabric orchestration |
| `IdentityDashboard.tsx` | 303 | Dashboard identità |
| ... | ... | 36 componenti aggiuntivi |

### API Endpoints Chiamati dal Frontend (~80+ endpoints)

| Dominio | Endpoint | Metodo |
|---|---|---|
| **Ask** | `/api/v1/ask` | POST |
| **Stato** | `/api/v1/aeon/cognitive_state`, `/api/v1/state` | GET |
| **Evoluzione** | `/api/v1/evolution/*` (10+ endpoints) | GET/POST |
| **Rete** | `/api/v1/network`, `/api/v1/network/activation` | GET |
| **File** | `/api/v1/files`, `/api/v1/files/work-dir`, `/api/v1/files/upload-batch` | GET/POST/DELETE |
| **Web** | `/api/v1/web/*` (8 endpoints) | GET/POST/DELETE |
| **KACF** | `/api/v1/kacf/*` (15+ endpoints) | GET/POST |
| **Memory** | `/api/v1/memory/*` | GET/POST |
| **Identity** | `/api/v1/identity/*` (6 endpoints) | GET |
| **Realtà** | `/api/v1/reality/*`, `/api/v1/hypothesis/*` | GET/POST |
| **Fabric** | `/api/v1/fabric/*` | GET |
| **Observatory** | `/api/v1/observatory/*`, `/api/v1/stream/*` | GET/SSE |
| **Bootstrap** | `/api/v1/bootstrap/*` | GET/POST |
| **Validazione** | `/api/v1/validation/*` | GET/POST |
| **Runtime** | `/api/v1/runtime/*`, `/api/v1/neurons/*` | GET/POST |

### Dipendenze Principali

| Frontend | Backend |
|---|---|
| Next.js 14, React 18 | FastAPI, Uvicorn |
| TypeScript 5.3 | Python 3.14+ |
| Tailwind CSS 3 | numpy, sqlalchemy |
| Zustand 5 | sentence-transformers |
| Three.js + React Three Fiber | PyMuPDF, python-docx |
| Recharts | httpx, python-multipart |
| Jest + Testing Library | pytest, coverage |

---

## 4. Core Algorithm: Ask Pipeline

Il flusso completo quando l'utente invia una domanda:

```
POST /api/v1/ask
  │
  ├── 1. QUERY NORMALIZATION (query_normalizer.py, 407 ln)
  │     ├── Tokenizzazione + stemming
  │     ├── Rimozione stopword
  │     ├── Classificazione intento (IntentType enum, 10+ tipi):
  │     │   KNOWLEDGE_EXPLANATION, FACT_LOOKUP, COMPARISON,
  │     │   CAUSAL_REASONING, DEDUCTION, SIMULATION, ecc.
  │     └── Generazione SemanticQueryPlan
  │
  ├── 2. COGNITIVE ROUTER (cognitive_router.py, 1371 ln)
  │     ├── Cache lookup: similarità coseno embedding > 0.92 → cached response
  │     ├── Altrimenti, costruisce piano multi-step:
  │     │   a) Ricerca semantica neuroni (cognitive_engine.py)
  │     │   b) KACF pipeline se serve nuova conoscenza
  │     │   c) Reasoning engine (deduzione/induzione/analogia)
  │     │   d) Simulation engine (domande "what if")
  │     │   e) Algebra engine (integrazione/evoluzione)
  │     └── Routing adattivo basato su intent + confidence
  │
  ├── 3. COGNITIVE ENGINE (cognitive_engine.py, 594 ln)
  │     ├── Embedding query via sentence-transformers
  │     ├── Nearest-neighbor search (numpy dot product)
  │     ├── Ranking: relevance = topic_similarity × semantic_validation
  │     └── Top-K chunk con contesto e confidence
  │
  ├── 4. KNOWLEDGE GROUNDING (knowledge_grounding/)
  │     ├── Confidence gate: soglia filtro risultati
  │     ├── Coherence checker: consistenza interna
  │     ├── Relevance filter: elimina falsi positivi
  │     └── Answer type validator: match risposta/tipo domanda
  │
  ├── 5. RESPONSE BUILDER (cognitive_response_engine.py)
  │     ├── Assembla StructuredResponse:
  │     │   - risposta testuale
  │     │   - evidenze (con fonte + confidence)
  │     │   - knowledge gaps identificati
  │     │   - processing path (tracce ragionamento)
  │     │   - entità riconosciute
  │     └── Calcola: confidence_globale, doubt, consistency
  │
  ├── 6. MEMORY UPDATE (cognitive_memory_controller.py, 693 ln)
  │     ├── Working memory: contesto aggiornato
  │     ├── Episodic memory: esperienza codificata
  │     ├── Consolidamento asincrono: working → episodic → semantic
  │     └── Conflict detection con conoscenza pregressa
  │
  ├── 7. EVOLUTION TRIGGER (evolution_controller.py)
  │     ├── Valuta se l'esperienza merita training
  │     └── Eventuale auto-train su dimensioni rilevanti
  │
  └── 8. RESPONDE (JSON: StructuredResponse + metrics)
```

### Pseudocodice: CognitiveRouter.answer()

```python
def answer(query: str, context: dict) -> StructuredResponse:
    # 1. Normalize
    normalized = query_normalizer.normalize(query)
    intent = query_normalizer.classify_intent(normalized)
    
    # 2. Check cache
    embedding = cognitive_engine.embed(normalized)
    cached = semantic_cache.lookup(embedding, threshold=0.92)
    if cached:
        return cached.response
    
    # 3. Build processing plan
    plan = []
    if intent in {FACT_LOOKUP, KNOWLEDGE_EXPLANATION}:
        plan.append(("semantic_search", cognitive_engine.search))
    if intent in {COMPARISON, CAUSAL_REASONING}:
        plan.append(("reasoning", reasoning_engine.execute))
    if intent == SIMULATION:
        plan.append(("simulation", simulation_engine.run))
    if intent in {EXPLORATION, CURIOSITY}:
        plan.append(("kacf_acquire", kacf_engine.acquire_related))
    
    # 4. Execute plan with confidence gating
    results = []
    for step_name, step_fn in plan:
        result = step_fn(query=normalized, intent=intent, threshold=0.6)
        if ground(result):
            results.append(result)
    
    # 5. Build structured response
    response = response_engine.build(
        results=results,
        query=normalized,
        intent=intent,
        trace=ProcessingTrace(steps=plan, results=results)
    )
    
    # 6. Update memory
    memory_controller.store_episodic(
        MemoryEntry(
            type=MemoryType.EPISODIC,
            content=response,
            source=SourceProvenance(query=query, timestamp=now()),
            activation=MemoryActivationLevel.HIGH
        )
    )
    
    # 7. Cache for future
    semantic_cache.store(embedding, response)
    
    return response
```

---

## 5. KACF Pipeline (Knowledge Acquisition & Concept Formation)

Documento → Conoscenza strutturata in 6 fasi:

```
Phase flow: ACQUIRED → ANALYZED → VALIDATED → CONSOLIDATED → INTEGRATED → LEARNED → CAPABILITIZED

                    ┌──────────────┐
                    │   Document   │
                    └──────┬───────┘
                           ▼
                  ┌────────────────────┐
     ┌───────────│  ACQUISITION        │
     │           │  - Parsing formato  │
     │           │  - Chunking sem.    │
     │           │  - Entity extract.  │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │  ANALYZED          │
     │           │  - Estrazione entità│
     │           │  - Relazioni       │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │ VALIDATION         │
     │           │  - Coherence check │
     │           │  - Conflict detect │
     │           │  - Confidence      │
     │           │    scoring         │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │ CONSOLIDATED       │
     │           │  - Merge con       │
     │           │    conoscenza      │
     │           │  - Conflict        │
     │           │    resolution      │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │ INTEGRATED         │
     │           │  - Knowledge graph │
     │           │    update          │
     │           │  - Neural          │
     │           │    connections     │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │ LEARNED            │
     │           │  - Disponibile per │
     │           │    query           │
     │           └─────────┬───────────┘
     │                     ▼
     │           ┌────────────────────┐
     │           │ CAPABILITIZED      │
     │           │  - Skill/abilità   │
     │           └────────────────────┘
```

### Pseudocodice: KACF Pipeline

```python
def acquire_document(document: Document) -> List[KACFKnowledgeItem]:
    # 1. Parse e chunking
    chunks = chunk_semantically(
        text=document.content,
        strategy="semantic_boundary",  # non per caratteri
        max_size=512  # token
    )
    
    # 2. Estrazione entità per chunk
    items = []
    for chunk in chunks:
        entities = extract_entities(chunk)  # NLP: persone, luoghi, concetti
        relations = extract_relations(chunk, entities)
        embedding = embed(chunk)
        
        item = KACFKnowledgeItem(
            content=chunk,
            entities=entities,
            relations=relations,
            embedding=embedding,
            source=KACFSource(
                type=SourceType.DOCUMENT,
                location=document.filename,
                timestamp=now()
            ),
            phase=KnowledgePhase.ACQUIRED
        )
        items.append(item)
    
    # 3. Validazione batch
    for item in items:
        coherence = coherence_checker.check(item, existing_knowledge)
        conflicts = conflict_detector.detect(item, existing_beliefs)
        confidence = compute_confidence(
            source_reliability=item.source.reliability,
            coherence=coherence,
            cross_validation=len(conflicts) == 0
        )
        
        item.validation = ValidationResult(
            status=ValidationStatus.KNOWN if confidence > 0.8
                   else ValidationStatus.HYPOTHESIS,
            confidence=confidence,
            conflicts=conflicts
        )
        item.phase = KnowledgePhase.VALIDATED
    
    # 4. Consolidamento
    for item in items:
        if item.validation.status in {KNOWN, HYPOTHESIS}:
            merge_with_knowledge_graph(item)
            create_neural_connections(item)
            resolve_conflicts(item.validation.conflicts)
            item.phase = KnowledgePhase.CONSOLIDATED
    
    # 5. Integrazione neurale
    for item in items:
        neurons = cognitive_engine.integrate(
            content=item.content,
            embedding=item.embedding,
            source=item.source
        )
        item.neuron_ids = [n.id for n in neurons]
        item.phase = KnowledgePhase.INTEGRATED
    
    return items
```

---

## 6. Cognitive Algebra Engine

Operazioni algebriche su stati cognitivi (`cognitive_algebra_engine.py`, 481 ln).

### Operator Types

| Operatore | Input → Output | Descrizione |
|---|---|---|
| `KNOWLEDGE_INTEGRATION` | `integrate(a, b) → c` | Fusione stati conoscitivi |
| `BELIEF_REVISION` | `revise(state, evidence) → state'` | Revisione credenze |
| `UNDERSTANDING_MAPPING` | `map(state, domain) → Δ` | Proiezione su dominio |
| `SIMULATION` | `simulate(state, conditions) → state'` | Simulazione "what if" |
| `EVOLUTION` | `evolve(state) → state'` | Mutazione + selezione |
| `METACOGNITION` | `metacognition(state) → insight` | Auto-valutazione |

### FitnessScore

```
Fitness = w₁·knowledge_depth + w₂·understanding + w₃·autonomy 
        + w₄·curiosity + w₅·simulation_accuracy + w₆·prediction_accuracy

Dove ogni weight wᵢ ∈ [0, 1] e Σ wᵢ = 1
```

### KnowledgeDelta (risultato di integrazione)

```python
@dataclass
class KnowledgeDelta:
    growth: float              # Nuova conoscenza acquisita [0, 1]
    coherence_change: float    # Variazione coerenza [-1, 1]
    consistency: float         # Consistenza con belief esistenti [0, 1]
    new_concepts: List[str]    # Nuovi concetti emersi
    new_relations: List[tuple] # Nuove relazioni (soggetto, verbo, oggetto)
```

### Pseudocodice: ALGEBRA INTEGRATE

```python
def integrate(state_a: AlgebraState, state_b: AlgebraState) -> AlgebraState:
    # 1. Allinea embedding spaces
    aligned_a = project_to_common_space(state_a)
    aligned_b = project_to_common_space(state_b)
    
    # 2. Merge conoscenze
    merged_knowledge = merge_knowledge(
        aligned_a.knowledge_items,
        aligned_b.knowledge_items,
        strategy="weighted_average",
        weights={"confidence": 0.6, "recency": 0.2, "source_reliability": 0.2}
    )
    
    # 3. Risolvi conflitti tra belief
    conflicts = detect_conflicts(aligned_a.beliefs, aligned_b.beliefs)
    resolved_beliefs = resolve_belief_conflicts(conflicts, strategy="evidence_based")
    
    # 4. Calcola delta
    delta = KnowledgeDelta(
        growth=len(merged_knowledge) / max(len(state_a.knowledge), 1),
        coherence_change=compute_coherence_change(state_a, merged_knowledge),
        consistency=compute_consistency(merged_knowledge, resolved_beliefs),
        new_concepts=extract_new_concepts(state_a, merged_knowledge),
        new_relations=extract_new_relations(state_a, merged_knowledge)
    )
    
    return AlgebraState(
        knowledge=merged_knowledge,
        beliefs=resolved_beliefs,
        fitness=FitnessScore(
            knowledge_depth=compute_depth(merged_knowledge),
            understanding=compute_understanding(merged_knowledge, resolved_beliefs),
            autonomy=state_a.fitness.autonomy,
            curiosity=state_a.fitness.curiosity,
            simulation_accuracy=state_a.fitness.simulation_accuracy,
            prediction_accuracy=state_a.fitness.prediction_accuracy
        ),
        delta=delta
    )
```

---

## 7. Memory System (CMC)

### Architettura a 4 livelli

```
WORKING MEMORY (volatile, contesto corrente)
    │ attivazione: HIGH, decay: minuti
    │ capacità: limitata (contesto conversazione)
    ▼
EPISODIC MEMORY (esperienze passate)
    │ attivazione: MEDIUM, decay: giorni
    │ codifica: automatica post-interazione
    │ indice: tempo + contesto
    ▼
SEMANTIC MEMORY (conoscenza astratta)
    │ attivazione: LOW→HIGH su retrieval
    │ consolidamento: sleep mode (notturno)
    │ estrazione: pattern ricorrenti da episodica
    ▼
PROCEDURAL MEMORY (abilità, sequenze)
    │ apprendimento: rinforzo (successo/fallimento)
    │ esecuzione: automatica su pattern match
```

### MemoryEntry

```python
@dataclass
class MemoryEntry:
    id: str
    type: MemoryType          # WORKING / EPISODIC / SEMANTIC / PROCEDURAL
    content: Any
    embedding: np.ndarray
    activation: MemoryActivationLevel  # HIGH / MEDIUM / LOW / INACTIVE
    source: SourceProvenance  # Tracciamento fonte
    timestamp: datetime
    decay_rate: float
    connections: List[str]    # ID neuroni connessi
    confidence: float
    access_count: int
```

### Consolidamento

```
WORKING (ogni 30 min) → EPISODIC
  - Scade contesto vecchio
  - Codifica come esperienza completa
  - Mantiene source provenance

EPISODIC (ogni 24h, sleep mode) → SEMANTIC
  - Pattern detection: estrae concetti ricorrenti
  - Generalizzazione: astrae dettagli situazionali
  - Merge: unifica entry semantiche simili
  
CONFLICT RESOLUTION (su ogni consolidamento)
  - Rileva contraddizioni tra nuova e vecchia conoscenza
  - Strategie: KEEP_EXISTING / OVERWRITE / MERGE
  - Logga conflitti irrisolti per revisione umana
```

---

## 8. Cognitive Lineage & Birth

### Cognitive Genome (immutabile)

```python
@dataclass
class CognitiveGenome:
    reasoning_algorithms: List[str]      # [deductive, inductive, abductive, analogical]
    attention_mechanism: str             # spotlight / bottom_up / top_down
    curiosity_drive: Dict[str, float]    # {exploration_rate, novelty_seek, uncertainty_aversion}
    metacognition_frequency: int         # Cicli tra auto-valutazioni
    planning_depth: int                  # Livelli di profondità pianificazione
    learning_rate: float                 # [0, 1]
    plasticity: float                    # [0, 1] — adattabilità neuronale
```

### Snapshot Types

| Tipo | Descrizione |
|---|---|
| `EMPTY` | Nessuna conoscenza pregressa |
| `FOUNDATION` | Conoscenza di base + genoma |
| `SCHOLAR` | Conoscenza accademica generale |
| `DOMAIN_EXPERT` | Specializzazione dominio specifico |
| `ENTERPRISE` | Conoscenza organizzativa |
| `PERSONAL` | Profilo personale utente |

### EnhancedCognitiveSnapshot

```python
@dataclass
class EnhancedCognitiveSnapshot:
    id: str
    type: SnapshotType
    name: str
    genome: CognitiveGenome
    cognitive_state: CognitiveState
    fitness: CognitiveFitness
    domain_expertise: Dict[str, float]
    knowledge_graph_snapshot: Dict    # Sub-grafo congelato
    memory_snapshot: Dict             # Memoria congelata
    identity_snapshot: Dict           # Identità congelata
    parent_id: Optional[str]          # Snapshot genitore
    children: List[str]               # Snapshot figli
    birth_reason: BirthReason
    timestamp: datetime
    metadata: Dict
```

### Birth Process

```
1. Scegli tipo: COLD_START / SNAPSHOT_LOAD / BRANCH / MERGE / IMPORT
2. Carica genoma (immutabile) + foundation knowledge
3. Opzionale: eredita/merge memoria da snapshot genitore
4. Crea nuovo sistema neurale (reset o fork)
5. Avvia ciclo cognitivo (cognitive_runtime.start())

Il lineage forma un DAG (Directed Acyclic Graph):
  Snapshot A ──branch──→ Snapshot B ──merge──→ Snapshot D
       │                                         │
       └──────branch──→ Snapshot C ──────────────┘
```

---

## 9. Evolution & Auto-Training

### 7 Dimensioni Evolutive

| Dimensione | Engine | Frequenza |
|---|---|---|
| 1. Knowledge Acquisition | KACF cycle | Continuo |
| 2. Pattern Recognition | pattern_detection.py | Ogni interazione |
| 3. Conceptual Reasoning | reasoning_engine.py | Ogni query |
| 4. Creative Synthesis | creative_synthesis.py | Ogni n interazioni |
| 5. Causal Reasoning | causal_reasoning/ | Ogni query causale |
| 6. Language Acquisition | language_acquisition_engine.py | Ogni interazione |
| 7. Reflection Cycle | reflection_module.py | Ogni n minuti |

### Auto-Train Pipeline

```python
def auto_train():
    for dimension in dimensions:
        current_level = get_current_level(dimension)
        threshold = get_next_threshold(dimension)
        
        if current_level >= threshold:
            continue  # Già al livello target
        
        # Esegui training specifico per dimensione
        if dimension == "knowledge_acquisition":
            kacf_engine.run_acquisition_cycle()
        elif dimension == "pattern_recognition":
            pattern_detection.analyze_recent_experiences()
        elif dimension == "reflection_cycle":
            reflection_module.run_reflection()
        # ...
        
        # Valuta progresso
        new_level = evaluate_level(dimension)
        store_evolution_event(dimension, current_level, new_level)
```

### CEI (Cognitive Evolution Index)

```
CEI = weighted_average(level_knowledge, level_patterns, level_reasoning,
                       level_creativity, level_causality, level_language,
                       level_reflection)
     = Σ(wᵢ × levelᵢ) / Σ(wᵢ)

Dove levelᵢ ∈ [0, 10], wᵢ ∈ [0.5, 1.5] (pesi adattivi basati su performance)

Autonomy phases:
  CEI < 3  → FORMATION
  CEI < 6  → ASSISTED
  CEI < 9  → EVOLUTIONARY
  CEI ≥ 9  → AUTONOMOUS
```

---

## 10. Persistence & State Management

### Dual Storage Architecture

```
┌────────────────────────────────────────────────────┐
│                   state_manager.py                  │
│                   GlobalState singleton             │
├────────────────────────┬───────────────────────────┤
│   state.json (JSON)    │  observatory.db (SQLite)   │
├────────────────────────┼───────────────────────────┤
│ - Neuroni + connessioni│ - Eventi evolutivi        │
│ - Memoria (tutti tipi) │ - Timeline cognitiva      │
│ - Identità             │ - Metriche performance    │
│ - Goals                │ - CEI history             │
│ - World model          │ - Provenienza             │
│ - Beliefs              │ - Quality metrics         │
│ - Runtime state        │                           │
│ - Snapshots            │                           │
├────────────────────────┼───────────────────────────┤
│  Salvato ogni 3 sec    │  Queryabile via SQL       │
│  Backup automatici     │  Schema SQLAlchemy        │
│  (state.json.bak.*)    │                           │
└────────────────────────┴───────────────────────────┘
```

### Persistence Pipeline

```python
# Ciclo background: ogni 3 secondi
async def periodic_save_loop():
    while True:
        await asyncio.sleep(3)
        try:
            gs.persist()  # Serializza GlobalState → state.json
        except Exception:
            log_error("Persist failed", traceback)

# Stato: ~1582 righe di serializzazione
# Include: neuroni (~732 righe modello), connessioni, memorie,
#          identità, goals, world_model, beliefs, runtime

# Backup: rename state.json → state.json.bak.{timestamp}
#         prima di ogni scrittura (atomic rename pattern)
```

---

## 11. Deep-Dive: Weak Points & Improvements

### 11.1 — Architettura API: Dual Router Problem

**Stato (aggiornato 2026-08-05):** `api/routes/__init__.py` monta 37 router modulari + il monolite `api/_routes_legacy.py` (fallback). Correzioni applicate:
- `legacy_router` è ora l'**ultimo** della lista: i router modulari vincono su ogni path condiviso, il legacy copre solo i buchi.
- Rimossi 4 endpoint duplicati tra router modulari (ambiguità silenziose: `/experience/record`, `/evolution/self-train`, `/evolution/auto-train`, `/identity/summary`).
- Rimossi 4 endpoint legacy con prefisso `/api/v1` hardcoded (producevano path morti `/api/v1/api/v1/...`).
- Nuovo `tests/test_route_registration.py` che garantisce: nessuna ambiguità modulare, legacy ultimo, nessun prefisso hardcoded.

### 11.2 — Cognitive Pipeline: Esecuzione Sincrona Bloccante

**Problema:**
- Il cognitive router esegue la pipeline in `ThreadPoolExecutor` (sync).
- `sentence-transformers` embedding è CPU-bound e blocca il thread.
- Durante una query complessa, l'intero backend è occupato.
- Il loop di persistenza (3s) e scan (120s) sono asincroni, ma il resto è sync.

**Rischio:**
- Latenza alta sotto carico (1 richiesta alla volta di fatto).
- Timeout FastAPI (default 30s) per query con KACF + reasoning.

**Soluzione:**
```
1. Rendere embedding asincrono (eseguire in process pool separato)
2. Caching aggressive per embedding frequenti
3. Timeout e cancellazione per richieste lente
4. Coda richieste (asyncio.Queue) con priorità
5. Rate limiting più granulare per tipo di richiesta
```

### 11.3 — Dipendenza da sentence-transformers

**Problema:**
- Singolo modello di embedding ONNX/sentence-transformers (~500MB download).
- Nessun fallback se il modello non è disponibile.
- Nessun supporto per modelli alternativi o aggiornamento dinamico.
- Embedding calcolato su CPU (nessun acceleratore GPU).

**Rischio:**
- Prima richiesta lentissima (download modello + warmup).
- Impossibile fare embedding in ambienti offline/air-gapped.
- Singolo punto di errore per tutto il cognitive pipeline.

**Soluzione:**
```
1. Supportare modelli multipli con fallback chain:
   a) Modello locale veloce (es. all-MiniLM-L6-v2) ~80MB
   b) API remota (OpenAI/Cohere) come fallback
   c) Cache embedding su SQLite per dedup
2. Background warmup all'avvio
3. Embedding asincrono in process pool
```

### 11.4 — Persistenza: JSON per Stato Complesso

**Problema:**
- `state.json` cresce potenzialmente a centinaia di MB (neuroni, memorie, grafo).
- Lettura/scrittura atomica di file JSON grande è costosa (serializza tutto ogni 3s).
- Race condition: scrittura durante una richiesta che modifica lo stato.
- Backup su stesso filesystem (stesso disco = single point of failure).

**Rischio:**
- Corruzione state.json se il processo muore durante scrittura.
- Latenza crescente con la dimensione del file (O(n) serializzazione).
- Impossibile fare query parziali (serve tutto in memoria).

**Soluzione:**
```
1. Transizione a database embedded:
   - SQLite per dati strutturati (memoria, neuroni, eventi)
   - JSON solo per configurazione/cache
2. O, se si vuole mantenere JSON:
   - Scrittura incrementale (append-only log + compaction periodico)
   - Scrittura su file temporaneo + rename atomico
3. Archiviazione separata:
   - state.json piccolo (~stato runtime)
   - SQLite per storico (~observatory.db già esiste)
```

### 11.5 — Frontend Monolitico

**Problema:**
- Next.js usato come SPA (senza routing lato server).
- `pages/index.tsx` (278 ln) gestisce tutto il tab routing via `useState`.
- 57 componenti caricati tutti nel bundle iniziale.
- Backend chiamato direttamente dal browser (CORS `*`).

**Rischio:**
- Bundle enorme (anche per componenti non usati).
- No SSR/SSG per SEO o first paint veloce.
- Dipendenza: se il backend è giù, l'interfaccia è inutilizzabile.

**Soluzione:**
```
1. Code splitting: React.lazy + Suspense per ogni tab
2. Dynamic imports per: Three.js, Recharts, componenti pesanti
3. Stato offline: cache ultima risposta nota in localStorage
4. Static fallback UI quando backend non raggiungibile
5. Trasformare pagine Next.js reali per route tipo /dashboard/* 
```

### 11.6 — Testing Insufficiente

**Problema:**
- Solo 1 test frontend (smoke test di `index.tsx`).
- Test backend mancano di integrazione (mock pesanti, non testano pipeline reale).
- Nessun test end-to-end.
- Coverage target: 60% (da pyproject.toml) — non verificato.

**Rischio:**
- Regressioni silenti dopo refactoring.
- Refactoring `api/routes.py` → modulare pericoloso senza test.
- Modifiche al cognitive engine possono rompere sottilmente il comportamento.

**Soluzione:**
```
1. Test di integrazione per ogni endpoint (chiamata reale + assert response shape)
2. Test snapshot per response strutturate
3. Test pipeline: input noto → output atteso
4. E2E con Playwright/Cypress
5. CI/CD che blocca se coverage < 60%
```

### 11.7 — Cognitive Router: Nessuna Metrica di Performance

**Problema:**
- Nessun tracing del processing path (quanto tempo in ogni step).
- Nessuna metrica di cache hit/miss rate.
- Impossibile diagnosticare colli di bottiglia.
- `semantic_cache` non ha metriche di utilizzo.

**Rischio:**
- Ottimizzazione impossibile senza dati.
- Degrado delle performance non rilevabile.
- Cache inefficace ma non rimossa.

**Soluzione:**
```
1. Aggiungere metri per ogni step: latency, error rate, throughput
2. Export metrics: Prometheus endpoint / o log strutturato
3. Cache analytics: hit rate, eviction rate, avg similarity
4. Processing trace esposto in API per debugging
```

### 11.8 — KACF Pipeline: Complessità vs. Valore

**Problema:**
- 6 fasi (ACQUIRED → CAPABILITIZED) è un modello teorico elegante ma:
  - Diverse fasi non hanno implementazione distinta (stesso codice fa più fasi).
  - "CAPABILITIZED" non è mai raggiunto (manca implementazione).
  - Transizioni di fase non sono event-driven ma polling-based.
- 1478 righe per una pipeline che processa pochi documenti.

**Rischio:**
- Overengineering: complessità per funzionalità che non viene usata.
- Fasi fantasma: danno illusione di capacità inesistenti.

**Soluzione:**
```
1. Semplificare a 3 fasi reali: ACQUIRED → VALIDATED → INTEGRATED
2. Rendere le fasi event-driven (EventBus)
3. Aggiungere test per ogni transizione di fase
4. Documentare quali fasi sono implementate realmente
```

### 11.9 — Gestione Errori: Silenziosa

**Problema:**
- Molti `try/except` che loggano e continuano silenziosamente.
- Errori in pipeline non sono propagati all'utente.
- `_shared.py` ha init complesso con fallback su valori default.

**Rischio:**
- Sistema in stato corrotto ma apparentemente funzionante.
- Debug impossibile: l'errore è logger ma nessuno lo legge.
- Utente riceve risposte errate senza saperlo.

**Soluzione:**
```
1. Errori strutturati: categoria + codice + messaggio utente + trace
2. Health check che verifichi stato interno (non solo "alive")
3. Alerting su errori critici (logging strutturato + webhook)
4. Endpoint /debug/diagnostics per ispezione manuale
```

### 11.10 — Dipendenze e Compatibilità

**Stato (risolto il 2026-08-05):** allineato su **Python 3.14** in modo coerente:
- `requirements.txt` rimosso `aiofiles` (inutilizzato), versioni pinneggiate su quelle verificate nell'ambiente di lavoro (fastapi 0.139, pydantic 2.13, PyMuPDF 1.28, sentence-transformers 5.6, ecc.).
- `Dockerfile` → `python:3.14-slim` + `requirements.txt` + install `aeon_core`.
- `pyproject.toml` → `target-version = "py314"`.
- CI → Python 3.14 e soglia coverage allineata a 60% (come `pyproject.toml`).

### 11.11 — Frontend: Stato Globale Duplicato

**Problema:**
- `cognitiveStore.ts` (Zustand) tiene stato cognitivo.
- `AeonInterface.tsx` fa polling `/api/v1/aeon/cognitive_state` ogni 5s.
- `CognitiveStateDashboard.tsx` fa lo stesso polling indipendentemente.
- Nessuna sincronizzazione: componenti diversi possono avere stato diverso.

**Rischio:**
- Richieste duplicate al backend.
- UI inconsistente tra tab.

**Soluzione:**
```
1. Centralizzare tutto il polling nello store Zustand
2. Store come unico source of truth
3. Componenti subscribono a slice dello store
4. Refresh collettivo: polling unico che aggiorna tutto
```

### 11.12 — Sicurezza

**Problema:**
- CORS: `*` (qualsiasi origine).
- Nessuna autenticazione/authorization.
- Endpoint `POST /api/v1/reset` senza protezione.
- File upload API senza limiti di dimensione o validazione tipo.
- Web scanner accede a URL arbitrari (SSRF risk).

**Rischio:**
- Chiunque sulla rete locale può resettere il sistema.
- Upload di file dannosi (no type validation).
- Server usato come proxy per scan di rete interna (SSRF).

**Soluzione:**
```
1. Autenticazione: API key o token JWT (anche per ambiente locale)
2. CORS ristretto a origini specifiche
3. Rate limiting più stretto su POST/reset
4. Validazione file upload: tipo, dimensione, antivirus scan
5. Web scanner: whitelist domini, timeout, max depth
```

---

## Summary Metrics

| Metrica | Valore |
|---|---|
| Backend Python files | ~478 (escluso `.venv`/`__pycache__`) |
| Backend lines of code | ~128,000 (di cui ~19,000 test) |
| Core engine modules | 87+ |
| API endpoints | ~670 |
| Frontend components | 48+ |
| Frontend lines of code | ~30,000 |
| Test files (backend) | 89 |
| Test files (frontend) | 5 |
| Total lines | ~158,000 |
| Languages | TypeScript, Python |
| Database | JSON (state) + SQLite (observatory, rate-limit) |
| ML model | sentence-transformers (fallback TF-IDF) |
| 3D engine | Three.js via React Three Fiber |

---

*Analysis generated on 2026-07-19. The platform is in active development with a monolithic→modular transition in progress.*

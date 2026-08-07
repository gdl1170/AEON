# Changelog

## Knowledge Pipeline Migration (FASE 5.2–5.18)

### Aggiunto
- **Knowledge Pipeline** completa: CandidateStore → ValidationPipeline → KAE →
  Knowledge Graph → KnowledgeState → Memory Promotion.
- **CandidateStore** (`core/candidate_knowledge.py`): contenitore candidati.
- **ValidationPipeline** (`core/validation_pipeline.py`): validazione con
  provenance e idempotenza.
- **KAE** (`core/knowledge_acquisition_engine.py`): acquisizione fatti nel KG.
- **KnowledgeState** (`core/knowledge_state.py`): unica autorità del
  consolidamento (Consolidated ≠ high confidence).
- **Feature flags** a default OFF per ogni migrazione:
  `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED`, `KNOWLEDGE_PIPELINE_MEMORY_ENABLED`,
  `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED`,
  `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED`,
  `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED`.
- **Router gate**: `file_knowledge_router`, `cognitive_memory_router`,
  `conversation_knowledge_router`, `kg_authority_router`,
  `memory_promotion_router`.
- **Shadow mode** (FASE 5.8): esecuzione senza side effect + evidenze.
- **Pilot** (FASE 5.6/5.9): allowlist domini, metriche, rollback.
- **Rollout controller** (FASE 5.17): modalità LEGACY/SHADOW/PILOT/ROLLOUT_5…100,
  decisioni CONTINUE/HOLD/ROLLBACK/READY_NEXT_STAGE/BLOCKED.
- **Audit append-only e hash-only** (FASE 5.16/5.17): nessun payload memorizzato.
- **Release candidate validation** (FASE 5.18): modulo read-only
  (`core/fase518.py`) con repository audit, build verification, checklist e
  decisione finale READY_FOR_PUBLICATION / NEEDS_REVIEW / BLOCKED.
- Moduli FASE 5.2–5.18 in `core/fase5*.py` con test dedicati in
  `tests/test_fase5*.py`.

### NON modificato
- Schema, persistence, API, modelli.
- Comportamento runtime legacy (tutte le flag OFF di default).
- CandidateStore, ValidationPipeline, KAE, KnowledgeState,
  cognitive_memory_controller, conversation_learning, semantic_learning_layer,
  cognitive_learning_controller, evolutionary_memory, web_files.

### Compatibilità
- Comportamento legacy conservato byte-per-byte con flag OFF.
- Regressione invariata dal baseline 5.10 (44 failure pre-esistenti, nessuna
  nuova).
- FASE 5.16 certificata: 0 unsafe, 0 unknown, coverage 100%.

### Rollback
- Rollback = cambio modalità (mai perdita di dati).
- Disattivare le flag ripristina il comportamento legacy.
- `KnowledgeRollbackController.rollback_to_legacy()` riporta a LEGACY.
- Guida: `docs/rollback_guide.md`.

### Feature Flag
- Ogni flag default OFF; nessun rollout automatico; mai ROLLOUT_100 di default.
- `feature_flags_under_control()` verifica lo stato OFF.
- Dettaglio: `docs/feature_flags.md`.

## v1.1.0 (2026-07-12)

### Added
- **Ontology Engine** (`core/ontology_engine.py`): entity/concept/relation types, semantic path finding, transitive inference, hierarchy
- **Enhanced Knowledge Graph** (`core/enhanced_knowledge_graph.py`): 7 relation categories, path/subgraph/hierarchy queries, statistics
- **Procedural Memory** (`core/procedural_memory.py`): parameterized procedures with steps, execution tracking, semantic search
- **Adaptation Tracker** (`core/adaptation_memory.py`): evolutionary lineages, fitness scoring, automatic low-fitness pruning
- **Reasoning Engine** (`core/reasoning_engine.py`): 6 reasoning types — deductive, inductive, analogical, causal, temporal, transitive — with explanation tracing
- **Attention Mechanism** (`core/attention_mechanism.py`): focus with salience/decay, bottom-up/top-down signals, novelty detection, attention modes
- **Simulation Engine** (`core/simulation_engine.py`): 4 simulation types — procedural, predictive, what-if, counterfactual — with accuracy tracking
- **Meta-Cognitive Monitor** (`core/meta_cognitive_monitor.py`): CognitiveObservation, 7 bias types, health scoring, automatic mitigations
- **Value System** (`core/value_system.py`): 10 value dimensions, outcome evaluation, ethical constraints, weight learning
- **Goal Generator** (`core/goal_generator.py`): auto-generated goals from curiosity, priority/dependency chains, progress tracking
- **Executive Decision Engine** (`core/executive_decision_engine.py`): multi-option evaluation with value system, confidence scoring, outcome tracking
- **Creative Synthesis** (`core/creative_synthesis.py`): combinatorial and analogical idea generation, novelty/coherence scoring, fitness-based pruning
- **Social Cognition** (`core/social_cognition.py`): Theory of Mind mental models, social signals, belief inference and update
- **Narrative Identity** (`core/narrative_identity.py`): SelfNarrative chapters, IdentityTrait evolution, auto-composed identity summary
- **Cognitive Economy** (`core/cognitive_economy.py`): per-module resource allocation, request/release, priority-based rebalancing
- **Global Workspace** (`core/global_workspace.py`): WorkspaceContent with salience, GlobalBroadcast, integration level, capacity-limited pruning
- **AEON Evolution Observatory**:
  - `core/evolution_event_collector.py`: EvolutionEvent with 30+ EventType, publish/subscribe event bus, query by type/component/time
  - `core/observatory.py`: AEONObservatory — CEI (Cognitive Evolution Index) with 8 weighted dimensions, HealthIndicator (10 metrics), ComponentTrajectory with trend, StateSnapshots, heat map, knowledge provenance explorer
  - API: 20+ observatory endpoints (`/observatory/state`, `/cei`, `/timeline`, `/health`, `/metrics`, `/trajectories`, `/heatmap`, `/provenance`, `/snapshots`)
  - Frontend: EvolutionObservatoryDashboard with CEI radar chart, health indicators, event timeline, heat map, trajectories, system overview
- Persistence: all 16 new modules serialized via `save_state`/`load_state` in `persistence.py`
- State manager: AEONState extended from ~45 to ~68 modules
- REST API: ~170+ total endpoints (was ~100)
- Frontend: 16 dashboard tabs (was 15) — new Observatory tab

### Changed
- Architecture: expanded from 3 cognitive layers to 5 (added Meta-Cognitive Control + Evolution Observatory layers)
- Persistence: `save_state`/`load_state` now support 15+ additional module parameters
- Frontend tab count: 15 → 16 tabs

### Fixed
- Frontend: Memory tab restored after navigation refactor (was missing from nav array)

## v1.0.0 (2026-07-11)

### Added
- Core neural engine with 64-dim neuron vectors, Hebbian plasticity, utility-based pruning
- 9 neuron specializations: general, memory, self, concept, language, attention, motor, reasoning, simulation
- Cognitive runtime with 2s tick cycle and 60s evolution cycle
- Multi-module cognitive pipeline: reasoning (deduction/induction/comparison/analogy), simulation, curiosity, reflection, planning, world modeling
- Language acquisition engine with vocabulary, grammar, semantic evolution, multilingual mapper
- Concept space with emergence, abstraction, categorization, analogies
- Reality alignment with hypothesis testing, epistemic control, observation recording
- Cognitive validation framework with session-based health scoring, regression detection, evolution metrics
- Web scanner with 12-country source support, custom URL scraping, configurable scheduling
- File parser supporting PDF, DOCX, ODT, CSV, JSON, IPYNB, code, markup — no size limit
- 3D neural network visualization (Three.js / R3F)
- Frontend with 15 dashboard tabs: AEON, Evolution, Cognitive, Life, Language, Concepts, Reality, Substrate, CogState, Memory, Network 3D, Validation, Web Scan, Files, How To
- Self-training mode (auto-train on 700 questions across 7 cognitive dimensions)
- i18n support: Italian (default) and English
- Atomic JSON persistence with automatic backup recovery (every 3s)
- REST API with ~100+ endpoints
- 247+ automated tests
- Docker support (docker-compose)
- CI/CD via GitHub Actions (ruff, mypy, pytest, coverage)

### Changed
- Logo redesign: animated SVG with glow, A-frame, pulsing center, orbital arcs
- Demo dataset generation removed in favor of live web scanning + file uploads
- n8n dependency removed — fully self-contained

### Fixed
- Persistence: web scanner and file upload data survives resets
- Logo visibility on landing page (resolved Next.js cache corruption)

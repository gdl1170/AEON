# Architecture

AEON is a **self-organizing, evolutionary cognitive system** built as a dynamic neural network. Cognition emerges from the interaction of ~90+ software modules wired together through a singleton state manager.

## High-Level Flow

```
Input → Embedding → Neural Activation → Memory Retrieval →
Multi-Module Pipeline → Response Synthesis → Evaluation →
Meta-Network Decision → Learning/Pruning → Identity Update → Persistence
```

## Core Loop (`POST /api/v1/ask`)

1. **Embed** — text → 384-dim vector via SentenceTransformers
2. **Activate** — top-10 neurons by cosine similarity × utility; 3-layer recurrent activation
3. **Retrieve** — fetch similar memories (ephemeral + consolidated)
4. **Pipeline** — reasoning, simulation, language cognition, autonomy, curiosity
5. **Synthesize** — structured response with conclusion, confidence, steps, alternatives
6. **Evaluate** — error, doubt, consistency scores
7. **Meta-Network** — `C_h(t) = E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1`
8. **Learn** — if C_h > 0.15: budget allocation, new neuron (embedding × 0.7 + noise), connect to 4 most similar
9. **Prune** — neurons with utility < 0.02 and age > 30s (min 8 kept)
10. **Update** — identity drift: `I(t+1) = (1−μ)·I(t) + μ·Z(t)`
11. **Persist** — atomic write every 3s via `persistence.py`

## Runtime Cycles

| Cycle | Interval | Action |
|---|---|---|
| `_tick()` | 2s | Scheduler cycle, message bus, thought engine, sleep mode manager |
| `_evolution_cycle()` | 60s | Neural specialization, plasticity adapt/prune/create, reality alignment, concept formation |
| `periodic_save_loop()` | 3s | Atomic JSON save to `state.json` |

## Neuron Model

Each neuron is a micro-cognitive unit:

```
Neuron {
  id: str
  internal_state: np.ndarray[64]    // learned pattern vector
  weight: float                      // global importance
  confidence: float                  // self-assessed reliability
  specialization: str                // 1 of 9 types
  connections: list[Connection]      // synaptic links (weight + strength)
  activation_count: int              // times activated
  energy: float                      // depletion/recovery
  sleep_mode: enum                   // active / sleep / learning
  plasticity: float                  // learning rate
  utility: float                     // fitness for pruning
  age: float                         // seconds since creation
}
```

## Specialization Engine (`_classify_by_pattern`)

Neurons are classified into 9 types during the 60s evolution cycle:

| Type | Criteria |
|---|---|
| memory | connections > 10 AND activation_count > 20 |
| self | activation_count > 8 AND confidence > 0.48 |
| concept | confidence > 0.58 |
| language | confidence > 0.54 |
| attention | connections < 3 |
| motor | activation_level > 0.35 |
| reasoning | connections > 1 |
| simulation | activation_level > 0.15 AND confidence > 0.4 |
| general | fallback |

## State Manager

`AEONState` is a singleton holding ALL modules:

- `engine` — CognitiveEngine (neural core)
- `memory` — EvolutionaryMemory (ephemeral + consolidated)
- `learning_engine` — LearningEngine
- `meta_network` — MetaNetwork
- `error_evaluator` — ErrorEvaluator
- `budget_manager` — BudgetManager
- `identity` — IdentityModule
- `state` — time tracker / aggregator
- `reasoning` — ReasoningModule
- `simulation` — SimulationModule
- `autonomy` — AutonomyModule
- `exploration` — ExplorationModule
- `progression` — ProgressionModule
- `self_model` — SelfModel
- `goal_manager` — GoalManager
- `world_model` — WorldModel
- `curiosity` — CuriosityEngine
- `motivation` — MotivationModule
- `reflection` — ReflectionModule
- `knowledge_validation` — KnowledgeValidationEngine
- `truth_engine` — TruthEngine
- `coherence` — CoherenceEngine
- `stability` — StabilityEngine
- `maturity` — MaturityEngine
- `time_engine` — TimeEngine
- `experience` — ExperienceEngine
- `web_scanner` — WebScanner (custom_urls, scan_history, topics, schedule)
- `file_parser` — FileParser (files, upload_dir)
- `language_acquisition` — LanguageAcquisitionEngine
- `language_state` — LanguageState
- `concept_space` — ConceptSpace
- `internal_representation` — InternalRepresentationEngine
- `multilingual_mapper` — MultilingualMapper
- `semantic_language_engine` — SemanticLanguageEngine
- `language_evolution_state` — LanguageEvolutionState
- `reality` — RealityAlignment
- `concept_engine` — ConceptFormationEngine
- `substrate` — AEONNeuralState
- `communication` — CommunicationAPI
- `plugins` — PluginRegistry
- `validation_framework` — CognitiveValidationFramework
- `ontology_engine` — OntologyEngine
- `knowledge_graph` — EnhancedKnowledgeGraph
- `procedural_memory` — ProceduralMemory
- `adaptation_tracker` — AdaptationTracker
- `reasoning_engine` — ReasoningEngine
- `attention_mechanism` — AttentionMechanism
- `simulation_engine` — SimulationEngine
- `meta_cognitive_monitor` — MetaCognitiveMonitor
- `value_system` — ValueSystem
- `goal_generator` — GoalGenerator
- `executive_decision_engine` — ExecutiveDecisionEngine
- `creative_synthesis` — CreativeSynthesis
- `social_cognition` — SocialCognition
- `narrative_identity` — NarrativeIdentity
- `cognitive_economy` — CognitiveEconomy
- `global_workspace` — GlobalWorkspace
- `observatory` — AEONObservatory
- `event_collector` — EvolutionEventCollector

## Frontend (25 components)

| Component | Tab | Data Source |
|---|---|---|
| AeonInterface | AEON | `/api/v1/ask`, `/api/v1/aeon/*` |
| CognitiveDashboard | Cognitive | `/api/v1/cognitive` |
| CognitiveLifeDashboard | Life | `/api/v1/runtime/state` |
| CognitiveEvolutionDashboard | Evolution | `/api/v1/evolution` |
| LanguageEvolutionDashboard | Language | `/api/v1/language/*`, `/api/v1/semantic-language/*` |
| ConceptEvolutionDashboard | Concepts | `/api/v1/concept/*` |
| RealityAlignmentDashboard | Reality | `/api/v1/reality/*`, `/api/v1/hypothesis/*` |
| NeuralSubstrateDashboard | Substrate | `/api/v1/substrate/state` |
| MemoryView | Memory | `/api/v1/memory` |
| CognitiveStateDashboard | CogState | `/api/v1/state` |
| NeuralNetwork3D | Network 3D | `/api/v1/network` |
| ValidationDashboard | Validation | `/api/v1/knowledge-validation/*` |
| WebScanner | Web Scan | `/api/v1/web/*` |
| FileUploader | Files | `/api/v1/files/*` |
| HowTo | How To | static content |
| EvolutionObservatoryDashboard | Observatory | `/observatory/*` (CEI, health, timeline, heatmap, trajectories) |

## Data Flow

```
Browser ←→ Next.js (SSR/CSR) ←→ FastAPI (REST) ←→ Python Modules ←→ state.json
                                          ↕
                                    SentenceTransformers (384-dim)
```

## Key Mathematical Model

```
S(t+1) = F(S(t), X(t), E(t), D(t), σ(t), C_h(t), B(t))

S(t)     = system state (neurons, connections, confidence)
X(t)     = input embedding (384-dim)
E(t)     = response error (1 − internal consistency)
D(t)     = doubt ∈ [0,1] (confidence gap + error history)
σ(t)     = evolutionary stress (error change speed)
C_h(t)   = change index (0=none, 1=transformation)
B(t)     = available computational budget
```

## Persistence

- **Format**: JSON (`state.json`)
- **Frequency**: every 3s + on mutation
- **Safety**: atomic write (`.tmp` → `os.replace`), automatic `state.json.bak.*`, max 5 backups
- **Recovery**: validates JSON on load, falls back to latest backup if corrupted
- **Size**: ~442KB (compressed neural state)

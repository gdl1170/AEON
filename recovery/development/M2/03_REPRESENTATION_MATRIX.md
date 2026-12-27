# M2 — 03_REPRESENTATION_MATRIX.md

## MATRICE DELLE RAPPRESENTAZIONI (STEP 2 del Master Prompt)

> Mappa delle strutture che rappresentano i concetti, con giudizio
> semantico: realmente differenti / duplicati / viste derivate / legacy /
> incompatibili.

---

## 1. Strutture che rappresentano "knowledge node"

| Struttura | File | Campi chiave | Giudizio |
|---|---|---|---|
| `GraphNode` | `core/enhanced_knowledge_graph.py:60` | id, label, node_type, embedding, confidence, source, verified, facts, sources | **canonica** (KG) |
| `KnowledgeNode` | `models/state.py:367` | id, content, status(KnowledgeStatus), truth(TruthValue), time_data, sources, category, parent_id | **vista derivata** (knowledge_validation) |
| `KnowledgeObject` | `core/knowledge_object.py:18` | id, title, category, domain, concepts, relations, consolidation, state, level | **duplicato concettuale** (store vuoto) |
| `KnowledgeFact` | `core/knowledge_facts.py` | content, kind(KIND_FACT/INFERENCE/HYPOTHESIS), confidence, sources, premises, rules, Provenance | **canonica** (fatti) |

## 2. Strutture che rappresentano "cognitive object"

| Struttura | File | Giudizio |
|---|---|---|
| `CognitiveObject` (v1) | `aeon_core/cognitive_object.py:49` | modello concettuale non wired |
| `CognitiveObject` (v2) | `aeon_core/models/cognitive_object.py:72` | **incompatibile** con v1 (ObjectType/RelationType diversi) |
| `InternalSymbol` | `core/internal_representation.py:12` | rappresentazione interna compressa |

**Giudizio**: le due varianti `CognitiveObject` in `aeon_core/` sono
**duplicati incompatibili**. Nessuna delle due è wired nella pipeline
cognitiva backend (la pipeline usa `CandidateKnowledge` e `GraphNode`).
Non eliminate in M2.

## 3. Strutture che rappresentano "fact"

| Struttura | File | Giudizio |
|---|---|---|
| `KnowledgeFact` | `core/knowledge_facts.py` | **canonica** |
| `GraphEdge` kind="fact" | `core/enhanced_knowledge_graph.py:123` | **canonica** (KG) |
| `CandidateKnowledge` (SPO) | `core/candidate_knowledge.py:80` | **pre-fact** (candidate) |

## 4. Strutture che rappresentano "concept"

| Struttura | File | Giudizio |
|---|---|---|
| `concept_formation.concepts` | state.json | rappresentazione concetti emersi |
| `ontology_engine.nodes` | state.json | nodi ontologici |
| `GraphNode` node_type | KG | nodi di conoscenza |

**Giudizio**: concetti distinti da knowledge nodes (I-07: KG ≠ source of
truth dell'intero stato cognitivo).

## 5. Strutture che rappresentano "memory item"

| Struttura | File | Giudizio |
|---|---|---|
| `EvolutionaryMemory.ephemeral` | `core/evolutionary_memory.py` | **canonica** (dinamica) |
| `EvolutionaryMemory.consolidated` | id. | **canonica** (stato cognitivo) |
| `EvolutionaryMemory.historical` | id. | **canonica** (secondaria) |
| CMC `_semantic/_episodic/_concept_store` | `core/cmc_models.py` | **canonica** (stato mnestico) |
| `EpisodicMemory.events` | `core/episodic_memory.py` | **canonica** |
| `ReasoningMemory.entries` | `core/reasoning_memory.py` | **canonica** |
| `LocalMemory` | `core/local_memory.py` | vista locale |

## 6. Strutture che rappresentano "candidate"

| Struttura | File | Giudizio |
|---|---|---|
| `CandidateKnowledge` + `CandidateKnowledgeStore` | `core/candidate_knowledge.py` | **unica, canonica** |
| `abstract_reasoning_layer` (ARL) relazioni | `core/abstract_reasoning_layer.py` | viste di lavoro per candidati |

## 7. Strutture che rappresentano "cognitive state"

| Struttura | File | Giudizio |
|---|---|---|
| `SystemState` | `models/state.py:494` / state.json `system_state` | **canonica** (operativo) |
| `KnowledgeLevel` | `core/cognitive_state_model.py:33` | **canonica** (livello conoscenza) |
| `ConfidenceVector` | `core/cognitive_state_model.py:166` | **canonica** (F2) |
| `CognitiveKnowledgeState` | `models/state.py` | vista derivata |
| `CognitiveStateAnalyzer` | `core/cognitive_state_analyzer.py` | analizzatore |

## 8. Strutture che rappresentano "knowledge state"

| Struttura | File | Giudizio |
|---|---|---|
| `KnowledgeState` + `KnowledgeStateBuilder` | `core/knowledge_state.py` | **unica, read-only** |
| `CognitiveKnowledgeState` | `models/state.py` | vista parallela (naming da disambiguare) |

**Giudizio**: `KnowledgeState` (core) e `CognitiveKnowledgeState`
(models) hanno nomi affini ma semantiche diverse. Gap di naming registrato.

## 9. Strutture legacy / dead

| Struttura | Giudizio |
|---|---|
| `api/routes.py` (4591 righe) | **DEAD** (mai importato, shadowed dal pacchetto) |
| `legacy_router` da `api/_routes_legacy.py` | **LEGACY** (esposto `include_in_schema=False`) |
| `aeon_core/cognitive_object.py` v1 | **DUPLICATED** (non wired) |
| `aeon_core/models/cognitive_object.py` v2 | **DUPLICATED** (incompatibile, non wired) |

## 10. Conclusione

- Nessuna eliminazione in M2.
- I duplicati sono registrati con piano di migrazione futuro.
- La pipeline cognitiva reale usa: `CandidateKnowledge` → `ValidationResult`
  → KAE → `GraphNode`/`GraphEdge`.

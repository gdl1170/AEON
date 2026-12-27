# PHASE 3 — STEP 9: KNOWLEDGE REPRESENTATION CONVERGENCE

Date: 2026-08-14

## Objective
Inventory all parallel knowledge-node representations, select ONE canonical based on real code, without deleting legacy models before migrating consumers.

## Full inventory (13 representations)

### Persisted
| Representation | File | Key fields | Writer | Storage | Class |
|---|---|---|---|---|---|
| **GraphNode** | enhanced_knowledge_graph.py:60 | id,label,node_type,embedding,facts,sources,verified,consolidation_score | **only KAE/authorized_write** | state.json `knowledge_graph` | **CANONICAL** |
| CandidateKnowledge | candidate_knowledge.py:80 | SPO triple,state,provenance,confidence | KAE submit | `candidate_knowledge` | ADAPTER (pre-KG) |
| KnowledgeObject | knowledge_object.py:18 | title,domain,concepts,consolidation | DomainKnowledge (gated on KG verified) | `knowledge_object_store` | ADAPTER/LEGACY (report) |
| FormedConcept | concept_formation_engine.py:15 | label,embedding,properties | ConceptLearning/ConceptEmergence | `concept_formation` | CONCEPT FEEDER (→KG+ontology) |
| OntologyNode | ontology_engine.py:85 | name,node_type,kind,embedding | concept_learning, cognitive_learning_controller | `ontology_engine` | PARALLEL (no write guard) |
| KnowledgeItem | evolutionary_memory.py:104 | content,embedding,verified,knowledge_state | memory stores | `evolutionary_memory` | DERIVED/LEGACY (memory) |
| KnowledgeNode | models/state.py:367 | content,status,truth,sources | **only tests** (KnowledgeValidationEngine) | NOT persisted | LEGACY/DEAD |
| (aeon_core CognitiveObject) | aeon_core/models/cognitive_object.py:72 | object_id,label,vector,knowledge_level | aeon_core | aeon_core only | PARALLEL LIBRARY |

### In-memory only (not persisted)
| Representation | File | Class |
|---|---|---|
| ConceptNode (language) | models/language_models.py:217 | PARALLEL |
| ConceptNode (engine) | core/concept_space_engine.py:11 | PARALLEL |
| DynamicConcept | core/dynamic_concept_space.py:12 | PARALLEL |
| ConceptNode (semantic) | core/semantic_graph.py:12 | PARALLEL |
| InternalSymbol | core/internal_representation.py:12 | DERIVED |

## Canonical selection
**`GraphNode` (EnhancedKnowledgeGraph)** is the single canonical "consolidated knowledge" representation. Justification (all code-verified):
1. **Sole write-guarded** store: `_check_write` (enhanced_knowledge_graph.py:204) → KAE `is_write_authorized` → only KAE/`authorized_write()` may mutate.
2. **Only target of validated candidates**: `KAE._consolidate` (knowledge_acquisition_engine.py:576) is the only code path that mutates KG from a candidate.
3. **Declared "the only semantic memory"** (evolutionary_memory.py:556-558, 647-649, 661-662).
4. **Single read source of truth** (`KnowledgeQueryService`, knowledge_query_service.py:1-16).
5. Persisted/restored under `knowledge_graph` key.

## Duplication findings (NOT migrated — out of scope per §28)
- **4 in-memory concept stores** (language ConceptNode, concept_space_engine, DynamicConcept, semantic_graph) are parallel duplicates never linked to KG and never persisted. Consumers exist but none are KG-related → documented, left untouched.
- **concept_formation** writes the SAME label to BOTH ontology and KG (`concept_learning_engine.py:482,506-535`) → one concept = 2 persisted copies (GraphNode + OntologyNode) with no reconciliation. This is a genuine architectural duplication, but migrating it requires touching concept_learning_engine, ontology consumers, kacf, and cognitive_learning_controller — a large change. **Documented as REMAINING GAP (NOT FIXED)**, not speculative refactor.
- **OntologyEngine has NO write guard** (verified: no `_check_write`). It is a parallel store, not the canonical KG; KG bypass is already prevented by the GraphNode guard. Its lack of guard is acceptable because it is NOT the canonical knowledge store — but documented.

## Conclusion
- Canonical knowledge representation: **GraphNode** (confirmed).
- No new model introduced. No legacy model deleted (consumers not all migrated).
- Duplications documented as remaining gaps for a future phase.
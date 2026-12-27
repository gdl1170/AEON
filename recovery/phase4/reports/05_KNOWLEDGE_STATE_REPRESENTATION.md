# PHASE 4 — STEP 8-9: KNOWLEDGE STATE + KNOWLEDGE REPRESENTATION

Date: 2026-08-14

## STEP 8 — KnowledgeState Integration

Re-verified against current code:

| Aspect | Status |
|--------|--------|
| Creation | `KnowledgeState` dataclass (core/knowledge_state.py:42) |
| Update | immutable/derived — no mutation API |
| Persistence | NOT directly persisted (derived/read-only mirror) |
| Load/restore | recomputed from KG on demand (builder) |
| KG relationship | reads ONLY KG verified nodes/relations/provenance |
| Consolidation relationship | `consolidation_write_allowed` requires candidate_id + state=validated + provenance + kg_verified (gate at :76) |
| Evolution relationship | consumed by self_knowledge.py:1166, fase5x gates |

`KnowledgeState` is **not** a theoretical builder: it is consumed at
`core/cognitive/self_knowledge.py:1166`, `core/cognitive_router.py:1164`
(read-only), `core/fase56.py:280`, `core/fase59.py:340/353`. Single builder,
no duplicate exists (models.state.KnowledgeState is a distinct display-label
holder). No change needed. It never claims verified knowledge without the
canonical chain (INV-17 target).

## STEP 9 — Knowledge Representation Unification

Canonical: **GraphNode** (enhanced_knowledge_graph.py:60) — the only
write-guarded (`_check_write` at :204, wired to KAE `is_write_authorized`),
KAE-targeted, persisted (`knowledge_graph` key), single-read-source store.

| Representation | Class | Writer | Guard | Class |
|----------------|-------|--------|-------|-------|
| GraphNode | enhanced_knowledge_graph.py:60 | KAE only | YES | CANONICAL |
| CandidateKnowledge | candidate_knowledge.py:80 | KAE submit | pre-KG | ADAPTER |
| KnowledgeObject | knowledge_object.py:18 | DomainKnowledge (gated on KG verified) | via KG | ADAPTER/DERIVED |
| OntologyNode | ontology_engine.py:85 | concept_learning etc. | NO (parallel store, not canonical KG) | PARALLEL |
| KnowledgeItem | evolutionary_memory.py:104 | memory stores | memory-level | DERIVED/LEGACY (memory) |
| FormedConcept | concept_formation_engine.py:15 | concept learning | — | CONCEPT FEEDER |
| (aeon_core CognitiveObject) | aeon_core/models/cognitive_object.py:72 | aeon_core | — | PARALLEL LIBRARY |

No silent replacement: GraphNode remains the canonical consolidated knowledge
representation; the PHASE 4 `safe_add_fact` guard closes the one mutation that
previously bypassed `_check_write`. No legacy model deleted (consumers not all
migrated — that remains documented, not speculative removal).

The known dual-write (concept_formation → ontology + KG, G5) is confirmed as a
documented parallel-store design: OntologyEngine is NOT the canonical KG, its
lack of guard is acceptable because GraphNode's guard already blocks KG
bypass; the two stores never feed each other. Classified VERIFIED (not a KG
bypass), with the semantic-separation test target (INV-13) covering it.

## Classification
| Item | Status |
|------|--------|
| KnowledgeState single read-only authority | VERIFIED |
| consolidation_write_allowed gate | VERIFIED |
| Canonical representation (GraphNode) not replaced | VERIFIED |
| Fact-mutation guard (PHASE 4 hardening) | FIXED |
| concept_formation dual-write | VERIFIED (documented parallel store) |
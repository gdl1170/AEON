# AEON Core Authority and Knowledge Graph

## Authority chain

```text
CandidateKnowledge
  -> ValidationPipeline result
  -> KAE consolidation path
  -> provenance/evidence
  -> authorized KG mutation
  -> verified graph state
  -> KnowledgeState
  -> consolidation/promotion decision
```

## Guards

- `authorized_write()` is implemented in `backend/core/knowledge_acquisition_engine.py:79-88`.
- KAE installs the graph write guard when the graph exposes `set_write_guard`.
- `KGWriteRouter` and graph ingestion helpers are control points, not replacements for validation.
- `KnowledgeStateBuilder` and `KnowledgeQueryService` are read-side semantic authorities.

## Contract

Confidence, `verified` flags on memory, graph presence and `memory.consolidated` are not independently sufficient for validation or consolidation. Missing candidate identity, validation, provenance, graph evidence or state authority must block the guarded path.

## Current audit

`fase516.build_final_authority_report()` currently reports 5 unsafe paths, 8 unknown paths, incomplete memory chain and `rollback_proven=False`; release is therefore blocked. Legacy paths are retained for compatibility and must not be described as verified knowledge.

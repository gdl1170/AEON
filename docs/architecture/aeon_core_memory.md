# AEON Core Memory and KnowledgeState

## Separation

```text
experience / observation -> candidate evidence -> validation -> KAE -> verified KG -> KnowledgeState -> promotion
```

`CognitiveMemoryController`, `EvolutionaryMemory`, episodic memory and conversation learning store experience and state. Their routers distinguish legacy and knowledge modes. Memory can contain unvalidated observations, hypotheses and legacy items.

`KnowledgeState` is the semantic authority for consolidation. `KnowledgeStateBuilder` reads sanctioned candidate/graph inputs and must not use memory confidence or `KnowledgeObject.consolidation` as a validation substitute. `KnowledgeQueryService.aggregate()` exposes read-only axes and keeps `validated <= candidates`, `acquired <= validated` and `consolidated <= acquired` where the complete chain is required.

## Current limitation

The repository still contains legacy compatibility paths and FASE 5.16 reports incomplete memory authority. Do not infer production readiness from memory contents alone.

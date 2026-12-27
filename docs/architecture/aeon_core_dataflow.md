# AEON Core Dataflow

## Canonical knowledge path

```text
source
  -> API/file/web/conversation router
  -> parser and understanding
  -> extraction signals
  -> CandidateKnowledgeStore
  -> ValidationPipeline
  -> VALIDATED candidate
  -> KnowledgeAcquisitionEngine
  -> authorized_write / KGWriteRouter
  -> verified KG node/edge + provenance
  -> KnowledgeStateBuilder / KnowledgeQueryService
  -> memory promotion when evidence allows
  -> reasoning and evolution
  -> new experience/signals
```

## Important flow differences

- File upload: `backend/api/routes/web_files.py` has both a router-backed knowledge branch and an explicit legacy branch.
- Web ingestion: fetched content and statements can create candidates, but rejected web candidates must not be presented as validated knowledge.
- Conversation learning: `conversation_learning.py` uses a migration router; OFF preserves legacy behavior.
- Evolution and reasoning: produce observations, hypotheses and signals; they must re-enter candidate/validation before authoritative acquisition.
- Legacy import engine: `aeon_core/import_engine/document_parsers.py` parses documents but parsing is not validation.

## Metric semantics

`KnowledgeQueryService.aggregate()` is the read model for candidate/KG axes. Extractor concepts are signals unless the authoritative stores prove a later state. Memory counts are diagnostic and cannot substitute for candidate or KnowledgeState counts.

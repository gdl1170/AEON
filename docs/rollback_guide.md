# FASE 5.18 — Rollback Guide

## Principles
- Every migration is flag-gated; the default is LEGACY (all flags OFF).
- Rollback is a mode-only change: it never deletes documents, memory, KG
  nodes or knowledge-state data.

## Steps
1. Verify every sanctioned router flag is OFF:
   - `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_MEMORY_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED=0`
   - `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED=0`
2. Confirm the 5.17 rollout controller is in LEGACY mode
   (`KnowledgeRolloutController().mode == "LEGACY"`).
3. Use `KnowledgeRollbackController.rollback_to_legacy(controller)` to return
   to LEGACY from any stage.
4. Re-run the 5.16 authority audit; it must report 0 unsafe and 0 unknown.
5. Re-run the backend regression; the failure count must be identical.

## Guarantees
- Rollback never changes runtime behaviour beyond disabling the migration
  flag; legacy behaviour is retained byte-for-byte.

# AEON — Pipeline Documentation

Describes the code that exists. Source of truth for ingestion:
`docs/knowledge_pipeline.md`. This file documents the response path and the
contract that binds the two.

## Ingestion (knowledge)

```
document
  → extract                    core/knowledge_extraction.py (producer canonico)
  → CandidateStore             core/candidate_knowledge.py
  → ValidationPipeline         core/validation_pipeline.py
  → KnowledgeAcquisitionEngine core/knowledge_acquisition_engine.py
  → KnowledgeGraph             core/enhanced_knowledge_graph.py
  → KnowledgeState             core/knowledge_state.py
  → Memory promotion           flag-gated, default OFF
```

Authority rules: only KAE consolidates; HTTP writes go through
`submit_candidate` + `validate_candidate`; `graph_ingestion.py` is a low-level
helper with whitelisted callers only (`INV-11`).

## Response (`/ask`)

```
POST /api/v1/ask                      api/routes/ask.py  (adapter)
  ├─ response cache (embedding + live knowledge fingerprint)
  ├─ slash commands (/sources, /reprocess)
  ├─ CognitiveQueryRouter.route()     core/cognitive_query_router.py
  │    └─ COMPUTATIONAL → deterministic answer, returns immediately
  └─ AskApplicationService.run()      core/application/ask_service.py
       ├─ InteractionStage            experience object, transparency
       ├─ RetrievalStage              embedding, memory, novelty, question type
       ├─ CognitiveCoreStage          CognitiveRouter.process() once
       ├─ ObservabilityStage          metrics, cognitive cycle, MCRL
       ├─ ModuleOrchestrator          reasoning, simulation, evaluator, language
       ├─ ResponsePipeline            argumentation plan, validation, synthesis
       ├─ ResponseAssembly            CRE id, knowledge reuse, payload
       └─ AnswerComposer.finalize()   flags, metrics, R12 (flag, default OFF), cache
```

`bg_persist` runs after every request (`ask.py:981`).

## Cognitive router internals

`core/cognitive_router.py:779 process()`. Early exits in order: ethics gate →
conversational turns → domain knowledge → self-knowledge. Full pipeline otherwise:
language analysis, intent, normalisation, entities, concepts, sufficiency,
memory retrieval, KG grounding, causality, relevance filters, semantic
validation, reasoning, simulation, reflection, what-if.

## Epistemic contract

`core/pipeline/phases.py` declares 21 phases with category (`evidence` /
`advisory`), activation condition, failure policy, confidence policy, stage and
dependencies. Caps: evidence failure 0.35, advisory failure 0.60. Outcomes:
`executed`, `skipped_condition`, `skipped_dependency`, `failed`, `degraded`.
`CognitiveCoreStage` guarantees a normalised result on exception
(`response_mode=pipeline_error`, confidence 0) and reports the failure with
`degraded=True` so the cap applies.

## Where the pipelines meet (and where quality leaks)

- Ingestion produces the nodes retrieval offers; a phrase node (`che non`)
  becomes a retrievable concept and later a reasoning pattern.
- Answer events never become knowledge; candidates reach the KAE only through
  `KnowledgeState`.
- Concept admission (`ConceptValidationLayer.is_valid`) is consulted by the
  induction step of `ReasoningEngine` since `9c747f6e`.

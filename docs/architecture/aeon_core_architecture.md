# AEON Core Architecture

## Scope and source of truth

This document describes the repository as inspected on 2026-08-12. The source of truth is the current code, not prior phase narratives. Paths are relative to the repository root. The backend contains multiple current and compatibility paths; it is not a single linear pipeline.

Key implementation anchors:

- `backend/core/knowledge_acquisition_engine.py:90` — `KnowledgeAcquisitionEngine`, the write gateway.
- `backend/core/candidate_knowledge.py:80` — `CandidateKnowledge`; `:198` — `CandidateKnowledgeStore`.
- `backend/core/validation_pipeline.py` — validation statuses and pipeline.
- `backend/core/knowledge_state.py:42` — `KnowledgeState`; `:107` — `KnowledgeStateBuilder`.
- `backend/core/knowledge_query_service.py:94` — read-only aggregate adapter.
- `backend/core/enhanced_knowledge_graph.py` — graph and guarded mutations.
- `backend/core/knowledge_acquisition_engine.py:74-88` — `authorized_write` guard.
- `backend/core/fase516.py:444-533,1012-1056` — authority scanner and final report.
- `backend/core/fase517.py:1-39,58-90` — controlled rollout model.

## System formulation

AEON is a cognitive system that separates observation, extraction, candidate management, validation, authorized acquisition, graph representation, state derivation, memory and evolution:

```text
SOURCE
  -> ROUTING / INGESTION
  -> PARSING / UNDERSTANDING
  -> EXTRACTION
  -> CandidateKnowledgeStore
  -> ValidationPipeline
  -> VALIDATED candidate
  -> KnowledgeAcquisitionEngine
  -> authorized Knowledge Graph write
  -> provenance + verified graph state
  -> KnowledgeState / KnowledgeQueryService
  -> authorized consolidation or memory promotion
  -> reasoning, metacognition, evolution
  -> new signals and new acquisition
```

The required semantic separations are real design constraints, but not every legacy consumer is fully migrated:

```text
confidence != validation
verified != validated
memory != knowledge
memory.consolidated != KnowledgeState.consolidation
extracted concept != candidate
candidate != acquired knowledge
```

## Layer model

| Layer | Main implementation | Responsibility | Authority / writes |
|---|---|---|---|
| Source/input | API routes, file upload, web scan, conversation routes | Receive files, web, conversations and structured facts | Source metadata only; no authority to claim validation |
| Ingestion/routing | `file_knowledge_router.py`, `fase52.py`, conversation/memory/KG routers | Choose legacy or guarded knowledge path | Feature flags and safety decisions; may block |
| Parsing/understanding | `file_parser.py`, `aeon_core/import_engine/document_parsers.py`, language modules | Convert bytes/text into usable representations | Produces observations, not validated knowledge |
| Extraction | `knowledge_extraction.py`, concept/relation engines, `knowledge_summarizer.py` | Extract concepts, entities, relations and signals | Extraction output is signal-only unless explicitly submitted |
| Acquisition | `knowledge_acquisition_engine.py` | Submit candidates, validate, consolidate and perform authorized writes | Sole KAE write gateway for sanctioned knowledge memories |
| Candidate store | `candidate_knowledge.py` | Persist candidate facts and states | Candidate state authority; no KG writes |
| Validation | `validation_pipeline.py`, relation and quality validators | Produce pending/validated/rejected/conflicting outcomes | Only validation can create `VALIDATED` state |
| KG | `enhanced_knowledge_graph.py`, `graph_ingestion.py` | Store graph nodes/edges and provenance | Mutations guarded; KAE authorization required for sanctioned writes |
| Provenance | candidate provenance models and KAE inputs | Link source, evidence and candidate to graph result | Required evidence, not replaceable by confidence |
| KnowledgeState | `knowledge_state.py`, `knowledge_query_service.py` | Derive semantic status and consolidation authority | Sole semantic authority for consolidation state |
| Memory | `cognitive_memory_controller.py`, `evolutionary_memory.py`, episodic memory | Store experience and promote only with evidence | Memory storage is not validation authority |
| Reasoning | cognitive router, inference, causal and abstract reasoning | Query, infer, rank and formulate hypotheses | Read-only with respect to authoritative KG unless routed through KAE |
| Metacognition | self-knowledge, confidence, observatory and quality modules | Explain uncertainty, errors, metrics and limits | Must not convert metrics into authority |
| Contradiction/consistency | validation, contradiction and quality gates | Detect conflicting or low-quality information | Can reject/block; cannot validate alone |
| Event/experience | event buses, episodic memory, runtime fabric | Publish lifecycle and learning events | Events are evidence/telemetry, not validation |
| Evolution/learning | learning controllers, evolutionary memory, ACEF/KACF paths | Use experience to update strategy and produce new signals | Must re-enter acquisition for new knowledge |
| Safety/audit/rollout | `fase510.py`, `fase514.py`, `fase515.py`, `fase516.py`, `fase517.py` | Audit bypasses, gates, modes, rollback and release readiness | Can block; must not silently activate rollout |

## Authority chain

```text
candidate
  + validation status == VALIDATED
  + KAE consolidation path
  + provenance/evidence
  + authorized KG mutation
  + verified graph state
  + KnowledgeState update
  = consolidation or promotion may be allowed
```

The exact final predicate is implementation-specific and is checked by the routers and `KnowledgeStateBuilder`; missing evidence returns a block reason. `confidence` is an input to validation scoring, not an authority substitute.

### Authority table

| Authority | Responsible component | Authorizes | Blocks |
|---|---|---|---|
| Source | ingestion adapter | source attribution and evidence capture | malformed or disallowed input |
| Candidate | `CandidateKnowledgeStore` | candidate existence and lifecycle state | invalid state transitions and duplicates |
| Validation | `ValidationPipeline` | `VALIDATED`, `REJECTED`, `PENDING`, `CONFLICTING` | unsupported or low-quality facts |
| KAE | `KnowledgeAcquisitionEngine` | consolidation workflow and authorized write context | direct consumer writes |
| KG write | graph guard, `KGWriteRouter` | guarded node/edge mutation | unauthorised `safe_add_*` calls |
| Provenance | candidate/KAE evidence | source traceability | provenance-free promotion |
| KnowledgeState | `KnowledgeStateBuilder`, query service | semantic consolidation state | memory-confidence inflation |
| Memory promotion | memory routers | promotion after evidence | confidence-only promotion |
| Audit | FASE 5.16 scanner | evidence about paths and readiness | unsafe/unknown paths |
| Rollout safety | FASE 5.10/5.17 gates | explicit mode transitions | implicit global activation |

## Knowledge Graph and memory rules

`authorized_write()` is a thread-local context in `knowledge_acquisition_engine.py:79-88`. The KAE attaches this guard to graphs supporting `set_write_guard`. Graph ingestion helpers and routers are not equivalent to validation: they must be reached through the authorized path and carry the required evidence.

Memory can contain episodic events, observations, hypotheses and legacy consolidated items. `CognitiveMemoryRouter` and `ConversationKnowledgeRouter` expose `legacy` and `knowledge` modes. In knowledge mode, missing validation, provenance, candidate identity, graph or state evidence blocks. In legacy mode, compatibility behavior remains available by design. This means a legacy write is not evidence of verified knowledge.

## Real flows

### File upload

```text
POST /api/v1/files/upload
 -> web_files.py
 -> FileParser / file import pipeline
 -> concepts, relations, provenance
 -> FileKnowledgeRouter
 -> CandidateKnowledgeStore / Validation / KAE when knowledge mode
 -> graph and state authority
 -> memory only when promotion is allowed
```

The route also contains an explicit legacy branch. It must be documented as LEGACY, not conflated with the knowledge path.

### Web ingestion

Web scan routes create fetched artifacts and can submit statements. Web content is not automatically knowledge. Current persisted data demonstrates rejected web candidates and validated candidates coexisting; counters must use candidate-store state, not fetched-document counts.

### Conversation and cognitive learning

`conversation_learning.py`, `cognitive_memory_controller.py`, `semantic_learning_layer.py` and `cognitive_learning_controller.py` have router-backed migration paths. Their legacy branches remain for rollback. New facts must be candidate evidence first; direct KG/memory writes are authority audit targets.

### Evolution

```text
experience -> event/observation -> signal -> extraction -> candidate -> validation -> KAE -> KG/state
```

Evolution can produce signals and hypotheses. It cannot make a hypothesis validated merely because a strategy or memory item has high confidence.

## Rollout and phases

`fase510.py` defines `LEGACY`, `SHADOW`, `PILOT`, `CUTOVER_READY`, `BLOCK`. `fase514.py` and `fase515.py` have dedicated KG and memory authority gates. `fase517.py` additionally defines `ROLLOUT_5`, `ROLLOUT_10`, `ROLLOUT_25`, `ROLLOUT_50`, `ROLLOUT_100`; SHADOW and PILOT route zero traffic and are not percentages. Mode changes are explicit and rollback changes mode only.

The current FASE 5.16 report was observed directly during this audit:

```text
repository_files_scanned: 409
coverage_percent: 93.43
unsafe_paths: 5
unknown_paths: 8
knowledge_chain_complete: True
memory_chain_complete: False
kg_chain_complete: True
rollback_proven: False
decision: BLOCKED
```

Therefore production readiness is **BLOCKED**. FASE 5.17 tests currently report 101 passed and 3 failures in tests requiring 100% coverage/readiness. This is a safety block, not a reason to weaken the gate.

## Bypass and risk findings

The FASE 5.16 scanner reports unsafe and unknown paths; the exact finding set is generated by `build_final_authority_report()` and must be re-run after every migration. Repository-wide static searches also find legacy direct writes and confidence-based compatibility logic. These must be classified per scanner output as `AUTHORIZED`, `LEGACY`, `FALSE_POSITIVE`, `UNSAFE` or `UNKNOWN`. Do not infer classification from a string match alone.

| Risk | Current status | Severity | Evidence | Mitigation |
|---|---|---:|---|---|
| Memory direct/consolidated writes | present in legacy/scan targets | High | FASE 5.16 unsafe/unknown counts | migrate only behind router and preserve rollback |
| KG direct writes | guarded in sanctioned KAE path; audit remains non-green | High | `authorized_write`, FASE 5.16 | close unknown/unsafe findings |
| Validation bypass | prevented in candidate API, legacy paths remain | High | candidate tests and FASE 5.10-15 | keep default safe mode and audit |
| Missing provenance | gate condition | High | authority chain validator | require source/evidence |
| KnowledgeState bypass | memory/profile values must not decide consolidation | High | query service docs/code | use `KnowledgeStateBuilder` only |
| Confidence promotion | legacy compatibility risk | High | migration scanner pairs | remove only after controlled cutover |
| Router misconfiguration | flags default OFF in migration routers | High | router modules | explicit readiness and rollback tests |
| Hidden/unknown path | confirmed | Critical | 5 unknown, 8 unknown report fields | investigate before release |

## AEON Core Contract

1. No new knowledge becomes `VALIDATED` without `ValidationPipeline`.
2. Sanctioned KG knowledge writes require KAE authority.
3. Verified relations require provenance.
4. `KnowledgeState` is the consolidation authority.
5. Memory confidence is not validation.
6. Promotion requires complete evidence.
7. Router OFF preserves the documented legacy path.
8. Router ON requires the complete authority chain.
9. BLOCK prevents unauthorised consolidation.
10. Rollback remains explicit and available.
11. Audit records metadata, not document contents, where specified.
12. Audit logs are append-only where the module contract says so.
13. No migration is implicitly global.
14. No consumer may bypass the central authority.

## Status

```text
CORE_COHERENT:                 NO (legacy and unknown paths remain)
VALIDATION_AUTHORITY:          YES for sanctioned candidate pipeline
KAE_AUTHORITY:                 YES for guarded acquisition path
KG_AUTHORITY:                  PARTIAL (guard exists; audit not green)
KNOWLEDGE_STATE_AUTHORITY:     YES in query/state path
MEMORY_AUTHORITY:              PARTIAL (migration and legacy paths coexist)
ROLLBACK_AVAILABLE:            NO (final report rollback_proven=False)
UNSAFE_BYPASS_COUNT:           5 (FASE 5.16 report)
UNKNOWN_COUNT:                 8 (FASE 5.16 report)
ROLLOUT:                       BLOCKED
PRODUCTION_READINESS:          BLOCKED
```

## Verification evidence

- Targeted authority/promotion/shadow/pilot/rollback tests: 12 passed.
- Metrics, report, query and KAE/provenance tests: 33 passed; additional metric tests: 18 passed.
- Public `/health`, `/docs`, `/openapi.json`, `/api/v1/ask`: 200 observed.
- Public `COSA HO APPRESO` request: 200 observed, but its visible concept section still contains extracted web material; this remains a semantic documentation/implementation risk and is not described as consolidated knowledge.
- No application code was changed for this documentation activity. Existing working-tree code changes from earlier activities are not attributed to this document-only phase.

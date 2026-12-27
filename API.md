# API Reference

Base URL: `http://localhost:8000/api/v1`

## Core

### POST `/ask`
Primary cognitive pipeline. Accepts a question and returns a structured response.

```json
{ "question": "What is the capital of France?" }
```
→
```json
{
  "answer": "The capital of France is Paris.",
  "confidence": 0.92,
  "structured_answer": { "conclusion": "...", "confidence": 0.92, "steps": [...], "concepts_used": [...] },
  "question_type": "informational",
  "reasoning_conclusion": "...",
  "simulation_outcome": "...",
  "curiosity_questions": [...],
  "language_analysis": {...}
}
```

The response is a forward-compatible superset of the example above. The
`AskResponse` envelope additionally carries (among others):

- `reasoning_status` — `"DEDUCTION_FOUND"`/`"completed"`/`"no_output"`/`"NOT_REQUIRED"`. Set to `"DEDUCTION_FOUND"` only when the router decision is a decisive reasoning deduction AND `response_mode` is not `no_knowledge`/`low_confidence`/`pipeline_error`.
- `response_mode` / `response_mode_explanation` — production-mode routing reason (e.g. `model_predict`, `domain_knowledge`, `low_confidence`, `no_knowledge`).
- `confidence` — top-level confidence; coherent with `confidence_breakdown.overall` when present.
- `confidence_breakdown` — per-production-source breakdown (`source`, `evidence`, `coherence`, `reasoning`).
- `provenance` — source lineage (`origin`, `concept`, `sources`, `consolidated`) for production paths that emit provenance.
- `transparency` / `processing_path` — decision transparency when produced.
- `cache_hit` / `cache_created_at` — request-RESPONSE cache indicators (repeat identical production).
- `external_sources`, `knowledge_confidence`, `self_model_confidence`, `knowledge_status`, `entities`, `related_concepts`, `resolved_concepts`, `unresolved_terms`, `registered_knowledge_gaps`, `query_router`, `domain_knowledge`, `domain_validation`, `composition`, `consensus`, `fused_knowledge`, `explanation`, `cognitive_synthesis`, `self_reflection`, `reasoning_required`, `intent`, `complexity`, `knowledge_level`, `learning_event`, `verdict`, `doubt`, `cre_response_id`.

Optional groups (`structured_answer`, `evaluator_output`, `autonomy`,
`progression`, `simulation_outcome`, `curiosity_questions`, ...) are omitted or
empty when the production mode does not produce them; consumers should treat
all fields not shown in the core example as optional.

### GET `/health`
```json
{ "status": "alive" }
```

### GET `/state`
Full system state snapshot (all cognitive dimensions).

### GET `/memory`
Returns ephemeral + consolidated memory items.

### GET `/evolution`
Full evolution state including all modules, language, concept, reality, substrate.

### POST `/reset`
Full system reset (preserves web scanner URLs and uploaded files).

## Neural Network

### GET `/network`
```json
{ "nodes": [{ "id": "n_...", "specialization": "memory", "confidence": 0.85, "connections": [...] }], "edges": [...] }
```

### GET `/network/dynamics`
Connection dynamics with pruning/creation metrics.

### GET `/cognitive/network`
Neuron network graph filtered by cognitive relevance.

### GET `/neurons/activity`
Per-neuron activation history.

## Evolution

### POST `/evolution/auto-train`
Auto-train on 700 generated questions (7 dimensions × 100). Returns per-dimension results.

### POST `/evolution/self-train`
Self-training loop extracting topics from memory.

### GET `/evolution/cycle`
Current runtime cycle state + scheduler + meta-network.

### POST `/runtime/sleep-mode`
Set sleep mode: `active` / `consolidation` / `reflection` / `learning`.

## Reasoning

### GET `/reasoning/state`
### POST `/reasoning/execute`
```json
{ "type": "deduction|induction|comparison|analogy|solution_search", "premises": [...] }
```

## Simulation

### GET `/simulation/state`
### POST `/simulation/execute`
```json
{ "hypothesis": "...", "context": {...} }
```

## Curiosity / Reflection

### GET `/curiosity/state`
### GET `/reflection/state`
### POST `/reflection/run`

## Knowledge Validation

### GET `/knowledge-validation/state`
### POST `/knowledge-validation/validate`
```json
{ "statement": "...", "evidence": [...] }
```

## Concepts

### GET `/concept/state`
### GET `/concept/graph`
### POST `/concept/create`
```json
{ "label": "...", "description": "..." }
```
### GET `/concept/emergent`
### POST `/concept/induce`
### POST `/concept/analogize`
### POST `/concept/combine`

## Language

### POST `/language/understand`
```json
{ "sentence": "..." }
```
### POST `/language/generate`
```json
{ "context": "...", "max_length": 100 }
```
### POST `/language/translate`
```json
{ "text": "...", "source_lang": "it", "target_lang": "en" }
```
### GET `/language/vocabulary`
### POST `/language/learn-word`
```json
{ "word": "...", "pos": "noun", "definition": "..." }
```
### POST `/language/analyze`
```json
{ "text": "..." }
```

## Semantic Language

### POST `/semantic-language/understand`
### POST `/semantic-language/generate`
### POST `/semantic-language/learn`
### GET `/semantic-language/concept-space`
### GET `/semantic-language/internal-symbols`
### POST `/semantic-language/create-internal-symbol`
### POST `/semantic-language/translate-concept`
### GET `/semantic-language/metrics`

## Reality Alignment

### GET `/reality/state`
### GET `/reality/alignment`
### POST `/reality/observe`
```json
{ "observation": "..." }
```
### POST `/hypothesis/create`
```json
{ "statement": "...", "predictions": [...] }
```
### POST `/hypothesis/test`
### POST `/hypothesis/evidence`

## Web Scanner

### POST `/web/scan`
```json
{ "query": "...", "country": "IT", "scan_custom_urls": true }
```
### POST `/web/schedule`
```json
{ "interval_seconds": 300 }
```
### GET `/web/status`
### GET `/web/history`
### POST `/web/sources`
```json
{ "urls": ["https://..."], "append": true }
```
### GET `/web/sources`
### DELETE `/web/sources`
```json
{ "urls": ["https://..."] }
```
### GET `/web/countries`

## Files

### POST `/files/upload`
Multipart form-data with file.

### POST `/files/upload-batch`
Multiple files in a single request.

### GET `/files`
### DELETE `/files/{file_id}`

## Cognitive

### GET `/cognitive`
Engine state and metrics.

### GET `/runtime/state`
Dashboard data: phase, sleep mode, uptime, cycles, active/sleeping/learning neurons, connections, thoughts, broadcasts.

### GET `/internal/thoughts`
### GET `/internal/think`

## Error Handling

All endpoints return standard HTTP codes:
- `200` — success
- `400` — bad request (missing/invalid parameters)
- `404` — resource not found
- `422` — validation error
- `500` — internal error

Errors return:
```json
{ "detail": "Error description" }
```

## Ontology Engine

### GET `/ontology/summary`
Summary of all ontology nodes and relations.

### POST `/ontology/entity`
```json
{ "name": "...", "entity_type": "custom", "description": "", "confidence": 0.5, "source": "manual", "aliases": [] }
```

### POST `/ontology/concept`
```json
{ "name": "...", "concept_type": "custom", "description": "", "confidence": 0.5, "source": "manual", "aliases": [] }
```

### GET `/ontology/node/{id}`

### GET `/ontology/find?name=...`

### GET `/ontology/search?q=...`

### POST `/ontology/relate`
```json
{ "source_id": "...", "target_id": "...", "relation_type": "related", "weight": 0.5, "confidence": 0.5 }
```

### GET `/ontology/relations/{node_id}?relation_type=...`

### GET `/ontology/neighbors/{node_id}?max_depth=2`

### GET `/ontology/path?source=...&target=...`

### GET `/ontology/hierarchy/{node_id}`

### DELETE `/ontology/node/{node_id}`

## Knowledge Graph

### GET `/knowledge-graph/summary`

### POST `/knowledge-graph/node`
```json
{ "label": "...", "node_type": "concept", "description": "", "confidence": 0.5 }
```

### GET `/knowledge-graph/node/{node_id}`

### POST `/knowledge-graph/edge`
```json
{ "source_id": "...", "target_id": "...", "relation_type": "related", "weight": 0.5 }
```

### GET `/knowledge-graph/neighbors/{node_id}?relation_type=...&max_depth=2`

### GET `/knowledge-graph/path?source=...&target=...`

### GET `/knowledge-graph/subgraph/{node_id}?max_depth=3`

### GET `/knowledge-graph/hierarchy/{node_id}`

### POST `/knowledge-graph/query`
```json
{ "query_type": "...", "params": {} }
```

### DELETE `/knowledge-graph/node/{node_id}`

### DELETE `/knowledge-graph/edge/{edge_id}`

## Procedural Memory

### GET `/procedures/summary`

### POST `/procedures`
```json
{ "name": "...", "description": "", "category": "general", "steps": [], "tags": [], "confidence": 0.5 }
```

### GET `/procedures/{proc_id}`

### GET `/procedures/{proc_id}/steps`

### GET `/procedures/find/name?name=...`

### GET `/procedures/find/category?category=...`

### GET `/procedures/find/tag?tag=...`

### GET `/procedures/search?q=...`

### POST `/procedures/execute`
```json
{ "procedure_id": "...", "success": true, "steps_completed": 0, "error": "", "context": {} }
```

### GET `/procedures/{proc_id}/history`

### DELETE `/procedures/{proc_id}`

## Adaptation Tracker

### GET `/adaptations/summary`

### POST `/adaptations`
```json
{ "target_system": "...", "target_id": "...", "target_name": "...", "adaptation_type": "modified", "previous_state": {}, "new_state": {} }
```

### GET `/adaptations?target_system=...&target_id=...&limit=50`

### GET `/adaptations/fitness/{target_system}/{target_id}`

### GET `/adaptations/lineage/{target_system}/{target_id}`

### POST `/adaptations/prune?threshold=0.2`

## Reasoning Engine

### GET `/reasoning/summary`

### POST `/reasoning/reason`
```json
{ "query": "...", "context": {}, "include_explanations": false }
```

### GET `/reasoning/trace/{trace_id}`

### GET `/reasoning/explain/{inference_id}`

### GET `/reasoning/traces?limit=20`

## Attention Mechanism

### GET `/attention/summary`

### POST `/attention/attend`
```json
{ "target_type": "...", "target_id": "...", "target_label": "...", "salience": 0.5, "source": "api" }
```

### POST `/attention/signal`
```json
{ "source": "...", "target_type": "...", "target_id": "...", "target_label": "...", "strength": 0.5 }
```

### GET `/attention/focus?top_k=10`

### GET `/attention/focus/{target_type}`

### POST `/attention/mode?mode=...`

### GET `/attention/signals?source=...&limit=20`

## Simulation Engine

### GET `/simulation/summary`

### POST `/simulation/procedure/{proc_id}`

### POST `/simulation/predictive?query=...`

### POST `/simulation/what-if`
```json
{ "scenario": "...", "changes": {} }
```

### POST `/simulation/counterfactual`
```json
{ "antecedent": "...", "antecedent_fact": "...", "consequent": "..." }
```

### POST `/simulation/accuracy`
```json
{ "simulation_id": "...", "actual_outcome": "...", "success": true }
```

### GET `/simulation/{sim_id}`

### GET `/simulation/counterfactuals?limit=20`

## Meta-Cognitive Monitor

### GET `/meta-cognition/health`

### GET `/meta-cognition/observations?limit=20`

### GET `/meta-cognition/biases?min_severity=0.3`

### POST `/meta-cognition/observe?process=...&metric=...&value=...`

## Value System

### GET `/value-system/state`

### POST `/value-system/evaluate`
```json
{ "dimension_name": 0.5, ... }
```

### POST `/value-system/weight?dimension=...&weight=...`

### POST `/value-system/signal?dimension=...&value=...&confidence=...&source=...`

### POST `/value-system/constraint?principle=...&severity=medium&conditions=...`

## Goals

### GET `/goals/summary`

### POST `/goals`
```json
{ "description": "...", "priority": "medium", "source": "user", "dependencies": [] }
```

### GET `/goals/active?priority=...`

### POST `/goals/{goal_id}/progress?progress=...&status=...`

## Executive Decision Engine

### GET `/decisions/summary`

### POST `/decisions/evaluate`
```json
{ "context": "...", "options": [], "rationale": "" }
```

### POST `/decisions/decide`
```json
{ "context": "...", "options": [], "rationale": "" }
```

### POST `/decisions/{decision_id}/outcome?outcome=...`

## Creative Synthesis

### GET `/creativity/summary`

### POST `/creativity/combinatorial?concepts=...`

### POST `/creativity/analogical?source=...&target=...`

### GET `/creativity/best?top_k=10`

## Social Cognition

### GET `/social/state`

### POST `/social/infer?entity_id=...&entity_name=...&observed_behavior=...&confidence=...`

### POST `/social/belief?entity_id=...&belief=...&value=...`

### POST `/social/signal?target_id=...&signal_type=message&strength=...&context=...`

## Narrative Identity

### GET `/identity/summary`

### POST `/identity/chapter?title=...&content=...&emotional_valence=...&significance=...&tags=...`

## Cognitive Economy

### GET `/economy/state`

### POST `/economy/request?module=...&amount=...&priority=...`

### POST `/economy/release?module=...&amount=...`

### POST `/economy/priority?module=...&priority=...`

## Global Workspace

### GET `/workspace/state`

### POST `/workspace/access?content=...&content_type=thought&salience=...&source=...`

### POST `/workspace/broadcast/{content_id}?recipients=...`

### GET `/workspace/current?min_salience=0`

### GET `/workspace/integration`

## AEON Evolution Observatory

### GET `/observatory`
Endpoint index and version info.

### GET `/observatory/state`
Comprehensive observatory state: CEI, health indicators, suggestions, trajectories, heat map, event summary.

### GET `/observatory/cei`
Cognitive Evolution Index with all 8 dimension scores.

### GET `/observatory/timeline?limit=100&component=...&event_type=...`
Recent evolution events timeline.

### GET `/observatory/events/{component}?limit=50`
Events filtered by component.

### GET `/observatory/health`
Cognitive health indicators (10+ metrics) with suggestions.

### GET `/observatory/metrics`
Event statistics (total by type, component, time range).

### GET `/observatory/trajectories`
All component evolution trajectories with trend direction.

### GET `/observatory/trajectory/{component}?limit=100`
Single component history over time.

### GET `/observatory/heatmap`
Component activity heat map as salience scores.

### POST `/observatory/provenance`
```json
{ "query": "..." }
```
Knowledge provenance explorer tracing a concept through ontology, knowledge graph, and reasoning.

### POST `/observatory/event?component=...&event_type=...&impact_score=...`
Publish a custom evolution event.

### GET `/observatory/snapshots`
List all saved state snapshots.

### POST `/observatory/snapshot?label=...`
Record a manual state snapshot with all module states.

## Rate Limiting

60 requests per minute per IP (configurable via middleware).

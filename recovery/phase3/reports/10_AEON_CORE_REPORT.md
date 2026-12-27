# PHASE 3 — STEP 10: AEON_CORE CONVERGENCE

Date: 2026-08-14

## Objective
Determine the real role of `aeon_core/` (171 .py files, parallel stack). Do not delete without proof; do not allow two independent cognitive cores without an architectural contract.

## Inventory
- **Location**: repo root `/Users/g_dl/AEON/aeon_core/`, NOT under backend/
- **Contents**: 171 .py files — action, affective, autobiographical, belief, cognitive_object, cognitive_state, conceptual, counterfactual, drives, ethics, evolution, executive, fitness, global_workspace, identity_evolution, import_engine, knowledge, learning, memory, metacognition, pipeline, protocol, etc.
- **Standalone entry**: `AeonCore` (core.py:25) — full parallel stack: language, concepts, memory, graph, inference, evaluator, ethics, identity, process_text/query. Has its own `KnowledgeGraph` (models/knowledge_graph.py:9) with `CognitiveObject` nodes (models/cognitive_object.py:72).
- **No dependency on backend** (verified: no `from backend` imports).

## Runtime integration with backend (2 sites)
| Integration | File | Role | Lazy? |
|---|---|---|---|
| EthicalCore | state_manager.py:692 `_init_ethics` | powers EthicalRouter, EthicalNudgeEngine, EthicsReviewBoard, DilemmaResolver | yes (function-local import) |
| ImportPipeline + concept_extractor + CognitiveEvent | file_import_integration.py:25-34 | file import pipeline (extraction of concepts/relations) | yes (`_lazy_import`) |

Both verified to import and instantiate cleanly.

## Classification
- **`aeon_core/` = ACTIVE CORE (partial)** — the two ethics + import integrations are load-bearing, live runtime paths.
- **`AeonCore` full stack (core.py + knowledge + memory + graph + belief + affective) = PARALLEL LIBRARY** — imported ONLY by root-level tests (test_aeon_core.py, test_inference.py, test_ethics.py, test_protocol_v2.py, test_metacognition.py, test_conftest.py). No backend consumer.

## Decision (per §32: "NON eliminarlo senza prova", "non permettere due core indipendenti senza contratto")
1. **KEEP** aeon_core — 2 live backend integrations depend on it (ethics, import). Deleting would break runtime.
2. **Architectural contract established**: backend `core/` is the canonical cognitive core; aeon_core is used only as (a) an ethics subsystem component and (b) a file-import extraction library. Its full independent stack (AeonCore) is NOT wired into backend persistence, KG, or state.json — it cannot write cognitive state. No second persistence path exists (aeon_core has no state.json writer in backend).
3. **Boundary enforced by code, not migration**: backend state.json writes flow only through core/persistence.py → canonical safety. aeon_core objects never enter backend state.
4. The `CognitiveObject` in aeon_core is separate from backend's candidate/KnowledgeObject; no convergence needed since no backend consumer reads it.

## Classification summary
| Component | Class |
|---|---|
| aeon_core.ethics.EthicalCore (backend integration) | ACTIVE — KEEP |
| aeon_core.import_engine (backend integration) | ACTIVE — KEEP |
| aeon_core.AeonCore full stack (root tests only) | PARALLEL LIBRARY — KEEP, no backend wiring |
| Second independent cognitive core with persistence | DOES NOT EXIST in backend |

## Stop-condition check
- No component disconnected, no persistence path bypassed, no data loss. PASS.

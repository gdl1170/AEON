# PHASE 3 — STEP 4: KAE/KG BYPASS ELIMINATION (I-04)

Date: 2026-08-14

## Objective
Ensure no `INPUT → DIRECT KG` path exists. KAE remains the single gateway.

## Bypass inventory (verified)
| Path | Direct KG write | via KAE? | Guard? | Status |
|---|---|---|---|---|
| **adaptation_memory.py:227** prune_low_fitness | `knowledge_graph.remove_node(tid)` | NO | guard-blocked (PermissionError) | **FIXED** |
| file_import_integration._feed_to_knowledge_graph:99-178 | ingest_node/ingest_edge | YES | authorized | CANONICAL |
| file_import_integration fallback | safe_add_node/safe_add_edge | via `authorized_write()` | authorized | CANONICAL |
| kacf_engine.py:611-637 | acquisition.ingest_edge / safe_add_edge | YES + authorized_write fallback | authorized | CANONICAL |
| knowledge_consolidation.py:93-109 | set_consolidation/register_source/add_example | inside `authorized_write()` | authorized | CANONICAL |
| concept_learning_engine.py:505-560 | via acquisition | YES | authorized | CANONICAL |
| semantic_learning_layer.py:170-245 | add_example/register_source | acquisition or `authorized_write()` | authorized | CANONICAL |
| persistence.py:1875-1954 KG restore | add_node/add_edge | `with authorized_write()` | authorized | CANONICAL |
| api/routes.py:3725-3789 | add_node/add_edge | — | DEAD (shadowed by api/routes/ package) | DEAD CODE |

## Fix applied (adaptation prune)
`core/adaptation_memory.py:prune_low_fitness` — added optional `kg_remove` callable parameter. When provided (KAE's `remove_node`), KG removal flows through the **KAE single gateway** (INV-01). Without a callable, the direct `knowledge_graph.remove_node` remains **fail-closed** (rejected by the write guard).

Callers updated:
- `api/routes/ontology.py:421` → `kg_remove=_sm.acquisition.remove_node`
- `api/_routes_legacy.py:3985` → `kg_remove=_sm.acquisition.remove_node`

## Verified
- `_sm.acquisition.remove_node` is the bound KAE method (authorized_write + dirty marking)
- Remaining direct KG writes (`semantic_learning_layer`, `knowledge_consolidation`, `persistence` restore, `graph_ingestion`) are ALL inside `authorized_write()` contexts
- test_api.py: 13 passed, no regression

## Conclusion
All live KG write paths now route through KAE or an explicit `authorized_write()` context. No remaining live bypass. INV-10 (write guard) + INV-01 (KAE gateway) hold.

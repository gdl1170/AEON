# PHASE 4 — STEP 10-11: MEMORY MODEL + MEMORY PROMOTION

Date: 2026-08-14

## STEP 10 — Memory Model

Re-verified in current code:

| Store | Module | Contents | Persisted | Equals Knowledge? |
|-------|--------|----------|-----------|-------------------|
| Dynamic/working memory | `EvolutionaryMemory.ephemeral` (evolutionary_memory.py:455) | context, working candidates, operational info | yes (`evolutionary_memory`) | NO |
| Cognitive/consolidated memory | `ConsolidatedMemory.consolidated` (evolutionary_memory.py:169) | concepts, relationships, patterns, evolutionary state | yes | NO — memory-level only |
| Stable memory | `ConsolidatedMemory.stable_knowledge` (evolutionary_memory.py:175) | long-term patterns | yes | NO |
| Episodic memory | `EpisodicMemory` (episodic_memory.py) | raw conversation events | yes | NO (non-promotable) |
| Reasoning memory | `ReasoningMemory` (reasoning_memory.py) | inference chains | yes | NO (non-promotable) |
| Secondary storage | dcf/ccsf/acos/adaptive/gap stores | documents/events/audit | dedicated files | NO |

Confirmed: **none of these equals KNOWLEDGE**. The KG is the only semantic
memory; memory stores are separate containers that never feed the KG.

## STEP 11 — Memory Promotion re-check

All promotion-style paths re-scanned:

| Path | Behavior | Gate | Class |
|------|----------|------|-------|
| `EvolutionaryMemory.store_experience_raw` (auto-train path) | `verified or confidence>=0.7` → consolidated | `confidence_promotion_allowed` (router) | memory-level, KG-isolated |
| `store_experience` (evolution.py auto-train) | `verified=error<0.2`, consolidated if error<0.3 | `automatic_consolidation_allowed` (router) | memory-level |
| `ConsolidatedMemory.consolidate/advanced_consolidation` | `verified=True` when score>threshold | `verified_promotion_allowed` (router, KNOWLEDGE mode needs full chain) | memory-level, gated |
| `promote_to_consolidated` | ephemeral→consolidated | `promotion_allowed` | memory-level, gated |
| `cognitive_learning_controller.promote_knowledge` | memory state→VALIDATED, `verified=True` | explicit endpoint, memory-level | gated (memory only) |
| `file_knowledge_router` / `conversation_knowledge_router` | legacy `consolidated.add` | flag-gated default OFF | gated |
| `/evolution/auto-train` | no `verified=True` by confidence | PHASE 3 fix | FIXED |
| `/user/teach` | canonical candidate pipeline | PHASE 3 fix | FIXED |

The promotion router (`core/evolutionary_memory_router.py`, wrapping
`MemoryPromotionRouter`):
- **OFF (default)**: promotions allowed but remain in memory containers — the
  KG write guard blocks any KG reach (INV-10). No knowledge promotion.
- **ON (KNOWLEDGE mode)**: requires candidate_id + validation VALIDATED + KAE
  consolidation + provenance + KG verification + KnowledgeState update; else
  `UNSAFE_PROMOTION` (denied, never raises, never loses the item).

## Direct runtime proof (read-only, in-memory)

```
item: confidence=0.99, verified=True → store_experience_raw + consolidate
      + advanced_consolidation
memory holds item (consolidated): True
KG nodes: 0                      ← memory NEVER reaches KG
consolidated is KG? False
KG direct write rejected (guard active)
```

## Classification
| Item | Status |
|------|--------|
| Memory ≠ Knowledge (INV-02/INV-09) | VERIFIED (runtime-proven) |
| Memory model separation | VERIFIED |
| No Memory → confidence → verified → Knowledge path | VERIFIED (guard + router) |
| Promotion router gate (KNOWLEDGE mode) | VERIFIED |
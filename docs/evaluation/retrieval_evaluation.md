# AEON — Retrieval Evaluation (F-07)

First measured baseline: **2026-12-17**; post-fix re-measure: **2026-12-17**.
Instrument: `backend/scripts/retrieval_eval.py`; query set:
`backend/tests/retrieval_eval_queries.json`; reports:
`docs/evaluation/retrieval_eval_baseline_2026-12-17.json` and
`docs/evaluation/retrieval_eval_f07_fix_2026-12-17.json`.

## Instrument

- Runs on a **copy** of `backend/state.json` in a temp directory; the harness
  sha256's the canonical before/after (unchanged in the baseline run) and
  redirects every artifact path through `tests.m8_isolation.isolate(tmp)`.
- Rebuilds `EvolutionaryMemory` from the copied state (902 consolidated + 50
  ephemeral items), calls `core.state_manager._rebuild_consolidated_index`
  (the restore fix of 2026-12-17), embeds each question with the production
  encoder (`CognitiveEngine.embed_text`, 384-dim) and calls the production
  method `EvolutionaryMemory.retrieve(embedding, top_k=5, query_text=question)`
  (the baseline called it without `query_text`; the post-fix run forwards the
  question so the lexical support signal is active).
- Query set: 20 in-corpus Italian questions with explicit relevant
  consolidated IDs (1–3 each, selected from the chunk contents), plus 5
  out-of-corpus questions with `relevant_ids: []`.
- Metrics: precision@5, recall@5, hit@5, MRR (macro average) on the 20 labeled
  questions; out-of-corpus leakage = share of empty-label questions that still
  return items; ephemeral share of all returned top-k items.

## Baseline result (2026-12-17)

State copy: 902 consolidated, 50 ephemeral, index rebuilt 902 ids.

| Metric | Value |
|---|---|
| precision@5 | **0.0** |
| recall@5 | **0.0** |
| hit@5 | **0.0** |
| MRR | **0.0** |
| out-of-corpus leakage | **1.0** |
| ephemeral share of top-5 | **1.0** |

Every one of the 25 questions (including out-of-corpus ones) returned 5
ephemeral items and zero consolidated items. F-07 is reproduced exactly: the
question "Che cos'è il Python?" returns `kp_57f6a6c9` "Internet is_a rete di
calcolatori…".

## Root cause (verified in the code)

1. **Restore did not rebuild the consolidated vector index** (fixed
   2026-12-17 in `core/state_manager.py::_rebuild_consolidated_index`, called
   by `restore()`): `persistence.load_state` assigns
   `memory.consolidated.items[id] = ki` without `index.add`; with >50 items
   `ConsolidatedMemory.search` uses `_index`, whose `_ids` was empty after a
   boot, so consolidated search returned `[]`. The store had 902 items that
   were unreachable until reindexed.
2. **Ephemeral results are concatenated before consolidated and truncated**
   (`core/evolutionary_memory.py::EvolutionaryMemory.retrieve`):
   `combined = ephemeral_results + consolidated_results`, then
   `filtered[:top_k]`. `EphemeralMemory.search` returns `top_k` (5) items, so
   when ephemeral has ≥5 items it always fills the whole result; no
   similarity ranking merges the two stores.
3. **No relevance threshold**: out-of-corpus questions still receive 5 items;
   relevance is similarity-only (no domain/intent gate applied on this path).

An offline probe ranking the merged ephemeral+consolidated pools by cosine
similarity (no relevance threshold, not a product change) raised the labelled
set to precision@5 0.10 / recall@5 0.275 / hit@5 0.50 / MRR 0.362, still with
out-of-corpus leakage 1.0. A ranking merge alone is therefore insufficient:
F-07 required ranking plus a relevance/threshold decision.

## Fix (2026-12-17, owner GO)

`core/evolutionary_memory.py` (protected, re-certified
`c02dbe80ffd88e5b` → `74d12d5c8be14ac6` with history comment in
`core/fase518.py`):

- `retrieve()` merges ephemeral + consolidated candidates in one scored pool
  instead of concatenating ephemeral-first and truncating.
- Optional `query_text` adds a stopword-filtered (IT/EN) IDF lexical support
  signal: `score = cosine + 0.8 * lexical_overlap`; an item is accepted when
  `cosine >= 0.56`, or `cosine >= 0.30` and `lexical >= 0.35` with query-token
  coverage `> 0.5`. Without `query_text` ordering stays cosine-only (legacy
  callers unchanged).
- The retrieve cache key includes the query text; invalidation also resets the
  token index.
- `core/application/retrieval_stage.py` (`retrieve_memory` helper) and
  `core/cognitive_router.py` forward the question when the memory accepts
  `query_text`; test doubles/legacy stores keep working.
- Tests: `tests/test_f07_memory_retrieval.py` (6) and
  `tests/test_f07_retrieval_stage_query.py` (2).

## Post-fix result (2026-12-17)

Measured on a snapshot copy of `backend/state.json` (sha256
`8cf206a4c73d2619…`, 902 consolidated + 50 ephemeral) because the live server
was still rewriting the canonical; the harness asserts the snapshot is
unchanged across the run. Report:
`docs/evaluation/retrieval_eval_f07_fix_2026-12-17.json`.

| Metric | Baseline | Post-fix |
|---|---|---|
| precision@5 | 0.0 | **0.15** |
| recall@5 | 0.0 | **0.3833** |
| hit@5 | 0.0 | **0.50** |
| MRR | 0.0 | **0.475** |
| out-of-corpus leakage | 1.0 | **0.0** |
| ephemeral share of top-5 | 1.0 | **0.0** |

Out-of-corpus questions now return nothing, ephemeral no longer crowds out
consolidated memory, and ranking quality improves. Recall is still limited by
the English embedding model on Italian questions and by the lexical gate on
paraphrases; F-07 is fixed for the observed defect (irrelevant similar memory
and leaked out-of-corpus answers), not tuned further on this query set.

## Re-run

```
cd backend
.venv/bin/python scripts/retrieval_eval.py --out /tmp/retrieval_eval.json
```

The same query set and report schema are meant to be re-run before/after any
retrieval fix; do not tune the query set to the extractor after seeing results.

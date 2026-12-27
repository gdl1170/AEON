# AEON — FINAL SEMANTIC CLOSURE REPORT

Date: 2026-10-09
Scope: close the residual `COSA HO APRESO` semantics (provenance / partition /
consistency), root-cause first, with non-vacuous tests, one pertinent
regression, one isolated semantic commit.
Verdict: **SEMANTIC_CLOSURE = CLOSED** (commit pending explicit GO).

Base HEAD: `86a4e220d9127f71b240afd6db47c789e9fa922b`
Canonical sentinel (unchanged through the whole task):
- `backend/state.json` = `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
- `backend/data/users.json` = `2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260`

No file in `PROTECTED_FILES_BASELINE` touched, no M8 touch, no canonical/users
write → **no re-certification**.

---

## 1. Semantic A — "Segnali" (provenance contract)

**Defect (real, not cosmetic).** `KnowledgeQueryService.aggregate()` classified
a node as `signal` (knowledge *without* provenance) whenever it was not
`verified` and had no `sources`/`access_count`. It ignored `GraphNode.source`,
which every KAE-admitted node carries (`source = "file:<name>"` / `"web:<url>"`;
`graph_ingestion.safe_add_node` sets it as design intent). Nodes that were
genuinely acquired were therefore presented as provenance-less "signals".

**Fix** (`backend/core/knowledge_query_service.py`):
- new `_DERIVED_ORIGIN = "derived"` and module-level `_node_has_provenance(node)`;
- a node HAS provenance iff any of: non-empty `sources`; `access_count > 0`;
  `source` non-empty and `!= "derived"`; non-empty `evidence_ids`; any
  `fact.sources`. Handles attribute- and dict-shaped facts; `except → False`.
- `aggregate()` uses `has_provenance = _node_has_provenance(node)`.
- **Scope boundary left intact**: `query()` / `_graph_counts()` (the domain
  **STATUS** path driving routing/refusal) are deliberately UNCHANGED, with an
  in-file comment documenting why. The helper is not applied there.

**Intent evidence**: `core/graph_ingestion.py::safe_add_node` receives a
`source` for every persisted node; `enhanced_knowledge_graph.GraphNode.source`
defaults to the sentinel `"derived"`, which is exactly the "no real origin"
case the contract must NOT count as provenance.

## Objective / status of B and C

- **Semantics B** (partition `signal`/`acquired`/`consolidated` disjoint + complete; `consolidation_level = consolidated/(acquired+consolidated)`) was **already correct** in production (`else 0.0`). The mandate asks for proof, so FIX B = **tests only** (coverage increased, no reconfigured assertion). Real-canonical invariant verified: `0 + 254 + 3 = 257` nodes, `consolidation_level = 3/(254+3) = 0.012`.
- **Fix C** (`knowledge_summarizer.py`): the rendered label named the wrong
  population ("strategie recenti"). Value = complement of the mean of
  `error_history` over the last `INTERNAL_CONSISTENCY_WINDOW = 5` **evaluated
  asks**. Label now `"Coerenza interna (tasso, ultime 5 risposte valutate)"`;
  constant + field comments realigned. Formula/producer unchanged.

## Real-canonical measurement (read-only, no boot) — DISCLOSED HISTORICAL CHANGE

Probe imports `GraphNode` from the real KG and recomputes `aggregate()` on the
certified blob `b32c9a2d` (257 nodes / 195 edges) with no runtime boot.

| metric | BEFORE (pre-fix) | AFTER (post-fix) |
|---|---|---|
| signal | 245 | **0** |
| acquired | 9 | **254** |
| consolidated | 3 | 3 |
| total (nodes) | 257 | 257 |
| `consolidation_level` | 0.25 | **0.012** |

The change is **intended and disclosed**: the 245 nodes were admitted with a real
`source`, so they were never "provenance-less". The total is invariant. This is a
correction of a mis-classification, not a deletion or fabrication of knowledge.

## Tests — `backend/tests/test_cosa_ho_appreso_semantic_closure.py` (NEW, 21)

Use REAL `GraphNode` + a minimal `_RealKG` container (not scaffolding that could
mask the contract):
- FIX A: provenance contract parametrized per source (`sources` / `access_count`
  / `source` non-`derived` / `evidence_ids` / `fact.sources`); `source="derived"`
  stays `signal`; legacy mock node without `source` stays `signal`;
  canonical-shaped graph recompute → `0 / 254 / 3`.
- FIX B: three buckets mutually exclusive and complete; `3/(9+3)=0.25`;
  zero-denominator → `0.0`.
- FIX C: `internal_consistency` reconstructed from `error_history` (→ 66% on
  the canonical shape); last-5 window; missing history → `None` (not 0); render
  label names the population and does not say "strategie".

Result: **21 passed** (1 P1-guard teardown ERROR = live-server `acos_state.json`
tick, benign external writer).

## Determinism

FIX A graph logic across 6 `PYTHONHASHSEED` (0/1/42/7/123/987654): a single
aggregate digest `1472a51e9ad85e13`, values `signal 0 / acquired 254 /
consolidated 3 / level 0.012` on all runs.

## Pertinent regression (one process per module, `-p no:randomly`)

17 modules of the report surface:

```
knowledge_query_service 15 · learning_report_state_only 3 · diagnostic_improvements 6
cognitive_metrics_integrity 5 · cosa_ho_appreso_semantics 24 · ..._semantic_contract 18
..._axis_units 17 · ..._state_axes 4 · ..._regressions 9 · ..._determinism 7
..._semantic_closure 21 · knowledge_summarizer 20 · self_knowledge_ranking 11
self_knowledge_state_ranking 3 · fase_e_report 10 · fase_a_noise 10 · knowledge_count 26
=> 209 passed, 0 failed, 1 error (P1-guard external writer, see below)
```

Adjacent: R12 `tests/answer` **144 passed**.

**Pre-existing, NOT caused by this change**:
`tests/test_learning_response_separation.py::test_validation_flags_conflict_with_consolidated_knowledge`
(1 failed / 20 passed) — reproduced identically on stashed HEAD (via
`git stash push` of the 2 core files → run → pop). Belongs to the documented
`r6r7/conflict_detection` cluster. Left untouched.

**P1-guard teardown ERROR**: `touched=['backend/data/acos_state.json']`. The live
server (`uvicorn :8000`, `maintenance_mode=False`) rewrites it on a 60 s tick.
Governed by the maintenance gate, not the launch gate; pre-existing external
writer class. Guard left fail-closed, not silenced.

## Canonical / integrity

- `backend/state.json` = `b32c9a2ded1df85b…` (unchanged).
- `backend/data/users.json` = `2235e1e970f11f3a…` (unchanged).
- No file in `PROTECTED_FILES_BASELINE` touched → no re-certification; M8
  untouched.

## Commit (isolated, semantic — PENDING explicit GO)

Exactly these files, no scratch, no `git add .`:

```
backend/core/knowledge_query_service.py
backend/core/cognitive/knowledge_summarizer.py
backend/tests/test_cosa_ho_appreso_semantic_closure.py
backend/tests/quality_matrix.json
AEON_SEMANTIC_CLOSURE_REPORT.md
```

Suggested message:
`fix(report): close COSA semantic contracts (provenance, partition, consistency)`

## Closure criterion

| criterion | status |
|---|---|
| Segnali defined + really counted | DONE (`_node_has_provenance`) |
| Consolidamento formula coherent with real sets | DONE (`C/(A+C)`, proven) |
| Coerenza interna reconstructible | DONE (window of last 5 evaluated asks) |
| API coherent with producers | DONE |
| UI labels/totals coherent | DONE (no "strategie recenti") |
| Tests demonstrated (non-vacuous) | DONE (21 new, real `GraphNode`) |
| No new regression | DONE (209 passed / 0 failed; 1 pre-existing external) |
| Commit isolated + verified | PENDING user GO |
| Canonical / users unchanged | DONE |

**SEMANTIC_CLOSURE = CLOSED** (commit pending GO).

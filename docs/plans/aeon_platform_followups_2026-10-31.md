# AEON platform follow-ups: analyses and decisions (2026-10-31)

Output of the analysis-only prompts (B6, B7, B9, B10, F6, F7) and the decisions
left open by the prompts that were applied. Nothing here has been executed on
the canonical. Counts were measured on commit `76de5feb` plus the uncommitted
fixes of the same day.

## Decisions waiting for the owner

1. **Closed the same day:** writes are now poweruser by default, with
   `USER_WRITE_ALLOWLIST` in `core/security.py`. Original note:
   **141 mutating routes are still open to any authenticated user** in the
   central gate (`tests/user_reachable_mutations.json`). Some enforce
   `require_poweruser` per route; others do not. Bootstrap and snapshot writes
   were closed as requested, but `evolution/controller/apply`,
   `evolution/self-train` and similar routes were out of that decision.
   Recommendation: make writes poweruser by default and keep a short user
   allowlist (`/ask`, `/auth/*`, `/conversation/*`, `/feedback`, ethics nudge).
2. **Exclusive predicates (B5).** Only `same_as` is exclusive, so `Parigi
   capital_of Francia` and `Roma capital_of Francia` coexist without a conflict.
   Recommendation: declare `capital_of` exclusive per country in a strict list.
   Against: a few countries really have more than one capital.
3. **Official benchmark.** One run consumes one of the 3 hidden evaluations left.
   It is needed before calling the batch-4, B0 and B5 numbers official.
4. **B7 option A or B** (below).
5. **O2-recover (B6)**, which rewrites the canonical and needs a re-certification.

## B6: recovering evidence for nodes without any

243 of the 255 live nodes have no recorded evidence. By admission stamp:

| Origin | Nodes | Source on disk |
|---|---|---|
| `file:Alfabit…pdf` | 151 | not found in the repository |
| `concept_learning_engine` | 20 | no document exists |
| 13 `core/*.py` modules | 70 | found (current code, may differ from what was ingested) |
| `file:Ultimate Computing field manual - 2026.pdf` | 2 | not found |

Consequences:

- Re-ingesting what is on disk can address at most 70 nodes. Module text has
  changed since ingestion, so some nodes may no longer be supported.
- The largest population (151) needs the original PDF from the owner.
- The 20 `concept_learning_engine` nodes cannot gain evidence without a new source.

Proposed exit criteria for O2-recover, simulated on an isolated copy first: no
new conflict, no drop in dev answers, `edges generated` non increasing, rollback
from a verified pre-image. Stamps must never be copied into `sources`.

## B7: neural message bus

Measured on the live server before the fixes: `total_sent 0`,
`registered_neurons 0`. `schedule_cycle` has one call site
(`core/cognitive_runtime.py:549`), in a branch the awake path does not reach.

| | A. Activate in the awake tick | B. Declare it outside the awake path |
|---|---|---|
| Change | Scheduler runs in the tick | Honest labels in `/network/trace` and docs |
| Risk | Neural dynamics change, determinism must be re-proved | None on behaviour |
| Exit criterion | Dev benchmark not worse, 6 seeds with one digest, `/ask` p95 within 10% | Trace and docs state it, frontend does not imply traffic |
| Frontend | Real traffic to show | Bus panel labelled inactive |

Recommendation: **B**. Answers come from the graph and nothing measured today
depends on the bus. Under the closure policy a NOT_OBSERVED result on A does not
authorise further phases.

## B9: test isolation

Measured results are in `tests/quality_matrix.json`, record
`platform_fixes_2026_10_31`. Proposed pilot, after confirmation: an epoch fixture
that rebuilds the evolutionary stores of `_sm` per module without clearing the KG
and without a reset API in production, tried on one module of the
`_sm/context_evidence` cluster with an A/B (`current-only = 0`).

The read-only gate on sidecars should also remove the external writer behind the
`p1-isolation-guard-attribution` cluster for read-only stacks. Confirm on the
next run with a live stack.

## B10: size of the surface

- `api/_routes_legacy.py`: all 251 routes also exist in a modular router at the
  same path and method. Since modular routers are mounted first, the file looks
  fully shadowed. Proposal: remove it in batches, each guarded by
  `tests/test_route_registration.py`, starting with a request-level check that
  no call reaches it.
- OpenAPI, 776 `/api/v1` paths: 209 referenced by the frontend, 254 more only by
  tests, 313 by neither (text search, so approximate). Proposal: hide the 313
  from production docs first, then review them for removal.
- `core/cognitive_router.py` (about 4300 lines): the first cut is answer
  composition (`_graph_concept_answer`, `_conflict_clause`, source formatting),
  checked by an identical benchmark digest.
- `.gitignore`: add the eight runtime sidecars below. None has ever been
  committed (`git log` is empty for each):
  `behavioral_adaptation`, `cognitive_adaptation`, `cognitive_continuity`,
  `evolutionary_continuity`, `knowledge_reuse`, `reasoning_policy`,
  `self_correction`, `strategy_comparisons`.

## F5: silent catches

57 empty or discarding `catch` blocks. Most are concentrated in `KACFDashboard`
(12), `AeonInterface` (6), `LineageDashboard` (4), `RealityAlignmentDashboard`
(4). A boundary now contains render crashes, but a failed fetch in these panels
still looks like empty data. Proposal: replace them panel by panel with a shared
error state that separates 401/403, 5xx and network failures.

## F6: accessibility

Static scan: 255 `<button>` elements, about 156 lines with `onClick` on something
else, almost no `aria-` or `role=` use. A browser audit is still required to rate
severity. First fixes to propose: tab navigation with `role="tablist"`, form
labels, `aria-live` on chat answers, text alternatives for 3D and canvas panels.

## F7: tests and types

Not applied: Playwright needs a new dependency, which should be a deliberate
choice. Plan: `@playwright/test` using the installed Chrome (no browser download),
three smoke paths (login, chat with provenance, open every tab with no console
errors) against a read-only stack on an isolated copy. Then generate types from
`/openapi.json` to replace the 59 `any`, starting with `lib/` and `services/`.

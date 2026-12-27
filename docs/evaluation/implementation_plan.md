# AEON — Implementation Plan (P0–P3)

Ordering rule: data safety and comprehension of the request first, then
retrieval quality, then capabilities, then structure. Each item is an increment
that must end with a regression test and a clean `ruff` on the touched files.

No item in this plan alters `state.json`, `state_assets/` or the KAE
whitelist. P1-4/P1-7 keep `api/routes/ask.py` untouched or re-certified only
with an explicit owner GO: P1-4 left it untouched, P1-7 added two additive
payload fields and re-certified the baseline hash on 2026-12-14 with owner GO.

## P0 — data safety / system unusable

Nothing open. The persistence path is atomic (`core/persistence.py:218-229`
`mkstemp` + `fsync` + `os.replace` + directory fsync), the canonical writer holds
a process-lifetime `flock` (`core/launch_policy.py`), and maintenance mode
freezes non-forced saves (`AGENTS.md`). Residual risk is operational, not
architectural: the always-on dev server rewrites the canonical unless
`AEON_MAINTENANCE_MODE=1` (F-09). **Not verified:** crash injection during a
save, concurrent writers beyond the singleton. See `persistence_safety.md`.

## P1 — fundamental functionality wrong

| # | Item | Status |
|---|---|---|
| P1-1 | Domain routing must not fire on substrings (T14) | **DONE** 2026-12-13, 165 tests green |
| P1-2 | A fully stated probability problem must be computed (T3) | **DONE** 2026-12-13, 9 new tests + isolated `/ask` |
| P1-3 | Recognise GENERATION as an act, not a topic (T7) | **DONE** 2026-12-13 |
| P1-4 | Route-level deterministic answers must reach the user (F-04), so ACTION and GENERATION answer "not available" instead of a knowledge answer | **DONE** 2026-12-13 (`core/application/deterministic_answer.py`; `api/routes/ask.py` untouched) |
| P1-5 | Reject function-word / participle fragments before they become concepts (F-05, F-06) | **DONE** 2026-12-14 — closed-class verb lexicon in `ConceptValidationLayer` (flag "forma verbale") + the same filter on the abstention topic list; stored ontology NOT rewritten (reported, per plan Step 5). F-11 residual fixed 2026-12-17 (clause-initial imperative/3rd-sing verb + boundary-crossing spans filtered in abstention; `test_f11_abstention_topic.py` 4 passed) |
| P1-6 | Retrieval relevance: an irrelevant-but-similar memory must not decide the answer (F-07) | **DONE 2026-12-17** (owner GO) — baseline P@5 0.0 / R@5 0.0 / OOC leakage 1.0; F-14 restore index fixed; protected `evolutionary_memory.py` re-certified `c02dbe80ffd88e5b` → `74d12d5c8be14ac6`: merged score ranking + IT/EN stopword IDF lexical support + relevance gate; post-fix P@5 0.15 / R@5 0.3833 / hit@5 0.50 / MRR 0.475 / OOC leakage 0.0; 8 new tests |
| P1-7 | Abstention taxonomy: distinguish "no knowledge" from "capability missing" from "classifier error" | **DONE** 2026-12-14 — `doubt_reasons_detailed` ({kind, detail}) + HTTP field; `doubt_reasons` strings unchanged; protected `api/routes/ask.py` re-certified with owner GO |
| P1-8 | Ontology must carry relations, not only labels (F-12/F-13) | **DONE** 2026-12-14 — closed-predicate relation feed + concept gate at ingestion; restore coerces relation types, remaps node ids and applies QCL; stored 730 nodes filtered to 340 at boot, skipped set archived in `recovery/` |

## P2 — important, not blocking

- Semantic domain routing (multi-signal) instead of a keyword lexicon.
- Concept hygiene audit report (count, origin, reject reason) produced from the
  existing store without mutating it.
- Observability: correlation id across request → intent → routing → retrieval →
  composition (parts exist in `pipeline_trace`; the end-to-end id does not).
- Frontend parity audit against the real `/ask` payload.

## P3 — improvements

- Split `cognitive_router.py` along the responsibilities listed in the audit,
  with characterisation tests first.
- Remove dead route answers or wire them deliberately (see P1-4).
- Reduce map re-compilation cost in hot paths (already cached in
  `domain_alignment`).

## Delivered increment 1 (2026-12-13)

Files:

- `backend/core/relevance/domain_alignment.py` — whole-word keyword matching
  (`_keyword_in`, cached patterns) + inflected astronomy entries.
- `backend/core/cognitive_query_router.py` — `_bayes_posterior`,
  `_labelled_percentage`, `probability:bayes` route before arithmetic;
  `QueryCategory.GENERATION` + `_GENERATION_PATTERNS` before REASONING.
- `backend/core/application/deterministic_answer.py` (new) — certified payload
  for a route whose answer is final (`capability_unavailable`).
- `backend/core/application/ask_service.py` — early return for such routes.
- Tests: `tests/test_residual_2026_12_13_intent_and_domain.py` (9),
  `tests/test_fase531_generation_intent.py` (6),
  `tests/test_fase532_deterministic_route_answer.py` (6).

Verification:

- New tests: 9 + 6 + 6 passed.
- Router/relevance/contract batch (10 files) → 145 passed.
- `tests/test_answer_composer.py tests/test_application_architecture.py
  tests/test_api.py` → 22 passed, 1 failed (`test_web_scan`, pre-existing
  environmental: 0 articles on the sandbox network).
- `ruff check` on all touched files → clean.
- Isolated `/ask` (copy of canonical state, `m8_isolation`, TestClient):
  T3 → HTTP 200, `response_mode=computational`, conf 1.0, 16.10 %;
  T7 → `capability_unavailable`, conf 1.0, honest statement;
  ACTION "crea un file" → `capability_unavailable`;
  T14 → no astronomy classification, honest `low_confidence` abstention.

Not committed: the session policy is commit only on explicit GO.


## Delivered increment 2 (2026-12-14)

Files:

- `backend/core/file_import_integration.py` — `_feed_relations_to_ontology`
  (closed predicate map, exact endpoint resolution, self-loop guard, evidence
  from the source sentence), concept gate inside `_feed_concepts_to_ontology`,
  `relations_onto_added` in the pipeline result.
- `backend/core/cognitive/abstention.py` (new) — abstention topic helpers extracted from `cognitive_router.py` (5,152 → 4,948 lines), re-imported by the router.
- `backend/tests/test_ontology_relation_ingestion.py` (new, 7 tests).
- `backend/tests/test_answer_composer.py` — payload contract updated for the
  P1-7 key `doubt_reasons_detailed` (the failure was found during the analysis
  pass, not by the earlier 15-file batch).

Verification:

- New test files: `test_ontology_relation_ingestion.py` 7, `test_ontology_restore_gate.py` 5 passed. Ontology/import/reasoning batch (6 files): 70 passed; persistence batch (6 files): 46 passed + 1 pinned live-canonical hash (F-09).
- Broader batch (12 files): 148 passed + 1 setup error (external canonical
  writer guard, F-09; the test passes standalone).
- Abstention/router/composer batch (11 files): 75 passed; abstention batch (6 files): 74 passed + 1 guard error (F-09).
- `ruff check` on all touched files: clean.
- Canonical `backend/state.json` was not edited by this increment; the live dev
  uvicorn still rewrites it during long runs (F-09).

Not done (deliberately): rewriting the stored 730 ontology nodes/relations
(would require owner GO and a data migration plan); router split (P3, needs
characterisation tests first).

## Delivered increment 3 (2026-12-17, owner GO: CEI → F-07 → F-09)

Files:

- `backend/api/routes/observatory.py` — `_OBSERVATORY_COMPONENTS`,
  `_component_state`, `_collect_component_states`: merge module states with the
  real components `AEONObservatory.compute_cei()/compute_health()` read; counts
  `evolutionary_memory` from consolidated/ephemeral items. No formula, weight
  or threshold change. Live verification pending backend restart (F-15).
- `backend/core/state_manager.py` — `_rebuild_consolidated_index(memory)` called
  by `AEONState.restore()`; after boot 902 consolidated items are indexed and
  searchable again (F-14; protected `evolutionary_memory.py` untouched).
- `backend/scripts/retrieval_eval.py` — read-only F-07 harness on a temp copy of
  the canonical (isolated via `tests.m8_isolation.isolate`; canonical sha256
  before/after checked equal): 25 queries, precision@5 / recall@5 / hit@5 / MRR
  / out-of-corpus leakage.
- `backend/tests/retrieval_eval_queries.json` (20 labeled + 5 out-of-corpus),
  `tests/test_retrieval_eval_metrics.py` (4),
  `tests/test_observatory_component_contract.py` (4),
  `tests/test_restore_memory_index.py` (2).
- `docs/evaluation/retrieval_evaluation.md`,
  `docs/evaluation/retrieval_eval_baseline_2026-12-17.json`,
  `docs/superpowers/specs/2026-12-17-f09-canonical-governance-proposal.md`.

Verification: the 3 new test files 10 passed; CEI contract + improvement pass +
observatory events + m7 e2e batch 108 passed; restore index + state restore
resilience 9 passed; ruff clean on touched files. Baseline F-07 metrics: P@5
0.0, R@5 0.0, hit@5 0.0, MRR 0.0, OOC leakage 1.0, ephemeral share 1.0.

Follow-up 2026-12-17 (owner "continua") — F-09 Option 2 implemented:
`tests/conftest.py` `live_canonical` opt-in marker
(`AEON_VERIFY_LIVE_CANONICAL=1`) + `select_blocking_findings` (in-process write
always blocks; external writer blocks only in verify mode);
`scripts/canonical_status.py` (`status`/`verify`, read-only); Makefile
`dev-backend`/`start-backend` default `read_only` (`PERSIST=1` or
`AEON_PERSISTENCE_POLICY=authorised` for writer); 17 live-canonical test
items + 1 module marked; `tests/test_f09_canonical_governance.py` 8 passed;
targeted batch 124 passed, 7 skipped; ruff clean. Live `verify` exits 1 on the
drifted blob, as intended.

Follow-up 2026-12-17 (owner GO "go") — F-07 fix implemented:
`core/evolutionary_memory.py` (protected, re-certified
`c02dbe80ffd88e5b` → `74d12d5c8be14ac6`, source==module==disk 3/3 clean
subprocess, history comment in `core/fase518.py`) merges ephemeral and
consolidated candidates by score instead of ephemeral-first truncation;
optional `query_text` adds IT/EN stopword-filtered IDF lexical support
(`score = cosine + 0.8 * lexical`) with relevance gate (cosine ≥ 0.56, or
cosine ≥ 0.30 + lexical ≥ 0.35 + coverage > 0.50); cache key includes query
text and invalidation resets the token index.
`core/application/retrieval_stage.py` (`retrieve_memory`) and
`core/cognitive_router.py` forward the question when `query_text` is
supported; legacy callers unchanged. Tests `tests/test_f07_memory_retrieval.py`
(6) + `tests/test_f07_retrieval_stage_query.py` (2), written RED first;
`scripts/retrieval_eval.py` passes the question to `retrieve`. Post-fix eval on
a snapshot copy (sha256 `8cf206a4…`, unchanged): P@5 0.15, R@5 0.3833, hit@5
0.50, MRR 0.475, OOC leakage 0.0, ephemeral share 0.0 — report
`docs/evaluation/retrieval_eval_f07_fix_2026-12-17.json`. Targeted batch 173
passed, 2 skipped; ruff clean.

Follow-up 2026-12-17 (owner GO "go") — F-09 D3 canonical recertification
executed: live stack stopped and drained (run.sh PID 92838 + uvicorn 92844 +
frontend 92952), canonical frozen stable 3/3 at `6d73bc9c…` (63.072.139 B),
pre-image + MANIFEST in `~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131/`,
manifest `11de6092…` unchanged. Updated `.audit_p0_hashes.json`,
`CERTIFIED_STATE`, 4 `PINNED_CANONICAL_SHA256`, re-measured
census/rc8 content expectations on the frozen blob and RC-10
`FROZEN_RUN_DIGEST` (`b25e42bf…`, 6 seeds). `canonical_status.py verify` exit
0 / stale pins 0; live_canonical suite 116 passed, rc10 11 passed; targeted
batch 287 passed, 13 skipped; ruff clean. F-08 battery rc8_f B6/B8b fixture
aligned 2026-12-17 (9 passed, 1 skipped), P1 restored-boot pin re-measured on
`6d73bc9c…` (7 passed) and hypothesis-engine dangling-edge guard added
(2 tests); remaining failures are owner-gated (P5 reorder cluster, iale_15_19,
asc_2).

Follow-up 2026-12-19 — full-suite residue sweep (no protected file, no
threshold/formula change): `hypothesis_engine` dangling-edge guard fixed the
reorder cluster/`iale_15_19`/`asc_2`; `state_manager.restore()` cleared append
lists before `load_state()` (no more duplicated traces/history/blobs);
`persist(force=True)` waits on `_save_lock`; `web_scanner` follows redirects;
`/reset` keeps `_LazyAttr` proxies; conftest resets rate-limit buckets,
waits pending saves and resets `web_files._scanner_wired`; chat-turn `_Q` has
`.content`. External `--persist` writers were stopped (PID 60938, restart
2411, restart 2706) and the stack relaunched read-only (run.sh PID 2852,
uvicorn PID 2859); canonical recertified `e46a674c…` (63.100.546 B, manifest
`11de6092…` unchanged, previous `6d73bc9c…` retained as history, void
intermediates `8caf1639…`/`c009c846…`/`37e523bc…`/`70ee3e21…` documented,
pre-images in `~/AEON_quarantine/state_*_recert_20261219_*`).
`canonical_status.py verify` drift False, pins 6 stale 0. RC-10 Gate 0
nondeterminism (`b25e42bf…` vs `0d1d21f3…`, confidence only on q072/q073/q075)
was root-caused to the 30 s ACTIVE runtime tick mutating neuron
`internal_state` read by `_compute_neuron_agreement`; `run_node.py` now
quiesces the node's background runtime before ingest
(`test_gate0_runner_quiesces_background_runtime_before_ingest`; gate module
12 passed in 182.80 s, digest unchanged). Final full-suite sweep with
`AEON_VERIFY_LIVE_CANONICAL=1`: **7150 passed, 17 skipped, 3 xfailed, 0 failed**
in 16m30s.

Not done (deliberately): no commit. Status remains **DEVELOPMENT READY**.

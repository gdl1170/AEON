# AEON — Production Readiness

**Current status: DEVELOPMENT READY.** Not a production candidate.

Reason: the user-facing defects closed on 2026-12-13/14 (domain substring
routing, deterministic probability, GENERATION/ACTION routing, fragment
admission, abstention taxonomy) are fixed and covered by regression tests, and
on 2026-12-17 retrieval was measured for the first time and F-07 fixed
(P@5 0.0 → 0.15, R@5 0.0 → 0.3833, hit@5 0.0 → 0.50, MRR 0.0 → 0.475, OOC
leakage 1.0 → 0.0 on a 902-item snapshot; protected `evolutionary_memory.py`
re-certified with owner GO), and support defects were fixed (F-14 restore
index, F-15 CEI/health components). On 2026-12-19 the platform residue was
closed without threshold changes (dangling-edge guard, restore duplication,
forced-persist lock wait, scanner redirects, `/reset` lazy bindings, test
isolation fixes); external `--persist` writers were stopped and the stack
relaunched read-only, canonical recertified `e46a674c…` (manifest
`11de6092…` unchanged, `canonical_status.py verify` drift False, pins 6 stale
0), and RC-10 Gate 0 was made deterministic. Final full-suite sweep with
`AEON_VERIFY_LIVE_CANONICAL=1`: **7150 passed, 17 skipped, 3 xfailed, 0 failed**
in 16m30s (rc=0). Retrieval recall is still moderate; security/frontend/
crash-safety were not verified in this pass.

## What would have to be true

| Condition | State |
|---|---|
| One canonical path per request class | PARTIAL — COMPUTATIONAL, ACTION and GENERATION have a terminal deterministic answer; KNOWLEDGE keeps the full pipeline |
| Intent recognition verified (act, object, expected result) | PARTIAL — GENERATION/ACTION/TRANSFORMATION are separated from KNOWLEDGE; no object/result model |
| Domain routing verified | PARTIAL — substring defect fixed; still lexicon-based |
| Retrieval evaluated with precision/recall/ranking | YES — measured 2026-12-17 baseline (P@5 0.0, R@5 0.0, hit@5 0.0, MRR 0.0, OOC leakage 1.0) and post-fix (P@5 0.15, R@5 0.3833, hit@5 0.50, MRR 0.475, OOC leakage 0.0) on 25 queries; F-07 **FIXED**, recall still moderate (`retrieval_evaluation.md`) |
| Abstention calibrated and classified by cause | PARTIAL — `doubt_reasons_detailed` exposes the five kinds; the capability kind is derived from the route or a closed-class planning signal, not from a full capability model |
| Deterministic reasoning on solvable inputs | PARTIAL — arithmetic, unit conversion and Bayesian posterior yes |
| Code generation / isolated execution | NO — capability truly absent, correctly reported as absent |
| Frontend parity | NON VERIFICATA |
| Persistence crash safety | PARTIAL — atomic + lock implemented; crash injection not verified |
| Security review | NON VERIFICATA in this pass |
| Full suite green | YES — final 2026-12-19 sweep with `AEON_VERIFY_LIVE_CANONICAL=1`: 7150 passed, 17 skipped, 3 xfailed, 0 failed in 16m30s (rc=0); canonical `e46a674c…` stable under read-only stack PID 2852/2859 |

## Evidence behind the statement

- New: `backend/tests/test_residual_2026_12_13_intent_and_domain.py` (9 passed),
  relevance/router batch 165 passed, isolated `/ask` T3 = 16.10 % with
  `response_mode=computational`.
- New: `test_fase533_concept_fragment_gate.py` (10 passed; "Mancano",
  "progettati", "progettano" rejected with flag "forma verbale"; "stati",
  "risultato", "poteri" survive) and `test_fase534_abstention_taxonomy.py`
  (8 passed, including a subprocess HTTP probe: T14 payload carries
  `capability_unavailable`, `no_knowledge`, `low_confidence`,
  `classifier_uncertain`; `doubt_reasons` stays a list of strings).
- Existing: `/ask` "cos'è il python" → `domain_knowledge`, conf 0.411,
  `processing_path=knowledge_graph` on an isolated state copy.
- New 2026-12-17: `tests/test_observatory_component_contract.py` (4 passed;
  CEI > 0 all dims with the real component contract) and
  `tests/test_restore_memory_index.py` (2 passed; 902 restored ids indexed and
  searchable). F-07 harness: `scripts/retrieval_eval.py` +
  `tests/retrieval_eval_queries.json` + `tests/test_retrieval_eval_metrics.py`
  (4 passed); baseline report `retrieval_eval_baseline_2026-12-17.json`.
- F-07 fixed 2026-12-17 (owner GO): protected `evolutionary_memory.py`
  re-certified `c02dbe80ffd88e5b` → `74d12d5c8be14ac6`; `test_f07_memory_retrieval.py`
  (6) + `test_f07_retrieval_stage_query.py` (2) green; targeted batch 173
  passed, 2 skipped; post-fix report `retrieval_eval_f07_fix_2026-12-17.json`
  (P@5 0.15, R@5 0.3833, hit@5 0.50, MRR 0.475, OOC leakage 0.0, ephemeral
  share 0.0).
- F-15 live verified 2026-12-17 after restart with new code:
  `/api/v1/observatory/cei` = 0.3721 (was 0.0), health `ontology_health` 1.0
  and `reasoning_quality` 0.409 (were low/0.0).
- 2026-12-19 full-suite sweep: 7119 passed, 46 skipped, 3 xfailed, 1
  environmental failure (`test_benchmark_gate1_canonical_untouched`: external
  live stack PID 60938 rewrote `backend/state.json` during the test; passed
  isolated). After stopping the external `--persist` writers and relaunching
  read-only (PID 2852/2859), the final full-suite sweep with
  `AEON_VERIFY_LIVE_CANONICAL=1` was **7150 passed, 17 skipped, 3 xfailed,
  0 failed** in 16m30s (rc=0). `test_reset_route_lazy_binding.py`,
  `test_hypothesis_chain_guard.py`, `test_restore_reasoning_traces.py` written
  RED first and green.
- Canonical recertified 2026-12-19 (owner GO "fix all problem"): `e46a674c…`
  (63.100.546 B, mtime 07:47:13, manifest `11de6092…` unchanged), stable 3/3
  over 62 s with read-only stack (health `persistence_policy=read_only`,
  `canonical_write_capability=false`). Previous authority `6d73bc9c…` kept in
  `_p0_state_superseded_2026-12-19_recert`; void intermediates
  `8caf1639…`/`c009c846…`/`37e523bc…`/`70ee3e21…` documented; pre-images in
  `~/AEON_quarantine/state_*_recert_20261219_*`. `canonical_status.py verify`
  drift False, manifest matches pin, pins 6 stale 0.
- RC-10 Gate 0 fixed 2026-12-19: the 30 s autonomous runtime tick calls
  `Neuron.activate` on live memory items, mutating `internal_state` read by
  `ConfidenceEngine._compute_neuron_agreement`; tick placement flipped the
  digest (`b25e42bf…` vs `0d1d21f3…`) on q072/q073/q075 confidence only.
  `run_node.py::_quiesce_background_runtime` stops the node's background
  runtime before ingestion; new test
  `test_gate0_runner_quiesces_background_runtime_before_ingest`; gate module
  12 passed in 182.80 s, pinned digest `b25e42bf…` unchanged.
- F-09 D3 executed 2026-12-17 (owner GO "go"): canonical recertified
  `99b2f6a9…` → `6d73bc9c…` at stack stopped; registry/pins/re-measured
  expectations updated, `canonical_status.py verify` exit 0, pre-image in
  quarantine; backend restarted read-only.
- F-11 fixed 2026-12-17: abstention topic rejects a clause-initial
  3rd-singular/imperative verb and never crosses sentence punctuation;
  isolated `/ask` T2 now "dati sugli ordini", T14 "costi iniziali";
  `tests/test_f11_abstention_topic.py` 4 passed, related batch 425 passed.
- Remaining open items: none owner-gated in code/contracts any longer. The
  former reorder-preference-dilution cluster (psc_3, psc_6, pscr_7, pscr_9,
  vsc_r2, vsc_r4, vsc_r6), `test_iale_15_19` and `test_i_asc_2` were root-caused
  to the `hypothesis_engine` dangling-edge crash and fixed with no
  threshold/formula change; `restore()` trace duplication, `persist(force=True)`
  lock race, web-scanner redirects, `/reset` stale lazy bindings, web-scan
  callback reset and cross-test rate-limit pollution were fixed. Final
  full-suite sweep 2026-12-19 with `AEON_VERIFY_LIVE_CANONICAL=1`: 7150 passed,
  17 skipped, 3 xfailed, 0 failed (16m30s, rc=0); canonical recertified
  `e46a674c…` and read-only stack serving. Retrieval recall remains moderate
  (English encoder on Italian questions).

## What is explicitly *not* claimed

- The system is not "production ready"; no security audit, no frontend run, no
  crash-injection run happened in this pass.
- No capability in `capability_matrix.md` marked UNAVAILABLE exists behind a
  flag.

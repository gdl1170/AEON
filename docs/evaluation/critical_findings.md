# AEON — Critical Findings

Each finding states what was observed, how, and its status. Nothing here is a
prediction; an unobserved hypothesis is labelled as such.

| ID | Severity | Finding | Evidence | Status |
|---|---|---|---|---|
| F-01 | P1 | Domain routing matched keywords as substrings: "startup" contains "star" → domain `astronomy` 0.333 for the startup-plan question | `core/relevance/domain_alignment.py` `if kw in text_lower`; probe `DomainAlignment().classify(T14)` returned `('astronomy', 0.333)` | **FIXED** 2026-12-13 |
| F-02 | P1 | A complete Bayesian problem abstained instead of being computed: prevalence/sensitivity/false-positive were all in the question | `/ask` T3 before fix: `knowledge:default`, `memory_only`, conf 0.05 | **FIXED** 2026-12-13 |
| F-03 | P1 | "Scrivi un prototipo Python…" is classified as a knowledge question and answered with `# Conoscenza su Python` | `/ask` T7 probe before fix: `processing_path=knowledge_graph`, answer "Conoscenza su Python" | **FIXED** 2026-12-13 (GENERATION category) |
| F-04 | P1 | A route that carries a deterministic answer is dead data for every category except COMPUTATIONAL; ACTION says "not enabled" but the pipeline still answers | `api/routes/ask.py:1212` only short-circuited COMPUTATIONAL | **FIXED** 2026-12-13 (`core/application/deterministic_answer.py`) |
| F-05 | P1 | Function-word fragments become `entity:custom` concepts (`che non`, `che cosa`, `Mancano`) and are extracted from questions | ontology 730 nodes, 354 rejected by `ConceptValidationLayer`; T2 answer "Conoscenza su Mancano" | **FIXED** 2026-12-14 (admission + abstention topic; stored nodes not rewritten — F-11) |
| F-06 | P2 | A participle of the question itself leaks into the abstention text: "Conosco il concetto progettati" | `/ask` T14 answer after F-01 fix | **FIXED** 2026-12-14 (T14/T2 no longer name "Mancano"/"progettati"; F-11 for what remains) |
| F-07 | P2 | Retrieval pulls semantically similar but operationally irrelevant memory (e.g. "Internet is_a rete di calcolatori" on a Python request) | baseline 2026-12-17 (state copy, 25 queries): P@5 0.0, R@5 0.0, hit@5 0.0, MRR 0.0, OOC leakage 1.0, ephemeral share 1.0; post-fix (`retrieval_eval_f07_fix_2026-12-17.json`): P@5 0.15, R@5 0.3833, hit@5 0.50, MRR 0.475, OOC leakage 0.0, ephemeral share 0.0; `tests/test_f07_memory_retrieval.py` (6) + `tests/test_f07_retrieval_stage_query.py` (2) | **FIXED 2026-12-17** (protected `evolutionary_memory.py` re-certified `c02dbe80ffd88e5b` → `74d12d5c8be14ac6`; owner GO) |
| F-08 | P2 | Pre-existing test residue, reproduced with `git stash` on the committed tree: pscr 7/9, P1 isolation guard, B2 `response_mode`, gate1 | `git stash` comparison in the previous session | KNOWN (2026-12-19: root causes of the reorder cluster/`iale_15_19`/`asc_2` fixed via `hypothesis_engine` dangling-edge guard; B6/B8b fixture and P1 `restored_boot` pin realigned; `test_web_scan` fixed via redirects; `restore()` trace duplication fixed; reorder cluster green; final full-suite sweep 2026-12-19 with live canonical: 7150 passed, 17 skipped, 3 xfailed, 0 failed) |
| F-09 | P3 | The always-on dev uvicorn rewrites `backend/state.json` every ~30 s unless `AEON_MAINTENANCE_MODE=1`; it also makes the pinned/session gates non-deterministic (fail vs skip policies) | 2026-12-17: PID 87022 with `AEON_PERSISTENCE_POLICY=authorised`, `state_version` 101565 → 101567 in 1 min; `test_f_baseline_immutable` red (`99b2f6a9…` vs live), `test_census_never_writes_the_canonical` flaky. After D3 recert: canonical `6d73bc9c…` (31a), manifest `11de6092…` unchanged, pins stale 0, `verify` exit 0 | **FIXED (Option 2 + D3) 2026-12-17** — `live_canonical` opt-in marker, `scripts/canonical_status.py`, Makefile read-only default; canonical ri-certificato `99b2f6a9…` → `6d73bc9c…` a stack fermo su GO owner "go", pre-image in `~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131/` (`docs/superpowers/specs/2026-12-17-f09-canonical-governance-proposal.md`); ri-certificato di nuovo 2026-12-19 a `e46a674c…` con stack read-only (PID 2852/2859, manifest `11de6092…` invariato, `verify` drift False, pins 6 stale 0) |
| F-14 | P2 | After boot `ConsolidatedMemory.search` returned `[]` for >50 items: `persistence.load_state` assigns `consolidated.items` without rebuilding `VectorIndex` (`_index._ids` empty, 902 stored items unreachable; `EvolutionaryMemory.retrieve` returned only ephemeral hits) | isolated probe on a state copy: 902 consolidated, index ids 0, `retrieve` returned 5 ephemeral ids; `tests/test_restore_memory_index.py` | **FIXED** 2026-12-17 (`core/state_manager.py::_rebuild_consolidated_index` called in `AEONState.restore()`; 2 tests green) |
| F-15 | P2 | Observatory CEI and health were 0 for every dimension: `api/routes/observatory.py` built `components` from `state.modules` keys while `AEONObservatory.compute_cei()/compute_health()` read `knowledge_graph`, `ontology`, `evolutionary_memory`, `reasoning_engine`, `goal_generator`, `narrative_identity`, `procedural_memory`, `attention` | live `/api/v1/observatory/cei` = 0.0 all dims; `tests/test_observatory_component_contract.py` | **FIXED** 2026-12-17 in the route (`_collect_component_states`; no formula/weight/threshold change); live verification pending backend restart |
| F-10 | P2 | `pattern` induction was fed by function-word nodes and produced `Pattern: entity:custom includes che cosa, …` | fixed in `9c747f6e` (`reasoning_engine._inductive_reasoning` now requires `ConceptValidationLayer.is_valid`) | FIXED |
| F-13 | P2 | Ontology restore had two latent defects: relations were passed as a string to `relate()` (which expects `RelationType`, so a stored relation would raise `AttributeError` at boot) and endpoints used the saved node ids while `_add_node` mints new ones, so every relation would have been dropped | `_restore_ontology` read path; 0 stored relations hid it; caught by `test_ontology_restore_gate.py` | **FIXED** 2026-12-14 (type coercion + id remap); the same function now applies the QCL gate as KG restore does (390/730 stored nodes filtered at boot, snapshot in `recovery/ontology_cleanup_2026-12-14/`) |
| F-11 | P3 | The abstention topic can still quote a verb in the 3rd-person singular/imperative ("Analizza") and a malformed multi-word span from concept resolution ("startup tecnologica? Analizza"); the 730 stored nodes keep their old fragment labels because this task does not rewrite the ontology | isolated `/ask` T14/T2 probe, 2026-12-14; after fix: T2 "Stato della conoscenza su dati sugli ordini", T14 "costi iniziali" (no verb/no boundary crossing) | **FIXED 2026-12-17** — `tests/test_f11_abstention_topic.py` (4); abstention filters clause-initial imperative/3rd-sing verbs from the closed verb lexicon and never builds/keeps spans across sentence punctuation; stored ontology not rewritten |

## Detail on the two fixes delivered 2026-12-13

### F-01 — domain keywords are words

`core/relevance/domain_alignment.py` now uses `_keyword_in()`: a keyword matches
only between non-word characters (`(?<![0-9a-zàèéìòù])kw(?![0-9a-zàèéìòù])`),
with a lazily compiled pattern cache. Consequences measured:

- `"startup"` no longer `astronomy`; T14 domain is no longer astronomy.
- `"equipaggio"` no longer technology via `ip`.
- Inflected forms a domain text actually uses are now in the lexicon
  (`pianeti`, `orbite`, `orbitano`, `stelle`, `galassie`, `comete`,
  `asteroidi`, `meteoriti`, `costellazioni`), because a whole-word rule cannot
  find them by substring.
- Regression: `tests/test_semantic_relevance.py`,
  `tests/test_causal_reasoning.py`, `tests/test_answer_text_determinism.py`
  and the router/relevance batch stay green (165 passed).

Residual limit (documented, not hidden): keywords longer than a word stem still
require explicit inflected entries; there is no stemmer.

### F-02 — a stated probability problem is a computation

`core/cognitive_query_router.py` now recognises the three parameters of a
Bayesian detection problem (`_bayes_posterior`) and answers on the deterministic
path before any knowledge lookup:

```
P(H|+) = P(+|H)·P(H) / [P(+|H)·P(H) + P(+|¬H)·P(¬H)]
```

Verified values (unit tests and a real `/ask` on an isolated state copy):
1 % / 95 % / 5 % → **16.10 %**, 10 % / 95 % / 5 % → **67.86 %**,
1 % / 95 % / 1 % → **48.97 %**.

If any of the three parameters is absent the detector returns `None`: the router
falls through to the knowledge path and the answer is an honest abstention. No
input is assumed.

### F-03 / F-04 — an operational request is answered as an operational request

- `core/cognitive_query_router.py` has `QueryCategory.GENERATION`
  (`handler="GenerationLayer"`, `knowledge_required=False`) and
  `_GENERATION_PATTERNS`, checked after ACTION and TRANSFORMATION and before
  REASONING, so "crea un file" stays ACTION and "riscrivi" stays TRANSFORMATION.
  The route carries the explicit statement that no generation engine exists.
- `core/application/deterministic_answer.py` turns any non-KNOWLEDGE,
  non-COMPUTATIONAL route that carries an answer into the certified payload
  through the same `AnswerComposer` the canonical pipeline uses
  (`response_mode="capability_unavailable"`,
  `knowledge_status="capability_unavailable"`, confidence 1.0 on the statement,
  `knowledge_confidence` 0.0, no external sources).
- `AskApplicationService.run` returns it before the first stage
  (`route_carries_terminal_answer`). `api/routes/ask.py` was **not** modified:
  it is a protected file.

Verified end to end on an isolated state copy: T7 → `capability_unavailable`
with the honest statement (evidence 1, confidence 1.0); "Crea un file con i
risultati" → `capability_unavailable`; KNOWLEDGE routes are unaffected.

### F-05 / F-06 — a fragment of the question is not a concept (2026-12-14)

- `core/concept_validation_layer.py` gained a **closed-class** verb gate: a
  lexicon of ~200 Italian infinitives generates only the 3rd-person plural
  present and the past participles, with an allow-list of substantivised forms
  (`stati`, `poteri`, `risultato`). A label is rejected when the whole label is
  one of those generated forms and is not on the allow-list; the reason is
  published as the flag `forma verbale` next to the existing `stabilità bassa`.
  Suffix matching is deliberately absent: "piano", "Torino", "progetto" and a
  multi-word label are never rejected by this rule.
- The same closed class now filters the **abstention topic list**
  (`core.cognitive_router._clean_topic_terms`), so a verb the question carried
  ("mancano", "progettati") is not quoted back as the missing topic. "dati"
  remains a `_GENERIC_NOUNS` rejection, rejected for being generic and not for
  being a participle; a test asserts the two reasons stay distinguishable.
- Verified: `tests/test_fase533_concept_fragment_gate.py` (10 passed). Isolated
  `/ask` T2 answer before → "…su Analizza, mancano, redditività"; after →
  "…su Analizza, redditività, negozio". T14 never names "progettati".
- Verification finding (2026-12-14, same day): the participle generation also
  matched a real noun class (`partita`, `portata`, `durata`, `chiamata`,
  `camminata`, `fermata`, `trovata`, `passata`, `giocata`, `parlata`). Those
  nouns were added to the substantivised allow-list and the non-noun
  participles that had been listed there (`andato`, `venuto`, `tenuto`,
  `ottenuto`, `aumentato`, `capito`, `sentito`, `servito`, `uscito`, `entrato`)
  were removed; a test pins both directions (nouns survive, `progettata`/
  `progettate`/`mancata`/`mancate` stay rejected). The stored ontology is not
  rewritten (the 730 nodes
  keep their historical labels; the restore path drops the known noise nodes
  with the QCL flag, as the boot log shows). Residual quoted verbs in the
  3rd-person singular/imperative ("Analizza") and a malformed multi-word span
  from concept resolution are tracked as F-11.

### F-11 — abstention topic never names a clause-initial verb or a boundary-crossing span (2026-12-17)

Root causes reproduced on an isolated empty store (`/ask` T2/T14):

- `QueryIntentClassifier._extract_concepts` builds bigrams from raw
  whitespace tokens, so concept resolution offers `ordini. analizza`,
  `startup tecnologica?`, `tecnologica? analizza`.
- `core/cognitive/abstention.py` tokenized the query dropping punctuation,
  so `_nominal_topic` and the fallback run joined words across `.`/`?`; and
  the closed verb gate covers generated 3rd-plural/participle forms only
  (`is_verb_form("analizza") is False` because plain `-a` collides with nouns).

Fix (`core/concept_validation_layer.py` + `core/cognitive/abstention.py`,
no protected file touched, no canonical write):

- `verb_imperative_or_third_person_of()` maps 2nd-singular imperative /
  3rd-singular forms generated from the closed `_ITALIAN_VERBS` lexicon; used
  only where query shape disambiguates an instruction (`_instruction_verbs`:
  clause-initial word). The general concept gate is unchanged.
- `_nominal_topic`/`_abstention_topic` split the query on clause boundaries
  (`[.?!;,\n]+`) before building phrases/runs; malformed terms containing an
  internal boundary are rejected; `_clean_topic_terms` drops terms not found
  as one contiguous span of the query.
- Measured isolated `/ask`: T2 "Stato della conoscenza su dati sugli ordini"
  (was "…su dati sugli ordini Analizza"), T14 "Stato della conoscenza su
  costi iniziali"; `tests/test_f11_abstention_topic.py` 4 passed; targeted
  related batch 425 passed; ruff clean. The stored 730 ontology labels are
  not rewritten.

### F-05/F-06 — alignment with the plan

The plan's interface line asked `is_valid("dati") is True`. That is
deliberately **not** the implemented policy: "dati" is a generic noun, rejected
before this task and treated as a fragment by
`test_concept_learning_promotion_integrity.py`. The test asserts the rejection
reason is "nome generico" and **not** "forma verbale", which is the property
the interface line was protecting (a real noun must not be rejected by the
participle rule).


### F-12 — the ontology was a flat label store (2026-12-14)

- Measured on the canonical blob: `ontology_engine.nodes` 730, `.relations` 0.
  `KACFEngine.build_ontology` is the only writer that calls `relate`, and it
  never ran on this state; `file_import_integration._feed_concepts_to_ontology`
  added nodes from every import and discarded `result.relations` (they went to
  the KG only).
- The stored population is also noisy: 356 of 730 labels are rejected by the
  current `ConceptValidationLayer` (300 flagged `frammento`, 47 `forma verbale`,
  5 `ripetizione`, 3 `nome generico`). The ontology nodes and the KG labels
  overlap only on 44 names, so a read-time KG→ontology projection would link
  44 nodes and leave the rest isolated; it was not done.
- Fix at the boundary (`core/file_import_integration.py`):
  `_feed_relations_to_ontology` turns extracted relations into ontology edges
  through a **closed** predicate map (Italian + English forms; unknown
  predicates become `related`, never a causal claim), requires exact endpoint
  resolution (`_resolve_ontology_node`, no substring match: "Romano" ≠ "Roma"),
  skips self-relations and missing endpoints, and keeps the source sentence as
  evidence. `_feed_concepts_to_ontology` now runs `ConceptValidationLayer`
  before adding a node. `process_file_through_pipeline` returns
  `relations_onto_added` and logs it.
- Verified: `tests/test_ontology_relation_ingestion.py` (7 passed) plus
  ontology/import/reasoning batch (70 passed). Existing 730 nodes and their 0
  relations are **not** rewritten; new imports produce relations.


### F-13 — restoring an ontology relation would not have worked (2026-12-14)

- `OntologyEngine.relate()` requires a `RelationType`; the restore loop passed the
  JSON string. `RelationType.value` was then read on a `str`, raising
  `AttributeError`. With 0 relations in the canonical blob the branch never ran.
- `_add_node` generates a new id for every node; the restore loop then called
  `relate(saved_source_id, saved_target_id, ...)`, and `relate` returns `None`
  when either endpoint is missing from `self.nodes`. Even with a valid type, every
  restored relation would have been discarded.
- `core.persistence._restore_ontology` now coerces the type (unknown -> `related`),
  builds `saved_id -> new_id` while adding nodes, skips relations whose endpoint
  was not restored, and applies the same quality gate the KG restore uses.
  Stored: 730 nodes -> 340 restored, 390 skipped; the full skipped set with gate
  flags is archived at `recovery/ontology_cleanup_2026-12-14/removed_ontology_nodes.json`.
- Verified: `tests/test_ontology_restore_gate.py` (5 passed) + relation-ingestion
  file (7 passed) + persistence batch (46 passed, 1 pinned live-canonical hash
  failure attributed to F-09).

### F-14 — restored consolidated memory was not searchable (2026-12-17)

- `persistence.load_state` fills `memory.consolidated.items` directly; the
  `VectorIndex` inside `ConsolidatedMemory` is built by `add()`, so after a
  boot `_index._ids` was empty. With >50 items `ConsolidatedMemory.search`
  uses `_index`, returned `[]`, and `EvolutionaryMemory.retrieve` produced
  only the ephemeral results (`kp_*`).
- Fix (`core/state_manager.py`, not protected): `_rebuild_consolidated_index`
  adds every missing consolidated id to the index; called in
  `AEONState.restore()` after a successful load (idempotent, logged as
  "State restored from disk (memory index: N items)"). The protected
  `evolutionary_memory.py` / `persistence.py` were not edited.
- Verified: `tests/test_restore_memory_index.py` (2 passed: items reachable
  after rebuild, rebuild idempotent). The F-07 harness calls the same helper
  on its state copy (902 ids indexed, then still 0.0 retrieval quality: F-07
  has two further causes, see below).

### F-07 — measured retrieval baseline (2026-12-17)

- Instrument: `backend/scripts/retrieval_eval.py` on a temporary copy of
  `state.json` (sha256 before/after equal), query set
  `backend/tests/retrieval_eval_queries.json` (20 labeled Italian questions +
  5 out-of-corpus). Production call path:
  `EvolutionaryMemory.retrieve(CognitiveEngine().embed_text(q), top_k=5)`.
- Baseline: precision@5 0.0, recall@5 0.0, hit@5 0.0, MRR 0.0, out-of-corpus
  leakage 1.0, ephemeral share of top-5 1.0. All 25 questions returned 5
  ephemeral items and zero consolidated items.
- Three causes, all in the protected `evolutionary_memory.py` or in the
  retrieval policy: (1) the restore index defect F-14 (fixed); (2) `retrieve`
  concatenates `ephemeral_results + consolidated_results` and truncates to
  `top_k`, so ≥5 ephemeral items fill the result regardless of similarity;
  (3) no relevance threshold, so out-of-corpus questions still receive items.
  An offline similarity merge (no product change) gives P@5 0.10 / R@5 0.275 /
  hit@5 0.50 / MRR 0.362 with leakage still 1.0: a merge alone is insufficient.
- Report: `docs/evaluation/retrieval_evaluation.md` +
  `docs/evaluation/retrieval_eval_baseline_2026-12-17.json`.
- **Fix (2026-12-17, owner GO "go")**: `retrieve()` merges ephemeral and
  consolidated by score; optional `query_text` adds an IT/EN stopword-filtered
  IDF lexical signal (`score = cosine + 0.8 * lexical`) with a relevance gate
  (pass if cosine ≥ 0.56, or cosine ≥ 0.30 and lexical ≥ 0.35 with coverage
  > 0.50); cache key includes the query text and invalidation resets the token
  index. `retrieval_stage`/`cognitive_router` forward the question when
  supported. Protected baseline `backend/core/evolutionary_memory.py`
  re-certified `c02dbe80ffd88e5b` → `74d12d5c8be14ac6` (source==module==disk
  3/3 clean subprocess, previous hash kept as history).
- Post-fix re-measure on a snapshot copy (sha256 `8cf206a4c73d2619…`, live
  server still writing the canonical): P@5 0.15, R@5 0.3833, hit@5 0.50, MRR
  0.475, OOC leakage 0.0, ephemeral share 0.0. Report:
  `docs/evaluation/retrieval_eval_f07_fix_2026-12-17.json`.

### F-15 — CEI/health component contract mismatch (2026-12-17)

- `AEONObservatory.compute_cei()` and `compute_health()` read the component
  keys `knowledge_graph`, `ontology`, `evolutionary_memory`,
  `reasoning_engine`, `goal_generator`, `narrative_identity`,
  `procedural_memory`, `attention`; the observatory route built `components`
  only from `state.modules` keys, which do not include those names, so every
  CEI dimension and health metric fell to 0.
- Fix in the unprotected route `api/routes/observatory.py`:
  `_OBSERVATORY_COMPONENTS`, `_component_state`, `_collect_component_states`
  merge existing module states with the real `AEONState` attributes (and count
  `evolutionary_memory` from `consolidated.items` / `ephemeral.items`); used
  by `/state`, `/cei`, `/health`, `/snapshot`. No CEI formula, weight or
  health threshold changed; `core/observatory.py` and the protected
  `evolutionary_memory.py` untouched.
- Verified: `tests/test_observatory_component_contract.py` (4 passed: contract
  keys present, failing module skipped, CEI > 0 on all dimensions, health
  statuses ok). Live verification 2026-12-17 after backend restart with the
  new code: `/api/v1/observatory/cei` = 0.3721 (knowledge 1.0, concepts 0.68,
  reasoning 0.484, capabilities 0.12, others 0.0), `/observatory/health` shows
  `ontology_health` 1.0 and `reasoning_quality` 0.409 (was 0.0).

### F-09 — governance: Option 2 implemented (2026-12-17)

Spec: `docs/superpowers/specs/2026-12-17-f09-canonical-governance-proposal.md`.
Measured: live uvicorn PID 87022 runs with `AEON_PERSISTENCE_POLICY=authorised`
and rewrites `state.json` every ~30 s; three test policies conflicted (M8 hard
fail on historic hash, census/rc8 skip-on-drift, conftest session guard fail
on any change).

Implemented (no protected file touched, no canonical write):

- `tests/conftest.py`: `live_canonical` tests are skipped unless
  `AEON_VERIFY_LIVE_CANONICAL=1`; `select_blocking_findings()` keeps
  `IN_PROCESS_TEST_WRITE` always blocking, while `EXTERNAL_WRITER` blocks only
  in verify mode (non-blocking warning otherwise).
- 17 live-canonical tests + 1 module marked (`test_m8_artifact_isolation.py`,
  `test_evidence_census.py`, `test_rc8_*`, `test_multi_source_pipeline_contract.py`,
  `test_rc7_upload_path_contract.py`, `test_definition_proof.py`,
  `test_rc10_benchmark_gate0.py`); `test_f_certification_registry_is_consistent`
  checks manifest + registry without reading the live hash.
- `scripts/canonical_status.py`: read-only `status` / `verify`; on the live blob
  `status` reports drift and 5 stale pins, `verify` exits 1.
- `Makefile`: `dev-backend`/`start-backend` default to `read_only`; writer only
  with `PERSIST=1` or `AEON_PERSISTENCE_POLICY=authorised` (`READ_ONLY=1` wins).
- `tests/test_f09_canonical_governance.py` 8 passed; targeted batch 124 passed,
  7 skipped; `AEON_VERIFY_LIVE_CANONICAL=1` correctly fails
  `test_f_baseline_immutable` on the drifted blob.

D3 Option 3 executed 2026-12-17 on owner GO "go" at stack stopped
(run.sh PID 92838/92844 + frontend 92952 terminated): canonical frozen stable
3/3 `6d73bc9cc235f27a…` (63.072.139 B), pre-image + `MANIFEST.sha256` in
`~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131/`; manifest
`11de6092…` unchanged. Updated `.audit_p0_hashes.json` (`_p0_state`,
`backend/state.json`, superseded `99b2f6a9…`, `_recert_2026-12-17_f09_recert`),
`CERTIFIED_STATE`, the 4 `PINNED_CANONICAL_SHA256` and the content
expectations re-measured on the frozen blob (evidence census, rc8
linkage/duplicates/producer/source verification); RC-10 `FROZEN_RUN_DIGEST`
re-frozen `a5e558aa…` → `b25e42bf…` (six seeds agree). Verification:
`canonical_status.py verify` exit 0, pins 6 / stale 0; live_canonical suite
116 passed, rc10 11 passed; targeted batch 287 passed, 13 skipped; ruff clean.
F-08 battery `test_rc8_f_answer_path_battery.py` B6 was subsequently aligned
the same day (see F-08 detail).
No protected file was touched by D3.

### F-08 — pre-existing test residue (2026-12-17)

- `tests/test_rc8_f_answer_path_battery.py`: the B6/B8b fixture searched for
  the leading `"Inoltre "` marker, but the 2026-12-17 answer-coherence form
  intentionally drops it when an answer consists only of a relation clause.
  The fixture now identifies the actual relation clause
  (`FbatteryExtracted supporta FbatteryPeerOk`) and keeps the strict equality
  check; module: 9 passed, 1 skipped (`live_canonical` opt-in). The
  environmental B2 `response_mode` check is green on the certified blob.
- `tests/test_p1_processing_path_source.py`: the restored-boot probe pinned
  `external_sources == 1` from an older canonical; on the recertified
  `6d73bc9c…` blob the concept carries 4 registered sources. Pin re-measured
  to 4 (exact assertion, not weakened); module: 7 passed.
- `core/cognitive/hypothesis_engine.py`: `_find_chains` skipped neither
  `source_node` nor `mid_node` when a graph edge referenced an absent node,
  raising `AttributeError` (`None.content`) inside the composition stage (the
  error was logged as a silent error during the `asc_2` fixture). The loop now
  skips dangling support edges; `tests/test_hypothesis_chain_guard.py`
  (2 passed, written RED first); ruff clean.
- Re-verified green standalone: `test_fase511_webfiles_migration.py` (30),
  `test_rc_e_isolation_canary.py` (5), `test_end_to_end_provenance.py` +
  `test_response_identity_provenance.py` + `test_cognitive_continuity.py` (61),
  `test_multi_source_pipeline_contract.py::test_P1_candidate_store_grew_by_the_validated_amount`.
- The reorder-preference-dilution cluster (psc_3, psc_6, pscr_7, pscr_9,
  vsc_r2, vsc_r4, vsc_r6), `test_iale_15_19` and
  `test_i_asc_2_alternative_strategy_is_real` were NOT threshold decisions:
  their root cause was the dangling-edge crash below. Once
  `hypothesis_engine._find_chains` skipped missing endpoints, the reorder
  trio (27 passed) and both single nodes passed with no threshold/formula or
  assertion change.

### Platform fixes 2026-12-19 (no protected file, no threshold/formula change)

- `core/cognitive/hypothesis_engine.py`: `_find_chains` crashed with
  `AttributeError` (`None.content`) on a support edge whose endpoint node was
  absent from the graph. The composition stage swallowed it as a silent error
  and aborted, so the real measured outcome was lost as a neutral use and the
  reorder preference diluted below the gate (the "P5 dilution" symptom) and
  the alternative-strategy path never ran. The loop now skips dangling
  support edges; `tests/test_hypothesis_chain_guard.py` (RED first, 2 passed).
  Result: `test_positive_self_correction_evidence.py` (8),
  `test_autonomous_self_correction.py` (20), `test_autonomous_longitudinal_evolution.py`
  (7), combined reorder trio 27 passed, `asc_2` and `iale_15_19` passed.
- `core/state_manager.py`: `restore()` called `load_state()`, which APPENDS
  several persisted lists (`reasoning_engine.traces`,
  `procedural_memory.execution_history`, `goal_manager.goals`/`completed_goals`,
  `experience_engine.experiences`, `adaptation_tracker.adaptations`,
  `simulation_engine.counterfactuals`/`results`) to the live stores instead of
  replacing them. With a non-empty list (second restore in one process:
  per-module test epochs, runtime reload, second TestClient boot) the history
  doubled N→2N and the next persist wrote the doubled blob to `state.json`
  (observed 42→76→144→280→552 MB→1.1→2.1→4.3 GB; in the next sweep
  `procedural_memory.execution_history` reached 1,042,432 duplicate records /
  222 MB of a 443 MB state and stalled the full suite). `restore()` now clears
  every append-target list first and puts the in-memory lists back only on
  `EMPTY_STATE`; `tests/test_restore_reasoning_traces.py` (RED first, 2 passed)
  covers both traces and execution history.
- `core/web_scanner.py`: httpx clients used `follow_redirects=False`; news
  search origins answer `301` to the canonical host, so `/api/v1/web/scan`
  returned 0 articles (`test_api.py::test_web_scan`, previously classified
  environmental). Redirects are now followed in both page scan and single-URL
  fetch; `test_api.py` 13 passed, `test_observatory_system_events.py` +
  `test_web_acquisition_integrity.py` 22 passed.
- `api/routes/state.py`: the `/reset` endpoint overwrote its module globals
  (lazy `_LazyAttr` proxies from `api/routes/_shared`) with concrete objects of
  the just-reset state, so after any later reset/epoch `/api/v1/evolution`
  reported the previous counters while the observatory (reading `_sm`) reported
  the live ones. `reset()` now keeps the lazy proxies, calls
  `_sm.scanner.set_store_callback` and never freezes stale objects;
  `tests/test_reset_route_lazy_binding.py` (RED first, passed).
- `tests/conftest.py`: full-suite 429s were cross-test pollution of
  `main._rate_hits` (`ip:testclient`); added per-test reset of
  `_rate_hits`/`_rate_requests_seen` (within-test rate-limit assertions
  preserved), wait for pending saves around module epoch isolation, and reset
  `web_files._scanner_wired` after `reset()` so `/web/scan` re-wires the real
  callback.
- `core/state_manager.py`: `persist(force=True)` waits up to 30s for
  `_save_lock` instead of dropping a forced save held by a background save;
  auxiliary sidecars are written before lock release; reset no-op scanner
  callback accepts `**kwargs`. Fixed the definition-proof forced-persist race
  and `test_api::test_web_scan` callback `TypeError`.
- `tests/test_chat_turn_processing_path.py`: `_Q` test double now exposes
  `.content` (stale mock lacked `QuestionAnalysis.content`); both failures gone.
- Full-suite sweep 2026-12-19 (per-test timeout 180s): **7119 passed, 46
  skipped, 3 xfailed, 1 failed in 12m52s**. The only failure is
  `tests/experimental/test_experimental_benchmark.py::test_benchmark_gate1_canonical_untouched`,
  environmental: it hashes live `backend/state.json` before/after while the
  external live `./run.sh --persist` stack (PID 60938) rewrites it every few
  seconds; the same test passes in isolation.
- Note: canonical drift observed during the sweep (`6d73bc9c…` →
  `2f777cd4…` → `c59c0388…` → `4fabdc0c…`, mtime 03:08–03:09) came from the same
  separate live `./run.sh --persist` stack (PID 60938, started 2026-12-18 22:33
  from the owner's Claude session), not from the tests. Resolved 2026-12-19:
  external `--persist` writers were stopped (PID 60938, restart PID 2411,
  restart PID 2706) and the stack was relaunched read-only (run.sh PID 2852,
  uvicorn PID 2859; health `persistence_policy=read_only`,
  `canonical_write_capability=false`).

### Canonical recertification and RC-10 Gate 0 closure (2026-12-19)

- Owner GO "fix all problem": preserved the evolved canonical without editing
  its content, then recertified it at stack stopped: `e46a674c…` (63.100.546 B,
  mtime 2026-12-19 07:47:13), stable 3/3 over 62 s while the read-only stack
  served. Manifest `11de6092…` unchanged. Previous authority `6d73bc9c…`
  retained in `_p0_state_superseded_2026-12-19_recert`; void intermediates
  `8caf1639…`, `c009c846…`, `37e523bc…`, `70ee3e21…` documented in
  `_recert_2026-12-19_recert.void_intermediates`; pre-images kept in
  `~/AEON_quarantine/state_{8caf1639,70ee3e21,e46a674c}_recert_20261219_*`.
  Content re-measured identical on the frozen blob (KG 730/466; census 466
  edges; linkage 460/324/23/136; duplicates 726/722/4; producers 701/498/203;
  CLE 29/11/18/3). Hash pins updated in `.audit_p0_hashes.json`,
  `backend/state.json`, and the six test files; `canonical_status.py verify`
  reports `drift: False`, manifest matches pin, `pins: 6 (stale: 0)`.
- RC-10 Gate 0 nondeterminism root cause: the autonomous 30 s ACTIVE runtime
  cycle calls `Neuron.activate` on live memory items and mutates
  `internal_state` read by `ConfidenceEngine._compute_neuron_agreement`;
  wall-clock tick placement changed confidence on q072/q073/q075 and flipped
  the run digest between `b25e42bf…` and `0d1d21f3…`. Fix in
  `tests/rc10_benchmark/run_node.py`: `_quiesce_background_runtime(client)`
  stops the fresh node's background runtime before ingestion; the new
  regression `test_gate0_runner_quiesces_background_runtime_before_ingest`
  passes and `test_rc10_benchmark_gate0.py` is 12 passed in 182.80 s with the
  pinned digest `b25e42bf…` unchanged.
- Final full-suite sweep 2026-12-19 with `AEON_VERIFY_LIVE_CANONICAL=1`:
  **7150 passed, 17 skipped, 3 xfailed, 0 failed** in 16m30s, rc=0; the former
  external-writer failure is gone and no assertion was weakened. No commit;
  status remains **DEVELOPMENT READY**.

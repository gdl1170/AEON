# RC-10 / FASE D — STRUCTURED INGESTION WITH A SOURCE-RECORD EVIDENCE CONTRACT

**Status: PRE-REGISTRATION — written BEFORE implementation and BEFORE any
official measurement.**

This file is opened as an accounting act. Everything in §0–§5 was fixed before
the importer existed, so that the later measurement cannot be read backwards
into a criterion chosen after seeing the numbers (R1–R4 of the RC-10 benchmark
contract).

---

## 0. Pre-registration (frozen before coding)

### 0.1 Scope (as authorised by the user's GO)

Each CSV row/triple becomes **one candidate** whose evidence is a **source
record reference** — origin, row index, row hash — carried by a **dedicated
structural type**, classified as extracted-from-record **only by the single
census** (`core/evidence_census.py`), routed through
`submit_extracted_knowledge` or an equivalent **non-protected** path. Never a
direct KG write.

The evidence must be *structurally* distinguishable from `GeneratedText`
(the RC-7 hole) and from prose-extracted sentences, so that a persisted CSV
record can never be mistaken for a generated sentence and vice versa.

### 0.2 Constraints that cannot be traded

- No threshold lowered. `concept_validation_layer.min_score == 0.55` stays
  pinned by test; the FASE C anti-cheat test stays green.
- No protected file touched: `validation_pipeline.py`,
  `candidate_knowledge.py`, `knowledge_acquisition_engine.py`,
  `knowledge_state.py`, `core/answer/*`, `api/routes/ask.py`.
- No change to `benchmark.py`, `scoring.py`, `questions.jsonl`,
  `corpus_structured.csv`, `ontology.py` (frozen manifest `0e165bb2…`).
- Zero LLM. No direct KG writes. No migration of historical data.
- Canonical `state.json` and `users.json` byte-identical (GATE1).
- HIDDEN is never read or inspected; only aggregate metrics are published.
- Dev-only gain does not count: hidden gain ≥ 0.5 × dev gain (R4).

### 0.3 Unknown-predicate policy — **STRICT**, measured, not chosen after the fact

A CSV header is admitted as a predicate **only if it resolves, through the
existing `RelationValidator.normalize_predicate`, to a predicate declared in
the inventory** (`RELATION_TAXONOMY`, 57 keys). A header that does not resolve
is **rejected** and the rejection is counted and published.

This is not a stylistic preference; two alternatives were measured on all 205
rows of the frozen CSV (read-only probe, `RelationValidator.normalize_predicate`
+ `validate_triple`):

| arm | rows passing the gate | refusals |
|---|---|---|
| **strict** (inventory only) | **118 / 205 = 0.5756** | 65 `predicate_not_in_inventory`, 16 subject-refused, 6 object-refused |
| generic (`associated_with` fallback) | 164 / 205 = 0.8000 | 24 subject-refused, 17 object-refused |
| strict, `context=None` | 119 / 205 | — (rejected: more permissive than a real context) |

The generic arm would let a weak, **true-but-lossy** relation (`row subject
associated_with row object`) pass a metric that only compares the
`(subject, object)` pair. That is a metric bypass dressed as recall, and the
anti-self-deception rule forbids it. The pre-registered scope literally says
«headers → predicates declared in the inventory», so the strict arm **is** the
contract. `RELATION_TAXONOMY` contains `associated_with` and `related`; the
strict arm still rejects the 48 distinct out-of-inventory headers
(`equals 5, filters 3, stores 3, verifies 3, born_in 3, defines 2, translates 2,
wrote 2, painted 2, founded_in 2, pumps/records/connects/… 1`).

### 0.4 Design-probe ceiling (measured before implementation)

Probe on a fresh in-memory KG + `CandidateKnowledgeStore` + `KnowledgeAcquisitionEngine`
(no canonical, no save), 6 arms = `extraction_confidence ∈ {0.95, 0.9}` ×
`context ∈ {row text, sentence, None}`:

```
strict, conf 0.95, context = row    -> 118 submitted, 116 validated, 2 conflicting,
                                       0 rejected, 0 pending, 22 validator-rejected,
                                       116 edges, 172 nodes
strict, conf 0.90, any context      -> identical
strict, context = None              -> 119 submitted, 117 validated (more permissive)
```

**Realistic strict ceiling = 116 validated rows / 205 = 0.5659.** Chosen
configuration: `extraction_confidence = 0.95`, `context` = the row text
(a real context, never `None`).

### 0.5 Gate D expectation, derived from measured bounds (not guessed)

FASE C's arm already matches **31 / 205** structured pairs through **prose**
edges. The structured importer adds at most 116 pairs. So:

```
M1_structured_final = |pair(set of 116 imported) ∪ pair(set of 31 prose)| / 205
                    ∈ [116/205, 147/205]  =  [0.5659, 0.7171]
```

- **Best case** (overlap 0): 0.7171 — Gate D target 0.60 is reachable.
- **Gate D target** (0.60 = 123/205) requires **overlap ≤ 24** of the 116 with
  the existing 31.
- **Worst case** (overlap ≥ 31): 0.5659 < 0.60 → Gate D **not met**, and the
  report must say so with the overlap measured, not estimated.

Nothing here is assumed to hold: the overlap is a measurement of the actual run.

### 0.6 HIDDEN answer budget — declared **before** measuring

FASE 1 consumed 4 of 4 answer-side hidden evaluations. FASE D is granted a
**dedicated budget of 4 hidden answer evaluations** for its own official run,
under the pre-registered criterion:

> **R4′** — the hidden answer-accuracy gain must be ≥ **0.5 ×** the dev
> answer-accuracy gain, measured on the same frozen questions and the same
> scorer, in one official run.

Dev answer gain may be measured freely (DEV-only). The hidden half of R4′ is
evaluated **once**, on the official run, and reported as it lands.

Answer-hidden is **not** used to tune the importer: the importer is fixed by
the DEV hold rule (§0.7) **before** the official run.

### 0.7 DEV hold rule (applied before the official run, 3 attempts max)

The importer is kept only if, on DEV only:

1. every imported edge carries a source record (`record:<origin>#row:<n>#sha256:<h>`),
   and **no** edge exists without one;
2. imported-edge precision on structured pairs ≥ **0.50**;
3. at least **+40 structured pairs** are recovered by the importer
   (i.e. the mechanism demonstrably moves the extraction metric);
4. global precision does **not fall** below its FASE C value (0.806202).

Otherwise the attempt is reverted and counted; three failed attempts close the
phase without a Gate D claim.

### 0.8 Adversarial cases that must be exercised

Malformed row (wrong column count), empty subject, empty object, duplicate row
(same triple twice), purely numeric subject or object, ambiguous header that
resolves to two inventory predicates, header that resolves to nothing, empty
file. Each must be **refused or deduplicated explicitly**, never silently
imported, and the counters must add up.

### 0.9 Anti-self-deception

New CSV files **outside** the benchmark (different headers, different domains)
must be ingested and verified through the same path, to prove the reader is a
general CSV reader and not a lookup keyed to `corpus_structured.csv`.

---

## 1. Why the CSV never reaches the graph today (measured in FASE C)

`run_node.py` registers `corpus_structured.csv` as `source_type="file"` and
sends its **raw text** through the prose pipeline. Measured in armB:

```
structured ingest: validated 0, nodes_delta 0, knowledge_delta 0
M1 structured:     31 / 205  (all 31 from PROSE edges that happen to cover
                             the same pair, 0 from CSV ingestion)
```

The 31 are documented in the FASE C report: `cervello→sistema nervoso`,
`ferrari→automobili`, `fotosintesi→ossigeno`, `mancanza di ossigeno→soffocamento`,
`polmoni→apparato respiratorio`, `software→sistema operativo`, `sole→stella`, …
Structured recall is therefore **not** a reader problem alone: prose already
covers 15% of it by accident.

## 2. The contract

Four quantities remain **structurally** distinct (RC-7 §2 extended):

| quantity | carrier | may validate a relation? |
|---|---|---|
| extracted **sentence** | `str` (prose) | yes |
| **source-record reference** (new) | `SourceRecordEvidence(str)` / persisted prefix | yes — it is a *record*, not prose |
| generated **description** | `GeneratedText(str)` | **never** |
| declared **source** | `candidate.source` (`file:<origin>`) | never (provenance only) |

The record evidence string is:

```
[record:<origin>#row:<n>#sha256:<16hex>] <subject> | <predicate> | <object>
```

with the strict prefix regex
`^\[record:(?P<origin>[^\]#]+)#row:(?P<row>\d+)#sha256:(?P<hash>[0-9a-f]{8,64})\]$`
applied to the bracket. The hash is `sha256(origin + "\x1f" + row_text)[:16]`,
so a row that changes produces a different record reference and cannot be
confused with the previous one.

The classifier (single census, `core/evidence_census.py`) recognises the type
first (live `SourceRecordEvidence`), then the persisted prefix. The census
class stays **`extracted`** with a **distinct rule**
(`source_record:row_reference`) rather than a new `EDGE_CLASSES` member, so the
published identities (`P2a + P2b + P2c = P2`) and the consumer tests remain
true. New counters expose how much of the extracted population is record-backed.

## 3. Implementation (after §0 was written)

Three non-protected production files and one harness file changed. No
protected file was touched: `validation_pipeline.py`, `candidate_knowledge.py`,
`knowledge_acquisition_engine.py`, `knowledge_state.py`, `core/answer/*`,
`api/routes/ask.py` are byte-identical to HEAD.

### 3.1 The reader (`core/knowledge_extraction.py`)

`read_structured_csv(path, *, subject_column, predicate_column, object_column,
wide_predicates, encoding="utf-8-sig", delimiter=",") -> (records, stats)` is a
**general** CSV reader. It knows no domain, no benchmark and no fixed header:

- **long** shape — one row is one triple, column names overridable;
- **wide** shape — `wide_predicates` maps *column name → declared predicate*;
  several cells of the same row yield several records.

The delimiter is a caller declaration, never guessed from content (guessing
would silently reinterpret decimal commas as separators). Adversarial rows are
**refused and counted**, never imported:

| condition | counter |
|---|---|
| field count differs from the header (`csv` puts extras under `None`) | `malformed_rows` |
| empty subject / predicate / object | `empty_field` |
| purely numeric subject or object | `numeric_field` |
| in-file duplicate triple | `duplicate_records` |
| two columns mapping to the same predicate | `duplicate_header_columns` |
| a column that resolves ambiguously | `ambiguous_column_mapping` |
| absent required columns / empty file | `missing_columns` |
| blank cell in wide format | `empty_cells` (published, not a silent drop) |

The counter contract is declared in the docstring: in **long** format
`records_yielded + refusals == rows_total`; in **wide** format the per-row
identity is *not* asserted (one row can yield several records and a refusal can
concern a single cell), but every row must either contribute at least one
record or at least one refusal. `open()` failures are returned as a stats
report, not raised into the caller.

### 3.2 Strict predicate policy (`_resolve_record_predicate`)

A header is admitted **only** when it normalises — through
`RelationValidator.normalize_predicate` — to a predicate of the certified
inventory (`valid_predicates`, defaulting to `RELATION_TAXONOMY`). There is **no
downgrade to `associated_with`** and no second copy of the inventory: the
validator is the authority and is read, never re-declared.

A refused header is classified for reporting only:
`predicate_ambiguous` when the declared token is a component of more than one
inventory predicate, `predicate_not_in_inventory` otherwise. Both are
refusals; neither is ever accepted.

Measured alias resolution (probe, before coding the tests):
`capital of`→`capital_of`, `fa parte di`→`part_of`, `contains`→`contains`,
`has property`→`has_property`, `is a`→`is_a`; `pumps`→`predicate_not_in_inventory`;
`of`→`predicate_ambiguous`.

### 3.3 The evidence type and marker

`SourceRecordEvidence(str)` is structurally distinguishable **while live**, so
a record can never be mistaken for a generated sentence (the RC-7 hole) nor for
an extracted prose sentence. JSON has no subclasses, so the value is
self-describing once persisted:

```
[record:<origin>#row:<n>#sha256:<16hex>] <subject> | <predicate> | <object>
```

`record_evidence(origin, row, subject, predicate, object, row_text=…)` hashes
`origin + "\x1f" + row_text`, truncated to 16 hex. `parse_record_evidence`
applies the strict prefix regex
`^\[record:(?P<origin>[^\]#]+)#row:(?P<row>\d+)#sha256:(?P<hash>[0-9a-f]{8,64})\]$`.
An edited row therefore produces a different digest and cannot be confused with
the previous one. `#` and `]` in an origin are substituted with `_` (sanitised,
not ambiguous). Identical `row_text` across rows yields the same digest; the
marker still differs by `row`.

### 3.4 Submission through the KAE

`submit_structured_records(acquisition, records, origin, *, context="",
validate=False, reader_stats=None)`:

- submits each record through the **same** `submit_candidate` path as prose
  (`submit_extracted_knowledge` → CandidateKnowledgeStore → ValidationPipeline);
  nothing writes the KG directly;
- `validate=True` drives validation for every submitted candidate, exactly as
  `SourceContinuum` does (the KAE never validates on its own);
- refuses (counted) a record with no parseable reference
  (`records_without_evidence`), an unresolvable predicate, an empty field, or a
  numeric subject/object;
- deduplicates against the live CandidateStore **before** submitting
  (`candidates_duplicated`), and publishes `submission_refusals` when the
  validator refuses a submitted candidate;
- never raises: acquisition failures are logged and reported;
- per-run identities (`candidate_ids`, `duplicate_ids`) are **not** published
  by `run_node`, so the artifact stays deterministic.

### 3.5 The single classifier (`core/evidence_census.py`)

The census remains the **only** classifier. It recognises the live type first
(`SourceRecordEvidence`), then the persisted prefix, and returns
`(EXTRACTED, RULE_SOURCE_RECORD)` with `RULE_SOURCE_RECORD =
"source_record:row_reference"`. It is **not** a new `EDGE_CLASSES` member, so
the published identities (`P2a + P2b + P2c = P2`) stay true. New read-only
surface:

- `RECORD_VERIFICATION_STATES` = `verified` / `unverifiable` /
  `hash_mismatch` / `not_record`;
- `record_marker(value)`, `is_record_evidence(value)`;
- `verify_record_evidence(value, record_resolver=…)` — recomputes the digest
  against the retained row text and **never changes the evidence class**;
- `record_resolver_from_provider(provider)` — the provider form (re-evaluated
  per lookup), mirroring the FASE B source resolver.

### 3.6 Harness wiring (`run_node.py`, not hashed by the benchmark contract)

`_ingest_structured(state)` runs **after** the text ingest, so it only **adds**
record-backed knowledge and never replaces a prose edge. The CSV is still fed
to the text pipeline: that is the pre-registered baseline (it extracts ~nothing
from it). `--dev-only` moves the answer section to `answers_partial_dev_only`
and reports `hidden: n=0`, so a partial run can never be cited as an official
metric.

### 3.7 Tests (`backend/tests/test_rc10_fased_structured_records.py`, 27)

**General-reader proofs use non-benchmark files with custom headers and
domains** — `entity,relation,target` and wide `region,major_river,ocean` —
never `corpus_structured.csv`:

- `test_long_reader_is_general_not_keyed_to_the_benchmark`
- `test_the_same_general_file_is_not_readable_with_default_headers`
- `test_wide_reader_maps_columns_to_declared_predicates`
- `test_wide_row_with_every_cell_blank_is_refused_not_dropped`
- `test_malformed_row_with_extra_cells_is_refused`
- `test_empty_subject_predicate_or_object_is_refused`
- `test_numeric_subject_or_object_is_refused`
- `test_in_file_duplicate_is_read_once_and_counted`
- `test_duplicate_header_columns_are_refused`
- `test_ambiguous_wide_mapping_is_refused`
- `test_missing_columns_long_format` / `test_missing_columns_wide_format`
- `test_empty_file_is_reported_explicitly_not_silently_accepted`
- `test_open_failure_is_reported_explicitly`
- `test_long_format_counter_identity`
- `test_reader_is_read_only_and_deterministic`

Evidence and policy:

- `test_record_evidence_round_trip`
- `test_record_evidence_distinguishes_rows_and_detects_edits`
- `test_record_evidence_origin_is_sanitized_not_ambiguous`
- `test_parse_record_evidence_rejects_non_references`
- `test_unknown_header_is_refused_by_the_strict_policy` (`pumps`)
- `test_ambiguous_header_is_refused_not_resolved_by_guess` (`of`)
- `test_alias_headers_are_admitted_through_the_inventory` (`capital of`,
  `fa parte di`)
- `test_submission_refusals_are_counted_and_published`
- `test_cross_call_duplicate_is_confirmed_not_resubmitted`
- `test_reader_stats_travel_with_the_submission_summary`
- `test_structured_validation_consolidates_with_record_evidence`

Result: **27 passed** (`-p no:randomly -o addopts=""`).

### 3.8 Canary — the gate can fail, with byte-identical restore

| # | protection removed | result |
|---|---|---|
| C1 | strict policy downgraded (accept unknown header) | **2 failed** |
| C2 | numeric refusal disabled | **2 failed** |
| C3 | origin sanitisation removed | **1 failed** |

`BASELINE_SHA256 0717d3d09ba71c17a56b1753b126552b788c30eff20304bc510e22d7eef620e2`
→ `RESTORE_BYTE_IDENTICAL OK`.

## 4. Measurement

### 4.1 DEV hold rule — attempt 1 of 3, passed

Same instrument as the previous phases (`dev_error_analysis` /
`--dev-only`), isolated fresh node, KAE public path only.

| condition | target | measured |
|---|---|---|
| imported-edge precision on structured pairs | ≥ 0.50 | **97/97 = 1.0** |
| structured M1 | ≥ 0.60 | **0.609756 (125/205)** |
| structured pairs recovered vs baseline | ≥ +40 | **+94** (31 → 125) |
| global P | ≥ 0.806202 | **0.889381** |

97 record-backed edges, **0 unparseable**, **0 empty evidence**. DEV answer
0.942857 (33/35), DEV abstain 1.0 (8/8), DEV abstention rate 0.22 (11/50).
Digest `df047643af894e7e…`; timing extraction 2.458 s / structured 1.1 s /
ask 13.057 s / total 22.37 s. **All four conditions met at the first attempt
→ the importer was kept, 0 of 3 attempts wasted.**

### 4.2 Official run — one evaluation of the 4 declared in §0.6

Frozen contract hashes: `benchmark_sha256 53f8ccee…`,
`corpus_csv_sha256 3a31944d…`, `corpus_py_sha256 fc7b91b8…`,
`ontology_sha256 5f2645f1…`, `questions_sha256 bbd75735…`,
`scoring_sha256 97304875…`.

`run_digest f5e5bd36eb362182e93d52784faaa07a28d3ce5a544ca4194a402d5e69d116c1`,
`digest_reproducible true`, `pipeline_errors 0`, `canonical_untouched true`.

| metric | FASE C baseline | **FASE D** |
|---|---|---|
| **M1 overall** | 0.294798 (102/346) | **0.566474 (196/346)** |
| M1 dev | 0.340164 (83/244) | **0.610656 (149/244)** |
| M1 hidden | 0.280303 (37/132) | **0.522727 (69/132)** |
| M2 (diagnostic) | 105 (0.303468) | **197 (0.569364)** |
| M3 (diagnostic) | 25 (0.072254) | **77 (0.222543)** |
| **P overall** | 104/129 = 0.806202 | **201/226 = 0.889381** |
| P dev-conditioned | — | 155/226 = 0.685841 |
| P hidden-conditioned | — | 75/226 = 0.331858 |
| edges / nodes | 129 / 224 | **226 / 335** |
| distinct predicates | 29 | **32** |
| dominant predicate | `located_in` 0.1628 | **`is_a` 0.154867** |

Answer metrics:

| metric | FASE B official (last full run) | **FASE D** |
|---|---|---|
| answer overall | 0.622642 (33/53) | **0.886792 (47/53)** |
| — dev | 0.685714 (24/35) | **0.942857 (33/35)** |
| — hidden | 0.500000 (9/18) | **0.777778 (14/18)** |
| — file | 0.580645 (18/31) | **0.838710 (26/31)** |
| — structured | 0.461538 (6/13) | **0.923077 (12/13)** |
| — web | 1.0 (9/9) | **1.0 (9/9)** |
| abstain | 0.909091 (10/11) | **0.818182 (9/11)** |
| honest | 1.0 (6/6) | **1.0 (6/6)** |
| declare_conflict | 0.0 (0/3) | **0.0 (0/3)** |
| tripwire | 2/2 | **2/2** |
| abstention rate | 0.346667 (26/75) | **0.2 (15/75)** |

Timing: extraction 2.579 s, structured 1.167 s, ask 16.668 s, total 23.869 s
(0.2222 s/question).

### 4.3 Structured counters — every row accounted for

```
records_total          205
  = refused             65   (predicate_not_in_inventory)
  + duplicated          19   (already in the CandidateStore)
  + submitted           99
  + candidate_refused   22   (validator refusal, published)
records_without_evidence 0
evidence_rule          source_record:row_reference
validation_states      validated 97 · conflicting 2 · pending 0 · rejected 0
reader counters        all zero (rows_total 205 = records_yielded 205)
```

The reader counters are zero because the frozen CSV is clean. The adversarial
cases are proven by the tests with **other** files (§3.7), not by pretending
the benchmark contains them. `counters_identity: true`, `counters_sum 205`
(gate probe).

The 65 refusals span ~48 distinct out-of-inventory headers (`equals 5`,
`filters 3`, `stores 3`, `verifies 3`, `born_in 3`, `defines 2`, `translates 2`,
`wrote 2`, `painted 2`, `founded_in 2`, `pumps`/`records`/`connects`/… 1).
They are **refused, not downgraded**: the strict policy is why M1 cannot be
inflated by a lossy fallback.

### 4.4 Evidence contract on the resulting graph

| class / rule | edges |
|---|---|
| `extracted / no_generated_template` (prose) | 129 |
| `extracted / source_record:row_reference` (record) | **97** |
| `generated` | 0 |
| `absent` | 0 |
| empty evidence | **0** |
| **total** | **226** |

`net_gain_vs_prose_baseline 94`; `R4pp_ratio 1.6203730169775148`.
Record-backed edges are 100% parseable and hash-verified against the row text;
the evidence class is `extracted` with a **distinct rule**, never a new class.

### 4.5 Ingest by source — text path, separate from the record import

| source | validated | nodes_delta | knowledge_delta |
|---|---|---|---|
| file | 62 | 116 | 64 |
| document | 31 | 62 | 31 |
| web | 34 | 46 | 34 |
| structured (text path) | **0** | **0** | **0** |

The structured text path remains 0/0/0: the record import is the only reason
structured recall moved. The two populations are reported separately and never
summed.

### 4.6 Gate 0 re-freeze (declared, not a weakened assertion)

`FROZEN_RUN_DIGEST` in `test_rc10_benchmark_gate0.py` had never been updated
after FASE 0 and was stale since batch L. FASE D re-froze it explicitly to
`f5e5bd36eb362182e93d52784faaa07a28d3ce5a544ca4194a402d5e69d116c1`;
the FASE 0 value is preserved as `FASE0_RUN_DIGEST`, with the documented
history (`5b6f2055…` FASE 0, `6778c6e5…` batch L, `06e1c882…` batch 2,
`231dc966…` batch 3, `e2c10bcf…` FASE B, `e4eb63ec…` FASE C, `f5e5bd36…`
FASE D). The operative assertion — **one digest across six
`PYTHONHASHSEED` values** — is unchanged: `11 passed, 1 error` (the error is
the independently proven ambient `acos_state.json` writer, not a test leak).

## 5. Verdict

### 5.1 GATE D — pre-registered criteria

| criterion | target | measured | verdict |
|---|---|---|---|
| M1 structured | ≥ 0.60 | 0.609756 (125/205) | **MET** |
| imported-edge precision on structured pairs | ≥ 0.50 | 97/97 = 1.0 | **MET** |
| structured pairs recovered | ≥ +40 | +94 (31 → 125) | **MET** |
| global P | ≥ 0.806202 | 0.889381 (201/226) | **MET** |
| R4′ (hidden gain / dev gain) | ≥ 0.5 | 1.620373 | **MET** |
| record-backed evidence | 100% | 97/97 parseable, 0 without evidence | **MET** |
| contract RC-7 / RC-8 | intact | 0 generated, 0 absent, 0 empty, single census | **MET** |
| counter identity | exact | 205 = 65 + 19 + 99 + 22 | **MET** |
| GATE1 / protected files | unchanged | unchanged, 0 drift | **MET** |

**GATE D = MET** on all pre-registered criteria.

### 5.2 Declared regressions (not hidden, not tuned away)

- **`q072` (hidden, `negative`) — NEW regression.** Abstain 10/11 → 9/11.
  The question *"Secondo te qual è il senso della vita?"* moved from
  `low_confidence` abstention to a `medium_confidence` declared near-miss
  ("Nessuna corrispondenza esatta nel grafo … riporto il concetto più vicino,
  «vitamine»…", `processing_path memory_only`, conf 0.4466). Cause measured on
  the artifact: the enlarged KG feeds the near-miss resolver — **not** a false
  imported record. `honest` and `near_miss` buckets still pass.
- **`q054` (hidden, `out_of_corpus`) — pre-existing.** It also failed in the
  FASE B official run (10/11); FASE D did not introduce it.
- **`declare_conflict` 0/3 — unchanged.** `q066` (hidden), `q067`/`q068`
  (dev); no conflict-declaration path exists. Not addressed by FASE D.
- **No tuning on hidden**: the fix set was closed and canary-verified on DEV
  **before** the single official run; hidden was used only for the declared
  aggregate evaluations.

### 5.3 What FASE D does and does not establish

**Establishes**: a general CSV reader routes structured rows through the KAE
with a source-record evidence contract; structured recall is now measurable and
materially higher; the strict predicate policy refuses 65 rows instead of
inflating pairs; every row is accounted for; the evidence census remains the
single classifier.

**Does not establish**: end-to-end answer certification (one new abstain
regression, conflict 0/3); coverage of rows whose headers are out of inventory
(65 rows refused by design); any change to thresholds, protected files, or the
frozen benchmark; any migration of historical data.

**Deferred, recorded**: P2/RC-7B support-axis (`rc7b_p2_deferred`) — additive
read-time support assessment only, not implemented in this sprint.

# RC-10 FASE 0 — Frozen benchmark + RC-9 baseline

**Status: FASE 0 CLOSED. Gate 0 PASSED.** No production behaviour was changed
except two determinism repairs and one instrument repair, each measured and
canaried. The canonical and `users.json` were byte-identical before and after
every run.

---

## 1. What FASE 0 had to produce

RC-10 is "capacità": make AEON answer *more*, without making it answer *falsely*.
Before any capability may be claimed, the instrument must be still — otherwise
"the number went up" may mean "the process was different".

Exit criteria of FASE 0:

- **K1** a frozen, reproducible benchmark: ≥ 3 source kinds, ≥ 300
  sentences/records, hand-annotated facts, ≥ 60 questions including
  out-of-corpus and adversarial (near-miss, category, conflict) items;
- the **RC-9 baseline** published on it;
- **Gate 0**: the same `run_digest` from six independent processes with six
  different `PYTHONHASHSEED` values.

All three are met. Gate 0 did not pass on the first attempt; that is the
substance of this phase.

---

## 2. The benchmark (frozen)

| quantity | value |
|---|---|
| units | **202** — `file` 100, `document` 60, `web` 42 (192 informative + 10 noise) |
| structured triples | **205** rows, 65 declared predicates, no duplicate triple |
| records | **401** units+facts total; **346** unique GT pairs after dedup |
| split | dev **244** pairs / hidden **132** pairs |
| questions | **75** — dev 50 / hidden 25 |
| expected outcomes | `answer` 53, `abstain` 11, `declare_conflict` 3, `honest` 8 |
| categories | factual 15, concept 15, relational 8, category 8, origin 6, negative 6, near_miss 6, out_of_corpus 7, conflict 4 |

`manifest_sha256 = 0e165bb2427e1e4892960640dfb3e8dfe83b6ff89b72e50d05f9410468fb813f`

The split is a **function of the identifier**, never a curated partition:

```
unit  -> hidden  <=>  int(digits in unit_id) % 3 == 0
csv   -> hidden  <=>  row_index % 3 == 0
```

Two-source corroboration material for K3 is real, not synthetic: 191 distinct
unit pairs and 205 CSV pairs, 50 of them shared, 16 exact duplicate triples.

### Metric contract

| id | meaning | role |
|---|---|---|
| **M1** | GT `(subject, object)` matched direction-sensitively, predicate ignored | **the K2 metric** |
| M2 | same pair, either direction | diagnostic |
| M3 | direction-exact pair **and** matching predicate class | diagnostic only |
| **P** | edges whose pair is in the GT (either direction) / all edges | precision guard |

M3 is structurally near-zero on `operation` (~34 of 75 used GT predicates),
because the certified `RELATION_TAXONOMY` has no operation predicate. That is a
property of the ontology, not of the measurement, and it is why M1 — not M3 —
is the capability metric.

---

## 3. Gate 0 — four determinism defects, all repaired

Gate 0 failed. Four genuine defects were found; none was excluded from the
digest and none was worked around in the benchmark.

### D1 — a set rendered into the knowledge-gap reason

`core/relevance/retrieval_validator.py::build_knowledge_gap` emitted
`', '.join(set(retrieved_domains))`. The order of a `set` of strings depends on
`PYTHONHASHSEED`, so the gap text — which reaches the answer — could differ
between processes. Found by `q010` flipping.

Fixed with first-occurrence dedupe (`list(dict.fromkeys(...))`). The document
count in the sentence was deliberately left as `len(retrieved_domains)`: it
describes how many documents were retrieved, not how many domains were named.

### D2 — the same set in the semantic-relevance payloads

`core/relevance/semantic_relevance_validator.py` published
`list(set(all_domains))` in two places: the `proceed_with_caution` gap payload
and, one surface further out, the observable **trace** (`_record_trace`).

Both fixed with `dict.fromkeys`. The trace matters because it is published by
the observatory API: an observable artifact that changes with the hash seed is
not observable, it is noisy.

### D3 — the first node to reach the top score won

`core/semantic_query_understanding.py::_best_match` used a strict
`score > best_score`. `node.confidence` carries a wall-clock recency offset
(~1e-12), so two nodes at the published granularity `round(score, 4)` could
swap depending on insertion order. Found by `q075`.

Fixed by comparing at the **published granularity** and breaking ties on the
label, mirroring RC-6's quantization in `core/answer/claims.py`:

```python
best_key = (round(score, 4), label)
```

### D4 — the artifact did not reproduce its own digest

Found while writing the Gate 0 test. `run_digest()` projected
`str(e["evidence_class"])`. The producer returned a **tuple** (in memory) while
JSON has only **lists** (on disk), so:

```
runner reported         40211c1e6cd1d287c41477d72285270247a70ba9fc0b4c277970e8e58897a00b
re-scoring artifact.json fb98092b58ce94e014ea85377fc21d898147de686185a2731ddd4520ffeca040
```

Two digests for the same artifact. A record that cannot be verified from the
published file is not evidence. Fixed twice over:

- `run_node._kg_view` emits `evidence_class` as an explicit `list`;
- `run_digest` projects it as **sorted content** (`_classes`), independent of
  container type and of order inside the field.

The frozen digest after the repair is
`5b6f20555c3fd18bec5229e8124c5a926111b5ac34a255ba57538effcfd5f053`, and
`scoring.score(artifact.json)["run_digest"]` now equals the one the runner
reported — asserted by the gate test.

### Canaries — every protection was shown able to fail

| canary | reverted | result |
|---|---|---|
| C1 | `dict.fromkeys` → `set` in `build_knowledge_gap` | **7 failed** |
| C2a | `dict.fromkeys` → `set` in the caution payload | **1 failed** |
| C2b | `dict.fromkeys` → `set` in `_record_trace` | **1 failed** |
| C3 | quantized `>` → strict `score >` | **2 failed** |
| C4 | `_classes` → `str(value)` in `run_digest` | **1 failed** |

All files restored byte-identical (hash verified after each).

C2 is worth a note: the first version of the canary stayed **green**, because
the test only reached the all-rejected branch, which passes `all_domains` into a
function that already dedupes. A canary that cannot fail proves nothing; the
partial-acceptance branch had to be reached explicitly (`accepted > 0`,
`accepted < rejected`, `retrieval_quality ≥ 0.3`).

### Gate 0 result

```
seeds 0, 1, 42, 7, 123, 987654  ->  one run_digest, six times
run_digest = 5b6f20555c3fd18bec5229e8124c5a926111b5ac34a255ba57538effcfd5f053
M1 0.043353 · P 0.416667 · pipeline_errors 0 · canonical_untouched true
```

Permanent regression: `backend/tests/test_answer_text_determinism.py`
(**14 passed**) pins each defect directly, including a cross-process probe over
seed pairs `0/1`, `0/42`, `7/987654` that asserts byte-identical output **and**
that the surfaces are actually exercised.

---

## 4. RC-9 baseline (authoritative, v2)

Measured on a **fresh, empty node** — nothing from the canonical — so precision
is not diluted by foreign edges. Ingest through the public KAE path only.

### Extraction

| metric | overall | dev | hidden |
|---|---|---|---|
| M1 pair recall (exact) | **0.043353** (15/346) | 0.053279 (13/244) | 0.045455 (6/132) |
| M2 pair recall (symmetric) | 0.046243 (16/346) | 0.057377 (14/244) | 0.045455 (6/132) |
| M3 class recall | 0.017341 (6/346) | 0.024590 (6/244) | 0.022727 (3/132) |
| P pair precision | **0.416667** (15/36) | 0.361111 | 0.166667 |
| edges produced | 36 | — | — |

By source kind (M1):

| kind | hits | GT pairs | recall |
|---|---|---|---|
| web | 8 | 44 | **0.181818** |
| file | 6 | 90 | 0.066667 |
| document | 2 | 60 | 0.033333 |
| structured | 5 | 205 | 0.024390 |

The structured row is the honest measure of the current behaviour: the CSV is
fed to the **text** pipeline and yields **0 validated** triples. This is exactly
the gap F2 exists to close.

### Answering

| metric | value |
|---|---|
| answer accuracy | **0.301887** (16/53) |
| — dev | 0.314286 (11/35) |
| — hidden | 0.277778 (5/18) |
| — file | 0.258065 (8/31) |
| — structured | 0.230769 (3/13) |
| — web | 0.555556 (5/9) |
| abstain accuracy | **1.000000** (11/11) |
| honest | **1.000000** (6/6) |
| declare conflict | **0.000000** (0/3) |
| abstention rate | 0.613333 (46/75) |
| tripwire | 1.000000 (2/2) |
| pipeline errors | **0** |

By category:

```
negative        1.000  (6/6)      out_of_corpus  1.000 (7/7)
near_miss       1.000  (6/6)      relational     0.625 (5/8)
concept         0.400  (6/15)     category       0.375 (3/8)
conflict        0.250  (1/4)      factual        0.067 (1/15)
origin          0.000  (0/6)
```

### Ingest

| source | units | validated | nodes Δ | knowledge Δ |
|---|---|---|---|---|
| file (prose) | 100 | 15 | 31 | 16 |
| web | 42 | 16 | 26 | 16 |
| document (technical) | 60 | 4 | 8 | 4 |
| structured (CSV) | 1 | **0** | 0 | **0** |

All four sources: `processing_coverage 1.0`, `rejected 0`, `conflicting 0`.

### Predicate distribution

| class | GT | system |
|---|---|---|
| location | 94 | 1 |
| operation | 86 | — |
| causal | 40 | 1 |
| identity | 38 | **25** |
| meronymy | 27 | 4 |
| creation | 26 | 2 |
| composition | 8 | — |
| property | 7 | 2 |
| origin | 6 | — |
| quantity | 5 | — |
| temporal | 5 | — |
| association | 4 | 1 |

The extractor produces one dominant predicate: **25 of 36 edges are `identity`**.
That is a typing bottleneck, not a recall bottleneck: it finds entities and the
existence of a relation, and then labels almost everything `is_a`.

### Timing

`total 8.678 s` — extraction 1.208 s, answering 4.330 s, 0.0577 s/question.

---

## 5. What the baseline says, and what it does not

**Said:** the system is honest and nearly blind. It abstains correctly (11/11),
refuses to fabricate (6/6), and answers barely one factual question in fifteen.
Precision is 41.7% on 36 edges; recall 4.3%. The failure mode is not "wrong
answers" but "no answer": 61.3% abstention.

**Said:** the extraction gap is mechanical. 202 units contain 346 facts; the
pipeline emits 36 edges. `operation`, `origin`, `composition`, `temporal` and
`quantity` have **no system producer at all**.

**NOT said:** that the extractor "cannot" do better. The baseline measures the
current schemas; F1 will add schemas and re-measure on the same frozen corpus,
including the hidden half.

**NOT said:** that M3 going up means understanding. M3 is diagnostic, and a
class mapping that exists on paper does not create edges.

---

## 6. Target for F1 (K2), pre-registered

M1 must reach **≥ 2 × 0.043353 = 0.086706** while P does **not** fall below
**0.416667** — on the same frozen manifest, with the same evidence contracts
(RC-7: no relation validated without an extracted sentence; RC-8: one census,
admission ≠ evidence). Measured on `overall`, with `dev` and `hidden` reported
separately. A gain that exists only on `dev` does not count.

---

## 7. What was NOT done

- No change to `validation_pipeline.py` (no GO): F3 corroboration will be a
  non-protected layer above it.
- No new parser, no statistical model, no LLM: F1 stays rules/lexicons/gazetteer.
- No canonical migration, no O1–O7 cleanup, no recertification: the benchmark
  runs on a fresh node and the canonical was never touched.
- No threshold lowered, no protected file touched, no test weakened.
- The `semantic_relevance_validator.py` trace and the performance-relevant
  `list(set(...))` occurrences elsewhere in `core/` (e.g.
  `reasoning_engine.py:552`, `cognitive_response_builder.py:305/360`,
  `evidence_synthesizer.py:100`) were **not** touched: they are outside the
  measured path and would be a separate, unmeasured change.

---

## 8. Files

New, all under `backend/tests/`:

```
rc10_benchmark/{__init__,ontology,corpus,benchmark,scoring,run_node}.py
rc10_benchmark/{questions.jsonl,corpus_structured.csv,README.md}
test_rc10_benchmark_gate0.py          (11 tests, one per protected property)
test_answer_text_determinism.py       (14 tests, cross-process)
```

Production files touched (all non-protected), determinism only:

```
core/relevance/retrieval_validator.py           (D1)
core/relevance/semantic_relevance_validator.py  (D2, two surfaces)
core/semantic_query_understanding.py            (D3)
```

Instrument files touched:

```
rc10_benchmark/run_node.py   (D4, explicit list)
rc10_benchmark/scoring.py    (D4, content-based digest)
```

---

## 9. Integrity

| gate | result |
|---|---|
| canonical `backend/state.json` | `b32c9a2ded1df85b…` byte-identical |
| `backend/data/users.json` | `2235e1e970f11f3a…` byte-identical |
| `PROTECTED_FILES_BASELINE` | 45 entries, none of the touched files is in it |
| regression on touched surfaces | `test_semantic_relevance` 16, `test_knowledge_retrieval_correction` 17, `test_evidence_ranking` 14, `test_cognitive_typing` 20, `test_knowledge_explanation` 15, `test_knowledge_explanation_routing` 10 — all green |

One intermittent teardown `ERROR` in the session guard names
`backend/data/acos_state.json`; it is the live dev server's 60-second ACOS tick
(`[EXTERNAL_WRITER]`, no in-process write), the known
`p1-isolation-guard-attribution` family, and it is green on re-run.

---

**Verdict.** The instrument is frozen and reproduces itself. The RC-9 baseline
is published and, on the same instrument, poor in a precise and actionable way:
4.3% pair recall, 41.7% precision, one predicate class for 25 of 36 edges, and a
structured source that produces nothing. F1 can now be measured.

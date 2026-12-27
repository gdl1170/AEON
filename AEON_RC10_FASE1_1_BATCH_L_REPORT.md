# RC-10 / FASE 1.1 — Batch L (spatial / locative inventory)

**Status: batch KEPT (hold rule satisfied), phase FASE 1.1 still OPEN.**
No threshold was touched, no Canonical was written, the frozen benchmark was not
modified (`manifest_sha256 0e165bb2…` unchanged), and the RC-7 / RC-8 evidence
contracts were verified intact on the resulting graph.

| item | value |
|---|---|
| batch | **L** — 15 spatial/locative frames, 7 new predicates |
| producer file | `backend/core/knowledge_extraction.py` (non-protected) |
| inventory | `backend/core/enhanced_knowledge_graph.py` `RELATION_TAXONOMY` (non-protected) |
| new predicates | `located_in`, `crosses`, `flows_into`, `capital_of`, `hosts`, `held_in`, `works_at` |
| tests | `backend/tests/test_rc10_f11_location_frames.py` — **60 passed** |
| hidden evaluations consumed | **1 of 4** (this batch) |
| canonical / users | byte-identical (`b32c9a2d…` / `2235e1e9…`), before **and** after |
| run digest (this batch) | `6778c6e55b2a8f7dceac249c5aaca80e0c7d3a00054b330602810351ebcfdab1` |

---

## 1. What was built

A **dedicated frame table** (`_FACT_FRAMES`, 15 compiled patterns) that runs
*before* the generic verb table and *before* the copula branch, and marks the
sentence as consumed (`sentence_hits`) so the copula branch cannot emit a bogus
`is_a`/`has` from the same sentence.

Frames implemented (Italian grammar only, no corpus lexicon):

| predicate | frames |
|---|---|
| `located_in` | `si trova/trovano in|a|su`, `è/era in`, `ha sede in`, `nasce a/in`, `avviene in`, `scorre in`, `sorge in`, `sovrasta` |
| `crosses` | `attraversa`, `bagna` |
| `flows_into` | `sfocia in` |
| `capital_of` | `è la capitale di` (+ spaced and elided genitives `della`/`dell'`) |
| `hosts` | `ospita` |
| `held_in` | `si svolge/svolse in`, `si tiene in` |
| `works_at` | `lavora/lavorò per` |

Structural guards (all measured, not assumed):

- **non-assertive rejection** — `_FRAME_NONASSERTIVE` (interrogatives, conditionals,
  modals, reported speech, future) plus `_FRAME_NEGATION` (including negative
  quantifiers `nessun|nessuna|nessuno`, added after a canary showed they
  **fabricated** assertions: `Nessun fiume attraversa Vienna.` →
  `Nessun fiume / crosses / Vienna`).
- **literal `?` rejection** and `_INTERROGATIVE_OPENERS`.
- **category apposition strip**, subject *and* object, scoped to the frame path:
  `il fiume Arno` → `Arno`, `il lago di Garda` → `Garda`,
  `nel comune di Venezia` → `Venezia`. Case-sensitive capital look-ahead, so
  `il teatro alla Scala` is not stripped.
- **elided article strip** local to the frame path (`l'Aquila` → `Aquila`).
- **repeated-token collapse** for HTML flattening artifacts, **matching only** —
  the evidence remains the raw sentence.
- **`record(..., trusted=True)`** for the frame path: it skips `best()`, which
  shortens a grammatically bound phrase to any entity inside it
  (`Università di Chicago` → `Chicago`, `Basilica di San Pietro` → `Pietro`) —
  a *different fact*, not a normalisation. Non-trusted callers are unchanged.
- **local short-label allowance** (`allow_short` → `min_length=2`) so `Po`
  survives **only** on the frame path; the global `len < 3` guard is untouched.

---

## 2. Tests (positive + negative + adversarial, authored outside the benchmark)

`pytest tests/test_rc10_f11_location_frames.py -p no:randomly` → **60 passed**
(0 failed), re-run identically under 6 `PYTHONHASHSEED`
(`0 / 1 / 42 / 7 / 123 / 987654`): **60 passed every time**.

Negative / adversarial coverage: interrogatives, modals, conditionals, future,
reported speech, negative quantifiers, `?`, lowercase non-proper objects,
non-spatial prepositions, `è in riunione` / `è in uso` / `è in corso`
(narrow copula frame requires a **capitalised** object), genuine
`si trova in` *and* a look-alike that must not fire.

Determinism of the producer on the dev corpus (extraction only, no hidden):

```
6 subprocesses x 6 PYTHONHASHSEED
-> one digest b19cc99e238c3146ea8be23539f1f02e9e738f2c2f7242221d633464828c3bc1  (58 relations)
```

---

## 3. Canaries — every protection proved able to fail

Protocol: read bytes → apply one mutation → run the file → restore bytes → assert
sha256 unchanged. Baseline sha16 of the producer: **`28b9e5a414b66f50`**.

| # | protection removed | result |
|---|---|---|
| CA1 | frame loop disabled | **22 failed** |
| CA2 | negation ignored | **2 failed** |
| CA3 | container not resolved (`nel comune di X`) | **1 failed** |
| CA4 | short-label allowance disabled | **1 failed** |
| CA5 | subject apposition kept | **1 failed** |
| CA5b | object apposition kept | **1 failed** |
| CA6 | trusted labels re-resolved through `best()` | **1 failed** |

All files restored **byte-identical** after each canary.

Two canaries were initially **vacuous** and were re-targeted before being
accepted (mutation hit a duplicate code path; a case did not reach real
entities). A green canary proves nothing — recorded because it happened twice
in this batch.

---

## 4. Hold rule — measured, dev only

Instrument: the same in-process measurement run twice, once with the frame
matcher neutralised (`_match_fact_frames → []`) and once with it active.
Axis: **unit-only dev GT pairs (127)** — the extractor's own axis.

| measurement | BEFORE (frames off) | AFTER (batch L) |
|---|---|---|
| relations emitted (dev units) | 36 | **58** |
| global precision (emitted pairs in dev GT) | 0.500000 (18/36) | **0.706897 (41/58)** |
| dev M1 (unit axis) | 0.141732 (18/127) | **0.307087 (39/127)** |
| distinct predicates emitted | 9 | 15 |

Schema-only precision (batch-L predicates only): **26/28 = 0.928571**.

| hold-rule condition | threshold | measured | verdict |
|---|---|---|---|
| schema-only emission precision | ≥ 0.50 | **0.928571** | PASS |
| global precision | ≥ 0.4167 | **0.706897** | PASS (rose from 0.500000) |
| global recall grows | > 0 | **+21 pairs (+0.165355)** | PASS |

**Batch L kept.** Measured attempts used: **1 of 3**.

The 2 schema false positives are published, not hidden:

- `p019 Everest located_in catena dell'Himalaya` — the genitive object was not
  narrowed; the GT fact is `Everest part_of Himalaya` (deferred genitive batch).
- `w029 Scala di Milano hosts opere liriche` — entity-alias issue
  (`Teatro alla Scala`), not a frame error.

---

## 5. Official measurement (isolated node, frozen manifest)

Fresh isolated node (empty data dir, `SAVE_PATH` + `persistence_safety.SAVE_PATH`
re-pointed before `import main`, policy `authorised`), whole corpus ingested
through the public KAE path, then scored with the frozen `scoring.py`.

| metric | F0 baseline | batch L | ratio |
|---|---|---|---|
| **M1 overall** | 0.043353 (15/346) | **0.121387 (42/346)** | **2.80×** |
| M1 dev | 0.053279 (13/244) | **0.139344 (34/244)** | 2.61× |
| M1 hidden | 0.045455 (6/132) | **0.128788 (17/132)** | 2.83× |
| M2 overall | 0.046243 | 0.130058 (45/346) | — |
| M3 overall (diagnostic) | 0.017341 | 0.017341 (6/346) | — |
| **P overall** (contract metric, over **all** edges) | 0.416667 (15/36) | **0.676923 (44/65)** | +0.260 |
| edges in KG | 36 | 65 | — |
| `pipeline_errors` | 0 | **0** | — |

Per source kind (M1): `web 0.590909 (26/44)`, `file 0.188889 (17/90)`,
`structured 0.058537 (12/205)`, `document 0.033333 (2/60)`.

**K2-min gate (≥ 0.0867): MET** on overall, dev and hidden separately.
**K2-objective (≥ 0.20): NOT met** — 0.121387. Still open; see §9.

Split-wise precision, published honestly: the frozen contract defines `P` over
**all** edges against any GT pair, so `P` is one number (0.676923). The
split-attributed partition of the *same* 65 edges is dev 35/65 = 0.538462 and
hidden 20/65 = 0.307692 — these are **not** independent precisions (an edge can
only match the GT of the split it belongs to), and they are reported only so the
number cannot be accused of being cherry-picked.

### R4 — hidden gain vs dev gain

```
dev    gain = 0.139344 - 0.053279 = 0.086065
hidden gain = 0.128788 - 0.045455 = 0.083333   (= 0.968 x dev gain)
```

Hidden gain ≥ half dev gain → **the schema is not dev-overfitted**.
Hidden aggregate evaluations consumed in FASE 1: **1 of 4**.

### Answers (same run)

| bucket | F0 baseline | batch L |
|---|---|---|
| answer | 0.301887 (16/53) | **0.471698 (25/53)** |
| abstain | 1.000000 (11/11) | **0.909091 (10/11)** |
| honest | 1.000000 (6/6) | 1.000000 (6/6) |
| declare conflict | 0.000000 (0/3) | 0.000000 (0/3) |
| abstention rate | 0.613333 | 0.413333 |

**Declared regression (safety-relevant):** exactly one `abstain` question is no
longer abstained on. The dev split has **zero** abstain regressions (checked
question by question); the single regression is therefore in the **hidden**
split, whose content is unreadable under R2. It is recorded as a measured
trade-off of a kept schema, not explained away. FASE 1.2 must bound it.

---

## 6. Contract checks on the resulting graph (RC-7 / RC-8 preserved)

| check | measured |
|---|---|
| edges | 65 |
| edges carrying the KAE marker `validated:<candidate_id>` | **65 / 65** (0 rule-less) |
| evidence class (single census classifier, live edge) | **65 × `extracted / no_generated_template`** (0 `generated`, 0 `absent`) |
| dominant predicate share (must be < 60 %) | `is_a` 22/65 = **0.338462** |
| distinct predicates | 14 |

No evidence rule was relaxed: every new relation is backed by the extracted
sentence, and no relation was validated by generated prose.

---

## 7. M3 is blind to this batch — measured cause, not a silent result

`M3` stayed at 6 hits because the **frozen** benchmark ontology map
(`tests/rc10_benchmark/ontology.py`, contract hash `5f2645f1…`) predates the new
predicates: **35 of 65 edges** map to `UNKNOWN` (`located_in 20`, `crosses 5`,
`capital_of 4`, `hosts 3`, `works_at 1`, `held_in 1`, `flows_into 1`).
`M1` is predicate-independent by contract and **is** the K2 metric, so this does
not affect the gate. Extending the frozen map would change the measuring
instrument and require a new benchmark version with a re-measured baseline
(R1) — **not done**.

---

## 8. Residual dev misses (location class, 6 of 35)

| unit | expected | cause |
|---|---|---|
| `p040` | `elettricità → conduttori` | gate refuses a lowercase single-mention noun (0.537 < 0.55) — gate false-positive class (ii) |
| `p062` | `Olimpiadi invernali del 2006` | label ends in digits → `_norm` leaves a stopword → `negation_or_numeric_entity` |
| `w008`, `w010`, `w034` | genitive / superlative frames | deliberately deferred to the genitive batch |
| `w029` | `Teatro alla Scala` | GT alias vs extracted `Scala di Milano` |

None of these is a threshold relaxation candidate: they are either a *gate*
false positive (separate GO) or a *later grammar batch*.

---

## 9. What this batch does NOT do

- It does **not** reach K2-objective 0.20 (0.121387). The remaining gap is
  dominated by the `operation` class (86 GT facts, no system predicate) and by
  creation/meronymy/causal frames.
- It does **not** fix the gate false positives
  (`_VERB_PATTERNS` English-stem prefix in `ConceptValidationLayer._semantic_stability`;
  lowercase single-mention below 0.55) — non-protected, but a **separate GO**
  with its own measurement.
- It does **not** touch `validation_pipeline.py` (GO = NO), any protected file,
  any threshold, the frozen manifest, or the canonical.
- It does **not** migrate historical data (the 153 generated edges, the 245
  `signal` nodes, the 2 passive `is_a` edges, etc. remain, as declared by RC-8
  FASE G).
- It does **not** explain the single hidden abstain regression — the content is
  unreadable under R2 and was not inspected.

---

## 10. Reproduce

```
cd backend
# tests + determinism
for s in 0 1 42 7 123 987654; do
  PYTHONHASHSEED=$s ./.venv/bin/python3 -m pytest \
    tests/test_rc10_f11_location_frames.py -p no:randomly -q
done

# official measurement (fresh isolated node; consumes ONE hidden aggregate evaluation)
./.venv/bin/python3 tests/rc10_benchmark/run_node.py --out <tmp>/rc10_f11/batchL
```

`run_node.py` prints the score and ends with `artifacts: <path>`. Its
`artifact.json` contains hidden answers: score it in-process with
`scoring.score(json.load(...))` and publish **aggregates only**.

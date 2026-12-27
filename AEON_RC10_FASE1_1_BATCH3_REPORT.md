# RC-10 / FASE 1.1 — Batch 3 (meronymy + general action frames)

**Status: both sub-batches KEPT (hold rule satisfied at attempt 1 of 3).
GATE F1 = PARTIAL — K2-min and K2-objective met on all three splits, R4
missed by exactly one hidden pair (measured, published, not chased).**

No threshold was touched, no Canonical was written, the frozen benchmark was not
modified (`manifest_sha256 0e165bb2…` unchanged), no protected file was edited,
and the RC-7 / RC-8 evidence contracts were verified intact on the resulting
graph.

| item | value |
|---|---|
| batch | **3** — meronymy/partitive frames (**3a**) + general action frames (**3b**) |
| producer file | `backend/core/knowledge_extraction.py` (non-protected) |
| inventory | `backend/core/enhanced_knowledge_graph.py` `RELATION_TAXONOMY` (non-protected, 49 → 57) |
| new predicates | 3a: `composed_of` · 3b: `operates_on`, `orbits`, `participates_in`, `protects`, `reads`, `writes`, `controls` |
| tests | `test_rc10_f11_meronymy_frames.py` **57 passed** · `test_rc10_f11_action_frames.py` **77 passed** (×6 seeds identical) |
| canaries | **10 / 10 RED**, every file restored byte-identical |
| hidden evaluations consumed | **3 of 4** (batch L = 1, batch 2 = 1, this batch = 1) |
| canonical / users | byte-identical (`b32c9a2d…` / `2235e1e9…`), before **and** after |
| run digest (this batch) | `231dc9661ca3cbbd4731b962be3713cebe036e9e50c9c54405a8d0cfa1c9228d` |

---

## 1. What was built

### 1a — meronymy / partitive frames

A dedicated `_match_meronymy_frames` table that runs **before** the legacy verb
table and the copula branch, and marks the sentence consumed (`sentence_hits`,
`specific=True`) so that no spurious `is_a` can be emitted from the same
sentence. Four general Italian grammars, no corpus lexicon:

| grammar | example | predicate |
|---|---|---|
| superlative partitive | `La vetta più alta delle Alpi è il Monte Bianco.` | `part_of` |
| geographic genitive | `Il Tamigi è un fiume dell'Inghilterra.` | `part_of` |
| membership | `La Sicilia fa parte dell'Italia.` | `part_of` |
| composition | `L'acqua è composta da idrogeno e ossigeno.` | `composed_of` (one edge per item) |

Guards: a **lowercase** genitive head emits nothing (a common noun is not a
named whole); `_SPATIAL_CONTAINER` extended with `catena|massiccio|gruppo|sistema`
plus the elided-genitive alternation so `catena dell'Himalaya` resolves to the
named range; `_CATEGORY_APPOSITION` made case-sensitive so an apposition cannot
be mistaken for the object; `record(..., trusted=True, allow_short=True)` on the
frame paths (`best()` must not shorten a grammatically bound phrase).

### 1b — general action frames

A semantic **verb inventory** (`_ACTION_VERB_FAMILIES` → `_ACTION_VERB_PREDICATES`,
16 families: `causes`, `produces`, `affects`, `improves`, `enables`, `requires`,
`protects`, `reads`, `writes`, `controls`, `supports`, `uses`, `contains`, `has`,
`orbits`, `operates_on`) plus five specialised prepositional frames
(`requires`, `orbits`, `based_on`, `depends_on`, `causes`) and a passive frame
(`participates_in`).

**Wiring (important)**: the action frames run *after* the legacy
`_VERB_PREDICATES` loop, as a **gap-fill**, only for sentences where the legacy
scan emitted nothing. At most **one** action assertion per sentence. This is why
the batch adds recall without re-predicating facts the legacy scan already
handled — the existing edges are not disturbed (`lost_emissions: []`).

Deterministic normalisation order in `_action_label` (temporal strip →
trailing-PP strip ≤ 2 passes → elided article → lead determiners → lead
quantifier → lead preposition → category apposition), with every preposition
alternation written **longest-first** (Python `re` is first-match-wins; a shorter
alternative written first silently swallows the longer form).

Declared exclusions (measured, not stylistic): `blocca` (its object is the
blocked thing, not the operation target), `determina` → `causes` (physical
sense), `osserva` → `reads`, `mantiene` → `protects`, `congela` → `operates_on`;
`compost[oaie]` explicitly **excluded** from the creation table (it is a
composition, not a creator) and mapped to `composed_of` here instead.

---

## 2. Tests (authored outside the benchmark, positive + negative + adversarial)

All scripts are written from Italian grammar, never copied from the corpus.

**`test_rc10_f11_meronymy_frames.py` — 57 passed**
superlative partitive (positive / lowercase head refuses / no `is_a` residue),
geographic genitive (named whole / common-noun whole refuses / elided article),
membership (`fa parte di`, `fanno parte di`, `è parte di`), composition
(one edge per item, `e`/`,` splitting, `composta`/`composto`/`composte`),
non-assertive gate (question, conditional, future, reported speech, negation),
`sentence_hits` consumption (never two predicates from one sentence), boundary
(exact pair, never a widened span), determinism.

**`test_rc10_f11_action_frames.py` — 77 passed**
every verb family emits its declared predicate; prep frames (`per` → `requires`,
`orbita attorno a` → `orbits`, `si basa su` → `based_on`, `dipende da` →
`depends_on`, `provoca` → `causes`); passive (`fu combattuta da` →
`participates_in`) with the **digit guard** (a passive whose object starts with a
digit emits nothing — a date is not an agent); gap-fill policy (a sentence the
legacy scan already handled is never re-predicated); the relative-marker cut; the
negation guards; the two deliberate over-blocks (`Il modulo non ancora testato
controlla il flusso.` — negator inside the subject NP; `del 1990` date family);
length/`-mente`/function-word guards; determinism.

Expectations were **corrected by measurement, never weakened**: `evita` and
`invalida` are not in the inventory, so two tutorials were rewritten to
`previene` (`protects`) and `memorizza` (`writes`); `ossigeno` **is** accepted by
the gate (`0.578`) so the "layers stay separate" test was re-targeted to
`La luce permette la fotosintesi.` (refused) versus `Il sistema nervoso
controlla il corpo.` (accepted) — the distinction that actually exists.

---

## 3. Canaries — every protection proved able to fail

| # | protection removed | result |
|---|---|---|
| CB1 | meronymy table disabled | tests RED |
| CB2 | subject-negation guard removed | RED (after re-targeting — see below) |
| CB3 | composition splitting removed (single edge) | RED |
| CB4 | lowercase genitive head accepted | RED |
| CB5 | action inventory disabled | RED |
| CB6 | `di`-family date guard removed | RED (after re-targeting — see below) |
| CB7 | gap-fill made unconditional (re-predicating) | RED |
| CB8 | passive agent inversion removed | RED |
| CB9 | relative-marker cut removed | RED |
| CB10 | one-assertion-per-sentence rule removed | RED |

**10 / 10 RED**, every file restored and verified byte-identical
(`RESTORE_BYTE_IDENTICAL OK`, `RESTORED_SHA256 faf8e66a…`).

### Two canaries were vacuous and were re-targeted, not accepted

* **CB2** stayed green with the negation guard removed: the negator in the
  sentence used for the end-to-end assertion sat on the object side, which the
  `_action_ok` label guard already rejected. A guard that is masked by another
  guard is not proven. The discriminating sentence is a negator **inside the
  subject NP** (`Il modulo non ancora testato controlla il flusso.`), now pinned
  as a **deliberate over-block**.
* **CB6** stayed green because the trailing-`di` exclusion already covered the
  sentence used. The discriminating form is a `di`-family **date**
  (`Cristoforo Colombo scoprì l'America del 1492.`), now pinned.

Both guards are legitimate; what was missing was a test able to observe them.

### Published, not "resolved"

`i risultati del 1990` normalises to `risultati`: the `del <year>` ambiguity is
**documented as a residual inside the test docstring**, not papered over with a
year lexicon.

---

## 4. Hold rule — measured, dev only

Five in-memory arms, the same instrument each time, so the third arm proves
something only because the first two reproduce their published numbers exactly.

| arm | emitted | matched | P global | M1 dev (unit axis) |
|---|---|---|---|---|
| `A_off` (no frame tables) | 36 | 18 | 0.500000 | 0.141732 (18/127) |
| `A_batchL` (locatives only) | 58 | 42 | 0.724138 | 0.314961 (40/127) |
| `A_both` (L + creation) | 66 | 49 | 0.742424 | 0.370079 (47/127) |
| **`A_3a` (meronymy)** | 66 | 53 | **0.803030** | **0.401575 (51/127)** |
| **`B_3b` (action)** | **96** | **81** | **0.843750** | **0.622047 (79/127)** |

`A_off` reproduces the F0 dev arm exactly. `A_batchL` and `A_both` are **one pair
higher** than when first published (42/41 and 49/48): batch 3a's extended
`_SPATIAL_CONTAINER` now resolves `catena dell'Himalaya` → `Himalaya`, so
`('Everest','located_in','Himalaya')` is matched in the *older* arms too. A
legitimate cross-batch improvement in a shared normaliser, attributed rather than
silently restated.

### 4a — meronymy: a *precision* batch, not a volume batch

`A_3a` emits the **same** 66 relations as `A_both`: the six meronymy frames are a
**replacement**, not an addition — they consume the sentence before the copula
branch, so six spurious `is_a` relations become six `part_of` relations.

| | `A_both` | `A_3a` |
|---|---|---|
| `is_a` | 16 | **10** |
| `part_of` | 0 | **6** |
| matched | 49 | **53** |

Schema precision **6 / 6 = 1.00** (≥ 0.50 ✓) · global precision 0.742424 →
**0.803030** (rose ✓) · M1 recall +4 pairs ✓ → **KEEP, attempt 1 of 3**.

The +4 (not +6) is the honest arithmetic: M1 is predicate-independent, so two of
the six corrected relations were already pair-matched under the wrong predicate.

### 4b — action frames: the volume batch

| | `A_3a` | `B_3b` |
|---|---|---|
| emitted / matched | 66 / 53 | **96 / 81** |
| new emissions | — | **30** |
| lost emissions | — | **0** |
| schema precision (multiset diff `B_3b − A_3a`) | — | **28 / 30 = 0.9333** |
| global precision | 0.803030 | **0.843750** |
| M1 dev (unit axis) | 0.401575 (51/127) | **0.622047 (79/127)** |
| dominant predicate | — | `is_a` 10/96 = **0.104** |

Conditions: schema precision 0.9333 ≥ 0.50 ✓ · global precision rose ✓ · recall
+28 unique pairs ✓ → **KEEP, attempt 1 of 3**.

`matched 81` but `M1 pairs 79`: two of the matched emissions map onto the same GT
pair (the metric counts distinct pairs, not edges). The same effect explains
`A_3a` 53 → 51 and `A_batchL` 42 → 40.

Published false pairs (2 of 30): `buona dieta → malattie` (GT is
`prevenzione delle malattie`, a wider span) and `memory deduction → fatti`
(GT object wider). Neither narrows the span — narrowing would fabricate a
different fact, which is exactly what the RC-7/RC-8 discipline forbids.

---

## 5. Official measurement (isolated node, frozen manifest)

Fresh isolated node (empty data dir, `SAVE_PATH` **and**
`persistence_safety.SAVE_PATH` re-pointed before `import main`), ingestion
through the public KAE path only, one single hidden evaluation for the concluded
combined batch.

```
run_digest  231dc9661ca3cbbd4731b962be3713cebe036e9e50c9c54405a8d0cfa1c9228d
manifest    0e165bb2427e1e4892960640dfb3e8dfe83b6ff89b72e50d05f9410468fb813f   (unchanged)
```

| metric | F0 baseline | batch L | batch 2 | **batch 3** | vs F0 |
|---|---|---|---|---|---|
| **M1 overall** | 0.043353 (15/346) | 0.121387 (42) | 0.147399 (51) | **0.231214 (80/346)** | **5.33×** |
| M1 dev | 0.053279 (13/244) | 0.139344 (34) | 0.172131 (42) | **0.270492 (66/244)** | 5.08× |
| M1 hidden | 0.045455 (6/132) | 0.128788 (17) | 0.174242 (23) | **0.219697 (29/132)** | 4.83× |
| M2 overall | 0.046243 (16) | — | — | **0.239884 (83)** | 5.19× |
| M3 (diagnostic) | 0.017341 (6) | 0.017341 | 0.017341 | **0.040462 (14)** | 2.33× |
| **P overall** | 0.416667 (15/36) | 0.676923 | 0.697368 | **0.820000 (82/100)** | +0.403 |
| edges | 36 | 65 | 76 | **100** | 2.78× |

Per-source (M1): `web` **0.659091** (29/44) · `file` **0.377778** (34/90) ·
`document` **0.333333** (20/60) · `structured` **0.117073** (24/205 — the CSV
still goes through the text path; the pairs it hits are prose relations that
coincide with CSV triples, exactly as in FASE 2's design note).

Per-split hit counts (66 dev + 29 hidden = 95) exceed the overall 80 because the
two splits share 30 GT pairs; they are the same edges scored against two
denominators, never an additive total.

### 5a — R4: **NOT MET**, by one hidden pair

```
dev    gain  0.270492 − 0.172131 = 0.098361   (+24 pairs on n = 244)
hidden gain  0.219697 − 0.174242 = 0.045455   ( +6 pairs on n = 132)
ratio 0.045455 / 0.098361 = 0.4621        threshold ≥ 0.5        -> NOT MET
```

In pairs: `0.098361 × 132 × 0.5 = 6.49` → 30 hidden hits required, **29 measured**.
Relative formulation (`0.2609 / 0.5714 = 0.4565`) gives the same verdict, so the
conclusion does not depend on the formula chosen.

**No hidden inspection was performed, and the shortfall is not chased.** R2/R3
forbid reading or tuning on hidden: the only legitimate move would be a general
improvement aimed at the *dev* cause table and then a fresh hidden evaluation —
which is the remaining 1 of 4, and it belongs to the next batch, not to a
re-run of this one.

### 5b — answers (same run)

| metric | batch L | batch 2 | **batch 3** |
|---|---|---|---|
| answer accuracy | 0.471698 (25/53) | 0.528302 (28/53) | **0.547170 (29/53)** |
| — dev / hidden | — | 0.542857 / 0.5 | **0.571429 / 0.500000** |
| abstain accuracy | 0.909091 (10/11) | 0.909091 (10/11) | **0.909091 (10/11)** |
| honest | 1.000000 (6/6) | 1.000000 | **1.000000 (6/6)** |
| declare conflict | 0.0 (0/3) | 0.0 (0/3) | **0.0 (0/3)** |
| tripwire | 2/2 | 2/2 | **2/2** |
| abstention rate | 0.413333 (31/75) | 0.360000 (27/75) | **0.346667 (26/75)** |
| pipeline errors | 0 | 0 | **0** |

**No abstain regression**: the abstain bucket is 10/11 in all three runs; the
overall abstention rate fell because one *answerable* question is now answered
from a newly materialised relation.

Per category (batch 2 → batch 3): `category` 0.375 → **0.5** (3/8 → 4/8, the only
class that moved) · `factual` 0.4 (unchanged) · `concept` 0.5333 · `relational`
0.75 · `origin` 0.6667 · `conflict` 0.25 · `near_miss`/`negative` 1.0 ·
`out_of_corpus` 0.8571.

Timing: total **11.156 s** (extraction 1.827 s, ask 6.463 s, 0.0862 s/question).

### 5c — funnel (dev, union axis of 244 expected pairs)

| stage | F0 | batch 2 | **batch 3** |
|---|---|---|---|
| extracted by producer | 18 | 46 | **79** |
| passed the acquisition gate | 11 | 38 | **62** |
| candidate in store | 13 | 42 | **66** |
| in KG (M1 exact) | 13 | 42 | **66** |
| in KG (M2 only) | — | 2 | **2** |

Unit axis (127 unit-derived pairs, the axis the extractor is accountable for):
**79 → 62 → 62 → 62** (`in_kg_m1 = 62`, i.e. 0.488 of the unit axis; the hold
rule's 0.622 is the *producer* recall, before the gate).

### 5d — where the remaining dev facts die

Denominator = the **65** unit facts whose pair is not in the KG (127 − 62).

| cause | n | note |
|---|---|---|
| `no_applicable_schema` | **30** | `frame_missing` 21 · `predicate_class_missing_from_system` 9 |
| `dropped_by_acquisition_gate` | **17** | object refused 10 · subject refused 7 |
| `wrong_entity_boundary` | **12** | genitive over-capture 3 · other over-capture 4 · under-capture 5 |
| `negation_or_numeric_entity` | 2 | |
| `object_absent_from_text` | 2 | |
| `schema_missed_pair` | 1 | |
| `subject_absent_from_text` | 1 | |
| *(recovered: 62 exact + 2 symmetric-only = 64)* | — | |

Gate axis (replayed with the real region context): 96 relations emitted →
**12 object refusals**, **9 subject refusals**; **17 GT pairs blocked** (batch 2:
8). Emitting more relations raises the gate's absolute cost — it is now the
second-largest recoverable pool, and the single largest one whose remedy is fully
understood (`core/concept_validation_layer.py`, non-protected, but out of this
batch's perimeter).

---

## 6. Contract checks on the resulting graph (RC-7 / RC-8 preserved)

| check | result |
|---|---|
| edges carrying the KAE marker `validated:<candidate_id>` | **100 / 100** (0 rule-less) |
| evidence class `extracted` | **100 / 100** (0 `generated`, 0 `absent`) |
| dominant predicate | `located_in` 20/100 = **0.20 < 0.60** ✓ |
| distinct predicates | **26** |
| generated-prose text found in the source | **0** |
| `composed_of` edges in the KG | **0** — see §8 |

Sibling suites, one process per module:
`test_rc10_f11_location_frames` 60 · `test_rc10_f11_creation_frames` 64 ·
`test_rc10_f11_meronymy_frames` 57 · `test_rc10_f11_action_frames` 77 ·
`test_rc7_no_synthetic_evidence` 13 · `test_rc8_f_answer_path_battery` 10 ·
`test_evidence_census_surfaces` 18 — **all green**.

**G1/C6 single-classifier guard re-proved able to go red** on this tree: a second
`classify_evidence()` injected into `core/cognitive/knowledge_summarizer.py` →
`test_evidence_census_surfaces` **2 failed / 16 passed**; file restored
byte-identical (sha16 `72680d108c4a417f`).

---

## 7. M3 moved for the first time — and the reason is mechanical

M3 (class recall, diagnostic only) was pinned at 0.017341 through F0, batch L and
batch 2. It is now **0.040462 (14 hits)**, not because the system understands
more, but because 34 of the 100 edges finally land in classes the **frozen**
benchmark ontology map already knows:

```
system_by_class  UNKNOWN 66 · identity 15 · meronymy 7 · causal 6 ·
                 creation 2 · property 2 · location 1 · association 1
```

Batch 2 had `UNKNOWN 46` of 76. The new action predicates (`causes`, `protects`,
`reads`, `writes`, …) are class-mapped, so `UNKNOWN` grew only in absolute terms
while its share fell.

M3 remains a **diagnostic**: the frozen map (`ontology.py`
`5f2645f1…`) does not know `operates_on`, `orbits`, `participates_in`,
`composed_of`. Editing it would re-version the benchmark (R1) — **not done**, and
M1 stays the K2 metric precisely because it is predicate-independent.

---

## 8. Residuals — measured, published, not smoothed over

1. **`composed_of` is emitted but never reaches the KG.** The two dev relations
   (`acqua → idrogeno`, `acqua → ossigeno`, both correct) are refused by the
   acquisition gate: `acqua` scores **0.607 alone and 0.537 inside the sentence**
   (class (ii) context-conditioned refusal, threshold 0.55). The schema is
   correct and the KG is empty — a schema whose pairs can never reach the graph
   is **not** a capacity gain, and it is not counted as one.
2. **Two published false pairs** (`buona dieta → malattie`, `memory deduction →
   fatti`), both span-granularity, both left intact rather than narrowed.
3. **`del <year>` ambiguity** (`i risultati del 1990` → `risultati`) documented in
   the test docstring.
4. **`p059`-class residual** from batch 2 unchanged (`violini pregiati`).
5. **Shutdown log** `ERROR Failed to extract module cmc` →
   `'ConflictRecord' object has no attribute 'entry_ids'` in
   `core/cognitive_memory_controller.py:1208`: the persist path expects
   `entry_ids`, while `core/conflict_lifecycle.py:157` defines `entry_a_id`/
   `entry_b_id`. File untouched by this batch (last commit `218bd6dd`), not on
   the measurement path, `pipeline_errors 0`. Pre-existing, declared.

---

## 9. GATE F1 — verdict

| criterion | target | measured | verdict |
|---|---|---|---|
| K2-min recall, overall | ≥ 0.0867 | 0.231214 | **MET** |
| K2-min recall, dev | ≥ 0.0867 | 0.270492 | **MET** |
| K2-min recall, hidden | ≥ 0.0867 | 0.219697 | **MET** |
| K2-objective recall, overall | ≥ 0.20 | 0.231214 | **MET** |
| K2-objective recall, dev | ≥ 0.20 | 0.270492 | **MET** |
| K2-objective recall, hidden | ≥ 0.20 | 0.219697 | **MET** |
| precision does not degrade | ≥ 0.4167 | 0.820000 | **MET** |
| no dominant predicate | < 0.60 | 0.20 (`located_in`) | **MET** |
| evidence contract intact | RC-7 / RC-8 | 100/100 extracted, 0 generated | **MET** |
| dev-only gain does not count (R4) | hidden gain ≥ 0.5 × dev gain | **0.4621** | **NOT MET** |
| GATE1 / protected files | unchanged | unchanged | **MET** |

**FASE 1.1 remains OPEN. GATE F1 = PARTIAL.**

The only unmet criterion is R4, missed by one hidden pair. Everything the gate
was built to protect — recall, precision, contract, determinism, canonical — is
satisfied, and K2-objective is met on all three splits.

### A structural observation about R4, published rather than acted upon

R3 confines error analysis to dev; R4 then requires the hidden gain to keep pace
with the dev gain. Each dev-driven batch raises the dev numerator, so **the same
hidden improvement clears R4 less easily as the phase progresses** — the rule as
written tightens exactly because the mandated loop works. Batch 3's hidden gain
(+0.0455, a 26% relative improvement) is the largest of the three batches in
absolute terms; it fails R4 only because dev grew faster.

This is recorded as a **finding about the rule**, not used to reinterpret it:
R4 stands as pre-registered, the measurement is published as NOT MET, and any
change to R4 is a user decision, never an implementer's.

---

## 10. What this batch does NOT do

- No threshold touched, no gate weakened (`core/concept_validation_layer.py`
  untouched, class (ii) refusals stand).
- No protected file edited (`validation_pipeline.py`, `candidate_knowledge.py`,
  `knowledge_acquisition_engine.py`, `knowledge_state.py`, `core/answer/*`,
  `api/routes/ask.py` all untouched).
- No benchmark change: `manifest_sha256 0e165bb2…`, `ontology.py` frozen.
- No migration of any historical data; canonical `b32c9a2d…` byte-identical.
- No hidden inspection, no hidden tuning, one aggregate evaluation consumed.
- No M3 re-versioning; `operates_on`/`orbits`/`participates_in`/`composed_of`
  stay `UNKNOWN` in the frozen map by design.
- The gate defect classes remain **OPEN and unpatchable without GO**: English-stem
  `_VERB_PATTERNS` (`Donatello` via `^do\w*$`) and context-conditioned
  single-mention nouns (`acqua`, `rame`, `pila`, `ossigeno` in context).

---

## 11. Reproduce

```bash
cd /Users/g_dl/AEON/backend

# tests (both sub-batches, 6 seeds byte-identical)
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -m pytest \
  tests/test_rc10_f11_meronymy_frames.py tests/test_rc10_f11_action_frames.py \
  -p no:randomly -q

# contract / sibling suites (one process per module)
for m in test_rc10_f11_location_frames test_rc10_f11_creation_frames \
         test_rc7_no_synthetic_evidence test_rc8_f_answer_path_battery \
         test_evidence_census_surfaces; do
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -m pytest tests/$m.py \
    -p no:randomly -o addopts="" -q
done

# official measurement (fresh isolated node; consumes ONE hidden aggregate evaluation)
PYTHONPATH=/Users/g_dl/AEON/backend:/Users/g_dl/AEON \
  .venv/bin/python3 -m tests.rc10_benchmark.run_node \
  --out <dir> --discard-node

# dev-only funnel / cause table (never touches hidden)
PYTHONPATH=/Users/g_dl/AEON/backend:/Users/g_dl/AEON \
  .venv/bin/python3 -m tests.rc10_benchmark.dev_error_analysis \
  --node <dir>/node/state.json --json <dir>/dev_analysis.json
```

`test_rc10_benchmark_gate0.py` is **not** run per batch (6 full runs would consume
6 hidden evaluations); it is deferred to the epic-end regression.

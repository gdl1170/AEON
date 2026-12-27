# RC-10 / FASE 1.1 — Batch 2 (creation frames)

**Status: batch KEPT (hold rule satisfied on the first measurement), FASE 1.1
still OPEN.**

No threshold was touched, no Canonical was written, the frozen benchmark was not
modified (`manifest_sha256 0e165bb2…` unchanged), no protected file was edited,
and the RC-7 / RC-8 evidence contracts were verified intact on the resulting
graph.

| item | value |
|---|---|
| batch | **2** — creation frames (active + passive), **1** new predicate |
| producer file | `backend/core/knowledge_extraction.py` (non-protected) |
| inventory | `backend/core/enhanced_knowledge_graph.py` `RELATION_TAXONOMY` (non-protected) |
| new predicate | `created` |
| tests | `backend/tests/test_rc10_f11_creation_frames.py` — **64 passed** |
| hidden evaluations consumed | **2 of 4** (batch L = 1, this batch = 1) |
| canonical / users | byte-identical (`b32c9a2d…` / `2235e1e9…`), before **and** after |
| run digest (this batch) | `06e1c8823dfb526852b10cb3bbd3be66f29279fa35a4c77d1149b6af0ec0ac25` |

---

## 1. What was built

A second dedicated frame table (`_CREATION_FRAMES`) that runs after the
locative table and, like it, marks the sentence as consumed so the copula branch
cannot emit a bogus `is_a`/`has` from the same sentence.

| voice | frame shape | arguments |
|---|---|---|
| **active** | `<maker> <creation verb> <work>` | subject = creator, object = work |
| **passive** | `<work> <ausiliare> <participio> da/dal/dalla/dallo/dai/dagli/dalle/dall'> <maker>` | **inverted**: object = work, subject = maker |

Creation verbs (Italian morphology, no corpus lexicon):
`dipinse/dipinsero, scrisse, scolpì, compose, inventò, costruì, progettò,
realizzò, creò, fondò, ideò, disegnò, modellò, incise`.
Passive: auxiliaries `fu/furono/è/sono/venne/vennero/viene/vengono` + the same
participles (masculine/feminine/plural forms), **with `compost[oaie]`
deliberately excluded** — Italian “composto da” is a *composition*, not a
maker, and a canary proved the exclusion is what blocks it (§3, CA4).

One single predicate `created` (rather than one per verb) — deliberate:
`M1` is predicate-independent by contract, a smaller inventory avoids both a
60 %-dominant predicate and a benchmark re-version, and the cost is an `M3` that
cannot see it (§7).

Shared prelude extracted into `_frame_ready_text(sentence)` so that the four
guards that must precede **any** frame table (HTML strip, repeated-token
collapse, empty/`?` rejection, non-assertive + reported-speech rejection) cannot
drift between tables. The locative table now consumes the same prelude; its
behaviour and its 60 tests are unchanged.

New guards, all measured:

- **passive agent must start with a capital** (`(?-i:[A-ZÀ-Ü]).+?`) — otherwise
  `La band è composta da Giovanni`-style strings, and plain lowercase nouns,
  become “creators”.
- **negation** and **non-assertive** guards inherited from §1 of the shared
  prelude plus a creation-local `_CREATION_NEGATION` prefix test.
- **trailing temporal modifier stripped** from both labels
  (`Il re Giovanni firmò la Magna Carta nel 1215.` → `Magna Carta`), on the
  frame path only.
- `record(..., trusted=True, allow_short=True)` for the frame path, same as
  batch L: `best()` must not re-resolve a grammatically bound phrase.

---

## 2. Tests (positive + negative + adversarial, authored outside the benchmark)

`pytest tests/test_rc10_f11_creation_frames.py -p no:randomly` → **64 passed**
(0 failed), re-run identically under 6 `PYTHONHASHSEED`
(`0 / 1 / 42 / 7 / 123 / 987654`): **64 passed every time**.

Negative / adversarial coverage includes: interrogatives, modals, conditionals,
future, reported speech, negation in both voices, `?`, lowercase agents,
non-creation verbs, composition look-alikes **with capitalised constituents**
(`La band è composta da Giovanni e Marco.`,
`Il sistema solare è composto da Mercurio e Venere.`), and a
**frame-level** assertion that a negated passive never emits
(`_match_creation_frames(...) == []`).

Two attribution lessons recorded because they were *found*, not assumed:

1. An **end-to-end** assertion alone stayed **green** with the negation guard
   disabled, because the concept gate incidentally dropped the malformed label
   `Primavera non`. The guard is therefore asserted at the frame level — the
   layer that makes the decision (canary then bites: 3 failed).
2. A capital-letter rule **masks** a missing participle exclusion: only the
   composition look-alikes with capitalised constituents force the deliberate
   `compost-` exclusion to matter.

Determinism of the producer on the dev corpus (extraction only, no hidden):

```
6 subprocesses x 6 PYTHONHASHSEED
-> one digest 0faa52cb14dacb4d3b5ecb0947329978d3dfb5689a81ccda2394ed1faf34502b
   (135 dev units, 66 relations)
```

---

## 3. Canaries — every protection proved able to fail

Protocol: read bytes → apply one mutation → run the file → restore bytes → assert
sha256 unchanged. Baseline sha256 of the producer:
**`02082320de8b0534d42f86638440b4381efd9641b500eac75bd11f0620ebf669`**.

| # | protection removed | result |
|---|---|---|
| CA1 | creation frames disabled | **30 failed** |
| CA2 | negation guard off | **3 failed** |
| CA3 | passive not inverted | **8 failed** |
| CA4 | `compost[oaie]` read as creation | **1 failed** |
| CA5 | agent capital not required | **1 failed** |
| CA6 | trailing temporal modifier kept | **2 failed** |

All files restored **byte-identical** after each canary.

The **single-classifier guard** (RC-8 G1/C6) was re-proved able to go red on this
tree: defining a second `classify_evidence()` in
`core/cognitive/knowledge_summarizer.py` turns
`tests/test_evidence_census_surfaces.py` red (**2 failed, 16 passed**); restored
byte-identical.

---

## 4. Hold rule — measured, dev only

Instrument: one probe, three arms, **no file mutation** (the frame tables are
module globals and are toggled in memory). Axis: **unit-only dev GT pairs
(127)** — the extractor's own axis, same instrument as batch L.

The first two arms exist to prove the instrument is the same one that produced
the published numbers; without that, the third arm proves nothing.

| arm | emitted | matched | global P | dev M1 (unit) | `created` schema P |
|---|---|---|---|---|---|
| `A_off` (no frame tables) | 36 | 18 | 0.500000 | 0.141732 (18/127) | — |
| `A_batchL` (locative only) | 58 | 41 | **0.706897** | **0.307087 (39/127)** | — |
| **`B_both` (batch 2)** | **66** | **48** | **0.727273** | **0.362205 (46/127)** | **0.875000 (7/8)** |

`A_off` and `A_batchL` reproduce the F0/BEFORE and the batch-L AFTER numbers
**exactly** (36/18/0.500000/0.141732 and 58/41/0.706897/0.307087) — the
instrument is validated against its own published baselines.

| hold-rule condition | threshold | measured | verdict |
|---|---|---|---|
| schema-only emission precision | ≥ 0.50 | **0.875000 (7/8)** | PASS |
| global precision | ≥ 0.4167 | **0.727273** | PASS (rose from 0.706897) |
| global recall grows | > 0 | **+7 pairs (+0.055118)** | PASS |

**Batch 2 kept.** Measured hold-rule attempts used: **1 of 3** (the TDD RED run
is a test design step, not a measured attempt).

### Dev creation facts — what was recovered, and what was not

DEV creation GT facts = **14**; **7 recovered**, **7 not**:

| recovered (7) | unit |
|---|---|
| `Leonardo da Vinci → Gioconda` | `p004` (passive) |
| `Alessandro Manzoni → I Promessi Sposi` | `p005` |
| `re Giovanni → Magna Carta` | `p044` |
| `Michelangelo → David` | `p052` |
| `Michelangelo → Cappella Sistina` | `p053` |
| `Giacomo Puccini → Turandot` | `p055` |
| `Raffaello → Madonna Sistina` | `p058` |

| not recovered (7) | measured cause |
|---|---|
| `Alessandro Volta → pila` (`p056`) | **concept gate refuses the object** — `pila` is a lowercase single-mention noun, score < 0.55. Frame emits correctly (`_match_creation_frames` returns the triple); the gate drops it. Gate defect class (ii), separate GO. |
| `Antonio Stradivari → violini` (`p059`) | **object granularity**: the sentence says `costruì violini pregiati`; the emitted object is `violini pregiati` (the full noun phrase), the GT narrows it to the head noun. Narrowing here would be over-narrowing — `scrisse il Piccolo Principe` would become `Principe`. Not a frame error; published as an M1 residual. |
| `Ferrari → automobili`, `fotosintesi → ossigeno`, `reasoning engine → conclusioni`, `deterministic encoder → embedding a 384 dimensioni`, `Nazionale italiana → quattro Campionati del mondo` | **out of frame by predicate class** (`produces` ×3, `won`, `produces`) — these belong to the `operation` batch, not to creation frames. |

The sole schema false positive is therefore **1** (`p059`, an object-boundary
question), which is what the 0.875 schema precision measures.

### The `Donatello` gate defect, attributed — not patched

`Donatello scolpì il San Giorgio.` produces a correct frame but the concept gate
rejects the **subject**: `ConceptValidationLayer._semantic_stability` uses
`_VERB_PATTERNS` with English stems under `^(...)\w*$`, and `^do\w*$` matches
`Donatello` (stability 0.15 → score 0.525 < 0.55). Same class as `Berna`,
`Belgio`, `Benevento`, `Canada`.

Measured cost on the benchmark: **0 dev creation pairs** — none of the 9
recoverable dev creators (`Leonardo da Vinci`, `Alessandro Manzoni`,
`re Giovanni`, `Michelangelo` ×2, `Giacomo Puccini`, `Alessandro Volta`,
`Raffaello`, `Antonio Stradivari`) matches the defect pattern. The schema is
therefore **not** blamed for a pre-existing gate defect, and the gate is **not**
patched here (non-protected but out of scope: it changes a validation layer and
needs its own measurement + GO). A dedicated frame-level test
(`test_frame_emits_even_when_the_concept_gate_refuses_the_label`) pins the
frame's correctness so the attribution cannot be lost.

---

## 5. Official measurement (isolated node, frozen manifest)

Fresh isolated node (empty data dir, `SAVE_PATH` + `persistence_safety.SAVE_PATH`
re-pointed before `import main`, policy `authorised`), whole corpus ingested
through the public KAE path, scored with the frozen `scoring.py`.

| metric | F0 baseline | batch L | **batch 2** | vs F0 |
|---|---|---|---|---|
| **M1 overall** | 0.043353 (15/346) | 0.121387 (42/346) | **0.147399 (51/346)** | **3.40×** |
| M1 dev | 0.053279 (13/244) | 0.139344 (34/244) | **0.172131 (42/244)** | 3.23× |
| M1 hidden | 0.045455 (6/132) | 0.128788 (17/132) | **0.174242 (23/132)** | 3.83× |
| M2 overall | 0.046243 | 0.130058 | **0.156069 (54/346)** | — |
| M3 overall (diagnostic) | 0.017341 | 0.017341 | 0.017341 (6/346) | blind (§7) |
| **P overall** (over **all** edges) | 0.416667 (15/36) | 0.676923 (44/65) | **0.697368 (53/76)** | +0.281 |
| edges in KG | 36 | 65 | **76** | — |
| nodes in KG | 65 | 100 | **123** | — |
| `pipeline_errors` | 0 | 0 | **0** | — |

Per source kind (M1): `web 0.590909 (26/44)`, `file 0.288889 (26/90)`,
`structured 0.087805 (18/205)`, `document 0.033333 (2/60)`.

**K2-min gate (≥ 0.0867): MET** on overall, dev and hidden separately.
**K2-objective (≥ 0.20): NOT met** — 0.147399. FASE 1.1 stays OPEN; the gap is
dominated by `operation` (86 GT facts, **no** system predicate) and by
meronymy/causal/property frames.

Funnel (dev, same probe as FASE 1.0 — union axis then unit axis):

| stage | F0 | batch L | **batch 2** |
|---|---|---|---|
| extracted by producer | 18 | 34 | **46** |
| passed the acquisition gate | 11 | 27 | **38** |
| candidate in store | 13 | 34 | **42** |
| validated | 13 | 34 | **42** |
| in KG (M1 exact) | 11 | 34 | **42** |
| in KG (M2 only) | 1 | 1 | **2** |

Unit axis (127): **18 → 11 → 12 → 12** (F0) → **46 → 38 → 38 → 38** (batch 2).

Ingest deltas vs batch L: `file` 100 units → **38** validated / 71 nodes /
40 knowledge (was 15 / 31 / 16); `web` 42 → **32 / 44 / 32** (was 16 / 26 / 16);
`document` 60 → 4 / 8 / 4 (unchanged); `structured` 1 → **0 / 0 / 0**
(unchanged — FASE 2's job).

### R4 — hidden gain vs dev gain

```
dev    gain = 0.172131 - 0.139344 = 0.032787
hidden gain = 0.174242 - 0.128788 = 0.045455   (= 1.386 x dev gain)
```

Hidden gain ≥ half dev gain → **the schema is not dev-overfitted** (hidden gained
*more* than dev). Hidden aggregate evaluations consumed in FASE 1: **2 of 4**.

### Answers (same run)

| bucket | F0 baseline | batch L | **batch 2** |
|---|---|---|---|
| answer | 0.301887 (16/53) | 0.471698 (25/53) | **0.528302 (28/53)** |
| abstain | 1.000000 (11/11) | 0.909091 (10/11) | **0.909091 (10/11)** |
| honest | 1.000000 (6/6) | 1.000000 | **1.000000 (6/6)** |
| declare conflict | 0.000000 (0/3) | 0.000000 | **0.000000 (0/3)** |
| abstention rate | 0.613333 | 0.413333 | **0.360000** |

Answer accuracy by split: dev **0.542857 (19/35)**, hidden **0.500000 (9/18)**.
By category: `origin 1.0 → 0.666667`, `concept 0.4 → 0.533333`,
`relational 0.75`, `factual 0.4`, `category 0.375`, `conflict 0.25`,
`near_miss / negative 1.0`, `out_of_corpus 0.857143`.

No new abstain regression was introduced by this batch (still 10/11, the single
loss being the one batch L already declared; content unreadable under R2).

---

## 6. Contract checks on the resulting graph (RC-7 / RC-8 preserved)

Single census classifier, no second implementation:

| check | measured |
|---|---|
| edges | 76 |
| edges carrying the KAE marker `validated:<candidate_id>` | **76 / 76** (0 rule-less) |
| evidence class | **76 × `extracted`** (0 `generated`, 0 `absent`) |
| dominant predicate share (must be < 60 %) | `is_a` 22/76 = **0.289474** |
| `created` share / count | **11 / 76 = 0.144737** |
| distinct predicates | 15 |

RC-7 suites green (`test_rc7_no_synthetic_evidence.py` 13,
`test_rc7_upload_path_contract.py` 6), RC-8 F behavioural battery green
(`test_rc8_f_answer_path_battery.py` 10), census suite green
(`test_evidence_census.py` 36), batch L suite green (60).

---

## 7. M3 is blind to this batch — measured cause, not a silent result

`M3` stayed at 6 hits. The **frozen** benchmark ontology map
(`tests/rc10_benchmark/ontology.py`, contract hash `5f2645f1…`) predates both
batches: **46 of 76 edges map to `UNKNOWN`** (batch L's 7 spatial predicates
plus `created`). `M1` is predicate-independent by contract and **is** the K2
metric, so the gate is unaffected. Extending the frozen map would change the
measuring instrument and require a new benchmark version with a re-measured
baseline (R1) — **not done**.

---

## 8. Residual dev misses in the creation class

| unit | expected | cause |
|---|---|---|
| `p056` | `Alessandro Volta → pila` | gate refuses the object (`pila` < 0.55) — gate defect class (ii) |
| `p059` | `Antonio Stradivari → violini` | object granularity (`violini pregiati`) |
| `p031`, `p061`, `p065`, `t022`, `t038` | `produces` / `won` | out of frame by predicate class → `operation` batch |

Nothing here is a threshold-relaxation candidate.

---

## 9. What this batch does NOT do

- It does **not** reach K2-objective 0.20 (0.147399).
- It does **not** fix the two gate false-positive classes
  (`_VERB_PATTERNS` English-stem prefix; lowercase single-mention < 0.55) —
  non-protected, but a **separate GO** with its own measurement. Measured cost of
  the English-stem class on this batch: **0 dev pairs**; the lowercase class
  costs **1** (`pila`).
- It does **not** touch `validation_pipeline.py` (GO = NO), any protected file,
  any threshold, the frozen manifest, or the canonical.
- It does **not** migrate historical data (153 generated edges, 245 `signal`
  nodes, etc. remain, as declared by RC-8 FASE G).
- It does **not** narrow noun phrases to a head noun: over-narrowing a title
  (`Piccolo Principe` → `Principe`) would fabricate a different fact.

---

## 10. Reproduce

```
cd backend
# tests + determinism
for s in 0 1 42 7 123 987654; do
  PYTHONHASHSEED=$s ./.venv/bin/python3 -m pytest \
    tests/test_rc10_f11_creation_frames.py -p no:randomly -q
done

# hold rule (dev only, in-memory arms, no file mutation)
./.venv/bin/python3 <tmp>/rc10_f11/batch2_hold_rule.py

# official measurement (fresh isolated node; consumes ONE hidden aggregate evaluation)
./.venv/bin/python3 tests/rc10_benchmark/run_node.py --out <tmp>/rc10_f11/batch2
```

`run_node.py` prints the score and ends with `artifacts: <path>`. Its
`artifact.json` contains hidden answers: score it in-process with
`scoring.score(json.load(...))` and publish **aggregates only**. The declared
`run_digest` was re-derived from the published `artifact.json`
(`SELF_REPRODUCIBLE True`).

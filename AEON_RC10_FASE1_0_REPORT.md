# RC-10 / FASE 1.0 — DEV error analysis (deliverable)

**Status: CLOSED.** Analysis only — no producer schema was added, no threshold was
touched, no data was migrated, the frozen benchmark was not modified.

| item | value |
|---|---|
| split analysed | **dev only** (R2 enforced twice: filtered at load *and* re-asserted in `render()`) |
| frozen manifest | `0e165bb2427e1e4892960640dfb3e8dfe83b6ff89b72e50d05f9410468fb813f` |
| baseline run_digest | `5b6f20555c3fd18bec5229e8124c5a926111b5ac34a255ba57538effcfd5f053` |
| probe | `backend/tests/rc10_benchmark/dev_error_analysis.py` (standalone, not collected) |
| report JSON | `dev_analysis_v3.json` — sha256 `c46ecd77ff6fb92576d1afc865ef5130fdd29330ec871790b70a4863b0c6fa9f` (2 runs → identical) |
| hidden read | **no** — no hidden fact, sentence or error was read or stored |

The probe reads only the persisted node, replays the *real* extractor
(`extract_knowledge`) and the *real* pre-store gate
(`RelationValidator.validate_triple`) with the context production actually
passes. Every attribution below is a replay of the production call with its real
arguments, never an inference from the text shape.

---

## 1. Baseline funnel

Two denominators, published separately because they answer different questions.

### 1a. Over distinct DEV GT pairs — the official metric axis (244)

| stage | pairs |
|---|---|
| expected (unit 127 + structured 136, union) | **244** |
| extracted by the producer | 18 |
| producer emission passed the pre-store gate | 11 |
| candidate in store | 13 |
| validated | 13 |
| **in KG (M1 exact)** | **13** |
| in KG only reversed (M2) | 1 |

`13/244 = 0.053279` — **reconciles exactly** with the frozen baseline dev M1.

### 1b. Restricted to unit pairs — the extractor's own axis (127)

| stage | pairs |
|---|---|
| expected | **127** |
| extracted by the producer | 18 |
| producer emission passed the pre-store gate | 11 |
| candidate in store | 12 (1 pair came from another source in the node) |
| in KG (M1) | 12 (same 1) |

Honest caveat: the node was ingested from the **whole** corpus (all 202 units
plus the CSV through the text path), so a dev GT pair can be credited to a
non-unit emission. Exactly **1** such pair exists (`Colosseo → Roma`). The
union axis is the one the benchmark scores; the unit axis is the one the
extractor is accountable for. Both are published; neither replaces the other.

Structured axis (136 dev rows): 3 rows in candidate store, 3 in KG — and all
**three** are pairs that a unit sentence also states (`Roma→Italia`,
`Nazionale italiana→quattro Campionati del mondo`, `Zibberio→Quandrix`). The
structured *source kind* itself validated **0** (F0 baseline: `0 nodes / 0
knowledge`); the 3 pairs exist because the CSV text was ingested through the
text path and overlapped the units. Its cause axis is "no structured path"
(FASE 2), not an extractor schema gap.

---

## 2. Cause table — DEV unit facts (129, exclusive ladder, ordered by yield)

Share is of the **117 non-recovered** facts.

| # | cause | count | share |
|---|---|---|---|
| 1 | `no_applicable_schema` | **86** | **73.5 %** |
| 2 | `wrong_entity_boundary` | 18 | 15.4 % |
| — | `recovered_in_kg` (not a failure) | 12 | — |
| 3 | `dropped_by_acquisition_gate` | 7 | 6.0 % |
| 4 | `object_absent_from_text` | 3 | 2.6 % |
| 5 | `negation_or_numeric_entity` | 2 | 1.7 % |
| 6 | `subject_absent_from_text` | 1 | 0.9 % |

**Zero**: `direction_only`, `discarded_downstream`, `schema_missed_pair`,
`coreference_or_implicit_subject`, `fact_in_complex_sentence`.

So: *inside* the candidate store nothing is discarded (0). The knowledge is not
lost **after** admission — it is never emitted, or it is refused **before** the
store.

### 2a. `no_applicable_schema` sub-split (measured)

| sub-cause | count | meaning |
|---|---|---|
| `frame_missing` | **58** | the GT class **has** a system predicate; no surface frame recognises the sentence |
| `predicate_class_missing_from_system` | **28** | the GT class has **no** predicate at all in `RELATION_TAXONOMY` (`operation`, `origin`, `composition`, `temporal`, `quantity`) |

M1 is predicate-independent: a missing predicate class is an **M3** cap, not an
M1 cap. It is reported as a sub-split, never merged into the M1 cause counts.

### 2b. `wrong_entity_boundary` kinds (measured)

| kind | count | example |
|---|---|---|
| `genitive_overcapture` | **10** | `Milano è il capoluogo della Lombardia` → `is_a "capoluogo della Lombardia"` |
| `overcapture_other` | 3 | |
| `undercapture` | 5 | |

`genitive_overcapture` is the actionable class: the object span swallowed a
`di`-complement. It is fixed by a dedicated frame (`capital_of`, `part_of`), not
by widening the copula rule.

---

## 3. FINDING F1-F1 — the pre-store gate is mis-wired (systemic, not 7 cases)

36 relations are emitted by the producer on the 135 dev units; **27 pass, 9 are
refused**. Exactly **7** of the refusals are GT facts:

`p017 Torre di Pisa/has_property/inclinata`, `p022 Sole/is_a/stella`,
`p031 fotosintesi/produces/ossigeno`, `p065 Ferrari/produces/automobili`,
`p071 mancanza di ossigeno/causes/soffocamento`,
`p082 quadrato/has_property/quattro lati uguali`,
`p088 triangolo/has_property/tre lati` — refusals `soggetto 3`, `oggetto 4`.

**Root cause.** `source_continuum.py:1187` builds
`region_context = f"{rec.origin} [unit:{unit.index}]"` and passes it to
`ConceptValidationLayer.is_valid(label, context)`. That layer scores *document
independence* by counting occurrences of the label **in the context string**:
`0.35` when absent, `0.55` at 1, `0.8` at ≥2. The context is the **origin label**
(`…/rc10_corpus_file.md`), which contains no object noun, so any concrete object
gets `0.35` and the composite score can fall under `min_score = 0.55`.

**Reconstruction is measured, not assumed.** The gate is replayed with
`origin` only, while production passes `origin [unit:N]`. Each of the 36
decisions was re-run with `context + " [unit:1]"` and the outcomes compared:
`context_suffix_mismatches = 0`. The suffix adds no content token, so the
replay is decision-equivalent to the real call.

**It is not a 7-case edge — it caps the whole phase.** Measured by replaying the
gate on the 117 non-recovered dev facts with a *perfect* extractor (GT subject
and object, the system predicate of the GT class):

| context | facts refused | ceiling over the 117 |
|---|---|---|
| the real one (`origin`) | **53** | **0.547** |
| the sentence (`unit.text`) | 31 | 0.735 |

Per class (refused by the origin context / class total): location 3/28,
operation 7/28, causal 8/19, creation 2/12, meronymy 1/8, identity 3/7,
property 2/6, origin 1/3, association 1/3, composition 2/2, temporal 1/1.

**Precision is not sacrificed by fixing it.** A/B on the 36 real emissions:
with the origin context `27/36` pass and `11` of the gate-passing pairs are GT
(precision of admissions `11/26 = 0.42`); with the sentence `36/36` pass and
`18` are GT (`18/36 = 0.50`). The 9 extra admissions are 7 GT + 2 non-GT.

**Status: reported, NOT fixed.** No threshold was lowered and the validator was
not touched. The fix supplies the *correct input* (the document text the label
was extracted from) — it is a wiring correction, not a relaxation — but it
changes when candidates are admitted **system-wide**, so it needs an explicit
GO and its own measurement (hold rule + canary), separate from the schema loop.

---

## 4. Ordered F1.1 plan (expected yield, measured)

Ordering is by *measured* fact count, not by intuition.

| order | item | facts | notes |
|---|---|---|---|
| 0 | **gate context fix** (F1-F1) | **+22 recoverable** (7 already emitted + 15 not yet) | prerequisite multiplier: without it ~45 % of any new schema's facts are refused before the store |
| 1 | `located_in` frames | **16** | `si trova a/in`, `nasce su`, `avviene in/nei`, `scorre in/nei`, `si svolge a`, `si tiene a`, `sfocia in` |
| 2 | `has_property` frames | 6 | `è inclinata`, `è il più <adj>`, `ha <n> lati` |
| 3 | `part_of` frames | 5 | `è la vetta più alta di…`, `è un arcipelago di…`, `fa parte di`, `si trova nella catena di` |
| 4 | `crosses` / `hosts` | 4 + 2 | `attraversa`, `bagna`, `ospita` |
| 5 | `capital_of` | 3 | `è la capitale di`, `è il capoluogo di` |
| 6 | creation verbs | 8 | `dipinse`, `scrisse`, `scolpì`, `compose`, `inventò`, `creò`, `firmò` |
| 7 | `causes` verbs | 5 | `provoca`, `causa`, `determina` |
| 8 | `contains` | 3 | `contiene` |
| 9 | `operation` class + verb frames | **28** | needs `operation` in `RELATION_TAXONOMY` + explicit verb inventory |
| 10 | `born_in` / `died_in` / `founded_in` | 3 | numeric/date entity — inherently hard |
| 11 | `composed_of`, `follows` | 3 | |

Items 1–8 are `frame_missing` (58 facts, one producer file, no taxonomy change).
Item 9 is `predicate_class_missing` (28 facts, needs the inventory extension).

Target K2-min `0.0867` = ≥ 21 pairs over 244. With the gate fix (18 emitted → 18
admitted) plus item 1 alone (~16 located_in pairs), the dev pair count reaches
the low thirties — **the gate fix plus one schema batch is sufficient**, and
neither requires a threshold change.

---

## 5. What the analysis does NOT conclude

- It does **not** say the extractor is the only problem: the gate cap (0.547) is
  measured, and item 0 is a prerequisite.
- It does **not** claim `object_absent_from_text` (3) is a producer bug — those
  are GT canonicalisations the sentence does not literally contain
  (`prevenzione delle malattie`, `italiano` vs `Italia`).
- It does **not** treat the structured axis (136 dev rows, 0 recovered) as an
  extractor failure: the CSV is ingested through the text path on purpose; the
  real structured path is FASE 2.
- It does **not** merge the `predicate_class_missing` sub-split into the M1
  cause counts. M1 ignores predicates; missing predicates cap M3.
- It does **not** use the hidden split at any point. Hidden aggregate
  evaluations consumed so far in FASE 1: **0**.

---

## 6. Reproduce

```
cd backend
PYTHONPATH=/Users/g_dl/AEON/backend:/Users/g_dl/AEON \
  ./.venv/bin/python3 -m tests.rc10_benchmark.dev_error_analysis \
  --node <frozen-node>/state.json --json dev_analysis_v3.json
```

Two consecutive runs produce a byte-identical JSON
(`c46ecd77ff6fb92576d1afc865ef5130fdd29330ec871790b70a4863b0c6fa9f`).

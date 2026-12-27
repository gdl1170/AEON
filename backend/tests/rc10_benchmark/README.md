# RC-10 benchmark — frozen instrument

This directory is a **measuring instrument**, not part of the product. It exists
so that every RC-10 claim ("the extractor got better", "the dialogue handles
context") is a number produced by the same code on the same corpus, before and
after. It must not be edited to make a result look better.

## What is frozen and how it is pinned

| artifact | pinned by | value |
|---|---|---|
| corpus + questions + ontology + benchmark | `manifest_digest()` | `0e165bb2427e1e4892960640dfb3e8dfe83b6ff89b72e50d05f9410468fb813f` |
| metric definitions | `contract["scoring_sha256"]` | printed by every run |
| split rule | `benchmark.SPLIT_RULE` | `hidden <=> int(digits(id)) % 3 == 0 (units); row_index % 3 == 0 (csv)` |
| the measurement itself | `run_digest` | `5b6f20555c3fd18bec5229e8124c5a926111b5ac34a255ba57538effcfd5f053` |

`scoring.contract_block()` is written into every `score.json`, so a run is
self-describing: it names the exact bytes of the instrument that produced it.
`scoring.run_digest()` is a declared projection of the artifact (timing and
per-run identities excluded, everything else included) and is reproducible from
the published `artifact.json` alone — asserted by
`tests/test_rc10_benchmark_gate0.py`.

## Files

| file | role |
|---|---|
| `ontology.py` | declared predicate inventory. `SYSTEM_PREDICATE_CLASS` maps the 41 relations in `RELATION_TAXONOMY` to the 12 GT classes; `GT_PREDICATE_CLASS` declares the GT lemmas. No hidden mapping. |
| `corpus.py` | 202 units (60 `document`, 100 `file`, 42 `web`) — 192 informative + 10 noise. Each unit carries the facts it states, hand-annotated. |
| `corpus_structured.csv` | 205 triples, 65 declared predicates, no duplicate triple. The *structured* source kind. |
| `questions.jsonl` | 75 questions: 53 `answer`, 11 `abstain`, 3 `declare_conflict`, 8 `honest`, plus 6 `tripwire`. Categories include `out_of_corpus` (7), `near_miss` (6), `conflict` (4), `negative` (6). |
| `benchmark.py` | loaders, `SPLIT_RULE`, `gt_pairs`/`gt_facts` (deduped), `manifest()`/`manifest_digest()`. |
| `scoring.py` | the metric contract (below), `contract_block()`, `run_digest()`, `score()`, `headline()`. |
| `run_node.py` | runs the whole thing on a **fresh, isolated node** and writes `artifact.json` + `score.json`. |

## The metric contract

Declared in `scoring.METRIC_CONTRACT` and reprinted in every score:

- **M1 `pair_recall_exact`** — GT `(subject, object)` matched by a KG edge of the
  same direction. Predicate ignored. **This is the K2 metric.**
- **M2 `pair_recall_sym`** — same pair, either direction. Diagnostic.
- **M3 `class_recall`** — direction-exact pair present **and** the system
  predicate's class equals the GT lemma's class. Diagnostic only: about a third
  of the GT predicates belong to `operation`, for which the certified taxonomy
  has no system predicate, so M3 is structurally zero there.
- **P `pair_precision`** — every edge whose pair appears in the GT (either
  direction) over all edges. Measured on a fresh node, so the denominator holds
  only RC-10 edges.

Aggregate accuracy (`answer_accuracy`, `abstain_accuracy`, `honest`,
`declare_conflict`) is gated by **text markers**, not by mode alone:
`low_confidence` is not treated as abstention. Marker matching is accent-folded
for markers only; expected/forbidden content terms are compared exactly.
`pipeline_errors` is a tripwire that must be `0`.

## Split rule

The split is a **function of the identifier**, never a hand-picked partition:

```
unit  -> hidden  <=>  int(digits in unit_id) % 3 == 0
csv   -> hidden  <=>  row_index % 3 == 0
```

Measured: 50 dev / 25 hidden questions; 202 units split accordingly. A schema
that only helps on the dev half does not count as an improvement.

## Running it

```bash
cd backend
./.venv/bin/python3 tests/rc10_benchmark/run_node.py --out "$TMPDIR/rc10_run" --discard-node
```

Isolation recipe (also enforced by `run_node.py`):

- fresh node: `SAVE_PATH` in `core.persistence` **and**
  `core.persistence_safety` re-pointed **before** `import main`; nothing is
  copied from the canonical, so precision is not polluted by other corpora;
- `AEON_PERSISTENCE_POLICY=authorised` (the node must be able to persist its
  own state at its own path — protection comes from the re-point);
- `AEON_DATA_DIR` redirected, **no** `AEON_MAINTENANCE_MODE`;
- `AEON_ALLOW_DEV_BYPASS=1`, rate limits raised;
- ingest through the public KAE path `/api/v1/source-continuum/register` +
  `/process`, never by writing the graph directly.

The run exits non-zero if the live canonical moved. `canonical_untouched` is
also recorded in `score.json`.

## Gate 0

`tests/test_rc10_benchmark_gate0.py` runs six independent processes with
different `PYTHONHASHSEED` values and requires **one** `run_digest`, zero
pipeline errors, an untouched canonical, the frozen manifest, the declared
contract, and a digest that:

- is reproducible from the published artifact;
- changes when an answer changes;
- ignores only timing and per-run identities.

Cost: about 60 s for the module (6 × ~9 s). That is the price of not fooling
ourselves: two of the three determinism defects found in FASE 0 were invisible
in a single run.

## Rules for using it

1. Never edit the corpus, the questions, the ontology or `scoring.py` to move a
   number. If the instrument is wrong, fix it **and** say so in the report,
   re-publishing the manifest and the digest.
2. Report `dev` and `hidden` separately. An improvement that exists only on the
   dev half is not an improvement.
3. A lower number on a *true* KG is better than a higher number on a fabricated
   one. Precision is measured on a fresh node on purpose.
4. Changes to the answer text are changes to the measurement. The RC-7/RC-8
   evidence contracts are part of the instrument: a run that asserts a
   generated relation as fact is scored as dishonest even if it "matches" a GT
   term.

# RC-7 / P1 — Evidence contract in the knowledge producer

**Baseline**: `8aac07f3` · canonical `b32c9a2ded1df85b…` (6 469 977 B, mtime
1790804770) · `users.json` `2235e1e9…` (410 B) — **untouched** (GATE1 verified
before and after every run).

**Scope**: `backend/core/knowledge_extraction.py` + its acceptance suite + one
dependent fixture whose premise was satisfied only by the defect. No threshold,
no KAE/`authorized_write` change, no INV-01…INV-11 change, no protected file, no
`source_continuum.py` change, no canonical mutation.

---

## A — Directive

> "Fermati soltanto quando la pipeline è rispettata: acquisisce da più fonti e
> applica la pipeline. Regola fondamentale: non usa e non è un LLM, ma il
> chatbot si comporta come se lo fosse con le regole interne ad AEON e la sua
> pipeline di acquisizione."

RC-7 is the producer half of that sentence. A pipeline cannot be "respected" if
the evidence that validates a relation is prose the system wrote about itself.

---

## B — What the producer actually did (root cause, measured)

`submit_extracted_knowledge()` submitted **two different classes of candidate**
through **one** path:

| class | origin | previous evidence |
|---|---|---|
| relation candidates | `RelationExtractor` — a real sentence | `r.source_sentence` (extracted) |
| unlinked entity/concept candidates | vocabulary/typing inference with no sentence | `DescriptionGenerator.describe(...)` (generated) |

Both call sites — the entity loop and the concept loop inside
`_submit_unlinked_node_candidate()` — passed the generated description as
`evidence=[...]`. `ValidationPipeline` decides on confidence + source
reliability and **does not look at evidence at all**; `validate_candidate()`
only validates `pending` candidates. So a system-inferred typing
(`concept → ("tecnologia", 0.8)`, `entity → ("luogo", 0.75)`) plus a
self-generated sentence crossed the 0.55 threshold and the KAE consolidated it
into the graph with `rules=["validated:<id>"]`.

Once persisted, the generated sentence is an ordinary `str`: nothing downstream
could tell it apart from an extracted one. That is why 153 of the 189
`validated:` edges in the canonical carry template prose.

Measured example (`Resolve is_a Persone`, `SQL is_a Tecnologia`, confidence
0.6224, source `file:core/auth.py`) reproduced in the RC-6 isolated re-ingestion.

---

## C — The four quantities, now distinct in code

| quantity | type / carrier | may validate a relation? |
|---|---|---|
| **extracted evidence** | `str` from `ExtractionResult.source_sentence` / `sentence_hits` | **yes** |
| **generated description** | `GeneratedText(str)` — a distinct subclass | **never** |
| **declared source** | `candidate.source` (`file:` / `document:` / `web:`) | **never** (provenance only) |
| **validated relation** | KG edge with `validated:<candidate_id>` | — outcome, not an input |

The distinction is **structural** (`isinstance`), not a text heuristic: no
sentence that merely *looks* generated is rejected, and no generated sentence
slips through by looking extracted.

---

## D — Implementation

`backend/core/knowledge_extraction.py` only (+133 / −22, AST valid).

- **`:1643`** `class GeneratedText(str)` — the type returned by
  `DescriptionGenerator.describe()` (`:1647`). It remains a `str` so every
  presentation consumer keeps working unchanged.
- **`:1804`** `NO_EXTRACTED_EVIDENCE_REASON = "no_extracted_evidence"`.
- **`:1814`** `_extracted_evidence(items)` — keeps only items that are not
  `None` and **not** `GeneratedText`, stripped and non-empty.
- **`:1835`** `_reject_without_extracted_evidence(store, candidate, summary)` —
  uses the **existing** lifecycle transition `CANDIDATE → REJECTED` through
  `store.update_state(id, "rejected", reason=...)`. Fail-closed: if
  `update_state` is unavailable or raises, it sets `candidate.state` and
  `candidate.state_reason` directly, so the candidate can never remain
  `pending`. Increments `summary["candidates_without_extracted_evidence"]`
  (`:1868`) and records the id.
- **`:1874`** `_submit_unlinked_node_candidate()` — computes
  `evidence = _extracted_evidence(...)`; when empty it **rejects** and returns
  **without** appending to `candidate_ids`, so the validator never sees it.
- **`:1995`** relation path — `evidence=_extracted_evidence([r.source_sentence])
  or None`; **`:2001`** relations without an extracted sentence are rejected
  instead of submitted.
- **`:2031` / `:2046`** the two unlinked call sites now pass `evidence=None`
  (with the comment stating that a generated description is never evidence).

`DescriptionGenerator` was **not** deleted: it is a presentation utility. It is
simply no longer referenced as evidence anywhere in the producer.

**Not touched**: `validation_pipeline.py`, `knowledge_acquisition_engine.py`,
`candidate_knowledge.py`, `knowledge_lifecycle.py`, `knowledge_state.py`,
`source_continuum.py` (all read-only; the first four are protected).

---

## E — Tests

### New acceptance suite — `backend/tests/test_rc7_no_synthetic_evidence.py`

**13 passed / 0 failed** (in-memory; no boot, no canonical).

It asserts, as a contract rather than as an implementation detail:

1. a generated description is a distinct type from extracted text;
2. a generated description alone cannot validate a relation;
3. a declared source without extracted text is not evidence;
4. generated text passed as evidence is dropped, not validated;
5. an insufficient-evidence candidate gets the contractual outcome
   (`rejected` + `state_reason == "no_extracted_evidence"`);
6. no validated edge exists for candidates without admissible evidence;
7. the rejection is durable (`validate_candidate` returns the stored state,
   it does not resurrect it);
8. a real extracted sentence still validates and materialises an edge whose
   evidence **is** that sentence;
9. a relation and an unlinked concept in the same source are treated
   differently (one validated, one rejected);
10. re-submitting the same source stays idempotent (dedup + `confirm_source`,
    no second candidate, no second rejection);
11. materialisation failure is still distinct from epistemic refusal;
12. the summary counts what was rejected and names the ids;
13. `GeneratedText` subclasses `str` (presentation compatibility).

### Canaries — the suite can fail

| mutation | result |
|---|---|
| generated text re-admitted as evidence at the concept site | **6 failed** |
| the rejection branch removed from `_submit_unlinked_node_candidate` | **6 failed** |

File restored **byte-identically** after each canary
(`sha256 1d3521179e615ba8587e2d46363eee1062da7c67473b79c44e3da12ba1f4ad5b`).

### Regression — one pytest process per module

| module | result |
|---|---|
| `test_knowledge_extraction` | 11 passed |
| `test_acquisition_pipeline_contract` | 3 passed / 1 skipped |
| `test_acquisition_pipeline` | 5 passed |
| `test_multi_source_pipeline_contract` | 14 passed |
| `test_definition_proof` | 12 passed / 1 skipped |
| `test_alfabit_knowledge_cycle` | 2 passed |
| `test_source_continuum` | **17 passed / 1 failed** (`test_i_src_7`, pre-existing) |
| `test_source_continuum_poweruser_gate` | 9 passed |
| `test_semantic_learning_candidates` | 4 passed |
| `test_semantic_learning_layer` | 9 passed |
| `test_concept_learning_promotion_integrity` | 13 passed |
| `test_concept_learning_confidence` | 1 passed |
| `test_bootstrap_foundation_acquisition` | 3 passed |
| `test_startup_autonomous_acquisition` | 4 passed |
| `test_web_acquisition_integrity` | 2 passed |
| `test_source_assimilation_ultimate_raspberry` | **6 passed / 1 failed** (`test_i_ur_7`, pre-existing) |
| `test_source_assimilation_drivers` | 8 passed / 1 skipped |
| `test_f3_att_materialisation_observability` | 9 passed |
| `test_kg_writer_authorization_structural` | 17 passed |
| `test_planner_runtime` | 2 passed |
| `tests/experimental` | 26 passed |
| `tests/answer` (R12) | 151 passed |

Registry consumers after the governance edit: `test_lane_a_fail_closed` 22 ·
`test_acv5_flaky_governance` 52 · `test_audit_registry_contract` 15 ·
`test_commit_gate` 88 · `test_s10_invariants_ci` 14.

### One fixture corrected (its premise was the defect)

`test_source_continuum.py::test_i_src_6_revisit_can_refine_existing_knowledge`
used `KNOWLEDGE_POOL[31]` = *"La capitale del Belgio è Bruxelles."*, which
extracts **no relation** (the `del` contraction is not matched). The test passed
only because the unlinked `Belgio`/`Bruxelles` concepts became "knowledge"
through generated prose. With the fix the unit correctly stays `extracted`.

The premise of the test is valid; the fixture changed to `KNOWLEDGE_POOL[34]` =
*"La capitale della Norvegia è Oslo."*, which really extracts
`Norvegia —has→ Oslo`. **No assertion was weakened** — refinement is now
verified on knowledge that the source actually asserts. The new comment states
the reason in the test itself.

---

## F — Isolated end-to-end experiment (real public pipeline, on a copy)

Method: copy the canonical → re-point `core.persistence.SAVE_PATH` **and**
`core.persistence_safety.SAVE_PATH` **before** `import main` → `AEON_DATA_DIR`
separated → `AEON_PERSISTENCE_POLICY=read_only` (the shutdown flush is refused:
`canonical persist skipped: reason=launch_read_only force=True`). Sources
submitted through the public `POST /api/v1/source-continuum/register` +
`/process`.

### Confinement

| gate | result |
|---|---|
| live `state.json` sha before == after | **True** |
| live `users.json` sha before == after | **True** |
| copy sha before == after (read-only) | **True** |

### Per case

| case | text | outcome |
|---|---|---|
| **A** real relation | *Zephyrion è un linguaggio di programmazione.* | `validated 1`, `nodes_delta 2`; `Zephyrion is_a linguaggio di programmazione` **validated**, edge evidence = the sentence |
| **B** relation + bare mention | *Quantinia è implementato nel linguaggio di programmazione Python.* | `Quantinia is_a …` **validated** with the extracted sentence; `Python is_a Tecnologia` → **rejected (`no_extracted_evidence`)**, empty evidence, **no edge** |
| **C** pure mention, fresh concept | *Il documento cita Kotlin.* | `validated 0`, `nodes_delta 0`, `knowledge_delta 0`; `Kotlin is_a Tecnologia` → **rejected (`no_extracted_evidence`)** |
| **D** real relation (supports) | *Zephyrion supporta la programmazione orientata agli oggetti.* | `Zephyrion supports …` **validated**, edge evidence = the sentence |

Case C is the decisive one: before the fix that single sentence produced a
verified `Kotlin` node whose only support was a sentence AEON wrote itself.

### Census before / after

| | before | after |
|---|---|---|
| KG nodes / edges | 257 / 195 | 261 / 198 |
| candidates (pending/validated/rejected/conflicting) | 251 (6/203/31/11) | 256 (6/206/33/11) |
| edges with `validated:` rule — extracted evidence | 36 | **39** |
| edges with `validated:` rule — synthetic evidence | 153 | **153 (unchanged)** |
| edges without `validated:` rule | 6 | 6 |
| new edges | — | **3** |
| new edges with synthetic evidence | — | **0** |
| new edges without extracted evidence | — | **0** |

The 153 historic synthetic edges are **not** migrated, rewritten, or hidden:
they remain a declared, measured historical fact. The fix prevents new ones.

---

## H — Pre-commit measures A–D (executed, 2026-10-19)

Four measurements were required before committing. All four were executed on
the real runtime; none modified the live canonical.

### A — Validation yield delta (same 648-unit corpus as the RC-6 experiment)

Corpus (unchanged): `core/auth.py` 200 units, `core/cognitive_bootstrap.py`
200, `Ahabbit…pdf` first 40, `UR_CORPUS` 8, `auth.py` repeated 200 = **648**.
Each run boots a **pristine copy** of the canonical with `SAVE_PATH` and
`persistence_safety.SAVE_PATH` re-pointed **before** `import main`, policy
`read_only`. HEAD leg = git worktree detached at `8aac07f3` (clean, no
`GeneratedText`). Same harness binary, `RC7_BACKEND` selects the tree.

`evidence` classification: a new validated candidate is **extracted** when its
evidence string occurs verbatim in one of the document's units, **synthetic**
otherwise. No regex, no heuristics on the node text.

**A1 — on the canonical copy (the real-world case).** The canonical was built
from these very documents, so dedup dominates and the producer submits almost
nothing:

| document | rel. extracted | submitted | duplicated | rejected `no_extracted_evidence` | validated |
|---|---|---|---|---|---|
| auth.py | 3 | HEAD 1 / RC-7 0 | 2 | HEAD 0 / **RC-7 1** | HEAD 1 / RC-7 0 |
| cognitive_bootstrap.py | 0 | 0 | 0 | HEAD 0 / **RC-7 1** | HEAD 1 / RC-7 0 |
| Alfabit (40) | 3 | HEAD 1 / RC-7 0 | 2 | HEAD 0 / **RC-7 1** | HEAD 0 / RC-7 0 |
| UR (8) | 4 | 0 | 4 | 0 | 0 |
| auth.py repeat | 3 | 0 | 3 | 0 | 0 |

Delta: **−2 validated, +3 rejected**, exactly the synthetic nodes the old
producer minted; all genuine relations were already consolidated (dedup).

**A2 — cold KG (pure yield; no dedup).** This is the number that measures
*yield*, since on the canonical copy collisions mask it:

| document | rel. extracted | HEAD validated (extracted / synthetic) | RC-7 validated (extracted / synthetic) | RC-7 `no_extracted_evidence` |
|---|---|---|---|---|
| auth.py | 3 | 4 (**3 / 1**) | 3 (**3 / 0**) | 1 |
| cognitive_bootstrap.py | **0** | 5 (**0 / 5**) | **0** | **9** |
| Alfabit (40) | 3 | 5 (**3 / 2**) | 3 (**3 / 0**) | 3 |
| UR (8) | 4 | 5 (**4 / 1**) | 4 (**4 / 0**) | 1 |
| auth.py repeat | 3 | 0 | 0 | 0 |
| **total** | **13** | **19 (10 / 9)** | **10 (10 / 0)** | **14** |

Readings:

- **validated/extracted on code**: `auth.py` HEAD `4/3 = 133 %` (impossible
  without fabrication) → RC-7 `3/3 = 100 %`; `cognitive_bootstrap.py` HEAD
  `5/0` (**100 % fabricated**) → RC-7 `0/0`, 9 rejections. On the textual
  document (Alfabit) HEAD `5/3 = 167 %` → RC-7 `3/3 = 100 %`.
- After the fix **validated ≤ extracted by construction** (1:1 for every
  document: 3/3, 3/3, 4/4).
- **No genuine knowledge is lost**: all 10 extracted relations validate. What
  disappears is the 9 synthetic ones.

Decision required by the exit criterion ("if A shows validated-on-code near
zero, decide explicitly"): on code the **relation yield is 3 for 200 lines**
and the extractor emits **0** relations for `cognitive_bootstrap.py`. That is a
property of the extractor over source code, **not** of the evidence contract:
the contract does not reject anything that was extracted. Accepted as-is;
opening a dedicated technical-document extractor is a separate epic (P3/P4).

**Baseline reconciliation (37/152 vs 36/153).** Measured on the canonical: the
RC-6 audit regex matched only
`«X» è un elemento relativo alla categoria Y, rilevato dalla pagina sorgente.`
and therefore counted **37 extracted / 152 synthetic**. The `DescriptionGenerator`
has a **second** template
(`«X» è un concetto emergente rilevato nel contenuto analizzato.`); exactly
**one** edge carries it — `validated:3bbe66c13f07`, evidence
`«Ma quanto mi ami» è un concetto emergente rilevato nel contenuto analizzato.
Rilevato in: Ma quanto mi ami?.` With both templates: **36 extracted / 153
synthetic**. `39 = 36 + 3` new edges after the experiment. Baseline is now
unambiguous and the difference is explained, not hidden.

### B — The upload path (`backend/tests/test_rc7_upload_path_contract.py`, 6 tests)

Real `POST /api/v1/files/upload?save_to_disk=false` on an isolated epoch, with
`submit_extracted_knowledge` traced.

- **B1 — the path DOES pass through the canonical producer**: **4 calls**; the
  first submits 3 candidates (`relations 3, concepts 2, entities 2`), the other
  three are the same document re-extracted by the memory/semantic channels and
  deduplicated (`candidates_duplicated: 3`).
- **B2 — evidence hygiene verified**: the 3 consolidated edges carry exactly
  the uploaded sentences
  (`Veltrix è un framework di orchestrazione distribuita.`,
  `Veltrix supporta l'isolamento dei processi.`,
  `Il compilatore di Veltrix è scritto in Rust.`), each found verbatim in the
  uploaded text, each with `rules=["validated:<id>"]`.
- **B3 — no generated prose survives**: no candidate/edge evidence is a
  `GeneratedText`, none matches either template.
- **B4 — SEPARATE WRITER, DECLARED (open gap)**: `concept_learning_engine` is a
  whitelisted KG writer (`_WRITE_ALLOWED_MODULES`) that writes through
  `ingest_node`/`ingest_edge` **without** `submit_extracted_knowledge`; RC-7
  does not constrain it. Measured on this upload: CLE reported
  `kg_nodes: 2 / kg_edges: 1` to its own counters, but the endpoints already
  existed and the edge deduplicated — net contract edges 3, all `file:`.
  Its edges carry **no evidence at all** (the sentence stays in
  `source_sentence`, never forwarded to the edge), never generated prose. This
  is the declared gap: the evidence contract covers
  `submit_extracted_knowledge`, **not** the CLE promotion path.

### C — Pre-existing reds on clean HEAD (worktree at `8aac07f3`)

| test | HEAD (clean) | RC-7 | match |
|---|---|---|---|
| `test_source_continuum.py::test_i_src_7_contradiction_preserves_history` | `assert 2 == 1` (1 failed) | `assert 2 == 1` (1 failed) | **identical** |
| `test_source_assimilation_ultimate_raspberry.py::test_i_ur_7_final_longitudinal_t0_t14` | `TypeError: int() argument must be … not 'list'` (1 failed) | identical | **identical** |

Both are pre-existing and unrelated to RC-7: the same failing line and the same
assertion outcome on clean HEAD and on the change set.

### D — `abstract_reasoning_layer.py:1118` (synthetic analogy evidence)

**Answer: NO — it cannot reach a validated KG by itself.**

Call path (traced): `state_manager` constructs `AbstractReasoningLayer`
(`:614`) → passed to `CognitiveProblemSolver(arl=…)` (`:631`) →
`cps:709` `self.arl.abstract(...)` → `build_abstract_relations` builds
`AbstractRelation(evidence=[f"analogia: {an.describe()}"], …)` →
`ALR.submit_relations` → `acquisition.submit_candidate(...)`
(`abstract_reasoning_layer.py:1182`) → **`pending`**.

Evidence that the write cannot happen:

- the module contains **no** KG writer (`safe_add_node`/`safe_add_edge`/
  `ingest_node`/`ingest_edge` absent — asserted by the test);
- its only persistence is `submit_candidate`, and **no production call site
  validates a pending candidate in bulk**: the validators are
  `file_knowledge_pipeline`, `semantic_learning_layer`, `source_continuum`,
  `file_import_integration`, `web_ingestion`, `kg_edge_densifier` (each on the
  ids it just submitted) plus two explicit operator routes
  (`api/routes/ontology.py`, `api/routes/knowledge.py:805`). None sweeps ARL
  candidates.
- measured: `submit_relations` → `submitted 1`, **KG nodes/edges unchanged**,
  candidate state **`pending`**, evidence still marked synthetic
  (`relazione astratta: …` / `analogia: …`).

Residual risk (declared): an **explicit operator action** could validate such a
candidate, and it would then consolidate synthetic evidence. That is a
human-in-the-loop route, not an automatic one; it stays open.

---

## G — Open items and verdict

Deliberately **not** done here:

- no migration/backfill of the 153 historic synthetic edges; no re-ingestion;
- no retirement of the 225 nodes carrying only an admission stamp;
- no deletion of `DescriptionGenerator` (presentation-only utility);
- no change to `validation_pipeline.py` / `knowledge_acquisition_engine.py` /
  `candidate_knowledge.py` (protected);
- **P3** reject code-identifier/fragment labels, **P4** predicate resolution
  before the `is_a` fallback, **P5** the 16 validated-without-edge + 2 orphan
  edges, **P6** governed historic recovery in a separate epoch, **P7** the
  `EvolutionaryMemory` end-to-end regression — all still open;
- residual synthetic evidence outside P1: `core/abstract_reasoning_layer.py:1118`
  (`evidence=[f"analogia: {an.describe()}"]`).

Honest limitation: this closes the **producer**. It does not make the 189
"consolidated relations" in the canonical into verified knowledge — 153 of them
were produced under the old contract and stay exactly as they are until a
governed migration is authorised.

```
VERDICT: DONE (P1 producer evidence contract; measures A–D executed)
```

- New acceptance suites: **13/13** (`test_rc7_no_synthetic_evidence.py`) +
  **6/6** (`test_rc7_upload_path_contract.py`), stable over 3 consecutive runs.
- Two canaries: RED, file restored byte-identically.
- Producer surface + R12 + experimental: **all green**, except the two
  documented pre-existing failures (`test_i_src_7`, `test_i_ur_7`) — proven
  identical on clean HEAD (`8aac07f3`).
- One dependent fixture corrected (premise was defect-dependent), no assertion
  weakened.
- Isolated experiment: **3 new edges, 0 synthetic, 0 without extracted
  evidence**; live canonical and `users.json` byte-identical.
- **Scope of the contract, stated explicitly**: it covers
  `submit_extracted_knowledge()` (source-continuum, file-upload semantic
  channel, `process_file_into_knowledge`, `knowledge/learn`, web ingestion).
  It does **not** cover the `concept_learning_engine` promotion path, which
  writes the KG through the whitelisted KAE/GI writers (edges with no evidence,
  never generated prose) — declared open gap, gate B4.
- **Still open, unchanged**: the 153 historic synthetic edges, the 225 nodes
  with only an admission stamp, `core/abstract_reasoning_layer.py:1118`
  (synthetic analogy evidence that stays `pending` and cannot reach the KG by
  itself), P3/P4/P5/P6/P7.
- Commit: split in two (code+tests, then governance/report), awaiting explicit
  GO; Option B (canonical mutation) remains separately unauthorised.

# RC-8 / FASE F — BEHAVIOURAL CORRECTNESS OF THE ANSWER PATH

**Date:** 2026-10-19 · **HEAD:** `3443ce9c` · **Scope:** the chatbot's *behaviour*,
not the stored numbers.

FASE A–E closed the **data** side (one evidence census, positive verification
against the retained text, predicate resolution, admission ≠ acquisition,
linkage/duplicate outcomes). FASE F asks the next question, the one the user
posed: **when the chatbot answers, does its answer distinguish what it knows from
what it merely registered?**

That question was never asked before, because `/ask` had been audited for
*provenance* (P1) and for *determinism* (R12), not for **epistemic honesty in the
sentence it prints**.

---

## 1. Verdicts

| # | case | before | after |
|---|---|---|---|
| i | a **generated** relation (< 200 chars, template evidence) → omitted or asserted? | **asserted plainly** | **declared unverified** |
| ii | an **absent-evidence** relation → asserted? | **asserted plainly** | **declared unverified** |
| iii | a **rule-less** relation → asserted? | **asserted plainly** | **declared unverified** |
| iv | a **really-extracted** relation → asserted plainly? | yes | **yes (unchanged)** |
| v | an **unverified/conflicting** concept → declared? | partially (`Ipotesi`) | **declared, same form** |
| vi | a concept **with no registered provenance** → provenance claimed? | no | **no (unchanged)** |
| vii | determinism of the answer / of the declaration | n/a | **1 digest over 6 seeds** |
| **F-FINDING-1** | a query token that is a **near miss** of a known label → the neighbour's facts are asserted **as if the asked term had been found** | **silent substitution** | **disclosure clause, or nothing when the query names the topic** |

`/ask` **did not** distinguish generated from extracted edges before FASE F.
Verdict for case (iii): **RED → GREEN**.

---

## 2. Method

- **One process per module**, `AEON_PERSISTENCE_POLICY=read_only`,
  `-p no:randomly`, `backend/.venv/bin/python3`.
- **GATE1** on every run: `backend/state.json` `b32c9a2ded1df85b…` and
  `backend/data/users.json` `2235e1e970f11f3a…` byte-identical before/after.
- Experiments boot an **isolated copy**: `core.persistence.SAVE_PATH` **and**
  `core.persistence_safety.SAVE_PATH` re-pointed **before** `import main`, with
  `AEON_DATA_DIR` separate and `AEON_MAINTENANCE_MODE=1`.
  (`AEON_DATA_DIR` alone is not enough — `main.py` imports `SAVE_PATH` by value
  and resolves it at runtime.)
- **A/B without `stash`/`checkout`**: save file → `git show HEAD:path > path` →
  run → restore from the saved copy → verify sha.
- **No `tail -1`**: `grep -E "passed|failed|error" | grep -v Deprecation | tail -1`.

---

## 3. F-0 — characterisation (before any change)

| step | finding |
|---|---|
| the sole typed-relation renderer on the answer path | `cognitive_router._graph_concept_answer` (`:3296`) — "Inoltre X è in relazione con Y" |
| the class of the edge | **not available** to it: `SelfMemoryView.get()` built the relation dicts without any evidence information (`semantic_memory.py:216-228`) |
| the effect | generated edges (153/195 on the canonical) were rendered with the same sentence as extracted edges |
| the alternative surfaces | swept (§6) |

So the knowledge was **all there** — the answer just could not say *what kind* of
knowledge it was.

---

## 4. F-1 — behavioural battery (i)–(viii)

`backend/tests/test_rc8_f_answer_path_battery.py` (untracked, new) — end-to-end
through `TestClient(main.app)` on the isolated epoch, **10 passed**.

B1–B8 + GATE1 + B8b:

- **B1** a generated relation is **declared**, never asserted;
- **B2** an extracted relation **is** asserted plainly (the fix must not make
  the chatbot useless);
- **B3** the two clauses never mix a relation (no relation appears both
  asserted and declared);
- **B4** a **real acquisition** via `/api/v1/source-continuum` adds an edge that
  is then **asserted plainly** (extraction is still useful);
- **B5** the answer is measured around the answering calls only
  (`B5_before`/`B5_after`) so the runtime's own ticks do not pollute the delta;
- **B6** no provenance is claimed for a node with no registered source;
- **B7** conflict states stay declared;
- **B8** near-miss behaviour is **state-dependent** (see §5), so the battery
  pins only the invariant;
- **B8b** the **disclosure** is exercised deterministically on the restored
  view: `router._graph_concept_answer("FbatteryExtracted", "cos'è
  FbatteryZzNonEsiste?")` → `DISCLOSURE` + `«FbatteryExtracted»`; a query that
  *does* name the topic → **no** clause; both still `PLAIN`;
- **GATE1** canonical + users byte-identical.

The number reconciles end-to-end: a booted runtime restores **255 nodes / 194
edges** (the noise filter drops `AEON_JWT_SECRET` + `AEON_ENV`) versus
**257 / 195** read from the canonical JSON; B4 then adds real knowledge
(→ `261 / 197`). **Both numbers are reported**, not substituted.

---

## 5. F-2 — the fix: one classifier, the class travels, the composer declares

### 5.1 Design

There is still **exactly one** classifier. `core/evidence_census.py` publishes
`classify_edge` / `edge_evidence_class` and the `UNCLASSIFIED` sentinel, and
`census()` calls `classify_edge` for the edge loop — so the census and the answer
path cannot disagree by construction.

The class then **travels with the relation**:

| layer | change |
|---|---|
| `core/evidence_census.py` | public `classify_edge`, `edge_evidence_class`, `EXTRACTED`, `UNCLASSIFIED`; `census()` consumes `classify_edge` |
| `core/semantic_memory.py` | `SelfMemoryView.get()` enriches every relation dict with `evidence_class` (read from the census callable, no local rule) |
| `core/cognitive_router.py` | `_graph_concept_answer` splits `backed` / `unbacked` and prints **one declaration clause** for the unbacked set |
| `api/routes/knowledge.py` | the inline `incoming` list carries `evidence_class` + `evidence_rule` (data route, no assertion) |
| `core/domain_knowledge.py` | `domain_report` marks each unbacked neighbour with `RELATION_UNBACKED_NOTE` |

The declaration clause (Italian, user-facing):

> *Sono inoltre registrate, ma senza una frase estratta a supporto e quindi non
> verificate, relazioni con …*

**Failure direction is always "claim less".** If the census cannot be imported,
`_extracted` is `None`, nothing matches, and **every** relation is declared.

### 5.2 Why not omission

The user delegated this choice. The decision is **declaration, not omission**:

- omission would make the chatbot *less useful* (the relation is real
  information that it did register — F-2 explicitly forbids weakening the
  language into uselessness);
- omission hides the distinction instead of surfacing it;
- the declaration is a **one-line change** to reverse if that is ever wanted, and
  it is flagged here and in the tests as such.

### 5.3 F-FINDING-1 — the silent substitution (new finding)

**Measured, A/B-proven pre-existing, fix in scope.**

The semantic resolver maps an **invented token** to its nearest *present* node,
and `_graph_concept_answer` then asserted that neighbour's facts — including its
relations — with **no indication that the asked term was not found**.

Measured, end-to-end state-dependence (this is why the battery pins only the
invariant):

| condition | resolution |
|---|---|
| `FbatteryGenerated` **absent** from the graph | `FbatteryGenerated` → nearest neighbour `FbatteryExtracted` |
| `FbatteryGenerated` **present** | → itself |

So the resolution is a property of the *restored state*, not of the string.

The fix is an **additive disclosure clause** in `_graph_concept_answer`
(non-protected), fired **only when `query` is non-empty AND the topic's content
tokens are not all present in the query's tokens**. The test is **token-based,
never substring**: `python` inside `pythonista` is **not** a naming.
`query=""` internal calls stay **byte-identical**.

> *Nessuna corrispondenza esatta nel grafo per i termini della domanda: riporto
> il concetto più vicino, «{topic}».*

Observed end-to-end on the isolated copy: `cos'è Pythonn?` → disclosure +
`«Python»`; `cos'è Razzberry?` → disclosure + `«Ultimate Raspberry»`; exactly
named concepts → `domain_knowledge` with no clause.

No threshold was touched. Far tokens (`ZzqxwvPlugh`, `Quarnexion`) still produce
the honest `no_knowledge` abstention.

---

## 6. Alternative-surface sweep (anti-self-deception)

Before closing, every other path that could *assert* an edge was enumerated:

| # | surface | finding | action |
|---|---|---|---|
| **S1** | `GET /knowledge/concepts/{name}/relations` | carries `evidence_class` + `evidence_rule`; does **not** compose a sentence | OK (data route) |
| **S2** | `domain_report` / `DOMAIN_COMPOSITION` | listed connected labels with **no** class — and **is** reachable as an answer | **fixed** (`domain_knowledge.py`, not protected) |
| **S3** | `response_composer` | uses `related_concepts` for **activation only**, never prints a relation | OK |
| **S4** | `argumentative_text_generator:119` | reads `view.definition or view.label` only — **static token scan**: no `.relations`, no `related_concepts`, no `get_edges` | OK |
| **S5** | `knowledge_composer.compose_course` (`:346`) | a `CREATION_QUERY` **course** path, not a knowledge answer | **declared, not fixed** |

S2's fix is `RELATION_UNBACKED_NOTE = "collegamento senza una frase estratta a
supporto"`, applied per-label in `_fill_profile`/`domain_report`. Verified: for
`Ipotesi` (neighbour `Persone`, unbacked) the marker is present; for `Python`
(all neighbours extracted) it is **absent**.

The stale `probe_f1_surfaces.py` S2 assertion (which pinned the *old* contract)
has been realigned to the new one and now reports **S1–S5 all OK**.

---

## 7. Canaries — every gate can go red, every file restored byte-identical

| # | protection removed | result | restore |
|---|---|---|---|
| C-R1 | router relation split neutralized (`if True` → always backed) | declaration **4 failed**; battery **10 errors** | `cognitive_router.py` `4df458b3…` **identical** |
| C-R2 | router disclosure block removed (`if False`) | declaration **2 failed**; battery **10 errors** | `4df458b3…` **identical** |
| C-SM | `semantic_memory` edge class neutralized → `UNCLASSIFIED` | declaration **3 failed**; battery **10 errors** (domain_report unaffected — it reads the census directly) | `semantic_memory.py` `768957a0…` **identical** |
| C-DK-A | `domain_report` treats every neighbour as backed | domain_report **2 failed** | `domain_knowledge.py` `8b019667…` **identical** |
| C-DK-B | `RELATION_UNBACKED_NOTE` removed from the report line | domain_report **2 failed** | `8b019667…` **identical** |
| C-G1 | `test_evidence_census_surfaces` token guard (decisive C-D earlier) | **red** | **identical** |

All restore shas re-verified on disk after the canary campaign — the six touched
files hash exactly to their declared values.

The G1 guard is **token-based** (`tokenize`, NAME/OP only) so a **comment**
mentioning the classifier cannot satisfy the positive anchor, and a docstring
quoting a forbidden needle cannot trip it.

---

## 8. Determinism

`probe_f2_determinism.py` — 6 subprocesses × 6 `PYTHONHASHSEED`
(0/1/42/7/123/987654) → **one digest**

```
7edc657893daf4196ef60dd7f869a131c34f6cee6e24dfd711bc38d96f310bce
```

Projection included `Python` plain with `(fonti: file:Ultimate Computing field
manual - 2026.pdf)`, `cos'è Pythonn?` → disclosure + `«Python»`, `cos'è Razzberry?`
→ disclosure + `«Ultimate Raspberry»`, `Ipotesi` → caution clause. GATE1 held.

---

## 9. Regression

Surface re-run green (one process per module, read-only): `test_domain_knowledge`
15 · `test_knowledge_object_gate` 6 · `test_evidence_census` 36 ·
`test_evidence_census_surfaces` 18 · `test_rc8_linkage_and_duplicates` 33 ·
`test_rc8_producer_reconciliation` 21 · `test_knowledge_api` 11 ·
`test_graph_response_engine` 3 · `test_rc8_f_answer_evidence_declaration` 13 ·
`test_rc8_f_domain_report_declaration` 7 · `test_rc8_f_answer_path_battery` 10 ·
`test_knowledge_query_service` 15 · `test_knowledge_intent_classifier` 38 ·
`test_fase2_knowledge_routing_extended` 19 · `test_p1_5_knowledge_routing` 9 ·
`test_diagnosis_fixes` 3 · `test_multi_source_pipeline_contract` 14 ·
`test_p1_provenance_contract` 6 · `test_alfabit_knowledge_cycle` 2 ·
`test_knowledge_memory_projection` 20 · `test_bare_concept_resolution` 28 ·
`test_h1_documented_provenance` 19 · `test_what_i_learned_metric_semantics` 14 ·
`test_cosa_ho_appreso_label_semantics` 16 · `test_cosa_ho_appreso_semantics` 24 ·
`test_cosa_ho_appreso_axis_units` 17 · `test_rc8_source_verification` 18 ·
`test_rc8_predicate_resolution` 42 · `test_conflict_verdict_coherence` 19 ·
`test_aeon_acqu_closed` 6 · `test_cosa_ho_appreso_semantic_closure` 22.

**One regression found and fixed by F-2 itself**:
`test_diagnosis_fixes::test_graph_concept_answer_drops_definition_subsumed_facts`
failed because its `_FakeView` has no `documents` attribute. Fixed with
`getattr(view, "documents", None)`; **3 passed**, and 3/3 on HEAD too.

### New pre-existing failures measured and A/B-proven this session

Eight red nodes were observed in the affected modules; all eight reproduce
**identically** with the F-2 files reverted to HEAD (`git show HEAD:` leg), so
they are **not** caused by FASE F:

| module | failures | family |
|---|---|---|
| `test_response_identity_provenance` | `test_id_10_policy_links_to_event_id`, `test_id_13_persistence_preserves_identity` | read-only policy (persistence refused) |
| `test_end_to_end_provenance` | `test_prov_08`, `test_prov_11`, `test_prov_12`, `test_prov_15` | idem |
| `test_m7_ask_e2e` | `test_ask_persists_after_response` | idem |
| `test_definition_proof` | `test_GD_epoch_survives_disk_and_fresh_restart` | idem |

A/B: HEAD leg and current leg produce **byte-identical failure sets**
(`current-only = 0`). They are classified **ENVIRONMENTAL** and registered.

Also pre-existing, unchanged: `test_i_src_7`, `test_i_ur_7`,
`test_fase518_release_candidate` (`unknown_paths=1`, pre-existing
`attr_assignment` on the sentence `"conteggio n.verified == False"` in
`api/routes/knowledge.py`),
`test_m8_artifact_isolation::test_e_subprocess_isolation_gate` (green with
`PYTHONPATH=/Users/g_dl/AEON:/Users/g_dl/AEON/backend`).

Ambient: the live dev uvicorn ticks `backend/data/acos_state.json` every 60 s →
intermittent `[EXTERNAL_WRITER]` teardown errors, never causal, green on re-run.

---

## 10. Integrity

- **GATE1**: `backend/state.json`
  `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
  (6,469,977 B, mtime 1790804770) and `backend/data/users.json`
  `2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260` (410 B,
  mtime 1791314300) **byte-identical** (hash **and** mtime) before/after every
  run, canary and A/B leg.
- **Protected baseline**: 45 entries, `protected_files_modified = []`,
  `unsafe_paths = 0`, `unknown_paths = 1` (**pre-existing**, not this work).
  None of the five production files touched is protected → **no
  re-certification**.
- **`quality_matrix.json`**: kept round-trip byte-stable
  (`json.dumps(d, indent=2, ensure_ascii=False) + "\n"`).
- **Nothing staged, nothing committed, nothing pushed.**

---

## 11. What was NOT done (explicit)

- **No data migration.** The 153 synthetic edges, the 225 `signal` nodes, the 20
  CLE-without-evidence nodes, the 2 passive-frame `is_a` edges, the 2 orphan
  edges, the 16 validated-without-edge candidates and the 51 duplicates **remain
  in the canonical**. Any mutation is a governed epic with GO (FASE G is
  **prepare-only**).
- **Historical cleanup not authorised.**
- **`Option B`** (re-queue 11 `conflicting` → `pending`) **not authorised**.
- **No threshold, no ranking, no selection, no INV-01…INV-11, no protected file,
  no frontend layout/page touched.**
- **No assertion weakened, skipped or deleted.** Fixtures changed where the
  premise had changed (RC-7 contract), with **stronger** assertions.
- **`concept_learning_engine` cannot yet be routed through
  `submit_extracted_knowledge()`** without addressing `_WRITE_ALLOWED_MODULES`
  (gap D5, declared open).
- **R12's answer path is not the default `/ask`** (gated
  `AEON_ANSWER_INTELLIGENCE`, default OFF) — out of scope.
- The census cluster `synthetic-evidence-in-validated-knowledge` stays
  **PARTIAL**: the census classifies by **evidence content**, not by rule.
- The `pythonista ⊃ python` style guard is **token-based only**; no stemming, no
  fuzzy matching was introduced anywhere.

---

**STATUS: DONE** — FASE F closed. Fixes applied, gates can go red, restores
byte-identical, determinism single-digest, GATE1 held, protected baseline
untouched. Commit **not** executed (not authorised).

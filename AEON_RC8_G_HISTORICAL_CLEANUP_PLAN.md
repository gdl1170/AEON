# RC-8 / FASE G — HISTORICAL CLEANUP PLAN (**PREPARE-ONLY**)

**Date:** 2026-10-19 · **HEAD:** `3443ce9c` · **Status:** PREPARED, **NOT APPLIED**

This document is a *plan*. **Nothing in the canonical was mutated.** It exists so
that the cleanup epic — when the user authorises it — is mechanical, verifiable
and reversible, instead of an unplanned edit of 6.4 MB of accumulated state.

> **Authorisation status: NOT GRANTED.** FASE G stays *prepare-only*. Applying any
> population below requires an explicit GO, and each option carries its own
> pre-registered exit criterion and rollback.

---

## 1. Principle

The cleanup must **not fabricate knowledge and must not erase knowledge**.

- Copying an admission stamp into `sources` would **fabricate evidence** →
  forbidden (RC-8 / FASE D and the H1 measure).
- Deleting a node or an edge because its evidence is synthetic would **erase
  knowledge that was really extracted** (the *statement* is often real; only the
  *support* is synthetic) → not a cleanup, a loss.
- Therefore every disposition below is either **a declaration** (make the kind
  explicit in the data, no semantic change) or a **re-derivation** (produce the
  missing evidence through the sanctioned KAE path), or it is explicitly
  **rejected**.

Consistency with the standing invariants: no threshold, no ranking, no selection,
no `INV-01…INV-11` change, no protected file, no new KG writer, `ask.py` and
`core/answer/*` untouched.

---

## 2. The frozen manifest (read-only, re-runnable)

Tool: `backend/tests/probe_rc8_g_cleanup_manifest.py` (not collected by pytest,
no side effect, **reuses the single census classifier** — no second
implementation). It reads `backend/state.json` as JSON and never boots `main`.

```bash
cd backend && AEON_PERSISTENCE_POLICY=read_only \
  .venv/bin/python3 tests/probe_rc8_g_cleanup_manifest.py
```

**Deterministic**: two consecutive runs produce the same manifest digest.

```
source_sha256        : b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e
MANIFEST_SHA256      : bae80ee6df42ebe0bdb1f894e2e9d519b8d283aa7d3307a663995c55a89a3578
```

A future epic **must** re-run this probe and refuse to act unless
`source_sha256` and `MANIFEST_SHA256` match (or unless a new manifest is
consciously pre-registered).

### 2.1 The populations, with their axis stated

Each number belongs to **one** axis. They are not interchangeable.

| # | population | count | axis |
|---|---|---|---|
| P1 | KG nodes | 257 | graph |
| P1a | — nodes with **own recorded provenance** | 12 (= 9 acquired + 3 consolidated) | evidence |
| P1b | — nodes with **no recorded evidence** (`signal`) | 245 | evidence |
| P1c | — nodes admitted by `file:` | 228 | admission |
| P1d | — nodes admitted by `concept_learning_engine` | 29 | admission |
| P2 | KG edges | 195 | graph |
| P2a | — **extracted** (a real sentence supports them) | 36 | evidence |
| P2b | — **generated** (only `DescriptionGenerator` prose supports them) | **153** | evidence |
| P2c | — **no `validated:<id>` rule at all** | 6 | provenance |
| P3 | candidates | 251 | candidate store |
| P3a | — `conflicting` | 11 | lifecycle |
| P3b | — `pending` | 6 | lifecycle |
| P3c | — `rejected` | 31 | lifecycle |
| P3d | — `validated` | 203 | lifecycle |
| P3e | — with `source_hits > 1` ("duplicates") | 51 | metadata |
| P4 | validated candidates **without** a consolidated edge | 16 | linkage |
| P5 | edge rules naming a **no-longer-validated** candidate | 2 | linkage |
| P6 | distinct `validated:<id>` rule ids | 189 | linkage |

Independent cross-axis reconciliation (why the numbers are what they are, and
what they are **not**):

- `P1c + P1d = 257 = P1` (admission partitions the graph).
- `P1a + P1b = 257 = P1` (recorded evidence partitions the graph) — and
  `P1a = 12 = 9 + 3`.
- `P3a + P3b + P3c + P3d = 251 = P3` (lifecycle partitions the store).
- `P4 + P6's validated subset = 203` — see §2.2.
- `P2a + P2b + P2c = 195 = P2`.
- **Not** an invariant: `P1a = P3d`, `P2a = P3d`, `P3d = P6`. They are different
  axes; the census publishes them separately on purpose.

Exact identifiers (bounded: big sets are summarised by a digest):

```
generated_edge_count   : 153
generated_edge_ids_sha256 : 6ced0b7f54be22f23fb8d61b1dd9bdd1f7b00103b874817e31762ff3941c3643
no_rule_edge_ids       : 2645d5cd, 3d1b042a, 605a8c35, 6ecf18f8, a2d54f7e, d4720d90
absent_edge_ids        : (none)
orphan_rule_candidate_ids : 3bbe66c13f07, d7e39afe5ee8   (state: pending)
validated_without_edge ids (16) :
  1d8164569de5 24928bef6951 5381210fb1a7 63cdc585c654 68cdf4c3a4e0 77950c985e24
  7cde59a3e32b 7eaf1c80b79d a80015c652cb aa718e110072 ae22bf245fb9 af01cf299331
  bd1f8e688181 dbfebedb45f1 df63f1be9fa0 fae288c26c6b
validated_without_edge by evidence class : extracted 2, generated 14
validated_without_edge by reason         : subject_not_in_graph 16
duplicates : total 51 = repeated_same_source 51 + corroborated_multiple_sources 0
             max_source_hits 18; by state {validated 43, rejected 5, conflicting 3}
```

**Admission origins behind the 245 nodes with no recorded evidence** (the
actionable list for O2 — `16` origins summing to `245`):

| nodes | origin | reso? |
|---|---|---|
| 151 | `file:Alfabit. Litaliano digitale dagli SMS allIA (Giuseppe Antonelli) .pdf` | re-ingestible |
| 20 | `concept_learning_engine` | **no source document** |
| 16 | `file:cognitive_bootstrap.py` | re-ingestible |
| 12 | `file:auth.py` | re-ingestible |
| 12 | `file:cognitive_continuity.py` | re-ingestible |
| 9 | `file:cognitive_adaptation.py` | re-ingestible |
| 6 | `file:behavioral_adaptation.py` | re-ingestible |
| 4 | `file:abstract_reasoning_layer.py` | re-ingestible |
| 4 | `file:acef_engine.py` | re-ingestible |
| 3 | `file:argumentative_text_generator.py` | re-ingestible |
| 2 | `file:Ultimate Computing field manual - 2026.pdf` | re-ingestible |
| 2 | `file:air.py` | re-ingestible |
| 1 | `file:aeon_compat.py` | re-ingestible |
| 1 | `file:candidate_knowledge.py` | re-ingestible |
| 1 | `file:cognitive_algebra_engine.py` | re-ingestible |
| 1 | `file:cognitive_capability.py` | re-ingestible |

So O2-recover has a **bounded** scope: **15 `file:` origins (225 nodes)** —
1 book PDF + 13 Python modules + 1 field manual — plus the **20**
`concept_learning_engine` nodes that have **no document at all** and therefore
**cannot** be evidence-backed without a new source.

### 2.2 Linkage, explained

A validated **declaration** becomes a graph **relation** only when both endpoint
nodes exist. For the 16 without an edge the missing endpoint is the **subject**
(`subject_not_in_graph` 16; `object_not_in_graph` 0;
`endpoints_present_edge_not_materialised` 0). `subject_in_graph_total 200`,
`object_in_graph_total 224`.

For the 2 orphan rules: the candidate was re-validated on 2026-09-11 under the
current validation pipeline, fell **below** threshold, and is now `pending`;
the edge it had produced survives. The edge is not "wrong", it is **stale
relative to its own candidate**.

### 2.3 The recorded, NOT re-derived, reading

The `generated`/`extracted` classification is by **evidence content** — a
`DescriptionGenerator` template, imported from the producer — never by a rule id.
An edge whose *rule* is legitimate but whose evidence is synthetic is still
`generated`. This is deliberate: the question the census answers is "what
supports this claim", not "which code path wrote it".

---

## 3. Backup and rollback — **proven**, on a copy

Drill: `/private/var/.../opencode/rc8/g_drill.sh` — result **PASS**:

```
1) BACKUP VERIFIED   : b32c9a2ded1df85b…   (copy == live, byte for byte)
3) SIMULATED CLEANUP : edges 195 -> 42     (removed the 153 generated edges)
   working copy CHANGED : fc1426332bcde0be…
4) ROLLBACK VERIFIED : b32c9a2ded1df85b…   (byte-identical to the pre-image)
5) LIVE UNTOUCHED    : b32c9a2ded1df85b…   (canonical never written)
6) MANIFEST CHECK    : OK (backup verified against MANIFEST.sha256)
```

So the transaction primitive the epic will use is **proven**:

1. stop the stack and prove it is **REAL-DEAD** (`pgrep`, not `lsof` alone);
2. freeze the blob and confirm stability over several samples;
3. `cp state.json <quarantine>/state.json.pre` + `shasum -a 256 … > MANIFEST.sha256`,
   verify against the live hash;
4. mutate a **working copy**, then write the canonical **atomically**
   (`tmp` + `os.replace`), never in place;
5. verify by re-running the manifest probe (new digest, pre-registered);
6. **if anything is off, restore the pre-image and verify byte-identity.**

---

## 4. Disposition options — decisions requested

Each option names exactly what it changes, its cost, its risk, and its gate.
**None is applied.**

### O1 — P2b: the 153 generated edges

| sub-option | what | risk | reversible |
|---|---|---|---|
| **O1-declare** *(recommended)* | stamp `metadata.evidence_class = "generated"` + `metadata.classifier_rule` on each of the 153 edges. The answer layer already declares them (FASE F); this makes the classification **durable in the data** instead of re-derived at read time. **No edge is removed, no claim changes.** | minimal — pure annotation | yes (drop the metadata) |
| **O1-retire** | move the 153 edges out of `knowledge_graph.edges` into a sidecar `retired_edges.json`. | **high**: the relations disappear from `/ask` and from `what-i-learned`; the chatbot gets *less* useful. Contradicts F-2. | yes, but the epic must ship the sidecar reader |
| **O1-recover** | re-ingest the 15 source documents through the sanctioned KAE path so that real sentences produce **extracted** edges; where a real edge covers the same relation, retire the synthetic one. | medium: depends on the extractor; some relations will not be re-derived and must be **kept as declared**, never deleted. | yes |

**Pre-registered exit criterion (O1-declare):** after the write, the manifest
shows `generated 153` unchanged, every one of the 153 carries
`metadata.evidence_class == "generated"`, `extracted` unchanged at 36, and the
`/ask` battery (FASE F, 10) is still green with **the same** declaration
clauses. Rollback = restore the pre-image.

### O2 — P1b: the 245 nodes with no recorded evidence

| sub-option | what | risk |
|---|---|---|
| **O2-recover** *(only legitimate form)* | re-ingest the **15 `file:` origins** behind the 225 nodes (1 book PDF «Alfabit…» 151 nodes, 13 `core/*.py` 72 nodes, 1 field manual PDF 2 nodes) through `/api/v1/source-continuum/register` + `/process` (KAE, INV-11). Nodes whose provenance is genuinely re-established gain `sources`/`access_count`; the rest stay `signal`, honestly. The other 20 (`concept_learning_engine`) have no source document at all. | medium: adds new candidates/nodes; needs dedup review; **must not** backfill the admission stamp. |
| **O2-backfill** | copy `GraphNode.source` into `sources`. | **FORBIDDEN** — fabricates evidence. Listed only to be rejected. |
| **O2-leave** | do nothing; the report already declares the population. | none — and it is a legitimate outcome. |

**Pre-registered exit criterion (O2-recover):** the number of `signal` nodes
**decreases by exactly the number of nodes the KAE re-ingest actually
evidence-backs**, measured before/after with the same probe; every new `sources`
entry traces to a real document; the four identities of FASE D still hold.

### O3 — P3a: the 11 stale `conflicting` (pre-R6/R7)

Already **declared** at read time (conflict-verdict coherence, Option A: the
flase sentence is gone, the state is not rewritten). The remaining option:

| sub-option | what | risk |
|---|---|---|
| **O3-requeue** ("Option B") | re-queue the 11 → `pending` with a stamp of the original record; partition becomes `{validated 203, pending 17, rejected 31, conflicting 0}`. | medium: **mutates the canonical**; changes the lifecycle axis; needs recert. |

**Pre-registered exit criterion (O3-requeue):** partition `203+17+31+0 = 251`;
each re-queued candidate retains its original contradiction record **plus** a
`requeued_from: conflicting` stamp and a reason; `/ask` for the affected
subjects no longer depends on the read-time override (because the state is now
truthful); the 19 conflict-verdict tests stay green **without** the override
being the thing that saves them (proved by a canary that disables the override).

### O4 — P3e: the 51 duplicates

**No data change proposed.** A duplicate is a *re-observation*; the distinction
(`repeated_same_source` 51 vs `corroborated_multiple_sources` 0) is already
published. Nothing to clean.

### O5 — P4: the 16 validated candidates without an edge

The reason is a **missing subject node** (`subject_not_in_graph` 16). The only
legitimate remedy is to **acquire the missing subject** through the KAE; there is
no in-place fix. **No option applied without that acquisition happening first.**

### O6 — P5: the 2 orphan rules

The candidate is genuinely `pending` (re-validation dropped it below threshold).
Either (a) the candidate is re-validated (making the edge live again), or (b) the
edge follows the candidate and is retired — **with the declaration that it is a
stale edge, never silently**.

### O7 — P2c: the 6 `no_rule` edges

They were not produced by the consolidation path at all (they carry no
`validated:<id>`). Deciding their status requires knowing their writer — which is
exactly **gap D5** (`concept_learning_engine` writes the KG outside
`submit_extracted_knowledge()`). **Blocked on D5**; no option proposed here.

---

## 5. Prerequisites for the execution epic (all mandatory)

1. **Explicit GO** per option (they are independent; approving one does not
   approve another).
2. Stack **REAL-DEAD** and proven (`pgrep` empty, ports free), blob frozen and
   stable over ≥3 samples.
3. Pre-image backup in quarantine + `MANIFEST.sha256`, verified against the live
   hash (§3).
4. `MANIFEST_SHA256` re-verified against this document before acting.
5. **Atomic** write of the mutated blob.
6. Post-write verification: manifest re-run, `/ask` battery, the 4 FASE D
   identities, and the **full per-module regression** (FASE H method).
7. **Re-certification** of the canonical (new blob ⇒ M8 `CERTIFIED_STATE` +
   `.audit_p0_hashes.json` `_p0_state` + marker; superseded value retained).
8. Rollback rehearsed **before** the write (drill §3 proves the primitive).

---

## 6. What this phase did **NOT** do

- It did **not** modify the canonical (byte-identical: `b32c9a2d…`).
- It did **not** backfill, retire, re-queue or migrate **anything**.
- It did **not** add a KG writer, change a threshold, touch a protected file, or
  touch frontend layout/pages.
- It did **not** authorise itself: every option in §4 is a *request*.

---

**STATUS: PARTIAL** — FASE G is **prepared**, not applied (the plan, the frozen
manifest, the proven rollback primitive and the pre-registered exit criteria are
DONE; the migrations are blocked on user GO).

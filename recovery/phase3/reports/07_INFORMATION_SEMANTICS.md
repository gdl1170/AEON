# PHASE 3 — STEP 7: INFORMATION / COGNITIVE OBJECT SEMANTICS

Date: 2026-08-14

## Objective
Establish the SOURCE → INFORMATION → PROCESSING vs KNOWLEDGE distinction. Map existing representations before introducing any canonical CognitiveObject.

## Canonical semantic ladder (already present in code)
`core/cognitive/typing.py` declares the canonical stage ladder:
```
OBSERVATION (raw source, "Not knowledge")
  → PATTERN (semantic learning; only KAE may promote)
  → CANDIDATE_KNOWLEDGE (pending/conflicting)
  → VALIDATED_KNOWLEDGE (verified, eligible for KG)
  → KNOWLEDGE (consolidated KG node — the only permanent knowledge form)
```
plus non-promotable: RETRIEVAL_CONTEXT, REASONING_TRACE, RESPONSE, CACHE, EPISODIC_MEMORY, LEARNING_SIGNAL.
`PROMOTION_ORDER` / `PROMOTION_AUTHORIZED_PRODUCERS` enforce one-stage-at-a-time, KAE-only promotion.

## Representation map (SOURCES → KNOWLEDGE)
| Representation | File | Stage | Persisted | Relation |
|---|---|---|---|---|
| Observation | models/state.py:428 | SOURCE | no | raw external event (reality_alignment.py:34) |
| ExtractionResult | knowledge_extraction.py:645 | INFORMATION | no (transient) | extraction output → feeds candidates |
| FileInfo / ScanResult | file_parser.py:42 / web_scanner.py:44 | SOURCE | yes (file_parser) | raw parsed doc / scan |
| DocumentProvenance | document_provenance.py:31 | SOURCE tracking | yes (key:240) | document↔concept, state candidate→validated |
| ExperienceObject | experience_object.py:82 | INFORMATION/episodic | no (transient) | wraps raw_input + epistemic metadata |
| CandidateKnowledge | candidate_knowledge.py:79 | CANDIDATE | yes (key:234) | SPO triple, pending→validated/rejected |
| KnowledgeObject | knowledge_object.py:17 | KNOWLEDGE (mirror) | yes (key:238) | title/domain aggregate, gated on KG verified |
| KnowledgeItem | evolutionary_memory.py:103 | MEMORY | yes (lossy) | episodic/working memory |
| KnowledgeFact/Provenance | knowledge_facts.py | KNOWLEDGE-attached | via KG | fact/provenance on GraphNode |
| ContradictionObject | contradiction_object.py:38 | post-KNOWLEDGE | yes (key:237 lil) | conflict resolution |

## Key findings
1. **No `*Information*` class exists** — the closest pre-candidate INFORMATION container is `ExtractionResult` (transient) and `ExperienceObject` (transient). SOURCE is `Observation`/`FileInfo`/`ScanResult`. This is semantically sound: raw information is NOT persisted as knowledge.
2. **KnowledgeObject ≠ CandidateKnowledge**: KO is a title/domain aggregate *derived* from KG verified knowledge (gated at cognitive_router.py:1159-1174, denies creation when acquisition==0); Candidate is a single SPO triple pre-KG. They never feed each other. No new canonical class needed.
3. **No direct SOURCE→KNOWLEDGE path** after STEP 5 fixes: every KG write flows through Candidate → Validation → KAE → authorized_write.

## Fix applied — memory serialization coherence (INV-02/§25)
`_knowledge_to_dict` persisted `verified=True` but **dropped** `knowledge_state`, `status`, `version`. A verified/validated memory item was restored as `observation/uncertain` — an incoherent semantic state (memory could look unverified or vice-versa).

`core/persistence.py:444-485`:
- `_knowledge_to_dict` now includes `knowledge_state`, `status` (as `.value`), `version`
- `_knowledge_from_dict` restores them with correct enum coercion + safe defaults
- Verified round-trip: `validated`/`CONFIRMED`/`version 5` preserved exactly

## Classification
- Canonical ladder: **present and authoritative** (cognitive/typing.py) — no change needed
- KnowledgeObject/CandidateKnowledge distinction: **CANONICAL** — no new class introduced
- Memory state serialization: **FIXED**
- SOURCE/INFORMATION representations: adequate; information deliberately not persisted as knowledge

## Tests
- Round-trip unit verified (dict → KnowledgeItem preserves knowledge_state/status/version)

# PHASE 4 — STEP 6-7: INFORMATION MODEL + COGNITIVE OBJECT

Date: 2026-08-14

## STEP 6 — Information Model

Adapted matrix against the real code (verified in current tree):

| Entità | Origine | Stato | Validazione | Persistenza | Può diventare Knowledge? |
|--------|---------|-------|-------------|-------------|---------------------------|
| Source | `Observation` (models/state.py:428), `FileInfo` (file_parser:42), `ScanResult` (web_scanner:44) | acquisita | no | file_parser sì; others no | indirettamente (via extraction) |
| Information | `ExtractionResult` (knowledge_extraction.py:645), `ExperienceObject` (experience_object.py:83) | acquisita/elaborata | no | NO (transient) | sì (via candidate) |
| Cognitive Object | backend: nessuna classe dedicata; `aeon_core` CognitiveObject è library parallela separata | elaborata | no | no (backend) | sì (via candidate) |
| Candidate | `CandidateKnowledge` (candidate_knowledge.py:80) | proposta (pending/conflicting) | richiesta | sì (`candidate_knowledge`) | sì |
| Knowledge | `GraphNode` (enhanced_knowledge_graph.py:60) | verificata | sì | sì (`knowledge_graph`) | già knowledge |
| Memory | `KnowledgeItem` (evolutionary_memory.py:104), episodic/reasoning | consolidata/operativa | dipende | sì/ephemeral | mai direttamente (INV-09) |

The canonical stage ladder `core/cognitive/typing.py` enforces:

```
OBSERVATION → PATTERN → CANDIDATE_KNOWLEDGE → VALIDATED_KNOWLEDGE → KNOWLEDGE
```

with `PROMOTION_ORDER` (one stage at a time), `NON_PROMOTABLE`
(RESPONSE / RETRIEVAL_CONTEXT / EPISODIC_MEMORY / CACHE), and
`PROMOTION_AUTHORIZED_PRODUCERS` = only the KAE may promote PATTERN →
CANDIDATE_KNOWLEDGE. Verified present and authoritative; no change needed.

Information/Candidate/Knowledge/Memory are distinct classes, never
interchangeable (INV-13 target). Information is deliberately NOT persisted as
knowledge.

## STEP 7 — Cognitive Object

- **No backend `CognitiveObject` class exists** (searched `core/`, `models/`,
  `api/`, `backend/`). PHASE 3 already determined no cosmetic class should be
  introduced; the transient INFORMATION container role is filled by
  `ExtractionResult` and `ExperienceObject`, which are deliberately transient.
- `aeon_core`'s `CognitiveObject` (aeon_core/models/cognitive_object.py:72) is a
  parallel library type. **No backend module imports it** (verified). It has no
  serializer in backend state.json and no backend consumer. Boundary confirmed.
- Conclusion: no change needed. The semantic separation is enforced by the
  typing ladder + distinct types, not by a new class.

## Classification
| Item | Status |
|------|--------|
| Information model (Source/Info/Candidate/Knowledge/Memory) | VERIFIED |
| Stage ladder (one-stage, KAE-only promotion) | VERIFIED |
| Backend CognitiveObject | NOT NEEDED (transient containers adequate) |
| aeon_core CognitiveObject boundary | VERIFIED (no backend consumer) |
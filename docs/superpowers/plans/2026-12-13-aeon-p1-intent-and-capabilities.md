# AEON P1 — Intent, deterministic answers, concept hygiene — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** make AEON answer an operational request with "I cannot do that", never with an unrelated knowledge answer, and stop admitting fragments of the question as concepts.

**Architecture:** the request act is decided in `core/cognitive_query_router.py` (already the pre-cognitive classifier); the terminal response for a route that carries a deterministic answer is produced inside `core/application/ask_service.py` so the API layer stays an adapter; concept hygiene is enforced at the validation gate both ingestion and induction already consult.

**Tech Stack:** Python 3.14, FastAPI, pytest, `backend/.venv`.

**Spec:** this plan implements items P1-3 … P1-5 of `docs/evaluation/implementation_plan.md`, grounded in `docs/evaluation/critical_findings.md` (F-03 … F-06) and `docs/evaluation/architecture_audit.md`.

## Global Constraints

- Never write `backend/state.json` or `backend/state_assets/`: every runtime
  check uses a copied state + `tests/m8_isolation.isolate(tmp)`.
- `_WRITE_ALLOWED_MODULES` (KG writers) is not extended.
- `api/routes/ask.py` is a member of `PROTECTED_FILES_BASELINE`
  (`core/fase518.py:549`, hash `921d0a49d0595bf5`). Editing it requires an owner
  GO and a re-certification; Task 2 is designed to avoid it.
- Every task: failing test first, `pytest` green on its own batch,
  `ruff check` on touched files, no commit without an explicit GO.
- Answers must not claim a capability that is absent.

## Review Focus

- A generation request whose text also contains a knowledge marker
  ("spiega come si scrive un test") must be answered as a question, not refused.
- A request that names a file ("crea un file con i risultati") must be ACTION,
  not GENERATION, and must not create anything.
- A concept candidate that is a verb form ("progettati", "Mancano") must be
  rejected; a legitimate noun that happens to end like a participle ("dati",
  "stati") must survive.
- Empty or whitespace-only route answers must never short-circuit the pipeline.
- A refusal must carry `knowledge_status` that says capability-missing, so it is
  not counted as an abstention in metrics.

---

### Task 1: GENERATION is an act, not a topic

**Files:**
- Modify: `backend/core/cognitive_query_router.py` (`QueryCategory`, `_HANDLERS`, patterns, `route()` order)
- Test: `backend/tests/test_fase531_generation_intent.py`

**Interfaces:**
- Produces: `QueryCategory.GENERATION = "Generation Query"`,
  `_HANDLERS[QueryCategory.GENERATION] = "GenerationLayer"`,
  `route.knowledge_required is False`, `route.matched_pattern` starting with
  `generation:`, `route.answer` non-empty and starting with
  `"Richiesta di generazione"`.

- [ ] **Step 1: Write the failing test**

```python
from core.cognitive_query_router import CognitiveQueryRouter, QueryCategory

def test_write_prototype_is_generation_not_knowledge():
    route = CognitiveQueryRouter().route(
        "Scrivi un prototipo Python con test automatici per un sistema che "
        "riceve dati da più fonti, individua anomalie e duplicati."
    )
    assert route.category == QueryCategory.GENERATION
    assert route.knowledge_required is False
    assert route.matched_pattern.startswith("generation:")
    assert "non" in route.answer.lower()

def test_rewrite_request_stays_transformation():
    route = CognitiveQueryRouter().route("Riscrivi questo testo in modo professionale")
    assert route.category == QueryCategory.TRANSFORMATION

def test_create_file_stays_action():
    route = CognitiveQueryRouter().route("Crea un file con i risultati")
    assert route.category == QueryCategory.ACTION
```

- [ ] **Step 2: Run and verify it fails**

Run: `backend/.venv/bin/python -m pytest tests/test_fase531_generation_intent.py -q`
Expected: FAIL — `AttributeError: GENERATION`.

- [ ] **Step 3: Implement**

Add the enum member and handler; add `_GENERATION_PATTERNS` (verb + artefact:
`scrivi un`, `scrivi una`, `scrivimi`, `genera un`, `genera una`,
`implementa`, `sviluppa un`, `sviluppa una`, `crea un prototipo`,
`crea una funzione`, `crea un programma`, `crea uno script`, `write a`,
`generate a`, `implement a`); insert the check **after** ACTION and
TRANSFORMATION and **before** REASONING so "riscrivi" and "crea un file" keep
their category. The route answer states that AEON has no code/text generation
engine, cannot compile or execute code, and can instead explain concepts and
reason over supplied data.

- [ ] **Step 4: Run**

Run: `backend/.venv/bin/python -m pytest tests/test_fase531_generation_intent.py tests/test_cognitive_query_router.py -q`
Expected: PASS.

- [ ] **Step 5: Do not commit** until the owner says GO.

---

### Task 2: a route that carries an answer reaches the user

**Files:**
- Modify: `backend/core/application/ask_service.py` (early return in `run()`, before `InteractionStage`)
- Create: `backend/core/application/deterministic_answer.py`
- Test: `backend/tests/test_fase532_deterministic_route_answer.py`

**Interfaces:**
- Consumes: `route.answer`, `route.category`, `route.to_dict()`, `route.reason`.
- Produces: `DeterministicAnswer.build(route, *, deps) -> Dict[str, Any]`
  returning the same top-level keys `AskApplicationService.run` returns for a
  normal request (at minimum `answer`, `confidence`, `doubt`,
  `learning_event`, `verdict`, `num_activated`, `structured`, `evaluator`,
  `intent`, `knowledge_status`, `response_mode`, `response_mode_explanation`,
  `external_sources`, `confidence_breakdown`, `transparency`), with
  `knowledge_status="capability_unavailable"` and `response_mode="capability_unavailable"`.
- Guard: the early return fires **only** when `route.answer.strip()` is
  non-empty **and** `route.category is not QueryCategory.KNOWLEDGE`.

- [ ] **Step 1: Write the failing test** (isolated runtime, as in
  `docs/evaluation/test_strategy.md`) asserting that
  `POST /api/v1/ask` with the Task-1 prototype prompt returns
  `response_mode == "capability_unavailable"`, `knowledge_status == "capability_unavailable"`,
  and an answer that does not contain "Conoscenza su".
- [ ] **Step 2: Run** the probe → expect `response_mode == "knowledge_graph"` and
  an answer containing "Conoscenza" (the defect).
- [ ] **Step 3: Implement** `DeterministicAnswer.build` with an
  `EvidenceItem(source_type="capability", …)` and a
  `StructuredResponse(confidence_score=0.0, processing_path="query_router.capability_unavailable",
  knowledge_gaps=[...])`, then the guarded early return in `run()`.
- [ ] **Step 4: Run** the probe and `pytest tests/test_fase532_deterministic_route_answer.py tests/test_cognitive_query_router.py -q`.
- [ ] **Step 5: Run** the ACTION prompt ("Crea un file con i risultati") through
  the same probe and assert the same mode (no file is created; the answer says
  the capability is unavailable).

---

### Task 3: fragments of the question are not concepts

**Files:**
- Modify: `backend/core/concept_validation_layer.py` (reject function words, clitics, and verb participles used as labels)
- Modify: the ingestion call site that admits labels (`core/file_import_pipeline.py`, `core/concept_learning_engine.py`) only if the gate is not already on that path
- Test: `backend/tests/test_fase533_concept_fragment_gate.py`

**Interfaces:**
- Produces: `ConceptValidationLayer.is_valid(label: str) -> bool` returns
  `False` for `"Mancano"`, `"progettati"`, `"che non"`, `"che cosa"`,
  `"ciò che"`, `"quello che"`; `True` for `"Python"`, `"rete neurale"`,
  `"dati"`, `"stati"`.

- [ ] **Step 1: Write the failing test** with the two lists above.
- [ ] **Step 2: Run** → expect failures on the fragment labels and on `"dati"`/`"stati"` if the participle rule is too coarse.
- [ ] **Step 3: Implement** the gate as a **closed-class** rule: a label is
  rejected when it is (a) entirely stopwords/connectors, (b) starts with a
  function word and has no content word, (c) a verb form recognised in a
  conjugation table for the -are/-ere/-ire paradigms **and** not present in an
  allow-list of substantivised forms (`dati`, `stati`, `poteri`).
- [ ] **Step 4: Run** the new test plus `tests/test_knowledge_acquisition.py tests/test_alfabit_knowledge_cycle.py`.
- [ ] **Step 5: Do not touch the persisted ontology**; this task changes admission
  only. The existing 730 nodes are reported, not rewritten.

---

### Task 4: abstention says *why*

**Files:**
- Modify: `backend/core/synthesis_orchestrator.py` (`_compute_doubt_reasons`) and `backend/core/application/answer_composer.py` (surface the reason kind)
- Test: `backend/tests/test_fase534_abstention_taxonomy.py`

**Interfaces:**
- Produces: `doubt_reasons` entries are `{"kind": <str>, "detail": <str>}` with
  `kind` in `{"no_knowledge", "capability_unavailable", "retrieval_failed",
  "low_confidence", "classifier_uncertain"}`; the HTTP payload keeps
  `doubt_reasons` as strings for compatibility and adds
  `doubt_reasons_detailed`.

- [ ] **Step 1: Write the failing test** on the T14 prompt: the detailed reasons
  must contain `capability_unavailable` (a startup plan needs planning) and must
  not contain `no_knowledge` alone.
- [ ] **Step 2: Run** → FAIL (only strings today).
- [ ] **Step 3: Implement** the mapping at the point where the doubt reason is
  decided; no new thresholds.
- [ ] **Step 4: Run** the new test plus `tests/test_residual_2026_12_13_reasoning_pattern_noise.py` and the `/ask` degraded-mode tests.

---

## Execution order

1 → 2 → 3 → 4. Task 2 depends on Task 1's category; Task 4 depends on Task 2's
`knowledge_status`. Task 3 is independent and can run in parallel.

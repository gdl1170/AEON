# AEON — Architecture Audit (2026-12-13, snapshot aggiornato 2026-12-15)

Scope: the repository as it is on disk at commit `9c747f6e`, with the
uncommitted work present in the tree. Every statement below is either a
measured fact (path/line/count) or is marked **NON VERIFICATA**.

## 1. Shape of the system

| Component | Location | Measured |
|---|---|---|
| HTTP app | `backend/main.py` | FastAPI, CORS, security headers, per-principal rate limit, canonical-writer lock |
| Route modules | `backend/api/routes/` | 47 modules |
| Core | `backend/core/` | 443 Python files (274 in `core/` top level; `core/application/` 11, `core/pipeline/` 3, `core/cognitive/` 30); abstention topic helpers live in `core/cognitive/abstention.py` (extracted 2026-12-14) |
| `/ask` orchestration | `backend/core/application/` | 10 modules (recent extraction) |
| Phase contract | `backend/core/pipeline/phases.py` | 21 phases, `evidence`/`advisory`, caps 0.35/0.60 |
| Tests | `backend/tests/` | 474 `test_*.py` files, 5,902 `def test_` functions |
| Canonical state | `backend/state.json` + `backend/state_assets/` | 63 MB + 93 MB, 76 top-level keys |

State content (read directly from the blob, not inferred):

- `knowledge_graph.nodes` 730, `.edges` 466
- `ontology_engine.nodes` 340 after the 2026-12-14 21:00 boot (was 730, 0 relations):
  the restore gate filtered 390 nodes, archived in `recovery/ontology_cleanup_2026-12-14/`;
  kept + archived = the original 730. New imports create relations and restore remaps
  their ids (F-12/F-13)
- `evolutionary_memory.consolidated` 902, `.ephemeral` 50, `consolidated_relations` 0
- `concept_formation.concepts` 407 (all with empty `relations`)
- KG labels ∩ ontology names: 44 of 340 (12.9 %)

## 2. Two pipelines

### 2.1 Knowledge (ingestion)

`document → extract → CandidateStore → ValidationPipeline → KnowledgeAcquisitionEngine → KnowledgeGraph → KnowledgeState → Memory Promotion`

Documented in `docs/knowledge_pipeline.md`; promotion is flag-gated and off by
default. Single sanctioned path for HTTP writes: candidate store + KAE
(`INV-11`, `_WRITE_ALLOWED_MODULES` whitelist not extended).

### 2.2 Response (`/ask`)

`api/routes/ask.py` (adapter) `→ AskApplicationService.run`
`→ InteractionStage → RetrievalStage → CognitiveCoreStage → ObservabilityStage
→ ModuleOrchestrator → ResponsePipeline → ResponseAssembly → AnswerComposer`.

Adapter duties only (`ask.py:1174` `_ask_sync`): response cache keyed on
embedding + live knowledge fingerprint, slash commands, `CognitiveQueryRouter`
classification, computational short-circuit, HTTP mapping. After every request
`background_tasks.add_task(bg_persist)` (`ask.py:981`).

`CognitiveCoreStage` owns exactly one call to `CognitiveRouter.process`
(`core/application/cognitive_core_stage.py:1-15`) and normalises the published
contract, including the loud degrade path (`response_mode=pipeline_error`,
confidence 0).

### 2.3 The router's early exits

`core/cognitive_router.py:779` `process()` answers, in order: ethics gate,
conversational turns, domain knowledge, self-knowledge; otherwise the full
pipeline (linguistics, intent, normalisation, entities, concepts, sufficiency,
memory, KG grounding, causality, relevance filters, semantic validation,
reasoning, simulation, reflection, what-if).

## 3. Where a question can be decided before the cognitive pipeline

`core/cognitive_query_router.py` classifies into COMPUTATIONAL / KNOWLEDGE /
REASONING / TRANSFORMATION / ACTION. **Only COMPUTATIONAL short-circuits**
(`ask.py:1212`); every other category continues into `AskApplicationService`,
so a route-level `answer` is currently dead data for ACTION.

Measured on the four protocol probes:

| Probe | Before 2026-12-13 | After P1 (2026-12-13/14) |
|---|---|---|
| T3 Bayes | `knowledge:default`, abstention | `probability:bayes`, 16.10 %, conf 1.0 |
| T14 startup | `knowledge:chi e`, domain `astronomy` 0.333 | domain `unknown`, honest abstention; `doubt_reasons_detailed` = `capability_unavailable` + `no_knowledge` |
| T7 code prototype | `knowledge:default` → "Conoscenza su Python" | `generation:scrivi un`, `capability_unavailable`, honest statement |
| T2 economic check | `knowledge:default` → "Conoscenza su Mancano" | abstention that no longer names "mancano"/"progettati"; F-11 fixed 2026-12-17: no "Analizza", isolated topic "dati sugli ordini" |

T14 root cause: `core/relevance/domain_alignment.py` matched domain keywords as
raw substrings, so `star` inside `startup` scored `astronomy`.

## 4. Epistemic contract

21 phases with an evidence/advisory classification; a failed evidence phase caps
confidence at 0.35, an advisory failure at 0.60; `pipeline_trace` records
`executed / skipped_condition / skipped_dependency / failed / degraded`.
The cap is re-applied after the later steps (`cognitive_router.py:1740+`) so it
cannot be silently raised.

## 5. Strengths (observed, not assumed)

- Structured abstention with reasons: `memory_only`, `low_confidence`,
  `doubt_reasons`, `knowledge_gaps` reach the HTTP payload.
- Learning is separated from answering: an answer never becomes knowledge; the
  events go to episodic memory and candidates go to the KAE.
- Controlled degradation: a failing module caps confidence instead of producing
  a confident answer.
- Determinism where promised: R12 claims byte-identical answers per state and
  `core/answer/retrieval.py` is content-addressed.

## 6. Structural risks

1. **God objects.** `core/cognitive_router.py` 5,145 lines;
   `core/state_manager.py` 2,552 lines. The `/ask` refactor lightened the
   handler, not the router.
2. **Monolithic state.** 76 sections in one 63 MB JSON; every serious test must
   copy it (`m8_isolation`) and the live uvicorn rewrites it every ~30 s.
3. **Two vocabularies.** Ingestion (KAE, KnowledgeState, KG, ontology, concept
   formation) and response have different authorities. Ingestion defects are
   visible in answers: phrase nodes, noisy retrieval, wrong domains.
4. **Flag proliferation.** Legacy and new paths coexist; no single list of which
   path is canonical per request class.
5. **Intent recognition is topic-based.** `CognitiveQueryRouter` matches
   keywords; GENERATION/ACTION/TRANSFORMATION are now separated from KNOWLEDGE
   and carried by deterministic answers, but there is still no act/object/result
   model (P1-3/P1-4 done).
6. **Retrieval is similarity-first.** Entity extraction historically produced
   concepts such as `progettati`, `Mancano`, `che non`; the ontology holds 340
   `entity:custom` nodes after the 2026-12-14 boot filter (was 730; 390 skipped
   by QCL with archive in `recovery/ontology_cleanup_2026-12-14/`). The gate
   now rejects closed-class verb forms at admission and in the abstention topic
   list (F-05/F-06 fixed at the boundary; F-11 fixed 2026-12-17 in abstention:
   clause-initial imperative/3rd-singular verbs and spans crossing sentence
   punctuation); 37 kept labels are still clause/imperative fragments
   (historical stored ontology, not rewritten) and a few legitimate multiword
   concepts were dropped by the same gate.

## 7. Not verified in this pass

- Frontend (`frontend/`) ↔ backend contract parity: **NON VERIFICATA** (no
  frontend run in this pass).
- Security review per Part IX of the directive: **NON VERIFICATA** beyond the
  grep-level check that no `exec`/`eval` executes model or user code.
- Concurrency/crash-injection persistence tests: **NON VERIFICATA** (see
  `persistence_safety.md`).


## 8. Snapshot 2026-12-15 (grafo aggiornato + server vivo)

Grafo `graphify-out/` aggiornato con `graphify update` (AST code-only,
incrementale: 37 file di codice cambiati dal 2026-12-12, 246 file riextratti):

- 31.656 nodi / 69.875 archi / 1.115 comunità (prima 31.295 / 69.186 / 1.083).
- Nessun ciclo di import top-level fra i moduli `core/` (621 edge, 0 cicli);
  300 import differiti dentro funzioni.
- God nodes: `EnhancedKnowledgeGraph` 242, `AEONState` 232, `CognitiveRouter`
  224, `KnowledgeAcquisitionEngine` 217, `authorized_write` 200,
  `log_silent_error()` 169, `CognitiveObject` 167, `EvolutionaryMemory` 166.
- Bridge fra comunità: `AEONState` 196, `EnhancedKnowledgeGraph` 166,
  `log_silent_error()` 151, `KnowledgeAcquisitionEngine` 148, `CognitiveRouter`
  119. `AEONState` resta il nodo più centrale del sistema.
- File più grandi: `cognitive_router.py` 4.948 righe (`process()` 1.041),
  `knowledge_extraction.py` 4.029, `persistence.py` 2.860 (`load_state()` 974),
  `source_continuum.py` 2.720, `cognitive/knowledge_summarizer.py` 2.662
  (`build_cognitive()` 821), `application/ask_service.py` (`run()` 789).
- Fan-in interno `core/`: `error_handling` 71, `evolutionary_memory` 27,
  `state_artifacts` 19, `utils` 13, `dcf.models` 13, `candidate_knowledge` 10.
- Runtime: server vivo dal 2026-12-14 20:57 (uvicorn PID 19149, ~2.655 cicli),
  `/health` alive. `state.json` 59 MB + `state_assets/` 93 MB, riscritto dal
  runtime (F-09): ontologia 340 nodi / 0 relazioni, KG 730 / 466.
- Test: il batch di regressione degli incrementi (5 file, 37 test) passa;
  `test_m8_artifact_isolation.py::test_f_baseline_immutable` fallisce ancora
  perché il canonical è cambiato al boot (hash fissato, F-09).
- Docs: 10 file in `docs/evaluation/`; `backend/tests/quality_matrix.json`
  (30 voci: 10 ENVIRONMENTAL, 20 OPEN); status **DEVELOPMENT READY**.
- Aggiornamento 2026-12-17: `state.json` ~63 MB, riscritto ~ogni 30 s da
  uvicorn PID 87022 (`AEON_PERSISTENCE_POLICY=authorised`), ontologia 340 nodi /
  0 relazioni, KG 730 / 466, memoria 902 consolidated + 50 ephemeral (indice
  ricostruito al restore, F-14). Nuovi fix: `api/routes/observatory.py`
  (contratto componenti CEI/health, F-15) e `core/state_manager.py`
  (reindex al restore, F-14). Baseline retrieval misurata (F-07): P@5 0.0,
  R@5 0.0, leakage 1.0. F-09 Opzione 2 implementata: marker `live_canonical`
  opt-in (`AEON_VERIFY_LIVE_CANONICAL=1`), `scripts/canonical_status.py`
  (`status`/`verify`, read-only), Makefile dev/start default read-only; guard
  in-process sempre bloccante; ri-certificazione (Opzione 3) poi eseguita
  nella stessa data (vedi aggiornamento F-09 D3 sotto).
  `graphify-out/` non è aggiornato al 2026-12-17 (ultimo refresh 2026-12-15).
- Aggiornamento F-07 (2026-12-17, owner GO): retrieval fix in
  `core/evolutionary_memory.py` (protetto, ri-certificato
  `c02dbe80ffd88e5b` → `74d12d5c8be14ac6`): merge per punteggio
  ephemeral+consolidated, supporto lessicale IDF IT/EN opzionale via
  `query_text`, gate di rilevanza (cosine ≥ 0.56 oppure cosine ≥ 0.30 +
  lexical ≥ 0.35 + coverage > 0.50), cache key con testo query.
  `core/application/retrieval_stage.py` e `core/cognitive_router.py`
  inoltrano la domanda quando supportato. Valutazione post-fix su snapshot
  (sha256 `8cf206a4…`): P@5 0.15, R@5 0.3833, hit@5 0.50, MRR 0.475, leakage
  OOC 0.0, ephemeral share 0.0. Batch mirato 173 passed, 2 skipped; ruff clean.
- Aggiornamento F-09 D3 (2026-12-17, owner GO "go"): canonical ri-certificato
  a stack fermo `99b2f6a9…` → `6d73bc9c…` (63.072.139 B, stabile 3/3),
  pre-image in `~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131/`,
  manifest `11de6092…` invariato; aggiornati registry, `CERTIFIED_STATE`,
  pin canonical, aspettative census/rc8 ri-misurate e `FROZEN_RUN_DIGEST`
  (`b25e42bf…`). `canonical_status.py verify` exit 0 / stale pins 0;
  live_canonical suite 116 passed, rc10 11 passed; batch mirato 287 passed,
  13 skipped. Verifica live CEI dopo riavvio: 0.3721 (era 0.0). Backend
  riavviato read-only.
- Aggiornamento 2026-12-19 (owner GO "fix all problem"): fermati i writer
  esterni `./run.sh --persist` (PID 60938, restart 2411/2706) e stack
  rilanciato read-only (run.sh PID 2852, uvicorn 2859; `/health`
  `persistence_policy=read_only`, `canonical_write_capability=false`).
  Canonical ri-certificato `e46a674c…` (63.100.546 B, mtime 07:47:13, stabile
  3/3 su 62 s, manifest `11de6092…` invariato); autorità precedente `6d73bc9c…`
  in `_p0_state_superseded_2026-12-19_recert`, intermedi void
  `8caf1639…`/`c009c846…`/`37e523bc…`/`70ee3e21…` documentati, pre-image in
  quarantena. `canonical_status.py verify`: drift False, pins 6 stale 0.
  RC-10 Gate 0: il tick ACTIVE autonomo di 30 s mutava `internal_state` dei
  neuroni letto da `_compute_neuron_agreement` (digest `b25e42bf…` vs
  `0d1d21f3…` solo su confidenze q072/q073/q075); `run_node.py` ora ferma il
  runtime del nodo prima dell'ingest. Gate 0 12 passed in 182.80 s; sweep
  completo finale con `AEON_VERIFY_LIVE_CANONICAL=1`: **7150 passed, 17 skipped,
  3 xfailed, 0 failed** in 16m30s. `graphify-out/` non aggiornato.

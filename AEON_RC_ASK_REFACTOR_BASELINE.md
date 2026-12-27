# AEON — Refactor /ask: Baseline (Fase A)

Data: 2026-12-10 · Tipo: evidenze riconfermate sul repository effettivo
Fonte: analisi statica (grep/AST) + esecuzione pytest + misura runtime.

> Nota: questo documento registra la baseline. I numeri del prompt iniziale
> sono state ri-verificati; dove differiscono, prevale il valore qui misurato.

## 1. Percorso reale della richiesta

```
POST /ask                         backend/api/routes/ask.py:1098
└── _ask_sync()                   backend/api/routes/ask.py:1239–2339  (~1101 righe)
    ├── response cache lookup
    ├── slash command (/sources, /reprocess)
    ├── CognitiveQueryRouter.route  (uscita anticipata se COMPUTATIONAL)
    ├── InteractionOrchestrator.process   (primo giro cognitivo)
    ├── memory.retrieve + _sm.memory_retrieval.retrieve   (request-scoped)
    ├── CognitiveRouter.process    (secondo giro cognitivo, 21 fasi)
    ├── blocchi post-router (knowledge explanation, SRV metrics, moduli paralleli,
    │    argumentation, complexity/environment/identity, composition, MCRL)
    └── R12 answer_sync            (opzionale, AEON_ANSWER_INTELLIGENCE=1, default OFF)
```

## 2. Evidenze strutturali riconfermate (statiche)

| Evidenza | Valore misurato | Note |
|---|---|---|
| Righe `_ask_sync()` | ~1101 (1239–2339) | prompt: ~1020 |
| Blocchi `except` in ask.py | 30 | prompt: 22 |
| Metodi in `cognitive_router.py` | 98 | prompt: ~120 (estrazioni già avvenute) |
| Blocchi `except` nel router | 69 | — |
| Call-site `memory.retrieve` in ask.py | 4 | 2 base + 2 augmented |
| Call-site `simulation.simulate` in ask.py | 2 | dietro request-scope |
| Call-site `.retrieve(` nel router | 3 | — |
| Call-site `.simulate(` nel router | 3 | — |
| Fasi registrate | 21 | 15 evidence + 6 advisory |
| Community Graphify router | 8 (dagli output storici) | da riverificare in Fase G |

## 3. Contratto epistemico (riconfermato dai test)

- Fasi totali: **21**
- Probatorie (evidence): **15**
- Advisory: **6** → `conversational_turn`, `ethics`, `intent_classifier`,
  `query_normalizer`, `reflection`, `what_if`
- Fasi non classificate: **0** (`unclassified(TRACED_BY_ROUTER) == ()`)
- Cap: `CAP_HEALTHY=1.0`, `CAP_ADVISORY_FAILED=0.60`, `CAP_EVIDENCE_FAILED=0.35`
- Evidence domina; fase sconosciuta trattata come evidence (strict).

Verifica: `tests/test_pipeline_foundation.py` (54 passed insieme a wiring+degradation).

## 4. Misure runtime

- `CognitiveRouter.process("Parlami della Terra")` a freddo: **~1.96 ms**
  (prompt: ~3 ms) → coerente.
- Step nel trace: **14** su 21 fasi → le altre 7 sono condizionali e non attivate
  (non "fallite"). `degraded=False`, `degradation_cap=1.0`.
- Per richiesta `/ask` (via `tests/test_request_metrics_ask.py`):
  - `memory.retrieve`: `calls_total >= 2`, `executions < calls_total`,
    `cache_hits >= 1` → deduplicazione reale, non solo statica.
  - `phase_outcomes`: esattamente 21, valori in
    `{executed, skipped_condition, skipped_dependency, failed, degraded}`.
  - attribuzione per chiamante presente (`by_caller`, `hits_by_caller`).

## 5. Stato dei sottosistemi rispetto all'obiettivo

Stato alla chiusura della Fase D (vedi §8 per le misure finali):

| Componente | Stato |
|---|---|
| `core/pipeline/phases.py` | ✅ registro 21 fasi + cap + outcome |
| `core/pipeline/request_context.py` | ✅ cache/contatori/ledger request-scoped |
| Deduplicazione retrieval/simulation | ✅ request-scoped, con attribuzione |
| Degrado esplicito | ✅ `record_degradation` + `note_failure` iniettato |
| Metriche per richiesta | ✅ `request_metrics`, `cached_request_metrics` |
| R12 isolato/opzionale | ✅ flag OFF default, try/except nel composer |
| `_ask_sync` come adapter sottile | ✅ 61 righe |
| `AskApplicationService` unico owner | ✅ `core/application/ask_service.py` |
| Inventario 98 metodi router → moduli | ❌ fuori scope (router invariato) |
| Confidence aggregata prima di mode selection | ✅ già presente, testata |
| Test architetturali anti-ciclo | ✅ `tests/test_application_architecture.py` |

## 6. Regressione

Comando: `python3 -m pytest tests/test_pipeline_foundation.py tests/test_pipeline_wiring.py tests/test_pipeline_degradation.py tests/test_request_metrics_ask.py tests/test_cognitive_pipeline.py tests/test_cognitive_pipeline_audit.py tests/test_domain_path_pipeline_trace.py tests/test_early_exit_pipeline_trace.py tests/test_m7_ask_e2e.py -q`

Risultato: **106 passed**.

## 7. Prossimo passo (Fase D — orchestrazione unica) — COMPLETATO

Estrarre `AskApplicationService` come unico owner dell'ordine delle fasi,
riducendo `_ask_sync` ad adapter HTTP. Prerequisito: tabella di migrazione dei
30 blocchi `except` e dei ~12 macro-blocchi di `_ask_sync` verso responsabilità
esplicite, con test di equivalenza prima/dopo.

## 8. Esito finale (2026-12-10)

### Architettura

```
POST /ask  (api/routes/ask.py)
└── _ask_sync()                      61 righe — adapter
    ├── cache lookup / slash / computational
    └── AskApplicationService.run(deps)          core/application/ask_service.py
        ├── InteractionStage        experience + transparency + curiosity
        ├── RetrievalStage          memory (request-scoped) + novelty + qtype + attivazione
        ├── CognitiveCoreStage      CognitiveRouter.process + fallback esplicito
        ├── ObservabilityStage      SRV metrics, cognitive cycle, MCRL
        ├── ModuleOrchestrator      reasoning/simulation/evaluator/language
        ├── ResponsePipeline        argumentation + composition
        ├── ResponseAssembly        CRE identity + knowledge reuse
        └── AnswerComposer          sanitize + assemble + finalize (+R12)
```

Dipendenze iniettate (`_ask_deps()`), nessun import `api.*` da `core/application`.

### Misure statiche

| Metrica | Baseline | Ora | Tipo |
|---|---|---|---|
| Righe `api/routes/ask.py` | 2200 | 1235 | statico |
| Righe `_ask_sync()` | ~1101 | 61 | statico |
| `except` in ask.py | 30 | 6 | statico |
| `except` totali nel percorso | 30 | 33 (distribuiti in 8 stage) | statico |
| Moduli di orchestrazione | 0 | 8 + 1 servizio | statico |
| Fasi epistemiche | 21 (15+6) | 21 (15+6) | test |
| Cap 1.0 / 0.60 / 0.35 | invariati | invariati | test |
| `engine.process_question` per richiesta | 2 | 1 | statico+e2e |
| Contributo retrieval aumentato | 0 (NameError inghiottito) | 1 per item reale | test |

### Misura runtime

- `CognitiveRouter.process("Parlami della Terra")`, 5 run after warm-up:
  `2.26 / 1.68 / 1.64 / 1.68 / 1.73 ms`, mediana **1.68 ms**
  (baseline 1.96 ms; differenza entro il rumore — il router non è stato modificato).
- `degraded=False`, `degradation_cap=1.0`, `confidence=0.013` → contratto invariato.
- Deduplicazione: retrieval e simulation restano request-scoped; il secondo
  `process_question` è stato rimosso (era lavoro doppio, non deduplicabile
  perché mutava lo stato del motore due volte per la stessa richiesta).

### Graphify (stessa config della baseline: root `backend/core`, 430 file)

| | Baseline (9 dic) | Ora (10 dic) | Delta |
|---|---|---|---|
| Nodi | 10308 | 10419 | +111 |
| Archi | 22516 | 22526 | +10 |
| Community | 456 | 474 | +18 |
| File con nodi | 431 | 442 | +11 |
| File persi | — | 0 | 0 |

I +77 nodi dei nuovi file sono `core/application/*` (74) + `core/cognitive/question_type.py` (3);
`pipeline/phases.py` passa da 17 a 20 nodi (registro ripristinato completo).
Nessun file rimosso, nessuna community di primo livello destabilizzata.

### Regressione finale

- Pipeline/ask: **155 passed, 2 skipped** (foundation, wiring, degradation,
  request_metrics, confidence, e2e, domain/early-exit trace, stage tests,
  architecture).
- Famiglia `-k "ask or pipeline or router or request_metrics or confidence"`:
  **620 passed, 1 failed** → il solo failure era `test_prp_03`, che ispezionava
  il sorgente di `ask.py` per il plan di reasoning; aggiornato all'owner reale
  (`core/application/module_orchestrator.py`), ora verde.
- `-k "self_correction or strategy_adaptation or learning_response"`: i test
  ancora rossi sono **pre-esistenti** (verificati eseguendo gli stessi test su
  `ask.py` di HEAD); non introdotti da questo refactor.
- Baseline protetta: `core/fase518.py` ricertificato per `ask.py`
  (`921d0a49d0595bf5`, 48208 byte) con motivazione nel dizionario.

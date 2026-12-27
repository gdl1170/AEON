# AEON — Refactor /ask: tabella di migrazione dei blocchi `_ask_sync`

Data: 2026-12-10 · Fase D — Orchestrazione unica
Riferimento: `backend/api/routes/ask.py`, `_ask_sync()` righe 1239–2339.

Ogni blocco è descritto con: responsabilità, input, output, dipendenze,
condizione, effetti collaterali, regola d'errore, owner di destinazione.
L'obiettivo è spostare il **controllo dell'ordine** in `AskApplicationService`,
non solo il codice.

## Legenda owner di destinazione

- **RC** — `RequestContext` (cache/contatori/ledger; già esistente)
- **INT** — `InteractionStage` (experience/transparency/curiosity)
- **COG** — `CognitivePipeline` / facade `CognitiveRouter`
- **MOD** — `ModuleOrchestrator` (reasoning/simulation/evaluator/language)
- **RESP** — `ResponsePipeline` (argumentation, separation, composition)
- **CONF** — `ConfidenceAggregator` (già nel router: aggregazione pre-mode)
- **OBS** — `ObservabilityStage` (eventi, metriche, MCRL, knowledge reuse)
- **R12** — `OptionalObservability` (appendice, flag OFF)
- **ADP** — resta nell'adapter HTTP (protocollo/validazione)

## Tabella

| # | Blocco (righe) | Responsabilità | Output chiave | Condizione | Effetti collaterali | Errore | Owner |
|---|---|---|---|---|---|---|---|
| 1 | cache lookup (1247–1261) | riuso risposta | `result` cache | fingerprint invariato | conta `response_cache_hit` | nessuno | **ADP** (usa RC) |
| 2 | slash source (1266–1270) | `/sources`,`/reprocess` | `source_cmd` | prefisso slash | `_sm.persist` | nessuno | **ADP** |
| 3 | query router compute (1276–1280) | uscita deterministica | `result` compute | categoria COMPUTATIONAL | `state.total_answers++` | nessuno | **ADP** |
| 4 | interaction orchestrator (1291–1321) | experience+transparency | `exp`, `orchestrator_result`, `transparency_report` | orchestrator presente | crea ExperienceObject | warn_only | **INT** |
| 5 | memory retrieve base (1323–1333) | retrieval base | `memory_items` | — | RC cache | — | **RC** |
| 6 | memory retrieve augmented (1334–1371) | retrieval aumentato | `augmented_memory_items` | `_sm.memory_retrieval` | RC cache | fail_open_advisory | **RC** |
| 7 | cognitive.thought event (1372–1379) | osservabilità | — | — | pubblica evento | warn_only | **OBS** |
| 8 | novelty + analysis (1380–1388) | novelty/QuestionAnalysis | `novelty`,`analysis` | — | — | — | **COG** |
| 9 | conversation ctx (1390–1392) | contesto turni | `ctx` | `ctx_raw` | — | — | **ADP** |
| 10 | engine process + qtype (1394–1396) | supporto neurale | `processed`,`question_type` | — | specializzazioni | — | **COG** |
| 11 | curiosity questions (1398–1409) | curiosità | `curiosity_questions` | — | gap identification | warn_only | **INT** |
| 12 | cognitive router process (1411–1476) | nucleo cognitivo 21 fasi | `router_result` | — | trace/stage | fallback pipeline_error | **COG** |
| 13 | self-referential curiosity (1478–1486) | override curiosità | `curiosity_questions` | response_mode self/* | — | — | **INT** |
| 14 | SRV rejected-all gap (1488–1503) | knowledge gap | `answer`,`confidence` | tutti rifiutati | — | — | **COG** |
| 15 | knowledge explanation (1505–1541) | stato cognitivo esplicito | `answer`,`knowledge_status_info` | categoria KNOWLEDGE | — | warn_only | **COG** |
| 16 | SRV observatory metrics (1543–1568) | osservabilità SRV | — | `srv_report` | record_event | warn_only | **OBS** |
| 17 | cognitive_cycle.step (1570–1584) | loop cognitivo | — | cycle presente | step | warn_only | **OBS** |
| 18 | neural support (1586–1587) | supporto | `processed` | — | — | — | **COG** |
| 19 | parallel modules (1589–1716) | reasoning/sim/eval/lang | `reasoning_output`,`simulation_result`,`evaluator_output`,`lang_result` | — | thread pool; RC simulate | warn_only | **MOD** |
| 20 | epistemic confidence (1718–1764) | contract confidenza | `reasoning_status`,`best_deductive` | — | — | — | **CONF** |
| 21 | argumentation (1766–1789) | traccia argomentativa | `argumentation_plan/validation` | planner presente | — | warn_only | **RESP** |
| 22 | evaluator error/doubt/verdict + value outcome (1791–1818) | valutazione | `error`,`doubt`,`verdict` | value flag | — | warn_only | **CONF** |
| 23 | philosophical/argumentative (1820–1836) | analisi filosofica | `philosophical_analysis`,`argumentative_text` | moduli presenti | — | warn_only | **RESP** |
| 24 | KAE episodic (1838–1870) | separation learning/response | — | acquisition presente | record_episodic | warn_only | **RESP** |
| 25 | meta stress/change + events (1872–1903) | meta-cognizione | `change_decision`,`stress` | — | pubblica eventi | — | **OBS** |
| 26 | interaction record + budget/learn/identity/progression/autonomy/self_model/curiosity (1905–2008) | aggiornamento stato | `prog_vector`,`exploration_level`,`curiosity_score` | — | muta engine/identity/budget | warn_only su value | **OBS** |
| 27 | value_evaluation finalize (1998–2008) | valori | `value_evaluation` | flag ON | — | warn_only | **RESP** |
| 28 | interaction_controller + goals + motivation + world_model (2010–2064) | postura/follow-up | `interaction_decision`,`wm_feedback` | — | deriva goal, drives | warn_only | **INT/RESP** |
| 29 | state updates + snapshots + counters (2066–2092) | stato globale | — | — | muta `state` | — | **OBS** |
| 30 | structured + quality + CRE + knowledge reuse (2094–2178) | composizione/ID | `structured`,`response_id` | — | CRE, reuse store | warn_only | **RESP/OBS** |
| 31 | NaN guards + reprocess (2180–2195) | robustezza/gap | `question_driven` | conf NaN / debole | reprocess | interno try | **RESP** |
| 32 | result assembly + composition + MCRL + cache + R12 (2197–2339) | output finale | `result` | — | cache put; MCRL; R12 | warn_only; R12 isolato | **RESP/OBS/R12** |

## Invarianti da preservare durante la migrazione

1. L'ordine delle fasi resta quello osservato: ogni spostamento mantiene la
   posizione relativa rispetto a confidence aggregation (blocco 20/22) e
   mode selection (dentro il router, blocco 12).
2. Nessun blocco duplica lavoro già fatto: retrieval (5,6) e simulation (19)
   passano **solo** da `RequestContext`.
3. I contributi di `InteractionStage` (4,11,13,28) non vengono fusi con `COG`.
4. R12 (32) resta dietro `AEON_ANSWER_INTELLIGENCE=1`, read-only, `try/except`.
5. I 30 `except` mantengono una politica esplicita via `record_degradation` /
   `_note_optional_failure`; nessuno diventa silenzioso.

## Sequenza di estrazione consigliata (incrementale, ogni passo verde)

1. **MOD**: estrarre il thread-pool dei moduli paralleli (blocco 19) in un
   `ModuleOrchestrator` con dipendenze iniettate; test di equivalenza output.
2. **OBS**: estrarre eventi/metriche/MCRL (7,16,17,25,26,29) in
   `ObservabilityStage`.
3. **RESP**: estrarre argumentation/composition/quality/CRE/knowledge-reuse
   (21,23,24,27,30,31,32) in `ResponsePipeline`.
4. **INT**: estrarre experience/curiosity/controller (4,11,13,28).
5. **ADP**: ridurre `_ask_sync` a: cache → slash → compute → `AskApplicationService.run()`
   → mappatura HTTP. Il servizio possiede l'ordine dei passi 5–32.

Ogni passo: nessuna fase eliminata, output equivalente sui casi di test,
`request_metrics` e `phase_outcomes` invariati.

---

## Esito (2026-12-10) — estrazione completata

`_ask_sync` è ora un adapter di 61 righe:

```
cache → slash source → query router (computational) → AskApplicationService.run() → payload
```

`backend/core/application/ask_service.py` possiede l'ordine dei blocchi 4–32;
ogni blocco vive in un solo owner:

| Blocchi | Owner finale | File |
|---|---|---|
| 1, 2, 3 | adapter HTTP | `api/routes/ask.py::_ask_sync` |
| 4, 11, 13 | `InteractionStage` | `core/application/interaction_stage.py` |
| 5, 6, 7, 9, 10 | `RetrievalStage` | `core/application/retrieval_stage.py` |
| 8 | `RetrievalStage` (novelty/`QuestionAnalysis`) | idem |
| 12 | `CognitiveCoreStage` | `core/application/cognitive_core_stage.py` |
| 14, 15 | `AskApplicationService` | `core/application/ask_service.py` |
| 16, 17, 32 (MCRL) | `ObservabilityStage` | `core/application/observability_stage.py` |
| 19 | `ModuleOrchestrator` | `core/application/module_orchestrator.py` |
| 20, 22 | `AskApplicationService` (+ `AnswerComposer.sanitize`) | `ask_service.py`, `answer_composer.py` |
| 21, 32 (composition) | `ResponsePipeline` | `core/application/response_pipeline.py` |
| 23, 24, 25, 26, 27, 28, 29 | `AskApplicationService` | `ask_service.py` |
| 30 | `ResponseAssembly` (+ quality metric in service) | `core/application/response_assembly.py` |
| 31 | `AnswerComposer.sanitize_confidence` (+ reprocess nel service) | `core/application/answer_composer.py` |
| 32 (assembly, cache, R12) | `AnswerComposer.assemble/finalize` | idem |
| classificazione tipo domanda | `detect_question_type` | `core/cognitive/question_type.py` |

### Scostamenti documentati rispetto alla tabella

- **Blocco 18 eliminato**: era una seconda `engine.process_question(embedding)`
  identica alla prima (blocco 10) con valore di ritorno mai usato. Doppiava il
  passo di apprendimento (connection strength +0.02 per ogni passata). Ora una
  sola attivazione per richiesta (`RetrievalStage`).
- **Blocco 6 corretto**: l'item aumentato era costruito con una `class` interna
  che leggeva i locali del ciclo nel class body → `NameError` sempre, inghiottito
  dall'`except`: l'arricchimento non ha mai contribuito. Sostituito con
  `AugmentedMemoryItem` (dataclass). È l'unico cambio semantico intenzionale.
- **`srv_report` inizializzato sempre**: prima era definito solo nel ramo di
  successo del router, quindi un fallimento del router produceva `NameError`
  nel blocco 16 (osservabilità). Ora il ramo degradato pubblica `None`.


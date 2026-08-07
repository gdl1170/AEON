# AEON — FULL SYSTEM AUDIT REPORT

**Data:** 31-07-2026 · **Modalità:** READ-ONLY (nessun file modificato durante l'audit)
**Metodo:** READ → TRACE → VERIFY → MODEL → CRITIQUE → PRIORITIZE
**Evidenze:** letture dirette + 6 agenti di esplorazione paralleli (memoria, percezione/linguaggio, ragionamento/simulazione, self/identità/world-model, API/security/observability, test/duplicazione) + verifica runtime live.

---

## A. EXECUTIVE SUMMARY

AEON è **reale e sostanziale**: ~52.700 righe di Python backend (FastAPI), un frontend Next.js, 605 endpoint API, decine di moduli cognitivi attivi e testati (721+ test passanti, 1 skip). Non è una demo vuota e **non usa LLM generativi** per le risposte: usa un pipeline deterministico multi-fase con embeddings reali (sentence-transformers `all-MiniLM-L6-v2`).

Tuttavia, la distanza tra il **racconto** (README, nomi dei moduli) e il **comportamento effettivo** è grande:

1. **Le risposte provengono quasi sempre dalla memoria, non dal "ragionamento"**: il confidence engine rigetta la conoscenza debole e la generazione si riduce a retrieve + template. "DEDUCTION/INDUCTION/ANALOGY" sono euristiche di retrieve/substring-match, ABDUCTION è vuoto, PLANNING è uno stub, il COUNTERFACTUAL è un template.
2. **Il world model è un logger passivo**: `incorporate()` riceve eventi, ma `query()`/`record_event()`/`add_hypothesis()` hanno **zero chiamanti**. Il prediction error non viene mai re-iniettato → il "ciclo predizione-correzione" è spezzato.
3. **`compute_alignment()` è rotto**: chiamato senza argomenti in `cognitive_cycle.py:151` contro una firma a 5 parametri → TypeError inghiottito, allineamento sempre None.
4. **Il runtime in background simula attività** con input hardcoded (confidence 0.5, error 0.3/0.2, doubt 0.3/0.2): il "learning dal vivo" non è guidato da dati reali.
5. **Due stack paralleli**: `backend/core` (usato dal server) e `aeon_core/` (ricco: affective, global_workspace, drives, virtual_world…) usato solo per `EthicalCore`. Il backend non ha emotività, nonostante il nome.
6. **Diverse decine di moduli sono duplicati o morti**: almeno 6 famiglie di duplicazione, `cognitive_fabric_modules.py` (238 LOC) con zero riferimenti, ~45 moduli core senza test.
7. **Sicurezza**: scansione web reale (httpx+BeautifulSoup) i cui contenuti entrano in memoria, e percorsi code-exec di scarso utilizzo rappresentano la superficie di rischio principale.

**Verdetto preliminare:** architettura genuinamente ambiziosa e ben più grande di quanto un singolo ragionamento sintetico possa verificare; ma è un **simulacro cognitivo ad alto engagement narrativo** più che un sistema di ragionamento fondato. Le fondamenta (stato, memoria, embeddings, test) sono solide; le teste (ragionamento, world model, runtime) sono parzialmente decorative. Non è necessaria una riscrittura: serve **ricentrare il sistema su ciò che già funziona** (memoria episodica + sufficienza conoscitiva + auto-allenamento guidato da dati reali).

---

## B. INVENTARIO COMPLETO DEL SISTEMA

| Area | Consistenza | Note |
|---|---|---|
| `backend/core` | 152 file | motori cognitivi, memoria, DCF, KACF, observatory |
| `backend/api/routes` | 34 file | 605 endpoint (grep decoratori) |
| `backend/models` | — | dataclass/stato (es. `CognitiveCycleState`, `SleepMode`) |
| `backend/services` | — | layer di servizio |
| `backend/tests` | 33 file · 739 test dichiarati | 721 pass + 1 skip (suite CI, esclusi api/benchmark) |
| `frontend/` | TypeScript/Next.js (~17k LOC dichiarate) | non verificato in dettaglio (fuori scope audit backend) |
| `aeon_core/` | ~40 sottomoduli | stack parallelo completo, usato SOLO per EthicalCore |
| `/Users/g_dl/AEON/tests` | 142 test | suite separata, richiede `pip install -e .`, NON in CI |
| `demo/aeon-tutorial`, `docs/` | — | materiali di supporto |

Endpoints rilevanti: `/api/v1/ask` (pipeline reale), `/cognitive-cycle/status`, `/observatory/*` (molti rotti, vedi D), `/aeon/explain` (canned), SSE real-time, 3D Three.js (frontend).

---

## C. DETTAGLI DI ESCURSIONE (file letti/tracciati)

**Letti direttamente (auditor):** `main.py`, `state_manager.py` (init L111, `_init_ethics` L493, `_init_router` L510, `_init_service_layer` L539, `restore` L691, `persist` L740), `embedding_provider.py`, `prediction_engine.py`, `memory_of_change.py`, `curiosity_engine.py`, `cognitive_runtime.py` (`start`/`_continuous_cycle`/`_run_tick_sync`), `api/routes/ask.py`, `api/routes/_shared.py`, `api/routes/observatory.py`, `cognitive_cycle.py`, `cognitive_router.py` (fasi 1-6 confermate su 14), `cognitive_engine.py` (`_select_neurons`, `retrieve_knowledge`, `generate_response`, `_synthesize_answer`).

**Letti via agenti (6 domini):**
- **Memoria:** store CMC (episodic, semantic, working, declarative, spatial), `EvolutionaryMemory`, `memory_of_change`, `procedural_memory`, KG/ontology, cache embeddings.
- **Percezione/Linguaggio:** language_engine, intent_classifier, entity resolution, normalizer, web_scanner.
- **Ragionamento/Simulazione:** reasoning_engine/module, simulation_engine/module, counterfactual, causal, planning, abductive.
- **Self/World:** self_knowledge, self_model, identity_evolution, world_model, reality_alignment, observatory.
- **API/DevOps:** tutti i 34 route file, CORS, middleware, endpoint rotti, logging, persistence.
- **Test:** copertura per modulo, duplicazioni, suite parallele, CI config.

---

## D. VISIONE D'INSIEME (a-priori) vs ARCHITETTURA VERA

### A-priori (dalla narrativa)
Reti neurali evolutive, neuroni che nascono/muoiono, plasticità sinaptica, attenzione, coscienza globale, ontologia vivente, auto-miglioramento.

### Come funziona davvero
- **Neuroni** = vettori associativi in un dizionario (`engine.neurons`) con `internal_state`, attivazione, connessioni Hebbiane; usati come **memoria associativa**, non come rete profonda.
- **"Nascita/morte"** = pruning/soglie nel runtime (`_prune_weak_neurons`) su metriche di attivazione.
- **Risposte** = retrieve da memoria + template deterministici (`_synthesize_answer` produce "I found relevant information: …" o "I don't have information about X yet", oppure il NeuralLM template-based).
- **Confidenza** = funzione dell'attivazione media dei neuroni selezionati (`avg_activation * 2.0` clip [0.05,0.95]) + familiarità coseno × 0.3.
- **Runtime** = tick ogni 30s con stati `SleepMode.ACTIVE/LEARNING/REFLECTION/CONSOLIDATION/SLEEP` (default ACTIVE, `models/state.py:413`), che attivano neuroni da memoria consolidata, riflettono su input **hardcoded**, replay esperienze, emergenza concetti, analisi auto-organizzazione.

**Conclusione:** non è una "scatola nera" — è un sistema interpretabile in ogni passaggio, ma **molte scatole sono vuote o collegate a spettacolo**.

---

## E. ALGORITMO PRINCIPALE: ASK PIPELINE (14 fasi confermate)

`cognitive_router.py:process()` (trace_id, audit_id, confidence_breakdown, source_trace, reasoning_path):

1. **Language Understanding** (L) — estrazione concetti; fallisce → vuoto (non abort).
2. **1b. Self-Knowledge Check** — query su stato interno → risposta da layer self_knowledge, shortcut completo con `response_mode="self_knowledge"`.
3. **Intent Classification** (L) — `IntentClassifier`; default GENERAL.
4. **Query Normalization** (L) — entità + termini di ricerca; `retrieval_trace` dettagliata.
5. **Entity Resolution** (L).
6. **Concept Extraction** (L).
7. **Knowledge Sufficiency** (L) — gate decisivo: raccomanda ricerca web vs memoria vs ammissione ignoranza.
8. **Knowledge Retrieval** — `memory.retrieve()` su embedding (coseno).
9. **Facts & Sources** (L).
10. **Confidence Engine** — sorgente/evidenza/coerenza/ragionamento; se < soglia → "conoscenza insufficiente" + suggerimento.
11. **Reasoning** (se la conoscenza passa il gate) — `_run_reasoning` (vedi I).
12. **Cognitive Synthesis** — combina risposta + breakdown + trace.
13. **Response Generation** — `generate_response` (neural_lm template o `_synthesize_answer`).
14. **Writing back** — `interaction_orchestrator.create_experience` → `cognitive_cycle.step()` (collegato nell'intervento precedente).

Punti forti: **tracciabilità completa** (pipeline_trace, source_trace, reasoning_path, uncertainties), nessun abort silenzioso, gate di sufficienza genuino.

Punti deboli: le fasi "linguistiche" sono euristiche di matching; il reasoning entra solo se la conoscenza è già in memoria (quindi il reasoning **aggiunge poco all'informazione recuperata**).

---

## F. SOTTOSISTEMI (controstima README)

| Sottosistema | Stato reale |
|---|---|
| **KACF** (Knowledge Acquisition) | Reale: import file, scansione web `web_scanner.py:283-448` (httpx+BeautifulSoup), estrazione. |
| **Algebra Engine** | Presente (`algebra/`); usato nel pipeline di retrieval/coerenza. |
| **Memoria CMC** | Reale e ben strutturata (5 store + metadata + lineage), vedi G. |
| **Lineage & Birth** | Reale: tracciamento genealogia esperienze/neuroni. |
| **Evoluzione & Auto-Training** | Parzialmente reale: pruning/attivazione neurale esistono, ma **allenati su input hardcoded** nel runtime; il loop predizione-errore dal mondo reale è rotto (world model passivo). |

---

## G. MEMORIA DETTAGLIO

- **CMC:** 5 store (episodic, semantic, working, declarative, spatial) + metadati epistemic + lineage. Verificato dal vivo: `store_epistemic` → `{entry_id, epistemic_kind: 'unknown', …}`, `create_experience` → `EpistemicKind.OBSERVATION`.
- **EvolutionaryMemory:** store federato per fatti/cambiamenti, con `retrieve(embedding, top_k)`.
- **Memory_of_change** (`memory_of_change.py`): belief store con guardia anti-auto-conferma — `FACT` richiede ≥2 sorgenti esterne distinte (`FACT_MIN_INDEPENDENT_SOURCES=2`, `MAX_BELIEFS=2000`). **Nota positiva rara**: c'è una difesa esplicita contro il bias di conferma.
- **PredictionEngine:** kNN pesato sulle transizioni osservate (max 5000 transizioni, 1000 history). Il suo errore **non alimenta nulla** (world model passivo, vedi H).
- **Cache embeddings:** `_EMBED_CACHE` max 500, `ThreadPoolExecutor(2)`, fallback hash/BOW se il transformer non carica (`_USE_SENTENCE_TRANSFORMERS=False`) → comportamento degradato ma non crash.
- **Procedural/working/declarative:** presenti, uso parziale nel pipeline.

---

## H. WORLD MODEL / REALITY ALIGNMENT — IL CICLO È ROTTO

- `world_model.incorporate()` è **scritto da 3 punti** (ask.py:733, cognitive_cycle.py:146, interaction_orchestrator.py:227) → il modello riceve dati.
- Ma `query()`, `record_event()`, `add_hypothesis()`, `confirm_hypothesis()` hanno **zero chiamanti** → il modello è un **logger passivo**, nessun componente lo consulta per decidere.
- **Conseguenza:** la predizione non viene mai confrontata con la realtà osservata; il "prediction error" non esiste nel grafo dei flussi.
- `cognitive_cycle.py:151`: `reality_alignment.compute_alignment()` chiamato **senza argomenti**; la firma richiede `(input_text, embedding, question, answer, result)` → **TypeError sempre inghiottito**, `alignment` resta `None` in ogni ciclo. `_evaluator_ref` non è mai valorizzato con i dati reali dello step.

---

## I. RAGIONAMENTO & SIMULAZIONE

| Tipo | Realtà |
|---|---|
| DEDUCTION / INDUCTION / ANALOGY | retrieve di memoria + substring-match/euristiche (`reasoning_module`), confidenza scalata; nessuna inferenza logica vera |
| ABDUCTION | produce inferenze **vuote**: ontology=None, kg=None, procedural_memory=None (cognitive_router.py:1037-1070) |
| COUNTERFACTUAL | template deterministico con plausibilità coseno |
| PLANNING | **stub** — non usato |
| CAUSAL | euristiche su relazioni grafo |
| SIMULAZIONE | `simulation_engine` vs `simulation_module` duplicati; simulazione di scenari = retrieval + riorganizzazione memoria |
| MOTIVATION/DRIVES | presenti come moduli, aggancio debole al runtime |

**Duplicazioni in famiglia:** `reasoning_module` vs `reasoning_engine`; `simulation_module` vs `simulation_engine`; `reflection_module` vs `reflection_engine`; famiglie truth/coherence/knowledge_validation/knowledge_sufficiency/cognitive_validation; concept_formation/emergence/learning/merger/space/dynamic_concept_space/validator; ontology vs enhanced_knowledge_graph vs semantic_graph; 5 store di memoria; famiglia neural.

---

## J. CURIOSITÀ & LEARNING

- `curiosity_engine.py` **esiste ed è wired**: esplorazione guidata, novelty detection su memorie recenti, produce domande. (Unico motore motivazionale veramente collegato.)
- **Ma** le risposte alle domande di curiosità non tornano nel ciclo: nessun verificatore che misuri se l'esplorazione ha ridotto l'incertezza (loop curiosity→answer→curiosity assente).
- `curiosity_engine` e `prediction_engine` non dialogano (novelty ≠ prediction error).

---

## K. PERCEZIONE & LINGUAGGIO

- **Input:** testo (query /ask), file (import KACF), web (web_scanner reale). Nessun canale audio/video → il claim "multimodalità" nel backend non è supportato (il frontend ha Three.js per la visualizzazione, non percezione).
- **Embeddings:** reali (sentence-transformers). **Nessun LLM** per capire: tutto è matching vettoriale + euristiche → comprensione fragile su parafrasi/neologismi/ambiguità.

---

## L. SELF / IDENTITÀ / EMOTIVITÀ

- **Self-knowledge layer:** reale e wired (shortcut nel router, `classify_self_query`).
- **Identità:** `identity_evolution`, `self_model` presenti, uso marginale nel pipeline principale.
- **Emotività:** **ASSENTE nel backend** (`core/`). Il modulo affettivo (`aeon_core/affective/*`) esiste **solo nello stack parallelo non wired**. Il nome "AEON" e la documentazione evocano emozione/attenzione → il backend non le implementa.

---

## M. SCALABILITÀ

- Memoria in RAM, persistenza JSON su file (state_manager `persist`/`restore`). OK per KB/MB, collassante a scala reale.
- `MAX_BELIEFS=2000`, `_EMBED_CACHE` 500 → limiti espliciti (buoni come guardrail, ma anche tetto funzionale).
- Retrieval = confronto coseno lineare su tutti i chunk (niente ANN/index). `top_k` piccolo ma scan completo.
- Runtime tick ogni 30s con pruning/replay: costante ma a costo O(memoria) per tick.
- Frontend 3D: costi client, non verificati.

---

## N. TEST & AFFIDABILITÀ

- **739 test dichiarati** in `backend/tests`; suite CI **721 passati + 1 skip** (esclusi test_api/test_benchmark). Isolamento stato ora garantito dal fixture module-scoped `tests/conftest.py` (`_aeon_state_isolation` → `get_state().reset()`).
- **Buchi:** ~45 moduli core senza import nei test; `cognitive_fabric_modules.py` (238 LOC) zero riferimenti ovunque; **suite parallela** `/Users/g_dl/AEON/tests` (142 test, richiede `pip install -e .`) **non in CI** e usa `aeon_core` per `EthicalCore` → doppio mondo, doppio rischio deriva.
- Regressione da intervento 3: fix reale trovato (stopword imperativi mancanti in `narrative_builder.py:_extract_topic` → leak "Parlami Terra").

---

## O. DUPLICAZIONI & RIDONDANZA (sintesi)

1. `truth*`/`coherence*`/`knowledge_validation`/`knowledge_sufficiency`/`cognitive_validation`
2. `concept_formation`/`emergence`/`learning`/`merger`/`space`/`dynamic_concept_space`/`validator`
3. `simulation_engine` vs `simulation_module`
4. `reflection_engine` vs `reflection_module`
5. identità: 4+ file (self_model, identity, identity_evolution, self_knowledge)
6. famiglia neural (engine + neural_lm + associators)
7. ontology / enhanced_knowledge_graph / semantic_graph
8. 5 store di memoria con API parzialmente sovrapposte
9. **`backend/core` vs `aeon_core`**: il duplicato strutturale più costoso (stesso dominio, zero integrazione, packaging separato)

Rischio: fix a un modulo non propagato al gemello → derive comportamentali imprevedibili.

---

## P. SCIENTIFIC CLAIM AUDIT

| Claim (README/docs) | Verità verificata |
|---|---|
| "Non-LLM" | **Confermato** per generazione. MA è usato un **transformer** (sentence-transformers) per le embeddings → la dizione "senza modelli neurali" sarebbe falsa; "senza LLM generativi" è corretta |
| ~75.000 LOC, 87 engine, 150+ endpoint | **Parzialmente confermato**: backend ~52.700 LOC (core+api), 605 endpoint. Engine "87" non verificabile come conteggio canonico |
| Neuroni/plasticità/nascita-morte | **Parziale**: associazioni vettoriali + pruning soglia; niente apprendimento a gradiente/retroprop |
| "Evoluzione/adattiva" | **Parziale**: metriche che cambiano struttura, ma guida da input sintetici |
| "Multimodale" | **Falso** a backend (solo testo + import file + web) |
| "Emozioni/affetto" | **Falso** a backend (solo in aeon_core non wired) |
| "Predizione e correzione del mondo" | **Rotto** (world model passivo + compute_alignment dead) |
| "Auto-training/curiosità" | **Parziale**: meccanismo reale, dati sintetici |

**Giudizio:** i claim "quantitativi" sono grossomodo veri; i claim "qualitativi cognitivi" sono **sovrastimati rispetto al comportamento osservabile**.

---

## Q. SICUREZZA & OSSERVABILITÀ

- **Scansione web reale** (httpx+BeautifulSoup): contenuti esterni entrano in memoria con provenance; rischio prompt/content injection dentro le memorie richiamate dal pipeline. Filtri contenuti parziali (`_synthesize_answer` filtra solo pattern noti).
- **Code-exec**: `eval`/`exec`/`pickle` presenti nel codice — va verificato ogni call-site per path esposti via API.
- **CORS/middleware**: presenti; non verificati in profondità (scope).
- **Persistence**: JSON su file, senza encryption.
- **Observability**: pipeline_trace/retrieval_trace eccellenti; logging verso `/tmp/aeon-backend.log`; **6 route observatory rotte** (vedi sotto) → telemetria incompleta dall'API.
- **Endpoint rotti confermati** (`core/observatory.py`): `build_replay`, `compare_snapshots`, `explain_change`, `explain_cei_change`, `export_csv`, `export_json` → 404/500 nonostante esposti. `/aeon/explain` (state.py:944-951) è **canned**: confidence 0.75 hardcoded, reasoning_types `["deductive","causal"]` fissi.

---

## R. FAILURE MODES (tabella)

| Modo di guasto | Probabilità | Impatto | Evidenza |
|---|---|---|---|
| TypeError in compute_alignment (sempre) | 100% | Medio (align sempre None) | cognitive_cycle.py:151 |
| Runtime apprende da dati sintetici | 100% (default) | Alto (deriva irreale) | cognitive_runtime.py tick |
| ABDUCTION vuota | Alta | Medio (gap percepito) | router L1037-1070 |
| Endpoint observatory/explain rotti/canned | Alta | Basso (UX) | core/observatory.py, state.py |
| Comprehension fallisce su parafrasi | Alta | Medio | matching euristico |
| Suite parallela deriva senza CI | Alta | Alto (fiducia test) | /tests + aeon_core |
| Doppio stack deriva | Alta | Alto | core vs aeon_core |
| Scanner web → memoria iniettata | Media | Alto (integrità dati) | web_scanner.py |
| Retriever O(n) su memoria grande | Media (scala) | Alto (latenza) | coseno su tutti i chunk |
| Reset stato persiste solo su shutdown ordinato | Media | Medio | state_manager persist |

---

## S. RISCHI PRINCIPALI & MITIGAZIONI

1. **Doppia identità (core vs aeon_core)** → decisione architetturale: integrare o deprecare uno. 
2. **Dati sintetici nel runtime** → sostituire con predizioni/esperienze reali (prediction error dal feedback dell'utente o dal confronto con osservazioni).
3. **Ragionamento decorativo** → o si implementa inferenza vera minima (regole/graph-traversal con tracciabilità) o si ritira il claim.
4. **Buco di copertura test su 45 moduli** → target a campione sui moduli wired (curiosity, memory_of_change, self_knowledge).
5. **Injection via web** → sanitizzazione contenuti esterni prima della persistenza in memoria.

---

## T. QUICK WINS (basso sforzo, alto valore)

1. **Fix `compute_alignment()`**: passare i 5 argomenti reali (o degradare con guardia). 1 riga, sblocca l'allineamento.
2. **Chiudere il loop world model**: leggere `world_model.query()` nel confidence engine o nel reasoning per influenzare la confidenza → trasforma un logger in un componente consultato.
3. **Runtime con dati reali**: sostituire i placeholder `error=0.3/doubt=0.3` con metriche reali dell'ultimo step (`_last_prediction`, confidenza). Sblocca l'auto-training onesto.
4. **Riparare o disattivare le 6 route observatory rotte** (o marcarle `deprecated`).
5. **Sanitizzazione scanner web** prima di `store`.
6. **Far girare anche la suite parallela in CI** o deprecarla.

---

## U. CORE FIX (sforzo medio, valore architetturale)

1. **ABDUCTION**: passare ontology/kg/procedural_memory dal router; se non ci sono dati, restituire `no_inference` esplicito invece di output vuoto ingannevole.
2. **De-duplicazione prioritaria**: simmetria `*_engine`/`*_module`; un solo contratto per memory store.
3. **Prediction error → world model**: connettere PredictionEngine.output al world model e allineamento; chiudere il "ciclo predizione-correzione" che il README promette.
4. **Policy test**: 1 test per modulo wired come soglia minima di CI.

---

## V. DEFERRED (consigliato rimandare)

- Integrazione emotività (`aeon_core/affective`) nel backend — richiede primo una scelta di stack unico.
- PLANNING reale, LLM-lite o motori simbolici profondi — costoso, non necessario per l'uso corrente.
- ANN index per il retriever — necessario solo a scala.
- Refactor completo `aeon_core` vs `core` — decisione prima, poi lavoro.

---

## W. STRUTTURA DEL BACKLOG PROPOSTA

```
P0 (verità di sistema): compute_alignment, runtime reale, world-model loop
P1 (fiducia): test sui moduli wired, sanitize web, route rotte
P2 (architettura): de-duplicazione engine/module, scelta stack unico, CI unificata
P3 (visione): emotività, planning, inferenza vera, ANN
```

---

## X. WEAK POINTS RISOLTI (questa sessione) vs RIMANENTI

| Risolto | Verificato |
|---|---|
| `cognitive_cycle.step` non nel flusso /ask | step 5→6, mirror observatory = live (5=5) |
| Enum epistemiche non unificate | OBSERVATION + 'unknown' coerenti |
| Test contaminati da stato condiviso | conftest isolamento; 721 pass + 1 skip |
| Stopword imperative mancanti → leak "Parlami Terra" | `_extract_topic` corretto (parlami/raccontami/spiegami/descrivi/dimmi) |
| Lag di 1 step nel mirror osservatorio | snapshot+metrics spostati dopo `step_count += 1` |

**Rimanenti (sostanziali):** world model passivo, alignment dead, runtime sintetico, ragionamento euristico, doppio stack, ~45 moduli senza test, claims emotivi/multimodali non supportati.

---

## Y. SINTESI CRITICA — ELENCO DEFINITIVO DEI PUNTI DEBOLI

1. Il "ragionamento" è per lo più retrieval — il valore aggiunto percettivo è minimo.
2. Il ciclo di apprendimento dal mondo reale è rotto (world model non consultato; errori non retroiniettati).
3. Il runtime simula attività con input hardcoded.
4. Doppio stack (`core` vs `aeon_core`) con packaging e test separati.
5. Duplicazioni sistematiche in 9 famiglie.
6. ~45 moduli core senza test; suite parallela fuori CI.
7. Claims qualitativi (emozioni, multimodalità) non supportati dal backend.
8. 6 endpoint osservatorio rotti + /aeon/explain canned.
9. Scanner web senza sanitizzazione → memoria contaminabile.
10. Scale limitata da design (RAM + JSON + O(n) cosine).

---

## Z. FINAL VERDICT

**AEON è un sistema reale, consistente, ben tracciato e testato nelle fondamenta, che però promette più di ciò che il codice eroga.** Il valore osservabile oggi sta in: pipeline /ask deterministica e tracciabile, memoria strutturata con guardie epistemiche, embeddings reali, buona igiene dei test. Il divario principale è tra **narrativa (evoluzione, ragionamento, emozione)** e **comportamento (memoria + euristiche + template)**.

La direzione più sana non è aggiungere LLM né riscrivere: è **fare funzionare per davvero il ciclo che già esiste** (alignment, world model, predizione→errore→apprendimento), eliminare i duplicati e allineare i claim alla realtà.

### Le 10 domande finali

1. **Quale stack vive?** Si depreca `aeon_core` o lo si integra? (Risposta 1 = questa domanda)
2. **Il runtime deve allenarsi su dati reali o restare dimostrativo?** (decide P0-2)
3. **Il ragionamento deve diventare inferenza vera (regole/grafo) o è accettabile il retrieval con traccia?**
4. **Le emozioni/multimodalità sono un requisito o solo narrativa?**
5. **Quanta fiducia richiede la suite parallela (aeon_core) in CI?**
6. **Chi è il fruitore reale di /aeon/explain e delle route observatory?** (riparare vs rimuovere)
7. **Il contenuto web può entrare in memoria così com'è, o serve una policy di fiducia?**
8. **Scala target: KB, MB, GB di memoria?** (decide se serve ANN/DB)
9. **Il progetto punta a un prodotto utente finale o a un laboratorio di ricerca?** (cambia il peso dei P0)
10. **Budget per la rifattorizzazione: quante settimane/risorse?** (dimensiona P1/P2)

---

*Report generato in modalità READ-ONLY. Numeri verificati al 31-07-2026. Nessuna modifica apportata al codice durante l'audit.*

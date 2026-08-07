# Verifica Critica dell'Architettura AEON

## Metodologia

Analisi del codice sorgente per ogni affermazione presente nella documentazione `architettura-aeon.md`, mediante:
- Lettura diretta dei file
- Tracciamento delle chiamate (call graph)
- Verifica di istanziazione, invocazione e uso effettivo

---

## 1. Backend FastAPI

### FastAPI — main.py, lifecycle

| File | Linee | Ruolo |
|---|---|---|
| `backend/main.py` | 1–139 | Entry point FastAPI |

**Ciclo di vita (`lifespan`):**
```python
# main.py:81-99
async def lifespan(app):
    runtime_task = asyncio.create_task(gs.runtime.start())  # CognitiveRuntime
    scan_task = asyncio.create_task(scheduled_scan_loop())   # WebScanner
    save_task = asyncio.create_task(periodic_save_loop())    # persist ogni 3s
```

✅ **Confermato**: FastAPI avviato con `uvicorn main:app`, CORS configurato, router incluso, middleware rate-limit e error handling.

✅ **Confermato**: `CognitiveRuntime.start()` chiamato nel lifespan.

✅ **Confermato**: `periodic_save_loop()` chiama `gs.persist()` ogni 3 secondi.

### Router

Il `main.py` importa `from api.routes import router` e fa `app.include_router(router, prefix="/api/v1")`. Python risolve `api.routes` come il file `api/routes.py` (non il pacchetto `api/routes/`).

```python
# routes.py:4595 (ultime righe)
from api.routes.stream import router as stream_router
router.include_router(stream_router)
```

✅ **Confermato**: router monolitico + router modulari (incluso stream) sono tutti registrati sotto `/api/v1`.

---

## 2. AEONState e Stato Globale

### Istanza singleton

```python
# state_manager.py:725-729
STATE = AEONState()
def get_state() -> AEONState:
    return STATE
```

✅ **Confermato**: singleton a livello di modulo, creato al primo import.

### Caricamento stato

```python
# state_manager.py:358-396
def restore(self) -> bool:
    loaded = load_state(self.engine, self.memory, self.learning, ...)
```

✅ **Confermato**: chiamato in `routes.py:145` (`restored = _sm.restore()`).

### Salvataggio

```python
# state_manager.py:398-440
def persist(self) -> None:
    save_state(self.engine, self.memory, self.learning, ...)
```

✅ **Confermato**: chiamato da `periodic_save_loop` (main.py:72-78) ogni 3s, da `bg_persist` dopo `/ask`, e da `lifespan` allo shutdown.

### Sincronizzazione dei campi di stato

```python
# persistence.py:65
SAVE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "state.json")
```

✅ **Confermato**: `state.json` contiene l'intero stato serializzato. `_neuron_to_dict`, `_memory_to_dict` ecc. serializzano ogni oggetto.

### Stato: verdetto

| Affermazione | Verdetto | Note |
|---|---|---|
| AEONState singleton creato al boot | ✅ | `STATE = AEONState()` in state_manager.py:725 |
| restore() carica state.json | ✅ | `_sm.restore()` in routes.py:145 |
| persist() salva su disco | ✅ | `periodic_save_loop` ogni 3s, `bg_persist` dopo /ask |
| Reset funziona | ✅ | `_sm.reset()` preserva scanner e file parser |

---

## 3. CognitiveRuntime

### Avvio

```python
# main.py:83
runtime_task = asyncio.create_task(gs.runtime.start())
```

✅ **Confermato**: `start()` viene chiamato all'avvio del server.

### Cosa fa start()

```python
# cognitive_runtime.py:104-112
async def start(self):
    self._running = True
    self.phase = RuntimePhase.COLD
    self._tasks.append(asyncio.create_task(self._continuous_cycle()))
    self._tasks.append(asyncio.create_task(self._sleep_mode_manager()))
    self._tasks.append(asyncio.create_task(self._evolution_cycle()))
```

✅ **Confermato**: avvia 3 task asincroni concorrenti.

### Cosa fa _continuous_cycle()

```python
# cognitive_runtime.py:122-141
async def _continuous_cycle(self):
    while self._running:
        await self._tick()
        self._update_phase()
        await asyncio.sleep(max(0.1, self._cycle_interval - elapsed / 1000))
```

✅ **Confermato**: loop autonomo con tick ogni ~30s.

### Cosa fa _tick() e _run_tick_sync()

```python
# cognitive_runtime.py:156-218
async def _tick(self):
    await loop.run_in_executor(None, self._run_tick_sync, now, idle_signal)

def _run_tick_sync(self, now, idle_signal):
    if self.state.sleep_mode == SleepMode.ACTIVE:
        # attiva neuroni con item dalla memoria
    elif self.state.sleep_mode == SleepMode.CONSOLIDATION:
        # prune neuroni
    elif self.state.sleep_mode == SleepMode.REFLECTION:
        self._run_reflection_cycle(now)
    elif self.state.sleep_mode == SleepMode.LEARNING:
        self._run_learning_cycle(now)
```

🟡 **Parzialmente confermato**: il runtime effettivamente attiva neuroni, ma l'attivazione usa `engine._select_neurons` con `idle_signal` (vettore di zeri) — non c'è un vero input da elaborare. I dati con cui lavora sono campioni casuali dalla memoria.

### Cosa fa _evolution_cycle()

```python
# cognitive_runtime.py:289-298
async def _evolution_cycle(self):
    while self._running:
        await asyncio.sleep(60)
        # chiama _run_evolution_sync
```

✅ **Confermato**: esegue concept formation, reality alignment, neural plasticity, neural specialization ogni 60 secondi.

### Generazione eventi dal Runtime

```python
# cognitive_runtime.py — nessuna chiamata a event_bus.publish()
```

🔴 **Non implementato**: il `CognitiveRuntime` NON pubblica eventi sull'EventBus. Nonostante la doc dica "Il runtime pubblica eventi sul bus", l'analisi del codice mostra che `event_bus` non è mai referenziato nel runtime. I cambiamenti di fase, sleep mode, cycle count sono tracciati solo internamente nella struct `CognitiveCycleState`.

### Runtime: verdetto

| Affermazione | Verdetto | Note |
|---|---|---|
| Avviato all'avvio del server | ✅ | `gs.runtime.start()` in lifespan |
| Loop autonomi continui | ✅ | 3 asyncio task: continuous, sleep_manager, evolution |
| Task asincroni reali | ✅ | `asyncio.create_task` |
| Pianifica attività (sleep mode) | ✅ | `_sleep_mode_manager` cicla ACTIVE→CONSOLIDATION→REFLECTION→LEARNING |
| Attiva neuroni nella memoria | 🟡 | Solo con sample casuali dalla memoria, nessun input reale |
| Genera eventi sul bus | 🔴 | Nessuna `event_bus.publish()` nel runtime |

---

## 4. EventBus

### Creazione

```python
# state_manager.py — NON crea self.event_bus
```

🔴 **Non creato in AEONState**: l'EventBus non è istanziato nel costruttore di `AEONState`. Viene creato lazy in `stream.py:89-97`:

```python
def _get_sse_manager():
    event_bus = getattr(_sm, "event_bus", None)
    if event_bus is None:
        event_bus = EventBus()
        _sm.event_bus = event_bus  # attaccato ad AEONState al primo accesso
```

🟡 **Confermato**: esiste come attributo di `AEONState` ma solo se qualcuno ha chiamato `/stream/*` prima.

### Chi pubblica eventi?

Cercando `event_bus.publish` in tutto `backend/core/`:

| Modulo | Pubblica? | Parametro event_bus |
|---|---|---|
| `cognitive_fabric.py` | ✅ | Usa un `FabricEventBus` separato, non il bus principale |
| `experience_replay.py` | 🟠 | Accetta `event_bus` opzionale (default `None`) — mai istanziato in AEONState |
| `cognitive_learning_controller.py` | 🟠 | Accetta `event_bus` opzionale (default `None`) — mai istanziato in AEONState |
| `cognitive_router.py` | 🟠 | Accetta `event_bus` opzionale — mai istanziato in AEONState |
| `cognitive_runtime.py` | 🔴 | Nessuna publish |
| `cognitive_engine.py` | 🔴 | Nessuna publish |
| `reasoning_engine.py` | 🔴 | Nessuna publish |
| `learning_engine.py` | 🔴 | Nessuna publish |
| Tutti gli altri moduli | 🔴 | Nessuna publish |

🔴 **Risultato**: nessun modulo attivamente istanziato pubblica eventi sul bus principale.

### Chi si sottoscrive?

```python
# event_bus.py:135-145
def subscribe(self, event_type, source, handler):
```

🔴 **Nessuna chiamata a `subscribe()`** trovata in tutto il codice.

### Bridge

```python
# event_bus.py:178-179
def add_bridge(self, bridge_fn):
    self._bridges.append(bridge_fn)
```

✅ **Confermato**: chiamato da `SSEManager.start()` in `stream.py:34`.

### Bus interni (fabric, evolution, neural)

```python
# event_bus.py:100-102
self._fabric_bus = None
self._evolution_collector = None
self._neural_bus = None
```

I metodi `bind_fabric_bus()`, `bind_evolution_collector()`, `bind_neural_bus()` non sono mai chiamati.

🔴 **Mai collegati**: i tre bridge secondari restano `None`.

### EventBus: verdetto

| Affermazione | Verdetto | Note |
|---|---|---|
| EventBus creato | 🟡 | Solo lazy al primo accesso SSE |
| Moduli pubblicano eventi | 🔴 | Nessun modulo attivo pubblica |
| Moduli si sottoscrivono | 🔴 | Nessuna subscribe() in tutto il codice |
| Bridge SSE registrato | ✅ | SSEManager.add_bridge |
| Bridge Fabric | 🔴 | `_fabric_bus` mai collegato |
| Bridge Evolution | 🔴 | `_evolution_collector` mai collegato |
| Bridge Neural | 🔴 | `_neural_bus` mai collegato |

---

## 5. SSE Streaming

### SSEManager

```python
# stream.py:23-84
class SSEManager:
    def start(self):
        self._event_bus.add_bridge(self._bridge_handler)
    
    def _bridge_handler(self, event):
        # inoltra a tutte le code dei client SSE
        for cid, queue in _sse_clients.items():
            queue.put_nowait(msg)
```

✅ **Confermato**: il bridge handler riceve eventi dal bus e li inoltra ai client.

### Endpoint cognitivo

```python
# stream.py:101-114
@router.get("/stream/cognitive")
async def stream_cognitive(request):
    manager = _get_sse_manager()
    manager.start()
    return StreamingResponse(manager.stream_events(client_id), media_type="text/event-stream")
```

✅ **Confermato**: endpoint SSE funzionante.

### Endpoint state

```python
# stream.py:155-172
def _collect_full_state():
    gs = _sm
    return {
        "concepts": getattr(gs, "total_concepts", 0),  # NON da AEONState — questi attr NON esistono!
        "neurons": getattr(gs, "neuron_count", 0),      # NON esiste
        ...
    }
```

🔴 **Dati inesistenti**: i campi letti con `getattr(gs, ...)` NON sono attributi di `AEONState`. Esistono solo su `gs.state` (di tipo `SystemState`). Il risultato: **tutte le metriche tornano 0**.

Confronto con i campi reali in `AEONState`:
- `gs.total_concepts` ❌ non esiste → corretto è `gs.state.total_concepts`
- `gs.neuron_count` ❌ non esiste → corretto è `gs.engine` o `gs.state.neuron_count`
- `gs.average_confidence` ❌ non esiste → corretto è `gs.state.average_confidence`

🔴 **Bug critico**: `_collect_full_state()` restituisce solo zeri perché interroga attributi inesistenti su `AEONState`.

### Endpoint statistics

```python
# stream.py:123-136
@router.get("/stream/statistics")
async def stream_statistics():
    stats = event_bus.get_statistics()
```

✅ **Confermato**: statistiche reali dell'EventBus.

### SSE: verdetto

| Affermazione | Verdetto | Note |
|---|---|---|
| Stream riceve eventi dal bus | 🟡 | Il bridge è registrato, ma nessuno pubblica eventi |
| Frontend riceve dati reali | 🟠 | State endpoint restituisce solo zeri (bug) |
| Esiste polling di fallback | ✅ | `startPolling()` ogni 5s, `startStatsPolling()` ogni 3s |
| Dati simulati inviati | 🔴 | No, ma i dati reali sono tutti zero |
| Endpoint state funzionante | 🔴 | Bug: attributi sbagliati → sempre 0 |

---

## 6. Memoria

### Memoria episodica (EvolutionaryMemory)

```python
# _ask_sync (routes.py:456)
memory.store_experience(analysis, answer, confidence, error)
```

✅ **Confermato**: chiamata durante ogni richiesta `/ask`.

```python
# _ask_sync (routes.py:382)
memory_items = memory.retrieve(embedding, top_k=5)
```

✅ **Confermato**: lettura durante ogni richiesta `/ask`.

### Memoria procedurale (ProceduralMemory)

```python
# Instanziata in state_manager.py:143
self.procedural_memory = ProceduralMemory(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzata**: nessuna chiamata a `procedural_memory` in routes.py o nei moduli attivi.

### Memoria semantica (EnhancedKnowledgeGraph)

```python
# Instanziata in state_manager.py:142
self.knowledge_graph = EnhancedKnowledgeGraph()
```

🔴 **Mai utilizzata**: il grafo è istanziato ma nessuna operazione di scrittura/lettura avviene in routes.py.

### Memoria autobiografica (IdentityModule, NarrativeIdentity)

```python
# identity.update() in routes.py:480
identity.update(embedding, error, change_decision["magnitude"])
```

🟡 **Parzialmente**: `IdentityModule.update()` è chiamato ma non è chiaro se implementi una vera memoria autobiografica. `NarrativeIdentity` non è mai chiamato in routes.py.

### Memoria: verdetto

| Memoria | Scrittura | Lettura | Verdetto |
|---|---|---|---|
| Episodica (EvolutionaryMemory) | routes.py:456 | routes.py:382 | ✅ Operativa |
| Procedurale (ProceduralMemory) | — | — | 🔴 Istanz. ma mai usata |
| Semantica (EnhancedKnowledgeGraph) | — | — | 🔴 Istanz. ma mai usata |
| Autobiografica (IdentityModule) | routes.py:480 | — | 🟡 Parziale |
| NarrativeIdentity | — | — | 🔴 Istanz. ma mai usata |

---

## 7. Motore di Ragionamento

### ReasoningEngine (quello con embed_fn)

```python
# Instanziato in state_manager.py:145
self.reasoning_engine = ReasoningEngine(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzato**: `reasoning_engine` non è mai chiamato in routes.py.

### ReasoningModule (quello senza embed_fn)

```python
# Instanziato in state_manager.py:117
self.reasoning = ReasoningModule(self.memory, embed_fn=self.engine.embed_text)
```

✅ **Chiamato in _ask_sync (routes.py:400-411):**
```python
reasoning_output = reasoning.deduce(premises or [q], q)
reasoning_output = reasoning.analogize(q, "creative scenario")
reasoning_output = reasoning.induce([q])
```

### CausalReasoning

```python
# backend/core/causal_reasoning/ — directory presente
```

⚪ **Non verificabile**: il modulo esiste come pacchetto, ma non è importato in `state_manager.py` né in routes.py.

### Counterfactual

🔴 **Non integrato**: presente solo in `aeon_core/counterfactual/`, che non è importato dal backend.

### OntologyEngine

```python
# Instanziato in state_manager.py:141
self.ontology = OntologyEngine(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzato**: `ontology` non è mai chiamato in routes.py.

### CoherenceEngine

```python
# Instanziato in state_manager.py:138
self.coherence_engine = CoherenceEngine()
```

🔴 **Mai utilizzato**: nessuna chiamata a `coherence_engine` in routes.py.

### TruthEngine

```python
# Instanziato in state_manager.py:137
self.truth_engine = TruthEngine()
```

🔴 **Mai utilizzato**: nessuna chiamata a `truth_engine` in routes.py.

### CognitiveOrchestratorV2

```python
# Instanziato in _shared.py:37-49
orchestrator_v2 = CognitiveOrchestratorV2(engine, memory, ontology, ...)
```

🔴 **Mai utilizzato**: nonostante sia importato in 8 route files, `orchestrator_v2.some_method()` non è mai chiamato in nessuno di essi.

### CognitiveResponseEngine

```python
# Instanziato in _shared.py:36
cre = CognitiveResponseEngine()
```

🔴 **Mai utilizzato**: `cre.build()` non è mai chiamato.

### Ragionamento: verdetto

| Componente | Verdetto | Note |
|---|---|---|
| ReasoningEngine | 🔴 | Istanz. ma mai usato |
| ReasoningModule.deduce/induce/analogize | ✅ | Chiamato in _ask_sync |
| CausalReasoning | ⚪ | Pacchetto presente, non integrato |
| Counterfactual | 🔴 | Solo in aeon_core, non collegato |
| OntologyEngine | 🔴 | Istanz. ma mai usato |
| CoherenceEngine | 🔴 | Istanz. ma mai usato |
| TruthEngine | 🔴 | Istanz. ma mai usato |
| CognitiveOrchestratorV2 | 🔴 | Istanz. ma mai chiamato |
| CognitiveResponseEngine | 🔴 | Istanz. ma mai chiamato |

---

## 8. Apprendimento e Motivazione

### LearningEngine

```python
# Instanziato in state_manager.py:103
self.learning = LearningEngine(self.engine, self.memory)
```

✅ **Confermato**: chiamato in _ask_sync (routes.py:457):
```python
learning.process_learning(analysis, answer, confidence, error)
```

### ExperienceReplay

```python
# Non istanziato in AEONState
experience_replay = getattr(_sm, 'experience_replay', None)  # → None
```

🔴 **Mai integrato**.

### NeuralPlasticityEngine

```python
# Instanziato in state_manager.py:206
self.neural_plasticity = NeuralPlasticityEngine()
```

✅ **Confermato**: chiamato in `_run_evolution_sync()` (cognitive_runtime.py:349-353):
```python
self._neural_plasticity.create_connections(self._engine_ref.neurons)
self._neural_plasticity.prune_connections(self._engine_ref.neurons)
```

### ConceptFormationEngine

```python
# Instanziato in state_manager.py:195
self.concept_formation = ConceptFormationEngine(embed_fn=self.engine.embed_text)
```

✅ **Confermato**: chiamato in `_run_evolution_sync()` (cognitive_runtime.py:312-313).

### GoalGenerator

```python
# Instanziato in state_manager.py:312
self.goal_generator = GoalGenerator(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzato**: `goal_generator` non è mai chiamato. Il sistema usa invece `goal_manager`.

### GoalManager

```python
# Instanziato in state_manager.py:126
self.goal_manager = GoalManager()
```

✅ **Confermato**: chiamato in _ask_sync (routes.py:516-519).

### CuriosityEngine

```python
# Instanziato in state_manager.py:128
self.curiosity_engine = CuriosityEngine(self.memory, embed_fn=self.engine.embed_text)
```

✅ **Confermato**: chiamato in _ask_sync (routes.py:505-514) e in cognitive_runtime.py.

### Apprendimento e Motivazione: verdetto

| Componente | Verdetto | Note |
|---|---|---|
| LearningEngine | ✅ | Usato in _ask_sync |
| ExperienceReplay | 🔴 | Non istanziato |
| NeuralPlasticityEngine | ✅ | Usato in evolution_cycle |
| ConceptFormationEngine | ✅ | Usato in evolution_cycle |
| GoalGenerator | 🔴 | Istanz. ma mai usato |
| GoalManager | ✅ | Usato in _ask_sync |
| CuriosityEngine | ✅ | Usato in _ask_sync e runtime |
| MotivationModule | ✅ | Usato in _ask_sync |

---

## 9. Sistema Neurale e Formazione dei Concetti

### NeuralPlasticityEngine ✅ (vedi sopra)

### NeuralSpecializationEngine

```python
# Instanziato in state_manager.py:203
self.neural_specialization = NeuralSpecializationEngine(n_dims=self.engine.n_dims)
```

✅ **Confermato**: chiamato in `_run_evolution_sync()` (cognitive_runtime.py:355-382).

### NeuralPopulationEngine

```python
# Instanziato in state_manager.py:207
self.neural_population = NeuralPopulationEngine(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzato**: `neural_population` non è mai chiamato in routes.py o cognitive_runtime.py.

### ConceptSpaceEngine

```python
# Instanziato in state_manager.py:211
self.concept_space_engine = ConceptSpaceEngine(embed_fn=self.engine.embed_text)
```

🔴 **Mai utilizzato**: nessuna chiamata a `concept_space_engine`.

### ConceptFormationEngine ✅ (vedi sopra, usato dal runtime)

### Sistema Neurale: verdetto

| Componente | Verdetto | Note |
|---|---|---|
| NeuralPlasticityEngine | ✅ | Usato in evolution_cycle |
| NeuralSpecializationEngine | ✅ | Usato in evolution_cycle |
| NeuralPopulationEngine | 🔴 | Istanz. ma mai usato |
| ConceptSpaceEngine | 🔴 | Istanz. ma mai usato |
| ConceptFormationEngine | ✅ | Usato in evolution_cycle |
| ConceptEmergenceEngine | 🔴 | Istanz. ma mai usato |
| DynamicConceptSpace | 🔴 | Istanz. ma mai usato |

---

## 10. Moduli non Integrati in AEONState

I seguenti componenti sono referenziati in `_shared.py` tramite `getattr(_sm, 'xxx', None)` ma **NON** sono attributi di AEONState:

| Modulo | getattr | Risultato |
|---|---|---|
| `kacf_engine` | `getattr(_sm, 'kacf_engine', None)` | `None` |
| `kacf_orchestrator` | `getattr(_sm, 'kacf_orchestrator', None)` | `None` |
| `acef_engine` | `getattr(_sm, 'acef_engine', None)` | `None` |
| `cmc` | `getattr(_sm, 'cmc', None)` | `None` |
| `fabric` | `getattr(_sm, 'fabric', None)` | `None` |
| `fabric_runtime` | `getattr(_sm, 'fabric_runtime', None)` | `None` |
| `services` | `getattr(_sm, 'services', None)` | `None` |
| `learning_controller` | `getattr(_sm, 'learning_controller', None)` | `None` |
| `reflection_engine` | `getattr(_sm, 'reflection_engine', None)` | `None` |
| `experience_replay` | `getattr(_sm, 'experience_replay', None)` | `None` |
| `state_analyzer` | `getattr(_sm, 'state_analyzer', None)` | `None` |
| `sufficiency_engine` | `getattr(_sm, 'sufficiency_engine', None)` | `None` |
| `cognitive_router` | `getattr(_sm, 'cognitive_router', None)` | `None` |
| `intent_classifier` | `getattr(_sm, 'intent_classifier', None)` | `None` |
| `query_normalizer` | `getattr(_sm, 'query_normalizer', None)` | `None` |

🔴 **15 moduli dichiarati ma non istanziati**: nessuno di questi è mai creabile perché mancano in `AEONState.__init__()`.

---

## 11. Frontend

### Zustand Store

```typescript
// stores/cognitiveStore.ts
export const useCognitiveStore = create<CognitiveStore>((set, get) => ({
  events: [],
  metrics: DEFAULT_METRICS,  // tutto 0
  connected: false,
  eventBus: null,
  debugMode: false,
}));
```

✅ **Confermato**: store funzionante. Tutti i dati partono da 0.

### Da dove arrivano i dati?

1. **SSE stream** (`/stream/cognitive`): se arriva un evento, `addEvent()` aggiorna metriche e timeline
2. **Polling state** (`/stream/state`): `setMetrics()` aggiorna le metriche — **ma attualmente restituisce sempre 0** (bug)
3. **Polling statistics** (`/stream/statistics`): `setEventBus()` aggiorna — funziona
4. **Inject test event** (`/stream/inject`): pubblica un evento sul bus (funziona)

### Componenti — cosa mostrano?

| Componente | Fonte dati | Dati reali? |
|---|---|---|
| LiveDashboard | `metrics` da Zustand | 🟠 Zeri (bug state endpoint) |
| CognitiveTimeline | `events` + `timeline` | 🟠 Solo eventi inject |
| EventBusMonitor | `eventBus` da Zustand | ✅ Statistiche reali |
| DebugOverlay | `events`, `metrics`, `eventBus` | 🟠 Misto |
| SystemMonitor | store combinato | 🟠 Metriche a zero |
| AeonCognitiveStatusBar | `useAeonCognitiveState` → store | 🟠 Zeri |

### Frontend: verdetto

| Affermazione | Verdetto | Note |
|---|---|---|
| Zustand single source of truth | ✅ | Implementato correttamente |
| SSE client connesso | ✅ | EventSource verso stream/cognitive |
| Polling fallback | ✅ | 5s /stream/state, 3s /stream/statistics |
| Dashboard mostra dati reali | 🟠 | Metrics sono 0 (bug backend) |
| Timeline mostra eventi reali | 🟠 | Solo eventi inject |
| DebugOverlay funzionante | ✅ | Attivabile Alt+Shift+D |

---

## 12. Riutilizzo di `aeon_core`

🔴 **`aeon_core` non è mai importato dal backend.** La grep su `from aeon_core` e `import aeon_core` in tutto `backend/` non ha prodotto risultati.

La libreria `aeon_core/` è un progetto standalone che non è collegato al backend in esecuzione. I modelli lì contenuti (executive, neural, memory, belief, reasoning, ecc.) hanno duplicati o equivalenti in `backend/core/`.

---

## 13. Codice Morto e Duplicazioni

### Moduli mai utilizzati (istanziati ma mai chiamati)

| Modulo | Creato in | Mai chiamato in |
|---|---|---|
| `ProceduralMemory` | state_manager.py:143 | routes.py, cognitive_runtime.py |
| `EnhancedKnowledgeGraph` | state_manager.py:142 | routes.py, cognitive_runtime.py |
| `OntologyEngine` | state_manager.py:141 | routes.py, cognitive_runtime.py |
| `ReasoningEngine` | state_manager.py:145 | routes.py, cognitive_runtime.py |
| `AttentionMechanism` | state_manager.py:146 | routes.py, cognitive_runtime.py |
| `SimulationEngine` | state_manager.py:147 | routes.py, cognitive_runtime.py |
| `TruthEngine` | state_manager.py:137 | routes.py |
| `CoherenceEngine` | state_manager.py:138 | routes.py |
| `StabilityEngine` | state_manager.py:135 | routes.py |
| `MaturityEngine` | state_manager.py:136 | routes.py |
| `KnowledgeValidationEngine` | state_manager.py:132 | routes.py |
| `InternalThoughtEngine` | state_manager.py:231 | routes.py |
| `NeuralPopulationEngine` | state_manager.py:207 | routes.py |
| `ConceptSpaceEngine` | state_manager.py:211 | routes.py |
| `ConceptEmergenceEngine` | state_manager.py:179 | routes.py |
| `DynamicConceptSpace` | state_manager.py:182 | routes.py |
| `CognitiveBootstrapEngine` | state_manager.py:220 | routes.py |
| `SnapshotLineageEngine` | state_manager.py:221 | routes.py |
| `CognitiveCapabilityEngine` | state_manager.py:222 | routes.py |
| `IdentityEvolutionEngine` | state_manager.py:219 | routes.py |
| `LanguageEvolutionEngine` | state_manager.py:214 | routes.py |
| `SelfOrganizationEngine` | state_manager.py:215 | routes.py |
| `CollectiveIntelligence` | state_manager.py:216 | routes.py |
| `GrammarEngine` | state_manager.py:223 | routes.py |
| `CreativeSynthesis` | state_manager.py:314 | routes.py |
| `SocialCognition` | state_manager.py:315 | routes.py |
| `CognitiveEconomy` | state_manager.py:317 | routes.py |
| `GlobalWorkspace` | state_manager.py:318 | routes.py |
| `GoalGenerator` | state_manager.py:312 | routes.py (usa GoalManager invece) |
| `ExecutiveDecisionEngine` | state_manager.py:313 | routes.py |
| `MetaCognitiveMonitor` | state_manager.py:310 | routes.py |
| `ValueSystem` | state_manager.py:311 | routes.py |
| `MetaLearningEngine` | state_manager.py:185 | routes.py |
| `EvolutionController` | state_manager.py:186 | routes.py |
| `KnowledgeGenerationEngine` | state_manager.py:187 | routes.py |

### Router duplicati

Il router monolitico `api/routes.py` (4595 righe) e i router modulari in `api/routes/` condividono molte route. Gli handler modulari in routes/ non sono mai chiamati dal monolitico (che usa le proprie versioni in-line).

### Duplicazione aeon_core/ vs backend/core/

| Modulo in aeon_core | Equivalente in backend/core |
|---|---|
| `executive/executive_controller.py` | `cognitive_engine.py` + ragionamento |
| `neural/` | `neural_*.py` |
| `memory/memory_system.py` | `evolutionary_memory.py` + `local_memory.py` |
| `reasoning/inference_engine.py` | `reasoning_engine.py` + `reasoning_module.py` |
| `learning/learning_engine.py` | `learning_engine.py` |
| Molti altri | Nessuna corrispondenza |

---

## 14. Flusso Reale di una Richiesta `/ask`

Call graph tracciato dal codice:

```
Utente
  ↓ POST /api/v1/ask
routes.py:298  ask(request)
  ↓ run_in_executor
routes.py:372  _ask_sync(q, ctx, use_neural_lm)
  ├── engine.embed_text(q)                     → CognitiveEngine.embed_text
  ├── memory.retrieve(embedding, top_k=5)      → EvolutionaryMemory.retrieve
  ├── engine.process_question(embedding)        → CognitiveEngine.process_question → _select_neurons → neuron.activate
  ├── engine.update_neuron_specializations(...) → CognitiveEngine.update_neuron_specializations
  ├── reasoning.deduce/induce/analogize         → ReasoningModule
  ├── simulation.simulate                       → SimulationModule
  ├── curiosity_engine.*                        → CuriosityEngine
  ├── engine.generate_response_structured       → CognitiveEngine.generate_response
  │     ├── NeuralLM.generate (se neural_lm=True) → NeuralLM (template-based)
  │     └── _synthesize_answer                   → CognitiveEngine._synthesize_answer (template)
  ├── evaluator.evaluate_full                   → ErrorEvaluator
  ├── memory.store_experience                   → EvolutionaryMemory
  ├── learning.process_learning                 → LearningEngine
  ├── meta.compute_stress / decide_change       → MetaNetwork
  ├── engine.learn_from_experience              → CognitiveEngine (crea nuovi neuroni)
  ├── engine.prune_weak_neurons                 → CognitiveEngine
  ├── engine.adapt_connections                  → CognitiveEngine
  ├── identity.update                           → IdentityModule
  ├── exploration.compute_exploration           → ExplorationModule
  ├── progression.compute_from_metrics          → ProgressionModule
  ├── autonomy.update                           → AutonomyModule
  ├── self_model.update                         → SelfModel
  ├── curiosity_engine.compute_curiosity        → CuriosityEngine
  ├── goal_manager.derive_goals_from_experience → GoalManager
  ├── motivation.update_drives                  → MotivationModule
  └── orchestrator.synthesize                   → SynthesisOrchestrator
  ↓
background_tasks.add_task(bg_persist)           → AEONState.persist → save_state
  ↓
Risultato al chiamante
```

❌ **NON presenti nel flusso**:
- EventBus.publish
- ReasoningEngine (solo ReasoningModule)
- CausalReasoning
- CoherenceEngine / TruthEngine
- OntologyEngine
- ProceduralMemory / KnowledgeGraph
- CognitiveOrchestratorV2
- CognitiveResponseEngine

---

## 15. Tabella Riassuntiva Finale

| Componente | Dichiarato | Implementato | Utilizzato | Stato |
|---|---|---|---|---|
| **Backend** | | | | |
| FastAPI server | ✔ | ✔ | ✔ | Completamente operativo |
| Router monolitico (routes.py) | ✔ | ✔ | ✔ | Completamente operativo |
| Router modulari | ✔ | ✔ | 🟡 Solo stream.py usato | Parzialmente operativo |
| Middleware CORS/rate-limit | ✔ | ✔ | ✔ | Completamente operativo |
| Lifecycle (lifespan) | ✔ | ✔ | ✔ | Completamente operativo |
| **Stato** | | | | |
| AEONState singleton | ✔ | ✔ | ✔ | Completamente operativo |
| Persistenza (state.json) | ✔ | ✔ | ✔ | Completamente operativo |
| Restore da disco | ✔ | ✔ | ✔ | Completamente operativo |
| Reset | ✔ | ✔ | ✔ | Completamente operativo |
| **CognitiveRuntime** | | | | |
| Avviato al boot | ✔ | ✔ | ✔ | Completamente operativo |
| Loop autonomo (continuous_cycle) | ✔ | ✔ | ✔ | Completamente operativo |
| Sleep mode manager | ✔ | ✔ | ✔ | Completamente operativo |
| Evolution cycle | ✔ | ✔ | ✔ | Completamente operativo |
| Pubblica eventi sul bus | ✖ | ❌ | ❌ | Non implementato |
| **EventBus** | | | | |
| EventBus creato | ✔ | ✔ | 🟡 Solo lazy | Parzialmente operativo |
| Moduli pubblicano eventi | ✔ | ❌ | ❌ | Solo infrastruttura |
| Moduli si sottoscrivono | ✔ | ❌ | ❌ | Solo infrastruttura |
| Bridge Fabric | ✔ | ❌ | ❌ | Placeholder |
| Bridge Evolution | ✔ | ❌ | ❌ | Placeholder |
| Bridge Neural | ✔ | ❌ | ❌ | Placeholder |
| **SSE Streaming** | | | | |
| SSEManager | ✔ | ✔ | ✔ | Completamente operativo |
| /stream/cognitive endpoint | ✔ | ✔ | ✔ | Completamente operativo |
| /stream/state endpoint | ✔ | ✔ (bug) | ✔ | **BUG: metriche sempre 0** |
| /stream/statistics endpoint | ✔ | ✔ | ✔ | Completamente operativo |
| /stream/inject endpoint | ✔ | ✔ | ✔ | Completamente operativo |
| **Memoria** | | | | |
| Episodica (EvolutionaryMemory) | ✔ | ✔ | ✔ | Completamente operativo |
| Procedurale (ProceduralMemory) | ✔ | ✔ | ❌ | Non utilizzato |
| Semantica (KnowledgeGraph) | ✔ | ✔ | ❌ | Non utilizzato |
| Autobiografica (IdentityModule) | ✔ | ✔ | 🟡 Parziale | Parzialmente operativo |
| NarrativeIdentity | ✔ | ✔ | ❌ | Non utilizzato |
| **Ragionamento** | | | | |
| ReasoningEngine | ✔ | ✔ | ❌ | Non utilizzato |
| ReasoningModule | ✔ | ✔ | ✔ | Completamente operativo |
| CausalReasoning | ✔ | ✔ | ❌ | Non integrato |
| Counterfactual | ✔ | ✔ (solo aeon_core) | ❌ | Non integrato |
| OntologyEngine | ✔ | ✔ | ❌ | Non utilizzato |
| CoherenceEngine | ✔ | ✔ | ❌ | Non utilizzato |
| TruthEngine | ✔ | ✔ | ❌ | Non utilizzato |
| CognitiveOrchestratorV2 | ✔ | ✔ | ❌ | Non utilizzato |
| CognitiveResponseEngine | ✔ | ✔ | ❌ | Non utilizzato |
| **Apprendimento** | | | | |
| LearningEngine | ✔ | ✔ | ✔ | Completamente operativo |
| ExperienceReplay | ✔ | ❌ | ❌ | Placeholder |
| NeuralPlasticityEngine | ✔ | ✔ | ✔ | Completamente operativo |
| NeuralSpecializationEngine | ✔ | ✔ | ✔ | Completamente operativo |
| ConceptFormationEngine | ✔ | ✔ | ✔ | Completamente operativo |
| GoalGenerator | ✔ | ✔ | ❌ | Non utilizzato |
| GoalManager | ✔ | ✔ | ✔ | Completamente operativo |
| CuriosityEngine | ✔ | ✔ | ✔ | Completamente operativo |
| MotivationModule | ✔ | ✔ | ✔ | Completamente operativo |
| **Frontend** | | | | |
| Zustand store | ✔ | ✔ | ✔ | Completamente operativo |
| SSE client (aeonStream) | ✔ | ✔ | ✔ | Completamente operativo |
| LiveDashboard | ✔ | ✔ | 🟠 Metriche a zero | Parzialmente operativo |
| CognitiveTimeline | ✔ | ✔ | 🟠 Solo inject | Parzialmente operativo |
| EventBusMonitor | ✔ | ✔ | ✔ | Completamente operativo |
| SystemMonitor | ✔ | ✔ | 🟠 Metriche a zero | Parzialmente operativo |
| DebugOverlay | ✔ | ✔ | ✔ | Completamente operativo |
| AeonCognitiveStatusBar | ✔ | ✔ | 🟠 Zeri | Parzialmente operativo |
| **Infrastruttura** | | | | |
| `aeon_core` libreria standalone | ✔ | ✔ | ❌ | Non utilizzato dal backend |
| `aeon_api` server standalone | ✔ | ✔ | ❌ | Indipendente |
| Test backend | ✔ | ✔ | 🟡 Parziale | Parzialmente operativo |
| Test integrazione | ✔ | ✔ | 🟡 Parziale | Parzialmente operativo |

---

## 16. Conclusioni

### Problematiche critiche emerse

1. **🔴 `_collect_full_state()` in `stream.py` restituisce sempre 0** perché usa `getattr(gs, "total_concepts", 0)` invece di accedere a `gs.state.total_concepts`, `gs.state.neuron_count`, ecc. Tutti i campi tornano 0, rendendo inutili i dashboard.

2. **🔴 L'EventBus non ha publisher**: nessun modulo attivo pubblica eventi. L'unico modo per vedere eventi nel frontend è tramite l'endpoint `/stream/inject`.

3. **🔴 CognitiveRuntime non pubblica eventi**: nonostante sia documentato, il runtime non chiama mai `event_bus.publish()`.

4. **🔴 15 moduli in _shared.py non esistono**: `getattr(_sm, 'xxx', None)` restituisce `None` per kacf_engine, fabric, learning_controller, ecc.

5. **🔴 ~35 moduli istanziati ma mai utilizzati**: il costruttore di `AEONState` crea decine di oggetti che non vengono mai chiamati.

6. **🔴 Duplicazione aeon_core/backend/core**: due implementazioni parallele di memoria, ragionamento, apprendimento.

### Problematiche medie

7. **🟡 CognitiveOrchestratorV2 e CognitiveResponseEngine**: istanziati in _shared.py ma mai invocati.

8. **🟡 NeuralLM template-based**: non è un vero linguaggio neurale, ma un generatore basato su pattern regex e frasi precostruite.

### Cosa funziona realmente

1. ✅ FastAPI con lifecycle, CORS, rate-limit, router
2. ✅ `/ask` endpoint con pipeline completa (embedding → memoria → neuroni → risposta → apprendimento)
3. ✅ CognitiveRuntime con 3 cicli asincroni (continuous, sleep, evolution)
4. ✅ Persistenza su state.json ogni 3 secondi
5. ✅ SSE endpoint (/stream/cognitive, /stream/statistics, /stream/inject)
6. ✅ EvolutionaryMemory (lettura/scrittura) — il cuore del sistema
7. ✅ ReasoningModule (deduce, induce, analogize)
8. ✅ CognitiveEngine (neuroni, embedding, apprendimento)
9. ✅ LearningEngine, CuriosityEngine, GoalManager, MotivationModule
10. ✅ Frontend Zustand store + SSE client + componenti (con metriche a 0)

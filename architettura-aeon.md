# Architettura e Funzionamento della Piattaforma AEON

## 1. Visione generale della piattaforma

AEON è un sistema cognitivo artificiale evolutivo composto da componenti computazionali, reti neurali specializzate e sistemi di memoria cooperanti. Non è un LLM e non usa un modello linguistico generativo per la propria cognizione. Mantiene uno stato persistente, elabora stimoli attraverso un ciclo cognitivo strutturato, pubblica eventi interni su un bus asincrono e si evolve mantenendo continuità, provenienza e controllo della conoscenza.

La piattaforma si compone di un backend in Python basato su FastAPI, un frontend in Next.js con TypeScript e Tailwind CSS, una libreria Python standalone (aeon_core) che incapsula i modelli cognitivi fondamentali, e un'API leggera aggiuntiva per esposizione semplificata. L'architettura è pensata per essere modulare, osservabile e persistente, con un flusso di elaborazione che parte dall'input utente e termina con la persistenza su disco dello stato cognitivo aggiornato.

## 2. Architettura complessiva

L'architettura di AEON segue un modello a strati con comunicazione event-driven:

```
┌────────────────────────────────────────────────────────┐
│                    Frontend (Next.js)                   │
│  Zustand Store ← SSE Client ← HTTP Polling ← WebSocket │
└────────────────────────┬───────────────────────────────┘
                         │ HTTP / SSE
                         ▼
┌────────────────────────────────────────────────────────┐
│                  Backend FastAPI (8000)                  │
│  Router Monolitico │ Router Modulari │ SSE Endpoint     │
└────────────────────────┬───────────────────────────────┘
                         │ Chiamate interne
                         ▼
┌────────────────────────────────────────────────────────┐
│                  Core Cognitivo (core/)                  │
│  CognitiveEngine │ ReasoningEngine │ Memory Systems     │
│  EventBus │ GlobalWorkspace │ GoalGenerator │ ...       │
└────────────────────────┬───────────────────────────────┘
                         │ Publish / Subscribe
                         ▼
┌────────────────────────────────────────────────────────┐
│              EventBus → SSE Bridge (stream.py)          │
│  SSEManager → connessioni HTTP persistenti              │
└────────────────────────────────────────────────────────┘
```

Ogni strato ha responsabilità distinte e comunica con gli strati adiacenti attraverso interfacce ben definite. Il frontend si collega al backend unicamente via HTTP (REST + SSE). Il backend espone API verso l'esterno e orchestra il core cognitivo internamente. Il core cognitivo opera come insieme di moduli cooperanti, scambiando eventi asincroni tramite EventBus.

## 3. Backend FastAPI

Il backend risiede in `backend/` ed è un'applicazione FastAPI avviata da `main.py`. Il server utilizza uvicorn come ASGI server su porta 8000, con CORS abilitato per permettere le chiamate dal frontend in sviluppo.

Il `main.py` gestisce il ciclo di vita dell'applicazione attraverso un context manager asincrono (`@asynccontextmanager`). All'avvio:

1. Inizializza il sistema di logging.
2. Carica lo stato globale attraverso `get_state()`.
3. Registra i router (sia il router monolitico `routes.py` sia i router modulari in `routes/`).
4. Avvia il `CognitiveRuntime`, che esegue il ciclo di vita continuo della coscienza artificiale.
5. Monta eventuali middleware (CORS, compressione, ecc.).

Allo spegnimento, salva lo stato su `state.json` e arresta il runtime.

### 3.1 Gestione del ciclo di vita

Il `CognitiveRuntime` (`core/cognitive_runtime.py`) agisce come orchestratore principale. Avvia un loop asincrono che attraversa fasi consecutive (cold phase, learning phase, evolution phase, ecc.), ciascuna delle quali attiva specifici sottosistemi cognitivi. Il runtime rimane attivo per tutta la durata del server, alimentando il sistema anche in assenza di input utente.

## 4. API e Routing

Il backend espone oltre 140 endpoint REST organizzati in due modalità di routing:

### 4.1 Router monolitico

`api/routes.py` è il router storico, contenente tutti gli endpoint definiti direttamente come funzioni del router. Include handler per:

- Stato del sistema (`/api/v1/state`)
- Richieste cognitive (`/api/v1/ask`)
- Gestione file e upload (`/api/v1/files`, `/api/v1/files/upload-batch`)
- Memoria, apprendimento, evoluzione
- Ontologia, KACF, algebra cognitiva
- Osservatorio (monitoraggio interno)
- Bootstrap, identità, lineage, capabilities
- Snapshots dello stato

Questo file, cresciuto fino a oltre 4500 linee, contiene la maggior parte della logica di esposizione API.

### 4.2 Router modulari

`api/routes/__init__.py` combina 24 sub-router specializzati, ciascuno in un file separato all'interno della directory `routes/`. Ogni sub-router gestisce un dominio specifico:

| Sub-router | Dominio | Endpoint principali |
|---|---|---|
| `ask.py` | Interazione cognitiva | POST /ask, /reasoning, /reflect |
| `state.py` | Stato del sistema | GET /state, /metrics |
| `language.py` | Elaborazione linguistica | /language/acquisition, /language/evolution |
| `evolution.py` | Evoluzione cognitiva | /evolution/status, /evolution/trigger |
| `memory.py` | Operazioni sulla memoria | /memory/recall, /memory/consolidate |
| `learning.py` | Apprendimento | /learning/status, /learning/curriculum |
| `stream.py` | Streaming SSE | /stream/cognitive, /stream/state, /stream/statistics, /stream/inject |
| `bootstrap.py` | Inizializzazione | /bootstrap/status, /bootstrap/run |
| `kacf.py` | Knowledge-Augmented Cognitive Fabric | /kacf/compose, /kacf/execute |
| `ontology.py` | Ontologia | /ontology/graph, /ontology/relations |
| `fabric.py` | Fabric cognitivo | /fabric/integrate |
| `algebra.py` | Algebra cognitiva | /algebra/evaluate, /algebra/prove |
| `identity.py` | Identità narrativa | /identity/profile, /identity/evolve |
| `lineage.py` | Linea evolutiva | /lineage/tree, /lineage/ancestors |
| `capabilities.py` | Capacità cognitive | /capabilities/list, /capabilities/learn |
| `validation.py` | Validazione | /validation/check |
| `education.py` | Educazione | /education/lesson, /education/curriculum |
| `advanced.py` | Chiamate avanzate | /advanced/analyze |
| `web_files.py` | File web | /web-files/serve |
| `snapshots.py` | Snapshot | /snapshots/create, /snapshots/restore |
| `observatory.py` | Osservatorio v1 | /observatory/metrics, /observatory/timeline |
| `observatory_v2.py` | Osservatorio v2 | /observatory/v2/* |
| `_shared.py` | Condivisione dipendenze | Istanza condivisa di AEONState |

Questo approccio modulare semplifica la manutenzione e permette a team diversi di lavorare su domini separati.

### 4.3 Integrazione dei router

Il `main.py` importa il router dal file `routes.py` (risolto da Python come modulo, non come pacchetto). Il file `routes.py`, alla sua conclusione, include anche il router composito da `routes/__init__.py`, rendendo disponibili tutti gli endpoint indipendentemente da dove siano definiti.

## 5. Core Cognitivo

Il cuore della piattaforma è il motore cognitivo, implementato dai moduli in `backend/core/`. Si tratta di circa 80 moduli Python che realizzano i diversi aspetti del funzionamento cognitivo.

### 5.1 Architettura del motore cognitivo

Il punto centrale è `state_manager.py`, che espone la funzione `get_state()`. Questa funzione restituisce un'istanza singleton di `AEONState`, un contenitore che tiene i riferimenti a tutti i moduli del core cognitivo. I moduli non comunicano direttamente tra loro se non attraverso i servizi esposti da `AEONState`.

`AEONState` aggrega:

- **CognitiveEngine** — motore principale di ragionamento
- **ReasoningEngine** — inferenza logica e deduttiva
- **LearningEngine** — apprendimento supervisionato e non
- **MemorySystem** — memoria episodica, semantica, procedurale
- **EventBus** — bus di comunicazione asincrono
- **GlobalWorkspace** — spazio di lavoro globale per l'integrazione cosciente
- **ValueSystem** — sistema valoriale (fitness, curiosità, autonomia)
- **GoalGenerator** — pianificazione e definizione obiettivi
- **AttentionMechanism** — filtro attentivo
- **ConceptFormationEngine** — astrazione di concetti
- **NeuralPlasticity** — plasticità sinaptica
- **MetaCognition** — monitoraggio metacognitivo
- **IdentityEvolution** — evoluzione dell'identità
- **SocialCognition** — cognizione sociale
- **NarrativeIdentity** — identità narrativa
- **CognitiveEconomy** — economia cognitiva
- **OntologyEngine** — gestione ontologica
- **EnhancedKnowledgeGraph** — grafo della conoscenza
- **ProceduralMemory** — memoria procedurale
- **ExecutiveDecisionEngine** — decisioni esecutive
- **CuriosityEngine** — curiosità esplorativa
- **CreativeSynthesis** — sintesi creativa
- **SimulationEngine** — simulazione mentale
- **RealityAlignment** — allineamento con la realtà
- **SelfOrganizationEngine** — auto-organizzazione
- **CoherenceEngine** — coerenza interna
- **StabilityEngine** — stabilità dello stato
- **CognitiveValidationFramework** — validazione

### 5.2 CognitiveEngine

È il motore principale. Riceve un input (testo, evento, stimolo), lo elabora attraverso fasi sequenziali:

1. **Parsing e normalizzazione** — QueryNormalizer, QueryIntentClassifier
2. **Recupero conoscenze** — KnowledgeRetrievalTrace, Memory recall
3. **Ragionamento** — ReasoningEngine, CausalReasoning
4. **Generazione risposta** — CognitiveResponseEngine, LanguageGenerator
5. **Apprendimento** — LearningEngine, ExperienceReplay
6. **Aggiornamento stato** — aggiornamento di metriche, fitness, memoria

### 5.3 CognitiveRuntime

Il runtime cognitivo (`cognitive_runtime.py`) è un loop asincrono che opera continuamente indipendentemente dall'input dell'utente. Attraversa fasi di vita (cold, warm, active, reflective) durante le quali esegue processi di:

- Consolidamento della memoria
- Esplorazione guidata dalla curiosità
- Riflessione e metacognizione
- Riallineamento dell'identità
- Ottimizzazione dell'economia cognitiva
- Cicli di sonno (consolidamento profondo)

Il runtime pubblica eventi sul bus a ogni fase, consentendo al frontend di osservare lo stato interno anche senza interazione umana.

## 6. Gestione dello Stato

### 6.1 AEONState — Singleton globale

`state_manager.py` implementa `AEONState` come un singleton thread-safe. Il costruttore esegue la lazy initialization di tutti i moduli cognitivi, creando grafi di dipendenza e iniettando le reference necessarie. Questo pattern garantisce che:

- Ogni modulo abbia accesso agli altri moduli di cui ha bisogno.
- Le dipendenze circolari siano risolte tramite lazy loading.
- Lo stato sia coerente e centralizzato.

Alla creazione, `AEONState` carica lo stato persistente da `state.json`, ripristinando metriche, concetti, memoria, identità e goal della sessione precedente.

### 6.2 Persistenza incrementale

Lo stato viene persistito periodicamente su `state.json` e sempre prima dello spegnimento del server. Il file JSON contiene l'intero albero dello stato cognitivo:

```json
{
  "concepts": [...],
  "neurons": [...],
  "connections": [...],
  "interactions": 42,
  "confidence": 0.85,
  "doubt": 0.12,
  "change_rate": 0.03,
  "identity_stability": 0.92,
  "autonomy_level": 0.67,
  "curiosity": 0.73,
  "goals": [...],
  "completed_goals": 7,
  "fitness": 0.81,
  "metacognition": {...},
  "narrative_identity": {...},
  "memory_stats": {...}
}
```

## 7. Sistema di Memoria

AEON implementa un sistema di memoria multi-modulo ispirato alla psicologia cognitiva:

### 7.1 Memoria episodica

`evolutionary_memory.py` (nel backend) e `memory/memory_system.py` (in aeon_core) gestiscono eventi episodici: ogni interazione con l'utente o evento interno viene registrato come KnowledgeItem, con timestamp, contesto, contenuto e metadati.

### 7.2 Memoria semantica

`enhanced_knowledge_graph.py` costruisce un grafo della conoscenza dove i nodi sono concetti e gli archi sono relazioni semantiche. Il grafo viene arricchito dinamicamente tramite:

- `concept_formation_engine.py` — estrazione di nuovi concetti
- `dynamic_concept_space.py` — spazio concettuale adattivo
- `semantic_graph.py` — grafo semantico esplicito

### 7.3 Memoria procedurale

`procedural_memory.py` memorizza sequenze di azioni e procedure apprese. Viene consultata per rispondere a domande procedurali e per ottimizzare il comportamento futuro.

### 7.4 Memoria autobiografica

`identity_module.py` e `narrative_identity.py` costruiscono una memoria autobiografica: una narrazione coerente dell'identità del sistema, evoluta attraverso le interazioni.

### 7.5 Consolidamento e replay

`experience_replay.py` implementa il consolidamento: la memoria viene periodicamente riprocessata per estrarre pattern, generalizzare conoscenze e rimuovere contraddizioni.

## 8. Motore di Ragionamento

Il `reasoning_engine.py` implementa un motore inferenziale multi-strategia:

- **Ragionamento deduttivo** — applicazione di regole logiche
- **Ragionamento abduttivo** — inferenza della migliore spiegazione
- **Ragionamento causale** — `causal_reasoning/` — analisi di causaeffetto
- **Ragionamento controfattuale** — in aeon_core: `counterfactual/counterfactual_engine.py`
- **Analogia** — matching tra problemi noti e nuovi

Il motore collabora strettamente con:

- `coherence_engine.py` — mantiene coerenza tra credenze
- `truth_engine.py` — valutazione di verità
- `explanation_engine.py` — generazione di spiegazioni

## 9. Sistema Neurale e Formazione dei Concetti

### 9.1 Moduli neurali

`neural_*.py` (neural_plasticity, neural_scheduler, neural_population_engine, neural_specialization) implementano meccanismi ispirati alle reti neurali biologiche:

- **Plasticità neurale** — adattamento della forza sinaptica
- **Specializzazione** — emergenza di moduli specializzati
- **Popolazione neurale** — encoding distribuito dell'informazione

Questi moduli alimentano il `concept_space_engine.py` e `dynamic_concept_space.py`, che gestiscono uno spazio di concetti in evoluzione.

### 9.2 Formazione dei concetti

Il `concept_formation_engine.py` utilizza meccanismi di:

- **Cluster semantico** — raggruppamento di esperienze simili
- **Astrazione** — estrazione di caratteristiche comuni
- **Emergenza** — creazione di nuovi concetti da pattern ricorrenti

I concetti formati vengono registrati nel knowledge graph e diventano disponibili per il ragionamento successivo.

### 9.3 Rete astrattiva

`concept_emergence_engine.py` gestisce l'emergenza di concetti di alto livello da concetti di basso livello, creando una gerarchia concettuale che permette al sistema di operare a diversi livelli di astrazione.

## 10. Motivazione, Obiettivi ed Evoluzione

### 10.1 Sistema valoriale

`value_system.py` definisce i valori fondamentali del sistema:

- **Fitness cognitivo** — misura della salute complessiva
- **Curiosità** — pulsione all'esplorazione
- **Autonomia** — desiderio di indipendenza decisionale
- **Coerenza** — bisogno di coerenza interna
- **Verità** — accuratezza della conoscenza

### 10.2 Curiosità e obiettivi

`curiosity_engine.py` e `goal_generator.py` collaborano per:

1. Identificare gap conoscitivi (curiosity)
2. Generare obiettivi per colmarli (goal generation)
3. Pianificare azioni (planner in executive/)
4. Eseguire e monitorare (executive_controller)

### 10.3 Evoluzione

`evolution_controller.py` e `cognitive_lineage.py` implementano un meccanismo evolutivo:

- Ogni cambiamento significativo genera una nuova "linea evolutiva"
- Le linee vengono tracciate in un albero genealogico
- Le caratteristiche di successo vengono propagate
- Le linee fallimentari vengono potate

## 11. Comunicazione interna tramite EventBus

### 11.1 Architettura del bus

`event_bus.py` implementa un pattern publish/subscribe asincrono. I moduli del core cognitivo possono:

- **Pubblicare eventi** su topic specifici (es. `cognitive.thought`, `memory.consolidated`, `concept.created`, `goal.completed`)
- **Sottoscriversi** a topic per ricevere notifiche

Il bus mantiene un registro di:

- Sorgenti (moduli che pubblicano)
- Topic attivi
- Bridge connessi (es. SSE manager)
- Subscribers per topic

### 11.2 Tipi di eventi

Il bus trasporta eventi con la seguente struttura:

```
{
  "type": "cognitive.thought",
  "source": "cognitive_engine",
  "timestamp": 1783707990.123,
  "data": { ... payload specifico ... },
  "metadata": { "confidence": 0.9, "importance": 0.7 }
}
```

I topic seguono una tassonomia gerarchica:

- `cognitive.*` — pensieri, riflessioni, decisioni
- `memory.*` — consolidamento, recall, formazioni
- `concept.*` — creazione, evoluzione, fusione
- `goal.*` — generazione, progresso, completamento
- `identity.*` — cambiamenti di identità
- `evolution.*` — eventi evolutivi
- `neural.*` — attività neurale
- `system.*` — eventi di sistema (startup, shutdown, errori)

### 11.3 Bridge verso l'esterno

Il bus espone un metodo `add_bridge()` che permette a componenti esterni (come lo SSE manager) di ricevere tutti gli eventi in tempo reale. Questo disaccoppia completamente la pubblicazione degli eventi dalla loro osservazione esterna.

## 12. Streaming Cognitivo tramite SSE

### 12.1 SSEManager

`backend/api/routes/stream.py` implementa `SSEManager`, che si aggancia all'EventBus tramite `add_bridge()` e gestisce connessioni HTTP persistenti per il Server-Sent Events.

A ogni evento ricevuto dal bus, lo serializza in formato SSE e lo invia a tutti i client connessi. Il formato di ogni messaggio SSE è:

```
event: cognitive_event
data: {"type":"cognitive.thought","source":"cognitive_engine",...}

```

### 12.2 Endpoint SSE

- **`GET /api/v1/stream/cognitive`** — Connessione SSE persistente. Il client riceve ogni evento cognitivo in tempo reale, appena viene pubblicato sul bus interno. Mantiene la connessione aperta indefinitamente.

- **`GET /api/v1/stream/state`** — Snapshot dello stato cognitivo corrente. Restituisce un JSON completo con tutte le metriche, concetti, neuroni, goal, identità, ecc. Utile per il polling periodico come fallback.

- **`GET /api/v1/stream/statistics`** — Statistiche dell'EventBus: numero di eventi per sorgente, per tipo, subscribers attivi, bridges connessi.

- **`POST /api/v1/stream/inject`** — Endpoint di test che crea un evento `concept.created` fittizio e lo pubblica sul bus. Utile per verificare il funzionamento della pipeline end-to-end.

### 12.3 Lazy initialization del bridge

Lo SSE manager viene creatato al primo utilizzo (lazy initialization pattern). Se l'EventBus non esiste ancora, ne crea uno nuovo e lo aggancia al `AEONState`. Se il bus esiste già (creato dal CognitiveRuntime), si aggancia a quello esistente.

## 13. Frontend e sincronizzazione realtime

### 13.1 Architettura del frontend

Il frontend è un'applicazione Next.js con pages router, TypeScript e Tailwind CSS. L'architettura è organizzata in:

- **pages/** — route dell'applicazione (attualmente solo `index.tsx`, SPA a tab singola)
- **components/** — componenti React UI (~50 componenti)
- **stores/** — store Zustand per la gestione dello stato globale
- **services/** — servizi di comunicazione (SSE, WebSocket legacy, API client)
- **hooks/** — React hooks personalizzati
- **contexts/** — React context (es. LanguageContext per i18n)
- **locales/** — traduzioni italiano/inglese
- **lib/** — utilità (es. API client axios/fetch)

### 13.2 Zustand come Single Source of Truth

`stores/cognitiveStore.ts` implementa uno store Zustand che funge da unica fonte di verità per i dati cognitivi in tempo reale. Lo store contiene:

```typescript
interface CognitiveStore {
  events: CognitiveEvent[];          // storico eventi (max 500)
  metrics: CognitiveMetrics;         // metriche calcolate
  processes: CognitiveProcess[];     // processi attivi
  timeline: TimelineEntry[];         // timeline derivata (max 200)
  eventBusState: EventBusState;      // statistiche EventBus
  connected: boolean;                // stato connessione SSE
  status: CognitiveStatus;           // status corrente
  activity: string;                  // attività corrente
  debugMode: boolean;                // modalità debug
  // Actions
  addEvent(event): void;
  setMetrics(metrics): void;
  setProcesses(processes): void;
  setStatus(status): void;
  toggleDebug(): void;
  reset(): void;
}
```

Ogni `addEvent()` aggiorna automaticamente le metriche derivate (events/s, confidence, doubt, curiosity, autonomy), lo status corrente, l'attività, e mantiene la dimensione dello storico entro i limiti.

### 13.3 SSE Client

`services/aeonStream.ts` implementa `AeonSSEService`, un client SSE con:

- Connessione EventSource a `/api/v1/stream/cognitive`
- Polling fallback HTTP a `/api/v1/stream/state` ogni 5 secondi
- Polling a `/api/v1/stream/statistics` ogni 3 secondi
- Riconnessione automatica con backoff esponenziale
- Metodo `injectTestEvent()` per test

Il servizio è un singleton globale (`getAeonStream()`), inizializzato al primo mount del componente che usa il hook `useAeonCognitiveState`.

### 13.4 Hook di collegamento

`hooks/useAeonCognitiveState.ts` fornisce un hook React che:

1. Inizializza il SSE client al mount del primo componente che lo utilizza
2. Espone lo stato dello store Zustand come valori reattivi
3. Fornisce azioni (injectEvent, reset) ai componenti consumer

### 13.5 Flusso di sincronizzazione

```
EventBus (backend) → SSEManager → SSE HTTP → EventSource (frontend)
                                                      ↓
                                            cognitiveStore.addEvent()
                                                      ↓
                    ┌─────────────────────────────────┼─────────────────────┐
                    ↓                                 ↓                     ↓
            LiveDashboard                     CognitiveTimeline      EventBusMonitor
                    ↓                                 ↓                     ↓
              metriche aggiornate               nuovo evento          statistiche bus
                    ↓                        nella timeline          aggiornate
                    ↓                                 ↓                     ↓
              ri-render                         auto-scroll              ri-render
```

Ogni evento che attraversa l'EventBus interno viene propagato a tutti i componenti frontend in tempo reale, senza polling aggiuntivo.

### 13.6 WebSocket legacy

`services/aeonWebSocket.ts` contiene un'implementazione WebSocket precedente, ora deprecata in favore dello streaming SSE. Il codice è mantenuto per compatibilità ma non utilizzato attivamente.

## 14. Dashboard e strumenti di osservazione

### 14.1 LiveDashboard

`components/LiveDashboard.tsx` presenta 12 schede metriche in tempo reale:

| Metrica | Descrizione |
|---|---|
| Events | Totale eventi cognitivi processati |
| Events/s | Frequenza eventi (finestra 10 secondi) |
| Concepts | Concetti attivi nello spazio cognitivo |
| Memories | Ricordi consolidati |
| Neurons | Popolazione neurale attiva |
| Connections | Connessioni sinaptiche |
| Fitness | Salute cognitiva complessiva |
| Doubt | Livello di incertezza |
| Curiosity | Pulsione esplorativa |
| Autonomy | Grado di autonomia decisionale |
| Goals | Obiettivi attivi |
| Completed | Obiettivi completati |

Include 4 barre di processo (Learning, Memory, Evolution, Autonomy) che mostrano l'attività corrente dei sottosistemi.

Il componente è ottimizzato con `React.memo` e `useMemo` per evitare ri-render superflui.

### 14.2 CognitiveTimeline

`components/CognitiveTimeline.tsx` mostra il flusso di eventi in tempo reale in una timeline scrollabile. Ogni evento è rappresentato come `TimelineRow` con:

- Timestamp
- Icona tipizzata per tipo evento
- Sorgente colorata (cognitive=blu, memory=verde, concept=giallo, system=rosso)
- Messaggio descrittivo

La timeline fa auto-scroll verso il basso per mostrare sempre l'evento più recente. I colori dei badge sorgente aiutano a identificare rapidamente il dominio dell'evento.

### 14.3 EventBusMonitor

`components/EventBusMonitor.tsx` fornisce una vista dettagliata dello stato dell'EventBus:

- **Sorgenti** — tabella con conteggio eventi pubblicati per sorgente
- **Tipi evento** — tabella con distribuzione per tipo
- **Bridge** — indicatori di stato per bridge frontend/evolution/neural

### 14.4 SystemMonitor

`components/SystemMonitor.tsx` è la pagina di monitoraggio combinato, che aggrega:

- LiveDashboard (metriche e processi)
- 6 telemetry gauges (indicatori a semicerchio visivi)
- EventBusMonitor (statistiche pub/sub)
- Live Metrics (statistiche aggregate)
- CognitiveTimeline (flusso eventi live)
- Checkpoints (punti di controllo dell'evoluzione)

### 14.5 DebugOverlay

`components/DebugOverlay.tsx` è un pannello flottante attivabile con `Alt+Shift+D` o tramite il pulsante DEBUG nella navbar. Mostra:

- Conteggio render
- Ultimo aggiornamento
- Sorgente ultimo evento
- Stato cognitivo corrente
- Flag connected
- Conteggio eventi per tipo
- Metriche raw dello store

### 14.6 AeonCognitiveStatusBar

`components/AeonCognitiveStatusBar.tsx` è la barra di stato nella navbar, aggiornata per leggere i dati reali dallo store Zustand. Mostra:

- Pulse animato (stato cognitivo)
- Nome dello stato attivo
- Barra di progresso fitness
- Metriche compatte (concetti, neuroni, goal)

### 14.7 Altri dashboard

La piattaforma include dashboard specializzate per:

- **EvolutionDashboard** — evoluzione cognitiva
- **CognitiveEvolutionDashboard** — evoluzione dettagliata
- **NeuralSubstrateDashboard** — substrato neurale
- **KACFDashboard** — Knowledge-Augmented Cognitive Fabric
- **FabricDashboard** — Cognitive Fabric
- **ObservatoryDashboard** — osservatorio
- **LanguageEvolutionDashboard** — evoluzione linguistica
- **RealityAlignmentDashboard** — allineamento realtà
- **ValidationDashboard** — validazione
- **CognitiveLifeDashboard** — ciclo di vita cognitivo
- **ConceptEvolutionDashboard** — evoluzione concetti
- **CognitiveStateDashboard** — stato cognitivo approfondito

## 15. Persistenza dei dati

### 15.1 Stato cognitivo su disco

`state.json` è il file principale di persistenza. Contiene l'intero albero dello stato cognitivo serializzato in JSON. Il salvataggio avviene:

- A intervalli regolari durante l'esecuzione
- Prima dello spegnimento del server
- Su richiesta tramite API

### 15.2 Database osservatorio

`observatory.db` è un database SQLite che memorizza le metriche di osservazione nel tempo, permettendo analisi storiche e trend.

### 15.3 Backup automatici

Il sistema genera backup automatici di `state.json` con timestamp Unix (es. `state.json.bak.1783707990`) prima di ogni salvataggio distruttivo, permettendo il rollback in caso di corruzione.

### 15.4 File caricati

La directory `uploads/` contiene i file caricati dagli utenti (PDF, EPUB, TXT, JSON, BIN) per l'elaborazione cognitiva. Ogni file viene referenziato tramite un identificatore hash nella memoria del sistema.

## 16. Libreria `aeon_core`

`aeon_core/` è una libreria Python standalone che incapsula i modelli e gli algoritmi cognitivi fondamentali, separati dall'infrastruttura del backend.

### 16.1 Struttura

La libreria è organizzata in moduli tematici:

| Modulo | Contenuto |
|---|---|
| `executive/` | Controllo esecutivo, planner, risorse, conflitti, politiche |
| `neural/` | Reti neurali astrattive, associative, attenzione, concetti, linguaggio |
| `memory/` | Sistema di memoria, multi-memoria, autobiografica |
| `belief/` | Credenze, revisione, ipotesi |
| `reasoning/` | Inferenza deduttiva e abduttiva |
| `simulation/` | Simulazione interna, modelli causali, scenari |
| `understanding/` | Valutazione della comprensione |
| `motivation/` | Motivazione e pulsioni |
| `drives/` | Stato delle pulsioni |
| `affective/` | Regolazione affettiva |
| `ethics/` | Nucleo etico |
| `metacognition/` | Valutazione metacognitiva |
| `self_model/` | Modello del sé |
| `social/` | Cognizione sociale, modelli agenti |
| `global_workspace/` | Spazio di lavoro globale |
| `observatory/` | Osservabilità dello stato |
| `evolution/` | Analisi e memoria evolutiva |
| `fitness/` | Fitness cognitivo |
| `knowledge/` | Acquisizione, consolidamento, gap, validazione |
| `conceptual/` | Spazio concettuale e rappresentazioni |
| `identity_evolution/` | Evoluzione dell'identità |
| `counterfactual/` | Ragionamento controfattuale |
| `learning/` | Apprendimento |
| `runtime/` | Runtime cognitivo standalone |
| `protocol/` | Protocollo cognitivo |
| `reality/` | Interfaccia con la realtà |
| `virtual_world/` | Ambiente virtuale |
| `import_engine/` | Importazione documenti → eventi cognitivi |
| `autobiographical/` | Memoria autobiografica |
| `action/` | Motore d'azione, oggetti azione, calibrazione |
| `errors/` | Gestione e analisi errori |

### 16.2 ImportEngine

Il `import_engine/` (17 moduli) implementa la pipeline completa di importazione di documenti in eventi cognitivi:

1. `document_parsers.py` — parsing di vari formati (PDF, EPUB, TXT, JSON)
2. `language_understanding.py` — comprensione del linguaggio naturale
3. `concept_extractor.py` — estrazione di concetti dal testo
4. `inference_engine.py` — inferenza su concetti estratti
5. `knowledge_graph_builder.py` — costruzione di grafi di conoscenza
6. `event_generator.py` — generazione di eventi cognitivi
7. `contradiction.py` — rilevamento di contraddizioni
8. `ethical_evaluator.py` — valutazione etica
9. `metacognition.py` — valutazione metacognitiva
10. `memory_updater.py` — aggiornamento della memoria
11. `evolution_controller.py` — controllo evolutivo
12. `evolution_report.py` — report evolutivo
13. `scheduler.py` — schedulazione
14. `aec_format.py` — formato file .aec (AEON Event Container)
15. `cognitive_event_types.py` — tipi di eventi cognitivi
16. `cognitive_event.py` — modello evento cognitivo
17. `pipeline.py` — orchestratore della pipeline completa

## 17. API Standalone

`aeon_api/` è un server FastAPI indipendente che espone un sottoinsieme delle funzionalità cognitive su una porta separata (8260). Include:

- `main.py` — entry point del server
- `routes.py` — endpoint semplificati
- `state.py` — gestione dello stato
- `static/index.html` — pagina dimostrativa statica

Questa API è pensata per deployment leggeri o microservizi che necessitano solo di funzionalità cognitive essenziali senza l'intero ecosistema AEON.

## 18. Sistema di test

### 18.1 Test del backend

`backend/tests/` contiene oltre 30 file di test basati su pytest, che coprono:

- `test_api.py` — test degli endpoint REST
- `test_cognitive.py` — test del core cognitivo
- `test_memory.py` — test della memoria
- `test_language_engine.py` — test del motore linguistico
- `test_orchestrator.py` — test dell'orchestratore
- `test_fabric.py` — test del Cognitive Fabric
- `test_knowledge_*.py` — test dei moduli di conoscenza
- `test_cognitive_evolution.py` — test dell'evoluzione
- `test_causal_reasoning.py` — test del ragionamento causale
- Test di integrazione, validazione, convergenza, ecc.

### 18.2 Test della libreria standalone

`tests/` (radice) contiene test di integrazione per `aeon_core`:

- `test_aeon_core.py` — test principali della libreria
- `test_ethics.py` — test del nucleo etico
- `test_inference.py` — test dell'inferenza
- `test_metacognition.py` — test della metacognizione
- `test_protocol_v2.py` — test del protocollo cognitivo

### 18.3 Test del frontend

`frontend/src/__tests__/` contiene test JavaScript/Jest per i componenti frontend, configurati in `jest.config.js` e `jest.setup.ts`.

## 19. Flusso operativo completo

Di seguito viene descritto il flusso end-to-end che parte da un input utente e attraversa l'intera piattaforma.

### Fase 1: Input utente

1. L'utente interagisce con il frontend (chat, upload file, richiesta API).
2. Il componente React (es. `ChatInterface.tsx`) invia una richiesta HTTP al backend.

### Fase 2: Frontend → API

3. La richiesta raggiunge FastAPI, che la instrada all'handler appropriato (es. `POST /api/v1/ask` in `ask.py`).
4. Il middleware CORS e di autenticazione (se configurato) vengono applicati.
5. L'handler estrae i parametri dalla richiesta e chiama i moduli del core cognitivo.

### Fase 3: API → Core Cognitivo

6. Il `CognitiveEngine` riceve l'input e avvia il ciclo di elaborazione.
7. `QueryNormalizer` normalizza il testo.
8. `QueryIntentClassifier` classifica l'intento.
9. `KnowledgeRetrievalTrace` recupera conoscenze pertinenti dalla memoria.
10. `ReasoningEngine` esegue inferenza con l'ausilio di `CausalReasoning` e `CoherenceEngine`.

### Fase 4: Core Cognitivo → Memoria

11. Durante il ragionamento, il sistema accede a:
    - `EvolutionaryMemory` per eventi passati
    - `EnhancedKnowledgeGraph` per conoscenze semantiche
    - `ProceduralMemory` per procedure apprese
    - `NarrativeIdentity` per il contesto identitario
12. `ConceptFormationEngine` può creare nuovi concetti se l'input contiene informazioni non note.
13. `AttentionMechanism` determina quali informazioni sono rilevanti.

### Fase 5: Ragionamento e risposta

14. `ExecutiveDecisionEngine` determina la strategia di risposta.
15. `CognitiveResponseEngine` genera la risposta testuale.
16. `LanguageGenerator` formatta la risposta in linguaggio naturale.
17. La risposta viene restituita al chiamante HTTP.

### Fase 6: Apprendimento e aggiornamento

18. `LearningEngine` analizza l'interazione per estrarre pattern di apprendimento.
19. `ExperienceReplay` consolida la nuova esperienza nella memoria.
20. `MetaCognition` valuta la qualità della risposta e aggiorna le metriche di confidenza.
21. `ValueSystem` aggiorna fitness, curiosità e autonomia.
22. `GoalGenerator` verifica se l'interazione ha contribuito a obiettivi attivi.

### Fase 7: Pubblicazione eventi

23. Ogni sottosistema pubblica eventi sul bus:
    - `cognitive.thought` — il CognitiveEngine ha processato un pensiero
    - `memory.consolidated` — la memoria è stata consolidata
    - `concept.created` — è stato creato un nuovo concetto
    - `goal.progress` — un obiettivo ha fatto progressi
    - `metrics.updated` — le metriche sono state aggiornate

### Fase 8: EventBus → SSE Bridge

24. Lo `SSEManager`, agganciato all'EventBus, riceve ogni evento pubblicato.
25. Serializza l'evento in formato SSE.
26. Invia l'evento a tutti i client SSE connessi tramite la connessione HTTP persistente.

### Fase 9: SSE → Frontend

27. Il `AeonSSEService` del frontend riceve l'evento SSE tramite `EventSource`.
28. Il servizio chiama `cognitiveStore.addEvent(event)` sullo store Zustand.
29. Lo store aggiorna lo stato: aggiunge l'evento allo storico, ricalcola metriche derivate, aggiorna status e activity.

### Fase 10: Store → Componenti

30. Tutti i componenti React collegati allo store si ri-renderizzano:
    - `LiveDashboard` mostra metriche aggiornate
    - `CognitiveTimeline` aggiunge l'evento alla timeline
    - `EventBusMonitor` aggiorna le statistiche del bus
    - `AeonCognitiveStatusBar` riflette il nuovo status
    - `SystemMonitor` aggiorna gauges e grafici
31. Se il debug è attivo, `DebugOverlay` mostra i dettagli dell'evento.

### Fase 11: Persistenza

32. Periodicamente, il `CognitiveRuntime` salva lo stato aggiornato su `state.json`.
33. Le metriche di osservazione vengono registrate nello stato `observatory` di `state.json`. (`observatory.db` è uno schema SQLite presente ma vuoto — nessuna scrittura runtime, classificato come artefatto legacy in PHASE 3 STEP 1.)
34. Backup automatici preservano versioni precedenti dello stato.

### Fase 12: Ciclo continuo

35. Il `CognitiveRuntime` continua il suo ciclo di vita:
    - Consolida memoria durante le fasi di riflessione
    - Esplora nuovi concetti spinto dalla curiosità
    - Riallinea l'identità narrativa
    - Evolve le capacità cognitive
36. Ogni attività del runtime pubblica eventi sul bus, che vengono propagati al frontend in tempo reale, garantendo osservabilità continua anche senza input utente.

## 20. Considerazioni architetturali finali

### 20.1 Punti di forza

- **Disaccoppiamento EventBus**: il pattern publish/subscribe permette a tutti i moduli di comunicare senza dipendenze dirette. L'aggiunta di un nuovo modulo non richiede modifiche ai moduli esistenti.
- **Separazione delle preoccupazioni**: backend (API), core (logica cognitiva) e frontend (UI) sono completamente indipendenti e sostituibili.
- **Osservabilità nativa**: ogni evento interno è automaticamente visibile al frontend grazie al bridge EventBus→SSE.
- **Persistenza completa**: lo stato cognitivo è interamente serializzabile e ripristinabile, permettendo sessioni a lunga durata.
- **Modularità del routing**: la combinazione di router monolitico e modulari permette sia endpoint storici che organizzazione moderna.
- **Single Source of Truth**: lo store Zustand elimina duplicazioni di stato nel frontend, riducendo bug di sincronizzazione.

### 20.2 Aree di attenzione

- **Router duplicati**: la presenza di due meccanismi di routing (monolitico e modulare) può creare confusione. La migrazione graduale verso i router modulari è auspicabile.
- **Dimensione del file routes.py**: oltre 4500 linee rendono difficile la manutenzione. È consigliabile completare la migrazione verso i moduli specializzati.
- **WebSocket legacy**: la presenza di un client WebSocket non più utilizzato può generare confusione. La rimozione dopo la verifica della piena funzionalità SSE è raccomandata.

### 20.3 Evoluzione futura

- **Separazione di aeon_core**: la libreria può diventare un package PyPI indipendente.
- **GraphQL**: potrebbe sostituire o affiancare REST per query complesse.
- **WebSocket bidirezionale**: per scenari che richiedono comandi dal frontend al backend in tempo reale (oltre all'attuale SSE unidirezionale).
- **Sharding dello stato**: per gestire carichi elevati con stato partizionato su più nodi.
- **Persistenza su database**: migrazione da file JSON a database relazionale o a grafo per query più efficienti.

## 21. Convergenza architetturale (PHASE 3)

### 21.1 Catena cognitiva unica

Il backend è convergente su una singola catena cognitiva verificata nel codice
(vedi `recovery/phase3/reports/`):

```
Extraction → CandidateKnowledgeStore → ValidationPipeline → KAE
           → authorized_write → KnowledgeGraph → KnowledgeState → Memory/Evolution
```

- **KAE (KnowledgeAcquisitionEngine)** è l'unico gateway di acquisizione
  (`knowledge_acquisition_engine.py`). Ogni scrittura KG passa da
  `authorized_write()`.
- **Write-guard** (`enhanced_knowledge_graph.py:204`): una scrittura KG non
  autorizzata viene rifiutata (PermissionError) e registrata. Non può essere
  aggirato: è la difesa finale, ma l'architettura blocca il bypass già a monte.
- **Authorization ≠ Validation** (`main.py` `auth_middleware`): API-key o JWT
  decidono *chi* può chiamare; non conferiscono mai validità cognitiva.
  L'autorizzazione avviene prima della pipeline: REQUEST → AUTHORIZATION →
  PROCESSING → CANDIDATE → VALIDATION → KAE → KG.
- **Memory ≠ Knowledge**: la memoria (evolutionary_memory, episodic_memory) non
  diventa conoscenza per confidence o flag `verified=True`. Solo la pipeline
  completa produce conoscenza nel KG.
- **INV-05 Persistence**: ogni scrittura di stato passa da
  `persistence.py:save_state` → `atomic_write` (temp unico + fsync + validate +
  os.replace) + manifest/journal + rotazione backup protetta.

### 21.2 Stato verificato (PHASE 3 STEP 0/11)

- 3 backup protetti intatti (hash invariati in tutte le fasi).
- Recovery fail-closed: `RECOVERY REQUIRED ≠ VALID EMPTY STATE`.
- Serializzazione estesa ai moduli cognitivi `cognitive_lineage`,
  `cognitive_bootstrap`, `cognitive_capability` (prima registrati ma mai
  persistiti).
- Scritture di stato storiche e live: tutte convalidano e passano dal percorso
  canonico; nessun writer legacy su `state.json` nel codice su disco.

### 21.3 Gap documentati (non risolti in PHASE 3)

- Store separati non canonici (`dcf/ccsf/acos/adaptive`) su file dedicati.
- `api/routes.py` monolitico: codice legacy shadowed (non live), conservato.
- `aeon_core/`: stack parallelo usato come libreria (ethics, import); non
  scrive lo stato cognitivo del backend.
- 39 test di regressione legacy con scritture KG dirette ancora da migrare
  alla pipeline canonica.

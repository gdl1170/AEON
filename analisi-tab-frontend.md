# Analisi Completa dei Tab del Frontend AEON

22 tab definiti in `pages/index.tsx` + 5 dashboard secondarie = **27 viste** distinte, supportate da ~140+ endpoint API backend su FastAPI.

---

## 1. `aeon` — Chat (`AeonInterface.tsx`)

Interfaccia chat principale. Permette inviare domande, ricevere risposte con spiegazioni del ragionamento, dare feedback, auto-train. Modalità interazione: Chat / Collaborate / Research / Supervise.

**Dati mostrati:**
- Messaggi chat con cronologia
- Spiegazioni del ragionamento (conclusione, steps, confidenza, concetti usati, incertezze)
- Badge classificazione intento
- Progress e risultati auto-training
- Sidebar stato cognitivo

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/aeon/cognitive_state` |
| POST | `/api/v1/ask` |
| POST | `/api/v1/aeon/explain` |
| POST | `/api/v1/user/mode?mode={mode}` |
| POST | `/api/v1/feedback` |
| POST | `/api/v1/evolution/auto-train` |

---

## 2. `evolution` — Evolution (`CognitiveEvolutionDashboard.tsx`)

Dashboard dell'evoluzione cognitiva — Livello 9 Architecture (Emergent Cognitive System).

**Dati mostrati:**
- CEI (Cognitive Evolution Index) con grafico radar + barre
- Statistiche emergenza concetti (cluster, pattern)
- Strategie meta-learning con tassi di successo
- Stato evolution controller (proposte applied/pending/reverted)
- Concept space metrics (attivi/relazioni/fusi/creati)
- Knowledge generation (ipotesi/validate/confirmate)
- Pulsanti azione: run emergence cycle, evolve concepts

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/evolution/cei` |
| GET | `/api/v1/evolution/meta-learning` |
| GET | `/api/v1/evolution/controller` |
| GET | `/api/v1/evolution/concept-emergence` |
| GET | `/api/v1/evolution/concept-space` |
| GET | `/api/v1/evolution/knowledge-generation` |
| POST | `/api/v1/evolution/concept-emergence/cycle` |
| POST | `/api/v1/evolution/concept-space/evolve` |

---

## 3. `cognitive` — Cognitive (`CognitiveDashboard.tsx`)

Dashboard completa dei moduli cognitivi.

**Dati mostrati:**
- **Reasoning Engine**: esegui deduzione/induzione/confronto/analogia
- **Simulation Engine**: esegui ipotesi what-if
- **Autonomy Details**: fasi, moduli permessi, transizioni
- **Self Model**: capacità, sommario, trasformazioni
- **Curiosity & Motivation**: metriche esplorative
- **World Model**: entità, goal, riflessioni
- **Knowledge Validation**
- **Maturità cognitiva**, stabilità, coerenza, verità
- Vettore progressione (7 metriche)

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/evolution` |
| POST | `/api/v1/reasoning/execute` |
| POST | `/api/v1/simulation/execute` |

---

## 4. `life` — Life (`CognitiveLifeDashboard.tsx`)

Monitoraggio runtime a livello di neuroni — AEON Life dashboard.

**Dati mostrati:**
- Uptime, cicli, ultimo ciclo, workers attivi
- Neuroni: totale / active / sleeping / learning
- Connessioni, messaggi, pensieri, broadcast
- Metriche per neurone individuale: energia, attività, attenzione, confidenza
- Feed pensieri interni con categorie
- Istogramma distribuzione energia neuroni

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/runtime/state` |
| GET | `/api/v1/neurons/activity` |
| GET | `/api/v1/internal/thoughts` |

---

## 5. `language` — Language (`LanguageEvolutionDashboard.tsx`)

Dashboard acquisizione linguistica con evoluzione semantica.

**Sub-tab primari:** Analyze / Generate / Translate / Learn
**Sub-tab semantici:** State / Understand / Generate

**Dati mostrati:**
- Dimensione dizionario, regole grammaticali, lingue attive
- Confidenza linguistica per lingua
- Punteggio composito, accuratezza, link semantici
- Tabella vocabolario (parola / POS / confidenza / frequenza)
- Testo analizzato, testo generato, traduzioni, significati
- Grafo spazio concettuale semantico
- Simboli interni

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/language/acquisition-state` |
| GET | `/api/v1/language/vocabulary?language=it&sort_by=confidence` |
| GET | `/api/v1/semantic-language/state` |
| POST | `/api/v1/language/analyze` |
| POST | `/api/v1/language/generate` |
| POST | `/api/v1/language/translate` |
| POST | `/api/v1/language/vocabulary/upload` |
| POST | `/api/v1/semantic-language/understand` |
| POST | `/api/v1/semantic-language/generate` |
| GET | `/api/v1/language/meaning?word={word}&language=it` |

---

## 6. `concepts` — Concepts (`ConceptEvolutionDashboard.tsx`)

Dashboard evoluzione concetti.

**Dati mostrati:**
- Conteggi concetti: totale / attivi / emergenti / decaduti / categorie / formazioni / contraddizioni risolte / astrazioni
- Lista concetti emergenti
- Grafo concettuale: nodi con confidenza, stabilità, esperienza
- Cronologia concetti recenti
- Pulsante creazione nuovo concetto

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/concept/state` |
| GET | `/api/v1/concept/graph` |
| GET | `/api/v1/concept/emergent` |
| GET | `/api/v1/concept/history` |
| POST | `/api/v1/concept/create` |

---

## 7. `reality` — Reality (`RealityAlignmentDashboard.tsx`)

Allineamento con la realtà e controllo epistemico.

**Dati mostrati:**
- Alignment score, epistemic index
- Stabilità / plasticità balance
- Ipotesi attive con evidenze a supporto/contraddizione
- Gruppi di punti di vista alternativi
- Revisioni recenti di concetti
- Pulsanti: registra osservazione, crea ipotesi

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/reality/state` |
| POST | `/api/v1/reality/observe?source=manual&data={data}&confidence=0.5` |
| POST | `/api/v1/hypothesis/create?statement={statement}` |

---

## 8. `substrate` — Substrate (`NeuralSubstrateDashboard.tsx`)

Substrato neurale cognitivo.

**Dati mostrati:**
- Neuroni, connessioni, attivazione media, confidenza media
- Plasticità, coerenza, tasso emergenza, specialization index
- Reti funzionali: conteggio neuroni, specializzazione, coerenza, utilità
- Conteggi per specializzazione neurone
- Densità connessioni, peso sinaptico

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/substrate/state` |

---

## 9. `cogstate` — Cog. State (`CognitiveStateDashboard.tsx`)

Stato cognitivo interno in tempo reale.

**Dati mostrati:**
- Barre progresso: autonomia (con fase), curiosità, identità, conoscenza
- Statistiche interazioni: domande, confidenza media, dubbio medio
- Grafico live a linee (ultimi 30 campioni): autonomia, curiosità, conoscenza, identità nel tempo
- Neutoni, connessioni, concetti

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/aeon/cognitive_state` |
| GET | `/api/v1/aeon/evolution` |

---

## 10. `memory` — Memory (`MemoryView.tsx`)

Memoria evolutiva — 3 sub-tab.

**Sub-tab:**
| Sub-tab | Contenuto |
|---------|-----------|
| **Consolidated** | Memoria consolidata: item con contenuto, confidenza, verified status |
| **Ephemeral** | Memoria temporanea (effimera) |
| **Identity** | Vettore identità a 16 dimensioni + principi identitari |

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/memory` |

---

## 11. `validation` — Validation (`ValidationDashboard.tsx`)

Framework di validazione cognitiva per confronto A/B di snapshot — 3 sub-tab.

**Sub-tab:**
| Sub-tab | Contenuto |
|---------|-----------|
| **Overview** | Health score, evolution index, regressioni, punti di forza/suggerimenti, attività moduli, analisi delta su 11 moduli, timeline evoluzione |
| **Latest Report** | Delta breakdown completo, regressioni |
| **History** | Timeline evoluzione report, lista report storici |

**Dati mostrati:**
- Cognitive health score
- Evolution index
- Regressioni: concetti persi, memoria persa, declino reasoning/autonomia
- Delta per modulo: neural, memory, concepts, language, reasoning, identity, autonomy, curiosity, reality alignment, simulation, reflection
- Session management (start/stop)

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/validation/state` |
| GET | `/api/v1/validation/report` |
| GET | `/api/v1/validation/history` |
| POST | `/api/v1/validation/start` |
| POST | `/api/v1/validation/stop` |

---

## 12. `network3d` — 3D Network (`NeuralNetwork3D.tsx`)

Visualizzazione 3D interattiva della rete neurale.

**Tecnologia:** Three.js / React Three Fiber

**Dati mostrati:**
- Neuroni come sfere 3D (colore per specializzazione, dimensione per peso)
- Connessioni come linee tra neuroni
- Grafo concettuale in 3D
- Controlli orbita (trascina/ruota/zoom)

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/network` |
| GET | `/api/v1/network/activation` |
| GET | `/api/v1/concept/graph` |

---

## 13. `web` — Web Scan (`WebScanner.tsx`)

Scanner web — ricerca, configurazione e scheduling.

**Dati mostrati:**
- Risultati scan: articoli, sorgenti, confidenza, errori, memory items creati
- Cronologia scan
- Paesi disponibili (12 paesi)
- Sorgenti configurabili
- Gestione schedulazione scansioni automatiche
- Pulsante stop scan attivo

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/web/status` |
| GET | `/api/v1/web/countries` |
| GET | `/api/v1/web/sources` |
| GET | `/api/v1/web/history` |
| POST | `/api/v1/web/scan` |
| POST | `/api/v1/web/sources` |
| DELETE | `/api/v1/web/sources?url={url}` |
| POST | `/api/v1/web/schedule` |
| POST | `/api/v1/web/stop` |

---

## 14. `files` — Files (`FileUploader.tsx`)

Upload e processamento file.

**Dati mostrati:**
- Lista file uploadati: nome, size, chunks, conteggio caratteri
- Risultati pipeline: nuovi concetti, relazioni, eventi, coerenza, contraddizioni
- Animazione processamento
- Supporto chunking per file grandi
- Selezione directory via File System Access API

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/files` |
| POST | `/api/v1/files/upload-batch?save={true/false}` |
| DELETE | `/api/v1/files/{id}` |

---

## 15. `observatory` — Observatory (`EvolutionObservatoryDashboard.tsx`)

Osservatorio evolutivo principale.

**Dati mostrati:**
- CEI value + trend + dimensioni radar
- Health status per ogni componente cognitivo
- Suggerimenti di ottimizzazione
- Bar chart attività eventi
- Heatmap attività componenti
- Trajectory componenti: growing / declining
- Timeline eventi recenti con impact score
- System overview: totale eventi, trajectory attive, componenti attivi, healthy checks

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/observatory/state` |
| GET | `/api/v1/observatory/timeline?limit=50` |

---

## 16. `cognitive-obs` — Cog. Observatory (`CognitiveObservatory.tsx`)

Osservatorio cognitivo v2 con 7 sub-tab.

**Sub-tab:**
| Sub-tab | Componente | Contenuto |
|---------|-----------|-----------|
| **Dashboard** | `CognitiveDashboard.tsx` (observatory version) | Stato osservabile + fitness |
| **Capabilities** | `CognitiveCapabilities.tsx` | Capacità cognitive |
| **Knowledge** | `KnowledgeExplorer.tsx` | Esplorazione conoscenza |
| **Beliefs** | `BeliefMonitor.tsx` | Monitoraggio credenze |
| **Understanding** | `UnderstandingMap.tsx` | Livelli comprensione |
| **Simulations** | `SimulationViewer.tsx` | Visualizzatore simulazioni |
| **Timeline** | `CognitiveTimeline.tsx` | Cronologia eventi |

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/observatory/v2/state` |
| GET | `/api/v1/capabilities/dashboard` |
| GET | `/api/v1/capabilities/history` |
| GET | `/api/v1/observatory/v2/knowledge` |
| GET | `/api/v1/observatory/v2/beliefs` |
| GET | `/api/v1/observatory/v2/simulations` |
| GET | `/api/v1/observatory/v2/timeline?limit=30` |

---

## 17. `algebra` — Alpha Algebra (`CognitiveAlgebraTab.tsx`)

Algebra cognitiva — strato algebrico simbolico sopra gli spazi cognitivi, con 7 sub-tab.

**Sub-tab:**
| Sub-tab | Componente | Contenuto |
|---------|-----------|-----------|
| **State** | `AlgebraStateGraph.tsx` | Grafo stato algebra |
| **Fitness** | `CognitiveFitnessPanel.tsx` | Pannello fitness cognitivo |
| **Evolution** | `CognitiveEvolutionTimeline.tsx` | Timeline evoluzione |
| **Comparison** | `SnapshotComparisonPanel.tsx` | Confronto snapshot (distanza) |
| **Operators** | (inline) | Operatori algebra |
| **History** | (inline) | Cronologia eventi |
| **Actions** | `AlgebraActions.tsx` | Azioni algebra multiple |

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/algebra/state` |
| GET | `/api/v1/algebra/operators` |
| GET | `/api/v1/algebra/events?limit=30` |
| POST | `/api/v1/algebra/fitness` |
| GET | `/api/v1/algebra/distance/{a}/{b}` |
| POST | `/api/v1/algebra/state` |

---

## 18. `lineage` — Snapshots (`LineageDashboard.tsx`)

Sistema di snapshot e lineage cognitivo — 4 sub-tab.

**Sub-tab:**
| Sub-tab | Componente | Contenuto |
|---------|-----------|-----------|
| **Cognitive Birth** | `CognitiveBirth.tsx` | Creazione nuove istanze cognitive |
| **Lineage Explorer** | `LineageExplorer.tsx` | Albero genealogico + timeline |
| **Snapshots** | (inline) | Gestione snapshot (crea/esporta) |
| **Comparison** | `SnapshotComparison.tsx` | Confronto distanza tra due snapshot |

**API:**
| Metodo | Endpoint |
|--------|----------|
| GET | `/api/v1/lineage/tree` |
| GET | `/api/v1/lineage/snapshots` |
| GET | `/api/v1/lineage/birth-options` |
| GET | `/api/v1/lineage/timeline` |
| GET | `/api/v1/lineage/compare/{a}/{b}` |
| POST | `/api/v1/lineage/snapshots/create` |
| POST | `/api/v1/lineage/birth` |
| POST | `/api/v1/lineage/export/{id}` |

---

## 19. `sysmonitor` — System (`SystemMonitor.tsx`)

Monitoraggio di sistema composito. Legge dallo store Zustand (popolato da SSE e polling).

**Componenti interne:**
- **CognitiveTimeline** — timeline eventi in tempo reale
- **EventBusMonitor** — stato EventBus: subscribers, sorgenti, tipi evento, bridge
- **LiveDashboard** — 12 gauges metriche + 4 barre processo

**Metriche live (12 gauges):**
| Metrica | Descrizione |
|---------|------------|
| Events | Totale eventi cognitivi |
| Events/s | Frequenza eventi (finestra 10s) |
| Concepts | Concetti attivi |
| Memories | Ricordi consolidati |
| Neurons | Popolazione neurale |
| Connections | Connessioni sinaptiche |
| Fitness | Salute cognitiva |
| Doubt | Incertezza |
| Curiosity | Pulsione esplorativa |
| Autonomy | Autonomia decisionale |
| Goals | Obiettivi attivi |
| Completed | Obiettivi completati |

**Barre processo:** Learning, Memory, Evolution, Autonomy

**API:** Nessuna diretta — store popolato da:
| Metodo | Endpoint |
|--------|----------|
| SSE | `GET /api/v1/stream/cognitive` |
| Polling | `GET /api/v1/stream/state` |
| Polling | `GET /api/v1/stream/statistics` |

---

## 20. `demo` — Demo (`DemoGuide.tsx`)

Guida demo con documentazione markdown localizzata. 10 sezioni: overview, install, quickstart, core concepts, aeon core, frontend, protocol, runtime, api, next.

**API:** Nessuna (contenuto statico)

---

## 21. `howto` — How To (`HowTo.tsx`)

Pagina aiuto/documentazione: Idea, Sistema matematico, Modello matematico applicato, Neuroni, Embedding, Ciclo di risposta, Apprendimento, Pruning, ecc.

**API:** Nessuna (contenuto statico)

---

## Dashboard Aggiuntive (non tab primari)

### Fabric Dashboard (`FabricDashboard.tsx`)
Gestione sistema Fabric: moduli, eventi, scheduler, snapshot, conflitti.
- `GET /api/v1/fabric/status`, `/modules`, `/events`, `/scheduler`, `/snapshots`, `/conflicts`, `/state`
- `POST /api/v1/fabric/module/{mid}/{action}`

### KACF Dashboard (`KACFDashboard.tsx`)
Knowledge-Action-Cognitive Framework: acquisizione conoscenza, riflessione, oblio, capacità, cicli cognitivi.
- `GET /api/v1/kacf/status`, `/concepts`, `/experiences`, `/reflections`, `/capabilities`
- `POST /api/v1/kacf/acquire`, `/reflect`, `/forget`, `/cycle`, `/learn`, `/implement-capability`, `/propose-capabilities`

### Identity Dashboard (`identity/IdentityDashboard.tsx`)
Gestione identità: stato, report, eventi, autobiografia.
- `GET /api/v1/identity/state`, `/report`, `/events`, `/autobiography`

### Bootstrap Dashboard (`bootstrap/BootstrapDashboard.tsx`)
Bootstrap e snapshot management.
- `GET /api/v1/bootstrap/status`, `/snapshots`
- `POST /api/v1/bootstrap/run`, `/create-snapshot`

### Birth Screen (`CognitiveBirthScreen.tsx`)
Schermata iniziale — selezione snapshot categoria per "far nascere" AEON.
- `GET /api/v1/snapshots/categories`, `/snapshots?group={category}`, `/snapshots/{id}/preview`
- `POST /api/v1/snapshots/load`

---

## Riepilogo Generale

| # | Tab | Componente | Sub-tab | API calls |
|---|-----|-----------|---------|-----------|
| 1 | Chat | `AeonInterface.tsx` | - | 6 |
| 2 | Evolution | `CognitiveEvolutionDashboard.tsx` | - | 8 |
| 3 | Cognitive | `CognitiveDashboard.tsx` | - | 3 |
| 4 | Life | `CognitiveLifeDashboard.tsx` | - | 3 |
| 5 | Language | `LanguageEvolutionDashboard.tsx` | 3+3 | 10 |
| 6 | Concepts | `ConceptEvolutionDashboard.tsx` | - | 5 |
| 7 | Reality | `RealityAlignmentDashboard.tsx` | - | 3 |
| 8 | Substrate | `NeuralSubstrateDashboard.tsx` | - | 1 |
| 9 | Cog. State | `CognitiveStateDashboard.tsx` | - | 2 |
| 10 | Memory | `MemoryView.tsx` | 3 | 1 |
| 11 | Validation | `ValidationDashboard.tsx` | 3 | 5 |
| 12 | 3D Network | `NeuralNetwork3D.tsx` | - | 3 |
| 13 | Web Scan | `WebScanner.tsx` | - | 9 |
| 14 | Files | `FileUploader.tsx` | - | 3 |
| 15 | Observatory | `EvolutionObservatoryDashboard.tsx` | - | 2 |
| 16 | Cog. Obs. | `CognitiveObservatory.tsx` | 7 | 7 |
| 17 | Algebra | `CognitiveAlgebraTab.tsx` | 7 | 6 |
| 18 | Snapshots | `LineageDashboard.tsx` | 4 | 9 |
| 19 | System | `SystemMonitor.tsx` | 3 | 3 (SSE/polling) |
| 20 | Demo | `DemoGuide.tsx` | - | 0 |
| 21 | How To | `HowTo.tsx` | - | 0 |
| - | Fabric | `FabricDashboard.tsx` | - | 8 |
| - | KACF | `KACFDashboard.tsx` | - | 11 |
| - | Identity | `IdentityDashboard.tsx` | - | 4 |
| - | Bootstrap | `BootstrapDashboard.tsx` | - | 4 |
| - | Birth Screen | `CognitiveBirthScreen.tsx` | - | 4 |

**Totale viste:** 22 tab + 5 dashboard = **27**
**Totale endpoint API utilizzati:** ~140+
**Tecnologie frontend:** Next.js, TypeScript, Tailwind CSS, Zustand (store), Three.js (3D), SSE (real-time)

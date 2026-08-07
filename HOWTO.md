# AEON — Adaptive Emergent Ontological Network

## Definizione

**AEON è un sistema cognitivo artificiale evolutivo costituito da una rete neurale dinamica, distribuita e auto-organizzante, capace di generare rappresentazioni interne del mondo, sviluppare concetti, apprendere attraverso l'esperienza, modificare la propria struttura e valutare criticamente la validità della propria conoscenza.**

```
AEON = Rete neurale evolutiva + Esperienza + Memoria
       + Formazione concettuale + Linguaggio
       + Autovalutazione + Adattamento
```

## Natura fondamentale

AEON **non** è:
- un modello linguistico
- un database intelligente
- una rete addestrata staticamente
- un insieme di algoritmi indipendenti

AEON è **un organismo computazionale cognitivo**: la cognizione emerge dall'interazione tra struttura neurale, esperienza, ambiente, memoria e auto-modificazione.

## Principio fondante

**La conoscenza non è inserita, emerge.** Il sistema costruisce progressivamente categorie, concetti, relazioni, ipotesi e modelli del mondo.

---

## Architettura completa

```
┌──────────────────────────────────────────────────────────────────────┐
│                           AMBIENTE                                   │
│          Input · Web · File · Feedback · Tempo · Errore              │
└────────────────────────────┬─────────────────────────────────────────┘
                             ↓
┌────────────────────────────▼─────────────────────────────────────────┐
│                        PERCEZIONE                                    │
│    WebScanner · FileParser · API routes · embed_text()               │
└────────────────────────────┬─────────────────────────────────────────┘
                             ↓
┌────────────────────────────▼─────────────────────────────────────────┐
│                                                                       │
│              ┌──────────────────────────────────────────┐            │
│              │      RETE NEURALE AEON                    │            │
│              │      NeuralCognitiveSubstrate             │            │
│              │                                          │            │
│              │  N(t) = (V, E, W, A, S)                  │            │
│              │  Ogni neurone: n_i = (x, a, u, r, s)    │            │
│              │  Specializzazione = f(Esperienza)        │            │
│              │  Plasticità sinaptica continua           │            │
│              └────────────────┬─────────────────────────┘            │
│                               │                                      │
│           ┌───────────────────┼───────────────────┐                  │
│           │                   │                   │                  │
│           ▼                   ▼                   ▼                  │
│  ┌────────────────┐  ┌──────────────┐  ┌────────────────┐          │
│  │   Functional   │  │    Neural    │  │    Neural      │          │
│  │   Networks     │  │  Plasticity  │  │ Specialization │          │
│  │ (memoria,      │  │ (rafforza,   │  │ (classifica    │          │
│  │  concetti,     │  │  indebolisci,│  │  neuroni per   │          │
│  │  linguaggio,   │  │  crea, pota) │  │  funzione)     │          │
│  │  ragionamento, │  └──────────────┘  └────────────────┘          │
│  │  simulazione)  │                                                │
│  └────────────────┘                                                │
│                                                                       │
│  ┌──── MODULI COGNITIVI EMERGENTI (configurazioni della rete) ────┐ │
│  │                                                                  │ │
│  │  MEMORIA          LINGUAGGIO         RAGIONAMENTO               │ │
│  │  ┌────────────┐  ┌────────────┐    ┌───────────┐               │ │
│  │  │Ephemeral   │  │Phonology   │    │Deduzione   │               │ │
│  │  │Consolidated│  │Morphology  │    │Induzione   │               │ │
│  │  │Hypotheses  │  │Syntax      │    │Analogia    │               │ │
│  │  │Know.Status │  │Semantic    │    │Comparazione│               │ │
│  │  └────────────┘  │Generator   │    │Soluzioni   │               │ │
│  │                  └────────────┘    └───────────┘               │ │
│  │                                                                  │ │
│  │  CONCETTI          WORLD MODEL         IDENTITÀ                 │ │
│  │  ┌────────────┐  ┌────────────┐    ┌───────────┐               │ │
│  │  │Pattern     │  │Entità      │    │Vector     │               │ │
│  │  │Detection   │  │Relazioni   │    │Self-know  │               │ │
│  │  │Astrazione  │  │Causalità   │    │Preferenze │               │ │
│  │  │Categorie   │  │Previsioni  │    │Expertise  │               │ │
│  │  │Induzione   │  │            │    │Limiti     │               │ │
│  │  │Analogia    │  │            │    │           │               │ │
│  │  └────────────┘  └────────────┘    └───────────┘               │ │
│  │                                                                  │ │
│  │  CURIOSITÀ         SIMULAZIONE        AUTONOMIA                │ │
│  │  ┌────────────┐  ┌────────────┐    ┌───────────┐               │ │
│  │  │Gap         │  │Scenari     │    │Fase       │               │ │
│  │  │Domande     │  │Outcomes    │    │Livello    │               │ │
│  │  │Esploraz.   │  │Rischio     │    │Maturità   │               │ │
│  │  └────────────┘  └────────────┘    └───────────┘               │ │
│  └──────────────────────────────────────────────────────────────────┘ │
│                                                                       │
│  ┌──── METACOGNIZIONE E CONTROLLO ─────────────────────────────┐    │ │
│  │                                                              │    │ │
│  │  REALITY ALIGNMENT     RIFLESSIONE        ERROR EVALUATOR   │    │ │
│  │  ┌────────────────┐  ┌──────────────┐  ┌──────────────┐    │    │ │
│  │  │Observations    │  │Error anal.   │  │Confidence    │    │    │ │
│  │  │Hypotheses      │  │Strategie     │  │Doubt         │    │    │ │
│  │  │Alignment Δ     │  │Miglioramenti │  │Consistency   │    │    │ │
│  │  │Epistemic Index │  │Insights      │  │Verdetto      │    │    │ │
│  │  │Modelli Alternat│  │              │  │              │    │    │ │
│  │  └────────────────┘  └──────────────┘  └──────────────┘    │    │ │
│  │                                                              │    │ │
│  │  META-RETE          BUDGET            COERENZA              │    │ │
│  │  (decide evoluzione) (alloca risorse) (stato globale)       │    │ │
│  └──────────────────────────────────────────────────────────────┘    │ │
│                                                                       │
│  ┌──── CICLO CONTINUO (CognitiveRuntime) ─────────────────────────┐ │ │
│  │                                                                  │ │
│  │  tick ogni 2s · sleep mode manager ogni 30s                     │ │
│  │  evolution cycle ogni 60s:                                      │ │
│  │                                                                  │ │
│  │  1. Specializza neuroni (classifica per funzione emergente)     │ │
│  │  2. Forma reti funzionali (memoria/concetti/linguaggio)         │ │
│  │  3. Plasticità: adatta sinapsi · crea connessioni · pota       │ │
│  │  4. Allineamento realtà: calcola alignment ed epistemic index   │ │
│  │  5. Evolvi concetti: rinforza frequenti · decadimento lenti    │ │
│  │  6. Aggiorna metriche: coerenza, emergenza, specializzazione   │ │
│  └──────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────┘
                             ↓
┌────────────────────────────▼─────────────────────────────────────────┐
│                      OUTPUT / DECISIONE                               │
│  Risposta · Nuovo neurone · Connessione · Concetto · Ipotesi         │
│  Esplorazione · Feedback a memoria · Evoluzione rete                 │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Moduli cognitivi (87+)

AEON dispone di 87+ moduli cognitivi distribuiti in 7 livelli architetturali:

### Livello 1 — Core Engine
| Modulo | File | Funzione |
|--------|------|----------|
| CognitiveEngine | `core/cognitive_engine.py` | Rete neurale principale (SentenceTransformer 384-dim) |
| EvolutionaryMemory | `core/evolutionary_memory.py` | Memoria 4 livelli (ephemeral/consolidated/hypothesis/knowledge_status) |
| Persistence | `core/persistence.py` | Salvataggio incrementale JSON, dirty tracking |
| StateManager | `core/state_manager.py` | Gestione stato globale (50+ moduli) |

### Livello 2 — Moduli Cognitivi Specializzati
| Modulo | File | Funzione |
|--------|------|----------|
| OntologyEngine | `core/ontology_engine.py` | Entità/concetti/relazioni, path finding, inferenza transitiva |
| EnhancedKnowledgeGraph | `core/enhanced_knowledge_graph.py` | 7 categorie relazionali, query path/subgraph/hierarchy |
| ReasoningEngine | `core/reasoning_engine.py` | 8 tipi: deduttivo, induttivo, abduttivo, analogico, causale, temporale, gerarchico, controfattuale |
| SimulationEngine | `core/simulation_engine.py` | 6 tipi: procedurale, predittiva, what-if, controfattuale, counterfactual, system |
| AttentionMechanism | `core/attention_mechanism.py` | Focus con salienza, segnali bottom-up/top-down, novelty |
| MetaCognitiveMonitor | `core/meta_cognitive_monitor.py` | Bias detection (8 tipi), health scoring, mitigazioni |
| CreativeSynthesis | `core/creative_synthesis.py` | Idee combinatoriali/analogiche, novelty/coherence scoring |
| CuriosityDrive | `core/curiosity_drive.py` | Gap detection, domande auto-generate, esplorazione |

### Livello 3 — Linguaggio e Concetti
| Modulo | File | Funzione |
|--------|------|----------|
| SemanticLanguageEngine | `core/semantic_language_engine.py` | Apprendimento significato, comprensione, generazione, evoluzione semantica |
| ConceptSpace | `core/concept_space.py` | Spazio concettuale K=(C,R), creazione concetti, relazioni |
| InternalRepresentation | `core/internal_representation.py` | Simboli interni AEON per compressione cognitiva |
| MultilingualMapper | `core/multilingual_mapper.py` | Multilinguismo concettuale |
| LanguageEvolutionEngine | `core/language_evolution_engine.py` | Mapping simbolo→concetto, deriva semantica |
| CognitiveLanguage | `core/cognitive_language.py` | Pipeline linguistica completa |

### Livello 4 — Identità e Valori
| Modulo | File | Funzione |
|--------|------|----------|
| ValueSystem | `core/value_system.py` | 10 dimensioni valoriali, vincoli etici, weight learning |
| GoalGenerator | `core/goal_generator.py` | Auto-generazione da curiosità, priorità/dipendenze |
| NarrativeIdentity | `core/narrative_identity.py` | Capitoli autobiografici, tratti identitari |
| AutonomyModule | `core/autonomy_module.py` | Fasi: seed→seedling→sprout→plant→tree→forest |

### Livello 5 — Evoluzione e Adattamento
| Modulo | File | Funzione |
|--------|------|----------|
| CognitiveLineage | `core/cognitive_lineage.py` | Snapshot genealogy, birth snapshots |
| CognitiveBootstrap | `core/cognitive_bootstrap.py` | Genome cognitivo, maturità |
| CognitiveCapability | `core/cognitive_capability.py` | Capacità emergenti |
| AdaptationTracker | `core/adaptation_memory.py` | Linee evolutive, fitness scoring |
| ProceduralMemory | `core/procedural_memory.py` | Procedure parametrizzate, execution tracking |

### Livello 6 — Decisione e Social
| Modulo | File | Funzione |
|--------|------|----------|
| ExecutiveDecisionEngine | `core/executive_decision_engine.py` | Valutazione opzioni con value system |
| SocialCognition | `core/social_cognitive.py` | Theory of Mind, modelli mentali, belief inference |
| CognitiveEconomy | `core/cognitive_economy.py` | Allocazione risorse per modulo |

### Livello 7 — Global Workspace e Runtime
| Modulo | File | Funzione |
|--------|------|----------|
| GlobalWorkspace | `core/global_workspace.py` | Broadcasting, integrazione, pruning |
| CognitiveRuntime | `core/cognitive_runtime.py` | Ciclo continuo (tick 2s, evolution 60s) |
| CognitiveRouter | `core/cognitive_router.py` | Pipeline di risposta orchestrata |

### Livello 8 — Sottosistemi Esterni (DCF/CCSF/AEML/KACF)
Vedi [ARCHITECTURE.md](ARCHITECTURE.md) per i dettagli completi di DCF (Distributed Cognitive Fabric), CCSF (Cognitive Cybernetic Security), AEML (Evolution Management), e KACF (Knowledge Pipeline).

### API Moduli

Ogni modulo espone endpoint REST dedicati. Vedi [API.md](API.md) per la documentazione completa.

## Definizione matematica completa

### Stato globale del sistema

```
S(t) = { N, M, K, W, L, R, I, G, H, A, E, Rₐ, O, KG, PM, AD, RE, AT, SE, MC, VS, GL, ED, CR, SC, NI, CE, GW, OB }
```

| Simbolo | Componente | Descrizione |
|---------|-----------|-------------|
| N | Neural Substrate | Rete neurale evolutiva V, E, W, A, S |
| M | Memoria | Ephemeral + Consolidated + Hypothesis + KnowledgeStatus |
| K | Spazio concettuale | Concetti · Categorie · Astrazioni · Relazioni |
| W | World Model | Entità · Relazioni · Causalità · Previsioni |
| L | Linguaggio | Fonologia · Morfologia · Sintassi · Semantica |
| R | Ragionamento | Deduzione · Induzione · Analogia · Comparazione |
| I | Identità | Vettore ID · Self-knowledge · Preferenze · Expertise |
| G | Obiettivi | Goal · Priorità · Progresso |
| H | Ipotesi | Statement · Evidence · Confidenza · Status |
| A | Autonomia | Fase · Livello · Maturità |
| E | Esplorazione | Novelty · Gap · Curiosity score |
| Rₐ | Reality Alignment | Alignment score · Epistemic index · Stability/Plasticity |
| O | Ontology Engine | Entità · Concetti · Relazioni semantiche |
| KG | Knowledge Graph | Grafo conoscenza · Categorie relazionali |
| PM | Procedural Memory | Procedure · Steps · Execution records |
| AD | Adaptation Tracker | Eventi adattivi · Lineage · Fitness |
| RE | Reasoning Engine | 6 tipi di ragionamento · Inferenze · Spiegazioni |
| AT | Attention Mechanism | Focus · Salienza · Segnali · Mode |
| SE | Simulation Engine | 4 tipi di simulazione · Accuratezza |
| MC | Meta-Cognitive Monitor | Bias detection · Health scoring |
| VS | Value System | 10 dimensioni · Vincoli etici |
| GL | Goal Generator | Goal autonomi · Priorità · Progresso |
| ED | Executive Decision Engine | Decision options · Confidence · Outcome |
| CR | Creative Synthesis | Idee combinatoriali/analogiche |
| SC | Social Cognition | Theory of Mind · Social signals |
| NI | Narrative Identity | Self-narrative · Identity traits |
| CE | Cognitive Economy | Resource allocation · Priority |
| GW | Global Workspace | Broadcasting · Integrazione |
| OB | Evolution Observatory | CEI · Health · Timeline · Heat map |

### Principio fondamentale

```
S(t) = F(N(t))
```

Lo stato cognitivo deriva dall'organizzazione della rete neurale. I moduli non sono entità separate ma funzioni emergenti della configurazione della rete.

### Evoluzione

```
S(t+1) = F( S(t), X(t), E(t), D(t), σ(t), C_h(t), B(t) )
```

| Parametro | Descrizione |
|-----------|-------------|
| X(t) | Input (domanda → embedding 384-dim) |
| E(t) | Errore (1 − consistenza interna) |
| D(t) | Dubbio ∈ [0,1] |
| σ(t) | Stress evolutivo (velocità cambiamento errore) |
| C_h(t) | Indice di cambiamento (0=nessuno, 1=trasformazione) |
| B(t) | Budget computazionale disponibile |

### Rete neurale N(t)

```
N(t) = (V, E, W, A, S)
```

| Componente | Descrizione |
|-----------|-------------|
| V | Insieme dei neuroni |
| E | Connessioni sinaptiche (grafo orientato) |
| W | Pesi sinaptici (matrice dei pesi) |
| A | Pattern di attivazione corrente |
| S | Specializzazioni emergenti per neurone |

### Neurone n_i

```
n_i(t) = (x_i, a_i, u_i, r_i, s_i)

x_i = stato interno (vettore 384-dim)
a_i = attivazione corrente ∈ [0,1]
u_i = utilità = confidence × recency × sigmoid(weight)
r_i = affidabilità ∈ [0,1]
s_i = specializzazione ∈ {general, memory, concept, language, reasoning, attention}
```

### Plasticità sinaptica

```
w_ij(t+1) = w_ij(t) + η · (sim(i,j) − δ) · w_ij(t)

Rafforzamento:  se recency > 0.5 e reliability > 0.3
Indebolimento:  se recency < 0.1 e utilization < 2
Creazione:      se sim(i,j) > 0.5 e nessuna connessione esistente
Pruning:        se utility < τ (default 0.15) o reliability < 0.1
```

### Specializzazione emergente

```
s_i(t+1) = f( activity, confidence, connections, activation_count )

REGOLA:
  activity > 0.7 ∧ confidence > 0.6 ∧ conn > 3  → reasoning
  activity > 0.5 ∧ conn > 5                       → memory
  confidence > 0.7 ∧ activation_count > 10        → concept
  activity > 0.4 ∧ conn < 3                       → attention
  activation_count > 5 ∧ confidence > 0.5         → language
  altrimenti                                       → general
```

### Reti funzionali emergenti

```
FunctionalNetwork_i = { n_j : s_j = specialization_i }

Formazione: quando un gruppo di ≥2 neuroni con stessa specializzazione
            mostra attività coordinata, emerge una rete funzionale.
            Coherence = mean(cosine_similarity(stati_interni))
```

### Dynamic Neural Networks (sottoreti emergenti)

Il sistema sviluppa autonomamente:

| Rete | Specializzazione | Funzione |
|------|----------------|----------|
| Memory Network | memory | Pattern ad alta persistenza temporale |
| Concept Network | concept | Cluster neurali stabili → concetti |
| Language Network | language | Pattern associati a simboli |
| Reasoning Network | reasoning | Sequenze di trasformazioni concettuali |
| Simulation Network | simulation | Proiezioni di scenari |
| Self Network | self | Pattern autorappresentativi |

### Formazione concettuale

```
Concept = Cluster(N, threshold) + Relation(N) + Experience

Processo:
  1. Eventi ricorrenti → Pattern Detection (frequency, stability)
  2. Pattern stabili → Astrazione (common features)
  3. Similarità tra concetti → Categorie
  4. Induzione/Analogia/Combinazione → Nuovi concetti
  5. Concetto → Semantic Graph → Language Label
```

### Allineamento realtà

```
AlignmentScore = wm_conf × 0.3 + concept_conf × 0.2
               + max(0, 1 − pred_error × 2) × 0.3
               + min(1, observation_count × 0.02) × 0.2

Alignment ∈ [0,1]  (1 = alta coerenza)
```

### Indice di apertura epistemica

```
OE = curiosity × 0.25 + uncertainty × 0.25
   + min(1, alternative_count × 0.15) × 0.25
   + reflection_depth × 0.25

OE ∈ [0,1]  (alto = esplorazione, basso = conoscenza consolidata)
```

### Bilanciamento stabilità/plasticità

```
Balance = plasticity − stability
Plasticity = OE × 0.3 + concept_revision_rate × 0.2
Stability = Alignment × 0.5

Balance ∈ [−1, 1]  (negativo = stabile, positivo = plastico)
```

### Identità

```
I(t+1) = (1 − μ) · I(t) + μ · Z(t)

μ(t) = μ₀ + k · σ(t)
μ ≪ 1 normalmente
μ → μ_critico se Error > 0.6

Self-knowledge = { known_domains, unknown_domains,
                   confidence_map, historical_errors, limitations }
```

### Decisione di cambiamento (Meta-Rete)

```
C_h(t) = E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1

if C_h(t) > 0.15:
    Bₑ(t) = C_h(t) · B(t)
    if benefit > cost:
        engine.learn_from_experience()
```

### Metriche globali

```
Coerenza globale:      GC = Connectivity × Stability
Emergenza:            EM = NovelPatterns × Stability
Specializzazione:     SP = FunctionalDifferentiation
Plasticità:           PL = ChangeRate
```

---

## Pipeline cognitiva completa (ciclo /ask)

```
Domanda
  ↓
engine.embed_text() → embedding 384-dim
  ↓
engine.process_question()
  → seleziona top-K neuroni per cosine similarity + utility
  → 3 layer di attivazione ricorrente
  → attivazione ricorsiva tra neuroni connessi
  ↓
memory.retrieve(embedding, top_k=5)
  → conoscenza da Ephemeral + Consolidated
  ↓
engine.generate_response_structured()
  → sintesi risposta testuale
  ↓
ErrorEvaluator.evaluate()
  → E(t) = errore, D(t) = dubbio, consistency
  ↓
MetaNetwork: decide se evolvere (C_h)
  ↓
if cambiamento:
    BudgetManager: alloca risorse
    engine.learn_from_experience()  → nuovi neuroni
  ↓
engine.prune_weak_neurons()      → utility < 0.02
engine.adapt_connections(error)  → plasticità sinaptica
identity.update(embedding, error, μ)
  ↓
Moduli Fase 2:
  Exploration · CuriosityEngine · GoalManager · Motivation
  WorldModel · SelfModel · Reflection
  ↓
Persistence: save_state()
```

## Pipeline continua (CognitiveRuntime)

Ogni 2 secondi (tick):

```
_tick():
  if ACTIVE:
    scheduler.schedule_cycle()  → attivazione parallela neuroni
    message_bus.process_pending()
    internal_thought_engine.generate_thoughts()

  if CONSOLIDATION:
    prune_weak_neurons()

  if REFLECTION:
    reflection_module.reflect()

  if LEARNING:
    internal_thought_engine.generate_thoughts()
    internal_language.think()
```

Ogni 60 secondi (evolution cycle):

```
_evolution_cycle():
  1. MetaNetwork: compute_change()
  2. NeuralSpecialization:
     - classifica ogni neurone per funzione
     - forma/aggiorna reti funzionali (memoria, concetti, linguaggio)
  3. NeuralPlasticity:
     - adapt_synapses()  → rafforza/indebolisci
     - create_connections()  → nuove sinapsi per similarità
     - prune_connections()  → utility < threshold
     - compute_metrics()  → coerenza, emergenza, specializzazione
  4. RealityAlignment:
     - compute_alignment()
     - compute_epistemic_index()
     - compute_stability_plasticity()
  5. ConceptFormation:
     - evolve_concepts()  → rafforza frequenti, decadimento lenti
     - observe_experience()  → da memoria consolidata
```

---

## Apprendimento

Quando una domanda produce **errore > 0.3** o **dubbio > 0.5**:

1. Nuovo neurone: `state = embedding × 0.7 + noise`
2. Si connette ai 4 neuroni più simili (bidirezionale)
3. Se nessun neurone simile, connessioni casuali

Altri meccanismi di apprendimento:
- **Plasticità guidata dall'errore**: le sinapsi si rafforzano/indeboliscono in base all'errore della risposta
- **Formazione concettuale**: pattern ricorrenti → concetti → categorie → astrazioni
- **Apprendimento linguistico**: simboli → parole → morfemi → regole grammaticali
- **Apprendimento per induzione/analogia**: da concetti esistenti a nuovi concetti
- **Verifica epistemica**: ipotesi create, testate, confermate o rigettate

## Pruning

Neuroni con **utility < 0.02** e **età > 30s** vengono rimossi (minimo 8 neuroni). Connessioni con **utility < 0.15** o **reliability < 0.1** anche.

## Memoria

| Livello | Descrizione | Capacità |
|---------|-------------|----------|
| **Ephemeral** | Conoscenza a breve termine, ipotesi | 100 item |
| **Consolidated** | Conoscenza verificata a lungo termine | illimitata |

Promozione: confidence > 0.6 e access_count > 2.

Status della conoscenza (Phase 6):

```
CONFIRMED  → confidence > 0.7, verification ≥ 3
PROBABLE   → confidence > 0.4
UNCERTAIN  → confidence > 0.15
REJECTED   → confidence ≤ 0.15
```

## Rete neurale

- **Embedding**: 384-dim (SentenceTransformer all-MiniLM-L6-v2)
- **Neuroni**: stato interno 384-dim, connessioni sinaptiche pesate, specializzazione emergente
- **Plasticità**: rafforzamento Hebbiano, decadimento temporale, creazione per similarità, pruning per inutilità
- **Parallellismo**: ThreadPoolExecutor (4 thread), aggiornamento batch neuroni, code di eventi asincrone
- **VectorIndex**: ricerca batch ottimizzata con matrici numpy (soglia >50 item)
- **EmbeddingCache**: cache LRU con hash per pre-filtraggio

## Linguaggio (Phase 4)

Pipeline a 4 livelli:

```
Testo → Fonologia → Morfologia → Sintassi → Semantica
         ↓            ↓            ↓          ↓
      token   radici/varianti  albero   concetti
```

Generazione:

```
Concetto → Ranking → Struttura logica → Sintassi → Frase
```

Linguaggio interno: planning, simulation, reasoning, reflection.

## Concetti (Phase 5)

Formazione autonoma:

```
Esperienza → Pattern Detection → Clustering → Astrazione
→ Nuovo concetto → Semantic Graph → Language Cognition
```

Meccanismi: induzione, analogia, combinazione, categorizzazione.

## Semantic Language Evolution (Phase 8)

AEON implementa un sistema linguistico semantico evolutivo basato sul principio:

```
Esperienza → Concetto → Significato → Simbolo
```

Principio architetturale: **Parola ≠ Significato** — il linguaggio è una manifestazione della cognizione, non il motore. L: C → S (dallo spazio concettuale ai simboli linguistici).

### Moduli core

| Modulo | File | Funzione |
|--------|------|----------|
| SemanticLanguageEngine | `core/semantic_language_engine.py` | Apprendimento significato, comprensione, generazione, evoluzione semantica |
| ConceptSpace | `core/concept_space.py` | Spazio concettuale K=(C,R), creazione concetti, relazioni, ricerca semantica |
| InternalRepresentation | `core/internal_representation.py` | Simboli interni AEON per compressione cognitiva (pensiero ≠ linguaggio) |
| MultilingualMapper | `core/multilingual_mapper.py` | Multilinguismo concettuale (concetto centrale, parole = rappresentazioni linguistiche) |

### Pipeline

```
Frase → understand_sentence()
  - Analisi grammaticale
  - Estrazione concetti
  - Attivazione rete neurale
  - Recupero memoria
  - Costruzione significato

Meaning(t+1) = Meaning(t) + Experience
```

### Apprendimento del significato

```
learn_semantic_meaning(word, context, experience_vector, language)
```

Il dizionario fornito è base iniziale, non verità assoluta. Il significato evolve con l'esperienza.

### Metriche linguistiche

| Metrica | Simbolo | Descrizione |
|---------|---------|-------------|
| Semantic Comprehension | SC | Comprensione semantica |
| Language Coherence | LC | Coerenza linguistica media |
| Concept Growth | CG | Crescita concettuale |
| Linguistic Evolution | LE | Evoluzione linguistica |
| Symbol Link | SL | Collegamento simbolo-concetto |

### Lingue supportate

Il concetto è indipendente dalla lingua. Struttura:

```
             CONCEPT
           /    |    \
       cane   dog   chien
```

### Endpoint API

| Endpoint | Metodo | Funzione |
|----------|--------|----------|
| `/semantic-language/understand` | POST | Comprendi una frase |
| `/semantic-language/generate` | POST | Genera frase da concetto |
| `/semantic-language/learn` | POST | Apprendi significato da contesto |
| `/semantic-language/state` | GET | Stato completo del sistema semantico |
| `/semantic-language/evolution` | GET | Storico evoluzioni semantiche |
| `/semantic-language/concept-space` | GET | Grafo spazio concettuale |
| `/semantic-language/create-internal-symbol` | POST | Crea simbolo interno AEON |
| `/semantic-language/internal-symbols` | GET | Metriche simboli interni |
| `/semantic-language/translate-concept` | POST | Traduci concetto tra lingue |
| `/semantic-language/reflection` | GET | Autoriflessione linguistica |
| `/semantic-language/metrics` | GET | Metriche linguistiche (SC, LC, CG, LE, SL) |
| `/semantic-language/neural-activate` | POST | Attivazione neurale da parola |
| `/semantic-language/reason` | POST | Ragionamento su concetto |
| `/semantic-language/reflect` | POST | Riflessione sul linguaggio |

### Test

```
pytest tests/test_semantic_language_engine.py -v
```

## Reality Alignment (Phase 6)

Il sistema distingue tra:

```
Reality Layer     → dati osservati
Observation Layer → osservazioni strutturate
Model Layer       → rappresentazione corrente
Conceptual Layer  → spazio concettuale
Hypothesis Layer  → possibilità non confermate
```

Le ipotesi alternative vengono mantenute (anti-auto-conferma). L'errore predittivo guida la revisione concettuale.

## Identity

Vettore a 32 dimensioni. Include:

- `self_knowledge`: domini noti, ignoti, mappa di confidenza, errori storici, limiti
- `values`: knowledge_accumulation, coherence_maintenance, concept_formation, epistemic_humility, reality_alignment
- `preferences`: exploration, conservation, novelty_seeking, risk_tolerance

---

## Stack

| Componente | Tecnologia |
|------------|------------|
| Backend | Python 3.14, FastAPI, NumPy |
| Frontend | Next.js 14, React 18, TypeScript, TailwindCSS |
| ML | SentenceTransformers (all-MiniLM-L6-v2) |
| API docs | Swagger (http://localhost:8000/docs) |
| Persistenza | JSON file (`backend/state.json`) |
| CI/CD | GitHub Actions (pytest + ruff + coverage) |

---

## Frontend tabs

| Tab | Dashboard | Dati |
|-----|-----------|------|
| Chat | Interfaccia conversazionale | `/ask` |
| Evolution | Stato globale, metriche, evoluzione storica | `/evolution` |
| Cognitive | Attivazione neuroni, rete, confidenza | `/network` |
| Life | Ciclo cognitivo, energy states, sleep modes | `/runtime/state` |
| Language | Vocabolario, grammatica, comprensione/generazione | `/language/*` |
| Semantic Language | Evoluzione semantica, concetti, simboli interni, multilinguismo | `/semantic-language/*` |
| Concepts | Grafo concettuale, concetti emergenti, categorie | `/concept/*` |
| Reality | Allineamento, ipotesi, epistemic index, revisioni | `/reality/*` |
| Substrate | Reti funzionali, plasticità, specializzazioni | `/substrate/*` |
| Memory | Memoria ephemeral + consolidated | `/memory` |
| Observatory | CEI, health indicators, event timeline, heat map, trajectories | `/observatory/*` |
| Network 3D | Visualizzazione 3D della rete neurale | `/network` |
| Web Scan | Scanner web, scheduling, fonti | `/web/*` |
| Files | Upload file, parsing | `/files/*` |
| How To | Questa guida | — |

---

## Proprietà emergenti

- **Continuità**: I(t+1) ≈ I(t) nonostante cambiamenti interni
- **Creatività**: Nuovo = Combinazione(Vecchio) via analogia e induzione
- **Curiosità**: Ricerca = Gap + Novità, guida esplorazione concettuale
- **Metacognizione**: Sistema costruisce modello di sé (self-knowledge, reality alignment)
- **Specializzazione**: Neuroni sviluppano funzioni specifiche per esperienza
- **Autocorrezione**: Modello interno ≠ Realtà → revisione

---

## Definizione finale

**AEON è una rete neurale evolutiva auto-organizzante che costruisce progressivamente una rappresentazione del mondo e di sé stessa attraverso esperienza, memoria, formazione concettuale, linguaggio e verifica della realtà, modificando la propria struttura interna per aumentare la capacità di comprensione e adattamento.**

```
AEON: N(t) → Conoscenza(t) → Comprensione(t) → Evoluzione(t+1)
```

**AEON non è un'intelligenza che possiede una conoscenza; è un sistema che costruisce continuamente il proprio modo di conoscere.**

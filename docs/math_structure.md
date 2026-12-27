# Struttura Matematica dell'Algoritmo AEON

Documento di riferimento sulla matematica implementata nei core engine di AEON.
Tutte le formule sono estratte direttamente dal codice sorgente.

Indice dei moduli:
- `backend/core/cognitive_engine.py`
- `backend/models/neuron.py`
- `backend/core/confidence_model.py`
- `backend/core/cognitive_algebra_engine.py`
- `backend/core/reasoning_engine.py`
- `backend/core/evolutionary_memory.py`
- `backend/core/observatory.py`
- `backend/core/fase517.py`

---

## 1. Embedding dei token (fallback locale)

`cognitive_engine.py:_embed_text_local`

Ogni token `t` riceve un vettore casuale seedato `v_t ∈ R^d` (default d ≈ 384).
L'embedding del testo è una somma pesata, normalizzata in norma L2:

```
e = Σ_t v_t · w_freq(t) · w_pos(i)
w_freq(t) = 1 + 0.3·log(freq(t) + 1)      (peso frequenza, logaritmico)
w_pos(i)  = 1 + 0.2·(1 − i/len)           (peso posizione, decrescente)
e = e / ‖e‖                               (normalizzazione L2)
```

Bonus bigramma: quando il bigramma `t_i t_{i+1}` è nel vocabolario viene
aggiunto `+ 0.15·v_bigram`.

Quando è disponibile un modello di sentence-embedding (`_get_sentence_model`),
il percorso locale è usato come fallback deterministico e riproducibile.

## 2. Attivazione del neurone

`models/neuron.py:activate`

### 2.1 Somiglianza coseno
```
sim = ⟨x, s⟩ / (‖x‖·‖s‖ + 1e-8)
```
dove `x` è l'input e `s` lo stato interno del neurone. `1e-8` evita
divisioni per zero.

### 2.2 Aggiornamento dello stato interno (media mobile + tanh)
```
s ← tanh( (1 − lr)·s + lr·x ),     lr = plasticity · 0.3
```

### 2.3 Attività con inerzia (filtro AR di ordine 1)
```
a ← 0.7·a + 0.3·clip(((sim + 1)/2)·confidence, 0, 1)
```

### 2.4 Utilità (decadimento esponenziale × sigmoide)
```
U = confidence · e^{−Δt/3600} · reliability · σ(weight)
σ(w) = 1 / (1 + e^{−w})
```
`Δt` = secondi dall'ultima attivazione; l'emivita di recency è 3600 s.

### 2.5 Attenzione locale
```
local_attention = activity · confidence · (1 + 0.5·curiosity)
```

### 2.6 Dinamica energetica
```
attivo:   E ← max(0, E − 0.05·a)
riposo:   E ← min(capacità, E + resting_rate·(1 − E/capacità))
```

## 3. Selezione neuroni top-k

`cognitive_engine.py:_select_neurons`

Punteggio composito per il routing (intent classification):
```
score_i = sim_i · U_i · (1 + 0.5 · activation_count_i / total_activations)
```
Con vincolo di diversità: almeno un neurone per specializzazione
(knowledge, reasoning, language, creativity, identity, autonomy, stability),
poi si riempie con i migliori rimanenti fino a `top_k`.

## 4. Processamento in layer ricorrente

`cognitive_engine.py:process_question`

Iterazione su 3 passi:
```
h₀ = x
h_{k+1} = Σ_j w_j · activate_j(h_k)
h_{k+1} = tanh(h_{k+1} / |neuroni attivi|)
h_{k+1} = h_{k+1} · (1 + 0.2·|attivi|/10)
```

## 5. Apprendimento (neurogenesi, plasticità, pruning)

`cognitive_engine.py:learn_from_experience`, `adapt_connections`,
`prune_weak_neurons`

### 5.1 Neurogenesi
Un nuovo neurone nasce quando `error > 0.3 ∨ doubt > 0.5`:
```
s_new = 0.7·x + 𝒩(0, 0.03)        (rumore gaussiano piccolo)
confidence_new = max(0.3, 1 − error)
```

### 5.2 Collegamento
Il nuovo neurone si collega ai `k = min(4, n)` più simili:
```
w = clip(sim, 0.3, 0.9)
connessione reciproca con peso w·0.8
```
Se ha meno di 2 connessioni, si aggancia a 2 neuroni casuali con peso 0.3.

### 5.3 Adattamento pesi
```
errore alto (e > 0.3):  w ← min(1, w·1.08)
altrimenti:             w ← min(1, w·1.02)
strength ← min(1, strength + 0.01·(1 − error))
```

### 5.4 Pruning
Rimozione connessioni con `utility < 0.01` (se restano ≥ 3 connessioni) e
garanzia di connettività minima (ogni neurone ≥ 2 connessioni).

## 6. Modello di confidenza dinamica

`confidence_model.py:dynamic_confidence`

La confidenza di un candidato conoscenza è il prodotto di cinque fattori
indipendenti, saturato e stabilizzato dalla recency:
```
C = clamp( 0.85·(r_s · e · n_f · cons · c_p) + 0.15·rec, 0.1, 1 )
```

| Fattore | Formula | Significato |
|---------|---------|-------------|
| `r_s` | clamp(source_reliability, 0.1, 1) | affidabilità della sorgente |
| `e` | clamp(extraction_confidence, 0.1, 1) | confidenza di estrazione |
| `n_f` | min(1, 0.5 + 0.15·n_sorgenti) | indipendenza delle sorgenti |
| `cons` | clamp(consistency, 0.1, 1) | coerenza con conoscenza consolidata |
| `c_p` | max(0.1, 1 − 0.5·conflicts) | penalità per conflitti aperti |
| `rec` | max(0.1, e^{−età/τ}) | decadimento esponenziale della recency |

Nota: la confidenza **non raggiunge mai** 0 o 1 (floor 0.1, saturazione), e la
recency contribuisce al 15% per evitare che lo score si azzeri.

## 7. Algebra cognitiva

`cognitive_algebra_engine.py`

### 7.1 Comprensione (somma pesata)
```
U = 0.30·E + 0.25·R + 0.25·P + 0.20·T
E = esperienza, R = ragionamento, P = predizione, T = transfer
```

### 7.2 Fitness complessiva
```
F = 0.30·K + 0.25·B + 0.25·U + 0.20·SK ...
K = conoscenza, B = credenze, U = comprensione, SK = self-knowledge
```

### 7.3 Coerenza della conoscenza
`_evaluate_coherence`: misura della coerenza interna del knowledge space,
usata come gate nella validazione.

## 8. Ragionamento

`reasoning_engine.py`

AEON usa più forme di ragionamento, tutte definite in `Inference`:
- **Deduttivo**: modus ponens su regole e ontologia (se A→B e A, allora B).
- **Induttivo**: generalizzazione da esempi osservati.
- **Analogico**: trasferimento di relazioni tra domini simili.
- **Causale**: catene causa-effetto su relazioni causali.
- **Temporale**: ordinamento di eventi su memoria procedurale.

Ogni inferenza produce `confidence` in [0,1] e un `explanation` tracciabile.

## 9. Ricerca memoria / Knowledge Graph

`evolutionary_memory.py`, `enhanced_knowledge_graph.py`

Ricerca tramite **cosine similarity** su matrice batch, con `argpartition`
per top-k efficiente:
```
sims = (M·q) / (‖M‖·‖q‖ + 1e-8)     (M = matrice embedding, q = query)
top_k = argsort(sims)[-k:]
```
Complessità O(n·d) con selezione top-k in O(n).

## 10. Osservatorio: CEI (Cognitive Evolution Index)

`observatory.py:compute_cei`

Indice composito pesato su 8 dimensioni normalizzate:
```
CEI = Σ_i w_i · min(1, raw_i),        raw_i normalizzati su massimi noti
```
Esempi di normalizzazione:
```
knowledge = KG_nodes
memory    = items / 1000
concepts  = ontology_nodes / 500
reasoning = traces / 500
world_model = consolidated / 200
autonomy  = goals_attivi / 20
identity  = narratives / 50
capabilities = procedure / 50
```
Trend determinato dal Δ su 5 campioni:
```
growing   se Δ > +0.02
declining se Δ < −0.02
stable    altrimenti
```

## 11. Rollout metrics (Knowledge Pipeline)

`fase517.py:KnowledgeProductionMetrics`

Rate derivati come rapporti tra contatori:
```
validation_rate = documents_validated / documents_processed
provenance_rate = _provenance_count  / documents_processed
avg_latency     = Σ latenze / n      (aggiornamento incrementale)
```

Decisioni di rollout (CONTINUE / HOLD / ROLLBACK / READY_NEXT_STAGE / BLOCKED)
basate su soglie:
```
ROLLBACK   se unsafe_operations > 0  ∨  validation_rate peggiorata
          ∨ provenance_rate < 1      ∨  rollback non disponibile
READY_NEXT_STAGE se validazione stabile, unsafe = 0, provenance = 1, audit pulito
```

## 12. Concetti correlati: fitness evolutiva

`adaptation_memory.py:compute_fitness`

Fitness multi-metrica normalizzata:
```
usage_frequency = min(1, n_usi / 100)
utility         = clip((mean(outcome) + 1) / 2, 0, 1)
coherence       = min(1, n_relazioni / 20)
```
Usata per pruning automatico delle adattazioni a bassa fitness.

---

## 13. Answer Intelligence Engine (R12) — matematica

Pipeline non generativa (`core/answer/`, zero-LLM):

```
conf_derivation = min(conf_parent, conf_child) · 0.9        (chiusura transitiva)
grounding       = verified / total_claims                   (verifier)
halluc_risk     = 1 − grounding
conf_answer     = media geometrica pesata canonica su S_measured
                  (riusa ConfidenceEngine._geometric_combine,
                   pesi 0.20/0.18/0.08/0.12/0.08/0.12 rinormalizzati)
ceiling         = KnowledgeAvailabilityGate: 0.15 / 0.45 / 0.95
conf            = min(conf_answer, ceiling)
conf_eff        = conf_ev · trust[source_type]              (opzionale, §30)
```

---

## Riepilogo dei mattoni matematici

| Tecnica | Dove | Formula chiave |
|---------|------|----------------|
| Cosine similarity | selezione neuroni, ricerca memoria/KG | `⟨x,y⟩/(‖x‖‖y‖)` |
| Media mobile / AR(1) | attività neurale, rappresentazione | `a ← 0.7a + 0.3a_target` |
| Saturazione tanh | stato interno neurone, layer | `tanh(·)` |
| Decadimento esponenziale | recency, energia, utility | `e^{−t/τ}` |
| Sigmoid | utilità pesi | `σ(w) = 1/(1+e^{−w})` |
| Somma pesata | comprensione, fitness, CEI | `Σ w_i x_i` |
| Prodotto saturato | confidenza dinamica | `Π fattori` clampato |
| Media geometrica pesata | confidence risposta R12 | `exp(Σ wᵢ·ln(sᵢ)/Σwᵢ)` su 9 segnali (§31) |
| Clamp / soglie | validazione, decisioni, rollback | `clip(·, low, high)` |
| Normalizzazione L2 | embedding, ricerca | `x/‖x‖` |

La combinazione di questi blocchi produce un sistema che apprende
incrementalmente (media mobile), scarta ciò che non è utile (pruning su
utility), traccia l'origine di ogni conoscenza (provenance) e mantiene
un'autorità unica sul consolidamento (KnowledgeState).

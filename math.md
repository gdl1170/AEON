# AEON — Formalismo Matematico

## 1. Struttura Algebrica dello Stato Cognitivo

Lo stato cognitivo `S(t)` è un punto in uno spazio prodotto:

```
S(t) = ( O(t), G(t), M(t), D(t), F(t), A(t), C(t), I(t), GW(t) )
```

| Simbolo | Spazio | Descrizione |
|---------|--------|-------------|
| `O(t)` | `ℝ^{N×64}` | Oggetti cognitivi (vettori embedding) |
| `G(t)` | `(V,E)` | Grafo conoscenza (N nodi, M archi tipati) |
| `M(t)` | `WM × SM × EM` | Memoria (working, semantica, episodica) |
| `D(t)` | `[0,1]^6` | Drive (curiosità, incertezza, novità, utilità, rischio, stabilità) |
| `F(t)` | `[0,1]^7` | Fitness (7 dimensioni pesate) |
| `A(t)` | `[0,1]^N` | Attivazioni neurali |
| `C(t)` | `ℝ^{5}` | Coerenza (K, I, D, P, totale) |
| `I(t)` | `ℝ^{k}` | Identità (vettore di tratti) |
| `GW(t)` | `Σ*` | Global Workspace (focus + broadcast) |

### Evoluzione Temporale

```
S(t+1) = F(S(t), X(t), E(t))
       = P_30 ∘ P_29 ∘ ... ∘ P_1 (S(t), X(t))
```

Dove ogni `P_i` è un operatore algebrico sullo stato, e la composizione è sequenziale con **early exit** se l'etica blocca la fase 3. `X(t)` è l'input esterno, `E(t)` è il vettore di esperienza.

---

## 2. Embedding & Similarità

### Embedding di token (MD5 hash → vettore normalizzato)

```
e(t) = [ (h_i/255)·2 − 1 ]_{i=1}^{64},   h = MD5(token)
```

### Embedding di frase (media pesata posizionale + L2)

```
E(T) = Σ w_i·e(t_i) / ‖Σ w_i·e(t_i)‖
w_i = 1 + 0.5·i/|T|
```

### Similarità coseno

```
sim(o₁, o₂) = (v₁ · v₂) / (‖v₁‖·‖v₂‖)
```

---

## 3. Dinamiche del Neurone

### Attivazione

```
σ = cos(x, s_in) = (x · s_in) / (‖x‖·‖s_in‖)
novelty = |σ − a(t)|
```

### Aggiornamento stato interno (con plasticità)

```
s(t+1) ← tanh( (1−α)·s(t) + α·x )
α = P · 0.3
```

### Attività con inerzia

```
a(t+1) = 0.7·a(t) + 0.3·a_target
a_target = clamp( (σ+1)/2 · C , 0, 1 )
```

### Attenzione locale

```
A_local = a · C · (1 + 0.5·curiosity)
```

### Energia

```
if a > 0.3:
    E ← max(0, E − 0.05·a)
else:
    E ← min(E_cap, E + R·(1 − E/E_cap))
```

### Utility neurone (per pruning)

```
U = C · e^{−Δt/3600} · R · sigmoid(w)
```

### Vettore di stato cognitivo del neurone

```
S_i = (A_i, U_i, R_i, E_i, C_i, P_i, M_i)
```

| Simbolo | Descrizione |
|---------|-------------|
| A | activation (livello di attivazione corrente) |
| U | utility (contributo alla rete) |
| R | reliability (accuratezza storica) |
| E | experience (esperienza cumulativa) |
| C | curiosity (drive alla novità) |
| P | plasticity (capacità di cambiamento) |
| M | memory (coerenza memoria locale) |

### Aggiornamento confidenza

```
if σ > 0.4:  C ← min(0.98, C + 0.01·σ)
elif σ < 0:  C ← max(0.1, C − 0.005·|σ|)
if σ > 0.6:  C ← min(0.98, C + 0.015)      (boost extra)
```

### Aggiornamento curiosità

```
drive = novelty·0.4 + info_gap·0.3 + contradiction·0.3
if drive > 0.2:
    curiosity ← min(1, curiosity + 0.03·drive)
else:
    curiosity ← max(0.1, curiosity·0.999)
```

### Aggiornamento affidabilità

```
if success:
    R ← min(1, R + 0.02·(1−R))
else:
    R ← max(0.1, R − 0.02·R)
empirical = success_count / total
R ← 0.7·R + 0.3·empirical
```

---

## 4. Plasticità Sinaptica

### Connessione sinaptica

```
utility(conn) = weight · strength · confidence
```

### Rinforzo (Hebbiano con recenza)

```
Δw = α · (1 + 0.5·R_conn)
recency = e^{−Δt/3600}
if recency > 0.5 ∧ R_conn > 0.3 → strengthen
if recency < 0.1 ∧ utilization < 2 → weaken
```

### Indebolimento

```
weaken(delta):
    w ← max(0.05, w − δ)
    R ← max(0.1, R − 0.3·δ)
    C ← max(0.1, C − 0.2·δ)
```

### Decadimento

```
w ← w · 0.998
strength ← strength · 0.998
if usage_count = 0 ∧ age > 3600:
    w ← w · 0.995
```

### Creazione connessioni (basata su similarità)

```
sim = cos(s_i, s_j)
if sim > 0.5:
    w_ij = max(0.3, sim·0.8)
    create connection(i, j, w_ij)
```

### Potatura

```
keep if utility > 0.15 ∧ reliability > 0.1
```

### Metriche di popolazione

```
connection_density = |E| / (N·(N−1))
global_coherence = mean(cos(s_i, s̄))
global_plasticity = min(1, events/(10N+1))
emergence_rate = specialization_index · global_coherence
```

---

## 5. Memoria

### Evizione working memory

```
evict argmin(o.importance · o.confidence)
when |WM| > capacity
```

### Promozione a memoria semantica

```
store in SM if C ≥ 0.6
store in WM otherwise
```

### Decay memoria semantica

```
remove if importance < 0.1
    AND (now − last_access) > 30 days
```

### Fusione grafo

```
merge if sim(o₁, o₂) ≥ 0.85
```

---

## 6. Sistema dei Drive

```
U = knowledge_uncertainty
N = novelty_score
V = goal_value
R = risk_level
S = stability

goal_relevance = V · (1 − R)
info_gain = U · N
curiosity = min(1, info_gain · V)
```

### Priorità obiettivi

```
priority(obj) = value · uncertainty · info_gain
```

### Bilanciamento exploration/exploitation

```
if cycles < 10 ∨ performance < 0.3 ∨ curiosity > 0.7 → "explore"
if performance > 0.7 → "exploit"
else → "balanced"
```

---

## 7. Fitness Cognitivo

### Versione aeon_core

```
F = 0.20·KQ + 0.15·BA + 0.15·UD + 0.15·PA + 0.15·AR + 0.10·IS + 0.10·LE
```

| Simbolo | Formula | Descrizione |
|---------|---------|-------------|
| KQ | `avg_confidence` | Knowledge quality |
| BA | `beliefs_supported / max(beliefs_total, 1)` | Belief accuracy |
| UD | `understanding_avg_level` | Understanding depth |
| PA | `simulation_prediction_accuracy` | Prediction accuracy |
| AR | `1 − change_rate` | Adaptation rate |
| IS | `identity_stability` | Identity stability |
| LE | `evo_learning_efficiency` | Learning efficiency |

### Versione backend (Algebra Engine)

```
F = 0.20·K + 0.15·B + 0.20·U + 0.15·SK + 0.15·P + 0.15·S

K = coherence_score
B = mean(confidence delle credenze)
U = understanding_level
SK = self_awareness
P = prediction_accuracy
S = simulation_accuracy
```

---

## 8. Comprensione

```
U = 0.30·E + 0.25·R + 0.25·P + 0.20·T
```

| Simbolo | Descrizione |
|---------|-------------|
| E | experience_factor |
| R | reasoning_factor |
| P | prediction_factor |
| T | transfer_factor |

---

## 9. Coerenza Globale

```
K = knowledge_consistency · 0.3
I = identity_stability · 0.25
D = decision_coherence · 0.2
P = min(1, contradictions·0.15) · 0.25

Coherence = clip(K + I + D − P, 0, 1)
```

### Decision coherence

```
D = clip(1 − 4·var(scores), 0, 1)
```

### Moltiplicatori di coerenza

```
autonomy_mult = 0.8 + coherence·0.4
progression_mult = 0.7 + coherence·0.6
```

---

## 10. Attenzione

### Decadimento salienza (esponenziale)

```
s(t) = s₀ · e^{−λ·Δt},   λ = decay_rate
```

### Aggiornamento focus

```
s ← min(1, s · 1.1)     (su refocus)
```

### Livelli di salienza

```
s > 0.8  → CRITICAL
s > 0.5  → HIGH
s > 0.2  → MEDIUM
s > 0.05 → LOW
else     → IGNORE
```

---

## 11. Global Workspace

### Competizione (winner-take-all)

```
winner = argmax salience(rep_i)
```

### Broadcast

Il contenuto vincente viene trasmesso a tutti i moduli.

### Similarità per fusione contenuti

```
sim = cos(emb₁, emb₂) > 0.9  → merge
```

---

## 12. Distanza Cognitiva

Tra due stati `A` e `B`:

```
d(A,B) = (d_K + d_B + d_U + d_I + d_F) / 5

d_X = mean(|a_k − b_k|)   per ogni chiave numerica k nello spazio X
```

---

## 13. Inferenza

### Regola di similarità

```
if sim(o_new, o_existing) > 0.8:
    deduce(o_new IS_A o_existing)
    confidence = sim · 0.9
```

### Tipi di relazione

```
R ∈ { is_a, has_property, part_of, causes, related_to,
       opposes, derived_from, enabled_by, sequence, contradicts }
```

---

## 14. Etica

### Soglie

```
max_confidence_cap = 0.95
importance_delete_threshold = 0.7
confidence_delete_threshold = 0.5
```

### Principi

```
P = { truth_seeking, harm_reduction, cognitive_integrity,
      uncertainty_acknowledgment, source_transparency,
      knowledge_conservation }
```

### Blocco

```
block if severity = "block"
block delete if importance > 0.7 ∨ confidence > 0.5
block auto-reference in is_a relations
```

---

## 15. Evoluzione e Controllore Evolutivo

### Proposta evolutiva

```
estimated_outcome = expected_benefit · (1 − risk)
```

### Valutazione rischio

```
risk_score = proposal.risk
if stability < 0.3:
    risk_score ← min(1, risk_score·1.5)
can_proceed = risk_score < 0.7 ∧ ethical_ok
```

### Approvazione

```
approve if expected_benefit > risk ∧ can_proceed
```

### Misura esito

```
delta = actual_improvement − expected_benefit
success = delta ≥ 0
```

---

## 16. Stato Cognitivo del Neurone (riepilogo)

```
S_i = [A, U, R, E, C, P, M]^T ∈ ℝ⁷

A = activation
U = utility
R = reliability
E = experience
C = curiosity
P = plasticity
M = memory coherence
```

---

## 17. Mappa delle Dipendenze Algebriche

```
Experience X
    │
    ▼
Phase 1: Language      →  E(T) = Σ w·e(t)
    │
    ▼
Phase 2: Concepts      →  O_new = extract(E(T), G)
    │
    ▼
Phase 3: Ethics        →  block if P violated
    │
    ▼
Phase 4: Memory        →  M ← store(O, M)
    │
    ▼
Phase 5: Inference     →  if sim > 0.8 → O_deduced
    │
    ▼
Phase 6: Consolidation →  G ← merge(G, 0.85); M ← decay(M)
    │
    ▼
Phase 7: Metacognition →  conflicts = detect(G)
                          K_level = f(avg_confidence)
    │
    ▼
Phase 8-9: Identity + Stats →  I.update(S_state)
    │
    ▼
Phases 10-30:          →  Read-only metrics from S(t)
    │
    ▼
State Update            →  S(t+1) = merge(S(t), PhaseResults)
```

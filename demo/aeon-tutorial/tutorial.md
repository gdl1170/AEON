# Tutorial AEON — Adaptive Evolutionary Ontological Network

## Cos'è AEON

AEON è un'architettura per entità cognitive artificiali **persistenti**, **evolutive** e **autonome**. A differenza degli LLM tradizionali (statici dopo l'addestramento), un'entità AEON:

- Mantiene una **identità continua** nel tempo
- **Apprende dall'esperienza**, non solo dai dati
- Possiede **memoria storica** strutturata
- **Riflette** sul proprio stato interno (metacognizione)
- **Evolve** la propria organizzazione in modo controllato

```
Stato tradizionale:    Y = f(X)              modello fisso
Stato AEON:            S(t+1) = F(S(t), X(t), E(t))   modello evolutivo
```

## Architettura

Un'entità AEON è composta da moduli intercambiabili:

| Modulo | Ruolo |
|--------|-------|
| **Cognitive Engine** | Nucleo dell'elaborazione |
| **Memory** | Memoria a breve/lungo termine |
| **Identity** | Mantiene la continuità del sé |
| **World Model** | Rappresentazione dell'ambiente |
| **Goal Manager** | Gestione obiettivi |
| **Reflection** | Metacognizione e auto-analisi |
| **Curiosity** | Bilanciamento esplorazione/conservazione |
| **Reasoning** | Ragionamento e inferenza |
| **Simulation** | Simulazione mentale |

## Stati di Autonomia

Un'entità AEON attraversa 4 fasi:

| Fase | α (autonomia) | Comportamento |
|------|--------------|---------------|
| **Formation** | α < 0.3 | Acquisisce info, costruisce memoria |
| **Assisted** | 0.3 < α < 0.6 | Propone soluzioni, valuta alternative |
| **Evolutionary** | 0.6 < α < 0.8 | Modifica parametri, genera strategie |
| **Reflective** | α > 0.8 | Analizza sé stessa, genera obiettivi |

## Implementazione Python

### 1. Installazione

Non esiste un pacchetto pip — AEON è un'architettura. Puoi implementarla seguendo questa guida.

### 2. Struttura base di un'entità

```python
from dataclasses import dataclass, field
from typing import Any
import time
import json

@dataclass
class Experience:
    input: Any
    interpretation: str
    action: str
    result: Any
    evaluation: float  # 0.0 a 1.0
    timestamp: float = field(default_factory=time.time)

@dataclass
class EntityState:
    knowledge: dict = field(default_factory=dict)
    identity_vector: list = field(default_factory=list)
    autonomy: float = 0.0
    memory: list = field(default_factory=list)

class CognitiveEntity:
    def __init__(self, name: str):
        self.name = name
        self.state = EntityState()
        self._creation_time = time.time()
        self._experience_count = 0

    def perceive(self, input_data: Any) -> str:
        interpretation = self._interpret(input_data)
        return interpretation

    def act(self, interpretation: str) -> str:
        action = self._decide(interpretation)
        return action

    def experience(self, input_data: Any, interpretation: str,
                   action: str, result: Any, evaluation: float):
        exp = Experience(input_data, interpretation, action, result, evaluation)
        self.state.memory.append(exp)
        self._experience_count += 1
        self._update_autonomy()
        self._evolve(exp)

    def _interpret(self, data: Any) -> str:
        return f"Ricevuto: {data}"

    def _decide(self, interpretation: str) -> str:
        return f"Elaboro: {interpretazione}"

    def _update_autonomy(self):
        self.state.autonomy = min(1.0, self._experience_count * 0.05)

    def _evolve(self, exp: Experience):
        if exp.evaluation > 0.7:
            key = f"pattern_{len(self.state.knowledge)}"
            self.state.knowledge[key] = {
                "input": str(exp.input),
                "azione": exp.action,
                "successo": True
            }

    def reflect(self) -> dict:
        return {
            "name": self.name,
            "eta": time.time() - self._creation_time,
            "autonomia": self.state.autonomy,
            "esperienze": self._experience_count,
            "conoscenze": len(self.state.knowledge),
            "fase": self._get_phase()
        }

    def _get_phase(self) -> str:
        a = self.state.autonomy
        if a < 0.3: return "Formation"
        if a < 0.6: return "Assisted"
        if a < 0.8: return "Evolutionary"
        return "Reflective"
```

### 3. Utilizzo base

```python
# Crea un'entità
entita = CognitiveEntity("AEON-1")

# Ciclo cognitivo
dato = "Il cielo è nuvoloso"
interpretazione = entita.perceive(dato)
azione = entita.act(interpretazione)
entita.experience(dato, interpretazione, azione, "ok", 0.85)

# Riflessione
print(entita.reflect())
```

### 4. Demo completa

Esegui `python3 demo_aeon.py` per vedere un'entità AEON in azione.

## API Reference

### CognitiveEntity

| Metodo | Descrizione |
|--------|-------------|
| `perceive(input)` | Percepisce un input dall'ambiente |
| `act(interpretation)` | Decide un'azione |
| `experience(input, interp, action, result, eval)` | Registra un'esperienza |
| `reflect()` | Ritorna lo stato interno completo |

### Experience

| Campo | Tipo | Descrizione |
|-------|------|-------------|
| `input` | Any | Dato ricevuto |
| `interpretation` | str | Interpretazione dell'entità |
| `action` | str | Azione eseguita |
| `result` | Any | Risultato ottenuto |
| `evaluation` | float | Valutazione (0..1) |

## Evoluzione dell'entità

1. **Ogni esperienza** modifica la conoscenza
2. **Ogni modifica** contribuisce all'identità
3. **L'identità** influenza le decisioni future
4. **La riflessione** permette il meta-apprendimento

```
Percepi → Interpreta → Agisci → Valuta → Apprendi → Evolvi
                                    ↕
                               Riflessione
```

## Ciclo di vita completo

```python
entita = CognitiveEntity("Esploratore-1")

for ciclo in range(20):
    stimolo = f"stimolo_{ciclo}"
    interp = entita.perceive(stimolo)
    azione = entita.act(interp)
    # Simula risultato casuale
    eval = min(1.0, (ciclo + 1) * 0.05)
    entita.experience(stimolo, interp, azione, "successo", eval)
    print(f"[{entita._get_phase():12s}] α={entita.state.autonomy:.2f} "
          f"| esperienze={entita._experience_count}")
```

## Concetti chiave

- **Persistenza**: l'entità vive nel tempo, non per richieste
- **Continuità**: l'identità evolve ma rimane riconoscibile
- **Memoria evolutiva**: ogni ricordo ha contesto, affidabilità, utilizzo
- **Esperienza ≠ Informazione**: dati identici → esperienze diverse
- **Autonomia progressiva**: l'entità guadagna libertà con la maturità
- **Metacognizione**: l'entità osserva sé stessa

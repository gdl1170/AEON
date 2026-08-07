#!/usr/bin/env python3
"""
AEON — Adaptive Evolutionary Ontological Network
Demo interattiva di un'entita cognitiva artificiale evolutiva.
"""

from dataclasses import dataclass, field
from typing import Any
import time
import random


@dataclass
class Experience:
    input: Any
    interpretation: str
    action: str
    result: Any
    evaluation: float
    timestamp: float = field(default_factory=time.time)

    def __repr__(self):
        return (f"  Exp({self.evaluation:.2f}) "
                f"[{str(self.input)[:20]}] -> {self.action}")


@dataclass
class EntityState:
    knowledge: dict = field(default_factory=dict)
    identity_log: list = field(default_factory=list)
    memory: list = field(default_factory=list)
    autonomy: float = 0.0


class CognitiveEntity:
    def __init__(self, name: str):
        self.name = name
        self.state = EntityState()
        self._start_time = time.time()
        self._cycles = 0

    # -- Ciclo cognitivo base --

    def perceive(self, data: Any) -> str:
        self._cycles += 1
        knowledge_context = len(self.state.knowledge)
        return (f"[Conoscenze={knowledge_context}] "
                f"Ricevuto: {data}")

    def act(self, interpretation: str) -> str:
        if self.state.autonomy < 0.3:
            return f"Azione cauta: verifico {interpretation}"
        elif self.state.autonomy < 0.6:
            return f"Azione assistita: elaboro {interpretation}"
        elif self.state.autonomy < 0.8:
            return f"Azione evolutiva: ottimizzo {interpretation}"
        else:
            return f"Azione riflessiva: decido su {interpretation}"

    def experience(self, data: Any, interpretation: str,
                   action: str, result: Any, evaluation: float):
        exp = Experience(data, interpretation, action, result, evaluation)
        self.state.memory.append(exp)
        self._update_autonomy()
        self._evolve(exp)
        self.state.identity_log.append({
            "cycle": self._cycles,
            "autonomy": self.state.autonomy,
            "evaluation": evaluation
        })

    def _update_autonomy(self):
        base = len(self.state.memory) * 0.02
        quality = sum(e.evaluation for e in self.state.memory) / max(1, len(self.state.memory))
        self.state.autonomy = min(1.0, base * 0.5 + quality * 0.5)

    def _evolve(self, exp: Experience):
        if exp.evaluation > 0.6:
            key = f"pattern_{len(self.state.knowledge)}"
            self.state.knowledge[key] = {
                "stimolo": str(exp.input)[:30],
                "azione": exp.action[:30],
                "successo": True,
                "affidabilita": exp.evaluation
            }

    # -- Metacognizione --

    def reflect(self) -> dict:
        return {
            "nome": self.name,
            "cicli": self._cycles,
            "vita": round(time.time() - self._start_time, 1),
            "autonomia": round(self.state.autonomy, 3),
            "fase": self._get_phase(),
            "esperienze": len(self.state.memory),
            "conoscenze": len(self.state.knowledge),
        }

    def _get_phase(self) -> str:
        a = self.state.autonomy
        if a < 0.3:   return "Formation"
        if a < 0.6:   return "Assisted"
        if a < 0.8:   return "Evolutionary"
        return "Reflective"

    # -- Utility --

    def summary(self):
        r = self.reflect()
        print(f"\n{'='*50}")
        print(f"  ENTITA': {r['nome']}")
        print(f"{'='*50}")
        print(f"  Cicli        : {r['cicli']}")
        print(f"  Vita         : {r['vita']}s")
        print(f"  Autonomia    : {r['autonomia']} ({r['fase']})")
        print(f"  Esperienze   : {r['esperienze']}")
        print(f"  Conoscenze   : {r['conoscenze']}")
        print(f"{'='*50}")


# ============================================================
#  DEMO
# ============================================================

def demo_base():
    """Dimostrazione del ciclo cognitivo base."""
    print("\n>>> DEMO BASE: Ciclo cognitivo")
    entita = CognitiveEntity("AEON-Primordiale")

    for i in range(5):
        stimolo = f"segnale_{i}"
        interp = entita.perceive(stimolo)
        azione = entita.act(interp)
        val = random.uniform(0.3, 1.0)
        entita.experience(stimolo, interp, azione, "ok", val)
        print(f"  [{entita._get_phase():12s}] α={entita.state.autonomy:.3f} "
              f"val={val:.2f} | {azione[:40]}...")

    entita.summary()


def demo_evoluzione():
    """Dimostrazione dell'evoluzione attraverso le fasi."""
    print("\n>>> DEMO EVOLUZIONE: Da Formation a Reflective")
    entita = CognitiveEntity("AEON-Evolutivo")

    while entita.state.autonomy < 0.85:
        stimolo = f"stimolo_{entita._cycles}"
        interp = entita.perceive(stimolo)
        azione = entita.act(interp)
        # Valutazione crescente per simulare apprendimento
        val = min(1.0, 0.3 + entita._cycles * 0.04)
        entita.experience(stimolo, interp, azione, "successo", val)
        print(f"  [{entita._get_phase():12s}] α={entita.state.autonomy:.3f} "
              f"ciclo={entita._cycles:2d}", end="")
        if entita._cycles % 5 == 0:
            print(f"  <<< {entita.reflect()['conoscenze']} conoscenze >>>")
        else:
            print()

    entita.summary()


def demo_riflessione():
    """Dimostrazione del meta-apprendimento e riflessione."""
    print("\n>>> DEMO RIFLESSIONE: Metacognizione")
    entita = CognitiveEntity("AEON-Riflessivo")

    pattern_successi = {"A": 0, "B": 0}

    for i in range(12):
        # Simula due tipi di stimoli con esiti diversi
        stimolo = "A" if i % 3 != 0 else "B"
        interp = entita.perceive(stimolo)
        azione = entita.act(interp)
        val = 0.9 if stimolo == "A" else random.uniform(0.1, 0.4)
        entita.experience(stimolo, interp, azione, "ok", val)
        pattern_successi[stimolo] += 1 if val > 0.6 else 0

        if (i + 1) % 4 == 0:
            stato = entita.reflect()
            print(f"  Ciclo {i+1:2d} | α={stato['autonomia']:.3f} "
                  f"fase={stato['fase']:12s} | "
                  f"Successi A={pattern_successi['A']} B={pattern_successi['B']}")

    entita.summary()

    # L'entità ha appreso che lo stimolo "B" è meno affidabile
    print("\n  >> L'entità ha identificato pattern:");
    for k, v in entita.state.knowledge.items():
        if "B" in str(v.get("stimolo", "")):
            print(f"     {k}: {v.get('stimolo')} (affidabilità: {v.get('affidabilita')})")


def demo_interattiva():
    """Demo interattiva: l'utente fornisce input all'entità."""
    print("\n>>> DEMO INTERATTIVA: Parla con AEON")
    entita = CognitiveEntity("AEON-Interattivo")
    print("  Scrivi qualcosa (o 'exit' per uscire, 'stato' per riflettere)\n")

    while True:
        try:
            user_input = input("  Tu > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Uscita.")
            break

        if user_input.lower() in ("exit", "quit"):
            print("  Uscita.")
            break

        if user_input.lower() == "stato":
            entita.summary()
            continue

        interp = entita.perceive(user_input)
        azione = entita.act(interp)
        # Simula valutazione basata sulla lunghezza dell'input
        val = min(1.0, len(user_input) / 50)
        entita.experience(user_input, interp, azione, "ok", val)

        print(f"  AEON > {azione}")
        print(f"         [valutazione={val:.2f}, autonomia={entita.state.autonomy:.3f}]")


def main():
    print("=" * 50)
    print("  AEON — Adaptive Evolutionary Ontological Network")
    print("  Architettura di Entità Cognitiva Artificiale Evolutiva")
    print("=" * 50)

    demo_base()
    demo_evoluzione()
    demo_riflessione()
    demo_interattiva()


if __name__ == "__main__":
    main()

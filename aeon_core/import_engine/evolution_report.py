from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .evolution_controller import EvolutionState


@dataclass
class EvolutionReport:
    evolution_number: int = 0
    document: str = ""
    new_concepts: int = 0
    new_relations: int = 0
    new_categories: int = 0
    contradictions: int = 0
    merges: int = 0
    neurons_created: int = 0
    connections_created: int = 0
    fitness: float = 0.0
    fitness_delta: float = 0.0
    coherence: float = 0.0
    coherence_delta: float = 0.0
    curiosity: float = 0.0
    curiosity_delta: float = 0.0
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "evolution_number": self.evolution_number,
            "document": self.document,
            "new_concepts": self.new_concepts,
            "new_relations": self.new_relations,
            "new_categories": self.new_categories,
            "contradictions": self.contradictions,
            "merges": self.merges,
            "neurons_created": self.neurons_created,
            "connections_created": self.connections_created,
            "fitness": round(self.fitness, 4),
            "fitness_delta": round(self.fitness_delta, 4),
            "coherence": round(self.coherence, 4),
            "coherence_delta": round(self.coherence_delta, 4),
            "curiosity": round(self.curiosity, 4),
            "curiosity_delta": round(self.curiosity_delta, 4),
            "timestamp": self.timestamp,
        }

    def __str__(self) -> str:
        lines = [
            f"Evolution #{self.evolution_number}",
            "",
            f"Documento:",
            f"  {self.document}",
            "",
            f"Nuovi concetti:",
            f"  +{self.new_concepts}",
            "",
            f"Nuove relazioni:",
            f"  +{self.new_relations}",
            "",
            f"Nuove categorie:",
            f"  +{self.new_categories}",
            "",
            f"Contraddizioni:",
            f"  {self.contradictions}",
            "",
            f"Merge:",
            f"  {self.merges}",
            "",
            f"Neuroni creati:",
            f"  {self.neurons_created}",
            "",
            f"Connessioni create:",
            f"  {self.connections_created}",
            "",
            f"Fitness:",
            f"  {self.fitness:+.4f}",
            "",
            f"Coerenza:",
            f"  {self.coherence:+.4f}",
            "",
            f"Curiosità:",
            f"  {self.curiosity:+.4f}",
        ]
        return "\n".join(lines)


class EvolutionReportGenerator:
    def generate(self, document: str, evolution: EvolutionState,
                 new_concepts: int, new_relations: int, new_categories: int,
                 contradictions: int, merges: int,
                 fitness_delta: float, coherence_delta: float,
                 curiosity_delta: float) -> EvolutionReport:
        return EvolutionReport(
            evolution_number=evolution.evolution_number,
            document=document,
            new_concepts=new_concepts,
            new_relations=new_relations,
            new_categories=new_categories,
            contradictions=contradictions,
            merges=merges,
            neurons_created=evolution.neurons_created,
            connections_created=evolution.connections_created,
            fitness=evolution.fitness,
            fitness_delta=fitness_delta,
            coherence=evolution.coherence,
            coherence_delta=coherence_delta,
            curiosity=evolution.curiosity,
            curiosity_delta=curiosity_delta,
            timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

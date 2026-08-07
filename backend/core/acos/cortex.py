"""Evolutionary Cortex.

Evaluates genomes against observed metrics and evolves better configurations
by mutation and crossover. Every evolution is recorded so the kernel can
roll it back.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, List, Optional

from core.acos.genome import CognitiveGenome

log = logging.getLogger(__name__)


class EvolutionaryCortex:
    def __init__(self, population_size: int = 8):
        self.population_size = max(2, population_size)
        self.population: List[CognitiveGenome] = []
        self.history: List[dict] = []
        self.active: Optional[CognitiveGenome] = None

    def seed(self, genome: CognitiveGenome) -> None:
        self.active = genome
        self.population = [CognitiveGenome.from_dict(genome.to_dict())]
        while len(self.population) < self.population_size:
            self.population.append(genome.mutate(rate=0.15))

    def evaluate(self, genome: CognitiveGenome, metrics: Dict[str, float]) -> float:
        return genome.evaluate(metrics)

    def propose(self, genome: CognitiveGenome, metrics: Dict[str, float]) -> dict:
        fitness = self.evaluate(genome, metrics)
        children = [genome.mutate() for _ in range(3)]
        if len(self.population) >= 2:
            a, b = self.population[0], self.population[1]
            children.append(a.crossover(b))
        for child in children:
            self.evaluate(child, metrics)
        best = max(children, key=lambda g: g.fitness)
        better = best.fitness >= fitness
        proposal = {
            "fitness_current": round(fitness, 4),
            "fitness_best_child": round(best.fitness, 4),
            "better": better,
            "genome": best if better else genome,
            "applied": False,
            "time": time.time(),
        }
        self.history.append(
            {
                "time": proposal["time"],
                "fitness_current": proposal["fitness_current"],
                "fitness_best_child": proposal["fitness_best_child"],
                "better": better,
                "fingerprint": proposal["genome"].fingerprint(),
                "applied": False,
            }
        )
        return proposal

    def apply(self, proposal: dict) -> CognitiveGenome:
        genome = proposal.get("genome")
        if genome is None:
            raise ValueError("proposal has no genome")
        self.active = genome
        self.population = sorted(
            self.population + [genome], key=lambda g: g.fitness, reverse=True
        )[: self.population_size]
        if self.history:
            self.history[-1]["applied"] = True
        proposal["applied"] = True
        log.info("Cortex applied genome generation %s (fitness %s)",
                 genome.generation, round(genome.fitness, 4))
        return genome

    def get_state(self) -> dict:
        return {
            "active_fitness": round(self.active.fitness, 4) if self.active else 0.0,
            "active_generation": self.active.generation if self.active else 0,
            "population_size": len(self.population),
            "history": self.history[-20:],
        }

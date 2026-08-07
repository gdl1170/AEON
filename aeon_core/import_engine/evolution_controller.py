from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .cognitive_event import CognitiveEvent, EventSource, MemoryUpdateInfo
from .cognitive_event_types import EvolutionEventType


@dataclass
class EvolutionState:
    total_neurons: int = 0
    total_connections: int = 0
    fitness: float = 0.5
    coherence: float = 1.0
    curiosity: float = 0.5
    evolution_number: int = 0
    neurons_created: int = 0
    connections_created: int = 0
    connections_strengthened: int = 0
    connections_weakened: int = 0
    network_reorganizations: int = 0
    fitness_updates: int = 0


@dataclass
class EvolutionControllerResult:
    events: List[CognitiveEvent] = field(default_factory=list)
    evolution: EvolutionState = field(default_factory=EvolutionState)
    neuron_count: int = 0
    connection_count: int = 0
    fitness_delta: float = 0.0
    coherence_delta: float = 0.0
    curiosity_delta: float = 0.0


class EvolutionController:
    def __init__(self, state: Optional[EvolutionState] = None):
        self.state = state or EvolutionState()
        self.evolution_counter: int = 0

    def process(self, events: List[CognitiveEvent],
                new_concepts: int, new_relations: int,
                merged_count: int, contradiction_count: int) -> EvolutionControllerResult:
        result = EvolutionControllerResult()

        result.evolution.total_neurons = self.state.total_neurons + new_concepts
        result.evolution.total_connections = self.state.total_connections + new_relations

        if new_concepts > 0:
            event = CognitiveEvent(
                event_id=f"evo_neuron_{self.evolution_counter:06d}",
                type="NEURON_CREATED",
                source=EventSource(origin="evolution_controller"),
                input=f"Creati {new_concepts} nuovi neuroni",
                concepts=[],
                confidence=0.8,
                memory_update=MemoryUpdateInfo(working=False, semantic=True, episodic=True),
            )
            result.events.append(event)
            self.evolution_counter += 1

        if new_relations > 0:
            event = CognitiveEvent(
                event_id=f"evo_conn_{self.evolution_counter:06d}",
                type="CONNECTION_CREATED",
                source=EventSource(origin="evolution_controller"),
                input=f"Create {new_relations} nuove connessioni",
                concepts=[],
                confidence=0.8,
                memory_update=MemoryUpdateInfo(working=False, semantic=True, episodic=True),
            )
            result.events.append(event)
            self.evolution_counter += 1

        merged_bonus = merged_count * 0.01
        contradiction_penalty = contradiction_count * 0.02
        new_knowledge_bonus = (new_concepts + new_relations) * 0.001

        result.fitness_delta = new_knowledge_bonus + merged_bonus - contradiction_penalty
        result.evolution.fitness = max(0.0, min(1.0, self.state.fitness + result.fitness_delta))
        result.evolution.fitness_updates += 1

        if contradiction_count > 0:
            coherence_penalty = contradiction_count * 0.01
        else:
            coherence_penalty = 0.0
        new_knowledge_coherence = min(0.01, (new_concepts + new_relations) * 0.0005)
        result.coherence_delta = new_knowledge_coherence - coherence_penalty
        result.evolution.coherence = max(0.0, min(1.0, self.state.coherence + result.coherence_delta))

        if new_concepts > 0:
            curiosity_decay = new_concepts * 0.001
        else:
            curiosity_decay = 0.0
        contradiction_curiosity = contradiction_count * 0.01
        result.curiosity_delta = contradiction_curiosity - curiosity_decay
        result.evolution.curiosity = max(0.0, min(1.0, self.state.curiosity + result.curiosity_delta))

        fitness_event = CognitiveEvent(
            event_id=f"evo_fit_{self.evolution_counter:06d}",
            type="FITNESS_UPDATED",
            source=EventSource(origin="evolution_controller"),
            input=f"Fitness: {result.evolution.fitness:.4f} (delta: {result.fitness_delta:+.4f})",
            concepts=[],
            confidence=0.9,
            memory_update=MemoryUpdateInfo(working=False, semantic=True, episodic=True),
        )
        result.events.append(fitness_event)
        self.evolution_counter += 1

        result.evolution.evolution_number = self.state.evolution_number + 1
        result.evolution.neurons_created = self.state.neurons_created + new_concepts
        result.evolution.connections_created = self.state.connections_created + new_relations

        self.state = result.evolution

        return result

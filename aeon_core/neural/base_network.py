from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Proposal:
    type: str
    target_id: str
    data: dict
    confidence: float
    source: str


@dataclass
class NetworkOutput:
    proposals: list[Proposal] = field(default_factory=list)
    activations: dict[str, float] = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    def add_proposal(self, type_: str, target_id: str, data: dict, confidence: float, source: str):
        self.proposals.append(Proposal(type_, target_id, data, confidence, source))

    def has_proposals(self) -> bool:
        return len(self.proposals) > 0


class BaseNetwork:

    def __init__(self, name: str, n_dims: int = 64):
        self.name = name
        self.n_dims = n_dims
        self.learning_rate: float = 0.1
        self.plasticity: float = 0.5
        self.activation_threshold: float = 0.3

    def forward(self, workspace, objects: dict, graph, memory) -> NetworkOutput:
        raise NotImplementedError

    def learn(self, error: float, context: dict):
        pass

    def reset(self):
        pass

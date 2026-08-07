from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SnapshotCategory(str, Enum):
    EMPTY = "empty"
    EARLY_COGNITION = "early_cognition"
    GENERAL = "general"
    ACADEMIC = "academic"
    RESEARCH = "research"
    BUSINESS = "business"
    SCIENCE = "science"
    ENGINEERING = "engineering"
    MEDICINE = "medicine"
    LEGAL = "legal"
    FINANCE = "finance"
    EDUCATION = "education"
    ENTERPRISE = "enterprise"
    CREATIVE = "creative"
    AUTONOMOUS = "autonomous"
    CONTINUATION = "continuation"


BIRTH_CATEGORY_GROUPS = {
    "New Birth": ["empty", "early_cognition", "general", "academic"],
    "Learning": ["research", "science", "engineering", "education", "creative"],
    "Expert": ["medicine", "legal", "finance"],
    "Enterprise": ["business", "enterprise"],
    "Continue": ["continuation", "autonomous"],
}


@dataclass
class SnapshotLibraryEntry:
    snapshot_id: str = ""
    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    category: SnapshotCategory = SnapshotCategory.EMPTY
    cognitive_age: str = "genesis"
    parent_snapshot: Optional[str] = None

    knowledge_level: float = 0.0
    understanding_level: float = 0.0
    autonomy_level: float = 0.0
    curiosity_level: float = 0.0
    simulation_level: float = 0.0
    prediction_accuracy: float = 0.0
    cognitive_fitness: float = 0.0

    domains: List[str] = field(default_factory=list)
    capabilities: List[str] = field(default_factory=list)
    active_subsystems: List[str] = field(default_factory=list)

    knowledge_state: Dict[str, Any] = field(default_factory=dict)
    belief_state: Dict[str, Any] = field(default_factory=dict)
    understanding_state: Dict[str, Any] = field(default_factory=dict)
    identity_state: Dict[str, Any] = field(default_factory=dict)
    goal_state: Dict[str, Any] = field(default_factory=dict)
    memory_state: Dict[str, Any] = field(default_factory=dict)
    world_model: Dict[str, Any] = field(default_factory=dict)
    causal_model: Dict[str, Any] = field(default_factory=dict)
    ethics_state: Dict[str, Any] = field(default_factory=dict)
    metacognition_state: Dict[str, Any] = field(default_factory=dict)

    creation_date: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "snapshot_id": self.snapshot_id,
            "name": self.name,
            "description": self.description[:200],
            "version": self.version,
            "category": self.category.value,
            "cognitive_age": self.cognitive_age,
            "parent_snapshot": self.parent_snapshot,
            "knowledge_level": round(self.knowledge_level, 4),
            "understanding_level": round(self.understanding_level, 4),
            "autonomy_level": round(self.autonomy_level, 4),
            "curiosity_level": round(self.curiosity_level, 4),
            "simulation_level": round(self.simulation_level, 4),
            "prediction_accuracy": round(self.prediction_accuracy, 4),
            "cognitive_fitness": round(self.cognitive_fitness, 4),
            "domains": self.domains,
            "capabilities": self.capabilities[:10],
            "active_subsystems": self.active_subsystems,
            "creation_date": self.creation_date,
        }


@dataclass
class GenesisEvent:
    event_id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    snapshot_id: str = ""
    snapshot_name: str = ""
    category: str = ""
    timestamp: float = field(default_factory=time.time)
    user_choice: str = ""
    initial_fitness: float = 0.0
    initial_state_hash: str = ""
    lineage_id: str = ""

    def to_dict(self) -> Dict:
        return {
            "event_id": self.event_id,
            "snapshot_id": self.snapshot_id,
            "snapshot_name": self.snapshot_name,
            "category": self.category,
            "timestamp": self.timestamp,
            "user_choice": self.user_choice,
            "initial_fitness": round(self.initial_fitness, 4),
            "initial_state_hash": self.initial_state_hash,
            "lineage_id": self.lineage_id,
        }

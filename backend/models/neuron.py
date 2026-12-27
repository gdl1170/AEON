from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from models.neural_determinism import next_ordinal as _det_ordinal
from models.neural_determinism import uniform as _det_uniform
from models.neural_determinism import vector as _det_vector

# ── Connection ────────────────────────────────────────────────────

@dataclass
class Connection:
    target_id: str
    weight: float
    created_at: float
    last_activated: float
    strength: float = 1.0
    reliability: float = 0.5
    utilization: float = 0.0
    age: float = 0.0
    usage_count: int = 0
    confidence: float = 0.5
    plasticity: float = 0.5

    def utility(self) -> float:
        return self.weight * self.strength * self.confidence

    def strengthen(self, delta: float = 0.05) -> None:
        self.weight = min(1.0, self.weight + delta)
        self.reliability = min(1.0, self.reliability + delta * 0.5)
        self.utilization += 1.0
        self.usage_count += 1
        self.confidence = min(1.0, self.confidence + delta * 0.3)

    def weaken(self, delta: float = 0.02) -> None:
        self.weight = max(0.05, self.weight - delta)
        self.reliability = max(0.1, self.reliability - delta * 0.3)
        self.confidence = max(0.1, self.confidence - delta * 0.2)

    def update_age(self) -> None:
        self.age = time.time() - self.created_at

    def decay(self, factor: float = 0.998) -> None:
        self.weight *= factor
        self.strength *= factor
        if self.usage_count == 0 and self.age > 3600:
            self.weight *= 0.995


# ── SynapticTrace ─────────────────────────────────────────────────

@dataclass
class SynapticTrace:
    timestamp: float
    input_signal: str
    output_signal: str
    error: float
    modified: bool


# ── Local Memory ──────────────────────────────────────────────────

@dataclass
class LocalMemory:
    recent_activations: List[Dict] = field(default_factory=list)
    patterns: List[Dict] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    events: List[Dict] = field(default_factory=list)
    stats: Dict[str, float] = field(default_factory=lambda: {
        "total_activations": 0.0,
        "avg_activation_strength": 0.0,
        "novelty_rate": 0.0,
        "coherence": 0.5,
        "dominant_frequency": 0.0,
    })
    max_size: int = 50

    def record_activation(self, strength: float, context: str = "") -> None:
        self.recent_activations.append({
            "time": time.time(),
            "strength": strength,
            "context": context[:60],
        })
        self.stats["total_activations"] += 1.0
        self.stats["avg_activation_strength"] = (
            0.95 * self.stats["avg_activation_strength"] + 0.05 * strength
        )
        if len(self.recent_activations) > self.max_size:
            self.recent_activations.pop(0)

    def record_pattern(self, pattern: str, confidence: float) -> None:
        for p in self.patterns:
            if p["pattern"] == pattern:
                p["count"] += 1
                p["confidence"] = 0.7 * p["confidence"] + 0.3 * confidence
                p["last_seen"] = time.time()
                return
        self.patterns.append({
            "pattern": pattern,
            "confidence": confidence,
            "count": 1,
            "first_seen": time.time(),
            "last_seen": time.time(),
        })
        if len(self.patterns) > self.max_size:
            self.patterns.pop(0)

    def record_event(self, event_type: str, data: Any) -> None:
        self.events.append({
            "type": event_type,
            "data": data,
            "time": time.time(),
        })
        self.stats["novelty_rate"] = (
            0.9 * self.stats["novelty_rate"] + 0.1 * (0.5 if event_type == "novelty" else 0.1)
        )
        if len(self.events) > self.max_size:
            self.events.pop(0)

    def get_recent_context(self, window: int = 5) -> str:
        recent = self.recent_activations[-window:]
        if not recent:
            return ""
        return " ".join(r["context"] for r in recent if r["context"])


# ── Neuron State tuple ─────────────────────────────────────────────
# S_i = (A_i, U_i, R_i, E_i, C_i, P_i, M_i)
# where:
#   A = activation (current activation level)
#   U = utility (contribution to network)
#   R = reliability (historical accuracy)
#   E = experience (cumulative experience)
#   C = curiosity (novelty drive)
#   P = plasticity (capacity for change)
#   M = memory (local memory state coherence)

@dataclass
class CognitiveState:
    activation: float = 0.0
    utility: float = 0.0
    reliability: float = 0.5
    experience: float = 0.0
    curiosity: float = 0.3
    plasticity: float = 0.5
    memory: float = 0.5

    @property
    def vector(self) -> np.ndarray:
        return np.array([
            self.activation, self.utility, self.reliability,
            self.experience, self.curiosity, self.plasticity, self.memory,
        ])

    def update(self, activation: float = None, utility: float = None,
               reliability: float = None, experience: float = None,
               curiosity: float = None, plasticity: float = None,
               memory: float = None) -> None:
        if activation is not None:
            self.activation = np.clip(activation, 0.0, 1.0)
        if utility is not None:
            self.utility = np.clip(utility, 0.0, 1.0)
        if reliability is not None:
            self.reliability = np.clip(reliability, 0.0, 1.0)
        if experience is not None:
            self.experience = np.clip(experience, 0.0, 1.0)
        if curiosity is not None:
            self.curiosity = np.clip(curiosity, 0.0, 1.0)
        if plasticity is not None:
            self.plasticity = np.clip(plasticity, 0.0, 1.0)
        if memory is not None:
            self.memory = np.clip(memory, 0.0, 1.0)


# ── Neuron ─────────────────────────────────────────────────────────

class Neuron:
    """Micro-unità cognitiva autonoma.

    Ogni neurone è un'unità dinamica di esperienza capace di:
    - apprendere localmente
    - adattare le proprie connessioni
    - sviluppare specializzazione emergente
    - cooperare e competere con altri neuroni
    - dimenticare informazioni obsolete
    - modificare la propria rappresentazione interna
    """

    __slots__ = (
        "id", "internal_state", "representation_vector",
        "connections", "weight", "confidence",
        "activation_count", "last_activation", "creation_time",
        "evolutionary_history",
        "_specialization", "type_locked", "concept_anchor", "specialization_profile",
        "processing_type",
        "reliability", "experience_count", "curiosity_score",
        "memory_trace", "local_identity", "activity_level",
        "synthetic_history", "energy_state", "sleep_mode",
        "internal_goal", "local_attention",
        "local_memory", "cognitive_state",
        "plasticity", "stability",
        "energy_capacity", "resting_rate",
        "success_count", "error_count",
        "_lock",
    )

    def __init__(
        self,
        id: str,
        internal_state: np.ndarray,
        connections: Optional[List[Connection]] = None,
        weight: float = 0.5,
        confidence: float = 0.5,
        activation_count: int = 0,
        last_activation: float = 0.0,
        creation_time: Optional[float] = None,
        specialization: str = "general",
        processing_type: str = "general",
        reliability: float = 0.5,
        experience_count: int = 0,
        curiosity_score: float = 0.3,
        activity_level: float = 0.0,
        energy_state: float = 1.0,
        sleep_mode: str = "ACTIVE",
        plasticity: float = 0.5,
        stability: float = 0.5,
    ) -> None:
        self.id = id
        self.internal_state = internal_state
        self.representation_vector = internal_state.copy()
        self.connections = connections or []
        self.weight = weight
        self.confidence = confidence
        self.activation_count = activation_count
        self.last_activation = last_activation
        self.creation_time = creation_time or time.time()
        self.evolutionary_history: List[SynapticTrace] = []
        self.type_locked: bool = False
        #: Label of the consolidated KG concept this neuron represents ("" = none).
        #: Runtime only: rebuilt from the graph at every boot, never serialised.
        self.concept_anchor: str = ""
        self._specialization = specialization
        self.specialization_profile: Dict[str, float] = defaultdict(float)
        self.processing_type = processing_type
        self.reliability = reliability
        self.experience_count = experience_count
        self.curiosity_score = curiosity_score
        self.memory_trace: List[str] = []
        # Deterministic: identity draw must not consume the process-global RNG.
        # Not on the numeric confidence path (serialization only), but leaving a
        # global draw here would keep the shared stream order-dependent.
        self.local_identity: np.ndarray = _det_vector(16, "neuron.local_identity", self.id) * 0.1
        self.activity_level = activity_level
        self.synthetic_history: List[str] = []
        self.energy_state = energy_state
        self.sleep_mode = sleep_mode
        self.internal_goal: Optional[str] = None
        self.local_attention = 0.0

        # New fields
        self.local_memory = LocalMemory()
        self.cognitive_state = CognitiveState(
            activation=activity_level,
            utility=0.0,
            reliability=reliability,
            experience=min(1.0, experience_count / 100.0),
            curiosity=curiosity_score,
            plasticity=plasticity,
            memory=0.5,
        )
        self.plasticity = plasticity
        self.stability = stability
        self.energy_capacity = 1.0
        self.resting_rate = 0.02
        self.success_count = 0
        self.error_count = 0
        self._lock = threading.Lock()

    @property
    def specialization(self) -> str:
        return self._specialization

    @specialization.setter
    def specialization(self, value: str) -> None:
        # A seeded neuron keeps its declared type. This is the one place every
        # assigner goes through, so the evolution cycle and the routes that
        # re-analyse specialisations cannot churn it.
        if not self.type_locked:
            self._specialization = value

    @classmethod
    def create(
        cls,
        n_dims: int = 64,
        specialization: str = "general",
        seed: Any = None,
    ) -> Neuron:
        """Create a fresh neuron with deterministic numeric state.

        ``internal_state`` and ``weight`` are drawn from a generator keyed by
        ``seed`` (the caller content, e.g. the experience embedding), so the
        same content yields the same neuron state in any process. When no
        ``seed`` is given a monotonic ordinal is used: distinct within a
        process, identical across processes for an identical call sequence.

        The ``id`` stays a ``uuid4`` key: it is an opaque handle, never part of
        the numeric path, so it cannot influence confidence.
        """
        context = ("neuron.create", specialization, seed if seed is not None else _det_ordinal())
        return cls(
            id=str(uuid.uuid4())[:8],
            internal_state=_det_vector(n_dims, *context, "internal_state") * 0.1,
            weight=_det_uniform(0.5, 1.0, *context, "weight"),
            confidence=0.5,
            creation_time=time.time(),
            specialization=specialization,
        )

    # ── Locking for thread safety ─────────────────────────────────

    def __enter__(self) -> Neuron:
        self._lock.acquire()
        return self

    def __exit__(self, *args) -> None:
        self._lock.release()

    # ── Activation (continuous dynamics) ──────────────────────────

    def activate(self, input_vector: np.ndarray) -> np.ndarray:
        with self:
            self.activation_count += 1
            self.experience_count += 1
            self.last_activation = time.time()

            # Energy cost of activation
            self.energy_state = max(0.0, self.energy_state - 0.05 * (1.0 - self.activity_level))

            # Continuous activation dynamics
            sim = float(np.dot(input_vector, self.internal_state) / (
                np.linalg.norm(input_vector) * np.linalg.norm(self.internal_state) + 1e-8
            ))
            novelty = abs(sim - self.cognitive_state.activation)

            # Update internal state incrementally
            lr = self.plasticity * 0.3
            self.internal_state = (1.0 - lr) * self.internal_state + lr * input_vector
            self.internal_state = np.tanh(self.internal_state)

            # Update representation vector (incremental)
            self.representation_vector = (
                0.9 * self.representation_vector + 0.1 * self.internal_state
            )

            # Activity level with inertia
            target_activity = max(0.0, min(1.0, (sim + 1.0) / 2.0 * self.confidence))
            self.activity_level = 0.7 * self.activity_level + 0.3 * target_activity

            # Update cognitive state
            self.cognitive_state.update(
                activation=self.activity_level,
                reliability=self.reliability,
                experience=min(1.0, self.experience_count / 100.0),
                curiosity=self.curiosity_score,
                plasticity=self.plasticity,
                memory=self._compute_memory_coherence(),
            )

            # Record in local memory
            self.local_memory.record_activation(self.activity_level,
                                                context=f"sim={sim:.3f}")

            # Curiosity increases with novelty
            if novelty > 0.3:
                self.curiosity_score = min(1.0, self.curiosity_score + 0.02 * novelty)
                self.plasticity = min(1.0, self.plasticity + 0.01 * novelty)

            # Reliability update: good match increases reliability
            if sim > 0.3:
                self.reliability = min(1.0, self.reliability + 0.01 * sim)
                self.success_count += 1

            # Confidence grows with positive experiences
            if sim > 0.4:
                self.confidence = min(0.98, self.confidence + 0.01 * sim)
            elif sim < 0.0:
                self.confidence = max(0.1, self.confidence - 0.005 * abs(sim))

            # Extra confidence boost for consistent high similarity
            if sim > 0.6:
                self.confidence = min(0.98, self.confidence + 0.015)

            self.local_attention = self.activity_level * self.confidence * (
                1.0 + 0.5 * self.curiosity_score
            )

            return self.internal_state

    def compute_utility(self) -> float:
        if self.activation_count == 0:
            return 0.0
        recency = np.exp(-(time.time() - self.last_activation) / 3600.0)
        return self.confidence * recency * self.reliability * (
            1.0 / (1.0 + np.exp(-self.weight))
        )

    # ── Energy dynamics ──────────────────────────────────────────

    def update_energy(self) -> None:
        """Energy decreases during activation, recovers during rest."""
        if self.activity_level > 0.3:
            # Active: consume energy
            consumption = 0.05 * self.activity_level
            self.energy_state = max(0.0, self.energy_state - consumption)
        else:
            # Rest: recover energy
            recovery = self.resting_rate * (1.0 - self.energy_state / self.energy_capacity)
            self.energy_state = min(self.energy_capacity, self.energy_state + recovery)

        # Sleep mode based on energy
        if self.energy_state < 0.2:
            self.sleep_mode = "SLEEP"
        elif self.energy_state < 0.5:
            self.sleep_mode = "LEARNING"
        elif self.energy_state > 0.8:
            self.sleep_mode = "ACTIVE"
        else:
            self.sleep_mode = "REFLECTION"

    # ── Plasticity dynamics ──────────────────────────────────────

    def update_plasticity(self, error: float = 0.0, novelty: float = 0.0) -> None:
        """Plasticity increases with error/novelty, decreases with consolidation."""
        if error > 0.3 or novelty > 0.3:
            self.plasticity = min(1.0, self.plasticity + 0.02 * (error + novelty))
        else:
            # Gradual reduction during stable periods
            self.plasticity = max(0.1, self.plasticity * 0.999)

        # Plasticity bounds
        if self.stability > 0.8:
            self.plasticity *= 0.995

    # ── Reliability update ───────────────────────────────────────

    def update_reliability(self, success: bool, consistency: float = 0.5) -> None:
        """Update reliability based on outcome."""
        if success:
            self.success_count += 1
            self.reliability = min(1.0, self.reliability + 0.02 * (1.0 - self.reliability))
        else:
            self.error_count += 1
            self.reliability = max(0.1, self.reliability - 0.02 * self.reliability)

        total = self.success_count + self.error_count
        if total > 0:
            empirical = self.success_count / total
            self.reliability = 0.7 * self.reliability + 0.3 * empirical

        self.cognitive_state.update(reliability=self.reliability)

    # ── Curiosità ────────────────────────────────────────────────

    def update_curiosity(self, novelty: float, info_gap: float = 0.0,
                         contradiction: float = 0.0) -> None:
        drive = novelty * 0.4 + info_gap * 0.3 + contradiction * 0.3
        if drive > 0.2:
            self.curiosity_score = min(1.0, self.curiosity_score + 0.03 * drive)
        else:
            self.curiosity_score = max(0.1, self.curiosity_score * 0.999)

        self.local_memory.stats["novelty_rate"] = (
            0.9 * self.local_memory.stats["novelty_rate"] + 0.1 * novelty
        )
        self.cognitive_state.update(curiosity=self.curiosity_score)

    # ── Specializzazione emergente ───────────────────────────────

    def update_specialization(self) -> str:
        """Develop specialization profile based on experience."""
        # Reset and recalculate from local memory stats
        self.specialization_profile.clear()

        activations = self.local_memory.recent_activations
        if not activations:
            return self.specialization

        # Analyze activation patterns
        avg_strength = np.mean([a["strength"] for a in activations])
        variance = float(np.var([a["strength"] for a in activations])) if len(activations) > 1 else 0.0
        frequency = len(activations) / max(time.time() - self.creation_time, 1)

        # Determine profile dimensions from experience
        self.specialization_profile["memory"] = self._compute_memory_coherence()
        self.specialization_profile["language"] = float(
            self.local_memory.stats["avg_activation_strength"] * 0.3 +
            variance * 0.3 + (1.0 - self.plasticity) * 0.4
        )
        self.specialization_profile["reasoning"] = float(
            self.reliability * 0.4 + avg_strength * 0.3 + self.stability * 0.3
        )
        self.specialization_profile["attention"] = float(
            self.curiosity_score * 0.4 + self.activity_level * 0.3 + frequency * 0.3
        )
        self.specialization_profile["simulation"] = float(
            self.plasticity * 0.4 + variance * 0.3 + self.curiosity_score * 0.3
        )
        self.specialization_profile["concept"] = float(
            len(self.local_memory.patterns) / max(self.local_memory.max_size, 1) * 0.4 +
            self.stability * 0.3 + self.reliability * 0.3
        )
        self.specialization_profile["self"] = float(
            self.stability * 0.4 + self.confidence * 0.3 + self.reliability * 0.3
        )

        # Normalize to [0, 1]
        for k in self.specialization_profile:
            self.specialization_profile[k] = min(1.0, max(0.0, self.specialization_profile[k]))

        # Pick dominant specialization
        if self.specialization_profile:
            dominant = max(self.specialization_profile, key=self.specialization_profile.get)
            dominant_score = self.specialization_profile[dominant]
            if dominant_score > 0.4 and dominant != self.specialization:
                self.specialization = dominant

        return self.specialization

    # ── Connessioni dinamiche ────────────────────────────────────

    def add_connection(self, target_id: str, weight: float) -> Connection:
        conn = Connection(
            target_id=target_id,
            weight=weight,
            created_at=time.time(),
            last_activated=time.time(),
            confidence=0.5,
            plasticity=self.plasticity,
        )
        self.connections.append(conn)
        return conn

    def prune_connections(self, threshold: float = 0.1) -> int:
        before = len(self.connections)
        self.connections = [c for c in self.connections if c.utility() > threshold]
        return before - len(self.connections)

    def adjust_connections_autonomously(self, lr: float = 0.05) -> None:
        if not self.connections:
            return
        decay_factor = np.exp(-self.activity_level * 2.0)
        for conn in self.connections:
            conn.weight = min(1.0, conn.weight * (1.0 + lr * (self.reliability - 0.5)))
            conn.weight = max(0.05, conn.weight)
            conn.strength = max(0.1, conn.strength * decay_factor)
            conn.decay()
            conn.update_age()
            # Reinforce used connections
            if conn.last_activated > time.time() - 60:
                conn.strengthen(0.01 * self.plasticity)
            # Weaken unused connections
            if conn.usage_count == 0 and conn.age > 3600:
                conn.weaken(0.01)
            # Remove useless
            if conn.utility() < 0.01 and len(self.connections) > 3:
                self.connections.remove(conn)

    # ── Decadimento / Dimenticanza ───────────────────────────────

    def decay(self, factor: float = 0.999) -> None:
        self.weight *= factor
        self.confidence *= factor
        self.stability = min(1.0, self.stability + 0.001)
        # Reduce plasticity during stable periods
        if self.stability > 0.8 and self.activity_level < 0.2:
            self.plasticity = max(0.1, self.plasticity * 0.999)

    # ── Decisione di attivazione (dinamica continua) ────────────

    def decide_activation(self, input_signal: np.ndarray, threshold: float = 0.1) -> float:
        """Returns activation probability (continuous, not binary)."""
        if self.energy_state < 0.2:
            return 0.0

        sim = float(np.dot(input_signal, self.internal_state) / (
            np.linalg.norm(input_signal) * np.linalg.norm(self.internal_state) + 1e-8
        ))

        # Energy modulation
        energy_factor = self.energy_state / self.energy_capacity

        # Curiosity boost
        curiosity_boost = 1.0 + 0.5 * self.curiosity_score

        # Plasticity modulation
        plasticity_factor = 1.0 + 0.3 * self.plasticity

        activation_prob = (
            abs(sim) * self.confidence * energy_factor *
            curiosity_boost * plasticity_factor
        )

        return min(1.0, activation_prob)

    # ── Broadcast ────────────────────────────────────────────────

    def broadcast(self, signal: str, neurons: Dict[str, Neuron]) -> List[str]:
        received_by = []
        for conn in self.connections:
            target = neurons.get(conn.target_id)
            if target is not None and conn.weight > 0.1:
                target.memory_trace.append(signal[:60])
                if len(target.memory_trace) > 50:
                    target.memory_trace = target.memory_trace[-50:]
                received_by.append(conn.target_id)
                conn.last_activated = time.time()
                conn.usage_count += 1
        return received_by

    # ── Ciclo di aggiornamento ──────────────────────────────────

    def update_cycle(self, input_signal: Optional[np.ndarray] = None) -> None:
        self.update_energy()

        _delta = time.time() - max(self.last_activation, self.creation_time)

        if self.sleep_mode == "SLEEP":
            self.activity_level = max(0.0, self.activity_level - 0.05)
            self.local_memory.stats["coherence"] = min(
                1.0, self.local_memory.stats["coherence"] + 0.01
            )
            # Higher recovery during sleep
            self.energy_state = min(self.energy_capacity,
                                    self.energy_state + self.resting_rate * 2.0)
        elif self.energy_state > 0.7:
            self.sleep_mode = "ACTIVE"
            self.activity_level = min(1.0, self.activity_level + 0.02)

        # Update connections
        for conn in self.connections:
            conn.update_age()
            if conn.utilization < 1.0 and conn.age > 3600:
                conn.weaken(0.01)
            if conn.reliability > 0.8 and conn.strength < 1.0:
                conn.strength = min(1.0, conn.strength + 0.01)

        # Update cognitive state
        self.cognitive_state.update(
            activation=self.activity_level,
            utility=self.compute_utility(),
            plasticity=self.plasticity,
            memory=self._compute_memory_coherence(),
        )

        # Periodic specialization update
        if self.activation_count > 0 and self.activation_count % 10 == 0:
            self.update_specialization()

    # ── Apprendimento locale ────────────────────────────────────

    def local_learn(self, input_vector: np.ndarray, error: float,
                    reward: float = 0.0) -> None:
        """Local learning rule — no central controller needed."""
        with self:
            # Update representation based on error
            lr = self.plasticity * 0.1
            correction = input_vector - self.internal_state
            self.internal_state += lr * correction * (1.0 - error)
            self.internal_state = np.tanh(self.internal_state)

            # Update confidence
            self.confidence = np.clip(
                self.confidence + 0.01 * (1.0 - error - self.confidence),
                0.05, 0.99
            )

            # Update reliability
            success = error < 0.3
            self.update_reliability(success, consistency=1.0 - error)

            # Plasticity response to error
            self.update_plasticity(error=error)
            self.stability = max(0.1, self.stability - 0.01 * error)

            # Record event
            self.local_memory.record_event(
                "learning", {"error": error, "reward": reward}
            )

            # Reward-based strengthening
            if reward > 0.5:
                for conn in self.connections:
                    conn.strengthen(0.02 * reward)

    # ── Utility interne ─────────────────────────────────────────

    def _compute_memory_coherence(self) -> float:
        """Estimate coherence of local memory."""
        if not self.local_memory.patterns:
            return 0.5
        confs = [p["confidence"] for p in self.local_memory.patterns]
        ages = [time.time() - p["last_seen"] for p in self.local_memory.patterns]
        if not confs:
            return 0.5
        avg_conf = np.mean(confs)
        recency = np.exp(-np.mean(ages) / 3600.0) if ages else 1.0
        coherence = 0.5 * avg_conf + 0.5 * recency
        return float(np.clip(coherence, 0.0, 1.0))

    def get_cognitive_state_vector(self) -> np.ndarray:
        return self.cognitive_state.vector

    # ── Serializzazione compatibile ─────────────────────────────

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "internal_state": self.internal_state.tolist(),
            "representation_vector": self.representation_vector.tolist(),
            "local_memory": {
                "recent_activations": self.local_memory.recent_activations[-20:],
                "patterns": self.local_memory.patterns[-20:],
                "concepts": self.local_memory.concepts[-20:],
                "events": self.local_memory.events[-20:],
                "stats": dict(self.local_memory.stats),
            },
            "connections": [
                {
                    "target_id": c.target_id,
                    "weight": c.weight,
                    "strength": c.strength,
                    "reliability": c.reliability,
                    "utilization": c.utilization,
                    "usage_count": c.usage_count,
                    "confidence": c.confidence,
                    "age": c.age,
                    "created_at": c.created_at,
                    "last_activated": c.last_activated,
                }
                for c in self.connections
            ],
            "weight": self.weight,
            "confidence": self.confidence,
            "activation_count": self.activation_count,
            "experience_count": self.experience_count,
            "reliability": self.reliability,
            "curiosity_score": self.curiosity_score,
            "energy_state": self.energy_state,
            "plasticity": self.plasticity,
            "stability": self.stability,
            "activity_level": self.activity_level,
            "sleep_mode": self.sleep_mode,
            "specialization": self.specialization,
            "specialization_profile": dict(self.specialization_profile),
            "processing_type": self.processing_type,
            "cognitive_state": {
                "activation": self.cognitive_state.activation,
                "utility": self.cognitive_state.utility,
                "reliability": self.cognitive_state.reliability,
                "experience": self.cognitive_state.experience,
                "curiosity": self.cognitive_state.curiosity,
                "plasticity": self.cognitive_state.plasticity,
                "memory": self.cognitive_state.memory,
            },
            "creation_time": self.creation_time,
            "last_activation": self.last_activation,
            "local_attention": self.local_attention,
        }

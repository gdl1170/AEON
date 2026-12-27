from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from models.acal import (
    AlgebraEvent,
    BeliefDelta,
    CognitiveAlgebraState,
    CognitiveDistanceResult,
    CognitiveFitnessScore,
    EvolutionDelta,
    EvolutionTransformation,
    KnowledgeDelta,
    MetacognitionDelta,
    OperatorType,
    SimulationDelta,
    UnderstandingDelta,
)

log = logging.getLogger("aeon")


class KnowledgeIntegrationOperator:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))

    def integrate(self, state: CognitiveAlgebraState, experience: Dict[str, Any]) -> Tuple[CognitiveAlgebraState, KnowledgeDelta]:
        delta = KnowledgeDelta()
        knowledge = dict(state.knowledge_space)
        new_content = experience.get("content", "")
        if new_content:
            current_count = knowledge.get("total_items", 0)
            knowledge["total_items"] = current_count + 1
            knowledge["last_content"] = new_content[:200]
            delta.new_knowledge_items = 1
        new_concepts = experience.get("new_concepts", 0)
        new_relations = experience.get("new_relations", 0)
        if new_concepts:
            kc = knowledge.get("total_concepts", 0)
            knowledge["total_concepts"] = kc + new_concepts
            delta.new_concepts = new_concepts
        if new_relations:
            kr = knowledge.get("total_relations", 0)
            knowledge["total_relations"] = kr + new_relations
            delta.new_relations = new_relations
        before = knowledge.get("total_items", 0)
        after = knowledge.get("total_items", 0)
        delta.knowledge_growth = ((after - before) / max(before, 1))
        delta.coherence_score = self._evaluate_coherence(knowledge)
        state.knowledge_space = knowledge
        state.timestamp = time.time()
        return state, delta

    def _evaluate_coherence(self, knowledge: Dict) -> float:
        total = knowledge.get("total_items", 0)
        _concepts = knowledge.get("total_concepts", 0)
        relations = knowledge.get("total_relations", 0)
        if total == 0:
            return 1.0
        ratio = relations / max(total, 1)
        return min(1.0, 0.3 + 0.7 * min(ratio, 1.0))


class BeliefRevisionOperator:
    def revise(self, state: CognitiveAlgebraState, evidence: Dict[str, Any]) -> Tuple[CognitiveAlgebraState, BeliefDelta]:
        delta = BeliefDelta()
        beliefs = dict(state.belief_space)
        hypothesis = evidence.get("hypothesis", "")
        supports = evidence.get("supports", True)
        confidence_shift = evidence.get("confidence_shift", 0.1)
        if hypothesis:
            current = beliefs.get(hypothesis, {})
            conf = current.get("confidence", 0.5)
            if supports:
                conf = min(1.0, conf + confidence_shift)
            else:
                conf = max(0.0, conf - confidence_shift)
            beliefs[hypothesis] = {
                "confidence": conf,
                "last_updated": time.time(),
                "evidence_count": current.get("evidence_count", 0) + 1,
            }
            delta.beliefs_updated = 1
            delta.confidence_shift = confidence_shift if supports else -confidence_shift
        conflicts = evidence.get("conflicts", [])
        if conflicts:
            delta.conflicts_detected = len(conflicts)
            for c in conflicts:
                beliefs[c] = {"confidence": 0.3, "status": "conflicted", "last_updated": time.time()}
        state.belief_space = beliefs
        state.timestamp = time.time()
        return state, delta


class UnderstandingOperator:
    def __init__(self):
        self.weights = {"experience": 0.30, "reasoning": 0.25, "prediction": 0.25, "transfer": 0.20}

    def map_understanding(self, state: CognitiveAlgebraState, data: Dict[str, Any]) -> Tuple[CognitiveAlgebraState, UnderstandingDelta]:
        delta = UnderstandingDelta()
        understanding = dict(state.understanding_space)
        E = data.get("experience_factor", understanding.get("experience_factor", 0.0))
        R = data.get("reasoning_factor", understanding.get("reasoning_factor", 0.0))
        P = data.get("prediction_factor", understanding.get("prediction_factor", 0.0))
        T = data.get("transfer_factor", understanding.get("transfer_factor", 0.0))
        U = (
            self.weights["experience"] * E +
            self.weights["reasoning"] * R +
            self.weights["prediction"] * P +
            self.weights["transfer"] * T
        )
        understanding["level"] = round(U, 4)
        understanding["experience_factor"] = E
        understanding["reasoning_factor"] = R
        understanding["prediction_factor"] = P
        understanding["transfer_factor"] = T
        understanding["timestamp"] = time.time()
        before = understanding.get("level", 0.0)
        delta.understanding_gain = U - before
        delta.depth_increase = max(0.0, delta.understanding_gain * 0.5)
        state.understanding_space = understanding
        state.timestamp = time.time()
        return state, delta


class SimulationOperator:
    def simulate(self, state: CognitiveAlgebraState, action: Dict[str, Any]) -> Tuple[SimulationDelta, Dict[str, Any]]:
        delta = SimulationDelta()
        hypothesis = action.get("hypothesis", "unknown")
        action_type = action.get("type", "prediction")
        predicted_outcome = action.get("expected_outcome", "")
        base_confidence = action.get("confidence", 0.5)
        delta.predictions_made = 1
        delta.confidence = base_confidence
        delta.accuracy = min(1.0, base_confidence + np.random.uniform(-0.1, 0.1))
        alternatives = action.get("alternatives", 2)
        delta.alternative_outcomes = alternatives
        predicted_state = {
            "simulation_id": str(uuid.uuid4())[:12],
            "hypothesis": hypothesis,
            "action_type": action_type,
            "predicted_outcome": predicted_outcome,
            "confidence": base_confidence,
            "alternative_outcomes": [
                f"Alternative {i+1}: scenario diverging from {hypothesis[:30]}"
                for i in range(alternatives)
            ],
            "timestamp": time.time(),
        }
        return delta, predicted_state


class EvolutionOperator:
    def evolve(self, state: CognitiveAlgebraState, protocol: Dict[str, Any]) -> Tuple[CognitiveAlgebraState, EvolutionDelta]:
        delta = EvolutionDelta()
        protocol_name = protocol.get("protocol", "default")
        delta.protocol_applied = protocol_name
        state.knowledge_space["growth_index"] = (
            state.knowledge_space.get("growth_index", 0.0) + 0.1
        )
        state.belief_space["evolution_round"] = (
            state.belief_space.get("evolution_round", 0) + 1
        )
        state.understanding_space["evolution_round"] = (
            state.understanding_space.get("evolution_round", 0) + 1
        )
        events = protocol.get("events", 1)
        delta.events_created = events
        delta.growth_index = state.knowledge_space.get("growth_index", 0.0)
        state.timestamp = time.time()
        return state, delta


class MetacognitionOperator:
    def analyze(self, state: CognitiveAlgebraState, context: Dict[str, Any]) -> Tuple[MetacognitionDelta, Dict[str, Any]]:
        delta = MetacognitionDelta()
        meta = dict(state.metacognition_space)
        knowledge_items = state.knowledge_space.get("total_items", 0)
        understanding_level = state.understanding_space.get("level", 0.0)
        delta.known_unknowns = max(0, knowledge_items - int(knowledge_items * understanding_level))
        delta.understanding_level = understanding_level
        delta.uncertainties = len(state.belief_space) - sum(
            1 for b in state.belief_space.values()
            if isinstance(b, dict) and b.get("confidence", 0) > 0.7
        )
        limits = context.get("limits", [])
        delta.limits_identified = len(limits)
        delta.self_awareness_gain = min(1.0, understanding_level * 0.1)
        meta["known_unknowns"] = delta.known_unknowns
        meta["understanding_level"] = understanding_level
        meta["limits"] = limits
        meta["uncertainties"] = delta.uncertainties
        meta["self_awareness"] = min(1.0, meta.get("self_awareness", 0.0) + delta.self_awareness_gain)
        meta["timestamp"] = time.time()
        state.metacognition_space = meta
        state.timestamp = time.time()
        self_knowledge = {
            "known_unknowns": delta.known_unknowns,
            "understanding_level": understanding_level,
            "limits": limits,
            "uncertainties": delta.uncertainties,
            "self_awareness": meta["self_awareness"],
        }
        return delta, self_knowledge


class CognitiveFitnessCalculator:
    def __init__(self):
        self.weights = {
            "knowledge": 0.20,
            "belief": 0.15,
            "understanding": 0.20,
            "self_knowledge": 0.15,
            "prediction": 0.15,
            "simulation": 0.15,
        }

    def calculate(self, state: CognitiveAlgebraState, extra: Dict[str, float] = None) -> CognitiveFitnessScore:
        score = CognitiveFitnessScore()
        K = min(1.0, state.knowledge_space.get("coherence_score", 0.5) if state.knowledge_space.get("coherence_score") else 0.5)
        B = min(1.0, sum(
            b.get("confidence", 0.5) for b in state.belief_space.values() if isinstance(b, dict)
        ) / max(len(state.belief_space), 1))
        U = state.understanding_space.get("level", 0.0)
        SK = state.metacognition_space.get("self_awareness", 0.0)
        P = extra.get("prediction_accuracy", 0.5) if extra else 0.5
        S = extra.get("simulation_accuracy", 0.5) if extra else 0.5
        score.knowledge = K
        score.belief = B
        score.understanding = U
        score.self_knowledge = SK
        score.prediction = P
        score.simulation = S
        score.overall = (
            self.weights["knowledge"] * K +
            self.weights["belief"] * B +
            self.weights["understanding"] * U +
            self.weights["self_knowledge"] * SK +
            self.weights["prediction"] * P +
            self.weights["simulation"] * S
        )
        score.timestamp = time.time()
        return score


class CognitiveDistance:
    @staticmethod
    def compute(a: CognitiveAlgebraState, b: CognitiveAlgebraState, a_id: str = "", b_id: str = "") -> CognitiveDistanceResult:
        result = CognitiveDistanceResult(state_a_id=a_id, state_b_id=b_id)
        k_dist = CognitiveDistance._dict_distance(a.knowledge_space, b.knowledge_space)
        b_dist = CognitiveDistance._dict_distance(a.belief_space, b.belief_space)
        u_dist = CognitiveDistance._dict_distance(a.understanding_space, b.understanding_space)
        i_dist = CognitiveDistance._dict_distance(a.identity_space, b.identity_space)
        f_dist = CognitiveDistance._fitness_distance(
            a.cognitive_fitness, b.cognitive_fitness
        )
        result.knowledge_distance = k_dist
        result.belief_distance = b_dist
        result.understanding_distance = u_dist
        result.identity_distance = i_dist
        result.fitness_distance = f_dist
        result.distance = (k_dist + b_dist + u_dist + i_dist + f_dist) / 5.0
        result.timestamp = time.time()
        return result

    @staticmethod
    def _dict_distance(a: Dict, b: Dict) -> float:
        all_keys = set(a.keys()) | set(b.keys())
        if not all_keys:
            return 0.0
        total = 0.0
        for k in all_keys:
            va = a.get(k, 0)
            vb = b.get(k, 0)
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                total += abs(float(va) - float(vb))
            elif isinstance(va, dict) and isinstance(vb, dict):
                total += CognitiveDistance._dict_distance(va, vb)
            else:
                total += 0.5 if va != vb else 0.0
        return min(1.0, total / max(len(all_keys), 1))

    @staticmethod
    def _fitness_distance(a: Dict, b: Dict) -> float:
        all_keys = set(a.keys()) | set(b.keys())
        if not all_keys:
            return 0.0
        total = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in all_keys)
        return min(1.0, total / max(len(all_keys), 1))


class CognitiveAlgebraEngine:
    def __init__(self, embed_fn=None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.current_state: CognitiveAlgebraState = CognitiveAlgebraState()
        self.history: List[CognitiveAlgebraState] = []
        self.events: List[AlgebraEvent] = []
        self.transformations: List[EvolutionTransformation] = []
        self.fitness_history: List[CognitiveFitnessScore] = []
        self.knowledge_operator = KnowledgeIntegrationOperator(embed_fn=self.embed_fn)
        self.belief_operator = BeliefRevisionOperator()
        self.understanding_operator = UnderstandingOperator()
        self.simulation_operator = SimulationOperator()
        self.evolution_operator = EvolutionOperator()
        self.metacognition_operator = MetacognitionOperator()
        self.fitness_calculator = CognitiveFitnessCalculator()
        self.distance_calculator = CognitiveDistance()

    def _hash_state(self, state: CognitiveAlgebraState) -> str:
        raw = json.dumps(state.to_dict(), sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _log_event(self, operator: OperatorType, input_state: CognitiveAlgebraState,
                    output_state: CognitiveAlgebraState, delta: Any, confidence: float = 0.0,
                    metadata: Dict = None) -> None:
        event = AlgebraEvent(
            operator=operator,
            input_state_hash=self._hash_state(input_state),
            output_state_hash=self._hash_state(output_state),
            delta=delta.to_dict() if hasattr(delta, "to_dict") else {"raw": str(delta)},
            confidence=confidence,
            metadata=metadata or {},
        )
        self.events.append(event)
        if len(self.events) > 10000:
            self.events = self.events[-5000:]

    def _save_state(self, state: CognitiveAlgebraState) -> None:
        self.history.append(state)
        if len(self.history) > 1000:
            self.history = self.history[-500:]

    def integrate_experience(self, experience: Dict[str, Any]) -> Dict[str, Any]:
        input_state = self.current_state
        new_state, delta = self.knowledge_operator.integrate(input_state, experience)
        self._log_event(OperatorType.KNOWLEDGE_INTEGRATION, input_state, new_state, delta)
        self.current_state = new_state
        self._save_state(new_state)
        return {"delta": delta.to_dict(), "state": new_state.to_dict()}

    def revise_beliefs(self, evidence: Dict[str, Any]) -> Dict[str, Any]:
        input_state = self.current_state
        new_state, delta = self.belief_operator.revise(input_state, evidence)
        self._log_event(OperatorType.BELIEF_REVISION, input_state, new_state, delta)
        self.current_state = new_state
        self._save_state(new_state)
        return {"delta": delta.to_dict(), "state": new_state.to_dict()}

    def evaluate_understanding(self, data: Dict[str, Any]) -> Dict[str, Any]:
        input_state = self.current_state
        new_state, delta = self.understanding_operator.map_understanding(input_state, data)
        self._log_event(OperatorType.UNDERSTANDING_MAPPING, input_state, new_state, delta)
        self.current_state = new_state
        self._save_state(new_state)
        return {"delta": delta.to_dict(), "state": new_state.to_dict()}

    def simulate_future(self, action: Dict[str, Any]) -> Dict[str, Any]:
        delta, predicted_state = self.simulation_operator.simulate(self.current_state, action)
        self._log_event(OperatorType.SIMULATION, self.current_state, self.current_state, delta)
        return {"delta": delta.to_dict(), "predicted_state": predicted_state}

    def evolve_state(self, protocol: Dict[str, Any]) -> Dict[str, Any]:
        input_state = self.current_state
        new_state, delta = self.evolution_operator.evolve(input_state, protocol)
        self._log_event(OperatorType.EVOLUTION, input_state, new_state, delta)
        self.current_state = new_state
        self._save_state(new_state)
        return {"delta": delta.to_dict(), "state": new_state.to_dict()}

    def measure_metacognition(self, context: Dict[str, Any]) -> Dict[str, Any]:
        input_state = self.current_state
        delta, self_knowledge = self.metacognition_operator.analyze(input_state, context)
        self._log_event(OperatorType.METACOGNITION, input_state, self.current_state, delta)
        return {"delta": delta.to_dict(), "self_knowledge": self_knowledge, "state": self.current_state.to_dict()}

    def measure_distance(self, a: CognitiveAlgebraState, b: CognitiveAlgebraState,
                         a_id: str = "", b_id: str = "") -> CognitiveDistanceResult:
        return self.distance_calculator.compute(a, b, a_id, b_id)

    def compare_states(self, state_a_id: str, state_b_id: str) -> Optional[CognitiveDistanceResult]:
        a = None
        b = None
        if state_a_id == "current":
            a = self.current_state
        elif state_a_id.isdigit():
            idx = int(state_a_id)
            if 0 <= idx < len(self.history):
                a = self.history[idx]
        if state_b_id == "current":
            b = self.current_state
        elif state_b_id.isdigit():
            idx = int(state_b_id)
            if 0 <= idx < len(self.history):
                b = self.history[idx]
        if a is None or b is None:
            return None
        return self.distance_calculator.compute(a, b, state_a_id, state_b_id)

    def calculate_fitness(self, extra: Dict[str, float] = None) -> CognitiveFitnessScore:
        score = self.fitness_calculator.calculate(self.current_state, extra)
        self.fitness_history.append(score)
        if len(self.fitness_history) > 1000:
            self.fitness_history = self.fitness_history[-500:]
        self.current_state.cognitive_fitness = score.to_dict()
        return score

    def initialize_from_snapshot(self, snapshot: Dict[str, Any]) -> None:
        state = CognitiveAlgebraState()
        state.knowledge_space = snapshot.get("knowledge_state", {})
        state.belief_space = snapshot.get("belief_state", {})
        state.understanding_space = snapshot.get("understanding_state", {})
        state.identity_space = snapshot.get("identity_state", {})
        state.world_model = snapshot.get("world_model", {})
        state.metacognition_space = snapshot.get("metacognition", {})
        state.cognitive_fitness = snapshot.get("cognitive_fitness", {})
        state.goal_space = {"goals": snapshot.get("goals", [])}
        state.timestamp = time.time()
        self.current_state = state
        self._save_state(state)
        fitness = snapshot.get("cognitive_fitness", {})
        if fitness:
            fs = CognitiveFitnessScore(
                knowledge=fitness.get("knowledge", 0),
                belief=fitness.get("belief", 0),
                understanding=fitness.get("understanding", 0),
                overall=fitness.get("overall", 0),
            )
            self.fitness_history.append(fs)

    def record_transformation(self, source_id: str, target_id: str,
                               operator: OperatorType, experience: Dict,
                               delta_state: Dict, metrics: Dict) -> str:
        t = EvolutionTransformation(
            source_snapshot_id=source_id,
            target_snapshot_id=target_id,
            operator_used=operator,
            experience=experience,
            delta_state=delta_state,
            metrics=metrics,
        )
        self.transformations.append(t)
        if len(self.transformations) > 5000:
            self.transformations = self.transformations[-2500:]
        return t.transformation_id

    def reset_state(self) -> None:
        self.current_state = CognitiveAlgebraState()
        self.history.clear()
        self.fitness_history.clear()
        log.info("CognitiveAlgebraEngine state reset")

    def get_status(self) -> Dict[str, Any]:
        return {
            "active": True,
            "version": "1.0.0",
            "current_state": self.current_state.to_dict(),
            "history_size": len(self.history),
            "events_count": len(self.events),
            "transformations_count": len(self.transformations),
            "fitness_history_size": len(self.fitness_history),
            "fitness": self.fitness_history[-1].to_dict() if self.fitness_history else None,
            "operators": {
                "knowledge_integration": True,
                "belief_revision": True,
                "understanding_mapping": True,
                "simulation": True,
                "evolution": True,
                "metacognition": True,
            },
            "metrics": {
                "fitness_calculator": True,
                "distance_calculator": True,
            },
        }

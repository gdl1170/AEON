from __future__ import annotations

import logging
import time
from typing import Dict, List, Optional

import numpy as np

from models.cognitive_capability import (
    COGNITIVE_MATURITY_MAP,
    CognitiveCapabilityState,
    CapabilityHistoryEntry,
    KnowledgeCoverage,
)

log = logging.getLogger("aeon.capability")


class CognitiveCapabilityEngine:
    def __init__(self):
        self._state: CognitiveCapabilityState = CognitiveCapabilityState()
        self._history: List[CapabilityHistoryEntry] = []
        self._initialized = False

    @property
    def state(self) -> CognitiveCapabilityState:
        return self._state

    @property
    def history(self) -> List[dict]:
        return [h.to_dict() for h in self._history]

    def initialize(self, maturity_key: str = "empty") -> CognitiveCapabilityState:
        caps = COGNITIVE_MATURITY_MAP.get(maturity_key, COGNITIVE_MATURITY_MAP["empty"])
        self._state = CognitiveCapabilityState.from_dict(caps.to_dict())
        self._record_history()
        self._initialized = True
        log.info(f"Capabilities initialized from maturity '{maturity_key}'")
        return self._state

    def load_state(self, state_dict: dict) -> None:
        self._state = CognitiveCapabilityState.from_dict(state_dict)
        self._initialized = True
        log.info("Capabilities loaded from state dict")

    def evolve(self, delta: float = 0.005,
               progression_composite: float = 0.5,
               curiosity_score: float = 0.5,
               coherence_value: float = 0.7,
               contradiction_rate: float = 0.0,
               avg_confidence: float = 0.5,
               autonomy_level: float = 0.5,
               knowledge_growth: float = 0.0) -> Dict[str, float]:
        if not self._initialized:
            return {}
        updates = {}
        s = self._state

        # Reasoning: grows with progression composite
        target_reasoning = 0.3 + 0.7 * progression_composite
        s.reasoning_depth += (target_reasoning - s.reasoning_depth) * 0.05
        updates["reasoning_depth"] = s.reasoning_depth

        # Causal reasoning: grows with knowledge and coherence
        target_causal = 0.2 + 0.4 * avg_confidence + 0.4 * coherence_value
        s.causal_reasoning += (target_causal - s.causal_reasoning) * 0.03
        updates["causal_reasoning"] = s.causal_reasoning

        # Simulation: follows causal
        target_sim = max(0.1, s.causal_reasoning * 0.9)
        s.simulation_capability += (target_sim - s.simulation_capability) * 0.02
        updates["simulation_capability"] = s.simulation_capability

        # Metacognition: improved by contradiction detection
        target_meta = max(0.1, 0.5 + 0.3 * (1 - contradiction_rate))
        s.metacognition_level += (target_meta - s.metacognition_level) * 0.04
        updates["metacognition_level"] = s.metacognition_level

        # Curiosity: decays with knowledge, boosted by contradictions
        target_curiosity = max(0.1, 0.6 - 0.3 * progression_composite + 0.2 * contradiction_rate)
        s.curiosity_profile += (target_curiosity - s.curiosity_profile) * 0.03
        updates["curiosity_profile"] = s.curiosity_profile

        # Autonomy: grows with coherence and confidence
        target_autonomy = 0.2 + 0.4 * coherence_value + 0.4 * autonomy_level
        s.autonomy_level += (target_autonomy - s.autonomy_level) * 0.02
        updates["autonomy_level"] = s.autonomy_level

        # Confidence calibration: knowledge growth improves calibration
        error = abs(avg_confidence - s.confidence_calibration)
        s.confidence_calibration += max(-0.01, min(0.01, (0.5 - error) * 0.02))
        updates["confidence_calibration"] = s.confidence_calibration

        # Uncertainty management: improves with contradictions resolved
        if contradiction_rate < 0.1:
            s.uncertainty_management = min(1.0, s.uncertainty_management + 0.005)
        else:
            s.uncertainty_management = max(0.1, s.uncertainty_management - 0.005)
        updates["uncertainty_management"] = s.uncertainty_management

        # Creativity: mildly correlated with curiosity
        target_creativity = 0.2 + 0.6 * s.curiosity_profile
        s.creativity_level += (target_creativity - s.creativity_level) * 0.01
        updates["creativity_level"] = s.creativity_level

        # Exec complexity: grows with overall capability
        cap_vals = [s.reasoning_depth, s.simulation_capability, s.planning_capability,
                     s.abstraction_level, s.causal_reasoning]
        avg_cap = float(np.mean(cap_vals)) if cap_vals else 0.5
        target_exec = 0.2 + 0.8 * avg_cap
        s.executive_complexity += (target_exec - s.executive_complexity) * 0.02
        updates["executive_complexity"] = s.executive_complexity

        self._record_history()
        return updates

    def apply_experience_growth(self, knowledge_delta: float) -> None:
        eps = knowledge_delta * 0.02
        if eps > 0.001:
            self._state.confidence_calibration = min(1.0, self._state.confidence_calibration + eps * 0.5)
            self._state.uncertainty_management = min(1.0, self._state.uncertainty_management + eps * 0.3)
        self._record_history()

    def get_profile(self) -> List[dict]:
        return self._state.get_profile()

    def get_dashboard(self) -> List[dict]:
        return self._state.summarize_dashboard()

    def get_evolution(self) -> List[dict]:
        if len(self._history) < 2:
            return []
        recent = self._history[-10:]
        result = []
        for entry in recent:
            result.append({
                "timestamp": entry.timestamp,
                "capabilities": dict(entry.capabilities),
            })
        return result

    def _record_history(self) -> None:
        self._history.append(CapabilityHistoryEntry(
            timestamp=time.time(),
            capabilities=self._state.to_dict(),
        ))
        if len(self._history) > 100:
            self._history = self._history[-100:]

    def get_knowledge_coverage(self, sm_state) -> KnowledgeCoverage:
        n_concepts = 0
        n_domains = 0
        domain_coverage: Dict[str, float] = {}

        if hasattr(sm_state, 'bootstrap') and sm_state.bootstrap:
            bs = sm_state.bootstrap
            if hasattr(bs, 'foundation_domains'):
                for d_name, dom in bs.foundation_domains.items():
                    n_domains += 1
                    if hasattr(dom, 'concepts'):
                        n_concepts += len(dom.concepts)
                    if hasattr(dom, 'coverage'):
                        domain_coverage[d_name] = dom.coverage

        cov_pct = min(100.0, (n_concepts / 100.0) * 100) if n_concepts > 0 else 0.0

        missing = [d for d, c in domain_coverage.items() if c < 0.3] if domain_coverage else []

        return KnowledgeCoverage(
            coverage_pct=round(cov_pct, 1),
            domain_count=n_domains,
            concept_count=n_concepts,
            document_count=getattr(sm_state, 'document_count', 0) if hasattr(sm_state, 'document_count') else 0,
            experience_count=getattr(sm_state, 'experience_count', 0) if hasattr(sm_state, 'experience_count') else 0,
            missing_domains=missing[:10],
            domains=domain_coverage,
        )

    def get_state(self) -> dict:
        return {
            "initialized": self._initialized,
            "capabilities": self._state.to_dict(),
            "profile": self.get_profile(),
            "dashboard": self.get_dashboard(),
        }

    def to_dict(self) -> dict:
        return {
            "state": self._state.to_dict(),
            "history": self.history,
            "initialized": self._initialized,
        }

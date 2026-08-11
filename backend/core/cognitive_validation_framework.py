from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import numpy as np


@dataclass
class ValidationSnapshot:
    id: str
    timestamp: float
    label: str

    neural: Dict[str, Any]
    memory: Dict[str, Any]
    concepts: Dict[str, Any]
    language: Dict[str, Any]
    reasoning: Dict[str, Any]
    simulation: Dict[str, Any]
    world_model: Dict[str, Any]
    identity: Dict[str, Any]
    curiosity: Dict[str, Any]
    motivation: Dict[str, Any]
    autonomy: Dict[str, Any]
    reflection: Dict[str, Any]
    reality_alignment: Dict[str, Any]
    global_state: Dict[str, Any]


@dataclass
class RegressionReport:
    has_regression: bool
    lost_concepts: List[str]
    lost_memory_items: List[str]
    reasoning_decline: Optional[float]
    autonomy_decline: Optional[float]
    identity_instability: Optional[float]
    language_inconsistencies: List[str]
    details: str


@dataclass
class MetricDelta:
    current: float
    previous: float
    delta: float
    delta_pct: float

    def is_positive(self) -> bool:
        return self.delta >= 0

    def is_regression(self, threshold: float = -0.05) -> bool:
        return self.delta_pct < threshold


@dataclass
class CognitiveReport:
    snapshot_id_t0: str
    snapshot_id_t1: str
    timestamp: float

    neural: Dict[str, Any]
    memory: Dict[str, Any]
    concepts: Dict[str, Any]
    language: Dict[str, Any]
    reasoning: Dict[str, Any]
    simulation: Dict[str, Any]
    world_model: Dict[str, Any]
    identity: Dict[str, Any]
    curiosity: Dict[str, Any]
    motivation: Dict[str, Any]
    autonomy: Dict[str, Any]
    reflection: Dict[str, Any]
    reality_alignment: Dict[str, Any]

    cognitive_health_score: float
    evolution_index: float
    cei_score: float
    cei_components: Dict[str, float]
    regressions: RegressionReport
    strengths: List[str]
    suggestions: List[str]
    most_active_modules: List[str]
    least_active_modules: List[str]
    observed_interactions: List[str]


class CognitiveValidationFramework:
    def __init__(self) -> None:
        self.snapshots: Dict[str, ValidationSnapshot] = {}
        self.reports: List[CognitiveReport] = []
        self.history: List[Dict[str, Any]] = []
        self._active: bool = False
        self._current_session: Optional[str] = None
        self._t0: Optional[ValidationSnapshot] = None

        self._module_refs: Dict[str, Any] = {}

    def bind_modules(self, **modules: Any) -> None:
        self._module_refs.update(modules)

    def _get(self, name: str, default: Any = None) -> Any:
        return self._module_refs.get(name, default)

    @property
    def active(self) -> bool:
        return self._active

    def start_session(self, label: str = "") -> str:
        sid = str(uuid.uuid4())[:8]
        self._current_session = sid
        self._active = True
        snapshot = self._capture_snapshot(f"T0: {label}" if label else "T0", snapshot_id=sid)
        self.snapshots[sid] = snapshot
        self._t0 = snapshot
        self.history.append({
            "event": "session_start",
            "session_id": sid,
            "timestamp": time.time(),
            "snapshot_id": snapshot.id,
        })
        return sid

    def stop_session(self) -> CognitiveReport:
        if not self._active or not self._current_session:
            raise RuntimeError("No active validation session")
        t1 = self._capture_snapshot("T1")
        t0 = self._t0
        if t0 is None:
            raise RuntimeError("T0 snapshot not found")

        self.snapshots[t1.id] = t1
        report = self._compute_report(t0, t1)
        self.reports.append(report)
        self.history.append({
            "event": "session_stop",
            "session_id": self._current_session,
            "timestamp": time.time(),
            "snapshot_id_t0": t0.id,
            "snapshot_id_t1": t1.id,
        })
        self._active = False
        self._current_session = None
        self._t0 = None
        return report

    def get_state(self) -> Dict[str, Any]:
        return {
            "active": self._active,
            "current_session": self._current_session,
            "snapshots_count": len(self.snapshots),
            "reports_count": len(self.reports),
            "last_snapshot_time": max(
                (s.timestamp for s in self.snapshots.values()),
                default=0,
            ),
        }

    def get_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        return self.history[-limit:]

    def get_latest_report(self) -> Optional[Dict[str, Any]]:
        if not self.reports:
            return None
        return self._report_to_dict(self.reports[-1])

    def get_report(self, index: int) -> Optional[Dict[str, Any]]:
        if index < 0:
            idx = len(self.reports) + index
        else:
            idx = index
        if idx < 0 or idx >= len(self.reports):
            return None
        return self._report_to_dict(self.reports[idx])

    def get_all_reports(self) -> List[Dict[str, Any]]:
        return [self._report_to_dict(r) for r in self.reports]

    def get_snapshot(self, snapshot_id: str) -> Optional[Dict[str, Any]]:
        s = self.snapshots.get(snapshot_id)
        if s is None:
            return None
        return self._snapshot_to_dict(s)

    def _capture_snapshot(self, label: str, snapshot_id: str = "") -> ValidationSnapshot:
        sid = snapshot_id or str(uuid.uuid4())[:8]
        return ValidationSnapshot(
            id=sid,
            timestamp=time.time(),
            label=label,
            neural=self._analyze_neural(),
            memory=self._analyze_memory(),
            concepts=self._analyze_concepts(),
            language=self._analyze_language(),
            reasoning=self._analyze_reasoning(),
            simulation=self._analyze_simulation(),
            world_model=self._analyze_world_model(),
            identity=self._analyze_identity(),
            curiosity=self._analyze_curiosity(),
            motivation=self._analyze_motivation(),
            autonomy=self._analyze_autonomy(),
            reflection=self._analyze_reflection(),
            reality_alignment=self._analyze_reality_alignment(),
            global_state=self._analyze_global(),
        )

    def _analyze_neural(self) -> Dict[str, Any]:
        engine = self._get("cognitive_engine")
        specialization = self._get("neural_specialization")
        plasticity = self._get("neural_plasticity")

        neurons = engine.neurons if engine else {}
        n_count = len(neurons)
        conn_count = sum(len(n.connections) for n in neurons.values())
        density = (2 * conn_count) / max(n_count * (n_count - 1), 1)

        weights = [c.weight for n in neurons.values() for c in n.connections]
        reliabilities = [n.reliability for n in neurons.values()]

        spec_counts: Dict[str, int] = {}
        for n in neurons.values():
            spec_counts[n.specialization] = spec_counts.get(n.specialization, 0) + 1

        return {
            "neuron_count": n_count,
            "connection_count": conn_count,
            "density": round(density, 4),
            "avg_weight": round(float(np.mean(weights)), 4) if weights else 0,
            "avg_reliability": round(float(np.mean(reliabilities)), 4) if reliabilities else 0,
            "specializations": spec_counts,
            "specialization_count": len(spec_counts),
            "specialization_state": specialization.get_state() if specialization else {},
            "plasticity_state": plasticity.get_state() if plasticity else {},
        }

    def _analyze_memory(self) -> Dict[str, Any]:
        memory = self._get("memory")
        if memory is None:
            return {}

        ephemeral = list(memory.ephemeral.items) if hasattr(memory, 'ephemeral') else []
        consolidated = list(memory.consolidated.items) if hasattr(memory, 'consolidated') else []
        hypotheses = list(memory.ephemeral.hypotheses) if hasattr(memory, 'ephemeral') else []

        e_count = len(ephemeral)
        c_count = len(consolidated)

        contradictions = self._detect_memory_contradictions(ephemeral + consolidated)
        e_confirmed = sum(1 for m in consolidated if hasattr(m, 'verified') and m.verified)
        e_stable = sum(1 for m in consolidated if hasattr(m, 'access_count') and m.access_count > 2)

        return {
            "ephemeral_count": e_count,
            "consolidated_count": c_count,
            "hypotheses_count": len(hypotheses),
            "total": e_count + c_count,
            "verified_knowledge": e_confirmed,
            "stable_knowledge": e_stable,
            "contradictions": contradictions,
            "contradiction_count": len(contradictions),
        }

    def _detect_memory_contradictions(self, items: List) -> List[str]:
        contradictions = []
        content_map: Dict[str, List] = {}
        for item in items:
            text = item.content if hasattr(item, 'content') else str(item)
            key = text[:80].lower()
            content_map.setdefault(key, []).append(item)
        for key, group in content_map.items():
            confs = [g.confidence if hasattr(g, 'confidence') else 0.5 for g in group]
            if len(confs) > 1 and max(confs) - min(confs) > 0.5:
                contradictions.append(f"Conflicting confidence for '{key[:40]}': {confs}")
        return contradictions

    def _analyze_concepts(self) -> Dict[str, Any]:
        concept_formation = self._get("concept_formation")
        semantic_graph = self._get("semantic_graph")

        concepts = []
        relations = []
        if semantic_graph:
            concepts = list(semantic_graph.concepts.keys()) if hasattr(semantic_graph, 'concepts') else []
            relations = list(semantic_graph.relations) if hasattr(semantic_graph, 'relations') else []

        concept_state = concept_formation.get_state() if concept_formation else {}

        hierarchy_depth = 0
        if semantic_graph and hasattr(semantic_graph, 'concepts'):
            hierarchy_depth = self._compute_concept_hierarchy_depth(semantic_graph)

        redundancy = 0
        if len(concepts) > 1 and semantic_graph and hasattr(semantic_graph, 'concepts'):
            redundancy = self._compute_concept_redundancy(semantic_graph)

        return {
            "concept_count": len(concepts),
            "relation_count": len(relations),
            "concept_state": concept_state,
            "hierarchy_depth": hierarchy_depth,
            "redundancy_score": round(redundancy, 4),
        }

    def _compute_concept_hierarchy_depth(self, semantic_graph: Any) -> int:
        if not hasattr(semantic_graph, 'relations'):
            return 0
        children: Dict[str, List[str]] = {}
        for r in semantic_graph.relations:
            if hasattr(r, 'relation_type') and r.relation_type == 'parent':
                children.setdefault(r.source, []).append(r.target)

        def _depth(node: str, visited: set) -> int:
            if node in visited:
                return 0
            visited.add(node)
            max_d = 0
            for child in children.get(node, []):
                max_d = max(max_d, 1 + _depth(child, visited))
            return max_d

        max_depth = 0
        for c in children:
            max_depth = max(max_depth, _depth(c, set()))
        return max_depth

    def _compute_concept_redundancy(self, semantic_graph: Any) -> float:
        if not hasattr(semantic_graph, 'concepts') or len(semantic_graph.concepts) < 2:
            return 0.0
        embeddings = []
        for c in semantic_graph.concepts.values():
            if hasattr(c, 'embedding'):
                embeddings.append(c.embedding)
        if len(embeddings) < 2:
            return 0.0
        sims = []
        for i in range(len(embeddings)):
            for j in range(i + 1, len(embeddings)):
                a = np.asarray(embeddings[i]).flatten()
                b = np.asarray(embeddings[j]).flatten()
                if a.size > 0 and b.size > 0:
                    sim = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))
                    sims.append(sim)
        return float(np.mean(sims)) if sims else 0.0

    def _analyze_language(self) -> Dict[str, Any]:
        language_state = self._get("language_state")
        language_cognition = self._get("language_cognition")
        language_acquisition = self._get("language_acquisition")
        semantic_language_engine = self._get("semantic_language_engine")
        language_evolution_state = self._get("language_evolution_state")

        result: Dict[str, Any] = {
            "dictionary_size": 0,
            "semantic_links": 0,
            "grammar_rules": 0,
            "vocabulary_growth_rate": 0,
            "grammar_accuracy": 0,
            "semantic_coherence": 0,
        }

        if language_state:
            result["dictionary_size"] = getattr(language_state, 'dictionary_size', 0)
            result["semantic_links"] = getattr(language_state, 'semantic_links', 0)
            result["grammar_rules"] = getattr(language_state, 'grammar_rules', 0)
            result["vocabulary_growth_rate"] = getattr(language_state, 'vocabulary_growth_rate', 0)
            result["grammar_accuracy"] = getattr(language_state, 'grammar_accuracy', 0)
            result["semantic_coherence"] = getattr(language_state, 'semantic_coherence', 0)

        if language_evolution_state:
            result["vocabulary_size"] = getattr(language_evolution_state, 'vocabulary_size', 0)
            result["internal_symbols"] = getattr(language_evolution_state, 'internal_symbols', 0)
            result["comprehension_score"] = getattr(language_evolution_state, 'comprehension_score', 0)
            result["meanings_evolved"] = getattr(language_evolution_state, 'meanings_evolved', 0)

        cognition_state = language_cognition.get_state() if language_cognition else {}
        result["cognition"] = cognition_state

        if language_acquisition and hasattr(language_acquisition, 'state'):
            acq_state = language_acquisition.state
            if hasattr(acq_state, 'to_dict'):
                result["acquisition"] = acq_state.to_dict()

        if semantic_language_engine:
            try:
                metrics = semantic_language_engine.compute_metrics()
                result["semantic_metrics"] = metrics
            except Exception:
                pass

        return result

    def _analyze_reasoning(self) -> Dict[str, Any]:
        reasoning = self._get("reasoning")
        if reasoning is None:
            return {}

        state_data = reasoning.get_state() if hasattr(reasoning, 'get_state') else {}
        total_ops = getattr(reasoning, 'total_operations', 0)

        return {
            "total_operations": total_ops,
            "state": state_data,
        }

    def _analyze_simulation(self) -> Dict[str, Any]:
        simulation = self._get("simulation")
        if simulation is None:
            return {}

        state_data = simulation.get_state() if hasattr(simulation, 'get_state') else {}
        total = getattr(simulation, 'total_simulations', 0)

        return {
            "total_simulations": total,
            "state": state_data,
        }

    def _analyze_world_model(self) -> Dict[str, Any]:
        world_model = self._get("world_model")
        if world_model is None:
            return {}

        state_data = world_model.get_state() if hasattr(world_model, 'get_state') else {}
        return {"state": state_data}

    def _analyze_identity(self) -> Dict[str, Any]:
        identity = self._get("identity")
        if identity is None:
            return {}

        identity_data = identity.get_identity() if hasattr(identity, 'get_identity') else {}
        stability = getattr(identity, 'stability', 1.0)

        return {
            "stability": stability,
            "identity": identity_data,
        }

    def _analyze_curiosity(self) -> Dict[str, Any]:
        curiosity = self._get("curiosity_engine")
        if curiosity is None:
            return {}

        state_data = curiosity.get_state() if hasattr(curiosity, 'get_state') else {}
        score = getattr(curiosity, 'curiosity_score', 0)
        gaps = getattr(curiosity, 'knowledge_gaps', [])
        questions = getattr(curiosity, 'internal_questions', [])

        return {
            "curiosity_score": score,
            "knowledge_gaps": len(gaps),
            "internal_questions": len(questions),
            "state": state_data,
        }

    def _analyze_motivation(self) -> Dict[str, Any]:
        motivation = self._get("motivation")
        if motivation is None:
            return {}

        state_data = motivation.get_state() if hasattr(motivation, 'get_state') else {}
        drives = dict(getattr(motivation, 'drives', {}))
        dominant = getattr(motivation, 'dominant_drive', '')

        return {
            "dominant_drive": dominant,
            "drives": drives,
            "state": state_data,
        }

    def _analyze_autonomy(self) -> Dict[str, Any]:
        autonomy = self._get("autonomy")
        if autonomy is None:
            return {}

        state_data = autonomy.get_state() if hasattr(autonomy, 'get_state') else {}
        level = getattr(autonomy, 'autonomy_level', 0)
        phase = str(getattr(autonomy, 'phase', ''))
        maturity = getattr(autonomy, 'maturity', 0)

        return {
            "autonomy_level": level,
            "phase": phase,
            "maturity": maturity,
            "state": state_data,
        }

    def _analyze_reflection(self) -> Dict[str, Any]:
        reflection = self._get("reflection")
        if reflection is None:
            return {}

        state_data = reflection.get_state() if hasattr(reflection, 'get_state') else {}
        insights = getattr(reflection, 'insights', [])

        return {
            "insights_count": len(insights),
            "state": state_data,
        }

    def _analyze_reality_alignment(self) -> Dict[str, Any]:
        reality = self._get("reality_alignment")
        if reality is None:
            return {}

        state_data = reality.get_state() if hasattr(reality, 'get_state') else {}
        alignment = getattr(reality.state, 'alignment_score', 0.5) if hasattr(reality, 'state') else 0.5
        epistemic = getattr(reality.state, 'epistemic_index', 0.5) if hasattr(reality, 'state') else 0.5

        return {
            "alignment_score": alignment,
            "epistemic_index": epistemic,
            "state": state_data,
        }

    def _analyze_global(self) -> Dict[str, Any]:
        state = self._get("state")
        if state is None:
            return {}
        return {
            "neuron_count": state.neuron_count if state else 0,
            "connection_count": state.connection_count if state else 0,
            "avg_confidence": state.average_confidence if state else 0,
            "avg_doubt": state.average_doubt if state else 0,
            "identity_stability": state.identity_stability if state else 0,
            "total_questions": state.total_questions if state else 0,
            "total_answers": state.total_answers if state else 0,
            "autonomy_level": state.autonomy_level if state else 0,
        }

    def _compute_delta(self, current: float, previous: float) -> MetricDelta:
        diff = current - previous
        pct = diff / max(abs(previous), 1e-8)
        return MetricDelta(current=current, previous=previous, delta=diff, delta_pct=pct)

    def compute_cei(self, knowledge_score: float = 0.0,
                    reasoning_score: float = 0.0,
                    autonomy_score: float = 0.0,
                    language_score: float = 0.0,
                    identity_score: float = 0.0,
                    creativity_score: float = 0.0,
                    stability_score: Optional[float] = None) -> float:
        if stability_score is None:
            # Legacy 6-dimensional CEI (K,R,A,L,I,C).
            w = {"K": 0.25, "R": 0.20, "A": 0.15, "L": 0.15, "I": 0.15, "C": 0.10}
            cei = (w["K"] * knowledge_score + w["R"] * reasoning_score
                   + w["A"] * autonomy_score + w["L"] * language_score
                   + w["I"] * identity_score + w["C"] * creativity_score)
        else:
            # 7-dimensional CEI including stability: used by the evolution
            # endpoint, which reports a stability component that must be
            # reflected in the composite (previously computed but dropped).
            w = {"K": 0.22, "R": 0.17, "A": 0.13, "L": 0.13, "I": 0.13, "C": 0.09, "S": 0.13}
            cei = (w["K"] * knowledge_score + w["R"] * reasoning_score
                   + w["A"] * autonomy_score + w["L"] * language_score
                   + w["I"] * identity_score + w["C"] * creativity_score
                   + w["S"] * float(stability_score))
        return round(float(np.clip(cei, 0.0, 1.0)), 4)

    def _compute_report(self, t0: ValidationSnapshot, t1: ValidationSnapshot) -> CognitiveReport:
        neural_keys = ["neuron_count", "connection_count", "density",
                       "avg_reliability", "specialization_count"]
        neural_delta = self._delta_dict(t0.neural, t1.neural, neural_keys)
        mem_keys = ["total", "consolidated_count", "verified_knowledge",
                    "stable_knowledge", "contradiction_count"]
        memory_delta = self._delta_dict(t0.memory, t1.memory, mem_keys)
        concept_keys = ["concept_count", "relation_count",
                        "hierarchy_depth", "redundancy_score"]
        concept_delta = self._delta_dict(t0.concepts, t1.concepts, concept_keys)
        lang_keys = ["dictionary_size", "semantic_links", "grammar_rules",
                     "vocabulary_growth_rate", "semantic_coherence"]
        lang_delta = self._delta_dict(t0.language, t1.language, lang_keys)
        reasoning_delta = self._delta_dict(t0.reasoning, t1.reasoning,
                                           ["total_operations"])
        sim_delta = self._delta_dict(t0.simulation, t1.simulation,
                                     ["total_simulations"])
        identity_delta = self._delta_dict(t0.identity, t1.identity,
                                          ["stability"])
        curiosity_delta = self._delta_dict(t0.curiosity, t1.curiosity,
                                           ["curiosity_score", "knowledge_gaps",
                                            "internal_questions"])
        autonomy_delta = self._delta_dict(t0.autonomy, t1.autonomy,
                                          ["autonomy_level", "maturity"])
        reflection_delta = self._delta_dict(t0.reflection, t1.reflection,
                                            ["insights_count"])
        reality_delta = self._delta_dict(t0.reality_alignment,
                                         t1.reality_alignment,
                                         ["alignment_score", "epistemic_index"])

        regressions = self._detect_regressions(t0, t1)

        cognitive_health = self._compute_cognitive_health_score(t1)
        evolution_index = self._compute_evolution_index(t0, t1)

        knowledge_score = t1.memory.get("verified_knowledge", 0) / max(t1.memory.get("total", 1), 1)
        reasoning_score = min(1.0, t1.reasoning.get("total_operations", 0) / 100)
        autonomy_score = t1.autonomy.get("autonomy_level", 0)
        lang_score = t1.language.get("semantic_coherence", 0)
        identity_score = t1.identity.get("stability", 0.5)
        creativity_score = min(1.0, t1.curiosity.get("curiosity_score", 0) * 1.5)
        cei_score = self.compute_cei(
            knowledge_score=knowledge_score,
            reasoning_score=reasoning_score,
            autonomy_score=autonomy_score,
            language_score=lang_score,
            identity_score=identity_score,
            creativity_score=creativity_score,
        )
        cei_components = {
            "knowledge": round(knowledge_score, 4),
            "reasoning": round(reasoning_score, 4),
            "autonomy": round(autonomy_score, 4),
            "language": round(lang_score, 4),
            "identity": round(identity_score, 4),
            "creativity": round(creativity_score, 4),
        }

        strengths = self._find_strengths(neural_delta, memory_delta, concept_delta, lang_delta, reality_delta)
        suggestions = self._find_suggestions(neural_delta, memory_delta, concept_delta, lang_delta, regressions)

        module_activity = self._compute_module_activity()
        most_active = sorted(module_activity, key=module_activity.get, reverse=True)[:5]
        least_active = sorted(module_activity, key=module_activity.get)[:3]

        interactions = self._compute_observed_interactions()

        return CognitiveReport(
            snapshot_id_t0=t0.id,
            snapshot_id_t1=t1.id,
            timestamp=time.time(),
            neural=neural_delta,
            memory=memory_delta,
            concepts=concept_delta,
            language=lang_delta,
            reasoning=reasoning_delta,
            simulation=sim_delta,
            world_model={},
            identity=identity_delta,
            curiosity=curiosity_delta,
            motivation={},
            autonomy=autonomy_delta,
            reflection=reflection_delta,
            reality_alignment=reality_delta,
            cognitive_health_score=cognitive_health,
            evolution_index=evolution_index,
            cei_score=cei_score,
            cei_components=cei_components,
            regressions=regressions,
            strengths=strengths,
            suggestions=suggestions,
            most_active_modules=most_active,
            least_active_modules=least_active,
            observed_interactions=interactions,
        )

    def _delta_dict(self, prev: Dict[str, Any], curr: Dict[str, Any], keys: List[str]) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key in keys:
            p = prev.get(key, 0)
            c = curr.get(key, 0)
            if isinstance(p, (int, float)) and isinstance(c, (int, float)):
                delta = self._compute_delta(float(c), float(p))
                result[key] = {
                    "previous": delta.previous,
                    "current": delta.current,
                    "delta": delta.delta,
                    "delta_pct": delta.delta_pct,
                    "improved": delta.is_positive(),
                    "regression": delta.is_regression(),
                }
            else:
                result[key] = {"previous": p, "current": c}
        return result

    def _detect_regressions(self, t0: ValidationSnapshot, t1: ValidationSnapshot) -> RegressionReport:
        has_regression = False
        lost_concepts: List[str] = []
        lost_memory: List[str] = []
        reasoning_decline: Optional[float] = None
        autonomy_decline: Optional[float] = None
        identity_instability: Optional[float] = None
        lang_inconsistencies: List[str] = []
        details_parts: List[str] = []

        t0_concepts = t0.concepts.get("concept_state", {})
        t1_concepts = t1.concepts.get("concept_state", {})

        t0_mem = t0.memory
        t1_mem = t1.memory

        if t1_concepts.get("total_concepts", 0) < t0_concepts.get("total_concepts", 0):
            lost = t0_concepts.get("total_concepts", 0) - t1_concepts.get("total_concepts", 0)
            lost_concepts.append(f"Lost {lost} concepts")
            has_regression = True
            details_parts.append(f"Concept loss: {lost}")

        if t1_mem.get("consolidated_count", 0) < t0_mem.get("consolidated_count", 0):
            lost = t0_mem.get("consolidated_count", 0) - t1_mem.get("consolidated_count", 0)
            lost_memory.append(f"Lost {lost} consolidated memories")
            has_regression = True
            details_parts.append(f"Memory loss: {lost}")

        if t1_mem.get("contradiction_count", 0) > t0_mem.get("contradiction_count", 0):
            new_contra = t1_mem['contradiction_count'] - t0_mem['contradiction_count']
            lang_inconsistencies.append(f"New contradictions: {new_contra}")
            has_regression = True

        t0_reason = t0.reasoning.get("total_operations", 0)
        t1_reason = t1.reasoning.get("total_operations", 0)
        if t1_reason < t0_reason:
            reasoning_decline = float(t0_reason - t1_reason)
            has_regression = True
            details_parts.append(f"Reasoning decline: {reasoning_decline}")

        t0_auto = t0.autonomy.get("autonomy_level", 0)
        t1_auto = t1.autonomy.get("autonomy_level", 0)
        if t1_auto < t0_auto:
            autonomy_decline = float(t0_auto - t1_auto)
            has_regression = True
            details_parts.append(f"Autonomy decline: {autonomy_decline:.3f}")

        t0_id = t0.identity.get("stability", 1.0)
        t1_id = t1.identity.get("stability", 1.0)
        if t1_id < t0_id - 0.1:
            identity_instability = float(t0_id - t1_id)
            has_regression = True
            details_parts.append(f"Identity instability: drift {identity_instability:.3f}")

        return RegressionReport(
            has_regression=has_regression,
            lost_concepts=lost_concepts,
            lost_memory_items=lost_memory,
            reasoning_decline=reasoning_decline,
            autonomy_decline=autonomy_decline,
            identity_instability=identity_instability,
            language_inconsistencies=lang_inconsistencies,
            details="; ".join(details_parts),
        )

    def _compute_cognitive_health_score(self, snapshot: ValidationSnapshot) -> float:
        weights = {
            "memory": 0.15,
            "language": 0.15,
            "concepts": 0.15,
            "reasoning": 0.10,
            "simulation": 0.05,
            "identity": 0.10,
            "autonomy": 0.10,
            "curiosity": 0.05,
            "motivation": 0.05,
            "reality": 0.10,
        }

        scores: Dict[str, float] = {}

        mem = snapshot.memory
        total_mem = mem.get("total", 0)
        verified = mem.get("verified_knowledge", 0)
        contradictions = mem.get("contradiction_count", 0)
        mem_contra_factor = 1.0 / max(1 + contradictions, 1)
        mem_verified_ratio = verified / max(total_mem, 1)
        mem_score = min(1.0, mem_verified_ratio * 0.6 + 0.3 * mem_contra_factor
                        + 0.1 * min(1.0, total_mem / 50))
        scores["memory"] = mem_score

        lang = snapshot.language
        dsize = lang.get("dictionary_size", 0)
        scoherence = lang.get("semantic_coherence", 0)
        lang_score = min(1.0, min(1.0, dsize / 500) * 0.4 + scoherence * 0.3 + lang.get("grammar_accuracy", 0) * 0.3)
        scores["language"] = lang_score

        conc = snapshot.concepts
        ccount = conc.get("concept_count", 0)
        crel = conc.get("relation_count", 0)
        cdepth = conc.get("hierarchy_depth", 0)
        cred = conc.get("redundancy_score", 0)
        concept_score = (
            min(1.0, ccount / 50) * 0.4
            + min(1.0, crel / max(ccount * 2, 1)) * 0.3
            + min(1.0, cdepth / 5) * 0.2
            + max(0, 1 - cred) * 0.1
        )
        concept_score = min(1.0, concept_score)
        scores["concepts"] = concept_score

        reas = snapshot.reasoning
        reason_ops = reas.get("total_operations", 0)
        reason_score = min(1.0, reason_ops / 100)
        scores["reasoning"] = reason_score

        sim_score = min(1.0, snapshot.simulation.get("total_simulations", 0) / 50)
        scores["simulation"] = sim_score

        id_score = snapshot.identity.get("stability", 0.5)
        scores["identity"] = id_score

        auto_score = snapshot.autonomy.get("autonomy_level", 0)
        scores["autonomy"] = auto_score

        cur_score = min(1.0, snapshot.curiosity.get("curiosity_score", 0))
        scores["curiosity"] = cur_score

        ra = snapshot.reality_alignment
        align_score = ra.get("alignment_score", 0.5)
        scores["reality"] = align_score

        mot_score = 0.5
        scores["motivation"] = mot_score

        health = sum(scores.get(k, 0) * weights.get(k, 0) for k in weights)
        return round(float(health), 4)

    def _compute_evolution_index(self, t0: ValidationSnapshot, t1: ValidationSnapshot) -> float:
        growth = 0.0
        stability = 0.0
        adaptation = 0.0
        efficiency = 0.0
        robustness = 0.0

        n_curr = t1.neural.get("neuron_count", 0)
        n_prev = t0.neural.get("neuron_count", 0)
        growth = (n_curr - n_prev) / max(n_prev, 1)

        c_curr = t1.concepts.get("concept_count", 0)
        c_prev = t0.concepts.get("concept_count", 0)
        if c_prev > 0:
            growth = max(growth, (c_curr - c_prev) / c_prev)

        id_stab = t1.identity.get("stability", 1.0)
        stability = id_stab

        auto_curr = t1.autonomy.get("autonomy_level", 0)
        auto_prev = t0.autonomy.get("autonomy_level", 0)
        if auto_prev > 0:
            adaptation = max(0, (auto_curr - auto_prev) / auto_prev)

        conn_curr = t1.neural.get("connection_count", 0)
        conn_prev = t0.neural.get("connection_count", 0)
        if n_curr > 0 and n_prev > 0:
            density_curr = conn_curr / max(n_curr * (n_curr - 1), 1)
            density_prev = conn_prev / max(n_prev * (n_prev - 1), 1)
            if density_prev > 0:
                efficiency = (density_curr - density_prev) / density_prev

        reas_ops = t1.reasoning.get("total_operations", 0)
        robustness = min(1.0, reas_ops / 50)

        ei = (growth * 0.25 + stability * 0.25 + adaptation * 0.20 + efficiency * 0.15 + robustness * 0.15)
        return round(float(np.clip(ei, -1.0, 1.0)), 4)

    def _find_strengths(self, *deltas: Dict[str, Any]) -> List[str]:
        strengths = []
        for delta in deltas:
            for key, val in delta.items():
                if isinstance(val, dict) and val.get("improved") and val.get("delta", 0) > 0:
                    strengths.append(f"{key}: +{val.get('delta', 0):.3f}")
        return strengths[:10]

    def _find_suggestions(self, *args: Any) -> List[str]:
        suggestions = []
        regressions = args[-1] if len(args) > 0 and isinstance(args[-1], RegressionReport) else None
        deltas_list = args[:-1] if len(args) > 1 else args

        for delta in deltas_list:
            if isinstance(delta, dict):
                for key, val in delta.items():
                    if isinstance(val, dict) and val.get("regression"):
                        suggestions.append(f"Investigate decline in {key}")
        if regressions and regressions.has_regression:
            suggestions.append(f"Address detected regressions: {regressions.details}")
        suggestions.append("Consider increasing training iterations")
        if len(suggestions) > 5:
            suggestions = suggestions[:5]
        return suggestions

    def _compute_module_activity(self) -> Dict[str, int]:
        activity: Dict[str, int] = {}
        for name, module in self._module_refs.items():
            if name == "state":
                continue
            try:
                if hasattr(module, 'total_operations'):
                    activity[name] = getattr(module, 'total_operations', 0)
                elif hasattr(module, 'activation_count'):
                    activity[name] = getattr(module, 'activation_count', 0)
                elif hasattr(module, 'total_simulations'):
                    activity[name] = getattr(module, 'total_simulations', 0)
                elif hasattr(module, 'insights') and isinstance(module.insights, list):
                    activity[name] = len(module.insights)
                elif hasattr(module, 'knowledge_gaps') and isinstance(module.knowledge_gaps, list):
                    activity[name] = len(module.knowledge_gaps)
                else:
                    activity[name] = 1
            except Exception:
                activity[name] = 0
        return activity

    def _compute_observed_interactions(self) -> List[str]:
        interactions = []
        engine = self._get("cognitive_engine")
        memory = self._get("memory")

        if engine and hasattr(engine, '_last_activated_ids') and len(engine._last_activated_ids) > 0:
            interactions.append("Neural activation → response generation")

        if memory:
            e_count = len(memory.ephemeral.items) if hasattr(memory, 'ephemeral') else 0
            c_count = len(memory.consolidated.items) if hasattr(memory, 'consolidated') else 0
            if e_count > 0 or c_count > 0:
                interactions.append("Experience → memory storage")

        curiosity = self._get("curiosity_engine")
        if curiosity:
            gaps = getattr(curiosity, 'knowledge_gaps', [])
            if len(gaps) > 0:
                interactions.append("Curiosity gap identification → exploration")

        return interactions

    def _snapshot_to_dict(self, s: ValidationSnapshot) -> Dict[str, Any]:
        return {
            "id": s.id,
            "timestamp": s.timestamp,
            "label": s.label,
            "neural": s.neural,
            "memory": s.memory,
            "concepts": s.concepts,
            "language": s.language,
            "reasoning": s.reasoning,
            "simulation": s.simulation,
            "world_model": s.world_model,
            "identity": s.identity,
            "curiosity": s.curiosity,
            "motivation": s.motivation,
            "autonomy": s.autonomy,
            "reflection": s.reflection,
            "reality_alignment": s.reality_alignment,
            "global_state": s.global_state,
        }

    def _report_to_dict(self, r: CognitiveReport) -> Dict[str, Any]:
        return {
            "snapshot_id_t0": r.snapshot_id_t0,
            "snapshot_id_t1": r.snapshot_id_t1,
            "timestamp": r.timestamp,
            "neural": r.neural,
            "memory": r.memory,
            "concepts": r.concepts,
            "language": r.language,
            "reasoning": r.reasoning,
            "simulation": r.simulation,
            "world_model": r.world_model,
            "identity": r.identity,
            "curiosity": r.curiosity,
            "motivation": r.motivation,
            "autonomy": r.autonomy,
            "reflection": r.reflection,
            "reality_alignment": r.reality_alignment,
            "cognitive_health_score": r.cognitive_health_score,
            "evolution_index": r.evolution_index,
            "cei_score": r.cei_score,
            "cei_components": r.cei_components,
            "regressions": {
                "has_regression": r.regressions.has_regression,
                "lost_concepts": r.regressions.lost_concepts,
                "lost_memory_items": r.regressions.lost_memory_items,
                "reasoning_decline": r.regressions.reasoning_decline,
                "autonomy_decline": r.regressions.autonomy_decline,
                "identity_instability": r.regressions.identity_instability,
                "language_inconsistencies": r.regressions.language_inconsistencies,
                "details": r.regressions.details,
            },
            "strengths": r.strengths,
            "suggestions": r.suggestions,
            "most_active_modules": r.most_active_modules,
            "least_active_modules": r.least_active_modules,
            "observed_interactions": r.observed_interactions,
        }

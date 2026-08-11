from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.evolution_event_collector import (
    EvolutionEvent,
    EvolutionEventCollector,
    EventType,
)


@dataclass
class ComponentTrajectory:
    component: str
    states: List[Dict] = field(default_factory=list)
    timestamps: List[float] = field(default_factory=list)

    def add(self, state: Dict) -> None:
        self.states.append(state)
        self.timestamps.append(time.time())
        if len(self.states) > 1000:
            self.states = self.states[-500:]
            self.timestamps = self.timestamps[-500:]

    def get_growth_rate(self, metric: str, window: int = 10) -> float:
        if len(self.states) < 2:
            return 0.0
        recent = self.states[-window:]
        if len(recent) < 2:
            return 0.0
        try:
            vals = []
            for s in recent:
                if isinstance(s, dict):
                    val = s.get(metric, 0)
                else:
                    val = s
                if isinstance(val, (int, float)):
                    vals.append(val)
                else:
                    vals.append(0)
            if vals and vals[0] > 0:
                return (vals[-1] - vals[0]) / vals[0]
        except Exception:
            pass
        return 0.0

    def get_trend(self, window: int = 10) -> str:
        metric = None
        for s in self.states[-window:]:
            if isinstance(s, dict):
                metric = next((k for k, v in s.items()
                               if isinstance(v, (int, float))), None)
                if metric:
                    break
            elif isinstance(s, (int, float)):
                metric = "value"
                break
        if metric is None:
            return "stable"
        rate = self.get_growth_rate(metric, window)
        if rate > 0.05:
            return "growing"
        elif rate < -0.05:
            return "declining"
        return "stable"


class HealthIndicator:
    def __init__(self, name: str, value: float, threshold: float,
                 status: str = "ok", suggestion: str = ""):
        self.name = name
        self.value = value
        self.threshold = threshold
        self.status = status
        self.suggestion = suggestion

    def to_dict(self) -> Dict:
        return {
            "name": self.name, "value": round(self.value, 3),
            "threshold": self.threshold, "status": self.status,
            "suggestion": self.suggestion[:100] if self.suggestion else "",
        }


@dataclass
class StateSnapshot:
    id: str
    timestamp: float
    label: str
    component_states: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "timestamp": self.timestamp,
            "label": self.label[:50],
            "components": list(self.component_states.keys()),
        }


class AEONObservatory:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.events = EvolutionEventCollector(max_events=50000)
        self.trajectories: Dict[str, ComponentTrajectory] = {}
        self.snapshots: List[StateSnapshot] = []
        self._cognitive_metrics: Dict[str, Any] = {}
        self._neural_evolution: Dict[str, Any] = {}
        self._neural_records: List[Dict[str, Any]] = []
        self._cei_provider = None
        self._cei_weights = {
            "knowledge": 0.20, "memory": 0.15, "concepts": 0.15,
            "reasoning": 0.12, "world_model": 0.10, "autonomy": 0.10,
            "identity": 0.08, "capabilities": 0.10,
        }

        self._component_metrics = {
            "cognitive_engine": ["num_neurons", "num_connections", "plasticity"],
            "evolutionary_memory": ["total_items", "consolidated", "ephemeral"],
            "ontology": ["total_nodes", "total_relations", "avg_confidence"],
            "knowledge_graph": ["total_nodes", "total_edges"],
            "procedural_memory": ["total_procedures", "avg_success_rate"],
            "reasoning_engine": ["total_traces", "avg_confidence"],
            "attention": ["active_foci", "avg_salience"],
            "simulation_engine": ["total_simulations", "avg_accuracy"],
            "goal_generator": ["total", "active"],
            "decision_engine": ["total_decisions", "avg_confidence"],
            "creative_synthesis": ["total_ideas", "avg_fitness"],
            "narrative_identity": ["narratives", "traits"],
            "cognitive_economy": ["total_budget", "utilization"],
            "global_workspace": ["active_contents", "integration_level"],
        }

    def set_cei_provider(self, provider: Callable) -> None:
        """Bind a canonical CEI provider (used by state_manager) so the
        observatory reports the same Cognitive Evolution Index as the
        /evolution/cei endpoint instead of a divergent legacy estimate."""
        self._cei_provider = provider

    def compute_cei(self, state: Dict[str, Any]) -> Dict:
        if self._cei_provider is not None:
            try:
                total, dims = self._cei_provider()
            except Exception:
                log.warning("Canonical CEI provider failed — falling back", exc_info=True)
                total, dims = self._compute_cei_legacy(state)
        else:
            total, dims = self._compute_cei_legacy(state)

        scores = {
            dim: {"raw": round(raw, 3), "weighted": round(raw * w, 3), "weight": w}
            for dim, raw, w in dims
        }
        total = min(1.0, max(0.0, float(total)))
        self._ensure_trajectory("cei")
        self.trajectories["cei"].add({"value": round(total, 4), "dimensions": scores})
        history = self.trajectories.get("cei")
        trend = "stable"
        if history and len(history.states) > 5:
            recent = [s.get("value", 0) for s in history.states[-10:] if isinstance(s, dict)]
            if len(recent) >= 2:
                delta = recent[-1] - recent[-5]
                trend = "growing" if delta > 0.02 else ("declining" if delta < -0.02 else "stable")

        return {
            "value": round(total, 4),
            "dimensions": scores,
            "trend": trend,
            "timestamp": time.time(),
        }

    def _compute_cei_legacy(self, state: Dict[str, Any]) -> Tuple[float, list]:
        """Fallback CEI when no canonical provider is bound. Uses the module
        keys that actually appear in the observatory state (modules exposing
        ``get_state``) so it does not silently read non-existent stores."""
        components = state.get("components", {})
        raw_dims = (
            ("knowledge", self._safe_val(components, "knowledge_validation", "total_nodes", 0) / max(1, 200), 0.22),
            ("reasoning", self._safe_val(components, "reasoning", "total_operations", 0) / max(1, 100), 0.17),
            ("autonomy", self._safe_val(components, "goal_manager", "active_goals", 0) / max(1, 20), 0.13),
            ("language", self._safe_val(components, "language_cognition", "vocabulary_size", 0) / max(1, 1000), 0.13),
            ("identity", self._safe_val(components, "coherence_engine", "identity_stability_factor", 0.5), 0.13),
            ("creativity", min(1.5, self._safe_val(components, "curiosity_engine", "curiosity_score", 0) * 1.5), 0.09),
            ("stability", (self._safe_val(components, "coherence_engine", "identity_stability_factor", 0.5)
                           + self._safe_val(components, "coherence_engine", "coherence", 0.5)) * 0.5, 0.13),
        )
        total = sum(min(1.0, raw) * weight for _, raw, weight in raw_dims)
        return min(1.0, total), raw_dims

    def get_cei_history(self, limit: int = 100) -> List[Dict]:
        traj = self.trajectories.get("cei")
        if not traj or not traj.states:
            return []
        states = traj.states[-limit:]
        timestamps = traj.timestamps[-limit:]
        return [
            {"value": s.get("value", 0), "timestamp": ts}
            for s, ts in zip(states, timestamps)
            if isinstance(s, dict)
        ]

    def _safe_val(self, components: Dict, module: str, metric: str,
                  default: float = 0) -> float:
        try:
            val = components.get(module, {}).get(metric, default)
            return float(val) if val is not None else default
        except Exception:
            return default

    def compute_health(self, state: Dict[str, Any]) -> List[HealthIndicator]:
        indicators = []
        components = state.get("components", {})

        # Knowledge coherence
        kg_nodes = self._safe_val(components, "knowledge_graph", "total_nodes", 0)
        kg_edges = self._safe_val(components, "knowledge_graph", "total_edges", 0)
        coherence = min(1.0, kg_edges / max(1, kg_nodes * 2)) if kg_nodes > 0 else 0.5
        indicators.append(HealthIndicator(
            "knowledge_coherence", coherence, 0.3,
            "ok" if coherence > 0.3 else "warning",
            "Increase relational connections between knowledge nodes" if coherence <= 0.3 else "",
        ))

        # Memory saturation
        mem_total = self._safe_val(components, "evolutionary_memory", "total_items", 0)
        saturation = min(1.0, mem_total / 5000)
        indicators.append(HealthIndicator(
            "memory_saturation", saturation, 0.8,
            "ok" if saturation < 0.8 else ("warning" if saturation < 0.95 else "critical"),
            "Consolidate or prune memory to free capacity" if saturation > 0.8 else "",
        ))

        # Ontology conflicts
        ont_nodes = self._safe_val(components, "ontology", "total_nodes", 0)
        indicators.append(HealthIndicator(
            "ontology_health", min(1.0, ont_nodes / max(1, 100)), 0.1,
            "ok" if ont_nodes > 5 else "low",
            "Add more entities and concepts to the ontology" if ont_nodes <= 5 else "",
        ))

        # Reasoning quality
        re_conf = self._safe_val(components, "reasoning_engine", "avg_confidence", 0)
        indicators.append(HealthIndicator(
            "reasoning_quality", re_conf, 0.3,
            "ok" if re_conf > 0.3 else "low",
            "Improve knowledge base quality for better inference confidence" if re_conf <= 0.3 else "",
        ))

        # Attention distribution
        active_foci = self._safe_val(components, "attention", "active_foci", 0)
        indicators.append(HealthIndicator(
            "attention_spread", min(1.0, active_foci / 10), 0.1,
            "ok" if active_foci > 0 else "inactive",
            "No active attention foci — the system may be idle",
        ))

        # Goal progress
        active_goals = self._safe_val(components, "goal_generator", "active", 0)
        indicators.append(HealthIndicator(
            "goal_engagement", min(1.0, active_goals / 10), 0.1,
            "ok" if active_goals > 0 else "inactive",
            "No active goals — generate curiosity-driven goals" if active_goals == 0 else "",
        ))

        # Identity stability
        identity_narratives = self._safe_val(components, "narrative_identity", "narratives", 0)
        indicators.append(HealthIndicator(
            "identity_development", min(1.0, identity_narratives / 20), 0.1,
            "ok" if identity_narratives > 0 else "nascent",
            "Record identity chapters to build a coherent self-narrative" if identity_narratives == 0 else "",
        ))

        # Learning rate (recent events over the last 24h, normalized)
        recent_events = len(self.events.query(since=time.time() - 86400, limit=100000))
        indicators.append(HealthIndicator(
            "learning_activity", min(1.0, recent_events / 50),
            0.01, "ok" if recent_events > 10 else "low",
            "Increase system activity — consider enabling autonomous exploration",
        ))

        # Resource utilization
        econ_util = self._safe_val(components, "cognitive_economy", "utilization", 0)
        indicators.append(HealthIndicator(
            "resource_utilization", econ_util, 0.9,
            "ok" if econ_util < 0.9 else "high",
            "Resource utilization is high — consider reducing parallel operations" if econ_util > 0.9 else "",
        ))

        return indicators

    def get_optimization_suggestions(self, health: List[HealthIndicator]) -> List[str]:
        suggestions = []
        for h in health:
            if h.status in ("warning", "critical", "low", "inactive", "nascent"):
                if h.suggestion:
                    suggestions.append(h.suggestion)
        return suggestions[:5]

    def record_snapshot(self, label: str, component_states: Dict) -> str:
        sid = str(uuid.uuid4())[:8]
        snapshot = StateSnapshot(
            id=sid, timestamp=time.time(), label=label,
            component_states=component_states,
        )
        self.snapshots.append(snapshot)
        if len(self.snapshots) > 200:
            self.snapshots = self.snapshots[-100:]

        for comp, comp_state in component_states.items():
            self._ensure_trajectory(comp)
            self.trajectories[comp].add(comp_state)
        return sid

    def set_cognitive_metrics(self, metrics: Dict[str, Any]) -> None:
        """Mirror the latest cognitive-cycle metrics so they stay readable
        from the Observatory (prediction error, calibration, revision
        accuracy, provenance completeness, forgetting)."""
        self._cognitive_metrics = dict(metrics or {})

    def get_cognitive_metrics(self) -> Dict[str, Any]:
        return dict(self._cognitive_metrics)

    # ── Neural plasticity views (additive) ──────────────────────────────────
    # The NetworkEvolutionService mirrors its state here; existing
    # observability features are untouched.

    def set_neural_evolution(self, service_state: Dict[str, Any]) -> None:
        """Mirror the neural plasticity service state (additive view)."""
        self._neural_evolution = dict(service_state or {})

    def get_neural_evolution(self) -> Dict[str, Any]:
        """Evolution state of every neural network (id, specialization,
        experience, updates, metrics, version, last learning)."""
        return dict(self._neural_evolution)

    def record_neural_update(self, record: Dict[str, Any]) -> None:
        """Record a neural update for traceability (additive view)."""
        if not isinstance(record, dict):
            return
        self._neural_records.append(record)
        if len(self._neural_records) > 500:
            self._neural_records = self._neural_records[-250:]
        try:
            self.record_event(
                component="neural_evolution",
                event_type="network_updated",
                after_state=record,
                impact_score=float(record.get("state_version", 1) or 1) * 0.1,
            )
        except Exception:
            pass

    def get_neural_update_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Chronology of network updates (additive view)."""
        return self._neural_records[-limit:]

    def get_neural_learning_progression(self) -> Dict[str, Any]:
        """Learning progression: per-network experience and update counts,
        ordered by last learning (additive view)."""
        networks = dict(self._neural_evolution.get("networks", {}) or {})
        progression = [
            {
                "network_id": nid,
                "experience_count": int(st.get("experience_count", 0)),
                "update_count": int(st.get("update_count", 0)),
                "last_learning": st.get("last_learning", 0.0),
                "state_version": int(st.get("state_version", 0)),
                "competence": st.get("competence", ""),
            }
            for nid, st in networks.items()
        ]
        progression.sort(key=lambda x: x["last_learning"], reverse=True)
        return {
            "networks": progression,
            "total_updates": int(self._neural_evolution.get("total_updates", 0)),
        }

    def get_neural_competence_progression(self) -> Dict[str, Any]:
        """Progression of competences across networks (additive view)."""
        by_comp: Dict[str, Dict[str, Any]] = {}
        for nid, st in (self._neural_evolution.get("networks", {}) or {}).items():
            comp = st.get("competence", "") or st.get("specialization", "") or "general"
            entry = by_comp.setdefault(comp, {
                "experience_count": 0, "update_count": 0,
                "networks": [], "last_learning": 0.0,
            })
            entry["experience_count"] += int(st.get("experience_count", 0))
            entry["update_count"] += int(st.get("update_count", 0))
            entry["networks"].append(nid)
            entry["last_learning"] = max(entry["last_learning"],
                                         float(st.get("last_learning", 0.0)))
        return by_comp

    def get_knowledge_network_relations(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Relations between acquired knowledge and network evolution
        (additive view): which knowledge adapted which network, when,
        and which metrics changed."""
        return [dict(r) for r in self._neural_records[-limit:]]

    def _ensure_trajectory(self, component: str) -> None:
        if component not in self.trajectories:
            self.trajectories[component] = ComponentTrajectory(component=component)

    def update_trajectory(self, component: str, state: Dict) -> None:
        self._ensure_trajectory(component)
        self.trajectories[component].add(state)

    def record_event(self, component: str, event_type: str,
                     before_state: Dict = None, after_state: Dict = None,
                     impact_score: float = 0.0, **kwargs) -> str:
        return self.events.publish(
            component=component, event_type=event_type,
            before_state=before_state or {}, after_state=after_state or {},
            impact_score=impact_score, **kwargs,
        )

    def record_artifact(self, artifact: Dict[str, Any]) -> str:
        """Record a cognitive artifact for observability.

        Additive method: stores artifact type, producing module, memory,
        validation level, confidence and provenance (from the artifact's
        cognitive metadata, if present) as event metadata without removing
        any existing observability feature."""
        md = dict((artifact or {}).get("cognitive_metadata", {}) or {})
        return self.record_event(
            component="cognitive_artifacts",
            event_type=md.get("artifact_type", "unknown"),
            after_state={
                "artifact_type": md.get("artifact_type", ""),
                "producer": md.get("producer", ""),
                "memory": md.get("memory", ""),
                "validation_level": md.get("validation_level", ""),
                "confidence": md.get("confidence", 0.0),
                "provenance": md.get("provenance", ""),
            },
            impact_score=float(md.get("confidence", 0.0) or 0.0),
        )

    def get_artifact_trajectory(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Read-only view of recorded cognitive artifacts."""
        out: List[Dict[str, Any]] = []
        try:
            for ev in list(self.events.events)[-limit:]:
                if getattr(ev, "component", "") == "cognitive_artifacts":
                    out.append(ev.after_state)
        except Exception:
            return out
        return out

    def get_trajectory(self, component: str, limit: int = 100) -> Dict:
        traj = self.trajectories.get(component)
        if not traj:
            return {"component": component, "states": [], "trend": "unknown"}
        return {
            "component": component,
            "states": traj.states[-limit:],
            "timestamps": traj.timestamps[-limit:],
            "trend": traj.get_trend(),
        }

    def get_all_trajectories(self) -> Dict[str, str]:
        return {c: t.get_trend() for c, t in self.trajectories.items()}

    def get_heat_map(self) -> Dict[str, float]:
        counters = self.events._component_counters
        total = max(1, sum(counters.values()))
        return {comp: round(count / total, 3) for comp, count in
                sorted(counters.items(), key=lambda x: -x[1])[:15]}

    def get_knowledge_provenance(self, query: str, reasoning_engine=None,
                                  ontology=None, knowledge_graph=None) -> Dict:
        provenance = {
            "query": query[:100],
            "concepts_activated": [],
            "relations_used": [],
            "reasoning_path": [],
            "sources": [],
            "confidence": 0.0,
        }

        if ontology:
            q_emb = self.embed_fn(query)
            nodes = ontology.search(q_emb, top_k=5)
            provenance["concepts_activated"] = [
                {"name": n.name, "type": n.node_type, "confidence": n.confidence}
                for n in nodes
            ]
            for n in nodes[:3]:
                rels = ontology.get_relations(n.id)
                provenance["relations_used"].extend([
                    {"type": r.relation_type, "source": n.name,
                     "confidence": r.confidence}
                    for r in rels[:5]
                ])

        if knowledge_graph:
            q_emb = self.embed_fn(query)
            nodes = knowledge_graph.search(q_emb, top_k=5)
            provenance["sources"].extend([
                {"label": n.label, "type": n.node_type,
                 "confidence": n.confidence}
                for n in nodes
            ])
            for n in nodes[:3]:
                edges = knowledge_graph.get_edges(n.id)
                provenance["relations_used"].extend([
                    {"type": e.relation_type, "category": e.category,
                     "confidence": e.confidence}
                    for e in edges[:5]
                ])

        if provenance["concepts_activated"]:
            confs = [c["confidence"] for c in provenance["concepts_activated"]]
            provenance["confidence"] = round(float(np.mean(confs)), 3)

        return provenance

    def get_comprehensive_state(self, state: Dict[str, Any]) -> Dict:
        components = state.get("components", {})
        cei = self.compute_cei(state)
        health = self.compute_health(state)
        return {
            "cei": cei,
            "health": [h.to_dict() for h in health],
            "suggestions": self.get_optimization_suggestions(health),
            "trajectories": self.get_all_trajectories(),
            "heat_map": self.get_heat_map(),
            "events_summary": self.events.get_statistics(),
            "snapshot_count": len(self.snapshots),
            "timestamp": time.time(),
        }

    def get_srv_metrics(self) -> Dict[str, Any]:
        """Compute Semantic Relevance Validator metrics from event history."""
        events = self.events.events
        total = len(events)
        srv_events = [e for e in events if e.component in ("semantic_relevance", "retrieval", "knowledge_grounding")]
        validated = sum(1 for e in srv_events if e.event_type in ("validated", "retrieval_validated"))
        rejected = sum(1 for e in srv_events if e.event_type in ("rejected", "retrieval_rejected"))
        retried = sum(1 for e in srv_events if e.event_type in ("retry", "retrieval_retry"))
        reasoning_blocked = sum(1 for e in srv_events if e.event_type == "reasoning_blocked")
        scores = [e.metadata.get("score", 0.0) for e in srv_events if "score" in e.metadata]
        overlaps = [e.metadata.get("concept_overlap", 0.0) for e in srv_events if "concept_overlap" in e.metadata]
        return {
            "total_validated": validated,
            "total_rejected": rejected,
            "total_retries": retried,
            "reasoning_blocked": reasoning_blocked,
            "semantic_retrieval_accuracy": round(validated / max(validated + rejected, 1), 3),
            "wrong_domain_retrieval_rate": round(rejected / max(validated + rejected, 1), 3),
            "avg_domain_score": round(float(np.mean(scores)) if scores else 0.0, 3),
            "avg_concept_overlap": round(float(np.mean(overlaps)) if overlaps else 0.0, 3),
            "total_srv_events": len(srv_events),
            "total_events": total,
        }

    # ── System lifecycle events (additive) ──────────────────────────────────
    # Each event carries timestamp (event.timestamp), component, status and
    # metadata. Replay (build_replay) and snapshot (record_snapshot /
    # compare_snapshots) are untouched: events keep flowing through the same
    # EvolutionEventCollector.

    def record_system_security_check(self, status: str = "ok",
                                     metadata: Dict = None,
                                     **details) -> str:
        """Security posture check (SYSTEM_SECURITY_CHECK)."""
        return self.record_event(
            component="system",
            event_type=EventType.SYSTEM_SECURITY_CHECK.value,
            status=status,
            after_state=dict(details),
            metadata=metadata,
        )

    def record_crypto_health_check(self, status: str = "ok",
                                   metadata: Dict = None,
                                   **details) -> str:
        """Crypto signing subsystem check (CRYPTO_HEALTH_CHECK)."""
        return self.record_event(
            component="crypto",
            event_type=EventType.CRYPTO_HEALTH_CHECK.value,
            status=status,
            after_state=dict(details),
            metadata=metadata,
        )

    def record_perception_started(self, status: str = "ok",
                                  metadata: Dict = None,
                                  **details) -> str:
        """Perception loop started (PERCEPTION_STARTED)."""
        return self.record_event(
            component="perception",
            event_type=EventType.PERCEPTION_STARTED.value,
            status=status,
            after_state=dict(details),
            metadata=metadata,
        )

    def record_perception_stopped(self, status: str = "ok",
                                  metadata: Dict = None,
                                  **details) -> str:
        """Perception loop stopped (PERCEPTION_STOPPED)."""
        return self.record_event(
            component="perception",
            event_type=EventType.PERCEPTION_STOPPED.value,
            status=status,
            after_state=dict(details),
            metadata=metadata,
        )

    def record_source_adapter_error(self, adapter: str, error: str,
                                    metadata: Dict = None,
                                    **details) -> str:
        """External source acquisition failed (SOURCE_ADAPTER_ERROR)."""
        return self.record_event(
            component="source_adapters",
            event_type=EventType.SOURCE_ADAPTER_ERROR.value,
            status="failed",
            after_state={"adapter": adapter, "error": str(error)[:500], **details},
            metadata=metadata,
        )

    def record_shutdown_complete(self, status: str = "ok",
                                 metadata: Dict = None,
                                 **details) -> str:
        """Ordered shutdown finished (SHUTDOWN_COMPLETE)."""
        return self.record_event(
            component="system",
            event_type=EventType.SHUTDOWN_COMPLETE.value,
            status=status,
            after_state=dict(details),
            metadata=metadata,
        )

    def get_system_events(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Read-only view of system lifecycle events (the six types above),
        newest first."""
        names = {e.value for e in (
            EventType.SYSTEM_SECURITY_CHECK, EventType.CRYPTO_HEALTH_CHECK,
            EventType.PERCEPTION_STARTED, EventType.PERCEPTION_STOPPED,
            EventType.SOURCE_ADAPTER_ERROR, EventType.SHUTDOWN_COMPLETE,
        )}
        out: List[Dict[str, Any]] = []
        for ev in reversed(self.events.events):
            if ev.event_type in names:
                out.append(ev.to_dict())
                if len(out) >= limit:
                    break
        return out

    def get_state(self) -> Dict:
        return {
            "events": self.events.get_statistics(),
            "trajectories": self.get_all_trajectories(),
            "snapshots": len(self.snapshots),
            "system_events": len(self.get_system_events(limit=100000)),
        }

    # ── Replay / Compare / Explain / Export (honest implementations) ────────

    def build_replay(self, response_id: str) -> Dict:
        """Reconstruct the event sequence tied to a response id.

        Events carry the response id in metadata when published by the ask
        pipeline; if none is found we say so explicitly instead of inventing
        a timeline."""
        rid = (response_id or "").strip()
        related = []
        for e in self.events.events:
            md = e.metadata or {}
            haystack = str(md.get("response_id", "")) if md else ""
            if not haystack and e.after_state:
                haystack = str(e.after_state.get("response_id", ""))
            if rid and haystack and rid in haystack:
                related.append(e.to_dict())
        related.sort(key=lambda x: x.get("timestamp", 0))
        return {
            "response_id": rid,
            "replay_available": bool(related),
            "events": related,
            "total_events": len(related),
            "snapshots_since": self.get_cei_history(limit=10),
        }

    def compare_snapshots(self, snapshot_a: str, snapshot_b: str) -> Dict:
        snaps = {s.id: s for s in self.snapshots}
        a, b = snaps.get(snapshot_a), snaps.get(snapshot_b)
        if a is None or b is None:
            missing = [sid for sid in (snapshot_a, snapshot_b)
                       if sid not in snaps]
            return {"valid": False, "error": f"Snapshots not found: {missing}"}
        diffs = []
        all_keys = sorted(set(a.component_states) | set(b.component_states))
        for comp in all_keys:
            sa = a.component_states.get(comp) or {}
            sb = b.component_states.get(comp) or {}
            changed = []
            for k in sorted(set(sa) | set(sb)):
                va, vb = sa.get(k), sb.get(k)
                if va != vb:
                    changed.append({"metric": k, "before": va, "after": vb})
            if changed:
                diffs.append({"component": comp, "changes": changed[:20]})
        return {
            "valid": True,
            "snapshot_a": {"id": a.id, "label": a.label, "timestamp": a.timestamp},
            "snapshot_b": {"id": b.id, "label": b.label, "timestamp": b.timestamp},
            "component_diffs": diffs[:30],
            "elapsed": round(b.timestamp - a.timestamp, 1),
        }

    def explain_change(self, component: str,
                       since_snapshot_id: Optional[str] = None) -> Dict:
        traj = self.trajectories.get(component)
        states = [s for s in (traj.states if traj else []) if isinstance(s, dict)]
        if not states:
            return {
                "component": component,
                "explanation": f"No trajectory recorded for component '{component}'.",
                "available": False,
            }
        first, last = states[0], states[-1]
        metric = "value"
        fv = first.get(metric, 0)
        lv = last.get(metric, 0)
        delta = lv - fv
        direction = "growing" if delta > 0.02 else ("declining" if delta < -0.02 else "stable")
        explanation = (
            f"'{component}' moved from {fv:.3f} to {lv:.3f} "
            f"across {len(states)} recorded states (trend: {direction})."
        )
        return {
            "component": component,
            "available": True,
            "explanation": explanation,
            "trend": direction,
            "from_value": round(fv, 3),
            "to_value": round(lv, 3),
            "delta": round(delta, 3),
            "samples": len(states),
        }

    def explain_cei_change(self) -> Dict:
        history = self.get_cei_history(limit=100)
        if len(history) < 2:
            return {
                "explanation": "Not enough CEI samples to explain a change.",
                "available": False,
            }
        first, last = history[0]["value"], history[-1]["value"]
        delta = last - first
        direction = "growing" if delta > 0.02 else ("declining" if delta < -0.02 else "stable")
        return {
            "explanation": (
                f"CEI went from {first:.3f} to {last:.3f} across "
                f"{len(history)} samples (trend: {direction})."
            ),
            "available": True,
            "trend": direction,
            "from_value": round(first, 3),
            "to_value": round(last, 3),
            "delta": round(delta, 3),
        }

    def export_json(self, export_type: str = "full") -> str:
        import json
        payload = {
            "type": export_type,
            "exported_at": time.time(),
            "snapshots": [s.to_dict() for s in self.snapshots],
            "trajectories": self.get_all_trajectories(),
            "cei_history": self.get_cei_history(limit=1000),
            "cognitive_metrics": self._cognitive_metrics,
        }
        if export_type in ("full", "events"):
            payload["events"] = [
                e.to_dict() for e in self.events.events[-5000:]
            ]
        return json.dumps(payload, indent=2)

    def export_csv(self, export_type: str = "full") -> str:
        import csv
        import io
        buf = io.StringIO()
        writer = csv.writer(buf)
        if export_type == "cei":
            writer.writerow(["timestamp", "value"])
            for h in self.get_cei_history(limit=1000):
                writer.writerow([h["timestamp"], h["value"]])
        else:
            writer.writerow(["timestamp", "component", "event_type",
                             "impact_score", "source", "summary"])
            for e in self.events.events[-5000:]:
                writer.writerow([
                    e.timestamp, e.component, e.event_type,
                    round(e.impact_score, 3), e.source, e._summary(),
                ])
        return buf.getvalue()

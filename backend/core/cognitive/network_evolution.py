"""
Cognitive Network Plasticity — additive, knowledge-driven neural evolution.

Pure additive module. Every neural network of AEON can maintain its own
evolutionary state (experience, learning level, performance metrics,
evolution history) WITHOUT touching the Knowledge Graph, memory systems or
any existing pipeline.

Training is triggered EXCLUSIVELY by consolidated knowledge:

    Document -> Knowledge Acquisition -> Knowledge Validation
        -> Knowledge Graph -> update of the affected networks

Queries, responses and retrieval never trigger learning.

The service only:
  - keeps per-network evolutionary state (in-memory, fully observable);
  - listens to `knowledge_added` events emitted by the KAE after a candidate
    is written into the Knowledge Graph;
  - applies internal plasticity (synaptic weights, population fitness) via
    existing network methods that only mutate internal state;
  - records a traceable evolution entry for every adaptation.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error
from core.utils import safe_confidence

log = logging.getLogger("aeon")

KNOWLEDGE_ADDED_EVENT = "knowledge_added"

# Functional network specializations (aligned with FUNCTIONAL_TYPES in
# core/neural_plasticity.py — read-only reference, never modified).
FUNCTIONAL_TYPES = {
    "memory", "concept", "language", "reasoning",
    "simulation", "self", "attention", "motor",
}

# Competence -> networks mapping. One competence may improve several networks;
# each network keeps its own independent evolution cycle.
_COMPETENCE_NETWORKS: Dict[str, List[str]] = {
    "language": ["language_network"],
    "concept": ["concept_network"],
    "attention": ["attention_network"],
    "associative_memory": ["associative_memory_network"],
    "prediction": ["prediction_network"],
    "abstraction": ["abstraction_network"],
    "memory": ["associative_memory_network", "memory_network"],
    "reasoning": ["reasoning_network"],
}

# Domain keywords used to derive the competence of a knowledge item
# (subject/predicate/object text). Deterministic, conservative mapping.
_DOMAIN_KEYWORDS: Dict[str, List[str]] = {
    "language": [
        "parola", "parole", "parlare", "lingua", "linguaggio", "grammatica",
        "sintassi", "vocabolario", "word", "language", "grammar", "syntax",
        "verbo", "sostantivo", "frase", "traduzione", "translation",
    ],
    "concept": [
        "concetto", "definizione", "significato", "idea", "concetti",
        "concept", "definition", "meaning", "definire", "classificazione",
    ],
    "prediction": [
        "previsione", "prevedere", "futuro", "tendenza", "probabilità",
        "prediction", "forecast", "trend", "probabilità", "previsioni",
    ],
    "abstraction": [
        "astrazione", "generalizzazione", "astratto", "schema", "modello",
        "abstraction", "generalization", "abstract", "pattern", "regola",
    ],
    "attention": [
        "attenzione", "focus", "selezione", "salienza", "concentrazione",
        "attention", "salience", "selective",
    ],
    "associative_memory": [
        "associazione", "ricordo", "memoria", "relazione", "collegamento",
        "association", "memory", "relation", "correlazione", "correlate",
    ],
    "reasoning": [
        "ragionamento", "inferenza", "deduzione", "logica", "conclusione",
        "reasoning", "inference", "deduction", "logic", "conclusion",
    ],
}

_DEFAULT_COMPETENCE = "memory"


def infer_competence(subject: str = "", predicate: str = "",
                     object_: str = "") -> str:
    """Deterministically infer the competence improved by a knowledge item."""
    text = f"{subject} {predicate} {object_}".lower()
    if not text.strip():
        return _DEFAULT_COMPETENCE
    hits: Dict[str, int] = {}
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        hits[domain] = sum(1 for k in keywords if k in text)
    best = max(hits.items(), key=lambda kv: kv[1])
    if best[1] == 0:
        return _DEFAULT_COMPETENCE
    return best[0]


@dataclass
class EvolutionRecord:
    """Traceability entry: which knowledge adapted which network."""

    record_id: str = ""
    knowledge_id: str = ""
    knowledge_summary: str = ""
    network_id: str = ""
    competence: str = ""
    timestamp: float = field(default_factory=time.time)
    metric_deltas: Dict[str, float] = field(default_factory=dict)
    state_version: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "knowledge_id": self.knowledge_id,
            "knowledge_summary": self.knowledge_summary[:200],
            "network_id": self.network_id,
            "competence": self.competence,
            "timestamp": self.timestamp,
            "metric_deltas": {k: round(v, 6) for k, v in self.metric_deltas.items()},
            "state_version": self.state_version,
        }


@dataclass
class NetworkEvolutionState:
    """Evolutionary state owned exclusively by a single neural network."""

    network_id: str = ""
    specialization: str = "general"
    producer: str = ""
    competence: str = ""
    experience_count: int = 0
    update_count: int = 0
    metrics: Dict[str, float] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)
    last_learning: float = 0.0
    state_version: int = 0

    def bump(self) -> None:
        self.update_count += 1
        self.state_version += 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "network_id": self.network_id,
            "specialization": self.specialization,
            "producer": self.producer,
            "competence": self.competence,
            "experience_count": self.experience_count,
            "update_count": self.update_count,
            "metrics": {k: round(v, 6) for k, v in self.metrics.items()},
            "history": self.history[-20:],
            "last_learning": self.last_learning,
            "state_version": self.state_version,
        }


class NetworkEvolutionService:
    """Optional service: tracks the plastic evolution of every neural
    network, driven exclusively by validated knowledge.

    Adapter over existing components — it never modifies them, the KG, the
    memory systems, or the knowledge acquisition pipeline.
    """

    def __init__(
        self,
        event_bus: Optional[Any] = None,
        observatory: Optional[Any] = None,
    ) -> None:
        self._event_bus = event_bus
        self._observatory = observatory
        self._networks: Dict[str, NetworkEvolutionState] = {}
        self._records: List[EvolutionRecord] = []
        self._bindings: Dict[str, Dict[str, Any]] = {}
        self._record_counter = 0
        self._enabled = True
        self._last_payload_sig: tuple = ((), 0.0)
        if self._event_bus is not None:
            try:
                self._event_bus.subscribe(
                    event_type=KNOWLEDGE_ADDED_EVENT,
                    handler=self.on_knowledge_validated,
                )
            except Exception:
                log.debug("NetworkEvolutionService: event bus subscribe failed",
                          exc_info=True)

    # ── registration ────────────────────────────────────────────────────────
    def bind_networks(self, **bindings: Any) -> None:
        """Adapter: register the existing neural components. Accepts:
        engine, neural_plasticity, neural_specialization, neural_population."""
        for name, component in bindings.items():
            if component is not None:
                self._bindings[name] = component
        self._register_existing_networks()

    def register_network(self, network_id: str, specialization: str = "general",
                         producer: str = "", competence: str = "") -> None:
        if not network_id:
            return
        if network_id not in self._networks:
            self._networks[network_id] = NetworkEvolutionState(
                network_id=network_id,
                specialization=specialization,
                producer=producer,
                competence=competence,
            )
        elif competence and not self._networks[network_id].competence:
            self._networks[network_id].competence = competence

    def _register_existing_networks(self) -> None:
        # Core cognitive engine is the primary neural substrate.
        engine = self._bindings.get("engine")
        if engine is not None:
            self.register_network("cognitive_engine", "general",
                                  producer="cognitive_engine", competence="memory")
        # Functional networks (created by NeuralSpecializationEngine).
        spec = self._bindings.get("neural_specialization")
        if spec is not None:
            try:
                networks = getattr(spec, "functional_networks", None) or {}
                for nid, net in networks.items():
                    specialization = str(getattr(net, "specialization", "") or "general")
                    self.register_network(nid, specialization,
                                          producer="neural_specialization")
            except Exception:
                log.debug("register functional networks failed", exc_info=True)
        # Neural populations (NeuralPopulationEngine).
        pop = self._bindings.get("neural_population")
        if pop is not None:
            try:
                for p in (getattr(pop, "populations", None) or []):
                    self.register_network(
                        str(getattr(p, "id", "") or ""),
                        str(getattr(p, "specialization", "") or "general"),
                        producer="neural_population",
                    )
            except Exception:
                log.debug("register populations failed", exc_info=True)
        # The six cognitive competences from the plasticity vision: they are
        # registered upfront so their evolution is observable even before the
        # underlying functional networks emerge.
        vision = {
            "language_network": ("language", "language"),
            "concept_network": ("concept", "concept"),
            "attention_network": ("attention", "attention"),
            "associative_memory_network": ("associative_memory", "memory"),
            "prediction_network": ("prediction", "prediction"),
            "abstraction_network": ("abstraction", "abstraction"),
        }
        for nid, (spec_name, comp) in vision.items():
            self.register_network(nid, spec_name, producer="cognitive_vision",
                                  competence=comp)

    # ── knowledge-driven training ───────────────────────────────────────────
    def on_knowledge_validated(self, event: Any) -> None:
        """Event handler for `knowledge_added`. Only validated knowledge
        written into the KG by the KAE may drive training."""
        if not self._enabled:
            return
        try:
            data = event.data if hasattr(event, "data") else event
            if not isinstance(data, dict):
                data = {}
            subject = str(data.get("subject", "") or "")
            predicate = str(data.get("predicate", "") or "")
            object_ = str(data.get("object", "") or "")
            knowledge_id = str(data.get("edge_id", "") or data.get("candidate_id", "") or "")
            if not subject and not predicate:
                return
            # Deduplicate: the service may receive the same knowledge event
            # twice (direct KAE hook + event bus). Same payload within 1s.
            sig = (knowledge_id, subject, predicate, object_)
            now = time.time()
            if sig == self._last_payload_sig[0] and now - self._last_payload_sig[1] < 1.0:
                return
            self._last_payload_sig = (sig, now)
            confidence = safe_confidence(data.get("confidence", 0.5))
            competence = infer_competence(subject, predicate, object_)
            for network_id in _COMPETENCE_NETWORKS.get(competence, []):
                self._train_network(
                    network_id=network_id,
                    competence=competence,
                    knowledge_id=knowledge_id,
                    knowledge_summary=f"{subject} {predicate} {object_}",
                    confidence=confidence,
                )
            self._sync_observatory()
        except Exception:
            log.debug("NetworkEvolutionService: knowledge event failed",
                      exc_info=True)

    def _train_network(self, network_id: str, competence: str,
                       knowledge_id: str, knowledge_summary: str,
                       confidence: float) -> None:
        state = self._networks.get(network_id)
        if state is None:
            self.register_network(network_id, competence, producer="cognitive_vision",
                                  competence=competence)
            state = self._networks.get(network_id)
        if state is None:
            return

        _metrics_before = dict(state.metrics)
        # Apply internal plasticity only (synaptic weights / population
        # fitness). Never writes to memory or the Knowledge Graph.
        deltas = self._apply_internal_plasticity(network_id, competence, confidence)

        state.experience_count += 1
        state.bump()
        state.last_learning = time.time()
        state.metrics = self._merge_metrics(state.metrics, deltas)

        record = EvolutionRecord(
            record_id=f"evo_{int(time.time() * 1000)}_{state.state_version}",
            knowledge_id=knowledge_id or knowledge_summary[:60],
            knowledge_summary=knowledge_summary,
            network_id=network_id,
            competence=competence,
            metric_deltas=deltas,
            state_version=state.state_version,
        )
        self._records.append(record)
        if len(self._records) > 500:
            self._records = self._records[-250:]
        state.history.append(record.to_dict())
        if len(state.history) > 100:
            state.history = state.history[-50:]

        if self._observatory is not None:
            try:
                self._observatory.record_neural_update(record.to_dict())
            except Exception as exc:
                log_silent_error("network_evolution", "internal", exc=exc)
        log.debug("plasticity: %s updated by knowledge %s (deltas=%s)",
                  network_id, knowledge_id[:40], deltas)

    def _apply_internal_plasticity(self, network_id: str, competence: str,
                                   confidence: float) -> Dict[str, float]:
        """Apply existing plasticity methods that only mutate internal state.

        - neural_plasticity.adapt_synapses(engine.neurons): synaptic weights.
        - neural_population.reinforce(pop_id): internal population fitness.
        Returns the metric deltas observed.
        """
        deltas: Dict[str, float] = {}
        plastic = self._bindings.get("neural_plasticity")
        engine = self._bindings.get("engine")
        if plastic is not None and engine is not None and hasattr(plastic, "adapt_synapses"):
            try:
                neurons = getattr(engine, "neurons", None)
                if neurons:
                    before = plastic.get_state() if hasattr(plastic, "get_state") else {}
                    plastic.adapt_synapses(neurons)
                    after = plastic.get_state() if hasattr(plastic, "get_state") else {}
                    for key in ("global_plasticity", "global_coherence",
                                "connection_density", "specialization_index"):
                        if key in before and key in after:
                            deltas[f"plasticity.{key}"] = safe_confidence(
                                float(after[key]) - float(before[key]))
            except Exception:
                log.debug("adapt_synapses failed", exc_info=True)

        pop = self._bindings.get("neural_population")
        if pop is not None and hasattr(pop, "reinforce") and hasattr(pop, "populations"):
            try:
                for p in (getattr(pop, "populations", None) or []):
                    if str(getattr(p, "specialization", "") or "") == competence:
                        pop.reinforce(str(getattr(p, "id", "") or ""), delta=0.02)
                        deltas[f"population.{competence}.fitness"] = 0.02
            except Exception:
                log.debug("population reinforce failed", exc_info=True)

        # Learning-rate scaled by knowledge confidence; deterministic.
        deltas["experience"] = 1.0
        deltas["confidence_contribution"] = confidence
        return deltas

    @staticmethod
    def _merge_metrics(metrics: Dict[str, float],
                       deltas: Dict[str, float]) -> Dict[str, float]:
        out = dict(metrics)
        for k, v in deltas.items():
            out[k] = round(float(out.get(k, 0.0)) + float(v), 6)
        return out

    # ── experience-driven plasticity (reuse outcomes) ─────────────────────
    def on_reuse_experience(self, *, concept: str = "",
                            outcome_sign: str = "neutral",
                            evidence_strength: float = 0.0,
                            confidence: float = 0.0,
                            source_id: str = "",
                            learning_delta: Optional[float] = None) -> Dict[str, float]:
        """Explicit reuse-experience path: a real, measured reuse outcome may
        apply small bounded plasticity to the neural substrate.

        Distinct from ``on_knowledge_validated`` (acquisition-driven): this
        path is invoked ONLY when the CognitiveAdaptationStore has real
        measured evidence. It never fabricates deltas and never writes the
        Knowledge Graph or memory systems.

        - positive learning  → reinforce the matching competence network(s)
        - negative learning  → weaken the matching competence network(s)
        - neutral/insufficient evidence → no neural change
        """
        if not self._enabled:
            return {}
        if outcome_sign not in ("positive_learning", "negative_learning"):
            return {}
        if not concept or evidence_strength <= 0.0:
            return {}
        try:
            competence = infer_competence(concept, "", "")
            network_ids = _COMPETENCE_NETWORKS.get(competence, [])
            deltas: Dict[str, float] = {}
            scaled = max(0.001, min(0.05, evidence_strength * 0.02))
            pop = self._bindings.get("neural_population")
            plastic = self._bindings.get("neural_plasticity")
            engine = self._bindings.get("engine")

            for network_id in network_ids or []:
                state = self._networks.get(network_id)
                if state is None:
                    self.register_network(network_id, competence,
                                          producer="cognitive_vision",
                                          competence=competence)
                    state = self._networks.get(network_id)
                if state is None:
                    continue
                _metrics_before = dict(state.metrics)
                applied = False
                # population-level fitness (existing internal plasticity)
                if pop is not None and hasattr(pop, "populations"):
                    for p in (getattr(pop, "populations", None) or []):
                        if str(getattr(p, "specialization", "") or "") == competence:
                            pid = str(getattr(p, "id", "") or "")
                            if outcome_sign == "positive_learning":
                                pop.reinforce(pid, delta=scaled)
                            else:
                                pop.weaken(pid, delta=scaled)
                            deltas[f"population.{competence}.fitness"] = (
                                round(float(deltas.get(f"population.{competence}.fitness", 0.0))
                                      + (-scaled if outcome_sign == "negative_learning" else scaled), 6))
                            applied = True
                # synaptic plasticity through the existing engine method
                if plastic is not None and engine is not None and hasattr(plastic, "adapt_synapses"):
                    try:
                        plastic.adapt_synapses(getattr(engine, "neurons", None) or {})
                        applied = True
                    except Exception:
                        log.debug("reuse plasticity failed", exc_info=True)

                if applied:
                    state.experience_count += 1
                    state.bump()
                    state.last_learning = time.time()
                    state.metrics = self._merge_metrics(state.metrics, {
                        "experience": 1.0,
                        "reuse_outcome": -scaled if outcome_sign == "negative_learning" else scaled,
                        "reuse_confidence": safe_confidence(confidence),
                    })
                    record = EvolutionRecord(
                        record_id=f"reuse_{int(time.time() * 1000)}_{state.state_version}",
                        knowledge_id=concept,
                        knowledge_summary=f"{concept} (reuse {outcome_sign})",
                        network_id=network_id,
                        competence=competence,
                        metric_deltas={
                            "experience": 1.0,
                            "reuse_outcome": -scaled if outcome_sign == "negative_learning" else scaled,
                            "reuse_confidence": safe_confidence(confidence),
                        },
                        state_version=state.state_version,
                    )
                    self._records.append(record)
                    if len(self._records) > 500:
                        self._records = self._records[-250:]
                    state.history.append(record.to_dict())
                    if len(state.history) > 100:
                        state.history = state.history[-50:]
                    if self._observatory is not None:
                        try:
                            self._observatory.record_neural_update(record.to_dict())
                        except Exception as exc:
                            log_silent_error("network_evolution", "internal", exc=exc)
            self._sync_observatory()
            deltas["learning_delta"] = round(float(learning_delta or 0.0), 4)
            return deltas
        except Exception:
            log.debug("NetworkEvolutionService: reuse experience failed",
                      exc_info=True)
            return {}

    # ── observability ───────────────────────────────────────────────────────
    def get_state(self) -> Dict[str, Any]:
        return {
            "enabled": self._enabled,
            "networks": {nid: st.to_dict()
                         for nid, st in sorted(self._networks.items())},
            "total_updates": sum(st.update_count for st in self._networks.values()),
            "total_records": len(self._records),
        }

    def get_network_state(self, network_id: str) -> Optional[Dict[str, Any]]:
        st = self._networks.get(network_id)
        return st.to_dict() if st else None

    def get_update_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self._records[-limit:]]

    def get_competence_progression(self) -> Dict[str, Any]:
        """Progression of each competence (experience, updates, latest
        metrics) across all registered networks."""
        by_comp: Dict[str, Dict[str, Any]] = {}
        for st in self._networks.values():
            comp = st.competence or st.specialization or "general"
            entry = by_comp.setdefault(comp, {
                "experience_count": 0, "update_count": 0,
                "networks": [], "last_learning": 0.0,
            })
            entry["experience_count"] += st.experience_count
            entry["update_count"] += st.update_count
            entry["networks"].append(st.network_id)
            entry["last_learning"] = max(entry["last_learning"], st.last_learning)
        return by_comp

    def get_learning_progression(self) -> Dict[str, Any]:
        """Learning trend: cumulative updates over time windows."""
        now = time.time()
        windows = {"1h": 0, "24h": 0, "7d": 0}
        for r in self._records:
            age = now - r.timestamp
            if age <= 3600:
                windows["1h"] += 1
            if age <= 86400:
                windows["24h"] += 1
            if age <= 7 * 86400:
                windows["7d"] += 1
        return {
            "windows": windows,
            "total": len(self._records),
            "active_networks": [nid for nid, st in self._networks.items()
                                if st.update_count > 0],
        }

    def get_knowledge_network_relations(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Traceability: which knowledge adapted which network, when,
        and which metrics changed."""
        return [
            {
                "knowledge_id": r.knowledge_id,
                "knowledge_summary": r.knowledge_summary[:200],
                "network_id": r.network_id,
                "competence": r.competence,
                "timestamp": r.timestamp,
                "metric_deltas": {k: round(v, 6) for k, v in r.metric_deltas.items()},
                "state_version": r.state_version,
            }
            for r in self._records[-limit:]
        ]

    def _sync_observatory(self) -> None:
        if self._observatory is not None:
            try:
                self._observatory.set_neural_evolution(self.get_state())
            except Exception as exc:
                log_silent_error("network_evolution", "internal", exc=exc)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

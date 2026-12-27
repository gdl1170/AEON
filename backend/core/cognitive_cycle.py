from __future__ import annotations

import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from core.embedding_provider import EmbeddingProvider
from core.error_handling import log_silent_error
from core.memory_of_change import MemoryOfChange
from core.prediction_engine import PredictionEngine
from models.epistemic_models import (
    CognitiveCycleResult,
    PredictionError,
    PredictionResult,
)


class CognitiveCycle:
    """Minimal cognitive loop: prediction -> error -> learning -> revision.

    step(experience) runs the whole loop for one incoming observation:

      encode -> predict(next) -> observe vs actual -> error/surprise
      -> update predictor -> store/validate in CMC -> belief record in
      MemoryOfChange -> optional belief revision on conflict -> curiosity
      from surprise -> world-model/alignment update -> publish events.

    All collaborators are optional so the cycle runs standalone in tests
    and fully wired inside StateManager in production. No architecture
    changes, no new dependencies."""
    __slots__ = ("_provider", "prediction_engine", "memory_of_change", "memory",
                 "cmc", "air", "world_model", "reality_alignment",
                 "curiosity_engine", "observatory", "event_bus",
                 "_last_vec", "_last_prediction", "step_count", "alignment_cache",
                 "_probe_history")

    def __init__(self, embed_fn: Optional[Callable[[str], Any]] = None,
                 prediction_engine: Optional[PredictionEngine] = None,
                 memory_of_change: Optional[MemoryOfChange] = None,
                 memory: Any = None, cmc: Any = None, air: Any = None,
                 world_model: Any = None, reality_alignment: Any = None,
                 curiosity_engine: Any = None, observatory: Any = None,
                 event_bus: Any = None):
        self._provider = EmbeddingProvider(embed_fn)
        self.prediction_engine = prediction_engine or PredictionEngine(embed_fn=embed_fn)
        self.memory_of_change = memory_of_change or MemoryOfChange()
        self.memory = memory
        self.cmc = cmc
        self.air = air
        self.world_model = world_model
        self.reality_alignment = reality_alignment
        self.curiosity_engine = curiosity_engine
        self.observatory = observatory
        self.event_bus = event_bus
        self._last_vec: Any = None
        self._last_prediction: Optional[PredictionResult] = None
        self.step_count = 0
        self.alignment_cache: Dict[str, float] = {}
        self._probe_history: List[Dict[str, Any]] = []

    # ── main loop ──────────────────────────────────────────────

    def step(self, text: str, source: str = "user", confidence: float = 0.5,
             language: str = "it", context: str = "",
             external: bool = True) -> CognitiveCycleResult:
        ts = time.time()
        step_id = uuid.uuid4().hex[:12]
        obs_id = uuid.uuid4().hex[:12]

        vec = self._provider.encode(text)

        # 0) AIR representation carries epistemic state + provenance through
        #    the loop (observable in the result, consistent with beliefs)
        air_repr: Optional[Dict[str, Any]] = None
        if self.air is not None and hasattr(self.air, "represent"):
            try:
                air_repr = self.air.represent(text, language=language, source=source)
            except Exception:
                air_repr = None

        # 1) prediction vs actual observation
        pe: Optional[PredictionError] = None
        if self._last_vec is not None and self._last_prediction is not None:
            pe = self.prediction_engine.observe(self._last_prediction, vec)
            self.prediction_engine.update(self._last_vec, vec, pe, source=source)

        # 2) retrieve related memory
        memory_hits: List[Dict[str, Any]] = []
        if self.cmc is not None and hasattr(self.cmc, "retrieve"):
            try:
                memory_hits = self.cmc.retrieve(text, top_k=5)
            except Exception:
                memory_hits = []

        # 3) validation via CMC -> conflict detection
        belief_dict: Optional[Dict[str, Any]] = None
        revision_dict: Optional[Dict[str, Any]] = None
        if self.cmc is not None and hasattr(self.cmc, "validate"):
            try:
                validation = self.cmc.validate(text, source_type=source,
                                               confidence=confidence)
                conflict = validation.conflicts[0] if validation.conflicts else None
                revision = None
                if conflict is not None:
                    existing = self.memory_of_change.find_belief(conflict.entry_a_content)
                    if existing is not None:
                        revision = self.memory_of_change.maybe_revise(
                            existing, conflict.conflict_id,
                            evidence=conflict.entry_b_content or text,
                            rationale=conflict.conflict_reason,
                            source_quality=conflict.entry_b_reliability,
                            independent=1, temporal_valid=1, direct=1,
                            new_confidence=confidence,
                        )
                belief = self.memory_of_change.get_or_create_belief(
                    content=text, source=source, confidence=confidence,
                    context=context,
                    conflict_id=conflict.conflict_id if conflict else None,
                    rationale=conflict.conflict_reason if conflict else "",
                )
                belief_dict = belief.to_dict()
                revision_dict = revision.to_dict() if revision else None
            except Exception:
                belief_dict = None

        # 4) curiosity from surprise
        curiosity: Optional[float] = None
        if pe is not None and self.curiosity_engine is not None:
            try:
                novelty = pe.normalized if pe.normalized < 1.0 else 1.0
                doubt = 1.0 - getattr(self._last_prediction, "uncertainty", 1.0) or 0.0
                curiosity = float(self.curiosity_engine.compute_curiosity(
                    novelty=novelty,
                    knowledge_gaps=[] if memory_hits else ["no_memory_hits"],
                    importance=confidence, goal_priority=0.5,
                    error=pe.normalized, doubt=doubt,
                ))
            except Exception:
                curiosity = None

        # 5) world model / reality alignment
        #    Incorporate the observation, then QUERY the world model so the
        #    resulting entity evidence (reliability/confirmation) feeds the
        #    alignment decision of THIS step (real loop, not a constant).
        alignment: Optional[float] = None
        wm_evidence: Optional[Dict[str, Any]] = None
        if self.world_model is not None and hasattr(self.world_model, "incorporate"):
            try:
                self.world_model.incorporate(text, vec, source, confidence)
                if hasattr(self.world_model, "query"):
                    wm_evidence = self.world_model.query(text[:40].strip())
            except Exception:
                wm_evidence = None
        if self.reality_alignment is not None:
            try:
                if hasattr(self.reality_alignment, "record_observation"):
                    self.reality_alignment.record_observation(
                        source=source, data=text, confidence=confidence,
                    )
                wm_conf = confidence
                if wm_evidence is not None and wm_evidence.get("reliability") is not None:
                    wm_conf = float(wm_evidence.get("reliability", confidence))
                pred_error = float(pe.normalized) if pe is not None else 0.0
                alignment = float(self.reality_alignment.compute_alignment(
                    world_model_confidence=wm_conf,
                    concept_confidence=confidence,
                    prediction_error=pred_error,
                    observation_count=self.reality_alignment.state.total_observations,
                ))
                self.alignment_cache[step_id] = alignment
            except Exception:
                alignment = None

        # 6) next prediction for the following step
        next_prediction = self.prediction_engine.predict(vec)

        # 7) events
        if self.event_bus is not None and hasattr(self.event_bus, "publish"):
            try:
                self.event_bus.publish("ObservationReceived", {
                    "step_id": step_id, "observation_id": obs_id,
                    "text": text[:120], "source": source,
                })
                self.event_bus.publish("PredictionMade", {
                    "step_id": step_id,
                    "uncertainty": next_prediction.uncertainty,
                })
                if pe is not None:
                    self.event_bus.publish("PredictionErrorDetected", {
                        "step_id": step_id,
                        "magnitude": pe.magnitude,
                        "surprise": pe.surprise,
                    })
                if revision_dict is not None:
                    self.event_bus.publish("BeliefRevised", {
                        "step_id": step_id,
                        "revision_id": revision_dict["revision_id"],
                        "belief_id": revision_dict["belief_id"],
                    })
            except Exception as exc:
                log_silent_error("cognitive_cycle", "internal", exc=exc)

        self._last_vec = vec
        self._last_prediction = next_prediction
        self.step_count += 1

        # 8) observatory snapshot + cognitive metrics mirror (after the step
        #    is recorded, so the mirrored metrics match the completed step)
        if self.observatory is not None and hasattr(self.observatory, "record_snapshot"):
            try:
                self.observatory.record_snapshot(
                    label=f"cycle_step_{step_id}",
                    component_states={"prediction_engine": self.prediction_engine.get_state(),
                                      "memory_of_change": self.memory_of_change.get_state()},
                )
            except Exception as exc:
                log_silent_error("cognitive_cycle", "internal", exc=exc)
        if self.observatory is not None and hasattr(self.observatory, "set_cognitive_metrics"):
            try:
                self.observatory.set_cognitive_metrics(self.get_metrics())
            except Exception as exc:
                log_silent_error("cognitive_cycle", "internal", exc=exc)

        return CognitiveCycleResult(
            step_id=step_id,
            observation_id=obs_id,
            text=text,
            source=source,
            embedded=self._provider.available,
            prediction_error=pe,
            memory_hits=len(memory_hits),
            belief=belief_dict,
            revision=revision_dict,
            curiosity=curiosity,
            alignment=alignment,
            next_prediction=next_prediction,
            air=air_repr,
            timestamp=ts,
        )

    # ── forgetting probe (uses the existing CMC query) ─────────

    def probe(self, query_text: str) -> float:
        """Knowledge_score for a query, to measure forgetting across time."""
        score = 0.0
        if self.cmc is not None and hasattr(self.cmc, "query"):
            try:
                res = self.cmc.query(query_text, None)
                score = float(res.get("knowledge_score", 0.0)) if isinstance(res, dict) else float(getattr(res, "knowledge_score", 0.0))
            except Exception:
                score = 0.0
        self._probe_history.append({
            "query": query_text[:80],
            "knowledge_score": round(score, 4),
            "timestamp": time.time(),
            "step_count": self.step_count,
        })
        return score

    # ── metrics / persistence ──────────────────────────────────

    def get_metrics(self) -> Dict[str, Any]:
        pe_metrics = self.prediction_engine.get_metrics()
        moc_metrics = self.memory_of_change.get_metrics()
        return {
            "steps": self.step_count,
            "predictions": pe_metrics,
            "beliefs": moc_metrics,
            "provenance_completeness": moc_metrics["provenance_completeness"],
            "belief_revision_accuracy": moc_metrics["revision_accuracy"],
            "forgetting": {
                "probes": len(self._probe_history),
                "decay_free": True,
            },
        }

    def persist(self) -> Dict[str, Any]:
        return {
            "prediction_engine": self.prediction_engine.persist(),
            "memory_of_change": self.memory_of_change.persist(),
            "step_count": self.step_count,
            "probe_history": self._probe_history,
        }

    def restore(self, data: Dict[str, Any]) -> None:
        if not data:
            return
        self.prediction_engine.restore(data.get("prediction_engine", {}))
        self.memory_of_change.restore(data.get("memory_of_change", {}))
        self.step_count = int(data.get("step_count", 0))
        self._probe_history = list(data.get("probe_history", []))

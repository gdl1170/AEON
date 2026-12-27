from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from api.routes._shared import _sm, lineage
from core.cognitive_algebra_engine import CognitiveAlgebraEngine, CognitiveAlgebraState
from core.live_metrics import fitness, live_metrics
from core.security import reset_rate_allowed

log = logging.getLogger("aeon")

router = APIRouter(prefix="/algebra", tags=["algebra"])

_algebra_engine: Optional[CognitiveAlgebraEngine] = None


def get_engine() -> CognitiveAlgebraEngine:
    global _algebra_engine
    if _algebra_engine is None:
        _algebra_engine = CognitiveAlgebraEngine(embed_fn=_sm.engine.embed_text)
        snap = lineage.active_snapshot_id
        if snap and snap in lineage.snapshots:
            s = lineage.snapshots[snap]
            _algebra_engine.initialize_from_snapshot(s.to_dict())
    if not _algebra_engine.events:
        # No operator ran yet: the state is what AEON measures now, not zeros.
        _algebra_engine.current_state = _measured_state()
    return _algebra_engine


def _measured_state() -> CognitiveAlgebraState:
    metrics = live_metrics(_sm)
    fit = fitness(metrics)
    return CognitiveAlgebraState(
        knowledge_space={"total_items": metrics["kg_nodes"], "total_relations": metrics["kg_edges"],
                         "total_concepts": metrics["concepts_formed"]["active"],
                         "coherence_score": metrics["knowledge_growth"] or 0.0},
        understanding_space={"level": fit["understanding_depth"] or 0.0},
        identity_space={"coherence": metrics["identity_stability"]},
        metacognition_space={"known_unknowns": metrics["open_gaps"],
                             "uncertainties": metrics["open_gaps"]},
        cognitive_fitness={"overall": fit["overall"] or 0.0})


class IntegrateRequest(BaseModel):
    content: str = ""
    new_concepts: int = 0
    new_relations: int = 0
    metadata: Dict[str, Any] = {}


class ReviseRequest(BaseModel):
    hypothesis: str = ""
    supports: bool = True
    confidence_shift: float = 0.1
    conflicts: list = []


class UnderstandingRequest(BaseModel):
    experience_factor: float = 0.0
    reasoning_factor: float = 0.0
    prediction_factor: float = 0.0
    transfer_factor: float = 0.0


class SimulateRequest(BaseModel):
    hypothesis: str = "unknown"
    type: str = "prediction"
    expected_outcome: str = ""
    confidence: float = 0.5
    alternatives: int = 2


class EvolveRequest(BaseModel):
    protocol: str = "default"
    events: int = 1
    metadata: Dict[str, Any] = {}


class MetacognitionRequest(BaseModel):
    limits: list = []


class FitnessRequest(BaseModel):
    prediction_accuracy: Optional[float] = None
    simulation_accuracy: Optional[float] = None


@router.get("/state")
async def get_algebra_state():
    engine = get_engine()
    return {
        "algebra_state": engine.current_state.to_dict(),
        "fitness": engine.fitness_history[-1].to_dict() if engine.fitness_history else None,
    }


@router.get("/operators")
async def get_operators():
    engine = get_engine()
    status = engine.get_status()
    return {"operators": status["operators"]}


@router.get("/fitness")
async def get_fitness():
    engine = get_engine()
    if not engine.fitness_history:
        engine.calculate_fitness()
    return {
        "current": engine.fitness_history[-1].to_dict() if engine.fitness_history else None,
        "history": [f.to_dict() for f in engine.fitness_history[-50:]],
    }


@router.get("/distance/{state_a}/{state_b}")
async def get_distance(state_a: str, state_b: str):
    engine = get_engine()
    result = engine.compare_states(state_a, state_b)
    if result is None:
        raise HTTPException(status_code=404, detail="State not found")
    return {"distance": result.to_dict()}


@router.post("/integrate")
async def integrate_experience(req: IntegrateRequest):
    engine = get_engine()
    result = engine.integrate_experience(req.model_dump())
    return result


@router.post("/revise")
async def revise_beliefs(req: ReviseRequest):
    engine = get_engine()
    result = engine.revise_beliefs(req.model_dump())
    return result


@router.post("/understand")
async def evaluate_understanding(req: UnderstandingRequest):
    engine = get_engine()
    result = engine.evaluate_understanding(req.model_dump())
    return result


@router.post("/simulate")
async def simulate(req: SimulateRequest):
    engine = get_engine()
    result = engine.simulate_future(req.model_dump())
    return result


@router.post("/evolve")
async def evolve(req: EvolveRequest):
    engine = get_engine()
    result = engine.evolve_state(req.model_dump())
    return result


@router.post("/metacognition")
async def metacognition(req: MetacognitionRequest):
    engine = get_engine()
    result = engine.measure_metacognition(req.model_dump())
    return result


@router.post("/fitness")
async def compute_fitness(req: FitnessRequest):
    engine = get_engine()
    extra = {}
    if req.prediction_accuracy is not None:
        extra["prediction_accuracy"] = req.prediction_accuracy
    if req.simulation_accuracy is not None:
        extra["simulation_accuracy"] = req.simulation_accuracy
    score = engine.calculate_fitness(extra or None)
    return {"fitness": score.to_dict()}


@router.get("/history")
async def get_history(limit: int = 50):
    engine = get_engine()
    return {
        "states": [s.to_dict() for s in engine.history[-limit:]],
        "events": [e.to_dict() for e in engine.events[-limit:]],
        "transformations": [t.to_dict() for t in engine.transformations[-limit:]],
    }


@router.get("/events")
async def get_events(limit: int = 50):
    engine = get_engine()
    return {"events": [e.to_dict() for e in engine.events[-limit:]]}


@router.get("/transformations")
async def get_transformations(limit: int = 50):
    engine = get_engine()
    return {"transformations": [t.to_dict() for t in engine.transformations[-limit:]]}


@router.post("/reset")
async def reset_algebra(request: Request = None):
    client_ip = request.client.host if request and request.client else "unknown"
    if not reset_rate_allowed(client_ip):
        raise HTTPException(status_code=429, detail="Too many resets, retry later")
    engine = get_engine()
    engine.reset_state()
    return {"status": "reset"}


@router.post("/initialize-from-snapshot")
async def initialize_from_snapshot(snapshot_id: str):
    engine = get_engine()
    snap = lineage.snapshots.get(snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    engine.initialize_from_snapshot(snap.to_dict())
    return {"status": "initialized", "snapshot_id": snapshot_id}

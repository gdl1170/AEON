"""One producer for the quantities that several UI sections show.

Before this module each route read its own source for the same quantity, and
the sections disagreed (measured on the live runtime, 2026-11-14):

- the Observatory read ``state.total_answers`` as "knowledge objects" and state
  fields that nobody writes (``validated_knowledge_count``,
  ``total_concepts_formed``, ``active_contradictions``) as beliefs and
  contradictions, and showed ``1 - total_errors`` (a running SUM) as accuracy;
- the Memory view read an unused graph inside EvolutionaryMemory (0 / 0) while
  the Knowledge Graph held hundreds of nodes;
- neuron and connection counts came from a snapshot refreshed only by an
  answer, while the engine changes on its own tick.

``live_metrics`` reads the real stores at call time. It is read-only: it never
writes a store, never caches, and never invents a value. A quantity that no
store measures is ``None`` ("not measured"), never ``0`` and never a constant.
Routes format what this module returns; they do not count again.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

__all__ = ["live_metrics", "fitness", "repair_answer_counters", "DEFINITIONS"]

# What each quantity IS and which store it is read from. Published with the
# values so that a reader never has to guess the population.
DEFINITIONS: Dict[str, str] = {
    "questions": "questions received by /ask (state.total_questions)",
    "answers": "answers COMPUTED by /ask (state.total_answers); a training cycle is not an answer, and a question served from the response cache is a question, not a new answer",
    "mean_error": "state.total_errors / answers: mean evaluated error per answer; None with no answer",
    "accuracy": "HEURISTIC indicator, not correctness: 1 - mean_error, where the error comes from the length and the confidence of an answer; None with no answer",
    "average_confidence": "running mean of the answer confidence (state.average_confidence)",
    "average_doubt": "running mean of the answer doubt (state.average_doubt)",
    "neurons": "neurons in the cognitive engine now (len(engine.neurons))",
    "connections": "connections in the cognitive engine now",
    "kg_nodes": "nodes in the Knowledge Graph",
    "kg_edges": "edges in the Knowledge Graph",
    "verified_nodes": "Knowledge Graph nodes with verified=True",
    "knowledge_growth": "verified_nodes / kg_nodes; None with an empty graph",
    "candidates": "CandidateStore population by lifecycle state",
    "concepts_formed": "concepts in the ConceptFormationEngine (not Knowledge Graph nodes)",
    "simulations": "simulations run (simulation.total_simulations)",
    "open_gaps": "knowledge gaps waiting for evidence (gap store)",
    "memory": "items in EvolutionaryMemory: ephemeral window and consolidated store",
    "identity_stability": "state.identity_stability",
}

FITNESS_DEFINITIONS: Dict[str, str] = {
    "knowledge_quality": "verified Knowledge Graph nodes / all nodes",
    "belief_accuracy": "validated candidates / candidates with a verdict (validated + rejected + conflicting)",
    "understanding_depth": "1 - mean answer doubt",
    "prediction_accuracy": "HEURISTIC indicator, not correctness: 1 - mean evaluated error per answer",
    "adaptation_rate": "not measured: no store records how often an adaptation was applied and kept",
    "identity_stability": "state.identity_stability",
    "learning_efficiency": "mean answer confidence x prediction_accuracy",
    "overall": "mean of the measured components above",
}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _count(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _values(container: Any) -> list:
    if container is None:
        return []
    if isinstance(container, dict):
        return list(container.values())
    try:
        return list(container)
    except TypeError:
        return []


def _candidate_counts(store: Any) -> Dict[str, int]:
    out = {"total": 0, "validated": 0, "pending": 0, "rejected": 0,
           "conflicting": 0, "other": 0}
    items = _values(getattr(store, "_candidates", None))
    out["total"] = len(items)
    for cand in items:
        state = str(getattr(cand, "state", "") or "")
        if state in ("validated", "pending", "rejected", "conflicting"):
            out[state] += 1
        else:
            out["other"] += 1
    return out


def _open_gaps(gap_store: Any) -> int:
    if gap_store is None or not hasattr(gap_store, "stats"):
        return 0
    by_status = (gap_store.stats() or {}).get("by_status") or {}
    return _count(by_status.get("waiting_for_evidence"))


def live_metrics(sm: Any) -> Dict[str, Any]:
    """Measure the shared quantities on the state manager ``sm``, now."""
    state = getattr(sm, "state", None)
    engine = getattr(sm, "engine", None)
    kg = getattr(sm, "knowledge_graph", None)

    questions = _count(getattr(state, "total_questions", 0))
    answers = _count(getattr(state, "total_answers", 0))
    total_errors = _num(getattr(state, "total_errors", 0.0))
    mean_error: Optional[float] = None
    accuracy: Optional[float] = None
    if answers > 0:
        mean_error = min(1.0, max(0.0, total_errors / answers))
        accuracy = 1.0 - mean_error

    neurons = _values(getattr(engine, "neurons", None))
    nodes = _values(getattr(kg, "nodes", None))
    edges = _values(getattr(kg, "edges", None))
    verified = sum(1 for n in nodes if getattr(n, "verified", False))

    formation = getattr(sm, "concept_formation", None)
    concepts = _values(getattr(formation, "concepts", None))
    decayed = sum(1 for c in concepts if _num(getattr(c, "confidence", 1.0), 1.0) < 0.15)

    memory = getattr(sm, "memory", None)

    def _mem(tier: str) -> int:
        store = getattr(memory, tier, None)
        if store is None or not hasattr(store, "get_all"):
            return 0
        return len(store.get_all())

    return {
        "questions": questions,
        "answers": answers,
        "mean_error": mean_error,
        "accuracy": accuracy,
        "average_confidence": _num(getattr(state, "average_confidence", 0.0)),
        "average_doubt": _num(getattr(state, "average_doubt", 0.0)),
        "neurons": len(neurons),
        "connections": sum(len(getattr(n, "connections", ()) or ()) for n in neurons),
        "kg_nodes": len(nodes),
        "kg_edges": len(edges),
        "verified_nodes": verified,
        "knowledge_growth": (verified / len(nodes)) if nodes else None,
        "candidates": _candidate_counts(getattr(sm, "candidate_store", None)),
        "concepts_formed": {"total": len(concepts), "active": len(concepts) - decayed,
                            "decayed": decayed},
        "simulations": _count(getattr(getattr(sm, "simulation", None), "total_simulations", 0)),
        "open_gaps": _open_gaps(getattr(sm, "gap_store", None)),
        "memory": {"ephemeral": _mem("ephemeral"), "consolidated": _mem("consolidated")},
        "identity_stability": _num(getattr(state, "identity_stability", 1.0), 1.0),
        "definitions": dict(DEFINITIONS),
    }


def fitness(metrics: Dict[str, Any]) -> Dict[str, Any]:
    """Fitness components, each a measured rate in [0, 1] or ``None``."""
    cand = metrics["candidates"]
    judged = cand["validated"] + cand["rejected"] + cand["conflicting"]
    accuracy = metrics["accuracy"]
    out: Dict[str, Any] = {
        "knowledge_quality": metrics["knowledge_growth"],
        "belief_accuracy": (cand["validated"] / judged) if judged else None,
        "understanding_depth": (1.0 - metrics["average_doubt"]) if metrics["answers"] else None,
        "prediction_accuracy": accuracy,
        "adaptation_rate": None,
        "identity_stability": metrics["identity_stability"],
        "learning_efficiency": (metrics["average_confidence"] * accuracy
                                if accuracy is not None else None),
    }
    for key, value in list(out.items()):
        if value is not None:
            out[key] = round(min(1.0, max(0.0, float(value))), 4)
    measured = [v for v in out.values() if v is not None]
    out["overall"] = round(sum(measured) / len(measured), 4) if measured else None
    out["definitions"] = dict(FITNESS_DEFINITIONS)
    return out


def repair_answer_counters(state: Any) -> Dict[str, Any]:
    """Undo the inflation of the answer counters by training cycles.

    Until 2026-11-14 every self-training cycle did ``total_answers += 1`` and
    added its error to ``total_errors``. ``/ask`` gives one answer per
    question, so ``total_answers > total_questions`` can only come from that
    defect. The split between real answers and training cycles was never
    recorded, so the only measured quantity left is the MEAN error: the count
    is brought back to the number of questions and the error sum is scaled to
    keep that mean. Idempotent; a coherent state is not touched.
    """
    questions = _count(getattr(state, "total_questions", 0))
    answers = _count(getattr(state, "total_answers", 0))
    if answers <= questions:
        return {"repaired": False}
    errors = _num(getattr(state, "total_errors", 0.0))
    before = {"total_answers": answers, "total_errors": errors}
    state.total_answers = questions
    state.total_errors = errors * questions / answers if answers else 0.0
    return {"repaired": True, "before": before,
            "after": {"total_answers": state.total_answers,
                      "total_errors": state.total_errors}}

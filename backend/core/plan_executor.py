"""PlanExecutor — executes GoalPlanner plans against the REAL knowledge graph.

Each plan step is executed with real KG/reasoning machinery:

  - RECALL   → consolidated knowledge of the step concept (node facts)
  - REASONING→ ReasoningEngine.reason() over the live KG
  - ANSWER   → composite output, only when at least one source step grounded

Honesty contract (same invariant as the whole program):
  - a step reports `executed=False, grounded=False, confidence=0.0` when it
    cannot produce grounded evidence — never a fabricated number;
  - the composite verdict is derived ONLY from actually-grounded steps;
  - unknown/queries with empty KG support converge to `no_ground`, gap list
    carries the non-grounded step goals.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


@dataclass
class StepOutcome:
    step_id: int
    goal: str
    executor: str
    executed: bool = False
    grounded: bool = False
    confidence: float = 0.0
    sources: int = 0
    notes: List[str] = field(default_factory=list)
    output: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "goal": self.goal,
            "executor": self.executor,
            "executed": self.executed,
            "grounded": self.grounded,
            "confidence": round(float(self.confidence), 4),
            "sources": self.sources,
            "notes": list(self.notes),
            "output": (self.output or "")[:300],
        }


@dataclass
class ExecutionResult:
    goal: str
    verdict: str = "no_ground"
    steps: List[StepOutcome] = field(default_factory=list)
    overall_confidence: float = 0.0
    answer: str = ""
    knowledge_gaps: List[str] = field(default_factory=list)
    epistemic_cost: Dict[str, Any] = field(default_factory=dict)
    weak_link: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "verdict": self.verdict,
            "overall_confidence": round(float(self.overall_confidence), 4),
            "answer": (self.answer or "")[:500],
            "knowledge_gaps": list(self.knowledge_gaps),
            "epistemic_cost": dict(self.epistemic_cost),
            "weak_link": self.weak_link,
            "steps": [s.to_dict() for s in self.steps],
        }


_STALE_DAYS = 365.0
_EPI_W = {"ungrounded": 0.35, "depth": 0.10, "weak_conf": 0.25,
          "conflicts": 0.10, "staleness": 0.10, "missing": 0.10}


def _compute_epistemic_cost(steps: List[StepOutcome],
                            kg: Any) -> Dict[str, Any]:
    """Explicit epistemic cost of an execution (the plan's §6 contract).

    cost = w_u*ungrounded + w_d*depth + w_c*(1-weakest_conf) + w_k*conflicts
           + w_s*staleness + w_m*missing, each term clamped to [0,1].
    """
    grounded = [s for s in steps if s.grounded]
    ungrounded = len(steps) - len(grounded)
    # depth = deepest grounded chain position (reasoning steps build on RECALL)
    depth = 0.0
    for i, s in enumerate(steps):
        if s.grounded and s.executor == "REASONING":
            depth = max(depth, (i + 1) / max(1, len(steps)))
    weakest = (min(s.confidence for s in grounded)
               if grounded else 0.0)
    conflicts = 0
    _stale = []
    ages = []
    if kg is not None:
        edges = getattr(kg, "edges", None) or []
        conflicts = sum(1 for e in edges if getattr(e, "obsolete", False)
                        or "contradicts" in (getattr(e, "relation_type", "") or ""))
        import time as _time
        now = _time.time()
        for s in grounded:
            node = None
            find = getattr(kg, "find_node", None)
            if find is not None:
                try:
                    node = find(s.goal)
                except Exception:
                    node = None
            if node is not None:
                updated = float(getattr(node, "updated_at", 0.0) or 0.0)
                if updated:
                    ages.append(now - updated)
    staleness = min(1.0, (sum(ages) / len(ages) / (_STALE_DAYS * 86400))
                    if ages else float(len(steps) == 0))
    missing = sum(1 for s in steps
                  if any("no consolidated" in n or "no grounded source" in n
                         for n in s.notes))
    cost = (_EPI_W["ungrounded"] * min(1.0, ungrounded / max(1, len(steps))) +
            _EPI_W["depth"] * depth +
            _EPI_W["weak_conf"] * (1.0 - weakest) +
            _EPI_W["conflicts"] * min(1.0, conflicts / max(1, len(edges or [1]))) +
            _EPI_W["staleness"] * staleness +
            _EPI_W["missing"] * min(1.0, missing / max(1, len(steps))))
    suggests_refusal = cost >= 0.75 or (ungrounded > 0 and not grounded)
    return {
        "score": round(min(1.0, cost), 4),
        "ungrounded_steps": ungrounded,
        "inference_depth": round(depth, 4),
        "weakest_confidence": round(weakest, 4),
        "conflicts_or_obsolete": conflicts,
        "staleness_ratio": round(staleness, 4),
        "missing_prerequisites": missing,
        "suggests_refusal": bool(suggests_refusal),
        "notes": (
            "no grounded evidence" if ungrounded == len(steps)
            else "chain depends on weakest fact"
            if weakest and weakest < 0.5 else "ok"),
    }


class PlanExecutor:
    def __init__(self, kg: Any, reasoning_engine: Any = None,
                 embed_fn: Optional[callable] = None):
        self._kg = kg
        self._reasoning = reasoning_engine
        self._embed_fn = embed_fn

    # ── step execution ────────────────────────────────────────────

    def _execute_recall(self, outcome: StepOutcome, concept: str) -> StepOutcome:
        node = self._kg.find_node(concept) if hasattr(self._kg, "find_node") else None
        if node is None:
            outcome.notes.append("no consolidated node for concept")
            return outcome
        facts = list(getattr(node, "facts", None) or [])
        if not facts:
            outcome.notes.append("node present but no consolidated facts")
            return outcome
        outcome.executed = True
        outcome.grounded = True
        outcome.sources = len(facts)
        outcome.confidence = float(getattr(node, "confidence", 0.0) or 0.0)
        outcome.output = "; ".join(getattr(f, "content", str(f)) for f in facts[:3])
        return outcome

    def _execute_reasoning(self, outcome: StepOutcome, query: str) -> StepOutcome:
        if self._reasoning is None or not hasattr(self._reasoning, "reason"):
            outcome.notes.append("reasoning engine unavailable")
            return outcome
        trace = None
        try:
            trace = self._reasoning.reason(query, knowledge_graph=self._kg)
        except Exception as exc:  # pragma: no cover - defensive
            outcome.notes.append(f"reasoning raised: {exc}")
            return outcome
        if trace is None:
            return outcome
        status = getattr(trace, "status", "")
        inferences = list(getattr(trace, "inferences", None) or [])
        if status != "completed" or not inferences:
            outcome.notes.append(f"reasoning status={status!r}, no inference grounded")
            return outcome
        outcome.executed = True
        outcome.grounded = True
        outcome.sources = len(inferences)
        outcome.confidence = float(getattr(trace, "confidence", 0.0) or 0.0)
        conclusion = getattr(trace, "conclusion", None)
        outcome.output = conclusion if isinstance(conclusion, str) else (
            str(outcome.goal) if outcome.grounded else "")
        return outcome

    def _execute_answer(self, outcome: StepOutcome, prior: List[StepOutcome]) -> StepOutcome:
        grounded = [s for s in prior if s.grounded]
        if not grounded:
            outcome.notes.append("ANSWER suppressed: no grounded source step")
            return outcome
        outcome.executed = True
        outcome.grounded = True
        outcome.confidence = max(s.confidence for s in grounded)
        outcome.sources = sum(s.sources for s in grounded)
        outcome.output = (
            "Risposta composta da conoscenza consolidata: "
            + " | ".join(s.output[:120] for s in grounded)
        )
        return outcome

    # ── public API ───────────────────────────────────────────────

    def execute(self, plan: Any) -> ExecutionResult:
        step_specs = list(getattr(plan, "steps", None) or [])
        result = ExecutionResult(goal=getattr(plan, "goal", ""))
        if not step_specs:
            result.knowledge_gaps.append(result.goal or "goal not provided")
            return result
        prior: List[StepOutcome] = []
        for spec in step_specs:
            out = StepOutcome(
                step_id=spec.step_id,
                goal=spec.goal or "",
                executor=spec.executor or "",
                confidence=0.0,
            )
            ex = spec.executor
            if ex == "RECALL":
                out = self._execute_recall(out, spec.goal or "")
            elif ex == "REASONING":
                out = self._execute_reasoning(out, spec.goal or "")
            elif ex == "ANSWER":
                out = self._execute_answer(out, prior)
            else:
                out.notes.append(f"executor {ex!r} not executable in this runtime")
            result.steps.append(out)
            prior.append(out)

        grounded = [s for s in result.steps if s.grounded]
        result.verdict = (
            "grounded" if len(grounded) == len(result.steps)
            else "partial" if grounded else "no_ground"
        )
        if grounded:
            result.overall_confidence = sum(s.confidence for s in grounded) / len(grounded)
            result.answer = next((s.output for s in grounded if s.executor == "ANSWER"),
                                 grounded[-1].output)
            weak = min(grounded, key=lambda s: s.confidence)
            result.weak_link = f"{weak.executor}:{weak.goal} conf={weak.confidence:.2f}"
        result.knowledge_gaps = [s.goal for s in result.steps if not s.grounded]
        result.epistemic_cost = _compute_epistemic_cost(result.steps, self._kg)
        return result

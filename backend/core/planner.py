"""Goal/subgoal planner over the real Knowledge Graph.

Real decomposition, honest by construction: every subgoal the planner emits
corresponds to one or more KG elements (nodes / edges) that actually exist at
plan time. When the KG cannot support a decomposition the planner returns a
single-step plan (executor=ANSWER) and records `decomposed: false` — it never
fabricates intermediate goals. No ranking, threshold, or selection formula is
changed here; the planner is an additive producer of a structured plan.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger(__name__)

_EXECUTOR_ORDER = ("RECALL", "REASONING", "WEB_RESEARCH", "ANSWER")
_ALLOWED_EXECUTORS = set(_EXECUTOR_ORDER)

_CONCEPT_HINTS_PATTERN = None  # placeholder for an optional query rewriter


@dataclass
class PlanStep:
    """One subgoal of a plan, always grounded in real KG evidence."""

    goal: str
    executor: str
    grounding: List[str] = field(default_factory=list)
    source_ids: List[str] = field(default_factory=list)
    confidence: float = 0.0
    step_id: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "goal": self.goal,
            "executor": self.executor,
            "grounding": list(self.grounding),
            "source_ids": list(self.source_ids),
            "confidence": round(float(self.confidence), 4),
        }


@dataclass
class PlanResult:
    """A complete plan. Subgoals are never invented beyond KG support."""

    goal: str
    steps: List[PlanStep] = field(default_factory=list)
    decomposed: bool = False
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "decomposed": self.decomposed,
            "explanation": self.explanation,
            "steps": [s.to_dict() for s in self.steps],
        }


class GoalPlanner:
    """Decompose a goal into ordered, KG-grounded subgoals.

    Methods use only real KG data: `find_path`, `get_hierarchy`,
    `get_neighbors`, `search`, and node/edge attributes. Confidence per step
    is derived from actual KG element confidence; when none is available it
    stays 0.0 (documented), never a fabricated constant.
    """

    def __init__(self, kg: Any, embed_fn: Optional[Callable] = None):
        self._kg = kg
        self._embed_fn = embed_fn or (lambda x: None)

    # ── public API ──────────────────────────────────────────────

    def plan(self, goal: str, concepts: Optional[List[str]] = None,
             top_k: int = 6) -> PlanResult:
        """Build a plan for `goal`.

        `concepts` may be externally resolved concepts (a higher layer can
        pass router-resolved concepts in); otherwise concepts are discovered
        from the KG itself, so plans are always data-grounded.
        """
        goal = (goal or "").strip()
        if not goal:
            return PlanResult(goal=goal, explanation="empty goal — no plan")

        concept_ids = self._resolve_concepts(goal, concepts or [], top_k=top_k)

        steps: List[PlanStep] = []
        if len(concept_ids) >= 2:
            steps = self._decompose_via_path(goal, concept_ids)
        if not steps and concept_ids:
            steps = self._decompose_via_hierarchy(goal, concept_ids[0])
        if not steps and concept_ids:
            steps = self._decompose_via_neighbors(goal, concept_ids[0])

        if not steps and concept_ids:
            # No structural decomposition possible, but the concept exists in
            # the KG: a single grounded recall step is honest.
            steps = self._single_grounded(goal, concept_ids[0])

        if not steps:
            # Nothing grounded in the KG → single ANSWER step, explicitly not
            # decomposed. Never invent subgoals.
            return PlanResult(
                goal=goal,
                steps=[PlanStep(goal=goal, executor="ANSWER",
                                grounding=[], confidence=0.0)],
                decomposed=False,
                explanation="no KG grounding — single ANSWER step (not decomposed)",
            )

        for i, s in enumerate(steps):
            s.step_id = i
        return PlanResult(
            goal=goal,
            steps=steps,
            decomposed=len(steps) > 1,
            explanation=self._explain(steps),
        )

    def replan(self, goal: str, prior: PlanResult,
               failed_step_ids: List[int]) -> PlanResult:
        """Replan around failed steps: mark them unsatisfiable and rebuild the
        remaining subgoals with their original grounding preserved."""
        failed = set(failed_step_ids or [])
        kept = [s for s in prior.steps if s.step_id not in failed]
        if len(kept) == len(prior.steps):
            return prior
        if not kept:
            return PlanResult(
                goal=goal,
                steps=[PlanStep(goal=goal, executor="ANSWER",
                                grounding=[], confidence=0.0)],
                decomposed=False,
                explanation="all steps failed — fallback to single ANSWER step",
            )
        return PlanResult(goal=goal, steps=kept,
                          decomposed=len(kept) > 1,
                          explanation=(
                              f"replanned: removed failed steps "
                              f"{sorted(failed)}; kept {len(kept)}"
                          ))

    # ── concept resolution ──────────────────────────────────────

    def _resolve_concepts(self, goal: str, concepts: List[str],
                          top_k: int) -> List[str]:
        """Return KG node ids relevant to `goal`.

        External concepts are mapped first (when the caller has already
        resolved them); otherwise label match on real KG nodes, then a
        semantic search fallback (also KG-grounded). Non-existent labels are
        dropped — never mapped to arbitrary ids.
        """
        ids: List[str] = []
        seen: set = set()
        lookup = self._label_index(lower=True)
        for label in concepts:
            nid = lookup.get((label or "").lower())
            if nid and nid not in seen:
                ids.append(nid)
                seen.add(nid)
        if len(ids) >= 2:
            return ids[:top_k]
        for label in self._candidate_labels(goal, lookup):
            nid = lookup.get(label.lower())
            if nid and nid not in seen:
                ids.append(nid)
                seen.add(nid)
        if not ids:
            query_vec = self._embed_fn(goal)
            if query_vec is not None:
                results = self._kg.search(query_vec, top_k=top_k) if hasattr(
                    self._kg, "search") else []
                for node in results:
                    nid = getattr(node, "node_id", None)
                    if nid and nid not in seen:
                        ids.append(nid)
                        seen.add(nid)
        return ids[:top_k]

    def _label_index(self, lower: bool = False) -> Dict[str, str]:
        """Map real node labels → ids (only nodes that exist)."""
        idx: Dict[str, str] = {}
        nodes = getattr(self._kg, "nodes", {}) or {}
        for nid, node in nodes.items():
            label = getattr(node, "label", None)
            if label:
                idx[label.lower() if lower else label] = nid
        return idx

    def _candidate_labels(self, goal: str,
                          lookup: Optional[Dict[str, str]] = None) -> List[str]:
        lookup = lookup or self._label_index(lower=True)
        tokens = [t.strip(".,;:!?()[]") for t in goal.split()]
        tokens = [t for t in tokens if t]
        out: List[str] = []
        used = set()
        # longest n-grams first → most specific real labels win
        for n in (min(len(tokens), 4), min(len(tokens), 3), 2, 1):
            if n <= 0:
                break
            for i in range(len(tokens) - n + 1):
                gram = " ".join(tokens[i:i + n]).lower()
                if gram in lookup and i not in used and not (
                        any(i in range(u, u + n) for u in used)):
                    out.append(gram)
                    used.update(range(i, i + n))
        return out

    # ── decomposition strategies ────────────────────────────────

    def _decompose_via_path(self, goal: str, ids: List[str]) -> List[PlanStep]:
        """Two+ concepts: use the real shortest path between the pair with the
        richest chain as ordered subgoals."""
        best: List[Any] = []
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                path = self._kg.find_path(ids[i], ids[j], max_depth=5)
                if len(path) > len(best):
                    best = path
        if not best:
            return []
        steps: List[PlanStep] = []
        seen_goals: set = set()
        for edge in best:
            src = getattr(edge, "source_id", None)
            tgt = getattr(edge, "target_id", None)
            _rel = getattr(edge, "relation_type", None)
            for nid, hop_label in ((src, "SOURCE"), (tgt, "TARGET")):
                if not nid or nid in seen_goals:
                    continue
                seen_goals.add(nid)
                label = self._node_label(nid)
                conf = self._node_confidence(nid)
                steps.append(PlanStep(
                    goal=label,
                    executor="RECALL",
                    grounding=[label],
                    source_ids=[nid],
                    confidence=conf,
                ))
        return steps

    def _decompose_via_hierarchy(self, goal: str, root_id: str) -> List[PlanStep]:
        """Single concept with an actual hierarchy: children subgoals first,
        then the root — real parent/child structure, ordered bottom-up."""
        h = self._kg.get_hierarchy(root_id) if hasattr(self._kg,
                                                      "get_hierarchy") else {}
        children = (h.get("children") or []) if isinstance(h, dict) else []
        if not children:
            return []
        steps: List[PlanStep] = []
        seen: set = set()

        def _flatten(tree, out):
            node = tree.get("node") or {}
            cid = node.get("id")
            if cid and cid not in seen:
                seen.add(cid)
                out.append(cid)
            for sub in tree.get("children") or []:
                _flatten(sub, out)

        ordered = []
        _flatten({"children": children}, ordered)
        for cid in ordered:
            label = self._node_label(cid)
            conf = self._node_confidence(cid)
            steps.append(PlanStep(goal=label, executor="RECALL",
                                  grounding=[label], source_ids=[cid],
                                  confidence=conf))
        root_label = self._node_label(root_id)
        steps.append(PlanStep(goal=root_label, executor="REASONING",
                              grounding=[root_label], source_ids=[root_id],
                              confidence=self._node_confidence(root_id)))
        return steps

    def _decompose_via_neighbors(self, goal: str, root_id: str) -> List[PlanStep]:
        """Single concept with a rich real neighborhood: neighbors as subgoals,
        root last. Grounded only in existing edges."""
        neighbors = self._kg.get_neighbors(root_id, max_depth=1) if hasattr(
            self._kg, "get_neighbors") else {}
        if not neighbors:
            return []
        # get_neighbors returns {neighbor_id: {node, edge, depth}}
        steps: List[PlanStep] = []
        seen: set = set()
        for nid in neighbors:
            if not nid or nid in seen:
                continue
            seen.add(nid)
            label = self._node_label(nid)
            steps.append(PlanStep(goal=label, executor="RECALL",
                                  grounding=[label], source_ids=[nid],
                                  confidence=self._node_confidence(nid)))
        root_label = self._node_label(root_id)
        steps.append(PlanStep(goal=root_label, executor="REASONING",
                              grounding=[root_label], source_ids=[root_id],
                              confidence=self._node_confidence(root_id)))
        return steps

    def _single_grounded(self, goal: str, root_id: str) -> List[PlanStep]:
        label = self._node_label(root_id)
        return [PlanStep(goal=label, executor="RECALL",
                         grounding=[label], source_ids=[root_id],
                         confidence=self._node_confidence(root_id))]

    # ── helpers ─────────────────────────────────────────────────

    def _node_label(self, nid: str) -> str:
        node = self._kg.nodes.get(nid)
        if node is None:
            return nid
        return getattr(node, "label", None) or nid

    def _node_confidence(self, nid: str) -> float:
        node = self._kg.nodes.get(nid)
        if node is None:
            return 0.0
        raw = getattr(node, "confidence", None)
        if raw is None:
            raw = getattr(node, "base_confidence", None)
        return max(0.0, min(1.0, float(raw or 0.0)))

    def _explain(self, steps: List[PlanStep]) -> str:
        if len(steps) <= 1:
            return "single grounded step — not decomposed"
        execs = [s.executor for s in steps]
        return (f"decomposed into {len(steps)} subgoals "
                f"ordered {execs}")

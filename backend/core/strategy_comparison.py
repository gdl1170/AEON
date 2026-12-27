"""Strategy comparison model and store.

Compares outcomes of two reasoning strategies for the same query.
Produces comparative evidence without modifying policy.
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon")

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()


class StrategyOutcome:
    """Outcome of a single strategy execution."""

    __slots__ = (
        "event_id",
        "strategy",
        "reasoning_path",
        "outcome",
        "confidence_before",
        "confidence_after",
        "error_before",
        "error_after",
        "doubt_before",
        "doubt_after",
        "quality",
        "premises",
        "supporting_evidence",
        "knowledge_gaps",
        "source_ids",
        "structured_output",
        "created_at",
        "strategy_confidence",
        "entity_match_certainty",
        "relation_match_certainty",
        "evidence_units",
    )

    def __init__(
        self,
        event_id: str,
        strategy: str,
        reasoning_path: List[str],
        outcome: Any,
        confidence_before: float,
        confidence_after: float,
        error_before: float,
        error_after: float,
        doubt_before: float,
        doubt_after: float,
        quality: float,
        created_at: Optional[float] = None,
        premises: Optional[List[str]] = None,
        supporting_evidence: Optional[List[str]] = None,
        knowledge_gaps: Optional[List[str]] = None,
        source_ids: Optional[List[str]] = None,
        structured_output: Optional[Dict[str, Any]] = None,
        strategy_confidence: Optional[float] = None,
        entity_match_certainty: Optional[float] = None,
        relation_match_certainty: Optional[float] = None,
        evidence_units: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.event_id = event_id
        self.strategy = strategy
        self.reasoning_path = list(reasoning_path)
        self.outcome = outcome
        self.confidence_before = confidence_before
        self.confidence_after = confidence_after
        self.error_before = error_before
        self.error_after = error_after
        self.doubt_before = doubt_before
        self.doubt_after = doubt_after
        self.quality = quality
        # FASE 36: lossless propagation of already-produced runtime evidence
        # (no reinterpretation, no new scoring). None when not available.
        self.premises = list(premises) if premises else None
        self.supporting_evidence = list(supporting_evidence) if supporting_evidence else None
        self.knowledge_gaps = list(knowledge_gaps) if knowledge_gaps else None
        self.source_ids = list(source_ids) if source_ids else None
        self.structured_output = dict(structured_output) if structured_output else None
        self.created_at = created_at or time.time()
        # FASE 41 (data-producing, additive): real producer confidence + shared
        # M3 certainty + per-unit evidence. None when not available. Never used
        # by ranking/verdict formulas (which keep using confidence_* / quality).
        self.strategy_confidence = strategy_confidence
        self.entity_match_certainty = entity_match_certainty
        self.relation_match_certainty = relation_match_certainty
        self.evidence_units = [dict(u) for u in (evidence_units or [])] if evidence_units else None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "strategy": self.strategy,
            "reasoning_path": self.reasoning_path,
            "outcome": str(self.outcome) if self.outcome is not None else None,
            "confidence_before": self.confidence_before,
            "confidence_after": self.confidence_after,
            "error_before": self.error_before,
            "error_after": self.error_after,
            "doubt_before": self.doubt_before,
            "doubt_after": self.doubt_after,
            "quality": self.quality,
            "premises": self.premises,
            "supporting_evidence": self.supporting_evidence,
            "knowledge_gaps": self.knowledge_gaps,
            "source_ids": self.source_ids,
            "structured_output": self.structured_output,
            "created_at": self.created_at,
            "strategy_confidence": self.strategy_confidence,
            "entity_match_certainty": self.entity_match_certainty,
            "relation_match_certainty": self.relation_match_certainty,
            "evidence_units": self.evidence_units,
        }


class StrategyComparison:
    """Comparison between two strategy outcomes for the same query."""

    __slots__ = (
        "comparison_id",
        "query_id",
        "query",
        "context",
        "primary",
        "alternative",
        "deltas",
        "verdict",
        "evidence_quality",
        "reason",
        "evidence_assessment",
        "created_at",
    )

    def __init__(
        self,
        query_id: str,
        primary: StrategyOutcome,
        alternative: StrategyOutcome,
        reason: str = "",
        query: Optional[str] = None,
        context: Optional[str] = None,
    ) -> None:
        self.comparison_id = str(uuid.uuid4())[:16]
        self.query_id = query_id
        self.query = query
        # policy-learning context (the plan domain / concept key, NOT the
        # per-query id): this is the same key ReasoningPolicyStore.preferred_order
        # reads, so comparison evidence can actually reorder the strategy plan.
        # Falls back to query_id for legacy records created without a context.
        self.context = (context or "").strip()[:80] or None
        self.primary = primary
        self.alternative = alternative
        self.reason = reason
        self.created_at = time.time()

        self.deltas = {
            "quality_delta": round(primary.quality - alternative.quality, 6),
            "confidence_delta": round(
                primary.confidence_after - alternative.confidence_after, 6
            ),
            "error_delta": round(primary.error_after - alternative.error_after, 6),
            "doubt_delta": round(primary.doubt_after - alternative.doubt_after, 6),
        }

        # FASE 41: deterministic evidence-backed assessment (explanatory only —
        # the ranking/verdict authority stays with _compute_verdict + policy).
        from core.outcome_evidence_evaluator import compare as _evidence_compare
        self.evidence_assessment = _evidence_compare(primary, alternative)

        self.verdict = self._compute_verdict()
        self.evidence_quality = self._compute_evidence_quality()

    def _compute_verdict(self) -> str:
        """Deterministic evidence-backed verdict (Evolution Task A).

        The verdict authority is the evidence-backed assessment: a strategy wins
        when its real runtime evidence (entity/relation certainty on the shared
        M3 scale, supporting-evidence strands, producer confidence) is stronger
        than the alternative's — NOT when its answer is merely longer.

        The historical verbosity-weighted score is kept ONLY as a diagnostic
        (``_legacy_verbosity_score``) and never drives the verdict, so the
        comparison now reads "who produced better-backed evidence", not "who
        wrote more text". The verdict feeds the policy bridge and preference
        exactly as before: S0_better / S1_better / inconclusive.
        """
        winner = self.evidence_assessment.get("winner", "inconclusive")
        if winner == "primary":
            return "S0_better"
        if winner == "alternative":
            return "S1_better"
        return "inconclusive"

    @property
    def _legacy_verbosity_score(self) -> float:
        score = (
            0.4 * self.deltas["quality_delta"]
            + 0.3 * self.deltas["confidence_delta"]
            - 0.2 * self.deltas["error_delta"]
            - 0.1 * self.deltas["doubt_delta"]
        )
        return score

    def _compute_evidence_quality(self) -> float:
        """Simple heuristic: higher when both outcomes have non-trivial deltas."""
        abs_deltas = sum(abs(v) for v in self.deltas.values())
        return min(1.0, abs_deltas * 2.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "comparison_id": self.comparison_id,
            "query_id": self.query_id,
            "query": self.query,
            "context": self.context,
            "reason": self.reason,
            "schema_version": 2,
            "primary": self.primary.to_dict(),
            "alternative": self.alternative.to_dict(),
            "deltas": self.deltas,
            "verdict": self.verdict,
            "evidence_quality": self.evidence_quality,
            "evidence_assessment": self.evidence_assessment,
            "legacy_verbosity_score": round(self._legacy_verbosity_score, 6),
            "created_at": self.created_at,
        }


class StrategyComparisonStore:
    """Stores strategy comparisons with persistence.

    Guarantees uniqueness by (query_id, primary_event_id, alternative_event_id).
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        file_name: str = "strategy_comparisons.json",
        max_comparisons: int = 500,
    ) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self._max = max_comparisons
        self._comparisons: List[Dict[str, Any]] = []
        self._keys: set = set()
        self._policy_store: Any = None
        self._calibration: Any = None
        self._plan_source: Any = None
        self._mailbox: List[str] = []  # calibration-feeding queue (S7)
        self._load()

    def set_policy_store(self, store: Any = None) -> None:
        """Wire the ReasoningPolicyStore for the comparison → policy bridge."""
        self._policy_store = store
        if store is not None:
            self._backfill_legacy_seen(store)

    def attach_calibration(self, registry: Any = None,
                           plan_source: Any = None) -> None:
        """Wire the calibration loop (S7).

        ``registry`` is a CalibrationRegistry that stores (confidence, correct)
        pairs; ``plan_source`` is a callable(context) -> list[str] returning the
        strategy order the runtime ACTUALLY chose (observation). When a decisive
        comparison arrives, the verdict predicts the winner and the observed
        plan decides whether the prediction held.
        """
        self._calibration = registry
        self._plan_source = plan_source

    def _feed_calibration(self, comparison: StrategyComparison) -> None:
        """Record (winner_confidence, winner_correct) when a decisive verdict
        can be cross-checked against the runtime's chosen plan."""
        cal = self._calibration
        if cal is None:
            return
        try:
            if not (hasattr(cal, "record") or hasattr(cal, "pairs")):
                return
            if comparison.verdict not in ("S0_better", "S1_better"):
                return
            winner = (comparison.primary if comparison.verdict == "S0_better"
                      else comparison.alternative)
            plan = None
            if self._plan_source is not None:
                ctxt = comparison.context or "general"
                try:
                    order = self._plan_source(ctxt)
                    plan = list(order or [])[:4]
                except Exception:
                    plan = None
            if plan is None:
                return  # no observed plan: prediction cannot be graded
            observed_first = plan[0] if plan else ""
            correct = bool(observed_first == winner.strategy)
            cal.record(
                confidence=float(getattr(winner, "confidence_after", 0.0) or 0.0),
                correct=correct,
                context=comparison.context or "",
                strategy=winner.strategy,
            )
        except Exception:
            log.debug("comparison store: calibration feed failed", exc_info=True)

    def _backfill_legacy_seen(self, store: Any = None) -> None:
        """G-8: mark legacy comparisons as already seen by the policy store.

        Records without a policy-learning context (created before the bridge
        existed) must never be re-forwarded as new preference evidence. We
        backfill their comparison_ids into the policy store's ``_comparison_seen``
        so the bridge treats them as consumed, while FASE-41-schema records
        (which carry a context) still flow through.
        """
        if store is None or (hasattr(store, "_comparison_seen") and not isinstance(store._comparison_seen, set)):
            return
        changed = False
        try:
            for c in self._comparisons:
                if c.get("context") or c.get("schema_version") not in (None, 1):
                    continue
                cid = c.get("comparison_id")
                if cid:
                    if not hasattr(store, "_comparison_seen") or not hasattr(store, "save"):
                        continue
                    if cid not in store._comparison_seen:
                        store._comparison_seen.add(cid)
                        changed = True
            if changed and hasattr(store, "save"):
                store.save()
        except Exception:
            log.debug("comparison store: legacy seen backfill failed", exc_info=True)

    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._comparisons = list(data.get("comparisons") or [])
                for c in self._comparisons:
                    # G-6: tag pre-bridge records (no policy-learning context and
                    # no explicit schema version) as schema_version:1 so audits
                    # can distinguish them from FASE-41-schema records.
                    if "schema_version" not in c:
                        c["schema_version"] = 1 if not c.get("context") else 2
                    key = (
                        c.get("query_id", ""),
                        c.get("primary", {}).get("event_id", ""),
                        c.get("alternative", {}).get("event_id", ""),
                    )
                    self._keys.add(key)
        except Exception:
            log.debug("strategy_comparison_store: load failed", exc_info=True)

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set (see
        ``CognitiveAdaptationStore._mark_dirty`` for rationale)."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("strategy_comparison_store")
        except Exception:
            log.debug("strategy_comparison_store: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                "comparisons": self._comparisons[-self._max:],
            }, ensure_ascii=False, default=str, indent=None, artifact="strategy_comparisons.json")
        except Exception:
            log.debug("strategy_comparison_store: save failed", exc_info=True)

    def _bridge_to_policy(self, comparison: StrategyComparison) -> None:
        """Send comparison verdict to ReasoningPolicyStore as evidence."""
        if self._policy_store is None:
            return
        if not hasattr(self._policy_store, "record_comparison_outcome"):
            return
        try:
            # policy-learning context = the comparison's plan domain (same key
            # as ReasoningPolicyStore.preferred_order → the reorder link). For
            # legacy records without a context, fall back to query_id.
            domain = comparison.context or str(comparison.query_id or "general")
            context = domain[:80] if domain else "general"
            # Evidence-backed magnitudes (Evolution Task A): when the verdict is
            # a real evidence decision, the learned preference must reflect the
            # deterministic evidence assessment, NOT the verbosity proxy stored
            # in outcome.quality. For inconclusive/legacy assessments the
            # historical quality value is kept untouched.
            ea = getattr(comparison, "evidence_assessment", None) or {}
            if ea.get("evidence_backed_winner") in ("primary", "alternative"):
                primary_quality = (
                    ea.get("primary_assessment", {}).get("score")
                    if ea.get("primary_assessment", {}).get("score") is not None
                    else comparison.primary.quality)
                alternative_quality = (
                    ea.get("alternative_assessment", {}).get("score")
                    if ea.get("alternative_assessment", {}).get("score") is not None
                    else comparison.alternative.quality)
            else:
                primary_quality = comparison.primary.quality
                alternative_quality = comparison.alternative.quality
            self._policy_store.record_comparison_outcome(
                comparison_id=comparison.comparison_id,
                context=context,
                primary_strategy=comparison.primary.strategy,
                primary_quality=primary_quality,
                alternative_strategy=comparison.alternative.strategy,
                alternative_quality=alternative_quality,
                verdict=comparison.verdict,
                query_id=comparison.query_id,
                primary_event_id=comparison.primary.event_id,
                alternative_event_id=comparison.alternative.event_id,
            )
        except Exception:
            log.debug("comparison bridge: policy recording failed", exc_info=True)

    def add(self, comparison: StrategyComparison) -> bool:
        """Add comparison if not duplicate. Returns True if added."""
        key = (
            comparison.query_id,
            comparison.primary.event_id,
            comparison.alternative.event_id,
        )
        if key in self._keys:
            return False
        self._keys.add(key)
        self._comparisons.append(comparison.to_dict())
        self._comparisons = self._comparisons[-self._max:]
        self.save()
        self._bridge_to_policy(comparison)
        self._feed_calibration(comparison)
        return True

    def record(self, comparison: StrategyComparison) -> Dict[str, Any]:
        """Record a comparison. Deduplicates by (query_id, S0, S1)."""
        data = comparison.to_dict()
        for existing in self._comparisons:
            if (existing.get("query_id") == comparison.query_id
                    and existing.get("primary", {}).get("strategy") == comparison.primary.strategy
                    and existing.get("alternative", {}).get("strategy") == comparison.alternative.strategy):
                return existing
        self._comparisons.append(data)
        self._comparisons = self._comparisons[-self._max:]
        self.save()
        self._bridge_to_policy(comparison)
        self._feed_calibration(comparison)
        return data

    def get_for_query(self, query_id: str) -> List[Dict[str, Any]]:
        return [c for c in self._comparisons if c.get("query_id") == query_id]

    def get_all(self) -> List[Dict[str, Any]]:
        return [c for c in self._comparisons]

    def to_dict(self) -> Dict[str, Any]:
        return {"comparisons": self._comparisons[-self._max:]}

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._comparisons = list(data.get("comparisons") or [])
        self._keys = set()
        for c in self._comparisons:
            if "schema_version" not in c:
                c["schema_version"] = 1 if not c.get("context") else 2
            key = (
                c.get("query_id", ""),
                c.get("primary", {}).get("event_id", ""),
                c.get("alternative", {}).get("event_id", ""),
            )
            self._keys.add(key)

    def merge_runtime_state(self, runtime: Optional[Dict[str, Any]]) -> None:
        """Merge runtime (sidecar) comparisons a canonical restore would drop.

        Boot flow: same as ``ReasoningPolicyStore.merge_runtime_state`` — the
        sidecar may hold comparisons produced after the last canonical persist.
        The canonical snapshot stays the authority; only comparisons absent
        from it (by the dedup key) are kept, so the reorder evidence produced
        by a real runtime comparison survives an unclean restart.
        """
        if not runtime:
            return
        for c in (runtime.get("comparisons") or []):
            if "schema_version" not in c:
                c["schema_version"] = 1 if not c.get("context") else 2
            key = (
                c.get("query_id", ""),
                c.get("primary", {}).get("event_id", ""),
                c.get("alternative", {}).get("event_id", ""),
            )
            if key in self._keys:
                continue
            self._comparisons.append(c)
            self._keys.add(key)
        self._comparisons = self._comparisons[-self._max:]
        self.save()

    def clear(self) -> None:
        self._comparisons.clear()
        self._keys.clear()
        self.save()

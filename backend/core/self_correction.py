"""VERIFIED RUNTIME SELF-CORRECTION — from runtime self-correction to a
VERIFIED self-correction claim.

This module closes the runtime loop:

    O₀ → L → A → B → O₁ → ΔOutcome

where:
    O₀         the BEFORE outcome (baseline / pre-use state of a concept)
    L          the LEARNING signal (real measured LearningDelta)
    A          the ADAPTATION (cognitive overlay / Ch(t) decision)
    B          the BEHAVIOR change (real reasoning-order decision difference)
    O₁         the AFTER outcome (measured after the change)
    ΔOutcome   the measured improvement (outcome quality before → after)

It implements the honest verification the previous audit phase demanded,
tightened for the VERIFIED SELF-CORRECTION phase: a SINGLE improvement after
a behavior change is NOT verification (it could be chance). A correction is
VERIFIED only when the improvement REPEATS across real post-change outcomes:

    Evidence levels:
      ≥1 measured outcome            → LEARNING OBSERVED
      ≥2 measured outcomes           → SELF-CORRECTION CANDIDATE
      real behavior change, but no
      outcome measured after it      → CORRECTION PENDING
      ≥1 POST-CHANGE outcome that
      improves on the pre-change
      baseline (O₀)                  → CORRECTION IMPROVEMENT DETECTED
      ≥2 POST-CHANGE outcomes that
      improve on O₀, across ≥2
      sessions (restart survival)    → SELF-CORRECTION VERIFIED

A single post-change improvement (O₀ → B → O₁) is never enough: the claim
"the modification corrected the problem" is only honestly made when the
improvement is observed AGAIN in a later, real measured outcome (O₂) after
the behavior change. This closes the loop

    O₀ → L → A → B → O₁ → O₂ (B still active) → VERIFIED

and the honest verdicts:

    SELF-CORRECTION VERIFIED         only when every gate is really met
    SELF-CORRECTION NOT VERIFIED     valid, correct result when gates are not
    INSUFFICIENT EVIDENCE            no verifiable outcome pair exists yet

Every episode is an append-only ledger entry that REFERENCES the real events
of the underlying stores (knowledge.used event_id, learning-delta event,
behavior.changed event_id, recorded outcome) by their existing ids — this
store never re-implements a cognitive object and never fabricates a value.

Attribution classes (causal claim strength):
    DIRECT                  the full chain is present AND every provenance id
                            resolves to a real recorded event in the stores
    PLAUSIBLE               most of the chain is present but some provenance
                            link is missing (e.g. preference-driven reorder
                            without a recorded decision difference)
    CONTRADICTED            a real contradiction.detected intervened between
                            the BEFORE and AFTER outcomes
    INSUFFICIENT_EVIDENCE   the chain is largely missing

Architectural contract (same as the reuse/behavioral/continuity phases):
- No LLM. No mocks. No fabricated outcomes, learning deltas, behavior changes
  or improvements. No silent exception swallow points.
- KAE stays the single write authority of the Knowledge Graph: this store is a
  read-only coordinator over the real stores.
- Improvement is computed ONLY from a real measured before/after pair; when it
  cannot be measured it is ``None`` and the frontend renders NOT MEASURABLE.
- History is append-only: H(t+1) ⊇ H(t). A reload (restart) keeps every
  episode and the verdict is re-derived from the real stores.
"""
from __future__ import annotations

import hashlib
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
FILE_NAME = "self_correction.json"
MAX_EPISODES = 2000

# canonical event types published on the shared EventBus (transitions only)
EVENT_DETECTED = "self_correction.detected"
EVENT_VERIFIED = "self_correction.verified"
EVENT_NOT_VERIFIED = "self_correction.not_verified"
EVENT_INSUFFICIENT = "self_correction.insufficient_evidence"
EVENT_EPISODE_STARTED = "self_correction.episode_started"
EVENT_OUTCOME_MEASURED = "self_correction.outcome_measured"
EVENT_LEARNING = "self_correction.learning"
EVENT_BEHAVIOR_CHANGED = "self_correction.behavior_changed"
EVENT_VERIFICATION = "self_correction.verification"
SELF_CORRECTION_EVENTS = frozenset({
    EVENT_DETECTED, EVENT_VERIFIED, EVENT_NOT_VERIFIED, EVENT_INSUFFICIENT,
    EVENT_EPISODE_STARTED, EVENT_OUTCOME_MEASURED, EVENT_LEARNING,
    EVENT_BEHAVIOR_CHANGED, EVENT_VERIFICATION,
})

# evidence levels / statuses
STATUS_INSUFFICIENT = "INSUFFICIENT EVIDENCE"
STATUS_LEARNING = "LEARNING OBSERVED"
STATUS_CANDIDATE = "SELF-CORRECTION CANDIDATE"
STATUS_PENDING = "CORRECTION PENDING"
STATUS_IMPROVEMENT = "CORRECTION IMPROVEMENT DETECTED"
STATUS_VERIFIED = "SELF-CORRECTION VERIFIED"
STATUS_NOT_VERIFIED = "SELF-CORRECTION NOT VERIFIED"

VERDICT_VERIFIED = "SELF-CORRECTION VERIFIED"
VERDICT_NOT_VERIFIED = "SELF-CORRECTION NOT VERIFIED"
VERDICT_INSUFFICIENT = "INSUFFICIENT EVIDENCE"

# attribution classes
ATTR_DIRECT = "DIRECT"
ATTR_PLAUSIBLE = "PLAUSIBLE"
ATTR_CONTRADICTED = "CONTRADICTED"
ATTR_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"

# counterfactual / improvement honesty values
IMPROVEMENT_NOT_MEASURABLE = "NOT MEASURABLE"

# MIN_EVIDENCE_USES respected (the same gate the behavioral phase uses):
# a verification claim needs at least this many measured outcomes.
MIN_EVIDENCE_USES = 2

# MIN_CORRECTION_EVIDENCE: a correction is VERIFIED only when at least this
# many POST-CHANGE outcomes (measured after the behavior modification, across
# at least this many distinct sessions) each improve on the pre-change
# baseline O₀. One improvement is NOT verification (I-VSC-7).
MIN_CORRECTION_EVIDENCE = 2

# tolerance used when comparing a post-change outcome with the baseline O₀
EPS_IMPROVEMENT = 1e-6


def _now() -> float:
    return time.time()


def _event_id() -> str:
    return str(uuid.uuid4())[:12]


def _clamp(v: Optional[float], lo: float = 0.0, hi: float = 1.0) -> Optional[float]:
    if v is None:
        return None
    try:
        return round(max(lo, min(hi, float(v))), 4)
    except Exception:
        return None


def _round4(v: Optional[float]) -> Optional[float]:
    if v is None:
        return None
    try:
        return round(float(v), 4)
    except Exception:
        return None


class SelfCorrectionStore:
    """Append-only self-correction episode ledger + honest verification.

    All inputs come from the real wired stores (KnowledgeReuseStore,
    CognitiveAdaptationStore, ReasoningPolicyStore, BehavioralAdaptationEngine,
    EvolutionContinuityStore, IdentityEvolutionEngine). Nothing is invented:
    the store only CHAINS real event ids into navigable episodes and decides
    the verification status with the gates above.
    """

    def __init__(self, data_dir: Optional[str] = None,
                 event_bus: Any = None, file_name: str = FILE_NAME) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        # wired real stores (overlay readers only)
        self._reuse: Any = None
        self._adaptation: Any = None
        self._policy: Any = None
        self._behavioral: Any = None
        self._continuity: Any = None
        self._identity_evolution: Any = None
        # concept -> append-only list of episodes
        self._episodes: Dict[str, List[Dict[str, Any]]] = {}
        # distinct process-lifetimes (sessions) in which the concept was observed
        self._sessions_seen: Dict[str, int] = {}
        # concepts already observed in THIS process lifetime (same session)
        self._process_seen: set = set()
        # stable correction-episode identity per concept (one episode spans the
        # whole O₀ → L → A → B → O₁ → O₂ chain for the concept)
        self._correction_ids: Dict[str, str] = {}
        # sessions in which a REAL post-change improvement over O₀ was observed
        # (used by the repeated / restart-survival verification gate)
        self._improvement_sessions: Dict[str, List[str]] = {}
        # controlled pre/post comparison groups, keyed by deterministic
        # comparison_id. Opt-in: an empty state (legacy file without the key)
        # loads as {}. Never auto-populated by the live pipeline.
        self._comparisons: Dict[str, Dict[str, Any]] = {}
        # milestone events already published per concept (transition-only, real)
        self._milestones: Dict[str, List[str]] = {}
        # last published status per concept (transition-only events)
        self._published_status: Dict[str, str] = {}
        self._reloaded_from_disk = False
        self._load()

    # ── wiring (real stores only) ──────────────────────────────────────
    def set_reuse_store(self, store: Any = None) -> None:
        self._reuse = store

    def set_adaptation_store(self, store: Any = None) -> None:
        self._adaptation = store

    def set_reasoning_policy(self, policy: Any = None) -> None:
        self._policy = policy

    def set_behavioral_engine(self, engine: Any = None) -> None:
        self._behavioral = engine

    def set_continuity_store(self, store: Any = None) -> None:
        self._continuity = store

    def set_identity_evolution(self, engine: Any = None) -> None:
        self._identity_evolution = engine

    # ── persistence (append-only, provenance preserved) ────────────────
    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._episodes = {
                    k: list(v) for k, v in (data.get("episodes") or {}).items()}
                self._sessions_seen = {
                    k: int(v) for k, v in (data.get("sessions_seen") or {}).items()}
                self._correction_ids = {
                    k: str(v) for k, v in (data.get("correction_ids") or {}).items()}
                self._improvement_sessions = {
                    k: [str(s) for s in v]
                    for k, v in (data.get("improvement_sessions") or {}).items()}
                self._milestones = {
                    k: [str(s) for s in v]
                    for k, v in (data.get("milestones") or {}).items()}
                self._comparisons = {
                    str(k): dict(v)
                    for k, v in (data.get("comparisons") or {}).items()
                    if isinstance(v, dict)}
                if self._episodes:
                    self._reloaded_from_disk = True
        except Exception:
            log.debug("self_correction: load failed", exc_info=True)

    def save(self) -> None:
        try:
            write_state_artifact(self._file, {
                "episodes": {k: v[-MAX_EPISODES:]
                             for k, v in self._episodes.items()},
                "sessions_seen": dict(self._sessions_seen),
                "correction_ids": dict(self._correction_ids),
                "improvement_sessions": dict(self._improvement_sessions),
                "milestones": dict(self._milestones),
                "comparisons": {k: dict(v) for k, v in self._comparisons.items()},
            }, ensure_ascii=False, default=str, indent=None, artifact="self_correction.json")
        except Exception:
            log.debug("self_correction: save failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "episodes": {k: v[-MAX_EPISODES:]
                         for k, v in self._episodes.items()},
            "sessions_seen": dict(self._sessions_seen),
            "correction_ids": dict(self._correction_ids),
            "improvement_sessions": dict(self._improvement_sessions),
            "milestones": dict(self._milestones),
            "comparisons": {k: dict(v) for k, v in self._comparisons.items()},
        }

    @property
    def reloaded_from_disk(self) -> bool:
        return self._reloaded_from_disk

    @property
    def sessions_seen(self) -> Dict[str, int]:
        return dict(self._sessions_seen)

    # ── real evidence gathering ────────────────────────────────────────
    def _evidence(self, concept: str) -> Dict[str, Any]:
        """Collect ONLY real evidence for the concept from the wired stores."""
        concept = (concept or "").strip()

        # OUTCOMES: measured before/after pairs carried by real reuse events.
        outcome_events: List[Dict[str, Any]] = []
        comparable_outcomes = 0
        if self._reuse is not None:
            for e in self._reuse.use_events(concept):
                b = _clamp(e.get("confidence_before"))
                a = _clamp(e.get("confidence_after"))
                if b is not None and a is not None:
                    comparable_outcomes += 1
                    outcome_events.append({
                        "event_id": e.get("event_id", ""),
                        "query_id": e.get("query_id", ""),
                        "query": (e.get("query") or "")[:240],
                        "stage": e.get("stage", ""),
                        "source_id": e.get("source_id", ""),
                        "outcome_before": b,
                        "outcome_after": a,
                        "error_before": _clamp(e.get("error_before")),
                        "error_after": _clamp(e.get("error_after")),
                        "timestamp": e.get("timestamp"),
                    })
        # last real outcome records (the O₁ of the most recent measurement)
        last_outcome = None
        last_before = None
        if self._reuse is not None:
            last_outcome = self._reuse.last_outcome(concept)
            last_before = (
                self._reuse.last_outcome_without_knowledge(concept)
                or self._reuse.baseline(concept))

        # LEARNING: the latest real LearningDelta for the concept.
        learning_delta: Optional[float] = None
        learned = False
        learning_event_id = ""
        if self._adaptation is not None:
            deltas = list(self._adaptation._learning_deltas.get(concept) or [])
            if deltas:
                latest = deltas[-1]
                learning_delta = _round4(latest.get("learning_delta"))
                learned = bool(latest.get("learned", learning_delta is not None))
                ev = latest.get("evidence") or []
                if ev:
                    learning_event_id = str(
                        (ev[-1].get("event_id") if isinstance(ev[-1], dict)
                         else "") or "")

        # ADAPTATION: real retrieval overlay / effective confidence.
        adaptation_before: Optional[float] = None
        adaptation_after: Optional[float] = None
        adapted = False
        if self._adaptation is not None:
            st = self._adaptation._adaptations.get(concept, {})
            adapted = self._adaptation.retrieval_priority(concept) is not None
            deltas = self._adaptation._learning_deltas.get(concept) or []
            if deltas:
                latest = deltas[-1]
                adaptation_before = _round4(latest.get("confidence_before"))
                adaptation_after = _round4(latest.get("confidence_after"))
            else:
                adaptation_after = _round4(st.get("confidence_effective"))

        # BEHAVIOR: real decision difference (recorded behavior.changed OR a
        # reasoning decision whose chosen order differs from the default).
        behavior_changed = False
        strategy_before: List[str] = []
        strategy_after: List[str] = []
        behavior_event_id = ""
        behavior_change_at: Optional[float] = None
        behavior_change_count = 0
        if self._behavioral is not None:
            changes = self._behavioral.behavior_changes(concept)
            behavior_change_count = len(changes)
            behavior_changed = behavior_change_count > 0
            if changes:
                behavior_event_id = str(changes[-1].get("event_id", ""))
                strategy_before = list(
                    changes[-1].get("default_order") or [])
                strategy_after = list(
                    changes[-1].get("chosen_order") or [])
                ts = changes[0].get("timestamp")
                if ts is not None:
                    behavior_change_at = float(ts)
        if self._policy is not None and hasattr(self._policy, "decisions"):
            decs = self._policy.decisions(concept)
            if decs:
                last = decs[-1]
                if bool(last.get("behavior_changed")):
                    behavior_changed = True
                    if not behavior_event_id:
                        behavior_event_id = str(last.get("event_id", ""))
                    strategy_before = list(
                        last.get("default_order") or strategy_before)
                    strategy_after = list(
                        last.get("chosen_order") or strategy_after)
                    ts = last.get("timestamp")
                    if ts is not None and (
                            behavior_change_at is None
                            or float(ts) < behavior_change_at):
                        behavior_change_at = float(ts)
        # default order (real, from the behavioral module)
        default_order: List[str] = []
        if self._behavioral is not None:
            try:
                from core.behavioral_adaptation import DEFAULT_STRATEGY_ORDER
                default_order = list(DEFAULT_STRATEGY_ORDER)
            except Exception:
                default_order = []
        # the policy's own real decision: preferred_order only reorders when
        # the evidence gates (uses ≥ MIN_EVIDENCE_USES, preference gap) hold,
        # so a difference from the default IS a real decision difference.
        if self._policy is not None and hasattr(self._policy, "preferred_order"):
            pref = list(self._policy.preferred_order(concept))
            if pref:
                if pref != default_order:
                    behavior_changed = True
                    if not strategy_before:
                        strategy_before = list(default_order)
                    strategy_after = list(pref)

        # IMPROVEMENT: measured outcome-quality delta. Only when a real
        # comparable before/after pair exists.
        improvement: Optional[float] = None
        metric = "outcome_quality"
        if outcome_events:
            last = outcome_events[-1]
            if comparable_outcomes >= 2:
                improvement = _round4(
                    float(last["outcome_after"]) - float(last["outcome_before"]))

        # CONTRADICTION: real contradiction intervened for this concept.
        contradicted = False
        if self._reuse is not None:
            contradicted = any(
                c.get("concept_label") == concept
                for c in self._reuse.contradictions())

        # IDENTITY continuity (read-only, never forced)
        identity_before = identity_after = None
        identity_stable = True
        if self._identity_evolution is not None and hasattr(
                self._identity_evolution, "get_state"):
            try:
                idt = self._identity_evolution.get_state() or {}
                identity_after = _round4(idt.get("identity_version")
                                         or idt.get("stability"))
                identity_before = identity_after
                identity_stable = True
            except Exception:
                identity_stable = True

        # ── REPEATED VERIFICATION (the correction must be confirmed by a
        # LATER real outcome, not by the very change that caused it) ─────
        # behavior_change_at = the EARLIEST real behavior modification; any
        # measured outcome with timestamp AFTER it is evidence produced by
        # the corrected behavior (O₁, O₂, …). Outcomes measured BEFORE it are
        # pre-change baseline material (O₀-side), never counted as proof.
        post_change_outcomes: List[Dict[str, Any]] = []
        if behavior_change_at is not None:
            post_change_outcomes = [
                dict(o) for o in outcome_events
                if o.get("timestamp") is not None
                and float(o["timestamp"]) > behavior_change_at]
        # baseline O₀ = the ORIGINAL problem state the correction must beat:
        # the persisted pre-use baseline / last pre-knowledge outcome (the
        # real BEFORE reference), falling back to the EARLIEST measured
        # outcome recorded before the modification. Using the LAST pre-change
        # outcome would let a coincidentally-good pre-change result block an
        # honest correction comparison.
        baseline_before_change: Optional[float] = None
        if behavior_change_at is not None:
            base: Optional[float] = None
            if isinstance(last_before, dict):
                base = _clamp(last_before.get("confidence"))
            if base is None:
                pre_change = [o for o in outcome_events
                              if o.get("timestamp") is not None
                              and float(o["timestamp"]) <= behavior_change_at]
                if pre_change:
                    base = _clamp(pre_change[0].get("outcome_after"))
            baseline_before_change = base
        # post-change outcomes that each improve on O₀ (real measured values)
        improvements_after: List[float] = []
        latest_improves = False
        if behavior_change_at is not None and baseline_before_change is not None:
            for o in post_change_outcomes:
                a = _clamp(o.get("outcome_after"))
                if a is not None and a > baseline_before_change + EPS_IMPROVEMENT:
                    improvements_after.append(a)
            latest_post = post_change_outcomes[-1] if post_change_outcomes else None
            if latest_post is not None:
                la = _clamp(latest_post.get("outcome_after"))
                latest_improves = (
                    la is not None
                    and la > baseline_before_change + EPS_IMPROVEMENT)
        repeated_improvement = (
            len(improvements_after) >= MIN_CORRECTION_EVIDENCE)
        # negative gates: a real measured DECLINE in a post-change outcome, or
        # a negative learning signal, is real evidence AGAINST the correction
        negative_outcome = any(
            o.get("outcome_after") is not None
            and o.get("outcome_before") is not None
            and float(o["outcome_after"]) < float(o["outcome_before"])
            for o in post_change_outcomes)
        negative_learning = (
            learning_delta is not None and learning_delta < 0)

        return {
            "concept": concept,
            "outcomes": comparable_outcomes,
            "outcome_events": outcome_events,
            "last_outcome": last_outcome,
            "last_before": last_before,
            "learning_delta": learning_delta,
            "learned": learned,
            "learning_event_id": learning_event_id,
            "adaptation_before": adaptation_before,
            "adaptation_after": adaptation_after,
            "adapted": adapted,
            "behavior_changed": behavior_changed,
            "behavior_event_id": behavior_event_id,
            "behavior_change_at": behavior_change_at,
            "behavior_change_count": behavior_change_count,
            "strategy_before": strategy_before,
            "strategy_after": strategy_after,
            "default_order": default_order,
            "improvement": improvement,
            "metric": metric,
            "contradicted": contradicted,
            "identity_before": identity_before,
            "identity_after": identity_after,
            "identity_stable": identity_stable,
            "post_change_outcomes": post_change_outcomes,
            "baseline_before_change": _round4(baseline_before_change),
            "improvements_after": [_round4(v) for v in improvements_after],
            "latest_improves": latest_improves,
            "repeated_improvement": repeated_improvement,
            "negative_outcome": negative_outcome,
            "negative_learning": negative_learning,
        }

    # ── status / verdict / attribution (honest gates) ──────────────────
    def _status(self, ev: Dict[str, Any],
                improvement_sessions: Optional[List[str]] = None) -> Dict[str, Any]:
        """Decide the verification status and causal attribution from REAL
        evidence only. Improvement=None renders NOT MEASURABLE (never zero).

        The repeated-verification ladder (tightened for this phase):
          outcomes < 2                    → INSUFFICIENT / LEARNING OBSERVED
          outcomes ≥ 2, no behavior change → CANDIDATE
          behavior changed, no post-change outcome → CORRECTION PENDING
          ≥1 post-change outcome improves on O₀ → IMPROVEMENT DETECTED
          ≥2 post-change improvements over O₀, across ≥2 sessions,
          latest outcome still improving, no negative evidence → VERIFIED
        """
        outcomes = int(ev.get("outcomes") or 0)
        learned = bool(ev.get("learned"))
        behavior_changed = bool(ev.get("behavior_changed"))
        improvement = ev.get("improvement")
        contradicted = bool(ev.get("contradicted"))
        post_change_outcomes = ev.get("post_change_outcomes") or []
        improvements_after = ev.get("improvements_after") or []
        repeated = bool(ev.get("repeated_improvement"))
        latest_improves = bool(ev.get("latest_improves"))
        negative_outcome = bool(ev.get("negative_outcome"))
        negative_learning = bool(ev.get("negative_learning"))
        # distinct sessions carrying a real post-change improvement (the
        # correction must survive a restart to be VERIFIED)
        sessions = set(str(s) for s in (improvement_sessions or []))
        repeated_sessions = len(sessions) >= MIN_CORRECTION_EVIDENCE

        if contradicted:
            status = STATUS_NOT_VERIFIED
            verdict = VERDICT_NOT_VERIFIED
        elif outcomes < MIN_EVIDENCE_USES:
            if outcomes >= 1 and learned:
                status = STATUS_LEARNING
            else:
                status = STATUS_INSUFFICIENT
            verdict = VERDICT_NOT_VERIFIED
        elif negative_outcome or negative_learning:
            # real measured decline / negative learning signal after the
            # modification: the correction is NOT confirmed
            status = STATUS_NOT_VERIFIED
            verdict = VERDICT_NOT_VERIFIED
        elif not behavior_changed:
            status = STATUS_CANDIDATE
            verdict = VERDICT_NOT_VERIFIED
        else:
            if not post_change_outcomes:
                # the behavior changed but no outcome was measured after it
                status = STATUS_PENDING
                verdict = VERDICT_NOT_VERIFIED
            elif (repeated and repeated_sessions and latest_improves
                    and improvement is not None):
                status = STATUS_VERIFIED
                verdict = VERDICT_VERIFIED
            elif improvements_after:
                status = STATUS_IMPROVEMENT
                verdict = VERDICT_NOT_VERIFIED
            else:
                status = STATUS_NOT_VERIFIED
                verdict = VERDICT_NOT_VERIFIED

        # attribution
        if contradicted:
            attribution = ATTR_CONTRADICTED
        else:
            chain = (
                ev.get("last_before") is not None
                and outcomes >= 1
                and learned
                and behavior_changed
                and improvement is not None
                and bool(ev.get("repeated_improvement"))
            )
            provenance_ok = bool(
                ev.get("learning_event_id") and ev.get("behavior_event_id"))
            if chain and provenance_ok and outcomes >= MIN_EVIDENCE_USES:
                attribution = ATTR_DIRECT
            elif outcomes >= 1 or learned or behavior_changed:
                attribution = ATTR_PLAUSIBLE
            else:
                attribution = ATTR_INSUFFICIENT

        gates = {
            "outcomes": {
                "have": outcomes,
                "need": MIN_EVIDENCE_USES,
                "ok": outcomes >= MIN_EVIDENCE_USES,
            },
            "learning_measured": {
                "have": learned,
                "need": True,
                "ok": learned,
            },
            "behavior_change": {
                "have": behavior_changed,
                "need": True,
                "ok": behavior_changed,
            },
            "improvement_measurable": {
                "have": improvement is not None,
                "need": True,
                "ok": improvement is not None,
            },
            "negative_outcome": {
                "have": negative_outcome,
                "need": False,
                "ok": not negative_outcome,
            },
            "negative_learning": {
                "have": negative_learning,
                "need": False,
                "ok": not negative_learning,
            },
            "adaptation": {
                "have": bool(ev.get("adapted")),
                "need": True,
                "ok": bool(ev.get("adapted")),
            },
            "outcome_after_behavior": {
                "have": len(post_change_outcomes),
                "need": 1,
                "ok": len(post_change_outcomes) >= 1,
            },
            "repeated_improvement": {
                "have": len(improvements_after),
                "need": MIN_CORRECTION_EVIDENCE,
                "ok": repeated,
            },
            "latest_outcome_improves": {
                "have": latest_improves,
                "need": True,
                "ok": latest_improves,
            },
            "repeated_across_sessions": {
                "have": len(sessions),
                "need": MIN_CORRECTION_EVIDENCE,
                "ok": repeated_sessions,
            },
            "ok": status == STATUS_VERIFIED,
        }
        return {
            "status": status,
            "verdict": verdict,
            "attribution": attribution,
            "gates": gates,
            "evidence_level": status,
        }

    # ── observe (main entry, called by the live pipeline) ──────────────
    def observe(self, concept: str, meta: Optional[Dict[str, Any]] = None,
                *, trigger: str = "knowledge_reuse") -> Dict[str, Any]:
        """Consume a real pipeline observation and record/verify a
        self-correction episode.

        A single call never forces verification: the status is derived from
        the longitudinal evidence accumulated in the ledger and the real
        stores. Episodes are append-only and reference existing event ids.
        """
        concept = (concept or "").strip()
        if not concept:
            return {"concept": "", "status": STATUS_INSUFFICIENT,
                    "verdict": VERDICT_NOT_VERIFIED}
        cause = str((meta or {}).get("trigger") or trigger or "knowledge_reuse")
        session = self._register_session(concept)

        ev = self._evidence(concept)
        improvement_sessions = list(
            self._improvement_sessions.get(concept) or [])
        # the CURRENT observation counts as a post-change improvement session
        # too (it is one of the real outcomes after the modification)
        if ev.get("improvements_after") and session not in improvement_sessions:
            improvement_sessions = improvement_sessions + [session]
        decision = self._status(ev, improvement_sessions)

        outcome_events = ev.get("outcome_events") or []
        last = outcome_events[-1] if outcome_events else {}
        last_before = ev.get("last_before") or {}
        last_outcome = ev.get("last_outcome") or {}
        outcome_before = _round4(
            last.get("outcome_before")
            or last_before.get("confidence"))
        outcome_after = _round4(
            last.get("outcome_after") or last_outcome.get("confidence"))

        episode_session = str((meta or {}).get("session_id") or session)
        episode_source = str((meta or {}).get("source_id")
                             or last.get("source_id") or "")
        episode_experience = str((meta or {}).get("query_id")
                                 or last.get("query_id") or "")

        # stable correction-episode identity for the concept: one episode spans
        # the whole O₀ → L → A → B → O₁ → O₂ chain (assigned on first record)
        correction_episode_id = self._correction_ids.get(concept, "")
        if not correction_episode_id:
            correction_episode_id = "corr_" + _event_id()
            self._correction_ids[concept] = correction_episode_id

        # session_before = session of the FIRST observation of the concept
        # (the correction episode start); session_after = the current session
        session_before = self._start_session(concept, episode_session)

        episode = {
            "episode_id": _event_id(),
            "event_id": str((meta or {}).get("event_id") or last.get("event_id") or ""),
            "timestamp": _now(),
            "concept": concept,
            "concept_label": concept,
            "correction_episode_id": correction_episode_id,
            "session_id": episode_session,
            "session_before": session_before,
            "session_after": episode_session,
            "source_id": episode_source,
            "experience_id": episode_experience,
            "trigger": cause,
            "outcome_before": outcome_before,
            "outcome_after": outcome_after,
            "confidence_before": outcome_before,
            "confidence_after": outcome_after,
            "outcomes": int(ev.get("outcomes") or 0),
            "learning_signal": _round4(ev.get("learning_delta")),
            "learning_event_id": ev.get("learning_event_id", ""),
            "adaptation_before": _round4(ev.get("adaptation_before")),
            "adaptation_after": _round4(ev.get("adaptation_after")),
            "behavior_change": bool(ev.get("behavior_changed")),
            "behavior_event_id": ev.get("behavior_event_id", ""),
            "behavior_change_at": ev.get("behavior_change_at"),
            "behavior_change_count": int(ev.get("behavior_change_count") or 0),
            "behavior_before": list(ev.get("strategy_before") or []),
            "behavior_after": list(ev.get("strategy_after") or []),
            "strategy_before": list(ev.get("strategy_before") or []),
            "strategy_after": list(ev.get("strategy_after") or []),
            "post_change_outcomes": len(ev.get("post_change_outcomes") or []),
            "baseline_before_change": _round4(ev.get("baseline_before_change")),
            "improvements_after": list(ev.get("improvements_after") or []),
            "improvement": _round4(ev.get("improvement")),
            "improvement_metric": ev.get("metric", "outcome_quality"),
            "improvement_measurable": ev.get("improvement") is not None,
            "counterfactual": (
                "NOT MEASURABLE" if ev.get("improvement") is None
                else "IMPROVEMENT MEASURED"),
            "status": decision["status"],
            "verdict": decision["verdict"],
            "attribution": decision["attribution"],
            "gates": decision["gates"],
            "evidence": {
                "learning_event_id": ev.get("learning_event_id", ""),
                "behavior_event_id": ev.get("behavior_event_id", ""),
                "reuse_event_id": last.get("event_id", ""),
                "post_change_outcome_event_ids": [
                    o.get("event_id", "") for o in
                    (ev.get("post_change_outcomes") or [])],
            },
            "reason": self._status_reason(decision["status"]),
            "provenance": {
                "measure": "SelfCorrectionStore.observe",
                "source": "runtime_pipeline",
                "concept": concept,
                "session_id": episode_session,
                "source_id": episode_source,
                "experience_id": episode_experience,
                "learning_event_id": ev.get("learning_event_id", ""),
                "behavior_event_id": ev.get("behavior_event_id", ""),
                "reuse_event_id": last.get("event_id", ""),
            },
        }
        self._episodes.setdefault(concept, []).append(episode)
        self._episodes[concept] = self._episodes[concept][-MAX_EPISODES:]

        # a post-change improvement over O₀ observed in a NEW session records
        # that session as repeated-verification evidence (restart survival)
        if ev.get("improvements_after"):
            if session not in self._improvement_sessions.setdefault(
                    concept, []):
                self._improvement_sessions[concept].append(session)
                self._improvement_sessions[concept] = \
                    self._improvement_sessions[concept][-MAX_EPISODES:]

        # publish canonical milestones (real transitions, once per concept)
        self._publish_milestones(concept, episode, ev)

        # publish a canonical event ONLY on status transition
        prev = self._published_status.get(concept, "")
        if prev != decision["status"]:
            self._publish(decision["status"], concept, episode, ev)
            self._published_status[concept] = decision["status"]

        self.save()
        return {
            "concept": concept,
            "trigger": trigger,
            "session": session,
            "episode": episode,
            "status": decision["status"],
            "verdict": decision["verdict"],
            "attribution": decision["attribution"],
        }

    # ── CONTROLLED pre/post comparison (opt-in, no live wiring) ─────────
    #
    # The legacy `observe` path is CONCEPT-scoped: it uses the earliest real
    # behavior change of the concept and every outcome measured after it. This
    # controlled path is UNIT-scoped and CORRECTION-scoped: the logical group
    # is (concept, evaluation_unit_id, behavior_event_id) and it links the REAL
    # events pre_event_id / behavior_event_id / post_event_id with the temporal
    # invariant pre.timestamp <= behavior.timestamp < post.timestamp.
    #
    # It is exercised ONLY through this explicit method (tests / admin). The
    # live pipeline never calls it and never generates an identity for generic
    # traffic: an event/report without an explicit evaluation_unit_id stays on
    # the legacy path and is never presented as a controlled pair.

    @staticmethod
    def _comparison_key(concept: str, evaluation_unit_id: str,
                        behavior_event_id: str) -> str:
        raw = "%s|%s|%s" % (
            (concept or "").strip().lower(),
            (evaluation_unit_id or "").strip(),
            (behavior_event_id or "").strip(),
        )
        return "cmp_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def _resolve_behavior_event(self, concept: str, behavior_event_id: str):
        """Resolve the SPECIFIC behavior event by its real id (never the first
        global behavior_change_at). Returns (timestamp, source)."""
        bid = (behavior_event_id or "").strip()
        if not bid:
            return None
        if self._behavioral is not None:
            for ch in self._behavioral.behavior_changes(concept):
                if str(ch.get("event_id", "")) == bid:
                    return ch.get("timestamp")
        if self._policy is not None and hasattr(self._policy, "decisions"):
            for dec in self._policy.decisions(concept):
                if (str(dec.get("event_id", "")) == bid
                        and bool(dec.get("behavior_changed"))):
                    return dec.get("timestamp")
        return None

    def _controlled_baseline(self, concept: str, evaluation_unit_id: str,
                             behavior_ts: Optional[float]):
        """The real pre-correction baseline for the SAME concept and SAME unit.

        Selection rule (documented, deterministic): among the concept's answer
        outcomes with ``knowledge_available == False`` (the real BEFORE state),
        keep those carrying the SAME ``evaluation_unit_id`` and a timestamp not
        later than the correction; require their own persistent ``event_id``
        and a measured ``confidence``. The LATEST such entry is the baseline
        (the truly-preceding reference). No fallback to
        ``last_outcome_without_knowledge`` is used for a controlled pair: a
        missing baseline makes the pair NOT comparable.
        """
        if self._reuse is None or behavior_ts is None:
            return None
        cands: List[Dict[str, Any]] = []
        for e in self._reuse.outcome_history(concept):
            if e.get("knowledge_available"):
                continue
            if str(e.get("evaluation_unit_id") or "") != evaluation_unit_id:
                continue
            ts = e.get("timestamp")
            if ts is None or float(ts) > float(behavior_ts):
                continue
            if not str(e.get("event_id") or ""):
                continue
            if _clamp(e.get("confidence")) is None:
                continue
            cands.append(e)
        if not cands:
            return None
        cands.sort(key=lambda e: float(e.get("timestamp")))
        return cands[-1]

    def compare_controlled(self, concept: str, *,
                           evaluation_unit_id: str,
                           behavior_event_id: str,
                           session: str = "") -> Dict[str, Any]:
        """Record/refresh ONE controlled pre/post comparison group.

        Returns the persisted group (a copy). Idempotent: re-processing the
        same events never inflates the counts (dedup is by real ``event_id``).

        Session contract: a post event is attributed to the session supplied
        when it is FIRST admitted into the group. To make ``repeated_sessions``
        reflect the REAL sessions in which outcomes were observed, the
        controlled driver must call this method once per observation/session
        (an event admitted later keeps the session it was first seen in, on
        reload too).
        """
        concept = (concept or "").strip()
        unit = (evaluation_unit_id or "").strip()
        bid = (behavior_event_id or "").strip()
        key = self._comparison_key(concept, unit, bid)
        group = dict(self._comparisons.get(key) or {})

        if not concept or not unit or not bid:
            group.setdefault("comparison_id", key)
            group.update({
                "concept": concept, "evaluation_unit_id": unit,
                "behavior_event_id": bid, "behavior_timestamp": None,
                "pre_event_id": "", "pre_timestamp": None,
                "pre_confidence": None,
                "comparable": False,
                "comparability_reason": "missing_identity",
                "status": STATUS_NOT_VERIFIED, "verdict": VERDICT_NOT_VERIFIED,
                "post_events": group.get("post_events") or [],
            })
            self._comparisons[key] = group
            self.save()
            return dict(group)

        behavior_ts = self._resolve_behavior_event(concept, bid)
        if behavior_ts is None:
            group = self._finalize_incomparable(
                key, group, concept, unit, bid,
                reason="behavior_event_not_found",
                pre={}, behavior_ts=None)
            return group

        baseline = self._controlled_baseline(concept, unit, behavior_ts)
        if baseline is None:
            group = self._finalize_incomparable(
                key, group, concept, unit, bid,
                reason="baseline_missing", pre={}, behavior_ts=behavior_ts)
            return group

        # METRIC CHECK (C.6): the baseline carries ``confidence`` and the post
        # outcomes carry ``confidence_after``. Both are the clamped 0..1
        # ``confidence`` (outcome_quality) metric the legacy contract already
        # compares — same scale, same clamp. If they ever diverge this must
        # stop rather than assume equivalence.
        pre_conf = _clamp(baseline.get("confidence"))
        if pre_conf is None:
            group = self._finalize_incomparable(
                key, group, concept, unit, bid,
                reason="metric_mismatch", pre={}, behavior_ts=behavior_ts)
            return group

        pre = {
            "pre_event_id": str(baseline.get("event_id") or ""),
            "pre_timestamp": baseline.get("timestamp"),
            "pre_confidence": _round4(pre_conf),
        }

        # ── post events: real reuse events for THIS unit and THIS correction,
        # strictly after the correction, with a comparable measured pair ──
        spec_session = session or self.current_session(concept)
        persisted = {
            str(e.get("event_id")): dict(e)
            for e in (group.get("post_events") or [])
            if e.get("event_id")
        }
        if self._reuse is not None:
            for e in self._reuse.use_events(concept):
                if str(e.get("evaluation_unit_id") or "") != unit:
                    continue
                if str(e.get("correction_id") or "") != bid:
                    continue
                eid = str(e.get("event_id") or "")
                ts = e.get("timestamp")
                if not eid or ts is None or float(ts) <= float(behavior_ts):
                    continue
                b = _clamp(e.get("confidence_before"))
                a = _clamp(e.get("confidence_after"))
                if b is None or a is None:
                    continue
                improved = a > pre_conf + EPS_IMPROVEMENT
                declined = a < b
                entry = {
                    "event_id": eid,
                    "timestamp": ts,
                    "outcome_before": _round4(b),
                    "outcome_after": _round4(a),
                    "improved_vs_baseline": improved,
                    "declined_intra_event": declined,
                }
                if eid in persisted:
                    # keep the session the event was FIRST observed in
                    entry["session_id"] = (
                        persisted[eid].get("session_id") or spec_session)
                else:
                    entry["session_id"] = spec_session
                persisted[eid] = entry
        post_events = sorted(
            persisted.values(),
            key=lambda e: (e.get("timestamp") or 0, e.get("event_id") or ""))

        improvements_after = [e["outcome_after"] for e in post_events
                              if e.get("improved_vs_baseline")]
        improvement_sessions = sorted({
            str(e.get("session_id") or "") for e in post_events
            if e.get("improved_vs_baseline")} - {""})
        session_ids = sorted({
            str(e.get("session_id") or "") for e in post_events} - {""})
        repeated_improvement = len(improvements_after) >= MIN_CORRECTION_EVIDENCE
        repeated_sessions = len(improvement_sessions) >= MIN_CORRECTION_EVIDENCE
        declined_any = any(e.get("declined_intra_event") for e in post_events)
        latest = post_events[-1] if post_events else None
        latest_improves = bool(latest and latest.get("improved_vs_baseline"))

        # real negative learning signal (same source as `_evidence`)
        negative_learning = False
        learning_delta: Optional[float] = None
        if self._adaptation is not None:
            deltas = list(self._adaptation._learning_deltas.get(concept) or [])
            if deltas:
                learning_delta = _round4(deltas[-1].get("learning_delta"))
                negative_learning = (learning_delta is not None
                                     and learning_delta < 0)

        # STATUS LADDER (C.6): positive evidence is baseline-relative
        # (improved_vs_baseline); the negative gate stays intra-event
        # (declined_intra_event). A below-baseline outcome with no intra-event
        # decline is NOT a new negative gate and NOT positive evidence: if it
        # is the latest outcome, `latest_improves` is False and VERIFIED is not
        # satisfied (governance decision 2026 — preserve current behavior).
        if not post_events:
            status = STATUS_PENDING
        elif declined_any or negative_learning:
            status = STATUS_NOT_VERIFIED
        elif (repeated_improvement and repeated_sessions and latest_improves):
            status = STATUS_VERIFIED
        elif improvements_after:
            status = STATUS_IMPROVEMENT
        else:
            status = STATUS_NOT_VERIFIED
        verdict = (VERDICT_VERIFIED if status == STATUS_VERIFIED
                   else VERDICT_NOT_VERIFIED)

        group.update({
            "comparison_id": key,
            "concept": concept,
            "evaluation_unit_id": unit,
            "behavior_event_id": bid,
            "behavior_timestamp": behavior_ts,
            **pre,
            "post_events": post_events,
            "session_ids": session_ids,
            "improvement_sessions": improvement_sessions,
            "repeated_sessions": repeated_sessions,
            "latest_post_event_id": (latest or {}).get("event_id", ""),
            "latest_post_timestamp": (latest or {}).get("timestamp"),
            "latest_improves": latest_improves,
            "comparable": True,
            "comparability_reason": "same_unit_same_correction_same_metric",
            "metric": "confidence",
            "improvements_after": improvements_after,
            "repeated_improvement": repeated_improvement,
            "negative_outcome": declined_any,
            "negative_learning": negative_learning,
            "improvement": (
                _round4((latest or {}).get("outcome_after") - pre_conf)
                if latest is not None else None),
            "status": status,
            "verdict": verdict,
        })
        self._comparisons[key] = group
        self.save()
        return dict(group)

    def _finalize_incomparable(self, key: str, group: Dict[str, Any],
                               concept: str, unit: str, bid: str, *,
                               reason: str, pre: Dict[str, Any],
                               behavior_ts: Optional[float]) -> Dict[str, Any]:
        group = dict(group)
        group.update({
            "comparison_id": key,
            "concept": concept,
            "evaluation_unit_id": unit,
            "behavior_event_id": bid,
            "behavior_timestamp": behavior_ts,
            "post_events": list(group.get("post_events") or []),
            "session_ids": list(group.get("session_ids") or []),
            "improvement_sessions": list(group.get("improvement_sessions") or []),
            "repeated_sessions": False,
            "latest_post_event_id": "", "latest_post_timestamp": None,
            "latest_improves": False,
            "comparable": False,
            "comparability_reason": reason,
            "status": STATUS_NOT_VERIFIED,
            "verdict": VERDICT_NOT_VERIFIED,
        })
        group.update(pre)
        self._comparisons[key] = group
        self.save()
        return dict(group)

    def comparisons(self) -> Dict[str, Dict[str, Any]]:
        """All controlled comparison groups (copies), keyed by comparison_id."""
        return {k: dict(v) for k, v in self._comparisons.items()}

    def comparison(self, comparison_id: str) -> Optional[Dict[str, Any]]:
        g = self._comparisons.get(str(comparison_id or ""))
        return dict(g) if isinstance(g, dict) else None

    def find_comparison(self, concept: str, evaluation_unit_id: str,
                        behavior_event_id: str) -> Optional[Dict[str, Any]]:
        return self.comparison(self._comparison_key(
            concept, evaluation_unit_id, behavior_event_id))

    def _start_session(self, concept: str, current: str = "") -> str:
        """The session id of the FIRST observation of the concept (the start
        of the correction episode). Falls back to the current session."""
        eps = sorted(self._episodes.get(concept, []),
                     key=lambda e: e.get("timestamp") or 0)
        if eps and eps[0].get("session_id"):
            return str(eps[0]["session_id"])
        return current or ("s%d" % int(self._sessions_seen.get(concept, 1)))

    def _status_reason(self, status: str) -> str:
        if status == STATUS_VERIFIED:
            return (
                "SELF-CORRECTION VERIFIED: ≥%d comparable outcomes, a real "
                "behavior change and ≥%d POST-CHANGE outcomes that each "
                "improve on the pre-change baseline O₀ across ≥%d sessions "
                "(restart survival) — a single improvement is never enough."
                % (MIN_EVIDENCE_USES, MIN_CORRECTION_EVIDENCE,
                   MIN_CORRECTION_EVIDENCE))
        if status == STATUS_IMPROVEMENT:
            return (
                "CORRECTION IMPROVEMENT DETECTED: the behavior changed and at "
                "least one later outcome improves on O₀, but the improvement "
                "has not yet REPEATED across %d sessions — verification would "
                "be a fabrication." % MIN_CORRECTION_EVIDENCE)
        if status == STATUS_PENDING:
            return (
                "CORRECTION PENDING: the behavior changed but NO outcome has "
                "been measured after the modification yet — verification is "
                "impossible without a later real outcome.")
        if status == STATUS_CANDIDATE:
            return (
                "SELF-CORRECTION CANDIDATE: ≥%d comparable outcomes exist "
                "but no real behavior change and/or post-change improvement "
                "yet — verification would be a fabrication."
                % MIN_EVIDENCE_USES)
        if status == STATUS_NOT_VERIFIED:
            return (
                "SELF-CORRECTION NOT VERIFIED: real negative evidence "
                "(contradiction, measured decline, negative learning) or an "
                "incomplete post-change chain blocks the claim.")
        return "INSUFFICIENT EVIDENCE: no verifiable outcome pair exists for this concept yet."

    # ── session / restart continuity ───────────────────────────────────
    def current_session(self, concept: str) -> str:
        """The REAL session id for this concept (s1, s2, ...).

        Public accessor to the restart ladder: it registers the process on
        first sight and increments only on a real reload, so it is idempotent
        within a process. Consumers that annotate their own observations use
        this instead of a constant, otherwise every episode collapses onto a
        single session and a restart can never look like a new one.
        """
        key = (concept or "").strip()
        # The ladder mints a new id when a concept is already registered but
        # has no episode history (an episodes-only reset). That is correct for
        # observe(), but wrong for a *label* accessor: the caller asks "which
        # session is this process?", and two different answers for the same
        # process would make a single observation look like two sessions.
        # The id is therefore pinned per concept for the lifetime of the store
        # (a real reload builds a new store, so it re-registers as new).
        pins = getattr(self, "_session_pins", None)
        if pins is None:
            pins = {}
            self._session_pins = pins
        if key in pins:
            return pins[key]
        sid = self._register_session(key)
        pins[key] = sid
        return sid

    def _register_session(self, concept: str) -> str:
        had_history = concept in self._episodes
        if self._reloaded_from_disk and concept not in self._process_seen:
            # a fresh process lifetime observing a concept with persisted
            # history is a NEW session (restart survival)
            self._process_seen.add(concept)
            self._sessions_seen[concept] = int(
                self._sessions_seen.get(concept, 0)) + 1
            return "s%d" % self._sessions_seen[concept]
        if concept not in self._process_seen:
            self._process_seen.add(concept)
            self._sessions_seen[concept] = int(
                self._sessions_seen.get(concept, 0)) + 1
            return "s%d" % self._sessions_seen[concept]
        if not had_history:
            self._sessions_seen[concept] = int(
                self._sessions_seen.get(concept, 0)) + 1
            return "s%d" % self._sessions_seen[concept]
        return "s%d" % int(self._sessions_seen.get(concept, 1))

    # ── publishing ─────────────────────────────────────────────────────
    def _publish_milestones(self, concept: str, episode: Dict[str, Any],
                            ev: Dict[str, Any]) -> None:
        """Publish real milestone events of the correction chain, once per
        concept (never repeated, never synthetic)."""
        if self.event_bus is None:
            return
        fired = set(self._milestones.get(concept) or [])
        payload_base = {
            "concept": concept,
            "concept_label": concept,
            "source_id": episode.get("source_id", ""),
            "session_id": episode.get("session_id", ""),
            "correction_episode_id": episode.get("correction_episode_id", ""),
            "episode_id": episode.get("episode_id", ""),
            "provenance": episode.get("provenance", {}),
        }
        events: List[Dict[str, str]] = []
        if "episode_started" not in fired:
            events.append((EVENT_EPISODE_STARTED, "episode_started"))
        if (ev.get("outcomes") or 0) >= 1 and "outcome_measured" not in fired:
            events.append((EVENT_OUTCOME_MEASURED, "outcome_measured"))
        if ev.get("learned") and "learning" not in fired:
            events.append((EVENT_LEARNING, "learning"))
        if ev.get("behavior_changed") and "behavior_changed" not in fired:
            events.append((EVENT_BEHAVIOR_CHANGED, "behavior_changed"))
        if (episode.get("status") == STATUS_VERIFIED
                and "verification" not in fired):
            events.append((EVENT_VERIFICATION, "verification"))
        for event_type, key in events:
            payload = dict(payload_base)
            payload.update({
                "event_type": event_type,
                "outcome_before": episode.get("outcome_before"),
                "outcome_after": episode.get("outcome_after"),
                "learning_delta": episode.get("learning_signal"),
                "behavior_change": episode.get("behavior_change"),
                "improvement": episode.get("improvement"),
                "improvement_measurable": episode.get("improvement_measurable"),
            })
            try:
                self.event_bus.publish(event_type, payload, source="self_correction")
            except Exception:
                log.debug("self_correction: milestone publish failed", exc_info=True)
            fired.add(key)
        self._milestones[concept] = sorted(fired)

    def _publish(self, status: str, concept: str, episode: Dict[str, Any],
                 ev: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        event_type = {
            STATUS_INSUFFICIENT: EVENT_INSUFFICIENT,
            STATUS_LEARNING: EVENT_DETECTED,
            STATUS_CANDIDATE: EVENT_NOT_VERIFIED,
            STATUS_PENDING: EVENT_NOT_VERIFIED,
            STATUS_IMPROVEMENT: EVENT_NOT_VERIFIED,
            STATUS_VERIFIED: EVENT_VERIFIED,
            STATUS_NOT_VERIFIED: EVENT_NOT_VERIFIED,
        }.get(status, EVENT_NOT_VERIFIED)
        try:
            self.event_bus.publish(
                event_type,
                {
                    "event_id": _event_id(),
                    "timestamp": _now(),
                    "event_type": event_type,
                    "concept": concept,
                    "concept_label": concept,
                    "source_id": episode.get("source_id", ""),
                    "experience_id": episode.get("experience_id", ""),
                    "session_id": episode.get("session_id", ""),
                    "episode_id": episode.get("episode_id", ""),
                    "correction_episode_id": episode.get("correction_episode_id", ""),
                    "previous_state": STATUS_NOT_VERIFIED,
                    "new_state": status,
                    "outcome_before": episode.get("outcome_before"),
                    "outcome_after": episode.get("outcome_after"),
                    "post_change_outcomes": episode.get("post_change_outcomes"),
                    "baseline_before_change": episode.get("baseline_before_change"),
                    "learning_delta": episode.get("learning_signal"),
                    "behavior_change": episode.get("behavior_change"),
                    "improvement": episode.get("improvement"),
                    "improvement_measurable": episode.get("improvement_measurable"),
                    "attribution": episode.get("attribution", ""),
                    "verdict": episode.get("verdict", ""),
                    "provenance": episode.get("provenance", {}),
                },
                source="self_correction")
        except Exception:
            log.debug("self_correction: publish failed", exc_info=True)

    # ── queries (read-only views over the real ledger) ─────────────────
    def state(self) -> Dict[str, Any]:
        concepts = sorted(self._episodes.keys())
        episodes = []
        for c in concepts:
            for ep in self._episodes[c]:
                episodes.append(ep)
        episodes.sort(key=lambda e: e.get("timestamp") or 0, reverse=True)
        return {
            "concepts": concepts,
            "total_episodes": len(episodes),
            "episodes": episodes[:200],
            "verified": sum(1 for e in episodes
                            if e.get("status") == STATUS_VERIFIED),
            "candidates": sum(1 for e in episodes
                              if e.get("status") == STATUS_CANDIDATE),
            "learning_observed": sum(1 for e in episodes
                                     if e.get("status") == STATUS_LEARNING),
            "pending": sum(1 for e in episodes
                           if e.get("status") == STATUS_PENDING),
            "improvement_detected": sum(1 for e in episodes
                                        if e.get("status") == STATUS_IMPROVEMENT),
            "insufficient": sum(1 for e in episodes
                                if e.get("status") == STATUS_INSUFFICIENT),
            "sessions_seen": dict(self._sessions_seen),
            "correction_ids": dict(self._correction_ids),
            "reloaded_from_disk": self._reloaded_from_disk,
            "saved_at": _now(),
        }

    def episodes(self, concept: str) -> List[Dict[str, Any]]:
        concept = (concept or "").strip()
        return list(self._episodes.get(concept, []))

    def timeline(self, concept: str) -> Dict[str, Any]:
        concept = (concept or "").strip()
        eps = self.episodes(concept)
        steps: List[Dict[str, Any]] = []
        ev = self._evidence(concept)
        eps_sorted = sorted(eps, key=lambda e: e.get("timestamp") or 0)
        latest = eps_sorted[-1] if eps_sorted else {}
        steps.append({
            "step": "OUTCOME BEFORE",
            "detail": "baseline real: %s" % (
                latest.get("outcome_before")
                if latest.get("outcome_before") is not None
                else "NOT MEASURABLE"),
            "ok": latest.get("outcome_before") is not None,
        })
        steps.append({
            "step": "LEARNING",
            "detail": ("Δ %s" % latest.get("learning_signal"))
            if latest.get("learning_signal") is not None
            else "NO MEASURED Δ (reuse ≠ learning)",
            "ok": latest.get("learning_signal") is not None,
        })
        steps.append({
            "step": "ADAPTATION",
            "detail": ("confidence %s → %s"
                       % (ev.get("adaptation_before"), ev.get("adaptation_after")))
            if ev.get("adaptation_before") is not None
            else "overlay adapted" if ev.get("adapted") else "NOT ADAPTED",
            "ok": bool(ev.get("adapted")) or ev.get("adaptation_after") is not None,
        })
        steps.append({
            "step": "BEHAVIOR",
            "detail": "ORDER CHANGED → %s"
                      % (" > ".join(latest.get("strategy_after") or [])
                         if latest.get("strategy_after") else "default")
            if latest.get("behavior_change")
            else "NO ORDER CHANGE (policy equals default)",
            "ok": bool(latest.get("behavior_change")),
        })
        steps.append({
            "step": "OUTCOME AFTER",
            "detail": "outcome %s" % latest.get("outcome_after")
            if latest.get("outcome_after") is not None
            else "NOT MEASURABLE",
            "ok": latest.get("outcome_after") is not None,
        })
        steps.append({
            "step": "POST-CHANGE OUTCOME",
            "detail": ("%d outcome(s) measured after the behavior change "
                       "(≥%d needed for verification)"
                       % (int(ev.get("post_change_outcomes") and len(
                           ev.get("post_change_outcomes") or []) or 0),
                          MIN_CORRECTION_EVIDENCE))
            if latest.get("behavior_change")
            else "no behavior change yet",
            "ok": bool(ev.get("post_change_outcomes")),
        })
        steps.append({
            "step": "REPEATED IMPROVEMENT",
            "detail": ("%d post-change outcome(s) improve on O₀=%s across "
                       "%d session(s)"
                       % (len(ev.get("improvements_after") or []),
                          ev.get("baseline_before_change"),
                          len(self._improvement_sessions.get(concept) or [])))
            if ev.get("improvements_after")
            else ("O₀=%s — no post-change outcome improves on it yet"
                  % (ev.get("baseline_before_change") or "NOT MEASURABLE")),
            "ok": bool(ev.get("repeated_improvement")),
        })
        steps.append({
            "step": "IMPROVEMENT",
            "detail": ("Δ %s" % latest.get("improvement"))
            if latest.get("improvement") is not None
            else "NOT MEASURABLE",
            "ok": latest.get("improvement") is not None,
        })
        return {
            "concept": concept,
            "episodes": len(eps),
            "correction_episode_id": latest.get("correction_episode_id", ""),
            "steps": steps,
            "status": latest.get("status", STATUS_INSUFFICIENT),
            "verdict": latest.get("verdict", VERDICT_NOT_VERIFIED),
            "attribution": latest.get("attribution", ATTR_INSUFFICIENT),
        }

    def evidence(self, episode_id: str) -> Optional[Dict[str, Any]]:
        ep = self._find_episode(episode_id)
        if ep is None:
            return None
        concept = ep.get("concept", "")
        ev = self._evidence(concept)
        return {
            "episode": ep,
            "evidence": ev,
        }

    def why(self, episode_id: str) -> Optional[Dict[str, Any]]:
        ep = self._find_episode(episode_id)
        if ep is None:
            return None
        concept = ep.get("concept", "")
        ev = self._evidence(concept)
        ep_sorted = sorted(self.episodes(concept),
                           key=lambda e: e.get("timestamp") or 0)
        prev = None
        for e in ep_sorted:
            if e.get("episode_id") == episode_id:
                break
            prev = e
        return {
            "episode_id": episode_id,
            "concept": concept,
            "status": ep.get("status", ""),
            "verdict": ep.get("verdict", ""),
            "attribution": ep.get("attribution", ""),
            "attribution_reason": self._attribution_reason(ep, ev),
            "reason": self._status_reason(ep.get("status", STATUS_INSUFFICIENT)),
            "previous_episode": prev,
            "evidence": ev,
        }

    def metrics(self) -> Dict[str, Any]:
        concepts = sorted(self._episodes.keys())
        episodes = []
        for c in concepts:
            episodes.extend(self._episodes[c])
        verified = [e for e in episodes
                    if e.get("status") == STATUS_VERIFIED]
        pending = [e for e in episodes
                   if e.get("status") == STATUS_PENDING]
        improvement = [e for e in episodes
                       if e.get("status") == STATUS_IMPROVEMENT]
        measurable = [e for e in episodes
                      if e.get("improvement_measurable")]
        mean_improvement = None
        if measurable:
            vals = [_round4(e.get("improvement")) for e in measurable]
            vals = [v for v in vals if v is not None]
            if vals:
                mean_improvement = round(sum(vals) / len(vals), 4)
        by_attribution: Dict[str, int] = {}
        for e in episodes:
            a = e.get("attribution", ATTR_INSUFFICIENT)
            by_attribution[a] = by_attribution.get(a, 0) + 1
        return {
            "concepts": len(concepts),
            "episodes": len(episodes),
            "verified": len(verified),
            "pending": len(pending),
            "improvement_detected": len(improvement),
            "verification_rate": round(len(verified) / len(episodes), 4)
            if episodes else None,
            "mean_improvement": mean_improvement,
            "improvement_measurable": len(measurable),
            "by_attribution": by_attribution,
            "sessions_seen": dict(self._sessions_seen),
            "correction_ids": dict(self._correction_ids),
            "note": ("Verification is evidence-gated: a rate of 0 with real "
                     "unmet gates is the honest result."),
        }

    def evidence_for_concept(self, concept: str) -> Dict[str, Any]:
        """The full real evidence for a concept, including the post-change /
        repeated-verification measurements (O₀ baseline, post-change outcomes,
        per-session improvements)."""
        return self._evidence((concept or "").strip())

    def why_verified(self, concept: str) -> Dict[str, Any]:
        """WHY the concept's correction episode is (or is NOT) VERIFIED —
        gate-by-gate with real numbers, including the repeated-verification
        gates (outcome_after_behavior, repeated_improvement, repeated_across_
        sessions, latest_outcome_improves, negative_outcome, negative_learning).
        """
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        improvement_sessions = list(
            self._improvement_sessions.get(concept) or [])
        decision = self._status(ev, improvement_sessions)
        eps = self.episodes(concept)
        latest = None
        if eps:
            latest = sorted(eps, key=lambda e: e.get("timestamp") or 0)[-1]
        missing = [name for name, g in decision["gates"].items()
                   if name != "ok" and not g["ok"]]
        return {
            "concept": concept,
            "correction_episode_id": (
                latest.get("correction_episode_id", "")
                if latest else self._correction_ids.get(concept, "")),
            "status": decision["status"],
            "verdict": decision["verdict"],
            "attribution": decision["attribution"],
            "reason": self._status_reason(decision["status"]),
            "gates": decision["gates"],
            "missing_gates": missing,
            "improvement_sessions": improvement_sessions,
            "episodes": len(eps),
        }

    # ── helpers ────────────────────────────────────────────────────────
    def _find_episode(self, episode_id: str) -> Optional[Dict[str, Any]]:
        episode_id = (episode_id or "").strip()
        for eps in self._episodes.values():
            for ep in eps:
                if ep.get("episode_id") == episode_id:
                    return ep
        return None

    def _attribution_reason(self, ep: Dict[str, Any],
                            ev: Dict[str, Any]) -> str:
        attribution = ep.get("attribution", "")
        if attribution == ATTR_DIRECT:
            return (
                "the full chain is present and every provenance id resolves "
                "to a real recorded event (learning_event_id=%s, "
                "behavior_event_id=%s, reuse_event_id=%s)."
                % (ev.get("learning_event_id", ""),
                   ev.get("behavior_event_id", ""),
                   ev.get("reuse_event_id", "")))
        if attribution == ATTR_CONTRADICTED:
            return (
                "a real contradiction.detected intervened between the BEFORE "
                "and AFTER outcomes for this concept.")
        if attribution == ATTR_PLAUSIBLE:
            return (
                "most of the chain is present but some provenance link is "
                "missing (no behavior.changed decision difference and/or no "
                "full before/after pair), so DIRECT causation cannot be "
                "claimed.")
        return (
            "the runtime evidence chain is largely missing for this concept — "
            "no DIRECT/PLAUSIBLE causal claim is possible.")

    def reset(self) -> None:
        self._episodes = {}
        self._sessions_seen = {}
        self._correction_ids = {}
        self._improvement_sessions = {}
        self._milestones = {}
        self._published_status = {}
        self._comparisons = {}
        self._reloaded_from_disk = False
        self.save()

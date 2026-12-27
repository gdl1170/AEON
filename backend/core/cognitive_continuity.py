"""AUTONOMOUS COGNITIVE CONTINUITY — read-only coordinator over the real
stores. Does a VERIFIED self-correction become a stable, persisted,
autonomously-reused part of AEON's future behavior that keeps producing
measurably better outcomes?

This module is the highest-level LAYER of the phase chain

    SOURCE → KNOWLEDGE → EXPERIENCE → REUSE → ADAPTATION → BEHAVIOR →
    OUTCOME → SELF-CORRECTION → VERIFIED SELF-CORRECTION → PERSISTENCE →
    REUSE AFTER RESTART → IMPROVED OUTCOME → AUTONOMOUS CONTINUITY

but it is deliberately NOT a new cognitive authority:

- it consumes the existing stores (KnowledgeReuseStore, CognitiveAdaptation
  Store, ReasoningPolicyStore, BehavioralAdaptationEngine, SelfCorrectionStore,
  EvolutionContinuityStore) and ONLY READS them;
- it never writes the Knowledge Graph (KAE stays the single write authority);
- it never calls apply_learning / force_reuse / force_adaptation /
  force_behavior_change / force_evolution — reuse, learning and behavior
  change are produced by the real runtime, the coordinator only verifies that
  they happened and that they SURVIVED;
- every value is copied from a real recorded event; null stays None (NOT
  MEASURABLE), never 0 or an invented estimate.

The fundamental distinction enforced here:

    experience   ≠ learning   ≠ behavior change
    ≠ self-correction  ≠ verified self-correction
    ≠ evolution  ≠ autonomous continuity

CONTINUITY is only claimed when ALL of these real gates hold for a concept:

    experience            real before/after outcome pairs exist
    learning              a real LearningDelta was measured
    behavior_change       a real reasoning-order decision difference exists
    self_correction       the self-correction ledger is VERIFIED
    persistence           the evidence files exist and were reloaded
    restart_survival      the concept was observed again across ≥2 sessions
    autonomous_reuse      the corrected order is re-applied autonomously and
                          the corrected behavior was engaged in later runtime
    improved_outcome      a post-change outcome improves on the O₀ baseline
    repeated_outcome      ≥2 post-change improvements across ≥2 sessions

The verdict is one of:

    AUTONOMOUS CONTINUITY VERIFIED      every gate really met
    AUTONOMOUS CONTINUITY NOT VERIFIED  a gate is unmet (reason + numbers)
    PARTIAL                             self-correction verified but the
                                        persistence/reuse/outcome chain is not
                                        complete yet (exact missing gates)

Canonical events (transition-gated, real observations only):

    continuity.observed       a continuity observation was recorded
    continuity.persisted      persistence/restart gate first passed
    continuity.reused         autonomous-reuse gate first passed
    continuity.outcome        improved-outcome gate first passed
    continuity.verified       verdict transition → AUTONOMOUS CONTINUITY VERIFIED
    continuity.not_verified   verdict transition → NOT VERIFIED / PARTIAL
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
FILE_NAME = "cognitive_continuity.json"
MAX_OBSERVATIONS = 2000

# canonical events (real observations of the read-only coordinator)
EVENT_OBSERVED = "continuity.observed"
EVENT_PERSISTED = "continuity.persisted"
EVENT_REUSED = "continuity.reused"
EVENT_OUTCOME = "continuity.outcome"
EVENT_VERIFIED = "continuity.verified"
EVENT_NOT_VERIFIED = "continuity.not_verified"
CONTINUITY_EVENTS = frozenset({
    EVENT_OBSERVED, EVENT_PERSISTED, EVENT_REUSED, EVENT_OUTCOME,
    EVENT_VERIFIED, EVENT_NOT_VERIFIED,
})

VERDICT_CONTINUITY_VERIFIED = "AUTONOMOUS CONTINUITY VERIFIED"
VERDICT_CONTINUITY_NOT_VERIFIED = "AUTONOMOUS CONTINUITY NOT VERIFIED"
VERDICT_CONTINUITY_PARTIAL = "PARTIAL"

# minimum number of measured before/after outcome pairs for an experience
MIN_EVIDENCE_USES = 2
# minimum post-change improvements (across distinct sessions) for a repeated
# outcome — the same honesty bar the verified self-correction uses
MIN_REPEATED_OUTCOMES = 2

# data files that must persist (and be reloaded) for the continuity claim
PERSISTENCE_FILES = (
    "knowledge_reuse.json",
    "cognitive_adaptation.json",
    "reasoning_policy.json",
    "behavioral_adaptation.json",
    "self_correction.json",
    "cognitive_continuity.json",
)

# the nine continuity gates in canonical order
GATE_ORDER = (
    "experience", "learning", "behavior_change", "self_correction",
    "persistence", "restart_survival", "autonomous_reuse",
    "improved_outcome", "repeated_outcome",
)


def _now() -> float:
    return time.time()


def _event_id() -> str:
    return str(uuid.uuid4())[:12]


def _round4(v: Optional[float]) -> Optional[float]:
    if v is None:
        return None
    try:
        return round(float(v), 4)
    except Exception:
        return None


class CognitiveContinuityStore:
    """Read-only coordinator: verifies AUTONOMOUS CONTINUITY from real data.

    Everything is a projection of the wired stores. The ledger is append-only
    and references existing event ids — the coordinator never invents a value,
    never forces a behavior, never writes the Knowledge Graph.
    """

    def __init__(self, data_dir: Optional[str] = None,
                 event_bus: Any = None, file_name: str = FILE_NAME) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        # wired real stores (read-only consumption)
        self._reuse: Any = None
        self._adaptation: Any = None
        self._policy: Any = None
        self._behavioral: Any = None
        self._sc: Any = None
        self._continuity: Any = None
        self._identity_evolution: Any = None
        # concept -> append-only list of continuity observations
        self._ledger: Dict[str, List[Dict[str, Any]]] = {}
        # concept -> milestone event keys already fired (transition-only)
        self._milestones: Dict[str, List[str]] = {}
        # concept -> last published verdict (transition-only events)
        self._published_verdict: Dict[str, str] = {}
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

    def set_self_correction_store(self, store: Any = None) -> None:
        self._sc = store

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
                self._ledger = {
                    k: list(v) for k, v in (data.get("ledger") or {}).items()}
                self._milestones = {
                    k: [str(s) for s in v]
                    for k, v in (data.get("milestones") or {}).items()}
                self._published_verdict = {
                    k: str(v)
                    for k, v in (data.get("published_verdicts") or {}).items()}
                if self._ledger:
                    self._reloaded_from_disk = True
        except Exception:
            log.debug("cognitive_continuity: load failed", exc_info=True)

    def save(self) -> None:
        try:
            write_state_artifact(self._file, {
                "ledger": {k: v[-MAX_OBSERVATIONS:]
                           for k, v in self._ledger.items()},
                "milestones": dict(self._milestones),
                "published_verdicts": dict(self._published_verdict),
            }, ensure_ascii=False, default=str, indent=None, artifact="cognitive_continuity.json")
        except Exception:
            log.debug("cognitive_continuity: save failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ledger": {k: v[-MAX_OBSERVATIONS:]
                       for k, v in self._ledger.items()},
            "milestones": dict(self._milestones),
            "published_verdicts": dict(self._published_verdict),
        }

    @property
    def reloaded_from_disk(self) -> bool:
        return self._reloaded_from_disk

    # ── real evidence gathering ────────────────────────────────────────
    def _evidence(self, concept: str) -> Dict[str, Any]:
        """Collect ONLY real evidence from the wired stores (same honesty bar
        as the verified self-correction ledger — no fabricated value)."""
        concept = (concept or "").strip()

        # EXPERIENCE: real measured before/after outcome pairs
        outcome_events: List[Dict[str, Any]] = []
        outcomes = 0
        if self._reuse is not None:
            for e in self._reuse.use_events(concept):
                b = _round4(e.get("confidence_before"))
                a = _round4(e.get("confidence_after"))
                if b is not None and a is not None:
                    outcomes += 1
                    outcome_events.append({
                        "event_id": e.get("event_id", ""),
                        "query_id": e.get("query_id", ""),
                        "source_id": e.get("source_id", ""),
                        "stage": e.get("stage", ""),
                        "outcome_before": b,
                        "outcome_after": a,
                        "timestamp": e.get("timestamp"),
                    })

        # LEARNING: the latest real LearningDelta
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

        # ADAPTATION / BEHAVIOR: real overlay + reasoning-order decision
        adapted = False
        if self._adaptation is not None:
            adapted = self._adaptation.retrieval_priority(concept) is not None
        behavior_changed = False
        behavior_event_id = ""
        behavior_change_at: Optional[float] = None
        strategy_before: List[str] = []
        strategy_after: List[str] = []
        if self._behavioral is not None:
            changes = self._behavioral.behavior_changes(concept)
            behavior_changed = len(changes) > 0
            if changes:
                behavior_event_id = str(changes[-1].get("event_id", ""))
                strategy_before = list(changes[-1].get("default_order") or [])
                strategy_after = list(changes[-1].get("chosen_order") or [])
                ts = changes[0].get("timestamp")
                if ts is not None:
                    behavior_change_at = float(ts)
        default_order: List[str] = []
        try:
            from core.behavioral_adaptation import DEFAULT_STRATEGY_ORDER
            default_order = list(DEFAULT_STRATEGY_ORDER)
        except Exception:
            default_order = []
        # autonomous re-application: preferred_order reorders ONLY when the
        # real evidence gates hold, so a difference from the default IS the
        # behavior the router applies on every ask without any force_* call.
        autonomous_order = list(default_order)
        if self._policy is not None and hasattr(self._policy, "preferred_order"):
            pref = self._policy.preferred_order(concept)
            if pref:
                autonomous_order = list(pref)
                if pref != default_order and not strategy_after:
                    strategy_before = list(default_order)
                    strategy_after = list(pref)
                    behavior_changed = True
                if behavior_changed and not behavior_event_id:
                    decs = self._policy.decisions(concept)
                    if decs:
                        behavior_event_id = str(decs[-1].get("event_id", ""))
                        ts = decs[-1].get("timestamp")
                        if behavior_change_at is None and ts is not None:
                            behavior_change_at = float(ts)

        # SELF-CORRECTION: the verified ledger's honest verdict + evidence
        sc_verified = False
        sc_status = ""
        sc_why: Dict[str, Any] = {}
        improvement_sessions: List[str] = []
        sessions_seen = 0
        post_change_outcomes = 0
        baseline_before_change: Optional[float] = None
        improvements_after: List[float] = []
        if self._sc is not None:
            try:
                sc_why = self._sc.why_verified(concept) or {}
            except Exception:
                sc_why = {}
            sc_status = str(sc_why.get("status") or "")
            sc_verified = sc_status == "SELF-CORRECTION VERIFIED"
            improvement_sessions = list(
                getattr(self._sc, "_improvement_sessions", {}).get(concept) or [])
            sessions_seen = int(
                getattr(self._sc, "_sessions_seen", {}).get(concept, 0) or 0)
            sc_evidence: Dict[str, Any] = {}
            try:
                sc_evidence = self._sc.evidence_for_concept(concept) or {}
            except Exception:
                sc_evidence = {}
            post_change_outcomes = len(sc_evidence.get("post_change_outcomes") or [])
            baseline_before_change = _round4(
                sc_evidence.get("baseline_before_change"))
            improvements_after = [
                _round4(v) for v in sc_evidence.get("improvements_after") or []]

        # post-change reuse: the corrected behavior was engaged in LATER real
        # runtime (real knowledge.used events after the modification)
        post_change_reuse = 0
        if behavior_change_at is not None:
            for e in self._reuse.use_events(concept) if self._reuse else []:
                ts = e.get("timestamp")
                if ts is not None and float(ts) > behavior_change_at:
                    post_change_reuse += 1

        # PERSISTENCE: the continuity-relevant data files exist in this store's
        # data dir AND the self-correction ledger reports a real reload
        files_ok = all(
            os.path.exists(os.path.join(self._data_dir, f))
            for f in PERSISTENCE_FILES)
        reloaded = bool(getattr(self._sc, "reloaded_from_disk", False))

        # NEGATIVE LEARNING preserved: a real measured negative outcome pair
        # (learning_delta < 0, or the delta is tiny-but-negative and the
        # measured pair carried by the delta confirms the regression)
        negative_learning = False
        if self._adaptation is not None:
            for d in self._adaptation._learning_deltas.get(concept) or []:
                if (_round4(d.get("learning_delta")) is not None
                        and _round4(d.get("learning_delta")) < 0):
                    negative_learning = True
                    break
                for e in d.get("evidence") or []:
                    b = e.get("confidence_before")
                    a = e.get("confidence_after")
                    if (b is not None and a is not None
                            and float(a) < float(b)):
                        negative_learning = True
                        break
                if negative_learning:
                    break

        # counterfactual A/B: the pre-correction (strategy A) outcome vs the
        # best post-change (strategy B) outcome over the real outcome events
        strategy_a_outcome: Optional[float] = None
        strategy_b_outcome: Optional[float] = None
        if behavior_change_at is not None:
            pre = [o for o in outcome_events
                   if o.get("timestamp") is not None
                   and float(o["timestamp"]) <= behavior_change_at]
            post = [o for o in outcome_events
                    if o.get("timestamp") is not None
                    and float(o["timestamp"]) > behavior_change_at]
            if pre:
                strategy_a_outcome = _round4(pre[-1].get("outcome_after"))
            if post:
                strategy_b_outcome = _round4(max(
                    float(o["outcome_after"]) for o in post))

        return {
            "concept": concept,
            "outcomes": outcomes,
            "outcome_events": outcome_events,
            "learning_delta": learning_delta,
            "learned": learned,
            "learning_event_id": learning_event_id,
            "adapted": adapted,
            "behavior_changed": behavior_changed,
            "behavior_event_id": behavior_event_id,
            "behavior_change_at": behavior_change_at,
            "strategy_before": strategy_before,
            "strategy_after": strategy_after,
            "default_order": default_order,
            "autonomous_order": autonomous_order,
            "sc_verified": sc_verified,
            "sc_status": sc_status,
            "post_change_reuse": post_change_reuse,
            "post_change_outcomes": post_change_outcomes,
            "baseline_before_change": baseline_before_change,
            "improvements_after": [_round4(v) for v in improvements_after],
            "improvement_sessions": improvement_sessions,
            "sessions_seen": sessions_seen,
            "files_ok": files_ok,
            "reloaded": reloaded,
            "negative_learning": negative_learning,
            "strategy_a_outcome": strategy_a_outcome,
            "strategy_b_outcome": strategy_b_outcome,
        }

    # ── gates / verdict (honest, numeric) ──────────────────────────────
    def _gates(self, ev: Dict[str, Any]) -> Dict[str, Any]:
        outcomes = int(ev.get("outcomes") or 0)
        learned = bool(ev.get("learned"))
        behavior_changed = bool(ev.get("behavior_changed"))
        sc_verified = bool(ev.get("sc_verified"))
        files_ok = bool(ev.get("files_ok"))
        reloaded = bool(ev.get("reloaded"))
        sessions = int(ev.get("sessions_seen") or 0)
        post_change_outcomes = int(ev.get("post_change_outcomes") or 0)
        improvements_after = list(ev.get("improvements_after") or [])
        improvement_sessions = list(ev.get("improvement_sessions") or [])
        autonomous_reuse = (
            list(ev.get("autonomous_order") or [])
            != list(ev.get("default_order") or [])
            and post_change_outcomes >= 1)

        gates = {
            "experience": {
                "have": outcomes, "need": MIN_EVIDENCE_USES,
                "ok": outcomes >= MIN_EVIDENCE_USES,
                "evidence": "real before/after outcome pairs"},
            "learning": {
                "have": learned, "need": True, "ok": learned,
                "evidence": "measured LearningDelta"},
            "behavior_change": {
                "have": behavior_changed, "need": True,
                "ok": behavior_changed,
                "evidence": "recorded reasoning-order decision difference"},
            "self_correction": {
                "have": 1 if sc_verified else 0, "need": 1, "ok": sc_verified,
                "evidence": "self-correction ledger status: %s" % (
                    ev.get("sc_status") or "INSUFFICIENT EVIDENCE")},
            "persistence": {
                "have": 1 if (files_ok and reloaded) else 0, "need": 1,
                "ok": files_ok and reloaded,
                "evidence": "%d/%d data files present, reloaded=%s" % (
                    sum(1 for f in PERSISTENCE_FILES
                        if os.path.exists(os.path.join(self._data_dir, f))),
                    len(PERSISTENCE_FILES), reloaded)},
            "restart_survival": {
                "have": sessions, "need": 2,
                "ok": sessions >= 2 and post_change_outcomes >= 1,
                "evidence": "sessions_seen=%d, post-change outcomes=%d" % (
                    sessions, post_change_outcomes)},
            "autonomous_reuse": {
                "have": 1 if autonomous_reuse else 0, "need": 1,
                "ok": autonomous_reuse,
                "evidence": "preferred_order != default AND post-change "
                            "runtime reuse (no force_* call)"},
            "improved_outcome": {
                "have": len(improvements_after), "need": 1,
                "ok": len(improvements_after) >= 1,
                "evidence": "post-change outcomes improving on O₀=%s" % (
                    ev.get("baseline_before_change") or "NOT MEASURABLE")},
            "repeated_outcome": {
                "have": len(improvements_after), "need": MIN_REPEATED_OUTCOMES,
                "ok": (len(improvements_after) >= MIN_REPEATED_OUTCOMES
                       and len(improvement_sessions) >= MIN_REPEATED_OUTCOMES),
                "evidence": "improvements=%d across %d session(s)" % (
                    len(improvements_after), len(improvement_sessions))},
        }
        return gates

    def _verdict(self, ev: Dict[str, Any],
                 gates: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        gates = gates or self._gates(ev)
        missing = [name for name, g in gates.items() if not g["ok"]]
        all_ok = not missing
        if all_ok:
            verdict = VERDICT_CONTINUITY_VERIFIED
        elif bool(ev.get("sc_verified")):
            verdict = VERDICT_CONTINUITY_PARTIAL
        else:
            verdict = VERDICT_CONTINUITY_NOT_VERIFIED
        return {
            "verdict": verdict,
            "all_gates_ok": all_ok,
            "gates": gates,
            "missing_gates": missing,
            "reason": self._verdict_reason(verdict, ev, missing),
        }

    @staticmethod
    def _verdict_reason(verdict: str, ev: Dict[str, Any],
                        missing: List[str]) -> str:
        if verdict == VERDICT_CONTINUITY_VERIFIED:
            return (
                "AUTONOMOUS CONTINUITY VERIFIED: the verified self-correction "
                "persisted, survived the restart and was autonomously re-used "
                "in later runtime, producing repeated measurable improvements "
                "over the O₀ baseline — AEON was not re-instructed manually.")
        if verdict == VERDICT_CONTINUITY_PARTIAL:
            return (
                "PARTIAL: the self-correction is VERIFIED but the continuity "
                "chain is incomplete — missing gates: %s"
                % (", ".join(missing) if missing else "none"))
        return (
            "AUTONOMOUS CONTINUITY NOT VERIFIED: the chain breaks before "
            "verified self-correction — missing gates: %s"
            % (", ".join(missing) if missing else "none"))

    # ── observe (main entry, called by the live pipeline) ──────────────
    def observe(self, concept: str, meta: Optional[Dict[str, Any]] = None,
                *, trigger: str = "runtime") -> Dict[str, Any]:
        """Consume a real pipeline observation and (re)derive the continuity
        verdict from the real stores. A single call never forces continuity:
        the verdict is a pure projection of the accumulated evidence."""
        concept = (concept or "").strip()
        if not concept:
            return {"concept": "", "verdict": VERDICT_CONTINUITY_NOT_VERIFIED}
        cause = str((meta or {}).get("trigger") or trigger or "runtime")
        ev = self._evidence(concept)
        gates = self._gates(ev)
        decision = self._verdict(ev, gates)

        entry = {
            "observation_id": _event_id(),
            "event_id": str((meta or {}).get("event_id") or ""),
            "timestamp": _now(),
            "concept": concept,
            "trigger": cause,
            "source_id": str((meta or {}).get("source_id") or ""),
            "session_id": str((meta or {}).get("session_id") or ""),
            "verdict": decision["verdict"],
            "all_gates_ok": decision["all_gates_ok"],
            "missing_gates": decision["missing_gates"],
            "sc_status": ev.get("sc_status", ""),
            "outcomes": int(ev.get("outcomes") or 0),
            "learning_delta": _round4(ev.get("learning_delta")),
            "behavior_changed": bool(ev.get("behavior_changed")),
            "sessions_seen": int(ev.get("sessions_seen") or 0),
            "improvements_after": list(ev.get("improvements_after") or []),
            "strategy_a_outcome": _round4(ev.get("strategy_a_outcome")),
            "strategy_b_outcome": _round4(ev.get("strategy_b_outcome")),
            "provenance": {
                "measure": "CognitiveContinuityStore.observe",
                "source": "runtime_pipeline",
                "concept": concept,
                "learning_event_id": ev.get("learning_event_id", ""),
                "behavior_event_id": ev.get("behavior_event_id", ""),
                "reuse_event_id": (
                    (ev.get("outcome_events") or [{}])[-1].get("event_id", "")
                    if ev.get("outcome_events") else ""),
            },
        }
        self._ledger.setdefault(concept, []).append(entry)
        self._ledger[concept] = self._ledger[concept][-MAX_OBSERVATIONS:]

        # publish canonical events (real observations, transition-gated)
        self._publish_milestones(concept, ev, decision, entry)
        prev = self._published_verdict.get(concept, "")
        if prev != decision["verdict"]:
            self._publish_verdict(decision["verdict"], concept, ev, entry)
            self._published_verdict[concept] = decision["verdict"]

        self.save()
        return {
            "concept": concept,
            "trigger": trigger,
            "verdict": decision["verdict"],
            "all_gates_ok": decision["all_gates_ok"],
            "missing_gates": decision["missing_gates"],
        }

    # ── publishing ─────────────────────────────────────────────────────
    def _publish_milestones(self, concept: str, ev: Dict[str, Any],
                            decision: Dict[str, Any],
                            entry: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        fired = set(self._milestones.get(concept) or [])
        base = {
            "event_id": entry.get("observation_id", ""),
            "timestamp": entry.get("timestamp", _now()),
            "concept": concept,
            "concept_label": concept,
            "source_id": entry.get("source_id", ""),
            "session_id": entry.get("session_id", ""),
            "verdict": decision["verdict"],
            "missing_gates": decision["missing_gates"],
            "provenance": entry.get("provenance", {}),
        }
        events: List[tuple] = []
        if "observed" not in fired:
            events.append((EVENT_OBSERVED, "observed"))
        if (bool(ev.get("files_ok")) and bool(ev.get("reloaded"))
                and "persisted" not in fired):
            events.append((EVENT_PERSISTED, "persisted"))
        if (bool(decision["gates"].get("autonomous_reuse", {}).get("ok"))
                and "reused" not in fired):
            events.append((EVENT_REUSED, "reused"))
        if (bool(decision["gates"].get("improved_outcome", {}).get("ok"))
                and "outcome" not in fired):
            events.append((EVENT_OUTCOME, "outcome"))
        for event_type, key in events:
            payload = dict(base)
            payload.update({
                "event_type": event_type,
                "outcome_before": _round4(ev.get("strategy_a_outcome")),
                "outcome_after": _round4(ev.get("strategy_b_outcome")),
                "learning_delta": _round4(ev.get("learning_delta")),
                "behavior_change": bool(ev.get("behavior_changed")),
                "improvements_after": [
                    _round4(v) for v in ev.get("improvements_after") or []],
            })
            try:
                self.event_bus.publish(event_type, payload,
                                       source="cognitive_continuity")
            except Exception:
                log.debug("cognitive_continuity: milestone publish failed",
                          exc_info=True)
            fired.add(key)
        self._milestones[concept] = sorted(fired)

    def _publish_verdict(self, verdict: str, concept: str,
                         ev: Dict[str, Any],
                         entry: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        event_type = (
            EVENT_VERIFIED if verdict == VERDICT_CONTINUITY_VERIFIED
            else EVENT_NOT_VERIFIED)
        try:
            self.event_bus.publish(
                event_type,
                {
                    "event_id": entry.get("observation_id", ""),
                    "timestamp": entry.get("timestamp", _now()),
                    "event_type": event_type,
                    "concept": concept,
                    "concept_label": concept,
                    "source_id": entry.get("source_id", ""),
                    "session_id": entry.get("session_id", ""),
                    "previous_state": VERDICT_CONTINUITY_NOT_VERIFIED,
                    "new_state": verdict,
                    "verdict": verdict,
                    "missing_gates": entry.get("missing_gates", []),
                    "sc_status": ev.get("sc_status", ""),
                    "learning_delta": _round4(ev.get("learning_delta")),
                    "behavior_change": bool(ev.get("behavior_changed")),
                    "improvements_after": [
                        _round4(v) for v in ev.get("improvements_after") or []],
                    "provenance": entry.get("provenance", {}),
                },
                source="cognitive_continuity")
        except Exception:
            log.debug("cognitive_continuity: verdict publish failed",
                      exc_info=True)

    # ── queries (read-only views over the real ledger) ─────────────────
    def state(self) -> Dict[str, Any]:
        concepts = sorted(self._ledger.keys())
        observations = []
        for c in concepts:
            observations.extend(self._ledger[c])
        observations.sort(key=lambda o: o.get("timestamp") or 0, reverse=True)
        verdicts = []
        for c in concepts:
            dec = self.verification(c)
            verdicts.append({
                "concept": c,
                "verdict": dec["verdict"],
                "missing_gates": dec["missing_gates"],
                "sc_status": dec.get("sc_status", ""),
            })
        return {
            "concepts": concepts,
            "total_observations": len(observations),
            "verified": sum(1 for v in verdicts
                            if v["verdict"] == VERDICT_CONTINUITY_VERIFIED),
            "partial": sum(1 for v in verdicts
                           if v["verdict"] == VERDICT_CONTINUITY_PARTIAL),
            "not_verified": sum(1 for v in verdicts
                                if v["verdict"] == VERDICT_CONTINUITY_NOT_VERIFIED),
            "verdicts": verdicts,
            "reloaded_from_disk": self._reloaded_from_disk,
            "saved_at": _now(),
        }

    def observations(self, concept: str) -> List[Dict[str, Any]]:
        return list(self._ledger.get((concept or "").strip(), []))

    def verification(self, concept: str) -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        gates = self._gates(ev)
        decision = self._verdict(ev, gates)
        return {
            "concept": concept,
            "verdict": decision["verdict"],
            "all_gates_ok": decision["all_gates_ok"],
            "missing_gates": decision["missing_gates"],
            "reason": decision["reason"],
            "gates": gates,
            "sc_status": ev.get("sc_status", ""),
            "sc_verified": bool(ev.get("sc_verified")),
        }

    def why(self, concept: str) -> Dict[str, Any]:
        """WHY IS CONTINUITY VERIFIED? — gate-by-gate HAVE/NEED/GAP."""
        v = self.verification(concept)
        return {
            "concept": concept,
            "verdict": v["verdict"],
            "reason": v["reason"],
            "gates": v["gates"],
            "missing_gates": v["missing_gates"],
            "sc_status": v["sc_status"],
            "evidence": self._evidence(concept),
        }

    def timeline(self, concept: str) -> Dict[str, Any]:
        """The 13-step real cognitive history SOURCE → … → CONTINUITY."""
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        v = self.verification(concept)
        g = v["gates"]
        eps = self._sc.episodes(concept) if self._sc else []
        latest = sorted(eps, key=lambda e: e.get("timestamp") or 0)[-1] \
            if eps else {}
        steps: List[Dict[str, Any]] = []
        # the canonical event that produced the latest evidence
        last_obs = (self._ledger.get(concept) or [{}])[-1]

        def step(name: str, detail: str, ok: bool, *,
                 status: str = "", observed: Any = None,
                 required: str = "", evidence: str = "",
                 event_id: str = "", timestamp: Any = None,
                 provenance: str = "") -> None:
            steps.append({
                "step": name,
                "detail": detail,
                "ok": ok,
                # per-node transparency: status + what was measured vs needed
                "status": status or ("VERIFIED" if ok else "NOT VERIFIED"),
                "observed": observed,
                "required": required,
                "evidence": evidence or detail,
                "event_id": event_id,
                "timestamp": timestamp,
                "provenance": provenance,
            })

        # SOURCE → KNOWLEDGE (real: a concept exists in the KG with provenance)
        kg_node = False
        if self._adaptation is not None:
            kg_node = self._adaptation._kg_node(concept) is not None
        step("SOURCE → KNOWLEDGE",
             "concept in KG: %s" % kg_node, kg_node,
             status="VERIFIED" if kg_node else "FAILED",
             observed=bool(kg_node), required="concept exists in KG",
             evidence="knowledge_graph node present",
             provenance="knowledge_acquisition_engine (KAE, sole KG authority)")
        step("EXPERIENCE",
             "measured outcomes: %d (≥%d needed)" % (
                 int(ev.get("outcomes") or 0), MIN_EVIDENCE_USES),
             g["experience"]["ok"],
             status=("VERIFIED" if g["experience"]["ok"]
                     else "NOT ENOUGH EVIDENCE"),
             observed=int(ev.get("outcomes") or 0),
             required="≥%d" % MIN_EVIDENCE_USES,
             evidence=g["experience"]["evidence"],
             provenance="knowledge_reuse.use_events (real before/after pairs)")
        step("REUSE",
             "knowledge.used events: %d" % len(ev.get("outcome_events") or []),
             int(ev.get("outcomes") or 0) >= 1,
             status=("VERIFIED" if int(ev.get("outcomes") or 0) >= 1
                     else "NOT ENOUGH EVIDENCE"),
             observed=len(ev.get("outcome_events") or []),
             required="≥1",
             evidence="real knowledge.used events with measured outcome",
             event_id=(ev.get("outcome_events") or [{}])[-1].get("event_id", "")
             if ev.get("outcome_events") else "",
             timestamp=(ev.get("outcome_events") or [{}])[-1].get("timestamp")
             if ev.get("outcome_events") else None,
             provenance="knowledge_reuse store")
        step("LEARNING",
             "Δ %s" % ev.get("learning_delta")
             if ev.get("learning_delta") is not None
             else "NO MEASURED Δ (reuse ≠ learning)",
             bool(ev.get("learned")),
             status=("VERIFIED" if bool(ev.get("learned"))
                     else ("NOT MEASURABLE"
                           if ev.get("learning_delta") is None
                           else "NOT VERIFIED")),
             observed=ev.get("learning_delta") if ev.get("learning_delta")
             is not None else "None",
             required="measured Δ≠None",
             evidence="latest cognitive_adaptation LearningDelta",
             event_id=ev.get("learning_event_id", ""),
             provenance="cognitive_adaptation.learning_deltas")
        step("ADAPTATION",
             "overlay adapted" if ev.get("adapted") else "NOT ADAPTED",
             bool(ev.get("adapted")),
             status="VERIFIED" if ev.get("adapted") else "NOT VERIFIED",
             observed=bool(ev.get("adapted")), required="retrieval_priority set",
             evidence="cognitive_adaptation overlay",
             provenance="cognitive_adaptation.retrieval_priority")
        step("BEHAVIOR",
             "ORDER CHANGED → %s" % (" > ".join(ev.get("strategy_after") or [])
                                     if ev.get("strategy_after")
                                     else "default")
             if ev.get("behavior_changed")
             else "NO ORDER CHANGE (policy equals default)",
             bool(ev.get("behavior_changed")),
             status="VERIFIED" if ev.get("behavior_changed") else "NOT VERIFIED",
             observed=bool(ev.get("behavior_changed")),
             required="preferred_order != default",
             evidence="reasoning_policy order decision (conservative gate)",
             event_id=ev.get("behavior_event_id", ""),
             timestamp=ev.get("behavior_change_at"),
             provenance="behavioral_adaptation.behavior_changes")
        step("OUTCOME",
             "O₁=%s (after)" % ev.get("strategy_b_outcome")
             if ev.get("strategy_b_outcome") is not None
             else "NOT MEASURABLE",
             ev.get("strategy_b_outcome") is not None,
             status=("VERIFIED" if ev.get("strategy_b_outcome") is not None
                     else "NOT MEASURABLE"),
             observed=ev.get("strategy_b_outcome")
             if ev.get("strategy_b_outcome") is not None else "None",
             required="measured outcome after change",
             evidence="post-change outcome event (real, no fabrication)",
             provenance="behavioral_adaptation outcome ledger")
        step("SELF-CORRECTION",
             ev.get("sc_status") or "INSUFFICIENT EVIDENCE",
             bool(ev.get("sc_verified")),
             status=("VERIFIED" if ev.get("sc_verified")
                     else ("NOT MEASURABLE"
                           if not ev.get("sc_status")
                           else "NOT VERIFIED")),
             observed=ev.get("sc_status") or "None",
             required="SELF-CORRECTION VERIFIED",
             evidence="self_correction ledger status",
             provenance="self_correction.why_verified")
        step("VERIFIED SELF-CORRECTION",
             "SELF-CORRECTION VERIFIED" if ev.get("sc_verified")
             else "not verified — continuity cannot start from an unverified "
                  "correction",
             bool(ev.get("sc_verified")),
             status="VERIFIED" if ev.get("sc_verified") else "NOT VERIFIED",
             observed=bool(ev.get("sc_verified")),
             required="all self-correction gates ok",
             evidence="SC verified only when every SC gate holds (honest)",
             provenance="self_correction verification ledger")
        files_now = sum(1 for f in PERSISTENCE_FILES
                        if os.path.exists(os.path.join(self._data_dir, f)))
        step("PERSISTENCE",
             "%d/%d data files, reloaded=%s" % (
                 files_now, len(PERSISTENCE_FILES), ev.get("reloaded")),
             g["persistence"]["ok"],
             status="VERIFIED" if g["persistence"]["ok"] else "NOT VERIFIED",
             observed={"files": files_now, "reloaded": bool(ev.get("reloaded"))},
             required="%d/%d files + reloaded=True" % (
                 len(PERSISTENCE_FILES), len(PERSISTENCE_FILES)),
             evidence=g["persistence"]["evidence"],
             provenance="cognitive_continuity data files + self_correction.reloaded")
        step("REUSE AFTER RESTART",
             "sessions_seen=%d, post-change reuse=%d" % (
                 int(ev.get("sessions_seen") or 0),
                 int(ev.get("post_change_reuse") or 0)),
             g["restart_survival"]["ok"],
             status=("VERIFIED" if g["restart_survival"]["ok"]
                     else "NOT ENOUGH EVIDENCE"),
             observed={"sessions_seen": int(ev.get("sessions_seen") or 0),
                       "post_change_reuse": int(
                           ev.get("post_change_reuse") or 0)},
             required="sessions_seen≥2 AND post-change reuse≥1",
             evidence=g["restart_survival"]["evidence"],
             provenance="self_correction sessions_seen + knowledge_reuse")
        step("IMPROVED OUTCOME",
             "Δ O₁→O₂: %s → %s (over O₀=%s)" % (
                 ev.get("strategy_a_outcome"), ev.get("strategy_b_outcome"),
                 ev.get("baseline_before_change") or "NOT MEASURABLE")
             if ev.get("strategy_b_outcome") is not None
             else "NOT MEASURABLE",
             g["improved_outcome"]["ok"],
             status=("VERIFIED" if g["improved_outcome"]["ok"]
                     else ("NOT MEASURABLE"
                           if ev.get("strategy_b_outcome") is None
                           else "NOT ENOUGH EVIDENCE")),
             observed={"improvements_after": list(
                 ev.get("improvements_after") or []),
                 "baseline_before_change": ev.get("baseline_before_change")},
             required="≥1 improvement over O₀ baseline",
             evidence=g["improved_outcome"]["evidence"],
             provenance="self_correction evidence_for_concept")
        step("AUTONOMOUS CONTINUITY",
             v["verdict"], v["all_gates_ok"],
             status="VERIFIED" if v["all_gates_ok"] else "NOT VERIFIED",
             observed=v["verdict"], required="all gates ok",
             evidence="; ".join(v["missing_gates"]) if v["missing_gates"]
             else "all 9 gates hold",
             event_id=last_obs.get("event_id", ""),
             timestamp=last_obs.get("timestamp"),
             provenance="CognitiveContinuityStore._gates/_verdict (pure projection)")
        return {
            "concept": concept,
            "steps": steps,
            "verdict": v["verdict"],
            "missing_gates": v["missing_gates"],
            "correction_episode_id": latest.get("correction_episode_id", ""),
            "sc_status": ev.get("sc_status", ""),
        }

    def outcomes(self, concept: str) -> Dict[str, Any]:
        """Real before/after/delta per measured outcome, with provenance."""
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        items = []
        for o in ev.get("outcome_events") or []:
            b = o.get("outcome_before")
            a = o.get("outcome_after")
            items.append({
                "event_id": o.get("event_id", ""),
                "query_id": o.get("query_id", ""),
                "source_id": o.get("source_id", ""),
                "stage": o.get("stage", ""),
                "before": _round4(b),
                "after": _round4(a),
                "delta": _round4(float(a) - float(b)) if b is not None
                and a is not None else None,
                "success": b is not None and a is not None and a > b,
                "failure": b is not None and a is not None and a < b,
                "timestamp": o.get("timestamp"),
            })
        return {
            "concept": concept,
            "measured": len(items),
            "outcomes": items,
            "strategy_a_outcome": _round4(ev.get("strategy_a_outcome")),
            "strategy_b_outcome": _round4(ev.get("strategy_b_outcome")),
            "counterfactual": (
                "IMPROVEMENT MEASURED"
                if (ev.get("strategy_a_outcome") is not None
                    and ev.get("strategy_b_outcome") is not None
                    and float(ev.get("strategy_b_outcome") or 0)
                    > float(ev.get("strategy_a_outcome") or 0))
                else "NOT MEASURABLE"),
        }

    # ── metrics (only what is really measurable) ───────────────────────
    def metrics(self) -> Dict[str, Any]:
        """EC / PS / AR / OI / RS / CC — every metric carries its source,
        calculation and the evidence it is derived from; unmeasurable metrics
        are None with an explicit reason (never an invented estimate)."""
        concepts = sorted(self._ledger.keys())
        if not concepts:
            base = {
                "value": None, "source": "cognitive_continuity",
                "calculation": "no continuity observation exists yet",
                "evidence": "empty ledger", "reason": "no concept observed",
            }
            return {
                "concepts": 0,
                "EC": dict(base, name="EC", label="Evidence Continuity"),
                "PS": dict(base, name="PS", label="Persistence Survival"),
                "AR": dict(base, name="AR", label="Autonomous Reuse"),
                "OI": dict(base, name="OI", label="Outcome Improvement"),
                "RS": dict(base, name="RS", label="Repeated Stability"),
                "CC": dict(base, name="CC", label="Cognitive Continuity"),
                "note": "All continuity metrics derive from real recorded "
                        "observations; unmeasurable = None, never 0.",
            }

        def _gate_ok(concept: str, gate: str) -> bool:
            ev = self._evidence(concept)
            return bool(self._gates(ev).get(gate, {}).get("ok"))

        with_reuse_outcomes = sum(
            1 for c in concepts if int(self._evidence(c).get("outcomes") or 0) >= 1)
        verified_sc = sum(1 for c in concepts
                          if bool(self._evidence(c).get("sc_verified")))
        ps_ok = sum(1 for c in concepts if _gate_ok(c, "persistence"))
        ar_ok = sum(1 for c in concepts if _gate_ok(c, "autonomous_reuse"))
        rs_ok = sum(1 for c in concepts if _gate_ok(c, "repeated_outcome"))
        cc_ok = sum(1 for c in concepts
                    if self.verification(c)["verdict"]
                    == VERDICT_CONTINUITY_VERIFIED)
        # OI: mean measured post-change improvement over O₀ (only concepts with
        # real improvements); None when nothing is measurable
        all_improvements: List[float] = []
        for c in concepts:
            all_improvements.extend(
                _round4(v) for v in self._evidence(c).get("improvements_after") or []
                if v is not None)
        oi = None
        if all_improvements:
            oi = round(sum(all_improvements) / len(all_improvements), 4)

        def frac(num: int, den: int, none_reason: str) -> Optional[float]:
            if den <= 0:
                return None
            return round(num / den, 4)

        return {
            "concepts": len(concepts),
            "EC": {
                "name": "EC", "label": "Evidence Continuity",
                "value": frac(verified_sc, with_reuse_outcomes, "no reuse outcomes"),
                "source": "knowledge_reuse + self_correction",
                "calculation": "verified self-corrections / concepts with "
                               "measured reuse outcomes",
                "evidence": "verified_sc=%d, with_reuse_outcomes=%d" % (
                    verified_sc, with_reuse_outcomes),
                "reason": "None when no concept has measured reuse outcomes",
            },
            "PS": {
                "name": "PS", "label": "Persistence Survival",
                "value": frac(ps_ok, verified_sc, "no verified corrections"),
                "source": "data files + self_correction.reloaded_from_disk",
                "calculation": "concepts with persistence gate ok / verified "
                               "self-corrections",
                "evidence": "persisted=%d, verified_sc=%d" % (ps_ok, verified_sc),
                "reason": "None when no verified correction exists",
            },
            "AR": {
                "name": "AR", "label": "Autonomous Reuse",
                "value": frac(ar_ok, verified_sc, "no verified corrections"),
                "source": "reasoning_policy.preferred_order + knowledge_reuse",
                "calculation": "concepts with autonomous-reuse gate ok / "
                               "verified self-corrections",
                "evidence": "autonomous_reuse=%d, verified_sc=%d" % (ar_ok, verified_sc),
                "reason": "None when no verified correction exists",
            },
            "OI": {
                "name": "OI", "label": "Outcome Improvement",
                "value": oi,
                "source": "self_correction.evidence_for_concept",
                "calculation": "mean of post-change improvements over O₀ "
                               "(measured pairs only)",
                "evidence": "measured improvements: %s" % all_improvements,
                "reason": "None when no post-change improvement is measurable",
            },
            "RS": {
                "name": "RS", "label": "Repeated Stability",
                "value": frac(rs_ok, verified_sc, "no verified corrections"),
                "source": "self_correction improvements_after + sessions",
                "calculation": "concepts with repeated-outcome gate ok / "
                               "verified self-corrections",
                "evidence": "repeated=%d, verified_sc=%d" % (rs_ok, verified_sc),
                "reason": "None when no verified correction exists",
            },
            "CC": {
                "name": "CC", "label": "Cognitive Continuity",
                "value": frac(cc_ok, len(concepts), "no concepts observed"),
                "source": "CognitiveContinuityStore.verification",
                "calculation": "concepts with AUTONOMOUS CONTINUITY VERIFIED "
                               "/ total observed concepts",
                "evidence": "continuity_verified=%d, concepts=%d" % (
                    cc_ok, len(concepts)),
                "reason": "None when no concept was observed",
            },
            "note": "All continuity metrics derive from real recorded "
                    "observations; unmeasurable = None, never 0.",
        }

    def reset(self) -> None:
        self._ledger = {}
        self._milestones = {}
        self._published_verdict = {}
        self._reloaded_from_disk = False
        self.save()

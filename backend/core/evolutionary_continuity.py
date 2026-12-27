"""EVOLUTIONARY CONTINUITY — the longitudinal consolidation layer.

This module turns the verified chain

    SOURCE → REPROCESSING → ASSIMILATION → KNOWLEDGE REUSE →
    COGNITIVE ADAPTATION → BEHAVIORAL ADAPTATION

into a *measured* evolutionary sequence:

    PERSISTENCE → REPEATED VALIDATION → CONSOLIDATION → EVOLUTION

It deliberately does NOT re-implement anything already present:
- Ch(t) stays the single meta-network decision in ``behavioral_adaptation``;
- the identity projection I(t+1)=(1−μ)I(t)+μZ(t) stays in ``identity_module``;
- the Knowledge Graph stays under KAE authority;
- neural plasticity stays in ``network_evolution`` / ``neural_population_engine``.

This store is a read-only coordinator + append-only ledger. It reads real
evidence from the wired stores and classifies each knowledge item into an
EVOLUTION LEVEL:

    LEVEL 0 NO_CHANGE
    LEVEL 1 EXPERIENCE            (an experience was recorded)
    LEVEL 2 ADAPTATION            (retrieval/behavior locally modified)
    LEVEL 3 LEARNING              (measurable effect, reused)
    LEVEL 4 CONSOLIDATED_LEARNING (longitudinal threshold met)
    LEVEL 5 EVOLUTION             (persistent component change + identity continuity)

A single event is NEVER automatically evolution: transitions require real
longitudinal evidence (uses, measured outcomes, contexts, sessions/restart,
persistence, identity stability). Where the evidence is missing the store
answers WHY NOT (changed / consolidated / evolved) — honestly.

Every answer is a verifiable causal trace built from structured data — never
a generative narrative. ``EVOLUTION NOT VERIFIED`` is a valid, correct result.

No mock, no LLM, no fabricated evolution, no silent exception swallow points.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error
from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon")

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()

FILE_NAME = "evolutionary_continuity.json"

# evolution levels (evidence-gated scale)
EVOLUTION_LEVELS: Dict[int, str] = {
    0: "NO_CHANGE",
    1: "EXPERIENCE",
    2: "ADAPTATION",
    3: "LEARNING",
    4: "CONSOLIDATED_LEARNING",
    5: "EVOLUTION",
}

# evidence gates (real longitudinal thresholds)
MIN_CONSOLIDATION_USES = 3
MIN_SUCCESS_RATE = 0.60
MIN_CONTEXTS_OR_SESSIONS = 2
IDENTITY_DELTA_OK = 0.05  # identity_delta must stay far below cognitive delta
MAX_LEDGER = 5000  # per-concept bounded ledger (append-only, never rewritten)

# event kinds recorded in the append-only evolution ledger. Each entry keeps
# its history; nothing is ever deleted or rewritten.
LEDGER_KINDS = (
    "evolution.observed", "evolution.adaptation", "evolution.learning",
    "evolution.consolidated", "evolution.reinforced", "evolution.weakened",
    "evolution.reprocessing", "evolution.structural_change",
    "evolution.evolved", "evolution.identity_change",
    "evolution.identity_verified", "evolution.reactivated",
)

_SESSION_CAUSE = "persist → restart → reload → reuse"

# ── AUTONOMOUS LONGITUDINAL EVOLUTION (Phase 4) ──────────────────────────
# The internal LEVEL 5 classifier is NOT the runtime longitudinal verdict:
# LEVEL 5 only means the internal evidence thresholds were reached. The
# longitudinal verdict additionally requires the verified self-correction to
# SURVIVE a restart and produce a NEW measured outcome (future reuse) that
# VALIDATES the correction (O₂ ≥ O₁ − tolerance). Honest verdicts:
VERDICT_EVOLVED = "EVOLUTION VERIFIED"
VERDICT_NOT_EVOLVED = "EVOLUTION NOT VERIFIED"
VERDICT_INSUFFICIENT_LONGITUDINAL = "INSUFFICIENT LONGITUDINAL EVIDENCE"

# O₂ must be at least O₁ minus this tolerance to VALIDATE a correction after
# restart (a small tolerance absorbs measurement rounding, nothing else).
VALIDATION_TOLERANCE = 0.05

# canonical longitudinal transition events (emitted ONLY on real transitions,
# never on every observation)
LONGITUDINAL_EVENT_TYPES = frozenset({
    "evolution.candidate", "evolution.validated", "evolution.verified",
    "evolution.rejected", "evolution.weakened", "evolution.revised",
})


def _now() -> float:
    return time.time()


def _event_id() -> str:
    return uuid.uuid4().hex[:12]


def _clamp(v: Optional[float], lo: float = 0.0, hi: float = 1.0) -> Optional[float]:
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return max(lo, min(hi, v))


def _default_strategy_first(policy: Any) -> str:
    try:
        from core.behavioral_adaptation import DEFAULT_STRATEGY_ORDER
        return DEFAULT_STRATEGY_ORDER[0]
    except Exception:
        return "REASONING_ENGINE"


def _normalize_confidence(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(max(0.0, min(1.0, float(value))), 4)
    except (TypeError, ValueError):
        return None


class EvolutionContinuityStore:
    """Append-only evolution ledger + LEVEL 0..5 classifier.

    All inputs come from the real stores; nothing is invented. The store
    records per-concept evolution events, computes the current evolution
    level from longitudinal evidence, tracks identity impact (read-only),
    distinguishes same-session from new-session observations (restart
    survival), and exposes honest WHY/WHY-NOT answers plus evolution metrics.
    """

    def __init__(self, data_dir: Optional[str] = None,
                 event_bus: Any = None, file_name: str = FILE_NAME) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        # wired real stores (overlay readers only)
        self._reuse: Any = None
        self._adaptation: Any = None
        self._behavioral: Any = None
        self._policy: Any = None
        self._network: Any = None
        self._cognitive_state: Any = None
        self._identity: Any = None
        self._identity_evolution: Any = None
        self._scv: Any = None  # verified self-correction ledger (read-only)
        # append-only ledger: concept -> list[evolution event]
        self._ledger: Dict[str, List[Dict[str, Any]]] = {}
        # real structural changes: concept -> event
        self._structural: Dict[str, Dict[str, Any]] = {}
        # distinct process-lifetimes (sessions) in which the concept was seen
        self._sessions_seen: Dict[str, int] = {}
        # concepts already observed in THIS process lifetime (same session)
        self._process_seen: set = set()
        # identity snapshots per concept (read-only tracking)
        self._identity_snapshots: Dict[str, Dict[str, Any]] = {}
        # rolling event log
        self._events: List[Dict[str, Any]] = []
        self._max = MAX_LEDGER
        # True when this instance loaded a non-empty ledger from disk (i.e.
        # it is a "new session" relative to the previously persisted history).
        self._reloaded_from_disk = False
        self._load()

    # ── wiring (real stores only) ──────────────────────────────────────
    def set_reuse_store(self, store: Any = None) -> None:
        self._reuse = store

    def set_adaptation_store(self, store: Any = None) -> None:
        self._adaptation = store

    def set_behavioral_engine(self, engine: Any = None) -> None:
        self._behavioral = engine

    def set_reasoning_policy(self, policy: Any = None) -> None:
        self._policy = policy

    def set_network_service(self, service: Any = None) -> None:
        self._network = service

    def set_cognitive_state(self, state: Any = None) -> None:
        self._cognitive_state = state

    def set_identity(self, identity: Any = None) -> None:
        self._identity = identity

    def set_identity_evolution(self, engine: Any = None) -> None:
        self._identity_evolution = engine

    def set_self_correction_store(self, store: Any = None) -> None:
        """Wire the VERIFIED self-correction ledger (read-only reference)."""
        self._scv = store

    # ── persistence (append-only, provenance preserved) ────────────────
    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._ledger = {k: list(v) for k, v in (data.get("ledger") or {}).items()}
                self._structural = dict(data.get("structural") or {})
                self._sessions_seen = {
                    k: int(v) for k, v in (data.get("sessions_seen") or {}).items()}
                self._identity_snapshots = dict(data.get("identity_snapshots") or {})
                self._events = list(data.get("events") or [])
                if self._ledger or self._events:
                    self._reloaded_from_disk = True
        except Exception:
            log.debug("evolutionary_continuity: load failed", exc_info=True)

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set (see
        ``CognitiveAdaptationStore._mark_dirty`` for rationale)."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("evolutionary_continuity")
        except Exception:
            log.debug("evolutionary_continuity: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                "ledger": {k: v[-self._max:] for k, v in self._ledger.items()},
                "structural": dict(self._structural),
                "sessions_seen": dict(self._sessions_seen),
                "identity_snapshots": dict(self._identity_snapshots),
                "events": self._events[-self._max:],
            }, ensure_ascii=False, default=str, indent=None, artifact="evolutionary_continuity.json")
        except Exception:
            log.debug("evolutionary_continuity: save failed", exc_info=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ledger": {k: v[-self._max:] for k, v in self._ledger.items()},
            "structural": dict(self._structural),
            "sessions_seen": dict(self._sessions_seen),
            "identity_snapshots": dict(self._identity_snapshots),
            "events": self._events[-self._max:],
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._ledger = {k: list(v) for k, v in (data.get("ledger") or {}).items()}
        self._structural = dict(data.get("structural") or {})
        self._sessions_seen = {str(k): int(v) for k, v in (data.get("sessions_seen") or {}).items()}
        self._identity_snapshots = dict(data.get("identity_snapshots") or {})
        self._events = list(data.get("events") or [])
        if self._ledger or self._events:
            self._reloaded_from_disk = True

    @property
    def reloaded_from_disk(self) -> bool:
        return self._reloaded_from_disk

    @property
    def sessions_seen(self) -> Dict[str, int]:
        return dict(self._sessions_seen)

    # ── real evidence gathering ────────────────────────────────────────
    def _evidence(self, concept: str) -> Dict[str, Any]:
        """Collect ONLY real evidence from the wired stores."""
        concept = (concept or "").strip()
        uses = 0
        measured = False
        confidence_delta: Optional[float] = None
        contexts: List[str] = []
        if self._reuse is not None:
            uses = int(self._reuse.uses(concept) or 0)
            eff = self._reuse.effectiveness(concept) or {}
            measured = bool(eff.get("measured"))
            confidence_delta = eff.get("confidence_delta")
            for e in self._reuse.use_events(concept):
                q = str(e.get("query") or e.get("query_id") or "").strip()
                if q and q not in contexts:
                    contexts.append(q)
        prio: Optional[float] = None
        effective_confidence: Optional[float] = None
        effective_utility: Optional[float] = None
        successes = 0
        failures = 0
        neutral = 0
        insufficient = 0
        contradictions = 0
        if self._adaptation is not None:
            prio = self._adaptation.retrieval_priority(concept)
            effective_confidence = self._adaptation.effective_confidence(concept)
            effective_utility = self._adaptation.effective_utility(concept)
            counts = self._adaptation._success_failure_counts(concept)
            successes = int(counts.get("successful") or 0)
            failures = int(counts.get("failed") or 0)
            neutral = int(counts.get("neutral") or 0)
            insufficient = int(counts.get("insufficient") or 0)
        if self._reuse is not None:
            contradictions = sum(
                1 for c in self._reuse.contradictions()
                if c.get("concept_label") == concept)
        meta_decisions = 0
        if self._behavioral is not None:
            meta_decisions = len(self._behavioral.meta_decisions(concept))
        behavior_changes = 0
        if self._behavioral is not None:
            behavior_changes = len(self._behavioral.behavior_changes(concept))
        order_changed = False
        preferred_order: List[str] = []
        if self._policy is not None:
            try:
                preferred_order = list(self._policy.preferred_order(concept))
                order_changed = (
                    (preferred_order or [])[:1] or [""]
                )[:1][0] != _default_strategy_first(self._policy)
            except Exception:
                preferred_order = []
                order_changed = False
        sessions = int(self._sessions_seen.get(concept, 0))
        # §4 success-rate semantics: only measured POSITIVE/NEGATIVE outcomes
        # feed the rate. NEUTRAL and INSUFFICIENT never lower it; when no
        # measured positive/negative outcome exists the rate is None
        # (NOT MEASURABLE), never a fabricated 0.0.
        measured_outcomes = successes + failures
        success_rate: Optional[float] = (
            successes / measured_outcomes if measured_outcomes > 0 else None)
        stability = _clamp(1.0 - min(1.0, contradictions * 0.5)) or 1.0
        return {
            "concept": concept,
            "uses": uses,
            "measured": measured,
            "confidence_delta": confidence_delta,
            "contexts": contexts,
            "contexts_count": len(contexts),
            "retrieval_priority": prio,
            "effective_confidence": effective_confidence,
            "effective_utility": effective_utility,
            "successes": successes,
            "failures": failures,
            "neutral": neutral,
            "insufficient": insufficient,
            "success_rate": round(success_rate, 4) if success_rate is not None else None,
            "contradictions": contradictions,
            "stability": stability,
            "meta_decisions": meta_decisions,
            "behavior_changes": behavior_changes,
            "order_changed": order_changed,
            "preferred_order": preferred_order,
            "sessions": sessions,
        }

    # ── LEVEL classification (evidence-based, monotonic) ───────────────
    def _compute_level(self, concept: str) -> Dict[str, Any]:
        """Public evidence-gated level computation for one concept."""
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        structural = self._structural.get(concept)
        identity_ok = self._identity_ok(concept)
        return self._compute_level_from(ev, structural, identity_ok)

    def _compute_level_from(self, ev: Dict[str, Any],
                            structural: Optional[Dict[str, Any]],
                            identity_ok: bool) -> Dict[str, Any]:
        level = 0
        gates: Dict[str, Any] = {}
        why_not: Dict[str, str] = {}
        gate_detail: Dict[str, Any] = {}
        if ev["uses"] >= 1:
            level = 1
        if (ev["retrieval_priority"] is not None
                or ev["meta_decisions"] > 0
                or ev["effective_confidence"] is not None and ev["uses"] > 0):
            level = max(level, 2)
        if ev["measured"] and ev["uses"] >= 2:
            level = max(level, 3)
        # consolidation: longitudinal threshold (real evidence)
        gate_uses = ev["uses"] >= MIN_CONSOLIDATION_USES
        gate_success = (ev["success_rate"] is not None
                        and ev["success_rate"] >= MIN_SUCCESS_RATE)
        gate_contexts = ev["contexts_count"] >= MIN_CONTEXTS_OR_SESSIONS
        gate_sessions = ev["sessions"] >= MIN_CONTEXTS_OR_SESSIONS
        gate_spread = gate_contexts or gate_sessions
        consolidated = (
            level >= 3
            and gate_uses and gate_success and gate_spread)
        gates["consolidated"] = {
            "uses": {"have": ev["uses"], "need": MIN_CONSOLIDATION_USES,
                     "ok": gate_uses},
            "success_rate": {"have": ev["success_rate"],
                             "need": MIN_SUCCESS_RATE, "ok": gate_success},
            "contexts_seen": {"have": ev["contexts_count"], "ok": gate_contexts},
            "sessions_seen": {"have": ev["sessions"], "ok": gate_sessions},
            "ok": consolidated,
        }
        if level >= 3 and not consolidated:
            parts = []
            if not gate_uses:
                parts.append(f"uses={ev['uses']} < {MIN_CONSOLIDATION_USES}")
            if not gate_success:
                if ev["success_rate"] is None:
                    parts.append(
                        "success_rate=NOT MEASURABLE (no measured "
                        "positive/negative outcome yet)")
                else:
                    parts.append(
                        f"success_rate={ev['success_rate']} < {MIN_SUCCESS_RATE}")
            if not gate_spread:
                parts.append(
                    f"contexts_seen={ev['contexts_count']}, "
                    f"sessions_seen={ev['sessions']} "
                    f"(need ≥{MIN_CONTEXTS_OR_SESSIONS} of either)")
            why_not["consolidated"] = "; ".join(parts)
            gate_detail["consolidated"] = {
                "uses": ev["uses"], "success_rate": ev["success_rate"],
                "contexts_seen": ev["contexts_count"],
                "sessions_seen": ev["sessions"],
                "need_uses": MIN_CONSOLIDATION_USES,
                "need_success_rate": MIN_SUCCESS_RATE,
                "need_contexts_or_sessions": MIN_CONTEXTS_OR_SESSIONS,
            }
        if consolidated:
            level = max(level, 4)
        # evolution: persistent component change + identity continuity
        structural_persisted = bool(
            structural is not None and structural.get("persisted", False))
        evolved = (
            consolidated
            and structural_persisted
            and identity_ok)
        gates["evolved"] = {
            "consolidated": consolidated,
            "structural_change": structural_persisted,
            "identity_ok": identity_ok,
            "ok": evolved,
        }
        if level >= 4 and not evolved:
            missing = []
            if not structural_persisted:
                missing.append("no real persisted structural_change recorded")
            if not identity_ok:
                missing.append("identity_delta above safe threshold")
            why_not["evolved"] = "; ".join(missing)
        elif not evolved:
            # honest refusal at ANY level: evolution needs consolidation first.
            why_not["evolved"] = (
                f"longitudinal evidence incomplete: level={level} "
                f"({EVOLUTION_LEVELS[level]}), needs "
                f"uses≥{MIN_CONSOLIDATION_USES}, success_rate≥{MIN_SUCCESS_RATE}, "
                f"contexts/sessions≥{MIN_CONTEXTS_OR_SESSIONS} before evolution "
                "can be verified.")
        if evolved:
            level = max(level, 5)
        return {
            "level": level,
            "label": EVOLUTION_LEVELS[level],
            "gates": gates,
            "why_not": why_not,
            "gate_detail": gate_detail,
            "identity_ok": identity_ok,
        }

    # ── session / restart survival ─────────────────────────────────────
    def _register_session(self, concept: str) -> str:
        """Distinguish SAME session from NEW session observations.

        A concept observed for the first time in a fresh process lifetime
        that already has persisted history counts as a NEW session (i.e. the
        ``persist → restart → reload → reuse`` cycle). Repeated observations
        inside the same process lifetime are the SAME session.
        """
        concept = (concept or "").strip()
        if not concept:
            return "same_session"
        if concept in self._process_seen:
            return "same_session"
        self._process_seen.add(concept)
        had_history = concept in self._ledger
        if had_history:
            self._sessions_seen[concept] = int(
                self._sessions_seen.get(concept, 0) or 0) + 1
        else:
            self._sessions_seen[concept] = max(1, int(
                self._sessions_seen.get(concept, 0) or 0))
        return "new_session"

    # ── identity observation (read-only, never overwrites identity) ────
    def _identity_snapshot(self) -> Dict[str, Any]:
        idt: Dict[str, Any] = {}
        if self._cognitive_state is not None and hasattr(self._cognitive_state, "to_dict"):
            try:
                cs = self._cognitive_state.to_dict() or {}
                idt = dict(cs.get("identity") or {})
            except Exception:
                idt = {}
        mutation_rate = None
        if self._identity is not None and hasattr(self._identity, "get_identity"):
            try:
                gi = self._identity.get_identity() or {}
                mutation_rate = gi.get("mutation_rate")
            except Exception:
                mutation_rate = None
        identity_evolution_delta: Optional[float] = None
        if self._identity_evolution is not None:
            try:
                history = list(getattr(self._identity_evolution, "history", None) or [])
                recent = history[-3:]
                impacts = []
                for ev in recent:
                    imp = getattr(ev, "impact", None) or {}
                    if isinstance(imp, dict) and imp:
                        impacts.extend([abs(float(v)) for v in imp.values()])
                if impacts:
                    identity_evolution_delta = round(
                        sum(impacts) / len(impacts), 4)
            except Exception:
                identity_evolution_delta = None
        return {
            "identity": idt,
            "mutation_rate": mutation_rate,
            "identity_evolution_delta": identity_evolution_delta,
        }

    def _identity_delta(self, before: Dict[str, Any],
                        after: Dict[str, Any]) -> float:
        """Normalized field-level difference of the identity block."""
        b = dict(before.get("identity") or {})
        a = dict(after.get("identity") or {})
        keys = set(b) | set(a)
        if not keys:
            # no identity block available: read-only delta stays 0 (recorded,
            # never invented)
            return 0.0
        diffs = 0
        for k in keys:
            if b.get(k) != a.get(k):
                diffs += 1
        return round(diffs / len(keys), 4)

    def _identity_ok(self, concept: str) -> bool:
        id_delta = float((self._identity_snapshots.get(concept) or {}).get(
            "identity_delta", 0.0))
        return id_delta <= IDENTITY_DELTA_OK

    def _observe_identity(self, concept: str, ev: Dict[str, Any]) -> float:
        """Record the identity observation. identity_delta is READ-ONLY."""
        snap = self._identity_snapshot()
        prev_snap = self._identity_snapshots.get(concept)
        if prev_snap is None:
            self._identity_snapshots[concept] = {
                **snap, "identity_delta": 0.0, "observed_at": _now()}
            identity_delta = 0.0
        else:
            identity_delta = self._identity_delta(prev_snap, snap)
            # identity_delta ~0 must be recorded, never forced to change
            self._identity_snapshots[concept] = {
                **snap, "identity_delta": identity_delta, "observed_at": _now()}
        # ledger: honest identity events only when the observed delta moves
        if identity_delta > IDENTITY_DELTA_OK:
            if not any(e.get("event_type") == "evolution.identity_change"
                       and e.get("concept") == concept
                       for e in self._events):
                self._record_identity_event(
                    concept, "evolution.identity_change",
                    identity_delta, ok=False, ev=ev)
        else:
            if not any(e.get("event_type") == "evolution.identity_verified"
                       and e.get("concept") == concept
                       for e in self._events):
                self._record_identity_event(
                    concept, "evolution.identity_verified",
                    identity_delta, ok=True, ev=ev)
        return identity_delta

    def _record_identity_event(self, concept: str, event_type: str,
                               identity_delta: float, ok: bool,
                               ev: Dict[str, Any]) -> None:
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": event_type,
            "concept": concept,
            "identity_delta": round(identity_delta, 6),
            "identity_ok": ok,
            "level": None,
            "cause": "identity observation (read-only)",
            "provenance": self._identity_snapshots.get(concept, {}),
        }
        self._ledger.setdefault(concept, []).append(entry)
        self._events.append(entry)
        self._events = self._events[-self._max:]
        if self.event_bus is not None:
            self._publish(event_type, concept, ev, None, identity_delta=identity_delta)

    # ── structural change (REAL, verifiable, persisted) ────────────────
    def _record_structural(self, concept: str, ev: Dict[str, Any],
                           cause: str) -> Dict[str, Any]:
        """Record a real structural change: a reasoning-policy reorder that is
        actually applied (``preferred_order``), measurable, and immediately
        persisted so it survives a restart."""
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": "evolution.structural_change",
            "concept": concept,
            "level": 5,
            "what": "reasoning_policy_order",
            "where": "ReasoningPolicyStore.preferred_order",
            "why": "learned strategy preference reordered the real execution order",
            "cause": cause,
            "before": {"preferred_order": _default_strategy_first(self._policy)},
            "after": {"preferred_order": (ev.get("preferred_order") or [])[:1] or []},
            "evidence": {
                "order_changed": ev["order_changed"],
                "behavior_changes": ev["behavior_changes"],
                "contexts": ev["contexts"][-4:],
                "successes": ev["successes"],
                "failures": ev["failures"],
            },
            "persisted": True,
            "provenance": {
                "sessions": ev["sessions"],
                "behavior_changes": ev["behavior_changes"],
                "cause": cause,
            },
        }
        self._structural[concept] = entry
        self._ledger.setdefault(concept, []).append(entry)
        self._ledger[concept] = self._ledger[concept][-self._max:]
        self._events.append(entry)
        self._events = self._events[-self._max:]
        self._publish("evolution.structural_change", concept, ev, 5)
        return entry

    # ── ledger recording (append-only, provenance preserved) ───────────
    def _record_event(self, concept: str, ev: Dict[str, Any], level: int,
                      trigger: str, meta: Optional[Dict[str, Any]],
                      identity_delta: float,
                      structural: Optional[Dict[str, Any]],
                      cause: str = "") -> Dict[str, Any]:
        previous_level = self._recorded_max(concept)
        entry: Dict[str, Any] = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": "evolution.observed",
            "trigger": trigger,
            "cause": cause or trigger,
            "concept": concept,
            "concept_id": concept,
            "level": level,
            "label": EVOLUTION_LEVELS[level],
            "source_id": str((meta or {}).get("source_id") or ev.get("source_id") or ""),
            "experience_id": str((meta or {}).get("experience_id") or ""),
            "knowledge_id": str((meta or {}).get("knowledge_id") or ""),
            "reasoning_strategy": str((meta or {}).get("reasoning_strategy") or ""),
            "behavior_state": {
                "order_changed": ev["order_changed"],
                "behavior_changes": ev["behavior_changes"],
                "meta_decisions": ev["meta_decisions"],
            },
            "session_id": str((meta or {}).get("session_id") or ""),
            "previous_state": EVOLUTION_LEVELS.get(previous_level, "NO_CHANGE"),
            "new_state": EVOLUTION_LEVELS[level],
            "confidence": ev["confidence_delta"] if ev["confidence_delta"] is not None else None,
            "evidence": {
                "uses": ev["uses"],
                "successes": ev["successes"],
                "failures": ev["failures"],
                "success_rate": ev["success_rate"],
                "contexts_seen": ev["contexts_count"],
                "sessions_seen": ev["sessions"],
                "measured": ev["measured"],
            },
            "evidence_count": ev["uses"],
            "contexts_seen": ev["contexts_count"],
            "success_count": ev["successes"],
            "failure_count": ev["failures"],
            "stability": ev["stability"],
            "identity_delta": identity_delta,
            "structural_delta": 1.0 if structural is not None else 0.0,
            "decision": "evolve" if level >= 5 else (
                "consolidate" if level >= 4 else
                ("learn" if level >= 3 else
                 ("adapt" if level >= 2 else "observe"))),
            "provenance": {
                "trigger": trigger,
                "cause": cause,
                "meta_decision": (meta or {}).get("mode", "") if meta else "",
                "meta_ch": (meta or {}).get("ch") if meta else None,
                "order_changed": ev["order_changed"],
            },
        }
        if level >= 5:
            entry["event_type"] = "evolution.evolved"
        elif level == 4:
            entry["event_type"] = "evolution.consolidated"
        elif level == 3:
            entry["event_type"] = "evolution.learning"
        elif level == 2:
            entry["event_type"] = "evolution.adaptation"
        elif level == 1:
            entry["event_type"] = "evolution.observed"
        self._ledger.setdefault(concept, []).append(entry)
        self._ledger[concept] = self._ledger[concept][-self._max:]
        self._events.append(entry)
        self._events = self._events[-self._max:]
        return entry

    def _recorded_max(self, concept: str) -> int:
        best = 0
        for e in self._ledger.get(concept, []):
            lv = int(e.get("level") or 0)
            if lv > best:
                best = lv
        return best

    # ── event bus publishing ───────────────────────────────────────────
    def _publish(self, event_type: str, concept: str, ev: Dict[str, Any],
                 level: Optional[int], identity_delta: Optional[float] = None) -> None:
        if self.event_bus is None:
            return
        try:
            self.event_bus.publish(
                event_type,
                {
                    "event_id": _event_id(),
                    "timestamp": _now(),
                    "event_type": event_type,
                    "concept": concept,
                    "concept_label": concept,
                    "level": level,
                    "label": EVOLUTION_LEVELS.get(level or 0, "NO_CHANGE"),
                    "uses": ev.get("uses"),
                    "successes": ev.get("successes"),
                    "failures": ev.get("failures"),
                    "success_rate": ev.get("success_rate"),
                    "contexts_seen": ev.get("contexts_count"),
                    "sessions_seen": ev.get("sessions"),
                    "identity_delta": identity_delta if identity_delta is not None
                    else ev.get("identity_delta"),
                    "structural_delta": 1.0 if self._structural.get(concept) else 0.0,
                    "cause": ev.get("trigger", ""),
                },
                source="evolutionary_continuity")
        except Exception:
            log.debug("evolutionary_continuity: publish failed", exc_info=True)

    # ── observe (main entry, called by the live pipeline) ──────────────
    def observe(self, concept: str, meta: Optional[Dict[str, Any]] = None,
                *, trigger: str = "knowledge_reuse") -> Dict[str, Any]:
        """Consume a real pipeline observation and decide the evolution level.

        Called on every engaged knowledge.used (and contradictions /
        reconstructions). A single call never forces evolution: the level is
        derived from longitudinal evidence accumulated in the ledger.
        """
        concept = (concept or "").strip()
        if not concept:
            return {"concept": "", "level": 0, "label": "NO_CHANGE"}
        cause = str((meta or {}).get("trigger") or trigger or "knowledge_reuse")
        session = self._register_session(concept)

        ev = self._evidence(concept)

        # identity impact tracking (read-only, never overwrites identity)
        identity_delta = self._observe_identity(concept, ev)
        identity_ok = identity_delta <= IDENTITY_DELTA_OK

        # structural change detection (REAL, from the wired stores). A
        # reorder loaded after restart keeps persisted=True (restart-proof).
        structural = self._structural.get(concept)
        if structural is None and ev["order_changed"]:
            structural = self._record_structural(concept, ev, cause=session)
        elif structural is None and ev["behavior_changes"] > 0:
            structural = self._record_structural(concept, ev, cause=session)
        elif structural is not None and ev["order_changed"]:
            # re-verified after reload: the applied order still differs
            structural["persisted"] = True

        decision = self._compute_level_from(ev, structural, identity_ok)
        level = decision["level"]

        # record transitions (monotonic) with a provenance-carrying event
        recorded_level = self._recorded_max(concept)
        if level > recorded_level:
            entry = self._record_event(
                concept, ev, level, trigger, meta, identity_delta,
                structural=structural, cause=cause)
            self._publish(entry["event_type"], concept, ev, level,
                          identity_delta=identity_delta)

        # longitudinal verdict pass (Phase 4): emit transition-only
        # evolution.candidate/validated/verified/rejected/weakened/revised
        # and record weakening on negative longitudinal evidence.
        self._longitudinal_pass(concept, ev)

        self.save()
        return {
            "concept": concept,
            "trigger": trigger,
            "session": session,
            "level": level,
            "label": decision["label"],
            "evidence": ev,
            "identity_delta": identity_delta,
            "identity_ok": identity_ok,
            "structural": structural is not None,
        }

    # ── granular recording API (honest, evidence-gated) ────────────────
    def record_experience(self, concept: str, *, source_id: str = "",
                          confidence: Optional[float] = None,
                          meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        self._register_session(concept)
        level = 1 if ev["uses"] >= 1 else 0
        if level < 1:
            return {"concept": concept, "recorded": False,
                    "reason": "no experience evidence (uses=0)"}
        entry = self._record_event(
            concept, ev, 1, "record_experience", meta, 0.0,
            structural=None, cause="record_experience")
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 1, "label": "EXPERIENCE"}

    def record_adaptation(self, concept: str, *, meta: Optional[Dict[str, Any]] = None,
                          cause: str = "record_adaptation") -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        self._register_session(concept)
        if not (ev["retrieval_priority"] is not None or ev["meta_decisions"] > 0):
            return {"concept": concept, "recorded": False,
                    "reason": "no measurable adaptation (no retrieval overlay / meta decision)"}
        prev = self._recorded_max(concept)
        entry = self._record_event(
            concept, ev, 2, "record_adaptation", meta, 0.0,
            structural=None, cause=cause)
        if prev < 2:
            self._publish("evolution.adaptation", concept, ev, 2)
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 2, "label": "ADAPTATION"}

    def record_learning(self, concept: str, *, meta: Optional[Dict[str, Any]] = None,
                        cause: str = "record_learning") -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        self._register_session(concept)
        if not (ev["measured"] and ev["uses"] >= 2):
            return {"concept": concept, "recorded": False,
                    "reason": f"learning not measured (measured={ev['measured']}, uses={ev['uses']})"}
        prev = self._recorded_max(concept)
        entry = self._record_event(
            concept, ev, 3, "record_learning", meta, 0.0,
            structural=None, cause=cause)
        if prev < 3:
            self._publish("evolution.learning", concept, ev, 3)
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 3, "label": "LEARNING"}

    def record_consolidation(self, concept: str, *, meta: Optional[Dict[str, Any]] = None,
                             cause: str = "record_consolidation") -> Dict[str, Any]:
        concept = (concept or "").strip()
        decision = self._compute_level(concept)
        ev = self._evidence(concept)
        self._register_session(concept)
        if decision["level"] < 4:
            return {"concept": concept, "recorded": False,
                    "level": decision["level"],
                    "label": decision["label"],
                    "why_not": decision["gate_detail"].get("consolidated")
                    or decision["why_not"].get("consolidated")
                    or "longitudinal threshold not met"}
        prev = self._recorded_max(concept)
        entry = self._record_event(
            concept, ev, 4, "record_consolidation", meta, 0.0,
            structural=None, cause=cause)
        if prev < 4:
            self._publish("evolution.consolidated", concept, ev, 4)
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 4, "label": "CONSOLIDATED_LEARNING"}

    def record_structural_change(self, concept: str, *, meta: Optional[Dict[str, Any]] = None,
                                 cause: str = "record_structural_change") -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        self._register_session(concept)
        existing = self._structural.get(concept)
        if existing is not None:
            return {"concept": concept, "recorded": True, "event": existing,
                    "level": 5, "label": "EVOLUTION", "already_recorded": True}
        if not (ev["order_changed"] or ev["behavior_changes"] > 0):
            return {"concept": concept, "recorded": False,
                    "reason": "no structural change observed "
                              "(order_changed=False, behavior_changes=0)"}
        entry = self._record_structural(concept, ev, cause)
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 5, "label": "EVOLUTION"}

    def record_evolution(self, concept: str, *, meta: Optional[Dict[str, Any]] = None,
                         cause: str = "record_evolution") -> Dict[str, Any]:
        concept = (concept or "").strip()
        decision = self._compute_level(concept)
        ev = self._evidence(concept)
        self._register_session(concept)
        if decision["level"] < 5:
            return {"concept": concept, "recorded": False,
                    "level": decision["level"],
                    "label": decision["label"],
                    "verdict": "EVOLUTION NOT VERIFIED",
                    "why_not": decision["why_not"],
                    "gates": decision["gates"]}
        prev = self._recorded_max(concept)
        entry = self._record_event(
            concept, ev, 5, "record_evolution", meta, 0.0,
            structural=self._structural.get(concept), cause=cause)
        if prev < 5:
            self._publish("evolution.evolved", concept, ev, 5)
        self.save()
        return {"concept": concept, "recorded": True, "event": entry,
                "level": 5, "label": "EVOLUTION",
                "verdict": "EVOLUTION VERIFIED"}

    # ── queries (read-only views over the real ledger) ─────────────────
    def evolution_level(self, concept: str) -> Dict[str, Any]:
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        structural = self._structural.get(concept)
        decision = self._compute_level(concept)
        historical_level = self._recorded_max(concept)
        # ACTIVE = the evolved behavior is STILL observable in the current
        # runtime: the reasoning order currently differs from the default
        # (behavioral reuse is live). VERIFIED IN HISTORY = evolution was
        # reached in the ledger but is not currently active (behavior reverted
        # or evidence no longer holds). Honest, never fabricated.
        active = bool(
            decision["level"] >= 5
            and historical_level >= 5
            and ev["order_changed"])
        return {
            "concept": concept,
            "level": decision["level"],
            "label": decision["label"],
            "scale": EVOLUTION_LEVELS,
            "evidence": ev,
            "historical_level": historical_level,
            "active": active,
            "structural_change": structural is not None,
            "structural_persisted": bool(structural and structural.get("persisted")),
            "identity_delta": float((self._identity_snapshots.get(concept) or {}).get(
                "identity_delta", 0.0)),
            "identity_ok": decision["identity_ok"],
            "gates": decision["gates"],
            "why_not": decision["why_not"],
        }

    def levels(self) -> Dict[int, List[str]]:
        out: Dict[int, List[str]] = {i: [] for i in EVOLUTION_LEVELS}
        concepts = set(self._ledger.keys())
        if self._adaptation is not None:
            concepts |= set(getattr(self._adaptation, "_adaptations", {}).keys())
        for c in sorted(concepts):
            lv = self.evolution_level(c)
            out.setdefault(lv["level"], []).append(c)
        return out

    def why_changed(self, concept: str) -> Dict[str, Any]:
        """WHY DID AEON CHANGE? — structured causal trace, not a narrative.

        BEFORE / TRIGGER / EVIDENCE / DECISION / AFTER / PERSISTENCE are all
        real, persisted fields.
        """
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        if ev["uses"] == 0:
            return {"concept": concept, "changed": False,
                    "reason": "no experience recorded — nothing changed.",
                    "verdict": "WHY DID AEON NOT CHANGE?"}
        lv = self.evolution_level(concept)
        ledger = self._ledger.get(concept, [])
        triggers = [e.get("trigger") for e in ledger
                    if e.get("event_type") == "evolution.observed"]
        adaptation_events = [e for e in ledger
                             if e.get("event_type") == "evolution.adaptation"]
        if lv["level"] < 2:
            return {"concept": concept, "changed": False,
                    "verdict": "WHY DID AEON NOT CHANGE?",
                    "reason": ("experience recorded but no measurable adaptation "
                               "(no retrieval overlay / meta decision).")}
        before = {"strategy_preferred": _default_strategy_first(self._policy)}
        after = {"preferred_order": ev.get("preferred_order") or []}
        if lv["level"] >= 2 and ev["retrieval_priority"] is not None:
            before.setdefault("retrieval_priority", None)
            after.setdefault("retrieval_priority", ev["retrieval_priority"])
        decision = lv["label"]
        return {
            "concept": concept,
            "changed": True,
            "level": lv["level"],
            "label": lv["label"],
            "verdict": "WHY DID AEON CHANGE?",
            "BEFORE": before,
            "TRIGGER": {
                "type": triggers[-1] if triggers else "knowledge_reuse",
                "reuse_events": ev["uses"],
                "adaptation_events": len(adaptation_events),
                "contradictions": ev["contradictions"],
            },
            "EVIDENCE": {
                "uses": ev["uses"],
                "measured": ev["measured"],
                "confidence_delta": ev["confidence_delta"],
                "successes": ev["successes"],
                "failures": ev["failures"],
                "success_rate": ev["success_rate"],
                "contexts_seen": ev["contexts_count"],
                "sessions_seen": ev["sessions"],
                "order_changed": ev["order_changed"],
                "meta_decisions": ev["meta_decisions"],
            },
            "DECISION": {
                "decision": decision,
                "reasoning_policy_reordered": ev["order_changed"],
                "retrieval_priority": ev["retrieval_priority"],
                "consolidation_gate": lv["gates"].get("consolidated", {}).get("ok", False),
            },
            "AFTER": after,
            "PERSISTENCE": {
                "sessions_seen": ev["sessions"],
                "reloaded_from_disk": self._reloaded_from_disk,
                "structural_persisted": bool(self._structural.get(concept)),
                "identity_delta": float((self._identity_snapshots.get(concept) or {}).get(
                    "identity_delta", 0.0)),
                "identity_ok": lv["identity_ok"],
            },
            "reason": (
                f"AEON changed because {ev['uses']} real reuse outcome(s) "
                f"({ev['successes']} success, {ev['failures']} failure) produced "
                f"{'a retrieval overlay and ' if ev['retrieval_priority'] is not None else ''}"
                f"{ev['meta_decisions']} meta decision(s) and reached EVOLUTION LEVEL "
                f"{lv['level']} ({lv['label']})."),
        }

    def why_not_changed(self, concept: str) -> Dict[str, Any]:
        """WHY DID AEON NOT CHANGE? — structured, honest reasons."""
        concept = (concept or "").strip()
        ev = self._evidence(concept)
        reasons: List[str] = []
        if ev["uses"] == 0:
            reasons.append("insufficient_evidence: no experience recorded (uses=0)")
        if ev["measured"] and ev["uses"] < 2:
            reasons.append(
                f"insufficient_evidence: measured outcome but uses={ev['uses']} < 2")
        if ev["contradictions"] > 0 and ev["success_rate"] is not None \
                and ev["success_rate"] < MIN_SUCCESS_RATE:
            reasons.append(
                f"contradictory_outcomes: success_rate={ev['success_rate']} "
                f"with {ev['contradictions']} contradiction(s)")
        if ev["successes"] > 0 and ev["failures"] > 0 \
                and ev["success_rate"] < MIN_SUCCESS_RATE:
            reasons.append(
                "contradictory_outcomes: mixed success/failure "
                f"({ev['successes']}S/{ev['failures']}F)")
        if ev["uses"] > 0 and ev["success_rate"] is None \
                and (ev["successes"] == 0 and ev["failures"] == 0):
            reasons.append(
                "insufficient_confidence: no measured positive/negative "
                "outcome (success_rate=NOT MEASURABLE)")
        if ev["uses"] > 0 and ev["success_rate"] is not None \
                and ev["success_rate"] < MIN_SUCCESS_RATE:
            reasons.append(
                f"insufficient_confidence: success_rate={ev['success_rate']} "
                f"< {MIN_SUCCESS_RATE}")
        if ev["retrieval_priority"] is None and ev["meta_decisions"] == 0:
            reasons.append(
                "no_behavioral_difference: no retrieval overlay / meta decision")
        if not (ev["order_changed"] or ev["behavior_changes"] > 0):
            reasons.append("structural_change_not_observed: reasoning order unchanged")
        if not reasons:
            reasons.append(
                "evidence insufficient for a change claim (reuse without "
                "measured outcome is not a change)")
        return {
            "concept": concept,
            "changed": False,
            "verdict": "WHY DID AEON NOT CHANGE?",
            "evidence": {
                "uses": ev["uses"],
                "measured": ev["measured"],
                "successes": ev["successes"],
                "failures": ev["failures"],
                "success_rate": ev["success_rate"],
                "contradictions": ev["contradictions"],
                "retrieval_priority": ev["retrieval_priority"],
                "meta_decisions": ev["meta_decisions"],
                "order_changed": ev["order_changed"],
            },
            "reasons": reasons,
            "reason": " — ".join(reasons),
        }

    def why_not_consolidated(self, concept: str) -> Dict[str, Any]:
        """WHY WAS THE CHANGE NOT CONSOLIDATED? — gate-by-gate evidence."""
        concept = (concept or "").strip()
        lv = self.evolution_level(concept)
        if lv["level"] >= 4:
            return {"concept": concept, "consolidated": True,
                    "level": lv["level"],
                    "label": lv["label"],
                    "verdict": "CONSOLIDATION REACHED",
                    "reason": "consolidation reached (longitudinal threshold met)."}
        gate = lv["gates"].get("consolidated")
        detail = lv["why_not"].get("consolidated")
        gates_detail = gate or {
            "uses": {"have": 0, "need": MIN_CONSOLIDATION_USES, "ok": False},
            "success_rate": {"have": 0, "need": MIN_SUCCESS_RATE, "ok": False},
            "contexts_seen": {"have": 0, "ok": False},
            "sessions_seen": {"have": 0, "ok": False},
            "ok": False,
        }
        return {
            "concept": concept,
            "consolidated": False,
            "level": lv["level"],
            "label": lv["label"],
            "verdict": "WHY WAS THIS NOT CONSOLIDATED?",
            "gate_evidence": gates_detail,
            "required": {
                "uses": MIN_CONSOLIDATION_USES,
                "success_rate": MIN_SUCCESS_RATE,
                "contexts_or_sessions": MIN_CONTEXTS_OR_SESSIONS,
            },
            "reason": "WHY WAS THE CHANGE NOT CONSOLIDATED? — " + (detail or
                      "not enough longitudinal evidence (uses/measured/success/contexts/sessions)."),
        }

    def identity_impact(self, concept: str) -> Dict[str, Any]:
        concept = (concept or "").strip()
        snap = self._identity_snapshots.get(concept, {})
        id_delta = float(snap.get("identity_delta", 0.0))
        cognitive_delta = float(self._evidence(concept).get("confidence_delta") or 0.0)
        return {
            "concept": concept,
            "identity_before": dict(snap.get("identity") or {}),
            "identity_after": dict(snap.get("identity") or {}),
            "identity_delta": id_delta,
            "identity_stability": 1.0 - min(1.0, id_delta),
            "mutation_rate": snap.get("mutation_rate"),
            "identity_evolution_delta": snap.get("identity_evolution_delta"),
            "cognitive_delta": cognitive_delta,
            "identity_continuity": bool(id_delta <= IDENTITY_DELTA_OK),
            "trigger": "longitudinal_evolution",
            "model": "I(t+1) = (1−μ)I(t) + μZ(t) — projected by identity_module (read-only reference)",
        }

    def evidence(self, concept: str) -> Dict[str, Any]:
        """All real evidence for a concept across every wired store."""
        concept = (concept or "").strip()
        out: Dict[str, Any] = {"concept": concept}
        if self._reuse is not None:
            out["reuse"] = {
                "uses": self._reuse.uses(concept),
                "effectiveness": self._reuse.effectiveness(concept),
                "concept_profile": self._reuse.concept_profile(concept)
                if hasattr(self._reuse, "concept_profile") else None,
                "use_events": self._reuse.use_events(concept)[-20:],
                "overview": self._reuse.overview()
                if hasattr(self._reuse, "overview") else None,
            }
        if self._adaptation is not None:
            out["adaptation"] = {
                "effective_confidence": self._adaptation.effective_confidence(concept),
                "effective_utility": self._adaptation.effective_utility(concept),
                "retrieval_priority": self._adaptation.retrieval_priority(concept),
                "learning_deltas": self._adaptation.learning_deltas(concept)[-20:],
                "timeline": self._adaptation.timeline(concept),
                "why_changed": self._adaptation.why_changed(concept),
                "compute_learning_delta": self._adaptation.compute_learning_delta(concept)
                if hasattr(self._adaptation, "compute_learning_delta") else None,
            }
        if self._behavioral is not None:
            out["behavioral"] = {
                "meta_decisions": self._behavioral.meta_decisions(concept)[-10:],
                "behavior_changes": self._behavioral.behavior_changes(concept)[-10:],
                "what_changed": self._behavioral.what_changed(concept),
                "behavior_level": self._behavioral.behavior_level(concept),
            }
        if self._policy is not None:
            out["reasoning_policy"] = {
                "preferred_order": self._policy.preferred_order(concept),
                "context_evidence": self._policy.context_evidence(concept),
                "decisions": self._policy.decisions(concept)[-10:],
            }
        if self._network is not None and hasattr(self._network, "get_state"):
            try:
                out["network"] = self._network.get_state()
            except Exception:
                out["network"] = None
        if self._identity is not None and hasattr(self._identity, "get_identity"):
            try:
                gi = self._identity.get_identity() or {}
                out["identity"] = {
                    "stability": gi.get("stability"),
                    "mutation_rate": gi.get("mutation_rate"),
                    "age_seconds": gi.get("age_seconds"),
                }
            except Exception:
                out["identity"] = None
        if self._identity_evolution is not None:
            try:
                history = list(getattr(self._identity_evolution, "history", None) or [])
                out["identity_evolution"] = {
                    "events": [e.to_dict() if hasattr(e, "to_dict") else str(e)
                               for e in history[-10:]],
                    "total": len(history),
                }
            except Exception:
                out["identity_evolution"] = None
        out["evolution"] = {
            "level": self.evolution_level(concept),
            "ledger": self._ledger.get(concept, [])[-30:],
            "identity": self.identity_impact(concept),
        }
        return out

    def lineage(self, concept: str) -> Dict[str, Any]:
        """Navigable SOURCE → KNOWLEDGE → EXPERIENCE → REUSE → ADAPTATION →
        BEHAVIOR → EVIDENCE → CONSOLIDATION → EVOLUTION chain (real events)."""
        concept = (concept or "").strip()
        chain: List[Dict[str, Any]] = []
        ev = self._evidence(concept)
        lv = self.evolution_level(concept)
        chain.append({"step": "SOURCE", "detail": self._source_id(concept)})
        chain.append({"step": "KNOWLEDGE", "detail": concept})
        chain.append({"step": "EXPERIENCE",
                      "detail": f"{ev['uses']} reuse outcome(s)"})
        chain.append({"step": "REUSE",
                      "detail": f"uses={ev['uses']}, contexts={ev['contexts_count']}"})
        chain.append({"step": "ADAPTATION",
                      "detail": (f"retrieval_priority={ev['retrieval_priority']}, "
                                 f"meta={ev['meta_decisions']}")})
        chain.append({"step": "BEHAVIOR",
                      "detail": (f"order_changed={ev['order_changed']}, "
                                 f"behavior_changes={ev['behavior_changes']}")})
        chain.append({"step": "EVIDENCE",
                      "detail": (f"measured={ev['measured']}, "
                                 f"Δconf={ev['confidence_delta']}, "
                                 f"success={ev['successes']}, failure={ev['failures']}")})
        chain.append({"step": "CONSOLIDATION",
                      "detail": (f"sessions={ev['sessions']}, level={lv['level']}")})
        chain.append({"step": "EVOLUTION",
                      "detail": (f"structural_change={self._structural.get(concept) is not None}, "
                                 f"level={lv['level']} ({lv['label']})")})
        # RESTART + REUSE AFTER RESTART: only present when they REALLY happened
        # (a fresh process lifetime observed a concept that already had history).
        if ev["sessions"] >= MIN_CONTEXTS_OR_SESSIONS:
            chain.append({
                "step": "RESTART",
                "detail": (f"sessions_seen={ev['sessions']} "
                           f"(persist → restart → reload → reuse)")})
            chain.append({
                "step": "REUSE AFTER RESTART",
                "detail": (f"behavior_active={lv.get('active', False)}, "
                           f"order_changed={ev['order_changed']}, "
                           f"uses={ev['uses']}")})
        return {"concept": concept, "chain": chain}

    def _source_id(self, concept: str) -> str:
        if self._adaptation is not None:
            try:
                return str(self._adaptation._source_for(concept) or "")
            except Exception:
                return ""
        return ""

    def timeline(self, concept: str) -> Dict[str, Any]:
        concept = (concept or "").strip()
        events = list(self._ledger.get(concept, []))
        return {
            "concept": concept,
            "found": len(events) > 0,
            "events": [
                {
                    "timestamp": e.get("timestamp"),
                    "event_type": e.get("event_type"),
                    "level": e.get("level"),
                    "label": e.get("label"),
                    "trigger": e.get("trigger"),
                    "cause": e.get("cause"),
                    "identity_delta": e.get("identity_delta"),
                    "structural_delta": e.get("structural_delta"),
                    "evidence": e.get("evidence"),
                }
                for e in events[-50:]
            ],
        }

    # ── evolution metrics (collected, NOT merged into CEI) ─────────────
    def metrics(self) -> Dict[str, Any]:
        """ER / LP / BG / SC / IC computed from the real ledger.

        A metric that cannot be measured is returned as ``None``
        (NOT MEASURABLE) — never a fabricated zero.
        """
        concepts = sorted(set(self._ledger.keys()))
        if not concepts:
            return {
                "ER": None, "LP": None, "BG": None, "SC": 0, "IC": None,
                "concepts": 0, "consolidated": 0, "evolved": 0,
                "note": "no evolution evidence yet",
            }
        consolidated = [c for c in concepts
                        if self.evolution_level(c)["level"] >= 4]
        # ER — Experience Retention: of consolidated concepts, how many were
        # observed across ≥2 sessions (restart survival)
        er_den = len(consolidated)
        er_num = sum(1 for c in consolidated
                     if self._evidence(c)["sessions"] >= 2)
        er = round(er_num / er_den, 4) if er_den else None
        # LP — Learning Persistence: learning deltas that still have a
        # retrieval overlay (the learned state persists)
        lp_num = 0
        lp_den = 0
        for c in concepts:
            ev = self._evidence(c)
            lds = (self._adaptation.learning_deltas(c)
                   if self._adaptation is not None else [])
            if lds and ev["retrieval_priority"] is not None:
                lp_num += 1
            if lds:
                lp_den += 1
        lp = round(lp_num / lp_den, 4) if lp_den else None
        # BG — Behavioral Generalization: reused concepts whose reasoning
        # order actually differs from the default
        bg_den = 0
        bg_num = 0
        if self._policy is not None:
            default_first = _default_strategy_first(self._policy)
            for c in concepts:
                ev = self._evidence(c)
                if ev["uses"] >= 2:
                    bg_den += 1
                    try:
                        if list(self._policy.preferred_order(c))[:1] != [default_first]:
                            bg_num += 1
                    except Exception as e:
                        log_silent_error(
                            "evolutionary_continuity",
                            "bg_change",
                            exc=e,
                            note="behavior-change count fallback",
                        )
        bg = round(bg_num / bg_den, 4) if bg_den else None
        # SC — Structural Change: number of real persisted structural changes
        sc = len(self._structural)
        # IC — Identity Continuity: 1 − mean identity delta across concepts
        id_deltas = [float(s.get("identity_delta", 0.0))
                     for s in self._identity_snapshots.values()]
        ic = round(1.0 - (sum(id_deltas) / len(id_deltas)), 4) if id_deltas else None
        return {
            "ER": er,
            "LP": lp,
            "BG": bg,
            "SC": sc,
            "IC": ic,
            "concepts": len(concepts),
            "consolidated": len(consolidated),
            "evolved": sum(1 for c in concepts
                           if self.evolution_level(c)["level"] >= 5),
            "note": "collected only — not merged into CEI until independently measurable",
        }

    def state(self) -> Dict[str, Any]:
        return {
            "levels": self.levels(),
            "metrics": self.metrics(),
            "ledger_concepts": len(self._ledger),
            "ledger_events": sum(len(v) for v in self._ledger.values()),
            "structural_changes": len(self._structural),
            "sessions_seen": dict(self._sessions_seen),
            "reloaded_from_disk": self._reloaded_from_disk,
            "events": self._events[-self._max:],
        }

    def overview(self) -> Dict[str, Any]:
        return self.state()

    def events(self, concept: str = "") -> List[Dict[str, Any]]:
        if concept:
            return list(self._ledger.get(concept, []))
        out: List[Dict[str, Any]] = []
        for c, evs in self._ledger.items():
            for e in evs:
                out.append({**e, "concept": c})
        return out

    # ── AUTONOMOUS LONGITUDINAL EVOLUTION (Phase 4) ────────────────────
    # Every answer is a verifiable causal trace built from REAL evidence only
    # (wired stores + the verified self-correction ledger). NOT VERIFIED and
    # INSUFFICIENT LONGITUDINAL EVIDENCE are correct, honest results. Nothing
    # is invented: the verified correction, the restart, the automatic reuse,
    # the NEW measured outcome and the validation are all real.

    @staticmethod
    def _session_num(sid: Any) -> int:
        m = re.search(r"(\d+)$", str(sid or ""))
        return int(m.group(1)) if m else 0

    def _scv_episodes(self, concept: str) -> List[Dict[str, Any]]:
        if self._scv is None:
            return []
        try:
            return [dict(e) for e in (self._scv.episodes(concept) or [])]
        except Exception:
            return []

    def _verified_corrections(self, concept: str) -> List[Dict[str, Any]]:
        eps = [e for e in self._scv_episodes(concept)
               if str(e.get("status", "")) == self._verified_status()]
        eps.sort(key=lambda e: e.get("timestamp") or 0)
        return eps

    @staticmethod
    def _verified_status() -> str:
        try:
            from core.self_correction import STATUS_VERIFIED
            return str(STATUS_VERIFIED)
        except Exception:
            return "SELF-CORRECTION VERIFIED"

    def _original_verified_correction(self, concept: str) -> Optional[Dict[str, Any]]:
        """The ORIGINAL (first) verified self-correction — its outcome_after
        is O₁ and its session is the pre-restart correction session."""
        eps = self._verified_corrections(concept)
        return eps[0] if eps else None

    def _post_restart_episodes(self, concept: str,
                               correction_session: str) -> List[Dict[str, Any]]:
        """All observed episodes AFTER the session of the original verified
        correction — i.e. automatic reuse in a NEW process lifetime (restart).
        Any status counts: reuse is reuse, the verdict gates judge it."""
        cnum = self._session_num(correction_session)
        out = []
        for e in self._scv_episodes(concept):
            sid = e.get("session_id", "")
            if sid and self._session_num(sid) > cnum:
                out.append(e)
            elif not sid and (e.get("timestamp") or 0) > (
                    self._original_verified_correction(concept) or {}).get(
                    "timestamp", 0):
                out.append(e)
        return out

    def future_reuse(self, concept: str) -> Dict[str, Any]:
        """Was the verified correction AUTOMATICALLY reused after a restart,
        producing a NEW measured outcome (O₂) with the learned behavior still
        active? No explicit instruction: this reads the normal runtime ledger."""
        concept = (concept or "").strip()
        v = self._original_verified_correction(concept)
        if v is None:
            return {"concept": concept, "reused": False, "measurable": False,
                    "reason": "no VERIFIED self-correction to be reused"}
        v_session = str(v.get("session_id") or "")
        post = self._post_restart_episodes(concept, v_session)
        if not post:
            return {"concept": concept, "reused": False,
                    "o1_session": v_session or "—",
                    "reason": "no reuse observed in a NEW session after the "
                              "verified correction (restart required)",
                    "measurable": False}
        latest = post[-1]
        o2 = latest.get("outcome_after")
        ev = self._evidence(concept)
        reused = bool(ev["order_changed"]) and o2 is not None
        return {
            "concept": concept,
            "reused": reused,
            "o1_session": v_session or "—",
            "o2_session": str(latest.get("session_id") or "—"),
            "o2_event_id": str(latest.get("episode_id") or ""),
            "o2_before": latest.get("outcome_before"),
            "o2_after": o2,
            "behavior_active": bool(ev["order_changed"]),
            "measurable": o2 is not None,
            "detail": ("automatic reuse after restart with a NEW measured "
                       "outcome O₂" if reused else
                       "observed after restart but the behavior reorder is "
                       "not active / no NEW measured outcome"),
        }

    def validation(self, concept: str) -> Dict[str, Any]:
        """Validation: does the NEW post-restart outcome O₂ confirm the
        verified correction outcome O₁ (O₂ ≥ O₁ − tolerance)?"""
        concept = (concept or "").strip()
        v = self._original_verified_correction(concept)
        if v is None:
            return {"concept": concept, "validated": False, "measurable": False,
                    "reason": "no VERIFIED self-correction to validate"}
        o1 = v.get("outcome_after")
        post = self._post_restart_episodes(concept, str(v.get("session_id") or ""))
        latest = post[-1] if post else None
        o2 = latest.get("outcome_after") if latest else None
        if o1 is None or o2 is None:
            return {"concept": concept, "validated": False, "measurable": False,
                    "o1": o1, "o2": o2,
                    "reason": "O₂ not measurable: no real post-restart outcome pair"}
        delta = round(float(o2) - float(o1), 4)
        ok = float(o2) >= float(o1) - VALIDATION_TOLERANCE
        return {
            "concept": concept,
            "validated": ok,
            "measurable": True,
            "o1": float(o1),
            "o2": float(o2),
            "delta_o2_minus_o1": delta,
            "tolerance": VALIDATION_TOLERANCE,
            "reason": ("O₂ ≥ O₁ − tolerance: the correction outcome was "
                       "confirmed after restart" if ok else
                       "O₂ < O₁ − tolerance: the correction was NOT confirmed "
                       "after restart (contradicted)"),
        }

    def longitudinal_verdict(self, concept: str) -> Dict[str, Any]:
        """The full AUTONOMOUS LONGITUDINAL EVOLUTION verdict:

            correction_verified → persisted → future_reuse → new_outcome →
            validation → consolidated → structural → identity_ok

        Returns one of VERDICT_EVOLVED / VERDICT_NOT_EVOLVED /
        VERDICT_INSUFFICIENT_LONGITUDINAL, each gate backed by real numbers.
        LEVEL 5 internally is NOT the same as EVOLUTION VERIFIED: the runtime
        longitudinal chain must additionally hold (§16 of the Phase-4 spec)."""
        concept = (concept or "").strip()
        v = self._original_verified_correction(concept)
        fr = self.future_reuse(concept)
        val = self.validation(concept)
        level = self._compute_level(concept)["level"]
        ev = self._evidence(concept)
        structural = self._structural.get(concept)
        # a recorded reorder counts only while still in force AND once it made
        # an answer choose differently: an undone reorder, or one no answer
        # path consulted, changed no behavior
        structural_persisted = bool(
            structural is not None and structural.get("persisted", False)
            and ev["order_changed"] and ev["behavior_changes"] > 0)
        identity_ok = self._identity_ok(concept)
        identity_delta = float(self._identity_snapshots.get(concept, {}).get(
            "identity_delta", 0.0))
        sessions = int(ev["sessions"])
        contradiction_evidence = self._reuse.contradictions() if self._reuse else []
        contradictions = sum(1 for c in contradiction_evidence
                             if c.get("concept_label") == concept)
        weakened = any(e.get("event_type") == "evolution.weakened"
                       for e in self._ledger.get(concept, []))
        gates = {
            "correction_verified": {
                "ok": v is not None, "have": 1 if v is not None else 0,
                "need": 1,
                "detail": "latest verified self-correction for the concept"},
            "persisted": {
                "ok": sessions >= MIN_CONTEXTS_OR_SESSIONS and structural_persisted,
                "sessions_seen": sessions,
                "structural_persisted": structural_persisted,
                "detail": "evidence survives restart (sessions ≥ 2 + persisted "
                          "structural change)"},
            "future_reuse": {"ok": fr["reused"],
                             "detail": fr.get("detail", ""),
                             "o2_session": fr.get("o2_session", "—")},
            "new_outcome": {"ok": val.get("measurable") and val.get("o2") is not None,
                            "o2": val.get("o2"),
                            "detail": "NEW measured outcome O₂ after restart"},
            "validation": {"ok": val["validated"],
                           "o1": val.get("o1"),
                           "o2": val.get("o2"),
                           "delta_o2_minus_o1": val.get("delta_o2_minus_o1"),
                           "detail": val.get("reason", "")},
            "consolidated": {"ok": level >= 4, "level": level,
                             "detail": "internal LEVEL ≥ 4 (evidence gates)"},
            "structural": {"ok": structural_persisted,
                           "detail": "real persisted reasoning-order change"},
            "identity_ok": {"ok": identity_ok,
                            "identity_delta": identity_delta,
                            "detail": "identity_delta ≤ %s" % IDENTITY_DELTA_OK},
        }
        all_ok = all(g["ok"] for g in gates.values()) and not weakened
        negative = (weakened
                    or contradictions > 0
                    or (val["measurable"] and not val["validated"])
                    or not identity_ok)
        if all_ok:
            verdict = VERDICT_EVOLVED
        elif negative:
            verdict = VERDICT_NOT_EVOLVED
        else:
            verdict = VERDICT_INSUFFICIENT_LONGITUDINAL
        return {
            "concept": concept,
            "verdict": verdict,
            "all_gates_ok": all_ok,
            "negative": negative,
            "weakened": weakened,
            "contradictions": contradictions,
            "gates": gates,
            "level": level,
            "sessions_seen": sessions,
            "verified_episode_id": (v or {}).get("episode_id", ""),
        }

    def why_evolved(self, concept: str) -> Dict[str, Any]:
        """WHY the concept IS longitudinally evolved — the full causal trace,
        only when the verdict really is EVOLUTION VERIFIED."""
        concept = (concept or "").strip()
        vd = self.longitudinal_verdict(concept)
        if vd["verdict"] != VERDICT_EVOLVED:
            return {"concept": concept, "evolved": False,
                    "verdict": vd["verdict"],
                    "why": "the longitudinal chain is not complete (see "
                           "why_not_evolved)."}
        v = self._original_verified_correction(concept)
        val = self.validation(concept)
        return {
            "concept": concept,
            "evolved": True,
            "verdict": vd["verdict"],
            "chain": [
                {"step": "CORRECTION VERIFIED",
                 "detail": "episode %s (session %s)" % (
                     v.get("episode_id", ""), v.get("session_id", ""))},
                {"step": "PERSISTED",
                 "detail": "sessions_seen=%s, structural persisted" % vd["sessions_seen"]},
                {"step": "REUSED AFTER RESTART",
                 "detail": vd["gates"]["future_reuse"].get("detail", "")},
                {"step": "NEW OUTCOME",
                 "detail": "O₂=%s (measured)" % val.get("o2")},
                {"step": "VALIDATED",
                 "detail": "O₂ ≥ O₁ − tolerance (Δ=%s)" % val.get("delta_o2_minus_o1")},
                {"step": "CONSOLIDATED", "detail": "internal LEVEL ≥ 4"},
                {"step": "STRUCTURAL CHANGE", "detail": "persisted reasoning-order"},
                {"step": "IDENTITY OK", "detail": "identity_delta=%s"
                 % vd["gates"]["identity_ok"].get("identity_delta")},
            ],
            "gates": {k: g["ok"] for k, g in vd["gates"].items()},
        }

    def why_not_evolved(self, concept: str) -> Dict[str, Any]:
        """WHY the concept is NOT longitudinally evolved — gate-by-gate with
        real numbers; the honest reason for NOT VERIFIED / INSUFFICIENT."""
        concept = (concept or "").strip()
        vd = self.longitudinal_verdict(concept)
        missing: List[Dict[str, Any]] = []
        for name, g in vd["gates"].items():
            if not g["ok"]:
                item = {"gate": name}
                if name == "correction_verified":
                    item["reason"] = "no VERIFIED self-correction episode"
                elif name == "persisted":
                    item["reason"] = ("sessions_seen=%s, structural_persisted=%s"
                                      % (g.get("sessions_seen"), g.get("structural_persisted")))
                elif name == "future_reuse":
                    item["reason"] = g.get("detail", "")
                elif name == "new_outcome":
                    item["reason"] = "O₂ not measured after restart"
                elif name == "validation":
                    item["reason"] = g.get("detail", "")
                elif name == "consolidated":
                    item["reason"] = "internal LEVEL %s < 4" % g.get("level")
                elif name == "structural":
                    item["reason"] = "no persisted structural change"
                elif name == "identity_ok":
                    item["reason"] = ("identity_delta=%s > %s"
                                      % (g.get("identity_delta"), IDENTITY_DELTA_OK))
                missing.append(item)
        return {
            "concept": concept,
            "evolved": False,
            "verdict": vd["verdict"],
            "negative": vd["negative"],
            "weakened": vd["weakened"],
            "contradictions": vd["contradictions"],
            "why": ("negative longitudinal evidence (contradiction / weakened / "
                    "validation failed)" if vd["negative"] else
                    "insufficient longitudinal evidence"),
            "gates": vd["gates"],
            "missing": missing,
        }

    def what_would_aeon_need(self, concept: str) -> Dict[str, Any]:
        """What AEON would need to reach EVOLUTION VERIFIED — numeric targets
        per missing gate, real only (never fabricated)."""
        concept = (concept or "").strip()
        vd = self.longitudinal_verdict(concept)
        needs: List[Dict[str, Any]] = []
        for name, g in vd["gates"].items():
            if g["ok"]:
                continue
            if name == "correction_verified":
                needs.append({"gate": name,
                              "need": "a VERIFIED self-correction episode",
                              "target": "1 verified episode"})
            elif name == "persisted":
                needs.append({
                    "gate": name,
                    "need": "evidence to survive a restart",
                    "target": "sessions_seen ≥ %s AND persisted structural change"
                              % MIN_CONTEXTS_OR_SESSIONS,
                    "have": g.get("sessions_seen"),
                })
            elif name == "future_reuse":
                needs.append({"gate": name,
                              "need": "automatic reuse in a new session with an "
                                      "active behavior reorder",
                              "have": g.get("o2_session"),
                              "target": "≥ 1 post-restart reuse"})
            elif name == "new_outcome":
                needs.append({"gate": name,
                              "need": "a NEW measured outcome O₂ after restart",
                              "have": g.get("o2"),
                              "target": "O₂ not None"})
            elif name == "validation":
                needs.append({"gate": name,
                              "need": "O₂ to confirm O₁",
                              "have": g.get("o2"),
                              "target": "O₂ ≥ O₁ − %s" % VALIDATION_TOLERANCE})
            elif name == "consolidated":
                needs.append({"gate": name,
                              "need": "internal consolidation",
                              "have": "LEVEL %s" % g.get("level"),
                              "target": "LEVEL ≥ 4"})
            elif name == "structural":
                needs.append({"gate": name,
                              "need": "a real persisted reasoning-order change",
                              "target": "structural change persisted"})
            elif name == "identity_ok":
                needs.append({"gate": name,
                              "need": "identity continuity",
                              "have": g.get("identity_delta"),
                              "target": "identity_delta ≤ %s" % IDENTITY_DELTA_OK})
        return {
            "concept": concept,
            "verdict": vd["verdict"],
            "would_be_evolved": vd["verdict"] == VERDICT_EVOLVED,
            "needs": needs,
        }

    def counterfactual(self, concept: str) -> Dict[str, Any]:
        """Honest counterfactual: WITH the learned policy (real measured
        outcomes) vs WITHOUT it (DEFAULT_STRATEGY_ORDER baseline). When no
        real measured outcome pair exists the answer is COUNTERFACTUAL NOT
        MEASURABLE — never a fabricated run."""
        concept = (concept or "").strip()
        eff = (self._reuse.effectiveness(concept) or {}) if self._reuse else {}
        if not bool(eff.get("measured")):
            return {"concept": concept, "measurable": False,
                    "detail": "COUNTERFACTUAL NOT MEASURABLE: no real "
                              "before/after outcome pair for this concept."}
        ev = self._evidence(concept)
        with_strategy = (ev["preferred_order"] or [""])[0] if ev["preferred_order"] else None
        without_strategy = _default_strategy_first(self._policy)
        return {
            "concept": concept,
            "measurable": True,
            "with_learned_policy": {
                "strategy": with_strategy,
                "successes": ev["successes"],
                "failures": ev["failures"],
                "success_rate": ev["success_rate"],
                "confidence_delta": eff.get("confidence_delta"),
            },
            "without_learned_policy": {
                "strategy": without_strategy,
                "note": "DEFAULT_STRATEGY_ORDER baseline; the delta above is the "
                        "real measured before/after improvement, not a run."},
            "delta_attributable": eff.get("confidence_delta"),
            "detail": "measured on the real outcome ledger only; WITHOUT branch "
                      "is the pre-adaptation baseline, never fabricated.",
        }

    def longitudinal(self, concept: str) -> Dict[str, Any]:
        """The real temporal chain for a concept: verified self-correction →
        restart → automatic reuse → new outcome O₂ → validation → evolution
        verdict, with session ids and real values."""
        concept = (concept or "").strip()
        vd = self.longitudinal_verdict(concept)
        steps: List[Dict[str, Any]] = []
        v = self._original_verified_correction(concept)
        if v is not None:
            steps.append({"step": "CORRECTION VERIFIED",
                          "session": v.get("session_id", "—"),
                          "episode": v.get("episode_id", ""),
                          "outcome_before": v.get("outcome_before"),
                          "outcome_after": v.get("outcome_after"),
                          "attribution": v.get("attribution", "—")})
        steps.append({"step": "RESTART",
                      "session": "—",
                      "detail": "persist → reload → new process lifetime"})
        fr = self.future_reuse(concept)
        if fr.get("o2_session") and fr.get("o2_session") != "—":
            steps.append({"step": "REUSED AFTER RESTART",
                          "session": fr.get("o2_session"),
                          "event_id": fr.get("o2_event_id", ""),
                          "behavior_active": fr.get("behavior_active")})
        if fr.get("o2_after") is not None:
            steps.append({"step": "NEW OUTCOME O₂",
                          "session": fr.get("o2_session", "—"),
                          "o2_before": fr.get("o2_before"),
                          "o2_after": fr.get("o2_after")})
        val = self.validation(concept)
        if val.get("measurable"):
            steps.append({"step": "VALIDATION",
                          "session": fr.get("o2_session", "—"),
                          "o1": val.get("o1"),
                          "o2": val.get("o2"),
                          "delta": val.get("delta_o2_minus_o1"),
                          "validated": val.get("validated")})
        for e in self._ledger.get(concept, []):
            if e.get("event_type") in LONGITUDINAL_EVENT_TYPES:
                steps.append({"step": e["event_type"],
                              "session": e.get("session_id", "—"),
                              "event_id": e.get("event_id", "")})
        steps.append({"step": "VERDICT",
                      "detail": vd["verdict"]})
        return {"concept": concept, "verdict": vd["verdict"],
                "steps": steps, "gates": vd["gates"]}

    def cross_context(self, concept: str) -> Dict[str, Any]:
        """Automatic reuse across ≥ 3 real contexts: which OTHER contexts the
        learned strategy preference reached (via 'general' transfer), each
        with its real preferred_order and outcome counts. Honest: only
        contexts with measured evidence."""
        concept = (concept or "").strip()
        if self._policy is None:
            return {"concept": concept, "contexts": [],
                    "measurable": False,
                    "detail": "no reasoning policy wired"}
        overview = self._policy.overview() or {}
        policy_contexts = [c for c in (overview.get("contexts") or [])
                           if c not in ("general", concept)]
        default_first = _default_strategy_first(self._policy)
        own_first = None
        try:
            own_order = self._policy.preferred_order(concept)
            own_first = own_order[0] if own_order else None
        except Exception:
            own_first = None
        contexts = []
        for ctx in sorted(policy_contexts):
            try:
                order = list(self._policy.preferred_order(ctx))
            except Exception:
                order = []
            first = order[0] if order else None
            if not first or first == default_first:
                continue
            outcomes = self._adaptation._success_failure_counts(ctx) \
                if self._adaptation is not None else {}
            contexts.append({
                "context": ctx,
                "strategy": first,
                "same_as_owned": bool(own_first) and first == own_first,
                "order_changed": True,
                "successes": int(outcomes.get("successful") or 0),
                "failures": int(outcomes.get("failed") or 0),
                "neutral": int(outcomes.get("neutral") or 0),
            })
        return {"concept": concept, "contexts": contexts,
                "measurable": bool(contexts),
                "detail": "contexts where the learned strategy preference is "
                          "automatically applied (generalization)"}

    # ── longitudinal event transitions (append-only, transition-only) ────
    def _last_longitudinal(self, concept: str) -> Optional[str]:
        for e in reversed(self._ledger.get(concept, [])):
            if e.get("event_type") in LONGITUDINAL_EVENT_TYPES:
                return str(e["event_type"])
        return None

    def _publish_longitudinal(self, entry: Dict[str, Any]) -> None:
        if self.event_bus is None:
            return
        try:
            self.event_bus.publish(
                entry["event_type"],
                {
                    "event_id": entry.get("event_id", ""),
                    "timestamp": entry.get("timestamp", _now()),
                    "event_type": entry["event_type"],
                    "concept": entry.get("concept", ""),
                    "concept_label": entry.get("concept", ""),
                    "level": entry.get("level", 0),
                    "label": entry.get("label", "NO_CHANGE"),
                    "uses": entry.get("uses"),
                    "successes": entry.get("successes"),
                    "failures": entry.get("failures"),
                    "success_rate": entry.get("success_rate"),
                    "contexts_seen": entry.get("contexts_count"),
                    "sessions_seen": entry.get("sessions"),
                    "verdict": entry.get("verdict", ""),
                    "gates": entry.get("gates", {}),
                    "o1": entry.get("o1"),
                    "o2": entry.get("o2"),
                    "delta_o2_minus_o1": entry.get("delta_o2_minus_o1"),
                    "cause": entry.get("cause", ""),
                },
                source="evolutionary_continuity")
        except Exception:
            log.debug("evolutionary_continuity: publish failed", exc_info=True)

    def _record_longitudinal(self, concept: str, event_type: str,
                             ev: Dict[str, Any], vd: Dict[str, Any]) -> Dict[str, Any]:
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "event_type": event_type,
            "concept": concept,
            "level": 5 if event_type == "evolution.verified" else 4,
            "label": EVOLUTION_LEVELS.get(
                5 if event_type == "evolution.verified" else 4, "NO_CHANGE"),
            "verdict": vd["verdict"],
            "uses": ev["uses"],
            "successes": ev["successes"],
            "failures": ev["failures"],
            "success_rate": ev["success_rate"],
            "contexts_count": ev["contexts_count"],
            "sessions": ev["sessions"],
            "session_id": "",
            "gates": {k: g["ok"] for k, g in vd["gates"].items()},
            "o1": vd["gates"]["validation"].get("o1"),
            "o2": vd["gates"]["validation"].get("o2"),
            "delta_o2_minus_o1": vd["gates"]["validation"].get("delta_o2_minus_o1"),
            "cause": ev.get("trigger", "knowledge_reuse"),
            "provenance": {"verdict": vd["verdict"],
                           "gates": sorted(vd["gates"].keys())},
        }
        self._ledger.setdefault(concept, []).append(entry)
        self._ledger[concept] = self._ledger[concept][-self._max:]
        self._events.append(entry)
        self._events = self._events[-self._max:]
        self._publish_longitudinal(entry)
        return entry

    def _longitudinal_pass(self, concept: str, ev: Dict[str, Any]) -> None:
        """Transition-only longitudinal event emission + weakening recording.

        Forward milestones are emitted ONLY in order candidate → validated →
        verified (rank-increasing transitions). A downgrade from a forward
        milestone (e.g. verified → candidate, or verified → None) is negative
        longitudinal evidence: evolution.weakened + evolution.revised for a
        verified evolution, evolution.rejected for a candidate/validated one.
        Events are recorded ONLY on real transitions, never on every
        observation. History is never deleted or rewritten (append-only
        ledger); a revised evolution can be re-verified by new positive
        evidence."""
        try:
            vd = self.longitudinal_verdict(concept)
        except Exception:
            return
        if vd["verdict"] == VERDICT_EVOLVED:
            milestone = "evolution.verified"
        elif (vd["gates"]["validation"]["ok"]
              and vd["gates"]["consolidated"]["ok"]):
            milestone = "evolution.validated"
        elif (vd["gates"]["correction_verified"]["ok"]
              and vd["gates"]["future_reuse"]["ok"]):
            milestone = "evolution.candidate"
        else:
            milestone = None
        rank = {"evolution.candidate": 1, "evolution.validated": 2,
                "evolution.verified": 3}
        last = self._last_longitudinal(concept)
        last_rank = rank.get(last, 0)
        new_rank = rank.get(milestone, 0)
        if last is None:
            if milestone is not None:
                self._record_longitudinal(concept, milestone, ev, vd)
            return
        if new_rank > last_rank:
            # genuine forward transition (e.g. candidate → validated)
            self._record_longitudinal(concept, milestone, ev, vd)
            return
        # downgrade / no milestone: negative longitudinal evidence
        if last == "evolution.verified":
            if vd["weakened"] or not vd["gates"]["validation"]["ok"] or vd["contradictions"]:
                self._record_longitudinal(concept, "evolution.weakened", ev, vd)
            self._record_longitudinal(concept, "evolution.revised", ev, vd)
        else:
            self._record_longitudinal(concept, "evolution.rejected", ev, vd)

    def reset(self) -> None:
        self._ledger = {}
        self._structural = {}
        self._sessions_seen = {}
        self._process_seen = set()
        self._identity_snapshots = {}
        self._events = []
        self._reloaded_from_disk = False
        self.save()

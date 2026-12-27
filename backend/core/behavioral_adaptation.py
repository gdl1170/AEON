"""BEHAVIORAL COGNITIVE ADAPTATION — from cognitive adaptation to behavioral change.

This module answers the phase's fundamental question:

    Does adaptation modify AEON's cognitive BEHAVIOR (decisions, reasoning
    strategy), or only the retrieval scores?

It implements the three mechanisms the audit found missing:

1. STRATEGY LEARNING (reasoning adaptation)
   P(strategy | context, experience) — learned exclusively from real reuse
   outcomes. When the router handles a query in a context (concept/domain)
   where real evidence shows strategy A failed and B succeeded, the next
   interaction prefers B. This changes the *decision*, not just a score.

2. META-NETWORK DECISION
   Ch(t) = E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1
   maps the real error/doubt/stress/performance/stability of a concept to an
   adaptation mode: NO CHANGE / MINOR ADAPTATION / REINFORCEMENT /
   RESTRUCTURING / REPROCESSING — always recorded with the dominant driver.

3. BEHAVIOR LEVEL (LEVEL 0..4) per knowledge item:
   LEVEL 0 knowledge stored → LEVEL 1 knowledge reused → LEVEL 2 utility
   learned → LEVEL 3 cognitive policy adapted → LEVEL 4 observable
   behavioral change.

Architectural contract (same as the reuse phase):
- No LLM. No fabricated evidence. No silent exception swallow points.
- KAE stays the single write authority of the Knowledge Graph; this module
  only *reads* it and keeps its own persistent policy ledger
  (`reasoning_policy.json`).
- `behavior.changed` is emitted ONLY when a real decision actually changed
  because of learned evidence — never automatically after `knowledge.adapted`.
- History is append-only: H(t+1) ⊇ H(t).
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Mapping, Optional, Sequence

from core.state_artifacts import default_data_dir, write_state_artifact

log = logging.getLogger("aeon")

#: Legacy snapshot, kept only for callers/tests that read the name. Resolution no
#: longer goes through it: ``__init__`` calls :func:`default_data_dir` at
#: construction time. An import-time env snapshot is frozen for the whole
#: process, so an isolation harness that rebinds its scope after the first
#: import kept resolving the path that was live at import time -- which is
#: how two apparently isolated experiments ended up sharing one sidecar.
DEFAULT_DATA_DIR = default_data_dir()
POLICY_FILE_NAME = "reasoning_policy.json"

# The reasoning strategies AEON can actually execute (no LLM): they are the
# real mechanisms present in the CognitiveRouter / answer builders.
REASONING_ENGINE = "REASONING_ENGINE"       # self._reasoning_engine.reason(...)
MEMORY_DEDUCTION = "MEMORY_DEDUCTION"       # self._reasoning_module.deduce(...)
GRAPH_CONCEPT = "GRAPH_CONCEPT"             # KG concept answer
INTENT_BUILDER = "INTENT_BUILDER"           # intent-based answer builder
ONTOLOGY_TRAVERSAL = "ONTOLOGY_TRAVERSAL"   # ontology relation scan (trace)
DOMAIN_COMPOSITION = "DOMAIN_COMPOSITION"   # domain knowledge composition

REASONING_STRATEGIES = (
    REASONING_ENGINE, MEMORY_DEDUCTION, GRAPH_CONCEPT,
    INTENT_BUILDER, ONTOLOGY_TRAVERSAL, DOMAIN_COMPOSITION,
)

# default order used by the router when NO evidence exists (current behavior)
DEFAULT_STRATEGY_ORDER = (
    REASONING_ENGINE, MEMORY_DEDUCTION, GRAPH_CONCEPT,
    DOMAIN_COMPOSITION, INTENT_BUILDER, ONTOLOGY_TRAVERSAL,
)

# strategies _run_reasoning actually EXECUTES (produce output). Only these can
# be reordered by preferred_order: SELECTED == ENGAGED by construction.
#
# ADR "Qualifying Adaptation Evidence" (Option A, 2026-10-12): DOMAIN_COMPOSITION
# is promoted from traced-only to a first-class executable producer. It is the
# real producer of the KG-composed answer and the only strategy with robust
# qualifying evidence in the natural runtime; excluding it was a modeling
# artifact (it composes the delivered answer, so SELECTED == ENGAGED still
# holds). The router executes it only when the learned order promotes it to the
# front (see _run_reasoning); the legacy default order is unaffected. The
# remaining strategies (GRAPH_CONCEPT, INTENT_BUILDER, ONTOLOGY_TRAVERSAL) stay
# traced-only: evidence/preference accumulates but can never reorder.
EXECUTABLE_OUTPUT_STRATEGIES = (
    REASONING_ENGINE, MEMORY_DEDUCTION, DOMAIN_COMPOSITION,
)

# knowledge_status values whose real producer is the domain/KG composition
DOMAIN_COMPOSITION_STATUSES = (
    "knowledge_composition", "composition", "domain_knowledge",
)

# Single source of truth for the OUTCOME signal → producing strategy, limited
# to the statuses where the outcome alone identifies the producer. The
# remaining statuses (known/confirmed/inferred/...) are deliberately NOT
# declared: measured, extending the declaration to them re-attributed
# concept/ontological answers and broke two certified guards
# (test_i_acv_6_behavior_change_requires_real_decision_difference and
# test_i_asc_15_no_synthetic_events), so they keep the conservative
# module-trail heuristic below.
_OUTCOME_STATUS_STRATEGY = {
    "knowledge_composition": DOMAIN_COMPOSITION,
    "composition": DOMAIN_COMPOSITION,
    "domain_knowledge": DOMAIN_COMPOSITION,
}

# meta-network adaptation modes (Ch(t) driven)
MODE_NO_CHANGE = "NO_CHANGE"
MODE_MINOR = "MINOR_ADAPTATION"
MODE_REINFORCE = "REINFORCEMENT"
MODE_RESTRUCTURE = "RESTRUCTURING"
MODE_REPROCESS = "REPROCESSING"
META_MODES = (MODE_NO_CHANGE, MODE_MINOR, MODE_REINFORCE,
              MODE_RESTRUCTURE, MODE_REPROCESS)

# behavior levels (LEVEL 0..4)
LEVEL_0 = 0  # knowledge stored
LEVEL_1 = 1  # knowledge reused
LEVEL_2 = 2  # knowledge utility learned
LEVEL_3 = 3  # cognitive policy adapted
LEVEL_4 = 4  # observable behavioral change

# evidence gates: preferences only count once a context has real experience
MIN_EVIDENCE_USES = 2          # uses needed before a preference is actionable
MIN_EVIDENCE_DELTA = 0.10      # preference gap needed to reorder strategies

# Ch(t) weights (spec): E·0.3 + D·0.2 + σ·0.2 + (1−P)·0.2 + (1−B)·0.1
CH_E = 0.3
CH_D = 0.2
CH_S = 0.2
CH_P = 0.2
CH_B = 0.1

META_THRESHOLDS = (
    (0.20, MODE_NO_CHANGE),
    (0.40, MODE_MINOR),
    (0.60, MODE_REINFORCE),
    (0.80, MODE_RESTRUCTURE),
    (1.01, MODE_REPROCESS),
)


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


def _sign_from_confidence(before: Optional[float], after: Optional[float]) -> Optional[str]:
    """Real outcome sign from a measured before/after confidence pair."""
    if before is None or after is None:
        return None
    if after > before + 1e-9:
        return "success"
    if after < before - 1e-9:
        return "failure"
    return "neutral"


# ── convergence-of-behavior metric (contraction invariant) ──────────────
# The behavioral *state* of the system is the strategy execution order
# (``preferred_order``). Two orders are compared with Kendall's tau distance:
# the number of discordant strategy pairs. This is 0 when the orders are
# identical and grows with every pairwise reordering — so it is a real,
# discrete, bounded metric on the finite set of strategy permutations.
# The contraction (convergence) invariant: across enough real reorders in a
# context, the sequence of chosen orders must settle (no persistent cycle
# A→B→A→B...). We expose the metric + the invariant so tests and audits can
# verify the BehavioralAdaptationEngine cannot enter a non-convergent loop.

MAX_REORDER_COOLDOWN = 3          # min reorders between two flips of the same pair
# S5 — wall-clock contraction hold: after a reorder is refused by the barrier,
# exploration in that context is frozen for this many seconds (coupled with
# StrategyExplorationBudget.hold_contraction so the two dynamics contract
# together instead of re-testing the oscillation).
MAX_CONTRACTION_HOLD_SECONDS = 600.0
MAX_CONTRACTION_STALLS = 5        # consecutive same-distance steps after which a
                                  # context is flagged as non-convergent


def _history_mean(seq: Sequence[float]) -> float:
    return (float(sum(seq)) / len(seq)) if seq else 0.0


def order_distance(order_a: Sequence[str],
                   order_b: Sequence[str]) -> int:
    """Kendall tau distance between two strategy orders (0 = identical).

    Only counts pairs present in both orders; missing elements are ignored,
    so comparing two valid permutations of the same strategy set yields the
    standard Kendall tau distance.
    """
    a = list(order_a)
    b = list(order_b)
    pos_b = {s: i for i, s in enumerate(b)}
    pairs = [(x, y) for i, x in enumerate(a) for y in a[i + 1:]]
    discordant = 0
    for x, y in pairs:
        if x not in pos_b or y not in pos_b:
            continue
        if (pos_b[x] - pos_b[y]) * (a.index(x) - a.index(y)) < 0:
            discordant += 1
    return discordant


def orders_convergent(order_history: Sequence[Sequence[str]],
                      window: int = 4) -> bool:
    """Contraction invariant: the reorder sequence tends to a fixed point.

    The behavioral state is the strategy order. Collapsing consecutive
    duplicates (the store dedupes identical successive choices), the surviving
    sequence of *distinct* orders must never return to a previously-visited
    state: that would be a cycle (default → A → B → A), i.e. a persistent
    oscillation with no fixed point.

    Convergent (True) when:
    - < 2 distinct states (nothing to cycle yet); or
    - every distinct order appears exactly once in temporal order — a
      strictly monotone walk that can only end on a fixed point.

    Non-convergent (False) when any distinct state recurs after having been
    left (a cycle, detected regardless of ``window``).
    """
    distinct: List[List[str]] = []
    for o in order_history:
        o = list(o)
        if not distinct or distinct[-1] != o:
            distinct.append(o)
    if len(distinct) < 2:
        return True
    seen = set()
    for o in distinct:
        key = tuple(o)
        if key in seen:
            return False
        seen.add(key)
    return True


def outcome_quality(sign: Optional[str],
                    before: Optional[float] = None,
                    after: Optional[float] = None,
                    evidence_strength: float = 1.0) -> Optional[float]:
    """Quality in [0,1] derived from a measured outcome. None when no
    measured pair exists (neutral — never fabricated)."""
    if sign is None:
        return None
    base = {"success": 0.85, "failure": 0.15, "neutral": 0.5}[sign]
    if before is not None and after is not None:
        base += 0.5 * float(after - before)
    return _clamp(base * min(1.0, max(0.25, evidence_strength)))


def declared_strategy_for_outcome(knowledge_status: Any) -> str:
    """Producer-declared strategy for outcomes whose real producer is
    unambiguous from the outcome signal alone.

    ``reasoning_path`` records every MODULE that touched the request, not the one
    that produced the answer: a domain answer composed from the Knowledge Graph
    can still carry a ``reasoning_engine:`` entry when the engine appended a
    low-value inference to the trace. Deciding attribution on the mere presence
    of that entry made DOMAIN_COMPOSITION unreachable at runtime (measured on
    real /ask traffic: 2/2 domain outcomes attributed to REASONING_ENGINE while
    the delivered answer was the KG composition, reasoning_path=[] in the
    response and DomainKnowledgeService/KnowledgeGraph leading in the event).

    Returns "" when the outcome signal is not authoritative, so the caller keeps
    the conservative heuristic path and NO other attribution changes.
    """
    return _OUTCOME_STATUS_STRATEGY.get(
        str(knowledge_status or "").strip().lower(), "")


def primary_declared_strategy(data: Mapping[str, Any]) -> str:
    """The strategy the runtime explicitly declared as the PRIMARY producer of
    the measured outcome (``strategy_primary: <strategy>`` in the reasoning
    path), or ``""`` when no such declaration exists.

    The router appends this marker only when a strategy's own output actually
    became the primary conclusion (its responsiveness contract). A strategy
    whose trace is present WITHOUT this marker merely *attempted* and was
    rejected — it was not the producer of the outcome. This is the honest,
    structural discriminator between an engaged strategy and a rejected
    attempt, and it is read from the path the producer wrote, never inferred
    from the strategy name.
    """
    ctx = data.get("context") or {}
    if isinstance(ctx, Mapping):
        data = {**data, **ctx}
    path = data.get("reasoning_path") or []
    if isinstance(path, str):
        path = [path]
    for entry in path:
        text = str(entry)
        if text.startswith("strategy_primary:"):
            prim = text.split(":", 1)[1].strip().upper()
            if prim in REASONING_STRATEGIES:
                return prim
    return ""


def _derive_reasoning_strategy(data: Mapping[str, Any]) -> str:
    """Attribute a real reuse outcome to the reasoning strategy that produced
    it, from the canonical bus event context (knowledge_status, reasoning_path,
    entities). Conservative: defaults to INTENT_BUILDER when ambiguous.

    Two accepted shapes:
    - the ask-side router_result (top-level reasoning_path / knowledge_status)
    - the knowledge.used bus event (those keys nested under ``context``, as
      emitted by KnowledgeReuseStore.record_usage)
    So the runtime and the ask handler attribute the SAME strategy to the SAME
    measured outcome.

    ``attributed_strategy`` is the PRODUCER's declaration (set by the ask
    handler, which knows which subsystem actually delivered the answer). When
    present and valid it is authoritative; when absent the conservative
    heuristic below is unchanged, so legacy events keep their attribution.
    """
    ctx = data.get("context") or {}
    if isinstance(ctx, Mapping):
        data = {**data, **ctx}
    declared = str(data.get("attributed_strategy") or "").strip().upper()
    if declared in REASONING_STRATEGIES:
        return declared
    path = data.get("reasoning_path") or []
    if isinstance(path, str):
        path = [path]
    # Primary-only attribution: the runtime path declares which strategy
    # actually produced the primary output (``strategy_primary: X``). A
    # strategy that merely *attempted* (recorded as a trace so its execution
    # is observable) must not be credited with the measured outcome.
    primary = primary_declared_strategy(data)
    if primary:
        return primary
    joined = " ".join(str(p) for p in path)
    if "reasoning_module_deduce" in joined:
        return "MEMORY_DEDUCTION"
    if "reasoning_engine" in joined:
        return "REASONING_ENGINE"
    status = str(data.get("knowledge_status") or "")
    if status.lower() in _OUTCOME_STATUS_STRATEGY:
        return _OUTCOME_STATUS_STRATEGY[status.lower()]
    if status in ("known", "confirmed", "knowledge", "ontological"):
        return "ONTOLOGY_TRAVERSAL"
    if status in ("inferred", "hypothetical"):
        return "GRAPH_CONCEPT"
    return "INTENT_BUILDER"


class ReasoningPolicyStore:
    """Persistent reasoning-strategy preference learned from real outcomes.

    key = (context, strategy). context is the concept/domain label (topic);
    'general' is the fallback context used to transfer weak preferences.

    ``preferred_order`` returns the strategy order for the router: it stays
    equal to the DEFAULT until a context accumulates real evidence and the
    evidence gap is meaningful — so without experience the router behaves
    exactly as before (I-BEH-1).
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        file_name: str = POLICY_FILE_NAME,
        event_bus: Any = None,
        max_entries: int = 2000,
    ) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        self._max_entries = max_entries
        # (context, strategy) -> policy stats
        self._policies: Dict[str, Dict[str, Any]] = {}
        # context -> append-only decision ledger (chosen order + why)
        self._decisions: Dict[str, List[Dict[str, Any]]] = {}
        self._events: List[Dict[str, Any]] = []
        self._comparison_seen: set = set()
        self._last_generalization_source = "context"
        # context -> ordered history of *chosen* strategy orders (only rows
        # where behavior actually changed). Used to check the contraction
        # invariant (non-oscillation) over the real decision sequence.
        self._order_history: Dict[str, List[List[str]]] = {}
        # context -> count of reorders refused by the anti-oscillation barrier
        # (causal signal for convergence_report / audits).
        self._cooldown_hits: Dict[str, int] = {}
        # S5 — context -> wall-clock second until which exploration is frozen
        # because the barrier refused a reorder (contraction coupling).
        self._contraction_until: Dict[str, float] = {}
        self._load()

    # ── persistence ─────────────────────────────────────────────────────
    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._policies = dict(data.get("policies") or {})
                self._decisions = dict(data.get("decisions") or {})
                self._events = list(data.get("events") or [])
                self._backfill_measured_quality()
                self._comparison_seen = set(data.get("comparison_seen") or [])
                self._order_history = {
                    k: self._sanitize_orders(v or [])
                    for k, v in (data.get("order_history") or {}).items()}
                self._cooldown_hits = {k: int(v) for k, v in
                                       (data.get("cooldown_hits") or {}).items()}
                self._contraction_until = {
                    k: float(v) for k, v in (data.get("contraction_until") or {}).items()}
        except Exception:
            log.debug("reasoning_policy: load failed", exc_info=True)

    @staticmethod
    def _sanitize_orders(raw: Sequence[Sequence[str]]) -> List[List[str]]:
        """Defensive migration for ``_order_history``.

        If ``REASONING_STRATEGIES`` ever changes (a strategy added/removed), a
        historic order may reference a strategy that no longer exists, or drop
        one that does. We filter unknown strategies and append the missing
        defaults in stable order so every stored order is again a full, valid
        permutation — otherwise the Kendall-distance / cycle logic would
        compare malformed states.
        """
        valid = list(REASONING_STRATEGIES)
        cleaned: List[List[str]] = []
        for order in raw:
            if not isinstance(order, (list, tuple)):
                continue
            known = [s for s in order if s in valid]
            missing = [s for s in valid if s not in known]
            full = known + missing
            if cleaned and cleaned[-1] == full:
                continue
            cleaned.append(full)
        return cleaned

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set (see
        ``CognitiveAdaptationStore._mark_dirty`` for rationale)."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("reasoning_policy")
        except Exception:
            log.debug("reasoning_policy: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                "policies": self._policies,
                "decisions": {k: v[-self._max_entries:]
                              for k, v in self._decisions.items()},
                "events": self._events[-self._max_entries:],
                "comparison_seen": sorted(self._comparison_seen),
                "order_history": {k: v[-self._config_history_cap():]
                                  for k, v in self._order_history.items()},
                "cooldown_hits": self._cooldown_hits,
                "contraction_until": self._contraction_until,
            }, ensure_ascii=False, default=str, indent=None, artifact="reasoning_policy.json")
        except Exception:
            log.debug("reasoning_policy: save failed", exc_info=True)

    def _config_history_cap(self) -> int:
        return 50

    def to_dict(self) -> Dict[str, Any]:
        return {
            "policies": self._policies,
            "decisions": {k: v[-self._max_entries:]
                          for k, v in self._decisions.items()},
            "events": self._events[-self._max_entries:],
            "comparison_seen": sorted(self._comparison_seen),
            "order_history": {k: v[-self._config_history_cap():]
                              for k, v in self._order_history.items()},
            "cooldown_hits": self._cooldown_hits,
            "contraction_until": self._contraction_until,
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._policies = dict(data.get("policies") or {})
        self._decisions = dict(data.get("decisions") or {})
        self._events = list(data.get("events") or [])
        self._backfill_measured_quality()
        self._comparison_seen = set(data.get("comparison_seen") or [])
        self._order_history = {
            k: self._sanitize_orders(v or [])
            for k, v in (data.get("order_history") or {}).items()}
        self._cooldown_hits = {k: int(v) for k, v in
                               (data.get("cooldown_hits") or {}).items()}
        self._contraction_until = {
            k: float(v) for k, v in (data.get("contraction_until") or {}).items()}

    def merge_runtime_state(self, runtime: Optional[Dict[str, Any]]) -> None:
        """Merge runtime (sidecar) evidence that a canonical restore would drop.

        Boot flow: the store loads the possibly-fresher sidecar at construction,
        then ``restore()`` overwrites it with the canonical snapshot. If the
        server was terminated between a runtime outcome and the next canonical
        persist, the newer evidence would be silently rolled back. The canonical
        snapshot stays the authority (nothing canonical is removed or weakened)
        — only evidence that is absent from it, or strictly newer, is kept.
        """
        if not runtime:
            return
        # policies: keep the more-evidenced row per (context, strategy)
        for key, row in (runtime.get("policies") or {}).items():
            cur = self._policies.get(key)
            if cur is None:
                self._policies[key] = row
            elif self._outcome_is_newer(row, cur):
                self._policies[key] = row
        # comparison_seen: union — a processed comparison never re-flows
        self._comparison_seen |= set(runtime.get("comparison_seen") or [])
        # events: append runtime rows not already present (dedup by event_id)
        seen_ids = {e.get("event_id") for e in self._events if e.get("event_id")}
        for ev in (runtime.get("events") or []):
            eid = ev.get("event_id")
            if eid and eid in seen_ids:
                continue
            self._events.append(ev)
            if eid:
                seen_ids.add(eid)
        self._events = self._events[-self._max_entries:]
        # decisions: per-context ledger, dedup by event_id
        for ctxt, rows in (runtime.get("decisions") or {}).items():
            existing = self._decisions.setdefault(ctxt, [])
            seen = {d.get("event_id") for d in existing if d.get("event_id")}
            for row in rows:
                rid = row.get("event_id")
                if rid and rid in seen:
                    continue
                existing.append(row)
                if rid:
                    seen.add(rid)
            self._decisions[ctxt] = existing[-self._max_entries:]
        # order_history: append orders not already present (dedup by content)
        for ctxt, orders in (runtime.get("order_history") or {}).items():
            existing = self._order_history.setdefault(ctxt, [])
            for order in self._sanitize_orders(orders or []):
                if order not in existing:
                    existing.append(order)
            self._order_history[ctxt] = existing[-self._config_history_cap():]
        # cooldown_hits / contraction_until: keep the strongest state
        for k, v in (runtime.get("cooldown_hits") or {}).items():
            self._cooldown_hits[k] = max(int(self._cooldown_hits.get(k) or 0), int(v or 0))
        for k, v in (runtime.get("contraction_until") or {}).items():
            self._contraction_until[k] = max(float(self._contraction_until.get(k) or 0.0), float(v or 0.0))
        self.save()

    @staticmethod
    def _outcome_is_newer(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
        """True when row ``a`` holds strictly more (or strictly later) runtime
        evidence than row ``b`` — the only condition to prefer growing sidecar
        data over the canonical snapshot."""
        uses_a = int(a.get("uses") or 0)
        uses_b = int(b.get("uses") or 0)
        if uses_a != uses_b:
            return uses_a > uses_b
        t_a = float(a.get("last_outcome_at") or 0.0)
        t_b = float(b.get("last_outcome_at") or 0.0)
        return t_a > t_b

    # ── evidence recording ──────────────────────────────────────────────
    def record_outcome(self, context: str, strategy: str, *,
                       sign: Optional[str], quality: Optional[float],
                       event_id: str = "", timestamp: Optional[float] = None,
                       source_id: str = "") -> Dict[str, Any]:
        """Record one real measured outcome for (context, strategy).

        quality=None (no measured pair) is a neutral experience: it counts
        toward evidence but barely moves the preference.
        """
        context = (context or "general").strip() or "general"
        strategy = strategy if strategy in REASONING_STRATEGIES else MEMORY_DEDUCTION
        entry = self._record(context, strategy, sign=sign, quality=quality,
                             event_id=event_id, timestamp=timestamp,
                             source_id=source_id)
        if context != "general":
            # weak cross-context transfer: outcomes also feed the 'general'
            # aggregate so an equivalent problem in a NEW context can observe
            # the learned strategy preference (real generalization, measured).
            self._record("general", strategy, sign=sign, quality=quality,
                         event_id=event_id, timestamp=timestamp,
                         source_id=source_id, generalize=True)
        self._events = self._events[-self._max_entries:]
        self.save()
        return dict(entry)

    # ── comparison → policy evidence bridge ──────────────────────────────
    def record_comparison_outcome(
        self,
        comparison_id: str,
        context: str,
        *,
        primary_strategy: str,
        primary_quality: float,
        alternative_strategy: str,
        alternative_quality: float,
        verdict: str,
        query_id: str = "",
        primary_event_id: str = "",
        alternative_event_id: str = "",
    ) -> Dict[str, Any]:
        """Bridge: translate a real StrategyComparison into policy evidence.

        Verdict semantics:
        - ``S0_better`` → primary = success (quality=primary_quality),
          alternative = failure (quality=alternative_quality)
        - ``S1_better`` → alternative = success, primary = failure
        - ``inconclusive`` → no preference evidence recorded

        Idempotent: same comparison_id is processed at most once.

        Returns dict with ``recorded`` (bool) and per-strategy outcome info.
        """
        if comparison_id in self._comparison_seen:
            return {"recorded": False, "reason": "duplicate", "comparison_id": comparison_id}
        self._comparison_seen.add(comparison_id)

        verdict = str(verdict or "").lower()
        context = (context or "general").strip() or "general"

        if verdict == "inconclusive":
            return {
                "recorded": False,
                "reason": "inconclusive",
                "comparison_id": comparison_id,
            }

        results: List[Dict[str, Any]] = []
        if verdict == "s0_better":
            sign_primary = "success"
            quality_primary = primary_quality
            sign_alt = "failure"
            quality_alt = alternative_quality
        elif verdict == "s1_better":
            sign_primary = "failure"
            quality_primary = primary_quality
            sign_alt = "success"
            quality_alt = alternative_quality
        else:
            return {
                "recorded": False,
                "reason": f"unknown_verdict:{verdict}",
                "comparison_id": comparison_id,
            }

        _entry_p = self._record(
            context, primary_strategy,
            sign=sign_primary, quality=quality_primary,
            event_id=f"cmp_{comparison_id}_p",
            source_id=comparison_id,
        )
        results.append({
            "strategy": primary_strategy,
            "sign": sign_primary,
            "quality": quality_primary,
            "context": context,
        })

        _entry_a = self._record(
            context, alternative_strategy,
            sign=sign_alt, quality=quality_alt,
            event_id=f"cmp_{comparison_id}_a",
            source_id=comparison_id,
        )
        results.append({
            "strategy": alternative_strategy,
            "sign": sign_alt,
            "quality": quality_alt,
            "context": context,
        })

        if context != "general":
            self._record(
                "general", primary_strategy,
                sign=sign_primary, quality=quality_primary,
                event_id=f"cmp_{comparison_id}_p",
                source_id=comparison_id, generalize=True,
            )
            self._record(
                "general", alternative_strategy,
                sign=sign_alt, quality=quality_alt,
                event_id=f"cmp_{comparison_id}_a",
                source_id=comparison_id, generalize=True,
            )

        self._events = self._events[-self._max_entries:]
        self.save()
        return {
            "recorded": True,
            "comparison_id": comparison_id,
            "verdict": verdict,
            "outcomes": results,
        }

    def _record(self, context: str, strategy: str, *,
                sign: Optional[str], quality: Optional[float],
                event_id: str = "", timestamp: Optional[float] = None,
                source_id: str = "", generalize: bool = False) -> Dict[str, Any]:
        # Canonical context key: lowercase (the planner/`context_evidence`/
        # comparison bridge all read the lowercase form). Normalizing here, at
        # the single write choke-point, guarantees every producer — the
        # learning bridge, the comparison bridge, and direct callers — lands
        # on the same real domain instead of fragmenting across case variants.
        context = (context or "general").strip().lower() or "general"
        key = f"{context}|{strategy}"
        st = self._policies.setdefault(key, {
            "context": context, "strategy": strategy,
            "uses": 0, "successes": 0, "failures": 0, "neutrals": 0,
            "quality_sum": 0.0, "evidence": 0.0, "preference": None,
            "measured_quality_sum": 0.0, "measured_quality_n": 0,
            "generalized": generalize, "created_at": _now(), "last_outcome_at": 0.0,
        })
        st["uses"] = int(st.get("uses") or 0) + 1
        st["last_outcome_at"] = _now()
        if sign == "success":
            st["successes"] = int(st.get("successes") or 0) + 1
        elif sign == "failure":
            st["failures"] = int(st.get("failures") or 0) + 1
        else:
            st["neutrals"] = int(st.get("neutrals") or 0) + 1
        if quality is not None:
            st["quality_sum"] = round(float(st.get("quality_sum") or 0.0) + quality, 4)
            st["evidence"] = round(
                float(st.get("evidence") or 0.0) + max(0.0, quality - 0.5) * 2.0, 4)
            if sign in ("success", "failure") and "measured_quality_sum" in st:
                st["measured_quality_sum"] = round(
                    float(st["measured_quality_sum"]) + quality, 4)
                st["measured_quality_n"] = int(st.get("measured_quality_n") or 0) + 1
        st["preference"] = self._preference(st)
        if not generalize:
            self._events.append({
                "event_id": event_id or _event_id(),
                "event_type": "reasoning.outcome",
                "context": context, "strategy": strategy,
                "sign": sign, "quality": quality,
                "source_id": source_id or "",
                "timestamp": timestamp or _now(),
            })
        return st

    def _backfill_measured_quality(self) -> None:
        """Rebuild the measured-outcome quality of entries saved before it
        existed, only when the event log holds every use of the entry;
        otherwise the entry keeps the legacy formula (nothing estimated)."""
        by_key: Dict[str, List[Dict[str, Any]]] = {}
        for e in self._events:
            if e.get("event_type") == "reasoning.outcome":
                by_key.setdefault(
                    f"{e.get('context')}|{e.get('strategy')}", []).append(e)
        for key, st in self._policies.items():
            if "measured_quality_sum" in st:
                continue
            evs = by_key.get(key, [])
            if len(evs) != int(st.get("uses") or 0):
                continue
            measured = [float(e["quality"]) for e in evs
                        if e.get("sign") in ("success", "failure")
                        and e.get("quality") is not None]
            st["measured_quality_sum"] = round(sum(measured), 4)
            st["measured_quality_n"] = len(measured)
            st["preference"] = self._preference(st)

    @staticmethod
    def _preference(st: Dict[str, Any]) -> Optional[float]:
        uses = int(st.get("uses") or 0)
        if uses == 0:
            return None
        if "measured_quality_sum" in st:
            # a neutral outcome (same confidence as before) is no evidence
            # either way: it counts as a use but never dilutes the preference
            n = int(st.get("measured_quality_n") or 0)
            quality_mean = float(st["measured_quality_sum"]) / n if n else 0.5
        else:
            # legacy entry whose events could not rebuild the measured split
            quality_mean = (float(st.get("quality_sum") or 0.0) / uses)
        failures = int(st.get("failures") or 0)
        penalty = 0.35 * min(1.0, failures / max(1, uses))
        return _clamp(quality_mean - penalty)

    def strategy_preference(self, context: str, strategy: str) -> Optional[float]:
        st = self._policies.get(f"{(context or 'general').strip().lower() or 'general'}|{strategy}")
        return st.get("preference") if st else None

    def context_evidence(self, context: str) -> Dict[str, Any]:
        """Evidence per strategy for a context (only real counts).

        Matches the write-side normalization: outcomes are recorded under the
        lowercase canonical key (record_outcome → label.lower(), comparison →
        lowercase plan domain), so reads normalize the requested context the
        same way, otherwise case-variant queries fragment one real domain.
        """
        context = (context or "general").strip().lower()
        out: Dict[str, Any] = {}
        for key, st in self._policies.items():
            if st.get("context") == context and int(st.get("uses") or 0) > 0:
                out[st["strategy"]] = dict(st)
        return out

    def preferred_order(self, context: str,
                        candidates: Sequence[str] = REASONING_STRATEGIES,
                        default: Sequence[str] = DEFAULT_STRATEGY_ORDER) -> List[str]:
        """Strategy execution order for the router.

        Returns the default order UNLESS real evidence (>= MIN_EVIDENCE_USES
        in this context) shows a measurable preference gap on an EXECUTABLE
        OUTPUT strategy: then the evidence-backed output strategies are
        re-ranked by preference. Traced-only strategies (GRAPH_CONCEPT,
        DOMAIN_COMPOSITION, INTENT_BUILDER, ONTOLOGY_TRAVERSAL) keep their
        real evidence/preference in context_evidence but can never trigger a
        reorder (SELECTED == ENGAGED: only strategies _run_reasoning executes
        drive behavior). Without experience the router behaves exactly as
        before (I-BEH-1).

        Convergence (contraction) barrier: a reorder that returns the context
        to an order already chosen in the past (a *re-visit*) is refused after
        ``MAX_REORDER_COOLDOWN`` distinct reorders — a re-visit is an
        oscillation A→B→A with no fixed point. "Cooldown" here is a count of
        fresh (never-before-seen) distinct orders since the earlier state, NOT
        a wall-clock timer: it measures how far the walk has moved away from
        the revisited state, so the barrier only fires once the context has
        demonstrably travelled past it. This prevents a persistent A→B→A→B
        cycle (the BehavioralAdaptation non-convergence risk): the router can
        only move monotonically toward a fixed order, never chase its own
        tail.
        """
        context = (context or "general").strip()
        ev = self.context_evidence(context)
        source = "context"
        if not ev and context != "general":
            # weak cross-context transfer: an equivalent problem in a NEW
            # context observes the learned strategy preference via the
            # 'general' aggregate (real, measured generalization).
            ev = self.context_evidence("general")
            source = "generalized"
        if not ev:
            return list(default)
        usable = {s: st for s, st in ev.items()
                  if s in EXECUTABLE_OUTPUT_STRATEGIES
                  and int(st.get("uses") or 0) >= MIN_EVIDENCE_USES}
        if not usable:
            return list(default)
        pref = {s: (st.get("preference") or 0.5) for s, st in usable.items()}
        best = max(pref.items(), key=lambda kv: kv[1])
        if best[1] <= 0.5 + MIN_EVIDENCE_DELTA:
            return list(default)
        # only reorder the executable output strategies by preference; traced
        # strategies keep their default positions (SELECTED == ENGAGED)
        order = [s for s in default if s in pref]
        order.sort(key=lambda s: -pref[s])
        rest = [s for s in default if s not in pref]
        chosen = order + rest
        if chosen == list(default):
            return list(default)
        # ── contraction barrier (anti-oscillation) ──────────────────────
        # A reorder that returns the context to an *earlier* chosen order
        # (i.e. reproduces a previously recorded state) is a cycle: default→
        # A→B→A. To keep the dynamics contractive, such a return is refused
        # and the last chosen order is held, unless enough fresh reorders
        # (MAX_REORDER_COOLDOWN) accumulated after that earlier state.
        history = self._last_orders(context)
        if len(history) >= MAX_REORDER_COOLDOWN + 1:
            prior = [list(o) for o in history[:-1]]
            if chosen in prior:
                # The winning order already held before: returning to it after
                # an intervening different order is an oscillation. Each new
                # chosen order is strictly novel, so the sequence cannot cycle.
                self._cooldown_hits[context] = self._cooldown_hits.get(context, 0) + 1
                self._contraction_until[context] = time.time() + MAX_CONTRACTION_HOLD_SECONDS
                self.save()
                return list(history[-1])
        self._record_order(context, chosen)
        self._last_generalization_source = source
        return chosen

    def _last_orders(self, context: str) -> List[List[str]]:
        return [list(o) for o in
                self._order_history.get((context or "general").strip(), [])]

    def contraction_hold(self, context: str,
                     now: Optional[float] = None) -> float:
        """Remaining seconds of S5 contraction-hold for a context (0 = none).

        When the anti-oscillation barrier refuses a reorder, exploration in
        that context is frozen for MAX_CONTRACTION_HOLD_SECONDS so the whole
        behavior graph (preferred order + exploration budget) contracts
        together toward the fixed point."""
        ctx = (context or "general").strip() or "general"
        until = self._contraction_until.get(ctx, 0.0)
        remaining = (until - (time.time() if now is None else now))
        return max(0.0, remaining)

    def _record_order(self, context: str, chosen: Sequence[str]) -> None:
        context = (context or "general").strip()
        order = list(chosen)
        cached = self._order_history.setdefault(context, [])
        if cached and cached[-1] == order:
            return
        cached.append(order)
        cached[:] = cached[-self._config_history_cap():]

    def convergence_report(self, context: str,
                           default: Sequence[str] = DEFAULT_STRATEGY_ORDER) -> Dict[str, Any]:
        """Audit the contraction invariant for a context's decision history.

        ``orders_convergent`` encodes the requirement: the sequence of chosen
        strategy orders must settle on a fixed point (never re-visit a past
        state). The report is causal: it exposes the timestamp, the explicit
        invariant status, the number of reorders refused by the barrier
        (``cooldown_hits``) and the Kendall distance from the default, so an
        audit can trace *why* the dynamics stopped or stayed stable, not just
        *that* they did.
        """
        history = self._last_orders(context)
        steps = ([default] + history) if history else []
        conv = orders_convergent(steps) if history else True
        status = "convergent" if conv else "cycle_detected"
        distance = order_distance(list(default), history[-1]) if history else 0
        return {
            "context": (context or "general").strip(),
            "timestamp": _now(),
            "status": status,
            "orders": [list(o) for o in steps],
            "order_count": len(history),
            "distance_from_default": distance,
            "cooldown_hits": self._cooldown_hits.get((context or "general").strip(), 0),
            "recent_decisions": [
                {k: d.get(k) for k in ("event_id", "timestamp", "behavior_changed",
                                       "chosen_order")}
                for d in self.decisions((context or "general").strip())[-4:]
            ],
        }

    def decision_record(self, context: str, *, default_order: Sequence[str],
                        chosen_order: Sequence[str], why: str,
                        evidence: List[Dict[str, Any]],
                        behavior_changed: bool) -> Dict[str, Any]:
        """Append a real reasoning decision to the context ledger."""
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "context": (context or "general").strip(),
            "default_order": list(default_order),
            "chosen_order": list(chosen_order),
            "behavior_changed": behavior_changed,
            "why": why,
            "evidence": evidence[-6:],
        }
        self._decisions.setdefault(entry["context"], []).append(entry)
        self._decisions[entry["context"]] = self._decisions[entry["context"]][-self._max_entries:]
        self._events.append({**entry, "event_type": "reasoning.decision"})
        self._events = self._events[-self._max_entries:]
        self.save()
        return entry

    def decisions(self, context: str) -> List[Dict[str, Any]]:
        return list(self._decisions.get((context or "general").strip(), []))

    def overview(self) -> Dict[str, Any]:
        contexts = sorted({st.get("context", "general")
                           for st in self._policies.values()})
        return {
            "contexts": contexts,
            "strategies": list(REASONING_STRATEGIES),
            "policies": {k: dict(v) for k, v in self._policies.items()
                         if int(v.get("uses") or 0) > 0},
            "decisions": sum(len(v) for v in self._decisions.values()),
            "events": len(self._events),
        }

    def reset(self) -> None:
        self._policies = {}
        self._decisions = {}
        self._events = []
        self._comparison_seen = set()
        self._last_generalization_source = "context"
        self._order_history = {}
        self._cooldown_hits = {}
        self._contraction_until = {}
        self.save()


class BehavioralAdaptationEngine:
    """Meta-network + behavior-level tracker built on real evidence.

    - ``decide`` computes Ch(t) from real concept metrics and records the
      adaptation mode (NO CHANGE / MINOR / REINFORCE / RESTRUCTURE /
      REPROCESS) with its dominant driver.
    - ``behavior_level`` classifies each knowledge item LEVEL 0..4 from real
      evidence (never a fabricated claim).
    - ``what_changed`` reports per-dimension before/after for the frontend
      "WHAT CHANGED?" panel — including the honest
      "Retrieval policy only. No evidence of deeper cognitive adaptation."
    """

    def __init__(self, data_dir: Optional[str] = None,
                 file_name: str = "behavioral_adaptation.json",
                 event_bus: Any = None) -> None:
        self._data_dir = os.path.abspath(data_dir or default_data_dir())
        self._file = os.path.join(self._data_dir, file_name)
        self.event_bus = event_bus
        self._reuse: Any = None
        self._adaptation: Any = None
        self._network: Any = None
        self._cognitive_state: Any = None
        self._source_continuum: Any = None
        self._policy: Any = None
        # concept -> meta decisions (append-only)
        self._meta: Dict[str, List[Dict[str, Any]]] = {}
        # concept -> recorded behavior changes (append-only)
        self._behavior_changes: Dict[str, List[Dict[str, Any]]] = {}
        self._events: List[Dict[str, Any]] = []
        self._load()

    # ── wiring ──────────────────────────────────────────────────────────
    def set_reuse_store(self, store: Any = None) -> None:
        self._reuse = store

    def set_adaptation_store(self, store: Any = None) -> None:
        self._adaptation = store

    def set_network_service(self, service: Any = None) -> None:
        self._network = service

    def set_cognitive_state(self, state: Any = None) -> None:
        self._cognitive_state = state

    def set_source_continuum(self, sc: Any = None) -> None:
        self._source_continuum = sc

    def set_reasoning_policy(self, policy: Any = None) -> None:
        self._policy = policy

    # ── persistence ─────────────────────────────────────────────────────
    def _load(self) -> None:
        try:
            if os.path.exists(self._file):
                with open(self._file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._meta = dict(data.get("meta") or {})
                self._behavior_changes = dict(data.get("behavior_changes") or {})
                self._events = list(data.get("events") or [])
        except Exception:
            log.debug("behavioral_adaptation: load failed", exc_info=True)

    @staticmethod
    def _mark_dirty() -> None:
        """Register this store's module in the central dirty set (see
        ``CognitiveAdaptationStore._mark_dirty`` for rationale)."""
        try:
            from core.persistence import mark_dirty
            mark_dirty("behavioral_adaptation")
        except Exception:
            log.debug("behavioral_adaptation: mark_dirty failed", exc_info=True)

    def save(self) -> None:
        self._mark_dirty()
        try:
            write_state_artifact(self._file, {
                "meta": {k: v[-self._max():] for k, v in self._meta.items()},
                "behavior_changes": {k: v[-self._max():]
                                     for k, v in self._behavior_changes.items()},
                "events": self._events[-self._max():],
            }, ensure_ascii=False, default=str, indent=None, artifact="behavioral_adaptation.json")
        except Exception:
            log.debug("behavioral_adaptation: save failed", exc_info=True)

    def _max(self) -> int:
        return 2000

    def to_dict(self) -> Dict[str, Any]:
        return {
            "meta": self._meta,
            "behavior_changes": self._behavior_changes,
            "events": self._events[-self._max():],
        }

    def restore(self, data: Optional[Dict[str, Any]]) -> None:
        if not data:
            return
        self._meta = dict(data.get("meta") or {})
        self._behavior_changes = dict(data.get("behavior_changes") or {})
        self._events = list(data.get("events") or [])

    # ── meta-network decision (Ch(t)) ───────────────────────────────────
    def decide(self, concept: str, *, error: Optional[float] = None,
               doubt: Optional[float] = None, stress: Optional[float] = None,
               performance: Optional[float] = None,
               stability: Optional[float] = None,
               trigger: str = "experience") -> Dict[str, Any]:
        """Compute Ch(t) from real metrics and choose the adaptation mode.

        Missing metrics fall back to the real concept evidence (reuse
        effectiveness / adaptation state) — never to fabricated values.
        """
        concept = (concept or "").strip()
        if not concept:
            return {"concept": "", "mode": MODE_NO_CHANGE, "ch": 0.0}
        if self._reuse is not None:
            eff = self._reuse.effectiveness(concept)
            if error is None:
                error = eff.get("error_delta")
            if performance is None:
                cd = eff.get("confidence_delta")
                if cd is not None:
                    performance = _clamp(0.5 + float(cd) * 2.0)
        if self._adaptation is not None:
            st = getattr(self._adaptation, "_adaptations", {}).get(concept, {})
            if doubt is None:
                doubt = 1.0 - (float(st.get("confidence_effective") or 0.0))
            if stability is None:
                stability = 1.0 - min(1.0, int(st.get("contradictions") or 0) * 0.5)
            if stress is None:
                stress = min(1.0, float(st.get("failed_uses") or 0) * 0.5)

        E = _clamp(error) if error is not None else 0.0
        D = _clamp(doubt) if doubt is not None else 0.0
        S = _clamp(stress) if stress is not None else 0.0
        P = _clamp(performance) if performance is not None else 0.5
        B = _clamp(stability) if stability is not None else 1.0

        ch = round(
            CH_E * E + CH_D * D + CH_S * S + CH_P * (1.0 - P) + CH_B * (1.0 - B), 4)
        mode = MODE_NO_CHANGE
        for threshold, m in META_THRESHOLDS:
            if ch < threshold:
                mode = m
                break
        drivers = {
            "error": round(CH_E * E, 4),
            "doubt": round(CH_D * D, 4),
            "stress": round(CH_S * S, 4),
            "performance_gap": round(CH_P * (1.0 - P), 4),
            "instability": round(CH_B * (1.0 - B), 4),
        }
        dominant = max(drivers, key=lambda k: drivers[k])
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "concept": concept,
            "mode": mode,
            "ch": ch,
            "components": {
                "E": E, "D": D, "sigma": S, "P": P, "B": B,
            },
            "drivers": drivers,
            "dominant_driver": dominant,
            "trigger": trigger,
            "reason": (
                f"Ch(t)={ch} dominated by {dominant} ({drivers[dominant]:.3f}); "
                f"mode={mode}"
            ),
        }
        self._meta.setdefault(concept, []).append(entry)
        self._meta[concept] = self._meta[concept][-self._max():]
        self._record_event(entry, event_type="meta.decision")
        self.save()
        return entry

    def meta_decisions(self, concept: str) -> List[Dict[str, Any]]:
        return list(self._meta.get((concept or "").strip(), []))

    # ── behavior level (LEVEL 0..4) ─────────────────────────────────────
    def behavior_level(self, concept: str) -> Dict[str, Any]:
        """Classify a knowledge item LEVEL 0..4 from real evidence only."""
        concept = (concept or "").strip()
        evidence: Dict[str, Any] = {}
        level = LEVEL_0

        # LEVEL 0 — knowledge stored
        kg_node = False
        if self._adaptation is not None:
            kg_node = self._adaptation._kg_node(concept) is not None
        if kg_node:
            level = LEVEL_0
        evidence["knowledge_stored"] = kg_node

        # LEVEL 1 — knowledge reused
        uses = 0
        if self._reuse is not None:
            uses = self._reuse.uses(concept)
        if uses >= 1 and level < LEVEL_1:
            level = LEVEL_1
        evidence["reused"] = uses

        # LEVEL 2 — utility learned (real measured effectiveness)
        measured = False
        if self._reuse is not None:
            measured = bool(self._reuse.effectiveness(concept).get("measured"))
        if measured and level < LEVEL_2:
            level = LEVEL_2
        evidence["utility_measured"] = measured

        # LEVEL 3 — cognitive policy adapted (retrieval overlay / neural)
        overlay_adapted = False
        if self._adaptation is not None:
            overlay_adapted = (
                self._adaptation.retrieval_priority(concept) is not None)
        if overlay_adapted and level < LEVEL_3:
            level = LEVEL_3
        evidence["policy_adapted"] = overlay_adapted

        # LEVEL 4 — observable behavioral change (real decision difference)
        behavior_changed = len(self._behavior_changes.get(concept, [])) > 0
        policy_pref = False
        if self._policy is not None and hasattr(self._policy, "context_evidence"):
            policy_pref = bool(self._policy.context_evidence(concept))
        if (behavior_changed or policy_pref) and level < LEVEL_4:
            # behavioral change requires a real recorded decision difference
            if behavior_changed:
                level = LEVEL_4
        evidence["behavior_changed"] = behavior_changed
        evidence["reasoning_policy_evidence"] = policy_pref
        return {
            "concept": concept,
            "level": level,
            "label": f"LEVEL {level}",
            "evidence": evidence,
        }

    def levels(self) -> Dict[int, List[str]]:
        out: Dict[int, List[str]] = {}
        concepts = set()
        if self._adaptation is not None:
            concepts |= set(self._adaptation._adaptations.keys())
        concepts |= set(self._behavior_changes.keys())
        for c in sorted(concepts):
            lv = self.behavior_level(c)
            out.setdefault(lv["level"], []).append(c)
        return out

    # ── WHAT CHANGED? (per-dimension before/after, real only) ───────────
    def what_changed(self, concept: str) -> Dict[str, Any]:
        """Honest per-dimension report. Every dimension is either measured
        (real before/after) or explicitly 'unchanged'/'not measurable'."""
        concept = (concept or "").strip()
        dims: Dict[str, Any] = {}

        # retrieval
        if self._adaptation is not None:
            st = self._adaptation._adaptations.get(concept, {})
            if st.get("initialized"):
                base = self._adaptation._base_confidence(concept)
                dims["retrieval"] = {
                    "before": st.get("confidence_before_base") or base,
                    "after": self._adaptation.effective_confidence(concept),
                    "changed": self._adaptation.retrieval_priority(concept) is not None,
                }
            else:
                dims["retrieval"] = {"before": None, "after": None,
                                     "changed": False, "note": "no reuse evidence"}

        # concept utility
        if self._adaptation is not None:
            st = self._adaptation._adaptations.get(concept, {})
            dims["concept_utility"] = {
                "before": st.get("utility_effective"),
                "after": self._adaptation.effective_utility(concept),
                "changed": st.get("utility_effective") is not None,
            }

        # relation strength (real KG relations touched by adaptation events)
        relations: List[Dict[str, Any]] = []
        if self._adaptation is not None:
            for ev in self._adaptation._events:
                if ev.get("concept_label") == concept and ev.get("event_type") == "knowledge.adapted":
                    affected = ev.get("provenance") or {}
                    if isinstance(affected, dict) and affected.get("relations"):
                        relations = list(affected["relations"])
        dims["relations"] = {
            "before": relations,
            "after": relations,
            "changed": bool(relations),
            "note": "overlay only — KG relation strength is KAE authority" if relations else "",
        }

        # reasoning preference
        pref_changed = False
        default_order = list(DEFAULT_STRATEGY_ORDER)
        chosen_order = list(DEFAULT_STRATEGY_ORDER)
        if self._policy is not None and hasattr(self._policy, "decisions"):
            decs = self._policy.decisions(concept)
            if decs:
                last = decs[-1]
                default_order = list(last.get("default_order") or DEFAULT_STRATEGY_ORDER)
                chosen_order = list(last.get("chosen_order") or DEFAULT_STRATEGY_ORDER)
                pref_changed = bool(last.get("behavior_changed"))
        dims["reasoning_preference"] = {
            "before": default_order,
            "after": chosen_order,
            "changed": pref_changed,
        }

        # neural
        neural: Dict[str, Any] = {"before": None, "after": None, "changed": False}
        if self._network is not None:
            try:
                st = self._network.get_state() if hasattr(self._network, "get_state") else {}
                nets = st.get("networks") or {}
                concept_like = [n for n in nets
                                if concept.lower() in n.lower()]
                if concept_like:
                    neural["changed"] = True
                    neural["before"] = None
                    neural["after"] = {
                        n: {"experience": nets[n].get("experience_count"),
                            "metrics": {k: v for k, v in (nets[n].get("metrics") or {}).items()
                                        if k in ("reuse_outcome", "reuse_confidence")}}
                        for n in concept_like[:3]}
            except Exception:
                neural["note"] = "not measurable"
        dims["neural"] = neural

        # cognitive state
        cs_dims: Dict[str, Any] = {}
        if self._cognitive_state is not None and hasattr(self._cognitive_state, "to_dict"):
            cs = self._cognitive_state.to_dict() or {}
            exp = cs.get("experience") or {}
            cs_dims = {
                "E": exp.get("learning_deltas", 0),
                "last_learning": exp.get("last_learning"),
                "last_concept": exp.get("last_concept"),
                "N_M_C_L_W_I_G_A_changed": False,
            }
        dims["cognitive_state"] = cs_dims

        # identity (must remain stable)
        identity = "stable"
        if self._cognitive_state is not None and hasattr(self._cognitive_state, "to_dict"):
            idt = (self._cognitive_state.to_dict() or {}).get("identity") or {}
            identity = "stable" if idt else "unavailable"
        dims["identity"] = identity

        # why + evidence
        why: Dict[str, Any] = {"reason": "", "evidence": []}
        if self._adaptation is not None:
            why = self._adaptation.why_changed(concept)

        changed_dims = [k for k, v in dims.items()
                        if isinstance(v, dict) and v.get("changed")]
        return {
            "concept": concept,
            "changed_dimensions": changed_dims,
            "dimensions": dims,
            "why": why,
            "statement": self._statement(concept, changed_dims, dims),
        }

    @staticmethod
    def _statement(concept: str, changed_dims: List[str],
                   dims: Dict[str, Any]) -> str:
        if changed_dims and set(changed_dims) <= {"retrieval", "concept_utility"}:
            return (
                "Retrieval policy only. "
                "No evidence of deeper cognitive adaptation."
            )
        if changed_dims:
            return ("AEON changed along: " + ", ".join(sorted(changed_dims)) + ".")
        return "No behavioral change detected."

    # ── behavior.changed (real decision difference only) ────────────────
    def record_behavior_change(self, concept: str, *, strategy: str,
                               default_order: Sequence[str],
                               chosen_order: Sequence[str],
                               evidence: List[Dict[str, Any]],
                               why: str) -> Dict[str, Any]:
        """Emit `behavior.changed` ONLY when a real decision differed from
        the default because of learned evidence (I-BEH-9)."""
        entry = {
            "event_id": _event_id(),
            "timestamp": _now(),
            "concept": (concept or "").strip(),
            "strategy": strategy,
            "default_order": list(default_order),
            "chosen_order": list(chosen_order),
            "why": why,
            "evidence": evidence[-8:],
        }
        self._behavior_changes.setdefault(entry["concept"].strip().lower()
                                          or "", []).append(entry)
        self._behavior_changes[entry["concept"].strip().lower()] = \
            self._behavior_changes[entry["concept"].strip().lower()][-self._max():]
        self._record_event(entry, event_type="behavior.changed")
        if self.event_bus is not None:
            try:
                self.event_bus.publish("behavior.changed", dict(entry),
                                       source="behavioral_adaptation")
            except Exception:
                log.debug("behavioral_adaptation: publish failed", exc_info=True)
        self.save()
        return entry

    def behavior_changes(self, concept: str) -> List[Dict[str, Any]]:
        """Recorded behavior.changed entries for a concept.

        Matches the write-side normalization: the router records under the
        lowercase canonical decision context (``_plan_context_key``), so reads
        normalize the requested concept the same way as ``context_evidence`` /
        ``preferred_order`` — otherwise a mixed-case read (e.g. the asked
        concept label) misses the real entries and the reorder becomes
        unobservable to the self-correction ledger.
        """
        return list(self._behavior_changes.get(
            (concept or "").strip().lower(), []))

    # ── observability ───────────────────────────────────────────────────
    def _record_event(self, entry: Dict[str, Any],
                      event_type: str = "behavioral") -> None:
        self._events.append({**entry, "event_type": event_type})
        self._events = self._events[-self._max():]

    def overview(self) -> Dict[str, Any]:
        return {
            "behavior_changed_concepts": len(self._behavior_changes),
            "meta_decisions": sum(len(v) for v in self._meta.values()),
            "levels": self.levels(),
            "events": len(self._events),
        }

    def reset(self) -> None:
        self._meta = {}
        self._behavior_changes = {}
        self._events = []
        self.save()

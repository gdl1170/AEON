"""The declarative phase contract for the /ask cognitive pipeline.

One authority for:

* the 21 phases the router actually traces (their name, category, activation
  condition, failure policy, confidence policy, stage and dependencies),
* the confidence caps a degraded pipeline may claim (1.0 / 0.60 / 0.35),
* the outcome vocabulary a reader of the request ledger sees
  (executed / skipped_condition / skipped_dependency / failed / degraded).

The module is deliberately free of HTTP, router or store knowledge so it can be
tested as a pure unit. ``cognitive_router.py`` aliases the registry instead of
restating the classification: a phase added here is classified everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

# ── Categories ────────────────────────────────────────────────────────────
EVIDENCE = "evidence"
ADVISORY = "advisory"

# ── Confidence caps (the epistemic contract) ──────────────────────────────
CAP_HEALTHY = 1.0
CAP_ADVISORY_FAILED = 0.60
CAP_EVIDENCE_FAILED = 0.35

# ── Outcome vocabulary ────────────────────────────────────────────────────
EXECUTED = "executed"
SKIPPED_CONDITION = "skipped_condition"
SKIPPED_DEPENDENCY = "skipped_dependency"
FAILED = "failed"
DEGRADED = "degraded"

# ── Failure policies ──────────────────────────────────────────────────────
EVIDENCE_POLICY = "fail_open_cap_evidence"
ADVISORY_POLICY = "fail_open_cap_advisory"


@dataclass(frozen=True)
class PhaseDefinition:
    """The verifiable contract of a single cognitive phase."""

    name: str
    category: str
    condition: str
    failure_policy: str
    confidence_policy: str
    stage: str
    dependencies: Tuple[str, ...] = ()

    @property
    def is_evidence(self) -> bool:
        return self.category == EVIDENCE

    @property
    def is_advisory(self) -> bool:
        return self.category == ADVISORY


def _phase(
    name: str,
    category: str,
    condition: str,
    stage: str,
    dependencies: Tuple[str, ...] = (),
) -> PhaseDefinition:
    is_evidence = category == EVIDENCE
    return PhaseDefinition(
        name=name,
        category=category,
        condition=condition,
        failure_policy=EVIDENCE_POLICY if is_evidence else ADVISORY_POLICY,
        confidence_policy="caps_confidence" if is_evidence else "warn_only",
        stage=stage,
        dependencies=dependencies,
    )


# The 21 phases, in execution order, exactly as the router traces them.
PHASES: List[PhaseDefinition] = [
    # ── Phase −1: ethics gate (advisory: a refusal is a valid outcome) ──
    _phase("ethics", ADVISORY,
           "formal protocol transition available", "comprensione"),
    # ── Phase 0: everyday chat turns (advisory) ──
    _phase("conversational_turn", ADVISORY,
           "query is a conversational turn", "comprensione"),
    # ── Phase 1: language understanding (evidence) ──
    _phase("language_engine", EVIDENCE,
           "always", "comprensione"),
    # ── Phase 1b: domain knowledge (evidence) ──
    _phase("domain_knowledge", EVIDENCE,
           "query targets a consolidated domain", "comprensione",
           ("language_engine",)),
    # ── Phase 1c: self knowledge (evidence) ──
    _phase("self_reflection", EVIDENCE,
           "query targets the system's own state", "comprensione",
           ("language_engine",)),
    # ── Phase 2: intent classification (advisory) ──
    _phase("intent_classifier", ADVISORY,
           "always", "comprensione"),
    # ── Phase 2b: query normalization (advisory) ──
    _phase("query_normalizer", ADVISORY,
           "always", "comprensione"),
    # ── Phase 3: entity resolution (evidence) ──
    _phase("entity_resolution", EVIDENCE,
           "query carries entity mentions", "comprensione",
           ("query_normalizer",)),
    # ── Phase 4: concept extraction (evidence) ──
    _phase("concept_extraction", EVIDENCE,
           "query carries resolvable concepts", "comprensione",
           ("entity_resolution",)),
    # ── Phase 5: semantic query understanding (evidence) ──
    _phase("semantic_query_understanding", EVIDENCE,
           "always", "comprensione",
           ("concept_extraction",)),
    # ── Phase 6: knowledge sufficiency (evidence) ──
    _phase("knowledge_sufficiency", EVIDENCE,
           "always", "verifica",
           ("semantic_query_understanding",)),
    # ── Phase 7: memory retrieval (evidence) ──
    _phase("memory_retrieval", EVIDENCE,
           "always", "verifica",
           ("semantic_query_understanding",)),
    # ── Phase 8: knowledge graph grounding (evidence) ──
    _phase("knowledge_graph", EVIDENCE,
           "always", "verifica",
           ("concept_extraction",)),
    # ── Phase 9: causal reasoning (evidence) ──
    _phase("causal_reasoning", EVIDENCE,
           "intent requires causal reasoning", "verifica",
           ("knowledge_graph",)),
    # ── Phase 10: knowledge relevance filter (evidence) ──
    _phase("knowledge_relevance_filter", EVIDENCE,
           "retrieved knowledge present", "verifica",
           ("memory_retrieval", "knowledge_graph")),
    # ── Phase 11: semantic relevance validation (evidence) ──
    _phase("semantic_relevance_validation", EVIDENCE,
           "retrieved documents present", "verifica",
           ("knowledge_relevance_filter",)),
    # ── Phase 12: knowledge grounding (evidence) ──
    _phase("knowledge_grounding", EVIDENCE,
           "knowledge available", "verifica",
           ("knowledge_graph", "knowledge_relevance_filter")),
    # ── Phase 13: reasoning (evidence) ──
    _phase("reasoning", EVIDENCE,
           "intent requires reasoning", "verifica",
           ("knowledge_graph",)),
    # ── Phase 14: simulation (evidence) ──
    _phase("simulation", EVIDENCE,
           "intent requires simulation", "verifica",
           ("reasoning",)),
    # ── Phase 15: reflection (advisory) ──
    _phase("reflection", ADVISORY,
           "intent requires reflection", "composizione"),
    # ── Phase 16: what-if (advisory) ──
    _phase("what_if", ADVISORY,
           "query is a what-if", "composizione"),
]

PHASE_INDEX: Dict[str, PhaseDefinition] = {p.name: p for p in PHASES}
PHASE_NAMES: Tuple[str, ...] = tuple(p.name for p in PHASES)

EVIDENCE_PHASES: Tuple[str, ...] = tuple(p.name for p in PHASES if p.is_evidence)
ADVISORY_PHASES: frozenset = frozenset(p.name for p in PHASES if p.is_advisory)


# ── Lookup ────────────────────────────────────────────────────────────────
def phase(name: str) -> Optional[PhaseDefinition]:
    """The definition for ``name``, or None when the phase is unknown."""
    return PHASE_INDEX.get(name)


def unclassified(names: Iterable[str]) -> Tuple[str, ...]:
    """Names that the registry does not classify (should be empty)."""
    known = set(PHASE_NAMES)
    return tuple(n for n in names if n not in known)


# ── Failure policy ────────────────────────────────────────────────────────
def failure_policy_for(name: str) -> str:
    """The failure policy for ``name``.

    An unknown phase defaults to the STRICTEST reading (the evidence policy):
    an unclassified failure must never be the reason a claim stays high.
    """
    definition = PHASE_INDEX.get(name)
    return definition.failure_policy if definition else EVIDENCE_POLICY


# ── Confidence cap ────────────────────────────────────────────────────────
def confidence_cap(failed_phases: Iterable[str]) -> float:
    """The ceiling a pipeline may claim given the phases that failed.

    * nothing failed -> CAP_HEALTHY (1.0)
    * only advisory phases failed -> CAP_ADVISORY_FAILED (0.60)
    * any evidence (or unknown) phase failed -> CAP_EVIDENCE_FAILED (0.35)

    Evidence dominates: if both kinds failed, the evidence cap wins.
    """
    failed = list(failed_phases)
    if not failed:
        return CAP_HEALTHY
    for name in failed:
        definition = PHASE_INDEX.get(name)
        # Unknown phase -> evidence (strictest).
        if definition is None or definition.is_evidence:
            return CAP_EVIDENCE_FAILED
    return CAP_ADVISORY_FAILED


# ── Outcomes ──────────────────────────────────────────────────────────────
def outcome_for(
    failed: bool,
    skipped_condition: bool = False,
    skipped_dependency: bool = False,
) -> str:
    """The outcome label for a phase, from its execution facts.

    A phase that was not activated is NOT a failure: it never produced (or
    failed to produce) anything.
    """
    if failed:
        return FAILED
    if skipped_condition:
        return SKIPPED_CONDITION
    if skipped_dependency:
        return SKIPPED_DEPENDENCY
    return EXECUTED


def _outcome_from_step(step: Dict[str, Any]) -> str:
    status = str(step.get("status") or "").strip().lower()
    if status == "failed":
        return FAILED
    if status == "degraded":
        return DEGRADED
    if status == "skipped":
        reason = str(step.get("reason") or "").strip().lower()
        if "insufficient" in reason or "dependency" in reason or "dipendenz" in reason:
            return SKIPPED_DEPENDENCY
        return SKIPPED_CONDITION
    # completed / blocked / no_output / anything else that ran is an execution.
    return EXECUTED


def outcomes_from_trace(steps: Iterable[Dict[str, Any]]) -> Dict[str, str]:
    """Classify ALL 21 phases from the trace the router already writes.

    A phase absent from the trace was not activated -> skipped_condition.
    A phase present is classified from its recorded status. Order follows the
    registry so a reader gets a stable, complete picture.
    """
    observed: Dict[str, str] = {}
    for step in steps or []:
        if not isinstance(step, dict):
            continue
        module = step.get("module")
        if not module:
            continue
        # Last observation wins: a phase re-run after a failure reports its
        # final truth, which is what the ledger should carry.
        observed[str(module)] = _outcome_from_step(step)

    outcomes: Dict[str, str] = {}
    for definition in PHASES:
        outcomes[definition.name] = observed.get(definition.name, SKIPPED_CONDITION)
    return outcomes

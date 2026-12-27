"""Formal knowledge lifecycle (R5).

Every piece of learned knowledge moves through a single, explicit state
machine. The labels and the allowed transitions are the *contract*: no other
module may hop states arbitrarily, silently or without a recorded reason.
The state labels are deliberately distinct from `MemoryTier` (candidate /
short_term / long_term in core.knowledge_consolidation): the lifecycle is the
*epistemic status* ("is this fact validated and consolidated?"), the memory
tier is the *storage strength* ("how retentive is its slot?"). They evolve
independently.

States:
    OBSERVED      a raw assertion was seen (extracted/read/heard). No trust.
    CANDIDATE     promoted from OBSERVED to the candidate store for judging.
    VALIDATED     survived validation (semantic + evidence). Ready to enter KG.
    ACQUIRED      written into the knowledge graph / active knowledge.
    CONSOLIDATED  reinforced across uses/temporal memory (stable, reusable).
    REJECTED      failed validation or was disproved. Terminal unless reopened.
    CONFLICTING   contradicts consolidated knowledge; awaiting arbitration.
    OBSOLETE      superseded/impraticable; historical, no longer queried.

Transition table (from -> {legal to}):

    OBSERVED      -> CANDIDATE | REJECTED
    CANDIDATE     -> VALIDATED | REJECTED | CONFLICTING | OBSERVED
    VALIDATED     -> ACQUIRED | CONFLICTING | OBSOLETE | REJECTED
    ACQUIRED      -> CONSOLIDATED | CONFLICTING | OBSOLETE | REJECTED
    CONSOLIDATED  -> CONFLICTING | OBSOLETE | REJECTED
    REJECTED      -> OBSERVED | OBSOLETE
    CONFLICTING   -> VALIDATED | REJECTED | OBSOLETE
    OBSOLETE      -> (terminal)
"""
from __future__ import annotations

from typing import Dict, FrozenSet, Optional, Tuple

STATE_OBSERVED = "observed"
STATE_CANDIDATE = "candidate"
STATE_VALIDATED = "validated"
STATE_ACQUIRED = "acquired"
STATE_CONSOLIDATED = "consolidated"
STATE_REJECTED = "rejected"
STATE_CONFLICTING = "conflicting"
STATE_OBSOLETE = "obsolete"

LIFECYCLE_STATES: FrozenSet[str] = frozenset({
    STATE_OBSERVED, STATE_CANDIDATE, STATE_VALIDATED, STATE_ACQUIRED,
    STATE_CONSOLIDATED, STATE_REJECTED, STATE_CONFLICTING, STATE_OBSOLETE,
})

# Explicit transition table. Every legal move is listed; anything else is a
# contract violation. This is the single source of truth for `can_transition`.
TRANSITIONS: Dict[str, FrozenSet[str]] = {
    STATE_OBSERVED: frozenset({STATE_CANDIDATE, STATE_REJECTED}),
    STATE_CANDIDATE: frozenset({
        STATE_VALIDATED, STATE_REJECTED, STATE_CONFLICTING, STATE_OBSERVED,
    }),
    STATE_VALIDATED: frozenset({
        STATE_ACQUIRED, STATE_CONFLICTING, STATE_OBSOLETE, STATE_REJECTED,
    }),
    STATE_ACQUIRED: frozenset({
        STATE_CONSOLIDATED, STATE_CONFLICTING, STATE_OBSOLETE, STATE_REJECTED,
    }),
    STATE_CONSOLIDATED: frozenset({
        STATE_CONFLICTING, STATE_OBSOLETE, STATE_REJECTED,
    }),
    STATE_REJECTED: frozenset({STATE_OBSERVED, STATE_OBSOLETE}),
    STATE_CONFLICTING: frozenset({
        STATE_VALIDATED, STATE_REJECTED, STATE_OBSOLETE,
    }),
    STATE_OBSOLETE: frozenset(),
}

# Progression rank for monotonicity checks / reports.
_RANK: Dict[str, int] = {
    STATE_OBSERVED: 0,
    STATE_CANDIDATE: 1,
    STATE_VALIDATED: 2,
    STATE_ACQUIRED: 3,
    STATE_CONSOLIDATED: 4,
    STATE_REJECTED: -1,
    STATE_CONFLICTING: -2,
    STATE_OBSOLETE: -3,
}


# Legacy constant: pre-R5 persisted candidates spell the formal CANDIDATE
# state as "pending". Kept without importing candidate_knowledge to avoid
# coupling at import time; normalize_state is the single mapping point.
_LEGACY_PENDING = "pending"


def is_valid_state(state: Optional[str]) -> bool:
    return normalize_state(state) in LIFECYCLE_STATES


def normalize_state(state: Optional[str]) -> Optional[str]:
    """Map legacy `pending` onto the formal CANDIDATE state.

    Persisted candidates predating R5 use the string "pending"; the formal
    lifecycle table only knows "candidate". Every transition guard and the
    state checks normalize through this function so the legacy spelling never
    produces a false-negative against the R5 table. All other states map 1:1.
    """
    if state == _LEGACY_PENDING:
        return STATE_CANDIDATE
    return state


def can_transition(from_state: str, to_state: str) -> bool:
    """True iff the move is legal per the transition table (legacy `pending`
    is normalized onto the formal CANDIDATE state first)."""
    src = normalize_state(from_state)
    if src not in TRANSITIONS:
        return False
    return normalize_state(to_state) in TRANSITIONS[src]


def require_transition(from_state: str, to_state: str) -> None:
    """Raise ValueError on an illegal transition (used by strict stores)."""
    if not can_transition(from_state, to_state):
        raise ValueError(
            f"Transizione di stato illegale: {normalize_state(from_state)!r} -> "
            f"{normalize_state(to_state)!r} (viola la transition table R5)"
        )


def lifecycle_rank(state: str) -> int:
    """Rank used to compare epistemic progress (higher = more consolidated)."""
    return _RANK.get(normalize_state(state), 0)


def describe_lifecycle() -> Dict[str, Tuple[str, ...]]:
    """Human-readable summary for diagnostics/reports."""
    return {s: tuple(sorted(targets)) for s, targets in TRANSITIONS.items()}

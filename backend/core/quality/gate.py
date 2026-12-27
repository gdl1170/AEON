"""The switch, and the check a candidate must pass before it becomes knowledge.

With ``AEON_KNOWLEDGE_QUALITY`` on, a relation that fails one of the checks on
its meaning stays a pending candidate, with the reason, until a person decides;
and only a different document counts as a confirmation. Off by default:
``run.sh`` turns it on.
"""
from __future__ import annotations

import os
from typing import Any

from core.error_handling import log_silent_error
from core.quality.relations import VALID
from core.validation_pipeline import ValidationContext, Validator, ValidatorResult

FLAG = "AEON_KNOWLEDGE_QUALITY"


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in ("1", "true", "yes", "on")


#: How many candidates that are not validated the archive keeps.
ROOM = 2000


def make_room(store: Any) -> None:
    """Count the limit of the archive only on what it may drop.

    ``CandidateKnowledgeStore`` never drops a validated candidate, so once they
    fill it every new one is dropped on arrival: nothing more would be learned,
    and what waits for a person would be lost.
    """
    if enabled() and store is not None:
        store.max_size = max(store.max_size, store.validated() + ROOM)


def met_again(store: Any, candidate: Any, provenance: Any, sentence: str = "") -> None:
    """A statement already known was met again: is it a confirmation?"""
    if enabled():
        from core.quality.evidence import register_observation

        register_observation(store, candidate, provenance, sentence)
        return
    store.confirm_source(candidate.id)
    store.touch(candidate.id, source_hit=True)


class SemanticGate(Validator):
    """Keeps a doubtful relation out of the graph; rejects nothing."""

    name = "RelationValidationEngine"
    mandatory = False

    def __init__(self, engine: Any) -> None:
        super().__init__()
        self._engine = engine

    def validate(self, candidate: Any, ctx: ValidationContext) -> ValidatorResult:
        if not enabled():
            return ValidatorResult(self.name, "pass", "")
        try:
            make_room(getattr(ctx, "store", None))
            report = self._engine.assess_candidate(candidate)
        except Exception as exc:
            # Unable to judge is not a yes: the candidate waits.
            log_silent_error("quality", "semantic_gate", exc=exc)
            return ValidatorResult(self.name, "pending", "controllo del significato non riuscito: da rivedere")
        if report.verdict == VALID:
            return ValidatorResult(self.name, "pass", "relazione completa e detta dalla frase della fonte")
        reasons = "; ".join(dict.fromkeys(f.reason for f in report.findings))
        return ValidatorResult(self.name, "pending", f"da rivedere: {reasons}", data=report.to_dict())

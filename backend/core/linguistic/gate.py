"""The switch, and where the reading of ALIE meets the acquisition of knowledge.

With ``AEON_LINGUISTIC_ENGINE`` on:

* a relation somebody else read passes only when its own sentence says it, whole
  and as a fact; otherwise it waits as a candidate, with the reason;
* what ALIE reads plainly in the same text is proposed as a candidate too.

Both then go through every check of ``ValidationPipeline`` and ``core.quality``:
ALIE interprets, it does not certify. Off by default; ``run.sh`` turns it on.
"""
from __future__ import annotations

import os
import re
from typing import Any

from core.error_handling import log_silent_error
from core.validation_pipeline import ValidationContext, Validator, ValidatorResult

FLAG = "AEON_LINGUISTIC_ENGINE"
_SHORTENED = re.compile(r"\b(dov|quand)['’](?=\w)", re.IGNORECASE)


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in ("1", "true", "yes", "on")


class LinguisticGate(Validator):
    """Keeps a relation its sentence does not say out of the graph; rejects nothing."""

    name = "LinguisticInterpretation"
    mandatory = False

    def __init__(self, service: Any) -> None:
        super().__init__()
        self._service = service

    def validate(self, candidate: Any, ctx: ValidationContext) -> ValidatorResult:
        if not enabled():
            return ValidatorResult(self.name, "pass", "")
        try:
            judged = self._service.judge(candidate)
        except Exception as exc:
            # Unable to read is not a yes: the candidate waits.
            log_silent_error("linguistic", "gate", exc=exc)
            return ValidatorResult(self.name, "pending", "lettura linguistica non riuscita: da rivedere")
        if judged["passes"]:
            return ValidatorResult(self.name, "pass", judged["reason"], data=judged)
        return ValidatorResult(self.name, "pending", f"lettura da rivedere: {judged['reason']}", data=judged)


def read_question(query: str) -> str:
    """"Dov'è Siena?" written in full, "Dove è Siena?": what answers looks for whole words. Unchanged when the switch is off."""
    return _SHORTENED.sub(lambda m: m.group(1) + ("e " if m.group(1).lower() == "dov" else "o "), query) if enabled() else query


def read_along(acquisition: Any, result: Any, source: str) -> Any:
    """The extraction result with what ALIE reads in the same text. Unchanged when the switch is off."""
    service = getattr(acquisition, "linguistic", None)
    if not enabled() or service is None:
        return result
    try:
        return service.read_along(result, source)
    except Exception as exc:
        log_silent_error("linguistic", "read_along", exc=exc)
        return result

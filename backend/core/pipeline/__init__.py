"""The /ask pipeline's shared substrate.

``phases`` is the declarative phase contract. ``request_context`` is the
per-request scope that makes work observable and deduplicable. Both are
deliberately free of HTTP, router or store knowledge so they can be tested
as pure units.

Ownership, stated so it can be enforced rather than inferred:

* ``CognitiveRouter.process`` owns the cognitive pipeline: the 21 phases, their
  activation conditions, their failures and the confidence they support.
* ``api.routes.ask._ask_sync`` owns the HTTP composition only: it may not run
  a phase the router already runs, and it reaches memory/simulation through
  the request scope so an identical ask is paid once.
* Nothing outside this package may define a phase classification or a
  confidence cap; the router aliases the registry instead of restating it.
"""

from core.pipeline.phases import (  # noqa: F401
    ADVISORY,
    ADVISORY_PHASES,
    CAP_ADVISORY_FAILED,
    CAP_EVIDENCE_FAILED,
    CAP_HEALTHY,
    EVIDENCE,
    EVIDENCE_PHASES,
    PHASE_INDEX,
    PHASE_NAMES,
    PHASES,
    PhaseDefinition,
    confidence_cap,
    failure_policy_for,
    outcome_for,
    outcomes_from_trace,
    phase,
    unclassified,
)
from core.pipeline.request_context import (  # noqa: F401
    RequestContext,
    current_request_context,
    ensure_request_context,
    request_scope,
)

__all__ = [
    "ADVISORY",
    "ADVISORY_PHASES",
    "CAP_ADVISORY_FAILED",
    "CAP_EVIDENCE_FAILED",
    "CAP_HEALTHY",
    "EVIDENCE",
    "EVIDENCE_PHASES",
    "PHASE_INDEX",
    "PHASE_NAMES",
    "PHASES",
    "PhaseDefinition",
    "RequestContext",
    "confidence_cap",
    "current_request_context",
    "ensure_request_context",
    "failure_policy_for",
    "outcome_for",
    "outcomes_from_trace",
    "phase",
    "request_scope",
    "unclassified",
]

# Socrates public acceptance check

## Observed
Using the real public interfaces:

1. `POST /api/v1/kacf/acquire` with `Socrate è un uomo. Tutti gli uomini sono mortali.` returned HTTP 200 and an integrated item.
2. The response reported `validation_status: hypothesis`, confidence `0.541`, phase `integrated`, 6 entities, 7 concepts and 6 relations.
3. `POST /api/v1/ask` for `Socrate è mortale?` returned HTTP 200 but `UNKNOWN`, with no evidence. The positive inferred answer was not produced.

## Root cause confirmed at integration boundary
The KACF orchestrator executes `validate()` and then `consolidate()` unconditionally. The observed item remained `hypothesis`, yet the log reported `Consolidato item ...` and `Integrated ... reason=True`. This path is not equivalent to the authoritative Candidate → VALIDATION=VALIDATED → KAE → verified KG → KnowledgeState chain required by the core contract.

The acquired KACF relations also do not appear in the query router's verified KG context, so the public ask path has no authorized premises to traverse. This is an integration failure, not a reason to inject facts directly into the KG or change UNKNOWN to YES.

## Decision
`BLOCKED / CONTINUE`. The public API boundary is healthy (both calls HTTP 200), but the acceptance requirement fails: the authorized acquisition does not create verified premises and the query correctly refuses to invent the conclusion. The next fix must either route KACF acquisition through the canonical Candidate/KAE/KnowledgeState path or explicitly classify this endpoint as legacy and prevent it from being presented as verified knowledge.

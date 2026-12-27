# AEON Core Risks and Release Checklist

## Current risks

- FASE 5.16 reports 5 unsafe and 8 unknown paths.
- Memory authority chain is incomplete.
- Rollback proof is false in the observed report.
- Legacy and knowledge modes coexist by feature flag.
- `COSA HO APPRESO` has an HTTP-successful path but its concept section can expose extracted web material; this is not evidence of consolidation and needs semantic consumer review.
- Test infrastructure still emits Starlette/httpx and PyMuPDF deprecation warnings.

## Release gate

Do not declare READY while any unsafe/unknown path can produce consolidated knowledge, while rollback is unproven, or while the full FASE 5.17 readiness suite fails. The observed decision is `BLOCKED`.

## Required next checks

1. Enumerate each unsafe/unknown finding from `build_final_authority_report()`.
2. Complete memory-chain migration and rollback proof.
3. Re-run full phase and public API tests.
4. Verify restart/reload identity of CandidateStore, KG, KnowledgeState and metrics.
5. Re-check report labels against authoritative stores.

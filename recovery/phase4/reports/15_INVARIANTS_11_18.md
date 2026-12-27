# PHASE 4 — INV-11 … INV-18 TESTS

Date: 2026-08-14

## Summary

Added `backend/tests/test_phase4_invariants.py` — eight mandatory PHASE 4
architectural invariants (11 test functions), all read-only with respect to
persistent state (in-memory graphs / candidate stores). 11/11 pass, ruff
clean.

## The invariants

| ID | Invariant | Test(s) | Result |
|----|-----------|---------|--------|
| INV-11 | Single Cognitive Write Gateway: production KG mutations (node/edge/fact) only via `graph_ingestion.safe_add_*` (which runs inside `authorized_write()`) plus the KG-restore path in `persistence.py`. Direct write outside the context raises `PermissionError`. | static scan of all `core/*.py` for `kg.add_node(/kg.add_edge(/.add_fact(` + runtime direct-write rejection | PASS |
| INV-12 | Single Persistence Authority: only `core/persistence.py` writes canonical `state.json`; separate stores (dcf/ccsf/acos) persist to their own `*_state.json` and never reference the canonical save path. | save-path assertion + per-store source check | PASS |
| INV-13 | Semantic Separation: Information / Candidate / Knowledge / Memory types are distinct; promotion producers are KAE-authorized only; ontology is a parallel unguarded store, KG is the guarded canonical store. | type contracts + store distinction | PASS |
| INV-14 | Evolution Lineage traceable: persisted lineage has `parent_snapshot`, `root_snapshot_id`; state_version persisted & monotonic (`_seed_state_version` contract). | birth → child lineage chain, total=2, root id match | PASS |
| INV-15 | Background Workers cannot bypass: periodic save / scheduled scan loops exist and only persist or submit to the candidate pipeline (no direct KG writes). | worker callable contract | PASS |
| INV-16 | No legacy production writer: monolithic `api/routes.py` is dead; the package `api/routes/__init__.py` is the only import target (`from api.routes import router` in main.py). | file existence + import contract | PASS |
| INV-17 | KnowledgeState integrity: consolidation gate fails closed unless the FULL chain is proven (candidate_id + validated + provenance + KG verified). | 4-case gate matrix | PASS |
| INV-18 | Representation consistency: fact mutation is a guarded KG write, rejected with `PermissionError` + guard-violation record outside `authorized_write()`. | runtime fail-closed check | PASS |

## Verification
- `pytest tests/test_phase4_invariants.py`: 11 passed.
- Full suite with new tests: **2501 passed, 2 skipped, 2 xfailed, 0 failed**.
- `ruff check tests/test_phase4_invariants.py`: clean (fixed I001 / unused import / trailing newline).
- state.json restored to baseline `28a4dc2eadffd6f0` after run.

## Classification
| Item | Status |
|------|--------|
| INV-11..18 implemented & green | VERIFIED |
| No persistent-state mutation by tests | VERIFIED |
| Full suite stays green (2501) | VERIFIED |
| ruff clean on new test file | VERIFIED |
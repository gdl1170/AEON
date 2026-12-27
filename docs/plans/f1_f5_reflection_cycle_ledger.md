# SDD ledger — plan: AEON ciclo riflessivo F1–F5 (registry v1, default OFF)

Il piano vive nella sessione; questa ledger è la memoria persistente (convenzione executing-plans).

## Recap piano
- **F1** — contratti + registry in-memory + ciclo v1 (default OFF, env `AEON_REFLECTION_CYCLE`); zero writer KG/sidecar.
- **F2** — sidecar `reflection_registry.json` via `core/state_artifacts` (mai canonical).
- **F3** — `declare_conflict` nel claim layer R12 (determinismo R12-I04).
- **F4** — endpoint read-only `GET /reflection/registry`.
- **F5** — benchmark congelato (manifest `0e165bb2…`; target M1 ≥ 0.60, P ≥ 0.85; budget hidden 3/4 residui).

## Lacune che F1 contratta (misurate, da audit)
1. Nessun ciclo riflessivo chiuso (evolution stores tutti 0; `pscr_8`/`asc_2` ENDPOINT-B OPEN).
2. `declare_conflict` assente (benchmark 0/3; 11 conflitti stale pre-R6/R7, 0 con campo `verdict`).
3. 16 validated `subject_not_in_graph` non alimentano acquisizione (14 generated / 2 extracted).

## Regole (vincolanti)
- Zero LLM; determinismo byte-stabile; INV-11 / RC-7 / RC-8 intatti; mai toccare soglie.
- GATE1: `backend/state.json` `b32c9a2d…` (6 469 977 B, mtime 1790804770) + `backend/data/users.json` `2235e1e9…` — hash **e** mtime prima/dopo.
- Un solo censimento: riusare `core.evidence_census`; MAI un secondo classifier.
- Test: un processo per modulo (`-p no:randomly -o addopts="" -q`), batch ≤ 50.
- Commit SOLO su GO esplicito.

## Nota laterale — set-ordering residuals (2026-10-27, fuori dal perimetro F1–F5)
Intervento di determinismo separato, committato in parallelo alla ledger: chiusi i
nondeterministici `list(set(...))` nei percorsi pubblicati — 7 call-site in
`backend/core` (8 file, `cognitive/cognitive_response_builder.py`,
`cognitive/evidence_synthesizer.py`, `cognitive/inference_engine.py`,
`cognitive_router.py`, `interaction_orchestrator.py`,
`knowledge_sufficiency_engine.py`, `query_intent_classifier.py`) + 4 siti
recency in `aeon_core/neural/attention_network.py`. Pattern certificato:
`list(dict.fromkeys(x))[:N]`; per `_run_language` `concepts == []`
(commento sostituisce il codice `TypeEerror`-azzo di HEAD — behavior-preserving).
Test: `backend/tests/test_published_output_determinism.py` 25 passed × 6 seed;
`tests/test_aeon_core_recency.py` 2 passed; 7/7 canary RED con restore
byte-identico. Governance: `quality_matrix.json` `resolved_fixes`
`published_set_ordering_residuals` (77, `commit_status:
PENDING_EXPLICIT_AUTHORIZATION`). Commit split A/B su GO esplicito (mai push).

## Task
- [x] Audit read-only + report 8 sezioni (in chat)
- [x] F1 RED: `backend/tests/test_reflection_cycle_v1.py`
- [x] F1 GREEN: `backend/core/reflection_cycle.py`
- [x] F1 canary + batteria + GATE1 + STATUS
- [x] F2 sidecar (`core/reflection_registry_store.py`; il test F1 vieta writer in `reflection_cycle.py`)
- [ ] F3 declare_conflict
- [x] F4 endpoint (`GET /api/v1/reflection/registry`, `POST /api/v1/reflection/registry/run`)
- [ ] F5 run benchmark (verdetto)

# AEON — Test Strategy

## Layers

| Layer | Command | What it proves |
|---|---|---|
| Unit | `pytest tests/test_<module>.py` | a module contract in isolation |
| Router / relevance contract | `pytest tests/test_cognitive_query_router.py tests/test_knowledge_relevance.py tests/test_semantic_relevance.py tests/test_causal_reasoning.py` | classification and domain alignment |
| Pipeline contract | `pytest tests/test_fase53_router_contract.py tests/test_router_response_states.py` | phase vocabulary, caps, response modes |
| Persistence / baseline | `pytest tests/test_m8_artifact_isolation.py tests/test_fase518*` | canonical immutability, protected hashes |
| End-to-end `/ask` | isolated probe (copy of `state.json` + `state_assets`, `m8_isolation.isolate(tmp)`, `TestClient(main.app)`) | what a user actually receives |
| Full suite | `pytest -q -p no:randomly` | regressions (long; run in batches foreground) |

## Mandatory isolation for any runtime test

```python
tmp = tempfile.mkdtemp()
shutil.copy2("backend/state.json", f"{tmp}/state.json")
shutil.copytree("backend/state_assets", f"{tmp}/state_assets", dirs_exist_ok=True)
os.environ["AEON_PERSISTENCE_POLICY"] = "authorised"
os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
import m8_isolation; m8_isolation.isolate(tmp)
```

Without the copy the boot sees an empty graph; without `isolate` the run writes
into the canonical. `m8_isolation` redirects paths only — it does not copy.

## Rules applied to every fix

1. A failing test reproduces the observed defect before the change (TDD).
2. The test asserts a behaviour, not a string template: a number, a category, a
   domain, a processing path.
3. The targeted batch that owns the code runs green, then the neighbouring
   batch. A single favourable run never closes an item.
4. `ruff check` on every touched file.
5. Pre-existing failures are re-checked with `git stash` before being called
   "pre-existing"; otherwise they are regressions.

## Known baseline residue (updated 2026-12-19)

None owner-gated in code/contracts: the former reorder-preference-dilution
cluster (psc_3, psc_6, pscr_7, pscr_9, vsc_r2, vsc_r4, vsc_r6), `test_iale_15_19`
and `test_i_asc_2` were fixed by the `hypothesis_engine` dangling-edge guard
(no threshold/formula change). Final full-suite sweep 2026-12-19 with
`AEON_VERIFY_LIVE_CANONICAL=1`: **7150 passed, 17 skipped, 3 xfailed, 0 failed**
in 16m30s (rc=0). Also fixed 2026-12-19: `restore()` list duplication,
`persist(force=True)` lock wait, `web_scanner` redirects, `/reset` lazy route
bindings, conftest rate-limit reset / pending-save wait / scanner flag reset,
chat-turn `_Q.content`, and RC-10 Gate 0 `_quiesce_background_runtime` (the
node's 30 s ACTIVE cycle mutated neuron `internal_state` read by confidence;
`test_gate0_runner_quiesces_background_runtime_before_ingest`, gate module 12
passed, digest `b25e42bf…` unchanged). Canonical recertified `e46a674c…`
(manifest `11de6092…` unchanged; read-only stack PID 2852/2859;
`canonical_status.py verify` drift False, pins 6 stale 0).

# AEON FINAL COMPLETION REPORT — 2026-10-08

Closure session following the AEON Master Closure Epic (Domain G). No new epic
opened; every intervention is a minimal, verified fix on a real defect.

## 1. Scope and baseline

- HEAD at session start: `452d4ed0` (the prompt's cited HEAD was stale).
- Canonical authority aligned: `.audit_p0_hashes.json` (repo **root**)
  `_p0_state` = path-map `backend/state.json` = M8 `CERTIFIED_STATE` = live =
  `b32c9a2d2ded1df85b…` (6.469.977 B). No re-certification required.
- `backend/data/users.json` fingerprint observed = `2235e1e970f11f3a…`.

## 2. Defects fixed (3)

### 2.1 COSA — bounded axis lists truncated without declaration (render-only)
- File: `backend/core/cognitive/knowledge_summarizer.py`.
- Root cause: `build_cognitive` rendered at most 8 items per axis (`labels[:8]`)
  under a heading with no dimension, so `Acquisiti: 9` above 8 bullets read as a
  count/list mismatch. The counts were correct; only the presentation was
  ambiguous.
- Fix: `_axis_section(title, labels, total)` → `## <title> (mostrate N di T)`
  when the axis exceeds the sample, `## <title> (T)` when equal, `## <title>`
  at zero. Counts and producers unchanged.
- Evidence: `test_truncated_axis_list_declares_its_sample_size`,
  `test_untruncated_axis_list_declares_its_full_count`; 17 passed in-module;
  real render `## Conoscenze acquisite (mostrate 8 di 9)`.

### 2.2 commit_gate — contradicts tracked evidence
- File: `backend/core/commit_gate.py`.
- Root cause: the gate blocks every `experiment_*.py` by filename prefix, but two
  (`experiment_fase41_reorder_validation.py`,
  `experiment_graded_ground_truth_kg_enrichment.py`) are tracked in HEAD as SET A
  evidence (commit `8dce8c17`), violating the gate's own contract
  `test_the_gate_never_blocks_a_file_already_tracked_in_head`.
- Fix: `ALLOWED_EXACT` now holds exactly those two tracked scripts (the module's
  declared exception mechanism); new test
  `test_allowed_exact_matches_the_tracked_experiment_scripts` keeps the allowlist
  in lockstep with `git ls-files`. Untracked `experiment_*.py` remain blocked.
- Evidence: `test_commit_gate.py` 88 passed; determinism 1/6 seeds.

### 2.3 acv5 — guard on a superseded contract
- File: `backend/tests/test_acv5_flaky_governance.py`.
- Root cause: `test_registration_declares_flaky_not_fixed` still asserted
  `OPEN`/`FLAKY` after `acv5_flaky_registration` was recertified `CLOSED_FIXED`
  with resolution evidence.
- Fix: replaced with
  `test_registration_is_resolved_with_evidence_not_a_relabel` (asserts
  `CLOSED_FIXED`, `cause_fixed`, the full `resolution` block, and the superseded
  `OPEN` in `status_history`; a bare status flip cannot pass).
- Evidence: `test_acv5_flaky_governance.py` 21 passed.

## 3. Full regression (per-module, `-p no:randomly`, 312 modules)

```
4647 passed, 29 failed, 16 error, 2 xfailed, 12 skipped
```

45 bad nodes, **0 unclassified**:

| class | count | detail |
|---|---|---|
| already in `failures[]` | 28 | 4 ENVIRONMENTAL + 24 OPEN (pre-existing) |
| environmental teardown | 16 | `EXTERNAL_WRITER` on `backend/data/acos_state.json` (server tick 60s); green standalone |
| real defect | 1 | `test_commit_gate::test_the_gate_never_blocks_a_file_already_tracked_in_head` → fixed (§2.2) |

The 16 ERRORs are the known manifestation of
`p1_isolation_guard_attribution`: the P1 guard watches `backend/data` during the
session and attributes the live server's periodic write to `EXTERNAL_WRITER`. All
16 pass standalone; the server is `persistence_policy=read_only` so
`backend/state.json` is never touched.

Targeted batch (commit_gate + COSA + acv5 + summarizer): **192 passed**.
Determinism (`commit_gate`, 6 `PYTHONHASHSEED` 0/1/42/7/123/987654): **1 distinct
verdict**.

## 4. Governance

- `backend/tests/quality_matrix.json`: `total 39`, `summary {ENVIRONMENTAL:14,
  OPEN:25}` unchanged; `resolved_fixes` 18→21 (the three fixes above); new key
  `full_regression_2026_10_08` (method, result, classification, touched_files).
  Pure addition, 0 removed lines.
- `PROTECTED_FILES_BASELINE`: no touched file is protected → no re-certification.
- Canonical `b32c9a2d…` untouched by every change (render/governance/test-only).
- Docs: this report + `AGENTS.md` section.

## 5. Verdict

**GO** — all three defects fixed and verified; full regression classified at
100% (0 unclassified); determinism confirmed; canonical invariant.

Honest residuals (not weakened, not hidden): 24 OPEN + 4 ENVIRONMENTAL entries in
`failures[]`, plus the open clusters `_sm/context_evidence`,
`r6r7/conflict_detection`, `p1_isolation_guard_attribution`. These are pre-existing
and unchanged by this session.

## 6. Root `tests/` governance (KEEP / RETIRE)

- KEEP (7 tracked): the `aeon_core` package tests (`conftest.py`,
  `test_aeon_core.py`, `test_dcf.py`, `test_ethics.py`, `test_inference.py`,
  `test_metacognition.py`, `test_protocol_v2.py`).
- RETIRE (14 untracked, not committed): backend `main:app` integration tests
  placed under the `aeon_core`-only conftest → 89/328 fail (401 / no backend
  isolation); not collected by CI; superseded by `backend/tests/`. No file
  deleted; migration + auth isolation is a separate epic.

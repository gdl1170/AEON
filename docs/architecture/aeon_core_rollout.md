# AEON Core Rollout and Phases 5.x

## Modes

`fase510.py`: `LEGACY`, `SHADOW`, `PILOT`, `CUTOVER_READY`, `BLOCK`.

`fase517.py`: `LEGACY`, `SHADOW`, `PILOT`, `ROLLOUT_5`, `ROLLOUT_10`, `ROLLOUT_25`, `ROLLOUT_50`, `ROLLOUT_100`. SHADOW and PILOT are controlled modes, not traffic percentages. Mode changes are explicit; rollback changes mode and does not delete data.

## Phase summary

- 5.1–5.4: acquisition, candidate, validation, provenance and state foundations.
- 5.5–5.10: router/gate preparation, shadow and cutover safety infrastructure.
- 5.11: web-files migration.
- 5.12: cognitive memory migration.
- 5.13: conversation learning migration.
- 5.14: KG authority migration.
- 5.15: memory promotion authority migration.
- 5.16: final authority and hidden-path audit.
- 5.17: controlled rollout and release readiness.

## Current status

Observed FASE 5.16 report: coverage 93.43%, 5 unsafe paths, 8 unknown paths, memory chain incomplete, rollback not proven, decision `BLOCKED`. FASE 5.17 readiness tests have 101 passed and 3 failures requiring 100% readiness. Production readiness is `BLOCKED`.

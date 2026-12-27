# M6 — ARCHITECTURAL HARDENING — Certified Baseline

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Phase:** M6 (AD-3..AD-8) — Architectural Hardening
**Design:** `recovery/development/M6/00_DESIGN.md`

## Process / Server State (AD-10)

| Item | Status |
| ---- | ------ |
| AEON backend process | STOPPED (no uvicorn/main running) — verified at M6 start |
| Frontend | not involved in M6 (only locales/UI message updates) |
| Certified pre-M6 baseline | IMMUTABLE during M6 — never used as SAVE_PATH by any runtime/test (conftest redirect) |

## Persistent State — Audit Delta

| Metric | Pre-M6 baseline | Post-M6 | Delta |
| ------ | --------------- | ------- | ----- |
| state.json sha256 (frozen) | `28a4dc2eadffd6f0...` | `28a4dc2eadffd6f0...` | **0 (byte-identical)** |
| manifest sha256 (frozen) | `11de6092fdaa89e7...` | `11de6092fdaa89e7...` | **0 (byte-identical)** |

M6 modifies CODE + DOC ONLY; the persistent state is byte-identical to the
certified pre-M6 baseline. No knowledge change, no schema change, no state
mutation.

**Runtime `backend/state.json` note:** the runtime file (sha
`330801e012736a93...`, manifest `11de6092fdaa89e7...`) is a gitignored work
artifact that evolves under TestClient/lifespan runs; it is NOT versioned
(AD-9 resolved in M5: runtime state never committed) and is NOT the immutable
baseline. The frozen baselines in `recovery/phase4/baseline/` and
`recovery/development/M4/baseline/` remain byte-identical.

## M6 Baseline Snapshot

`recovery/development/M6/baseline/`:
- `state.json.m6_baseline` sha256 `28a4dc2eadffd6f0...`
- `state.json.manifest.m6_baseline` sha256 `11de6092fdaa89e7...`

The pre-M6 baseline (`recovery/phase4/baseline/state.json.baseline_live`,
hash `28a4dc2eadffd6f0`) is retained as the historical reference and is NOT
replaced.

## Code Delta (M6)

| Area | Files | Change |
| ---- | ----- | ------ |
| AD-3 lazy | `api/routes/_shared.py`, `core/state_manager.py`, `api/routes/__init__.py`, `api/routes/ask.py`, `api/routes/web_files.py`, `api/_routes_legacy.py`, `main.py` | proxy lazy `_LazyState`/`_LazyAttr`; `STATE` lazy; restore in lifespan; `import api.routes` 0.69s senza modello |
| AD-4 legacy | `api/routes/validation.py`, `api/_routes_legacy.py` | 2 snapshot migrate, 1 `test-body` eliminata, legacy 261 |
| AD-5 doc | `frontend/locales/it.ts`, `en.ts`, `main.py`, `docs/backend_frontend_parity_report.md` | paths corretti; `GET /api/v1/system/process-info` |
| AD-6 snapshot | `core/cognitive_lineage.py`, `api/routes/lineage.py` | `activate_snapshot` rename; route `/lineage/snapshots/activate` |
| AD-7 rate-limit | `main.py` | key `user:<sub>` fallback `ip:<host>` |
| AD-8 poweruser | `core/auth.py`, `api/routes/dcf.py`, `api/routes/aeml.py`, `frontend/components/aeml/ExportStatus.tsx` | `require_poweruser` dependency; enforcement scritture AEML + dcf/start |
| Gate baseline | `core/fase518.py` | `PROTECTED_FILES_BASELINE.web_files.py` `a7caa75de850a2d3`→`55d35a979621318d` (modifica autorizzata AD-3) |
| Test M6 | `tests/test_m6_ad3_lazy_import.py`, `test_m6_ad5_doc_parity.py`, `test_m6_ad6_snapshot_semantics.py`, `test_m6_ad7_rate_limit.py`, `test_m6_ad8_poweruser.py` | 5 nuovi file, 27 test |

## Gate Results

| # | Gate | Result |
| - | ---- | ------ |
| 1 | Server STOPPED (AD-10) | PASS |
| 2 | Pre-M6 baseline SHA-256 intact | PASS (`28a4dc2eadffd6f0`) |
| 3 | Import router senza init stato/embedding | PASS (0.69s, no "Loading weights") |
| 4 | M6 test suite (27 test AD-3..AD-8) | PASS |
| 5 | Full backend suite | **2724 passed**, 2 skipped, 2 xfailed, **0 failed**, coverage 67.82% ≥ 60% |
| 6 | Baseline byte-exact after full suite | PASS |
| 7 | fase518 integrity | PASS (baseline aggiornata) |
| 8 | Recovery check (corrupt state fail-closed) | PASS |
| 9 | Ruff: 0 nuovi errori (203 vs 209 baseline file AD) | PASS |
| 10 | Secret scan pulito / frontend tsc exit 0 | PASS |
| 11 | Audit delta: state byte-identical, code-only delta | PASS |

## Known Remaining Debt (post-M6, registered)

- `api/routes.py` (4591 righe) artefatto legacy conservato (C) — richiesto da
  `test_phase4_invariants.py:143`, scanner 0 findings, escluso da
  `fase516._ingest_file`.
- `_routes_legacy.py` 261 route shadowed montate come fallback
  (`include_in_schema=False`) — consolidato in M5, comportamento documentato.
- `core/rate_limit_store.py` (SQLite) dead code non wired — single-instance
  non richiesto; documentato in TD-005.
- `core/auth.py` E501 (:210), `_routes_legacy.py` E402 (:272/:4591) —
  preesistenti, fuori scope (no refactoring cosmetico).

## Conclusion

M6 gate finale all PASS. Lazy import confermato, legacy consolidato, doc
allineate, snapshot semantics chiarita, rate-limit identity per-utente,
poweruser enforcement attivo con test. Baseline immutabile throughout; nuova
baseline M6 certificata senza sostituire il riferimento pre-M6.
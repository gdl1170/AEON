# M6 — FINAL_REPORT.md

## FINAL REPORT — MILESTONE 6: ARCHITECTURAL HARDENING

**Data:** 2026-08-16
**Commit:** (M6 — AD-3..AD-8)
**Verdict:** PASS

---

## A. Obiettivo

Risolvere i sei finding architetturali residui AD-3..AD-8 senza refactoring
funzionale dei core cognitivi: eager loading all'import (AD-3), strato API
legacy shadowed (AD-4), documentazione API divergente (AD-5), semantica
snapshot ambigua (AD-6), rate-limit senza identità (AD-7), autorizzazione
poweruser non enforced (AD-8).

## B. Cosa è stato fatto

| ID | Azione | Esito |
| -- | ------ | ----- |
| AD-3 | `_shared.py` → proxy lazy `_LazyState`/`_LazyAttr`; `STATE` lazy in `state_manager`; restore nel lifespan; eager init legacy rimossi | `import api.routes` 0.69s senza "Loading weights" (prima ~4s) |
| AD-4 | 3 legacy uniche migrate/eliminate (2 snapshot → `validation.py`, `test-body` eliminata); legacy 264→261 | gate anti-collisione attivo |
| AD-5 | locales it/en allineati al contract reale; `GET /api/v1/system/process-info` implementato; parity report aggiornato | 7 drift corretti + curl aggiornati |
| AD-6 | `CognitiveLineage.load_snapshot` → `activate_snapshot`; route `/lineage/snapshots/activate`; bootstrap restore invariata; `snapshots.py /load` (birth) non rinominata | semantica esplicita, consumer aggiornati |
| AD-7 | rate-limit key `user:<sub>` fallback `ip:<host>` in `main.py` | 60/60s fail-safe; SQLite documentato (non wired) |
| AD-8 | `core.auth.require_poweruser` su `dcf/start` + AEML write; fix `delete_export`/`import_aeon`; UI 403 message | 401/403/200 verificati |

## C. Risultati chiave

- **Import leggero**: nessun init stato/embedding all'import dei router.
- **Legacy consolidato**: 261 route legacy (3 uniche trattate); artefatto
  `api/routes.py` conservato come C (excluded da fase516, richiesto da invariants).
- **Doc allineata**: frontend locales + parity report al contract reale.
- **Snapshot semantics chiarita**: `activate_snapshot` (lineage) vs `load_snapshot`
  restore (bootstrap) vs birth (SnapshotLibrary).
- **Rate-limit per-utente**: identità da JWT sub, fallback IP, fail-safe.
- **Poweruser enforced**: JWT `role` unica fonte; 401 senza token, 403 per user.
- **Baseline immutabile**: `28a4dc2eadffd6f0` byte-exact pre/post M6; server STOPPED.

## D. Verifica

- Test mirati AD-3..AD-8: **27/27 PASS** (`test_m6_ad3/5/6/7/8_*.py`).
- Suite completa backend: **2724 passed / 0 failed / 2 skipped / 2 xfailed**,
  coverage **67.82%** ≥ 60%.
- fase518 integrity: **PASS** (baseline `web_files.py` aggiornata a
  `55d35a979621318d` — modifica autorizzata AD-3).
- Recovery fail-closed: **PASS**.
- Ruff: **0 nuovi errori** (203 vs 209 baseline sui file AD); secret scan pulito;
  frontend `tsc --noEmit` exit 0.
- Baseline byte-exact post-suite; git status coerente (solo file M6).

## E. Finding & debito residuo

- **`api/routes.py` (4591 righe)**: artefatto legacy conservato (C), richiesto
  da `test_phase4_invariants.py:143`, scanner 0 findings — documentato, non bloccante.
- **`_routes_legacy.py` 261 route shadowed**: fallback `include_in_schema=False`
  (consolidato M5), comportamento documentato.
- **`core/rate_limit_store.py` (SQLite)**: dead code non wired — single-instance
  non richiesto; registrato TD-005.
- **`core/auth.py` E501 / `_routes_legacy.py` E402**: preesistenti, fuori scope
  (no refactoring cosmetico).
- **AD-3..AD-8**: tutti RISOLTO nel `TECHNICAL_DEBT_REGISTER.md`
  (TD-005 RISOLTO, TD-006..010 aggiunte).

## F. Conclusione

M6 chiude i sei finding architetturali AD-3..AD-8 con codice mirato, test
dedicati (27), regressione completa pulita e baseline immutabile. **Verdict: PASS.**

## Deliverable

1. `recovery/development/M6/00_DESIGN.md`
2. `recovery/development/M6/POST_M6_AUDIT_REPORT.md`
3. `recovery/development/M6/baseline/M6_BASELINE_REPORT.md`
4. `recovery/development/M6/baseline/state.json.m6_baseline` (+ manifest)
5. `recovery/development/M6/FINAL_REPORT.md` (questo file)
6. `TECHNICAL_DEBT_REGISTER.md` (TD-005→RISOLTO, TD-006..010)
7. Commit M6 (AD-3..AD-8)
# M5 — POST-M5 AUDIT REPORT

**Data:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Milestone:** M5 — Reproducibility / Version Control Consolidation
**Commit:** `218bd6dd` (consolidation) + `e19527b1` (gitignore extend)

---

## REGOLA 0 — Protezione baseline

Server **STOPPED** per tutta la durata (verificato prima/entro/alla fine:
nessun processo uvicorn/next). Baseline pre-M4 e M4 verificate byte-exact ad
ogni fase e confermate al termine:

| Baseline | SHA-256 (state) |
| -------- | --------------- |
| Pre-M4 (`recovery/phase4/baseline/`) | `28a4dc2eadffd6f0` |
| M4 (`recovery/development/M4/baseline/`) | byte-identical |

Manifest: `11de6092fdaa89e7`. **Nessuna variazione.**

---

## FASE 1 — Inventory & classificazione (M5.1)

- 26.765 file tracked pre-M5: 26.368 `node_modules`, 8.037 `dist/`, 100
  `__pycache__/.pyc`, 37 `.next`, 1 `.coverage`, 7 `.DS_Store`,
  `backend/state.json` + 2 `.bak`.
- 936 file untracked reali (`porcelain -uall`), classificati in
  SOURCE/TEST/DOCUMENTATION/RECOVERY/GENERATED/RUNTIME/SECRET/LOCAL.
- Output: `FILE_CLASSIFICATION.md`.
- Boundary formale documentato nel design (sezione 5bis).

## FASE 2 — `.gitignore` (M5.3)

Pattern aggiunti: `state.json.manifest*`, `recovery_artifacts.json`, `.lock`,
`backend/.state.*.tmp`, `backend/core/data/`, `telemetry_cache.json`,
`acos_state.json`, `knowledge_gaps.json`, `recovery/phase1/original/`,
`recovery/**/state.*.json`, `state.json.*`, `snapshots/*_state.json`,
`verification_snapshots/*.json`, `recovery/phase1/recovered/`,
`recovery/phase1/corrupted/`. Negazioni esplicite per baseline certificate e
manifest metadata. Verificato con `git check-ignore`.

## FASE 3 — Cleanup indice (M5.4)

- `git rm --cached` di **26.515 file** (generati + runtime state) — solo
  indice, filesystem intatto (verificato hash post-op).
- Indice finale: 250 file. Nessun `node_modules`/`dist`/`.next`/`.pyc`/
  `.coverage`/`.DS_Store` tracked.

## FASE 4 — Secret gate (M5.5)

- Scan su 1.129 file testuali committabili.
- **REAL SECRET**: `recovery/phase1/original/data__users.json` (hash
  credenziali, utente admin/poweruser) → IGNORED, mai committato.
- `recovery/development/pre_m2/live_snapshot/state.live.json` (dump runtime
  completo) → IGNORED.
- `test_cookie_auth.py` = TEST FIXTURE (`TestPass1!`), non secret.
- Rescan finale su candidate committabili: **pulita**.

## FASE 5 — Test regressione (M5.7)

- Suite backend completa: **2703 passed, 0 failed**, 2 skipped, 2 xfailed.
- Coverage **67.54%** ≥ 60%.
- fase518 integrity **PASS**; recovery **FAIL-CLOSED** (`NoValidBackup`).
- Baseline byte-intatte post-suite; server fermato.

## FASE 6 — Commit strutturato (M5.9)

- Staging per categoria (MAI `git add .`): source, test, docs, recovery,
  config/CI. Verified: nessun runtime/secret/generato staged.
- **Commit `218bd6dd`**: `chore(m5): version-control consolidation &
  reproducibility (AD-9)` — 878 A, 73 M, 10 R, 26.515 D.
- **Commit `e19527b1`**: estensione `.gitignore` per dump runtime residui
  scoperti durante review dello staging (37MB+ payload in F2/F3/F4/phase1/3/4).
- Post-commit: working tree **pulito** (0 modifiche, 0 untracked).

## FASE 7 — Clean-checkout riproducibile (M5.9, I-R5)

Clone locale fresco di HEAD:

| Step | Esito |
| ---- | ----- |
| Clone | 1.138 tracked, zero generati/runtime/secrets |
| `backend/state.json` nel clone | ASSENTE (I-R1 PASS) |
| `pip install -r` + `pip install -e .` | OK |
| Boot smoke `uvicorn main:app` | `/docs` 200, cold start, runtime state creato |
| Suite key (fase518 + integrity + recovery) | `5 passed` |

**Finding (documentato, non bloccante):** `aeon_core` non è in
`backend/requirements.txt` ma è richiesto all'import; è installato come
pacchetto root (`pip install -e .`, pyproject root). `install.sh` lo fa in
ordine. Documentato in `REPRODUCIBILITY.md`. Nessun refactoring richiesto.

---

## VERDICT

### PASS

- Repo riproducibile: clean clone → install → boot smoke → suite key, PASS.
- Runtime state NON versionato (I-R1); baseline pre-M4/M4 byte-intatte (I-R2/I-R3).
- `.gitignore` coerente con tutti i gap identificati (I-R4/R6).
- Zero segreti committati; scan finale pulita.
- Nessun refactoring funzionale: delta = solo versioning/consolidamento.
- Working tree pulito, commit verificabili, server STOPPED.

**Nota non bloccante:** il checkout pulito richiede `pip install -e .`
(aeon_core) oltre a `requirements.txt` — comportamento di `install.sh`,
documentato in `REPRODUCIBILITY.md`; nessun fix al codice.

**Verdict: PASS** — M5 consolidata. AD-9 RISOLTO (vedi FINAL_REPORT.md);
AD-7 documentato senza marcatura di risoluzione.

---

## Deliverable

1. `recovery/development/M5/00_DESIGN.md`
2. `recovery/development/M5/FILE_CLASSIFICATION.md`
3. `recovery/development/M5/GIT_AUDIT_REPORT.md`
4. `recovery/development/M5/REPRODUCIBILITY.md`
5. `recovery/development/M5/POST_M5_AUDIT_REPORT.md` (questo file)
6. `recovery/development/M5/FINAL_REPORT.md`
7. Commits `218bd6dd`, `e19527b1`
8. Aggiornamento `TECHNICAL_DEBT_REGISTER.md` (AD-9)
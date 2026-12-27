# M5 — GIT AUDIT REPORT

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Milestone:** M5 — Reproducibility / Version Control Consolidation

---

## 1. Numeri chiave

| Metrica | Prima (pre-M5) | Dopo (index M5) | Delta |
| ------- | -------------- | --------------- | ----- |
| Commit | 2 | 2 (3 dopo commit M5) | +1 |
| File tracked | 26.765 | 250 (solo source/test/docs) | -26.515 |
| File untracked (reali, -uall) | 936 | 902 (da aggiungere) | -34 (ignorati) |
| Staged delete (cleanup index) | 0 | 26.515 | +26.515 |
| `node_modules` tracked | 26.368 | 0 | -26.368 |
| `dist/` tracked | 8.037 | 0 | -8.037 |
| `__pycache__`/`.pyc` tracked | 100 | 0 | -100 |
| `.next` tracked | 37 | 0 | -37 |
| `.coverage` tracked | 1 | 0 | -1 |
| `.DS_Store` tracked | 7 | 0 | -7 |
| `backend/state.json` tracked | sì | **NO** | untracked (runtime state) |
| `backend/state.json.bak.*` tracked | 2 | **NO** | untracked (runtime state) |

## 2. Cleanup indice (FASE M5.4)

File rimossi dall'indice (SOLO `--cached`, filesystem intatto):

| Categoria | Count |
| --------- | ----- |
| `frontend/node_modules/` | 26.368 |
| `dist/` | 8.037 |
| `__pycache__/` + `*.pyc` | 100 |
| `frontend/.next/` | 37 |
| `backend/.coverage` | 1 |
| `.DS_Store` (7 dir) | 7 |
| `backend/state.json` + `.bak.*` | 3 |
| **Totale** | **26.553** (staged D 26.515 = rimozioni nette dopo re-add) |

Verifica post-op: `backend/state.json` su disco byte-intatto
(`28a4dc2eadffd6f0`); sorgenti su disco intatte.

## 3. Nuovi pattern `.gitignore` (FASE M5.3)

| Pattern | Motivo |
| ------- | ------ |
| `state.json.manifest`, `.manifest.json`, `recovery_artifacts.json`, `.lock` | journal/lock runtime del certified state (I-R1) |
| `backend/.state.*.tmp` | residui atomic_write (7 file) |
| `backend/core/data/` | archive runtime (`aeon_memory_archive.json.gz`) |
| `backend/data/telemetry_cache.json`, `acos_state.json`, `knowledge_gaps.json` | runtime/cache data |
| `recovery/phase1/original/` | snapshot runtime originale con **hash password reali** (SECRET) |
| `recovery/**/state.*.json` (+ negazioni per `*.manifest`) | dump runtime completi (neuroni/embeddings) come recovery evidence; manifest metadata preservati |

## 4. Classificazione untracked reali (FASE M5.1/M5.5)

| Categoria | Count | Policy |
| --------- | ----- | ------ |
| `backend/` source+test | 421 | TRACK |
| `backend/` misc (main/smoke/requirements già tracked) | 5 | TRACK |
| `frontend/` | 90 | TRACK |
| `aeon_core/` | 171 | TRACK |
| `recovery/` | 139 | TRACK (artefatti milestone; esclusi payload runtime) |
| `docs/` | 39 | TRACK |
| `tests/` root | 7 | TRACK |
| root misc | 30 | TRACK (tooling, config, review md) |
| **Totale** | **902** | — |

## 5. Secret scan (FASE M5.5)

| File | Classificazione | Azione |
| ---- | --------------- | ------ |
| `recovery/phase1/original/data__users.json` | **REAL SECRET** (hash password, utente admin poweruser) | IGNORED via `.gitignore` — NON committato |
| `recovery/development/pre_m2/live_snapshot/state.live.json` | RUNTIME dump (dati cognitivi) | IGNORED |
| `backend/tests/test_cookie_auth.py` | TEST FIXTURE (`TestPass1!`) | OK — non è secret reale |
| Scan completa su 1129 file committabili | **PULITA** (nessun altro match) | PASS |

## 6. Eccezioni e motivazioni

| Eccezione | Motivazione |
| --------- | ----------- |
| `recovery/development/**/state.*.json` ignorati ma manifest trackable | payload runtime di grandi dimensioni con dati cognitivi; manifest = metadata sicuri utili alla tracciabilità |
| `aeon_core/` versionata | libreria sorgente autonoma (import indipendente), non duplicato di backend/core |
| 902 file untracked aggiunti | source/test/docs/tooling/recovery — necessari alla riproducibilità (I-R5) |
| `frontend/package-lock.json` già tracked | lockfile riproducibilità frontend (corretto) |

## 7. Coerenza con policy M5

- `git status` atteso post-commit: pulito (zero modifiche, zero untracked non classificati).
- Runtime state non tracked (I-R1). Baseline pre-M4/M4 byte-intatte.
- Nessun generato tracked. Nessun secret nel repo.

## 7bis. Verifica riproducibilità clean-checkout (FASE M5.9, I-R5)

Eseguita su clone locale fresco di HEAD (`218bd6dd` + `e19527b1`):

| Step | Esito |
| ---- | ----- |
| `git clone` locale | OK — 1.138 file tracked, zero generati/runtime/secrets |
| `backend/state.json` nel clone | ASSENTE (PASS, I-R1) |
| Key files presenti | tutti OK (req, package*.json, pyproject, Makefile, install.sh, Dockerfile, CI, .env.example) |
| `pip install -r backend/requirements.txt` | OK |
| `pip install -e .` (aeon_core, da install.sh:166) | OK — obbligatorio per boot |
| Boot smoke `uvicorn main:app` | `/docs` 200, log "Avvio fresco — nessuno stato precedente", runtime state creato (non versionato) |
| Suite key (fase518 + integrity + recovery) | `5 passed` (coverage fail atteso: solo 1 file, non la suite) |

**Finding riproducibilità**: `aeon_core` è importato dal backend (`_init_ethics`) ma non è nel
`backend/requirements.txt`; è installato come pacchetto root (`pip install -e .`, pyproject
`[project] name = "aeon_core"`). `install.sh` esegue entrambi i passi in ordine — nessun fix
necessario, ma il requisito "installare la root (`aeon_core`)" va documentato in REPRODUCIBILITY.
Risoluzione: aggiunto a REPRODUCIBILITY.md (M5.11). Nessun refactoring introdotto.

## 8. Gate pre-commit

| Gate | Stato |
| ---- | ----- |
| Suite backend completa | 2703 passed / 0 failed |
| Coverage | 67.54% ≥ 60% |
| fase518 integrity | PASS |
| Recovery fail-closed | PASS (`NoValidBackup`) |
| Baseline `28a4dc2eadffd6f0` | intatta dopo suite e cleanup |
| Secret scan | PASS (dopo mitigazione) |
| Server | STOPPED |
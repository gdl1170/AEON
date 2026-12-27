# M5 — FINAL_REPORT.md

## FINAL REPORT — MILESTONE 5: REPRODUCIBILITY / VERSION CONTROL CONSOLIDATION

**Data:** 2026-08-16
**Commit:** `218bd6dd` (consolidation) + `e19527b1` (gitignore extend)
**Verdict:** PASS

---

## A. Obiettivo

Rendere il repository la fonte di verità del codice: separare sorgente,
generati, runtime state e local-secrets; rimuovere dall'indice i 26k+ file
generati/runtime erroneamente tracked; rendere il checkout pulito
riproducibile (install → run → test); documentare la repository boundary e
le baseline certificate (AD-9).

## B. Cosa è stato fatto

| Fase | Azione | Esito |
| ---- | ------ | ----- |
| Inventory | classificazione completa 936 untracked + audit 26.765 tracked | FILE_CLASSIFICATION.md |
| Boundary | definizione formale (SOURCE/TEST/DOCUMENTATION/RECOVERY/… vs GENERATED/RUNTIME/SECRET/LOCAL) | sezione 5bis design |
| `.gitignore` | pattern per runtime state, dump recovery, secret dir | verificati con `check-ignore` |
| Cleanup indice | `git rm --cached` 26.515 file (solo indice) | filesystem intatto, hash invariato |
| Secret gate | `data__users.json` (hash reali) + `state.live.json` → IGNORED | rescan pulita |
| Regressione | 2703 passed, coverage 67.54%, fase518 PASS, recovery FAIL-CLOSED | baseline immutabili |
| Commit | `218bd6dd` + `e19527b1` per categoria | working tree pulito |
| Riproducibilità | clean clone → install → boot smoke → suite key | PASS (I-R5) |

## C. Risultati chiave

- **26.765 → 1.138 file tracked** (rimossi: 26.368 node_modules, 8.037 dist,
  100 pyc, 37 .next, 1 .coverage, 7 .DS_Store, runtime state).
- **902 file** source/test/docs/recovery/config aggiunti e versionati.
- Runtime state (`backend/state.json*`, manifest, lock, tmp, core/data) mai
  versionato (I-R1); baseline pre-M4/M4 byte-intatte (I-R2/I-R3).
- Zero segreti nel repo (I-R4); commit per categoria, mai `git add -A`
  (I-R6); checkout pulito riproducibile (I-R5).
- Server STOPPED dall'inizio alla fine; baseline invariata.

## D. Verifica

- Suite completa backend: **2703 passed / 0 failed / 2 skipped / 2 xfailed**,
  coverage 67.54% ≥ 60%.
- fase518 integrity: **PASS**; recovery fail-closed: **PASS** (`NoValidBackup`).
- Clean clone: 1.138 tracked, no runtime state, boot smoke `/docs` 200 con
  cold start, suite key `5 passed`.
- Post-commit: `git status` pulito; `backend/state.json` su disco
  `28a4dc2eadffd6f0` immutato.

## E. Finding & debito residuo

- **Finding (documentato, non bloccante):** `aeon_core` è richiesto dal
  backend ma non è in `backend/requirements.txt`; va installato come
  pacchetto root (`pip install -e .`). `install.sh` già lo fa; documentato
  in `REPRODUCIBILITY.md`. Nessun fix al codice.
- **AD-9 (git/reproducibility):** RISOLTO — repo riproducibile, boundary
  documentata, commit verificati.
- **AD-7 (rate-limit):** NON marcato risolto. Stato effettivo documentato:
  reset limit per-IP persistente su SQLite; budget generale process-local
  single-worker; semantica multi-process/multi-instance/restart non
  documentata. Risoluzione fuori scope M5.
- AD-3, AD-4, AD-5, AD-6, AD-8: invariati (non scope M5).

## F. Conclusione

M5 è la prima milestone di consolidamento operativo: il repository ora è la
fonte di verità, riproducibile da checkout pulito, con baseline certificate
immutabili e guardie anti-secret attive. **Verdict: PASS.**

## Deliverable

1. `recovery/development/M5/00_DESIGN.md`
2. `recovery/development/M5/FILE_CLASSIFICATION.md`
3. `recovery/development/M5/GIT_AUDIT_REPORT.md`
4. `recovery/development/M5/REPRODUCIBILITY.md`
5. `recovery/development/M5/POST_M5_AUDIT_REPORT.md`
6. `recovery/development/M5/FINAL_REPORT.md` (questo file)
7. Commits `218bd6dd`, `e19527b1`
8. `TECHNICAL_DEBT_REGISTER.md` (AD-9 RISOLTO, AD-7 documentato)
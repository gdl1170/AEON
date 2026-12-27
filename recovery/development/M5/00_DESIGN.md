# M5 — REPRODUCIBILITY / VERSION CONTROL CONSOLIDATION

**Status:** DESIGN PROPOSAL (bozza per revisione — nessuna implementazione)
**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Prerequisito:** M4 — Persistence/Dirty Consolidation (PASS, POST_M4 audit)

> Questo documento è una PROPOSTA. Non implementare M5 finché il design non
> è approvato con procedura milestone (audit → design → implement → test →
> runtime → snapshot → restore → STOP), come da Costituzione §12/§19.

---

## 1. Contesto e motivazione

L'audit post-M4 (FASE 5 del POST_M4 audit) ha evidenziato:

| Dato | Valore |
| ---- | ------ |
| Commit totali | **2** (`d371416b` Initial, `d58c8d4f` feat neural observatory) |
| File tracked | 26.765 |
| File untracked | **395** |
| Modificati non committati | 73 (sorgenti) + runtime state |
| File `.state.*.tmp` residui atomic_write | 6 (NON ignorati da `.gitignore`) |
| `backend/state.json` | **tracked** (nonostante il pattern `.gitignore`) |
| `backend/state.json.bak.*` | 2 tracked |
| `backend/state.json.manifest` / `recovery_artifacts` / `.lock` | untracked, NON ignorati |
| `backend/core/data/` (aeon_memory_archive.json.gz) | untracked, NON ignorato |
| `backend/data/*.json` runtime | untracked, NON ignorati |
| `.env.example` | untracked, sarebbe committato (ok) |
| Secret scan | **nessun segreto reale** (solo password di test `TestPass1!`) |

### Finding di riferimento

- **AD-9** (Git/reproducibility, P2): 2 soli commit, gran parte del codice untracked.
- **Costituzione §11.5** (AD-10): baseline immutabile durante audit.
- **Costituzione §19**: milestone M4 completata; baseline M4 in
  `recovery/development/M4/baseline/`.

### Problema centrale

Il repository non è riproducibile: il codice sorgente (quasi tutto il
`backend/core/`, `backend/api/`, `backend/tests/`, `frontend/`) NON è nel
version control, mentre runtime state e artefatti generati (alcuni) SONO
tracked. Un checkout pulito non può eseguire l'applicazione. Un commit
indiscriminato può inquinare il repo con segreti, runtime state e file
generati.

---

## 2. Obiettivi

1. Rendere il codice sorgente riproducibile tramite Git (checkout → install →
   run).
2. Definire con precisione cosa appartiene al repository.
3. Separare: **source code**, **generated artifacts**, **runtime state**.
4. Versionare correttamente la baseline M4 (`recovery/development/M4/baseline/`).
5. Preservare la baseline pre-M4 (`recovery/phase4/baseline/`) come riferimento
   storico immutabile.
6. Definire il **protocollo di commit/milestone**.
7. Impedire accidentalmente il commit di segreti e runtime state (guard CI +
   `.gitignore` + pre-commit hook).

---

## 3. Scope

- Audit completo della classificazione `TRACK / IGNORE / GENERATED /
  RECOVERY ARTIFACT / LOCAL/SECRET / REQUIRES REVIEW` per ogni file untracked.
- Correzione `.gitignore`:
  - ignorare `backend/.state.*.tmp` (residui atomic_write);
  - ignorare `backend/state.json.manifest`, `state.json.recovery_artifacts.json`,
    `state.json.manifest.json`, `state.json.lock`;
  - ignorare `backend/core/data/` (aeon_memory_archive.*.gz);
  - valutare `backend/data/*.json` runtime (telemetry, acos_state, test data);
  - preservare i pattern esistenti.
- **Untrack** di `backend/state.json` e `backend/state.json.bak.*` dal tracking
  git (con procedura sicura, preservando i byte via baseline) — il runtime state
  NON appartiene al repo.
- `git add` mirato (per categoria, mai indiscriminato) + commit milestone.
- Verifica riproducibilità: checkout pulito in dir temporanea + install +
  test smoke + boot senza stato.
- Pre-commit hook (o git-secrets) anti-secret.
- Documentazione: `REPRODUCIBILITY.md` (come installare/eseguire/testare).

---

## 4. Non-scope

- NESSUN refactoring funzionale di AD-3..AD-8 (restano REGISTERED).
- Nessuna modifica al contratto M4, alla baseline pre-M4, o a `state.json`.
- Non avviare server persistenti durante l'audit.
- Non cancellare artefatti recovery esistenti (`recovery/`).

---

## 5. Classificazione proposta (bozza)

| Categoria | Esempi | Azione |
| --------- | ------ | ------ |
| **TRACK** | `backend/core/*.py`, `backend/api/*.py`, `backend/tests/*.py`, `frontend/src|components|stores|services/*`, `Makefile`, `pyproject.toml`, `install.sh`, `setup.sh`, `docker-compose*.yml`, `nginx.conf`, `.github/`, `.dockerignore`, `.env.example`, `README.github.md` | `git add` mirato |
| **IGNORE** | `backend/.state.*.tmp`, `state.json.manifest`, `recovery_artifacts.json`, `.lock`, `core/data/*.gz`, `.coverage`, `__pycache__`, `node_modules`, `.next`, `.venv` | aggiungere a `.gitignore` |
| **GENERATED** | `.coverage`, `__pycache__/`, `node_modules/`, `.next/`, `dist/` | già ignorati; verificare |
| **RECOVERY ARTIFACT** | `recovery/`, `aeon_core/` (da valutare), `session-ses_*.md`, baseline snapshots | TRACK o IGNORE secondo natura (documentazione/prodotti milestone) |
| **LOCAL/SECRET** | `.env`, `.env.production`, `backend/data/users.json`, `backend/data/.jwt_secret`, `*.key/*.pem/*.cert`, `rate_limit.db` | MAI committare; già in `.gitignore`; aggiungere guard |
| **REQUIRES REVIEW** | `docs/` (architettura, audit), `AUDIT_REPORT.md`, `AEON_DEFINITIONS.md`, `backend/services/`, `backend/smoke_all.py`, `perf_benchmark.py`, `backend/data/*.json` di test | classificare individualmente |

---

## 5bis. Repository Boundary (formale, approvato M5.2)

### Da versionare (SOURCE OF TRUTH)

- Source code: `backend/` (core, api, models, services), `frontend/` (src,
  components, stores, services, pages, lib, locales, hooks, styles),
  `aeon_core/` (libreria sorgente autonoma).
- Test: `backend/tests/`, `tests/` (root), `frontend/src/__tests__/`.
- Config riproducibile: `pyproject.toml`, `Makefile`, `install.sh`,
  `setup.sh`, `run.sh`, `run.bat`, `setup.bat`, `docker-compose*.yml`,
  `nginx.conf`, `Dockerfile*`, `.dockerignore`, `.github/workflows/`.
- Dependency manifests: `backend/requirements.txt`,
  `frontend/package.json`, `frontend/package-lock.json`.
- Documentazione: `README*`, `docs/`, review/audit `.md` a root.
- Architecture constitution: `docs/AEON_ARCHITECTURE_CONSTITUTION.md`.
- Recovery tooling e artefatti milestone: `recovery/` (design, report,
  baseline M2-M5).
- Fixture deterministiche: `backend/data/aeon_learning_evolution_test_v05.json`,
  `backend/data/aeon_learning_validation_v04.json`,
  `backend/data/terra_knowledge_test.json`.

### NON da versionare (mai, salvo esplicita giustificazione)

- Runtime state: `backend/state.json`, `state.json.bak.*`, `state.json.manifest`,
  `state.json.manifest.json`, `state.json.recovery_artifacts.json`,
  `state.json.lock`.
- Temporary state: `backend/.state.*.tmp` (residui atomic_write).
- PID/lock files: `*.lock`.
- Logs: `*.log`.
- Cache: `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/`,
  `.mypy_cache/`, `.coverage`.
- Virtualenv: `.venv/`, `.venv_*/`, `venv/`.
- `node_modules/`, `.next/`, `dist/`, `build/`, `*.egg-info/`.
- Secret/credential: `.env`, `.env.local`, `.env.production`,
  `backend/data/users.json`, `backend/data/users.json.tmp`,
  `backend/data/.jwt_secret`, `*.key`, `*.pem`, `*.cert`,
  `backend/data/aeml/`, `backend/data/dcf/`, `backend/data/ccsf/`.
- Database/runtime artifacts: `backend/rate_limit.db*`,
  `backend/core/data/aeon_memory_archive.json.gz`,
  `backend/data/acos_state.json`, `backend/data/telemetry_cache.json`,
  `backend/data/knowledge_gaps.json`.

`backend/state.json` è **runtime state**, non source-of-truth (I-R1).

---

## 6. Invarianti (proposti)

- **I-R1**: `backend/state.json` e i suoi derivati runtime (manifest,
  recovery_artifacts, lock, backups) NON sono mai versionati.
- **I-R2**: la baseline pre-M4 (`recovery/phase4/baseline/`) resta immutabile e
  versionata come riferimento storico.
- **I-R3**: la baseline M4 (`recovery/development/M4/baseline/`) è versionata.
- **I-R4**: nessun segreto (API key, JWT secret, credenziali, `.env`) può
  entrare nel repo (guard CI + hook).
- **I-R5**: un checkout pulito del branch milestone è riproducibile
  (install → run → test) senza file runtime preesistenti.
- **I-R6**: il commit avviene per categoria milestone, mai `git add -A`
  indiscriminato; ogni commit è verificabile con `git status` pulito al
  termine.

---

## 7. Rischi e mitigazioni

| Rischio | Mitigazione |
| ------- | ----------- |
| `git rm --cached backend/state.json` altera il working tree | `--cached` non tocca il file su disco; verificare hash post-op (resta `28a4dc2eadffd6f0`) |
| Commit accidentale di runtime state/segreti | pre-commit hook + `.gitignore` aggiornato + scan CI (git-secrets/gitleaks) |
| `aeon_core/` potrebbe essere codice vivo non ancora migrato | classificazione dedicata; se è sorgente funzionale → TRACK; se duplicato → IGNORE (come `github/`) |
| 26k file tracked contiene generati storici | audit campione; eventuale `git rm --cached` di generati accertati |
| Frontend `node_modules`/`.next` untracked | già ignorati; verificare nessun `.lock` di runtime tracked |
| `backend/data/*.json` misto (runtime + test fixtures) | separare fixtures di test (TRACK) da runtime state (IGNORE) |

---

## 8. Piano step-by-step (proposto)

1. **Freeze**: server STOPPED, baseline pre-M4/M4 SHA-256 verificati (REGOLA 0).
2. **Classificazione completa**: produrre tabella per ogni file untracked
   (script audit + review manuale).
3. **`.gitignore` update**: aggiungere pattern mancanti (FASE 5 gap).
4. **Untrack runtime state**: `git rm --cached backend/state.json
   backend/state.json.bak.*` + verifica hash su disco.
5. **Commit sorgenti** per categoria: core, api, models, tests, frontend, root
   scripts/config, CI. Verificare `git status` pulito.
6. **Commit recovery/docs**: `recovery/`, baseline M4, report audit, costitution.
7. **Commit .env.example** (solo esempio, mai `.env`).
8. **Guard anti-secret**: pre-commit hook locale + workflow CI (se `.github/`).
9. **Verifica riproducibilità**: clone in tmp dir, `pip install -r
   backend/requirements.txt`, boot smoke senza state, suite key.
10. **Restore/verifica**: baseline intatta, nessuna regression, server STOPPED.
11. **Documentazione**: `REPRODUCIBILITY.md` + aggiornamento Costituzione.

---

## 9. Gate (DoD)

- [ ] `git status` pulito (zero modifiche/untracked non classificati) al termine
- [ ] `backend/state.json` non più tracked; hash su disco invariato
- [ ] `.gitignore` copre tutti i gap FASE 5 (`.state.*.tmp`, manifest, core/data)
- [ ] Nessun segreto rilevato da scan (gitleaks/git-secrets) su HEAD
- [ ] Checkout pulito riproducibile: install + boot smoke + suite key PASS
- [ ] Baseline pre-M4 e M4 byte-intatte, server STOPPED
- [ ] Nessun refactoring funzionale introdotto (delta = solo versioning)
- [ ] Report M5 + aggiornamento Costituzione (se serve)

---

## 10. Rollback

- Ogni `git rm --cached` è reversibile con `git checkout HEAD -- <path>`
  (il file su disco NON è mai cancellato).
- Commit divisi per categoria → revert granulare per commit.
- Backup del working tree pre-operazione (tar) se richiesto.

---

## 11. Relazione con Costituzione

- **§11.5 (AD-10)**: la baseline è immutabile durante audit; il passo 4
  (untrack) preserva i byte → nessuna violazione.
- **§19 (M4)**: baseline M4 versionata in `recovery/development/M4/baseline/`
  (I-R3).
- **§12 Development Rules**: procedura milestone (audit→design→implement→test
  →runtime→snapshot→restore→STOP) applicata a M5.
- **AD-9**: risolto alla conclusione di M5 (repo riproducibile).

---

## 12. Note conclusive

M5 NON è un refactoring: è la prima milestone di consolidamento operativo.
Risolve AD-9 e rende il repository la fonte di verità del codice, separando
chiaramente sorgente, generati e runtime state, con baseline preservate e
guard anti-secret. L'esito del POST_M4 audit (verdict) determina se procedere.
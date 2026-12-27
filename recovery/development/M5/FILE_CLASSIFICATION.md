# M5 — FILE CLASSIFICATION

**Date:** 2026-08-16
**Method:** `git status --porcelain -uall` + `git ls-files` audit (M5.1)
**Repository:** /Users/g_dl/AEON

## 1. Panoramica

| Categoria | Count | Note |
| --------- | ----- | ---- |
| Tracked totali | 26.765 | |
| Tracked NON-generated (source/test/docs) | ~260 | |
| Tracked `node_modules` | 26.368 | GENERATED — da untrack |
| Tracked `dist/` | 8.037 | GENERATED — da untrack |
| Tracked `__pycache__`/`.pyc` | 100 | GENERATED — da untrack |
| Tracked `.next` | 37 | GENERATED — da untrack |
| Tracked `.coverage` | 1 | GENERATED — da untrack |
| Untracked (porcelain -uall) | 936 | file reali (395 voci aggregate) |
| Modificati (M) | 188 | source pre-M4 + runtime state |
| Deleted (D) | 1 | `frontend/.next/.DS_Store` (generato) |

## 2. Categorie e policy

### SOURCE — da versionare

| Path/Pattern | Motivo | Policy Git | Azione |
| ------------ | ------ | ---------- | ------ |
| `backend/core/*.py` (262 untracked + ~40 modified) | sorgente backend | TRACK | `git add` mirato |
| `backend/api/*.py` (incl. `_routes_legacy.py`) | sorgente route | TRACK | `git add` mirato |
| `backend/models/*.py` (12 untracked) | sorgente modelli | TRACK | `git add` mirato |
| `backend/services/*.py` (4) | sorgente service layer | TRACK | `git add` mirato |
| `backend/main.py`, `backend/requirements.txt` | entrypoint + deps | TRACK | `git add` |
| `frontend/components|src|stores|services|pages|lib|locales|hooks|styles/*` (untracked 77 tsx + 11 ts) | sorgente frontend | TRACK | `git add` mirato |
| `aeon_core/*.py` (171) | libreria Python separata (import autonoma) | TRACK | `git add` mirato (valutare — libreria sorgente) |
| `pyproject.toml`, `Makefile`, `install.sh`, `setup.sh`, `run.sh`, `run.bat`, `setup.bat` | tooling | TRACK | `git add` |
| `docker-compose.prod.yml`, `docker-compose.yml`, `nginx.conf`, `Dockerfile` (backend+frontend), `.dockerignore` | deploy config | TRACK | `git add` |
| `.github/workflows/ci.yml` | CI | TRACK | `git add` |
| `backend/smoke_all.py` | smoke tooling | TRACK | `git add` (REQUIRES_REVIEW confermato come tooling) |
| `perf_benchmark.py` | perf tooling | TRACK | `git add` |

### TEST — da versionare

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `backend/tests/*.py` (143 untracked) | suite backend | TRACK | `git add` mirato |
| `tests/*.py` root (conftest, test_aeon_core, test_dcf, test_ethics, test_inference, test_metacognition, test_protocol_v2) | suite aeon_core | TRACK | `git add` mirato |
| `frontend/src/__tests__/*.tsx` | test frontend | TRACK | `git add` |

### DOCUMENTATION — da versionare

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `README.md` (modificato), `README.github.md` | documentazione | TRACK | `git add` |
| `docs/*.md` (39 untracked) | architettura/audit | TRACK | `git add` mirato |
| `AEON_ARCHITECTURAL_REVIEW.md`, `AEON_DEFINITIONS.md`, `AUDIT_REPORT.md`, `AUDIT_TECNICO_2026.md`, `IMPROVEMENT_REPORT.md`, `analisi-tab-frontend.md`, `architettura-aeon.md`, `frontend-backend-discrepanze.md`, `math.md`, `verifica-critica-aeon.md` | documentazione/review | TRACK | `git add` (documenti milestone/review) |
| `session-ses_*.md` (3) | sessioni recovery | TRACK | `git add` (artefatti recovery) |

### RECOVERY — da versionare (artefatti milestone)

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `recovery/` (158 untracked) | artefatti milestone M2-M5 (audit, design, report, baseline) | TRACK | `git add` mirato |
| `recovery/phase4/baseline/` | baseline pre-M4 (I-R2) | TRACK | già presente? verificare |
| `recovery/development/M4/baseline/` | baseline M4 (I-R3) | TRACK | `git add` |
| `demo/aeon-tutorial` | demo | TRACK | `git add` (REQUIRES_REVIEW) |

### GENERATED — MAI versionare (da untrack)

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `**/__pycache__/`, `*.pyc` (100 tracked) | bytecode | UNTRACK | `git rm --cached -r` |
| `node_modules/` (26.368 tracked) | deps JS | UNTRACK | `git rm --cached -r` |
| `frontend/.next/` (37 tracked) | build Next | UNTRACK | `git rm --cached -r` |
| `backend/dist/` (8.037 tracked) | build | UNTRACK | `git rm --cached -r` |
| `.coverage` (1 tracked) | coverage report | UNTRACK | `git rm --cached` |
| `*.egg-info/`, `build/` | build python | UNTRACK | pattern `.gitignore` |

### RUNTIME — MAI versionare (da untrack + ignore)

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `backend/state.json` (tracked) | runtime state AEON | UNTRACK + IGNORE | `git rm --cached` (file su disco intatto) |
| `backend/state.json.bak.*` (2 tracked) | backup runtime | UNTRACK + IGNORE | `git rm --cached` |
| `backend/state.json.manifest` (untracked) | journal runtime | IGNORE | `.gitignore` |
| `backend/state.json.manifest.json` (untracked) | journal runtime | IGNORE | `.gitignore` |
| `backend/state.json.recovery_artifacts.json` (untracked) | recovery runtime | IGNORE | `.gitignore` |
| `backend/state.json.lock` (untracked) | lock runtime | IGNORE | `.gitignore` |
| `backend/.state.*.tmp` (7) | residui atomic_write | IGNORE | `.gitignore` |
| `backend/core/data/aeon_memory_archive.json.gz` | archive runtime | IGNORE | `.gitignore` |
| `backend/data/telemetry_cache.json`, `backend/data/acos_state.json`, `backend/data/knowledge_gaps.json`, `backend/data/aeon_learning_evolution_test_v05.json`, `backend/data/aeon_learning_validation_v04.json`, `backend/data/terra_knowledge_test.json`, `backend/data/knowledge_flow_audit_report.md` | dati runtime/test runtime | IGNORE (REQUIRES_REVIEW per i fixture di test veri) | `.gitignore` |
| `backend/rate_limit.db` (+wal/shm) | DB runtime | IGNORE | già ignorato (verificare) |

### SECRET/PRIVATE — MAI versionare

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `.env`, `.env.local`, `.env.production` | env locali | IGNORE | già in `.gitignore` |
| `backend/data/users.json`, `backend/data/users.json.tmp`, `backend/data/.jwt_secret` | utenti/JWT | IGNORE | già in `.gitignore` |
| `*.key`, `*.pem`, `*.cert` | chiavi/certificati | IGNORE | già in `.gitignore` |
| `backend/data/aeml/`, `dcf/`, `ccsf/` | dati sensibili | IGNORE | già in `.gitignore` |
| `.env.example` | esempio (nessun secret reale) | TRACK | `git add` (esempio, not real) |

### LOCAL — MAI versionare

| Path/Pattern | Motivo | Policy | Azione |
| ------------ | ------ | ------ | ------ |
| `.venv/`, `.venv_*/`, `venv/` | virtualenv | IGNORE | già in `.gitignore` |
| `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/` | cache tooling | IGNORE | già in `.gitignore` |
| `.DS_Store` | macOS | IGNORE | già in `.gitignore` |

### REQUIRES_REVIEW — da decidere individualmente

| Path/Pattern | Motivo | Decisione |
| ------------ | ------ | --------- |
| `aeon_core/` (171 py + egg-info) | libreria Python: è un prodotto sorgente autonomo o codice da consolidare in backend? | Se è sorgente viva → TRACK (rimuovere egg-info). Egg-info è generato. |
| `demo/aeon-tutorial` | contenuto? | Da ispezionare. |
| `backend/data/*.json` | separare fixture di test deterministici (TRACK) da runtime (IGNORE) | `aeon_learning_evolution_test_v05.json` e `aeon_learning_validation_v04.json` sono fixture di test → TRACK; gli altri → IGNORE. |
| `backend/smoke_all.py`, `perf_benchmark.py` | tooling non testato | TRACK (tooling) — confermato. |

## 3. File Deleted (D)

| File | Classificazione | Azione |
| ---- | --------------- | ------ |
| `frontend/.next/.DS_Store` | GENERATED | già eliminato su disco; in M5 verrà untracked con `.next/` |

## 4. Conclusioni

- Il repository contiene ~34.500 file generati tracked (node_modules 26.368,
  dist 8.037, __pycache__ 100, .next 37, .coverage 1) che devono essere
  rimossi dall'indice.
- Il source reale tracked è ~260 file; l'inventory ha identificato 936 file
  untracked reali da classificare (source/test/docs/recovery da aggiungere).
- Runtime state (`state.json*`, `.state.*.tmp`, `core/data`, lock, manifest)
  deve essere untracked e ignorato.
- Nessun secret reale rilevato nell'inventory (solo `.env.example` e password
  di test).
- `backend/state.json` è runtime state (I-R1), NON source-of-truth.
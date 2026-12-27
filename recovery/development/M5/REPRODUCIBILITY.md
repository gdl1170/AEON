# M5 — REPRODUCIBILITY GUIDE

**Milestone:** M5 — Reproducibility / Version Control Consolidation
**Scope:** come passare da un checkout pulito del branch milestone a un
ambiente funzionante (I-R5), senza alcun file runtime preesistente.

---

## 1. Prerequisiti

- Python >= 3.11
- Node.js (LTS) + npm
- (Opzionale) Docker per deploy `--prod`

## 2. Clone pulito

```bash
git clone <repo> aeon
cd aeon
```

Un checkout pulito contiene SOLO source/test/docs/recovery/config (1.138
file al commit `218bd6dd`). **Non contiene** `backend/state.json` né alcun
derivato runtime (I-R1), né generati, né segreti.

## 3. Install

```bash
./install.sh          # backend venv + requirements + aeon_core (editable) + frontend deps
```

Oppure manualmente:

```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e ..     # installa il pacchetto root aeon_core (editable)
cd ..

# Frontend
cd frontend && npm install
```

> **Requisito `aeon_core`**: il backend importa `aeon_core` (es. in
> `core/state_manager._init_ethics`, `from aeon_core.ethics.ethical_core
> import EthicalCore`). `aeon_core` NON è in `backend/requirements.txt`:
> viene installato come pacchetto del repository root via
> `pip install -e .` (pyproject `[project] name = "aeon_core"`). Senza
> questo passo il boot fallisce con `ModuleNotFoundError: No module named
> 'aeon_core'`. `install.sh` esegue entrambi i passi.

## 4. Boot smoke

```bash
cd backend
.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers
```

Atteso: log `[AEON] Avvio fresco — nessuno stato precedente trovato`,
`/docs` risponde 200. Il runtime state (`backend/state.json`) viene creato
al primo boot ed è volutamente non versionato (I-R1).

## 5. Test

```bash
cd backend
.venv/bin/pytest tests/ -v
```

Suite key per gate: `test_fase518_release_candidate.py`,
`test_cognitive_metrics_integrity.py`, `test_validation_pipeline_recovery.py`
(verificati: 5 passed su clean clone).

Coverage: `--cov-fail-under=60` è impostato in `backend/pyproject.toml`;
la suite completa deve restare ≥ 60%.

## 6. Baseline

| Baseline | Path versionato | SHA-256 (immutabile) |
| -------- | --------------- | -------------------- |
| Pre-M4    | `recovery/phase4/baseline/` | `28a4dc2eadffd6f0` (state) |
| M4        | `recovery/development/M4/baseline/` | byte-identical |

Le baseline sono byte-intatte e NON cambiano con i commit (REGOLA ASSOLUTA 0).

## 7. Verifica eseguita (2026-08-16)

Clean clone locale: install + boot smoke (`/docs` 200, cold start) + suite
key (`5 passed`). PASS.

## 8. Guardie anti-secret

- `.gitignore`: runtime state, dump recovery, `recovery/phase1/original/`
  (credential hash reali).
- `backend/.pre-commit-config.yaml`: hook pre-commit.
- CI: `.github/workflows/ci.yml`.
# Testing

Guida a come eseguire i test del progetto, la regressione, ruff, coverage e
le verifiche shadow/pilot.

## Prerequisiti

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Pytest

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/pytest tests/ -q \
    -p no:cacheprovider -o addopts=""
```

- La suite completa include i test delle FASE 5.2–5.18
  (`tests/test_fase5*.py`).
- Prima di una suite completa eliminare eventuali file `rate_limit.db*`:

```bash
rm -f rate_limit.db*
```

### Suite di una singola fase

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/pytest \
    tests/test_fase517_rollout.py -q -p no:cacheprovider -o addopts=""
```

## Regressione

La regressione deve rimanere **identica** al baseline.

- Baseline: `/var/folders/.../opencode/fase510_baseline_failures.txt`
  (44 failure pre-esistenti).
- Dopo ogni fase, confrontare le failure con il baseline:

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/pytest tests/ -q \
    -p no:cacheprovider -o addopts="" 2>&1 | grep "^FAILED" | sort > /tmp/new_f.txt
comm -13 /tmp/base_f.txt /tmp/new_f.txt   # deve essere vuoto
```

- Risultato certificato (FASE 5.16/5.17): `2263 passed / 44 failed /
  2 skipped / 2 xfailed`.

## Ruff

```bash
.venv/bin/ruff check core/ tests/
```

- Il progetto usa `pyproject.toml` (line-length 120, select E,F,I,N,W).
- Le FASE 5.x sono verificate con `ruff check` pulito.

## Coverage

```bash
.venv/bin/pytest tests/ -p no:cacheprovider \
    --cov=. --cov-report=term-missing --cov-fail-under=60
```

- Configurato in `backend/pyproject.toml`.
- La FASE 5.16 ha certificato coverage della Knowledge Authority al 100%.

## Verifica shadow

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/pytest \
    tests/test_fase58_shadow_evidence.py -q -p no:cacheprovider -o addopts=""
```

- Verifica che la shadow pipeline non produca side effect e raccolga
  evidenze solo in modalità SHADOW.

## Verifica pilot

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/pytest \
    tests/test_fase56_pilot.py tests/test_fase59_pilot_execution.py -q \
    -p no:cacheprovider -o addopts=""
```

- Verifica allowlist, domini, metriche e rollback del pilot.

## Verifica release candidate (FASE 5.18)

```bash
PYTHONPATH=/Users/g_dl/AEON/backend .venv/bin/python -c \
    "from core import fase518 as f; print(f.evaluate_release_candidate(tests_passed=2263, tests_failed=44, regression_unchanged=True)['decision'])"
```

- Verifica repository, build, checklist e decisione finale (READ_ONLY).

# M4 — POST-M4 AUDIT REPORT

**Date:** 2026-08-16
**Repository:** /Users/g_dl/AEON
**Audit type:** verifica post-M4 (contratto M4) + preparazione M5
**Reference:** M4 design (`recovery/development/M4/00_DESIGN.md`), M4 baseline,
Costituzione §11.5/§19

---

## REGOLA 0 — Protezione baseline

| Check | Result |
| ----- | ------ |
| Server backend/frontend attivi | **STOPPED** (ps + lsof :8000/:3000, nessun processo) |
| `backend/state.json` sha256 | `28a4dc2eadffd6f0...` = pre-M4 ✓ |
| `backend/state.json.manifest` sha256 | `11de6092fdaa89e7...` = pre-M4 ✓ |
| Baseline M4 | byte-identical al pre-M4 ✓ |

---

## FASE 1 — Verifica contratto M4

### 1.1 Dirty authority

- `_dirty_modules` è l'unica authority (definita in `core/persistence.py:233`,
  aggiornata solo in `mark_dirty`/`_save_incremental`/`is_dirty`).
- `self._dirty` come meccanismo operativo **ASSENTE** nei path di persistenza.
  Unico residuo: `VectorIndex._dirty` in `evolutionary_memory.py` (cache
  in-memory del VectorIndex per rebuild dell'indice — NON è persistenza).
- `_full_state_cache`: **zero riferimenti** (rimosso in M4.3).
- `mark_dirty("*")` interpretato correttamente (`_dirty_modules.update(_ALL_MODULE_KEYS)`).
- **Mutation paths verificati** (tutti convergono su `persistence.mark_dirty()`):
  - route API: `_sm.mark_dirty()` → `mark_dirty("*")` (state.py:1165/1225/1244,
    web_files.py:394/489/548);
  - core: `mark_dirty("knowledge_graph")` (semantic_learning_layer,
    kg_authority_router), `mark_dirty("cmc")` (cognitive_memory_controller),
    `_mark_dirty("evolution_history")` (evolution_history);
  - state_manager: `persist(force)` → `mark_dirty("*")`;
    `mark_module_dirty(module_key)` → `mark_dirty(module_key)`.
- Nessun percorso di mutazione autorizzato bypassa `persistence.mark_dirty()`.

### 1.2 Persistence

- `_save_incremental(kwargs, force_full=False)` (persistence.py:927): full-save
  quando `force_full` OR `not _dirty_modules` OR intervallo 30s OR file mancante.
- `_dirty_modules.clear()` (riga 993) SOLO dopo `atomic_write` (981) +
  `record_write` (988) riusciti. `except: raise` (995-997) → su failure il dirty
  resta intatto (retry, no silent loss).
- `force=True` → `mark_dirty("*")` + `save_state(force_full=True)`.
- `flush(timeout=30)` attende il thread di salvataggio (state_manager).

### 1.3 RPO

- Contratto **RPO ≤ 30s** coerente: `_FORCE_SAVE_INTERVAL = 30.0`,
  `_SAVE_INTERVAL = 10.0`. Il loop `periodic_save_loop` chiama `persist()` ogni
  3s ma la scrittura fisica è governata dal contratto full-save/dirty/force.
- **Nessun drift** "incremental every 3s" nel codice. I riferimenti
  "incrementale" nei docs descrivono il modello di persistenza, non un contratto
  a 3s.

### 1.4 Shutdown

- Percorso verificato in `main.py` (132-139): STOP mutations → `persist(force=True)`
  → `flush(timeout=30)` → warning se non confermato → exit. Il thread daemon
  NON è più l'unica garanzia.

### 1.5 Test isolation

- `tests/conftest.py`: redirect `SAVE_PATH`/`_ASSET_DIR` a temp a livello modulo
  (prima della collection). Nessun test scrive `backend/state.json` (scan
  statico: tutti i `write_text`/`open w` sono su `tmp_path`).

**FASE 1: PASS**

---

## FASE 2 — Test mirati

| # | Scenario | Test | Result |
| - | -------- | ---- | ------ |
| 1 | dirty core-only | `test_core_mutation_alone_persists` | PASS |
| 2 | dirty route | `test_route_mutation_wildcard_persists` + `test_runtime_route_mutation_reaches_dirty_and_persists` | PASS |
| 3 | multiple dirty modules | `test_multiple_dirty_modules_single_contract` | PASS |
| 4 | successful persistence | `test_force_full_writes_immediately` + `test_dirty_cleared_after_successful_write` | PASS |
| 5 | failed persistence | `test_atomic_write_failure_preserves_previous_state` | PASS |
| 6 | dirty retention after failure | `test_dirty_retained_after_failed_write` | PASS |
| 7 | shutdown flush | `test_shutdown_force_persist_then_flush` | PASS |
| 8 | atomic write failure | `test_atomic_write_failure_preserves_previous_state` | PASS |
| 9 | recovery after interrupted write | `test_recovery_after_interrupted_write` + `test_recovery_transaction_on_corrupt_state` | PASS |
| 10 | baseline isolation | `test_no_direct_write_outside_persistence` + conftest | PASS |

Suite mirata: **15/15 PASS**. Regressione dirty-related (m2/phase2/phase4/m3/
shutdown): **87 passed**, baseline intatta.

**FASE 2: PASS**

---

## FASE 3 — Regressione completa

| Gate | Result |
| ---- | ------ |
| Full suite | **2703 passed, 2 skipped, 2 xfailed, 0 failed** |
| Coverage | 67.54% ≥ 60% |
| `backend/state.json` dopo suite | byte-exact `28a4dc2eadffd6f0` (nessuna contaminazione) |
| fase518 integrity | PASS |
| Recovery (stato corrotto) | FAIL-CLOSED (`NoValidBackup`) |

### Delta pre-M4 baseline vs post-M4 working tree

| Categoria | Delta | Classificazione |
| --------- | ----- | --------------- |
| Stato (`state.json`+manifest) | **0** (byte-identical) | nessun delta |
| Codice M4 | `persistence.py`, `state_manager.py`, `main.py`, `fase518.py` | codice M4 atteso |
| Test M4 | `conftest.py`, `test_benchmark.py`, `test_m4_*.py` | test M4 |
| Modifiche pre-M4 | 73 file sorgenti (M2/M3, mai committati) | preesistente, per M5 |
| Untracked | 395 file | per M5 (FASE 5) |
| `.state.*.tmp` | 6 residui atomic_write | recovery/generati |

**FASE 3: PASS**

---

## FASE 4 — Finding residui (AD-3..AD-9)

| Finding | Stato | Cambiato da M4? | Nota |
| ------- | ----- | --------------- | ---- |
| AD-3 eager `_shared.py` | presente | No | `_sm = get_state()` |
| AD-4 264 legacy route | confermato | No | 264 `@router.*` |
| AD-5 doc drift chat/upload/scan | presente | No | |
| AD-6 `load_snapshot` soft | presente | No | 3 route load_snapshot |
| AD-7 rate-limit | presente | **Nota** | ora SQLite persistente (per-IP); il budget generale resta process-local |
| AD-8 `dcf/start` poweruser default | presente | No | `role: "poweruser"` default |
| AD-9 git/reproducibility | presente | No | 2 commit, 395 untracked |

Nessun fix introdotto. AD-7: evoluzione pre-M4 documentata (non da M4).

**FASE 4: PASS (nessun finding mutato da M4; AD-7 nota)**

---

## FASE 5 — Git/Reproducibility audit

| Item | Valore |
| ---- | ------ |
| Commit | 2 |
| File tracked | 26.765 |
| File untracked | 395 (143 tests, 138 core, 35 frontend/components, 12 models, 7 data, 13 root scripts/config, ecc.) |
| `.gitignore` | ben strutturato; **gap**: `.state.*.tmp` (6), `state.json.manifest`, `recovery_artifacts.json`, `.lock`, `core/data/` NON ignorati |
| `backend/state.json` | **tracked** (nonostante pattern `.gitignore`); mostra `M` nel working tree |
| `backend/state.json.bak.*` | 2 tracked |
| Secret scan (395 untracked) | **nessun segreto reale**; solo `TestPass1!` nei test |
| `.env.example` | untracked, candidato TRACK (esempio, no secret) |
| `rate_limit.db` | ignorato ✓ |

### Classificazione proposta

Vedi `recovery/development/M5/00_DESIGN.md` §5 (TRACK/IGNORE/GENERATED/
RECOVERY/LOCAL/REQUIRES REVIEW).

**FASE 5: PASS (con gap .gitignore e runtime-state tracked — input M5)**

---

## FASE 6 — Preparazione M5

`recovery/development/M5/00_DESIGN.md` scritto (proposta, nessuna
implementazione): scope/non-scope, invarianti I-R1..I-R6, rischi, piano
step-by-step (11 step), gate DoD, rollback, relazione con Costituzione
§11.5/§12/§19, AD-9.

---

## VERDICT

### PASS

- Contratto M4 verificato staticamente e dinamicamente (dirty authority unica,
  persistence corretta, RPO ≤30s, shutdown flush, test isolation).
- Test mirati: 15/15 PASS; regressione: **2703 passed, 0 failed**,
  coverage 67.54% ≥ 60%.
- Recovery FAIL-CLOSED PASS; fase518 integrity PASS.
- Baseline pre-M4 e M4 byte-intatte e immutabili; server STOPPED.
- Nessuna regressione.
- Finding residui AD-3..AD-9 invariati e classificati (input M5).

**Nota non bloccante:** AD-7 (rate-limit) è ora SQLite-backed (evoluzione
pre-M4), e la FASE 5 ha evidenziato il debito AD-9 (repo non riproducibile) con
gap `.gitignore` e runtime-state tracked — tutto demandato alla milestone M5
(design proposto). Nessuna di queste è una violazione del contratto M4.

**Verdict: PASS** — M4 consolidata. Si può procedere con M5 (design proposto
in `recovery/development/M5/00_DESIGN.md`).

---

## Deliverable

1. `recovery/development/M4/POST_M4_AUDIT_REPORT.md` (questo file)
2. `recovery/development/M5/00_DESIGN.md` (proposta M5)
3. Aggiornamento `TECHNICAL_DEBT_REGISTER.md` (verificato: TD-001/002/003 RISOLTO)
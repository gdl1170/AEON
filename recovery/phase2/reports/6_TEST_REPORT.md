# TEST REPORT — AEON PHASE 2

Numero e risultato dei test (§30, §31).

## Esecuzione

Comando:

```bash
.venv/bin/python -m pytest tests/test_phase2_persistence_safety.py --no-cov -q
```

**Risultato: 30 passed, 0 failed.**

## Copertura per requisito

### Recovery (§21, §22, §23)

| Test | Verifica |
|---|---|
| `test_clean_parse_full` | parse completo di un payload valido |
| `test_prefix_recovery_parse` | prefisso recuperato davanti a garbage |
| `test_missing_state` | outcome MISSING |
| `test_corrupted_state` | outcome CORRUPTED |
| `test_invalid_schema` | outcome INVALID_SCHEMA |
| `test_valid_empty` | outcome VALID_EMPTY (accettato) |
| `test_valid_with_data` | outcome VALID |
| `test_semantics_dangling_edge` | outcome INVALID_SEMANTICS |
| `test_clean_state_noop` | stato valido non toccato dal recovery |
| `test_missing_state_returns_missing` | MISSING → nessun recovery |
| `test_corrupted_no_backup_halts` | **HALT** `NoValidBackup`, mai `{}` |
| `test_corrupted_all_backups_invalid_halts` | **HALT** anche con backup invalidi |
| `test_corrupted_valid_backup_recovers` | RECOVERED + attivato + original preservato |
| `test_corrupted_recovers_recoverable_prefix` | recovery di un prefisso (da_prefix=true) |

### Persistence (§20, §13-§15)

| Test | Verifica |
|---|---|
| `test_atomic_write_roundtrip` | write → hash = sha256 del file |
| `test_atomic_write_invalid_rejected_preserves_previous` | payload invalido rifiutato, precedente intatto |
| `test_atomic_write_uses_unique_temps` | nessun `.state.*.tmp` residuo |
| `test_kill_during_serialization_keeps_previous` | crash prima del replace → precedente valido |
| `test_kill_after_replace_keeps_new_valid` | crash dopo replace → nuovo valido |

### Backup / rotazione

| Test | Verifica |
|---|---|
| `test_recoverable_prefix_beats_valid_empty` | **incidente reale**: prefisso ricco vince sul vuoto |
| `test_never_picks_invalid` | backup invalidi mai selezionati |
| `test_ranking_data_quantity_ties_mtime` | più dati > più recente |
| `test_never_rotates_protected_artifact` | artifact protetto mai rimosso |
| `test_never_removes_only_valid_backup` | solo backup valido mai rimosso |
| `test_rotation_respects_max` | rispetta max_backups |

### Concorrenza (§31)

| Test | Verifica |
|---|---|
| `test_no_corruption_with_concurrent_writers[4]` | 4 processi ×5 write → nessuna corruzione |
| `test_no_corruption_with_concurrent_writers[8]` | 8 processi ×5 write → nessuna corruzione |

### Regressione incidente reale (§23, §24)

| Test | Verifica |
|---|---|
| `test_aug12_backup_recovers` | 1352/1306/2000/817/50 verificati sul backup |
| `test_aug12_full_recovery_transaction` | transazione completa → 1352/1306/2000/817/50 + valid |
| `test_aug12_beats_empty_backup` | il backup 07-10 **non** vince più |

## Test di regressione esistenti eseguiti

| Suite | Risultato |
|---|---|
| `test_benchmark.py` | ✅ (roundtrip save/load OK) |
| `test_state_restore_resilience.py` (aggiornato) | ✅ 3 passed |
| `test_write_invariant.py` | ✅ |
| `test_api.py` `test_route_registration.py` `test_shutdown_cleanup.py` | ✅ 47 passed |

## Lint (ruff)

| Target | Risultato |
|---|---|
| `core/persistence_safety.py` (NUOVO) | ✅ **All checks passed** |
| `tests/test_phase2_persistence_safety.py` (NUOVO) | ✅ **All checks passed** |
| `tests/test_state_restore_resilience.py` (aggiornato) | ✅ **All checks passed** |
| `core/persistence.py` / `core/state_manager.py` (righe modificate PHASE 2) | ✅ nessun errore nuovo introdotto |

Gli errori ruff residui in `persistence.py`/`state_manager.py` (F821 undefined
type annotations per i moduli estrattori rimossi, F841 in `_extract_*` signature
block, E741, import locali non ordinati) sono **preesistenti nel worktree** e
riferiti ai moduli language/concept rimossi (§28/§29) — nessuno cade sulle righe
modificate dalla PHASE 2 (verificato per confronto con `git show HEAD:`).

## Test preesistenti rotti (NON causati dalla PHASE 2)

| Test | Causa |
|---|---|
| `test_no_silent_except_pass_remain` | offender preesistenti in file non toccati (cognitive_runtime, event_bus, …); i `pass` in `persistence.py:1951` e `state_manager.py:823` sono nel codice originale del worktree (git blame pre-PHASE 2). File untracked, non in HEAD. |
| `test_health_checks.py::test_health_endpoint_compatible_and_additive` | richiede campo `crypto` nel `/health` mai implementato (0 occorrenze in HEAD). File untracked. |

Entrambi documentati in REMAINING GAPS; fuori scope PHASE 2.
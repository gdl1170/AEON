# FAILURE STATE MODEL — AEON PHASE 2

Stati espliciti del ciclo di persistenza (§4, §5, §32).

## Stati

| Stato | Semantica | Azione runtime |
|---|---|---|
| **VALID** | Parsea interamente, schema+semantica OK, contiene conoscenza | carica normalmente |
| **VALID_EMPTY** | Parsea, schema OK, 0 nodi/edge/candidate/memoria (stato esplicito vuoto) | carica (è un VALID con zero dati) |
| **MISSING** | Nessun file `state.json` | fresh start legittimo → log `EMPTY_STATE` |
| **CORRUPTED** | Non parsea, oppure parsea solo un prefisso (garbage successivo) | recovery transaction; se nessun backup → HALT |
| **INVALID_SCHEMA** | Parsea ma mancano chiavi richieste | **HALT** (`StateSchemaInvalid`) |
| **INVALID_SEMANTICS** | Parsea+schema OK ma id duplicati/ref pendenti | **HALT** (`StateValidationFailed`) |
| **RECOVERY_REQUIRED** | Stato non usabile e nessun backup valido | **HALT** (`RecoveryRequired`/`NoValidBackup`) |
| **RECOVERED** | Recovery ha attivato un backup (full o prefisso) | procede; log esplicito con origine |

## Eccezioni (PHASE 2 §32)

| Eccezione | Estende | Significato |
|---|---|---|
| `StateError` | Exception | base |
| `StateCorrupted` | StateError | file non parseabile / solo prefisso |
| `StateMissing` | StateError | file inesistente |
| `StateSchemaInvalid` | StateError | schema errato → HALT |
| `StateValidationFailed` | StateError | validazione fallita (pre/post save, recovery) |
| `RecoveryRequired` | StateError | recovery non completato → HALT |
| `NoValidBackup` | RecoveryRequired | corrotto e nessun candidato → HALT |
| `AtomicWriteFailed` | StateError | sequenza write/fsync/replace fallita |
| `ConcurrentWriteConflict` | StateError | writer concorrente (riservata; oggi il lock previene) |
| `BackupValidationFailed` | StateError | backup fallisce validazione durante rotazione/recovery |

## Invariante garantito dal codice e dai test

```text
CORRUPTION → DETECT → PRESERVE → RECOVER → VERIFY
```

MAI:

```text
CORRUPTION → FAIL → EMPTY STATE → CONTINUE
```

Il passaggio `{}`/stato vuoto come fallback di un load fallito **non esiste più**
nel codice: `load_state` ritorna `False` solo per `MISSING`, e solleva per ogni
altra condizione non recuperabile.

## Verificato dai test (§21, §22)

- `test_corrupted_no_backup_halts` → `NoValidBackup` (mai `{}`).
- `test_corrupted_all_backups_invalid_halts` → `NoValidBackup` (mai continue).
- `test_valid_empty` → `VALID_EMPTY` accettato (stato esplicito vuoto ≠ failure).
- `test_clean_state_noop` → stato valido non toccato dal recovery.
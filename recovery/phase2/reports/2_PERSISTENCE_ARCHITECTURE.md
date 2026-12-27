# PERSISTENCE ARCHITECTURE — AEON PHASE 2

Flusso end-to-end del ciclo di persistenza, con fail-closed.

## load

```
boot → restore() [state_manager.py:984]
  └─ load_state() [persistence.py]
      ├─ SAVE_PATH mancante          → return False  (MISSING, fresh OK)
      └─ recover_state() [persistence.py]
          └─ recovery_transaction() [persistence_safety.py]
              ├─ inspect_state() → outcome
              ├─ VALID / VALID_EMPTY        → nessuna azione, proceed
              ├─ INVALID_SCHEMA             → raise StateSchemaInvalid (HALT)
              ├─ INVALID_SEMANTICS          → raise StateValidationFailed (HALT)
              └─ CORRUPTED                  → vedi "recover" sotto
      ├─ se riuscito: parse + restore dei moduli in memoria
```

## validate

```
validate_schema(data)     → require evolutionary_memory + system_state (dict)
validate_semantics(data)  → id unici (nodes/edges/candidates/consolidated),
                            refs edge→node risolte, fingerprint candidate presenti
validate_state_dict(data) → schema + semantics (usato in save e recovery)
```

Outcome possibili (`StateOutcome`): VALID, VALID_EMPTY, MISSING, CORRUPTED,
INVALID_SCHEMA, INVALID_SEMANTICS, RECOVERY_REQUIRED, RECOVERED.

## recover

```
CORRUPTED (o unreadable)
  ├─ PRESERVE: os.replace(state.json → state.json.bak.<ts>)
  │     byte-for-byte; hash registrato nel manifest recovery-artifacts
  │     (kind=CORRUPTED_ORIGINAL) → mai rotato
  ├─ IDENTIFY: _list_backups() → select_recovery_candidate()
  │     parse (con prefisso) → schema → semantics → rank (data quantity,
  │     schema compatibilità, mtime come tie-break)
  ├─ nessun candidato valido → raise NoValidBackup (HALT)
  └─ STAGE + VERIFY + ACTIVATE: payload (prefisso se necessario)
        → atomic_write() sotto state_lock → journal RECOVERY_REQUIRED/RECOVERED
```

## save

```
persist() [state_manager] → _run_save → save_state() [persistence]
  └─ _save_incremental()
      ├─ full save: _ALL_MODULE_KEYS dirty
      ├─ estrazione moduli → _module_json_cache (json per modulo)
      ├─ _meta {schema_version, state_version, written_at} aggiunto
      └─ atomic_write(SAVE_PATH, full_json, validator=validate_state_dict)
            serialize → mkstemp unico → write → flush → fsync
            → reopen → reparse → validate → os.replace
      └─ _cleanup_old_backups() → safe_cleanup_backups()
      └─ record_write(journal manifest)
```

## backup

- Creazione: `recovery_transaction()` preserva i file corrotto → `.bak.<ts>`.
- Registrazione artifact: `register_recovery_artifact()` / `_register_artifact()`
  (manifest `state.json.recovery_artifacts.json`, per hash del contenuto).
- I 3 backup PHASE 1 (`.bak.1786541308`, `.bak.1783707990`, `.bak.1783715491`)
  registrati come `PHASE1_RECOVERY_ARTIFACT` → protetti dalla rotazione.

## atomic replace

```
mkstemp(prefix=".state.", dir=dirname) → write → flush → fsync
→ rileggi → parse_state_bytes (deve essere FULL) → validate_state_dict
→ os.replace(tmp, path)   [sotto state_lock()]
→ return sha256(payload)
```

Qualsiasi errore → `_safe_unlink(tmp)` + raise `AtomicWriteFailed` /
`StateValidationFailed`; il file precedente resta intatto fino al replace.

## rollback

- Non esiste overwrite-in-place: l'attivazione è sempre `os.replace` di un
  temp **già validato**. Se la validazione fallisce, il temp viene rimosso e
  lo stato precedente non viene mai toccato (§15).
- Crash in ogni punto (§20): il temp orfano è un file separato mai attivato;
  `state.json` conserva sempre il precedente valido oppure il nuovo valido.
- `_run_save` mantiene il dirty counter in caso di eccezione → retry al ciclo
  successivo (niente perdita silenziosa).
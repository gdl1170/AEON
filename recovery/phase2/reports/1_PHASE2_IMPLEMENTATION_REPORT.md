# PHASE 2 IMPLEMENTATION REPORT — AEON

Persistence safety, fail-closed recovery & write-path protection.

Data: 2026-08-13. Freeze mantenuto durante l'implementazione (uvicorn PID 89972
SIGSTOP, `state.json` mai sovrascritto dai test di unità — i test che importano
`main` scrivono su `state.json` come comportamento preesistente di
`api/routes.py:150`, ora con atomic-write + validazione).

---

## 1. Obiettivo primario (G) — raggiunto

```text
RECOVERY FAILURE  !=  VALID EMPTY STATE
```

Implementato come invariante verificato da codice e test:
- `core/persistence_safety.py` — nuovo modulo (solo stdlib, nessuna dipendenza).
- `recovery_transaction()`: FAIL CLOSED. Se lo stato è corrotto e **non esiste
  nessun backup valido** → solleva `NoValidBackup` (sottoclasse di
  `RecoveryRequired`) → il boot **HALT**, non avvia uno stato vuoto.
- `MISSING_STATE` (file inesistente) rimane l'unico caso legittimo di fresh
  start → log distinto `EMPTY_STATE`.
- `state_manager.restore()`: propaga `RecoveryRequired` con log esplicito
  invece del vecchio "Fresh start — no prior state found".

## 2. Modifiche

| File | Modifica |
|---|---|
| `core/persistence_safety.py` | **NUOVO** — outcomes, eccezioni, parsing con prefisso, ranking backup, atomic write con temp unici, recovery transaction, rotazione sicura, journal, artifact registry, lock cross-process |
| `core/persistence.py` | `_validate_data` → schema+semantics (non più 3 chiavi); `_find_latest_backup` → `select_recovery_candidate`; `recover_state` → `recovery_transaction` fail-closed; `_save_incremental` → `atomic_write` + journal + `_meta`; `_cleanup_old_backups` → `safe_cleanup_backups`; eccezioni di save propagate (no `pass` silenzioso) |
| `core/state_manager.py` | `restore()` propaga `RecoveryRequired` (HALT); log `EMPTY_STATE` vs `RECOVERY_REQUIRED` |
| `tests/test_phase2_persistence_safety.py` | **NUOVO** — 30 test (§20-§31) |
| `tests/test_state_restore_resilience.py` | Aggiornato dal design legacy (mai implementato: `_restore_blocking`/`degraded`/async) al contratto fail-closed |

## 3. Dettagli tecnici chiave

### 3.1 Parsing con prefisso recuperabile (§6, §8)
`parse_state_bytes()` usa `json.JSONDecoder().raw_decode()`: trova il documento
JSON completo anche se seguito da garbage. Verificato sul backup reale:
prefisso `[0, 24,750,564)` → 1352 nodi / 1306 edge / 2000 candidate / 817 / 50.

### 3.2 Schema invariante (§5)
`validate_schema()` richiede **solo** `evolutionary_memory` + `system_state`
(la **intersezione** delle ere reali: 07-10=37 chiavi, 12-08=60, corrente=61).
`cognitive_engine` NON è richiesto: il backup 12-08 che porta la conoscenza lo
**predata** e deve restare recuperabile (regressione dell'incidente).

### 3.3 Ranking backup (§6, §7)
`select_recovery_candidate()` pesa quantità di dati
(nodi+edge+candidate+memoria), NON il solo mtime. Il backup 12-08 (ricco) vince
sul 07-10 (vuoto) — root cause eliminata.

### 3.4 Atomic write (§10, §12, §14, §15)
`atomic_write()`: `mkstemp` unico (mai `state.json.tmp` condiviso) → write →
flush → fsync → **reopen + reparse + validate** → `os.replace`. Fallimento →
temp rimosso, stato precedente intatto. `state_lock()` = `fcntl.flock` su
`<state>.lock` per la protezione cross-process (§11).

### 3.5 Recovery transaction (§9)
`recovery_transaction()`: detect → validate → **preserve original** (rename
byte-for-byte + registrazione artifact) → identifica candidato → validate →
stage (prefisso se corrotto) → verify → `os.replace` atomico → journal. Se
nessun candidato → `NoValidBackup` (HALT).

### 3.6 Rotazione sicura (§3, §19)
`safe_cleanup_backups()`: mai elimina (a) artifact registrati nel manifest
`state.json.recovery_artifacts.json` (i 3 backup PHASE 1 registrati), (b) il
solo backup valido, (c) backup necessari se lo stato corrente non è valido.
Rinominati i `_list_backups()` per escludere i `.lock`.

### 3.7 Versioning + hash + journal (§16, §17, §18)
- Ogni full save aggiunge `_meta: {schema_version, state_version, written_at}`.
- `atomic_write` ritorna lo sha256 del payload scritto.
- `record_write()` appende a `state.json.manifest.json` (writer, versione,
  hash, validated, activated) — risponde a tutte le domande di §34.

## 4. Concorrenza (§11, §31)

- Verificato sperimentalmente con N=4 e N=8 processi concorrenti ×5 write
  ciascuno → nessuna corruzione/interleaving (test `TestConcurrentWriters`).
- Lock: `threading` process-locale (esistente `_save_lock` in state_manager)
  + `fcntl.flock` cross-process in `state_lock()`.
- Causa della corruzione (PHASE 1: scrittura concorrente su `state.json.tmp`
  condiviso) eliminata: temp file unici per scrittura.

## 5. File modificati / creati (worktree non committato)

```
backend/core/persistence_safety.py                 (NUOVO)
backend/core/persistence.py                        (modificato)
backend/core/state_manager.py                      (modificato)
backend/tests/test_phase2_persistence_safety.py    (NUOVO)
backend/tests/test_state_restore_resilience.py     (aggiornato)
recovery/phase2/reports/*                          (NUOVO, report)
recovery/phase2/preserved/head_language_concept_extractors.py (NUOVO, §28)
```

## 6. Non fatto (volutamente, §27)

Nessuna modifica a: KAE, CandidateKnowledgeStore, ValidationPipeline,
KnowledgeGraph, CognitiveObject, Information, KnowledgeState, aeon_core,
memoria, estrattori (design). Il write-guard `enhanced_knowledge_graph.py:204`
è intatto (§26).
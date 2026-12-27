# RESTORE REPORT — BASELINE RESTORATION GATE (PRE-MILESTONE 2)

**Gate:** AEON — PRE-MILESTONE 2 · BASELINE RESTORATION GATE
**Data esecuzione:** 2026-08-15 · 16:51 → 16:57 local
**Repository:** /Users/g_dl/AEON (branch `main`)
**Milestone 2:** NON avviata.

---

## A. Live State Snapshot

Snapshot completo creato in `recovery/development/pre_m2/live_snapshot/`:

| Artefatto | SHA-256 (primi 16) | Byte |
|---|---|---|
| `state.live.json` | `1dba7f7072ead504` | 10.570.727 |
| `state.live.manifest` | `11de6092fdaa89e7` | 29.912 |
| `state.live.manifest.json` | `717fe97db3ce81c4` | 55.491 |
| `state.live.recovery_artifacts.json` | `21bf2da8bad5693e` | 955 |

Metadata live catturati:

```json
{ "schema_version": 2, "state_version": 139 }
```

- KG 258 nodi / 124 edge · 122 candidati · 340 memoria consolidata.
- Documentazione: `recovery/development/pre_m2/live_snapshot/LIVE_SNAPSHOT.md`.
- Il live `state.json.manifest` coincideva già con la baseline
  (`11de6092fdaa89e7`); il journal attivo era `state.json.manifest.json`
  (200+ write, fino a v139).

> Nota di stabilità: la `state_version` è avanzata durante la verifica
> (58 → 139) perché il server era in esecuzione. Lo snapshot è consistente
> al momento della copia atomica.

## B. Server Shutdown

| Processo | PID | Esito |
|---|---|---|
| uvicorn `main:app :8000` | 91648 | SIGTERM → shutdown controllato completato dopo stop frontend |
| npm `next dev :3000` | 91666 | SIGTERM → terminato |
| node `next dev :3000` | 91686 | terminato |

**Sequenza**: il backend riceveva SIGTERM ma non completava il graceful
shutdown finché il frontend manteneva 6 connessioni SSE long-lived
(`localhost:8000`). Dopo lo stop del frontend (SIGTERM), uvicorn ha
completato il ciclo `lifespan` → `gs.persist()` → `Application shutdown
complete`. Nessun `SIGKILL` necessario.

**Verifiche post-stop**:
- PID 91648/91666/91686 terminati;
- porta 8000 e 3000 libere (`lsof` → nessun LISTEN);
- nessun processo residuo (`pgrep uvicorn|next` → vuoto);
- nessun writer residuo su `state.json`.

## C. Baseline Source

Restore eseguito **esclusivamente** da `recovery/phase4/baseline/`:

```text
state.json.baseline_live
state.json.manifest.baseline_live
```

Nessuno snapshot arbitrario, nessun backup più recente utilizzato.

## D. Baseline Hash (state.json)

```text
backend/state.json  sha256 = 28a4dc2eadffd6f09b86a7a1a7cc3b5cf011a45ff297214a52514658d9b8f68e
```

**MATCH con baseline certificata** (`28a4dc2eadffd6f0…`). ✓

## E. Manifest Hash

```text
backend/state.json.manifest  sha256 = 11de6092fdaa89e71a6b367ca8a8fac144ad35999c2255340ea08e346625e206
```

**MATCH con baseline certificata** (`11de6092fdaa89e7…`). ✓

Verificati senza modificare il manifest: 108 write, ultima write writer
`aeon-persist`, `validated=True`, `activated=True`, `schema_version=2`,
`state_version=10`, content_hash coerente.

## F. Schema Version

```text
schema_version = 2
```

Fonte: `backend/core/persistence.py:82` (`_STATE_SCHEMA_VERSION = 2`) e
`_meta.schema_version` nel file restaurato. **NON è 10.** Il valore `v10`
documentato in precedenza era la **`state_version`** della baseline, non lo
schema. Semantica autorevole da ora:

```text
schema_version = 2
state_version  = monotona (persistente, journal-sidecar)
```

La Constitution (`docs/AEON_ARCHITECTURE_CONSTITUTION.md` §0.2) registra
la correzione e classifica "schema v10" come **DOCUMENTATION ERROR** per
ogni uso come versione di schema.

## G. State Version

Valore letto dal file baseline restaurato (non assunto):

```json
{ "schema_version": 2, "state_version": 10, "written_at": 1786701021.02848 }
```

`state_version = 10` — corrisponde a `baseline_counts.json` e alla
`state.json.baseline_live`. ✓

## H. Knowledge Counts

| Metrica | Baseline restaurata | Atteso (baseline_counts.json) | Esito |
|---|---|---|---|
| KG nodes | 13 | 13 | ✓ |
| KG edges | 10 | 10 | ✓ |
| Candidates | 44 | 44 | ✓ |
| Episodic events | 6 | (non nel conteggio baseline) | ✓ |

Nessuna modifica effettuata per far coincidere i conteggi. ✓

## I. Memory Counts

| Metrica | Baseline restaurata | Atteso | Esito |
|---|---|---|---|
| Memoria consolidata | 0 | 0 | ✓ |
| Memoria ephemeral | 0 | 0 | ✓ |
| Episodic memory | 6 | — | ✓ |

## J. Lineage

```text
lineage_id          = fea3648e-a56…
birth_type          = domain_expert
active_snapshot_id  = 4366ddf1-8c2…
root_snapshot_id    = 4366ddf1-8c2…
total_snapshots     = 1
```

Coerente con baseline. ✓

## K. Evolution

- `evolution_history.transitions`: chiave assente nel file baseline v10
  (funzionalità introdotta nelle fasi successive — stato baseline corretto).
- `cognitive_evolution_observatory.traces` presente e coerente con baseline.
- `_meta.state_version = 10` monotono persistente (seed dal file).

## L. Protected Files

Verificati via `state.json.recovery_artifacts.json` (3 artifact registrati):

| Backup | Hash sha256 (primi 12) | Esito |
|---|---|---|
| `state.json.bak.1786541308` | `4e28b41a65e0` | unchanged ✓ |
| `state.json.bak.1783707990` | `062ec4625bbe` | unchanged ✓ |
| `state.json.bak.1783715491` | `0d75b4e90e1c` | unchanged ✓ |

```text
protected_files_modified = []
```

✓

## M. Recovery Verification

Fail-closed verificato end-to-end (test isolato su file temporanei,
baseline reale come stato valido):

| Caso | Condizione | Esito |
|---|---|---|
| 1 | stato valido | `VALID` (nessun recovery) ✓ |
| 2 | corrotto + backup valido | `RECOVERED` ✓ |
| 3 | corrotto + nessun backup valido | `NoValidBackup` (mai empty state) ✓ |

Suite certificata rieseguita: `test_phase2_persistence_safety.py` +
`test_state_restore_resilience.py` + `test_validation_pipeline_recovery.py`
→ **41 passed, 0 failed**. ✓

## N. Final Verdict

| Requisito | Esito |
|---|---|
| live snapshot creato | ✓ |
| server STOPPED (porte 8000/3000 libere) | ✓ |
| baseline restaurata da `recovery/phase4/baseline/` | ✓ |
| state hash corretto (`28a4dc2eadffd6f0`) | ✓ |
| manifest hash corretto (`11de6092fdaa89e7`) | ✓ |
| schema_version = 2 | ✓ |
| state_version verificata dal file reale (= 10) | ✓ |
| protected files intatti (`[]`) | ✓ |
| knowledge integrity PASS | ✓ |
| memory integrity PASS | ✓ |
| persistence integrity PASS (41 test) | ✓ |
| recovery fail-closed PASS | ✓ |
| nessun processo runtime residuo | ✓ |
| nessuna modifica funzionale introdotta | ✓ |

# VERDICT: PASS

```text
SERVER       = STOPPED
BASELINE     = RESTORED (schema_version=2, state_version=10,
              state 28a4dc2eadffd6f0, manifest 11de6092fdaa89e7)
MILESTONE 2  = NOT STARTED
```

Il sistema è pronto esclusivamente per la **MILESTONE 2 — COGNITIVE
SEMANTICS**, che deve partire da questa baseline e non dallo stato `v139`.

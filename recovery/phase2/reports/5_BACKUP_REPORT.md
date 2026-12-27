# BACKUP REPORT — AEON PHASE 2

Protezione degli artifact di recovery, rotazione e recovery artifacts (§3, §19).

## Backup protetti (PHASE 1 — mai rotati)

Registrati in `backend/state.json.recovery_artifacts.json` (per **hash del
contenuto**, così sopravvivono anche a rinomine).

| File (backend/) | Hash (sha256, prefisso) | Kind | Note |
|---|---|---|---|
| `state.json.bak.1786541308` | `4e28b41a…` | PHASE1_RECOVERY_ARTIFACT | backup 12-08 corrotto che contiene la conoscenza |
| `state.json.bak.1783707990` | `062ec462…` | PHASE1_RECOVERY_ARTIFACT | backup 07-10 (26 MB, consolidated=1000) |
| `state.json.bak.1783715491` | `0d75b4e9…` | PHASE1_RECOVERY_ARTIFACT | backup 07-10 vuoto (causa del reset silenzioso) |

### Copie canoniche fuori dal rotator (§3)

- `/Users/g_dl/AEON/recovery/phase1/original/state.json.bak.1786541308`
- `/Users/g_dl/AEON/recovery/phase1/recovered/state_prefix_raw.json`
- `/Users/g_dl/AEON/recovery/phase1/recovered/state_recovered.json`
- Manifest hash: `/Users/g_dl/AEON/recovery/phase1/hashes/original_manifest.sha256`

Queste copie non sono soggette a `_cleanup_old_backups` (path diverso).

## Come il sistema distingue RECOVERY ARTIFACT da ROTATABLE BACKUP

- Un file è un **recovery artifact** se il suo sha256 è nel manifest
  `state.json.recovery_artifacts.json`. La rotazione lo **salta sempre**.
- Un **rotatable backup** è qualsiasi `.bak*` NON registrato; rotato fino a
  `_MAX_BACKUPS` (5), purché resti almeno un backup valido o lo stato corrente
  sia valido.

## Rotazione (§19) — `safe_cleanup_backups()`

Regole implementate e testate:
1. **mai** eliminare artifact protetti (hash registrato) — `test_never_rotates_protected_artifact`;
2. **mai** eliminare l'ultimo backup valido quando lo stato corrente non è valido — `test_never_removes_only_valid_backup`;
3. rispetta `max_backups` — `test_rotation_respects_max`;
4. non opera durante una transazione di save (acquisisce `state_lock`);
5. i file `.lock` non sono mai considerati backup.

## Verifica rotazione reale

Durante l'esecuzione dei test (che scrivono su `state.json`), il journal mostra
4 save e la rotazione è stata invocata, ma i 3 backup PHASE 1 sono rimasti
intatti (timestamp 12 ago, hash invariati).

## Provenienza mantenuta

- `CORRUPTED_ORIGINAL`: ogni file corrotto preservato dal recovery viene
  registrato con `source=state.json`, timestamp e hash → la provenienza della
  rinomina non viene persa.
- `RECOVERY_SOURCE`: il backup da cui è stato fatto il recovery viene registrato
  nel manifest.
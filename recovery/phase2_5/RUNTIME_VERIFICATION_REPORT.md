# PHASE 2.5 — RUNTIME VERIFICATION REPORT

AEON — Runtime Verification Gate post-PHASE 2.
Data: 2026-08-14 07:05–07:10 CEST.

Domanda del gate:

> Dopo PHASE 2, il processo AEON reale può ripartire, caricare il proprio stato
> e arrestarsi nuovamente senza perdere o alterare silenziosamente la conoscenza?

---

## A. Process Baseline

| Attributo | Valore |
|---|---|
| PID | 89972 (originale, congelato) |
| PPID | 89965 (`/bin/bash ./run.sh`) → 65652 (zsh) |
| STAT | `T+` (SIGSTOP) → ripreso con SIGCONT |
| Started | gio 13 ago 10:49:11 2026 |
| Elapsed al freeze | 20:15:41 |
| CPU time | 1:00.57 total |
| RSS | 8928 KB (0.0%) — quasi tutto swapped durante il freeze |
| VSZ | 437333408 KB |
| Command | `.venv/bin/python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1` |
| Interpreter | Homebrew Python 3.14.6 (`.venv/bin/python3` → python3.14) |
| CWD | `/Users/g_dl/AEON/backend` |
| TTY | stdout/stderr → /dev/ttys000 ; stdin → /dev/null |
| Children | 89992 (multiprocessing.resource_tracker) |
| Threads | 21 |
| Listeners | IPv4 `*:8000` (irdmi) LISTEN; conn localhost CLOSED |
| Open files | 232 fds; **nessun state.json/backup/manifest aperto** al freeze |
| Env rilevante | `PWD=/Users/g_dl/aeon/backend` (variante case); `LANG=it_IT.UTF-8` |

**Nota critica**: il processo congelato aveva in memoria il codice **pre-PHASE-2**
(avviato 13-08 10:49; le modifiche PHASE 2 sono solo su disco). La verifica
completa della PHASE 2 richiede il riavvio con il nuovo codice (§19/§20).

## B. Pre-Resume State

| File | size | mtime | sha256 (prefisso) |
|---|---|---|---|
| state.json | 383362 | 14-08 02:02 | `904df9d7…` — **VALID_EMPTY** (scritto dai test PHASE 2), `_meta.sv=2` |
| state.json.manifest.json | 1403 | 14-08 02:02 | `c54f915a…` — 5 write journal |
| state.json.recovery_artifacts.json | 955 | 13-08 13:08 | `21bf2da8…` — 3 hash protetti |
| state.json.bak.1783707990 | 26068997 | 12-08 09:24 | `062ec462…` |
| state.json.bak.1783715491 | 1448543 | 12-08 09:24 | `0d75b4e9…` |
| state.json.bak.1786541308 | 25185134 | 12-08 15:28 | `4e28b41a…` |
| state.json.lock | 0 | 13-08 13:08 | (lock PHASE 2, released, non trattenuto) |

Conteggi cognitivi pre-resume:
- state.json (disco): KG 0/0, candidate 0, consolidated/ephemeral 0 (VALID_EMPTY)
- backup 12-08 (detentore conoscenza, `inspect_state` VALID): **1352 / 1306 / 2000 / 817 / 50**

## C. Resume Events (timeline)

| Time | Event |
|---|---|
| 07:04:52 | Baseline completa + watcher avviato |
| 07:05:00 | `kill -CONT 89972` |
| 07:05:01 | stato `R+`, CPU 23.8% (resume event loops) |
| 07:05:04 | **UNEXPECTED WRITE (legacy)**: state.json 383362→1169496 B, hash `904df9d7`→`918aff75` |
| 07:05–07:06 | periodic_save_loop (main.py:72) salva ogni ~3s; hash cambia ripetutamente |
| 07:06:46 | `kill -TERM 89972` → uscita pulita (graceful shutdown legacy) |
| 07:07:06 | **RESTART #1 con NUOVO codice** (PID 85254) |
| 07:07:11 | startup OK, "Stato ripristinato da state.json", `_meta` rigenerato, journal aggiornato |
| 07:08:53 | `kill -TERM 85254` → shutdown pulito, journal 9 write, content_hash match |
| 07:09:07 | **RESTART #2 con NUOVO codice** (PID 86018) |
| 07:09:43 | `kill -TERM 86018` → shutdown pulito, journal 11 write, content_hash match |
| 07:10 | Orfano 89992 (resource_tracker del processo originale) pulito |

## D. Startup Writes (classificazione §7/§8)

| # | When | Caller | Func | Validation | Delta | Class |
|---|---|---|---|---|---|---|
| 1 | 07:05 (resume legacy) | periodic_save_loop → `gs.persist()` | `_save_incremental` **pre-PHASE-2** | NONE | `_meta` rimosso, size up, 0 conoscenza | **UNEXPECTED WRITE** (legacy, previsto per processo pre-PHASE-2; nessuna perdita) |
| 2 | 07:07 (startup nuovo) | routes.py:150 `_sm.persist()` | `_save_incremental` PHASE 2 → `atomic_write` | **AFTER load+validate** (`validate_raw=True`) | `_meta` rigenerato (sv=2), journal write, 0 conoscenza | **EXPECTED WRITE** |
| 3+ | 07:07–07:09 | periodic_save_loop (nuovo) | `_save_incremental` PHASE 2 | validated=True, activated=True | `_meta` sv=2, journal coerente | **EXPECTED WRITE** |

Ogni scrittura: temp unico + fsync + re-parse + validate + `os.replace` (nessun
`.tmp` residuo, nessuna scrittura parziale). Nessuna scrittura prima della
validazione.

## E. Recovery Behavior

- `recover_state()` → `recovery_transaction()`: stato VALID_EMPTY → nessuna azione (NOOP).
- Startup: "Stato ripristinato da state.json" (path NORMAL STARTUP).
- Sandbox: CORRUPTED senza backup → **`NoValidBackup` (fail-closed, HALT)**, mai `{}`.
- Sandbox: CORRUPTED + backup 12-08 → **RECOVERED**, activated=True,
  1352/1306/2000/817/50, original preservato (`.bak.1786684120058`), state VALID.
- `RECOVERY_REQUIRED` ≠ `VALID_EMPTY_STATE` (outcome distinti, codice + test).
- Nessun messaggio fuorviante "failed to load, initializing empty state" (0 occorrenze).

## F. Cognitive Integrity (pre/post)

| Metrica | Pre-resume | Post-resume | Restart #1 | Restart #2 | Class |
|---|---|---|---|---|---|
| KG nodes | 0 | 0 | 0 | 0 | UNCHANGED |
| KG edges | 0 | 0 | 0 | 0 | UNCHANGED |
| candidates | 0 | 0 | 0 | 0 | UNCHANGED |
| consolidated | 0 | 0 | 0 | 0 | UNCHANGED |
| ephemeral | 0 | 0 | 0 | 0 | UNCHANGED |
| backup 12-08 | 1352/1306/2000/817/50 | idem | idem | idem | UNCHANGED |

Nessun 0 non spiegato, nessuna perdita. La conoscenza risiede nel backup 12-08
protetto e resta intatta; lo stato vivo è VALID_EMPTY come da condizione nota
(dalla PHASE 1, il sistema non ha ancora eseguito la ripopolazione).

## G. Backup Integrity (§15)

| Backup | Pre | Post | Verdict |
|---|---|---|---|
| .bak.1783707990 | `062ec462…` | `062ec462…` | **HASH UNCHANGED** |
| .bak.1783715491 | `0d75b4e9…` | `0d75b4e9…` | **HASH UNCHANGED** |
| .bak.1786541308 | `4e28b41a…` | `4e28b41a…` | **HASH UNCHANGED** |

Rotazione `safe_cleanup_backups` NON ha eliminato artefatti protetti (3 hash
registrati in `state.json.recovery_artifacts.json` rimasti). Nessun `.tmp`
residuo in ogni fase.

## H. KG Activity (§12)

- `kg_write_guard_violations`: `[]` (0) in restart #1 e #2.
- `weight_sharing_violations`: `[]` (0).
- Nessuna scrittura KG durante startup/resume/shutdown (solo load + persist non-KG).
- **Nessuna KG write inattesa.**

## I. Memory Activity (§11)

- Nessuna promozione memory→knowledge osservata.
- `verified=True` non è mai stato impostato automaticamente.
- KAE `is_write_authorized()`: False fuori contesto, True dentro `authorized_write()`
  (gate funzionante). **Nessuna memory→knowledge.**

## J. Shutdown Test (§19)

- Restart #1 (PID 85254): SIGTERM → "Shutting down" → "Application shutdown
  complete" → "Finished server process". `gs.persist()` di shutdown: journal 9 write,
  **content_hash match**, validated=True, activated=True. State valido dopo.
- Restart #2 (PID 86018): idem, journal 11 write, content_hash match.
- Nessuna corruzione, nessuna scrittura parziale. Warning cosmetico loky
  semaphore leak (joblib/multiprocessing, non persistence).

## K. Restart Test (§20)

- Restart #1 e #2 con NUOVO codice: startup OK, "Stato ripristinato da
  state.json", `_meta.schema_version=2` rigenerato, journal aggiornato e
  **coerente** (content_hash == sha256(state.json), state_version/schema_version
  match tra journal e `_meta`).
- Conteggi cognitivi identici tra restart (0/0/0/0/0). Stesso stato verificato.
- **state→startup→load→validate→same cognitive state**: rispettato.

## L. Final Verdict

```text
PASS WITH WARNINGS
```

### Motivazioni del PASS

1. Persistence: stato integro, atomic, journal coerente (content_hash match sempre).
2. Recovery: `RECOVERY FAILURE != VALID EMPTY STATE` (fail-closed `NoValidBackup`).
3. Startup: stato riconosciuto e caricato senza reset, `_meta.sv=2` rigenerato.
4. Backup: 3 artifact protetti, HASH UNCHANGED in tutte le fasi.
5. Atomicity: nessuna scrittura parziale, nessun `.tmp` residuo.
6. Manifest: coerente con lo stato in ogni write.
7. Knowledge: conoscenza 12-08 intatta (1352/1306/2000/817/50).
8. Memory: nessuna promozione automatica.
9. KG: zero write inattese, write-guard attivo.
10. KAE: gateway invariato, `authorized_write` unico gate.
11. Shutdown: pulito, non corrompe lo stato.
12. Restart: stesso stato verificato (0/0/0/0/0) a ogni boot.

### Warning classificate (non bloccanti)

1. **Legacy save del processo congelato** (W1): al SIGCONT, il processo
   pre-PHASE-2 ha scritto state.json senza `_meta`/journal (legacy path a temp
   condiviso). Nessuna perdita (stato già vuoto) e i backup protetti non sono
   stati toccati. È il gap che PHASE 2 elimina; il processo congelato è stato
   correttamente sostituito dal nuovo codice. **Classificazione: previsto e
   documentato; non è una regressione PHASE 2.**
2. **Orfano resource_tracker** (W2): il child 89992 del processo originale è
   sopravvissuto al parent; rimosso. Cosmetico.
3. **`state_version` in `_meta` resetta a 1 per processo** (W3): contatore
   monotono per-processo, non persistito; il journal lo registra comunque
   correttamente e la coerenza journal↔state è garantita da content_hash.
   Documentato, non un difetto di integrità.
4. **Warning loky semaphore** (W4): leak di semafori loky allo shutdown del
   nuovo server; joblib/multiprocessing, non correlato a persistence.
5. **Watcher script** (W5): il watch_state.sh si è concluso subito per un bug
   `local` in subshell; sostituito da monitoraggio manuale esaustivo.

### Risposta alla domanda del gate

> **SÌ.** Il processo AEON reale riparte, carica il proprio stato (riconoscendolo,
> senza reset, rigenerando `_meta.sv=2` e journaling), e si arresta nuovamente
> (shutdown pulito, journal coerente, backup intatti) senza perdere o alterare
> silenziosamente la conoscenza — con la sostituzione necessaria del processo
> pre-PHASE-2 (il cui comportamento legacy di save è stato osservato e
> documentato) con il nuovo codice PHASE 2.

---

## Stato finale del sistema

- Server: fermo (nessun processo uvicorn attivo). Porta 8000 libera.
- state.json: valido, `_meta.sv=2`, 0 conoscenza (baseline VALID_EMPTY).
- Manifest: 11 write coerenti.
- Backup: 3 intatti, 3 hash protetti.
- Orfani: puliti.
- Per avviare il sistema in produzione: `./run.sh` (o uvicorn diretto) — ora
  carica il NUOVO codice con la persistence safety attiva.

## Artefatti

- `recovery/phase2_5/baseline_snapshot.txt` — baseline completa pre-resume
- `recovery/phase2_5/resume_events.md` — timeline + classificazione scritture
- `recovery/phase2_5/restart.log`, `restart2.log` — log di startup/shutdown nuovo codice
- `recovery/phase2_5/resume_watch.log` — log watcher (buggato, superseded)
# DATA-INTEGRITY RISK REPORT — AEON Phase 1

Identificazione di tutti i meccanismi che possono produrre **corruption**, **silent reset**,
**partial write**, **data loss**, **state divergence** nel sistema AEON.

---

## R1. Corruzione

| ID | Rischio | Meccanismo | Evidenza | Gravità |
|---|---|---|---|---|
| R1.1 | **Scrittura concorrente su `state.json.tmp`** | Path `.tmp` fisso (`persistence.py:903`) + lock solo process-locale (`state_manager.py:102`). Due processi/thread scrivono lo stesso file temporaneo → contenuto misto promosso da `os.replace`. | Garbage del 12 agosto = seconda serializzazione troncata. File `.tmp` orfani in `state_assets/` (08-12, 08-13). | **CRITICAL** |
| R1.2 | **Write non atomica** su altri artefatti | `data/acos_state.json` (`acos.py:240`), `data/dcf_state.json` (`dcf:495`) usano `open(...,"w")` diretto (truncate+write). Crash a metà → file corrotto. | Codice. | HIGH |
| R1.3 | **Salvataggi interrotti** (asset) | `_asset_write` lascia `.tmp` orfani se interrotto tra mkstemp e replace. | 3 `.tmp` orfani presenti. | MEDIUM |

## R2. Silent reset / recovery distruttivo

| ID | Rischio | Meccanismo | Evidenza | Gravità |
|---|---|---|---|---|
| R2.1 | **Recovery che scarta il backup migliore** | `_find_latest_backup()` usa `json.loads(f.read())` sull'intero file → un backup con prefisso valido + garbage è considerato irrecuperabile e **skippato**, favorendo backup più vecchi (schema diverso, senza KG). | Backup 12 ago (1352 nodi) skippato; selezionato backup 07-10 vuoto. | **CRITICAL** |
| R2.2 | **Validazione minima dei backup** | `_validate_data()` (persistence.py:1253) richiede solo `cognitive_engine`, `evolutionary_memory`, `system_state`: backup con schema vecchio (senza KG/candidate) passano come "validi". | Backup 07-10 (37 chiavi, no KG) accettati. | **CRITICAL** |
| R2.3 | **Load fallito = stato vuoto** | `load_state()` ritorna `False` su fallimento → `restore()` logga "Fresh start — no prior state found" (state_manager.py:1037) → sistema riparte vuoto **senza distinzione** tra `MISSING`/`CORRUPTED`/`RECOVERY REQUIRED`. | Codice. | **CRITICAL** |
| R2.4 | **Reset esplicito non auditato** | `/reset?confirm=true` (state.py:521) re-inizializza tutto in memoria; `_sm.reset()` salva poi stato vuoto. Nessun backup pre-reset né conferma oltre al query param. | Codice; log solo "System reset completed cleanly". | HIGH |
| R2.5 | **Backup "corretti" sovrascritti** | `_cleanup_old_backups()` (persistence.py:464) elimina i backup oltre i 5 più recenti: i 2 backup validi più vecchi sono destinati a essere cancellati al prossimo full save (verranno scalzati dal nuovo `.bak` che il recovery crea). | Codice (glob `.bak*`, cap 5). | MEDIUM |

## R3. Partial write

| ID | Rischio | Meccanismo | Evidenza | Gravità |
|---|---|---|---|---|
| R3.1 | **Interleaving di due full-json** | Se due `_save_incremental` collidono sul `.tmp` fisso, `os.replace` promuove un file contenente i byte di entrambi (valid doc + garbage). | Garbage = documento valido + seconda serializzazione troncata. | **CRITICAL** (duplica R1.1) |
| R3.2 | **Shutdown durante save** | `gs.persist()` a shutdown (main.py:99) + `periodic_save_loop` (3s): race al momento dello stop. | Codice. | MEDIUM |

## R4. Data loss strutturale

| ID | Rischio | Meccanismo | Evidenza | Gravità |
|---|---|---|---|---|
| R4.1 | **9 moduli mai serializzati** | Registry senza estrattori (3 cognitivi + 6 language/concept rimossi nel worktree). | Persistence gap report (#5). | **CRITICAL** |
| R4.2 | **Eviction distruttiva** | Candidate cap 2000 (evicted), memoria consolidate cap, edge cap. | Conteggi = esattamente 2000 candidate (cap), 50 ephemeral. | MEDIUM |
| R4.3 | **Backup corrotto mantenuto all'infinito** | Il `.bak.1786541308` resta in posizione fino a `_cleanup_old_backups`, ma il recovery non lo usa → 25MB di dati (1352 nodi) inutilizzati e a rischio cancellazione dal rotator. | Codice + file presente. | HIGH |

## R5. State divergence

| ID | Rischio | Meccanismo | Evidenza | Gravità |
|---|---|---|---|---|
| R5.1 | **Memoria→knowledge non persistita coerentemente** | Bypass memoria→conoscenza (evolutionary_memory verified, auto-train, user teach) attivi se gate OFF; ma 9 moduli non salvati → dopo riavvio lo stato in memoria non combacia con il persistito. | Fase 5.2-5.16 feature flags; persistence gap. | HIGH |
| R5.2 | **Metriche derivate non coerenti** | `sync_language_evolution_state()` deriva da moduli non serializzati → metriche errate dopo restore. | Codice state_manager.py:1058. | MEDIUM |
| R5.3 | **Due schemi di stato (37 vs 61 chiavi)** | Backup legacy (era 07-10) convivono con schema corrente: il recovery può ripristinare uno schema vecchio con perdita delle chiavi nuove (KG/candidate). | 37-chiavi vs 61-chiavi verificato. | HIGH |

---

## Meccanismi che devono generare errore esplicito (§12) — stato attuale

Requisito: "Un file di stato non deve poter diventare `partial write + garbage append + silent
recovery to empty state` senza generare un errore esplicito."

**Stato attuale (FACT):**
- ✗ Nessun lock cross-process su `state.json.tmp`.
- ✗ Nessun numero di versione / optimistic concurrency / LWW tracking.
- ✗ `recover_state()` non distingue `CORRUPTED` da `VALID EMPTY`: rinomina e ripristina in
  silenzio.
- ✗ `load_state()` tratta `corrupt → fresh start` senza errore visibile.
- ✓ L'atomic write esiste (`tmp` + `fsync` + `os.replace`) per il singolo writer.
- ✓ `_save_lock` previene la corsa *intra-processo* (ma non cross-process).

## FINE DATA-INTEGRITY RISK REPORT
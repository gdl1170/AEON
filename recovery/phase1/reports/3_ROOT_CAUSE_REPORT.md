# ROOT-CAUSE REPORT — AEON Phase 1

Le conclusioni sono classificate come richiesto da §9: **FACT**, **INFERENCE**, **HYPOTHESIS**,
**CONFIRMED ROOT CAUSE**, **UNKNOWN**.

---

## 1. RESET di `state.json` (conoscenza → 0/0/0)

### CONFIRMED ROOT CAUSE

Il reset NON è stato causato da una cancellazione esplicita di `state.json`. È stato causato
dal **meccanismo di auto-recovery** che ha scartato il backup corretto:

1. **FACT** — Il 12-08 15:28:22 `state.json` era corrotto (documento valido + garbage appeso).
2. **FACT** — `load_state()` (persistence.py:1412) chiama `recover_state()` ad ogni caricamento.
3. **FACT** — `recover_state()` (persistence.py:1300) su `json.JSONDecodeError`:
   - `os.rename(state.json, state.json.bak.<now>)` (riga 1311-1313) → crea `.bak.1786541308`
     (timestamp filename 1786541308 = 15:28:28, coerente);
   - chiama `_find_latest_backup()`.
4. **FACT** — `_find_latest_backup()` (persistence.py:1286) itera i `.bak.*` per **mtime
   decrescente** e usa `json.loads(f.read())` (riga 1291-1292) sull'**intero** file:
   - `.bak.1786541308` (il più recente, contiene 1352 nodi!) **fallisce** → SKIP;
   - `.bak.1783715491` (era 07-10, vuoto, senza KG) **passa** `_validate_data` → selezionato.
5. **FACT** — `recover_state()` copia il backup vuoto su `state.json` (riga 1322) → il sistema
   riparte senza conoscenza.

**CONFIRMED ROOT CAUSE** (reset): il modulo di recovery interpreta un file **parzialmente
recuperabile** come irrecuperabile e sceglie automaticamente il backup più vecchio (schema
07-10, senza KG) al posto di quello più recente che conteneva tutta la conoscenza. Nessun
errore esplicito viene generato: la perdita è **silenziosa**.

---

## 2. Corruzione del 12 agosto (documento valido + garbage appeso)

### VALID JSON RANGE
Byte `[0, 24,750,564)` — prefisso JSON valido, termina con `}` pulito.

### INVALID RANGE
Byte `[24,750,564, 25,185,134)` — 434,570 byte, 100% stampabile:
testo news grezzo + frammenti memoria/candidate + seconda serializzazione troncata.

### ROOT CAUSE CANDIDATES (dalla classificazione richiesta in §5)

| # | Candidato | Analisi | Classificazione |
|---|---|---|---|
| C1 | **Scrittura concorrente su `state.json.tmp` (path fisso)** | `_save_incremental` (persistence.py:903) usa `tmp = SAVE_PATH + ".tmp"` — path **fisso**, non univoco. Il lock `_save_lock` (state_manager.py:102) è **process-locale** (variabile module-global), NON cross-process. Due processi (es. uvicorn riavviato durante save, o due istanze) scrivono lo stesso `.tmp`: una tronca l'altra. Il garbage (seconda serializzazione dell'intero stato, troncata a metà) è la firma esatta di due scritture sovrapposte sullo stesso file temporaneo, con `os.replace` (riga 908) che promuove il risultato misto. | **HYPOTHESIS (forte)** |
| C2 | Append accidentale dopo un save completo | Un writer che apre `state.json` in append scrive testo + frammenti dopo la `}` finale. Nessun codice trovato che apra `SAVE_PATH` in modalità append ("a"/"ab") | **INFERENCE (debole)** |
| C3 | Serializzazione parziale + crash durante il salvataggio | `full_json` viene scritto una sola volta con `f.write(full_json)` + `fsync` (righe 904-907): un crash durante `write` produrrebbe un **troncamento**, non un documento valido + garbage appeso. Il pattern osservato (documento completo + append) NON è compatibile con un troncamento in `_save_incremental`. | **Escluso per `_save_incremental`** |
| C4 | Test che scrivono sullo storage reale | I test esistenti usano monkeypatch su `SAVE_PATH`. Nessun test trovato che scriva `state.json` reale. Il pattern (due serializzazioni, una troncata) non corrisponde a un test unitario. | **INFERENCE (debole)** |
| C5 | Lock mancante / atomic write assente in un secondo writer | Un secondo writer che scrive direttamente `state.json` (senza tmp+replace) mentre un save è in corso. Il garbage contiene chiavi di moduli diversi (episodic, cmc, cognitive_cycle, mcrl…) in **ordine non canonico**, coerente con una serializzazione interleaved. | **HYPOTHESIS (sostenuta dalla firma del garbage)** |

### CONFIRMED ROOT CAUSE (corruzione)

Non ancora dichiarabile **CONFIRMED** con certezza assoluta. La firma forense
(documento completo + seconda serializzazione troncata + path `.tmp` fisso + lock solo
process-locale) è compatibile con **scrittura concorrente sullo stesso `state.json.tmp`**
(C1). Elementi a supporto:

- **FACT**: `_save_lock` è una variabile module-global in `state_manager.py:102`
  (scope per-processo, non per-filesystem).
- **FACT**: `tmp = SAVE_PATH + ".tmp"` è un path **fisso** (persistence.py:903) — due
  processi/thread che salvano in parallelo collidono sullo stesso file.
- **FACT**: il garbage contiene una seconda serializzazione dell'intero stato troncata a
  metà (stesso tail `…total_submitted":0}}` del documento valido).
- **FACT**: esistono file `.tmp` **orfani** in `state_assets/`
  (`.vocab_*.tmp` da 08-12 21:01 e 08-13 09:54) → salvataggi interrotti/concorrenti
  già verificatisi altrove nello stesso pattern (asset write).

**Classificazione**: **CONFIRMED ROOT CAUSE (reset)** = recovery che scarta il backup
migliore e ripristina il più vecchio. **Corruzione** = meccanismo di scrittura concorrente su
`state.json.tmp` (C1) — HYPOTHESIS sostenuta da evidenze forti, da validare in PHASE 2 con
replica del race.

---

## 3. Ulteriori cause che HANNO contribuito alla perdita

| # | Causa | Classificazione |
|---|---|---|
| U1 | `_validate_data()` (persistence.py:1253) valida solo 3 chiavi (`cognitive_engine`, `evolutionary_memory`, `system_state`): un backup **senza KG** (schema 07-10) passa come "valido" e viene preferito al backup corretto (che ha KG ma non parse intero). | **FACT** |
| U2 | `_find_latest_backup()` usa `json.loads(f.read())` sull'intero file: un file con prefisso valido + garbage (recuperabile) è trattato come irrecuperabile. Nessun parsing del prefisso. | **FACT** |
| U3 | `recover_state()` non registra nessun log/evento distinto quando la conoscenza viene ripristinata da un backup vuoto: `log.info("Restoring from backup: %s")` è l'unico indizio e viene perso al riavvio. | **FACT** |
| U4 | Nessuna distinzione tra `VALID EMPTY STATE` / `MISSING STATE` / `CORRUPTED STATE` / `RECOVERY REQUIRED` (§13): un file corrotto viene silenziosamente sostituito senza mai sollevare un errore esplicito. | **FACT** |

---

## UNKNOWN

- Il **processo/thread esatto** che ha prodotto la scrittura concorrente del 12-08 15:28
  (non determinabile post-hoc senza log di processo: nessun log file presente).
- Se al momento della corruzione esisteva una **seconda istanza uvicorn** attiva.
  (Nota: il `ps` mostra numerosi processi python `spawn_main`/`resource_tracker` **fermi**
  (`T`) da date precedenti → in passato coesistevano più processi.)

## FINE ROOT-CAUSE REPORT
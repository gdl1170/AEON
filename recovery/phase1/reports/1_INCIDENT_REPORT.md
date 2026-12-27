# INCIDENT REPORT — AEON Phase 1

**Status:** CONFIRMED (root cause del reset identificato; cause della corruzione identificata con classificazione FACT/INFERENCE/HYPOTHESIS)

---

## Incident

Loss of acquired knowledge: `backend/state.json` passato da uno stato contenente conoscenza
consolidata (1352 nodi KG, 1306 edge, 2000 candidate, 817 item memoria consolidata) a uno stato
vuoto (0 nodi KG, 0 candidate, 0 memoria consolidata).

Non si tratta di un problema di configurazione: è un **incidente di integrità dello stato**.

---

## Timeline

| Timestamp (CEST) | Evento | Evidenza |
|---|---|---|
| 2026-07-10 10:45 | `creation_time` del sistema nei backup legacy `.bak.1783707990` / `.bak.1783715491` | campo `system_state.creation_time` |
| 2026-08-12 09:24:33 | I due backup legacy vengono riscritti (birth time 09:24:33) con contenuto dell'era 07-10: 37 chiavi top-level, **senza** `knowledge_graph`, senza `candidate_knowledge`, `consolidated` = 0 (1.4MB) o 1000 (26MB) | `stat` birth time; conteggi JSON |
| 2026-08-12 15:28:22 | `state.json` corrotto nasce (birth time): documento JSON valido (termina pulito a char 24,750,564) seguito da 434,570 byte di garbage (testo news + frammenti serializzati + seconda serializzazione troncata) | forensics file `.bak.1786541308` |
| 2026-08-12 15:28:28 | `recover_state()` (persistence.py:1300) rileva `state.json` corrotto e lo **rinomina** in `.bak.1786541308` (os.rename, riga 1311-1313) — il timestamp filename coincide con il rename | filename `.bak.1786541308` = epoch 1786541308 |
| 2026-08-12 15:28:28 | `_find_latest_backup()` (persistence.py:1286) itera in ordine di mtime decrescente: `.bak.1786541308` (il corrotto, contenente tutta la conoscenza!) **non parse** → SKIP; seleziona `.bak.1783715491` (era 07-10, vuoto) | verificato eseguendo la funzione logica sul filesystem |
| 2026-08-12 15:28:28+ | `shutil.copy2` (persistence.py:1322) copia il backup vuoto su `state.json` → **perdita silenziosa** della conoscenza | riga 1320-1323 |
| 2026-08-13 10:31 | Inizializzazione fresca del sistema (`creation_time` = 08-13 10:31:03) con stato vuoto | campo `system_state.creation_time` in `state.json` attuale |
| 2026-08-13 10:49 | Avvio uvicorn corrente (PID 89972) | `ps` |
| 2026-08-13 12:35 | Ultimo save di `state.json` (mtime/birth 12:35:52) — catturato durante il freeze | `stat` |

---

## Observed State

`state.json` attuale (verificato, FACT):
- `knowledge_graph.nodes` = 0
- `knowledge_graph.edges` = 0
- `candidate_knowledge.candidates` = 0
- `evolutionary_memory.consolidated` = 0
- `evolutionary_memory.ephemeral` = 0
- 61 chiavi top-level (stato vuoto salvato dallo schema corrente)
- `neuron_count` = 9 (bootstrap iniziale)

---

## Previous State

Backup del 12 agosto `state.json.bak.1786541308` (FACT, verificato):
- `knowledge_graph.nodes` = **1352** (id tutti unici)
- `knowledge_graph.edges` = **1306** (id tutti unici, 0 riferimenti pendenti)
- `candidate_knowledge.candidates` = **2000** (id tutti unici, 0 fingerprint mancanti)
  - 779 validated / 1171 rejected / 50 conflicting
- `evolutionary_memory.consolidated` = **817** (chiavi uniche)
- `evolutionary_memory.ephemeral` = 50
- 60 chiavi top-level (schema del 12 agosto)
- `neuron_count` = 20

Il backup contiene inoltre **434,570 byte di garbage** dopo la chiusura del documento valido
(`}` a char 24,750,564), e il recovery standard lo **rifiuta** perché `json.loads` sull'intero file fallisce.

---

## Impact

- **CRITICAL — Perdita di conoscenza consolidata**: 1352 nodi / 1306 edge / 817 memorie
  consolidate erano presenti il 12 agosto e non sono più caricati a runtime.
- **HIGH — Candidate perse**: 2000 candidate (di cui 779 validate) non più nel flusso di
  validazione.
- **HIGH — Conoscenza recuperabile ma scartata dal recovery**: il backup corrotto contiene
  l'intera conoscenza in un prefisso JSON valido, ma `_find_latest_backup()` lo salta perché
  richiede la validità dell'intero file.
- **MEDIUM — Backup legacy selezionati al posto di quello corretto**: `.bak.1783707990` e
  `.bak.1783715491` (era 07-10, schema a 37 chiavi, senza KG) hanno passato la validazione di
  `_find_latest_backup()` (che richiede solo 3 chiavi) e sono stati considerati "più validi"
  del backup contenente la conoscenza.

**Nota**: nessuna nuova perdita aggiuntiva durante la presente analisi. Lo stato corrente è
stato preservato byte-for-byte prima di ogni operazione.
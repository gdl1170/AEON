# F5 — MEMORY MATURATION & COGNITIVE MEMORY LIFECYCLE — DESIGN

Sistema: AEON · Fase: **F5** · Master prompt: **40 sezioni**

## Nome
F5 — Memory Maturation & Cognitive Memory Lifecycle.

## Scopo
Formalizzare e implementare la **maturazione dello stato mnestico** senza
conferire alla memoria alcuna autorità epistemica. F5 definisce come gli
elementi di memoria nascono, si mantengono, cambiano stato, decadono, vengono
rafforzati, collegati, recuperati e — solo attraverso la **cognitive
reactivation** — rientrano nel processo cognitivo come **candidati**, mai come
conoscenza.

**MEMORY MATURATION ≠ KNOWLEDGE CREATION.** La memoria NON scrive il KG, NON
crea `verified=True`, NON crea KnowledgeState, NON crea AEON(t+1).

## Input
- Baseline certificata: MASTER AUDIT PASS, INV-01..18, fase516/fase518 integri.
- `backend/state.json` sha256 `28a4dc2eadffd6f0` (PHASE 4 baseline).
- Codice reale (già mappato):
  - `core/cognitive_memory_controller.py` (CMC): lifecycle 4 stati
    STRONG→WEAK→LATENT→INACTIVE, `decay_step`, `reactivate`, `forget`
    (non-distruttivo), `consolidate` (promozione flag-protetta), `store`,
    `store_epistemic`, `activate`, `retrieve`, `persist`/`restore`.
  - `core/evolutionary_memory.py`: EphemeralMemory, ConsolidatedMemory
    (consolidate/advanced_consolidation con `verified` dietro router),
    IdentityMemory, HistoricalMemory, `store_experience` (nasce con
    `verified=error<0.2`), `retrieve`, dedup `_is_duplicate`.
  - `core/episodic_memory.py`: log append-only di eventi conversazionali.
  - `core/memory_promotion_router.py`, `core/memory_consolidation_router.py`,
    `core/evolutionary_memory_router.py`: router flag-protetti (OFF=legacy,
    ON=catena completa).
  - `core/cognitive_learning_controller.py`: `process_experience` (validation +
    conflict + memory), MA NON produce candidati KAE.
  - `core/knowledge_acquisition_engine.py`: `submit_candidate` (unico ingresso),
    `validate_candidate`, `guided_consolidation`, `guided_obsolete`.
  - `core/evolution_history.py`: ledger F4 (AEON(t)→AEON(t+1)).
  - `api/routes/memory.py`: ~25 API memoria (read-only + memory-mutating),
    nessuna tocca KG direttamente.

## Output
- `backend/core/memory_maturation.py` (NUOVO): contratto di maturazione.
- `backend/core/cognitive_reactivation.py` (NUOVO): percorso esplicito
  retrieval → cognitive reactivation → candidate.
- Hook nel CMC (stati REINFORCED/DORMANT/ARCHIVED + ledger maturazione).
- `backend/tests/test_f5_memory_maturation.py` (34 categorie).
- `recovery/development/F5/FINAL_REPORT.md` (A..AE).

---

## 1. Memory taxonomy (dai code reali, non inventata)

| Livello | Modulo reale | Semantica |
|---------|--------------|-----------|
| MEMORIA DINAMICA | `EvolutionaryMemory.ephemeral` (EphemeralMemory), CMC `_working_memory` (WorkingMemorySlot) | stato temporaneo/operativo: contesto, candidate, info non consolidate, working memory (TTL) |
| MEMORIA / STATO COGNITIVO | `CMC._semantic_store/_episodic_store/_concept_store` (MemoryEntry), `EvolutionaryMemory.consolidated` (ConsolidatedMemory) | rappresentazioni, concetti, relazioni, pattern, stato mnestico evolutivo (4 stati) |
| MEMORIA SECONDARIA | `EpisodicMemory` (event log), `EvolutionaryMemory.historical` (HistoricalMemory), provenance/conflicts | persistenza: documenti, eventi, audit, provenance, cronologia |

NON unificare i tre livelli: hanno semantica diversa e store separati.

## 2. Memory item lifecycle (formale, minimo)

Basato sul lifecycle reale esistente (CMC `MemoryActivationState`), F5 aggiunge
stati di **maturazione osservabile** senza rompere il decay esistente:

```
CREATED
  ↓
ACTIVE (STRONG/WEAK — esistente)
  ↓
REINFORCED      ← F5: retrieval/reactivation ripetuti (access_count, reactivation_count)
  ↓
STABLE          ← F5: item che supera soglia maturazione senza mai essere conoscenza
  ↓
DECAYING (LATENT — esistente, da decay_step)
  ↓
DORMANT         ← F5: LATENT prolungato (latent_since) → stato dormiente osservabile
  ↓
ARCHIVED        ← F5: archivio non distruttivo, provenance/lineage preservate
```

Stati **esistenti mantenuti**: STRONG/WEAK/LATENT/INACTIVE (decay_step).
Stati **F5 aggiunti** (layer osservazionale sopra, NON alterano decay esistente):
`REINFORCED`, `DORMANT`, `ARCHIVED`. `INACTIVE` non-validated può essere evicted
(comportamento esistente, non distruttivo per validated).

Ogni stato F5 ha: definizione, transizioni consentite, trigger, provenance,
timestamp, lineage (riferimento al processo che ha prodotto il cambiamento).

## 3. Maturation contract (MEMORY MATURATION ≠ KNOWLEDGE CONSOLIDATION)

`core/memory_maturation.py`:

- `MemoryMaturationState` enum: `CREATED, ACTIVE, REINFORCED, STABLE, DECAYING,
  DORMANT, ARCHIVED`.
- `MemoryMaturationRecord`: `record_id, entry_id, previous_state, new_state,
  trigger (retrieval/decay/reinforcement/reactivation/archival/creation),
  timestamp, provenance, lineage_ref, confidence_delta`.
- `MemoryMaturationLedger`: append-only, persistito (come F4 ledger), con
  `record()`, `history(entry_id)`, `count()`, `continuity()`.
- `maturation_state(entry) -> MemoryMaturationState`: funzione pura che deriva
  lo stato di maturazione dallo stato reale del MemoryEntry:
  - `REINFORCED`: activation_state in (STRONG, WEAK) e reactivation_count > 0
    e access_count > soglia;
  - `STABLE`: REINFORCED persistente (access_count alto, nessun decay recente);
  - `DECAYING`: activation_state == LATENT;
  - `DORMANT`: activation_state in (LATENT, INACTIVE) e latent_since prolungato;
  - `ARCHIVED`: entry marcata archived (nuovo flag) — mai eliminata;
  - `CREATED/ACTIVE`: default.
- **CRITICO**: la maturazione NON tocca `confidence` come validazione, NON
  imposta `verified`, NON scrive KG, NON crea KnowledgeState/AEON(t+1).

## 4. Reinforcement (retrieval frequency ≠ validation)

- `reinforce(entry)`: incrementa `access_count`, aggiorna `last_accessed`,
  `reactivation_count` — SOLO memoria.
- Retrieval frequency/recency NON diventano confidence di validazione, NON
  cambiano `status` verso VALIDATED, NON scrivono KG.
- La funzione produce un segnale (strength/importance) utile al cognitive
  processing ma mai autoritativo.

## 5. Decay (già esistente, mantenuto + osservabile)

- `decay_step` esistente (STRONG→WEAK→LATENT→INACTIVE) resta invariato.
- F5 lo rende **osservabile**: ogni transizione di stato viene registrata nel
  ledger di maturazione con trigger `decay`.
- Decay ≠ contradiction; Decay ≠ obsolete knowledge; item decaduto NON
  automaticamente falso.

## 6. Dormancy / Archival (F5, non distruttivi)

- `archive(entry_id)`: marca `ARCHIVED`, sposta in archivio logico (flag +
  record), provenance/lineage preservate, mai cancellazione.
- `dormant(entry_id)`: derivato da LATENT prolungato; osservabile, non distruttivo.
- `forget` esistente (eviction solo INACTIVE non-validated) resta invariato.

## 7. Retrieval (memory info ≠ knowledge)

- `retrieve`/`activate` esistenti restituiscono **memoria**, con stato di
  maturazione allegato (vista `MemoryRetrievalResult`: content, memory_type,
  confidence, importance, maturation_state, status — MAI come conoscenza).
- Il retrieval NON bypassa Candidate→Validation→KAE se il risultato deve
  produrre conoscenza.

## 8. Cognitive reactivation → candidate (F5, il passaggio chiave)

`core/cognitive_reactivation.py`:

- `reactivate_to_candidate(memory_entry, kae, predicate, object_provider)`:
  1. recupera l'entry di memoria;
  2. verifica che sia semanticamente riusabile come informazione (non
     conoscenza);
  3. produce un **CANDIDATE** tramite `kae.submit_candidate(subject=entry
     content o campo, predicate, object, source="cognitive_reactivation",
     extraction_confidence=<derivata ma mai validazione>)`;
  4. il candidate passa poi dalla catena canonica: `validate_candidate` →
     `guided_consolidation` → F4 evolution.
- Se il candidate viene RIFIUTATO (relation validator, quality contract, noise):
  resta memoria, nessuna promozione, nessuna perdita.
- **Mai**: memoria → promote → conoscenza. La reactivation produce SOLO un
  candidate pendente.

## 9. Confine architetturale (invariato)

MEMORY → MEMORY MATURATION → [cognitive reactivation] → INFORMATION/CANDIDATE →
VALIDATION → KAE → AUTHORIZED WRITE → KG → KnowledgeState → EVOLUTION.

Vietato: MEMORY→KNOWLEDGE, MEMORY→VERIFIED, MEMORY→KG, MEMORY→KnowledgeState,
MEMORY→AEON(t+1), confidence→memory promotion→knowledge.

## 10. Workers

Se un worker di maturazione/decay/archival viene aggiunto: stessi vincoli del
percorso sincrono (solo maturazione memoria, mai KG). F5 NON introduce worker
paralleli: usa `decay_step`/`consolidate` esistenti (sincroni) e li rende
osservabili. Eventuali API di trigger restano memory-mutating, mai KG-mutating.

## 11. API

Classificazione esistente mantenuta; F5 aggiunge (read-only + memory-mutating):
- `GET /memory/maturation/{entry_id}` — READ-ONLY: stato di maturazione + history.
- `GET /memory/maturation` — READ-ONLY: riepilogo per stato.
- `POST /memory/maturation/archive` — MEMORY-MUTATING: archivia un item
  (mai KG/KnowledgeState/evolution).
- `POST /memory/reactivation/candidate` — MEMORY-MUTATING + CANONICAL: produce
  un candidate via `submit_candidate` (resta nel canale KAE; mai KG direct).

## 12. Persistenza

- `cmc.persist()` esteso: maturazione ledger (dove necessario) — i campi
  esistenti (activation_state, reactivation_count, latent_since) sono GIÀ
  persistiti; F5 aggiunge solo lo stato di maturazione derivato + ledger
  (derivabile, quindi persistenza minima). Restore: ri-deriva gli stati.
- Nessuna nuova chiave state.json non necessaria: `maturation_state` è derivata
  dagli stati esistenti + ledger (chiave `"cmc"` già persistita).

## 13. Anti-bypass audit (F5 dedicato)

Ricerca statica in `core/*.py` + test:
- memoria → verified: nessuna nuova occorrenza fuori dai router flag-protetti;
- memoria → KG/safe_add: nessuna;
- memoria → authorized_write: solo attraverso KAE (mai da memoria);
- memoria → KnowledgeState/AEON(t+1): nessuna;
- confidence → memory promotion → knowledge: bloccata dai router.

## 14. Invarianti

INV-01..18 invariati (PASS). Nuovo invariante F5 (solo proprietà reali):
- **INV-F5-01 MEMORY ≠ KNOWLEDGE**: nessun percorso memoria→KG/verified/
  KnowledgeState/AEON(t+1) fuori dalla catena canonica (verifica statica + test).
- **INV-F5-02 MATURATION OBSERVABLE**: ogni transizione di maturazione è
  registrata con provenance/lineage/timestamp e resta (no silenziosa perdita).

## 15. Test (34 categorie obbligatorie) — `tests/test_f5_memory_maturation.py`

1. memory item creation; 2. memory persistence; 3. memory restart; 4. recovery;
5. reinforcement; 6. decay; 7. dormant; 8. archival; 9. duplicate handling;
10. merge; 11. provenance; 12. lineage; 13. retrieval; 14. retrieval →
cognitive reactivation; 15. memory → candidate; 16. candidate → validation;
17. validation → KAE; 18. memory direct KG write denied; 19. memory → verified
denied; 20. memory → KnowledgeState denied; 21. memory → AEON(t+1) denied;
22. confidence cannot promote memory; 23. contradiction from memory follows F1;
24. consolidation follows F3; 25. evolution follows F4; 26. worker safety;
27. API safety; 28. idempotency; 29. failure recovery; 30. atomic persistence;
31. repeated retrieval; 32. duplicate input; 33. restart after maturation;
34. history preservation.

## 16. Runtime E2E

1. Boot server → snapshot pre.
2. SOURCE→INFORMATION→COGNITIVE PROCESSING→MEMORY: store un item in CMC.
3. MEMORY RETRIEVAL → COGNITIVE REACTIVATION → CANDIDATE → VALIDATION → KAE →
   KNOWLEDGE → F3 CONSOLIDATION → F4 EVOLUTION: via `/memory/reactivation/candidate`
   + API KAE. Verificare che il passaggio memory→knowledge NON sia diretto
   (candidate pendente prima di validation; nessun KG write dalla memoria).
4. ITEM A: created → retrieved → reinforced → persisted → restart → retrieved →
   matured.
5. ITEM B: created → decayed → dormant/archived (provenance/lineage restano).
6. Failure test: memory save/update failure, corrupted memory state, recovery,
   repeated maturation/worker → no silent loss/duplication/involuntary promotion.
7. Snapshot post + restore baseline + verifica hashes + STOP.

## 17. File previsti

- NUOVO: `backend/core/memory_maturation.py`.
- NUOVO: `backend/core/cognitive_reactivation.py`.
- MODIFICATO: `backend/core/cognitive_memory_controller.py` (hook maturation,
  ledger, stato derivato — hash fase518 da aggiornare).
- MODIFICATO: `backend/api/routes/memory.py` (nuove API).
- MODIFICATO: `backend/core/fase518.py` (hash CMC se cambia).
- NUOVO: `backend/tests/test_f5_memory_maturation.py`.
- `recovery/development/F5/01_F5_DESIGN.md` (questo), `FINAL_REPORT.md`.

## 18. Limiti noti

- La maturazione è un layer osservazionale sopra il lifecycle esistente: non
  reinventa decay/reinforcement, li rende espliciti e tracciati.
- `maturation_state` è derivata (non un nuovo campo persistito autonomo) per
  minimizzare il rischio di corruzione persistenza.
- Nessuna nuova capacità cognitiva oltre il perimetro Memory Maturation.
# F5 — MEMORY MATURATION & COGNITIVE MEMORY LIFECYCLE — FINAL REPORT

Sistema: AEON · Fase: **F5** · Master prompt: **40 sezioni**

## A. Objective

F5 formalizza e implementa la **maturazione dello stato mnestico** senza
conferire alla memoria alcuna autorità epistemica. Il confine inviolabile —
`MEMORY → MEMORY MATURATION → [cognitive reactivation] → CANDIDATE →
VALIDATION → KAE → AUTHORIZED WRITE → KG → KNOWLEDGE STATE → EVOLUTION` —
è rispettato e verificato end-to-end. **MEMORY MATURATION ≠ KNOWLEDGE
CREATION**: la memoria cambia stato mnestico; la conoscenza nasce solo dentro
la catena canonica del Knowledge Acquisition Engine.

## B. Certified Baseline

- MASTER AUDIT post-F4 = **PASS** (INV-01..18, fase516 READY_FOR_CUTOVER,
  fase518 integrity pass, 11/11 hash, full suite 2609 passed).
- `backend/state.json` sha256 `28a4dc2eadffd6f0` (PHASE 4 baseline).
- `backend/state.json.manifest` sha256 `11de6092fdaa89e7`.
- Unica sorgente restore: `recovery/phase4/baseline/state.json.baseline_live`
  + `state.json.manifest.baseline_live`.

## C. Existing Memory Architecture (analisi reale, non assunta)

Tre livelli distinti con semantica diversa (NON unificati):

| Livello | Modulo reale | Semantica |
|---|---|---|
| Memoria dinamica | `EvolutionaryMemory.ephemeral`, CMC `_working_memory` | stato temporaneo/operativo (context, candidate, working slots con TTL) |
| Memoria / stato cognitivo | CMC `_semantic/_episodic/_concept_store`, `EvolutionaryMemory.consolidated` | rappresentazioni e stato mnestico evolutivo (STRONG→WEAK→LATENT→INACTIVE) |
| Memoria secondaria | `EpisodicMemory`, `EvolutionaryMemory.historical`, provenance/conflicts | persistenza, audit, provenance, cronologia |

Lifecycle reale esistente: `decay_step` (gradiente a 4 stati), `reactivate`
(rinforzo upward con boost confidence/importance), `forget` (eviction
non-distruttiva solo INACTIVE non-validated), `consolidate` (promozione di
stato flag-protetta dietro router), retrieval con `access_count++`. Router di
autorizzazione: `memory_promotion_router` (flag OFF default), adapter
`memory_consolidation_router`, `evolutionary_memory_router`.

## D. Memory Taxonomy

F5 mantiene i tre livelli esistenti senza unificarli: per ogni elemento di
memoria F5 deriva uno stato di **maturazione osservabile**:

```
CREATED → ACTIVE → REINFORCED → STABLE → DECAYING → DORMANT → ARCHIVED
```

- `CREATED/ACTIVE`: nuovo item (activation STRONG/WEAK).
- `REINFORCED`: access_count ≥ 2 oppure reactivation_count > 0.
- `STABLE`: activation STRONG/WEAK e reactivation_count > 0 e access_count ≥ 5.
- `DECAYING`: activation LATENT (o INACTIVE recente).
- `DORMANT`: activation LATENT/INACTIVE e latent_since ≥ 86400s.
- `ARCHIVED`: flag F5 non distruttivo (mai cancellazione, provenance preservata).

Stati F5 aggiunti (layer osservazionale): `REINFORCED`, `STABLE`, `DORMANT`,
`ARCHIVED`. Il gradiente a 4 stati esistente resta invariato.

## E. Memory Item Lifecycle

Definito nel contratto `core/memory_maturation.py`. Ogni transizione ha:
trigger, timestamp, provenance, lineage_ref, confidence_delta, metadata.
Registrato in un **MemoryMaturationLedger append-only** persistito con il CMC
(chiave `"cmc"` → `"maturation"`). `continuity()` verifica che gli stati non
regrediscano. Niente è perso silenziosamente (INV-F5-02).

## F. Maturation Contract (MEMORY MATURATION ≠ KNOWLEDGE CONSOLIDATION)

`core/memory_maturation.py`:
- `MemoryMaturationState` enum (7 stati).
- `MemoryMaturationRecord` dataclass + `MemoryMaturationLedger` append-only
  (record id deterministici per idempotenza, max 5000 record).
- `maturation_state_of(entry)` funzione pura e deterministica (read-only).
- `MemoryMaturation.note(entry, trigger, ...)` osserva e registra la
  transizione, senza MAI mutare KG / candidate / KnowledgeState / evolution.

**CRITICO**: la maturazione non tocca `verified`, non imposta `status`
verso VALIDATED, non scrive il KG, non crea KnowledgeState, non registra
AEON(t+1).

## G. Reinforcement (retrieval frequency ≠ validation)

`reactivate`/`activate` esistenti incrementano `access_count`,
`reactivation_count`, `last_accessed`. La derivazione dello stato di
maturazione usa questi contatori come **segnali mnestici**, mai come
validazione. Un item molto reinforzato resta memoria con `status=uncertain`
(verificato da test).

## H. Decay

`decay_step` esistente (STRONG→WEAK→LATENT→INACTIVE) invariato e reso
osservabile: ogni `_demote` registra una transizione `decay` nel ledger.
Decay ≠ obsolescence della conoscenza; item decaduto NON automaticamente
falso.

## I. Dormancy

Derivato da LATENT/INACTIVE prolungato (`latent_since ≥ 86400s`):
`maturation_state_of` → `DORMANT`. Non distruttivo, osservabile, non cambia
il comportamento di decay/forget esistenti.

## J. Archival (F5, non distruttivo)

`CognitiveMemoryController.archive_entry(entry_id, reason)`:
- marca `archived=True` + `archived_at`, registra transizione `archival`;
- MAI cancellazione; provenance/lineage/storia preservate;
- persistito (campo `archived` in `_entry_to_dict` + restore);
- MEMORY-ONLY: nessun effetto su KG / KnowledgeState / evolution.

## K. Retrieval (memory info ≠ knowledge)

`retrieve`/`activate` esistenti restituiscono memoria. F5 aggiunge la vista
`maturation_state(entry_id)` (stato derivato + history) e
`maturation_summary()` (distribuzione per stato + ledger + continuity).
Il retrieval NON produce conoscenza e non bypassa Candidate→Validation→KAE.

## L. Cognitive Reactivation (F5, il passaggio chiave)

`core/cognitive_reactivation.py` — `CognitiveReactivation`:
- `reactivate_to_candidate(entry, predicate, object, source, ...)`;
- derivazione soggetto dal contenuto di memoria (triple extractor default +
  estraibile);
- confidence di estrazione derivata dai segnali mnestici (mai validazione);
- produce SOLO un **candidate pendente** via `kae.submit_candidate`
  (source `cognitive_reactivation`);
- rifiuto (validator/quality/noise) → `rejected`, la memoria resta intatta;
- errore interno → `error`, contenuto e nessuna mutazione.

## M. Lineage

Ledger di maturazione = lineage osservabile per entry (record_id determinista,
timestamp ordinati, trigger, provenance). `continuity()` garantisce
progressione senza regressioni. Nella persistenza, `cmc.maturation` contiene
l'intero ledger (verificato dopo restart).

## N. Deduplication

F5 non introduce dedup KG: i duplicati di memoria non duplicano conoscenza
perché la memoria non scrive il KG (test 9/32). Ogni candidate reactivato
passa dal noise/validator gate della catena KAE.

## O. Merge

F5 non introduce merge: la fusione di conoscenza è compito della catena
canonica (F1/F3), non della memoria. Test 10 verifica che item simili restino
memoria (`status=uncertain`) senza promozione.

## P. Persistence

- `cmc.persist()` esteso: `"maturation"` (ledger) + campo `archived`/
  `archived_at` per ogni entry.
- `cmc.restore()` ripristina ledger + flag; lo stato di maturazione è
  ri-derivato deterministicamente dai campi esistenti.
- `_mark_dirty()` nel CMC (pattern KAE) + `get_state().mark_module_dirty("cmc")`
  per garantire che il save periodico scriva il modulo cmc (fix critico
  trovato nel runtime E2E).

## Q. Recovery

- `restore()` tollera dati corrotti/parziali (test 4/4b).
- `CognitiveReactivation` gestisce errori del KAE (test 29).
- Dopo restart, ITEM A (reinforced) e ITEM B (archived) sopravvivono con
  ledger intatto.

## R. Anti-Bypass Audit (F5 dedicato)

- `test_18`/`test_18b`: i moduli F5 (memory_maturation, cognitive_reactivation,
  CMC) non contengono `ingest_node(`, `ingest_edge(`, `safe_add_*`,
  `authorized_write(`, `kg.add(`.
- `test_19`/`test_19b`/`test_22`: la maturazione non imposta `verified`; il
  router di promozione resta OFF (`MemoryPromotionRouter().is_enabled() is
  False`).
- `test_20`: nessun uso di `KnowledgeStateBuilder`.
- `test_21`: nessun tocco a `evolution_history` / AEON(t+1).
- `test_27`: l'API reactivation usa il bridge, non KAE/KG direttamente.
- Runtime: candidate reactivato `c551027522c0` (source `cognitive_reactivation`)
  resta **rejected**; 0 edge da reactivation nel KG.

## S. API Audit

- Nuove API in `api/routes/memory.py` (nessun accesso diretto a KG):
  - `GET /memory/maturation/{entry_id}` — READ-ONLY.
  - `GET /memory/maturation` — READ-ONLY.
  - `POST /memory/maturation/archive` — MEMORY-MUTATING.
  - `POST /memory/reactivation/candidate` — MEMORY-MUTATING + CANONICAL
    (bridge → submit_candidate; resta nel canale KAE).

## T. Worker Audit

F5 NON introduce worker paralleli: la maturazione è sincrona e osservabile
(decay_step/consolidate esistenti). Test 26 verifica assenza di thread/async
nei moduli F5.

## U. F1 Integration

Memoria non bypassa la validazione di contraddizione (test 23): un item di
memoria che contraddice conoscenza esistente può raggiungere il KG solo
attraverso la catena canonica. F1 invariato (INV-01..18 PASS).

## V. F2 Integration

Fase516/fase518 invariati: **211 test PASS** (fase516 + fase518). La modifica
al CMC (file protetto) ha richiesto l'aggiornamento dell'hash certificato in
`fase518.PROTECTED_FILES_BASELINE` → `554cb88a5bbc45fd` (stesso pattern
usato da F4 per persistence.py). `no_direct_writes` 0 unsafe / 0 unknown.

## W. F3 Integration

Il candidate reactivato segue la catena F3: `submit_candidate` → `validate`
(validated/rejected) → `guided_consolidation` idempotente (test 24/17).
La memoria non consolida da sé.

## X. F4 Integration

La knowledge nata dalla catena (es. edge `Pandas→libreria Python`) è
soggetta all'evoluzione F4; la maturazione memoria non registra AEON(t+1)
(test 25/21).

## Y. Tests

`tests/test_f5_memory_maturation.py` — **46 test**, 34 categorie obbligatorie:
1 creation, 2 persistence, 3 restart, 4 recovery, 5 reinforcement, 6 decay,
7 dormant, 8 archival, 9 duplicate handling, 10 merge, 11 provenance,
12 lineage, 13 retrieval, 14 retrieval→reactivation, 15 memory→candidate,
16 candidate→validation, 17 validation→KAE, 18 memory direct KG write denied,
19 memory→verified denied, 20 memory→KnowledgeState denied, 21 memory→
AEON(t+1) denied, 22 confidence cannot promote, 23 contradiction follows F1,
24 consolidation follows F3, 25 evolution follows F4, 26 worker safety,
27 API safety, 28 idempotency, 29 failure recovery, 30 atomic persistence,
31 repeated retrieval, 32 duplicate input, 33 restart after maturation,
34 history preservation.

## Z. Invariants

- INV-01..18: PASS invariati (full suite).
- **INV-F5-01 MEMORY ≠ KNOWLEDGE**: nessun percorso memoria→KG/verified/
  KnowledgeState/AEON(t+1) fuori dalla catena canonica.
- **INV-F5-02 MATURATION OBSERVABLE**: ogni transizione registrata con
  provenance/lineage/timestamp; `continuity()` ok; nulla perso.
- Write-invariant, no_silent_except, cross-layer: PASS (full suite).

## AA. Runtime E2E (§29)

1. Boot server, snapshot pre-E2E (`recovery/development/F5/snapshots/`).
2. SOURCE→INFORMATION→MEMORY: store CMC `6ac03e0c0f8b`
   (activation STRONG, maturation active, history `creation`).
3. RETRIEVAL→COGNITIVE REACTIVATION→CANDIDATE: `/memory/reactivation/candidate`
   → candidate `c551027522c0` (source `cognitive_reactivation`, pending).
4. VALIDATION: candidate rifiutato (confidence 0.32 < 0.55) → **rejected**;
   nessun KG write (0 edge da reactivation).
5. KNOWLEDGE solo via catena canonica: submit `Pandas is_a libreria Python`
   (confidence 0.9, source file:doc.py) → validated → consolidated →
   edge `Pandas→libreria Python` (`704fe8d9`) nel KG.
6. Verificato: il passaggio memoria→knowledge NON è diretto (candidate
   pendente prima di validation; nessun KG write dalla memoria).

## AB. Runtime Maturation E2E (§30)

- **ITEM A** (created→retrieved→reinforced→persisted→restart→matured):
  `6ac03e0c0f8b` → active → reinforced (react_count 5) → restart →
  **reinforced, react_count 5, ledger intatto**.
- **ITEM B** (created→decayed→dormant/archived): `f93deb56cd45` →
  active → decaying (decay ×2) → **archived** → restart →
  **archived, history `creation→active, decay→decaying, archival→archived`**.
- Failure test (§31): test 29 (KAE esplode → `error`, contenuto), test 4
  (restore corrotto sicuro), test 28 (idempotenza note/archive), ripetute
  maturation senza duplicazione (ledger continuity ok, 8 record).

## AC. Snapshot / Restore (§32)

- Snapshot pre-E2E e post-E2E salvati in `recovery/development/F5/snapshots/`
  (`state.pre_e2e.*`, `state.post_e2e.*`, sha256).
- Post-E2E: `cmc` con 4 entry semantiche, ledger 8 record, continuity OK.
- **Restore finale**: baseline ripristinato e verificato —
  `state.json` = `28a4dc2eadffd6f0`, manifest = `11de6092fdaa89e7`;
  boot di verifica: memoria 0 entry / ledger 0; server STOPPED (0 processi
  su porta 8000).

## AD. Performance (§33)

Nessun vector DB / ANN / embedding service / LLM / RAG introdotto. I moduli
F5 usano solo strutture in-memory (ledger liste) e la derivazione di stato è
una funzione pura O(1). Fase516/fase518 (scansione repo) invariati.

## AE. Known Limitations

- La maturazione è un layer osservazionale sopra il lifecycle esistente: non
  reinventa decay/reinforcement, li rende espliciti e tracciati.
- `maturation_state` è derivata (non un campo persistito autonomo) per
  minimizzare il rischio di corruzione; il ledger è l'unica nuova
  persistenza.
- Il candidato reactivato con confidence mnestica bassa viene rifiutato dalla
  catena (comportamento corretto e voluto del confine).
- Il boot del server riscrive `state.json` con la chiave nuova `cmc.maturation`
  e inizializza `evolution_history`: il baseline PHASE 4 predata F5; il
  restore finale riporta l'hash certificato.

## Verdict

**F5 — MEMORY MATURATION & COGNITIVE MEMORY LIFECYCLE: PASS.**

- 46 test F5 / 34 categorie obbligatorie: PASS.
- Full suite: **2655 passed, 2 skipped, 2 xfailed** (2609 base + 46 F5).
- fase516/fase518: PASS (211 test); 0 unsafe / 0 unknown; hash CMC aggiornato.
- INV-01..18 invariati; INV-F5-01/02 PASS.
- Runtime E2E §29 + ITEM A/B §30 + failure §31 + snapshot/restore §32: PASS.
- **MEMORY MATURATION ≠ KNOWLEDGE CREATION**: nessun KG write dalla memoria;
  conoscenza nata solo nella catena canonica.
- Baseline ripristinato e verificato; server fermato; **STOP — nessuna F6.**

---

# ADDENDUM — VERIFICA INDIPENDENTE (MASTER PROMPT F5, 40 sezioni)

Verifica completa rieseguita su baseline certificata. Esito: **PASS**, con una
correzione dimostrabile.

## AF. Verifiche rieseguite (baseline → runtime → restore)

| Verifica | Esito |
|---|---|
| baseline `state.json` = `28a4dc2eadffd6f0`, manifest = `11de6092fdaa89e7` | PASS (verificato prima e dopo; ripristinato dopo ogni run) |
| Review codice F5 (memory_maturation.py, cognitive_reactivation.py, hook CMC, API memory) | PASS — confine rispettato |
| Anti-bypass statico (memory→verified/KG/KnowledgeState/evolution/authorized_write) | PASS — 0 occorrenze reali; uniche 2 occorrenze = docstring confine + campo dati pre-esistente |
| ruff su file F5 | PASS (corretti 19 errori cosmetici: import ordinati, F401, W292) |
| Test F5 targeted | **47 passed** (era 46) |
| F1→F4 (108) + invarianti INV-01..18 | PASS (108 + 47 passed, 1 skipped) |
| fase516 | PASS — 3 chain=True, unsafe=0, unknown=0, coverage 100.0%, decision VERIFIED |
| fase518 | PASS — integrity_pass=True, protected_files_modified=[], 7/7 check |
| Full pytest | **2656 passed, 2 skipped, 2 xfailed** (2609 base + 47 F5) |
| Runtime E2E §29 | PASS — reactivation candidate `642718d80926` **rejected** (conf 0.32<0.55), 0 KG write dalla memoria; solo catena canonica → edge `60b88b53` (Pandas is_a libreria Python) nel KG |
| Persistence/restart §30 | PASS — ITEM A (reinforced, react 2) e ITEM B (archived) sopravvivono al restart con ledger `creation→reactivation` / `creation→archival` intatto, continuity ok (4 record) |
| Failure/recovery §31 | PASS — restore corrotto sicuro (test 4), errore KAE contenuto (test 29), idempotenza (test 28) |
| Snapshot/restore §32 | PASS — snapshot pre/post E2E in `recovery/development/F5/verification_snapshots/`; baseline finale ripristinata e verificata |
| server | STOPPED (porta 8000 pulita) |

## AG. Correzione applicata (difetto reale trovato)

`CognitiveMemoryController.archive_entry` accettava `entry_id` vuoto: il prefix
match (`eid.startswith("")` sempre vero) archiviava il **primo** item presente.
Difetto di robustezza della nuova feature di archival (non-distruttiva ma
target-errata su input invalido).

- Fix: guard `if not entry_id: return False` in `archive_entry`
  (`core/cognitive_memory_controller.py:1000`).
- Regressione: `test_8c_archive_empty_id_is_noop` (46→47 test).
- Hash CMC aggiornato in `fase518.PROTECTED_FILES_BASELINE`:
  `554cb88a5bbc45fd` → `6bf6a74bf1248c3e` (stesso pattern di F4/F5).
- Verificato live: `POST /memory/maturation/archive?entry_id=` → **HTTP 404**;
  ITEM A resta reinforced e non archiviato.

Nessuna modifica a F1/F2/F3/F4. Nessuna pipeline parallela introdotta.

## AH. Nota ruff

`core/cognitive_memory_controller.py` mantiene un `I001` pre-esistente (import
non ordinati), non introdotto da F5 e non risolto per evitare un secondo
cascade di hash su file protetto. Non impatta la correttezza.

## Verdict finale (verifica indipendente)

**F5 — MEMORY MATURATION & COGNITIVE MEMORY LIFECYCLE: PASS CONFERMATO.**

- 47 test F5 / 34 categorie obbligatorie: PASS.
- Full suite: **2656 passed, 2 skipped, 2 xfailed**.
- fase516/fase518: PASS (211 test); 0 unsafe / 0 unknown; hash CMC certificato.
- INV-01..18 + INV-F5-01/02: PASS.
- Runtime E2E §29 + ITEM A/B §30 + failure §31 + snapshot/restore §32: PASS.
- **MEMORY ≠ KNOWLEDGE**: nessun percorso memoria→KG/verified/KnowledgeState/
  AEON(t+1) fuori dalla catena canonica; reactivation produce solo candidati
  pendenti, mai conoscenza.
- Baseline ripristinato e verificato (`28a4dc2eadffd6f0` / `11de6092fdaa89e7`);
  server fermato; **STOP — nessuna F6.**
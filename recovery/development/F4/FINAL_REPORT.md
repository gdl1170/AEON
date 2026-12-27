# F4 — EVOLUTION & STATE TRANSITION — FINAL REPORT

Sistema: AEON · Fase: **F4** · Master prompt: **32 sezioni** · Stato: **COMPLETATO — STOP (no F5)**

---

## A. Objective

Implementare e verificare il modello **AEON(t) → AEON(t+1)** sul baseline chiuso
F1/F2/F3 (2583 test PASS): ogni mutazione autorizzata della knowledge chain
(Candidate → Validation → KAE → authorized_write → KnowledgeGraph →
Consolidation → Evolution) produce una **transizione di stato** identificabile,
tracciabile, persistita e verificabile, con **versione cognitiva deterministica**,
**continuità**, **immutabilità storica**, **idempotenza**, **recovery/replay** e
**API read-only di evoluzione**. Nessuna architettura parallela, nessun bypass del
canale autorizzato.

Terminazione: IMPLEMENT → TEST → RUNTIME → SNAPSHOT → RESTORE → REPORT → **STOP**.

---

## B. Stato pre-F4 (storicamente verificato)

- Baseline chiuso: **2583 test PASS** (F3 FINAL REPORT), invarianti INV-01..18 PASS.
- `backend/state.json` sha256 `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`,
  13 nodi, 44 candidati, _meta state_version 10.
- Esistenti ma **non sufficienti** per continuità+versione+replay:
  - `observatory.EvolutionTrace` (traccia eventi, non versione di stato);
  - `cognitive_lineage` (per-edge, non chain-level);
  - `evolution_history` per-item in `self.evolution_history` (per moduli);
  - `EvolutionEventCollector` / `EvolutionController` (in-memory, non persistiti);
  - `state_version` = contatore journal di persistenza (NON versione cognitiva);
  - `KnowledgeState` = mirror calcolato, mai persistito.
- GAP: **nessun ledger unificato, persistito, append-only, con versione cognitiva
  deterministica, continuità e replay della knowledge chain.**

---

## C. Changes (implementati)

1. **`backend/core/evolution_history.py`** (NUOVO, hash `de7a93d33a4b0685`):
   - `StateTransitionLedger` append-only persistito (chiave modulo `"evolution_history"`),
     `max_transitions=5000`, idempotenza via `transition_id = sha256(event_type:trigger:previous_version)[:12]`.
   - `cognitive_version(kg, candidates, profile)` = digest deterministico
     content-addressed **solo semantico** (label sorgente/relazione/label target/
     obsolete/confidence/flag validated/lineage types per edge; subject/predicate/
     object/state/confidence per candidati solo `validated`/`obsolete`; dims
     **KG-derived**: verified_nodes, validated_relations, active_relations,
     obsolete_relations). Nessun timestamp/id random nel digest.
   - API: `record`, `cognitive_version`, `current_version`, `history`, `count`,
     `continuity`, `replay` (REPLAYABLE / PARTIALLY / NON-REPLAYABLE +
     `full_knowledge_history: "PARTIALLY REPLAYABLE"`), `get_state`, `restore`.
   - **Read-only sul KG** (INV-11: nessun `kg.add_*`/`.add_fact(`).

2. **`backend/core/knowledge_acquisition_engine.py`** (hash `33021aa791d1fb40`):
   - Param costruttore `evolution_history=None` (backward-compatible);
   - helper `_evolution_version()` e `_record_evolution(...)`; registrazione SOLO a
     livello orchestrazione (mai dentro `_consolidate`):
     - `validate_candidate` ramo validated → `consolidate` (edge via
       `GuidedConsolidation.find_edge_for_candidate`);
     - `guided_consolidation` dopo successo → evento = `decision.action`
       (`correct`/`update`/`extend`/`confirm`) con affected+obsoleted edges;
     - `guided_obsolete` dopo successo → `obsolete` con obsoleted edge.
   - Fail-safe: errori ledger loggati, mai rotti (no silent-except pass).

3. **`backend/core/persistence.py`** (hash `d3d092809ba5cc83`):
   - Chiave `"evolution_history"` in `_ALL_MODULE_KEYS` + extractor lambda
     (`evolution_history = kwargs.get("evolution_history")`);
   - `save_state(..., evolution_history=None)` / `load_state(..., evolution_history=None)`
     + blocco restore vicino a cognitive_problem_solver;
   - `current_state_version()` = accessor pubblico (contatore journal).

4. **`backend/core/state_manager.py`** (non protetto):
   - `self.evolution_history = StateTransitionLedger()` in `__init__`;
   - wiring a KAE in `_init_acquisition`; `persist()`/`restore()` passano il ledger;
   - `reset()`: salva `old_evolution_history` e lo ripristina (no perdita).

5. **`backend/api/routes/knowledge.py`** (non protetto): **4 endpoint READ-ONLY**:
   - `GET /knowledge/evolution/state`
   - `GET /knowledge/evolution/history` (limit, event_type)
   - `GET /knowledge/evolution/continuity`
   - `GET /knowledge/evolution/replay`
   - `persistence_state_version` via `core.persistence.current_state_version()`.
   - Nessun endpoint mutante F4 nuovo.

6. **`backend/core/fase516.py`**: `"backend/core/evolution_history.py"` in
   `_AUTHORITY_FILES`.

7. **`backend/core/fase518.py`**: hash aggiornati —
   `knowledge_acquisition_engine.py:33021aa791d1fb40`,
   `persistence.py:d3d092809ba5cc83`.

---

## D. Design decisions (esplicite)

1. **AEON(t) = versione cognitiva deterministica**, NON il contatore journal
   `state_version`. `KnowledgeState` resta mirror calcolato (mai persistito).
2. **Digest puramente semantico**: candidati solo `validated`/`obsolete` (pending/
   rejected/conflicting = processo, non conoscenza → confidence da sola NON cambia
   AEON(t)); dims KG-derived (submits pending NON spostano la versione →
   continuità garantita). Confidence candidati round 3 (== serializzazione
   `CandidateKnowledge.to_dict/from_dict`) → stabilità save/restore.
3. **Ledger read-only** sul KG: INV-11 rispettato; F3 resta autorità semantica;
   F4 registra SOLO dopo mutazione autorizzata riuscita.
4. **No double-recording**: registrazione a orchestrazione (validate_candidate/
   guided_consolidation/guided_obsolete), mai in `_consolidate`.
5. **Continuità**: `history[i].resulting_version == history[i+1].previous_version`
   (invariante), verificata da `continuity()` con gap-detection.
6. **Idempotenza**: transition_id deterministico come chiave; `record()` ripetuto
   non duplica; re-consolidazione → `already_consolidated`, nessuna transizione.
7. **Replay onesto**: chain di versioni = REPLAYABLE; `full_knowledge_history:
   PARTIALLY REPLAYABLE` (il KG storico completo richiede backup/cognitive_lineage/
   lineage F3 — documentato, non inventato).
8. **Blocked/contradiction → nessuna transizione**: CONTRADICT mai auto-riscritto.
9. **Fail-safe**: un errore del ledger non rompe mai la mutazione autorizzata.
10. **Baseline restore obbligatorio a fine RUNTIME** (test e E2E scrivono
    `backend/state.json`); unica sorgente `recovery/phase4/baseline/`.

---

## E. Sicurezza (codice reale, confermata)

- `test_no_silent_except.py` PASS: nessun `except Exception: pass` in `core/*.py`;
  i bloccaggi del ledger usano `log.debug(...)`.
- `test_run_integrity_pass_real_repo` PASS: `RepositoryIntegrityAudit().run()` →
  `protected_files_modified: []`, `integrity_pass: true`.
- `test_phase4_invariants.py` PASS (11): 4/4 autorità + 4 api + CandidateStore +
  file system + state invariants — nessun bypass.
- `test_fase518_release_candidate.py` PASS (85): integrità repo, feature flags OFF,
  no rollout/pilot/shadow/direct-writes, valutazione release READY.
- Invarianti INV-01..18: PASS senza modifiche (incl. INV-11: evolution_history.py
  non chiama `kg.add_*`/`.add_fact(`).

---

## F. Persistenza

- Chiave `"evolution_history"` in `_ALL_MODULE_KEYS`; `to_dict` = lista transitions
  + max_transitions; `restore` ri-costruisce ledger + `_seen` per idempotenza
  (non c'è `_seen` nel dump: ricostruito da `transition_id` delle entry).
- `save_state`/`load_state` accettano `evolution_history` (kwarg opzionale;
  extractor logga e degrada se assente — verificato nessun crash).
- Dopo il primo save F4 la chiave appare in state.json; `state_version` journal
  incrementa (contatore di persistenza, NON versione cognitiva).

---

## G. Versione cognitiva (AEON(t))

- Digest = `sha256(json(edges_blob, cands_blob, dims_blob, schema))[:16]`.
- **Stabile save/restore**: verificato `STABLE: True` (same config → same version)
  e restar-survival runtime (versione identica dopo riavvio).
- **Stabile sotto process noise**: submit di candidati pending / confidence da sola /
  memoria / rejected / conflicting → versione invariata (test 10/11/13/14).
- **Cambia SOLO con mutazioni autorizzate** (consolidate/correct/update/extend/
  confirm/obsolete) — test 1..9, 12, 15, 17b.

---

## H. API (READ-ONLY)

| Endpoint | Output |
|---|---|
| `GET /api/v1/knowledge/evolution/state` | aeon_version, persistence_state_version, transition_count, last_transition, knowledge_state, continuity |
| `GET /api/v1/knowledge/evolution/history?limit&event_type` | transitions (append-only) |
| `GET /api/v1/knowledge/evolution/continuity` | ok, transitions, gaps, first/last version |
| `GET /api/v1/knowledge/evolution/replay` | classification, full_knowledge_history, versions |

Nessun endpoint mutante nuovo: le mutazioni passano SOLO dal canale autorizzato
esistente (POST candidates / validate / consolidate / obsolete).

---

## I. Tests (25 categorie obbligatorie)

File: `backend/tests/test_f4_evolution_state_transition.py` — **26 test** (25
categorie + 17b idempotenza guided). Tutti PASS.

1. `test_validate_consolidate_records` — validate→consolidate registra 1 transizione.
2. `test_event_type_whitelist` — tipi ⊆ {consolidate, correct, update, extend, confirm, obsolete}.
3. `test_version_changes_on_knowledge_mutation` — versione cambia dopo consolidate.
4. `test_continuity_chain` — result==next.previous su catena multi-event.
5. `test_history_append_only` — correzione non cancella; `len==len(set)` versioni.
6. `test_obsoleted_edges_recorded` — edge obsoleto nella transizione.
7. `test_guided_obsolete_records` — guided_obsolete registra `obsolete`.
8. `test_guided_correct_records` — guided correct registra event con obsoleted edge.
9. `test_correction_preserves_history` — correct: vecchio edge NON cancellato, obsoleto e raggiungibile (immutabilità).
10. `test_confidence_alone_no_transition` — alta confidence senza KAE → nessuna transizione, versione invariata.
11. `test_memory_alone_no_transition` — sola memoria/non-KAE → nessuna transizione.
12. `test_no_kae_bypass` — mutazione diretta KG fuori authorized_write → write-guard, nessuna transizione.
13. `test_rejected_candidate_no_transition` — rejected → nessuna transizione.
14. `test_conflicting_candidate_no_transition` — CONTRADICT → nessuna transizione.
15. `test_blocked_action_no_transition` — guided blocked → nessuna mutazione né transizione.
16. `test_idempotent_replay_same_version` — stesso stato+stesso evento → stessa versione.
17. `test_idempotent_no_duplicate_transition` — record() ripetuto → 1 entry.
17b. `test_idempotent_guided_repeat` — guided_consolidation ripetuto → `already_consolidated`, nessuna duplicazione.
18. `test_restart_survives` — persist+restore → ledger e versioni identici.
19. `test_crash_before_mutation` — nessuna transizione, nessuna mutazione.
20. `test_crash_mid_transaction` — KG mutato senza ledger → versione attuale coerente, replay ricostruisce.
21. `test_recovery_corrupted_state_valid_history` — restore fallito + ledger valido → NON "VALID EMPTY STATE", storia conservata.
22. `test_replay_classification` — ledger → REPLAYABLE; full_knowledge → PARTIALLY (documentato).
23. `test_atomicity_no_partial_state` — dopo ogni mutazione: KG + KnowledgeState + versione coerenti.
24. `test_determinism` — due esecuzioni stessa config → stesse versioni.
25. `test_api_read_only_evolution` — 4 endpoint read-only: nessun side-effect.

---

## J. Invariants

INV-01..18: **PASS senza modifiche** (suite condivisa con F3). Verifica INV-11:
`grep` su `core/*.py` per `kg.add_*`/`.add_fact(` → nessuna nuova occorrenza;
`evolution_history.py` è osservazionale/read-only.

---

## K. Test esecuzione completa

- Subset F4: `26 passed`.
- Subset F4+phase4+F3+fase518: `154 passed`.
- `test_no_silent_except`: PASS.
- `RepositoryIntegrityAudit().run()`: `integrity_pass: true`, `protected_files_modified: []`.
- **Suite completa**: `2609 passed, 2 skipped, 2 xfailed, 86.78s` (2583 F3 + 26 F4).
- Ruff: clean su evolution_history.py, knowledge.py, fase516.py, fase518.py,
  test_f4 (KAE/persistence/state_manager hanno F821/F841 pre-esistenti in regioni
  non toccate — non introdotti da F4).

---

## L. Runtime verification (end-to-end reale)

Server uvicorn `main:app` su `127.0.0.1:8099`, baseline restored, log `/tmp/f4_server.log`.

1. **AEON(t) baseline**: `GET /evolution/state` → version `af9afc19632d200d`, transitions 0.
2. **validate → consolidate**: submit `F4Evoluzione is_a concetto` (source file:f4.py, conf 0.9) →
   validated → transition `consolidate` `af9afc19 → 89ecfccc` (edge `cb5cd994`); continuity ok (n:1).
3. **guided obsolete**: → transition `obsolete` `89ecfccc → bcc05a52` (obsoleted `cb5cd994`);
   continuity ok (n:2, gaps []).
4. **blocked CONTRADICT**: candidate contraddittorio → `blocked`, `CONTRADICT` mai auto-overwritten
   → **nessuna transizione** (n resta 2).
5. **replay**: `classification: REPLAYABLE`, `full_knowledge_history: PARTIALLY REPLAYABLE`.
6. **SHUTDOWN → RESTART**: versione `bcc05a52fc3f8c6b` **IDENTICA**, transitions 2,
   history intatta, continuity ok, replay REPLAYABLE (**restart survival PASS**).
7. **Idempotenza post-restart**: re-consolidate → `already_consolidated`, transitions resta 2, versione invariata.
8. Snapshot post salvato (`recovery/development/F4/snapshots/post_*`), server **STOP**.

(Vedi anche transizioni intermediate registrate in-session: consolidate
`af9afc19→89ecfccc`, obsolete `89ecfccc→bcc05a52`; prima del fix digest si era
osservato un disallineamento versione dopo restart, risolto rendendo il digest
puro KG + confidence round-3 — v. §D2 e §M.)

---

## M. Snapshot

- **Pre-runtime**: `recovery/development/F4/snapshots/pre_state.json` +
  `pre_manifest.json` (baseline restored, sha256 `28a4dc2eadffd6f0`).
- **Post-runtime**: `recovery/development/F4/snapshots/post_state.json` +
  `post_manifest.json` (versione `bcc05a52...`, 2 transitions, prima del restore).
- **Restore finale**: `cp recovery/phase4/baseline/state.json.baseline_live state.json`
  + `state.json.manifest.baseline_live`; sha256 verificato `28a4dc2eadffd6f0`.

---

## N. Deliverables

- `recovery/development/F4/01_F4_DESIGN.md` (13 sezioni).
- `backend/core/evolution_history.py` (NUOVO).
- `backend/core/knowledge_acquisition_engine.py` (modificato, hash aggiornato).
- `backend/core/persistence.py` (modificato, hash aggiornato).
- `backend/core/state_manager.py` (modificato, non protetto).
- `backend/api/routes/knowledge.py` (4 endpoint read-only).
- `backend/core/fase516.py` / `backend/core/fase518.py` (authority/hash).
- `backend/tests/test_f4_evolution_state_transition.py` (26 test).
- `recovery/development/F4/snapshots/pre_*`, `post_*`.
- `recovery/development/F4/FINAL_REPORT.md` (questo file).

---

## O. Known limitations

- `full_knowledge_history` = `PARTIALLY REPLAYABLE`: il KG storico completo NON è
  ricostruibile dal solo ledger (richiede backup/cognitive_lineage/lineage F3) —
  dichiarato onestamente, mai inventato.
- Ledger limitato a `max_transitions=5000` (rotate append-only, nessuna cancellazione
  del passato: entry oltre il limite non entrano più in memoria).
- Confidence candidati nel digest round 3 (allineato alla serializzazione) — più
  precisione in memoria che in versione: scelta di stabilità.
- KAE/persistence/state_manager conservano F821/F841 ruff pre-esistenti in regioni
  non toccate (non introdotti da F4).

---

## P. Failure-safety

- Crash prima della mutazione: nessuna transizione, nessuna mutazione (test 19).
- Crash a metà transazione: KG mutato senza ledger → `cognitive_version` attuale
  coerente; replay ricostruisce la versione (test 20).
- Recovery con stato corrotto + ledger valido: MAI mappato a VALID EMPTY STATE;
  storia conservata (test 21).
- Fail-safe in KAE: errori ledger loggati, mutazione autorizzata mai interrotta.
- Restart survival verificato a runtime (§L punto 6).

---

## Q. Idempotenza

- `record()` ripetuto (stesso event_type+trigger+previous_version) → 1 sola entry
  (transition_id deterministico) — test 17.
- guided_consolidation ripetuto → `already_consolidated`, nessuna duplicazione —
  test 17b + runtime (§L punto 7).
- Stesso stato + stesso evento → stessa versione — test 16.

---

## R. Lineage

- Edge mantiene `metadata.lineage` (eventi di tipo, es. `supersedes`) gestito da F3.
- Digest include i **tipi di lineage ordinati** (semantici, senza id/timestamp) —
  determinismo tra run.
- La transizione registra `lineage_refs` dal contesto dell'operazione; la catena
  F4 è un ulteriore strato sopra il lineage per-edge.

---

## S. Provenance

- Ogni transizione registra `provenance_refs` (evidence della mutazione).
- `affected_edge_ids` / `obsoleted_edge_ids` identificano le entità KG mutate.
- Canale autorizzato unico: Candidate → Validation → KAE → authorized_write →
  KnowledgeGraph → Consolidation → Evolution → ledger (nessun bypass).

---

## T. Confronto con F3

- F3 = autorità semantica (consolidamento/obsolescenza guidato da KnowledgeState),
  pipeline per-candidato.
- F4 = strato trasversale di **stato-evoluzione**: versione cognitiva AEON(t),
  ledger append-only persistito, continuità, replay, idempotenza, API read-only.
- F4 NON riscrive la semantica: registra le transizioni delle stesse mutazioni F3
  e ne garantisce tracciabilità/verificabilità. F3 invariants INV-01..18 invariati.

---

## U. Comandi usati

- Test: `cd backend && .venv/bin/python -m pytest tests/test_f4_evolution_state_transition.py -q`
- Suite: `.venv/bin/python -m pytest tests/ -q --no-cov`
- Server: `.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8099` (log `/tmp/f4_server.log`)
- E2E: `curl -s http://127.0.0.1:8099/api/v1/knowledge/evolution/{state,history,continuity,replay}`
- Snapshot/restore: `cp state.json recovery/development/F4/snapshots/pre_state.json` /
  `cp ../recovery/phase4/baseline/state.json.baseline_live state.json`
- Hashes: `shasum -a 256 backend/core/*.py` vs `fase518.PROTECTED_FILES_BASELINE`.

---

## V. Final verdict

F4 **COMPLETATO e VERIFICATO**: modello AEON(t)→AEON(t+1) implementato su codice
reale, ledger persistito append-only, versione cognitiva deterministica e stabile
save/restore, continuità senza gap, idempotenza, replay, crash/recovery, API
read-only, nessun bypass del canale autorizzato, INV-01..18 invariati.
**2609 test PASS** (2583 F3 + 26 F4). Baseline restored (sha256 `28a4dc2eadffd6f0`),
integrità fase518 verificata, server fermato.

---

## W. Commit / Deliverables status

Nessun commit richiesto. Deliverables su `recovery/development/F4/`. Baseline
`backend/state.json` invariato (sha256 `28a4dc2eadffd6f0`).

---

## X. Verifiche obbligatorie master prompt (riepilogo)

- Chain SOURCE→…→KAE→KG→KnowledgeState→Consolidation→Evolution→AEON(t+1): verificata (§L).
- 25 test obbligatori: PASS (§I).
- INV-01..18: PASS (§J).
- Crash simulation (before/mid/restart/recovery/replay): PASS (§P, test 18..21).
- Recovery NON mappa a VALID EMPTY STATE: PASS (test 21).
- Snapshot pre/post SHA-256+manifest: PASS (§M).
- API evolution READ-ONLY: PASS (§H, test 25).
- Mutazioni SOLO canale autorizzato: PASS (§E).
- Background workers stessa pipeline sync: nessun worker parallelo F4 aggiunto.

---

## Y. Metrica

- Suite completa: `2609 passed, 2 skipped, 2 xfailed, 86.78s`.
- 26 test F4 nuovi (25 categorie + idempotenza guided).
- Runtime: 2 transizioni reali (consolidate + obsolete), 1 blocked (nessuna
  transizione), restart survival con versione identica, replay REPLAYABLE.
- Diff runtime versione: `af9afc19 → 89ecfccc → bcc05a52`.

---

## Z. Files modificati e hash finali

| File | Hash (sha256) |
|---|---|
| `backend/core/evolution_history.py` | `de7a93d33a4b0685` (NUOVO) |
| `backend/core/knowledge_acquisition_engine.py` | `33021aa791d1fb40` |
| `backend/core/persistence.py` | `d3d092809ba5cc83` |
| `backend/core/state_manager.py` | (non protetto) |
| `backend/api/routes/knowledge.py` | (non protetto) |
| `backend/core/fase516.py` | (non protetto) |
| `backend/core/fase518.py` | (non protetto) |

`RepositoryIntegrityAudit` PASS con i valori sopra (protected_files_modified: []).

---

## AA. STOP

**F4 TERMINATO.** Baseline restored e verificato, server STOP, report completo.
**NON avviare F5.** Fine del percorso F1→F4.
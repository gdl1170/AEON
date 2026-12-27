# F4 — Evolution & State Transition: Design

Baseline chiusa: F1 (contradiction) / F2 (confidence) / F3 (consolidation +
obsolescence) PASS. Obiettivo F4: rendere **identificabili, tracciabili,
persistibili e verificabili** le transizioni AEON(t) → AEON(t+1) della catena
di conoscenza, senza nuova architettura parallela e senza bypass del percorso
autorizzato.

---

## 1. Gap analysis (dati reali, verificati sul repo)

### 1.1 Strutture di evoluzione/lineage ESISTENTI (da riusare, non duplicare)

| Struttura | Dove | Persistita? | Scopo |
|---|---|---|---|
| `cognitive_engine.evolution_history` | `cognitive_engine.py:82,536` | sì (ultime 300) | snapshot metriche neurali |
| `CognitiveEvolutionObservatory.traces` (`EvolutionTrace`) | `cognitive_evolution_observatory.py:51,172,861` | sì (ultime 5000) | eventi cognitivi generici (concept.created, memory.consolidated...) con before/after_state, MA senza versione di catena e senza continuità prev→resulting |
| `EvolutionEventCollector` | `evolution_event_collector.py:114` | **NO (solo in-memory)** | eventi component-level, non legati alla versione conoscenza |
| `EvolutionController` | `cognitive/evolution_controller.py` | **NO (in-memory)** | orchestrazione |
| `evolutionary_memory.historical_records` | `evolutionary_memory.py` | sì (ring buffer) | record storici generici |
| per-item `evolution_history` | `evolutionary_memory` | sì | lineage del singolo item |
| `SnapshotLineageEngine` (`cognitive_lineage.py`) | `state_manager.py:246` | sì | albero snapshot cognitivi (birth/branch/merge), non conoscenza |
| `memory_of_change` | `memory_of_change.py` | sì | revisioni di belief |
| KG edge `metadata.lineage` | `graph_ingestion.py` (F3) | sì | lineage per-edge (supersedes) |

### 1.2 GAP REALE (documentato, questo è ciò che F4 implementa)

**Non esiste un ledger persistente, unificato, append-only di state-transition
della catena conoscenza** che registri ogni mutazione autorizzata (consolidate /
correct / update / extend / obsolete) con:

- versione cognitiva **deterministica** AEON(t) prima e AEON(t+1) dopo;
- **continuità di versione** verificabile (resulting di un transition == previous
  del successivo);
- **idempotenza** (stesso evento, nessun duplicato);
- **provenance / lineage** riferiti agli edge KG e al candidato;
- **replay** deterministico della catena.

`state_version` in `_meta` è un **journal counter di persistenza** (monotono,
seed da load, `persistence.py:87-99`) — NON una versione cognitiva: non cambia
se cambia la conoscenza e non è derivabile dalla conoscenza.

`KnowledgeState` è un **mirror calcolato, mai persistito** (`knowledge_state.py`)
che deriva dims da profile + candidate_store + KG. F4 lo userà come **input** per
la versione cognitiva (le dims `_n_validated_relations`, `_n_active_relations`,
`_n_obsolete_relations`, `validation`, `consolidation` cambiano con la catena),
ma NON lo duplicherà: resta la rappresentazione mirror di fase 2.

### 1.3 Decisione di design

Aggiungere **un solo modulo nuovo, minimo, non parallelo**:

- `backend/core/evolution_history.py` — `StateTransitionLedger` (append-only,
  persistito come nuova chiave modulo `evolution_history` in state.json) +
  funzione pura `cognitive_version(kg, candidate_store)` (digest deterministico).

Il ledger **non scrive mai sul KG** (rispetta INV-11: nessun `kg.add_node/edge`
in core/*.py fuori da graph_ingestion.py/persistence.py) e **non è un secondo
controllore**: registra SOLO dopo mutazioni avvenute dentro il percorso
autorizzato (validate_candidate / guided_consolidation / guided_obsolete della
KAE). F3 resta l'autorità semantica per lifecycle; F4 è un registro di transizioni.

Niente pipeline parallela, niente `evolution→direct KG write`, niente
`confidence→evolution` da sola, niente `memory→evolution→knowledge`.

---

## 2. Definizione di stato AEON(t)

AEON(t) è la **configurazione completa della catena conoscenza** in un istante t:

```
AEON(t) = {
  knowledge_graph:  edge set (id, src, rel, tgt, confidence, obsolete, rules,
                    metadata.lineage, sources, provenance),
  candidate_store:  candidate set (id, subject, predicate, object, state,
                    confidence, contradictions),
  knowledge_state:  mirror derivato (validation, acquisition, consolidation,
                    validated/active/obsolete relations),
  persistence meta: state_version (journal counter, SEPARATO dalla versione
                    cognitiva),
}
```

- `state.json` (via persistence.py) = **persistenza** della configurazione.
- `cognitive_version(...)` = **versione cognitiva deterministica** AEON(t).
- La versione cognitiva NON è un contatore aggiuntivo arbitrario: è un digest
  content-addressed derivato dalla conoscenza reale → è provabile e replayable.

---

## 3. Contratto State Transition

```
State(t) + EvolutionEvent + [validated cognitive changes via KAE authorized path]
          = State(t+1)
```

Ogni transizione registrata contiene:

| Campo | Tipo | Semantica |
|---|---|---|
| `transition_id` | str (deterministico) | idempotency key = sha1(event_type, trigger, previous_version)[:12] |
| `event_type` | str | `consolidate` \| `correct` \| `update` \| `extend` \| `obsolete` \| `confirm` |
| `trigger` | str | candidate_id o origine della mutazione |
| `previous_version` | str | cognitive_version calcolata PRIMA della mutazione |
| `resulting_version` | str | cognitive_version calcolata DOPO la mutazione |
| `timestamp` | float | momento della registrazione |
| `affected_edge_ids` | list[str] | edge consolidati/creati |
| `obsoleted_edge_ids` | list[str] | edge marcati obsoleti |
| `candidate_id` | str | candidato origine |
| `provenance_refs` | list[str] | provenienza (source/evidence del candidato) |
| `lineage_refs` | list[str] | riferimenti lineage KG (supersedes) |
| `action` | str | azione di guided (da F3) |

Invariante di continuità: `history[i].resulting_version == history[i+1].previous_version`.

Immutabilità: il ledger è **append-only**; correction/obsolescence NON cancellano
la storia (il vecchio stato resta raggiungibile via versione precedente). Nessuna
overwrite distruttivo.

---

## 4. `cognitive_version()` — digest deterministico

Funzione pura, indipendente da orologio/id casuali:

```
cog_version(kg, candidates):
  edges  = sorted( (src_label, rel, tgt_label, obsolete, round(conf,4),
                    sorted(rules), sorted(lineage-summary)) )
  cands  = sorted( (subject, predicate, object, state, round(conf,4)) )
  dims   = KnowledgeStateBuilder.build(...) → (validation, acquisition,
            consolidation, validated, active, obsolete) rounded
  return sha256( json.dumps({edges, cands, dims}) ).hexdigest()[:16]
```

- Determinismo: stessa configurazione → stessa versione.
- Replay: riapplicando la stessa catena di eventi a una config identica si
  ottengono le stesse versioni (test 24).
- `confidence` da sola NON cambia la versione: senza mutazione KG/candidati il
  digest resta identico (test 10).

---

## 5. `StateTransitionLedger` — API

```python
class StateTransitionLedger:
    def __init__(self, max_transitions=5000)      # append-only
    def record(self, *, event_type, trigger, previous_version, resulting_version,
               affected_edge_ids=(), obsoleted_edge_ids=(), candidate_id=None,
               provenance_refs=(), lineage_refs=(), action=None) -> dict
    # idempotente: stesso transition_id → restituisce l'esistente senza duplicare

    def cognitive_version(self, kg, candidates) -> str   # funzione pura esposta

    def history(self, limit=None) -> list[dict]
    def continuity(self) -> dict            # {ok, gaps[], verified}
    def replay(self) -> dict                # {replayable, chain[], versions[]}
    def get_state(self) -> dict             # persist
    def restore(self, state: dict) -> None  # restore
```

Classificazione replay (onesta):

- **REPLAYABLE**: la catena `version → transition → version` è ricostruibile
  integralmente dal ledger (stesse versioni, continuità verificata).
- **PARTIALLY REPLAYABLE**: la ricostruzione *storica completa* del grafo a un t
  passato NON è memorizzata nel ledger (per design: append-only dei deltas);
  è ricostruibile tramite backup state.json (baseline) + snapshot
  `cognitive_lineage` + lineage per-edge F3.
- Documentazione del gap nel report: per replay completo dello stato KG servirebbe
  uno snapshot del KG per versione → NON inventato, dichiarato.

---

## 6. Hook di registrazione (percorso autorizzato, NO doppia registrazione)

La KAE è l'unico write gateway. Registrazione SOLO a livello di orchestrazione
(MAI dentro `_consolidate`, che è chiamato da due path → evitare duplicati):

1. `validate_candidate` → ramo `STATUS_VALIDATED` (dopo `_consolidate` +
   `update_state`) → `event_type="consolidate"`, trigger=candidate_id,
   affected=[edge_id].
2. `guided_consolidation` → dopo il successo (ramo `consolidated`) →
   `event_type=decision.action` (correct/update/extend/confirm), affected +
   obsoleted edge.
3. `guided_obsolete` → ramo `obsoleted` → `event_type="obsolete"`,
   obsoleted=[edge_id].

Guardie: il ledger è **opzionale** (param `evolution_history=None` nel costruttore
KAE, backward-compatible: senza ledger nessun cambiamento di comportamento).
Ogni registrazione è in try/except: un errore di ledger NON deve mai rompere la
mutazione (fail-safe: log + skip).

Nessuna nuova API MUTATING: `consolidate`/`obsolete` esistenti restano le uniche.

---

## 7. Persistence wiring

- `persistence.py` (protetto, hash da aggiornare):
  - `_ALL_MODULE_KEYS` (riga ~229): aggiungere `"evolution_history"`.
  - extractor in `save_state` (`_module_extractors` zona ~840-894): lambda che
    chiama `evolution_history.get_state()`.
  - parametro `evolution_history=None` in `save_state` + `load_state`.
  - blocco restore in `load_state` (zona fine ~2191): `evolution_history.restore(...)`.
- `state_manager.py` (libero):
  - creare `self.evolution_history = StateTransitionLedger()` in `__init__`
    (accanto a `self.lineage`, riga ~246).
  - passare a KAE in `_init_acquisition` (`evolution_history=self.evolution_history`).
  - kwargs a `save_state` e `load_state` in `persist()`/`restore()`.
  - `reset()`: conservare/ricreare coerentemente (ledger append-only: al reset la
    storia rimane quella caricata; nuova istanza senza reset della catena — vedi §9).
- `persistence_safety.validate_schema`: richiede solo `evolutionary_memory` +
  `system_state` → la nuova chiave è tollerata senza modifiche.

---

## 8. API (READ-ONLY, in `api/routes/knowledge.py` — file LIBERO)

| Endpoint | Metodo | Descrizione |
|---|---|---|
| `/api/v1/knowledge/evolution/state` | GET | AEON(t): cognitive_version attuale, dims KnowledgeState, ultimo transition, count |
| `/api/v1/knowledge/evolution/history` | GET | lista transizioni (append-only) |
| `/api/v1/knowledge/evolution/continuity` | GET | verifica continuità di versione {ok, gaps} |
| `/api/v1/knowledge/evolution/replay` | GET | analisi replay {replayable, chain} |

Nessuna admin-API di mutazione arbitraria.

---

## 9. Atomicity / crash / recovery / idempotenza

- **Atomicity**: la mutazione KG avviene SOLO dentro `authorized_write`
  (`safe_add_edge` / `safe_mark_edge_obsolete`). La registrazione del transition
  avviene DOPO il successo della mutazione; se il ledger fallisce → log + skip
  (la mutazione NON viene annullata: la conoscenza è coerente, il ledger è
  osservazionale e ricostruibile dalle versioni). Nessuno stato "parziale" del KG.
- **Idempotenza**: `record()` deduplica via `transition_id` deterministico
  (stesso evento + stessa previous_version → stesso id). Ripetere consolidate/
  obsolete (F3 è già idempotente) non duplica transizioni.
- **Failure/crash simulation** (5 scenari, test 22): prima della mutazione;
  a metà (KG aggiornato, ledger non ancora → ripartenza ricostruisce da
  `cognitive_version` corrente); dopo la registrazione; restart; replay.
- **Recovery** (§ della prompt): CORRUPTED CURRENT STATE + VALID EVOLUTION
  HISTORY → il sistema riparte dalla baseline/backup; il ledger valido è
  conservato; NON interpreta un restore fallito come "VALID EMPTY STATE".

---

## 10. File toccati e hash fase518

Protetti (hash da aggiornare in `fase518.py` PROTECTED_FILES_BASELINE):
- `backend/core/persistence.py` (aggiunta chiave modulo + extractor + restore)
- `backend/core/knowledge_acquisition_engine.py` (hook registrazione, param opzionale)

Liberi:
- `backend/core/evolution_history.py` (NUOVO)
- `backend/core/state_manager.py` (wiring)
- `backend/api/routes/knowledge.py` (endpoint read-only)
- `backend/core/fase516.py` (`_AUTHORITY_FILES`: + evolution_history.py)
- `backend/core/fase518.py` (aggiornare i 2 hash protetti)
- `backend/tests/test_f4_evolution_state_transition.py` (NUOVO)

NON toccati (contratti F1/F2/F3 chiusi): knowledge_state.py, candidate_knowledge.py,
validation_pipeline.py, graph_ingestion.py, consolidation_controller.py.

---

## 11. Test — 25 categorie obbligatorie

Nuovo file `backend/tests/test_f4_evolution_state_transition.py`:

1. `test_state_transition_occurred` — validate+consolidate → ledger con transizione.
2. `test_aeron_t_to_aeron_t_plus_1` — version_prev ≠ version_result (KG mutato).
3. `test_transition_recorded_persistent` — get_state/restore roundtrip.
4. `test_continuity_chain` — result[i] == prev[i+1] su catena multi-transition.
5. `test_event_type_classification` — consolidate/correct/update/extend/obsolete.
6. `test_trigger_provenance_recorded` — candidate_id, source/evidence, lineage_refs.
7. `test_affected_edges_recorded` — edge id create da consolidate.
8. `test_obsoleted_edges_recorded` — edge marcato obsoleto in transition.
9. `test_correction_preserves_history` — correct → vecchio edge non cancellato,
   raggiungibile da versione precedente (immutabilità).
10. `test_confidence_alone_no_transition` — alta confidence senza KAE → nessuna
    transizione, versione invariata.
11. `test_memory_alone_no_transition` — sola memoria/non-KAE → nessuna transizione.
12. `test_no_kae_bypass` — mutazione diretta KG fuori da authorized_write → write-guard
    blocca, nessuna transizione.
13. `test_rejected_candidate_no_transition` — rejected → nessuna transizione.
14. `test_conflicting_candidate_no_transition` — CONTRADICT → nessuna transizione.
15. `test_blocked_action_no_transition` — guided blocked → nessuna mutazione né transizione.
16. `test_idempotent_replay_same_version` — stesso stato+stesso evento → stessa versione.
17. `test_idempotent_no_duplicate_transition` — record() ripetuto → 1 sola entry.
18. `test_restart_survives` — persist+restore → ledger e versioni identici.
19. `test_crash_before_mutation` — nessuna transizione, nessuna mutazione.
20. `test_crash_mid_transaction` — KG mutato senza ledger → cognitive_version attuale
    coerente, replay ricostruisce la versione.
21. `test_recovery_corrupted_state_valid_history` — restore fallito + ledger valido
    → non "VALID EMPTY STATE", storia conservata.
22. `test_replay_classification` — ledger → REPLAYABLE; KG storico → PARTIALLY
    (documentato, senza inventare).
23. `test_atomicity_no_partial_state` — dopo ogni mutazione: KG coerente +
    KnowledgeState coerente + versione derivata.
24. `test_determinism` — due esecuzioni stessa config → stesse versioni.
25. `test_api_read_only_evolution` — 4 endpoint read-only: nessun effetto collaterale,
    nessun write.

Invarianti INV-01..18: PASS senza modifiche. Verifica INV-11 (nessun nuovo
`kg.add_*`/`.add_fact(` in core/*.py — evolution_history.py è read-only sul KG).

---

## 12. Runtime E2E (F4)

1. Boot server → GET `/knowledge/evolution/state` (AEON(t) baseline, version_v).
2. Submit candidate valido (predicate `is_a`/`e_in`, confidence 0.9) → validate →
   consolidato → GET state: version_v2 ≠ v1, history +1 (consolidate).
3. Guided correction (nuovo candidato supersede) → correct → edge old obsoletizzato,
   history +1, continuity ok.
4. Guided obsolete → history +1 (obsolete).
5. Candidate in CONTRADICT → blocked, nessuna transizione.
6. Shutdown server → verifica persist `evolution_history` in state.json.
7. Restart → GET state: versione identica (restart survival), history intatta.
8. Snapshot pre/post + restore baseline finale + verifica hashes + server STOP.

---

## 13. Report

`recovery/development/F4/FINAL_REPORT.md` — sezioni A..AA secondo master prompt.

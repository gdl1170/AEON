# Fix dei limiti — design breve (2026-12-17)

Approvato con "GO" all'ordine proposto: CEI → F-07 → governance F-09.
Nessuna scrittura sul canonical senza GO separato.

## 1. CEI/health a 0 (difetto reale)

**Causa:** `api/routes/observatory.py` costruisce `components` iterando
`state.modules` (chiavi `memory`, `reasoning`, `identity`, …), mentre
`AEONObservatory.compute_cei()` / `compute_health()` documentano e leggono
`knowledge_graph`, `ontology`, `evolutionary_memory`, `reasoning_engine`,
`goal_generator`, `narrative_identity`, `procedural_memory`, `attention`.
Le chiavi attese non arrivano mai → tutte le dimensioni a 0 per costruzione.

**Approcci considerati**
- A. Helper nel route `_collect_component_states(state)` che unisce gli stati
  dei moduli con gli stati dei componenti attesi (per attributo reale dello
  state), più `evolutionary_memory` derivato da `consolidated.items` /
  `ephemeral.items` (la classe è in un file protetto: non si tocca).
- B. Far accettare alias a `AEONObservatory.compute_cei`: accoppia il modello
  ai nomi di `state_manager`, non risolve i componenti assenti da `modules`.
- C. Far esporre `get_state()` ai moduli mancanti: richiede di toccare file
  protetti (`evolutionary_memory.py`).

**Scelta:** A. Il contratto del consumer resta invariato; il contratto è
fissato da un test (`tests/test_observatory_component_contract.py`) che
instrada gli stati reali (stub con la stessa forma) attraverso l'helper e
verifica dimensioni CEI > 0 e metriche health attese.

**Non-goal:** cambiare le formule/pesi del CEI o le soglie di health.

**Esito 2026-12-17:** implementato in `api/routes/observatory.py`; 4 test in
`tests/test_observatory_component_contract.py` verdi; verifica dal vivo in
attesa di riavvio del backend (PID 87022 serve ancora codice vecchio).

## 2. F-07 — misura del retrieval (incremento successivo)

Harness read-only su copia isolata del canonical (opzione B): set etichettato
di query con memorie rilevanti/esche simili, metriche precision@k/recall,
nessuna scrittura canonica. Implementazione dopo il GO sul punto 1.

**Esito 2026-12-17:** `scripts/retrieval_eval.py` + `tests/retrieval_eval_queries.json`
+ `tests/test_retrieval_eval_metrics.py` (4 verdi). Baseline su 25 query
(20 etichettate + 5 fuori corpus): P@5 0.0, R@5 0.0, hit@5 0.0, MRR 0.0,
leakage 1.0, ephemeral share 1.0; canonical sha256 invariato. F-07 poi **FIXED**
lo stesso 2026-12-17 (owner GO "go"): merge per punteggio + supporto lessicale
IDF opzionale via `query_text` + gate di rilevanza in
`core/evolutionary_memory.py` (protetto, ri-certificato
`c02dbe80ffd88e5b` → `74d12d5c8be14ac6`), domanda inoltrata da
`retrieval_stage`/`cognitive_router`; post-fix P@5 0.15, R@5 0.3833, hit@5
0.50, MRR 0.475, leakage OOC 0.0, ephemeral share 0.0; dettaglio in
`docs/evaluation/retrieval_evaluation.md`. Difetto
collaterale reale trovato e corretto: indice consolidato non ricostruito al
restore (F-14, `core/state_manager.py`, test 2 verdi).

## 3. F-09 — governance del writer vivo (incremento successivo)

Proposta di rendere deterministiche le gate pinned sul canonical: separare
baseline hash dal file vivo o spendere il writer durante i test. Richiede
decisione owner prima di toccare le gate.

**Esito 2026-12-17:** proposta scritta in
`docs/superpowers/specs/2026-12-17-f09-canonical-governance-proposal.md`
(misura del writer vivo, tre politiche in conflitto, 3 opzioni, 3 decisioni
owner D1–D3). Nessuna modifica a gate o Makefile; attesa GO.

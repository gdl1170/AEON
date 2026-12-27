# POST-F5 MASTER AUDIT — REPORT & BASELINE ARCHITETTURALE DEFINITIVA

Sistema: **AEON** · Audit: **POST-F5 (F1→F5 integrato)** · Master prompt: **47 sezioni**

Data: 15 agosto 2026 · Verdetto: **PASS**

---

## A. Objective

Verifica architetturale definitiva post-F5: che F1→F5 formino **un'unica catena
cognitiva coerente**, senza bypass, autorità concorrenti o rappresentazioni
duplicate della conoscenza. Catena canonica verificata end-to-end:

```
SOURCES → ACQUISITION → INFORMATION → COGNITIVE PROCESSING → CANDIDATE
→ VALIDATION → KAE → AUTHORIZED WRITE → KG → KNOWLEDGE STATE
→ CONSOLIDATION → MEMORY → EVOLUTION → AEON(t+1)
```

con ramo secondario

```
MEMORY → RETRIEVAL → COGNITIVE REACTIVATION → CANDIDATE → VALIDATION → KAE
```

**MEMORY ≠ KNOWLEDGE** (INV-F5-01): la memoria cambia stato mnestico e può
ri-entrare nella catena SOLO come candidato; la conoscenza nasce solo dentro
la catena canonica del Knowledge Acquisition Engine.

---

## B. Certified Baseline

| Artefatto | Hash sha256 | Stato |
|---|---|---|
| `backend/state.json` | `28a4dc2eadffd6f0` | verificato pre-test e ripristinato post-test |
| `backend/state.json.manifest` | `11de6092fdaa89e7` | verificato pre-test e ripristinato post-test |
| Server | nessun uvicorn su porta 8000 | verificato |
| Full suite | `2656 passed / 2 skipped / 2 xfailed` | rieseguito e coincidente |
| fase516 | `3 chain=True, unsafe=0, unknown=0, coverage 100%`, decision `READY_FOR_CUTOVER` | rieseguito e coincidente |
| fase518 | `integrity_pass=True, protected_files_modified=[]`, decision `READY_FOR_PUBLICATION` | rieseguito e coincidente |

Unica sorgente restore: `recovery/phase4/baseline/state.json.baseline_live`
+ `state.json.manifest.baseline_live`.

> **Nota di apertura sessione**: all'avvio il server uvicorn era in esecuzione
> (PID 65908, avviato 12:01) e `state.json` era già stato riscritto dal boot
> fino a state_version 29 (hash `d2872d64…`, 45 candidati, chiavi F5 presenti).
> Procedura applicata come da §38: snapshot dello stato corrente →
> stop server → restore baseline certificata → test → runtime → restore finale.
> Lo snapshot dello stato pre-restore è conservato in
> `recovery/development/AUDIT/evidence/state.pre_restore.v29.json`.

---

## C. Catena cognitiva F1→F5 — mappatura a moduli e test reali

| Stadio | Modulo reale | Ruolo | Test |
|---|---|---|---|
| 1. Candidate | `core/candidate_knowledge.py` | CandidateKnowledgeStore, stati pending/validated/rejected/conflicting/obsolete, `SOURCE_RELIABILITY` (`llm_answer:0.5` guard) | test_candidate_flow, test_candidate_revalidation_safe |
| 2. Validation | `core/validation_pipeline.py` | unica autorità di validazione | test_f1_contradiction |
| 3. KAE | `core/knowledge_acquisition_engine.py` (1529 righe) | **unico gateway di scrittura** KG; `authorized_write()`; `_consolidate` (:738) | test_f3_consolidation_obsolescence |
| 4. KG | `core/enhanced_knowledge_graph.py` + `core/graph_ingestion.py` | `safe_add_node/edge/fact/mark_edge_obsolete`; write guard `_check_write` fail-closed | test_write_invariant, test_phase2_persistence_safety |
| 5. KnowledgeState | `core/knowledge_state.py` | specchio read-only (KnowledgeProfile+Candidates+KG verified) | test_cognitive_state_pipeline |
| 6. Consolidation | `core/consolidation_controller.py` (F3) | decisioni read-only (GuidedConsolidation/Obsolescence) | test_f3, test_fase53/54 |
| 7. Memory | `core/evolutionary_memory.py`, CMC `core/cmc_engine.py` | stati mnestici; mai scrittura KG | test_cmc |
| 8. Evolution | `core/evolution_history.py` (F4) | ledger append-only, `cognitive_version` digest deterministico | test_f4_evolution_state_transition |
| 9. Memory lifecycle | `core/memory_maturation.py` + `core/cognitive_reactivation.py` (F5) | stati CREATED→…→ARCHIVED osservabili; memoria→candidato mai→KG | test_f5_memory_maturation |
| 10. Confidenza | `core/confidence_model.py` (F2) | `CONFIDENCE_CONTRACT`: confidence ≠ validation/verified/knowledge | test_f2_confidence_semantics |
| 11. Contraddizioni | `core/contradiction_classifier.py` (F1) | tassonomia read-only | test_f1_contradiction |

---

## D. Invarianti — verifica reale

Gruppo invarianti e sicurezza rieseguito su baseline: **125 passed, 1 skipped**
(`test_write_invariant`, `test_core_layers_invariants`, `test_phase3_invariants`,
`test_phase4_invariants`, `test_no_silent_except`,
`test_learning_response_separation`, `test_capability_requires_validation`,
`test_phase2_persistence_safety`, `test_cognitive_pipeline_audit`).

- **INV-10/INV-11 (scritture KG)**: ogni mutazione del KG condiviso passa per
  `authorized_write()` (KAE o percorso restore) oppure è **fail-closed**
  (`PermissionError`). Nessuna scrittura non guardata raggiungibile a runtime.
- **INV-F5-01 (MEMORY ≠ KNOWLEDGE)**: nessun percorso memoria→KG/verified/
  KnowledgeState/AEON(t+1) fuori dalla catena canonica.
- **INV-F5-02 (MATURATION OBSERVABLE)**: ogni transizione con provenance/
  lineage/timestamp; `continuity()` ok; nulla perso.
- **Single representation (§17)**: EnhancedKnowledgeGraph è l'UNICO store di
  conoscenza semantica; tutti gli altri oggetti "knowledge" (KnowledgeObject,
  KnowledgeProfile, KnowledgeState, SemanticGraph, ConceptSpace, WorldModel,
  KACFKnowledgeItem) sono **viste derivate, layer di memoria, grafi
  linguistico-cognitivi o record di staging** — non store concorrenti.

---

## E. Autorità — fase516 / fase518 (rieseguite)

### fase516 (FinalAuthorityGate) — `evidence/fase516_authority.rerun.log`

```
knowledge_chain_complete: True
memory_chain_complete   : True
kg_chain_complete       : True
unsafe_paths            : 0
unknown_paths           : 0
coverage_percent        : 100.0
decision                : READY_FOR_CUTOVER
```

### fase518 (RepositoryIntegrityAudit) — `evidence/fase518_integrity.rerun.log`

```
integrity_pass          : True
protected_files_modified: [] (11/11 hash coincidenti)
feature_flags_off       : True
routers_legacy          : True (LEGACY, flag OFF default)
no_pilot / no_shadow / no_rollout : True
no_direct_writes        : True
unsafe_paths            : 0
unknown_paths           : 0
checklist               : 18 / 18
decision                : READY_FOR_PUBLICATION
```

Ruff su file F5 (fase510/514/515/516/517/518 + test): **All checks passed!**

---

## F. Suite di fase F1→F5

| Gruppo | Test | Esito |
|---|---|---|
| F1–F5 (fase test) | `test_f1_contradiction`, `test_f2_confidence_semantics`, `test_f3_consolidation_obsolescence`, `test_f4_evolution_state_transition`, `test_f5_memory_maturation` | **155 passed** |
| fase516+fase518 | `test_fase516_final_authority_audit`, `test_fase518_release_candidate` | **211 passed** |
| Invarianti/sicurezza | write_invariant, core_layers, phase3/4, no_silent_except, persistence_safety, etc. | **125 passed, 1 skipped** |

---

## G. Anti-pattern e confine memoria→conoscenza (audit indipendente)

Scansione completa dei pattern vietati su tutto `core/` e `api/`:

| Pattern vietato | Esito |
|---|---|
| INPUT→LLM→RAG→KNOWLEDGE | **ASSENTE** — il percorso `/ask` è read-only sul KG; le risposte non diventano mai conoscenza (no self-reinforcement) |
| MEMORY→KNOWLEDGE/KG | **ASSENTE** — `cognitive_reactivation` produce solo candidati pendenti via `kae.submit_candidate`; `memory_maturation` è read-only sul KG (dichiarato nel docstring e verificato) |
| CONFIDENCE→KNOWLEDGE | **ASSENTE** — `confidence_model.py` applica il CONFIDENCE_CONTRACT; nessun `if confidence > X: verified=True` verso il KG |
| RETRIEVAL→KNOWLEDGE | **ASSENTE** — retrieval read-only |
| WORKER→KG | **ASSENTE** — unico thread background `aeon-persist` serializza stato, non muta KG |
| API→KG bypass KAE | **ASSENTE** — ogni mutazione KG degli endpoint attivi passa per `_sm.acquisition.ingest_*`/`submit_candidate`/`validate_candidate` |

**Punti critici verificati e classificati:**

1. **`cognitive_learning_controller._handle_conflict` / `_update_ontology`**
   (righe ~350 e ~435): ramo `_kg_router.write_edge/write_node` senza wrapper
   `authorized_write()`. Verdetto: **fail-closed + dead in runtime**. Il runtime
   inietta sempre `acquisition=self.acquisition` (state_manager.py:886), quindi
   viene usato `ingest_edge/ingest_node` (KAE). Il ramo fallback si attiverebbe
   solo con KAE non cablato; anche allora `safe_add_*` → `is_write_authorized()`
   False → `PermissionError` → catturato da `log_silent_error`. Nessuna
   scrittura raggiungibile fuori autorizzazione in alcuna modalità.
2. **`api/routes.py` (4591 righe)**: file **dead code**. `main.py:12` importa
   `from api.routes import router` che risolve al **pacchetto**
   `api/routes/__init__.py` (40+ router modulari + `legacy_router` da
   `api/_routes_legacy.py` con `include_in_schema=False`). Le chiamate dirette
   `knowledge_graph.add_node/add_edge` (righe 3725/3742/3780/3787) sono
   irraggiungibili; se mai eseguite, il guard del KG alzerebbe PermissionError.
3. **`evolutionary_memory.py:380,458`**: definisce una classe `KnowledgeGraph`
   **locale** (dict-based, privata) non correlata a `EnhancedKnowledgeGraph` —
   contabilità interna della memoria, mai il KG condiviso; le vecchie scritture
   sono ritirate (commento a riga 557).
4. **MemoryPromotionRouter / CMC consolidation router**: gate sempre-allow in
   LEGACY (flag OFF default), agiscono solo sulla **memoria**, mai sul KG; le
   evidence setter sono chiamate solo nei test.

---

## H. Suite completa (regressioni)

`pytest -q --no-cov` (repo completo) rieseguito su baseline: **`2656 passed,
2 skipped, 2 xfailed`** in 89.94s — **coincidente con la baseline certificata
post-F5**. (Nota: il boot dei test incrementa lo state_version di state.json
da 10 → ~12; dopo ogni run la baseline è stata ripristinata.)

---

## I. Runtime E2E (§29/§30) — rieseguito live

1. **Boot server** (`uvicorn main:app`, porta 8000): `/health` OK in 3s;
   boot riscrive `state.json` con `cmc.maturation` + `evolution_history`
   (comportamento F5 documentato).
2. **SOURCE→INFORMATION→MEMORY**: `/api/v1/memory/store` → entry
   `ac5df7c5791c` (semantic, activation `strong`, source reliability 0.74).
3. **RETRIEVAL→REACTIVATION→CANDIDATE**: `/api/v1/memory/reactivation/candidate`
   → candidato **rifiutato al gate canonico** (nessun KG write, 0 edge);
   il confine memoria→conoscenza regge anche con confidence mnestica bassa.
4. **KNOWLEDGE solo via catena canonica**: submit candidato
   `Pandas is_a libreria Python` (`344a94214b0a`, source `file:doc.py`,
   extraction_confidence 0.9, confidence 0.5975) → validate →
   **validated** → consolidato → edge `Pandas -is_a-> libreria Python` nel KG
   (13→15 nodi, 10→11 edge) con rule `validated:344a94214b0a`.
5. **Persistenza**: edge consolidato scritto in `state.json` (state_version 15).
6. **RESTART (RUN→WRITE→SAVE→STOP→RESTART→VERIFY)**: dopo stop/restart l'edge
   `Pandas -is_a-> libreria Python` con rule `validated:344a94214b0a` è
   **ripristinato** (15 nodi/11 edge); candidato resta `validated`.
7. **Maturazione osservabile**: ledger con record `creation→active`
   (provenance, lineage_ref, timestamp, confidence_delta); `continuity(): ok`.

## J. Failure / Recovery (§31)

- **Test**: `test_phase2_persistence_safety` 33 passed (restore corrotto sicuro).
- **Live**: `state.json` corrotto artificialmente → `inspect_state` →
  `StateOutcome.CORRUPTED` ("no valid JSON document found") → restore →
  `StateOutcome.VALID`. Fail-closed, mai state vuoto da recovery fallita.

## K. Snapshot / Restore (§32)

- Snapshot pre-E2E (`state.pre_e2e.json`), post-E2E (`state.post_e2e.json`) e
  stato pre-restore v29 conservati in `recovery/development/AUDIT/evidence/`.
- **Restore finale**: baseline certificata ripristinata e verificata byte-exact:
  `state.json = 28a4dc2eadffd6f0`, `manifest = 11de6092fdaa89e7`,
  state_version 10, memoria 0 entry, KG 13/10; server **STOPPED**.

## L. Performance / Architettura (§33)

Nessun vector DB / ANN / embedding service / LLM / RAG introdotto o dipendente.
Scritture KG solo tramite `authorized_write()`; maturazione e reactivation sono
derive O(1)/liste in-memory. Fase516/fase518 invariati.

---

## M. Identity & Documentazione (§4/§39)

- **Nessun fraintendimento**: README.md (:3, :161-163), `architettura-aeon.md`
  (:5) e locale frontend (en/it.ts :577, :587) dichiarano esplicitamente AEON
  **non** è un LLM, chatbot, wrapper chatbot o RAG. Descrizione canonica
  adottata: "Sistema cognitivo artificiale evolutivo composto da componenti
  computazionali, reti neurali, moduli cognitivi e sistemi di memoria
  cooperanti."
- `/identity/state` e `/capabilities` pubblicano identità e capacità coerenti
  (entità cognitiva evolutiva, 19 capability, knowledge matrix).
- Sorgente `llm_answer` mappata a reliability 0.5 (guard di self-reinforcement).

---

## N. Rischi / Limitazioni residue (non bloccanti)

- I feature flag di autorità (KG/memory/upload) sono **OFF** di default e le
  relative evidence setter sono alimentate solo dai test: in modalità KNOWLEDGE
  il gate bloccherebbe tutto (fail-closed), ma l'attivazione è una decisione
  rollout futura (F6+), non un difetto.
- `api/routes.py` monolitico è dead code non ancora rimosso dal filesystem
  (rimozione già documentata in `recovery/phase4/reports/11_LEGACY_REMOVAL.md`);
  `state.json.manifest.json` (journal sidecar) cresce come log append-only.

---

## O. Verdict

**POST-F5 MASTER AUDIT: PASS.**

- Catena F1→F5 integra e coerente; unico gateway di scrittura KG = KAE.
- 0 bypass raggiungibili (memory/confidence/retrieval/worker/API → KG).
- Single representation rispettata; identità corretta (non-LLM).
- Suite: full `2656/2/2`, F1–F5 `155`, fase516/518 `211`, invarianti `125`.
- fase516 `READY_FOR_CUTOVER`; fase518 `READY_FOR_PUBLICATION`.
- Runtime E2E + restart + recovery + snapshot/restore: **PASS**.
- Baseline ripristinata e verificata; server fermato.

**STOP — nessuna F6.**
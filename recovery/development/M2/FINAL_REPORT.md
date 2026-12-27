# M2 — FINAL_REPORT.md

## COGNITIVE SEMANTICS — REPORT FINALE

> Milestone M2 completata. Baseline ripristinata e verificata.
> File: `backend/core/evolution_history.py` (fix G1),
> `backend/tests/test_m2_cognitive_semantics.py` (nuovo),
> `recovery/development/M2/{01..06}*.md` (creati), Constitution §17.

---

## A. Scopo della milestone

Definire, verificare e rendere esplicita la **semantica** dei concetti
fondamentali di AEON (Information, CognitiveObject, Candidate, Evidence,
Validation, Knowledge, KnowledgeState, Memory, CognitiveState,
EvolutionState, Provenance, Lineage), ancorandoli al codice reale e
correggendo i gap che violavano la semantica dichiarata — senza aprire
F1–F5, senza nuove authority, senza bypass.

## B. Baseline di partenza (verificata)

| Campo | Valore |
|---|---|
| state.json sha256 | `28a4dc2eadffd6f0…` |
| state.json.manifest sha256 | `11de6092fdaa89e7…` |
| schema_version | 2 |
| state_version | 10 |
| KG nodes / edges | 13 / 10 |
| candidates | 44 |
| memory (consolidated/ephemeral) | 0 / 0 |
| evolution_history | assente (come da baseline) |
| server | STOPPED, porte libere |

## C. Ciclo eseguito

`AUDIT → MODEL → GAP ANALYSIS → DESIGN → IMPLEMENT → TEST → RUNTIME →
SNAPSHOT → RESTORE → AUDIT → REPORT → STOP` (step 1–25 del Master Prompt).

## D. Audit (STEP 1-2)

- 12 concetti mappati a file/classe/writer/reader/persistenza/API/test
  (01_AUDIT.md).
- 2 subagent esplorativi + verifiche dirette sulle strutture chiave.
- Scoperte: nessuna classe unica `Information`; 6+ rappresentazioni di
  cognitive object (2 `CognitiveObject` incompatibili in aeon_core);
  `CandidateKnowledge` canonico; `ValidationResult` canonico; `KnowledgeState`
  read-only; ledger F4 esistente ma **non persistito incrementalmente**;
  memory F5 canonica; evidence graph non persistito; naming collision
  `KnowledgeState`/`CognitiveKnowledgeState` e `evolution_history`.

## E. Semantic Model (STEP 3)

Formalizzato in 02_SEMANTIC_MODEL.md: distinzioni semantiche verificate
contro il codice, sinossi concetto → rappresentazione canonica → authority.
Nessuna nuova classe introdotta; il modello si ancora a
`core/cognitive/typing.py` (classificazione cognitiva additiva già esistente).

## F. Representation Matrix (STEP 2)

03_REPRESENTATION_MATRIX.md: mappa di tutte le strutture per concetto con
giudizio (canonica / vista derivata / duplicato / legacy / dead). Nessuna
eliminazione in M2; i duplicati sono registrati per migrazione futura.

## G. Authority / Transition Matrix (STEP 4)

04_AUTHORITY_MATRIX.md: transizioni `FROM → TO | AUTHORIZED | CONDITION`
per INFORMATION, CANDIDATE, VALIDATION, KNOWLEDGE, MEMORY, STATO,
PERSISTENZA + tabella delle transizioni vietate. Verificata contro il
codice; KAE unico gateway di scrittura KG.

## H. Gap Analysis (STEP 5)

05_GAP_ANALYSIS.md: 8 gap (1 CRITICAL, 1 HIGH, 2 MEDIUM, 4 LOW).

| Gap | Classe | Decisione |
|---|---|---|
| G1 persistenza evolution_history | CRITICAL | **FIX implementato** |
| G2 CognitiveObject duplicato | HIGH | documento (futuro work) |
| G3 validation_history non persistito | MEDIUM | documento |
| G4 knowledge_object_store vuoto | MEDIUM | documento |
| G5 evidence graph non persistito | LOW | documento |
| G6 naming KnowledgeState | LOW | documento |
| G7 naming evolution_history | LOW | documento |
| G8 mark_verified senza callers | LOW | nessuno (by design) |

## I. Design (STEP 6)

06_DESIGN.md: un solo fix di codice necessario (G1) + test M2 + documenti.
Decisione architetturale: nessuna nuova classe; semantica resa verificabile
dal test suite.

## J. Implementazione (STEP 7)

Fix G1 in `core/evolution_history.py`:

```python
def _mark_dirty(module_key):          # pattern KAE/CMC
    from core.persistence import mark_dirty
    mark_dirty(module_key)
    from core.state_manager import get_state
    get_state().mark_module_dirty(module_key)

# in StateTransitionLedger.record(), dopo l'append:
_mark_dirty("evolution_history")
```

Effetto: ogni transizione F4 (validate/consolidate/obsolete) è persistita
al save incrementale successivo, non solo al full-save 30s. L'idempotenza
del ledger (return early su transition_id già visto) evita dirty ridondanti.
Nessuna nuova authority; `authorized_write`/`is_write_authorized` intatti.

## K. Test M2 (STEP 8)

`backend/tests/test_m2_cognitive_semantics.py` — 14 test, 10 categorie:

| ID | Verifica | Esito |
|---|---|---|
| T1 | record marca evolution_history dirty | PASS |
| T2 | idempotenza: record duplicato non re-marca | PASS |
| T3 | ledger sopravvive a full-save + restore | PASS |
| T4 | KnowledgeStateBuilder read-only (nessun mutator) | PASS |
| T5 | consolidation_write_allowed puro (deny senza catena completa) | PASS |
| T6 | build KnowledgeState non muta engine | PASS |
| T7 | catena autorità: candidate validated → KAE → KG con rules | PASS |
| T8 | memory reactivation → candidate, mai knowledge | PASS |
| T9 | evidence ≠ confidence (TruthValue, ConfidenceVector) | PASS |
| T10 | pipeline promotion (CognitiveArtifactType) | PASS |
| T11 | anti-bypass: memoria non scrive knowledge_graph | PASS |
| T12 | anti-bypass: KG write solo da moduli autorizzati | PASS |

## L. Anti-bypass statico (STEP 9)

- `mark_dirty("knowledge_graph")` compare solo in KAE, kg_authority_router,
  semantic_learning_layer (testato).
- Nessun modulo `memory*` scrive knowledge_graph.
- `verified=True` non impostato da memoria.
- KnowledgeState mai mutato dai caller.

## M. Verifica (STEP 10)

| Suita | Esito |
|---|---|
| Test M2 | 14 passed |
| F1–F5 + invarianti + M2 | 235 passed |
| Full suite | **2670 passed, 2 skipped, 2 xfailed** (baseline 2656) |
| fase516 + fase518 + invarianti + audit | 267 passed |
| ruff (core/evolution_history.py, test M2) | clean |

Nota: la full suite include `tests/test_benchmark.py::test_persistence_roundtrip`
che scrive su `SAVE_PATH` reale (preesistente, non M2). Lo state.json è stato
quindi ripristinato dalla baseline certificata a fine ciclo (STEP 13) — il
comportamento non è introdotto da M2 ed è registrato per futura correzione.

## N. Runtime E2E (STEP 11)

- Backend avviato (uvicorn, porta 8000), frontend (next dev, porta 3000).
- Verifica read: candidates 44, evolution state (KnowledgeStateBuilder),
  lineage (10 active) — tutti coerenti con la baseline.
- Ciclo scritto canonico: `POST /api/v1/knowledge/candidates` → validate →
  consolidate. Candidato low-confidence rifiutato (0.40 < 0.55, corretto);
  candidato ad alta confidence validato (0.64 ≥ 0.55) e consolidato nel KG
  con una transizione F4 nel ledger.
- **Fix G1 verificato end-to-end**: dopo lo shutdown, `state.json` conteneva
  `evolution_history` con la transizione persistita (save incrementale, non
  solo full-save). Prima del fix la transizione non compariva su disco.
- Shutdown ordinato: backend (TERM, graceful) poi frontend. Porte libere.

## O. Snapshot (STEP 12)

`recovery/development/M2/live_snapshot/`:
- `state.post_m2_e2e.json` (hash `ee57d42438213e13…`, state_version 16,
  1 transizione, KG 15/11, candidates 46 — coerente con le 2 scritture E2E)
- `state.post_m2_e2e.manifest`
- `state.post_m2_e2e.manifest.json`

## P. Restore (STEP 13)

Baseline ripristinata da `recovery/phase4/baseline/` (byte-exact):
`28a4dc2eadffd6f0` / `11de6092fdaa89e7`, schema_version 2,
state_version 10, KG 13/10, candidates 44, memory 0/0,
evolution_history assente.

## Q. Post-restore audit (STEP 14)

- Hash state.json + manifest = baseline certificata.
- Protected artifacts (3 PHASE1_RECOVERY_ARTIFACT) hash OK.
- Conteggi KG/candidates/memory = baseline_counts.json.
- server STOPPED, porte libere.

## R. Documentazione (STEP 19-20)

- `docs/AEON_ARCHITECTURE_CONSTITUTION.md` §17 (M2 COGNITIVE SEMANTICS).
- `recovery/development/M2/` (01–06 + FINAL_REPORT).
- Aggiornamento `docs/architettura-aeon.md` e `README.md` non richiesto
  funzionalmente (nessuna nuova API; fix interno); rimandato se necessario
  alla prossima milestone.

## S. Gap residui (futuro work, registrati)

G2 (CognitiveObject duplicato/incompatibile), G3 (validation_history
persistito), G4 (knowledge_object_store vuoto), G5 (evidence graph
persistito), G6/G7 (naming). Nessuno impatta l'integrità della baseline
o la catena di autorità.

## T. Scope check

- ✅ F1–F5 non riaperti.
- ✅ Nessuna nuova authority; KAE unico gateway KG.
- ✅ Nessun bypass introdotto.
- ✅ Nessuna nuova classe per concetti già rappresentati.
- ✅ Memory F5 invariata (reactivation → candidate).
- ✅ KnowledgeState rimasto read-only.
- ✅ Provenance/Lineage invariati.
- ✅ Nessun feature creep (no performance/UI/web/LLM/RAG/reasoning).

## U. VERDICT

```text
VERDICT: PASS

Milestone M2 — COGNITIVE SEMANTICS completata.

Semantica dei 12 concetti formalizzata e verificata contro il codice reale
(01-06). Un gap CRITICAL (persistenza del ledger F4) corretto e verificato
end-to-end (G1). Nessun nuovo modulo di scrittura. Nessun bypass.
14 test M2 + 2670 test full suite + fase516 + fase518 + invarianti verdi.
Runtime E2E completato con shutdown ordinato e persistenza del ledger
verificata. Baseline certificata ripristinata byte-exact e ri-verificata.

Stato finale:
  state 28a4dc2eadffd6f0 / manifest 11de6092fdaa89e7
  schema_version 2, state_version 10, KG 13/10, candidates 44, memory 0/0
  server STOPPED.
```
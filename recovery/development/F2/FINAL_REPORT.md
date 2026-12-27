# F2 — CONFIDENCE SEMANTICS + OBSERVABILITY — FINAL REPORT

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md (congelata)
Predecessor: F1 (recovery/development/01_F1_CONTRADICTION.md)
Contratto: INV-01 … INV-18 (nessun invariant modificato)
Terminazione: IMPLEMENT → TEST → RUNTIME → SNAPSHOT → RESTORE → REPORT → STOP

---

## 1. Objective

Rendere formalmente e operativamente distinguibili, nel sistema AEON:

- **CONFIDENCE** (punteggio dinamico 0..1 di supporto delle evidenze)
- **EVIDENCE STRENGTH** (independent_sources / evidence list / provenance count)
- **SOURCE RELIABILITY** (classe statica della sorgente)
- **VALIDATION STATUS** (esito pipeline: pending/validated/rejected/conflicting/obsolete)
- **CONTRADICTION STATUS** (classificazioni CONTRADICT/CORRECT/EXTEND/...)
- **KNOWLEDGE STATE** (stato consolidato nel KG)

Contratto verificato dal codice reale (non assunto):

- confidence ≠ validation (`candidate.state`)
- confidence ≠ verified (solo il percorso KAE produce verifica)
- confidence ≠ knowledge (il KG si scrive solo in `authorized_write`)
- confidence ≠ provenance (source/evidence/provenance sono campi separati)
- confidence alta da sola **non crea conoscenza, non imposta verified, non scrive KG**

## 2. Existing semantics (stato pre-F2)

La baseline già distingueva i concetti a livello dati, ma senza vista osservabile:

- `core/confidence_model.py` (pre-F2): `CONFIDENCE_CONTRACT`, `CONFIDENCE_BANDS`,
  `confidence_band()`, `ConfidenceModel.compute(...)` — presenti ma **non esposti**
  e senza vista composita per candidate.
- `core/candidate_knowledge.py`: `CandidateKnowledge` con `confidence`,
  `extraction_confidence`, `independent_sources`, `provenance`, `evidence`,
  `contradictions`, stati `STATE_PENDING/VALIDATED/REJECTED/CONFLICTING/OBSOLETE`,
  `SOURCE_RELIABILITY` (document 0.9, knowledge_graph 0.9, user_statement 0.7,
  reasoning 0.6, feedback 0.6, llm_answer 0.5, default 0.5), `source_reliability()`.
- `core/validation_pipeline.py`, `core/contradiction_classifier.py`,
  `core/knowledge_state.py`, `core/enhanced_knowledge_graph.py`,
  `core/graph_ingestion.py` — pipeline canonica Candidate → Validation → KAE → KG.

## 3. Changes

1. `core/confidence_model.py` — **ESTENSIONE**:
   - `ConfidenceSemantics` dataclass read-only: confidence, confidence_band,
     source_reliability, extraction_confidence, independent_sources,
     evidence_strength (evidence_count + independent_sources +
     independent_sources_factor), validation_status, contradiction_state,
     provenance_count, knowledge_state, timestamp; metodo `to_dict()`.
   - `ConfidenceModel.semantics(...)` — compone la vista completa (read-only).
2. `core/knowledge_acquisition_engine.py` — **ESTENSIONE** (nessuna mutazione):
   - `confidence_contract()` → dict contratto.
   - `candidate_semantics(candidate_id)` → vista osservabile completa.
   - helper read-only: `_contradiction_state(candidate)`,
     `_candidate_knowledge_state_hint(candidate)` (consolidated/validated/
     conflicting/rejected/obsolete/pending).
   - housekeeping: import `STATE_OBSOLETE`, riordino import (I001),
     rimosso `now = time.time()` inutilizzato in `submit_candidate` (F841).
3. `api/routes/knowledge.py` — **ESTENSIONE** (read-only):
   - `GET /knowledge/candidates/{candidate_id}/semantics` → vista + provenance.
   - `GET /knowledge/confidence-contract` → contratto + bande + soglie.
   - helper `_candidate_provenance(candidate)`.
4. `core/fase516.py` — `backend/core/confidence_model.py` aggiunto a
   `_AUTHORITY_FILES`.
5. `core/fase518.py` — hash `PROTECTED_FILES_BASELINE` di
   `knowledge_acquisition_engine.py` aggiornato a `a01caf069df2ca90`
   (il file è stato esteso in F2; l'audit integrità protegge questo file).
6. `tests/test_f2_confidence_semantics.py` — 32 test (12 categorie).

## 4. Files modified

| File | Modifica | Protected |
|------|----------|-----------|
| `backend/core/confidence_model.py` | estensione (semantics, dataclass) | autorità fase516 |
| `backend/core/knowledge_acquisition_engine.py` | estensione read-only | fase518 (hash aggiornato) |
| `backend/api/routes/knowledge.py` | 2 endpoint GET read-only | no |
| `backend/core/fase516.py` | `_AUTHORITY_FILES` + confidence_model | no |
| `backend/core/fase518.py` | baseline hash KAE aggiornato | no |
| `backend/tests/test_f2_confidence_semantics.py` | nuovo (32 test) | no |
| `recovery/development/F2/01_F2_DESIGN.md` | design (pre-esistente) | no |
| `recovery/development/F2/FINAL_REPORT.md` | questo report | no |

Nessuna modifica a: state.json layout, schema persistenza, pipeline KG,
memoria, evoluzione, rotte legacy, candidate_knowledge, validation_pipeline,
contradiction_classifier, knowledge_state, enhanced_knowledge_graph.

## 5. Confidence contract (esposto via API)

`GET /api/v1/knowledge/confidence-contract`:

- `confidence`: bounded dynamic score of evidence support (0..1), computed by
  ConfidenceModel from source_reliability, extraction_confidence,
  independent_sources, consistency, conflict_penalty and recency;
  **is_not**: validation_status, verified, knowledge, provenance.
- `validation_status`: pipeline outcome (pending/validated/rejected/conflicting/
  obsolete); **is_not**: confidence.
- `verified`: flag produced exclusively by the KAE consolidation chain;
  **is_not**: high confidence.
- `source_reliability`: static reliability class of the source type;
  **is_not**: confidence.
- `evidence_strength`: independent_sources / evidence list / provenance count;
  **is_not**: confidence.
- `knowledge`: consolidated state written to the KG inside `authorized_write`;
  **is_not**: confidence, memory, retrieval result.
- bands: low 0.34, medium 0.6, high 0.8.
- soglie: validation_threshold 0.55, quality_gate_threshold 0.35,
  max_conflicts 1.
- write_gateway: `authorized_write → safe_add_edge (KAE only)`.

## 6. Observability

`GET /api/v1/knowledge/candidates/{candidate_id}/semantics` restituisce:

- `semantics`: confidence, confidence_band, source_reliability,
  extraction_confidence, independent_sources, evidence_strength,
  validation_status, contradiction_state (count/classifications/latest),
  provenance_count, knowledge_state, timestamp.
- `provenance`: lista separata (source/excerpt/timestamp/...).

La confidence mostrata è **ricalcolata** con i penalty di consistency/conflict:
un candidato CONTRADICT ad alta confidence a submission mostra confidence bassa
nella vista (es. 0.157). Atteso e documentato dai test.

## 7. Security analysis (codice reale, confermata)

| Path | File:linea | Classificazione |
|------|-----------|-----------------|
| `verified = confidence > 0.7` | web_ingestion.py:186 | MEMORY-only (evolutiva), NON KG; legacy fallback |
| `confidence >= 0.6 → consolidated.add` | web_ingestion.py:188 | MEMORY-only |
| `verified=True` + `confidence=max(0.7,...)` | cognitive_learning_controller.py:200-201 | MEMORY-only, NON KG |
| `verified = confidence > 0.7` | cognitive_memory_controller.py:355 | MEMORY-only (gated FASE 5.12) |
| `verified=confidence>0.7` + `consolidated.add` | api/routes.py:188-208 | **DEAD** (oscurato dal package api/routes/) |
| KAE `_consolidate` → `authorized_write` → safe_add_edge | knowledge_acquisition_engine.py | **UNICO path KG** (canonico) |
| KGWriteRouter / semantic_learning_layer | kg_authority_router.py, semantic_learning_layer.py:170-227 | Canonico (authorized_write) |

**Conclusione**: NESSUN path attivo `confidence → verified → Knowledge` né
`confidence → KG write` fuori KAE. I path `verified=confidence` operano su
memoria evolutiva (INV-09), mai sul KG. La rotta `api/routes.py:188-208` è
dead (shadowed dal package `api/routes/`); il legacy vivo è
`api/_routes_legacy.py` (include_in_schema=False), comunque MEMORY-only.

## 8. Tests

- **`tests/test_f2_confidence_semantics.py`: 32 passed** (12 categorie
  obbligatorie):
  1. confidence bassa → nessuna conoscenza
  2. confidence alta → nessuna conoscenza da sola
  3. confidence alta + validation negativa → rifiuto (validator iniettato)
  4. confidence alta + CONTRADICT → non promossa, classificata
  5. confidence alta + CORRECT → registrata, KG intatto
  6. confidence alta senza provenance → niente consolidamento, observable
  7. confidence nel tempo → recency decay observable
  8. persistence → vista sopravvive a roundtrip
  9. restart → vista sopravvive (stato conservato)
  10. nessun KG bypass (ispezione statica sorgente + runtime
      `PermissionError` fuori `authorized_write`)
  11. nessuna promozione memory → knowledge (KnowledgeState)
  12. INV-01…18 verdi + integrazione KnowledgeState
- **Suites correlate**: test_f1_contradiction, test_phase3_invariants,
  test_phase4_invariants, test_phase2_persistence_safety,
  test_validation_pipeline, test_learning_response_separation,
  test_fase516_final_authority_audit, test_fase518_release_candidate,
  test_write_invariant → **307 passed, 1 skipped**.
- **Full suite**: `pytest backend/tests -q --no-cov` → **2551 passed,
  2 skipped, 2 xfailed, 0 failed**.
- **Ruff**: scope certificato F1 + file F2 → **All checks passed**.
  (Il backend intero ha 2244 errori pre-esistenti alla baseline, invariati.)

## 9. Runtime verification (end-to-end)

Server `uvicorn main:app` su baseline (13 nodi, 10 edges, guard_violations 0).

1. `GET /health` → alive, KG 13 nodi, guard_violations 0.
2. `GET /api/v1/knowledge/confidence-contract` → contratto completo.
3. `POST /knowledge/learn` (seed Python) → 2 relazioni consolidate nel KG.
4. `POST /knowledge/candidates` **high confidence** (extraction 0.95, source
   document 0.9, submission confidence 0.622) → `state: pending`.
5. Semantics pre-validation: confidence ricalcolata 0.157 (band low),
   consistency 0.15, 1 conflict — confidence NON crea conoscenza.
6. `POST .../validate` → `state: conflicting`, reason: conflitti con KG.
   Semantics post-validation: `validation_status: conflicting`,
   `contradiction_state.count: 2` (classificazioni CORRECT), `knowledge_state:
   conflicting`. **Non promossa al KG.**
7. Candidate NON conflittuale (Francia is_a nazione, submission 0.598):
   `POST .../validate` → `state: validated`, semantics `validation_status:
   validated`, `knowledge_state: consolidated`. Percorso canonico confermato.
8. `guard_violations: 0` per l'intera sessione (nessun bypass KG).
9. Nessun candidato ha `verified=True` impostato da confidence (runtime).

## 10. Persistence verification

- **Roundtrip**: candidati F2 persistiti in `state.json` (46 candidati:
  e0864f75b1f3 → conflicting, contradictions 2; 1b558dfb79b2 → validated).
  Vista `candidate_semantics` ricomposta identica dopo il reload.
- **Restart**: shutdown + riavvio → entrambi i candidati presenti, semantica
  invariata (conflicting/consolidated, confidence identica).
- Manifest pre-runtime: 108 write / v10 / hash `28a4dc2eadffd6f0`.
  Manifest post-runtime: 111 write / v13 / hash `7beee93b392ad1a2`.

## 11. Invariant verification

INV-01…INV-18: invariati (nessun file di invariant modificato).
Provati dai test fase3/fase4 invariants, fase516 authority audit,
fase518 release candidate, write_invariant, phase2 persistence safety.
Aggiunti 32 test F2 che provano l'assenza di bypass (no KG write fuori
`authorized_write`, no promozione memory→knowledge).

## 12. Documentation

- `recovery/development/F2/01_F2_DESIGN.md` — design.
- `recovery/development/F2/FINAL_REPORT.md` — questo report.
- Snapshot runtime in `recovery/development/F2/`:
  `state.json.pre_f2_runtime`, `state.json.manifest.pre_f2_runtime`,
  `state.json.post_f2_runtime`, `state.json.manifest.post_f2_runtime`.
- Nessun riferimento a LLM/RAG introdotto.

## 13. Known limitations

- La vista `candidate_semantics` ricalcola la confidence con i penalty
  (consistency/conflict/recency); la confidence mostrata può differire dal
  valore a submission (atteso, testato).
- `semantics` per candidate assenti restituisce 404.
- Il backend intero mantiene errori ruff pre-esistenti alla baseline (2244),
  fuori scope F2 (scope certificato pulito).

## 14. Final verdict

- **F2 COMPLETATO.** Contratto di confidenza implementato ed esposto via API.
- Confidence semanticamente distinta da validation/verified/knowledge/
  provenance nel codice, nei test e nel runtime.
- Nessun bypass KAE/KG; unico path KG = `authorized_write → safe_add_edge`.
- 32 nuovi test F2 + full suite 2551 passed, 0 failed.
- Runtime e persistence verificati end-to-end; baseline ripristinata e
  verificata (sha256 `28a4dc2eadffd6f0`, SHA-1
  `25983403e4ed55c462199257275df16020df82b4`, manifest 108 write, v10,
  13 nodi, 44 candidati).
- Deliverable presente in `recovery/development/F2/`.
- **STOP: non procedere a F3.**
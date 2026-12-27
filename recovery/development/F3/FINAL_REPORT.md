# F3 — CONSOLIDAMENTO/OBSOLESCENZA GUIDATO DA KNOWLEDGE STATE — FINAL REPORT

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md + recovery/development/F2/FINAL_REPORT.md
Predecessor: F1 (contraddizione) + F2 (confidence semantics)
Design: recovery/development/F3/01_F3_DESIGN.md
Contratto: INV-01 … INV-18 (nessun invariant modificato)

## A. Objective

Eseguire F3 — Consolidamento/Obsolescenza guidato da KnowledgeState sulla
baseline chiusa F2 (PASS): transizione controllata

```
Candidate → Validation → Contradiction/Confidence/Evidence → KAE
         → authorized_write → KG → KnowledgeState → Consolidation/Evolution
```

con decisione guidata dal KnowledgeState, idempotenza, failure-safety e lineage
preservate, senza bypass KAE e senza nuove architetture parallele. Chiudere con
IMPLEMENT → TEST → RUNTIME → SNAPSHOT → RESTORE → REPORT → **STOP (no F4)**.

## B. Stato pre-F3 (storicamente verificato)

- `mark_obsolete` (candidate_knowledge.py:375) era store-level, MAI usato per il
  KG; nessun percorso attivo di CORRECT/OBSOLETE su conoscenza consolidata (gap P1).
- Ogni mutazione KG avveniva SOLO in `authorized_write` → `safe_add_edge`
  (KAE `_consolidate`); `KnowledgeState` era il gate decisionale
  (`consolidation_write_allowed`, `_n_validated_relations`).
- Gap di persistence: `_kg_to_dict` serializzava `metadata` ma `load_state`
  ricreava gli edge con nuovo uuid e senza ripristinare metadata/created_at/
  last_used → il lineage si sarebbe rotto al restart.
- File protetti (fase518): knowledge_acquisition_engine.py, persistence.py,
  knowledge_state.py, candidate_knowledge.py, etc.

## C. Changes (implementati)

1. `core/enhanced_knowledge_graph.py` (NON protetto):
   - `GraphEdge.obsolete: bool = False` (campo first-class dell'edge).
   - `mark_edge_obsolete(edge_id, reason, superseded_by=None)` gated da
     `_check_write` (fail-closed): idempotente, setta `obsolete=True` +
     `metadata["knowledge_state"]="obsolete"` e appende evento `lineage`
     (type=obsoleted, reason, superseded_by, timestamp).
   - Helper read-only: `is_edge_obsolete`, `obsolete_edges`, `active_edges`,
     `edge_lineage`.
2. `core/graph_ingestion.py` (NON protetto):
   - `safe_mark_edge_obsolete(kg, edge_id, reason, superseded_by=None)`:
     fail-closed, richiede `is_write_authorized()`; fuori authorized_write →
     PermissionError + registrazione `_guard_violations`.
3. `core/persistence.py` (protetto):
   - `_kg_to_dict` serializza `obsolete` (era già metadata).
   - `load_state` ripristina edge con id salvato + created_at + last_used +
     metadata + obsolete → lineage sopravvive al restart.
4. `core/knowledge_state.py` (protetto):
   - Dimensione obsolescenza additiva: `_n_obsolete_relations`,
     `_n_active_relations`; `_n_validated_relations` esclude edge obsoleti;
     metadata espone `obsolete_relations`/`active_relations`. Nessun campo
     rimosso, nessun comportamento pre-esistente alterato.
5. `core/consolidation_controller.py` (NUOVO, registrato in fase516
   `_AUTHORITY_FILES`):
   - `CONSOLIDATION_CONTRACT`, `CLASSIFICATION_TO_ACTION` (correct/update/
     obsolete → supersede; extend → estendi; contradict/irrelevant/blocked →
     nessuna mutazione).
   - `GuidedConsolidation.decide/chain_proof/chain_proven/
     find_edge_for_candidate/find_conflicting_edge` — TUTTI read-only.
   - `ConsolidationDecision` serializzabile.
6. `core/knowledge_acquisition_engine.py` (protetto, hash fase518 aggiornato):
   - `consolidation_contract()` — READ-ONLY.
   - `consolidation_decision(candidate_id)` — READ-ONLY, chain proof esplicita
     (validated/provenance/contradiction_classified/confidence_interpreted/
     kg_authorized/knowledge_state_gate) + azione guidata.
   - `guided_consolidation(candidate_id)` — MUTATING idempotente: ordine
     obsolete vecchia edge (se azione supersede) → consolidate nuova edge →
     lineage `supersedes` → `store.mark_obsolete` sul candidato. Tutto dentro
     `authorized_write`.
   - `guided_obsolete(candidate_id)` — MUTATING idempotente.
   - `_candidate_kg_verified`/`_latest_contradiction_classification` helper.
7. `api/routes/knowledge.py`: 5 endpoint —
   `GET /knowledge/consolidation-contract`,
   `GET /knowledge/candidates/{id}/consolidation-decision`,
   `POST /knowledge/candidates/{id}/consolidate`,
   `POST /knowledge/candidates/{id}/obsolete`,
   `GET /knowledge/lineage`.

## D. Design decisions (esplicite)

- Per candidati `conflicting`, il link chain `validated` è considerato provato
  quando esiste una classificazione F1 (la classificazione è un outcome di
  validazione con provenance); `has_provenance` interpretato come
  `bool(candidate.provenance or candidate.evidence)` (candidati reali
  consolidano senza provenance esplicita).
- `guided_consolidation` marca obsolete la vecchia edge SOLO per azioni
  correct/update/obsolete; EXTEND preserva la vecchia edge (i fatti coesistono).
- CONTRADICT non viene MAI auto-overwritten: azione `blocked`, KG intatto.
- Consolidamento già avvenuto → `status="already_consolidated"`,
  `action="confirm"` (idempotente).
- `guided_obsolete` su candidato senza edge consolidata → `blocked`, nessuna
  mutazione.
- Obsolescenza = marcatura `obsolete=True` + lineage; MAI cancellazione.

## E. Sicurezza (codice reale, confermata)

| Path | Verdetto |
|------|----------|
| KG mutation via KAE `_consolidate` → authorized_write → safe_add_edge | UNICO path (esteso, non duplicato) |
| `kg.mark_edge_obsolete` | gated `_check_write`, chiamato solo da graph_ingestion (allowed) |
| `safe_mark_edge_obsolete` | fail-closed fuori `authorized_write`, registra `_guard_violations` |
| Direct KG write fuori KAE | negato (runtime, test) |
| API bypass | negato (test) |
| Worker bypass | negato (test) |
| Memory→knowledge | negato (test) |
| Memory→mark_obsolete | negato (test) |
| `consolidation_write_allowed` gate | read-only, gate decisionale intatto |
| Confidence→knowledge, memory→knowledge | vietati e non implementati |

## F. Persistenza

- `_kg_to_dict` serializza `obsolete`; `load_state` ripristina
  id/created_at/last_used/metadata/obsolete.
- Roundtrip state.json: edge obsolete con lineage preservate (test).
- Restore: `load_state` senza perdita di metadata (test).
- Baseline finale ripristinata: sha1 `25983403e4ed55c462199257275df16020df82b4`,
  sha256 `28a4dc2eadffd6f0...`, manifest 108 write, 13 nodi, 44 candidati,
  server fermo. (Snapshot pre/post in recovery/development/F3/snapshots/.)

## G. KnowledgeState

- `_n_obsolete_relations`, `_n_active_relations`, `_n_validated_relations`
  (esclude obsolete); metadata additivo `obsolete_relations`/`active_relations`.
- Gate `consolidation_write_allowed` intatto e verificato nei test.

## H. API

- `GET /api/v1/knowledge/consolidation-contract` — contratto JSON completo.
- `GET /api/v1/knowledge/candidates/{id}/consolidation-decision` — chain proof +
  azione guidata (read-only).
- `POST /api/v1/knowledge/candidates/{id}/consolidate` — guidato, idempotente.
- `POST /api/v1/knowledge/candidates/{id}/obsolete` — guidato, idempotente.
- `GET /api/v1/knowledge/lineage` — active/obsolete + lineage events.

## I. Tests (25 categorie obbligatorie)

File: `backend/tests/test_f3_consolidation_obsolescence.py` — 32 test (25
categorie + contract/chain/decision/helpers). **32 passed, 0 skipped.**

1. validabile/consolidabile → guidato a consolidate ✔
2. non validabile → blocked ✔
3. alta confidence + validation negativa → rifiuto ✔
4. bassa confidence + evidence forte → decisione su evidence, non confidence ✔
5. CONTRADICT → mai auto-overwrite (blocked, KG intatto) ✔
6. CORRECT → correct (edge obsoleto + nuova edge) ✔
7. UPDATE → update (edge obsoleto + nuova edge) ✔
8. EXTEND → extend (vecchia edge preservata) ✔
9. OBSOLETE → obsolete (edge marcata) ✔
10. IRRELEVANT → irrelevant (nessuna mutazione) ✔
11. conoscenza precedente preservata (nessuna cancellazione) ✔
12. lineage preservata (edge.obsolete + superseded_by) ✔
13. provenance preservata (sources/evidence intatti) ✔
14. KnowledgeState coerente (obsolete_relations/active_relations) ✔
15. KG write via KAE → OK ✔
16. direct KG write negato (runtime) ✔
17. API bypass negato ✔
18. worker bypass negato ✔
19. memory→knowledge negato ✔
20. restart → lineage sopravvive ✔
21. persistence → roundtrip state.json ✔
22. recovery → load_state senza perdita metadata ✔
23. consolidamento idempotente ✔
24. obsolescenza idempotente ✔
25. rollback/error path (nessun parziale silenzioso) ✔

## J. Invariants

Nessun invariant modificato (INV-01…18). Verificati:
- `test_phase4_invariants.py` PASS (nessun bypass).
- `test_fase518_release_candidate.py` PASS (hash 11/11 verificati OK).
- Fase518 PROTECTED_FILES_BASELINE aggiornato: knowledge_acquisition_engine.py
  `0fb3e7fc4b4cf13d`, knowledge_state.py `ef5db1dd6083a3c4`,
  persistence.py `4dcfd328cab30b0b`; candidate_knowledge.py NON modificato.
- Fase516 `_AUTHORITY_FILES` include consolidation_controller.py.

## K. Test esecuzione completa

- Scope F3+invarianti+regressione rilevante: **235 passed**.
- **Full suite** (`PYTHONPATH=backend backend/.venv/bin/pytest backend/tests -q
  --no-cov`): **2583 passed, 2 skipped, 2 xfailed** in 102.95s.
- Post-restore ri-verifica (F3+invariants+fase518): **128 passed**.
- Ruff: `consolidation_controller.py`, `test_f3...py`, `fase518.py` → All checks
  passed. Errori pre-esistenti (persistence.py F821/F841/I001,
  enhanced_knowledge_graph.py E501/F821) NON introdotti da F3.

## L. Runtime verification (end-to-end reale)

Sequenza eseguita con server uvicorn live su baseline ripristinata:

1. `GET /api/v1/knowledge/consolidation-contract` → contratto completo (200).
2. Submit candidato bassa confidenza → validate → rejected
   (confidence 0.42 < 0.55) → `consolidation-decision` =
   `blocked` (rejected), chain proof coerente.
3. Submit candidato alta confidenza (file:doc_f3.py, 0.9) → validate →
   validated → auto-consolidated (canonico `_consolidate`) →
   `consolidate` = `already_consolidated`/`confirm` (idempotente).
4. `obsolete` sul candidato → `obsoleted` (edge f316d736 obsolete+lineage).
5. `GET /knowledge/lineage` → active 10, obsolete 1; edge f316d736 con
   `obsolete:true` e lineage event `obsoleted`/`guided_obsolete`.
6. Submit candidato conflittuale (F3Motore is_a motore a combustione) →
   validate → conflicting → `consolidation-decision` =
   `blocked` (conflict_unproven, no auto-overwrite) → `consolidate` =
   `blocked` (CONTRADICT mai auto-overwritten).
7. `obsolete` su candidato senza edge consolidata → `blocked` (nessuna mutazione).
8. `kg_write_guard_violations: []` confermato a runtime.
9. Persist automatico (periodic_save_loop 3s) → state.json aggiornato
   (11 edges, 1 obsolete con lineage).
10. Shutdown → restart → `GET /knowledge/lineage` → **edge f316d736 identico**
    (id preservato, obsolete=true, lineage event preservato). Persistence gap
    FIXED.
11. Snapshot pre/post salvati in recovery/development/F3/snapshots/
    (pre_state.json + pre_manifest.json, post_state.json + post_manifest.json).
12. **Restore baseline**: state.json/baseline_live → backend/state.json +
    manifest; sha1 `25983403...`, sha256 `28a4dc2e...`, 13 nodi, 44 candidati,
    0 edge obsolete, server fermo. ✔

## M. Snapshot

- Pre: `recovery/development/F3/snapshots/pre_state.json`,
  `pre_manifest.json`.
- Post: `recovery/development/F3/snapshots/post_state.json`,
  `post_manifest.json`.
- Baseline finale ripristinata e verificata (vedi L.12).

## N. Deliverables

- `backend/core/consolidation_controller.py` (NUOVO).
- `backend/core/enhanced_knowledge_graph.py` (obsolete + mark guarded + helper).
- `backend/core/graph_ingestion.py` (safe_mark_edge_obsolete).
- `backend/core/persistence.py` (serialize/restore edge completi).
- `backend/core/knowledge_state.py` (dimensione obsolescenza additiva).
- `backend/core/knowledge_acquisition_engine.py` (F3 methods).
- `backend/core/fase516.py` (_AUTHORITY_FILES), `backend/core/fase518.py`
  (PROTECTED_FILES_BASELINE).
- `backend/api/routes/knowledge.py` (5 endpoint).
- `backend/tests/test_f3_consolidation_obsolescence.py` (32 test).
- `recovery/development/F3/01_F3_DESIGN.md`, `FINAL_REPORT.md`, `snapshots/`.

## O. Known limitations

- `consolidation-decision` espone `kg_authorized:false` in contesto HTTP
  (authorized_write è contesto KAE interno) — intenzionale e documentato nel
  contratto: il decision view riporta lo stato di authorizzazione corrente,
  l'azione mutante avviene solo dentro KAE.
- Candidato marcato conflicting durante validate su edge già obsoleta: la
  consistency check considera tutte le edge, il decision engine le filtra per
  active → esito finale sempre safe (blocked, mai auto-overwrite).

## P. Failure-safety

- `safe_mark_edge_obsolete` fail-closed: fuori `authorized_write` → PermissionError
  + `_guard_violations` (nessun partial silenzioso).
- Ordine mutazioni in guided_consolidation: obsolete prima, poi consolidate,
  poi lineage, poi mark_obsolete candidato; ogni step idempotente.
- Rollback/error path testato: nessuna mutazione parziale (test categoria 25).

## Q. Idempotenza

- Consolidamento doppio → `already_consolidated`/`confirm`, edge_id stabile.
- Obsolescenza doppia → idempotente (nessuna nuova edge, lineage invariata).
- `mark_edge_obsolete` su edge già obsoleta → no-op.

## R. Lineage

- Eventi: `obsoleted` (reason, superseded_by, timestamp) in edge.metadata.lineage;
  `supersedes` sul nuovo edge per azioni correct/update.
- Helper read-only `edge_lineage` + API `GET /knowledge/lineage`.
- Sopravvive a restart (id/metadata preservati) — verificato runtime e test.

## S. Provenance

- Preservata: sources/evidence dei candidati intatti nel KG e nel candidato.
- `has_provenance` = `bool(provenance or evidence)` (vedi D).

## T. Confronto con F2

- F2 ha definito confidence semantics + observability; F3 li usa come input della
  chain proof (confidence_interpreted) senza modificarne la semantica.
- F2 baseline (state.json v10, 44 candidati) ripristinata integra dopo F3.

## U. Comandi usati

- Test F3: `PYTHONPATH=/Users/g_dl/AEON/backend backend/.venv/bin/pytest
  backend/tests/test_f3_consolidation_obsolescence.py -q --no-cov`
- Full suite: `PYTHONPATH=/Users/g_dl/AEON/backend backend/.venv/bin/pytest
  backend/tests -q --no-cov` (2583 passed)
- Post-restore: F3+phase4 invariants+fase518 → 128 passed
- Ruff: `backend/.venv/bin/ruff check <file>`
- Server: `backend/.venv/bin/python3 -m uvicorn main:app --host 0.0.0.0
  --port 8000 --workers 1`

## V. Final verdict

**F3 PASS.** Obiettivo raggiunto: consolidamento/obsolescenza guidato da
KnowledgeState, prima-class e gated, con lineage/provenance preservate,
idempotenza, failure-safety, senza bypass KAE e senza modifiche agli invarianti.
Full suite verde (2583 passed), runtime E2E completato, baseline ripristinata e
verificata. **STOP: nessuna F4.**

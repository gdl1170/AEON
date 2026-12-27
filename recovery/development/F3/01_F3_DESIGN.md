# F3 — CONSOLIDAMENTO/OBSOLESCENZA GUIDATO DA KNOWLEDGE STATE — DESIGN

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md + recovery/development/F2/FINAL_REPORT.md
Predecessor: F1 (contraddizione) + F2 (confidence semantics)
Contratto: INV-01 … INV-18 (nessun invariant da modificare)

## Nome
F3 — Consolidamento/Obsolescenza guidato da KnowledgeState

## Scopo
Colmare il gap P1 del ROADMAP: `mark_obsolete` inutilizzato e nessun percorso
attivo di CORRECT/OBSOLETE su conoscenza consolidata. F3 introduce la transizione
controllata:

```
Candidate → Validation → Contradiction/Confidence/Evidence → KAE
         → authorized_write → KG → KnowledgeState → Consolidation/Evolution
```

con decisione guidata dal KnowledgeState, idempotenza, failure-safety e lineage.

## Contratto verificato dal codice reale (non assunto)
- Ogni mutazione KG avviene SOLO in `authorized_write` → `safe_add_edge` (KAE `_consolidate`).
- `KnowledgeState` è il gate decisionale: `consolidation_write_allowed` e
  `_n_validated_relations` (usato in test_fase511 e builder).
- `mark_obsolete` (candidate_knowledge.py:375) è store-level, mai path KG; nessun bypass.
- Edge serializzati con `metadata` (`_kg_to_dict` :1175) ma NON ripristinati in
  `load_state` (:1957-1981), e gli edge vengono ricreati con nuovo uuid (id non
  preservato) → GAP da fixare per preservare lineage su restart.
- INV-11 fa scan statico SOLO per `kg.add_node(`, `kg.add_edge(`, `.add_fact(`:
  un nuovo metodo `kg.mark_edge_obsolete(` non è intercettato → va chiamato solo
  da `graph_ingestion.py` (allowed) per coerenza e fail-closed.
- `enhanced_knowledge_graph.py` e `graph_ingestion.py` NON sono in
  PROTECTED_FILES_BASELINE → modificabili liberamente.
- File protetti toccati: knowledge_acquisition_engine.py, persistence.py,
  knowledge_state.py → aggiornare hash fase518.

## Analisi sicurezza (eseguita sul codice reale)

| Path | File:linea | Classificazione |
|------|-----------|-----------------|
| `_consolidate` → authorized_write → safe_add_edge | knowledge_acquisition_engine.py:576-640 | UNICO path KG (canonico) — da estendere, non duplicare |
| `mark_obsolete` candidate | candidate_knowledge.py:375 | STORE-level, non KG — usato per lifecycle candidate |
| edge restore senza metadata/id | persistence.py:1957-1981 | GAP — rompe lineage su restart |
| `consolidation_write_allowed` gate | knowledge_state.py (KnowledgeStateBuilder) | read-only, gate decisionale |
| `_n_validated_relations` | knowledge_state.py (KnowledgeStateBuilder) | read-only, conteggio relazioni validazionate |

**Conclusione**: nessun bypass attivo; F3 aggiunge obsolescenza KG first-class
gated da `_check_write`, un decision engine read-only e metodi KAE guidati, senza
nuovi path paralleli.

## Implementazione (estensione del modello canonico, nessun parallelo)

1. `core/enhanced_knowledge_graph.py` (NON protetto):
   - `GraphEdge.obsolete: bool = False` (campo first-class).
   - `GraphEdge.metadata` resta per lineage events (`lineage` list).
   - `mark_edge_obsolete(edge_id, reason, superseded_by=None)` → gated da
     `_check_write` (fail-closed); idempotente; setta `obsolete=True`,
     `knowledge_state="obsolete"` e append evento `lineage` in metadata.
   - Helper read-only: `is_edge_obsolete(edge_id)`, `obsolete_edges()`,
     `active_edges()`.
2. `core/graph_ingestion.py` (NON protetto):
   - `safe_mark_edge_obsolete(kg, edge_id, reason, superseded_by=None)` →
     fail-closed via `is_write_authorized()` (pattern safe_add_fact).
3. `core/persistence.py` (PROTETTO, hash update):
   - `_kg_to_dict`: serializzare `obsolete` + metadata lineage degli edge.
   - `load_state`: ripristinare edge id salvato + `obsolete` + `metadata` +
     `created_at` + `last_used` (fix GAP restart lineage).
4. `core/knowledge_state.py` (PROTETTO, hash update):
   - `_n_obsolete_relations(kg)` (read-only).
   - `_n_validated_relations` esclude edge `obsolete` (safe: default False per
     retrocompatibilità).
   - Metadata additivo: `obsolete_relations`, `active_relations` (nessun campo
     esistente rimosso; test non assertano dict esatto).
5. `core/consolidation_controller.py` (NUOVO, read-only decision engine):
   - `ConsolidationDecision` dataclass: candidate_id, action, reason, chain_proof,
     blocked_reason, obsolete_edge_id, superseded_edge_id, to_dict().
   - `GuidedConsolidation` con `decide(candidate, contradiction, confidence_semantics,
     validated, kg_state)` e `chain_proof` (validated, provenance,
     contradiction_classified, confidence_interpreted, kg_authorized,
     knowledge_state_gate).
   - Action mapping:
     - missing/rejected/pending → blocked (confidence alone non consolida)
     - conflicting → usa F1 classification: CONTRADICT→blocked (mai auto-overwrite),
       CORRECT→correct, UPDATE→update, EXTEND→extend, OBSOLETE→obsolete,
       CONFIRM→confirm, IRRELEVANT→irrelevant
     - validated → consolidate (o confirm se edge già esiste = idempotente)
   - Registrazione in `fase516._AUTHORITY_FILES`.
6. `core/knowledge_acquisition_engine.py` (PROTETTO, hash update):
   - `consolidation_contract()` (READ-ONLY) → dict contratto.
   - `consolidation_decision(candidate_id)` (READ-ONLY) → ConsolidationDecision.
   - `guided_consolidation(candidate_id)` (MUTATING, idempotente, atomico/
     recoverable): compute decision → se consolidate/correct/update/extend:
     (1) consolida nuovo edge via `_consolidate` (authorized_write);
     (2) poi `safe_mark_edge_obsolete` sul vecchio edge (authorized_write);
     (3) poi `store.mark_obsolete` sul vecchio candidato. Mai parziale silenzioso:
     ogni step strutturato, errore propagato con status.
   - `guided_obsolete(candidate_id)` (MUTATING, idempotente): mark obsolete edge
     derivato dal candidato validato.
7. `api/routes/knowledge.py` (NON protetto):
   - `GET /knowledge/consolidation-contract` (READ-ONLY)
   - `GET /knowledge/candidates/{id}/consolidation-decision` (READ-ONLY)
   - `POST /knowledge/candidates/{id}/consolidate` (MUTATING)
   - `POST /knowledge/candidates/{id}/obsolete` (MUTATING)
   - `GET /knowledge/lineage` (READ-ONLY)
8. Test: `tests/test_f3_consolidation_obsolescence.py`.

## Pipeline cognitiva coinvolta
Knowledge mutation: SOLO via KAE→authorized_write. Memory mutation: NO (mark_obsolete
solo su candidato). KG mutation: edge obsolete + nuova edge in authorized_write.
Evolution mutation: KnowledgeObject resta il modello evolutivo (lineage events in
edge.metadata). Persistenza: nuovi campi edge (obsolete, lineage) in state.json.

## Invariants interessati
Nessuno modificato. F3 aggiunge test che PROVANO INV-01..18 (no bypass).

## Test (25 categorie obbligatorie)
1. validabile/consolidabile → guidato a consolidate
2. non validabile → blocked
3. alta confidence + validation negativa → rifiuto
4. bassa confidence + evidence forte → decisione su evidence, non confidence
5. CONTRADICT → mai auto-overwrite (blocked, KG intatto)
6. CORRECT → correct (edge obsoleto + nuova edge)
7. UPDATE → update (edge obsoleto + nuova edge)
8. EXTEND → extend (vecchia edge preservata)
9. OBSOLETE → obsolete (edge marcata)
10. IRRELEVANT → irrelevant (nessuna mutazione)
11. conoscenza precedente preservata (nessuna cancellazione)
12. lineage preservata (edge.obsolete + superseded_by)
13. provenance preservata (sources/evidence intatti)
14. KnowledgeState coerente (obsolete_relations/active_relations)
15. KG write via KAE → OK
16. direct KG write negato (runtime)
17. API bypass negato
18. worker bypass negato
19. memory→knowledge negato
20. restart → lineage sopravvive
21. persistence → roundtrip state.json
22. recovery → load_state senza perdita metadata
23. consolidamento idempotente
24. obsolescenza idempotente
25. rollback/error path (nessun parziale silenzioso)

## Runtime
snapshot pre → start → contract/decision → consolidate → obsolete → lineage →
persist → shutdown → restart → verify → snapshot post → restore baseline
(28a4dc2eadffd6f0, manifest 108).

## Deliverable
recovery/development/F3/ con design + FINAL_REPORT.md (A..V). STOP (no F4).

# F2 — CONFIDENCE SEMANTICS + OBSERVABILITY — DESIGN

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md (congelata)
Predecessor: F1 (recovery/development/01_F1_CONTRADICTION.md)
Contratto: INV-01 … INV-18 (nessun invariant da modificare)

## Nome
F2 — Confidence Semantics + Observability

## Scopo
Rendere formalmente e operativamente distinguibili:
CONFIDENCE / EVIDENCE STRENGTH / SOURCE RELIABILITY / VALIDATION STATUS /
CONTRADICTION STATUS / KNOWLEDGE STATE.

Contratto verificato dal codice reale (non assunto):
- confidence ≠ validation (candidate.state)
- confidence ≠ verified (solo il percorso KAE produce verifica)
- confidence ≠ knowledge (il KG si scrive solo in authorized_write)
- confidence ≠ provenance (source/evidence/provenance sono campi separati)

## Analisi sicurezza (eseguita sul codice reale)

| Path | File:linea | Classificazione |
|------|-----------|-----------------|
| `verified = confidence > 0.7` | web_ingestion.py:186 (fallback `_store_to_memory`) | MEMORY-only (evolutiva), NON KG; legacy fallback |
| `confidence >= 0.6 → consolidated.add` | web_ingestion.py:188 | MEMORY-only |
| `verified=True` + `confidence=max(0.7,...)` | cognitive_learning_controller.py:200-201 | MEMORY-only (item evolutivi), NON KG |
| `verified = confidence > 0.7` | cognitive_memory_controller.py:355 | MEMORY-only (gated FASE 5.12) |
| `verified=confidence>0.7` + `consolidated.add` | api/routes.py:188-208 | **DEAD** (oscurato dal package api/routes/) |
| KAE `_consolidate` → `authorized_write` → safe_add_edge | knowledge_acquisition_engine.py:576-640 | **UNICO path KG** (canonico) |
| KGWriteRouter / semantic_learning_layer | kg_authority_router.py, semantic_learning_layer.py:170-227 | Canonico (authorized_write) |

**Conclusione**: NESSUN path attivo `confidence → verified → Knowledge` né
`confidence → KG write` fuori KAE. I path `verified=confidence` operano su
memoria evolutiva (INV-09), mai sul KG. Nessun bypass da correggere; da
**testare e documentare**.

## Implementazione (estensione del modello canonico, nessun parallelo)

1. `core/confidence_model.py` (ESTENSIONE):
   - Costanti di contratto: CONFIDENCE_CONTRACT (dict) con la semantica
     documentata e i divieti (confidence ≠ verified, ≠ knowledge, ≠ provenance).
   - `ConfidenceSemantics` dataclass read-only: confidence, source_reliability,
     evidence_strength (independent_sources), validation_status,
     contradiction_state, provenance_count, knowledge_state_hint.
   - `semantics(...)` metodo su ConfidenceModel per comporre la vista.
2. `core/knowledge_acquisition_engine.py` (ESTENSIONE):
   - `candidate_semantics(candidate_id)` → vista osservabile completa
     (confidence + source_reliability + evidence + validation + contradiction
     + provenance + knowledge_state), read-only.
   - `confidence_contract()` → dict contratto.
3. `api/routes/knowledge.py` (ESTENSIONE):
   - `GET /knowledge/candidates/{id}/semantics` (read-only).
   - `GET /knowledge/confidence-contract` (read-only).
4. Test: `tests/test_f2_confidence_semantics.py`.

## Pipeline cognitiva coinvolta
Solo OSSERVABILITÀ: nessuna mutazione. Legge candidate/KG/KnowledgeState.

## Knowledge mutation? NO. Memory mutation? NO. KG mutation? NO.
## Evolution mutation? NO. Persistenza: nessun nuovo campo in state.json.

## Invariants interessati
Nessuno modificato. F2 aggiunge test che PROVANO INV-01..18 (no bypass).

## Test (12 categorie obbligatorie)
1. confidence bassa → nessuna conoscenza
2. confidence alta → nessuna conoscenza da sola
3. confidence alta + validation negativa → rifiuto
4. confidence alta + CONTRADICT → non promossa
5. confidence alta + CORRECT → non promossa (registrata, KG intatto)
6. confidence alta senza provenance → niente consolidamento
7. confidence modificata nel tempo → observable
8. persistence → vista sopravvive a roundtrip
9. restart → vista sopravvive
10. nessun KG bypass (static + runtime)
11. nessuna promozione memory → knowledge
12. INV-01…18 verdi

## Runtime
snapshot → start → candidate end-to-end → persist → shutdown → restart →
verify → restore baseline (28a4dc2eadffd6f0, manifest 108).

## Deliverable
recovery/development/F2/ con report completo. STOP (no F3).
# F1 — CONTRADICTION AS COGNITIVE STATE — FEATURE REPORT

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md (congelata)
Design: recovery/development/01_F1_DESIGN.md
Contratto: INV-01 … INV-18 (nessun invariant modificato o indebolito)

## Feature
Gestione della contraddizione come stato cognitivo (§16): quando un candidato
entra in conflitto con la conoscenza consolidata, AEON lo classifica secondo
la tassonomia CONFIRM / CONTRADICT / EXTEND / CORRECT / OBSOLETE / UPDATE /
IRRELEVANT, lo registra con provenance e lo espone — SENZA sovrascrivere il KG
e SENZA bypassare KAE/authorized_write.

## Objective
Colmare il gap: la KAE rifiutava i candidati in conflitto (stato `conflicting`)
ma non li classificava né li esponeva; `mark_obsolete` era codice morto.

## Existing architecture reused
- `KAE._consistency_check` (knowledge_acquisition_engine.py) — rilevamento conflitti
- `CandidateKnowledge` lifecycle `conflicting/obsolete` (candidate_knowledge.py)
- Pipeline di validazione (validation_pipeline.py) — produce STATUS_CONFLICTING
- `authorized_write`/`is_write_authorized` — gateway KG invariato
- `source_reliability()` (candidate_knowledge.py) — per la classifica affidabilità

## Implementation
1. **NUOVO** `core/contradiction_classifier.py` — `ContradictionClassifier` +
   `ContradictionDecision` (§16, read-only, nessun path KG). Euristiche
   documentate: same-SPO→CONFIRM; same-relazione+object diverso+fonte più
   affidabile→CORRECT; marker temporale→OBSOLETE; variante incerta→UPDATE;
   più specifico→EXTEND; fonti comparabili→CONTRADICT; nessuna sovrapposizione→IRRELEVANT.
2. `core/candidate_knowledge.py` — campo additivo `contradictions: List[dict]`
   (to_dict/from_dict, retro-compatibile, bound 20 record) + metodi store
   `record_contradiction` / `contradictions` / `contradiction_count`.
3. `core/knowledge_acquisition_engine.py` — in `validate_candidate`, quando il
   risultato è CONFLICTING, `_record_candidate_contradictions()` classifica e
   registra; `_structured_conflicts()` raccoglie gli edge KG in conflitto
   (read-only); `stats()` espone `contradictions`.
4. `api/routes/knowledge.py` — `GET /knowledge/contradictions` (read-only, con
   filtro per classe).
5. `core/fase516.py` — `contradiction_classifier.py` registrato in
   `_AUTHORITY_FILES` (modulo read-only del percorso di validazione KAE).
6. `core/fase518.py` — `PROTECTED_FILES_BASELINE` aggiornato per i 2 file
   canonici estesi (candidate_knowledge.py, knowledge_acquisition_engine.py),
   stesso processo documentato di PHASE 4.

## Files changed
- `backend/core/contradiction_classifier.py` (NUOVO)
- `backend/core/candidate_knowledge.py`
- `backend/core/knowledge_acquisition_engine.py`
- `backend/api/routes/knowledge.py`
- `backend/core/fase516.py` (authority inventory)
- `backend/core/fase518.py` (protected baseline hashes)
- `backend/tests/test_f1_contradiction.py` (NUOVO, 18 test)

## Tests
| Gruppo | Esito |
|--------|-------|
| test_f1_contradiction.py (18: unit classifica, roundtrip store, integrazione KAE, negative, persistence, invariant) | PASS |
| INV-01…18 (phase3+phase4 invariants) | PASS |
| test_phase2_persistence_safety | PASS |
| fase516/517/518 audit (release-candidate gate) | 315 PASS |
| **full suite** | **2519 passed, 0 failed** (2501 → 2519 = +18) |

## Invariant impact
Nessuno. INV-01..18 invariati e verdi. F1 non scrive mai nel KG fuori
`authorized_write` (verificato: il candidato in conflitto resta `conflicting`,
il KG conserva l'edge consolidato, nessuna violazione del write-guard).

## Persistence impact
- CandidateKnowledge: campo additivo `contradictions` persistito via
  to_dict/from_dict (retro-compatibile, nessun cambio schema state.json).
- CandidateKnowledgeStore: serializzazione invariata (il nuovo campo viaggia
  dentro il candidate).
- Nessun secondo save mechanism / journal / atomic writer.

## Runtime verification (§30)
1. Snapshot pre-runtime: `recovery/development/state.json.pre_f1_runtime`.
2. Start → /health alive.
3. Seed canonico: `/knowledge/learn` "Python è un animale" → KG edge.
4. Candidate conflittuale: POST /knowledge/candidates "Python is_a linguaggio" →
   validate → **stato `conflicting`** (ragione: "contradicts consolidated knowledge").
5. **Classificato CORRECT** (document 0.9 vs 0.5, motivo: fonte più affidabile).
6. KG **non toccato**: "Python is_a animale" preservato, nessuna sovrascrittura.
7. Persistenza: record in state.json (candidate 51a6803d3f6b con classificazione).
8. **Restart**: record sopravvive al riavvio (GET /knowledge/contradictions → total 1).
9. Arresto + ripristino baseline (hash 28a4dc2eadffd6f0, manifest 108 write).

## Known limitations
- Classificazione euristica (nessun LLM); i confini tra classi sono documentati
  nel classificatore.
- La F1 registra ed espone; NON risolve automaticamente (correzione/obsolescenza
  guidata = F3 in roadmap, separata).
- Confidence threshold euristico può generare false CORRECT su fonti nominalmente
  più affidabili (document vs default); il record resta esaminabile via API.
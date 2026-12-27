# F1 — CONTRADDIZIONE COME STATO COGNITIVO — DESIGN

Date: 2026-08-14
Baseline: recovery/phase4/FINAL_REPORT.md (congelata)
Contratto: INV-01 … INV-18

## Nome
F1 — Contradiction as cognitive state (gestione contraddizioni come capacità cognitiva)

## Scopo
Quando una nuova informazione (candidate) entra in conflitto con conoscenza
consolidata nel KG, AEON oggi la rifiuta marcandola `conflicting`, ma:
- il conflitto non viene classificato (§16: CONFIRM/UPDATE/CONTRADICT/EXTEND/CORRECT/OBSOLETE/IRRELEVANT);
- la KAE non registra l'evento di contraddizione con provenance;
- `mark_obsolete` (candidate_knowledge.py:368) è morto (nessun chiamante);
- gli stati `conflicting`/`obsolete` non sono esposti come stato cognitivo via API.

La F1 aggiunge la capacità di **riconoscere, classificare, registrare ed esporre**
una contraddizione tra candidate e conoscenza consolidata — senza sovrascrittura
automatica e senza bypassare KAE/KG (INV-01..18).

## Input
- Candidato in conflitto (subject/predicate/object, provenance, confidence, source)
- Conoscenza consolidata in conflitto (edge KG: target label, confidence, provenance)

## Output
- Classificazione del conflitto (enum §16)
- Record di contraddizione persistito (con provenance, cause, evidence, timestamp)
- Esposizione via API (read-only + azione deliberata su candidate, mai su KG diretto)

## Componenti coinvolti (riuso, nessun nuovo path)
| Componente | Ruolo esistente | Uso in F1 |
|-----------|-----------------|-----------|
| `core/knowledge_acquisition_engine.py` `_consistency_check` (L536) | rileva conflitti candidate-vs-KG | base del rilevamento (nessuna modifica) |
| `core/validation_pipeline.py` (L454-461) | produce STATUS_CONFLICTING | punto di aggancio per la registrazione |
| `core/candidate_knowledge.py` `CandidateKnowledge` | lifecycle pending/validated/rejected/conflicting/obsolete | estensione metadati contraddizione (additiva, persisted) |
| `core/candidate_knowledge.py` `mark_obsolete` (L368) | esiste, mai chiamato | riuso per CORRECT/UPDATE/OBSOLETE (solo su candidate) |
| `core/contradiction_object.py` `ContradictionObjectEngine` | contraddizioni claim-level (LIL) | riuso per spiegazione NL, NON duplicato |
| `core/truth_engine.py` `add_evidence` | supports/refutes con source_weight | verifica: conferma/refuta il claim consolidato |

## Pipeline cognitiva coinvolta
```
Information → Candidate → Validation → [CONFLICT DETECTED] → KAE → conflicting
                                                                │
                                                                ▼
                                              ContradictionRecord (persisted)
```
Nessun percorso parallelo: la decisione di consolidare resta SOLO in
`authorized_write` (KAE `_consolidate`). La F1 NON scrive mai nel KG fuori KAE.

## Persistenza coinvolta
- CandidateKnowledge: campo additivo `contradictions: List[dict]` (to_dict/from_dict).
  Retro-compatibile (default []).
- Nuovo `contradiction_record` nel candidate store: parte di `to_dict`/`from_dict`
  del CandidateKnowledgeStore (già persistito da persistence.py:880,2210).
  Nessuna modifica a persistence.py (il candidate store è già serializzato).
- Nessun secondo save mechanism, nessun secondo journal, nessun cambio schema state.json.

## Knowledge mutation? — SÌ, solo via KAE (nessun cambiamento al gateway)
## Memory mutation? — NO (nessuna promozione memoria→conoscenza)
## KG mutation? — NO (la F1 non modifica il KG; solo candidate store)
## Evolution mutation? — NO diretta; la risoluzione può emettere un evolution event (observability)

## Classificazione (§16)
| Classe | Condizione (heuristica documentata) | Azione candidate |
|--------|--------------------------------------|------------------|
| CONFIRM | nuova fonte indipendente conferma lo stesso SPO consolidato | reinforce (bump access_count) |
| CONTRADICT | stesso SPO, object diverso, fonti equivalenti | rimane conflicting, registrato |
| EXTEND | stesso subject, predicato/object più specifico | pending (può passare validation) |
| CORRECT | nuova fonte affidabile > consolidata, stesso SPO object diverso | candidate marcato per correzione, KG intatto; mark_obsolete su candidate |
| OBSOLETE | evidence temporale (source recency, temporal marker) | mark_obsolete |
| UPDATE | variante dello stesso fatto con info nuova | registrato, candidate pending |
| IRRELEVANT | nessuna vera relazione semantica | ignored |

## Invariants interessati
- INV-01..04, INV-10 (KAE gateway, nessun bypass) — invarianti RISPETTATI, non modificati
- INV-11 (scritture KG solo graph_ingestion) — F1 non scrive KG
- INV-18 (mutazione fatti gated) — F1 non muta fatti
- Nessun INVARIANTE modificato o indebolito

## Test necessari
1. UNIT — classificatore: ogni classe §16 con candidati sintetici
2. INTEGRATION — candidate in conflitto → stato `conflicting` + record persistito
3. NEGATIVE — la F1 non scrive mai nel KG (guard invariato); nessuna promozione memoria→conoscenza
4. PERSISTENCE — record contraddizione sopravvive a save/load
5. INVARIANT — INV-01..18 ancora verdi
6. REGRESSION — full suite invariata (2501 → atteso 2501+nuovi)

## File previsti
- `backend/core/contradiction_classifier.py` (NUOVO — classificatore §16, nessun path KG)
- `backend/core/candidate_knowledge.py` (MODIFICA — campo `contradictions` additivo)
- `backend/core/knowledge_acquisition_engine.py` (MODIFICA — registrazione su conflicting)
- `backend/api/routes/knowledge.py` (MODIFICA — esporre contraddizioni read-only)
- `backend/tests/test_f1_contradiction.py` (NUOVO — suite F1)
- `recovery/development/01_F1_CONTRADICTION.md` (report feature)

## Implementazione
SEQUENZA: classificatore → candidate field → KAE hook → API → test → runtime → report

## Limiti noti
- Classificazione euristica (nessun LLM); i confini tra classi sono documentati.
- La F1 non risolve automaticamente: registra ed espone; la risoluzione guidata
  da KnowledgeState è la F3 (roadmap), separata.
# M2 — 05_GAP_ANALYSIS.md

## GAP ANALYSIS (STEP 5 del Master Prompt)

> Classificazione: CRITICAL / HIGH / MEDIUM / LOW / OUT_OF_SCOPE.
> Ogni gap: riferimento audit, impatto, decisione M2.

---

## G1 — CRITICAL: persistenza `evolution_history` condizionata

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B10 |
| Realtà | `StateTransitionLedger.record()` (`core/evolution_history.py:186`) è l'unico scrittore del ledger F4 (KAE:254). Nessun `mark_dirty("evolution_history")` in tutto il codice (grep: 0). La chiave viene scritta SOLO al full-save (30s o nessun modulo dirty), mai incrementalmente. Baseline v10: chiave assente. |
| Impatto | Transizioni F4 perse se il processo termina prima di un full-save; `get_state()` dopo restart potrebbe essere vuoto. Viola la semantica "EvolutionState durevole" (F4) e indebolisce I-09 analogo per il ledger. |
| Decisione M2 | **FIX IMPLEMENTATO**. Aggiungere `_mark_dirty("evolution_history")` in `StateTransitionLedger.record()` (import locale, pattern già usato da KAE:59, CMC:1091). Idempotenza del ledger preservata (record idempotente per `transition_id`). Nessuna nuova authority. |
| Test | `test_m2_cognitive_semantics.py`: dopo `record()`, `"evolution_history" in _dirty_modules`; persistenza del ledger end-to-end (in-memory ledger → full-save → restore). |

## G2 — HIGH: CognitiveObject duplicato/incompatibile

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B2, 03_REPRESENTATION_MATRIX §2 |
| Realtà | 6+ rappresentazioni (GraphNode, KnowledgeObject, KnowledgeNode, KnowledgeFact, 2× CognitiveObject incompatibili, InternalSymbol). Le due varianti `aeon_core/cognitive_object.py` e `aeon_core/models/cognitive_object.py` hanno ObjectType/RelationType diversi. Nessuna è wired nella pipeline backend. |
| Impatto | Ambiguità semantica "cos'è un cognitive object". Rischi di duplicazione futura. |
| Decisione M2 | **NON ELIMINATO** (fuori scope M2: richiede piano di migrazione). Registrato formalmente. Documentazione: la pipeline reale usa `CandidateKnowledge` (operativo) e `GraphNode/GraphEdge` (KG); le varianti aeon_core sono modelli concettuali non wired. Nessuna nuova classe. |
| Test | `test_m2_cognitive_semantics.py`: verifica che la pipeline cognitiva backend usi SOLO le strutture canoniche (grep statico sulla catena KAE→KG). |

## G3 — MEDIUM: `validation_history` non persistito

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B5 |
| Realtà | `CandidateKnowledge.validation_history` è in-memory (popolato da `validate_candidate`), non serializzato in state.json. |
| Impatto | Storico di validazione del singolo candidato perso al restart (la provenance resta comunque via `provenance` e gli edge `rules=[validated:id]`). |
| Decisione M2 | **NON IMPLEMENTATO** (miglioramento, non correzione di semantica; richiede estensione del serializer candidate). Registrato come futuro work. La verifica di autorità NON dipende dallo storico (F1/F2 invariati). |
| Test | `test_m2_cognitive_semantics.py`: verifica che una validazione non persistita NON rompa la catena di autorità (candidate validated → KG via KAE con `rules`). |

## G4 — MEDIUM: `knowledge_object_store` vuoto su disco

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B2, 03 §1 |
| Realtà | Store con 0 oggetti in baseline. `add_or_integrate` wired (test) ma mai popolato in produzione. |
| Impatto | Duplicato concettuale latente. Nessun impatto runtime. |
| Decisione M2 | **NON ELIMINATO**. Registrato. La semantica canonica di "knowledge object" resta `GraphNode`. |
| Test | nessuno nuovo (conservativo). |

## G5 — LOW: evidence graph non persistito

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B4 |
| Realtà | `EvidenceNode/Edge/Graph` in-memory; nessuna chiave `evidence_graph` in state.json. |
| Impatto | Grafo evidence ricostruibile; evidence atomica persistita dentro candidate/TruthValue. |
| Decisione M2 | **NON IMPLEMENTATO** (futuro work). La semantica "evidence ≠ candidate ≠ confidence" è già strutturale. |
| Test | `test_m2_cognitive_semantics.py`: verifica distinzione evidence/confidence in `ConfidenceVector` e `TruthValue`. |

## G6 — LOW: naming collision `KnowledgeState` vs `CognitiveKnowledgeState`

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B7/B9, 03 §8 |
| Realtà | `core/knowledge_state.py:KnowledgeState` (read-only, F4) e `models/state.py:CognitiveKnowledgeState` (usato in learning.py:62) con nomi affini ma semantiche diverse. |
| Impatto | Rischio letture errate. Nessun impatto runtime. |
| Decisione M2 | **DOCUMENTATO**. Il Semantic Model (02 §7/§9) fissa: KnowledgeState = stato conoscenza derivato; CognitiveKnowledgeState = livello conoscenza. Nessuna rinomina in M2 (breaking). |
| Test | `test_m2_cognitive_semantics.py`: verifica che `KnowledgeStateBuilder` sia read-only (nessun metodo di scrittura) e che il suo usage non muti stato. |

## G7 — LOW: naming collision `evolution_history` (3 significati)

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B10 |
| Realtà | `evolution_history` = (1) chiave persistita del ledger F4, (2) `cognitive_engine.evolution_history` (lista di dict), (3) `dynamic_concept_space.evolution_history` (lista), (4) `cognitive_learning_controller.item.evolution_history` (lista su item). Solo (1) è il ledger persistito. |
| Impatto | Nome riutilizzato per strutture diverse. La chiave di persistenza `evolution_history` è wired SOLO al ledger F4. |
| Decisione M2 | **DOCUMENTATO** in questo report. Nessuna rinomina (breaking). |

## G8 — LOW: `mark_verified` senza callers di produzione

| Campo | Valore |
|---|---|
| Riferimento | 01_AUDIT B6 |
| Realtà | `GraphNode.mark_verified` (`enhanced_knowledge_graph.py:354`) e `KG.mark_verified` chiamati solo nei test; `verified=True` solo su item in-memory/`ReasoningEntry`. |
| Impatto | None. Il consolidamento usa `kind="fact"` + `rules`, non `verified`. |
| Decisione M2 | **NESSUN CAMBIAMENTO**. Corretto per design. |
| Test | `test_m2_cognitive_semantics.py`: verifica che nessuna memoria/embedding imposti `verified` (statique check). |

---

## Riepilogo

| Gap | Classe | Fix M2 | Implementato |
|---|---|---|---|
| G1 | CRITICAL | `mark_dirty` in `record()` | SÌ |
| G2 | HIGH | documento + verifica | documento |
| G3 | MEDIUM | documento (futuro work) | — |
| G4 | MEDIUM | documento | — |
| G5 | LOW | documento | — |
| G6 | LOW | documento | — |
| G7 | LOW | documento | — |
| G8 | LOW | nessuno | — |

Nessun OUT_OF_SCOPE regressivo. Nessuna nuova classe. Nessuna nuova authority.
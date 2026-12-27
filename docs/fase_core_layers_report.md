# FASE — AEON Core Pipelines & Layer Architecture — Report

## 1. Scopo
Definire, verificare e rendere coerenti le pipeline AEON attraverso i layer del
core (L0–L11 e pipeline 4–17), senza introdurre/usare LLM e senza refactoring
non richiesto. Verifica con la suite sezione 19 e prova cross-layer dedicata.

## 2. Mappa layer → moduli (backend/core)
- **L1 Acquisition** — `candidate_knowledge.py` (`CandidateKnowledge`,
  `CandidateKnowledgeStore`: pending→validated/rejected/conflicting→obsolete,
  dedup via fingerprint), `web_files.py` / `file_knowledge_router.py` (upload).
- **L2/L3 Normalization / Extraction** — `knowledge_extraction.py` (unico match
  "LLM" = tassonomia keyword nella lista "Tecnologia", nessuna integrazione).
- **L4 Candidate** — `candidate_knowledge.py`, `validation_pipeline.py`.
- **L5 Validation** — `validation_pipeline.py`.
- **L6 KAE (unica autorità KG)** — `knowledge_acquisition_engine.py`
  (`submit_candidate`, `validate_candidate`, `authorized_write`).
- **L7 Knowledge Graph** — `enhanced_knowledge_graph.py` (write-guard:
  `PermissionError` fuori da `authorized_write`), `kg_authority_router.py`.
- **L8 KnowledgeState (unica autorità consolidamento)** —
  `knowledge_state.py` (`consolidation_write_allowed` all-or-nothing).
- **L9 Memory** — `memory_promotion_router.py`, `evolutionary_memory.py`,
  `cognitive_memory_controller.py`, `conversation_learning.py`.
- **L10 Rollout / Safety gate** — `fase517.py` (LEGACY→SHADOW→PILOT→ROLLOUT,
  `KnowledgeRolloutController`, `KnowledgeRollbackController`).
- **L11 Audit** — `fase514.py`/`fase515.py` (append-only, hash-only),
  `fase516.py` (final authority report), `fase518.py` (release candidate).

## 3. Pipeline definite (flag-gated, default OFF → legacy)
Acquisizione web/file, conversazione, memoria, evolutionary, retrieval,
ragionamento, evoluzione, relazioni, qualità, sicurezza, rollback, audit.
Tutti i router sanitati riportano LEGACY di default
(`kg_authority_router`, `memory_promotion_router`,
`file_knowledge_router`, `cognitive_memory_router`,
`conversation_knowledge_router`).

## 4. Suite sezione 19 — evidenze
- Nuova prova cross-layer `backend/tests/test_core_layers_invariants.py`:
  **15 passed** (0.05s). Copre le invarianti: information≠knowledge,
  confidence≠validation, memory≠knowledge, KG write fuori KAE→PermissionError,
  write solo dentro `authorized_write`, gate KnowledgeState all-or-nothing,
  router KG/Memory flag OFF→legacy / ON→bloccato senza catena (confidence mai
  da sola), dedup web (stesso URL+contenuto), contenuto modificato→nuova
  evidenza, audit append-only e hash-only senza contenuto, insufficient
  evidence mai inventato, state(t)→state(t+1) tracciabile senza perdite.
- Suite migrazioni + authority (fase510–518, fase54, invarianti):
  **651 passed / 4 failed** in 73.70s.
- Suite root (`backend/.venv/bin/pytest -q`): **142 passed**.

## 5. Failure note — classificate come pre-esistenti (NON regressioni)
Quattro failure dell'integrity di repository, non causate da questa fase:
1. `test_fase518_release_candidate.py` (3 test) — `RepositoryIntegrityAudit`
   confronta 11 file protetti con il baseline hash congelato di FASE 5.17;
   7 di questi hanno edit non committati nel working tree
   (evolutionary_memory, persistence, web_files, knowledge_acquisition_engine,
   cognitive_memory_controller, semantic_learning_layer,
   cognitive_learning_controller).
2. `test_fase510_cutover_preparation.py::test_inventory_complete...` — gli stessi
   edit su `evolutionary_memory` hanno cambiato i marker dei siti
   `store_experience*`, quindi non risultano più "bypass detected".

Conseguenza: `release_candidate_ready = False`, decisione `NEEDS_REVIEW`
(non certificato READY). Nessun fix applicato per scelta esplicita:
documentare lo stato, non alterare file protetti/commit.

## 6. Violazioni note in aeon_core (prototipo legacy, NON toccate)
Documentate, non refactoring non richiesto:
- `aeon_core/knowledge/consolidation_manager.py:97-109` — promuove
  REFERENCED→CONSOLIDATED solo per soglie confidence.
- `aeon_core/processes/learning_cycle.py:44-46` — scrive KG+memoria senza
  validazione.
- `aeon_core/models/knowledge_graph.py:13` — `add_object` senza guardie.
- `aeon_core/memory/memory_system.py:48` — `PROMOTION_THRESHOLD=0.6`.

## 7. Verifica LLM
`rg` su backend/aeon_core/frontend: nessuna integrazione LLM reale; unico
match sono keyword di tassonomia ("llm","openai","anthropic","chatgpt",
"claude") in `backend/core/knowledge_extraction.py`. Vincolo INVARIANTE "no
LLM" rispettato.

## 8. Criteri READY (sezione 20) — stato
- Repository clean: **NO** (7 file protetti con edit non committati).
- Authority verificate (KG/Memory/KnowledgeState/rollback/audit): **OK**.
- Feature flags OFF / router LEGACY / 0 unsafe / 0 unknown: **OK**.
- Regressione invariata: **OK** per la catena knowledge (651/655 path).
- Decisione fase: **NEEDS_REVIEW** — da completare al commit/ricertificazione
  del baseline file protetti.

## 9. Conferma esplicita
Nessun file di produzione modificato in questa fase; unico file aggiunto:
`backend/tests/test_core_layers_invariants.py` (test). Nessun LLM introdotto,
nessuna flag attivata, nessun bypass dei safety gate.

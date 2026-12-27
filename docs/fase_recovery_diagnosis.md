# Fase Recovery: diagnosi

## Baseline

- Python 3.14.6, pytest 9.1.1.
- `pytest --collect-only` in foreground: collection funzionante.
- Suite web/file/API: 47 passati.
- Full regression foreground: avviata e completata, con failure concentrate nelle FASI 5.15–5.18.
- Il `OSError: [Errno 9] Bad file descriptor` si manifesta nel runner background, non nella collection foreground. Non è stato usato per falsificare il risultato.

## Failure e cause

1. `test_fase515_memory_authority_migration.py`: i costruttori `EvolutionaryMemory` e `ConsolidatedMemory` non accettavano/esponevano `promotion_router`; i percorsi di store/promote/consolidate scrivevano senza gate.
2. `test_fase515_memory_authority_migration.py`: i promotion methods erano confidence/verified based e non passavano da `EvolutionaryMemoryRouter`.
3. `test_fase516_final_authority_audit.py`: il repository audit restituisce ancora unsafe/unknown paths, coverage 93.43%, memory chain incompleta e rollback non provato. Questi sono blocker reali, non da riclassificare automaticamente.
4. `test_fase517_rollout.py`: eredita il blocco FASE 5.16 e non può essere dichiarato READY.
5. `test_fase518_release_candidate.py`: deve essere rivalutato dopo i gate precedenti.

## Fix minimo applicato

`backend/core/evolutionary_memory.py` collega `EvolutionaryMemory` e `ConsolidatedMemory` a `EvolutionaryMemoryRouter`. Con flag OFF mantiene il percorso legacy. Con flag ON, store raw, automatic consolidation, explicit promotion e verified/advanced consolidation richiedono il risultato del router. Un blocco lascia l'item nell'ephemeral e non lo perde.

## File protetti

Non modificati in questa recovery: validation pipeline, KAE, KnowledgeState, persistence schema, web_files, conversation learning, cognitive memory controller.

## Piano residuo

Completare test della catena end-to-end, casi negativi, rollback osservabile, report web per acquisition, audit authority e full regression. READY/UNBLOCKED è vietato finché unsafe/unknown, rollback o nuovi failure rimangono.

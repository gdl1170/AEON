# Recovery 2 — Stato finale aggiornato

STATUS: BLOCKED

## Evidenze

- FASE 5.15: **108 passed**, 5 warning.
- Foreground collection: PASS.
- Authority report dopo audit della struttura runtime: `unsafe_paths=0`, `unknown_paths=0`, `coverage_percent=100.0`, `knowledge_chain_complete=True`, `memory_chain_complete=True`, `kg_chain_complete=True`.
- La esclusione di `backend/api/routes.py` è documentata nel codice: il file è shadowed dal package attivo `backend/api/routes/` importato da `main.py`; viene conservato ma non è un route runtime.

## Blocker residui

| Blocker | Evidenza | Root cause | Azione necessaria |
|---|---|---|---|
| Rollback proof | `rollback_proven=False` | la funzione statica richiede ancora un legacy marker rimosso/migrato e non esegue una prova end-to-end osservabile | aggiungere test OFF→ON→BLOCK/ALLOW→OFF su memory/KG/state/audit e aggiornare evidence senza falsificare marker |
| FASE 5.16 tests | 5 failure | due test si aspettano finding su `main.py` inesistente; tre dipendono da rollback/decisione | aggiornare i test solo dopo conferma del contratto runtime e implementare rollback reale |
| FASE 5.17 | 1 failure | `rollback_proven=False` | risolvere rollback e rieseguire |
| FASE 5.18 | 4 failure | repository integrity e release decision non soddisfano il gate | auditare i file/protected integrity e rieseguire dopo 5.16/5.17 |
| Ruff | segnalazioni su import/unused/whitespace/E501 | lint storico e nuove righe non completamente normalizzati | correggere senza modificare semantica, poi rullare test |

## Decisione

La coverage authority è migliorata a 100% e unsafe/unknown a zero grazie a una esclusione runtime documentata, ma il cutover resta **BLOCKED** perché rollback e suite FASE 5.16–5.18 non sono verdi. Non sono state abbassate soglie o disabilitati gate.

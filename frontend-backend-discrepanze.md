# Frontend ↔ Backend — Discrepanze rilevate

## API chiamate dal frontend MA inesistenti nel backend

| Componente | Endpoint | Problema |
|---|---|---|
| **ValidationDashboard** | `GET /api/v1/validation/state` | Route solo nel vecchio `routes.py` (file morto, non importato dal nuovo `routes/__init__.py`) |
| | `GET /api/v1/validation/report` | idem |
| | `GET /api/v1/validation/history` | idem |
| | `POST /api/v1/validation/start` | idem |
| | `POST /api/v1/validation/stop` | idem |

## Prefisso sbagliato (manca `/api/v1`)

| Componente | Chiama (errato) | Dovrebbe essere |
|---|---|---|
| **EvolutionObservatoryDashboard** | `GET /observatory/state` | `GET /api/v1/observatory/state` |
| | `GET /observatory/timeline?limit=50` | `GET /api/v1/observatory/timeline?limit=50` |

## Duplicazione route

`backend/api/routes/state.py` e `backend/api/routes/advanced.py` definiscono molte route identiche (es. `/state`, `/network`, `/network/activation`, `/reasoning/state`, `/reasoning/execute`, `/simulation/execute`, ecc.). Entrambi i router sono inclusi in `__init__.py` → FastAPI warning/errore alla registrazione.

## File morto

`/Users/g_dl/AEON/backend/api/routes.py` (4574 righe) non è importato da `routes/__init__.py`. Contiene:
- Le route `validation/*` necessarie al frontend
- Route con path completo (es. `/api/v1/observatory/state`) che causerebbero doppio prefisso se importate

## aeon_api (porta 8001) senza frontend

`/Users/g_dl/AEON/aeon_api/` ha 10 endpoint (process, state, objects, graph, events, identity, reset, history, health) ma nessun componente frontend li chiama.

## Endpoint backend senza frontend consumer

| Gruppo | Route | Note |
|---|---|---|
| education/* | 20+ route | Intero modulo education senza UI |
| ontology/* | summary, entity, concept, node, search, relate, path, hierarchy | Solo backend |
| knowledge-graph/* | node, edge, neighbors, path, subgraph, hierarchy, query | Solo backend |
| procedures/* | CRUD procedure, execute, history | Solo backend |
| adaptations/* | summary, lineage, fitness, prune | Solo backend |
| memory/* | query, store, retrieve, validate, consolidate, forget, decay, conflicts | Il frontend chiama solo `/memory` (GET base) |
| learning/* | process, promote, events, stats, validate | Solo backend |
| experience/record | POST | Solo backend |
| user/context, user/feedback, user/teach | GET/POST | Solo backend |
| aeon/reflect | POST | Solo backend |
| evolution/* sotto-route | graph, record, propose, simulate, evaluate, apply, revert | Solo backend |

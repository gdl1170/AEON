# Architecture

Architettura generale di AEON con focus sulla Knowledge Pipeline
(introdotta in FASE 5.2–5.18).

## Panoramica

```
                         ┌───────────────────────────────┐
                         │           CLIENT              │
                         └───────────────┬───────────────┘
                                         │
                         ┌───────────────▼───────────────┐
                         │   FastAPI (main.py)           │
                         │   middleware + router modulari │
                         └───────┬───────────────┬───────┘
                                 │               │
              ┌──────────────────▼───┐   ┌───────▼──────────────────┐
              │   Legacy Pipeline    │   │   Knowledge Pipeline     │
              │   (default, OFF)     │   │   (flag-gated, OFF)      │
              └──────────────────────┘   └───────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │      CandidateStore         │
                                      └──────────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │     ValidationPipeline      │
                                      └──────────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │   KAE (acquisition engine)  │
                                      └──────────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │     Knowledge Graph         │
                                      └──────────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │       KnowledgeState        │
                                      │  (autorità consolidamento)  │
                                      └──────────────┬──────────────┘
                                                     │
                                      ┌──────────────▼──────────────┐
                                      │     Memory Promotion        │
                                      └─────────────────────────────┘
```

## Componenti e responsabilità

| Componente | File | Responsabilità |
|------------|------|----------------|
| Legacy Pipeline | `api/_routes_legacy.py`, core engine | Percorso storico, default |
| CandidateStore | `core/candidate_knowledge.py` | Contenere candidati |
| ValidationPipeline | `core/validation_pipeline.py` | Validare candidati + provenance |
| KAE | `core/knowledge_acquisition_engine.py` | Acquisire fatti nel KG |
| Knowledge Graph | `core/enhanced_knowledge_graph.py` | Grafo della conoscenza |
| KnowledgeState | `core/knowledge_state.py` | Autorità del consolidamento |
| KG authority | `core/kg_authority_router.py` | Gate per scritture KG |
| Memory authority | `core/memory_promotion_router.py` | Gate per promozioni memoria |
| Rollout controller | `core/fase517.py` | Modalità e decisioni rollout |
| Audit | `core/fase516.py`, `core/fase517.py` | Log append-only, hash-only |

## Routing

```
richiesta
  │
  ├── flag OFF  ─────────► legacy route (default)
  └── flag ON   ─────────► router pipeline:
                              file_knowledge_router
                              cognitive_memory_router
                              conversation_knowledge_router
                              kg_authority_router
                              memory_promotion_router
```

Ogni router è un gate: con flag OFF lascia passare il percorso legacy, con
flag ON instrada la richiesta nella pipeline sotto la rispettiva autorità.

## Ownership

- **Knowledge authority**: CandidateStore → ValidationPipeline → KAE → KG →
  KnowledgeState.
- **Memory authority**: Memory Promotion, sempre sotto KnowledgeState.
- **Consolidamento**: esclusivamente `KnowledgeState`. "Consolidated" ≠
  "high confidence".
- **Rollback**: cambio di modalità (nessuna perdita dati).

## Flussi

### Knowledge flow
```
document → extract → CandidateStore → ValidationPipeline → KAE → KG
         → KnowledgeState → Memory Promotion
```

### Rollout flow
```
LEGACY → SHADOW → PILOT → ROLLOUT_5 → ROLLOUT_10 → ROLLOUT_25
      → ROLLOUT_50 → ROLLOUT_100
```
Ogni transizione è esplicita e mai automatica.

## Protezione

In FASE 5.18 i file di produzione sono **non modificati**: CandidateStore,
ValidationPipeline, KAE, KnowledgeState, persistence, schema, API. La
documentazione è separata dal codice funzionale.

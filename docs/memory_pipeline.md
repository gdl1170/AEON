# Memory Pipeline

Documentazione del flusso di memoria del sistema e della relazione tra
memoria e conoscenza nelle FASE 5.2–5.18.

## Livelli di memoria

```
Ephemeral
    │   (contesto di sessione, volatile)
    ▼
Working
    │   (memoria attiva di lavoro)
    ▼
Long-term
    │   (memoria persistente)
    ▼
Consolidated
        (unica autorità: KnowledgeState)
```

- **Ephemeral**: contesto temporaneo di una conversazione o sessione.
- **Working**: memoria operativa corrente, soggetta a promozioni.
- **Long-term**: memoria persistente a lungo termine.
- **Consolidated**: memoria consolidata. Sottoposta esclusivamente alla
  decisione di **KnowledgeState**.

## Consolidated ≠ High confidence

Regola fondamentale della pipeline:

```
Consolidated  ≠  High confidence
```

- Un elemento può avere **alta confidenza** senza essere **consolidato**.
- Il consolidamento è una decisione di **KnowledgeState** — l'unica autorità
  del consolidamento.
- Nessun altro componente può promuovere un elemento allo stato consolidated
  senza passare dalla pipeline.

```
confidence >= threshold   →  "high confidence" (candidato forte)
KnowledgeState consolida  →  "consolidated" (autorità del sistema)
```

## Flusso di promozione in memoria

```
Working / Long-term
    │
    ▼
Memory Promotion Router  (flag-gated, default OFF)
    │
    ▼
KnowledgeState
    │
    ▼
Consolidated
```

- La promozione a memoria consolidata è protetta da feature flag
  (`KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED`, default OFF).
- Con la flag OFF il comportamento legacy è conservato: nessuna scrittura
  diretta fuori Knowledge Authority.

## Authority in memoria

- **Memory Authority** (FASE 5.12): il `cognitive_memory_router` filtra ogni
  scrittura in memoria secondo l'autorità della pipeline.
- **Memory Promotion** (FASE 5.15): il `memory_promotion_router` decide quali
  candidati promuovere a memoria consolidata, sempre sotto KnowledgeState.

## Compatibilità

- Persistence e schema non sono stati modificati.
- Il rollback della promozione è un cambio di modalità: nessun dato viene
  eliminato.
- La 5.16 ha verificato che la memoria consolidata è accessibile solo via
  Knowledge Authority (0 unsafe, 0 unknown).

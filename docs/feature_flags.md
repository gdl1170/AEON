# Feature Flags

Le feature flag introdotte nelle FASE 5.10–5.17 proteggono ogni migrazione
della Knowledge Pipeline. Il default è sempre **OFF**: il comportamento
legacy è conservato finché una flag non viene attivata in modo esplicito.

## Riepilogo

| Flag | Default | Router | Scopo |
|------|---------|--------|-------|
| `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED` | OFF | `file_knowledge_router` | File upload → pipeline Knowledge |
| `KNOWLEDGE_PIPELINE_MEMORY_ENABLED` | OFF | `cognitive_memory_router` | Scritture memoria via pipeline |
| `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED` | OFF | `conversation_knowledge_router` | Apprendimento conversazionale via pipeline |
| `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED` | OFF | `kg_authority_router` | Knowledge Graph authority |
| `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED` | OFF | `memory_promotion_router` | Promozione a memoria consolidata |

## Dettaglio per flag

### `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED`
- **Default**: `false`
- **Scopo**: instrada i documenti caricati attraverso CandidateStore →
  ValidationPipeline → KAE invece del percorso legacy.
- **Effetti**: con `true`, i documenti entrano nella Knowledge Pipeline; con
  `false` il comportamento di upload legacy è invariato.
- **Rollback**: impostare a `false` (o `0`).

### `KNOWLEDGE_PIPELINE_MEMORY_ENABLED`
- **Default**: `false`
- **Scopo**: abilita le scritture in memoria tramite il cognitive memory
  router.
- **Effetti**: nessuna scrittura diretta fuori Knowledge Authority quando è
  `false`.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED`
- **Default**: `false`
- **Scopo**: instrada l'apprendimento da conversazione attraverso la pipeline.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED`
- **Default**: `false`
- **Scopo**: attiva l'autorità del Knowledge Graph (kg_authority_router).
- **Effetti**: ogni scrittura KG passa dall'autorità; con `false` il percorso
  legacy resta attivo.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED`
- **Default**: `false`
- **Scopo**: attiva la promozione a memoria consolidata tramite
  memory_promotion_router, sempre sotto KnowledgeState.
- **Rollback**: impostare a `false`.

## Regole operative

1. **Default OFF**: nessuna flag è attiva all'avvio.
2. **Mai rollout automatico**: il rollout controller (FASE 5.17) non avanza
   da solo; ogni cambio modalità è un'azione esplicita dell'operatore.
3. **Mai ROLLOUT_100 di default**: il rollout globale non viene mai attivato
   automaticamente.
4. **Rollback = cambio modalità**: disattivare la flag ripristina il
   comportamento legacy senza perdita di dati.

## Verifica

```
KNOWLEDGE_PIPELINE_UPLOAD_ENABLED=0
KNOWLEDGE_PIPELINE_MEMORY_ENABLED=0
KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED=0
KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED=0
KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED=0
```

- `feature_flags_under_control()` (FASE 5.17) ritorna `True` solo quando tutte
  le flag sono OFF.
- `rollback_proven()` (FASE 5.16) verifica che il rollback sia possibile.
